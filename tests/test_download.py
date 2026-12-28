"""service/download.py through the real loop of the service, with a made-up Hugging Face and a stand-in for the model. No test goes online."""
import collections, contextlib, errno, hashlib, io, json, os, pathlib, re, shutil, sqlite3, threading, time, unittest, unittest.mock, urllib.error

import test_answers, test_backends
from test_answers import StandIn
from test_servers import Keys
import backends, backup, download, engine, guard, hardware, hub, online, places, servers

DATA = test_backends.GGUF + bytes(range(256)) * 4000   # about 1 MB
KEY, FILE, PART = (f(backends.MODELS[0]) for f in (download.key, download.file, download.part))
NAME = backends.MODELS[0]['name']   # test_backends has put another one there
Disk = collections.namedtuple('Disk', 'total used free')


class Reply:
    """One answer of the site. `breaks`: the connection ends after so many bytes; `gate`: no more bytes come until it is set."""
    def __init__(self, data, start=None, total=None, breaks=None, gate=None):
        self.data, self.at, self.breaks, self.gate, self.status = data[start or 0:], 0, breaks, gate, 200 if start is None else 206
        self.headers = {'Content-Length': str(len(self.data))} | ({'Content-Range': f'bytes {start}-{len(data) - 1}/{total or len(data)}'} if start is not None else {})
    def __enter__(self): return self
    def __exit__(self, *_): pass
    def read1(self, n):
        if self.gate and self.at: self.gate.wait(10)
        end = min(self.at + min(n, 100_000), len(self.data))
        if self.breaks is not None and end > self.breaks: raise ConnectionResetError()
        piece, self.at = self.data[self.at:end], end
        return piece


class Site(unittest.TestCase):
    """The service with the made-up site. test_late.py uses it, too."""
    setUp0, like_windows, patch = (getattr(test_backends.Backends, n) for n in ('setUp', 'like_windows', 'patch'))
    until = test_answers.Answers.until

    def setUp(self):
        self.setUp0()
        StandIn.asked, StandIn.open, StandIn.loads = [], 0, 0
        self.patch(hub, barred=lambda: False)
        whole = hashlib.sha256(DATA).hexdigest()
        self.patch(backends, MODELS=[backends.MODELS[0] | dict(name=NAME, size=len(DATA), sha256=whole)]); self.patch(download, WAIT=.01, AWAKE=.1, AGAIN=.05)
        self.patch(guard, Model=StandIn, take_back=lambda: None, here=lambda: 'this PC', APP=self.home / 'app')
        self.free, self.costs = 100 << 30, False
        self.patch(download.shutil, disk_usage=lambda path: Disk(1 << 40, 0, self.free))
        self.patch(hardware, memory=lambda: dict(total=16 << 30, free=8 << 30, commit_free=8 << 30), metered=lambda: self.costs,
                   look=lambda **_: dict(processor=dict(cores=8, features=['AVX2']), memory=hardware.memory(), disk=dict(total=1 << 40, free=self.free), graphics=[]))
        @contextlib.contextmanager
        def still(path):
            with open(path, 'rb') as f: yield f
        self.patch(places, still=still)
        self.asked, self.answers = [], []
        def opened(request, timeout):
            self.assertEqual(request.full_url, 'https://huggingface.co/Qwen/Qwen3-0.6B-GGUF/resolve/23749fefcc72300e3a2ad315e1317431b06b590a/Qwen3-0.6B-Q8_0.gguf')
            r = dict(request.header_items()); start = r.get('Range')
            self.assertLessEqual({k.lower() for k in r}, {'user-agent', 'range'})
            self.asked.append(int(re.fullmatch(r'bytes=(\d+)-', start)[1]) if start else None)
            v = self.answers.pop(0)(self.asked[-1]) if self.answers else Reply(DATA, self.asked[-1])
            if isinstance(v, Exception): raise v
            return v
        self.patch(download.opener, open=opened)

    def talk(self):
        t = test_answers.Talk(); self.addCleanup(lambda: t.out.closed or t.end())
        self.room = t.do(action='load')[0]['current']
        return t

    def models(self, t, op, **more):
        said = t.do(action='models', id=9, op=op, **more)
        v = (said[0] if said else t.until(lambda p: 'dev' in p))['dev']   # what waits for the model comes later
        return v.get('error') or v['ok']
    def press(self, t, **more): return self.models(t, 'download', repo='Qwen/Qwen3-0.6B-GGUF', **more)
    def comes(self, t, state): return t.until(lambda p: p.get('modelProgress', {}).get('state') == state)['modelProgress']
    def held(self, press):
        """Presses, and the site sends the rest only when the press is answered."""
        gate = threading.Event(); self.addCleanup(gate.set); self.answers.append(lambda s: Reply(DATA, s, gate=gate))
        try: return press()
        finally: gate.set()
    def noted(self): return json.loads((self.home / 'download.json').read_text())
    def part(self): return self.home / PART
    def gone(self): self.until(lambda: not self.part().exists())   # after Cancel the page hears it at once, and the thread of the download takes the file away a moment later


class Download(Site):
    def test_a_network_that_is_down_is_not_the_disk(self):
        """Windows says some drops of a connection as a plain OSError, at the start of a request or in its middle. It goes on by itself."""
        class Cut(Reply):
            def read1(self, n):
                if self.at: raise OSError(errno.ENETDOWN, 'the network is down')
                return super().read1(n)
        self.answers = [lambda s: OSError(errno.ENETUNREACH, 'unreachable'), lambda s: Cut(DATA, s), lambda s: urllib.error.HTTPError('x', 429, 'x', {}, None)]
        t = self.talk(); self.press(t); said = []
        def ready(p):
            said.extend([p['modelProgress']['lost']] if p.get('modelProgress', {}).get('lost') else [])
            return p.get('modelProgress', {}).get('state') == 'READY'
        t.until(ready)
        self.assertEqual((self.asked, (self.home / FILE).read_bytes()), ([None, None, 100_000, 100_000], DATA))
        self.assertEqual(sorted({str(s) for s in said}), ['Hugging Face is busy at the moment.', 'True'])   # no connection, then a busy site; never a word about the disk

    def test_the_site_says_how_long_to_wait(self):
        busy = lambda after: urllib.error.HTTPError('x', 429, 'x', {'Retry-After': after}, None)
        for after, wait, said in (('30', 30, False), ('600', 600, True), ('99999999', 3600, True), ('Wed, 21 Oct 2026 07:28:00 GMT', 0, False), ('-5', 0, False), ('', 0, False)):
            with self.subTest(after), unittest.mock.patch.object(download.opener, 'open', side_effect=busy(after)), self.assertRaises(download.Lost) as e: download.Download(None, None).take('https://huggingface.co/x', 0, threading.Event(), [])
            self.assertEqual((e.exception.wait, 'left alone' in str(e.exception)), (wait, said))
        self.answers = [lambda s: busy('2')]; waits = []
        class Stop(threading.Event):
            def wait(self, seconds=None): waits.append(seconds); return super().wait(0)
        with unittest.mock.patch.object(download.threading, 'Event', Stop): t = self.talk(); self.press(t); self.comes(t, 'READY')
        self.assertGreaterEqual(max(w or 0 for w in waits), 2)

    def test_what_is_in_the_way_of_the_test_is_not_held_against_the_model(self):
        """A part of the app or of Windows that is missing says nothing about the model: it is not marked, no smaller one is offered for it, and it can be tried again."""
        for why in (guard.NOT_MADE, engine.MISSING):
            with self.subTest(why):
                def cannot(model): raise engine.EngineError(why)
                with unittest.mock.patch.object(StandIn, '__enter__', cannot):
                    again = (self.home / FILE).exists()
                    t = self.talk()
                    if not again: self.press(t)   # the model that is here is tried again by the start itself
                    said = self.comes(t, 'INSTALLED'); self.assertEqual((said['broken'], said['message']), (True, why))
                    v = self.models(t, 'list'); self.assertEqual((v['first']['state'], v['first']['broken'], v['first']['error']), ('INSTALLED', True, why)); self.assertNotIn('bad', self.noted()); t.end()
        t = self.talk(); self.comes(t, 'READY'); self.assertFalse((self.home / 'download.json').exists())   # tried again at the next start

    def test_one_press_and_then_it_answers(self):
        t = self.talk(); v = self.models(t, 'list')
        self.assertEqual((v['first'], v['installed'], v['downloads'], v['paused'], self.asked), (None, [], [], [], []))   # nothing before the press
        v = self.held(lambda: self.press(t)); self.assertIsInstance(v, dict, v); self.assertEqual((v['key'], v['size'], v['first']['state']), (KEY, len(DATA), 'DOWNLOADING'))
        for state in ('DOWNLOADING', 'VERIFYING', 'LOADING', 'READY'): self.comes(t, state)
        v = self.models(t, 'list'); self.assertEqual((v['first'], v['trouble'], v['active']['key'], v['active']['state'], len(v['installed'])), (None, '', KEY, 'READY', 1))
        self.assertFalse((self.home / 'download.json').exists()); self.assertEqual((self.home / FILE).read_bytes(), DATA)
        t.do(action='ask', q='hello', room=self.room, files=[]); self.assertIn('You said hello', t.done()[2])
        self.assertEqual(StandIn.loads, 1)   # the model of the test answer stays for the first question
        self.assertEqual(self.asked, [None])

    def test_the_connection_is_lost(self):
        self.answers = [lambda s: Reply(DATA, s, breaks=300_000), lambda s: urllib.error.URLError('gone'), lambda s: urllib.error.HTTPError('x', 503, 'x', {}, None), lambda s: Reply(DATA[:500_000], s, total=len(DATA)), lambda s: Reply(DATA)]
        t = self.talk(); self.press(t)
        self.assertTrue(self.comes(t, 'DOWNLOADING')['total']); lost = t.until(lambda p: p.get('modelProgress', {}).get('lost'))['modelProgress']
        self.assertEqual((lost['done'], lost['total']), (300_000, len(DATA)))
        self.comes(t, 'READY'); self.assertEqual(self.asked, [None, 300_000, 300_000, 300_000, 500_000])   # the last answer began at the first byte again
        self.assertEqual((self.home / FILE).read_bytes(), DATA)

    def test_pause_go_on_and_cancel(self):
        gate = threading.Event(); self.addCleanup(gate.set)
        self.answers = [lambda s: Reply(DATA, s, gate=gate)]
        t = self.talk(); self.press(t); self.comes(t, 'DOWNLOADING')
        self.assertIn('already on its way', self.press(t))
        self.models(t, 'pause', key=KEY); self.comes(t, 'PAUSED'); gate.set(); v = self.comes(t, 'PAUSED'); self.assertEqual((v['done'], v['total']), (self.part().stat().st_size, len(DATA))); self.assertLess(v['done'], v['total'])
        v = self.models(t, 'list'); self.assertEqual((v['first']['state'], len(v['paused']), self.noted()['held']), ('PAUSED', 1, True)); had = self.part().stat().st_size; self.assertGreater(had, 0)
        t.end(); t = self.talk()   # it stays paused after a new start
        self.assertEqual((self.models(t, 'list')['first']['state'], len(self.asked)), ('PAUSED', 1))
        gate2 = threading.Event(); self.addCleanup(gate2.set); self.answers = [lambda s: Reply(DATA, s, gate=gate2)]
        self.models(t, 'resume', key=KEY); self.comes(t, 'DOWNLOADING'); self.assertEqual(self.asked[-1], had)
        said = []; new = lambda p: 'modelProgress' in p and (said.append(p['modelProgress']['state']) or said.count('CANCELED') == 2)
        self.models(t, 'cancel', key=KEY); self.comes(t, 'CANCELED'); said.append('CANCELED'); self.models(t, 'pause', key=KEY); self.assertEqual(self.noted()['state'], 'CANCELED', 'Cancel is final'); gate2.set(); t.until(new); self.assertEqual(said, ['CANCELED'] * 2)   # at once, also while the site says nothing, and then nothing else
        v = self.models(t, 'list'); self.assertEqual((v['first'], v['paused'], self.part().exists(), self.noted()['state']), (None, [], False, 'CANCELED'))
        self.assertIn('nothing to go on', self.models(t, 'resume', key=KEY))

    def test_it_goes_on_after_a_restart(self):
        gate = threading.Event(); self.addCleanup(gate.set)
        self.answers = [lambda s: Reply(DATA, s, gate=gate)]
        t = self.talk(); self.press(t); self.comes(t, 'DOWNLOADING'); t.end(); gate.set()
        self.assertEqual(self.noted()['state'], 'DOWNLOADING'); had = self.part().stat().st_size
        t = self.talk(); self.comes(t, 'READY'); self.assertGreaterEqual(self.asked[-1], had)

    def test_every_byte_is_checked(self):
        for wrong in (DATA[:-1] + b'x', DATA + b'x', DATA[:-1]):
            with self.subTest(len(wrong)):
                self.answers = [lambda s: Reply(wrong)]
                t = self.talk(); self.press(t); said = self.comes(t, 'FAILED')['message']
                self.assertIn(said, (download.DAMAGED, download.CHANGED)); self.assertFalse((self.home / FILE).exists()); self.assertIsNone(self.models(t, 'list')['active'])
                self.models(t, 'discard', key=KEY); t.end()
        self.answers = [lambda s: Reply(DATA, s, breaks=300_000), lambda s: Reply(DATA, s, total=len(DATA) + 5)]
        t = self.talk(); self.press(t); self.assertEqual(self.comes(t, 'FAILED')['message'], download.CHANGED)
        self.assertEqual(self.held(lambda: self.models(t, 'resume', key=KEY))['first']['state'], 'DOWNLOADING'); self.comes(t, 'READY')

    def test_the_disk(self):
        self.free = 2 << 30; t = self.talk()
        self.assertIn('Not enough free disk space', self.press(t)); self.assertEqual(self.asked, []); self.assertFalse((self.home / 'download.json').exists())
        self.free = 100 << 30
        def full(s): self.free = 100; return Reply(DATA, s)
        self.answers = [full]; self.press(t); self.assertEqual(self.comes(t, 'FAILED')['message'], download.FULL)

    def test_what_is_offered(self):
        t = self.talk(); v = self.models(t, 'list'); o = v['easy']
        self.assertEqual((v['bare'], o['repo'], o['about'], o['short'], o['doubt'], self.asked), (True, backends.MODELS[0]['repo'], len(DATA), 0, '', []))
        v = self.models(t, 'firstrun'); self.assertEqual([(p['id'], len(p['options'])) for p in v['purposes']], [('everyday', 1), ('documents', 1), ('coding', 1), ('own', 0)]); self.assertIn('16 GB of memory', v['purposes'][0]['options'][0]['memory'])
        self.free = 1 << 30; self.assertIn('does not fit on the disk', self.models(t, 'list')['easy']['doubt'])
        large = backends.MODELS[0] | dict(name='Large', repo='Qwen/Large', say='Large one', size=len(DATA) * 2)
        with unittest.mock.patch.object(backends, 'MODELS', [backends.MODELS[0], large]):
            o = self.models(t, 'list')['easy']; self.assertEqual((o['repo'], o['soon'], o['larger']), (backends.MODELS[0]['repo'], True, dict(say='Large one', about=large['size'])))   # this one, or the larger one when there is room for it by then
            with unittest.mock.patch.object(hardware, 'memory', lambda: dict(total=8 << 30, free=1 << 20, commit_free=1 << 20)): o = self.models(t, 'list')['easy']; self.assertEqual((o['soon'], o['larger']), (False, None))   # nor is there enough memory
        self.free = 100 << 30
        with unittest.mock.patch.object(hardware, 'memory', lambda: dict(total=8 << 30, free=1 << 20, commit_free=1 << 20)): self.assertIn('close other programs', self.models(t, 'list')['easy']['doubt'])
        with unittest.mock.patch.object(download, 'HELLO', [dict(role='user', content='silent')]):
            self.press(t); self.comes(t, 'FAILED'); v = self.models(t, 'list'); self.assertEqual((v['easy'], v['auto']['why']), (None, 'have')); self.assertIn('did not pass', self.models(t, 'firstrun')['purposes'][0]['options'][0]['doubt'])
        self.models(t, 'check', key=KEY); self.comes(t, 'READY'); v = self.models(t, 'list'); self.assertEqual((v['easy'], v['bare']), (None, False))

    def test_a_connection_that_costs(self):
        self.costs = True; t = self.talk()
        self.assertIn('metered', self.press(t)); self.assertEqual(self.asked, [])   # a press in the catalogue, which has not said it before
        self.assertEqual(self.held(lambda: self.press(t))['first']['state'], 'DOWNLOADING'); self.comes(t, 'READY')   # the second press is the yes
        self.models(t, 'remove', key=KEY); t.end(); t = self.talk(); self.assertEqual(self.models(t, 'list')['dear'], download.DEAR)
        self.assertEqual(self.held(lambda: self.press(t, first=True))['first']['state'], 'DOWNLOADING'); self.comes(t, 'READY')   # beside this button the page has said it, so one press is enough
        self.models(t, 'remove', key=KEY); self.costs = False
        t.end(); t = self.talk()
        def lost(s): self.costs = True; return Reply(DATA, s, breaks=300_000)   # another network, for example a phone
        self.answers = [lost]; self.press(t); self.assertEqual(self.comes(t, 'PAUSED')['dear'], download.DEAR); n = len(self.asked)
        v = self.models(t, 'list')['first']; self.assertEqual((v['state'], v['dear'], v['done']), ('PAUSED', download.DEAR, 300_000)); self.assertIn('Another AI model' if v['key'] != KEY else 'already on its way', self.press(t))
        t.end(); t = self.talk(); self.comes(t, 'PAUSED'); self.assertEqual(len(self.asked), n)   # it still waits after a new start
        self.costs = False; self.comes(t, 'READY'); self.assertEqual(self.asked[-1], 300_000)   # and goes on by itself over another network
        self.models(t, 'remove', key=KEY); self.answers = [lost]; self.press(t); self.comes(t, 'PAUSED')
        self.models(t, 'resume', key=KEY); self.comes(t, 'READY')   # or when the person wants it all the same
        self.models(t, 'remove', key=KEY); self.costs = False; self.answers = [lost]; self.press(t); self.comes(t, 'PAUSED'); self.models(t, 'cancel', key=KEY); self.comes(t, 'CANCELED'); self.gone()

    def test_a_yes_on_a_free_network_is_none_for_the_phone(self):
        def lost(s): self.costs = True; return Reply(DATA, s, breaks=300_000)
        self.costs = True; t = self.talk(); self.assertIn('metered', self.press(t))   # warned, so the person changes the network, as it says there, and presses
        self.costs = False; self.answers = [lost]; self.press(t); self.assertEqual(self.comes(t, 'PAUSED')['dear'], download.DEAR); self.assertFalse(self.noted().get('paid')); n = len(self.asked)
        t.end(); t = self.talk(); self.comes(t, 'PAUSED'); self.assertEqual(len(self.asked), n)
        self.models(t, 'resume', key=KEY); self.comes(t, 'READY')   # this press is one

    def test_a_site_that_cannot_be_confirmed(self):
        """The way back is a press, because no waiting helps. It is never called a lost connection."""
        for words in (online.UNSURE, online.PROXY):
            with self.subTest(words):
                self.answers = [lambda s: Reply(DATA, s, breaks=300_000), lambda s: online.Refused(words)]
                t = self.talk(); self.press(t); v = self.comes(t, 'FAILED'); self.assertEqual((v['message'], v.get('lost')), (words, None))
                self.assertEqual(self.part().stat().st_size, 300_000); n = len(self.asked); time.sleep(.2); self.assertEqual(len(self.asked), n)
                self.models(t, 'resume', key=KEY); self.comes(t, 'READY'); self.assertEqual(self.asked[-1], 300_000); self.models(t, 'remove', key=KEY); t.end()

    def test_a_question_begins_it_and_is_answered(self):
        gate = threading.Event(); self.addCleanup(gate.set); self.answers = [lambda s: Reply(DATA, s, gate=gate)]
        t = self.talk(); self.assertEqual(self.models(t, 'list')['auto'], dict(why='', lost=False, busy=False, error='')); self.assertEqual(self.asked, [])
        v = t.waits('hello', self.room); self.assertEqual((v['first']['state'], v['first']['because'], v['short'][NAME]), ('DOWNLOADING', 'chosen for 16 GB of memory, 8 processor cores and 100 GB of free storage', 'Qwen3 0.6B')); self.comes(t, 'DOWNLOADING')
        t.do(action='load'); self.assertIn('already on its way', self.press(t)); self.assertEqual(len(self.asked), 1)   # one download
        gate.set(); self.comes(t, 'READY'); self.assertEqual(t.done()[1:3], ['hello', 'You said hello. And more.'])   # without a press
        self.assertEqual([m[-1]['content'] for m in StandIn.asked], [download.HELLO[0]['content'], 'hello'])

    def test_it_goes_on_with_the_question_after_a_restart(self):
        gate = threading.Event(); self.addCleanup(gate.set); self.answers = [lambda s: Reply(DATA, s, gate=gate)]
        t = self.talk(); t.waits('hello', self.room); self.comes(t, 'DOWNLOADING'); t.end(); gate.set()
        t = self.talk(); self.assertEqual(t.done()[1:3], ['hello', 'You said hello. And more.'])

    def test_a_temporary_chat_begins_nothing(self):
        t = self.talk(); room = t.do(action='new', temp=True)[0]['current']; page = t.do(action='ask', q='keep me', room=room, files=[])[0]
        self.assertIn('starts no download', page['notice']); self.assertEqual((page['keep'], self.asked, self.models(t, 'list')['first']), ('keep me', [], None))

    def test_a_question_brings_nothing_back(self):
        """After Cancel, Pause and deleting only a press begins it, also after a new start."""
        gate = threading.Event(); self.addCleanup(gate.set); self.answers = [lambda s: Reply(DATA, s, gate=gate)] * 2
        t = self.talk(); t.waits('hello', self.room); self.comes(t, 'DOWNLOADING'); self.models(t, 'pause', key=KEY); gate.set(); self.comes(t, 'PAUSED')
        def still(state, why):
            t.do(action='unwait', room=self.room); v = t.waits('hello', self.room); self.assertEqual(((v['first'] or {}).get('state'), v['auto']['why'], len(self.asked)), (state, why, 1))
        for again in range(2): still('PAUSED', ''); t.end(); t = self.talk()
        self.models(t, 'cancel', key=KEY)
        for again in range(2): still(None, 'off'); self.gone(); t.end(); t = self.talk()
        self.press(t); self.assertEqual(t.done()[2], 'You said hello. And more.'); n = len(self.asked)
        self.models(t, 'remove', key=KEY); self.assertEqual((t.waits('again', self.room)['auto']['why'], len(self.asked)), ('deleted', n))
        t.do(action='unwait', room=self.room); (self.home / 'download.json').unlink(); (self.home / backends.ACTIVE).unlink(); t.end(); t = self.talk()
        self.costs = True; self.assertEqual(t.waits('and then', self.room)['auto']['why'], 'dear'); v = self.models(t, 'autooff'); self.assertEqual(v['auto']['why'], 'off'); self.costs = False   # Cancel before anything has begun
        t.do(action='load'); self.assertEqual(len(self.asked), n)

    def test_a_question_and_a_connection_that_costs(self):
        self.costs = True; t = self.talk(); v = t.waits('hello', self.room); self.assertEqual((v['auto']['why'], v['dear'], v['first'], self.asked), ('dear', download.DEAR, None, []))
        t.do(action='load'); self.assertEqual(self.asked, [])
        self.costs = False; self.assertEqual(t.done()[2], 'You said hello. And more.')   # over another network it begins by itself

    def test_a_question_without_a_connection(self):
        self.costs = None   # unknown is treated as Microsoft advises: like a connection without a limit
        def back(s): self.costs = True; return urllib.error.URLError('gone')   # what comes back is a phone
        self.answers = [lambda s: urllib.error.URLError('gone'), back]
        t = self.talk(); t.waits('hello', self.room); self.assertTrue(t.until(lambda p: p.get('modelProgress', {}).get('lost')))
        self.comes(t, 'PAUSED'); self.assertEqual(len(self.asked), 2); self.costs = False; self.assertEqual(t.done()[2], 'You said hello. And more.')

    def test_a_question_and_a_chosen_model(self):
        """A model that was chosen and is gone or damaged is named, never replaced."""
        for raw in (json.dumps(dict(runtime='llama-cpu', path=str(self.home / 'gone.gguf'))), '{'):
            (self.home / 'active-model.json').write_text(raw); t = self.talk()
            v = t.waits('hello', self.room); self.assertIn('Choose a model again', v['trouble']); self.assertEqual((v['auto']['why'], self.asked, (self.home / 'download.json').exists()), ('away', [], False)); t.do(action='unwait', room=self.room); t.end()

    def test_a_question_and_another_program_that_does_not_answer(self):
        """Ollama is chosen and is not running. That is no reason to download anything."""
        keys = Keys(); self.patch(servers, keys=lambda: keys)
        at = 'http://127.0.0.1:9'; servers.shared()['_keep'](dict(ollama=dict(address=at, confirmed=False))); backends.write(dict(runtime='ollama', model='made-up:1b', address=at))
        t = self.talk(); t.do(action='ask', q='hello', room=self.room, files=[]); self.assertIn('Ollama', t.done()[2])
        (self.home / 'servers.json').unlink(); v = t.waits('and now', self.room); self.assertIn('not connected to Ollama any more', v['trouble'])   # and when it is not even connected any more
        self.assertEqual((v['auto']['why'], self.asked, (self.home / 'download.json').exists(), json.loads((self.home / backends.ACTIVE).read_text())['runtime']), ('away', [], False, 'ollama'))
        servers.shared()['_keep'](dict(ollama=dict(address=at, confirmed=False))); why = t.do(action='load')[-1]['waits']['why']; self.assertIn('does not run inside DENBOX AI', why)   # by itself nothing goes there

    def test_the_switch_of_the_checks(self):
        """With DENBOX_NO_NET nothing goes online: not by a message, not by a press, and not what was begun before."""
        t = self.talk(); (self.home / 'download.json').write_text(json.dumps(dict(key=KEY, state='DOWNLOADING'))); t.end()
        self.patch(hub, barred=lambda: True); t = self.talk(); self.assertIn('switched off', self.comes(t, 'FAILED')['message'])
        self.assertIn('switched off', self.models(t, 'resume', key=KEY)); self.models(t, 'discard', key=KEY); self.assertIn('switched off', self.press(t)); (self.home / 'download.json').unlink()
        v = t.waits('hello', self.room); self.assertIn('switched off', v['auto']['error']); self.assertEqual((v['auto']['why'], self.asked, os.listdir('models')), ('error', [], []))

    def test_a_question_and_a_full_disk(self):
        self.free = 5 << 30; t = self.talk(); v = t.waits('hello', self.room); self.assertEqual((v['auto']['why'], v['easy']['short'], v['easy']['careful'], self.asked), ('room', 0, download.CAREFUL, []))   # a press may do more
        self.free = 1 << 30; v = self.models(t, 'list'); self.assertEqual((v['auto']['why'], v['easy']['soon'], v['easy']['larger']), ('room', True, None)); self.assertIn('does not fit', v['easy']['doubt'])   # the page says that it comes by itself
        self.free = 100 << 30; self.assertEqual(t.done()[2], 'You said hello. And more.')   # somebody made room

    def test_no_memory_for_the_test_answer(self):
        now = dict(total=16 << 30, free=8 << 30, commit_free=8 << 30); self.patch(hardware, memory=lambda: dict(now)); t = self.talk()
        def small(s): now['free'] = 1 << 20; return Reply(DATA, s)
        self.answers = [small]; t.waits('hello', self.room); v = self.comes(t, 'INSTALLED'); self.assertTrue(v['tight']); self.assertIn('of free memory', v['message']); self.assertNotIn('Close', v['message'])
        v = self.models(t, 'list')['first']; self.assertEqual((v['state'], v['goes'], StandIn.asked), ('INSTALLED', True, []))
        now['free'] = 8 << 30; self.comes(t, 'READY'); self.assertEqual(t.done()[2], 'You said hello. And more.')

    def test_a_smaller_one_after_a_failed_test(self):
        small, large = backends.MODELS[0], backends.MODELS[0] | dict(name='Large', repo='Qwen/Large-GGUF', say='Large', size=len(DATA) + 7, sha256=hashlib.sha256(DATA + b'1234567').hexdigest())
        self.patch(backends, MODELS=[small, large]); self.answers = []; (self.home / 'models').mkdir(); (self.home / download.file(large)).write_bytes(DATA + b'1234567')
        said = lambda word: self.patch(download, HELLO=[dict(role='user', content=word)])
        said('silent'); t = self.talk(); v = self.models(t, 'check', key=download.key(large)); self.comes(t, 'FAILED')
        v = self.models(t, 'list'); self.assertEqual((v['first']['key'], v['first']['state'], v['easy']['say'], v['easy']['smaller'], v['auto']['why']), (download.key(large), 'FAILED', small['say'], True, 'have'))
        said('hello'); self.press(t, first=True); self.comes(t, 'READY')
        v = self.models(t, 'list'); self.assertEqual((v['active']['key'], [(m['key'], m['state']) for m in v['installed']]), (KEY, [(KEY, 'READY'), (download.key(large), 'FAILED')])); self.assertEqual(self.noted(), dict(bad=[download.key(large)]))
        options = self.models(t, 'firstrun')['purposes'][0]['options']; self.assertEqual([(o['say'], bool(o['doubt'])) for o in options], [(small['say'], False), ('Large', True)])
        self.models(t, 'check', key=download.key(large)); self.comes(t, 'READY'); self.assertFalse((self.home / 'download.json').exists())   # it works after all
        self.assertEqual(self.models(t, 'use', key=download.key(large))['active']['key'], download.key(large))
        v = self.models(t, 'remove', key=KEY); self.assertEqual((v['active']['key'], len(v['installed'])), (download.key(large), 1))   # only the one that was named

    def test_a_failed_test_answer(self):
        self.patch(download, HELLO=[dict(role='user', content='silent')]); t = self.talk(); self.press(t)
        self.assertIn('no usable answer', self.comes(t, 'FAILED')['message'])
        v = self.models(t, 'list'); self.assertEqual((v['active'], v['first']['state'], bool(v['first']['installed']), StandIn.open), (None, 'FAILED', True, 0))
        download.HELLO[0]['content'] = 'hello'; self.models(t, 'check', key=KEY); self.comes(t, 'READY'); self.assertEqual(len(self.asked), 1)   # no new download

    def test_the_note_while_another_reads_it(self):
        """Windows puts no file in the place of one that is open, and the note is read while the download writes it. It is tried again."""
        real, met = os.replace, set()
        def held(new, there):
            if str(there) == str(download.RECORD) and new not in met: met.add(new); raise PermissionError(13, 'Access is denied', there)
            real(new, there)
        with unittest.mock.patch.object(os, 'replace', held):
            t = self.talk(); self.press(t)
            end = t.until(lambda p: p.get('modelProgress', {}).get('state') in ('READY', 'FAILED'))['modelProgress']
        self.assertEqual((end['state'], bool(met)), ('READY', True), end.get('message'))

    def here(self, **more):
        """The model is on this PC, and its test answer is still to come."""
        (self.home / 'models').mkdir(); (self.home / FILE).write_bytes(DATA)
        (self.home / 'download.json').write_text(json.dumps(dict(key=KEY, state='INSTALLED', cut=0, **more)))

    def test_the_chats_open_while_the_model_cannot_be_read(self):
        """Another program holds its file, say. The model is looked at again after a while."""
        self.here(error='There was no memory for it.'); usual, bad = places.usual, [1]
        def held(path):
            if bad: raise backends.EngineError('This file could not be opened.')
            return usual(path)
        with contextlib.redirect_stderr(io.StringIO()), unittest.mock.patch.object(places, 'usual', held):
            t = test_answers.Talk(); self.addCleanup(lambda: t.out.closed or t.end())
            for _ in range(2): self.assertIn('rooms', t.do(action='load')[0])
            bad.clear(); self.comes(t, 'READY')

    def test_a_full_disk_at_the_test_answer(self):
        """The chats open, and the test answer is not taken for one that is still being made: it is tried again, and the buttons work."""
        self.here(); real, bad = os.replace, [1]
        def full(new, there):
            if bad and str(there) == str(download.RECORD): raise OSError(errno.ENOSPC, 'No space left on device')
            real(new, there)
        with contextlib.redirect_stderr(io.StringIO()), unittest.mock.patch.object(os, 'replace', full), unittest.mock.patch.object(download, 'AGAIN', 60):
            t = test_answers.Talk(); self.addCleanup(lambda: t.out.closed or t.end())
            first = t.do(action='load'); bad.clear()
            self.assertIsInstance(self.models(t, 'check', key=KEY), dict); self.comes(t, 'READY')
            self.assertIn('rooms', first[0])

    def test_a_full_disk_is_told_and_the_test_answer_comes_later(self):
        self.here(); real, bad = os.replace, [1]
        def full(new, there):
            if bad and str(there) == str(download.RECORD): raise OSError(errno.ENOSPC, 'No space left on device')
            real(new, there)
        with contextlib.redirect_stderr(io.StringIO()), unittest.mock.patch.object(os, 'replace', full):
            t = self.talk(); self.assertEqual(self.comes(t, 'INSTALLED')['message'], download.UNNOTED); bad.clear(); self.comes(t, 'READY')

    def test_the_chats_open_when_what_was_typed_cannot_be_saved(self):
        t = self.talk(); db = sqlite3.connect('history.db'); self.addCleanup(db.close)
        db.execute("create trigger no before update of draft on rooms begin select raise(abort,'database or disk is full'); end"); db.commit()
        with contextlib.redirect_stderr(io.StringIO()):
            t.do(action='typing', id=self.room, text='just typed'); said = t.do(action='load')
        self.assertEqual([r[10] for r in said[0].get('rooms', [])], ['just typed']); self.assertTrue(any('notice' in p for p in said[1:]))
        db.execute('drop trigger no'); db.commit(); db.close(); t.end()

    def test_sleep_and_a_start_that_ended_twice(self):
        self.patch(download, HELLO=[dict(role='user', content='endless')]); t = self.talk(); self.press(t); self.comes(t, 'LOADING')
        self.until(lambda: StandIn.asked); self.assertEqual(self.noted()['cut'], 1)
        t.do(action='sleep'); self.assertEqual(StandIn.open, 0); download.HELLO[0]['content'] = 'hello'; self.comes(t, 'READY')   # by itself, after waking
        self.models(t, 'remove', key=KEY); t.end()
        (self.home / FILE).write_bytes(DATA); n = StandIn.loads
        for cut, goes in ((2, False), (1, True)):
            (self.home / 'download.json').write_text(json.dumps(dict(key=KEY, state='INSTALLED', cut=cut)))
            t = self.talk(); self.assertEqual(self.models(t, 'list')['first']['state'], 'LOADING' if goes else 'INSTALLED')
            if goes: self.comes(t, 'READY')
            t.end(); self.assertEqual(StandIn.loads - n, int(goes))

    def test_removing_as_the_download_ends(self):
        """The file is here and its test answer is not asked for yet: the first thread is still busy, and the button was pressed before."""
        t = self.talk(); real, seen = download.Download.act, []
        def act(fetch, op, x):
            if op == 'remove' and not seen:
                fetch.thread.join(10); seen.append((fetch.running(), download.record()['state']))
            return real(fetch, op, x)
        with unittest.mock.patch.object(download.Download, 'act', act):
            self.held(lambda: self.press(t)); said = self.models(t, 'remove', key=KEY)
            self.assertEqual(seen, [(False, 'INSTALLED')]); self.assertIn('already on its way', said); self.comes(t, 'READY')
        self.assertTrue((self.home / FILE).exists()); self.assertEqual(download.failed(), [])
        self.assertIsNone(self.models(t, 'remove', key=KEY)['active']); self.assertFalse((self.home / FILE).exists())

    def test_a_press_while_the_file_is_deleted(self):
        t = self.talk(); self.press(t); self.comes(t, 'READY'); gate = threading.Event(); self.addCleanup(gate.set); real = StandIn.close
        def close(model): gate.wait(10); real(model)
        with unittest.mock.patch.object(StandIn, 'close', close):
            t.do(action='models', id=8, op='remove', key=KEY); said = self.press(t); gate.set()
            self.assertIn('still being deleted', said); t.until(lambda p: p.get('dev', {}).get('id') == 8)
        self.assertFalse((self.home / FILE).exists()); self.assertEqual(download.failed(), [])
        self.assertEqual(self.held(lambda: self.press(t))['first']['state'], 'DOWNLOADING'); self.comes(t, 'READY')

    def test_removing_a_file_that_is_held(self):
        """Windows does not delete a file that a virus scanner is still reading. A stand-in for that, because other systems do."""
        t = self.talk(); real, tries = os.remove, []
        def busy(times):
            def remove(path):
                if str(path).endswith('.gguf'):
                    tries.append(path)
                    if len(tries) <= times: raise PermissionError(13, 'in use')
                real(path)
            return unittest.mock.patch.object(os, 'remove', remove)
        for times, says in ((3, None), (99, 'Another program may have it open')):
            tries.clear(); self.press(t); self.comes(t, 'READY')
            with self.subTest(times), busy(times), unittest.mock.patch.object(places.time, 'sleep', lambda s: None): said = self.models(t, 'remove', key=KEY)
            self.assertEqual((self.home / FILE).exists(), bool(says))
            if says: self.assertIn(says, said)
            else: self.assertIsNone(said['active'])

    def test_removing(self):
        t = self.talk(); self.press(t); self.comes(t, 'READY')
        t.do(action='ask', q='endless', room=self.room, files=[]); self.assertIn('Wait until', self.models(t, 'remove', key=KEY)); t.do(action='stop'); t.done()
        v = self.models(t, 'remove', key=KEY); self.assertEqual((v['active'], v['installed'], v['first'], StandIn.open), (None, [], None, 0)); self.assertFalse((self.home / FILE).exists())
        self.assertEqual(self.held(lambda: self.press(t))['first']['state'], 'DOWNLOADING'); self.comes(t, 'READY')
        with unittest.mock.patch.object(backup, 'recycle', side_effect=lambda n: (shutil.rmtree(n) if os.path.isdir(n) else os.remove(n)) or True):
            group = next(g for g in t.do(action='removeInfo')[0]['removeInfo'] if g['group'] == 'models'); self.assertEqual((group['items'], group['bytes']), ([FILE], len(DATA)))
            t.do(action='removeConfirm', groups=['models']); t.do(action='load')
        v = self.models(t, 'list'); self.assertEqual((v['active'], v['installed'], StandIn.open), (None, [], 0)); self.assertEqual((v['trouble'], v['auto']['why']), ('', 'deleted'))
        self.press(t); self.comes(t, 'READY')   # one press is enough again

    def test_the_choice_is_closed_before_it_is_replaced(self):
        """Windows refuses to replace a file that is still open, and the choice of a model that is gone would stay. Elsewhere only the order can be seen."""
        backends.write(dict(runtime='llama-cpu', path=os.path.abspath(download.file(backends.MODELS[0])))); read, real = [], open
        def kept(*a, **more): read.append(real(*a, **more)); return read[-1]
        def replace(old, new): self.assertEqual([f.name for f in read if not f.closed], []); real_replace(old, new)
        real_replace = os.replace
        with unittest.mock.patch.object(download, 'open', kept, create=True), unittest.mock.patch.object(backends.os, 'replace', replace): download.deleted()
        self.assertEqual((len(read), json.loads((self.home / backends.ACTIVE).read_text())), (2, dict(runtime='none')))

    def test_an_own_file_stays_chosen(self):
        (self.home / 'mine.gguf').write_bytes(DATA); backends.write(dict(runtime='llama-cpu', path=str(self.home / 'mine.gguf')))
        t = self.talk(); self.press(t); self.comes(t, 'READY'); v = self.models(t, 'list')
        self.assertEqual((v['active']['key'], [m['key'] for m in v['installed']]), ('local:mine.gguf', ['local:mine.gguf', KEY]))
        self.assertEqual(self.models(t, 'use', key=KEY)['active']['key'], KEY)

    def test_a_model_in_another_program_stays_chosen(self):
        chosen = dict(runtime='ollama', model='made-up:1b', address='http://127.0.0.1:11434')
        servers.shared()['_keep'](dict(ollama=dict(address=chosen['address'], confirmed=False))); backends.write(chosen)
        t = self.talk(); self.press(t); self.comes(t, 'READY')
        self.assertEqual(json.loads((self.home / backends.ACTIVE).read_text()), chosen)
        v = self.models(t, 'list'); self.assertEqual((v['active']['key'], [m['key'] for m in v['installed']]), ('ollama:made-up:1b', [KEY]))
        self.assertEqual(self.models(t, 'use', key=KEY)['active']['key'], KEY)   # until the person changes it

    def test_what_is_not_taken(self):
        """What the page asks for must be this one model, a damaged note is no note, and only Hugging Face's own servers are followed."""
        t = self.talk()
        for x in (dict(repo='evil/x'), dict(repo='Qwen/Qwen3-0.6B-GGUF', commit='ab' * 20), dict(repo=['x']), dict()): self.assertIn('can download only', self.models(t, 'download', **x))
        for raw in ('{', '[]', '{"key": 5}', '[' * 100000, json.dumps(dict(key=KEY, state='ODD'))):
            (self.home / 'download.json').write_text(raw); self.assertIsNone(self.models(t, 'list')['first'])
        self.assertEqual(self.asked, [])
        go = lambda to: download.Follow().redirect_request(download.urllib.request.Request('https://huggingface.co/x', headers={'Range': 'bytes=5-'}), None, 302, '', {}, to)
        self.assertEqual(go('https://cas-bridge.xethub.hf.co/y?z=1').get_header('Range'), 'bytes=5-')
        for to in ('http://huggingface.co/x', 'https://example.com/x', 'https://nothf.co/x', 'https://hf.co.example.com/x', 'file:///x'):
            with self.subTest(to), self.assertRaisesRegex(download.Problem, 'another address'): go(to)


if __name__ == '__main__': unittest.main()
