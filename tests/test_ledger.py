"""The ledger (service/ledger.py, byte for byte the Mac's) as this system runs it, with real files, real programs beside each other and real ends by force, and what the service does with it (service/effects.py).
How a task in a window writes into it: test_compcontrol.py."""
import contextlib, os, pathlib, subprocess, sys, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / 'service'), str(ROOT / 'upstream')]
import backup, effects

L = effects.L
A = L['digest']('one thing')
OTHER = "import sys, pathlib; sys.path[:0] = sys.argv[1:3]; import effects; L = effects.L; l = L['Ledger'](pathlib.Path(sys.argv[3])); d = L['digest']('one thing')\n"


class Files(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(prefix='ledger-'); self.addCleanup(t.cleanup); self.home = pathlib.Path(t.name); self.path = self.home / effects.FILE
        self.addCleanup(os.chdir, os.getcwd()); os.chdir(self.home)

    def book(self, *a, **k): b = effects.opened(*(a or ([1],)), **k); self.addCleanup(effects.closed, b); return b

    def other(self, code, *a):
        p = subprocess.Popen([sys.executable, '-X', 'utf8', '-B', '-c', OTHER + code, str(ROOT / 'service'), str(ROOT / 'upstream'), str(self.path), *map(str, a)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        def over(): p.kill(); p.wait(30); p.stdin.close(); p.stdout.close()
        self.addCleanup(over); return p

    def test_ended_by_force(self):
        """A program that goes on is not taken for one that has ended; ended by force in the middle, its step is unknown and is written so once."""
        p = self.other("print(l.begin('app', 'Press', d, 'gate:1', 1), flush=True); sys.stdin.read()"); id = p.stdout.readline().strip(); b = self.book(); self.assertEqual(b.of(id)['state'], 'executing')
        p.kill(); p.wait(30); self.assertEqual(b.of(id)['state'], 'unknown'); self.assertEqual([r['id'] for r in b.wake()], [id]); self.assertEqual((b.wake(), self.book().of(id)['state']), ([], 'unknown'))
        self.assertEqual([p.name for p in self.path.parent.glob('*.on')], ['ledger.jsonl.%s.on' % b.me] if b.mine else [])

    def test_two_programs_at_once(self):
        ps = [self.other("print(1, flush=True); sys.stdin.readline()\nfor n in range(40): i = l.begin('app', 'x', d, 'gate:%s-%d' % (sys.argv[4], n), 1); l.confirm(i, L['proof']('control', 's'))\nprint(2, flush=True)", k) for k in 'ab']
        for p in ps: p.stdout.readline()
        for p in ps: p.stdin.write('\n'); p.stdin.flush()
        self.assertEqual([p.stdout.readline().strip() for p in ps], ['2', '2']); b = self.book(); self.assertEqual((len(b.all()), {r['state'] for r in b.all()}, b.damaged()), (80, {'confirmed'}, 0))

    def test_the_same_order_goes_out_once(self):
        ps = [self.other("print(1, flush=True); sys.stdin.readline()\ntry: l.begin('order', 'x', d, 'button:' + sys.argv[4], 1); print('sent', flush=True)\nexcept L['Refused']: print('no', flush=True)\nsys.stdin.readline()", k) for k in 'ab']
        for p in ps: p.stdout.readline()
        for p in ps: p.stdin.write('\n'); p.stdin.flush()
        self.assertEqual(sorted(p.stdout.readline().strip() for p in ps), ['no', 'sent'])

    def test_damaged(self):
        b = self.book(); i = effects.begin(b, 1, False, 's', 'Press “Bold”', 'x', 'button:1'); effects.end(b, i, 'verified', 'on'); effects.closed(b); raw = self.path.read_bytes(); self.assertNotIn(b'\r', raw)
        for cut in range(0, len(raw), 7):
            self.path.write_bytes(raw[:cut] + bytes([raw[cut] ^ 1]) + raw[cut + 1:]); now = self.book([1]); effects.closed(now)
            self.assertTrue(now.damaged() or not now.of(i) or now.of(i)['state'] == 'confirmed', cut)
            if now.damaged():
                with self.assertRaises(L['Refused']): now.begin('order', 'x', A, 'button:9')

    def test_nothing_done_leaves_no_file(self):
        b = self.book([1]); effects.forget(b, [1]); effects.closed(b); self.assertEqual([*self.home.iterdir()], [])

    def test_start_restore_and_the_end(self):
        b = self.book([1, 2]); one, two, hid = (effects.begin(b, r, h, 's', 'Press “%s”' % r, 'x%s' % r, 'button:%s' % r) for r, h in ((1, False), (2, False), (3, True)))
        for i in (one, two, hid): self.assertTrue(effects.end(b, i, 'verified', 'on'))
        effects.closed(b); (self.path.parent / 'other').write_text('x'); names = lambda *a: [r['name'] for r in self.book(*a).all()]
        self.assertEqual(names([1]), ['Press “1”', '', 'A step in a window'], 'only the chats that are there'); self.assertEqual(names([1], True), ['', '', 'A step in a window'], 'the numbers of an older history mean other chats')
        self.assertFalse({*backup.BOOK} & {*backup.FOLDERS, *backup.ALONG}, 'in no backup, and it stays at a restore'); self.assertIn('ledger', backup.groups()['chats'][1])

    def test_words_of_the_host(self):
        b = self.book()
        for n, (state, want) in enumerate(dict(verified='confirmed', failed='failed', missed='failed', refused='failed', held='failed', unknown='unknown', lost='unknown', gone='unknown', odd='unknown').items()):
            i = effects.begin(b, 1, False, 's', 'Press', n, 'gate:%d' % n); self.assertTrue(effects.end(b, i, state, ['said', 'window'])); self.assertEqual(b.of(i)['state'], want, state)
        i = effects.begin(b, 1, False, 's', 'Press', 'z', 'gate:z'); self.assertFalse(effects.end(b, i, 'verified', '')); self.assertEqual(b.of(i)['state'], 'unknown', 'no evidence, no success')
        with self.assertRaises(L['Refused']): effects.begin(b, 1, False, 's', 'Press', 'y', 'gate:z')   # one permission, one step


if __name__ == '__main__': unittest.main()
