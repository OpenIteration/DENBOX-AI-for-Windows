"""Keys and passwords in the Windows Credential Manager: encrypted by Windows for this person on this PC, and never in the app's own files.
The same three calls as Vault in the Mac app's extend.py. Other programs of the same person can read them, too; Windows has no wall there."""
import ctypes
from ctypes import wintypes as w

GENERIC, THIS_PC, NOT_FOUND, LONGEST = 1, 2, 1168, 2560   # LONGEST: bytes that Windows takes for one entry


class Trouble(Exception):
    """Something the person can read. It never holds the secret."""


class Entry(ctypes.Structure):
    _fields_ = [('flags', w.DWORD), ('type', w.DWORD), ('target', w.LPWSTR), ('comment', w.LPWSTR), ('written', w.FILETIME), ('size', w.DWORD),
                ('blob', ctypes.c_void_p), ('persist', w.DWORD), ('count', w.DWORD), ('attributes', ctypes.c_void_p), ('alias', w.LPWSTR), ('user', w.LPWSTR)]


class Vault:
    def __init__(self, name='DENBOX AI connection'):   # another name for tests
        if not hasattr(ctypes, 'WinDLL'): raise Trouble('Passwords and keys can be kept on Windows only.')
        self.name, self.lib = name, ctypes.WinDLL('advapi32', use_last_error=True)
        self.lib.CredReadW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, ctypes.POINTER(ctypes.POINTER(Entry))]
        self.lib.CredWriteW.argtypes = [ctypes.POINTER(Entry), w.DWORD]
        self.lib.CredDeleteW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD]
        self.lib.CredFree.argtypes, self.lib.CredFree.restype = [ctypes.c_void_p], None

    def done(self, ok, what):
        """False when there is no such entry."""
        code = 0 if ok else ctypes.get_last_error()
        if code not in (0, NOT_FOUND): raise Trouble(f'Windows did not {what} the saved password ({code}).')
        return not code

    def get(self, account):
        found = ctypes.POINTER(Entry)()
        if not self.done(self.lib.CredReadW(f'{self.name}/{account}', GENERIC, 0, ctypes.byref(found)), 'open'): return None
        try: return ctypes.string_at(found.contents.blob, found.contents.size).decode() if found.contents.size else ''
        finally: self.lib.CredFree(found)

    def put(self, account, text):
        raw = text.encode()
        if len(raw) > LONGEST: raise Trouble('This password or key is too long for Windows to keep.')
        blob = ctypes.create_string_buffer(raw, max(len(raw), 1))
        entry = Entry(type=GENERIC, target=f'{self.name}/{account}', size=len(raw), blob=ctypes.addressof(blob), persist=THIS_PC, user=account)
        ok = self.lib.CredWriteW(ctypes.byref(entry), 0)
        if not self.done(ok, 'keep'): raise Trouble('Windows did not keep the password.')

    def drop(self, account): self.done(self.lib.CredDeleteW(f'{self.name}/{account}', GENERIC, 0), 'remove')
