"""The check of upstream/ finds every kind of difference, and an import that fails changes nothing."""
import json, os, pathlib, re, runpy, shutil, subprocess, sys, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
U = runpy.run_path(str(ROOT / 'tools/upstream.py'))


class Upstream(unittest.TestCase):
    def setUp(self):
        self.root = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, onexc=lambda again, path, _: (os.chmod(path, 0o600), again(path)))   # Windows deletes no file that may only be read, and git makes such files
        shutil.copy(ROOT / 'UPSTREAM.json', self.root)
        shutil.copytree(ROOT / 'upstream', self.root / 'upstream')

    def test_unchanged(self): self.assertEqual(U['problems'](), [])

    def test_one_byte(self):
        path = self.root / 'upstream/store.py'
        path.write_bytes(path.read_bytes().replace(b'\n', b'\r\n', 1))
        self.assertEqual(U['problems'](self.root), ['changed: store.py'])

    def test_missing_and_extra(self):
        (self.root / 'upstream/store.py').rename(self.root / 'upstream/other.py')
        self.assertEqual(U['problems'](self.root), ['missing: store.py', 'not in UPSTREAM.json: other.py'])

    def test_no_import_over_changes(self):
        (self.root / 'upstream/store.py').write_bytes(b'mine')
        with self.assertRaises(SystemExit): U['take'](str(ROOT), '0' * 40, root=self.root)
        self.assertEqual((self.root / 'upstream/store.py').read_bytes(), b'mine')

    def test_the_app_has_every_file_that_a_shared_file_loads(self):
        """build.ps1 copies single files of upstream/ into the app. One that is missing there would fail only on the PC of a person."""
        line, = [l for l in (ROOT / 'build.ps1').read_text('utf-8').splitlines() if l.startswith('Copy-Item upstream\\store.py')]
        shipped = set(re.findall(r'upstream\\(\w+\.py)', line))
        mac_only = {'agentworker.py', 'gate.py', 'llamacpp.py', 'health.py', 'models.py', 'ocr.py'}   # loaded only for what Windows does not do
        self.assertLessEqual({p.name for p in (ROOT / 'upstream').glob('linked*.py')}, shipped)   # linked.py puts these names together, so the search below does not see them
        here_ = {p.name for p in (ROOT / 'service').glob('*.py')}   # service/macparts.py takes them from there
        for name in shipped:
            for loaded in re.findall(r"'(\w+\.py)'", (ROOT / 'upstream' / name).read_text('utf-8')):
                with self.subTest(file=name, loads=loaded): self.assertIn(loaded, shipped | mac_only | here_)
        app = self.root / 'app' / 'upstream'; app.mkdir(parents=True); shutil.copytree(ROOT / 'service', app.parent / 'service', ignore=shutil.ignore_patterns('__pycache__')); shutil.copytree(ROOT / 'contracts', app.parent / 'contracts')
        for name in shipped: shutil.copy(ROOT / 'upstream' / name, app)
        text = '''import runpy, sys; up, sys.path[:0] = sys.argv[1], [sys.argv[2]]
import denbox_service, turnwin   # these load every other one
store, _ = runpy.run_path(up + '/store.py')['opened'](); store.db.close()
assert runpy.run_path(up + '/servers.py')['window']([dict(role='user', content='1;2;3')], 100, None) == 8192'''
        p = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', '-c', text, str(app), str(app.parent / 'service')], cwd=self.root, env=os.environ | dict(DENBOX_NO_KEYCHAIN='1'), capture_output=True, text=True, encoding='utf-8')
        self.assertEqual((p.returncode, p.stderr), (0, ''))

    def test_every_shared_file_of_the_app_was_looked_at(self):
        """tools/parts.py refuses an app with a file that is not in licences/files.txt. Here that is seen before a build."""
        line, = [l for l in (ROOT / 'build.ps1').read_text('utf-8').splitlines() if l.startswith('Copy-Item upstream\\store.py')]
        self.assertLessEqual({n.replace('\\', '/') for n in re.findall(r'upstream\\[\w.]+', line)}, set((ROOT / 'licences/files.txt').read_text('utf-8').splitlines()))

    def test_version_is_that_of_the_pinned_files(self):
        record = json.loads((ROOT / 'UPSTREAM.json').read_text('utf-8'))
        self.assertEqual(record['version'], json.loads((ROOT / 'upstream/help.json').read_text('utf-8'))['version'])

    def test_import_records_the_version_of_the_commit(self):
        mac = self.root / 'mac'
        git = lambda *a: subprocess.run(['git', '-C', str(mac), '-c', 'user.name=t', '-c', 'user.email=t@invalid', '-c', 'core.autocrlf=false', '-c', 'commit.gpgsign=false', *a],
                                        check=True, capture_output=True, text=True).stdout.strip()
        shutil.copytree(self.root / 'upstream', mac)
        (mac / 'help.json').write_text(json.dumps(dict(version='9.8.7')), 'utf-8')
        (mac / 'built.html').write_bytes(b'page')
        git('init', '-q'); git('add', '-A', '-f'); git('commit', '-q', '-m', 'made up')
        commit = git('rev-parse', 'HEAD')
        self.assertIn('help.json', U['take'](str(mac), commit, root=self.root))
        record = json.loads((self.root / 'UPSTREAM.json').read_text('utf-8'))
        self.assertEqual((record['commit'], record['version'], record['published']), (commit, '9.8.7', False))   # it is only on this computer

    def test_only_a_commit_of_a_branch_on_github_counts_as_published(self):
        mac = self.root / 'mac'; mac.mkdir()
        git = lambda *a: subprocess.run(['git', '-C', str(mac), '-c', 'user.name=t', '-c', 'user.email=t@invalid', '-c', 'commit.gpgsign=false', *a], check=True, capture_output=True, text=True).stdout.strip()
        git('init', '-q'); git('commit', '-q', '--allow-empty', '-m', 'one'); commit = git('rev-parse', 'HEAD')
        known = lambda: U['published'](mac, commit, 'OpenIteration/DENBOX-AI')
        self.assertFalse(known())
        git('remote', 'add', 'copy', str(self.root / 'elsewhere')); git('update-ref', 'refs/remotes/copy/main', commit)
        self.assertFalse(known())   # another folder is not GitHub
        for url in (str(self.root / 'OpenIteration' / 'DENBOX-AI'), str(self.root / 'github.com' / 'OpenIteration' / 'DENBOX-AI'), 'https://example.com/OpenIteration/DENBOX-AI.git',
                    'https://notgithub.com/OpenIteration/DENBOX-AI'):   # not even when its path ends like the one there
            git('config', 'remote.copy.url', url)
            self.assertFalse(known(), url)
        for url in ('git@github.com:OpenIteration/DENBOX-AI.git', 'ssh://git@github.com/OpenIteration/DENBOX-AI', 'https://someone@github.com/OpenIteration/DENBOX-AI/'):
            git('config', 'remote.copy.url', url)
            self.assertTrue(known(), url)
        git('config', 'remote.copy.url', str(self.root / 'elsewhere'))
        git('remote', 'add', 'origin', 'https://github.com/OpenIteration/DENBOX-AI.git')
        self.assertFalse(known())
        git('update-ref', 'refs/remotes/origin/main', commit)
        self.assertTrue(known())
        self.assertIn('tools\\upstream.py published', (ROOT / 'package.ps1').read_text('utf-8'))

    def test_record(self):
        record = json.loads((ROOT / 'UPSTREAM.json').read_text('utf-8'))
        self.assertRegex(record['commit'], '^[0-9a-f]{40}$')
        for name in record['files']:   # nothing that is only for the Mac
            self.assertNotRegex(name, r'(?i)\.(swift|command|icns|plist|app|dylib)$|^(package|launcher|browser|control|microphone|\.engineering)/|^built\.html$')


if __name__ == '__main__': unittest.main()
