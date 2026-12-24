"""A made-up secret in the real Credential Manager, under a name of its own that is removed again."""
import json, os, pathlib, subprocess, sys, tempfile, unittest, uuid

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'service'))
import contract, vault


@unittest.skipUnless(os.name == 'nt', 'the Credential Manager is a part of Windows')
class Secrets(unittest.TestCase):
    def setUp(self):
        self.name = f'DENBOX AI test {uuid.uuid4()}'
        self.vault = vault.Vault(self.name)
        for a in ('one', 'zwei ü/€'): self.addCleanup(self.vault.drop, a)

    def test_kept_changed_and_removed(self):
        self.assertIsNone(self.vault.get('one'))
        for text in ('made up', 'another, längerer 🙂', '', 'x' * vault.LONGEST):
            self.vault.put('one', text)
            self.assertEqual(self.vault.get('one'), text)
        self.vault.put('zwei ü/€', 'second')
        self.vault.drop('one')
        self.vault.drop('one')   # already gone: no error
        self.assertEqual((self.vault.get('one'), self.vault.get('zwei ü/€')), (None, 'second'))

    def test_too_long(self):
        with self.assertRaises(vault.Trouble) as e: self.vault.put('one', 'geheim' * 500)
        self.assertNotIn('geheim', str(e.exception))
        self.assertIsNone(self.vault.get('one'))

    def test_after_a_new_start_and_in_no_file(self):
        """Another process reads it, as after a new start. Nothing the app writes in between holds it: chats, copy, log or export."""
        secret = f'made-up-{uuid.uuid4()}'
        self.vault.put('one', secret)
        with tempfile.TemporaryDirectory() as folder:
            lines = b''.join(contract.line(type='request', id=n, body=b) + b'\n' for n, b in enumerate([dict(action='load'), dict(action='pref', key='theme', value='dark')], 1))
            p = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', str(ROOT / 'service/denbox_service.py'), str(ROOT / 'upstream/store.py')], cwd=folder, input=lines, capture_output=True, timeout=60)
            read = subprocess.run([sys.executable, '-B', '-c', 'import sys; sys.path.insert(0, sys.argv[1]); import vault; print(vault.Vault(sys.argv[2]).get("one"))', str(ROOT / 'service'), self.name], capture_output=True, text=True, timeout=60)
            export = subprocess.run([sys.executable, '-B', '-X', 'utf8', '-c', 'import json, runpy, sys; s, _ = runpy.run_path(sys.argv[1])["opened"](); print(json.dumps(s.export()))', str(ROOT / 'upstream/store.py')], cwd=folder, capture_output=True, timeout=60)
            self.assertEqual((read.stdout.strip(), export.returncode, p.returncode), (secret, 0, 0))
            self.assertIn('chats', json.loads(export.stdout))
            written = [f.read_bytes() for f in pathlib.Path(folder).rglob('*') if f.is_file()] + [p.stdout, p.stderr, export.stdout]
        self.assertGreater(len(written), 4)
        for raw in written:
            for code in ('utf-8', 'utf-16-le'): self.assertNotIn(secret.encode(code), raw)


if __name__ == '__main__': unittest.main()
