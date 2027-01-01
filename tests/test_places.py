"""Which places may be used (service/places.py), and chats as files (service/chatfiles.py). What follows links needs Windows itself."""
import contextlib, json, ntpath, os, pathlib, runpy, subprocess, sys, tempfile, unittest
from unittest import mock

from test_service import ROOT, STORE, ask
import chatfiles, contract, places, windows as system

WINDOWS = sys.platform == 'win32'


class Written(unittest.TestCase):
    def test_refused(self):
        for p in ('', 'a.txt', 'C:', 'C:a.txt', '\\a.txt', '/etc/passwd', '\\\\server', '\\\\server\\', '..\\a', 'C:\\a\\..\\b', 'C:\\a\\.\\b', 'https://a.example/b',
                  '\\\\?\\C:\\a', '\\\\.\\PhysicalDrive0', '//./pipe/x', '\\??\\C:\\a', '\\\\?\\GLOBALROOT\\Device\\x', '\\\\localhost\\pipe\\x', '\\\\localhost\\PIPE\\x', '\\\\localhost\\mailslot\\x',
                  'C:\\NUL', 'C:\\a\\con.txt', 'C:\\a\\Com1', 'C:\\a\\LPT¹.txt', 'C:\\aux .txt', 'C:\\conin$', 'C:\\nul\\a.txt',
                  'C:\\a.txt:hidden', 'C:\\a.', 'C:\\a \\b', 'C:\\a*', 'C:\\a\0b', 'C:\\a\nb'):
            with self.subTest(p), self.assertRaises(places.Refused): places.written(p)

    def test_allowed(self):
        for p in ('C:\\', 'c:\\a.txt', 'C:/a/b.txt', 'C:\\Mëine Dateien\\聊天 🙂.json', '\\\\server\\share\\a.txt', 'C:\\console\\com10.txt', 'C:\\.git\\nulls', 'C:\\' + 'long\\' * 200 + 'a'):
            with self.subTest(p[:40]): self.assertEqual(places.written(p), p.replace('/', '\\'))

    def test_the_long_form_and_back(self):
        for p, form in (('C:\\a', '\\\\?\\C:\\a'), ('\\\\server\\share\\a', '\\\\?\\UNC\\server\\share\\a')):
            self.assertEqual((places.ready(p), places.ready(form), places.usual(form), places.usual(p)), (form, form, p, p))


@unittest.skipUnless(WINDOWS, 'needs Windows')
class Followed(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix='denbox tést ')
        self.addCleanup(folder.cleanup)
        self.root = pathlib.Path(os.path.realpath(folder.name))
        self.mine, self.other = self.root / 'mine', self.root / 'mine too'   # the second name begins like the first
        for f in (self.mine, self.other):
            f.mkdir()
            (f / 'a.txt').write_text('a')

    def test_inside(self):
        for name in ('a.txt', 'A.TXT', 'new.txt', '聊天 🙂.txt'):
            with self.subTest(name): self.assertEqual(places.usual(places.allowed(str(self.mine / name), str(self.mine))).lower(), str(self.mine / name).lower())
        self.assertTrue(places.allowed(str(self.mine).upper() + '\\a.txt', str(self.mine)))
        self.assertTrue(places.allowed(str(self.mine / 'a.txt'), places.allowed(str(self.mine))))   # the folder in the form that allowed() gives

    def test_outside(self):
        for p in (self.other / 'a.txt', self.root / 'b.txt', self.mine / 'gone' / 'a.txt'):
            with self.subTest(p.name), self.assertRaises(places.Refused): places.allowed(str(p), str(self.mine))

    def test_a_junction_does_not_lead_out(self):
        import _winapi
        _winapi.CreateJunction(str(self.other), str(self.mine / 'out'))
        _winapi.CreateJunction(str(self.mine), str(self.mine / 'in'))
        self.assertEqual((self.mine / 'out' / 'a.txt').read_text(), 'a', 'the junction does not work, so this shows nothing')
        for name in ('out', 'out\\a.txt', 'out\\new.txt', 'in\\out\\a.txt'):
            with self.subTest(name), self.assertRaises(places.Refused): places.allowed(str(self.mine / name), str(self.mine))
        self.assertEqual(places.usual(places.allowed(str(self.mine / 'in' / 'a.txt'), str(self.mine))), str(self.mine / 'a.txt'))

    def swapped(self, use):
        """Runs `use` on mine\\sub\\a.txt, but right after the check, `sub` becomes a junction to the other folder."""
        import _winapi
        sub, check = self.mine / 'sub', places.allowed
        sub.mkdir()
        (sub / 'a.txt').write_text('mine')
        def and_then(*a, **more):
            there = check(*a, **more)
            os.rename(sub, self.mine / 'was')
            _winapi.CreateJunction(str(self.other), str(sub))
            return there
        with mock.patch.object(places, 'allowed', and_then), self.assertRaisesRegex(places.Refused, 'changed in the meantime'): use(str(sub / 'a.txt'))
        self.assertEqual((sub / 'a.txt').read_text(), 'a', 'the junction does not work, so this shows nothing')
        self.assertEqual([p.name for p in self.other.iterdir()], ['a.txt'])

    def test_swapped_before_reading(self): self.swapped(lambda p: places.read(p, str(self.mine)))
    def test_swapped_before_reading_a_picked_file(self): self.swapped(lambda p: places.read(p, picked=True))
    def test_swapped_before_writing(self): self.swapped(lambda p: places.write(p, b'new', str(self.mine)))
    def test_swapped_before_writing_a_picked_file(self): self.swapped(lambda p: places.write(p, b'new', picked=True))

    def test_no_swap_while_writing(self):
        """Between the new file and its last name, the folder and the one above it cannot be moved."""
        sub, tried, last = self.mine / 'sub', [], os.replace
        sub.mkdir()
        def and_first(a, b):
            for f in (sub, self.mine):
                try: os.rename(f, str(f) + ' moved')
                except PermissionError: tried.append(f.name)
            last(a, b)
        with mock.patch.object(places.os, 'replace', and_first): places.write(str(sub / 'new.txt'), b'new', str(self.mine))
        self.assertEqual((tried, [p.name for p in sub.iterdir()], (sub / 'new.txt').read_bytes()), (['sub', 'mine'], ['new.txt'], b'new'))
        os.rename(sub, self.mine / 'moved')   # afterwards it can

    def test_a_link_in_the_place_of_the_file(self):
        """It is replaced itself; the file it leads to stays as it was."""
        aim, name, last = self.other / 'a.txt', self.mine / 'new.txt', os.replace
        def and_first(a, b):
            try: os.symlink(aim, name)
            except OSError as e: self.skipTest(f'this account cannot make links: {e.winerror}')
            last(a, b)
        with mock.patch.object(places.os, 'replace', and_first): places.write(str(name), b'new', str(self.mine))
        self.assertEqual((aim.read_text(), name.is_symlink(), name.read_bytes()), ('a', False, b'new'))

    def test_held_open(self):
        file = self.mine / 'a.txt'
        with places.still(str(file)) as f:
            for what in (lambda: file.write_bytes(b'x'), lambda: file.unlink(), lambda: file.rename(file.with_name('b')), lambda: self.mine.rename(self.root / 'moved')):
                with self.assertRaises(PermissionError): what()
            self.assertEqual((f.read(), file.read_bytes()), (b'a', b'a'))   # others may read it, as the engine does
        file.write_bytes(b'x')

    def test_long_names(self):
        deep = str(self.mine) + '\\' + '\\'.join(['ein langer Ordner mit ü'] * 15)
        os.makedirs(places.ready(deep))
        self.assertGreater(len(deep), 300)
        places.write(deep + '\\聊天.txt', b'long', str(self.mine))
        with places.read(deep + '\\聊天.txt', str(self.mine)) as file: self.assertEqual(file.read(), b'long')

    def test_a_share_only_when_picked(self):
        file = self.mine / 'a.txt'
        share = f'\\\\localhost\\{file.drive[0]}$' + str(file)[2:]
        if not os.path.exists(share): self.skipTest('this account cannot open the share of its own drive')
        with self.assertRaisesRegex(places.Refused, 'another computer'): places.allowed(share)
        with places.read(share, picked=True) as f: self.assertEqual(f.read(), b"a")
        places.write(share, b'b', picked=True)
        self.assertEqual(file.read_text(), 'b')
        with self.assertRaises(places.Refused): places.allowed(share, str(self.mine))

    def test_the_top_folder_of_a_real_share(self):
        """Windows names it without the last backslash. The file is written there and removed again."""
        import secrets
        name = f'denbox-test-{secrets.token_hex(6)}.txt'
        share, file = f'\\\\localhost\\{self.mine.drive[0]}$\\{name}', pathlib.Path(self.mine.drive + '\\', name)
        if not os.path.exists(os.path.dirname(share)): self.skipTest('this account cannot open the share of its own drive')
        try: file.write_bytes(b'old')
        except PermissionError: self.skipTest('this account may not write there')
        self.addCleanup(file.unlink, missing_ok=True)
        places.write(share, b'top', picked=True)
        self.assertEqual(file.read_bytes(), b'top')


class Saving(unittest.TestCase):
    """How a file gets its place, with stand-ins for Windows."""
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix='denbox tést '); self.addCleanup(folder.cleanup)
        self.root = pathlib.Path(os.path.realpath(folder.name))
        self.naps = []
        for patch in (mock.patch.multiple(places, allowed=lambda path, folder=None, picked=False: path, held=contextlib.nullcontext, place=lambda file: file.name, create=True),
                      mock.patch.object(places.time, 'sleep', self.naps.append)): patch.start(); self.addCleanup(patch.stop)

    def test_the_top_folder_of_a_share(self):
        """Windows names it without the last backslash."""
        with mock.patch.object(places.os, 'path', ntpath):
            for real, there in (('\\\\nas\\backup', '\\\\?\\UNC\\nas\\backup\\'), ('\\\\nas\\backup\\', '\\\\nas\\backup'), ('C:\\', '\\\\?\\C:\\'), ('\\\\NAS\\backup\\in', '\\\\?\\UNC\\nas\\backup\\in')): places.same(real, there)
            for real, there in (('\\\\nas\\other', '\\\\?\\UNC\\nas\\backup\\'), ('\\\\nas\\backup\\in', '\\\\?\\UNC\\nas\\backup\\'), ('D:\\', 'C:\\')):
                with self.assertRaises(places.Refused): places.same(real, there)

    def held(self, name, times):
        """Another program holds the new file at the first `times` tries."""
        real, left = getattr(os, name), [times]
        def tried(path, *more):
            if '.tmp' in str(path) and left[0]: left[0] -= 1; raise PermissionError(13, 'in use', path)
            return real(path, *more)
        return mock.patch.object(places.os, name, tried)

    def test_a_scanner_holds_the_new_file_for_a_moment(self):
        with self.held('replace', 5): places.write(str(self.root / 'a.txt'), b'new')
        self.assertEqual([(p.name, p.read_bytes()) for p in self.root.iterdir()], [('a.txt', b'new')])
        self.assertEqual(len(self.naps), 5)

    def test_a_file_that_stays_in_use(self):
        (self.root / 'a.txt').write_bytes(b'old')
        with self.held('replace', 999), self.held('remove', 3), self.assertRaises(PermissionError): places.write(str(self.root / 'a.txt'), b'new')
        self.assertEqual([(p.name, p.read_bytes()) for p in self.root.iterdir()], [('a.txt', b'old')], 'nothing is left behind')

    def test_what_cannot_be_removed_is_named(self):
        with self.held('replace', 999), self.held('remove', 999), self.assertRaises(places.Refused) as e: places.write(str(self.root / 'a.txt'), b'new')
        left, = [p.name for p in self.root.iterdir()]
        self.assertIn(f'“{left}”', str(e.exception)); self.assertIn('delete it', str(e.exception))
        self.assertLess(sum(self.naps), 5)

    def test_an_error_while_writing_is_the_one_that_is_said(self):
        def full(file): raise OSError(28, 'full')
        with self.assertRaises(OSError) as e: places.write(str(self.root / 'a.txt'), full)
        self.assertEqual((e.exception.errno, list(self.root.iterdir()), self.naps), (28, [], []))


class ChatFiles(unittest.TestCase):
    """The service with a path that the host has added. Only Windows knows such paths, so elsewhere the check of the place is left out."""
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix='denbox tést ')
        self.addCleanup(folder.cleanup)
        self.root = pathlib.Path(os.path.realpath(folder.name))
        (self.root / 'data').mkdir()
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.root / 'data')
        self.store = system.store(STORE)[0]   # as the service opens it, so that no file stays open
        self.addCleanup(self.store.db.close)
        if not WINDOWS:
            stand_in = mock.patch.multiple(places, allowed=lambda path, folder=None, picked=False: path, held=contextlib.nullcontext, place=lambda file: file.name)
            stand_in.start()
            self.addCleanup(stand_in.stop)
        self.say('Eine Frage 🙂', 'An answer <b>')

    def say(self, question, answer):
        s = self.store
        i = s.next_turn()
        s.db.execute("insert into turns(id,question,response,files,room,slot,active) values(?,?,?,'[]',?,?,1)", (i, question, answer, s.current, i))
        s.db.commit()

    def act(self, action, name, **more): return chatfiles.act(self.store, dict(action=action, path=str(self.root / name), **more))

    def test_out_and_in_again(self):
        self.assertEqual([p['notice'][:19] for p in self.act('exportChats', 'chats 聊天.json')], ['Exported 1 chat(s).'])
        rooms = len(self.store.packet()['rooms'])
        packet, told = self.act('importChats', 'chats 聊天.json')
        self.assertEqual((len(packet['rooms']), told['notice']), (rooms + 1, 'Imported 1 chat(s).'))
        self.assertEqual(self.store.db.execute('select question,response from turns').fetchall(), [('Eine Frage 🙂', 'An answer <b>')] * 2)

    def test_a_temporary_chat_is_not_exported(self):
        self.store.manage(dict(action='new', temp=True))
        self.say('SECRET', 'SECRET')
        self.act('exportChats', 'all.json')
        self.assertNotIn('SECRET', (self.root / 'all.json').read_text('utf-8'))
        self.assertIn('No file was written', self.act('exportChats', 'one.json', ids=[self.store.current])[0]['notice'])
        self.assertFalse((self.root / 'one.json').exists())

    def test_one_conversation(self):
        for name, form in (('a.md', None), ('a.html', 'html')):
            self.assertIn('Saved the conversation', self.act('exportChat', name, format=form)[0]['notice'])
            self.assertIn('Eine Frage 🙂', (self.root / name).read_text('utf-8'))
        self.assertIn('An answer &lt;b&gt;', (self.root / 'a.html').read_text('utf-8'))
        self.assertIn('no longer', self.act('exportChat', 'b.md', id=999)[0]['notice'])

    def test_one_answer(self):
        """The words as the page sent them, letter for letter, also the line ends."""
        text = '# Eine Antwort 聊天 🙂\n\n<b>`x`</b>\r\n'
        self.assertEqual(self.act('saveText', 'Antwort 聊天.md', text=text), [dict(notice='Saved the answer.')])
        self.assertEqual((self.root / 'Antwort 聊天.md').read_bytes(), text.encode('utf-8'))

    def test_the_notes(self):
        self.assertEqual(self.act('memoryExport', 'none.json')[0]['notice'], 'Saved 0 note(s) and the character settings.')
        key = next(k for k in runpy.run_path(str(ROOT / 'upstream/characters.py'))['keys']() if k.endswith('.callme'))
        for x in (dict(action='memoryAdd', text='Kurze Sätze 🙂'), dict(action='memoryAdd', text='Only here', project='Garden'), dict(action='pref', key=key, value='Mirela'), dict(action='pref', key='theme', value='Dark')): self.store.manage(x)
        self.assertIn('theme', self.store.prefs)
        off = self.store.memory()[0]; self.store.manage(dict(action='memoryUpdate', id=off[0], text=off[2], on=False))
        self.assertEqual(self.act('memoryExport', 'n.json')[0]['notice'], 'Saved 2 note(s) and the character settings.')
        got = json.loads((self.root / 'n.json').read_text('utf-8'))
        self.assertEqual(got['notes'], [dict(project='', text='Kurze Sätze 🙂', used=False), dict(project='Garden', text='Only here', used=True)])
        self.assertEqual((sorted(got), got['app'][-11:], got['settings']), (['app', 'notes', 'settings'], 'for Windows', {'mascot.callme': 'Mirela'}))
        self.assertNotIn(key.split('.')[0], (self.root / 'n.json').read_text('utf-8').replace('mascot', '').lower())   # the old key stays in the history

    def test_the_notes_of_a_newer_store(self):
        """A later store.py of the Mac app says with each note whether it is left out. The file stays as it was."""
        self.store.manage(dict(action='memoryAdd', text='She said "yes"\nand went')); self.act('memoryExport', 'a.json'); rows = [[*r[:4], True] for r in self.store.memory()]
        with mock.patch.object(type(self.store), 'memory', lambda _: rows): self.act('memoryExport', 'b.json')
        self.assertEqual((self.root / 'a.json').read_bytes(), (self.root / 'b.json').read_bytes()); self.assertEqual(json.loads((self.root / 'b.json').read_text('utf-8'))['notes'], [dict(project='', text='She said "yes"\nand went', used=True)])

    def test_what_cannot_be_imported(self):
        before = self.store.db.execute('select count(*) from rooms').fetchone()
        good = json.dumps(dict(format='denbox-chats', version=1, chats=[]))
        for text in ('', 'no json', '{}', '[' * 100_000, good.replace('1', '2'), good.replace('[]', '[{"messages":[{}]}]'), '\udcff'):
            (self.root / 'bad.json').write_bytes(text.encode('utf-8', 'surrogateescape'))
            with self.subTest(text[:30]):
                told, = self.act('importChats', 'bad.json')
                self.assertNotIn(str(self.root), told['notice'])
        for name in ('gone.json', 'data'):
            with self.subTest(name): self.assertEqual(len(self.act('importChats', name)), 1)
        with open(self.root / 'big.json', 'wb') as f: f.truncate(chatfiles.BIGGEST + 1)
        self.assertIn('over 100 MB', self.act('importChats', 'big.json')[0]['notice'])
        self.assertEqual(self.store.db.execute('select count(*) from rooms').fetchone(), before)

    def test_what_cannot_be_saved(self):
        """The file that was there stays as it was, and no half file is left next to it."""
        (self.root / 'old.json').write_text('old')
        with mock.patch('os.replace', side_effect=PermissionError): told, = self.act('exportChats', 'old.json')
        self.assertIn('could not be saved', told['notice'])
        for x in (dict(action='saveText', text='new'), dict(action='memoryExport')):
            with mock.patch('os.replace', side_effect=PermissionError): told, = self.act(x.pop('action'), 'old.json', **x)
            self.assertIn('could not be saved', told['notice'])
        self.assertEqual(((self.root / 'old.json').read_text(), sorted(p.name for p in self.root.iterdir())), ('old', ['data', 'old.json']))

    @unittest.skipUnless(WINDOWS, 'needs Windows')
    def test_devices_are_refused(self):
        for p in ('\\\\.\\C:', 'NUL', str(self.root / 'NUL'), '\\\\?\\' + str(self.root / 'x.json')):
            with self.subTest(p):
                for action in ('exportChats', 'importChats', 'saveText', 'memoryExport'): self.assertRegex(chatfiles.act(self.store, dict(action=action, path=p, text='x'))[0]['notice'], 'not a file or folder|full path|cannot use that name')

    def test_the_running_service_lets_go_of_other_files(self):
        """While it works, only history.db is in use: the older state and the spare copy can be moved, and so can a file it has just written."""
        self.store.db.close()
        for f in pathlib.Path('.').glob('history*'): f.unlink()   # a first start makes them all again
        file = str(self.root / 'out.json')
        with subprocess.Popen([sys.executable, '-I', '-B', '-X', 'utf8', str(ROOT / 'service/denbox_service.py'), STORE], stdin=subprocess.PIPE, stdout=subprocess.PIPE) as p:
            p.stdin.write(ask(1, action='load') + b'\n' + (ask(2, action='exportChats', path=file) + b'\n' if WINDOWS else b''))
            p.stdin.flush()
            for _ in range(3 if WINDOWS else 2): line = p.stdout.readline()
            if WINDOWS: self.assertIn('Exported 1 chat', contract.answer(line)['pages'][0]['notice'])
            others = ['history.spare.db'] + ([file] if WINDOWS else [])
            for name in others: os.rename(name, name + '.moved')
            if WINDOWS:
                with self.assertRaises(PermissionError): os.rename('history.db', 'history.moved')   # this one is in use, so the test can tell the difference
            for name in others: os.rename(name + '.moved', name)
            p.stdin.close()
            p.stdin = None
        self.assertEqual(p.returncode, 0)

    def test_the_service_answers(self):
        """The real program: a wrong place is an answer, not a crash."""
        self.store.db.close()
        lines = ask(1, action='exportChats', path='relative.json') + b'\n' + ask(2, action='load') + b'\n'
        p = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', str(ROOT / 'service/denbox_service.py'), STORE], input=lines, capture_output=True, timeout=30)
        first, second = [contract.answer(l) for l in p.stdout.splitlines()][1:]
        self.assertIn('full path', first['pages'][0]['notice'])
        self.assertTrue(second['pages'][0]['rooms'])


if __name__ == '__main__': unittest.main()
