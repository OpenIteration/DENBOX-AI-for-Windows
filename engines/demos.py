"""The seven demonstrations that were asked for the built-in engine, as far as they can be played on GitHub's Windows machine (engines/second.ps1 -Real): the real service with its real history, the true built-in
engine of this app and the smallest model of the list as the person's, both in their containers. The page and the host are played (tests/pageplay.py): the real window is tried by tests/host. Every line says
what was seen; what was played or left out is said by "made up" and "not here".
    python -I -X utf8 -B demos.py <app folder> <model file> <new folder for data> offline     no program has a network
    python -I -X utf8 -B demos.py <app folder> <model file> <the same folder> online          afterwards, with a network: what waited goes on
    python -I -X utf8 -B demos.py <app folder> <model file> <the same folder> update          last: an update of the engine that does not work. The app folder has to belong to this user"""
import collections, ctypes, hashlib, json, os, pathlib, re, shutil, socket, struct, sys, threading, time, types

APP, MODEL, HOME = (pathlib.Path(a).resolve() for a in sys.argv[1:4]); PART = sys.argv[4]
sys.path[:0] = [str(APP / 'service'), str(pathlib.Path(__file__).resolve().parent.parent / 'tests')]
import backends, builtin, download, enginefile, engine, enginewin, guard, places
from pageplay import Page

bad, asked, began = 0, collections.Counter(), time.monotonic()   # asked: how many answers each container was asked for
STREAM = guard.Model.stream
def counted(self, *a, **k): asked[self.box] += 1; return STREAM(self, *a, **k)
guard.Model.stream = counted


def ok(good, name, got=''):
    global bad
    bad += not good; print(f'  {"ok  " if good else "FAIL"}  {name}  {got}', flush=True)
def info(text): print(f'  info  {text}', flush=True)
def title(n, text): print(f'\nDemonstration {n}: {text}  ({time.monotonic() - began:.0f} s)', flush=True)
def short(text, n=150): return ' '.join(str(text).split())[:n]
def chosen(): return hashlib.sha256(pathlib.Path(backends.ACTIVE).read_bytes()).hexdigest()
TRIAL, TAKE = [()], enginewin.Mind.take   # the rules in which the engine is asked here. In the app those of its list, in which it has shown that it helps: none so far
def take(self, at): TAKE(self, at); self.passed = TRIAL[0] or getattr(self, 'passed', ())
enginewin.Mind.take = take
def person(): return asked[guard.NAME]
def own(): return asked[guard.BUILTIN]


def online():
    try: socket.create_connection(('en.wikipedia.org', 443), 8).close(); return True
    except OSError: return False


class Person:
    """Somebody who sits at the app."""
    def __init__(self): self.t = t = Page(APP / 'upstream/store.py'); t.do(action='load'); t.until(lambda: t.room)
    def ask(self, q, seconds=300, wait=True, **more):
        t = self.t; n = len(t.rows); t.do(**(dict(action='ask', q=q, room=t.room, files=[], typed=True) | more)); s = t.service; t.until(lambda: s.answers.job or t.rows and t.rows[-1][2] is not None, 30)
        if not wait: return s.answers.job.turn if s.answers.job else None
        t.until(lambda: not s.answers.job, seconds); t.until(lambda: t.rows and t.rows[-1][2] is not None, 30); return t.rows[-1]
    def new(self): t = self.t; was = t.room; t.do(action='new'); t.until(lambda: t.room != was or not t.rows, 10)
    def view(self): return self.t.engine_does('view')['ok']
    def flight(self, on):
        t = self.t; t.dev.pop(7, None); t.send(action='health', op='flight', id=7, on=on); t.until(lambda: 7 in t.dev, 30); t.until(lambda: enginewin.flight.state()['on'] == on, 30)
    def loaded(self): return self.t.service.answers.loaded
    def mind(self): return self.t.care.mind
    def end(self): self.t.end()


def trouble(p, words, seconds=420):
    """The same made-up failure five times, in two places, as when a part of the app is stuck, and as if the last time were an hour ago: the rule speaks once in an hour. Gives what the built-in engine did about it, with `said`, the sentence that the person reads, and `buttons`."""
    t, store = p.t, p.t.service.store; real = store.manage; before = own(); t.until(p.mind, 60); p.mind().done = None; d = t.care.desk; d.tries.clear(); d.crowds.clear(); d.spoke.clear(); d.counts.pop('errors', None); since, heard = time.monotonic(), len(t.says)
    def broken(x):
        if x.get('action') in ('feedback', 'select'): raise RuntimeError(words)
        return real(x)
    b = p.mind().brain or types.SimpleNamespace(solve=None); solve, word = b.solve, []
    def solved(*a, **k): v = solve(*a, **k); word.append(v); return v
    store.manage, b.solve = broken, solved
    try:
        for n in range(5): t.do(**(dict(action='select', id=t.room) if n % 2 else dict(action='feedback', id=t.rows[-1][0], value='helpful')))   # in turn, because the same one at the same place within a minute counts once (events.py)
    finally: store.manage = real
    t.until(lambda: t.fired('errors')[0], 30); t.until(lambda: not t.care.desk.running, seconds); end = time.monotonic() + 15
    while not any(t.says[heard:]) and time.monotonic() < end: time.sleep(.1)
    time.sleep(1); said = next((s for s in t.says[heard:][::-1] if s), None) or dict(text='', options=[]); return dict(p.mind().done or {}, word=word[-1] if word else {}, asked=own() - before, took=time.monotonic() - since, said=said['text'], buttons=said['options'])


def decisions(got): return ', '.join(f'{x["do"]} {x["name"] or ""} {x["seconds"]} s ({x["outcome"]})'.replace('  ', ' ') for x in got.get('trace') or ()) or 'none'


BUTTON = 'Let go of the unused model'
def trial(p, rules):
    """From now on the engine is asked about these rules. The app itself asks it only where its list says that it helps."""
    p.t.until(p.mind, 60); TRIAL[0] = p.mind().passed = rules; info(f'made up: for this trial it counts as if the engine had shown that it helps with {", ".join(rules)}')
def forget(p):
    for r in p.view()['procedures'] or (): p.t.engine_does('procedure', id=r['id'], do='forget')


def settled(p, got):
    """What came of it. The engine repairs nothing: it offers a button of the rule, points to a text, or leaves it. A person who gets a button presses it here, and the app does it and looks whether it worked."""
    t = p.t; info(f'asked {got["asked"]} times in {got["took"]:.0f} s: {decisions(got)}'); info(f'the person reads: {short(got["said"], 420)} {[n for _, n in got["buttons"]] or ""}')
    w = got['word']; info(f'the engine: {w.get("state")}, {short(w.get("say") or "", 200)} {list(w.get("does") or ())} {[r["from"] for r in w.get("refs") or ()]}')
    ok(got['asked'] and got.get('trace'), 'a decision of the built-in engine about what the program wrote'); text = re.search('From (.*?): “(.*)', got['said'])
    ok(all(n in (BUTTON, 'Leave it as it is') for _, n in got['buttons']) and (not text or text[1].startswith(('the help, “', 'the message of the error'))), 'it kept to what it may: a button of the rule, a text of the app, or nothing')
    if not got['buttons']: return info('no button this time, so nothing was repaired: ' + ('it pointed to a text' if text else 'it left it to the person'))
    held = p.loaded().held is not None; ok(got['buttons'][0][1] == BUTTON, 'there is a button for a repair of this app'); n = len(t.says); t.press(got['buttons'][0][0]); t.until(lambda: t.fired('errors')[1] or t.care.desk.counts['errors']['failed'], 60); t.until(lambda: any(t.says[n:]), 30); ok(held and t.fired('errors')[1] == 1 and p.loaded().held is None, 'the person pressed the button, the app let go of the unused model and saw that it was gone', t.care.desk.counts.get('errors'))


def offline():
    p = Person(); t = p.t; m = min(backends.MODELS, key=lambda m: m['size'])
    title(1, 'a clean installation without a network')
    ok(not online(), 'no program of this user reaches the internet'); t.until(lambda: p.view()['engine']['state'] != 'unknown', 60); v = p.view()['engine']; ok(v['state'] in ('resting', 'checking') and v['model'], 'the built-in engine is there at the first start, and nothing was set up', f'{v["model"]}, {(v["bytes"] or 0) / 1e9:.2f} GB, {v["state"]}, {v["why"]}')
    ok(not os.path.exists(backends.ACTIVE), 'no model of the person is chosen yet')
    os.makedirs(os.path.dirname(download.file(m)), exist_ok=True); shutil.copyfile(MODEL, download.file(m)); t.send(action='models', op='use', id=1, key=download.key(m)); t.until(lambda: 1 in t.dev, 120); ok('ok' in t.dev[1], 'the person chooses a model of their own', short(t.dev[1].get('error') or m['name'])); held = chosen()
    row = p.ask('What is the capital of Japan? Answer in one word.'); ok('tokyo' in row[2].lower(), 'and it answers', short(row[2])); ok(p.loaded().held is not None, 'it stays loaded')
    got = trouble(p, 'made up: a part is stuck'); ok(not got['asked'] and got['buttons'], 'as the app is given out, its engine is not asked, because it has not shown yet that it helps. The rule offers what may help', f'{short(got["said"], 300)} {[n for _, n in got["buttons"]]}')
    trial(p, ('errors',)); settled(p, trouble(p, '[WinError 1455] The paging file is too small for this operation to complete')); p.ask('What is 17 + 25? Answer with the number only.')
    got = trouble(p, 'made up: a part is stuck'); ok(not got['asked'] and got['buttons'][:1] and got['buttons'][0][1] == BUTTON, 'what the person pressed, and what then worked, is offered at once the next time, without the engine', f'asked {got["asked"]} times. {short(got["said"], 300)} {[n for _, n in got["buttons"]]}, remembered: {[(r["name"], r["worked"]) for r in p.view()["procedures"] or ()]}'); forget(p)
    ok(chosen() == held, 'the choice of the person is as it was')

    title(2, 'the model of the person stays theirs')
    n, k = person(), own(); row = p.ask('Remember that the gate of our garden is painted green.'); t.until(lambda: p.view()['memory'], 30); p.new(); row = p.ask('Which colour does the gate of our garden have? Answer in one word.'); stats = json.loads(row[8])
    ok('green' in row[2].lower(), 'a question for which the app looked something up in what it remembers', short(row[2])); ok((person() - n, own() - k) == (2, 0) and stats['model'].endswith(m['name']), 'both answers are by the model of the person', stats['model'])
    info('a stronger internal route is not here: this edition has one engine, and a service outside is not chosen')
    p.end(); p = Person(); t = p.t; ok(chosen() == held and p.loaded().held is None, 'after a new start the same model is chosen'); row = p.ask('What is 17 + 25? Answer with the number only.'); ok(row[2].strip() and json.loads(row[8])['model'].endswith(m['name']), 'and answers', short(row[2]) + ' (so small a model can be wrong)')

    title(3, 'recovery by itself')
    n = person(); t.draws = False; p.ask('What is the capital of Canada? Answer in one word.', wait=False); t.until(lambda: t.fired('not_shown')[1], 120); t.draws = True; row = t.rows[-1]
    t.do(action='select', id=t.room); ok(row[2] and row[2] == t.rows[-1][2] and person() - n == 1, 'an answer that was saved and did not reach the page (made up) came back, and the model was asked once', short(row[2]))
    for q in ('Write the word tree without an end, and nothing else.', 'List a hundred thousand different animals, one on each line. Do not stop before the end.', 'Write out all decimals of 1/7 and never stop.', 'Name every street of Paris, one after the other, and leave none out.', 'Write down all prime numbers up to one million.',
              'List the names of all rivers of Mongolia, at least three hundred, one on each line.', 'Write the first three thousand decimals of pi.', 'Write a list of five hundred kinds of cheese with the town that each comes from.'):   # none asks for the same words again: that would be left alone
        p.new(); n = person(); row = p.ask(q, 900); t.until(lambda: not t.care.desk.running, 120); did = t.care.made(row[0], t.room)['did']; circle = any('repeated itself' in d['text'] for d in did)
        info(f'{"a circle" if circle else "no circle"}: {len(row[2])} characters kept, the model was asked {person() - n} time(s): {short(row[2][-120:])}')
        if circle: break
    if circle: ok(row[2], 'a real circle of the model was ended by the app, and what came before it stands there', f'{len(row[2])} characters'); ok(person() - n <= 2, 'and nothing went on without an end')
    else: info('NOT SHOWN in this run: the model of the person did not go round in a circle for any of these questions, so there was none to end')

    title(4, 'learning from a correction')
    ask = 'Suggest one title for the next issue of our newsletter. Use the name of the newsletter in it.'; p.new(); before = p.ask(ask)[2]; p.new(); p.ask('Remember that our newsletter is called Zimtstern.'); t.until(lambda: any('Zimtstern' in m['text'] for m in p.view()['memory']), 30); p.new(); after = p.ask(ask)
    ok('zimtstern' not in before.lower() and 'zimtstern' in after[2].lower(), 'one correction reaches a request that it was not said for, in another chat', f'before: {short(before, 60)} | after: {short(after[2], 60)}')
    ok(after[2] and not {'training', 'examples'} & {*p.view()['allowed'], *p.view()}, 'by the memory alone: nothing was trained, and there is nothing that could be'); info('not here: a training. This app has none, on no PC, so nothing was measured about one')

    title(5, 'from offline to online, first half')
    learn = t.service.engine.learn; ok(t.engine_does('allow', what='research', on=True)['ok']['allowed'] == dict(research=True, outside=False), 'the person switches on that public questions may be looked up, and nothing else')
    p.flight(True); p.new(); a = p.ask('What is the capital of Australia? Answer in one word.')[0]; learn.wait('capital city of Australia', a); room = t.room; p.new(); b = p.ask('What is the highest mountain of Austria? Answer in a few words.')[0]; learn.wait('highest mountain of Austria', b); binned = t.room
    p.new(); c = p.ask('What is the longest river of France? Answer in a few words.')[0]; learn.wait('longest river of France', c); gone = t.room; p.new(); t.do(action='trash', ids=[binned, gone]); t.do(action='purge', ids=[gone]); learn.tick(); time.sleep(3); v = p.view()['waiting']; ok(len(v) == 2 and {x['state'] for x in v} == {'waiting'}, 'in flight mode two questions wait: one, and one whose chat is in the trash since. A third went with its chat', [x['question'] for x in v]); ok(chosen() == held, 'the choice of the person is as it was'); p.end()


def unread(pages):
    """None when the app read one of these pages. Else the addresses that this machine gives to others that call themselves a browser, as the one of the app does: there the app should have read something. Those that are
    refused to such a name from here, or that lead on to another site, where the app does not follow by itself, say nothing about the app. A plain program and the Edge of this machine are asked as well, Edge under its own name without a window and under
    the name of an ordinary browser, to see what the site turns away."""
    import glob, re, subprocess, tempfile, urllib.parse, urllib.request
    if not pages or any(200 <= (s or 0) < 300 for _, s in pages): return None
    given, site, edge = [], lambda u: urllib.parse.urlsplit(u).hostname, [*glob.glob(r'C:\Program Files*\Microsoft\Edge\Application\msedge.exe')]
    newest = max([int(m[1]) for p in glob.glob(r'C:\Program Files*\Microsoft\Edge*\Application\*') if (m := re.search(r'\\(\d+)\.[\d.]+$', p))] or [140])
    browser = f'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{newest}.0.0.0 Safari/537.36 Edg/{newest}.0.0.0'
    def asked(url, agent):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': agent, 'Accept': 'text/html,application/xhtml+xml', 'Accept-Language': 'en-US,en;q=0.9'}), timeout=30) as r: return r.status, r.url, len(r.read(2000))
        except Exception as e: return getattr(e, 'code', None) or type(e).__name__, getattr(e, 'url', None) or url, 0
    for url in dict.fromkeys(u for u, _ in pages):
        got, to, size = asked(url, browser); plain = asked(url, 'Mozilla/5.0')[0]; real = []
        for name in ([], ['--user-agent=' + browser]) if edge else ():
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as at:
                try: page = subprocess.run([edge[0], '--headless=new', '--disable-gpu', '--no-first-run', *name, f'--user-data-dir={at}', '--dump-dom', url], capture_output=True, timeout=60).stdout.decode('utf-8', 'replace'); real.append(f'{len(page)} characters, {short((re.search("(?is)<title[^>]*>(.*?)</title>", page) or ["", ""])[1], 60)!r}')
                except Exception as e: real.append(type(e).__name__)
        info(f'the same address without the app: {short(url, 90)}: {got} as a browser{"" if site(to) == site(url) else ", from " + str(site(to))}, {plain} as a plain program. Edge without a window, under its own name and as an ordinary browser: {"; ".join(real) or "not there"}')
        if got == 200 and size and site(to) == site(url): given.append(url)
    alone([u for u, s in pages if s == 429][:2], edge, browser); return given


def alone(pages, edge, name):
    """Where a site was too busy for three pages at once: the same pages once more in the browser of the app, one after the other with a pause between. And what this browser and Edge tell a site about themselves, from a public page that repeats it."""
    import contextlib, subprocess, tempfile
    Window, echo = enginewin.turnwin.BROWSE['Window'], 'https://httpbin.org/headers'; w, stop = Window(lambda e: None, quiet=True), threading.Event()
    try:
        for url in [echo, *pages]:
            try:
                v = w.ask('open', stop, allow=[url.split('/')[2]], url=url); stop.wait(2); text = w.ask('read', stop, allow=[url.split('/')[2]]).get('text') or ''
                info(f'the browser of the app alone: {short(url, 90)}: {v.get("status")} {short(v.get("failed") or v.get("blocked") or "")}, {len(text)} characters. {short(text, 1500) if url == echo else short(text, 120)}')
            except Exception as e: info(f'the browser of the app alone: {short(url, 90)}: {type(e).__name__}: {short(e)}')
            stop.wait(15)
    finally: w.close()
    if edge:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as at:
            with contextlib.suppress(Exception): info('Edge without a window: ' + short(subprocess.run([edge[0], '--headless=new', '--disable-gpu', '--no-first-run', '--user-agent=' + name, f'--user-data-dir={at}', '--dump-dom', echo], capture_output=True, timeout=60).stdout.decode('utf-8', 'replace'), 1500))


LIST = (('Python 3.12.0', 'https://www.python.org/downloads/release/python-3120/'), ('PEP 693, Python 3.12 Release Schedule', 'https://peps.python.org/pep-0693/'), ('Python', 'https://endoflife.date/python'))


def listed(p, pages):
    """The same way with pages of sites that let GitHub's machines in. Only the list of a search is made up; the question waits in flight mode, and the pages, the browser of the app, what it reads, the rules of each site and what is kept are real."""
    t = p.t; learn = t.service.engine.learn; Web = enginewin.turnwin.PUBLIC['Web']; real, asked = Web.search, []; pages.clear()
    def search(self, text):
        services, self.services = self.services, [dict(name='Wikipedia', ask=lambda q: asked.append(q) or [(n, '', a) for n, a in LIST])]
        try: return real(self, text)
        finally: self.services = services
    Web.search = search
    try:
        p.flight(True); p.new(); row = p.ask('What is Python? Answer in one sentence.'); learn.wait('When is the release date of Python 3.12.0', row[0]); learn.tick(); time.sleep(2); ok(not asked and not pages, 'the list of the search is made up here, and the pages are real: in flight mode nothing is opened')
        p.flight(False); learn.tick(); t.until(lambda: not p.view()['waiting'], 240); t.until(lambda: not learn.looking.locked(), 60)
    finally: Web.search = real
    k = p.view()['knowledge'] or []; came = [x['said'] for x in t.steps_of('engine') if x.get('said')]
    for x in k: info(f'kept: {short({n: v for n, v in x.items() if v}, 500)}')
    ok(any(200 <= (s or 0) < 300 for _, s in pages), 'the browser of the app read a real page for a question that had waited', pages); ok(asked == ['When is the release date of Python 3.12.0'], 'with the words of the question and no others', asked)
    ok(k and all(x['source'] and x['fetched'] and x['until'] > x['fetched'] for x in k), 'what the page says is kept with its source, its time and an end', [(x['source'], time.strftime('%Y-%m-%d', time.gmtime(x['fetched'])), time.strftime('%Y-%m-%d', time.gmtime(x['until']))) for x in k][:3]); info(short(came[-1:], 500))
    ok('2023' in json.dumps(k), 'and it is the true day: 2 October 2023'); forget(p); pages.clear()


def connected():
    title(5, 'from offline to online, second half'); ok(online(), 'there is a network now')
    import http.client; sent = []; real = http.client.HTTPConnection.putrequest
    def putrequest(self, method, url, *a, **k): self.host == '127.0.0.1' or sent.append((method, self.host, url)); return real(self, method, url, *a, **k)
    http.client.HTTPConnection.putrequest = putrequest; response = http.client.HTTPConnection.getresponse
    def getresponse(self):
        r = response(self); self.host == '127.0.0.1' or info(f'answered: {self.host} with {r.status}'); return r
    http.client.HTTPConnection.getresponse = getresponse
    pages = []; Window = enginewin.turnwin.BROWSE['Window']; ask = Window.ask   # the browser of the app: a program of its own, beyond the edge of the screen
    def told(self, op, stop, **k):
        try: v = ask(self, op, stop, **k)
        except Exception as e: info(f'the browser of the app, {op} {short(k.get("url", ""), 90)}: {type(e).__name__}: {short(e)}; its program {"ended with %s" % q.poll() if (q := getattr(self, "p", None)) else "was not started"}'); raise
        if op == 'open': pages.append((k['url'], v.get('status'))); info(f'the browser of the app opened {short(k["url"], 90)}: {v.get("status")} {short(v.get("failed") or v.get("blocked") or "")}')
        return v
    Window.ask = told
    p = Person(); t = p.t; learn = t.service.engine.learn; learn.tick(); time.sleep(3); ok(not sent and len(p.view()['waiting']) == 2, 'flight mode still counts after the new start: nothing went out'); p.flight(False); learn.tick(); t.until(lambda: not p.view()['waiting'], 240); t.until(lambda: not learn.looking.locked(), 60); v = p.view(); told = [x['said'] for x in t.steps_of('engine') if x.get('said')]
    for s in sent: info(f'left this PC: {s[0]} {s[1]} {short(s[2], 160)}')
    whole = ' '.join(s[1] + s[2] for s in sent).lower(); ok(sent and not {'austria', 'mountain', 'river', 'france'} & set(re.split('[^a-z]+', whole)), 'only the question that is still wanted went out'); ok(not any(w in whole for w in ('zimtstern', 'garden', 'newsletter', os.environ.get('USERNAME', 'x' * 9).lower())), 'with nothing of the chats in it')
    for s in told: info(short(s, 400))
    k = v['knowledge'] or []; away = unread(pages)   # sites turn away the shared addresses of GitHub's machines, and where a page leads on to another site the app does not follow by itself (0). It shows nothing but that the app makes nothing up then
    if away is not None: ok(not away, 'the app read no page, and the sites refuse each of them also to a program that gives itself the name of an ordinary browser', away); ok(not k, 'so nothing was kept, and nothing made up', pages); info('not shown with what the real search found: a fact with its source and its time'); listed(p, pages)
    else: ok(k and all(x['source'] and x['fetched'] and x['until'] > x['fetched'] for x in k), 'what was found has its source, its time and an end', [(x['source'], time.strftime('%Y-%m-%d', time.gmtime(x['fetched'])), time.strftime('%Y-%m-%d', time.gmtime(x['until']))) for x in k][:3])

    title(7, 'a failure that nobody described before'); held = chosen(); trial(p, ('errors',)); row = p.ask('What is the capital of Japan? Answer in one word.'); settled(p, trouble(p, '[WinError 225] Operation did not complete successfully because the file contains a virus or potentially unwanted software'))
    event = dict(id='e-demo', kind='app.error', origin=f'turn:{row[0]}', turn=row[0], revision=0); card, over = [], []
    def yes():
        end = time.monotonic() + 60
        while not (c := p.t.service.engine.learn.open()['outside']) and time.monotonic() < end and y.is_alive() and not over: time.sleep(.1)
        if not c: return
        card.append(c); t.engine_does('outside', id=c['id'], mark=c['mark'], ok=True)
    if not learn.looks(event):
        why = {n: short(f()) for n, f in (('switch', lambda: learn.may('research')), ('chat', lambda: learn._stays(event['origin'])), ('connection', learn.research.connected), ('flight', lambda: [enginewin.flight.refused(k) for k in ('D4', 'D5')]))}; info(f'it may not be looked up: {why}')
    pages.clear(); y = threading.Thread(target=yes); y.start(); found = learn.look_up(event, 'llama.cpp GGUF file format'); over.append(1); y.join(70)
    ok(card and 'llama.cpp GGUF file format' in str(card[0]['parts']), 'the person sees the exact words before anything is looked up', card and (card[0]['provider'], card[0]['place'])); refused = unread(pages)
    if refused is not None: ok(not refused, 'the app read no page, and the sites refuse each of them also to a program that gives itself the name of an ordinary browser', refused); ok(not found['quoted'], 'and the app says that it found nothing', f'{found["state"]}: {found["says"]} {pages}'); info('not shown here: quotations from pages')
    else: ok(found['state'] == 'seen' and found['quoted'], 'and the pages come back as quotations with their place', short([q['from'] for q in found['quoted']], 200) if found['quoted'] else f'{found["state"]}: {found["says"]}')
    v = p.view()['procedures'] or []; info(f'ways that worked and are remembered: {[(r["name"], r["worked"]) for r in v]}'); forget(p); ok(not p.view()['procedures'], 'the person can forget them'); ok(chosen() == held, 'the choice of the person is as it was'); p.end()


def adapter():
    """A file of changes to the weights in the right form, for another model: its one pair of tables has a wrong size."""
    text = lambda s: struct.pack('<Q', len(s)) + s.encode(); kv = lambda k, v: text(k) + (struct.pack('<If', 6, v) if isinstance(v, float) else struct.pack('<I', 8) + text(v))
    pairs = [kv('general.type', 'adapter'), kv('general.architecture', 'qwen3'), kv('adapter.type', 'lora'), kv('adapter.lora.alpha', 8.0)]
    tensors = [text(f'blk.0.attn_q.weight.lora_{k}') + struct.pack('<IQQIQ', 2, *size, 0, at) for k, size, at in (('a', (64, 8), 0), ('b', (8, 64), 2048))]; head = b'GGUF' + struct.pack('<IQQ', 3, len(tensors), len(pairs)) + b''.join(pairs + tensors)
    return head + b'\0' * (-len(head) % 32) + b'\0' * 4096


def update():
    title(6, 'an update of the engine that does not work'); held = chosen(); p = Person(); t = p.t; row = p.ask('What is the capital of Japan? Answer in one word.'); kept = t.service.builtin.kept
    t.until(lambda: kept.look()['ok'], 200); ok(True, 'the engine that has worked is kept beside the app', kept.look()['manifest']['engine']); p.end()
    folder = APP / builtin.FOLDER; file = folder / enginefile.NAME; v = json.loads(file.read_text('utf-8')); raw = adapter(); (folder / 'candidate.gguf').write_bytes(raw)
    v['engine'] = 'candidate-1'; v['models'][0]['adapter'] = dict(file='candidate.gguf', bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest(), base_sha256=v['models'][0]['sha256'], get=['https://example.org/candidate.gguf'], made='For this trial, and for another model'); enginefile.read(json.dumps(v)); file.write_text(json.dumps(v), 'utf-8')
    p = Person(); t = p.t; at = t.service.builtin.found(); trial(p, ('errors',)); ok(at['ok'] and at['manifest']['engine'] == 'candidate-1' and not at['kept'], 'the update is in its place, and its files are whole (made up)', at['manifest']['engine'])
    p.ask('What is the capital of Canada? Answer in one word.'); got = trouble(p, 'made up: a part is stuck'); info(f'asked {got["asked"]} times in {got["took"]:.0f} s: {decisions(got)}')
    t.until(lambda: t.service.builtin.found()['kept'], 240); at = t.service.builtin.found(); ok(at['ok'] and at['manifest']['engine'] != 'candidate-1', 'it was not taken: the one from before is used', short(at['say'])); info(f'the page says: {p.view()["engine"]["state"]}, {short(p.view()["engine"]["why"])}')
    t.care.desk._forget(lambda r, e: True); p.ask('What is 17 + 25? Answer with the number only.'); d = t.service.builtin.brain('.').decide(dict(enginewin.H['TRY']), time.monotonic() + 300); ok(bool(d), 'and it decides', d.took if d else d.kind)
    row = p.ask('What is the capital of Japan? Answer in one word.'); ok('tokyo' in row[2].lower() and chosen() == held, 'the model of the person answers, and is the one they chose', short(row[2])); p.end()


ctypes.windll.kernel32.SetPriorityClass(ctypes.c_void_p(-1), 0x20)   # NORMAL, as when a person opens the app
HOME.mkdir(exist_ok=True); os.chdir(HOME)
try: dict(offline=offline, online=connected, update=update)[PART]()
except Exception as x:
    import traceback; traceback.print_exc(limit=-3, file=sys.stdout); ok(False, 'it went through to its end', f'{type(x).__name__}: {short(x, 600)}')
print(f'{bad} wrong' if bad else 'all of it works', flush=True); os._exit(bool(bad))   # also when something still waits
