"""One thing to buy, from the wish to an order that is ready for the person's yes (docs/CHAT_AGENT.md, “Buying”). Shared by all systems. It belongs to one turn of the chat (turn.py) and uses its web, its
questions, its facts and its Stop; deal.py judges the offers, and this file only says what is done in which order.

Reading goes on side by side, and the first offer that holds is shown while the others are still looked at. What was found is kept with the answer, so the next message goes on from there: another way to get it,
another colour beside the first, another limit, or “leave it”. Nothing in here can pay. A search never holds an address, a name or the limit."""
import collections, datetime, json, pathlib, re, runpy, threading, time

_of = lambda name: runpy.run_path(str(pathlib.Path(__file__).resolve().with_name(name)))
D = _of('deal.py'); E = D['E']; said, nice = E['said'], D['nice']
FRESH = 600     # seconds after which an offer is read again before anything rests on it
MOST = 14       # pages of shops for one wish
cap = lambda t: t[:1].upper() + t[1:]
ONEMORE = 'Yes, one more'
OWN = _of('orders.py'); HAD, money = OWN['HAD'], OWN['money']
UNSAID = ', but the page does not say that it is new'
LEFT = dict(model='another thing or a part', condition='not new', seller='seller not authorized', stock='not in stock', colour='another colour', day='too late', cost='over your limit')   # why an offer was left out, in the order in which it counts

# ---- “order it”, after offers were shown. It begins the ordinary order, with its own review and yes, and is itself no yes to pay
_DO = r"(?:order|buy|purchase|bestell\w*|kauf\w*)"
_WHICH = r"first|1st|second|2nd|third|3rd|fourth|4th|last|top|best|cheapest"
_ONE = r"(?:(?:(?:it|that|this|them|one|(?:the |that |this )?(?:(?P<n>%s) )?(?:one|offer|deal|option|pair)) )?(?:from|at) (?P<shop>[^,;?!]{2,50}?)|it|that|this|them|one|es|das|(?:the |that |this )?(?:(?P<n1>%s) )?(?:one|offer|deal|option|pair)|the (?P<n2>%s)|the (?P<shop2>[^,;?!]{2,50}?) (?:one|offer|deal))" % (_WHICH, _WHICH, _WHICH)
TAKE = re.compile(r"\W*(?:(?:yes|yeah|yep|ok|okay|sure|good|great|nice|cool|perfect|fine|alright|all right|then|so|and|now|please|go ahead|do it|let['’]?s do it|ja)\b[\s,.!–-]*)*(?:(?:can|could|will) you (?:please )?|would you please |(?:let['’]?s|i['’]?d like to|i would like to|i want to|i want you to|you can|please|just) )*(?:%s(?: me)?|(?:get|take|prepare|place|make)(?: me)?(?: (?:an? |the |my )?order (?:for|of))?|i['’]?ll (?:take|have|buy|order)|i will (?:take|have|buy|order)|go (?:for|with)|let['’]?s (?:take|go with|go for)) %s(?: for me)?(?P<again>[\s,]+(?:again|once more|one more time|noch ?mal|noch einmal))?(?:[\s,]+(?:please|now|then|thanks?|thank you))*\W*" % (_DO, _ONE), re.I)
MORE = re.compile(r"\W*(?:(?:yes|ok|okay|please|then|and|now)\b[\s,.!–-]*)*(?:(?:can|could) you )?(?:order|buy)(?: me)? (?:another|one more)(?: one| pair)?(?:[\s,]+(?:please|now|then|thanks?|thank you))*\W*", re.I)   # one more of the same
LIKED = re.compile(r"\W*(?:i (?:like|prefer|choose|want) (?:it|that(?: one)?|this(?: one)?|the (?P<n>%s)(?: one)?)|(?:it|that(?: one)?|this(?: one)?|the (?P<n2>%s)(?: one)?) (?:looks|sounds|is|seems) (?:good|great|fine|perfect|nice|right|best))\W*" % (_WHICH, _WHICH), re.I)   # before “order it” in the same message; alone it orders nothing
BEGINS = re.compile(r"\W*(?:(?:yes|ok|okay|please|then|so|and|can you|could you)\b[\s,.!–-]*)*%s(?: me)? (?:it|that|one|them|the)\b" % _DO, re.I)
_NTH = dict(first=0, top=0, best=0, second=1, third=2, fourth=3, last=-1, **{'1st': 0, '2nd': 1, '3rd': 2, '4th': 3})


def taking(text, want):
    """The wish with the order that a message like “order it” or “yes, get me the second one” asks for, else None. Interest alone (“nice”, “I like the first”) asks for none."""
    t = E['flat'](text); parts = re.split(r'(?<=[,.!;])\s+', t) if len(t) < 160 else []; m = TAKE.fullmatch(t) if parts else None; liked = None
    if not m and len(parts) == 2 and (liked := LIKED.fullmatch(parts[0])): m = TAKE.fullmatch(re.sub(r'^(?:so|and|then) ', '', parts[1], flags=re.I))
    if parts and MORE.fullmatch(t): return dict(want, prepare=True, pick=dict(nth='', shop='', again=True))
    if m and t.rstrip().endswith('?') and not re.search(r'\byou\b', t, re.I): return None   # “get it?” asks something
    if not m or D['models'](text) or D['colours'](text) or D['LEAVE'].fullmatch(t): return None
    return dict(want, prepare=True, pick=dict(nth=(m['n'] or m['n1'] or m['n2'] or liked and (liked['n'] or liked['n2']) or '').lower(), shop=(m['shop'] or m['shop2'] or '').strip(), again=bool(m['again'])))


# “Why not the others?”, after a short answer: the whole list, or the one shop that is named
OTHERS = re.compile(r"\W*(?:(?:and|but|so|ok|okay|und|aber|ja|also)\b\W*)*(?:why (?:not|did|were|are|have)|what (?:about|is|was|were|did|have)|how about|which|show|list|tell me|give me|see|warum|wieso|weshalb|was (?:ist|war|sind|hast)|welche|zeig\w*|nenn\w*|liste)\b[^.\d]{0,60}\b(?:the others?|the rest|other (?:ones|offers|shops|results)|others|left out|leave out|excluded?|ruled? out|(?:den|die|der|allen?) (?:anderen?|rest|übrigen)|andere[nr]? (?:angebote|shops|händler)|ausgelassen\w*|weggelassen\w*|aussortiert\w*|ausgeschlossen\w*)\b[^.\d]{0,20}", re.I)
OTHER = re.compile(r"\W*(?:(?:[Aa]nd|[Bb]ut|[Uu]nd|[Aa]ber)\b\W*)*(?:[Ww]hy not|[Ww]hat(?: is|['’]s) wrong with|[Ww]arum nicht|[Ww]ieso nicht|[Ww]as spricht gegen) (?:(?:the one |das |die |den )?(?:from|at|von|bei) )?(?P<shop>[A-ZÄÖÜ][^?.!,;\d]{1,40}?)\s*\?*\W*")


def asking(text, want, now):
    """Whether a message asks why offers were left out: None, '' for all of them, or the name of a shop."""
    t = E['flat'](text)
    if len(t) > 140 or D['colours'](t) or D['deadline']('by ' + t.rsplit(' ', 1)[-1], now)[0]: return None
    if OTHERS.fullmatch(t): return ''
    return m['shop'] if (m := OTHER.fullmatch(t)) else None


def _follows(text, want, now, was=D['follows']):
    if new := taking(text, want): return 'order', new
    if (shop := asking(text, want, now)) is not None: return 'others', dict(want, shop=shop)
    kind, new = was(text, want, now); return kind, dict(new, prepare=True) if kind in ('recolour', 'ways', 'limit', 'day') and BEGINS.match(E['flat'](text)) else new   # “order it in silver”


D['follows'] = _follows   # turn.py asks the same function whether a message goes on with a purchase


class Buy:
    """t: the Turn. shared: what reaches the tab that the person shares (tabshare.py), or None. order: what prepares and reviews an order there (order.py), or None."""
    def __init__(self, t, shared=None, order=None):
        self.t, self.shared, self.order, self.lock = t, shared, order, threading.Lock()
        self.deal = t.st.setdefault('deal', {}); self.offers = self.deal.setdefault('offers', []); self.limits = []   # limits: what this comparison could not cover, in words
        self.first = self.seeks = None   # seeks: the wish that is looked for now; another colour is only looked at beside the wish

    now = property(lambda s: s.t.clock())
    want = property(lambda s: s.deal['want'])
    def rows(self, want=None): return D['ranked'](self.live(want or self.want), want or self.want, self.now)
    def live(self, want): return [o for o in self.offers if not o.get('gone') and o.get('for', want['colour']) in (want['colour'], '')]

    # ---- the language of the answer: that of the wish, until a message is clearly in the other one
    def says(self, x): return D['german'](x) if self.t.st.get('de') else x
    def closed(self, clauses):
        st = self.t.st; st['open'] = [self.says(x) for x in st['open']]; st['remarks'] = [self.says(x) for x in st['remarks']]
        return self.t.closed([dict(c, text=self.says(c['text'])) for c in clauses])
    def asks(self, title, choices=()):
        """A question in the language of the person. Returns the choice as this file knows it, or the person's own words."""
        a = self.t.ask('question', title=self.says(title), choices=[self.says(c) for c in choices]); return next((c for c in choices if a == self.says(c)), a)

    # ---- pages
    def page(self, r, page):
        """One page that was read (turn.py calls this instead of its own reader): an offer, with a fact for each thing in it."""
        with self.lock: self.taken(page, r, want=self.seeks)

    def taken(self, page, r='', member=False, want=None):
        t, want = self.t, want or self.want; text, odd = t.cleaned(page['text'])
        if odd: t.remark('%s on %s spoke to an AI assistant. That was left out.' % ('One line' if odd == 1 else '%d lines' % odd, page['title'] or page['host']))
        o = D['read'](text, page['title'], want, self.now, page['host'], page['url'], page)
        if not any(o.get(k) for k in ('price', 'total', 'member', 'unclear')) or not o['title']: t.st['done'].append('%s shows no offer' % page['host']); return None
        o.update(url=page['url'], at=page['at'], private=member, packs=D['packs'](text), **{'for': want['colour']}); source = dict(ref=r, title=page['title'][:120], url=page['url'], rendered=page.get('rendered', False))
        o['facts'] = {k: t.facts.add('offer', o['name'], w, v, q, source, page['at'], t.st['rev'], member) for w, v, q, k in D['facts_of'](o)}
        old = next((x for x in self.offers if x['url'] == o['url'] and x.get('for') == o['for'] and bool(x.get('private')) == member), None)   # what everybody sees and what this account sees are two offers
        if old: self.offers[self.offers.index(old)] = o
        else: self.offers.append(o)
        t.st['done'].append('read an offer of %s' % o['name']); self.marked() if member and self.deal.get('cart') else None; return o

    def early(self, page):
        """While other pages are still read: the first offer that holds is shown at once. Only shown; it is taken in with the others."""
        if self.first or isinstance(page, Exception): return
        o = D['read'](self.t.cleaned(page['text'])[0], page['title'], self.seeks or self.want, self.now, page['host'], page['url'], page)
        r = next((r for r in D['ranked']([o], self.seeks or self.want, self.now) if r['state'] == 'fits' and r['cost']['total'] and not r['unsaid']), None) if o.get('price') or o.get('total') else None
        if r and not self.first:
            self.first = dict(name=o['name'], total=said(r['cost']['total'])); q = (o.get('total') or o.get('price') or o.get('member'))['q']
            o.update(url=page['url'], at=page['at']); self.t.early = [self.line(o, r, q)]
            self.t.show('observing', 'One offer fits. Checking the others')

    def line(self, o, r, q=''): return dict(id=o['url'], name=o['name'], what='total', value=self.says(said(r['cost']['total'])), quote=q or (o.get('total') or o.get('price') or o.get('member'))['q'], at=o['at'], private=bool(o.get('private')), title=o['title'], url='' if o.get('private') else o['url'])

    def look(self, want, words=None):
        """Searches and reads what was found, side by side."""
        t = self.t
        if not t.pages or t.local: self.limits.append('Nothing could be looked up'); return
        t.reader, t.onpage, self.seeks = self.page, self.early, want; near = self.deal.get('near', ''); later = [] if t.leave.secret() else None   # later: the pages would be asked about, so all searches come first and one question holds them all
        try:
            for a in t.given: t.open([t.ref('R', a, t.pages.host(a), '')]) if t.pages.clean(a) else None
            for w in words or D['searches'](want, near):
                if t.local or len(self.offers) >= MOST: break
                t.search(w, D['ours'](want, t.st['said'], near), later)
                if len([r for r in self.rows(want) if r['state'] == 'fits' and not r['unsaid']]) > 2: break
            if later and not t.local: t.opens(later[:MOST])
        finally: t.reader = t.onpage = self.seeks = None
        t.early = [self.line(r['offer'], r) for r in self.rows(want) if r['state'] == 'fits' and r['cost']['total'] and not r['unsaid']][:4]
        if not t.pages.general: self.limits.append('No search service for shops is set, so only %s could be asked' % t.pages.where)
        for h, why in list(t.fails.items())[:4]: self.limits.append('%s could not be read: %s' % (h, why))

    def renew(self):
        """Offers that are older than ten minutes are read again before they are used. Returns what moved, in words."""
        t, out = self.t, []; old = {o['url']: o for o in self.offers if time.time() - o['at'] > FRESH and not o.get('gone') and not o.get('private')}
        if not old or t.local: return out
        got, why = t.tried('look at %s again' % ', '.join(sorted({t.pages.host(u) for u in old})), lambda: t.again(old), ('\n'.join(old), 'These pages are read once more.'))
        for u, o in old.items():
            page = (got or {}).get(u)
            if page is None or isinstance(page, Exception): t.st['open'].append('%s could not be checked again; it was read at %s' % (o['name'], E['stamp'](o['at']))); continue
            was = D['cost'](o, self.want)['total']; n = self.taken(page, want=dict(self.want, colour=o.get('for', self.want['colour'])))
            if not n: o['gone'] = True; out.append(dict(text='%s no longer shows this offer.' % o['name'], facts=[])); continue
            now_ = D['cost'](n, self.want)['total']
            if was and now_ and was[0] == now_[0] and was[1] != now_[1]: out.append(dict(text='%s went %s by %s, to %s.' % (n['name'], 'up' if now_[1] > was[1] else 'down', said((was[0], abs(now_[1] - was[1]))), said(now_)), facts=self.uses(n, 'price', 'total')))
        return out

    # ---- words
    def uses(self, o, *ks): return [o['facts'][k] for k in ks if k in o.get('facts', {})]
    def price(self, r): return self.bare(r) + ' without delivery' * bool(r['cost']['total'] and 'what delivery costs' in r['cost']['open'])   # a sum without the delivery is never told as the whole price
    def bare(self, r): return '%s**%s**' % ('at most ' * r['cost']['most'], said(r['cost']['total'])) if r['cost']['total'] else 'a price that is not %s' % ('clear' if r['offer'].get('unclear') else 'shown')

    def told(self, r, lead='The best one that fits'):
        """One offer as sentences, each with the lines it stands on."""
        o, want = r['offer'], self.want; when = o.get('arrives' if r['way'] == 'delivery' else 'pickup') or {}
        colour = ' in ' + o['colour']['v'][0] if o.get('colour') and not lead.startswith('In ') else ''
        out = [dict(text='%s: **%s**%s for %s%s.' % (lead, o['name'], colour, self.price(r), ' with your member price' * r['member'] + UNSAID * r['unsaid']), facts=self.uses(o, 'member' if r['member'] else 'price', 'total', 'tax', 'shipping', 'fee'))]
        if len(r['cost']['parts']) > 1: out.append(dict(text='That is %s.' % ' plus '.join('%s for %s' % (said(a), w) for a, w in r['cost']['parts']), facts=self.uses(o, 'member' if r['member'] else 'price', 'tax', 'shipping', 'fee')))
        if why := self.fitting(r): out.append(dict(text='It fits: %s.' % ', '.join(why), facts=self.uses(o, *('condition',) * (why[0] == 'new'), *('right',) * ('authorized seller' in why))))
        if want['condition'] == '' and (o.get('condition') or {}).get('v') == 'not new': out.append(dict(text='Careful: it is not new: “%s”.' % o['condition']['q'][:60], facts=self.uses(o, 'condition')))
        if r['cost']['open']: out.append(dict(text='Not known yet: %s.' % ', '.join(r['cost']['open']), facts=[]))
        bits = [('It arrives by **%s**' if r['way'] == 'delivery' else 'You can pick it up on **%s**') % nice(when['v']) + (', counted from the days the shop names' if when.get('worked') else '')] if when.get('v') else []
        if bits: out.append(dict(text=bits[0] + '.', facts=self.uses(o, 'arrives' if r['way'] == 'delivery' else 'pickup')))
        out.append(dict(text='Returns: “%s”.' % o['returns']['v'].rstrip('.')[:80] if o.get('returns') else 'The page does not say how returns work.', facts=self.uses(o, 'returns')))
        return out + [dict(text=x, facts=[]) for x in self.extras(o, True)]

    def fitting(self, r):
        """In a few words why an offer fits: what was asked for and is said there."""
        o, want = r['offer'], self.want
        if r['state'] != 'fits': return []
        return [x for x in ('new' if want['condition'] == 'new' and not r.get('unsaid') else '', 'authorized seller' if want['seller'] else '', '%s %s' % ('under' if want['rule'] == 'under' else 'at most', said(tuple(want['most']))) if want['most'] and r['cost']['total'] else '') if x]

    def extras(self, o, put):
        """What the page has besides, in words: what is in the basket there already (put), or what is only offered."""
        out = []
        for x in o['extras']:
            if bool(x['put']) != put: continue
            what = dict(again='a charge that comes again', plan='a protection plan', join='a paid membership')[x['kind']]
            out.append('Careful: the page has %s, “%s”. %s' % (what, x['q'][:120], 'It is already in the basket there.' if x['put'] else 'I leave it out.'))
        return out

    def answer(self, changes=()):
        t, want, rows = self.t, self.want, self.rows(); fits, open_, no = ([r for r in rows if r['state'] == s] for s in ('fits', 'open', 'no')); out = [dict(c, changed=True) for c in changes]
        self.deal['told'], self.deal['aside'] = list(dict.fromkeys(r['offer']['url'] for r in fits + open_[:4])), ''   # in the order in which they are told, for “the second one”
        best = fits[0] if fits else None; self.deal['best'] = dict(url=best['offer']['url'], member=best['member']) if best else None
        if best: out += self.told(best)
        elif rows: out.append(dict(text='Nothing I found fits all of it%s.' % (' for certain' if open_ else ''), facts=[]))
        if want['member']:
            words = D['against'](rows); out.append(dict(text=words or 'I could not see a member price.', facts=[k for r in rows if r['member'] for k in self.uses(r['offer'], 'member')][:2]))
        sure = [r for r in fits[1:] if not r['unsaid']]; vague = [r for r in fits[1:] if r['unsaid']]
        once = lambda rs, but: list({r['offer']['url']: r for r in reversed(rs) if r['offer']['url'] not in but}.values())[::-1]
        seen = {best['offer']['url']} if best else set(); also = once(sure or ([] if best and not best['unsaid'] else vague), seen); seen |= {r['offer']['url'] for r in also}; less = next((r for r in vague if r['offer']['url'] not in seen and best['cost']['total'] and r['cost']['total'] and r['cost']['total'][0] == best['cost']['total'][0] and r['cost']['total'][1] < best['cost']['total'][1]), None); seen |= {less['offer']['url']} if less else set(); maybe = once(open_, seen); dull = once(vague, seen | {r['offer']['url'] for r in maybe}); seen |= {r['offer']['url'] for r in maybe + dull}
        if also: out.append(dict(text='Also fits: %s.' % '; '.join(['%s for %s' % (r['offer']['name'], self.price(r) + UNSAID * r['unsaid']) for r in also[:2]] + ['and %d more' % len(also[2:])] * bool(also[2:])), facts=[k for r in also[:2] for k in self.uses(r['offer'], 'price', 'total')]))
        if less: out.append(dict(text='Cheaper, but the page does not say that it is new: %s for %s.' % (less['offer']['name'], self.price(less)), facts=self.uses(less['offer'], 'price', 'total')))
        few = 1 if best else 2
        for r in maybe[:few]: out.append(self.unsure(r, 1 if best else 2))
        if more := len(maybe[few:]) + len(dull): out.append(dict(text='%d more %s not certain.' % (more, 'is' if more == 1 else 'are'), facts=[]))
        if not best:
            change = D['change'](rows, want)
            if change: out.append(dict(text='You would have to change one thing. ' + cap('. Or '.join(w for _, w in change[:2])) + '.', facts=[]))
            elif rows and not open_: out.append(dict(text='Changing one requirement alone would not be enough for any of them.', facts=[]))
        if rest := self.rest(rows, seen):
            why = collections.Counter(next(LEFT[k] for k in LEFT if k in r['no']) for r in rest); top = why.most_common(3); more = len(rest) - sum(n for _, n in top)
            out.append(dict(text='%d left out: %s. For the list, ask “Why not the others?”.' % (len(rest), ', '.join('%s (%d)' % x for x in top + [('other reasons', more)] * bool(more))), facts=[]))
        for c in self.others('')[:16]: t.remark(c['text'])   # behind the sources, too
        if not rows: out.append(dict(text='I found no offer that I could read.' + (' ' + why if (why := t.lead()) else ''), facts=[]))
        sites = {o['name'] for o in self.live(want)}
        if sites: out.append(dict(text='I compared %d shop%s, not every shop on the web.' % (len(sites), 's' * (len(sites) > 1)), facts=[]))
        t.st['open'] += [x for x in self.limits if x not in t.st['open'] and not any(x.startswith(h + ' could not be read') for h in t.fails)]   # those are said by the turn itself
        return out

    def unsure(self, r, many=3): return dict(text='Not certain: %s%s. %s.' % (r['offer']['name'], ', ' + self.price(r) if r['cost']['total'] else '', cap('; '.join((r['open'] or ['the page does not say that it is new'])[:many]))), facts=self.uses(r['offer'], 'price', 'total'))
    def rest(self, rows, seen): return list({r['offer']['url']: r for r in sorted((r for r in rows if r['state'] == 'no'), key=lambda r: (r['cost']['total'] or ('', 1 << 60))[1], reverse=True) if r['offer']['url'] not in seen}.values())[::-1]   # each once, the cheapest first: that is what one would ask about

    def others(self, shop=''):
        """Every offer that was left out or is not certain, each with all of its reasons, and what else was on the pages. shop: only this one."""
        rows = self.rows(); best = (self.deal.get('best') or {}).get('url'); good = {r['offer']['url'] for r in rows if r['state'] == 'fits' and (not r['unsaid'] or r['offer']['url'] == best)}; plain = lambda x: re.sub(r'\W', '', x).casefold(); mine = lambda o: not shop or plain(shop) in plain(o['name'] + ' ' + self.t.pages.host(o['url']) if self.t.pages else o['name'])
        maybe = {r['offer']['url']: r for r in reversed(rows) if r['state'] in ('open', 'fits') and r['offer']['url'] not in good}; out = [self.unsure(r) for r in list(maybe.values())[::-1] if mine(r['offer'])]
        out += [dict(text='Left out: %s. %s.' % (r['offer']['name'], cap('; '.join(r['no'].values()))), facts=self.uses(r['offer'], 'price', 'total')[:1]) for r in self.rest(rows, good | set(maybe)) if mine(r['offer'])]
        if shop and not out: return [dict(text='%s fits, see above.' % r['offer']['name'], facts=self.uses(r['offer'], 'price', 'total')[:1]) for r in rows if r['state'] == 'fits' and mine(r['offer'])][:1] or [dict(text='I did not look at an offer of %s.' % shop, facts=[])]
        for o in self.live(self.want):
            if o.get('expired') and mine(o): out.append(dict(text='A discount at %s is over: “%s”. I did not count it.' % (o['name'], o['expired']['q'][:100]), facts=[]))
            if o['url'] in good and not shop: out += [dict(text=x, facts=[]) for x in self.extras(o, False)]
        return out

    # ---- the next message
    def take(self, new):
        """“Order it”: the offer that was shown is read again if it is old, and goes the ordinary way to the review. Which one is meant is not guessed."""
        t, d = self.t, self.deal; pick = new.pop('pick'); told = lambda x: [dict(text=x, facts=[])]; nth, shop = pick['nth'], re.sub(r'\W+', '', pick['shop']).casefold(); name = lambda o: re.sub(r'\W+', '', o['name'] + ' ' + t.pages.host(o['url'])).casefold()
        had = self.order.standing() if self.order else None
        if had and not pick.get('again'): return told('%s %s If you want another one, say “order it again”.' % ('There is an order from this conversation already.' if had['state'] in HAD else 'An order from this conversation is not settled.', self.order.became()[0]))
        if had and not self.another(had, new): return self.kept_()
        if d.get('aside') and not nth and not shop:
            a = self.asks('Which one do you mean?', ['The %s one' % (d['want']['colour'] or 'first'), 'The %s one' % d['aside']])
            if not a: return told('I ordered nothing, because I do not know which one you mean.')
            if a == 'The %s one' % d['aside']: new['colour'] = d['aside']; d['aside'] = ''; d['want'] = new; d.pop('pick', None); return self.closing(self.renew())
        moved = self.renew(); d['want'] = new; rows = self.rows(); shown = d.get('told') or []
        if shop: urls = list(dict.fromkeys(r['offer']['url'] for r in rows if shop in name(r['offer'])))
        elif nth == 'cheapest':
            low = sorted((r for r in rows if r['state'] == 'fits' and r['cost']['total']), key=lambda r: r['cost']['total'][1]); urls = [r['offer']['url'] for r in low][:1]
            if low and low[0]['unsaid'] and (firm := next((r for r in low if not r['unsaid']), None)):   # the cheapest of all does not say that it is new: that is not guessed
                two = ['%s for %s%s' % (r['offer']['name'], self.bare(r).replace('*', ''), UNSAID * r['unsaid']) for r in (firm, low[0])]; a = self.asks('Which one do you mean?', two); urls = [firm['offer']['url']] if a == two[0] else urls if a == two[1] else []
        else: n = _NTH.get(nth, 0); urls = shown[n:][:1] if n != -1 else shown[-1:]
        if len(urls) != 1: return told('I do not know which offer you mean, so I ordered nothing. ' + ('I showed you: %s.' % ', '.join(dict.fromkeys(r['offer']['name'] for u in shown for r in rows if r['offer']['url'] == u)) if shown else 'I have shown you none that fits.'))
        r = next((r for r in rows if r['offer']['url'] == urls[0] and r['state'] == 'fits'), None) or next((r for r in rows if r['offer']['url'] == urls[0]), None)
        if not r: return moved + told('That offer is not there any more, so I ordered nothing.')
        if r['state'] != 'fits': return moved + told('I did not prepare an order of %s. %s.' % (r['offer']['name'], cap('; '.join([*r['no'].values(), *r['open']]))))
        d['pick'] = urls[0]; return self.closing(moved)

    def another(self, had, new):
        """There is an order for this wish already, or nobody knows whether there is one. True: the person wants one more all the same."""
        d, was, one = self.deal, self.deal['want']['colour'], new['colour']; shop = '%s, %s' % ((had.get('shop') or had.get('host') or 'the shop').replace(',', ''), money(had['total'])); what = 'the %s one' % was if was else 'this'; more = ' in %s' % one if one and one != was else ''
        a = self.asks('You have ordered %s already: order %s at %s. Shall I prepare one more%s?' % (what, had.get('number') or had.get('reference') or 'without a number', shop, ',' * bool(more) + more) if had['state'] in HAD else 'I do not know whether your order of %s at %s went through. Shall I prepare one more all the same%s?' % (what, shop.replace(', ', ' over '), ',' * bool(more) + more), [ONEMORE, 'Stop here'])
        if a != ONEMORE: return False
        d['more'] = len(d.get('orders', ())); [d.pop(k, None) for k in ('paid', 'pick', 'shown', *(['cart'] if had['state'] in HAD else []))]
        if had['state'] in HAD: d['did'] = [x for x in d.get('did', ()) if ' went into your cart at ' not in x]
        return True

    def kept_(self): return [dict(text='I prepared no second order. ' + self.order.became()[0], facts=[])]

    def closing(self, moved=()):
        """The way to the review, for a message that asks only for the order."""
        out = [dict(c, changed=True) for c in moved]; self.t.plan = [self.says('Prepare the order, without paying')]; self.t.show('planning', 'Preparing the order')
        self.marked(); return out + (self.order.prepare(self) if self.order else [dict(text='To order it, open the page of the shop.', facts=[])])

    def marked(self):
        """What the review has to say about the offer that is ordered: that its page does not call it new. It stands with the notes that ordering.py shows there."""
        d, line = self.deal, 'The page of the shop does not say that it is new.'; r = self.order.best(self) if self.order else None; d['notes'] = [x for x in d.get('notes') or () if x not in (line, D['german'](line))] + [self.says(line)] * bool(r and r['unsaid'])

    def left(self):
        """“Leave it”: everything ends, and what was changed is said."""
        t, d = self.t, self.deal; did = list(d.get('did', ())); d['over'] = d['left'] = True   # left: “order it” can still come
        if self.order: did += self.order.leave(d)
        if self.shared: self.shared.end('you said to leave it')
        had = self.order.standing() if self.order else None; words_, loose = self.order.became() if self.order else (d.get('paid') or '', '')   # from the record, not from what was said before
        paid = words_ or (d.get('paid') if not d.get('orders') else ''); did = [x for x in did if not ((had['state'] in HAD if had else d.get('paid') and not d.get('orders')) and ' went into your cart at ' in x)]   # what was paid is no longer in the cart
        words = ['Stopped.'] + ([paid] if paid else ['Nothing more was ordered or paid.' if loose else 'Nothing was ordered or paid.']) + [loose]
        words.append('This was changed: %s.' % '; '.join(did) if did else '' if paid else 'I changed nothing at any shop.')
        return [dict(text=' '.join(filter(None, words)), facts=[])]

    def beside(self, new):
        """Another colour, only to compare. The wish, the best offer and the cart stay as they are."""
        t = self.t; self.look(new, D['searches'](new)[:1]); rows = [r for r in self.rows(new) if r['offer'].get('for') == new['colour']]
        good = [r for r in rows if r['state'] == 'fits'] or [r for r in rows if r['state'] == 'open']; mine = [r for r in self.rows() if r['state'] == 'fits']
        if good:
            r = good[0]; out = self.told(r, 'In %s the best is' % new['colour'] if r['state'] == 'fits' else 'In %s, not certain' % new['colour'])
            if r['open']: out.append(dict(text=cap('; '.join(r['open'][:3])) + '.', facts=[]))
            if mine and mine[0]['cost']['total'] and r['cost']['total'] and mine[0]['cost']['total'][0] == r['cost']['total'][0]:
                d = r['cost']['total'][1] - mine[0]['cost']['total'][1]; cur = r['cost']['total'][0]
                out.append(dict(text='That is %s the %s one at %s.' % ('the same price as' if not d else said((cur, abs(d))) + (' more than' if d > 0 else ' less than'), self.want['colour'] or 'first', mine[0]['offer']['name']), facts=self.uses(mine[0]['offer'], 'price', 'total', 'member')[:1]))
        else:
            out = [dict(text='I found none in %s that fits.' % new['colour'], facts=[])] + [dict(text='Left out: %s. %s.' % (r['offer']['name'], cap('; '.join(r['no'].values()))), facts=[]) for r in rows[:3]]
        self.deal['aside'] = new['colour'] if good else ''
        cart, one = self.deal.get('cart'), self.want['colour'] or 'first'; cart = None if cart and (cart.get('maybe') or self.order and self.order.standing()) else cart; same = cart and cart.get('colour', self.want['colour']) == self.want['colour']   # only what is known to be in there
        out.append(dict(text='Your %s one stays as it was%s. Say “take the %s one” to change it.' % (one, ', in your cart at %s' % cart['shop'] if same else '. The %s one is in your cart at %s' % (cart.get('colour') or 'first', cart['shop']) if cart else '', new['colour']), facts=[]))
        return out

    def near(self):
        """Pickup needs a town, and only the town goes out: no street, no name, no code. Whether there is one now. If it cannot be told apart in the answer, it is asked for once more by itself, and until then nothing is searched."""
        if self.deal.get('near'): return True
        t = self.t; t.show('awaiting', 'Waiting for you'); a = self.asks('Near which town shall I look for pickup?') or ''; town, sure = D['town'](a)
        if not sure and a and not D['NO_TOWN'].fullmatch(a):
            a = self.asks('Only the town, please, because it goes into a public search.' + (' Is it %s?' % town if town else ''), [town] if town else []) or ''; again, sure = D['town'](a)
            sure = sure or bool(town) and again == town   # the person has seen exactly this word and says it again
            town = again
        if not sure: self.limits.append('I did not look for pickup, because I do not know near which town'); return False
        self.deal['near'] = town; t.leave.says(town); return True

    def clear(self):
        """The thing is only words that may stand in a public search. Whether one of them is somebody's name is asked, not guessed. False: no words are left to search with."""
        w = self.want; odd = w.get('doubt')
        if odd:
            only = D['shown'](w); yes = 'Yes, these words'; self.t.show('awaiting', 'Waiting for you')
            a = self.asks('May I search the web for “%s”? No name or address of a person should be in it.' % w['thing'], [yes] + (['Only “%s”' % only] if D['searches'](w) else []))
            w.update(thing=w['thing'] if a == yes else only, doubt=[])
        return bool(D['searches'](w))

    # ---- all of it
    def go(self, text):
        """Returns the state of the turn."""
        t, d = self.t, self.deal; t.st['de'] = bool(t.st.get('de') or d.get('de') and E['tongue'](text) != 'en')
        if d.get('want'): d['de'] = t.st['de']
        if self.order and not D['LEAVE'].fullmatch(E['flat'](text)) and not D['wanted'](text, self.now) and (own := self.order.own(text)): self.closed([dict(text=own, facts=[])]); t.st.update(state='done', phase='completed') if not t.st['open'] else None; return t.st   # the record answers it, no offer and no model
        if d.get('want') and (not d.get('over') or d.get('left') and not D['wanted'](text, self.now)):   # after “leave it” a whole wish begins anew
            kind, new = D['follows'](text, d['want'], self.now)
            if kind == 'others': return self.closed(self.others(new['shop']) or [dict(text='I left nothing out.', facts=[])])
            if kind and kind != 'leave': d.pop('over', None); d.pop('left', None)
            if kind == 'leave': return self.closed(self.left())
            if kind == 'order': return self.closed(self.take(new))
            if kind:
                if kind != 'colour' and new.get('prepare') and self.order and (had := self.order.standing()) and not self.another(had, new): return self.closed(self.kept_())   # before anything is searched or put in a cart
                changes = self.renew()
                if kind != 'colour': d.pop('pick', None)
                if kind == 'colour': return self.closed([*(dict(c, changed=True) for c in changes), *self.beside(new)])
                if kind != 'recolour' and self.order and d.get('cart'): self.order.void(d)   # what was reviewed was for the old wish
                d['want'] = new
                if kind == 'recolour': self.look(new)
                elif kind == 'ways' and not any(r['state'] == 'fits' and r['way'] == 'pickup' for r in self.rows()): self.near() and self.look(new, D['searches'](new, d['near'])[-1:])
                elif kind in ('limit', 'day') and not any(r['state'] == 'fits' for r in self.rows()): self.look(new)
                return self.ready(changes)
        if (new := D['wanted'](text, self.now)):
            was, shops = [*d.get('earlier', ()), *d.get('orders', ())], d.get('shops', {}); d.clear(); t.leave.agreed.clear(); d.update(want=new, offers=[], de=t.st['de'], **(dict(earlier=was, shops=shops) if was else {})); self.offers = d['offers']
            for r in t.st['refs'].values(): r['read'] = False   # what was read for an earlier wish is read again: its offers are not kept, and prices move
        elif not d.get('want'): return self.closed([dict(text='Tell me what you want to buy, and for how much at most.', facts=[])])
        if not self.clear(): d['over'] = True; return self.closed([dict(text='Tell me the thing by itself, without a name or an address, and I look for it. Nothing was searched.', facts=[])])
        self.plan()
        if self.shared and (self.want['tab'] or self.want['member'] or self.want['orders'] or self.want['address']):
            stop = self.shared.before(self)   # the orders that are there already, the member price, where it would go
            if stop: return self.closed(stop)
        elif self.want['orders'] or self.want['member']: self.limits.append('Without a tab in which you are signed in, I cannot see your earlier orders or member prices')
        self.look(self.want)
        return self.ready()

    def dearer(self):
        """The cart of the shop asked for another total than the offer showed. The offer gets the amounts of the cart, with its lines; the old price is not told any more. True if it was so."""
        b, best = getattr(self.order, 'asked', None), self.deal.get('best'); r = best and next((r for r in self.rows() if r['offer']['url'] == best['url'] and r['member'] == best['member']), None)
        if not b or not r or not r['cost']['total'] or r['cost']['total'] == (b['currency'], b['total']) or r['cost']['total'][0] != b['currency'] or len(b['lines']) != 1 or b['extras']: return False
        o, cur = next((o for o in self.offers if o['url'] == best['url'] and not o.get('gone') and o.get('for') == r['offer'].get('for') and bool(o.get('private')) == bool(r['offer'].get('private'))), r['offer']), b['currency']; line = lambda n: next((l for l in self.t.cleaned(b['text'])[0].split('\n') if said((cur, n)).strip() in l), '')[:200]; n, each = b['lines'][0][1:]
        o.update({k: r['offer'][k] for k in ('shipping', 'arrives') if r['offer'].get(k)}); o.pop('sent', None)   # the one way to be sent that counted
        for k, v in (('member' if r['member'] else 'price', each), ('tax', b['tax']), ('shipping', b['delivery'])):
            if v is not None: o[k] = dict(v=(cur, v), q=line(v) or said((cur, v)))
        for k in ('total', 'fee', 'fees', 'torn', 'memberoff', *(('taxin', 'taxout', 'net') if b['tax'] is not None else ())): o.pop(k, None)
        if D['cost'](o, self.want, r['member'])['total'] != (cur, b['total']): [o.pop(k, None) for k in ('price', 'member')]; o['total'] = dict(v=(cur, b['total']), q=line(b['total']) or said((cur, b['total'])))   # its parts do not say how it comes about
        o['at'] = time.time(); source = dict(ref='', title=o['title'][:120], url=o['url'], rendered=True); o['facts'].update({k: self.t.facts.add('offer', o['name'], w, v, q, source, o['at'], self.t.st['rev'], True) for w, v, q, k in D['facts_of'](o) if k in ('total', 'price', 'member', 'tax', 'shipping')}); return True

    def plan(self):
        w = self.want; steps = [x for x in ('look into the orders of the tab you share' if w['orders'] else '', 'compare offers for the %s' % w['thing'], 'compare your member price with the public one' if w['member'] else '', 'prepare the best order, without paying' if w['prepare'] else '') if x]
        self.t.plan = [self.says(cap(s)) for s in steps]; self.t.show('planning', 'Making a plan')

    def ready(self, changes=()):
        """The answer, and after it the order, if one was asked for and an offer fits."""
        t, out = self.t, self.answer(changes)
        if self.want['prepare'] and self.deal.get('best'):
            self.marked(); did = self.order.prepare(self) if self.order else [dict(text='To order it, open the page of the shop.', facts=[])]
            if self.dearer(): out = self.answer(changes)   # the cart names another price: the offers are told as they stand now
            out = did + out if self.deal.get('paid') else out + did   # an order that was begun comes first
        return self.closed(out)
