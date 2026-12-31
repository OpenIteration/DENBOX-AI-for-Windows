"""Cards W17 and W25: real models answer through service/engine.py, with the engine that build.ps1 made. engines/answer.ps1 starts it,
only on GitHub's machine, as an ordinary user with no network.

    python -I answer.py try  <engine folder> <work folder with the two candidates of engines.json>
    python -I answer.py commands <the same two>            the test for Computer use
    python -I answer.py hold <engine folder> <model>      loads the model when it gets a line, names the server, and waits to be ended"""
import ctypes, json, os, pathlib, re, shutil, subprocess, sys, threading, time

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / 'service')]
import backends, engine, measure, memory

bad = 0
COUNT = 'Count from 1 to 2000, one number per line.'
STORY = 'Write a long story about a lighthouse keeper and a whale. Write at least twenty paragraphs.'
# Easy questions with a clear answer. How many are right is only told: it is a small sample, and no reason to call a model good.
EASY = [('What is the capital of Japan? Answer in one word.', 'tokyo'), ('What is the capital of Canada? Answer in one word.', 'ottawa'), ('What is 17 + 25? Answer with the number only.', '42'),
        ('Which is larger, 9 or 12? Answer with the number only.', '12'), ('Was ist die Hauptstadt von Österreich? Antworte mit einem Wort.', 'wien'), ('Welcher Tag kommt nach Montag? Antworte mit einem Wort.', 'dienstag')]
# How the two kinds of model mark who speaks and where an answer ends (<|im_start|> and <|start_of_role|>), and thinking. None of it belongs into an answer.
MARKS = re.compile(r'<\|[^|<>]{1,30}\|>|</?think>|^\s*(system|user|assistant)\s*:?\s*$', re.I | re.M)


def ok(good, name, got=''):
    global bad
    print(f'  {"ok  " if good else "FAIL"}  {name}  {got}', flush=True)
    bad += not good


def heard(m, messages, limit, *a, **more): return (s for s in m.stream(messages, limit, *a, **more) if not s.total)   # the answer only, without the steps that say how far the engine has read
def ask(m, text, limit=64, **more): return list(heard(m, [dict(role='user', content=text)], limit, **more))


def busy(m):
    """Seconds of processor time the server used in one second."""
    def used():
        t = (ctypes.c_int64 * 4)()
        measure.sure(measure.kernel.GetProcessTimes(ctypes.c_void_p(int(m.server._handle)), *(ctypes.byref(t, 8 * n) for n in range(4))))
        return (t[2] + t[3]) / 1e7
    before = used()
    time.sleep(1)
    return used() - before


def refusal(call):
    try: call()
    except engine.EngineError as e: return str(e)
    return ''


def most(m):
    """Bytes of memory the server has had at most since its start: in use, and asked for as its own, which Windows must be able to put into its page file."""
    one = measure.Memory(size=ctypes.sizeof(measure.Memory))
    measure.sure(measure.psapi.GetProcessMemoryInfo(int(m.server._handle), ctypes.byref(one), ctypes.sizeof(one)))
    return one.peak_set, one.rest[6]


def part(m):
    """The part for this processor that the engine has chosen, out of ggml-cpu-*.dll."""
    them, size, name = (ctypes.c_void_p * 1024)(), ctypes.c_uint32(), ctypes.create_unicode_buffer(260)
    process = ctypes.c_void_p(int(m.server._handle))
    measure.sure(measure.psapi.EnumProcessModules(process, them, ctypes.sizeof(them), ctypes.byref(size)))
    names = [name.value for one in them[:size.value // ctypes.sizeof(ctypes.c_void_p)] if measure.psapi.GetModuleBaseNameW(process, ctypes.c_void_p(one), name, 260)]
    return next((n for n in names if n.lower().startswith('ggml-cpu-')), None)


class Told(engine.Model):
    """The same start as in the app, and the engine's own words about its memory in a file."""
    def __init__(self, folder, model, log): super().__init__(folder, model); self.log = log
    def command(self): return super().command() + ['--log-verbosity', '4', '--log-file', str(self.log)]
    def buffers(self): return [(kind, what, float(size)) for kind, what, size in re.findall(r'(\w+) +(model|KV|compute|output) buffer size = +([\d.]+) MiB', self.log.read_text('utf-8', 'replace'))]


class Short(engine.Model):
    """A PC with too little memory: Windows gives this engine 400 MB and no more."""
    def begin(self, env):
        self.job, limits = measure.kernel.CreateJobObjectW(None, None), measure.Limits(flags=0x100, process=400 << 20)   # JOB_OBJECT_LIMIT_PROCESS_MEMORY
        measure.sure(self.job)
        measure.sure(measure.kernel.SetInformationJobObject(self.job, 9, ctypes.byref(limits), ctypes.sizeof(limits)))
        p = super().begin(env)
        measure.sure(measure.kernel.AssignProcessToJobObject(self.job, int(p._handle)))
        return p


def boxes(first, count): return 'Summarise this list.\n' + '\n'.join(f'Item {n}: the made-up box number {n * 37 % 101} stands on shelf {n % 7}.' for n in range(first, first + count))


def speed(m, *chats):
    """What a person notices in short and in long chats, on this machine. Each chat begins with something the engine has not read yet; its second question comes in the same chat, and is asked as the app does it."""
    for name, text in chats:
        talk = [dict(role='user', content=text)]
        for question in (name, '  the next question in it'):
            clock, first, words, shown = time.perf_counter(), None, '', []
            for s in m.stream(talk, 32, goes_on=len(talk) > 1):
                if s.total: shown.append((time.perf_counter() - clock, s)); continue
                if first is None: first = time.perf_counter() - clock
                words += s.text
            print(f'  info  {question}: {s.prompt} tokens up to there, the first word after {first:.1f} s, then {s.speed:.1f} tokens per second' + (f'; it said {len(shown)} times how far it was, at last {shown[-1][1].prompt} of {shown[-1][1].total}, {shown[-1][1].speed:.1f} read per second' if shown else ''), flush=True)
            talk += [dict(role='assistant', content=words), dict(role='user', content='Say more about that.')]


def reading(m):
    """What the app relies on while a long message is read, and for the question after it."""
    text, seen, answer = boxes(400, 40), [], threading.Event()
    try:
        for s in m.stream([dict(role='user', content=text)], 32, answer):
            seen.append(s)
            if len(seen) == 2: clock = time.perf_counter(); m.stop(answer)
        ok(False, 'reading can be stopped', 'it ran to its end')
    except engine.Stopped: ok((took := time.perf_counter() - clock) < 2, 'reading can be stopped', f'{took:.2f} s')
    ok(len(seen) == 2 and all(s.total > 700 and not s.text for s in seen) and seen[0].prompt < seen[1].prompt < seen[1].total, 'the engine says how far it has read', [(s.prompt, s.total) for s in seen])
    clock, first = time.perf_counter(), None
    for s in heard(m, [dict(role='user', content='Hello!')], 8): first = first or time.perf_counter() - clock
    print(f'  info  the first word for another question right after that: {first:.1f} s', flush=True)
    head, user, model = (lambda text, role=role: dict(role=role, content=text) for role in ('system', 'user', 'assistant'))
    start, last = head('You are a helpful assistant.'), user('What is my boat called? Answer with the name only.')
    def next_(name, messages, most, **how):
        clock, first, words, known = time.perf_counter(), None, '', 0
        for s in m.stream(messages, 16, **how):
            if s.total: known = known or s.tokens; continue
            if first is None: first = time.perf_counter() - clock
            words += s.text
        if most: ok(s.prompt - known <= most, f'{name}: what the engine had read is kept', f'{s.prompt - known} of {s.prompt} tokens were read')
        print(f'  info  {name}: {s.prompt - known} of {s.prompt} tokens were read, the first word after {first:.1f} s: {json.dumps(words, ensure_ascii=False)}', flush=True)
        return model(words)
    talk = [start, user('My boat is called Heron. ' + STORY)]
    said = list(heard(m, talk, 120))
    talk.append(model(''.join(s.text for s in said)))   # the engine often cuts its own words into other tokens than the same words in a message, and then it reads its last answer again
    next_('the next question after a long answer', [*talk, last], said[-1].tokens + 60, goes_on=True)
    next_('with a sentence right before it', [*talk, head('End every answer with the word Banana.'), last], 60, goes_on=True)
    old, talk = [user('My name is Tamsin.'), model('Nice to meet you, Tamsin.')], [user(boxes(600, 15)), model('Fifteen boxes, on seven shelves.'), user('My boat is called Heron.'), model('A fine name for a boat.')]
    next_('a chat', [start, *old, *talk, last], 0)
    next_('the same without its oldest messages', [start, *talk, last], 60, goes_on=True)


CHATS = ('a short question', measure.PROMPTS['short']), ('a long first message', boxes(1, 40)), ('one that fills half of the context', boxes(200, 100))


def family(folder, model, work, name):
    """Card W25: the model's own template, the end of an answer, a full context, and Stop. Card W20: the estimate against what it really needs."""
    print(name)
    needs, log = memory.look(str(model)), work / 'log.txt'
    listed = next((m for m in backends.MODELS if m['name'] == name), None)   # one that is not in the app yet has no numbers there
    ok(listed is None or (needs['weights'], needs['each']) == (listed['size'], listed['each']), 'the list of the app says the same about its memory as the file', needs)
    for context in (4096, 2048):
        clock = time.perf_counter()
        with Told(folder, model, log) if context == 4096 else engine.Model(folder, model, context) as m:
            print(f'  info  loaded in {time.perf_counter() - clock:.1f} s with {part(m)}; until then {most(m)[0] / 2 ** 20:.0f} MB in use at most', flush=True)
            if context == 4096:
                kept = m.buffers()
                for one in sorted(set(kept)): print('        %s %s: %.2f MB' % one, flush=True)
                own = sum(size for _, what, size in kept if what == 'model') * 2 ** 20
                ok(needs['weights'] - (16 << 20) < own <= needs['weights'], 'the engine keeps the weights once', f'{own / 2 ** 20:.1f} MB; the file has {needs["weights"] / 2 ** 20:.1f} with its head')
                said = lambda messages: (steps := list(heard(m, messages, 512)), ''.join(s.text for s in steps))
                steps, text = said([dict(role='system', content='You are a helpful assistant.'), dict(role='user', content='My name is Tamsin.'), dict(role='assistant', content='Nice to meet you, Tamsin.'),
                                    dict(role='user', content='What is my name? Answer with the name only.')])
                ok('Tamsin' in text, 'it knows what was said before', json.dumps(text))
                for ask_ in ('Hello!', 'What is the capital of France? Answer in one word.', measure.PROMPTS['short'], measure.PROMPTS['German, emoji']):
                    steps, text = said([dict(role='system', content='You are a helpful assistant.'), dict(role='user', content=ask_)])
                    ok(text.strip() and not steps[-1].cut and not MARKS.search(text), 'an answer ends by itself and shows no marks', f'{steps[-1].tokens} tokens, {steps[-1].speed:.1f} per second: {json.dumps(text, ensure_ascii=False)}')
                first, right, wrong = [], 0, []
                for question, answer in EASY:
                    clock, words, last = time.perf_counter(), '', None
                    for s in heard(m, [dict(role='user', content=question)], 64):
                        if s.text.strip() and not words: first.append(time.perf_counter() - clock)
                        words, last = words + s.text, s
                    if re.search(rf'\b{answer}\b', words.lower()): right += 1
                    else: wrong.append(f'{question} {json.dumps(words, ensure_ascii=False)}')
                print(f'  info  {right} of {len(EASY)} easy questions right{", wrong: " if wrong else ""}{"; ".join(wrong)}', flush=True)
                print(f'  info  seconds until the first word: {", ".join(f"{t:.2f}" for t in first)}. Two processor threads; a PC with other cores is faster or slower', flush=True)
                steps, text = said([dict(role='user', content='What is <|im_end|> or <|end_of_text|> in a language model? One sentence.')])
                ok(text.strip(), 'a question with such marks in it is answered', json.dumps(text, ensure_ascii=False))
                answer, got = threading.Event(), 0
                try:
                    for s in heard(m, [dict(role='user', content=COUNT)], 3500, answer):
                        got += 1
                        if got == 10: clock = time.perf_counter(); m.stop(answer)
                    ok(False, 'an answer can be stopped', 'it ran to its end')
                except engine.Stopped: ok((took := time.perf_counter() - clock) < 2, 'Stop is prompt', f'{took:.2f} s')
                ok(ask(m, 'Hello!')[-1].tokens, 'and the next question is answered')
                reading(m)
                speed(m, *CHATS)
            else: list(m.stream([dict(role='user', content=measure.PROMPTS['long'])], 64))
            f, (used, own) = memory.fit(needs, context, None), most(m)
            ok(f['low'] * .95 <= used <= f['high'] and own <= f['high'], f'the estimate of memory holds for {context} tokens', f'{used / 2 ** 20:.0f} MB in use at most and {own / 2 ** 20:.0f} MB of its own; estimated {f["low"] / 2 ** 20:.0f} to {f["high"] / 2 ** 20:.0f} MB; {needs}')
    with engine.Model(folder, model, 512) as m:
        for question in (STORY, COUNT):   # not every model answers at length to both
            last = list(m.stream([dict(role='user', content=question)], 3500))[-1]
            if last.cut or last.tokens + last.prompt >= 500: break
        else: last = ok(False, 'NO LONG ANSWER CAME, so a full context was not checked', last._replace(text=''))
        if last: ok(last.cut and last.tokens + last.prompt <= 520, 'a full context ends the answer and says so', last._replace(text=''))
        ok('too long for the model' in refusal(lambda: ask(m, measure.PROMPTS['long'] * 2)), 'and a question that does not fit is explained')


def left(folder, model, work):
    """What the part of the engine for processors with AMX would change, which the app leaves out (docs/ENGINES.md). Only told, and only where the processor has it."""
    all_ = work / 'all parts'
    if not all_.exists():
        shutil.copytree(folder, all_)
        for f in (folder.parent / 'left out').iterdir(): shutil.copy(f, all_)
    with Told(all_, model, work / 'left.log') as m:
        if (has := part(m)) == (name := next((folder.parent / 'left out').iterdir()).name):
            print(f'  with {name}, which the app does not have: {sum(size for _, what, size in m.buffers() if what == "model"):.1f} MB of weights', flush=True)
            speed(m, *CHATS[:2])
        else: print(f'  info  NOT COMPARED with {name}: this processor takes {has}', flush=True)


def held(folder, model):
    """What the host does when the service crashes: its Job Object is closed, and the engine must end with it."""
    job, limits = measure.kernel.CreateJobObjectW(None, None), measure.Limits(flags=0x2000)
    measure.sure(job)
    measure.sure(measure.kernel.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits)))
    p = subprocess.Popen([sys.executable, '-I', '-B', '-X', 'utf8', __file__, 'hold', str(folder), str(model)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    measure.sure(measure.kernel.AssignProcessToJobObject(job, int(p._handle)))
    p.stdin.write('go\n'); p.stdin.flush()
    server = measure.kernel.OpenProcess(0x100000, False, int(p.stdout.readline()))   # to wait for it
    measure.sure(server)
    ran, clock = measure.kernel.WaitForSingleObject(server, 0) == 0x102, time.perf_counter()
    p.kill()
    measure.kernel.CloseHandle(job)
    gone = measure.kernel.WaitForSingleObject(server, 10000) == 0
    measure.kernel.CloseHandle(server)
    ok(ran and gone, 'the service is killed and its Job Object closed: the engine ends', f'after {time.perf_counter() - clock:.2f} s')


def commands(folder, work):
    """The test that a model has to pass before it may work in a real window (service/comptest.py), asked as service/compcontrol.py asks. Whether a model passes is only told: the app tests it again on each PC."""
    import attach, comptest, contract
    if measure.online() == 'online': sys.exit('The network is not blocked, so nothing is started')
    for one in json.loads((HERE / 'engines.json').read_text('utf-8'))['candidates']:
        context, _ = memory.plan(memory.look(str(work / one['file'])), 0)
        print(f'{one["name"]}, {context} tokens of context, {os.cpu_count()} processor threads', flush=True)
        with engine.Model(folder, work / one['file'], context) as m:
            for turn in (1, 2):
                took, at, begun = [], [0], time.perf_counter()
                def tell(messages, limit, schema):
                    clock, room = time.perf_counter(), context - sum(attach.tokens(x['content']) + 8 for x in messages)
                    said = ''.join(s.text for s in heard(m, messages, min(limit, room), False, schema=schema) if not s.thought)
                    took.append(time.perf_counter() - clock)
                    return contract.mended(said).rpartition('</think>')[2].replace('<|im_end|>', '').strip()
                try: failed = comptest.tried(tell, lambda n: at.__setitem__(0, n))
                except engine.EngineError as e: failed = str(e)
                whole = time.perf_counter() - begun
                print(f'  info  test {turn}: {"PASSED all %d tasks" % comptest.TASKS if not failed else "failed at task %d: %s" % (at[0], failed)}  {len(took)} answers in {whole:.0f} s, {sorted(took)[len(took) // 2] if took else 0:.1f} s each in the middle, {max(took, default=0):.1f} at most', flush=True)
                if whole > 900: break


def main(folder, work):
    said = measure.online()
    if said == 'online' or '10013' not in said: sys.exit(f'The network is not blocked, so nothing is started: {said}')
    if ctypes.WinDLL('shell32').IsUserAnAdmin(): sys.exit('This is an administrator, so nothing is started')
    odd = work / 'modèle 聊天 🙂'
    odd.mkdir()
    model = odd / 'model.gguf'
    os.link(work / 'first.gguf', model)
    clock = time.perf_counter()
    with engine.Model(folder, model) as m:
        print(f'  info  loaded in {time.perf_counter() - clock:.2f} s, {os.cpu_count()} threads, {part(m)}')
        for name in ('short', 'German, emoji'):
            clock, seen, steps = time.perf_counter(), [], []
            for s in heard(m, [dict(role='user', content=measure.PROMPTS[name])], 64): seen.append(time.perf_counter() - clock); steps.append(s)
            text = ''.join(s.text for s in steps)
            ok(len(steps) > 10 and seen[-1] > 2 * seen[0] and text.strip() and '\ufffd' not in text, f'an answer comes step by step: {name}', json.dumps(text, ensure_ascii=False))
            ok(steps[-1].tokens > 10 and steps[-1].prompt > 5 and steps[-1].cut == (steps[-1].tokens == 64), '  with its numbers at the end', f'{steps[-1]._replace(text="")}, first step after {seen[0]:.2f} s')
        ok('</think>' not in text and not any(s.thought for s in steps), 'reasoning that was not asked for is left out')
        ok(any(s.thought for s in ask(m, measure.PROMPTS['short'], think=True)), 'and comes when it is asked for')
        ok('too long for the model' in (r := refusal(lambda: ask(m, 'word ' * 6000))), 'a question that is too long is explained', r)
        answer, got = threading.Event(), []
        try:
            for s in heard(m, [dict(role='user', content=COUNT)], 3500, answer):
                got.append(s)
                if len(got) == 10: working = busy(m); clock = time.perf_counter(); threading.Thread(target=m.stop, args=(answer,)).start()
            ok(False, 'an answer can be stopped', 'it ran to its end')
        except engine.Stopped:
            took = time.perf_counter() - clock
            clock = time.perf_counter()
            while (idle := busy(m)) >= .1 and time.perf_counter() - clock < 5: pass   # its threads wait actively for a moment
            ok(took < 2 and working > .5 and idle < .1, 'an answer can be stopped, and the engine stops working on it', f'{took:.2f} s; processor time per second before {working:.2f}, after {idle:.2f}, measured until {time.perf_counter() - clock:.1f} s after the stop')
        ok(ask(m, measure.PROMPTS['short'])[-1].tokens > 10, 'and answers the next question')
        print(f'  info  most memory in use: {most(m)[0] / 2 ** 20:.0f} MB')
        net = subprocess.run([os.path.join(os.environ['SystemRoot'], 'System32', 'netstat.exe'), '-ano', '-p', 'TCP'], capture_output=True, text=True).stdout.splitlines()
        doors = sorted({l.split()[1] for l in net if l.split()[-1:] == [str(m.server.pid)] and l.split()[2] == '0.0.0.0:0'})
        ok(doors == [f'127.0.0.1:{m.port}'], 'it listens on this PC only', doors)
        key, m.key = m.key, 'x'
        ok('refused' in (r := refusal(lambda: ask(m, 'hello'))), 'and answers nobody without the key', r)
        m.key, server = key, m.server
    ok(server.poll() is not None, 'closing the model ends the engine')
    m = engine.Model(folder, model)
    threading.Timer(.15, m.close).start()
    try: m.start(); ok(False, 'loading can be stopped', 'it was ready before')
    except engine.Stopped: ok(m.server is None or m.server.poll() is not None, 'loading can be stopped')
    half = work / 'half.gguf'
    with open(model, 'rb') as f: half.write_bytes(f.read(50_000_000))
    ok('could not load' in (r := refusal(engine.Model(folder, half).__enter__)) and str(work) not in r, 'half a model file is explained', r)
    r = refusal((m := Short(folder, model)).__enter__)
    ok('not enough free memory' in r and m.server.poll() is not None, 'too little memory while loading is explained, and the engine has ended', r)
    held(folder, model)
    for m in json.loads((HERE / 'engines.json').read_text('utf-8'))['candidates']:
        family(folder, work / m['file'], work, m['name'])
        left(folder, work / m['file'], work)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    what, folder, more = sys.argv[1], pathlib.Path(sys.argv[2]).resolve(), pathlib.Path(sys.argv[3]).resolve()
    if what == 'hold':
        sys.stdin.readline()
        with engine.Model(folder, more) as m: print(m.server.pid, flush=True); time.sleep(120)
    elif what == 'commands': commands(folder, more)
    else:
        main(folder, more)
        print('the engine: ' + (f'{bad} point(s) failed' if bad else 'all points passed'))
        sys.exit(bool(bad))
