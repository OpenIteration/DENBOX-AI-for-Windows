"""Which places on the disk may be used. A path is first read as it is written, then followed to where it really leads, and only that
place counts: a junction or a link in a folder must not lead out of it. What is returned is ready for Windows, however long it is."""
import contextlib, functools, ntpath, os, re, secrets, sys, time

DEVICE = re.compile(r'(con|prn|aux|nul|conin\$|conout\$|com[0-9¹²³]|lpt[0-9¹²³])( *\.| *$)', re.I)   # names that are a device in every folder


class Refused(ValueError):
    """A sentence for the person. The path is not in it."""


def written(path):
    """The path with one kind of slash. Only a full path of a file or folder on a drive or a share passes."""
    p = path.replace('/', '\\')
    if p.startswith(('\\\\?\\', '\\\\.\\', '\\??\\')): raise Refused('That is not a file or folder.')
    drive, rest = ntpath.splitdrive(p)
    if drive.lower().endswith(('\\pipe', '\\mailslot')): raise Refused('That is not a file or folder.')   # programs that talk to each other
    if not rest.startswith('\\') or not (re.fullmatch('[A-Za-z]:', drive) or re.fullmatch(r'\\\\[^\\]+\\[^\\]+', drive)): raise Refused('Choose the file or folder with its full path.')
    names = [n for n in (drive.strip('\\') + rest if drive.startswith('\\') else rest).split('\\') if n]
    if any(n in ('.', '..') or n != n.rstrip(' .') or re.search('[\0-\x1f<>:"|?*]', n) or DEVICE.match(n) for n in names): raise Refused('Windows cannot use that name.')
    return p


def ready(p):
    """The form in which Windows takes more than 260 characters."""
    if p.startswith('\\\\?\\'): return p
    return '\\\\?\\UNC' + p[1:] if p.startswith('\\\\') else '\\\\?\\' + p


def usual(p): return '\\' + p[7:] if p[:8].upper() == '\\\\?\\UNC\\' else p.removeprefix('\\\\?\\')


def follow(p):
    """Where it really leads. The last name may be new, for a file that is still to be written."""
    if os.path.lexists(ready(p)): return usual(os.path.realpath(ready(p), strict=True))
    folder, name = os.path.split(p)
    return os.path.join(usual(os.path.realpath(ready(folder), strict=True)), name)


def allowed(path, folder=None, picked=False):
    """The real place, when it may be used. `folder`: it has to be inside this one; it is the real path from the moment the person allowed
    it, and is not followed again. `picked`: the person chose exactly this path in a window of Windows, and only then may it be on
    another computer."""
    try: there = follow(written(path))
    except FileNotFoundError: raise Refused('That file or folder is not there.') from None
    if folder and not (there + '\\').lower().startswith(usual(folder).rstrip('\\').lower() + '\\'): raise Refused('That is outside of the folder you allowed.')
    if there.startswith('\\\\') and not picked: raise Refused('That is on another computer. Only files on this PC can be used here.')
    return ready(there)


# Between a check and the use, another program could put a junction in the way. So what counts is what is open: Windows tells where an
# open file really is, and that has to be the place that was allowed.

if sys.platform == 'win32':
    import ctypes, msvcrt
    from ctypes import wintypes
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    kernel.CreateFileW.restype = wintypes.HANDLE
    kernel.GetFinalPathNameByHandleW.argtypes = [wintypes.HANDLE, wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD]
    kernel.GetFinalPathNameByHandleW.restype = wintypes.DWORD
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]


def where(handle):
    out = ctypes.create_unicode_buffer(32768)
    if not 0 < kernel.GetFinalPathNameByHandleW(handle, out, len(out), 0) < len(out): raise ctypes.WinError(ctypes.get_last_error())
    return usual(out.value)


def place(file): return where(msvcrt.get_osfhandle(file.fileno()))


@contextlib.contextmanager
def held(folder):
    """The real path of a folder. Until the end nobody can rename or remove it, or a folder above it."""
    handle = kernel.CreateFileW(ready(folder), 1, 3, None, 3, 0x02000000, None)   # to list it; others may read and write, not delete; it exists; folders, too
    if handle == wintypes.HANDLE(-1).value: raise ctypes.WinError(ctypes.get_last_error())
    try: yield where(handle)
    finally: kernel.CloseHandle(handle)


def same(real, there):
    if real.rstrip('\\').lower() != usual(there).rstrip('\\').lower(): raise Refused('That folder was changed in the meantime. Try again.')


def read(path, folder=None, picked=False):
    """The open file of a path that somebody wrote or chose. Only this may be read, never the name again."""
    return opened(allowed(path, folder, picked))


def opened(there):
    """The same for a place that allowed() has already given, or a file in a folder that it gave. It is not text of a person any more, and in the form
    that Windows wants, which written() refuses."""
    file = open(there, 'rb')
    try: same(place(file), there)
    except BaseException:
        file.close()
        raise
    return file


@contextlib.contextmanager
def still(path):
    """The open file, for reading. Until the end nobody can write to it, rename it or remove it."""
    there = allowed(path)
    handle = kernel.CreateFileW(there, 0x80000000, 1, None, 3, 0, None)   # GENERIC_READ; others may only read, too; it exists
    if handle == wintypes.HANDLE(-1).value: raise ctypes.WinError(ctypes.get_last_error())
    with open(msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY), 'rb') as file:
        same(place(file), there)
        yield file


def loose(path):
    """The open file, for reading a file of our own. Meanwhile it can still be renamed and removed, which Windows does not allow otherwise."""
    if sys.platform != 'win32': return open(path, 'rb')
    handle = kernel.CreateFileW(ready(os.path.abspath(path)), 0x80000000, 7, None, 3, 0, None)   # GENERIC_READ; others may read, write and delete; it exists
    if handle == wintypes.HANDLE(-1).value: raise ctypes.WinError(ctypes.get_last_error())
    return open(msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY), 'rb')


def mark(file):
    """The mark that Windows gives to what comes from the internet, so that Word and others open it with care."""
    if sys.platform != 'win32': return   # elsewhere it would be a file of its own
    with open(f'{file}:Zone.Identifier', 'w', encoding='ascii') as f: f.write('[ZoneTransfer]\nZoneId=3\n')


def patient(act, *names):
    """A virus scanner may hold a new file for a moment, and Windows then neither renames nor removes it."""
    for n in range(21):
        try: return act(*names)
        except PermissionError:
            if n == 20: raise
            time.sleep(.1)


class Patient:
    """The module os for a file that is shared with the Mac app, where nothing holds a file that was just written: what is renamed or removed here waits for a virus scanner."""
    def __getattr__(self, name):
        act = getattr(os, name)
        return functools.partial(patient, act) if name in ('rename', 'replace', 'unlink', 'remove', 'rmdir') else act


def write(path, data, folder=None, picked=False):
    """Writes a new file next to it and puts that in its place, so that a stop in the middle leaves the old one as it was.
    `data`: bytes, or a function that writes into the open file."""
    there = allowed(path, folder, picked)
    parent = os.path.split(there)[0]
    with held(parent) as real:
        same(real, parent)
        new = os.path.join(parent, f'.denbox-{secrets.token_hex(8)}.tmp')
        try:
            with open(new, 'xb') as file:
                same(place(file), new)   # before the first byte
                data(file) if callable(data) else file.write(data)
                file.flush()
                os.fsync(file.fileno())
            patient(os.replace, new, there)   # by name, but the folder is held. A link that is there by now is replaced itself, not what it leads to
        finally:
            try: patient(os.remove, new)
            except FileNotFoundError: pass
            except OSError: raise Refused(f'The file could not be finished, and a part of it is still in the folder you chose: “{os.path.basename(new)}”. Another program is using it. Wait a moment, delete it and try again.') from None
