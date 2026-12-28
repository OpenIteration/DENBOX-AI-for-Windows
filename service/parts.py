"""The parts of the databases of DENBOX AI: every table, index and trigger, word for word as a version of the app writes it down. In a database from somewhere else, only these
count (door.checked): a table can also say what happens to a row that is changed, and the names of its columns say nothing about that."""
import re

# As the versions of the Mac app since 0.16.0 and the Windows app write them, and as the next ones will. An old text has to stay when a new one comes.
# "+" are the columns that an update adds: SQLite puts them behind the others, in the order in which they came.
MADE = """
CREATE TABLE turns(id integer primary key, question text,response text,files text)
+ room integer default 1, slot integer, active integer default 1, kind text default '', stats text default '', attached text default '[]', extract text default '', partial text, pick text default '', known integer default 0
CREATE TABLE rooms(id integer primary key,title text,project text default '',pin integer default 0,archive integer default 0,instructions text default '')
+ fav integer default 0, temp integer default 0, trashed real default 0, updated real default 0, draft text default '', parent integer, assistant integer, character text default '', local text default '', waiting text default ''
CREATE TABLE settings(k text primary key,v text)
CREATE TABLE prompts(id integer primary key,title text,text text)
CREATE TABLE prompt_history(id integer primary key autoincrement,prompt integer,title text,text text,saved real)
CREATE TABLE memory(id integer primary key,project text default '',text text,active integer default 1)
CREATE TABLE staged(id text primary key,room integer,card text,created real)
CREATE TABLE feedback(turn integer primary key,vote integer,at real)
CREATE TABLE assistants(id integer primary key,name text,instructions text default '',docs text default '[]',updated real)
CREATE TABLE folders(path text primary key,opened real default 0,trusted int default 0,state text default "{}")
CREATE TABLE links(id integer primary key,name text unique collate nocase,kind text,target text,env text default '{}',secrets text default '[]',net integer default 0,folder text default 'No',isOn integer default 0,tools text default '[]',tested real,plugin text default '')
+ note text default '[]', scope text default ''
CREATE TABLE tool_log(id integer primary key,at real,link text,tool text,args text,outcome text,ms integer,size integer)
CREATE TABLE plugins(name text primary key,version text,about text,print text,isOn integer default 0,added real)
+ at text default '', place text default ''
CREATE TABLE plugin_versions(id integer primary key,name text,version text,about text,print text,isOn integer,added real,at text,links text,since real)
+ place text default ''
CREATE TABLE skill_use(source text,name text collate nocase,scope text,primary key(source,name))
CREATE TABLE schedules(id integer primary key,title text,prompt text,every text,start real,next real,active integer default 1,room integer default 0,last real default 0)
CREATE TABLE agent_runs(id integer primary key autoincrement,folder text,task text,mode text,state text,started real,ended real,answer text default "",steps text default "[]",saved text default "[]")
+ chat integer default 0, noted integer default 0
CREATE TABLE agent_kept(id integer primary key autoincrement,name text,mode text,made real,steps text)
CREATE TABLE routes(scope text,task text,key text,name text,primary key(scope,task))
CREATE TABLE linked(id integer primary key autoincrement, room integer, schema integer, title text, branch integer, updated real)
CREATE TABLE linked_branches(id integer primary key autoincrement, project integer, name text, head integer, redo text default '[]', forked integer)
CREATE TABLE linked_revisions(id integer primary key autoincrement, project integer, parent integer, at real, kind text, label text default '', named integer default 0, state text)
CREATE TABLE linked_sources(id integer primary key autoincrement, project integer, key text, name text, ext text, sha256 text, body text, added real)
CREATE TABLE scenes(id integer primary key autoincrement, room integer, project integer, schema integer, title text, head integer, updated real)
CREATE TABLE scene_revisions(id integer primary key autoincrement, scene integer, parent integer, at real, kind text, label text default '', named integer default 0, state text)
CREATE TABLE scene_assets(id integer primary key autoincrement, scene integer, sha256 text, size integer, bytes text, added real)
CREATE TABLE sqlite_sequence(name,seq)
CREATE INDEX prompt_revisions on prompt_history(prompt,id)
CREATE INDEX by_room on turns(room,id)
CREATE INDEX by_slot on turns(room,slot,id)
CREATE TRIGGER erase_prompt_revisions after delete on prompts begin delete from prompt_history where prompt=old.id; end
CREATE TRIGGER local_new after insert on rooms when new.project like 'Case: %' begin update rooms set local='case' where id=new.id; end
CREATE TRIGGER local_case after update of project on rooms when new.project like 'Case: %' begin update rooms set local='case' where id=new.id; end
CREATE TRIGGER local_agent after insert on turns when new.kind='agent' begin update rooms set local='agent' where id=new.room and local=''; end
CREATE TRIGGER local_agent_mended after insert on turns when new.kind='agent' begin update rooms set local='mended agent' where id=new.room and local='mended'; end
CREATE TRIGGER local_branch after insert on rooms when new.parent is not null and new.local='' begin update rooms set local=coalesce((select local from rooms where id=new.parent),'') where id=new.id; end

CREATE TABLE cases(id integer primary key, name text unique not null, created real)
CREATE TABLE documents(id integer primary key, case_id integer not null, label text, filename text, sha256 text, bytes integer, category text, pages integer, added real, stored text, note text default '', facts_version text default '', unique(case_id, sha256))
CREATE TABLE passages(id integer primary key, doc_id integer not null, page integer, para integer, text text)
CREATE TABLE facts(id integer primary key, case_id integer, doc_id integer, passage_id integer, quote text, type text, date text, place text, actor text, summary text, extractor text)
CREATE TABLE analyses(id integer primary key, case_id integer, kind text, created real, input_hash text, result text)
CREATE TABLE settings(case_id integer, key text, value text, primary key(case_id, key))
CREATE TABLE audit(id integer primary key, case_id integer, at real, event text, detail text)
CREATE INDEX passages_by_doc on passages(doc_id, page, para)
CREATE VIRTUAL TABLE passage_index using fts5(text, content='passages', content_rowid='id')
CREATE TABLE 'passage_index_data'(id INTEGER PRIMARY KEY, block BLOB)
CREATE TABLE 'passage_index_idx'(segid, term, pgno, PRIMARY KEY(segid, term)) WITHOUT ROWID
CREATE TABLE 'passage_index_docsize'(id INTEGER PRIMARY KEY, sz BLOB)
CREATE TABLE 'passage_index_config'(k PRIMARY KEY, v) WITHOUT ROWID

CREATE TABLE docs(id integer primary key, name text, sha256 text unique, bytes integer, ext text, pages integer, passages integer, added real, stored text, note text default '', meaning integer default 1)
+ same integer
CREATE TABLE chunks(id integer primary key, doc integer, page integer, n integer, text text)
CREATE TABLE places(chunk integer primary key, line integer)
CREATE TABLE sentences(chunk integer, vec blob)
CREATE TABLE settings(k text primary key, v blob)
CREATE INDEX sentences_by_chunk on sentences(chunk)
CREATE INDEX chunks_by_doc on chunks(doc, page, n)
CREATE VIRTUAL TABLE chunk_index using fts5(text, tokenize='porter unicode61 remove_diacritics 2')
CREATE TABLE 'chunk_index_data'(id INTEGER PRIMARY KEY, block BLOB)
CREATE TABLE 'chunk_index_idx'(segid, term, pgno, PRIMARY KEY(segid, term)) WITHOUT ROWID
CREATE TABLE 'chunk_index_content'(id INTEGER PRIMARY KEY, c0)
CREATE TABLE 'chunk_index_docsize'(id INTEGER PRIMARY KEY, sz BLOB)
CREATE TABLE 'chunk_index_config'(k PRIMARY KEY, v) WITHOUT ROWID
"""
HEAD = re.compile(r"CREATE (?:VIRTUAL )?(TABLE|INDEX|TRIGGER) '?(\w+)")
PARTS = []   # for each database, 0 history, 1 legal cases, 2 Knowledge: {(kind, name): (text, columns that may follow)}
for block in MADE.strip().split('\n\n'):
    PARTS.append({})
    for line in block.split('\n'):
        if line[0] == '+': PARTS[-1][at] = PARTS[-1][at][0], line[2:].split(', ')
        else:
            at = HEAD.match(line).groups()
            at = at[0].lower(), at[1]
            PARTS[-1][at] = line, []

QUOTED = re.compile(r"""('(?:[^']|'')*'|"(?:[^"]|"")*"|`(?:[^`]|``)*`|\[[^\]]*\])""")


def plain(text):
    """The text without what makes no difference: spaces, and only what SQLite takes for one. What stands in quotes stays exactly as it is, because there a space is a letter like any other."""
    return ''.join(t if at % 2 else re.sub(' ?([(),]) ?', r'\1', re.sub('[ \t\r\n]+', ' ', t)) for at, t in enumerate(QUOTED.split(text)))


def known(part, kind, name, text):
    """Whether the app wrote this part: the first text word for word, then only columns that an update adds, each once."""
    if text is None: return kind == 'index' and (name or '').startswith('sqlite_autoindex_')   # SQLite's own, for "unique" and "primary key"
    first, more = part.get((kind, name), ('', ()))
    text, first, more = plain(text), plain(first), [plain(c) for c in more]
    if not first or text == first: return bool(first)
    if not more or not text.startswith(first[:-1] + ',') or not text.endswith(')'): return False
    added = text[len(first):-1].split(',')
    return set(added) <= set(more) and len(set(added)) == len(added)


def listed(db):
    """[(what kinds of values these are, kind, name, text)] of every part. Read as bytes, because a text that is no text would stop the reading, and so hide what comes with it."""
    code = db.execute('pragma encoding').fetchone()[0]
    return [(form, *(v if v is None else v.decode(code, 'replace') for v in row)) for form, *row in
            db.execute('select typeof(type)||typeof(name)||typeof(sql),cast(type as blob),cast(name as blob),cast(sql as blob) from sqlite_master').fetchall()]


def odd(db, which=0):
    """[(kind, name)] of the parts of this database that are not word for word the app's own. `which`: its number in PARTS."""
    return [(kind or '', name or '') for form, kind, name, text in listed(db) if form not in ('texttexttext', 'texttextnull') or not known(PARTS[which], kind, name, text)]


def told(name): return re.sub(r'\W', '?', name, flags=re.A)[:40]   # for a message: the name comes out of a file


def foreign(db, which=0): return [told(name) for _, name in odd(db, which)]


def ours(db, which=0):
    """Gives a copy that goes into a backup the app's own parts, so that the same app takes the backup back, whatever the data in use has gone through. Tables that the
    app does not know go. The rows of the others stay; one that does not fit is an error. Never for the data in use. The app makes its triggers and indexes again when it opens it.
    Returns the names of the tables and columns that are not in it; None when all was ours already."""
    if not odd(db, which): return None
    out = []
    quoted = lambda name: '"' + name.replace('"', '""') + '"'
    db.execute('pragma legacy_alter_table=on')   # a new name for the old table changes nothing elsewhere
    with db:
        db.execute('begin')
        for kind, name in db.execute("select type,name from sqlite_master where type in ('trigger','view') or type='index' and sql is not null").fetchall(): db.execute(f'drop {kind} {quoted(name)}')
        for kind, name in sorted(odd(db, which), key=lambda p: len(p[1])):   # a search table goes before the tables that SQLite has made for it
            label = name.lower()
            first, more = PARTS[which].get(('table', label), ('', ()))
            if kind != 'table' or first and not first.startswith('CREATE TABLE ' + label): continue   # not to be made again like this: it stays, and is named
            if not first:
                if db.execute('select 1 from sqlite_master where name=?', (name,)).fetchone(): out.append(told(name))
                db.execute(f'drop table if exists {quoted(name)}')
                continue
            have = {c[1].lower() for c in db.execute(f'pragma table_xinfo({quoted(name)})')}
            db.execute(f'alter table {quoted(name)} rename to denbox_old')
            db.execute(first[:-1] + ''.join(', ' + c for c in more if c.split()[0] in have) + ')')
            known_now = {c[1].lower() for c in db.execute(f'pragma table_info({label})')}
            out += [f'{label}.{told(c)}' for c in sorted(have - known_now)]
            both = ','.join(c[1] for c in db.execute(f'pragma table_info({label})') if c[1].lower() in have)
            if both: db.execute(f'insert into {label}({both}) select {both} from denbox_old')
            db.execute('drop table denbox_old')
    return out
