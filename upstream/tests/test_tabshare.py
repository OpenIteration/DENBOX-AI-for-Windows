"""One shared tab (tabshare.py): what the app accepts from the browser side, against peers that lie. A real socket in a temporary folder, a made-up browser side in Python, and the real small program between
the browser and the app. No browser, no page, no folder of a real browser.    build/runtime/bin/python3 -I tests/test_tabshare.py"""
import contextlib, hashlib, hmac, json, os, pathlib, plistlib, runpy, secrets, socket, stat, struct, subprocess, sys, tempfile, threading, time, types, unittest
HERE = pathlib.Path(__file__).resolve().parents[1]; T = types.SimpleNamespace(**runpy.run_path(str(HERE / 'tabshare.py'))); APP = HERE / 'tab/DENBOX Tab.app'
SHOP, ANNA, BEN = 'https://shop.example', dict(state='named', name='a' * 32), dict(state='named', name='b' * 32)
PAGE = dict(url=SHOP + '/orders', at=SHOP + '/orders', origin=SHOP, title='Your orders', text='# Your orders\nOrder 1001, Sony WH-1000XM5, black\n [3 link "Details"] ', links=[['Details', SHOP + '/orders/1001?token=abc&page=2'], ['Elsewhere', 'https://other.example/']], frames=[], gate=False, short=False, cut=False, marks=ANNA)


def until(done, seconds=5):
    end = time.monotonic() + seconds
    while not done():
        if time.monotonic() > end: raise AssertionError('it did not happen in time')
        time.sleep(.005)


class Peer:
    """The browser side, as the small program and the extension make it, or as somebody who lies."""
    def __init__(self, folder, hello=True, word=None, v=1):
        self.s = socket.socket(socket.AF_UNIX); self.s.settimeout(5); self.s.connect(str(folder / 'door')); self.n = 0; self.got = []
        if not hello: return
        word = word or (folder / 'word').read_bytes(); a = T.exactly(self.s, 32); b = secrets.token_bytes(32); self.a, self.b = a, b
        self.s.sendall(b + T.seal(word, b'host', a, b)); assert hmac.compare_digest(T.exactly(self.s, 32), T.seal(word, b'app', a, b))
        self.say(op='hello', v=v, version='1.0.0')
    def say(self, n=None, **v): self.n = n if n is not None else self.n + 1; self.s.sendall(T.frame(dict(v, n=self.n)))
    def raw(self, data): self.s.sendall(data)
    def hear(self, op=None):
        while True:
            m = T.receive(self.s); self.got.append(m)
            if op is None or m['op'] == op: return m
    def over(self):
        """Whether the app has ended the connection."""
        try:
            while True: T.receive(self.s)
        except T.Cut: return True
    def share(self, marks=ANNA, tab=7, origin=SHOP, ask=None):
        self.asked = ask or next(m for m in iter(lambda: self.hear('waiting'), 0) if m['ask'])['ask']; self.tab, self.origin = tab, origin
        self.say(op='share', ask=self.asked['id'], tab=tab, origin=origin, marks=marks); m = self.hear()
        while m['op'] not in ('granted', 'no'): m = self.hear()
        self.grant = m.get('grant'); return m
    def answer(self, m=None, **v): m = m or self.hear('read'); self.say(**{**dict(op='answer', re=m['n'], grant=self.grant), **v}); return m
    def close(self): self.s.close()


class Case(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory(prefix='dt'); self.at = pathlib.Path(self.dir.name).resolve() / 'tab'; self.now, self.ran = 1_800_000_000.0, 5000.0
        self.door = T.Door(T.Unix(self.at), self.at); self.tabs = T.Tabs(self.door, clock=lambda: self.now, steady=lambda: self.ran); self.tabs.open(); self.peers = []
    def tearDown(self):
        for p in self.peers: p.close()
        self.tabs.close(); self.dir.cleanup()
    def peer(self, **k): p = Peer(self.at, **k); self.peers.append(p); return p
    def shared(self, access='read', task='t1', marks=ANNA, **k):
        id = self.tabs.ask(task, 'Look for an earlier order of the headphones', access, **k); p = self.peer(); m = p.share(marks); self.assertEqual(m['op'], 'granted', m); self.assertEqual(self.tabs.wait(id, seconds=3)['state'], 'on'); return p
    def reading(self, task='t1', **k):
        """read() on a thread of its own: its answer, or the reason, comes into the list."""
        out = []
        def go():
            try: out.append(self.tabs.read(task, **k))
            except T.Refused as e: out.append(e)
        t = threading.Thread(target=go, daemon=True); t.start(); out_ = lambda: (t.join(6), self.assertTrue(out, 'no answer'), out[0])[2]; return out_
    def refused(self, says, code=None, task='t1', **k):
        with self.assertRaises(T.Refused) as e: self.tabs.read(task, **k)
        self.assertIn(says, str(e.exception)); code and self.assertEqual(e.exception.code, code)


class Greeting(Case):
    def test_files_are_private(self):
        for f, mode in (('word', 0o600), ('door', 0o600), ('', 0o700)): self.assertEqual(stat.S_IMODE((self.at / f).stat().st_mode), mode, f or 'the folder')
        self.assertEqual(len((self.at / 'word').read_bytes()), 32)
    def test_new_secret_each_start(self):
        was = (self.at / 'word').read_bytes(); self.tabs.close(); self.assertFalse((self.at / 'word').exists() or (self.at / 'door').exists()); self.tabs.open(); self.assertNotEqual(was, (self.at / 'word').read_bytes())
    def test_wrong_secret(self):
        p = self.peer(hello=False); a = T.exactly(p.s, 32); b = secrets.token_bytes(32); p.raw(b + T.seal(b'x' * 32, b'host', a, b)); self.assertTrue(p.over()); self.assertFalse(self.tabs.links)
    def test_wrong_nonce_and_replay(self):
        good = self.peer(); word = (self.at / 'word').read_bytes()
        p = self.peer(hello=False); T.exactly(p.s, 32); p.raw(good.b + T.seal(word, b'host', good.a, good.b)); self.assertTrue(p.over(), 'an answer that was heard before opened the door')
        p = self.peer(hello=False); a = T.exactly(p.s, 32); b = secrets.token_bytes(32); p.raw(b + T.seal(word, b'host', bytes(32), b)); self.assertTrue(p.over())
        until(lambda: len(self.tabs.links) == 1)
    def test_words_of_the_app_sent_back(self):
        p = self.peer(hello=False); a = T.exactly(p.s, 32); word = (self.at / 'word').read_bytes(); p.raw(a + T.seal(word, b'app', a, a)); self.assertTrue(p.over())
    def test_cut_greeting(self):
        p = self.peer(hello=False); T.exactly(p.s, 32); p.raw(b'x' * 40); p.s.shutdown(socket.SHUT_WR); self.assertTrue(p.over()); self.assertFalse(self.tabs.links)
    def test_other_user(self):
        self.tabs.close(); self.door = T.Door(T.Unix(self.at, me=os.getuid() + 1), self.at); self.tabs = T.Tabs(self.door); self.tabs.open(); p = self.peer(hello=False); self.assertTrue(p.over(), 'somebody else was let in'); self.assertFalse(self.tabs.links)
    def test_first_word_is_hello(self):
        word = (self.at / 'word').read_bytes()
        for v in (dict(op='share', n=1), dict(op='hello', v=1), dict(op='hello', v=1, n=0), dict(op='hello', v=1, n='1'), dict(op='hello', v=1, n=True)):
            p = self.peer(hello=False); a = T.exactly(p.s, 32); b = secrets.token_bytes(32); p.raw(b + T.seal(word, b'host', a, b)); T.exactly(p.s, 32); p.raw(T.frame(v)); self.assertTrue(p.over(), v)
    def test_other_version(self):
        p = self.peer(v=2); self.assertEqual(p.hear()['op'], 'update'); self.assertTrue(p.over()); self.assertFalse(self.tabs.links)
    def test_not_too_many(self):
        for _ in range(T.MANY): self.peer()
        until(lambda: len(self.tabs.links) == T.MANY); p = self.peer(hello=False); self.assertTrue(p.over())


class Messages(Case):
    def test_broken_ones_end_the_connection(self):
        for data in (struct.pack('=I', T.MOST + 1) + b'{', struct.pack('=I', 0), T.struct.pack('=I', 4) + b'nope', struct.pack('=I', 2) + b'[]', struct.pack('=I', 13) + b'{"n":9,"n":9}', struct.pack('=I', 11) + b'{"n":NaN  }', struct.pack('=I', 3) + b'"\xff"', struct.pack('=I', 60000) + b'[' * 60000):
            p = self.peer(); until(lambda: self.tabs.links); p.raw(data); self.assertTrue(p.over(), data[:20]); until(lambda: not self.tabs.links)
    def test_cut_message(self):
        p = self.shared(); p.raw(struct.pack('=I', 500) + b'{"op":"answer"'); p.close(); until(lambda: self.tabs.view()['state'] == 'ended'); self.refused('browser was closed', 'ended')
    def test_too_long_to_send(self):
        with self.assertRaises(T.Refused): T.frame(dict(a='x' * T.MOST))
    def test_length_as_the_processor_writes_it(self):
        self.assertEqual(T.frame(dict(a=1))[:4], len(b'{"a":1}').to_bytes(4, sys.byteorder))
    def test_old_numbers_are_dropped(self):
        p = self.shared(); out = self.reading(); m = p.hear('read')
        for n in (1, p.n, 0, -5, 2**60): p.s.sendall(T.frame(dict(op='answer', re=m['n'], grant=p.grant, n=n, **PAGE)))
        time.sleep(.15); self.assertTrue(self.tabs.want, 'an old message was taken for the answer'); p.answer(m, **PAGE); self.assertIn('WH-1000XM5', out()['text'])
    def test_answer_counts_once_and_only_to_its_question(self):
        p = self.shared(); out = self.reading(); m = p.hear('read'); p.answer(m, re=m['n'] + 40, **PAGE); p.answer(m, re=m['n'] - 1, **PAGE); time.sleep(.1); self.assertTrue(any(v is None for v in self.tabs.want.values()))
        p.answer(m, **PAGE); out(); again = self.reading(); m2 = p.hear('read'); p.answer(m, **dict(PAGE, text='the old page')); time.sleep(.1); p.answer(m2, **dict(PAGE, text='the new page')); self.assertEqual(again()['text'], 'the new page')
    def test_another_browser_cannot_answer(self):
        p = self.shared(); q = self.peer(); until(lambda: len(self.tabs.links) == 2); out = self.reading(); m = p.hear('read'); q.grant = p.grant
        for _ in range(4): q.answer(m, **dict(PAGE, text='made up'))
        q.say(op='gone', grant=p.grant, tab=7, why='stopped'); q.say(op='moved', grant=p.grant, tab=7, origin='https://evil.example', marks=BEN); time.sleep(.1); p.answer(m, **PAGE); self.assertIn('WH-1000XM5', out()['text'])
    def test_no_answer(self):
        p = self.shared()
        with self.assertRaises(T.Refused) as e: self.tabs._call('t1', 0, 'read', seconds=.3)
        self.assertEqual(e.exception.code, 'slow'); m = p.hear('read'); p.answer(m, **PAGE); time.sleep(.1); self.assertFalse(self.tabs.want, 'a late answer was kept')


class Asking(Case):
    def test_nothing_without_a_question(self):
        p = self.peer(); self.assertIsNone(p.hear('waiting')['ask']); p.say(op='share', ask='', tab=1, origin=SHOP, marks=ANNA); self.assertEqual(p.hear()['op'], 'no'); self.assertEqual(self.tabs.view()['state'], 'none'); self.refused('No tab is shared', 'none')
    def test_what_the_person_sees(self):
        id = self.tabs.ask('t1', 'Find an earlier\n order\u202e', 'fill', site='Shop.example', minutes=500); a = self.peer().hear('waiting')['ask']
        self.assertEqual({k: a[k] for k in ('id', 'purpose', 'access', 'minutes', 'site')}, dict(id=id, purpose='Find an earlier order', access='fill', minutes=30, site='shop.example')); self.assertEqual(self.tabs.view('t1')['state'], 'waiting')
    def test_not_now(self):
        id = self.tabs.ask('t1', 'x'); p = self.peer(); a = p.hear('waiting')['ask']; p.say(op='notnow', ask='another'); p.say(op='notnow', ask=a['id'])
        with self.assertRaises(T.Refused) as e: self.tabs.wait(id, seconds=3)
        self.assertIn('did not want', str(e.exception)); self.assertEqual(p.share(ask=a)['op'], 'no', 'shared after a no')
    def test_stop_while_waiting(self):
        id = self.tabs.ask('t1', 'x'); stop = threading.Event(); stop.set()
        with self.assertRaises(T.Refused): self.tabs.wait(id, stop)
        self.assertEqual(self.peer().hear('waiting')['ask'], None)
    def test_question_too_old(self):
        self.tabs.ask('t1', 'x'); p = self.peer(); self.now += T.ASKED + 1; self.assertEqual(p.share()['op'], 'no')
    def test_wrong_origins(self):
        for origin in ('http://shop.example', 'https://shop.example/', 'https://user@shop.example', 'https://shop.example:8443', 'https://192.168.1.1', 'https://127.0.0.1', 'http://127.0.0.1:80', 'https://router.local', 'https://SHOP.example', 'file://', 'chrome://settings', 'null', '', 5, None, 'https://[::1]'):
            self.tabs.ask('t1', 'x'); p = self.peer(); self.assertEqual(p.share(origin=origin)['op'], 'no', origin); self.assertEqual(self.tabs.view()['state'], 'waiting'); p.close()
            until(lambda: not self.tabs.links)
    def test_other_site_than_asked_for(self):
        self.tabs.ask('t1', 'x', site='shop.example'); p = self.peer(); self.assertIn('another site', p.share(origin='https://shop.example.evil.example')['why']); self.assertEqual(p.share(ask=p.asked, origin='https://www.shop.example')['op'], 'granted')
    def test_broken_shares(self):
        for k in (dict(tab='7'), dict(tab=-1), dict(tab=True), dict(marks={}), dict(marks=None), dict(marks=dict(state='named')), dict(marks=dict(state='named', name='Anna')), dict(marks=dict(state='out', name='a' * 32)), dict(marks=dict(state=['named']))):
            self.tabs.ask('t1', 'x'); p = self.peer(); self.assertEqual(p.share(**k)['op'], 'no', k); p.close(); until(lambda: not self.tabs.links)
    def test_a_yes_counts_once(self):
        p = self.shared(); g = self.tabs.grant; self.assertEqual(p.share(ask=p.asked, tab=9)['op'], 'no'); self.assertIs(self.tabs.grant, g)
    def test_bad_questions(self):
        for k in (dict(purpose=''), dict(access='all'), dict(task='')):
            with self.assertRaises(T.Refused): self.tabs.ask(**{**dict(task='t', purpose='p'), **k})


class Holding(Case):
    def test_read(self):
        p = self.shared(); out = self.reading(); m = p.answer(**PAGE); v = out()
        self.assertEqual((m['tab'], m['origin'], m['marks'], m['grant']), (7, SHOP, ANNA, p.grant)); self.assertEqual(m['op'], 'read')
        self.assertLessEqual({'url', 'host', 'title', 'text', 'cut', 'links', 'controls', 'at', 'rendered'}, set(v)); self.assertEqual(v['links'], [('Details', SHOP + '/orders/1001?page=2')], 'a key in an address, or a link to another site'); self.assertEqual(v['controls'], [(3, 'link', 'Details', '')])
        self.assertEqual((v['url'], v['host'], v['title'], v['private'], v['account']), (SHOP + '/orders', 'shop.example', 'Your orders', True, ''))
    def test_no_name_on_the_page(self):
        p = self.shared(marks=dict(state='unknown')); self.assertEqual(self.tabs.view()['account'], T.UNNAMED); out = self.reading(); p.answer(**dict(PAGE, marks=dict(state='unknown'))); self.assertEqual(out()['account'], T.UNNAMED)
    def test_expired(self):
        p = self.shared(); out = self.reading(); m = p.hear('read'); self.now += 1801; p.answer(m, **PAGE); e = out(); self.assertIsInstance(e, T.Refused, 'an answer after the end was used'); self.assertIn('time', str(e)); self.refused('time for the shared tab is over', 'ended'); self.assertEqual(p.hear('end')['grant'], p.grant)
    def test_clock_set_back(self): self.shared(); self.now -= 3600; self.refused('time', 'ended')
    def test_another_site(self):
        for v in (dict(PAGE, origin='https://evil.example'), dict(PAGE, at='https://evil.example/orders'), dict(PAGE, at='')):
            p = self.shared(); out = self.reading(); p.answer(**v); e = out(); self.assertIsInstance(e, T.Refused, v); self.assertEqual(e.code, 'ended'); self.refused('another site', 'ended')
    def test_moved_to_another_site(self):
        p = self.shared(); p.say(op='moved', grant=p.grant, tab=7, origin='https://evil.example', marks=ANNA); until(lambda: self.tabs.view()['state'] == 'ended'); self.refused('another site', 'ended'); self.assertEqual(p.hear('end')['grant'], p.grant)
    def test_another_account(self):
        for marks, says in ((BEN, 'another account'), (dict(state='out'), 'signed out'), (dict(state='unknown'), 'cannot tell'), (dict(state='in'), 'cannot tell'), (None, 'cannot tell')):
            p = self.shared(); p.say(op='moved', grant=p.grant, tab=7, origin=SHOP, marks=marks); until(lambda: self.tabs.view()['state'] == 'suspended'); self.assertIn(says, self.tabs.view()['why']); self.assertIn(says, p.hear('state')['why'])
            out = self.reading(); p.answer(**dict(PAGE, marks=marks)); e = out(); self.assertIsInstance(e, T.Refused, 'the page of another account was read'); self.assertEqual(e.code, 'suspended')
            out = self.reading(); p.answer(**PAGE); self.assertIn('WH-1000XM5', out()['text'], 'back in the first account it goes on'); self.assertEqual(self.tabs.view()['state'], 'on')
    def test_sums_of_the_account(self):
        d = T.differs; both = dict(state='named', name='a' * 32, mail='c' * 32); self.assertEqual(d(both, ANNA), ''); self.assertEqual(d(both, dict(state='named', mail='c' * 32)), ''); self.assertEqual(d(both, dict(both, mail='d' * 32)), 'other'); self.assertEqual(d(ANNA, dict(state='named', mail='c' * 32)), 'unsure')
        self.assertEqual(d(dict(state='out'), ANNA), 'other'); self.assertEqual(d(dict(state='out'), dict(state='unknown')), ''); self.assertEqual(d(dict(state='unknown'), ANNA), 'new'); self.assertEqual(d(dict(state='in'), ANNA), ''); self.assertEqual(d(dict(state='in'), dict(state='out')), 'out')
    def test_a_name_that_comes_later_binds(self):
        p = self.shared(marks=dict(state='in')); out = self.reading(); p.answer(**PAGE); out(); out = self.reading(); p.answer(**dict(PAGE, marks=BEN)); self.assertEqual(out().code, 'suspended')
    def test_somebody_who_signs_in_later_is_asked_about(self):
        for first in ('unknown', 'in'):
            for between in (dict(marks=dict(state='out'), account='out'), dict(private='password')):
                with self.subTest(first=first, between=between):
                    p = self.shared(marks=dict(state=first)); out = self.reading(); p.answer(**between); out(); out = self.reading(); p.answer(**dict(PAGE, marks=BEN)); v = out(); self.assertEqual(getattr(v, 'code', v), 'suspended'); self.assertIn('Somebody may have signed in', str(v))
                    self.tabs.stop()
        p = self.shared(marks=dict(state='unknown')); out = self.reading(); p.answer(private='password'); out(); out = self.reading(); p.answer(**dict(PAGE, marks=dict(state='unknown'))); self.assertEqual(getattr(out(), 'code', ''), 'suspended')   # somebody may have signed in there
    def test_an_account_that_was_not_there_before(self):
        """A tab shared while the page named no account: the first one that shows up is asked about, and it stays so on the pages after it."""
        for first, then in (('unknown', BEN), ('unknown', dict(state='in')), ('out', BEN), ('out', dict(state='in'))):
            for way in ('answer', 'moved'):
                with self.subTest(first=first, then=then['state'], way=way):
                    p = self.shared(marks=dict(state=first))
                    if way == 'moved': p.say(op='moved', grant=p.grant, tab=7, origin=SHOP, marks=then); until(lambda: self.tabs.view()['state'] == 'suspended')
                    else: out = self.reading(); p.answer(**dict(PAGE, marks=then)); self.assertEqual(getattr(out(), 'code', ''), 'suspended')
                    for later in (dict(state='unknown'), then): out = self.reading(); p.answer(**dict(PAGE, marks=later)); self.assertEqual(getattr(out(), 'code', ''), 'suspended', later)
                    self.tabs.stop(); p.close(); until(lambda: not self.tabs.links)
        for state in ('unknown', 'in', 'out'):   # nothing happened: it goes on
            p = self.shared(marks=dict(state=state))
            for _ in range(3): out = self.reading(); p.answer(**dict(PAGE, marks=dict(state=state))); self.assertIn('text', out())
            self.tabs.stop(); p.close(); until(lambda: not self.tabs.links)
    def test_a_clock_that_is_set_back(self):
        """The half hour is measured by a clock that nobody sets, too, and so are the ten minutes of the question."""
        for minutes, back, on in ((25, 20, True), (31, 20, False), (31, 30.5, False), (45, 45, False), (29, 0, True)):
            with self.subTest(minutes=minutes, back=back):
                p = self.shared(); self.now += 60 * minutes - 60 * back; self.ran += 60 * minutes; self.assertEqual(self.tabs.view()['state'], 'on' if on else 'ended'); self.tabs.stop(); p.close(); until(lambda: not self.tabs.links)
        p = self.shared(); self.now += 1500; self.ran += 1500; self.tabs.view(); self.now -= 1200; self.assertEqual(self.tabs.view()['state'], 'ended')   # it was set back while the tab was shared
        p = self.peer(); self.tabs.ask('t1', 'To look.', 'read', 0); ask = next(m for m in iter(lambda: p.hear('waiting'), 0) if m['ask'])['ask']; self.now += 60; self.ran += 700; self.assertEqual(p.share(ask=ask)['op'], 'no')
    def test_how_long_a_question_waits(self):
        '''As long as the chat shows it, an hour at most. Then neither the chat nor the browser goes on asking.'''
        p = self.peer(); id = self.tabs.ask('t1', 'To look.', 'read', 0); go = lambda s: (setattr(self, 'now', self.now + s), setattr(self, 'ran', self.ran + s))
        for _ in range(5): go(500); self.assertEqual(self.tabs.view('t1', 0)['state'], 'waiting')
        self.assertEqual(p.share()['op'], 'granted'); self.tabs.stop()
        id = self.tabs.ask('t1', 'To look.', 'read', 0); ask = next(m for m in iter(lambda: p.hear('waiting'), 0) if m['ask'])['ask']; go(500); self.tabs.view(); go(200); v = self.tabs.view('t1', 0); self.assertEqual(v['state'], 'none'); self.assertIn('do not ask', v['why'])
        while p.hear('waiting')['ask']: pass
        self.assertEqual(p.share(ask=ask)['op'], 'no'); id = self.tabs.ask('t1', 'To look.', 'read', 0)
        for _ in range(8): go(500); state = self.tabs.view('t1', 0)['state']
        self.assertEqual(state, 'none')
    def test_a_private_step_of_an_unknown_kind_is_one_too(self):
        p = self.shared(); out = self.reading(); p.answer(private='something new', **{k: v for k, v in PAGE.items() if k != 'marks'}); self.assertEqual(out().code, 'private')
    def test_card_numbers_in_names(self):
        card = '4111 1111 1111 1111'; p = self.shared(); out = self.reading()
        p.answer(**dict(PAGE, title='Card ' + card, text='Words here\n [3 button "Card %s"] ' % card, links=[['Visa ' + card, SHOP + '/orders'], ['Other', SHOP + '/card/4111111111111111'], ['Your orders', SHOP + '/orders?page=2']])); v = out()
        self.assertNotIn('4111', json.dumps([v['title'], v['links'], v['controls'], v['text']])); self.assertIn(('Your orders', SHOP + '/orders?page=2'), v['links'])
    def test_links_far_down(self):
        p = self.shared(); out = self.reading(); p.answer(**dict(PAGE, links=[['Thing %d' % n, SHOP + '/p/%d' % n] for n in range(600)] + [['Next page', SHOP + '/orders?page=2']])); self.assertIn(('Next page', SHOP + '/orders?page=2'), out()['links'])
    def test_shared_for_opening_pages(self):
        p = self.shared(access='open')
        for op in ('click', 'enter', 'fill'):
            with self.assertRaises(T.Refused) as e: self.tabs._call('t1', 0, 'act', act=op)
            self.assertIn('do not press or type', str(e.exception))
        self.assertFalse([m for m in p.got if m['op'] == 'act'], 'a step went out')
    def test_tab_closed(self):
        p = self.shared(); out = self.reading(); m = p.hear('read'); p.say(op='gone', grant=p.grant, tab=7, why='closed'); self.assertEqual(out().code, 'ended'); p.answer(m, **PAGE); self.refused('was closed', 'ended')
    def test_stopped_in_the_browser(self): p = self.shared(); p.say(op='gone', grant=p.grant, tab=7, why='stopped'); until(lambda: self.tabs.view()['state'] == 'ended'); self.refused('You stopped sharing', 'ended')
    def test_stopped_in_the_app(self):
        p = self.shared(); self.assertFalse(self.tabs.stop('another task')); self.assertTrue(self.tabs.stop('t1')); self.assertEqual(p.hear('end')['grant'], p.grant); self.refused('You stopped sharing', 'ended')
    def test_browser_closed(self): p = self.shared(); out = self.reading(); p.hear('read'); p.close(); self.assertEqual(out().code, 'ended'); self.refused('browser was closed', 'ended')
    def test_app_closed(self): p = self.shared(); self.tabs.close(); self.assertTrue(p.over()); self.refused('', 'ended')
    def test_another_task(self):
        p = self.shared(revision=2); self.refused('something else', 'task', task='t2', revision=2); self.refused('something else', 'task', revision=3); self.refused('something else', 'task'); self.assertEqual(self.tabs.view('t2')['state'], 'none'); out = self.reading(revision=2); p.answer(**PAGE); self.assertIn('orders', out()['text'])
    def test_a_second_tab_ends_the_first(self):
        p = self.shared(); id = self.tabs.ask('t2', 'another thing'); m = p.share(tab=8); self.assertEqual(m['op'], 'granted'); self.assertEqual(self.tabs.wait(id, seconds=2)['state'], 'on'); self.refused('something else', 'task'); self.assertTrue(any(m['op'] == 'end' for m in p.got))
    def test_private_step(self):
        for why in T.PRIVATE:
            p = self.shared(); out = self.reading(); p.answer(private=why); e = out(); self.assertEqual(e.code, 'private'); self.assertIn('I do not look', str(e)); self.assertEqual(self.tabs.view()['state'], 'on'); p.close(); until(lambda: not self.tabs.links)
    def test_card_numbers_and_codes_are_left_out(self):
        p = self.shared(); out = self.reading(); p.answer(**dict(PAGE, text='Paid with 4111 1111 1111 1111\nYour verification code: 482913\nTotal $284.60')); v = out(); self.assertNotIn('4111', v['text']); self.assertNotIn('482913', v['text']); self.assertIn('$284.60', v['text']); self.assertTrue(v['left'])
    def test_half_an_emoji(self): p = self.shared(); out = self.reading(); p.raw(b''); m = p.hear('read'); p.answer(m, **dict(PAGE, text='Order \ud83d here')); out()['text'].encode()
    def test_reads_only(self):
        p = self.shared()
        with self.assertRaises(T.Refused) as e: self.tabs.act('click', dict(number='3'), 't1', lambda **k: (True, False, ''), threading.Event())
        self.assertIn('only for reading', str(e.exception))
        with self.assertRaises(T.Refused): self.tabs._call('t1', 0, 'act', act='click')
        out = self.reading(); p.hear('read'); self.assertFalse([m for m in p.got if m['op'] == 'act'], 'a step went out'); self.tabs.stop(); out()


class Acting(Case):
    """Steps in the tab go through browse.py and gate.py. The browser side is made up."""
    def start(self, page, yes=True, **k):
        self.asked = []; self.sent = []; self.page = page; p = self.shared('fill'); self.stop = threading.Event(); G = runpy.run_path(str(HERE / 'gate.py')); self.lines = []
        journal = types.SimpleNamespace(write=lambda run, **line: self.lines.append(line)); self.gate = G['Gate'](self.stop, journal, 1, **k); self.G = G
        def serve():
            with contextlib.suppress(T.Cut, OSError):
                while True:
                    m = p.hear()
                    if m['op'] not in ('read', 'act'): continue
                    self.sent.append(m); v = self.page(m) if m['op'] == 'act' else {}; p.answer(m, **{**dict(at=SHOP + '/cart', origin=SHOP, marks=ANNA, title='Cart'), **v})
        threading.Thread(target=serve, daemon=True).start()
        def ask(**shown): self.asked.append(shown); return yes, False, ''
        self.ask = ask; return lambda op, **args: self.tabs.act(op, args, 't1', self.ask, self.stop, gate=self.gate)
    FIELD = dict(kind='text field', label='Discount code', secret=False, value='', near=['', ''])
    def shop(self, d, does=lambda m: dict(ok=True, now='')):
        text = ' [4 %s "%s"] ' % (d['kind'], d['label'])
        return lambda m: dict(text='The cart' + text, links=[], frames=[]) if m['act'] == 'read' else (dict(gone=True) if not m['ref'] else d) if m['act'] == 'describe' else does(m)
    def steps(self): return [m['act'] for m in self.sent if m.get('act') not in ('read', 'describe')]
    def test_typing_asks_and_is_recorded(self):
        held = ['']; d = dict(self.FIELD)
        def does(m): d['value'] = m['value']; return dict(ok=True)
        act = self.start(self.shop(d, does)); act('read_page'); text, _, _ = act('type_text', number='4', text='SAVE10'); self.assertEqual(self.steps(), ['fill']); self.assertEqual(len(self.asked), 1); self.assertIn('Discount code', str(self.asked[0]['facts'])); self.assertIn('Typed', text)
        self.assertEqual([l['what'] for l in self.lines], ['intent', 'result']); self.assertNotIn('SAVE10', json.dumps(self.lines))
    def test_a_no_sends_nothing(self):
        act = self.start(self.shop(self.FIELD), yes=False); act('read_page')
        for _ in range(2):
            with self.assertRaises(T.Refused) as e: act('type_text', number='4', text='SAVE10')
        self.assertIn('already declined', str(e.exception)); self.assertEqual((self.steps(), len(self.asked)), ([], 1))
    def test_no_way_around_the_gate(self):
        act = self.start(self.shop(self.FIELD), actions=0); act('read_page')
        with self.assertRaises(T.Refused) as e: act('type_text', number='4', text='x')
        self.assertIn('used all its 0 steps', str(e.exception)); self.assertEqual(self.steps(), []); self.stop.set()
        with self.assertRaises(T.Refused): act('read_page')
    def test_what_pays_is_not_pressed(self):
        act = self.start(self.shop(dict(kind='button', label='Continue', to=SHOP + '/pay', submit=True, near=['', '']), lambda m: dict(pays=True))); act('read_page')
        with self.assertRaises(T.Refused) as e: act('click', number='4')
        self.assertIn('Only you press it', str(e.exception)); self.assertEqual(self.lines[-1]['state'], 'canceled')
    def test_what_is_not_known_is_left_to_the_person(self):
        act = self.start(self.shop(dict(kind='button', label='Continue', to=SHOP + '/x', submit=True, near=['', '']), lambda m: dict(left=True))); act('read_page')
        with self.assertRaises(T.Refused) as e: act('click', number='4')
        self.assertIn('only you press it', str(e.exception)); self.assertEqual(self.lines[-1]['state'], 'canceled')
    def test_the_button_from_the_cart_to_the_next_page(self):
        """Asked for by itself with what it does. The browser says whether it is one, before the question and at the press; an answer that does not say so is a no."""
        d = dict(kind='button', label='Checkout', to=SHOP + '/checkout', submit=True, near=['', ''], leads=True); act = self.start(self.shop(d)); act('read_page')
        act('checkout', number='4', things=['Headphones, black']); self.assertEqual(self.steps(), ['click']); self.assertEqual([m['value'] for m in self.sent if m.get('act') == 'click' or m.get('act') == 'describe' and m['ref']][:2], ['checkout\nHeadphones, black'] * 2)
        self.assertEqual([(a['note'], a.get('always')) for a in self.asked], [(T.ONWARD, None)])
        n = len(self.sent); self.assertIsNone(self.tabs.grant.hand.w.onward); act('click', number='4'); self.assertFalse([m for m in self.sent[n:] if m.get('value')], 'an ordinary press was sent as this one')
    def test_the_button_from_the_cart_is_refused(self):
        plain = dict(kind='button', label='Checkout', to=SHOP + '/checkout', submit=True, near=['', ''])
        for d in (plain, dict(plain, leads='yes'), dict(pays=True), dict(left=True)):
            with self.subTest(d=d):
                act = self.start(self.shop(d) if 'kind' in d else (lambda m, d=d: dict(text='The cart [4 button "Checkout"] ', links=[], frames=[]) if m['act'] == 'read' else dict(gone=True) if not m['ref'] else d)); act('read_page')
                with self.assertRaises(T.Refused) as e: act('checkout', number='4', things=['Headphones'])
                self.assertEqual(str(e.exception), T.STAYS); self.assertEqual((self.steps(), self.asked), ([], [])); self.tabs.stop()
        act = self.start(self.shop(dict(plain, leads=True), lambda m: dict(pays=True))); act('read_page')
        with self.assertRaises(T.Refused) as e: act('checkout', number='4', things=['Headphones'])
        self.assertEqual(str(e.exception), T.STAYS); self.assertEqual(self.lines[-1]['state'], 'canceled')
    def test_addresses(self):
        act = self.start(self.shop(self.FIELD)); act('read_page')
        for a in ('https://other.example/', 'https://sub.shop.example/orders', SHOP + '/buy/now', SHOP + '/checkout/place-order', SHOP + '/cart?action=placeorder', SHOP + '/cart?do=buy_now', SHOP + '/x?step=place%2Dorder', SHOP + '/cart#/place-order'):
            with self.assertRaises(T.Refused): act('open_page', address=a)
        self.assertEqual(self.steps(), []); act('open_page', address=SHOP + '/orders'); self.assertEqual(self.steps(), ['open']); self.assertEqual(self.sent[-3]['url'] if self.sent[-3].get('url') else next(m['url'] for m in self.sent if m['act'] == 'open'), SHOP + '/orders')
    def test_what_is_wrong_is_told_in_a_word_too(self):
        """fault says it for the program, so that it asks for what helps: also after a step, and when the browser says that a page did not load."""
        for marks, word in ((dict(state='out'), 'out'), (dict(state='unknown'), 'unsure'), (BEN, 'other')):
            with self.subTest(word):
                act = self.start(self.shop(self.FIELD, lambda m: dict(account=word, marks=marks))); act('read_page')
                with self.assertRaises(T.Refused) as e: act('open_page', address=SHOP + '/orders')
                self.assertEqual((e.exception.code, e.exception.fault), ('suspended', word)); self.tabs.stop(); self.peers[-1].close(); until(lambda: not self.tabs.links)
        self.assertIn('This page shows no name', T.again('unsure'))
        p = self.shared(); p.say(op='gone', grant=p.grant, why='lost'); until(lambda: self.tabs.view()['state'] == 'ended'); why = self.tabs.view()['why']; self.assertIn('could not be loaded', why); self.assertIn('once more', why)
    def test_a_step_that_went_out_is_told_as_one(self):
        """What was pressed may lie in the cart, whatever became of the page or the tab after it. sent says so; what never went out does not."""
        d = dict(kind='button', label='Add to cart', to=SHOP + '/add', submit=True, near=['', '']); late = dict(marks=dict(state='unknown'))
        after = dict(another=lambda m: dict(ok=True, marks=BEN), nobody=lambda m: dict(ok=True, **late), none=lambda m: dict(ok=True, marks=None), gone=lambda m: dict(ok=True, lost=True), closed=lambda m: (self.peers[-1].say(op='gone', grant=self.peers[-1].grant, tab=7, why='closed'), dict(ok=True))[1])
        def over(): self.tabs.stop(); self.peers[-1].close(); until(lambda: not self.tabs.links)
        for what, does in after.items():
            with self.subTest(after=what):
                act = self.start(self.shop(d, does)); act('read_page')
                with self.assertRaises(T.Refused) as e: act('click', number='4')
                self.assertTrue(e.exception.sent, (what, str(e.exception)))
                over()
        pressed = []; page = self.shop(d, lambda m: (pressed.append(1), dict(ok=True))[1]); act = self.start(lambda m: dict(private='password') if pressed and m['act'] == 'read' else page(m)); act('read_page')   # the page after it asks for a password
        try: act('click', number='4')
        except T.Refused as e: self.assertTrue(e.sent, str(e))
        over()
        for what, does in dict(pays=lambda m: dict(pays=True), left=lambda m: dict(left=True), changed=lambda m: dict(changed=True), covered=lambda m: dict(covered=True), signed_out=lambda m: dict(account='out', marks=dict(state='out')), private=lambda m: dict(private='card')).items():
            with self.subTest(before=what):
                act = self.start(self.shop(d, does)); act('read_page')
                with self.assertRaises(T.Refused) as e: act('click', number='4')
                self.assertFalse(e.exception.sent, (what, str(e.exception)))
                over()
    def test_flight_mode(self):
        act = self.start(self.shop(self.FIELD)); act('read_page'); self.tabs.grounded = lambda: True
        with self.assertRaises(T.Refused) as e: act('open_page', address=SHOP + '/orders')
        self.assertIn('Flight mode', str(e.exception)); self.assertEqual(self.steps(), [])
    def test_another_account_before_a_step(self):
        act = self.start(self.shop(self.FIELD, lambda m: dict(account='other', marks=BEN))); act('read_page')
        with self.assertRaises(T.Refused) as e: act('type_text', number='4', text='x')
        self.assertIn('another account', str(e.exception)); self.assertEqual(self.lines[-1]['state'], 'canceled'); n = len(self.sent)
        with self.assertRaises(T.Refused): act('read_page')
        self.assertEqual(len(self.sent), n, 'a suspended tab was used')
    def test_ended_in_the_middle_is_not_called_undone(self):
        def does(m): self.tabs.stop('t1'); return dict(ok=True)
        act = self.start(self.shop(self.FIELD, does)); act('read_page')
        with self.assertRaises(T.Refused): act('type_text', number='4', text='x')
        self.assertEqual(self.lines[-1]['state'], 'unknown')


class Program(Case):
    """The real program between the browser and the app (tab/DENBOX Tab.app), copied beside the door as an installation does it."""
    def setUp(self): super().setUp(); self.program, self.extension = T.place(self.at, APP, HERE / 'extension')
    def run_(self, *a, **k): return subprocess.Popen([str(self.program), *a], stdin=-1, stdout=-1, stderr=-1, **k)
    def talk(self, p): return types.SimpleNamespace(recv=lambda n: os.read(p.stdout.fileno(), n), sendall=lambda d: (p.stdin.write(d), p.stdin.flush()))
    def end(self, p): p.stdin.close(); self.assertEqual(p.wait(5), 0); p.stdout.close(); p.stderr.close()
    def test_messages_go_through(self):
        p = self.run_(T.ORIGIN); io = self.talk(p); io.sendall(T.frame(dict(op='hello', v=1, version='x', n=1))); self.assertEqual(T.receive(io), dict(op='waiting', ask=None, n=1)); until(lambda: self.tabs.links); self.tabs.ask('t', 'Größe'); self.assertEqual(T.receive(io)['ask']['purpose'], 'Größe'); self.end(p); until(lambda: not self.tabs.links)
    def test_windows_gives_a_second_argument(self): p = self.run_(T.ORIGIN, '--parent-window=5'); io = self.talk(p); io.sendall(T.frame(dict(op='hello', v=1, n=1))); self.assertEqual(T.receive(io)['op'], 'waiting'); self.end(p)
    def test_wrong_origin(self):
        for a in ([], ['chrome-extension://%s/' % ('a' * 32)], [T.ORIGIN[:-1]], [T.ORIGIN + 'x'], ['https://shop.example/'], ['--parent-window=5', T.ORIGIN]):
            p = self.run_(*a); out, _ = p.communicate(timeout=5); self.assertEqual((p.returncode, out), (2, b''), a)
        self.assertFalse(self.tabs.links)
    def said(self): p = self.run_(T.ORIGIN); v = T.receive(self.talk(p)); self.end(p); return v['op']
    def test_app_not_running(self): self.tabs.close(); self.assertEqual(self.said(), 'away')
    def test_somebody_else_behind_the_door(self):
        self.tabs.close(); T.word(self.at); s = socket.socket(socket.AF_UNIX); s.bind(str(self.at / 'door')); s.listen(1); got = []
        def fake():
            c, _ = s.accept(); c.sendall(bytes(32)); got.append(T.exactly(c, 64)); c.sendall(bytes(32)); c.close()
        threading.Thread(target=fake, daemon=True).start(); self.assertEqual(self.said(), 'stranger'); s.close(); self.assertNotIn((self.at / 'word').read_bytes(), got[0])
    def test_secret_that_others_can_read(self):
        os.chmod(self.at / 'word', 0o644); self.assertEqual(self.said(), 'stranger'); (self.at / 'word').write_bytes(b'short'); os.chmod(self.at / 'word', 0o600); self.assertEqual(self.said(), 'stranger')
        (self.at / 'word').unlink(); (self.at / 'word').symlink_to('/etc/hosts'); self.assertEqual(self.said(), 'away')
    def test_too_long_or_cut(self):
        for data in (struct.pack('=I', T.MOST + 1) + b'x' * 50, struct.pack('=I', 0), struct.pack('=I', 90) + b'{'):
            p = self.run_(T.ORIGIN); io = self.talk(p); io.sendall(T.frame(dict(op='hello', v=1, n=1))); T.receive(io); until(lambda: self.tabs.links); io.sendall(data); p.stdin.close(); self.assertEqual(p.wait(5), 0); p.stdout.close(); p.stderr.close(); until(lambda: not self.tabs.links)
    def test_the_longest_message(self):
        p = self.run_(T.ORIGIN); io = self.talk(p); io.sendall(T.frame(dict(op='hello', v=1, n=1))); T.receive(io); until(lambda: self.tabs.links); fits = dict(op='x', n=2, a=''); fits['a'] = 'x' * (T.MOST - len(T.frame(fits)) + 4); self.assertEqual(len(T.frame(fits)), T.MOST + 4); io.sendall(T.frame(fits)); self.tabs.ask('t', 'still there'); self.assertEqual(T.receive(io)['ask']['purpose'], 'still there'); self.end(p)
    def test_signed_and_in_one_piece(self):
        for app in (APP, self.at / APP.name): self.assertEqual(subprocess.run(['codesign', '--verify', '--strict', app], capture_output=True).returncode, 0)
        i = plistlib.loads((APP / 'Contents/Info.plist').read_bytes()); self.assertEqual((i['CFBundleIdentifier'], i['LSUIElement']), ('local.denbox.tab', True)); self.assertIn('for h in browser control microphone tab; do', (HERE / 'package/build.command').read_text())
        self.assertIn(T.ORIGIN, (HERE / 'tab/main.swift').read_text()); self.assertIn(T.ORIGIN.encode(), (APP / 'Contents/MacOS/DENBOX Tab').read_bytes(), 'the built program is for another extension')


class Joining(unittest.TestCase):
    """The host manifest goes where the caller says, and only there."""
    def setUp(self): self.dir = tempfile.TemporaryDirectory(); self.at = pathlib.Path(self.dir.name).resolve(); self.program, self.extension = T.place(self.at / 'tab', APP, HERE / 'extension')
    def tearDown(self): self.dir.cleanup()
    def test_places(self):
        self.assertEqual(T.places(self.at), {}); (self.at / 'Google/Chrome').mkdir(parents=True); (self.at / 'Microsoft Edge').mkdir()
        self.assertEqual(T.places(self.at), dict(chrome=('Google Chrome', self.at / 'Google/Chrome/NativeMessagingHosts'), edge=('Microsoft Edge', self.at / 'Microsoft Edge/NativeMessagingHosts')))
    def test_there_and_back(self):
        into = self.at / 'NativeMessagingHosts'; self.assertEqual(T.installed(into, self.program), 'no'); file = T.install(into, self.program); v = json.loads(file.read_text()); self.assertEqual(file.name, 'local.denbox.tab.json')
        self.assertEqual(v, dict(name='local.denbox.tab', description=T.MADE, path=str(self.program), type='stdio', allowed_origins=[T.ORIGIN])); self.assertTrue(os.access(v['path'], os.X_OK)); self.assertEqual(T.installed(into, self.program), 'yes'); self.assertEqual(T.installed(into, '/other'), 'old')
        T.install(into, self.program); self.assertEqual([f.name for f in into.iterdir()], ['local.denbox.tab.json']); self.assertTrue(T.remove(into)); self.assertFalse(T.remove(into)); self.assertEqual(list(into.iterdir()), [])
    def test_what_is_not_ours_stays(self):
        into = self.at / 'N'; into.mkdir(); f = into / 'local.denbox.tab.json'; f.write_text('{"name":"other"}'); self.assertFalse(T.remove(into)); self.assertTrue(f.exists()); f.unlink(); f.symlink_to(self.at / 'x'); self.assertRaises(T.Refused, T.install, into, self.program); self.assertFalse(T.remove(into))
        self.assertRaises(T.Refused, T.install, into, 'relative/program'); self.assertRaises(T.Refused, T.install, into, self.at / 'missing')
    def test_browser_that_is_not_there(self): self.assertRaises(OSError, T.install, self.at / 'No Browser/NativeMessagingHosts', self.program)
    def test_placed_again_only_when_changed(self):
        was = self.program.stat().st_ino; T.place(self.at / 'tab', APP, HERE / 'extension'); self.assertEqual(self.program.stat().st_ino, was); (self.extension / 'worker.js').write_text('changed'); T.place(self.at / 'tab', APP, HERE / 'extension')
        self.assertEqual((self.extension / 'worker.js').read_bytes(), (HERE / 'extension/worker.js').read_bytes()); self.assertEqual(sorted(f.name for f in (self.at / 'tab').iterdir()), ['DENBOX Tab.app', 'extension'])
    def test_windows_registry(self):
        keys = {}
        class Key:
            def __init__(self, at): self.at = at
            def __enter__(self): return self
            def __exit__(self, *a): pass
        def gone(root, at):
            if keys.pop((root, at), None) is None: raise FileNotFoundError
        reg = types.SimpleNamespace(HKEY_CURRENT_USER='HKCU', KEY_WRITE=1, REG_SZ=1, CreateKeyEx=lambda root, at, a, b: Key((root, at)), SetValueEx=lambda k, name, a, kind, v: keys.__setitem__(k.at, (name, v)), DeleteKey=gone)
        T.register(reg, 'chrome', r'C:\x\host.json'); T.register(reg, 'edge', r'C:\x\host.json'); self.assertEqual(keys, {('HKCU', r'SOFTWARE\Google\Chrome\NativeMessagingHosts\local.denbox.tab'): ('', r'C:\x\host.json'), ('HKCU', r'SOFTWARE\Microsoft\Edge\NativeMessagingHosts\local.denbox.tab'): ('', r'C:\x\host.json')})
        self.assertTrue(T.register(reg, 'chrome')); self.assertFalse(T.register(reg, 'chrome')); self.assertEqual(len(keys), 1)


class Shared(unittest.TestCase):
    def test_no_macos_at_the_top(self):
        import ast
        for n in ast.parse((HERE / 'tabshare.py').read_text()).body:
            if isinstance(n, (ast.Import, ast.ImportFrom)): self.assertFalse({a.name.split('.')[0] for a in n.names} & {'fcntl', 'pwd', 'grp', 'objc', 'AppKit', 'socket', 'select', 'winreg', 'resource'}, ast.dump(n))
    def test_addresses(self):
        for a, b in (('https://a:b@x.example/p;jsessionid=9?page=2&access_token=5&sid=1#x', 'https://x.example/p?page=2'), ('https://x.example/', 'https://x.example/')): self.assertEqual(T.bare(a), b)
        for a, b in (('https://X.example:443/a', 'https://x.example'), ('http://127.0.0.1:81/', 'http://127.0.0.1:81'), ('javascript:1', ''), ('https://x:99999/', ''), (None, '')): self.assertEqual(T.origin_of(a), b)


if __name__ == '__main__': os.environ['DENBOX_NO_KEYCHAIN'] = '1'; unittest.main(argv=[sys.argv[0], *sys.argv[1:]])
