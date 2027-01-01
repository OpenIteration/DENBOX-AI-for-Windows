"""The record of what became of every step that matters (ledger.py, the file of the Mac app) on Windows: where it is, when it is opened, tidied and closed, and the steps in windows of other programs."""
import contextlib, os, pathlib, secrets, sys

import ledger

FOLDER = 'ledger'   # in the data folder. It is in no backup, and goes with the chats (backup.py)
NAMES = dict(press='Press something in “%s”', type='Type something into “%s”', adjust='Change something in “%s”')   # never what stands on the button, and never what was typed: this file outlives the chat

UNSURE = ' This could not be written down on this PC.'   # behind what the host said of a step whose end is not on the disk: then it counts as unknown


def said(e): print('ledger:', type(e).__name__, file=sys.stderr, flush=True)   # only the kind


class Ledger(ledger.Ledger):
    def __init__(self, rooms=()):
        """rooms: the chats that are there. The names of what was done in others go."""
        super().__init__(pathlib.Path(FOLDER).resolve() / 'ledger.jsonl')
        if not self.there(): return   # nothing was done yet, and a look makes no file
        try: self.wake(); self.keep(rooms); self.tidy()   # what the last run left in the middle is unknown from now on
        except (ledger.Refused, OSError) as e: said(e)    # it says so itself when something is to be done

    def there(self): return self.path.exists() or self.went.exists()   # one of the two without the other is a record with a gap, not none

    def all(self): return super().all() if self.there() else []   # a look makes no file
    def damaged(self): return super().damaged() if self.there() else 0

    def count(self, store):
        """How many orders and payments ever went out stands in the history, too, so that a record that is gone altogether is noticed at the next start."""
        if not self.there(): return
        try:
            with self.alone(): now = '%d %s' % (self.sent(), self.head())
            if now != store.prefs.get('sent.count'): store.setting('sent.count', now)
        except Exception as e: said(e)

    def compare(self, store):
        """At the start: whether the record still has what the history knows of it."""
        try:
            n, *head = str(store.prefs.get('sent.count') or '0').split()
            if self.there() or int(n): self.expect(int(n), ''.join(head))
        except Exception as e: said(e)

    def open(self, room):
        """Only tells a message what is under way in its chat (turnroom.py). A record that cannot be read stops no answer: what was done is not known then (truth.py), and no new step begins (before(), begin())."""
        try: return super().open(room)
        except ledger.Refused as e: said(e); return []

    def last(self, room):
        try: return super().last(room)
        except ledger.Refused as e: said(e); return None

    def forget_all(self, rooms):
        """These chats were deleted."""
        if not self.there(): return
        for room in rooms:
            try: self.forget(room)
            except (ledger.Refused, OSError) as e: said(e)

    def close(self):
        """Lets go of the file that shows that this program runs. Windows deletes no open file, so without this the folder could not be removed."""
        with self.lock:
            f, self.mine = self.mine, None
            if f:
                f.close()
                with contextlib.suppress(OSError): os.unlink(f'{self.path}.{self.me}.on')


class Step:
    """One step in a window of another program. It is on the disk before the host hears of it; when that fails, ledger.Refused is raised and nothing may be done."""
    def __init__(self, book, do, app, receipt, under='', room=None, task=None, hidden=False):
        """hidden: of a temporary chat, whose name and whose program stay out of the file."""
        self.book, self.id = book, book.begin('app', 'A step in a window' if hidden else NAMES[do] % app, ledger.digest([receipt, do]), receipt, None if hidden else room, task, under)

    def ends(self, state, seen=''):
        """state: what the host said, or 'unsent' when it never got the step. seen: what the window showed then. False if that could not be written down."""
        try:
            if state == 'verified': self.book.confirm(self.id, ledger.proof('control', seen or state))
            elif state in ('missed', 'refused', 'held', 'unsent'): self.book.fail(self.id, ledger.proof('unsent', state))   # the host says that it did not touch anything
            elif state == 'failed': self.book.fail(self.id, ledger.proof('control', seen or state))
            else: self.book.lose(self.id)   # it can have worked, and nothing proves it
            return True
        except (ledger.Refused, OSError) as e: said(e)   # it stays begun, which is read as unknown later
        with contextlib.suppress(ledger.Refused, OSError): self.book.lose(self.id, 'not written')
        return False


def task(message): return 'win:%d' % message if message else None   # the name under which the steps of one message stand in windows of other programs


def receipt(kind, task, n): return '%s:win-%s-%d' % (kind, task, n)


def token(): return secrets.token_hex(8)
