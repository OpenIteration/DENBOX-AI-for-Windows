"""The shop of the person, in the one tab that they share, up to an order that is ready for their yes (docs/CHAT_AGENT.md, “Buying”). Shared by all systems. buying.py says when; here is what is done there:
the earlier orders, the member price, the cart, the review, and then either a payment through a joined provider (checkout.ADAPTERS, empty in the app) or the person's own hands on the shop's page.

Each step in the tab goes through the hand of tabshare.py, so through the gate, and what puts something in a cart is asked about by itself. No model takes part: which button is meant is decided by its name, and
if that is not clear nothing is pressed. What the pages say is read by shoppages.py. One yes is for exactly one order."""
import datetime, hashlib, json, pathlib, re, runpy, secrets, time, types, urllib.parse

_of = lambda name: runpy.run_path(str(pathlib.Path(__file__).resolve().with_name(name)))
OWN = _of('orders.py'); S = _of('shoppages.py'); D = S['D']; E = D['E']; said = E['said']
WITHOUT, ON, HALT = 'Go on without it', 'Go on all the same', 'Stop here'
LOOKED, MAY = 'I looked: it did not go through', 'Yes, look there'
THERE, NOTTHERE, THATONE = 'It is there', 'It is not there', 'Yes, that is it'
UNWANTED = 'You did not want that.'
OLD = 600   # seconds after which an offer in the shared tab is read again before anything rests on it
ADD = re.compile(r'^\W*(?:add (?:it |this |item )?to (?:my |your |the |shopping )*(?:cart|basket|bag|trolley)|in den warenkorb|put in (?:cart|basket))\W*$', re.I)
CART = re.compile(r'^\W*(?:(?:go to|view|see|open|show|your|my|shopping|the) )*(?:cart|basket|bag|warenkorb)(?:\W*\d+(?: items?)?)?\W*$', re.I)
REMOVE = re.compile(r'^\W*(?:remove|delete|take out|entfernen|löschen)(?: (?:item|this item|from (?:cart|basket|bag)))?\W*$', re.I)
EMPTY = re.compile(r'\b(?:cart|basket|bag|warenkorb)\b[^.\n]{0,24}\b(?:empty|leer)\b|\b(?:empty|leerer) (?:cart|basket|bag|warenkorb)\b|\bno items in\b', re.I)
QUANTITY = re.compile(r'^\W*(?:(?:select|choose|change|update|edit|item|product|your|the|selected|ausgewählte|gewünschte) )*(?:qty|quantity|menge|anzahl|stückzahl|number of (?:items|pieces|pairs))\b\W*(?:(?:(?:for|of|von|für) )?(?P<x>[^\W\d].{3,200}))?$', re.I)   # x: of what, if the field says it
UPDATE = re.compile(r'^\W*(?:update|refresh|recalculate|aktualisieren|(?:warenkorb|menge|anzahl) aktualisieren)(?: (?:my |your |the |shopping )*(?:cart|basket|bag|quantity|quantities|qty|total))?\W*$', re.I)
FORTH = re.compile(r'^\W*(?:(?:go to|proceed to|continue to|secure|start|review)? ?check ?out|review (?:your |my )?order|zur kasse)\W*$', re.I)
LEADS = types.SimpleNamespace(match=_of('webforms.py')['leads'])   # the buttons that do no more than that, if the tab agrees
SEEK = re.compile(r'\b(?:search|suche|find)\b', re.I)
CONTROL = re.compile(r'\[(\d+) (link|button|text field|tick box|list) "((?:[^"\\]|\\.)*)"([^\]]*)\]')
STEPS = ['Open the page of the shop in your browser. Sign in there if you want your orders and member price looked at.', 'Press the DENBOX button beside the address bar.', 'Press “Share this tab”.']
SMALL = 'I see only this one tab, for 30 minutes at most, and never your passwords, cookies or other tabs. It ends when you press Stop, close the tab or go to another site.'


AFRESH = dict(new='You signed in after you had shared it, and only you know whether this is your account.', unsure='This page does not show whose account it is.', lost='A page of the shop did not load, and sharing ended.', out='The page says that nobody is signed in.', other='The page shows another account than before.')


class Shop:
    """t: the Turn. tabs: Tabs of tabshare.py. C: checkout.py as a dict. orders: its Orders. step: the question about one step, as browse.py asks it: (yes, always, words). gate, stop: of this turn. browse: browse.py as
    a dict. visit(url): opens a page in the person's own browser. adapter(host): a joined provider for a shop, or None. ready(): '' if a browser is set up for sharing, else what to do."""
    def __init__(self, t, tabs, C, orders, step, gate, stop, browse=None, visit=None, adapter=None, ready=lambda: '', clock=time.time, local=False):
        self.led = ''   # the review that stands before the person now, in the ledger
        self.told = None   # (amount, currency, in words) of the total that the person was told in an earlier message
        self.past = {}   # {site: dict(h, numbers)}: the orders that were there before the yes, or None if nobody could look. Marks of their numbers stay in deal['knew'], for the next messages
        self.t, self.tabs, self.C, self.orders, self.step, self.gate, self.stop, self.browse, self.visit, self.ready, self.clock, self.local = t, tabs, C, orders, step, gate, stop, browse, visit, ready, clock, local
        self.adapter = adapter or (lambda host: next((a for a in C['ADAPTERS'].values() if a.host == host), None))

    deal = property(lambda s: s.t.st['deal'])
    task = property(lambda s: s.deal.setdefault('task', hashlib.sha256(('%s %s' % (time.time_ns(), id(s))).encode()).hexdigest()[:20]))   # one wish is one task, over several messages; a new wish has to be shared for again

    # ---- the tab
    def on(self): return self.tabs.view(self.task, 0)['state'] == 'on'
    def host(self): return self.tabs.view(self.task, 0)['site']

    def ask(self, kind, **shown):
        """A question in the language of the person. Returns the choice as this file knows it."""
        if not self.t.st.get('de'): return self.t.ask(kind, **shown)
        x = lambda v: OWN['german'](v) if isinstance(v, str) else [x(w) for w in v]; new = {k: x(v) if k in ('title', 'note', 'steps', 'small', 'choices', 'yes', 'no', 'flags') and v else v for k, v in shown.items()}
        if 'rows' in shown: new['rows'] = [[x(r[0]), *(x(w) if isinstance(w, str) else w for w in r[1:])] for r in shown['rows']]
        if callable(shown.get('again')): new['again'] = lambda: x(shown['again']())
        a = self.t.ask(kind, **new); return next((c for c in shown.get('choices') or () if a == x(c)), a)

    def share(self, title, purpose, site='', address='', orders=False, access='fill'):
        """Asks for a tab and waits until the person has shared one, or goes on without. True: it is shared. orders: the purpose names the list of orders, so it may be looked at.
        access: no more than what comes next needs; where only pages were to be opened, pressing is asked for anew."""
        t = self.t
        def fits(): v = self.tabs.view(self.task, 0); return v['state'] == 'on' and (not site or same(v['site'], site)) and (access == 'open' or v.get('access') != 'open')   # a tab of another shop, or one shared for less, is not the one that is asked for
        if fits(): return True
        try: self.tabs.ask(self.task, purpose, access, 0, site)
        except Exception as e: t.st['open'].append(str(e)); return False
        waiting = lambda: self.tabs.view(self.task, 0)['state'] == 'waiting'; missing = self.ready(); t.show('awaiting', 'Waiting for your tab')
        a = self.ask('tab', title=title, note=missing or purpose, steps=STEPS, small=SMALL, setup=bool(missing), address=address, wait=lambda: not waiting(), choices=[WITHOUT], again=lambda: self.ready() or purpose)
        if fits():
            if orders: self.deal['may'] = self.host()
            t.show('observing', 'Looking at %s' % self.host()); return True
        self.deal.pop('may', None)
        why = '' if self.on() else self.tabs.view(self.task, 0)['why']
        self.tabs.cancel(); t.remark(why or ('You went on without sharing a tab.' if a == WITHOUT else 'No tab was shared.')); return False

    def read(self):
        """The shared page, or None; why not is said in the answer. While a password or card is asked for there, nobody looks."""
        turn = anew = True   # what the person may still be asked for, once each
        while True:
            try: page = self.tabs.read(self.task, 0, self.stop); self.deal['tabread'] = True; return page
            except Exception as e:
                if type(e).__name__ != 'Refused': raise
                code, fault = getattr(e, 'code', ''), getattr(e, 'fault', '')
                if code in ('private', 'suspended') and turn and fault not in ('unsure', 'new'):
                    turn = False
                    if self.ask('formyours', title='Your turn in the shared tab', note=str(e), yes='I am done', no='Go on without it') == 'yes': continue
                elif anew and (code == 'suspended' or fault == 'lost'):   # they did their part, or have none here: only a new yes to this tab helps
                    anew = False; was = self.tabs.view(self.task, 0)
                    if self.share('Share the tab of %s once more, and I go on. %s' % (was['site'], AFRESH.get(fault, AFRESH['new'])), was.get('purpose') or '', was['site'], access=was.get('access') or 'open'): continue
                    return None
                self.t.st['open'].append(str(e)); return None

    def act(self, op, **args):
        """One step in the tab. Returns '' if it was done, else why not, in words for the person. unsure is True then if it may have happened all the same, because only the answer is missing."""
        self.unsure, was = False, self.on(); self.fault = ''
        try: self.tabs.act(op, args, self.task, self.step, self.stop, 0, self.gate, self.browse); return ''
        except Exception as e:
            if type(e).__name__ not in ('Refused', 'Trouble', 'Declined'): raise
            if self.stop.is_set(): raise
            self.unsure = not getattr(e, 'nothing', False) and getattr(e, 'code', '') not in ('no', 'private', 'suspended', 'task', 'none') and type(e).__name__ != 'Declined' and (getattr(e, 'code', '') != 'ended' or bool(getattr(e, 'sent', False)))
            self.fault = getattr(e, 'fault', '')
            if getattr(e, 'sent', None) is not None: self.unsure = bool(e.sent)   # the tab knows whether it went to the browser; what failed then is only the look at the page after it
            elif was and getattr(e, 'code', '') == 'suspended': self.unsure = True
            return UNWANTED if getattr(e, 'code', '') == 'no' or type(e).__name__ == 'Declined' else str(e)

    def open(self, address):
        """An address that DENBOX has read itself, on the site of the tab."""
        h = self.tabs.grant.hand
        if not h or h.gate is not self.gate or h.ask is not self.step: h = self.tabs.hand(self.task, self.step, self.stop, 0, self.gate, self.browse)   # that of an earlier message is not used by act() either, and would forget where the address is from
        self.tabs.grant.hand = h; h.been.add(address); self.went = True; return self.act('open_page', address=address)

    def controls(self):
        """[(number, kind, name)] of the page as the hand sees it now. A control that is switched off is left out."""
        try: words = self.tabs.act('read_page', {}, self.task, self.step, self.stop, 0, self.gate, self.browse)[0]
        except Exception as e:
            if type(e).__name__ not in ('Refused', 'Trouble', 'Declined'): raise
            return []
        return [(m[1], m[2], m[3]) for m in CONTROL.finditer(words) if 'switched off' not in m[4]]

    def press(self, what, kinds=('button', 'link'), op='click', **more):
        """Presses the one control with such a name. Several with the same name are the same thing twice on the page, so the first is taken only if all lead to one place; else nothing is pressed."""
        hits = [c for c in self.controls() if c[1] in kinds and what.match(c[2])]
        if not hits: return 'none'
        if len(hits) > 1 and len({(k, n.casefold()) for _, k, n in hits}) > 1: hits = [c for c in hits if c[1] == 'button'][:1] or hits[:1]
        if len(hits) > 1 and what is ADD: return 'The page has %d buttons “%s”, so I did not choose one.' % (len(hits), hits[0][2])
        return self.act(op, number=hits[0][0], **more)

    # ---- before the search: what only the person's own account shows
    def before(self, buy):
        """Earlier orders and the member price. Returns sentences if it has to stop here, else None."""
        want, t = buy.want, self.t; there = want['prepare'] and not self.C['ADAPTERS']   # the person will pay on the page of the shop, and then the new order has to be told from the others
        why = ', '.join(x for x in ('your earlier orders' if want['orders'] else 'which orders you have there' if there else '', 'your member price' if want['member'] else '', 'the cart' if want['prepare'] else '') if x)
        if not self.share('Share the tab of your shop', 'To look at %s for the %s.' % (why or 'the offer', want['thing']), orders=want['orders'] or there, access='fill' if want['member'] or want['tab'] or want['prepare'] else 'open'):
            if want['orders'] or want['member']: buy.limits.append('Without a shared tab I cannot see your earlier orders or member prices')
            return None
        page = self.read()
        if not page: return None
        if page.get('account'): t.remark(page['account'])
        if want['orders']:
            stop = self.earlier(want, page)
            if stop: return stop
        if want['member'] or want['tab']: self.mine(buy, page)
        return None

    def history(self, page):
        """The list of orders at the shop of the tab, page after page, from `page` on. Returns why there is none, or ''; what was read is in self.past. The tab stays where the list ends."""
        t, host = self.t, self.host(); t.show('observing', 'Looking at your orders'); self.past[host] = None; self.back = page['url']
        if not S['is_orders'](page):
            at = next((a for n, a in page['links'] if S['TO_ORDERS'].match(n)), None)
            if not at: return 'I found no list of your orders on this page'
            why = self.open(at); page = None if why and not self.unsure else self.read()   # opened, but it asks for something first, such as a password: the person can do that
            if not page: return 'I could not open your orders' + (': ' + why.split('. ')[0].rstrip('.') if why else '')
        read, wait, gone, now = [], [], {page['url']}, t.clock()   # wait: links that lead to more orders
        while True:
            names = [n for n, _ in page['links']] + [n for _, _, n in map(control, page['controls'])]; read.append(dict(text=page['text'], more=names, done=[], cut=page.get('cut'), url=page['url'])); wait += [(read[-1], n, a) for n, a in S['onward'](page)]; page = None
            while wait and not page:
                p, n, a = wait.pop(0)
                if a in gone: p['done'].append(n); continue
                if len(read) > 7: break
                gone.add(a); page = None if self.open(a) else self.read()
                if page and S['is_orders'](page) or page and S['NUMBER'].search(page['text']): p['done'].append(n); gone.add(page['url'])
                else: page = None   # it stays among what was not read
            if not page: break
        h = S['orders'](read, now); self.past[host] = None if h['orders'] is None else dict(h=h, numbers=set().union(*(S['numbers'](p['text']) for p in read)))
        if self.past[host]: self.deal.setdefault('knew', {})[host] = [self.C['_mark'](n) for n in self.past[host]['numbers']]   # marks, not the numbers: a later message can still tell a new order from these, if the list cannot be read then
        return 'I could not read your orders: %s' % h['why'] if h['orders'] is None else ''

    def met(self, want):
        """Whether the thing is among the orders that were read at the site of the tab: the answer of checkout.duplicates."""
        past = self.past.get(self.host()); h = past and past['h']; found = [self.C['duplicates'](h, i) for i in items(want)]
        return next((x for k in ('found', 'unknown', 'none') for x in found if x[0] == k))

    def earlier(self, want, page):
        """Whether it was ordered before. Only what was read to its end counts as “no”."""
        t, self.went = self.t, False; why = self.history(page)
        if why: t.st['open'].append(why + ', so I cannot tell whether you have one already'); self.deal['before'], self.deal['notes'] = 'unknown', ['I could not tell whether you have ordered this before. %s.' % why]; return None
        is_, got = self.met(want); self.deal['before'] = is_; self.deal['notes'] = {'found': lambda: [got['words']], 'unknown': lambda: ['I could not tell whether you have ordered this before. ' + got], 'none': list}[is_]()
        if is_ == 'found':
            a = self.ask('question', title=got['words'], choices=[HALT, ON])   # after “go on” (buying.py) this is not asked again, and what was found stays for the card
            if a != ON:
                if self.went: self.open(self.back)   # to where the tab was: “go on” begins there
                return [dict(text='%s I stopped here. Nothing was ordered, paid or put in a cart. Say “go on” if you want another one.' % got['words'], facts=[])]
            t.remark(got['words'] + ' You said to go on.')
        elif is_ == 'none': t.remark(got)
        else: t.st['open'].append(got.rstrip('.'))
        return None

    def known(self, want, hand):
        """Before the card: which orders the shop of this tab has already. A new one can only be told from them, and one of the same thing belongs on the card. Without a yes for that list nobody looks at it."""
        host = self.host()
        if host in self.past or not (hand or want['orders']): return
        if self.deal.get('may') != host:
            if self.ask('question', title='May I look at the list of your orders at %s? Then I can tell the new order from the ones that are there, and say if you have this already.' % host, choices=[MAY, 'No']) != MAY: self.past[host] = None; return
            self.deal['may'] = host
        page, self.went = self.read(), False
        if page: self.history(page)
        if self.went: self.open(self.back)   # to where the tab was

    def notes(self, want):
        """What the lists of the shops say about earlier orders of the same thing, for the card."""
        out = list(self.deal.get('notes') or ())
        if self.past.get(self.host()):
            is_, got = self.met(want)
            if is_ == 'found': out.append(got['words'])
            elif is_ == 'unknown' and (want['orders'] or got.startswith('There is an order of')): out.append('I could not tell whether you have ordered this before. ' + got)
        return list(dict.fromkeys(out))

    def risen(self, q):
        """That the total on the card is higher than what was told before, with both sums, for the card."""
        n, cur, words = self.told or (None, '', ''); return ['The total is higher than I told you before: %s now, and %s then.' % (q.said(q.total), words)] if n is not None and cur == q.currency and q.total > n else []

    def card(self, q, hand):
        """The review with all earlier orders of the same thing on it. If one of them is not settled, the person can say that they have looked and that it did not go through."""
        for _ in range(9):
            try: self.orders.sure(q); return self.orders.card(q, hand, self.risen(q) + self.notes(self.deal['want']))
            except Exception as e:
                if type(e).__name__ == 'Doubt':   # the record itself is not whole
                    if self.ask('question', title='%s Look at your orders at %s, and at your bank.' % (e, self.deal.get('name') or self.host()), choices=[HALT, LOOKED]) != LOOKED: raise
                    self.orders.settle(q, 'button:' + secrets.token_hex(12)); continue
                if type(e).__name__ != 'Unsettled' or self.ask('question', title='%s Look at your orders at %s, or at your bank.' % (e, e.row.get('host') or 'the shop'), choices=[HALT, LOOKED]) != LOOKED: raise
                self.orders.release(e.name, self.clock())
        raise self.C['No']('There are too many open orders of the same thing.')

    def mine(self, buy, page):
        """The page of the thing in the shared shop, with the price that this account gets."""
        want, t = buy.want, self.t; t.show('observing', 'Looking at your price at %s' % self.host())
        def offer(p):
            o = D['read'](t.cleaned(p['text'])[0], p['title'], want, buy.now, p['host'], p['url']); return o['matches'] and any(k in o for k in ('price', 'member', 'total'))
        def link(p): return next((a for n, a in p['links'] if S['fits'](n, want) and (not (cs := D['colours'](n)) or not want['colour'] or want['colour'] in cs)), None)
        if getattr(self, 'back', ''):   # it is on the orders now
            if self.open(self.back): return
            page = self.read()
        if page and not offer(page):
            at = link(page)
            if not at:
                field = next((c for c in self.controls() if c[1] == 'text field' and SEEK.search(c[2])), None)
                if field and not self.act('type_text', number=field[0], text=want['thing']):
                    field = next((c for c in self.controls() if c[1] == 'text field' and SEEK.search(c[2])), None)
                    if field and not self.act('press_enter', number=field[0]): page = self.read(); at = page and (None if offer(page) else link(page))
            if at: page = None if self.open(at) else self.read()
        if page and offer(page): buy.taken(page, member=True)
        else: t.st['open'].append('I did not find the %s in the shared tab' % want['thing'])

    # ---- the order
    def prepare(self, buy):
        """The best offer goes into the cart of its shop and is shown as it would be paid. Returns sentences."""
        t, want, moved = self.t, buy.want, []; told = lambda x: [*moved, dict(text=x, facts=[])]
        for _ in range(4):
            best = self.best(buy)
            if not best: return told('The offer that I showed you does not fit any more, so I prepared nothing.')
            h = getattr(buy, 'heard', None) or {}; h = h if h.get('count', 1) == want.get('count', 1) else {}; self.told = h.get('sums', {}).get(self.deal.get('pick') or h.get('best')) or h.get('sums', {}).get(h.get('best'))
            o = best['offer']; host = urllib.parse.urlsplit(o['url']).netloc; hand = self.adapter(host) is None
            if not self.share('Share the tab of %s, and I prepare the order' % o['name'], 'To put the %s in your cart at %s, %sand show you the order. I do not pay.' % (want['thing'], o['name'], 'look which orders you have there ' if hand or want['orders'] else ''), host.casefold(), o['url'], orders=hand or want['orders']):
                return told('I did not prepare the order, because the tab of %s is not shared.' % o['name'])
            if not (more := self.anew(buy)): break
            moved += [m for m in more if m['text']]
        if hand and not self.C['at'](o['url'], self.local): return told('The page of %s is not a safe address, so I did not prepare an order there.' % o['name'])
        self.known(want, hand)
        cart = self.deal.get('cart'); self.asked = None
        if cart and cart.get('mine') and cart.get('url') != o['url'] and cart.get('host') and not same(cart['host'], self.host()): moved.append(dict(text='The %s one is still in your cart at %s.' % (cart.get('colour') or 'first', cart['shop']), facts=[]))
        if cart and cart.get('url') == o['url'] and not cart.get('maybe') and self.incart(want, o['url']) is False:   # somebody has taken it out since: it goes in anew
            gone = 'the %s went into your cart at %s' % (want['thing'], o['name']); self.deal['did'] = [x for x in self.deal.get('did', ()) if x != gone]; self.deal.pop('cart'); cart = None
        if not cart or cart.get('url') != o['url'] or cart.get('maybe'):
            why = self.fill(buy, o, best)
            if why: return told('I did not prepare the order. ' + why)
        b, why = self.basket(want)
        if why: return told(why)
        return moved + self.review(buy, o, b)

    def best(self, buy):
        """The offer that is ordered: the one that the person chose (buying.py, take), else the best. Only one that fits."""
        rows = [r for r in buy.rows() if r['state'] == 'fits']; pick = self.deal.get('pick'); return next((r for r in rows if not pick or r['offer']['url'] == pick), None)

    def anew(self, buy):
        """Offers that were read in the shared tab more than ten minutes ago are read again. Returns [] if none was that old, else what moved, in words."""
        t, out = self.t, []
        for o in [o for o in buy.live(buy.want) if o.get('private') and self.clock() - o['at'] > OLD]:
            if not same(urllib.parse.urlsplit(o['url']).netloc, self.host()): continue   # it is not the one that is ordered now
            t.show('observing', 'Looking at your price at %s again' % self.host()); why = self.open(o['url']); page = None if why else self.read(); was = D['cost'](o, buy.want, True)['total']
            n = page and buy.taken(page, member=True, want=dict(buy.want, colour=o.get('for', buy.want['colour'])))
            if not n or n['url'] != o['url'] or n['matches'] is not True: o['gone'] = True; out.append(dict(text='%s no longer shows this offer.' % o['name'], facts=[])); continue
            now_ = D['cost'](n, buy.want, True)['total']; out.append(dict(text='%s went %s by %s, to %s.' % (n['name'], 'up' if now_[1] > was[1] else 'down', said((was[0], abs(now_[1] - was[1]))), said(now_)) if was and now_ and was[0] == now_[0] and was[1] != now_[1] else '', facts=[]))
        return out

    def fill(self, buy, o, best):
        """Puts it in the cart. Returns why not, or ''."""
        t, want = self.t, buy.want; t.show('executing', 'Preparing the order'); cart, what = self.deal.get('cart') or {}, 'the %s went into your cart at %s' % (want['thing'], o['name'])
        new = dict(shop=o['name'], url=o['url'], host=self.host(), colour=want['colour']); perhaps = 'the %s may be in your cart at %s' % (want['thing'], o['name'])
        if cart.get('maybe') and cart['url'] == o['url']:   # an earlier press whose answer was lost: the cart is looked at before anything is added
            there = self.incart(want, o['url'])
            if there is None: there = {THERE: True, NOTTHERE: False}.get(self.ask('question', title='I pressed “Add to cart” before and could not see what came of it, and I cannot see the cart now. Is the %s in your cart at %s already?' % (want['thing'], o['name']), choices=[THERE, NOTTHERE]))
            if there is None: return 'I do not know whether the %s is in your cart at %s already, so I did not add it again.' % (want['thing'], o['name'])
            did = self.deal.setdefault('did', []); did[:] = [x for x in did if x != perhaps]; self.deal.pop('cart')
            if there: did.append(what); self.deal['cart'] = dict(new, mine=True); return ''
        elif cart.get('mine') and cart.get('host') and same(cart['host'], self.host()):
            if why := self.out(cart, want, o['name']): return why
        page = self.read(); at = page and next((a for n, a in page['links'] if CART.match(n)), None)
        if at and not self.open(at) and (page := self.read()):   # what is in the cart already is the person's: the same thing is not put in twice, and nothing is mixed with other things
            held = S['basket'](t.cleaned(page['text'])[0], t.clock(), want, page['host'])['lines']; other = [l[0] for l in held if not S['fits'](l[0], want)]
            if other: return 'Something else is in your cart at %s already: “%s”. Take it out or order it first, so that I do not mix the two.' % (o['name'], other[0][:80])
            if held: self.deal['cart'] = dict(new, mine=False); return ''
        if not page or page['url'].split('?')[0].rstrip('/') != o['url'].split('?')[0].rstrip('/'):
            if why := self.open(o['url']): return why
            page = self.read()
        if not page: return 'The page of the shop could not be read.'
        now = D['read'](t.cleaned(page['text'])[0], page['title'], want, buy.now, page['host'], page['url'], page)
        if now['matches'] is not True: return 'The page in your tab does not show the same thing any more.'
        if odd := self.other(buy, o, best, now, D['packs'](t.cleaned(page['text'])[0])): return 'In your tab it is another offer: %s.' % '; '.join(odd)
        if self.has(want): self.deal['cart'] = dict(new, mine=False); return ''   # it was in the cart before
        if want.get('count', 1) > 1 and (why := self.number(want)): return why
        why = self.press(ADD, ('button',))
        if why == 'none': return 'I found no button that puts it in the cart.'
        if why and self.unsure:   # only the answer is missing: the cart says whether it is in there
            there = self.incart(want)
            if there is False: return 'I pressed “Add to cart” at %s, but it is not in your cart. %s' % (o['name'], why)
            if there is None: self.deal['cart'] = dict(new, mine=False, maybe=True); self.deal.setdefault('did', []).append(perhaps); return 'I pressed “Add to cart” at %s, and I could not see what came of it, so %s. Say “order it”, and I look into the cart before I add anything.' % (o['name'], perhaps)
        elif why: return why
        self.deal['cart'] = dict(new, mine=True); self.deal.setdefault('did', []).append(what); return ''

    def other(self, buy, o, best, now, packs):
        """What the page in the tab says now that is not as it was offered, whatever its price is: against the wish, and against the offer where the wish names nothing. What it does not say any more is told on the review."""
        j = D['judged'](now, buy.want, buy.now, best['member']); out = dict(j['no']); v = lambda x, k: (x.get(k) or {}).get('v')
        if 'condition' not in out and v(now, 'condition') == 'not new' and v(o, 'condition') != 'not new': out['condition'] = 'it is not new: “%s”' % now['condition']['q'][:80]
        if 'colour' not in out and v(o, 'colour') and v(now, 'colour') and not set(v(o, 'colour')) & set(v(now, 'colour')): out['colour'] = 'it is %s, not %s' % (v(now, 'colour')[0], v(o, 'colour')[0])
        if 'seller' not in out and v(now, 'right') is False and v(o, 'right') is not False: out['seller'] = 'the seller is not authorized: “%s”' % now['right']['q'][:80]
        if 'seller' not in out and v(o, 'seller') and v(now, 'seller') and v(o, 'seller').casefold() != v(now, 'seller').casefold(): out['seller'] = 'it is sold by %s, not by %s' % (v(now, 'seller'), v(o, 'seller'))
        many = lambda x, title: (packs_ := sorted({m[1] or m[2] for m in D['PACK'].finditer(title)})) and packs_
        if o.get('packs') is not None and (packs != o['packs'] or many(now, now['title']) != many(o, o['title']) or D['variants'](now['title']) != D['variants'](o['title'])): out['amount'] = 'it says “%s” now' % ('; '.join(x for x in packs if x not in o['packs']) or now['title'])[:80]
        was = D['judged'](o, buy.want, buy.now, best['member']); new = [x for x in j['open'] if x not in was['open'] and not x.startswith(('not known yet: ', 'when it '))]
        if both := [x for x in new if x.startswith('the page says both ')]: out.setdefault('both', both[0])
        if not out: notes = self.deal.setdefault('notes', []); notes += [x for x in dict.fromkeys(buy.says(l) for l in ['In your tab, %s.' % x for x in new if x != 'the page does not say that it is new'] + ['The page of the shop does not say that it is new.'] * (j['unsaid'] or 'the page does not say that it is new' in new)) if x not in notes]
        return list(out.values())

    def cartpage(self, address=''):
        """The page with the cart, by a link of the page that is open or of `address`, or None."""
        for first in dict.fromkeys(('', address)):
            if first and self.open(first): return None
            page = self.read(); at = page and next((a for n, a in page['links'] if CART.match(n)), None)
            if at: return None if self.open(at) else self.read()
        return None

    def incart(self, want, address=''):
        """Whether the thing is in the cart: True, False, or None if the cart could not be seen or says neither."""
        page = self.cartpage(address)
        if not page: return None
        text = self.t.cleaned(page['text'])[0]; lines = S['basket'](text, self.t.clock(), want, page['host'])['lines']
        return True if any(S['fits'](l[0], want) for l in lines) else False if lines or EMPTY.search(text) else None

    def out(self, cart, want, shop):
        """The thing of the wish as it was before, which DENBOX has put in the cart here, comes out before the other one goes in. That is a press, and it is asked about like every press. Returns why nothing goes in, or ''."""
        old = dict(want, colour=cart.get('colour', '')); other = old['colour'] != want['colour']; name = 'the %s one' % (old['colour'] or 'first') if other else 'the one from %s' % cart['shop']; said_ = 'the %s went into your cart at %s' % (want['thing'], cart['shop']); there = self.incart(old, cart['url'])
        if there:
            hits = [c for c in self.controls() if c[1] == 'button' and REMOVE.match(c[2])]; page = self.read(); lines = S['basket'](self.t.cleaned(page['text'])[0], self.t.clock(), old, page['host'])['lines'] if page else ()
            if len(hits) == 1 and len(lines) == 1 and (not self.act('click', number=hits[0][0]) or self.unsure): there = self.incart(old)   # with more in the cart nobody knows which button is for which
        if there is not False: return '%s that I put in your cart%s earlier %s there, so I did not put the one %s beside it. Take it out there, and then say “order it”.' % (name[:1].upper() + name[1:], ' at ' + shop if other else '', 'is still' if there else 'may still be', 'in ' + (want['colour'] or 'the other colour') if other else 'from ' + shop)
        did = self.deal.get('did', []); did.remove(said_) if said_ in did else None; self.deal.pop('cart'); return ''

    def has(self, want):
        """Whether the page says that the thing is in the cart already. Two pairs are not ordered by a second look."""
        return any(re.search(r'\b(?:already |now )?in (?:your|the) (?:cart|basket|bag)\b', n, re.I) for _, _, n in self.controls())

    def number(self, want, cart=''):
        """Writes how many are wanted into the one field for it, if the page has one; else nothing is touched. Whether it helped is read from the cart as the shop shows it afterwards, never from the field. cart: the address of the cart, if this is its page; it is
        opened anew then, because a page also shows a number that its shop does not have. Returns UNWANTED if the person does not want it, else ''."""
        fields = [c[0] for c in self.controls() if c[1] in ('text field', 'list') and (m := QUANTITY.match(c[2])) and (not m['x'] or S['fits'](m['x'], want))]
        if len(fields) != 1: return ''
        why = self.act('type_text', number=fields[0], text=str(want.get('count', 1)))
        if why == UNWANTED or not cart: return why if why == UNWANTED else ''
        if why and not self.unsure: return ''   # nothing was written there
        ups = [c[0] for c in self.controls() if c[1] == 'button' and UPDATE.match(c[2])]
        if len(ups) == 1: why = self.act('click', number=ups[0])
        else: self.read()   # many shops keep it by themselves, and need a moment
        if why == UNWANTED: return why
        self.open(cart); return ''

    def basket(self, want):
        """(what is in the cart as the last page before paying shows it, '') or (None, why it does not go on)."""
        page, b, pressed, counted = None, None, False, not self.deal['cart'].get('mine')   # counted: how many was set, or is not for DENBOX to set, because the person has put it there
        for _ in range(6):
            page = self.read()
            if not page: return None, 'The cart could not be read, so I did not go on.'
            b = S['basket'](self.t.cleaned(page['text'])[0], self.t.clock(), want, page['host']); self.asked = dict(b, text=page['text'], url=page['url']) if b['total'] is not None else self.asked; names = [n for _, _, n in map(control, page['controls'])]
            if not counted and len(b['lines']) == 1 and S['fits'](b['lines'][0][0], want) and b['lines'][0][1] != want.get('count', 1) and (at := next((a for n, a in page['links'] if CART.match(n)), None)):
                counted = True; why = self.number(want, at)
                if why: return None, 'I put it in the cart and did not go on. ' + why
                continue
            if not b['open'] or any(S['PAYS'].match(n) for n in names): break   # as far as DENBOX goes
            hop = next((a for n, a in page['links'] if FORTH.match(n)), None) if b['lines'] and b['total'] is not None else next((a for n, a in page['links'] if CART.match(n) and a != page['url']), None)
            if not hop and pressed: return None, 'It is in your cart. I pressed the button that leads on, and the page after it is not one where I can read the order. Look at it in your tab.'
            pressed = not hop; why = self.open(hop) if hop else self.press(LEADS, ('button',), 'checkout', things=[l[0] for l in b['lines'] if S['fits'](l[0], want)]) if b['lines'] else 'none'   # after either the page is read again before anything else
            if why == 'none': break
            if why and self.fault != 'unsure': return None, ('I put it in the cart and did not go on. ' if self.deal['cart'].get('mine') else 'It is in your cart, and I did not go on. ') + why   # the last page of a shop often shows no name: read() asks for the tab once more
        self.deal['cart'].update(at=page['url'])
        if wrong := S['right'](b, want, self.t.clock()): return None, 'I did not go on with the cart. %s. Look at it in your tab.' % '. '.join(wrong)
        if b['open']: return None, 'It is in your cart, but the page does not say %s. So I cannot show you an exact order to say yes to. Look at it in your tab.' % ' or '.join(b['open'][:4])
        return b, ''

    def quote(self, o, b, want):
        """The order as the page of the shop shows it, in the exact form that a yes is for."""
        host = self.C['at'](self.deal['cart']['at'], self.local); name = o['name']
        mark = hashlib.sha256(json.dumps([self.task, host, [l[:2] for l in b['lines']], *([self.deal['more']] if self.deal.get('more') else [])]).encode()).hexdigest()[:12]
        return self.C['Quote'](order='cart-' + mark, merchant=name, host=host, recipient=name, lines=b['lines'], currency=b['currency'], tax=b['tax'], delivery=b['delivery'], tip=0, total=b['total'], handover='Pickup' if b['destination'].startswith('Pickup') else 'Delivery',
                               cancel=b['cancel'] or 'The shop does not say', recurring=b['recurring'], until=self.clock() + 900, method=b['method'], destination=b['destination'], promise=b['promise'], by=b['by'], returns=b['returns'], member=b['member'], extras=b['extras'])

    def agreed(self, q, card, **more):
        """Shows the review, and says whether the button below it was pressed. While it stands there, the ledger has it as awaiting."""
        self.drop(); self.led = card['led'] = self.orders.shown(q, room=getattr(self.t, 'room', None), task=getattr(self.t, 'task', None)); return self.ask('order', **{k: v for k, v in dict(card, **more).items() if k != 'led'}) == 'yes'

    def drop(self): self.orders.drop(self.led); self.led = ''

    def review(self, buy, o, b):
        try: return self._review(buy, o, b)
        finally: self.drop()   # also after Stop: a yes that was not used is none

    def _review(self, buy, o, b):
        t, C, want = self.t, self.C, buy.want; adapter = self.adapter(self.C['at'](self.deal['cart']['at'], self.local)); kind = lambda e: type(e).__name__; told = lambda *x: [dict(text=' '.join(x), facts=[])]
        try:
            if not adapter: return self.hand(buy, o, self.quote(o, b, want))
            c = C['Checkout'](adapter, self.orders, self.task, self.clock); q = c.quote(self.deal['cart']['at']); notes = []
            if (q.currency, q.total) != (b['currency'], b['total']): notes = ['The shop asks for %s now. The page showed %s.' % (q.said(q.total), said((b['currency'], b['total'])))]
            for revision in range(4):
                if bad := S['right'](dict(b, lines=q.lines, extras=q.extras, currency=q.currency, total=q.total, by=q.by), want, buy.now): return told(*notes, 'I did not go on. %s. Nothing was paid.' % '. '.join(bad))
                card = self.card(q, False); t.show('awaiting', 'Waiting for your yes'); self.deal['shown'] = card['digest']; name = '%s|%s' % (q.host, q.order)
                if not self.agreed(q, card, note=' '.join([*notes, card['note']])): c.cancel(); return told(*notes, 'Nothing was paid. Your cart at %s still holds the %s.' % (o['name'], want['thing']))
                try: grant = c.allow(q, q.method, revision, card); t.show('executing', 'Paying once'); self.begun(name, o['name']); row = c.pay(grant, revision)   # noted before it goes out: whatever happens then, the record is asked
                except Exception as e:
                    if kind(e) != 'Changed': raise
                    q, notes = e.quote, ['The offer changed after you looked at it, so your yes does not count any more and nothing was paid.', *e.what] if e.what else [str(e)]; continue
                self.begun(name, o['name']); self.end(); return told(C['told'](row))
            return told('The offer keeps changing. Nothing was paid.')
        except Exception as e:
            if kind(e) not in ('No', 'Changed', 'Unsettled', 'Doubt'): raise
            return told(str(e), 'Your cart at %s holds the %s.' % (o['name'], want['thing']) if self.deal.get('cart') else '')

    def hand(self, buy, o, q):
        """No provider is joined: the person pays on the page of the shop, and DENBOX looks again only when they say that they are done."""
        t, C, want = self.t, self.C, buy.want; told = lambda *x: [dict(text=' '.join(x), facts=[])]; notes, past = [], self.past.get(self.host())
        for _ in range(4):
            card = self.card(q, True); self.deal['shown'] = card['digest']; t.show('awaiting', 'Waiting for your yes')
            if not self.agreed(q, card, hand=True, note=' '.join([*notes, card['note']])): return told(*notes, 'Nothing was ordered. Your cart at %s still holds the %s.' % (o['name'], want['thing']))
            h = C['Handoff'](q, self.orders, self.where, self.page, self.clock, known=past and past['numbers'], whole=bool(past and past['h']['complete']), local=self.local, seen=card['seen'], led=self.led, task=getattr(self.t, 'task', None), room=getattr(self.t, 'room', None))
            if not past and (was := self.deal.get('knew', {}).get(self.host())) is not None: h.known, h.whole = tuple(was), False   # the list was read for an earlier message, and may have grown since
            b, why = self.basket(want)
            if why: return told(why)
            try: v = h.begin(self.quote(o, b, want)); self.begun(h.name, o['name']); break
            except Exception as e:
                if type(e).__name__ != 'Changed': raise
                q, notes = e.quote, ['The offer changed after you looked at it, so your yes does not count any more.', *e.what] if e.what else [str(e)]
        else: return told('The offer keeps changing. Nothing was ordered.')
        while v['state'] in ('yours', 'unclear'):
            if h.maybe and self.ask('question', title='Its page shows order %s over %s. Is that the one that you placed just now?' % h.maybe[:2], choices=[THATONE, 'No, or I am not sure']) == THATONE: v = h.mine(); break
            t.show('awaiting', 'Your turn at %s' % q.host); a = self.ask('formyours', title=v['title'], note=v['says'], yes=v['yes'], no=v['no'] or 'Leave it so')
            if self.stop.is_set(): h.stop(); break
            if a != 'yes':
                if v['state'] == 'unclear': break
                paid = self.ask('question', title='Did you press the button that orders at %s?' % q.host, choices=['No, I did not', 'Yes, or I am not sure']); v = h.stop(unpaid=paid == 'No, I did not'); break
            if self.tabs.view(self.task, 0)['state'] not in ('on', 'suspended'):   # the sign-in or the payment was on another site, and sharing ends there
                self.share('Share the tab of %s again' % q.host, 'To see whether %s has your order over %s. I look only at the page that is open there then.' % (q.host, q.said(q.total)), q.host, access='open')
            v = h.look(done=True)
        self.begun(h.name, o['name']); self.end() if v['state'] == 'confirmed' else None; return told('%s. %s' % (v['title'], v['says']))

    # ---- what the record says about the orders of this chat
    def begun(self, name, shop):
        """An order of this wish is in the record now. deal['paid']: what became of it, in words, or '' if the person said that they did not pay."""
        d = self.deal; d.setdefault('orders', []); d.setdefault('shops', {})[name] = shop   # the record has only the site
        d['orders'] += [name] if name not in d['orders'] else []; w = d.get('want') or {}; d.setdefault('terms', {}).setdefault(name, dict(was=self.told and [self.told[0], self.told[2]], mine=bool((d.get('best') or {}).get('member')), limit=w.get('most') and '%s %s' % (w.get('rule') or 'at most', said(tuple(w['most']))))); row = self.orders.all().get(name) or {}; d['paid'] = self.C['told'](row) if row.get('state') in OWN['OPEN'] + OWN['HAD'] else ''
        if row.get('state') in OWN['HAD']: d.pop('cart', None)   # the shop has taken it out of the cart

    def standing(self):
        """The row of the order that this wish has already, if there is one or nobody knows whether there is one; else None. After a yes to one more only what came later counts."""
        try: all_ = self.orders.all()
        except Exception as e:
            if type(e).__name__ != 'No': raise
            return None   # nothing can be ordered then: the review reads the record too, and stops
        return next((dict(all_[n], shop=self.deal.get('shops', {}).get(n)) for n in reversed(self.deal.get('orders', [])[self.deal.get('more', 0):]) if n in all_ and all_[n]['state'] in OWN['OPEN'] + OWN['HAD'] and not all_[n].get('released')), None)

    def became(self):
        """(what became of the orders of this wish, of those of earlier wishes that are not settled), in words from the record; '' where there is none. “Nothing was ordered” may be said only if both are ''."""
        d = self.deal
        try: all_ = self.orders.all()
        except Exception as e:
            if type(e).__name__ != 'No': raise
            return 'My record of orders cannot be read, so I cannot say whether something was ordered. Look at your orders in the shop, or at your bank.', ''
        if self.orders.gaps() and not any(n in all_ for n in d.get('orders', ())): return 'A part of my record of orders is damaged or missing, so I cannot say whether something was ordered. Look at your orders in the shop, or at your bank.', ''
        rows = [all_[n] for n in d.get('orders', ()) if n in all_]; new = rows[d.get('more', 0):] or rows[-1:]; loose = [r for r in [*rows[:-1], *(all_[n] for n in d.get('earlier', ()) if n in all_)] if r['state'] in OWN['OPEN'] and not r.get('released')]
        return self.C['told'](new[-1]) if new else '', ' '.join('An earlier order: ' + self.C['told'](r) for r in loose)

    def own(self, text, asked, spoken):
        """The answer to a question about an order of the person, from the record, or ''. asked: the model has said that it is one. spoken: of buying.py."""
        try:
            all_ = self.orders.all(); got = spoken(text, all_, self.deal, self.t.clock(), True, asked)
            if got in (None, 'maybe'): got = (OWN['topic'](text), sorted(all_.values(), key=lambda r: r.get('at') or 0), False) if not self.deal.get('want') and OWN['first'](text) else None
        except Exception as e:
            if type(e).__name__ != 'No': raise
            return self.became()[0] if asked or OWN['asks'](text, (), True) or OWN['first'](text) else ''
        if got and not got[1] and self.orders.gaps(): return self.became()[0]
        return OWN['answer'](got[0], text, got[1], self.t.st['de'], got[2]) if got else ''

    def page(self):
        """The page for the look at a confirmation. In a tab, 'private' says that the words are of the person's account; a page with a field for a password, a card or a code is not read at all (Refused)."""
        return dict(self.tabs.read(self.task, 0, self.stop), private=False)

    def where(self):
        """At which site the tab is, and whether something private is asked for there. Brings nothing of the page."""
        v = self.tabs.view(self.task, 0)
        if v['state'] not in ('on', 'suspended'): raise ValueError(v['why'])
        try: return dict(url=self.tabs.read(self.task, 0, self.stop)['url'], private=False)
        except Exception as e:
            if getattr(e, 'code', '') == 'private': return dict(url=self.tabs.grant.origin, private=True)
            raise

    # ---- the end
    def void(self, d):
        """The wish has changed: what was shown for a yes does not count any more."""
        d.pop('shown', None)

    def leave(self, d):
        """What stays behind at the shop, in words, beside what buying.py has noted itself."""
        return []
    def end(self, why=''): self.tabs.stop(self.task)


control = lambda c: (str(c[0]), c[1], c[2])   # of the list that pages.py makes: (number, kind, name, the rest)


def same(a, b): return a.removeprefix('www.') == b.removeprefix('www.')


def items(want):
    """The thing of a wish as checkout.same() wants it, once for each model that is named: the maker before the model and the kind of thing behind it, as far as the person has said them."""
    t = want['thing']; m = next((m for m in D['MODEL'].finditer(t) if D['key'](m[0]) in want['models']), None); words = lambda x: re.findall(r'[^\W\d_][\w-]+', x)
    before, after = words(t[:m.start()]) if m else [], words(re.split(r'\b(?:and|to|for|at|with|from|send|in)\b|[,;(]', t[m.end():])[0])[:3] if m else words(t)
    kind = next((w for w in [*before, *after] if any(k.search(w) for k in KINDS)), after[-1] if after else ''); brand = next((w for w in before if w != kind), '')
    return [dict(model=x, brand=brand, kind=kind, colour=want['colour']) for x in ([m[0]] if m else []) + [x for x in want['models'] if not m or x != D['key'](m[0])]] or [dict(model='', brand=brand, kind=kind, colour=want['colour'])]


KINDS = _of('checkout.py')['KINDS']   # words for the same kind of thing
