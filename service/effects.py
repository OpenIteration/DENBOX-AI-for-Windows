"""What this app did that has an effect, written into the ledger (ledger.py, byte for byte the file of the Mac app): the one place that says what became of a step. compcontrol.py keeps what the panel shows of a task,
and takes how a step ended from here. A step is begun on the disk before the host hears of it. A look at the window that shows what it did confirms it; where nothing shows it, it is unknown, also after a crash, and it is
never done again by itself. No typed text is in the ledger, only its length, and of a temporary chat not even the name of the control."""
import contextlib, pathlib, sys

import macparts

L = macparts.load('ledger.py')
FILE = 'ledger/ledger.jsonl'
UNSENT = ('missed', 'refused', 'held')   # the host looked before it did anything, and did nothing (host/DesktopTarget.cs)
UNSURE = ' This could not be written down on this PC.'


def said(e): print('ledger:', type(e).__name__, file=sys.stderr, flush=True)   # only the kind


def opened(rooms, restored=False):
    """The ledger of the open data folder. What the last run left in the middle is unknown now, and no part of it is repeated. rooms: the chats that are there; after a restore the numbers mean other chats, so no name stays."""
    book = L['Ledger'](pathlib.Path(FILE).resolve())
    if not book.path.exists(): return book   # nothing was ever done here, and looking makes no file
    try: book.wake(); book.keep([] if restored else rooms); book.tidy()
    except Exception as e: said(e)   # it says so itself when something is to be done
    return book


def forget(book, rooms):
    for room in rooms if book.path.exists() else ():
        try: book.forget(room)
        except Exception as e: said(e)


def closed(book):
    """Afterwards nothing here holds a file of the folder."""
    if book.mine: book.mine.close(); book.mine = None


def begin(book, room, hidden, task, name, what, receipt, under=''):
    """On the disk before the step goes out. Gives its id. L['Refused'], with words for the person: then the step may not begin. receipt: the press of the button for just this step, or the gate, with the yes to the plan in `under`."""
    return book.begin('app', 'A step in a window' if hidden else name, L['digest'](what), receipt, room=None if hidden else room, task=task, under=under)


def end(book, id, state, saw):
    """How it ended, in the words of the host, and what the window showed then. False when that could not be written down: then it counts as unknown."""
    with contextlib.suppress(Exception):
        if state in ('verified', 'failed'): (book.confirm if state == 'verified' else book.fail)(id, L['proof']('control', saw))
        elif state in UNSENT: book.fail(id, L['proof']('unsent', state))
        else: book.lose(id, 'not seen')
        return True
    with contextlib.suppress(Exception): book.lose(id, 'not written')
    return False
