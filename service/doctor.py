"""Looks at a model file or folder and says what stands between it and a model that the engine here can read, with what to do about each problem.

The reading is that of the Mac app (upstream/doctor.py): only the headers, with limits for every size and number, nothing run and nothing sent. Its
lists of number types and architectures are those of llama.cpp 1.2.0, the version of engines/built.json. This file adds what is different on
Windows: which file is looked at, three problems that need an advice of their own, and the words. A good report is about the files. Whether the app may
open the model is decided in backends.py."""
import functools, os, pathlib, re, runpy

import backends, memory, places

# What the shared part says about a damaged file, and what it really is. tests/test_doctor.py makes a file for each, so a new wording there is noticed.
APART = (
    ('PARTS_MIXED', ('do not belong together', 'says inside that it is', 'repeats tensor', 'has a part number outside'),
     'These parts come from different models or versions. Put only the parts of one download into the folder, all with their own names. Download them again if you are not sure which is which.'),
    ('NUMBERS_UNREAD', ('which this engine does not read', 'which is not known'), 'Choose another version of the same model. One with Q4_K_M or Q8_0 in its name is a good choice.'),
    ('FILE_BUSY', ('cannot be read',), 'Another program may still have this file open, such as a download or a virus scanner, or the file belongs to somebody else. Wait or close that program, then check again.'))
ACTIONS = {
    'FOLDER_UNREADABLE': 'Choose the .gguf file itself, or the folder that holds it, and check that it opens in File Explorer.',
    'INTEGRITY_FAILED': 'Download this file again. The one here is cut off or damaged.',
    'LINK_OUTSIDE': 'Copy the files of the model themselves into a folder on this PC and choose that.',
    'COMPANION_MISSING': 'Download the missing parts from the same page, and put all parts into one folder with the names they have there.',
    'NO_SPACE': 'Empty the Recycle Bin or move large files away, then check again. The model itself stays where it is and is not copied.'}
CHOICE = 'The files are in order. Whether this version of DENBOX AI can open the model is checked when you choose it.'


@functools.cache
def shared(): return runpy.run_path(str(pathlib.Path(__file__).resolve().parent.parent / 'upstream/doctor.py'))


def here(text): return text.replace('this Mac', 'this PC').replace('This Mac', 'This PC')


def inspect(path, total=None, now=None, free=None):
    """The report that the page draws. `path`: a file or folder that the person picked. `total`, `now`: memory of this PC in all and
    free now, `free`: room on its disk, in bytes. Raises EngineError when the
    place itself cannot be used."""
    try:
        there = places.allowed(path)
        if not os.path.lexists(there): raise FileNotFoundError   # allowed() also lets a new name in a folder pass
        name, first, notes = find(there)
        report = shared()['inspect'](name, free=free) if name else dict(facts={}, capabilities={}, findings=[first])
    except (places.Refused, FileNotFoundError) as e: raise backends.EngineError(str(e) if isinstance(e, places.Refused) else 'That file or folder is not there.') from None
    except OSError: raise backends.EngineError('Windows did not allow looking at this place. A program may have it open, or it belongs to somebody else.') from None
    found, caps = report['findings'], report['capabilities']
    found += notes
    if (facts := report['facts']).get('gguf') and facts.get('weights_bytes'):   # the shared part has the Mac's rule for memory, so it is not told how much there is
        m = memory.cost(facts['weights_bytes'], facts['gguf'])
        facts['memory_estimate_gb'] = round(memory.need(m, min(memory.CONTEXT, m['most'] or memory.CONTEXT)) / 2 ** 30, 1)
        never, later = memory.problems(m, total, now)
        if never: found.append(shared()['_f']('MEMORY_ADMISSION_DENIED', 'blocker', never))
        if later: found.append(dict(code='MEMORY_SHORT_NOW', level='note', text=later, action='Close other programs before you ask it something. With less memory it can use less of a chat at once, or it is not loaded.'))
    for f in found:
        for code, words, action in APART:
            if f['code'] == 'INTEGRITY_FAILED' and any(w in f['text'] for w in words): f.update(code=code, action=action)
        f.update(text=here(f['text']), action=here(ACTIONS.get(f['code'], f['action'])))
    blocked = any(f['level'] == 'blocker' for f in found)
    caps['text'] = dict(status='unsupported' if blocked else 'declared', why='See the problems below.' if blocked else CHOICE)
    if 'pictures' in caps: caps['pictures'] = dict(status='unsupported', why='DENBOX AI for Windows cannot look at pictures yet.')
    report.update(folder=shared()['_safe'](os.path.basename(there), 120), scope='llama.cpp engine of DENBOX AI for Windows',
                  verdict='blocked' if blocked else 'attention' if any(f['level'] == 'warning' for f in found) else 'passed')
    return report


def find(there):
    """(the .gguf file to read, the problem if there is none, notes). As backends.model() it looks only into this one folder. It follows no link: one to
    another computer would make Windows sign in there."""
    say, problem = shared()['_safe'], shared()['_f']
    folder, only = (there, None) if os.path.isdir(there) else os.path.split(there)
    entries = [e for e in os.scandir(folder) if not e.name.startswith('.')]
    ggufs = [e for e in entries if e.name.lower().endswith('.gguf')]
    if links := [e.name for e in ggufs if e.is_symlink()]: return None, problem('LINK_OUTSIDE', 'blocker', f'This is only a link to a model, not the model itself: {say(min(links))}.'), []
    names = sorted(e.name for e in entries if e.is_file(follow_symlinks=False))
    if only: return (there, None, []) if only.lower().endswith('.gguf') else (None, other(folder, [only]), [])
    half = [n for n in names if n.lower().endswith(shared()['UNFINISHED'])]
    notes = [problem('DOWNLOAD_UNFINISHED', 'note', f'A download seems not to be finished: {say(half[0])}.')] if half else []
    whole = {}   # numbered parts are one model
    for n in names:
        if n.lower().endswith('.gguf') and 'mmproj' not in n.lower(): whole.setdefault((m[1].lower(), m[3]) if (m := backends.PART.fullmatch(n)) else n, n)
    if len(whole) > 1: return None, problem('SEVERAL_MODELS', 'blocker', f'There are {len(whole)} GGUF models in this folder.'), notes
    return (os.path.join(folder, *whole.values()), None, notes) if whole else (None, other(folder, names), notes)


def other(folder, names):
    try: action = backends.other(folder, names)
    except (OSError, places.Refused, backends.EngineError): action = 'Choose a file that ends in .gguf, or the folder that holds it.'
    return dict(code='FORMAT_UNKNOWN', level='blocker', text='There is no GGUF model here.', action=action)


def text(report):
    """The report as a file that a person may give to somebody. Plain text: words from inside a model file could load something in a program that shows Markdown.
    A file can carry the name of its owner, so the name of this Windows user is taken out."""
    f, q = report['facts'], report['facts'].get('quantization') or {}
    facts = [('Format', f.get('format')), ('Architecture', f.get('architecture')), ('Numbers', ', '.join(f'{k} {v}' for k, v in q.items())), ('Size', f.get('weights_bytes') and f'{f["weights_bytes"] / 2 ** 30:.2f} GB'),
             ('Memory', f.get('memory_estimate_gb') and f'about {f["memory_estimate_gb"]} GB (estimate)'), ('License', f.get('license') or 'not stated')]
    lines = ['DENBOX AI for Windows, report about a model file', f'Checked {report.get("checked", "")[:16].replace("T", " ")} by reading the files only. It names the files of the model, and holds no folders, chats, passwords or keys.', '',
             'Model: ' + report['folder'], 'Result: ' + dict(blocked='Cannot be used yet', attention='Passed the file checks, with warnings', passed='Passed the file checks')[report['verdict']]]
    lines += [f'{k}: {v}' for k, v in facts if v] + ['', *(f'{k.capitalize()}: {v["status"]}. {v["why"]}' for k, v in report['capabilities'].items()), '']
    for x in report['findings']: lines += [f'[{dict(blocker="Problem", warning="Warning", note="Note")[x["level"]]}] {x["text"]} ({x["code"]})', '    What to do: ' + x['action']]
    if not report['findings']: lines.append('No problems found.')
    out, who = '\r\n'.join([*lines, '']), os.path.basename(os.path.normpath(os.environ.get('USERPROFILE') or os.path.expanduser('~')))
    return re.sub(rf'(?<![^\W_]){re.escape(who)}(?![^\W_])', '(name)', out, flags=re.I) if len(who) > 2 else out


def save(report, path):
    try: places.write(path, text(report).encode('utf-8'), picked=True)
    except places.Refused as e: raise backends.EngineError(str(e)) from None
    except OSError: raise backends.EngineError('The report could not be saved. Check free space, and choose a folder where you may save.') from None


def blocker(path):
    """The first reason why the engine cannot read this model, with what to do, or ''."""
    return next((f'{f["text"]} {f["action"]}' for f in inspect(path)['findings'] if f['level'] == 'blocker'), '')
