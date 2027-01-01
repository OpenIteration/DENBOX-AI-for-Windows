"""The Mac's page against the contract: every message it can send is known, with no field the contract does not name."""
import base64, contextlib, json, pathlib, re, runpy, shutil, subprocess, sys, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
WORDS = json.loads((ROOT / 'words.json').read_text('utf-8'))['words']
sys.path.insert(0, str(ROOT / 'service'))
import contract

UP = ROOT / 'upstream'
NEW = ROOT / 'page'   # parts that are newer than upstream/ and lie over it, see tools/page.py
part = lambda name: next(f for f in (NEW / name, UP / name) if f.is_file())
FILES = [part('studio.html'), *(part(n) for n in sorted({f.name for at in (UP, NEW) for f in at.glob('*.js')}))]


def closing(text, at):
    """The place behind the bracket that closes the one at `at`. Knows strings, which is enough for these calls."""
    depth, quote = 0, ''
    while at < len(text):
        c = text[at]
        if quote:
            if c == '\\': at += 1
            elif c == quote: quote = ''
        elif c in '\'"`': quote = c
        elif c in '([{': depth += 1
        elif c in ')]}':
            depth -= 1
            if not depth: return at + 1
        at += 1
    raise AssertionError('a bracket is not closed')


def parts(text):
    """The parts of `a,b:{c,d}` between the commas of the first level."""
    out, start, at = [], 0, 0
    while at < len(text):
        if text[at] in '([{\'"`':
            if text[at] in '([{': at = closing(text, at)
            else:
                end = at + 1
                while text[end] != text[at]: end += 2 if text[end] == '\\' else 1
                at = end + 1
        elif text[at] == ',':
            out.append(text[start:at])
            start = at = at + 1
        else: at += 1
    return [p.strip() for p in out + [text[start:]] if p.strip()]


def calls():
    """(file, action, fields) for each post('action', {...}). fields is None when they are put together elsewhere."""
    for file in FILES:
        text = re.sub(r'(?m)^ *// .*$', '', file.read_text('utf-8'))   # without lines that only explain
        for m in re.finditer(r"\b(?:post|toApp)\(", text):
            if text[:m.start()].endswith('function '): continue
            args = parts(text[m.end():closing(text, m.end() - 1) - 1])
            action, fields = args[0], []
            if len(args) > 1:
                fields = parts(args[1][1:-1]) if args[1].startswith('{') else None
                if fields is not None: fields = None if any(re.match(r'\.\.\.(?!\()', f) for f in fields) else [n for f in fields for n in (re.findall(r'[{,](\w+):', f) if f[0] == '.' else [re.match(r'\w+', f)[0]])]   # `...(a?{b:1}:{c:1})`: either of them
            yield file.name, action, fields


class Page(unittest.TestCase):
    def test_every_message(self):
        rules, n = contract.RULES, 0
        for file, action, fields in calls():
            n += 1
            if action == 'action': continue   # fileAct(), see below
            if action == "ids?'purge':'emptyTrash'": action = "'purge'"   # emptyTrash knows the same field
            action = action[1:-1]
            with self.subTest(file=file, action=action):
                if action in rules['unavailable']: continue
                known = (rules['service'] | rules['picked'] | rules['host']).get(action)
                self.assertIsNotNone(known, 'not in the contract')
                if action in ('health', 'ask', 'linked') and fields is None: continue   # healthAsk(), routeSend() and linked.js, see below
                if action in ('knowledge', 'agent', 'rest', 'engine', 'learn'): continue   # askKnow(), askAgent(), restAsk(), engineAsk() and learnAsk(), see below
                self.assertIsNotNone(fields, 'fields that cannot be read here')
                self.assertLessEqual(set(fields), set(known))
                self.assertLessEqual({k for k, v in known.items() if not v.endswith('?')}, set(fields), 'a needed field is missing')
        self.assertGreater(n, 100)

    def test_a_question(self):
        """The message is put together from several objects, which are all written in the call, and routeSend() adds two fields."""
        known, n = set(contract.RULES['service']['ask']), 0
        for file in FILES:
            text = file.read_text('utf-8')
            for m in re.finditer(r"\bpost\('ask',", text):
                call = text[m.start():closing(text, m.start() + 4)]
                names = {re.match(r'\w+', f)[0] for at in re.finditer(r'\{', call) for f in parts(call[at.end():closing(call, at.start()) - 1]) if not f.startswith('...')}
                n += 1
                with self.subTest(file=file.name, call=call[:80]): self.assertLessEqual(names, known)
        self.assertGreater(n, 5)
        self.assertIn('return{...v,...(r?.key?{shown:r.key}:{}),...(pick?{model:pick.key}:', part('routing.js').read_text('utf-8'))
        self.assertLessEqual({'shown', 'model'}, known)

    def test_questions_about_a_project(self):
        """linked.js puts the message together in one place, with only the fields that have a value."""
        said = part('linked.js').read_text('utf-8')
        self.assertEqual(said.count("post('linked',"), 1)
        self.assertIn("post('linked',{op,...(id?{id}:{}),...(base?{base}:{}),...(data?{data:JSON.stringify(data)}:{})})", said)
        self.assertEqual(contract.RULES['service']['linked'], dict(op='text', id='id?', base='id?', data='text?'))

    def test_questions_about_health(self):
        """healthAsk(op,{...}) puts the message together itself: the name, the number, and the fields it was given."""
        known, n = set(contract.RULES['service']['health']), 0
        for file in FILES:
            text = file.read_text('utf-8')
            self.assertEqual(text.count("post('health',{op,id,...args})"), file.name == 'health.js')
            if file.name == 'compute.js': continue   # how hard a chat may use the Mac: Windows does not show it (host/adapter.js), and the service refuses it
            for m in re.finditer(r'\bhealthAsk\(', text):
                n += 1
                args = parts(text[m.end():closing(text, m.end() - 1) - 1])
                given = {re.match(r'\w+', f)[0] for f in parts(args[1][1:-1]) if f and not f.startswith('...')} if len(args) > 1 and args[1].startswith('{') else set()
                with self.subTest(file=file.name, call=args): self.assertLessEqual({'op', 'id'} | given, known)
            if file.name == 'health.js': self.assertEqual(set(re.findall(r"\brun\('\w+'(?:,(\{[^}]*\}))?", text)), {'', '{}'})   # the only other way in: no more fields
        self.assertGreater(n, 8)

    def test_questions_about_knowledge(self):
        """askKnow(op,{...}) sends its fields in `args`; host/adapter.js takes them out, and makes the message for the file window of adding."""
        known, given = set(contract.RULES['service']['knowledge']), set()
        for file in FILES:
            text = file.read_text('utf-8')
            self.assertEqual(text.count("post('knowledge',{op,id,args})"), file.name == 'knowledge.js'); self.assertEqual(text.count("post('knowledge'"), file.name == 'knowledge.js')
            for m in re.finditer(r"\b(?:askKnow|knowDo)\('(\w+)'(?:,\{([^}]*)\})?\)", text): given.add(m[1]); self.assertLessEqual({f.split(':')[0] for f in (m[2] or '').split(',') if f}, known, m[0])
        # `again` only for a document that says so, as one of a Mac backup can. `casehas` and `casedelete` belong to legal cases, which are not offered here; the service refuses them (test_knowledge.py)
        self.assertEqual(given, {'view', 'add', 'again', 'stop', 'open', 'remove', 'search', 'cited', 'page', 'casehas', 'casedelete'})
        self.assertIn("m.op === 'add' ? {action: 'knowledgeAdd', id: m.id} : {action: m.action, op: m.op, id: m.id, ...m.args}", (ROOT / 'host/adapter.js').read_text('utf-8'))

    def test_questions_of_the_agent(self):
        """askAgent(op,{...}) sends its fields in `args`; host/adapter.js takes out those that the bridge knows. What a message that is looked up needs must be among them."""
        known, ops = set(contract.RULES['service']['agent']), set()
        for file in FILES:
            text = file.read_text('utf-8')
            self.assertEqual(text.count("post('agent',{op,id,args})"), file.name == 'agent.js'); self.assertEqual(text.count("post('agent'"), file.name == 'agent.js')
            if file.name != 'turn.js': continue
            for m in re.finditer(r"\b(?:askAgent|agentTry)\('(\w+)'(?:,\{([^}]*)\})?\)", text): ops.add(m[1]); self.assertLessEqual({'ref' if f.split(':')[0] == 'id' else f.split(':')[0] for f in (m[2] or '').split(',') if f}, known, m[0])
        self.assertEqual(ops, {'decide', 'turnshow', 'turnopen', 'turnweb', 'watchstop', 'tabset', 'tabvisit'})
        adapter = (ROOT / 'host/adapter.js').read_text('utf-8'); taken = re.search(r"for \(const k of \[([^\]]*)\]\) if \(args", adapter)[1]
        self.assertEqual({k.strip(" '") for k in taken.split(',')} | {'op', 'id', 'ref'}, known); self.assertIn("m.ref = args.id", adapter)

    def test_the_page_of_the_engine(self):
        """engineAsk(op,args) and learnAsk(op,args): every op is one that service/enginepage.py or enginelearn.py knows, with the fields it asks for. host/adapter.js sends the arguments as one text, and Export to the host."""
        self.addCleanup(setattr, runpy, 'run_path', runpy.run_path); import enginewin   # the service loads modules in a way of its own (macparts.py), which is not for tools/
        forms, learn = enginewin.page.OPS, enginewin.L['Learn'].OPS; asked = set()
        for file in FILES:
            text = file.read_text('utf-8'); self.assertEqual((text.count("post('engine',{op,id,args})"), text.count("post('engine'")), (1, 1) if file.name == 'engine.js' else (0, 0)); self.assertEqual((text.count("post('learn',{op,id,args})"), text.count("post('learn'")), (1, 1) if file.name == 'studio.html' else (0, 0))
            for m in re.finditer(r"\bengine(?:Ask|Do)\((?:\w+,)?'(\w+)'(?:,\{([^{}]*)\})?", text): asked.add(m[1]); self.assertIn(m[1], forms); self.assertLessEqual({f.split(':')[0] for f in re.sub(r'\([^()]*\)', '', m[2] or '').split(',') if f}, set(forms[m[1]][0]), m[0])
            for m in re.finditer(r"\blearn(?:Ask|Do)\('(\w+)',\{([^{}]*)\}", text): self.assertEqual({f.split(':')[0] for f in m[2].split(',')}, set(learn[m[1]]), m[0])
        self.assertLessEqual({'view', 'open', 'along', 'leave', 'keep', 'drawn', 'outside', 'export'}, asked)
        adapter = (ROOT / 'host/adapter.js').read_text('utf-8'); self.assertIn("op === 'export' ? {action: 'engineSave', id} : {action, op, id, data: JSON.stringify(args)}", adapter)
        look = enginewin.H['LOOK']   # what enginehost.py asks a page of the Mac app with one line of JavaScript, the adapter answers with the same words
        for same in (".querySelector('.assistant')", ".querySelector('.tools')", 'a.textContent.trim().length'): self.assertIn(same, look); self.assertIn(same, adapter.replace('?.querySelector', '.querySelector'))
        self.assertEqual(set(contract.RULES['service']['seen']), {'on', 'ask', 'room', 'there', 'done', 'chars', 'refused'})

    def test_do_the_rest(self):
        """restAsk(op,{...}) sends its fields in `args`; host/adapter.js takes them out, and makes the messages for the windows in which files are chosen."""
        text, known = part('rest.js').read_text('utf-8'), set(contract.RULES['service']['rest'])
        self.assertEqual(text.count("post('rest',{op,id,args})"), 1); self.assertEqual(text.count("post('rest'"), 1)
        for m in re.finditer(r"\brest(?:Do|Ask)\('(\w+)',\{([^}]*)\}", text): self.assertLessEqual({'item' if f.split(':')[0] == 'id' else f.split(':')[0] for f in m[2].split(',') if f}, known, m[0])
        adapter = (ROOT / 'host/adapter.js').read_text('utf-8')
        self.assertIn("{choose: 'restPick', more: 'restPick', learn: 'restPick', place: 'restFolder', bring: 'restRule'}", adapter)

    def test_words_of_windows(self):
        """The page is built with them, names the spare copy where it speaks about privacy and in Help, and its scripts may still run."""
        with tempfile.TemporaryDirectory() as folder:
            new = pathlib.Path(folder) / 'index.html'
            p = subprocess.run([sys.executable, '-B', '-X', 'utf8', str(ROOT / 'tools/page.py'), str(new)], capture_output=True, text=True, timeout=60)
            self.assertEqual(p.returncode, 0, p.stderr)
            page = new.read_text('utf-8')
        privacy, helped = (page[page.index(a):][:3000] for a in ("Privacy(){el(pane,'p','", 'Your chats stay on this PC. Only a program'))
        for text in (privacy, helped): self.assertIn('a spare copy of', text.split("','muted'")[0])
        for word in ('DENBOX AI itself goes online for models, and to look something up for a message', 'Microsoft Edge WebView2', 'diagnostic data to Microsoft'): self.assertIn(word, privacy.split("','muted'")[0])
        self.assertEqual(runpy.run_path(str(UP / 'bundle.py'))['policy'](page), page)
        self.assertEqual([w['from'] for w in WORDS if w['from'] in page and 'file' not in w], [])
        # The picture beside the name is the app's icon, once; the start page and the list of characters copy it. Since 0.17 it is Denbo in the Mac app too, so it is the shared one.
        icon = (UP / 'Harbor.iconset/icon_128x128.png').read_bytes()
        self.assertEqual([base64.b64decode(v) for v in re.findall(r'data:image/png;base64,([^"]+)', page[page.index('<img id=logo '):][:200000].split('>')[0])], [icon])
        self.assertEqual((icon[:8], icon[16:24]), (b'\x89PNG\r\n\x1a\n', bytes([0, 0, 0, 128] * 2)))
        self.assertEqual(sorted(set(re.findall(r'[^.!?{}\'"]{0,40}(?:no AI model yet|sends nothing)', re.sub(r'(?m)^// .*$', '', page)))), [' Choosing one sends nothing', ' DENBOX sends nothing', 'There is no AI model yet'], 'the first is about the services of the built-in engine; the second is about the local API, which Windows does not show; the last is shown above the message box, and only while there is none')

    def test_words_about_models_are_still_true(self):
        """A model or a provider that comes in must bring its own words for privacy in the same change."""
        said = ' '.join(w['to'] for w in WORDS)
        self.assertIn('if you connect Ollama or LM Studio in Preferences, Model: that program then gets your message', said)
        there = {'ask', 'models', 'cloudYes', 'web', 'link'} - set(contract.RULES['unavailable']) | {n for n in ('engine', 'models', 'cloud', 'servers') if (ROOT / f'service/{n}.py').exists()}
        for claim in ('has no AI model yet', 'sends nothing'): self.assertFalse(there and claim in said, f'words.json still says "{claim}", but there is {sorted(there)}')

    def test_what_windows_cannot_do_says_so(self):
        """Each name in the lists of host/adapter.js is a page or an article, and what they call missing is what the service refuses. A new feature fails here until its words change, too."""
        adapter, page = (ROOT / 'host/adapter.js').read_text('utf-8'), '\n'.join(f.read_text('utf-8') for f in FILES)
        only = re.search(r'const ONLY_MAC = \[(.*)\]', adapter)[1]
        partly, articles = (re.search(rf'const {n} = {{\n(.*?)\n  }}\n', adapter, re.S)[1] for n in ('PARTLY', 'ARTICLES'))
        for n in re.findall("'([^']+)'", only) + re.findall(r'^    (\w+):', partly, re.M): self.assertRegex(page, rf"PAGES\.{n}=|PAGES\['{n}'\]=|\n{n}\(\)\{{")
        have = {a['id'] for a in json.loads(part('help.json').read_text('utf-8'))['articles']}
        said = re.findall(r"(?:^    |, )'?([\w-]+)'?: (?=LATER|')", articles, re.M)
        self.assertGreater(len(said), 14); self.assertLessEqual(set(said), have)
        built = page.replace('Mac apps', 'apps')
        for names in ('GONE', 'START'):
            for n in re.findall("'([^']+)'", re.search(rf'const {names} = \[(.*?)\]', adapter, re.S)[1]): self.assertIn(f"'{n}'", built, 'is offered no more, or has another name now')
        self.assertLessEqual(set(re.findall("'([^']+)'", re.search(r"steps: \[\], see: \[(.*?)\]", adapter)[1])), have)
        gone = json.loads((ROOT / 'contracts/bridge.json').read_text('utf-8'))['unavailable']
        for action in ('voice', 'talk', 'schedule', 'tools', 'hands'): self.assertIn(action, gone, 'Windows can do this now: change the words in host/adapter.js')
        # The service knows cloud models. The app offers them only when build.ps1 copies their files, and says that they are missing only while it does not.
        left_out = 'upstream\\cloud.py' not in (ROOT / 'build.ps1').read_text('utf-8')
        self.assertEqual(('cloud' in said, 'Cloud models are not part of this version' in adapter, "'Set up cloud'" in adapter), (left_out,) * 3)
        self.assertNotIn('cloudYes', gone)

    def test_help_for_what_goes_wrong_on_windows(self):
        adapter = (ROOT / 'host/adapter.js').read_text('utf-8')
        ours = adapter[adapter.index('  const SETUP = ['):adapter.index('  // end of the Help of Windows')]
        have = {a['id'] for a in json.loads(part('help.json').read_text('utf-8'))['articles']} | set(re.findall(r"\{id: '([\w-]+)'", ours))
        for listed in re.findall(r'see: \[(.*?)\]', ours): self.assertLessEqual(set(re.findall(r"'([\w-]+)'", listed)), have, listed)
        # What an article quotes is what the app says. “Windows protected your PC” and “Unknown publisher” are the words of Windows.
        said = ''.join(f.read_text('utf-8') for d, kind in (('host', '*.cs'), ('installer', '*.iss'), ('service', '*.py')) for f in (ROOT / d).glob(kind))
        quoted = set(re.findall('“([^”]+)”', ours[:ours.index('  const OURS = {')])) - {'Windows protected your PC', 'Unknown publisher'}
        self.assertGreater(len(quoted), 8)
        for words in quoted: self.assertIn(words, said, 'the app says this no more: change the article')

    @unittest.skipUnless(shutil.which('node'), 'needs Node.js to run the search of the page')
    def test_questions_about_what_goes_wrong_find_their_article(self):
        """Without a model and without a network: the search of upstream/help.js on the articles of the built page and those of host/adapter.js."""
        adapter, helps = (ROOT / 'host/adapter.js').read_text('utf-8'), part('help.js').read_text('utf-8')
        with tempfile.TemporaryDirectory() as folder:
            new = pathlib.Path(folder) / 'index.html'
            subprocess.run([sys.executable, '-B', '-X', 'utf8', str(ROOT / 'tools/page.py'), str(new)], check=True, capture_output=True, timeout=60)
            page = new.read_text('utf-8')
            at = page.index('const HELP={') + len('const HELP=')
            articles = page[at:at + json.JSONDecoder().raw_decode(page[at:])[1]]
            asked = {'Windows says it protected my PC, how do I open the installer?': 'windows-warns',
                     'DENBOX does not start and says that files are missing': 'windows-start',
                     'the model download does not work on my company network': 'windows-download',
                     'it says that WebView2 is missing': 'windows-part',
                     'how do I share a tab of my browser with my orders and member price?': 'windows-tab',
                     'does it want access to my microphone?': 'permissions'}
            script = pathlib.Path(folder) / 'ask.js'
            script.write_text('\n'.join(['const HELP=' + articles + ',HELP_FAR=null', helps[helps.index('const HELP_SKIP'):helps.index('\nfunction helpOpen')],
                                         adapter[adapter.index('  const SETUP = ['):adapter.index('  // end of the Help of Windows')], 'windowsHelp()',
                                         f'console.log(JSON.stringify({{found: {json.dumps(list(asked))}.map(q => helpSearch(q).map(x => x.article ? x.article.id : x.id)), permissions: HELP.articles.find(a => a.id === "permissions")}}))']), 'utf-8')
            p = subprocess.run([shutil.which('node'), str(script)], capture_output=True, text=True, encoding='utf-8', timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        got = json.loads(p.stdout)
        for (question, article), found in zip(asked.items(), got['found']): self.assertEqual(found[:1], [article], (question, found))
        self.assertIn('allow nothing', got['permissions']['text'][0]); self.assertNotIn('Accessibility for tasks', json.dumps(got['permissions']))

    def test_what_the_mac_does_alone_is_not_offered(self):
        """Tasks that DENBOX does alone (work.js) need the agent, which Windows does not have. Their ways in are taken away."""
        adapter = (ROOT / 'host/adapter.js').read_text('utf-8')
        for text in ("'DENBOX does it alone'", "'Task that DENBOX does alone'", '.websearch', 'window.workSearch = '): self.assertIn(text, adapter)

    def test_keys(self):
        """No key of a Mac is shown, and each key that is shown is one that host/adapter.js or the page listens for. tests/host/Checks.cs presses them in the window."""
        adapter = (ROOT / 'host/adapter.js').read_text('utf-8')
        page = runpy.run_path(str(ROOT / 'tools/page.py'))['built']()[0]
        page = runpy.run_path(str(ROOT / 'tools/page.py'))['put'](page, WORDS)
        for text in (page, adapter): self.assertEqual(re.findall('.{0,40}[⌘⌥⇧⌃⌫⏎⎋].{0,40}', text), [])
        named = r"[^\n]{0,40}\b(?:(?:Command|Option|Cmd|Opt)[-+ ](?:Shift[-+ ])?(?:Enter|Return|Delete|click|[A-Z]\b)|(?:[Pp]ress|[Hh]old|[Hh]it) (?:the )?(?:Command|Option|Cmd|Return|Control)\b|data-lucide=command)[^\n]{0,20}"
        self.assertEqual([m for m in re.findall(named, page) if "'Command Enter'" not in m], [], 'the name of the setting is not shown, see adapter.js')
        self.assertIn("o.textContent = 'Ctrl Enter'", adapter)
        keys = {'Ctrl+' + k.upper() for k in re.search(r"const KEYS = \[(.*?)\]", adapter)[1].replace("'", '').split(', ')}
        listed = [k for k, _ in re.findall(r"\['([^']*)','([^']+)'\]", re.search(r'\nShortcuts\(\)\{for\(let \[k,l\] of \[(.*?)\]\)\{', page)[1]) if k]
        self.assertEqual(set(listed), keys | {'Ctrl+Shift+N', 'Ctrl+Plus', 'Ctrl+Minus', 'Ctrl+0', 'F1', '↑'}); self.assertEqual(len(listed), len(set(listed)))
        self.assertLessEqual(set(re.findall(r'\bCtrl\+(?:Shift\+)?(?:\w+|[^\s<\')])', page)), set(listed))

    def test_a_contrast_theme_shows_what_is_on(self):
        """The rules only; they were looked at in Chrome with its imitation of such a theme. Each state that the page sets has them, and the accents keep their colours."""
        adapter = (ROOT / 'host/adapter.js').read_text('utf-8')
        on = re.search(r"const ON = ':is\((.*)\)'", adapter)
        self.assertIsNotNone(on, 'host/adapter.js has no rules for it')
        states = {s for f in FILES for s in re.findall(r"setAttribute\('(aria-(?:pressed|selected|checked|current))'", f.read_text('utf-8'))}
        self.assertEqual(states, {'aria-pressed', 'aria-selected', 'aria-checked', 'aria-current'})
        for s in states: self.assertIn(f'[{s}', on[1])
        rules = adapter[adapter.index('@media (forced-colors: active)'):].split('}`)')[0]
        self.assertRegex(rules, r'\$\{ON\} \{[^}]*background: Highlight !important; color: HighlightText !important')
        self.assertRegex(rules, r'(?m)^ +button \{ border: 1px solid ButtonText')
        self.assertRegex(rules, r'button\[aria-label\^="Accent "\] \{ forced-color-adjust: none \}')
        self.assertIn(",'Accent '+c)", part('studio.html').read_text('utf-8'))

    def test_the_list_of_files_offers_only_what_works(self):
        """A button there whose message the service refuses is hidden."""
        adapter, page = (ROOT / 'host/adapter.js').read_text('utf-8'), part('studio.html').read_text('utf-8')
        listed = page[page.index('function drawLibrary(){'):page.index('\nconst paneCommand=')]
        titles = []
        for m in re.finditer(r'\bbtn\(r,', listed):
            args = parts(listed[m.start() + 4:closing(listed, m.start() + 3) - 1])
            if {a for a in re.findall(r"\bpost\('(\w+)'", args[3])} & set(contract.RULES['unavailable']): titles.append(args[4].strip("'"))
        self.assertEqual(titles, ['Save a copy', 'Move to Trash'], 'Windows can do this now, or there is a new button: change host/adapter.js')
        hidden = re.search(r"style\.replaceSync\('(.*?) \{ display: none \}", adapter)[1]
        for t in titles: self.assertIn(f'#library [title="{t}"]', hidden)

    def test_words_that_were_true_only_on_the_mac(self):
        page = runpy.run_path(str(ROOT / 'tools/page.py'))['built']()[0]
        page = runpy.run_path(str(ROOT / 'tools/page.py'))['put'](page, WORDS)
        for old in ('is read when you attach it (18,000', 'Dragging the app', 'a program on another computer; then you see', 'a program on another computer, his'): self.assertNotIn(old, page)
        for new in ('a note below the answer says how much', 'Uninstalling the app leaves your data', 'that program gets the instructions along', 'what he calls you go to that program'): self.assertIn(new, page)

    def test_words_that_do_not_fit_are_refused(self):
        put = runpy.run_path(str(ROOT / 'tools/page.py'))['put']
        for page, word in (('a b', {'from': 'c', 'to': 'd'}), ('a a', {'from': 'a', 'to': 'd'}), ('a', {'from': 'a', 'to': "d'"}), ('a', {'from': 'a', 'to': '<b>'})):
            with self.subTest(word), self.assertRaises(SystemExit): put(page, [word])

    def test_file_buttons(self):
        names = {n for f in FILES for n in re.findall(r"fileAct\('(\w+)'\)", f.read_text('utf-8'))}
        self.assertTrue(names)
        self.assertLessEqual(names, set(contract.RULES['unavailable']))


if __name__ == '__main__': unittest.main()
