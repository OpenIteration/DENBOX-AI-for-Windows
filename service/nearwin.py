"""What DENBOX AI knows by itself about this PC and the open chat when a message comes: nearby.py, the file of the Mac app, with what Windows has. The host names the programs that have a window
(DesktopTarget.Open), the Start menu names those that are installed, and the record (ledger.py) says what became of the last task. No window and no file is read, and nothing is opened."""
import json, os, pathlib, re, time

import nearby

NO_WINDOW = 'DENBOX AI on Windows reads a window of another program only after you chose it in the panel for a task.'
MOST, FRESH = 400, 600   # names from the Start menu; seconds until it is read again
NOT = re.compile(r'(?i)\b(?:uninstall|deinstall\w*|remove|help|hilfe|readme|liesmich|website|web site|documentation|dokumentation|release notes|manual|support|faq|licen[cs]e)\b')   # links beside a program that are none
STORE = dict(Calculator='WindowsCalculator', Clock='WindowsAlarms', Photos='Windows.Photos', Paint='Paint', Notepad='WindowsNotepad')   # programs of Windows from its Store, which have no link in the Start menu: by the folder of their data
MAKER = re.compile(r'^(?:Microsoft|Windows|Adobe|Google|Mozilla) (?=\w)')
_KEPT = {}


def row(name, id, why='', open=False):
    name = nearby.clean(name, 100); return dict(name=name, bundle=id, names=sorted({name, MAKER.sub('', name)}), why=why, open=open)


def listed(texts):
    """The programs that the host names, from front to back: three texts for each, its file without the ending, its name, and why it is never used."""
    if not texts or len(texts) % 3: return []
    return [row(name or file, 'exe:' + file.casefold(), why, True) for file, name, why in zip(*[iter(texts[:360])] * 3) if file]


def places():
    return [pathlib.Path(p) / 'Microsoft/Windows/Start Menu/Programs' for p in (os.environ.get('ProgramData'), os.environ.get('APPDATA')) if p]


def installed(folders=None, data=None):
    """The programs in the Start menu, by the names of its links. No link is opened. It says that a program is there, not that DENBOX AI may use it: that says the host, when a window of it is open."""
    folders, data = places() if folders is None else folders, data or os.environ.get('LOCALAPPDATA')
    key = tuple(map(str, (*folders, data)))
    if _KEPT.get('key') == key and time.monotonic() - _KEPT['at'] < FRESH: return _KEPT['rows']
    names = set()
    for top in folders:
        for _, _, files in os.walk(top):   # a folder that cannot be read is left out
            names |= {f[:-4] for f in files if f.lower().endswith('.lnk') and not NOT.search(f)}
            if len(names) > MOST: break
    if data:
        try: there = [n.partition('_')[0] for n in os.listdir(pathlib.Path(data) / 'Packages')]
        except OSError: there = []
        names |= {n for n, end in STORE.items() if any(t == 'Microsoft.' + end for t in there)}
    _KEPT.update(key=key, at=time.monotonic(), rows=[row(n, 'menu:' + n.casefold()) for n in sorted(names)[:MOST]])
    return _KEPT['rows']


def known(running, there=None):
    """Every program that is open or installed, each once. The one that is open counts, for only of that one it is known whether it can be used."""
    names = {n.casefold() for a in running for n in a['names']}
    return [*running, *(a for a in (installed() if there is None else there) if not names & {n.casefold() for n in a['names']})]


def boxes(db, room):
    """The messages of this chat, the newest first, with the box of a task in a window of another program, or None: [(turn, box, how many messages back)]."""
    out = []
    for n, (turn, stats) in enumerate(db.execute('select id,stats from turns where room=? and active=1 order by slot desc,id desc limit ?', (room, nearby.TURNS)).fetchall()):
        try: v = json.loads(stats or '{}').get('win')
        except (ValueError, AttributeError): v = None
        out.append((turn, v if isinstance(v, dict) else None, n))
    return out


def became(acts):
    """What became of a task, from the record alone. That its text says “Done.” is the word of a model."""
    return nearby.result('done' if acts else '', [], acts) if acts else 'unknown'


def situation(store, book, running, message='', act='', live=0, there=None):
    """As nearby.situation() gives it. act: why no task can begin now, or ''. live: the number of the message whose task is going on."""
    room, apps = store.current, known(running, there)
    now = nearby.situation(store.db, room, apps, next((a['bundle'] for a in running), ''), None, act, NO_WINDOW, message, proposed=store.filename, there=lambda name: os.path.isfile(os.path.join('artifacts', os.path.basename(name))))
    for turn, box, age in boxes(store.db, room):
        if not box: continue
        id, name = 'win:%d' % turn, nearby.clean(box.get('text') or '')
        if not box.get('over'):
            if len(now['open']) < nearby.OPEN: now['ids'][id] = dict(kind='win', turn=turn); now['open'].append(dict(id=id, kind='task', way='act', name=name, age=age, waits=turn != live, words=[['Stop', 'cancel']] if turn == live else [['Close', 'cancel']]))
        elif now['last'] is None or age < now['last']['age']:
            acts = book.task(id) if book.path.exists() else []
            if not acts: continue   # closed before anything was done: that is no task that one could do again
            now['ids'][id] = dict(kind='win', turn=turn, task=box.get('text') or ''); now['last'] = dict(id=id, kind='task', way='act', name=name, mode='Computer', app='', state=became(acts), age=age)
    return now
