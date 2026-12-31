"""Runs single tests again and again, side by side as tools/tests.py does it, and says what lay behind each failure.   python tests/again.py 200 test_backup.Restore.test_a_day_that_is_none*1000 …

The app turns many errors into one sentence for the person, and passes over some that do not matter to them. Here they are said: the error behind the sentence, every refusal of Windows to
remove or rename something, and which program had it open at that moment. Nothing is repeated to make a failure go away: one of 200 is a failure."""
import collections, contextlib, os, pathlib, re, subprocess, sys, tempfile, threading, time, traceback

ROOT = pathlib.Path(__file__).resolve().parent.parent
LANES, PIECE = 4, 10   # processes at a time, and how often one runs its test


def holders(path):
    """The programs that have this file or folder open, by name, as Windows says it."""
    if sys.platform != 'win32': return []
    import ctypes
    from ctypes import wintypes as w
    k, n = ctypes.WinDLL('kernel32', use_last_error=True), ctypes.WinDLL('ntdll')
    k.CreateFileW.restype, k.CreateFileW.argtypes = w.HANDLE, [w.LPCWSTR, w.DWORD, w.DWORD, ctypes.c_void_p, w.DWORD, w.DWORD, w.HANDLE]
    k.OpenProcess.restype, k.CloseHandle.argtypes = w.HANDLE, [w.HANDLE]
    k.QueryFullProcessImageNameW.argtypes = [w.HANDLE, w.DWORD, w.LPWSTR, ctypes.POINTER(w.DWORD)]
    h = k.CreateFileW(str(path), 0x80, 7, None, 3, 0x02000000, None)   # only its attributes; all may share it; folders, too
    if h == w.HANDLE(-1).value: return ['cannot be asked: %d' % ctypes.get_last_error()]
    try:
        state, out = (ctypes.c_void_p * 2)(), (ctypes.c_size_t * 512)()
        n.NtQueryInformationFile.argtypes = [w.HANDLE, ctypes.c_void_p, ctypes.c_void_p, w.ULONG, ctypes.c_int]
        if n.NtQueryInformationFile(h, state, out, ctypes.sizeof(out), 47): return ['no answer']   # FileProcessIdsUsingFileInformation
        said = []
        for pid in out[1:1 + ctypes.cast(out, ctypes.POINTER(w.ULONG))[0]]:
            p, name, size = k.OpenProcess(0x1000, False, pid), ctypes.create_unicode_buffer(1024), w.DWORD(1024)
            if p: k.QueryFullProcessImageNameW(p, 0, name, ctypes.byref(size)); k.CloseHandle(p)
            said.append('this test' if pid == os.getpid() else name.value.rsplit('\\', 1)[-1] or 'program %d' % pid)
        return said
    finally: k.CloseHandle(h)


def free(path):
    """Whether it could be renamed or removed now. Nothing is done to it."""
    if sys.platform != 'win32': return True
    import ctypes
    from ctypes import wintypes as w
    k = ctypes.WinDLL('kernel32', use_last_error=True)
    k.CreateFileW.restype, k.CreateFileW.argtypes, k.CloseHandle.argtypes = w.HANDLE, [w.LPCWSTR, w.DWORD, w.DWORD, ctypes.c_void_p, w.DWORD, w.DWORD, w.HANDLE], [w.HANDLE]
    h = k.CreateFileW(str(path), 0x10000, 7, None, 3, 0x02000000, None)   # DELETE, and all others may go on
    if h == w.HANDLE(-1).value: return ctypes.get_last_error() != 32
    k.CloseHandle(h); return True


def watch(folder, seen, over):
    """Which other programs open the files of a test, again and again as fast as it goes. Looking at them needs no right that could be in the way of a test."""
    while not over.is_set():
        for at, _, files in os.walk(folder):
            for f in files:
                for who in holders(os.path.join(at, f)):
                    if who != 'this test' and not who.startswith(('cannot', 'no answer')): seen[who, os.path.splitext(f)[1]] += 1
        time.sleep(.001)


def short(path): return '/'.join(pathlib.Path(os.fspath(path)).parts[-3:])


def ears(say):
    """What the app says to nobody."""
    for name in ('rmdir', 'unlink', 'remove', 'rename', 'replace'):
        def listen(*a, _real=getattr(os, name), _name=name, **k):
            try: return _real(*a, **k)
            except OSError as e:
                if not isinstance(e, FileNotFoundError):
                    began, who = time.perf_counter(), holders(a[0])
                    while not free(a[0]) and time.perf_counter() - began < 1: who += [w for w in holders(a[0]) if w not in who]
                    say(f'{_name} {short(a[0])}: {type(e).__name__} {getattr(e, "winerror", None) or e.errno}; open in {who or "nothing any more"}, free after {(time.perf_counter() - began) * 1000:.1f} ms' + (f'; in it {os.listdir(a[0])}' if _name == 'rmdir' and os.path.isdir(a[0]) else ''))
                raise
        setattr(os, name, listen)
    import backup, restwin
    rest_files = restwin.restdesk.F.shift.__globals__
    def unpack(*a, _real=backup.unpack, **k):
        try: return _real(*a, **k)
        except backup.Refused as e:
            at = e.__context__
            say('refused: ' + str(e)[:60] + ' | behind it: ' + (''.join(traceback.format_exception(type(at), at, at.__traceback__))[-1500:] + f' code {getattr(at, "sqlite_errorname", "")}' if at else 'nothing'))
            raise
    def shift(rec, want, *a, _real=rest_files['shift'], **k):
        out, dest = _real(rec, want, *a, **k), rec.v['dest']
        if not want and os.path.lexists(dest):
            began = time.perf_counter(); say(f'still there after undo: {short(dest)}, in it {os.listdir(dest) if os.path.isdir(dest) else "cannot be listed"}, open in {holders(dest)}, {out["state"]}')
            while os.path.lexists(dest) and time.perf_counter() - began < 2: time.sleep(.005)
            say(f'  {"gone by itself" if not os.path.lexists(dest) else "it stayed"} after {(time.perf_counter() - began) * 1000:.0f} ms')
        return out
    backup.unpack = unpack
    for names in (rest_files, vars(restwin.restdesk.F)): names['shift'] = shift


def child(name, count):
    import sqlite3, unittest
    sys.path[:0] = [str(ROOT / 'tests'), str(ROOT / 'service')]
    exec((ROOT / 'tools/tests.py').read_text('utf-8').split('START = """')[1].split('unittest.main')[0], {})   # as in the check: nothing waits for the disk
    heard = []
    case = unittest.defaultTestLoader.loadTestsFromName(name)   # loads the modules, too
    ears(heard.append)
    seen, over = collections.Counter(), threading.Event()
    if '--watch' in sys.argv: threading.Thread(target=watch, args=(tempfile.gettempdir(), seen, over), daemon=True).start()
    for _ in range(count):
        heard.clear(); r = unittest.TestResult(); began = time.perf_counter()
        unittest.defaultTestLoader.loadTestsFromName(name).run(r)
        bad = r.failures + r.errors
        if bad or heard: print(f'{"FAILED" if bad else "heard"} {name} after {time.perf_counter() - began:.1f} s at {time.strftime("%H:%M:%S")}', *heard, *([bad[0][1][-6000:]] if bad else []), sep='\n    ', flush=True)
        print('ran', bool(bad), flush=True)
    over.set()
    for (who, kind), n in seen.most_common(6): print(f'seen {who} {kind or "without an ending"} {n}', flush=True)


def main(count, names):
    want = {n.split('*')[0]: int(n.partition('*')[2] or count) for n in names}; names = list(want)
    left, lock, ran, bad, seen = [], threading.Lock(), collections.Counter(), collections.Counter(), collections.Counter()
    todo = {n: -(-want[n] // PIECE) for n in names}
    while any(todo.values()): left += [n for n in names if todo[n] and (todo.update({n: todo[n] - 1}) or True)]   # mixed, so that they run beside each other
    left.reverse()
    def lane():
        while True:
            with lock:
                if not left: return
                name = left.pop(); eye = ['--watch'] if len(left) % 4 == 0 else []   # looking on costs time, so only beside some
            with tempfile.TemporaryDirectory(prefix='da') as own:
                try: out = subprocess.run([sys.executable, '-X', 'utf8', '-B', __file__, '--child', name, str(PIECE), *eye], capture_output=True, timeout=1200, env=os.environ | dict(TMP=own, TEMP=own, TMPDIR=own)); said = (out.stdout + out.stderr).decode('utf-8', 'replace')
                except subprocess.TimeoutExpired: said = 'did not end'
                time.sleep(.2)
            with lock:
                ran[name] += len(re.findall(r'^ran ', said, re.M)); bad[name] += len(re.findall(r'^ran True', said, re.M))
                for who, kind, n in re.findall(r'^seen (.+) (\S+) (\d+)\r?$', said, re.M): seen[who, kind] += int(n)
                if more := re.sub(r'(?m)^(ran (True|False)|seen .+)\r?\n', '', said).strip(): print(more, flush=True)
    began = time.monotonic(); lanes = [threading.Thread(target=lane) for _ in range(LANES)]
    for t in lanes: t.start()
    for t in lanes: t.join()
    for n in names: print(f'{n}: {bad[n]} of {ran[n]} failed')
    for (who, kind), n in seen.most_common(12): print(f'other programs that had files of the tests open: {who}, {kind}, seen {n} times')
    print(f'{time.monotonic() - began:.0f} s')
    return any(bad.values()) or any(ran[n] < want[n] for n in names)


if __name__ == '__main__':
    sys.exit(child(sys.argv[2], int(sys.argv[3])) if sys.argv[1] == '--child' else main(int(sys.argv[1]), sys.argv[2:]))
