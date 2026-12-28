// Cubic Bezier curves and curved patches. A piece is four points; a path is a list of pieces, each starting where the last one ends.
import { add, sub, mul, dot, cross, len, dist, norm, lerp, clamp } from './math.mjs';

const good = (p) => Array.isArray(p) && p.length === 3 && p.every((x) => Number.isFinite(x) && Math.abs(x) <= 1e6);
/** A single piece or a path, checked, as a path of its own. */
export function path(curve) {
  const list = Array.isArray(curve) && Array.isArray(curve[0]) && typeof curve[0][0] === 'number' ? [curve] : curve;
  if (!Array.isArray(list) || !list.length || list.length > 1024 || !list.every((s) => Array.isArray(s) && s.length === 4 && s.every(good))) throw new Error('A curve needs pieces of four points with three numbers each.');
  return list.map((s) => s.map((p) => [...p]));
}
const place = (list, t) => { t = clamp(t) * list.length; const i = Math.min(list.length - 1, Math.floor(t)); return [list[i], t - i, i]; };
const cubic = ([a, b, c, d], u) => { const v = 1 - u; if (u === 0) return [...a]; if (u === 1) return [...d]; return [0, 1, 2].map((k) => v * v * v * a[k] + 3 * v * v * u * b[k] + 3 * v * u * u * c[k] + u * u * u * d[k]); };
const slope = ([a, b, c, d], u) => { const v = 1 - u; return [0, 1, 2].map((k) => 3 * (v * v * (b[k] - a[k]) + 2 * v * u * (c[k] - b[k]) + u * u * (d[k] - c[k]))); };

/** t runs from 0 to 1 over the whole path; every piece takes the same share. Both ends are met exactly. */
export function point(curve, t) { const [s, u] = place(path(curve), t); return cubic(s, u); }
/** The direction of travel, length one. */
export function tangent(curve, t) {
  const [s, u] = place(path(curve), t); let d = slope(s, u);
  if (len(d) < 1e-9) d = u < .5 ? sub(s[2], s[0]) : sub(s[3], s[1]); if (len(d) < 1e-9) d = sub(s[3], s[0]);
  return norm(d);
}
/** Two paths that together run exactly like the first. */
export function split(curve, t) {
  const list = path(curve); if (!(t > 0 && t < 1)) throw new Error('A curve can only be split between its ends.');
  const [s, u, i] = place(list, t); if (u === 0) return [list.slice(0, i), list.slice(i)];
  const a = lerp(s[0], s[1], u), b = lerp(s[1], s[2], u), c = lerp(s[2], s[3], u), d = lerp(a, b, u), e = lerp(b, c, u), m = lerp(d, e, u);
  return [[...list.slice(0, i), [s[0], a, d, m]], [[[...m], e, c, s[3]], ...list.slice(i + 1)]];
}
/** Puts b behind a. b is moved so that it starts at the end of a. smooth turns its first handle in line with the last one of a and keeps its length. */
export function join(a, b, { smooth = true } = {}) {
  const x = path(a), y = path(b), end = x.at(-1)[3], by = sub(end, y[0][0]); for (const s of y) for (let k = 0; k < 4; k++) s[k] = add(s[k], by);
  y[0][0] = [...end];
  if (smooth) { const way = tangent(x, 1), far = dist(y[0][1], end) || dist(x.at(-1)[2], end); y[0][1] = add(end, mul(way, far)); }
  return [...x, ...y];
}
/** At every join: gap in metres and the bend in radians. Smooth means both are about zero. */
export function joins(curve) {
  const l = path(curve);
  return l.slice(1).map((s, i) => { const a = tangent([l[i]], 1), b = tangent([s], 0); return { gap: dist(l[i][3], s[0]), bend: Math.atan2(len(cross(a, b)), dot(a, b)) }; });
}
/** Moves one handle: piece and place 0 to 3. Ends stay joined and, with smooth, the handle on the other side follows. changed lists the pieces that need new geometry. */
export function drag(curve, piece, handle, to, { smooth = true } = {}) {
  const l = path(curve), s = l[piece]; if (!s || !(handle in s) || !good(to)) throw new Error('This handle does not exist or the place is not valid.');
  const by = sub(to, s[handle]), before = l[piece - 1], after = l[piece + 1], changed = new Set([piece]); s[handle] = [...to];
  if (handle === 0) { s[1] = add(s[1], by); if (before) { before[3] = [...to]; before[2] = add(before[2], by); changed.add(piece - 1); } }
  if (handle === 3) { s[2] = add(s[2], by); if (after) { after[0] = [...to]; after[1] = add(after[1], by); changed.add(piece + 1); } }
  const follow = (other, k, at) => { const way = norm(sub(at, to)); if (len(way)) other[k] = add(at, mul(way, dist(other[k], at))); };
  if (smooth && handle === 1 && before) { follow(before, 2, s[0]); changed.add(piece - 1); }
  if (smooth && handle === 2 && after) { follow(after, 1, s[3]); changed.add(piece + 1); }
  return { curve: l, changed: [...changed].sort((a, b) => a - b) };
}
export function length(curve, steps = 64) { const l = path(curve); let sum = 0; for (const s of l) { let p = s[0]; for (let i = 1; i <= steps; i++) { const q = cubic(s, i / steps); sum += dist(p, q); p = q; } } return sum; }

/** Sixteen points in four rows. u runs along a row, v from row to row; the front is where u, v and the normal turn counter-clockwise. */
export function patch(ctrl, mat = 0) {
  if (!Array.isArray(ctrl) || ctrl.length !== 16 || !ctrl.every(good)) throw new Error('A patch needs sixteen points with three numbers each.');
  return { ctrl: ctrl.map((p) => [...p]), mat };
}
const before = (a, b) => { for (let k = 0; k < 3; k++) if (a[k] !== b[k]) return a[k] < b[k]; return true; };
const alike = (a, b) => a[0] === b[0] && a[1] === b[1] && a[2] === b[2], onward = (s) => alike(s[0], s[3]) ? before(s[1], s[2]) : before(s[0], s[3]);
// The rim is worked out from its own four points, always from the same end, so that two patches that share it get the very same numbers
const rim = (s, t) => onward(s) ? cubic(s, t) : cubic([s[3], s[2], s[1], s[0]], 1 - t);
export function patchPoint(p, u, v) {
  const c = p.ctrl;
  if (v === 0) return rim(c.slice(0, 4), u); if (v === 1) return rim(c.slice(12), u); if (u === 0) return rim([c[0], c[4], c[8], c[12]], v); if (u === 1) return rim([c[3], c[7], c[11], c[15]], v);
  return cubic([0, 4, 8, 12].map((i) => cubic(c.slice(i, i + 4), u)), v);
}
export function patchNormal(p, u, v) {
  const c = p.ctrl, at = (u, v) => cross(slope([0, 1, 2, 3].map((j) => cubic([c[j], c[j + 4], c[j + 8], c[j + 12]], v)), u), slope([0, 4, 8, 12].map((i) => cubic(c.slice(i, i + 4), u)), v));
  let n = at(u, v); if (len(n) < 1e-12) n = at(clamp(u, .001, .999), clamp(v, .001, .999));
  return norm(n);
}

// How far a place is from a triangle
function off(p, a, b, c) {
  const e = sub(b, a), f = sub(c, a), n = cross(e, f), d = dot(n, n), w = sub(p, a);
  if (d > 1e-24) { const y = dot(cross(w, f), n) / d, z = dot(cross(e, w), n) / d; if (y >= 0 && z >= 0 && y + z <= 1) return Math.abs(dot(w, n)) / Math.sqrt(d); }
  return Math.min(offLine(p, a, b), offLine(p, b, c), offLine(p, c, a));
}
function offLine(p, a, b) { const d = sub(b, a), l = dot(d, d), t = l > 0 ? clamp(dot(sub(p, a), d) / l) : 0; return Math.hypot(p[0] - a[0] - d[0] * t, p[1] - a[1] - d[1] * t, p[2] - a[2] - d[2] * t); }
// Where the surface is compared with a triangle, as parts of its three corners: a few places, and many for a large one, so that no bend is overlooked
const grid = (n) => { const l = []; for (let i = 0; i <= n; i++) for (let j = 0; i + j <= n; j++) if (Math.max(i, j, n - i - j) < n) l.push([i / n, j / n, (n - i - j) / n]); return l; }, FEW = [...grid(3), [.6, .2, .2], [.2, .6, .2], [.2, .2, .6]], MANY = grid(8);
const SIDES = [(c) => [c[0], c[1], c[2], c[3]], (c) => [c[3], c[7], c[11], c[15]], (c) => [c[12], c[13], c[14], c[15]], (c) => [c[0], c[4], c[8], c[12]]];

/** Curved patches as one mesh. The triangle that is furthest from the true surface is parted first, and with it every triangle on the other side of the parted edge, also in the next patch. So no crack can open.
 *  With an eye, tolerance is the error per metre of distance; without one it is metres. A budget of triangles is never passed; then limited is true and tolerance tells the error that is left. depth bounds how often an edge is halved. */
export function tessellate(patches, { eye = null, tolerance = .002, budget = 20000, depth = 8 } = {}) {
  const list = patches.map((p) => Array.isArray(p) ? patch(p) : patch(p.ctrl, p.mat)), least = 2 ** -clamp(Math.round(depth) || 8, 1, 10); budget = Math.min(budget, 1000000);
  if (!(tolerance > 0)) throw new Error('The tolerance must be above zero.'); if (!(budget >= list.length * 2)) throw new Error(`${list.length} patches need at least ${list.length * 2} triangles.`);
  if (eye !== null && eye !== undefined) { eye = typeof eye === 'object' ? Array.from(eye) : []; if (!good(eye)) throw new Error('The eye needs a place of three numbers.'); } else eye = null;
  const rims = new Map(), heap = [], all = []; let total = 0, order = 0, left = 0, limited = false;
  // The surface of a patch at u, v, quickly
  const surface = ({ ctrl }) => { const c = Float64Array.from(ctrl.flat()); return (u, v) => { const x = 1 - u, y = 1 - v, a = [x * x * x, 3 * x * x * u, 3 * x * u * u, u * u * u], b = [y * y * y, 3 * y * y * v, 3 * y * v * v, v * v * v], o = [0, 0, 0]; for (let i = 0; i < 4; i++) for (let j = 0; j < 4; j++) { const w = b[i] * a[j], k = (i * 4 + j) * 3; o[0] += w * c[k]; o[1] += w * c[k + 1]; o[2] += w * c[k + 2]; } return o; }; };
  // An edge knows its triangles. On a rim it runs from one t to another along the four points that all patches there share; inside a patch its ends are corners.
  const edge = (a, b, along = null, from = 0, till = 1) => ({ ts: [], a, b, along, from, till });
  const bend = (e, t) => { if (e.bend === undefined) { const k = t.e.indexOf(e), a = t.v[k], b = t.v[(k + 1) % 3], f = t.of.at; e.bend = Math.max(...[1 / 3, .5, 2 / 3].map((s) => offLine(f(a.u + (b.u - a.u) * s, a.v + (b.v - a.v) * s), a.p, b.p))); } return e.bend; };
  const part = (of, v, e) => {
    const [a, b, c] = v, wide = Math.max(Math.abs(a.u - b.u), Math.abs(b.u - c.u), Math.abs(c.u - a.u), Math.abs(a.v - b.v), Math.abs(b.v - c.v), Math.abs(c.v - a.v)); let err = 0;
    for (const [x, y, z] of wide > .2 ? MANY : FEW) err = Math.max(err, off(of.at(a.u * x + b.u * y + c.u * z, a.v * x + b.v * y + c.v * z), a.p, b.p, c.p));
    const t = { of, v, e, err, rank: eye ? err / Math.max(.001, off(eye, a.p, b.p, c.p)) : err, n: order++, gone: false }; for (const x of e) x.ts.push(t); all.push(t); total++; push(heap, t); return t;
  };
  for (const [k, p] of list.entries()) {
    const corner = (u, v) => ({ u, v, p: patchPoint(p, u, v), i: -1 }), [a, b, c, d] = [corner(0, 0), corner(1, 0), corner(1, 1), corner(0, 1)];
    const sides = SIDES.map((f) => { let s = f(p.ctrl); const same = onward(s); if (!same) s = [...s].reverse(); const key = s.join(); let e = rims.get(key); if (!e) rims.set(key, e = edge(null, null, s)); return { e, same }; });
    const of = { k, p, at: surface(p), sides: sides.map((s) => s.same) }, mid = edge(a, c); part(of, [a, b, c], [sides[0].e, sides[1].e, mid]); part(of, [a, c, d], [mid, sides[2].e, sides[3].e]);
  }
  // Where a corner is along a rim
  const place = (of, x, y, v) => { const s = x.v === 0 && y.v === 0 ? 0 : x.u === 1 && y.u === 1 ? 1 : x.v === 1 && y.v === 1 ? 2 : 3, t = s % 2 ? v.v : v.u; return of.sides[s] ? t : 1 - t; };
  while (heap.length) {
    const t = pop(heap); if (t.gone) continue; if (t.rank <= tolerance) break;
    // The edge that bends most. The longest one instead when the bend is in the middle, and always when the triangle is getting thin, so that none ends as a needle.
    let best = null, value = -1; const { v } = t, width = (k) => { const a = v[k], b = v[(k + 1) % 3]; return Math.max(Math.abs(a.u - b.u), Math.abs(a.v - b.v)); }, may = [0, 1, 2].filter((k) => width(k) > least && !(t.e[k].along && t.e[k].along.every((q) => alike(q, t.e[k].along[0]))));
    const long = Math.max(width(0), width(1), width(2)), full = Math.abs((v[1].u - v[0].u) * (v[2].v - v[0].v) - (v[2].u - v[0].u) * (v[1].v - v[0].v)) > long * long * .1;
    if (full) for (const k of may) { const b = bend(t.e[k], t); if (width(k) >= long / 6 && b > t.err * .3 && b > value) { value = b; best = t.e[k]; } }
    if (!best) for (const k of may) { const l = full ? dist(v[k].p, v[(k + 1) % 3].p) : width(k); if (l > value) { value = l; best = t.e[k]; } }
    if (!best) { left = Math.max(left, t.rank); continue; }
    if (total + best.ts.length > budget) { limited = true; left = Math.max(left, t.rank); if (total >= budget) break; continue; }
    halve(best);
  }
  function halve(e) {
    const m = (e.from + e.till) / 2, at = e.along ? cubic(e.along, m) : null; let one, two, shared = null;
    if (e.along) { one = edge(null, null, e.along, e.from, m); two = edge(null, null, e.along, m, e.till); }
    for (const t of e.ts) {
      const k = t.e.indexOf(e), a = t.v[k], b = t.v[(k + 1) % 3], c = t.v[(k + 2) % 3], after = t.e[(k + 1) % 3], last = t.e[(k + 2) % 3]; let x = shared;
      if (!x) { const u = (a.u + b.u) / 2, v = (a.v + b.v) / 2; x = { u, v, p: at || patchPoint(t.of.p, u, v), i: -1 }; if (!e.along) { shared = x; one = edge(e.a, x); two = edge(x, e.b); } }
      const first = e.along ? place(t.of, a, b, a) < place(t.of, a, b, b) : a === e.a, [ax, xb] = first ? [one, two] : [two, one], cut = edge(x, c);
      t.gone = true; total--; for (const o of [after, last]) o.ts.splice(o.ts.indexOf(t), 1);
      part(t.of, [a, x, c], [ax, cut, last]); part(t.of, [x, b, c], [xb, after, cut]);
    }
  }
  // Triangles that end in a point twice, as at the pole of a ball, are left out
  const pos = [], nor = [], uv = [], idx = [], groups = [], own = list.map(() => []); for (const t of all) if (!t.gone) own[t.of.k].push(t);
  own.forEach((ts, k) => {
    const start = idx.length, { mat } = list[k];
    for (const { v } of ts) { if (alike(v[0].p, v[1].p) || alike(v[1].p, v[2].p) || alike(v[2].p, v[0].p)) continue; for (const q of v) { if (q.i < 0) { q.i = pos.length / 3; pos.push(...q.p); nor.push(...patchNormal(list[k], q.u, q.v)); uv.push(q.u, q.v); } idx.push(q.i); } }
    if (idx.length === start) return; const last = groups.at(-1); if (last && last.mat === mat) last.count += idx.length - start; else groups.push({ start, count: idx.length - start, mat });
  });
  return { pos: Float32Array.from(pos), nor: Float32Array.from(nor), uv: Float32Array.from(uv), idx: Uint32Array.from(idx), groups, tolerance: limited ? Math.max(tolerance, left) : tolerance, limited };
}
// A heap with the largest rank on top; of equals the older one comes first
const above = (a, b) => a.rank > b.rank || (a.rank === b.rank && a.n < b.n);
function push(h, t) { let i = h.length; h.push(t); while (i) { const j = (i - 1) >> 1; if (!above(t, h[j])) break; h[i] = h[j]; i = j; } h[i] = t; }
function pop(h) { const top = h[0], t = h.pop(); if (h.length) { let i = 0; for (;;) { let j = i * 2 + 1; if (j >= h.length) break; if (j + 1 < h.length && above(h[j + 1], h[j])) j++; if (!above(h[j], t)) break; h[i] = h[j]; i = j; } h[i] = t; } return top; }
