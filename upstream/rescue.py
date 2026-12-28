"""A damaged chat history: every row that can still be read goes into a new file, which takes its place. The damaged file is kept.

SQLite stops at the first page that it cannot read, and everything behind that page is out of reach with it, often the whole list of chats. This reads the file page by page
(sqlite.org/fileformat2.html), so a damaged place costs what stood in it and nothing else. The app loads this module only when the file is damaged."""
import bisect, collections, json, os, pathlib, re, runpy, shutil, sqlite3, struct, time

OWN = runpy.run_path(str(pathlib.Path(__file__).with_name('own.py')))
NAMELESS = 'Chat without its name'
NEW = 'history.mending.db'
TAILS = '-journal', '-wal', '-shm'
NOTE = 'told.history'   # the setting that holds what to tell the person, until it was shown
Row = collections.namedtuple('Row', 'page at size here more id')   # its record begins at `at` with `here` bytes in the page, and goes on at the page `more`


def number(b, i):
    """A number as SQLite packs it, in one to nine bytes, and the place behind it."""
    v = 0
    for n in range(i, i + 8):
        v = v << 7 | b[n] & 127
        if b[n] < 128: return v, n + 1
    v = v << 8 | b[i + 8]
    return v - (v >> 63 << 64), i + 9


def fields(b, i, size):
    """The columns of the record that begins at b[i]: [(kind, begin, end)], counted from its begin. An error if there is none: its sizes have to add up exactly."""
    end, n = number(b, i); at, end, out = end, i + end, []
    while n < end:
        kind, n = number(b, n)
        if kind < 0 or kind in (10, 11): raise ValueError(kind)
        to = at + ((0, 1, 2, 3, 4, 6, 8, 8, 0, 0)[kind] if kind < 12 else kind - 12 >> 1); out.append((kind, at, to)); at = to
    if n != end or at != size: raise ValueError(size)
    return out


class Odd(str): """A text whose bytes are not those of a text."""


class File:
    """The pages of a database and the rows in them. No number in the file is trusted: it can lead nowhere, or to a page that does not fit."""
    def __init__(self, path):
        self.f = os.open(path, os.O_RDONLY); self.size = 4096; head = self.page(1); sound = head[:16] == b'SQLite format 3\0'; n = int.from_bytes(head[16:18])
        if sound and n in (1, *(1 << i for i in range(9, 16))): self.size = 65536 if n == 1 else n
        self.room = self.size - (head[20] if sound else 0); self.count = os.fstat(self.f).st_size // self.size; self.empty = bytes(self.size)
        self.meant = max(self.count, int.from_bytes(head[28:32]) if sound else 0)   # so many pages it had, if it was cut off
        self.code = {2: 'utf-16-le', 3: 'utf-16-be'}.get(head[59] if sound else 1, 'utf-8'); self.free = self.unused(head) if sound else set()

    def close(self): os.close(self.f)

    def page(self, n):
        """The bytes of a page, or none if the disk cannot read it or the file ends before."""
        try: b = os.pread(self.f, self.size, (n - 1) * self.size) if n > 0 else b''
        except OSError: b = b''
        return b if len(b) == self.size else b''

    def unused(self, head):
        """The pages that SQLite keeps for later. If their list does not add up, it is not believed."""
        out, n = set(), int.from_bytes(head[32:36])
        while 0 < n <= self.count and n not in out:
            b = self.page(n); out.add(n)
            if not b: break
            out |= {int.from_bytes(b[i:i + 4]) for i in range(8, 8 + 4 * min(int.from_bytes(b[4:8]), self.room // 4 - 2), 4)}; n = int.from_bytes(b[:4])
        return out if len(out) == int.from_bytes(head[36:40]) else set()

    def many(self, n):
        """How many entries this page says it has."""
        h = 100 * (n == 1); return int.from_bytes(self.page(n)[h + 3:h + 5])

    def places(self, b, h):
        """Where the entries of a page begin. h: where its own head begins."""
        first = h + (12 if b[h] in (2, 5) else 8); many = min(int.from_bytes(b[h + 3:h + 5]), (self.room - first) // 2)
        return [at for i in range(first, first + 2 * many, 2) if first < (at := int.from_bytes(b[i:i + 2])) < self.room]

    def tree(self, root, kinds):
        """The pages of a table (kinds 5, 13) or an index (2, 10), from its first page on: ({page: kind}, whether it names one that is not its own, whether such a one held rows)."""
        out, gap, lost, todo = {}, False, False, [(root, True)]
        while todo:
            n, rows = todo.pop(); b = self.page(n); h = 100 * (n == 1); kind = b[h] if b else 0
            if n in out: continue
            if kind not in kinds: gap = True; lost |= rows; continue
            out[n] = kind
            if kind == kinds[0]:
                below = [int.from_bytes(b[at:at + 4]) for at in self.places(b, h)] + [int.from_bytes(b[h + 8:h + 12])]
                deep = any((self.page(c) or b'\0')[0] == kinds[0] for c in below); todo += [(c, not deep) for c in below]   # a lost page that only leads on to others costs no row
        return out, gap, lost

    def rows(self, n):
        """The rows of a page of a table, those with a complete record: [(row, kinds of its columns)]."""
        b = self.page(n); out = []
        for at in self.places(b, 100 * (n == 1)):
            try:
                size, i = number(b, at); id, i = number(b, i); here = self.here(size)
                if 0 < size < 1 << 31 and i + here <= self.room: out.append((Row(n, i, size, here, int.from_bytes(b[i + here:i + here + 4]) if here < size else 0, id), [k for k, _, _ in fields(b, i, size)]))
            except (IndexError, ValueError): pass
        return out

    def here(self, size):
        """How many bytes of a record this long stand in the page itself."""
        if size <= self.room - 35: return size
        least = (self.room - 12) * 32 // 255 - 23; some = least + (size - least) % (self.room - 4)
        return some if some <= self.room - 35 else least

    def entries(self, root):
        """What an index holds, as numbers: [(first column, second column, ...)]."""
        for n in self.tree(root, (2, 10))[0]:
            b = self.page(n)
            for at in self.places(b, 0):
                try:
                    size, i = number(b, at + 4 * (b[0] == 2)); out = tuple(self.value(k, b[i + x:i + y]) for k, x, y in fields(b, i, size))
                    if size < 100 and all(type(v) is int for v in out): yield out
                except (IndexError, ValueError): pass

    def value(self, kind, b):
        if kind in (0, 8, 9): return (None, 0, 1)[max(0, kind - 7)]
        if kind < 8: return int.from_bytes(b, signed=True) if kind < 7 else struct.unpack('>d', b)[0]
        if kind % 2 == 0: return bytes(b)
        try: return b.decode(self.code)
        except UnicodeDecodeError: return Odd(b.decode(self.code, 'replace'))

    def chains(self, rows, trees, sane=lambda row, values: True, sign=lambda row: None):
        """Where each long row goes on: {row: [page, or None for one that is lost]}. A page belongs to one row. trees: the pages that hold rows themselves. sane: whether a row can say this.
        sign: (place in the record, bytes) that only this row has, if that is known from elsewhere."""
        step, out, broken, claims = self.room - 4, {}, [], collections.Counter(); fine = lambda row, chain: sane(row, self.values(row, chain))
        for row in rows:
            if not row.more: continue
            many, chain, n, bad = -(-(row.size - row.here) // step), [], row.more, None
            while len(chain) < many:
                b = self.page(n) if 0 < n <= self.meant else None
                if b is None: bad = max(len(chain) - 1, 0); break   # the page before leads nowhere, so it is not what it was
                if not b or b == self.empty or n in trees or n in chain: bad = len(chain); break
                chain.append(n); n = int.from_bytes(b[:4])
            else: bad = many - 1 if n else None
            if bad is None: out[row] = chain; claims.update(chain)
            else: broken.append([row, many, chain, bad, chain[bad] if bad < len(chain) else n])
        jumps = lambda chain: sum(y != x + 1 for x, y in zip(chain, chain[1:])); meet = lambda chain: next((i for i, n in enumerate(chain) if n in used), None)
        # Two that meet: foreign bytes led one of them astray. It is the one that says odd things then, or that jumps about in the file, because SQLite fills pages in a line.
        doubt = [(not fine(row, chain), jumps(chain), row, chain) for row, chain in out.items() if any(claims[n] > 1 for n in chain)] if any(k > 1 for k in claims.values()) else []
        for *_, row, chain in doubt: del out[row]
        used = {n for chain in out.values() for n in chain}
        for *_, row, chain in sorted(doubt, key=lambda v: v[:2]):
            if (i := meet(chain)) is None: used.update(chain); out[row] = chain
            else: broken.append([row, len(chain), chain, len(chain) - 1, 0])
        if not broken: return out
        # What stood behind a lost page is still there, only nothing leads to it.
        used |= trees | self.free; left = {n: int.from_bytes(b[:4]) for n in range(2, self.count + 1) if n not in used and (b := self.page(n)) and b != self.empty}
        heads, ends = {v[0].more for v in broken}, []                     # the pages to which a row leads itself; the loose ends, each up to its last page
        for n in left.keys() - set(left.values()) - heads:
            chain = [n]
            while (n := left.get(n)) and n not in chain: chain.append(n)
            if n == 0: ends.append(chain)
        def signed(row, many):
            """The loose ends that carry the sign of this row, or None if that says nothing."""
            x, own = sign(row) or (0, b''); n, i = divmod(x - row.here, step)
            return [c for c in ends if many - n <= len(c) < many and self.page(c[n - many])[4 + i:4 + i + len(own)] == own] if own and n >= 0 and i + len(own) <= step else None
        def line(n, need):
            """The next pages from n on, with None for a further lost one. Nothing, if they do not lead on to each other up to the last one."""
            out = []
            while len(out) < need:
                if n in used or n in heads or n > self.meant: return
                to = left.get(n, -1); leads = to == 0 if len(out) == need - 1 else 0 < to <= self.meant and to not in used
                out.append(n if leads else None); n = to if leads else n + 1
            return out
        for v in broken: v.append(signed(v[0], v[1]))
        for row, many, chain, bad, at, fit in sorted(broken, key=lambda v: (not v[5], v[4] + 1 not in left, jumps(v[2]))):
            if (i := meet(chain)) is not None and i <= bad: bad = max(i - 1, 0); at = chain[bad]
            fit = fit and sorted((c for c in fit if not used.intersection(c)), key=lambda c: len(c) != many - bad - 1)
            if fit and len(fit[0]) >= many - bad: bad = many - len(fit[0]) - 1; at = -1   # it went astray before that
            need = many - bad - 1; chain = chain[:bad] + [None]; tail = line(at + 1, need)
            if tail and not fine(row, chain + tail): tail = None
            if fit is None and tail is None:                              # by its length then
                free = [c for c in ends if len(c) <= need and not used.intersection(c)]; fit = [c for c in free if len(c) == need and fine(row, chain + c)] or free * (len(broken) == len(ends) == 1)
                if len(fit) > 1: fit = []
            if fit and not (tail and tail[-1] == fit[0][-1]): tail = [None] * (need - len(fit[0])) + fit[0]
            out[row] = chain + (tail or [None] * need); used.update(n for n in out[row] if n)
        return out

    def values(self, row, chain=()):
        """The columns of a row: [value], and for one with a lost part a list of what is left, with the number of lost bytes in their place."""
        b, holes = bytearray(self.page(row.page)[row.at:row.at + row.here]), []; out = []
        for n in chain:
            if n is None: holes.append((len(b), len(b) + self.room - 4))
            b += (self.page(n) if n else self.empty)[4:self.room]
        for kind, x, y in fields(b, 0, row.size):
            cut = [(max(x, p), min(y, q)) for p, q in holes if p < y and q > x]
            if not cut: out.append(self.value(kind, b[x:y])); continue
            left = []
            for p, q in cut:
                if p > x and kind % 2: left.append(b[x:p].decode(self.code, 'ignore'))
                left.append(q - p); x = q
            if y > x and kind % 2: left.append(b[x:y].decode(self.code, 'ignore'))
            out.append(left)
        return out


def tables():
    """The tables that the app makes: {name: (the text that makes it, with every column; [(column, type)]; how many columns the first version had)}."""
    out, db = {}, sqlite3.connect(':memory:')
    for (kind, name), (text, more) in OWN['PARTS'][0].items():
        if kind != 'table' or name == 'sqlite_sequence': continue
        text = text[:-1] + ''.join(', ' + c for c in more) + ')'; db.execute(text)
        columns = [(c[1], 'number' if c[5] and c[2].lower() == 'integer' else c[2].lower()) for c in db.execute('pragma table_info(%s)' % name)]; out[name] = text, columns, len(columns) - len(more)
    db.close(); out['sqlite_sequence'] = None, [('name', 'text'), ('seq', 'integer')], 2
    out['sqlite_master'] = None, [('type', 'text'), ('name', 'text'), ('tbl_name', 'text'), ('rootpage', 'integer'), ('sql', 'text')], 5
    return out


def fits(table, kinds, exactly):
    """Whether a row with columns of these kinds can be one of this table."""
    _, columns, least = table
    return least <= len(kinds) <= len(columns) and all(k == 0 if t == 'number' else not exactly or k == 0 or (k > 12 and k % 2 if t == 'text' else k < 10) for (_, t), k in zip(columns, kinds))


# The texts of a person, by table. One with a lost part is kept, and says so where the part is missing. Of every other table only complete rows are taken.
TEXTS = dict(turns=('question', 'response', 'extract', 'partial'), rooms=('title', 'instructions', 'draft'), prompts=('title', 'text'), prompt_history=('title', 'text'), memory=('text',),
             assistants=('name', 'instructions'), schedules=('title', 'prompt'), agent_runs=('task', 'answer'))
CODED = 'files', 'attached', 'stats', 'waiting', 'docs', 'steps', 'saved', 'tools', 'env', 'secrets', 'links', 'card'   # never written by a person: empty, or a list in brackets
WHY = 'this part of the chat history was damaged'
QUESTION, ANSWER = '[This message cannot be read: %s.]' % WHY, '*The answer that stood here cannot be read: %s.*' % WHY
# How a person knows these lists. The others hold nothing that somebody would miss.
LISTS = dict(settings='Preferences', prompts='saved prompts', memory='Memory', assistants='Assistants', schedules='scheduled tasks', links='connections', plugins='plugins', skill_use='skills',
             folders='the projects on the Code page', agent_runs='the records of agent tasks', agent_kept='the kept steps of agent tasks',
             **dict.fromkeys(('linked', 'linked_branches', 'linked_revisions', 'linked_sources'), 'linked documents'), **dict.fromkeys(('scenes', 'scene_revisions', 'scene_assets'), '3D scenes'))
ALIKE = ('linked_revisions', 'scene_revisions'), ('linked_branches', 'scene_assets')   # the columns of these two are the same, so only what a row says tells them apart


def told(v, kept):
    """What the person reads. v: what mend() returns; kept: the name of the damaged file."""
    many = lambda n, one, more: '1 ' + one if n == 1 else '{:,} {}'.format(n, more)
    out = ['Some messages cannot be read. How many is not known.'] if v['unsure'] else []
    if v['gone']: out.append(many(v['gone'], 'message cannot be read. Its place in the chat is marked.', 'messages cannot be read. Their places in the chats are marked.'))
    if v['cut']: out.append(many(v['cut'], 'message has lost a part, and says so there.', 'messages have lost a part, and say so there.'))
    if v['nameless']: out.append(many(v['nameless'], 'chat has lost its name and is called “%s” now.' % NAMELESS, 'chats have lost their names and are called “%s” now.' % NAMELESS))
    if v['lists']: out.append('Please look at these too, something can be missing there: %s.' % ', '.join(v['lists']))
    return ' '.join(['A part of the file with your chat history was damaged. DENBOX AI has put everything that can be read into a new one' + ('.' if out else ', and nothing is missing.'), *out,
                     'A text can stand in the wrong message now, and something you deleted can be back. So none of your earlier chats goes to a cloud model, to another AI program or into an export until you allow it, once in each chat.',
                     'To be safe, connections, plugins, skills, scheduled tasks, cloud answers and the trust in folders on the Code page are off now. Switch on again what you know: in Preferences under Tools, Plugins, Skills and Schedule, on the Code page, and when you next choose a cloud model.',
                     'The damaged file is kept as %s in the DENBOX AI data folder.' % kept])


def text(parts, answer=False):
    """A text with lost parts, which says how much is missing and where."""
    said = lambda n: ('\n\n*%s*\n\n' if answer else ' [%s] ') % ('%s characters are missing here: %s.' % ('About {:,}'.format(n) if n > 99 else 'A few', WHY))
    return ''.join(p if isinstance(p, str) else said(p) for p in parts).strip()


def says(row):
    """The table in ALIKE of a row with these columns, or None if that cannot be told."""
    if len(row) == 6:                                                 # what can be done again is a list in brackets; an asset is named by its SHA-256
        return ALIKE[1][0] if isinstance(row[4], str) and row[4][:1] == '[' else ALIKE[1][1] if isinstance(row[2], str) and re.fullmatch('[0-9a-f]{64}', row[2]) else None
    try: v = json.loads(row[-1])
    except (TypeError, ValueError, RecursionError): return
    if not isinstance(v, dict) or 'schema' not in v: return
    have = len(v.keys() & {'objects', 'materials', 'lights', 'camera', 'anim'})
    return ALIKE[0][1] if have == 5 else None if have else ALIKE[0][0]


def mend(old, new, artifacts='artifacts'):
    """Writes everything that can be read in the damaged history `old` into the new file `new`. Returns what became of it, or None if there is nothing to read in it."""
    f, all_ = File(old), tables()
    try: return _mend(f, all_, new, artifacts)
    finally: f.close()


def _mend(f, all_, new, artifacts):
    leaves = {}                                                       # every page with rows: {page: [(row, kinds)]}
    for n in range(1, f.count + 1):
        b = f.page(n)
        if b and b[100 * (n == 1)] == 13: leaves[n] = f.rows(n)
    def belongs(n, tables):
        """The table to which the rows of a page belong by their form. One with exactly so many columns goes before one that has got more since."""
        could = [t for t in tables if leaves[n] and all(fits(all_[t], k, True) for _, k in leaves[n])]
        return min(could, key=lambda t: len(leaves[n][0][1]) not in (all_[t][2], len(all_[t][1])), default=None)
    plan, gap, _ = f.tree(1, (5, 13)); first = [n for n in leaves if n in plan or gap and n not in f.free and belongs(n, all_) == 'sqlite_master']
    known, trees = {}, set(plan) | set(leaves)                        # what the file says about itself: {name: first page}
    where, lost, open_ = {n: 'sqlite_master' for n in first}, set(), set()   # {page: its table}; the tables that miss rows; those that miss any page, so that it can be one to which nothing leads
    for n in first:
        mine = [r for r, k in leaves[n] if fits(all_['sqlite_master'], k, True)]; chains = f.chains(mine, trees)
        for v in (f.values(r, chains.get(r, ())) for r in mine):
            if v[0] not in ('table', 'index') or type(v[3]) is not int or isinstance(v[1], list): continue
            found, missing, gone = f.tree(v[3], (5, 13) if v[0] == 'table' else (2, 10)); trees.update(found); known.setdefault(v[1], v[3])
            if v[0] == 'table': where.update({n: v[1] for n in found if n not in where}); open_.update([v[1]] * missing); lost.update([v[1]] * gone)
    open_ |= all_.keys() - known.keys()
    places, lists = {}, {}                                            # {message: (chat, place in the chat or None)}, from the two lists that SQLite keeps beside the messages; those of them that miss no page
    for name in ('by_slot', 'by_room'):
        ids = set()
        for v in f.entries(known.get(name, 0)):
            if len(v) == (4 if name == 'by_slot' else 3) and v[-1] == v[-2] and 0 < v[-1] < OWN['LIMIT']: ids.add(v[-1]); places.setdefault(v[-1], (v[0], v[1] if name == 'by_slot' else None))
        if not f.tree(known.get(name, 0), (2, 10))[1]: lists[name] = ids
    # A page at the top that is older than those below it looks sound and leads to only some of them. The two lists then name messages that no page led to,
    # and those are looked for on the pages to which nothing leads.
    if places.keys() - {r.id for n in leaves if where.get(n) == 'turns' for r, _ in leaves[n]}: open_.add('turns')
    rows, seen, alike = {t: [] for t in all_}, set(), {}              # {table: its rows}, those first to which the file itself leads; {page: (two tables, its rows)} that can be of either
    for n in sorted(leaves, key=lambda n: n not in where):
        name = where.get(n)
        if name and name not in all_: continue                        # a table that is not the app's
        mine = [r for r, k in leaves[n] if name and fits(all_[name], k, False)]
        if name and len(mine) < f.many(n): lost.add(name); open_.add(name)
        if leaves[n] and not mine:                                    # nothing leads to this page, or it stands in the place of another
            if not name and n in f.free: continue
            name = belongs(n, open_); mine = [r for r, _ in leaves[n]] if name else []
            if two := next((t for t in ALIKE if name in t), None): alike[n] = two, mine; continue
        for r in mine:
            if (name, r.id) not in seen: seen.add((name, r.id)); rows[name].append(r)
    if alike:                                                         # one page holds rows of one table, so one row that can be told decides for all of them
        chains = f.chains([r for _, v in alike.values() for r in v], trees)
        for two, v in alike.values():
            found = {says(f.values(r, chains.get(r, ()))) for r in v} - {None}
            if len(found) != 1: lost.update(two); continue            # in neither: a wrong one would take the place of a right one
            name = found.pop()
            for r in v if name in open_ else ():
                if (name, r.id) not in seen: seen.add((name, r.id)); rows[name].append(r)
    lost -= {name for name in lost if known.get(name) not in trees and rows[name]}   # only the page that leads to the others was lost
    if not any(rows[t] for t in all_ if t != 'sqlite_master'): return None
    owner = {r: t for t in rows for r in rows[t]}
    def sane(row, values):
        """Whether these columns can stand in this row. If not, some of its bytes are those of another page."""
        t = owner[row]
        for (c, _), v in zip(all_[t][1], values):
            if isinstance(v, Odd) or isinstance(v, str) and (v.endswith('\0\0\0\0') or c in CODED and v and v[0] + v[-1] not in ('[]', '{}')): return False
        return t != 'turns' or not any(type(v) is int and p not in (v, None) for v, p in zip(values[4:6], places.get(row.id, ())))
    def sign(row):
        """The chat and the place of a message, as they stand in its record: (where, the bytes)."""
        if owner[row] != 'turns' or None in places.get(row.id, (None,)): return
        two = fields(f.page(row.page)[row.at:], 0, row.size)[4:6]
        try: return two[0][1], b''.join(b'' if kind - 8 == v else v.to_bytes(y - x, signed=True) for v, (kind, x, y) in zip(places[row.id], two))
        except OverflowError: return
    chains = f.chains(list(owner), trees, sane, sign); used = trees | f.free | {n for c in chains.values() for n in c}
    unsure = not known and any(n not in used for n in range(2, f.count + 1))   # nothing says to which list a lost page belonged

    pathlib.Path(new).unlink(missing_ok=True); db = sqlite3.connect(new)
    try:
        db.execute('pragma fullfsync=on'); db.execute('begin')
        for t, (make, _, _) in all_.items():
            if make and (t in known or rows[t] or t in ('turns', 'rooms', 'settings') or not known and t == 'skill_use'): db.execute(make)
        has = {t for t, in db.execute('select name from sqlite_master')}
        def put(t, v): db.execute('insert or ignore into %s(%s) values(%s)' % (t, ','.join(v), ','.join('?' * len(v))), list(v.values()))
        cut, bare = 0, set()                                          # messages with a lost part; those whose list of files is lost
        for t, (_, columns, _) in all_.items():
            if t in ('sqlite_master', 'sqlite_sequence'): continue
            for row in rows[t]:
                read = f.values(row, chains.get(row, ()))
                if row in chains and None not in chains[row] and not sane(row, read): read = f.values(row, chains[row][:-1] + [None])   # nothing leads on from the last page, so only this one can be foreign
                v = dict(zip([c for c, _ in columns], read)); hurt = {c for c, x in v.items() if isinstance(x, list)}
                for c, kind in columns[:len(v)]:
                    if kind == 'number': v[c] = row.id
                    elif c in hurt and c in TEXTS.get(t, ()) and any(isinstance(x, str) for x in v[c]): v[c] = text(v[c], c == 'response')
                    elif c in hurt: del v[c]
                if hurt and t not in TEXTS: lost.add(t); continue
                if hurt and t == 'turns':
                    cut += 1; room, slot = places.get(row.id, (None, None)); v = {**{c: x for c, x in dict(question=QUESTION, response=ANSWER, active=None, room=room, slot=slot).items() if c in hurt}, **v, 'known': 0}
                    if 'files' in hurt: bare.add(row.id)
                elif hurt and t == 'rooms': v = {**{c: x for c, x in dict(title=NAMELESS, local='lost').items() if c in hurt}, **v}
                elif hurt and t == 'assistants': v['docs'] = ''       # it answers nothing until the person has saved it again
                elif hurt and t == 'agent_runs': v = {**{c: x for c, x in dict(mode='', state='interrupted', started=0, ended=0, steps='', saved='').items() if c in hurt}, **v}   # an empty list would say that nothing was done
                put(t, v)
        there = {i for i, in db.execute('select id from turns')}; gone = sorted(places.keys() - there)
        unsure |= 'turns' in lost and not lists or any(there - ids for ids in lists.values())   # no list says which messages there were, or one that is older than the messages
        for i in gone: put('turns', dict(id=i, question=QUESTION, response=ANSWER, room=places[i][0], slot=places[i][1], active=None, known=0))
        for name in ('by_room', 'by_slot'): db.execute(OWN['PARTS'][0]['index', name][0])
        _files(db, bare | set(gone), artifacts)
        _settle(db, has)
        for name, seq in (f.values(r, chains.get(r, ())) for r in rows['sqlite_sequence']):
            if name in has and type(seq) is int: db.execute('delete from sqlite_sequence where name=?', (name,)); db.execute('insert into sqlite_sequence values(?,?)', (name, seq))
        nameless = db.execute("insert into rooms(id,title,local,updated) select distinct room,?,'lost',? from turns where typeof(room)='integer' and room not in (select id from rooms)", (NAMELESS, time.time())).rowcount
        nameless += projects(db, {t for t in ('rooms', 'linked', 'scenes') if t in lost or t in open_})
        # A page can be an older one, and nothing shows it: then a text stands in the wrong message, or one that was deleted is back. So nothing of a chat leaves this Mac before the person allowed it (Store.allow).
        db.execute("update rooms set local=trim('mended '||coalesce(local,'')) where coalesce(local,'') not like 'mended%'")
        for t in ('settings', 'folders', 'plugins', 'skill_use', 'links'):   # the list beside it says how many rows it had
            root = known.get('sqlite_autoindex_%s_1' % t); pages, gap, _ = f.tree(root or 0, (2, 10))
            if t in has and not gap and sum(map(f.many, pages)) == db.execute('select count(*) from ' + t).fetchone()[0]: lost.discard(t)
        db.commit(); OWN['quiet'](db, mended=True)                    # an older page can switch on again what was off, and a part that is not the app's own can no longer be seen here: so everything is off, always
        if (bad := db.execute('pragma integrity_check').fetchone()[0]) != 'ok': raise sqlite3.DatabaseError(bad[:80])
        return dict(messages=len(there) - cut, cut=cut, gone=len(gone), nameless=nameless, unsure=unsure, lists=list(dict.fromkeys(LISTS[t] for t in LISTS if t in lost)))
    finally: db.close()


def _files(db, messages, artifacts):
    """The files of messages whose list of files is lost, by their names: they carry the number of the message, or one that was given out right after it."""
    named = {x.get('file') if isinstance(x, dict) else x for i, *v in db.execute('select id,files,attached from turns') if i not in messages for l in v for x in OWN['read'](l, list) if isinstance(x, (dict, str))}
    ids, found = [i for i, in db.execute('select id from turns order by id')], collections.defaultdict(list)
    for name in sorted(os.listdir(artifacts)) if messages and os.path.isdir(artifacts) else ():
        if name in named or not OWN['name']('chat', name): continue
        i = bisect.bisect_right(ids, int(name[7:].split('.')[0])); owner = ids[i - 1] if i else 0
        if owner in messages: found[owner].append(name)
    for i in messages: db.execute('update turns set files=? where id=?', (json.dumps(found[i]), i))


def _settle(db, has):
    """What belongs together fits again."""
    db.execute('update turns set room=(select coalesce(max(room),0)+1 from turns) where room is null'); db.execute('update turns set slot=id where slot is null and active is null')
    # Of the versions of a message one is shown. If none of those that can be read was, it is the newest of the others.
    db.execute('update turns set active=0 where active=1 and exists(select 1 from turns v where v.room=turns.room and v.slot=turns.slot and v.active=1 and v.id>turns.id)')
    db.execute('update turns set active=0 where active is null and exists(select 1 from turns v where v.room=turns.room and v.slot=turns.slot and (v.active=1 or v.active is null and v.id>turns.id))')
    db.execute('update turns set active=1 where active is null'); db.execute('update turns set active=1 where id in (select max(id) from turns where slot is not null group by room,slot having max(active)=0)')
    if {'prompts', 'prompt_history'} <= has: db.execute('insert or ignore into prompts(id,title,text) select prompt,title,text from prompt_history where id in (select max(id) from prompt_history group by prompt) and prompt>0')   # its earlier text
    if 'assistants' in has: db.execute('update rooms set assistant=null where assistant not in (select id from assistants)')
    if 'agent_runs' in has:                                           # a task whose message is lost is no longer erased with it
        named = [OWN['read'](s, dict).get('run') for s, in db.execute("select stats from turns where kind='agent'")]
        db.execute('create temp table named(run)'); db.executemany('insert into named values(?)', [(n,) for n in named if type(n) is int]); db.execute('update agent_runs set chat=0 where chat=1 and id not in (select run from named)')


def projects(db, lost=('rooms', 'linked', 'scenes')):
    """Linked projects and 3D scenes fit together again after a part of the history was lost: one that has a revision left can be opened, at its newest one. What has lost its
    project, its scene or its chat gets a new one; without that, the next start would erase it as the rest of a deleted chat. lost: those of these lists that miss rows. Where
    none is missing, it is such a rest. Returns how many chats were made."""
    ask = lambda q, *v: db.execute(q, v).fetchall(); has = {t for t, in ask("select name from sqlite_master where type='table'")}
    if not has & {'linked', 'scenes', *ALIKE[0]} or 'rooms' not in has: return 0
    for t in ('linked', 'linked_branches', 'linked_revisions', 'scenes', 'scene_revisions'):
        if t not in has: db.execute(OWN['PARTS'][0]['table', t][0])
    now, made, new = time.time(), 0, []; columns = {r[1] for r in ask('pragma table_info(rooms)')}
    def room(i):
        v = dict(id=i, title=NAMELESS, local='lost', updated=now); v = {k: x for k, x in v.items() if k in columns}
        return db.execute('insert into rooms(%s) values(%s)' % (','.join(v), ','.join('?' * len(v))), list(v.values())).lastrowid
    for t, own, title in (('linked', 'project', 'Project without its name'), ('scenes', 'scene', 'Scene without its name')):
        revisions = 'linked_revisions' if t == 'linked' else 'scene_revisions'
        if t in lost:
            for i, at in ask('select {0},max(at) from {1} where typeof({0})=\'integer\' and {0}>0 and {0} not in (select id from {2}) group by {0}'.format(own, revisions, t)):
                db.execute('insert into %s(id,schema,title,updated) values(?,1,?,?)' % t, (i, title, at)); new.append((t, i))
        # A lost revision has nothing that leads to it any more. The step before it is the one that was saved before, where there are no branches between which it could be.
        db.execute('create temp table there(id integer primary key,own integer)'); db.execute('insert into there select id,%s from %s' % (own, revisions))
        for i, whose, parent in ask('select id,{0},parent from {1} r where parent is not null and not exists(select 1 from there where id=r.parent and own=r.{0})'.format(own, revisions)):
            alone = t == 'scenes' or ask('select count(*) from linked_branches where project=?', whose)[0][0] < 2
            db.execute('update %s set parent=? where id=?' % revisions, (ask('select max(id) from there where own=? and id<?', whose, i)[0][0] if alone else None, i))
        db.execute('drop table there')
    for i, branch in ask('select id,branch from linked'):
        line = dict(ask('select id,parent from linked_revisions where project=?', i))
        if not line: continue
        branches = {b: [head, [n for n in OWN['read'](redo, list) if type(n) is int and n in line]] for b, head, redo in ask('select id,head,redo from linked_branches where project=?', i)}
        for b, (head, redo) in branches.items():
            if head not in line:                                      # the newest one that is on no other branch and was not undone
                others, away = [h for x, (h, _) in branches.items() if x != b and h in line], set(redo)
                for n in others:
                    while n in line and n not in away: away.add(n); n = line[n]
                head = branches[b][0] = max(line.keys() - away or line)
            db.execute('update linked_branches set head=?,redo=? where id=?', (head, json.dumps([n for n in redo if n != head]), b))
        if not branches: branches[db.execute("insert into linked_branches(project,name,head) values(?,'Main',?)", (i, max(line))).lastrowid] = [max(line), []]
        if branch not in branches: db.execute('update linked set branch=? where id=?', (max(branches, key=lambda b: branches[b][0]), i))
    db.execute('update scenes set head=(select max(id) from scene_revisions where scene=scenes.id) where not exists(select 1 from scene_revisions where id=scenes.head and scene=scenes.id) and exists(select 1 from scene_revisions where scene=scenes.id)')
    if 'rooms' in lost:
        for i, in ask("select room from linked where typeof(room)='integer' and room>0 union select room from scenes where typeof(room)='integer' and room>0"):
            if not ask('select 1 from rooms where id=?', i): room(i); made += 1
    if new:                                                           # nobody knows any more in which chat they were
        home = room(OWN['number'](db, 'rooms') if 'settings' in has else None); made += 1
        for t, i in new: db.execute('update %s set room=? where id=?' % t, (home, i))
    return made


def replace(path='history.db'):
    """Puts a new file with everything that can be read in the place of a damaged history. Returns what to tell the person, or None if nothing in it can be read; then nothing has changed.
    Whenever the app is ended, there is a history: the damaged one until the last step, which is one single step, and the new one after it. The damaged one keeps a name of its own."""
    try: return _replace(path)
    finally: clear()


def _replace(path):
    clear(); state = mend(path, NEW)
    if not state: return
    here, stamp = os.stat(path), 'history.damaged-%s' % time.strftime('%Y%m%d-%H%M%S')
    same = [n for n in os.listdir('.') if n.startswith('history.damaged-') and n.endswith('.db') and os.path.samestat(os.stat(n), here)]   # an earlier start was ended before the last step
    kept = same[0] if same else next(n for n in (stamp + (i and '-%d' % i or '') + '.db' for i in range(1000)) if not os.path.lexists(n))
    note = told(state, kept); db = sqlite3.connect(NEW)
    try: db.execute('pragma fullfsync=on'); db.execute('insert or replace into settings values(?,?)', (NOTE, note)); db.commit()
    finally: db.close()
    shutil.copymode(path, NEW)
    if not same:
        try: os.link(path, kept)
        except OSError: shutil.copy2(path, kept)                      # a disk that knows no second names
    for tail in TAILS:                                                # SQLite would take them for parts of the new file
        if os.path.exists(path + tail): os.replace(path + tail, kept + tail)
    folder = os.open('.', os.O_RDONLY)
    try: os.fsync(folder)                                             # the damaged file has its second name for good before the first one is taken from it
    finally: os.close(folder)
    os.replace(NEW, path); return note


def clear():
    """What an attempt that was ended has left."""
    for n in (NEW, *(NEW + t for t in TAILS)): pathlib.Path(n).unlink(missing_ok=True)
