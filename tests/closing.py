"""Closes the real service again and again and says how it ended.   python tests/closing.py 500

Something of the service may still be writing a line for the log when it ends, on a thread of its own: a model that was stopped, a game whose link is gone. Each close is tried under two
conditions: `game` has one game link that says at the end that it is gone, as it did when this was first seen; `busy` has a thread that never stops writing. And each with the two ways to end:
`now`, as the service does it, and `before`, as Python ends a program by itself. Only `now` has to be without a fault. Of each fault the lines of Python about it are kept."""
import collections, json, os, pathlib, subprocess, sys, tempfile, threading, time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'service'))
import contract

LAST = "if __name__ == '__main__': over(main(sys.argv[1]))"
RUN = """import pathlib, runpy, sys
sys.path.insert(0, sys.argv[1]); there = pathlib.Path(sys.argv[1]) / 'denbox_service.py'; text = there.read_text('utf-8'); how = sys.argv.pop(2); sys.argv = sys.argv[1:]
if how == 'before':
    assert text.count(%r) == 1; text = text.replace(%r, "if __name__ == '__main__': sys.exit(main(sys.argv[1]))")
exec(compile(text, str(there), 'exec'), dict(__name__='__main__', __file__=str(there)))
""" % (LAST, LAST)
STORE = """import runpy, sys, threading, time
def busy():
    while True: print('event lost', file=sys.stderr, flush=True)
def game():
    import gc, gamewin, gamewire
    door, = [o for o in gc.get_objects() if type(o) is gamewin.Door]
    w = gamewin.wire(door, lambda e: print('event', e['event'], file=sys.stderr, flush=True))
    w.bind(window=66, pid=4242, started=5); w.lease('a', 't', 1, ['w'], until_ns=w.now() + 10 ** 10); print('leased', file=sys.stderr, flush=True)
    try:
        while True: time.sleep(.01); w.neutral()
    except gamewire.Lost: print('lost', file=sys.stderr, flush=True)
def opened():
    store, name = runpy.run_path(%r)['opened'](); real = store.manage
    def manage(x):   # with the first request, when the service listens
        if x['action'] == 'find': threading.Thread(target=%s, daemon=%s).start(); x = dict(x, action='load')
        return real(x)
    store.manage = manage
    return store, name
"""
NOTHING = dict(ok=True, released=[], held=[], uncertain=[], within_ms=1)


def close(what, how, folder):
    """(exit code, seconds from the end of the input to the end of the program, the last lines of its log)"""
    store = pathlib.Path(folder) / 'store.py'; store.write_text(STORE % (str(ROOT / 'upstream/store.py'), what, what == 'busy'), encoding='utf-8')
    with subprocess.Popen([sys.executable, '-I', '-B', '-X', 'utf8', '-c', RUN, str(ROOT / 'service'), how, str(store)], cwd=folder, env=dict(os.environ, DENBOX_NO_NET='1'),
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as p:
        guard = threading.Timer(120, p.kill); guard.start(); heard, leased = collections.deque(maxlen=40), threading.Event()
        def listen():
            for line in p.stderr: heard.append(line.decode('utf-8', 'replace').rstrip()); leased.set() if heard[-1] == 'leased' else None
        ear = threading.Thread(target=listen); ear.start(); n = 1
        try:
            p.stdin.write(contract.line(type='request', id=1, body=dict(action='find', term='x')) + b'\n'); p.stdin.flush()
            for raw in p.stdout:
                x = contract.answer(raw)
                if x['type'] == 'reply' and what == 'busy': break
                if x['type'] == 'step' and 'gameStep' in x['pages'][0]:
                    step = x['pages'][0]['gameStep']; q = contract.game_ask(step['line'].encode()); n += 1
                    v = dict(bind=dict(ok=True, bounds=[0, 0, 9, 9], front=True), lease=dict(ok=True, since_ns=1, held=[]), beat=dict(now_ns=1), neutral=NOTHING).get(q['op'])
                    p.stdin.write(contract.line(type='request', id=n, body=dict(action='gameSaid', link=step['link'], line=json.dumps(dict(v, id=q['id'])))) + b'\n'); p.stdin.flush()
                    if leased.is_set() and n > 8: break
            since = time.monotonic(); p.stdin.close(); p.stdout.read(); p.wait(); took = time.monotonic() - since
        finally: guard.cancel()
        ear.join()
    return p.returncode, took, [l for l in heard if l != 'event lost'] if what == 'busy' else list(heard)


def many(times, what, how, lanes=4):
    """Side by side, as in the ordinary check. (how often each exit code came, the times, the lines of the faults)"""
    codes, took, lines, lock, left = collections.Counter(), [], [], threading.Lock(), list(range(times))
    def lane():
        while True:
            with lock:
                if not left: return
                left.pop()
            with tempfile.TemporaryDirectory(prefix='denbox tést ', ignore_cleanup_errors=True) as folder: code, seconds, said = close(what, how, folder)
            with lock:
                codes[code] += 1; took.append(seconds)
                if code: lines.append(said)
    threads = [threading.Thread(target=lane) for _ in range(lanes)]; [t.start() for t in threads]; [t.join() for t in threads]
    return codes, sorted(took), lines


if __name__ == '__main__':
    times, wrong = int(sys.argv[1]), 0
    for what in ('game', 'busy'):
        for how in ('before', 'now'):
            codes, took, lines = many(times, what, how); wrong += times - codes[0] if how == 'now' else 0
            print(f'{what}, {how}: {times - codes[0]} of {times} closes ended with a fault; exit codes {({hex(c & 0xffffffff): n for c, n in codes.items()})}; median {took[len(took) // 2]:.2f} s, longest {took[-1]:.2f} s', flush=True)
            for said in lines[:2]: print('\n'.join('        ' + l for l in said[-14:]), flush=True)
    sys.exit(bool(wrong))
