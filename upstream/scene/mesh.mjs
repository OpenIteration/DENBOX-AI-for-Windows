// Triangle meshes: making, moving, measuring, checking and repairing. Nothing here changes the mesh it is given.
// Mesh = {pos, nor, uv: Float32Array, idx: Uint32Array, groups: [{start, count, mat}]}. Front faces run counter-clockwise.
import { add, sub, mul, dot, cross, len, norm, clamp, apply, applyDir, normalMatrix, RAD } from './math.mjs';

export const MAX_VERTICES = 2000000;
export const MAX_TRIANGLES = 2000000;

export function mesh(pos = [], nor = [], uv = [], idx = [], groups = null) {
  return { pos: Float32Array.from(pos), nor: Float32Array.from(nor), uv: Float32Array.from(uv), idx: Uint32Array.from(idx), groups: groups ? groups.map((g) => ({ ...g })) : [{ start: 0, count: idx.length, mat: 0 }] };
}
export const clone = (m) => mesh(m.pos, m.nor, m.uv, m.idx, m.groups);
export const withMaterial = (m, mat) => ({ ...m, groups: [{ start: 0, count: m.idx.length, mat }] });
export const corner = (m, i) => [m.pos[i * 3], m.pos[i * 3 + 1], m.pos[i * 3 + 2]];
export const triangle = (m, t) => [corner(m, m.idx[t * 3]), corner(m, m.idx[t * 3 + 1]), corner(m, m.idx[t * 3 + 2])];
/** The material of every triangle. */
export function materials(m) {
  const out = new Array(m.idx.length / 3).fill(0);
  for (const g of m.groups || []) for (let t = Math.ceil(g.start / 3); t < Math.min(out.length, (g.start + g.count) / 3); t++) out[t] = g.mat;
  return out;
}
// Puts triangles with the same material next to each other
function grouped(tris, mats) {
  const order = tris.map((_, i) => i), rank = new Map(); for (const x of mats) if (!rank.has(x)) rank.set(x, rank.size);
  order.sort((a, b) => rank.get(mats[a]) - rank.get(mats[b]) || a - b);
  const idx = [], groups = [];
  for (const i of order) { const last = groups.at(-1); if (last && last.mat === mats[i]) last.count += 3; else groups.push({ start: idx.length, count: 3, mat: mats[i] }); idx.push(...tris[i]); }
  return { idx: Uint32Array.from(idx), groups };
}
export function merge(list) {
  let v = 0, n = 0; for (const m of list) { v += m.pos.length / 3; n += m.idx.length; }
  if (v > MAX_VERTICES || n / 3 > MAX_TRIANGLES) throw new Error('These meshes are too large to join.');
  const out = { pos: new Float32Array(v * 3), nor: new Float32Array(v * 3), uv: new Float32Array(v * 2), idx: new Uint32Array(n), groups: [] };
  v = 0; n = 0;
  for (const m of list) {
    out.pos.set(m.pos, v * 3); out.nor.set(m.nor, v * 3); out.uv.set(m.uv, v * 2);
    for (let i = 0; i < m.idx.length; i++) out.idx[n + i] = m.idx[i] + v;
    for (const g of m.groups) out.groups.push({ start: g.start + n, count: g.count, mat: g.mat });
    v += m.pos.length / 3; n += m.idx.length;
  }
  return out;
}

const size = (x, what) => { if (!(typeof x === 'number' && x > 0 && x < 1e6)) throw new Error(`The ${what} must be a number above zero.`); return x; };
const count = (x, lo, hi) => { const n = Math.round(x); return Number.isFinite(n) ? clamp(n, lo, hi) : lo; };

/** Around the middle. Every side has its own corners and the whole picture. */
export function box(w = 1, h = w, d = w) {
  if (typeof w !== 'number') [w, h, d] = w;
  const s = [size(w, 'width') / 2, size(h, 'height') / 2, size(d, 'depth') / 2], pos = [], nor = [], uv = [], idx = [];
  for (const [n, u, v] of [[[1, 0, 0], [0, 0, -1], [0, 1, 0]], [[-1, 0, 0], [0, 0, 1], [0, 1, 0]], [[0, 1, 0], [1, 0, 0], [0, 0, -1]], [[0, -1, 0], [1, 0, 0], [0, 0, 1]], [[0, 0, 1], [1, 0, 0], [0, 1, 0]], [[0, 0, -1], [-1, 0, 0], [0, 1, 0]]]) {
    const k = pos.length / 3;
    for (const [a, b] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) { const p = add(n, add(mul(u, a), mul(v, b))); pos.push(p[0] * s[0], p[1] * s[1], p[2] * s[2]); nor.push(...n); uv.push((a + 1) / 2, (b + 1) / 2); }
    idx.push(k, k + 1, k + 2, k, k + 2, k + 3);
  }
  return mesh(pos, nor, uv, idx);
}
/** A sheet that lies flat and faces up. */
export function plane(w = 1, d = w, nx = 1, nz = nx) {
  size(w, 'width'); size(d, 'depth'); nx = count(nx, 1, 512); nz = count(nz, 1, 512); const pos = [], nor = [], uv = [], idx = [];
  for (let j = 0; j <= nz; j++) for (let i = 0; i <= nx; i++) { pos.push((i / nx - .5) * w, 0, (.5 - j / nz) * d); nor.push(0, 1, 0); uv.push(i / nx, j / nz); }
  for (let j = 0; j < nz; j++) for (let i = 0; i < nx; i++) { const k = j * (nx + 1) + i, l = k + nx + 1; idx.push(k, k + 1, l + 1, k, l + 1, l); }
  return mesh(pos, nor, uv, idx);
}
/** Stands upright around the middle. With another radius at the top it is a cone. */
export function cylinder(radius = .5, height = 1, segs = 32, top = radius) {
  if (radius === 0 && top === 0) throw new Error('The radius must be a number above zero.');
  if (radius !== 0) size(radius, 'radius'); if (top !== 0) size(top, 'top radius'); size(height, 'height'); segs = count(segs, 3, 512);
  const pos = [], nor = [], uv = [], idx = [], at = (i) => { const a = 2 * Math.PI * (i % segs) / segs; return [Math.sin(a), Math.cos(a)]; }, h = height / 2;
  for (let i = 0; i <= segs; i++) { const [x, z] = at(i), n = norm([x * height, radius - top, z * height]); for (const [r, y, v] of [[radius, -h, 0], [top, h, 1]]) { pos.push(x * r, y, z * r); nor.push(...n); uv.push(i / segs, v); } }
  for (let i = 0; i < segs; i++) { const k = i * 2; if (radius) idx.push(k, k + 2, k + (top ? 3 : 1)); if (top) idx.push(k, k + 3, k + 1); }
  for (const [r, y] of [[radius, -h], [top, h]]) if (r) {
    const k = pos.length / 3, up = Math.sign(y); pos.push(0, y, 0); nor.push(0, up, 0); uv.push(.5, .5);
    for (let i = 0; i < segs; i++) { const [x, z] = at(i); pos.push(x * r, y, z * r); nor.push(0, up, 0); uv.push(.5 + x / 2, .5 - up * z / 2); }
    for (let i = 0; i < segs; i++) { const a = k + 1 + i, b = k + 1 + (i + 1) % segs; idx.push(k, up > 0 ? a : b, up > 0 ? b : a); }
  }
  return mesh(pos, nor, uv, idx);
}
export function sphere(radius = .5, segs = 32, rings = Math.max(2, segs >> 1)) {
  size(radius, 'radius'); segs = count(segs, 3, 512); rings = count(rings, 2, 256); const pos = [], nor = [], uv = [], idx = [];
  for (let j = 0; j <= rings; j++) for (let i = 0; i <= segs; i++) {
    const b = Math.PI * j / rings, a = 2 * Math.PI * (i % segs) / segs, r = j === 0 || j === rings ? 0 : Math.sin(b), n = [Math.sin(a) * r, j === rings ? 1 : -Math.cos(b), Math.cos(a) * r];
    pos.push(...mul(n, radius)); nor.push(...n); uv.push(i / segs, j / rings);
  }
  for (let j = 0; j < rings; j++) for (let i = 0; i < segs; i++) { const k = j * (segs + 1) + i, l = k + segs + 1; if (j) idx.push(k, k + 1, l + 1); if (j < rings - 1) idx.push(k, l + 1, l); }
  return mesh(pos, nor, uv, idx);
}
// A place on a path of cubic pieces, and where it is heading
function along(path, t) {
  const n = path.length, i = Math.min(n - 1, Math.floor(t * n)), u = t * n - i, v = 1 - u, [a, b, c, d] = path[i];
  const p = [0, 1, 2].map((k) => v * v * v * a[k] + 3 * v * v * u * b[k] + 3 * v * u * u * c[k] + u * u * u * d[k]);
  let g = [0, 1, 2].map((k) => v * v * (b[k] - a[k]) + 2 * v * u * (c[k] - b[k]) + u * u * (d[k] - c[k]));
  if (len(g) < 1e-9) g = u < .5 ? sub(c, a) : sub(d, b); if (len(g) < 1e-9) g = sub(d, a);
  return [p, norm(g)];
}
/** A round rod along a curve (one piece of four points, or a list of pieces) with closed ends. radius is a number, or [start, end]. */
export function tube(curve, radius = .01, segs = 32, sides = 12) {
  const given = typeof curve[0][0] === 'number' ? [curve] : curve, [r0, r1] = typeof radius === 'number' ? [radius, radius] : radius;
  size(r0, 'radius'); size(r1, 'radius'); segs = count(segs, 1, 2048); sides = count(sides, 3, 128);
  if (!given.length || given.some((s) => s.length !== 4 || s.some((p) => p.length !== 3 || !p.every(Number.isFinite)))) throw new Error('A tube needs a curve of cubic pieces with four points each.');
  // Pieces whose points all lie on each other add nothing
  const path = given.filter((s) => s.some((p) => len(sub(p, s[0])) > 1e-12)); if (!path.length) throw new Error('This curve has no length.');
  const pos = [], nor = [], uv = [], idx = [], rings = [];
  let [p, g] = along(path, 0); if (!len(g)) throw new Error('This curve has no length.');
  let x = norm(cross(Math.abs(g[1]) < .9 ? [0, 1, 0] : [1, 0, 0], g));
  // The ring is carried along by two mirrorings, so it does not twist
  for (let i = 0; i <= segs; i++) {
    const [q, h] = along(path, i / segs), v = sub(q, p), c = dot(v, v);
    if (i && c > 0) { const a = sub(x, mul(v, 2 * dot(v, x) / c)), b = sub(g, mul(v, 2 * dot(v, g) / c)), w = sub(h, b), e = dot(w, w); x = e > 1e-18 ? sub(a, mul(w, 2 * dot(w, a) / e)) : a; }
    x = norm(sub(x, mul(h, dot(x, h)))); p = q; g = h;
    const y = cross(g, x), r = r0 + (r1 - r0) * i / segs, ring = [];
    for (let j = 0; j <= sides; j++) { const a = 2 * Math.PI * (j % sides) / sides, n = add(mul(x, Math.cos(a)), mul(y, Math.sin(a))); ring.push(add(p, mul(n, r))); pos.push(...ring[j]); nor.push(...n); uv.push(j / sides, i / segs); }
    rings.push([p, g, ring]);
  }
  for (let i = 0; i < segs; i++) for (let j = 0; j < sides; j++) { const k = i * (sides + 1) + j, l = k + sides + 1; idx.push(k, k + 1, l + 1, k, l + 1, l); }
  for (const [[c, h, ring], way] of [[rings[0], -1], [rings.at(-1), 1]]) {
    const k = pos.length / 3, n = mul(h, way); pos.push(...c); nor.push(...n); uv.push(.5, .5);
    for (let j = 0; j < sides; j++) { const a = 2 * Math.PI * j / sides; pos.push(...ring[j]); nor.push(...n); uv.push(.5 + Math.cos(a) / 2, .5 + way * Math.sin(a) / 2); }
    for (let j = 0; j < sides; j++) { const a = k + 1 + j, b = k + 1 + (j + 1) % sides; idx.push(k, way > 0 ? a : b, way > 0 ? b : a); }
  }
  return mesh(pos, nor, uv, idx);
}

const mirrored = (m) => dot(cross([m[0], m[1], m[2]], [m[4], m[5], m[6]]), [m[8], m[9], m[10]]) < 0;
/** Moves a mesh. A mirroring matrix also turns the faces around, so that front stays front. */
export function transform(m, by) {
  const out = clone(m), n = normalMatrix(by);
  for (let i = 0; i < m.pos.length; i += 3) { out.pos.set(apply(by, [m.pos[i], m.pos[i + 1], m.pos[i + 2]]), i); out.nor.set(norm(applyDir(n, [m.nor[i], m.nor[i + 1], m.nor[i + 2]])), i); }
  if (mirrored(by)) for (let i = 0; i < out.idx.length; i += 3) { out.idx[i + 1] = m.idx[i + 2]; out.idx[i + 2] = m.idx[i + 1]; }
  return out;
}
/** Which triangles are drawn from an eye: 1 or 0 each. A mirroring matrix is allowed for; double-sided shows all. */
export function facing(m, eye, { matrix = null, double = false } = {}) {
  const out = new Uint8Array(m.idx.length / 3), way = matrix && mirrored(matrix) ? -1 : 1;
  for (let t = 0; t < out.length; t++) { let c = triangle(m, t); if (matrix) c = c.map((p) => apply(matrix, p)); const s = dot(cross(sub(c[1], c[0]), sub(c[2], c[0])), sub(eye, c[0])) * way; out[t] = s > 0 || (double && s !== 0) ? 1 : 0; }
  return out;
}
export function bounds(m) {
  const min = [Infinity, Infinity, Infinity], max = [-Infinity, -Infinity, -Infinity];
  for (let i = 0; i < m.pos.length; i++) { const k = i % 3, x = m.pos[i]; if (x < min[k]) min[k] = x; if (x > max[k]) max[k] = x; }
  if (!m.pos.length) return { min: [0, 0, 0], max: [0, 0, 0], size: [0, 0, 0], center: [0, 0, 0], empty: true };
  return { min, max, size: sub(max, min), center: mul(add(min, max), .5), empty: false };
}
/** Cubic metres. Only true for a closed mesh; below zero when it is inside out. */
export function volume(m) { let v = 0; for (let t = 0; t < m.idx.length / 3; t++) { const [a, b, c] = triangle(m, t); v += dot(a, cross(b, c)); } return v / 6; }
export function area(m) { let v = 0; for (let t = 0; t < m.idx.length / 3; t++) { const [a, b, c] = triangle(m, t); v += len(cross(sub(b, a), sub(c, a))); } return v / 2; }

// The largest number in the mesh: tolerances are parts of it
const reach = (pos) => { let r = 0; for (let i = 0; i < pos.length; i++) { const x = Math.abs(pos[i]); if (x > r) r = x; } return r; };
/** For every point the first point that lies within the tolerance. */
export function weld(pos, tolerance = reach(pos) * 5e-7) {
  const n = pos.length / 3, to = new Uint32Array(n), next = new Int32Array(n).fill(-1), first = new Map(), tol = Math.max(tolerance, reach(pos) * 1e-12, 1e-30), cell = tol * 4, t2 = tol * tol;
  const hash = (x, y, z) => (Math.imul(x % 4294967296, 73856093) ^ Math.imul(y % 4294967296, 19349663) ^ Math.imul(z % 4294967296, 83492791)) >>> 0;
  const floor = Math.floor;
  for (let i = 0; i < n; i++) {
    const x = pos[i * 3], y = pos[i * 3 + 1], z = pos[i * 3 + 2], x1 = floor((x + tol) / cell), y0 = floor((y - tol) / cell), y1 = floor((y + tol) / cell), z0 = floor((z - tol) / cell), z1 = floor((z + tol) / cell); let found = -1;
    for (let a = floor((x - tol) / cell); a <= x1 && found < 0; a++) for (let b = y0; b <= y1 && found < 0; b++) for (let c = z0; c <= z1 && found < 0; c++)
      for (let k = first.get(hash(a, b, c)) ?? -1; k >= 0; k = next[k]) { const dx = pos[k * 3] - x, dy = pos[k * 3 + 1] - y, dz = pos[k * 3 + 2] - z; if (dx * dx + dy * dy + dz * dz <= t2) { found = k; break; } }
    if (found < 0) { found = i; const h = hash(floor(x / cell), floor(y / cell), floor(z / cell)); next[i] = first.get(h) ?? -1; first.set(h, i); }
    to[i] = found;
  }
  return to;
}
// A triangle whose height is below the tolerance has no usable area
const flat = (a, b, c, tol) => { const long = Math.max(len(sub(b, a)), len(sub(c, b)), len(sub(a, c))); return !(len(cross(sub(b, a), sub(c, a))) > long * Math.max(tol, long * 1e-9)); };

function edges(tris) {
  const all = new Map();
  tris.forEach((t, f) => { if (!t) return; for (let k = 0; k < 3; k++) { const a = t[k], b = t[(k + 1) % 3], key = Math.min(a, b) * 4294967296 + Math.max(a, b); let e = all.get(key); if (!e) all.set(key, e = { a, b, there: 0, back: 0, faces: [] }); if (e.a === a) e.there++; else e.back++; e.faces.push(f); } });
  return all;
}
// Closed ways along edges [a, b]. They go with the direction of the edges where they can; unless strict they also go against it, because a face that is turned round does not change the hole beside it.
function chains(list, strict = false) {
  const out = new Map(), into = new Map(), used = new Set(), loops = [], put = (m, k, e) => (m.get(k) ?? m.set(k, []).get(k)).push(e); for (const e of list) { put(out, e[0], e); put(into, e[1], e); }
  const free = (l) => { while (l?.length) { const e = l.at(-1); if (!used.has(e)) return e; l.pop(); } return null; }, next = (at) => { let e = free(out.get(at)); if (e) { used.add(e); return e[1]; } e = strict ? null : free(into.get(at)); if (e) { used.add(e); return e[0]; } return -1; };
  for (const [start] of list) for (let at = start, way = [], place = new Map(); ;) {
    // A path that comes back to one of its own points closes a loop there
    if (place.has(at)) { const ring = way.splice(place.get(at)); for (const x of ring) place.delete(x); loops.push(ring); }
    const n = next(at); if (n < 0) break; place.set(at, way.length); way.push(at); at = n;
  }
  return loops;
}
// For every triangle 1 or -1: which ones look the other way than most of their part, going over edges with two faces
function sides(all, n) {
  const near = Array.from({ length: n }, () => []), turn = new Int8Array(n); for (const e of all) if (e.faces.length === 2) { const odd = e.there !== e.back; near[e.faces[0]].push([e.faces[1], odd]); near[e.faces[1]].push([e.faces[0], odd]); }
  for (let s = 0; s < n; s++) if (!turn[s]) {
    const part = [s]; turn[s] = 1; let back = 0; for (let i = 0; i < part.length; i++) { if (turn[part[i]] < 0) back++; for (const [f, odd] of near[part[i]]) if (!turn[f]) { turn[f] = odd ? -turn[part[i]] : turn[part[i]]; part.push(f); } }
    if (back * 2 > part.length) for (const f of part) turn[f] = -turn[f];
  }
  return turn;
}
/** How the faces hang together. Points at the same place count as one, so seams of the picture do not show as holes.
 *  boundary: edges [a, b] with one face. loops: the holes as lists of points. degenerate: triangles without area. nonManifold: edges with three faces or more.
 *  flipped: edges whose two faces disagree about the front. turned: the triangles that look the other way than most of their part. components: number of separate parts. partOf: for every triangle one that stands for its part, or -1. watertight: every edge is used as often one way as the other. */
export function topology(m, tolerance = reach(m.pos) * 5e-7) {
  const to = weld(m.pos, tolerance), degenerate = [], tris = [], n = m.idx.length / 3, group = new Int32Array(n).map((_, i) => i);
  for (let t = 0; t < n; t++) { const [a, b, c] = [0, 1, 2].map((k) => to[m.idx[t * 3 + k]]), gone = a === b || b === c || c === a; if (gone || flat(corner(m, a), corner(m, b), corner(m, c), tolerance / 100)) degenerate.push(t); tris.push(gone ? null : [a, b, c]); }
  const boundary = [], nonManifold = [], flipped = [], root = (i) => { while (group[i] !== i) i = group[i] = group[group[i]]; return i; }; let watertight = true;
  const all = edges(tris), points = new Set();
  for (const e of all.values()) {
    const k = e.faces.length; points.add(e.a); points.add(e.b);
    if (k === 1) boundary.push([e.a, e.b]); else if (k > 2) nonManifold.push([e.a, e.b]); else if (e.there !== e.back) flipped.push([e.a, e.b]);
    if (e.there !== e.back) watertight = false;
    for (let i = 1; i < k; i++) group[root(e.faces[i])] = root(e.faces[0]);
  }
  const parts = new Map(); tris.forEach((t, i) => { if (t) { const r = root(i); parts.set(r, (parts.get(r) || 0) + 1); } });
  watertight = watertight && parts.size > 0;
  return { boundary, loops: chains(boundary), degenerate, nonManifold, flipped, turned: flipped.length ? [...sides(all.values(), n).entries()].filter(([f, x]) => x < 0 && tris[f]).map(([f]) => f) : [], components: parts.size, parts: [...parts.values()], partOf: Int32Array.from(tris, (t, i) => t ? root(i) : -1), vertices: points.size, edges: all.size, faces: tris.filter(Boolean).length, watertight, closed: watertight && !nonManifold.length && !degenerate.length };
}

/** Cuts a flat outline into triangles that use all its points and always have area. Gives triples of places in the list, or null when it cannot. */
export function triangulate(points, normal = null) {
  const n = points.length; if (n < 3) return null;
  let up = normal; if (!up) { up = [0, 0, 0]; for (let i = 1; i < n - 1; i++) up = add(up, cross(sub(points[i], points[0]), sub(points[i + 1], points[0]))); }
  up = norm(up); if (!len(up)) return null;
  const x = norm(cross(Math.abs(up[1]) < .9 ? [0, 1, 0] : [1, 0, 0], up)), y = cross(up, x), p = points.map((q) => { const d = sub(q, points[0]); return [dot(d, x), dot(d, y)]; });
  const turn = (a, b, c) => (p[b][0] - p[a][0]) * (p[c][1] - p[a][1]) - (p[b][1] - p[a][1]) * (p[c][0] - p[a][0]);
  const far = (a, b) => Math.hypot(p[a][0] - p[b][0], p[a][1] - p[b][1]);
  // How far a triangle is from being a line: twice its area over the square of its longest side
  const good = (a, b, c) => { const l = Math.max(far(a, b), far(b, c), far(c, a)); return l > 0 ? turn(a, b, c) / (l * l) : 0; };
  const left = points.map((_, i) => i), out = [], least = 1e-9;
  // What stays must not be a line, or its points could no longer be used
  const line = (ring) => { for (let i = 0; i < ring.length; i++) if (Math.abs(good(ring[i], ring[(i + 1) % ring.length], ring[(i + 2) % ring.length])) > least) return false; return true; };
  while (left.length > 3) {
    let best = -1, value = least;
    for (let i = 0; i < left.length; i++) {
      const a = left[(i + left.length - 1) % left.length], b = left[i], c = left[(i + 1) % left.length], q = good(a, b, c); if (q <= value) continue;
      if (left.some((k) => k !== a && k !== b && k !== c && turn(a, b, k) >= 0 && turn(b, c, k) >= 0 && turn(c, a, k) >= 0)) continue;
      if (line(left.filter((_, k) => k !== i))) continue;
      best = i; value = q; if (left.length > 64) break;
    }
    if (best < 0) return null;
    out.push([left[(best + left.length - 1) % left.length], left[best], left[(best + 1) % left.length]]); left.splice(best, 1);
  }
  if (good(...left) <= least) return null;
  out.push([...left]); return out;
}

/** New normals. Faces that meet at less than the crease angle (degrees) look round, others keep an edge. */
export function normals(m, crease = 40) {
  const to = weld(m.pos), n = m.idx.length / 3, face = [], unit = [], at = new Map(), limit = Math.cos(crease * RAD) - 1e-6;
  for (let t = 0; t < n; t++) { const [a, b, c] = triangle(m, t); face.push(cross(sub(b, a), sub(c, a))); unit.push(norm(face[t])); for (let k = 0; k < 3; k++) { const v = to[m.idx[t * 3 + k]]; (at.get(v) ?? at.set(v, []).get(v)).push(t); } }
  const pos = [], nor = [], uv = [], idx = [], made = new Map();
  for (let i = 0; i < m.idx.length; i++) {
    const v = m.idx[i], t = Math.floor(i / 3); let s = [0, 0, 0]; for (const f of at.get(to[v])) if (f === t || dot(unit[f], unit[t]) >= limit) s = add(s, face[f]);
    s = norm(s); if (!len(s)) s = [0, 1, 0]; const key = v + ' ' + s.map((x) => Math.round(x * 1e4)).join(' ');
    let k = made.get(key); if (k === undefined) { k = pos.length / 3; made.set(key, k); pos.push(...corner(m, v)); nor.push(...s); uv.push(m.uv[v * 2] ?? 0, m.uv[v * 2 + 1] ?? 0); } idx.push(k);
  }
  return mesh(pos, nor, uv, idx, m.groups);
}

/** Whether the numbers can be used at all. Gives {ok, errors} with plain sentences. */
export function validate(m) {
  const errors = [], no = (s) => { if (errors.length < 20) errors.push(s); };
  if (!m || typeof m !== 'object') return { ok: false, errors: ['This is not a mesh.'] };
  for (const k of ['pos', 'nor', 'uv']) if (!(m[k] instanceof Float32Array)) no(`${k} is not a list of 32-bit numbers.`);
  if (!(m.idx instanceof Uint32Array)) no('idx is not a list of whole numbers.');
  if (!Array.isArray(m.groups)) no('groups is missing.');
  if (errors.length) return { ok: false, errors };
  const n = m.pos.length / 3;
  if (!Number.isInteger(n)) no('Positions do not come in threes.');
  if (n > MAX_VERTICES) no(`There are more than ${MAX_VERTICES} points.`);
  if (m.nor.length !== m.pos.length) no('There is not one normal for each point.');
  if (m.uv.length * 3 !== m.pos.length * 2) no('There is not one picture place for each point.');
  if (m.idx.length % 3) no('Corners do not come in threes.');
  if (m.idx.length / 3 > MAX_TRIANGLES) no(`There are more than ${MAX_TRIANGLES} triangles.`);
  for (const k of ['pos', 'nor', 'uv']) { const i = m[k].findIndex((x) => !Number.isFinite(x)); if (i >= 0) no(`${k} has something that is not a number at place ${i}.`); }
  const i = m.idx.findIndex((x) => x >= n); if (i >= 0) no(`Triangle ${Math.floor(i / 3)} uses point ${m.idx[i]}, which does not exist.`);
  let at = 0;
  for (const g of [...m.groups].sort((a, b) => a.start - b.start)) {
    if (![g.start, g.count].every((x) => Number.isInteger(x) && x >= 0 && x % 3 === 0) || g.start + g.count > m.idx.length) { no('A material group reaches outside the mesh.'); break; }
    if (g.count && g.start !== at) { no(g.start < at ? 'Two material groups overlap.' : 'Some triangles have no material group.'); break; } at = Math.max(at, g.start + g.count);
  }
  if (!errors.length && at !== m.idx.length) no('Some triangles have no material group.');
  return { ok: !errors.length, errors };
}

// Open sheets that hang on an edge of a shape that is closed without them
function fins(all, n) {
  const part = Array.from({ length: n }, (_, i) => i), sheet = [...part], root = (g, i) => { while (g[i] !== i) i = g[i] = g[g[i]]; return i; }, list = [...all], off = new Set(); if (!list.some((e) => e.faces.length > 2)) return off;
  for (const { faces } of list) for (let i = 1; i < faces.length; i++) { part[root(part, faces[i])] = root(part, faces[0]); if (faces.length === 2) sheet[root(sheet, faces[1])] = root(sheet, faces[0]); }
  const open = new Set(), hangs = new Set(), rest = new Set(), torn = new Set(); for (const { faces } of list) { if (faces.length === 1) open.add(root(sheet, faces[0])); if (faces.length > 2) for (const f of faces) hangs.add(root(sheet, f)); }
  const loose = (f) => { const s = root(sheet, f); return open.has(s) && hangs.has(s); }; for (let f = 0; f < n; f++) if (!loose(f)) rest.add(root(part, f));
  for (const { faces } of list) { const k = faces.filter((f) => !loose(f)).length; if (k && k !== 2) torn.add(root(part, faces[0])); }
  for (let f = 0; f < n; f++) if (loose(f) && rest.has(root(part, f)) && !torn.has(root(part, f))) off.add(f);
  return off;
}

/** A repaired copy to look at first, and what was done: {mesh, changes: [{what, count}], before, after, left}. what: degenerate, duplicate, split, fin, turned, outward, filled, left.
 *  Only holes that are small beside an otherwise closed shape are filled. Sheets, bowls and other things that are meant to be open stay as they are; left counts their holes. */
export function repair(m, { holes = 1000 } = {}) {
  const sound = validate(m); if (!sound.ok) throw new Error(sound.errors[0]);
  const before = topology(m), to = Array.from(weld(m.pos)), mats = materials(m), done = {}, count = (what, n = 1) => { if (n) done[what] = (done[what] || 0) + n; };
  // Points that are added go behind the given ones, so that those keep their number, normal and picture place
  const n0 = m.pos.length / 3, extra = { pos: [], nor: [], uv: [] }, of = (list, from, i, k) => [...Array(k)].map((_, j) => i < n0 ? list[i * k + j] : from[(i - n0) * k + j]);
  const P = (i) => of(m.pos, extra.pos, i, 3), N = (i) => of(m.nor, extra.nor, i, 3), W = (i) => of(m.uv, extra.uv, i, 2), point = (at, nor, uv) => { extra.pos.push(...P(at)); extra.nor.push(...nor); extra.uv.push(...uv); to.push(to[at]); return to.length - 1; };
  const tol = reach(m.pos) * 5e-9, seen = new Set(); let tris = [], mat = [], pending = [];
  // c keeps the corners as drawn, so pictures and normals stay; to[] says which place they are at
  for (let t = 0; t < m.idx.length / 3; t++) {
    const c = [m.idx[t * 3], m.idx[t * 3 + 1], m.idx[t * 3 + 2]], w = c.map((x) => to[x]);
    if (w[0] === w[1] || w[1] === w[2] || w[2] === w[0]) { count('degenerate'); continue; }
    if (flat(...w.map(P), tol)) { count('degenerate'); pending.push(w); continue; }
    // The same three places the same way round. The other way round it is the back of a sheet and stays.
    const k = w.indexOf(Math.min(...w)), key = [w[k], w[(k + 1) % 3], w[(k + 2) % 3]].join(); if (seen.has(key)) { count('duplicate'); continue; } seen.add(key); tris.push(c); mat.push(mats[t]);
  }
  // A triangle that is only a line joined a long edge to two short ones. The face at the long edge gets the point in the middle. One such line can wait for another, so this goes on until nothing more fits.
  for (let more = pending.length > 0; more;) {
    more = false; const later = [];
    for (const w of pending) {
      const side = [0, 1, 2].map((k) => len(sub(P(w[(k + 1) % 3]), P(w[k])))), k = side.indexOf(Math.max(...side)), a = w[k], b = w[(k + 1) % 3], mid = w[(k + 2) % 3], here = (x, y) => (to[x] === a && to[y] === b) || (to[x] === b && to[y] === a);
      const f = tris.findIndex((c) => c.some((x, i) => here(x, c[(i + 1) % 3])) && !c.some((x) => to[x] === mid)); if (f < 0) { later.push(w); continue; }
      const c = tris[f], i = c.findIndex((x, i) => here(x, c[(i + 1) % 3])), x = c[i], y = c[(i + 1) % 3], z = c[(i + 2) % 3], s = len(sub(P(mid), P(x))) / side[k], half = (u, v) => u.map((q, j) => q + (v[j] - q) * s);
      const v = point(mid, norm(half(N(x), N(y))), half(W(x), W(y))); tris[f] = [x, v, z]; tris.push([v, y, z]); mat.push(mat[f]); count('split'); more = true;
    }
    pending = later;
  }
  const same = () => tris.map((c) => c.map((x) => to[x])); { const off = fins(edges(same()).values(), tris.length); if (off.size) { count('fin', off.size); tris = tris.filter((_, f) => !off.has(f)); mat = mat.filter((_, f) => !off.has(f)); } }
  const kept = tris.length, turnedAt = new Set(), swap = (f) => { tris[f] = [tris[f][0], tris[f][2], tris[f][1]]; if (!turnedAt.delete(f)) turnedAt.add(f); };
  // Neighbours agree about the front
  const turn = sides([...edges(same()).values()], tris.length); count('turned', turn.filter((x) => x < 0).length);
  for (let f = 0; f < tris.length; f++) if (turn[f] < 0) swap(f);
  // Small holes get a lid with the material beside them. All holes of a part are closed or none.
  const open = [], beside = new Map(), joined = tris.map((_, i) => i), part = (i) => { while (joined[i] !== i) i = joined[i] = joined[joined[i]]; return i; }, first = [...edges(same()).values()]; let left = 0;
  for (const e of first) { for (let i = 1; i < e.faces.length; i++) joined[part(e.faces[i])] = part(e.faces[0]); if (e.faces.length === 1) { open.push([e.b, e.a]); beside.set(e.b, e.faces[0]); } }
  const wide = (t) => len(cross(sub(P(t[1]), P(t[0])), sub(P(t[2]), P(t[0])))) / 2, areas = new Map(), lids = new Map(); if (open.length) tris.forEach((c, f) => { const r = part(f); areas.set(r, (areas.get(r) || 0) + wide(c)); });
  const rings = chains(open, true); left += Math.max(0, chains(open).length - rings.length);
  for (const loop of rings) { const r = part(beside.get(loop[0])), cut = loop.length <= holes ? triangulate(loop.map(P)) : null, lid = cut?.map((t) => t.map((i) => loop[i])); (lids.get(r) ?? lids.set(r, []).get(r)).push({ lid, area: lid ? lid.reduce((s, t) => s + wide(t), 0) : Infinity, mat: mat[beside.get(loop[0])] }); }
  for (const [r, list] of lids) { if (list.some((l) => l.area > areas.get(r) * .3) || list.reduce((s, l) => s + l.area, 0) > areas.get(r) * .501) { left += list.length; continue; } for (const l of list) { for (const t of l.lid) { tris.push(t); mat.push(l.mat); } count('filled'); } }
  // Closed parts: one that is not inside another looks outward. If it had to be turned, what lies in it is put right too: the first layer is a hollow, the next is solid again.
  const group = tris.map((_, i) => i), root = (i) => { while (group[i] !== i) i = group[i] = group[group[i]]; return i; }, all = [...edges(same()).values()], leaky = new Set(), whole = new Map();
  for (const e of all) for (let i = 1; i < e.faces.length; i++) group[root(e.faces[i])] = root(e.faces[0]);
  for (const e of all) if (e.there !== e.back) leaky.add(root(e.faces[0]));
  tris.forEach((c, f) => { const r = root(f); if (leaky.has(r)) return; const p = c.map(P), x = whole.get(r) ?? whole.set(r, { faces: [], vol: 0, lo: [Infinity, Infinity, Infinity], hi: [-Infinity, -Infinity, -Infinity] }).get(r); x.faces.push(f); x.vol += dot(p[0], cross(p[1], p[2])); for (const q of p) for (let k = 0; k < 3; k++) { x.lo[k] = Math.min(x.lo[k], q[k]); x.hi[k] = Math.max(x.hi[k], q[k]); } });
  const solid = [...whole.values()].filter((x) => x.vol), wrong = solid.some((x) => x.vol < 0);
  if (wrong && solid.length <= 2000) {
    const inside = (x, y) => [0, 1, 2].every((k) => x.lo[k] >= y.lo[k] && x.hi[k] <= y.hi[k]) && Math.abs(winding(P(tris[x.faces[0]][0]), y.faces.map((f) => tris[f].map(P)))) > .5;
    for (const x of solid) x.around = solid.filter((y) => y !== x && inside(x, y));
    const turned = new Set(solid.filter((x) => !x.around.length && x.vol < 0)); let n = 0;
    for (const x of solid) if (turned.has(x) || x.around.some((y) => turned.has(y))) if (x.vol > 0 !== (x.around.length % 2 === 0)) { n++; for (const f of x.faces) swap(f); }
    count('outward', n);
  }
  const changes = Object.entries(done).map(([what, n]) => ({ what, count: n })); if (!changes.length) return { mesh: clone(m), changes, before, after: before, left }; if (left) changes.push({ what: 'left', count: left });
  // Faces that were there keep their normals. Those of a turned face are turned with it if they fitted it before. Lids get new ones.
  const backs = new Map(), shown = tris.map((c, f) => {
    if (f >= kept || !turnedAt.has(f)) return c; const [a, b, d] = c.map(P), face = cross(sub(b, a), sub(d, a));
    return c.map((i) => { const n = N(i); if (dot(n, face) >= 0) return i; let k = backs.get(i); if (k === undefined) backs.set(i, k = point(i, mul(n, -1), W(i))); return k; });
  });
  const full = () => mesh(join(m.pos, extra.pos), join(m.nor, extra.nor), join(m.uv, extra.uv), shown.flat());
  if (shown.length > kept) { const round = normals(full()), at = (f, k) => { const i = round.idx[f * 3 + k] * 3; return [round.nor[i], round.nor[i + 1], round.nor[i + 2]]; }; for (let f = kept; f < shown.length; f++) shown[f] = shown[f].map((i, k) => point(i, at(f, k), W(i))); }
  const g = grouped(shown, mat), out = { pos: join(m.pos, extra.pos), nor: join(m.nor, extra.nor), uv: join(m.uv, extra.uv), idx: g.idx, groups: g.groups };
  return { mesh: out, changes, before, after: topology(out), left };
}
const join = (a, b) => { const out = new Float32Array(a.length + b.length); out.set(a); out.set(b, a.length); return out; };
/** How often triangles go around a place: 1 inside a closed shape, 0 outside, -1 inside one that is inside out. */
export function winding(o, tris) {
  let sum = 0; for (const [p, q, r] of tris) { const a = sub(p, o), b = sub(q, o), c = sub(r, o), x = len(a), y = len(b), z = len(c); sum += Math.atan2(dot(a, cross(b, c)), x * y * z + dot(a, b) * z + dot(b, c) * x + dot(c, a) * y); }
  return sum / (2 * Math.PI);
}
