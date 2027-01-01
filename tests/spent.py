"""Where the time of a start, a backup and a restore goes on this machine.   python tests/spent.py

A made-up person: 2,000 small files, 20 of 5 MB, and 300 documents in Knowledge. Everything is measured as a person has it, where each file is on the disk before the next comes
(`real`), and once with nothing waiting for the disk (`no wait`). The difference is the waiting. Then the parts of one pass of the longest tests in test_backup.py. No number here is a limit."""
import concurrent.futures, contextlib, os, pathlib, random, shutil, sqlite3, subprocess, sys, tempfile, time, unittest.mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / 'tests'), str(ROOT / 'service')]
import backup, denbox_service, places, spare, test_backup, test_backup_plan

told, waits = {}, [0, 0.]
real_sync, real_connect = os.fsync, sqlite3.connect


@contextlib.contextmanager
def part(name):
    began = time.perf_counter()
    try: yield
    finally: n, s = told.get(name, (0, 0)); told[name] = n + 1, s + time.perf_counter() - began


def sync(f):
    began = time.perf_counter(); real_sync(f); waits[0] += 1; waits[1] += time.perf_counter() - began


def connect(*a, **k):
    db = real_connect(*a, **k)
    with contextlib.suppress(sqlite3.Error, UnicodeError): db.execute('pragma synchronous=off')
    return db


def timed(what):
    began, waits[:] = time.perf_counter(), [0, 0.]; out = what(); return out, time.perf_counter() - began, tuple(waits)


def watched(module, name):
    real = getattr(module, name)
    def do(*a, **k):
        with part(f'{module.__name__}.{name}'): return real(*a, **k)
    return unittest.mock.patch.object(module, name, do)


class Person(test_backup.Data):
    """The helpers of the tests, with the data of a person."""
    def runTest(self): pass
    def much(self):
        self.fill(); r = random.Random(7)
        for n in range(2000): p = pathlib.Path(f'artifacts/day {n % 40}/note {n}.txt'); p.parent.mkdir(exist_ok=True); p.write_bytes(r.randbytes(r.randrange(200, 30_000)))
        for n in range(20): pathlib.Path(f'artifacts/picture {n}.png').write_bytes(r.randbytes(5_000_000))
        os.makedirs('knowledge/originals/made', exist_ok=True)
        for n in range(300): pathlib.Path(f'knowledge/originals/made/paper {n}.txt').write_bytes(r.randbytes(40_000))


def trip(name, wait):
    """One person from the first start to the end of a restore."""
    p = Person(); p.setUp()
    try:
        with contextlib.ExitStack() as s:
            s.enter_context(unittest.mock.patch.object(os, 'fsync', sync if wait else lambda f: None))
            if not wait: s.enter_context(unittest.mock.patch.object(sqlite3, 'connect', connect))
            row = []
            def say(what, t): row.append((what, t[1], t[2]))
            os.makedirs('empty'); os.chdir('empty'); say('first start, no data', timed(p.start)); p.end(); say('second start', timed(p.start)); p.end(); os.chdir('..'); shutil.rmtree('empty')
            p.much(); say('start with the data', timed(p.start))
            say('backup', timed(p.backed_up)); told.clear()
            with contextlib.ExitStack() as w:
                for m, n in ((backup, 'listed'), (backup, 'settled'), (backup, 'opens'), (spare, 'sound'), (places, 'mark'), (backup, 'drop')): w.enter_context(watched(m, n))
                say('check of the backup', timed(lambda: p.act('backupRestore', path=p.picked()))); parts = dict(told)
            say('end, move and start', timed(lambda: p.act('restoreConfirm')))
    finally: p.doCleanups()
    print(f'\n{name}', flush=True)
    for what, s, (n, t) in row: print(f'  {what:24} {s:7.2f} s' + (f', of it {t:6.2f} s in {n} waits of files for the disk' if n else ''), flush=True)
    for what, (n, s) in parts.items(): print(f'      {what:22} {n:5} times {s:7.2f} s', flush=True)


def one_pass():
    """One of the some 14 passes of test_the_message_after_a_restore_that_was_cut_off, part by part, as the tests run: without waiting for the disk, except in programs of their own."""
    p = test_backup_plan.Plan(); p.setUp(); told.clear()
    try:
        with unittest.mock.patch.object(os, 'fsync', lambda f: None), unittest.mock.patch.object(sqlite3, 'connect', connect), watched(backup, 'opens'), watched(denbox_service, 'Service'), watched(backup, 'resume'):
            p.fill(); p.start()
            with part('a backup'): path = p.backed_up()
            p.end(); keep = p.root / 'keep'
            ready = p.root / 'ready'; shutil.copytree(ROOT / 'service', ready / 'service', ignore=shutil.ignore_patterns('__pycache__'))   # the same service, with its modules compiled beforehand
            for d in ROOT.iterdir():
                if d.is_dir() and d.name in ('upstream', 'contracts', 'licences', 'web', 'config'): shutil.copytree(d, ready / d.name, ignore=shutil.ignore_patterns('__pycache__'))
            for f in ROOT.glob('*.json'): shutil.copy(f, ready)
            subprocess.run([sys.executable, '-I', '-B', '-m', 'compileall', '-q', str(ready / 'service')], check=True)
            for n in range(5):
                shutil.rmtree(keep, ignore_errors=True)
                with part('copy of the folder'): shutil.copytree('.', keep)
                with part('start'): p.start()
                with part('check of the backup'): p.act('backupRestore', path=path)
                with part('all files read'): test_backup.files()
                with part('restore'): backup.restore(p.service.unpacked); p.end(); backup.resume()
                with part('service as a program'): subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', str(ROOT / 'service/denbox_service.py'), test_backup.STORE], input=b'', capture_output=True, timeout=120)
                with part('Python alone'): subprocess.run([sys.executable, '-I', '-B', '-c', 'pass'])
                with part('Python, modules'): subprocess.run([sys.executable, '-I', '-B', '-c', 'import sys; sys.path.insert(0, sys.argv[1]); import denbox_service', str(ROOT / 'service')], check=True)
                with part('modules, compiled before'): subprocess.run([sys.executable, '-I', '-B', '-c', 'import sys; sys.path.insert(0, sys.argv[1]); import denbox_service', str(ready / 'service')], check=True)
    finally: p.doCleanups()
    print('\none pass of the long tests, on average', flush=True)
    for what, (n, s) in told.items(): print(f'  {what:24} {s / n:6.2f} s, {n} times', flush=True)


def files():
    """Small files, each in the ways it can be written."""
    print('\n500 files of 15 KB', flush=True)
    for name, way in (('written', lambda f: None), ('written, each waits for the disk', lambda f: (f.flush(), real_sync(f.fileno())))):
        with tempfile.TemporaryDirectory() as d:
            began = time.perf_counter()
            for n in range(500):
                with open(os.path.join(d, str(n)), 'xb') as f: f.write(b'x' * 15_000); way(f)
            print(f'  {name:34} {time.perf_counter() - began:6.2f} s', flush=True)
    with tempfile.TemporaryDirectory() as d, concurrent.futures.ThreadPoolExecutor(8) as side:
        def down(f):
            with f: f.flush(); real_sync(f.fileno())
        began = time.perf_counter()
        for n in range(500): f = open(os.path.join(d, str(n)), 'xb'); f.write(b'x' * 15_000); side.submit(down, f)
        side.shutdown(); print(f'  {"written, eight wait side by side":34} {time.perf_counter() - began:6.2f} s', flush=True)


if __name__ == '__main__':
    files(); one_pass(); trip('as a person has it', True); trip('the same, and nothing waits for the disk', False)
