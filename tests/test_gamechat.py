"""One message about a game on Windows (service/turnwin.py with gameroom.py and gamewish.py of the Mac app), through the real loop of the service, a real database, the real card, the permission of gate.py and its record.
MADE UP: the model, the window of the game with its pictures (tests/gamefake.py, the same file as on the Mac), and the player, which is a few lines here: this copy of DENBOX AI has none yet. No key is pressed anywhere."""
import functools, json, pathlib, runpy, sys, tempfile, threading, time, types, unittest, unittest.mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / 'service'), str(ROOT / 'tests')]
import test_answers
import gamewin, gamewire, macparts, turnwin

FAKE, PICTURE = runpy.run_path(str(ROOT / 'tests' / 'gamefake.py')), bytes(32 * 20 * 3)
PLAY = 'Play the game Night Courier for me'
SAID = {b.split('\n', 1)[0]: b.split('\n', 1)[1].strip().split('\n') for b in ('\n' + (ROOT / 'tests' / 'gamesaid.txt').read_text('utf-8')).split('\n# ')[1:]}


class Window(FAKE['Fake']):
    """The window of one game, and beside it what `beside` names."""
    beside, may = (), {}
    def frame(self): return self.show(PICTURE, 32, 20)
    def windows(self): return [*super().windows(), *(dict(super(Window, self).windows()[0], **b) for b in self.beside)]
    def status(self): return super().status() | self.may


class Player:
    """run() is the script of the test."""
    script = made = None
    def __init__(self, source, hand, task, title='', build='', tell=None, show=None, leave=None, journal=None, asks=None):
        self.source, self.hand, self.task, self.show, self.leave, self.journal, self.over, self.world = source, hand, task, show, leave, journal, threading.Event(), types.SimpleNamespace(keys=dict(accelerate='w')); Player.made = self
    def mine(self, why): self.over.set()
    stop = mine
    def told(self, event, **v): pass
    def run(self): return Player.script(self)
    def begin(self, keys=('w',)):
        got = self.leave(keys=list(keys)); assert isinstance(got, dict), got
        self.id, self.n, self.since = got['id'] + '.1', 0, time.monotonic_ns()
        return self.hand.lease(lease=self.id, task='t', keys=list(keys), until_ns=time.monotonic_ns() + 60 * 10 ** 9, hold_ms=250, rate=60)
    def press(self, key='w', kind='pulse', wait=1.5):
        end = time.monotonic() + wait
        while time.monotonic() < end and not ((f := self.source.frame()) and f[1] > self.since + 6e7): time.sleep(.003)
        self.n += 1; return self.hand.act(lease=self.id, seq=self.n, basis=f[0], basis_ns=f[1], kind=kind, key=key, **(dict(ms=30) if kind == 'pulse' else {}))


def make(*a, **k): return Player(*a, **k)
make.skills, make.modes = dict(drive='drive'), ('play', 'coach', 'watch')


def holds(p):
    """A player that keeps a key down until somebody ends it."""
    p.journal('skill', 'drive'); p.answers = [p.begin(), p.press(kind='down')]; p.over.wait(5); return dict(outcome='completed')


class Games(test_answers.Answers):
    """Only the tests of this class run here, see the end."""
    def setUp(self):
        super().setUp(); self.wires, self.player = [], make; Player.made, Player.script = None, holds
        for k, v in dict(beside=(), may={}).items(): setattr(Window, k, v)
        def wire(told): self.wires.append(Window(told=told)); return self.wires[-1]
        names = lambda: (['Night Courier'], ['Notepad']); names.playing = lambda: []
        p = unittest.mock.patch.object(turnwin, 'Chat', functools.partial(turnwin.Chat, wire=wire, names=names, player=lambda: self.player)); p.start(); self.addCleanup(p.stop)

    # ---- what a person does
    def live(self, t, what): return t.until(lambda p: (v := (p.get('agent') or {}).get('live')) and what(v))['agent']['live']
    def waits(self, t, kind='chatplay'): w = self.live(t, lambda v: v['waiting'])['waiting']; self.assertEqual(w['kind'], kind, w); return w
    def decide(self, t, w, ok=True, **more): t.steps += t.do(action='agent', op='decide', id=50, ask=w['ask'], ok=ok, **({'note': w.get('digest', '')} | more))
    def playing(self, t, q=PLAY): self.ask(t, q); w = self.waits(t); self.decide(t, w); self.live(t, lambda v: v['chat']['game']['state'] == 'playing'); self.until(lambda: self.wires[-1].held); return w
    def own(self, t, op, **more): v = t.do(action='agent', op=op, id=51, **more); t.steps += v; return next(p['dev'] for p in v if 'dev' in p)
    def end(self, t): row = t.done(); return row[2], json.loads(row[8])

    # ---- a copy without a player, which is what there is today
    def test_without_the_part_that_plays_it_says_so_and_looks_at_nothing(self):
        self.player = None; t = self.talk(); self.ask(t, PLAY); says, v = self.end(t)
        self.assertEqual(says, 'This copy of DENBOX AI has no part that plays games yet.'); self.assertEqual((v['game']['label'], v['game']['played'], self.wires), ('Not started', False, []))
        if not (ROOT / 'service' / 'gameplay.py').exists(): self.assertIsNone(turnwin.GAMES['player']())

    # ---- from the message to the end
    def test_the_card_is_the_one_of_windows(self):
        t = self.talk(); self.ask(t, PLAY + ' for five minutes'); w = self.waits(t); rows = dict(w['rows'])
        self.assertEqual((rows['Game'], rows['How long'], rows['Saves']), ('Night Courier', '5 minutes at most', 'I save nothing and load nothing, and I begin no game or level again. The game can save by itself, as it always does'))
        self.assertIn('Enter', rows['Keys, at most']); self.assertIn('Ctrl', rows['Keys, at most']); self.assertIn('Ctrl+Alt+F10', w['note']); self.assertIn(macparts.ALONE, w['flags'])
        for mac in ('Command', 'Option', 'macOS', 'Control', 'Return', ' Mac'): self.assertNotIn(mac, json.dumps(w))
        self.assertFalse(w['hears'] or w['names']); self.decide(t, w, ok=False); says, v = self.end(t)
        self.assertEqual((says, v['game']['label'], self.wires[0].sent), ('You did not want it. Nothing was pressed in the game.', 'Not started', []))

    def test_only_a_yes_to_this_very_card_counts(self):
        t = self.talk(); self.ask(t, PLAY); w = self.waits(t); scope = turnwin.GATE['Play'].mark(dict(scope=None, rows=w['rows'], flags=[f for f in w['flags'] if f != macparts.ALONE]))
        self.assertNotEqual(scope, w['digest']); self.decide(t, w, note=scope); self.assertIn('Nothing was pressed', self.end(t)[0]); self.assertIsNone(Player.made)

    def test_one_yes_and_what_was_seen_at_the_end(self):
        def script(p):
            p.journal('skill', 'drive'); p.answers = [p.begin(), p.press()]; p.journal('end', 'drive', 'done'); time.sleep(.1)
            return dict(outcome='completed', evidence=[dict(kind='result', value='LEVEL CLEAR', ref='7'), dict(kind='objective', value='Parcel delivered', ref='8')])
        Player.script = script; t = self.talk(); self.ask(t, PLAY); self.decide(t, self.waits(t)); says, v = self.end(t)
        self.assertNotIn('refused', json.dumps(Player.made.answers)); self.assertEqual([x[1:3] for x in self.wires[0].sent], [('down', 'w'), ('up', 'w')])
        self.assertTrue(says.startswith('Done')); self.assertIn('LEVEL CLEAR', says); self.assertIn('I did not see whether the game saved', says); self.assertEqual((v['mode'], v['state'], v['game']['outcome'], v['game']['saved']), ('Chat', 'done', 'completed', 'unknown'))
        self.assertEqual(self.saved('response')[-1][0], says); self.assertEqual(v['noted'], [dict(text='In a game: Done', names=[])])
        self.ask(t, 'hello'); self.assertIn('You said hello', self.end(t)[0])

    def test_done_without_evidence_is_not_called_done(self):
        Player.script = lambda p: dict(outcome='completed'); t = self.talk(); self.ask(t, PLAY); self.decide(t, self.waits(t)); says, v = self.end(t); self.assertEqual(v['game']['outcome'], 'unknown'); self.assertNotIn('Done', says)

    # ---- the controls back
    def test_words_while_it_plays(self):
        t = self.talk(); self.playing(t); self.assertEqual(self.own(t, 'gamesaid', text='nice jump')['ok'], dict(took=False)); self.assertTrue(self.wires[0].held)
        self.assertEqual(self.own(t, 'gamesaid', text='I’ve got this part')['ok'], dict(took=True)); self.assertFalse(self.wires[0].held)
        says, v = self.end(t); self.assertEqual((v['game']['outcome'], v['game']['again']), ('handed_back', True)); self.assertTrue(says.startswith('You have the controls.'))
        self.ask(t, 'Take over again'); w = self.waits(t); self.assertEqual(dict(w['rows'])['Game'], 'Night Courier'); self.decide(t, w, ok=False); self.end(t)   # what was asked is known, and it needs a new yes

    def test_take_over_and_stop(self):
        t = self.talk(); self.playing(t); self.assertIs(self.own(t, 'gamemine')['ok'], True); self.assertFalse(self.wires[0].held); self.assertEqual(self.end(t)[1]['game']['outcome'], 'handed_back'); self.assertIs(self.own(t, 'gamemine')['ok'], False)
        self.playing(t); t.steps += t.do(action='stop'); self.until(lambda: not self.wires[1].held); says, v = self.end(t); self.assertEqual((v['state'], v['game']['outcome']), ('stopped', 'cancelled'))

    def test_a_key_of_the_person_and_another_window(self):
        for event, says in ((dict(event='taken', by='key', name='e'), 'You pressed e'), (dict(event='front', **{'is': False}), 'Another window came to the front')):
            t = self.talk(); self.playing(t); self.wires[-1].told(event); got, v = self.end(t); self.assertIn(says, got); self.assertEqual(v['game']['outcome'], 'handed_back'); self.assertFalse(self.wires[-1].held); t.end()

    def test_sleep_and_the_end_of_the_app(self):
        t = self.talk(); self.playing(t); t.do(action='sleep'); self.assertFalse(self.wires[0].held); self.assertTrue(t.do(action='load')[0]['rows'][-1][2])
        self.playing(t); t.end(); self.assertFalse(self.wires[1].held)
        t = self.talk(); self.assertTrue(t.do(action='load')[0]['rows'][-1][2])

    def test_an_app_that_was_ended_while_it_played_says_that_it_does_not_know(self):
        t = self.talk(); self.playing(t); run, turn = json.loads(self.saved('stats')[-1][0])['run'], None; t.do(action='stop'); self.end(t); t.end()
        import sqlite3
        db = sqlite3.connect('history.db'); db.execute("update turns set response=null,stats=?", (json.dumps(dict(run=run, mode='Chat')),)); db.execute("update agent_runs set state='running',answer=''"); db.commit(); db.close()
        t = self.talk(); self.assertIn('I do not know how far the game got', t.do(action='load')[0]['rows'][-1][2])

    # ---- only games
    def test_a_program_that_is_no_game_is_never_offered(self):
        Window.beside = (dict(window=8, app='Slack', title='Night Courier', bundle='slack.exe', game=False), dict(app='Tool Box', title='Night Courier', bundle='toolbox.exe', game=False)); t = self.talk(); self.ask(t, 'Play the game Tidal Drift for me'); w = self.waits(t, 'chatgame')
        self.assertEqual(w['choices'], ['Night Courier', 'Tool Box — Night Courier']); self.decide(t, w, note='Tool Box — Night Courier'); w = self.waits(t)
        self.assertEqual(w['names'], 'Tool Box'); self.assertIn('does not say that it is a game', w['flags'][0]); self.decide(t, w); self.assertIn('You did not tick', self.end(t)[0]); self.assertIsNone(Player.made)

    def test_what_is_never_done(self):
        t = self.talk()
        for q, word in (('Play GTA V for me', 'Rockstar'), ('Play the game Fortnite for me', 'online'), ('Play the game Night Courier for me in ranked mode', 'I don’t do this in a game')):
            row = t.do(action='ask', q=q, room=self.room, files=[]); says = next(p['rows'][-1] for p in reversed(row) if p.get('rows')); self.assertIn(word, says[2]); self.assertFalse(json.loads(says[8])['game']['played'])
        self.assertEqual((self.wires, test_answers.StandIn.asked), ([], []))

    def test_a_pc_that_cannot_show_a_window(self):
        Window.may = dict(screen=False); t = self.talk(); self.ask(t, PLAY); says, v = self.end(t); self.assertIn('This PC does not let DENBOX AI see a game', says); self.assertFalse(v['game']['played'])

    def test_a_model_in_another_program_is_not_asked(self):
        with unittest.mock.patch.object(turnwin.Chat.func, 'model', lambda this, pick: (None, '', turnwin.NEEDS_OWN)): t = self.talk(); page = t.do(action='ask', q=PLAY, room=self.room, files=[])
        self.assertEqual(page[-1]['rows'][-1][2], turnwin.NEEDS_OWN); self.assertEqual(self.wires, [])

    def test_ordinary_messages_stay_ordinary(self):
        t = self.talk()
        with unittest.mock.patch.object(turnwin.GAMES['Games'], 'before', lambda this, room: None):
            room = types.SimpleNamespace(names=lambda: (['Night Courier'], ['Notepad']), playing=lambda: [], now=None, before=lambda room: None); wish = lambda q: turnwin.GAMES['Games'].wish(room, q, 1)
            self.assertEqual([q for q in SAID['ordinary'] if wish(q)], []); self.assertGreater(len(SAID['ordinary']), 600); self.assertTrue(wish(PLAY))
        for q in ('Play the trailer of Night Courier', 'Make a game about ships'): self.ask(t, q); self.assertIn('You said', t.done()[2])
        self.assertEqual(self.wires, [])

    def test_off_in_preferences_and_in_a_temporary_chat(self):
        t = self.talk(); t.do(action='pref', key='comporder', value='Off'); self.ask(t, PLAY); self.assertIn('You said', t.done()[2])
        t.do(action='pref', key='comporder', value='On'); self.room = t.do(action='new', temp=True)[0]['current']; self.ask(t, PLAY); self.assertIn('You said', t.done()[2]); self.assertEqual(self.wires, [])


class Here(unittest.TestCase):
    """Which games there are."""
    def test_the_lists_of_two_shops(self):
        with tempfile.TemporaryDirectory() as d:
            steam, other, epic = (pathlib.Path(d) / n for n in ('Steam', 'more games', 'epic'))
            for f, text in ((steam / 'steamapps/libraryfolders.vdf', '"libraryfolders"\n{\n "0" { "path"  "%s" }\n}' % str(other).replace('\\', '\\\\')), (steam / 'steamapps/appmanifest_1.acf', '"AppState"\n{\n "appid" "1"\n "name"  "Night Courier"\n "name" "x"\n}'),
                            (other / 'steamapps/appmanifest_2.acf', '"AppState" { "name" "Harbour Line" }'), (other / 'steamapps/appmanifest_3.acf', '"AppState" { "name" "Steamworks Common Redistributables" }'), (epic / 'a.item', json.dumps(dict(DisplayName='Tidal Drift', bIsApplication=True))),
                            (epic / 'b.item', json.dumps(dict(DisplayName='Some engine part', bIsApplication=False))), (epic / 'c.item', '{'), (epic / 'd.item', '[]')): f.parent.mkdir(parents=True, exist_ok=True); f.write_text(text, 'utf-8')
            self.assertEqual(gamewin.installed(steam, epic), ['Night Courier', 'Harbour Line', 'Tidal Drift']); self.assertEqual(gamewin.installed('', epic), ['Tidal Drift']); self.assertEqual(gamewin.installed(steam / 'no', epic / 'no'), [])

    def test_the_open_windows_come_from_the_host(self):
        """REAL: the link and gamewire.py. The host is a line here."""
        door, lines, on = gamewin.Door(), [], [True]
        w = dict(window=7, pid=42, started=1_700_000_000_000_001, app='Night Courier', bundle='courier.exe', title='', bounds=[0, 0, 9, 9], full=False, minimised=False, role='', game=True)
        def host(page):
            lines.append(page)
            if 'gameStep' in page and on[0]: q = json.loads(page['gameStep']['line']); door.heard(dict(link=page['gameStep']['link'], line=json.dumps(dict(id=q['id'], windows=[w, dict(w, window=8, app='Notepad', game=False)]))))
        door.say = host; busy = [False]; names = gamewin.Names(door, lambda: busy[0], lambda: ('', pathlib.Path('no such folder'))); names.LONGEST = .2
        self.assertEqual(names(), (['Night Courier'], ['Notepad'])); self.assertEqual((names.playing(), [next(iter(x)) for x in lines]), (['Night Courier'], ['gameOpen', 'gameStep', 'gameClose']))
        busy[0], n = True, len(lines); self.assertEqual(names(), (['Night Courier'], ['Notepad'])); self.assertEqual(len(lines), n, 'a game is played: its link is not touched')
        busy[0], on[0] = False, False; self.assertEqual((names(), names.playing()), (([], []), [])); door.say = None; self.assertEqual(names(), ([], []))

    def test_what_is_added_goes_when_the_newer_file_is_here(self):
        class Newer:
            def worker(self): pass
        self.assertEqual(macparts.rooms(dict(Turns=Newer, noted=None, OPS=())), {}); self.assertEqual(turnwin.ROOM['OPS'][-2:], ('gamemine', 'gamesaid'))


OWN = {n for n in vars(Games) if n.startswith('test_')}   # those of test_answers.py run there
def load_tests(loader, *_): return unittest.TestSuite([*(Games(n) for n in sorted(OWN)), *loader.loadTestsFromTestCase(Here)])


if __name__ == '__main__': unittest.main()
