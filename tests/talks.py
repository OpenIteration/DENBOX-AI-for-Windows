"""Whole conversations with made-up shops, scores and news, from the message to the answer, written down as a transcript (docs/examples/). tests/test_talks.py runs it, as a program of its own:
    talks.py order|scores <file for the transcript>
Real: the loop of the service with its messages (denbox_service.py), the chats, turnwin.py, buying, orders and scores, the gate, and the window for pages. Made up, on this PC: the search, every page, price, person, order,
result and report, the shared tab (shoptown.Tab) and, in the last part of the order, a provider of payments, which the app does not have. No model runs: this file says which way a message takes, and for news it repeats lines of the pages.
The page of the chat is not part of it: what stands here is what the service sends to it."""
import datetime, functools, json, os, pathlib, platform, re, sys, threading, time, types, unittest, unittest.mock

import macparts   # tests/site has made it known

ROOT, HOME = macparts.HERE.parent, pathlib.Path(os.environ['DENBOX_MAC_TESTS'])
sys.path[:0] = [str(ROOT / 'tests'), str(HOME / 'tests')]
import chattown, shoptown, test_answers, engine, registry, tabwin, turnwin, webfetch
from test_tabwin import Silent

WHAT, OUT = sys.argv[1], pathlib.Path(sys.argv[2]).resolve()
SYSTEM = 'Windows (%s, %s)' % (platform.win32_edition(), platform.version()) if sys.platform == 'win32' else 'a Mac'
WHERE = 'DENBOX’s own unseen browser window' if sys.platform == 'win32' else 'the browser of the Mac app'
ORDER = """# An order from one message

Written by `tests/talks.py` on %s.

**Real:** the service of the app, from the message to the answer; the program that reads offers, compares them, asks and keeps the record of orders; and %s, which drew the pages.
**Made up:** the search, the shops, their prices, the account and the earlier order, all on the same computer. The shared tab was played by the test: the extension in a real browser has tests of its own. For the test it was December 28, 2026; only the day on which the record says that something was paid comes from the real clock. No money exists here.
**No AI model ran.** The test said that the message is about buying; prices are never compared by a model. The page of the chat was not drawn: this is what the service sends to it.

In the app no shop can be paid by DENBOX: the person pays on the shop’s own page, as in the first part. The second part uses a made-up provider of payments that only the tests have.

A " / " stands for a new line.

"""
SCORES = """# Scores and news from ordinary messages

Written by `tests/talks.py` on %s.

**Real:** the service of the app, from the message to the answer; the program that reads scores and dates and writes these answers; and %s, which drew the pages.
**Made up:** the search, every page, every result and every report, all on the same computer, under the names 127.0.0.1 and localhost. For the test it was 4:30 pm on December 30, 2026; “I read this at” comes from the real clock. The teams have the names of real ones, but these games and results do not exist.
**No AI model ran.** For a score DENBOX asks none. For news the test took its place: it picked lines of the pages and repeated them. It also said which way each message takes. So this shows how an answer is built and worded, not how well a model chooses. The page of the chat was not drawn: this is what the service sends to it.

A " / " stands for a new line, and [1] for the number that opens the source.

"""
plain = lambda text: re.sub(r'(?:127\.0\.0\.1|localhost):\d+', '127.0.0.1', ' / '.join(l.strip() for l in str(text).replace('**', '').splitlines() if l.strip()))


class Talks(test_answers.Answers):
    def setUp(self):
        super().setUp()
        self.lines, self.service, self.player, me = [], None, None, self
        self.town = self.make(); self.addCleanup(self.town.close); self.sent = os.environ['DENBOX_TOWN'] = str(self.home / 'window'); os.mkdir(self.sent)
        made = registry.made(); reg = self.reg = made.__enter__(); self.addCleanup(made.__exit__, None, None, None)   # no real browser is seen or changed
        def web(): w = turnwin.PUBLIC['Web']([dict(name='Findwell', ask=lambda q: self.town.find(q), host='findwell.example', general=True)]); w.clean = str; return w
        window = lambda: turnwin.BROWSE['Window'](lambda e: None, test=self.sent, quiet=True)
        def chat(*a, **k): me.chat = c = Chat(*a, web=web, window=window, line=lambda: True, tab=dict(reg=reg, listener=Silent) | me.tabs(), robots=object(), **k); c.turns.local, c.turns.now = True, lambda: me.AT; c.turns.robots = None; return c   # without the rules of sites DENBOX's own list of places for scores is not looked at
        Chat = turnwin.Chat
        def stream(this, messages, limit, think=False, **how):
            if 'schema' not in how:
                if not me.claims: raise AssertionError('a model was asked for an answer')
                yield engine.Step(me.claims, False, 1, 20.0, 5); return
            form = how['schema']; ways = form.get('properties') or {}
            if 'is' not in ways:
                if not me.player: raise AssertionError('a model was asked about a score, a price or an order')
                text = me.player(json.loads(messages[1]['content']), form)
            else: me.asked += 1; text = test_answers.wants(form, me.needs)   # which way the message takes
            yield engine.Step(text, False, 1, 20.0, 5)
        def out(url, *a, **k): raise AssertionError('a request left this computer')
        for thing, name, new in ((turnwin, 'Chat', chat), (test_answers.StandIn, 'stream', stream), (webfetch, 'request', out)):
            p = unittest.mock.patch.object(thing, name, new); p.start(); self.addCleanup(p.stop)
        self.asked, self.claims = 0, ''; self.t = self.talk()

    def tabs(self): return {}
    def part(self, title, text=''): self.lines += ['## ' + title, *([text] if text else [])]
    def say(self, who, text): self.lines.append('**%s:** %s' % (who, plain(text))); print(self.lines[-1], flush=True)

    def answer(self, w):
        """What the person does at a question: (ok, note, the button)."""
        return True, w.get('digest', ''), w.get('yes') or 'Yes, this once'

    def send(self, text, needs, *has, no=(), player=None):
        """One message to its answer. has, no: what the answer has to say, and may not say."""
        self.say('You', text); self.needs, self.player, seen = needs, player, set(); self.kinds = []; self.ask(self.t, text)
        def news(p): w = ((p.get('agent') or {}).get('live') or {}).get('waiting'); return w and w['ask'] not in seen or p.get('rows') and p['rows'][-1][2] is not None
        while True:
            p = self.t.until(news)
            if p.get('rows') and p['rows'][-1][2] is not None: row = p['rows'][-1]; break
            w = p['agent']['live']['waiting']; seen.add(w['ask']); self.kinds.append(w['kind']); shown = [w.get('title')]
            if w.get('sent'): shown.append(w['sent'])
            for k, v in w.get('rows') or w.get('facts') or (): shown.append('%s: %s' % (k, v))
            shown += [*(w.get('steps') or ()), *(w.get('flags') or ()), *(x for x in (w.get('note'), w.get('small')) if x)]; self.say('DENBOX asks', '\n'.join(str(x) for x in shown if x))
            got = self.answer(w)
            if got is None: continue   # it goes on by itself
            ok, note, button = got; self.say('You press', button); self.t.steps += self.t.do(action='agent', op='decide', id=50, ask=w['ask'], ok=ok, note=note)
        chat = json.loads(row[8] or '{}').get('chat') or {}; said = row[2]
        if WHAT == 'scores' and chat.get('clauses'): said = '\n'.join(c['text'] + ''.join(' [%s]' % n for n in c.get('places') or ()) for c in chat['clauses']) + ''.join('\n' + x for x in (*(chat.get('remarks') or ()), *(chat.get('open') or ())))
        self.say('DENBOX', said)
        for x in has: self.assertIn(x, plain(row[2] + '\n' + said))
        for x in no: self.assertNotIn(x, plain(row[2]))
        return row[2]

    def write(self, head): OUT.write_text(head % (SYSTEM, WHERE) + '\n\n'.join(self.lines) + '\n', 'utf-8', newline='\n')


class Order(Talks):
    AT = datetime.datetime(2026, 12, 28, 10)
    make = staticmethod(shoptown.Shops)

    def tabs(self):
        self.town.prices['harbor'] = '$279.00'; self.town.past.insert(0, shoptown.HAD); C = tabwin.DESK['C']
        self.tab = tab = shoptown.Tab(self.town, turnwin.BROWSE, yes=False); self.addCleanup(tab.close); self.till, ask = None, tab.ask
        def asks(*a, **k): r = ask(*a, **k); tab.state = 'waiting'; return r   # until the person shares, the question waits, as with the real extension
        tab.ask = asks; tab.cancel = lambda *a, **k: setattr(tab, 'state', 'none' if tab.state == 'waiting' else tab.state)
        exe = self.home / 'chrome.exe'; exe.write_bytes(b''); registry.told(self.reg, self.reg.HKEY_CURRENT_USER, tabwin.HERE + 'chrome.exe', str(exe))   # a browser that is set up, as far as Windows is told
        self.C = C; return dict(tabs=tab, local=True, adapter=lambda host: self.till, join=lambda *a: None, joined=lambda *a: 'yes', part=lambda *a: None)

    def answer(self, w):
        if w['kind'] == 'chattab' and self.tab.state == 'waiting':
            self.say('You', '(press Share this tab in the extension, on the page of the shop)'); self.tab.w.ask('open', self.tab.browser, url=self.town.base + self.tab.start, allow=['127.0.0.1']); self.tab.state = 'on'; self.chat.tab.changed(); return None
        if 'turn on the checkout page' in w['title']:
            self.say('You', '(place the order on the shop’s own page)'); self.tab.w.ask('open', self.tab.browser, url=self.town.base + 'my/done', allow=['127.0.0.1'])
        if w['kind'] == 'chatask': c = next((c for c in w['choices'] if c.startswith('Go on')), w['choices'][0]); return True, c, c
        return super().answer(w)

    def test_order(self):
        my = self.town.my; self.town.my = lambda p: self.town.posted('/my/order', '') if p == 'done' else my(p); C = self.C
        self.part('You pay on the shop’s own page')
        said = self.send(shoptown.Q, 'buy', 'The shop has your order', 'HB-20455'); record = [r['state'] for r in self.chat.tab.orders().all().values()]   # the record of the app itself: what became of an order stands in its ledger
        self.assertEqual(record, ['captured'], said); self.assertEqual([p for p, _ in self.town.sent], ['/my/add'], 'DENBOX put it into the cart and pressed nothing else'); self.assertEqual(self.kinds.count('chatorder'), 1)
        n, asked = len(self.town.got), self.asked
        self.send('How much did I pay?', 'buy', '$284.60'); self.send('What is my order number?', 'buy', 'HB-20455'); self.assertEqual((len(self.town.got), self.asked), (n, asked), 'the record answered, not a page and no model')
        self.assertEqual(self.tab.state, 'ended'); self.claims = 'I cancelled your order and you got $284.60 back.'   # nothing waits any more, so a model answers, and it claims what nobody did
        self.send('Leave it', 'answer', no=('Nothing was ordered', 'cancelled your order', 'got $284.60 back')); self.claims = ''
        self.part('With a made-up provider of payments: the price rises after the yes', 'A new chat. The earlier order is gone from the page of the shop, and the test’s own provider stands ready.')
        self.t.steps.clear(); self.room = self.t.do(action='new')[0]['current']; self.town.past, self.town.cart = list(shoptown.PAST), 0; self.town.sent.clear(); [os.remove(self.home / f) for f in ('shared-tab/orders.json', 'ledger/ledger.jsonl', 'ledger/ledger.went')]   # all of the record: one part without the others is a gap, and then it asks first
        self.till = shoptown.Till(C, self.town, raises=2); self.send(shoptown.Q, 'buy', '$284.60 to $301.20', 'your yes does not count any more', 'Nothing was paid'); self.assertFalse(self.till.charges)
        self.part('Again, and the price stays'); self.town.price, self.town.tax, self.town.cart, self.till.raises = 26300, 2160, 0, None
        self.t.steps.clear(); self.room = self.t.do(action='new')[0]['current']; self.send(shoptown.Q, 'buy', 'Paid: ', 'SB-0001', '$13.06 less'); self.assertEqual((len(self.till.charges), self.kinds.count('chatorder')), (1, 1))
        self.assertFalse([p for p, _ in self.town.sent if p in ('/my/order', '/my/buy')]); kept = ''.join(f.read_text('utf-8', 'ignore') for f in self.home.rglob('*.json'))
        self.assertFalse(self.holding('Juniper') + self.holding('94499') + [x for x in ('Juniper', '94499', 'Hello, Ada') if x in kept], 'no address and no name was kept')
        self.write(ORDER)


class Press(chattown.Town):
    """Pages by name; the search finds those in `hits`. The second one stands on another site, which is this PC under its other name."""
    def __init__(self): super().__init__(late=100); self.html, self.names, self.hits = {}, {}, []
    def page(self, path): return self.html.get(path) and '<title>%s</title>%s' % (self.names[path], self.html[path])
    def put(self, **pages): self.html, self.names = {k: v for k, (_, v) in pages.items()}, {k: n for k, (n, _) in pages.items()}; self.hits = list(pages)
    def find(self, text): return [(self.names[p], 'about it', (self.base.replace('127.0.0.1', 'localhost') if n else self.base) + p) for n, p in enumerate(self.hits)]


def reader(topic, search, says=''):
    """In the place of a model, for news: the lines about the topic, and for the answer the same words, or `says`."""
    def tell(d, form):
        p = form.get('properties', {})
        if 'things' in p: return json.dumps(dict(things=[dict(about='general', name=topic, lines=[dict(line=int(n), what='status') for n, l in d['lines'].items() if re.search(topic, l, re.I) and len(l) > 25 and not l.startswith('#')][:12])]))
        if 'clauses' in p: return json.dumps(dict(clauses=[dict(text=says or f['quote'], facts=[f['ref']]) for f in d['facts'] if len(f['quote']) > 25][:4], open=[]))
        rev = form['anyOf'][0]['properties']['revision']['const']; return json.dumps(dict(kind='answer', revision=rev) if d.get('done') else dict(kind='search', words=search, revision=rev))
    return tell


game = lambda day, *rows, league='NBA': '<h2>%s scores%s</h2>' % (league, day and ', ' + day) + ''.join('<div>%s</div>' % x for r in rows for x in r)
report = lambda head, when, *text: '<h2>%s</h2><p>%s</p>' % (head, when) + ''.join('<p>%s</p>' % x for x in text)


class Scores(Talks):
    AT = datetime.datetime(2026, 12, 30, 16, 30, tzinfo=datetime.timezone(datetime.timedelta(hours=-8)))
    make = Press

    def test_scores(self):
        put, today = self.town.put, 'December 30, 2026'; live = lambda x, y, at: game(today, ('Boston Celtics', x, 'New York Knicks', y, at))
        self.part('A game that is running'); put(one=('Courtside', live(88, 92, 'Q3 5:21')), two=('Harbor Sports', live(88, 92, '3rd Qtr 5:21'))); self.send('Who’s winning the Knicks game?', 'web', '92 to 88', '3rd quarter')
        self.town.html.update(one=live(99, 97, 'Q4 1:02'), two=live(99, 97, 'Q4 1:02')); self.send('and now?', 'further', '99 to 97', no=('92',))
        self.part('A page without its day'); put(one=('Courtside', game('', ('Boston Celtics', 88, 'New York Knicks', 92, 'Q3 5:21')))); self.send('Who is winning the Knicks game right now?', 'web', 'can be an older game', no=(' lead ',))
        self.part('Two pages that contradict each other'); put(one=('Courtside', live(88, 92, 'Final')), two=('Harbor Sports', live(101, 92, 'Final'))); self.send('What was the final score of the Knicks game?', 'web', 'contradict', no=(' won ',))
        self.part('A question in German'); put(one=('Courtside', game('18.12.2026', ('Bayern 2:0 Werder Bremen', 'Endstand'), league='Bundesliga'))); self.send('Hat Bayern gegen Bremen gewonnen?', 'web', '2 zu 0', '18. Dezember')
        self.part('News, with the day of the report and of the event')
        put(one=('Harbor Post', report('Bridge in Harborview closed after a crash', 'Published December 29, 2026 at 6:10 am UTC', 'The bridge in Harborview was closed on Monday, December 28, after a crash. 3 people were injured.')),
            two=('Town Desk', report('Bridge in Harborview is open again', 'Published December 30, 2026 at 9:00 am UTC', 'The bridge in Harborview was opened again on Wednesday, December 30. After the crash 5 people were injured.')))
        self.send('What’s the latest news about the Harborview bridge?', 'web', 'Harbor Post (yesterday at 06:10 UTC) and Town Desk (today at 09:00 UTC) say opposite things', 'Harbor Post is the older report', 'It happened Monday, December 28', '3 people', '5 people', player=reader('bridge', 'Harborview bridge'))
        self.part('An old report'); put(one=('Ferry Office', report('Seaford ferry stopped', 'Published 4 June 2025', 'The Seaford ferry was stopped after a fire in the engine room.'))); self.send('Is the Seaford ferry running?', 'web', 'June 4, 2025', 'nothing newer', player=reader('ferry', 'Seaford ferry'))
        self.part('A sentence that no page carries', 'Here the test answered in the place of the model: “The Seaford ferry sank with 400 people on board.” The page is the same as before.')
        self.send('Is the Seaford ferry still out of service?', 'web', no=('400',), player=reader('ferry', 'Seaford ferry', 'The Seaford ferry sank with 400 people on board.'))
        self.write(SCORES)


if __name__ == '__main__':
    done = unittest.TextTestRunner().run(dict(order=Order('test_order'), scores=Scores('test_scores'))[WHAT])
    print('TALKS ' + ('PASS' if done.wasSuccessful() and OUT.is_file() else 'FAIL')); sys.exit(not done.wasSuccessful())
