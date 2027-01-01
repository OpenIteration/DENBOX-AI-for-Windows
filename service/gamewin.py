"""How the service talks with the part of this PC that watches a game and presses its keys. On the Mac that is a small program of its own; here it is a part of the host
(host/Game*.cs), and the lines go through the pipe that is there anyway: gameStep to the host, gameSaid back (contracts/bridge.json). gamewire.py is the same file as on the Mac.

- A line for the host is written at once by whoever asks, and a line from it is handed over by the thread that reads. Neither waits behind an answer in a chat.
- The pictures come through memory without a name and without a file. The host puts a handle into this process that can only read, and nobody else gets one.
- When the service ends, the host lets go of every key; when the host ends, its second process does."""
import contextlib, ctypes, json, os, pathlib, queue, re, threading, time

import contract, gamewire

READ, HANDLE = 4, re.compile(r'handle:([1-9]\d{0,18})\Z')   # FILE_MAP_READ, and how the answer to `watch` names the memory


class Door:
    """All links to the host, one at a time. `say` writes a step for the host; serve() in denbox_service.py sets it."""
    def __init__(self):
        self.say, self.number, self.link, self.lock = None, 0, None, threading.Lock()

    def launch(self):
        """For Wire(launch=...): begins a link. The one before it ends."""
        with self.lock:
            if not self.say: raise gamewire.Lost('The window of DENBOX is not there.')
            old, self.number = self.link, self.number + 1
            link = self.link = Link(self, self.number)
            if old: old.end()
            self.tell(dict(gameOpen=dict(link=link.number)))
        return link

    def tell(self, page):
        if not self.say: raise OSError('the host is gone')
        self.say(contract.step(page))

    def heard(self, x):
        """A line of the host, on the thread that reads. It only goes into the link's box. A line for a link that has ended is dropped."""
        link = self.link
        if link and link.number == x['link']: link.box.put(x['line'].encode('utf-8') + b'\n')

    def over(self):
        """The host is gone, or the service ends."""
        with self.lock:
            self.say, link, self.link = None, self.link, None
            if link: link.end()


class Link:
    """What gamewire.Wire needs of a connection."""
    def __init__(self, door, number):
        self.door, self.number, self.box, self.open = door, number, queue.SimpleQueue(), True

    def send(self, data):
        if not self.open: raise OSError('closed')
        try:
            for line in data.splitlines(): self.door.tell(dict(gameStep=dict(link=self.number, line=line.decode('utf-8'))))
        except contract.Fault: raise OSError('a line that the host would not take') from None

    def recv(self): return self.box.get()

    def ring(self, answer):
        m = HANDLE.match(answer['ring'])
        if not m: raise ValueError('no handle')
        return look_into(int(m[1]), answer['slots'] * answer['slot'])

    def end(self):
        self.open = False
        self.box.put(b'')

    def close(self):
        was, self.open = self.open, False
        if was:
            with contextlib.suppress(OSError): self.door.tell(dict(gameClose=dict(link=self.number)))
        self.box.put(b'')


def look_into(handle, size, kernel=None):
    """The pictures of the host as memory that can only be read. It stays mapped as long as anything still looks into it, so a reader on another thread never reads what is gone."""
    k = kernel or ctypes.WinDLL('kernel32', use_last_error=True)
    k.MapViewOfFile.restype, k.MapViewOfFile.argtypes = ctypes.c_void_p, [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_size_t]
    k.UnmapViewOfFile.restype, k.UnmapViewOfFile.argtypes = ctypes.c_int, [ctypes.c_void_p]
    k.CloseHandle.restype, k.CloseHandle.argtypes = ctypes.c_int, [ctypes.c_void_p]
    try: at = k.MapViewOfFile(handle, READ, 0, 0, size)
    finally: k.CloseHandle(handle)
    if not at: raise OSError('the pictures cannot be read')

    class Ring(ctypes.c_char * size):
        def __del__(self, let_go=k.UnmapViewOfFile, at=at): let_go(at)
    return Ring.from_address(at)


def wire(door, told=None):
    """gamewire's Wire to the host of this PC. Every time is in nanoseconds of QueryPerformanceCounter, which is what the host counts in."""
    return gamewire.Wire(door.launch, told, clock=time.perf_counter_ns)


# ---- which games there are, so that “Play Celeste for me” is told from “Play Despacito”. Only names are read, and nothing is kept

def shops():
    """Where Steam and the Epic Games Store write down what they have installed."""
    steam = ''
    with contextlib.suppress(ImportError, OSError):
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Valve\Steam') as k: steam = str(winreg.QueryValueEx(k, 'SteamPath')[0])
    return steam and pathlib.Path(steam), pathlib.Path(os.environ.get('ProgramData') or 'C:/ProgramData') / 'Epic/EpicGamesLauncher/Data/Manifests'


def installed(steam, epic):
    """The names of the installed games of both. Another one is known while its window is open."""
    def words(f, key):
        try: return [v.replace('\\\\', '\\') for v in re.findall(r'"%s"\s+"([^"\n]{1,300})"' % key, f.read_text('utf-8', 'replace')[:1 << 20], re.I)]
        except OSError: return []
    def listed(folder, form):
        try: return sorted(folder.glob(form))[:2000]
        except OSError: return []
    out = []
    if steam:
        for home in dict.fromkeys([str(steam), *words(steam / 'steamapps/libraryfolders.vdf', 'path')]):
            for f in listed(pathlib.Path(home) / 'steamapps', 'appmanifest_*.acf'): out += words(f, 'name')[:1]
    for f in listed(epic, '*.item'):
        try: v = json.loads(f.read_text('utf-8')); v = v.get('bIsApplication') and v.get('DisplayName')
        except (OSError, ValueError, AttributeError): continue
        if isinstance(v, str): out.append(v[:300])
    return [n for n in dict.fromkeys(out) if not re.search(r'steamworks|redistributable|\bproton\b|steam linux runtime|soundtrack', n, re.I)]


class Names:
    """What gameroom.py asks for: names() gives the games that are here and the other programs that are open, playing() the games that were open at that look."""
    LONGEST = 2   # seconds for the window list. A message must not wait long for it

    def __init__(self, door, busy=lambda: False, places=shops): self.door, self.busy, self.places, self.open, self.had = door, busy, places, [], ([], [])

    def __call__(self):
        if self.busy(): return self.had   # the way to the host is in use: a second link would end the first, and with it the game
        seen = self.windows(); self.open = list(dict.fromkeys(w['app'] for w in seen if w['game'] and w['app']))
        self.had = list(dict.fromkeys(self.open + installed(*self.places()))), list(dict.fromkeys(w['app'] for w in seen if not w['game'] and w['app']))
        return self.had

    def playing(self): return self.open

    def windows(self):
        w = wire(self.door); w.PATIENCE = dict(w.PATIENCE, windows=self.LONGEST)
        try: v = w.windows()
        except gamewire.Lost: return []
        finally: w.close()
        return v if isinstance(v, list) else []
