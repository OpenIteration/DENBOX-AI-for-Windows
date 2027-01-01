"""Puts an ordinary message that needs something current (turn.py) into the place of the agent (agent.py): one thing at a time, one Stop, one Pause, one way to ask, one record.
Its message stays an ordinary one with one answer. All but the thread of a turn runs on the main thread of the app.

What is kept for the next message (facts, limits, addresses that were read) lies in checkpoints/<number>/turn.json and is erased with the message."""
import json, pathlib, re, runpy, threading, time, traceback, types, urllib.parse
P = pathlib.Path
HERE = P(__file__).resolve().parent
TURN, WORK = runpy.run_path(str(HERE / 'turn.py')), runpy.run_path(str(HERE / 'work.py'))
MODE, STATE = 'Chat', 'turn.json'
OPS = ('turnopen', 'turnshow', 'turnfacts', 'turnweb', 'watchstop', 'tabset', 'tabvisit')
stamp = TURN['E']['stamp']


def noted(state, steps):
    """The record under an answer, for copying and for later: the places it stands on."""
    kept = next((s['sources'] for s in steps or [] if s.get('sources') is not None), [])
    return [dict(text='%d source%s checked' % (len(kept), '' if len(kept) == 1 else 's'), names=[[s['title'] or s['url'], 'at ' + s['at']] for s in kept])] if kept else [dict(text='Nothing was looked up', names=[])]


def drawn(st):
    """What the page draws of a finished answer: its sentences, each with the numbers of its sources, and these with the words that were read."""
    used, sources = [], []
    for c in st['clauses']:
        for k in c['facts']:
            f = st['facts'][k]; s = f['source']; key = s.get('url') or s.get('app') or s.get('title')
            if key not in used: used.append(key); sources.append(dict(n=len(used), title=s.get('title', ''), url=s.get('url', ''), private=f['private'], rendered=s.get('rendered'), at=stamp(f['at']), quotes=[]))
            row = sources[used.index(key)]
            if f['quote'] and f['quote'] not in row['quotes'] and len(row['quotes']) < 6: row['quotes'].append(f['quote'][:300])
    def marks(c): return sorted({used.index(s.get('url') or s.get('app') or s.get('title')) + 1 for k in c['facts'] for s in [st['facts'][k]['source']]})
    return dict(clauses=[dict(text=c['text'], places=marks(c), changed=bool(c.get('changed'))) for c in st['clauses']], places=sources, open=st['open'], remarks=st['remarks'], de=bool(st.get('de')))


def fit(model, can=None):
    """Why this model cannot do it, or ''. An answer in a set form is what it takes; no test for tools is needed."""
    return '' if model.get('runtime') in ('bundled', 'llama') else 'This needs a model that DENBOX AI runs itself on this Mac.'


class Screen:
    """The open windows for one message. apps(): [dict(name, bundle, pid)], the front one first, without those that are never available. Nothing is read before the person said yes to that app."""
    def __init__(self, apps, window, ask, stop, private): self.list, self.w, self.ask, self.stop, self.private = apps, window, ask, stop, private

    def apps(self): return self.list()[:6]

    def read(self, bundle):
        Refused = WORK['GATE']['Refused']
        app = next((a for a in self.list() if a['bundle'] == bundle), None)
        if not app: raise Refused('That app is not open any more.')
        if not self.ask(title='Look at the window of %s?' % app['name'], note='I read the text in its windows for this answer, on this computer only. Nothing is pressed or changed.', yes='Look at it')[0]: raise Refused('You did not want %s looked at.' % app['name'])
        try: v = self.w.ask('read', self.stop, pid=app['pid'], secrets=self.private)
        finally: self.w.close()
        if v.get('noaccess'): raise Refused('macOS does not allow DENBOX Control to read windows yet. You can allow it in Preferences, Computer use.')
        if v.get('barred') or v.get('stranger') or v.get('quit') or not str(v.get('text') or '').strip(): raise Refused('%s shows no text that can be read.' % app['name'])
        return '\n'.join(filter(None, map(words, v['text'].split('\n'))))


LINE = re.compile(r'\[\d+ ([\w -]+?) "(.*?)"(?: = (.*?))?(, private: .*?)?(?:, (?:no name: .*|switched off|cut here: .*))?\]?$')


def words(line):
    """One line of a window as a person reads it: without its number and the kind of control, with what a field holds. A private field and the place of a scroll bar are left out."""
    if line.startswith('## Window: '): return line[11:]
    if re.match(r'\[\d+ scroll area ', line): return ''
    m = LINE.match(line)
    if not m: return line[:-2] if line.endswith('"]') and not line.startswith('[') else line
    if m[4]: return ''
    return ': '.join(x for x in (m[2], (m[3] or '').strip('"')) if x)


class Turns:
    """web(): the Web of publicweb.py with the search service of the owner. window(): a new quiet window of the browser. prefs(): the settings. link(address): opens a page in the owner's browser.
    screen(ask, stop): what reads windows of apps, or None."""
    def __init__(self, agent, agents, web, window, browse, prefs, setting=lambda k, v: None, link=lambda a: None, screen=lambda ask, stop: None, model=None, grounded=lambda: False, pages=None, local=False, line=None, now=None, folder=None, desk=None, robots=None):
        self.robots = robots   # robots.py: the rules of a site for programs, asked before a page that a search or a page named is opened. None: nobody is asked (tests)
        self.desk = desk   # the person's own shop tab (tabdesk.py), or None
        self.now, self.folder = now, folder   # folder: the Secure Folder (folder.py), or None
        self.FORMS = self.left = None
        self.agent, self.web, self.window, self.browse, self.prefs, self.setting, self.link, self.screen, self.model, self.grounded, self.local, self.line = agent, web, window, browse, prefs, setting, link, screen, model, grounded, local, line
        self.PAGES = pages or runpy.run_path(str(HERE / 'pages.py'))
        self.turn = self.pages = None
        self.watches = TURN['LATER']['Watches'](self.look, self.watched, agent.onmain, self.line or TURN['ONLINE']['connected'], grounded, TURN['ONLINE']['lost'], clock=lambda: now().timestamp() if now else time.time(), may=self.may)
        agent.far.setdefault(MODE, None)
        setattr(agents['noted'], MODE, noted); setattr(agents['fit'], MODE, fit)

    def rules(self, leave):
        """Whether a page may be opened: the person's own addresses always, others if the site lets programs in and is not one that DENBOX leaves alone."""
        return (lambda a: leave.addresses.get(a) == 'owner' or not TURN['NOW']['S']['barred'](a) and self.robots.may(a)) if self.robots else None

    def file(self, run): return P('checkpoints') / str(int(run)) / STATE

    def state(self, run):
        try: st = json.loads(self.file(run).read_text(encoding='utf-8'))
        except (OSError, ValueError, TypeError): return None
        return st if isinstance(st, dict) and st.get('v') == 1 else None

    def states(self, room, slot=None, most=2):
        """What is kept of the last answers before this place of the chat, the last one first, in the order of store.past(): None for each that was not given here."""
        out = []
        for kind, stats in self.agent.db.execute('select kind,stats from turns where room=? and active=1' + (' and slot<?' if slot is not None else '') + ' order by slot desc limit ?', (room, *([slot] if slot is not None else []), most)).fetchall():
            try: info = json.loads(stats) if kind == 'agent' else {}
            except (ValueError, TypeError): info = {}
            out.append(self.state(info['run']) if isinstance(info, dict) and info.get('mode') == MODE and info.get('run') else None)
        return out

    watches = types.SimpleNamespace(on={})   # until the app is ready
    truth = None  # turn -> truth.see() of its chat (studio.py sets it). None: nothing counts as done
    near = None   # an optional reader of sentences: near(text, situation) gives [(way, how sure)]. Without it nothing changes
    mac = staticmethod(lambda room, text: {})   # what is known of this computer: open, shown, last, can, refused, hints, sure (studio.py, from nearby.py)

    def situation(self, room, slot, text, past=(), net=True, files=False, shut=False):
        """What stands around a message, for intent.py, from the records of the app: (situation, {id: what the host goes on with}). net: something may be looked up. files: some came with the message. shut: the person wants nothing to leave the computer."""
        db, out, shown, ids, last, ways, age, now = self.agent.db, [], [], {}, None, [], -1, None; first = asked = 0; lefts = set(); ledger = getattr(self.agent, 'ledger', None)
        for turn, kind, stats in db.execute('select id,kind,stats from turns where room=? and active=1' + (' and slot<?' if slot is not None else '') + ' order by slot desc limit 24', (room, *([slot] if slot is not None else []))).fetchall():
            try: info = json.loads(stats) if kind == 'agent' else {}
            except (ValueError, TypeError): info = {}
            info = info if isinstance(info, dict) else {}
            said = info.get('chat') if isinstance(info.get('chat'), dict) else {}
            if said.get('asks'): asked += age < 0; continue   # only a question back: it moves nothing further away
            age += 1; w = info.get('watch') if isinstance(info.get('watch'), dict) else {}
            if age == 0: lefts = {str(x) for x in said.get('left') or ()}   # what the message before ended: one word takes it up again
            if (on := turn in self.watches.on) or w and 'watch:%d' % turn in lefts:
                i = 'watch:%d' % turn; ids[i] = dict(kind='watch', turn=turn, view=w); out.append(dict(id=i, kind='watch', way='watch', name=w.get('name') or 'a page', age=age if on else 0, state='' if on else 'left', outside=True))
            st = self.state(info['run']) if age < 12 and info.get('mode') == MODE and info.get('run') else None
            if not st: continue
            if age == 0: now = st
            if (f := st.get('form') or {}).get('state') in ('open', 'kept', 'sending') and (age < 4 or 'form:%d' % turn in lefts): i = 'form:%d' % turn; gone = i in lefts; ids[i] = dict(kind='form', kept=st, turn=turn); out.append(dict(id=i, kind='form', way='form', name='the form at %s' % (f.get('host') or 'a page'), age=0 if gone else age, state='left' if gone else 'unknown' if f['state'] == 'sending' else '', outside=True))
            d = st.get('deal') or {}; want = d.get('want')
            if want and not first:   # the newest wish; an unrelated message between does not end it
                first = 1; i = 'wish:%d' % turn; ids[i] = dict(kind='wish', kept=st, turn=turn); rests = bool(d.get('left')); told = [o for u in d.get('told') or () for o in d.get('offers') or () if o.get('url') == u and not o.get('gone')]
                if (rests or not d.get('over')) and not d.get('paid'): out.append(dict(id=i, kind='review' if want.get('prepare') else 'wish', way='buy', name=' '.join(filter(None, (want.get('colour'), want.get('thing')))), age=age, waits=bool(told) and not rests, state='left' if rests else '', words=[] if rests else [['Order it', 'go'], ['Leave it', 'cancel']]))
                sums = (d.get('sums') or {}).get('sums') or {}
                for n, o in enumerate({o['url']: o for o in told}.values(), 1): i = TURN['BUY']['offer_id'](o['url']); s = sums.get(o['url']); ids[i] = dict(kind='offer', kept=st, url=o['url']); shown.append(dict(id=i, kind='product', way='buy', name=o.get('name') or 'an offer', note='at ' + (urllib.parse.urlsplit(o['url']).hostname or 'a shop'), age=age, n=n, money=[s[1], s[0]] if s else None, outside=True))
        if ledger:
            for a in ledger.open(room):   # each press in an app and each file is a row of its own there: the task tells them (nearby.py)
                if a['kind'] not in ('app', 'file'): out.append(dict(id=a['id'], kind=a['kind'], way='order' if a['kind'] in ('order', 'payment') else 'act', name=a['name'], state=a['state'], age=0 if not out else out[0]['age'])) if a['name'] and a['state'] in ('executing', 'submitted', 'verifying', 'unknown') else None
            if (a := ledger.last(room)) and a['kind'] not in ('app', 'file', 'message'): last = dict(id=a['id'], kind=a['kind'], way={'order': 'buy', 'payment': 'buy', 'booking': 'form', 'form': 'form'}.get(a['kind'], 'act'), name=a['name'] or a['kind'], state=a['state'], age=0)
        here = self.mac(room, text) or {}; less = lambda rows: [dict(x, age=max(0, x.get('age', 0) - asked)) for x in rows or ()]; home = [w for w in here.get('can') or () if not files or w == 'act']
        try: record = bool(self.desk and self.desk.orders().all())
        except Exception as e:
            if type(e).__name__ != 'No': raise
            record = True   # that it cannot be read is the answer
        kept = next((v['kept'] for v in ids.values() if v['kind'] == 'wish'), None)
        if net and not shut: ways = ['web', 'watch', *(['buy', 'form'] if not files else []), *(['earlier', 'further'] if now else [])]
        elif now and not shut: ways = ['earlier']
        if (record or kept) and net and not files: ways.append('order')
        if home and not files: ways.append('rest')
        ids.update({x['id']: (here.get('ids') or {}).get(x['id']) or dict(kind='mac') for x in [*(here.get('open') or ()), *(here.get('shown') or ()), *([here['last']] if here.get('last') else [])]})
        if now: shown.append(dict(id='findings', kind='findings', way='earlier' if 'earlier' in ways else 'answer', name='the answer before: ' + str((now.get('said') or [''])[-1]), age=0)); ids['findings'] = dict(kind='findings', kept=now)
        s = TURN['INTENT']['situation'](sorted([*out, *less(here.get('open'))], key=lambda x: x['age']), sorted([*shown, *less(here.get('shown'))], key=lambda x: x['age']), last or here.get('last'), [*ways, *home],
                                        [x for q, a, *_ in list(past)[-2:] for x in (('person', str(q).split('\n[')[0]), ('denbox', a))], [*TURN['hints'](text, bool(now), files, kept, record), *(here.get('hints') or ())], here.get('refused'), here.get('sure') or '')
        if self.near:
            try: s = TURN['INTENT']['nearer'](s, self.near(text, s))
            except Exception: traceback.print_exc()   # only a hint is missing
        return s, ids

    def kept(self, reading, ids, kept):
        """The state that a message goes on with: that of the thing it means, however many messages lie between, else that of the answer before."""
        if (mine := ids.get(reading.of) or {}).get('kept'): return mine['kept']
        if reading.way == 'buy' and reading.force not in ('prepare', 'question'): return next((v['kept'] for v in ids.values() if v['kind'] == 'wish'), kept)
        return kept

    def ended(self, reading, ids):
        """Ends the watches and forms that a message means, or takes a stopped watch up again: (the sentence that says so, what was ended). Empty if there was nothing of that kind."""
        out, left = [], []
        for i, v in ids.items():
            if reading.of not in (i, '*') or v['kind'] not in ('watch', 'form'): continue
            if v['kind'] == 'watch' and reading.force == 'go' and v['turn'] not in self.watches.on:
                if reading.by != 'rule': out.append('Say “go on” if I shall watch %s again.' % (v['view'].get('name') or 'the page')); continue   # a model took something for a yes: the person says it
                view = {k: x for k, x in v['view'].items() if k not in ('turn', 'said', 'gap')}; ok = self.watches.again(v['turn'], dict(view, state='on')); out.append('I watch %s again.' % (view.get('name') or 'the page') if ok else 'I could not take that up again. Ask me anew to watch it.')
            elif reading.force == 'cancel' and v['kind'] == 'watch' and v['turn'] in self.watches.on: name = self.watches.on[v['turn']][0]['name']; self.watches.stop(v['turn']); left.append(i); out.append('I no longer watch %s. Say “go on” if that was a mistake.' % name)
            elif reading.force == 'cancel' and v['kind'] == 'form':
                if (v['kept'].get('form') or {}).get('state') == 'sending': out.append('Whether the form was sent before, the page did not say. I send nothing more.'); continue
                if self.left: self.left.w.close(); self.left = None
                left.append(i); out.append('I left the form. Nothing more is sent from it. Say “go on” to open it again.')
        return ' '.join(out), left

    def own(self, text, room, slot=None, said=()):
        """Whether a message asks about an order of the person: the state to go on from, or None (turn.py, own). What it says about the record is read from the disk each time, so it holds after a restart too."""
        if not self.desk or len(text) > 400: return None
        try: all_ = self.desk.orders().all()
        except Exception as e:
            if type(e).__name__ != 'No': raise
            return next((s for s in self.states(room, slot, 12) if s), {}) if TURN['BUY']['OWN']['asks'](text, (), True) else None   # that it cannot be read is the answer
        return TURN['own'](text, all_, self.states(room, slot, 12), said)

    def reads(self, turn, kept, past):
        """What the model is given of the chat before this message, and what of that came from the web or went there: (texts, texts)."""
        texts, public, last = [re.sub(r'^(?:Owner|Answer): ', '', str(t)) for t in past], [], [kept] if kept else []
        rows = self.agent.db.execute("select stats from turns where kind='agent' and id<>? and room=(select room from turns where id=?) order by slot desc limit 8", (turn, turn)).fetchall()
        for s, in rows:
            try: v = json.loads(s); last += [st] if v.get('mode') == MODE and v.get('run') and (st := self.state(v['run'])) else []
            except (ValueError, TypeError, AttributeError): pass
        if kept: texts += [str(t) for t in kept.get('said') or []]
        for st in last:
            facts = list((st.get('facts') or {}).values()); texts += [' '.join(str(f.get(k) or '') for k in ('name', 'value', 'quote')) for f in facts if f.get('private')]
            public += [' '.join((str(f.get('value') or ''), str(f.get('quote') or ''), str((f.get('source') or {}).get('title') or ''), str((f.get('source') or {}).get('url') or ''))) for f in facts if not f.get('private')]
            public += [m[1] for d in st.get('done') or [] if (m := re.fullmatch(r'searched for “(.*)”: (?:R\d+(?:, R\d+)*|nothing found)', str(d), re.S))] + [str((st.get('weather') or {}).get('words') or '')]
        return texts, public

    # ---- main thread
    def start(self, turn, text, needs, env, who, seen=(), kept=None, past=(), local=False, knew=(), reading=None, fields=None, also=''):
        """The message `turn` of the open chat goes on here. Raises Problem, and then nothing has begun."""
        agent, db = self.agent, self.agent.db
        if agent.busy(): raise agent.Problem('The agent is already working. Stop it or wait.')
        web = self.web()
        run = db.execute("insert into agent_runs(folder,task,mode,state,started) values(?,?,?,'running',?)", (MODE, text[:6000], MODE, time.time())).lastrowid
        db.commit()
        agent.stopping.clear(); agent.holding.clear(); agent.env, agent.who = env, who
        this = dict(id=run, root=None, task=text, mode=MODE, steps=[], saved=[], allowed=set(), status='Thinking', stream='', waiting=None, refused=[], tools={}, skills=[], open={}, turn=turn, chat=dict(found=[]))
        model = (self.model or (lambda **k: WORK['Model'](env=env, **k)))(stop=agent.stopping, tell=lambda says: None, born=agent.born)
        gate = WORK['GATE']['Gate'](agent.stopping, agent.journal, run, agent.holding, WORK['ACTIONS'], WORK['SECONDS'], engine='DENBOX')
        ask = lambda **shown: self.permission(this, gate, shown)
        leave = WORK['GATE']['Leave'](gate, ask, text); leave.hears(*self.reads(turn, kept, past))
        if self.prefs().get('chat.web') == 'Always' and not TURN['unsure'](text) and not TURN['INTENT']['unplaced'](text): leave.covered = frozenset(('search', 'read'))
        self.pages = pages = self.PAGES['Pages'](web, self.window, self.browse, agent.stopping, local=self.local, rules=self.rules(leave))
        self.turn = t = TURN['Turn'](text, needs, lambda *a: self.tell(model, *a), leave, pages, lambda kind, **shown: self.question(this, gate, kind, shown), show=lambda **v: self.show(this, v), screen=self.screen(ask, agent.stopping),
                                     kept=kept if needs in ('earlier', 'further', 'watch', 'form', 'buy', 'order') else None, past=past,   # a new question starts anew: no limit of the one before counts for it
                                      seen=seen, grounded=self.grounded, local=local, knew=knew, now=self.now, robots=self.robots, reading=reading, fields=fields, filler=lambda t: self.filler(this, t, ask), **(dict(line=self.line) if self.line else {}))
        t.full = lambda: self.watches.full(); t.task = run; t.room, t.ledger = (db.execute('select room from turns where id=?', (turn,)).fetchone() or [None])[0], getattr(agent, 'ledger', None); t.truth = self.truth(turn) if self.truth else None
        if also: t.remark(also)   # what the app has ended beside it
        if self.desk and needs in ('buy', 'order'):
            own = self.browse['GATE']['Gate'](agent.stopping, agent.journal, run, agent.holding, WORK['ACTIONS'], WORK['SECONDS'], engine='Shared tab', ledger=t.ledger, room=t.room); own.n = 2000   # numbers of its own in the same journal
            t.buyer = self.desk.buyer(TURN['BUY']['Buy'], ask, own, agent.stopping, self.browse, self.link)
        this['hand'] = types.SimpleNamespace(gate=gate, where=lambda: '', done=lambda: None, task=text)
        agent.run, agent.proc, agent.last = this, None, None
        db.execute("update agent_runs set chat=1 where id=?", (run,))
        db.execute("update turns set kind='agent',partial=null,stats=? where id=?", (json.dumps(dict(run=run, mode=MODE)), turn))
        db.execute("update rooms set local='agent' where id=(select room from turns where id=?) and local=''", (turn,)); db.commit()
        threading.Thread(target=self.go, args=(this, t, model, pages), daemon=True).start()

    # ---- the thread of the turn
    @staticmethod
    def tell(model, messages, limit, form, images=()):
        try: v = model.ask(messages, limit, form=form, images=[str(i) for i in images])
        except WORK['Gone']: raise WORK['GATE']['Refused']('The AI model ended before it had answered. Try again, or choose a smaller model.')
        return '' if v['said'] is None or v.get('cut') else v['said']

    def show(self, run, v):
        run['status'] = v['doing'] or run['status']; run['chat'] = dict(phase=v['phase'], found=[dict(f, at=stamp(f['at'])) for f in v['found']], plan=v.get('plan') or [])
        self.agent.push(run)

    def put(self, run, gate, kind, shown):
        """One question in the message itself: (ok, always, words), or None if the person stopped."""
        step = dict(n=0); doing = run['status']
        with gate.owner():
            while True:
                reply = self.agent.question(run, step, kind, **shown)
                if reply is not None: run['status'] = doing if doing != 'Waiting for you' else 'Going on'; self.agent.push(run); return None if self.agent.stopping.is_set() else reply
                try: gate.check()
                except Exception:
                    if self.agent.stopping.is_set(): return None

    def permission(self, run, gate, shown):
        """A question of the gate or of a window: (yes, always, note)."""
        shown.pop('kind', None)
        note = ' '.join(x for x in (shown.pop('why', ''), 'It goes to %s.' % shown['where'] if shown.get('where') and shown['where'] not in str(shown.get('note')) else '', shown.get('note', '')) if x)
        return self.put(run, gate, 'step', dict(shown, yes=shown.get('yes') or 'Yes, this once', note=note)) or (False, False, '')

    def question(self, run, gate, kind, shown):
        """What turn.py asks. Its answer in words, or None."""
        if kind == 'web':
            r = self.put(run, gate, 'chatweb', dict(title=shown['title'], sent=shown['sent'], note=shown['note'], yes='Look it up', always='Always look things up for my messages', no='Answer without the web', **(dict(wish=shown['wish']) if shown.get('wish') else {})))
            if r and r[0] and str(r[2]).startswith('change:'): return r[2]   # the wish was put in other words: nothing goes out for the old one
            if r and r[0] and r[1]: self.agent.onmain(lambda: self.setting('chat.web', 'Always'))
            return 'yes' if r and r[0] else None
        if kind == 'address': r = self.put(run, gate, 'chatweb', dict(shown, yes='Open it', no='Do not open it')); return 'yes' if r and r[0] else None
        back, again = shown.pop('wait', None), shown.pop('again', None)
        if back:   # goes on by itself when the connection is back
            over = threading.Event()

            def watch():
                while not over.wait(1):
                    w = run.get('waiting')
                    if not w: continue
                    if back(): self.agent.decide(w['ask'], True, False, 'back')
                    elif again and again() != w.get('note'): self.agent.decide(w['ask'], True, False, 'again')   # the browser called meanwhile: the question is put anew
            threading.Thread(target=watch, daemon=True).start()
            try:
                r = self.put(run, gate, 'chattab' if kind == 'tab' else 'chatline', shown)
                while again and r and r[2] == 'again': shown.update(note=again(), setup=bool(self.desk and self.desk.ready())); r = self.put(run, gate, 'chattab', shown)
            finally: over.set()
            return ('back' if r and kind == 'tab' else None) if not r or r[2] == 'back' else shown['choices'][0]
        if kind == 'form':
            r = self.put(run, gate, 'chatform', shown)
            try: return json.loads(r[2]) if r and r[0] else None
            except ValueError: return None
        if kind == 'formsend': r = self.put(run, gate, 'chatsend', shown); return ('change' if r[2] == 'change' else 'yes') if r and r[0] else None
        if kind == 'order':   # a yes is for the order that was on the screen and no other: the button sends back which one it was
            r = self.put(run, gate, 'chatorder', shown)
            return None if not r or not r[0] or r[1] else 'yes' if r[2] == shown['digest'] else None
        if kind == 'formyours': r = self.put(run, gate, 'chatyours', shown); return 'yes' if r and r[0] else None
        r = self.put(run, gate, 'chatask', shown)
        return r[2].strip() or None if r and r[0] else None

    def filler(self, run, t, ask):
        """A form on a page (webforms.py), in a browser window of its own that nobody is signed in to. It is seen as soon as it is the person's turn there."""
        F = self.FORMS = self.FORMS or runpy.run_path(str(HERE / 'webforms.py')); G = self.browse['GATE']['Gate']
        h = self.browse['Browse'](self.window(), self.agent.stopping, ask, local=self.local); h.task = t.text
        h.gate = G(self.agent.stopping, self.agent.journal, run['id'], self.agent.holding, WORK['ACTIONS'], WORK['SECONDS'], engine='DENBOX Browser window'); h.gate.n = 1000   # numbers of its own in the same journal
        if self.left: threading.Thread(target=self.left.w.close, daemon=True).start()   # the window that the last form left open
        run['form'], self.left, f = h, None, self.folder

        def details():
            if not f or not f.exists: return {}
            try: f.open('fill in a form with your details'); return f.details()
            except Exception as e: t.remark(str(e)); return {}

        def keep(values):
            try: f.open('keep your details') if f.exists else f.on(); f.keep(values, F['DETAILS'])
            except Exception as e: t.remark(str(e))

        def receipt(*what):
            if f and f.opened:
                try: f.receipt(*what)
                except Exception as e: t.remark(str(e))
        return F['Fill'](t, h, self.PAGES['told'], details, keep, TURN['E']['clocks'], keeps=bool(f), receipt=receipt, ledger=t.ledger, room=t.room)

    def go(self, run, t, model, pages):
        answer, state, view = '', 'failed', None
        try:
            if callable(t.seen): t.seen = t.seen()   # files of the message are read here, beside the window
            st = t.go(); state, view, answer = st['state'], drawn(st), TURN['answer'](st)
            try: f = self.file(run['id']); f.parent.mkdir(parents=True, exist_ok=True); f.write_text(json.dumps(st), encoding='utf-8')
            except OSError: view['remarks'] = [*view['remarks'], 'The notes of this answer could not be saved, so the next message does not go on with them. Is the disk full?']   # the answer itself stands
        except Exception as e:
            stopped = self.agent.stopping.is_set()
            state = 'stopped' if stopped else 'failed'
            if not stopped and type(e).__name__ not in ('Refused', 'Trouble', 'Problem', 'Bad'): traceback.print_exc()   # for the log; the person reads plain words
            found = [f for f in t.found() if f['quote']]
            sent = (t.st.get('form') or {}).get('state') == 'sending'
            if (t.st.get('deal') or {}).get('want'):   # a wish that was being looked for is not lost: “go on” takes it up again
                try: f = self.file(run['id']); f.parent.mkdir(parents=True, exist_ok=True); f.write_text(json.dumps(t.st), encoding='utf-8')
                except (OSError, TypeError, ValueError): pass
            answer = (self.FORMS['UNSURE'] if sent else 'Stopped.' if stopped else str(e) if type(e).__name__ in ('Refused', 'Trouble', 'Problem', 'Bad') else 'This answer could not be finished.') + (' What was found before that: ' + '; '.join('%s: %s' % (f['name'] or f['title'], f['value']) for f in found) + '.' if found else '')
        finally:
            model.close()
            if self.desk and self.agent.stopping.is_set(): self.desk.halt()
            if h := run.pop('form', None):
                if (t.st.get('form') or {}).get('open'): self.left = h
                else: threading.Thread(target=lambda: (h.done(), h.w.close()), daemon=True).start()
            threading.Thread(target=pages.close, daemon=True).start() if state in ('stopped', 'failed') else None
        if self.agent.stopping.is_set(): state = 'stopped'
        public = not getattr(t.leave, 'private', True) and not TURN['holds'](t.st)   # nothing but the web was read for it: later messages need not ask because of it
        run['over'], run['stats'] = True, dict(**(dict(chat=view) if view else {}), **(dict(public=1) if public else {}), model=self.agent.who)
        run['watch'] = t.st.get('watch') if state not in ('stopped', 'failed') else None
        run['unseen'] = t.text if t.offline and state not in ('stopped', 'failed') else None   # the person took an answer without the internet: enginelearn.py offers to look it up later
        run['steps'] = [dict(n=n, name='chat_step', target='', said='', state='done', detail=d) for n, d in enumerate(t.st['done'], 1)] + [dict(n=len(t.st['done']) + 1, name='chat_sources', target='', said='', state='done', detail='', sources=(view or {}).get('places', []))]
        self.turn = None
        self.agent.emit({'agent': {'ended': (run, answer, state)}})

    # ---- what the page asks for afterwards
    OPS = OPS

    def do(self, op, a):
        Problem = self.agent.Problem
        if op == 'tabset':   # Preferences, Privacy, and the line above the message box
            if not self.desk: raise Problem('Sharing a tab is not available here.')
            do, d = a.get('do'), self.desk
            try:
                if do in ('allow', 'forbid'): return (d.allow if do == 'allow' else d.forbid)(str(a.get('browser') or ''))
                if do == 'stop': d.halt()
                if do == 'show': d.reveal(d.folder / 'extension')
                return d.view()
            except Exception as e:
                if type(e).__name__ != 'Refused': raise
                raise Problem(str(e))
        if op == 'tabvisit':   # the page of the shop that the question names, in the person's own browser
            u = ((self.agent.run or {}).get('waiting') or {}).get('address') or ''
            if not u.startswith('https://') and not (self.local and u): raise Problem('That question is over.')
            self.link(u); return True
        if op == 'watchstop': return self.watches.stop(int(a['turn']))
        if op == 'turnweb':   # what Preferences show and set
            if a.get('to') in ('Ask first', 'Always', 'Never'): self.setting('chat.web', a['to'])
            return dict(now=self.prefs().get('chat.web') or 'Ask first')
        if op == 'turnshow':   # the page as DENBOX sees it, while it is open
            t = self.turn; f = t and next((x for x in t.found() if x['id'] == a.get('id')), None)
            if not f or not f['url'] or not self.pages.show(f['url']): raise Problem('That page is no longer open.')
            return True
        st = self.state(int(a['run']))
        if not st: raise Problem('The notes of this answer are gone.')
        if op == 'turnfacts': return dict(done=st['done'], remarks=st['remarks'])
        view = drawn(st); n = a.get('n')
        if type(n) is not int or not 1 <= n <= len(view['places']): raise Problem('That source is not in the record.')
        u = view['places'][n - 1]['url']
        known = {k[0] for k, r in st['refs'].items() if r['url'] == u}; given = any(r['about'] == 'the address in the message' for r in st['refs'].values() if r['url'] == u)
        # the rule by which it was opened for the answer: a result of a search counts by what it hands over, not by a word in its name, and an address from the person is theirs
        if urllib.parse.urlsplit(u).scheme != 'https' or not given and WORK['GATE']['acting'](u) and ('L' in known or urllib.parse.urlsplit(u).query): raise Problem('This address may do more than show a page, so DENBOX does not open it again.')
        self.link(u)
        return True

    # ---- looking again later (watch.py)
    def look(self, address, stop, mine=False):
        """One page once more, for a watch: only this address, through the same gate and in a browser of its own that is closed afterwards. mine: the person gave the address, so the rules of the site for programs do not count, as at the first look."""
        gate = WORK['GATE']['Gate'](stop, self.agent.journal, 0, None, WORK['ACTIONS'], WORK['SECONDS'], engine='DENBOX')
        leave = WORK['GATE']['Leave'](gate, lambda **shown: (False, False, ''), ''); leave.covered = frozenset(('read',))
        if why := leave.returns(address, 'owner' if mine else 'result'): raise WORK['GATE']['Refused']('This page is not opened again and again. ' + why)
        pages = self.PAGES['Pages'](self.web(), self.window, self.browse, stop, local=self.local, rules=self.rules(leave))
        try: got = leave.read_all(pages, [address])[address]
        finally: pages.close()
        if isinstance(got, Exception): raise got
        return TURN['clean'](got['text'])[0]

    def watch(self, run):
        """After the answer was saved: what it promised begins."""
        if not run.get('watch') or not run.get('turn'): return
        if not self.watches.start(run['turn'], run['watch']): return self.watched(run['turn'], dict(run['watch'], state='full', gaps=[], note='', first=run['watch']['value'], looks=1), 'Three pages are watched already. Stop one of them first, then ask again.')
        self.watched(run['turn'], self.watches.on[run['turn']][0], '')

    def may(self, turn):
        """Main thread. Whether the watch of a message may look once more: the message is still in its chat, the chat is not in the trash, and web access was not switched off meanwhile."""
        row = self.agent.db.execute('select t.active,r.trashed from turns t join rooms r on r.id=t.room where t.id=?', (turn,)).fetchone()
        return bool(row and row[0] and not row[1]) and self.prefs().get('chat.web') != 'Never'

    def watched(self, turn, view, news):
        """Main thread. Writes into the message how it stands. False if the message is gone."""
        db = self.agent.db; row = db.execute('select stats from turns where id=?', (turn,)).fetchone()
        try: info = json.loads(row[0])
        except (TypeError, ValueError): return False
        said, gap = TURN['LATER']['line'](view, self.now().timestamp() if self.now else time.time())
        info['watch'] = dict({k: v for k, v in view.items()}, turn=turn, said=said, gap=gap)
        try: db.execute('update turns set stats=? where id=?', (json.dumps(info), turn)); db.commit()
        except Exception: db.rollback()   # a full disk: the page still learns it, and the next look writes it
        self.agent.emit({'agent': {'watch': info['watch'], 'news': news}})
        return True

    def resume(self):
        """When the app was opened again: what is not over goes on, and the time in between is named."""
        for i, stats in self.agent.db.execute("select id,stats from turns where stats like '%\"watch\": {%' and stats like '%\"state\": \"on\"%'").fetchall():
            try: view = json.loads(stats)['watch']
            except (KeyError, ValueError, TypeError): continue
            if view.get('turn') != i or view.get('state') != 'on': continue   # a copy of the message in another chat is only a copy
            view = {k: v for k, v in view.items() if k not in ('turn', 'said', 'gap')}
            if not self.watches.again(i, view) and view['state'] == 'on': self.watched(i, dict(view, state='stopped'), '')

    def close(self):
        self.watches.close()
        if self.desk: self.desk.close()
        if self.left: self.left.w.close()
        if self.pages: self.pages.close()
