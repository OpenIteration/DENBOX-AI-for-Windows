"""What package.ps1, the installer and the uninstaller rely on. The app and the data here are made up; the real files are tried by installer/check.ps1."""
import contextlib, io, json, os, pathlib, re, runpy, shutil, sys, tempfile, threading, unittest, unittest.mock, zipfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / 'service'), str(ROOT / 'tests')]
import backends, cloud, container, files, guard, leave, servers

P = runpy.run_path(str(ROOT / 'tools/package.py'))


class Said(unittest.TestCase):
    """What a person is told has to be what happens."""
    def text(self, name): return (ROOT / name).read_text('utf-8-sig')

    def test_uninstalling_names_all_that_goes_or_stays(self):
        asked = re.search(r"MsgBox\('Delete.*?MB_YESNO or MB_DEFBUTTON2", self.text('installer/DENBOX.iss'), re.S)[0]
        yes, no = asked.split("'No keeps")
        for part in ('chats', 'files', 'models', 'keys', 'Hugging Face'): self.assertIn(part, yes)
        self.assertIn('token for Hugging Face', self.text('installer/READ ME.txt'))
        self.assertIn('keys in the Credential Manager', no); self.assertIn('Data', no)
        self.assertNotIn('DirExists', self.text('installer/DENBOX.iss')[self.text('installer/DENBOX.iss').index('procedure CurUninstallStepChanged'):])   # keys can be there without the folder
        self.assertIn('(keys, folder) if delete', self.text('service/leave.py'))

    def test_the_size_of_the_model(self):
        sizes = [f'{m["size"] / 1e9:.1f}' for m in sorted(backends.MODELS, key=lambda m: m['size'])]
        size = f'{sizes[0]} to {sizes[-1]} GB'
        for m, gb in zip(sorted(backends.MODELS, key=lambda m: m['size']), sizes): self.assertIn(f'| {m["say"]} | {gb} GB |', self.text('docs/RELEASE-0.5.0.md'))
        for name in ('installer/READ ME.txt', 'docs/RELEASE-0.5.0.md', 'README.md'): self.assertIn(size, self.text(name), name)

    def test_older_copies_and_foreign_backups(self):
        words = [w['to'] for w in json.loads(self.text('words.json'))['words']]
        self.assertEqual(len([w for w in words if 'Older copies stay' in w and 'folder Backups' in w]), 3)   # a chat, a message, all notes
        self.assertEqual(len([w for w in words if 'Restore only a backup that you made yourself' in w]), 1)
        self.assertIn('Restore only backups that you made yourself', self.text('SECURITY.md'))

    def test_windows_is_asked_for_no_crash_report_before_anything_starts(self):
        main = self.text('host/Program.cs').split('static int Main')[1]
        self.assertLess(main.index('Reports.Off();'), main.index('try {'))
        self.assertIn('SetErrorMode(GetErrorMode() | 1 | 2)', self.text('host/Reports.cs'))
        self.assertLess(self.text('service/denbox_service.py').index('system.quiet()'), self.text('service/denbox_service.py').index('try: service = Service(store)'))
        for p in (*(ROOT / 'service').glob('*.py'), *(ROOT / 'host').glob('*.cs')):   # a program started with this flag would not inherit the setting
            self.assertNotRegex(p.read_text('utf-8-sig'), r'(?i)DEFAULT_ERROR_MODE|0x0?4000000\b', p.name)

    def test_the_uninstaller_is_no_open_app(self):
        """The rule only; tests/host/Checks.cs starts a made-up one, and installer/check.ps1 uses the real one."""
        name = re.compile(re.search(r'Uninstaller = new\(@"(.*?)", RegexOptions\.IgnoreCase\)', self.text('host/OneCopy.cs'))[1].replace(r'\z', r'\Z'), re.I)
        for n in ('unins000.exe', 'UNINS012.EXE'): self.assertRegex(n, name)
        for n in ('unins000.exe.exe', 'xunins000.exe', 'runtime\\unins000.exe', 'python.exe', 'DENBOX AI.exe'): self.assertNotRegex(n, name)

    def test_missing_files_are_named_before_anything_else(self):
        """The order only; tests/host/Checks.cs asks the rule, and installer/check.ps1 starts the program without its files."""
        host = self.text('host/Program.cs'); main = host.split('static int Main')[1].split('internal static')[0]
        self.assertLess(main.index('"--close"'), main.index('Unfit(')); self.assertLess(main.index('Unfit('), main.index('Run('))
        for later in ('new OneCopy', 'VisualC', 'WebView', 'new MainWindow'): self.assertNotIn(later, main)   # .NET may want their files before the first line of a method runs
        self.assertIn('MethodImplOptions.NoInlining', host); self.assertIn('Extract All', host); self.assertIn('chats are kept', host)

    def test_a_file_that_the_start_needs_is_looked_for(self):
        """The rule only, on the files that build.ps1 copies; tests/host/Checks.cs asks the real one. A part that is gone must not look like a full disk."""
        host = self.text('host/Program.cs')
        self.assertIn('!Listed(app).All(', host.split('string? Unfit')[1].split('static int Run')[0])
        kinds = tuple(re.findall(r'"(\.\w+)"', re.search(r'string\[\] Kinds = \[(.*?)\]', host)[1]))
        needed = lambda name: not name.startswith(tuple(re.findall(r'!name\.StartsWith\("([\w/]+/)"', host))) and name.endswith(kinds)
        shared = re.search(r'\nCopy-Item (upstream\\store\.py.*?) out\\app\\upstream\n', self.text('build.ps1'))[1].replace('\\', '/').split(', ')
        ours = [f'service/{p.name}' for p in (ROOT / 'service').glob('*.py')]
        for name in ['System.Text.Json.dll', 'WebView2Loader.dll', 'DENBOX AI.exe.config', 'contracts/bridge.json', 'web/index.html', 'runtime/python.exe', 'runtime/DLLs/_sqlite3.pyd', *ours, *(n for n in shared if n.endswith('.py'))]:
            with self.subTest(name): self.assertTrue(needed(name))
        for name in ('engine/llama-server.exe', 'builtin/manifest.json', 'licences/dotnet.txt', 'READ ME.txt', 'upstream/LICENSE', 'tab/DENBOX Tab.exe', 'upstream/extension/manifest.json'):
            with self.subTest(name): self.assertFalse(needed(name))
        self.assertIn("f'{digest(p)}  {n}\\n'", self.text('tools/package.py')); self.assertIn('line.Substring(66)', host)   # the hash and two spaces
        main = host.split('static int Main')[1].split('const string Missing')[0]
        self.assertLess(main.index('FileNotFoundException or FileLoadException'), main.index('e is IOException'))

    def test_the_version_of_the_shared_files(self):
        version = json.loads(self.text('UPSTREAM.json'))['version']
        self.assertEqual(re.findall(r'come from the Mac app ([\d.]+\d)', self.text('installer/READ ME.txt')), [version])
        self.assertEqual(re.findall(r'has the shared files of the Mac app ([\d.]+\d)', self.text('docs/RELEASE-0.5.0.md')), [version])

    def test_a_disk_without_rights(self):
        """The words only; installer/check.ps1 starts the app from a made-up stick."""
        self.assertIn('OneCopy.Keeps(app)', self.text('host/Program.cs').split('string? Unfit')[1].split('static int Run')[0])
        for name in ('installer/READ ME.txt', 'docs/RELEASE-0.5.0.md'): self.assertRegex(self.text(name), r"on the PC's own disk, not on a USB stick or memory card", name)

    def test_an_update_cannot_be_cancelled_halfway(self):
        """The old files go first, so Cancel would leave no app. installer/check.ps1 looks at the button."""
        self.assertIn('\nAllowCancelDuringInstall=no\n', self.text('installer/DENBOX.iss'))

    def test_windows_in_s_mode(self):
        for name in ('installer/READ ME.txt', 'docs/RELEASE-0.5.0.md', 'docs/SUPPORT.md'): self.assertIn('S mode', self.text(name), name)
        for name in ('installer/READ ME.txt', 'docs/RELEASE-0.5.0.md'): self.assertIn('do not leave S mode only for this preview; that cannot be undone', self.text(name), name)

    def test_what_webview2_can_send_is_named(self):
        for name in ('README.md', 'SECURITY.md', 'docs/RELEASE-0.5.0.md'): self.assertRegex(self.text(name), r'WebView2[^|]*diagnostic\s+data', name)

    def test_the_line_that_checks_the_download(self):
        """It works as it is copied, and names the files as package.ps1 and the installer do. installer/check.ps1 runs it."""
        version = re.search(r'<Version>([\d.]+)</Version>', self.text('Common.props'))[1]; name = f'DENBOX-AI-{version}-Windows-x64'; self.assertEqual({*re.findall(r'DENBOX-AI-([\d.]+)-Windows', self.text('installer/READ ME.txt'))}, {version})
        self.assertIn('$name = "DENBOX-AI-$version-Windows-x64"', self.text('package.ps1')); self.assertIn('OutputBaseFilename=DENBOX-AI-{#Version}-Windows-x64-Setup\n', self.text('installer/DENBOX.iss'))
        for paper in ('installer/READ ME.txt', 'docs/RELEASE-0.5.0.md'):
            self.assertEqual(re.findall(r'Get-FileHash "(.*?)"', self.text(paper)), [rf'$HOME\Downloads\{name}{end}' for end in ('-Setup.exe', '.zip')], paper)
            self.assertNotIn('certutil', self.text(paper)); self.assertIn('Terminal', self.text(paper))

    def test_the_check_of_the_installer(self):
        """Each part reports by itself, those without the person and without an installed app come first, and every red one counts at the end."""
        script = self.text('installer/check.ps1'); parts = re.split(r"\n(?=Step ')", script); names = [re.match(r"Step '(.*?)'", p)[1] for p in parts[1:]]
        self.assertEqual(len(set(names)), len(names)); self.assertGreater(len(names), 12)
        self.assertEqual(names[:4], ['the texts and the rules', 'the host, with stand-ins', 'the files to give out', 'two installers for this check'])
        needs = [n for n, p in zip(names, parts[1:]) if 'Need-App' in p or 'Install $' in p]; self.assertLess(names.index('the ZIP on a stick, a made-up disk without rights'), min(map(names.index, needs)))
        self.assertIn('try { . $what } catch { Is $false', parts[0]); self.assertIn('if ($bad) { $script:all++;', parts[0]); self.assertIn('if ($all) {', script); self.assertIn('exit 1 }', script.split('if ($all) {')[1].split('\n')[0])
        self.assertEqual(re.findall(r'"[^"\n]*\$(?!script:|env:)\w+:[^"\n]*"', script), [], 'PowerShell reads the colon as a part of the name; write ${name}:')

    def test_no_file_that_a_release_page_refuses(self):
        """GitHub takes no file of 2 GiB. The rules only; installer/trial.ps1 makes both kinds at their true size, and leaves neither."""
        script = self.text('package.ps1'); self.assertIn('$never = 2147483648 ', script); self.assertEqual(script.count('-ge $never'), 3); self.assertLess(script.index('SHA256SUMS'), script.index('Where-Object Length -ge $never) { throw'))
        self.assertIn('$_.Length -lt 2147483648', self.text('installer/check.ps1')); self.assertLess(int(re.search(r'\$most = (\d+);', script)[1]), 2147483648)
        trial = self.text('installer/trial.ps1'); last = trial.split('\nfinally {')[1]
        for made in ('out\\dist', 'out\\models', 'out\\app', "'C:\\denbox package'"): self.assertIn(made, last)
        self.assertIn('ordinary.ps1"', trial.split('$root')[0]); self.assertNotIn('-Publish', trial); self.assertIn('exit $code', last)

    def test_a_page_that_keeps_crashing(self):
        """The rule only; tests/host/Checks.cs ends the real page four times."""
        crashed = self.text('host/MainWindow.cs').split('void PageCrashed')[1].split('void NewChat')[0]
        self.assertIn('Now - at > 60_000', crashed); self.assertIn('if (reloads.Count < 3) {', crashed); self.assertIn('stuck = true', crashed); self.assertEqual(crashed.count('core.Reload()'), 1)
        self.assertEqual(self.text('host/MainWindow.cs').count('core.Reload()'), 1)

    def test_nobody_reloads_the_page_or_ends_a_backup_by_accident(self):
        """The rules only; tests/host/Checks.cs opens the real menu and closes the real window."""
        host = self.text('host/MainWindow.cs'); menu = host.split('Editing = [')[1].split(']')[0]
        self.assertIn('AreBrowserAcceleratorKeysEnabled = ', host); self.assertIn('if (!Editing.Contains(e.MenuItems[n].Name)) e.MenuItems.RemoveAt(n)', host)
        self.assertEqual(set(menu.replace('"', '').split(', ')) & {'reload', 'back', 'forward', 'saveAs', 'print'}, set()); self.assertIn('"copy"', menu)
        # Asked about only while a backup runs and only when a person or the installer closes, and never a second question over the first.
        self.assertRegex(host, r'if \(\(BackupRuns \|\| Unsaved\) && !Failed && e\.CloseReason == CloseReason\.UserClosing\) \{\s+if \(asking\) e\.Cancel = true;\s+else try \{')
        self.assertRegex(host, r'finally \{ asking = false; \}')

    def test_closing_asks_about_changes_that_are_not_saved(self):
        """The rules only; tests/host/Checks.cs closes the real window. The page says it with `edited`, and a page that is loaded anew has nothing of the kind."""
        host = self.text('host/MainWindow.cs')
        self.assertIn('else if (action == "edited") Unsaved = body.GetProperty("n").GetInt64() == 1;', host)
        self.assertRegex(host, r'core\.ContentLoading \+= \(_, _\) => Unsaved = false;')
        self.assertIn('Unsaved = false;', host.split('void PageCrashed')[1].split('void GraphicsLost')[0])
        self.assertIn('changes that are not saved', host.split('void OnFormClosing')[1])


class Packed(unittest.TestCase):
    def setUp(self):
        self.folder = pathlib.Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree, self.folder)
        self.app = self.folder / 'app'
        for name in ('DENBOX AI.exe', 'runtime/python.exe', 'web/ü.html'):
            (self.app / name).parent.mkdir(parents=True, exist_ok=True); (self.app / name).write_bytes(name.encode())

    def test_the_list_and_the_zip(self):
        P['pack'](self.app, self.folder / '1.zip'); P['pack'](self.app, self.folder / '2.zip')
        self.assertEqual((self.folder / '1.zip').read_bytes(), (self.folder / '2.zip').read_bytes())
        with zipfile.ZipFile(self.folder / '1.zip') as z: z.extractall(self.folder / 'out')
        there = self.folder / 'out/DENBOX AI'
        self.assertEqual(len(list(there.rglob('*.*'))), 4)
        (there / 'unins000.exe').write_bytes(b'')   # the installer's own
        self.assertEqual(P['verify'](there), [])
        (there / 'web/ü.html').write_bytes(b'x'); (there / 'runtime/python.exe').unlink(); (there / 'service').mkdir(); (there / 'service/new.py').write_bytes(b'')
        self.assertEqual(P['verify'](there), ['missing: runtime/python.exe', 'not on the list: service/new.py', 'changed: web/ü.html'])

    def test_traces_of_the_machine(self):
        words = ['D:\\a\\secret-repo', 'BUILDER7']
        self.assertEqual(P['traces'](self.app, words), [])
        for raw in (b'xx D:\\A\\Secret-Repo\\host', b'd:/a/secret-repo/x', br'"d:\\a\\secret-repo\\x"', 'on Builder7 '.encode('utf-16-le')):
            (self.app / 'web/a.js').write_bytes(raw)
            self.assertEqual(len(P['traces'](self.app, words)), 1, raw)

    def test_traces_across_the_edge_of_a_piece(self):
        """Files of gigabytes are read in pieces, and a name can lie across two of them."""
        words, size = ['BUILDER7', 'D:\\a\\secret-repo'], 64
        with unittest.mock.patch.dict(P['traces'].__globals__, PIECE=size):
            for raw in (b'Builder7', b'd:/a/secret-repo', 'builder7'.encode('utf-16-le')):
                for at in range(size * 2 - len(raw) - 1, size * 2 + 2):
                    (self.app / 'web/a.gguf').write_bytes(b'.' * at + raw + b'.' * 70); self.assertEqual(len(P['traces'](self.app, words)), 1, (raw, at))
            (self.app / 'web/a.gguf').write_bytes(b'builder' * 60 + b'.7'); self.assertEqual(P['traces'](self.app, words), [])

    def test_a_file_of_more_than_4_gb(self):
        """As the model of the extended edition. It takes no room here: neither the file nor its zeros in the ZIP are written. The files after it lie beyond 4 GB, too."""
        size, large = (4 << 30) + 12345, self.app / 'builtin/large.gguf'; large.parent.mkdir()
        with open(large, 'wb') as f: f.write(b'GGUF'); f.truncate(size)
        class Thin(io.FileIO):
            def write(self, b): return self.seek(len(b), 1) and len(b) if len(b) > 9999 and not any(memoryview(b)[::4093]) and bytes(b).count(0) == len(b) else super().write(b)
        with Thin(self.folder / 'large.zip', 'w+') as out: P['pack'](self.app, out)
        with zipfile.ZipFile(self.folder / 'large.zip') as z:
            i, last = z.getinfo('DENBOX AI/builtin/large.gguf'), z.getinfo('DENBOX AI/web/ü.html'); self.assertEqual((i.file_size, i.compress_size, i.compress_type), (size, size, zipfile.ZIP_STORED), 'it is not packed')
            self.assertGreater(last.header_offset, 4 << 30); self.assertEqual(z.read(last), 'web/ü.html'.encode())
            with z.open(i) as f: self.assertEqual(f.read(6), b'GGUF\0\0'); f.seek(size - 3); self.assertEqual(f.read(), b'\0\0\0')   # a place beyond 4 GB is found

    def test_a_zip_in_pieces(self):
        """For a page that takes no file of 2 GiB."""
        P['pack'](self.app, self.folder / 'a.zip'); raw = (self.folder / 'a.zip').read_bytes(); names = [p.name for p in P['cut'](self.folder / 'a.zip', 400)]
        self.assertEqual(names, [f'a.zip.{n:03}' for n in range(1, -(-len(raw) // 400) + 1)]); self.assertFalse((self.folder / 'a.zip').exists()); self.assertEqual(b''.join((self.folder / n).read_bytes() for n in names), raw); self.assertEqual({(self.folder / n).stat().st_size for n in names[:-1]}, {400})

    def test_the_large_files_in_the_installer(self):
        """The lines that tools/builtin.py makes from the manifest alone: each model stored as it is, checked, and left alone where it is there already."""
        B = runpy.run_path(str(ROOT / 'tools/builtin.py')); m = json.loads((ROOT / 'engine/manifest.json').read_text('utf-8')); script = (ROOT / 'installer/DENBOX.iss').read_text('utf-8')
        for edition, count in (('standard', 1), ('extended', 2)):
            to = self.app / 'builtin'; to.mkdir(exist_ok=True); (to / 'manifest.json').write_text(json.dumps(B['manifest'](edition)), 'utf-8'); text = B['lines'](to); entries = re.findall('(?m)^Source: .*$', text); self.assertEqual(len(entries), count); self.assertTrue(text.startswith('[Files]\n'), 'they come after code')
            for n, (x, line) in enumerate(zip(m['models'], entries)):
                self.assertEqual(line, 'Source: "{#App}\\builtin\\%s"; DestDir: "{app}\\builtin"; Flags: ignoreversion nocompression solidbreak; Hash: "%s"; Check: Wanted(%d)' % (x['file'], x['sha256'], n)); self.assertIn("  AddModel('%s', '%d', '%s');" % (x['file'], x['bytes'], x['sha256']), text)
            self.assertRegex(text, r"Ours := '\|manifest\.json\|.*\|LICENSE\|';"); self.assertIn('#define Program "%d"' % sum(p.stat().st_size for p in self.app.rglob('*') if p.is_file() and p.parent != to), text)
        self.assertLess(script.index('procedure AddModel('), script.index('#include Builtin')); self.assertLess(script.index('function Wanted('), script.index('#include Builtin'))   # Pascal knows only what came before
        prepare = script[script.index('function PrepareToInstall'):]; self.assertLess(prepare.index('Closed()'), prepare.index('LookAtModels()')); self.assertLess(prepare.index('LookAtModels()'), prepare.index('Result := Room()'))
        script.encode('ascii')

    def test_no_old_folder_stays(self):
        """An update removes each folder that the app is made of, or old files would stay between new ones."""
        folders = {s.split('/')[0] for p in json.loads((ROOT / 'parts.json').read_text('utf-8'))['parts'] for s in p['ships'] if '/' in s}
        script = (ROOT / 'installer/DENBOX.iss').read_text('utf-8')
        old = set(re.search(r"Old := '([\w|]+)\|';", script)[1].split('|')); self.assertEqual(old, folders - {'builtin'})
        self.assertIn("DelTree(ExpandConstant('{app}\\*.dll'), False, True, False)", script); self.assertNotIn('[InstallDelete]', script)   # that would come before the large files are there
        self.assertLess(script.index('#include Builtin'), script.index('BeforeInstall: ClearOld')); self.assertIn("if (Step <> ssPostInstall) or (Ours = '') then Exit;", script)   # the engine: the new files first, and then what is not named by the new manifest goes
        self.assertNotIn('[UninstallDelete]', script)   # the data goes only after a yes, by leave.py

    def test_the_oldest_windows_is_the_same_everywhere(self):
        script, read = ((ROOT / 'installer' / n).read_text('utf-8') for n in ('DENBOX.iss', 'READ ME.txt'))
        self.assertIn('\nMinVersion=10.0.19041\n', script)   # the first with GetNetworkConnectivityHint, see service/hardware.py
        said = script.split('\nWindowsVersionNotSupported=')[1].split('\n')[0]   # Inno Setup 6.7.1 shows this one for an old Windows and for another processor
        for word in ('Intel or AMD', '64-bit', 'ARM', 'Snapdragon'): self.assertIn(word, said)
        for unused in ('WinVersionTooLowError', 'OnlyOnTheseArchitectures'): self.assertNotIn(unused, script)
        for text in (said, read, (ROOT / 'docs/SUPPORT.md').read_text('utf-8')):
            self.assertRegex(text, r'Windows 10,? (from )?version 2004'); self.assertIn('Windows 11', text); self.assertNotIn('version 1903', text)


class Leave(unittest.TestCase):
    def setUp(self):
        self.home = pathlib.Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree, self.home, True)
        self.root = self.home / 'DENBOX AI'; (self.root / 'data/models').mkdir(parents=True); (self.root / 'data/history.db').write_text('chats')
        self.done, me = [], self
        class Keys:
            def drop(self, a): me.done.append(a)
        def back(): me.done.append(('back', os.path.realpath(os.getcwd()) == os.path.realpath(me.root / 'data')))
        self.gone = unittest.mock.Mock(DeleteAppContainerProfile=lambda name: me.done.append(name) or 0)
        for p in (unittest.mock.patch.object(guard, 'take_back', back), unittest.mock.patch.object(servers, 'keys', Keys), unittest.mock.patch.object(container, 'userenv', self.gone, create=True), unittest.mock.patch.object(container, 'fine', lambda x: None, create=True)):
            p.start(); self.addCleanup(p.stop)

    def test_the_data_stays(self):
        self.assertEqual(leave.leave(self.root), 0)
        self.assertEqual(self.done, [('back', True), guard.NAME, guard.BUILTIN, files.NAME])
        self.assertTrue((self.root / 'data/history.db').exists())

    def test_the_kept_engine_goes_with_the_app(self):
        """It is a part of the app and has gigabytes, so it goes also when the chats and the models of the person stay."""
        kept = self.root / 'data' / backends.OWN[1] / 'x'; kept.mkdir(parents=True); (kept / 'm.gguf').write_text('m'); (self.root / 'data/system-engine.json').write_text('{}'); (self.root / 'data/models/own.gguf').write_text('own')
        self.assertEqual(leave.leave(self.root), 0); self.assertEqual(sorted(p.name for p in (self.root / 'data').iterdir()), ['history.db', 'models']); self.assertTrue((self.root / 'data/models/own.gguf').exists())

    def test_no_browser_can_start_what_is_gone(self):
        """The entry goes also when the data stays, and only if it is ours."""
        import registry, tabwin
        real = tabwin.Browsers; ours, theirs = (r'Software\Google\Chrome\NativeMessagingHosts\local.denbox.tab', str((self.root / 'data/shared-tab/local.denbox.tab.json').resolve())), (r'Software\Microsoft\Edge\NativeMessagingHosts\local.denbox.tab', 'C:\\elsewhere\\local.denbox.tab.json')
        with registry.made() as reg, unittest.mock.patch.object(tabwin, 'Browsers', lambda folder, _=None: real(folder, reg)):
            for key, file in (ours, theirs): registry.told(reg, reg.HKEY_CURRENT_USER, key, file)
            self.assertEqual(leave.leave(self.root), 0); self.assertEqual([registry.read(reg, reg.HKEY_CURRENT_USER, key) for key, _ in (ours, theirs)], [None, theirs[1]])
        with unittest.mock.patch.object(tabwin, 'leave', unittest.mock.Mock(side_effect=PermissionError)): self.assertEqual(leave.leave(self.root), 1)   # said, and nothing else is held up

    def test_everything_goes_after_a_yes(self):
        other = self.home / 'Documents'; other.mkdir(); (other / 'mine.gguf').write_text('mine')
        os.symlink(other, self.root / 'data/linked', True)
        (self.root / 'data/history.db').chmod(0o444)
        self.assertEqual(leave.leave(self.root, True), 0)
        self.assertFalse(self.root.exists())
        self.assertEqual((other / 'mine.gguf').read_text(), 'mine')
        self.assertEqual(self.done[4:], ['server.' + k for k in servers.shared()['KINDS']] + [cloud.ACCOUNT])

    def test_a_folder_that_was_moved_and_linked(self):
        """What belongs to the app goes from the other disk, too. The person's own things beside it stay."""
        other = self.home / 'big disk'; self.root.rename(other); (other / 'host.log').write_text('log'); (other / 'my photos').mkdir(); (other / 'my photos/a.jpg').write_text('mine')
        if sys.platform == 'win32': __import__('_winapi').CreateJunction(str(other), str(self.root))
        else: self.root.symlink_to(other, True)
        self.assertEqual(self.ended(lambda: leave.folder(self.root, 1)), None)
        self.assertFalse(os.path.lexists(self.root))
        self.assertEqual([p.relative_to(other).as_posix() for p in sorted(other.rglob('*'))], ['my photos', 'my photos/a.jpg'])

    def test_the_names_are_those_of_the_app(self):
        self.assertEqual({n for f in (ROOT / 'host').glob('*.cs') for n in re.findall(r'Path\.Combine\((?:paths\.)?root, "([^"]+)"', f.read_text('utf-8'), re.I)}, set(leave.OURS))

    def test_chats_on_another_disk_are_named(self):
        """Only the folder with the chats is a link. What it points to stays, so the person is told where that is."""
        self.assertEqual(self.said(False), ''); other = self.home / 'große Platte'; (self.root / 'data').rename(other)
        if sys.platform == 'win32': __import__('_winapi').CreateJunction(str(other), str(self.root / 'data'))
        else: (self.root / 'data').symlink_to(other, True)
        self.assertEqual(self.said(False), '')   # nothing is deleted, so there is nothing to say
        self.assertEqual(self.said(True), os.path.realpath(other) + '\n')
        self.assertFalse(os.path.lexists(self.root)); self.assertEqual((other / 'history.db').read_text(), 'chats')
        script = (ROOT / 'installer/DENBOX.iss').read_text('utf-8'); self.assertIn('ExecAndCaptureOutput(', script); self.assertIn("for I := 0 to GetArrayLength(Said.StdOut) - 1 do Places := Places + #13#10 + Said.StdOut[I];", script)
        # Asked a second time whether the app is closed: after the question, and before leave.py deletes.
        step = script[script.index('procedure CurUninstallStepChanged'):]
        self.assertEqual(step.count('if not Closed() then'), 2); self.assertLess(step.index('mbConfirmation'), step.rindex('if not Closed() then')); self.assertLess(step.rindex('if not Closed() then'), step.index('leave.py'))

    def test_folders_inside_on_another_disk_are_named(self):
        """The person has moved only the models, say, and left a link. What it points to stays, so it is named too."""
        other = self.home / 'große Platte'; (self.root / 'data/models').mkdir(exist_ok=True); (self.root / 'data/models').rename(other); (other / 'model.gguf').write_text('a model')
        if sys.platform == 'win32': __import__('_winapi').CreateJunction(str(other), str(self.root / 'data/models'))
        else: (self.root / 'data/models').symlink_to(other, True)
        self.assertEqual(self.said(False), '')
        self.assertEqual(self.said(True), os.path.realpath(other) + '\n')
        self.assertFalse(os.path.lexists(self.root)); self.assertEqual((other / 'model.gguf').read_text(), 'a model')

    def test_an_ordinary_folder_needs_no_word(self): self.assertEqual(self.said(True), '')

    def said(self, delete):
        with contextlib.redirect_stdout(io.StringIO()) as out: self.assertEqual(leave.leave(self.root, delete), 0)
        return out.getvalue()

    def test_it_gives_up_in_time(self):
        """Also when a round deletes nothing and brings no error."""
        with unittest.mock.patch.object(leave.shutil, 'rmtree', lambda *a, **k: None): self.assertIsInstance(self.ended(lambda: leave.folder(self.root, .2)), OSError)

    def ended(self, do):
        """What `do` raised, or None. It has five seconds, and one that never ends is left behind."""
        out = []
        def run():
            try: do(); out.append(None)
            except Exception as e: out.append(e)
        t = threading.Thread(target=run, daemon=True); t.start(); t.join(5)
        self.assertFalse(t.is_alive(), 'it never ends')
        return out[0]

    def test_no_protected_place_is_forgotten(self):
        named = {n for p in (ROOT / 'service').glob('*.py') for n in re.findall(r"'(DENBOX\.AI\.\w+)'", p.read_text('utf-8'))}
        leave.leave(self.root)
        self.assertEqual(set(self.done[1:]), named)

    def test_only_this_folder(self):
        other = self.home / 'Other'; other.mkdir()
        with contextlib.redirect_stderr(io.StringIO()): self.assertEqual(leave.leave(other, True), 1)
        self.assertTrue(other.exists())

    def test_what_is_left_is_said_for_what_it_is(self):
        """Keys that stay are not in the folder. The installer tells them by the exit code, and also when Python did not start at all."""
        tried = []
        class Stuck:
            def drop(self, account): tried.append(account); raise RuntimeError('no')
        with unittest.mock.patch.object(servers, 'keys', Stuck), contextlib.redirect_stderr(io.StringIO()): self.assertEqual(leave.leave(self.root, True), leave.KEYS)
        self.assertEqual(tried, ['server.' + k for k in servers.shared()['KINDS']] + [cloud.ACCOUNT])   # one that stays does not keep the others
        self.assertFalse(self.root.exists())
        self.assertEqual([leave.code(n) for n in (0, 1, leave.KEYS, 1 | leave.KEYS)], [0, 9, 10, 11])   # 1 is also what a Python that broke off gives
        script = (ROOT / 'installer/DENBOX.iss').read_text('utf-8'); rest = script[script.index('function Rest('):script.index('procedure CurUninstallStepChanged')]
        self.assertRegex(rest, r'if Code <> 9 then\s+Result := .*Credential Manager.*DENBOX AI connection/')
        self.assertRegex(rest, r'if DirExists\(Data\) then\s+Result := Result \+ .*Data')
        self.assertIn('if Code <> 0 then SuppressibleMsgBox(Rest(Code, Data)', script)
        self.assertIn("name='DENBOX AI connection'", (ROOT / 'service/vault.py').read_text('utf-8'))

    def test_a_failure_does_not_stop_the_rest(self):
        self.gone.DeleteAppContainerProfile = lambda name: 1 / 0
        with contextlib.redirect_stderr(io.StringIO()): self.assertEqual(leave.leave(self.root, True), 1)
        self.assertFalse(self.root.exists())


if __name__ == '__main__': unittest.main()
