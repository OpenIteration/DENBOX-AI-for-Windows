"""Figures, dates and formulas for a task that works by itself (work.py), and tables that a spreadsheet opens safely. A formula is read as a tree of the
few things allowed here and never run as a program. Exact decimals, no guessing: what cannot be calculated says why."""
import ast, csv, datetime, io, re
from decimal import ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP, Decimal, InvalidOperation, localcontext

FIGURE = r'(?<![\w.,])[-+−]?\d+(?:[.,  \']\d+)*'

MONTHS = dict(jan=1, feb=2, mar=3, mär=3, apr=4, may=5, mai=5, jun=6, jul=7, aug=8, sep=9, oct=10, okt=10, nov=11, dec=12, dez=12)
_MONTH = r'(jan|feb|mar|mär|apr|may|mai|jun|jul|aug|sep|oct|okt|nov|dec|dez)[a-zä]*\.?'
DATES = (r'(?P<y>\d{4})-(?P<m>\d{2})(?:-(?P<d>\d{2}))?(?!\d)', r'(?P<d>\d{1,2})(?:st|nd|rd|th|\.)?\s+(?:of\s+)?(?P<m>%s),?\s+(?P<y>\d{4})' % _MONTH, r'(?P<m>%s)\s+(?P<d>\d{1,2})(?:st|nd|rd|th)?,?\s+(?P<y>\d{4})' % _MONTH,
         r'(?P<m>%s),?\s+(?P<y>\d{4})' % _MONTH, r'(?P<d>\d{1,2})\.(?P<m>\d{1,2})\.(?P<y>\d{4})', r'(?P<y>1[89]\d\d|20\d\d)(?!\d|[.,]\d|\s*(?:[$€£¥%]|(?:usd|eur|gbp|chf|dollars?|euros?|k?w|v|rpm|k?wh|mah|[mgt]b|px|hz|nm|kg|g|mg|lbs?|oz|k?m|cm|mm|ft|l|ml|h|min|metres?|meters?|people|inhabitants|pieces)\b))')


class Unfit(ValueError):
    """This cannot be calculated. Says why, for the model and the owner."""


def number(text):
    """The figure that these digits write, or None: 1,299.00 and 1.299,00 and 12,5."""
    s = str(text).strip().replace('−', '-').replace(' ', '').replace(' ', '').replace("'", '')
    if ',' in s and '.' in s: s = s.replace(',' if s.rfind('.') > s.rfind(',') else '.', '').replace(',', '.')
    elif ',' in s: s = s.replace(',', '') if re.fullmatch(r'[-+]?[1-9]\d{0,2}(,\d{3})+', s) else s.replace(',', '.')
    elif re.fullmatch(r'[-+]?\d{1,3}(\.\d{3}){2,}', s): s = s.replace('.', '')
    try: return Decimal(s)
    except InvalidOperation: return None


def numbers(text): return [n for m in re.finditer(FIGURE, str(text)) if (n := number(m.group())) is not None]


POINT = re.compile(r'(?<![\w.,])[1-9]\d{0,2}\.\d{3}(?![.,]?\w)(?!\s*(?:€|euros?)?\s*(?:/|per|pro|je)\s*(?:l|liter|litre|kwh|km|min)\b)', re.I)   # 1.200: one thousand two hundred in most of Europe, else a little more than one
# Words that nearly every sentence has. Those that also stand in English text, in names or in addresses are left out: die, van, per, com, los, las, el, en, met, an, in, was
ABROAD = re.compile(r"(?i)\b(?:der|das|und|ist|nicht|ein|eine|einen|einem|einer|im|ich|wir|sie|mit|für|auf|von|vom|zu|zum|zur|den|dem|sind|wie|viel|wird|auch|oder|bei|nach|kostet|le|une|et|pour|dans|avec|du|sont|qui|sur|combien|una|para|por|con|que|del|cuánto|cuesta|"
                    r"gli|di|che|della|sono|nel|quanto|costa|het|een|voor|niet|zijn|hoeveel|uma|não|dos|og|och|att|är|til|jest|nie|ile|się)\b")
HOME = re.compile(r"(?i)\b(?:the|and|of|are|with|this|that|these|you|your|its|from|what|how|has|have|my|which|each|much|many|does)\b")
WHERE = re.compile(r'(?i)(?:https?://|www\.)\S+|\S+@\S+|(?:[\w-]+\.)+[a-z]{2,24}\b(?:/\S*)?')


def european(text):
    """Whether a text writes its figures with a point for thousands: it has a comma before cents, or is clearly not in English."""
    if re.search(r'(?<![\d.,])\d{1,3}(?:\.\d{3})*,\d{2}(?!\d)\s?(?:€|eur)|(?:€|eur)\s?\d{1,3}(?:\.\d{3})*,\d{2}(?!\d)', str(text), re.I): return True
    text = WHERE.sub(' ', str(text)); there = [w.lower() for w in ABROAD.findall(text)]
    return len(set(there)) > 2 and len(there) > 2 * len(HOME.findall(text)) and len(there) * 20 > len(re.findall(r'[^\W\d_]+', text))


def dates(text):
    """The dates in a text as 1932-05-14, 1932-05 or 1932, in their order. A figure with a unit is not a year."""
    out, s = [], str(text)
    for p in DATES:
        def take(m):
            y, mo, d = m['y'], m.groupdict().get('m'), m.groupdict().get('d')
            mo = MONTHS.get(mo[:3].lower()) if mo and not mo.isdigit() else int(mo or 0)
            if mo and mo > 12 or d and int(d) > 31: return m[0]
            out.append((m.start(), y + ('-%02d' % mo if mo else '') + ('-%02d' % int(d) if d else '')))
            return ' ' * len(m[0])
        s = re.sub(r'(?<![\w.,$€£¥-])' + p, take, s, flags=re.I)
    return [d for _, d in sorted(out)]


CONSTANTS = {Decimal(n) for n in (0, 1, 2, 7, 10, 12, 24, 30, 52, 60, 100, 365, 1000)}   # figures that anybody may use: days of a week, months, minutes, per cent


def known(n, given):
    """Whether a figure in a formula comes from what was given: as it is, or as a percentage of it written as a factor (19 as 0.19, 1.19 or 0.81)."""
    return n in given or n in CONSTANTS or any(n * 100 == g or (n - 1) * 100 == g or (1 - n) * 100 == g for g in given)


def day(x):
    d = dates(x) if isinstance(x, str) else []
    if isinstance(x, datetime.date): return x
    if len(d) != 1 or len(d[0]) != 10: raise Unfit('“%s” is not a full date such as "2026-03-14".' % str(x)[:40])
    try: return datetime.date.fromisoformat(d[0])
    except ValueError: raise Unfit('There is no such day: %s.' % d[0])


def clock(x):
    m = re.fullmatch(r'\s*(\d{1,2})[:.](\d{2})\s*(am|pm)?\s*', str(x), re.I)
    if not m or int(m[1]) > 24 or int(m[2]) > 59: raise Unfit('“%s” is not a time such as "17:15".' % str(x)[:40])
    h = int(m[1]) % 12 + 12 * (m[3].lower() == 'pm') if m[3] else int(m[1])
    return Decimal(h) + Decimal(int(m[2])) / 60


PERCENT = 'per_cent'   # how solve() notes a figure with a % sign, so that it can tell “a + 19%” from “a + 0.19”


def solve(text, given=()):
    """One formula: (figure or date, [figures in it that nobody gave]). Known: + - * / ( ), round, up, down (to whole ones, or to the second figure), min, max,
    sum, average, days(from, to), hours("8:30", "17:15") and a date + or - days. Nothing else runs."""
    strange = []

    def after(a, n):
        try: return a + datetime.timedelta(days=int(n))
        except (OverflowError, ValueError): raise Unfit('That day cannot be calculated.')

    def share(x):
        """Whether this part of the formula is a percentage, or percentages added up."""
        if isinstance(x, ast.Call) and isinstance(x.func, ast.Name) and x.func.id == PERCENT: return True
        if isinstance(x, ast.UnaryOp): return share(x.operand)
        if isinstance(x, ast.BinOp): return share(x.left) and (isinstance(x.op, (ast.Mult, ast.Div)) or share(x.right))
        return False

    def go(x, depth=0):
        if depth > 30: raise Unfit('The formula is too deep.')
        if isinstance(x, ast.Constant) and type(x.value) in (int, float, str):
            if isinstance(x.value, str): return x.value
            n = Decimal(ast.get_source_segment(text, x).replace('_', ''))
            if not known(n, given) and n not in strange: strange.append(n)
            return n
        if isinstance(x, ast.UnaryOp) and isinstance(x.op, (ast.USub, ast.UAdd)):
            n = figure(go(x.operand, depth + 1))
            return -n if isinstance(x.op, ast.USub) else n
        if isinstance(x, ast.BinOp) and isinstance(x.op, (ast.Add, ast.Sub, ast.Mult, ast.Div)):
            a, b = (day(v) if isinstance(v, str) else v for v in (go(x.left, depth + 1), go(x.right, depth + 1)))
            if isinstance(x.op, (ast.Add, ast.Sub)) and share(x.right) and not share(x.left):   # “1200 + 19%” is 19 per cent more than 1200, as on a pocket calculator
                if isinstance(a, datetime.date): raise Unfit('A day has no percentage.')
                b = figure(a) * figure(b)
            if isinstance(a, datetime.date) and isinstance(x.op, (ast.Add, ast.Sub)):
                if isinstance(b, Decimal): return after(a, b if isinstance(x.op, ast.Add) else -b)
                if isinstance(x.op, ast.Sub): return Decimal((a - b).days)
            a, b = figure(a), figure(b)
            if isinstance(x.op, ast.Div) and not b: raise Unfit('That would divide by zero.')
            return a + b if isinstance(x.op, ast.Add) else a - b if isinstance(x.op, ast.Sub) else a * b if isinstance(x.op, ast.Mult) else a / b
        if isinstance(x, ast.Call) and isinstance(x.func, ast.Name) and not x.keywords and x.args:
            if x.func.id == PERCENT: return figure(go(x.args[0], depth)) / 100
            f, vs = x.func.id.lower(), [go(a, depth + 1) for a in x.args]
            if f == 'days' and len(vs) == 2: return Decimal((day(vs[1]) - day(vs[0])).days)
            if f == 'hours' and len(vs) == 2: return (clock(vs[1]) - clock(vs[0]) + 24) % 24   # over midnight too
            if f in ('round', 'up', 'down') and len(vs) in (1, 2):
                n, to = figure(vs[0]), figure(vs[1]) if len(vs) == 2 else Decimal(1)
                if len(vs) == 2 and f == 'round': to = Decimal(10) ** -int(to) if 0 <= to <= 6 else to
                if to <= 0: raise Unfit('That cannot be rounded.')
                return (n / to).to_integral_value(dict(round=ROUND_HALF_UP, up=ROUND_CEILING, down=ROUND_FLOOR)[f]) * to
            if f in ('min', 'max', 'sum', 'average'):
                ns = [figure(v) for v in vs]
                return dict(min=min, max=max, sum=sum, average=lambda n: sum(n) / len(n))[f](ns)
        raise Unfit('A formula holds only figures, + - * / ( ) and round, up, down, min, max, sum, average, days, hours.')

    def figure(n):
        if not isinstance(n, Decimal): raise Unfit('Dates and times are used with days(from, to), hours(from, to) and a date + days.')
        return n
    text = str(text).strip().replace('×', '*').replace('÷', '/').replace('−', '-')
    if '(' not in text: text = re.sub(r'(?<=\d),(?=\d{3}(?!\d))', '', text)
    elif re.search(r'[a-z]\(', text, re.I) and re.search(r'(?<![\d.])\d{1,3}(?:,\d{3})+(?!\d)', re.sub(r'"[^"]*"|\'[^\']*\'', '""', text)):   # in round(…) and min(…) a comma parts two figures
        raise Unfit('Write figures without a comma for thousands (1200, not 1,200), and put a space after a comma that parts two figures.')
    text = re.sub(r'[$€£¥]\s*(?=\d)|(?<=\d)\s*[$€£¥]', '', re.sub(r'(\d+(?:\.\d+)?)\s*%', PERCENT + r'(\1)', text))
    if len(text) > 400: raise Unfit('The formula is too long.')
    parts = re.split(r'("[^"]*")', text)   # what stands in quotes stays; a day outside them is put into quotes
    for i in range(0, len(parts), 2): parts[i] = re.sub(r'\b\d{1,2}\.? [A-Za-zäÄ]{3,9}\.? \d{4}\b|\b[A-Z][a-z]{2,8} \d{1,2}, \d{4}\b|\b\d{4}-\d{2}-\d{2}\b', lambda m: '"%s"' % m[0] if [len(d) for d in dates(m[0])] == [10] else m[0], parts[i])
    text = ''.join(parts)
    try: tree = ast.parse(text, mode='eval').body
    except (SyntaxError, ValueError, RecursionError, MemoryError): raise Unfit('The formula cannot be read. Use figures, + - * / and brackets.')
    with localcontext() as c:
        c.prec = 40
        try: n = go(tree)
        except (InvalidOperation, ArithmeticError): raise Unfit('The formula gives no figure.')
        return (day(n) if isinstance(n, str) else cut(n, 12).normalize() + 0 if isinstance(n, Decimal) else n), strange


def cut(n, places):
    """A figure rounded to so many places. One with more digits than can be calculated with stays as it is."""
    try: return round(n, places)
    except InvalidOperation: return n


def said(n):
    """A figure as a person writes it, with six decimals at most."""
    return format(cut(n, 6).normalize() + 0, 'f')


SKIPPED = r'[^\S\r\n\t]|[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\u00ad\u061c\u180e\u200b-\u200f\u2028-\u202e\u2060-\u206f\ufeff\ufff9-\ufffb]'   # what a program may pass over at the start of a cell: spaces and what nobody sees
STARTS = re.compile(r'(?:^|[,;\t\r"|])(?:%s)*(?=[=+@＝＋－＠-])' % SKIPPED, re.M)
NUMBER = re.compile(r'[+-]?(?:(?:[$€£¥₹][^\S\r\n\t]*)?\d[\d.]*(?:e[+-]?\d+)?(?:[^\S\r\n\t]*[%€$£°a-z]{1,6})?)?[^\S\r\n\t]*(?:"[^\S\r\n\t]*)?(?:$|[,;\t\r|])', re.I | re.M)


def tame(text):
    """A table as text, with a mark before every cell that a spreadsheet would take for a formula, whichever sign it takes for the end of a cell. Figures stay."""
    text = text.replace('\0', '')
    return STARTS.sub(lambda m: m[0] if NUMBER.match(text, m.end()) else m[0] + "'", text)


def table(rows):
    """CSV that a spreadsheet opens as text and figures only: a cell that would be taken for a formula gets a mark in front (as textfile.py)."""
    out = io.StringIO()
    cell = lambda c: "'" + c if re.match(r'(?:%s|\s)*[=+@＝＋－＠-]' % SKIPPED, c) and not re.fullmatch(r'\s*[+-]?[\d.,]+(e[+-]?\d+)?%?\s*', c, re.I) else c
    csv.writer(out, lineterminator='\n').writerows([[cell(' '.join(str(c).split())) for c in r] for r in rows])
    return ('﻿' + out.getvalue()).encode()   # the mark in front lets Excel read accents
