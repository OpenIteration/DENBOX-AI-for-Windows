"""The rules of contracts/bridge.json, on the Python side. host/Contract.cs holds the same rules; contracts/cases.json tests both.

One message is one line of JSON. Host to service:  {"v":2,"type":"request","id":7,"body":{"action":"load"}}
Service to host:  {"v":2,"type":"ready","python":"3.12"}, then one answer per request:
{"v":2,"type":"reply","id":7,"pages":[{...}]} with what the page is to receive, or {"v":2,"type":"fault","id":7,"code":"failed"}.
{"v":2,"type":"cancel","id":7} has no answer of its own: request 7 is answered with the fault "cancelled", or as usual if it was too late.
{"v":2,"type":"step","pages":[{...}]} comes without a request: the next words of an answer, and its end.
"""
import json, math, pathlib

import gamewire

RULES = json.loads(pathlib.Path(__file__).resolve().parent.parent.joinpath('contracts', 'bridge.json').read_text('utf-8'))
VERSION, LIMITS, GAME = RULES['version'], RULES['limits'], RULES['game']
TOP = (1 << 53) - 1


class Fault(ValueError):
    """A refused message. `code` is the same word on both sides; `id` is the request it belongs to, if that much was readable."""
    def __init__(self, code, id=None):
        super().__init__(code)
        self.code, self.id = code, id


def whole(v, least=0): return type(v) is int and least <= v <= TOP


TYPES = dict(id=whole, int=lambda v: whole(v, -TOP), text=lambda v: type(v) is str, flag=lambda v: type(v) is bool,
             value=lambda v: type(v) in (str, bool, int, float), ids=lambda v: type(v) is list and len(v) <= LIMITS['list'] and all(map(whole, v)),
             texts=lambda v: type(v) is list and len(v) <= LIMITS['list'] and all(type(t) is str for t in v))


def depth(v):
    if not isinstance(v, (dict, list)): return 0
    return 1 + max(map(depth, v.values() if isinstance(v, dict) else v), default=0)


def parse(raw, limit):
    """One JSON object, as strict as the host: no double names, no NaN, no half characters, not too deep."""
    if len(raw) > limit: raise Fault('too_large')
    def once(pairs):
        out = dict(pairs)
        if len(out) != len(pairs): raise ValueError
        return out
    def never(_): raise ValueError
    try:
        value = json.loads(raw.decode('utf-8'), object_pairs_hook=once, parse_constant=never)
        json.dumps(value, ensure_ascii=False).encode('utf-8')
        if depth(value) > LIMITS['depth']: raise ValueError
    except (ValueError, RecursionError): raise Fault('not_json') from None
    if type(value) is not dict: raise Fault('not_object')
    return value


def body(x, sent=False):
    """Checks one page message. `sent`: it comes from the host, which has added what only it knows, such as the path that the person picked, and which has messages of its own.
    Fields of actions that are not on Windows yet are not looked at."""
    action = x.get('action')
    if type(action) is not str: raise Fault('unknown_action')
    if action in RULES['unavailable']: return x
    fields = RULES['service'].get(action, RULES['host'].get(action))
    if action in RULES['picked']: fields = RULES['picked'][action] | ({} if not sent else dict(paths='texts') if action in RULES['several'] else dict(path='text'))
    if sent: fields = RULES['native'].get(action, fields and fields | RULES['added'].get(action, {}))
    if fields is None: raise Fault('unknown_action')
    if set(x) - set(fields) - {'action'}: raise Fault('field')
    for name, kind in fields.items():
        if x.get(name) is None:
            if not kind.endswith('?'): raise Fault('field')
        elif not TYPES[kind.rstrip('?')](x[name]): raise Fault('field')
    if action == 'gameSaid': game_said(x['line'].encode('utf-8', 'surrogatepass'))
    return x


def game_ask(raw):
    """One request about a game, on its way to the host. The forms stand in contracts/bridge.json under game, what their words mean in gamewire.py."""
    x = parse(raw, GAME['ask_bytes'])
    op = x.get('op')
    form = GAME['requests'].get(op) if type(op) is str else None
    if form is None or not whole(x.get('id'), 1) or not gamewire.right({k: v for k, v in x.items() if k not in ('id', 'op')}, form): raise Fault('field')
    if op == 'act':
        must, may = map(set, GAME['needs'][x['kind']])
        given = set(x) - {'id', 'op', 'lease', 'revision', 'seq', 'basis', 'basis_ns', 'kind'}
        if must - given or given - may or 'key' in x and x['key'] not in GAME['keys'] + GAME['buttons']: raise Fault('field')
    return x


def game_said(raw):
    """One line about a game from the host: an event, a refusal, or an answer that fits one of the forms. Which one it has to be knows gamewire.py, which made the request."""
    x = parse(raw, GAME['said_bytes'])
    if 'event' in x:
        form = GAME['events'].get(x['event']) if type(x['event']) is str else None
        if form is None or not gamewire.right({k: v for k, v in x.items() if k != 'event'}, form): raise Fault('field')
        return x
    rest = {k: v for k, v in x.items() if k != 'id'}
    if not whole(x.get('id')): raise Fault('field')
    if 'refused' in rest:
        if set(rest) - {'refused', 'last'} or type(rest['refused']) is not str or rest['refused'] not in GAME['why'] or not gamewire.fits(rest.get('last', ''), 't 40'): raise Fault('field')
    elif not any(gamewire.right(rest, form) for form in GAME['answers'].values()): raise Fault('field')
    return x


def step(page):
    """A step that is for the host and not for the page (steps in contracts/bridge.json), checked before it goes out."""
    (name, x), = page.items()
    fields = RULES['steps'].get(name)
    if fields is None or type(x) is not dict or set(x) != set(fields) or not all(TYPES[kind](x[k]) for k, kind in fields.items()): raise Fault('field')
    if name == 'gameStep': game_ask(x['line'].encode('utf-8', 'surrogatepass'))
    return page


def page(raw): return body(parse(raw, LIMITS['page_bytes']))


def request(raw, last=0):
    """A line from the host: (number, body), or (number, None) to cancel that one. Numbers only go up, so a repeated line is never done twice."""
    x = parse(raw, LIMITS['line_bytes'])
    if type(x.get('v')) is not int or x['v'] != VERSION: raise Fault('version')
    if x.get('type') == 'cancel' and set(x) == {'v', 'type', 'id'}:
        if not whole(x['id'], 1) or x['id'] > last: raise Fault('id')
        return x['id'], None
    if x.get('type') != 'request' or set(x) != {'v', 'type', 'id', 'body'}: raise Fault('type')
    if not whole(x['id'], 1): raise Fault('id')
    if x['id'] <= last: raise Fault('replayed', x['id'])
    if type(x['body']) is not dict: raise Fault('field', x['id'])
    try: return x['id'], body(x['body'], True)
    except Fault as e: raise Fault(e.code, x['id']) from None


def answer(raw):
    """A line from the service, checked the way the host does it."""
    x = parse(raw, LIMITS['answer_bytes'])
    if type(x.get('v')) is not int or x['v'] != VERSION: raise Fault('version')
    kind = x.get('type')
    keys = {'ready': {'python'}, 'reply': {'id', 'pages'}, 'step': {'pages'}, 'fault': {'id', 'code'}}.get(kind) if type(kind) is str else None
    if keys is None or set(x) != keys | {'v', 'type'}: raise Fault('type')
    if 'id' in keys and not whole(x['id'], 1) and not (kind == 'fault' and x['id'] is None): raise Fault('id')
    pages = lambda: type(x['pages']) is list and all(type(p) is dict for p in x['pages'])
    good = dict(ready=lambda: type(x['python']) is str, fault=lambda: type(x['code']) is str, reply=pages, step=pages)
    if not good[kind](): raise Fault('field')
    return x


def mended(v):
    """The same without what the host refuses. Two halves of a character that belong together become one, a half alone becomes the sign for a damaged character, and a number that is none becomes null."""
    if isinstance(v, bytes): v = v.decode('utf-8', 'replace')
    if isinstance(v, str): return v if v.isascii() else v.encode('utf-16-le', 'surrogatepass').decode('utf-16-le', 'replace')
    if isinstance(v, float): return v if math.isfinite(v) else None
    if isinstance(v, dict): return {mended(k): mended(x) for k, x in v.items()}
    return [mended(x) for x in v] if isinstance(v, (list, tuple)) else v


def line(**fields): return json.dumps(dict(v=VERSION, **fields), separators=(',', ':'), allow_nan=False).encode('ascii')


def told(**fields):
    """line() for what the service says. The host ends a service that sends what it does not take, so that is mended first: it can come out of an old history or from another program."""
    try:
        raw = line(**fields)
        if b'\\ud' in raw: json.dumps(fields, ensure_ascii=False).encode('utf-8')   # only this finds a half character
        return raw
    except (ValueError, TypeError): return line(**mended(fields))
