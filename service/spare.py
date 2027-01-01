"""A spare copy of the history: the last state that was closed in order. When history.db cannot be read, the chats come back from it.

What a person deletes for good must not live on in the copy, so the copy goes first and a new one is made at the next clean end.
Temporary chats never get into it."""
import contextlib, glob, json, os, runpy, shutil, sqlite3, sys, time, weakref

import parts, places

FILE, SPARE = 'history.db', 'history.spare.db'
PART, BACK = 'history.spare.new', 'history.back.new'   # not finished, or only for a moment
RESCUED = 'history.rescued.new'   # what could be read of a damaged history, whole, before it takes its place
NAMELESS = 'Chat without its name'
ROOM = 50_000_000   # bytes that stay free beside a new copy: without any, the history itself could not be opened
FOR_GOOD = {'deleteMessage', 'purge', 'emptyTrash', 'memoryDelete', 'memoryClear', 'promptDelete', 'assistantDelete', 'characterReset'}


class Database(sqlite3.Connection):
    """close() alone leaves the file open while a search in it is unfinished, and the traceback of an error keeps such a search alive. Windows then neither moves nor deletes the file."""
    def __init__(self, *a, **more):
        super().__init__(*a, **more)
        self.searches = weakref.WeakSet()

    def cursor(self, *a, **more):
        made = super().cursor(*a, **more)
        self.searches.add(made)
        return made

    def execute(self, *a): return self.cursor().execute(*a)   # by itself, it would not ask cursor()

    def close(self):
        for search in list(self.searches): search.close()
        super().close()


@contextlib.contextmanager
def opened(name, **more):
    """A database that may be damaged or from anybody. Closed for good afterwards, whatever happens. When SQLite speaks of a name that is no text, Python cannot read its message and
    raises an error of another kind; that is damage like any other."""
    db = sqlite3.connect(name, factory=Database, **more)
    try: yield db
    except UnicodeError: raise sqlite3.DatabaseError('a name in it is no text') from None
    finally: db.close()


def damaged(e):
    """Whether SQLite says that the file itself is damaged, or no database at all."""
    return getattr(e, 'sqlite_errorcode', 0) & 0xff in (sqlite3.SQLITE_NOTADB, sqlite3.SQLITE_CORRUPT)


def lost(e):
    """The same, or the disk does not give back a part of it."""
    return damaged(e) or type(e) in (sqlite3.DatabaseError, UnicodeDecodeError) or getattr(e, 'sqlite_errorcode', 0) == sqlite3.SQLITE_IOERR_READ


def ok(db):
    try: return db.execute('pragma quick_check(1)').fetchone() == ('ok',)
    except UnicodeError: return False   # what it says cannot even be read


def columns(db, table): return {c[1] for c in db.execute(f'pragma table_info({table})')}


def sound(name):
    """Whether SQLite can read every page. A locked file or a full disk is another error, and says nothing about the contents. A page that the disk does not give back is lost like a damaged one."""
    if not os.path.exists(name) or not os.path.getsize(name): return False   # SQLite takes an empty file for a new database
    try:
        with opened(name) as db: return ok(db)
    except sqlite3.DatabaseError as e:
        if not lost(e): raise
        return False


def clean():
    """Removes what a stop in the middle has left. A half file is never taken for a copy, because it never has the name of one."""
    for name in (PART, BACK):
        for tail in ('', '-journal'):
            if os.path.exists(name + tail): places.patient(os.remove, name + tail)
    if os.path.exists(RESCUED) and os.path.exists(FILE): places.patient(os.remove, RESCUED)


def tasks(db):
    """Takes out the tasks of the agent on a Mac that were begun in a chat which is temporary or gone, with their texts and answers. There they go with the chat; nothing here would do it."""
    if not {'kind', 'stats', 'room'} <= columns(db, 'turns') or not columns(db, 'agent_runs'): return
    def run(stats):
        try: said = json.loads(stats)
        except (ValueError, TypeError, RecursionError): return None
        return said.get('run') if isinstance(said, dict) else None
    named = {0: set(), 1: set()}
    hidden = {r for r, in db.execute('select id from rooms where temp=1')} if 'temp' in columns(db, 'rooms') else ()
    for room, stats in db.execute("select room,stats from turns where kind='agent'"):
        if type(n := run(stats)) is int: named[room in hidden].add(n)
    gone = named[1] | ({i for i, in db.execute('select id from agent_runs where chat=1')} if 'chat' in columns(db, 'agent_runs') else set())
    with db:
        db.execute('pragma secure_delete=on')   # what is taken out is overwritten
        db.executemany('delete from agent_runs where id=?', [(n,) for n in gone - named[0] if abs(n) < 1 << 63])


def copy(db, name):
    """The whole history as a new file, without the temporary chats."""
    with opened(name) as to:
        to.execute('pragma secure_delete=on')   # what is taken out is overwritten
        db.backup(to)
        tasks(to)
        if {'temp', 'id'} <= columns(to, 'rooms') and columns(to, 'feedback') and 'room' in columns(to, 'turns'): to.execute('delete from feedback where turn in (select t.id from turns t join rooms r on r.id=t.room where r.temp=1)')
        for table, column in (('turns', 'room'), ('staged', 'room'), ('rooms', 'id')):   # an older history may not have all of them
            if {'temp', 'id'} <= columns(to, 'rooms') and column in columns(to, table): to.execute(f'delete from {table} where {column} in (select id from rooms where temp=1)')
        to.commit()


def save(db):
    """Written under another name, without the temporary chats, and then renamed in one step. When this is interrupted, the copy
    before stays as it was. Without a copy the app still works, but not on a full disk, so none is made there."""
    try:
        clean()
        if shutil.disk_usage('.').free < os.path.getsize(FILE) + ROOM:
            print('spare copy: too little free space', file=sys.stderr, flush=True)
            return
        if not ok(db): return
        copy(db, PART)
        places.patient(os.replace, PART, SPARE)
    except (OSError, sqlite3.Error) as e:
        print('spare copy:', type(e).__name__, file=sys.stderr, flush=True)
        with contextlib.suppress(OSError): clean()   # a part of a copy would keep the last free space


def drop():
    clean()
    if os.path.exists(SPARE): places.patient(os.remove, SPARE)


def needed():
    """Whether to go back to the copy: the history is gone or damaged. Looked at in every start, before anything new is written, for a disk can lose a page at any time."""
    return not sound(FILE) and sound(SPARE)


def readable(db, table, names):
    """Every row that can still be read. A part that cannot is stepped over, and then read from its other end."""
    low, after, step, gaps, ask = 0, -1 << 62, 0, [], f'select rowid,{",".join(names)} from {table} where rowid>? and rowid<? order by rowid '
    while step < 1 << 40:
        try:
            for row in db.execute(ask, (after, 1 << 62)):
                if step: gaps.append((low, row[0])); step = 0
                low = after = row[0]
                yield row[1:]
            break
        except (sqlite3.Error, UnicodeError) as e:
            if not lost(e): raise
            step = step * 2 or 1
            after = max(low, 0) + step
    if step: gaps.append((low, 1 << 62))
    for gap in gaps:
        try:
            for row in db.execute(ask + 'desc', gap): yield row[1:]
        except (sqlite3.Error, UnicodeError) as e:
            if not lost(e): raise


def gathered():
    """Writes what can be read of the history into a new one. Nobody knows what the lost record of a chat said about it, so its messages stay on this PC. A number below zero names no chat, see door.apart()."""
    with opened(FILE) as old, opened(BACK) as new:
        old.text_factory = lambda b: b.decode('utf-8', 'replace')
        def of(table):
            try: return columns(old, table)
            except (sqlite3.Error, UnicodeError) as e:
                if not lost(e): raise
                return set()
        for (kind, table), (first, more) in parts.PARTS[0].items():
            have = {c.lower() for c in of(table)} if kind == 'table' and table != 'sqlite_sequence' else ()
            if not have and not (table == 'rooms' and 'room' in columns(new, 'turns')): continue   # with the list of chats lost, one is made again
            new.execute(first[:-1] + ''.join(', ' + c for c in more if c.split()[0].lower() in have or (table, c.split()[0]) == ('rooms', 'local')) + ')')
            both = [c for c in columns(new, table) if c.lower() in have]
            if both: new.executemany(f'insert or ignore into {table}({",".join(both)}) values({",".join("?" * len(both))})', readable(old, table, both))
        if 'room' in columns(new, 'turns') and columns(new, 'rooms'):
            new.execute("insert into rooms(id,title,local) select distinct room,?,'lost' from turns where room>0 and room not in (select id from rooms)", (NAMELESS,))
            runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'upstream', 'rescue.py'))['projects'](new)   # what has lost its chat, or the chat its projects, would be erased as the rest of a deleted one
        if 'chat' in columns(new, 'agent_runs'): new.execute('update agent_runs set chat=0')   # with its message lost, a task would be taken for one of a chat that is gone
        agreed_anew(new)   # a damaged file can give back an older page
        # Then a text can stand in the wrong message, too, and deleted text can be back. Nothing of a chat leaves this PC before the person has allowed it (servers.MENDED).
        if columns(new, 'rooms'): new.execute("update rooms set local=trim('mended '||coalesce(local,'')) where coalesce(local,'') not like 'mended%'")
        new.commit()
        full = columns(new, 'rooms') and columns(new, 'turns') and any(new.execute(f'select 1 from {t} limit 1').fetchone() for t in ('rooms', 'turns', 'prompts', 'memory', 'assistants') if columns(new, t))
    if full: places.patient(os.replace, BACK, RESCUED)
    else: places.patient(os.remove, BACK)


def torn():
    """Whether the history is damaged, or was already set aside for what could be read of it. Asked when there is no sound copy."""
    return not sound(FILE) and os.path.getsize(FILE) > 0 if os.path.exists(FILE) else os.path.exists(RESCUED)


def rescue():
    """Without a sound copy: the damaged history is set aside, and what can be read of it takes its place, whole or not at all. Returns the name of the damaged file, and how
    many chats and messages there are; None instead of these when nothing could be read."""
    if os.path.exists(FILE):
        try: gathered()
        except sqlite3.Error as e:
            if not lost(e): raise   # its first page is gone, and with it everything
        name = aside()
    else: name = max(glob.glob('history.damaged-*.db'), default=None)
    if not os.path.exists(RESCUED): return name, None
    places.patient(os.replace, RESCUED, FILE)
    with opened(FILE) as db: return name, db.execute('select (select count(*) from rooms),(select count(*) from turns)').fetchone()


def aside(name=None):
    """Keeps the unreadable history under another name, never over an earlier one. None when there is no file."""
    if not os.path.exists(FILE): return None
    stamp, n = time.strftime('%Y%m%d-%H%M%S'), 0
    while not name or os.path.exists(name):
        name = f'history.damaged-{stamp}{f"-{n}" if n else ""}.db'
        n += 1
    for tail in ('', '-journal', '-wal', '-shm'):
        if os.path.exists(FILE + tail): places.patient(os.replace, FILE + tail, name + tail)
    return name


def agreed_anew(db):
    """A history from a copy, or one read out of a damaged file, may be older than the day on which the person took back the consent for cloud answers, so that never comes back with it."""
    if 'k' in columns(db, 'settings'): db.execute("update settings set v='0' where k='cloud.consent'"); db.commit()


def restore():
    """Puts the copy in the place of the history, in one move. Returns the day and time of the copy."""
    clean()
    with opened(SPARE) as db, opened(BACK) as to: db.backup(to); agreed_anew(to)
    places.patient(os.replace, BACK, FILE)
    return time.strftime('%Y-%m-%d %H:%M', time.localtime(os.path.getmtime(SPARE)))
