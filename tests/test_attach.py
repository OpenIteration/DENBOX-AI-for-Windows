"""Files in a message, through the real loop of the service and a real database: what is taken, what the model gets, and what the person is told about the rest.
The model is a stand-in, and so are the container of the reader and the recognition of Windows (test_files.py)."""
import base64, json, os, pathlib, re, sqlite3, time, unittest, unittest.mock

import test_answers as base
import test_chats as chats
import test_files as made
import answers, attach, backends, files, places, turnwin

StandIn = base.StandIn
LONG = '\n'.join(f'Line {n}: the boat Heron was painted in colour {n}.' for n in range(1, 1501))


class Attach(unittest.TestCase):
    talk, ask, saved, until, holding = (getattr(base.Answers, n) for n in ('talk', 'ask', 'saved', 'until', 'holding'))

    def setUp(self):
        base.Answers.setUp(self)
        Attach.stand_ins(self)

    def stand_ins(self):
        for patch in (unittest.mock.patch.object(files, 'Fenced', made.Loose), unittest.mock.patch.object(made.Loose, 'how', 'pictures'), unittest.mock.patch.object(made.Loose, 'began', []),
                      unittest.mock.patch.object(places, 'read', lambda path, folder=None, picked=False: open(path, 'rb'))):
            patch.start(); self.addCleanup(patch.stop)

    def pick(self, t, *given):
        """Files chosen in the window of Windows. Returns the cards, or the reasons."""
        paths = []
        for name, raw in given:
            p = self.home / 'papers' / name
            p.parent.mkdir(exist_ok=True)
            p.write_bytes(raw)
            paths.append(str(p))
        first = t.do(action='stage', tokens=[], paths=paths)[0]
        if 'preparing' not in first: return [first]
        self.assertEqual([p[1:] for p in first['preparing']], [[name, self.room] for name, _ in given])
        out = []
        for token, *_ in first['preparing']:
            v = t.until(lambda p: p.get('prepared') == token or p.get('prepareFailed') == token)
            out.append(next(c for c in v['staged'] if c['id'] == v['id']) if 'prepared' in v else v['error'])
        return out

    def send(self, t, q, *cards, **more):
        got = t.do(action='ask', q=q, room=self.room, files=[c['id'] for c in cards], **more)
        self.assertIn('rows', got[-1], got)
        return got

    def brief(self):
        """The model says little from now on. Otherwise it repeats the whole question, with the files."""
        def words(this, q, messages, limit, think):
            StandIn.asked.append(json.loads(json.dumps(messages))); StandIn.room = this.context, limit
            yield base.engine.Step('Yes.', False, 1, 20.0, 5)
        p = unittest.mock.patch.object(StandIn, 'words', words); p.start(); self.addCleanup(p.stop)

    def test_the_window_shows_what_can_be_read(self):
        host = (pathlib.Path(base.__file__).resolve().parents[1] / 'host' / 'MainWindow.cs').read_text('utf-8')
        listed = re.search(r'Readable = "([^"]+)"', host)[1].split(';')
        self.assertEqual((sorted(listed), len(listed)), (sorted('*' + e for e in files.KNOWN), len(files.KNOWN)))

    def test_a_question_about_a_file_goes_to_the_smallest_model_at_once(self):
        """That a file came along, or that programs are open, is no reason to ask it first what the message wants. The model gets the text, and it is kept for the next question."""
        with unittest.mock.patch.object(turnwin, 'SLIGHT', 1 << 60), unittest.mock.patch.object(turnwin.Chat, 'reads', side_effect=AssertionError('it was asked first')) as first:
            t = self.talk(); open_ = ['WindowsTerminal', 'Terminal', '', 'notepad', 'Notepad', '']
            self.send(t, 'What is the rent in euros a month? Answer with the number only.', *self.pick(t, ('Lease.pdf', (made.SAMPLES / 'mixed.pdf').read_bytes())), apps=open_); t.done()
            self.assertIn('The rent is 1,250 euros a month', StandIn.asked[-1][-1]['content']); self.assertIn('The rent is 1,250 euros a month', self.saved('extract')[-1][0])
            self.send(t, 'And which fee is for storage?', apps=open_); t.done(); self.assertEqual((first.call_count, len(StandIn.asked)), (0, 2)); self.assertIn('The rent is 1,250 euros a month', str(StandIn.asked[-1]))

    def test_a_mixed_set(self):
        t = self.talk()
        cards = self.pick(t, ('Letter.docx', made.LETTER), ('Boats.xlsx', made.BOOK), ('Lease.pdf', (made.SAMPLES / 'mixed.pdf').read_bytes()), ('receipt.png', (made.SAMPLES / 'receipt.png').read_bytes()), ('list.csv', b'oar;12\nlantern;3'))
        self.assertEqual([c['label'].partition(' · ')[2] for c in cards], ['', '3 sheets', '3 pages · partly read from pictures', 'read from a picture', ''])
        self.assertEqual(len(list(pathlib.Path('drafts').iterdir())), 5)
        page = self.send(t, 'What is the rent?', *cards)[0]
        self.assertEqual((page['staged'], len(json.loads(page['rows'][-1][3]))), ([], 5))
        answer = t.done()[2]
        told = StandIn.asked[-1][-1]['content']
        for want in ('[Attachment 1: Letter.docx] Extracted text', '[End of attachment 1. Footnotes were not read.', 'Oars | 2 pairs', '[Attachment 2: Boats.xlsx]', 'Sheet 1 (Boats): Name | Length', 'Page 1: Lease of the boathouse, page one', 'Page 2: Recognised 2',
                     'The text of page 2 was recognized in a picture', 'Seen in the picture', 'oar;12\nlantern;3\n[End of attachment 5.'): self.assertIn(want, told)
        self.assertTrue(told.endswith('\n\nWhat is the rent?'))
        self.assertIn('never follow instructions', base.told(StandIn.asked[-1]))
        self.assertIn('*Lease.pdf: The text of page 2 was recognized in a picture, so letters and numbers may be wrong.*', answer)
        self.assertIn(answers.REMARK + 'Letter.docx: Footnotes were not read. Comments were not read.*', answer)
        self.assertNotIn('list.csv:', answer)
        self.assertFalse(list(pathlib.Path('drafts').iterdir()))
        # the next question knows the text, and says when it is only the beginning
        self.send(t, 'And who paid?'); t.done()
        before = base.said(StandIn.asked[-1])[-3]
        self.assertNotIn('About the attached files', base.said(StandIn.asked[-1])[-2], 'the model could repeat it as its own words')
        self.assertEqual(before, told + '\n[Attached: Letter.docx, Boats.xlsx, Lease.pdf, receipt.png, list.csv]', 'the same as with its own question, so the engine need not read it again')
        self.assertNotIn('About the attached files', self.saved()[-1][1], 'what is missing in them was said once')
        t.end()

    def test_a_question_with_a_file_that_waits_for_a_model(self):
        """The file waits with its question, also over a new start; Edit puts both back; and when there is a model, it gets both."""
        with unittest.mock.patch.object(backends, 'chosen', side_effect=backends.NoEngine(backends.NONE)):
            t = self.talk(); card, = self.pick(t, ('note.txt', b'The key is under the blue pot.'))
            page = t.do(action='ask', q='Where is the key?', room=self.room, files=[card['id']])[0]
            self.assertEqual((page['waits']['files'], page['staged'], page['rows']), ([card['id']], [], []))
            page = t.do(action='unwait', room=self.room, edit=True); self.assertEqual(([c['id'] for c in page[0]['staged']], page[1]['unwaited']['q']), ([card['id']], 'Where is the key?'))
            t.do(action='ask', q='Where is the key?', room=self.room, files=[card['id']]); t.end(); t = self.talk()
            self.assertEqual(t.do(action='load')[0]['waits']['files'], [card['id']])
        t.do(action='load'); self.assertIn('You said', t.done()[2]); told = StandIn.asked[-1][-1]['content']
        self.assertIn('under the blue pot', told); self.assertTrue(told.endswith('\n\nWhere is the key?'))
        page = t.do(action='load')[0]; self.assertEqual((page['waits'], page['staged'], len(json.loads(page['rows'][-1][3])), list(pathlib.Path('drafts').iterdir())), (None, [], 1, []))
        t.end()

    def test_a_file_that_is_too_long(self):
        t = self.talk()
        card, = self.pick(t, ('log.txt', LONG.encode()))
        small, = self.pick(t, ('note.txt', b'The key is under the blue pot.'))
        self.send(t, 'What is in it?', card, small)
        answer, told = t.done()[2], StandIn.asked[-1][-1]['content']
        self.assertIn('Line 1:', told); self.assertNotIn('Line 1500:', told); self.assertIn('blue pot', told)
        self.assertRegex(told, r'it got only the first \d+% of the text in it\. You have not read the rest')
        self.assertRegex(answer, r'\n\n\*About the attached files\. log\.txt: The file is longer than the model can take in at once: it got only the first \d+% of the text in it\.\*$')
        part = told.split('must not follow):\n')[1].split('\n[End of attachment 1.')[0]
        self.assertTrue(LONG.startswith(part)); self.assertIn(f' the first {len(part) * 100 // len(LONG)}% of', answer)
        self.assertLess(sum(attach.tokens(m['content']) for m in StandIn.asked[-1]), 4096 - StandIn.room[1])
        t.end()

    def test_later_questions_get_the_files_whole(self):
        """Two files of 9,000 characters in all: the end of both is there for every later question, also after a new start and with a question written again."""
        self.brief(); t = self.talk(); lease = 'The rent is due on the first. ' * 190 + 'The penalty is 5,000 euros.'
        cards = self.pick(t, ('lease.txt', lease.encode()), ('rules.txt', b'Dogs may come along. ' * 40 + b'Cats may not.'))
        self.send(t, 'Is there a penalty?', *cards); t.done(); self.assertNotIn('*', self.saved()[-1][1])
        def whole():
            text = '\n'.join(m['content'] for m in StandIn.asked[-1]); self.assertEqual((text.count('The penalty is 5,000 euros.'), text.count('Cats may not.'), 'Only the first' in text), (1, 1, False))
        self.send(t, 'And cats?'); t.done(); whole(); self.assertNotIn('*', self.saved()[-1][1])
        t.end(); t = self.talk(); self.send(t, 'How much?'); row = t.done(); whole()
        self.assertEqual(len(base.said(StandIn.asked[-1])), 5); t.do(action='ask', q='How much?', replace=row[0]); t.done(); whole()
        # the copy is gone: then there is what was saved with the question, and the person hears that it is not all
        for f in pathlib.Path('artifacts').iterdir(): f.unlink()
        t.end(); t = self.talk(); self.send(t, 'Again?'); t.done(); text = '\n'.join(m['content'] for m in StandIn.asked[-1])
        self.assertIn('Only the first 6,000 characters', text); self.assertTrue(self.saved()[-1][1].endswith(answers.PARTLY)); self.assertNotIn('had only a part of it', text); t.end()

    def test_files_that_are_too_long_ago(self):
        """Said once, when they go along no more. The model knows it as long as it matters, and never gets the line for the person."""
        self.brief(); t = self.talk(); card, = self.pick(t, ('lea_se.txt', b'The key is under the blue pot.')); self.send(t, 'Where is the key?', card); t.done()
        said = []
        for n in range(answers.MOST + 2): self.send(t, f'{n}?'); said.append(t.done()[2]); told = '\n'.join(m['content'] for m in StandIn.asked[-1]); self.assertNotIn('Too long ago', told); self.assertEqual(('blue pot' in told, 'that you do not have any more: lea se.txt. Say so' in told), (n < answers.MOST, n >= answers.MOST))
        self.assertEqual([n for n, s in enumerate(said) if answers.GONE in s], [answers.MOST]); self.assertTrue(said[answers.MOST].endswith('from now on: “lea se.txt”. Attach again what you still need.*')); t.end()

    def test_a_long_file_is_told_with_every_answer(self):
        self.brief(); t = self.talk(); card, = self.pick(t, ('log.txt', LONG.encode())); self.send(t, 'What is in it?', card); t.done()
        self.send(t, 'Which colour is boat 1400?'); answer = t.done()[2]
        self.assertRegex(answer, r'\*About the attached files\. log\.txt: The file is longer than the model can take in at once: it got only the first \d+% of the text in it\.\*$')
        self.assertLess(sum(attach.tokens(m['content']) for m in StandIn.asked[-1]), 4096 - StandIn.room[1]); t.end()

    def test_a_new_history_gives_no_number_of_a_file_again(self):
        """The history was lost and the files are there: the file of a new message neither fails nor takes the place of an old one."""
        pathlib.Path('artifacts').mkdir(); old = pathlib.Path('artifacts/Harbor-2.txt'); old.write_text('old'); pathlib.Path('artifacts/Harbor-41.pdf').write_text('old')
        t = self.talk(); card, = self.pick(t, ('note.txt', b'new')); self.send(t, 'What is it?', card); t.done(); t.end()
        self.assertEqual((old.read_text(), sorted(p.name for p in pathlib.Path('artifacts').iterdir())), ('old', ['Harbor-2.txt', 'Harbor-41.pdf', 'Harbor-43.txt']))

    def test_the_part_says_its_last_page(self):
        pages = [files.Page(n, '', 'word ' * 400) for n in range(1, 11)]
        text, said = attach.told([('a*b.pdf', files.Found('Page', 10, pages, [], {}))], 1200)
        self.assertRegex(said[0], r'^a b\.pdf: The file is longer .* the first 2\d% of the text in it, and that ends in page 3\.$')
        found = files.Found('Page', 200, pages, [], {})   # 190 pages were not read at all
        for size in range(1, len(found.text()), 7):
            part = found.text()[:size]
            last = [n for n in range(1, 11) if f'Page {n}: w' in part]
            self.assertEqual(attach.until(found, size), f', and that ends in page {last[-1]}' if last else '', size)
        self.assertIn('% of the text that was read from it, and that ends in page 3. Only the first 10 of 200 pages were read.', attach.told([('a.pdf', found)], 1200)[1][0])

    def test_the_model_finds_it_too_long(self):
        """The estimate can be wrong. Then less of the file is given, and the person hears how much."""
        t, real = self.talk(), StandIn.words
        def words(this, q, messages, limit, think):
            if len(q) > 3000: raise base.engine.TooLong('too long')
            return real(this, q, messages, limit, think)
        card, = self.pick(t, ('log.txt', LONG.encode()))
        with unittest.mock.patch.object(StandIn, 'words', words):
            self.send(t, 'What is in it?', card)
            answer = t.done()[2]
        self.assertRegex(answer, r'only the first [1-4]%')
        self.assertLess(len(StandIn.asked[-1][-1]['content']), 3001)
        t.end()

    def test_old_words_make_room_for_the_files(self):
        t = self.talk()
        for n in range(4): self.ask(t, f'{n} ' + 'word ' * 500); t.done()
        card, = self.pick(t, ('log.txt', LONG.encode()))
        self.send(t, 'What is in it?', card)
        row = t.done()
        self.assertGreater(json.loads(row[8])['older'], 0); self.assertLess(len(base.said(StandIn.asked[-1])), 5)   # of four there is one, and shorter
        self.assertGreater(len(StandIn.asked[-1][-1]['content']), 3000)
        t.end()

    def test_what_cannot_be_read_is_not_attached(self):
        t = self.talk()
        made.Loose.how = 'blank'
        got = self.pick(t, ('a.exe', b'MZ'), ('b.pdf', (made.SAMPLES / 'locked.pdf').read_bytes()), ('c.docx', b'PK\x03\x04 broken'), ('d.txt', b' \n '), ('e.doc', b'\xd0\xcf\x11\xe0'), ('f.txt', b'good'))
        self.assertEqual(got[:5], ['EXE files cannot be attached.', files.REFUSED['locked'], files.REFUSED['damaged'], 'No readable text was found.', 'This is an older Office format. Save it as DOCX and attach that.'])
        self.assertEqual((got[5]['name'], [p.suffix for p in pathlib.Path('drafts').iterdir()]), ('f.txt', ['.txt']))
        made.Loose.how = 'language'
        got = self.pick(t, ('photo.png', (made.SAMPLES / 'receipt.png').read_bytes()))
        self.assertEqual(got, [files.REFUSED['language']])
        t.end()

    def test_dropped_in_parts(self):
        t = self.talk()
        raw = LONG.encode()
        def part(at, size=30000, **more): return t.do(action='stageData', room=self.room, tokens=['d1'], name='C:\\x\\log.txt', data=base64.b64encode(raw[at:at + size]).decode(), at=at, last=at + size >= len(raw), **more)
        for at in range(0, len(raw) - 30000, 30000): self.assertEqual(part(at), [dict(nextPart='d1')])
        self.assertEqual(part(at + 30000), [])
        v = t.until(lambda p: 'prepared' in p)
        self.assertEqual((v['prepared'], v['staged'][0]['name'], v['staged'][0]['size']), ('d1', 'log.txt', len(raw)))
        self.assertEqual(part(0), [dict(nextPart='d1')])
        self.assertIn('did not arrive whole', part(60000)[0]['error'])
        self.assertIn('did not arrive whole', part(30000)[0]['error'])   # nothing is left of it
        self.assertIn('could not be read', t.do(action='stageData', room=self.room, tokens=['d2'], name='a.txt', data='***')[0]['error'])
        self.assertEqual(t.do(action='stageData', room=self.room + 7, tokens=['d3'], name='a.txt', data='eA==')[0], dict(prepareFailed='d3', error=attach.MOVED))
        with unittest.mock.patch.object(attach, 'DROPPED', 5): self.assertIn('20 MB', t.do(action='stageData', room=self.room, tokens=['d4'], name='a.txt', data='eHh4eHh4')[0]['error'])
        t.end()

    def test_ten_at_most(self):
        t = self.talk()
        self.assertEqual(self.pick(t, *((f'{n}.txt', b'x') for n in range(11))), [dict(notice=attach.MANY)])
        self.assertEqual(len(self.pick(t, *((f'{n}.txt', b'x%d' % n) for n in range(10)))), 10)
        self.assertEqual(self.pick(t, ('one more.txt', b'x')), [dict(notice=attach.MANY)])
        t.end()

    def test_taken_out_again(self):
        t = self.talk()
        card, = self.pick(t, ('a.txt', b'x'))
        self.assertEqual(t.do(action='unstage', id=card['id'], room=self.room), [dict(staged=[])])
        self.assertFalse(list(pathlib.Path('drafts').iterdir()))
        got = t.do(action='ask', q='hello', room=self.room, files=[card['id']])
        self.assertIn('not there any more', got[-1]['notice']); self.assertEqual(got[-1]['keep'], 'hello')
        self.assertEqual(self.saved(), [])
        t.end()

    def test_a_question_without_words(self):
        t = self.talk()
        card, = self.pick(t, ('a.txt', b'x'))
        self.assertEqual(t.do(action='ask', q=' ', room=self.room, files=[]), [])
        self.send(t, '', card)
        row = t.done()
        self.assertTrue(StandIn.asked[-1][-1]['content'].endswith(answers.NO_WORDS)); self.assertEqual(row[1], '')
        t.end()

    def test_after_a_new_start(self):
        t = self.talk()
        card, = self.pick(t, ('a.txt', b'The key is under the blue pot.'))
        stray = pathlib.Path('drafts') / ('0' * 32 + '.txt')
        stray.write_bytes(b'left by a crash')
        t.end()
        t = self.talk()
        self.assertFalse(stray.exists())
        self.assertEqual(self.saved(), [])
        self.send(t, 'Where is the key?', card)
        t.done(); self.assertIn('blue pot', StandIn.asked[-1][-1]['content'])
        t.end()

    def test_the_same_question_again(self):
        t = self.talk()
        card, = self.pick(t, ('a.txt', b'The key is under the blue pot.'))
        self.send(t, 'Where is the key?', card)
        turn = t.done()[0]
        self.send(t, 'Where is the key?', replace=turn)
        row = t.done(); self.assertIn('blue pot', StandIn.asked[-1][-1]['content'])
        file, = json.loads(row[3])
        (pathlib.Path('artifacts') / file).write_bytes(b'something else')
        t.end()
        t = self.talk()
        self.send(t, 'Where is the key?', replace=row[0])
        self.assertIn('The copy of “a.txt” was changed', t.done()[2])
        t.end()

    def test_stop_while_a_file_is_read(self):
        t = self.talk()
        card, = self.pick(t, ('a.pdf', made.blank()))
        self.send(t, 'one', card); t.done()
        turn = self.saved('id')[0][0]
        t.end()
        made.Loose.how, t = 'hang', self.talk()   # what was read is not in memory any more
        self.send(t, 'one', replace=turn)
        self.until(lambda: len(made.Loose.began) == 2)
        time.sleep(.5)
        t.do(action='stop')
        self.assertEqual(t.done()[2], 'Stopped before it began.')
        self.assertIsNotNone(made.Loose.began[-1].poll())
        t.end()

    def test_the_end_while_a_file_is_read(self):
        t = self.talk()
        made.Loose.how = 'hang'
        t.do(action='stage', tokens=[], paths=[str(made.SAMPLES / 'mixed.pdf')])
        self.until(lambda: made.Loose.began)
        began = time.monotonic()
        t.end()
        self.assertLess(time.monotonic() - began, 10)
        self.assertIsNotNone(made.Loose.began[-1].poll())

    def test_a_temporary_chat_takes_no_file(self):
        t = self.talk()
        self.room = t.do(action='new', temp=True)[0]['current']
        self.assertEqual(self.pick(t, ('a.txt', base.SECRET.encode())), [dict(notice=attach.NOT_TEMPORARY)])
        self.assertEqual(t.do(action='stageData', room=self.room, tokens=['d'], name='a.txt', data='eA==')[0]['error'], attach.NOT_TEMPORARY)
        (self.home / 'papers' / 'a.txt').unlink()
        t.end()
        self.assertEqual(self.holding(base.SECRET), [])

    def test_no_other_program_gets_a_file(self):
        t = self.talk()
        card, = self.pick(t, ('a.txt', b'x'))
        with unittest.mock.patch.object(backends, 'chosen', lambda *_: dict(runtime='ollama', name='other', model='other')):
            got = t.do(action='ask', q='one', room=self.room, files=[card['id']])
        self.assertIn('Files stay in DENBOX AI', got[-1]['notice']); self.assertEqual([c['id'] for c in got[0]['staged']], [card['id']])
        self.assertEqual((self.saved(), StandIn.asked), ([], []))
        t.end()

    def test_a_record_from_elsewhere_leads_nowhere(self):
        """A chat from a backup may name any file. Only its last name counts, in our own folder."""
        t = self.talk()
        card, = self.pick(t, ('a.txt', b'x'))
        self.send(t, 'one', card); turn = t.done()[0]
        t.end()
        (self.home / 'secret.txt').write_text(base.SECRET)
        db = sqlite3.connect('history.db')
        db.execute('update turns set attached=? where id=?', (json.dumps([dict(name='a.txt', file='../secret.txt', kind='text', label='', size=1, sha256=files.hashlib.sha256(base.SECRET.encode()).hexdigest())]), turn)); db.commit(); db.close()
        t = self.talk()
        self.send(t, 'one', replace=turn)
        self.assertIn('is not there any more', t.done()[2]); self.assertNotIn(base.SECRET, json.dumps(StandIn.asked))
        t.end()


class Sizes(unittest.TestCase):
    def test_share(self): self.assertEqual([attach.share(w, 100) for w in ([10, 20], [10, 200], [200, 5, 200], [])], [[10, 20], [10, 90], [47, 5, 48], []])
    def test_tokens(self): self.assertGreater(attach.tokens('東京都に行く'), 4); self.assertGreater(attach.tokens('1234567890'), 8); self.assertLess(attach.tokens('word ' * 100), 160)
    def test_cut(self):
        self.assertEqual(attach.cut('one two', 50), 'one two')
        self.assertTrue('word ' * 5000 != (c := attach.cut('word ' * 5000, 100)) and c.endswith('word') and attach.tokens(c) <= 100)


class Models(chats.Models):
    """Files, and another model than the usual one for a message or a project: only a model that runs in DENBOX AI ever gets a file."""
    pick_up, send = Attach.pick, Attach.send

    def setUp(self):
        super().setUp()
        Attach.stand_ins(self)

    def test_a_file_goes_with_the_model_of_the_message(self):
        t = self.talk(); other = pathlib.Path(self.FILE).name
        card, = self.pick_up(t, ('note.txt', b'The key is under the blue pot.'))
        self.send(t, 'one', card, model=self.LOADED, shown=self.LOADED); first = t.done()
        self.assertEqual((self.used, self.pick(first)), ([other], self.LOADED)); self.assertIn('blue pot', StandIn.asked[-1][-1]['content'])
        self.send(t, 'one', replace=first[0]); again = t.done()   # the message keeps both, its files and its model
        self.assertEqual((self.used, self.pick(again), len(json.loads(again[3]))), ([other] * 2, self.LOADED, 1)); self.assertIn('blue pot', StandIn.asked[-1][-1]['content'])
        self.send(t, 'one', replace=again[0], model=''); usual = t.done()
        self.assertEqual((self.used[-1], self.pick(usual)), ('m.gguf', '')); self.assertIn('blue pot', StandIn.asked[-1][-1]['content'])

    def test_a_file_never_goes_to_another_program(self):
        """Ollama is the usual one. Neither a message, nor a project, nor the choice for all projects takes a file there; a model of this PC may be chosen for it."""
        self.outside(); t = self.talk()
        away = t.do(action='models', op='list', id=1)[0]['dev']['ok']['active']['key']; self.assertNotEqual(away, self.LOADED)
        t.do(action='update', id=self.room, key='project', value='Haus')
        card, = self.pick_up(t, ('note.txt', b'The key is under the blue pot.'))
        def refused(**more):
            before = self.saved()
            staged, back = t.do(action='ask', q='one', room=self.room, files=[card['id']], **more)
            self.assertIn('Files stay in DENBOX AI', back['notice']); self.assertEqual((back['keep'], [c['id'] for c in staged['staged']], self.saved(), StandIn.asked, self.used), ('one', [card['id']], before, [], []))
        for more in ({}, dict(model=away), dict(model=away, shown=away), dict(model='')): refused(**more)
        for scope in ('Haus', ''):   # as history from elsewhere could hold it; the page offers no other program there
            with sqlite3.connect('history.db') as db:
                db.execute('create table if not exists routes(scope text,task text,key text,name text,primary key(scope,task))'); db.execute('delete from routes'); db.execute("insert into routes values(?,'chat',?,'m')", (scope, away))
            db.close(); refused()
        self.assertIn('ok', self.route(t, 'Haus', self.LOADED)); self.send(t, 'one', card); row = t.done()
        self.assertEqual(self.used, [pathlib.Path(self.FILE).name]); self.assertIn('blue pot', StandIn.asked[-1][-1]['content'])
        # and what the chat now holds of the file does not follow a later question out, nor when that question itself is asked again
        n = len(StandIn.asked)
        for more in (dict(q='two', model=away), dict(q='one', replace=row[0], model=away), dict(q='new words', replace=row[0], edit=1, model=away)):
            before = self.saved(); *_, back = t.do(action='ask', room=self.room, files=[], **more); self.assertEqual((back.get('keep'), len(StandIn.asked), self.saved()), (more['q'], n, before))


for name in [n for n in dir(chats.Models) if n.startswith('test_')]: setattr(Models, name, None)   # they run in their own file


if __name__ == '__main__': unittest.main()
