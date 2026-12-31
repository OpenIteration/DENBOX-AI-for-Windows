"""The modules that came from the Mac app byte for byte, and what is different of them on Windows. They load each other by their path with runpy, each time as a copy of its own, so the
differences are put in there: every copy gets them, and no line of the modules is changed. What is copied and from where stands in tests/test_turnwin.py.

A name without a folder means this folder here, never the current one, which is the data folder."""
import ctypes, os, pathlib, runpy, subprocess, threading

import places, webfetch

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


OTHER = {'online.py': 'offline.py', 'flight.py': 'flight.py'}   # what the Mac calls online.py says what to tell when there is no internet; ours loads files. Flight mode is one for the whole program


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


def rooms(names):
    """What the newer turnroom.py of the Mac has for messages about a game (gameroom.py): who makes the model, the two requests of the page, and the end. This goes when that file is here."""
    Turns, noted = names['Turns'], names['noted']
    if hasattr(Turns, 'worker'): return {}
    OPS = ('gamemine', 'gamesaid')

    class Room(Turns):
        games = None
        def worker(self, env): return self.model
        def do(self, op, a): return (self.games.do(op, a) if self.games else False) if op in OPS else super().do(op, a)
        def close(self):
            if self.games: self.games.close()
            super().close()

    def note(state, steps):
        game = next((s['game'] for s in steps or [] if s.get('game')), '')
        return [dict(text='In a game: ' + game, names=[])] if game else noted(state, steps)
    return dict(Turns=Room, OPS=names['OPS'] + OPS, noted=note)


JUMP = 'If another window jumps to the front at the very moment of a press, that one press can still land there. Close other programs and switch notifications off first.'


def games(names):
    """The card in the words of Windows, with the one thing that cannot be ruled out here: Windows gives a press to the window that is in front when it arrives, and not to one program as the Mac does.
    And no questions of the system: Windows has none for this."""
    Over = names['Over']

    class Session(names['Session']):
        def card(self, w, make):
            scope, v = super().card(w, make); play = self.G['Play']
            flags = v['flags'] + ([JUMP] if scope else [])
            return scope, dict(v, flags=flags, note=v['note'].replace('Control-Option-Command-Period', 'Ctrl+Alt+F10'), digest=play.mark(dict(scope=scope, rows=v['rows'], flags=flags)))   # the yes is for this line too

        def allowed(self):
            v = self.begin()
            if v.get('refused'): raise Over('blocked', v['why'])
            if not all(v.get(k) for k in (('screen',) if self.wish['kind'] in ('coach', 'watch') else ('screen', 'access', 'listen'))): raise Over('blocked', 'This PC does not let DENBOX AI see a game and press keys in it.')
    return dict(Session=Session, KEYS_SAID=names['KEYS_SAID'].replace('Return', 'Enter').replace('Control', 'Ctrl'))


EXE = next((str(f) for f in [HERE.parent / 'DENBOX AI.exe'] if f.is_file()), '')   # the program that shows pages; '' where only the service is there, as in the tests
CHANGED = {
    'browse.py': browser,
    'weather.py': sky,
    'webpage.py': lambda names: dict(request=lambda url, host, ip: fetched(names, url, host, ip)),
    'research.py': lambda names: dict(get=webfetch.asked(load(HERE / 'webpage.py'))),
    'rest_files.py': lambda names: dict(os=places.Patient()),   # “Undo” takes away what was written a moment ago
    'turnroom.py': rooms,
    'gameroom.py': games,
    'turn.py': lambda names: dict(ROOM=4200),   # characters of one page for the model: the conversation has 4,096 tokens here, half of what it has on the Mac
}


def fetched(names, url, host, ip):
    try: return webfetch.request(url, host, ip)
    except webfetch.Refused as e: raise names['Refused'](str(e)) from None


runpy.run_path = load   # from now on everything in this program loads the modules in this way
