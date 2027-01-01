"""A restore that is cut off, and whose note of what was to be moved is then damaged (service/backup.py). A file of its own beside test_backup.py, so that both can run side by side: here a
whole restore is done again for each of its moves."""
import itertools, json, os, pathlib, re, shutil, subprocess, sys, unittest
from unittest import mock

from test_service import STORE
import backup, contract
from test_backup import Data, content, files


class Plan(Data):
    def test_a_plan_that_cannot_be_read(self):
        """Nothing was moved yet, so the app opens with the data that is there, and says it."""
        self.fill(); self.start(); path = self.backed_up(); self.say('newer words'); rows = content()['turns']
        for raw in (b'', b'{', b'[]', b'{}', b'"x"', b'\xff\xfe', b'[' * 100_000, b'{"kept":"../x","move":["history.db"],"place":["history.db"]}'):
            with self.subTest(raw[:20]):
                self.assertIn('restoreCheck', self.act('backupRestore', path=path)[0]); backup.restore(self.service.unpacked); self.end()
                pathlib.Path(backup.PLAN).write_bytes(raw); there = {n: d for n, d in files(but=('history', 'active')).items() if not n.startswith('restore-pending')}
                said = self.told(self.start()); self.assertIn('was not restored', said); self.assertIn('as it was before', said)
                self.assertEqual((content()['turns'], files(but=('history', 'active')), os.path.exists(backup.WAITING), os.path.exists('../x')), (rows, there, False, False))

    def test_a_plan_that_is_damaged_at_any_moment(self):
        """Ended right before each move, and then the note is damaged. The app says that the data is as it was only when it is; otherwise it stays closed, and everything is still there."""
        opened = closed = 0
        for stop, path, mine in self.moments():
            there = files(but=('active',))
            with self.subTest(stop=stop):
                try: said = self.told(self.start())
                except ValueError:
                    closed += 1; self.assertGreater(stop, 1); self.assertEqual({n: d for n, d in files(but=('active',)).items() if n != 'restore-pending/plan.json'}, {n: d for n, d in there.items() if n != 'restore-pending/plan.json'})
                    self.assertTrue(os.path.exists(backup.PLAN))
                else:
                    opened += 1; self.assertIn('as it was before', said); self.assertIn('newer words', str(content()['turns'])); self.assertEqual(files(but=('history', 'active')), mine); self.end()
        self.assertEqual((opened, closed), (1, stop - 1)); self.assertGreater(closed, 5)

    def moments(self):
        """A restore that is ended right before each of its moves, and whose note is then damaged: the number of the move, the backup, and the files as they were."""
        self.fill(); self.start(); path = self.backed_up(); self.say('newer words'); pathlib.Path('artifacts/big.bin').write_bytes(b'newer'); self.end(); keep = self.root / 'keep'; shutil.copytree('.', keep)
        class Ended(BaseException): pass
        real = os.rename
        for stop in range(1, 40):
            os.chdir(self.root); shutil.rmtree('data'); shutil.copytree(keep, 'data'); os.chdir('data')
            self.start(); mine = files(but=('history', 'active')); self.act('backupRestore', path=path); backup.restore(self.service.unpacked); self.end(); count = itertools.count(1)
            def rename(*a):
                if next(count) == stop: raise Ended
                real(*a)
            with mock.patch.object(backup.os, 'rename', rename):
                try: backup.resume(); return   # there are no more moves
                except Ended: pass
            pathlib.Path(backup.PLAN).write_bytes(b'{')
            yield stop, path, mine

    def test_the_message_after_a_restore_that_was_cut_off(self):
        """Whenever the app stays closed, the window says where everything is and what to do. The test does what it says: then the data is as it was, and the backup can be restored again."""
        host = (pathlib.Path(backup.__file__).parents[1] / 'host' / 'MainWindow.cs').read_text('utf-8')
        said = ''.join(json.loads(t) for t in re.findall(r'"(?:[^"\\]|\\.)*"', host.split('const string CutOff =')[1].split(';\n')[0]))
        self.assertIn('CutOff.Replace("{data}", paths.Data)', host); self.assertIn('Nothing was deleted.', said); self.assertEqual(re.findall(r'\{.*?\}[^\n]*', said), ['{data}', '{data}\\Backups'])
        for name in ('restore-pending', 'before-restore', 'replace', 'restore the backup again'): self.assertIn(name, said)
        closed = 0
        for stop, path, mine in self.moments():
            if stop == 1: continue   # the app opens, see above
            with self.subTest(stop=stop):
                p = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', str(pathlib.Path(backup.__file__).with_name('denbox_service.py')), STORE], input=b'', capture_output=True, timeout=60)
                self.assertEqual((p.returncode, [contract.answer(l) for l in p.stdout.splitlines()]), (1, [dict(v=2, type='fault', id=None, code='restore')]), p.stderr[-300:]); closed += 1
                away = self.root / f'away-{stop}'; os.rename('restore-pending', away)
                kept = max(n for n in os.listdir('Backups') if n.startswith('before-restore')); shutil.copytree(os.path.join('Backups', kept), '.', dirs_exist_ok=True); shutil.rmtree(os.path.join('Backups', kept))
                self.start(); self.assertIn('newer words', str(content()['turns'])); now = files(but=('history', 'active')); self.assertEqual({n: now.get(n) for n in mine}, mine)
                self.assertIn('restoreCheck', self.act('backupRestore', path=path)[0]); backup.restore(self.service.unpacked); self.end()
                self.assertIn('Restored the backup', self.told(self.start())); self.assertNotIn('newer words', str(content()['turns'])); self.end()
        self.assertEqual(closed, stop - 1); self.assertGreater(closed, 5)

    def test_a_plan_that_cannot_be_read_and_was_begun(self):
        """Some of the data is in Backups already. Opening now would show an empty app, so it stays closed, as before."""
        self.fill(); self.start(); path = self.backed_up(); self.act('backupRestore', path=path); backup.restore(self.service.unpacked); self.end()
        kept = json.loads(pathlib.Path(backup.PLAN).read_text('utf-8'))['kept']; os.makedirs(kept); os.rename('artifacts', os.path.join(kept, 'artifacts'))
        pathlib.Path(backup.PLAN).write_bytes(b'{')
        with self.assertRaises(ValueError): self.start()
        self.assertTrue(os.path.exists(os.path.join(kept, 'artifacts/big.bin')) and os.path.exists(backup.PLAN))


if __name__ == '__main__': unittest.main()
