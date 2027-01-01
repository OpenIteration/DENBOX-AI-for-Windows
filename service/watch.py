"""“Watch this for 15 minutes and tell me if it drops below $80”: one line on one page, looked at again until a time that everybody can see (docs/CHAT_AGENT.md).

The first look is an ordinary answer (turn.py), which chooses the line and has the person's permission for the page. After it no model works: the program reads the same page in DENBOX's own browser and
finds the same line by its words. It can only look. What it finds is written into the message that asked for it. A time in which nobody looked, because the Mac slept, the app was closed or there was no
connection, is named and never counted. At the end, after Stop, or when the message is gone, nothing goes out any more."""
import pathlib, re, runpy, threading, time, traceback

HERE = pathlib.Path(__file__).resolve().parent
E = runpy.run_path(str(HERE / 'evidence.py'))
stamp, FLIGHT = E['stamp'], 'flight mode is on'
USUAL, LONGEST = 3600, 12 * 3600     # seconds a watch lasts if nobody says it, and at most
OFTEN, SELDOM = 60, 600              # seconds between two looks
MOST = 3                             # watches at the same time
LATE = 60                            # seconds after which a missed look is named
_N = {**{w: n for w, n in E['HOURS'].items()}, 'a': 1, 'an': 1, 'half an': .5, 'a quarter of an': .25, 'fifteen': 15, 'twenty': 20, 'thirty': 30, 'forty five': 45, 'forty-five': 45}
_FOR = re.compile(r'\b(?:for|during|over)\s+(?:the\s+)?(?:next\s+)?(\d+(?:[.,]\d+)?|%s)?\s*(minutes?|mins?|hours?|hrs?|days?|weeks?|months?)\b(?P<half>\s+and a half)?' % '|'.join(sorted(_N, key=len, reverse=True)), re.I)
_LONG = re.compile(r'\b(?:(?:until|till|til)\s+(?:tomorrow|next|the end of|\w+day\b|(?:i|we) (?:say|tell|stop))|all (?:day|night|week)|overnight|from now on|every (?:day|week)|forever)\b', re.I)
_BARE = re.compile(r'\b(?:%s)\s+(?P<n>\d+(?:[.,]\d{1,2})?)(?![\w:%%]|[.,]\d|\s*(?:%%|percent|left|in stock|am\b|pm\b|minutes?|hours?|days?))' % '|'.join(w for w, _ in E['RULES']), re.I)   # “below 50”: in the money of what is watched
_UNTIL = re.compile(r'\b(?:until|till|til)\s+(?=\S)', re.I)
ENDS = re.compile(r'\W*(?:please\s+)?(?:stop|end|cancel|quit)\s+(?:the\s+|that\s+|this\s+|my\s+|all\s+)?(?:watch(?:es|ing)?|monitoring|alerts?|price alert)(?:\s+(?:it|this|that|them|the (?:price|page)))?(?:\s+(?:now|please))?\W*', re.I)


def terms(text, now):
    """What the person said about it: dict(until, every, limit, long). until and every in seconds, now a datetime. limit: money with its rule, or None for any change. long: more was asked for than is possible."""
    lasts, long, unclear = USUAL, False, False
    if m := _FOR.search(text):
        n = float(m[1].replace(',', '.')) if m[1] and m[1][0].isdigit() else _N.get((m[1] or 'a').lower(), 1); lasts = (n + .5 * bool(m['half'])) * (60 if m[2].lower().startswith('min') else 3600 if m[2].lower().startswith('h') else 86400)
    elif _LONG.search(text) and not re.search(r'\b(?:until|till|til)\s+(?:tonight|today)', text, re.I): lasts = LONGEST + 1
    elif m := _UNTIL.search(text):
        minute = now.hour * 60 + now.minute + now.second / 60
        near = text[m.end():m.end() + 30]; at = [n for n, w in E['clocks'](near, int(minute)) if near.lower().startswith(w.lower())]
        if not at and (b := re.match(r'(\d{1,2}|%s)(?![\w:%%]|[.,]\d)' % '|'.join(list(E['HOURS'])[1:]), near, re.I)):   # “until six” is the next six
            h = E['HOURS'].get(b[1].lower()) or int(b[1]); at = [min((n for n in (h % 12 * 60, h % 12 * 60 + 720) if n > minute), default=h % 12 * 60)] if 1 <= h <= 12 else [h * 60] if h < 24 else []
        if at: lasts = (at[0] - minute) % 1440 * 60
        else: unclear = True
    long, lasts = lasts > LONGEST, max(60, min(lasts, LONGEST))
    return dict(until=now.timestamp() + lasts, every=max(OFTEN, min(SELDOM, round(lasts / 15))), limit=next((l for l in E['limits'](text, now) if l['what'] in ('total', 'price')), None), long=long, unclear=unclear, bare=text)


def bare(text, currency):
    """“falls below 50”, said without a sign: a limit in the currency of what is watched, or None."""
    m = _BARE.search(text); n = m and E['_minor'](m['n'], currency)
    rule = m and next(r for w, r in E['RULES'] if re.match(w + r'\s', m[0], re.I))
    return dict(what='price', rule=rule, value=(currency, n), words=m[0]) if n else None


def wanted(limit):
    """The condition in words."""
    return 'when it changes' if not limit else 'when it is %s %s' % ({'under': 'below', 'over': 'above', 'at most': 'at most', 'at least': 'at least'}[limit['rule']], E['said'](tuple(limit['value'])))


def met(value, limit):
    """Whether a value fulfils the limit: True, False, or None if it is no money of the same currency."""
    got = E['money'](value); want = tuple(limit['value'])
    return E['keeps'](got[1], limit['rule'], want[1]) if got and got[0] == want[0] else None


def candidates(facts):
    """The facts that a watch can follow: they stand on a page and have words to find them by. The ones a person most likely means come first."""
    order = ('total', 'price', 'stock', 'status', 'ready', 'opens', 'closes', 'fee', 'date', 'other')
    return sorted(((k, f) for k, f in facts.items() if f['source'].get('url') and f['quote'] and (re.search(r'[^\W\d_]{3}', f['quote']) or f.get('near')) and f['what'] in order), key=lambda x: order.index(x[1]['what']))


def line(view, now):
    """What stands in the message about it: (one sentence, one about times in which nobody looked, or '')."""
    last = 'The last look at %s showed %s.' % (stamp(view['at']), view['value'])
    said = dict(on='Watching until %s. %s' % (stamp(view['until']), last), met='%s at %s. I no longer watch it.' % (view['value'], stamp(view['at'])), stopped=('I stopped at %s, because looking things up was switched off or this chat was put away. %s' if view.get('off') else 'You stopped this at %s. %s') % (stamp(now), last),
                full='This is not watched, because three pages are watched already. Stop one of them, then ask again. ' + last,
                ended='The time was over at %s. %s' % (stamp(view['until']), last), lost='I stopped at %s, because the page no longer shows it as before. %s' % (stamp(now), last))[view['state']]
    if view['state'] == 'on' and view['note']: said += ' Now %s, so I wait and go on by myself.' % view['note'] if 'connection' in view['note'] or view['note'] == FLIGHT else ' Now %s. I try again.' % view['note']
    return said, 'Nobody looked between %s.' % ', and between '.join('%s and %s' % (stamp(a), stamp(b)) for a, b in view['gaps']) if view['gaps'] else ''


class Watches:
    """read(address, stop, mine): the page as text, or an error; it must refuse all that the gate refuses. mine: only if the person gave the address (view['mine']). tell(turn, view, news): on the main thread, writes the view into the message; False if the message is gone.
    main(f): runs f on the main thread and returns its result. line(): whether there is a connection. grounded(): whether flight mode is on. lost(error): whether an error only means that the connection was lost."""
    def __init__(self, read, tell, main=lambda f: f(), line=lambda: True, grounded=lambda: False, lost=lambda e: False, clock=time.time, wait=None, may=lambda turn: True):
        self.read, self.tell, self.main, self.line, self.grounded, self.lost, self.clock = read, tell, main, line, grounded, lost, clock
        self.may = may   # may(turn): on the main thread, whether it may still look: the message can be gone, or web access switched off
        self.wait = wait or (lambda stop, s: stop.wait(s))
        self.on, self.lock = {}, threading.Lock()   # {turn: (view, stop)}

    def full(self): return len(self.on) >= MOST

    def start(self, turn, view):
        """view: dict(url, title, name, what, value, quote, limit, until, every, at). It is what the message shows and all that is kept."""
        view = dict(dict(state='on', first=view['value'], looks=1, gaps=[], note='', away=None), **view); stop = threading.Event()
        with self.lock:
            if turn in self.on or self.full(): return None
            self.on[turn] = (view, stop)
        threading.Thread(target=self.follow, args=(turn, view, stop), daemon=True).start()
        return view

    def again(self, turn, view):
        """After the app was opened again. The time in between is named."""
        if view.get('state') != 'on': return None
        if self.clock() >= view['until']: self.missed(view, view['at'], view['until']); return self.main(lambda: self.tell(turn, self.over(view, 'ended'), ''))
        return self.start(turn, dict(view, away=view.get('away') or view['at']))

    def stop(self, turn, why='stopped'):
        with self.lock: got = self.on.pop(turn, None)
        if not got: return False
        got[1].set(); self.tell(turn, self.over(got[0], why), ''); return True

    def close(self):
        """The app ends. What was going on goes on when it is opened again before its time is over."""
        with self.lock: every, self.on = list(self.on.values()), {}
        for _, stop in every: stop.set()

    # ---- one watch, in its own thread
    @staticmethod
    def over(view, why): view['state'] = why; return view

    @staticmethod
    def missed(view, a, b):
        if b - a > view['every'] + LATE: view['gaps'] = (view['gaps'] + [[a, b]])[-5:]

    def follow(self, turn, view, stop):
        slow, odd = 1, 0; due = self.clock() if view.get('away') else self.clock() + view['every']
        try:
            while True:
                self.wait(stop, max(0, min(due, view['until']) - self.clock()))
                if stop.is_set(): return
                if not self.main(lambda: self.may(turn)): view['off'] = True; return self.end(turn, view, 'stopped')   # before anything goes out
                now = self.clock()
                if now >= view['until']:
                    if view['away'] or now - view['at'] > view['every'] * slow + LATE: self.missed(view, view['away'] or view['at'], view['until'])
                    return self.end(turn, view, 'ended')
                due = now + view['every'] * slow
                why = FLIGHT if self.grounded() else 'there is no internet connection' if self.line() is False else ''
                if why:   # nothing goes out
                    if view['note'] != why: view['note'] = why; view['away'] = view['away'] or view['at']; self.say(turn, view, stop)
                    due = now + min(30, view['every']); continue
                try: got = self.look(view, stop)
                except Exception as e:
                    if stop.is_set(): return
                    if self.lost(e): view['note'] = 'there is no internet connection'; view['away'] = view['away'] or view['at']; due = now + 30
                    else: slow = min(slow * 2, 8); view['note'] = 'the page could not be read'; view['away'] = view['away'] or view['at']; due = now + min(view['every'] * slow, 900)
                    self.say(turn, view, stop); continue
                if stop.is_set(): return
                self.missed(view, view['away'] or view['at'], now); slow, view['away'], view['note'] = 1, None, ''
                view['at'], view['looks'] = now, view['looks'] + 1
                if got[0] == 'gone' and view['limit']:   # the page looks different now: a figure is not guessed
                    odd += 1; view['note'] = 'the page no longer shows it as before'
                    if odd >= 3: return self.end(turn, view, 'lost', 'I stopped watching %s: the page no longer shows “%s”.' % (view['name'], view['quote'][:80]))
                    self.say(turn, view, stop); continue
                odd = 0
                if got[0] == 'changed': view['value'], view['quote'] = got[1:]
                hit = met(view['value'], view['limit']) if view['limit'] else got[0] == 'gone' or view['value'] != view['first']
                if hit and self.wait(stop, 2) is not True and not stop.is_set():   # looked at twice: a page that was half drawn is no news
                    if not self.main(lambda: self.may(turn)): view['off'] = True; return self.end(turn, view, 'stopped')
                    try: sure = self.look(view, stop)[0]
                    except Exception: sure = ''   # the next look decides
                    if stop.is_set(): return
                    if sure == ('gone' if got[0] == 'gone' else 'same'):
                        if got[0] == 'gone': view['value'] = 'no longer stated'
                        return self.end(turn, view, 'met', '%s: %s now%s.' % (view['name'], view['value'], '' if view['limit'] else ' (it was %s)' % view['first']))
                self.say(turn, view, stop)
        except Exception as e:
            if not stop.is_set(): self.end(turn, view, 'lost', 'I stopped watching %s, because something went wrong here.' % view['name']); traceback.print_exc()
        finally:
            with self.lock:
                if self.on.get(turn, (None, None))[1] is stop: del self.on[turn]

    def look(self, view, stop): return E['again'](dict(value=view['value'], quote=view['quote'], near=view.get('near', '')), self.read(view['url'], stop, *([True] if view.get('mine') else [])))

    def say(self, turn, view, stop):
        if self.main(lambda: self.tell(turn, view, '')) is False: stop.set()

    def end(self, turn, view, why, news=''):
        with self.lock: mine = self.on.pop(turn, None)
        if mine: self.main(lambda: self.tell(turn, self.over(view, why), news))
