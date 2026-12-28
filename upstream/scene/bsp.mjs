// Solids that are joined and cut by dividing space with planes (binary space partitioning), and a flat cut through any mesh.
// solid = {polys: [{v: [{p, n, uv}], mat, plane: {n, d}}], size, mesh?}; mesh is there when it is already worked out. A plane holds the points where n * p = d; its front is where n points.
import { sub, mul, dot, cross, len, norm, lerp } from './math.mjs';
import { topology, validate, weld, volume, materials, triangulate, winding, mesh } from './mesh.mjs';

export const LIMITS = { triangles: 20000, polygons: 100000, depth: 20000, tests: 60000000 };
// Parts of the largest number in the solid: closer than this to a plane counts as on it, and closer than twice this to another point as the same point
export const TOLERANCE = 1e-6;

const largest = (polys) => { let r = 0; for (const p of polys) for (const { p: q } of p.v) r = Math.max(r, Math.abs(q[0]), Math.abs(q[1]), Math.abs(q[2])); return r; };
const between = (a, b, t) => ({ p: lerp(a.p, b.p, t), n: norm(lerp(a.n, b.n, t)), uv: [a.uv[0] + (b.uv[0] - a.uv[0]) * t, a.uv[1] + (b.uv[1] - a.uv[1]) * t] });
const less = (a, b) => { for (let k = 0; k < 3; k++) if (a.p[k] !== b.p[k]) return a.p[k] < b.p[k]; return true; };
const flip = (q) => ({ v: [...q.v].reverse().map((a) => ({ ...a, n: mul(a.n, -1) })), mat: q.mat, parted: q.parted, plane: { n: mul(q.plane.n, -1), d: -q.plane.d } });

function polygons(m, part = null) {
  const mats = materials(m), polys = [], at = (i) => ({ p: [m.pos[i * 3], m.pos[i * 3 + 1], m.pos[i * 3 + 2]], n: [m.nor[i * 3], m.nor[i * 3 + 1], m.nor[i * 3 + 2]], uv: [m.uv[i * 2], m.uv[i * 2 + 1]] });
  for (let t = 0; t < m.idx.length / 3; t++) {
    const v = [at(m.idx[t * 3]), at(m.idx[t * 3 + 1]), at(m.idx[t * 3 + 2])], e = sub(v[1].p, v[0].p), f = sub(v[2].p, v[0].p), c = cross(e, f), long = Math.max(len(e), len(f), len(sub(v[2].p, v[1].p)));
    if (!(len(c) > long * long * 1e-9)) continue; const n = norm(c); polys.push({ v, mat: mats[t], plane: { n, d: dot(n, v[0].p) }, part: part ? part[t] : 0 });
  }
  return polys;
}
/** A closed mesh as a solid. Open, broken, inside-out or too large meshes are refused with a sentence. */
export function fromMesh(m, { triangles = LIMITS.triangles } = {}) {
  const v = validate(m); if (!v.ok) throw new Error('This shape cannot be cut: ' + v.errors[0]);
  if (!m.idx.length) throw new Error('This shape has no faces.');
  if (m.idx.length / 3 > triangles) throw new Error(`This shape has more than ${triangles} triangles. Use a simpler one.`);
  const t = topology(m);
  if (t.boundary.length) throw new Error(`This shape is open: ${t.boundary.length} edges have only one face. Repair it first.`);
  if (!t.watertight) throw new Error('Some faces of this shape point the wrong way. Repair it first.');
  if (!(volume(m) > 0)) throw new Error('This shape is inside out or has no volume. Repair it first.');
  const polys = polygons(m, t.partOf), size = largest(polys), parts = new Map(); if (crosses(polys, size)) throw new Error('This shape runs through itself. Bend it less or make it thinner.');
  for (const q of polys) (parts.get(q.part) ?? parts.set(q.part, []).get(q.part)).push(q);
  return parts.size > 1 ? sorted([...parts.values()], size) : { polys, size };
}
// Separate parts of one mesh: hollows stay with the part around them, and parts that may overlap are joined first
function sorted(parts, size) {
  const eps = size * TOLERANCE, list = parts.map((polys) => ({ polys, box: around(polys, eps * 4), vol: polys.reduce((s, { v }) => s + dot(v[0].p, cross(v[1].p, v[2].p)), 0) })), full = list.filter((x) => x.vol > 0).sort((a, b) => a.vol - b.vol);
  const covers = (x, y) => [0, 1, 2].every((k) => x.box.lo[k] <= y.box.lo[k] && x.box.hi[k] >= y.box.hi[k]), touch = (x, y) => [0, 1, 2].every((k) => x.box.lo[k] <= y.box.hi[k] && x.box.hi[k] >= y.box.lo[k]);
  for (const x of full) x.all = x.polys;
  for (const h of list) if (h.vol <= 0) { const home = full.find((x) => covers(x, h) && holds(x.polys, h.polys[0].v[0].p)); if (!home) throw new Error('A part of this shape is inside out. Repair it first.'); home.all = [...home.all, ...h.polys]; }
  // Groups of parts whose boxes meet; the others are simply put side by side
  const out = []; let left = full;
  while (left.length) { const group = [left[0]]; left = left.slice(1); for (let i = 0; i < group.length; i++) { const near = left.filter((x) => touch(x, group[i])); left = left.filter((x) => !near.includes(x)); group.push(...near); } let s = { polys: group[0].all, size }; for (const x of group.slice(1)) s = union(s, { polys: x.all, size }); out.push(...s.polys); }
  return { polys: out, size };
}
// Whether an edge goes clearly through a face of the same part that it does not belong to
function crosses(polys, size) {
  const n = polys.length, T = new Float64Array(n * 9), lo = new Float64Array(n * 3), hi = new Float64Array(n * 3), to = weld(Float64Array.from(polys.flatMap((q) => q.v.flatMap((a) => a.p)))), far = size * 1e-5, order = Uint32Array.from(polys, (_, i) => i);
  polys.forEach(({ v }, i) => { for (let k = 0; k < 3; k++) { const a = v[0].p[k], b = v[1].p[k], c = v[2].p[k]; T[i * 9 + k] = a; T[i * 9 + 3 + k] = b; T[i * 9 + 6 + k] = c; lo[i * 3 + k] = Math.min(a, b, c); hi[i * 3 + k] = Math.max(a, b, c); } });
  // An edge of i against the face j
  const through = (i, j) => {
    const { n: [x, y, z], d } = polys[j].plane, b = i * 9, s = [0, 3, 6].map((k) => x * T[b + k] + y * T[b + k + 1] + z * T[b + k + 2] - d); if ((s[0] > -far && s[1] > -far && s[2] > -far) || (s[0] < far && s[1] < far && s[2] < far)) return false;
    for (let e = 0; e < 3; e++) {
      const f = (e + 1) % 3, u = s[e], w = s[f]; if (Math.min(u, w) > -far || Math.max(u, w) < far) continue; const t = u / (u - w), p = [0, 1, 2].map((k) => T[b + e * 3 + k] + (T[b + f * 3 + k] - T[b + e * 3 + k]) * t); let inside = true;
      for (let k = 0; k < 3 && inside; k++) { const g = polys[j].v[k].p, h = sub(polys[j].v[(k + 1) % 3].p, g); if (dot(cross(h, sub(p, g)), [x, y, z]) < far * len(h)) inside = false; } if (inside) return true;
    }
    return false;
  };
  const pair = (i, j) => { if (polys[i].part !== polys[j].part) return false; for (let k = 0; k < 3; k++) if (lo[i * 3 + k] > hi[j * 3 + k] || lo[j * 3 + k] > hi[i * 3 + k]) return false; for (let a = 0; a < 3; a++) for (let b = 0; b < 3; b++) if (to[i * 3 + a] === to[j * 3 + b]) return false; return through(i, j) || through(j, i); };
  // Boxes in boxes, then every pair of them that meets
  const make = (from, till) => {
    const b = { from, till, lo: [Infinity, Infinity, Infinity], hi: [-Infinity, -Infinity, -Infinity], kids: null }; for (let i = from; i < till; i++) for (let k = 0; k < 3; k++) { b.lo[k] = Math.min(b.lo[k], lo[order[i] * 3 + k]); b.hi[k] = Math.max(b.hi[k], hi[order[i] * 3 + k]); }
    if (till - from > 6) { const s = sub(b.hi, b.lo), k = s.indexOf(Math.max(...s)); order.subarray(from, till).sort((x, y) => lo[x * 3 + k] + hi[x * 3 + k] - lo[y * 3 + k] - hi[y * 3 + k] || x - y); const half = (from + till) >> 1; b.kids = [make(from, half), make(half, till)]; } return b;
  };
  const work = n ? [[make(0, n), null]] : [];
  while (work.length) {
    const [a, b] = work.pop();
    if (!b) { if (a.kids) work.push([a.kids[0], null], [a.kids[1], null], a.kids); else for (let i = a.from; i < a.till; i++) for (let j = i + 1; j < a.till; j++) if (pair(order[i], order[j])) return true; continue; }
    if (a.lo[0] > b.hi[0] || b.lo[0] > a.hi[0] || a.lo[1] > b.hi[1] || b.lo[1] > a.hi[1] || a.lo[2] > b.hi[2] || b.lo[2] > a.hi[2]) continue;
    if (a.kids && (!b.kids || a.till - a.from >= b.till - b.from)) work.push([a.kids[0], b], [a.kids[1], b]); else if (b.kids) work.push([a, b.kids[0]], [a, b.kids[1]]); else for (let i = a.from; i < a.till; i++) for (let j = b.from; j < b.till; j++) if (pair(order[i], order[j])) return true;
  }
  return false;
}
const solid = (x) => x && x.polys ? x : fromMesh(x);

// Cuts one polygon with a plane: {front, back, on}. Points on the plane belong to both parts.
function cut(q, plane, eps) {
  const n = q.v.length, [x, y, z] = plane.n; let up = false, down = false;
  for (let i = 0; i < n; i++) { const p = q.v[i].p, h = x * p[0] + y * p[1] + z * p[2] - plane.d; if (h > eps) up = true; else if (h < -eps) down = true; }
  if (!up && !down) return { on: q }; if (!down) return { front: q }; if (!up) return { back: q };
  const f = [], b = [], s = q.v.map(({ p }) => x * p[0] + y * p[1] + z * p[2] - plane.d), side = s.map((h) => h > eps ? 1 : h < -eps ? -1 : 0);
  for (let i = 0; i < n; i++) {
    const j = (i + 1) % n, c = q.v[i], e = q.v[j]; if (side[i] >= 0) f.push(c); if (side[i] <= 0) b.push(c);
    // Always from the same end, so that the neighbour across this edge gets the very same point
    if (side[i] * side[j] < 0) { const m = less(c, e) ? between(c, e, s[i] / (s[i] - s[j])) : between(e, c, s[j] / (s[j] - s[i])); f.push(m); b.push(m); }
  }
  return { front: f.length > 2 ? { ...q, v: f, parted: true } : null, back: b.length > 2 ? { ...q, v: b, parted: true } : null, crossed: true };
}

/** The tree of a list of polygons: {plane, on, front, back} with null where nothing is left. stats counts nodes, depth and cuts. */
export function build(polys, { eps, polygons = LIMITS.polygons, depth = LIMITS.depth, stats = {} } = {}) {
  eps ??= largest(polys) * TOLERANCE; Object.assign(stats, { nodes: 0, depth: 0, cuts: 0 });
  const top = { root: null }, work = [[polys, top, 'root', 1]]; let total = polys.length;
  while (work.length) {
    const [list, parent, key, deep] = work.pop(); if (!list.length) continue;
    if (deep > depth) throw new Error('This shape is too complex to cut: the tree is too deep.');
    // Of a few candidates the one that cuts little and divides evenly
    let best = 0, cost = Infinity; const step = Math.max(1, Math.floor(list.length / 8)), look = Math.max(1, Math.floor(list.length / 200));
    for (let i = 0; i < list.length && list.length > 2; i += step) {
      const { n, d } = list[i].plane; let up = 0, down = 0, both = 0;
      for (let k = 0; k < list.length; k += look) { let a = false, b = false; for (const { p } of list[k].v) { const s = n[0] * p[0] + n[1] * p[1] + n[2] * p[2] - d; if (s > eps) a = true; else if (s < -eps) b = true; } if (a && b) both++; else if (a) up++; else if (b) down++; }
      const c = both * 4 + Math.abs(up - down); if (c < cost) { cost = c; best = i; }
    }
    const node = { plane: list[best].plane, on: [], front: null, back: null }, f = [], b = [];
    list.forEach((q, i) => { if (i === best) { node.on.push(q); return; } const c = cut(q, node.plane, eps); if (c.on) node.on.push(q); if (c.front) f.push(c.front); if (c.back) b.push(c.back); if (c.crossed) { stats.cuts++; total++; } });
    if (total > polygons) throw new Error(`This cut would need more than ${polygons} faces. Use simpler shapes.`);
    parent[key] = node; stats.nodes++; stats.depth = Math.max(stats.depth, deep); work.push([f, node, 'front', deep + 1], [b, node, 'back', deep + 1]);
  }
  return top.root;
}

const OUT = 0, IN = 1, SAME = 2, OPPOSITE = 3;
// Parts of a polygon with what lies above it and below it: solid (true) or empty (false)
function sort(q, node, eps, count, tell, empty = false, deep = 0) {
  if (deep > 2000) throw new Error('This shape is too complex to cut: too many nested cuts.');
  while (node) {
    if (++count.tests > LIMITS.tests) throw new Error('This cut takes too long. Use simpler shapes.');
    const c = cut(q, node.plane, eps);
    if (c.on) {
      // On a face plane: the front tree knows one side, the back tree the other
      const same = dot(q.plane.n, node.plane.n) > 0;
      sort(q, node.front, eps, count, (r, above, below) => sort(r, node.back, eps, count, (s, up, down) => same ? tell(s, above, down) : tell(s, up, below), true, deep + 1), false, deep + 1);
      return;
    }
    if (c.front && c.back) { if (++count.parts > LIMITS.polygons) throw new Error(`This cut would need more than ${LIMITS.polygons} faces. Use simpler shapes.`); sort(c.front, node.front, eps, count, tell, false, deep + 1); q = c.back; node = node.back; empty = true; continue; }
    if (c.front) { q = c.front; node = node.front; empty = false; } else if (c.back) { q = c.back; node = node.back; empty = true; } else return;
  }
  // The end of the tree: empty in front of the last plane, solid behind it
  tell(q, empty, empty);
}
// The box around polygons, a little wider
function around(polys, more) { const lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity]; for (const q of polys) for (const { p } of q.v) for (let k = 0; k < 3; k++) { if (p[k] < lo[k]) lo[k] = p[k]; if (p[k] > hi[k]) hi[k] = p[k]; } return { lo: lo.map((x) => x - more), hi: hi.map((x) => x + more) }; }
function apart({ v }, { lo, hi }) { for (let k = 0; k < 3; k++) { let under = true, over = true; for (const { p } of v) { if (p[k] >= lo[k]) under = false; if (p[k] <= hi[k]) over = false; } if (under || over) return true; } return false; }
// The parts of polygons inside a box. A tree of these is right everywhere in the box, and much smaller.
function within(polys, box, eps) {
  let list = polys.filter((q) => !apart(q, box));
  for (let k = 0; k < 3; k++) for (const s of [1, -1]) { const n = [0, 0, 0]; n[k] = s; const plane = { n, d: s > 0 ? box.lo[k] : -box.hi[k] }; list = list.map((q) => q.v.every(({ p }) => s * p[k] >= plane.d) ? q : cut(q, plane, eps).front).filter(Boolean); }
  return list;
}
// Whether a place away from the surface is inside: the faces around it fill its whole view
const holds = (polys, o) => winding(o, polys.flatMap(({ v }) => v.slice(2).map((c, i) => [v[0].p, v[i + 1].p, c.p]))) > .5;
function pieces(from, other, eps, count, keep, turn = false) {
  const reach = around(other.polys, eps * 4), near = from.polys.filter((q) => !apart(q, reach)), out = []; let tree = null, all = false;
  if (near.length) { const box = around(near, eps * 8), part = within(other.polys, box, eps); if (part.length) tree = build(part, { eps }); else all = holds(other.polys, mul([box.lo[0] + box.hi[0], box.lo[1] + box.hi[1], box.lo[2] + box.hi[2]], .5)); }
  const close = new Set(near);
  for (const q of from.polys) {
    let parts = [];
    if (!close.has(q)) parts = [[q, OUT]]; else if (!tree) parts = [[q, all ? IN : OUT]];
    else sort(q, tree, eps, count, (r, above, below) => parts.push([r, above === below ? (above ? IN : OUT) : above ? OPPOSITE : SAME]));
    // A face that is kept as a whole stays in one piece
    const want = parts.filter(([, k]) => keep.includes(k)), list = want.length === parts.length && parts.length ? [q] : want.map(([r]) => r);
    for (const r of list) out.push(turn ? flip(r) : r);
  }
  return out;
}
// The polygons are only made when something asks for them
function finished(m, size) { let polys = null; return { get polys() { return polys ??= polygons(m); }, size, mesh: m }; }
function combine(a, b, keepA, keepB, turn) {
  a = solid(a); b = solid(b); const size = Math.max(a.size, b.size);
  if (!a.polys.length || !b.polys.length) { const take = (s, keep) => keep.includes(OUT) ? s.polys : []; return { polys: [...take(a, keepA), ...take(b, keepB)], size }; }
  // Nearly parallel faces can fall between two tolerances. Then it helps to look a little closer or wider, and at last to move the second shape by a hair.
  let bad = 0;
  for (const [wide, by] of [[1, 0], [.2, 0], [5, 0], [1, 1], [1, -3]]) {
    const eps = size * TOLERANCE * wide, c = by ? shifted(b, [by * eps * 3, by * eps * 5, by * eps * 4]) : b, count = { tests: 0, parts: 0 }, polys = [...pieces(a, c, eps, count, keepA), ...pieces(c, a, eps, count, keepB, turn)], x = around(a.polys, eps * 20), y = around(c.polys, eps * 20);
    // New points only come up where both shapes are
    const r = closed(polys, size, { lo: x.lo.map((v, k) => Math.max(v, y.lo[k])), hi: x.hi.map((v, k) => Math.min(v, y.hi[k])) }); if (r.mesh) return finished(r.mesh, size); bad ||= r.bad;
  }
  throw new Error(MISFIT(bad));
}
const MISFIT = (n) => `The cut left ${n} edges that do not fit together. Move one shape a little and try again.`;
const shifted = (s, by) => ({ size: s.size, polys: s.polys.map((q) => ({ ...q, v: q.v.map((a) => ({ ...a, p: [a.p[0] + by[0], a.p[1] + by[1], a.p[2] + by[2]] })), plane: { n: q.plane.n, d: q.plane.d + dot(q.plane.n, by) } })) });
/** Meshes or solids go in, a solid comes out. Where two faces lie on each other, one is kept. */
export const union = (a, b) => combine(a, b, [OUT, SAME], [OUT], false);
export const subtract = (a, b) => combine(a, b, [OUT, OPPOSITE], [IN], true);
export const intersect = (a, b) => combine(a, b, [IN, SAME], [IN], false);

/** A solid as a mesh without gaps: near points become one, and an edge gets every point that lies on it. Refuses to give a mesh that is not closed, unless open is true. */
export function toMesh(s, { open = false } = {}) {
  if (s.mesh) return s.mesh; const polys = Array.isArray(s) ? s : s.polys, size = Array.isArray(s) ? largest(polys) : s.size;
  if (!polys.length) return mesh(); return open ? stitch(polys, size * TOLERANCE * 2, null, true).mesh : sure(closed(polys, size, null));
}
function sure(r) { if (!r.mesh) throw new Error(MISFIT(r.bad)); return r.mesh; }
// {mesh}, or {bad} when no tolerance makes the edges fit
function closed(polys, size, zone) {
  if (!polys.length) return { mesh: mesh() }; let bad = 0;
  for (const [wide, where] of [...(zone ? [[2, zone]] : []), [2, null], [4, null], [8, null], [1, null]]) { const r = stitch(polys, size * TOLERANCE * wide, where); if (!r.bad) return r; bad ||= r.bad; }
  return { bad };
}
// {mesh, bad}: bad counts edges that are not used as often one way as the other. With a zone, points on edges are only looked for there.
function stitch(polys, tol, zone, open = false) {
  const all = []; for (const q of polys) for (const a of q.v) all.push(a);
  const flat = new Float64Array(all.length * 3); all.forEach(({ p }, i) => { flat[i * 3] = p[0]; flat[i * 3 + 1] = p[1]; flat[i * 3 + 2] = p[2]; });
  const to = weld(flat, tol), P = (i) => [flat[i * 3], flat[i * 3 + 1], flat[i * 3 + 2]], own = [...new Set(to)];
  // Points in boxes of space, to find those on an edge
  const lo = [0, 1, 2].map((k) => own.reduce((x, i) => Math.min(x, flat[i * 3 + k]), Infinity)), hi = [0, 1, 2].map((k) => own.reduce((x, i) => Math.max(x, flat[i * 3 + k]), -Infinity));
  const n = Math.min(64, Math.max(1, Math.ceil(Math.cbrt(own.length)))), cell = Math.max(hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]) / n || 1, box = (x, k) => Math.min(n, Math.max(0, Math.floor((x - lo[k]) / cell))), grid = new Map();
  for (const i of own) { const k = (box(flat[i * 3], 0) * 65 + box(flat[i * 3 + 1], 1)) * 65 + box(flat[i * 3 + 2], 2); (grid.get(k) ?? grid.set(k, []).get(k)).push(i); }
  const known = new Map(), none = [], beyond = (a, b) => { for (let k = 0; k < 3; k++) { const x = flat[a * 3 + k], y = flat[b * 3 + k]; if ((x < zone.lo[k] && y < zone.lo[k]) || (x > zone.hi[k] && y > zone.hi[k])) return true; } return false; };
  const on = (a, b) => {
    if (zone && beyond(a, b)) return none;
    const key = Math.min(a, b) * 4294967296 + Math.max(a, b); let r = known.get(key);
    if (!r) {
      const [i, j] = a < b ? [a, b] : [b, a], p = P(i), q = P(j), d = sub(q, p), l = len(d), u = mul(d, 1 / l); r = [];
      const from = [0, 1, 2].map((k) => box(Math.min(p[k], q[k]) - tol, k)), till = [0, 1, 2].map((k) => box(Math.max(p[k], q[k]) + tol, k)), reach = tol + cell * .87;
      for (let x = from[0]; x <= till[0]; x++) for (let y = from[1]; y <= till[1]; y++) for (let z = from[2]; z <= till[2]; z++) {
        const list = grid.get((x * 65 + y) * 65 + z); if (!list) continue;
        const w = sub([lo[0] + (x + .5) * cell, lo[1] + (y + .5) * cell, lo[2] + (z + .5) * cell], p); if (len(cross(u, w)) > reach) continue;
        for (const k of list) { if (k === i || k === j) continue; const e = sub(P(k), p), t = dot(e, u); if (t > 0 && t < l && len(cross(u, e)) <= tol) r.push([t, k]); }
      }
      r = r.sort((x, y) => x[0] - y[0]).map(([t, k]) => [t / l, k]); known.set(key, r);
    }
    return a < b ? r : r.map(([t, k]) => [1 - t, k]).reverse();
  };
  // Triangles as places i with what their corners carry v
  const tris = [], fresh = new Set(); let at = 0;
  for (const q of polys) {
    const l = q.v.length, ids = q.v.map((_, i) => to[at + i]), ring = []; at += l;
    for (let i = 0; i < l; i++) { const j = (i + 1) % l; if (ids[i] === ids[j]) continue; ring.push([ids[i], q.v[i]]); for (const [t, k] of on(ids[i], ids[j])) ring.push([k, between(q.v[i], q.v[j], t)]); }
    // A side that runs out and straight back again is nothing
    for (let i = 0; ring.length > 2 && i < ring.length;) { const l = ring.length; if (ring[(i + l - 1) % l][0] === ring[(i + 1) % l][0]) { const j = (i + 1) % l; ring.splice(Math.max(i, j), 1); ring.splice(Math.min(i, j), 1); i = 0; } else i++; }
    if (ring.length < 3) continue; if (q.parted || ring.length > l) for (const [i] of ring) fresh.add(i);
    for (const t of ring.length === 3 ? ONE : triangulate(ring.map(([i]) => P(i)), q.plane.n) || fan(ring.length)) { const i = t.map((k) => ring[k][0]); if (i[0] !== i[1] && i[1] !== i[2] && i[2] !== i[0]) tris.push({ i, v: t.map((k) => ring[k][1]), mat: q.mat }); }
  }
  const n3 = all.length; let list = level(cancel(tris, n3), P, n3, tol / 2); const sums = new Map(); let bad = 0;
  if (!open) { for (const { i } of list) for (let k = 0; k < 3; k++) { const a = i[k], b = i[(k + 1) % 3], key = a < b ? a * n3 + b : b * n3 + a; sums.set(key, (sums.get(key) || 0) + (a < b ? 1 : -1)); } for (const x of sums.values()) if (x) bad++; if (bad) return { bad }; list = simpler(list, fresh, P, tol / 4); }
  const pos = [], nor = [], uv = [], made = new Map(), byMat = new Map(), idx = [], groups = [];
  const vertex = (i, { n, uv: w }, mat) => {
    let same = made.get(i); if (!same) made.set(i, same = []);
    for (const s of same) if (s.mat === mat && Math.abs(s.n[0] - n[0]) < 1e-3 && Math.abs(s.n[1] - n[1]) < 1e-3 && Math.abs(s.n[2] - n[2]) < 1e-3 && Math.abs(s.w[0] - w[0]) < 1e-5 && Math.abs(s.w[1] - w[1]) < 1e-5) return s.k;
    const k = pos.length / 3; same.push({ n, w, mat, k }); pos.push(flat[i * 3], flat[i * 3 + 1], flat[i * 3 + 2]); nor.push(n[0], n[1], n[2]); uv.push(w[0], w[1]); return k;
  };
  for (const { i, v, mat } of list) { let l = byMat.get(mat); if (!l) byMat.set(mat, l = []); l.push(vertex(i[0], v[0], mat), vertex(i[1], v[1], mat), vertex(i[2], v[2], mat)); }
  for (const [mat, l] of byMat) { groups.push({ start: idx.length, count: l.length, mat }); for (const i of l) idx.push(i); }
  return { mesh: { pos: Float32Array.from(pos), nor: Float32Array.from(nor), uv: Float32Array.from(uv), idx: Uint32Array.from(idx), groups }, bad };
}
const ONE = [[0, 1, 2]], fan = (n) => Array.from({ length: n - 2 }, (_, i) => [0, i + 1, i + 2]);
// Two triangles with the same corners that face each other enclose nothing. Both go.
function cancel(tris, n) {
  const seen = new Map(), gone = new Set();
  for (const t of tris) {
    const [a, b, c] = t.i, low = Math.min(a, b, c), high = Math.max(a, b, c), mid = a + b + c - low - high, key = low * n + mid, odd = t.i[(t.i.indexOf(low) + 1) % 3] === mid ? 1 : -1; let list = seen.get(key); if (!list) seen.set(key, list = []);
    const k = list.findIndex((x) => x.odd === -odd && x.high === high); if (k >= 0) { gone.add(t); gone.add(list[k].t); list.splice(k, 1); } else list.push({ t, odd, high });
  }
  return gone.size ? tris.filter((t) => !gone.has(t)) : tris;
}
// A triangle without height has its middle point on its long side. It goes, and the face across that side is parted at the point, so everything still fits.
function level(tris, P, n, least) {
  // The place of the middle point, or -1
  const thin = ({ i }) => { const p = i.map(P), s = [0, 1, 2].map((k) => len(sub(p[(k + 1) % 3], p[k]))), k = s.indexOf(Math.max(...s)); return len(cross(sub(p[1], p[0]), sub(p[2], p[0]))) > s[k] * least ? -1 : (k + 2) % 3; };
  let work = tris.filter((t) => thin(t) >= 0); if (!work.length) return tris;
  const way = new Map(), all = new Set(tris), put = (t) => { for (let k = 0; k < 3; k++) { const key = t.i[k] * n + t.i[(k + 1) % 3]; let l = way.get(key); if (!l) way.set(key, l = []); l.push(t); } }, take = (t) => { all.delete(t); for (let k = 0; k < 3; k++) { const l = way.get(t.i[k] * n + t.i[(k + 1) % 3]); l.splice(l.indexOf(t), 1); } };
  const up = (i) => cross(sub(P(i[1]), P(i[0])), sub(P(i[2]), P(i[0]))), size = (i) => len(up(i)) / Math.max(len(sub(P(i[1]), P(i[0]))), len(sub(P(i[2]), P(i[1]))), len(sub(P(i[0]), P(i[2])))); tris.forEach(put);
  for (let round = 0; round < 12 && work.length; round++) {
    const later = [];
    for (const t of work) {
      if (!all.has(t)) continue; const k = thin(t); if (k < 0) continue; const m = t.i[k], b = t.i[(k + 1) % 3], a = t.i[(k + 2) % 3], over = way.get(a * n + b);
      if (over?.length !== 1 || way.get(b * n + a).length !== 1) continue; const f = over[0], j = f.i.indexOf(a), c = f.i[(j + 2) % 3]; if (c === m || way.get(m * n + c)?.length || way.get(c * n + m)?.length) continue;
      const [x, y, z] = [f.v[j], f.v[(j + 1) % 3], f.v[(j + 2) % 3]], s = len(sub(P(m), P(a))), e = between(x, y, s / (s + len(sub(P(b), P(m))) || 1)), one = { i: [a, m, c], v: [x, e, z], mat: f.mat }, two = { i: [m, b, c], v: [e, y, z], mat: f.mat }, old = up(f.i);
      // Never turns a face over that had a height
      if (size(f.i) > least && [one, two].some((q) => dot(up(q.i), old) < 0)) continue;
      take(t); take(f); for (const q of [one, two]) { put(q); all.add(q); if (thin(q) >= 0) later.push(q); }
    }
    work = later;
  }
  return [...all];
}

// Cutting leaves flat sides in slivers, and the next cut would part those again. Points inside a flat side, and points on a straight edge between two, are taken out and the gap is filled with as few triangles as it needs.
// Only points of faces that were just parted are looked at. Material, normals and picture places must run on evenly, or the point stays.
function simpler(tris, fresh, P, tol) {
  if (!fresh.size) return tris;
  const at = new Map(), put = (t) => { for (const i of t.i) { const l = at.get(i); if (l) l.push(t); else at.set(i, [t]); } }, take = (t) => { for (const i of t.i) { const l = at.get(i); l[l.indexOf(t)] = l.at(-1); l.pop(); } }, all = new Set(tris); tris.forEach(put);
  const carry = (a) => [a.n[0], a.n[1], a.n[2], a.uv[0], a.uv[1]], near = [5e-3, 5e-3, 5e-3, 1e-4, 1e-4];
  // Tells of a triangle whether it lies in the plane of a large one and carries on what that one shows
  const like = (t) => {
    const [a, b, c] = t.i.map(P), e = sub(b, a), f = sub(c, a), n = cross(e, f), d = dot(n, n), u = mul(n, 1 / Math.sqrt(d)), [x, y, z] = t.v.map(carry);
    return { n: u, fits: (o) => o.mat === t.mat && o.i.every((i, k) => { const q = sub(P(i), a); if (Math.abs(dot(u, q)) > tol) return false; const v = dot(cross(q, f), n) / d, w = dot(cross(e, q), n) / d, s = carry(o.v[k]), r = x.map((g, j) => g + (y[j] - g) * v + (z[j] - g) * w), l = Math.hypot(r[0], r[1], r[2]) || 1; return s.every((g, j) => Math.abs(r[j] / (j < 3 ? l : 1) - g) <= near[j]); }) };
  };
  const room = ({ i }) => { const [a, b, c] = i.map(P); return len(cross(sub(b, a), sub(c, a))); }, tall = (i) => { const [a, b, c] = i.map(P); return len(cross(sub(b, a), sub(c, a))) / Math.max(len(sub(b, a)), len(sub(c, b)), len(sub(a, c))); };
  let work = [...fresh]; const waiting = new Set(work);
  while (work.length) {
    const m = work.pop(); waiting.delete(m); const own = at.get(m); if (!own || own.length < 3 || own.length > 200) continue;
    // Once around the point: next goes from each neighbour to the one after it
    const next = new Map(); let good = true; for (const t of own) { const k = t.i.indexOf(m), a = t.i[(k + 1) % 3]; if (next.has(a)) good = false; next.set(a, [t.i[(k + 2) % 3], t]); } if (!good) continue;
    const ring = [], start = next.keys().next().value; for (let a = start; next.has(a) && ring.length < next.size;) { const [b, t] = next.get(a); ring.push([a, t]); a = b; if (b === start) break; } if (ring.length !== own.length || next.get(ring.at(-1)[0])[0] !== start) continue;
    const by = [...own].map((t) => [t, room(t)]).sort((a, b) => b[1] - a[1]).map(([t]) => t), first = like(by[0]), others = by.filter((t) => !first.fits(t)), second = others.length ? like(others[0]) : null; if (second && !others.every(second.fits)) continue;
    let sides;
    if (!second) sides = [{ ring, n: first.n }]; else {
      const far = new Set(others), l = ring.length, turns = ring.map((_, i) => i).filter((i) => far.has(ring[i][1]) !== far.has(ring[(i + l - 1) % l][1])); if (turns.length !== 2) continue;
      const [i, j] = turns, u = sub(P(ring[i][0]), P(m)), w = sub(P(ring[j][0]), P(m)), long = len(sub(u, w)); if (dot(u, w) >= 0 || len(cross(u, w)) > tol * long) continue;
      sides = [ring.slice(i, j), [...ring.slice(j), ...ring.slice(0, i)]].map((r, k) => ({ ring: r, end: ring[k ? i : j][0], n: (far.has(r[0][1]) ? second : first).n }));
    }
    const made = []; let fine = true;
    for (const { ring: r, end, n } of sides) {
      const ids = r.map(([a]) => a), show = r.map(([a, t]) => t.v[t.i.indexOf(a)]); if (end !== undefined) { ids.push(end); const t = r.at(-1)[1]; show.push(t.v[t.i.indexOf(end)]); }
      const cutUp = triangulate(ids.map(P), n); if (!cutUp) { fine = false; break; }
      for (const t of cutUp) { const i = t.map((k) => ids[k]); if (tall(i) <= tol * 4) fine = false; made.push({ i, v: t.map((k) => show[k]), mat: r[0][1].mat }); }
    }
    if (!fine) continue;
    // An edge that is new here must not be there already somewhere else
    const place = new Map(ring.map(([a], k) => [a, k])), beside = (a, b) => { const d = Math.abs(place.get(a) - place.get(b)); return d === 1 || d === ring.length - 1; };
    if (made.some(({ i }) => i.some((a, k) => { const b = i[(k + 1) % 3]; return !beside(a, b) && at.get(a).some((t) => t.i.includes(b)); }))) continue;
    for (const t of [...own]) { take(t); all.delete(t); } for (const t of made) { put(t); all.add(t); }
    for (const [a] of ring) if (fresh.has(a) && !waiting.has(a)) { waiting.add(a); work.push(a); }
  }
  return [...all];
}

/** A flat cut through any mesh, open or closed. plane = {n, d}. front, back, coplanar: lists of polygons (toMesh(list, {open: true}) makes a mesh of one).
 *  crossing: how many triangles were cut. outline: the closed lines where the surface meets the plane; lines: those that stay open. area: what the outline encloses. */
export function slice(m, plane, { tolerance = TOLERANCE } = {}) {
  const v = validate(m); if (!v.ok) throw new Error('This mesh cannot be cut: ' + v.errors[0]);
  const l = Array.isArray(plane?.n) && plane.n.length === 3 ? len(plane.n) : 0; if (!(l > 0) || !Number.isFinite(l) || !Number.isFinite(plane.d)) throw new Error('A plane needs a direction and a distance.');
  const cutter = { n: mul(plane.n, 1 / l), d: plane.d / l }, polys = polygons(m), eps = Math.max(largest(polys) * tolerance, 1e-12), front = [], back = [], coplanar = [], ends = [], links = []; let crossing = 0;
  const on = (p) => Math.abs(dot(cutter.n, p) - cutter.d) <= eps;
  for (const q of polys) {
    const c = cut(q, cutter, eps); if (c.on) coplanar.push(q); if (c.back) back.push(c.back); if (c.crossed) crossing++;
    if (c.front) { front.push(c.front); const r = c.front.v; r.forEach((a, i) => { const b = r[(i + 1) % r.length]; if (on(a.p) && on(b.p)) ends.push(a.p, b.p); }); }
  }
  const flat = new Float64Array(ends.length * 3); ends.forEach((p, i) => flat.set(p, i * 3)); const to = weld(flat, eps * 2), way = new Map();
  for (let i = 0; i < ends.length; i += 2) { const a = to[i], b = to[i + 1]; if (a === b) continue; const other = `${b} ${a}`, key = `${a} ${b}`; if (way.get(other)) way.set(other, way.get(other) - 1); else way.set(key, (way.get(key) || 0) + 1); }
  for (const [k, n] of way) for (let i = 0; i < n; i++) links.push(k.split(' ').map(Number));
  // Follow the links from end to end, open lines first
  const from = new Map(), arrive = new Map(); for (const [a, b] of links) { (from.get(a) ?? from.set(a, []).get(a)).push(b); arrive.set(b, (arrive.get(b) || 0) + 1); }
  const more = (a) => (arrive.get(a) || 0) - from.get(a).length, outline = [], lines = [], start = [...from.keys()].map((a) => [more(a), a]).sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  for (const [, s] of start) while (from.get(s).length) { const run = [s]; let p = s; while (from.get(p)?.length) { p = from.get(p).pop(); if (p === s) break; run.push(p); } (p === s ? outline : lines).push(run.map((i) => [...ends[i]])); }
  let area = 0; for (const o of outline) for (let i = 1; i < o.length - 1; i++) area += dot(cutter.n, cross(sub(o[i], o[0]), sub(o[i + 1], o[0]))) / 2;
  return { front, back, coplanar, crossing, outline, lines, area: Math.abs(area) };
}
