"""Games on Windows, the part of the service: the lines that go to the host and come from it, and how they travel. REAL: the contract, gamewire.py, and in one class the whole service as a program of its own.
SIMULATED: the host, which is a few lines here. Where Windows is not there, its memory functions are made up too. The C# is only read here, for names and numbers; tests/host/Game.cs runs it."""
import ctypes, json, os, pathlib, re, struct, subprocess, sys, tempfile, threading, time, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'service'))
import contract, gamewin, gamewire, ocr

CASES, GAME = json.loads((ROOT / 'contracts' / 'cases.json').read_text('utf-8'))['game'], contract.RULES['game']
CODE = {f.name: f.read_text('utf-8') for f in sorted((ROOT / 'host').glob('Game*.cs'))}
BOUND = dict(window=66, pid=4242, started=1_700_000_000_000_001)
NOTHING = dict(keys=[], left=[], stuck=[], asked_ns=1, done_ns=2)


def outcome(check, *a):
    try: check(*a)
    except contract.Fault as e: return e.code
    return 'ok'


def wait(what, most=5):
    end = time.monotonic() + most
    while time.monotonic() < end:
        if v := what(): return v
        time.sleep(.002)
    raise AssertionError('not in time')


class Lines(unittest.TestCase):
    def test_the_rules_are_those_of_the_file_that_both_systems_share(self):
        self.assertEqual((GAME['requests'], GAME['answers'], GAME['events'], GAME['window'], GAME['line']), (gamewire.FORMS, gamewire.ANSWERS, gamewire.EVENTS, gamewire.WINDOW, gamewire.LINE))
        self.assertEqual((GAME['keys'], GAME['buttons'], GAME['why']), (list(gamewire.KEYS), list(gamewire.BUTTONS), list(gamewire.WHY)))
        self.assertEqual({k: tuple(map(set, v)) for k, v in GAME['needs'].items()}, gamewire.NEEDS)
        self.assertEqual(GAME['ask_bytes'], gamewire.WIDEST)
        self.assertLess(GAME['said_bytes'], min(gamewire.ANSWER, contract.LIMITS['line_bytes']))   # with what stands around it
        self.assertEqual({f for x in contract.RULES['steps'].values() for f in x.values()} - set(contract.TYPES), set())

    def test_the_shared_cases(self):
        for c in CASES:
            with self.subTest(c['name']): self.assertEqual(outcome(dict(ask=contract.game_ask, said=contract.game_said)[c['way']], c['line'].encode()), c['expect'])
        self.assertGreater(min(sum(c['way'] == way and (c['expect'] == 'ok') == ok for c in CASES) for way in ('ask', 'said') for ok in (True, False)), 6)

    def test_every_form_takes_what_fits_and_nothing_else(self):
        """One example of each request, answer and event, and then the same without a field, with one more, and with a value of another kind."""
        good = {'i': lambda r: int(r[1]), 'n': lambda r: float(r[1]), 't': lambda r: 'a', 'any': lambda r: 'a\n', 'w': lambda r: r[1].split('|')[0], 'K': lambda r: ['w'], 'N': lambda r: ['another key', 'mouse_left'], 'W': lambda r: [r[1].split('|')[-1]], 'R': lambda r: [[0, 0, 1, 1]],
                'L': lambda r: ['de'], 'b': lambda r: False, 'box': lambda r: [0, 0, 1, 1], 'png': lambda r: 'iVBORw0KGgoA', 'near': lambda r: -.05, 'windows': lambda r: [], 'lines': lambda r: []}
        made = lambda form: {k: good[rule.split(' ')[0]](rule.split(' ')) for k, rule in form.items()}
        encode = lambda x: json.dumps(x).encode()
        forms = [('answer', dict(id=1), form, contract.game_said) for form in GAME['answers'].values()] + [('event', dict(event=n), form, contract.game_said) for n, form in GAME['events'].items()]
        forms += [('request', dict(id=1, op=n), form, contract.game_ask) for n, form in GAME['requests'].items() if n != 'act']
        for kind, head, form, check in forms:
            with self.subTest(kind=kind, head=head, form=list(form)):
                x = made(form)
                self.assertEqual(outcome(check, encode(head | x)), 'ok')
                self.assertEqual(outcome(check, encode(head | x | dict(more=1))), 'field')
                for k, rule in form.items():
                    self.assertEqual(outcome(check, encode(head | x | {k: {}})), 'field', k)
                    # Without a needed field, an answer must also not turn into another form.
                    if not rule.endswith('?') and len(form) > 1: self.assertEqual(outcome(check, encode({a: b for a, b in (head | x).items() if a != k})), 'field', k)
        for kind, (must, may) in GAME['needs'].items():
            given = dict(key='w', ms=5, dx=1, dy=1, x=.5, y=.5); head = dict(id=1, op='act', lease='a', revision=0, seq=1, basis=1, basis_ns=1, kind=kind)
            for have in (must, may): self.assertEqual(outcome(contract.game_ask, encode(head | {k: given[k] for k in have})), 'ok', kind)
            for k in must: self.assertEqual(outcome(contract.game_ask, encode(head | {a: given[a] for a in must if a != k})), 'field', (kind, k))
            for k in set(given) - set(may): self.assertEqual(outcome(contract.game_ask, encode(head | {a: given[a] for a in (*must, k)})), 'field', (kind, k))

    def test_the_longest_lines(self):
        long = lambda n: b'{"id":1,"op":"revoke","why":"' + b'a' * (n - 31) + b'"}'
        self.assertEqual([outcome(contract.game_ask, long(n)) for n in (GAME['ask_bytes'], GAME['ask_bytes'] + 1)], ['field', 'too_large'])
        picture = lambda n: json.dumps(dict(id=1, png='iVBORw0KGgo' + 'A' * (n - 11), w=1, h=1, seq=1, captured_ns=1)).encode()
        self.assertEqual([outcome(contract.game_said, picture(n)) for n in (999_900, 1_000_000)], ['ok', 'too_large'])
        line = contract.line(type='request', id=1, body=dict(action='gameSaid', link=1, line=picture(999_900).decode()))   # the longest one still fits into a line of the host, with every quotation mark written as two signs
        self.assertLess(len(line), contract.LIMITS['line_bytes']); self.assertEqual(outcome(contract.request, line, 0), 'ok')

    def test_a_step_for_the_host(self):
        beat = json.dumps(dict(id=1, op='beat'))
        for x in (dict(gameOpen=dict(link=1)), dict(gameClose=dict(link=1)), dict(gameStep=dict(link=1, line=beat))): self.assertEqual(outcome(contract.step, x), 'ok')
        for x in (dict(gameOpen=dict(link=-1)), dict(gameOpen={}), dict(gameOpen=dict(link=1, line=beat)), dict(gameStep=dict(link=1)), dict(gameStep=dict(link=1, line='{"id":1,"op":"x"}')), dict(notice='x'), dict(gameOpen=1)): self.assertEqual(outcome(contract.step, x), 'field')


class Host:
    """A made-up host: answers what it is told to, and keeps every step."""
    def __init__(self):
        self.door, self.steps, self.asked, self.answers, self.quiet = gamewin.Door(), [], [], {}, set()
        self.door.say = self.take

    def take(self, page):
        page = json.loads(json.dumps(page)); (name, x), = page.items(); self.steps.append((name, x['link']))
        if name != 'gameStep': return
        q = json.loads(x['line']); self.asked.append(q)
        if q['op'] in self.quiet: return
        now = time.perf_counter_ns()
        v = dict(beat=dict(now_ns=now), lease=dict(ok=True, since_ns=now, held=[]), bind=dict(ok=True, bounds=[0, 0, 640, 360], front=True), revoke=dict(NOTHING, why='revoke', over=True, lease='a'), neutral=NOTHING, windows=dict(windows=[])) | self.answers
        self.tell(dict(v[q['op']], id=q['id']), x['link'])

    def tell(self, line, link=None): self.door.heard(contract.body(dict(action='gameSaid', link=link or self.door.number, line=json.dumps(line)), sent=True))


class Link(unittest.TestCase):
    def setUp(self):
        self.host, self.events = Host(), []
        self.w = gamewin.wire(self.host.door, self.events.append); self.addCleanup(self.w.close)

    def test_questions_answers_and_events(self):
        self.assertEqual(self.w.bind(**BOUND)['bounds'], [0, 0, 640, 360])
        self.assertEqual(self.host.steps, [('gameOpen', 1), ('gameStep', 1)])
        self.host.answers['bind'] = dict(refused='barred', last='runs as administrator')
        self.assertEqual(self.w.bind(**BOUND), dict(refused='barred', why=gamewire.WHY['barred'], last='runs as administrator'))
        self.host.tell(dict(event='taken', at=5, by='key', name='w'))
        self.assertEqual(wait(lambda: self.events), [dict(event='taken', at=5, by='key', name='w')])
        with self.assertRaises(ValueError): self.w.ask('windows', all=1)
        self.w.close(); self.assertEqual(self.host.steps[-1], ('gameClose', 1))
        with self.assertRaises(gamewire.Lost): self.w.neutral()   # a new link would hold nothing
        with self.assertRaises(gamewire.Unsent): self.w.windows()   # closed is closed; whoever wants to go on takes a new one
        self.w = gamewin.wire(self.host.door, self.events.append); self.addCleanup(self.w.close); self.w.windows(); self.assertEqual(self.host.steps[-2:], [('gameOpen', 2), ('gameStep', 2)])
        self.w.restart(); self.w.windows(); self.assertEqual(self.host.steps[-3:], [('gameClose', 2), ('gameOpen', 3), ('gameStep', 3)]); self.assertEqual(len(self.events), 1)

    def test_signs_of_life_only_while_a_lease_runs(self):
        beats = lambda: sum(q['op'] == 'beat' for q in self.host.asked)
        self.w.bind(**BOUND); time.sleep(.3); self.assertEqual(beats(), 0)
        self.w.lease('a', 't', 1, ['w'], until_ns=self.w.now() + 10 ** 10); wait(lambda: beats() > 2)
        self.host.tell(dict(NOTHING, event='released', why='taken', over=True, lease='a')); wait(lambda: not self.w.live)
        time.sleep(.2); n = beats(); time.sleep(.4); self.assertEqual(beats(), n)

    def test_no_answer_ends_the_link(self):
        """Who does not answer may be holding a key."""
        self.w.bind(**BOUND); self.w.lease('a', 't', 1, ['w'], until_ns=self.w.now() + 10 ** 10); self.host.quiet.add('act')
        with self.assertRaises(gamewire.Lost): self.w.act('a', 1, 1, 1, 'down', 'w')
        self.assertEqual(self.host.steps[-1], ('gameClose', 1))

    def test_one_link_at_a_time(self):
        self.w.windows(); other = gamewin.wire(self.host.door, lambda e: None); self.addCleanup(other.close); other.windows()
        wait(lambda: not self.w.alive()); self.host.tell(dict(event='stop', at=1), 1); time.sleep(.05); self.assertEqual(self.events, [dict(event='lost')])   # that it is over, and nothing of what came for it later
        self.w.close(); self.assertNotIn(('gameClose', 2), self.host.steps); self.assertTrue(other.alive())

    def test_the_host_is_gone(self):
        self.w.windows(); self.host.door.over(); wait(lambda: not self.w.alive()); self.assertEqual(wait(lambda: self.events), [dict(event='lost')])
        with self.assertRaises(gamewire.Lost): self.w.windows()

    def test_only_a_handle_is_a_ring(self):
        self.w.windows(); link = self.host.door.link
        for name in ('handle', 'handle:0', 'handle:-1', 'handle:12x', 'handle:12\n', r'Global\DENBOX', 'handle:' + '9' * 20):
            with self.assertRaises(ValueError): link.ring(dict(ring=name, slots=4, slot=64))


class Pictures(unittest.TestCase):
    def test_the_memory_is_only_read_and_given_back(self):
        size = 4 * 64; memory = ctypes.create_string_buffer(size); calls = []
        class Call:
            def __init__(self, name, gives): self.name, self.gives = name, gives
            def __call__(self, *a): calls.append((self.name, *a)); return self.gives
        class Kernel: MapViewOfFile, UnmapViewOfFile, CloseHandle = Call('map', ctypes.addressof(memory)), Call('unmap', 1), Call('close', 1)
        ring = gamewin.look_into(77, size, Kernel); self.assertEqual(calls, [('map', 77, 4, 0, 0, size), ('close', 77)])
        memory[64:128] = gamewire.SLOT.pack(b'DBXG', 1, 9, 5, 6, 1, 1, 0); self.assertEqual(gamewire.SLOT.unpack_from(ring, 64)[2], 9)
        view = memoryview(ring); del ring; self.assertEqual(len(calls), 2)   # still looked at
        del view; self.assertEqual(calls[2:], [('unmap', ctypes.addressof(memory))])
        Kernel.MapViewOfFile = Call('map', None); calls.clear()
        with self.assertRaises(OSError): gamewin.look_into(78, size, Kernel)
        self.assertEqual(calls[-1], ('close', 78))

    @unittest.skipUnless(sys.platform == 'win32', 'the memory of Windows')
    def test_with_the_memory_of_windows(self):
        k = ctypes.WinDLL('kernel32', use_last_error=True); k.CreateFileMappingW.restype = k.GetCurrentProcess.restype = ctypes.c_void_p
        k.CreateFileMappingW.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_wchar_p]
        k.DuplicateHandle.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p), ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
        full = k.CreateFileMappingW(ctypes.c_void_p(-1), None, 4, 0, 256, None); mine = k.GetCurrentProcess(); less = ctypes.c_void_p()
        self.assertTrue(k.DuplicateHandle(mine, full, mine, ctypes.byref(less), 4, 0, 0))
        k.MapViewOfFile.restype, k.MapViewOfFile.argtypes = ctypes.c_void_p, [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_size_t]
        self.assertFalse(k.MapViewOfFile(less.value, 2, 0, 0, 256))   # not to write
        at = k.MapViewOfFile(full, 6, 0, 0, 256); ctypes.memmove(at + 64, b'DBXG', 4)
        ring = gamewin.look_into(less.value, 256); self.assertEqual(bytes(ring[64:68]), b'DBXG')


START = """import faulthandler, runpy, sys
print('python', file=sys.stderr, flush=True); faulthandler.dump_traceback_later(110, file=sys.stderr)   # where each thread stands, if it is not over by then
sys.argv = sys.argv[1:]; runpy.run_path(sys.argv[0], run_name='__main__')
"""
STORE = """import faulthandler, runpy, sys, threading, time
import gc, gamewin, gamewire
def play():
    say = lambda *a: print(*a, file=sys.stderr, flush=True)
    door, = [o for o in gc.get_objects() if type(o) is gamewin.Door]
    w = gamewin.wire(door, lambda e: say('event', e['event']))
    say('bind', w.bind(window=66, pid=4242, started=5).get('ok'))
    say('lease', w.lease('a', 't', 1, ['w'], until_ns=w.now() + 10 ** 10).get('ok'))
    try:
        while True: time.sleep(.01); w.neutral()
    except gamewire.Lost: say('lost')
def opened():
    store, name = runpy.run_path(%r)['opened']()
    real = store.manage
    def manage(x):
        if x['action'] != 'find': return real(x)
        faulthandler.dump_traceback_later(20, file=sys.stderr); threading.Thread(target=play).start()
        time.sleep(1.5); print('chat', file=sys.stderr, flush=True); return real(dict(x, action='load'))
    store.manage = manage
    return store, name
"""


class Program(unittest.TestCase):
    def test_a_game_waits_for_no_chat(self):
        """The real service: while a request of the page takes its time, lines about a game go both ways, whole. When the input ends, the link does."""
        with tempfile.TemporaryDirectory(prefix='denbox tést ') as folder:
            store = pathlib.Path(folder) / 'store.py'; store.write_text(STORE % str(ROOT / 'upstream' / 'store.py'), encoding='utf-8')
            with subprocess.Popen([sys.executable, '-I', '-B', '-X', 'utf8', '-c', START, str(ROOT / 'service' / 'denbox_service.py'), str(store)], cwd=folder, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=dict(os.environ, DENBOX_NO_NET='1')) as p:
                guard = threading.Timer(120, p.kill); guard.start(); told, seen, n, lock = [], [], [1], threading.Lock()
                threading.Thread(target=lambda: [told.append((time.monotonic(), l.decode().split())) for l in p.stderr], daemon=True).start()
                def send(**body):
                    with lock: n[0] += 1; p.stdin.write(contract.line(type='request', id=n[0], body=body) + b'\n'); p.stdin.flush()
                try:
                    send(action='find', term='x'); asks = 0
                    for raw in p.stdout:
                        x = contract.answer(raw); seen.append(x)
                        if x['type'] == 'ready': guard.cancel(); guard = threading.Timer(25, p.kill); guard.start()   # a new history is written step by step, and each step waits for the disk: on a busy one that was seen to take more than 20 seconds
                        if x['type'] == 'step' and 'gameStep' in x['pages'][0]:
                            step = x['pages'][0]['gameStep']; q = contract.game_ask(step['line'].encode()); asks += 1
                            v = dict(bind=dict(ok=True, bounds=[0, 0, 9, 9], front=True), lease=dict(ok=True, since_ns=1, held=[]), beat=dict(now_ns=1), neutral=NOTHING).get(q['op'])
                            send(action='gameSaid', link=step['link'], line=json.dumps(dict(v, id=q['id'])))
                            if asks == 5: send(action='gameSaid', link=step['link'], line=json.dumps(dict(event='resized', at=1, w=5, h=5)))
                        if x['type'] == 'reply' and x['id'] == 2: break
                    else: time.sleep(.2); self.fail('no answer to the request of the page, after %d questions of the game; the last was %s\n%s' % (asks, seen and str(seen[-1])[:300], '\n'.join(' '.join(w) for _, w in told[-120:])))
                    rest = p.stdin.close(); wait(lambda: any(w == ['lost'] for _, w in told)); [contract.answer(l) for l in p.stdout]; p.wait(15)
                finally: guard.cancel()
        words = [w for _, w in told]; self.assertEqual(p.returncode, 0, words)
        for w in (['bind', 'True'], ['lease', 'True'], ['event', 'resized'], ['lost']): self.assertIn(w, words)
        self.assertLess(words.index(['event', 'resized']), words.index(['chat'])); self.assertGreater(asks, 20)
        self.assertEqual([x for x in seen if x['type'] == 'fault'], []); self.assertEqual(rest, None)


class Reading(unittest.TestCase):
    """The C# is not run here. Read are only names and numbers that have to be the same at both ends, and names that .NET Framework 4.8 does not have."""
    # The places on a US keyboard, set 1, from Microsoft's table of scan codes ("Keyboard Input Overview"). 128 more: with E0 before it.
    PLACES = dict({c: 0x02 + i for i, c in enumerate('1234567890')}, **{c: 0x10 + i for i, c in enumerate('qwertyuiop')}, **{c: 0x1E + i for i, c in enumerate('asdfghjkl')}, **{c: 0x2C + i for i, c in enumerate('zxcvbnm')}, **{'f%d' % n: 0x3A + n for n in range(1, 11)},
                  pad_7=0x47, pad_8=0x48, pad_9=0x49, pad_4=0x4B, pad_5=0x4C, pad_6=0x4D, pad_1=0x4F, pad_2=0x50, pad_3=0x51, pad_0=0x52, up=0xC8, down=0xD0, left=0xCB, right=0xCD, space=0x39, escape=1, tab=0x0F, backspace=0x0E, shift=0x2A, right_shift=0x36, ctrl=0x1D, right_ctrl=0x9D,
                  alt=0x38, right_alt=0xB8, comma=0x33, period=0x34, slash=0x35, semicolon=0x27, quote=0x28, minus=0x0C, equals=0x0D, left_bracket=0x1A, right_bracket=0x1B, backslash=0x2B, grave=0x29, mouse_left=256, mouse_right=257, mouse_middle=258, **{'return': 0x1C})

    def test_the_table_of_keys(self):
        text = CODE['GameKeys.cs']; value = {k: int(v, 0) for k, v in re.findall(r'\b(\w+) = (0x[0-9A-F]+|\d+)\b', text)}
        got = {n: eval(e, {}, value) for n, e in re.findall(r'\["(\w+)"\] = ([\w |+]+?)(?=,| *\n)', text)}
        rows = re.search(r'new\[\] \{ (\("1234567890".*?)\ }\)', text)[1]
        for row, first in re.findall(r'\("(\w+)", (0x\w+)\)', rows): got.update({c: int(first, 16) + i for i, c in enumerate(row)})
        for first, code in re.findall(r'\((\d), (0x\w+)\)', text): got.update({'pad_%d' % (int(first) + i): int(code, 16) + i for i in range(3)})
        got.update({'f%d' % n: value['F1'] + n - 1 for n in range(1, 11)}); self.assertIn('d["f" + n] = F1 + n - 1', text); got['pad_0'] = int(re.search(r'd\["pad_0"\] = (0x\w+)', text)[1], 16)
        self.assertEqual(got, self.PLACES); self.assertEqual(set(got), {*gamewire.KEYS, *gamewire.BUTTONS}); self.assertEqual(len(set(got.values())), len(got))

    def test_the_words_of_a_refusal(self):
        text = '\n'.join(CODE.values())
        used = {w for a in re.findall(r'\b(?:No|no)\(((?:"\w+"|[\w.]+|[ ?:])+)', text.replace('op is "look" or "ocr"', 'op').replace('op == "watch"', 'op')) for w in re.findall(r'"(\w+)"', a)} | set(re.findall(r'\["refused"\] = "(\w+)"', text)) | {w for a in re.findall(r'return ([^;\n]*);', CODE['GameWindow.cs']) for w in re.findall(r'"(gone|locked|front|outside|covered|unbound|capture|\w+ure)"', a)}
        self.assertGreater(len(used), 25); self.assertLessEqual(used, {*gamewire.WHY, 'administrator'})
        self.assertLessEqual(set(re.findall(r'\["event"\] = "(\w+)"', text)), set(gamewire.EVENTS)); self.assertLessEqual(set(gamewire.EVENTS) - {'released'}, set(re.findall(r'\["event"\] = "(\w+)"', text)))

    def test_one_slot_of_pictures(self):
        text = CODE['GameEyes.cs']; put = {int(at): what for at, what in re.findall(r'Marshal\.WriteInt(?:32|64)\(at, (\d+), ([^;]+)\);', text)}
        self.assertEqual(put, {8: 'seq', 0: '0x47584244', 4: '1', 16: 'captured', 24: 'now', 32: 'was.W', 36: 'was.H', 40: 'flags'}); self.assertEqual(struct.pack('<I', 0x47584244), b'DBXG')
        self.assertEqual([gamewire.SLOT.unpack(bytes(i // 4 if i % 4 == 0 else 0 for i in range(64)))[k] for k in (1, 2, 3, 4, 5, 6, 7)], [1, 2 + (3 << 32), 4 + (5 << 32), 6 + (7 << 32), 8, 9, 10])
        self.assertIn('Slots = 4, Black = 1, Same = 2, Resized = 4', text); self.assertEqual((gamewire.BLACK, gamewire.SAME, gamewire.RESIZED), (1, 2, 4))

    def test_the_interfaces_for_text_are_those_that_already_work(self):
        """service/ocr.py calls the same parts of Windows, and Windows itself is asked for them there."""
        faces = {n: (i, dict(m.split('=') for m in methods.split())) for n, i, methods in re.findall(r'\["([\w.]+)"\] = \("([0-9a-f-]{36})", "([^"]*)"\)', CODE['GameCapture.cs'])}
        same = {n: v for n, v in faces.items() if n.split('.')[-1] in ocr.FACES}; self.assertEqual({n.split('.')[-1] for n in same}, {'IAsyncInfo', 'IOcrEngineStatics', 'IOcrEngine', 'IOcrResult', 'IOcrLine'})
        for n, (i, methods) in same.items():
            theirs, places = ocr.FACES[n.split('.')[-1]]; self.assertIn(theirs, ('', i)); self.assertEqual({k: int(v) for k, v in methods.items() if k in places}, {k: v for k, v in places.items() if k in methods}, n)
        for face in set(re.findall(r'"((?:Windows\.|ID3D|IDXGI|IDirect)[\w.]+)"', CODE['GameCapture.cs'])): self.assertTrue(face in faces or not face.split('.')[-1].startswith('I'), face)

    @unittest.skipUnless(sys.platform == 'win32', 'asks Windows itself')
    def test_the_numbers_are_those_of_windows(self):
        """Windows' own description names every interface that the host calls, its identifier, and each method at its place. Those of Direct3D and the two that .NET shows in its own way have none there."""
        faces = {n: (i, m) for n, i, m in re.findall(r'\["([\w.]+)"\] = \("([0-9a-f-]{36})", "([^"]*)"\)', CODE['GameCapture.cs']) if n.startswith('Windows.') and not n.endswith(('Interop', '.IClosable'))}
        said = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File', str(ROOT / 'tests' / 'places.ps1'), *faces], capture_output=True, text=True, timeout=120)
        rows = {r[0]: r[1:] for l in said.stdout.splitlines() if len(r := [x.strip() for x in l.split('|')]) == 3}; self.assertEqual(rows.keys(), faces.keys(), said.stdout + said.stderr)
        for name, (iid, methods) in faces.items():
            guid, there = rows[name]
            with self.subTest(name, windows=there or 'does not describe it'):
                self.assertEqual(guid.lower(), iid)
                for m in methods.split(): what, place = m.split('='); self.assertEqual(dict(enumerate(there.split(), 6)).get(int(place)), what)

    def test_nothing_that_the_net_framework_lacks(self):
        lacks = r'Math\.Clamp|Environment\.(?:ProcessId|TickCount64|ProcessPath)|Convert\.(?:To|From)HexString|Random\.Shared|Array\.Fill|ThrowIf|ReadExactly|\.(?:TryAdd|GetValueOrDefault|EnsureCapacity|MinBy|MaxBy|DistinctBy|Chunk|TakeLast|SkipLast|Order|OrderDescending|WaitForExitAsync|TryPop|TryPeek|Clear\(\) =>)\(|' \
                r'OperatingSystem\.|Stopwatch\.GetElapsedTime|NativeLibrary|LibraryImport|MathF|HashCode|\binit;|\brequired\b|\brecord\b|\bunsafe\b|\bfixed\b|stackalloc|\bnint\.(?:Zero|Parse)|PipeReader|Path\.(?:Join|GetRelativePath)|File\.\w+Async|Marshal\.GetLastPInvokeError|Interlocked\.(?:Or|And)|ArgumentNullException\.Throw|' \
                r'\.(?:Contains|IndexOf|StartsWith|EndsWith|Split)\(\'|RandomNumberGenerator\.(?:Fill|GetInt32|GetBytes)|GC\.(?:AllocateUninit|KeepAliveUntil)|DllImportSearch'
        for name, text in CODE.items():
            code = re.sub(r'//.*', '', text)
            with self.subTest(name): self.assertEqual([m for m in re.findall(lacks, code) if m not in (".Split('",) ], [])

    def test_only_the_ways_that_are_promised(self):
        """No memory of a game, nothing put into it, no other rights, no driver, and no window that is brought to the front. The only message to it is a key that goes down or comes up."""
        text = '\n'.join(re.sub(r'//.*', '', t) for t in CODE.values())
        for name in ('ReadProcessMemory', 'WriteProcessMemory', 'VirtualAllocEx', 'CreateRemoteThread', 'QueueUserAPC', 'NtQuery', 'SendMessage', 'SetForegroundWindow', 'AttachThreadInput', 'BlockInput', 'keybd_event', 'mouse_event', 'runas', 'uiAccess', 'DebugActiveProcess',
                     'SetWindowPos', 'ClipCursor', 'SetCursorPos', 'LoadLibrary', 'System.Net', 'Socket', 'AutomationElement', 'DeviceIoControl', 'SetWindowDisplayAffinity'): self.assertNotIn(name, text)
        self.assertEqual(re.findall(r'.*PostMessage.*', text), [   # its number is 0x100, 0x101, 0x104 or 0x105, and it goes to the approved window or a part of it
            '    return PostMessageW(it, (uint)((alt ? 0x104 : 0x100) + (down ? 0 : 1)), new IntPtr(GameKeys.Meaning(place, layout)), new IntPtr(GameKeys.About(place, down)));   ',
            '  [DllImport("user32.dll")] static extern bool PostMessageW(IntPtr window, uint message, IntPtr first, IntPtr second);'])
        self.assertEqual(re.findall(r'.*\bShared\b.*', CODE['GamePlay.cs']), ['  internal static bool Shared;', '    if (!alone && !Shared) return new() { ["refused"] = "barred", ["last"] = "keys for all programs are switched off" };'])   # off, and nothing in the app switches it on
        self.assertNotRegex(''.join(t for n, t in CODE.items() if n != 'GamePlay.cs'), r'GamePlay\.Shared')
        self.assertEqual(re.findall(r'= SetWindowsHookExW\((\d+), \w+, me, 0\)', text), ['13', '14'])   # both run in this process, and in no other
        self.assertEqual(set(re.findall(r'OpenProcess\((0x\w+),', text)), {'0x1000', '0x101000'})   # what a process is called and when it began, and that it ended


if __name__ == '__main__': unittest.main()
