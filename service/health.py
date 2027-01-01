"""The page Diagnostics: a few checks of this PC, the last events, and a report that the person can save and give to somebody.

The report is made only of what is written here: numbers, names of parts of the PC, and lines of the log that have one of the known forms.
Any other line is left out and counted. So no chat text, file name, person, folder or password can get into it, also when the log holds one."""
import calendar, os, platform, re, sqlite3, sys, time

import backends, backup, hardware, places, spare, windows as system

# Every kind of line that the host and the service write. A new one is added here, too, or it stays out of the report.
KNOWN = re.compile(r'''page has the chats|(comp|rest): \w+|ready for sleep|not ready for sleep in time|service ready|service started again|shown for a second start|closed by the installer|closing after a failure|end|the data folder is open to others
|start, WebView2 (missing|[\d.]+( (beta|dev|canary))?)|Visual C\+\+ runtime (beside Python|in Windows, [\d.]+|vcruntime140(_1)?\.dll (missing|[\d.]+ too old))
|restart failed: \w+|start failed: \w+|web view: \w+|web view: keeps crashing|web view found|web view started|refused (address|frame address|new window|other program|download|permission|network|message from another page|message: \w+)
|service (ended|failed|store|restore|version|sent \w+)|service ended, code -?\d+|service did not end in time and was stopped|service does not answer and is ended|service refused \w+: \w+
|service: (\w+: \w+ at \w+\.py:\d+|(typed text|spare copy|backup|store|a question that waits|(half )?an answer|answer|catalogue|download|program|files|knowledge|history|project|comp|rest|replies|truth|lookup|flight|folder|ledger|removal|the record of opened models cannot be (read|written)): \w+)
|service: history: put right, \d+|service: engine: \w+( at \w+\.py:\d+)?|service: the built-in engine: \w+|service: (the rights of a model could not be (taken back yet|changed)|the container|the reader): \w+ ([\w -]+)'''.replace('\n', ''), re.A)
LINE = re.compile(r'(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ) +\d+ ms  (.*)')
last = None   # when the checks ran, since the start


def events(most=60):
    """([(time, text)] of the newest known lines, how many others there are)."""
    try:
        with open(backup.LOG, 'rb') as file:
            file.seek(max(0, os.path.getsize(backup.LOG) - 200_000))
            lines = file.read().decode('utf-8', 'replace').splitlines()
    except OSError: return [], 0
    good = [m for l in lines if (m := LINE.fullmatch(l)) and KNOWN.fullmatch(m[2])]
    return [(calendar.timegm(time.strptime(m[1], '%Y-%m-%dT%H:%M:%SZ')), m[2]) for m in good][-most:], len(lines) - len(good)


def gb(n): return f'{n / 1e9:,.1f} GB'


def engine():
    e = backends.ENGINES['llama-cpu']
    return e['name'][0].upper() + e['name'][1:] if (backends.APP / e['program']).is_file() else 'None in this copy'


def checks(db):
    """[(key, status, name, what was found, what to do)]"""
    pc, out = hardware.look(), []
    def add(key, label, detail, status='OK', fix=''): out.append(dict(key=key, status=status if detail else 'WARN', label=label, detail=detail or 'Not known', fix=fix))
    w = sys.getwindowsversion() if sys.platform == 'win32' else None
    add('os', 'Windows', w and f'{w.major}.{w.minor}, build {w.build}')
    p, m, d, g = pc['processor'], pc['memory'], pc['disk'], pc['graphics']
    add('chip', 'Processor', p['name'] and p['name'] + (f', {p["cores"]} cores' if p['cores'] else ''))
    add('memory', 'Memory', m and f'{gb(m["total"])}, {gb(m["free"])} free')
    low = bool(d) and d['free'] < 2_000_000_000
    add('disk', 'Free disk space', d and gb(d['free']), 'WARN' if low else 'OK', 'Free some space. Chats cannot be saved on a full disk.' if low else '')
    add('graphics', 'Graphics', 'None that Windows can use' if g == [] else g and '; '.join(f'{c["name"]}, {gb(c["dedicated"])} of its own' for c in g))
    try: good = spare.ok(db)
    except sqlite3.Error: good = False
    add('database', 'Chats', 'Can be read' if good else 'Damaged', 'OK' if good else 'FAIL', '' if good else 'Close DENBOX AI and open it again. It then uses its spare copy.')
    try: entry, good = backends.chosen('text'), True
    except backends.EngineError as e: said, good = str(e), False   # its sentences name no file
    else: said = 'Ready' if 'path' in entry else 'In the cloud, which was not asked now' if entry['runtime'] == 'cloud' else 'In another program on this PC, which was not asked now'
    add('model', 'AI model', said if good else 'Cannot answer', 'OK' if good else 'WARN', '' if good else said)
    there = os.path.exists(spare.SPARE)
    add('spare', 'Spare copy of the chats', 'There' if there else 'None yet', 'OK' if there else 'WARN', '' if there else 'It is made when DENBOX AI is closed.')
    return out


def report(db):
    happened, others = events()
    lines = ['DENBOX AI for Windows, diagnostic report', f'Made {time.strftime("%Y-%m-%d %H:%M")}. It holds no chats, no names of files, folders or people, and no passwords or keys.',
             f'Version {system.VERSION}, Python {platform.python_version()}, SQLite {sqlite3.sqlite_version}', '']
    lines += [f'[{c["status"]}] {c["label"]}: {c["detail"]}' for c in checks(db)] + ['']
    lines += [f'Stored, {g["group"]}: {g["bytes"]:,} bytes' for g in backup.removable()] + ['', 'Events, newest last, in UTC:']
    lines += [time.strftime('%Y-%m-%d %H:%M:%S  ', time.gmtime(t)) + text for t, text in happened]
    return '\n'.join(lines + [f'{others} other line(s) of the log are left out.', '']).replace('\n', '\r\n')


def act(db, x, busy=False):
    """What the page is to receive, or None for what Windows cannot do yet."""
    global last
    op, done = x.get('op'), []
    if x['action'] == 'healthReport':
        try: places.write(x['path'], report(db).encode('utf-8'), picked=True)
        except places.Refused as e: return [dict(dev=dict(id=x['id'], error=str(e)))]
        except OSError: return [dict(dev=dict(id=x['id'], error='The report could not be saved. Check free space, and choose a folder where you may save.'))]
        done = ['Saved the report. It is sent nowhere; you decide who gets it.']
    elif op not in ('status', 'run') or x.get('id') is None: return None
    found = checks(db) if op == 'run' else []
    if found: last = time.time()
    return [dict(dev=dict(id=x['id'], ok=dict(version=system.VERSION, engine=engine(), busy=busy, safe=False, nextsafe=False, last=last, checks=found, done=done, undo=None,
                                             waiting=dict(restore=False, removal=False), events=[dict(t=t, kind=text) for t, text in events()[0]])))]
