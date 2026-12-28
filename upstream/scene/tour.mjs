// A walk around a scene in a few pictures, and the walk from one scene to the next. Only when someone asks, and over at any moment.
// Nothing here draws. Between two pictures nothing runs; the host gets a camera and a focus, or a list of parts, and shows them.
import { clamp, mix, add, sub, mul, dot, cross, len, dist, norm, lerp, apply, applyDir, multiply, translate, scale, srgbToLinear, RAD } from './math.mjs';
import { environment } from './looks.mjs';
import { buildMeshes, pictureOf } from './model.mjs';
import { ease, flight, play, pace } from './motion.mjs';

const TITLES = Object.freeze({ hero: 'The whole scene', detail: 'Up close', reverse: 'From the other side', low: 'At table height', top: 'From above' });
const seen = (c) => 2 * dist(c.eye, c.target) * Math.tan((c.fov ?? 40) * RAD / 2);
const boxOf = (i) => { const p = (i.mesh || i.points).pos, m = i.matrix, min = [Infinity, Infinity, Infinity], max = [-Infinity, -Infinity, -Infinity]; for (let j = 0; j < p.length; j += 3) for (let k = 0; k < 3; k++) { const v = m[k] * p[j] + m[4 + k] * p[j + 1] + m[8 + k] * p[j + 2] + m[12 + k]; if (v < min[k]) min[k] = v; if (v > max[k]) max[k] = v; } return { min, max }; };
const joined = (l) => l.reduce((a, b) => ({ min: a.min.map((x, k) => Math.min(x, b.min[k])), max: a.max.map((x, k) => Math.max(x, b.max[k])) }), { min: [Infinity, Infinity, Infinity], max: [-Infinity, -Infinity, -Infinity] });
// A table, a floor, a wall: what goes on past the edge of the picture
const isGround = (b, w) => Math.max(b.max[0] - b.min[0], b.max[2] - b.min[2]) > 1.5 * w;
const axes = (c) => { const f = norm(sub(c.target, c.eye)); let r = cross(f, c.up || [0, 1, 0]); r = len(r) < 1e-6 ? [1, 0, 0] : norm(r); return { f, r, u: cross(r, f) }; };
const facing = (yaw, pitch) => [Math.sin(yaw) * Math.cos(pitch), Math.sin(pitch), Math.cos(yaw) * Math.cos(pitch)];

// ---- What a camera would see, as a small picture of numbers: which thing is where, and how far. Enough to judge a shot by.
const GW = 56, GH = 34;
function judge(list) {
  const lots = list.map((x) => { const p = (x.item.mesh || x.item.points).pos, P = new Float32Array(p.length); for (let j = 0; j < p.length; j += 3) { const q = apply(x.item.matrix, [p[j], p[j + 1], p[j + 2]]); P[j] = q[0]; P[j + 1] = q[1]; P[j + 2] = q[2]; } return { P, idx: x.item.mesh?.idx }; }), S = lots.map((l) => new Float32Array(l.P.length));
  return (c, aspect) => {
    const { f, r, u } = axes(c), ky = 1 / Math.tan(c.fov * RAD / 2), kx = ky / aspect, e = c.eye, id = new Int16Array(GW * GH).fill(-1), z = new Float32Array(GW * GH).fill(Infinity), near = 1e-3 * dist(c.eye, c.target);
    lots.forEach(({ P, idx }, n) => {
      const Q = S[n]; for (let j = 0; j < P.length; j += 3) { const a = P[j] - e[0], b = P[j + 1] - e[1], d = P[j + 2] - e[2], w = a * f[0] + b * f[1] + d * f[2]; Q[j] = ((a * r[0] + b * r[1] + d * r[2]) * kx / w + 1) * GW / 2; Q[j + 1] = (1 - (a * u[0] + b * u[1] + d * u[2]) * ky / w) * GH / 2; Q[j + 2] = w; }
      const dot_ = (x, y, w) => { const i = (y | 0) * GW + (x | 0); if (x >= 0 && y >= 0 && x < GW && y < GH && w < z[i]) { z[i] = w; id[i] = n; } };
      if (!idx) { for (let j = 0; j < Q.length; j += 3) if (Q[j + 2] > near) dot_(Q[j], Q[j + 1], Q[j + 2]); return; }
      for (let t = 0; t < idx.length; t += 3) {
        const a = idx[t] * 3, b = idx[t + 1] * 3, d = idx[t + 2] * 3, za = Q[a + 2], zb = Q[b + 2], zd = Q[d + 2]; if (za < near || zb < near || zd < near) continue;
        const x0 = Math.min(Q[a], Q[b], Q[d]), x1 = Math.max(Q[a], Q[b], Q[d]), y0 = Math.min(Q[a + 1], Q[b + 1], Q[d + 1]), y1 = Math.max(Q[a + 1], Q[b + 1], Q[d + 1]); if (x1 < 0 || y1 < 0 || x0 >= GW || y0 >= GH) continue;
        if (x1 - x0 < 1 && y1 - y0 < 1) { dot_((x0 + x1) / 2, (y0 + y1) / 2, (za + zb + zd) / 3); continue; }
        const den = (Q[b + 1] - Q[d + 1]) * (Q[a] - Q[d]) + (Q[d] - Q[b]) * (Q[a + 1] - Q[d + 1]); if (!den) continue;
        for (let y = Math.max(0, Math.ceil(y0 - .5)); y < Math.min(GH, y1 - .5); y++) for (let x = Math.max(0, Math.ceil(x0 - .5)); x < Math.min(GW, x1 - .5); x++) { const X = x + .5 - Q[d], Y = y + .5 - Q[d + 1], p = ((Q[b + 1] - Q[d + 1]) * X + (Q[d] - Q[b]) * Y) / den, q = ((Q[d + 1] - Q[a + 1]) * X + (Q[a] - Q[d]) * Y) / den; if (p >= -1e-6 && q >= -1e-6 && p + q <= 1 + 1e-6) dot_(x, y, 1 / (p / za + q / zb + (1 - p - q) / zd)); }
      }
    });
    return { id, z };
  };
}
// How far away to stand so that all points fit, and where to look
function fit(points, yaw, pitch, fov, aspect, room = .8) {
  const d = facing(yaw, pitch), c = { eye: d, target: [0, 0, 0], up: [0, 1, 0], fov }, { f, r, u } = axes(c), ty = Math.tan(fov * RAD / 2) * room, tx = ty * aspect; let at = points.reduce((a, p) => add(a, mul(p, 1 / points.length)), [0, 0, 0]), far = 0;
  // Each side of the picture is a slope: the nearest eye from which all points are inside
  const side = (axis, t) => { let a = -Infinity, b = -Infinity; for (const p of points) { const q = sub(p, at), x = dot(q, axis), w = dot(q, f); a = Math.max(a, x - w * t); b = Math.max(b, -x - w * t); } return { mid: (a - b) / 2, away: (a + b) / 2 / t }; };
  const h = side(r, tx), v = side(u, ty); far = Math.max(h.away, v.away, 1e-3); at = add(at, add(mul(r, h.mid), mul(u, v.mid))); return { eye: add(at, mul(d, far)), target: at, up: [0, 1, 0], fov };
}
// The opening of the lens with which something at `behind` turns this soft (a part of the height of the picture)
const openFor = (fov, distance, behind, soft) => { const long = .012 / Math.tan(fov * RAD / 2); return clamp(long * long / Math.max(.01, distance - long) / .024 / 2 * (behind - distance) / behind / soft, .7, 64); };
const sharpness = (f) => f ? 1 / f.stop : 0;

/** Three to five pictures of a scene and the ways between them. It starts and ends at the camera of the scene.
 *  time: the moment of the animation. built: what buildMeshes gave for it. aspect: width by height of the picture. most: 3 to 5.
 *  → {shots: [{id, title, camera, focus: null|{distance, stop}, rest}], legs: [flight], length in ms, chapters: [{id, title, at}],
 *     at(ms) → {camera, focus, shot, moving}: any moment, in both directions,
 *     run(draw, options) → see below}. rest is how long a picture stands still, in ms. A shot with cut: true has no free way to it: cross-fade there. */
export function tour(scene, { time = 0, built = null, aspect = 1.6, most = 5 } = {}) {
  const made = built || buildMeshes(scene, time), home = { ...scene.camera, eye: [...scene.camera.eye], target: [...scene.camera.target], up: [...(scene.camera.up || [0, 1, 0])], fov: scene.camera.fov ?? 40 }, w0 = seen(home);
  const list = made.items.filter((i) => (i.mesh || i.points).pos.length).map((item) => { const box = boxOf(item); return { item, box, ground: isGround(box, w0) }; }), look = judge(list), first = look(home, aspect), own = pictureOf(scene, made, home).focus;
  const count = (v) => { const n = new Int32Array(list.length); for (const i of v.id) if (i >= 0) n[i]++; return n; }, shown = count(first), things = list.map((x, i) => ({ ...x, i })).filter((x) => !x.ground && shown[x.i]);
  const legOf = (a, b, o = {}) => flight(a, b, { tour: true, arc: .7, things: made.items, ...o });
  const shots = [{ id: 'hero', camera: home, focus: own }], wide = things.length ? joined(things.map((x) => x.box)) : null;
  if (wide) {
    const size = dist(wide.min, wide.max), back = norm(sub(home.eye, home.target)), yaw0 = Math.atan2(back[0], back[2]), points = [], sure = new Set(things.map((x) => x.i)), foot = wide.min[1];
    for (const x of things) { const p = (x.item.mesh || x.item.points).pos, hop = 3 * Math.max(1, Math.ceil(p.length / 3 / 60)); for (let j = 0; j < p.length; j += hop) points.push(apply(x.item.matrix, [p[j], p[j + 1], p[j + 2]])); }
    const mat = (x) => made.materials[x.item.mat] || {}, sat = (c) => c ? Math.max(...c) - Math.min(...c) : 0;
    // Seen from here: how much of the things, how many different ones, and whether something stands in the way
    const read = (c) => {
      const v = look(c, aspect), n = count(v), all = GW * GH, d = dist(c.eye, c.target); let part = 0, block = 0, blank = 0; const kinds = new Set();
      for (let i = 0; i < all; i++) { const k = v.id[i]; if (k < 0) { blank++; continue; } if (sure.has(k)) part++; if (v.z[i] < .45 * d) block++; if (list[k].ground && v.z[i] < .8 * d && list[k].box.max[1] > foot + .3 * size) block += 2; }
      for (const x of things) if (n[x.i] > all * .002) kinds.add(x.item.mat); return { v, n, part: part / all, block: block / all, blank: blank / all, kinds: kinds.size, rich: rich(n) };
    };
    const rich = (n) => { let sum = 0, h = 0; for (const x of things) sum += n[x.i]; for (const x of things) if (n[x.i]) h -= n[x.i] / sum * Math.log(n[x.i] / sum); return h; }, usual = Math.max(.2, rich(shown));
    const above = (c) => c.eye[1] > foot + .02 * size;
    const best = (cams, value) => { // the best one that can be reached without passing through a wall; failing that, none
      const l = []; for (const x of cams) if (above(x.camera)) { const s = value(x, read(x.camera)); if (s !== null) l.push({ ...x, s }); } l.sort((x, y) => y.s - x.s); return l.slice(0, 4).find((x) => !legOf(home, x.camera).cut) || null;
    };
    // ---- Up close: something small, made of fine stuff, with other things behind it for the lens to dissolve
    const worth = things.map((x) => { const m = mat(x), s = dist(x.box.min, x.box.max) / size, glow = Math.max(...[].concat(m.emit || 0)); return { x, s, v: (.35 + .9 * (m.metal || 0) + (m.alpha < 1 ? .9 : 0) + (m.map ? .35 : 0) + .6 * sat(m.color) + (glow > 0 ? .5 : 0)) * Math.exp(-(((Math.log(s) - Math.log(.13)) / .85) ** 2)) * (.4 + Math.min(1, shown[x.i] / 25)) }; }).sort((a, b) => b.v - a.v);
    const spots = []; for (const q of worth) { const at = lerp(q.x.box.min, q.x.box.max, .5); if (spots.length < 6 && spots.every((o) => dist(o.at, at) > .12 * size)) spots.push({ ...q, at }); }
    const near = []; for (const q of spots) for (const turn of [-1.05, -.7, -.35, .35, .7, 1.05]) for (const pitch of [.2, .42]) { const wide_ = clamp(1.7 * q.s, .15, .34) * size, fov = 26, d = wide_ / (2 * Math.tan(fov * RAD / 2)); const at = add(q.at, [0, -.04 * wide_, 0]); near.push({ q, turn, camera: { eye: add(at, mul(facing(yaw0 + turn, pitch), d)), target: at, up: [0, 1, 0], fov } }); }
    const detail = best(near, (x, r) => {
      const mine = r.n[x.q.x.i] / (GW * GH), c = GH / 2 * GW + GW / 2, d = dist(x.camera.eye, x.camera.target); if (r.block > .05 || mine < .02) return null; let mid = 0, deep = 0;
      for (let y = -4; y < 5; y++) for (let k = -5; k < 6; k++) if (r.v.id[c + y * GW + k] === x.q.x.i) mid++; for (let i = 0; i < GW * GH; i++) if (sure.has(r.v.id[i]) && r.v.z[i] > 1.35 * d) deep++;
      return x.q.v * (.3 + mid / 99) * (.5 + .12 * Math.min(6, r.kinds)) * (.5 + Math.min(.5, 2.5 * deep / GW / GH)) * (.4 + Math.min(.6, r.part)) * (1 - r.blank);
    });
    if (detail) {
      // The focus lies on the skin that faces the camera, not in the middle of the thing
      const v = look(detail.camera, aspect), z = []; for (let y = -5; y < 6; y++) for (let k = -7; k < 8; k++) { const i = (GH / 2 + y) * GW + GW / 2 + k; if (v.id[i] === detail.q.x.i) z.push(v.z[i]); } z.sort((a, b) => a - b); const d = z.length ? z[z.length >> 1] : dist(detail.camera.eye, detail.camera.target);
      shots.push({ id: 'detail', camera: detail.camera, focus: { distance: d, stop: openFor(26, d, d * 1.3, .013) } });
    }
    // ---- The other side: as far round as there is something to see
    const round = (turns, pitches, fov, room = .78) => turns.flatMap((turn) => pitches.map((pitch) => ({ turn, camera: fit(points, yaw0 + turn, pitch, fov, aspect, room) })));
    const side = best(round([Math.PI, 2.6, -2.6, 2.15, -2.15, 1.7, -1.7, 1.3, -1.3], [.24, .42], 30), (x, r) => r.block > .04 ? null : (.35 + r.part) * Math.min(1.2, r.rich / usual) ** 1.5 * (.45 + .55 * Math.abs(x.turn) / Math.PI) * (1 - .6 * r.blank));
    if (side) shots.push({ id: 'reverse', camera: side.camera, focus: null, title: Math.abs(side.turn) < 2 ? 'From the side' : TITLES.reverse });
    // ---- From above, square to the scene: a plan
    // A long scene lies along the picture
    const cx = points.reduce((a, p) => a + p[0], 0) / points.length, cz = points.reduce((a, p) => a + p[2], 0) / points.length; let xx = 0, zz = 0, xz = 0; for (const p of points) { xx += (p[0] - cx) ** 2; zz += (p[2] - cz) ** 2; xz += (p[0] - cx) * (p[2] - cz); }
    const long = Math.hypot(xx - zz, 2 * xz) / (xx + zz || 1), lie = long > .35 ? -Math.atan2(2 * xz, xx - zz) / 2 : 0, step = long > .35 ? Math.PI : Math.PI / 2, square = lie + Math.round((yaw0 - lie) / step) * step, top = best([{ camera: fit(points, square, 1.42, 30, aspect, .78) }], (x, r) => r.block > .06 ? null : r.part);
    if (top) shots.push({ id: 'top', camera: top.camera, focus: null });
    const low = best(round(side && side.turn > 0 ? [-.55, -.85, -.3] : [.55, .85, .3], [.1, .16], 24, .84), (x, r) => r.block > .04 ? null : (.35 + r.part) * (.3 + r.rich / usual) * (1 - .4 * r.blank));
    if (low) { const d = dist(low.camera.eye, low.camera.target); shots.push({ id: 'low', camera: low.camera, focus: { distance: d, stop: openFor(24, d, d * 2, .006) } }); }
  }
  const room = clamp(Math.round(most), 3, 5); shots.length = Math.min(shots.length, room); for (const s of shots) { s.title ||= TITLES[s.id]; s.rest = s.id === 'detail' ? 1200 : 900; }
  const legsOf = () => shots.map((s, i) => legOf(s.camera, i + 1 < shots.length ? shots[i + 1].camera : home));
  // A picture behind a wall is left out as long as three remain
  let legs = legsOf(); for (let i; shots.length > 3 && (i = legs.findIndex((l) => l.cut)) >= 0;) { shots.splice(Math.min(i + 1, shots.length - 1), 1); legs = legsOf(); }
  shots.forEach((s, i) => { s.cut = i > 0 && legs[i - 1].cut; });
  const starts = []; let length = 0; shots.forEach((s, i) => { starts.push(length); length += s.rest + legs[i].ms; });
  const pointOf = (s) => s.focus ? s.focus.distance : dist(s.camera.eye, s.camera.target);
  // The focus travels with the picture: from one distance to the other while the lens closes or opens
  const focusOf = (from, to, d0, d1, t) => { const k = mix(from, to, ease.inOut(t)); return k < 1 / 60 ? null : { distance: Math.exp(mix(Math.log(d0), Math.log(d1), ease.inOut(clamp(t * 1.15)))), stop: 1 / k }; };
  const between = (i, t) => { const a = shots[i], b = shots[(i + 1) % shots.length]; return { camera: legs[i](t), focus: t <= 0 ? a.focus : t >= 1 ? b.focus : focusOf(sharpness(a.focus), sharpness(b.focus), a.focus ? pointOf(a) : pointOf(b), b.focus ? pointOf(b) : pointOf(a), t) }; };
  const at = (ms) => { const x = clamp(ms, 0, length); let i = shots.length - 1; while (i > 0 && starts[i] > x) i--; const p = x - starts[i] - shots[i].rest; if (p <= 0) return { ...between(i, 0), shot: i, moving: false }; const t = ease.glide(p / legs[i].ms); return { ...between(i, t), shot: t < .5 ? i : (i + 1) % shots.length, moving: t < 1 }; };

  /** Shows the tour. draw({camera, focus, shot, moving, cut, over}) is called only when the picture changes.
   *  from: the camera of the viewer now; it flies in from there and back to it. auto: false waits for next() at every picture. loop: from the last picture to the first.
   *  reduced: true or a function: every picture at once, and nothing goes on by itself. signal, clock: as in play(). wait {set, clear}: setTimeout and its opposite.
   *  → {shot, running, paused, over, done, next(), back() (on the way home next() does nothing and back() returns to the picture it left), go(i), pause(), resume(), skip(): home at once, take(): stays here because the hand has the camera now} */
  function run(draw, { from = null, auto = true, loop = false, reduced = false, signal = null, clock = null, wait = null } = {}) {
    const set = wait ? wait.set : (f, ms) => globalThis.setTimeout(f, ms), clear = wait ? wait.clear : (i) => globalThis.clearTimeout(i), base = from || home, quiet = () => typeof reduced === 'function' ? !!reduced() : !!reduced; let now = { camera: base, focus: from ? null : own }, here = -1, goal = -1, leg = null, timer = 0, paused = false, over = false, leaving = -1, finish; const done = new Promise((f) => { finish = f; });
    const show = (moving, cut = false) => draw({ camera: { ...now.camera, eye: [...now.camera.eye], target: [...now.camera.target], up: [...now.camera.up] }, focus: now.focus, shot: goal, moving, cut, over }), calm = () => { if (timer) clear(timer); timer = 0; };
    const end = (finished) => { if (over) return; calm(); leg?.play.stop(); leg = null; over = true; signal?.removeEventListener('abort', halt); finish({ finished }); }, halt = () => end(false);
    const rest = () => { calm(); if (over || paused || !auto || quiet() || goal < 0) return; timer = set(() => { timer = 0; if (quiet()) return; if (goal + 1 < shots.length) c.go(goal + 1); else if (loop) c.go(0); else leave(false); }, shots[goal].rest); };
    const fly = (target, focus, options = {}) => {
      calm(); const moving = leg?.play.running, carry = moving ? leg.way.velocity(leg.play.value, leg.play.velocity) : null, a = now, way = legOf(a.camera, target, { carry, ...options }), s0 = sharpness(a.focus), s1 = sharpness(focus), far = (x) => dist(x.eye, x.target), d1 = focus ? focus.distance : a.focus ? a.focus.distance : far(target), d0 = a.focus ? a.focus.distance : d1; leg?.play.stop(); const mine = leg = { way };
      const step = (t, i) => { now = { camera: way(t), focus: t >= 1 ? focus : t <= 0 ? a.focus : focusOf(s0, s1, d0, d1, t) }; show(i.moving, way.cut || quiet()); };
      mine.play = play(step, { ms: dist(a.camera.eye, target.eye) + dist(a.camera.target, target.target) < 1e-9 && a.camera.fov === target.fov && !carry ? 0 : way.ms, reduced, clock }); return mine.play.done.then((r) => r.finished && leg === mine);
    };
    const leave = (fast) => { if (goal >= 0) leaving = goal; goal = -1; fly(base, from ? null : own, fast ? { tour: false } : {}).then((ok) => { if (ok && goal < 0) { end(true); show(false); } }); };
    const c = {
      get shot() { return goal; }, get running() { return !!leg?.play?.running; }, get paused() { return paused; }, get over() { return over; }, done,
      go(i) {
        if (over || !Number.isInteger(i)) return c; const n = clamp(i, 0, shots.length - 1); if (n === goal) return c; leaving = -1;
        // Straight back the way it came: the same flight in the other direction
        const s = shots[n]; if (leg?.play.running && leg.to !== undefined && n === leg.from && goal === leg.to) { goal = n; const l = leg; [l.from, l.to] = [l.to, l.from]; l.play.to(l.play.target ? 0 : 1).done.then((r) => { if (r.finished && goal === n) rest(); }); return c; }
        const was = goal; goal = n; const settled = !leg?.play.running && was >= 0; fly(s.camera, s.focus).then((ok) => { if (ok && goal === n) rest(); }); if (settled && leg) { leg.from = was; leg.to = n; } return c;
      },
      next: () => leaving >= 0 ? c : goal + 1 < shots.length ? c.go(goal + 1) : loop ? c.go(0) : (over || leave(false), c), back: () => c.go(leaving >= 0 ? leaving : Math.max(0, goal - 1)),
      pause() { paused = true; calm(); return c; }, resume() { paused = false; if (!leg?.play.running) rest(); return c; },
      skip() { if (!over && leaving < 0) leave(true); return c; }, take() { end(false); return c; },
    };
    if (signal?.aborted) { end(false); return c; } signal?.addEventListener('abort', halt, { once: true }); return c.go(0);
  }
  return { shots, legs, length, chapters: shots.map((s, i) => ({ id: s.id, title: s.title, at: starts[i] })), at, run };
}

// ---- From one scene to the next: both stand in one long room, and the viewer walks over
// One side of a surface: what lies where dot(plane, [p, 1]) >= 0. Gives the item, a cut copy, or null.
function cut(item, box, plane, seam = null) {
  let lo = 0, hi = 0; for (let k = 0; k < 3; k++) { lo += plane[k] * (plane[k] > 0 ? box.min[k] : box.max[k]); hi += plane[k] * (plane[k] > 0 ? box.max[k] : box.min[k]); } if (lo + plane[3] >= 0) return item; if (hi + plane[3] <= 0) return null; if (!item.mesh) return item;
  const m = item.matrix, q = [0, 1, 2, 3].map((k) => plane[0] * m[k * 4] + plane[1] * m[k * 4 + 1] + plane[2] * m[k * 4 + 2] + (k === 3 ? plane[3] : 0)), g = item.mesh, n = g.pos.length / 3, far = new Float32Array(n), pos = [], nor = [], uv = [], idx = [], groups = [], had = new Map();
  for (let i = 0; i < n; i++) far[i] = q[0] * g.pos[i * 3] + q[1] * g.pos[i * 3 + 1] + q[2] * g.pos[i * 3 + 2] + q[3];
  const put = (a, b, t) => { const v = pos.length / 3; for (let k = 0; k < 3; k++) { pos.push(mix(g.pos[a * 3 + k], g.pos[b * 3 + k], t)); if (g.nor) nor.push(mix(g.nor[a * 3 + k], g.nor[b * 3 + k], t)); } if (g.uv) uv.push(mix(g.uv[a * 2], g.uv[b * 2], t), mix(g.uv[a * 2 + 1], g.uv[b * 2 + 1], t)); return v; }, keep = (a) => { if (!had.has(a)) had.set(a, put(a, a, 0)); return had.get(a); };
  for (const p of g.groups?.length ? g.groups : [{ start: 0, count: g.idx.length, mat: item.mat }]) {
    const start = idx.length; for (let i = p.start; i < p.start + p.count; i += 3) { const face = [], ends = []; for (let k = 0; k < 3; k++) { const a = g.idx[i + k], b = g.idx[i + (k + 1) % 3], x = far[a], y = far[b]; if (x >= 0) face.push(keep(a)); if (x >= 0 !== y >= 0) { const v = put(a, b, x / (x - y)); face.push(v); ends.push(v); } } if (seam && ends.length === 2) seam.push(ends.map((v) => ({ p: apply(m, pos.slice(v * 3, v * 3 + 3)), n: applyDir(m, nor.length ? nor.slice(v * 3, v * 3 + 3) : [0, 1, 0]) }))); for (let k = 2; k < face.length; k++) idx.push(face[0], face[k - 1], face[k]); }
    if (idx.length > start) groups.push({ ...p, start, count: idx.length - start });
  }
  return idx.length ? { ...item, mesh: { pos: new Float32Array(pos), nor: new Float32Array(nor), uv: new Float32Array(uv), idx: new Uint32Array(idx), groups } } : null;
}
// The new table is a sheet with an edge: a soft shadow on the old one, and a hair of the colours that glass makes
const HUES = [[250, 244, 232], [255, 214, 150], [255, 150, 140], [226, 140, 220], [140, 160, 255], [120, 220, 230], [200, 240, 200], [250, 246, 236]], SHADE = 40, BAND = 24;
const RIM = (() => { const w = SHADE + BAND, rgba = new Uint8Array(w * 4 * 4); for (let y = 0; y < 4; y++) for (let x = 0; x < w; x++) { const i = (y * w + x) * 4; if (x < SHADE) { rgba.set([0, 0, 0, Math.round(110 * (x / SHADE) ** 2.2)], i); continue; } const u = (x - SHADE) / BAND * (HUES.length - 1), n = Math.floor(u), p = HUES[n], q = HUES[Math.min(HUES.length - 1, n + 1)]; rgba.set([...[0, 1, 2].map((k) => Math.round(mix(p[k], q[k], u - n))), 255], i); } return { w, h: 4, rgba }; })();
const RIM_LOOK = Object.freeze({ name: 'Edge', color: [1, 1, 1], alpha: 1, metal: 0, rough: .45, ior: 1.45, emit: .1, double: true, map: 'tour-edge', wrap: 'clamp', filter: 'linear' });
// The plain colour behind a scene, for the moment in which the other side shows the sky: a far screen that shines so much that it looks the same once the picture is developed
const develop = (c) => { const v = .045, off = v * (1 - Math.exp(-Math.max(Math.min(...c), 0) / v)), d = c.map((x) => x - off), p = Math.max(...d), s = .64; if (p <= s) return d; const q = 1 - (1 - s) * Math.exp(-(p - s) / (1 - s)), k = 1 - Math.exp(-.12 * (p - q)); return d.map((x) => mix(x * q / p, q, k)); }; // as tone() in gl.mjs
const undevelop = (c) => { let x = [...c]; for (let i = 0; i < 40; i++) { const y = develop(x); x = x.map((v, k) => Math.max(0, v + (c[k] - y[k]) * 1.2)); } return x; };
function screenOf(c, aspect, far, color, exposure) {
  const { f, r, u } = axes(c), t = Math.tan(c.fov * RAD / 2) * far * 1.1, m = add(c.eye, mul(f, far)), n = mul(f, -1), pos = [[-1, -1], [1, -1], [1, 1], [-1, 1]].flatMap(([x, y]) => add(m, add(mul(r, x * t * aspect), mul(u, y * t)))), emit = undevelop(srgbToLinear(color.slice(0, 3))).map((x) => x / Math.max(.01, exposure));
  return { item: { id: '~tour-screen', name: 'Backdrop', mat: 'tour-screen', mats: ['tour-screen'], matrix: translate([0, 0, 0]), cast: false, ground: true, mesh: { pos: new Float32Array(pos), nor: new Float32Array([...n, ...n, ...n, ...n]), uv: new Float32Array(8), idx: new Uint32Array([0, 1, 2, 0, 2, 3]), groups: [{ start: 0, count: 6, mat: 'tour-screen' }] } }, look: { name: 'Backdrop', color: [0, 0, 0], alpha: 1, metal: 0, rough: 1, ior: 1, emit, double: true, map: null } };
}
function rimOf(seam, plane, eye, wide) {
  const pos = [], nor = [], uv = [], idx = [], N = plane.slice(0, 3);
  for (const s of seam) { const v = pos.length / 3, [a, b] = s, turn = dot(cross(N, sub(b.p, a.p)), norm(a.n)) * dot(norm(a.n), sub(eye, a.p)) > 0; for (const { p, n } of turn ? [b, a] : s) { let up = norm(n); if (dot(up, sub(eye, p)) < 0) up = mul(up, -1); const over = norm(sub(N, mul(up, dot(N, up)))); for (const [d, u] of [[-SHADE / BAND, 0], [1, 1]]) { pos.push(...add(add(p, mul(up, .2 * wide)), mul(over, d * wide))); nor.push(...up); uv.push(u, .5); } } idx.push(v, v + 1, v + 2, v + 1, v + 3, v + 2); }
  return idx.length ? { id: '~tour-edge', name: 'Edge', mat: 'tour-edge', mats: ['tour-edge'], matrix: translate([0, 0, 0]), cast: false, ground: true, mesh: { pos: new Float32Array(pos), nor: new Float32Array(nor), uv: new Float32Array(uv), idx: new Uint32Array(idx), groups: [{ start: 0, count: idx.length, mat: 'tour-edge' }] } } : null;
}
const inLinear = (a, b, t) => a.map((x, i) => Math.sqrt(mix(x * x, b[i] * b[i], t)));

/** The way from one scene to another. Both stand on one floor, each as large as it was in its own picture, and one steady camera moves from the first to the second.
 *  Nothing shrinks, fades or turns to glass: the things stay where they stand, the light walks along, and the new table follows a straight edge across the old one.
 *  a: a scene, or what at() gave when the way before was broken off. b: a scene. builtA, builtB: what buildMeshes gave, with the materials the host shows. texturesA, texturesB: its pictures by key.
 *  aspect: width by height. backdrop: the app's own colour behind a scene without one. tour: true for a slow walk; otherwise it is as short as every move in space.
 *  → f with f.ms, f.at(t, speed) → {items, lights, materials, textures, camera, picture} (picture: what pictureOf gives), exactly a and b at the ends, and
 *    f.run(draw, options of play()) → its controller: to(0) goes back, finish() skips. draw(frame, {moving}).
 *    f.warm() → a frame with everything of both in it. Drawn once before the start, in the same turn as f.at(0) and so never seen, it puts the new shapes on the graphics chip, so that no moving frame waits for them. Reduced motion: one call with b; the host may cross-fade over pace.fade. */
export function handover(a, b, { timeA = 0, timeB = 0, builtA = null, builtB = null, texturesA = {}, texturesB = {}, cubeA = null, cubeB = null, aspect = 1.6, backdrop = [.93, .905, .865], tour: slow = false, ms = 0 } = {}) {
  const open = (s, time, built, textures) => {
    if (s.picture && s.items) return { ...s, native: s, rest: null };
    const m = built || buildMeshes(s, time), picture = pictureOf(s, m, s.camera), camera = { ...s.camera, up: s.camera.up || [0, 1, 0], fov: s.camera.fov ?? 40 }; const o = { items: m.items, lights: m.lights, materials: m.materials, textures, camera, picture }; return { ...o, native: o };
  };
  const A = open(a, timeA, builtA, texturesA), B = open(b, timeB, builtB, texturesB), wa = seen(A.camera), wb = seen(B.camera), k = wa / wb;
  const sort = (S, w) => S.items.filter((i) => (i.mesh || i.points).pos.length).map((item) => { const box = boxOf(item); return { item, box, ground: item.ground ?? isGround(box, w) }; }), la = sort(A, wa), lb = sort(B, wb);
  const footOf = (l, S) => { const t = l.filter((x) => !x.ground); return t.length ? Math.min(...t.map((x) => x.box.min[1])) : l.length ? joined(l.map((x) => x.box)).min[1] : S.camera.target[1]; }, fa = footOf(la, A), fb = footOf(lb, B);
  // Shadows are drawn as finely as the things in the picture allow, so the others are left out while they are outside
  const inSight = ({ min, max }, c) => { const { f, r } = axes(c), t = Math.tan(c.fov * RAD / 2) * aspect * 1.15; let a = 0, b = 0; for (let i = 0; i < 8; i++) { const v = [(i & 1 ? max : min)[0] - c.eye[0], (i & 2 ? max : min)[1] - c.eye[1], (i & 4 ? max : min)[2] - c.eye[2]], w = Math.max(0, dot(v, f)) * t, x = dot(v, r); if (x > w) a++; else if (x < -w) b++; } return a < 8 && b < 8; };
  // What a scene keeps outside its own picture, such as a window that only throws a shadow, comes and goes with its table
  for (const [l, S] of [[la, A], [lb, B]]) for (const x of l) if (!x.ground && !inSight(x.box, S.camera)) { x.ground = true; x.stands = 2; }
  // ---- Where the second scene stands: beside the first, just so far that neither is in the picture of the other
  const yawOf = (c) => { const { f, u } = axes(c), d = Math.hypot(f[0], f[2]) > .05 ? f : u; return Math.atan2(d[0], d[2]); }, ya = yawOf(A.camera), yb = yawOf(B.camera), mid = ya + Math.atan2(Math.sin(yb - ya), Math.cos(yb - ya)) / 2;
  // Which way: where fewer walls and windows stand between the two
  const ahead = [Math.sin(mid), 0, Math.cos(mid)], toRight = [-Math.cos(mid), 0, Math.sin(mid)], reachOn = ({ min, max }, n, o) => { const m = dot(sub(lerp(min, max, .5), o), n), h = [0, 1, 2].reduce((a, i) => a + Math.abs(n[i]) * (max[i] - min[i]) / 2, 0); return [m - h, m + h]; };
  for (const [l, S, w] of [[la, A, wa], [lb, B, wb]]) for (const x of l) if (x.ground && !x.stands && x.box.max[1] - x.box.min[1] > .2 * w) { const [lo, hi] = reachOn(x.box, toRight, S.camera.target); x.stands = lo > 0 ? 1 : hi < 0 ? -1 : 0; if (S.items[0]?.ground !== undefined) x.stands = 0; }
  const blocks = (side) => la.filter((x) => x.stands === side).length + lb.filter((x) => x.stands === -side).length, sgn = blocks(-1) < blocks(1) ? -1 : 1, right = mul(toRight, sgn);
  const corners = (l) => l.filter((x) => !x.ground).flatMap(({ box: { min, max } }) => [0, 1, 2, 3, 4, 5, 6, 7].map((i) => [i & 1 ? max[0] : min[0], i & 2 ? max[1] : min[1], i & 4 ? max[2] : min[2]])), ca = corners(la), cb = corners(lb);
  const outside = (points, c, move, sign) => { const { f, r } = axes(c), t = Math.tan(c.fov * RAD / 2) * aspect * 1.03; return points.every((p) => { const v = sub(move(p), c.eye), w = dot(v, f); return dot(v, r) * sign * sgn > Math.max(0, w) * t; }); };
  const placeOf = (d) => { const to = add(A.camera.target, mul(right, d)); to[1] = fa + k * (B.camera.target[1] - fb); return { put: (p) => add(to, mul(sub(p, B.camera.target), k)), back: (p) => add(B.camera.target, mul(sub(p, to), 1 / k)), to }; };
  let far = .9 * wa, spot = placeOf(far); while (far < 9 * wa) { spot = placeOf(far); if (outside(cb, A.camera, spot.put, 1) && outside(ca, B.camera, spot.back, -1)) break; far += .1 * wa; }
  const M = multiply(translate(spot.put([0, 0, 0])), scale(k)), end = { ...B.camera, eye: spot.put(B.camera.eye), target: spot.put(B.camera.target) };
  // ---- Names: those of the first stay, so that its first moving picture needs nothing new
  const fresh = (dict, key) => { let n = key; while (Object.prototype.hasOwnProperty.call(dict, n)) n += '~'; return n; }, materials = { ...A.materials }, textures = { ...A.textures }, mat = new Map(), tex = new Map(), ids = Object.fromEntries(A.items.map((i) => [i.id, 1]));
  for (const [n, t] of Object.entries(B.textures)) { const x = fresh(textures, n); textures[x] = t; tex.set(n, x); } for (const [n, m] of Object.entries(B.materials)) { const x = fresh(materials, n); materials[x] = m.map ? { ...m, map: tex.get(m.map) ?? m.map } : m; mat.set(n, x); }
  materials['tour-edge'] = RIM_LOOK; textures['tour-edge'] = RIM;
  const wear = (n) => mat.get(n) ?? n, moved = lb.map(({ item, box, ground, stands }) => { const id = fresh(ids, item.id); ids[id] = 1; return { ground, stands, box: { min: spot.put(box.min), max: spot.put(box.max) }, item: { ...item, id, mat: wear(item.mat), mats: item.mats?.map(wear), matrix: multiply(M, item.matrix), ...(item.worldSize ? { worldSize: item.worldSize * k } : {}), ...(item.mesh?.groups?.length ? { mesh: { ...item.mesh, groups: item.mesh.groups.map((g) => ({ ...g, mat: wear(g.mat) })) } } : {}), ground } }; });
  const firsts = la.map((x) => ({ ...x, item: { ...x.item, ground: x.ground } })), still = [...firsts, ...moved].filter((x) => !x.ground), oldGround = firsts.filter((x) => x.ground), newGround = moved.filter((x) => x.ground);
  // ---- Light walks along with the viewer: each lamp goes to the place of its like
  const larger = (l) => ({ ...l, pos: spot.put(l.pos), ...(l.type === 'sun' ? {} : { intensity: l.intensity * k * k, size: (l.size ?? .02) * k }) }), pairs = [], lamps_ = B.lights.map(larger), left = new Set(lamps_), join = (l) => { const m = [...left].find((x) => x.type === l.type); if (m) left.delete(m); return m; };
  // The sun turns. A lamp goes out where it stands while the next one comes on; only when there are more than the picture can hold does one move over.
  const suns = A.lights.filter((l) => l.type === 'sun'), lamps = A.lights.filter((l) => l.type !== 'sun'); for (const l of suns) pairs.push([l, join(l)]); for (const l of lamps) pairs.push([l, pairs.length + lamps.length - lamps.indexOf(l) + left.size > 4 ? join(l) : null]); for (const m of left) pairs.push([null, m]);
  const at_ = (l) => lamps_.indexOf(l), lit = (t) => inOrder[t < .5 ? 0 : 1].map(([p, q], i) => {
    const id = 'h' + pairs.indexOf(inOrder[t < .5 ? 0 : 1][i]), u = ease.inOut((t - .1) / .7); if (!q) return { ...p, id, intensity: p.intensity * (1 - u), glow: (p.glow ?? 0) * (1 - u) }; if (!p) return { ...q, id, intensity: q.intensity * u, glow: (q.glow ?? 0) * u };
    const d = lerp(p.dir, q.dir, t); return { ...(t < .5 ? p : q), id, pos: lerp(p.pos, q.pos, t), dir: len(d) > 1e-6 ? norm(d) : q.dir, color: inLinear(p.color, q.color, t), intensity: mix(p.intensity, q.intensity, t), size: mix(p.size ?? 0, q.size ?? 0, t), angle: mix(p.angle ?? 0, q.angle ?? 0, t), glow: mix(p.glow ?? 0, q.glow ?? 0, t) };
  }).filter((l) => l.intensity > 0).slice(0, 4);
  const inOrder = [pairs, [...pairs].sort((x, y) => (x[1] ? at_(x[1]) : 9) - (y[1] ? at_(y[1]) : 9))];
  // ---- The way
  const way = (() => { const o = { arc: .5, tour: slow, carry: a.carry || null }, f = flight(A.camera, end, { ...o, things: still.map((x) => x.item) }); return f.cut ? flight(A.camera, end, o) : f; })();
  const reach = (l, sign) => { const v = l.map((p) => dot(sub(p, A.camera.target), right) * sign); return v.length ? Math.max(...v) : 0; }, gapAt = (reach(ca, 1) + (far - reach(cb.map(spot.back).length ? cb.map((p) => spot.put(p)).map((p) => sub(p, mul(right, far))) : [], -1))) / 2, G = add(A.camera.target, mul(right, clamp(gapAt, .2 * far, .8 * far)));
  const across = (c, p) => { const { f, r } = axes(c), v = sub(p, c.eye); return dot(v, r) / Math.max(1e-6, dot(v, f)) / (Math.tan(c.fov * RAD / 2) * aspect) * sgn; }, g0 = across(A.camera, G), g1 = across(end, G);
  // The edge between the tables: it comes in at one side of the picture, runs between the two scenes and leaves at the other
  const seamAt = (t, c) => across(c, G) + Math.max(0, 1.08 - g0) * (1 - ease.inOut(t / .45)) - Math.max(0, 1.08 + g1) * ease.inOut((t - .55) / .45);
  const edge = (t, c) => {
    const { f, r, u } = axes(c), x = seamAt(t, c), d = dist(c.eye, c.target), ray = add(f, mul(r, sgn * x * Math.tan(c.fov * RAD / 2) * aspect)), Q = add(c.eye, mul(ray, d)), flat = mul(norm(cross(ray, u)), sgn), hill = Math.sin(Math.PI * clamp(t)), y = [ray[0], 0, ray[2]], yaw = Math.atan2(y[0], y[2]) - .3 * sgn * hill, stand = mul(norm(cross([Math.sin(yaw), 0, Math.cos(yaw)], [0, 1, 0])), sgn);
    const n = norm(lerp(flat, stand, hill)); return [...n, -dot(n, Q)];
  };
  const pa = A.picture, pb = B.picture, bg = (p) => p.background || [...backdrop, 1], small = (q, s) => q && { distance: q.distance * s, stop: q.stop * s }, focusAt = (t) => { const f = t < .5 ? pa.focus : small(pb.focus, k), s = Math.abs(1 - 2 * t); return f && s > .02 ? { ...f, stop: Math.min(64, f.stop / s) } : null; };
  // Of a wide backdrop only the near part comes along, more and more until all of it is there: otherwise the shadows would have to spread over it at once
  const crop = (x, side, part, at, w, plane, seam) => {
    if (x.stands) return part > .42 ? x.item : { ...x.item, cast: false }; // its shadow belongs to its own table
    const full = Math.max(...x.box.max.map((v, i) => Math.max(Math.abs(v - at[i]), Math.abs(x.box.min[i] - at[i])))) * 1.8, near = 1.9 * w, u = ease.inOut(part / .85), R = u >= 1 || full <= near ? Infinity : near * (full / near) ** u; let i = cut(x.item, x.box, plane, seam);
    if (R < Infinity) for (const n of [mul(right, -side), ahead, [0, -1, 0]]) { if (!i) break; i = cut(i, x.box, [...n, R - dot(n, at)]); } return i;
  };
  // Different surroundings run into each other in eight steps
  const cubes = new Map(), skies = pa.environment !== pb.environment ? [a.cube || cubeA || environment(pa.environment, 128), cubeB || environment(pb.environment, 128)] : null;
  const cubeAt = (t) => { if (!skies) return null; const n = Math.round(ease.inOut(t) * 8), [p, q] = skies; if (n === 0 || n === 8) return n ? q : p; if (!cubes.has(n)) cubes.set(n, p.size === q.size ? { size: p.size, faces: p.faces.map((x, i) => { const y = q.faces[i], o = new Float32Array(x.length); for (let j = 0; j < o.length; j++) o[j] = x[j] + (y[j] - x[j]) * n / 8; return o; }) } : n < 4 ? p : q); return cubes.get(n); };
  const at = (time, speed = 0) => {
    const t = clamp(time); if (t === 0) return A.native; if (t === 1) return B.native; const camera = way(t), plane = edge(t, camera), other = plane.map((x) => -x), items = still.filter((x) => inSight(x.box, camera)).map((x) => x.item);
    const seam = [], hit = seamAt(t, camera);
    if (hit > -1.06) for (const x of oldGround) { const i = crop(x, -1, 1 - t, camera.target, seen(camera), other); if (i) items.push(i); } if (hit < 1.06) for (const x of newGround) { const i = crop(x, 1, t, camera.target, seen(camera), plane, seam); if (i) items.push(i); }
    // One side has a sky and the other a plain colour
    let looks = materials; if (pa.skybox !== pb.skybox && (pa.skybox ? hit < 1.06 : hit > -1.06)) {
      const plain = pa.skybox ? 1 : 0, { f } = axes(camera), deep = Math.max(1.05 * dist(camera.eye, camera.target), ...(plain ? moved : firsts).filter((x) => x.stands !== 2).flatMap(({ box: { min, max } }) => [0, 1, 2, 3, 4, 5, 6, 7].map((i) => dot(sub([i & 1 ? max[0] : min[0], i & 2 ? max[1] : min[1], i & 4 ? max[2] : min[2]], camera.eye), f))));
      const s = screenOf(camera, aspect, deep * 1.02, bg(plain ? pb : pa), mix(pa.exposure, pb.exposure, t)), i = cut(s.item, joined([0, 1, 2, 3].map((k) => { const p = [...s.item.mesh.pos.slice(k * 3, k * 3 + 3)]; return { min: p, max: p }; })), plain ? plane : other); if (i) { items.push(i); looks = { ...materials, 'tour-screen': s.look }; }
    }
    const rim = rimOf(seam, plane, camera.eye, .011 * seen(camera)); if (rim) items.push(rim);
    const m = (p) => mix(pa[p], pb[p], t); return { items, lights: lit(t), materials: looks, textures, camera, carry: speed ? way.velocity(t, speed) : null, cube: cubeAt(t), picture: { environment: t < .5 ? pa.environment : pb.environment, intensity: m('intensity'), exposure: m('exposure'), skybox: pa.skybox && (pb.skybox || hit > -1.06) || pb.skybox && (pa.skybox || hit < 1.06), background: inLinear(bg(pa), bg(pb), t), post: { bloom: mix(pa.post.bloom, pb.post.bloom, t), grain: mix(pa.post.grain, pb.post.grain, t) }, focus: focusAt(t) } };
  };
  const f = (t) => at(t); f.at = at; f.camera = way; f.ms = ms || (slow ? clamp(way.ms, 1400, 2400) : 360); f.distance = far / wa;
  f.run = (draw, o = {}) => play((t, i) => draw(at(t, i.velocity), i), { ms: f.ms, ...o }); f.fade = pace.fade; f.warm = () => at(.5); return f;
}
