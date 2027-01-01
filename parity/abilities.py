"""Makes engine/abilities.json: what DENBOX AI for Windows can do, for its built-in engine. It has the form of the Mac's list, and enginectx.py reads both.

Only what a run on Windows has used is in it, and not what met only a stand-in for a program or a site of others. Each line belongs to a row of parity.json that names such a run, and says no more than was seen there; what the row calls open stands behind it. A row that is not built, was
never run, or is not a part of the app that is given out has no line. So a line here is no promise that something works on every PC.

The articles of Help are in it, too, in the words in which this app shows them (words.json, host/adapter.js), without those that only describe the Mac app. The engine points a person to them.

  python -X utf8 parity/abilities.py           says whether the file is up to date (1 if not)
  python -X utf8 parity/abilities.py --write   makes it

A new row with a run needs a line in SAYS, or a reason in NOT; without one nothing is made. A line that was there before and is gone goes to `gone`."""
import functools, json, pathlib, re, runpy, sys

HERE = pathlib.Path(__file__).resolve().parent
BOOK, RAN, RUN = HERE.parent / 'engine/abilities.json', ('verified', 'implemented', 'partial'), re.compile(r'\b5\d{10}\b')
# Row: (id, as in the Mac's list where there is one; what a person can do with it; words that lead to it; whether it needs the internet).
SAYS = dict(
    F01=('chats', 'Chats and typed text are there again after a new start and after a crash.', 'chat history draft title trash temporary', False),
    F02=('branches', 'Ask for an answer again, or change a question. The earlier versions stay.', 'again edit version branch regenerate', False),
    F03=('search', 'Search for words in the chats.', 'search find chat', False),
    F04=('projects', 'Projects with instructions of their own, and notes for the model.', 'project instructions notes memory', False),
    F05=('compare_answers', 'Another model writes a new version of an answer, and both are kept.', 'compare versions another model', False),
    F06=('prompts', 'Keep texts for questions that come again.', 'prompt library template', False),
    F07=('assistants', 'Assistants with instructions and documents.', 'assistant documents instructions', False),
    F09=('attach', 'Attach PDF, Office, picture and text files to a question.', 'attach file pdf word excel powerpoint picture document drop', False),
    F10=('ocr', 'Read the text in pictures and scanned pages with the text recognition of Windows, in the languages that Windows has.', 'picture scan text recognition ocr photo', False),
    F12=('knowledge', 'Add documents, find their words, and open the place that an answer names.', 'knowledge documents library source citation', False),
    F18=('doctor', 'Look at a model file: one that is cut off is named and cannot be chosen.', 'model file damaged incomplete check doctor gguf', False),
    F19=('engine_gguf', 'A GGUF model of the list answers on this PC, in a container without a network. Stop ends it.', 'model answer gguf llama local stop', False),
    F21=('model_choice', 'Choose a model for a project. If it is not on the PC, nothing else answers in its place.', 'model choose project task', False),
    F26=('compcontrol', 'Do small tasks in Notepad and the calculator, after a yes. Stop ends them.', 'computer use notepad calculator window click type control', False),
    F27=('browse', 'Read a web page and press on it, after a yes. Sites that were not allowed are not asked.', 'browser web page site read press', True),
    F30=('help', 'F1 opens Help, also without a model.', 'help f1 article', False),
    F32=('diagnostics', 'A page with checks, and a report without personal data.', 'diagnostics check report problem', False),
    F33=('backup', 'Save the chats as a backup, check it, and restore it after a yes.', 'backup restore save copy', False),
    F34=('erase', 'Choose what to remove from this PC. Chats go to the Recycle Bin.', 'remove delete erase data recycle bin', False),
    F35=('first_start', 'A first question without a model waits, gets a model by download, and is answered. Cancel holds it.', 'download model first start cancel pause', True),
    F36=('looks', 'The size of everything follows Windows, and Ctrl with Plus and Minus change it.', 'size zoom larger smaller text appearance', False),
    F37=('keyboard', 'Use the main parts with the keyboard.', 'keyboard keys accessibility', False),
    F38=('install', 'Install, update and uninstall as an ordinary user, or use the ZIP without installing. Uninstalling keeps the chats unless one says otherwise.', 'install update uninstall zip portable', False),
    X01=('export_chats', 'Save all chats as a file and take them in again.', 'export import json markdown html', False),
    X03=('privacy_page', 'See what is stored on this PC, how much, and in which folder.', 'privacy stored folder sent', False),
    X04=('vault', 'Passwords and tokens are kept by the Credential Manager of Windows.', 'password token key credential', False),
    X05=('menus', 'Shortcuts: Ctrl with N, F, K, B, comma and Enter, and F1.', 'shortcut keyboard menu command', False),
    X06=('window', 'One window and one running copy. It closes in order, and each Windows user has a folder of their own.', 'window close open copy user', False),
    X07=('outgoing', 'An ordinary start connects to no other computer, and the app opens without a network.', 'offline network internet connection leaves', False),
    X15=('linked', 'Make a budget and other linked documents from two files, and save the budget for Excel.', 'budget invitation slides linked documents excel make', False),
    X16=('scene', 'Draw a 3D scene, save it in its chat, and open it again.', '3d scene workspace draw', False),
    X17=('chat_agent', 'Look something up from an ordinary message, such as the weather or a version, after a yes.', 'look up weather version web current message', True),
    X18=('do_the_rest', 'Name files after one example, as copies, with undo.', 'rename files example receipts copies undo', False),
    X19=('flight', 'Flight mode keeps lookups from the internet.', 'flight mode offline internet', False),
    X20=('secure_folder', 'Card numbers are left out of a message before it is stored.', 'secure folder card number details form private', False))
NOT = dict(F17='the search ran with made-up answers only, never against huggingface.co', F20='it ran with made-up servers only, never with the real programs', F22='the app that is given out has no cloud models', X08='there is no link to PerfLimiter, only its name', X21='the engine is in no version that is given out yet')


def gap(row):
    g = row['gaps'].split(' Mac:')[0].removeprefix('Windows: '); return ' '.join((g[:1].upper() + g[1:]).split())


def js(text):
    """Plain values as they are written in host/adapter.js: words in single quotes, lists and names with values. Nothing is run."""
    tokens = re.compile(r"'((?:[^'\\]|\\.)*)'|//[^\n]*|([A-Za-z_]\w*)(?=\s*:)")
    out = tokens.sub(lambda m: json.dumps(re.sub(r'\\(.)', r'\1', m[1]), ensure_ascii=False) if m[1] is not None else json.dumps(m[2]) if m[2] else '', text); return json.loads(re.sub(r',(\s*[\]}])', r'\1', out))


@functools.cache
def helped():
    """The lines of Help as this app shows it."""
    tool = runpy.run_path(str(HERE.parent / 'tools/page.py')); page = tool['put'](tool['built']()[0], json.loads((HERE.parent / 'words.json').read_text('utf-8'))['words']); at = page.index('const HELP={') + len('const HELP=')
    adapter = (HERE.parent / 'host/adapter.js').read_text('utf-8'); part = lambda name, end: adapter[(a := adapter.index(f'  const {name} = ') + len(f'  const {name} = ')):adapter.index(end, a) + len(end)].strip()
    later = js(part('LATER', '\n')); setup, ours, not_yet = js(part('SETUP', '\n  ]\n')), js(part('OURS', '\n  }\n')), js(part('NOT_YET', '\n  }\n')); notes = js(part('ARTICLES', '\n  }\n').replace(': LATER', ': ' + repr(later)))
    spoken = lambda s: re.sub(r'\[\[|\]\]', '', s); short = lambda s: s if len(s) <= 160 else s[:158].rpartition(' ')[0].rstrip(',;:') + ' …'; lines = []
    for a in [not_yet, *setup, *(dict(a, **(dict(after='') | ours[a['id']] if a['id'] in ours else {})) for a in json.JSONDecoder().raw_decode(page[at:])[0]['articles'])]:
        note = notes.get(a['id'], '')
        if note == later or 'those of the Mac app' in note: continue
        said = ' '.join(x for x in (note, spoken(' '.join(a['text']))) if x); steps = ' '.join('%d. %s%s' % (k, spoken(s['text']), ' (Preferences, %s)' % s['page'] if s.get('page') else '') for k, s in enumerate(a['steps'], 1))
        lines.append(dict(id='help.' + a['id'], kind='help', name=a['title'], about=short(re.split(r'(?<=[.!?]) ', said)[0]), text=' '.join(x for x in (said, 'What to do: ' + steps if steps else '', spoken(a.get('after') or '')) if x), words=a['words'], of=[], on=['windows'], net=False, source='Help#' + a['id']))
    return lines


def make(data, version, before=None):
    """The whole file as text. SystemExit with what is missing."""
    ran = {r['id']: r for r in data['rows'] if r['windows']['result'] in RAN}; bad = [f'{i} has a run, and parity/abilities.py does not say what it means for a person' for i in ran if i not in SAYS and i not in NOT]
    bad += [f'{i} stands in parity/abilities.py, but no run on Windows used it' for i in (*SAYS, *NOT) if i not in ran] + [f'{i} is listed and left out' for i in SAYS if i in NOT]; lines = []
    for i, row in ran.items():
        if i not in SAYS: continue
        runs = sorted(set(RUN.findall(row['windows']['evidence']))); bad += [f'{i} names no run of windows_runs'] if not runs or not set(runs) <= data['windows_runs'].keys() else []
        k, about, words, net = SAYS[i]; name = re.sub(r' \((?:0\.\d+(?:, )?)+\)$', '', row['feature']).replace(' (Apple Vision)', '').replace('VoiceOver names and keyboard', 'Keyboard').replace('Disk image (on Windows: installer and portable ZIP)', 'Installer and portable ZIP')
        lines.append(dict(id='feature.' + k, kind='feature', name=name, about=about, text='Open there: ' + gap(row), words=words, of=[], on=['windows'], net=net, source=f'parity/parity.json#{i}, run {", ".join(runs)}'))
    lines += helped(); ids = [r['id'] for r in lines]; bad += [f'{k} is there twice' for k in sorted(set(ids)) if ids.count(k) > 1] + [f'{r["id"]}: more than 160 letters' for r in lines if len(r['about']) > 160]
    if bad: raise SystemExit('engine/abilities.json was not made:\n  ' + '\n  '.join(bad))
    old = before or {}; gone = dict(old.get('gone', [])) | {r['id']: r['name'] for r in old.get('lines', [])}; row = lambda v: json.dumps(v, ensure_ascii=False)
    return ('{"v": 1,\n"app": ' + row(version) + ',\n"about": "Made by parity/abilities.py from the runs in parity/parity.json and from the Help of this app. Do not edit it by hand.",\n"lines": [\n' + ',\n'.join(map(row, lines)) + '],\n"gone": '
            + row([[i, n] for i, n in sorted(gone.items()) if i not in ids]) + ',\n"events": {},\n"plain": [],\n"also": ' + row(json.loads((HERE.parent / 'page/engine/abilities.json').read_text('utf-8'))['also']) + '}\n')   # words of other languages, and those of the Help that they lead to


def main(args):
    was = BOOK.read_text('utf-8') if BOOK.is_file() else ''
    text = make(json.loads((HERE / 'parity.json').read_text('utf-8')), re.search(r'<Version>([\d.]+)</Version>', (HERE.parent / 'Common.props').read_text('utf-8'))[1], json.loads(was) if was else None)
    if '--write' in args: BOOK.write_text(text, 'utf-8', newline='\n')
    elif text != was: print('engine/abilities.json is not what the table says now: run python -X utf8 parity/abilities.py --write'); return 1
    v = json.loads(text); print(f'{sum(r["kind"] != "help" for r in v["lines"])} abilities for DENBOX AI for Windows {v["app"]}, each with a run, and {sum(r["kind"] == "help" for r in v["lines"])} articles of its Help'); return 0


if __name__ == '__main__': sys.exit(main(sys.argv[1:]))
