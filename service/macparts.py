"""The modules that came from the Mac app byte for byte, and what is different of them on Windows. They load each other by their path with runpy, each time as a copy of its own, so the
differences are put in there: every copy gets them, and no line of the modules is changed. What is copied and from where stands in tests/test_turnwin.py.

A name without a folder means this folder here, never the current one, which is the data folder."""
import contextlib, ctypes, datetime, os, pathlib, runpy, shutil, subprocess, tempfile, threading, types, uuid, zoneinfo

import webfetch

HERE = pathlib.Path(__file__).resolve().parent
_run = runpy.run_path


def its(names, file):
    """The names that the functions of a module really use. run_path gives back a copy of them."""
    for v in names.values():
        code = getattr(v, '__code__', None)
        if code and pathlib.Path(code.co_filename).name == file: return v.__globals__
    return names


def load(path, *a, **k):
    path = pathlib.Path(path)
    if not path.is_absolute(): path = HERE / path
    if path.name in OTHER: path = HERE / OTHER[path.name]
    if not path.exists(): path = next((p for p in (HERE / path.name, HERE.parent / 'upstream' / path.name) if p.is_file()), path)   # each file is in one of the two folders
    names = _run(str(path), *a, **k)
    if path.parent == HERE and (change := CHANGED.get(path.name)):
        real = its(names, path.name); new = change(real); real.update(new); names.update(new)
    return names


OTHER = {'online.py': 'offline.py', 'orders.py': 'ownorders.py', 'flight.py': 'flight.py', 'macpace.py': 'winpace.py'}   # what the Mac calls online.py says what to tell when there is no internet, and its orders.py answers from the record of orders; ours are others. Flight mode is one for the whole program. What a computer says about itself, each system says in its own way


# ---- what is different

def region():
    """The region that is set in Windows, as two letters. Its time zone has another kind of name here, so it is left out."""
    try:
        name = ctypes.create_unicode_buffer(16)
        if ctypes.windll.kernel32.GetUserDefaultGeoName(name, 16) and len(name.value) == 2: return name.value.upper(), ''
    except AttributeError: pass   # an older Windows, or none
    return '', ''


def browser(names):
    """The window for pages is this program's own exe, started in another way (host/PagesWindow.cs)."""
    Trouble, FLIGHT = names['Trouble'], names['FLIGHT']

    class Window(names['Window']):
        def open(self):
            if self.alive(): return
            if self.test or not EXE: raise Trouble('The browser window could not be started.')
            env = {k: v for k, v in os.environ.items() if not k.upper().startswith(('HARBOR_', 'DENBOX_', 'PYTHON'))}
            try: go = FLIGHT.out('D8')
            except FLIGHT.Grounded as e: raise Trouble(str(e))
            try: self.p = subprocess.Popen([EXE, '--pages'], stdin=-1, stdout=-1, stderr=subprocess.DEVNULL, env=env, cwd=os.path.dirname(EXE), creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            except OSError:
                go.close()
                raise Trouble('The browser window could not be started.')
            self.life += 1; self.pass_ = go
            threading.Thread(target=self.read, args=(self.p, go), daemon=True).start()
            go.ends(self.close)

    class Person(names['Person']):
        """Windows, too, tells only how long ago the last press or key was, and whose window is in front."""
        def _ago(self): return quiet()
        def _front(self): return front()
    names['Browse'].person = Person()
    return dict(Window=Window, Person=Person)


class LastInput(ctypes.Structure): _fields_ = [('size', ctypes.c_uint), ('time', ctypes.c_uint)]


def quiet():
    """Seconds since somebody used the mouse or the keyboard of this PC."""
    if not hasattr(ctypes, 'windll'): return 1e9
    last = LastInput(ctypes.sizeof(LastInput))
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(last)): return 1e9
    return ((ctypes.windll.kernel32.GetTickCount() - last.time) & 0xffffffff) / 1000   # both begin again at 0 after 49 days


def front():
    """The number of the program whose window is in front, or 0."""
    if not hasattr(ctypes, 'windll'): return 0
    user, pid = ctypes.windll.user32, ctypes.c_ulong()
    user.GetForegroundWindow.restype = ctypes.c_void_p
    user.GetWindowThreadProcessId(ctypes.c_void_p(user.GetForegroundWindow()), ctypes.byref(pid))
    return pid.value


def sky(names):
    """The place of this PC is asked for as a default value, which was fixed when the module was read."""
    names['Sky'].__init__.__defaults__ = tuple(region if getattr(d, '__name__', '') == 'region' else d for d in names['Sky'].__init__.__defaults__)
    return dict(region=region)


def inner(name): return next((p for p in (HERE.parent / 'builtin' / name, HERE.parent / 'engine' / name) if p.is_file()), HERE / 'engine' / name)   # a small file of the built-in engine. `engine` is llama.cpp in the Windows app; in the source it is as on the Mac


class Zone(datetime.tzinfo):
    """A time zone by its rule: Windows has no list of the kind that Python reads. (hours from UTC in winter, whether summer time is that of Europe)."""
    ALL = {'America/New_York': (-5, False), 'America/Chicago': (-6, False), 'America/Denver': (-7, False), 'America/Los_Angeles': (-8, False), 'Europe/Berlin': (1, True)}

    def __init__(self, key): self.key = key; hours, self.europe = self.ALL[key]; self.winter = datetime.timedelta(hours=hours)   # KeyError: any other one is not known

    def summer(self, year):
        """When summer time begins and ends, in UTC. Europe: the last Sundays of March and October, 1:00 UTC. USA since 2007: the second one of March and the first one of November, 2:00 by the clock there."""
        def sunday(month, day): d = datetime.datetime(year, month, day); return d + datetime.timedelta(6 - d.weekday())   # the first one on or after that day
        if self.europe: return tuple(sunday(m, 25) + HOUR for m in (3, 10))
        return sunday(3, 8) + 2 * HOUR - self.winter, sunday(11, 1) + HOUR - self.winter

    def utcoffset(self, dt):
        if dt is None: return None
        t = dt.replace(tzinfo=None, fold=0) - self.winter; a, b = self.summer(dt.year)
        return self.winter + HOUR * (a + HOUR * (not dt.fold) <= t < b + HOUR * (not dt.fold))   # the hour that is skipped and the one that comes twice: as zoneinfo does it

    def dst(self, dt): return dt and self.utcoffset(dt) - self.winter
    def tzname(self, dt): return self.key

    def fromutc(self, dt):
        u = dt.replace(tzinfo=None); a, b = self.summer(u.year)
        return (dt + self.winter + HOUR * (a <= u < b)).replace(fold=b <= u < b + HOUR)


HOUR = datetime.timedelta(hours=1)
try: zoneinfo.ZoneInfo('America/New_York')
except zoneinfo.ZoneInfoNotFoundError: zoneinfo.ZoneInfo = Zone   # live.py asks for the start of a game on the clock of this PC


@contextlib.contextmanager
def room(dir, prefix):
    """A folder for new parts, with the rights of the one it is in. The program that was replaced may still run in there: then it stays until the next start (tabwin.py) and is no failure."""
    at = pathlib.Path(dir) / (prefix + uuid.uuid4().hex[:8]); at.mkdir()
    try: yield str(at)
    finally: shutil.rmtree(at, ignore_errors=True)


EXE = next((str(f) for f in [HERE.parent / 'DENBOX AI.exe'] if f.is_file()), '')   # the program that shows pages; '' where only the service is there, as in the tests
def asked_first(names):
    """turn.py: a page whose address stands in the message is opened before anything is searched for. A model on a processor alone takes a minute or more for each page, and results of a search would be read before the page that was named."""
    class Turn(names['Turn']):
        opened = False

        def next(self):
            if self.opened or not self.given or self.needs not in ('web', 'further') or not self.pages or self.local: return super().next()
            self.opened, was = True, self.leave.covered
            self.show('observing', 'Opening ' + ', '.join(dict.fromkeys(map(self.pages.host, self.given)))); self.open([self.ref('R', a, 'the address in the message', '') for a in self.given[:3]])
            if 'search' not in was: self.leave.covered -= {'search'}   # the yes was for this page. The words of a search are shown before they go out
            return True
    def release(*a):
        import answers   # not before: it loads this module
        return answers.out(*a)
    return dict(ROOM=4200, Turn=Turn, TRUTH=dict(names['TRUTH'], release=release))   # ROOM: characters of one page for the model: the conversation has 4,096 tokens here, half of what it has on the Mac. TRUTH: what a lookup says goes out on the one way of all answers


CHANGED = {
    'browse.py': browser,
    'weather.py': sky,
    'webpage.py': lambda names: dict(request=lambda url, host, ip: fetched(names, url, host, ip)),
    'research.py': lambda names: dict(get=webfetch.asked(load(HERE / 'webpage.py'))),
    'brain.py': lambda names: dict(TEXT=inner('instructions.txt')),
    'enginectx.py': lambda names: dict(TEXT=inner('instructions.txt'), BOOK=inner('abilities.json')),
    'tabshare.py': lambda names: dict(tempfile=types.SimpleNamespace(mkstemp=tempfile.mkstemp, TemporaryDirectory=room)),
    'turn.py': asked_first,
}


def fetched(names, url, host, ip):
    try: return webfetch.request(url, host, ip)
    except webfetch.Refused as e: raise names['Refused'](str(e)) from None


runpy.run_path = load   # from now on everything in this program loads the modules in this way
