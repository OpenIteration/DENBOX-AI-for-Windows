"""Puts an ordinary message about a game (gamewish.py) into the place of the agent (agent.py): one message, one yes, one running line, one end. It joins three parts that do not know each other:
the player (gameplay.py) proposes and holds keys, the permission (class Play in gate.py) says whether it may, the helper (gamewire.py) presses. Shared by all systems: the helper is handed in.

- Nothing starts from a word that was half heard, from a page, a game or a model. Only a finished message of the person starts, and only their yes on the card that they saw.
- The end is the end here, whoever tells it: every end of a lease that was not asked for here, sleep and a locked screen after the yes, a helper that is gone. The player is told of it, and asked nothing.
- Letting go waits for nothing: the hand is dead from the moment that a word, a key, a button or another window ends it, whatever the model or the player does then. Every end is for good; going on takes a new yes.
- What came of it is what the player saw, with the evidence. Without evidence nothing is called done, and whether the game saved is said apart from that.
- Kept for later: checkpoints/<number>/game.json, what was asked and how it ended, erased with the message. Pictures and heard words are not kept."""
import inspect, json, os, pathlib, queue, re, runpy, sys, threading, time, traceback, types
P = pathlib.Path; HERE = P(__file__).resolve().parent
WISH = runpy.run_path(str(HERE / 'gamewish.py'))
MODE, STATE = 'Chat', 'game.json'
MINUTES, MOST, TRIES, FRONT = 10, 15, 3, 180   # of one yes, unless the person says less or more; the longest one yes lasts; seconds to click into the game
USUAL = ('up', 'down', 'left', 'right', 'space', 'return', 'escape', 'tab', 'shift', 'ctrl', *'abcdefghijklmnopqrstuvwxyz', *'0123456789')   # what a game may ask for. The keys that it really uses are known only when it was looked at, so the card names the most it can be
KEYS_SAID = 'Letters, digits, the arrow keys, Space, Return, Escape, Tab, Shift and Control. Only those that this game uses, each for 1.5 seconds at most without a new look'
NEVER = 'Online or ranked play, buying, chat, accounts, terms, overwriting a save, permanent choices'   # on every card, in the same words
WIRED = {'control': 'ctrl', 'delete': 'backspace', ',': 'comma', '.': 'period', '/': 'slash', ';': 'semicolon', '-': 'minus', '=': 'equals'}   # the names of gameknow.py → those of gamewire.py
AXES = dict(steer='steering', throttle='the throttle', brake='the brakes', camera='the camera and the mouse', move='moving', jump='jumping', shoot='shooting')
ENDS = dict(result='When the game shows that this is done', checkpoint='At the checkpoint', zone='At that place', landed='After the landing', solved='When it is solved')
SAID = dict(completed='Done', checkpoint_reached='Checkpoint reached', partially_completed='Partly done', handed_back='You have the controls', cancelled='Stopped', blocked='I could not go on', failed='It did not work', unknown='I cannot tell whether it worked')
AWAY = dict(taken='You pressed %s, so you have the controls.', front='Another window came to the front, so I let go.', gone='The window of the game is gone.', slept='The computer went to sleep or was locked, so I let go.', locked='The screen was locked, so I let go.', deaf='I could not notice your own keys and mouse any more, so I let go.', stop='You pressed the stop keys.',
            backup='The second process that lets go of the keys was gone, so I let go.', silent='The helper got no sign of life from DENBOX AI, so it let go.', time='The time that you allowed is over.', lost='The helper for games is not running any more.')
ASKED = dict(online='play online or ranked', buy='buy anything', chat='write in a chat or invite anybody', account='log in or use an account', terms='accept terms', save='overwrite or delete a save', choice='make a permanent choice')
WORDS = dict(mine='You take it from here.', wait='You said wait, so I let go.', stop='You said stop.')
GTA = dict(   # only what the publisher itself says, read on that day. A new version of DENBOX looks again
    gta6='I can’t play GTA VI on this computer. It has been out since 19 November 2026 for PlayStation 5 and Xbox Series X|S only. For PC and Mac, Rockstar had announced nothing that could be found on 31 December 2026. That can change, so let me look it up if you want to be sure. I can also help you with words while you play it there.',
    gtaonline='I don’t play GTA Online. Rockstar counts software that gives an unfair advantage there as cheating, and accounts can be suspended or banned for it. I can look things up for you.',
    gta5='I don’t play GTA V, not in story mode either. Rockstar’s terms name scripts and bots among the things that they forbid, and no page of theirs that could be found on 31 December 2026 allows a program that presses keys. It is also not clear whether I may look at its screen. As long as that is not clear, I look things up and help you with words: tell me where you are in the story.',
    gta='I don’t play GTA. Rockstar’s terms name scripts and bots among the things that they forbid, and no page of theirs that could be found on 31 December 2026 allows a program that presses keys, in story mode or online. GTA VI is out for PlayStation 5 and Xbox Series X|S only. I can look things up and help you with words while you play.')


class Over(Exception):
    """The session ends here, with an outcome and a sentence."""
    def __init__(self, outcome, why, **more): super().__init__(why); self.outcome, self.why, self.more = outcome, why, more


def clean(text, most=160):
    """Words of a game, a window or a model as one line of plain text."""
    return ' '.join(''.join(c if c.isprintable() else ' ' for c in str(text)).split())[:most].strip()


def listed(words): return ' and '.join(filter(None, (', '.join(words[:-1]), words[-1]))) if words else ''


def unseen(end, ends_at):
    """A sentence for the card if no part can see this stopping point, or ''. Only for a player that does not say it itself."""
    t = WISH['flat'](end or '')
    if not t or re.search(r'\b(?:minutes?|minuten|minutos)\b', t) or not re.search(r'\b(?:before|bevor|vor|antes|avant|prima)\b', t) and ends_at in ENDS: return ''
    return 'I cannot see that this is about to come: %s. I stop at the end of the part, or when you say so.' % clean(end, 120)


def player():
    """The part that plays (gameplay.py), as a function that makes one session of it, or None: this copy has none.
    make(source, hand, task, title, build, tell, show, leave, journal, asks) → an object with run(), mine(why), stop(why), told(event, …). make.skills: what it can do, {name: in words}. make.modes: which of play, coach and watch it knows. make.checks(end, ends_at): '' if it can see that stopping point, else a sentence for the card. make.firsts: what it can do before it plays."""
    f = HERE / 'gameplay.py'
    if not f.exists(): return None
    G = runpy.run_path(str(f)); worlds = [v for v in G.values() if isinstance(v, type) and isinstance(getattr(v, 'SKILLS', None), dict)]

    def make(source, hand, task, title='', build='', **more): return G['Play'](source, hand, G['Task'](**{k: v for k, v in task.items() if k in inspect.signature(G['Task'].__init__).parameters}), G['KNOW']['Know'](title, build, sys.platform), lambda p: G['Any'](p, G['KNOW'].get('PROFILES')), **more)
    make.skills = {k: s.says or k for w in worlds for k, s in w.SKILLS.items()}; make.modes, make.checks, make.firsts = tuple(G.get('MODES', ('play',))), G.get('checks'), tuple(G.get('FIRSTS', ()))
    return make


class Eyes:
    """What the player sees with: pictures and the words in them, of the one window. It has no way to a key."""
    def __init__(self, wire): self.frame, self.look, self.ocr = wire.frame, wire.look, wire.ocr


class Hand:
    """What the player presses with. Before every key it asks the permission, and it is dead for good as soon as anything ended the session. Letting go always goes through."""
    def __init__(self, session): self.s, self.l, self.name, self.dead, self.pressed = session, None, '', '', 0

    def why(self):
        s = self.s
        return self.dead or ('Stopped.' if s.stop.is_set() else 'You have the controls.' if s.paused() else '' if self.l and s.play.holds(self.l) else s.play.why() or 'There is no permission for this now.')

    def take(self, keys, long=(), theirs=()):
        """Asks the permission for these keys: the lease, or why not. What stays with the person stands in the yes; the player only says which key that is."""
        s = self.s; now = s.here(); keys = [WIRED.get(k, k) for k in keys]; known = {a: WIRED.get(k, k) for a, k in (getattr(getattr(s.player, 'world', None), 'keys', None) or {}).items()}
        theirs = [k for k in dict.fromkeys([*(WIRED.get(k, k) for k in theirs), *(known.get(a) for a in s.play.scope['kept'])]) if k in s.G['GAMEKEYS']]; keys = [k for k in keys if k not in theirs]
        try: self.l = s.play.begin('', now, keys, long_keys=[k for k in dict.fromkeys(WIRED.get(k, k) for k in long) if k in keys], theirs=theirs, known=known)
        except s.G['Refused'] as e: return str(e)
        return dict(id=self.l['id'], minutes=self.l['seconds'] / 60, revision=self.l['revision'])

    def lease(self, lease, task, revision=None, keys=(), until_ns=0, hold_ms=250, rate=30, **more):
        """revision is not used: the number of the plan is the one of the permission, here and in act()."""
        l = self.l; no = lambda why: dict(refused='over', why=why)
        if not l or not str(lease).startswith(l['id']): return no('That lease was not given.')
        if why := self.why(): return no(why)
        r = self.s.ask('lease', lease=lease, task=l['task'], revision=l['revision'], keys=l['keys'], axes=l['axes'], buttons=l['buttons'], until_ns=min(until_ns or 1 << 62, self.s.wire.now() + int(l['seconds'] * 1e9)), hold_ms=min(hold_ms, l['hold_ms']), rate=min(rate, l['rate']), step=l['step'], long=l['long_keys'], theirs=l['theirs'], their_mouse=l['their_mouse'])
        self.name = lease
        if r.get('refused'): self.s.play.done(l, 'stopped', r.get('why', '')); self.l = None; return r
        if why := self.why(): self.revoke(why); return no(why)   # it ended while the helper answered
        return r

    def act(self, lease, revision=None, key=None, **more):
        if key is not None: key = WIRED.get(key, key)
        if more.get('kind') != 'up' and (why := self.why() or ('' if lease == self.name else 'That lease is over.')): return dict(refused='over', why=why)
        if more.get('kind') != 'up' and key in ((self.l or {}).get('theirs') or ()): return dict(refused='key', why='This stays with you.')
        kind, play = more.get('kind'), self.s.play; goes = kind in ('down', 'pulse', 'button'); was = goes and play.goes(key, self.s.wire.now())
        r = self.s.ask('act', lease=lease, revision=(self.l or {}).get('revision', 0), key=key, halt=None if kind == 'up' else lambda: bool(self.why()), **more)   # looked at once more in the moment in which it goes out
        if goes: play.went(key, was, r)
        self.pressed += kind in ('down', 'pulse', 'button', 'move', 'point', 'wheel') and not r.get('refused'); return r

    def neutral(self): r = self.s.ask('neutral'); self.s.play.came(r); return r

    def revoke(self, why='done'):
        r = self.s.ask('revoke', why=clean(why, 80) or 'done'); self.s.loosed.set(); self.s.play.came(r); l, self.l = self.l, None
        if l: self.s.play.done(l, 'stopped', why)
        return r


class Session:
    """One message about a game, from the first look for its window to the end. go() runs on a thread of its own; let() can be called from any thread at any moment."""
    def __init__(self, room, run, wish, tell):
        a = room.agent; self.room, self.run, self.wish, self.tell, self.stop, self.hold, self.G = room, run, wish, tell, a.stopping, a.holding, room.G
        self.gate = self.G['Gate'](self.stop, None, run['id'], self.hold, 1, 60, engine='Game')   # only for the questions of the message: it permits nothing
        self.play = self.G['Play'](self.stop, a.journal, run['id'], room.clock, wall=room.wall); self.yes, self.at, self.loosed = False, 0, threading.Event()   # yes: the card was accepted; at: how often the task had been paused then
        self.hand = Hand(self); self.player = self.wire = self.target = self.cause = None; self.over, self.ended, self.lock, self.playing, self.question = threading.Event(), threading.Event(), threading.Lock(), False, ''

    # ---- the end, from anywhere
    def let(self, cause, why=''):
        """The controls are the person's, now. cause: mine, wait, stop, or how the helper ended it. The keys come up beside it: it waits for that for a moment, never for longer, and not at all where the answer of the helper is read."""
        why = why or WORDS.get(cause, 'It is over.'); self.hand.dead = self.hand.dead or why   # first, and without a lock: from here on nothing is pressed
        with self.lock:
            if self.cause or self.ended.is_set(): return False
            self.cause = cause, why
        self.loosed.clear(); self.over.set()
        if w := self.run.get('waiting'): self.room.agent.decide(w['ask'], False)
        threading.Thread(target=self.loose, args=(cause, why), daemon=True, name='game-let').start()
        if threading.current_thread().name != 'game-read': self.loosed.wait(.02)   # what was on its way to the helper in this moment has come up again too
        return True

    def loose(self, cause, why):
        """Not on the thread that reads what the helper says: letting go asks it for an answer."""
        self.hand.revoke(why)
        if self.wire and not self.playing: self.wire.close()   # nothing was begun, so nobody is waited for, also not for a helper that is still being started
        if p := self.player:
            try: (p.stop if cause == 'stop' else p.mine)(why)
            except Exception: traceback.print_exc()
        self.play.end(why)

    def told(self, e):
        """An event of the helper, on the thread that reads: quick, and nothing is asked here."""
        name = e.get('event')
        if name in ('stop', 'lost'): return self.let(name, AWAY[name])
        if name in ('slept', 'gone') and self.yes or name == 'front' and not e.get('is', True) and self.playing: return self.let(name, AWAY[name])
        if name == 'taken' and self.playing: return self.let(name, AWAY[name] % ('the mouse' if e.get('by') == 'mouse' else clean(e.get('name') or 'a key', 30)))
        if name == 'released':
            self.play.came(e, bool(e.get('over'))); why = e.get('why')
            if e.get('over') and why not in ('revoke', 'closed') and self.yes: return self.let(why, 'You took the controls.' if why == 'taken' else AWAY.get(why, 'The helper let go: %s.' % clean(why, 40)))   # DENBOX did not ask for this end, so it is one for DENBOX too
        if p := self.player: threading.Thread(target=self.pass_on, args=(p, name, {k: v for k, v in e.items() if k != 'event'}), daemon=True).start()

    @staticmethod
    def pass_on(p, name, more):
        try: p.told(name, **more)
        except Exception: traceback.print_exc()

    def watch(self):
        """Beside the player: Stop, a pause and the agreed time end it, also when the player hangs."""
        while not self.ended.wait(.05):
            w = self.run.get('waiting')
            if self.cause and w: self.room.agent.decide(w['ask'], False)   # a question that came up in the moment of the end
            elif self.cause: continue
            else: self.ends()

    def ends(self):
        """What the person or the clock ended. Asked beside the player, and once more when the player is done."""
        if self.stop.is_set(): self.let('stop', 'You pressed Stop.')
        elif self.yes and self.paused(): self.let('wait')
        elif self.yes and (why := self.late()): self.let('slept' if 'asleep' in why else 'time', why)

    def paused(self): return self.hold.is_set() or self.yes and getattr(self.hold, 'n', 0) != self.at   # also one that is over again

    def late(self):
        """Why the yes is not good any more: its time, or sleep in between."""
        if self.play.scope: return self.play.why()
        room, since = self.room, getattr(self, 'since', None)   # only looking: there is no permission with a clock of its own
        return '' if since is None else 'The computer was asleep, so a new yes is needed.' if room.wall() - room.clock() - since[1] > self.G['SLEPT'] else 'The time that you allowed is over.' if room.clock() - since[0] > self.minutes * 60 else ''

    # ---- the helper
    def ask(self, what, /, **more):
        """One question to the helper. One that is gone is an answer too: then nothing is pressed, and its second process lets go."""
        L = self.room.wires
        try: return getattr(self.wire, what)(**more) if self.wire else dict(refused='over', why=AWAY['lost'])
        except L['Unsent']: return dict(refused='over', why=self.cause[1] if self.cause else AWAY['lost'])
        except L['Lost'] as e: why = AWAY['lost'] if self.yes else str(e); self.let('lost', why); return dict(refused='lost', why=why)
        except ValueError as e: return dict(refused='form', why='The helper does not take this: %s' % clean(e, 200))

    def begin(self):
        """The first question starts the helper, which can take a while. Whoever ends the session meanwhile does not wait for that."""
        box = []; t = threading.Thread(target=lambda: box.append(self.ask('status')), daemon=True, name='game-start'); t.start()
        while t.is_alive() and not self.over.is_set() and not self.stop.is_set(): t.join(.02)
        self.early(); return box[0]

    def here(self):
        """The window of the yes, as the helper sees it now."""
        t = self.target; w = self.ask('windows')
        return next((dict(window=x['window'], pid=x['pid'], started=x['started'], app=t['app'] if (clean(x['app']) or clean(x['title'])) == t['app'] else x['app']) for x in w if x['window'] == t['window']), None) if isinstance(w, list) else None

    # ---- what the message shows
    def show(self, doing='', **more):
        g = self.run['chat']['game']; new = dict(g, **more); doing = clean(doing, 140) or self.run['status']
        if new == g and doing == self.run['status']: return
        self.run['chat'] = dict(self.run['chat'], game=new); self.run['status'] = doing; self.room.agent.push(self.run)

    def put(self, kind, **shown):
        """One question in the message."""
        self.early(); r = self.room.turns.put(self.run, self.gate, kind, shown); self.early(); return r

    def early(self):
        """Raises if the person ended it before anything began."""
        if self.cause or self.stop.is_set(): raise Over('cancelled', (self.cause or ('', 'You pressed Stop.'))[1] + ' Nothing was pressed in a game.') if (self.cause or ('',))[0] != 'lost' else Over('blocked', self.cause[1] + ' Nothing was pressed in a game.')

    # ---- the way to the yes
    def allowed(self):
        """What macOS has to allow. Its own question comes only after the person pressed for it here."""
        asked = set()
        while True:
            v = self.begin()
            if v.get('refused'): raise Over('blocked', v['why'])
            need = [k for k in (('screen',) if self.wish['kind'] in ('coach', 'watch') else ('screen', 'access', 'listen')) if not v.get(k)]
            if not need: return
            what = need[0]; name = dict(screen='Screen Recording, to see the window of the game', access='Accessibility, to press keys in it', listen='Input Monitoring, to notice at once when you press a key yourself')[what]
            r = self.put('chatyours', title='macOS has to allow DENBOX Game first', note='It needs %s. Only you can allow it, in System Settings. I look at no other window.' % name, yes='Look again' if what in asked else 'Ask macOS', no='Not now')
            if not r or not r[0]: raise Over('cancelled', 'Nothing was pressed in a game.')
            if what in asked: self.wire.restart()   # macOS gives some of these only to a program that starts anew
            else: asked.add(what); self.ask('permit', what=what)

    def find(self):
        """The window. One that was not named is never taken in place of the one that was: then the person is asked, and the card says so."""
        said = self.wish['title']; flat = WISH['flat']
        while True:
            seen = self.ask('windows')
            if not isinstance(seen, list): raise Over('blocked', seen.get('why', 'The open windows could not be listed.'))
            seen = [w for w in seen if (w['app'].strip() or w['title'].strip()) and not self.room.wires['other'](w['bundle'], w['app'], w['game']) and not self.room.barred(w['bundle'], w['app'])]   # no mail, no office, no chat, whatever its title says
            fits = lambda w: said and any(re.search(r'(?<!\w)%s(?!\w)' % re.escape(flat(said)), flat(w[k])) for k in (('app', 'title') if w['game'] else ('app',)))   # the title of a window that is no game proves nothing
            near = [w for w in seen if fits(w)]
            if len(near) == 1: return near[0]
            some = sorted(near or seen, key=lambda w: (not w['full'], w['minimised']))[:8]; names = {}
            for w in some: n = clean(w['app'], 60) + (' — ' + clean(w['title'], 60) if clean(w['title']) not in ('', clean(w['app'])) else ''); names[n if n not in names else '%s (%d)' % (n, len(names) + 1)] = w
            r = self.put('chatgame', title='Which window is the game?' if some and (near or not said) else 'I see no open window of “%s”' % said if said else 'I see no open window of a game', note=('' if not said or near else 'Open it yourself, then press Look again. I start no game. ' + ('If it is one of these, choose it. ' if some else '')) + 'I look at nothing in a window before you choose it.', choices=[*names], again='Look again', no='Not now')
            if not r or not r[0]: raise Over('cancelled', 'Nothing was pressed in a game.')
            if r[2] in names: return names[r[2]]

    def card(self, w, make):
        """What the yes is for: (the scope or None, what the card shows)."""
        x, looks = self.wish, self.wish['kind'] in ('coach', 'watch'); never = lambda m: clean(m, 120).rstrip('.'); app = clean(w['app']) or clean(w['title']); title = clean(w['title']); flat = WISH['flat']; own = [AXES[a] for a in x['theirs']]; flags = []
        minutes = min(MOST, x['minutes'] or MINUTES); tries = min(x['tries'] or TRIES, 6); goal = clean(x['goal'] or '', 200)
        if x['title'] and flat(x['title']) not in (flat(app), flat(title)): flags.append('You said “%s”. This window says “%s”.' % (x['title'], title or app))
        if not w['game']: flags.insert(0, '“%s” does not say that it is a game. If it is the one you mean, tick its name below.' % app)
        if x['tries'] and x['tries'] > tries: flags.append('You said %d tries. I try the same place %d times at most.' % (x['tries'], tries))
        if x['end'] and (why := (getattr(make, 'checks', None) or unseen)(x['end'], x['ends_at'] or 'result')): flags.append(clean(why, 300))
        if x['must_not']: flags.append('I cannot check this in the picture: %s. The AI model is told, and you see what it does.' % '; '.join('“%s”' % never(m) for m in x['must_not'][:4]))
        if x['saves'] == 'asked': flags.append('You asked me to save. I don’t do that: save it yourself when you have the controls again.')
        if x['minutes'] and x['minutes'] > MOST: flags.append('You said %d minutes. One yes is good for %d at most. After that I ask you again.' % (x['minutes'], MOST))
        if x['start']: flags.append('You named %s. I load no save: open the right one yourself before you say yes.' % x['start'].replace('my ', 'your ', 1))
        if x['first'] == 'watch' and 'watch' not in getattr(make, 'firsts', ()): flags.append('I cannot watch you first and learn from it yet. I would begin at once, in my own way.')
        if x['cue'] and 'coach' not in make.modes: flags.append('I cannot call out the moment for %s yet.' % listed([AXES[a] for a in x['cue']]))
        rows = [['Game', app + (', window “%s”' % title if title and title != app else '')], ['What I do', ('I only look, and tell you what I see. ' if looks else '') + (goal[:1].upper() + goal[1:] if goal else 'Help you with what is on the screen' if looks else 'This part: ' + x['end'] if x['kind'] == 'part' and x['end'] else 'Play on from where the game is now')],
                ['Where I stop', '%s, or when the time is over' % (clean(x['end'], 120).capitalize() if x['end'] else ENDS[x['ends_at'] or 'result'])]]
        if x['must_not']: rows.append(['What I don’t do', '; '.join(clean(m, 120) for m in x['must_not'][:4])])
        rows += [['Keys, at most', 'None' if looks else KEYS_SAID + '. No mouse'], ['Stays with you', '; '.join(filter(None, (listed(own).capitalize(), 'Decisions of the story')))], ['How long', '%d minute%s at most' % (minutes, 's' * (minutes != 1))]]
        rows.append(['Never', NEVER])
        if not looks: rows += [['Tries', '%d at the same place' % tries if tries > 1 else 'One'], ['Saves', 'I save nothing and load nothing. The game can save by itself' + (', and I cannot prevent that' if x['saves'] == 'no' else ', as it always does')]]
        if x['spoilers'] is False or x['hints'] is False or x['web'] is False: rows.append(['Your limits', listed([w for w, on in (('no spoilers', x['spoilers'] is False), ('no walkthrough or hints', x['hints'] is False), ('nothing from the web', x['web'] is False)) if on]).capitalize()])
        scope = None if looks else self.G['Play'].plan(self.target, USUAL, long_keys=USUAL, kept=WISH['told'](x), ends_at=x['ends_at'] or 'result', words=clean(x['shows'], 80), skills=make.skills, minutes=minutes, tries=tries, saves='no' if x['saves'] == 'no' else 'game itself')
        shown = dict(title='Shall I look at this game?' if looks else 'Shall I play this part?', rows=rows, flags=flags, note='The pictures stay on this computer and are not kept. ' + ('' if looks else 'Press any key yourself%s, or press Control-Option-Command-Period: you have the controls at once.' % (', say “stop” if you switched listening on' if self.room.hears() else '')), yes='Yes, look at it' if looks else 'Yes, play', no='Not now', hears=bool(self.room.hears()) and not looks, names='' if w['game'] else app)
        return scope, dict(shown, digest=self.G['Play'].mark(dict(scope=scope, rows=rows, flags=flags)))

    def front(self):
        """Waits until the person has clicked into the game: DENBOX brings no window to the front."""
        t, end = self.target, time.monotonic() + FRONT
        while True:
            v = self.ask('bind', window=t['window'], pid=t['pid'], started=t['started'])
            if v.get('refused'): raise Over('blocked', v['why'])
            if v['front']: return
            if time.monotonic() > end: raise Over('blocked', 'The game did not come to the front, so I did not start. Nothing was pressed.')
            self.show('Click into the game, and I start', state='front')
            self.over.wait(.25); self.early()

    # ---- all of it
    def session(self):
        make, x = self.room.player(), self.wish; looks = x['kind'] in ('coach', 'watch')
        if make is None: raise Over('blocked', 'This copy of DENBOX AI has no part that plays games yet.')
        if looks and x['kind'] not in make.modes: raise Over('blocked', 'I cannot follow your game on the screen yet. Tell me what you see, and I help you with words.')
        self.wire = self.room.wire(self.told)
        if self.wire is None: raise Over('blocked', 'This copy of DENBOX AI has no helper for games, so I cannot see or press anything in one.')
        self.show('Looking for the window of the game', state='asking'); self.allowed(); w = self.find(); app = clean(w['app']) or clean(w['title'])
        if g := WISH['which'](w['app'] + ' ' + w['title']): raise Over('blocked', GTA[g])
        if g := WISH['online'](w['app']) or WISH['online'](w['title']): raise Over('blocked', self.room.apart(['online'], g))
        self.target = dict(window=w['window'], pid=w['pid'], started=w['started'], app=app); v = self.ask('bind', window=w['window'], pid=w['pid'], started=w['started'])
        if v.get('refused'): raise Over('blocked', v['why'])
        scope, shown = self.card(w, make); r = self.put('chatplay', **shown)
        if r and r[0] and shown['names'] and r[2] == shown['digest']: raise Over('cancelled', 'You did not tick that “%s” is the game. Nothing was pressed in it.' % shown['names'])
        if not r or not r[0] or r[1] or r[2] != shown['digest'] + ('|' + shown['names'] if shown['names'] else ''): raise Over('cancelled', 'You did not want it. Nothing was pressed in the game.')
        if scope: self.play.allow(scope, self.G['Play'].mark(scope))
        room = self.room; self.minutes = min(MOST, x['minutes'] or MINUTES); self.since = room.clock(), room.wall() - room.clock(); self.at, self.yes = getattr(self.hold, 'n', 0), True
        self.show('Click into the game, and I start', app=app, state='front'); self.front(); v = self.ask('watch', fps=30, w=320, h=200)
        if v.get('refused'): raise Over('blocked', v['why'])
        goal = x['goal'] or x['said'][:300]; stop = clean(x['end'] or '', 120)
        task = dict(goal=goal + ('' if not stop or WISH['flat'](stop) in WISH['flat'](goal) else '. Stop: %s.' % stop), end=stop, first=x['first'] or '', ends_at=x['ends_at'] or 'result', must_not=x['must_not'], theirs=WISH['told'](x), choices='ask', spoilers=bool(x['spoilers']), web=x['web'] is not False, hints=x['hints'] is not False, tries=min(x['tries'] or TRIES, 6), minutes=self.minutes, mode=x['kind'] if looks else 'play')
        self.began = time.monotonic(); self.until = self.began + task['minutes'] * 60; p = make(Eyes(self.wire), self.hand, task, app, '', tell=self.tell, show=self.says, leave=self.leave, journal=self.noted, asks=self.asks)
        self.player = p; self.playing = True; self.show('Looking at the game' if looks else 'Playing', state='playing', minutes=task['minutes'], keys=not looks)
        if self.cause: self.loose(*self.cause)   # it ended while the player was being made
        out = []; w = threading.Thread(target=self.runs, args=(p, out), daemon=True, name='game-player'); w.start()
        while w.is_alive() and not self.over.is_set(): w.join(.1)
        w.join(4)   # after the end: a player that hangs has no key any more, and the message does not wait for it
        self.ends(); return out[0] if out else dict(outcome='blocked', why='The part that plays did not answer any more.')

    @staticmethod
    def runs(p, out):
        try: out.append(p.run())
        except Exception: traceback.print_exc(); out.append(dict(outcome='failed', why='Something in the part that plays went wrong.'))

    def says(self, text='', **more):
        if text and self.wish['talk'] != 'quiet' and not self.cause: self.show(says=clean(text, 240) + ' (not checked)')   # a sentence of the model or of the player; what is proved is said at the end

    def asks(self, question): self.question = clean(question, 300)

    def leave(self, keys=(), long=(), theirs=(), **more):
        if self.wish['kind'] in ('coach', 'watch'): return 'Here I only look.'
        return self.hand.take(keys, long, theirs)

    def noted(self, event='', name='', how='', why='', obstacle='', **more):
        """The begin and the end of each skill, for the record and for the tries at each place. What the card did not name, or what cannot be written down, ends the session: then nothing more is pressed."""
        l = self.hand.l
        try:
            if event == 'skill': self.show('Playing: ' + self.room.player().skills.get(name, name)); l and self.play.part(l, name, clean(obstacle, 80))
            elif event == 'end' and l: self.play.parted(l, {'failed': 'failed', 'stopped': 'stopped'}.get(how, 'unknown'), '%s %s' % (how, why), passed=how == 'done')
        except self.G['Refused'] as e: self.let('tries' if self.play.spent(name, clean(obstacle, 80)) else 'refused', str(e))

    def go(self):
        rec = None; threading.Thread(target=self.watch, daemon=True, name='game-watch').start()
        try: rec = self.session()
        except Over as e: rec = dict(outcome=e.outcome, why=e.why)
        except self.room.wires['Lost'] as e: rec = dict(outcome='blocked', why=str(e))
        except self.G['Refused'] as e: rec = dict(outcome='blocked', why=str(e))
        except Exception: traceback.print_exc(); rec = dict(outcome='failed', why='Something in DENBOX went wrong.')
        finally:
            self.hand.dead = self.hand.dead or 'The session is over.'; self.ended.set(); self.over.set()
            if self.wire:
                self.hand.revoke('the session is over'); self.wire.close()
            self.play.end('The session is over: %s.' % (rec or {}).get('outcome', 'failed'))
        if self.cause and not self.playing: rec = dict(outcome='blocked' if self.cause[0] == 'lost' else 'cancelled', why=self.cause[1] + ' Nothing was pressed in a game.')
        return self.result(rec if isinstance(rec, dict) else dict(outcome='failed', why='The part that plays gave no result.'))

    def result(self, rec):
        """What is said about it: (the answer, what the page draws, the state). Nothing is called done that has no evidence."""
        out, why, played, x = rec.get('outcome'), clean(rec.get('why') or '', 600), self.playing, self.wish; cause = self.cause
        if played and out in ('blocked', 'failed', 'handed_back'):   # why it ended stands in the notes of the player; the record itself only says what was not seen
            why = clean(getattr(self.player, 'why_not', '') or next((t.get('why', '') for t in reversed(getattr(self.player, 'trace', ())) if t.get('what') == 'let go'), ''), 300) or (why if not hasattr(self.player, 'trace') else '')
        ev = rec.get('evidence') or []; good = self.play.proved(ev); mark = good and [e['kind'] for e in ev] == ['text']; at = (self.play.scope or {}).get('ends_at')
        good = out == 'completed' and good and not mark and at != 'checkpoint' or out == 'checkpoint_reached' and good and (mark or at == 'checkpoint') or out == 'partially_completed' and isinstance(ev, list) and bool(ev) and all(isinstance(e, dict) and e.get('kind') in ('checkpoint', 'objective') and str(e.get('ref') or '').strip() for e in ev)
        if out not in SAID or out in ('completed', 'checkpoint_reached', 'partially_completed') and not good: out, why = 'unknown', 'The game showed nothing that proves it.'
        seen = [s for e in ev if (s := clean(e.get('value', ''), 90))] if good else []; whole = good and at in ('result', 'solved') and not mark and rec.get('mission_complete') is True
        if played and cause and out not in ('completed', 'checkpoint_reached'):
            points = out == 'partially_completed'; out, why = {'stop': 'cancelled', 'time': 'partially_completed' if points else 'blocked', 'tries': 'failed', 'taken': 'handed_back', 'mine': 'handed_back', 'wait': 'handed_back', 'front': 'handed_back'}.get(cause[0], 'blocked'), cause[1]
        label = SAID[out] if played else 'Not started'; lines = [SAID[out] + ('.' if out != 'unknown' else ' or not.')]
        if not played: lines[0] = why or 'I did not start.'
        elif self.question and out == 'handed_back': lines[0] = SAID[out] + '. I need you for this: ' + self.question
        elif out == 'completed': lines[0] = 'Done: %s.' % (clean(x['goal'], 200).rstrip('.') or 'this part') if x['goal'] else 'Done.'
        elif why and not (out == 'failed' and rec.get('tries')): lines[0] += ' ' + why[:1].upper() + why[1:] + ('' if why[-1] in '.!?”' else '.')
        if seen: lines.append('What I saw in the game: %s.' % '; '.join('“%s”' % s for s in seen[:3]))
        if out in ('completed', 'checkpoint_reached') and not whole: lines.append('I did not see that the whole mission is finished.')
        if played and out == 'failed' and rec.get('tries'): lines.append('What went wrong: ' + '; '.join((clean(t.get('last', ''), 80) or 'not known') + ('' if not (n := self.play.tried.get(clean(t.get('obstacle') or '', 80))) else ', tried %d time%s' % (n, 's' * (n != 1))) for t in rec['tries'][-3:] if isinstance(t, dict)) + '.')   # how often: as it was counted here
        saved = 'seen' if rec.get('saved') == 'seen' else 'unknown'
        if played and self.hand.pressed: lines.append('The game showed that it saved.' if saved == 'seen' else 'I did not see whether the game saved, so check that before you close it.')
        if self.play.down: lines.append('A key could still be down: %s. Press it once yourself.' % listed(self.play.down))
        learned = []
        try: learned = [clean(self.player.know.tell(s['id']), 200) for s in self.player.know.look()[1] if s.get('status') != 'retired'][-5:]
        except Exception: pass   # a player without a memory
        game = dict(outcome=out, label=label, app=(self.target or {}).get('app', ''), saved=saved if played else '', learned=learned, again=played and out != 'completed', looks=x['kind'] in ('coach', 'watch'), played=played, seconds=round(time.monotonic() - self.began) if played else 0)
        return '\n\n'.join(lines), game, 'stopped' if out == 'cancelled' else 'failed' if out == 'failed' else 'done'


class Games:
    """wire(told): a connection to the helper, or None if this copy has none. player(): see player() above. turns: turnroom.py, which draws the questions. hears(): whether this computer can write down speech by itself. quiet(): the game is over, so nothing listens any more. names(): ([the games that are installed], [the other programs that are open]). playing(): the games that are open now. barred(bundle, name): why DENBOX leaves that program alone, or ''. wall(): the clock on the wall, which goes on while the computer sleeps."""
    def __init__(self, agent, turns, G, wires, wire, names=lambda: ([], []), player=None, model=None, clock=time.monotonic, now=None, hears=lambda: False, quiet=lambda: None, playing=lambda: [], barred=lambda bundle, name: '', wall=time.time):
        self.hears, self.quiet, self.playing, self.barred, self.wall = hears, quiet, playing, barred, wall; self.agent, self.turns, self.G, self.wires, self.wire, self.names, self.model, self.clock, self.now = agent, turns, G, wires, wire, names, model, clock, now; self.live = None; self.made = []; self.maker = player; turns.games = self

    def player(self):
        if not self.made: self.made.append((self.maker or player)())
        return self.made[0]

    # ---- before anything else looks at a message
    def before(self, room):
        """What was asked of the game that was played last in this chat, or None."""
        run, _ = self.turns.before(room)
        try: v = json.loads((P('checkpoints') / str(int(run)) / STATE).read_text(encoding='utf-8')) if run else None
        except (OSError, ValueError, TypeError): return None
        return v['wish'] if isinstance(v, dict) and v.get('v') == 1 and isinstance(v.get('wish'), dict) and {'kind', 'title', 'theirs', 'end', 'talk', 'asks', 'shows'} <= set(v['wish']) else None

    def wish(self, text, room):
        """What a finished message wants of a game, if DENBOX has to do something for it: play, a part of it, share, coach or watch. None: any other message, also one that asks something about a game or wants one made."""
        text = str(text).strip()
        if not text or len(text) > WISH['LONGEST'] or not WISH['maybe'](text): return None
        have, there = self.names(); w = WISH['read'](text, have, self.before(room), self.now() if self.now else None, there, self.playing())
        if not w or w['kind'] not in WISH['STARTS']: return None
        return None if w['kind'] in ('coach', 'watch') and WISH['which'](w['title']) else w   # with words that is an ordinary answer, and its screen is not looked at

    def facts(self, w):
        """What is known without a window, a helper or a model: why this cannot be played here, or ''."""
        if g := WISH['which'](w['title']): return GTA[g]
        if g := WISH['online'](w['title']): return self.apart(['online'], g)
        return self.apart(w['asks']) if w['asks'] else ''

    @staticmethod
    def apart(asks, title=''):
        """What is never done, in plain words, and how to ask for the rest."""
        said = [ASKED[a] for a in ASKED if a in asks]; return ('“%s” is played online with others. ' % title if title else '') + 'I don’t do this in a game: %s. ' % listed(said) + ('I can look things up and help you with words while you play.' if title else 'Nothing was begun. If you want the rest without it, ask me again and leave that out. You do that part yourself.')

    def unbegun(self, w, says):
        """The same as the record of a message, for the page."""
        return dict(mode=MODE, chat=self.drawn(says), game=dict(outcome='', label='Not started', learned=[], again=False, played=False, look=w['title'] if WISH['which'](w['title']) else ''))

    # ---- main thread
    def start(self, turn, wish, env, who):
        """The message `turn` goes on here. Raises Problem, and then nothing has begun."""
        agent, db = self.agent, self.agent.db
        if agent.busy(): raise agent.Problem('The agent is already working. Stop it or wait.')
        run = db.execute("insert into agent_runs(folder,task,mode,state,started,chat) values(?,?,?,'running',?,1)", (MODE, wish['said'][:6000], MODE, time.time())).lastrowid; db.commit()
        agent.stopping.clear(); agent.holding.clear(); agent.env, agent.who = env, who
        this = dict(id=run, root=None, task=wish['said'], mode=MODE, steps=[], saved=[], allowed=set(), status='Thinking', stream='', waiting=None, refused=[], tools={}, skills=[], open={}, turn=turn, chat=dict(phase='', found=[], plan=[], game=dict(state='asking', app='', says='', hears=bool(self.hears()))))
        model = (self.model or self.turns.worker(env))(stop=agent.stopping, tell=lambda says: None, born=agent.born)
        s = self.live = Session(self, this, wish, lambda *a: self.turns.tell(model, *a)); this['hand'] = types.SimpleNamespace(gate=s.gate, where=lambda: '', done=lambda: None, task=wish['said'], halt=lambda: s.let('stop', 'You pressed Stop.'))
        agent.run, agent.proc, agent.last = this, None, None
        db.execute("update turns set kind='agent',partial=null,stats=? where id=?", (json.dumps(dict(run=run, mode=MODE)), turn)); db.execute("update rooms set local='agent' where id=(select room from turns where id=?) and local=''", (turn,)); db.commit()
        threading.Thread(target=self.go, args=(this, s, model), daemon=True, name='game').start()

    def go(self, run, s, model):
        answer, game, state = 'This could not be finished.', dict(outcome='failed', label=SAID['failed'], learned=[], again=False, played=False), 'failed'
        try: answer, game, state = s.go()
        except Exception: traceback.print_exc()
        finally:
            self.live = None
            for end in (self.quiet, model.close):
                try: end()
                except Exception: traceback.print_exc()
        remarks = []
        try: f = P('checkpoints') / str(run['id']) / STATE; f.parent.mkdir(parents=True, exist_ok=True); f.write_text(json.dumps(dict(v=1, wish=s.wish, outcome=game['outcome'], played=s.playing)), encoding='utf-8')
        except (OSError, TypeError, ValueError): remarks.append('The notes of this answer could not be saved, so “take over again” does not work after it. Is the disk full?')
        run['over'], run['stats'] = True, dict(chat=self.drawn(answer, remarks), game=game, model=self.agent.who); run['steps'] = [dict(n=1, name='chat_game', target='', said='', state='done', detail='', game=game['label'])]
        self.agent.emit({'agent': {'ended': (run, answer, state)}})

    @staticmethod
    def drawn(answer, remarks=()): return dict(clauses=[dict(text=p, places=[]) for p in answer.split('\n\n')], places=[], open=[], remarks=list(remarks))

    # ---- while it runs
    def on(self):
        """Whether words can give the controls back: from the first look for the window on, also while the card waits."""
        s = self.live; return bool(s and not s.cause and not s.ended.is_set())

    def said(self, text, half=False):
        """Words of the person while a game message is under way, typed or spoken. True: they gave the controls back, at once. Words that were half heard can do that too, and nothing else."""
        s = self.live
        if not s or s.cause or not WISH['heard'](text, half): return False
        return s.let(WISH['instant'](text) or 'wait')

    def do(self, op, a):
        """The page: Take over, and what was typed while it runs."""
        if op == 'gamesaid': return dict(took=self.said(str(a.get('text') or '')[:2000]))
        s = self.live
        return bool(s and s.let('mine', 'You pressed Take over.'))

    def close(self):
        if s := self.live: s.let('stop', 'DENBOX AI was closed.'); s.hand.revoke('the app closes')
