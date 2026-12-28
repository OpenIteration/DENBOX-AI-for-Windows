"""What is different on Windows: its words and its errors. denbox_service.py and the files in upstream/ know nothing of it.

A new difference between the systems gets its place here or in host/, never in upstream/. docs/ARCHITECTURE.md lists them all."""
import ctypes, errno, gc, os, pathlib, runpy, sqlite3, sys, tempfile, traceback

import door, spare

VERSION = '0.2.0'   # as in Common.props
NOT_YET = 'This is not available on Windows yet.'
FULL = 'The disk is full, so that was not saved. Free some space and try again.'
BACK = 'Your chats could not be read, so they were taken from the copy of %s. Anything newer is missing.'
REST = ('A part of your chats could not be read, and there was no good spare copy. What could still be read is here: %d chat(s) with %d message(s). Something may be missing. '
        'A text can stand in the wrong message now, and something you deleted can be back. So none of these chats goes to a cloud model, to another AI program '
        'or into an export until you allow it, once in each chat.')
KEPT = ' The unreadable file is kept in the data folder as %s.'
HURT = 'A part of your chat history cannot be read any more.'
AGAIN = ' Close DENBOX AI and open it again: your chats then come back from their spare copy, without anything newer.'
DISK = 'The disk is full. Free some space and try again.'   # in place of the store's own sentence, for what is said after another one
IN_USE = 'Windows did not allow that. A file may be open in another program. Close it there and try again.'


def quiet():
    """Should this program crash and Windows make a report all the same, it leaves out the memory with the chats. host/Reports.cs has the main setting, which is inherited."""
    if sys.platform == 'win32': ctypes.windll.kernel32.WerSetFlags(1)   # WER_FAULT_REPORTING_FLAG_NOHEAP


def store(path):
    """The Mac app's store on the current folder, the new name of a history that could not be read, and the time of the spare copy that took its place. Without a copy
    it is what can still be read of the history, and instead of the time the number of its chats and messages; and when that is nothing, an empty one, as on the Mac."""
    shared, name, since = runpy.run_path(str(pathlib.Path(path).resolve())), None, None
    real = shared['opened']
    # A damaged history is looked after here, with the spare copy. The Mac's own way of reading one (rescue.py) asks things of the system that Windows does not have.
    getattr(real, '__globals__', {})['sound'] = lambda path: True
    # The warning above old results of legal cases is put there by door.py, which still knows what a newer version vouched for. Windows forgets that note (anybody can write it into a
    # file), so the store's own distrust() would call every restored or imported result an old one.
    if 'Store' in shared: shared['Store'].distrust, shared['Store'].FULL = lambda self, rooms=None: None, DISK
    def opened():   # also what comes back from the spare copy
        door.mended()
        try: return quick(*real())
        except UnicodeError as e:   # damaged so that Python cannot even read what SQLite says about it; the store does not expect that
            traceback.clear_frames(e.__traceback__)   # they still have the file open
        gc.collect()
        kept = spare.aside()
        return quick(real()[0], kept)
    spare.clean()
    if spare.needed(): name, since = spare.aside(), spare.restore()
    elif spare.torn(): name, since = spare.rescue()
    door.mended()   # before the copy is made, too
    fresh = not os.path.exists(spare.SPARE)
    if fresh and spare.sound(spare.FILE):   # the state before this version changes anything
        with spare.opened(spare.FILE) as db: spare.save(db)
    try: made, lost = opened()
    except PermissionError as e:
        lost = str(e.filename2 or '')
        if e.filename != spare.FILE or not lost.startswith('history.damaged-'): raise
        made = None
    # Python closes a database that nobody uses any more only when it tidies up, and Windows neither moves nor deletes an open file.
    gc.collect()
    if not made:   # the store wanted to set an unreadable history aside, but still had it open itself
        spare.aside(lost)
        made, _ = opened()
        gc.collect()
    if lost and spare.sound(spare.SPARE):
        made.db.close()
        since = spare.restore()
        made, _ = opened()
        gc.collect()
    elif fresh: spare.save(made.db)   # and the state after it
    return made, name or lost, since


def quick(store, lost):
    """The index that the store of the Mac makes itself, and the note that Windows has had this history open (door.distrust). Without the index, a chat with 20,000 messages takes half a minute to show."""
    try:
        store.db.execute('create index if not exists by_slot on turns(room,slot,id)')
        store.db.execute(f'pragma user_version={door.OPENED}')
    except sqlite3.Error as e:   # a full disk, say: slow, but it opens
        print('history: no index,', type(e).__name__, file=sys.stderr, flush=True)
    return store, lost


def came_back(since, name): return (REST % since if isinstance(since, tuple) else BACK % since) + (KEPT % name if name else '')


def no_room():
    """Whether the disk takes nothing more. A full one can still name some free space."""
    try:
        with tempfile.TemporaryFile(dir='.') as f: f.write(bytes(1 << 16))
    except OSError as e: return e.errno == errno.ENOSPC
    return False


def full(e):
    """Whether this error is that of a full disk. Without room for its journal, SQLite only says that it cannot open or read a file."""
    code = getattr(e, 'sqlite_errorcode', 0) & 0xff
    return code == sqlite3.SQLITE_FULL or getattr(e, 'errno', None) == errno.ENOSPC or code in (sqlite3.SQLITE_CANTOPEN, sqlite3.SQLITE_IOERR) and no_room()


def explain(e, full):
    """A sentence for the person. `full`: the store says that the disk is full. Without room for its journal, SQLite only says that it cannot open or read a file."""
    if full or isinstance(e, sqlite3.OperationalError) and getattr(e, 'sqlite_errorcode', 0) & 0xff in (sqlite3.SQLITE_CANTOPEN, sqlite3.SQLITE_IOERR) and no_room(): return FULL
    if isinstance(e, PermissionError): return IN_USE   # Windows refuses to move or delete an open file, macOS does not
    return f'That did not work ({type(e).__name__}).'
