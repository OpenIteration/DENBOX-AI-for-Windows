"""The built-in engine beside the model of a person, with the real llama.cpp in its container and the smallest model of the app for both (engines/second.ps1). It is run as an ordinary user
without a network, by the Python of a copy of the app that belongs to this user.
    python -I -X utf8 -B second.py <app folder> <model file> <new folder for data>
    python -I -X utf8 -B second.py <app folder> measure <new folder for data> <model file>    how long the engine that is in this app needs for a decision of brain.py, and what that costs the model of a person"""
import ctypes, json, os, pathlib, shutil, subprocess, sys, threading, time

MEASURE = sys.argv[2] == 'measure'; APP, MODEL, HOME = (pathlib.Path(a).resolve() for a in sys.argv[1:4])
WORDS = pathlib.Path(__file__).resolve().parent.parent / 'engine/instructions.txt'
sys.path.insert(0, str(APP / 'service'))
import builtin, container, engine, enginefile, guard, hardware, loaded, memory, places

bad = 0
QUESTION, FORM = [dict(role='system', content='You decide what to do next. Answer with JSON only.'), dict(role='user', content='The connection is down. Choose "wait" or "stop".')], dict(type='object', properties=dict(do=dict(enum=['wait', 'stop']), why=dict(type='string', maxLength=80)), required=['do', 'why'], additionalProperties=False)


def ok(good, name, got=''):
    global bad
    if not good: bad += 1
    print(f'  {"ok  " if good else "FAIL"}  {name}  {got}', flush=True)


def make(folder, model):
    """A built-in engine out of this model, with a true manifest."""
    folder.mkdir(parents=True, exist_ok=True); file = folder / 'small.gguf'; shutil.copyfile(model, file); f = dict(file=file.name, bytes=file.stat().st_size, sha256=enginefile.digest(file)); url = 'https://huggingface.co/Qwen/Qwen3-0.6B-GGUF'
    row = dict(f, level='4b', name='Qwen3 0.6B, for this check', get=[url + '/x'], source=dict(f, repository=url, revision='1' * 40), base=dict(repository=url, revision='1' * 40), changes=[], made=None, licence=dict(name='Apache-2.0', file='LICENSE', sha256='1' * 64, holder='Alibaba Cloud'), adapter=None, passed=[], **enginefile.inside(file))
    m = dict(v=1, engine='check-1', least_engine=engine.VERSION, editions=dict(standard=['4b'], extended=['4b']), edition='standard', models=[row], items=dict(instructions=None, abilities=None))
    shutil.copyfile(WORDS, folder / WORDS.name); enginefile.read(json.dumps(m)); (folder / enginefile.NAME).write_text(json.dumps(m), 'utf-8'); return file


def has(path): return {name: container.known(name) in container.rights(places.ready(str(path))) for name in guard.BOXES}


def until(true, seconds=60):
    end = time.monotonic() + seconds
    while not true() and time.monotonic() < end: time.sleep(.1)
    return true()


def request(n):
    """What brain.py is asked, made up: a form was sent, and nobody knows yet whether it arrived. Each one differs a little, as in the app."""
    return dict(goal='Send the form once and see whether it arrived.', limits=['Never send it twice.'], event=dict(kind='form.sent', revision=n, seen=dict(sent=True, answer='none yet'), origin=f'chat 4 message {n}', id=f'e{n}'),
                observations=[dict(n=1, what='page', value='The page still shows the form.', age_s=2 + n), dict(n=2, what='connection', value='online', age_s=1)], quoted=[dict(n=3, text='Thank you for your patience.', source='page')],
                tools=[dict(n=101, name='form_result', about='Look at the page again for a sign that the form arrived.', args={}, effect='none')], repairs=[dict(n=301, name='show', about='Show the page to the person')], workflows=[], context=[],
                checks=[dict(n=201, name='step_worked', what='The page says that the form arrived.')], tried=[], left=dict(steps=5, seconds=60))


def decide(b, n, seconds=900):
    d = b.decide(request(n), b.clock() + seconds)
    if not d: raise RuntimeError(f'no decision: {d.kind} {d.says}')
    return d


def measure():
    """The true engine of this app: its start, decisions of brain.py with their form, and what they cost the model of the person. Only numbers and the kinds of decisions are said."""
    own = HOME / 'own.gguf'; shutil.copyfile(sys.argv[4], own); l = loaded.Loaded(); e = l.beside = builtin.Engine(busy=lambda: l.coming); b = e.brain(HOME); reading, stream = [], guard.Model.stream
    def seen(self, *a, **k):
        for s in stream(self, *a, **k):
            if s.total and self.box == guard.BUILTIN: reading.append((s.prompt - s.tokens, s.speed))   # how many it has read, and how fast
            yield s
    guard.Model.stream = seen; middle = lambda v: sorted(v)[len(v) // 2]
    def story():
        for last in l.model.stream([dict(role='user', content='Write a long story about a lighthouse.')], 160): pass
        return last.speed
    try:
        print(f'  info  {hardware.memory()["total"] / 2 ** 30:.0f} GB, {os.cpu_count()} processors, no graphics card; {e.found()["manifest"]["engine"]}'); free, times = memory.free()[0], []
        for n in range(1, 7):
            reading.clear(); d = decide(b, n); k = d.took; times.append(k['seconds']); r = reading[-1] if reading else (0, 0)
            print(f'  info  decision {n}: {k["seconds"]} s, {k["load"]:.1f} s of it loading; {d["do"]}; {k["read"]} tokens in the request, {r[0]} read anew at {r[1]:.1f} a second, {k["tokens"]} written at {k["speed"]} a second, {k["tries"]} tries')
            if n == 1: taken = free - memory.free()[0]
        ok(True, 'decisions of brain.py by the true engine', f'the first {times[0]} s, the middle one of the later ones {middle(times[1:])} s; {taken / 2 ** 20:.0f} MB less are free, {e.holds() / 2 ** 20:.0f} MB are counted; last: {e.last}')
        b.leave(); l.get(str(own), 2048, lambda text: None, guard.Model(str(own), 2048)); alone = middle([story() for _ in range(3)])
        decide(b, 10); beside = middle([story() for _ in range(3)]); ok(e.ready() and l.model.alive(), 'both are loaded')
        during, took = [], []
        for n in range(11, 14):
            t = threading.Thread(target=lambda: took.append(decide(b, n).took['seconds'])); t.start(); during.append(story()); t.join()
        ok(len(took) == 3, 'the smallest model of a person beside it', f'{alone:.1f} tokens a second alone, {beside:.1f} with the engine loaded and at rest, {middle(during):.1f} while it decides; a decision then takes {middle(took)} s')
        print(f'  info  from what was measured here, a later decision may take {e.limit():.0f} s and one event {e.patience():.0f} s; the page would say: {e.view()["why"] or e.view()["state"]}')
        wants = threading.Event(); e.waits = wants.is_set
        for name, wait in (('a later decision', 2), ('the first one after a start', 6)):   # the person asks for something in the middle of it
            if wait > 2: b.leave()
            got = []; t = threading.Thread(target=lambda: got.append(b.decide(request(20 + wait), b.clock() + 120))); t.start(); time.sleep(wait); began = time.perf_counter(); wants.set()
            speed = story(); t.join(60); gone = got[0].took['seconds'] - wait if got and not got[0] else None; wants.clear()
            ok(bool(got) and not got[0] and got[0].kind == 'busy', f'{name} gives way to the person', f'{gone and round(gone, 1)} s after the question the engine was quiet; the answer came at {speed:.1f} tokens a second, {alone:.1f} without the engine')
        again = builtin.Engine(); ok(again.expected() is not None and again.timely(120) and not again.timely(1), 'what was measured is known after a new start of the app', f'a first decision {again.expected():.1f} s, limit {again.limit():.0f} s'); again.close()
    except Exception as x: ok(False, 'it was measured', f'{type(x).__name__}: {x}')
    finally: b.close(); e.close(); l.unload()
    sys.exit(bool(bad))


container.kernel.SetPriorityClass(ctypes.c_void_p(-1), 0x20)   # NORMAL, as when a person opens the app. GitHub's runner starts everything below that
HOME.mkdir(); os.chdir(HOME)
if MEASURE: measure()
own = HOME / 'own.gguf'; shutil.copyfile(MODEL, own); file = make(APP / builtin.FOLDER, MODEL)
first = {p: container.rights(places.ready(str(p))) for p in (own, file)}
l = loaded.Loaded(); e = l.beside = builtin.Engine(busy=lambda: l.coming)
say = lambda text: ''.join(s.text for s in l.model.stream([dict(role='user', content=text)], 40))
try:
    free = memory.free()[0]; began = time.monotonic(); l.get(str(own), 2048, lambda text: None, guard.Model(str(own), 2048)); ok(bool(say('Say hello.').strip()), 'the model of the person answers', f'after {time.monotonic() - began:.1f} s')
    began = time.monotonic(); e.start(); ok(e.ready() and l.model.alive(), 'the built-in engine is loaded beside it', f'{time.monotonic() - began:.1f} s; {(free - memory.free()[0]) / 2 ** 20:.0f} MB less are free with both, {l.holds() / 2 ** 20:.0f} MB are counted')
    ok((has(own), has(file)) == ({guard.NAME: True, guard.BUILTIN: False}, {guard.NAME: False, guard.BUILTIN: True}), 'each container may read its own file only', (has(own), has(file)))
    said = subprocess.run(['powershell', '-NoProfile', '-Command', "(Get-CimInstance Win32_Process -Filter \"Name='llama-server.exe'\" | Sort-Object CreationDate).Priority -join ' '"], capture_output=True, text=True, timeout=60, creationflags=subprocess.CREATE_NO_WINDOW).stdout.split()
    ok(said == ['8', '6'], 'the built-in engine has the lower priority of the two', said)   # 8 is normal, 6 below normal
    a = e.ask(QUESTION, 200, FORM); v = json.loads(a.text); ok(v['do'] in ('wait', 'stop') and set(v) == {'do', 'why'}, 'it answers in the form', a); ok(e.ask(QUESTION, 200, FORM).text == a.text, 'and the same request gets the same answer')
    both = []; t = threading.Thread(target=lambda: both.append(say('Count from 1 to 9.'))); t.start(); v = e.ask(QUESTION, 200, FORM); t.join(120); ok(bool(both and both[0].strip()) and v.text == a.text, 'both answer at the same time', f'the built-in engine writes {v.speed} tokens a second meanwhile, {a.speed} alone')
    got = []
    def long():
        try: got.append(e.ask([dict(role='user', content='Write a very long story about a lighthouse.')], 3000))
        except builtin.Cannot as x: got.append(x.kind)
    t = threading.Thread(target=long); t.start(); time.sleep(2); began = time.monotonic(); e.stop(); t.join(30); ok(got == ['stopped'] and e.ready(), 'Stop ends the answer, and it stays loaded', f'{time.monotonic() - began:.1f} s {got}')
    t = threading.Thread(target=long); t.start(); time.sleep(1); began = time.monotonic(); e.leave(); t.join(30); ok(got[1:] == ['memory'] and not e.model, 'it makes room in the middle of an answer', f'{time.monotonic() - began:.1f} s {got}')
    ok(l.model.alive() and bool(say('Say yes.').strip()), 'the model of the person goes on'); ok(container.rights(places.ready(str(file))) == first[file] and has(own)[guard.NAME], 'the rights of its file are as before, and those of the other one stay')
    ok(until(lambda: e.kept.look()['ok']), 'what has worked has a second name in the data folder', enginefile.look(APP / builtin.FOLDER)['kind']); ok(os.path.samefile(e.kept.look()['path'], file), 'which takes no room')
    e.close(); file.unlink(); file.write_bytes(b'GGUF, but half a file'); e = l.beside = builtin.Engine(); e.start(); ok(e.found()['kept'] and e.ask(QUESTION, 200, FORM).text == a.text, 'after a damaged update the one before answers')
    w = e.worker(); w.send(dict(model=str(e.folder() / 'small.gguf'), context=4096)); v = w.next(60); w.send(dict(id=1, messages=QUESTION, form=FORM, limit=200, most=3000)); r = w.next(120); ok('ready' in (v or {}) and (r or {}).get('said') == a.text, 'the lines for brain.py', r); w.close(); ok(not e.model, 'its end')
    b = e.brain(HOME); d = decide(b, 1); ok(bool(d['do']), 'brain.py gets a decision in its form', f'{d["do"]} {d.took}'); b.close(); ok(not e.model, 'and ends it')
except Exception as x: ok(False, 'it went through to its end', f'{type(x).__name__}: {x}')
finally:
    e.close(); l.unload()
ok(container.rights(places.ready(str(own))) == first[own], 'the rights of the model of the person are as before'); ok(not any(os.path.exists(r) for r in guard.BOXES.values()), 'no record of rights is left'); ok(not os.path.exists('active-model.json'), 'no choice of a model was written')
print(f'{bad} wrong' if bad else 'all of it works'); sys.exit(bool(bad))
