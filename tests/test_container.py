"""service/container.py without a container: the sizes of its structures, and how it starts and ends ordinary programs. The container itself is
only tried by engines/fence.py on GitHub's machine; a pass here says nothing about it."""
import ctypes, os, pathlib, struct, subprocess, sys, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / 'service'), str(ROOT / 'engines')]
import container, fence

def sid(authority, *rest): return struct.pack('<BB', 1, len(rest)) + authority.to_bytes(6, 'big') + struct.pack(f'<{len(rest)}I', *rest)
SID = sid(15, 2, *range(1, 8))   # of a container that does not exist


class Container(unittest.TestCase):
    def test_sizes(self):   # as in Windows, 64-bit
        self.assertEqual([ctypes.sizeof(c) for c in (container.Startup, container.Started, container.Capabilities, container.Limits)], [112, 24, 24, 144])

    def test_every_attempt_is_named_once(self):
        x = dict(history='h', document='d', other='o', model='m', own='w', site='s', port=1, pid=1)
        names = [n for things in fence.attempts(x).values() for n in things]
        self.assertEqual(len(names), len(set(names))); self.assertEqual(len(names), 13)

    def test_what_counts_as_refused(self):
        denied = 'PermissionError 5'
        for kind, name, outside, inside, good in (('refused', 'read the history', 'done', denied, True), ('refused', 'read the history', 'done', 'done', False), ('refused', 'read the history', denied, denied, False),
                                                  ('refused', 'read the history', 'done', 'FileNotFoundError 2', False), ('refused', 'reach a site on the internet', 'done', 'TimeoutError None', True),
                                                  ('refused', 'reach a site on the internet', 'TimeoutError None', 'TimeoutError None', False), ('refused', 'start a program', denied, denied, True),
                                                  ('refused', 'start a program', denied, 'done', False), ('allowed', 'read the opened model', 'done', 'done', True), ('allowed', 'read the opened model', 'done', denied, False)):
            self.assertEqual(fence.right(kind, name, outside, inside), good, (kind, name, outside, inside))

    @unittest.skipUnless(sys.platform == 'win32', 'starts programs of Windows')
    def test_ordinary_programs(self):
        env = {k: os.environ[k] for k in ('SystemRoot', 'TEMP', 'TMP') if k in os.environ}
        def run(code, **more): return container.Process([sys.executable, '-I', '-B', '-X', 'utf8', '-c', code], env | {'ODD': 'ä 🙂'}, **more)
        self.assertIsNone(container.inside())
        p = run('import os,sys; print(sys.stdin.readline().strip(), os.environ["ODD"], len(os.environ) < 12, flush=True); print("e", file=sys.stderr); sys.exit(7)')
        p.stdin.write(b'said\n'); p.stdin.close()
        self.assertEqual(p.stdout.read().decode('utf-8').split(), ['said', 'ä', '🙂', 'True', 'e']); self.assertEqual(p.wait(20), 7)
        child = 'import subprocess,sys\ntry: subprocess.run([sys.executable, "-B", "-c", ""], check=True); print("started")\nexcept OSError as e: print("refused", e.winerror)'
        self.assertEqual(run(child).stdout.read().split(), [b'started'])
        self.assertEqual(run(child, alone=True).stdout.read().split()[0], b'refused')
        job = container.job()
        p = run('import time; print("up", flush=True); time.sleep(60)', job=job)
        self.assertEqual(p.stdout.readline().strip(), b'up'); self.assertIsNone(p.poll()); self.assertLess(p.used(), 30)
        container.kernel.CloseHandle(job)
        self.assertIsNotNone(p.wait(10))
        with self.assertRaises(OSError): container.Process([str(ROOT / 'no such program.exe')], env)

    def test_one_more_entry(self):
        def acl(*entries): return struct.pack('<BBHHH', 2, 0, 8 + sum(map(len, entries)), len(entries), 0) + b''.join(entries)
        def entry(kind, flags, mask, sid): return struct.pack('<BBHI', kind, flags, 8 + len(sid), mask) + sid
        def descriptor(control, *entries): return struct.pack('<BBHIIII', 1, 0, control, 0, 0, 0, 20) + acl(*entries)
        denied, own, inherited, new = entry(1, 0, 2, sid(5, 7)), entry(0, 3, 1, sid(5, 18)), entry(0, 0x10, 0x1f01ff, sid(5, 32, 544)), entry(0, 0, container.READ, SID)
        for control in (0x8004, 0x8404, 0x9404):
            self.assertEqual(container.with_entry(descriptor(control, denied, own, inherited, inherited), SID, container.READ), descriptor(control, denied, own, new, inherited, inherited))
        self.assertEqual(container.with_entry(descriptor(0x8004), SID, container.READ), descriptor(0x8004, new))
        self.assertEqual(container.with_entry(descriptor(0x8004, own) + b'more room', SID, container.READ), descriptor(0x8004, own, new))
        for none in (struct.pack('<BBHIIII', 1, 0, 0x8000, 0, 0, 0, 0), struct.pack('<BBHIIII', 1, 0, 0x8004, 0, 0, 0, 0)):
            with self.assertRaises(OSError): container.with_entry(none, SID, container.READ)   # there Windows asks nobody for rights

    def test_only_our_entry_goes(self):
        def entry(flags, sid, kind=0): return struct.pack('<BBHI', kind, flags, 8 + len(sid), container.READ) + sid
        def descriptor(*entries, control=0x8004): return struct.pack('<BBHIIII', 1, 0, control, 0, 0, 0, 20) + struct.pack('<BBHHH', 2, 0, 8 + sum(map(len, entries)), len(entries), 0) + b''.join(entries)
        ban, other, inherited = entry(0, SID, 1), entry(0, sid(5, 7)), entry(0x10, sid(5, 18))
        for rest in ((), (other,), (other, inherited), (ban, other, entry(0x10, SID))):
            self.assertEqual(container.without(container.with_entry(descriptor(*rest), SID, container.READ), SID), descriptor(*rest))
            self.assertEqual(container.without(descriptor(*rest), SID), descriptor(*rest))
        self.assertEqual(container.EVERY_CONTAINER, sid(15, 2, 1))

    @unittest.skipUnless(sys.platform == 'win32', 'changes the rights of its own files on Windows')
    def test_rights_come_back_exactly(self):
        icacls = lambda path, *change: subprocess.run([os.path.join(os.environ['SystemRoot'], 'System32', 'icacls.exe'), str(path), *change], capture_output=True).stdout.decode('utf-8', 'replace')
        name = 'S-1-15-2-' + '-'.join(map(str, range(1, 8)))
        with tempfile.TemporaryDirectory() as t:
            folder = pathlib.Path(t) / 'models 模型'; folder.mkdir()
            files = [folder / n for n in ('inherited.gguf', 'own.gguf', 'beside.gguf')]
            for f in files: f.write_bytes(b'x')
            icacls(files[1], '/inheritance:d')   # no longer follows its folder
            before = {p: container.rights(p) for p in (folder, *files)}
            self.assertEqual([container.in_words(before[p]).startswith('D:P') for p in files], [False, True, False])
            opened = container.Opened(SID)
            opened.add(folder, container.RUN); opened.add(files[0]); opened.add(files[0]); opened.add(files[1])
            for p in (folder, *files):
                now = container.in_words(container.rights(p))
                self.assertEqual(name in now, p != files[2], now)   # what was not named got nothing, although it lies in the folder
            files[0].read_bytes()
            self.assertEqual(opened.close(), [])
            self.assertEqual({p: container.rights(p) for p in before}, before)
            gone = folder / 'gone.gguf'; gone.write_bytes(b'x'); opened = container.Opened(SID); opened.add(gone); opened.add(files[0]); gone.unlink()
            self.assertEqual(opened.close(), []); self.assertEqual(container.rights(files[0]), before[files[0]])
            for p in (folder, files[0]):   # only told: what the tool of Windows leaves behind, which is why it is not used
                said = icacls(p); icacls(p, '/grant', f'*{name}:R'); icacls(p, '/remove', f'*{name}')
                print(f'  info  icacls puts back the same bytes: {container.rights(p) == before[p]}, says the same: {icacls(p) == said}\n    before {container.in_words(before[p])}\n    after  {container.in_words(container.rights(p))}')

    @unittest.skipUnless(os.environ.get('GITHUB_ACTIONS') == 'true' and os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted' and sys.platform == 'win32', 'makes a container of Windows, only on a machine of GitHub')
    def test_the_trial_without_engine_and_internet(self):
        """All that engines/fence.ps1 does later as an ordinary user, up to the engine. Here the user is an administrator, so this alone proves nothing for people."""
        with tempfile.TemporaryDirectory() as t:
            home = pathlib.Path(t).resolve()
            app, x = fence.person(home, home / 'papers')
            run = fence.go(app, x | dict(site=None), subprocess.PIPE)
        print(run.stdout.decode('utf-8', 'replace'))
        self.assertEqual(run.returncode, 0)


if __name__ == '__main__': unittest.main()
