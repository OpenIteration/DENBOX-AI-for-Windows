"""The proposal for a companion's pipe (docs/proposals/companion-pipe.md), with a stand-in on both ends. No companion has such a pipe today, so a pass here is no
connection to PerfLimiter. The lines are tested everywhere, the pipe only on Windows."""
import json, pathlib, re, sys, time, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / 'service'), str(ROOT / 'tests')]
import companion as c

ELSEWHERE = 'S-1-5-19'   # Local Service: a user that this test never runs as


def state(profile='balanced', power='plugged in', **now):
    p = c.PROFILES[profile]
    usual = dict(cpu_max=100, boost=2, preference=33, awake=p['awake'])
    if power == 'plugged in' or not p['plugged_in_only']: usual |= {k: p[k] for k in ('cpu_max', 'boost', 'preference') if p[k] is not None}
    return dict(app='Stand-in', version='0.0.1', profile=profile, since='2026-12-23T10:00:00Z', power=power, now=usual | now, ends='when the stand-in ends')


def said(**v): return json.dumps(v).encode() + b'\n'


class Companion:
    """Holds a state and changes it as told. `lies`: says yes and changes nothing."""
    def __init__(self, person=True, lies=False, power='plugged in'): self.state, self.person, self.lies, self.power, self.heard = state(power=power), person, lies, power, []
    def change(self, profile):
        if not self.person: return None
        new = state(profile, self.power)
        if not self.lies: self.state = new
        return new
    def __call__(self, raw): self.heard.append(json.loads(raw)); return c.answered(raw, self.state, self.change)


class Lines(unittest.TestCase):
    def test_status(self): self.assertEqual(c.status(Companion()), state())

    def test_another_version_or_an_odd_answer_is_no_answer(self):
        good = state()
        for raw in (said(v=2, status=good), said(v=0, status=good), said(v='1', status=good), said(v=True, status=good), said(v=1.0, status=good), said(status=good), said(v=1), said(v=1, no='version'), said(v=1, status=good, more=1),
                    said(v=1, status=good | dict(more=1)), said(v=1, status={k: v for k, v in good.items() if k != 'ends'}), said(v=1, status=good | dict(profile='turbo')), said(v=1, status=good | dict(app='a\nb')), said(v=1, status=good | dict(app='x' * 201)),
                    said(v=1, status=good | dict(now=dict(awake=True))), said(v=1, status=good | dict(now=good['now'] | dict(awake=1))), said(v=1, status=good)[:-1], said(v=1, status=good) * 2, b'\n' + said(v=1, status=good), said(v=1, status=good)[:-1] + b' ' * 5000 + b'\n', b'x' * 5000 + b'\n', b'[' * 4000 + b'\n', b'\xff\n', b'\n', b''):
            with self.subTest(raw[:80]): self.assertIsNone(c.status(lambda _: raw))

    def test_the_companion_refuses_another_version_and_unknown_questions(self):
        for raw, why in ((said(v=2, ask='status'), 'version'), (said(v=True, ask='status'), 'question'), (said(ask='status'), 'question'), (said(v=1, ask='run'), 'question'), (said(v=1, ask='status', more=1), 'question'),
                         (said(v=1, ask='choose', profile='turbo'), 'question'), (said(v=1, ask='choose', profile=['ai']), 'question'), (b'{\n', 'question'), (said(v=1, ask='status' + ' ' * 2000), 'question')):
            changed = []
            self.assertEqual(json.loads(c.answered(raw, state(), changed.append)), dict(v=1, no=why), raw[:60]); self.assertEqual(changed, [])

    def test_a_change_needs_a_yes_and_is_read_back(self):
        for agreed in (False, None, 1, 'yes'):
            one = Companion()
            with self.assertRaises(ValueError): c.choose(one, 'ai', agreed)
            self.assertEqual(one.heard, [])
        one = Companion()
        self.assertEqual(c.choose(one, 'ai', True)['now'], dict(cpu_max=100, boost=1, preference=20, awake=True))
        self.assertEqual([x['ask'] for x in one.heard], ['status', 'choose', 'status'])
        self.assertIsNone(c.choose(Companion(person=False), 'ai', True), 'the person said no in the companion')
        self.assertIsNone(c.choose(Companion(lies=True), 'ai', True), 'its yes is not enough')
        self.assertEqual(c.choose(Companion(power='battery'), 'ai', True)['now']['boost'], 2)
        other = Companion(); other.change = lambda p: setattr(other, 'state', state(p, boost=2)) or other.state
        self.assertIsNone(c.choose(other, 'ai', True), 'Windows has something else')

    def test_another_version_is_never_asked_to_change_something(self):
        heard = []
        self.assertIsNone(c.choose(lambda raw: heard.append(json.loads(raw)['ask']) or said(v=2, status=state()), 'ai', True)); self.assertEqual(heard, ['status'])

    def test_the_app_does_not_know_it(self):
        """DENBOX AI works alone: nothing in the app opens this pipe or needs these files."""
        files = [f for folder in ('service', 'host', 'contracts') for f in (ROOT / folder).rglob('*') if f.suffix in ('.py', '.cs', '.js', '.json') and not {'bin', 'obj'} & set(f.parts)]
        self.assertGreater(len(files), 15)
        for f in [*files, ROOT / 'build.ps1', *(ROOT / 'tab').glob('*.cs')]:
            text = f.read_text('utf-8')
            for word in ('DENBOX.Companion', 'import companion', 'companion.py'): self.assertNotIn(word, text, f.name)
            if f.name == 'tabwin.py':   # the pipe for the shared tab, which has another name and opens no other
                self.assertNotIn('WaitNamedPipe', text); self.assertNotIn('CreateFile', text); self.assertEqual(re.findall(r'\\pipe\\([\w.]*)', text), ['DENBOX.Tab.'])
            elif f.parent.name == 'tab': self.assertEqual(re.findall(r'"(DENBOX\.[\w.]*)"', text), ['DENBOX.Tab.']); self.assertEqual(text.count('new NamedPipeClientStream('), 1)
            else: self.assertNotIn('NamedPipe', text, f.name)


class Release(unittest.TestCase):
    """SIMULATED, on a made-up PC with a made-up clock: how a profile that DENBOX AI asked for would be given back. No companion does this today."""
    BY_HAND = dict(fan='60 %, set by hand', gpu='power limit 80 %, set by hand')

    def setUp(self):
        self.now, self.pc = 0.0, dict(self.BY_HAND, profile='gaming')
        self.loan = c.Loan('gaming', lambda profile: self.pc.update(profile=profile), lambda: self.now)

    def ask(self, raw):
        """The made-up companion."""
        if json.loads(raw)['ask'] == 'status': self.loan.heard()
        lend = lambda profile: self.loan.lend(profile) or state(profile)
        return c.answered(raw, state(self.loan.profile), lend, lambda: self.loan.back() and state(self.loan.profile))

    def has(self, profile): self.assertEqual(self.pc, dict(self.BY_HAND, profile=profile), 'fans and graphics card stay as they were')

    def test_stop(self):
        self.assertEqual(c.choose(self.ask, 'ai', True)['profile'], 'ai'); self.has('ai')
        self.assertEqual(c.release(self.ask)['profile'], 'gaming'); self.has('gaming')
        self.assertIsNone(c.release(self.ask), 'nothing is lent, so nothing is claimed'); self.has('gaming')

    def test_crash(self):
        c.choose(self.ask, 'ai', True)
        self.loan.tick(); self.has('ai')
        self.loan.tick(there=False); self.has('gaming')

    def test_timeout(self):
        c.choose(self.ask, 'ai', True)
        self.now = c.LEASE - 1; self.loan.tick(); self.has('ai')
        self.assertEqual(c.status(self.ask)['profile'], 'ai')   # a word from the app: the time begins again
        self.now += c.LEASE - 1; self.loan.tick(); self.has('ai')
        self.now += 1; self.loan.tick(); self.has('gaming')

    def test_a_choice_by_hand_stays(self):
        c.choose(self.ask, 'ai', True); self.loan.by_hand('balanced')
        self.assertIsNone(c.release(self.ask)); self.loan.tick(there=False); self.now = 10 * c.LEASE; self.loan.tick(); self.has('balanced')

    def test_what_was_there_before_the_first_change_comes_back(self):
        c.choose(self.ask, 'ai', True); c.choose(self.ask, 'balanced', True)
        self.assertEqual(c.release(self.ask)['profile'], 'gaming'); self.has('gaming')

    def test_without_an_answer_nothing_is_claimed(self):
        self.assertIsNone(c.release(lambda raw: said(v=2, status=state())))
        heard = []
        def lost(raw): heard.append(json.loads(raw)['ask']); return b'' if heard[-1] == 'release' else said(v=1, status=state())
        self.assertIsNone(c.release(lost)); self.assertEqual(heard, ['status', 'release'])


@unittest.skipUnless(sys.platform == 'win32', 'the pipe is one of Windows')
class Pipe(unittest.TestCase):
    def stand_in(self, answer, **more):
        s = c.StandIn(more.pop('sid', c.me()), answer, **more); self.addCleanup(s.close)
        return s

    def why(self, sid=None, **more):
        with self.assertRaises(c.NoAnswer) as e: c.asked(c.question('status'), sid or c.me(), **more)
        return str(e.exception)

    def test_the_same_person(self):
        one = Companion(); s = self.stand_in(one)
        ask = lambda raw: c.asked(raw, c.me())
        self.assertEqual(c.status(ask), state()); self.assertEqual(c.choose(ask, 'ai', True)['profile'], 'ai'); self.assertEqual(len(s.heard), 4)

    def test_nobody_is_there(self):
        clock = time.monotonic()
        self.assertEqual(self.why(), 'missing'); self.assertIsNone(c.status(lambda raw: c.asked(raw, c.me()))); self.assertLess(time.monotonic() - clock, 1)

    def test_a_pipe_for_another_person_is_closed_to_this_one(self):
        """Windows itself refuses: here this test is the stranger."""
        s = self.stand_in(Companion(), sid=ELSEWHERE)
        self.assertEqual(self.why(ELSEWHERE), 'denied'); self.assertEqual(s.heard, [])

    def test_a_pipe_of_another_person_gets_no_question(self):
        """Its rights let everybody in and it has the right name, but the program behind it belongs to somebody else. That somebody is this test, asked for by another SID."""
        s = self.stand_in(Companion(), sid=ELSEWHERE, allowed=c.me()); s.sid = c.me()   # it would listen
        self.assertEqual(self.why(ELSEWHERE), 'stranger'); time.sleep(.2); self.assertEqual(s.heard, [])

    def test_the_companion_does_not_answer_another_person(self):
        s = self.stand_in(Companion()); s.sid = ELSEWHERE
        self.assertIn(self.why(wait=.5), ('gone', 'silent')); self.assertEqual(s.heard, [])

    def test_a_name_that_is_taken(self):
        self.stand_in(Companion())
        with self.assertRaises(PermissionError): c.StandIn(c.me(), Companion())

    def test_silence_and_another_version(self):
        s = self.stand_in(lambda raw: None)
        clock = time.monotonic(); self.assertIn(self.why(wait=.5), ('silent', 'gone')); self.assertLess(time.monotonic() - clock, 2)
        s.close()
        self.stand_in(lambda raw: said(v=2, status=state()))
        self.assertIsNone(c.status(lambda raw: c.asked(raw, c.me())))


if __name__ == '__main__': unittest.main()
