"""The record of what was done (service/ledger.py, a file of the Mac app) as Windows has it: several programs at once, one that is ended in the middle, a file that is read while it is written anew; and what is
known about this PC when a message comes (service/nearwin.py). Real files and real other programs of Python; no model, no window, no network."""
import json, os, pathlib, shutil, subprocess, sys, tempfile, time, types, unittest, unittest.mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'service'))
import backup, ledger, ledgerwin, nearwin

OTHER = '''import sys, time; sys.path.insert(0, sys.argv[1])
import ledger
book, who, d = ledger.Ledger(sys.argv[2]), sys.argv[3], ledger.digest('x')
'''


class Folder(unittest.TestCase):
    def setUp(self):
        self.home = pathlib.Path(tempfile.mkdtemp()); self.was = os.getcwd(); os.chdir(self.home); self.books = []
        self.path = self.home / 'ledger' / 'ledger.jsonl'

    def tearDown(self):
        for b in self.books: b.close()
        os.chdir(self.was); shutil.rmtree(self.home)   # on Windows this fails when anything of it is still open

    def book(self, rooms=()): b = ledgerwin.Ledger(rooms); self.books.append(b); return b

    def other(self, code, who='a'):
        p = subprocess.Popen([sys.executable, '-B', '-X', 'utf8', '-c', OTHER + code, str(ROOT / 'service'), str(self.path), who], stdout=subprocess.PIPE, text=True)
        self.addCleanup(p.stdout.close); self.addCleanup(p.wait); self.addCleanup(p.kill); return p


class Record(Folder):
    def test_nothing_is_made_by_a_look(self):
        b = self.book(); b.forget_all([1]); store = types.SimpleNamespace(prefs={}, setting=lambda k, v: self.fail('nothing went out')); b.compare(store); b.count(store)
        self.assertEqual((b.all(), b.damaged(), os.listdir()), ([], 0, []))

    def test_a_record_that_is_gone_is_noticed(self):
        """The history knows how many orders went out. An older or an empty record is then one with a gap, and nothing is ordered before the person has looked."""
        prefs = {}; store = types.SimpleNamespace(prefs=prefs, setting=prefs.__setitem__); d = ledger.digest('x')
        b = self.book(); i = b.begin('order', 'x', d, 'button:1'); b.verify(i); b.confirm(i, ledger.proof('shop', 's')); b.count(store); self.assertEqual(prefs['sent.count'].split()[0], '1'); b.close()
        b = self.book(); b.compare(store); self.assertEqual(b.damaged(), 0, 'an ordinary start raises no doubt'); b.close()
        shutil.rmtree('ledger'); b = self.book(); b.compare(store); self.assertGreater(b.damaged(), 0)
        with self.assertRaises(ledger.Doubt): b.begin('order', 'y', ledger.digest('y'), 'button:2')
        b.settle(ledger.digest('y'), 'button:3'); self.assertTrue(b.begin('order', 'y', ledger.digest('y'), 'button:4'), 'after the person has looked, for just this one')

    def test_one_file_without_the_other(self):
        b = self.book(); b.begin('order', 'x', ledger.digest('x'), 'button:1'); b.close(); os.unlink(self.path)
        b = self.book(); self.assertEqual([r['state'] for r in b.all()], ['unknown']); self.assertGreater(b.damaged(), 0)

    def test_two_programs_write_at_once(self):
        ps = [self.other("for n in range(40): i = book.begin('file', 'x', d, 'gate:%s-%d' % (who, n)); book.confirm(i, ledger.proof('file', 's'))\nprint('done')", w) for w in 'abc']
        self.assertEqual([p.communicate(timeout=120)[0].strip() for p in ps], ['done'] * 3)
        b = self.book(); rows = b.all(); self.assertEqual((len(rows), {r['state'] for r in rows}, b.damaged()), (120, {'confirmed'}, 0))

    def test_only_one_of_two_sends_it(self):
        """The same order from two programs in the same moment: one begins, and the other one hears that it was begun."""
        code = "while time.time() < float(open(sys.argv[2] + '.at').read()): pass\ntry: book.begin('order', 'x', d, 'button:' + who); print('sent')\nexcept ledger.Twice: print('twice')\nsys.stdout.flush(); time.sleep(3)"
        self.path.parent.mkdir(); pathlib.Path(str(self.path) + '.at').write_text(str(time.time() + 3))
        self.assertEqual(sorted(p.communicate(timeout=60)[0].strip() for p in [self.other(code, w) for w in 'ab']), ['sent', 'twice'])

    def test_ended_in_the_middle(self):
        """The other program is ended by force after the step was written down: it is unknown from then on, and the same order is not sent again."""
        p = self.other("print(book.begin('order', 'x', d, 'button:1', 5), flush=True); time.sleep(60)"); id = p.stdout.readline().strip()
        b = self.book([5]); self.assertEqual(b.of(id)['state'], 'executing', 'it lives, so it is still at it')
        p.kill(); p.wait(); self.assertEqual(b.of(id)['state'], 'unknown'); b.close()
        b = self.book([5]); self.assertEqual((b.of(id)['state'], b.of(id)['why'], b.of(id)['name']), ('unknown', 'ended', 'x')); self.assertEqual(list(self.path.parent.glob('*.on')), [])
        with self.assertRaises(ledger.Twice): b.begin('order', 'x', ledger.digest('x'), 'button:2')
        b = self.book([6]); self.assertEqual((b.of(id)['state'], b.of(id)['name']), ('unknown', 'x'), 'the chat is gone; what was ordered and is unknown stays')

    def test_half_a_line(self):
        b = self.book(); i = b.begin('file', 'x', ledger.digest('x'), 'gate:1'); b.confirm(i, ledger.proof('file', 's')); size = self.path.stat().st_size
        with open(self.path, 'ab') as f: f.write(b'{"id":"half')
        b = self.book(); self.assertEqual((b.of(i)['state'], b.damaged()), ('confirmed', 0)); j = b.begin('file', 'y', ledger.digest('y'), 'gate:2')
        raw = self.path.read_bytes(); self.assertNotIn(b'half', raw); self.assertGreater(len(raw), size); self.assertNotIn(b'\r', raw); self.assertEqual(b.of(j)['state'], 'executing')

    def test_written_anew_while_somebody_reads(self):
        b = self.book(); i = b.begin('order', 'x', ledger.digest('x'), 'button:1', 1); b.verify(i); b.confirm(i, ledger.proof('shop', 's'))
        p = self.other("print('here', flush=True); end = time.time() + 60\nwhile time.time() < end and not book.path.with_name('stop').exists():\n    r = book.all(); assert len([x for x in r if x['kind'] == 'order']) == 1 and not book.damaged(), r\nprint('good')"); p.stdout.readline()
        for n in range(15):
            b.begin('app', 'step', ledger.digest('s'), 'gate:%d' % n, 100 + n); b.forget(100 + n)
        (self.path.parent / 'stop').write_text(''); self.assertEqual(p.communicate(timeout=90)[0].strip(), 'good'); self.assertEqual(p.returncode, 0)

    def test_a_record_that_cannot_be_read_stops_no_message_and_every_step(self):
        self.path.mkdir(parents=True); b = self.book(); self.assertEqual((b.open(1), b.last(1)), ([], None))
        for do in (b.all, lambda: b.before('order', ledger.digest('x')), lambda: ledgerwin.Step(b, 'press', 'Cards', 'button:1', room=1)):
            with self.assertRaises((ledger.Refused, OSError)): do()

    def test_the_folder_can_go(self):
        b = self.book(); b.begin('file', 'x', ledger.digest('x'), 'gate:1'); self.assertEqual(len(list(self.path.parent.glob('*.on'))), 1)
        b.close(); self.assertEqual(list(self.path.parent.glob('*.on')), []); shutil.rmtree(self.path.parent); b.close()

    def test_how_a_step_ends(self):
        b = self.book(); n = iter(range(99)); end = lambda state: (s := ledgerwin.Step(b, 'press', 'Cards', 'gate:%d' % next(n), room=1, task='win:1'), s.ends(state, 'seen'), b.of(s.id)['state'])[2]
        self.assertEqual({s: end(s) for s in ('verified', 'missed', 'refused', 'held', 'unsent', 'failed', 'unknown', 'lost', 'something new')},
                         dict(verified='confirmed', missed='failed', refused='failed', held='failed', unsent='failed', failed='failed', unknown='unknown', lost='unknown') | {'something new': 'unknown'})

        with self.assertRaises(ledger.Refused): ledgerwin.Step(b, 'press', 'Cards', 'gate:0', room=1)   # one permission, one step

    def test_an_end_that_cannot_be_written_down_counts_as_unknown(self):
        b = self.book(); s = ledgerwin.Step(b, 'press', 'Cards', 'button:1', room=1, task='win:1')
        with unittest.mock.patch.object(ledger.Ledger, 'confirm', side_effect=ledger.Unwritten('no')): self.assertFalse(s.ends('verified', 'on'))
        self.assertEqual((b.of(s.id)['state'], [r['id'] for r in b.task(ledgerwin.task(1))]), ('unknown', [s.id])); self.assertIsNone(ledgerwin.task(None))

    def test_a_chat_that_is_not_kept_and_a_history_that_was_put_back(self):
        b = self.book([1, 2]); one, two, hid = (ledgerwin.Step(b, 'press', 'Cards %d' % n, 'button:%d' % n, room=n, hidden=n == 3) for n in (1, 2, 3)); self.assertEqual([s.ends('verified', 'on') for s in (one, two, hid)], [True] * 3); b.close()
        names = lambda rooms: [r['name'] for r in self.book(rooms).all()]; self.assertEqual(b.of(hid.id)['room'], None)
        self.assertEqual(names([1]), ['Press something in “Cards 1”', '', 'A step in a window'], 'only the chats that are there'); self.assertEqual(names([]), ['', '', 'A step in a window'], 'the numbers of an older history mean other chats')
        self.assertFalse({*backup.BOOK} & {*backup.FOLDERS, *backup.ALONG}, 'in no backup, and it stays at a restore'); self.assertIn('ledger', backup.groups()['chats'][1])

    def test_one_wrong_byte_anywhere_is_seen(self):
        b = self.book(); s = ledgerwin.Step(b, 'press', 'Cards', 'button:1', room=1); s.ends('verified', 'on'); b.close(); raw = self.path.read_bytes()
        for cut in range(0, len(raw), 7):
            self.path.write_bytes(raw[:cut] + bytes([raw[cut] ^ 1]) + raw[cut + 1:]); now = self.book([1]); now.close()
            self.assertTrue(now.damaged() or not now.of(s.id) or now.of(s.id)['state'] == 'confirmed', cut)
            if now.damaged():
                with self.assertRaises(ledger.Refused): now.begin('order', 'x', ledger.digest('x'), 'button:9')


class Near(Folder):
    def test_what_the_host_names(self):
        rows = nearwin.listed(['WINWORD', 'Microsoft Word', '', 'chrome', 'Google Chrome', 'Browsers are not available.', 'odd', '', ''])
        self.assertEqual([(a['bundle'], a['name'], a['names'], a['why'], a['open']) for a in rows],
                         [('exe:winword', 'Microsoft Word', ['Microsoft Word', 'Word'], '', True), ('exe:chrome', 'Google Chrome', ['Chrome', 'Google Chrome'], 'Browsers are not available.', True), ('exe:odd', 'odd', ['odd'], '', True)])
        for bad in (None, [], ['a'], ['a', 'b', '', 'c']): self.assertEqual(nearwin.listed(bad), [])

    def test_the_start_menu(self):
        """Only names are taken from it, and a program that is open is not there twice."""
        menu, data = self.home / 'menu', self.home / 'data'; (menu / 'Office').mkdir(parents=True); (data / 'Packages/Microsoft.WindowsCalculator_8wekyb3d8bbwe').mkdir(parents=True)
        for n in ('Office/Word.lnk', 'Paint 3.lnk', 'Uninstall Paint 3.lnk', 'Paint 3 Help.lnk', 'notes.txt'): (menu / n).write_text('')
        there = nearwin.installed([menu], str(data)); self.assertEqual([(a['name'], a['bundle'], a['open']) for a in there], [('Calculator', 'menu:calculator', False), ('Paint 3', 'menu:paint 3', False), ('Word', 'menu:word', False)])
        open_ = nearwin.listed(['WINWORD', 'Microsoft Word', '']); self.assertEqual([a['bundle'] for a in nearwin.known(open_, there)], ['exe:winword', 'menu:calculator', 'menu:paint 3'])
        self.assertEqual(nearwin.installed([self.home / 'none'], ''), [])


if __name__ == '__main__': unittest.main()
