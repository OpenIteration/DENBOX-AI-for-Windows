"""Messages that need something current (service/turnwin.py, docs/CHAT_AGENT.md), through the real loop of the service, a real database and the modules of the Mac app. The model, the weather service and
the other sites are made up here; nothing goes online. What a real model does with it, and the window for pages (host/PagesWindow.cs), are tried where they run."""
import contextlib, datetime, functools, hashlib, io, json, os, pathlib, re, runpy, subprocess, sys, tempfile, time, types, unittest, unittest.mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / 'service'), str(ROOT / 'tests')]
import test_answers
import answers, cards, contract, denbox_service, engine, flight, folder, macparts, offline, orders, turnwin, webfetch
from test_answers import StandIn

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
        self.got, self.line = [], True
        for thing, name, new in ((webfetch, 'asked', lambda page: service(self.got)), (turnwin, 'Chat', functools.partial(turnwin.Chat, line=lambda: self.line))):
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

    def test_no_means_nothing_is_sent(self):
        t = self.talk(); _, row = self.look(t, TOWN, ok=False)
        self.assertEqual(self.got, []); self.assertNotIn('°', row[2])

    def test_a_plain_message_is_answered_at_once(self):
        t = self.talk(); self.ask(t, 'write a poem about ships'); row = t.done()
        self.assertEqual((StandIn.first, self.got), ([], [])); self.assertIn('You said', row[2])

    def test_what_the_model_calls_plain_is_answered(self):
        StandIn.needs = 'answer'; t = self.talk(); self.ask(t, 'Is the pharmacy still open?'); row = t.done()
        self.assertEqual((len(StandIn.first), len(StandIn.asked), self.got), (1, 1, [])); self.assertIn('You said', row[2])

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
        for why in ('there is no internet connection', 'flight mode is on'): self.assertEqual(unseen(run('for which town', 'Nothing could be looked up: ' + why), 'partly'), TOWN); self.assertIn("'%s'" % why, (ROOT / 'service/turn.py').read_text('utf-8'))
        self.assertIn("'Nothing could be looked up: ' + (", (ROOT / 'service/turn.py').read_text('utf-8'))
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

    # ---- what stays out
    def says_a_card(self, writing):
        """A message, what stands in the box and a draft, all with the test number. Then what of it can be found on the disk, in what the model was asked, and in what the service wrote for its log."""
        StandIn.asked.clear(); log, number = io.StringIO(), writing(CARD)
        with contextlib.redirect_stderr(log):
            t = self.talk(); pages = t.do(action='ask', q='My card is ' + number + ' ok', room=self.room, files=[]); t.done()
            t.do(action='typing', id=self.room, text='again ' + number); t.do(action='draft', id=self.room, text='and ' + number); t.end()
        return pages, cards.kept(self.home), cards.found(json.dumps(StandIn.asked)), cards.found(log.getvalue())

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
        self.assertIn('your files are as they were', page[1]['rows'][-1][2]); self.assertEqual(json.loads(page[1]['rows'][-1][8])['rest'], dict(over=1))

    def test_a_message_that_names_a_program(self):
        """Work that can only be done there opens the panel at once. What an answer in the chat could be as well is asked of the model, and everything else stays a message."""
        for q, opens, asked in (('Multiply 24 by 7 in Calculator', 1, 0), ('Open Notepad and type hello', 1, 0), ('In Notepad, replace cat with dog', 1, 0), ('Make a list of friends in Excel', 1, 1), ('What is Notepad?', 0, 0),
                                ('Write a letter about my work with a calculator', 0, 0), ('How do I sort a column in Excel?', 0, 0)):
            with self.subTest(q):
                StandIn.needs, StandIn.first = 'act', []; t = self.talk(); pages = t.do(action='ask', q=q, room=self.room, files=[])
                row = next((p['rows'][-1] for p in pages if p.get('rows') and p['rows'][-1][2]), None) or t.done()
                self.assertEqual((int('win' in json.loads(row[8] or '{}')), len(StandIn.first)), (opens, asked)); t.end()

    def test_names_of_programs_are_looked_at_only_for_an_order(self):
        with unittest.mock.patch('orders.names', side_effect=AssertionError('nothing here is an order')): self.assertIsNone(orders.meant('What is the capital of France?'))
        self.assertEqual(orders.meant('Click Bold in Notepad'), 'Notepad'); self.assertIsNone(orders.meant('Type “in Notepad” for me'))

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
        for file, names in {'brain.py': ('TEXT',), 'enginectx.py': ('TEXT', 'BOOK'), 'browse.py': ('Window', 'Person', 'Browse', 'Trouble', 'FLIGHT'), 'weather.py': ('Sky', 'region'), 'webpage.py': ('request', 'Refused'), 'research.py': ('get',), 'turn.py': ('ROOM',)}.items():
            text = (ROOT / 'service' / file).read_text('utf-8')
            for n in names: self.assertRegex(text, r'(?m)^(?:class|def) %s\b|^%s\b|^[A-Z_, ]*\b%s\b.* = ' % (n, n, n))
        self.assertEqual(set(macparts.CHANGED), {'brain.py', 'enginectx.py', 'browse.py', 'weather.py', 'webpage.py', 'research.py', 'turn.py'})


OWN = {n for n in vars(Chat) if n.startswith('test_')}
def load_tests(loader, *_): return unittest.TestSuite([*(Chat(n) for n in sorted(OWN)), *loader.loadTestsFromTestCase(Safe), *loader.loadTestsFromTestCase(Copies)])


if __name__ == '__main__': unittest.main()
