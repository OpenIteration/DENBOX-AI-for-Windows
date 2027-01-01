"""What the uninstaller asks of the app before its files go:   python -I -B leave.py <the folder "DENBOX AI" with the data> [delete]
It takes back what the app has changed in Windows for this person. With `delete`, the person has also said yes to deleting the whole folder and the saved keys.
It then prints where chats and other data still are, one place on each line, if they are in another place; installer/DENBOX.iss tells the person."""
import os, pathlib, shutil, stat, sys, time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import builtin, cloud, container, files, guard, servers, tabwin

OURS = 'data', 'webview', 'in-use', 'host.log'   # all that DENBOX AI puts into its folder, see host/Paths.cs and host/OneCopy.cs


KEYS = 2


def code(bad):
    """What the installer is told (Rest in DENBOX.iss). A Python that broke off ends with 1, and that must not look like an answer."""
    return bad and 8 | bad


def rights(root):
    """Takes our entry out of the rights of a model that a crash left open."""
    if not (root / 'data').is_dir(): return
    before = os.getcwd()
    os.chdir(root / 'data')
    try: guard.take_back()
    finally: os.chdir(before)   # Windows deletes no folder that a program stands in


def places(root):
    """Removes the protected places in which models run and files are read. Where there is none, Windows is content, too."""
    said = [container.userenv.DeleteAppContainerProfile(name) for name in (*guard.BOXES, files.NAME)]
    for s in said: container.fine(s)


def engine(root):
    """The copy of the built-in engine that an update could go back to (Kept in enginefile.py). It is a part of the app and nothing of the person's, so it goes also when the chats stay."""
    drop(root / 'data' / builtin.KEPT)
    (root / 'data' / 'system-engine.json').unlink(missing_ok=True)   # what brain.py wrote about its files


def browsers(root):
    """Takes back the entries that let Chrome or Edge start our program. Only those that name a file in this folder; the extension itself is removed in the browser."""
    tabwin.leave(root / 'data')


def keys(root):
    """One that stays does not keep the others."""
    bad = None
    for account in (*(servers.account(kind) for kind in servers.shared()['KINDS']), cloud.ACCOUNT):
        try: servers.keys().drop(account)
        except Exception as e: bad = e
    if bad: raise bad


def drop(path):
    """Deletes a file, a folder with all in it, or a link. What a link points to stays."""
    def again(do, at, e):   # a file that may only be read
        os.chmod(at, stat.S_IWRITE)
        do(at)
    if linked(path) or not path.is_dir():
        if not os.path.lexists(path): return
        try: path.unlink()
        except PermissionError as e: again(os.unlink, path, e)
    else: shutil.rmtree(path, onexc=again)


def linked(path): return path.is_symlink() or path.is_junction()


def folder(root, seconds=15):
    """Deletes the folder and all in it. If the person has put it on another disk and left a link here, only what the app made goes there, and then the link."""
    if root.name != 'DENBOX AI': raise OSError('not the folder of the app')
    end = time.monotonic() + seconds
    while os.path.lexists(root):
        try:
            for path in (*(root / name for name in OURS), root) if linked(root) else (root,): drop(path)
        except OSError:   # the last programs of the window may still be closing
            if time.monotonic() > end: raise
        if os.path.lexists(root):
            if time.monotonic() > end: raise OSError('the folder is still there')
            time.sleep(.5)


def elsewhere(root):
    """Where data stays: the person has put the folder with the chats, or one inside it, in another place and left a link."""
    data = root / 'data'
    if linked(data): return [os.path.realpath(data)]
    try: return [os.path.realpath(p) for p in sorted(data.iterdir()) if linked(p)]
    except OSError: return []


def leave(root, delete=False):
    """One step that fails does not stop the others. Returns 0, or KEYS when keys may be left, and 1 when anything else is."""
    bad, still = 0, elsewhere(root) if delete else []
    for step in (rights, places, engine, browsers, *((keys, folder) if delete else ())):
        try: step(root)
        except Exception as e:
            print(f'{step.__name__}: {type(e).__name__}', file=sys.stderr)
            bad |= KEYS if step is keys else 1
    for place in still: print(place)
    return bad


if __name__ == '__main__': sys.exit(code(leave(pathlib.Path(sys.argv[1]), sys.argv[2:] == ['delete'])))
