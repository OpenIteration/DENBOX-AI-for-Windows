// How things move. Plain functions of 0..1, and one runner that turns them into time. Nothing here draws, and nothing runs at rest.
//   feedback 100-180 ms, a move in space 220-360 ms, longer only in a tour that someone asked for. No bounce: everything comes to rest exactly at its end.
import { clamp, mix, add, sub, mul, dot, cross, len, dist, norm, lerp, apply, quatXYZ, quatMatrix, slerp, invert, multiply, rayTri, RAD } from './math.mjs';
import { sceneAt, buildMeshes, meshBuilder, worldMatrix, matrixOf, decompose, LOOK } from './model.mjs';

/** Milliseconds: an answer to the hand, a move in space, one step of a tour, a cross-fade in place of a move. */
export const pace = Object.freeze({ feedback: 140, spatial: 320, tour: 1400, fade: 120 });

const glide = (s) => { const u = 1 - s; return 1 - u ** 4 * (1 + 4 * s); };
/** Curves from 0 to 1, exact at both ends. glide leaves at once and lands softly: the curve of play() from rest. */
export const ease = Object.freeze({
  linear: (s) => clamp(s), glide: (s) => glide(clamp(s)), out: (s) => 1 - (1 - clamp(s)) ** 3, in: (s) => clamp(s) ** 3,
  inOut: (s) => { const x = clamp(s); return x * x * x * (x * (x * 6 - 15) + 10); },
});
const EASED = Array.from({ length: 129 }, (_, i) => glide(i / 128));
// The time at which glide has come to x
function unglide(x) { if (x <= 0) return 0; if (x >= 1) return 1; let a = 0, b = 1; for (let i = 0; i < 128; i++) if (EASED[i + 1] >= x) { a = i / 128; b = (i + 1) / 128; break; } for (let i = 0; i < 24; i++) { const m = (a + b) / 2; if (glide(m) < x) a = m; else b = m; } return (a + b) / 2; }

/** Follows a target that keeps moving, such as a hand. Worked out exactly, so the frame rate does not matter.
 *  value: a number or a list of numbers. damping: 1/s; left out it is critical, without overshoot. → {value, velocity, target, still, to(target), jump(value), step(seconds)} */
export function spring({ stiffness = 420, damping = 2 * Math.sqrt(stiffness), value = 0, rest = 1e-4 } = {}) {
  if (!(stiffness > 0) || !(damping > 0)) throw new Error('A spring needs a stiffness and a damping above zero.');
  const many = Array.isArray(value), list = (v) => many ? [...v] : [v], give = (v) => many ? [...v] : v[0]; let x = list(value), v = x.map(() => 0), goal = [...x];
  const half = damping / 2, w2 = stiffness - half * half;
  const s = {
    get value() { return give(x); }, get velocity() { return give(v); }, get target() { return give(goal); }, get still() { return v.every((a, i) => a === 0 && x[i] === goal[i]); },
    to(t) { goal = list(t); return s; }, jump(t) { x = list(t); goal = [...x]; v = x.map(() => 0); return s; },
    step(seconds) {
      const t = clamp(seconds, 0, 10), e = Math.exp(-half * t);
      x.forEach((_, i) => {
        const d = x[i] - goal[i], b = v[i] + half * d; let y, z;
        if (Math.abs(w2) < 1e-6 * stiffness) { y = e * (d + b * t); z = e * (b - half * (d + b * t)); }
        else if (w2 > 0) { const w = Math.sqrt(w2), c = Math.cos(w * t), n = Math.sin(w * t); y = e * (d * c + b / w * n); z = e * (b * c - d * w * n) - half * y; }
        else { const w = Math.sqrt(-w2), p = Math.exp((w - half) * t) / 2, q = Math.exp((-w - half) * t) / 2; y = d * (p + q) + b / w * (p - q); z = b * (p + q) + d * w * (p - q) - half * y; }
        x[i] = goal[i] + y; v[i] = z;
      });
      if (x.every((a, i) => Math.abs(a - goal[i]) < rest && Math.abs(v[i]) < rest * 20)) { x = [...goal]; v = x.map(() => 0); }
      return s;
    },
  };
  return s;
}

/** Runs run(value, {velocity, moving}) from `from` to 1, once per frame and only while something moves.
 *  to(value) turns it round or sends it further at any moment: it keeps the speed it has, so nothing jerks. hold(value) lets a hand lead it; to() then takes over with the speed of the hand.
 *  reduced: true, or a function that is asked before every frame: straight to the end, one call. The host may cross-fade the picture over pace.fade.
 *  signal: an AbortSignal; it stops where it is. clock {frame, cancel}: requestAnimationFrame and its opposite. Without one it goes straight to the end.
 *  → {value, velocity, target, running, done: a promise {finished}, to, reverse, hold, stop, finish} */
export function play(run, { ms = pace.spatial, from = 0, to = 1, reduced = false, signal = null, clock = null } = {}) {
  const frame = clock ? clock.frame : globalThis.requestAnimationFrame?.bind(globalThis), cancel = clock ? clock.cancel : globalThis.cancelAnimationFrame?.bind(globalThis);
  const quiet = () => typeof reduced === 'function' ? !!reduced() : !!reduced, span = Math.max(1e-6, Math.abs(to - from));
  let x = from, v = 0, start = from, goal = from, leg = null, id = 0, last = null, held = null, over = false, settle = null, done = Promise.resolve({ finished: true });
  const say = () => run(x, { velocity: v, moving: !!leg });
  const end = (finished) => { if (id) cancel?.(id); id = 0; leg = null; last = null; const f = settle; settle = null; f?.({ finished }); };
  const arrive = () => { x = goal; v = 0; leg = null; try { say(); } finally { if (!leg) end(true); } };
  const tick = (now) => {
    id = 0; if (over || !leg) return; if (quiet()) return arrive();
    // The first picture already shows a step; after a stall it goes on from where it was rather than leaping
    leg.at += last === null ? .008 : clamp((now - last) / 1000, 0, .064); last = now; const s = leg.at / leg.T; if (s >= 1) return arrive();
    // Speed (1-s)^3 (V + k s): starts with the speed there is, ends without any, never passes the end
    const u = 1 - s, { V, k, T, x0 } = leg; x = x0 + (V + k) * (1 - u ** 4) / 4 - k * (1 - u ** 5) / 5; v = u ** 3 * (V + k * s) / T;
    id = frame(tick); try { say(); } catch (e) { end(false); throw e; }
  };
  const c = {
    get value() { return x; }, get velocity() { return v; }, get target() { return goal; }, get running() { return !!leg; }, get done() { return done; },
    to(target, time = ms) {
      if (over || !Number.isFinite(target)) return c; held = null; if (leg && target === goal) return c; const d = target - x;
      if (!leg && d === 0) { if (v) { v = 0; say(); } goal = target; if (!settle) done = Promise.resolve({ finished: true }); return c; }
      if (!settle) done = new Promise((f) => { settle = f; }); start = goal; goal = target;
      if (!frame || !(time > 0) || d === 0 && !v || quiet()) { arrive(); return c; }
      let T = time / 1000 * clamp(Math.sqrt(Math.abs(d) / span), .5, 1); if (v * d > 0) T = Math.min(T, 5 * d / v); else if (v) T = Math.min(T, Math.max(.12, 4 * Math.max(Math.abs(d), .15 * span) / Math.abs(v)));
      const V = v * T; leg = { x0: x, V, k: 20 * d - 5 * V, T, at: 0 }; if (!id) { last = null; id = frame(tick); } return c;
    },
    reverse: () => c.to(goal === from ? to : goal === to ? from : start),
    hold(value) {
      if (over || !Number.isFinite(value)) return c; const now = globalThis.performance.now(), was = held; if (leg || id) end(false);
      if (was && now > was.now) { const a = clamp((now - was.now) / 40), top = 8 * span; v = clamp(mix(v, (value - was.x) / (now - was.now) * 1000, a), -top, top); } else if (!was) v = 0;
      held = { x: value, now }; x = goal = value; say(); return c;
    },
    // Lets go: with the speed of the hand, or none when the hand had stopped
    release: (target) => { if (held && globalThis.performance.now() - held.now > 80) v = 0; return c.to(target); },
    stop() { if (leg) goal = x; v = 0; end(false); return c; },
    finish() { if (leg) arrive(); return c; },
  };
  if (signal) { const halt = () => { c.stop(); over = true; }; if (signal.aborted) { over = true; done = Promise.resolve({ finished: false }); return c; } signal.addEventListener('abort', halt, { once: true }); }
  return c.to(to);
}

// ---- A wave through several things ----
const spotOf = (i) => Array.isArray(i) ? i : i.at ? i.at : i.min ? lerp(i.min, i.max, .5) : [(i.x ?? i.left ?? 0) + (i.width || 0) / 2, (i.y ?? i.top ?? 0) + (i.height || 0) / 2, i.z || 0];
/** When a wave from origin reaches each thing, in ms. items and origin: points, boxes {min, max} or rectangles. Nearer is sooner; the farthest waits `spread`. */
export function ripple(items, origin, { spread = 120 } = {}) {
  const o = spotOf(origin), far = [...items].map((i) => { const p = spotOf(i); return Math.hypot(p[0] - o[0], p[1] - o[1], (p[2] || 0) - (o[2] || 0)); }), most = Math.max(1e-9, ...far);
  // Close together it takes less time: never more than 30 ms for each thing
  const all = Math.min(spread, 30 * far.length); return far.map((d) => all * d / most);
}
/** How far one thing is when the whole wave is at t: each runs for `each` ms after its delay, and the wave takes total = longest delay + each. */
export const within = (t, delay, each = pace.feedback, total = delay + each) => clamp((t * total - delay) / each);

// ---- Cameras ----
const around = (a) => Math.atan2(Math.sin(a), Math.cos(a));
const outward = (yaw, pitch) => [Math.sin(yaw) * Math.cos(pitch), Math.sin(pitch), Math.cos(yaw) * Math.cos(pitch)];
const level = (yaw, pitch) => [-Math.sin(yaw) * Math.sin(pitch), Math.cos(pitch), -Math.cos(yaw) * Math.sin(pitch)];
// A camera as turns about its target. Straight from above or below the turn comes from up, so that nothing spins.
function poseOf(c) {
  const v = sub(c.eye, c.target), away = Math.max(1e-6, len(v)), d = norm(v), up = norm(c.up || [0, 1, 0]), pole = Math.abs(d[1]) > .99999, side = d[1] < 0 ? 1 : -1;
  const pitch = Math.asin(clamp(d[1], -1, 1)), yaw = pole ? Math.atan2(up[0] * side, up[2] * side) : Math.atan2(d[0], d[2]); let roll = 0;
  if (!pole) { const y = level(yaw, pitch), x = cross(y, d); roll = Math.atan2(dot(up, x), dot(up, y)); if (Math.abs(roll) < 1e-7) roll = 0; }
  return { target: [...c.target], away, yaw, pitch, roll, pole, tan: Math.tan(clamp(c.fov ?? 40, 1, 170) * RAD / 2) };
}
const copyOf = (c) => ({ ...c, eye: [...c.eye], target: [...c.target], up: [...(c.up || [0, 1, 0])], fov: c.fov ?? 40 });
// Seen size and place together, so that a long way first opens the view and closes it again on arrival (van Wijk and Nuij: the smoothest way to zoom and move at once)
function widen(w0, w1, u, rho) {
  if (rho < 1e-3 || u < 1e-4 * Math.min(w0, w1)) { const k = Math.log(w1 / w0); return { cost: Math.abs(k) / Math.max(rho, 1), at: (t) => [w0 * Math.exp(k * t), t] }; }
  const p = rho * rho, q = (w1 * w1 - w0 * w0), b0 = (q + p * p * u * u) / (2 * w0 * p * u), b1 = (q - p * p * u * u) / (2 * w1 * p * u), r = (b) => -Math.asinh(b), r0 = r(b0), S = (r(b1) - r0) / rho;
  return { cost: Math.abs(S), at: (t) => { const a = rho * S * t + r0; return [w0 * Math.cosh(r0) / Math.cosh(a), clamp(w0 / p * (Math.cosh(r0) * Math.tanh(a) - Math.sinh(r0)) / u)]; } };
}

// What the camera must stay out of
function nearest(p, a, b, c) {
  const e = sub(b, a), f = sub(c, a), q = sub(p, a), d1 = dot(e, q), d2 = dot(f, q); if (d1 <= 0 && d2 <= 0) return dist(p, a);
  const r = sub(p, b), d3 = dot(e, r), d4 = dot(f, r); if (d3 >= 0 && d4 <= d3) return dist(p, b);
  const vc = d1 * d4 - d3 * d2; if (vc <= 0 && d1 >= 0 && d3 <= 0) return dist(p, add(a, mul(e, d1 / (d1 - d3 || 1))));
  const s = sub(p, c), d5 = dot(e, s), d6 = dot(f, s); if (d6 >= 0 && d5 <= d6) return dist(p, c);
  const vb = d5 * d2 - d1 * d6; if (vb <= 0 && d2 >= 0 && d6 <= 0) return dist(p, add(a, mul(f, d2 / (d2 - d6 || 1))));
  const va = d3 * d6 - d5 * d4; if (va <= 0 && d4 - d3 >= 0 && d5 - d6 >= 0) return dist(p, add(b, mul(sub(c, b), (d4 - d3) / (d4 - d3 + d5 - d6 || 1))));
  const k = 1 / (va + vb + vc || 1); return dist(p, add(a, add(mul(e, vb * k), mul(f, vc * k))));
}
const gap = (p, min, max) => Math.hypot(...[0, 1, 2].map((k) => Math.max(min[k] - p[k], 0, p[k] - max[k])));
function solid(things) {
  // Triangles in the world, in boxes of 32 neighbours: most of them are never looked at one by one
  const lots = [], boxes = []; let left = 400000;
  for (const t of things) {
    if (t.min) { boxes.push({ min: t.min, max: t.max }); continue; }
    const g = t.mesh || t.points; if (!g || !g.pos.length) continue; const n = g.pos.length / 3, P = new Float64Array(n * 3), min = [Infinity, Infinity, Infinity], max = [-Infinity, -Infinity, -Infinity], m = t.matrix || [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1];
    for (let i = 0; i < n; i++) { const x = g.pos[i * 3], y = g.pos[i * 3 + 1], z = g.pos[i * 3 + 2]; for (let k = 0; k < 3; k++) { const v = m[k] * x + m[4 + k] * y + m[8 + k] * z + m[12 + k]; P[i * 3 + k] = v; if (v < min[k]) min[k] = v; if (v > max[k]) max[k] = v; } }
    const T = g.idx ? g.idx.length / 3 : 0; if (!T || T > left) { boxes.push({ min, max }); continue; } left -= T;
    const lot = { min, max, P, idx: g.idx, parts: [] };
    for (let i = 0; i < T; i += 32) { const a = [Infinity, Infinity, Infinity], b = [-Infinity, -Infinity, -Infinity], to = Math.min(T, i + 32); for (let j = i * 3; j < to * 3; j++) { const v = g.idx[j] * 3; for (let k = 0; k < 3; k++) { if (P[v + k] < a[k]) a[k] = P[v + k]; if (P[v + k] > b[k]) b[k] = P[v + k]; } } lot.parts.push({ min: a, max: b, from: i, to }); }
    lots.push(lot);
  }
  const corner = (l, i) => { const v = l.idx[i] * 3; return [l.P[v], l.P[v + 1], l.P[v + 2]]; };
  // The room around p, no more than `most`
  function room(p, most, soFar = most) { let d = soFar; for (const l of lots) if (gap(p, l.min, l.max) < d) for (const b of l.parts) if (gap(p, b.min, b.max) < d) for (let i = b.from; i < b.to; i++) d = Math.min(d, nearest(p, corner(l, i * 3), corner(l, i * 3 + 1), corner(l, i * 3 + 2))); return d; }
  function crosses(p, q) {
    const lo = p.map((x, k) => Math.min(x, q[k])), hi = p.map((x, k) => Math.max(x, q[k])), meet = (b) => [0, 1, 2].every((k) => lo[k] <= b.max[k] && hi[k] >= b.min[k]), way = sub(q, p); if (len(way) < 1e-12) return false;
    for (const l of lots) if (meet(l)) for (const b of l.parts) if (meet(b)) for (let i = b.from; i < b.to; i++) if (rayTri(p, way, corner(l, i * 3), corner(l, i * 3 + 1), corner(l, i * 3 + 2), 0, 1)) return true;
    return false;
  }
  return { boxes, room, crosses, some: lots.length + boxes.length > 0 };
}
const STEPS = 72;
/** The way from one camera to another: a function of 0..1 that gives cameras, exactly a and b at its ends.
 *  It travels around what it looks at, opens the view on long ways (arc 0..2, 1 = normal), keeps the horizon level and stays out of `things`: items of buildMeshes(), or boxes {min, max}.
 *  carry: what velocity() of the flight before gave, when this one takes over in mid-air; play it from 0 in .ms. tour: a slow, opt-in ride.
 *  .ms a fitting time, .velocity(t, speed) → {eye, target, fov} per second, .cut: true when there is no free way (in or out of a closed room): the picture changes once in the middle; cross-fade it. */
export function flight(a, b, { arc = 1, things = [], margin = null, carry = null, tour = false, ms = 0 } = {}) {
  const A = poseOf(a), B = poseOf(b); if (A.pole && !B.pole && Math.abs(around(B.yaw - A.yaw)) < 1e-6) A.yaw = B.yaw;
  const w0 = 2 * A.away * A.tan, w1 = 2 * B.away * B.tan, travel = dist(A.target, B.target), rho = 1.3 * Math.sqrt(clamp(arc, 0, 4)), zoom = widen(w0, w1, travel, rho), turn = around(B.yaw - A.yaw), tilt = B.pitch - A.pitch, roll = around(B.roll - A.roll);
  const size = Math.hypot(zoom.cost, turn * Math.cos((A.pitch + B.pitch) / 2), tilt, roll), fits = ms > 0 ? ms : tour ? clamp(700 + 620 * size, 900, 3200) : clamp(220 + 90 * size, 220, 360), T = fits / 1000;
  const path = ({ straight, way = 0, lift = 0, pull = 0, keep = 1 }) => (t) => {
    if (t <= 0) return copyOf(a); if (t >= 1) return copyOf(b); const [w, u] = zoom.at(t), tan = mix(A.tan, B.tan, t), hill = 16 * t * t * (1 - t) * (1 - t); let target = lerp(A.target, B.target, u), eye;
    if (straight) { eye = lerp(a.eye, b.eye, t); target = lerp(A.target, B.target, t); } else eye = add(target, mul(outward(A.yaw + (turn + way) * t, clamp(mix(A.pitch, B.pitch, t) + lift * hill, -1.5607, 1.5607)), w / (2 * tan) * (1 + pull * hill)));
    if (carry && keep) { const s = unglide(t), k = keep * T * s * (1 - s) ** 3 * (1 + 3 * s); eye = add(eye, mul(carry.eye, k)); target = add(target, mul(carry.target, k)); }
    const v = sub(eye, target), d = norm(v), pole = Math.hypot(d[0], d[2]) < 1e-6, yaw = pole ? mix(A.yaw, A.yaw + turn + way, t) : Math.atan2(d[0], d[2]), pitch = Math.asin(clamp(d[1], -1, 1)), y = level(yaw, pitch), x = cross(y, d), r = A.roll + roll * t;
    return { ...copyOf(b), eye, target, up: add(mul(y, Math.cos(r)), mul(x, Math.sin(r))), fov: 2 * Math.atan(tan) / RAD };
  };
  let best = path({}), cut = false;
  const S = things.length ? solid(things) : null;
  if (S && S.some) {
    const want = margin ?? .12 * Math.min(A.away, B.away), ra = S.room(a.eye, want), rb = S.room(b.eye, want), boxes = S.boxes.filter((x) => gap(a.eye, x.min, x.max) > 0 && gap(b.eye, x.min, x.max) > 0);
    // s: how much of the wanted distance is asked for. Close to its ends a flight may be as near as the ends are.
    const free = (f, s) => {
      const p = []; for (let i = 0; i <= STEPS; i++) p.push(f(ease.inOut(i / STEPS)).eye);
      const ok = (i) => {
        const ask = Math.min(want * s, .7 * ra + .3 * dist(p[i], p[0]), .7 * rb + .3 * dist(p[i], p[STEPS]));
        for (const x of boxes) if (gap(p[i], x.min, x.max) <= Math.min(ask, .9 * gap(a.eye, x.min, x.max), .9 * gap(b.eye, x.min, x.max))) return false;
        return i === 0 || i === STEPS || !(ask > 0) || S.room(p[i], ask) >= ask;
      };
      for (const step of [16, 4, 1]) for (let i = 0; i <= STEPS; i += step) if (!(step < 16 && i % (step * 4) === 0) && !ok(i)) return false;
      for (let i = 0; i < STEPS; i++) if (S.crosses(p[i], p[i + 1]) || boxes.some((x) => [1, 2, 3].some((k) => gap(lerp(p[i], p[i + 1], k / 4), x.min, x.max) <= 0))) return false;
      return true;
    };
    const tries = [], round = turn > 0 ? -2 * Math.PI : 2 * Math.PI;
    for (const lift of [0, .2, .4, .65, .95, -.2, -.4]) for (const pull of [0, .25, .6, 1.2]) for (const way of Math.abs(turn) > .7 ? [0, round] : [0]) tries.push({ lift, pull, way, cost: Math.abs(lift) + (lift < 0 ? .1 : 0) + .7 * pull + (way ? 2 * Math.PI - 2 * Math.abs(turn) : 0) });
    tries.push({ straight: true, cost: .5 }); tries.sort((x, y) => x.cost - y.cost);
    find: { for (const s of [1, .3, 0]) for (const keep of carry ? [1, .35, 0] : [1]) for (const x of tries) { const f = path({ ...x, keep }); if (free(f, s)) { best = f; break find; } } cut = true; best = (t) => copyOf(t < .5 ? a : b); }
  }
  const f = (t) => best(clamp(t));
  f.ms = Math.round(fits); f.cut = cut;
  f.velocity = (t, speed) => { const x = clamp(t), h = 1e-4, p = Math.max(0, x - h), q = Math.min(1, x + h), c = f(p), d = f(q), k = cut || q === p ? 0 : speed / (q - p); return { eye: mul(sub(d.eye, c.eye), k), target: mul(sub(d.target, c.target), k), fov: (d.fov - c.fov) * k }; };
  return f;
}
/** One camera that can be sent somewhere else at any moment without a jerk. draw(camera, moving) is called for every new picture. options: those of play() and flight().
 *  things may be a function, asked at every start. → {camera, running, to(camera, options), stop(), take(camera): the hand has it now} */
export function pilot(draw, camera, options = {}) {
  let now = copyOf(camera), way = null, run = null;
  const p = {
    get camera() { return copyOf(now); }, get running() { return !!run?.running; }, get done() { return run ? run.done : Promise.resolve({ finished: true }); },
    to(next, more = {}) {
      const o = { ...options, ...more }, carry = run?.running ? way.velocity(run.value, run.velocity) : null, things = typeof o.things === 'function' ? o.things() : o.things; run?.stop();
      const f = way = flight(now, next, { ...o, things, carry }); run = play((t, i) => { now = f(t); draw(copyOf(now), i.moving); }, { ...o, ms: f.ms, from: 0, to: 1 }); return p;
    },
    stop() { run?.stop(); return p; }, take(c) { run?.stop(); now = copyOf(c); return p; },
  };
  return p;
}

// ---- One scene becomes another ----
const own = (o, k) => Object.prototype.hasOwnProperty.call(o, k);
const alike = (a, b) => a === b || JSON.stringify(a) === JSON.stringify(b);
const between = (a, b, t) => t <= 0 ? a : t >= 1 ? b : typeof a === 'number' ? mix(a, b, t) : a.map((x, i) => mix(x, b[i], t));
// Turns in degrees. About one axis they go the way the numbers say (a hinge from 0 to 270); otherwise the shortest way.
function turned(a, b, t) {
  if ([0, 1, 2].filter((k) => a[k] !== b[k]).length < 2) return between(a, b, t);
  return decompose(quatMatrix(slerp(quatXYZ(a.map((x) => x * RAD)), quatXYZ(b.map((x) => x * RAD)), t))).r;
}
const seenSize = (c) => dist(c.eye, c.target) * Math.tan(c.fov * RAD / 2);
// A mirrored size must not pass through nothing
const sized = (a, b, t) => a.map((x, k) => { const v = mix(x, b[k], t); return Math.abs(v) < 1e-4 ? 1e-4 : v; });
const placed = (a, b, t) => ({ t: between(a.t, b.t, t), r: turned(a.r, b.r, t), s: sized(a.s, b.s, t) });
const EXACT = ['segs', 'nx', 'nz', 'sides', 'budget', 'level', 'tolerance'];
// Can the numbers of one shape run into those of the other?
function sameForm(a, b) { return Object.keys({ ...a, ...b }).every((k) => alike(a[k], b[k]) || EXACT.includes(k) || form(a[k]) === form(b[k])); }
function form(v) { return typeof v === 'number' ? 'n' : Array.isArray(v) ? '[' + v.map(form).join() + ']' : 'x' + JSON.stringify(v); }
const blend = (a, b, t) => typeof b === 'number' && typeof a === 'number' ? mix(a, b, t) : Array.isArray(b) && Array.isArray(a) ? b.map((x, i) => blend(a[i], x, t)) : b;
const shaped = (a, b, t) => Object.fromEntries(Object.keys(b).map((k) => [k, EXACT.includes(k) || alike(a[k], b[k]) ? b[k] : blend(a[k], b[k], t)]));
const PAINT = ['color', 'alpha', 'metal', 'rough', 'ior', 'emit'];
const inLinear = (a, b, t) => a.map((x, i) => Math.sqrt(mix(x * x, b[i] * b[i], t)));
const painted = (a, b, t) => { const m = { ...(t < .5 ? a : b), name: b.name, double: a.double || b.double }; for (const k of PAINT) m[k] = k === 'color' ? inLinear(a[k], b[k], t) : mix(a[k], b[k], t); return m; };

// What everything stands on: the widest thing that lies below the rest, or a backdrop much wider than it. {id, min, max, top}
function groundOf(built, o, ids) {
  const box = new Map(), join = (id, min, max) => { const b = box.get(id) || { min: [Infinity, Infinity, Infinity], max: [-Infinity, -Infinity, -Infinity] }; for (let k = 0; k < 3; k++) { b.min[k] = Math.min(b.min[k], min[k]); b.max[k] = Math.max(b.max[k], max[k]); } box.set(id, b); }, area = (b) => (b.max[0] - b.min[0]) * (b.max[2] - b.min[2]), ups = new Map();
  for (const i of built.items) { const pos = (i.mesh || i.points).pos, min = [Infinity, Infinity, Infinity], max = [-Infinity, -Infinity, -Infinity]; for (let j = 0; j < pos.length; j += 3) for (let k = 0; k < 3; k++) { const v = i.matrix[k] * pos[j] + i.matrix[4 + k] * pos[j + 1] + i.matrix[8 + k] * pos[j + 2] + i.matrix[12 + k]; if (v < min[k]) min[k] = v; if (v > max[k]) max[k] = v; } const u = []; for (let x = i.id; x; x = o[x].parent) { join(x, min, max); u.push(x); } ups.set(i.id, u); }
  for (const id of ids.filter((x) => box.has(x)).sort((x, y) => area(box.get(y)) - area(box.get(x))).slice(0, 6)) {
    const b = box.get(id), rest = built.items.filter((i) => !ups.get(i.id).includes(id)).map((i) => box.get(i.id)); if (!rest.length) continue; const all = { min: [0, 1, 2].map((k) => Math.min(...rest.map((x) => x.min[k]))), max: [0, 1, 2].map((k) => Math.max(...rest.map((x) => x.max[k]))) };
    const near = .01 * dist(all.min, all.max), flat = b.max[1] <= all.min[1] + near; if (flat && area(b) >= area(all) || area(b) > 3 * area(all) && b.min[1] <= all.min[1] + near) return { id, ...b, top: flat ? b.max[1] : b.min[1] };
  }
  return null;
}

/** Scenes between a and b: a function of 0..1. What belongs together moves and changes shape; the rest folds away
 *  into its foot or grows out of it, near things first, and a new desk rolls out over the old one. Nothing turns to glass on the way.
 *  Together: linked to the same artifact, else the same id in two versions of one scene, else the same name and kind in the same place. timeA, timeB: the moment of each animation.
 *  The scenes it gives stand still (no tracks) and are for showing, never for saving. builtA, builtB: what buildMeshes gave for them, to save making it twice.
 *  backdrop: the app's own colour [sRGB] behind a scene without one, so that one runs into the other.
 *  .build(t) → the same as buildMeshes(f(t)), but with the shapes that are there already, so that no frame waits for one. Use it to draw.
 *  .pairs [[id in a, id in b]], .camera(t): the flight that goes with it, .ms */
export function morph(a, b, { timeA = 0, timeB = 0, builtA = null, builtB = null, arc = 1, tour = false, backdrop = null } = {}) {
  const still = (s, t) => { const x = sceneAt(s, t); return { ...x, anim: { ...x.anim, tracks: [] } }; }, A = still(a, timeA), B = still(b, timeB), oa = A.objects, ob = B.objects;
  const madeA = builtA || buildMeshes(a, timeA), madeB = builtB || buildMeshes(b, timeB);
  // ---- Who is who
  const to = new Map(), back = new Map(), pair = (x, y) => { if (!to.has(x) && !back.has(y)) { to.set(x, y); back.set(y, x); } }, insideCsg = (o, id) => { for (let p = o[id].parent; p; p = o[p].parent) if (o[p].kind === 'csg') return true; return false; };
  const ida = Object.keys(oa).filter((x) => !insideCsg(oa, x)), idb = Object.keys(ob).filter((x) => !insideCsg(ob, x)), groups = (x, y) => (oa[x].kind === 'group') === (ob[y].kind === 'group');
  for (const l of A.links) { const m = B.links.find((n) => n.artifact === l.artifact && !back.has(n.object)); if (m && ida.includes(l.object) && idb.includes(m.object) && groups(l.object, m.object)) pair(l.object, m.object); }
  const both = ida.filter((x) => own(ob, x)), kin = both.length && both.filter((x) => oa[x].name === ob[x].name && oa[x].kind === ob[x].kind).length * 2 > both.length;
  const [ga, gb] = [[madeA, oa, ida], [madeB, ob, idb]].map(([m, o, l]) => groundOf(m, o, l));
  const mapOf = (s, o) => (o.mat && s.materials[o.mat].map && s.assets[s.materials[o.mat].map].sha256) || null, samePicture = (x, y) => mapOf(A, oa[x]) === mapOf(B, ob[y]);
  if (kin) for (const x of both) if (idb.includes(x) && groups(x, x)) pair(x, x);
  // By name, from the outside in: a door of one house is not the door of another unless the houses belong together
  for (let level = [[null, null], ...to]; level.length;) {
    const found = []; for (const [p, q] of level) { const free = idb.filter((y) => ob[y].parent === q && !back.has(y) && y !== gb?.id); for (const x of ida) if (oa[x].parent === p && !to.has(x) && x !== ga?.id) { const i = free.findIndex((y) => ob[y].name === oa[x].name && ob[y].kind === oa[x].kind); if (i >= 0) { const y = free.splice(i, 1)[0]; pair(x, y); found.push([x, y]); } } }
    level = found;
  }
  if (ga && gb && !to.has(ga.id) && !back.has(gb.id) && oa[ga.id].kind === ob[gb.id].kind && ob[gb.id].kind !== 'group' && samePicture(ga.id, gb.id) && sameForm(oa[ga.id].source, ob[gb.id].source)) pair(ga.id, gb.id);
  // ---- Names in the scenes between: those of b, and new ones for what only a has
  let next = Math.max(A.next, B.next); const fresh = (k) => k + next++, objects = {}, moves = [], fades = [];
  const assets = { ...B.assets }, file = new Map(); for (const [k, v] of Object.entries(A.assets)) { let n = k; if (own(assets, k) && assets[k].sha256 !== v.sha256) for (let i = 0; own(assets, n); i++) n = ('was' + i + '.' + k).slice(0, 80); assets[n] = v; file.set(k, n); }
  const matA = Object.fromEntries(Object.entries(A.materials).map(([k, m]) => [k, { ...m, map: m.map && file.get(m.map) }])), materials = { ...B.materials }, mixes = [], known = new Map();
  // One material for every pair, however many things wear it
  const wear = (x, y) => {
    if (x === null) return y; const key = x + ' ' + y, p = matA[x], q = B.materials[y ?? x];
    if (!known.has(key)) { if (q && (y === null || x === y) && alike(p, q)) known.set(key, y ?? x); else { const id = fresh('m'); materials[id] = p; if (y !== null) mixes.push({ id, a: p, b: q }); known.set(key, id); } } return known.get(key);
  };
  const renamed = new Map(), nameA = (x) => { if (!renamed.has(x)) renamed.set(x, own(ob, x) || own(objects, x) ? fresh('o') : x); return renamed.get(x); };
  const made = new Map(), kidsOf = (o, id) => Object.keys(o).filter((k) => o[k].parent === id);
  const tree = (o, id) => { const s = o[id]; return s.kind === 'csg' ? [s.source.op, tree(o, s.source.a), tree(o, s.source.b), o[s.source.a].transform, o[s.source.b].transform, o[s.source.a].mat, o[s.source.b].mat] : s.source; };
  // Copies one thing with the solids it is cut from
  const lay = (o, id, name, fromA, parent) => {
    const s = o[id], wearing = (m) => m === null ? null : fromA ? wear(m, null) : m; let source = s.source; if (source.asset && fromA) source = { ...source, asset: file.get(source.asset) };
    if (source.mats) source = { ...source, mats: source.mats.map(wearing) }; if (s.kind === 'csg') { const k = [source.a, source.b].map((x) => { const n = fromA ? nameA(x) : x; lay(o, x, n, fromA, name); return n; }); source = { ...source, a: k[0], b: k[1] }; }
    objects[name] = { ...s, id: name, parent, mat: wearing(s.mat), source };
    const item = (fromA ? madeA : madeB).items.find((x) => x.id === id); if (!item) return; const it = { ...item, id: name, mat: wearing(item.mat), mats: item.mats.map(wearing) };
    if (item.mats.length > 1 && item.mesh) it.mesh = { ...item.mesh, groups: item.mesh.groups.map((g) => ({ ...g, mat: g.mat === null || g.mat === undefined ? null : wearing(g.mat) })) }; made.set(name, it);
  };
  // Where the middle of the foot of something is, in the space of its parent: it grows out of there
  const footOf = (built, o, id) => {
    const mine = new Set([id]); for (let grew = true; grew;) { grew = false; for (const [k, x] of Object.entries(o)) if (!mine.has(k) && mine.has(x.parent)) { mine.add(k); grew = true; } }
    const lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity]; for (const i of built.items) if (mine.has(i.id)) { const pos = (i.mesh || i.points).pos, step = 3 * Math.max(1, Math.floor(pos.length / 3 / 400)); for (let j = 0; j < pos.length; j += step) { const p = apply(i.matrix, [pos[j], pos[j + 1], pos[j + 2]]); for (let k = 0; k < 3; k++) { lo[k] = Math.min(lo[k], p[k]); hi[k] = Math.max(hi[k], p[k]); } } }
    if (!(lo[0] <= hi[0])) return { at: o[id].transform.t, far: 0, big: 0 }; const p = [(lo[0] + hi[0]) / 2, lo[1], (lo[2] + hi[2]) / 2], inv = o[id].parent && invert(worldMatrix({ objects: o }, o[id].parent)); return { at: inv ? apply(inv, p) : p, mid: p, big: dist(lo, hi) };
  };
  const visible = (o, id) => { for (let x = id; x; x = o[x].parent) if (!o[x].visible) return false; return true; };
  const sameParent = (x, y) => (oa[x].parent === null && ob[y].parent === null) || (oa[x].parent !== null && to.get(oa[x].parent) === ob[y].parent);
  // Things that come or go. ground: a desk or floor, which rolls out from under what one looks at
  const passing = (o, id, name, leaving) => {
    const g = leaving ? ga : gb, f = { name, leaving, base: o[id].transform, ...footOf(leaving ? madeA : madeB, o, id), wait: 0, free: o[id].parent === null, hair: 0 };
    if (g?.id === id) { const at = (leaving ? A : B).camera.target, p = [clamp(at[0], g.min[0], g.max[0]), g.top, clamp(at[2], g.min[2], g.max[2])], inv = o[id].parent && invert(worldMatrix({ objects: o }, o[id].parent)); f.ground = true; f.mid = null; f.tall = g.max[1] - g.top > .1 * (g.max[0] - g.min[0]) && !f.base.r[0] && !f.base.r[2]; f.reach = Math.min(1, 4 * seenSize((leaving ? A : B).camera) / Math.min(g.max[0] - g.min[0], g.max[2] - g.min[2])); f.at = inv ? apply(inv, p) : p; if (leaving) f.hair = -.0008 * Math.hypot(g.max[0] - g.min[0], g.max[2] - g.min[2]); }
    fades.push(f); return f;
  };
  // A part with a parent of its own kind goes with it; a desk goes for itself
  const spread = (o, id, leaving) => { for (const k of kidsOf(o, id)) { if (o[id].kind === 'csg' && (k === o[id].source.a || k === o[id].source.b)) continue; if ((leaving ? to : back).has(k)) continue; if (k === (leaving ? ga : gb)?.id) { alone(o, k, leaving); continue; } const n = leaving ? nameA(k) : k; lay(o, k, n, leaving, leaving ? nameA(id) : id); spread(o, k, leaving); } };
  const alone = (o, id, leaving) => { const n = leaving ? nameA(id) : id, d = decompose(worldMatrix({ objects: o }, id)), free = { ...o, [id]: { ...o[id], parent: null, transform: { t: d.t, r: d.r, s: d.s } } }; passing(free, id, n, leaving); lay(free, id, n, leaving, null); spread(o, id, leaving); };
  const none = { t: [0, 0, 0], r: [0, 0, 0], s: [1, 1, 1] };
  for (const [x, y] of to) {
    const p = oa[x], q = ob[y], local = sameParent(x, y), w = (s, id) => { const d = decompose(worldMatrix(s, id)); return { t: d.t, r: d.r, s: d.s }; }, m = { name: y, a: local ? p.transform : w(A, x), b: local ? q.transform : w(B, y) }, parent = local ? q.parent : null; moves.push(m);
    const seen = [visible(oa, x), visible(ob, y)], stored = p.kind === 'csg' || p.source.asset, fits = p.kind === q.kind && p.source.shape === q.source.shape && samePicture(x, y) && (stored ? alike(tree(oa, x), tree(ob, y)) && (!p.source.asset || A.assets[p.source.asset].sha256 === B.assets[q.source.asset].sha256) : sameForm(p.source, q.source));
    if (p.kind === 'group' || fits && seen[0] === seen[1]) {
      lay(ob, y, y, false, parent); objects[y].mat = p.mat === null || q.mat === null ? q.mat : wear(p.mat, q.mat); if (!stored && q.kind !== 'group' && !alike(p.source, q.source)) m.form = [p.source, q.source];
      const it = made.get(y); if (it && it.mats.length === 1) { it.mat = objects[y].mat; it.mats = [it.mat]; } continue;
    }
    // The same thing in another form: both ride on one empty group, and the new one opens over the old one
    const seat = fresh('o'); objects[seat] = { id: seat, name: q.name, kind: 'group', parent, visible: true, transform: m.b, mat: null, source: {} }; m.name = seat;
    for (const leaving of [true, false]) {
      const o = leaving ? oa : ob, id = leaving ? x : y, n = leaving ? nameA(x) : y; lay(o, id, n, leaving, seat); objects[n].transform = none; objects[n].visible = seen[leaving ? 0 : 1];
      if (objects[n].visible) fades.push({ name: n, leaving, swap: seen[0] && seen[1], over: p.kind === q.kind && !stored && !samePicture(x, y), base: none, at: [0, 0, 0], big: footOf(leaving ? madeA : madeB, o, id).big || .01, wait: 0, hair: 0 }); spread(o, id, leaving);
    }
  }
  for (const leaving of [true, false]) {
    const o = leaving ? oa : ob, ids = leaving ? ida : idb, has = leaving ? to : back, ground = (leaving ? ga : gb)?.id;
    for (const id of ids) if (!has.has(id) && (o[id].parent === null || has.has(o[id].parent))) { if (id === ground) { if (!fades.some((f) => f.ground && f.leaving === leaving)) alone(o, id, leaving); continue; } const n = leaving ? nameA(id) : id, p = o[id].parent; passing(o, id, n, leaving); lay(o, id, n, leaving, p === null ? null : leaving ? to.get(p) : p); spread(o, id, leaving); }
  }
  // Leaving and arriving run through the picture as a wave from the middle of what they look at
  for (const leaving of [true, false]) { const list = fades.filter((f) => f.leaving === leaving && f.mid && !f.swap), d = ripple(list.map((f) => f.mid), leaving ? A.camera.target : B.camera.target, { spread: 1 }), most = Math.max(1e-9, ...d); list.forEach((f, i) => { f.wait = d[i] / most; }); }
  // ---- Lights pair up by id or name, then by kind, so that there are rarely more than the picture can hold
  const la = Object.entries(A.lights), lb = Object.entries(B.lights), lights = [], used = new Set(), find = (l, id) => lb.find(([k, m]) => !used.has(k) && m.type === l.type && (kin && k === id || m.name === l.name)) || lb.find(([k, m]) => !used.has(k) && m.type === l.type);
  const inWorld = (s, l) => { if (!l.parent) return l; const m = worldMatrix(s, l.parent), o = [m[12], m[13], m[14]]; return { ...l, parent: null, pos: apply(m, l.pos), dir: norm(sub(apply(m, l.dir), o)) }; }, dark = (l) => ({ ...l, intensity: 0, glow: 0 }), on = (l) => l.visible ? l : { ...dark(l), visible: true };
  for (const [k, l] of la) { const m = find(l, k); if (m) used.add(m[0]); lights.push({ id: m ? m[0] : own(B.lights, k) ? fresh('l') : k, a: l, b: m ? m[1] : null }); }
  for (const [k, l] of lb) if (!used.has(k)) lights.push({ id: k, a: null, b: l });
  for (const l of lights) { const tied = l.a && l.b && l.a.parent && to.get(l.a.parent) === l.b.parent && l.b.parent; if (!tied) { l.a &&= inWorld(A, l.a); l.b &&= inWorld(B, l.b); } l.from = l.a ? on(l.a) : null; l.till = l.b ? on(l.b) : null; if (tied) l.from = { ...l.from, parent: l.b.parent }; }
  const way = flight(A.camera, B.camera, { arc, tour, things: [...madeA.items, ...madeB.items] }), links = [...A.links.filter((l) => own(objects, renamed.get(l.object))).map((l) => ({ ...l, object: renamed.get(l.object) })), ...B.links.filter((l) => own(objects, l.object))];
  const la_ = A.look || LOOK, lb_ = B.look || LOOK, pa = { ...la_, backdrop: la_.backdrop || backdrop }, pb = { ...lb_, backdrop: lb_.backdrop || backdrop }, sharp = (f, t) => f && { ...f, blur: f.blur * t };
  const f = (time) => {
    const t = clamp(time); if (t === 0) return A; if (t === 1) return B; const o = { ...objects }, m = { ...materials }, l = {}, camera = way(t);
    // A lamp and a living room differ tenfold. On different desks both keep the size they have in the picture, and stand on one floor that runs from the old height to the new one.
    const swap = ga && gb && !to.has(ga.id), e = ease.inOut(t / .5), g = [A, B].map((s) => swap ? seenSize(camera) / seenSize(s.camera) : 1), c = [A, B].map((s, i) => swap ? camera.target : s.camera.target), top = swap ? [ga.top, gb.top].map((y, i) => c[i][1] + g[i] * (y - [A, B][i].camera.target[1])) : [0, 0], floor = !swap ? 0 : to.size ? mix(ga.top, gb.top, e) : mix(top[0], top[1], e);
    for (const x of moves) o[x.name] = { ...o[x.name], transform: placed(x.a, x.b, t), ...(x.form ? { source: shaped(x.form[0], x.form[1], t) } : {}) };
    for (const x of fades) {
      let k, rise = 1; // a backdrop rolls out flat, then its wall stands up behind everything
      let y = x.hair;
      if (x.over) { k = x.leaving ? +(t < .8) : ease.inOut(t / .75); if (!x.leaving) y = .03 * x.big * Math.min(ease.inOut(t / .2), 1 - ease.inOut((t - .7) / .3)); }
      else if (x.ground) { k = x.leaving ? 1 - ease.in((t - .55) / .4) : ease.out((t - .02) / .66); k *= x.reach + (1 - x.reach) * k ** 4; if (x.tall) rise = x.leaving ? 1 - ease.inOut((t - .1) / .45) : ease.inOut((t - .3) / .5); }
      else k = x.leaving ? 1 - ease.inOut((t - .1 * x.wait) / .5) : ease.inOut((t - .06 - .24 * x.wait) / .52);
      let put = add(x.at, add(mul(sub(x.base.t, x.at), k).map((v, i) => i === 1 ? v * rise : v), [0, y, 0])); const n = x.leaving ? 0 : 1, by = x.free ? g[n] : 1; if (x.free) put = add(add(c[n], mul(sub(put, [A, B][n].camera.target), by)), [0, floor - top[n], 0]);
      o[x.name] = { ...o[x.name], visible: k > .004, transform: { t: put, r: x.base.r, s: x.base.s.map((v, i) => Math.sign(v) * Math.max(1e-4, Math.abs(v * k * by * (i === 1 ? rise : 1)))) } };
    }
    for (const x of mixes) m[x.id] = painted(x.a, x.b, t);
    for (const x of lights) { const p = x.from || dark(x.till), q = x.till || dark(x.from), u = x.from && x.till ? t : x.from ? clamp(t * 2) : clamp(t * 2 - 1); l[x.id] = { ...q, pos: between(p.pos, q.pos, u), dir: norm(lerp(p.dir, q.dir, u)).some(Boolean) ? norm(lerp(p.dir, q.dir, u)) : q.dir, color: inLinear(p.color, q.color, u), intensity: mix(p.intensity, q.intensity, u), angle: mix(p.angle, q.angle, u), size: mix(p.size, q.size, u), glow: mix(p.glow, q.glow, u), visible: mix(p.intensity, q.intensity, u) > 0 }; }
    const near = t < .5 ? pa : pb, focus = alike(pa.focus, pb.focus) ? pb.focus : pa.focus?.distance && pb.focus?.distance ? { distance: Math.exp(mix(Math.log(pa.focus.distance), Math.log(pb.focus.distance), t)), blur: mix(pa.focus.blur, pb.focus.blur, t) } : sharp(near.focus, Math.abs(1 - 2 * t));
    const kept = focus?.object ? { ...focus, object: t < .5 ? to.get(focus.object) || renamed.get(focus.object) : focus.object } : focus;
    return { ...B, next, objects: o, materials: m, lights: l, links, assets, camera, look: { ...near, brightness: mix(pa.brightness, pb.brightness, t), exposure: mix(pa.exposure, pb.exposure, t), bloom: mix(pa.bloom, pb.bloom, t), grain: mix(pa.grain, pb.grain, t), backdrop: pa.backdrop && pb.backdrop ? inLinear(pa.backdrop, pb.backdrop, t) : near.backdrop, focus: kept } };
  };
  // Only shapes that change their own form are made anew; everything else is moved
  const forms = moves.filter((x) => x.form).map((x) => x.name), builder = meshBuilder(), floors = new Set(fades.filter((x) => x.ground && x.leaving).map((x) => x.name));
  f.build = (time) => {
    const t = clamp(time); if (t === 0) return madeA; if (t === 1) return madeB; const s = f(t), worlds = new Map(), shown = new Map(), one = {};
    const world = (id) => { if (!worlds.has(id)) { const o = s.objects[id], m = matrixOf(o.transform); worlds.set(id, o.parent ? multiply(world(o.parent), m) : m); } return worlds.get(id); }, seen = (id) => { if (!shown.has(id)) { const o = s.objects[id]; shown.set(id, o.visible && (!o.parent || seen(o.parent))); } return shown.get(id); };
    for (const id of forms) if (seen(id)) one[id] = { ...s.objects[id], parent: null }; const shapes = builder.build({ ...s, objects: one, lights: {} }, 0), newer = new Map(shapes.items.map((x) => [x.id, x])), items = [];
    for (const [id, it] of made) if (seen(id)) { const n = newer.get(id); items.push({ ...it, ...(n ? { mesh: n.mesh } : {}), ...(floors.has(id) ? { cast: false } : {}), matrix: world(id) }); }
    const lit = Object.entries(s.lights).filter(([, l]) => l.visible).map(([id, l]) => { const { parent, visible: _, ...rest } = l, m = parent ? world(parent) : null; return { id, ...rest, pos: m ? apply(m, l.pos) : l.pos, dir: m ? norm(sub(apply(m, l.dir), [m[12], m[13], m[14]])) : l.dir, angle: l.angle * RAD / 2 }; });
    return { items, lights: lit, camera: s.camera, materials: s.materials, ran: shapes.ran, errors: shapes.errors };
  };
  f.pairs = [...to]; f.camera = way; f.ms = tour ? Math.max(way.ms, pace.tour) : Math.max(way.ms, 300);
  return f;
}
