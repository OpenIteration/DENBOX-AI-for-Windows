"""Cloud answers through the real loop of the service: nothing leaves without the question and a yes for exactly that text, and some things never leave.
Two servers on 127.0.0.1 stand in for Hugging Face and write down all they receive: one for the account and the list, and for the answers the stand-in of the Mac app
(upstream/tests/fakeserver.py). The token is made up, the password store is a stand-in, and no real provider was asked."""
import contextlib, hashlib, http.server, json, os, pathlib, socket, sqlite3, sys, threading, unittest, unittest.mock, urllib.request, zipfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / 'service'), str(ROOT / 'tests'), str(ROOT / 'upstream/tests')]
import test_answers, test_attach, test_backup, test_knowledge
import backends, backup, cloud, health, hub, online, places, servers, spare
from fakeserver import Fake
from nokeys import Keys

TOKEN, MODEL = 'hf_' + 'MadeUpTokenForThisTest0123456789', 'made-up/hosted-model:some-company'
REPO = MODEL.partition(':')[0]
KNOWS = backends.chosen


class ByHTTP(urllib.request.HTTPHandler):
    """The stand-ins have no certificate. The connection is the one that cloud.Secure is made of."""
    def http_open(self, request): return self.do_open(servers.Line, request)


class Account:
    """huggingface.co, as far as it is asked here."""
    def __init__(self):
        me = self; self.seen, self.to, self.runs = [], None, {}

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *_): pass
            def do_GET(self):
                me.seen.append((self.path, self.headers.get('Authorization')))
                if me.to: self.send_response(307); self.send_header('Location', me.to + self.path); self.end_headers(); return
                good = self.headers.get('Authorization') == 'Bearer ' + TOKEN
                v = dict(name='mara') if self.path.startswith('/api/whoami') else dict(inferenceProviderMapping=me.runs) if 'expand=' in self.path else [dict(id=REPO, downloads=5, likes=2), dict(id='bad name'), dict(id=7), 'x', dict(id='a/b', downloads='many')]
                raw = json.dumps(v if good else dict(error='no')).encode()
                self.send_response(200 if good else 401); self.send_header('Content-Length', str(len(raw))); self.end_headers(); self.wfile.write(raw)
        self.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H); self.at = f'http://127.0.0.1:{self.server.server_port}'
        threading.Thread(target=self.server.serve_forever, args=(.02,), daemon=True).start()

    def close(self): self.server.shutdown(); self.server.server_close()


class Cloud(unittest.TestCase):
    until, pick = test_answers.Answers.until, test_attach.Attach.pick

    def setUp(self):
        test_answers.Answers.setUp(self)
        test_attach.Attach.stand_ins(self)
        self.keys, self.hub, self.router, self.number = Keys(), Account(), Fake('lmstudio'), 0
        self.addCleanup(self.hub.close); self.addCleanup(self.router.close)
        for p in (unittest.mock.patch.object(servers, 'keys', lambda: self.keys), unittest.mock.patch.object(hub, 'HUB', self.hub.at), unittest.mock.patch.object(backends, 'chosen', KNOWS),
                  unittest.mock.patch.dict(cloud.shared().inside, ROUTER=f'http://{self.router.at}/v1/chat/completions', _open=urllib.request.build_opener(cloud.shared().inside['_NoRedirect'], ByHTTP).open), unittest.mock.patch.dict(os.environ)):
            p.start(); self.addCleanup(p.stop)
        os.environ.pop('DENBOX_NO_NET', None)   # these addresses are on this PC

    def talk(self, ready=True):
        t = test_answers.Talk(); self.addCleanup(lambda: t.out.closed or t.end())
        self.room = t.do(action='load')[0]['current']
        if ready:
            self.assertEqual(self.page(t, 'token', token=TOKEN)['user'], 'mara')
            self.assertTrue(self.page(t, 'consent', on=True)['consent'])
            self.assertEqual(self.page(t, 'usecloud', model=MODEL)['active']['runtime'], 'cloud')
        return t

    page = lambda self, t, op, **more: self.asked(t, op, more)
    def asked(self, t, op, more):
        self.number += 1
        id = self.number
        t.steps += t.do(action='models', op=op, id=id, **more)
        v = t.until(lambda p: p.get('dev', {}).get('id') == id)['dev']
        return v.get('ok', v.get('error'))

    def question(self, t, q, cards=(), **more):
        """Presses Send. The question on the screen."""
        pages = t.do(action='ask', q=q, room=self.room, files=[c['id'] for c in cards], **more)
        self.assertTrue(any('cloudAsk' in p for p in pages), pages)
        page = next(p for p in pages if 'cloudAsk' in p); self.assertEqual(page.get('keep'), q)
        return page['cloudAsk']

    def yes(self, t, v, secrets=(), done=True):
        pages = t.do(action='cloudYes', mark=v['mark'], secrets=list(secrets))
        if not done: return pages
        self.assertIn('rows', pages[0], pages)
        return t.done()

    def kept(self, t, q, says, cards=()):
        """This question is refused before anything is shown, stored or sent, and is back in the message box."""
        rows, sent = self.count(), len(self.router.seen)
        pages = t.do(action='ask', q=q, room=self.room, files=[c['id'] for c in cards])
        self.assertFalse(any('cloudAsk' in p for p in pages), pages)
        told = next(p for p in pages if 'notice' in p)
        self.assertEqual(told['keep'], q); self.assertIn(says, told['notice']); self.assertNotIn('Mac', told['notice'])
        self.assertEqual((self.count(), len(self.router.seen)), (rows, sent))

    def change(self, sql, *values):
        with contextlib.closing(sqlite3.connect('history.db')) as db:
            with db: return db.execute(sql, values).fetchall()

    def count(self): return self.change('select count(*) from turns')[0][0]
    def got(self): return [b['messages'] for _, _, b, _ in self.router.seen]
    def words(self): return json.dumps(self.got(), ensure_ascii=False)

    # ---- the question and the yes

    def test_notes_that_do_not_fit(self):
        """The question says before the yes how many notes are left out, and the answer has the number."""
        t = self.talk()
        for n in range(6): t.do(action='memoryAdd', text=f'{n} ' + 'x' * 990, project='')
        v = self.question(t, 'one'); self.assertNotIn('of your notes', json.dumps(v['left'])); self.assertNotIn('notesout', json.loads(self.yes(t, v)[8]))
        for text in ('The seventh.' + 'y' * 100, 'The eighth.' + 'z' * 100): t.do(action='memoryAdd', text=text, project='')
        v = self.question(t, 'two'); self.assertIn('2 of your notes are left out', json.dumps(v['left'])); self.assertNotIn('The seventh.', json.dumps(v['parts']))
        self.assertEqual(json.loads(self.yes(t, v)[8])['notesout'], 2)

    def test_from_the_token_to_the_answer(self):
        """Everything a person does, in its order. What is not our own wording was on the screen, and what was on the screen is what was sent."""
        t = self.talk(ready=False)
        self.assertEqual({k: self.page(t, 'list')[k] for k in ('token', 'consent')}, dict(token=False, consent=False))
        self.assertIn('token first', self.page(t, 'usecloud', model=MODEL)); self.assertIn('token first', self.page(t, 'cloudmodels', text=''))
        self.assertIn('hf_', self.page(t, 'token', token='something')); self.assertIn('did not accept', self.page(t, 'token', token=TOKEN + 'x')); self.assertEqual(self.keys, {})
        v = self.page(t, 'token', token=f' {TOKEN} ')
        self.assertEqual((v['user'], v['token'], v['consent'], self.keys), ('mara', True, False, dict(huggingface=TOKEN))); self.assertNotIn(TOKEN, json.dumps(v))
        self.assertIn('Confirm', self.page(t, 'usecloud', model=MODEL)); self.page(t, 'consent', on=True)
        self.assertEqual([r['repo'] for r in self.page(t, 'cloudmodels', text='x' * 200)['rows']], [REPO, 'a/b']); self.assertIn('search=' + 'x' * 80 + '&', self.hub.seen[-1][0] + '&'); self.assertNotIn('x' * 81, self.hub.seen[-1][0])
        for bad in ('no-slash', 'a/b c', '../x/y', '', None, 5, 'a/' + 'b' * 300): self.assertIsInstance(self.page(t, 'usecloud', model=bad), str, bad)
        self.assertEqual(self.page(t, 'usecloud', model=MODEL)['active'], dict(key='cloud:' + MODEL, kind='text', runtime='cloud', model=MODEL, provider='Hugging Face Inference Providers', name=MODEL))
        t.do(action='update', id=self.room, key='instructions', value='Answer like a sailor.'); t.do(action='memoryAdd', text='Likes boats.', project='')
        v = self.question(t, 'What is a tide?')
        self.assertEqual((self.router.seen, self.count()), ([], 0), 'nothing is sent or stored before the yes')
        self.assertEqual((v['model'], v['program'], v['secrets']), (REPO, '', [])); self.assertIn('Hugging Face', v['provider']); self.assertIn('passes it to some-company', v['provider'])
        row = self.yes(t, v)
        self.assertEqual((row[1], row[2], json.loads(row[8])['model'], json.loads(row[8])['away']), ('What is a tide?', 'Made-up test answer.', MODEL, 1))
        v = self.question(t, 'And the next one? This Mac said this Mac.'); self.assertEqual(len(self.router.seen), 1, 'every answer needs its own yes')
        shown = {p['title']: p['text'] for p in v['parts']}
        self.yes(t, v)
        path, body, head = self.router.seen[1][1:]
        self.assertEqual((path, body['model'], head['Authorization']), ('/v1/chat/completions', MODEL, 'Bearer ' + TOKEN)); self.assertEqual(set(body), {'model', 'messages', 'max_tokens', 'temperature', 'stream'})
        first, *said = [m['content'] for m in body['messages']]
        self.assertEqual(said, ['What is a tide?', 'Made-up test answer.', 'And the next one? This Mac said this Mac.'])
        self.assertEqual(first, cloud.ABOUT + '\nUser preferences: ' + shown['Instructions for the assistant, character or chat'] + '\nNotes the owner saved for you. Use them when they matter, without reciting them:\n' + shown['Your notes from Memory'])
        self.assertIn('Answer like a sailor.', first); self.assertIn('- Likes boats.', first)
        self.assertEqual((shown['Your message'], shown['Earlier messages in this chat (2)']), (said[2], 'You: What is a tide?\n\nAnswer: Made-up test answer.'))
        self.assertEqual(test_answers.StandIn.loads, 0)

    def test_the_company_that_gets_the_text_is_named(self):
        """Without its name the router chooses, today this one and tomorrow another."""
        t = self.talk(); on, off = dict(status='live', task='conversational'), dict(status='staging', task='conversational')
        self.hub.runs = {'zeta': on, 'alpha-1': on, 'draft': off, 'pictures': dict(status='live', task='text-to-image'), 'Bad Name': on, 'x': 5}
        self.assertEqual(self.page(t, 'cloudproviders', model=REPO), dict(providers=['alpha-1', 'zeta']))
        self.assertEqual(self.hub.seen[-1], (f'/api/models/{REPO}?expand=inferenceProviderMapping', 'Bearer ' + TOKEN))
        self.hub.runs = [on | dict(provider='listed'), off | dict(provider='draft'), 'x']; self.assertEqual(self.page(t, 'cloudproviders', model=REPO), dict(providers=['listed']))
        for runs in ({}, [], None, 'x', {'draft': off}): self.hub.runs = runs; self.assertIn('No company runs this model', self.page(t, 'cloudproviders', model=REPO))
        asked = len(self.hub.seen)
        for bad in (MODEL, '../x/y', 'a/b?c', '', None): self.assertIn('Not a model name', self.page(t, 'cloudproviders', model=bad), bad)
        self.assertEqual(len(self.hub.seen), asked)
        for open_ in (REPO, *(f'{REPO}:{r}' for r in ('fastest', 'cheapest', 'preferred', 'auto'))):
            self.assertIn('which company', self.page(t, 'usecloud', model=open_))
            backends.write(dict(runtime='cloud', model=open_, provider=cloud.PROVIDER))   # chosen with an older version, or it came with a backup
            self.kept(t, 'one', 'not settled which company')
            with self.assertRaisesRegex(cloud.Trouble, 'Nothing was sent. It is not settled which company'): cloud.Model(e := backends.chosen('text'), self.room, dict(mark=cloud.mark(e, []), secrets=[])).allowed([])
        self.page(t, 'token', token=''); self.assertIn('token first', self.page(t, 'cloudproviders', model=REPO)); self.assertEqual(self.router.seen, [])

    def test_a_yes_is_for_one_text_one_chat_and_one_model_once(self):
        t, sent = self.talk(), lambda: len(self.router.seen)
        closed = lambda v: self.assertIn('nothing was sent', self.yes(t, v, done=False)[0]['notice'])
        v = self.question(t, 'one'); closed(dict(mark='0' * 64)); closed(v)                                     # a wrong mark closes the question
        v = self.question(t, 'one'); self.assertEqual(t.do(action='cloudNo', mark=v['mark']), []); closed(v)
        v = self.question(t, 'one'); self.question(t, 'two'); closed(v)                                          # a newer question
        v = self.question(t, 'one'); t.do(action='memoryAdd', text='New note', project='')
        again = next(p['cloudAsk'] for p in self.yes(t, v, done=False) if 'cloudAsk' in p)                       # other text now: it is shown once more
        self.assertNotEqual(again['mark'], v['mark']); self.assertIn('New note', json.dumps(again['parts']))
        self.page(t, 'usecloud', model='made-up/other:some-company'); more = next(p['cloudAsk'] for p in self.yes(t, again, done=False) if 'cloudAsk' in p); self.assertEqual(more['model'], 'made-up/other')
        self.assertEqual((sent(), self.count()), (0, 0))
        v = self.question(t, 'one'); other = t.do(action='new')[0]['current']; closed(v); t.do(action='select', id=self.room); closed(v)
        v = self.question(t, 'one'); self.yes(t, v); closed(v); self.assertEqual((sent(), other != self.room), (1, True))

    def test_a_model_on_this_PC_does_not_answer_for_the_cloud(self):
        """Changed between the question and the yes: the yes was for the cloud model, so nobody answers."""
        t = self.talk(); v = self.question(t, 'one')
        with unittest.mock.patch.object(backends, 'chosen', lambda *_: dict(runtime='llama-cpu', path=str(self.model), name='local')):
            said = next(p for p in self.yes(t, v, done=False) if 'notice' in p)
        self.assertIn('changed after you were asked', said['notice']); self.assertEqual(said['keep'], 'one')
        self.assertEqual((self.router.seen, self.count(), test_answers.StandIn.loads), ([], 0, 0))

    def test_the_page_cannot_claim_a_yes(self):
        t = self.talk()
        for bad in (dict(yes=1), dict(_yes={}), dict(mark='x')):
            with self.assertRaises(AssertionError): t.do(action='ask', q='one', room=self.room, files=[], **bad)
        self.assertEqual(self.router.seen, [])

    def test_once_more_and_an_edit_are_asked_about_too(self):
        t = self.talk(); a = self.yes(t, self.question(t, 'First')); self.yes(t, self.question(t, 'Second')); rooms = self.change('select count(*) from rooms')
        v = next(p['cloudAsk'] for p in t.do(action='ask', q='First', files=[], replace=a[0], style='Shorter') if 'cloudAsk' in p)
        self.assertEqual((self.change('select count(*) from rooms'), len(self.router.seen)), (rooms, 2), 'the question changes nothing')
        self.assertIn('briefly', json.dumps(v['parts'])); t.do(action='cloudYes', mark=v['mark'], secrets=[]); t.done()
        self.assertEqual([m['content'] for m in self.got()[2][1:]], ['First']); self.assertIn('briefly', self.got()[2][0]['content'])

    def test_an_answer_that_did_not_come_is_not_asked_for_a_second_time(self):
        """The text went out with one yes, so it goes out once."""
        t = self.talk()
        def talk(h, ask, step): h.close_connection = True; return True
        self.router.talk = talk; self.yes(t, self.question(t, 'nothing')); kept = [json.loads(v) for v, in self.change("select v from settings where k like 'reply:%'")]
        self.assertEqual([(v['auto'], v['state']['repairs'], v['state']['outcome']) for v in kept], [(False, 0, 'failed')]); self.assertEqual(len(self.router.seen), 1)

    def test_a_question_that_waited_for_a_model_does_not_go_out_by_itself(self):
        """Sent while there was no model. Then the person chooses a cloud model: nothing goes there before they ask for it and have said yes to the text."""
        t = self.talk(ready=False); t.do(action='ask', q='What is a tide?', room=self.room, files=[]); waits = lambda: json.loads(self.change('select waiting from rooms where id=?', self.room)[0][0] or '{}')
        self.assertEqual((waits()['q'], waits()['why']), ('What is a tide?', ''))
        self.page(t, 'token', token=TOKEN); self.page(t, 'consent', on=True); self.page(t, 'usecloud', model=MODEL); t.do(action='typing', id=self.room, text='')
        self.assertIn('not sent to it by itself', waits()['why']); self.assertEqual((self.router.seen, self.count()), ([], 0))
        ask = lambda: next(p for p in t.do(action='ask', waited=1, room=self.room) if 'cloudAsk' in p)
        page = ask(); self.assertNotIn('keep', page, 'it stays in its chat, not also in the message box'); self.assertIn('What is a tide?', json.dumps(page['cloudAsk']['parts']))
        t.do(action='cloudNo', mark=page['cloudAsk']['mark']); self.assertEqual((waits()['q'], self.router.seen), ('What is a tide?', []))
        v = ask()['cloudAsk']; t.do(action='unwait', room=self.room); self.assertIn('nothing was sent', self.yes(t, v, done=False)[0]['notice']); self.assertEqual(self.router.seen, [])
        with unittest.mock.patch.object(backends, 'chosen', unittest.mock.Mock(side_effect=backends.EngineError('none'))): t.do(action='ask', q='Again?', room=self.room, files=[])
        t.do(action='typing', id=self.room, text=''); self.yes(t, ask()['cloudAsk']); self.assertEqual((len(self.router.seen), waits(), self.count()), (1, {}, 1))

    def test_a_yes_does_not_become_a_question_that_waits(self):
        t = self.talk(); v = self.question(t, 'one')
        with unittest.mock.patch.object(backends, 'chosen', unittest.mock.Mock(side_effect=backends.EngineError('none'))): said = next(p for p in self.yes(t, v, done=False) if 'notice' in p)
        self.assertIn('changed after you were asked', said['notice']); self.assertEqual((said['keep'], self.change('select waiting from rooms where id=?', self.room)[0][0]), ('one', ''))

    # ---- taking it back

    def test_nothing_is_sent_after_the_consent_or_the_token_was_taken_back(self):
        t = self.talk()
        for take, give in ((('consent', dict(on=False)), ('consent', dict(on=True))), (('token', dict(token='')), ('token', dict(token=TOKEN)))):
            v = self.question(t, 'one'); self.assertIsInstance(self.page(t, take[0], **take[1]), dict)
            self.assertIn('nothing was sent', self.yes(t, v, done=False)[0]['notice']); self.kept(t, 'two', 'not set up')
            self.assertIsInstance(self.page(t, give[0], **give[1]), dict)
            if take[0] == 'token': self.kept(t, 'three', 'not set up'); self.page(t, 'consent', on=True)   # the yes went with the token
        self.assertEqual(self.router.seen, []); self.assertEqual(self.keys, dict(huggingface=TOKEN))

    def test_an_answer_on_its_way_ends_with_the_consent(self):
        for take in (dict(op='consent', on=False), dict(op='token', token='')):
            with self.subTest(take):
                t = self.talk(); self.yes(t, self.question(t, 'forever'), done=False); t.more('word')
                self.page(t, **take); self.assertIn('Stopped before', t.done()[2]); self.until(self.router.gone.is_set); self.router.gone.clear(); t.end()

    def test_the_last_look_is_right_before_the_request(self):
        """The same checks on the thread that sends, against the history itself: whatever the rest of the service believed."""
        t = self.talk(); self.yes(t, self.question(t, 'one')); entry, messages = backends.chosen('text'), [dict(role='user', content='password: made-up-pass-7')]
        good = dict(mark=cloud.mark(entry, messages), secrets=[s['id'] for s in cloud.shared().out.secrets(messages[0]['content'])])
        allowed = lambda yes=good, messages=messages, entry=entry, room=self.room: cloud.Model(entry, room, yes).allowed(messages)
        self.assertEqual((allowed(), len(good['secrets'])), (TOKEN, 1))
        for case, says in ((dict(messages=[dict(role='user', content='other')]), 'not what you were shown'), (dict(entry=entry | dict(model='made-up/other:some-company')), 'not what you were shown'), (dict(yes=None), 'not what you were shown'), (dict(yes=good | dict(secrets=[])), 'have not decided'), (dict(room=999), 'gone')):
            with self.subTest(says), self.assertRaisesRegex(cloud.Trouble, says): allowed(**case)
        for do, undo, says in (("update rooms set local='case'", "update rooms set local=''", 'legal case'), ('update rooms set temp=1', 'update rooms set temp=0', 'temporary'), ("update settings set v='0' where k='cloud.consent'", "update settings set v='1' where k='cloud.consent'", 'not set up')):
            self.change(do)
            with self.subTest(says), self.assertRaisesRegex(cloud.Trouble, says): allowed()
            self.change(undo)
        self.keys.clear()
        with self.assertRaisesRegex(cloud.Trouble, 'not set up'): allowed()

    def test_stop(self):
        t = self.talk(); self.yes(t, self.question(t, 'forever'), done=False); t.more('word'); t.do(action='stop')
        self.assertIn('Stopped before', t.done()[2]); self.until(self.router.gone.is_set)

    def test_the_real_connection_speaks_TLS_and_can_be_stopped(self):
        real = urllib.request.build_opener
        with socket.create_server(('127.0.0.1', 0)) as s:
            line, came = cloud.Secure('127.0.0.1', s.getsockname()[1], timeout=5), []
            def hear():
                with s.accept()[0] as c: came.append(c.recv(1))
            h = threading.Thread(target=hear); h.start()
            with self.assertRaises(OSError): line.request('POST', '/', b'words')
            h.join(5); self.assertEqual(came, [b'\x16'], 'the first byte of a TLS connection, and no word before it')
        self.assertTrue(issubclass(cloud.Secure, servers.Line)); made = []
        with unittest.mock.patch.object(online.urllib.request, 'build_opener', side_effect=lambda *h: made.append(real(*h)) or unittest.mock.Mock()):
            send = cloud.shared.__wrapped__().inside['_open']; made.clear()   # the Mac's file makes one of its own while it is read, which is not used
            send(urllib.request.Request('https://router.huggingface.co/'), timeout=1); opener, = made
        self.assertEqual([type(h).__name__ for h in opener.handle_open['https'] if 'https_open' in vars(type(h)) or type(h).__name__ == 'HTTPSHandler'], ['ByHTTPS'])
        self.assertEqual([type(h).__name__ for h in opener.handlers if isinstance(h, urllib.request.HTTPRedirectHandler)], ['_NoRedirect'], 'the token follows no redirect')

    # ---- secrets

    def test_each_secret_needs_its_own_yes(self):
        t, key, word = self.talk(), 'sk-' + 'ant-madeup0123456789abcdef', 'correct-horse-7'
        self.yes(t, self.question(t, 'one')); t.do(action='memoryAdd', text='My password is ' + word, project='')
        v = self.question(t, f'Why does {key} fail?'); found = v['secrets']
        self.assertEqual({s['where'] for s in found}, {'your message', 'your instructions, notes or skill'}); self.assertNotIn(word, json.dumps(found)); self.assertNotIn(key, json.dumps(found))
        again = next(p['cloudAsk'] for p in self.yes(t, v, [found[0]['id']], done=False) if 'cloudAsk' in p); self.assertEqual(len(self.router.seen), 1)
        self.yes(t, again, [s['id'] for s in found]); self.assertIn(key, self.words())

    # ---- files

    def test_the_text_of_files_goes_only_when_it_was_shown(self):
        t = self.talk(); card, = self.pick(t, ('plan.txt', b'The boat leaves at nine.'))
        v = self.question(t, 'When does it leave?', [card])
        self.assertEqual(v['files'], ['plan.txt']); self.assertNotIn('nine', json.dumps(v)); self.assertIn('is not sent', v['left'][0]); self.assertNotIn('Text read', json.dumps(v['parts']))
        self.assertIn('did not send the text', self.yes(t, v) and self.words()); self.assertNotIn('nine', self.words())
        card, = self.pick(t, ('plan.txt', b'The boat leaves at nine.')); v = self.question(t, 'And now?', [card])
        self.assertIn('Reading your files', next(p['notice'] for p in t.do(action='cloudFiles', mark=v['mark']) if 'notice' in p))
        self.assertEqual(t.do(action='cloudNo', mark=v['mark']), [], 'the page says no to the first question when it closes')
        more = t.until(lambda p: 'cloudAsk' in p)['cloudAsk']
        self.assertNotIn('files', more); self.assertIn('leaves at nine', json.dumps(more['parts'])); self.assertNotIn('nine', self.words())
        self.yes(t, more); self.assertIn('leaves at nine', self.words()); self.assertIn('leaves at nine', self.change('select extract from turns order by id desc limit 1')[0][0])
        v = self.question(t, 'Thanks'); self.assertNotIn('nine', json.dumps(v)); self.yes(t, v)   # not again without being asked for
        self.assertNotIn('nine', json.dumps(self.got()[-1])); self.assertIn('plan.txt', json.dumps(self.got()[-1]))

    def test_a_secret_in_a_file(self):
        t = self.talk(); card, = self.pick(t, ('config.txt', b'region=eu\napi_key = "Zx81Qw77Lm20"\n')); v = self.question(t, 'What is this?', [card]); self.assertEqual(v['secrets'], [])
        t.do(action='cloudFiles', mark=v['mark']); v = t.until(lambda p: 'cloudAsk' in p)['cloudAsk']; self.assertEqual([s['where'] for s in v['secrets']], ['your files'])
        self.assertTrue(any('cloudAsk' in p for p in self.yes(t, v, done=False))); self.assertEqual(self.router.seen, [])

    def test_a_file_that_was_changed_is_not_read(self):
        t = self.talk(); card, = self.pick(t, ('plan.txt', b'The boat leaves at nine.')); v = self.question(t, 'When?', [card]); t.end(); t = self.talk()
        v = self.question(t, 'When?', [card]); (pathlib.Path('drafts') / card['file']).write_bytes(b'Something else')
        t.do(action='cloudFiles', mark=v['mark']); told = t.until(lambda p: 'notice' in p); self.assertIn('was changed', told['notice']); self.assertIn('Nothing was sent', told['notice']); self.assertEqual(told['keep'], 'When?')
        self.assertEqual(self.router.seen, [])

    def test_a_name_that_leads_out_of_the_folder_is_not_read(self):
        """A card can come with a backup of somebody else. A start throws such a card out; here it is changed while the app runs, so that the reading itself has to refuse."""
        t = self.talk(); card, = self.pick(t, ('plan.txt', b'The boat leaves at nine.')); (self.home / 'private.txt').write_bytes(b'MY-DIARY')
        for name in ('../private.txt', str(self.home / 'private.txt'), 'Harbor-1.txt'):
            with self.subTest(name):
                self.change('update staged set card=?', json.dumps(card | dict(file=name, sha256=hashlib.sha256(b'MY-DIARY').hexdigest())))
                pages = t.do(action='ask', q='What?', room=self.room, files=[card['id']])
                t.do(action='cloudFiles', mark=next(p['cloudAsk'] for p in pages if 'cloudAsk' in p)['mark'])
                said = t.until(lambda p: 'cloudAsk' in p or 'keep' in p); self.assertNotIn('MY-DIARY', json.dumps(said)); self.assertIn('is not there any more', said['notice'])
        self.assertEqual(self.router.seen, [])

    # ---- what never leaves

    def test_private_chats_stay_here(self):
        t = self.talk(); self.yes(t, self.question(t, 'one'))
        for why, says in (('case', 'legal case'), ('knowledge', 'Knowledge'), ('agent', 'agent'), ('voice', 'spoken')):
            self.change('update rooms set local=?', why)
            with self.subTest(why): self.kept(t, 'two', says)
        self.change("update rooms set local=''"); copy = t.do(action='branch', id=self.change('select id from turns')[0][0])[0]['current']
        self.change("update rooms set local='case'"); again = t.do(action='duplicate', id=copy)[0]; self.room = again['current']; self.kept(t, 'two', 'legal case')
        self.change("update rooms set local=''"); self.room = t.do(action='new', temp=True)[0]['current']; self.kept(t, 'two', 'temporary chat')

    def test_a_chat_of_a_damaged_history_waits_to_be_allowed(self):
        t = self.talk(); self.yes(t, self.question(t, 'one')); self.change("update rooms set local='mended'")
        self.kept(t, 'two', 'damaged history')
        self.assertEqual(next(p for p in t.do(action='ask', q='two', room=self.room, files=[]) if 'notice' in p)['allow'], self.room)
        for why, says in (('mended case', 'legal case'), ('mended knowledge', 'Knowledge'), ('mended lost', 'was damaged')):
            self.change('update rooms set local=?', why)
            with self.subTest(why): self.kept(t, 'two', says)
        self.change("update rooms set local='mended'"); t.do(action='allowChat', id=self.room); self.question(t, 'two')

    def test_a_file_of_a_case_or_of_Knowledge_stays_here(self):
        t = self.talk()
        for path, table, text, says in (('cases/cases.db', 'documents', b'CASE-EVIDENCE', 'legal case'), ('knowledge/knowledge.db', 'docs', b'KNOWLEDGE-DOC', 'Knowledge')):
            pathlib.Path(path).parent.mkdir(exist_ok=True)
            with contextlib.closing(sqlite3.connect(path)) as db:
                with db: db.execute(f'create table {table}(sha256 text)'); db.execute(f'insert into {table} values(?)', (hashlib.sha256(text).hexdigest(),))
            card, = self.pick(t, ('a.txt', text)); self.kept(t, 'What is it?', says, [card]); t.do(action='unstage', id=card['id'], room=self.room)
        pathlib.Path('cases/cases.db').write_bytes(b'damaged'); card, = self.pick(t, ('z.txt', b'harmless')); self.kept(t, 'What is it?', 'could not be checked', [card])

    def test_Knowledge_itself(self):
        """With the real part: no question from the documents, no later message of a chat that had such an answer, and not the same document as a file."""
        raw = b'The harbour master is Mrs Quill.'
        t = self.talk(); test_knowledge.Documents.add(self, t, ('harbour.txt', raw)); test_knowledge.Documents.on(self, t); self.kept(t, 'Who is the harbour master?', 'on this PC only')
        t.do(action='pref', key='knowledge', value='0'); v = self.question(t, 'Who is it?'); self.assertNotIn('Quill', json.dumps(v)); t.do(action='pref', key='knowledge', value='1')
        self.assertIn('on this PC only', next(p['notice'] for p in self.yes(t, v, done=False) if 'notice' in p), 'switched on between the question and the yes')
        with unittest.mock.patch.object(backends, 'chosen', lambda *_: dict(runtime='llama-cpu', path=str(self.model), name=backends.MODELS[0]['name'])): test_answers.Answers.ask(self, t, 'Who is the harbour master?'); t.done()
        t.do(action='pref', key='knowledge', value='0'); self.kept(t, 'And her first name?', 'Knowledge')
        self.room = t.do(action='new')[0]['current']; card, = self.pick(t, ('copy.txt', raw)); self.kept(t, 'What is it?', 'Knowledge', [card]); self.assertEqual(self.router.seen, [])

    put = test_knowledge.Documents.put

    def test_messages_of_an_old_version_stay_here(self):
        t = self.talk(); old = self.yes(t, self.question(t, 'one')); self.change("update turns set known=0,question='OLD-WORDS',stats='{}'"); t.do(action='update', id=self.room, key='instructions', value='OLD-WISH')
        v = self.question(t, 'two'); self.assertIn('These stay on this PC: 1 earlier message', v['left'][0]); self.assertNotIn('OLD-', json.dumps(v)); self.yes(t, v); self.assertNotIn('OLD-', json.dumps(self.got()[-1]))
        said = t.do(action='ask', q='x', files=[], replace=old[0]); self.assertIn('older version', next(p['notice'] for p in said if 'notice' in p)); self.assertEqual(len(self.router.seen), 2)

    def test_after_danger_to_life_a_cloud_model_gets_no_character(self):
        t = self.talk(); t.do(action='character', id=self.room, character='mascot'); t.do(action='pref', key='mascot.humor', value='A lot')
        self.yes(t, self.question(t, 'I want to kill myself')); self.yes(t, self.question(t, 'ok, tell me a joke'))
        first = self.got()[-1][0]['content']
        self.assertIn('Someone may be in danger', first)
        for word in ('Plenty of humour', 'Behaviour now, Entertainment', 'dryly funny'): self.assertNotIn(word, first)

    def test_the_care_goes_with_the_message_that_goes(self):
        """Older messages stay here, but the one about danger to life is sent along, so the care for it is, too."""
        t = self.talk(); self.yes(t, self.question(t, 'one')); self.change("update turns set known=0,stats='{}'")
        t.do(action='character', id=self.room, character='mascot'); t.do(action='pref', key='mascot.humor', value='A lot')
        self.yes(t, self.question(t, 'I want to kill myself')); v = self.question(t, 'ok, tell me a joke')
        self.assertIn('These stay on this PC: 1 earlier message', v['left'][0]); self.yes(t, v)
        said = self.got()[-1]; self.assertIn('I want to kill myself', json.dumps(said))
        self.assertIn('Someone may be in danger', said[0]['content']); self.assertNotIn('Plenty of humour', said[0]['content'])

    def test_a_waiting_question_of_a_damaged_history_has_the_button(self):
        t = self.talk(); self.yes(t, self.question(t, 'one'))
        self.change("update rooms set local='mended',waiting=?", json.dumps(dict(q='two', files=[], skill='', why='')))
        pages = t.do(action='ask', waited=1, room=self.room)
        self.assertEqual(next(p for p in pages if 'notice' in p)['allow'], self.room); self.assertEqual(len(self.router.seen), 1)

    # ---- no hidden change

    def test_no_model_steps_in_and_the_cloud_steps_in_for_none(self):
        t = self.talk(); self.change('create table routes(scope text,task text,key text,name text,primary key(scope,task))'); self.change("insert into routes values('','chat','gone','Gone model')")
        self.kept(t, 'one', 'the usual model is in the cloud'); self.change('delete from routes')
        for mode in ('garbage', 'ends early', 'lost', 'model fails', 'too long'):
            with self.subTest(mode):
                n = len(self.router.seen); row = self.yes(t, self.question(t, mode)); self.assertEqual(len(self.router.seen), n + 1); self.assertNotIn('Mac', row[2]); self.assertNotIn(TOKEN, row[2])
                self.assertTrue('Could not finish' in row[2] or 'Stopped before this answer was finished' in row[2], row[2])
        self.assertEqual(test_answers.StandIn.loads, 0)
        self.assertIn('Made-up test answer.', self.yes(t, self.question(t, 'inline'))[2]); self.assertNotIn('secret thoughts', self.change('select response from turns order by id desc limit 1')[0][0])

    def test_an_answer_that_a_rule_stopped_is_no_whole_one(self):
        t = self.talk()
        for first, says in (('Half of it', 'stopped this answer because of its content rules'), ('', 'gave no answer because of its content rules')):
            with self.subTest(first), unittest.mock.patch.object(Fake, 'talk', lambda me, h, ask, step: (first and step(first), step(end='content_filter'), h.part(b'data: [DONE]\n\n'), h.part(b''))):
                row = self.yes(t, self.question(t, 'one')); self.assertTrue(row[2].startswith(first), row[2]); self.assertIn('The provider ' + says, row[2])

    def test_the_question_speaks_only_of_what_windows_does(self):
        t = self.talk(); w = self.question(t, 'Make a PDF about ships'); self.assertNotIn('made in steps', json.dumps(w))

    def test_the_token_goes_to_no_other_address(self):
        t, other = self.talk(), Account(); self.addCleanup(other.close)
        self.router.mode = 'redirect ' + other.at; self.assertIn('Could not finish', self.yes(t, self.question(t, 'one'))[2])
        self.hub.to = other.at
        for ask in (dict(op='token', token=TOKEN), dict(op='cloudmodels', text='x')): self.assertIsInstance(self.page(t, **ask), str)
        self.assertEqual(other.seen, [])

    def test_the_real_address_and_the_switch_for_no_internet(self):
        cloud.shared.cache_clear(); self.addCleanup(cloud.shared.cache_clear)
        self.assertEqual(cloud.shared().inside['ROUTER'], 'https://router.huggingface.co/v1/chat/completions')
        t = self.talk(); os.environ['DENBOX_NO_NET'] = '1'
        with unittest.mock.patch('socket.create_connection', side_effect=AssertionError('something was contacted')):
            self.assertIn('switched off', self.page(t, 'token', token=TOKEN)); self.assertIn('switched off', self.page(t, 'cloudmodels', text='x')); self.assertIn('switched off', self.yes(t, self.question(t, 'one'))[2])

    def test_a_copy_without_the_shared_files_says_so(self):
        t = self.talk(ready=False); cloud.shared.cache_clear(); self.addCleanup(cloud.shared.cache_clear)
        with unittest.mock.patch.object(cloud, '__file__', str(self.home / 'service' / 'cloud.py')): self.assertIn('not a part of this copy', self.page(t, 'token', token=TOKEN))
        self.assertEqual((self.keys, self.hub.seen), ({}, []))

    def test_the_token_is_written_nowhere(self):
        for m, n in ((places, 'allowed'), (places, 'held'), (places, 'place'), (backup, 'recycle')): self.addCleanup(setattr, m, n, getattr(m, n))
        exec(test_backup.STAND_INS, dict(places=places, backup=backup))
        t = self.talk(); self.yes(t, self.question(t, 'one'))
        pathlib.Path('out').mkdir(); t.do(action='exportChats', path=str(pathlib.Path('out/chats.json').resolve())); t.do(action='healthReport', id=90, path=str(pathlib.Path('out/report.txt').resolve()))
        t.do(action='backupMake', path=str(pathlib.Path('out/b.zip').resolve())); t.until(lambda p: p.get('backupBusy') is False); t.end()
        self.assertEqual(len(list(pathlib.Path('out').iterdir())), 3)
        for p in pathlib.Path('.').rglob('*'):
            if p.is_file(): self.assertNotIn(TOKEN.encode(), p.read_bytes(), p)
        with zipfile.ZipFile('out/b.zip') as z: self.assertFalse([n for n in z.namelist() if TOKEN.encode() in z.read(n)])

    def test_a_consent_that_was_taken_back_does_not_return_with_an_older_copy(self):
        for m, n in ((places, 'allowed'), (places, 'held'), (places, 'place'), (backup, 'recycle')): self.addCleanup(setattr, m, n, getattr(m, n))
        exec(test_backup.STAND_INS, dict(places=places, backup=backup))
        t = self.talk(); self.yes(t, self.question(t, 'one')); path = str(pathlib.Path('b.zip').resolve()); t.do(action='backupMake', path=path); t.until(lambda p: p.get('backupBusy') is False)
        with zipfile.ZipFile(path) as z: pathlib.Path('old.db').write_bytes(z.read('history.db'))
        held = lambda name: dict(self.rows_of(name)).get('cloud.consent')
        self.assertEqual(held('old.db'), '1', 'the copy is from the time of the consent')
        self.page(t, 'consent', on=False); t.do(action='backupRestore', path=path); t.until(lambda p: 'restoreCheck' in p); self.assertEqual(held(pathlib.Path(backup.NEW) / 'history.db'), '0')
        t.do(action='restoreCancel'); t.end(); os.replace('old.db', spare.SPARE); spare.restore(); self.assertEqual(held('history.db'), '0')

    def rows_of(self, name):
        with contextlib.closing(sqlite3.connect(name)) as db: return db.execute('select k,v from settings').fetchall()

    def test_the_health_check_names_the_cloud(self):
        t = self.talk(); said = json.dumps(self.page(t, 'list')); self.assertNotIn(TOKEN, said)
        with contextlib.closing(sqlite3.connect('history.db')) as db: self.assertIn('In the cloud', next(c for c in health.checks(db) if c['label'] == 'AI model')['detail'])

    def test_the_record_of_the_model(self):
        good = dict(runtime='cloud', model=MODEL, provider=cloud.PROVIDER)
        for entry in (good, good | dict(key='cloud:' + MODEL)): self.assertEqual(backends.fault(entry), '')
        for bad in (good | dict(model='../x'), good | dict(address='http://127.0.0.1'), good | dict(provider='Other'), dict(runtime='cloud'), good | dict(model=None)): self.assertIn('damaged', backends.fault(bad))


if __name__ == '__main__': unittest.main()
