"""DENBOX “Do the rest”: learns how files are named from one example, finds the file on which the possible rules disagree, and works out every name.

Pure functions over plain data, the same on the Mac and on Windows. Nothing here reads a file, asks a model or writes anything. All rules of the
language below that give the example are worked out, so none depends on what a model thinks of. A model only says what words mean (rest.py).

A document is dict(id, name, ext, sha, fields=[field]). A field is dict(key, label, kind, value, raw, source): value is an ISO date, a text or None if the
document says that there is none. A rule is dict(v, parts, cases): a part is {"lit": text} or {"field": key, "as": format}; a case replaces parts where a
condition holds. What the owner decided is kept apart from what follows from it: decisions in, plan out.
"""
import copy, datetime, itertools, json, re, unicodedata

VERSION = 1
MONTHS = 'January February March April May June July August September October November December'.split()
_ELSEWHERE = ('januar februar marz april mai juni juli august september oktober november dezember', 'janner feber maerz', 'janvier fevrier mars avril mai juin juillet aout septembre octobre novembre decembre',
              'enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre', 'gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre',
              'januari februari maart april mei juni juli augustus september oktober november december', 'janeiro fevereiro marco abril maio junho julho agosto setembro outubro novembro dezembro')
_WEEK = r"(?:(?:(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)[a-z]*|(?:Mon|Diens|Donners|Frei|Sams|Sonn)tag|Mittwoch|Sonnabend|Mo|Di|Mi|Do|Fr|Sa|So|lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche|lunes|martes|mi[ée]rcoles|jueves|viernes|s[áa]bado|domingo|luned[ìi]|marted[ìi]|mercoled[ìi]|gioved[ìi]|venerd[ìi]|sabato|domenica|maandag|dinsdag|woensdag|donderdag|vrijdag|zaterdag|zondag|(?:segunda|ter[çc]a|quarta|quinta|sexta)(?:-feira)?)\.?,? )?"
NONE = re.compile(r'\W*|n/?a|none|missing|unpaid|not (?:yet )?\w+|pending|unknown|open|tbd|tba', re.I)


class Bad(ValueError):
    """A rule or a decision that cannot be used. Says why, in words for the owner."""


# ---------- values in a document
def month(word):
    """The number of a month that is written out or cut short, in English, German, French, Spanish, Italian, Dutch or Portuguese, or 0. One that could be two months, such as “jui.”, is none."""
    w = ''.join(c for c in unicodedata.normalize('NFD', word.casefold().rstrip('.')) if not unicodedata.combining(c))
    if len(w) < 3: return 0
    if n := next((i for i, m in enumerate(MONTHS, 1) if m.lower().startswith(w)), 0): return n
    if w in ('sept', 'mrt'): return dict(sept=9, mrt=3)[w]
    found = {i for names in _ELSEWHERE for i, m in enumerate(names.split(), 1) if m.startswith(w)}; return found.pop() if len(found) == 1 else 0


def date(text, dayfirst=None):
    """(ISO date, None), (None, [two readings]) if day and month cannot be told apart, or None if the text is no date."""
    t = ' '.join(str(text).split()).strip(' .,;')
    def made(y, m, d):
        try: return datetime.date(int(y), int(m), int(d)).isoformat()
        except ValueError: return None
    if m := re.fullmatch(_WEEK + r'(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?:[T ]\d{1,2}:\d\d.*)?', t, re.I): v = made(m[1], m[2], m[3]); return v and (v, None)
    if m := re.fullmatch(_WEEK + r'([^\W\d_]{3,10}\.?) (\d{1,2})(?:st|nd|rd|th)?,? (\d{4})', t, re.I): v = month(m[1]) and made(m[3], month(m[1]), m[2]); return v and (v, None) or None
    if m := re.fullmatch(_WEEK + r'(\d{1,2})(?:st|nd|rd|th|er|\.|º|°)? ?(?:of |de )?([^\W\d_]{3,10}\.?),? (?:de |del )?(\d{4})', t, re.I): v = month(m[2]) and made(m[3], month(m[2]), m[1]); return v and (v, None) or None
    if m := re.fullmatch(r'(\d{1,2})([-/.])(\d{1,2})\2(\d{4})', t):
        a, b = made(m[4], m[3], m[1]), made(m[4], m[1], m[3])   # day first, month first
        if m[2] == '.': return a and (a, None)
        if a and b and a != b: return ((a if dayfirst else b), None) if dayfirst is not None else (None, [a, b])
        return (a or b) and (a or b, None)
    return None


def key(label): return re.sub(r'[\W_]+', ' ', unicodedata.normalize('NFKC', str(label))).strip().casefold()[:60]


def field(label, raw, source, dayfirst=None, at=None):
    raw, label = (unicodedata.normalize('NFC', ' '.join(str(t).split())) for t in (raw, label)); raw = raw[:300]; f = dict(key=at or key(label), label=label[:60], raw=raw, source=source, kind='text', value=raw)
    got = date(raw, dayfirst)
    if got: f.update(kind='date', value=got[0], **(dict(unsure=got[1], ways=got[1]) if got[1] else {}))
    elif NONE.fullmatch(raw): f.update(value=None, kind='none')
    elif re.fullmatch(r'(?:[#№]|No\.? ?)?\s*[\d][\d ,.’\']*', raw): f.update(kind='number', value=raw.lstrip('#№').strip())
    return f


PAIR = re.compile(r'([^\W\d_][\w’\'()/&. -]{0,40}?)\s*[:：]\s*(.*?)(?=(?:\s{2,}|\t)[^\W\d_][\w’\'()/&. -]{0,40}?\s*[:：]|$)')
WIDE = re.compile(r'([^\W\d_][\w’\'()/&.-]*(?: [\w’\'()/&.-]+){0,3})(?:\t+|\s{2,})(\S.*)')
CELLS = re.compile(r'(?:Sheet \d+ \([^()]*\): )?([^\W\d_][^|:]{0,40}?) \| ([^|]*\S)')   # a row of two cells in a Word or Excel table: “Customer | Maple”
COUNTED = re.compile(r'([^\W\d_]{3,}(?: [^\W\d_]{2,}){0,2}?)(?: no\.?| nr\.?| number)?[ :]*[#№]? ?(\d[\d-]{0,14})', re.I)
SAID = re.compile(r'((?:[^\W\d_]+ ){1,3}?)(?:on |am |vom |le |du |del |el )?((?:[^\W\d_]{3,10}\.? \d{1,2},? \d{4})|\d{4}-\d\d-\d\d|\d{1,2}(?:\.|er)? (?:de )?[^\W\d_]{3,10} (?:de )?\d{4}|\d{1,2}[./]\d{1,2}[./]\d{4})')


def fields(pages, facts=None, dayfirst=None):
    """The named values in a text, each with the words they come from. pages: [(name of the place, text)]. facts: {label: value} that the file system says."""
    out = []; heading = None
    for where, text in pages:
        for n, line in enumerate(text.split('\n')[:2000], 1):
            clean = line.strip().strip('*#>|').strip(); src = lambda quote: dict(where=where, line=n, quote=' '.join(quote.split())[:300])
            if not clean: continue
            pairs = [m for m in PAIR.finditer(clean) if not re.match(r'(https?|ftp)$', m[1], re.I)] if re.search('[:：]', clean) else []
            if m := CELLS.fullmatch(clean): pairs = [m]
            if heading is None and not pairs: heading = field('Heading', clean, src(line), dayfirst); heading.update(kind='text', value=heading['raw'])
            for m in pairs: out.append(field(m[1], m[2], src(m[0]), dayfirst))
            if not pairs and (m := WIDE.fullmatch(clean)): out.append(field(m[1], m[2], src(clean), dayfirst))
            elif not pairs and (m := COUNTED.fullmatch(clean)) and not date(m[2]) and m[1].lower() not in ('page', 'seite') and not any(x.lower().startswith(m[1].lower()[:3]) for x in MONTHS) and not month(m[1]): out.append(field(m[1], m[2], src(clean), dayfirst))
            elif not pairs:
                for m in SAID.finditer(clean): out.append(field(re.sub(r' (on|am|vom|le|du|del|el)$', '', m[1].strip()), m[2], src(m[0]), dayfirst))
    if heading: out.insert(0, heading)
    for label, value in (facts or {}).items(): out.append(field(label, value, dict(where='the file itself', line=0, quote='%s: %s' % (label, value)), dayfirst, '@' + key(label)))
    seen, keep = {}, []
    for f in out:
        old = seen.get(f['key'])
        if old is None: seen[f['key']] = f; keep.append(f)
        elif old.get('ways') or f.get('ways'):   # one of the two is a date like 04/02/2026: the same day or another one
            if f['value'] is None and not f.get('ways') or f['raw'] == old['raw'] or old['value'] in (f.get('ways') or ()): continue
            if f['value'] in (old.get('ways') or ()): old.pop('unsure', None); old.pop('ways'); old.update(f)
            elif old['value'] is None and not old.get('ways'): old.update(f)
            else: old.setdefault('also', []).append(dict(raw=f['raw'], source=f['source']))
        elif old['value'] is None and f['value'] is not None: old.update(f)
        elif f['value'] is not None and f['value'] != old['value']: old.setdefault('also', []).append(dict(raw=f['raw'], source=f['source']))   # one name, two values: nobody can tell which is meant
    return keep[:200]


def look(doc, k): return next((f for f in doc['fields'] if f['key'] == k), None)


# ---------- formats: how a value can be written in a name
def _d(v): return datetime.date.fromisoformat(v)
DATES = {   # the simplest first
    'iso': lambda d: d.isoformat(), 'compact': lambda d: d.strftime('%Y%m%d'), 'under': lambda d: d.strftime('%Y_%m_%d'), 'dots': lambda d: d.strftime('%d.%m.%Y'), 'ydots': lambda d: d.strftime('%Y.%m.%d'),
    'dmy': lambda d: d.strftime('%d-%m-%Y'), 'mdy': lambda d: d.strftime('%m-%d-%Y'), 'long': lambda d: '%s %d, %d' % (MONTHS[d.month - 1], d.day, d.year), 'short': lambda d: '%s %d, %d' % (MONTHS[d.month - 1][:3], d.day, d.year),
    'long2': lambda d: '%d %s %d' % (d.day, MONTHS[d.month - 1], d.year), 'short2': lambda d: '%d %s %d' % (d.day, MONTHS[d.month - 1][:3], d.year), 'month': lambda d: '%s %d' % (MONTHS[d.month - 1], d.year), 'mon': lambda d: '%s %d' % (MONTHS[d.month - 1][:3], d.year),
    'ym': lambda d: d.strftime('%Y-%m'), 'day': lambda d: '%s %d' % (MONTHS[d.month - 1], d.day), 'year': lambda d: '%04d' % d.year}
TEXTS = {'as': lambda t: t, 'title': lambda t: ' '.join(w[:1].upper() + w[1:].lower() for w in t.split()), 'lower': str.lower, 'upper': str.upper, 'dash': lambda t: re.sub(r'\s+', '-', t), 'under': lambda t: re.sub(r'\s+', '_', t),
         'slug': lambda t: re.sub(r'\W+', '-', t.lower()).strip('-'), 'first': lambda t: (t.split() or [''])[0]}
NUMBERS = {'as': lambda t: t, 'digits': lambda t: re.sub(r'\D', '', t), 'pad4': lambda t: re.sub(r'\D', '', t).zfill(4), 'pad5': lambda t: re.sub(r'\D', '', t).zfill(5), 'pad6': lambda t: re.sub(r'\D', '', t).zfill(6), 'bare': lambda t: re.sub(r'\D', '', t).lstrip('0')}
FORMATS = dict(date=DATES, text=TEXTS, number=NUMBERS)


def plain(t):
    """Letters that no file name can have become “-”, in a value just as in a name that the owner types."""
    return re.sub(r'[<>:"/\\|?*]', '-', t)


def written(f, how):
    make = FORMATS.get(f['kind'], {}).get(how)
    return plain(make(_d(f['value']) if f['kind'] == 'date' else f['value'])) if make and f['value'] is not None else None


def named(doc, f):
    """What a field is called in a sentence: “issue date”, “paid date”, “supplier”."""
    t = f['label'].lower()
    if f['key'].startswith('@'): return 'date the file was created' if 'created' in t else t
    return t if f['kind'] != 'date' or 'date' in t.split() else {'issued': 'issue date', 'sent': 'sent date'}.get(t, t + ' date')


def spoken(v): d = _d(v); return '%s %d' % (MONTHS[d.month - 1], d.day)


# ---------- rules
def valid(rule):
    """The rule, checked: only the parts and conditions of this small language, or Bad."""
    if not isinstance(rule, dict) or rule.get('v') != VERSION or set(rule) - {'v', 'parts', 'cases'}: raise Bad('This rule has another form.')
    def part(p):
        if not isinstance(p, dict): raise Bad('A part of the rule cannot be read.')
        if set(p) == {'lit'} and isinstance(p['lit'], str) and 0 < len(p['lit']) <= 120: return p
        if set(p) == {'field', 'as'} and isinstance(p['field'], str) and 0 < len(p['field']) <= 61 and any(p['as'] in x for x in FORMATS.values()): return p
        raise Bad('A part of the rule is not one that DENBOX knows.')
    parts, cases = rule.get('parts'), rule.get('cases', [])
    if not isinstance(parts, list) or not 0 < len(parts) <= 24 or not isinstance(cases, list) or len(cases) > 40: raise Bad('The rule is empty or too long.')
    for p in parts: part(p)
    for c in cases:
        if not isinstance(c, dict) or set(c) != {'when', 'at', 'part'} or type(c['at']) is not int or not 0 <= c['at'] < len(parts): raise Bad('A case of the rule cannot be read.')
        w = c['when']; part(c['part'])
        if w is not None and not (isinstance(w, dict) and set(w) == {'field', 'is'} and all(isinstance(w[k], str) and 0 < len(w[k]) <= 300 for k in w)): raise Bad('A condition of the rule cannot be read.')
    return rule


def holds(when, doc):
    """Whether a condition is true for a document. None if the document does not say."""
    if when is None: return True
    f = look(doc, when['field'])
    return None if not f or f['value'] is None or f.get('also') else key(f['raw']) == key(when['is'])


def parts_for(rule, doc):
    """The parts with the cases that hold, the later one last. [(part, index of the case or None)]"""
    out = [(p, None) for p in rule['parts']]
    for n, c in enumerate(rule.get('cases', [])):
        if holds(c['when'], doc): out[c['at']] = (c['part'], n)
    return out


def work(rule, doc):
    """dict(text or None, uses=[(index, field, words)], missing=[fields that are not there], unsure=[(field, readings)])."""
    text, uses, missing, unsure = [], [], [], []
    for i, (p, n) in enumerate(parts_for(rule, doc)):
        if 'lit' in p: text.append(p['lit']); continue
        f = look(doc, p['field']); got = f and written(f, p['as'])
        if f and (f.get('unsure') or f.get('also')): unsure.append((f, f.get('unsure') or [f['raw'], *(a['raw'] for a in f['also'])]))
        elif not got: missing.append((p['field'], f))
        else: text.append(got); uses.append((i, f, got))
    return dict(text=None if missing or unsure else ''.join(text), uses=uses, missing=missing, unsure=unsure)


# ---------- what one example can mean
def spans(doc, name):
    """The example cut into pieces: [(text, [(part, weight)])]. Every way to read a piece is kept: from which field, in which form, or just these letters."""
    found = {}
    for f in doc['fields']:
        if f['value'] is None or f.get('unsure') or f.get('also'): continue
        for rank, how in enumerate(FORMATS[f['kind']]):
            s = written(f, how)
            if not s or len(s) < 2 and f['kind'] != 'number': continue
            for m in re.finditer(re.escape(s), name):
                a, b = m.span(); same = lambda x, y: x.isdigit() and y.isdigit() or x.isalpha() and y.isalpha()
                if a and same(name[a - 1], name[a]) or b < len(name) and same(name[b - 1], name[b]): continue
                rows = found.setdefault((a, b), {})
                if f['key'] not in rows: rows[f['key']] = [(dict(field=f['key'], **{'as': how}), .6 if f['key'].startswith('@') else 1.)]
                else: rows[f['key']].append((dict(field=f['key'], **{'as': how}), .2))   # another form that looks the same here
    taken, at = [], 0
    for a, b in sorted(found, key=lambda s: (s[0] - s[1], s[0])):
        if all(b <= x or a >= y for x, y in taken): taken.append((a, b))
    out = []
    for a, b in sorted(taken):
        if a > at: out.append((name[at:a], [(dict(lit=name[at:a]), 1.)]))
        rows = [x for row in found[a, b].values() for x in row]; whole = [r for r in rows if look(doc, r[0]['field'])['key'] != 'heading'] or rows
        out.append((name[a:b], [*(whole if len(whole) < len(rows) and any(w == 1. for _, w in whole) else rows), (dict(lit=name[a:b]), .1)])); at = b
    if at < len(name): out.append((name[at:], [(dict(lit=name[at:]), 1.)]))
    return out


STRONG = .5
def rules(examples, most=240):
    """Every rule that gives all the examples, the likeliest first: [(rule, weight)]. examples: [(document, name without its ending)]."""
    out, seen = [], set()
    def add(rule, w):
        k = json.dumps(rule, sort_keys=True)
        if k not in seen and all(work(rule, d)['text'] == n for d, n in examples): seen.add(k); out.append((rule, w))
    for doc, name in examples:
        ways = [sorted(w, key=lambda x: -x[1])[:8] for _, w in spans(doc, name)]; n = 0
        for combo in itertools.product(*ways):
            n += 1
            if n > 5000: break
            w = 1.
            for _, x in combo: w *= x
            if any('field' in p for p, _ in combo): add(dict(v=VERSION, parts=[p for p, _ in combo], cases=[]), w)
        if out: break   # another example gives the same rules in another order
    return sorted(out, key=lambda x: -x[1])[:most]


# ---------- 04/02/2026: whether the day or the month stands first
def _first(raw):
    """True if a date written with strokes surely has the day first, False for the month, None if it does not tell."""
    m = re.fullmatch(r'(\d{1,2})([-/])(\d{1,2})\2\d{4}', str(raw).strip()); a, b = (int(m[1]), int(m[3])) if m else (0, 0)
    return True if a > 12 >= b > 0 else False if b > 12 >= a > 0 else None


def order_dates(b):
    """An example settles how its dates are read, and with them those of the other files. A file that shows its own way is read in that way; where the files of a batch do it
    in both ways, only the file of the example is settled and the others stay open: nothing is guessed."""
    own = {d['id']: {o for f in d['fields'] for r in (f['raw'], *(a['raw'] for a in f.get('also', []))) if (o := _first(r)) is not None} for d in b['docs']}
    sure = set().union(*own.values()); said, both = {}, set()
    for e in b['examples']:
        d = doc_of(b, e['id'])
        for f in d['fields']:
            ways = f.get('ways')
            if not ways: continue
            hit = {n == 0 for n, v in enumerate(ways) for how, make in DATES.items() if how != 'year' and re.search(r'(?<![^\W_])%s(?![^\W_])' % re.escape(plain(make(_d(v)))), e['text'])}
            if len(hit) == 1: said.setdefault(d['id'], set()).update(hit)
            elif hit: both.add(d['id'])   # “04-02-2026” is the date as it stands: right in either way, as long as all files are read alike
    way = set().union(*said.values()) if said else ({True} if both and not sure else sure if both and len(sure) == 1 else set())
    for d in b['docs']:
        mine = own[d['id']] if len(own[d['id']]) == 1 and b['examples'] else said.get(d['id'], set()) if len(said.get(d['id'], ())) == 1 else way if len(way) == 1 and not (sure - way) else set()
        for f in d['fields']:
            if not f.get('ways'): continue
            if len(mine) == 1: f['value'] = f['ways'][0 if True in mine else 1]; f.pop('unsure', None)
            else: f.update(value=None, unsure=f['ways'])
    return b


# ---------- decisions of the owner, and what follows from them
def fresh(docs, goal='', base=None):
    """A new batch. base: a rule that was remembered, instead of an example."""
    return dict(v=VERSION, goal=goal[:400], docs=docs, examples=[], base=base, corrections=[], pins={}, skips=[], passed=[], numbered=[], promises=[])


def doc_of(b, i):
    d = next((d for d in b['docs'] if d['id'] == i), None)
    if d is None: raise Bad('That file is not in this batch.')
    return d


def stem(doc, name):
    """A name without the ending of this file."""
    name = plain(unicodedata.normalize('NFC', ' '.join(str(name).split()) if '\n' in str(name) else str(name).strip()))
    return name[:-len(doc['ext'])] if doc['ext'] and name.lower().endswith(doc['ext'].lower()) else name


def fitting(b):
    """The rules that are still possible. The strong ones are those that a person could mean; the others stay for later."""
    if b['base'] and not b['examples']: return [(valid(b['base']), 1.)]
    all_ = rules([(doc_of(b, e['id']), e['text']) for e in b['examples']]) if b['examples'] else []
    best = max((w for _, w in all_), default=0); return [(r, w) for r, w in all_ if w >= min(STRONG, best)]


RANK = dict(batch=0, matching=1, item=2)
def with_corrections(rule, corrections, doc):
    """(the rule as it is for this document, [the corrections that count], a conflict or None). The narrower one wins; two of the same width that differ are a conflict."""
    hit = [c for c in corrections if (c['scope'] != 'item' or c['id'] == doc['id']) and holds(c['when'], doc)]
    out, used, clash = list(rule['parts']), [], None
    for i in range(len(out)):
        mine = [c for c in hit if i in places(rule, c)]
        if not mine: continue
        top = max(RANK[c['scope']] for c in mine); mine = [c for c in mine if RANK[c['scope']] == top]
        names = {work(dict(v=VERSION, parts=[c['part']]), doc)['text'] for c in mine}
        if len(names) > 1: clash = mine[-2:]
        out[i] = mine[-1]['part']; used.append(mine[-1])
    return dict(v=VERSION, parts=out, cases=rule.get('cases', [])), used, clash


def places(rule, c):
    """Which parts of the rule a correction is about: those from the fields it replaces."""
    return [i for i, p in enumerate(rule['parts']) if 'field' in p and p['field'] in c['instead']]


def tidy_name(text, ext):
    """(the file name, [what was changed or is wrong]). The same on every system, so that a rule gives the same names on the Mac and on Windows."""
    notes, t = [], unicodedata.normalize('NFC', text)
    clean = plain(t)
    if clean != t: notes.append('Characters that a file name cannot have are written as “-”.')
    if re.search(r'[\x00-\x1f\x7f\u200e\u200f\u202a-\u202e\u2066-\u2069]', clean): return None, ['The name holds hidden characters.']
    clean = clean.strip().rstrip('. ')
    if not clean or clean.startswith('.'): return None, ['The name is empty or starts with a dot.']
    if re.fullmatch(r'(?:con|prn|aux|nul|com[0-9¹²³]|lpt[0-9¹²³])(?:\..*)?', clean, re.I): return None, ['Windows keeps the name “%s” for itself.' % clean]
    name = clean + ext
    if len(name.encode()) > 240 or len(name.encode('utf-16-le')) > 480: return None, ['The name is too long.']
    return name, notes


def same_name(name): return unicodedata.normalize('NFC', unicodedata.normalize('NFKC', name).casefold())


def plan(b, there=()):
    """What becomes of every file: dict(items=[...], question, rule, rules, counts). there: names that are in the output folder already."""
    strong = fitting(b); items, first = [], {}; taken = {same_name(n): None for n in there}
    for d in b['docs']:
        it = dict(id=d['id'], source=d['name'], state='waiting', name=None, notes=[], used=[], pinned=d['id'] in b['pins']); items.append(it)
        if d.get('problem') and not d['sha']: it.update(state='unread', pinned=False, notes=[d['problem']]); continue   # it could not even be opened, so there is nothing to copy
        if d['sha'] in first and not it['pinned']: it.update(state='duplicate', of=first[d['sha']]); continue
        first.setdefault(d['sha'], d['id'])
        if d['id'] in b['skips']: it['state'] = 'skipped'; continue
        if it['pinned']: it['name'], it['notes'] = tidy_name(b['pins'][d['id']], d['ext']); it['state'] = 'ready' if it['name'] else 'invalid'; continue
        if d.get('problem'): it.update(state='unread', notes=[d['problem']]); continue
        if not strong: continue
        got = [(rule, *with_corrections(rule, b['corrections'], d)) for rule, _ in strong]; clash = next((g[3] for g in got if g[3]), None)
        if clash: it.update(state='conflict', between=[c['n'] for c in clash]); continue
        did = [work(g[1], d) for g in got]; names = list(dict.fromkeys(x['text'] for x in did)); it['used'] = [c['n'] for c in got[0][2]]
        if len(names) > 1 and None not in names: it.update(state='undecided', could=names); continue
        lost = next((x for x in did if x['text'] is None), None)
        if lost:
            if lost['missing']: k, f = lost['missing'][0]; label = f['label'] if f else next((x['label'] for y in b['docs'] for x in y['fields'] if x['key'] == k), k.lstrip('@')); it.update(state='missing', lacks=label, notes=['“%s” is %s in this file.' % (label, 'empty' if f else 'not') if not f or f['value'] is None else '“%s” says “%s” in this file, and that could not be read like the one in your example.' % (label, f['raw'][:80])], source_of=f and f['source'])
            else: f, ways = lost['unsure'][0]; it.update(state='unclear', lacks=f['label'], notes=['“%s” can be read in more than one way: %s.' % (f['label'], ' or '.join(ways[:3]))], source_of=f['source'])
            continue
        it['name'], it['notes'] = tidy_name(names[0], d['ext']); it['state'] = 'ready' if it['name'] else 'invalid'
    for it in sorted((i for i in items if i['state'] == 'ready'), key=lambda i: not i['pinned']):   # what the owner wrote comes first
        base, n = it['name'], 2; d = doc_of(b, it['id'])
        while same_name(it['name']) in taken and it['id'] in b['numbered'] and n < 1000: it['name'] = '%s (%d)%s' % (stem(d, base), n, d['ext']); n += 1
        if same_name(it['name']) in taken: it.update(state='clash', wanted=it['name'], name=None, by=taken[same_name(it['name'])], notes=['Another file has this name already.'])
        else: taken[same_name(it['name'])] = it['id']
    count = {}
    for it in items: count[it['state']] = count.get(it['state'], 0) + 1
    return dict(items=items, rule=strong[0][0] if strong else None, rules=len(strong), question=question(b, strong, items), counts=count)


# ---------- the question that teaches the most
def question(b, strong, items):
    """The real file on which the possible rules differ most usefully, or None if they all agree. If no file shows the difference, one that is made up and says so."""
    if len(strong) < 2: return None
    open_ = {i['id'] for i in items if i['state'] == 'undecided'}; best = None
    def ways(d):
        """The names this file could get: {name: (weight, rule)}. Empty if a rule cannot be worked out here."""
        out = {}
        for rule, w in strong:
            r = with_corrections(rule, b['corrections'], d)[0]; t = work(r, d)['text']
            if t is None or tidy_name(t, d['ext'])[0] is None: return {}
            old = out.get(t); out[t] = (w + (old[0] if old else 0), old[1] if old else rule)
        return out
    all_ways = {d['id']: ways(d) for d in b['docs'] if d['id'] in open_}
    for d in b['docs']:
        names = all_ways.get(d['id']) or {}
        if len(names) < 2 or d['id'] in b['passed']: continue
        total = sum(w for w, _ in names.values()); apart = (total ** 2 - sum(w * w for w, _ in names.values())) / 2   # pairs of rules that this file tells apart
        differ = {i for (_, r), (_, s) in itertools.combinations(names.values(), 2) for i in range(len(r['parts'])) if r['parts'][i] != s['parts'][i]}
        score = apart * (.5 if len(differ) > 1 else 1.) * (.8 if len(names) > 3 else 1.)
        if best is None or score > best[0] + 1e-9: best = (score, d, names, differ)
    if best: _, d, names, differ = best; real = True
    else:
        usable = any(len(v) > 1 for v in all_ways.values())
        if usable or not open_: return None   # it was skipped, or nothing depends on it
        d = made_up(b, strong); names = ways(d) if d else {}; real = False
        if len(names) < 2: return None
        r, s = [r for _, r in names.values()][:2]; differ = {i for i in range(len(r['parts'])) if r['parts'][i] != s['parts'][i]}
    at = min(differ); opts = []
    for name, (w, rule) in sorted(names.items(), key=lambda x: -x[1][0])[:3]:
        p = rule['parts'][at]; f = look(d, p['field']) if 'field' in p else None
        opts.append(dict(name=tidy_name(name, d['ext'])[0], text=name, field=p.get('field'), label='Use %s' % named(d, f) if f else 'Always write “%s”' % p['lit'], source=f and f['source'], says=f and f['raw']))
    kinds = {look(d, o['field'])['kind'] for o in opts if o['field']}; what = kinds.pop() if len(kinds) == 1 else ''
    return dict(id=d['id'] if real else None, source=d['name'], ask='Which %s belongs in the filename?' % dict(date='date', number='number').get(what, 'words'), because=because(d, opts, strong[0][0]), options=opts, real=real,
                settles=settled(b, strong, at, items) if real else [], doc=None if real else d)


def because(d, opts, rule):
    """The difference in one sentence, from the document: “Cedar was issued April 3 and paid April 6.”"""
    who = next((f['value'] for p in rule['parts'] if 'field' in p and (f := look(d, p['field'])) and f['kind'] == 'text' and f['value']), d['name']); fs = [look(d, o['field']) for o in opts if o['field']]
    says = lambda f: spoken(f['value']) if f['kind'] == 'date' else '“%s”' % f['raw']; past = lambda f: re.fullmatch(r'[a-z]+(?:ed|paid|sent|due)|paid|sent|due', f['label'].lower())
    if fs and all(f['kind'] == 'date' and past(f) for f in fs): line = '%s was %s.' % (who, ' and '.join('%s %s' % (f['label'].lower(), says(f)) for f in fs))
    else: line = '%s: %s.' % (who, ', '.join('%s is %s' % (named(d, f), says(f)) for f in fs))
    return line + ' Your example fits %s rule.' % ('either' if len(opts) == 2 else 'every')


def settled(b, strong, at, items):
    """The files whose name an answer to this question settles."""
    out = []
    for it in items:
        if it['state'] != 'undecided': continue
        d = doc_of(b, it['id']); groups = {}
        for rule, _ in strong: groups.setdefault(json.dumps(rule['parts'][at], sort_keys=True), set()).add(work(with_corrections(rule, b['corrections'], d)[0], d)['text'])
        if all(len(g) == 1 for g in groups.values()): out.append(it['id'])
    return out


def made_up(b, strong):
    """An example that does not exist, in which the possible rules differ. It never gets into the output."""
    keys = {p['field'] for r, _ in strong for p in r['parts'] if 'field' in p}; base = next((d for d in b['docs'] if all(look(d, k) for k in keys)), None)
    return base and dict(id='made-up', name='a made-up example', ext=base['ext'], sha='', fields=invent(base, keys))


def invent(like, keys, seed=0, keep=None):
    """Fields with invented values, all different, of the same names and kinds as in a document. Nothing of its values is taken over."""
    out, n = [], seed
    for f in like['fields']:
        if f['key'] not in keys: continue
        n += 1; kind = f['kind'] if f['kind'] != 'none' else 'date'; v = (keep or {}).get(f['key']) or dict(date=(datetime.date(2031, 3, 2) + datetime.timedelta(days=9 * n)).isoformat(), number=str(700 + 11 * n)).get(kind, ['Lamp', 'Harbour', 'Meadow', 'Quarry', 'Orchard'][n % 5] + ' example')
        out.append(dict(key=f['key'], label=f['label'], kind=kind, value=v, raw=v, source=dict(where='a made-up example', line=0, quote='%s: %s' % (f['label'], v))))
    return out


# ---------- what the owner can do. Each gives a new batch and leaves the old one as it was
def example(b, i, name):
    """“Name these like this one.” The same for an answer to a question: the rules that give another name are out."""
    b = copy.deepcopy(b); d = doc_of(b, i); text = stem(d, name)
    if not text: raise Bad('Write the name first.')
    b['examples'] = [e for e in b['examples'] if e['id'] != i] + [dict(id=i, text=text)]
    if b['base'] and len(b['examples']) == 1: b['base'] = None
    order_dates(b)
    if not fitting(b): raise Bad('No simple rule gives all your examples. Keep this name for this one file, or change it.')
    return b


def answer(b, i, text):
    """The answer to a question, as it was shown. A name that no rule gives is kept for this one file."""
    try: return example(b, i, text), True
    except Bad: return pin(b, i, text), False


def answer_made_up(b, q, n):
    """The answer to a made-up example: it decides between the rules, and leaves no example behind."""
    b = copy.deepcopy(b); d, want = q['doc'], q['options'][n]['text']; keep = [r for r, _ in fitting(b) if work(r, d)['text'] == want]
    if not keep: raise Bad('That answer does not fit any more.')
    b['base'] = keep[0]; b['examples'] = []; return b


def pin(b, i, name):
    b = copy.deepcopy(b); d = doc_of(b, i)
    if d.get('problem') and not d['sha']: raise Bad(d['problem'])
    text = stem(d, name); made, notes = tidy_name(text, d['ext'])
    if made is None: raise Bad(notes[0])
    b['pins'][i] = text; b['skips'] = [x for x in b['skips'] if x != i]; return b


def unpin(b, i): b = copy.deepcopy(b); b['pins'].pop(i, None); return b
def skip(b, i): b = copy.deepcopy(b); b['skips'] = [*b['skips'], i]; return b
def unskip(b, i): b = copy.deepcopy(b); b['skips'] = [x for x in b['skips'] if x != i]; b['passed'] = [x for x in b['passed'] if x != i]; return b
def later(b, i): b = copy.deepcopy(b); b['passed'] = [*b['passed'], i]; return b   # another file may show the same difference
def number(b, i): b = copy.deepcopy(b); b['numbered'] = [*b['numbered'], i]; return b


def correct(b, to, when=None, scope=None, item=None, instead=None, said=''):
    """“Use the issue date for reimbursements.” to: the field to take. instead: the fields it replaces, or None for those of the same kind that the rule uses."""
    b = copy.deepcopy(b); strong = fitting(b)
    if not strong: raise Bad('Show one example first.')
    scope = scope or ('matching' if when else 'item' if item else 'batch')
    if scope not in RANK or (scope == 'matching') != bool(when) or (scope == 'item') != bool(item): raise Bad('It is not clear for which files this counts.')
    kinds = lambda k: next((f['kind'] for d in b['docs'] for f in d['fields'] if f['key'] == k and f['value'] is not None), None); kind = kinds(to)
    if not kind: raise Bad('No file has a value for that.')
    used = {p['field']: p['as'] for r, _ in strong for p in r['parts'] if 'field' in p and kinds(p['field']) == kind}
    if instead is None: instead = sorted(used)
    if not instead: raise Bad('The names hold nothing that this could replace.')
    for r, _ in strong:
        if len([p for p in r['parts'] if p.get('field') in instead]) > 1: raise Bad('The names hold more than one of these. Say which one to change.')
    how = used.get(instead[0], next(iter(FORMATS[kind]))); part = {'field': to, 'as': how}
    b['corrections'] = [c for c in b['corrections'] if (c['scope'], c['when'], c['id']) != (scope, when, item) or not set(c['instead']) & {*instead, to}]   # the same thing said again counts anew
    b['corrections'].append(dict(n=max([c['n'] for c in b['corrections']], default=0) + 1, scope=scope, when=when, id=item, instead=sorted(set(instead) | {to}), part=part, said=said[:300])); return b


def drop(b, n): b = copy.deepcopy(b); b['corrections'] = [c for c in b['corrections'] if c['n'] != n]; return b


def add(b, docs):
    """More files for the same batch. Nothing that was decided changes."""
    b = copy.deepcopy(b); b['docs'] = [*b['docs'], *docs]; return order_dates(b)


def diff(old, new, there=()):
    """What a change does: [dict(id, source, before, after, was, now)], only the files for which something is different."""
    a, z = ({i['id']: i for i in plan(b, there)['items']} for b in (old, new)); out = []
    for i, x in z.items():
        o = a.get(i)
        if o is None or (o['state'], o['name'], o.get('could')) != (x['state'], x['name'], x.get('could')): out.append(dict(id=i, source=x['source'], before=o and o['name'], after=x['name'], was=o and o['state'], now=x['state']))
    return out


# ---------- why
def condition(b, when):
    if not when: return ''
    label = next((f['label'] for d in b['docs'] for f in d['fields'] if f['key'] == when['field']), when['field']); return '%s is “%s”' % (label, when['is'])


def in_words(b, c):
    f = next((f for d in b['docs'] for f in d['fields'] if f['key'] == c['part']['field'] and f['value'] is not None), None); what = named(None, f) if f else c['part']['field']
    return 'Use %s%s' % (what, dict(batch=' for all files', item=' for this file').get(c['scope'], ' where %s' % condition(b, c['when'])))


def why(b, i, there=()):
    """Why this file is called what it is called: [dict(kind, text, source)], from the words in the file to the decision that counts."""
    p = plan(b, there); it = next(x for x in p['items'] if x['id'] == i); d = doc_of(b, i); out = []
    if it['pinned']: return [dict(kind='pin', text='You wrote this name yourself. No rule and no correction changes it.', source=None)]
    if it['state'] == 'duplicate': return [dict(kind='duplicate', text='It is the same file as “%s”, byte for byte. Only that one gets a name.' % doc_of(b, it['of'])['name'], source=None)]
    if it['state'] in ('missing', 'unclear'): return [dict(kind=it['state'], text=it['notes'][0] + ' Without it there is no name, so the file is left for you.', source=it.get('source_of'))]
    if not p['rule'] or it['state'] in ('waiting', 'unread', 'skipped'): return [dict(kind='none', text=(it['notes'] or ['There is no rule for it yet.'])[0], source=None)]
    rule, used, clash = with_corrections(p['rule'], b['corrections'], d)
    if clash: return [dict(kind='conflict', text='“%s” and “%s” both count for this file and give different names.' % tuple(in_words(b, c) for c in clash), source=None)]
    for n, f, text in work(rule, d)['uses']: out.append(dict(kind='source', text='“%s” is the %s.' % (text, named(d, f)), source=f['source'], field=f['key']))
    for e in b['examples']:
        if e['id'] != i: out.append(dict(kind='example', text='You named “%s” “%s”.' % (doc_of(b, e['id'])['name'], e['text'] + doc_of(b, e['id'])['ext']), source=None, id=e['id']))
        else: out.append(dict(kind='example', text='You gave this name yourself, as an example.', source=None, id=i))
    if b['base'] and not b['examples']: out.append(dict(kind='remembered', text='You asked DENBOX to remember this rule.', source=None))
    for c in used:
        f = look(d, c['when']['field']) if c['when'] else None; out.append(dict(kind='correction', text='Your correction: %s.' % in_words(b, c), source=f and f['source'], n=c['n'], said=c['said']))
    return out


# ---------- small tests that a correction leaves behind
def final(b):
    """The rule with all corrections for files that are not in this batch, or None while something is still open."""
    strong = fitting(b)
    if not strong: return None
    rule = copy.deepcopy(strong[0][0])
    for c in sorted((c for c in b['corrections'] if c['scope'] != 'item'), key=lambda c: RANK[c['scope']]):
        rule['cases'] = [*rule.get('cases', []), *(dict(when=c['when'], at=i, part=c['part']) for i in places(strong[0][0], c))]
    return valid(rule)


def promise(b, c=None):
    """The test of a correction (or of the rule itself): made-up files with different values, one for which it counts and one for which it does not, and their names. No value of a real file is in it, but the word of the condition."""
    rule = final(b); keys = {p['field'] for p in rule['parts'] if 'field' in p} | {k for r, _ in fitting(b) for k in (p.get('field') for p in r['parts']) if k}
    for x in b['corrections']: keys |= {x['part']['field'], *x['instead'], *([x['when']['field']] if x['when'] else [])}
    kinds = {}
    for d in b['docs']:
        for f in d['fields']:
            if f['key'] in keys and (f['key'] not in kinds or kinds[f['key']]['value'] is None): kinds[f['key']] = f
    like = dict(fields=[kinds[k] for k in sorted(kinds)]); cases = []
    for n, other in enumerate((False, True) if c and c['when'] else (False,)):
        keep = {c['when']['field']: 'Something else' if other else c['when']['is']} if c and c['when'] else {}
        d = dict(id='test', name='made up', ext='', sha='', fields=invent(like, keys, 7 * n, keep)); cases.append(dict(fields=[{k: f[k] for k in ('key', 'label', 'kind', 'value')} for f in d['fields']], want=work(rule, d)['text']))
    return dict(say=in_words(b, c) if c else 'The rule from your example', when=c and c['when'], cases=cases)


def broken(rule, promises):
    """The promises that a rule does not keep: [dict(n, say, values, want, got)]. Empty means that all hold."""
    out = []
    for n, p in enumerate(promises):
        for c in p['cases']:
            d = dict(id='test', name='made up', ext='', sha='', fields=[dict(f, raw=f['value'], source=None) for f in c['fields']]); got = work(rule, d)['text']
            if got != c['want']: out.append(dict(n=n, say=p['say'], values={f['label']: f['value'] for f in c['fields']}, want=c['want'], got=got)); break
    return out


def recipe(b, name):
    """What is kept when the owner says “Remember for next time”: the rule and its tests. No file, no name of one, and nothing the owner said."""
    p = plan(b)
    if p['question'] or p['counts'].get('undecided') or p['counts'].get('conflict'): raise Bad('Answer the open question first.')
    rule = final(b)
    if not rule: raise Bad('There is no rule to remember yet.')
    out = dict(v=VERSION, kind='names', name=' '.join(name.split())[:80] or 'My rule', rule=rule, promises=b['promises'] or [promise(b)])
    if broken(rule, out['promises']): raise Bad('The rule does not keep what it learned before.')
    return out


def opened(r):
    """A remembered rule from this or another computer, checked and tried on its own tests before it is used."""
    if not isinstance(r, dict) or r.get('v') != VERSION or r.get('kind') != 'names' or not isinstance(r.get('promises'), list): raise Bad('This rule comes from another version of DENBOX.')
    valid(r['rule'])
    try: bad = broken(r['rule'], r['promises'])
    except (KeyError, TypeError, ValueError): raise Bad('The tests of this rule cannot be read.')
    if bad: raise Bad('This rule does not do any more what it promised: %s. It gives “%s” instead of “%s”.' % (bad[0]['say'], bad[0]['got'], bad[0]['want']))
    return r


# ---------- names that are there already
def evidence(b, named_docs):
    """What the owner's own earlier files say about the open question: {option number: [names]}. named_docs: documents that already have a good name. A file
    counts only if exactly one option gives its name and another gives a different one."""
    p = plan(b); q = p['question']
    if not q: return {}
    strong = fitting(b); at = next(i for i in range(len(strong[0][0]['parts'])) if any(r['parts'][i] != strong[0][0]['parts'][i] for r, _ in strong)); out = {}
    for d in named_docs:
        fits = {json.dumps(r['parts'][at], sort_keys=True) for r, _ in strong if work(r, d)['text'] == stem(d, d['name'])}; all_ = {work(r, d)['text'] for r, _ in strong}
        if len(fits) != 1 or len(all_ - {None}) < 2: continue
        k = json.loads(fits.pop()).get('field'); n = next((n for n, o in enumerate(q['options']) if o['field'] == k), None)
        if n is not None: out.setdefault(n, []).append(d['name'])
    return out
