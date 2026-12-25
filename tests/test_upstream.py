"""The check of upstream/ finds every kind of difference, and an import that fails changes nothing."""
import json, os, pathlib, re, runpy, shutil, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
U = runpy.run_path(str(ROOT / 'tools/upstream.py'))


class Upstream(unittest.TestCase):
    def setUp(self):
        self.root = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root)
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
        for name in shipped:
            for loaded in re.findall(r"'(\w+\.py)'", (ROOT / 'upstream' / name).read_text('utf-8')):
                with self.subTest(file=name, loads=loaded): self.assertIn(loaded, shipped | mac_only)
        app = self.root / 'app'; app.mkdir()
        for name in shipped: shutil.copy(ROOT / 'upstream' / name, app)
        here = os.getcwd(); os.chdir(self.root)
        try:
            store, _ = runpy.run_path(str(app / 'store.py'))['opened'](); store.db.close()
            self.assertEqual(runpy.run_path(str(app / 'servers.py'))['window']([dict(role='user', content='1;2;3')], 100, None), 8192)
        finally: os.chdir(here)

    def test_record(self):
        record = json.loads((ROOT / 'UPSTREAM.json').read_text('utf-8'))
        self.assertRegex(record['commit'], '^[0-9a-f]{40}$')
        for name in record['files']:   # nothing that is only for the Mac
            self.assertNotRegex(name, r'(?i)\.(swift|command|icns|plist|app|dylib)$|^(package|launcher|browser|control|microphone|\.engineering)/|^built\.html$')


if __name__ == '__main__': unittest.main()
