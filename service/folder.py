"""The Secure Folder: what a person lets DENBOX keep for forms and purchases (docs/SECURE_FOLDER.md). It is off until they switch it on.

In it are details for forms (name, address, phone), references to a way of paying that a provider has issued (a nickname, the brand and the last four digits), and receipts without private details. Never in it:
card numbers, security codes, PINs, passwords, one-time codes, or anything that could be used to pay by itself. One file, encrypted and signed as a whole (AES-256-GCM, from the library `cryptography`), with a
key that is made at random and lies in the key store of the system under a name of its own. It opens after Touch ID or the password of the computer and closes by itself. Without the key store it stays closed:
there is no copy in plain text to fall back on. AI models, chats, searches, exports and backups get nothing from it; a form shows a detail in its draft, where the person sees it."""
import base64, contextlib, json, os, pathlib, re, secrets, tempfile, threading, time

OPEN = 300        # seconds without use until it closes
MARK = b'DENBOX Secure Folder 1'
METHODS, RECEIPTS = 20, 500
GAP = r'[ \t\u00a0\u2007\u2009\u202f.·\u2010-\u2015-]{0,3}'
DIGITS = re.compile(r'(?<!\w)\d(?:%s\d){12,}' % GAP)   # a row of digits as people write it. A card number can be a part of it, with a date or a code beside it
BRANDS = re.compile(r'4(?:\d{12}|\d{15}|\d{18})|(?:5[1-5]\d\d|222[1-9]|22[3-9]\d|2[3-6]\d\d|27[01]\d|2720)\d{12}|3[47]\d{13}|3(?:0[0-5]|[68]\d)\d{11}|35\d{14}|(?:6\d{3}|5[06-9]\d\d)\d{8,15}')   # how the numbers of the card companies begin, and how long they are


class Closed(Exception):
    """Not opened, or not usable. The words are for the person."""


class Damaged(Closed): pass


def luhn(digits):
    s = [int(c) for c in digits][::-1]
    return sum(s[::2]) + sum(sum(divmod(2 * d, 10)) for d in s[1::2]) and (sum(s[::2]) + sum(sum(divmod(2 * d, 10)) for d in s[1::2])) % 10 == 0


def card(text):
    """Whether a card number stands in a text."""
    return bool(cards(str(text)))


def cards(text):
    """[(from, to)] of the card numbers in a text: as long as those of the card companies, with a beginning of theirs, and passing their check. They begin and end where a group of digits does."""
    out = []
    for m in DIGITS.finditer(text):
        at = [n for n in range(m.start(), m.end()) if text[n].isdigit()]; edge = lambda n: not 0 <= n < len(text) or not text[n].isalnum()
        starts, ends = [i for i, n in enumerate(at) if edge(n - 1)], [i for i, n in enumerate(at) if edge(n + 1)]; past = -1
        for a in starts:
            if a <= past: continue
            for b in reversed([b for b in ends if 12 <= b - a <= 18]):
                part = text[at[a]:at[b] + 1]; d = re.sub(r'\D', '', part)
                if BRANDS.fullmatch(d) and luhn(d) and part.count('.') != 1 and not ('.' not in part and re.search(r'\d[.,]$', text[:at[a]])): out.append((at[a], at[b] + 1)); past = b; break   # one point is a decimal number
    return out


AFTER = re.compile(r'[\s,;]*(?:(?:exp(?:iry|ires|iration)?(?: date)?|valid (?:thru|until)|gültig bis)\W{0,3})?(?:0[1-9]|1[0-2])\s?[/-]\s?(?:20)?\d\d\b(?:[\s,;]+\d{3,4}\b(?![\w./-]))?|[ ,;]+\d{3,4}\b(?![\w./-]|\s*[^\W\d_])', re.I)   # what people write behind a card number: until when, and its code
SECRET = re.compile(r"\b(?:cvv2?|cvc2?|csc|security code|card code|pin|(?:one[- ]time|verification|login|sms|2fa|authentication) (?:pass)?code|one[- ]time password|otp|recovery code|prüf(?:nummer|ziffer)|geheimzahl)\b(?:\s+(?:code|number|nummer))?\s*(?:is|ist|was|lautet)?\s*[:=#]?\s*[\"“'„]?\d(?:[ -]?\d){2,7}\b(?![.,]\d)|\b(?:password|passcode|passphrase|recovery (?:phrase|key)|seed phrase|passwort|kennwort)\b\s*(?:(?:is|ist)?\s*(?::|=)\s*\S{4,}|(?:is|ist)?\s*[\"“„](?=[^\"”“\n]*[\d!#$%&*_])[^\"”“\n]{4,}[\"”“]?|(?:is|ist)\s+(?=\S*[\d!#$%&*_])\S{4,})", re.I)


def out(text):
    """A message before it is stored anywhere: without card numbers, security codes and PINs. Returns (text, what was left out). Passwords count only outside code, where they are not an example."""
    left = []
    parts = re.split(r'(```.*?(?:```|\Z)|`[^`\n]+`)', str(text), flags=re.S)
    for n, p in enumerate(parts):
        for a, b in reversed(cards(p)): more = AFTER.match(p, b); p = p[:a] + '[card number left out]' + p[more.end() if more else b:]; left.append('a card number')
        if n % 2 == 0: p = SECRET.sub(lambda m: (left.append('a code or password'), re.match(r"[a-zü0-9-]+(?: (?:time |time-)?(?:pass)?(?:code|number|phrase|key|password|nummer)\b)*", m[0], re.I)[0] + ' [left out]')[1], p)
        parts[n] = p
    return ''.join(parts), list(dict.fromkeys(left))


def leftout(what): return 'I left out what looks like %s. DENBOX does not keep it or show it to a model. Type it only on the page it is for.' % ' and '.join(what)


ASKED = re.compile(r"(?:please |bitte )?(?:(close|lock|shut|schließ\w*)|open|show(?: me)?|where is|switch on|turn on|set up|öffne|zeig\w*)\b(?: (?:my|the|me|meinen|den|mir))* (?:secure folder|sicheren ordner)(?: please)?[.!?]?", re.I)


def person(reason, ended=False):
    """Touch ID, a watch or the password of the Mac, in the panel of macOS. True only after macOS says so. ended: for the test, a request that is over before it shows anything."""
    import objc
    if os.environ.get('DENBOX_NO_KEYCHAIN') and not ended: raise Closed('Not in a test.')
    names = {}; objc.loadBundle('LocalAuthentication', names, bundle_path='/System/Library/Frameworks/LocalAuthentication.framework', scan_classes=False)
    objc.registerMetaDataForSelector(b'LAContext', b'evaluatePolicy:localizedReason:reply:', dict(arguments={4: dict(callable=dict(retval=dict(type=b'v'), arguments={0: dict(type=b'^v'), 1: dict(type=b'Z'), 2: dict(type=b'@')}))}))
    c, said, done = objc.lookUpClass('LAContext').alloc().init(), [False], threading.Event()
    if ended: c.invalidate()

    def reply(ok, why): said[0] = bool(ok); done.set()   # macOS expects nothing back; a value here would end the app
    c.evaluatePolicy_localizedReason_reply_(2, reason, reply)   # 2: fingerprint, watch or password
    if not done.wait(120): c.invalidate(); return False
    return said[0]


def private(text): return 'card' if card(text) else 'code' if SECRET.search(str(text)) else ''


def clean(text):
    """A line of a receipt without addresses of people, long numbers and phone numbers. A reference with letters stays."""
    t = re.sub(r'[^\s@<>]+@[^\s@<>]+', '[email]', ' '.join(str(text).split()))
    return re.sub(r'(?<![\w-])\+?\d[\d ()-]{8,}\d(?![\w-])', '[number]', t)[:240]


class Folder:
    """at: the folder of the file. keys: get(), set(text), delete() of the key store; each may raise. here(reason): whether the person of this computer has just shown that it is them."""
    def __init__(self, at, keys, here, clock=time.monotonic, now=time.time, seconds=OPEN):
        self.at, self.keys, self.here, self.clock, self.now, self.seconds = pathlib.Path(at), keys, here, clock, now, seconds
        self.file, self.lock, self.held = self.at / 'folder.sealed', threading.RLock(), None   # held: (key, until)

    exists = property(lambda s: s.file.is_file())
    opened = property(lambda s: bool(s.held and s.clock() < s.held[1]))

    # ---- the file
    def _aes(self, key):
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM   # loaded only when the folder is used
        return AESGCM(key)

    def _read(self, key):
        try:
            v = json.loads(self.file.read_text()); assert v['v'] == 1
            data = json.loads(self._aes(key).decrypt(base64.b64decode(v['nonce'], validate=True), base64.b64decode(v['data'], validate=True), MARK)); assert isinstance(data, dict)
        except FileNotFoundError: raise Closed('The Secure Folder is switched off.')
        except Exception: raise Damaged('The Secure Folder cannot be read: its file is damaged, or its key belongs to another computer. Nothing in it was changed.')
        return dict(dict(details={}, methods=[], receipts=[]), **data)

    def _write(self, key, data):
        nonce = secrets.token_bytes(12)   # a new one each time: the same must never be used twice with one key
        sealed = json.dumps(dict(v=1, nonce=base64.b64encode(nonce).decode(), data=base64.b64encode(self._aes(key).encrypt(nonce, json.dumps(data, ensure_ascii=False).encode(), MARK)).decode()))
        self.at.mkdir(mode=0o700, parents=True, exist_ok=True); fd, name = tempfile.mkstemp(dir=self.at, prefix='.new-')
        try:
            with open(fd, 'w') as f: f.write(sealed); f.flush(); os.fsync(f.fileno())
            os.chmod(name, 0o600); os.replace(name, self.file)
        except BaseException:
            with contextlib.suppress(OSError): os.unlink(name)
            raise

    def _key(self):
        try: k = self.keys.get()
        except Exception: raise Closed('The key store of this computer did not answer, so the Secure Folder stays closed.')
        if not k: raise Closed('The key of the Secure Folder is not in the key store of this computer any more. What is in it cannot be opened. You can remove it and begin a new one.')
        try: raw = base64.b64decode(k, validate=True); assert len(raw) == 32; return raw
        except Exception: raise Closed('The key of the Secure Folder is damaged.')

    # ---- open and closed
    def on(self):
        """Switched on by the person: an empty one, with a new key."""
        with self.lock:
            if self.exists: return self.open()
            key = secrets.token_bytes(32)
            try: self.keys.set(base64.b64encode(key).decode())
            except Exception: raise Closed('The key could not be kept in the key store of this computer, so the Secure Folder was not switched on.')
            self._write(key, dict(details={}, methods=[], receipts=[])); self.held = (key, self.clock() + self.seconds)

    def open(self, reason='open your Secure Folder'):
        with self.lock:
            if self.opened: self.held = (self.held[0], self.clock() + self.seconds); return
            self.held = None
            if not self.exists: raise Closed('The Secure Folder is switched off.')
        if not self.here(reason): raise Closed('The Secure Folder stays closed.')   # outside the lock: the person may take their time
        with self.lock: key = self._key(); self._read(key); self.held = (key, self.clock() + self.seconds)

    def close(self):
        with self.lock: self.held = None

    def _data(self):
        if not self.opened: self.held = None; raise Closed('The Secure Folder is closed.')
        self.held = (self.held[0], self.clock() + self.seconds); return self._read(self.held[0])

    # ---- what is in it
    def view(self):
        """For Preferences, while it is open."""
        with self.lock: return self._data()

    def details(self):
        with self.lock: return dict(self._data()['details'])

    def keep(self, values, names):
        """Details for forms, by their names in webforms.py. An empty one is forgotten."""
        with self.lock:
            v = self._data()
            for k, t in values.items():
                t = ' '.join(str(t).split())[:200]
                if k not in names or private(t): raise Closed('That does not belong into the Secure Folder: DENBOX keeps no card numbers, codes or passwords.')
                v['details'].pop(k, None)
                if t: v['details'][k] = t
            self._write(self.held[0], v); return dict(v['details'])

    def method(self, provider, handle, nickname, brand, last4):
        """A way to pay that the provider has issued a reference for. The reference is no permission to pay: every purchase is asked about."""
        if not re.fullmatch(r'\d{4}', last4) or private(handle) or private(nickname) or not re.fullmatch(r'[\w:.-]{4,120}', handle): raise Closed('That is no reference that can be kept.')
        with self.lock:
            v = self._data(); v['methods'] = [m for m in v['methods'] if (m['provider'], m['handle']) != (provider, handle)] + [dict(id=secrets.token_hex(6), provider=provider, handle=handle, nickname=' '.join(nickname.split())[:40], brand=brand[:20], last4=last4, at=self.now())]
            if len(v['methods']) > METHODS: raise Closed('The Secure Folder holds %d ways to pay already.' % METHODS)
            self._write(self.held[0], v); return self.shown(v['methods'][-1])

    @staticmethod
    def shown(m): return dict(id=m['id'], text='%s, %s ending in %s' % (m['nickname'] or m['provider'], m['brand'], m['last4']))   # all that a page or an answer gets

    def receipt(self, host, line, number='', total=''):
        with self.lock:
            v = self._data(); r = dict(id=secrets.token_hex(6), host=clean(host)[:120], line=clean(line), number=clean(number)[:40], total=clean(total)[:40], at=self.now())
            if not any((x['host'], x['number'], x['line']) == (r['host'], r['number'], r['line']) for x in v['receipts']): v['receipts'] = (v['receipts'] + [r])[-RECEIPTS:]; self._write(self.held[0], v)
            return r

    def forget(self, kind, which):
        with self.lock:
            v = self._data()
            if kind == 'details': v['details'].pop(which, None)
            elif kind in ('methods', 'receipts'): v[kind] = [x for x in v[kind] if x['id'] != which]
            else: raise Closed('There is no such thing.')
            self._write(self.held[0], v)

    def wipe(self):
        """Removes the file and its key. Works also when neither can be opened any more. What a provider or a shop has stays there."""
        with self.lock:
            self.held = None
            try: self.keys.delete(); left = False
            except Exception: left = True   # without the file the key opens nothing
            with contextlib.suppress(FileNotFoundError): self.file.unlink()
            for f in self.at.glob('.new-*') if self.at.is_dir() else (): f.unlink(missing_ok=True)
            with contextlib.suppress(OSError): self.at.rmdir()
            return dict(left=left)
