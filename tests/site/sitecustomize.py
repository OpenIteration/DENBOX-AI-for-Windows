"""Python loads this by itself in the tests of the Mac app that tests/test_mac.py runs, and in the programs that they start. The modules come from service/ with what macparts.py changes in them,
as in the app. The browser is the one of this system. On Windows the sockets of those tests are named pipes, so what they say about the shared tab is said about service/tabwin.py."""
import json, os, pathlib, runpy, subprocess, sys, time

ROOT, HOME = pathlib.Path(__file__).resolve().parents[2], pathlib.Path(os.environ['DENBOX_MAC_TESTS'])
sys.path.insert(0, str(ROOT / 'service'))
import macparts

real = runpy.run_path


def load(path, *a, **k):
    path = pathlib.Path(path)
    return real(macparts.HERE / path.name if path.resolve().parent == HOME.resolve() and (macparts.HERE / macparts.OTHER.get(path.name, path.name)).is_file() else path, *a, **k)


def browser(names, was=macparts.CHANGED['browse.py']):
    """The window for pages as the tests start it: with a folder of its own, in which pages of this PC may be opened."""
    import threading
    new = was(names)

    class Window(new['Window']):
        def open(self):
            if self.alive(): return
            go = names['FLIGHT'].out('D8')
            env = {k: v for k, v in os.environ.items() if not k.upper().startswith(('HARBOR_', 'DENBOX_', 'PYTHON'))} | dict(DENBOX_BROWSER_TEST=str(self.test), DENBOX_BROWSER_QUIET='1')
            self.p = subprocess.Popen(json.loads(os.environ['DENBOX_TEST_BROWSER']), stdin=-1, stdout=-1, stderr=subprocess.DEVNULL, env=env, cwd=str(ROOT), creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            self.life += 1; self.pass_ = go
            threading.Thread(target=self.read, args=(self.p, go), daemon=True).start()
    return new | dict(Window=Window)


def doors():
    """For test_tabshare.py: the door is the pipe of tabwin.py, and a socket is a program at its other end."""
    import _winapi, socket, tabwin
    plain = socket.socket

    class Peer(tabwin.Line):
        def __init__(self): super().__init__(None)
        def connect(self, at):
            name = tabwin.door((pathlib.Path(at).parent / 'word').read_bytes()); _winapi.WaitNamedPipe(name, 5000)
            self.pipe = _winapi.CreateFile(name, _winapi.GENERIC_READ | _winapi.GENERIC_WRITE, 0, 0, _winapi.OPEN_EXISTING, _winapi.FILE_FLAG_OVERLAPPED, 0)

    class Socket(plain):
        def __new__(cls, family=-1, *a, **k): return Peer() if family == 'pipe' else plain.__new__(cls, family, *a, **k)
    socket.AF_UNIX, socket.socket = 'pipe', Socket
    macparts.CHANGED['tabshare.py'] = lambda names, was=macparts.CHANGED['tabshare.py']: was(names) | dict(Unix=tabwin.Pipe)


class Popen(subprocess.Popen):
    """Some tests start Python with -I, which does not hear PYTHONDONTWRITEBYTECODE. They must not write into the runtime of the app."""
    def __init__(self, args, *a, **k): super().__init__([args[0], '-B', *args[1:]] if not isinstance(args, str) and args[0] == sys.executable else args, *a, **k)


subprocess.Popen = Popen
if sys.platform == 'win32': time.sleep = lambda s, was=time.sleep: was(max(s, .02) if s > .005 else s)   # the clock of Windows moves every 0.016 seconds, so after a shorter sleep a test can still read the old time
macparts.CHANGED['browse.py'] = browser
runpy.run_path = load
if sys.platform == 'win32':
    import signal
    signal.SIGKILL = signal.SIGTERM   # Windows has one way to end a program
    # The record of what was done (ledger.py) holds a small empty file for as long as its program runs. The tests of the Mac app never close it, and Windows deletes no open file and reads no locked one.
    # That the app lets go of it is in test_ledgerwin.py; what stays here goes with the folder of the whole run.
    import tempfile
    tempfile.TemporaryDirectory.__init__.__defaults__ = (None, None, None, True)   # ignore_cleanup_errors
    pathlib.Path.read_text = lambda self, *a, was=pathlib.Path.read_text, **k: '' if self.suffix == '.on' and not self.stat().st_size else was(self, *a, **k)
    if os.environ.get('DENBOX_TEST_PIPES'): doors()

# What a lookup says goes out through answers.py (macparts.py), which the app has loaded before anything else. So it is here too, and a test of the Mac app still finds no other module loaded before its own.
there = {*sys.modules}
import answers
for name in {*sys.modules} - there - {'answers'}:
    if str(getattr(sys.modules[name], '__file__', None) or '').startswith(str(ROOT / 'service')): del sys.modules[name]
