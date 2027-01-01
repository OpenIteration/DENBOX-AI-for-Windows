"""What a lookup of an ordinary message starts with, through the real loop of the service: what is private in the whole chat, what is never searched for, and whether the person wants nothing looked up.
The model and the search are made up; nothing goes online. The wordings are those of the Mac app (upstream/tests/test_beforelookup.py)."""
import ast, functools, json, pathlib, re, sys, threading, unittest, unittest.mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / 'service'), str(ROOT / 'tests')]
import test_turnwin
import engine, turnwin
from test_answers import StandIn

ASKS, WORDS = 'What are the latest treatments now?', 'Mara sarcoidosis methotrexate newest treatment'
FILE = ('What does the letter say?', 'It says that Mara has sarcoidosis.')
QUIET = [('And what does that mean?', 'It is a disease of the lungs.'), ('Thank you', 'You are welcome.')]
TALK = [('And what does that mean?', 'It is a disease of the lungs that Mara was treated for.'), QUIET[1]]
BEFORE = dict(attached=(*FILE, dict(attached='[{"name":"letter.pdf","file":"a.pdf","kind":"text"}]', extract='Mara, sarcoidosis, methotrexate')), text=(*FILE, dict(extract='Mara, sarcoidosis, methotrexate')),
              read=('Read letter.pdf', 'Mara has sarcoidosis.', dict(kind='import')), edited=('My edited version of letter.txt', 'Saved as a new version.', dict(kind='edit')),
              documents=('What do my papers say?', 'Mara has sarcoidosis [1].\n\n**Sources**\n\n- [1] letter.pdf, page 1'),
              task=('Look into my mail', 'Mara wrote.', dict(kind='agent', stats='{"run": 7}')))   # a task in another program
A = 'abcdefghijklmnopqrstuvwxyz'
KEYS = ('sk-ant-api03-' + A[:20] + '-X', 'ghp_' + A + 'ABCDEFGHIJ', 'AKIA' + 'ABCDEFGHIJKLMNOP', 'xoxb-' + A, 'DB_PASS=' + A, 'Kennwort: Sommerwind', 'npm_' + A + 'ABCDEFGHIJ', 'my wifi password is Hunter2x')   # none of them opens anything


def wordings():
    """The lists of the Mac's test: sentences that ask for no lookup, sentences that only speak of the internet, and those that may be either."""
    text, names = (ROOT / 'upstream' / 'tests' / 'test_beforelookup.py').read_text('utf-8'), {}
    for n in ast.parse(text).body:
        at = n.targets[0] if isinstance(n, ast.Assign) else n.target if isinstance(n, ast.AugAssign) else None
        if isinstance(at, ast.Name) and at.id in ('NOT', 'WRAPPED', 'MORE', 'SPEAKS', 'DOUBT'): exec(ast.get_source_segment(text, n), names)
    return names['NOT'] + names['WRAPPED'], names['SPEAKS'], names['DOUBT']


class Web:
    """The search: it writes down what reaches it."""
    where, general, last, got, services, missing, companies = 'Made-up search', True, [], [], [], {}, []
    def search(self, words): Web.got.append(words); return []
    def clean(self, address): return ''


class Lookups(test_turnwin.Chat):
    """Only the tests of this class run here, see the end."""
    def setUp(self):
        super().setUp(); Web.got = []; self.chats, self.words, made, said = [], WORDS, turnwin.Chat, StandIn.stream
        def stream(this, messages, limit, think=False, **how):
            schema = how.get('schema') or {}
            if 'anyOf' not in schema: yield from said(this, messages, limit, think, **how); return
            kinds = {f['properties']['kind']['const']: f for f in schema['anyOf']}; now = 'search' if 'search' in kinds and not self.searched else 'answer'; self.searched = True   # the next step: one search with these words, then the answer
            yield engine.Step(json.dumps(dict(kind=now, revision=kinds[now]['properties']['revision']['const'], **(dict(words=self.words) if now == 'search' else {}))), False, 1, 20.0, 5)
        for thing, name, new in ((StandIn, 'stream', stream), (turnwin, 'Chat', lambda *a, **k: self.chats.append(made(*a, web=Web, **k)) or self.chats[-1])):
            p = unittest.mock.patch.object(thing, name, new); p.start(); self.addCleanup(p.stop)

    def on(self, do):
        """Does something on the first thread of the service."""
        done, got = threading.Event(), []
        def run(): got.append(do(self.chats[-1])); done.set(); return []
        self.chats[-1].later(run); self.assertTrue(done.wait(20)); return got[0]

    def chat(self, t, *before):
        """A new chat with these messages, and lookups that ask only where they must."""
        self.room = t.do(action='new', project='')[0]['current']
        def fill(c):
            for q, a, *more in before:
                i = c.store.insert(q)
                for k, v in dict(response=a, **(more[0] if more else {})).items(): c.store.db.execute('update turns set %s=? where id=?' % k, (v, i))
            c.store.db.commit(); c.store.setting('chat.web', 'Always')
        self.on(fill)

    def sent(self, t, q, words=WORDS):
        """What reached the search for this message without a question, and what the person was asked instead."""
        self.words, self.searched, Web.got = words, False, []; self.ask(t, q)
        page = t.until(lambda p: Web.got or p.get('rows') and p['rows'][-1][2] or (p.get('agent') or {}).get('live') and p['agent']['live']['waiting'])
        t.steps.insert(0, page)
        w = ((page.get('agent') or {}).get('live') or {}).get('waiting'); got = list(Web.got)
        if w: self.decide(t, w, ok=False)
        t.done(); self.assertEqual(Web.got, got, 'and nothing after a no'); return got, w

    def test_look_it_up_is_an_order(self):
        """The model says that it can answer the question by itself. “Look it up” does not leave that to the model."""
        StandIn.needs = 'answer'; t = self.talk(); self.chat(t); q = 'Is the pharmacy still open?'
        self.ask(t, q); t.done(); self.assertEqual(Web.got, []); self.assertEqual(self.sent(t, 'look it up', 'pharmacy opening hours'), (['pharmacy opening hours'], None))

    def test_an_answer_that_says_it_looked_is_looked_up(self):
        StandIn.needs = 'answer'; t = self.talk(); self.chat(t)
        with unittest.mock.patch.object(StandIn, 'words', lambda this, q, ms, limit, think: iter([engine.Step('I searched the web and found that it is open until nine.', False, 1, 20.0, 5)])):
            self.assertEqual(self.sent(t, 'Is the pharmacy still open?', 'pharmacy opening hours'), (['pharmacy opening hours'], None))

    def test_what_came_from_files_counts_in_the_whole_chat(self):
        t = self.talk()
        for name, first in BEFORE.items():
            for n in (0, 1, 3, 9):
                with self.subTest(name, messages=n): self.chat(t, first, *(TALK * 5)[:n]); got, w = self.sent(t, ASKS); self.assertEqual(got, []); self.assertTrue(w)

    def test_an_ordinary_chat_searches_as_before(self):
        t = self.talk(); self.chat(t, *TALK, ('Read web page https://a.example/', 'A page.', dict(kind='import'))); got, w = self.sent(t, ASKS, 'newest treatments sarcoidosis'); self.assertEqual((got, w), (['newest treatments sarcoidosis'], None))
        self.chat(t, BEFORE['attached']); self.chat(t, *QUIET); self.assertEqual(self.sent(t, ASKS)[0], [WORDS], 'the file of another chat is none of this one')
        self.assertEqual(self.sent(t, 'And which clinics have that now?', 'clinics methotrexate'), (['clinics methotrexate'], None), 'what went to the web before is no reason to ask')

    def test_also_when_the_message_with_the_file_is_gone(self):
        t = self.talk(); first = lambda: t.do(action='load')[0]['rows'][0][0]
        for name in ('attached', 'read', 'edited', 'documents'):
            for how in ('deleted', 'branch', 'copy'):
                with self.subTest(name, how=how):
                    self.chat(t, BEFORE[name], *QUIET)
                    if how == 'deleted': t.do(action='deleteMessage', id=first())
                    else: self.room = t.do(**(dict(action='duplicate', id=self.room) if how == 'copy' else dict(action='branch', id=t.do(action='load')[0]['rows'][-1][0])))[0]['current']
                    got, w = self.sent(t, ASKS); self.assertEqual(got, []); self.assertTrue(w)
        self.chat(t, BEFORE['attached'], *QUIET); t.do(action='deleteMessage', id=first()); t.end()
        t = self.talk(); self.room = t.do(action='load')[0]['current']; got, w = self.sent(t, ASKS); self.assertEqual(got, []); self.assertTrue(w, 'and after the app was closed')

    def test_words_of_earlier_messages_are_asked_about(self):
        t = self.talk(); self.chat(t, ('My neighbour Weber works at Nordbau.', 'Noted.')); got, w = self.sent(t, 'What notice period applies now?', 'Weber Nordbau notice period'); self.assertEqual(got, [])
        self.assertIn('stand earlier in this chat', json.dumps(w)); self.assertIn('Nordbau', json.dumps(w))
        self.chat(t, ('My neighbour Weber works at Nordbau.', 'Noted.')); self.assertEqual(self.sent(t, 'What is new about Nordbau now?', 'Nordbau news'), (['Nordbau news'], None), 'a word of the message itself')

    def test_a_key_is_never_searched_for(self):
        t = self.talk()
        for key in KEYS:
            with self.subTest(key[:7]): self.chat(t, *TALK); self.assertEqual(self.sent(t, 'Why do I get this error now?', 'error 401 ' + key), ([], None))
        self.chat(t, *TALK); self.assertEqual(self.sent(t, 'Why has it expired now?', 'GitHub token expired')[0], ['GitHub token expired'])

    def test_nothing_is_looked_up_if_the_person_says_so(self):
        (no, speaks, doubt), quick = wordings(), turnwin.TURN['quick']; self.assertGreater(min(map(len, (no, speaks, doubt))), 80)
        self.assertEqual([q for q in no if quick(q) != 'local' or quick(q, after=True) != 'local'], []); self.assertEqual([q for q in speaks + doubt if quick(q) == 'local'], [])
        self.assertEqual([q for q in doubt if not turnwin.TURN['unsure'](q)], [])
        t = self.talk(); self.chat(t, *TALK); StandIn.first = []; got, w = self.sent(t, 'No web search, who is the pope now?'); self.assertEqual((got, w), ([], None))
        for ms in StandIn.first:   # the model on this PC may be asked what the message wants, and then no way that leaves the PC stands there
            can = re.search(r'POSSIBLE NOW: (.*)', ms[-1]['content'])[1].split(', '); self.assertIn('answer', can); self.assertFalse({'web', 'buy', 'form', 'watch', 'further'} & set(can), can)
        self.assertIn('*Nothing was looked up, because your message seems to ask for that. This is only what the model knows.*', self.saved('response')[-1][0])
        self.chat(t, *QUIET); got, w = self.sent(t, 'Can you manage without the internet? Who owns Volvo now?', 'Volvo owner'); self.assertEqual((got, w['kind']), ([], 'chatweb')); self.assertIn('may ask that nothing is looked up', w['note'])


def load_tests(loader, *_): return unittest.TestSuite(Lookups(n) for n in sorted(vars(Lookups)) if n.startswith('test_'))


if __name__ == '__main__': unittest.main()
