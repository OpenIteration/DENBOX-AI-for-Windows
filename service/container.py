"""Starts programs on Windows with less than the person's own rights: in an AppContainer without any capability, in a Job Object, and
without the right to start programs themselves. guard.py uses this for the model engine, engines/fence.py for the trial of it."""
import ctypes, os, struct, subprocess, sys
from ctypes import wintypes as w

EXISTS = 0x800700B7   # HRESULT of ERROR_ALREADY_EXISTS
HANDLES, CONTAINER, JOBS, CHILDREN = 0x20002, 0x20009, 0x2000D, 0x2000E   # PROC_THREAD_ATTRIBUTE_..._LIST, SECURITY_CAPABILITIES, JOB_LIST, CHILD_PROCESS_POLICY


class Startup(ctypes.Structure):   # STARTUPINFOEXW
    _fields_ = [('size', ctypes.c_uint32), ('reserved', w.LPWSTR), ('desktop', w.LPWSTR), ('title', w.LPWSTR), ('place', ctypes.c_uint32 * 7), ('flags', ctypes.c_uint32), ('show', ctypes.c_uint16), ('more', ctypes.c_uint16),
                ('reserved2', ctypes.c_void_p), ('input', w.HANDLE), ('output', w.HANDLE), ('errors', w.HANDLE), ('attributes', ctypes.c_void_p)]


class Started(ctypes.Structure):   # PROCESS_INFORMATION
    _fields_ = [('process', w.HANDLE), ('thread', w.HANDLE), ('pid', ctypes.c_uint32), ('tid', ctypes.c_uint32)]


class Capabilities(ctypes.Structure):   # SECURITY_CAPABILITIES; the list of capabilities stays empty
    _fields_ = [('sid', ctypes.c_void_p), ('list', ctypes.c_void_p), ('count', ctypes.c_uint32), ('reserved', ctypes.c_uint32)]


class Limits(ctypes.Structure):   # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
    _fields_ = [('times', ctypes.c_int64 * 2), ('flags', ctypes.c_uint32), ('sets', ctypes.c_size_t * 2), ('active', ctypes.c_uint32), ('affinity', ctypes.c_size_t), ('classes', ctypes.c_uint32 * 2),
                ('io', ctypes.c_uint64 * 6), ('memory', ctypes.c_size_t * 4)]


def sure(done):
    if not done: raise ctypes.WinError(ctypes.get_last_error())
    return done


def fine(result):
    if result & 0xffffffff: raise OSError(f'HRESULT {result & 0xffffffff:#010x}')


# ---- the rights of a file or folder, as the bytes of its security descriptor (MS-DTYP 2.4.6), of which only the list of rights is read and set

READ, RUN = 0x120089, 0x1200A9   # FILE_GENERIC_READ, and that with FILE_GENERIC_EXECUTE
EVERY_CONTAINER = struct.pack('<BB6sII', 1, 2, b'\0\0\0\0\0\x0f', 2, 1)   # S-1-15-2-1, ALL APPLICATION PACKAGES


def with_entry(old, sid, allowed):
    """The same list with one more entry that allows `sid` this much. It stands behind the file's own entries and before the inherited ones, as Windows wants it."""
    control, at = struct.unpack_from('<H', old, 2)[0], struct.unpack_from('<I', old, 16)[0]
    if not control & 4 or not at: raise OSError('This file has no list of rights, so it is open to everybody or on a disk that knows none.')   # SE_DACL_PRESENT
    version, _, size, count, _ = struct.unpack_from('<BBHHH', old, at)
    here = at + 8
    for _ in range(count):
        flags, length = struct.unpack_from('<BH', old, here + 1)
        if flags & 0x10: break   # INHERITED_ACE
        here += length
    entry = struct.pack('<BBHI', 0, 0, 8 + len(sid), allowed) + sid   # ACCESS_ALLOWED_ACE
    if size + len(entry) > 0xffff: raise OSError('The list of rights of this file is full.')
    return struct.pack('<BBHIIII', 1, 0, control, 0, 0, 0, 20) + struct.pack('<BBHHH', version, 0, size + len(entry), count + 1, 0) + old[at + 8:here] + entry + old[here:at + size]


def without(old, sid):
    """The same list without the entries of its own that this SID has. Inherited ones belong to the folder and stay."""
    control, at = struct.unpack_from('<H', old, 2)[0], struct.unpack_from('<I', old, 16)[0]
    if not control & 4 or not at: return old
    version, _, size, count, _ = struct.unpack_from('<BBHHH', old, at)
    here, kept = at + 8, []
    for _ in range(count):
        flags, length = struct.unpack_from('<BH', old, here + 1)
        if flags & 0x10 or old[here] or old[here + 8:here + length] != sid:   # other kinds of entries, such as a ban, are not ours
            kept.append(old[here:here + length])
        here += length
    entries = b''.join(kept) + old[here:at + size]
    return struct.pack('<BBHIIII', 1, 0, control, 0, 0, 0, 20) + struct.pack('<BBHHH', version, 0, 8 + len(entries), len(kept), 0) + entries


def rights(path):
    size = w.DWORD()
    advapi.GetFileSecurityW(str(path), 4, None, 0, ctypes.byref(size))   # DACL_SECURITY_INFORMATION; says how much room it needs
    raw = ctypes.create_string_buffer(size.value)
    sure(advapi.GetFileSecurityW(str(path), 4, raw, size, ctypes.byref(size)))
    return raw.raw


def set_rights(path, raw):
    """Sets exactly this list, on this one file or folder; what lies in the folder is not touched."""
    control = struct.unpack_from('<H', raw, 2)[0]
    if control & 0x400: control |= 0x100   # Windows keeps SE_DACL_AUTO_INHERITED only when SE_DACL_AUTO_INHERIT_REQ asks for it
    sure(advapi.SetFileSecurityW(str(path), 4, raw[:2] + struct.pack('<H', control) + raw[4:]))


def in_words(raw):
    """The same as text (SDDL), for people."""
    out = ctypes.c_void_p()
    sure(advapi.ConvertSecurityDescriptorToStringSecurityDescriptorW(raw, 1, 4, ctypes.byref(out), None))
    try: return ctypes.wstring_at(out.value)
    finally: kernel.LocalFree(out)


class Opened:
    """Files and folders that a container may read, each by one entry of its own. close() puts back what was there, byte for byte, also after a failure half way."""
    def __init__(self, sid): self.sid, self.before = sid if isinstance(sid, bytes) else raw(sid), {}

    def add(self, path, allowed=READ):
        old = rights(path)
        self.before.setdefault(str(path), old)
        set_rights(path, with_entry(old, self.sid, allowed))

    def close(self):
        """What is not as it was: path, before, after. An empty list is the only good answer. One file that refuses does not keep the others from it."""
        wrong = []
        for path, old in self.before.items():
            try:
                set_rights(path, old)
                if (now := rights(path)) != old: wrong.append((path, in_words(old), in_words(now)))
            except FileNotFoundError: pass   # nobody can open what is gone
            except OSError as e: wrong.append((path, in_words(old), f'{type(e).__name__} {e}'))
        return wrong


if sys.platform == 'win32':
    import msvcrt
    kernel, advapi, userenv, ole = (ctypes.WinDLL(n, use_last_error=True) for n in ('kernel32', 'advapi32', 'userenv', 'ole32'))
    P = ctypes.c_void_p
    for f, back, takes in ((kernel.CreateProcessW, w.BOOL, [w.LPCWSTR, w.LPWSTR, P, P, w.BOOL, w.DWORD, P, w.LPCWSTR, P, P]), (kernel.InitializeProcThreadAttributeList, w.BOOL, [P, w.DWORD, w.DWORD, P]),
                           (kernel.UpdateProcThreadAttribute, w.BOOL, [P, w.DWORD, ctypes.c_size_t, P, ctypes.c_size_t, P, P]), (kernel.DeleteProcThreadAttributeList, None, [P]),
                           (kernel.CreateJobObjectW, w.HANDLE, [P, w.LPCWSTR]), (kernel.SetInformationJobObject, w.BOOL, [w.HANDLE, ctypes.c_int, P, w.DWORD]), (kernel.QueryInformationJobObject, w.BOOL, [w.HANDLE, ctypes.c_int, P, w.DWORD, P]),
                           (kernel.OpenProcess, w.HANDLE, [w.DWORD, w.BOOL, w.DWORD]), (kernel.CloseHandle, w.BOOL, [w.HANDLE]), (kernel.TerminateProcess, w.BOOL, [w.HANDLE, w.UINT]),
                           (kernel.WaitForSingleObject, w.DWORD, [w.HANDLE, w.DWORD]), (kernel.GetExitCodeProcess, w.BOOL, [w.HANDLE, P]), (kernel.GetProcessTimes, w.BOOL, [w.HANDLE, P, P, P, P]),
                           (kernel.GetCurrentProcess, w.HANDLE, []), (kernel.LocalFree, P, [P]), (advapi.OpenProcessToken, w.BOOL, [w.HANDLE, w.DWORD, P]), (advapi.GetTokenInformation, w.BOOL, [w.HANDLE, ctypes.c_int, P, w.DWORD, P]),
                           (advapi.ConvertSidToStringSidW, w.BOOL, [P, P]), (advapi.FreeSid, P, [P]), (advapi.GetLengthSid, w.DWORD, [P]),
                           (advapi.GetFileSecurityW, w.BOOL, [w.LPCWSTR, w.DWORD, P, w.DWORD, P]), (advapi.SetFileSecurityW, w.BOOL, [w.LPCWSTR, w.DWORD, P]),
                           (advapi.ConvertSecurityDescriptorToStringSecurityDescriptorW, w.BOOL, [P, w.DWORD, w.DWORD, P, P]), (userenv.CreateAppContainerProfile, ctypes.c_long, [w.LPCWSTR, w.LPCWSTR, w.LPCWSTR, P, w.DWORD, P]),
                           (userenv.DeriveAppContainerSidFromAppContainerName, ctypes.c_long, [w.LPCWSTR, P]), (userenv.DeleteAppContainerProfile, ctypes.c_long, [w.LPCWSTR]),
                           (userenv.GetAppContainerFolderPath, ctypes.c_long, [w.LPCWSTR, P]), (ole.CoTaskMemFree, None, [P])):
        f.restype, f.argtypes = back, takes


def text(sid):
    """The SID as S-1-15-2-..."""
    out = ctypes.c_void_p()
    sure(advapi.ConvertSidToStringSidW(sid, ctypes.byref(out)))
    try: return ctypes.wstring_at(out.value)
    finally: kernel.LocalFree(out)


def known(name):
    """The SID of the container with this name, as bytes. It comes from the name alone, so it needs no container."""
    sid = ctypes.c_void_p()
    fine(userenv.DeriveAppContainerSidFromAppContainerName(name, ctypes.byref(sid)))
    try: return raw(sid)
    finally: advapi.FreeSid(sid)


def person():
    """The SID of the user that this program runs for, as bytes."""
    token, size, room = w.HANDLE(), w.DWORD(), ctypes.create_string_buffer(256)
    sure(advapi.OpenProcessToken(kernel.GetCurrentProcess(), 8, ctypes.byref(token)))   # TOKEN_QUERY
    try: sure(advapi.GetTokenInformation(token, 1, room, 256, ctypes.byref(size)))   # TokenUser
    finally: kernel.CloseHandle(token)
    return raw(ctypes.c_void_p.from_buffer(room))


def raw(sid): return ctypes.string_at(sid, advapi.GetLengthSid(sid))


class Container:
    """The profile of one AppContainer for the current user. It has no capability, so also no network. remove() takes it away again."""
    def __init__(self, name, what='The model engine of DENBOX AI'):
        self.name, self.sid = name, ctypes.c_void_p()
        said = userenv.CreateAppContainerProfile(name, name, what, None, 0, ctypes.byref(self.sid))
        fine(userenv.DeriveAppContainerSidFromAppContainerName(name, ctypes.byref(self.sid)) if said & 0xffffffff == EXISTS else said)
        self.text, out = text(self.sid), ctypes.c_void_p()
        fine(userenv.GetAppContainerFolderPath(self.text, ctypes.byref(out)))
        try: self.folder = ctypes.wstring_at(out.value)   # the only place it may write to
        finally: ole.CoTaskMemFree(out)

    def remove(self):
        fine(userenv.DeleteAppContainerProfile(self.name))
        advapi.FreeSid(self.sid)


def inside():
    """The SID of the AppContainer this program runs in, or None."""
    token, size, room = w.HANDLE(), w.DWORD(), ctypes.create_string_buffer(256)
    sure(advapi.OpenProcessToken(kernel.GetCurrentProcess(), 8, ctypes.byref(token)))   # TOKEN_QUERY
    try: sure(advapi.GetTokenInformation(token, 31, room, 256, ctypes.byref(size)))   # TokenAppContainerSid
    finally: kernel.CloseHandle(token)
    sid = ctypes.c_void_p.from_buffer(room).value
    return text(sid) if sid else None


def job(memory=0):
    """A Job Object that ends everything in it when its handle is closed. `memory`: the most bytes that all of it may take together."""
    handle, limits = sure(kernel.CreateJobObjectW(None, None)), Limits(flags=0x2000 | (0x200 if memory else 0), memory=(0, memory, 0, 0))   # KILL_ON_JOB_CLOSE, JOB_MEMORY
    sure(kernel.SetInformationJobObject(handle, 9, ctypes.byref(limits), ctypes.sizeof(limits)))
    return handle


class Spent(ctypes.Structure):   # JOBOBJECT_BASIC_ACCOUNTING_INFORMATION
    _fields_ = [('user', ctypes.c_int64), ('kernel', ctypes.c_int64), ('user_now', ctypes.c_int64), ('kernel_now', ctypes.c_int64), *((n, w.DWORD) for n in ('faults', 'all', 'active', 'ended'))]


def spent(job):
    """Seconds of processor time that everything in a Job Object has used so far."""
    out = Spent(); sure(kernel.QueryInformationJobObject(job, 1, ctypes.byref(out), ctypes.sizeof(out), None)); return (out.user + out.kernel) / 1e7


class Process:
    """A started program: stdin and stdout as files of bytes, stderr goes into stdout. As with subprocess, but with the fences that Python does not know.
    `container`: a Container, or None for the same rights as the caller; what a program in a container starts is in it, too. `alone`: it may start nothing. `behind`: it and what it starts
    have a lower priority."""
    def __init__(self, arguments, env, cwd=None, container=None, job=None, alone=False, behind=False):
        theirs_in, self_in = os.pipe()
        self_out, theirs_out = os.pipe()
        handles = [msvcrt.get_osfhandle(n) for n in (theirs_in, theirs_out)]
        for h in handles: os.set_handle_inheritable(h, True)
        settings = [(HANDLES, (w.HANDLE * 2)(*handles))]
        if container: settings.append((CONTAINER, Capabilities(sid=container.sid)))
        if job: settings.append((JOBS, (w.HANDLE * 1)(job)))
        if alone: settings.append((CHILDREN, w.DWORD(1)))   # PROCESS_CREATION_CHILD_PROCESS_RESTRICTED
        size, info = ctypes.c_size_t(), Started()
        try:
            kernel.InitializeProcThreadAttributeList(None, len(settings), 0, ctypes.byref(size))   # says how much room it needs
            room = ctypes.create_string_buffer(size.value)
            sure(kernel.InitializeProcThreadAttributeList(room, len(settings), 0, ctypes.byref(size)))
            try:
                for kind, value in settings: sure(kernel.UpdateProcThreadAttribute(room, 0, kind, ctypes.byref(value), ctypes.sizeof(value), None, None))
                start = Startup(size=ctypes.sizeof(Startup), flags=0x100, input=handles[0], output=handles[1], errors=handles[1], attributes=ctypes.addressof(room))   # STARTF_USESTDHANDLES
                block = ctypes.create_unicode_buffer(''.join(f'{k}={v}\0' for k, v in sorted(env.items(), key=lambda i: i[0].upper())) + '\0')
                line = ctypes.create_unicode_buffer(subprocess.list2cmdline([str(a) for a in arguments]))
                sure(kernel.CreateProcessW(str(arguments[0]), line, None, None, True, 0x80408 | (0x4000 if behind else 0), block, cwd and str(cwd), ctypes.byref(start), ctypes.byref(info)))   # with the settings above, a Unicode environment, no console; BELOW_NORMAL_PRIORITY_CLASS, which its own programs inherit
            finally: kernel.DeleteProcThreadAttributeList(room)
        except BaseException:
            os.close(self_in); os.close(self_out)
            raise
        finally: os.close(theirs_in); os.close(theirs_out)
        kernel.CloseHandle(info.thread)
        self.handle, self.pid, self.stdin, self.stdout = info.process, info.pid, os.fdopen(self_in, 'wb'), os.fdopen(self_out, 'rb')

    def poll(self): return self.wait(0)

    def wait(self, seconds=None):
        """The exit code, or None when it still runs after that time."""
        if kernel.WaitForSingleObject(self.handle, 0xffffffff if seconds is None else int(seconds * 1000)): return None
        code = w.DWORD()
        sure(kernel.GetExitCodeProcess(self.handle, ctypes.byref(code)))
        return code.value

    def kill(self): kernel.TerminateProcess(self.handle, 1)   # refused when it has ended already

    def used(self):
        """Seconds of processor time so far."""
        t = (ctypes.c_int64 * 4)()
        sure(kernel.GetProcessTimes(self.handle, *(ctypes.byref(t, 8 * n) for n in range(4))))
        return (t[2] + t[3]) / 1e7
