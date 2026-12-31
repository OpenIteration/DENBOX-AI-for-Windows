"""A registry for tests of service/tabwin.py. The real one of Windows is never written to outside a key of these tests: what the app calls HKEY_CURRENT_USER is a key with a name of its own, which is
removed at the end. On another system it is a made-up one in memory. `HKEY_LOCAL_MACHINE` is a second key in there, so that no browser of this PC is found."""
import contextlib, sys, types, uuid


class Memory:
    """The few functions of winreg that the app uses, with their errors."""
    REG_SZ, REG_EXPAND_SZ, REG_DWORD, KEY_WRITE, KEY_READ = 1, 2, 4, 0x20006, 0x20019
    def __init__(self): self.keys = {'': {}}
    def _at(self, root, key): return '\\'.join(k for k in (root if isinstance(root, str) else root.at, key.casefold()) if k)
    @contextlib.contextmanager
    def _open(self, at): yield types.SimpleNamespace(at=at)
    def CreateKeyEx(self, root, key, reserved=0, access=0):
        at = self._at(root, key); parts = at.split('\\')
        for n in range(1, len(parts) + 1): self.keys.setdefault('\\'.join(parts[:n]), {})
        return self._open(at)
    def OpenKey(self, root, key, reserved=0, access=0):
        if (at := self._at(root, key)) not in self.keys: raise FileNotFoundError(2, 'no such key')
        return self._open(at)
    def QueryValueEx(self, key, name):
        if name not in self.keys[key.at]: raise FileNotFoundError(2, 'no such value')
        return self.keys[key.at][name]
    def SetValueEx(self, key, name, reserved, kind, value): self.keys[key.at][name] = (value, kind)
    def DeleteKey(self, root, key):
        at = self._at(root, key)
        if at not in self.keys: raise FileNotFoundError(2, 'no such key')
        if any(k.startswith(at + '\\') for k in self.keys): raise PermissionError(5, 'it has keys')
        del self.keys[at]


@contextlib.contextmanager
def made():
    """winreg with two roots of its own."""
    if sys.platform != 'win32':
        reg = Memory(); reg.HKEY_CURRENT_USER, reg.HKEY_LOCAL_MACHINE = 'user', 'machine'; yield reg; return
    import winreg
    top = r'Software\DENBOX AI test ' + str(uuid.uuid4()); keys = [winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, top + '\\' + n, 0, winreg.KEY_ALL_ACCESS) for n in ('user', 'machine')]
    try: yield types.SimpleNamespace(**{n: getattr(winreg, n) for n in dir(winreg) if not n.startswith('_')} | dict(HKEY_CURRENT_USER=keys[0], HKEY_LOCAL_MACHINE=keys[1]))
    finally:
        for k in keys: k.Close()
        gone(winreg, winreg.HKEY_CURRENT_USER, top)


def gone(reg, root, key):
    with reg.OpenKey(root, key, 0, reg.KEY_ALL_ACCESS) as k:
        while True:
            try: name = reg.EnumKey(k, 0)
            except OSError: break
            gone(reg, k, name)
    reg.DeleteKey(root, key)


def told(reg, root, key, value, name='', kind=None):
    """Writes a value as another program would."""
    with reg.CreateKeyEx(root, key, 0, reg.KEY_WRITE) as k: reg.SetValueEx(k, name, 0, kind or reg.REG_SZ, value)


def read(reg, root, key, name=''):
    try:
        with reg.OpenKey(root, key) as k: return reg.QueryValueEx(k, name)[0]
    except FileNotFoundError: return None
