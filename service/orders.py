"""Whether an ordinary message wants something done in a window of another program: “Multiply 24 by 7 in Calculator”. Words only, with the names of the programs that have a window; no model is asked
and nothing in a window is read. The words are those of the Mac app (skydive.py there); the names come from Windows."""
import ctypes, pathlib, re

import intent

USUAL = ('Calculator', 'Notepad', 'Paint', 'WordPad', 'Word', 'Excel', 'PowerPoint', 'Outlook', 'OneNote', 'Clock', 'Photos', 'Sticky Notes')   # these are meant also while they are closed: the panel says then that no window of it is open


VERB = r'(?:press|click|tap|type|write|put|enter|insert|paste|fill|calculate|compute|work out|multiply|add|subtract|divide|choose|select|pick|tick|untick|check|uncheck|turn|switch|set|move|drag|scroll|clear|undo|redo|search|find|sort|rename|make|create|start|play|pause|zoom|replace|copy)'
HANDS = r'(?:press|click|tap|type|enter|insert|paste|calculate|compute|work out|multiply|add \W*[\d_]|subtract|divide|tick|untick|uncheck|turn|switch|scroll|undo|redo|pause|zoom|replace|(?:write|put|search for) _)'   # work of the hands, or with the very words in quotation marks: nothing that an answer in the chat could be
POLITE = r'\W*(?:(?:hey|ok|okay|please|now|denbox|den box|can you|could you|would you|will you|i want you to|i need you to)[\s,]+)*'
AT = r'(?:in|into|on|using|with)\s+(?:the\s+|my\s+)?'
PLAIN = {'books', 'calendar', 'chess', 'clock', 'contacts', 'files', 'freeform', 'home', 'mail', 'maps', 'messages', 'music', 'news', 'notes', 'numbers', 'pages', 'phone', 'photos', 'podcasts', 'preview', 'reminders', 'shortcuts', 'stocks', 'tips', 'weather', 'word', 'access', 'excel', 'outlook', 'paint', 'project', 'publisher', 'settings', 'teams'}


def orders(text):
    """Whether a sentence begins as an order does. Only then is it worth asking which apps there are."""
    return 5 < len(text) <= 1000 and bool(re.match(POLITE + r'(?:%s|open|use|go to|in|on|using|what(?: is|’s|\'s)|how much is)\b' % VERB, text, re.I) and re.search(r'(?i)\b(?:in|into|on|using|with|open|use|go to)\s', text))


def certain(text):
    """Whether an order (see below) begins with the app, or with work that is done in one: then nobody has to ask whether it was meant so."""
    if intent.sign(text): return False   # a “not” anywhere in it: then somebody asks
    text = re.sub(r'[“"][^“”"]*[”"]', '_', text)
    return bool(re.match(POLITE + r'(?:%s|open\b|use\b|go to\b|in\b|on\b|using\b|what\b|how much\b)' % HANDS, text, re.I))


def order(text, names):
    """The app, out of `names`, that a sentence wants something done in: “Multiply 24 by 7 in Calculator”, “Open Notes and write “Hi””, “In TextEdit, type Hello”. None for everything else, which stays a message. Words only: no
    model is asked, so an ordinary message costs nothing. An app whose name is a usual word has to be written with its capital. What is done then is the plan of a model and a yes of the person."""
    text = ' '.join(text.split())
    if not orders(text): return None
    bare = re.sub(r'[“"][^“”"]*[”"]', lambda m: '_' * len(m[0]), text)   # a name in quotation marks is something to write
    for name in sorted({n for n in names if n.strip()}, key=len, reverse=True):
        n = r'(?-i:%s)' % re.escape(name) if name.casefold() in PLAIN else re.escape(name)
        n += r'(?:\s+(?:app|window))?'
        if (re.match(POLITE + VERB + r'\b.*\S\s+' + AT + n + r'(?:[\s,]+(?:please|now|for me|thanks))*\W*$', bare, re.I) or re.match(POLITE + r'(?:what(?: is|’s|\'s)|how much is)\s[^?]*\d[^?]*\s' + AT + n + r'\W*$', bare, re.I)
            or re.match(POLITE + r'(?:open|use|go to)\s+(?:the\s+|my\s+)?' + n + r'(?:\s*,\s*(?:and\s+|then\s+)*|\s+(?:and\s+then|and|then|to)\s+)' + VERB + r'\b\s*\S', bare, re.I)
            or re.match(POLITE + AT + n + r'\s*,?\s*' + VERB + r'\b\s*\S', bare, re.I)): return name
    return None


def names():
    """The programs that have a window now, by the last part of its title (“Letter.txt - Notepad”) and by their file. Nothing but titles is read, only for a sentence that begins as an order, and nothing is kept."""
    found = set(USUAL)
    if not hasattr(ctypes, 'windll'): return found
    from ctypes import wintypes as w
    user, kernel = ctypes.WinDLL('user32'), ctypes.WinDLL('kernel32')
    kernel.OpenProcess.restype, kernel.OpenProcess.argtypes = w.HANDLE, (w.DWORD, w.BOOL, w.DWORD)
    kernel.CloseHandle.argtypes = (w.HANDLE,)
    kernel.QueryFullProcessImageNameW.argtypes = (w.HANDLE, w.DWORD, w.LPWSTR, ctypes.POINTER(w.DWORD))
    user.GetWindowTextW.argtypes, user.IsWindowVisible.argtypes, user.GetWindowThreadProcessId.argtypes = (w.HWND, w.LPWSTR, ctypes.c_int), (w.HWND,), (w.HWND, ctypes.POINTER(w.DWORD))
    kind = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)

    def each(hwnd, _):
        text = ctypes.create_unicode_buffer(300)
        if len(found) > 300 or not user.IsWindowVisible(hwnd) or not user.GetWindowTextW(hwnd, text, 300): return True
        found.add(re.split(r'\s[-\u2013\u2014]\s', text.value)[-1].strip()[:60])
        pid = w.DWORD(); user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        p = kernel.OpenProcess(0x1000, False, pid.value)   # only its file name may be asked with this
        if p:
            size, path = w.DWORD(1024), ctypes.create_unicode_buffer(1024)
            if kernel.QueryFullProcessImageNameW(p, 0, path, ctypes.byref(size)): found.add(pathlib.PureWindowsPath(path.value).stem)
            kernel.CloseHandle(p)
        return True
    user.EnumWindows.argtypes = (kind, w.LPARAM); user.EnumWindows(kind(each), 0)
    return {n for n in found if len(n) > 2}


def refused(text):
    """Whether the words say that something is not to be done, or leave open what a “not” in them covers."""
    return intent.refusal(text) in ('no', 'open')


def meant(text):
    """The program that the message wants something done in, or None."""
    return order(text, names()) if orders(' '.join(text.split())) and not refused(text) else None
