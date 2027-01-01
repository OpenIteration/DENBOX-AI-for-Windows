"""Which browser may share a tab (tabdesk.py), and what happens when that is taken back: real files in a temporary folder, a real socket, and browsers that this file plays. No folder of a real browser.
build/runtime/bin/python3 -I tests/test_tabdesk.py"""
import json, os, pathlib, runpy, sys, tempfile, threading, time, types, unittest
HERE = pathlib.Path(__file__).resolve().parents[1]; sys.path.insert(0, str(HERE / 'tests')); import test_tabshare as S
D = types.SimpleNamespace(**runpy.run_path(str(HERE / 'tabdesk.py'))); T = D.T; until, SHOP, ANNA, PAGE = S.until, S.SHOP, S.ANNA, S.PAGE


class Peer(S.Peer):
    """A browser. name: what its extension says it is; None for an extension that does not say it yet."""
    def __init__(self, folder, name): super().__init__(folder, hello=False); self.greet(folder); self.say(op='hello', v=1, version='1.0.0', **({'browser': name} if name else {}))
    def greet(self, folder):
        E = S.T; a = E.exactly(self.s, 32); b = os.urandom(32); word = (folder / 'word').read_bytes(); self.s.sendall(b + E.seal(word, b'host', a, b)); E.exactly(self.s, 32)


class Taken(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory(prefix='dd'); at = pathlib.Path(self.dir.name).resolve(); self.at = at / 'shared-tab'; self.peers = []; self.told = []
        where = {k: at / k / 'NativeMessagingHosts' for k in ('chrome', 'edge')}; [w.parent.mkdir() for w in where.values()]; self.where = where; self.names = dict(chrome='Google Chrome', edge='Microsoft Edge')
        self.desk = D.Desk(self.at, HERE / 'tab/DENBOX Tab.app', HERE / 'extension', lambda: {k: (self.names[k], w) for k, w in where.items()}, part=lambda w: self.part(w), told=self.told.append); self.part = T['remove']
    def tearDown(self): [p.close() for p in self.peers]; self.desk.close(); self.dir.cleanup()
    def browser(self, name): p = Peer(self.at, name); self.peers.append(p); return p
    def shared(self, name, *allowed):
        for b in allowed or ('chrome', 'edge'): self.desk.allow(b)
        p = self.browser(name); id = self.desk.tabs.ask('t', 'Look for an order', 'fill'); m = p.share(); self.assertEqual(m['op'], 'granted', m); self.assertEqual(self.desk.tabs.wait(id, seconds=3)['state'], 'on'); return p
    def read(self):
        try: return self.desk.tabs.read('t')
        except Exception as e: return e
    def test_the_tab_of_that_browser_ends_at_once(self):
        for name in ('chrome', 'edge', None):
            with self.subTest(name=name):
                p = self.shared(name); v = self.desk.forbid(name or 'chrome'); s = self.desk.tabs.view(); self.assertEqual((s['state'], v['now']['state']), ('ended', 'ended')); self.assertIn('took back', s['why']); self.assertEqual(self.read().code, 'ended')
                self.assertTrue(p.over(), 'the connection went on'); self.assertEqual([b['on'] for b in v['browsers'] if b['id'] == (name or 'chrome')], [False]); self.assertEqual(self.told[-1]['state'], 'ended')
    def test_the_browser_hears_it(self):
        p = self.shared('edge'); self.desk.forbid('edge'); got = []
        try:
            while True: got.append(p.hear())
        except Exception: pass
        self.assertIn('end', [m['op'] for m in got])
    def test_the_tab_of_the_other_browser_stays(self):
        p = self.shared('edge'); self.desk.forbid('chrome'); self.assertEqual(self.desk.tabs.view()['state'], 'on'); out = []; t = threading.Thread(target=lambda: out.append(self.read()), daemon=True); t.start(); p.answer(**PAGE); t.join(5); self.assertIn('text', out[0])
        self.desk.forbid('edge'); self.assertEqual(self.desk.tabs.view()['state'], 'ended'); self.assertFalse(self.desk.listens)
    def test_a_page_that_is_just_read_does_not_come_out(self):
        p = self.shared('chrome'); out = []; t = threading.Thread(target=lambda: out.append(self.read()), daemon=True); t.start(); m = p.hear('read'); self.desk.forbid('chrome')
        try: p.answer(m, **PAGE)
        except OSError: pass
        t.join(5); self.assertEqual(getattr(out[0], 'code', out[0]), 'ended')
    def test_a_browser_that_is_not_allowed_is_not_let_in(self):
        self.desk.allow('chrome'); p = self.browser('edge'); self.assertEqual(p.hear()['op'], 'off'); self.assertTrue(p.over()); self.assertFalse(self.desk.tabs.links)
        q = self.shared('chrome', 'chrome'); self.desk.forbid('chrome'); self.assertTrue(q.over()); self.desk.allow('chrome'); r = self.browser('chrome'); until(lambda: self.desk.tabs.links); self.assertEqual(self.desk.tabs.view()['state'], 'ended', 'the old yes came back')
    def test_an_entry_that_stays_is_said(self):
        def stuck(where): raise PermissionError('made up')
        for part in (stuck, lambda where: False):
            p = self.shared('edge'); self.part = part
            with self.assertRaises(T['Refused']) as e: self.desk.forbid('edge')
            self.assertIn('could not be removed', str(e.exception)); self.assertIn('Microsoft Edge', str(e.exception)); self.assertEqual(self.desk.tabs.view()['state'], 'ended'); self.assertTrue(p.over()); self.part = T['remove']
    def test_a_browser_that_does_not_exist(self): p = self.shared('chrome'); self.desk.forbid('safari'); self.assertEqual(self.desk.tabs.view()['state'], 'on')


if __name__ == '__main__': unittest.main()
