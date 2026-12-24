"""Card W16: tries the engines of engines.json with one small model. engines/run.ps1 starts it, only on GitHub's machine.

    python -I measure.py files  <folder>     lists what is in the packages, and starts none of it; also puts the model at a long and an odd path
    python -I measure.py online              says 'online', or why not
    python -I measure.py all    <folder>     measures; as an ordinary user, with the network blocked
    python -I measure.py hold   <folder> <engine>     starts an engine and waits to be killed

It records what happened and gives no marks. A server's processor and a tiny model say nothing about the PCs people have."""
import contextlib, ctypes, fnmatch, hashlib, http.client, json, os, pathlib, platform, re, socket, statistics, subprocess, sys, time, urllib.request, zipfile

RULES = json.loads((pathlib.Path(__file__).resolve().parent / 'engines.json').read_text('utf-8'))
OPTIONS = ['--host', '127.0.0.1', '-c', '4096', '--parallel', '1', '--cache-ram', '0', '--no-webui', '--no-slots', '--offline', '-t', str(os.cpu_count())]
ENGINES = {'llama.cpp': ('llama/llama-server.exe', []), 'llama.cpp, plain x64 only': ('plain/llama-server.exe', []), 'llamafile': ('llamafile.exe', ['--server', '--gpu', 'disable'])}
PROMPTS = {'short': 'Name three colours and say one sentence about each.', 'German, emoji': 'Erkläre in zwei Sätzen, warum der Himmel blau ist 🙂.',
           'long': 'Summarise this list.\n' + '\n'.join(f'Item {n}: the made-up box number {n * 37 % 101} stands on shelf {n % 7}.' for n in range(1, 41))}
WORDS = 64   # tokens of each answer; the end of the answer is ignored, so all are equally long


def files(folder):
    """Every file with its size, hash and licence, and which known parts a program names inside. Nothing is started."""
    out, inside = [], RULES['inside']
    def look(package, name, data):
        rule = next((r for r in RULES['files'][package] if fnmatch.fnmatchcase(name, r['pattern'])), None) or dict(what='UNKNOWN', licence='UNKNOWN', **{'from': ''})
        out.append(dict(package=package, file=name, size=len(data), sha256=hashlib.sha256(data).hexdigest(), what=rule['what'], licence=rule['licence'], read_in=rule['from'],
                        inside=[k for k, words in inside.items() if any(w.encode() in data for w in words)],
                        licence_titles=sorted({m.decode('utf-8', 'replace') for m in re.findall(rb'License for ([ -~]{2,60})\n=+', data)})))
    for f in sorted((folder / 'llama').rglob('*')):
        if f.is_file(): look('llama.cpp', f.relative_to(folder / 'llama').as_posix(), f.read_bytes())
    look('llamafile', 'llamafile.exe', (folder / 'llamafile.exe').read_bytes())
    try:
        with zipfile.ZipFile(folder / 'llamafile.exe') as z:   # the program is also a ZIP file with more files in it
            for i in z.infolist():
                if not i.is_dir(): look('llamafile', 'inside/' + i.filename, z.read(i))
    except (zipfile.BadZipFile, NotImplementedError, RuntimeError) as e: print('llamafile as ZIP:', type(e).__name__, e)
    (folder / 'results/files.json').write_text(json.dumps(out, indent=1, ensure_ascii=False), 'utf-8')
    for f in out: print(f'{f["package"]:10} {f["size"]:>11}  {f["file"][:60]:60} {f["licence"]}  {", ".join(f["inside"])}')
    for f, long in zip(places(folder), ('', '\\\\?\\' if sys.platform == 'win32' else '')):   # the same model once more, without a copy
        os.makedirs(long + str(f), exist_ok=True)
        if not os.path.exists(at := long + str(f / 'model.gguf')): os.link(folder / 'model.gguf', at)
    print(f'{len(out)} files, {sum(f["licence"] == "UNKNOWN" for f in out)} with an unknown licence')


def places(folder): return folder / 'places' / 'modèle 聊天 🙂', folder / 'places' / os.sep.join(['a long folder name for a test'] * 9)


def online():
    said = []
    for site in ('https://www.microsoft.com', 'https://github.com'):
        try:
            urllib.request.urlopen(site, timeout=10).close()
            return 'online'
        except Exception as e: said.append(f'{site}: {type(e).__name__} {e}')
    return '; '.join(said)


if sys.platform == 'win32':
    from ctypes import wintypes as w
    kernel, psapi = ctypes.WinDLL('kernel32', use_last_error=True), ctypes.WinDLL('psapi', use_last_error=True)
    kernel.CreateJobObjectW.restype = kernel.OpenProcess.restype = w.HANDLE
    kernel.CreateJobObjectW.argtypes = [ctypes.c_void_p, w.LPCWSTR]
    kernel.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
    kernel.SetInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD]
    kernel.QueryInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD, ctypes.c_void_p]
    kernel.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
    kernel.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]
    kernel.CloseHandle.argtypes = [w.HANDLE]
    psapi.GetProcessMemoryInfo.argtypes = [w.HANDLE, ctypes.c_void_p, w.DWORD]

    class Limits(ctypes.Structure):   # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
        _fields_ = [('times', ctypes.c_int64 * 2), ('flags', w.DWORD), ('sets', ctypes.c_size_t * 2), ('active', w.DWORD), ('affinity', ctypes.c_size_t), ('classes', w.DWORD * 2),
                    ('io', ctypes.c_uint64 * 6), ('process', ctypes.c_size_t), ('job', ctypes.c_size_t), ('peak_process', ctypes.c_size_t), ('peak_job', ctypes.c_size_t)]

    class Accounts(ctypes.Structure):   # JOBOBJECT_BASIC_ACCOUNTING_INFORMATION; times in 100 ns
        _fields_ = [('user', ctypes.c_int64), ('kernel', ctypes.c_int64), ('period', ctypes.c_int64 * 2), ('faults', w.DWORD), ('total', w.DWORD), ('active', w.DWORD), ('ended', w.DWORD)]

    class Memory(ctypes.Structure):   # PROCESS_MEMORY_COUNTERS
        _fields_ = [('size', w.DWORD), ('faults', w.DWORD), ('peak_set', ctypes.c_size_t), ('rest', ctypes.c_size_t * 7)]


def sure(done):
    if not done: raise ctypes.WinError(ctypes.get_last_error())


class Engine:
    """One engine at work, in a Job Object that ends it together with this program, as the app would do it."""
    def __init__(self, folder, name, model):
        program, more = ENGINES[name]
        with socket.socket() as s:
            s.bind(('127.0.0.1', 0))
            self.port = s.getsockname()[1]
        self.log = open(folder / 'results' / f'log {re.sub("[^a-z0-9]+", "-", name.lower())}.txt', 'ab')
        self.job = kernel.CreateJobObjectW(None, None)
        sure(self.job)
        limits = Limits(flags=0x2000)   # kill on close
        sure(kernel.SetInformationJobObject(self.job, 9, ctypes.byref(limits), ctypes.sizeof(limits)))
        clock = time.perf_counter()
        self.run = subprocess.Popen([str(folder / program), *more, '-m', str(model), '--port', str(self.port), *OPTIONS], stdin=subprocess.DEVNULL, stdout=self.log, stderr=self.log,
                                    creationflags=subprocess.CREATE_NO_WINDOW, cwd=folder / 'results')
        try:
            sure(kernel.AssignProcessToJobObject(self.job, int(self.run._handle)))
            while not self.ready():
                if self.run.poll() is not None: raise RuntimeError(f'ended by itself with {self.run.returncode}')
                if time.perf_counter() - clock > 120: raise RuntimeError('not ready after 120 s')
                time.sleep(.02)
        except BaseException:
            self.close()
            raise
        self.load = time.perf_counter() - clock

    def ready(self):
        c = http.client.HTTPConnection('127.0.0.1', self.port, timeout=5)
        try:
            c.request('GET', '/health')
            return c.getresponse().status == 200
        except OSError: return False
        finally: c.close()

    def ask(self, prompt, words=WORDS):
        """Opens a streamed answer and gives its pieces as (seconds since the question, data)."""
        body = dict(messages=[dict(role='user', content=prompt)], stream=True, stream_options=dict(include_usage=True), max_tokens=words, ignore_eos=True, temperature=0, seed=1, cache_prompt=False)
        c = http.client.HTTPConnection('127.0.0.1', self.port, timeout=300)
        try:
            clock = time.perf_counter()
            c.request('POST', '/v1/chat/completions', json.dumps(body), {'Content-Type': 'application/json'})
            r = c.getresponse()
            if r.status != 200: raise RuntimeError(f'answer {r.status}: {r.read(300)!r}')
            for line in r:
                if line.startswith(b'data: {'): yield time.perf_counter() - clock, json.loads(line[6:])
        finally: c.close()

    def cpu(self):
        a = Accounts()
        sure(kernel.QueryInformationJobObject(self.job, 1, ctypes.byref(a), ctypes.sizeof(a), None))
        return (a.user + a.kernel) / 1e7, a.active

    def busy(self):
        before = self.cpu()[0]
        time.sleep(1)
        return self.cpu()[0] - before

    def memory(self):
        limits, one = Limits(), Memory(size=ctypes.sizeof(Memory))
        sure(kernel.QueryInformationJobObject(self.job, 9, ctypes.byref(limits), ctypes.sizeof(limits), None))
        sure(psapi.GetProcessMemoryInfo(int(self.run._handle), ctypes.byref(one), ctypes.sizeof(one)))
        return dict(peak_working_set_mb=round(one.peak_set / 2 ** 20), peak_committed_mb=round(limits.peak_job / 2 ** 20))

    def close(self):
        kernel.CloseHandle(self.job)   # ends everything in it
        with contextlib.suppress(PermissionError): self.run.kill()   # for a program that never got into it; refused while one is ending
        self.run.wait(20)
        self.log.close()


def words_of(piece): return ''.join((d := c.get('delta', {})).get('content') or d.get('reasoning_content') or '' for c in piece.get('choices', []))


def answer(engine, prompt):
    times, text, usage = [], '', {}
    for at, piece in engine.ask(prompt):
        usage = piece.get('usage') or usage
        if said := words_of(piece):
            times.append(at)
            text += said
    made = usage.get('completion_tokens')
    return dict(first_token_s=round(times[0], 3), tokens_per_s=round((made - 1) / (times[-1] - times[0]), 1) if made and len(times) > 1 else None,
                question_tokens=usage.get('prompt_tokens'), answer_tokens=made, pieces=len(times), text=text[:160])


def stopped(engine):
    """Whether an answer that nobody listens to any more really ends."""
    pieces = engine.ask(PROMPTS['short'], 3500)
    for _ in range(10): next(pieces)
    working, clock = engine.busy(), time.perf_counter()
    pieces.close()
    while (idle := engine.busy()) > .1 and time.perf_counter() - clock < 15: pass
    return dict(cpu_s_per_s_before=round(working, 2), cpu_s_per_s_after=round(idle, 2), after_s=round(time.perf_counter() - clock, 1), ended=working > .5 and idle <= .1,
                answers_again=answer(engine, PROMPTS['short'])['answer_tokens'] == WORDS)


def killed(folder, name):
    """Kills the program that started the engine, and only that."""
    p = subprocess.Popen([sys.executable, '-I', '-B', __file__, 'hold', str(folder), name], stdout=subprocess.PIPE, text=True)
    line = p.stdout.readline().strip()
    if not line.isdigit(): return dict(error=f'the engine did not start: {line}')
    engine = kernel.OpenProcess(0x100000, False, int(line))   # to wait for it
    sure(engine)
    ran, clock = kernel.WaitForSingleObject(engine, 0) == 0x102, time.perf_counter()
    p.kill()
    gone = kernel.WaitForSingleObject(engine, 10000) == 0
    kernel.CloseHandle(engine)
    return dict(ran_before=ran, gone=gone, after_s=round(time.perf_counter() - clock, 2))


def tried(what, *a):
    """The result, or what went wrong: one engine that fails must not hide what the others do."""
    try: return what(*a)
    except Exception as e: return dict(error=f'{type(e).__name__}: {e}'[:400])


def place(folder, name, model):
    engine = Engine(folder, name, model)
    try: return dict(works=answer(engine, PROMPTS['short'])['answer_tokens'] == WORDS)
    finally: engine.close()


def one_run(folder, name, first):
    engine = Engine(folder, name, folder / 'model.gguf')
    try:
        out = dict(load_s=round(engine.load, 2), answers={k: answer(engine, p) for k, p in PROMPTS.items()}, processes=engine.cpu()[1], **engine.memory())
        if first: out['stop'] = tried(stopped, engine)
        return out
    finally: engine.close()


def measure(folder):
    said = online()
    if said == 'online' or '10013' not in said: sys.exit(f'The network is not blocked, so nothing is started: {said}')
    if ctypes.WinDLL('shell32').IsUserAnAdmin(): sys.exit('This is an administrator, so nothing is started')
    out = dict(date=time.strftime('%Y-%m-%d', time.gmtime()), windows=platform.version(), processor=os.environ.get('PROCESSOR_IDENTIFIER'), threads=os.cpu_count(), python=platform.python_version(),
               network=said, options=OPTIONS, tokens=WORDS, engines={})
    odd, deep = places(folder)
    for name in ENGINES:
        print(name, flush=True)
        runs = [tried(one_run, folder, name, n == 0) for n in range(1 if 'plain' in name else 3)]   # the plain one only has to show that it works
        good = [r for r in runs if 'error' not in r]
        middle = lambda pick: statistics.median(v for r in good if (v := pick(r)) is not None) if good and any(pick(r) is not None for r in good) else None
        out['engines'][name] = dict(
            program=ENGINES[name][0], runs=runs, killed=tried(killed, folder, name), letters=tried(place, folder, name, odd / 'model.gguf'),
            long_path=dict(length=len(str(deep / 'model.gguf')), plain=tried(place, folder, name, deep / 'model.gguf'), with_prefix=tried(place, folder, name, '\\\\?\\' + str(deep / 'model.gguf'))),
            middle=dict(load_s=middle(lambda r: r['load_s']), **{f'{k}: {m}': middle(lambda r: r['answers'][k][m]) for k in PROMPTS for m in ('first_token_s', 'tokens_per_s')}))
        (folder / 'results/results.json').write_text(json.dumps(out, indent=1, ensure_ascii=False), 'utf-8')   # after each one, in case the next takes the time away
        print(json.dumps({k: v for k, v in out['engines'][name].items() if k != 'runs'}, indent=1, ensure_ascii=False), flush=True)
        for r in runs: print(json.dumps(r, ensure_ascii=False), flush=True)


def main(what, folder='', name=''):
    folder = pathlib.Path(folder).resolve()
    if what == 'online': print(online())
    elif what == 'files': files(folder)
    elif what == 'all': measure(folder)
    elif what == 'hold':
        engine = Engine(folder, name, folder / 'model.gguf')
        print(engine.run.pid, flush=True)
        time.sleep(120)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main(*sys.argv[1:])
