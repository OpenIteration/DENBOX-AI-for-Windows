"""The life of one answer: what was seen goes in, what is to be done comes out (docs/REPLIES.md). Shared by all systems, byte for byte: no model, no network, no clock, no file, no thread, nothing of macOS or Windows.

    state, commands = reduce(state, event, policy, now)

One turn has one state, and reduce() is the only thing that changes it. The page, the host, the program of the model, a tool and the timer all report events; none of them decides that something is done again.
What is decided is given back as commands, which the host carries out. `now` is a clock that only goes forward, in seconds. A state is plain JSON and is never changed in place.

Two rules stand above all others. Work that has been ended is over: every attempt has a number (`gen`), and what an old number says later is not counted. And what may have happened outside is never done a second time:
from the moment in which a step is sent, no repair begins that could send it again.

page() is the same for the message box: from Send to the receipt. circles() looks at a text for going round. asked() knows the questions about the app itself. words() holds every sentence, in English and German."""
import collections, hashlib, json, re

VERSION = 1
PHASES = ('received', 'queued', 'routing', 'loading', 'preparing', 'reading', 'thinking', 'first_text', 'streaming', 'researching', 'tool', 'awaiting_person', 'retry_delay', 'verifying', 'saving', 'rendering', 'over')
OUTCOMES = ('complete', 'partial', 'blocked', 'cancelled', 'failed', 'external_unknown')
DELIVERY = ('none', 'away', 'due', 'missing', 'shown', 'plain', 'lost')   # away: its chat is not in sight, so nobody waits for a sign. missing: it was sent again. plain: as text without form
PERSISTENCE = ('none', 'saved', 'memory', 'unsaved')                      # memory: a temporary chat, which is never kept
RECEIPTS = ('accepted_saved', 'accepted_in_memory', 'waiting_for_model', 'awaiting_consent', 'rejected')   # what the host may say to a message. To a question about one also: unknown, cannot_tell
EFFECTS = ('prepared', 'dispatch_started', 'confirmed', 'rejected', 'outcome_unknown')
HOWS = ('whole', 'limit', 'handed', 'stopped', 'refused', 'empty', 'reasoning', 'broke', 'exit', 'late', 'memory', 'context_full', 'bad_json', 'unauthorized', 'invalid', 'denied', 'rate_limit', 'overload', 'network')
FINAL = ('refused', 'unauthorized', 'invalid', 'denied')                 # the same request would get the same answer
WAITS = ('rate_limit', 'overload', 'network')                            # only these may be tried again after a pause
MODES = ('again', 'continue', 'shorter', 'summarize', 'format')          # how a repair asks. summarize: from results that are there, without tools
WORKER = frozenset(('queued', 'phase', 'alive', 'work', 'text', 'loop', 'ended', 'child', 'probed'))     # these carry the number of their attempt, or they do not count
AFTER = frozenset(('saved', 'save_failed', 'shown', 'undrawn', 'mounted', 'page', 'effect', 'edited', 'deleted', 'tick', 'woke', 'begun', 'restart', 'helped'))   # what still counts when the outcome stands
VERSIONED = frozenset(('effect', 'saved', 'save_failed', 'shown', 'undrawn'))   # these may come without a number. Then they are about version 1
CLOCKS = ('began', 'ticked', 'phase_at', 'alive', 'work', 'seen', 'probe_at', 'asked_at', 'open_at', 'due_at', 'save_at', 'patience', 'tried_at')

POLICY = dict(
    auto=True,          # whether a repair may ask the model again by itself. False: the true state, Stop and the choices stay
    degraded=False,     # the breaker of health.py has opened. A repair neither passes nor resets it
    ready=True,         # the model of this answer can still be used
    outbound=False,     # an answer from outside this computer may be asked for once more without a new yes. Only True where the person's yes covers it
    look=True,          # an open effect may be looked up, without changing anything
    receipt=2, draft=8,                       # the page: seconds until it asks about a message, and until it offers the text again
    queued=5, first=8,                        # seconds until a queue and the phase are spoken of
    probe_first=30, gap=12, probe_every=30,   # when a look at the engine is due: before the first words, after them, and between two looks
    beat=0, jitter=2,                         # seconds between two signs of life, if the program promises them. 0: it does not
    choose=120,         # quiet for so long: Wait or Stop is offered
    stuck=240,          # quiet for so long, and a look has shown that nothing moves: the attempt is ended
    hopeless=1800,      # quiet for so long although something moves
    longest=14400,      # the longest an answer may take, without waiting for the person
    extension=240,      # what Wait gives, once
    repairs=1,          # for one message, whatever the reason. A continuation, a shorter try and a corrected form count alike
    begin=90,           # seconds in which a repair has to begin
    repair_total=900,   # and seconds in which it has to end
    show_late=3, shows=2, restored=8,         # seconds until a saved answer is shown again, how often, and from when on that is said
    save_again=5, save_tries=6,               # seconds until an answer that is not saved is tried again, twice as many each time, and how often. Then it is only said
    pause=2, pause_most=60,                   # seconds before a service that was busy is asked again: twice as many each time, and up to half as many more, so that not everybody comes back at once
    least=200,          # so many letters are worth keeping of an answer that goes round
    jump=30)            # a pause between two events that is longer means that this program itself stood still


def _first(revision): return 1 + 1000 * (revision - 1) if type(revision) is int and revision > 0 else 1   # so no number of an older version is ever one of a newer version


def _new(e, now):
    return dict(v=VERSION, mid=e.get('mid'), room=e.get('room'), turn=e.get('turn'), revision=e.get('revision', 1), route=e.get('route'), away=bool(e.get('away')), temp=bool(e.get('temp')), voice=bool(e.get('voice')), wanted=bool(e.get('wanted')), case=bool(e.get('case')), deep=bool(e.get('deep')),
                receipt='', attempt=0, gen=_first(e.get('revision', 1)), phase='received', outcome=None, why='', delivery='none', persistence='none', mounted=e.get('mounted', True) is not False,
                began=now, ticked=now, phase_at=now, alive=now, work=now, seen=now, last=now, probe_at=None, asked_at=None, open_at=None, due_at=None, save_at=None, patience=None, tried_at=None,
                text=0, useful=0, base=0, before=0, done=None, total=None, unit='', counts={}, ahead=None, moving=None, probes=0, asks='', child='', repeats=False, extended=False,
                repairs=0, open=None, incident=None, cause='', effects={}, looked=[], tools=True, earlier=sorted({str(k) for k, v in e['effects'].items() if v not in ('prepared', 'rejected')}) if isinstance(e.get('effects'), dict) else [], went='', helped=False, saves=0, rescued=False, shows=0, chars=0, files=0, line=None, seqs={}, dropped={}, log=[], lead=0)


# ------------------------------------------------------------------ small things
def _note(s, now, code, **args):
    log = s['log'] + [[s['lead'] + int(max(0, now - s['began'])), code, args]]; s['log'] = log if len(log) <= 24 else log[:6] + log[-18:]


def _drop(s, why): s['dropped'] = {**s['dropped'], why: s['dropped'].get(why, 0) + 1}


def _shift(s, by, now):
    """Time in which nobody could work or look does not count."""
    for k in CLOCKS:
        if s[k] is not None: s[k] = min(now, s[k] + by) if k != 'patience' else s[k] + by


def _to(s, phase, now):
    if s['phase'] != phase: s['phase'], s['phase_at'], s['done'], s['total'], s['unit'] = phase, now, None, None, ''


def _words(s): return s['base'] + s['text']
def _quiet(s, now): return now - max(s['work'], s['seen'])
def _open_effects(s): return [k for k, v in s['effects'].items() if v in ('dispatch_started', 'outcome_unknown')]
def active(s): return bool(s) and s['outcome'] is None


def _gap(p): return min(60, max(POLICY['gap'], p['gap']))   # a slow model gets a larger gap, never an endless one


def usual(samples, least, most, few=20):
    """From when on a time is out of the ordinary for this model, this kind of start and this size, or None while too little is known. samples: seconds of answers that came to their end, the newest last."""
    got = sorted(samples[-200:]); n = len(got)
    if n < few: return None
    mid = got[n // 2]; spread = sorted(abs(x - mid) for x in got)[n // 2]
    return min(most, max(least, got[min(n - 1, int(n * .95))] + 3 * spread))


# ------------------------------------------------------------------ the end of an answer, and its one repair
def _finish(s, now, out, outcome, why='', use='all'):
    """use: 'all' that was written, or 'before': what the attempt before the repair had written, because the repair gave less."""
    s['outcome'], s['why'], s['open'], s['asks'], s['child'], s['asked_at'], s['repeats'] = outcome, why, None, '', '', None, False
    if use == 'before': s['base'], s['text'] = s['before'], 0
    if s['persistence'] == 'none': s['save_at'] = now   # until somebody says that it is saved
    _to(s, 'saving', now); _note(s, now, outcome, why=why, words=_words(s))
    out.append(dict(do='finish', outcome=outcome, why=why, use=use)); out.append(dict(do='save'))


def _barred(s, p, cause, delay):
    """Why no repair begins, or ''."""
    if _open_effects(s): return 'effect'
    if cause in FINAL: return 'final'
    if not p['auto']: return 'off'
    if s['repairs'] >= p['repairs']: return 'spent'
    if s['away'] and not p['outbound']: return 'away'
    if s['voice']: return 'voice'
    if s['case'] and (_words(s) or cause == 'loop'): return 'case'     # a legal case: parts of two attempts are never joined, and what is there is left to the person
    if s['deep'] and cause == 'reasoning': return 'deep'                # the person asked for long thinking, and the second try would be a short one
    if p['degraded']: return 'degraded'
    if not p['ready']: return 'model'
    if delay > p['begin']: return 'long'
    return ''


def _choices(s, cause):
    if s['away'] and cause in FINAL + WAITS: return ['again'] if cause in WAITS else []
    if cause == 'refused': return []
    return (['continue'] if _words(s) else []) + ['again', 'other_model']


def _over(s, p, now, out, cause, bar):
    """The attempt has ended without its end, and nothing is repaired any more: what is there stays, and the person chooses. Whatever ended it: with an open step outside nobody knows how it went."""
    if _open_effects(s):
        _finish(s, now, out, 'external_unknown', cause)
        for k in _open_effects(s): _ask_effect(s, p, k, now, out)
        return
    use = 'before' if s['before'] > _words(s) else 'all'; words = s['before'] if use == 'before' else _words(s)
    _finish(s, now, out, 'partial' if words else 'blocked' if cause in FINAL or bar == 'model' else 'failed', cause, use)
    if choices := _choices(s, cause): out.append(dict(do='offer', choices=choices, cause=cause, barred=bar))


def _repair(s, p, now, out, cause, running, keep=None, delay=0):
    """running: its program still works and has to be ended first. keep: so many letters of this attempt are worth keeping."""
    if keep is not None: s['text'] = max(0, min(s['text'], keep))
    words, bar = _words(s), _barred(s, p, cause, delay)
    if running: out.append(dict(do='cancel', gen=s['gen'], keep=s['text'] if keep is not None else None))
    s['gen'] += 1; s['cause'], s['moving'], s['probe_at'], s['repeats'] = cause, None, None, False
    if s['incident'] is None: s['incident'] = '%s-%d' % (s['turn'], s['gen'])
    _note(s, now, 'trouble', cause=cause, words=words)
    if bar: return _over(s, p, now, out, cause, bar)
    s['effects'] = {k: 'rejected' if v == 'prepared' else v for k, v in s['effects'].items()}   # it was never sent, and its attempt cannot send it any more
    short = cause == 'loop' and words < p['least']
    mode = 'summarize' if 'confirmed' in s['effects'].values() or s['counts'].get('results') else 'format' if cause == 'bad_json' else 'shorter' if cause in ('memory', 'context_full') else 'continue' if words and not short else 'again'
    s['before'] = words if mode != 'continue' else 0; s['base'], s['text'], s['useful'] = words if mode == 'continue' else 0, 0, 0
    s['repairs'] += 1; s['open'] = dict(id='r%s-%d' % (s['turn'], s['gen']), gen=s['gen'], mode=mode, cause=cause, after=delay); s['open_at'], s['tried_at'] = now, now
    _to(s, 'retry_delay', now); _note(s, now, 'repair', mode=mode, cause=cause)
    out.append(dict(do='start', mode=mode, cause=cause, route=s['route'], after=delay, keep=s['base'], tools=False, incident=s['incident'], id=s['open']['id'], gen=s['gen']))


def _ask_effect(s, p, k, now, out):
    if s['effects'].get(k) == 'dispatch_started': s['effects'] = {**s['effects'], k: 'outcome_unknown'}; _note(s, now, 'effect_unknown')
    if p['look'] and k not in s['looked']: s['looked'] = s['looked'] + [k]; out.append(dict(do='check_effect', effect=k))   # once, and it only looks


def _withdraw(s, out):
    """No step may begin any more in this turn: neither one that was prepared nor one that is asked for later."""
    s['tools'] = False; out.append(dict(do='release')); s['effects'] = {k: 'rejected' if v == 'prepared' else v for k, v in s['effects'].items()}


def _cancel(s, p, now, out, why):
    """The person ended it. Nothing that waits begins any more, and nothing late counts."""
    if s['attempt'] and not s['open']: out.append(dict(do='cancel', gen=s['gen'], keep=None))
    s['gen'] += 1; _withdraw(s, out)
    for k in _open_effects(s): _ask_effect(s, p, k, now, out)
    _finish(s, now, out, 'cancelled', why, 'before' if s['before'] > _words(s) else 'all')


# ------------------------------------------------------------------ the events
def _begun(s, e, p, now, out):
    gen = e.get('gen')
    if s['outcome'] is not None or gen != s['gen'] or (s['open'] and e.get('command') != s['open']['id']) or (not s['open'] and s['attempt']):   # too late, or a second one: it must not write
        _drop(s, 'late'); return out.append(dict(do='cancel', gen=gen, keep=None)) if gen != s['gen'] or s['open'] or s['outcome'] is not None else None
    s['attempt'] += 1; s['open'] = None; s['alive'] = s['work'] = s['seen'] = now; s['moving'] = None; s['seqs'] = {}; s['counts'] = {k: v for k, v in s['counts'].items() if k == 'results'}
    _to(s, e.get('phase') or 'loading', now); _note(s, now, 'begun', attempt=s['attempt'])


def _queued(s, e, p, now, out): _to(s, 'queued', now); s['ahead'], s['alive'] = e.get('ahead'), now   # it counts for `begin` seconds: who holds the queue says it again for as long as it is true
def _alive(s, e, p, now, out): s['alive'] = now


def _measure(s, done, total, unit, now):
    """A count that has grown is useful work. The total is only kept with a count that was measured."""
    if type(done) is not int or done < 0: return
    if done > s['counts'].get(unit, -1): s['counts'] = {**s['counts'], unit: done}; s['work'] = s['alive'] = now; s['moving'] = None
    s['done'], s['unit'] = done, unit
    if type(total) is int and total >= done and total > 0: s['total'] = total


def _phase(s, e, p, now, out):
    if e.get('phase') not in PHASES[1:12]: return _drop(s, 'odd')
    if e['phase'] != s['phase']: s['work'] = s['alive'] = now; _note(s, now, e['phase'])
    if e['phase'] in ('researching', 'tool'): s['went'] = s['went'] or 'perhaps'
    _to(s, e['phase'], now); _measure(s, e.get('done'), e.get('total'), str(e.get('unit') or e['phase']), now)


def _work(s, e, p, now, out): _measure(s, e.get('done'), e.get('total'), str(e.get('unit') or 'steps'), now)


def _text(s, e, p, now, out):
    start, end = e.get('start', 0), e.get('end')
    if type(start) is not int or type(end) is not int or not 0 <= start <= end: return _drop(s, 'odd')
    old = bool(e.get('old'))   # written some time ago and shown only now: it is there, and the silence goes on
    if not old: s['alive'] = now
    if end <= s['text']: return _drop(s, 'twice')
    if start > s['text']:   # a part is missing: the whole text is asked for, and nothing is guessed
        _drop(s, 'gap'); return out.append(dict(do='snapshot', gen=s['gen'], have=s['text']))
    useful = e.get('useful', end); s['text'] = end
    if useful > s['useful']:
        s['useful'] = useful
        if not old: s['seen'] = now; s['moving'] = None
        if s['phase'] != 'streaming': _to(s, 'streaming', now); _note(s, now, 'streaming')


def _loop(s, e, p, now, out):
    if (s['wanted'] or e.get('wanted')) and e.get('sure'): return   # asked for, or perhaps: nothing is ended
    if not e.get('sure'): s['repeats'] = e.get('seems', True) is not False; return   # only a line, and it goes when something new comes
    _repair(s, p, now, out, 'loop', True, e.get('keep'))


def _child(s, e, p, now, out):
    what = e.get('what')
    s['went'] = s['went'] or 'perhaps'   # another worker: whether it asked somebody outside is not known here
    if what == 'begun': s['child'] = str(e.get('name') or 'tool'); _to(s, 'researching' if s['child'] == 'research' else 'tool', now); s['work'] = s['alive'] = now; _note(s, now, 'child')
    elif what == 'moved': s['work'] = s['alive'] = now; _measure(s, e.get('done'), e.get('total'), str(e.get('unit') or 'steps'), now)
    elif what == 'ended':
        s['child'] = ''; s['work'] = now
        if e.get('results'): s['counts'] = {**s['counts'], 'results': s['counts'].get('results', 0) + 1}
        _to(s, 'thinking', now)


def _probed(s, e, p, now, out):
    if e.get('alive') is False: return _repair(s, p, now, out, 'exit', True)
    if e.get('alive'): s['alive'] = now
    s['moving'] = e.get('moving') if type(e.get('moving')) is bool else None


def _ended(s, e, p, now, out):
    how = e.get('how') if e.get('how') in HOWS else 'broke'
    if s['open']: return _drop(s, 'late')
    if type(e.get('chars')) is int: s['text'] = max(0, e['chars'])
    if e.get('files'): s['files'] = 1
    if how == 'handed': s['went'] = s['went'] or 'perhaps'; s['child'] = s['child'] or 'handed'; _to(s, 'researching', now); s['work'] = now; return _note(s, now, 'child')
    if how == 'stopped': return _cancel(s, p, now, out, 'stopped')
    if _open_effects(s): s['cause'] = how; return _over(s, p, now, out, how, 'effect')
    if how == 'whole' and not s['text'] and not s['files']: how = 'empty'
    if how == 'whole': return _finish(s, now, out, 'complete')
    if how == 'limit': _finish(s, now, out, 'partial', 'limit'); return out.append(dict(do='offer', choices=['continue'], cause='limit', barred=''))
    _repair(s, p, now, out, how, False, delay=_pause(s, p, how, e.get('after')))


def _pause(s, p, how, after):
    """Seconds before the same is asked again. What the service asked for counts, however long it is: then there is no try, and it is said. Never earlier than it asked, and never all at the same moment: the share comes from the number of the message, which is random."""
    after = 1e9 if after != after else min(after, 1e9) if type(after) in (int, float) and after >= 0 else 0
    if how not in WAITS: return after
    share = int(hashlib.sha256(('%s %s' % (s['mid'], s['gen'])).encode('utf-8', 'replace')).hexdigest()[:8], 16) / 2 ** 32
    return after + p['pause'] * share / 2 if after else min(p['pause_most'], p['pause'] * 2 ** s['repairs']) * (1 + share / 2)


def _asks(s, e, p, now, out):
    if not s['asks']: s['asked_at'] = now
    s['asks'] = str(e.get('what') or 'choice'); _to(s, 'awaiting_person', now); _note(s, now, 'asks', what=s['asks'])


def _answered(s, e, p, now, out):
    if not s['asks']: return
    _shift(s, now - s['asked_at'], now); s['asks'], s['asked_at'] = '', None
    if e.get('ok') is False: return _cancel(s, p, now, out, 'declined')
    _to(s, 'tool' if s['child'] else 'thinking' if s['attempt'] else 'received', now); s['work'] = now


def _effect(s, e, p, now, out):
    _step(s, e, p, now, out)
    if s['open'] and s['outcome'] is None and (_open_effects(s) or 'confirmed' in s['effects'].values() and s['open']['mode'] != 'summarize'): s['gen'] += 1; _over(s, p, now, out, s['cause'], 'effect')   # a second try was decided, and now it turns out that a step went out: it would not know


def _step(s, e, p, now, out):
    """What a step outside has come to. It is written down also when the answer is over, and never begins anything."""
    k, to = str(e.get('effect')), e.get('to'); was = s['effects'].get(k); goes = to in ('prepared', 'dispatch_started')
    if to not in EFFECTS: return _drop(s, 'odd')
    counts = s['outcome'] is None and e.get('gen', s['gen']) == s['gen'] and s['tools'] and not s['open']
    if goes and (was in ('dispatch_started', 'outcome_unknown', 'confirmed') or k in s['earlier']): return out.append(dict(do='block_effect', effect=k))   # it may have happened already
    if to == 'prepared' and not counts: return out.append(dict(do='block_effect', effect=k))
    if was == to or was == 'confirmed': return
    if was == 'rejected' and to != 'prepared' and not (to == 'confirmed' and e.get('proof')):   # it did not happen, and only a proof that the ledger holds can say otherwise
        return out.append(dict(do='block_effect', effect=k)) if to == 'dispatch_started' else _drop(s, 'odd')
    s['effects'] = {**s['effects'], k: to}; _note(s, now, 'effect_' + to)
    if to != 'prepared' and to != 'rejected': s['went'] = 'step'
    if to == 'dispatch_started':
        s['work'] = now
        if not counts: out.append(dict(do='block_effect', effect=k)); _ask_effect(s, p, k, now, out)   # sent in the moment of Stop or of a withdrawal: if it has not gone yet it must not go, and if it has nobody knows
    elif to == 'outcome_unknown': _ask_effect(s, p, k, now, out)
    elif to in ('confirmed', 'rejected') and s['outcome'] is not None and was and was != 'prepared' and not _open_effects(s): out.append(dict(do='tell', code='effect_' + to, args={}))


def _saved(s, e, p, now, out):
    chars = e.get('chars')
    if s['outcome'] is None:   # a child has written the answer
        s['base'], s['text'] = 0, chars if type(chars) is int else s['text']
        _written(s, p, now, out); out[:] = [c for c in out if c['do'] != 'save']   # it is saved already
    s['persistence'] = 'memory' if s['temp'] else 'saved'; s['save_at'] = None; s['rescued'] = bool(e.get('part')); s['chars'] = chars if type(chars) is int else _words(s); _note(s, now, 'saved', **(dict(part=1) if s['rescued'] else {}))
    if s['delivery'] not in ('shown', 'plain') or e.get('new'): _deliver(s, now, out, False)


def _written(s, p, now, out):
    """Another worker has written the answer, so its turn is over."""
    s['gen'] += 1; open_ = _open_effects(s); _finish(s, now, out, *(('external_unknown', 'broke') if open_ else ('complete', '') if s['text'] or s['files'] else ('failed', 'empty')))
    for k in open_: _ask_effect(s, p, k, now, out)


def _deliver(s, now, out, again):
    if s['mounted']:
        s['delivery'], s['due_at'] = 'due', now; _to(s, 'rendering', now)
        if again: out.append(dict(do='show', plain=False))
    else: s['delivery'], s['due_at'] = 'away', None; _to(s, 'over', now)


def _save_failed(s, e, p, now, out):
    if s['outcome'] is None:
        if type(e.get('chars')) is not int: return _drop(s, 'odd')   # there is no answer yet that could be unsaved, and the turn goes on
        s['base'], s['text'] = 0, max(0, e['chars']); _written(s, p, now, out)
    s['persistence'], s['save_at'] = 'unsaved', now if s['saves'] < p['save_tries'] else None; _note(s, now, 'unsaved', why=str(e.get('why') or 'other'))
    if s['delivery'] == 'none': _deliver(s, now, out, False)


def _mounted(s, e, p, now, out):
    on = e.get('on') is not False; was, s['mounted'] = s['mounted'], on
    if on and not was and s['delivery'] in ('away', 'lost'): s['shows'] = 0; _deliver(s, now, out, False)
    elif not on and s['delivery'] in ('due', 'missing'): s['delivery'], s['due_at'] = 'away', None


def _page(s, e, p, now, out):
    if e.get('up') is False: return _mounted(s, dict(on=False), p, now, out)
    s['mounted'] = True   # it has lost what it knew: it gets everything again, also what it had shown
    if s['outcome'] is not None and s['persistence'] != 'none': s['shows'] = 0; _deliver(s, now, out, True)
    elif s['outcome'] is None: out.append(dict(do='show', plain=False)); s['line'] = None


def _shown(s, e, p, now, out):
    if s['delivery'] not in ('due', 'missing', 'away', 'lost'): return
    if type(e.get('chars')) is int and s['chars'] and e['chars'] != s['chars']: return _drop(s, 'odd')   # another text than the one that is saved
    late = s['shows'] and (s['delivery'] == 'lost' or s['due_at'] is not None and now - s['due_at'] >= p['restored']); s['delivery'], s['due_at'] = 'plain' if e.get('plain') else 'shown', None; _to(s, 'over', now); _note(s, now, 'shown')
    if late: out.append(dict(do='tell', code=_kind(s, 'restored'), args={}))


def _undrawn(s, e, p, now, out):
    if s['delivery'] in ('due', 'missing') and s['shows'] <= p['shows']: s['shows'] = p['shows'] + 1; s['delivery'] = 'missing'; out.append(dict(do='show', plain=True)); _note(s, now, 'plain')


def _tick(s, e, p, now, out):
    s['ticked'] = now
    if s['outcome'] is None: _watch(s, p, now, out)
    if s['delivery'] in ('due', 'missing') and s['due_at'] is not None and now - s['due_at'] >= p['show_late'] * (s['shows'] + 1):
        if s['shows'] <= p['shows']: s['shows'] += 1; s['delivery'] = 'missing'; out.append(dict(do='show', plain=s['shows'] > p['shows'])); _note(s, now, 'show_again')
        else: s['delivery'], s['due_at'] = 'lost', None; _note(s, now, 'lost')
    if s['outcome'] is not None and s['save_at'] is not None and now - s['save_at'] >= _resave(s, p):   # nobody has said that it is saved
        s['saves'] += 1; s['save_at'] = now if s['saves'] < p['save_tries'] else None; out.append(dict(do='save_again'))
        if s['persistence'] != 'unsaved': s['persistence'] = 'unsaved'; _note(s, now, 'unsaved', why='silent'); s['delivery'] == 'none' and _deliver(s, now, out, False)


def _resave(s, p): return p['save_again'] * 2 ** min(s['saves'], 20)


def _watch(s, p, now, out):
    """Silence. One reading is never enough to end something: a look at the engine has to agree, or a very long time has to pass."""
    if s['asks']: return
    if s['open']:
        if now - s['open_at'] >= p['begin'] + s['open']['after']: s['gen'] += 1; _over(s, p, now, out, s['cause'], 'not_begun')
        return
    if not s['attempt'] and s['receipt'] == 'waiting_for_model': return   # until there is a model nobody works on it, and the person knows
    if not s['attempt'] and not s['child']:
        if now - max(s['began'], s['alive']) >= p['begin']: s['gen'] += 1; _over(s, p, now, out, 'not_begun', 'not_begun')   # no program has ever said that it began. One that begins later is ended at once
        return
    if now - s['began'] >= p['longest'] or s['tried_at'] is not None and now - s['tried_at'] >= p['repair_total'] and not s['child'] and _quiet(s, now) >= _gap(p):
        out.append(dict(do='cancel', gen=s['gen'], keep=None)); s['gen'] += 1; return _over(s, p, now, out, 'long', 'long')
    if not s['attempt']: return
    quiet, waits = _quiet(s, now), s['patience'] is not None and now < s['patience']; first = s['phase'] != 'streaming'
    mute = p['beat'] and now - s['alive'] >= 3 * p['beat'] + p['jitter']
    if (quiet >= (p['probe_first'] if first else _gap(p)) or mute) and (s['probe_at'] is None or now - s['probe_at'] >= p['probe_every']): s['probe_at'] = now; s['probes'] += 1; out.append(dict(do='probe', gen=s['gen']))
    if waits or s['child']: return
    if quiet >= p['stuck'] and s['moving'] is False or quiet >= p['hopeless']: _repair(s, p, now, out, 'stalled', True)


def _extend(s, e, p, now, out):
    if not s['extended']: s['extended'] = True; s['patience'] = now + p['extension']; _note(s, now, 'waits')


def _repair_failed(s, e, p, now, out):
    if s['open'] and e.get('command') == s['open']['id']: s['gen'] += 1; _over(s, p, now, out, s['cause'], str(e.get('why') or 'not_begun'))


def _revoked(s, e, p, now, out):
    what = e.get('what') or 'all'
    if what == 'all' or what == 'outbound' and s['away'] or what == 'tools' and (s['child'] or s['phase'] in ('tool', 'researching') or s['effects'] and not s['open']): return _cancel(s, p, now, out, 'permission')
    _withdraw(s, out)


def _stop(s, e, p, now, out): _cancel(s, p, now, out, 'stopped')


def _gone(s, why, p, now, out):
    if s['outcome'] is None: _cancel(s, p, now, out, why)
    s['effects'] = {k: 'rejected' if v == 'prepared' else v for k, v in s['effects'].items()}   # it was never sent, and never will be
    s['gen'] += 1; s['delivery'], s['due_at'], s['mounted'], s['why'], s['save_at'] = 'none', None, False, why, None; _to(s, 'over', now)


def _edited(s, e, p, now, out): _gone(s, 'edited', p, now, out)
def _deleted(s, e, p, now, out): _gone(s, 'deleted', p, now, out); s['save_at'], s['persistence'], s['log'] = None, 'none', []; out[:] = [c for c in out if c['do'] != 'save']; out.append(dict(do='forget'))


def _restart(s, e, p, now, out):
    """The app was closed or ended while this was going on. Nothing is asked again by itself; what was sent is only looked at. since: seconds since the message was sent, by the clock on the wall: the times of “What happened?” go on from there, and never back."""
    had, since = max([r[0] for r in s['log']] + [0]), e.get('since'); s['lead'] = max(had, int(min(since, 1e9))) if type(since) in (int, float) and since == since else had
    for k in CLOCKS: s[k] = now if s[k] is not None else None
    ended = s['outcome'] is not None
    s['line'], s['mounted'], s['patience'], s['seqs'], s['asks'] = None, False, None, {}, ''
    if s['outcome'] is None: s['gen'] += 1; _over(s, p, now, out, 'interrupted', 'effect' if _open_effects(s) else 'restart')
    elif s['delivery'] in ('due', 'missing', 'lost'): s['delivery'], s['due_at'] = 'away', None
    for k in _open_effects(s): _ask_effect(s, p, k, now, out)
    if ended and s['persistence'] in ('none', 'unsaved') and s['why'] not in ('edited', 'deleted'):   # it had ended, and whether it was saved nobody has noted: the host looks, and until then it counts as not saved
        s['saves'], s['save_at'] = 1, now; out.append(dict(do='save_again'))
        if s['persistence'] == 'none': s['persistence'] = 'unsaved'; _note(s, now, 'unsaved', why='closed')
        s['rescued'] = True


def _helped(s, e, p, now, out):
    """Somebody outside is asked for this answer after a yes (replyonline.py). what: 'perhaps' right before the text goes, 'text' when it has gone."""
    s['went'] = s['went'] or 'perhaps'; s['helped'] = s['helped'] or e.get('what') == 'text'


def _woke(s, e, p, now, out): s['probe_at'], s['moving'] = None, None; out.append(dict(do='recheck')); _note(s, now, 'woke')


DO = dict(begun=_begun, queued=_queued, phase=_phase, alive=_alive, work=_work, text=_text, loop=_loop, ended=_ended, child=_child, probed=_probed, asks=_asks, answered=_answered, effect=_effect, saved=_saved, save_failed=_save_failed,
          mounted=_mounted, page=_page, shown=_shown, undrawn=_undrawn, tick=_tick, woke=_woke, extend=_extend, repair_failed=_repair_failed, stop=_stop, edited=_edited, deleted=_deleted, revoked=_revoked, restart=_restart, helped=_helped)
EVENTS = ('accept', *DO)
COMMANDS = ('receipt', 'status', 'probe', 'cancel', 'start', 'snapshot', 'finish', 'save', 'save_again', 'show', 'offer', 'tell', 'check_effect', 'block_effect', 'release', 'recheck', 'quarantine', 'forget')


TICK = 10   # seconds after which it is looked at again at the latest, while it goes on


def reduce(state, event, policy=None, now=0.0):
    """(the new state, what is to be done). It never raises, and what does not count changes nothing but a number under `dropped`."""
    p = {**POLICY, **policy} if policy else POLICY; kind = event.get('kind') if isinstance(event, dict) else None; out = []
    if state is None:
        if kind != 'accept': return None, []
        s = _new(event, now); s['receipt'] = event.get('receipt') if event.get('receipt') in RECEIPTS else 'accepted_in_memory' if s['temp'] else 'accepted_saved'
        if s['receipt'] == 'awaiting_consent': s['asks'], s['asked_at'], s['phase'] = 'consent', now, 'awaiting_person'
        elif s['receipt'] == 'waiting_for_model': s['phase'] = 'queued'
        _note(s, now, 'arrived'); out.append(dict(do='receipt', status=s['receipt'])); return _end(s, p, now, out)
    if kind not in DO: return state, []
    s = dict(state)
    if event.get('room', s['room']) != s['room'] or event.get('turn', s['turn']) != s['turn']: _drop(s, 'stray'); return s, _named(s, [dict(do='quarantine')])
    if 'revision' in event and event['revision'] != s['revision'] or 'revision' not in event and 'gen' not in event and kind in VERSIONED and s['revision'] not in (None, 1): _drop(s, 'late'); return s, []   # about an older version
    if kind in WORKER:
        if event.get('gen') != s['gen'] or s['outcome'] is not None or s['open']: _drop(s, 'late'); return s, []
        if not s['attempt'] and kind not in ('queued', 'child'): _drop(s, 'odd'); return s, []   # nobody has begun
        who, n = event.get('producer') or '', event.get('seq')
        if type(n) is int and kind != 'text':   # the parts of a text have their places, so they may come in any order
            if n <= s['seqs'].get(who, -1): _drop(s, 'twice'); return s, []
            s['seqs'] = {**s['seqs'], who: n}
    elif s['outcome'] is not None and kind not in AFTER: _drop(s, 'late'); return s, []
    gap = now - s['last']
    if kind == 'restart': pass
    elif kind == 'woke' or gap < 0 or gap > p['jump'] and s['outcome'] is None: _shift(s, gap, now)   # sleep, a pause of the whole program, or a clock that was set
    s['last'] = now
    try:
        DO[kind](s, event, p, now, out)
        if kind != 'tick' and s['outcome'] is None and now - s['ticked'] >= TICK: _tick(s, {}, p, now, out)   # words that keep coming put the timer off again and again. A limit counts all the same
    except (TypeError, ValueError, KeyError, AttributeError, ArithmeticError): s = dict(state, last=now); _drop(s, 'odd'); return s, []   # an event of a wrong form is no event
    return _end(s, p, now, out)


def _named(s, out):
    for c in out: c.setdefault('turn', s['turn']); c.setdefault('room', s['room']); c.setdefault('gen', s['gen'])
    return out


def _end(s, p, now, out):
    got = line(s, p, now); got = [got[0], got[1]] if got else None
    if got != s['line']: out.append(dict(do='status', code=got[0] if got else '', args=got[1] if got else {}, actions=actions(s, got[0]) if got else [], fresh=not s['line'] or not got or got[0] != s['line'][0])); s['line'] = got   # fresh: worth saying aloud; a number that has grown is not
    return s, _named(s, out)


LEDGER = dict(proposed='prepared', awaiting='prepared', authorized='prepared', executing='dispatch_started', confirmed='confirmed', failed='rejected', cancelled='rejected', unknown='outcome_unknown')


def ledger(rows):
    """The steps of a message as the ledger of the app (ledger.py) has them, in the words of this file: {id: state}. The ledger is the one place that says it, here it is only read. A state that this file does not know is not known.
    A file that was written is no step outside: it can be written twice without harm."""
    out = {}
    for r in rows or ():   # a row: {id, state, kind}
        if not isinstance(r, dict) or r.get('kind') != 'file' and r.get('id') in (None, ''): out['led-nameless'] = 'outcome_unknown'   # a step of which nobody can say which one it is
        elif r.get('kind') != 'file': out['led-%s' % r['id']] = LEDGER.get(r.get('state') if isinstance(r.get('state'), str) else None, 'outcome_unknown')
    return out


def may_send(state, effect, gen):
    """Asked right before a step goes out: whether this attempt still counts, nobody has taken the permission back, and the step has certainly not been sent before, also not for an older version of this answer."""
    return bool(state) and state['outcome'] is None and gen == state['gen'] and not state['open'] and not state['asks'] and state['tools'] and effect not in state['earlier'] and state['effects'].get(effect) in (None, 'prepared')


def valid(state, command):
    """Asked right before a command is carried out, by the thread that also hears Stop: whether it still counts."""
    if not state: return False
    if command.get('do') == 'start': return state['outcome'] is None and bool(state['open']) and state['open']['id'] == command.get('id') and state['gen'] == command.get('gen')
    if command.get('do') in ('show', 'check_effect'): return state['why'] != 'deleted'
    return True


def due(state, policy=None, now=0.0):
    """Seconds until the next tick is needed, or None: then no timer runs. While the person is asked, and after the end, there is none."""
    if not state: return None
    p = {**POLICY, **policy} if policy else POLICY; at = []
    if state['outcome'] is None and not state['asks'] and (state['attempt'] or state['receipt'] != 'waiting_for_model'):
        quiet = now - _quiet(state, now); marks = [state['began'] + p['queued'], state['began'] + p['first'], max(state['began'], state['alive']) + p['begin'], quiet + p['first'], quiet + _gap(p), quiet + p['probe_first'], quiet + p['choose'], quiet + p['stuck']]
        at.append(min([m for m in marks if m > now] + [max(now, m) for m in (state['ticked'] + TICK, state['began'] + p['longest'])]))
    if state['delivery'] in ('due', 'missing') and state['due_at'] is not None: at.append(state['due_at'] + p['show_late'] * (state['shows'] + 1))
    if state['outcome'] is not None and state['save_at'] is not None: at.append(state['save_at'] + _resave(state, p))
    return max(0.0, min(at) - now) if at else None


# ------------------------------------------------------------------ what is said while it goes on: one line, from what was measured
ACTIONS = dict(quiet_choose=['wait', 'stop'], still_choose=['wait', 'stop'], quiet_last=['stop'], still_last=['stop'], away_choose=['wait', 'stop'], repeats=['stop'], unsaved=['copy'], unsaved_memory=['copy'], lost=['copy'], lost_memory=['copy'])
COUNTED = dict(reading=('sections', 'pages', 'files', 'words', 'parts'), preparing=('files', 'pages', 'parts'))


def actions(s, code): return [a for a in ACTIONS.get(code, []) if a != 'wait' or not s['extended']]   # Wait counts once, so it is offered once


def line(s, p, now):
    """(code, numbers) or None. Nothing here is guessed: a part of a whole is only named if both were counted."""
    got = _line(s, p, now); return got and (_kind(s, got[0]), got[1])


def _kind(s, code): return code + '_memory' if s['temp'] and code + '_memory' in EN else code   # nothing of a temporary chat is ever saved, so no sentence may say so


def _line(s, p, now):
    if s['outcome'] is not None:
        if s['why'] in ('edited', 'deleted'): return None
        if s['rescued']: return 'rescued', {}
        if s['persistence'] == 'unsaved': return 'unsaved', {}
        if _open_effects(s): return 'effect_unknown', {}   # also after Stop: that is when it matters most
        if s['delivery'] == 'lost': return 'lost', {}
        if s['outcome'] in ('partial', 'failed', 'blocked') and s['why'] not in ('refused', 'limit'):
            by_hand = '' if s['repairs'] or s['why'] == 'interrupted' else 'case' if s['case'] else 'away' if s['away'] and 'gave_up_' + s['why'] not in EN else ''
            return next(c for c in ('gave_up_' + (by_hand or s['why']), 'gave_up') if c in EN), (dict(words=1) if s['outcome'] == 'partial' else {})
        return None
    if s['asks']: return 'asks_' + s['asks'] if 'asks_' + s['asks'] in EN else 'asks', {}
    if s['open']: return ('repair_' + s['cause'] if 'repair_' + s['cause'] in EN else 'repair'), dict(kept=1) if s['base'] else {}
    if not s['attempt'] and not s['child']:
        if s['receipt'] == 'waiting_for_model': return 'waits_model', {}
        if now - s['began'] < p['queued']: return None
        if s['phase'] != 'queued': return 'not_yet', {}   # nobody has said that something is before it
        return ('queued_ahead', dict(ahead=s['ahead'])) if type(s['ahead']) is int and s['ahead'] > 0 else ('queued', {})
    quiet, streaming = _quiet(s, now), s['phase'] == 'streaming'; seconds = lambda: int(quiet // 30 * 30) if quiet >= 60 else int(quiet // 5 * 5)
    if s['patience'] is not None and now < s['patience'] and quiet >= _gap(p): return 'waiting', {}
    if quiet >= p['choose'] and not s['child']: return ('away_choose' if s['away'] else ('still_' if s['moving'] is False else 'quiet_') + ('last' if s['extended'] else 'choose')), dict(seconds=seconds())
    if s['repeats'] and quiet < _gap(p): return 'repeats', {}
    if streaming: return (('quiet_still' if s['moving'] is False else 'quiet_moving' if s['moving'] else 'quiet'), dict(seconds=seconds())) if quiet >= _gap(p) else None
    if now - max(s['began'], s['tried_at'] or 0) < p['first'] and now - s['phase_at'] < p['first']: return None
    if s['phase'] in COUNTED and s['done'] is not None and s['total'] and s['unit'] in COUNTED[s['phase']]: return s['phase'] + '_part', dict(done=s['done'], total=s['total'], unit=s['unit'])
    if s['moving'] is False and quiet >= p['probe_first']: return 'quiet_still', dict(seconds=seconds())
    return s['phase'] if s['phase'] in EN else 'thinking', {}


EN = dict(
    checking='I’m checking whether your message arrived. Your draft is still here.', unknown='I can’t confirm that your message arrived. Your text is still here.', not_arrived='Your message did not arrive. Your text is still here.',
    waits_model='Your message is saved. It is answered as soon as an AI model is ready.', queued='Your message is queued while the model finishes the previous answer.', queued_ahead='Your message is queued. Ahead of it: {ahead}.',
    not_yet='The model has not begun yet. No answer yet.', routing='Choosing the model for this answer.', loading='The model is still loading. No answer yet.', preparing='Preparing your files. No answer yet.', preparing_part='Preparing your files · {done} of {total} {unit}', reading='Reading your message. No answer yet.', reading_part='Reading your document · {done} of {total} {unit}',
    thinking='The model is working on it. No text yet.', first_text='The model is about to write. No text yet.', researching='Looking things up. No answer yet.', tool='A step of this task is running.', verifying='Checking the result.', saving='Saving the answer.', rendering='Showing the answer.',
    quiet='The model hasn’t produced new text for {seconds} seconds. I’m checking the connection to it.', quiet_moving='No new text for {seconds} seconds. The model is still working.', quiet_still='No new text for {seconds} seconds, and the model shows no progress. I’m watching it.',
    quiet_choose='No new text for {seconds} seconds. You can wait longer or stop.', still_choose='No new text for {seconds} seconds, and the model shows no progress. You can wait longer or stop.', quiet_last='No new text for {seconds} seconds. You can stop it.', still_last='No new text for {seconds} seconds, and the model shows no progress. You can stop it.', away_choose='The model outside this computer has not answered for {seconds} seconds. I won’t ask it again by myself.', waiting='I’m waiting longer, as you asked.',
    repeats='This seems to repeat itself.', asks='I’m waiting for your answer.', asks_permission='I need your permission to go on.', asks_consent='Nothing has been sent yet. Look at the text and decide.', asks_sign_in='I’m waiting for you to sign in.', asks_choice='I’m waiting for your choice.',
    repair='The answer stopped. I’ll try once more with the same model.', repair_loop='I stopped the repeated paragraph and kept the useful part. I’ll try the unfinished section once.', repair_stalled='The model stopped making progress. I’ll try once more with the same model.', repair_exit='The model ended unexpectedly. I’ll try once more with the same model.',
    repair_empty='The model gave no answer. I’ll ask it once more.', repair_reasoning='The model gave no answer. I’ll ask it once more for a short one.', repair_memory='Memory ran out. I’ll try once more with a shorter part of the chat.', repair_context_full='The chat is too long for the model. I’ll try once more with a shorter part of it.',
    gave_up='The answer could not be finished.', gave_up_not_begun='The model did not begin, so there is no answer.', gave_up_loop='The model repeated itself again, so I stopped it.', gave_up_stalled='The model stopped making progress, so I ended it.', gave_up_exit='The model ended unexpectedly.', gave_up_empty='The model gave no answer.', gave_up_memory='There is too little memory for this answer.',
    gave_up_unauthorized='The service refused the sign-in, so nothing was tried again.', gave_up_rate_limit='The service limits requests at the moment. I won’t ask it again by myself.', gave_up_network='The connection was lost. I won’t send your text again by myself.', gave_up_interrupted='This answer was not finished when DENBOX AI closed.', gave_up_long='This took too long, so I ended it.', gave_up_case='The answer broke off. In a legal case I don’t repeat anything by myself.', gave_up_away='The model outside this computer did not finish. I won’t send your text again by myself.',
    kept='The part that was written is kept.', unsaved='You can read this answer here, but it hasn’t been saved. Copy it before closing DENBOX.', restored='The answer was already saved. I’ve restored it here.', lost='The answer is saved, but it can’t be shown here. Close this window and open DENBOX again.',
    effect_unknown='I can’t confirm whether the last step was done. I won’t do it again.', effect_confirmed='The last step was done after all. I have checked it.', effect_rejected='The last step was not done. I have checked it.',
    now_none='Nothing is being worked on in this chat.', rescued='DENBOX AI closed before this answer was noted as saved. Its end may be missing.', waits_model_memory='Your message is kept in this temporary chat. It is answered as soon as an AI model is ready.', restored_memory='The answer was already there. I’ve shown it again.', lost_memory='The answer is there, but it can’t be shown here. Copy it before you leave this temporary chat.', unsaved_memory='You can read this answer here, but this temporary chat could not keep it. Copy it before closing DENBOX.',
    now_whole='The last answer is finished.', now_limit='The last answer reached its length limit, so it is not finished. You can continue it.', now_partial='The last answer ended early. The part that was written is kept.', now_failed='The last message got no answer.', now_permission='The last answer ended because a permission was withdrawn.', now_declined='The last answer ended because you said no.', now_edited='The last message was changed, so its old answer no longer counts.', now_open='The last answer ended early, with a step outside.', now_stopped='You stopped the last answer.', now_streaming='The model is writing. {chars} characters so far.', now_arrived='Your message arrived.', now_since='It has taken {seconds} seconds so far.', now_since_min='It has taken {minutes} minutes so far.', now_unsaved='The last answer is not saved yet.')
DE = dict(
    checking='Ich prüfe, ob deine Nachricht angekommen ist. Dein Entwurf ist noch da.', unknown='Ich kann nicht bestätigen, dass deine Nachricht angekommen ist. Dein Text ist noch da.', not_arrived='Deine Nachricht ist nicht angekommen. Dein Text ist noch da.',
    waits_model='Deine Nachricht ist gespeichert. Sie wird beantwortet, sobald ein KI-Modell bereit ist.', queued='Deine Nachricht wartet, bis das Modell die vorige Antwort beendet hat.', queued_ahead='Deine Nachricht wartet. Davor: {ahead}.',
    not_yet='Das Modell hat noch nicht begonnen. Es gibt noch keine Antwort.', routing='Das Modell für diese Antwort wird ausgewählt.', loading='Das Modell lädt noch. Es gibt noch keine Antwort.', preparing='Deine Dateien werden vorbereitet. Es gibt noch keine Antwort.', preparing_part='Deine Dateien werden vorbereitet · {done} von {total} {unit}', reading='Deine Nachricht wird gelesen. Es gibt noch keine Antwort.', reading_part='Dein Dokument wird gelesen · {done} von {total} {unit}',
    thinking='Das Modell arbeitet daran. Es gibt noch keinen Text.', first_text='Das Modell beginnt gleich zu schreiben. Es gibt noch keinen Text.', researching='Es wird nachgeschlagen. Es gibt noch keine Antwort.', tool='Ein Schritt dieser Aufgabe läuft.', verifying='Das Ergebnis wird geprüft.', saving='Die Antwort wird gespeichert.', rendering='Die Antwort wird angezeigt.',
    quiet='Seit {seconds} Sekunden kam kein neuer Text. Ich prüfe die Verbindung zum Modell.', quiet_moving='Seit {seconds} Sekunden kam kein neuer Text. Das Modell arbeitet noch.', quiet_still='Seit {seconds} Sekunden kam kein neuer Text, und das Modell kommt nicht voran. Ich achte darauf.',
    quiet_choose='Seit {seconds} Sekunden kam kein neuer Text. Du kannst länger warten oder stoppen.', still_choose='Seit {seconds} Sekunden kam kein neuer Text, und das Modell kommt nicht voran. Du kannst länger warten oder stoppen.', quiet_last='Seit {seconds} Sekunden kam kein neuer Text. Du kannst stoppen.', still_last='Seit {seconds} Sekunden kam kein neuer Text, und das Modell kommt nicht voran. Du kannst stoppen.', away_choose='Das Modell außerhalb dieses Computers hat seit {seconds} Sekunden nicht geantwortet. Ich frage es nicht von selbst noch einmal.', waiting='Ich warte länger, wie du es wolltest.',
    repeats='Das scheint sich zu wiederholen.', asks='Ich warte auf deine Antwort.', asks_permission='Ich brauche deine Erlaubnis, um weiterzumachen.', asks_consent='Es wurde noch nichts gesendet. Sieh dir den Text an und entscheide.', asks_sign_in='Ich warte, bis du dich angemeldet hast.', asks_choice='Ich warte auf deine Auswahl.',
    repair='Die Antwort ist stehen geblieben. Ich versuche es einmal mit demselben Modell.', repair_loop='Ich habe den wiederholten Absatz gestoppt und den nützlichen Teil behalten. Den offenen Teil versuche ich einmal.', repair_stalled='Das Modell kam nicht mehr voran. Ich versuche es einmal mit demselben Modell.', repair_exit='Das Modell wurde unerwartet beendet. Ich versuche es einmal mit demselben Modell.',
    repair_empty='Das Modell gab keine Antwort. Ich frage es noch einmal.', repair_reasoning='Das Modell gab keine Antwort. Ich bitte es einmal um eine kurze.', repair_memory='Der Speicher reichte nicht. Ich versuche es einmal mit einem kürzeren Teil des Chats.', repair_context_full='Der Chat ist zu lang für das Modell. Ich versuche es einmal mit einem kürzeren Teil.',
    gave_up='Die Antwort konnte nicht beendet werden.', gave_up_not_begun='Das Modell hat nicht begonnen, deshalb gibt es keine Antwort.', gave_up_loop='Das Modell hat sich wieder wiederholt, deshalb habe ich es gestoppt.', gave_up_stalled='Das Modell kam nicht mehr voran, deshalb habe ich es beendet.', gave_up_exit='Das Modell wurde unerwartet beendet.', gave_up_empty='Das Modell gab keine Antwort.', gave_up_memory='Für diese Antwort ist zu wenig Speicher frei.',
    gave_up_unauthorized='Der Dienst hat die Anmeldung abgelehnt, deshalb wurde nichts noch einmal versucht.', gave_up_rate_limit='Der Dienst begrenzt gerade die Anfragen. Ich frage ihn nicht von selbst noch einmal.', gave_up_network='Die Verbindung ist abgebrochen. Ich sende deinen Text nicht von selbst noch einmal.', gave_up_interrupted='Diese Antwort war nicht fertig, als DENBOX AI geschlossen wurde.', gave_up_long='Das hat zu lange gedauert, deshalb habe ich es beendet.', gave_up_case='Die Antwort brach ab. In einem Rechtsfall wiederhole ich nichts von selbst.', gave_up_away='Das Modell außerhalb dieses Computers ist nicht fertig geworden. Ich sende deinen Text nicht von selbst noch einmal.',
    kept='Der geschriebene Teil bleibt erhalten.', unsaved='Du kannst diese Antwort hier lesen, aber sie ist nicht gespeichert. Kopiere sie, bevor du DENBOX schließt.', restored='Die Antwort war schon gespeichert. Ich habe sie hier wiederhergestellt.', lost='Die Antwort ist gespeichert, kann hier aber nicht gezeigt werden. Schließe dieses Fenster und öffne DENBOX noch einmal.',
    effect_unknown='Ich kann nicht bestätigen, ob der letzte Schritt ausgeführt wurde. Ich führe ihn nicht noch einmal aus.', effect_confirmed='Der letzte Schritt wurde doch ausgeführt. Ich habe es geprüft.', effect_rejected='Der letzte Schritt wurde nicht ausgeführt. Ich habe es geprüft.',
    now_none='In diesem Chat wird gerade nichts bearbeitet.', rescued='DENBOX AI wurde geschlossen, bevor vermerkt war, dass diese Antwort gespeichert ist. Ihr Ende kann fehlen.', waits_model_memory='Deine Nachricht bleibt in diesem temporären Chat. Sie wird beantwortet, sobald ein KI-Modell bereit ist.', restored_memory='Die Antwort war schon da. Ich habe sie noch einmal gezeigt.', lost_memory='Die Antwort ist da, kann hier aber nicht gezeigt werden. Kopiere sie, bevor du diesen temporären Chat verlässt.', unsaved_memory='Du kannst diese Antwort hier lesen, aber dieser temporäre Chat konnte sie nicht behalten. Kopiere sie, bevor du DENBOX schließt.',
    now_whole='Die letzte Antwort ist fertig.', now_limit='Die letzte Antwort hat ihre Längengrenze erreicht und ist deshalb nicht fertig. Du kannst sie fortsetzen.', now_partial='Die letzte Antwort endete zu früh. Der geschriebene Teil bleibt erhalten.', now_failed='Auf die letzte Nachricht kam keine Antwort.', now_permission='Die letzte Antwort endete, weil eine Erlaubnis zurückgenommen wurde.', now_declined='Die letzte Antwort endete, weil du Nein gesagt hast.', now_edited='Die letzte Nachricht wurde geändert, deshalb zählt ihre alte Antwort nicht mehr.', now_open='Die letzte Antwort endete zu früh, mit einem Schritt nach außen.', now_stopped='Du hast die letzte Antwort gestoppt.', now_streaming='Das Modell schreibt. Bisher {chars} Zeichen.', now_arrived='Deine Nachricht ist angekommen.', now_since='Es dauert bisher {seconds} Sekunden.', now_since_min='Es dauert bisher {minutes} Minuten.', now_unsaved='Die letzte Antwort ist noch nicht gespeichert.')
UNITS = dict(sections='Abschnitten', pages='Seiten', files='Dateien', words='Wörtern', parts='Teilen')
BUTTONS = dict(en=dict(wait='Wait', stop='Stop', again='Try again', other_model='Choose another model', copy='Copy', happened='What happened?', restore='Put the text back', forget='Delete this record', **{'continue': 'Continue'}),
               de=dict(wait='Warten', stop='Stoppen', again='Noch einmal', other_model='Anderes Modell wählen', copy='Kopieren', happened='Was ist passiert?', restore='Text zurückholen', forget='Diesen Verlauf löschen', **{'continue': 'Fortsetzen'}))


def words(code, args=None, lang='en'):
    """The sentence for a code, '' for none. Only numbers and the names of units are put in."""
    t, args = (DE if lang == 'de' else EN).get(code, ''), dict(args or {})
    if lang == 'de' and args.get('unit') in UNITS: args['unit'] = UNITS[args['unit']]
    kept = args.pop('words', None) if code.startswith('gave_up') else None
    try: t = t.format(**{k: v for k, v in args.items() if type(v) in (int, str)})
    except (KeyError, IndexError): return ''
    return t + (' ' + (DE if lang == 'de' else EN)['kept'] if kept and t else '')


# ------------------------------------------------------------------ questions about the app itself, answered from what was measured
_WHY = (r"why (?:aren['’]?t|are) you (?:not )?(?:answering|responding|replying|writing)(?: me)?", r"why (?:don['’]?t|do) you (?:not )?(?:answer|respond|reply)(?: me)?", r"why (?:is there|do i get|am i getting) no (?:answer|reply|response)", r"(?:are you (?:still )?(?:there|stuck|working|alive|frozen))", r"(?:did you get|have you (?:got|received)) my message",
        r"warum (?:antwortest|schreibst|reagierst) du (?:mir )?(?:denn )?nicht(?: mehr)?", r"wieso (?:antwortest|reagierst) du (?:mir )?(?:denn )?nicht", r"warum (?:kommt|bekomme ich|gibt es) keine antwort", r"bist du (?:noch )?(?:da|dran|abgestürzt|hängengeblieben|hängen geblieben)", r"(?:hängst du|ist meine nachricht angekommen)")
_NOW = (r"what(?:['’]?s| is) (?:going on|happening|the status|taking so long)", r"what are you (?:doing|waiting for)", r"was (?:ist|geht) (?:hier )?(?:gerade )?(?:los|vor sich)", r"was (?:machst du|dauert (?:hier |denn )?so lange|passiert (?:hier |gerade )*)", r"worauf wartest du", r"wie ist der stand")
_PAST = (r"what (?:just )?happened(?: here| there)?", r"what went wrong", r"was ist (?:hier |da |gerade |eben )*(?:passiert|schiefgelaufen|geschehen)")
_STOP = (r"stop(?: it| that| now| answering| writing| generating)?", r"cancel(?: it| that)?", r"stopp?(?: jetzt| das)?", r"hör auf", r"abbrechen", r"brich ab")
_LEAD, _TAIL = r"(?:(?:hey|hi|hello|hallo|ok|okay|so|and|und|please|bitte|denbox|na)[\s,.!]+)*", r"(?:[\s,]+(?:right now|now|please|then|at the moment|here|bitte|jetzt|denn|eigentlich|gerade|denbox))*"
_ASK = [(k, re.compile(_LEAD + '(?:' + '|'.join(v) + ')' + _TAIL + r"[\s?!.…]*", re.I)) for k, v in (('why', _WHY), ('now', _NOW), ('past', _PAST), ('stop', _STOP))]


def asked(text):
    """'why', 'now', 'past' or 'stop' if the whole message is only that, otherwise ''. In quotation marks, or as a part of another question, it is a message like any other."""
    t = str(text or '').strip()
    if not t or len(t) > 80 or '\n' in t or re.search(r'["“”„«»`]', t): return ''
    return next((k for k, r in _ASK if r.fullmatch(t)), '')


_GERMAN = re.compile(r"\b(?:warum|wieso|was|wie|worauf|bist|ist|geht|du|nicht|keine|meine|hängst|bitte|hör|stopp|abbrechen|brich|antwort)\b", re.I)


def language(text): return 'de' if _GERMAN.search(str(text or '')) else 'en'   # for a sentence that asked() knows


def told(state, policy=None, now=0.0, lang='en'):
    """What is going on, in one or two sentences, from what is known of this turn. No model is asked. state None: nothing is going on."""
    if not state: return words('now_none', lang=lang)
    p = {**POLICY, **policy} if policy else POLICY; s = state
    if s['outcome'] is not None:
        if got := line(s, p, now): return words(*got, lang=lang)
        why, what = s['why'], s['outcome']; return words('now_none' if why == 'deleted' else 'now_edited' if why == 'edited' else 'now_whole' if what == 'complete' else ('now_' + why if why in ('permission', 'declined') else 'now_stopped') if what == 'cancelled' else 'now_open' if what == 'external_unknown' else 'now_limit' if why == 'limit' else 'now_partial' if what == 'partial' else 'now_failed', lang=lang)
    got = line(s, {**p, 'first': 0, 'queued': 0}, now); first = words(*got, lang=lang) if got else words('now_streaming', dict(chars=_words(s)), lang) if s['phase'] == 'streaming' else words('thinking', lang=lang)
    took = int(now - s['began']); return ' '.join([words('now_arrived', lang=lang), first] + ([words('now_since', dict(seconds=took), lang) if took < 120 else words('now_since_min', dict(minutes=took // 60), lang)] if took >= 10 else []))


LOG = dict(
    en=dict(arrived='Your message arrived.', begun='The model began.', begun_again='The same model began once more.', loading='It was being loaded.', preparing='Your files were being prepared.', reading='It was reading your message.', thinking='It worked on the answer.', streaming='The first text came.', child='A step of the task began.', researching='Something was looked up.',
            trouble_loop='It repeated itself after {words} characters.', trouble_stalled='It made no progress any more. {words} characters were there.', trouble_exit='It ended unexpectedly. {words} characters were there.', trouble_empty='It gave no answer.', trouble='It could not go on. {words} characters were there.',
            repair='One new try was allowed.', asks='DENBOX asked you something.', waits='You chose to wait longer.', woke='The computer woke up. That time does not count.', unsaved='The answer could not be saved.', saved='The answer was saved.', saved_memory='The answer was kept in this temporary chat.', saved_part='The part that was written down by then was saved.', unsaved_closed='DENBOX AI closed before it was noted that the answer was saved.', unsaved_silent='Nothing confirmed that the answer was saved.', shown='The answer was shown.', show_again='The answer was sent to the window again.', plain='It was shown as plain text.', lost='The window did not show it.',
            effect_prepared='A step outside was prepared.', effect_dispatch_started='The step was sent.', effect_confirmed='The step was confirmed.', effect_rejected='The step was not done.', effect_unknown='Whether the step was done is not known. It is not done again.', effect_outcome_unknown='Whether the step was done is not known. It is not done again.',
            complete='The answer was finished.', partial='The answer ended early. The written part was kept.', cancelled='It was stopped.', failed='There was no answer.', blocked='It was not possible.', external_unknown='It ended with an open question about the step.', nothing='Nothing is noted about this answer.', local='Everything stayed on this computer.', out='The model outside this computer was asked after your yes.', not_out='The model outside this computer was not asked.', step='A step of this task went out of this app.', helped='After your yes, a text went to a service outside this computer.', model='Answered by: {model}'),
    de=dict(arrived='Deine Nachricht kam an.', begun='Das Modell begann.', begun_again='Dasselbe Modell begann noch einmal.', loading='Es wurde geladen.', preparing='Deine Dateien wurden vorbereitet.', reading='Es las deine Nachricht.', thinking='Es arbeitete an der Antwort.', streaming='Der erste Text kam.', child='Ein Schritt der Aufgabe begann.', researching='Es wurde etwas nachgeschlagen.',
            trouble_loop='Nach {words} Zeichen wiederholte es sich.', trouble_stalled='Es kam nicht mehr voran. {words} Zeichen waren da.', trouble_exit='Es wurde unerwartet beendet. {words} Zeichen waren da.', trouble_empty='Es gab keine Antwort.', trouble='Es konnte nicht weitermachen. {words} Zeichen waren da.',
            repair='Ein neuer Versuch war erlaubt.', asks='DENBOX hat dich etwas gefragt.', waits='Du wolltest länger warten.', woke='Der Computer ist aufgewacht. Diese Zeit zählt nicht.', unsaved='Die Antwort konnte nicht gespeichert werden.', saved='Die Antwort wurde gespeichert.', saved_memory='Die Antwort blieb in diesem temporären Chat.', saved_part='Der Teil, der bis dahin notiert war, wurde gespeichert.', unsaved_closed='DENBOX AI wurde geschlossen, bevor vermerkt war, dass die Antwort gespeichert ist.', unsaved_silent='Nichts bestätigte, dass die Antwort gespeichert ist.', shown='Die Antwort wurde gezeigt.', show_again='Die Antwort wurde noch einmal an das Fenster geschickt.', plain='Sie wurde als einfacher Text gezeigt.', lost='Das Fenster hat sie nicht gezeigt.',
            effect_prepared='Ein Schritt nach außen wurde vorbereitet.', effect_dispatch_started='Der Schritt wurde gesendet.', effect_confirmed='Der Schritt wurde bestätigt.', effect_rejected='Der Schritt wurde nicht ausgeführt.', effect_unknown='Ob der Schritt ausgeführt wurde, ist nicht bekannt. Er wird nicht wiederholt.', effect_outcome_unknown='Ob der Schritt ausgeführt wurde, ist nicht bekannt. Er wird nicht wiederholt.',
            complete='Die Antwort wurde fertig.', partial='Die Antwort endete zu früh. Der geschriebene Teil blieb erhalten.', cancelled='Sie wurde gestoppt.', failed='Es kam keine Antwort.', blocked='Es war nicht möglich.', external_unknown='Am Ende blieb offen, ob der Schritt ausgeführt wurde.', nothing='Über diese Antwort ist nichts notiert.', local='Alles blieb auf diesem Computer.', out='Das Modell außerhalb dieses Computers wurde nach deinem Ja gefragt.', not_out='Das Modell außerhalb dieses Computers wurde nicht gefragt.', step='Ein Schritt dieser Aufgabe ging aus dieser App hinaus.', helped='Nach deinem Ja ging ein Text an einen Dienst außerhalb dieses Computers.', model='Beantwortet von: {model}'))


def timeline(state, lang='en', model=''):
    """“What happened?”: [(seconds since the message, a sentence)]. Only codes and numbers are kept, so no word of the chat can stand here.
    That everything stayed on this computer is only said if nothing of the answer could have left it."""
    T = LOG['de' if lang == 'de' else 'en']; s = state or {}; out = []
    for at, code, args in s.get('log') or ():
        key = 'begun_again' if code == 'begun' and args.get('attempt', 1) > 1 else code + '_' + str(args.get('cause')) if code == 'trouble' and code + '_' + str(args.get('cause')) in T else 'saved_part' if code == 'saved' and args.get('part') else 'saved_memory' if code == 'saved' and s['temp'] else code + '_' + str(args.get('why')) if code == 'unsaved' and args.get('why') in ('closed', 'silent') else code
        if key in T: out.append((at, T[key].format(words=args.get('words', 0))))
    if not out: return [(0, T['nothing'])]
    ends = (['out' if s['attempt'] else 'not_out'] if s['away'] else []) + (['step'] if s['went'] == 'step' else []) + (['helped'] if s['helped'] else [])
    return out + [(None, T[k]) for k in ends or ([] if s['went'] else ['local'])] + ([(None, T['model'].format(model=str(model)[:80]))] if model and (_words(s) or s['chars'] or s['files']) else [])


# ------------------------------------------------------------------ the receipt of a message
MID = re.compile(r'm[0-9a-f]{32}')
MINE = ('room', 'q', 'files', 'replace', 'edit', 'skill', 'model', 'made')   # what makes a message this message


def digest(message):
    """A mark of what was sent. The same number with another mark is another message."""
    return hashlib.sha256(json.dumps([message.get(k) or None for k in MINE], ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8', 'replace')).hexdigest()


def admit(known, message, status, **facts):
    """(receipt, whether something new begins). known: the receipt that was given for this number before, or None. status: one of RECEIPTS, what the host decided for a new one. facts: turn, revision, why. With awaiting_consent nothing begins: there is no turn before the yes."""
    mid = message.get('mid')
    if not isinstance(mid, str) or not MID.fullmatch(mid): return dict(mid=mid if isinstance(mid, str) else '', status='rejected', why='bad_id'), False
    mark = digest(message)
    if known: return (dict(known, again=True), False) if known.get('mark') == mark else (dict(mid=mid, status='rejected', why='other_message'), False)
    if status not in RECEIPTS: status, facts = 'rejected', dict(facts, why='odd')
    return dict(mid=mid, status=status, mark=mark, room=message.get('room'), **{k: facts.get(k) for k in ('turn', 'revision', 'why')}), status not in ('rejected', 'awaiting_consent')


def page(state, event, policy=None, now=0.0):
    """The message box from Send to the receipt: the same (state, commands). Events: send {mid, room}, receipt {mid, status}, typed {empty}, tick, back (the page was loaded again).
    Commands: post, ask {mid}, line {code}, offer (the text can be put back), clear (the kept text is no longer needed), restore {beside}: it goes back into the box, below or beside what was typed since."""
    p = {**POLICY, **policy} if policy else POLICY; s = dict(state) if state else dict(mid=None, room=None, at=None, step='idle', empty=True, asked=0, asked_at=None); kind, out = event.get('kind'), []
    if kind == 'send':
        if s['step'] in ('sending', 'checking', 'offering'): return s, []   # one after the other
        s.update(mid=event['mid'], room=event.get('room'), at=now, step='sending', empty=True, asked=0, asked_at=None); return s, [dict(do='post', mid=s['mid'])]
    if kind == 'typed': s['empty'] = bool(event.get('empty')); return s, []
    if s['step'] not in ('sending', 'checking', 'offering'): return s, []
    if kind == 'receipt' and event.get('mid') == s['mid']:
        status = event.get('status')
        if status in RECEIPTS[:4]: s['step'] = 'accepted'; out = [dict(do='line', code=''), dict(do='clear')]
        elif status in ('rejected', 'unknown'): s['step'] = 'idle'; out = [dict(do='line', code='not_arrived' if status == 'unknown' else ''), dict(do='restore', beside=not s['empty'])]
        else: return s, []   # cannot_tell: the text stays, and it is asked again
    elif kind == 'back': s['step'], s['asked'], s['asked_at'] = 'checking', 1, now; out = [dict(do='ask', mid=s['mid']), dict(do='line', code='checking')]
    elif kind == 'tick':
        gone = now - s['at']
        if s['step'] == 'sending' and gone >= p['receipt']: s['step'], s['asked'], s['asked_at'] = 'checking', 1, now; out = [dict(do='ask', mid=s['mid']), dict(do='line', code='checking')]
        elif s['step'] == 'checking' and gone >= p['draft']:
            s['step'] = 'offering'; out = [dict(do='line', code='unknown'), dict(do='offer')]
            if now - s['asked_at'] >= p['receipt']: s['asked'] += 1; s['asked_at'] = now; out.insert(0, dict(do='ask', mid=s['mid']))   # otherwise it was asked a moment ago, when the page came back, and the answer to that is still on its way
    return s, out


# ------------------------------------------------------------------ text that goes round
TAIL = 6000
_BLANK = re.compile(r'_{3}|\.{5}|…{2}|\[[ xX]?\]|[☐□|]')   # a place to fill in or to tick off
_BLOCK = re.compile(r'\n[ \t]*\n')


_LABEL = re.compile(r'(?P<head>\s*(?:[#>*_\-+•· \t]*)(?:[^\W\d_]{1,14}[ \t]*)?[(#]?)(?P<n>\d{1,4})(?P<end>[.):：、](?!\d)[*_]*[ \t]*|[*_]*[:：][ \t]*|[ \t]+[-–—][ \t]+|[\W_]*$)')   # “12. ”, “12) ”, “### 12. ”, “**Tip 12:** ”
_CELLS = re.compile(r'\s*\|.*\|\s*$')
_PLAN = re.compile(r"\b(?:days?|weeks?|months?|years?|hours?|(?:mon|tues|wednes|thurs|fri|satur|sun)day|mon|tue|wed|thu|fri|sat|sun|january|february|march|april|june|july|august|september|october|november|december|calendar|schedule|roster|plan|shift|tage?|wochen?|monate?|jahre?|stunden?|montag|dienstag|mittwoch|donnerstag|freitag|samstag|sonntag|kalender|dienstplan|jours?|semaines?|mois|lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche|d[íi]as?|semanas?|mes(?:es)?|lunes|martes|jueves|viernes|giorn[oi]|settiman[ae]|mes[ei])\b", re.I)   # what comes again by its nature


def _rows(text):
    """(start, end, line) of every whole line, in one pass."""
    start = 0
    while (end := text.find('\n', start)) >= 0: yield start, end + 1, text[start:end]; start = end + 1


def _lines(text, off):
    """[(words without a number in front, whether there was one, whether it is a row of a table, letters, end, the line)] of every whole line that is not empty. The number in front is what a list counts with; every other number belongs to what is said."""
    out = []
    for _, end, raw in _rows(text):
        raw = raw.strip()
        if not raw or re.fullmatch(r'[\s|:\-=_*]+', raw): continue   # the line under the head of a table
        row = bool(_CELLS.match(raw)); label = None if row else _LABEL.match(raw)
        if row: body, n = re.subn(r'^\|\s*(?:[^\W\d_]{2,14}\s+)?#?\d{1,4}[.)]?\s*\|', '|', raw); n = n > 0
        else:
            body, n = raw, bool(label)
            for _ in range(2):   # “12. **Tip 12:** …” has two
                if label := _LABEL.match(body): body = body[label.end():]
        plain = re.sub(r'\W+', ' ', body).strip().casefold(); out.append((plain, n, row, sum(c.isalpha() for c in body), off + end, raw))
    return out


def _again(text, off, question):
    """A list that counts on while it says the same, and rows of a table that come again: one line or a group of up to twelve. None, or the same as circles()."""
    got = _lines(text, off); got = got[1:] if off else got; n = len(got); words = [g[0] for g in got]
    if n < 5: return None
    whole = []
    for size in range(1, min(12, n // 3) + 1):
        rounds = 1
        if any(size % k == 0 for k in whole): continue   # only the smaller group, several times
        while (rounds + 1) * size <= n and words[n - (rounds + 1) * size:n - rounds * size] == words[n - size:]: rounds += 1
        if rounds < 3: continue
        whole.append(size); one = got[n - size:]; counted, rows = any(g[1] for g in one), all(g[2] for g in one); letters = sum(g[3] for g in one)
        if not counted and not rows: continue   # the same words without a number are found by said.loop
        if any(_BLANK.search(g[5].strip('| ') if g[2] else g[5]) for g in one) and not (rows and not re.search(r'_{3}|\.{5}|…{2}|\[[ xX]?\]|[☐□]|\|\s*\|', one[0][5])): return None   # places to fill in
        plan = any(_PLAN.search(re.sub(r'^[\W\d_]+', '', g[5])[:16]) for g in one) or _PLAN.search(question or '') or any(int(x) >= rounds for x in re.findall(r'\d{1,4}', question or '')); total = letters * rounds; first = got[n - rounds * size + size - 1][4]
        if size == 1 and rows: seen, sure = (rounds >= 20, False) if counted else (rounds >= 6, rounds >= 30); seen = seen and letters >= 24   # a row with a number of its own is another row
        elif size == 1: seen, sure = rounds >= 12 and letters >= 9 and total >= 250, rounds >= 24 and total >= 600
        else: seen, sure = letters >= 30 and total >= 240, letters >= 30 and rounds >= 8 and total >= 1000 and not (rows and counted)
        if plan: seen, sure = seen and rounds >= 12 * (2 if size == 1 else 1), False
        if seen: return dict(how='rows' if rows else 'numbered', keep=first, sure=bool(sure and (rows or _counting(got[n - rounds * size:], size))))
    return None


_BEHIND = re.compile(r'[)”"*]*(?:[.!?…][)”"*]*(?=\s|$)|[。！？]|(?=\n))')


def _whole(text, keep):
    """The end of the line or sentence that stands at keep, if it is near: what comes there is a copy, so nothing is lost and no sentence stays in half. Where none ends there it stays at keep: the end of what is written so far is no end of a sentence. In code it is the end of the line."""
    if keep >= len(text) or text[max(0, keep - 1)] in '\n。！？' or text[max(0, keep - 1)] in '.!?…' and text[keep].isspace(): return keep
    if text[:keep].count('```') % 2: at = text.find('\n', keep); return at if 0 <= at - keep <= 1200 else keep
    m = next((m for m in _BEHIND.finditer(text, keep, keep + 1200) if m.end() < keep + 1200), None); return m.end() if m else keep


def _copies(text, keep):
    """Whether every line behind keep stands before it already, without the number that a list counts with. The last one may be there only in part."""
    had = {g[0] for g in _lines(text[max(0, keep - 3 * TAIL):keep] + '\n', 0)}; cut = [g[0] for g in _lines(text[keep:] + '\n', 0) if g[0]]
    return all(c in had for c in cut[:-1]) and (not cut or any(h.startswith(cut[-1]) for h in had))


def _counting(run, size):
    """Whether the numbers in front only count, each place in the group by itself: always the same, or on by the same small step. Years, rooms and results are content, and so are days and rows that are named."""
    at = [_LABEL.match(g[5]) for g in run]; had = [int(m['n']) if m else 0 for m in at]
    if any(m and re.search(r'[^\W\d_]', m['head']) for m in at): return False   # “Day 12:” and “Row 3:” name something, in any language
    places = [had[n::size] for n in range(size)]
    return max(had) < 1000 and all(len({y - x for x, y in zip(p, p[1:])}) == 1 and 0 <= p[1] - p[0] <= size for p in places)


class Circles:
    """Looks at an answer while it grows. see(text) gives None or dict(how, keep, sure): how: 'suffix' (the same words over and over), 'paragraph' (a group of paragraphs comes again), 'alternating' (A and B in turn), 'whitespace', 'numbered' (a list counts on and says the same), 'rows' (of a table), 'likely' (see likely()).
    A number in the question is never a reason: a longer answer is a small thing, a right one that is cut is a fault.
    keep: everything behind it is a copy of what stands before it, so nothing new is ever given up. sure: it can be ended; otherwise it only looks so: a quiet line says it, nothing is ended and nothing goes. `seems` says whether it looks so now; it is over as soon as something new comes.
    wanted: the question has a word for repetition, perhaps only by chance. Then nothing is ever sure, and the line comes at once only where nothing was ordered (see ordered()).
    There is one look for every `step` new letters, at the end of the text. In code the same line may stand many times, and in a plan, a list or a table some times."""
    def __init__(self, loop=None, step=200, question='', wanted=False): self.loop, self.step, self.at, self.question, self.seems, self.since, self.order = loop, step, 0, question, False, None, ordered(question) if wanted else None

    def see(self, text):
        if len(text) < self.at: self.at = 0   # another text
        if len(text) - self.at < self.step: return None
        self.at = len(text); got = circles(text, self.loop, self.question, self.since is not None); self.since = None if not got else len(text) if self.since is None else min(self.since, len(text))
        if self.order is None: self.seems = bool(got); return got
        self.seems = bool(got) and (len(text) - self.since >= PATIENCE if self.order == 0 else self.order < 0 or _rounds(text) > max(self.order * 1.5, self.order + 5)); return dict(how='likely', keep=len(text), sure=False) if self.seems else None


PATIENCE = 3000   # letters, about a page: so long an answer may go round that was told to, but not how often
_AMOUNT = dict(two=2, zwei=2, deux=2, dos=2, due=2, three=3, drei=3, trois=3, tres=3, tre=3, four=4, vier=4, quatre=4, five=5, fünf=5, cinq=5, cinco=5, cinque=5, six=6, sechs=6, seven=7, sieben=7, eight=8, acht=8, nine=9, neun=9, ten=10, zehn=10, dix=10, diez=10, dieci=10, dez=10, tien=10, десять=10, twelve=12, zwölf=12, twenty=20, zwanzig=20, vingt=20, veinte=20, двадцать=20, thirty=30, dreißig=30, fifty=50, fünfzig=50, пятьдесят=50, hundred=100, hundert=100, cent=100, cien=100, cento=100, cem=100, сто=100, sto=100, yüz=100, सौ=100, thousand=1000, tausend=1000, mille=1000, mil=1000, тысячу=1000)
_TIMES = re.compile(r"(?:((?<![\w.,])(?:\d{1,3}(?:[.,'’\u202f ]\d{3}){1,2}|\d{1,6}|%s)|(?<!\d)\d{1,6}(?=\s*[遍次回번])|(?<![一二两三四五六七八九十百千])[一二两三四五六七八九十百千]{1,9}(?=\s*[遍次回]))[\s-]*(?:(?:x|mal|times|(?:\w+ )?(?:copies|lines|rows|zeilen|lignes|líneas|righe|linhas)|fois|veces|volte|vezes|keer|gånger|razy|kez|kere|раз|baar)\b|[×遍次回번]|बार)|\b(twice)\b)" % '|'.join(_AMOUNT), re.I)
_TOLD = re.compile(r"(?:^|[.!?:;,\n。！？，]|\b(?:please|bitte|now|just|and|then|und|dann|por favor|per favore))\s*(?:(?:repeat|wiederhol(?:e|en sie)|répéte[rz]?|répète|repite|repita|ripeti|ripeta|herhaal|повтори(?:те)?|keep (?:on )?(?:repeating|saying|writing)|fill|füll(?:e|en sie)|remplis|remplissez|rellena|llena|riempi|preencha|заполни(?:те)?|chant|sing)\b|दोहरा|भर दो|重复|重複|繰り返|반복)"
    r"|(?<!not )(?<!n't )(?<!n’t )(?<!never )\b(?:write|say|print|type|output|give|make|create|compose|generate|sing|tell|schreib\w*|sag|gib|erstell\w*|dichte|écris|écrivez|dis|fais|escrib\w+|haz|di|scriv\w+|fai|escreva|faça|schrijf|напиши|likh\w*)\b[^.!?\n]{0,200}\b(?:again and again|over and over|many times|several times|immer wieder|copies|lines|rows|songs?|lyrics|chorus|poems?|refrain|mantra|chant|pattern|filler|placeholder|lorem|\w*lied\w*|\w*gedicht\w*|zeilen|chanson|po[èe]me|canci[óo]n|poema)\b", re.I)


def ordered(question):
    """What a question with a word for repetition really orders. A number: so many times. 0: to go on with it, without a number that is known here. -1: nothing; the word only stands there (“do not repeat yourself”, “why does it repeat?”)."""
    def value(w):
        if w[0] not in '一二两三四五六七八九十百千': return _AMOUNT.get(w) or int(re.sub(r'\D', '', w))
        n, d = 0, 0
        for c in w:
            if c in '十百千': n += max(d, 1) * {'十': 10, '百': 100, '千': 1000}[c]; d = 0
            else: d = {'两': 2}.get(c) or '一二三四五六七八九'.index(c) + 1
        return n + d
    q = str(question or '').casefold(); n = [2 if m[2] else value(m[1]) for m in _TIMES.finditer(q)]; return max(n) if n else 0 if _TOLD.search(q) else -1


def circles(text, loop=None, question='', seems=False):
    """See Circles. loop: said.loop, which finds the same words over and over. question: what was asked; a plan or a number of rows in it makes the look more patient. seems: whether it looked so the last time."""
    got = _round(text, loop, question)
    if got and got['sure'] and got['how'] != 'whitespace': got['keep'] = _whole(text, got['keep']); got['sure'] = got['how'] == 'suffix' or _copies(text, got['keep'])   # said.loop has compared letter by letter to the very end
    return got if got and got['sure'] else dict(how='likely', keep=len(text), sure=False) if likely(text, .6 if seems else .97) else None


_NAMES = re.compile(r'(?m)^\W*[^\W\d_]{1,14}\s*\d{1,4}\W*[:.\-–：]')   # “Day 12:”, “Step 3.”


def _even(raw):
    """A text without spaces in which numbers that only count are all the same."""
    at = {}
    def counts(m):
        v = int(m[0]); near = [at[x] for x in (v, v - 1) if x in at]; at[v] = m.start(); return '0' if near and m.start() - max(near) < 1500 else m[0]
    return re.sub(r'\d{1,6}', counts, raw)


def _rounds(text):
    """How often what stands at the end of a text stands in all of it: as often as its rarer pieces do."""
    s = _even(re.sub(r'\s+', '', text.casefold())); had = collections.Counter(s[n:n + 10] for n in range(len(s) - 9)); last = sorted(had[s[n:n + 10]] for n in range(max(0, len(s) - 800), len(s) - 9)); return last[len(last) // 10] if last else 0


def likely(text, share=.97):
    """Whether the end of a text says nothing new: nearly every ten letters of its last 800 stand there four times or more, numbers that only count left aside, or nearly every forty of its last 900 stand there twice letter for letter.
    That is so for most answers that go round, whatever the round looks like, and for a few that are right, so it only ever shows a line."""
    tail = text[-12000:]; raw = re.sub(r'\s+', '', tail.casefold()); s = _even(raw); code = text.count('```') % 2 == 1; size = 2400 if code else 1300 if _NAMES.search(tail[-1500:]) else 800   # in code and in a plan by days much is the same
    if sum(map(str.isalpha, s[-800:])) < 240 and '0' in s[-800:]: s = raw   # the numbers are what is said
    def old(s, size, part, times):
        if len(s) < size + part: return False
        had = collections.Counter(s[n:n + part] for n in range(len(s) - part + 1)); last = range(len(s) - size, len(s) - part + 1); return sum(had[s[n:n + part]] >= times for n in last) >= share * len(last)
    return old(s, size, 10, 4) or not code and old(raw, 900, 40, 2)


def _round(text, loop, question):
    tail = text[-TAIL:]; off = len(text) - len(tail); bare = tail.rstrip()
    if len(tail) - len(bare) >= 2000: return dict(how='whitespace', keep=off + len(bare), sure=True)
    code = text.count('```') % 2 == 1
    if loop is not None and (at := loop(text)) is not None: return dict(how='suffix', keep=at, sure=True)
    if code: return None
    if '```' in text: text = re.sub(r'```.*?```', lambda m: re.sub(r'[^\n]', ' ', m[0]), text, flags=re.S)   # in code the same may stand many times
    far = max(0, len(text) - 3 * TAIL)
    if (got := _again(text[far:], far, question)): return got
    blocks, start = [], 0   # (words, start, end) of every whole paragraph of the tail but the last one, which is still being written
    for m in _BLOCK.finditer(tail): blocks.append((tail[start:m.start()], off + start, off + m.start())); start = m.end()
    blocks.append((tail[start:], off + start, len(text)))
    if off: blocks = blocks[1:]                      # it begins somewhere in the middle
    if len(blocks) < 4: return None
    raw = [' '.join(b.split()).casefold() for b, _, _ in blocks]; done = raw[:-1]; n = len(done)
    if any(re.match(r'\s*(?:\||```|[-*+] |>|\d+[.)] )', b) for b, _, _ in blocks[-6:]): return None        # a table, a list, a quotation
    for size in range(1, min(8, n // 2) + 1):
        rounds = 1
        while (rounds + 1) * size <= n and done[n - (rounds + 1) * size:n - rounds * size] == done[n - size:]: rounds += 1
        long = sum(map(len, done[n - size:])); verse = all('\n' in b.strip() and len(b) / (b.strip().count('\n') + 1) < 60 for b, _, _ in blocks[n - size:n])   # short lines: a refrain
        if verse and rounds < 6: continue
        if rounds >= 3 and long * rounds >= 400 and long >= 60 and len(set(done[n - size:])) == size:
            first = blocks[n - rounds * size:][size - 1]; return dict(how='alternating' if size == 2 else 'paragraph', keep=first[2], sure=rounds >= 4)
    return None


class Turns:
    """The same for steps: see(name, target, result, moved) after each one gives the number of rounds in which nothing new came, or 0. A page that moves on, a watch that sees a change and another object are no circle."""
    def __init__(self, most=12): self.most, self.last = most, []

    def see(self, name, target, result, moved=False):
        if moved: self.last = []; return 0
        plain = lambda v: re.sub(r'\W+', ' ', str(v)).strip().casefold(); words = ' '.join(sorted(set(plain(target).split())))   # the same words in another order are the same search
        self.last = (self.last + [hashlib.sha256(json.dumps([plain(name), words, plain(result)]).encode('utf-8', 'replace')).hexdigest()[:16]])[-self.most:]; got = self.last
        for size in (1, 2, 3):
            rounds = 1
            while (rounds + 1) * size <= len(got) and got[-(rounds + 1) * size:len(got) - rounds * size] == got[-size:]: rounds += 1
            if rounds >= 3: return rounds
        return 0


# ------------------------------------------------------------------ the second try
RULE = ('The answer above was interrupted ({code}). Go on with it now. Write only what is still missing, beginning exactly where it stops. Do not repeat what is already there, and do not mention the interruption. '
        'Do not claim that anything was made, sent or saved. If nothing is missing, end the last sentence. If one fact is missing without which you cannot go on, ask one short question.')
CODES = dict(loop='it repeated itself', stalled='it stopped in the middle', exit='it stopped in the middle', broke='it stopped in the middle', late='it stopped in the middle')


def again(cause): return RULE.format(code=CODES.get(cause, 'it stopped in the middle'))


def stem(text):
    """The part from which an engine writes on: without a last word that may be there only in half, because a model cannot go on in the middle of one."""
    text = text.rstrip(); at = max(text.rfind(c) for c in ' \n\t')
    return text if text[-1:] in '.!?…' or at < 0 or len(text) - at > 40 else text[:at].rstrip() or text


def joined(before, more, onward=False, wanted=False, over=False):
    """onward: the engine wrote on from stem(before), so its own spaces and lines count and nothing is guessed. Otherwise: What was kept and what was written after it, as one text. Words that stand at the end of the one and at the beginning of the other are there once: only if they are the same letter for letter, and enough of them. wanted: the person asked for the same again, so nothing is taken for a copy. over: the second part is whole and ended by itself; if it is only the beginning once more, it can be a refrain, and it stays."""
    head, rest = before.rstrip(), more.lstrip(); whole = stem(head)
    if not head or not rest: return head or rest
    if not wanted and len(whole) >= 24:   # it began again from the very start, perhaps after “Sure. ”
        at = rest.find(whole, 0, len(whole) + 60)
        if at == 0 or at > 0 and rest[at - 1].isspace() and rest[:at].rstrip()[-1] in '.!?…:,': return rest[at:].rstrip() if len(rest) - at > len(head) else head
        if not over and len(rest) >= 24 and whole.startswith(rest.rstrip()): return head   # and is not through it yet
    if onward and not (over and not wanted and not more[:1].isspace() and len(rest) >= 24 and whole.startswith(rest.rstrip())): return whole + more.rstrip()
    for n in () if wanted else range(min(len(head), len(rest), 2000), 11, -1):
        if head.endswith(rest[:n]): return head + rest[n:]
    half = re.search(r'(?<!\w)[^\W\d_]{4,}$', head)
    if half and not wanted and re.match(re.escape(half[0]) + r'[^\W\d_]', rest): return head[:half.start()] + rest   # the last word was there in half and comes whole
    if not wanted and len(rest) >= 60 and head.find(rest[:60]) >= 0 and rest.startswith(head[head.find(rest[:60]):]): return head[:head.find(rest[:60])] + rest   # it began a sentence or a paragraph anew
    if rest[0] in ',.;:!?)…' or before[-1:] in ' \n' and head[-1] not in '.!?…:' or more[:1] == '\n': return head + (before[len(head):] or more[:len(more) - len(rest)] if rest[0] not in ',.;:!?)…' else '') + rest
    return head + ('\n\n' if head[-1] in '.!?…:`|' or '\n' in rest[:200] else ' ') + rest


def incident(state, after=384):
    """What is known about a failure, without any word of the chat, for a record or for a model that is asked about it."""
    s = state; return dict(version=1, incident_id=s['incident'], turn_id=s['turn'], revision=s['revision'], failed_attempt=s['attempt'], generation=s['gen'], observed=s['cause'], phase=s['phase'], kept=s['base'], tool_state='unknown_effect' if _open_effects(s) else 'done' if s['effects'] else 'no_external_effect',
                           allowed=['complete_missing_part', 'ask_one_question', 'cannot_continue'], max_new_tokens=after, tools_enabled=False)
