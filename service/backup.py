"""Backup, restore and removal of what DENBOX AI keeps in its data folder, which is the current folder.

A backup is one .zip file in the format of the Mac app: manifest.json lists every other file with its size and SHA-256. Only the places
named here get into it, so keys and passwords cannot: they are in the Windows Credential Manager (vault.py).

What the person agreed to is written down before the first file moves. A start that finds such a note goes on with it, before the chats
are opened. A restore deletes nothing: the data before it is kept in Backups. A removal goes to the Recycle Bin."""
import collections, concurrent.futures, contextlib, ctypes, datetime, hashlib, json, os, re, shutil, sqlite3, stat, struct, subprocess, sys, threading, time, zipfile, zlib

import backends, door, download, guard, parts, places, spare
from places import Refused

HISTORY, LIST = spare.FILE, 'manifest.json'
FOLDERS = ('artifacts', 'drafts', 'cases', 'knowledge', 'skills')   # cases and skills come only with a backup of the Mac app; nothing here opens them yet
ALONG = ('checkpoints', 'agent-journal')   # what was looked up for the chats, and the record of it. It is not in a backup: it belongs to a run on this PC
SESSION = 'session.json'   # also in a backup of the Mac app: whether it was closed in order. Checked, but of no use here
SIDE = ('-wal', '-shm', '-journal')
PACKED = ('.png', '.jpg', '.jpeg', '.gif', '.webp', '.heic', '.mp4', '.mov', '.m4a', '.mp3', '.zip', '.gz', '.pdf', '.docx', '.xlsx', '.pptx')
HISTORIES = re.compile(r'history\.(db|spare\.db|before-v2\.db|damaged-[\d-]+\.db)(-wal|-shm|-journal)?')
COPY = 'history.backup.new'   # the chats as they were when the backup was asked for
SHELF, SHELF_COPY = os.path.join('knowledge', 'knowledge.db'), 'knowledge.backup.new'   # and the documents of Knowledge, to which files may be added meanwhile
CASES, CASES_COPY = os.path.join('cases', 'cases.db'), 'cases.backup.new'
WHAT = '', 'The legal cases', 'The documents of Knowledge'
COPIES = COPY, SHELF_COPY, CASES_COPY
WAITING, NEW, TRIAL = 'restore-pending', os.path.join('restore-pending', 'new'), os.path.join('restore-pending', 'trial')
PLAN, REMOVE, HALF = os.path.join(WAITING, 'plan.json'), 'remove-pending.json', 'backup-unfinished.txt'
KEPT, LOG = 'Backups', os.path.join('..', 'host.log')
LONGEST, LARGEST_LIST, SPACE = 150, 20_000_000, 200_000_000   # characters of a name; bytes of the list; bytes that stay free
BROKEN = (zipfile.BadZipFile, zlib.error, struct.error, EOFError, RuntimeError, ValueError, KeyError, TypeError, MemoryError)   # what a damaged or made-up .zip can raise
UNCHANGED = ' Nothing was changed.'
UNFIT = 'No backup was made: a part of your data has a form that DENBOX AI does not know (%s). Your data is as it was.'
GIT = re.compile(r'\.git|git~\d+', re.I)   # such a folder can tell Git to start programs; the second is the short name that Windows gives it
# A small program that opens the history in its current folder as the app does, with all that the start makes of it: the message box, and the page with the open chat.
# It ends with 0 when that is possible and the host would take the page, also of every other chat in whose message box a file waits; with 3 when the disk is full.
# Nobody needs a spare copy of the trial.
TRY = '''import os, sys
sys.path.insert(0, sys.argv[1])
import attach, contract, door, routes, spare, windows
spare.save = lambda db: None
for name in ('artifacts', 'drafts'): os.mkdir(name)
try:
    store, damaged, since = windows.store(sys.argv[2])
    attach.Desk(store, None)
    for room in [store.current] + [r for r, in store.db.execute('select distinct room from staged where room in (select id from rooms)').fetchall()]:
        store.current = room
        page = store.packet()
        page |= dict(rows=door.shown(page), votes=store.feedback(), route=routes.view(store.db, room, dict(installed=[], active=None)))
        contract.answer(contract.line(type='reply', id=1, pages=[page]))   # an error here ends it, too
    store.db.close()
except Exception as e: sys.exit(3 if windows.full(e) else 1)
sys.exit(bool(damaged or since))'''


UNREAD = 'The backup could not be read and unpacked. Check free space, and that the file is still there.' + UNCHANGED
CLOSED = 'The chats in this backup cannot be opened.' + UNCHANGED
CRAMPED = 'There is not enough free space to try the chats of this backup. Free some space and try again.' + UNCHANGED


class Stopped(Exception):
    """The person cancelled it, or the app is being closed."""


class Work:
    """One backup that is being made or checked, on a thread of its own, so that the app goes on. `do` gets step() and returns a page; `end` gets that page
    on the first thread. `making`: it makes one; otherwise it checks one."""
    def __init__(self, making, do, later, end):
        self.making, self.later, self.what = making, later, 'Saving the backup…' if making else 'Checking the backup…'
        self.done, self.total, self.stop, self.whole, self.told = 0, 0, False, False, 0
        self.thread = threading.Thread(target=self.run, args=(do, end), daemon=True)
        self.thread.start()

    def run(self, do, end):
        try:
            page = do(self.step)
            self.whole = True
        except Stopped: page = dict(notice='The backup was cancelled. No file was saved.' if self.making else 'The check was cancelled.' + UNCHANGED)
        except Refused as e: page = dict(stay='data', notice=str(e))   # `stay`: a person who does something else meanwhile must not miss that there is no backup
        except Exception as e:   # only the kind, never a name
            print('backup:', type(e).__name__, file=sys.stderr, flush=True)
            page = dict(stay='data', notice='That did not work. ' + ('No backup was saved.' if self.making else 'Your data is as it was before.'))
        self.later(lambda: end(page))

    def step(self, more=0, total=None, what=None):
        """Called often. Ends the work when it is to stop, and tells the page four times a second how far it is."""
        if self.stop: raise Stopped
        self.done, self.total, self.what = self.done + more, self.total if total is None else total, what or self.what
        if what or time.monotonic() - self.told > .25:
            self.told = time.monotonic()
            self.later(self.page)

    def page(self): return [dict(working=dict(text=self.what, done=min(self.done, self.total), total=self.total, saving=self.making))]   # `saving`: the window asks before it closes


def link(path): return os.path.islink(path) or os.path.isjunction(path)


def fits(name):
    """Whether a file with this name may come out of a backup: in a known place, and nothing that Windows reads as something else."""
    if name in (HISTORY, SESSION): return True
    return len(name) <= LONGEST and known(name)


def side(name):
    """Whether this is a side file of one of the databases. Any other file may end like one."""
    return any(name.lower() == base.replace(os.sep, '/') + end for base in (HISTORY, SHELF, CASES) for end in SIDE)


def known(name):
    """The same however long the path is."""
    parts = name.split('/')
    if len(parts) < 2 or parts[0] not in FOLDERS or '' in parts or '\\' in name or side(name) or any(GIT.fullmatch(p) for p in parts): return False
    try: places.written('C:\\' + name)
    except Refused: return False
    return True


def foreign(name):
    """Whether only Windows has no such name: a sign in it that Windows has in none, or folders in folders until the path is too long. The Mac app takes both. Such a file is left out of a restore, and
    nothing is lost with it but the file itself. What Windows would read as something else, such as a device or a hidden stream, is no such name."""
    return not fits(name) and all(len(p) <= LONGEST for p in name.split('/')) and known(re.sub('[<>"|?*]', '_', name))


def shown(name):
    """A name out of a backup, for a sentence."""
    return '“' + ''.join(c if c.isprintable() else '?' for c in name[:80]) + ('…”' if len(name) > 80 else '”')


def files():
    """(the files of the folders above, how many were left out). Links are not followed."""
    found, left = [], 0
    for top in FOLDERS:
        if link(top): left += 1
        for folder, inside, names in os.walk(top) if not link(top) else ():
            left += sum(link(os.path.join(folder, n)) for n in inside)
            inside[:] = sorted(n for n in inside if not link(os.path.join(folder, n)))
            for path in (os.path.join(folder, n) for n in sorted(names)):
                name = path.replace(os.sep, '/')
                if not link(path) and fits(name): found.append((name, path))
                elif not side(name): left += 1
    return found, left


def mentioned(db):
    """The files that chats and message boxes refer to."""
    names = set()
    for top, text in [('artifacts', t) for t, in db.execute('select files from turns')] + [('drafts', t) for t, in db.execute('select card from staged')]:
        with contextlib.suppress(ValueError, TypeError, KeyError):
            said = json.loads(text)
            names |= {f'{top}/{n}' for n in (said if top == 'artifacts' else [said['file']])}
    return names


def counts(name):
    with spare.opened(name) as db: return dict(chats=db.execute('select count(*) from rooms').fetchone()[0], messages=db.execute('select count(*) from turns').fetchone()[0])


def copied(name, to):
    """A copy of a database that is whole while somebody else writes to it. Whether that worked."""
    try:
        with spare.opened(name, timeout=5) as db, spare.opened(to) as copy: db.backup(copy)
    except sqlite3.DatabaseError as e:
        if not spare.damaged(e): raise
        return False
    return True


def begin(db, version):
    """The first moment of a backup, in which nothing else happens: a copy of the chats, and the names of the files. Temporary chats and their files are not in it."""
    if not spare.ok(db): raise Refused('Your chats are damaged on the disk, so no backup was made. Close DENBOX AI and open it again.')
    try:
        spare.copy(db, COPY)
        door.mended(COPY)
        unknown, damaged = own(COPY, 0) or [], []
        with spare.opened(COPY) as copy: temporary = mentioned(db) - mentioned(copy)
        found, left = files()
        found = [(HISTORY, COPY)] + [f for f in found if f[0] not in temporary]
        for which, place, new in ((1, CASES, CASES_COPY), (2, SHELF, SHELF_COPY)):
            if not any(p == place for _, p in found): continue
            try: names = own(new, which) if copied(place, new) else False
            except sqlite3.DatabaseError as e:
                if not spare.damaged(e): raise
                names = False
            if names is False:   # saved as it is
                damaged.append(WHAT[which])
                continue
            if place == CASES and names is None: continue   # nothing writes to it, so it is saved as it is
            unknown += names or []
            found = [(n, new if p == place else p) for n, p in found]
        return dict(format=3 if any(n.lower().endswith(SIDE) for n, _ in found) else 2 if any(n.startswith(('drafts/', 'skills/')) for n, _ in found) else 1, app='DENBOX AI', version=version,
                    created=datetime.datetime.now().astimezone().isoformat(timespec='seconds'), **counts(COPY), files=[]), found, (left, unknown, damaged)
    except (OSError, sqlite3.Error, Refused) as e:
        for name in COPIES:
            with contextlib.suppress(OSError): os.remove(name)
        raise e if isinstance(e, Refused) else Refused('The backup could not be begun. Check free space and try again.') from None


def own(name, which):
    """A backup holds the databases as the app makes them, so that nobody gets one that this app refuses (door.checked). `name`: a copy, never the data in use.
    Returns the names of what the app does not know, so it is not in the backup; None when nothing had to be changed."""
    with spare.opened(name, isolation_level=None) as db:
        try: out = parts.ours(db, which)
        except sqlite3.IntegrityError as e: raise Refused(UNFIT % 'a row that does not fit') from e
        except (sqlite3.OperationalError, UnicodeError) as e:
            if hasattr(e, 'sqlite_errorcode'): raise   # a full disk, say. Without a number it is from Python, which could not read a name
            raise Refused(UNFIT % 'a name that cannot be read') from e
        if left := parts.foreign(db, which): raise Refused(UNFIT % f'“{left[0]}”')
        return out


def make(ready, path, step=lambda *a, **more: None):
    """Writes what begin() has found to the place that the person picked. Returns what to tell. Meanwhile the app goes on, so a file may be gone."""
    about, found, (left, unknown, damaged) = ready
    gone = 0
    try:
        step(total=sum(os.path.getsize(p) for _, p in found if os.path.exists(p)))

        def fill(file):
            nonlocal gone
            with open(HALF, 'w', encoding='utf-8') as note: note.write(os.path.basename(file.name))
            with zipfile.ZipFile(file, 'w') as z:
                for name, place in found:
                    try: info, source = zipfile.ZipInfo.from_file(place, name, strict_timestamps=False), places.loose(place)
                    except FileNotFoundError:
                        if place in COPIES: raise
                        gone += 1
                        continue
                    info.compress_type = zipfile.ZIP_STORED if name.lower().endswith(PACKED) else zipfile.ZIP_DEFLATED
                    digest, size = hashlib.sha256(), 0
                    with source, z.open(info, 'w', force_zip64=info.file_size > 1 << 30) as out:
                        while block := source.read(1 << 20): digest.update(block); size += len(block); out.write(block); step(len(block))
                    about['files'].append(dict(name=name, size=size, sha256=digest.hexdigest()))
                about['bytes'] = sum(f['size'] for f in about['files'])
                z.writestr(LIST, json.dumps(about, indent=1), zipfile.ZIP_DEFLATED)
        places.write(path, fill, picked=True)
    except (OSError, sqlite3.Error): raise Refused('The backup could not be saved. Check free space, close the file in other programs, and choose a folder where you may save.') from None
    finally:
        for name in (*COPIES, HALF):
            with contextlib.suppress(OSError): os.remove(name)
    return (f'Saved a backup of {about["chats"]} chat(s) with {about["messages"]} message(s) and {len(about["files"]) - 1} file(s).' + (f' {left} file(s) were left out, because they are links or have a name that is too long.' if left else '') +
            (f' Not in it, because this version of DENBOX AI does not know it: {", ".join(sorted(unknown)[:4])}{" and more" if len(unknown) > 4 else ""}.' if unknown else '') +
            (f' {" and ".join(damaged)} cannot be read, so the file with them was saved as it is; DENBOX AI for Mac does not take such a backup.' if damaged else '') +
            (f' {gone} file(s) were removed while the backup was made and are not in it.' if gone else '') + ' Whoever has this file can read them: it is not encrypted. Keys and passwords are not in it; they stay in Windows.')


# What the list of a backup of the Mac app can say is not in it, in the Mac app's words (LOST in its backup.py).
LOST = dict(history='The chat history was damaged. All that could still be read is in the backup, but some messages can be missing.',
            nameless=f'Some chats have lost their name. They are in it as “{spare.NAMELESS}” and stay on this PC. A temporary chat may be among them.',
            cases='The legal cases are not in it, because their database could not be read. Their documents are in it, in the folder “cases\\aside” after a restore.',
            knowledge='The list of your documents in Knowledge is not in it, because its database could not be read. The documents themselves are in it. After a restore they are in the folder “knowledge\\aside”. Add them again from there.',
            files='Some files could not be read and are not in it.')


def listed(z):
    """The list of a backup, compared with what the archive says of itself: (the files to unpack, what the person reads). Nothing is unpacked here."""
    try: info = z.getinfo(LIST)
    except KeyError: raise Refused('This .zip file is not a backup of DENBOX AI.' + UNCHANGED) from None
    if info.file_size > LARGEST_LIST: raise Refused('The list in this backup is too large.' + UNCHANGED)
    about = json.loads(z.read(info))
    if not isinstance(about, dict) or about.get('app') != 'DENBOX AI': raise Refused('This .zip file is not a backup of DENBOX AI.' + UNCHANGED)
    if about.get('format') not in (1, 2, 3): raise Refused('This backup was made by a newer version of DENBOX AI. Update the app first.' + UNCHANGED)
    want, out = {}, []   # out: what Windows has no name for
    for f in about['files']:
        name, size, digest = f['name'], f['size'], f['sha256']
        if type(name) is not str or type(size) is not int or size < 0 or not re.fullmatch('[0-9a-f]{64}', digest): raise ValueError
        if foreign(name): out.append(name)
        elif not fits(name): raise Refused(f'This backup holds a file name that is not allowed or too long here: {shown(name)}.' + UNCHANGED)
        else: want[name] = size, digest
    there = [i for i in z.infolist() if not i.is_dir()]
    if len({n.lower() for n in (*want, *out)}) != len(about['files']) or sorted(i.filename for i in there) != sorted([*want, *out, LIST]): raise ValueError   # Windows takes A and a for one name
    for i in there:
        if stat.S_IFMT(i.external_attr >> 16) not in (0, stat.S_IFREG): raise Refused('This backup holds a link, which is not allowed.' + UNCHANGED)
        if i.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED): raise ValueError
    if HISTORY not in want: raise ValueError
    total = sum(size for size, _ in want.values())
    need, free = total + want[HISTORY][0] + SPACE, shutil.disk_usage('.').free   # opens() tries a copy. When that needs still more, as an older history can, it says so itself
    if need > free: raise Refused(f'There is not enough free space for this backup: it needs {need / 1e9:,.1f} GB, and {free / 1e9:,.1f} GB are free.' + UNCHANGED)
    said, parts_left = dict(created=str(about.get('created', ''))[:40], version=str(about.get('version', ''))[:40], files=len(want), bytes=total), about.get('without')
    without = [v for k, v in LOST.items() if k in parts_left] if isinstance(parts_left, list) else []
    if out: without.append(f'{len(out)} file(s) will be missing, because Windows cannot use their names or their paths are too long: {", ".join(map(shown, out[:3]))}{" and more" if len(out) > 3 else ""}.')
    if without: said['without'] = ' '.join(without)
    return want, said


def opens(store, step):
    """Whether this version can open the unpacked history; an error when only the disk is too full to try it. It is tried on a copy, because opening an older one changes it, and by a program of its own: the
    store works in the current folder, and that of the app must not change while other things go on."""
    os.mkdir(TRIAL)
    shutil.copyfile(os.path.join(NEW, HISTORY), os.path.join(TRIAL, HISTORY))
    none = subprocess.DEVNULL   # above all not our own input and output, on which the host speaks
    p = subprocess.Popen([sys.executable, '-I', '-B', '-X', 'utf8', '-c', TRY, os.path.dirname(os.path.abspath(__file__)), os.path.abspath(store)], cwd=TRIAL, stdin=none, stdout=none, stderr=none, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    try:
        while p.poll() is None:
            step()
            time.sleep(.05)
    finally:
        p.kill()
        p.wait()
    shutil.rmtree(TRIAL, ignore_errors=True)
    if p.returncode == 3: raise Refused(CRAMPED)
    return p.returncode == 0


def down(to, file, name, day):
    """The last of an unpacked file: it is really on the disk, closed, and has its day and its rights."""
    with to:
        to.flush()
        os.fsync(to.fileno())
    settled(file, name, day)


def settled(file, name, day):
    """An unpacked file gets its day, by which the list of files goes, and our own copies of documents may only be read, as before the backup. No backup says where a document of Knowledge
    came from, so it gets the mark of the internet. In this order: Windows changes nothing of a file that may only be read."""
    if name.startswith('knowledge/originals/'):
        try: places.mark(file)
        except OSError as e: print('backup:', type(e).__name__, file=sys.stderr, flush=True)   # such as a disk that knows no marks
    with contextlib.suppress(ValueError, OverflowError, OSError):   # a day that is none
        day = datetime.datetime(*day).timestamp()
        os.utime(file, (day, day))
    if name.startswith(('cases/', 'knowledge/')) and '/originals/' in name: os.chmod(file, 0o400)


def apart():
    """Documents without the database that lists them go where nothing takes them for its own, and where LOST says they are. As in stage() of the Mac app."""
    for name, inside in ((CASES, ''), (SHELF, 'originals')):
        top = os.path.join(NEW, os.path.dirname(name))
        if os.path.isfile(os.path.join(NEW, name)) or not os.path.isdir(os.path.join(top, inside)): continue
        held, aside, n = os.path.join(NEW, 'aside'), os.path.join(top, 'aside'), 1
        places.patient(os.rename, os.path.join(top, inside) if inside else top, held)
        os.makedirs(top, exist_ok=True)
        to = aside
        while os.path.lexists(to): n += 1; to = f'{aside} ({n})'
        places.patient(os.rename, held, to)


def unpack(path, store, step=lambda *a, **more: None):
    """Checks a whole backup and unpacks it beside the data in use, which stays as it is. Returns what is in it. `store`: the path of store.py."""
    drop()
    if os.path.lexists(WAITING): raise Refused('What an earlier check has left could not be removed; a file in it may be open in another program. Close DENBOX AI and open it again.' + UNCHANGED)
    done = False
    try:
        # Each file is on the disk before the person is asked. Windows needs some milliseconds for each, so several wait side by side: one after the other, 2,300 small files took 12 seconds.
        with places.read(path, picked=True) as file, zipfile.ZipFile(file) as z, concurrent.futures.ThreadPoolExecutor(8) as side:
            want, about = listed(z)
            open_ = collections.deque()
            step(total=about['bytes'])
            for name, (size, digest) in want.items():
                out, got, n = os.path.join(NEW, *name.split('/')), hashlib.sha256(), 0
                os.makedirs(os.path.dirname(out), exist_ok=True)
                to = open(out, 'xb')
                try:
                    with z.open(name) as source:
                        while block := source.read(1 << 20):
                            n += len(block)
                            if n > size: raise ValueError
                            got.update(block)
                            to.write(block)
                            step(len(block))
                    if (n, got.hexdigest()) != (size, digest): raise ValueError
                except BaseException:
                    to.close()
                    raise
                open_.append(side.submit(down, to, out, name, z.getinfo(name).date_time))
                if len(open_) > 32: open_.popleft().result()   # an error of any file ends it
            for o in open_: o.result()
        apart()
        new = os.path.join(NEW, HISTORY)
        step(what='Trying the chats of the backup…')
        if not spare.sound(new): raise Refused(CLOSED)
        door.checked(new)
        for which, other in ((1, CASES), (2, SHELF)):
            if os.path.isfile(os.path.join(NEW, other)): door.quiet(os.path.join(NEW, other), which)
        if not opens(store, step): raise Refused(CLOSED)
        with contextlib.closing(sqlite3.connect(new)) as db: spare.agreed_anew(db)
        about |= counts(new)
        done = True
        return about
    except Refused: raise
    except (sqlite3.Error, *BROKEN) as e:
        # For the log, without any name: what it was and where.
        at = e.__traceback__
        while at.tb_next: at = at.tb_next
        print('backup:', type(e).__name__, getattr(e, 'sqlite_errorname', ''), os.path.basename(at.tb_frame.f_code.co_filename), at.tb_lineno, file=sys.stderr, flush=True)
        if isinstance(e, sqlite3.OperationalError) and hasattr(e, 'sqlite_errorcode') and not spare.damaged(e): raise Refused(UNREAD) from None   # Windows or the disk refused something. That says nothing about the backup
        raise Refused('This file is damaged, or it is not a backup of DENBOX AI.' + UNCHANGED) from None
    except OSError: raise Refused(UNREAD) from None
    finally:
        if not done: drop()


def leave(work):
    """The app is being closed: ends the work. The next start tells the person that there is no backup, unless it was only a check."""
    work.stop = True
    work.thread.join(3)   # the host waits for five seconds. If this is too short, what make() has written down stays, and the next start tidies up
    if not work.thread.is_alive() and not work.whole and work.making:
        with open(HALF, 'w', encoding='utf-8'): pass


def drop():
    def again(do, at, e):   # Windows deletes no file that may only be read
        with contextlib.suppress(OSError):
            if do in (os.unlink, os.remove): os.chmod(at, 0o600); do(at)
    shutil.rmtree(WAITING, onexc=again)


def note(name, what):
    """Written in one step: after a stop it is there as a whole or not at all."""
    with open(name + '.tmp', 'w', encoding='utf-8') as file:
        json.dump(what, file)
        file.flush()
        os.fsync(file.fileno())
    places.patient(os.replace, name + '.tmp', name)


def restore(about):
    """The person said yes to the unpacked backup, and the chats are closed. The next resume() does it."""
    if not os.path.isfile(os.path.join(NEW, HISTORY)): raise Refused('That backup is not ready any more. Choose it again.')
    stamp, n = os.path.join(KEPT, 'before-restore-' + datetime.datetime.now().strftime('%Y-%m-%d %H%M%S')), 1
    kept = stamp
    while os.path.lexists(kept): n += 1; kept = f'{stamp} ({n})'
    note(PLAN, dict(kept=kept, move=[n for n in sorted(os.listdir()) if n in FOLDERS or HISTORIES.fullmatch(n) and 'damaged' not in n],
                    place=[n for n in (HISTORY, *FOLDERS) if os.path.lexists(os.path.join(NEW, n))], chats=about['chats'], messages=about['messages'], created=about['created']))


def planned():
    """What restore() has written down, or an error when that is not what it writes."""
    with open(PLAN, encoding='utf-8') as file: plan = json.load(file)
    if not (isinstance(plan, dict) and re.fullmatch(re.escape(KEPT) + r'[\\/]before-restore-[0-9 -]+(\([0-9]+\))?', plan['kept']) and all(n in FOLDERS or HISTORIES.fullmatch(n) for n in plan['move'])
            and HISTORY in plan['place'] and all(n == HISTORY or n in FOLDERS for n in plan['place']) and all(type(plan[n]) is int for n in ('chats', 'messages')) and type(plan['created']) is str): raise ValueError('plan')
    return plan


class CutOff(ValueError):
    """A restore was ended in the middle, and nobody can read any more where it was. The window says what the person can do (host/MainWindow.cs)."""


def begun():
    """Whether a restore that is not at its end may have moved something already. The history of the backup is the first thing that it puts in place, so it is still among
    the unpacked files until then; and a folder in Backups without a history or a last word is where the data in use was going."""
    apart = [os.path.join(KEPT, n) for n in (os.listdir(KEPT) if os.path.isdir(KEPT) else ()) if n.startswith('before-restore-')]
    return not os.path.exists(HISTORY) or not os.path.exists(os.path.join(NEW, HISTORY)) or any(os.listdir(p) and not os.path.exists(os.path.join(p, HISTORY)) and not os.path.exists(os.path.join(p, 'README.txt')) for p in apart)


def exchange():
    """Moves the data in use aside and the backup into its place. Every step can be done again, so a start after a stop goes on here."""
    try: plan = planned()
    except (ValueError, KeyError, TypeError, RecursionError):
        if begun(): raise CutOff('plan') from None   # the app does not open: it would show less than there is
        places.patient(os.remove, PLAN)
        for name in os.listdir(KEPT) if os.path.isdir(KEPT) else ():   # made for this restore, and still empty
            with contextlib.suppress(OSError): os.rmdir(os.path.join(KEPT, name))
        with contextlib.suppress(OSError): os.rmdir(KEPT)
        return 'The note about the backup to restore was damaged, so the backup was not restored. Your data is as it was before. You can restore the backup again.'
    kept = plan['kept']
    def move(names, a, b):
        for n in names:
            old, new = os.path.join(a, n), os.path.join(b, n)
            if not os.path.lexists(old) or b == kept and os.path.lexists(new): continue   # done before the stop
            if os.path.lexists(new): raise FileExistsError(new)
            places.patient(os.rename, old, new)   # Windows moves no folder while anything in it is open, and a virus scanner opens what was just written
    try:
        os.makedirs(kept, exist_ok=True)
        move(plan['move'], '', kept)
        move(plan['place'], NEW, '')
        places.patient(os.remove, PLAN)   # one step: from here on it is done
    except OSError:
        # Everything goes back. When that fails, too, the plan stays, the app does not open, and the next start goes on: nothing is lost, and nothing is written in between.
        move([n for n in plan['place'] if not os.path.lexists(os.path.join(NEW, n))], '', NEW)
        move(plan['move'], kept, '')
        places.patient(os.remove, PLAN)
        with contextlib.suppress(OSError): os.removedirs(kept)   # empty by now
        return 'The backup could not be put in place. A file may be open in another program. Your data is as it was before.'
    with contextlib.suppress(OSError), open(os.path.join(kept, 'README.txt'), 'w', encoding='utf-8') as file:
        file.write('Your DENBOX AI data as it was before a backup was restored.\nTo go back: close DENBOX AI, move the files that are now in the data folder somewhere else, and move these back.\n')
    return (f'Restored the backup of {plan["created"].replace("T", " ")[:16] or "an unknown day"}: {plan["chats"]} chat(s), {plan["messages"]} message(s). '
            f'Your data from before is kept in {os.path.abspath(kept)}. Remove it in Preferences, Privacy, when you no longer need it.')


# ---- Removing. Only the names below are ever touched, and only when they are real files or folders of this app: a link is left alone.

def groups():
    """{group: (what the person reads, the names that belong to it and are there)}. The spare copy belongs to the chats: alone, it would bring them back."""
    there = sorted(os.listdir())
    return {'chats': ('Chats with their spare copy, the files made in them, Knowledge documents, notes, prompts, assistants, settings, and legal cases and skills from a Mac backup', [n for n in there if n in FOLDERS + ALONG or HISTORIES.fullmatch(n) or n == backends.ACTIVE and not download.names() or n in ('servers.json', guard.OPENED, SESSION)]),
            'secure': ('The Secure Folder with your details and receipts. It is not in a backup', [n for n in there if n == 'secure']),
            'backups': ('Chats and files that earlier restores have set aside', [n for n in there if n == KEPT]),
            'models': ('The downloaded AI model, or the part of it that is here', (files := [n for m in backends.MODELS for n in (download.file(m), download.part(m)) if os.path.lexists(n)]) + [download.RECORD] * bool(os.path.lexists(download.RECORD) and (files or download.begun()))),
            'logs': ('The log of the app, which holds no chat text', [LOG] if os.path.lexists(LOG) else [])}


def size(path):
    if not os.path.isdir(path): return os.path.getsize(path)
    return sum(os.path.getsize(os.path.join(folder, n)) for folder, _, names in os.walk(path) for n in names if not link(os.path.join(folder, n)))


def removable():
    return [dict(group=g, label=label, items=(real := [n for n in names if not link(n)]), linked=[n for n in names if link(n)], bytes=sum(map(size, real)))
            for g, (label, names) in groups().items()]


def remove(chosen):
    """The person said yes to these groups. The next resume() does it."""
    if not chosen or not set(chosen) <= set(groups()): raise Refused('Choose at least one kind of data to remove.')
    note(REMOVE, sorted(set(chosen)))


def recycle(path):
    """Moves one file or folder to the Recycle Bin of Windows. When the Bin cannot take it, Windows asks the person before it deletes."""
    if sys.platform != 'win32': return False
    from ctypes import wintypes as w
    class Job(ctypes.Structure):   # SHFILEOPSTRUCTW
        _fields_ = [('window', w.HWND), ('what', w.UINT), ('source', ctypes.c_void_p), ('to', ctypes.c_void_p), ('flags', w.WORD), ('stopped', w.BOOL), ('names', ctypes.c_void_p), ('title', ctypes.c_void_p)]
    names = ctypes.create_unicode_buffer(os.path.abspath(path) + '\0')   # a list of names, which ends with an empty one
    job = Job(what=3, source=ctypes.addressof(names), flags=0x4 | 0x10 | 0x40 | 0x400 | 0x4000)   # delete; silent, no usual question, undo is possible, no error windows, but ask before a real deletion
    return not ctypes.WinDLL('shell32').SHFileOperationW(ctypes.byref(job)) and not job.stopped and not os.path.lexists(path)


def clear():
    """Does the removal that was written down. After a stop in the middle it is done again, before any new chat is made."""
    try:
        with open(REMOVE, encoding='utf-8') as file: chosen = json.load(file)
        known = groups()
        gone = [known[g] for g in chosen]
    except (ValueError, KeyError, TypeError):
        places.patient(os.remove, REMOVE)
        return 'The note about what to remove was damaged, so nothing was removed.'
    failed = [os.path.basename(n) for _, names in gone for n in names if link(n) or not recycle(n)]
    if 'models' in chosen: download.deleted()
    places.patient(os.remove, REMOVE)   # when this fails, the app does not open: the next start would remove new chats
    return ('Moved to the Recycle Bin: ' + '; '.join(label for label, _ in gone) + '. Until you empty it, you can put it back. Close DENBOX AI before you do that.' +
            (' This could not be moved and is still there: ' + ', '.join(failed) + '. It may be open in another program.' if failed else ''))


def resume():
    """At every start, before the chats are opened: does what was agreed to, also when a stop has interrupted it. Returns what to tell, or None."""
    said = []
    if os.path.exists(HALF):
        with open(HALF, encoding='utf-8') as file: name = file.read()[:60]
        said.append(f'The last backup was not finished. A half file named {name} may be in the folder you had chosen. You can delete it.' if name else 'DENBOX AI was closed before the last backup was finished, so it was not saved.')
        places.patient(os.remove, HALF)
    for name in (n + end for n in COPIES for end in ('', '-journal')):
        if os.path.exists(name): os.remove(name)
    if os.path.exists(REMOVE): said.append(clear())
    if os.path.exists(PLAN): said.append(exchange())
    drop()   # unpacked, but nobody said yes; or done
    return ' '.join(said) or None
