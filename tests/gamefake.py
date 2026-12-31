"""A stand-in for gamewire.Wire without a helper: the same calls, the same forms and the same refusals for what a playing part can do wrong. No program is
started. Time is the real clock. tests/test_gamehelper.py runs one scene against this and against the real helper and compares the answers.
Give it pictures with show(rgb, w, h); look at .sent for what would have been pressed; person(), away() and stop() are what the person does."""
import os, runpy, time
G = runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'gamewire.py')); WHY, request = G['WHY'], G['request']

KEPT = {'tab', 'space', 'escape', 'return', 'up', 'down', 'left', 'right', *'0123456789', *('f%d' % n for n in range(1, 11))}


class Fake:
    def __init__(self, launch=None, told=None, clock=time.monotonic_ns):
        self.told, self.now, self.sent, self.held, self.l, self.last, self.again, self.used = told or (lambda e: None), clock, [], {}, None, 'none', {}, set(); self.watched, self.shut = None, False
        self.pic, self.n, self.known, self.bound, self.text, self.front, self.busy = None, 0, {}, False, [], True, []

    def alive(self): return not self.shut
    def close(self): self.end('closed'); self.shut = True
    def restart(self): self.end('closed')
    def no(self, code, **k): return dict(refused=code, why=WHY[code], **k)
    def status(self): return dict(access=True, listen=True, screen=True, hotkey=True, locked=False, lease=self.l['lease'] if self.l else '', held=list(self.held), now_ns=self.now(), bound=self.bound)
    def permit(self, what): return dict(ok=True)
    def windows(self): return [dict(window=7, pid=4242, started=1_700_000_000_000_001, app='Night Courier', bundle='example.nightcourier', title='Night Courier', bounds=[0, 0, 1440, 900], full=True, minimised=False, role='', game=True)]
    def bind(self, window, pid, started): request('bind', dict(window=window, pid=pid, started=started)); self.watched = None; self.bound = (window, pid, started) == (7, 4242, 1_700_000_000_000_001); return dict(ok=True, bounds=[0, 0, 960, 540], front=self.front) if self.bound else self.no('gone')
    def watch(self, fps=30, w=320, h=200): request('watch', dict(fps=fps, w=w, h=h)); return dict(ring='handle', slots=4, slot=64 + w * h * 3, w=w, h=h) if self.bound else self.no('unbound')
    def unwatch(self): self.pic = None; return dict(ok=True)

    def show(self, rgb, w, h, flags=0, at=None):
        """A new picture of the game."""
        assert len(rgb) == w * h * 3; self.n += 1; self.pic = (self.n, at or self.now(), w, h, bytes(rgb), flags); self.known[self.n] = self.pic[1]; self.known.pop(self.n - 64, None); return self.pic
    def frame(self): return self.pic
    def look(self, x=0, y=0, w=1, h=1, most=960): request('look', dict(x=x, y=y, w=w, h=h, most=most)); return dict(png=b'\x89PNG', w=1, h=1, seq=self.pic[0], captured_ns=self.pic[1]) if self.pic else self.no('blind')
    def ocr(self, regions=((0, 0, 1, 1),), langs=None):
        request('ocr', dict(regions=[list(r) for r in regions], langs=langs)); return dict(lines=[l for l in self.text if any(r[0] <= l['x'] + l['w'] / 2 <= r[0] + r[2] and r[1] <= l['y'] + l['h'] / 2 <= r[1] + r[3] for r in regions)], seq=self.pic[0], captured_ns=self.pic[1]) if self.pic else self.no('blind')

    def lease(self, lease, task, revision, keys=(), axes=(), buttons=(), until_ns=0, hold_ms=150, rate=30, step=0, long=(), theirs=(), their_mouse=False, way='app'):
        q = request('lease', dict(lease=lease, task=task, revision=revision, keys=keys, long=long, buttons=buttons, axes=axes, theirs=theirs, their_mouse=int(their_mouse), until_ns=until_ns, hold_ms=hold_ms, rate=rate, step=step, way=way)); now = self.now()
        if not self.bound: return self.no('unbound')
        if self.l: return self.no('second')
        if not self.front: return self.no('front')
        if lease in self.used or revision <= self.again.get(task, -1): return self.no('again')
        if not now < until_ns <= now + 900 * 10 ** 9: return self.no('time')
        if set(q['long']) - set(q['keys']) or set(q['keys']) & set(q['theirs']) or their_mouse and (axes or buttons): return self.no('shared')
        self.used.add(lease); self.watched = None; self.l, self.last, self.busy = dict(q, seq=0, since=now, all=set(q['keys']) | set(q['buttons'])), '', []; return dict(ok=True, since_ns=now, held=[])

    def free(self, which, ends=False):
        for k in reversed(which): self.held.pop(k); self.sent.append((self.now(), 'up', k, 0, 0))
        return dict(keys=list(reversed(which)), left=[], stuck=[], asked_ns=self.now(), done_ns=self.now())
    def end(self, why, *events):
        own = why in ('revoke', 'closed'); was, self.l = self.l, None; of = was or (None if own else self.watched); self.watched = (was or self.watched) if why == 'revoke' else None
        if of and not own: self.again[of['task']] = of['revision']
        r = dict(self.free(list(self.held)), why=why, over=True, lease=of['lease'] if of else ''); self.last = why if of else self.last
        for e in list(events) + ([dict(r, event='released')] if of else []): self.told(e)
        return r
    def due(self):
        """What the watchdog of the helper does by itself is done here at the next call."""
        now = self.now(); out = [k for k, (until, _) in self.held.items() if until <= now]
        if self.l and now >= self.l['until_ns']: self.end('time')
        elif out: self.told(dict(self.free(out), event='released', why='hold', over=False, lease=self.l['lease'] if self.l else ''))
    def neutral(self): self.due(); return self.free(list(self.held))
    def revoke(self, why='done'): return self.end('revoke')
    def person(self, name='another key', by='key'): (self.l or self.watched) and self.end('taken', dict(event='taken', by=by, name=name, at=self.now()))
    def stop(self): self.end('stop', dict(event='stop', at=self.now()))
    def away(self, gone=True): self.front = not gone; e = dict(event='front', at=self.now()); e['is'] = not gone; self.end('front', e) if gone else self.told(e)

    def act(self, lease, seq, basis, basis_ns, kind, key=None, ms=None, dx=None, dy=None, x=None, y=None, revision=None, halt=None):
        if halt and halt(): raise G['Unsent']('It is over.')
        self.due(); l = self.l
        q = request('act', dict(lease=lease, revision=(l or dict(revision=0))['revision'] if revision is None else revision, seq=seq, basis=basis, basis_ns=basis_ns, kind=kind, key=key, ms=ms, dx=dx, dy=dy, x=x, y=y)); now = self.now()
        if not l: return self.no('over', last=self.last)
        if lease != l['lease']: return self.no('over')
        if q['revision'] != l['revision']: return self.no('revision')
        named = key in l['all']
        if kind == 'up':
            if not named: return self.no('key')
            l['seq'] = max(l['seq'], seq); return dict(sent_ns=self.free([key] if key in self.held else [])['done_ns'])
        if seq <= l['seq']: return self.no('order')
        l['seq'] = seq
        if self.known.get(basis) != basis_ns or not 0 <= now - basis_ns <= 400 * 10 ** 6 or basis_ns < l['since']: return self.no('stale')
        if kind == 'keep':
            if not named: return self.no('key')
            if key not in self.held or self.held[key][1]: return self.no('loose')
            self.held[key] = (min(now + l['hold_ms'] * 10 ** 6, l['until_ns']), False); return dict(sent_ns=now, until_ns=self.held[key][0])
        if kind in ('down', 'pulse', 'button'):
            if not named or kind == 'button' and not key.startswith('mouse_'): return self.no('key')
            if key in self.held: return self.no('held')
            t = ms or (l['hold_ms'] if kind == 'down' else min(60, l['hold_ms']))
            if t > (1500 if kind != 'down' and key in l['long'] else l['hold_ms']): return self.no('long')
            both = {k.removeprefix('right_') if k.startswith('right_') and k != 'right_bracket' else k for k in (*self.held, key)}
            if {'ctrl', 'alt'} <= both or 'ctrl' in both and both & KEPT or 'alt' in both and both & {'tab', 'escape', 'space'}: return self.no('chord')
            cost = 1 if kind == 'down' else 2
        else:
            need = [a for a, v in (('mouse_x', dx), ('mouse_y', dy)) if v] if kind == 'move' else [dict(wheel='wheel', point='pointer')[kind]]
            if set(need) - set(l['axes']): return self.no('key')
            if kind != 'point' and max(abs(dx or 0), abs(dy or 0)) > (l['step'] if kind == 'move' else min(10, l['step'])): return self.no('step')
            cost = 1
        self.busy = [b for b in self.busy if now - b < 10 ** 9]
        if len(self.busy) + cost > l['rate']: return self.no('rate')
        self.busy += [now] * cost
        if kind in ('down', 'pulse', 'button'): self.held[key] = (min(now + t * 10 ** 6, l['until_ns']), kind != 'down')
        self.sent.append((now, 'down' if kind in ('down', 'pulse', 'button') else kind, key, dx if x is None else x, dy if y is None else y)); return dict(sent_ns=self.now())
