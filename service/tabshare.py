"""One tab of the person's own browser, shared with DENBOX AI for one task (docs/TAB_SHARING.md). Shared by all systems: only how a connection is made differs (Unix below; a pipe on Windows).

The person presses the button of the extension on the tab, sees the site, what it is for and what DENBOX AI may do there, and presses Share this tab. That gives a grant: this tab, this
site, the account the page shows then, this task, for 30 minutes at most. Before each step the browser and this module both look whether all of that still holds. What comes from the
browser is data: nothing in it can widen a grant, start one, or tell DENBOX AI what to do.

It is a wall against web pages, other extensions and other people of this computer. It is none against another program of the same person, which could read their browser anyway."""
import contextlib, hashlib, hmac, json, os, pathlib, re, runpy, secrets, shutil, struct, tempfile, threading, time, types, urllib.parse

P = pathlib.Path
HERE = P(__file__).resolve().parent
_of = lambda name: runpy.run_path(str(HERE / name))
NAME = 'local.denbox.tab'
EXTENSION = 'olgmaoahgoiaikpbdfemgaojonmdcnjj'   # what the key in extension/manifest.json makes: letters a to p for the first 16 bytes of its SHA-256
ORIGIN = 'chrome-extension://%s/' % EXTENSION
VERSION = 1
MOST = 1024 * 1024    # bytes of one message
MINUTES, ASKED, LONGEST = 30, 600, 3600   # a grant lasts 30 minutes at most. A question waits 10 after somebody last looked whether it was answered: as long as the chat shows it, but no more than an hour
LATE = 'No tab was shared for a while, so I do not ask for one any more. Write to me again when you are ready.'
ANSWER, GREETING = 45, 5   # seconds for an answer of the browser, and for the first words of a connection
MANY = 6              # connections at the same time: a browser needs one
ACCESS = dict(read='read this tab', open='read this tab and open pages of its site in it', fill='read this tab and open pages of its site in it, and press buttons and fill in fields, each after a question')
ENDED = dict(stopped='You stopped sharing the tab.', closed='The shared tab was closed.', elsewhere='The shared tab went to another site, so it is not shared any more.', over='The time for the shared tab is over.',
             browser='The browser was closed, or its connection to DENBOX AI ended, so no tab is shared any more.', app='DENBOX AI ended the sharing.', replaced='Another tab is shared instead.', lost='The page could not be loaded, or the shop sent the tab on to another site, so the tab is not shared any more. When the shop works again, share the tab once more.', taken='You took back that this browser can share a tab, so its tab is not shared any more.')
SUSPENDED = dict(other='The page shows another account than when you shared it, so I do not read it.', out='You are signed out on the shared page now, so I do not read it.',
                 unsure='This page shows no name, and I cannot tell any more which account the shared page belongs to, so I do not read it.', new='Somebody may have signed in on the shared page after you had shared it, and I cannot tell whether that is the account you meant, so I do not read it.')
AGAIN = ' Go back to that account, or share the tab again.'
def again(why): return SUSPENDED[why] + (' If it is, share the tab again.' if why == 'new' else ' Go back to a page that shows the name, or share the tab again.' if why == 'unsure' else AGAIN)
PRIVATE = dict(password='The shared page asks for a password now.', field='You are in a private field of the shared page now.', card='The shared page asks for a card, a code or another private detail now.', payment='The shared page shows a payment form now.', frame='You are in a part of the shared page that belongs to another site now.')
HUSH = ' I do not look at it. Tell me when you are done there.'
UNNAMED = 'I cannot tell which account this is.'
PAYS = 'That button pays, orders or signs up for something. Only you press it, in your browser.'
ONWARD = 'By everything the page shows, this opens the checkout page and does not pay.'
STAYS = 'I could not make sure that this button only opens the next page, so only you press it, in your browser.'
LEFT = 'In your browser I press only what I know to be harmless, such as “Add to cart”, “Search” or “Next page”. I do not know that of this one, so only you press it.'


ONLY = dict(read='You shared the tab only for reading, so I do not press or type anything there.', open='You shared the tab only for reading and opening pages, so I do not press or type anything there.')
LOOKING = ('open', 'back', 'read', 'describe', 'form')   # what a tab may be asked for that is shared for opening pages


class Refused(Exception):
    """Not done, in words for the person. code: ended, suspended, private, none, task, no, slow, failed. sent: a step had gone to the browser, so it may have happened all the same.
    fault: what is wrong with a tab that is suspended or has ended, a word of SUSPENDED or ENDED."""
    fault = ''
    def __init__(self, says, code='failed', sent=False): super().__init__(says); self.code, self.sent = code, sent


class Cut(Exception): """The connection is over, or what came is no message."""


# ---------- messages: four bytes with the length, as the processor writes numbers, then UTF-8 JSON
def _once(pairs):
    v = dict(pairs)
    if len(v) != len(pairs): raise ValueError('a name is there twice')
    return v


def _no(c): raise ValueError(c)


def exactly(conn, n):
    out = bytearray()
    while len(out) < n:
        try: part = conn.recv(min(n - len(out), 65536))
        except (OSError, ValueError): raise Cut('gone')
        if not part: raise Cut('gone')
        out += part
    return bytes(out)


def receive(conn):
    n = struct.unpack('=I', exactly(conn, 4))[0]
    if not 0 < n <= MOST: raise Cut('too long' if n else 'empty')
    try: v = json.loads(exactly(conn, n).decode('utf-8'), object_pairs_hook=_once, parse_constant=_no)
    except (ValueError, RecursionError): raise Cut('no message')
    if not isinstance(v, dict): raise Cut('no message')
    return v


def frame(v):
    data = json.dumps(v, ensure_ascii=True, separators=(',', ':')).encode()
    if len(data) > MOST: raise Refused('That is too much for one message to the browser.')
    return struct.pack('=I', len(data)) + data


# ---------- who is there
def seal(word, who, a, b): return hmac.new(word, b'denbox-tab-1 %s\n' % who + a + b, hashlib.sha256).digest()


def greet(conn, word):
    """The small program shows that it knows the secret, and then so does the app. A new random number of each side makes an answer that was heard before worthless."""
    a = secrets.token_bytes(32); conn.sendall(a); got = exactly(conn, 64); b = got[:32]
    if not hmac.compare_digest(got[32:], seal(word, b'host', a, b)): raise Cut('stranger')
    conn.sendall(seal(word, b'app', a, b))


def word(folder):
    """A new secret for this start of the app, in a file that only this person can read."""
    folder = P(folder); folder.mkdir(mode=0o700, parents=True, exist_ok=True); os.chmod(folder, 0o700); w = secrets.token_bytes(32); fd, name = tempfile.mkstemp(dir=folder, prefix='.new-')   # 0600 from the start
    try:
        with open(fd, 'wb') as f: f.write(w); f.flush(); os.fsync(f.fileno())
        os.replace(name, folder / 'word')
    except BaseException:
        with contextlib.suppress(OSError): os.unlink(name)
        raise
    return w


class Unix:
    """Where the small program knocks on macOS: a socket in the data folder of the app. For Windows there is one like it with a named pipe: open(), accept() -> a connection with recv, sendall, settimeout, close,
    or None when it was closed; other(connection) -> '' or why not; close()."""
    def __init__(self, folder, me=None): self.at, self.me, self.server, self.wake = P(folder) / 'door', me, None, None

    def open(self):
        import socket
        if len(os.fsencode(str(self.at))) > 100: raise Refused('The data folder of DENBOX AI has too long a name to share a tab.')
        if self.at.is_symlink() or self.at.exists(): self.at.unlink()
        s = socket.socket(socket.AF_UNIX)
        try: s.bind(str(self.at)); os.chmod(self.at, 0o600); s.listen(4)
        except BaseException: s.close(); raise
        self.server, self.wake = s, os.pipe()

    def accept(self):
        import select
        while self.server:
            try:
                ready, _, _ = select.select([self.server, self.wake[0]], [], [])
                if self.wake[0] in ready: break
                return self.server.accept()[0]
            except InterruptedError: continue
            except (OSError, ValueError): break
        s, w, self.server, self.wake = self.server, self.wake, None, None
        if s: s.close()
        for fd in w or (): os.close(fd)

    def other(self, conn):
        """The user at the other end, as macOS says it (LOCAL_PEERCRED)."""
        try: version, uid = struct.unpack('=II', conn.getsockopt(0, 1, 76)[:8])
        except (OSError, struct.error): return 'The other end is not known.'
        return '' if version == 0 and uid == (os.getuid() if self.me is None else self.me) else 'Another user of this Mac.'

    def close(self):
        with contextlib.suppress(OSError, TypeError): os.write(self.wake[1], b'x')
        with contextlib.suppress(OSError): self.at.unlink()


class Link:
    """One connection with a browser, after both have shown who they are. Messages have rising numbers each way; one with an old number is not looked at."""
    def __init__(self, conn): self.conn, self.lock, self.said, self.heard, self.ready, self.browser = conn, threading.Lock(), 0, 0, False, ''   # browser: chrome or edge, as the extension says it, or '' for an extension that does not say it yet

    def send(self, **v):
        with self.lock:
            self.said += 1
            try: self.conn.sendall(frame(dict(v, n=self.said)))
            except OSError: raise Cut('gone')
            return self.said

    def fresh(self, v):
        n = v.get('n')
        if type(n) is not int or not self.heard < n < 2**53: return False
        self.heard = n; return True

    def close(self):
        """Ends it at once, also for the thread that reads there."""
        with contextlib.suppress(OSError, AttributeError): self.conn.shutdown(2)
        with contextlib.suppress(OSError): self.conn.close()


class Door:
    """Lets the small program of the browser in. listener: Unix, or that of another system. folder: where the secret of this start is written."""
    def __init__(self, listener, folder): self.listener, self.folder, self.word, self.open_, self.lock, self.on = listener, folder, None, set(), threading.Lock(), False

    def open(self, tabs):
        if self.on: return
        self.word = word(self.folder); self.listener.open(); self.on = True
        threading.Thread(target=self._wait, args=(tabs,), daemon=True, name='tab door').start()

    def _wait(self, tabs):
        while conn := self.listener.accept():
            with self.lock: full = len(self.open_) >= MANY or not self.on; full or self.open_.add(conn)
            if full: conn.close()
            else: threading.Thread(target=self._serve, args=(tabs, conn), daemon=True, name='tab link').start()

    def _serve(self, tabs, conn):
        link = None
        try:
            if self.listener.other(conn): return
            conn.settimeout(GREETING); greet(conn, self.word); v = receive(conn); conn.settimeout(None); link = Link(conn)
            if v.get('op') != 'hello' or not link.fresh(v): return
            if v.get('v') != VERSION: link.send(op='update'); return
            link.browser = v['browser'] if v.get('browser') in BROWSERS else ''
            if not tabs.may(link.browser): link.send(op='off'); return
            tabs.joined(link)
            if not tabs.may(link.browser): return   # it was taken back in just that moment
            while True: tabs.heard(link, receive(conn))
        except (Cut, OSError, Refused): pass
        finally:
            with contextlib.suppress(OSError): conn.close()
            with self.lock: self.open_.discard(conn)
            if link: tabs.left(link)

    def close(self):
        self.on = False; self.listener.close()
        with self.lock: them = list(self.open_)
        for c in them:   # shutdown wakes the thread that reads there
            with contextlib.suppress(OSError, AttributeError): c.shutdown(2)
            with contextlib.suppress(OSError): c.close()
        with contextlib.suppress(OSError): (P(self.folder) / 'word').unlink()   # nobody can answer for a DENBOX AI that is closed


# ---------- which account
def marks(v):
    """The sums that stand for the account, checked. They say only whether it is the same one."""
    if not isinstance(v, dict) or v.get('state') not in ('named', 'in', 'out', 'unknown'): return None
    got = {k: v[k] for k in ('name', 'mail') if isinstance(v.get(k), str) and re.fullmatch('[0-9a-f]{32}', v[k])}
    if len(got) != sum(k in v for k in ('name', 'mail')) or bool(got) != (v['state'] == 'named'): return None
    return dict(got, state=v['state'])


def differs(was, now):
    """'' if the page still shows the account the tab was shared with, else other, out or unsure. extension/tab.js has the same rule."""
    if was['state'] == 'named':
        both = [k for k in ('mail', 'name') if k in was and k in now]
        return 'other' if any(was[k] != now[k] for k in both) else '' if both else 'out' if now['state'] == 'out' else 'unsure'
    if was['state'] == 'out': return 'other' if now['state'] in ('named', 'in') else 'new' if was.get('left') and now['state'] == 'unknown' else ''
    # left: since it was shared somebody was signed out, or signing in, or another account showed up. From then on nothing tells whose page this is.
    return 'out' if now['state'] == 'out' else 'new' if was.get('left') or was['state'] == 'unknown' and now['state'] != 'unknown' else ''


def flat(t, most): return ' '.join(''.join(c if c.isprintable() else ' ' for c in str(t)).split())[:most]
def whole(t): return str(t).encode('utf-16-le', 'surrogatepass').decode('utf-16-le', 'replace')   # half an emoji cannot be written to a file


KEYS = re.compile(r'token|session|^s?sid$|auth|secret|passw|^key$|api.?key|signature|^sig$|^otp$|^code$|^state$|^nonce$|jwt|credential', re.I)


def bare(address):
    """An address of the shared tab without what could open the account for whoever reads it: a login, keys and session numbers, and what stands behind #."""
    try: u = urllib.parse.urlsplit(str(address)); host = u.netloc.rpartition('@')[2]
    except ValueError: return ''
    query = '&'.join(p for p in u.query.split('&') if p and not KEYS.search(urllib.parse.unquote(p.partition('=')[0])))
    return urllib.parse.urlunsplit((u.scheme, host, re.sub(r';[^/]*', '', u.path), query, ''))


def origin_of(address):
    try: u = urllib.parse.urlsplit(str(address)); port = u.port
    except ValueError: return ''
    host = (u.hostname or '').lower()
    return '%s://%s%s' % (u.scheme.lower(), host, '' if port is None or port == dict(https=443, http=80).get(u.scheme.lower()) else ':%d' % port) if host and u.scheme.lower() in ('https', 'http') else ''


def _steady():
    """Seconds that only go forward, also while the computer sleeps. checkout.py has the same."""
    if os.name == 'nt': return time.monotonic()
    return time.clock_gettime(time.CLOCK_MONOTONIC_RAW if hasattr(time, 'CLOCK_MONOTONIC_RAW') and os.uname().sysname == 'Darwin' else time.CLOCK_BOOTTIME)


class Tabs:
    """The one shared tab. link: the Door. told(): something about it changed, for whoever shows it; it is called from any thread and without the lock. local: pages of 127.0.0.1 may be shared, for tests.
    grounded(): flight mode is on; then nothing is opened, pressed or typed there. may(browser): whether this browser is allowed to share a tab now."""
    may = staticmethod(lambda browser: True)
    def __init__(self, link, clock=time.time, told=lambda: None, local=False, grounded=lambda: False, steady=_steady):
        self.steady = steady; self.link, self.clock, self.told, self.local, self.grounded = link, clock, told, local, grounded
        self.news, self.turn = threading.Condition(threading.RLock()), threading.RLock()   # turn: one request to the browser at a time
        self.links, self.asked, self.grant, self.want = [], None, None, {}   # want: {(connection, number): the answer, or None while it is waited for}

    def open(self): self.link.open(self)

    def close(self):
        """With the app."""
        self.stop(why='app'); self.link.close()

    # ---- asking for a tab
    def ask(self, task, purpose, access='read', revision=0, site='', minutes=MINUTES):
        """DENBOX AI wants one tab. Nothing happens in the browser until the person presses its button and says yes there. Returns the number of the question, for wait() and cancel()."""
        purpose = flat(purpose, 200)
        if access not in ACCESS or not purpose or not str(task): raise Refused('A tab can be asked for only with a purpose, to read or to fill in.')
        a = types.SimpleNamespace(id=secrets.token_hex(8), task=str(task), revision=revision, purpose=purpose, access=access, site=flat(site, 200).lower(), minutes=max(1, min(int(minutes), MINUTES)), salt=secrets.token_hex(16), at=self.clock(), last=self.clock(), began=self.steady(), looked=self.steady(), state='waiting', why='', grant=None)
        with self.news: self._over(self.asked, 'Something else was asked for instead.'); self.asked = a; self._offer(); self.news.notify_all()
        self.told(); return a.id

    def _late(self, a): return not -60 <= self.clock() - a.last <= ASKED or self.clock() - a.at > LONGEST or self.steady() - a.looked > ASKED or self.steady() - a.began > LONGEST
    def _still(self, task=None):
        """Ends a question that is too old, for the chat and for the browser alike. task: the chat that asks still shows it, so it goes on."""
        a = self.asked
        if not a or a.state != 'waiting': return
        if self._late(a): self._over(a, LATE); self._offer(); self.news.notify_all()
        elif task is not None and a.task == str(task): a.last, a.looked = self.clock(), self.steady()
    def _past(self, g):
        """Whether the time of a grant is over: by the clock of the computer, which can be set back, or by the one that only goes forward."""
        now = self.clock(); back = now < g.seen - 60; g.seen = max(g.seen, now); return back or now >= g.until or self.steady() >= g.end

    def _over(self, a, why, state='no'):
        if a and a.state == 'waiting': a.state, a.why = state, why

    def _offer(self, links=None):
        a = self.asked if self.asked and self.asked.state == 'waiting' else None
        v = a and dict(id=a.id, purpose=a.purpose, access=a.access, minutes=a.minutes, site=a.site, salt=a.salt)
        for l in links or list(self.links):
            with contextlib.suppress(Cut): l.send(op='waiting', ask=v)

    def cancel(self, id=None, why='The question was taken back.'):
        with self.news:
            if self.asked and id in (None, self.asked.id) and self.asked.state == 'waiting': self._over(self.asked, why); self._offer(); self.news.notify_all()
        self.told()

    def wait(self, id, stop=None, seconds=ASKED):
        """Until the person has shared a tab: what view() says. Refused: they did not want to, or it took too long, or stop was set."""
        end = time.monotonic() + seconds
        with self.news:
            a = self.asked
            if not a or a.id != id: raise Refused('That question is over.', 'no')
            while a.state == 'waiting':
                if stop and stop.is_set(): self.cancel(id, 'Stopped.'); break
                if time.monotonic() > end or self._late(a): self.cancel(id, 'No tab was shared.'); break
                self._still(a.task)
                self.news.wait(.2)
            if a.state != 'shared': raise Refused(a.why or 'No tab was shared.', 'no')
            return self.view(a.task, a.revision)

    # ---- connections, called by the Door
    def taken(self, browser):
        """The person took back that this browser can share a tab: what it shares ends now, and so does its connection. One that does not say which browser it is counts too. True if a tab was shared by it."""
        with self.news:
            them = [l for l in self.links if l.browser in (browser, '')]; g = self.grant; was = bool(g and g.state != 'ended' and g.link in them)
            if was: self._end('taken')
            for l in them:
                self.links.remove(l)
                with contextlib.suppress(Cut): l.send(op='off')
            for k in [k for k in self.want if k[0] in them]: del self.want[k]
            self.news.notify_all()
        for l in them: l.close()
        self.told(); return was

    def joined(self, link):
        with self.news: self.links.append(link); link.ready = True; self._offer([link])
        self.told()

    def left(self, link):
        with self.news:
            if link in self.links: self.links.remove(link)
            for k in [k for k in self.want if k[0] is link]: del self.want[k]
            if self.grant and self.grant.link is link: self._end('browser')
            self.news.notify_all()
        self.told()

    def heard(self, link, v):
        """One message of the browser. What is old, not asked for or not well formed is dropped."""
        with self.news:
            if link not in self.links or not link.fresh(v): return
            op, g = v.get('op'), self.grant; mine = g and g.state != 'ended' and g.link is link and v.get('grant') == g.id and v.get('tab', g.tab) == g.tab
            if op == 'answer':
                k = (link, v.get('re') if type(v.get('re')) is int else -1)
                if k in self.want and self.want[k] is None: self.want[k] = v
            elif op == 'share': self._share(link, v)
            elif op == 'notnow' and self.asked and v.get('ask') == self.asked.id: self._over(self.asked, 'You did not want to share a tab.'); self._offer()
            elif op == 'gone' and mine: self._end(v['why'] if v.get('why') in ('stopped', 'closed', 'elsewhere', 'over', 'lost') else 'stopped', tell=False)
            elif op == 'moved' and mine: self._holds(g, v)
            self.news.notify_all()
        self.told()

    def _share(self, link, v):
        a, m, tab, origin = self.asked, marks(v.get('marks')), v.get('tab'), v.get('origin')
        def no(why):
            with contextlib.suppress(Cut): link.send(op='no', ask=str(v.get('ask'))[:100], why=why)
        if not a or a.state != 'waiting' or v.get('ask') != a.id or self._late(a): return no('DENBOX AI does not ask for this any more.')
        if type(tab) is not int or tab < 0 or m is None or not isinstance(origin, str) or origin != origin_of(origin): return no('This page cannot be shared.')
        if why := self._unfit(origin): return no(why)
        host = urllib.parse.urlsplit(origin).netloc
        if a.site and a.site not in (host, host.removeprefix('www.'), 'www.' + host): return no('DENBOX AI asked for %s. This is another site.' % a.site)
        if self.grant: self._end('replaced')
        g = types.SimpleNamespace(id=secrets.token_hex(16), link=link, tab=tab, origin=origin, host=host, marks=m, task=a.task, revision=a.revision, access=a.access, purpose=a.purpose, seen=self.clock(), until=self.clock() + a.minutes * 60, end=self.steady() + a.minutes * 60, state='on', why='', hand=None)
        try: link.send(op='granted', ask=a.id, grant=g.id, until=int(g.until * 1000))
        except Cut: return
        a.state, a.grant, self.grant = 'shared', g.id, g; self._offer()

    def _unfit(self, origin):
        if self.local and re.fullmatch(r'http://(127\.0\.0\.1|localhost)(:\d+)?', origin): return ''
        w = _of('webpage.py')
        try: return '' if origin == 'https://' + w['address'](origin + '/')[1] else 'This page cannot be shared.'
        except w['Refused']: return 'Only public pages whose address begins with https can be shared.'

    # ---- the grant
    def _end(self, why, tell=True):
        g = self.grant
        if not g or g.state == 'ended': return
        g.state, g.why, g.code, g.marks = 'ended', ENDED[why], why, {}
        if tell:
            with contextlib.suppress(Cut): g.link.send(op='end', grant=g.id, why=g.why)
        self.news.notify_all()

    def _state(self, g, state, why=''):
        if (g.state, g.why) == (state, why) or g.state == 'ended': return
        g.state, g.why = state, why
        with contextlib.suppress(Cut): g.link.send(op='state', grant=g.id, state=state, why=why)

    def _differs(self, g, m):
        """differs(), and what it found is kept: the next page may name nobody, and would then look like the one that was shared."""
        why = differs(g.marks, m)
        if why and g.marks['state'] != 'named': g.marks = dict(g.marks, left=True)
        return why

    def _holds(self, g, v):
        """Site and account of what came from the tab, before anything else of it is looked at. Raises nothing: the state says it."""
        if v.get('origin') != g.origin: self._end('elsewhere'); return False
        m = marks(v.get('marks'))
        if m is None: self._state(g, 'suspended', again('unsure')); return False
        if why := self._differs(g, m): self._state(g, 'suspended', again(why)); return False
        if m['state'] == 'named' and g.marks['state'] in ('named', 'in'): g.marks = dict(m, **{k: x for k, x in g.marks.items() if k != 'state'})   # the same account by its name, now also by its address. From here on both count
        self._state(g, 'on'); return True

    def _valid(self, task, revision):
        """The grant, if it is for exactly this. The time is looked at here, whatever the browser does."""
        g = self.grant
        if not g: raise Refused('No tab is shared with DENBOX AI.', 'none')
        if g.state != 'ended' and self._past(g): self._end('over')   # also when the clock was set back
        if (g.task, g.revision) != (str(task), revision): raise Refused('The tab was shared for something else, so I do not use it for this.', 'task')
        if g.state == 'ended': raise Refused(g.why, 'ended')
        return g

    def stop(self, task=None, why='stopped'):
        """The person said stop, the task is over (why='app'), or it changed so much that the yes does not cover it any more. True if something was shared."""
        with self.news:
            was = bool(self.grant and self.grant.state != 'ended' and (task is None or self.grant.task == str(task)))
            if was: self._end(why)
            if self.asked and (task is None or self.asked.task == str(task)): self.cancel(why='Stopped.')
        self.told(); return was

    def view(self, task=None, revision=None):
        """For the message: state (none, waiting, on, suspended, ended), why, site, access, purpose, until, account ('' if the page names one, else what is not known)."""
        with self.news:
            self._still(task); g, a = self.grant, self.asked
            if g and g.state != 'ended' and self._past(g): self._end('over')
            for_ = lambda x: x and (task is None or x.task == str(task)) and (revision is None or x.revision == revision)
            if for_(a) and a.state == 'waiting': return dict(state='waiting', id=a.id, why='', site=a.site, access=a.access, purpose=a.purpose, until=min(a.last + ASKED, a.at + LONGEST), account='', joined=bool(self.links))
            later = for_(a) and g and g.state == 'ended' and getattr(a, 'grant', '') != g.id   # it was asked again after that, and nothing came of it
            if not for_(g) or later: return dict(state='none', why=a.why if for_(a) else '', site='', access='', purpose='', until=0, account='', joined=bool(self.links))
            return dict(state=g.state, why=g.why, site=g.host, access=g.access, purpose=g.purpose, until=g.until, joined=bool(self.links),
                        account='' if g.state == 'ended' or g.marks['state'] == 'named' else 'Nobody is signed in on this page.' if g.marks['state'] == 'out' else UNNAMED)

    # ---- the tab
    def _call(self, task, revision, op, stop=None, seconds=ANSWER, **k):
        """One request and its answer, which counts only if the grant still holds then. The words of the page come out of here and nowhere else."""
        with self.turn:
            was = self.grant and (self.grant.state, self.grant.why)
            try: return self._answer(task, revision, op, stop, seconds, k)
            except Refused as e:
                if e.code in ('suspended', 'ended') and self.grant: e.fault = next((w for w in SUSPENDED if again(w) == str(e)), '') if e.code == 'suspended' else self.grant.code
                raise
            finally:
                if was != (self.grant and (self.grant.state, self.grant.why)): self.told()

    def _answer(self, task, revision, op, stop, seconds, k):
        with self.news:
            g = self._valid(task, revision); does = op == 'act' and k.get('act') not in ('read', 'describe', 'form')
            if op == 'act' and not (g.access == 'fill' or g.access == 'open' and k.get('act') in LOOKING): raise Refused(ONLY[g.access], 'task')
            if op == 'act' and g.state != 'on': raise Refused(g.why, 'suspended')
            if stop and stop.is_set(): raise Refused('Stopped.', 'no')
            try: key = (g.link, g.link.send(op=op, grant=g.id, tab=g.tab, origin=g.origin, marks=g.marks, **k))
            except Cut: self._end('browser'); raise Refused(g.why, 'ended')
            self.want[key] = None; end = time.monotonic() + seconds
            try:
                while self.want.get(key) is None:
                    if g.state == 'ended': raise Refused(g.why, 'ended', does)
                    if stop and stop.is_set(): raise Refused('Stopped.', 'no', does)
                    if time.monotonic() > end: raise Refused('The browser did not answer.', 'slow', does)
                    self.news.wait(.2)
                v = self.want[key]
            finally: self.want.pop(key, None)
            if self._past(g): self._end('over')
            if g.state == 'ended': raise Refused(g.why, 'ended', does)
            if v.get('grant') != g.id: raise Refused('The answer was not for this tab.', sent=does)
            # The tab looked before it did anything: in these cases nothing was read, pressed or typed.
            if v.get('over'): self._end('over'); raise Refused(g.why, 'ended')
            if v.get('private'):
                if v['private'] == 'password' and g.marks['state'] != 'named': g.marks = dict(g.marks, left=True)   # somebody signs in there
                raise Refused(PRIVATE.get(v['private'] if isinstance(v['private'], str) else '', PRIVATE['card']) + HUSH, 'private')
            if v.get('big'): raise Refused('The shared page is too long to be read.', sent=does)
            if v.get('failed'): raise Refused('The shared page could not be read: ' + flat(v['failed'], 200))
            if v.get('lost'): raise Refused('The page that came next in the shared tab could not be loaded. Look at the tab, and whether your connection works.', sent=does)
            m = marks(v.get('marks'))
            if v.get('account'): self._state(g, 'suspended', again(m and self._differs(g, m) or 'unsure')); raise Refused(g.why, 'suspended')
            if v.get('pays') or v.get('left') or v.get('blocked'): return v   # nothing of the page is in it
            if origin_of(v.get('at')) != g.origin: self._end('elsewhere'); raise Refused(g.why, 'ended', does)
            if not self._holds(g, dict(v, origin=v.get('origin', g.origin))): raise Refused(g.why, g.state, does)
            return v

    def read(self, task, revision=0, stop=None):
        """The page in the shared tab as it is drawn now, in the form of Pages.read (pages.py), with private=True: it is a page of the person's own account. Refused says why not."""
        v = self._call(task, revision, 'read', stop); told, out = _of('pages.py'), _of('folder.py')['out']
        if not isinstance(v.get('text'), str) or not isinstance(v.get('links'), list): raise Refused('The shared page could not be read.')
        words, controls = told['told'](whole(v['text'])); words, left = out(words); clean = lambda t: out(whole(t))[0]; g = self.grant; url = bare(v.get('url')); links = {}
        if v.get('gate') and len(words) < 1500: raise Refused('The page wants to know first whether a person is there. Only you can answer that.')
        if len(words) < 3: raise Refused('The page has no readable text.')
        for l in v['links'][:1000]:
            if isinstance(l, list) and len(l) == 2 and all(isinstance(x, str) for x in l) and origin_of(l[1]) == g.origin and (a := bare(l[1])) != url and l[0].strip() and not out(urllib.parse.unquote(a))[1]: links.setdefault(a, clean(l[0])[:160])
        controls = [(n, k, clean(name), clean(rest)) for n, k, name, rest in controls]
        return dict(url=url, host=g.host, title=clean(v.get('title') or g.host)[:300], text=words[:told['LONG']], cut=bool(v.get('cut')) or len(words) > told['LONG'], links=[(n, a) for a, n in links.items()], controls=controls, at=self.clock(), rendered=True,
                    private=True, shared=True, left=left, frames=[flat(f, 100) for f in v.get('frames') or [] if isinstance(f, str)][:8], account=self.view()['account'])

    def hand(self, task, ask, stop, revision=0, gate=None, browse=None):
        """The shared tab as the hand of an agent: Browse of browse.py with all its rules, for act() and for webforms.py. ask(**shown) -> (yes, always, words) puts a question to the person, gate the Gate of the task with
        its Stop, Pause, limits and record. Each step goes through that gate with a permission of its own."""
        with self.news: g = self._valid(task, revision)
        if g.access == 'read': raise Refused(ONLY[g.access], 'task')
        b = browse or _of('browse.py'); h = b['Browse'](Window(self, b, str(task), revision), stop, ask, public=lambda host: None, local=self.local)
        h.sites = [urllib.parse.urlsplit(g.origin).hostname]   # the yes in the browser was for this site
        if gate: h.gate = gate
        return h

    def act(self, op, args, task, ask, stop, revision=0, gate=None, browse=None):
        """One step in the shared tab, only if it was shared for filling in: op and args as Browse.act has them (open_page, read_page, click, type_text, press_enter, go_back), and checkout (number, things: the names of what lies in the cart), which presses a button only if it does no more than open the page after the cart. Returns (text, short, more).
        The hand stays for the whole grant, so that a no of the person is remembered."""
        g = self.grant
        if not g or not g.hand or g.hand.gate is not gate and gate or g.hand.ask is not ask: h = self.hand(task, ask, stop, revision, gate, browse); self.grant.hand = h
        with self.news: self._valid(task, revision)
        h = self.grant.hand
        if op == 'checkout':   # the button from the cart to the next page: asked about by itself, each time, with what it does
            again_ = 'An earlier try may already have worked. Look first. '
            def says(**shown): note = shown.get('note') or ''; return ask(**dict(shown, always=None, note=(again_ if note.startswith(again_) else '') + ONWARD))
            h.w.onward, h.ask, op = [flat(t, 300) for t in args.get('things') or ()][:50], says, 'click'
        h.w.did = False
        try: return h.act(op, args)
        except Refused: raise
        except Exception as e:
            if type(e).__name__ in ('Trouble', 'Declined', 'Refused'): r = Refused(str(e), 'no' if type(e).__name__ == 'Declined' else getattr(e, 'code', 'failed'), h.w.did or getattr(e, 'sent', False)); r.fault = getattr(e, 'fault', ''); raise r   # sent: it went to the browser, so it may have been done, also if only the look at the page after it failed
            raise
        finally: h.w.onward, h.ask = None, ask


def deed(address, kept=[]):
    """Whether an address may pay or order something by being opened (webforms.py)."""
    if not kept: kept.append(_of('webforms.py')['deed'])
    return kept[0](address)


class Window:
    """The shared tab in the form of the window of browse.py. It has no way to a picture, to a file or to the front."""
    p, onward, did = None, None, False   # did: something was pressed, typed or opened since act() began. onward: while a button is pressed that only leads from the cart to the next page, what lies in the cart

    def __init__(self, tabs, browse, task, revision): self.tabs, self.b, self.task, self.revision = tabs, browse, task, revision
    def alive(self): return self.tabs.view(self.task, self.revision)['state'] in ('on', 'suspended')
    def close(self): pass   # the tab belongs to the person

    def clean(self, v):
        """The text and the title of the page without the numbers of cards, as read() gives them. Names of controls stay as they are, because the page compares them before it is pressed."""
        out = _of('folder.py')['out']
        return dict(v, **{a: out(whole(v[a]))[0] for a in ('text', 'title') if isinstance(v.get(a), str)}, **({'links': [l for l in v['links'] if not out(json.dumps(l, ensure_ascii=False))[1]]} if isinstance(v.get('links'), list) else {}))

    def ask(self, op, stop, **k):
        if op in ('busy', 'front', 'shot'): return {}
        trouble = self.b['untouched']; does = op in self.b['ACTS']; q = {}
        if does and self.tabs.grounded(): raise trouble('Flight mode is on, so nothing was opened or pressed in your browser.')
        if op == 'open':
            if origin_of(k.get('url')) != origin_of(self.tabs.grant.origin): raise trouble('That address is on another site than the shared tab, so it was not opened there.')
            if deed(k['url']): raise trouble('That address may pay or order something. Only you open it, in your browser.')
            q = dict(url=k['url'])
        if self.onward is not None and op in ('describe', 'click') and k.get('ref'): k['value'] = '\n'.join(['checkout', *self.onward])
        try: v = self.tabs._call(self.task, self.revision, 'act', stop, act=op, ref=k.get('ref', 0), value=k.get('value', ''), expect=k.get('expect', ''), **q)
        except Refused as e:
            self.did = self.did or e.sent; t = (self.b['Trouble'] if e.sent else trouble)(str(e)); t.code, t.sent, t.fault = e.code, e.sent, e.fault; raise t
        if v.get('pays') and op == 'open': raise trouble('That address may pay or order something. Only you open it, in your browser.')
        if self.onward is not None and (v.get('pays') or v.get('left') or v.get('blocked') or op == 'describe' and k['ref'] and v.get('kind') and v.get('leads') is not True): raise trouble(STAYS)
        if v.get('pays') or v.get('left'): raise self.b['Trouble'](PAYS if v.get('pays') else LEFT) if op == 'describe' else trouble(PAYS if v.get('pays') else LEFT)   # said while looking, it is no change of the page that another look could mend
        self.did = self.did or does and not any(v.get(a) for a in ('gone', 'changed', 'covered', 'secret', 'noform', 'nooption', 'blocked'))
        v = self.clean(v)
        return dict({a: x for a, x in v.items() if a in ('text', 'frames', 'links', 'gate', 'short', 'gone', 'changed', 'covered', 'nooption', 'noform', 'secret', 'ok', 'now', 'can', 'kind', 'label', 'href', 'value', 'long', 'rich', 'options', 'submit', 'to', 'fields', 'off', 'near', 'at',
                                                          'questions', 'sends', 'alerts', 'more', 'born')}, url=v.get('at') or '', title=flat(v.get('title') or '', 200), blocked=flat(v.get('blocked') or '', 200), notes=[], failed='', status=0)


# ---------- joining a browser. Written only after a yes of the person, and only where the caller says: a test never names the folder of a real browser
BROWSERS = dict(chrome=('Google Chrome', 'Google/Chrome', r'SOFTWARE\Google\Chrome'), edge=('Microsoft Edge', 'Microsoft Edge', r'SOFTWARE\Microsoft\Edge'))
MADE = 'Lets the DENBOX Tab extension talk to DENBOX AI on this computer.'


def places(support):
    """{browser: (its name, the folder for its host manifest)} on macOS. support: ~/Library/Application Support. Those that are not there are left out."""
    return {k: (name, P(support) / at / 'NativeMessagingHosts') for k, (name, at, _) in BROWSERS.items() if (P(support) / at).is_dir()}


def manifest(program):
    if not P(program).is_absolute(): raise Refused('The program needs its whole path.')
    return dict(name=NAME, description=MADE, path=str(program), type='stdio', allowed_origins=[ORIGIN])


def ours(file):
    """What stands in a host manifest of ours, or None."""
    try: v = json.loads(P(file).read_text(encoding='utf-8'))
    except (OSError, ValueError, RecursionError): return None
    return v if isinstance(v, dict) and v.get('name') == NAME and v.get('allowed_origins') == [ORIGIN] else None


def install(into, program):
    """Writes the host manifest into this folder. Returns the file."""
    into = P(into); v = manifest(program)
    if not P(program).is_file(): raise Refused('The program DENBOX Tab is not there.')
    into.mkdir(mode=0o700, exist_ok=True); file = into / (NAME + '.json')   # the folder of the browser itself has to be there
    if file.is_symlink() or file.exists() and not file.is_file(): raise Refused('Something else stands where the file for the browser belongs: %s' % file)
    fd, name = tempfile.mkstemp(dir=into, prefix='.denbox-')
    try:
        with open(fd, 'w', encoding='utf-8') as f: json.dump(v, f, indent=1)
        os.replace(name, file)
    except BaseException:
        with contextlib.suppress(OSError): os.unlink(name)
        raise
    return file


def installed(into, program):
    """'yes', 'old' (it names another program) or 'no'."""
    v = ours(P(into) / (NAME + '.json')); return 'no' if not v else 'yes' if v.get('path') == str(program) else 'old'


def remove(into):
    """Takes the host manifest back, if it is ours. True if it was there."""
    file = P(into) / (NAME + '.json')
    if file.is_symlink() or not ours(file): return False
    file.unlink(); return True


def register(reg, browser, file=None):
    """Windows: names the manifest file under HKEY_CURRENT_USER for this browser, or takes that back (file=None). reg: the module winreg."""
    key = BROWSERS[browser][2] + '\\NativeMessagingHosts\\' + NAME
    if file is not None:
        with reg.CreateKeyEx(reg.HKEY_CURRENT_USER, key, 0, reg.KEY_WRITE) as k: reg.SetValueEx(k, '', 0, reg.REG_SZ, str(file))
        return True
    try: reg.DeleteKey(reg.HKEY_CURRENT_USER, key); return True
    except FileNotFoundError: return False


def place(folder, source, extension):
    """Puts copies of the small program and of the extension into the folder "shared-tab" of the app's data: there they stay in one place when the app is moved or updated. source: the program, an .app on macOS or an
    .exe on Windows. Returns (the program to name in the manifest, the folder to load as extension). To be called at each start once a browser is joined: what is the same already is left alone."""
    folder, source, extension = P(folder), P(source), P(extension); folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    sums = lambda at: {str(f.relative_to(at)) if at.is_dir() else '': hashlib.sha256(f.read_bytes()).hexdigest() for f in ([x for x in sorted(at.rglob('*')) if x.is_file()] if at.is_dir() else [at] if at.is_file() else [])}
    for of, name in ((source, source.name), (extension, 'extension')):
        to = folder / name
        if sums(of) == sums(to): continue
        if not sums(of): raise Refused('A part of DENBOX AI is missing: %s' % of.name)
        with tempfile.TemporaryDirectory(dir=folder, prefix='.new-') as t:
            shutil.copytree(of, P(t) / name) if of.is_dir() else shutil.copy2(of, P(t) / name)
            if to.exists(): os.replace(to, P(t) / 'was')   # a program that runs from there goes on until it ends
            os.replace(P(t) / name, to)
    to = folder / source.name
    return (to / 'Contents/MacOS' / source.stem if source.suffix == '.app' else to), folder / 'extension'
