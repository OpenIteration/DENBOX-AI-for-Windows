"""What lets one tab of the person's own browser be shared, on Windows (service/tabwin.py, docs/CHAT_AGENT.md): the entry of a browser, the folder with the parts, and the named pipe. The browsers, the
program and the people are made up, and the registry is a key of these tests (tests/registry.py). The pipe is one of Windows, so its tests run there only."""
import json, os, pathlib, sys, tempfile, threading, time, unittest, unittest.mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / 'service'), str(ROOT / 'tests')]
import registry, tabwin

T = tabwin.T
KEY = {'chrome': r'Software\Google\Chrome\NativeMessagingHosts\local.denbox.tab', 'edge': r'Software\Microsoft\Edge\NativeMessagingHosts\local.denbox.tab'}
WINDOWS = unittest.skipUnless(sys.platform == 'win32', 'named pipes are a part of Windows')


class Silent:
    """In the place of the pipe where there is none: nobody ever comes."""
    def __init__(self, folder): self.shut = threading.Event()
    def open(self): self.shut.clear()
    def accept(self): self.shut.wait(); return None
    def close(self): self.shut.set()


class Case(unittest.TestCase):
    def setUp(self):
        room = tempfile.TemporaryDirectory(); self.addCleanup(room.cleanup); self.at = pathlib.Path(room.name).resolve()
        made = registry.made(); self.reg = made.__enter__(); self.addCleanup(made.__exit__, None, None, None)
        self.data = self.at / 'data'; self.data.mkdir(); self.folder = self.data / 'shared-tab'
        self.program = self.at / 'app' / 'DENBOX Tab.exe'; self.program.parent.mkdir(); self.program.write_bytes(b'a made-up program')

    def browser(self, exe='chrome.exe', root=None):
        """Installed, as far as Windows is told."""
        f = self.at / exe; f.write_bytes(b''); registry.told(self.reg, root or self.reg.HKEY_CURRENT_USER, tabwin.HERE + exe, str(f)); return f

    def entry(self, browser): return registry.read(self.reg, self.reg.HKEY_CURRENT_USER, KEY[browser])
    def desk(self, folder=None, **k):
        d = tabwin.Desk(folder=folder or self.folder, reg=self.reg, **(dict(listener=Silent) | k)); d.program = self.program; self.addCleanup(d.close); return d


class Entries(Case):
    def test_browsers_are_found_where_windows_has_them(self):
        d = self.desk(); self.assertEqual(d.view()['browsers'], [])
        self.browser(); self.browser('msedge.exe', self.reg.HKEY_LOCAL_MACHINE); self.assertEqual([(b['id'], b['name'], b['on']) for b in d.view()['browsers']], [('chrome', 'Google Chrome', False), ('edge', 'Microsoft Edge', False)])
        (self.at / 'chrome.exe').unlink(); self.assertEqual([b['id'] for b in d.view()['browsers']], ['edge'], 'a browser that was removed is offered')
        registry.told(self.reg, self.reg.HKEY_CURRENT_USER, tabwin.HERE + 'chrome.exe', 5, kind=self.reg.REG_DWORD); self.assertEqual([b['id'] for b in d.view()['browsers']], ['edge'])

    def test_nothing_is_there_before_a_yes(self):
        self.browser(); self.browser('msedge.exe'); d = self.desk(); self.assertFalse(d.begin()); d.view()
        self.assertEqual((self.entry('chrome'), self.entry('edge'), self.folder.exists(), d.listens), (None, None, False, False))

    def test_allowed_and_taken_back(self):
        self.browser(); self.browser('msedge.exe'); d = self.desk(); v = d.allow('chrome'); self.assertEqual([b['on'] for b in v['browsers']], [True, False]); self.assertTrue(d.listens)
        self.assertEqual(self.entry('chrome'), str(self.folder / 'local.denbox.tab.json')); self.assertIsNone(self.entry('edge'), 'the other browser got an entry, too')
        file = json.loads((self.folder / 'local.denbox.tab.json').read_text('utf-8'))
        self.assertEqual((file['name'], file['type'], file['path'], file['allowed_origins']), ('local.denbox.tab', 'stdio', str(self.folder / 'DENBOX Tab.exe'), ['chrome-extension://olgmaoahgoiaikpbdfemgaojonmdcnjj/']))
        self.assertEqual((self.folder / 'DENBOX Tab.exe').read_bytes(), self.program.read_bytes()); self.assertEqual((self.folder / 'extension' / 'manifest.json').read_bytes(), (ROOT / 'upstream/extension/manifest.json').read_bytes())
        d.allow('edge'); d.forbid('chrome'); self.assertIsNone(self.entry('chrome')); self.assertTrue((self.folder / 'local.denbox.tab.json').is_file(), 'the other browser still needs it'); self.assertTrue(d.listens)
        d.forbid('edge'); self.assertIsNone(self.entry('edge')); self.assertFalse((self.folder / 'local.denbox.tab.json').exists()); self.assertFalse(d.listens)

    def test_other_values_stay(self):
        self.browser(); others = {r'Software\Google\Chrome\NativeMessagingHosts\com.example.other': 'C:\\other.json', r'Software\Google\Chrome': 'a value'}
        for k, v in others.items(): registry.told(self.reg, self.reg.HKEY_CURRENT_USER, k, v)
        d = self.desk(); d.allow('chrome'); d.forbid('chrome')
        for k, v in others.items(): self.assertEqual(registry.read(self.reg, self.reg.HKEY_CURRENT_USER, k), v)

    def test_an_entry_of_another_copy_is_not_ours(self):
        """Another DENBOX AI with another data folder, or a test: it counts as not allowed, and it is not taken away."""
        self.browser(); theirs = str(self.at / 'elsewhere' / 'local.denbox.tab.json'); registry.told(self.reg, self.reg.HKEY_CURRENT_USER, KEY['chrome'], theirs); d = self.desk()
        self.assertFalse(d.begin()); self.assertFalse(d.view()['browsers'][0]['on']); d.forbid('chrome'); tabwin.Browsers(self.folder, self.reg).leave(); self.assertEqual(self.entry('chrome'), theirs)
        d.allow('chrome'); self.assertEqual(self.entry('chrome'), str(self.folder / 'local.denbox.tab.json'))

    def test_an_entry_that_cannot_be_taken_back_is_named(self):
        self.browser(); d = self.desk(); d.allow('chrome');
        with unittest.mock.patch.object(d, 'part', side_effect=PermissionError('made up')), self.assertRaises(T['Refused']) as e: d.forbid('chrome')
        self.assertIn('could not be removed', str(e.exception)); self.assertIn(('registry of Windows, under HKEY_CURRENT_USER\\' + KEY['chrome']).lower(), str(e.exception).lower()); self.assertTrue(d.view()['browsers'][0]['on'])
        d.forbid('chrome'); self.assertIsNone(self.entry('chrome'))

    def test_who_may_share_a_tab(self):
        self.browser(); self.browser('msedge.exe'); d = self.desk(); self.assertEqual([d.tabs.may(b) for b in ('chrome', 'edge', '')], [False] * 3)
        d.allow('chrome'); self.assertEqual([d.tabs.may(b) for b in ('chrome', 'edge', '')], [True, False, True]); d.allow('edge'); d.forbid('chrome'); self.assertEqual([d.tabs.may(b) for b in ('chrome', 'edge', '')], [False, True, True])

    def test_a_browser_that_is_not_there(self):
        with self.assertRaises(Exception) as e: self.desk().allow('chrome')
        self.assertIn('not on this computer', str(e.exception)); self.assertIsNone(self.entry('chrome')); self.assertFalse(self.folder.exists())

    def test_the_next_start_and_a_new_version(self):
        self.browser(); d = self.desk(); d.allow('chrome'); d.close(); self.assertFalse(d.listens)
        self.program.write_bytes(b'a newer one'); (self.folder / '.new-old').mkdir(); (self.folder / '.new-old' / 'x').write_text('left behind')
        d = self.desk(); self.assertTrue(d.begin()); self.assertEqual((self.folder / 'DENBOX Tab.exe').read_bytes(), b'a newer one'); self.assertEqual([f.name for f in self.folder.glob('.new-*')], [])

    def test_the_uninstaller_takes_only_ours(self):
        self.browser(); self.browser('msedge.exe'); d = self.desk(); d.allow('chrome'); d.close(); registry.told(self.reg, self.reg.HKEY_CURRENT_USER, KEY['edge'], 'C:\\theirs.json')
        b = tabwin.Browsers(self.folder, self.reg); b.leave(); self.assertEqual((self.entry('chrome'), self.entry('edge')), (None, 'C:\\theirs.json')); self.assertFalse((self.folder / 'local.denbox.tab.json').exists()); b.leave()

    def test_it_ends_before_the_folder_goes(self):
        self.assertTrue(tabwin.ended(self.data)); self.browser(); d = self.desk(); d.allow('chrome'); d.close(); self.assertTrue(tabwin.ended(self.data))

    def test_what_the_pipe_and_the_program_agree_on(self):
        """tab/Program.cs has these as well, and no compiler compares them."""
        text = (ROOT / 'tab' / 'Program.cs').read_text('utf-8')
        for word in (T['ORIGIN'], '"DENBOX.Tab."', 'denbox-tab-1 door\\n', '"denbox-tab-1 " + who + "\\n"', '"host"', '"app"', '1024 * 1024', '"word"', '"away"', '"stranger"'): self.assertIn(word, text)
        self.assertEqual(T['MOST'], 1024 * 1024); self.assertRegex(tabwin.door(b'x' * 32), r'\A\\\\\.\\pipe\\DENBOX\.Tab\.[0-9a-f]{64}\Z'); self.assertNotEqual(tabwin.door(b'x' * 32), tabwin.door(b'y' * 32))
        self.assertIn(f"'{tabwin.FOLDER}'".strip("'"), (ROOT / 'host' / 'MainWindow.cs').read_text('utf-8'))


@WINDOWS
class Door(Case):
    """The pipe itself. What comes through it is in test_mac.py, and the program at its other end in tests/host/Tab.cs."""
    def setUp(self):
        super().setUp(); self.folder.mkdir(); (self.folder / 'word').write_bytes(b'w' * 32); self.pipe = tabwin.Pipe(self.folder); self.pipe.open(); self.addCleanup(self.pipe.close); self.got = []
        self.thread = threading.Thread(target=lambda: [self.got.append(c) for c in iter(self.pipe.accept, None)], daemon=True); self.thread.start(); self.addCleanup(lambda: [c.close() for c in self.got])

    def connect(self, name=None):
        import _winapi
        h = _winapi.CreateFile(name or self.pipe.name, _winapi.GENERIC_READ | _winapi.GENERIC_WRITE, 0, 0, _winapi.OPEN_EXISTING, _winapi.FILE_FLAG_OVERLAPPED, 0); line = tabwin.Line(h); self.addCleanup(line.close); return line

    def until(self, what, seconds=5):
        end = time.monotonic() + seconds
        while not what():
            self.assertLess(time.monotonic(), end); time.sleep(.01)

    def test_words_go_both_ways(self):
        a = self.connect(); self.until(lambda: self.got); b = self.got[0]; self.assertEqual(self.pipe.other(b), ''); a.sendall(b'hello'); self.assertEqual(b.recv(100), b'hello')
        big = os.urandom(900_000); t = threading.Thread(target=b.sendall, args=(big,)); t.start(); back = b''
        while len(back) < len(big): back += a.recv(65536)
        t.join(5); self.assertEqual(back, big); b.close(); self.assertEqual(a.recv(10), b'')

    def test_closing_ends_who_waits(self):
        a = self.connect(); self.until(lambda: self.got); ended = []
        def wait():
            try: ended.append(a.recv(10))
            except OSError as e: ended.append(e)
        t = threading.Thread(target=wait); t.start(); time.sleep(.1); a.close(); t.join(5); self.assertEqual(len(ended), 1)
        self.pipe.close(); self.thread.join(5); self.assertFalse(self.thread.is_alive())
        with self.assertRaises(OSError): self.connect()

    def test_too_slow(self):
        a = self.connect(); a.settimeout(.2)
        with self.assertRaises(TimeoutError): a.recv(10)

    def test_the_name_can_be_taken_once(self):
        other = tabwin.Pipe(self.folder)
        with self.assertRaises(OSError): other.open()

    def test_who_may_open_it(self):
        """Read back from Windows: this person and nobody else, and the label that keeps sandboxes out."""
        import ctypes
        from ctypes import wintypes as w
        a = self.connect(); advapi, kernel = ctypes.WinDLL('advapi32', use_last_error=True), ctypes.WinDLL('kernel32'); there, text = ctypes.c_void_p(), w.LPWSTR()
        advapi.GetSecurityInfo.argtypes = [w.HANDLE, ctypes.c_int, w.DWORD] + [ctypes.c_void_p] * 5; kernel.LocalFree.argtypes = [ctypes.c_void_p]
        advapi.ConvertSecurityDescriptorToStringSecurityDescriptorW.argtypes = [ctypes.c_void_p, w.DWORD, w.DWORD, ctypes.c_void_p, ctypes.c_void_p]
        self.assertEqual(advapi.GetSecurityInfo(a.pipe, 6, 0x15, None, None, None, None, ctypes.byref(there)), 0)   # SE_KERNEL_OBJECT; owner, list and label
        self.assertTrue(advapi.ConvertSecurityDescriptorToStringSecurityDescriptorW(there, 1, 0x15, ctypes.byref(text), None)); said, me = text.value, 'LA' if self.pipe.person.endswith('-500') else self.pipe.person   # Windows has a short name for its first administrator
        kernel.LocalFree(text); kernel.LocalFree(there)
        self.assertIn(me, said); self.assertTrue(said.startswith('O:' + me), said); self.assertEqual(said.count('(A;'), 1, said); self.assertIn(';;;ME)', said); self.assertIn('D:P', said)
        for everybody in (';;;WD)', ';;;AN)', ';;;BA)', ';;;AC)', ';;;NU)', ';;;SY)'): self.assertNotIn(everybody, said)

    def test_a_pipe_for_another_person(self):
        """Its list names somebody else, so this person cannot open it either."""
        import _winapi
        rights = tabwin.rights; self.addCleanup(setattr, tabwin, 'rights', rights); me = self.pipe.person
        tabwin.rights = lambda sid: f'O:{me}D:P(A;;GRGW;;;S-1-5-21-1-2-3-1001)'
        (self.at / 'word').write_bytes(b'o' * 32); other = tabwin.Pipe(self.at); other.open(); self.addCleanup(lambda: _winapi.CloseHandle(other.next))
        with self.assertRaises(PermissionError): self.connect(other.name)

    def test_not_from_another_computer(self):
        """Through the network, also from this PC to itself, the pipe is not to be had."""
        with self.assertRaises(OSError): self.connect(r'\\localhost' + self.pipe.name[3:])

    def test_a_wrong_secret_opens_nothing(self):
        self.pipe.close(); self.thread.join(5); told = []; tabs = T['Tabs'](T['Door'](tabwin.Pipe(self.folder), self.folder), told=lambda: told.append(1)); tabs.open(); self.addCleanup(tabs.close)
        a = self.connect(tabwin.door((self.folder / 'word').read_bytes())); a.settimeout(5); theirs = b''
        while len(theirs) < 32: theirs += a.recv(32 - len(theirs))
        mine = os.urandom(32); a.sendall(mine + T['seal'](b'x' * 32, b'host', theirs, mine)); self.assertEqual(a.recv(32), b''); self.assertFalse(tabs.links)



@WINDOWS
class Program(Case):
    """All of it together: the real DENBOX Tab.exe, which build.ps1 made, placed and entered as the app does it, between the pipe of the app and somebody who writes as a browser does."""
    REAL = ROOT / 'out' / 'app' / 'tab' / 'DENBOX Tab.exe'

    def setUp(self):
        super().setUp(); self.assertTrue(self.REAL.is_file(), 'build.ps1 makes this program'); self.program = self.REAL; self.browser(); self.d = self.desk(listener=tabwin.Pipe); self.d.allow('chrome'); self.assertTrue(self.d.listens)

    def start(self, *more):
        """As a browser does it: by the file that the registry names, and with the name of the extension."""
        import subprocess
        v = json.loads(pathlib.Path(self.entry('chrome')).read_text('utf-8')); p = subprocess.Popen([v['path'], v['allowed_origins'][0], *more], stdin=-1, stdout=-1, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        self.addCleanup(p.stdout.close); self.addCleanup(p.wait, 10); self.addCleanup(p.stdin.close); return p

    def say(self, p, **v): p.stdin.write(T['frame'](v)); p.stdin.flush()
    def hear(self, p): return T['receive'](type('Out', (), dict(recv=staticmethod(lambda n: os.read(p.stdout.fileno(), n)))))

    def test_a_tab_is_shared_through_it(self):
        p = self.start('--parent-window=5'); self.say(p, op='hello', v=1, version='1.0.0', n=1); self.assertEqual(self.hear(p)['op'], 'waiting'); self.assertTrue(self.d.view()['joined'])
        self.d.tabs.ask('t1', 'To look into your orders', 'read', 0, ''); m = self.hear(p); self.assertEqual((m['op'], m['ask']['purpose']), ('waiting', 'To look into your orders'))
        self.say(p, op='share', ask=m['ask']['id'], tab=7, origin='https://shop.example', marks=dict(state='named', name='a' * 32), n=2); m = self.hear(p)
        while m['op'] == 'waiting': m = self.hear(p)
        self.assertEqual(m['op'], 'granted'); self.assertEqual(self.d.view()['now']['site'], 'shop.example')
        self.d.forbid('chrome'); self.assertEqual(p.wait(10), 0); self.assertIsNone(self.entry('chrome')); self.assertTrue(tabwin.ended(self.data), 'its file is let go')

    def test_one_browser_is_taken_back(self):
        """Each browser has a program of its own. The one that is taken back ends with its tab, and the other one goes on."""
        self.browser('msedge.exe'); self.d.allow('edge'); p, q = self.start(), self.start()
        for x, name in ((p, 'chrome'), (q, 'edge')): self.say(x, op='hello', v=1, version='1.0.0', browser=name, n=1); self.assertEqual(self.hear(x)['op'], 'waiting')
        self.d.tabs.ask('t1', 'To look into your orders', 'read', 0, ''); m = self.hear(p); self.say(p, op='share', ask=m['ask']['id'], tab=7, origin='https://shop.example', marks=dict(state='named', name='a' * 32), n=2)
        while m['op'] == 'waiting': m = self.hear(p)
        self.assertEqual(m['op'], 'granted'); self.d.forbid('edge'); self.assertEqual(q.wait(10), 0); self.assertEqual(self.d.view()['now']['state'], 'on')
        self.d.forbid('chrome'); self.assertEqual(p.wait(10), 0); self.assertEqual(self.d.view()['now']['state'], 'ended')

    def test_it_ends_with_the_browser(self):
        p = self.start(); self.say(p, op='hello', v=1, version='1.0.0', n=1); self.hear(p); p.stdin.close(); self.assertEqual(p.wait(10), 0)
        end = time.monotonic() + 5
        while self.d.view()['joined']: self.assertLess(time.monotonic(), end); time.sleep(.02)

    def test_the_app_is_closed(self):
        self.assertEqual(len((self.folder / 'word').read_bytes()), 32); self.d.close(); self.assertFalse((self.folder / 'word').exists(), 'the secret ends with the app')
        p = self.start(); self.assertEqual(self.hear(p), dict(op='away')); self.assertEqual(p.wait(10), 0)


if __name__ == '__main__': unittest.main()
