"""The one shared tab on Windows (docs/CHAT_AGENT.md): the door for the small program "DENBOX Tab.exe" that a browser starts, and the entry that lets a browser start it.
tabdesk.py and tabshare.py of the Mac app do the rest, unchanged.

The door is a named pipe, and it is there only after the person has allowed a browser in Preferences, Privacy. Only this person can open it, no program in a sandbox and no other
computer. Its name is new at each start and comes from the secret of that start, so nobody can take it before DENBOX AI does. It is no wall against another program of the same person."""
import contextlib, ctypes, hashlib, hmac, os, pathlib, runpy, shutil, sys, threading, uuid

import container, macparts

P = pathlib.Path
DESK = runpy.run_path(str(macparts.HERE / 'tabdesk.py'))   # macparts changes how these are loaded
T = DESK['T']
Refused = T['Refused']
PROGRAM, EXTENSION = macparts.HERE.parent / 'tab' / 'DENBOX Tab.exe', macparts.HERE.parent / 'upstream' / 'extension'   # as they came with the app
FOLDER = 'shared-tab'     # in the data folder: the copies that the browser uses, the secret of this start and the orders that were begun
MANIFEST = T['NAME'] + '.json'
MANY, ROOM = T['MANY'] + 2, 65536   # pipes at the same time, and bytes that wait in one
SENDING = 20              # seconds that a browser may take to accept one message
HERE = r'Software\Microsoft\Windows\CurrentVersion\App Paths' + '\\'   # where a browser tells Windows that it is installed
PROGRAMS = dict(chrome='chrome.exe', edge='msedge.exe')


def door(word):
    """The name of the pipe. All people of a PC share one list of pipes; this one can be known only by who can read the secret. tab/Program.cs makes the same."""
    return r'\\.\pipe\DENBOX.Tab.' + hmac.new(word, b'denbox-tab-1 door\n', hashlib.sha256).hexdigest()


def rights(sid):
    """Who may open the pipe, as Windows writes it: it belongs to this person and is open to nobody else, also not to administrators; and to no program of a lower level, such as a sandbox."""
    return f'O:{sid}D:P(A;;GRGW;;;{sid})S:(ML;;NWNR;;;ME)'


if sys.platform == 'win32':
    import _winapi
    from ctypes import wintypes as w
    _p, _d, _h = ctypes.c_void_p, w.DWORD, w.HANDLE
    kernel, advapi = (ctypes.WinDLL(n, use_last_error=True) for n in ('kernel32', 'advapi32'))
    for f, back, takes in ((kernel.CreateNamedPipeW, _h, [w.LPCWSTR, _d, _d, _d, _d, _d, _d, _p]), (kernel.CreateEventW, _h, [_p, w.BOOL, w.BOOL, w.LPCWSTR]), (kernel.SetEvent, w.BOOL, [_h]), (kernel.CloseHandle, w.BOOL, [_h]),
                           (kernel.GetNamedPipeClientProcessId, w.BOOL, [_h, _p]), (kernel.OpenProcess, _h, [_d, w.BOOL, _d]), (kernel.LocalFree, _p, [_p]), (advapi.OpenProcessToken, w.BOOL, [_h, _d, _p]),
                           (advapi.GetTokenInformation, w.BOOL, [_h, ctypes.c_int, _p, _d, _p]), (advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW, w.BOOL, [w.LPCWSTR, _d, _p, _p])):
        f.restype, f.argtypes = back, takes


class Rights(ctypes.Structure): _fields_ = [('size', ctypes.c_uint32), ('list', ctypes.c_void_p), ('inherit', ctypes.c_int)]   # SECURITY_ATTRIBUTES


class Bell:
    """An event of Windows that is rung once and stays so."""
    def __init__(self): self.handle = container.sure(kernel.CreateEventW(None, True, False, None))
    def ring(self): kernel.SetEvent(self.handle)
    def __del__(self):
        if h := self.__dict__.pop('handle', None): kernel.CloseHandle(h)


def finished(ov, bell, seconds=None):
    """Waits for one thing that was begun with the pipe: (bytes, the bytes that were read). It is taken back when the bell rings or the time is over, and nothing is left under way."""
    n = _winapi.WaitForMultipleObjects([ov.event, bell.handle], False, _winapi.INFINITE if seconds is None else max(1, int(seconds * 1000)))
    if n: ov.cancel()
    got, code = ov.GetOverlappedResult(True)
    if code == 995: raise TimeoutError('The other side is too slow.') if n == 0x102 else OSError('The connection was closed.')   # ERROR_OPERATION_ABORTED, WAIT_TIMEOUT
    if code: raise OSError(code, 'The connection failed.')
    return got


class Line:
    """One connection, with the calls of a socket that tabshare.py uses. Any thread may close it, also while another one reads."""
    def __init__(self, pipe): self.pipe, self.bell, self.seconds, self.lock, self.busy, self.over = pipe, Bell(), None, threading.Lock(), 0, False

    def settimeout(self, seconds): self.seconds = seconds

    @contextlib.contextmanager
    def held(self):
        """The pipe, which is not closed under a call that uses it."""
        with self.lock:
            if self.over: raise OSError('The connection was closed.')
            self.busy += 1
        try: yield self.pipe
        finally:
            with self.lock: self.busy -= 1; self.free()

    def free(self):
        """Inside the lock. What was written and not read yet can still be read by the other side, so the pipe is closed and not disconnected."""
        if self.over and not self.busy and self.pipe: _winapi.CloseHandle(self.pipe); self.pipe = None

    def recv(self, most):
        with self.held() as pipe:
            try: ov, _ = _winapi.ReadFile(pipe, most, overlapped=True); got = finished(ov, self.bell, self.seconds)
            except TimeoutError: raise
            except OSError as e:
                if e.winerror in (109, 232, 233): return b''   # ERROR_BROKEN_PIPE, ERROR_NO_DATA, ERROR_PIPE_NOT_CONNECTED: the other side has gone
                raise
            return bytes(ov.getbuffer()[:got])

    def sendall(self, data):
        if not data: return   # nothing written is read as the end
        with self.held() as pipe:
            ov, _ = _winapi.WriteFile(pipe, bytes(data), overlapped=True)
            if finished(ov, self.bell, self.seconds or SENDING) != len(data): raise OSError('The connection failed.')

    def shutdown(self, how=2): self.close()

    def close(self):
        with self.lock:
            if self.over: return
            self.over = True; self.bell.ring(); self.free()


class Pipe:
    """What waits for DENBOX Tab, in the form of tabshare.Unix. folder: where the secret of this start lies. person: the SID that may come in, for tests."""
    def __init__(self, folder, person=None): self.folder, self.person, self.next, self.bell, self.name = P(folder), person, None, None, ''

    def open(self):
        self.person = self.person or container.text(container.person())
        self.name, self.bell = door((self.folder / 'word').read_bytes()), Bell(); self.next = self.made(True)

    def made(self, first=False):
        there = ctypes.c_void_p()
        container.sure(advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW(rights(self.person), 1, ctypes.byref(there), None))
        try: pipe = kernel.CreateNamedPipeW(self.name, 0x40000003 | (0x80000 if first else 0), 8, MANY, ROOM, ROOM, 0, ctypes.byref(Rights(ctypes.sizeof(Rights), there, False)))   # both ways, overlapped, the first of its name; bytes; no other computer
        finally: kernel.LocalFree(there)
        if pipe == ctypes.c_void_p(-1).value: raise ctypes.WinError(ctypes.get_last_error())
        return pipe

    def accept(self):
        """The next connection, or None when the door was closed. The pipe for the one after it is there before this one is looked at."""
        bell = self.bell
        while bell and _winapi.WaitForSingleObject(bell.handle, 0):
            pipe, self.next = self.next, None
            try:
                pipe = pipe or self.made()
                finished(_winapi.ConnectNamedPipe(pipe, overlapped=True), bell)
                try: self.next = self.made()
                except OSError: pass   # too many at once: the next round tries again
                return Line(pipe)
            except OSError:   # somebody came and has gone, or there is no room for another pipe
                if pipe: _winapi.CloseHandle(pipe)
                _winapi.WaitForSingleObject(bell.handle, 200)
        if self.next: _winapi.CloseHandle(self.next); self.next = None
        return None

    def other(self, conn):
        """'' if the program at the other end runs for the same person, else why not."""
        try:
            pid = ctypes.c_uint32()
            with conn.held() as pipe: container.sure(kernel.GetNamedPipeClientProcessId(pipe, ctypes.byref(pid)))
            who = owner(pid.value)
        except OSError: return 'The other end is not known.'
        return '' if who == self.person else 'Another user of this PC.'

    def close(self):
        if self.bell: self.bell.ring()


def owner(pid):
    """The SID of the person that a program runs for."""
    token, size, room = w.HANDLE(), w.DWORD(), ctypes.create_string_buffer(256)
    process = container.sure(kernel.OpenProcess(0x1000, False, pid))   # PROCESS_QUERY_LIMITED_INFORMATION
    try:
        container.sure(advapi.OpenProcessToken(process, 8, ctypes.byref(token)))
        try: container.sure(advapi.GetTokenInformation(token, 1, room, 256, ctypes.byref(size))); return container.text(ctypes.c_void_p.from_buffer(room))
        finally: kernel.CloseHandle(token)
    finally: kernel.CloseHandle(process)


# ---------- the entry of a browser, under HKEY_CURRENT_USER and nowhere else
def key(browser): return T['BROWSERS'][browser][2] + '\\NativeMessagingHosts\\' + T['NAME']


class Browsers:
    """Chrome and Edge on this PC. A browser may start DENBOX Tab only while its entry local.denbox.tab names our file in `folder`. An entry of another copy of DENBOX AI counts as none and is never
    taken away. reg: the module winreg; tests give one that shows them a key of their own."""
    def __init__(self, folder, reg=None):
        if reg is None and sys.platform == 'win32': import winreg as reg
        self.folder, self.reg = P(folder), reg

    def there(self):
        """{browser: (its name, what join, joined and part want)}."""
        return {k: (T['BROWSERS'][k][0], k) for k, exe in PROGRAMS.items() if self.reg and any(self.is_file(root, exe) for root in (self.reg.HKEY_CURRENT_USER, self.reg.HKEY_LOCAL_MACHINE))}

    def is_file(self, root, exe): return os.path.isfile(str(self.value(root, HERE + exe) or '').strip('"'))

    def value(self, root, key):
        try:
            with self.reg.OpenKey(root, key) as k: v, kind = self.reg.QueryValueEx(k, '')
        except OSError: return None
        return v if kind in (self.reg.REG_SZ, self.reg.REG_EXPAND_SZ) and isinstance(v, str) else None

    def ours(self, browser):
        """Whether the entry of this browser names our file, whatever has become of that."""
        v = self.reg and self.value(self.reg.HKEY_CURRENT_USER, key(browser))
        return bool(v) and os.path.normcase(os.path.realpath(v)) == os.path.normcase(os.path.realpath(self.folder / MANIFEST))

    def join(self, browser, program): T['register'](self.reg, browser, T['install'](self.folder, program))
    def joined(self, browser, program): return T['installed'](self.folder, program).replace('no', 'old') if self.ours(browser) else 'no'

    def part(self, browser):
        """Takes back our entry, and with the last one our file."""
        was = self.ours(browser)
        if was: T['register'](self.reg, browser)
        if not any(map(self.ours, PROGRAMS)): T['remove'](self.folder)
        return was

    def leave(self):
        """For the removal of the data and for the uninstaller."""
        for k in PROGRAMS: self.part(k)


class Desk(DESK['Desk']):
    """The shared tab of the app. The folder is made here with the rights of the data folder: tabshare.py would give it narrower ones, which a DENBOX AI that was once started as administrator could not share with itself."""
    def __init__(self, told=lambda v: None, grounded=lambda: False, reveal=lambda p: None, folder=FOLDER, reg=None, **more):
        folder = P(folder).resolve(); b = Browsers(folder, reg)
        super().__init__(folder, PROGRAM, EXTENSION, b.there, **(dict(listener=Pipe, join=b.join, joined=b.joined, part=b.part, told=told, grounded=grounded, reveal=reveal) | more))

    def made(self):
        self.folder.mkdir(parents=True, exist_ok=True)
        for old in self.folder.glob('.new-*'):   # a program that ran while it was replaced, and what a stop left behind
            if old.is_dir() and not old.is_symlink(): shutil.rmtree(old, ignore_errors=True)
            else:
                with contextlib.suppress(OSError): old.unlink()

    def begin(self):
        with self.lock:
            if self.on(): self.made()
            return super().begin()

    def allow(self, browser):
        with self.lock:
            if browser in self.browsers(): self.made()
            return super().allow(browser)

    def forbid(self, browser):
        try: return super().forbid(browser)
        except Refused as e: raise Refused(str(e).removesuffix(f'in {browser}.') + f'in the registry of Windows, under HKEY_CURRENT_USER\\{key(browser)}.') from None

    def orders(self): self.folder.mkdir(parents=True, exist_ok=True); return super().orders()


def leave(data):
    """Takes back the entries that name a file in this data folder. Returns whether there were any."""
    b = Browsers((P(data) / FOLDER).resolve()); had = any(map(b.ours, PROGRAMS)); b.leave(); return had


def ended(data, seconds=3):
    """Waits until the browsers have ended our program, which happens when DENBOX AI closes the door. Until then Windows moves and deletes no folder with it."""
    import time
    program, end = P(data) / FOLDER / PROGRAM.name, time.monotonic() + seconds
    while program.is_file():
        try:
            with open(program, 'r+b'): return True
        except OSError:
            if time.monotonic() > end: return False
            time.sleep(.1)
    return True
