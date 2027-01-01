"""“Do the rest” in the app: what the panel asks for, and what runs beside the window. rest.py holds the batch and its rules; the app gives the ways to the outside
(file panels, the model, the helper that reads a window, the voice), so that the same steps can be tested without any of them."""
import pathlib, re, runpy, threading, traceback, types

R = types.SimpleNamespace(**runpy.run_path(str(pathlib.Path(__file__).with_name('rest.py'))))
C, F, Bad, Refused = R.C, R.F, R.Bad, R.Refused
KINDS = ('pdf', 'txt', 'md', 'csv', 'docx', 'xlsx', 'pptx')   # what the Mac app reads. A picture has no text of its own
USUAL = re.compile(r'(?:please )?(?:name|call|rename|title) (?:these|them|all|the rest|the others|the files|my \w+)(?: files)? (?:like|the way|the same way) .*?(?:this|this one|that|here|the first(?: one)?|my example)?|', re.I)


WANTED = re.compile(r"""\W*(?:(?:please|now|can you|could you|denbox)[\s,]+)*(?:
    do\ the\ (?:rest|others)(?:\ (?:of\ (?:the|these|my)\ files|like\ this(?:\ one)?|the\ same\ way))?
  | (?:name|rename|call)\ (?:the\ (?:rest|others|other\ (?:files|ones|receipts|papers|documents))|(?:these|my|all\ (?:the|these|my))\ (?:files|receipts|papers|documents|invoices|scans|bills|letters|pdfs|statements|contracts))\ (?:like\ (?:this|that|(?:in\ )?the\ first|my\ (?:first|example))(?:\ one)?|the\ same\ way\ as\ the\ first(?:\ one)?|the\ same\ way|by\ (?:date|what\ is\ in\ them)|from\ one\ example)
  )(?:[\s,]+(?:please|now|for\ me))*\W*""", re.I | re.X)


FILES = re.compile(r'\b(?:files|receipts|papers|documents|invoices|scans|bills|letters|pdfs|statements|contracts)\b', re.I)


def wanted(text, talking=False):
    """Whether a message asks for this and for nothing else. It only opens the place where the files are chosen; nothing is read or written by it.
    talking: an ordinary answer stands before it. Then “do the rest” means that answer, unless the message names files."""
    return len(text) < 160 and bool(WANTED.fullmatch(text.strip())) and (not talking or bool(FILES.search(text)))


class Desk:
    """host: pick(kind) -> paths or None; text(path, going) -> (text of a file, what is missing of it or ''), or ValueError; later(f): f on the main thread; tell(v): to the page; model(which) -> dict(key, name, why);
    ask(prompts, model, done, status) -> stop(), with done(answers, why) on the main thread; openfile(path, bundle) -> what its window shows; reveal(path); say(text)."""
    def __init__(self, folder, host): self.x, self.h, self.busy, self.stopped, self.halt, self.which, self.report = R.Rest(folder), host, None, threading.Event(), None, '', None

    # ----- what is running
    def view(self, **more):
        v = self.x.view(); m = self.h.model(self.which); return dict(v, busy=self.busy, route=m, report=self.report, **more)

    def tell(self, **more): self.h.tell(self.view(**more))

    def begin(self, text): self.busy = dict(text=text); self.stopped = threading.Event(); self.halt = None; return self.stopped

    def end(self, mine):
        """False if this work was stopped, or something else runs now: what comes late is thrown away."""
        if self.stopped is not mine or mine.is_set(): return False
        self.busy = self.halt = None; return True

    def beside(self, text, work, done):
        """work(stop) beside the window, then done(result) on the main thread."""
        mine = self.begin(text)
        def go():
            got, why = None, ''
            try: got = work(mine)
            except (Bad, Refused, ValueError) as e: why = str(e)
            except OSError as e: why = F._said(e)
            except Exception: traceback.print_exc(); why = 'That did not work.'
            def back():
                if not self.end(mine): return
                if why: self.x.note = ''; return self.tell(error=why)
                try: done(got)
                except (Bad, Refused) as e: return self.tell(error=str(e))
                self.tell()
            self.h.later(back)
        threading.Thread(target=go, daemon=True).start()

    def stop(self):
        """Stops what runs. Copies that are being made end after the file at hand, and the panel says how far it came."""
        if not self.busy: return
        if self.busy.get('copying'): self.busy['text'] = 'Stopping after this file'; self.stopped.set(); return
        self.stopped.set(); halt, self.halt, self.busy = self.halt, None, None
        if halt: halt()

    # ----- files
    def read(self, paths, stop):
        """(source, document, text) of each file. One that cannot be read stays in the batch and says why."""
        out = []; ids = self.x.next_ids(len(paths))
        def going():
            if stop.is_set(): raise InterruptedError
        for n, p in enumerate(paths):
            going(); self.busy and self.busy.update(n=n + 1, of=len(paths)); self.h.later(lambda: self.busy and self.h.tell(dict(busy=self.busy)))
            text, cut, bad = '', '', ''
            try: s = F.seen(p)
            except Refused as e: bad = str(e); q = pathlib.Path(p); s = dict(path=str(q.absolute()), name=q.name, ext=q.suffix if re.fullmatch(r'\.\w{1,10}', q.suffix) else '', sha='', size=0, at='')
            if not bad:
                try: text, cut = self.h.text(p, going)
                except InterruptedError: raise
                except Exception as e: bad = F.unread(p, e)   # one bad file is named with its reason, and the others go on
            out.append((s, R.document(ids[n], s, text, bad, cut), R.pages(text) if text else []))
        return out

    def choose(self, more=False, paths=None):
        paths = paths or self.h.pick('files')
        if not paths: return
        if len(paths) > F.MOST: raise Bad('Choose at most %d files at a time.' % F.MOST)
        def done(rows):
            if not rows: raise Bad('Nothing was read.')
            if all(d.get('problem') for _, d, _ in rows) and not more: raise Bad('None of these files could be read. %s' % ' '.join('“%s”: %s' % (d['name'], d['problem']) if d['name'] not in d['problem'] else d['problem'] for _, d, _ in rows[:3]))
            (self.x.more if more else self.x.open)(*map(list, zip(*rows)))
            if not more and self.goal: self.x.b['goal'] = self.goal
        self.beside('Reading your files', lambda stop: self.read(paths, stop), done)

    goal = ''

    # ----- the model: only for what cannot be worked out from the files
    def model(self, prompts, text, done):
        """Asks the model on this Mac. done(answers, why it has none)."""
        m = self.h.model(self.which)
        if m.get('why') or not m.get('key'): return done({}, m.get('why') or 'No AI model on this computer is chosen.')
        mine = self.begin(text); self.busy['model'] = m['name']
        def back(answers, why):
            if not self.end(mine): return
            self.x.model = m['name'] if answers else ''
            try: done(answers, why)
            except (Bad, Refused) as e: return self.tell(error=str(e))
            self.tell()
        try: self.halt = self.h.ask(prompts, m, back, lambda t: self.busy and self.stopped is mine and (self.busy.update(text=t), self.h.tell(dict(busy=self.busy))))
        except (Bad, ValueError) as e: self.busy = None; done({}, str(e))

    def show(self, i, name):
        """The example. Then what the owner wrote beside it, then the model for words of the name that no named value of the file explains."""
        x = self.x; first = not x.b['examples']; x.example(i, name); goal = ' '.join(x.b['goal'].split()).strip(' .'); rest = re.sub(r'^.*?like (?:this|that)(?: one)?[,;.]?\s*(?:and |but )?', '', goal, flags=re.I) if first else ''
        gaps = R.loose(x.b); fixed = R.fixed(x.b) if len(x.b['docs']) > 1 else []
        def after(answers, why):
            if answers and gaps:
                before = x.b; x.b = R.take_parts(x.b, gaps, answers); x.keep(); x.shows(before)
            elif gaps: x.note = 'The words %s stand in this file, but nothing names them there, so they are written the same for every file. %s' % (' and '.join('“%s”' % g[0] for g in gaps), why)
            if fixed: x.note = (x.note + ' %s from no value in this file, so every name gets %s.' % (' and '.join('“%s”' % w for w in fixed) + (' comes' if len(fixed) == 1 else ' come'), 'it' if len(fixed) == 1 else 'them')).strip()
            if rest and not USUAL.fullmatch(rest):
                got = R.said(x.b, rest)
                if got and got['do'] == 'correct': x.correct(got['to'], got['when'], said=rest)
                elif not got: x.note = (x.note + ' I did not understand “%s”. Please answer below instead.' % rest[:80]).strip()
        if gaps: self.model(R.ask_parts(x.b, gaps), 'Looking for the same words in every file', after)
        else: after({}, '')

    def words(self, text, focus, spoken=False):
        """A finished sentence of the owner, typed or spoken. It can change the plan, never make the copies."""
        x = self.x; text = ' '.join(str(text).split())[:400]; focus = focus if any(d['id'] == focus for d in x.b['docs']) else x.focus; q = x.plan()['question'] if not x.maybe else None; got = R.said(x.b, text, focus, q)
        if not got:
            prompts, meant = R.ask_said(x.b, text)
            def done(answers, why):
                if 'use' not in answers or 'only' not in answers: raise Bad('I did not understand that%s. For example: “Use the issue date for reimbursements”, “Keep this one”, “Show me what changed”.' % (', and there is no model to ask: ' + why.rstrip('.') if why else ''))
                self.obey(R.take_said(x.b, meant, answers), text, focus)   # what a model understood is shown first, and counts after “Use it”
            if not x.b['examples'] and not x.b['base']: raise Bad('Show one example first: write a better name for one file.')
            return self.model(prompts, 'Understanding what you said', done)
        self.obey(got, text, focus)

    def obey(self, got, text, focus):
        x, do = self.x, got['do']; q = x.plan()['question']
        if do == 'answer': x.answer(got['option'])
        elif do == 'neither': raise Bad('Write the name you want for this file, or skip it.')
        elif do == 'skip':
            if q and q['real']: x.simple(C.later, q['id'])
            else: x.simple(C.skip, focus)
        elif do == 'keep': x.keep_this(focus)
        elif do == 'mine': x.note = 'Names that you wrote yourself are always kept.'
        elif do == 'show': x.note = 'The last change made %d name%s different.' % (len(x.changed), '' if len(x.changed) == 1 else 's') if x.changed else 'The last step changed no name.'
        elif do == 'why': x.focus = focus; self.look = focus
        elif do == 'back': x.back()
        elif do == 'only': x.only(got['when'])
        elif do in ('correct', 'try'): x.correct(got['to'], got['when'], got.get('item'), text, do == 'try')
        elif do == 'rest': x.note = 'Everything is ready. Press “Make the copies” when the names are right.' if not q else 'One answer is missing first.'
        elif do == 'stop': self.stop()
        self.aloud()

    look = None

    def aloud(self):
        """What the last step settled, in one sentence, if the owner wants to hear results."""
        x = self.x; p = x.plan(); n = p['counts'].get('ready', 0); left = len(p['items']) - n - p['counts'].get('duplicate', 0); self.h.say('%s %d file%s %s a name%s.' % ('That changed %d.' % len(x.changed) if x.changed else 'That changed nothing.', n, '' if n == 1 else 's', 'has' if n == 1 else 'have', ', and %d need%s you' % (left, 's' if left == 1 else '') if left else ''))

    # ----- the copies
    def make(self, shown):
        """After “Make the copies”. shown: the names that the page showed. If they are not the names of now, nothing is made."""
        x = self.x; want = x.approve()
        if shown != want: raise Bad('The names changed after they were shown. Look at them again, then press the button once more.')
        self.copies(want, 'Making the copies')

    def copies(self, want, text):
        def tell(n, of): self.busy and self.busy.update(n=n + 1, of=of); self.h.later(lambda: self.busy and self.h.tell(dict(busy=self.busy)))
        mine = self.begin(text); self.busy['copying'] = True; self.report = None
        def go():
            why = ''
            try: self.x.run(want, mine.is_set, tell)
            except Refused as e: why = str(e)
            except OSError as e: why = F._said(e) + ' Press the button again to finish, or Undo.'
            except Exception: traceback.print_exc(); why = 'That did not work. I can’t tell which copies are there; the list shows it. %s Press the button again to finish, or Undo.' % F.originals(self.x.rec)
            def back():
                if self.stopped is not mine: return
                self.busy = None; self.tell(**(dict(error=why) if why else {}))
                if not why: self.h.say(self.told())
            self.h.later(back)
        threading.Thread(target=go, daemon=True).start()

    def told(self):
        d = self.x.done; here = len(self.x.here())
        if d['undo']: return 'The copies are gone. ' + d.get('originals', '') if not here else '%d %s stayed, because you changed %s since.' % (here, 'copy' if here == 1 else 'copies', 'it' if here == 1 else 'them')
        return '%d copies are ready, and the index lists every file.' % here if d['state'] == 'done' else '%d copies are ready, but not everything worked. Its message says what is open.' % here

    def outcome(self):
        """What there is to say when it is closed, from what lies on the disk now."""
        rec = self.x.rec; n = len(self.x.here()) if rec else 0
        if not n: return 'Closed. There are no copies.' + (' ' + F.originals(rec) if rec else '')
        return '%d %s in the folder “%s”. %s' % (n, 'copy is' if n == 1 else 'copies are', pathlib.Path(rec.v['dest']).name, F.originals(rec))

    def verify(self, i, bundle):
        """Opens the index in an app that the owner chose, reads its window anew, and compares the line of one file. What the window does not show is not called right."""
        x = self.x; now = x.rec.v['now'].get(i); idx = x.rec.v['index']
        if not now or not idx: raise Bad('There is no copy and no index to look at.')
        if F.checked(x.rec)[1] != 'same': raise Bad('The index was changed or moved since DENBOX wrote it, so it is not used as proof.')
        source, name, path = C.doc_of(x.b, i)['name'], now['name'], str(pathlib.Path(x.rec.v['dest']) / idx['name'])
        def work(stop):
            app, text = self.h.openfile(path, bundle, stop); flat = lambda t: ' '.join(re.sub(r'["\u200e\u200f]', '', t).replace('\u00a0', ' ').split()); lines = [flat(l) for l in text.split('\n')]
            line = next((l for l in lines if flat(source) in l and flat(name) in l), None) or next((flat(source) + ' … ' + flat(name) for n, l in enumerate(lines) if flat(source) in l and any(flat(name) in m for m in lines[n:n + 6])), None)
            return dict(app=app, source=source, name=name, seen=bool(line), line=(line or '')[:300], read=len(text))
        self.beside('Reading the index in the other app', work, lambda got: setattr(self, 'report', got))

    # ----- the page
    def do(self, op, a):
        x = self.x; i = a.get('id'); self.look = None
        if op == 'view': return self.view()
        if op == 'stop': self.stop(); return self.view()
        if op == 'model': self.which = str(a.get('model') or ''); return self.view()
        if self.busy: raise Bad('Wait until this is done, or press Stop.')
        if op in ('choose', 'more', 'resume', 'goal', 'forget', 'bring', 'rulefile', 'discard'):
            if op == 'goal': self.goal = str(a.get('text') or '')[:400]; x.b and x.b.update(goal=self.goal)
            elif op == 'resume': x.resume(str(i)); self.report = None
            elif op == 'discard': x.discard(str(i))
            elif op == 'forget': x.forget(str(a.get('rule')))
            elif op == 'rulefile': self.h.reveal(str(x.recipe_file(str(a.get('rule'))).resolve()))
            elif op == 'bring':
                got = self.h.pick('rule')
                if got: x.bring(pathlib.Path(got[0]).read_text(encoding='utf-8')[:400000])
            else: self.goal = str(a.get('text') or self.goal)[:400]; self.report = None; self.choose(op == 'more')
            return self.view()
        if not x.b: raise Bad('Choose the files first.')
        if i is not None and op not in ('drop',): C.doc_of(x.b, i)
        if op == 'close': x.clear(); self.report = None
        elif op == 'focus': x.focus = i
        elif op == 'show': self.show(i, str(a.get('name') or '')[:300])
        elif op == 'answer': x.answer(a.get('n')); self.aloud()
        elif op == 'neither': x.answer(text=str(a.get('name') or '')[:300]); self.aloud()
        elif op == 'later': x.simple(C.later, i)
        elif op == 'skip': x.simple(C.skip, i)
        elif op == 'unskip': x.simple(C.unskip, i)
        elif op == 'name': x.name(i, str(a.get('name') or '')[:300])
        elif op == 'keep': x.keep_this(i)
        elif op == 'unlock': x.simple(C.unpin, i)
        elif op == 'number': x.simple(C.number, i)
        elif op == 'say': self.words(a.get('text') or '', i)
        elif op == 'use': x.use_maybe()
        elif op == 'leave': x.maybe = None
        elif op == 'back': x.back()
        elif op == 'drop': x.simple(C.drop, a.get('n'))
        elif op == 'learn':
            paths = self.h.pick('named')
            if paths: self.beside('Reading your earlier files', lambda stop: [d for _, d, _ in self.read(paths[:F.MOST], stop)], x.learn)
        elif op == 'remember': x.remember(str(a.get('name') or 'My rule'))
        elif op == 'rule': x.use(str(a.get('rule')))
        elif op == 'place':
            if x.here(): raise Bad('The copies are in “%s” already. Undo first, then choose another place.' % pathlib.Path(x.rec.v['dest']).name)
            got = self.h.pick('folder')
            if got: x.rec.v['dest'], x.rec.v['made'] = F.place([], got[0]), False; x.keep()
        elif op == 'make': self.make(a.get('names') if isinstance(a.get('names'), dict) else {})
        elif op == 'undo':
            if not x.rec.v['now'] and not x.rec.v['moving'] and not x.rec.v['index']: raise Bad('There is nothing to undo.')
            self.copies({}, 'Taking the copies back')
        elif op == 'rescue': x.note = 'A new copy of the original is there as “%s”. Yours was not touched.' % F.rescue(x.rec, i)
        elif op == 'reveal': self.h.reveal(x.rec.v['dest'])
        elif op == 'verify': self.verify(i, str(a.get('app') or ''))
        else: raise Bad('That was not understood.')
        return self.view(look=self.look)
