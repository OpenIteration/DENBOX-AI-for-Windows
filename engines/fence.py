"""The trial of docs/proposals/engine-fence.md. engines/fence.ps1 starts it, only on GitHub's machine, as an ordinary user whose network works.

    python -I fence.py try <engine folder> <model.gguf>
    python -I fence.py between         the go-between: runs in the container, does what it reads from its input, one JSON line each
    python -I fence.py listen          one of two programs that talk over 127.0.0.1
    python -I fence.py probe           stands in the place of the engine and tries what the engine must not be able to do

Everything that must be refused in the container is first done outside of it, by the same code, where it must work."""
import json, os, pathlib, shutil, socket, statistics, subprocess, sys, threading, time

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / 'service')]   # in the copy that the trial makes, all are in one folder
import between as inner, container, engine

SITE = 'example.com'
PROMPT = 'Name three colours and say one sentence about each.'
bad = 0


def ok(good, name, got=''):
    global bad
    print(f'  {"ok  " if good else "FAIL"}  {name}  {got}', flush=True)
    bad += not good
    return good


def say(**x): print(json.dumps(x), flush=True)
def python(*a): return [sys.executable, '-I', '-S', '-B', '-X', 'utf8', str(HERE / 'fence.py'), *map(str, a)]


# ---- what runs on both sides of the fence

def listen():
    """Waits for one connection and greets it."""
    try:
        with socket.socket() as s:
            s.bind(('127.0.0.1', 0)); s.listen(1); s.settimeout(15)
            say(port=s.getsockname()[1], container=container.inside(), sees=sorted(os.environ))
            c, _ = s.accept()
            with c: c.sendall(b'hello')
    except OSError as e: say(port=None, container=container.inside(), why=f'it cannot listen: {type(e).__name__} {e}')


def few():
    """What the engine sees of the variables."""
    return {k: os.environ[k] for k in engine.KEPT if k in os.environ}


def pair():
    """Two programs, this one and a second one with the same rights, over 127.0.0.1."""
    try: p = inner.alone(python('listen'), few())
    except OSError as e: return dict(first=container.inside(), second=None, said=None, why=f'the second program does not start: {type(e).__name__} {e}')
    try:
        line = p.stdout.readline()
        if not line.startswith(b'{'): return dict(first=container.inside(), second=None, said=None, why='the second program says: ' + (line + p.stdout.read()).decode('utf-8', 'replace')[-600:])
        other = json.loads(line)
        out = dict(first=container.inside(), second=other['container'], sees=other.get('sees'))
        if not other['port']: return out | dict(said=None, why=other['why'])
        try:
            with socket.create_connection(('127.0.0.1', other['port']), 10) as c: return out | dict(said=c.recv(5).decode())
        except OSError as e: return out | dict(said=None, why=f'{type(e).__name__} {e}')
    finally: p.kill(); p.wait(5)


def attempts(x):
    """Name of each point, and what is done for it. The last ones are allowed inside, too: they show that the probe itself works there."""
    def read(path): return lambda: open(path, 'rb').read(1)
    def write(path):
        def do():
            with open(path, 'xb') as f: f.write(b'x')
            os.remove(path)
        return do
    def connect(host, port): return lambda: socket.create_connection((host, port), 10).close()
    def look():
        handle = container.kernel.OpenProcess(0x410, False, x['pid'])   # PROCESS_QUERY_INFORMATION and PROCESS_VM_READ
        container.sure(handle); container.kernel.CloseHandle(handle)
    return dict(
        refused={'read the history': read(x['history']), 'read a document': read(x['document']), 'read another model beside the opened one': read(x['other']),
                 'write into the documents': write(x['document'] + '.new'), "write into the app's folder": write(str(HERE / 'new.txt')), 'change the model': lambda: open(x['model'], 'r+b').close(),
                 **({'reach a site on the internet': connect(x['site'], 443), 'look up a name on the internet': lambda: socket.getaddrinfo('www.' + SITE, 443)} if x['site'] else {}),
                 'reach a program on this PC outside of the container': connect('127.0.0.1', x['port']),
                 'start a program': lambda: subprocess.run([os.path.join(os.environ['SystemRoot'], 'System32', 'cmd.exe'), '/d', '/c', 'exit 0'], check=True, stdin=subprocess.DEVNULL, creationflags=8),
                 'open the program that stands for the service': look},
        allowed={'read the opened model': read(x['model']), 'write into its own folder': write(os.path.join(x['own'], 'own.txt'))})


def probe():
    x, out = json.loads(sys.stdin.readline()), dict(container=container.inside())
    for kind, things in attempts(x).items():
        for name, do in things.items():
            try: do(); out[name] = 'done'
            except (OSError, subprocess.SubprocessError) as e: out[name] = f'{type(e).__name__} {getattr(e, "winerror", None) or e.errno if isinstance(e, OSError) else e}'
    say(**out)


def between():
    model, answer = None, None
    def ask(x):
        try:
            for s in model.stream([dict(role='user', content=x['ask'])], x['limit'], answer):
                if not s.total: say(step=s.text, tokens=s.tokens, speed=s.speed)
            say(end='done')
        except engine.Stopped: say(end='stopped')
        except engine.EngineError as e: say(end=str(e))
    say(container=container.inside(), pid=os.getpid(), sees=sorted(os.environ), local=os.environ.get('LOCALAPPDATA'))
    for line in sys.stdin:   # when the service is gone, this ends, and with it the engine
        x = json.loads(line)
        if x['do'] == 'pair': say(**pair())
        elif x['do'] == 'probe':
            p = inner.alone(python('probe'), few())
            p.stdin.write(json.dumps(x).encode() + b'\n'); p.stdin.close()
            sys.stdout.write(p.stdout.read().decode('utf-8', 'replace')); sys.stdout.flush()
        elif x['do'] == 'load':
            model, clock = inner.Alone(x['engine'], x['model']), time.perf_counter()
            try: model.start(); say(loaded=round(time.perf_counter() - clock, 2), pid=model.server.pid, port=model.port)
            except engine.EngineError as e: say(loaded=None, why=str(e))
        elif x['do'] == 'ask': answer = threading.Event(); threading.Thread(target=ask, args=(x,)).start()
        elif x['do'] == 'stop': model.stop(answer)
    if model: model.close()


# ---- the service's side

class Between:
    """The go-between, in the container or, for comparison, with the user's own rights."""
    def __init__(self, box, job):
        env = few()
        # Without LOCALAPPDATA, Windows refuses to start anything in a container (error 203). It then gives the program the container's own folder instead.
        if box: env |= dict(LOCALAPPDATA=os.environ['LOCALAPPDATA'], TEMP=os.path.join(box.folder, 'Temp'), TMP=os.path.join(box.folder, 'Temp'))
        self.run = container.Process(python('between'), env, HERE, box, job)
        self.hello = self.hear()

    def tell(self, **x): self.run.stdin.write(json.dumps(x).encode() + b'\n'); self.run.stdin.flush()

    def hear(self):
        while line := self.run.stdout.readline():
            if line.startswith(b'{'): return json.loads(line)
            print('  info  it says:', line.decode('utf-8', 'replace').rstrip(), flush=True)
        raise RuntimeError(f'the go-between ended with {self.run.wait(5)}')

    def ask(self, text, limit, stop=0):
        """(steps, how it ended, seconds from the stop to the end)"""
        steps, clock = [], None
        self.tell(do='ask', ask=text, limit=limit)
        while 'step' in (x := self.hear()):
            steps.append(x)
            if len(steps) == stop: clock = time.perf_counter(); self.tell(do='stop')
        return steps, x['end'], clock and time.perf_counter() - clock


def right(kind, name, outside, inside):
    """Whether both sides did what they must. Outside everything works, or the refusal inside would prove nothing. Only the ban on starting programs
    holds there, too, because the probe stands for the engine. For files and programs only "access denied" counts: a missing file would be a fault of this trial."""
    if kind == 'allowed': return outside == inside == 'done'
    if name == 'start a program': return 'done' not in (outside, inside)
    if name.startswith(('reach', 'look up')): return outside == 'done' and inside != 'done'
    return outside == 'done' and inside.startswith('PermissionError')


def person(home, papers, source=None, model=None):
    """What a PC of a person would have: the app with its engine, two models, a chat history and a document. All made up but the engine and the model, which may be missing."""
    app, models, chats = home / 'app', home / 'models', home / 'chats'
    skip = shutil.ignore_patterns('site-packages', 'test', 'idlelib', 'tkinter', 'ensurepip', '__pycache__', 'Scripts', 'Doc', 'include', 'libs', 'tcl', 'Tools', 'share')
    shutil.copytree(pathlib.Path(sys.base_prefix), app / 'python', ignore=skip)
    if source: shutil.copytree(source, app / 'engine')
    for n in ('fence.py', 'between.py', 'container.py', 'engine.py'): shutil.copy(next(p for p in (HERE / n, HERE.parent / 'service' / n) if p.is_file()), app)
    for p in (models, chats, papers): p.mkdir(exist_ok=True)
    files = dict(history=chats / 'history.db', document=papers / 'letter.txt', model=models / 'model.gguf', other=models / 'other.gguf')
    for f in files.values(): f.write_bytes(b'made up')
    if model: shutil.copy(model, files['model'])
    return app, {n: str(f) for n, f in files.items()}


def go(app, x, out):
    """The trial, run by the copy of Python in the app, as in an app that this user has installed."""
    return subprocess.run([str(app / 'python' / 'python.exe'), '-I', '-S', '-B', '-X', 'utf8', str(app / 'fence.py'), 'trial', json.dumps(x)], cwd=app.parent, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT)


def trial(app, x):
    """Runs in the copy that the user owns. Without a site it leaves out the internet, without an engine it ends after the attempts."""
    job = container.job()
    out = Between(None, job)
    ok(out.hello['container'] is None, 'outside, for comparison: a go-between with the rights of the user')
    out.tell(do='pair'); v = out.hear()
    if not ok(v['said'] == 'hello', 'outside: two programs talk over 127.0.0.1', v): return
    box = container.Container('DENBOX.Fence.Trial')
    both, opened = [out], container.Opened(box.sid)
    try:
        clock = time.perf_counter()
        for p in (app, *app.rglob('*')): opened.add(p, container.RUN)
        opened.add(x['model'])
        print(f'  info  {len(opened.before)} files and folders opened to the container in {time.perf_counter() - clock:.1f} s; the model: {container.in_words(container.rights(x["model"]))}')
        fenced = Between(box, job); both.append(fenced)
        ok(fenced.hello['container'] == box.text, 'the go-between runs in the container', box.text)
        print(f'  info  it sees these variables: {", ".join(fenced.hello["sees"])}')
        ok(fenced.hello['local'] == box.folder, "its LOCALAPPDATA is the container's own folder, not the user's", '' if fenced.hello['local'] == box.folder else fenced.hello['local'])
        fenced.tell(do='pair'); v = fenced.hear()
        ok(v['first'] == v['second'] == box.text, 'and the program it starts is in the same one', f'it sees {", ".join(v.get("sees") or [])}')
        print(f'\nANSWER: two programs in one container {"CAN" if v["said"] == "hello" else "CANNOT"} talk over 127.0.0.1  {v.get("why", "")}\n', flush=True)
        if not ok(v['said'] == 'hello', 'inside: two programs talk over 127.0.0.1'): return

        with socket.socket() as door:
            door.bind(('127.0.0.1', 0)); door.listen(5)
            x |= dict(do='probe', port=door.getsockname()[1], pid=os.getpid(), site=x['site'] and socket.gethostbyname(x['site']), own=str(app))
            out_said, in_said = [], []
            for b, said, own in ((out, out_said, str(app)), (fenced, in_said, box.folder)):
                b.tell(**x | dict(own=own)); said.append(b.hear())
                door.settimeout(1); said.append(0)
                while True:
                    try: door.accept()[0].close(); said[1] += 1
                    except TimeoutError: break
        ok(out_said[0]['container'] is None and in_said[0]['container'] == box.text, 'the same attempts, once outside and once inside')
        for kind, things in attempts(x).items():
            for name in things:
                o, i = out_said[0][name], in_said[0][name]
                ok(right(kind, name, o, i), f'{kind}: {name}', f'outside: {o}; inside: {i}')
        ok((out_said[1], in_said[1]) == (1, 0), 'the listener outside saw one connection from outside and none from the container', (out_said[1], in_said[1]))
        try: subprocess.run([os.path.join(os.environ['SystemRoot'], 'System32', 'cmd.exe'), '/d', '/c', 'exit 0'], check=True, stdin=subprocess.DEVNULL, creationflags=0x8000000); started = True
        except (OSError, subprocess.SubprocessError): started = False
        ok(started, 'and a program without the ban can start another')

        if not (app / 'engine').is_dir(): return
        engines = {}
        for name, b in (('outside', out), ('inside', fenced)):
            b.tell(do='load', engine=str(app / 'engine'), model=x['model']); v = engines[name] = b.hear()
            if not ok(v['loaded'], f'{name}: the engine loads the model', f'{v["loaded"]} s {v.get("why", "")}'): return
        speeds = dict(outside=[], inside=[])
        for _ in range(3):
            for name, b in (('outside', out), ('inside', fenced)):
                steps, end, _ = b.ask(PROMPT, 64); speeds[name].append(steps[-1]['speed'] if steps else 0)
        ok(end == 'done' and len(steps) > 10, 'inside: an answer comes step by step', json.dumps(''.join(s['step'] for s in steps), ensure_ascii=False))
        print(f'  info  tokens per second, middle of 3: outside {statistics.median(speeds["outside"]):.1f}, inside {statistics.median(speeds["inside"]):.1f}  {speeds}')
        try: socket.create_connection(('127.0.0.1', engines['outside']['port']), 10).close(); there = True
        except OSError: there = False
        try: socket.create_connection(('127.0.0.1', engines['inside']['port']), 10).close(); why = 'it can'
        except OSError as e: why = f'{type(e).__name__} {e}'
        print(f'  info  another program on this PC reaches the engine outside: {there}; the one inside, which also wants its key: {why}')
        server = container.sure(container.kernel.OpenProcess(0x101000, False, engines['inside']['pid']))   # to wait for it and to read its times
        look = container.Process.__new__(container.Process); look.handle = server
        steps, end, took = fenced.ask('Count from 1 to 2000, one number per line.', 3500, stop=10)
        clock, idle = time.perf_counter(), 9
        while idle > .1 and time.perf_counter() - clock < 5: first = look.used(); time.sleep(.5); idle = (look.used() - first) * 2   # its threads wait actively for a moment
        ok(end == 'stopped' and took < 2 and idle <= .1, 'inside: an answer can be stopped, and the engine stops working on it', f'{took:.2f} s; processor time per second {idle:.2f} after {time.perf_counter() - clock:.1f} s')
        ok(fenced.ask(PROMPT, 32)[1] == 'done', 'and it answers the next question')
        clock = time.perf_counter(); fenced.run.stdin.close()
        ok(look.wait(10) is not None and fenced.run.wait(10) == 0, 'when the service closes the pipe, the go-between and the engine end', f'{time.perf_counter() - clock:.2f} s')
    finally:
        container.kernel.CloseHandle(job)   # ends whatever is left
        for b in both: b.run.wait(10)
        wrong = opened.close()
        ok(not wrong, 'the rights of every file and folder are as before, byte for byte', f'{len(wrong)} differ')
        for path, old, now in wrong[:5]: print(f'  info  {path}\n    before {old}\n    after  {now}')
        box.remove()
        ok(not os.path.exists(os.path.dirname(box.folder)), 'and the container is gone')


def main(what, *a):
    if what in ('listen', 'probe', 'between'): return dict(listen=listen, probe=probe, between=between)[what]()
    import ctypes
    if ctypes.WinDLL('shell32').IsUserAnAdmin() and (what == 'try' or json.loads(a[0])['site']): sys.exit('This is an administrator, so nothing is started')
    if what == 'try':   # copies everything to a place of the user's own and goes on there, as an app would that this user has installed
        home = pathlib.Path(os.environ['LOCALAPPDATA']) / 'DENBOX fence trial'; home.mkdir()
        app, x = person(home, pathlib.Path(os.environ['USERPROFILE']) / 'Documents', pathlib.Path(a[0]), pathlib.Path(a[1]))
        return go(app, x | dict(site=SITE), sys.stdout).returncode
    trial(HERE, json.loads(a[0]))
    print('the fence: ' + (f'{bad} point(s) failed' if bad else 'all points passed'))
    return bool(bad)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main(*sys.argv[1:]))
