"""Messages that need something current (service/turnwin.py, docs/CHAT_AGENT.md), through the real loop of the service, a real database and the modules of the Mac app. The model, the weather service and
the other sites are made up here; nothing goes online. What a real model does with it, and the window for pages (host/PagesWindow.cs), are tried where they run."""
import contextlib, datetime, functools, hashlib, io, json, os, pathlib, re, runpy, sqlite3, subprocess, sys, tempfile, threading, time, types, unittest, unittest.mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / 'service'), str(ROOT / 'tests')]
import test_answers
import answers, cards, contract, denbox_service, engine, flight, folder, macparts, offline, orders, registry, tabwin, turnwin, webfetch
from test_answers import StandIn
from test_tabwin import Silent

COPIES = runpy.run_path(str(ROOT / 'tools' / 'copies.py'))   # which files are byte for byte those of the Mac app. A fault in one is mended there first and then copied
TOWN = 'how is the weather in san mateo'
CARD = '4111 1111 1111 1111'   # the number that card companies publish for tests


def service(got):
    """The weather service: two towns, always the same sky."""
    day = [str(datetime.date.today() + datetime.timedelta(k)) for k in range(9)]
    def get(url):
        got.append(url)
        if 'geocoding' in url: return dict(results=[dict(name=n, admin1='California', country='United States', country_code='US', timezone='America/Los_Angeles', population=9999, latitude=1., longitude=2.) for n in ('San Mateo', 'Oakland') if n.casefold().replace(' ', '+') in url.casefold()])
        return dict(current=dict(time=day[0] + 'T21:45', temperature_2m=50.2, apparent_temperature=45.4, relative_humidity_2m=77, weather_code=3, wind_speed_10m=7.3, wind_gusts_10m=8),
                    daily=dict(time=day, weather_code=[63] * 9, temperature_2m_max=[58] * 9, temperature_2m_min=[49] * 9, precipitation_probability_max=[90] * 9))
    return get


class Chat(test_answers.Answers):
    """Only the tests of this class run here, see the end."""
    def setUp(self):
        super().setUp()
        StandIn.needs, StandIn.first = 'web', []; self.addCleanup(setattr, StandIn, 'needs', 'answer')
        self.got, self.line = [], True; made = registry.made(); self.reg = reg = made.__enter__(); self.addCleanup(made.__exit__, None, None, None)   # no real browser is seen or changed by these tests
        for thing, name, new in ((webfetch, 'asked', lambda page: service(self.got)), (turnwin, 'Chat', functools.partial(turnwin.Chat, line=lambda: self.line, tab=dict(reg=reg, listener=Silent)))):
            p = unittest.mock.patch.object(thing, name, new); p.start(); self.addCleanup(p.stop)
        self.addCleanup(lambda: setattr(flight, 'meter', None))

    # ---- what a person does
    def waits(self, t):
        """The next question of the agent that waits in the message."""
        return t.until(lambda p: (p.get('agent') or {}).get('live') and p['agent']['live']['waiting'])['agent']['live']['waiting']
    def decide(self, t, w, ok=True, **more): t.steps += t.do(action='agent', op='decide', id=50, ask=w['ask'], ok=ok, **more)
    def look(self, t, q, ok=True): self.ask(t, q); w = self.waits(t); self.decide(t, w, ok); return w, t.done()

    # ---- the chat that was wrong
    def test_the_weather_is_looked_up_after_one_yes(self):
        t = self.talk(); w, row = self.look(t, TOWN)
        self.assertEqual((w['kind'], w['sent']), ('chatweb', 'san mateo')); self.assertIn('Open-Meteo', w['note'])
        self.assertTrue(row[2].startswith('**San Mateo, California, United States**: **50 °F** and overcast'), row[2])
        stats = json.loads(row[8]); self.assertEqual((stats['mode'], stats['state']), ('Chat', 'done')); self.assertTrue(stats['chat']['clauses'][0]['places'])
        self.assertEqual(len(StandIn.asked), 0, 'the model wrote no answer: every figure is one of the service')
        self.assertEqual(self.saved('response')[-1][0], row[2])

    def test_you_check_means_the_question_before(self):
        t = self.talk(); w, _ = self.look(t, TOWN, ok=False); self.assertEqual(self.got, [])
        w, row = self.look(t, 'u check'); self.assertEqual(w['sent'], 'san mateo'); self.assertIn('50 °F', row[2])

    def says(self, text): return unittest.mock.patch.object(StandIn, 'words', lambda this, q, ms, limit, think: iter([engine.Step(text, False, 1, 20.0, 5)]))

    def test_an_answer_that_says_it_looked(self):
        """Where nobody may look, the sentence goes and the answer says so. Elsewhere it is then really looked up (test_beforelookup.py)."""
        t = self.talk(); self.room = t.do(action='new', temp=True)[0]['current']
        with self.says('I searched the web for it. Volvo belongs to Geely.'): self.ask(t, 'Is the pharmacy still open?'); row = t.done()
        self.assertNotIn('I searched', row[2]); self.assertIn('Volvo belongs to Geely.', row[2]); self.assertIn('Nothing was looked up', row[2]); self.assertEqual(self.got, [])

    def test_an_order_in_a_temporary_chat(self):
        t = self.talk(); self.room = t.do(action='new', temp=True)[0]['current']; self.ask(t, 'How much did I pay for my order?'); row = t.done()
        self.assertIn('Nothing from your orders is used in a temporary chat', row[2]); self.assertEqual((StandIn.first, StandIn.asked), ([], []))

    def test_what_a_model_says_of_an_order_is_not_believed(self):
        kept = dict(deal=dict(orders=['n'], want=turnwin.TURN['DEAL']['wanted']('Buy a new black Sony WH-1000XM5 for under $300', datetime.datetime.now()), shops={}), refs={}, facts={}, said=[])
        with unittest.mock.patch.object(turnwin.ROOM['Turns'], 'states', lambda this, room, slot=None, most=2: [kept]), self.says('Your order went through and you paid $284.60. Ships are nice.'):
            t = self.talk(); self.ask(t, "Don't go online. Write about ships."); row = t.done()
        self.assertNotIn('284.60', row[2]); self.assertIn('only my record says', row[2]); self.assertIn('Ships are nice.', row[2])

    def test_no_means_nothing_is_sent(self):
        t = self.talk(); _, row = self.look(t, TOWN, ok=False)
        self.assertEqual(self.got, []); self.assertNotIn('°', row[2])

    def test_a_plain_message_is_answered_at_once(self):
        t = self.talk(); self.ask(t, 'write a poem about ships'); row = t.done()
        self.assertEqual((StandIn.first, self.got), ([], [])); self.assertIn('You said', row[2])

    def test_what_the_model_calls_plain_is_answered(self):
        StandIn.needs = 'answer'; t = self.talk(); self.ask(t, 'Is the pharmacy still open?'); row = t.done()
        self.assertEqual((len(StandIn.first), len(StandIn.asked), self.got), (1, 1, [])); self.assertIn('You said', row[2])

    def test_a_sum_is_worked_out(self):
        """The calculator and the clock of this PC answer, no model does, also when the message is answered again. What only looks like a sum goes to the model."""
        t = self.talk()
        for q, says in (('What is 1234 * 5678?', '7,006,652'), ('calculate 0.1 + 0.2', '0.3'), ('Convert 72 °F to Celsius', '22.2'), ('Wie viel sind 3,5 mal 2,25?', '7,875'), ('calculate 10 / 0', 'zero')):
            t.do(action='ask', q=q, room=self.room, files=[]); self.assertIn(says, self.saved('response')[-1][0], q)
        self.assertEqual((StandIn.first, StandIn.asked, self.got), ([], [], [])); self.ask(t, 'What is 9/11?'); row = t.done(); self.assertIn('You said', row[2])
        StandIn.asked.clear(); self.ask(t, 'What is 7 * 8?', replace=row[0], edit=True); self.assertIn('56', t.done()[2]); self.assertEqual(StandIn.asked, [])

    def test_do_not_go_online(self):
        t = self.talk(); self.ask(t, "Don't go online. How is the weather in Oakland?"); row = t.done()
        self.assertEqual((self.got, StandIn.first, StandIn.asked), ([], [], [])); self.assertIn('I do not know the weather there', row[2])

    def test_no_internet_is_a_heads_up(self):
        self.line = False; t = self.talk(); self.ask(t, TOWN); w = self.waits(t); self.decide(t, w)
        w = t.until(lambda p: (p.get('agent') or {}).get('live') and (p['agent']['live']['waiting'] or {}).get('ask', w['ask']) != w['ask'])['agent']['live']['waiting']
        self.assertIn('There is no internet connection', w['title']); self.decide(t, w, ok=False); row = t.done()
        self.assertEqual(self.got, [])
        for word in ('Error', 'Traceback', 'Errno', 'failed'): self.assertNotIn(word, row[2])
        # The page offers to look it up when there is a connection again, with the exact words, and first of all the switch for that
        o = t.until(lambda p: (p.get('engine') or {}).get('later'))['engine']['later']; self.assertEqual((o['turn'], o['state'], o['allowed']), (row[0], 'ask', False)); self.assertIn('san mateo', o['question']); self.assertEqual(self.got, [])

    def test_only_an_answer_without_a_connection_is_offered_for_later(self):
        run = lambda *left: dict(task=TOWN, stats=dict(chat=dict(open=list(left)))); unseen = turnwin.unseen
        text = (ROOT / 'service/turn.py').read_text('utf-8'); self.assertEqual(len(turnwin.OFFLINE), 4)
        for left in turnwin.OFFLINE: self.assertEqual(unseen(run('for which town', left), 'partly'), TOWN); begins, why = left.split(': '); self.assertIn("'%s'" % why, text); self.assertRegex(text, r"append\(self\.say\(.*'%s: '.*\) \+ \(" % begins)
        for r, state in ((run('Nothing was looked up, as you wished'), 'partly'), (run(), 'done'), (dict(task=TOWN), 'done'), (run(*turnwin.OFFLINE), 'stopped')): self.assertEqual(unseen(r, state), '')

    def test_flight_mode(self):
        flight.turn(on=True); t = self.talk(); self.ask(t, TOWN)
        page = t.until(lambda p: p.get('rows') and p['rows'][-1][2] or (p.get('agent') or {}).get('live') and p['agent']['live']['waiting'])
        if 'agent' in page: self.decide(t, page['agent']['live']['waiting'], ok=False); t.done()
        self.assertEqual(self.got, [])

    # ---- one thing at a time, and Stop
    def test_stop(self):
        t = self.talk(); self.ask(t, TOWN); self.waits(t); t.steps += t.do(action='stop'); row = t.done()
        self.assertEqual((json.loads(row[8])['state'], self.got), ('stopped', []))
        self.ask(t, 'hello'); self.assertIn('You said hello', t.done()[2])

    def test_another_message_stays_in_the_box_until_it_is_over(self):
        t = self.talk(); self.ask(t, TOWN); w = self.waits(t)
        page = t.do(action='ask', q='and hello', room=self.room, files=[]); self.assertEqual(page[0]['keep'], 'and hello')   # the page keeps it, and sends it when this is over
        self.decide(t, w); t.done()
        self.assertIn('50 °F', self.saved('response')[0][0])

    def test_the_end_in_the_middle(self):
        t = self.talk(); self.ask(t, TOWN); self.waits(t); t.end()
        t = self.talk(); row = t.do(action='load')[0]['rows'][-1]
        self.assertTrue(row[2]); self.assertNotIn('°', row[2]); self.assertEqual(self.got, [])

    def test_sleep_in_the_middle(self):
        t = self.talk(); self.ask(t, TOWN); self.waits(t); t.do(action='sleep'); row = t.do(action='load')[0]['rows'][-1]
        self.assertTrue(row[2]); self.assertEqual(self.got, [])

    def test_a_deleted_chat_ends_it(self):
        t = self.talk(); self.ask(t, TOWN); self.waits(t); t.do(action='deleteMessage', id=t.do(action='load')[0]['rows'][-1][0])
        self.until(lambda: t.do(action='opened') and True); self.assertEqual(self.got, [])

    def test_a_temporary_chat_is_not_looked_up(self):
        t = self.talk(); self.room = t.do(action='new', temp=True)[0]['current']; self.ask(t, TOWN); row = t.done()
        self.assertEqual((self.got, StandIn.first), ([], [])); self.assertNotIn('°', row[2])

    # ---- the model
    def test_going_round_in_circles_ends(self):
        with unittest.mock.patch.object(StandIn, 'words', lambda this, q, ms, limit, think: (engine.Step('I can look that up for you now. ', False, n, 20.0, 5) for n in range(5000) if not this.halt.is_set())):
            t = self.talk(); self.ask(t, 'write about ships'); row = t.done()
        self.assertLess(len(row[2]), 900); self.assertLessEqual(row[2].count('I can look that up'), 3)

    def test_it_does_not_say_that_it_made_something(self):
        with unittest.mock.patch.object(StandIn, 'words', lambda this, q, ms, limit, think: iter([engine.Step('I wrote the report and saved it to your desktop.', False, 1, 20.0, 5)])):
            t = self.talk(); self.ask(t, 'write about ships'); row = t.done()
        self.assertIn('No file or app was made', row[2])

    def test_what_is_asked_first_fits_into_a_small_conversation(self):
        t = self.talk(); self.ask(t, 'Is the pharmacy on Hill Road still open today?'); t.done()
        self.assertGreater(len(StandIn.first), 1)
        for messages in StandIn.first: self.assertLess(sum(answers.attach.tokens(m['content']) for m in messages), 2600)

    # ---- the Secure Folder in Preferences
    def test_the_page_asks_whether_the_folder_is_still_open(self):
        ask = lambda t, **x: next(p['dev'] for p in t.do(action='health', op='folder', id=9, **x) if 'dev' in p)['ok']
        t = self.talk(); self.assertEqual(ask(t, do='still'), dict(state='off', left=0))
        with unittest.mock.patch.object(folder.Folder, 'exists', True): self.assertEqual(ask(t, do='still')['state'], 'closed')
        with unittest.mock.patch.multiple(folder.Folder, exists=True, held=(b'', 0), opened=True, left=12.5, create=True): self.assertEqual(ask(t, do='still'), dict(state='open', left=12.5))

    # ---- what stays out
    def says_a_card(self, writing):
        """A message, what stands in the box and a draft, all with the test number. Then what of it can be found on the disk, in everything that the model was asked, also before its answer, and in what the service wrote for its log."""
        StandIn.asked.clear(); StandIn.first.clear(); log, number = io.StringIO(), writing(CARD)
        with contextlib.redirect_stderr(log):
            t = self.talk(); pages = t.do(action='ask', q='My card is ' + number + ' ok', room=self.room, files=[]); t.done()
            t.do(action='typing', id=self.room, text='again ' + number); t.do(action='draft', id=self.room, text='and ' + number); t.end()
        return pages, cards.kept(self.home), cards.found(json.dumps(StandIn.first + StandIn.asked)), cards.found(log.getvalue())

    def test_a_card_number_is_never_kept(self):
        for name, writing in cards.WRITINGS.items():
            with self.subTest(name): pages, *got = self.says_a_card(writing); self.assertTrue(any('notice' in p for p in pages)); self.assertEqual(got, [{}, [], []])

    def test_a_card_number_that_is_kept_is_found(self):
        """The test above, with an app that keeps the number on purpose."""
        with unittest.mock.patch.object(folder, 'out', lambda text: (text, [])):   # nothing is left out of a message
            for name, writing in cards.WRITINGS.items():
                with self.subTest(name): _, disk, asked, _ = self.says_a_card(writing); self.assertTrue(any(n.startswith('history.db') for n in disk), disk); self.assertTrue(asked)

    def test_a_card_number_that_is_kept_in_another_writing_is_found(self):
        """The same with an app that leaves it out of the message and writes it somewhere else."""
        real, made = folder.out, denbox_service.Service
        def service(*a): self.service = made(*a); return self.service
        p = unittest.mock.patch.object(denbox_service, 'Service', service); p.start(); self.addCleanup(p.stop)
        ways = {'two fields': lambda n: json.dumps(dict(card=n[:8], more=n[8:])), 'four fields with numbers in their names': lambda n: json.dumps({'part%d' % k: n[4 * k:4 * k + 4] for k in range(4)}), 'JSON': lambda n: json.dumps(dict(at=1798764111.25, card=n)),
                'a number in JSON': lambda n: json.dumps(dict(card=int(n))), 'behind a point': lambda n: '1.' + n, 'between letters of a mark': lambda n: 'abc' + n + 'def', 'another card': lambda n: '4012888888881881', 'its last half': lambda n: n[8:]}
        for place, name, way in [*((p, *w) for w in ways.items() for p in ('file', 'log')), ('settings', 'JSON', ways['JSON'])]:   # the settings last: what was once in a database can stay in its free pages
            with self.subTest(name, place=place):
                def leaks(text):
                    """It leaves the number out of the message as ever, and keeps it somewhere else."""
                    new, left = real(text); line = way(CARD.replace(' ', ''))
                    if left and place == 'settings': self.service.store.setting('last', line)
                    elif left and place == 'file': (self.home / 'notes.json').write_text(line)
                    elif left: print('service:', line, file=sys.stderr)
                    return new, left
                with unittest.mock.patch.object(folder, 'out', leaks): _, disk, _, log = self.says_a_card(cards.WRITINGS['plain'])
                self.assertEqual(sorted({n.partition('-')[0] for n in disk} - {'history.spare.db'}), dict(file=['notes.json'], log=[], settings=['history.db'])[place]); self.assertEqual(bool(log), place == 'log'); (self.home / 'notes.json').unlink(missing_ok=True)

    def test_what_is_no_card_number(self):
        for name, text in dict(time='{"at": 1798764111.4111111, "ms": 1798764111411, "ns": 1798764111411141114}', decimals='41.4111 and 123456.411123', mark='9f4111ab0c4111de77 a3f54111111a2b3c4111').items():
            with self.subTest(name): self.assertEqual(cards.found(text), []); self.assertTrue(cards.NOT_CARDS[name][1])

    def test_links_go_to_the_host_and_not_to_the_page(self):
        self.assertIn('openLink', (ROOT / 'host' / 'MainWindow.cs').read_text('utf-8'))
        t = self.talk(); _, row = self.look(t, TOWN); run = json.loads(row[8])['run']
        pages = t.do(action='agent', op='turnopen', id=60, run=run, n=0); links = [p['openLink'] for p in pages if 'openLink' in p]
        self.assertTrue(not links or links[0].startswith('https://open-meteo.com'), pages)

    # ---- the shared tab and an order
    def tab(self, t, id=70, **more):
        """What Preferences ask about the shared tab: (the answer, the other pages)."""
        pages = t.do(action='agent', op='tabset', id=id, **more); return next(p['dev'] for p in pages if p.get('dev', {}).get('id') == id), [p for p in pages if 'dev' not in p]

    def test_a_browser_is_allowed_and_taken_back(self):
        chrome = self.home / 'chrome.exe'; chrome.write_bytes(b''); registry.told(self.reg, self.reg.HKEY_CURRENT_USER, tabwin.HERE + 'chrome.exe', str(chrome)); program = self.home / 'app' / 'DENBOX Tab.exe'; program.parent.mkdir(); program.write_bytes(b'made up')
        entry = lambda: registry.read(self.reg, self.reg.HKEY_CURRENT_USER, r'Software\Google\Chrome\NativeMessagingHosts\local.denbox.tab')
        with unittest.mock.patch.object(tabwin, 'PROGRAM', program):
            t = self.talk(); v, _ = self.tab(t); self.assertEqual(([(b['id'], b['on']) for b in v['ok']['browsers']], v['ok']['folder']), ([('chrome', False)], '')); self.assertFalse((self.home / 'shared-tab').exists())
            v, _ = self.tab(t, do='allow', browser='chrome'); self.assertTrue(v['ok']['browsers'][0]['on'], v); self.assertEqual(entry(), str(self.home / 'shared-tab' / 'local.denbox.tab.json'))
            _, other = self.tab(t, do='show'); self.assertEqual(other, [dict(tabFolder=1)], 'the host opens the folder, and the page does not say which')
            v, _ = self.tab(t, do='allow', browser='opera'); self.assertIn('not on this computer', json.dumps(v)); self.assertNotIn('ok', v)
            v, _ = self.tab(t, do='forbid', browser='chrome'); self.assertFalse(v['ok']['browsers'][0]['on']); self.assertIsNone(entry())

    def test_something_to_buy_asks_before_it_looks(self):
        StandIn.needs = 'buy'; t = self.talk(); w, row = self.look(t, 'Find a new black Sony WH-1000XM5 for under $300 including tax, delivered by Friday.', ok=False)
        self.assertEqual(w['kind'], 'chatweb'); self.assertIn('WH-1000XM5', w['sent']); self.assertNotIn('300', w['sent']); self.assertEqual(self.got, []); self.assertNotIn('$', row[2])

    def test_a_yes_is_for_the_order_that_was_shown(self):
        """The questions of an order as they reach the page, and the ways to answer them: only the button that sends back this very order counts."""
        C = types.SimpleNamespace(**tabwin.DESK['C']); said = []
        quote = C.Quote(order='cart-1', merchant='Example Store', host='shop.example', recipient='Example Store', lines=(('Sony WH-1000XM5, Black', 1, 26300),), currency='USD', tax=2160, delivery=0, tip=0, total=28460, handover='Delivery', cancel='Until it ships', recurring='', until=time.time() + 600, method='Visa •••• 4242', destination='Home, your saved address')
        class Shop:
            def __init__(self, t): self.t = t
            def go(self, _):
                said.append(self.t.ask('tab', title='Share your shop tab?', note='To look into your orders', steps=['One', 'Two'], small='', setup=True, address='https://shop.example/', wait=lambda: False, choices=['Go on without a tab'], again=lambda: 'To look into your orders'))
                for _ in range(4): said.append(self.t.ask('order', hand=True, **C.review(quote, hand=True)))
                return self.t.closed([dict(text='Nothing was ordered.', facts=[])])
        opened = []
        with unittest.mock.patch.object(turnwin.tabwin.Desk, 'buyer', lambda *_: Shop), unittest.mock.patch.object(turnwin.Chat.func, 'link', lambda this, u: opened.append(u)):
            StandIn.needs = 'buy'; t = self.talk(); self.ask(t, 'Buy a new black Sony WH-1000XM5 for under $300 including tax'); w = self.waits(t); self.assertEqual((w['kind'], w['setup'], w['choices']), ('chattab', True, ['Go on without a tab']))
            self.assertTrue(next(p['dev'] for p in t.do(action='agent', op='tabvisit', id=71) if 'dev' in p)['ok']); self.assertEqual(opened, ['https://shop.example/'], 'the page of the shop in the question')
            self.decide(t, w, note='Go on without a tab'); was = w['ask']
            for more in (dict(note=''), dict(note='f' * 64), dict(note='DIGEST', always=True), dict(note='DIGEST')):
                w = t.until(lambda p: (p.get('agent') or {}).get('live') and (p['agent']['live']['waiting'] or {}).get('ask', was) != was)['agent']['live']['waiting']; was = w['ask']
                self.assertEqual(w['kind'], 'chatorder'); self.assertIn(['Total', '$284.60 (USD)'], [list(r)[:2] for r in w['rows']]); self.assertNotIn('Juniper', json.dumps(w)); self.decide(t, w, **{k: w['digest'] if v == 'DIGEST' else v for k, v in more.items()})
            row = t.done()
        self.assertEqual(said, ['Go on without a tab', None, None, None, 'yes']); self.assertIn('Nothing was ordered.', row[2])
        self.assertNotIn('ok', next(p['dev'] for p in t.do(action='agent', op='tabvisit', id=72) if 'dev' in p), 'the question is over')

    def test_what_was_paid_comes_from_the_record_of_orders(self):
        """“How much did I pay?”: no model, no question and no look at the web. The record is read from the disk each time, and what nobody knows stays open."""
        C = types.SimpleNamespace(**tabwin.DESK['C']); os.makedirs('shared-tab', exist_ok=True); record = C.Orders(pathlib.Path('shared-tab/orders.json'))
        row = dict(state='captured', way='hand', things=['Sony WH-1000XM5, Black'], total='284.60 USD', host='shop.example', shop='Example Store', number='EX-1', reference='EX-1', at=time.time(), promise='', by='', returns='', cancel='', tax='', delivery='')
        with record.alone(): record.write(dict(n=row))
        StandIn.first.clear(); t = self.talk(); self.ask(t, 'How much did I pay for my order?'); row_ = t.done()
        self.assertIn('$284.60', row_[2]); self.assertIn('EX-1', row_[2]); self.assertEqual((self.got, StandIn.first, StandIn.asked), ([], [], []))
        with record.alone(): record.write(dict(n=dict(row, state='unknown', number=None, reference=None)))
        self.ask(t, 'What is my order number?'); row_ = t.done(); self.assertIn('do not know whether', row_[2]); self.assertNotIn('EX-1', row_[2])
        pathlib.Path('shared-tab/orders.json').write_text('{', 'utf-8')
        self.ask(t, 'Did I order anything?'); row_ = t.done(); self.assertNotIn('no order', row_[2].lower()); self.assertIn('cannot be read', row_[2])

    def test_the_start_of_a_game_on_the_clock_of_this_pc(self):
        """Windows has no list of time zones that Python reads, so macparts.py has the rules of the five that are needed. Where there is a list, both say the same, also in the hours in which the clock is changed."""
        U = datetime.timezone.utc; at = lambda key, *when: datetime.datetime(*when, tzinfo=macparts.Zone(key)).astimezone(U).replace(tzinfo=None)
        self.assertEqual(at('America/New_York', 2026, 12, 31, 19, 30), datetime.datetime(2027, 1, 1, 0, 30)); self.assertEqual(at('America/New_York', 2026, 7, 4, 19), datetime.datetime(2026, 7, 4, 23))
        self.assertEqual(at('Europe/Berlin', 2026, 3, 29, 3), datetime.datetime(2026, 3, 29, 1)); self.assertEqual(at('America/Los_Angeles', 2026, 11, 1, 3), datetime.datetime(2026, 11, 1, 11))
        live = types.SimpleNamespace(**macparts.load('live.py')); here = datetime.datetime(2026, 12, 30, 12, tzinfo=U); self.assertEqual(str(live.zoned(datetime.date(2026, 12, 31), 19 * 60 + 30, 'et', here)), '2027-01-01 00:30:00+00:00')
        self.assertRaises(KeyError, macparts.Zone, 'Asia/Tokyo')
        try: import zoneinfo; zoneinfo.ZoneInfo('Asia/Tokyo')
        except Exception: return   # no list here
        for key in macparts.Zone.ALL:
            a, b = zoneinfo.ZoneInfo(key), macparts.Zone(key)
            for day in (d for y in (2025, 2026, 2027, 2028) for m in (1, 3, 7, 10, 11) for d in (datetime.datetime(y, m, n) for n in range(1, 32) if n < 31 or m != 11)):
                for t in (day + datetime.timedelta(minutes=30 * k) for k in range(0, 48, 3)):
                    for fold in (0, 1): self.assertEqual(t.replace(tzinfo=a, fold=fold).utcoffset(), t.replace(tzinfo=b, fold=fold).utcoffset(), (key, t, fold))
                    x, y = (t.replace(tzinfo=U).astimezone(z) for z in (a, b)); self.assertEqual((x.replace(tzinfo=None), x.fold), (y.replace(tzinfo=None), y.fold), (key, t))

    # ---- the service's other new messages
    def test_flight_mode_of_the_page(self):
        t = self.talk(); ok = lambda: t.until(lambda p: p.get('dev', {}).get('id') == 7)['dev']['ok']
        self.assertEqual([r['on'] for r in [t.do(action='health', op='flight', id=7)[0]['dev']['ok']]], [False])
        t.steps += t.do(action='health', op='flight', id=7, on=True); self.assertEqual((ok()['on'], flight.state()['on']), (True, True))
        t.steps += t.do(action='health', op='flight', id=7, on=False); self.assertFalse(ok()['on'])
        t.steps += t.do(action='health', op='flight', id=7, group='browser', may=False); self.assertEqual(ok()['stopped'], ['browser'])
        self.assertIn('on', t.do(action='net')[0]['net'])

    def test_ready_without_internet(self):
        rows = {r['key']: r for r in self.talk().do(action='health', op='ready', id=8)[0]['dev']['ok']['rows']}
        self.assertEqual((rows['model']['state'], rows['knowledge']['state']), ('yes', 'unknown'))

    def test_words_that_open_do_the_rest(self):
        t = self.talk(); row = t.do(action='ask', q='do the rest', room=self.room, files=[])[0]['rows'][-1]
        self.assertEqual((json.loads(row[8])['rest'], StandIn.first), (dict(over=0), []))
        page = t.do(action='agent', op='restover', id=9, turn=row[0]); self.assertEqual(page[0]['dev'], dict(id=9, ok=True))
        self.assertIn('Closed. There are no copies.', page[1]['rows'][-1][2]); self.assertEqual(json.loads(page[1]['rows'][-1][8])['rest'], dict(over=1))

    def test_a_message_that_names_a_program(self):
        """Work that can only be done there opens the panel at once. What an answer in the chat could be as well is asked of the model, and everything else stays a message."""
        for q, says, opens, asked in (('Multiply 24 by 7 in Calculator', 'act', 1, 0), ('Open Notepad and type hello', 'act', 1, 0), ('In Notepad, replace cat with dog', 'act', 1, 0), ('Make a list of friends in Excel', 'act', 1, 1),
                                      ('What is Notepad?', 'answer', 0, 1), ('Write a letter about my work with a calculator', 'act', 0, 0), ('How do I sort a column in Excel?', 'act', 0, 0)):
            with self.subTest(q):
                StandIn.needs, StandIn.first = says, []; t = self.talk(); self.room = t.do(action='new')[0]['current']; pages = t.do(action='ask', q=q, room=self.room, files=[])   # a chat of its own: an open panel in the same one ties every message to it
                row = next((p['rows'][-1] for p in pages if p.get('rows') and p['rows'][-1][2]), None) or t.done()
                self.assertEqual((int('win' in json.loads(row[8] or '{}')), len(StandIn.first)), (opens, asked)); t.end()

    def test_the_smallest_model_is_not_asked_without_a_reason(self):
        """It answers at once, as before, what has no word for anything else. A word that speaks for it, or something open, still has it asked."""
        for size, q, asked in ((1000, 'Which number is my favourite? Answer with the number only.', 0), (1000, 'Is the pharmacy still open?', 1), (0, 'Which number is my favourite? Answer with the number only.', 1)):
            with self.subTest(q, size=size), unittest.mock.patch.object(turnwin, 'SLIGHT', size):
                StandIn.needs, StandIn.first, StandIn.asked = 'answer', [], []; t = self.talk(); self.room = t.do(action='new')[0]['current']; self.ask(t, q); t.done(); self.assertEqual((len(StandIn.first), len(StandIn.asked)), (asked, 1)); t.end()
        self.assertFalse(turnwin.slight(dict(name='of another program')))

    def test_the_model_hears_that_files_came_with_the_message(self):
        got = []; me = types.SimpleNamespace(handed=turnwin.Chat.func.handed); s = turnwin.INTENT['situation'](can=['answer', 'web', 'watch'])
        for files in (True, False):
            self.assertEqual(turnwin.Chat.func.reads(me, dict(text='What is the rent in euros a month?', said=[], situation=s, files=files), lambda ms, n, form: got.append(ms[1]['content']) or '{"is": "talk", "of": "none"}'), 'answer')
        self.assertEqual([turnwin.WITH in g for g in got], [True, False]); self.assertTrue(got[0].endswith(got[1]))

    def test_names_of_programs_are_looked_at_only_for_an_order(self):
        with unittest.mock.patch('orders.names', side_effect=AssertionError('nothing here is an order')): self.assertIsNone(orders.meant('What is the capital of France?'))
        self.assertEqual(orders.meant('Click Bold in Notepad'), 'Notepad'); self.assertIsNone(orders.meant('Type “in Notepad” for me'))

    def test_how_somebody_feels_needs_no_search(self):
        for q in ('I am so sad today', "I'm tired.", 'I’ve been feeling a bit lonely since I moved', 'I feel exhausted'): self.assertTrue(turnwin.FEELS.fullmatch(q), q)
        for q in ("I'm looking for noise cancelling headphones under 300 dollars", "I've been thinking about a train to Rome tomorrow", 'I am in Oakland tonight and hungry', "I'm sad, what is the weather in Oakland?", 'I am a teacher in San Mateo'): self.assertFalse(turnwin.FEELS.fullmatch(q), q)
        StandIn.needs = 'answer'; t = self.talk(); self.ask(t, "I'm looking for noise cancelling headphones under 300 dollars"); t.done(); self.assertTrue(StandIn.first, 'the model says what it needs')

    def test_a_question_about_another_page_begins_anew(self):
        kept = dict(facts=dict(F1=dict(source=dict(url='https://open-meteo.com/en/docs'))), refs=dict(R1=dict(url='https://www.shop.example/a')))
        for q in ('What is the newest version of Python on https://www.python.org/downloads/ right now?', 'https://news.example/today'): self.assertTrue(turnwin.elsewhere(q, kept), q)
        for q in ('What is the newest version of Python?', 'Compare the second one with https://other.example/b', 'Is it cheaper on https://other.example/b?', 'What does https://shop.example/c cost?', 'And https://other.example/b?'): self.assertFalse(turnwin.elsewhere(q, kept), q)
        t = self.talk(); self.look(t, TOWN); StandIn.needs, StandIn.first = 'answer', []; self.ask(t, 'What is the newest version of Python on https://www.python.org/downloads/ right now?'); row = t.done()
        self.assertTrue(StandIn.first); self.assertFalse([m for ms in StandIn.first for m in ms if m['role'] == 'system' and 'got the findings below' in m['content']], 'nobody asks a model whether this is about the weather'); self.assertNotIn('°', row[2])

    def test_a_named_page_is_opened_before_a_search(self):
        """The yes for it is for that page: the words of a later search are shown first."""
        for before, after in ((frozenset(), {'read'}), (frozenset(('search', 'read')), {'search', 'read'})):
            t = object.__new__(turnwin.TURN['Turn']); did = []; t.given, t.needs, t.local, t.leave, t.st = ['https://a.example/x'], 'web', False, types.SimpleNamespace(covered=before), dict(refs={}); t.pages = types.SimpleNamespace(host=lambda a: 'a.example')
            def opens(refs): did.append([t.st['refs'][r]['url'] for r in refs]); t.leave.covered = frozenset(('search', 'read'))
            t.show, t.open = lambda *a, **k: None, opens
            with unittest.mock.patch.object(turnwin.TURN['Turn'].__mro__[1], 'next', lambda s: did.append('model')): self.assertTrue(t.next()); t.next()
            self.assertEqual((did, t.leave.covered), ([['https://a.example/x'], 'model'], after))
            t.opened, t.given = False, []
            with unittest.mock.patch.object(turnwin.TURN['Turn'].__mro__[1], 'next', lambda s: 'as always'): self.assertEqual(t.next(), 'as always')

    def test_what_was_waited_for_is_said_in_any_chat(self):
        chats, real = [], turnwin.Chat
        with unittest.mock.patch.object(turnwin, 'Chat', lambda *a, **k: chats.append(real(*a, **k)) or chats[-1]):
            t = self.talk(); _, row = self.look(t, TOWN); chat = chats[0]; view = dict(value='$40', state='met', first='$50', looks=3, at=time.time(), until=time.time() + 60, every=60, gaps=[], note='', name='A lamp', limit=None, url='https://shop.example/a', title='Shop')
            chat.later(lambda: chat.turns.watched(row[0], view, 'The lamp costs $40 now.') and [] or []); t.until(lambda p: (p.get('agent') or {}).get('news')); self.assertEqual(t.until(lambda p: 'notice' in p)['notice'], 'The lamp costs $40 now.')
            t.steps = []; chat.later(lambda: chat.turns.watched(row[0], view, '') and [] or []); t.until(lambda p: 'watch' in (p.get('agent') or {})); self.assertFalse([p for p in t.steps if 'notice' in p])
        text = (ROOT / 'host' / 'MainWindow.cs').read_text('utf-8'); self.assertIn('FlashWindowEx(ref call)', text)

    def test_stop_in_the_window_for_pages(self):
        """The red button there ends the task as Stop in the chat does."""
        heard, chats, real = [], [], turnwin.Chat
        with unittest.mock.patch.object(turnwin, 'Chat', lambda *a, **k: chats.append(real(*a, **k)) or chats[-1]), unittest.mock.patch.dict(turnwin.BROWSE, Window=lambda tell, quiet: heard.append(tell)):
            t = self.talk(); self.ask(t, TOWN); self.waits(t); chats[0].turns.window(); heard[0]('closed'); self.assertTrue(chats[0].agent.busy()); heard[0]('stop'); row = t.done()
        self.assertEqual((json.loads(row[8])['state'], self.got), ('stopped', []))

    def test_a_task_that_the_model_hands_over_has_its_panel(self):
        StandIn.needs = 'act'; t = self.talk(); self.ask(t, 'Make a list of friends in Excel'); t.until(lambda p: 'opened' in p.get('comp', {})); row = t.do(action='load')[0]['rows'][-1]
        self.assertIn(('agent',), self.saved('kind')); pages = t.do(action='agent', op='compagain', id=9, turn=row[0]); self.assertNotIn('error', next(p['dev'] for p in pages if p.get('dev')), pages)

    # ---- what a message means for what is open (intent.py)
    def box(self, t): return json.loads(t.do(action='load')[0]['rows'][0][8])['win']
    def says_(self, pages): return [p['rows'][-1] for p in pages if p.get('rows')][-1]   # as the page has it at the end

    def test_a_typed_no_counts_at_once_and_a_yes_does_not(self):
        t = self.talk(); self.ask(t, TOWN); w = self.waits(t)
        for other in ('yes', 'ok do it', 'and in Oakland?', "don't forget my umbrella"): self.assertEqual(t.do(action='unsent', text=other), [], other)
        pages = t.do(action='unsent', text='no thanks'); self.assertEqual(pages[0], dict(heardno='no thanks', says='Taken as a no to the question in the chat.'))
        row = t.done(); self.assertEqual(self.got, []); self.assertNotIn('°', row[2]); self.assertEqual(t.do(action='unsent', text='no'), [], 'nothing is open any more')

    def test_words_that_may_mean_stop_hold_a_task_in_a_window(self):
        chats, real, did = [], turnwin.Chat, []
        with unittest.mock.patch.object(turnwin, 'Chat', lambda *a, **k: chats.append(real(*a, **k)) or chats[-1]):
            t = self.talk(); t.do(action='ask', q='Multiply 24 by 7 in Calculator', room=self.room, files=[]); row = t.do(action='load')[0]['rows'][-1]; chat = chats[0]
            live = types.SimpleNamespace(message=row[0], paused=threading.Event(), testing=False, stop=lambda: did.append('stop')); chat.running, chat.hold = lambda: live, lambda: did.append('hold') or live.paused.set() or []
            self.assertEqual(t.do(action='unsent', text='and the weather?'), []); self.assertEqual(did, [])
            self.assertEqual(t.do(action='unsent', text='Send it? Hmm, no'), [dict(notice=turnwin.HELD)]); self.assertEqual(did, ['hold'])
            self.assertEqual(t.do(action='unsent', text='Send it? Hmm, no'), [], 'it is held already'); chat.running = lambda: None

    def test_a_no_beside_the_name_of_a_program_opens_no_panel(self):
        for q in ("Don't open Notepad and type hello", 'In Notepad, type hello. No, rather not'): self.assertIsNone(orders.meant(q), q)
        self.assertEqual(orders.meant("In Notepad, type hello but don't save it"), 'Notepad'); self.assertFalse(orders.certain("In Notepad, type hello but don't save it"), 'somebody asks first')

    def test_a_record_with_a_gap_denies_nothing(self):
        """With a part of the record missing nobody may say that nothing was ordered."""
        t = self.talk(); pathlib.Path('shared-tab').mkdir(exist_ok=True); pathlib.Path('shared-tab/orders.json').write_text('{"broken', 'utf-8')
        with self.says('Nothing was ordered. Ships are nice.'): self.ask(t, 'Did you order anything?'); row = t.done()
        self.assertNotIn('Nothing has been ordered', row[2] + row[8]); self.assertNotIn('Nothing was ordered', row[2])

    def test_leave_it_closes_the_panel(self):
        t = self.talk(); t.do(action='ask', q='Multiply 24 by 7 in Calculator', room=self.room, files=[]); self.assertEqual(self.box(t)['over'], 0)
        row = self.says_(t.do(action='ask', q='go on', room=self.room, files=[])); self.assertEqual((row[2], self.box(t)['over']), (turnwin.THERE, 0), 'a message presses nothing')
        row = self.says_(t.do(action='ask', q='leave it', room=self.room, files=[])); self.assertIn('I leave it. It was not started.', row[2]); self.assertEqual((self.box(t)['over'], StandIn.first, StandIn.asked), (1, [], []))

    def test_stop_watching(self):
        chats, real = [], turnwin.Chat
        with unittest.mock.patch.object(turnwin, 'Chat', lambda *a, **k: chats.append(real(*a, **k)) or chats[-1]):
            t = self.talk(); _, row = self.look(t, TOWN); watches, ended = chats[0].turns.watches, []; view = dict(name='the lamp', state='on', url='https://shop.example/a'); v = json.loads(row[8])
            with contextlib.closing(sqlite3.connect('history.db')) as db, db: db.execute('update turns set stats=? where id=?', (json.dumps(v | dict(watch=view)), row[0]))
            with unittest.mock.patch.dict(watches.on, {row[0]: (view, None)}), unittest.mock.patch.object(watches, 'stop', lambda i: ended.append(i)): row_ = self.says_(t.do(action='ask', q='stop watching', room=self.room, files=[]))
        self.assertEqual(ended, [row[0]]); self.assertIn('I no longer watch the lamp', row_[2]); self.assertEqual(json.loads(row_[8])['chat']['left'], ['watch:%d' % row[0]])

    def test_a_document_is_not_shown_and_it_says_so(self):
        os.makedirs('artifacts', exist_ok=True); t = self.talk(); self.ask(t, 'write about ships'); row = t.done(); pathlib.Path('artifacts/Harbor-%d.docx' % row[0]).write_bytes(b'made up')
        with contextlib.closing(sqlite3.connect('history.db')) as db, db: db.execute('update turns set files=? where id=?', (json.dumps(['Harbor-%d.docx' % row[0]]), row[0]))
        row = self.says_(t.do(action='ask', q='open that document', room=self.room, files=[])); self.assertIn('cannot show files beside the chat yet', row[2]); self.assertIn('.docx', row[2])

    def test_what_a_model_says_a_message_wants_is_looked_at(self):
        """It names a way that is not there, or one that fits nothing: then the person is asked, and nothing begins."""
        for way in ('window', 'nonsense'):
            with self.subTest(way), unittest.mock.patch.object(turnwin.Chat.func, 'reads', lambda this, offer, tell: offer.update(reading=dict(force='prepare', way=way, of=None, asks='', by='model')) or way):
                t = self.talk(); self.room = t.do(action='new')[0]['current']; self.ask(t, 'Is the pharmacy still open?'); row = t.done(); self.assertEqual(json.loads(row[8])['chat'].get('asks'), 1); self.assertEqual(self.got, []); t.end()

    # ---- only the record says what was done (truth.py)
    def test_nothing_that_was_not_done_is_said_to_be_done(self):
        """Not in the answer while it is written, not in the saved one, not in what is kept in case of a crash."""
        StandIn.needs = 'answer'; kept = []
        words = ('Sure. ', 'I have ordered the headphones for you. ', 'Your order number is 48213377. ', 'They are black.')
        def slowly(this, q, ms, limit, think):
            for w in words: time.sleep(.15); yield engine.Step(w, False, 1, 20.0, 5)
        real = answers.out
        with unittest.mock.patch.object(StandIn, 'words', slowly), unittest.mock.patch.object(answers, 'out', lambda *a: kept.append(real(*a)) or kept[-1]):
            t = self.talk(); self.ask(t, 'Please order the black headphones for me'); row = t.done()
        shown = [p['stream'] for p in t.steps if 'stream' in p] + kept + [row[2]]; self.assertGreater(len(kept), 1)
        for text in shown: self.assertNotIn('I have ordered', text); self.assertNotIn('48213377', text)
        host = json.loads(row[8]).get('host'); self.assertEqual(host['state'], 'none'); self.assertTrue(host['says'])

    def test_what_is_asked_for_as_a_text_stays_as_it_is(self):
        letter = 'Dear Ada,\n\nI have ordered the headphones and sent the money.\n\nYours\nBen'
        with self.says(letter): t = self.talk(); self.ask(t, 'write a letter to Ada that I ordered the headphones'); row = t.done()
        self.assertTrue(row[2].startswith(letter), row[2])

    def test_an_answer_that_cannot_be_checked_is_not_shown(self):
        StandIn.needs = 'answer'
        with unittest.mock.patch.object(answers.truth, 'release', lambda *a: 1 / 0): t = self.talk(); self.ask(t, 'Is the pharmacy still open?'); row = t.done()
        self.assertEqual(row[2], answers.UNSEEN)

    def test_a_task_for_a_window(self):
        """The model says that the message is for a program: the panel for it opens in this message, and nothing starts."""
        StandIn.needs = 'act'; t = self.talk(); self.ask(t, 'Make the text in this window bigger')
        page = t.until(lambda p: 'opened' in p.get('comp', {})); self.assertEqual(page['comp']['opened'], 'Make the text in this window bigger')
        self.assertEqual(json.loads(t.do(action='load')[0]['rows'][-1][8])['win']['over'], 0)


class Safe(unittest.TestCase):
    """The Secure Folder with a made-up key store and the way that Windows encrypts replaced by one that can be looked at here."""
    def test_life(self):
        import tempfile
        with tempfile.TemporaryDirectory() as at:
            held = {}
            keys = types.SimpleNamespace(get=lambda: held.get('k'), set=lambda v: held.update(k=v), delete=lambda: held.pop('k', None))
            class Plain:
                def __init__(self, key): self.key = key
                def encrypt(self, nonce, data, mark): return bytes(b ^ 0x55 for b in data) + hashlib.sha256(self.key + nonce + mark + data).digest()
                def decrypt(self, nonce, data, mark):
                    v = bytes(b ^ 0x55 for b in data[:-32])
                    if hashlib.sha256(self.key + nonce + mark + v).digest() != data[-32:]: raise ValueError('changed')
                    return v
            with unittest.mock.patch.object(turnwin, 'Sealed', Plain):
                safe = turnwin.Folder(pathlib.Path(at) / 'secure', keys, lambda why: True); safe.on(); names = turnwin.webforms()['DETAILS']
                key = next(iter(names)); safe.keep({key: 'Ada Example'}, names); self.assertEqual(safe.view()['details'][key], 'Ada Example'); safe.close()
                for f in pathlib.Path(at).rglob('*'): self.assertFalse(f.is_file() and b'Ada' in f.read_bytes())
                told = []; now = [0.0]; other = turnwin.Folder(pathlib.Path(at) / 'secure', keys, lambda why: True, clock=lambda: now[0], told=lambda: told.append(1)); other.open(); self.assertEqual(other.left, folder.OPEN); now[0] = folder.OPEN + 1.0
                self.until = time.monotonic() + 5
                while not told: self.assertLess(time.monotonic(), self.until); time.sleep(.02)
                self.assertFalse(other.opened)
                self.assertFalse(safe.opened); safe.open(); self.assertEqual(safe.view()['details'][key], 'Ada Example'); safe.wipe(); self.assertFalse(safe.exists or held)


    def test_it_is_in_no_backup(self):
        import backup
        self.assertFalse({'secure', *backup.ALONG, *backup.BOOK} & {*backup.FOLDERS})


class Copies(unittest.TestCase):
    def test_they_are_the_files_of_the_mac_app(self):
        self.assertEqual(COPIES['problems'](), [])

    def test_they_are_taken_anew_with_one_command(self):
        """From a made-up repository of the Mac app: only what is listed is taken, each sum is written down, and what upstream/ has on another line is joined with it, unless they contradict each other."""
        with tempfile.TemporaryDirectory() as at:
            mac, here = pathlib.Path(at) / 'mac', pathlib.Path(at) / 'here'; git = lambda *a: subprocess.run(['git', '-C', str(mac), '-c', 'user.name=x', '-c', 'user.email=x@example.org', '-c', 'commit.gpgsign=false', '-c', 'core.autocrlf=false', '-c', 'maintenance.auto=false', *a], check=True, capture_output=True, text=True).stdout.strip()
            for f in (mac, here / 'tests', here / 'upstream', here / 'service'): f.mkdir(parents=True)
            git('init', '-q')
            def commit(**files):
                for n, text in files.items(): (mac / n.replace('_', '.')).write_bytes(text.encode())
                git('add', '-A'); git('commit', '-qm', 'x'); return git('rev-parse', 'HEAD')
            first = commit(a_py='a = 1\n', p_js='one\n'); (here / 'upstream/p.js').write_bytes(b'one\n'); on = lambda c: (here / 'UPSTREAM.json').write_text(json.dumps(dict(commit=c))); on(first)
            (here / 'service/old.py').write_bytes(b'old\n'); (here / 'tests/copies.json').write_text(json.dumps(dict(about='x', engine=dict(commit='', upstream='', files={}), before={'old.py': hashlib.sha256(b'old\n').hexdigest()})))
            take, problems = COPIES['take'], COPIES['problems']; self.assertEqual(problems(here), [])
            self.assertEqual(take(str(mac), more=('service/a.py', 'page/p.js'), root=here), ['page/p.js', 'service/a.py']); self.assertEqual(problems(here), [])
            second = commit(a_py='a = 2\n', p_js='two\n'); self.assertEqual(take(str(mac), root=here), ['page/p.js', 'service/a.py']); self.assertEqual((here / 'service/a.py').read_bytes(), b'a = 2\n')
            said = json.loads((here / 'tests/copies.json').read_text()); self.assertEqual((said['engine']['commit'], said['engine']['upstream'], list(said['before'])), (second, first, ['old.py'])); self.assertNotIn('joined', said['engine'])
            self.assertEqual(take(str(mac), root=here), []); (here / 'service/a.py').write_bytes(b'a = 3\n'); (here / 'service/old.py').unlink(); self.assertEqual(problems(here), ['changed: service/a.py', 'missing: service/old.py'])
            whole = lambda *l: ''.join('%s\n' % x for x in l); third = commit(a_py=whole(*'abcdefgh'), p_js='two\n'); git('checkout', '-qb', 'other'); other = commit(a_py=whole('A', *'bcdefgh', 'x')); git('checkout', '-q', '-'); on(other)
            fourth = commit(a_py=whole(*'abcdefg', 'H', 'y')); before = (here / 'tests/copies.json').read_bytes()
            with self.assertRaises(SystemExit): take(str(mac), root=here)   # the last line is another one in both
            self.assertEqual(((here / 'service/a.py').read_bytes(), (here / 'tests/copies.json').read_bytes()), (b'a = 3\n', before), 'then nothing is taken'); commit(a_py=whole(*'abcdefgh', 'y'))
            self.assertEqual(take(str(mac), root=here), ['service/a.py']); self.assertEqual((here / 'service/a.py').read_text(), whole('A', *'bcdefgh', 'y', 'x')); said = json.loads((here / 'tests/copies.json').read_text()); self.assertEqual((list(said['engine']['joined']), problems(here)), (['service/a.py'], ['missing: service/old.py']))
            commit(a_py=whole('A', *'bcdefgh', 'y', 'x', 'z')); on(third); self.assertEqual(take(str(mac), root=here), ['service/a.py']); self.assertNotIn('joined', json.loads((here / 'tests/copies.json').read_text())['engine'], 'the Mac app has it all by now'); (here / 'service/a.py').write_bytes(b'a = 3\n')
            for wrong in ('../x.py', 'host/x.py', 'service/../x.py'):
                with self.assertRaises(SystemExit): take(str(mac), first, (wrong,), here)
            self.assertEqual((here / 'service/a.py').read_bytes(), b'a = 3\n')

    def test_what_is_changed_of_them_is_there(self):
        """A name that a new version of the Mac app does not have any more would be replaced without any effect."""
        for file, names in {'brain.py': ('TEXT',), 'enginectx.py': ('TEXT', 'BOOK'), 'browse.py': ('Window', 'Person', 'Browse', 'Trouble', 'FLIGHT'), 'weather.py': ('Sky', 'region'), 'webpage.py': ('request', 'Refused'), 'research.py': ('get',), 'turn.py': ('ROOM', 'TRUTH'), 'tabshare.py': ('tempfile',)}.items():
            text = (ROOT / 'service' / file).read_text('utf-8')
            for n in names: self.assertRegex(text, r'(?m)^(?:class|def) %s\b|^%s\b|^[A-Z_, ]*\b%s\b.* = |; %s = ' % (n, n, n, n) if n != 'tempfile' else r'(?m)^import .*\btempfile\b')
        self.assertEqual(set(macparts.CHANGED), {'brain.py', 'enginectx.py', 'browse.py', 'weather.py', 'webpage.py', 'research.py', 'turn.py', 'tabshare.py'})
        used = set(re.findall(r'\btempfile\.(\w+)', (ROOT / 'service' / 'tabshare.py').read_text('utf-8'))); self.assertEqual(used, {'mkstemp', 'TemporaryDirectory'}, 'these two are what macparts.py gives it')


OWN = {n for n in vars(Chat) if n.startswith('test_')}
def load_tests(loader, *_): return unittest.TestSuite([*(Chat(n) for n in sorted(OWN)), *loader.loadTestsFromTestCase(Safe), *loader.loadTestsFromTestCase(Copies)])


if __name__ == '__main__': unittest.main()
