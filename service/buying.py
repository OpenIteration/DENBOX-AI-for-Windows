"""One thing to buy, from the wish to an order that is ready for the person's yes (docs/CHAT_AGENT.md, “Buying”). Shared by all systems. It belongs to one turn of the chat (turn.py) and uses its web, its
questions, its facts and its Stop; deal.py judges the offers, and this file only says what is done in which order.

Reading goes on side by side, and the first offer that holds is shown while the others are still looked at. What was found is kept with the answer, so the next message goes on from there: another way to get it,
another colour beside the first, another limit, or “leave it”. Nothing in here can pay. A search never holds an address, a name or the limit."""
import collections, datetime, hashlib, json, pathlib, re, runpy, threading, time

_of = lambda name: runpy.run_path(str(pathlib.Path(__file__).resolve().with_name(name)))
D = _of('deal.py'); E = D['E']; said, nice = E['said'], D['nice']
FRESH = 600     # seconds after which an offer is read again before anything rests on it
MOST = 14       # pages of shops for one wish
cap = lambda t: t[:1].upper() + t[1:]
ONEMORE = 'Yes, one more'
NAME_IT = 'Tell me what you want to buy, and for how much at most.'
NO_MONEY = 'I looked without a limit, because I do not know in which money it is'
OWN = _of('orders.py'); HAD, money = OWN['HAD'], OWN['money']
UNSAID = ', but the page does not say that it is new'
LEFT = dict(model='another thing or a part', condition='not new', seller='seller not authorized', stock='not in stock', colour='another colour', day='too late', cost='over your limit', shop='a shop you ruled out')   # why an offer was left out, in the order in which it counts

# ---- “order it”, after offers were shown. It begins the ordinary order, with its own review and yes, and is itself no yes to pay
_DO = r"(?:order|buy|purchase|bestell\w*|kauf\w*)"
_WHICH = r"first|1st|second|2nd|third|3rd|fourth|4th|last|top|best|cheapest|(?:erst|zweit|dritt|viert|letzt|best|billigst|günstigst|guenstigst)e[nrms]?"
_ART = r"(?:the |that |this |de[nmr] |die |das |diese[ns]? )"
_ONE = r"(?:(?:(?:it|that|this|them|one|%s?(?:(?P<n>%s) )?(?:one|offer|deal|option|pair|angebot|paar)|de[nr]|das|die) )?(?:from|at|von|bei) (?P<shop>[^,;?!]{2,50}?)|it|that|this|them|one|es|das|sie|ihn|die|den|%s?(?:(?P<n1>%s) )?(?:one|offer|deal|option|pair|angebot|paar)|%s(?P<n2>%s)|the (?P<shop2>[^,;?!]{2,50}?) (?:one|offer|deal))" % (_ART, _WHICH, _ART, _WHICH, _ART, _WHICH)
TAKE = re.compile(r"\W*(?:(?:yes|yeah|yep|ok|okay|sure|good|great|nice|cool|perfect|fine|alright|all right|then|so|and|now|please|go ahead|do it|let['’]?s do it|ja)\b[\s,.!–-]*)*(?:(?:can|could|will) you (?:please )?|would you please |(?:let['’]?s|i['’]?d like to|i would like to|i want to|i want you to|you can|please|just|bitte|dann|also|okay|na gut|gut|doch) )*(?:%s(?: me| mir)?|(?:get|take|prepare|place|make)(?: me)?(?: (?:an? |the |my )?order (?:for|of))?|i['’]?ll (?:take|have|buy|order)|i will (?:take|have|buy|order)|(?:ich |wir )?(?:nimm|nehmen?|nehme ich|hol)(?: mir| dir)?|go (?:for|with)|let['’]?s (?:take|go with|go for)) %s(?: for me| (?:mir|für mich))?(?P<again>[\s,]+(?:again|once more|one more time|noch ?mal|noch einmal))?(?:[\s,]+(?:please|now|then|thanks?|thank you|after all|anyway|anyways|all the same|regardless|though|doch|trotzdem|jetzt|bitte|einfach|gleich|danke|dann))*\W*" % (_DO, _ONE), re.I)
_YES = r"(?:yes|yeah|yep|yup|ok|okay|sure|good|great|nice|cool|perfect|fine|alright|right|exactly|then|so|now|well|please|thanks?|thank you|go ahead|do it|let['’]?s do it|ja|jo|jep|genau|gut|super|prima|toll|klar|alles klar|passt|dann|also|na|los|bitte|danke|jetzt|gleich|einfach)"
BARE = re.compile(r"\W*(?:%s\b\W*)*(?:order|buy|(?:(?:es|das|die|den|sie|ihn) )?(?:bestell(?:en|e)?|kauf(?:en|e)?)|nehme? ich)(?:\W+(?:please|now|then|thanks?|thank you|bitte|jetzt|gleich|einfach|danke|dann|mir|me))*\W*" % _YES, re.I)   # the word alone: “ja bestell”, “bestellen bitte”
MINE = re.compile(r"\W*(?:%s\b\W*)*(?P<one>es|das|sie|ihn|die|den|%s(?P<n>%s)(?: angebot| paar)?) (?:nehm|kauf|bestell)e? (?:ich|wir)(?: %s)*\W*" % (_YES, _ART, _WHICH, _YES), re.I)   # “den zweiten nehme ich”
CALM = re.compile(r"\W*(?:(?:%s|that['’]?s|it['’]?s|they['’]?re|this|that|these|those|it|they|is|are|the|one|ones|i['’]?m|i|we|for|me|us|my|a|an|deal|offer|price|very|really|just|what|like|love|want|wanted|looks?|sounds?|works?|happy|with|very much|a lot|best|das|es|sie|die|der|den|ist|sind|ein|eine|genau|richtige[nrs]?|angebot|preis|gefällt|gefallen|mir|uns|sieht|sehen|klingt|aus|sehr|wirklich|ich|will|möchte|mag|haben|was|so|%s)\b\W*)*" % (_YES, _WHICH), re.I)   # it says yes or praises, and changes nothing. No word that denies, doubts or asks is in it
_ORDERS = re.compile(r"\b(?:%s|get|take|nimm|nehme\w*|prepare|place|make|have|hol|go)\b" % _DO, re.I)
MORE = re.compile(r"\W*(?:(?:yes|ok|okay|please|then|and|now)\b[\s,.!–-]*)*(?:(?:can|could) you )?(?:order|buy)(?: me)? (?:another|one more)(?: one| pair)?(?:[\s,]+(?:please|now|then|thanks?|thank you))*\W*", re.I)   # one more of the same
LIKED = re.compile(r"\W*(?:i (?:like|prefer|choose|want) (?:it|that(?: one)?|this(?: one)?|the (?P<n>%s)(?: one)?)|(?:it|that(?: one)?|this(?: one)?|the (?P<n2>%s)(?: one)?) (?:looks|sounds|is|seems) (?:good|great|fine|perfect|nice|right|best))\W*" % (_WHICH, _WHICH), re.I)   # before “order it” in the same message; alone it orders nothing
PRAISE = re.compile(r"\W*(?:(?:oh|ok|okay|well|nice|great|ja|na)\W+)*(?:(?:i|we) (?:(?:really|do|also) )?(?:like|love|prefer|want) (?:it|that(?: one)?|this(?: one)?|them|(?:the )?(?:%s)(?: one| offer)?)|(?:it|that(?: one)?|this(?: one)?|they|(?:the )?(?:%s)(?: one| offer)?) (?:looks?|sounds?|is|are|seems?) (?:really |very |quite )?(?:good|great|fine|perfect|nice|right|best|ok(?:ay)?)|das (?:erste |zweite )?(?:gefällt mir|klingt gut|ist gut|sieht gut aus)|(?:ich mag|mir gefällt) (?:es|das(?: \w+)?))(?: (?:best|most|a lot|very much|too|am besten|sehr))?\W*" % (_WHICH, _WHICH), re.I)   # it says what somebody thinks of an offer, and changes nothing
BEGINS = re.compile(r"\W*(?:(?:yes|ok|okay|please|then|so|and|can you|could you)\b[\s,.!–-]*)*%s(?: me)? (?:it|that|one|them|the)\b" % _DO, re.I)
_NTH = dict(first=0, top=0, best=0, second=1, third=2, fourth=3, last=-1, **{'1st': 0, '2nd': 1, '3rd': 2, '4th': 3})
_NTE = dict(erst='first', zweit='second', dritt='third', viert='fourth', letzt='last', best='best', billigst='cheapest', günstigst='cheapest', guenstigst='cheapest')
_nth = lambda w: _NTE.get(re.sub(r'e[nrms]?$', '', w.lower()), w.lower())


def _part(t):
    """What a part of a message orders: TAKE and its like, or None."""
    return TAKE.fullmatch(t) or MINE.fullmatch(t) or BARE.fullmatch(t)


def taking(text, want):
    """The wish with the order that a message like “order it” or “yes, get me the second one” asks for, else None. Interest alone (“nice”, “I like the first”) asks for none."""
    t = re.sub(r"\s+(?:for|für)\s+(?:my|our|mein\w*|unser\w*)\s+%s(?:\s+[A-ZÄÖÜ][\w'’-]+){0,2}(?=\W*$)" % D['KIN'], '', E['flat'](text)); short = len(t) < 160 and bool(_ORDERS.search(t)); m = _part(t) if short else None; liked = None
    if short and MORE.fullmatch(t): return dict(want, prepare=True, pick=dict(nth='', shop='', again=True))
    if short and not m and len(ws := [x.span() for x in re.finditer(r'\S+', t)]) < 16:   # “yep thats the one, order it”: one part orders, and all the rest only says yes or praises
        for a, b in sorted(((a, b) for a in range(len(ws)) for b in range(a, len(ws)) if CALM.fullmatch(t[:ws[a][0]]) and CALM.fullmatch(t[ws[b][1]:])), key=lambda x: x[0] - x[1]):
            part, head = t[ws[a][0]:ws[b][1]], t[:ws[a][0]]
            if (m := _part(part)) and (m.re is not BARE or re.search(r'[,.;:!–-]\s*$', head) or not re.search(r'\w', re.sub(r'\b%s\b' % _YES, '', head, flags=re.I))): liked = re.search(r'\b(?P<n>%s)\b' % _WHICH, head + t[ws[b][1]:], re.I); break   # “I want that order” is no order by its last word
            m = None
    if m and t.rstrip().endswith('?') and not re.search(r'\byou\b', t, re.I): return None   # “get it?” asks something
    if not m or D['models'](text) or D['colours'](text) or D['leaves'](t): return None
    g = m.groupdict(); nth = g.get('n') or g.get('n1') or g.get('n2') or liked and not g.get('shop') and not g.get('shop2') and liked['n'] or ''
    return dict(want, prepare=True, pick=dict(nth=_nth(nth), shop=(g.get('shop') or g.get('shop2') or '').strip(), again=bool(g.get('again'))))


# after “Stop here” at an earlier order of the same thing
GO_ON = re.compile(r"\W*(?:(?:yes|yeah|ok|okay|sure|please|then|well|but|just|let['’]?s|ja|gut|bitte|doch|dann|aber|no|nein)\b\W*)*(?:go on|go ahead|carry on|continue|proceed|keep going|do it(?: anyway)?|(?:i(?:['’]?d| would)? (?:still |do )?(?:want|need|like)|give me|get me)(?: to have)? (?:another|one more|a second|a new)(?: one| pair)?|another one|one more|i still want (?:it|one|them)|look (?:anyway|for (?:it|them|another one))|weiter(?:machen)?|mach(?:e|en sie)? (?:bitte )?weiter|ich (?:möchte|will|brauche)(?: trotzdem| noch)* (?:eine[ns]?|ein zweites|eine zweite|welche)(?: haben)?|noch (?:eine[ns]?|einmal)|trotzdem)(?:\W+(?:please|anyway|now|then|bitte|all the same|with it|damit|jetzt|trotzdem|kaufen|bestellen))*\W*", re.I)


# “go on” by itself takes up what was stopped or left; “cheaper anywhere else?” looks once more. Both only right after an answer about the wish
ONWARD = re.compile(r"\W*(?:%s\b\W*)*(?:go on|go ahead|carry on|continue|proceed|resume|keep going|weiter(?:machen)?(?! so\b)|mach(?:e|en sie)? (?:bitte |doch |ruhig )?weiter|fahr(?:e|en sie)? fort)(?:\W+(?:%s|with it|with that|anyway|after all|damit|trotzdem|doch))*\W*" % (_YES, _YES), re.I)
_LESS = r"(?:cheaper|less|lower|billiger\w*|günstiger\w*|guenstiger\w*|preiswerter\w*|better (?:price|deal|offer)s?|bessere\w* (?:preis\w*|angebot\w*))"
_ELSE = r"(?:elsewhere|somewhere(?: else)?|anywhere|any ?where else|other (?:shops?|stores?|sites?|places?)|woanders|anderswo|irgendwo|andere\w* (?:shops?|läden|händler\w*))"
_FIND = r"(?:keep|look|looking|search|searching|find|check|try|such|suche|suchen|schau|schaue|guck|weitersuchen|nachsehen|finde|findest)"
_SMALL = r"(?:%s|and|but|or|is|are|there|any|anything|something|some|one|ones|a|an|it|them|that|this|these|the same|do|does|can|could|you|we|i|get|have|see|for|at|in|on|to|else|even|still|more|again|around|further|bit|once|online|price|prices|deal|deals|offers?|shops?|stores?|und|aber|oder|kein\w*|gibt['’]?s?|gibt es|gehts|geht['’]?s?|geht es|das|es|die|sie|ihn|den|eine?[nsr]?|was|etwas|auch|noch|nochmal|mal|weiter|kannst|können|du|wir|ich|man|für|bei|im netz|irgendwo|doch|nicht|vielleicht|maybe|perhaps|preis|laden|läden|kriegt|kriege|bekomme|bekommt|zu|haben|finden|sehen)" % _YES


# the same in the other languages: what is cheaper, and another place. “The cheapest” and “the cheaper one” are not in it
_LESS2 = re.compile(r"(?<!\bel )(?<!\bla )(?<!\ble )(?<!\bles )(?<!\bil )(?<!\bo )(?<!\bsabse )(?<!\bsab se )(?<!\bsabai bhanda )\b(?:mas barat[oa]s?|mas economic[oa]s?|mejor precio|moins cher(?:e|es|s)?|meilleur prix|piu economic[oaie]|meno caro|mais barat[oa]s?|(?:kuch |koi |aur |isse |is se )*(?:sasta|saste|sasti|sasto)|kam (?:daam|dam|price|rate))\b|सस्ता|सस्ते|सस्ती|सस्तो|कम दाम")
_ELSE2 = re.compile(r"\b(?:en otr[oa]s? (?:sitio|lugar|tienda|parte)s?|ailleurs|autre(?:s)? (?:magasin|boutique|site)s?|altrove|in un altro negozio|noutro (?:sitio|lugar)|em outr[oa]s? (?:loja|lugar|site)s?|kahin aur|kahi aur|(?:dusri|doosri|dusre|aur) (?:dukan|shop|site|jagah)\w*|arko (?:pasal|thau)\w*|aru (?:pasal|thau)\w*)\b|कहीं और|दूसरी दुकान|अर्को पसल|अन्त")


def seeks(text, want):
    """Whether a message asks to look once more for the same thing: for a lower price, or in other shops. A question about the offers that are there (“which one is cheaper?”) does not, and neither does “the cheaper one”."""
    t = E['flat'](text); thing = '|'.join(re.escape(w) for w in OWN['words'](want['thing']) if len(w) > 2) or '(?!)'
    plain = D['W']['low'](t)
    if len(t.split()) < 13 and not re.search(r'\d', t) and not D['leaves'](t) and (_ELSE2.search(plain) and (t.endswith('?') or _LESS2.search(plain)) or _LESS2.search(plain) and not re.search(r'(?:barat|cher|econom|caro|sast)\w* (?:que|de lo que|di quanto|do que|than)\b', plain) and not re.search(r'\b(?:no|ni|pas|non|nao|nahi|nahin|mat)\b|नहीं|मत|छैन', plain)): return True
    if re.fullmatch(r"\W*(?:(?:%s|%s)\b\W*)*\b%s\?" % (_YES, 'and|und|or|oder|aber|but|in|at', _ELSE), t, re.I): return True   # “und woanders?”
    if len(t) > 120 or D['_ABOUT'].match(t) or re.search(r"\b(?:the (?:cheaper|less)|(?:die|der|den|das) (?:billiger|günstiger|preiswerter)e)|\bnot\b|n['’]t\b", t, re.I): return False
    lower, find = re.search(r'\b%s\b' % _LESS, t, re.I), re.search(r'\b%s\b' % _FIND, t, re.I); more = re.search(r'\b(?:%s|keep|more|again|further|on|weiter|nochmal|noch ?mal|noch einmal)\b' % _ELSE, t, re.I)
    return bool(lower or find and more) and bool(re.fullmatch(r"\W*(?:(?:%s|%s|%s|%s|%s)\b\W*)+" % (_ELSE, _LESS, _FIND, _SMALL, thing), t, re.I))


# “Why not the others?”, after a short answer: the whole list, or the one shop that is named
OTHERS = re.compile(r"\W*(?:(?:and|but|so|ok|okay|und|aber|ja|also)\b\W*)*(?:why (?:not|did|were|are|have)|what (?:about|is|was|were|did|have)|how about|which|show|list|tell me|give me|see|warum|wieso|weshalb|was (?:ist|war|sind|hast)|welche|zeig\w*|nenn\w*|liste)\b[^.\d]{0,60}\b(?:the others?|the rest|other (?:ones|offers|shops|results)|others|left out|leave out|excluded?|ruled? out|(?:den|die|der|allen?) (?:anderen?|rest|übrigen)|andere[nr]? (?:angebote|shops|händler)|ausgelassen\w*|weggelassen\w*|aussortiert\w*|ausgeschlossen\w*)\b[^.\d]{0,20}", re.I)
OTHER = re.compile(r"\W*(?:(?:[Aa]nd|[Bb]ut|[Uu]nd|[Aa]ber)\b\W*)*(?:[Ww]hy not|[Ww]hat(?: is|['’]s) wrong with|[Ww]arum nicht|[Ww]ieso nicht|[Ww]as spricht gegen) (?:(?:the one |das |die |den )?(?:from|at|von|bei) )?(?P<shop>[A-ZÄÖÜ][^?.!,;\d]{1,40}?)\s*\?*\W*")


def asking(text, want, now):
    """Whether a message asks why offers were left out: None, '' for all of them, or the name of a shop."""
    t = E['flat'](text)
    if len(t) > 140 or D['colours'](t) or D['deadline']('by ' + t.rsplit(' ', 1)[-1], now)[0]: return None
    if OTHERS.fullmatch(t): return ''
    return m['shop'] if (m := OTHER.fullmatch(t)) else None


def spoken(text, all_, deal, now, near=True, asked=False):
    """What a message asks about an order of the person: (topic, orders, whether they are from this chat), 'maybe' if only the model can tell whether it is about the order of this chat, or None. all_: the record. near: the order was
    the last thing that this chat was about. asked: the model has said that it is. In such a chat a short message is about the order unless it names another shop or thing, or goes on with buying."""
    d = deal or {}; want = d.get('want'); mine = OWN['ours'](all_, d); t = E['flat'](text)
    if D['leaves'](t): return ('cancel', mine, True) if mine and mine[-1]['state'] in HAD + OWN['OPEN'] and OWN['topic'](t) == 'cancel' else None
    if D['wanted'](text, now): return None
    kind = reads(text, d, now)[0] if want else ''
    if kind == 'on': return 'on', [], True   # no question: the message is for buying, and no model has to say so
    if kind in ('order', 'others', 'again'): return None
    if mine and asked: return OWN['about'](text, all_, d) or (OWN['topic'](t), mine, True)
    if kind and not (mine and near): return None
    if kind and (kind in ('colour', 'recolour') or not OWN['ASKS'].search(t)): return 'maybe' if len(t.split()) > 5 and not BEGINS.match(t) else None   # “the page went white after I paid” is no other colour
    if got := OWN['about'](text, all_, d): return got
    mine_ = OWN['words'](' '.join([(want or {}).get('thing', ''), *(x for r in mine for x in r.get('things') or ())])); more = [w for w in OWN['words'](t) if w in D['BRANDS'] and w not in mine_]
    if mine and near and (more or set(D['models'](t)) - set((want or {}).get('models') or ())): return None   # it names another make or model
    if mine and near: is_ = OWN['here'](text, mine, [o['name'] for o in d.get('offers') or ()]); return (OWN['topic'](t), mine, True) if is_ == 'yes' else 'maybe' if is_ == 'maybe' else None
    return ('any', [], True) if want and near and not mine and OWN['first'](text) else None   # also when a review was begun and nothing came of it


def _follows(text, want, now, was=D['follows']):
    if want.get('halt') and (GO_ON.fullmatch(E['flat'](text)) or taking(text, want)): return 'on', dict({k: v for k, v in want.items() if k != 'halt'}, orders=False, prepare=want['prepare'] or not GO_ON.fullmatch(E['flat'](text)))
    if new := taking(text, want): return 'order', new
    if (shop := asking(text, want, now)) is not None: return 'others', dict(want, shop=shop)
    if seeks(text, want): return 'again', want
    kind, new = was(text, want, now)
    if not kind and not PRAISE.fullmatch(E['flat'](text)) and D['changes'](text): return 'unclear', want
    return kind, dict(new, prepare=True) if kind in ('recolour', 'ways', 'limit', 'day', 'ask', 'terms') and BEGINS.match(E['flat'](text)) else new   # “order it in silver”


D['follows'] = _follows   # turn.py asks the same function whether a message goes on with a purchase


offer_id = lambda url: 'offer:' + hashlib.sha256(url.encode()).hexdigest()[:10]   # by it intent.py names an offer that was shown


def rests(deal):
    """Whether something about the wish was left or stopped before its end: “leave it”, Stop while it was looked for, or an order that was prepared and not paid."""
    d = deal or {}; return bool(d.get('want')) and bool(d.get('left') or d.get('halfway') or d['want'].get('prepare') and not d.get('paid'))


def reads(text, deal, now):
    """D['follows'] with what only the state of the chat tells: “go on” takes up what rests, and means nothing if nothing does."""
    kind, new = D['follows'](text, deal['want'], now); return ('on', deal['want']) if kind in ('', 'unclear') and rests(deal) and ONWARD.fullmatch(E['flat'](text)) else (kind, new)


class Buy:
    """t: the Turn. shared: what reaches the tab that the person shares (tabshare.py), or None. order: what prepares and reviews an order there (order.py), or None."""
    def __init__(self, t, shared=None, order=None):
        self.t, self.shared, self.order, self.lock = t, shared, order, threading.Lock()
        self.deal = t.st.setdefault('deal', {}); self.offers = self.deal.setdefault('offers', []); self.limits = []   # limits: what this comparison could not cover, in words
        self.head, self.plain = [], True; self.first = self.seeks = None   # seeks: the wish that is looked for now; another colour is only looked at beside the wish

    now = property(lambda s: s.t.clock())
    want = property(lambda s: s.deal['want'])
    def rows(self, want=None): return D['ranked'](self.live(want or self.want), self.ways(want or self.want), self.now)
    def live(self, want): return [o for o in ({o['url'] + str(bool(o.get('private'))): o for o in self.offers}.values() if not want['colour'] else self.offers) if not o.get('gone') and (not want['colour'] or o.get('for', want['colour']) in (want['colour'], ''))]
    def ways(self, want): return dict(want, ways=['delivery']) if self.deal.get('nopick') and not self.deal.get('near') and 'delivery' in want['ways'] else want   # pickup in an unknown town is none

    # ---- the language of the answer: that of the wish, until a message is clearly in the other one
    def says(self, x): return D['german'](OWN['german'](x, False)) if self.t.st.get('de') else x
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
        o.update(url=page['url'], at=page['at'], private=member, packs=D['packs'](text), hues=D['colours'](text)[:12], **{'for': want['colour']}); source = dict(ref=r, title=page['title'][:120], url=page['url'], rendered=page.get('rendered', False))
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

    def look(self, want, words=None, wide=False):
        """Searches and reads what was found, side by side. wide: every search, also when enough was found already."""
        t, want = self.t, self.ways(want); self.limits += ['I did not look for pickup, because I do not know near which town'] * bool(self.deal.get('nopick') and not self.deal.get('near') and 'I did not look for pickup, because I do not know near which town' not in self.limits)
        if not t.pages or t.local: self.limits.append('Nothing could be looked up'); return
        t.reader, t.onpage, self.seeks = self.page, self.early, want; near = self.deal.get('near', ''); later = [] if t.leave.secret() else None   # later: the pages would be asked about, so all searches come first and one question holds them all
        try:
            for a in t.given: t.open([t.ref('R', a, t.pages.host(a), '')]) if t.pages.clean(a) else None
            self.anew(want)
            for w in words or D['searches'](want, near):
                if t.local or len(self.offers) >= MOST: break
                t.search(w, D['ours'](want, t.st['said'], near), later); self.silent()
                if not wide and len([r for r in self.rows(want) if r['state'] == 'fits' and not r['unsaid']]) > 2: break
            if later and not t.local: t.opens(later[:MOST])
        finally: t.reader = t.onpage = self.seeks = None
        t.early = [self.line(r['offer'], r) for r in self.rows(want) if r['state'] == 'fits' and r['cost']['total'] and not r['unsaid']][:4]
        if not t.pages.general: self.limits.append('No search service for shops is set, so only %s could be asked' % t.pages.where)
        for h, why in list(t.fails.items())[:4]: self.limits.append('%s could not be read: %s' % (h, why))

    def anew(self, want):
        """Pages that were read for another colour and name this one too: they are read again for it, since a search leaves out what was opened before."""
        t = self.t; done = {o['url'] for o in self.offers if o.get('for') == want['colour']}; old = {o['url']: o for o in self.offers if want['colour'] and o['url'] not in done and want['colour'] in (o.get('hues') or ()) and not o.get('gone') and not o.get('private')}; old = dict(list(old.items())[:6])
        if not old or t.local: return
        got, _ = t.tried('look at %s again' % ', '.join(sorted({t.pages.host(u) for u in old})), lambda: t.again(old), ('\n'.join(old), 'These pages are read once more.'))
        for page in (got or {}).values():
            if not isinstance(page, Exception): self.taken(page, want=want)

    def silent(self):
        """A search service that did not answer is named: an empty answer of the others is no sign that there is nothing."""
        for name, got in getattr(self.t.pages, 'last', None) or ():
            if isinstance(got, str) and (x := '%s did not help with the search: %s' % (name, got.rstrip('.'))) not in self.limits: self.limits.append(x)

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
        if want.get('count', 1) > 1: p = o.get('member' if r['member'] else 'price'); out.append(dict(text='That is for %d pieces%s.' % (want['count'], ', %s each' % said(tuple(p['v'])) if p else ''), facts=[]))
        if r['way'] == 'pickup' and not when.get('v') and 'delivery' in want['ways']: out.append(dict(text='That is the price if you pick it up there.', facts=[]))
        if why := self.fitting(r): out.append(dict(text='It fits: %s.' % ', '.join(why), facts=self.uses(o, *('condition',) * (why[0] == 'new'), *('right',) * ('authorized seller' in why))))
        if want['condition'] != 'new' and (o.get('condition') or {}).get('v') == 'not new': out.append(dict(text='Careful: it is not new: “%s”.' % o['condition']['q'][:60], facts=self.uses(o, 'condition')))
        if r['cost']['open']: out.append(dict(text='Not known yet: %s.' % ', '.join(r['cost']['open']), facts=[]))
        bits = [('It arrives by **%s**' if r['way'] == 'delivery' else 'You can pick it up on **%s**') % nice(when['v']) + (', counted from the days the shop names' if when.get('worked') else '')] if when.get('v') else []
        if bits: out.append(dict(text=bits[0] + '.', facts=self.uses(o, 'arrives' if r['way'] == 'delivery' else 'pickup')))
        if r['way'] == 'pickup' and o.get('pickup'): out.append(dict(text='Where: “%s”.' % o['pickup']['q'].rstrip('.')[:100] if re.search(r"\b(?i:at|in|near|from|bei|im|am) (?!(?i:%s)\b)[A-ZÄÖÜ]" % '|'.join(['store', 'stock', *D['_TAGE_'], *D['_MONATE_']]), o['pickup']['q']) else 'The page does not say where you pick it up.', facts=self.uses(o, 'pickup')))
        out.append(dict(text='Returns: “%s”.' % o['returns']['v'].rstrip('.')[:80] if o.get('returns') else 'The page does not say how returns work.', facts=self.uses(o, 'returns')))
        return out + [dict(text=x, facts=[]) for x in self.extras(o, True)]

    def fitting(self, r):
        """In a few words why an offer fits: what was asked for and is said there."""
        o, want = r['offer'], self.want
        if r['state'] != 'fits': return []
        return [x for x in ('new' if want['condition'] == 'new' and not r.get('unsaid') else '', 'authorized seller' if want['seller'] else '', '%s %s' % (want['rule'], said(tuple(want['most']))) if want['most'] and r['cost']['total'] else '') if x]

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
        self.deal['sums'] = dict(count=want.get('count', 1), best=fits[0]['offer']['url'] if fits else '', sums={r['offer']['url']: [r['cost']['total'][1], r['cost']['total'][0], '%s%s at %s' % ('at most ' * r['cost']['most'], said(r['cost']['total']), r['offer']['name'])] for r in reversed(fits) if r['cost']['total']})   # what the person is told now, to compare the card with it later
        self.deal['aside'] = ''; self.deal.pop('listed', None)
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
        few = 1 if best else 2; self.deal['told'] = list(dict.fromkeys(r['offer']['url'] for r in [*([best] if best else []), *also[:2], *([less] if less else []), *maybe[:few]]))   # only what is named, in the order in which it is told, for “the second one”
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
    def again(self):
        """“Cheaper anywhere else?”: the same wish is looked for once more, also with other words, and what is new is said. It orders nothing."""
        d, one = self.deal, self.deal.get('aside'); want = dict(self.want, colour=one or self.want['colour']); words = D['searches'](want, d.get('near', ''), True)
        if one: return self.beside(want, words)
        least = lambda: next((r['cost']['total'] for r in self.rows() if r['state'] == 'fits' and r['cost']['total']), None)
        moved = self.renew(); was = least(); self.look(want, words, True); now_ = least(); r = next((r for r in self.rows() if r['state'] == 'fits'), None)
        if r and was and now_: moved.append(dict(text='I looked once more and found a cheaper one.' if now_[0] == was[0] and now_[1] < was[1] else 'I looked once more and found nothing cheaper than %s at %s.' % (said(now_), r['offer']['name']), facts=[]))
        return self.answer(moved)

    def resume(self):
        """“Go on” after “leave it” or Stop. An order that was being prepared goes to its review again; offers are shown again; a search that was cut off begins anew."""
        d = self.deal; url = d.get('pick'); [d.pop(k, None) for k in ('over', 'left')]
        if not self.live(self.want) or not d.get('sums'): return self.starts()
        if not self.want['prepare'] or d.get('aside') and not url:   # with two colours beside each other nobody has said which one to order, and that stays open: “order it” asks
            two, out = d.get('aside', ''), self.answer(self.renew()); d['aside'] = two; return self.closed(out)
        return self.closed(self.take(dict(self.want, pick=dict(nth='', shop='', again=False)), url))

    def read(self, reading, text, on):
        """What intent.py read in the message, before the words are looked at here. Clauses, or None: then the words decide as always. It opens only ways that ask: the review with its button stays the one place where an order is agreed to."""
        if self.goes_on(reading): return None
        force, url = reading.get('force'), next((o['url'] for o in self.offers if offer_id(o['url']) == reading.get('of') and not o.get('gone')), ''); plain = dict(self.want, prepare=True, pick=dict(nth='', shop='', again=False)); said_ = taking(text, self.want); [self.deal.pop(k, None) for k in ('over', 'left')] if force in ('go', 'again') or force == 'change' and url else None
        if force == 'cancel': return self.left()
        if force == 'go' and not on: return self.take(said_ or plain, url) if url or said_ or reading.get('by') == 'rule' else self.choose()
        if force == 'change' and url: r = next((r for r in self.rows() if r['offer']['url'] == url), None); self.deal['pick'] = url; return [dict(c, facts=c['facts']) for c in self.told(r, 'Your choice')] if r else None
        if force == 'again' and not seeks(text, self.want): return self.take(dict(plain, pick=dict(nth='', shop='', again=True)), url) if self.order and self.order.standing() else self.choose()

    def goes_on(self, reading):
        """Whether “go on”, in any language, takes up a wish that was left or stopped. An order that was being prepared goes to its review again (resume)."""
        return (reading or {}).get('force') == 'go' and (reading or {}).get('by') == 'rule' and str((reading or {}).get('of')).startswith('wish:') and rests(self.deal) and not self.want.get('halt')

    def choose(self):
        """A yes to an offer that no rule could read. That orders nothing: the person says which one, or that none is meant."""
        t, d = self.t, self.deal; had = self.order.standing() if self.order else None; shown = [r for u in dict.fromkeys(d.get('told') or ()) for r in [next((r for r in self.rows() if r['offer']['url'] == u and r['state'] == 'fits'), None)] if r][:3]
        if had or not shown: return self.take(dict(self.want, pick=dict(nth='', shop='', again=False)))
        names = ['%s for %s%s' % (r['offer']['name'], self.price(r).replace('*', ''), UNSAID * r['unsaid']) for r in shown]; none = 'No, order nothing'
        a = self.asks('Shall I prepare an order? You see it before anything is paid.', [*dict.fromkeys(names), none])
        if a not in names: return [dict(text='I ordered nothing.', facts=[])]
        return self.take(dict(self.want, prepare=True, pick=dict(nth='', shop='', again=False)), shown[names.index(a)]['offer']['url'])

    def take(self, new, url=''):
        """“Order it”: the offer that was shown is read again if it is old, and goes the ordinary way to the review. Which one is meant is not guessed. url: the person has said it already."""
        t, d = self.t, self.deal; pick = new.pop('pick'); told = lambda x: [dict(text=x, facts=[])]; nth, shop = pick['nth'], re.sub(r'\W+', '', pick['shop']).casefold(); name = lambda o: re.sub(r'\W+', '', o['name'] + ' ' + t.pages.host(o['url'])).casefold()
        had = self.order.standing() if self.order else None
        if had and not pick.get('again'): return told('%s %s If you want another one, say “order it again”.' % ('There is an order from this conversation already.' if had['state'] in HAD else 'An order from this conversation is not settled.', self.order.became()[0]))
        if had and not self.another(had, new): return self.kept_()
        if d.get('aside') and not nth and not shop and not url:
            a = self.asks('Which one do you mean?', ['The %s one' % (d['want']['colour'] or 'first'), 'The %s one' % d['aside']])
            if not a: return told('I ordered nothing, because I do not know which one you mean.')
            if a == 'The %s one' % d['aside']:
                if stop := self.unsettled(None): return stop
                new['colour'] = d['aside']; d['aside'] = ''; d['want'] = new; d.pop('pick', None); return self.closing(self.renew())
        moved = self.renew(); d['want'] = new; rows = self.rows(); shown = d.get('told') or []
        if url: urls = [url]
        elif shop: urls = list(dict.fromkeys(r['offer']['url'] for r in rows if shop in name(r['offer'])))
        elif nth == 'cheapest':
            low = sorted((r for r in rows if r['state'] == 'fits' and r['cost']['total']), key=lambda r: r['cost']['total'][1]); urls = [r['offer']['url'] for r in low][:1]
            if low and low[0]['unsaid'] and (firm := next((r for r in low if not r['unsaid']), None)):   # the cheapest of all does not say that it is new: that is not guessed
                two = ['%s for %s%s' % (r['offer']['name'], self.bare(r).replace('*', ''), UNSAID * r['unsaid']) for r in (firm, low[0])]; a = self.asks('Which one do you mean?', two); urls = [firm['offer']['url']] if a == two[0] else urls if a == two[1] else []
        elif d.get('listed') and nth not in ('', 'best', 'top', 'first', '1st'): urls = []   # a second list was shown since then, and “the second” can mean either
        else: n = _NTH.get(nth, 0); urls = shown[n:][:1] if n != -1 else shown[-1:]
        if len(urls) != 1: return told('I do not know which offer you mean, so I ordered nothing. ' + ('I showed you: %s.' % ', '.join(dict.fromkeys(r['offer']['name'] for u in shown for r in rows if r['offer']['url'] == u)) if shown else 'I have shown you none that fits.'))
        r = next((r for r in rows if r['offer']['url'] == urls[0] and r['state'] == 'fits'), None) or next((r for r in rows if r['offer']['url'] == urls[0]), None)
        if not r: return moved + told('That offer is not there any more, so I ordered nothing.')
        if r['state'] != 'fits': return moved + told('I did not prepare an order of %s. %s.' % (r['offer']['name'], cap('; '.join([*r['no'].values(), *r['open']]))))
        if stop := self.unsettled(r): return moved + stop
        d['pick'] = urls[0]; return self.closing(moved)

    def missed(self, text):
        """What was written since the last answer about this wish and went another way: turn.py keeps every message in 'said'. Questions, thanks and requests to explain are no changes; whatever else it was, an order asks about it first."""
        d, said_ = self.deal, self.t.st['said']; new = [x for x in said_[d.get('heard', len(said_) - 1):-1]] if len(said_) > 1 else []
        calm = lambda x: re.fullmatch(r"\W*(?:(?:thanks?|thank you|great|nice|good|cool|perfect|ok|okay|yes|hello|hi|danke|super|gut|schön|ja|very|so|much|a lot|that helps|vielen|dank|sehr|got it|i see|verstehe|alles klar|interesting|interessant)\b\W*)+", x, re.I) or x.rstrip().endswith('?') or PRAISE.fullmatch(x) or D['_ABOUT'].match(x) or re.match(r"\W*(?:(?:please|bitte|and|und|now|can you|could you)\W+)*(?:tell|explain|show|compare|summar\w*|describe|list|read|write|translate|erklär\w*|zeig\w*|vergleich\w*|sag\w*|nenn\w*|beschreib\w*|schreib\w*|übersetz\w*)\b", x, re.I) and not re.search(r"\b(?:not|no|without|instead|rather|only|nicht|kein\w*|ohne|nur|statt\w*)\b", x, re.I)
        d['odd'] = list(dict.fromkeys([*d.get('odd', ()), *(x for x in new if not calm(x) or D['follows'](x, d['want'], self.now)[0] not in ('', 'others', 'order'))]))[-4:]

    def unsettled(self, r):
        """What stands between “order it” and the order: a wish for a change that was not understood. The person says whether it counts; without a yes nothing is ordered."""
        odd = self.deal.get('odd')
        if not odd: return None
        r = r or next((r for r in self.rows() if r['state'] == 'fits'), None); a = self.asks('You also wrote %s, and I did not take that into your wish. Shall I prepare the order at %s all the same?' % (' and '.join('“%s”' % x.replace('“', '').replace('”', '')[:90] for x in odd[-2:]), r['offer']['name'] if r else 'the shop'), ['Yes, order this one', 'No, order nothing'])
        if a == 'Yes, order this one': self.deal['odd'] = []; return None
        return [dict(text='I ordered nothing. Tell me what to change in your wish.', facts=[])]

    def wish_(self):
        """The wish that counts, in a few words."""
        w = self.want; return '; '.join(filter(None, [w['thing'], 'in %s' % w['colour'] if w['colour'] else 'not in ' + ' or '.join(w['against']) if w.get('against') else '', '%d pieces' % w['count'] if w.get('count', 1) > 1 else '', 'new' if w['condition'] == 'new' else '', 'from an authorized seller' if w['seller'] else '', 'nothing from ' + ' or '.join(w['noshop']) if w.get('noshop') else '', '%s %s' % (w['rule'], said(tuple(w['most']))) if w['most'] else '', 'by “%s”' % re.sub(r'^(?:by|before|until|bis|vor) ', '', w['day']) if w['day'] else '']))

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
        t, d = self.t, self.deal; did = [*d.get('still', ()), *d.get('did', ())]; d['over'] = d['left'] = True   # left: “order it” can still come
        if self.order: did += self.order.leave(d)
        if self.shared: self.shared.end('you said to leave it')
        had = self.order.standing() if self.order else None; words_, loose = self.order.became() if self.order else (d.get('paid') or '', '')   # from the record, not from what was said before
        paid = words_ or (d.get('paid') if not d.get('orders') else ''); did = [x for x in did if not ((had['state'] in HAD if had else d.get('paid') and not d.get('orders')) and ' went into your cart at ' in x and x not in d.get('still', ()))]   # what was paid is no longer in the cart
        words = ['Stopped.'] + ([paid] if paid else ['Nothing more was ordered or paid.' if loose else 'Nothing was ordered or paid.']) + [loose]
        words.append('This was changed: %s.' % '; '.join(did) if did else '' if paid else 'I changed nothing at any shop.')
        return [dict(text=' '.join(filter(None, words)), facts=[])] + [dict(text='Say “go on” to take it up again.', facts=[])] * (not paid and not had)

    def beside(self, new, words=None):
        """Another colour, only to compare. The wish, the best offer and the cart stay as they are."""
        t = self.t; self.look(new, words or D['searches'](new)[:1], bool(words)); rows = [r for r in self.rows(new) if r['offer'].get('for') == new['colour']]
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
        if not sure: self.limits.append('I did not look for pickup, because I do not know near which town'); self.deal['nopick'] = True; return False
        self.deal['near'] = town; self.deal.pop('nopick', None); t.leave.says(town); return True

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
        if self.deal.get('want'): self.missed(text)
        try: return self.goes(text)
        except Exception: self.deal['halfway'] = True; raise   # Stop, or something broke: “go on” takes it up
        finally: self.deal['heard'] = len(self.t.st['said'])

    def goes(self, text):
        t, d = self.t, self.deal; self.heard = d.get('sums'); t.st['de'] = bool(t.st.get('de') or d.get('de') and E['tongue'](text) != 'en')
        if d.get('want'): d['de'] = t.st['de']
        kind, new = reads(text, d, self.now) if d.get('want') else ('', None); on = kind == 'on'   # something had stopped or was left, and goes on
        if not on and self.order and (own := self.order.own(text, getattr(t, 'needs', '') == 'order', spoken)): self.closed([dict(text=own, facts=[])]); t.st.update(state='done', phase='completed') if not t.st['open'] else None; return t.st   # the record answers it, no offer and no model
        d.pop('halfway', None)
        if d.get('want') and (on or not d.get('over') or d.get('left') and not D['wanted'](text, self.now)):   # after “leave it” a whole wish begins anew
            if (did := self.read(getattr(t, 'reading', None) or {}, text, on)) is not None: return self.closed(did)
            if on and not d['want'].get('halt') or self.goes_on(getattr(t, 'reading', None)): return self.resume()
            if kind not in ('on', 'leave', 'order', 'others', 'again') and (getattr(t, 'reading', None) or {}).get('force') in ('prepare', 'change') and getattr(t, 'fields', None) and (got := self.wished(text)) and D['differs'](got['want'], d['want']):   # another thing, in words that no list here knows
                if t.reading['force'] == 'prepare' or self.asks('Is this about something new, or still about the %s?' % d['want']['thing'], ['Something new', 'Still the same']) == 'Something new': return self.begun(got)
                kind = kind if kind and kind != 'new' else 'unclear'
            if kind == 'again': [d.pop(k, None) for k in ('over', 'left')]; return self.closed(self.again())
            if kind == 'others':
                if got := self.others(new['shop']): d['listed'] = True
                return self.closed(got or [dict(text='I left nothing out.', facts=[])])
            if kind == 'ask':   # what the words do not settle is asked, and nothing changes on a guess
                q = new.pop('ask'); a = self.asks(q['title'], q['choices']); kind = q['kind'] if a == q['choices'][q.get('new', False)] else 'new' if q.get('new') and a == q['choices'][0] else ''
                if not kind: return self.closed([dict(text='I changed nothing. ' + ('You want it for %s %s, as before.' % (d['want']['rule'], said(tuple(d['want']['most']))) if d['want']['most'] else 'Your wish stays as it was.'), facts=[])])
            if kind == 'elsewhere': return self.closed([dict(text='I can only prepare an order for an address that is saved at the shop. Choose it there before you pay. I ordered nothing.', facts=[])])
            if kind == 'unclear': d['odd'] = list(dict.fromkeys([*d.get('odd', ()), E['flat'](text)]))[-4:]; return self.closed([dict(text='I did not understand “%s” as a change, so I changed nothing. Your wish is still: %s. Say it in other words, or say what to change.' % (E['flat'](text).replace('“', '').replace('”', '')[:90], self.wish_()), facts=[])])
            if kind == 'stay': d['aside'] = ''; return self.closed([dict(text='Your %s one stays as it was.' % (d['want']['colour'] or 'first') if new['refused'] != d['want']['colour'] and d['want']['colour'] else 'Tell me which colour you want instead. I changed nothing.', facts=[])])
            if kind == 'new' and not D['wanted'](text, self.now):   # a wish of its own without a limit
                if own := D['wanted'](text, self.now, sure=True): return self.begins(own)
                return self.begun(self.wished(text) or dict(want=None, put={}, missing=[('thing', '')]))
            if kind == 'new': kind = ''
            if kind and kind != 'leave': d.pop('over', None); d.pop('left', None)
            if kind == 'leave': return self.closed(self.left())
            if kind == 'order': return self.closed(self.take(new))
            if kind:
                if kind != 'colour' and new.get('prepare') and self.order and (had := self.order.standing()) and not self.another(had, new): return self.closed(self.kept_())   # before anything is searched or put in a cart
                took = new.pop('took', []); changes = [dict(text='From now on: %s.' % '; '.join(took), facts=[])] * bool(took) + self.renew(); was_ = d['want']['ways']
                if kind != 'colour': d.pop('pick', None)
                if kind == 'colour': return self.closed([*(dict(c, changed=True) for c in changes), *self.beside(new)])
                if kind != 'recolour' and self.order and d.get('cart'): self.order.void(d)   # what was reviewed was for the old wish
                new['filled'] = D['refilled'](new, d['want'], text); d['want'] = new; new.pop('halt', None)
                if kind == 'on': return self.starts()
                lost = None
                if kind == 'recolour': 'pickup' in new['ways'] and 'pickup' not in was_ and self.near(); lost = self.seek()
                elif kind == 'ways' and 'pickup' in new['ways'] and not (d.get('near') and any(r['state'] == 'fits' and r['way'] == 'pickup' for r in self.rows())): self.near() and self.look(new, D['searches'](new, d['near'])[-1:])
                elif kind in ('limit', 'day', 'count', 'terms', 'ways') and not any(r['state'] == 'fits' for r in self.rows()): lost = self.seek()
                return lost or self.ready(changes)
        if (got := self.wished(text)) and (got['want'] and got['want']['thing'] and (not d.get('want') or getattr(t, 'fields', None) or D['wanted'](text, self.now) or D['certain'](text, self.now)) or not d.get('want') and got['missing']): return self.begun(got)
        if d.get('orders'): return self.closed([dict(text=(self.order.became()[0] if self.order else '') or d.get('paid') or 'I did not understand this. Say “order it”, or tell me what to buy.', facts=[])])   # nothing that was meant to be bought: a message is never taken for a new order because it was not understood
        if not d.get('want'): return self.begun(dict(want=None, put={}, missing=[('thing', '')])) if (getattr(t, 'reading', None) or {}).get('force') == 'prepare' else self.closed([dict(text=NAME_IT, facts=[])])
        return self.starts()

    def wished(self, text):
        """The wish in a message, each field looked at in the person's own words: those of this message, and those before it (deal.checked)."""
        t = self.t; past = [str(x)[7:] for x in getattr(t, 'past', None) or () if str(x).startswith('Owner: ')]
        return D['checked'](getattr(t, 'fields', None), text, list(dict.fromkeys([*past, *t.st['said'][:-1]])), self.now)

    def money(self, w, n, rule, hint=''):
        """Asks in which money a limit is meant that names none, and puts it into the wish. True if there is an answer that can be used."""
        first = [c for c in (hint, dict(de='EUR', es='EUR', fr='EUR', it='EUR', hi='INR', ne='NPR').get((D['W']['tongues'](self.t.st['said'][-1]) or [''])[0])) if c]; ways = {D['short']((c, round(n * 10 ** E['PLACES'].get(c, 2)))): c for c in list(dict.fromkeys([*first, 'USD', 'EUR', 'GBP']))[:4]}
        a = self.asks('In which money is your limit of %s?' % ('%d' % n if n == int(n) else '%.2f' % n), list(ways)); cur = ways.get(a) or next((p['cur'] for p in D['W']['purse']('%s %s' % (n, a or ''), 'EUR') if p['cur'] not in ('', '?')), '') if a else ''
        if cur: w.update(most=[cur, round(n * 10 ** E['PLACES'].get(cur, 2))], rule=rule)
        return bool(cur)

    def begun(self, got):
        """A wish of its own, after the one short question about what is missing in it. Without a thing nothing is looked for; without an answer about the money or the day it is said that they were left out."""
        w, left = got['want'], []; typed = lambda a: (self.t.st['said'].append(a), self.t.leave.says(a))
        for kind, v in got['missing']:
            if kind == 'shop': return self.closed([dict(text='I can only look for things that a shop sends, and “%s” is none.' % v, facts=[])])
            if kind in ('thing', 'sure'):
                a = self.asks('What shall I look for?') if kind == 'thing' else self.asks('Shall I look for “%s”?' % v, ['Yes, look for it', 'No'])
                if kind == 'sure' and a == 'Yes, look for it': typed(v); continue   # they saw the word and agreed to it
                new = D['lined'](a, self.now) if a and a != 'No' and not D['leaves'](a) else None
                if not new: return self.closed([dict(text=NAME_IT, facts=[])])
                typed(a); w = dict(w, **{k: x for k, x in new.items() if x or k in ('thing', 'models', 'doubt')}) if w else new; w.pop('put', None); w['filled'] = [x for x in w.get('filled') or () if x[0] != 'thing' and x[0] not in {f for f, ks in D['_FIELDS'].items() if any(new.get(k) for k in ks)}] + [x for x in D['filled'](new, a) if new.get(x[0]) or x[0] == 'day']
            elif kind == 'currency' and not w['most']: self.money(w, *v) or left.append(NO_MONEY)
            elif kind == 'limit' and not w['most']:
                if self.asks('Is %s the most you want to pay?' % D['short'](v), ['Yes, at most that', 'No, that is no limit']) == 'Yes, at most that': w.update(most=list(v), rule='at most')
            elif kind == 'day' and not w['by']:
                a = self.asks('By which day do you need it? You wrote “%s”.' % v.replace('“', '').replace('”', '')) or ''; day, words = next((x for y in (a, 'by ' + a) for x in [D['deadline'](D['plainly'](E['flat'](y)), self.now)] if x[0]), (None, ''))
                if day: w.update(by=day.isoformat(), day=words)
                else: left.append('I looked without a day, because I do not know which one you mean')
        if not w or not w['thing']: return self.closed([dict(text=NAME_IT, facts=[])])
        self.limits += left; self.plain = bool(got.get('sure')); return self.begins(w)

    def begins(self, new):
        """A wish of its own: what was found for an earlier one is put away."""
        if 'filled' not in new: new['filled'] = D['filled'](new, self.t.st['said'][-1])
        t, d = self.t, self.deal; paid = bool(self.order and self.order.standing()); still = [] if d.get('left') else [*d.get('still', ()), *(x for x in d.get('did', ()) if ' went into your cart at ' in x and not paid)]; was, shops = [*d.get('earlier', ()), *d.get('orders', ())], d.get('shops', {}); d.clear(); t.leave.agreed.clear(); d.update(want=new, offers=[], de=t.st['de'], **(dict(earlier=was, shops=shops) if was else {}), **(dict(still=still) if still else {})); self.offers = d['offers']
        for r in t.st['refs'].values(): r['read'] = False   # what was read for an earlier wish is read again: its offers are not kept, and prices move
        if not new['most'] and (named := [m for m in re.finditer(D['_SUM'], D['plainly'](E['flat'](t.st['said'][-1])), re.I) if E['money'](m[0])]): self.limits.append('You named %s, but I did not understand it as a limit' % said(E['money'](named[0][0])))
        if n := new.get('asked'):   # “2 slice toaster” or two of them
            a = self.asks('How many do you want?', ['1', str(n)]) or ''; k = int(m[0]) if (m := re.search(r'\d{1,2}', a)) else 1; D['sized'](new, k or 1)
            if not re.search(r'\d', a): self.limits.append('I counted one piece, because I do not know how many you want')
        new['asked'] = 0; return self.starts()

    def starts(self):
        """From the wish to the answer."""
        t, d = self.t, self.deal; unasked = 'search' in getattr(t.leave, 'covered', ())
        if not self.clear(): d['over'] = True; return self.closed([dict(text='Tell me the thing by itself, without a name or an address, and I look for it. Nothing was searched.', facts=[])])
        self.plan()
        if self.shared and (self.want['tab'] or self.want['member'] or self.want['orders'] or self.want['address']):
            stop = self.shared.before(self)   # the orders that are there already, the member price, where it would go
            if stop: self.want['halt'] = True; return self.closed(stop)   # “go on” takes it up again
        elif self.want['orders'] or self.want['member']: self.limits.append('Without a tab in which you are signed in, I cannot see your earlier orders or member prices')
        if lost := self.seek(): return lost
        if unasked and (not self.plain or self.want.get('filled')): self.head = [dict(text=D['seen'](self.want, bool(t.st.get('de'))), facts=[])]   # nobody was asked, so it stands above the result. What the words settled by themselves, and nothing filled in, stands in the answer: “It fits: …”
        return self.ready()

    def seek(self):
        """Looks for the wish. What was understood stands on the card that asks before the first search. Put right there, it is read like a message, and the card comes again with the new words. Returns the end of the turn if no thing is left, else None."""
        t, d = self.t, self.deal
        try:
            for again in range(9):
                de = bool(t.st.get('de')); note = D['noted'](self.want, de); t.wish = dict(line=('Gesucht' if de else 'Looking for') + (' (%s)' % note if note else ''), text=D['worded'](self.want, de))   # what the program filled in itself is marked
                try: self.look(self.want); break
                except D['Changed'] as e:
                    if not (new := D['lined'](str(e), self.now, self.want)): return self.closed([dict(text=NAME_IT, facts=[])])
                    t.st['said'].append(str(e)); t.leave.says(str(e)); d['want'] = new
                    if not self.clear(): d['over'] = True; return self.closed([dict(text=NAME_IT, facts=[])])
                    if not new['most'] and (p := next((p for p in D['W']['purse'](str(e)) if p['cur'] in ('', '?') and p['rule'] in ('under', 'at most')), None)): self.money(new, p['n'], p['rule']) or self.limits.append(NO_MONEY)   # “up to 2500”, and no money was spoken of before
        finally: t.wish = None

    def dearer(self):
        """The cart of the shop asked for another total than the offer showed. The offer gets the amounts of the cart, with its lines; the old price is not told any more. True if it was so."""
        b, best = getattr(self.order, 'asked', None), self.deal.get('best'); r = best and next((r for r in self.rows() if r['offer']['url'] == best['url'] and r['member'] == best['member']), None)
        if not b or not r or not r['cost']['total'] or r['cost']['total'] == (b['currency'], b['total']) or r['cost']['total'][0] != b['currency'] or len(b['lines']) != 1 or b['extras'] or b['lines'][0][1] != self.want.get('count', 1): return False   # with another number of pieces it says nothing about these
        o, cur = next((o for o in self.offers if o['url'] == best['url'] and not o.get('gone') and o.get('for') == r['offer'].get('for') and bool(o.get('private')) == bool(r['offer'].get('private'))), r['offer']), b['currency']; line = lambda n: next((l for l in self.t.cleaned(b['text'])[0].split('\n') if said((cur, n)).strip() in l), '')[:200]; n, each = b['lines'][0][1:]
        price = r['offer'].get('member' if r['member'] else 'price'); was = price['v'][1] * n if price else r['cost']['parts'][0][0][1]; bare = b['tax'] is None and b['total'] == n * each + (b['delivery'] or 0); sent = r['offer'].get('shipping')
        if bare and was == n * each and (b['delivery'] is None or sent and sent['v'][1] == b['delivery']): return False   # a cart that names no tax: its sum is the one before tax, and nothing has changed
        o.update({k: r['offer'][k] for k in ('shipping', 'arrives') if r['offer'].get(k)}); o.pop('sent', None)   # the one way to be sent that counted
        for k, v in (('member' if r['member'] else 'price', each), ('tax', b['tax']), ('shipping', b['delivery'])):
            if v is not None: o[k] = dict(v=(cur, v), q=line(v) or said((cur, v)))
        if b['tax'] is not None and n > 1: o.update(tax=dict(o['tax'], v=(cur, b['tax'] // n)))   # that of one piece; if it does not come out even, the total counts, see below
        if bare and o.get('tax') and cur not in ('EUR', 'GBP'):   # the tax is the one of the price before: with a lower price it can only be less, with a higher one nobody knows it
            if n * each > was: o.pop('tax')
            else: o['tax'] = dict(o['tax'], most=True)
        for k in ('total', 'fee', 'fees', 'torn', 'memberoff', *(('taxin', 'taxout', 'net') if b['tax'] is not None else ())): o.pop(k, None)
        if not bare and D['cost'](o, self.want, r['member'])['total'] != (cur, b['total']): [o.pop(k, None) for k in ('price', 'member')]; o['total'] = dict(v=(cur, b['total']), q=line(b['total']) or said((cur, b['total'])), whole=True, n=n, parts=b['tax'] is not None)   # its parts do not say how it comes about
        o['at'] = time.time(); source = dict(ref='', title=o['title'][:120], url=o['url'], rendered=True); o['facts'].update({k: self.t.facts.add('offer', o['name'], w, v, q, source, o['at'], self.t.st['rev'], True) for w, v, q, k in D['facts_of'](o) if k in ('total', 'price', 'member', 'tax', 'shipping')}); return True

    def plan(self):
        w = self.want; steps = [x for x in ('look into the orders of the tab you share' if w['orders'] else '', 'compare offers for the %s' % w['thing'], 'compare your member price with the public one' if w['member'] else '', 'prepare the best order, without paying' if w['prepare'] else '') if x]
        self.t.plan = [self.says(cap(s)) for s in steps]; self.t.show('planning', 'Making a plan')

    def ready(self, changes=()):
        """The answer, and after it the order, if one was asked for and an offer fits."""
        t, out = self.t, self.answer(changes); self.want['seen'] = list(dict.fromkeys(o['name'] for o in self.live(self.want)))[:20]   # the shops by name, so that “not from there” can be read
        if self.want['prepare'] and self.deal.get('best') and (stop := self.unsettled(None)): out = out + stop
        elif self.want['prepare'] and self.deal.get('best'):
            self.marked(); did = self.order.prepare(self) if self.order else [dict(text='To order it, open the page of the shop.', facts=[])]
            if self.dearer(): out = self.answer(changes)   # the cart names another price: the offers are told as they stand now
            out = did + out if self.deal.get('paid') else out + did   # an order that was begun comes first
        return self.closed([*self.head, *out])
