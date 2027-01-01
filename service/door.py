"""What a history may hold when it comes from somewhere else: with a backup, or from a damaged disk. The names of files in it become names of files of this app, so
only the form that the app itself gives them counts, and only the triggers of the store run in it. A backup with anything else is refused before something is replaced
(checked). At every start the same is put right without refusing (mended): then a wrong name counts as a file that is missing."""
import json, os, re, sqlite3, sys

import contract, parts, spare
from places import Refused

MADE = re.compile(r'Harbor-[0-9]{1,19}(\.[A-Za-z0-9]{1,20})+')   # a file of a message, as store.py names it
WAITS = re.compile(r'[0-9a-f]{32}(\.[a-z0-9]{1,20})')   # one that waits in the message box, as files.keep() here and attachments.py on the Mac name it
# The triggers of store.py, as SQLite writes them down. Their text is the same in every version of the Mac app so far. "create trigger if not exists" keeps another one with such a name, so the text counts.
OURS = {t.split()[2]: t for t in (
    'CREATE TRIGGER erase_prompt_revisions after delete on prompts begin delete from prompt_history where prompt=old.id; end',
    "CREATE TRIGGER local_new after insert on rooms when new.project like 'Case: %' begin update rooms set local='case' where id=new.id; end",
    "CREATE TRIGGER local_case after update of project on rooms when new.project like 'Case: %' begin update rooms set local='case' where id=new.id; end",
    "CREATE TRIGGER local_agent after insert on turns when new.kind='agent' begin update rooms set local='agent' where id=new.room and local=''; end",
    "CREATE TRIGGER local_agent_mended after insert on turns when new.kind='agent' begin update rooms set local='mended agent' where id=new.room and local='mended'; end",
    "CREATE TRIGGER local_branch after insert on rooms when new.parent is not null and new.local='' begin update rooms set local=coalesce((select local from rooms where id=new.parent),'') where id=new.id; end")}
PLAIN = re.compile(r'create\s+(table|index|unique\s+index)\s', re.I)
SEARCH = re.compile(r'create\s+virtual\s+table\s+\S+\s+using\s+fts5\s*\(', re.I)   # of Knowledge and of legal cases
CARD = dict.fromkeys(('id', 'name', 'file', 'ext', 'kind', 'label', 'mime', 'sha256', 'thumb'), str) | dict(size=int)   # the fields of such a file, as both apps write them
DEEP = 20_000   # characters of a record that can be nested too deeply to be read; ours are far shorter
FOREIGN = 'The chats in this backup hold something that DENBOX AI did not write there: %s. It may be made up, damaged, or from a newer version. Nothing was changed.'
MOST = 1 << 53
BACK = 'It came back with a backup. “Send now” asks it.'   # as on the Mac
EACH, RECORDS = 900_000, 1_500_000   # bytes of the longest text that the page gets, so that it can also send it back, and of all records beside the texts
NOTICE = re.compile(r'\n\n\[DENBOX AI shows only the first ([0-9,]+) characters of this text here, because it is too long to show whole\. Save the conversation as a file to read all of it\.\]\s*\Z')


def strange(db, ours=OURS, search=False):
    """[(kind, name)] of what does something by itself in a database and is not from us. The text decides and not the kind that stands beside it, because SQLite goes by the text."""
    out = []
    for _, kind, name, text in parts.listed(db):
        text = parts.plain(text or '').strip()
        if text and not PLAIN.match(text) and not (search and SEARCH.match(text)) and parts.plain(ours.get(name) or '') != text: out.append((str(kind), str(name)))
    return out


def missing(name):
    """A name of our form that no file has: the numbers of files begin with 1."""
    end = re.search(r'\.[A-Za-z0-9]{1,20}\Z', name) if isinstance(name, str) else None
    return 'Harbor-0' + (end[0] if end else '.txt')


class NoNumber(Exception):
    """A record holds NaN or Infinity."""


def never(_): raise NoNumber


def read(text):
    """(the JSON in a record, whether it can be read). Nesting without end is damage, too, and so are NaN and Infinity: Python takes them, and the page ends in the middle of the chat."""
    try: return json.loads(text, parse_constant=never), True
    except (ValueError, TypeError): return None, True   # the store reads nothing from it, so it names no file
    except (RecursionError, NoNumber): return None, False


def names(text, attached=False):
    """A record of the files of a message as it may stand in the history. `attached`: the one with a line for each file."""
    said, fine = read(text)
    if fine and said is None: return text
    if not isinstance(said, list): return '[]'
    if attached: right = [a if 'file' not in a or named(a['file'], MADE) else a | dict(file=missing(a['file'])) for a in said if isinstance(a, dict)]
    else: right = [n if named(n, MADE) else missing(n) for n in said]
    return text if right == said else json.dumps(right)


def named(name, form): return isinstance(name, str) and bool(form.fullmatch(name))


def card(text):
    """The same for a file that waits in a message box; None when nothing can be shown of it. It goes to the page as it is, so every field has to be of its kind, and none may hold more fields."""
    try: said = json.loads(text)
    except (ValueError, TypeError, RecursionError): return None
    if not isinstance(said, dict) or not all(isinstance(said.get(k), str) for k in ('id', 'name', 'file')): return None
    right = contract.mended({k: v for k, v in said.items() if (type(v) is CARD[k] if k in CARD else not isinstance(v, (dict, list)))})
    if not named(right['file'], WAITS): right['file'] = '0' * 32 + os.path.splitext(missing(right['file']))[1].lower()
    return text if right == said else json.dumps(right)


def stats(text):
    """The same for what is kept beside an answer. The page draws the passages of Knowledge that it cites from it, so these have to be of their kind; without them the answer shows its sources as text."""
    said, fine = read(text)
    if not fine or not isinstance(said, dict): return ''
    good = (lambda v: isinstance(v, list) and all(isinstance(s, dict) and contract.whole(s.get('n')) and contract.whole(s.get('page')) and all(isinstance(s.get(k), str) for k in ('name', 'sha256', 'ext', 'place', 'text')) for s in v)), lambda v: isinstance(v, list) and len(v) == 3 and all(map(contract.whole, v))
    right = {k: v for k, v in said.items() if k not in ('sources', 'cited') or good[k == 'cited'](v)}
    if 'sources' not in right and '"sources"' in json.dumps(right): return ''   # the page looks for the word
    return text if right == said else json.dumps(right)


def question(text):
    """The same for a question that waits. Its words go to the page as they are, too."""
    try: said = json.loads(text); right = contract.mended(said)
    except (ValueError, TypeError): return text   # the store reads nothing from it
    except RecursionError: return ''
    return text if right == said or not isinstance(said, dict) else json.dumps(right)


def wrong(db):
    """(table, column, number of the row, what may stand there) of every record that is not as the app writes it."""
    turns = spare.columns(db, 'turns')
    for column in ('files', 'attached'):
        if column in turns:
            for row, text in db.execute(f"select rowid,{column} from turns where {column} not in ('[]','')"):
                if (right := names(text, column == 'attached')) != text: yield 'turns', column, row, right
    if 'stats' in turns:
        for row, text in db.execute("select rowid,stats from turns where length(stats)>? or instr(stats,'NaN') or instr(stats,'Infinity') or instr(stats,'sources') or instr(stats,'cited')", (DEEP,)):
            if (right := stats(text)) != text: yield 'turns', 'stats', row, right
    if 'waiting' in spare.columns(db, 'rooms'):
        for row, text in db.execute("select rowid,waiting from rooms where waiting<>''"):
            if (right := question(text)) != text: yield 'rooms', 'waiting', row, right
    if 'card' in spare.columns(db, 'staged'):
        for row, text in db.execute('select rowid,card from staged'):
            if (right := card(text)) is None or right != text: yield 'staged', 'card', row, right


# The warning above what a version of the Mac app before 0.17.0 worked out in a legal case, word for word as that app puts it there (Store.distrust in upstream/store.py,
# which windows.store() switches off). Those results called dates, quotations and court decisions checked that had not been compared.
CASE_RESULTS = ('**Contradiction review · ', '**Nexus analysis · ', '**Adversarial review · ', '**Draft declaration · ', '**Case preparation memorandum · ', '**Corroboration matrix · ', '**Quotation check · ', '*Source check: ')
DISTRUST = ('⚠️ **An earlier version of DENBOX AI made this, and its checks cannot be relied on.** It could call dates, quotations and court decisions checked or sourced that stand in none of '
            'your documents, and leave documents out without saying so. The same goes for the files made with it. Do not sign or file any of it. Send the request again for a new result.\n\n')


def warned(answer):
    """An answer of a legal case that nothing vouches for, with the warning above it if it is one of those results."""
    return DISTRUST + answer if DISTRUST[:60] not in answer and any(m in answer for m in CASE_RESULTS) else answer


OPENED = 1   # user_version of a history that DENBOX AI for Windows has had open, see windows.quick(). Neither app uses it for anything else, and it is no setting


def distrust(db, after=0):
    """The warning in every legal case of this history, above the results that are not known to come from a newer version. `after`: only messages with a higher number."""
    turns = spare.columns(db, 'turns')
    if not {'response', 'room'} <= turns or 'project' not in spare.columns(db, 'rooms'): return
    old = 'known=0 and ' if 'known' in turns else ''   # without the column, 0.16 has written all of it
    db.execute(f"update turns set response=?||response where {old}id>? and response is not null and instr(response,?)=0 and ({' or '.join(['instr(response,?)'] * len(CASE_RESULTS))}) "
               "and room in (select id from rooms where project like 'Case: %')", (DISTRUST, after, DISTRUST[:60], *CASE_RESULTS))


def checked(name):
    """The history of a backup, before it is taken. What says that it was looked at already is forgotten: the store then marks every chat again that has to stay on this PC.
    So is the note where the text of a message came from, because anybody can write it: a restored chat goes to no other program (servers.stays)."""
    with spare.opened(name) as db:
        if found := strange(db): raise Refused(FOREIGN % f'a command that would run by itself (“{parts.told(found[0][1])}”)')
        if found := parts.foreign(db): raise Refused(FOREIGN % f'a table or another part that is not one of its own (“{found[0]}”)')
        sorted_again(db)
        counted(db)
        apart(db)
        spare.tasks(db)
        found = list(wrong(db))
        if any(column not in ('stats', 'waiting') for _, column, _, _ in found): raise Refused(FOREIGN % 'the name of an attached file that is not one of its own')
        with db:
            for table, column, row, right in found: db.execute(f'update {table} set {column}=? where rowid=?', (right, row))   # these name no file, so they are put right as at a start
            if 'k' in spare.columns(db, 'settings'): db.execute("delete from settings where k in ('local.seen','replies') or k glob 'reply:*'")   # the last two: the receipts of messages, which belong to the page that sent them, and how their answers stood
            distrust(db)   # before the next line: after it, nothing tells a result of an old version from a newer one
            if 'known' in spare.columns(db, 'turns'): db.execute('update turns set known=0')
            if 'waiting' in spare.columns(db, 'rooms'):   # nothing is asked, and no model fetched, before the person presses something here
                for row, text in db.execute("select rowid,waiting from rooms where waiting<>''").fetchall():
                    said, _ = read(text)
                    db.execute('update rooms set waiting=? where rowid=?', (json.dumps(said | dict(why=BACK)) if isinstance(said, dict) else '', row))


def apart(db):
    """What still names a chat, a message, a prompt or an assistant that is not there would belong to the next new one, because that gets the number. A number below zero
    is never given out, so the rows stay and belong to nobody."""
    with db:
        for table, column, of in (('turns', 'room', 'rooms'), ('staged', 'room', 'rooms'), ('schedules', 'room', 'rooms'), ('rooms', 'parent', 'rooms'), ('rooms', 'assistant', 'assistants'),
                                  ('feedback', 'turn', 'turns'), ('prompt_history', 'prompt', 'prompts')):
            if column in spare.columns(db, table): db.execute(f'update {table} set {column}=-{column} where {column}>0' + (f' and {column} not in (select id from {of})' if spare.columns(db, of) else ''))


def counted(db):
    """Every new row gets the next number, so there has to be one. The page knows no larger ones than MOST."""
    for table in ('turns', 'rooms', 'prompts', 'prompt_history', 'memory', 'assistants', 'agent_runs', 'agent_kept'):
        if spare.columns(db, table) and (db.execute(f'select max(rowid) from {table}').fetchone()[0] or 0) >= MOST: raise Refused(FOREIGN % 'a number that is too large')
    with db:   # without a counter, the next number comes from the rows
        if spare.columns(db, 'sqlite_sequence'): db.execute("delete from sqlite_sequence where typeof(seq)<>'integer' or seq>=?", (MOST,))
        if 'k' in spare.columns(db, 'settings'): db.execute("delete from settings where k='lastturn' and (length(v)>12 or v glob '*[^0-9]*')")


def sorted_again(db):
    """An index can hold another word for a row than its table does. A search goes by the index then, so a change would miss the row. Made again, both say the same."""
    try: db.execute('reindex')
    except sqlite3.IntegrityError: raise Refused(FOREIGN % 'two rows where only one can be') from None


def quiet(name, which):
    """The same for the documents of Knowledge and for legal cases; `which` of parts.PARTS. They have no triggers at all. A damaged one is no reason to refuse the chats; it is not opened then."""
    try:
        with spare.opened(name) as db:
            if found := strange(db, {}, True): raise Refused(FOREIGN % f'a command that would run by itself (“{parts.told(found[0][1])}”)')
            if found := parts.foreign(db, which): raise Refused(FOREIGN % f'a table or another part that is not one of its own (“{found[0]}”)')
            sorted_again(db)
    except sqlite3.DatabaseError as e:
        if not spare.damaged(e): raise   # whatever else cannot be read is no reason to look away


def still(db, ours=OURS, search=False):
    """Takes out what would run by itself and is not from us. Returns how many."""
    found = [(k, n.replace('"', '""')) for k, n in strange(db, ours, search) if k in ('trigger', 'view')]
    for kind, name in found: db.execute(f'drop {kind} "{name}"')
    return len(found)


def mended(name=spare.FILE):
    """At every start, before the store opens the history and its triggers can run. It never keeps the app from opening: what cannot be read or changed here is for the store to say."""
    if not os.path.exists(name): return
    try:
        with spare.opened(name) as db, db:
            count = still(db)
            for table, column, row, right in list(wrong(db)):
                if right is None: db.execute(f'delete from {table} where rowid=?', (row,))
                else: db.execute(f'update {table} set {column}=? where rowid=?', (right, row))
                count += 1
            # A history that comes from the Mac can hold results of its older versions. As that app does: all of one that 0.16 wrote last, and else what came since the last start.
            # The second only until Windows has had it open: what is added here carries no `known` either, also when a newer version vouched for it, and an import has seen to it.
            if 'known' not in spare.columns(db, 'turns'): distrust(db)
            elif 'k' in spare.columns(db, 'settings') and db.execute('pragma user_version').fetchone()[0] != OPENED:
                if (seen := str((db.execute("select v from settings where k='local.seen'").fetchone() or [''])[0])).isdecimal() and len(seen) < 19: distrust(db, int(seen))
        if count: print('history: put right,', count, file=sys.stderr, flush=True)
    except sqlite3.Error as e:
        if type(e) is not sqlite3.DatabaseError: print('history:', type(e).__name__, file=sys.stderr, flush=True)   # that one is for a file that is no database


def rest(page): return len(json.dumps({k: v for k, v in page.items() if k != 'rows'}))


def crowded(store, chats):
    """Whether the list of the chats would become too long for one line to the host with these from a file. The list holds the instructions of every chat, too."""
    more = sum(len(json.dumps([str(c.get(k) or '')[:most] for k, most in (('title', 64), ('project', 64), ('instructions', 1800))])) + 200 for c in chats if isinstance(c, dict))
    return rest(store.packet()) + more > contract.LIMITS['answer_bytes'] - 2_000_000


def size(text): return len(json.dumps(text)) if isinstance(text, str) else 0


def fair(sizes, room):
    """The most that each may have, so that all fit into the room: the short ones whole, the others the same."""
    left, most = max(room, 0), 0
    for at, n in enumerate(sorted(sizes)):
        most = max(most, left // (len(sizes) - at))
        left -= min(n, left // (len(sizes) - at))
    return most


def shown(page):
    """The messages of a page, cut openly when they are too much for one line to the host: an imported chat can hold a text of any length, and it must not hide the others."""
    rows = page['rows']
    if 12 * sum(len(t) for r in rows for t in r if isinstance(t, str)) <= EACH: return rows   # no character takes more than twelve
    most = fair([size(t) for r in rows for t in r[3:]], RECORDS)
    rows = [(*r[:3], *(('[]' if t.startswith('[') else '') if size(t) > most else t for t in r[3:])) for r in rows]   # ours are far shorter, and half a record says nothing
    bare = len(json.dumps([(r[0], '', '', *r[3:]) for r in rows]))
    most = min(EACH, fair([size(t) for r in rows for t in r[1:3]], contract.LIMITS['answer_bytes'] - rest(page) - bare - 1_000_000))
    return [(r[0], cut(r[1], most), cut(r[2], most), *r[3:]) for r in rows]


def cut(text, most):
    if size(text) <= most: return text
    room = max(most - 400, 0)   # for the end below
    part = text[:room * len(text) // size(text)]
    while size(part) > room: part = part[:len(part) * 9 // 10]
    return part + closing(part) + f'\n\n[DENBOX AI shows only the first {len(part):,} characters of this text here, because it is too long to show whole. Save the conversation as a file to read all of it.]'


def closing(text):
    """What ends a block of code, a formula or a piece of HTML that is still open at the end of a text, so that the page shows what follows as words."""
    fence = None
    for line in text.split('\n'):
        if not (m := re.match(r' {0,3}(`{3,}|~{3,})(.*)', line)): continue
        if not fence:
            if m[1][0] == '~' or '`' not in m[2]: fence = re.match(' *', line)[0] + m[1]
        elif m[1].startswith(fence.strip()) and not m[2].strip(): fence = None
    if fence: return '\n' + fence if len(fence) < 200 else ''   # nobody writes a longer one, and the end has to fit, too
    last = text[text.rfind('\n\n') + 1:]
    if last.count('$$') % 2: return '\n$$'
    for start, end in (('<!--', '-->'), ('<![CDATA[', ']]>'), ('<?', '?>')):
        if (at := text.rfind(start)) >= 0 and end not in text[at:]: return end
    for tag in ('script', 'style', 'pre', 'textarea'):
        if (at := text.lower().rfind('<' + tag)) >= 0 and f'</{tag}' not in text[at:].lower(): return f'</{tag}>'
    return ''


def whole(text, rows, column, id=None):
    """A text that the page sends back, with what was cut off for it. `rows`: what the page shows, whole; `id`: the message whose text this is, when that is known: then its
    beginning may have been changed. A text that is not found stays as it is, with the notice in it."""
    if not isinstance(text, str) or not (said := NOTICE.search(text)): return text
    n, head = int(said[1].replace(',', '')), text[:said.start()]
    texts = {r[0]: r[column] for r in rows if isinstance(r[column], str) and len(r[column]) > n}
    if id in texts: return head.removesuffix(closing(texts[id][:n])) + texts[id][n:]
    found = {head[:len(head) - len(end)] + t for t in texts.values() if head.endswith(end := t[:n] + closing(t[:n]))}
    return found.pop() if len(found) == 1 else text
