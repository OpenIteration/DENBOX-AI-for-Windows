"""A proposal and no part of the app: how DENBOX AI could ask a companion such as PerfLimiter about its state, if one offered that. None does today.
docs/proposals/companion-pipe.md explains it. The rules for the lines work everywhere; the pipe itself is Windows only, with a stand-in for the companion."""
import contextlib, ctypes, json, pathlib, re, sys, threading, time
from ctypes import wintypes as w

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / 'service'))
import container

VERSION, QUESTION, ANSWER = 1, 1024, 4096   # of the contract; the most bytes of a line, with its end
LEASE = 30   # seconds without a word after which a companion gives back what was chosen over the pipe
PROFILES = {p['id']: p for p in json.loads(pathlib.Path(__file__).with_name('perflimiter.json').read_text('utf-8'))['profiles']}
FIELDS = dict(app=str, version=str, profile=str, since=str, power=str, now=dict, ends=str)
NOW = dict(cpu_max=int, boost=int, preference=int, awake=bool)   # what Windows has at this moment, read back from Windows


class NoAnswer(Exception):
    """There is nothing that may be used. The person then sets it up by hand; the reason is only for tests."""


# ---- the lines

def question(ask, **more): return json.dumps(dict(v=VERSION, ask=ask, **more)).encode() + b'\n'


def read(raw):
    """The state in an answer. Everything that is not exactly as agreed is no answer."""
    if len(raw) > ANSWER or raw[-1:] != b'\n' or raw.count(b'\n') != 1: raise NoAnswer('line')
    try: v = json.loads(raw)
    except (ValueError, RecursionError): raise NoAnswer('line') from None
    if type(v) is not dict or type(v.get('v')) is not int or v['v'] != VERSION: raise NoAnswer('version')
    if set(v) == {'v', 'no'}: raise NoAnswer('refused')
    s = v.get('status')
    if set(v) != {'v', 'status'} or type(s) is not dict or set(s) != set(FIELDS) or any(type(s[k]) is not t for k, t in FIELDS.items()): raise NoAnswer('fields')
    if set(s['now']) != set(NOW) or any(type(s['now'][k]) is not t for k, t in NOW.items()): raise NoAnswer('fields')
    if s['profile'] not in PROFILES or s['power'] not in ('plugged in', 'battery') or not all(len(s[k]) <= 200 and s[k].isprintable() for k in ('app', 'version', 'since', 'ends')): raise NoAnswer('fields')
    return s


def status(ask):
    """The state, or None: then DENBOX AI goes on as without a companion. `ask`: sends a line and returns the answer."""
    try: return read(ask(question('status')))
    except NoAnswer: return None


def choose(ask, profile, agreed):
    """The state after the change, or None. The answer to the change counts for nothing: the state is asked for again, and must show what Windows has now."""
    if agreed is not True or profile not in PROFILES: raise ValueError('Only a known profile, and only after the person has said yes.')
    if not status(ask): return None   # no companion, or one of another version: nothing is sent to it that could change something
    try: read(ask(question('choose', profile=profile)))
    except NoAnswer: return None
    s, want = status(ask), PROFILES[profile]
    if not s or s['profile'] != profile or s['now']['awake'] != want['awake']: return None
    if want['plugged_in_only'] and s['power'] == 'battery': return s
    return s if all(want[k] is None or s['now'][k] == want[k] for k in ('cpu_max', 'boost', 'preference')) else None


def release(ask):
    """Gives back what was chosen, when the work has ended or Stop was pressed. The state afterwards, or None: then nothing is claimed about it."""
    if not status(ask): return None
    try: read(ask(question('release')))
    except NoAnswer: return None
    return status(ask)


def answered(raw, state, change=None, back=None):
    """The companion's side: the answer to a line. `change` asks the person in the companion's own window and returns the new state, or None for a no. `back` gives back
    what was lent and returns the new state, or None when nothing was."""
    out = lambda **v: json.dumps(dict(v=VERSION, **v)).encode() + b'\n'
    try: v = json.loads(raw) if len(raw) <= QUESTION else None
    except (ValueError, RecursionError): v = None
    if type(v) is not dict or type(v.get('v')) is not int: return out(no='question')
    if v['v'] != VERSION: return out(no='version')
    if v == dict(v=VERSION, ask='status'): return out(status=state)
    if v == dict(v=VERSION, ask='release'):
        new = back and back()
        return out(status=new) if new else out(no='nothing')
    if set(v) == {'v', 'ask', 'profile'} and v['ask'] == 'choose' and v['profile'] in list(PROFILES):
        new = change and change(v['profile'])
        return out(status=new) if new else out(no='declined')
    return out(no='question')


# ---- giving it back

class Loan:
    """SIMULATED: no companion does this. What a companion would keep so that a profile chosen over the pipe is lent, not given. `profile`: the one that is on; `put`: makes
    Windows have one. Nothing but the profile is ever set: what the person has chosen for fans and graphics card stays."""
    def __init__(self, profile, put, clock=time.monotonic): self.profile, self.put, self.clock, self.before, self.until = profile, put, clock, None, 0

    def set(self, profile): self.put(profile); self.profile = profile

    def lend(self, profile):
        """After the person's yes. What was on before the first loan is what comes back."""
        if self.before is None: self.before = self.profile
        self.set(profile); self.heard()

    def heard(self):
        if self.before is not None: self.until = self.clock() + LEASE

    def back(self):
        """True when something was lent and is back now."""
        if self.before is None: return False
        before, self.before = self.before, None
        self.set(before)
        return True

    def tick(self, there=True):
        """The companion looks now and then. `there`: the program that asked for the profile still runs."""
        if self.before is not None and (not there or self.clock() >= self.until): self.back()

    def by_hand(self, profile):
        """The person chooses in the companion's own window. That ends the loan: nothing is put back over it."""
        self.before = None
        self.set(profile)


# ---- the pipe

def name(sid): return rf'\\.\pipe\DENBOX.Companion.v{VERSION}.{sid}'   # all people of a PC share one list of pipes, so each has a name of their own


if sys.platform == 'win32':
    P, D, H = ctypes.c_void_p, w.DWORD, w.HANDLE
    kernel, advapi = (ctypes.WinDLL(n, use_last_error=True) for n in ('kernel32', 'advapi32'))
    for f, back, takes in ((kernel.CreateNamedPipeW, H, [w.LPCWSTR, D, D, D, D, D, D, P]), (kernel.ConnectNamedPipe, w.BOOL, [H, P]), (kernel.DisconnectNamedPipe, w.BOOL, [H]), (kernel.CloseHandle, w.BOOL, [H]),
                           (kernel.CreateFileW, H, [w.LPCWSTR, D, D, P, D, D, H]), (kernel.ReadFile, w.BOOL, [H, P, D, P, P]), (kernel.WriteFile, w.BOOL, [H, P, D, P, P]), (kernel.FlushFileBuffers, w.BOOL, [H]),
                           (kernel.PeekNamedPipe, w.BOOL, [H, P, D, P, P, P]), (kernel.GetNamedPipeServerProcessId, w.BOOL, [H, P]), (kernel.GetNamedPipeClientProcessId, w.BOOL, [H, P]), (kernel.OpenProcess, H, [D, w.BOOL, D]), (kernel.LocalFree, P, [P]),
                           (advapi.OpenProcessToken, w.BOOL, [H, D, P]), (advapi.GetTokenInformation, w.BOOL, [H, ctypes.c_int, P, D, P]), (advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW, w.BOOL, [w.LPCWSTR, D, P, P])):
        f.restype, f.argtypes = back, takes
NONE = ctypes.c_void_p(-1).value   # INVALID_HANDLE_VALUE


class Rights(ctypes.Structure): _fields_ = [('size', w.DWORD), ('list', ctypes.c_void_p), ('inherit', w.BOOL)]   # SECURITY_ATTRIBUTES


def me(): return container.text(container.person())


def user(ends, pipe):
    """The SID of the person whose program holds the other end, or None when Windows does not say. `ends`: the call that names the process."""
    pid, token, size, room = w.DWORD(), w.HANDLE(), w.DWORD(), ctypes.create_string_buffer(256)
    if not ends(pipe, ctypes.byref(pid)): return None
    process = kernel.OpenProcess(0x1000, False, pid)   # PROCESS_QUERY_LIMITED_INFORMATION
    if not process: return None
    try:
        if not advapi.OpenProcessToken(process, 8, ctypes.byref(token)): return None
        try: return container.text(ctypes.c_void_p.from_buffer(room)) if advapi.GetTokenInformation(token, 1, room, 256, ctypes.byref(size)) else None
        finally: kernel.CloseHandle(token)
    finally: kernel.CloseHandle(process)


def line(pipe, most, until):
    """One line from the pipe. Nothing waits longer than `until`."""
    raw = b''
    while not raw.endswith(b'\n'):
        there, got = w.DWORD(), w.DWORD()
        if not kernel.PeekNamedPipe(pipe, None, 0, None, ctypes.byref(there), None): raise NoAnswer('gone')
        if there.value:
            room = ctypes.create_string_buffer(there.value)
            if not kernel.ReadFile(pipe, room, there.value, ctypes.byref(got), None): raise NoAnswer('gone')
            raw += room.raw[:got.value]
            if len(raw) > most: raise NoAnswer('line')
        elif time.monotonic() > until: raise NoAnswer('silent')
        else: time.sleep(.01)
    return raw


def asked(raw, sid, pipe_name=None, wait=2):
    """Sends one line to the companion of this person and returns the answer. Who holds the other end is checked before a byte is sent."""
    until = time.monotonic() + wait
    while (pipe := kernel.CreateFileW(pipe_name or name(sid), 0xC0000000, 0, None, 3, 0x110000, None)) == NONE:   # read and write; it may learn who asks, but not act as them
        code = ctypes.get_last_error()
        if code != 231 or time.monotonic() > until: raise NoAnswer({2: 'missing', 5: 'denied', 231: 'busy'}.get(code, code))
        time.sleep(.01)
    try:
        if user(kernel.GetNamedPipeServerProcessId, pipe) != sid: raise NoAnswer('stranger')
        if not kernel.WriteFile(pipe, raw, len(raw), ctypes.byref(w.DWORD()), None): raise NoAnswer('gone')
        return line(pipe, ANSWER, until)
    finally: kernel.CloseHandle(pipe)


class StandIn:
    """Plays the companion for the person `sid`, for one client after the other. `answer`: a line for a line, or None to stay silent."""
    def __init__(self, sid, answer, allowed=None):
        self.sid, self.answer, self.heard, self.over, there = sid, answer, [], threading.Event(), ctypes.c_void_p()
        # Only this person, no program of a lower level such as a sandbox, no other computer, and nobody may have taken the name before.
        container.sure(advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW(f'D:P(A;;GRGW;;;{allowed or sid})S:(ML;;NWNR;;;ME)', 1, ctypes.byref(there), None))
        try: self.pipe = kernel.CreateNamedPipeW(name(sid), 0x80003, 0x9, 1, ANSWER, ANSWER, 0, ctypes.byref(Rights(ctypes.sizeof(Rights), there, False)))   # duplex, first instance; bytes, no waiting, no remote clients
        finally: kernel.LocalFree(there)
        if self.pipe == NONE: raise ctypes.WinError(ctypes.get_last_error())
        self.thread = threading.Thread(target=self.run, daemon=True); self.thread.start()

    def run(self):
        while not self.over.wait(.01):
            code = 0 if kernel.ConnectNamedPipe(self.pipe, None) else ctypes.get_last_error()   # a pipe that does not wait says yes when it begins to listen, not when somebody comes
            if code not in (535, 232): continue   # ERROR_PIPE_CONNECTED, and ERROR_NO_DATA: somebody came and has gone
            with contextlib.suppress(NoAnswer):
                if code == 535 and user(kernel.GetNamedPipeClientProcessId, self.pipe) == self.sid:
                    self.heard.append(line(self.pipe, QUESTION, time.monotonic() + 1))
                    if (out := self.answer(self.heard[-1])) and kernel.WriteFile(self.pipe, out, len(out), ctypes.byref(w.DWORD()), None): self.read_by_client()
                    elif out is None: self.over.wait(1)
            kernel.DisconnectNamedPipe(self.pipe)

    def read_by_client(self):
        """Waits until the other side has closed its end; to disconnect earlier would take the answer away."""
        until = time.monotonic() + 1
        while time.monotonic() < until and kernel.PeekNamedPipe(self.pipe, None, 0, None, None, None): time.sleep(.005)

    def close(self):
        self.over.set(); self.thread.join(5)
        if self.pipe: kernel.CloseHandle(self.pipe); self.pipe = None
