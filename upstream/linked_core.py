"""The state of a Linked Artifacts project (schema 1) and everything that changes it. Pure functions on plain JSON values: no files,
no database, no model. A value is a string read into Decimal, never a float. An artifact renders from `shown`, the values the
owner last accepted for it, so a changed fact never rewrites a document by itself."""
import copy, decimal, functools, pathlib, re, runpy

F = runpy.run_path(str(pathlib.Path(__file__).with_name('linked_formula.py')))
X = runpy.run_path(str(pathlib.Path(__file__).with_name('linked_extract.py')))
_lines = X['_lines']   # sources are numbered as they were read
D, Cycle = decimal.Decimal, F['Cycle']
SCHEMA = 1
MIGRATIONS = {}   # {schema: function to the next one}
NOUN = 'people'
FORMATS = {'money': 'money', 'int': 'number', 'decimal': 'number'}
BASES = ('per_head', 'once')
SAID = {'head': 'per_head'}   # how linked_extract names it
PLACEHOLDERS = ('count', 'price', 'revenue', 'per_head', 'fixed', 'total', 'surplus', 'surplus_word', 'min_tickets', 'title', 'date', 'time', 'place')
COMPUTED = (('revenue', 'Ticket revenue', 'money'), ('per_head', 'Cost per person', 'money'), ('fixed', 'Fixed costs', 'money'), ('total', 'Total cost', 'money'),
            ('surplus', 'Projected surplus', 'money'), ('min_tickets', 'Minimum tickets to cover costs', 'int'), ('surplus_word', 'Surplus or shortfall', 'text'))


def _n(i): return int(i[1:])


def _new(state, kind):
    n = state['next'][kind]; state['next'][kind] = n + 1
    return kind + str(n)


def _role(state, role): return next((i for i, f in state['fields'].items() if f['role'] == role), None)


def why_missing(f):
    """Why a sum or a line has no value while this field has none. A cost keeps its name as written."""
    return 'Needs the amount of “%s”' % f['label'] if f['role'] == 'cost' else 'Needs ' + f['label'].lower()


def _anchor(f):
    """The line that a value answers for: the one it was read from, or for a value of the owner the one that was there when they gave it. None when there is none."""
    ref = f.get('ref') or f.get('against') or (f.get('original') or {}).get('ref')
    return ref if ref and ref.get('line') else None


def _costs(state): return sorted((i for i, f in state['fields'].items() if f['role'] == 'cost'), key=_n)


# ---- values ----

def read_value(kind, text, currency):
    """The stored form of what was typed or extracted; None for nothing; ValueError when it is not of this kind."""
    if text is None: return None
    if not isinstance(text, str): raise ValueError('A value must be text.')
    text = text.strip()
    if not text: return None
    if kind in ('text', 'date', 'time'):
        if len(text) > 500: raise ValueError('This text is too long.')
        return text
    bare = text
    if kind == 'money':
        for mark in (currency.get('code'), currency.get('sign')):
            if mark and mark.strip(): bare = bare.removeprefix(mark.strip()).removesuffix(mark.strip()).strip()
        # the same currency written another way: 'रु ७५०', '25 euros', 'Rs. 500/-'
        own = (currency.get('code') or currency.get('sign') or '').strip()
        while m := re.match(X['MARK'], bare) or re.search(r'(?:%s)$' % X['MARK'], bare):
            if not own: raise ValueError('“%s” names a currency, and the files of this project name none. Write only the number.' % text[:40])
            if X['_currency'](X['_marks'](m[0]) + [own])[1]: raise ValueError('“%s” is in another currency than this project (%s).' % (text[:40], own))
            bare = (bare[:m.start()] + bare[m.end():]).strip()
        bare = re.sub(r'\s*/-$', '', bare)
    elif kind == 'int' and re.fullmatch(X['HEADS'], bare) and not bare.isdigit(): bare = re.sub(r'\D', '', bare)   # '2.000' is two thousand, as in a brief
    if kind == 'money' and currency['places'] < 3 and re.fullmatch(r'[1-9]\d{0,2}(\.\d{3})+', bare):
        raise ValueError('“%s” could be read two ways. Write it without the dot, or with two decimals.' % text[:40])
    if re.fullmatch(r'\d{1,3}(,\d{2,3})*,\d{3}(\.\d+)?', bare): bare = bare.replace(',', '')
    if not re.fullmatch(r'\d{1,15}(\.\d{1,9})?', bare): raise ValueError('“%s” is not a number that can be used here.' % text[:40])
    n = D(bare)
    if kind == 'int':
        if n != n.to_integral_value(): raise ValueError('This must be a whole number.')
        return str(int(n))
    return _store(kind, n, currency)


def _store(kind, n, currency):
    if kind == 'money': return format(n.quantize(D(1).scaleb(-currency['places']), decimal.ROUND_HALF_UP), 'f')
    if kind == 'int': return str(int(n))
    return format(n, 'f')


def money(value, currency):
    n = D(value); a = abs(n)
    text = format(a, ',.0f' if a == a.to_integral_value() else ',.%df' % currency['places'])
    sign = currency.get('sign') or currency.get('code') or ''
    return ('-' if n < 0 else '') + sign + (' ' if sign[-1:].isalpha() else '') + text


# ---- formulas ----

def _formulas(state):
    """Writes the recipe's formulas for the costs there are now."""
    ids = {f['role']: i for i, f in state['fields'].items()}
    costs = _costs(state); unknown = [state['fields'][i] for i in costs if state['fields'][i].get('basis') not in BASES]
    of = lambda basis: 'sum(%s)' % ', '.join(i for i in costs if state['fields'][i].get('basis') == basis)
    text = {'revenue': '{count} * {price}', 'total': '{fixed} + {per_head} * {count}', 'surplus': '{revenue} - {total}',
            'min_tickets': 'breakeven({price}, {per_head}, {fixed})', 'surplus_word': 'when({surplus} >= 0, "surplus", "shortfall")'}
    for role, template in text.items(): state['fields'][ids[role]]['formula'] = template.format(**ids)
    for role, basis in (('per_head', 'per_head'), ('fixed', 'once')):
        f = state['fields'][ids[role]]; f['formula'] = of(basis); f.pop('blocked', None)
        if not costs: f['blocked'] = 'Needs the costs'
        elif unknown: f['blocked'] = ('Needs you to remove the line “%s”, or say how it is paid' if unknown[0].get('total_row') else 'Needs to know whether %s is paid per person or once') % unknown[0]['label']


def recompute(state, changed=None):
    """Works out the computed fields that depend on `changed` (all of them for None), in order. Returns the ids whose value changed."""
    fields = state['fields']; out = set(); dirty = set(fields if changed is None else changed)
    for i in F['order'](fields):
        f = fields[i]
        if not f.get('formula'): continue
        needs = F['refs'](f['formula'])
        if i not in dirty and not needs & dirty: continue
        dirty.add(i); values = {}
        for n in needs:
            g = fields.get(n)
            if not g: values[n] = F['Result'](None, 'Needs a value that was removed', True)
            elif g['value'] is None:
                values[n] = F['Result'](None, g.get('reason') or why_missing(g), 'none' not in g or g['none'] == 'missing')
            else: values[n] = g['value'] if g['type'] in ('text', 'date', 'time') else D(g['value'])
        r = F['Result'](None, f['blocked'], True) if f.get('blocked') else F['evaluate'](f['formula'], values)
        before = f['value']; f.pop('reason', None); f.pop('none', None)
        if r.value is None:
            f['value'] = None; f['none'] = 'missing' if r.missing else 'error'; f['reason'] = r.reason
            if f['role'] == 'min_tickets' and not r.missing:
                p, v, x = (money(values[_role(state, k)], state['currency']) for k in ('price', 'per_head', 'fixed'))
                f['reason'] = ('Each ticket at %s does not cover its per-person cost %s, so no number of tickets covers the fixed cost %s.' % (p, v, x) if D(values[_role(state, 'fixed')])
                               else 'Each ticket at %s does not cover its per-person cost %s, so every ticket adds to the loss.' % (p, v))
        else: f['value'] = r.value if f['type'] == 'text' else _store(f['type'], r.value, state['currency'])
        if f['value'] != before: out.add(i)
    return out


# ---- building ----

def _get(thing, key, default=None):
    v = thing.get(key) if isinstance(thing, dict) else getattr(thing, key, None)
    return default if v is None else v


def _ref(ref): return None if not ref else {'source': ref['source'], 'line': ref.get('line'), 'col': ref.get('col'), 'quote': ref.get('quote', ''), **({'text': ref['text']} if 'text' in ref else {})}


def _reading(state, kind, given):
    """(value, its reference, candidates) of what extraction found. What cannot be read is left missing, never guessed."""
    def read(v):
        try: return read_value(kind, v if v is None or isinstance(v, str) else str(v), state['currency'])
        except ValueError: return None
    value = read(_get(given, 'value')) if given else None
    candidates = [{'value': read(c.get('value')), 'ref': _ref(c.get('ref'))} for c in (_get(given, 'candidates', []) if given else [])]
    candidates = [c for c in candidates if c['value'] is not None]
    if len({c['value'] for c in candidates}) > 1 and (_get(given, 'status') == 'conflict' or value is None): value = None
    return value, _ref(_get(given, 'ref')) if value is not None else None, candidates


def _field(state, role, label, kind, unit, given):
    value, ref, candidates = _reading(state, kind, given)
    i = _new(state, 'f')
    state['fields'][i] = {'role': role, 'label': label, 'type': kind, 'unit': unit, 'value': value,
                          'origin': (_get(given, 'origin', 'extracted' if ref else 'supplied')) if given else 'supplied', 'ref': ref, 'candidates': candidates}
    if given and value is None and not candidates:   # what the file says there, and why it is not used
        if _get(given, 'ref'): state['fields'][i]['against'] = _ref(_get(given, 'ref'))
        if _get(given, 'note'): state['fields'][i]['note'] = str(_get(given, 'note'))[:200]
    return i


def _parts(state, template, noun):
    """'{count} guests' into literal parts and field references. A placeholder without a field stays as it is."""
    if noun and not X['DEVA'].search(noun): template = template.replace('{noun}का', '{noun} का')
    out = []
    for k, piece in enumerate(re.split(r'\{(\w+)\}', template.replace('{noun}', noun))):
        i = _role(state, piece) if k % 2 and piece in PLACEHOLDERS else None
        if i: out.append({'f': i, 'as': FORMATS.get(state['fields'][i]['type'], 'text')})
        elif k % 2: out.append({'t': '{%s}' % piece})
        elif piece: out.append({'t': piece})
    return out


def _block(state, artifact, role, parts, pinned=False):
    b = _new(state, 'b'); artifact['blocks'].append({'id': b, 'role': role, 'parts': parts, 'pinned': pinned})
    return b


ENGLISH = {'the', 'and', 'of', 'at', 'on', 'for', 'per', 'each', 'to', 'with', 'is', 'are', 'by', 'people', 'guests', 'person'}
FOREIGN = {'de', 'la', 'el', 'los', 'las', 'del', 'por', 'para', 'con', 'y', 'le', 'les', 'des', 'du', 'et', 'pour', 'avec', 'und', 'der', 'das', 'mit', 'für', 'um', 'uhr', 'pro', 'il', 'di', 'och', 'med', 'på', 'og',
           'til', 'en', 'een', 'het', 'voor', 'van', 'met', 'com', 'e', 'ao', 'às', 'à', 'au', 'zum', 'zur', 'im', 'w', 'na', 've', 'için'}


def language(texts):
    """'en', 'ne' (written in Devanagari) or '' for another one, by the letters and the small words of the texts. English when they say too little."""
    text = ' '.join(t for t in texts if isinstance(t, str))[:20000]; letters = [c for c in text if c.isalpha()]; share = lambda a, b: sum(a <= ord(c) <= b for c in letters) / len(letters) if letters else 0
    if share(0x900, 0x97f) > .4: return 'ne'
    if letters and share(0, 0x24f) + share(0x1e00, 0x1eff) < .5: return ''
    words = re.findall(r'[^\W\d_]+', text.casefold()); return '' if sum(w in FOREIGN for w in words) > 2 * sum(w in ENGLISH for w in words) else 'en'


# The words that DENBOX writes itself, by the language of the brief. How a price and a time are joined to the rest of a line: '' has no word at all there,
# rather than one of the wrong language
TEXTS = {'en': {'when': '{date}{time}{place}', 'at': ' at {time}', 'price': '{price} each', 'guests': 'A table for {count} {noun}', 'counted': '{count} {noun} at {price} each', 'numbers': 'The numbers',
                'revenue': 'Ticket revenue: {revenue}', 'total': 'Total cost: {total}', 'lands': 'Where it lands', 'surplus': 'Projected {surplus_word}: {surplus}', 'tickets': 'Tickets needed to cover costs: {min_tickets}'},
         'ne': {'at': ', {time}', 'price': 'प्रति व्यक्ति {price}', 'guests': '{count} {noun}का लागि निम्तो', 'counted': '{count} {noun}, प्रति व्यक्ति {price}', 'numbers': 'हिसाब',
                'revenue': 'टिकट आम्दानी: {revenue}', 'total': 'जम्मा खर्च: {total}', 'lands': 'नतिजा', 'surplus': 'अनुमानित {surplus_word}: {surplus}', 'tickets': 'खर्च उठाउन चाहिने टिकट: {min_tickets}'}}
TEXTS[''] = dict(TEXTS['en'], at=', {time}', price='{price}', counted='{count} {noun}, {price}')
LINES = [k for k in TEXTS['en'] if k not in ('when', 'at')]
# What the documents call things, for linked_export.py and the page. The state and the form keep the names of COMPUTED
WORDS = {'en': {'budget': 'Budget', 'amount': 'Amount', 'per_head': 'per person', 'once': 'once', 'unknown': 'not known', 'none': 'No break-even', 'input': 'Input', 'value': 'Value', 'cost': 'Cost', 'charged': 'Charged',
                'ask': 'per person or once?', 'surplus': 'surplus', 'shortfall': 'shortfall', 'result': 'result', 'labels': {}},
         'ne': {'budget': 'बजेट', 'amount': 'रकम', 'per_head': 'प्रति व्यक्ति', 'once': 'एकमुष्ट', 'unknown': 'थाहा छैन', 'none': 'खर्च उठ्दैन', 'input': 'विवरण', 'value': 'मान', 'cost': 'खर्च', 'charged': 'भुक्तानी',
                'ask': 'प्रति व्यक्ति कि एकमुष्ट?', 'surplus': 'बचत', 'shortfall': 'घाटा', 'result': 'नतिजा',
                'labels': {'count': 'पाहुना संख्या', 'price': 'टिकट मूल्य', 'revenue': 'टिकट आम्दानी', 'per_head': 'प्रति व्यक्ति खर्च', 'fixed': 'एकमुष्ट खर्च', 'total': 'जम्मा खर्च', 'surplus': 'अनुमानित बचत',
                           'min_tickets': 'खर्च उठाउन चाहिने न्यूनतम टिकट', 'title': 'शीर्षक', 'date': 'मिति', 'time': 'समय', 'place': 'स्थान'}}}


def words(artifact): return WORDS['ne' if (artifact or {}).get('language') == 'ne' else 'en']


def said(f, artifact):
    """What a document calls a value."""
    return words(artifact)['labels'].get(f['role']) or f['label']


def _noun(state, language):
    """The word for the people who come: the one of the brief, or in the other language a word of that one."""
    unit = state['fields'][_role(state, 'count')].get('unit') or NOUN
    if state.get('written', language) == language or bool(X['DEVA'].search(unit)) == (language == 'ne'): return unit
    return 'पाहुना' if language == 'ne' else 'guests'


def _when(state, language, extra):
    """The line of the day, with the time and the place that are in `extra`."""
    t = TEXTS[language]
    return _parts(state, '{date}' + (t['at'] if 'time' in extra else '') + (', {place}' if 'place' in extra else ''), '')


def _fresh(state, artifact):
    """{block: parts} of the lines DENBOX wrote itself that would read otherwise now: the time or the place was filled in or taken out, or the
    language was changed. A line that the owner or the model worded is never one of them, nor is a pinned one."""
    out = {}; now = state.get('language'); mine = artifact.get('language'); before = [mine] if mine in TEXTS else list(TEXTS)
    given = lambda r: (f := state['fields'].get(_role(state, r))) and (f['value'] is not None or f.get('candidates'))
    for b in artifact.get('blocks', []):
        if b['pinned'] or not any('f' in p for p in b['parts']) and b['role'] != 'heading': continue
        to = None; roles = {state['fields'][p['f']]['role'] for p in b['parts'] if p.get('f') in state['fields']}
        if 'date' in roles:
            for lang in before:
                if b['parts'] == _when(state, lang, roles):
                    others = {state['fields'][p['f']]['role'] for o in artifact['blocks'] if o is not b and not o['pinned'] for p in o['parts'] if p.get('f') in state['fields']}
                    # a line of the day alone reads the same in each language: what the other lines say tells which it is
                    to = _when(state, now if now in TEXTS else mine if mine in TEXTS else _guessed(state, artifact) if roles == {'date'} else lang, {r for r in ('time', 'place') if given(r) and (r in roles or r not in others)}); break
        elif now in TEXTS:
            key = next(((lang, k) for lang in before for k in LINES if b['parts'] == _parts(state, TEXTS[lang][k], _noun(state, lang))), None)
            if key: to = _parts(state, TEXTS[now][key[1]], _noun(state, now))
        if to is not None and to != b['parts']: out[b['id']] = to
    return out


def _guessed(state, artifact):
    """The language of a document that was made before it was written down, by its line of the price."""
    text = ' '.join(p.get('t', '') for a in state['artifacts'].values() for b in a.get('blocks', []) for p in b['parts'])
    return 'ne' if X['DEVA'].search(text) else 'en' if re.search(r'\b(?:each|at)\b', text) else ''


def build(draft, wording=None):
    """A new state from the Draft of linked_extract.py (its form is told there); `sources` in it, [{key}], also lists those that gave
    no value; `language`, as language() names it, is that of the sources. wording: {invitation: [line], slides: [{title, lines}] * 3} with {placeholders}, as validate_wording() gives it;
    a part that is not there gets the neutral template."""
    given = _get(draft, 'fields', {}); costs = _get(draft, 'costs', []); wording = wording or {}
    currency = {'code': '', 'sign': '', 'places': 2, **_get(draft, 'currency', {})}
    state = {'schema': SCHEMA, 'recipe': 'priced_gathering', 'currency': currency, 'next': {'s': 1, 'f': 1, 'b': 1}, 'sources': {}, 'fields': {}, 'artifacts': {}}
    language = _get(draft, 'language') if _get(draft, 'language') in TEXTS else 'en'; texts = TEXTS[language]; state['language'] = state['written'] = language
    noun = str(_get(given.get('count'), 'unit') or NOUN)[:40] if given.get('count') else NOUN
    if language == 'ne' and noun == NOUN: noun = 'पाहुना'
    _field(state, 'count', 'People' if X['DEVA'].search(noun) else noun[:1].upper() + noun[1:], 'int', noun, given.get('count'))
    _field(state, 'price', 'Ticket price', 'money', currency['code'], given.get('price'))
    for role, label, kind in (('title', 'Title', 'text'), ('date', 'Date', 'date'), ('time', 'Time', 'time')): _field(state, role, label, kind, '', given.get(role))
    place = given.get('place')   # optional: there is no such field when nothing states one
    if place and (_get(place, 'value') or _get(place, 'candidates')): _field(state, 'place', 'Place', 'text', '', place)
    for c in costs:
        i = _field(state, 'cost', str(_get(c, 'label') or 'Cost')[:120], 'money', currency['code'], c)
        basis = SAID.get(_get(c, 'basis'), _get(c, 'basis'))
        state['fields'][i]['basis'] = basis if basis in BASES else None
        if _get(c, 'total_row'): state['fields'][i]['total_row'] = True
        if _get(c, 'note'): state['fields'][i]['note'] = str(_get(c, 'note'))[:200]
    for role, label, kind in COMPUTED:
        i = _new(state, 'f')
        state['fields'][i] = {'role': role, 'label': label, 'type': kind, 'unit': currency['code'] if kind == 'money' else '', 'value': None, 'origin': 'computed'}
    _formulas(state); recompute(state)
    refs = [f.get('ref') for f in state['fields'].values()] + [c['ref'] for f in state['fields'].values() for c in f.get('candidates', [])]
    keys = sorted({s['key'] for s in _get(draft, 'sources', [])} | {r['source'] for r in refs if r}, key=_n)
    state['sources'] = {k: {'row': 0} for k in keys}   # 0: not yet stored. None: removed
    state['next']['s'] = 1 + max((_n(k) for k in keys), default=0)

    noun = _noun(state, language)
    lines = lambda templates: [_parts(state, t, noun) for t in templates if isinstance(t, str) and t.strip()]
    head = _parts(state, '{title}', noun)
    when = _when(state, language, {r for r in ('time', 'place') if (f := state['fields'].get(_role(state, r))) and (f['value'] is not None or f['candidates'])})
    inv = {'kind': 'invitation', 'style': {'face': 'serif', 'accent': '#7a3b2e', 'align': 'center'}, 'blocks': []}
    _block(state, inv, 'title', head)
    _block(state, inv, 'when', when)
    for parts in lines(wording.get('invitation') or []) or lines([texts['guests']]): _block(state, inv, 'line', parts)
    _block(state, inv, 'price', _parts(state, texts['price'], noun))
    pinned = _get(given.get('pinned'), 'value') if given.get('pinned') else None
    if pinned: _block(state, inv, 'pinned', [{'t': str(pinned)}], True)
    deck = {'kind': 'slides', 'style': dict(inv['style']), 'blocks': [], 'slides': []}
    neutral = ('', ()), (texts['numbers'], ('counted', 'revenue', 'total')), (texts['lands'], ('surplus', 'tickets'))
    asked = wording.get('slides') or []
    for k, (heading, body) in enumerate(neutral):
        w = asked[k] if k < len(asked) else None
        w = {'lines': [w]} if isinstance(w, str) else w or {}
        ids = [_block(state, deck, 'heading', (lines([w.get('title')]) or lines([heading]) or [head])[0])]
        ids += [_block(state, deck, 'body', parts) for parts in lines(w.get('lines') or []) or (lines([texts[b] for b in body]) if body else [list(when)])]
        deck['slides'].append(ids)
    state['artifacts'] = {'a1': inv, 'a2': {'kind': 'budget'}, 'a3': deck}
    for a in state['artifacts'].values(): a['language'] = language; _take(state, a)
    return state


def titled(state):
    """The state with the title of its documents taken from the Title: a project made before that kept the words themselves. A heading that says
    something else, or is pinned, stays as it is."""
    new = None; title = _role(state, 'title'); f = state['fields'].get(title) or {}
    had = {v for v in (f.get('value'), (f.get('original') or {}).get('value')) if v}
    for i, a in state['artifacts'].items():
        for n, b in enumerate(a.get('blocks', [])):
            if b['role'] not in ('title', 'heading') or b['pinned'] or len(b['parts']) != 1 or b['parts'][0].get('t') not in had or n: continue
            new = new or copy.deepcopy(state); mine = new['artifacts'][i]
            mine['blocks'][n]['parts'] = [{'f': title, 'as': 'text'}]; mine['shown'].setdefault(title, b['parts'][0]['t'])
            if mine['shown'][title] != b['parts'][0]['t']: mine['blocks'][n]['shown'] = {title: b['parts'][0]['t']}
    return new or state


def upgrade(state):
    """The state with what later versions of this module added to schema 1, for a project of any age: a title that follows its field, and a field for
    the place, which is f0 so that it is the same one in every revision. What the documents show stays as it is. A state in which nothing is missing comes back as it was given."""
    new = None
    if not _role(state, 'place') and _role(state, 'time'):
        new = copy.deepcopy(state); new['fields']['f0'] = {'role': 'place', 'label': 'Place', 'type': 'text', 'unit': '', 'value': None, 'origin': 'supplied', 'ref': None, 'candidates': []}
    new = titled(new or state); new = None if new is state else new
    least = _role(state, 'min_tickets')
    if least and state['fields'][least]['value'] == '0':   # it was 0 also where every ticket loses
        new = new or copy.deepcopy(state)
        if not recompute(new, {_role(new, 'per_head')}) and new == state: new = None
    return new or state


# ---- artifacts ----

def _rows(state, artifact):
    ids = [_role(state, 'count'), _role(state, 'price'), _role(state, 'revenue'), *_costs(state),
           *(_role(state, r) for r in ('per_head', 'fixed', 'total', 'surplus', 'min_tickets'))]
    return [{'f': i, 'label': said(state['fields'][i], artifact), **({'basis': state['fields'][i]['basis']} if state['fields'][i]['role'] == 'cost' else {})} for i in ids]


def _used(state, artifact):
    if artifact['kind'] == 'budget': return [r['f'] for r in _rows(state, artifact)]
    return [p['f'] for b in artifact['blocks'] if not b['pinned'] for p in b['parts'] if 'f' in p]


def _value(state, i): return state['fields'][i]['value'] if i in state['fields'] else None


def _none(state, i): return (state['fields'].get(i) or {}).get('none') or 'missing'


def _nones(state, shown): return {i: _none(state, i) for i, v in shown.items() if v is None}


def _renewed(state, artifact):
    """The document in the language that the project has now."""
    return dict(artifact, language=state['language']) if state.get('language') in TEXTS and artifact.get('language') != state['language'] else artifact


def _take(state, artifact):
    fresh = _fresh(state, artifact); artifact.update(_renewed(state, artifact))
    for b in artifact.get('blocks', []):
        b.pop('shown', None); b.pop('none', None)
        if b['id'] in fresh: b['parts'] = fresh[b['id']]
    if artifact['kind'] == 'budget': artifact['rows'] = _rows(state, artifact)
    artifact['shown'] = {i: _value(state, i) for i in _used(state, artifact)}
    artifact['none'] = _nones(state, artifact['shown'])   # why there is no value: 'missing' or 'error'
    artifact['accepted_rev'] = None   # the revision that is about to be saved


def out_of_date(state, artifact_id):
    a = state['artifacts'][artifact_id]
    if a['kind'] == 'budget' and a['rows'] != _rows(state, _renewed(state, a)): return True
    if _fresh(state, a) or any(v != _value(state, i) for b in a.get('blocks', []) if not b['pinned'] for i, v in b.get('shown', {}).items()): return True
    return any(i not in a['shown'] or a['shown'][i] != _value(state, i) or a['shown'][i] is None and a.get('none', {}).get(i, _none(state, i)) != _none(state, i) for i in _used(state, a))


def accept(state, artifact_ids):
    new = copy.deepcopy(state)
    for i in artifact_ids:
        if i not in new['artifacts']: raise ValueError('There is no such document in this project.')
        _take(new, new['artifacts'][i])
    return new


def _run(state, artifact, i, how, block=None):
    shown, none = ({**artifact.get(k, {}), **(block or {}).get(k, {})} for k in ('shown', 'none'))
    f = state['fields'].get(i); w = words(artifact)
    value = shown[i] if i in shown else _value(state, i)
    if value is None:
        now = _none(state, i); then = none.get(i, now) if i in shown else now   # as it was accepted, whatever the facts say now
        if f and f['role'] == 'min_tickets' and then == 'error': return {'text': w['none'], 'field': i}
        if f and f['role'] == 'surplus_word': return {'text': w['result'], 'field': i, 'gap': True}
        text = 'Removed value' if not f else 'Not yet updated' if f['value'] is not None or then != now else f.get('reason') or why_missing(f)
        return {'text': text, 'field': i, 'gap': True}
    if f and f['role'] == 'surplus_word': return {'text': w.get(value, value), 'field': i}
    return {'text': money(value, state['currency']) if how == 'money' else value, 'field': i}


def _runs(state, artifact, block):
    """What one line shows. A line that was unpinned shows its own values until the document is accepted again."""
    shown = {**artifact['shown'], **block.get('shown', {})}; parts = block['parts']; role = lambda p: (state['fields'].get(p.get('f')) or {}).get('role')
    runs = [_run(state, artifact, p['f'], p['as'], block) if 'f' in p else {'text': p['t']} for p in parts]
    worded = any(role(p) == 'surplus_word' and shown.get(p['f']) == 'shortfall' for p in parts)
    for n, p in enumerate(parts):
        if worded and role(p) == 'surplus' and not runs[n].get('gap'): runs[n]['text'] = runs[n]['text'].removeprefix('-')   # the word says that it is a loss
        if cut := _spare(state, parts, runs, n): runs[n + 1]['text'] = runs[n + 1]['text'][len(cut):]
    return runs


def _spare(state, parts, runs, n):
    """The word for the people after a number of them that is missing: 'Needs people' says it already."""
    f = state['fields'].get(parts[n].get('f')) or {}; after = ' ' + (f.get('unit') or NOUN)
    return after if f.get('role') == 'count' and runs[n].get('gap') and n + 1 < len(parts) and parts[n + 1].get('t', '').startswith(after) else ''


def render(state, artifact_id):
    """[{block, runs: [{text, field?, gap?}]}] with the values last accepted. A budget has one block per row, named by its field."""
    a = state['artifacts'][artifact_id]
    if a['kind'] == 'budget':
        return [{'block': r['f'], 'runs': [{'text': r['label'] + ': '}, _run(state, a, r['f'], FORMATS.get((state['fields'].get(r['f']) or {}).get('type', 'money'), 'text'))]} for r in a['rows']]
    return [{'block': b['id'], 'runs': _runs(state, a, b)} for b in a['blocks']]


def diff(old, new, proposed=True):
    """What changes from old to new. proposed: show each document of `new` as it would be if accepted; False compares what two
    saved states really show."""
    fields = []
    for i in sorted(set(old['fields']) | set(new['fields']), key=_n):
        a, b = old['fields'].get(i), new['fields'].get(i)
        before, after = a and a['value'], b and b['value']; paid = [x and x.get('basis') for x in (a, b)]
        if a and b and a['role'] == 'cost' and paid[0] != paid[1]: fields.append({'id': i, 'label': b['label'], 'before': before, 'after': after, 'basisBefore': paid[0], 'basisAfter': paid[1]})
        elif before != after or (a is None) != (b is None) and (b or a)['role'] == 'cost': fields.append({'id': i, 'label': (b or a)['label'], 'before': before, 'after': after})
    then = accept(new, list(new['artifacts'])) if proposed else new
    for x in fields:
        state = new if x['id'] in new['fields'] else old
        if state['fields'][x['id']]['type'] == 'money':
            for k in ('before', 'after'):
                if x[k] is not None: x[k + 'Text'] = money(x[k], state['currency'])
                if 'basisBefore' in x: x[k + 'Text'] = '%s %s' % (x.get(k + 'Text') or 'not given,', {'per_head': 'per person', 'once': 'once'}.get(x['basis' + k.title()], '(not known how it is paid)'))
    # a line shown for comparison says that a value is not there; the reason would read as part of the sentence
    text = lambda state, i: {b['block']: ''.join('(not filled in)' if r.get('gap') else r['text'] for r in b['runs']) for b in render(state, i)} if i in state['artifacts'] else {}
    artifacts = []
    for i in sorted(set(old['artifacts']) | set(then['artifacts']), key=_n):
        a, b = text(old, i), text(then, i)
        blocks = [{'id': k, 'before': a.get(k), 'after': b.get(k)} for k in [*a, *(k for k in b if k not in a)] if a.get(k) != b.get(k)]
        if blocks: artifacts.append({'id': i, 'kind': (then['artifacts'].get(i) or old['artifacts'][i])['kind'], 'blocks': blocks})
    return {'fields': fields, 'artifacts': artifacts}


# ---- sources ----

def _texts(state, sources):
    """{key: text} of the sources the state points at now. sources: {key: {text or body, id?}} or a list of rows with a key."""
    rows = [dict(s, key=k) for k, s in sources.items()] if isinstance(sources, dict) else list(sources or [])
    out = {}
    for s in rows:
        row = (state['sources'].get(s['key']) or {}).get('row')
        if row is None or (row and s.get('row', s.get('id')) not in (None, row)): continue
        out[s['key']] = s['text'] if 'text' in s else s.get('body', '')
    return out


def _holds(ref, line):
    if 'text' in ref: return line == ref['text']
    quote = ref.get('quote') or ''
    if quote == line or quote not in line: return quote == line
    # the quote as whole words and numbers: "7" is not found in "17" or "7.50"
    start = r'(?<!\w)(?<!\d[.,])' if quote[:1].isalnum() else ''
    end = r'(?!\w)(?![.,]\d)' if quote[-1:].isalnum() else ''
    return bool(re.search(start + re.escape(quote) + end, line))


@functools.lru_cache(maxsize=8)
def _where(text):
    """{line: the numbers at which it stands} of a source."""
    out = {}
    for n, line in enumerate(_lines(text), 1): out.setdefault(line, []).append(n)
    return out


def relocate(ref, old_text, new_text):
    """('ok' | 'moved' | 'stale', ref). old_text, when there is one, gives the whole line that was quoted. 'moved': that line is
    now exactly once on another line, and the ref returned points there."""
    ref = dict(ref); new = _lines(new_text); n = ref.get('line') or 0
    if old_text is not None and 'text' not in ref:
        old = _lines(old_text)
        if 0 < n <= len(old) and _holds(ref, old[n - 1]): ref['text'] = old[n - 1]
    if 0 < n <= len(new) and _holds(ref, new[n - 1]): return 'ok', ref
    found = _where(new_text).get(ref['text'], ()) if 'text' in ref else [k for k, line in enumerate(new, 1) if _holds(ref, line)]
    if len(found) == 1: return 'moved', dict(ref, line=found[0])
    return 'stale', ref


def _keep_lines(fields, key, text):
    """Keeps with each quote from this source the whole line it stands in, so a change to it is seen, also when another file comes after a removal."""
    old = _lines(text)
    for f in fields.values():
        for ref in [f.get('ref'), (f.get('original') or {}).get('ref'), *(x['ref'] for x in f.get('candidates') or [])]:
            if ref and ref['source'] == key and 'text' not in ref:
                n = ref.get('line') or 0
                if 0 < n <= len(old) and _holds(ref, old[n - 1]): ref['text'] = old[n - 1]


def quoted(state, key, text):
    """The state with the whole quoted lines of a source that was removed before they were kept. text: what that source said."""
    state = copy.deepcopy(state); _keep_lines(state['fields'], key, text); return state


def status(state, sources):
    """{field id: ok, missing, conflict, source_missing, stale, moved or error}, worked out from what is there now."""
    texts = _texts(state, sources); out = {}
    for i, f in state['fields'].items():
        if f['value'] is None:
            out[i] = 'conflict' if len(f.get('candidates') or []) > 1 else 'error' if f.get('none') == 'error' else 'missing'
        elif not f.get('ref'):   # a value of the owner stands until the line that it was given for reads otherwise
            at = _anchor(f); out[i] = 'stale' if at and at['source'] in texts and relocate(at, None, texts[at['source']])[0] == 'stale' else 'ok'
        elif f['ref']['source'] not in texts: out[i] = 'source_missing'
        else: out[i] = relocate(f['ref'], None, texts[f['ref']['source']])[0]
    # a line that one cost still stands on cannot also be where another cost's line went
    refs = {i: _anchor(f) for i, f in state['fields'].items() if f['role'] == 'cost' and f['value'] is not None}; refs = {i: r for i, r in refs.items() if r and r['source'] in texts and out[i] in ('ok', 'moved')}
    at = lambda i: (refs[i]['source'], relocate(refs[i], None, texts[refs[i]['source']])[1].get('line'))
    exact = {i for i, r in refs.items() if relocate(r, None, texts[r['source']])[0] == 'ok'}; held = {at(i) for i in exact}
    for i in refs:
        if i not in exact:
            if at(i) in held: out[i] = 'stale'
            held.add(at(i))
    return out


# ---- changes ----

# 'against', 'take', 'filled', 'said' and 'was' come from linked.py, which reads the sources, and never from the page
KEYS = {'set': ({'id', 'value'}, {'against'}), 'revert': ({'id'}, set()), 'choose': ({'id', 'index'}, set()), 'confirm': ({'id'}, {'against'}), 'take': ({'id', 'value', 'ref'}, {'basis'}),
        'add_block': ({'artifact', 'parts'}, {'after'}), 'remove_block': ({'block'}, set()), 'language': ({'language'}, set()),
        'edit_block': ({'block', 'parts'}, set()), 'pin': ({'block', 'pinned'}, set()), 'style': ({'artifact', 'style'}, set()),
        'cost': (set(), {'id', 'label', 'basis', 'value', 'remove'}), 'replace_source': ({'key', 'source'}, {'row', 'added', 'filled', 'said', 'was'}), 'remove_source': ({'key'}, {'was'})}


def _input(state, i):
    f = state['fields'].get(i) if isinstance(i, str) else None
    if not f or f['origin'] == 'computed': raise ValueError('That value cannot be changed here.')
    return f


def _found(state, block):
    for a in state['artifacts'].values():
        for b in a.get('blocks', []):
            if b['id'] == block: return a, b
    raise ValueError('There is no such line.')


def _set(state, f, value):
    value = read_value(f['type'], value, state['currency'])
    if value == f['value']: return
    if f['origin'] in ('extracted', 'inferred') and f['value'] is not None and 'original' not in f:
        f['original'] = {'value': f['value'], 'origin': f['origin'], 'ref': f['ref']}
    f.update(value=value, origin='supplied', ref=None)


def change(state, changes, sources):
    """(new state, ids of the fields whose value changed). The given state is left as it is. Any change that cannot be made raises
    ValueError, and then none is made."""
    new = copy.deepcopy(state); fields = new['fields']; texts = _texts(new, sources); costs = False
    for c in changes:
        kind = c.get('kind') if isinstance(c, dict) else None
        if kind not in KEYS: raise ValueError('This change is not known.')
        need, may = KEYS[kind]; keys = set(c) - {'kind'}
        if need - keys or keys - need - may: raise ValueError('This change is not complete.')
        if kind == 'set': f = _input(new, c['id']); _set(new, f, c['value']); _stand(f, c)
        elif kind == 'take':   # what the changed line says now: read from the file again, and followed from there
            f = _input(new, c['id']); value = read_value(f['type'], c['value'], new['currency'])
            if value is None: raise ValueError('There is no value to take.')
            _read(new, f, dict(c, value=value)); costs = costs or f['role'] == 'cost'
        elif kind == 'revert':
            f = _input(new, c['id'])
            if 'original' in f: f.update(f.pop('original')); f.pop('against', None)
        elif kind == 'choose':
            f = _input(new, c['id']); n = c['index']
            if type(n) is not int or not 0 <= n < len(f['candidates']): raise ValueError('There is no such choice.')
            f.update(value=f['candidates'][n]['value'], ref=f['candidates'][n]['ref'], origin='extracted'); f.pop('original', None); f.pop('against', None)
        elif kind == 'confirm':
            f = _input(new, c['id'])
            if f['value'] is None: raise ValueError('There is no value to confirm.')
            ref = f.get('ref')
            if ref:
                found, at = relocate(ref, None, texts[ref['source']]) if ref['source'] in texts else ('gone', ref)
                if found in ('ok', 'moved'): f['ref'] = at
                else: _set_own(f); _stand(f, c)
            elif f.get('original') or f.get('against'): _stand(f, c)
            f['confirmed'] = True
        elif kind == 'edit_block':
            a, b = _found(new, c['block'])
            if b['pinned']: raise ValueError('This line is pinned. Unpin it to change it.')
            _write(new, a, b, _checked(new, c['parts']))
        elif kind == 'add_block':
            a = new['artifacts'].get(c['artifact']) if isinstance(c['artifact'], str) else None
            if not a or 'blocks' not in a: raise ValueError('A line cannot be added there.')
            if len(a['blocks']) >= 60: raise ValueError('This document has too many lines already.')
            parts = _checked(new, c['parts']); after = c.get('after'); at = next((n for n, b in enumerate(a['blocks']) if b['id'] == after), None)
            if after is not None and at is None: raise ValueError('There is no such line.')
            if at is None: at = max((n for n, b in enumerate(a['blocks']) if b['role'] in ('title', 'when', 'line') or a['kind'] == 'slides'), default=-1)
            b = {'id': _new(new, 'b'), 'role': 'line' if a['kind'] == 'invitation' else 'body', 'parts': [], 'pinned': False}
            if a['kind'] == 'slides':
                slide = next(s for s in a['slides'] if (a['blocks'][at]['id'] if a['blocks'] else None) in s); slide.insert(slide.index(a['blocks'][at]['id']) + 1, b['id'])
            a['blocks'].insert(at + 1, b); _write(new, a, b, parts)
        elif kind == 'remove_block':
            a, b = _found(new, c['block'])
            if b['pinned']: raise ValueError('This line is pinned. Unpin it to remove it.')
            if b['role'] in ('title', 'heading'): raise ValueError('The title stays. Change its words instead.')
            a['blocks'].remove(b)
            for s in a.get('slides', []):
                if b['id'] in s: s.remove(b['id'])
        elif kind == 'language':   # the documents follow when they are accepted
            if c['language'] not in ('en', 'ne'): raise ValueError('The documents can be in English or Nepali.')
            new['language'] = c['language']
        elif kind == 'pin':
            a, b = _found(new, c['block'])
            if type(c['pinned']) is not bool: raise ValueError('This change is not complete.')
            if c['pinned'] and not b['pinned']:
                runs = _runs(new, a, b)
                if any(r.get('gap') for r in runs): raise ValueError('Fill in the missing value before you pin this line.')
                # the linked parts are kept beside the frozen words, with the values that they showed, so that unpinning gives them back
                if any('f' in p for p in b['parts']):
                    had = {p['f']: {**a['shown'], **b.get('shown', {})}.get(p['f'], _value(new, p['f'])) for p in b['parts'] if 'f' in p}
                    b['was'] = {'parts': b['parts'], 'shown': had, 'none': {i: {**a.get('none', {}), **b.get('none', {})}.get(i, why) for i, why in _nones(new, had).items()}}
                b['parts'] = [{'t': ''.join(r['text'] for r in runs)}]; b.pop('shown', None); b.pop('none', None)
            elif b['pinned'] and not c['pinned'] and (was := b.pop('was', None)):
                b['parts'] = was['parts']; b['shown'] = was['shown']; b['none'] = why = was.get('none') or _nones(new, was['shown'])
                for i, value in was['shown'].items():
                    if i not in a['shown']:
                        a['shown'][i] = value
                        if i in why: a.setdefault('none', {})[i] = why[i]
                if all(a['shown'][i] == value and a.get('none', {}).get(i) == why.get(i) for i, value in was['shown'].items()): del b['shown'], b['none']
            b['pinned'] = c['pinned']
        elif kind == 'style':
            a = new['artifacts'].get(c['artifact']); s = c['style']
            allowed = {'face': r'serif|sans', 'accent': r'#[0-9a-fA-F]{6}', 'align': r'left|center|right'}
            if not a or 'style' not in a or not isinstance(s, dict) or any(k not in allowed or not isinstance(v, str) or not re.fullmatch(allowed[k], v) for k, v in s.items()):
                raise ValueError('This style is not one that can be used.')
            a['style'].update(s)
        elif kind == 'cost': _cost(new, c); costs = True
        else:
            key = c['key']
            if key not in new['sources']: raise ValueError('There is no such source.')
            for f in fields.values():   # keep the whole quoted line, so a change to it is seen, also when another file comes after a removal
                for ref in [f.get('ref'), f.get('against'), (f.get('original') or {}).get('ref'), *(x['ref'] for x in f.get('candidates') or [])]:
                    if ref and ref['source'] == key and 'text' not in ref and key in texts:
                        old = _lines(texts[key]); n = ref.get('line') or 0
                        if 0 < n <= len(old) and _holds(ref, old[n - 1]):
                            ref['text'] = old[n - 1]
                            if c.get('was'): ref['name'] = str(c['was'])[:200]   # the file that said so
            if kind == 'remove_source': new['sources'][key] = {'row': None}; texts.pop(key, None); continue
            source = c['source']; text = source['text'] if 'text' in source else source['body']
            new['sources'][key] = {'row': c.get('row') or 0}; texts[key] = text
            for row in c.get('filled') or []:   # a value that could not be read before, and now can: nobody has decided about it
                f = fields[row['id']]
                value = read_value(f['type'], str(row['value']), new['currency']) if row.get('value') is not None else None
                if value is not None: _read(new, f, dict(row, value=value)); costs = costs or f['role'] == 'cost'
                elif row.get('candidates'): f['candidates'] = [{'value': read_value(f['type'], str(x['value']), new['currency']), 'ref': _ref(x['ref'])} for x in row['candidates']]; f.pop('note', None)
                else:
                    f['against'] = _ref(row['ref'])
                    if row.get('note'): f['note'] = str(row['note'])[:200]
            for role, given in (c.get('said') or {}).items():
                if i := _role(new, role): _reread(new, fields[i], given, texts)
            for row in c.get('added') or []:   # a line the file did not have: asked about before it is counted or left out
                i = _field(new, 'cost', str(row.get('label') or 'Cost')[:120], 'money', new['currency']['code'], row)
                fields[i].update(basis=None, note='New in the replaced file.' + (' ' + row['note'] if row.get('note') else ''))
                if row.get('total_row'): fields[i]['total_row'] = True
                costs = True
    if costs: _formulas(new)
    before = state['fields']
    changed = {i for i in set(before) | set(fields) if (before.get(i) or {}).get('value') != (fields.get(i) or {}).get('value')}
    dirty = changed | ({_role(new, 'per_head'), _role(new, 'fixed')} if costs else set())
    return new, changed | recompute(new, dirty)


def _reread(state, f, given, texts):
    """Compares a value that was read from a brief with what all files say now (`given`, from linked_extract.py), as at the start of a project. When
    they say two things, that is asked again, unless the owner has already chosen between just these. A value the owner gave stays."""
    if f['origin'] not in ('extracted', 'inferred') or f['value'] is None: return
    value, ref, found = _reading(state, f['type'], given); known = {c['value'] for c in f.get('candidates') or []}; said = {c['value'] for c in found}
    if len(said) > 1:
        if f['value'] in said and said <= known: return
    elif value is None or f['origin'] != 'inferred' or value == f['value'] or value in known or relocate(f['ref'], None, texts.get(f['ref']['source'], ''))[0] == 'stale': return   # a changed line is shown as such, with an offer
    else: found = [{'value': f['value'], 'ref': f['ref']}, {'value': value, 'ref': ref}]   # the model had read something else in a line that is still there
    f.update(value=None, ref=None, origin='extracted', candidates=found)
    for k in ('confirmed', 'original', 'against', 'note'): f.pop(k, None)


def _stand(f, c):
    """The line that a value of the owner was given for, when linked.py says which it is now."""
    if f.get('ref') is None and c.get('against'): f['against'] = _ref(c['against'])


def _read(state, f, c):
    """A value from a line of a source, in place of what was there."""
    f.update(value=c['value'], origin='extracted', ref=_ref(c['ref']), candidates=[])
    for k in ('original', 'against', 'note', 'confirmed'): f.pop(k, None)
    if 'basis' in c: f['basis'] = SAID.get(c['basis'], c['basis']) if c['basis'] in (*BASES, *SAID) else None; f.pop('paid', None)


def _write(state, artifact, block, parts):
    """Puts other words in a line. The title is one value for the whole project: typed over in its own line, it changes there, and the other
    documents that show it are marked as out of date."""
    title = _role(state, 'title'); old = _runs(state, artifact, block)
    if block['parts'] == [{'f': title, 'as': 'text'}] and all('t' in p or p['f'] == title for p in parts) and parts != block['parts']:
        shown = {**artifact['shown'], **block.get('shown', {})}.get(title)
        said_ = ' '.join(''.join(p['t'] if 't' in p else shown or '' for p in parts).split())
        if said_ != shown: _set(state, state['fields'][title], said_)
        artifact['shown'][title] = _value(state, title); block.pop('shown', None); block.pop('none', None)
        return
    # the word for the people is not shown while their number is missing: it is not taken out by saving the line
    for n in range(len(block['parts'])):
        if (cut := _spare(state, block['parts'], old, n)) and (at := next((k for k, p in enumerate(parts) if p.get('f') == block['parts'][n]['f']), None)) is not None:
            after = parts[at + 1] if at + 1 < len(parts) and 't' in parts[at + 1] else None
            if after and not after['t'].startswith(cut): after['t'] = cut + after['t']
            elif not after: parts.insert(at + 1, {'t': cut})
    for k in ('shown', 'none'):
        held = {i: v for i, v in block.pop(k, {}).items() if any(p.get('f') == i for p in parts)}
        if held: block[k] = held
    block['parts'] = parts
    for p in parts:
        if 'f' in p and p['f'] not in artifact['shown']:
            artifact['shown'][p['f']] = _value(state, p['f'])
            if artifact['shown'][p['f']] is None: artifact.setdefault('none', {})[p['f']] = _none(state, p['f'])


def _set_own(f):
    """The owner keeps a value whose source line is gone or changed: from now on it is theirs."""
    f.setdefault('original', {'value': f['value'], 'origin': f['origin'], 'ref': f['ref']})
    f.update(origin='supplied', ref=None)


def _checked(state, parts):
    if not isinstance(parts, list) or len(parts) > 100: raise ValueError('This line cannot be saved.')
    out, size = [], 0
    for p in parts:
        if isinstance(p, dict) and set(p) == {'t'} and isinstance(p['t'], str): size += len(p['t']); out.append({'t': p['t']})
        elif isinstance(p, dict) and set(p) == {'f', 'as'} and p['f'] in state['fields'] and p['as'] in ('money', 'number', 'text') \
                and (p['as'] != 'money' or state['fields'][p['f']]['type'] == 'money'): out.append({'f': p['f'], 'as': p['as']})
        else: raise ValueError('This line cannot be saved.')
    if size > 2000: raise ValueError('This line is too long.')
    if all('t' in p and not p['t'].strip() for p in out): raise ValueError('A line cannot be left empty.')
    return out


def _cost(state, c):
    """Changes, adds (no id) or removes one cost."""
    label, basis = c.get('label'), SAID.get(c.get('basis'), c.get('basis'))
    if label is not None and (not isinstance(label, str) or not label.strip() or len(label) > 120): raise ValueError('Give the cost a short name.')
    if basis is not None and basis not in BASES: raise ValueError('A cost is paid per person or once.')
    if 'id' in c:
        f = _input(state, c['id'])
        if f['role'] != 'cost': raise ValueError('That is not a cost.')
        if c.get('remove'): del state['fields'][c['id']]; return
    else:
        if not label or not basis: raise ValueError('A new cost needs a name and how it is paid.')
        i = _new(state, 'f')
        f = state['fields'][i] = {'role': 'cost', 'label': '', 'type': 'money', 'unit': state['currency']['code'], 'value': None, 'origin': 'supplied', 'ref': None, 'candidates': [], 'basis': None}
    if label: f['label'] = label.strip()
    if basis: f['basis'] = basis; f['paid'] = 'owner'; f.pop('total_row', None)   # said by the owner, and not by the file
    if 'value' in c: _set(state, f, c['value'])


def migrate(state):
    """The state in the current form. A newer one is refused and left as it is."""
    n = state.get('schema')
    if type(n) is not int or n < 1: raise ValueError('This project cannot be read.')
    if n > SCHEMA: raise ValueError('This project was saved by a newer version of DENBOX AI. Update the app to open it.')
    while n < SCHEMA: state = MIGRATIONS[n](state); n = state['schema']
    return state
