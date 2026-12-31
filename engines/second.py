"""The built-in engine beside the model of a person, with the real llama.cpp in its container and the smallest model of the app for both (engines/second.ps1). It is run as an ordinary user
without a network, by the Python of a copy of the app that belongs to this user.
    python -I -X utf8 -B second.py <app folder> <model file> <new folder for data>
    python -I -X utf8 -B second.py <app folder> measure <new folder for data>          how long the engine that is in this app needs for a decision, with the words that every request begins with"""
import json, os, pathlib, shutil, sys, threading, time

MEASURE = sys.argv[2] == 'measure'; APP, MODEL, HOME = (pathlib.Path(a).resolve() for a in sys.argv[1:4])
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
    row = dict(f, level='4b', name='Qwen3 0.6B, for this check', get=[url + '/x'], source=dict(f, repository=url, revision='1' * 40), base=dict(repository=url, revision='1' * 40), changes=[], licence=dict(name='Apache-2.0', file='LICENSE', sha256='1' * 64, holder='Alibaba Cloud'), adapter=None, **enginefile.inside(file))
    m = dict(v=1, engine='check-1', least_engine=engine.VERSION, editions=dict(standard=['4b'], extended=['4b']), edition='standard', models=[row], items=dict(instructions=None, abilities=None))
    enginefile.read(json.dumps(m)); (folder / enginefile.NAME).write_text(json.dumps(m), 'utf-8'); return file


def has(path): return {name: container.known(name) in container.rights(places.ready(str(path))) for name in guard.BOXES}


def until(true, seconds=60):
    end = time.monotonic() + seconds
    while not true() and time.monotonic() < end: time.sleep(.1)
    return true()


def measure():
    """The first decision, and later ones whose beginning the engine has read already. Only seconds and numbers of tokens are said."""
    e = builtin.Engine(); at = e.found(); words = (e.folder() / enginefile.ITEMS['instructions']).read_text('utf-8').strip(); times = []
    try:
        for n in range(6):
            if not n: e.start()
            v = e.ask([dict(role='system', content=words), dict(role='user', content=json.dumps(dict(goal='the download is finished', event=dict(kind='download', revision=n, seen='the connection is down', since=60 + n), left=dict(steps=3, seconds=30))))], 700, FORM); json.loads(v.text); times.append(e.last['answer'])
            print(f'  info  decision {n + 1}: {e.last["answer"]} s, {v.read} tokens read, {v.tokens} written, {v.speed} a second')
        ok(True, 'the engine of this app was measured', f'{at["manifest"]["engine"]}: loaded in {e.last["load"]} s, the first decision {times[0]} s, the middle one of the later ones {sorted(times[1:])[2]} s, {e.holds() / 2 ** 20:.0f} MB are counted, {hardware.memory()["total"] / 2 ** 30:.0f} GB and {os.cpu_count()} processors')
    except Exception as x: ok(False, 'it was measured', f'{type(x).__name__}: {x}')
    finally: e.close()
    sys.exit(bool(bad))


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
except Exception as x: ok(False, 'it went through to its end', f'{type(x).__name__}: {x}')
finally:
    e.close(); l.unload()
ok(container.rights(places.ready(str(own))) == first[own], 'the rights of the model of the person are as before'); ok(not any(os.path.exists(r) for r in guard.BOXES.values()), 'no record of rights is left'); ok(not os.path.exists('active-model.json'), 'no choice of a model was written')
print(f'{bad} wrong' if bad else 'all of it works'); sys.exit(bool(bad))
