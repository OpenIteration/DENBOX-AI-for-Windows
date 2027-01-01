"""What the built-in engine is told (docs/ENGINE_CONTEXT.md): the few parts of the app that fit a situation, and one whole request of version 2 that is never longer than it may be.

Book      engine/abilities.json, what this version of DENBOX AI can do. `.engineering/abilities.py` makes it from the source; nothing is added here. What was removed, is switched off or is not on this
          system is never given out: not by a search, not by its number, and not by its name.
Context   context(event, goal) finds the parts; it is what broker.py asks the app for. build(request) puts a request in order; brain.Brain takes it as `build`.

A request is filled by weight: the goal, the limits of the person, the state of the app, the tools, the form of the answer, evidence, what failed, ways that worked, what the person prefers. What has no room goes
from the end of this list, and left_out says what and why, without contents. The goal, the limits and the event never go: if they alone are too long, there is no request.

Shared by all systems, standard library only. No model, no network, no clock. Nothing is kept or written."""
import collections, contextlib, json, math, operator, pathlib, re, runpy, unicodedata

HERE = pathlib.Path(__file__).resolve().parent
BOOK, TEXT, FORM = HERE / 'engine' / 'abilities.json', HERE / 'engine' / 'instructions.txt', 2   # FORM: how abilities.py makes the list. 2: the whole registry, 1: only what is needed to find things by words
FULL = dict(group=str, by=str, state=dict, langs=list, needs=list, before=list, input=dict, output=dict, gives=str, effect=str, acts=list, ledger=list, proof=str, stop=str, mend=str, cost=str, asks=list, nots=list, near=list)   # what a line of form 2 has more
MOST = 3000                      # tokens of one request, with the instructions
AROUND, UNREAD = 24, 1100        # tokens that the engine puts around the two messages; tokens kept free for instructions that cannot be read
FEW, ITEM = 5, 501               # parts for one situation; where the numbers of `context` begin, as in broker.py
GOAL, LIMIT, SHORT, VALUE, QUOTE, WORD = 800, 240, 160, 400, 1600, 80   # letters of each kind of text at most
KINDS = ('observe', 'request_context', 'return_evidence', 'propose_tool', 'run_workflow', 'request_research', 'request_deep', 'verify', 'recover', 'ask_user', 'wait', 'stop', 'complete')
FIELDS = dict(observations=('n', 'what', 'value', 'age_s'), quoted=('n', 'from', 'text'), tools=('n', 'name', 'about', 'args'), repairs=('n', 'name', 'about'), workflows=('n', 'about'), context=('n', 'about'), checks=('n', 'what'), tried=('do', 'name', 'outcome'))
GIVEN = ('help', 'feature', 'page', 'setting')   # what a search gives out; tools and repairs come from the broker, with their numbers


class Refused(ValueError):
    """The text is for a person."""


def _of(name, kept={}):
    if name not in kept: kept[name] = runpy.run_path(str(HERE / name))
    return kept[name]


# ---------- texts
_UNSEEN = re.compile('[\x00-\x08\x0b-\x1f\x7f-\x9f\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180b-\u180f\u200b-\u200f\u2028-\u202e\u2060-\u206f\ufe00-\ufe0f\ufeff\ufff0-\ufffb\ud800-\udfff\U000e0000-\U000e0fff]')
_MARKS = re.compile(r'<(?=\s*[|\uff5c])|(?<=[|\uff5c])(?=\s*>)|<(?=/?(?:think|tool_call|tool_response|tools)\b)|(?<=/)(?=(?:no_)?think\b)', re.I)   # signs that steer the engine itself. In a text they are only letters
_OWN = ((re.compile(r'\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){3,7}(?: ?[A-Z0-9]{1,3})?\b'), '[account removed]'), (re.compile(r'(?i)\b(https?://[^\s?#]+)[?#][^\s"\'<>]+'), r'\1?[removed]'), (re.compile(r'(?i)([a-z]:\\+Users\\+)[^\\\s"\']+'), r'\1[user]'),
        (re.compile(r'/home/[^/\s:"\']+'), '/home/[user]'), (re.compile(r'(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?![\w.])'), '[address removed]'), (re.compile(r'(?<!\w)\d{3}-\d{2}-\d{4}(?!\w)'), '[number removed]'),
        (re.compile(r'(?<![\w.,-])(?!\d\d?([./-])\d\d?\1(?:19|20)\d\d(?![\d ./-]*\d))(?:\+\d{1,3}|\(?0\d)[\d ()/.-]{6,18}\d(?!\w)|(?<![\w.,-])\(?\d{3}\)?[ .-]\d{3}[ .-]\d{4}(?!\w)'), '[number removed]'))


def plain(s, most, private=False):
    """A text for the engine: on one line, without unseen signs, without what steers the engine, and at most so long. Unless private: without keys, addresses, card, account and telephone numbers and names in paths.
    These are found by their shape; a name of a person has none and stays."""
    s = s if isinstance(s, str) else str(s); room = 4 * most + 2000; part = len(s) > room; s = ' '.join(_UNSEEN.sub('', s[:room].replace('\u2028', ' ')).split())
    if part: s = s[:-300].rpartition(' ')[0] or s[:-300]   # a key that the cut went through is no longer known as one
    if not private:
        cards = _of('folder.py')['cards'](s)
        for a, b in sorted((tuple(c[:2]) for c in cards), reverse=True): s = s[:a] + '[card removed]' + s[b:]
        s = _of('redact.py')['redact'](s)
        for shape, mark in _OWN: s = shape.sub(mark, s)
    s = _MARKS.sub(lambda m: m[0] + ' ', s)
    return s if len(s) <= most and not part else s[:max(1, most - 8)].rstrip() + ' … (cut)'


_FAR = ((0x590, 1.5), (0x3000, 2), (0x3100, 1.3), (0x4e00, 2.5), (0xa000, 1.7), (0xd800, 2), (0x10000, 2.5), (1 << 21, 4))
_PIECE = re.compile(r'[A-Za-z]+|[0-9]| {2,}| |\s|[^\x00-\x7f]|[^\sA-Za-z0-9\x80-\U0010ffff]+')


def estimate(text, known=frozenset()):
    """How many tokens a text has at most, without the vocabulary of the engine. known: ordinary words, which are few tokens; any other word counts as if its letters were thrown together. docs/ENGINE_CONTEXT.md has
    the comparison with the real count: never less, for single sentences in other languages up to five times as many."""
    n = 0
    for m in _PIECE.finditer(text):
        w = m[0]; k = len(w); c = w[0]
        if c == ' ': n += k > 1
        elif not c.isascii(): n += next(v for top, v in _FAR if ord(c) < top)
        elif c.isalpha(): n += -(-k // 4) if w.lower() in known and (w.islower() or k == 1 or w[1:].islower()) else k * .72 + .4
        else: n += 1 if k == 1 else k * .75
    return int(n) + 1


# ---------- words
_BARE = str.maketrans({'ł': 'l', 'ø': 'o', 'đ': 'd', 'ı': 'i', 'æ': 'ae', 'œ': 'oe', 'ё': 'е', '’': "'", '‘': "'"})
_CJK = re.compile('[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7a3]')
SKIP = frozenset('''cannot cant couldnt didnt doesnt dont isnt wasnt wont a about after again all also am an and any are as at be because been but by can could did do does doing done down for from get gets go goes got had has have he her here him his how i if in into is it its just let like
 make makes many me mean more most much my need no not now of off on once one only or other our out over own please put run said say says see she should so some something such take takes than thank that the their them then there these they
 thing things this to too two up us use used uses very want was way we were what when where which while who why will with would yes yet you your denbox ai app mac computer false true'''.split())


def bare(s): return ''.join(c for c in unicodedata.normalize('NFKD', s.casefold().translate(_BARE)) if not unicodedata.combining(c) or c > '\u3000')
def stem(w): return re.sub(r'(ings?|ed|es|s|e)$', '', w) if len(w) > 4 and w.isascii() else w
def words(s): return re.findall(r'[^\W_]+', bare(re.sub(r'(?<=[a-z0-9])(?=[A-Z])', ' ', s)))


# What a program writes when something fails, as one of a few plain causes in the words of the help. By the names and numbers of macOS, Linux and Windows and the sentences that belong to them; the first that fits counts.
_N = lambda *n: r'(?:errno|os error|error code)\W{0,3}(?:%s)\b' % '|'.join(map(str, n))
_W = lambda *n: r'(?:win(?:dows )?error|winerror)\W{0,3}(?:%s)\b' % '|'.join(map(str, n))
CAUSES = [(re.compile(p, re.I), said, article) for p, said, article in (
    (r'\bENOSPC\b|\bEDQUOT\b|no space left|not enough (?:free )?(?:disk )?space|disk (?:is )?full|disk quota|quota exceeded|SQLITE_FULL|' + _N(28, 69, 122) + '|' + _W(39, 112), 'the disk is full, no free space', 'disk-full'),
    (r'\bENOMEM\b|memory ?error|out ?of ?memory|cannot allocate memory|bad_alloc|(?:failed|unable|attempting) to allocate|insufficient memory|not enough (?:free )?memory|\bOOM\b|jetsam|' + _N(12) + '|' + _W(8, 14, 1455), 'out of memory, the model does not fit into the memory, too large, choose a smaller model', 'which-model'),
    (r'database (?:disk image )?is malformed|not a database|SQLITE_(?:CORRUPT|NOTADB)|database (?:is |file is )?corrupt', 'the file with my chats is damaged, history database damaged', 'history-damaged'),
    (r'\bE(?:ADDRINUSE)\b|address already in use|port \d* ?is (?:already )?(?:in use|used|taken)|only one usage of each socket|' + _N(48, 98) + '|' + _W(10048), 'local api server port, let other programs ask the models here', 'local-api'),
    (r'\b(?:EROFS|EACCES|EPERM|SQLITE_(?:READONLY|CANTOPEN|PERM)\w*)\b|read-?only (?:file ?system|database)|permission ?(?:error|denied)|operation not permitted|access is denied|unable to open database|' + _N(1, 13, 30) + '|' + _W(5, 19), 'cannot write its data, data folder, write permission denied, read only', 'data-folder'),
    (r'safetensor|gguf.{0,40}(?:magic|header|corrupt|truncat)|invalid magic|header ?too ?(?:large|small)|(?:incomplete|corrupt|damaged) (?:model|weights?|metadata)|(?:checksum|hash|sha-?256|size) mismatch|tensor .{0,60}(?:not within|out of) (?:the )?(?:file )?bounds', 'files of the model are missing or damaged, wrong size, checksum', 'model-damaged'),
    (r'(?:unknown|unsupported) (?:model )?architecture|model[ _]type .{0,40}(?:not supported|unknown)|unsupported model|(?:unknown|unsupported) quant', 'a model did not pass its test, incompatible, unsupported, load, not ready', 'model-failed'),
    (r'\bECONNREFUSED\b|connection ?refused|actively refused|cannot connect to (?:the )?host|' + _N(61, 111) + '|' + _W(10061), 'the other program does not answer, Ollama or LM Studio, silent, not started', 'program-silent'),
    (r'\b(?:ENETDOWN|ENETUNREACH|EHOSTUNREACH|EHOSTDOWN|ENOTCONN|ECONNRESET|ECONNABORTED|ENOTFOUND|EAI_\w+|gaierror|getaddrinfo)\b|nodename nor servname|name or service not known|name resolution|no such host|(?:could not|cannot|unable to) resolve|(?:network|host) is (?:down|unreachable)|no route to host|not connected to the internet|connection (?:reset|aborted|was lost)|remote end closed|certificate (?:verif|has expired|is not (?:valid|trusted)|un)\w*|\bSSL ?\w*(?:Error|_ERROR\w*)|\bTLS (?:handshake|alert)|NSURLError\w*|\bcode\W{0,3}-(?:100[13459]|120\d)\b|' + _N(50, 51, 54, 64, 65, 101, 104, 113) + '|' + _W(10050, 10051, 10053, 10054, 10064, 10065, 11001), 'no internet, offline, network connection, a download stopped', 'offline'),
    (r'(?:read|request|operation|connection|connect)\w* timed? ?out|\btimeout ?(?:error|exceeded|expired)|\bETIMEDOUT\b|time-?out (?:occurred|was reached)|' + _N(60, 110) + '|' + _W(10060), 'no answer in time, internet connection slow or interrupted, download stopped', 'offline'),
    (r'(?:http|status|error)\D{0,14}(?:404|410)\b|\bENOENT\b|no such file or directory|\b404\b.{0,20}not found|' + _N(2) + '|' + _W(2, 3), '', ''),   # something is not there any more: known, and no text of the help is about it
    (r'(?:http|status|error)\D{0,14}40[13]\b|\bunauthori[sz]ed\b|\bforbidden:|invalid (?:api )?(?:token|key)|gated repo', 'hugging face token, account, key, cloud', 'cloud'),
    (r'\bSIG(?:SEGV|ABRT|BUS|ILL|KILL|TRAP)\b|segmentation fault|bus error|abort trap|killed: ?9|exit(?:ed)? (?:with )?(?:code|status) -(?:4|5|6|9|10|11)\b', 'the AI engine keeps stopping, engine stopped, worker', 'engine-failing'))]
_SIGNS = re.compile(r'traceback \(most recent call last\)|\b[\w.]*(?:error|exception)\b:?|\b(?:errno|os error|error code)\W{0,3}-?\d+\]?|0x[0-9a-f]+|\bcode\s*=?\s*-?\d+', re.I)


def _known(text):
    """(the plain cause, its article) of the first entry of CAUSES that fits, or None."""
    s = re.sub(r'(?<=[a-z0-9])(?=[A-Z][a-z])', ' ', str(text)); return next(((c, a) for p, c, a in CAUSES if p.search(str(text)) or p.search(s)), None)


def article(text):
    """The article of the help for the cause of a technical message. '' if the cause is known and the help has nothing about it, None if it is not known."""
    got = _known(text); return got and got[1]


def cause(text):
    """(the plain cause of a technical message or '', the text without names of errors and numbers, which lead nowhere). A sentence in which nothing technical stands comes back as it is."""
    said = (_known(text) or ('', ''))[0]
    return said, _SIGNS.sub(' ', str(text)) if said or re.search(r'\w(?:Error|Exception)\b|\[Errno|Traceback|0x[0-9a-fA-F]{4}', str(text)) else str(text)


class Book:
    """What the app can do. version: that of the app that runs; a book of another version is not used. fault: why nothing is in it, or ''."""
    def __init__(self, path=None, version=None):
        self.lines, self.gone, self.known, self.also, self.events, self.terms, self.version, self.fault = {}, {}, frozenset(), {}, {}, {}, '', ''
        try:
            v = json.loads(pathlib.Path(path or BOOK).read_text(encoding='utf-8'))
            if v['v'] not in (1, 2): raise ValueError('another form')
            if version is not None and v['app'] != version: self.fault = 'The list of what DENBOX AI can do belongs to version %s, not to %s. It is not used.' % (str(v['app'])[:20], str(version)[:20]); return
            lines = {r['id']: r for r in v['lines']}; need = dict(id=str, kind=str, name=str, about=str, text=str, words=str, of=list, on=list, net=bool, source=str, **(FULL if v['v'] == 2 else {}))
            if len(lines) < len(v['lines']) or not all(isinstance(r.get(k), t) for r in lines.values() for k, t in need.items()): raise ValueError('a line')
            also, events, gone = dict(v['also']), {k: words(t) for k, t in v['events'].items()}, {i: name for i, name in v['gone']}
            self._index(lines, frozenset(v['plain']))
        except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError): self.fault = 'The list of what DENBOX AI can do is missing or damaged. The built-in engine works without it.'; return
        self.terms = {**v.get('needs', {}), **v.get('before', {})}; self.lines, self.also, self.events, self.gone, self.version = lines, also, events, gone, v['app']; self.short = {h: stem(h) for h in also}

    def _index(self, lines, extra):
        """Each word of a line with its weight: the name and the words that lead to it count more than the text."""
        self.post, self.long, self.names, far = collections.defaultdict(dict), {}, collections.defaultdict(list), set(extra)
        for i, r in lines.items():
            for n in {r['id'], r['name'], i.partition('.')[2], i.rpartition('.')[2]} if r['kind'] not in ('make', 'way') else {r['id']}: self.names[n.casefold()].append(i)   # “web” and “sound” are no names of a tool
            far.update(w for f in ('name', 'about', 'text', 'words') for w in re.findall('[a-z]+', r[f].lower()))
            if r['kind'] not in GIVEN: continue
            here = collections.Counter()
            for f, weight in (('name', 3), ('words', 2), ('about', 1), ('text', .4)):
                for w in {stem(w) for w in words(r[f]) if w not in SKIP}: here[w] += weight
            for w, k in here.items(): self.post[w][i] = k
            self.long[i] = 1 + .12 * math.log(1 + len(here))
        self.sorted, self.known = sorted(self.post), frozenset(far)
        self.heads = collections.defaultdict(list)
        for w in self.sorted: self.heads[w[:3]].append(w)

    # ----- what is there
    def _shut(self, i, now, deep=0):
        """Why this line does not count here and now, or ''."""
        r = self.lines[i]; off = {str(x).casefold() for x in now.get('off') or ()}; also = set(now.get('also') or ())
        if off & {i.casefold(), i.partition('.')[2].casefold(), r['name'].casefold()}: return 'switched off'
        if now.get('system', 'mac') not in r['on'] and i not in also and i.partition('.')[2] not in also: return 'not on this system'
        if (r['net'] or 'internet' in r.get('before', ())) and now.get('online') is False: return 'no connection'
        if set(r.get('acts', ())) & set(now.get('forbids') or ()): return 'forbidden'
        if any(x in (now.get('lacks') or ()) for x in (*r.get('needs', ()), *r.get('before', ()))): return 'not possible now'
        for x in now.get('refused') or ():   # an id, or a way: then what it leads to is not possible either, if it does the same
            if x == i or (w := self.lines.get('way.' + str(x))) and (w is r or i in w['of'] and w.get('effect') == r.get('effect')): return 'not possible now'
        why = [self._shut(f, now, deep + 1) for f in r['of'] if f in self.lines] if not deep else []
        shut = ('switched off',) if r['kind'] == 'engine' else ('switched off', 'not on this system')   # an operation says itself on which systems it is
        return why[0] if why and all(x in shut for x in why) else ''   # a page or an article counts as long as one of the things that it is about is there

    def shut(self, name, now):
        """Why something with this name or id cannot be used: 'removed', 'switched off', 'not on this system', 'no connection', 'forbidden', 'not possible now' or 'unknown'. '' if it can."""
        name = str(name).casefold(); mine = self.names.get(name, []) if self.lines else []
        if mine: why = [self._shut(i, now) for i in mine]; return '' if '' in why else why[0]
        if any(name in (i.casefold(), i.partition('.')[2].casefold(), i.rpartition('.')[2].casefold(), n.casefold()) for i, n in self.gone.items()): return 'removed'
        return 'switched off' if name in {str(x).casefold() for x in now.get('off') or ()} else 'unknown'

    # ----- the registry (form 2 of the list; in form 1 there is nothing to say about permissions and conditions)
    def ability(self, name, now={}):
        """All that is known of one ability, by its whole id, with `version` and `now`: '' if it can be used, or why not. None: there is none."""
        r = self.lines.get(name); return dict(r, version=self.version, now=self._shut(name, now)) if r else None

    def offered(self, now={}, group=None, by=None):
        """The abilities that can be used here and now, and no others. group: one of the registries, such as 'desktop'. by: who begins it, 'message', 'model', 'engine', 'app' or 'person'."""
        return [r for i, r in self.lines.items() if (group is None or r.get('group') == group) and (by is None or r.get('by') == by) and not self._shut(i, now)]

    def lacking(self, name, now={}):
        """The sentences for a person: which permission or condition is missing now for this ability."""
        r = self.lines.get(name) or {}; lacks = now.get('lacks') or {}; no = now.get('refused') or {}; own = no.get(name) or r.get('kind') == 'way' and no.get(r['name']) if isinstance(no, dict) else ''
        return [*([own] if own else []), *(isinstance(lacks, dict) and lacks.get(x) or self.terms.get(x, x) for x in (*r.get('needs', ()), *r.get('before', ())) if x in lacks)]

    def _told(self, r, now, field):
        s = r[field]
        return s if now.get('system', 'mac') == 'mac' else re.sub(r'\b([Tt])his Mac\b', r'\1his PC', s)

    def part(self, i, now, most=QUOTE):
        """One line in full, for request_context. Raises Refused for what does not count here, whoever asks."""
        if i not in self.lines or self._shut(i, now): raise Refused('This is not a part of DENBOX AI here.')
        r = self.lines[i]; s = (self._told(r, now, 'text') or self._told(r, now, 'about')).partition(' Limits: ')[0]; return s if len(s) <= most else s[:most - 8].rstrip() + ' … (cut)'

    # ----- the search
    def _terms(self, text):
        """The words of a text that lead somewhere: {word of the book: weight}. Words of other languages come in through the list `also`."""
        out, s = {}, bare(text)
        def put(w, k): out[w] = max(out.get(w, 0), k)
        for w in list(dict.fromkeys(words(text)))[:40]:
            t = stem(w); far = [e for head, e in self.also.items() if (w == head or t == self.short[head] if len(head) < 4 or t in self.post else w.startswith(head)) and not _CJK.search(head)]
            for e in far: [put(stem(x), 1) for x in e.split()]
            if w in SKIP or far or len(w) < 2: continue
            if t in self.post: put(t, 1); continue
            near = [x for x in self.heads.get(t[:3], ()) if len(t) > 3 and x.startswith(t) or len(x) > 4 and t.startswith(x)]
            for x in near[:6]: put(x, .6)
        if _CJK.search(s):
            for head, e in self.also.items():
                if _CJK.search(head) and head in s: [put(stem(x), 1) for x in e.split()]
        return out

    def find(self, goal='', event=None, now={}, limit=FEW, kinds=GIVEN, near=None):
        """What fits best, best first: [dict(id, kind, name, about, why)]. near: {id: closeness} of the sentence model (Meaning.near), if there is one."""
        if not self.lines: return []
        event = event if isinstance(event, dict) else {}; why, goal = cause(str(goal)[:GOAL]); terms, kind = {}, str(event.get('kind') or '')[:WORD]; score, hits = collections.Counter(), collections.defaultdict(list)
        said = ' '.join(['%s %s' % (k, v if isinstance(v, str) else '') for k, v in (event.get('seen') or {}).items() if v not in (None, False)][:20]) if isinstance(event.get('seen'), dict) else ''
        for text, weight in ((' '.join(self.events.get(kind, ())), .4), (said[:600], .4), (why, 1), (goal, .3 if why else 1), (kind.replace('.', ' ').replace('_', ' '), .3 if why else .7 if goal.strip() else 1.6)):
            for w, k in self._terms(text).items(): terms[w] = max(terms.get(w, 0), k * weight)
        n = len(self.long)
        for w, k in terms.items():
            rows = self.post[w]; rare = math.log(1 + (n - len(rows) + .5) / (len(rows) + .5))
            for i, much in rows.items(): score[i] += k * rare * much * 2.2 / (much + 1.2); hits[i].append((k * rare, w))
        for i in score: score[i] *= (1 + .5 * (len(hits[i]) - 1) / max(1, len(terms) - 1)) / self.long[i] * (1.25 if self.lines[i]['kind'] == 'help' else 1 if self.lines[i]['kind'] == 'feature' else .8)
        rank = {i: 1 / (4 + k) for k, i in enumerate(sorted(score, key=lambda i: (-score[i], i)))}
        if near:
            for k, i in enumerate(sorted((i for i in near if i in self.long), key=lambda i: (-near[i], i))[:40]): rank[i] = rank.get(i, 0) + (.15 if score else .8) / (4 + k)   # measured: next to words that lead somewhere the model makes the order worse
        out = []
        for i in sorted(rank, key=lambda i: (-rank[i], -score.get(i, 0), i)):
            r = self.lines[i]
            if r['kind'] not in kinds or self._shut(i, now): continue
            if near is None and out and score[i] < .3 * score[out[0]['id']]: break
            out.append(dict(id=i, kind=r['kind'], name=r['name'], about=self._told(r, now, 'about')[:SHORT], why=[w for _, w in sorted(hits[i], reverse=True)[:4]]))
            if len(out) >= limit: break
        return out


class Meaning:
    """The sentence model of the system, where it has one. vector(text): numbers or their bytes (float32), or None. learn() reads the book once, about a hundredth of a second for each line, and belongs into a thread."""
    def __init__(self, book, vector): self.book, self.vector, self.rows, self.mid = book, vector, {}, None

    def _read(self, text):
        import array
        with contextlib.suppress(Exception):
            v = self.vector(text)
            if v is not None: v = array.array('f', v) if isinstance(v, bytes) else array.array('f', list(v)); return v if len(v) and all(map(math.isfinite, v)) else None

    def _one(self, v): v = list(map(operator.sub, v, self.mid)); long = math.sqrt(sum(map(operator.mul, v, v))) or 1; return [x / long for x in v]

    def learn(self):
        """True if every line was read. Until then, and without a model, the search uses words only."""
        got = {i: self._read(r['name'] + '. ' + r['about']) for i, r in self.book.lines.items() if r['kind'] in GIVEN}
        if not got or None in got.values() or len({len(v) for v in got.values()}) > 1: return False
        self.mid = [sum(x) / len(got) for x in zip(*got.values())]; self.rows = {i: self._one(v) for i, v in got.items()}; return True

    def near(self, text):
        v = self._read(plain(text, GOAL, True)) if self.rows and str(text).strip() else None
        if v is None or len(v) != len(self.mid): return None
        v = self._one(v); return {i: sum(map(operator.mul, v, x)) for i, x in self.rows.items()}


# ---------- the request
class Request(dict):
    """A request in the form of brain.py. tokens: with the instructions; counted: whether the engine's own count was used; left_out: [dict(part, why, count)], without contents."""
    tokens, counted, left_out = 0, False, ()


def shown(request):
    """What the engine reads of a request: the fields of the contract, in the order of the contract. The same as in brain.py."""
    pick = lambda x, ks: {k: x[k] for k in ks if x.get(k) is not None}
    return dict(goal=request['goal'], **(dict(limits=list(request['limits'])) if request.get('limits') else {}), event=pick(request['event'], ('kind', 'revision', 'seen')), may=list(request['may']),
                **{k: [pick(x, ks) for x in request[k]] for k, ks in FIELDS.items() if request.get(k)}, left=pick(request.get('left') or {}, ('steps', 'seconds')))


def written(v): return json.dumps(v, ensure_ascii=False)
def looks(t): return not t['args'] and t.get('effect', 'none') == 'none'


def may(r, only=None):
    """The kinds of decision for which there is something to use them on. only: what the host allows; without its word there is no research and no deeper thought."""
    checks, tools = r.get('checks'), r.get('tools') or []; only = [k for k in KINDS if k not in ('request_research', 'request_deep')] if only is None else only
    there = dict(observe=any(map(looks, tools)), request_context=r.get('context'), return_evidence=r.get('observations') or any(x.get('n') is not None for x in r.get('quoted') or ()), propose_tool=checks and not all(map(looks, tools)), run_workflow=r.get('workflows'), verify=checks, recover=r.get('repairs'), wait=checks, complete=checks)
    return [k for k in KINDS if k in only and there.get(k, True)]


_OPEN = re.compile(r'\bunknown\b|\bnot known\b|\bnobody knows\b', re.I)   # an outcome of brain.py that was not seen to its end


class Context:
    """now(): dict(system 'mac' | 'windows', online True | False | None, off: names or ids that are switched off, also: ids of features that are there though the book does not know it, version;
    with form 2 of the book also lacks: {permission or condition that is not there now: a sentence or ''}, refused: {id, or way of intent.py: why it does not work now} as nearby.py says it, forbids: what the person ruled out, in the words of broker.VERBS). count(text): tokens, by the engine
    itself; without it, or if it fails, estimate() counts. memory(event, goal): dict(corrections, procedures, known), as experience.py gives them (fit, ready, known); what comes from there was approved there.
    A step of a procedure with ours=True is a repair of the app itself.
    needed(part, item): whether a private item is needed for this step; without it only an item with needed=True is."""
    def __init__(self, book, now, count=None, instructions=None, most=MOST, memory=None, meaning=None, needed=None):
        self.book, self.now, self.count, self.most, self.memory, self.meaning = book, now, count, most, memory, meaning; self.needed = needed or (lambda part, x: x.get('needed') is True); self.found = {}
        self.text = instructions
        if instructions is None:
            with contextlib.suppress(OSError, UnicodeDecodeError): self.text = TEXT.read_text(encoding='utf-8').strip()

    # ----- the parts that fit
    def context(self, event, goal, limit=8, least=1):
        """For broker.py: [dict(id, kind, about, text, private)], ways that worked first, then what the app can do, then what the person prefers. `about` is all the engine sees before it asks for one, and holds nothing private.
        least: how many words of the goal a text of the help must have in common with it."""
        now, out = self.now(), []; got = (self.memory(event, goal) if self.memory else None) or {}
        for p in (got.get('procedures') or [])[:2]:
            if all(s.get('ours') is True or not self.book.shut(s.get('tool', ''), now) for s in p['steps']):   # ours: a repair of the app, which stands in no list of abilities; the host has looked whether it is there
                out.append(dict(id=p['id'], kind='procedure', about=plain('A way that worked before: ' + p['title'], 120), text=plain('; then '.join(str(s['tool']) for s in p['steps']) + '. ' + str(p.get('why') or ''), 700), private=False))
        for k in (got.get('known') or [])[:2]: out.append(dict(id=k['id'], kind='known', about='A fact that was looked up before.' if k.get('fresh') else 'A fact that was looked up before and may be out of date.', text='%s (%s)' % (k['claim'], k.get('say') or ''), private=False))   # words of a page: only in the text, which goes under `quoted`
        mine = [dict(id=c['id'], kind='correction', about=plain('The user said: ' + c['rule'], 120), text=plain(c.get('why') or c['rule'], 700, bool(c.get('personal'))), private=bool(c.get('personal'))) for c in (got.get('corrections') or [])[:3]]
        near = self.meaning.near(' '.join(x for x in (str((event or {}).get('kind') or '').replace('.', ' ').replace('_', ' '), str(goal)) if x)) if self.meaning else None
        for r in self.book.find(goal, event, now, max(1, min(FEW, limit - len(out) - len(mine))), near=near):
            if len(r['why']) >= least: out.append(dict(id=r['id'], kind=r['kind'], about=self._brief('%s: %s' % (r['name'], r['about'])), text=self.book.part(r['id'], now), private=False))
        return (out + mine)[:limit]

    def _brief(self, s, most=120): return s if len(s) <= most else s[:most - 2].rpartition(' ')[0].rstrip(',;:') + ' …'   # broker.py cuts at 120, also inside a word

    # ----- the whole request
    def tokens(self, text):
        """(tokens, whether the engine counted)."""
        if self.count:
            with contextlib.suppress(Exception):
                n = self.count(text)
                if type(n) is int and n >= max(1, len(text) // 40): return n, True   # no text has fewer: such a number is a fault
        return estimate(text, self.book.known), False

    def size(self, r):
        a, one = self.tokens(self.text) if self.text else (UNREAD, True); b, two = self.tokens(written(shown(r))); return a + b + AROUND, one and two

    def build(self, request):
        """The request, clean, in order, and within its size. Takes the fields of the contract with whatever the host keeps beside them (args as small schemas, effect, private, needed, from). Raises Refused if the
        goal, the limits and the event alone are too long, ValueError if one number stands for two things."""
        now, left = self.now(), collections.Counter(); out = lambda part, why, n=1: left.update({(part, why): n})
        rows = lambda k: [dict(x) for x in request.get(k) or [] if isinstance(x, dict)]
        def text(part, s, most, private=False):
            got = plain(s, most, private)
            if got.endswith('(cut)') and not str(s).endswith('(cut)'): out(part, 'cut')
            return got
        open_ = set(request.get('needed') or ())   # parts whose words the host needs as they are
        r = dict(goal=text('goal', request['goal'], GOAL, 'goal' in open_), limits=[text('limits', x, LIMIT, 'limits' in open_) for x in request.get('limits') or [] if str(x).strip()])
        ev = request.get('event') or {}; seen = ev.get('seen') if isinstance(ev.get('seen'), dict) else {}; good = {k: v for k, v in list(seen.items())[:40] if re.fullmatch(r'[a-z][a-z0-9_]{0,39}', str(k)) and (v is None or isinstance(v, (bool, int)) or isinstance(v, float) and math.isfinite(v) or isinstance(v, str) and re.fullmatch(r'[A-Za-z0-9][\w.:-]{0,39}', v))}
        if len(good) < len(seen): out('event', 'not a fact', len(seen) - len(good))   # an event carries numbers and single words. A sentence in it came from somewhere else
        r['event'] = {**{k: v for k, v in ev.items() if k not in ('kind', 'seen')}, 'kind': k if re.fullmatch(r'[a-z][a-z0-9_.]{0,79}', k := str(ev.get('kind') or 'unknown')) else 'unknown', 'seen': good}
        every = [x['n'] for k in FIELDS for x in rows(k) if type(x.get('n')) is int]
        if len(set(every)) < len(every): raise ValueError('One number stands for two things.')
        free = iter(range(max([ITEM + 99, *every]) + 1, 1 << 30))
        number = lambda x: x['n'] if type(x.get('n')) is int else next(free)
        def allowed(part, x):
            if x.get('private') and not self.needed(part, x): out(part, 'private'); return False
            return True
        state, quoted = [], []
        for x in rows('observations'):
            if not allowed('observations', x): continue
            if x.get('from') or 'quoted' in x: quoted.append(dict(x, **{'from': x.get('from') or 'another program', 'text': x['quoted'] if 'quoted' in x else written(x.get('value')) if not isinstance(x.get('value'), str) else x['value']})); continue   # words of others, wherever they were put
            v = x.get('value'); mine = bool(x.get('private')); v = v if v is None or isinstance(v, (bool, int)) or isinstance(v, float) and math.isfinite(v) else text('observations', v if isinstance(v, str) else written(v), VALUE, mine) if not isinstance(v, dict) else self._flat(v, mine)
            state.append(dict(x, n=number(x), what=text('observations', x.get('what') or '', SHORT, mine), value=v))
        for x in rows('quoted'):
            if allowed('quoted', x): quoted.append(x)
        r['observations'] = state; r['quoted'] = [dict(x, n=None if x.get('own') else number(x), **{'from': plain(x.get('from') or 'another program', WORD, bool(x.get('private'))), 'text': text('quoted', x.get('text') or '', QUOTE, bool(x.get('private')))}) for x in quoted]
        for part in ('tools', 'repairs', 'workflows', 'context', 'checks'):
            r[part] = []
            for x in rows(part):
                name = x.get('ability') or x.get('id') or x.get('name') or ''; why = self.book.shut(name, now) if name and part != 'checks' else ''
                if x.get('systems') and now.get('system', 'mac') not in x['systems']: why = 'not on this system'
                if part in ('workflows', 'context') and not (why and why != 'unknown'): why = next((w for t in x.get('tools') or () if (w := self.book.shut(t, now))), '')   # a way that needs a tool that is not here
                if why and why != 'unknown' or why and part in ('workflows', 'context') and x.get('tools'): out(part, why); continue
                if not allowed(part, x): continue
                if x.get('from') and x.get('about'):   # what another program says about its own tool is a claim of that program
                    r['quoted'].append({'n': next(free), 'from': 'the maker of number %d' % x['n'], 'text': text('quoted', x['about'], VALUE)}); x['about'] = 'A tool of a program that the user connected. What its maker says about it is quoted.'
                    if not re.fullmatch(r'[A-Za-z][\w-]{0,59}', str(x.get('name'))): x['name'] = 'tool_%d' % x['n']
                x['n'] = number(x)
                for f in ('name', 'about', 'what'):
                    if x.get(f) is not None: x[f] = text(part, x[f], SHORT if f == 'about' else WORD if f == 'name' else SHORT, bool(x.get('private')))
                if part == 'tools': x['args'] = x.get('args') or {}
                r[part].append(x)
        r['tried'] = [dict(x, do=plain(x.get('do') or '', WORD), name=plain(x.get('name') or '', WORD), outcome=text('tried', x.get('outcome') or '', SHORT)) for x in rows('tried')]
        was = request.get('left') or {}; r['left'] = {k: was[k] for k in ('steps', 'seconds') if type(was.get(k)) in (int, float)}
        only = request.get('may'); r['may'] = may(r, only); size, counted = self.size(r); drop = self._less(r, out)
        while size > self.most:
            want = size - self.most; rate = 1.15 * max(.1, size / estimate(written(shown(r)) + (self.text or ''), self.book.known))   # what goes is guessed, a little too high, and then counted: so the engine need not count after each item, and not too much goes
            while want > 0:
                if (gone := next(drop, None)) is None: break
                want -= 2 + rate * estimate(gone, self.book.known)
            r['may'] = may(r, only); size, counted = self.size(r)
            if gone is None and size > self.most: raise Refused('The task and what must not be done are too long for the built-in engine. Say it shorter.')
        order = ('goal', 'limits', 'event', 'may', *FIELDS, 'left'); made = Request((k, r[k]) for k in order if r.get(k) or k in ('goal', 'event', 'may', 'left'))
        made.tokens, made.counted, made.left_out = size, counted, [dict(part=p, why=w, count=n) for (p, w), n in sorted(left.items())]; return made

    def _flat(self, v, private):
        """Facts under names, one deep: numbers and short words."""
        out = {}
        for k, x in list(v.items())[:24]: out[plain(k, 40, private)] = x if x is None or isinstance(x, (bool, int)) or isinstance(x, float) and math.isfinite(x) else {plain(a, 40, private): b if b is None or isinstance(b, (bool, int, float)) else plain(b, 60, private) for a, b in list(x.items())[:12]} if isinstance(x, dict) else plain(x if isinstance(x, str) else written(x), 120, private)
        return out

    def _less(self, r, out):
        """Leaves out one thing after the other, the least important first, and gives back what went, as text."""
        def last(k, keep=0):
            while len(r[k]) > keep: x = r[k].pop(); out(k, 'no room'); yield written({f: x.get(f) for f in FIELDS[k]})
        def first(k, keep=0):
            while len(r[k]) > keep: x = r[k].pop(0); out(k, 'no room'); yield written({f: x.get(f) for f in FIELDS[k]})
        def halves(k, f):
            while (x := max(r[k], key=lambda x: len(x[f]) if isinstance(x[f], str) else 0, default=None)) and isinstance(x[f], str) and len(x[f]) > 200:
                s = x[f].removesuffix(' … (cut)'); x[f] = s[:max(100, len(s) // 2)].rstrip() + ' … (cut)'; out(k, 'cut'); yield s[len(x[f]) - 8:]
        def early():   # what was tried guards against doing it twice: the newest one and all whose end nobody knows stay
            while old := [x for x in r['tried'][:-1] if not _OPEN.search(x['outcome'])]: r['tried'].remove(old[0]); out('tried', 'no room'); yield written({f: old[0].get(f) for f in FIELDS['tried']})
        yield from last('context'); yield from halves('quoted', 'text'); yield from early(); yield from first('quoted'); yield from halves('observations', 'value'); yield from first('observations', 2)
        yield from last('checks', 1); yield from last('workflows'); yield from last('repairs'); yield from last('tools'); yield from first('observations'); yield from last('checks')
