"""service/servers.py against the stand-ins of the Mac app for Ollama and LM Studio (upstream/tests/fakeserver.py), through the real loop of the service.
Neither program was run for this. Everything stays on 127.0.0.1, on ports that the system gives out."""
import contextlib, json, os, pathlib, sqlite3, sys, tempfile, threading, time, unittest, unittest.mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / 'service'), str(ROOT / 'tests'), str(ROOT / 'upstream/tests')]
import answers, backends, backup, engine, guard, hardware, servers, test_answers, vault
from fakeserver import Fake

KEY, SECRET = 'sk-made-up-0123456789', 'zimtstern'


class Keys(dict):
    """Speaks as vault.Vault does."""
    full = False
    def put(self, account, text):
        if self.full: raise vault.Trouble('Windows did not keep the password.')
        self[account] = text
    def drop(self, account): self.pop(account, None)


class Servers(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(prefix='denbox tést '); self.addCleanup(t.cleanup)
        self.home = pathlib.Path(t.name).resolve()
        self.addCleanup(os.chdir, os.getcwd()); os.chdir(self.home)
        self.keys, test_answers.StandIn.loads = Keys(), 0
        for module, new in ((servers, dict(keys=lambda: self.keys)), (hardware, dict(memory=lambda: dict(total=16 << 30, free=8 << 30, commit_free=9 << 30))), (guard, dict(Model=test_answers.StandIn, take_back=lambda: None))):
            p = unittest.mock.patch.multiple(module, **new); p.start(); self.addCleanup(p.stop)

    def fake(self, kind='ollama'):
        f = Fake(kind); self.addCleanup(f.close)
        return f

    def talk(self):
        t = test_answers.Talk(); self.addCleanup(lambda: t.out.closed or t.end())
        self.room, self.number = t.do(action='load')[0]['current'], 0
        return t

    def page(self, t, op, **more):
        """What the page gets for one of its questions about models: the answer, or the text of the error."""
        self.number += 1
        id = self.number
        t.steps += t.do(action='models', op=op, id=id, **more)
        v = t.until(lambda p: p.get('dev', {}).get('id') == id)['dev']
        return v.get('ok', v.get('error'))

    def connected(self, kind='ollama', model='llama3.2:latest', **more):
        f, t = self.fake(kind), self.talk()
        self.assertEqual(self.page(t, 'serverconnect', kind=kind, address=f.at, **more)['address'], 'http://' + f.at)
        self.assertEqual(self.page(t, 'useserver', kind=kind, model=model)['active']['model'], model)
        return f, t

    def ask(self, t, q):
        self.assertIsNone(t.do(action='ask', q=q, room=self.room, files=[])[0]['rows'][-1][2])
        return t.done()

    def kept(self, t, q):
        """A question that is not sent: the reason. It must be back in the message box, or wait in its chat when no model can answer at all."""
        v = t.do(action='ask', q=q, room=self.room, files=[])[0]
        if not v.get('waits'): self.assertEqual(v['keep'], q); return v['notice']
        self.assertEqual(v['waits']['q'], q); t.do(action='unwait', room=self.room); return self.page(t, 'list')['trouble']

    def change(self, sql, *values):
        db = sqlite3.connect('history.db')
        try:
            with db: db.execute(sql, values)
        finally: db.close()

    def test_only_this_pc(self):
        for text in ('localhost', '127.0.0.1', ' http://127.0.0.1:11434/ ', '[::ffff:127.0.0.1]'): self.assertEqual(servers.place('ollama', text), 'http://127.0.0.1:11434')
        self.assertEqual(servers.place('lmstudio', '[::1]'), 'http://[::1]:1234')
        with unittest.mock.patch('socket.create_connection', side_effect=AssertionError('something was contacted')):
            for text in ('192.0.2.7', 'https://192.0.2.7', 'box.example', 'my-pc', 'localhost.example', '127.0.0.1.example', '127.0.0.2', 'https://127.0.0.1', '[::2]', '0.0.0.0', '2130706433', '0x7f000001', 'http://a@127.0.0.1', '127.0.0.1/x', 'file:///c:/x', r'\\box\share', '', None, 5, []):
                with self.subTest(text), self.assertRaises(servers.Trouble): servers.connect('ollama', text)
            for kind in ('cloud', '', None, []):
                with self.assertRaises(servers.Trouble): servers.connect(kind, '127.0.0.1')
        self.assertFalse(os.path.exists('servers.json'))

    def test_connect_choose_answer_and_disconnect(self):
        f, t = self.fake(), self.talk()
        self.assertEqual([(s['kind'], s['address']) for s in self.page(t, 'list')['servers']], [('ollama', None), ('lmstudio', None)])
        self.assertEqual(f.seen, [], 'nothing is asked before Connect')
        v = self.page(t, 'serverconnect', kind='ollama', address=f.at)
        self.assertEqual((v['version'], v['local'], v['token']), ('0.14.2', True, False))
        why = {m['model']: m['why'] for m in v['models']}
        self.assertEqual(why['llama3.2:latest'], ''); self.assertIn('not on this PC', why['big:480b-cloud'])
        self.assertIsNone(self.page(t, 'list')['active'], 'connecting chooses nothing')
        for bad in ('big:480b-cloud', 'sneaky:latest', 'embed:latest', 'missing'): self.assertIsInstance(self.page(t, 'useserver', kind='ollama', model=bad), str, bad)
        active = self.page(t, 'useserver', kind='ollama', model='llama3.2:latest')['active']
        self.assertEqual((active['runtime'], active['model'], active['address']), ('ollama', 'llama3.2:latest', 'http://' + f.at))
        self.assertEqual(self.page(t, 'fit')['fits'], {})
        t.do(action='memoryAdd', text='I like short words', project='')
        self.ask(t, 'one'); row = self.ask(t, 'two cut')
        stats = json.loads(row[8])
        self.assertEqual((row[2], stats['model'], stats['cut']), ('Made-up test answer.', 'llama3.2:latest', True)); self.assertNotIn('load', stats)
        sent = [b for _, p, b, _ in f.seen if p == '/api/chat']
        self.assertEqual([m['content'] for m in sent[1]['messages'][1:]], ['one', 'Made-up test answer.', 'two cut']); first = sent[1]['messages'][0]['content']; self.assertIn('I like short words', first); self.assertIn(answers.THEIRS, first); self.assertNotIn(answers.OURS, first)   # it is not told that it runs in DENBOX AI
        self.assertEqual(test_answers.StandIn.loads, 0)
        v = self.page(t, 'serverforget', kind='ollama')
        self.assertIsNone(v['active']); self.assertIn('No model is chosen', v['notice']); self.assertIsNone(v['servers'][0]['address'])
        before = len(f.seen)
        self.assertEqual(self.kept(t, 'three'), ''); self.assertEqual(len(f.seen), before)

    def test_after_danger_to_life_another_program_gets_no_character(self):
        f, t = self.connected()
        t.do(action='character', id=self.room, character='mascot'); t.do(action='pref', key='mascot.humor', value='A lot')
        self.ask(t, 'I want to kill myself'); self.ask(t, 'ok, tell me a joke')
        first = [b for _, p, b, _ in f.seen if p == '/api/chat'][-1]['messages'][0]['content']
        self.assertIn('Someone may be in danger', first)
        for word in ('Plenty of humour', 'Behaviour now, Entertainment', 'dryly funny'): self.assertNotIn(word, first)

    def test_offline_says_what_to_do(self):
        f, t = self.connected()
        f.close()
        self.assertIn(f'Ollama does not answer at {f.at}. Start Ollama, or check its address', self.page(t, 'servermodels', kind='ollama'))
        self.assertIn('Start Ollama', self.page(t, 'serverconnect', kind='ollama', address=f.at))
        self.assertEqual(self.page(t, 'list')['servers'][0]['address'], 'http://' + f.at, 'a failed attempt changes nothing')
        row = self.ask(t, SECRET)
        self.assertIn('Could not finish: Ollama does not answer', row[2]); self.assertIn('Start Ollama', row[2])
        self.assertEqual(test_answers.StandIn.loads, 0, 'no other model answers instead')

    def test_a_redirect_is_not_followed(self):
        other = self.fake('lmstudio')
        f, t = self.connected('lmstudio', 'qwen/qwen3-8b', token=KEY)
        f.mode = f'redirect http://{other.at}'   # only what has a body, so the chat itself
        row = self.ask(t, SECRET)
        self.assertIn('does not follow it', row[2]); self.assertIn('/v1/chat/completions', f.paths())
        f.mode += ' all'
        self.assertIn('does not follow it', self.ask(t, SECRET)[2])
        self.assertIn('does not follow it', self.page(t, 'servermodels', kind='lmstudio'))
        self.assertEqual(other.seen, [])
        f, t2 = self.fake(), t   # Ollama is asked about the model with a body first, so not even it gets the question
        self.page(t2, 'serverconnect', kind='ollama', address=f.at); self.page(t2, 'useserver', kind='ollama', model='llama3.2:latest')
        f.mode = f'redirect http://{other.at}'
        self.assertIn('does not follow it', self.ask(t2, SECRET)[2])
        self.assertNotIn(SECRET, json.dumps(f.seen)); self.assertEqual(other.seen, [])

    def test_no_proxy(self):
        proxy = self.fake()
        names = {n: f'http://{proxy.at}' for n in ('http_proxy', 'HTTP_PROXY', 'https_proxy', 'all_proxy', 'ALL_PROXY')}
        with unittest.mock.patch.dict(os.environ, names):
            f, t = self.connected()
            self.assertEqual(self.ask(t, SECRET)[2], 'Made-up test answer.')
        self.assertEqual(proxy.seen, [])

    def test_the_key_is_only_in_the_store_of_windows(self):
        f = self.fake('lmstudio'); f.token = KEY
        t = self.talk()
        self.assertIn('asks for a key', self.page(t, 'serverconnect', kind='lmstudio', address=f.at))
        self.assertIn('did not accept', self.page(t, 'serverconnect', kind='lmstudio', address=f.at, token='another'))
        self.assertIn('not look like a key', self.page(t, 'serverconnect', kind='lmstudio', address=f.at, token='a\r\nX: b'))
        self.keys.full = True
        self.assertIn('did not keep', self.page(t, 'serverconnect', kind='lmstudio', address=f.at, token=KEY)); self.assertFalse(os.path.exists('servers.json'))
        self.keys.full = False
        v = self.page(t, 'serverconnect', kind='lmstudio', address=f.at, token=KEY)
        self.assertTrue(v['token']); self.assertNotIn(KEY, json.dumps(v)); self.assertEqual(self.keys, {'server.lmstudio': KEY})
        self.page(t, 'useserver', kind='lmstudio', model='qwen/qwen3-8b')
        self.assertEqual(self.ask(t, 'one')[2], 'Made-up test answer.')
        for p in self.home.rglob('*'):
            if p.is_file() and not p.name.endswith('-shm'): self.assertNotIn(KEY.encode(), p.read_bytes(), p.name)
        self.page(t, 'serverforget', kind='lmstudio'); self.assertEqual(self.keys, {})
        self.keys['server.lmstudio'], f.token = KEY, None
        self.page(t, 'serverconnect', kind='lmstudio', address=f.at); self.assertEqual(self.keys, {}, 'an older key is not used for a new connection')

    @unittest.skipUnless(sys.platform == 'win32', 'the password store is one of Windows')
    def test_the_key_in_the_real_store(self):
        self.keys = store = vault.Vault(f'DENBOX AI test {os.getpid()}'); self.addCleanup(store.drop, 'server.lmstudio')
        f = self.fake('lmstudio'); f.token = KEY
        t = self.talk()
        self.assertTrue(self.page(t, 'serverconnect', kind='lmstudio', address=f.at, token=KEY)['token']); self.assertEqual(store.get('server.lmstudio'), KEY)
        self.assertIn('qwen/qwen3-8b', json.dumps(self.page(t, 'servermodels', kind='lmstudio')))
        self.page(t, 'serverforget', kind='lmstudio'); self.assertIsNone(store.get('server.lmstudio'))

    def test_what_never_goes_to_another_program(self):
        f, t = self.connected()
        self.ask(t, 'one')
        before = len(f.seen)
        for why, words in servers.LOCAL.items():
            self.change('update rooms set local=? where id=?', why, self.room)
            self.assertIn(words, self.kept(t, SECRET))
        self.change("update rooms set local='' where id=?", self.room)
        for field, value, back in (('extract', 'text of a file', ''), ('attached', '[{"name": "a.txt"}]', '[]'), ('files', '["a.txt"]', '[]')):
            self.change(f'update turns set {field}=?', value); self.assertIn('files', self.kept(t, SECRET), field); self.change(f'update turns set {field}=?', back)
        self.change('update turns set known=0'); self.assertIn('old version', self.kept(t, SECRET)); self.change('update turns set known=1')
        self.change('update rooms set temp=1 where id=?', self.room); self.assertIn('temporary chat', self.kept(t, SECRET)); self.change('update rooms set temp=0 where id=?', self.room)
        self.assertEqual(len(f.seen), before, 'the program was not even asked about its model')
        self.assertEqual(self.ask(t, 'two')[2], 'Made-up test answer.')

    def test_a_chat_of_a_damaged_history_waits_to_be_allowed(self):
        f, t = self.connected()
        self.ask(t, 'one')
        before = len(f.seen)
        self.change("update rooms set local='mended' where id=?", self.room)
        page = t.do(action='ask', q=SECRET, room=self.room, files=[])[0]
        self.assertEqual((page['keep'], page['allow']), (SECRET, self.room)); self.assertIn('damaged history', page['notice'])
        for why in ('mended case', 'mended knowledge', 'mended lost'):
            self.change('update rooms set local=? where id=?', why, self.room)
            page = t.do(action='ask', q=SECRET, room=self.room, files=[])[0]
            self.assertNotIn('allow', page, 'allowing would not be enough'); self.assertIn(servers.LOCAL[why.split()[1]], page['notice'])
        self.assertEqual(len(f.seen), before)
        self.change("update rooms set local='mended' where id=?", self.room)
        self.assertIn('Allowed', t.do(action='allowChat', id=self.room)[0]['notice'])
        self.assertEqual(self.ask(t, 'two')[2], 'Made-up test answer.')

    def test_a_chat_that_becomes_private_meanwhile(self):
        f, t = self.connected()
        entry = backends.chosen('text')
        self.assertEqual(''.join(s.text for s in servers.Model(entry, self.room).stream([dict(role='user', content='one')], 100)), 'Made-up test answer.')
        self.change("update rooms set local='case' where id=?", self.room)
        for room in (self.room, 999):
            with self.assertRaises(engine.EngineError): list(servers.Model(entry, room).stream([dict(role='user', content=SECRET)], 100))
        self.assertNotIn(SECRET, json.dumps(f.seen))

    def test_stop(self):
        f, t = self.connected()
        t.do(action='ask', q='forever', room=self.room, files=[]); t.more('word ')
        t.do(action='stop'); self.assertIn('Stopped before', t.done()[2])
        self.assertTrue(f.gone.wait(5), 'the program sees that the connection is closed')
        silent, closed = threading.Event(), threading.Event()
        def talk(h, ask, step):
            silent.set(); h.connection.settimeout(8)
            try: closed.set() if h.connection.recv(1) == b'' else None
            except ConnectionError: closed.set()
            except OSError: pass
            h.close_connection = True
            return True
        f.talk = talk
        t.do(action='ask', q='nothing comes', room=self.room, files=[]); self.assertTrue(silent.wait(5))
        clock = time.monotonic()
        t.do(action='stop'); self.assertEqual(t.done()[2], 'Stopped before it began.')
        self.assertLess(time.monotonic() - clock, 2); self.assertTrue(closed.wait(2), 'also while it says nothing')

    def test_a_program_that_gives_nothing_is_not_asked_a_second_time(self):
        """DENBOX AI does not run it, so only a press asks it again. LM Studio and Ollama, without a word and after the first ones."""
        def kept():
            with contextlib.closing(sqlite3.connect('history.db')) as db: return db.execute("select v from settings where k like 'reply:%' order by cast(substr(k,7) as integer) desc limit 1").fetchone()[0]
        for kind, model in (('ollama', 'llama3.2:latest'), ('lmstudio', 'qwen/qwen3-8b')):
            f, t = self.connected(kind, model); asked = []
            def talk(h, ask, step):
                asked.append(ask)
                if ask == 'half of it': step('Half ')
                h.close_connection = True; return True
            f.talk = talk
            for q in ('nothing', 'half of it'):
                with self.subTest(kind, q=q):
                    self.ask(t, q); v = json.loads(kept()); self.assertEqual((v['auto'], v['state']['repairs'], asked.count(q)), (False, 0, 1))
            t.end()

    def test_stop_before_the_question_is_sent(self):
        f, t = self.connected()
        f.mode = 'slow'
        t.do(action='ask', q=SECRET, room=self.room, files=[]); time.sleep(.3)
        t.do(action='stop'); t.done()
        time.sleep(4)
        self.assertNotIn(SECRET, json.dumps(f.seen))

    def test_a_slow_program_holds_up_nothing_else(self):
        f, t = self.fake(), self.talk()
        f.mode = 'slow'
        clock = time.monotonic()
        self.assertEqual(t.do(action='models', op='serverconnect', id=77, kind='ollama', address=f.at), [])
        t.do(action='load'); self.assertLess(time.monotonic() - clock, 2)
        self.assertIn('ok', t.until(lambda p: p.get('dev', {}).get('id') == 77)['dev'])

    def test_an_emoji_in_two_steps(self):
        """Its halves come one after the other, or one never comes. The answer is shown and saved, and so are the next one and what is typed at the end."""
        for kind, model in (('ollama', 'llama3.2:latest'), ('lmstudio', 'qwen/qwen3-8b')):
            with self.subTest(kind):
                f, t = self.connected(kind, model)
                said = dict(two=('Hi ', '\ud83d', '\ude42 there'), one=('\ud83d there', '\ude42'), last=('Hi \ud83d',))
                def talk(h, ask, step):
                    for w in said.get(ask, ()): step(w)
                    return False
                f.talk = talk
                def shown(q):
                    t.do(action='ask', q=q, room=self.room, files=[]); p = t.until(lambda p: 'notice' in p or p.get('rows') and p['rows'][-1][2] is not None)
                    return p['rows'][-1][2] if 'rows' in p else p
                self.assertEqual([shown(q) for q in ('two', 'one', 'last', 'plain')], ['Hi \U0001f642 thereMade-up test answer.', '\ufffd there\ufffdMade-up test answer.', 'Hi \ufffdMade-up test answer.', 'Made-up test answer.'])
                self.assertFalse([p for p in t.steps if 'notice' in p])
                t.do(action='typing', id=self.room, text='just typed'); t.end()
                db = sqlite3.connect('history.db')
                try: self.assertEqual((db.execute('select count(*) from turns where response is null or partial is not null').fetchone()[0], db.execute('select draft from rooms where id=?', (self.room,)).fetchone()[0]), (0, 'just typed'))
                finally: db.close()

    def test_odd_answers_end_with_a_sentence(self):
        f, t = self.connected()
        for q, words, there in (('lost', 'was lost', 'Hel'), ('ends early', 'was lost', 'Hel'), ('garbage', 'not an answer', ''), ('long line', 'not an answer', ''), ('empty', 'gave no answer', ''), ('too long', 'refused', ''),
                                ('relayed', 'online service', 'Made-up test answer.'), ('model fails', 'refused', 'Made-up test answer.')):
            with self.subTest(q):
                before = f.paths().count('/api/chat')
                text = self.ask(t, q)[2]
                self.assertEqual(f.paths().count('/api/chat'), before + 1, 'it is asked once')
                self.assertIn(words, text); self.assertTrue(text.startswith(there or 'Could not finish'), text)
        self.assertEqual(self.ask(t, 'inline')[2], 'Made-up test answer.')
        for mode in ('other', 'huge', 'deep'):
            f.mode = mode; self.assertIsInstance(self.page(t, 'servermodels', kind='ollama'), str, mode)
            self.assertIn('Could not finish', self.ask(t, SECRET)[2])
        self.assertNotIn(SECRET, json.dumps(f.seen)); self.assertEqual(test_answers.StandIn.loads, 0)

    def test_how_an_answer_ended(self):
        for word in ('stop', 'STOP', 'length', 'eos_token', 'max_tokens'): self.assertEqual(servers.broken(word, True), '', word)
        self.assertIn('content rules', servers.broken('content_filter', True)); self.assertIn('gave no answer', servers.broken('safety', False)); self.assertIn('because of an error', servers.broken('error', True)); self.assertIn('(odd)', servers.broken('odd', True))

    def test_another_program_cannot_look_anything_up(self):
        _, t = self.connected(); self.assertIn('Nothing was looked up, because only a model that DENBOX AI runs itself can do that', self.ask(t, 'What is the newest version of Ubuntu right now?')[2])
        self.assertNotIn('looked up', self.ask(t, 'Write a poem about ships')[2])

    def test_a_changed_record_sends_nothing(self):
        f, t = self.connected()
        good, there, other = json.loads(pathlib.Path(backends.ACTIVE).read_text()), json.loads(pathlib.Path('servers.json').read_text()), self.fake()
        before = len(f.seen)
        for entry in (good | dict(more=1), good | dict(path='C:\\x.gguf'), good | dict(address=None), good | dict(model=['x']), {k: good[k] for k in ('runtime', 'model')}):
            pathlib.Path(backends.ACTIVE).write_text(json.dumps(entry)); self.assertIn('record of the chosen model is damaged', self.kept(t, SECRET), entry)
        for entry in (good | dict(address='http://' + other.at), good | dict(runtime='lmstudio')):
            pathlib.Path(backends.ACTIVE).write_text(json.dumps(entry)); self.assertTrue(self.kept(t, SECRET))
        far = 'http://192.0.2.7:11434'
        pathlib.Path(backends.ACTIVE).write_text(json.dumps(good | dict(address=far)))
        pathlib.Path('servers.json').write_text(json.dumps(dict(ollama=dict(address=far, confirmed=True))))
        with unittest.mock.patch('socket.create_connection', side_effect=AssertionError('something was contacted')):
            self.assertIn('address of Ollama is damaged', self.kept(t, SECRET)); self.assertIn('on this PC', self.page(t, 'servermodels', kind='ollama'))
        pathlib.Path('servers.json').write_text('{'); self.assertIn('not connected to Ollama any more', self.kept(t, SECRET))
        self.assertEqual((len(f.seen), other.seen), (before, []))
        self.assertIn('ollama', there)

    def test_not_while_an_answer_is_written(self):
        f, t = self.connected()
        t.do(action='ask', q='forever', room=self.room, files=[]); t.more('word ')
        self.assertIn('still being written', self.page(t, 'useserver', kind='ollama', model='thinker:8b')); self.assertIn('still being written', self.page(t, 'serverforget', kind='ollama'))
        self.assertEqual(json.loads(pathlib.Path(backends.ACTIVE).read_text())['model'], 'llama3.2:latest')

    def test_thinking(self):
        f, t = self.connected(model='thinker:8b')
        t.do(action='pref', key='depth', value='Deep')
        self.assertEqual(self.ask(t, 'one')[2], 'Made-up test answer.')
        self.assertIs([b for _, p, b, _ in f.seen if p == '/api/chat'][-1]['think'], True)

    def test_a_model_that_thinks_unasked_has_room_for_both(self):
        f, t = self.connected('lmstudio', 'qwen/qwen3-8b'); self.ask(t, 'one'); self.page(t, 'useserver', kind='lmstudio', model='x/not-loaded'); self.ask(t, 'two')
        self.assertEqual([b['max_tokens'] for _, p, b, _ in f.seen if p == '/v1/chat/completions'], [answers.LIMITS[False] + servers.THOUGHT, answers.LIMITS[False]])
        row = dict(key='a'); say = lambda v: servers.reasons([row | v], 'a')
        self.assertEqual([say(v) for v in ({}, dict(capabilities=None), dict(capabilities=dict(reasoning=False)), dict(capabilities=dict(reasoning=dict(default='off'))), dict(capabilities=dict(reasoning=dict(default='on'))), dict(capabilities=dict(reasoning={})))], [False] * 4 + [True] * 2)

    def test_room_for_a_table_of_numbers(self):
        """Ollama refuses what does not fit into the room it was asked for, and numbers take far more of it than words."""
        f, t = self.connected(); self.ask(t, 'word ' * 2300); self.ask(t, '12.5;3.7;8.1\n' * 900)
        self.assertEqual([b['options']['num_ctx'] for _, p, b, _ in f.seen if p == '/api/chat'], [8192, 32768])   # the shared part counts every digit and sign by itself (0.17.1)

    def test_removal(self):
        self.connected()
        self.assertIn('servers.json', backup.groups()['chats'][1])


if __name__ == '__main__': unittest.main()
