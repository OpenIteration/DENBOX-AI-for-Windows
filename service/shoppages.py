"""The pages of a shop where somebody is signed in, as facts: the list of orders, and the basket or the last page before paying (docs/CHAT_AGENT.md, “Buying”). Shared by all systems; text in, plain dicts out,
no web, no model and no clock of its own.

What a page does not say is left open and named. A list of orders counts as read to its end only if the page itself says how many there are or how far it goes, and nothing on it leads to more. A basket
counts only if each amount has a name and all of them add up to the total. An address is never handed on: only that it is the saved one, or its short name."""
import pathlib, re, runpy

_of = lambda name: runpy.run_path(str(pathlib.Path(__file__).resolve().with_name(name)))
D = _of('deal.py'); E = D['E']; flat, moneys, said = E['flat'], E['moneys'], E['said']
lines_of = D['lines_of']

# ---- the list of orders
NUMBER = re.compile(r'\border\s*(?:number|no\.?|nr\.?|id|#)?\s*[:#]?\s*#?\s*(?P<n>(?=[A-Z0-9-]*\d)[A-Z0-9][A-Z0-9-]{3,30})\b', re.I)
PLACED = re.compile(r'\b(?:order(?:ed)?(?: was)? (?:placed|date|on)|placed(?: on)?|ordered(?: on)?|purchased(?: on)?|bestellt am)\b\s*[:\-–]?\s*(?P<d>.{4,28})', re.I)
STATE = re.compile(r'\b(?:delivered|shipped|on its way|arriving|preparing|processing|out for delivery|picked up|completed?|confirmed|cancell?ed|returned|refunded|return (?:started|complete)|awaiting \w+|payment (?:pending|failed))\b', re.I)
MORE = re.compile(r'^\W*(?:(?:load|show|view|see) (?:\w+ )?(?:more|older|earlier|all)(?: orders?)?|next(?: page)?|older(?: orders?)?|weiter|mehr (?:laden|anzeigen)|page \d+ of \d+|[›»→]|2)\W*$', re.I)
NONE = re.compile(r"\b(?:you (?:have|['’]ve|haven['’]?t|have not)[^.\n]{0,20}\b(?:no|not|any|placed)\b[^.\n]{0,20}\borders?\b|no orders (?:yet|found|placed|to show)|you have no (?:past |previous )?orders|0 orders)", re.I)
COUNT = re.compile(r'\b(?:showing |orders? )?(?:1\s*[-–]\s*)?(?P<shown>\d{1,4}) of (?P<all>\d{1,4})(?: orders?)?\b|\b(?P<only>\d{1,4}) orders?\b(?: (?:placed|made|in|since|total|found))?', re.I)
SINCE = re.compile(r'\b(?:(?:in|from|for|within) )?(?:the )?((?:last|past) (?:\d{1,2} |\w+ )?(?:days|weeks|months|years|month|year))\b|\b(all (?:your |my |past )?orders)\b|\b(?:orders? (?:in|from|since)|placed in|since) ((?:19|20)\d\d)\b', re.I)
IS_ORDERS = re.compile(r'\b(?:(?:your|my|past|previous|recent) (?:orders|purchases)|order history|purchase history|meine bestellungen)\b', re.I)
TO_ORDERS = re.compile(r'^\W*(?:(?:returns? (?:&|and) )?(?:(?:your|my|view|see|all|past|track) )*(?:orders|purchases)|order (?:history|status)|purchase history|(?:meine )?bestellungen)(?: (?:&|and) returns?)?\W*$', re.I)
SIGNIN = re.compile(r"\b(?:sign in|log ?in|anmelden)\b[^.\n]{0,40}\b(?:to (?:see|view|continue|your)|account|orders)\b|\b(?:enter|type) your password\b", re.I)


def is_orders(page):
    """Whether this page is the list, and not one that only leads to it: nearly every page of a shop has a link “Your orders”."""
    links = {flat(n).casefold() for n, _ in page['links']}
    return bool(IS_ORDERS.search(page['title'])) or any(IS_ORDERS.search(l) and l.casefold() not in links and len(l) < 40 and not any(TO_ORDERS.match(w) and w.casefold() in links for w in (l, *re.split(r'\s{2,}|\s\|\s', l))) and l.casefold() in ('your orders', 'my orders', 'order history', 'past orders', 'purchase history', 'your purchases') for l in lines_of(page['text'])[:20])


# What leads on to orders that this page does not show, beside MORE: an older time, or a drawer of its own.
OLDER = re.compile(r'^\W*(?:(?:view|see|show|load|go to|all|your|my) )*(?:(?:orders?|purchases?|bestellungen) (?:placed |made |from )?(?:before|until|prior to|older than|vor|bis)\b.{2,30}|(?:older|earlier|archived|hidden|in-?store|store) (?:orders?|purchases?)|(?:orders?|purchases?) archive|archived?|ältere bestellungen|bestellarchiv)\W*$', re.I)
# A line inside an order that says that not all of its things are shown.
REST = re.compile(r'^\W*(?:(?:and|und|plus)\b|\+)?\s*(?:(?:view|see|show|display|expand) )?(?:(?:all|the|other|another|alle|noch) )*(?:\d{1,3}|one|two|three|several|some|einen?|zwei|drei)? ?(?:(?:more|others?|additional|further|remaining|weitere[nrs]?)(?: (?:\w+ )?(?:items?|products?|things?|articles?|artikel|produkte?|pieces?))?(?: (?:in|of|from) (?:this|the|your) order)?)\W*$', re.I)
ALL = re.compile(r'^\W*(?:(?:view|see|show|display|expand)(?: all| the)?(?: \d+)?|all(?: \d+)?|other|alle(?: \d+)?) (?:items?|products?|articles?|artikel|produkte)(?: (?:in|of|from) (?:this|the|your) order| anzeigen)?\W*$', re.I)
HAS = re.compile(r'^\W*(?:(?:items?|artikel|products?)\s*[:(]\s*(\d{1,3})\)?|(\d{1,3}) (?:items?|artikel|products?|pieces?)\b.{0,24})\W*$', re.I)
PARTLY = re.compile(r"\b(?:some|other|more|older|not all|certain)\b[^.\n]{0,30}\b(?:orders?|purchases?)\b[^.\n]{0,30}\b(?:not|n['’]t|elsewhere|separate\w*|hidden|missing)\b|\bnot all\b[^.\n]{0,30}\b(?:orders?|purchases?)\b|\bonly (?:your |the )?(?:open|current|active|unshipped|latest|recent|last|online)\b[^.\n]{0,30}\borders?\b|\b(?:filtered by|results? for|filter(?:s)? (?:applied|active))\b|\b(?:orders?|purchases?)\b[^.\n]{0,40}\b(?:could ?n[o'’]t|could not|cannot|can['’]?t) be (?:shown|loaded|displayed)\b", re.I)
BEFORE = re.compile(r'\b(?:orders?|purchases?|placed) (?:placed |made |from )?((?:before|until|prior to|older than) (?:\w+ )?(?:\d{1,2},? )?(?:19|20)\d\d)\b', re.I)
PAGE = re.compile(r'(?:page|seite|start|offset|index|/p)[=/_-]?\d+', re.I)


def onward(page):
    """[(name, address)] of the links of a list of orders that lead to more of them, in their order: the next page, a page by its number, older orders, an archive."""
    plain = lambda a: re.sub(r'\d+', '', a)
    return [(n, a) for n, a in page['links'] if MORE.match(n) or OLDER.match(n) or re.fullmatch(r'\W*\d{1,2}\W*', n) and (PAGE.search(a) or plain(a) == plain(page['url']))]


def _page(p, now):
    """One page of the list as it stands there. done: names of links that were followed; more: the others."""
    lines = lines_of(p['text']); done = {flat(n).casefold() for n in p.get('done', ())}; more = [n for n in map(flat, p.get('more', ())) if n.casefold() not in done]; page = '\n'.join(lines); names = {n.casefold() for n in more} | done
    out = dict(rows=[], why='', since='', told=None, of=False, empty='', here=True)
    if SIGNIN.search(page) and not NUMBER.search(page): return dict(out, here=False, why='the shop wants you to sign in first')
    if not IS_ORDERS.search(page) and not NUMBER.search(page): return dict(out, here=False, why='this page is not the list of your orders')
    rows, row = [], None
    for l in lines:
        n, d = NUMBER.search(l), PLACED.search(l); d = d if d and dated(d['d']) else None; when = D['day'](re.split(r'\s[|·•]\s|,? order\b', d['d'])[0], now.replace(year=now.year - 1))[0] if d else None
        if (n or d) and (row is None or n and row['number'] and row['number'] != n['n'] or d and not n and row['date'] and row['items']): row = dict(number='', date='', state='', items=[], count=0, has=0, rest=''); rows.append(row)
        if row is None: continue
        if n and not row['number']: row['number'] = n['n']
        if d and not row['date']: row['date'] = flat(d['d']).rstrip('.,')[:28] if not when else written(d['d'])
        if s := STATE.search(l): row['state'] = row['state'] or l[:60]
        if n or d or s:
            for x in re.split(r'\s*[|·•]\s*|\s{2,}|,\s(?=\d+ )', l): row['has'] = max(row['has'], int(m[1] or m[2]) if (m := HAS.match(x)) else 0); row['rest'] = row['rest'] or (x[:60] if REST.match(x) or ALL.match(x) else '')
            if m := re.search(r'\b(\d{1,3}) (?:items?|artikel|products?|produkte?)\b', l, re.I): row['has'] = max(row['has'], int(m[1]))
        if n or d or MORE.match(l) or OLDER.match(l) or SINCE.fullmatch(l): continue
        if REST.match(l) or ALL.match(l): row['rest'] = row['rest'] or l[:60]
        elif m := HAS.match(l): row['has'] = max(row['has'], int(m[1] or m[2]))
        elif (q := QTY.search(l)) and len(l) < 24: row['count'] += int(q[1] or q[2]) - 1
        elif thing(l): row['items'].append(l[:160])
    rows = [r for r in rows if r['number'] or r['items']]; none = NONE.search(page) if not rows else None
    own = [l for l in lines if l.casefold() not in names]; at = [(l, m) for l in own for rx in (SINCE, BEFORE) for m in rx.finditer(l)]; beside = [x for x in at if COUNT.search(x[0])] or at   # the time that stands beside the count is the one that is shown
    says = list(dict.fromkeys('your orders ' + m[1] if m.re is BEFORE else 'the ' + m[1].casefold() if m[1] else 'all your orders' if m[2] else 'your orders since %s' % m[3] if re.search(r'since\s*$', l[:m.start(3)], re.I) else 'your orders of %s' % m[3] for l, m in beside))
    head = next((k for k, l in enumerate(lines) if NUMBER.search(l) or PLACED.search(l) and dated(l)), 0)   # above the first order “Orders before October 2026” is the heading of this page
    left = [l for l in [*(l for k, l in enumerate(lines) if k > head or not (BEFORE.search(l) and l.casefold() not in names)), *more] if (MORE.match(l) or OLDER.match(l)) and l.strip() != '2' and l.casefold() not in done] or [l for l in more if re.fullmatch(r'\W*\d{1,2}\W*', l)]
    c = next((m for m in COUNT.finditer(page) if m['all'] or m['only']), None); short = next((r for r in rows if r['rest'] or r['has'] > len(r['items']) + r['count']), None)
    why = 'the page is too long to be read to its end' if p.get('cut') else 'the page leads on to more of them' if left else 'the page says that it does not show all of them' if PARTLY.search(page) else 'one of them has more in it than the page shows' if short and short['items'] else 'one of them does not say what was in it' if any(not r['items'] for r in rows) else 'the page names several times, and does not say which one it shows' if len(says) > 1 else ''
    return dict(out, rows=rows, why=why, since=says[0] if len(says) == 1 else '', told=int(c['all'] or c['only']) if c else None, of=bool(c and c['all']), empty=flat(none[0]) if none else '')


def orders(text, now, more=()):
    """dict(orders=[dict(items, number, date, state)], complete, since, empty, why) for checkout.duplicates. text: of one page, or [dict(text, more, done, cut)] of all that were read, one after the other. more: the names of
    the links and buttons of the page, which can lead to older orders. It is complete only if each page was read to its end, nothing leads on, and the number of orders is the one that the shop names."""
    got = [_page(p, now) for p in ([dict(text=text, more=more)] if isinstance(text, str) else text)]; first = got[0]
    if not first['here']: return dict(orders=None, complete=False, since='', empty='', why=first['why'])
    rows, times, why = [], {}, next((g['why'] for g in got if g['why']), ''); since = first['since']
    for g in got:
        since = g['since'] or since; t = times.setdefault(since, dict(told=[], of=False, n=0, bare=False)); new = [r for r in g['rows'] if r not in rows]; rows += new; t['n'] += len(new); t['bare'] |= not g['rows'] and not g['empty']
        if g['told'] is not None: t['told'].append(g['told']); t['of'] |= g['of']
    empty = '' if rows else next((g['empty'] for g in got if g['empty']), '')
    for t in times.values():   # one head for all pages of a time, or a count on each of them
        if why: break
        fits = t['told'] and (len(set(t['told'])) == 1 and t['told'][0] == t['n'] and not (t['bare'] and t['n']) or not t['of'] and sum(t['told']) == t['n'])
        if t['told'] and not fits: why = 'the page says that there are %d and shows %d' % (max(t['told']), t['n'])
        elif not t['told'] and not empty and '' not in times: why = 'the page does not say how many there are'
    why = why or ('the page does not say how far back it goes' if '' in times else '')
    return dict(orders=[{k: r[k] for k in ('number', 'date', 'state', 'items')} for r in rows], complete=not why, since=' and '.join(t for t in times if t), empty=empty, why=why)


def numbers(text):
    """All on a list of orders that can be the number of one, so that none of them is taken for a new one. A day or a model among them does no harm."""
    return {m[0] for m in re.finditer(r'(?<![\w-])(?=[\w-]*\d)[A-Z0-9][A-Z0-9-]{3,59}(?![\w-])', str(text), re.I)}


dated = lambda t: re.search(r"(?:%s \d{1,2}(?:, ?\d{4})?|\d{1,2}\.? %s(?: \d{4})?|\d{4}-\d\d-\d\d|\d{1,2}[./]\d{1,2}[./]\d{2,4})" % (D['MON'], D['MON']), t, re.I)
written = lambda t: m[0] if (m := dated(t)) else flat(t)[:28]
BUTTON = re.compile(r'^\W*(?:(?:buy|order) (?:it )?again|track\b.*|return\b.*|write a .*|view .*|see .*|cancel\b.*|archive\b.*|details|invoice|help|contact .*|leave .*|get .*|menu|search\b.*|home|cart|basket|account|sign out|hello\b.*|hi\b.*|welcome\b.*|filter\b.*|sort\b.*|total\b.*|ship(?:ped)? to\b.*|qty\b.*|quantity\b.*|order (?:details|summary|total)\b.*)\W*$', re.I)


def thing(l):
    """Whether a line can be the name of something in an order: words, not a label, a price, a state or a button."""
    if len(l) < 4 or BUTTON.match(l) or IS_ORDERS.search(l) or COUNT.fullmatch(l): return False
    if (s := STATE.search(l)) and len(re.sub(r'\W', '', l)) - len(re.sub(r'\W', '', s[0])) < 22 and not D['models'](l): return False
    left = re.sub(r'\W|\d', '', re.sub('|'.join(re.escape(m[2]) for m in moneys(l)) or r'\b\B', '', l)); return len(left) > 3


# ---- the basket, or the last page before paying
SUB = re.compile(r'^\W*(?:(?:sub-?total|items?(?: total)?|merchandise(?: total)?|zwischensumme|artikel)\b[^$€£\d]{0,30}(?:\(?\d+ items?\)?)?)', re.I)
OFF = re.compile(r'\b(?:discount|savings?|coupon|promo(?:tion)?(?: code)?|rabatt|you save)\b', re.I)
QTY = re.compile(r'(?:\bqty\b|\bquantity\b|\bmenge\b|\banzahl\b|×|\bx)\s*[:.]?\s*(\d{1,3})\b|^\W*(\d{1,3})\s*[×x]\s', re.I)
HOWMANY = re.compile(r'^\W*(?:selected |your |ausgewählte )?(?:qty|quantity|menge|anzahl|stückzahl|number of items)\b\.?(?: selected| updated)?\W*(?P<n>\d{1,3})?(?![\w.,])', re.I)   # a line that begins with it is about that, however long
NAMED_N = re.compile(r'^\W*(?P<a>\d{1,3})\s*(?:[×x]|pcs\.?|stk\.?|stück|pieces? of|units? of)\s+(?=\D)(?P<x>.{4,})$|^(?P<y>.{4,}?)[\s,(–-]+(?:[×x]\s*(?P<b>\d{1,3})|(?P<c>\d{1,3})\s*(?:[×x]|pcs\.?|stk\.?|stück|pieces))\W*$', re.I)   # “2 x Sony …”, “Sony … x 2”
ITEMS = re.compile(r'\b(\d{1,3}) (?:items?|artikel|products?|produkte?|pieces?|stück|things)\b(?! (?:left|in stock|available|sold|or more|away|minimum|auf lager))|\b(?:items?|artikel|cart|basket|warenkorb)\s*[:(]\s*(\d{1,3})\s*\)?(?=\W*$)', re.I)   # how many the page counts
CARD = re.compile(r'\b(visa|master ?card|amex|american express|discover|maestro|paypal|apple pay|google pay|shop pay|klarna|debit card|credit card|bank account)\b(?:[^\n\d]{0,24}?(?:ending (?:in|with)|•+|\*+|x{2,}|\.{2,}|…)\s*[•*x. ]*(\d{4})\b)?', re.I)
PLACE = re.compile(r'\b(?:ship(?:ping|s)?|deliver(?:y|ing|ed)?|send(?:ing)?|lieferung) (?:to|address|an)\b\s*[:\-–]?\s*(.*)|\b(?:pick ?-?up (?:at|from)|collect (?:at|from))\b\s*[:\-–]?\s*(.*)', re.I)
LABEL = re.compile(r'^\W*(home|work|office|my home|zuhause|arbeit)\b', re.I)
CANCEL = re.compile(r'\bcancel(?:l?ed|lation|)\b', re.I)
CHOSEN = re.compile(r'(?<!not )\b(?:selected|chosen|your choice|ausgewählt|gewählt)\b|[●◉✓✔☑]', re.I)
ABOUT = re.compile(r'^\W*(?:(?:item )?condition|zustand|colou?r|farbe|size|größe|sold by|seller|verkauf durch|sku|item (?:no|number)|artikel\w*|model|brand|marke)\b\s*[:\-–#]', re.I)   # says something of the thing above it, and is none itself
PART_PAY = re.compile(r'^\W*(?:(?:or|oder|as low as|only|just|from|ab|pay|for|today|about|approx\w*|interest[- ]free|at|apr|a|per|every|each|im|pro|mo|months?|monthly|monat\w*|weeks?|\d+)\b\W*)*$', re.I)
WAY = lambda l: bool(D['ARRIVES'].search(l) or (D['SLOW'].search(l) or D['FAST'].search(l) or D['SHIPS'].search(l) or re.match(r'\W*[○◯●◉✓✔☑]', l)) and not D['models'](l) and not D['LEAVES'].search(l))   # a line about a way to be sent, whose day is the day it arrives
OFFERED = re.compile(r'^\W*(?:add|protect|get|include|need|want|hinzufügen)\b', re.I)
PAYS = re.compile(r'^\W*(?:place (?:your |my )?order|pay(?: now| \S+)?|buy now|complete (?:your )?(?:order|purchase)|submit order|order now|confirm (?:and|&) pay|jetzt kaufen|zahlungspflichtig bestellen)\W*$', re.I)


def basket(text, now, want, host=''):
    """What is in a basket or on the last page before paying: dict(lines=((name, n, each), …), extras, currency, tax, delivery, total, method, destination, promise, by, returns, cancel, member, recurring, used, stranger, colour,
    open=[what is not said]). Only amounts with a name count, and `open` says it if they do not add up. What comes again is an extra also if the page names no price for it. want: from deal.wanted()."""
    lines = [l for l in lines_of(text) if l == '2' or not MORE.match(l)]; out = dict(lines=(), extras=(), currency='', tax=None, delivery=None, total=None, method='', destination='', promise='', by='', returns='', cancel='', member='', recurring='', used='', stranger='', colour='', open=[], off=0)
    stop = next((n for n, l in enumerate(lines) if n and re.match(r'\W*(?:you (?:may|might) also like|customers also|recommended|recently viewed|related (?:items|products)|saved for later)\b', l, re.I)), len(lines)); lines = lines[:stop]; home = D['dollars'](lines, host); hide = D['hide']
    items, extras, sub, strange, cur = [], [], None, [], ''; last, many, there, ways, rates, summed, bare = '', 0, 0, [], [], False, False; unsure, told, maybe, skip = False, set(), [], 0   # unsure: how many is not readable, told: how many the page counts, maybe: what is saved or credited, which counts only if the sum needs it
    # last: a name that has no price yet, many: how many of it, there: lines that can still be the address, ways: the ways to be sent that the page offers
    chosen = lambda n: bool(CHOSEN.search(lines[n])) or n + 1 < len(lines) and bool(re.fullmatch(r'\W*(?:%s)\W*' % CHOSEN.pattern, lines[n + 1], re.I))
    for n, l in enumerate(lines):
        if skip: skip -= 1; continue
        m = D['amounts'](l, home); above = lines[n - 1] if n else ''
        told |= {int(x[1] or x[2]) for x in ITEMS.finditer(l)} if not thing_(l, want) else set()
        if not m and (h := HOWMANY.match(l)):   # “Qty” and its number, on one line or on two
            k = int(h['n']) if h['n'] else None; later = []
            while k is None and n + 1 + len(later) < len(lines) and len(later) < 12 and re.fullmatch(r'[\W_]*\d{1,3}[\W_]*', lines[n + 1 + len(later)]) or k is None and later == [] and n + 2 < len(lines) and re.fullmatch(r'[-−–+]', lines[n + 1]) and re.fullmatch(r'\d{1,3}', lines[n + 2]): later.append(lines[n + 1 + len(later)])
            nums = [int(re.sub(r'\D', '', x)) for x in later if re.search(r'\d', x)]; skip = len(later); there = 0
            if k is None and len(set(nums)) == 1: k = nums[0]
            if k is None: unsure = unsure or bool(nums) or not re.search(r'\b(?:price|preis|total|item|artikel)\b', ' '.join(lines[max(0, n - 2):n + 3]), re.I)   # a list to choose from, or nothing: a head of a table is neither
            elif last: many = k
            elif items: items[-1][1] = k
            else: unsure = True
            continue
        if CARD.search(l) and not out['method'] and (CARD.search(l)[2] or re.search(r'\bpay(?:ing|ment)?\b|\bpaid\b', l + ' ' + above, re.I)): c = CARD.search(l); out['method'] = c[1].title().replace('Paypal', 'PayPal').replace('Mastercard', 'Mastercard') + (' •••• ' + c[2] if c[2] else '')
        if (p := PLACE.search(l)) and not out['destination'] and not m:
            out['destination'] = place(p, lines[n + 1] if n + 1 < len(lines) else '')
            if not re.search(r'\d', p[1] or '') and p[2] is None: there = 5; out['destination'] = out['destination'] or ('Your address at the shop' if any(D['STREET'].search(x) or re.search(r'\b\d{4,5}\b', x) for x in lines[n + 1:n + 5] if not moneys(x)) else '')
            continue
        if (D['WRONG'].search(l) and not D['ASIF'].search(l)): out['stranger'] = out['stranger'] or hide(l)[:120]
        c = D['CONDITION'].match(l); c = c and (c['v'] or (lines[n + 1] if n + 1 < len(lines) else ''))
        if not m and (c and (D['OLD'].search(c) or D['GRADES'].match(c)) or D['OLD'].match(l) and len(l.split()) < 6): out['used'] = out['used'] or hide(l if not c or c in l else l + ' ' + c)[:120]; continue
        if ABOUT.match(l) and not m:
            if re.match(r'\W*(?:colou?r|farbe)', l, re.I) and (cs := D['colours'](l)): out['colour'] = out['colour'] or cs[0]
            continue
        if not m:
            if D['recurs'](l) or D['PLAN'].search(l) and D['PUT_IN'].search(l):
                extras.append(('warranty' if D['PLAN'].search(l) and not D['recurs'](l) else 'membership' if D['JOINS'].search(l) or re.search(r'member|mitglied|\bplus\b', l, re.I) else 'subscription', hide(l)[:80], 0, 'The page names no price: ' + hide(l)[:120])); out['recurring'] = out['recurring'] or hide(l)[:120]; continue
            day, _, words = D['promise'](l, now) if WAY(l) and not D['RETURNS'].search(l) else (None, False, '')
            if day and 0 <= (day - now.date()).days < 200: ways.append((day, hide(words)[:120], 0 if D['sent_free'](l) else None, chosen(n)))
            if D['RETURNS'].search(l) and not out['returns'] and re.search(r'\d+ ?-?(?:days?|tage)|\bfree\b|\bfinal\b|\bno\b|\bfee\b', l, re.I): out['returns'] = hide(l)[:160]
            if CANCEL.search(l) and not out['cancel'] and len(l) > 14: out['cancel'] = hide(l)[:160]
            if D['sent_free'](l) and not day and out['delivery'] is None: out['delivery'] = 0
            mine = fits(l, want) or bool(D['models'](l))
            if (q := QTY.search(l)) and len(l) < 24:
                there = 0
                if last: many = int(q[1] or q[2])
                elif items: items[-1][1] = int(q[1] or q[2])
            elif there and not mine and not CARD.search(l) and not re.search(r':\s*\S', l): there -= 1   # a line of the address is no name of a thing
            elif re.fullmatch(r'\d{1,3}', l) and (last or items) and any(HOWMANY.match(x) for x in lines[:n]):   # under a head “Qty”
                if last: many = int(l)
                else: items[-1][1] = int(l)
            elif thing(l) and (mine or not (day or CARD.search(l) or PAYS.match(l) or D['STREET'].search(l) or D['THERE'].search(l) or D['INSTAL'].search(l) or D['NO_AGAIN'].search(l) or CANCEL.search(l) or D['RETURNS'].search(l) or D['SAVES'].search(l) and not mine)):
                k = NAMED_N.match(l); k = k if k and (fits(k['x'] or k['y'], want) or not fits(l, want)) else None; last, many, there = (k['x'] or k['y'], int(k['a'] or k['b'] or k['c']), 0) if k else (l, 0, 0)
                if not k and mine and (k := re.match(r'(\d{1,2}) (?=[^\W\d])', l)) and not re.match(re.escape(k[0]), want['thing']): last, many = l[k.end():], int(k[1])
            continue
        there = 0; v = m[-1]; cur = cur or v[0]; own = re.sub('|'.join(re.escape(x[2]) for x in m), '', l); label = l if re.search(r'[^\W\d_]{3}', own) else above if not moneys(above) and not HOWMANY.match(above) else ''
        if v[0] != cur: strange.append(l); continue
        day = D['promise'](l, now) if WAY(l) else (None, False, '')
        if D['freefrom'](l, home) or D['SHIPS'].search(l) and re.search(r'\b(?:more|away|over|above|noch|fehlen|ab|über)\b', l, re.I) and re.search(r'\b(?:free|gratis|kostenlos\w*|frei\w*)\b', l, re.I): continue   # “free shipping over $50” charges nothing
        if D['TOTAL'].match(label) and not SUB.match(label): out['total'] = v[1]; bare = D['untaxed'](label)
        elif SUB.match(label): sub = v[1]
        elif D['TAXES'].match(label): out['tax'] = v[1] if not re.search(r'\b(?:incl\w*|inkl\w*|enth\w*|contains?|davon|of which)\b', label, re.I) else out['tax']   # what is in the total already is not added to it
        elif (OFF.search(label) or D['SAVES'].search(label)) and not D['models'](label) and not D['PLAN'].search(label) and not D['recurs'](label): maybe.append((v[1], bool(re.search(r'[-−–]\s*(?:[A-Z]{0,3}[$€£]|\d)|\(\s*[$€£]', l)), hide(label)[:120] if re.search(r'member|loyalty|rewards|club|plus', label, re.I) else ''))
        elif D['INSTAL'].search(label) and not D['recurs'](label): continue
        elif D['recurs'](label) and (D['AGAIN'].search(label) or D['RATES'].search(l)): extras.append(('membership' if D['JOINS'].search(label) or re.search(r'member|mitglied', label, re.I) else 'subscription', hide(own)[:80] or hide(label)[:80], v[1] if D['PUT_IN'].search(l) or not D['RATES'].search(l) else 0, hide(l)[:120])); out['recurring'] = hide(l)[:120]
        elif D['JOINS'].search(label): extras.append(('membership', hide(own)[:80] or hide(label)[:80], v[1], hide(l)[:120]))
        elif D['PLAN'].search(label) and OFFERED.match(label) and not D['PUT_IN'].search(l): continue   # only offered. If it is in the total all the same, the sums say so
        elif D['PLAN'].search(label): extras.append(('warranty', hide(own).strip(' :-–')[:80] or hide(label)[:80], v[1], ''))
        elif day[0] or D['FAST'].search(label) and not D['models'](label): ways.append((day[0] if day[0] and 0 <= (day[0] - now.date()).days < 200 else None, hide(day[2])[:120], v[1], chosen(n)))
        elif D['SHIPS'].search(label): out['delivery'] = v[1]; summed = True
        elif D['FEE'].search(label): extras.append(('fee', hide(own).strip(' :-–')[:80] or hide(label)[:80], v[1], ''))
        elif D['NOT_NOW'].search(label): continue   # an old price
        elif D['RATES'].search(l): rates.append((hide(l)[:120], hide(own)[:80], bool(PART_PAY.match(D['RATES'].sub(' ', own)))))
        else:
            k = NAMED_N.match(flat(own).strip(' :-–,')); own, k = (k['x'] or k['y'], int(k['a'] or k['b'] or k['c'])) if k else (own, 0)
            if not k and (k2 := re.match(r'\W*(\d{1,2}) (?=[^\W\d])', own)) and fits(own, want) and not re.match(re.escape(k2[1]) + ' ', want['thing']): own, k = own[k2.end():], int(k2[1])
            name = flat(QTY.sub(' ', own)).strip(' :-–,') if len(re.sub(r'\W|\d', '', own)) > 5 and not re.fullmatch(r'\W*(?:price|each|unit price|qty|quantity|item)\W*', re.sub(r'\d', '', own), re.I) else last or (items[-1][0] if items and len(m) == 1 and label is l else '')
            q = QTY.search(l)
            if name and items and items[-1][0] == name and len(items) == 1 + [i[0] for i in items].index(name): items[-1][3].append(v[1]); items[-1][1] = int(q[1] or q[2]) if q else items[-1][1]   # the price of one and of the row
            elif name: items.append([hide(name)[:160], int(q[1] or q[2]) if q else k or many or 1, v[1], [v[1]]]); last, many = '', 0
            else: strange.append(l)
    for l, own, part in rates:   # “or $23.72/mo” is this order in parts. A rate with a name of its own is something else that is charged again
        if not part: extras.append(('subscription', own or l, 0, l)); out['recurring'] = out['recurring'] or l
    taken = [w for w in ways if w[3]] or ways; days = {w[0] for w in taken if w[0]}; costs = {w[2] for w in taken if w[2] is not None}
    if len(days) == 1: out['promise'], out['by'] = next(w[1] for w in taken if w[0]), days.pop().isoformat()
    elif days: out['open'].append('which delivery is chosen')
    if not summed and out['delivery'] is None and len(costs) == 1 and all(w[2] is not None for w in taken): out['delivery'] = costs.pop()
    rows = []
    for name, n, each, seen in items:
        lo, hi = min(seen), max(seen)
        rows.append([name, n, lo if len(set(seen)) > 1 or n == 1 else lo // n if sub is not None and sub == sum(i[2] for i in items) and lo % n == 0 else lo])
    # what is told besides, “You save $136.99” or “Store credit −$25.00”, counts only if the sum needs it
    if maybe:
        gap = sum(a * b for _, a, b in rows) + sum(x[2] for x in extras) + (out['tax'] or 0) + (out['delivery'] or 0) - (out['total'] or 0); minus = [x for x in maybe if x[1]]
        used = [] if not gap else next((xs for xs in ([x for x in maybe if OFF.search(x[2]) or x[1]], *([x] for x in maybe), maybe) if sum(x[0] for x in xs) == gap), minus)
        out['off'] = sum(x[0] for x in used); out['member'] = next((x[2] for x in used if x[2]), '')
    if out['off'] and rows and sum(r[1] * r[2] for r in rows) > out['off']:   # a discount belongs to the thing it lowers
        big = max(rows, key=lambda r: r[1] * r[2])
        if big[1] * big[2] >= out['off'] and out['off'] % big[1] == 0: big[2] -= out['off'] // big[1]
        else: out['open'].append('how the discount is counted')
    out.update(lines=tuple(map(tuple, rows)), extras=tuple(extras), currency=cur)
    if not rows: out['open'].append('what is in the basket')
    elif unsure: out['open'].append('how many there are of it')
    elif told and len(told) == 1 and (k := next(iter(told))) and k not in (sum(r[1] for r in rows), len(rows)): out['open'].append('how many there are of it: it counts %d' % k)
    if out['total'] is None: out['open'].append('the total')
    if out['delivery'] is None: out['open'].append('what delivery costs')
    if out['tax'] is None: out['open'].append('the tax')
    if bare: out['open'].append('the total with tax')
    if not out['method']: out['open'].append('how it is paid')
    if not out['destination']: out['open'].append('where it goes')
    if not (set(out['open']) & {'the total', 'what is in the basket'}) and sum(a * b for _, a, b in rows) + sum(x[2] for x in extras) + (out['tax'] or 0) + (out['delivery'] or 0) != out['total']: out['open'].append('how its amounts make up the total of %s' % said((cur, out['total'])))
    if strange: out['open'].append('what “%s” is' % hide(strange[0])[:60])
    return out


thing_ = lambda l, want: bool(D['models'](l)) or fits(l, want)   # a line that names a thing says nothing about the basket


def place(p, below):
    """A short name of where it goes. The address itself stays on the page."""
    if p.re is PLACE and p[2] is not None: return 'Pickup' + (' at ' + flat(re.split(r'[,\d]', p[2])[0])[:50] if flat(re.split(r'[,\d]', p[2])[0]) else '')
    for t in (p[1] or '', below):
        if m := LABEL.match(t): return m[1].title() + ', your saved address'
    return 'Your address at the shop' if flat(p[1] or '') or re.search(r'\d', below) else ''


def right(b, want, now):
    """What in a basket is not what was asked for, in words. An empty list: the exact thing, how many, nothing added, in time and within the limit."""
    out, item = [], [l for l in b['lines'] if fits(l[0], want)]
    if not item: out.append('The exact thing is not in it')
    if other := [l[0] for l in b['lines'] if l not in item]: out.append('Something else is in it: “%s”' % other[0][:80])
    if item and (k := sum(l[1] for l in item)) != want.get('count', 1): out.append('There %s %d of it, and you wanted %d' % ('is' if k == 1 else 'are', k, want.get('count', 1)))
    for l in item:
        cs = D['colours'](l[0])
        if want['colour'] and cs and want['colour'] not in cs: out.append('It is %s, not %s' % (cs[0], want['colour']))
        elif want['colour'] and not cs and b.get('colour') and b['colour'] != want['colour']: out.append('It is %s, not %s' % (b['colour'], want['colour']))
        if want['condition'] == 'new' and (D['OLD'].search(l[0]) or b.get('used')): out.append('It is not new: “%s”' % (l[0] if D['OLD'].search(l[0]) else b['used'])[:80])
    if want['seller'] and b.get('stranger'): out.append('The seller is not authorized: “%s”' % b['stranger'][:80])
    out += ['The page speaks of something that comes again or is added, and names no price for it: “%s”' % n if not now_ and later.startswith('The page names no price') else 'The shop added something that you did not ask for: %s, %s' % (n, said((b['currency'], now_)) if now_ else later) for k, n, now_, later in b['extras'] if k != 'fee']
    if want['by'] and b['by'] and b['by'] > want['by']: out.append('It arrives by %s, and you wanted it %s' % (D['nice'](b['by']), want['day'] or 'by ' + D['nice'](want['by'])))
    if want['most'] and b['total'] is not None:
        if b['currency'] != want['most'][0]: out.append('It is in another currency')
        elif not E['keeps'](b['total'], want['rule'], want['most'][1]): out.append('The total is %s, and your limit is %s %s' % (said((b['currency'], b['total'])), want['rule'], said(tuple(want['most']))))
    return out


def fits(name, want):
    m = D['models'](name)
    if D['accessory'](name, want) is not False: return False
    return bool(set(m) & set(want['models'])) if want['models'] else D['alike'](want['thing'], name, [name])[0] is True
