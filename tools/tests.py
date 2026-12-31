"""Runs tests/test_*.py side by side, one process for each file, and says at the end what was wrong.   python tools/tests.py [how many at a time]

Each file gets a folder of its own for temporary files, and its output is printed whole when it has ended. FILES says what has to be there: a file that is missing, that is not listed,
or that ran fewer tests than listed is a failure, so nothing can go missing unseen. After adding tests, raise its number here."""
import os, pathlib, re, shutil, signal, subprocess, sys, tempfile, threading, time, uuid

ROOT = pathlib.Path(__file__).resolve().parent.parent
LIMIT = 300   # seconds for one file
LONGER = dict(test_backup=600, test_spare=600, test_spare_torn=600, test_mac_pages=1500, test_mac_orders=900)   # and for those that need half of it or more: the same machine of GitHub is twice as slow on some days
# How a file is run: nothing waits until the disk has really written, because the made-up histories are written thousands of times. So these tests do not show what is left after a power
# cut. A program that a test starts, such as the service that is ended by force, writes as always.
START = """import os, sqlite3, unittest
opened = sqlite3.connect
def connect(*a, **k):
    db = opened(*a, **k)
    try: db.execute('pragma synchronous=off')
    except (sqlite3.Error, UnicodeError): pass   # a damaged one: the app is to find that out by itself. An error here would keep the file open
    return db
sqlite3.connect, os.fsync = connect, lambda f: None
unittest.main(module=None)"""
# How many tests each file has at least. The ones that take longest come first, so that no long one is left for the end.
FILES = dict(test_rest=10, test_backup=24, test_removal=13, test_door_long=14, test_door=25, test_door_kept=12, test_spare_torn=10, test_spare=20, test_answers=31, test_prompt=8, test_danger=10, test_download=40, test_late=6, test_chats=26, test_servers=24, test_attach=28, test_places=31, test_engine=5, test_cloud=36, test_knowledge=40, test_page=19,
             test_shared=9, test_service=13, test_backends=9, test_guard=16, test_parts=24, test_vault=3, test_health=8, test_doctor=12, test_engines=3, test_upstream=10, test_linked=13, test_scene=14, test_package=34, test_memory=7, test_hub=9, test_online=8,
             test_engine_build=7, test_parity=8, test_perflimiter=4, test_pick=5, test_checks=6,
             test_files=46, test_container=8, test_hardware=7, test_companion=19, test_compcontrol=37, test_turnwin=45,
             test_tabwin=24, test_mac=18, test_mac_pages=4, test_mac_orders=1, test_talks=2, test_beforelookup=8, test_ledgerwin=10)
# These run by themselves, when the others have ended.
ALONE = dict(test_mac_pages='a window for pages that has only some seconds to load each', test_mac_orders='many such windows at once', test_talks='the same window', test_files='the container of the reader, its limit for memory, and readers that get only a few seconds', test_container='a container, and programs that are ended',
             test_hardware='compares the free memory with what Windows says a moment later', test_companion='there is one pipe for each person, and its answers are timed')


def end(p):
    """Ends a program with everything that it has started."""
    if sys.platform == 'win32': subprocess.run([os.path.join(os.environ['SystemRoot'], 'System32', 'taskkill.exe'), '/F', '/T', '/PID', str(p.pid)], capture_output=True)
    else:
        try: os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError: pass
    p.kill()
    p.wait(30)


def run(name, least, tests, room, limit):
    """(what is wrong, or '', the number of tests, seconds, all that it said)"""
    own, said, began = os.path.join(room, name.removeprefix('test_')), os.path.join(room, name + '.txt'), time.monotonic()
    os.mkdir(own)   # as any other folder in there; those of tempfile have rights of their own
    with open(said, 'wb') as out:
        p = subprocess.Popen([sys.executable, '-X', 'utf8', '-B', '-c', START, 'discover', '-v', '--durations', '3', '-s', str(tests), '-p', name + '.py'],
                             stdin=subprocess.DEVNULL, stdout=out, stderr=out, env=os.environ | dict(TMP=own, TEMP=own, TMPDIR=own), start_new_session=sys.platform != 'win32')
        try: code = p.wait(limit)
        except subprocess.TimeoutExpired: code = None; end(p)
    text = pathlib.Path(said).read_text('utf-8', 'replace')
    count = int((re.findall(r'^Ran (\d+) tests? in ', text, re.M) or [0])[-1])
    if code is None: wrong = f'did not end within {limit} seconds and was stopped'
    elif code: wrong = f'exit code {code}'
    elif not count: wrong = 'ran no test at all'
    elif count < least: wrong = f'ran {count} tests, and {least} are listed in tools/tests.py'
    else: wrong = ''
    shutil.rmtree(own, ignore_errors=True)
    return wrong, count, time.monotonic() - began, text


def main(files=FILES, alone=ALONE, tests=ROOT / 'tests', lanes=4, limit=LIMIT):
    here, began, lock, results = {p.stem for p in pathlib.Path(tests).glob('test_*.py')}, time.monotonic(), threading.Lock(), {}
    bad = [f'{n}.py is listed in tools/tests.py, but it is not there' for n in files if n not in here] + [f'{n}.py is not listed in tools/tests.py' for n in sorted(here - files.keys())]
    room = os.path.join(tempfile.gettempdir(), 'dt' + uuid.uuid4().hex[:6])   # short, because the tests make long paths of their own in it
    os.mkdir(room)

    def lane(names):
        while True:
            with lock:
                if not names: return
                name = names.pop(0)
            try: wrong, count, seconds, text = run(name, files.get(name, 1), tests, room, LONGER.get(name, limit))
            except Exception as e: wrong, count, seconds, text = f'could not be run: {type(e).__name__} {e}', 0, 0, ''
            with lock:
                results[name] = wrong, count, seconds
                print(f'---- {name}.py: {count} tests in {seconds:.1f} s, {wrong or "ok"}', text.rstrip(), sep='\n', flush=True)

    order = [n for n in files if n in here] + sorted(here - files.keys())
    try:
        for names, width in (([n for n in order if n not in alone], lanes), ([n for n in order if n in alone], 1)):
            threads = [threading.Thread(target=lane, args=(names,)) for _ in range(width)]
            for t in threads: t.start()
            for t in threads: t.join()
    finally: shutil.rmtree(room, ignore_errors=True)
    bad += [f'{n}.py: {results[n][0]}' if n in results else f'{n}.py was not run' for n in order if n not in results or results[n][0]]
    count, least = sum(r[1] for r in results.values()), sum(files.values())
    if count < least: bad.append(f'{count} tests ran, and {least} are listed')
    print('---- the longest: ' + ', '.join(f'{n} {s:.0f} s' for n, (_, _, s) in sorted(results.items(), key=lambda r: -r[1][2])[:6]))
    print(f'---- {count} tests in {len(results)} files, {time.monotonic() - began:.0f} s, {lanes} at a time')
    for b in bad: print('  FAIL ', b)
    print(flush=True, end='')
    return bad


if __name__ == '__main__': sys.exit(bool(main(lanes=int(sys.argv[1]) if len(sys.argv) > 1 else 4)))
