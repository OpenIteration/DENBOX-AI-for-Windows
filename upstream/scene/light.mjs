// Soft light that bounces between matt surfaces (radiosity), worked out once for a small scene and kept.
// scene = {surfaces: [{mesh, color: [r, g, b], emit: [r, g, b], double}], lights: [{pos, power: [r, g, b]}]}. Colours are linear, 0 to 1. emit is light given off per square metre, power is all light of a small lamp.
import { add, sub, mul, dot, cross, len, norm, clamp, rng } from './math.mjs';
import { triangle } from './mesh.mjs';

export const MAX_PATCHES = 4000;
// Above this many triangles a scene is refused; from MAX_PATCHES up to here its detail is gathered into patches
export const MAX_FACES = 600000;
const three = (c, d = 0) => [0, 1, 2].map((k) => { const x = Array.isArray(c) ? c[k] : d; if (!Number.isFinite(x) || x < 0 || x > 1e9) throw new Error('A colour or light needs three numbers that are not below zero.'); return x; });
/** Changes whenever geometry, light or colour does. Every 32 bits go into two chains of random numbers that start apart. */
export function key(scene) {
  let a = 1, b = 2; const f = new Float64Array(1), w = new Uint32Array(f.buffer), next = (x) => rng(x)() * 4294967296, bits = (u) => { a = next(a ^ u); b = next(b ^ u); }, eat = (x) => { f[0] = x; bits(w[0]); bits(w[1]); }, list = (l) => { eat(l.length); for (const x of l) eat(x); };
  const places = (l) => { const u = new Uint32Array(Float32Array.from(l).buffer); eat(u.length); for (let i = 0; i < u.length; i++) bits(u[i]); }, corners = (l) => { eat(l.length); for (let i = 0; i < l.length; i++) bits(l[i]); };
  eat(scene.surfaces.length); for (const s of scene.surfaces) { places(s.mesh.pos); corners(s.mesh.idx); list(three(s.color, .8)); list(three(s.emit)); eat(s.double ? 1 : 0); }
  const lights = scene.lights || []; eat(lights.length); for (const l of lights) { list(l.pos); list(three(l.power)); }
  return a.toString(16).padStart(8, '0') + b.toString(16).padStart(8, '0');
}
/** Whether a result no longer belongs to the scene. */
export const stale = (result, scene) => !result || result.key !== key(scene);

// Boxes in boxes around triangles, so that a ray meets few of them. Each box is parted where the two halves have the least surface for what they hold.
function tree(tris) {
  const n = tris.length, order = Uint32Array.from(tris, (_, i) => i), L = new Float64Array(n * 3), H = new Float64Array(n * 3), nodes = [], work = [[0, n, -1, 0]], BINS = 12, other = new Uint32Array(n);
  const T = new Float64Array(n * 9); tris.forEach((t, i) => { T.set(t.a, i * 9); T.set(sub(t.b, t.a), i * 9 + 3); T.set(sub(t.c, t.a), i * 9 + 6); for (let k = 0; k < 3; k++) { L[i * 3 + k] = Math.min(t.a[k], t.b[k], t.c[k]); H[i * 3 + k] = Math.max(t.a[k], t.b[k], t.c[k]); } });
  const skin = (b) => { const x = b[3] - b[0], y = b[4] - b[1], z = b[5] - b[2]; return x < 0 ? 0 : x * y + y * z + z * x; }, none = () => [Infinity, Infinity, Infinity, -Infinity, -Infinity, -Infinity], grow = (b, i) => { for (let k = 0; k < 3; k++) { if (L[i * 3 + k] < b[k]) b[k] = L[i * 3 + k]; if (H[i * 3 + k] > b[k + 3]) b[k + 3] = H[i * 3 + k]; } }, join = (a, b) => { for (let k = 0; k < 3; k++) { a[k] = Math.min(a[k], b[k]); a[k + 3] = Math.max(a[k + 3], b[k + 3]); } };
  while (work.length) {
    const [from, to, parent, which] = work.pop(), all = none(), mids = none(), me = nodes.length;
    for (let j = from; j < to; j++) { const i = order[j]; grow(all, i); for (let k = 0; k < 3; k++) { const m = (L[i * 3 + k] + H[i * 3 + k]) / 2; if (m < mids[k]) mids[k] = m; if (m > mids[k + 3]) mids[k + 3] = m; } }
    nodes.push({ lo: all.slice(0, 3), hi: all.slice(3), from, to, kids: null }); if (parent >= 0) nodes[parent].kids[which] = me; if (to - from <= 4) continue;
    let best = Infinity, axis = -1, cut = 0; const bin = (i, k) => Math.min(BINS - 1, Math.floor(((L[i * 3 + k] + H[i * 3 + k]) / 2 - mids[k]) / (mids[k + 3] - mids[k]) * BINS));
    for (let k = 0; k < 3; k++) {
      if (!(mids[k + 3] - mids[k] > 1e-12)) continue; const box = Array.from({ length: BINS }, none), many = new Uint32Array(BINS); for (let j = from; j < to; j++) { const b = bin(order[j], k); many[b]++; grow(box[b], order[j]); }
      const right = new Float64Array(BINS), r = none(); let c = 0; for (let b = BINS - 1; b > 0; b--) { join(r, box[b]); c += many[b]; right[b] = c * skin(r); } const l = none(); c = 0; for (let b = 1; b < BINS; b++) { join(l, box[b - 1]); c += many[b - 1]; const cost = c * skin(l) + right[b]; if (c && c < to - from && cost < best) { best = cost; axis = k; cut = b; } }
    }
    let half = (from + to) >> 1; if (axis >= 0) { let a = from, b = 0; for (let j = from; j < to; j++) { const i = order[j]; if (bin(i, axis) < cut) order[a++] = i; else other[b++] = i; } half = a; for (let j = 0; j < b; j++) order[a + j] = other[j]; }
    nodes[me].kids = [0, 0]; nodes[me].axis = Math.max(0, axis); work.push([from, half, me, 0], [half, to, me, 1]);
  }
  /** The nearest hit between min and max as {i, t, v, w, front}, or null. With any: the first one found, enough for a shadow. */
  return (o, d, min, max, any = false) => {
    let best = null, end = max; const stack = [0], inv = [1 / d[0], 1 / d[1], 1 / d[2]];
    while (stack.length) {
      const q = nodes[stack.pop()]; let t0 = min, t1 = end;
      for (let k = 0; k < 3; k++) { let x = (q.lo[k] - 1e-9 - o[k]) * inv[k], y = (q.hi[k] + 1e-9 - o[k]) * inv[k]; if (x > y) [x, y] = [y, x]; if (x > t0) t0 = x; if (y < t1) t1 = y; }
      if (t0 > t1) continue; if (q.kids) { if (d[q.axis] < 0) stack.push(q.kids[0], q.kids[1]); else stack.push(q.kids[1], q.kids[0]); continue; }
      for (let j = q.from; j < q.to; j++) {
        const i = order[j], b = i * 9, ex = T[b + 3], ey = T[b + 4], ez = T[b + 5], fx = T[b + 6], fy = T[b + 7], fz = T[b + 8], hx = d[1] * fz - d[2] * fy, hy = d[2] * fx - d[0] * fz, hz = d[0] * fy - d[1] * fx, det = ex * hx + ey * hy + ez * hz; if (det === 0) continue;
        const sx = o[0] - T[b], sy = o[1] - T[b + 1], sz = o[2] - T[b + 2], v = (sx * hx + sy * hy + sz * hz) / det; if (v < -1e-9 || v > 1 + 1e-9) continue;
        const qx = sy * ez - sz * ey, qy = sz * ex - sx * ez, qz = sx * ey - sy * ex, w = (d[0] * qx + d[1] * qy + d[2] * qz) / det; if (w < -1e-9 || v + w > 1 + 1e-9) continue;
        const t = (fx * qx + fy * qy + fz * qz) / det; // Of two faces in the same place, back to back, the ray meets the one that looks at it
        if (t >= min && (t < end || best && !best.front && det > 0 && t - end < 1e-9 * end)) { end = Math.min(end, t); best = { i, t, v, w, front: det > 0 }; if (any) return best; }
      }
    }
    return best;
  };
}

// How much of the view from o a triangle fills
function solidAngle(o, a, b, c) { const x = sub(a, o), y = sub(b, o), z = sub(c, o), l = len(x), m = len(y), n = len(z); return 2 * Math.atan2(dot(x, cross(y, z)), l * m * n + dot(x, y) * n + dot(y, z) * l + dot(z, x) * m); }

// The light that a glowing triangle sends to a point, for each unit it gives off: the part of it above the horizon, edge by edge. up: where the surface at o faces
function reach(o, up, a, b, c) {
  const p = [sub(a, o), sub(b, o), sub(c, o)], h = p.map((x) => dot(x, up)); let l = p;
  if (h[0] <= 0 && h[1] <= 0 && h[2] <= 0) return 0;
  if (h[0] < 0 || h[1] < 0 || h[2] < 0) { l = []; for (let i = 0; i < 3; i++) { const j = (i + 1) % 3; if (h[i] >= 0) l.push(p[i]); if (h[i] >= 0 !== h[j] >= 0) l.push(add(p[i], mul(sub(p[j], p[i]), h[i] / (h[i] - h[j])))); } }
  let sum = 0; for (let i = 0; i < l.length; i++) { const x = l[i], y = l[(i + 1) % l.length], z = cross(x, y), n = len(z); if (n > 1e-300) sum += Math.atan2(n, dot(x, y)) * dot(z, up) / n; } return Math.max(0, -sum / (2 * Math.PI));
}
// A triangle halved across its longest edge until no edge is longer than h. Parts keep the way they face. root finds the part again that holds a hit.
function halve(t, h, out) {
  const go = (a, b, c, deep) => {
    const x = len(sub(b, a)), y = len(sub(c, b)), z = len(sub(a, c)), most = Math.max(x, y, z); if (most <= h || deep > 24) { out.push([a, b, c]); return out.length - 1; }
    const turn = most === x ? 0 : most === y ? 1 : 2, [p, q, o] = turn === 0 ? [a, b, c] : turn === 1 ? [b, c, a] : [c, a, b], m = mul(add(p, q), .5); return { turn, kids: [go(p, m, o, deep + 1), go(m, q, o, deep + 1)] };
  };
  return go(t.a, t.b, t.c, 0);
}
const partAt = (root, v, w) => { let l = [1 - v - w, v, w]; while (typeof root === 'object') { const [p, q, o] = root.turn === 0 ? l : root.turn === 1 ? [l[1], l[2], l[0]] : [l[2], l[0], l[1]]; if (p >= q) { l = [p - q, 2 * q, o]; root = root.kids[0]; } else { l = [2 * p, q - p, o]; root = root.kids[1]; } } return root; };
// A scene with more triangles than patches: large triangles are cut and small ones gathered, so that what lies in one cell of a grid, on one surface and facing about the same way, trades light as one patch
function gather(tris, size, patches) {
  const face = (n) => { let k = 0; for (let i = 1; i < 3; i++) if (Math.abs(n[i]) > Math.abs(n[k]) + 1e-6) k = i; return k * 2 + (n[k] < 0 ? 1 : 0); };
  const make = (h) => {
    const out = [], root = tris.map((t) => halve(t, h, out)), of = new Uint32Array(out.length), group = new Uint32Array(out.length), at = new Map(); tris.forEach((t, i) => { const go = (r) => { if (typeof r === 'object') r.kids.forEach(go); else of[r] = i; }; go(root[i]); });
    out.forEach((p, i) => { const t = tris[of[i]]; let id = t.surface * 12 + face(t.n) * 2 + (t.back ? 1 : 0); for (let k = 0; k < 3; k++) id = id * 4096 + Math.min(4095, Math.max(0, Math.floor(((p[0][k] + p[1][k] + p[2][k]) / 3 + size) / h))); let g = at.get(id); if (g === undefined) at.set(id, g = at.size); group[i] = g; });
    return { out, root, of, group, n: at.size };
  };
  let lo = size / 1500, hi = size * 2, best = make(hi); if (best.n > MAX_PATCHES * 2) throw new Error('This scene has too many separate parts for soft light.');
  for (let i = 0; i < 12 && hi / lo > 1.03; i++) { const h = Math.sqrt(lo * hi); if (tris.reduce((n, t) => n + 2 * t.area / (h * h), 0) > patches * 8) { lo = h; continue; } const x = make(h); if (x.n <= patches && x.out.length <= tris.length + patches * 10) { hi = h; best = x; } else lo = h; }
  return best;
}

/** Cuts the surfaces into patches and passes the light on, bounce by bounce, until little is left. A scene with more than MAX_PATCHES triangles is worked out with less detail: neighbours that face the same way trade light together. reduced says so. coarse lists the surfaces that give back only one triangle for each patch; their light is there to be laid on the drawn mesh, litMesh would show them with gaps.
 *  direct: light that reaches each patch straight from the lights and from what glows, indirect: by way of other surfaces. Three numbers a patch, per square metre. What leaves a patch is emit + color * (direct + indirect).
 *  residuals: the part of the light that met a surface which is still on its way after each bounce. energy: emitted, absorbed, escaped and remaining, which always add up. */
export function radiosity(scene, { patches = 600, iterations = 64, seed = 1, rays = 256, tolerance = 1e-4 } = {}) {
  if (!scene?.surfaces?.length) throw new Error('There is no surface to light.');
  patches = clamp(Math.round(patches), 1, MAX_PATCHES); iterations = clamp(Math.round(iterations), 0, 256); rays = clamp(Math.round(rays), 16, 1024);
  if (scene.surfaces.reduce((n, s) => n + s.mesh.idx.length / 3 * (s.double ? 2 : 1), 0) > MAX_FACES) throw new Error(`This scene is too detailed for soft light: more than ${MAX_FACES} faces.`);
  const tris = []; let size = 0;
  scene.surfaces.forEach((s, surface) => {
    const color = three(s.color, .8), emit = three(s.emit); if (color.some((x) => x > 1)) throw new Error('A surface cannot give back more light than it gets: colours go from 0 to 1.');
    for (let t = 0; t < s.mesh.idx.length / 3; t++) { const [a, b, c] = triangle(s.mesh, t), n = cross(sub(b, a), sub(c, a)), area = len(n) / 2; if (!(area > 1e-14)) continue; size = Math.max(size, ...[...a, ...b, ...c].map(Math.abs)); const x = { a, b, c, n: norm(n), area, color, emit, surface, tri: t, twin: -1, back: false }; tris.push(x); if (s.double) { x.twin = tris.length; tris.push({ ...x, b: c, c: b, n: mul(x.n, -1), twin: tris.length - 1, back: true }); } }
  });
  if (!tris.length) throw new Error('There is no surface to light.');
  const list = [], many = tris.length > MAX_PATCHES; let where, group = null;
  if (many) { const g = gather(tris, size, patches); g.out.forEach(([a, b, c], i) => list.push({ t: g.of[i], a, b, c })); group = g.group; where = (h) => partAt(g.root[h.i], clamp(h.v), clamp(h.w)); }
  else {
    // Every triangle in n * n equal parts; the longest edges are cut first, as far as the number of patches allows
    const side = tris.map((t) => Math.max(len(sub(t.b, t.a)), len(sub(t.c, t.b)), len(sub(t.a, t.c)))), most = side.reduce((a, b) => Math.max(a, b)), cuts = (h) => side.map((s) => Math.max(1, Math.ceil(s / h - 1e-9))), sum = (l) => l.reduce((a, n) => a + n * n, 0);
    let lo = most / 64, hi = most; for (let i = 0; i < 40; i++) { const h = (lo + hi) / 2; if (sum(cuts(h)) <= patches) hi = h; else lo = h; }
    const parts = cuts(hi), first = [];
    tris.forEach((t, i) => { first.push(list.length); const n = parts[i], at = (x, y) => add(t.a, add(mul(sub(t.b, t.a), x / n), mul(sub(t.c, t.a), y / n))); for (let y = 0; y < n; y++) for (let x = 0; x < n - y; x++) { list.push({ t: i, a: at(x, y), b: at(x + 1, y), c: at(x, y + 1) }); if (x < n - y - 1) list.push({ t: i, a: at(x + 1, y + 1), b: at(x, y + 1), c: at(x + 1, y) }); } });
    where = (h) => { const n = parts[h.i], v = clamp(h.v, 0, 1 - 1e-12) * n, w = clamp(h.w, 0, 1 - 1e-12) * n, y = Math.min(n - 1, Math.floor(w)), x = Math.min(n - 1 - y, Math.floor(v)); return first[h.i] + y * (2 * n - y) + 2 * x + (v - x + w - y > 1 && x < n - y - 1 ? 1 : 0); };
  }
  // list holds the pieces that are handed back, a patch is one piece or the pieces gathered in `has`
  if (!group) group = Uint32Array.from(list, (_, i) => i);
  const own = Float64Array.from(list, (p) => len(cross(sub(p.b, p.a), sub(p.c, p.a))) / 2), n = group.reduce((a, g) => Math.max(a, g + 1), 0), has = Array.from({ length: n }, () => []), area = new Float64Array(n); group.forEach((g, i) => { has[g].push(i); area[g] += own[i]; });
  const hit = tree(tris), r = rng(seed), tiny = Math.max(size, 1e-6) * 1e-6, face = (g) => tris[list[has[g][0]].t], normal = (p) => tris[p.t].n;
  // Of a sheet with two sides the ray meets the one that faces it
  const meet = (o, d, max) => { const h = hit(o, d, tiny, max); if (h && !h.front && tris[h.i].twin >= 0) return { ...h, i: tris[h.i].twin, v: h.w, w: h.v, front: true }; return h; };
  const inside = (p, u, v) => { if (u + v > 1) { u = 1 - u; v = 1 - v; } return add(p.a, add(mul(sub(p.b, p.a), u), mul(sub(p.c, p.a), v))); };
  // The piece at part x of the area of a patch, x from 0 to 1
  const pick = (g, x) => { const l = has[g]; if (l.length === 1) return list[l[0]]; let left = x * area[g]; for (const i of l) { left -= own[i]; if (left < 0) return list[i]; } return list[l.at(-1)]; };

  // Straight light of small lamps: how much of the lamp's view a piece fills, times the part of it that is not in shadow
  const direct = new Float64Array(n * 3), emitted = [0, 0, 0], start = new Float64Array(n * 3), total = new Float64Array(n * 3), beam = new Float64Array(list.length * 3), grid = many ? 2 : 4;
  for (const l of scene.lights || []) {
    if (!Array.isArray(l.pos) || l.pos.length !== 3 || !l.pos.every(Number.isFinite)) throw new Error('A light needs a place.');
    const power = three(l.power), share = new Float64Array(list.length); let all = 0; for (let k = 0; k < 3; k++) emitted[k] += power[k];
    list.forEach((p, i) => { const s = solidAngle(l.pos, p.a, p.c, p.b); if (!(s > 0)) return; let seen = 0; for (let k = 0; k < grid * grid; k++) { const q = inside(p, ((k % grid) + r()) / grid, (Math.floor(k / grid) + r()) / grid), d = sub(q, l.pos), far = len(d); if (far > tiny * 4 && !hit(l.pos, mul(d, 1 / far), tiny, far - tiny * 4, true)) seen++; } share[i] = s / (4 * Math.PI) * seen / (grid * grid); all += share[i]; });
    list.forEach((_, i) => { for (let k = 0; k < 3; k++) { const x = power[k] * share[i] / Math.max(1, all); beam[i * 3 + k] += x; start[group[i] * 3 + k] += x; } });
  }
  // How much light goes from patch to patch: rays from each one, then both ways made equal. links hold the exchange in square metres.
  const pairs = new Map(), open = new Float64Array(n);
  for (let i = 0; i < n; i++) {
    const one = has[i].length === 1; let up = normal(list[has[i][0]]), x = null, y = null; const turn = () => { x = norm(cross(Math.abs(up[1]) < .9 ? [0, 1, 0] : [1, 0, 0], up)); y = cross(up, x); }; turn(); const a = r(), b = r(), c = r(), e = r(), g = one ? 0 : r(); let reached = 0;
    for (let k = 0; k < rays; k++) {
      const p = one ? list[has[i][0]] : pick(i, (k * .8191725133961645 + g) % 1); if (!one && normal(p) !== up) { up = normal(p); turn(); }
      const u = (k + a) / rays, f = 2 * Math.PI * ((k * .6180339887498949 + b) % 1), s = Math.sqrt(u), d = add(add(mul(x, s * Math.cos(f)), mul(y, s * Math.sin(f))), mul(up, Math.sqrt(1 - u)));
      const h = meet(add(inside(p, (k * .7548776662466927 + c) % 1, (k * .5698402909980532 + e) % 1), mul(up, tiny)), d, Infinity); if (!h || !h.front) continue;
      const j = group[where(h)]; if (j === i && one) continue; reached++; const id = Math.min(i, j) * n + Math.max(i, j); pairs.set(id, (pairs.get(id) || 0) + area[i] / rays / 2);
    }
    open[i] = reached / rays;
  }
  const m = pairs.size, A = new Uint32Array(m), B = new Uint32Array(m), K = new Float64Array(m); { let i = 0; for (const [id, x] of pairs) { A[i] = Math.floor(id / n); B[i] = id % n; K[i++] = x; } }
  const sums = () => { const s = new Float64Array(n); for (let i = 0; i < m; i++) { s[A[i]] += K[i]; s[B[i]] += K[i]; } for (let i = 0; i < n; i++) s[i] /= area[i]; return s; };
  // Where no own ray met anything, what others found stays
  for (let k = 0; k < 12; k++) { const s = sums(), f = s.map((x, i) => x > 0 && open[i] > 0 ? Math.sqrt(open[i] / x) : 1); for (let i = 0; i < m; i++) K[i] *= f[A[i]] * f[B[i]]; }
  // A patch never hands on more than it has
  { const s = sums(); for (let i = 0; i < m; i++) K[i] /= Math.max(1, s[A[i]], s[B[i]]); } const given = sums();

  // flux is the light leaving a patch and still on its way
  let flux = new Float64Array(n * 3); const absorbed = [0, 0, 0], escaped = [0, 0, 0], residuals = [], tint = has.map((_, i) => face(i).color);
  const land = (arrive, into) => { const next = new Float64Array(n * 3); for (let i = 0; i < n; i++) for (let k = 0; k < 3; k++) { const x = arrive[i * 3 + k]; into[i * 3 + k] += x; next[i * 3 + k] = x * tint[i][k]; absorbed[k] += x * (1 - tint[i][k]); } return next; };
  const pass = (from) => { const to = new Float64Array(n * 3); for (let k = 0; k < 3; k++) { for (let i = 0; i < m; i++) { const f = K[i], a = A[i], b = B[i]; to[b * 3 + k] += from[a * 3 + k] * f / area[a]; to[a * 3 + k] += from[b * 3 + k] * f / area[b]; } for (let i = 0; i < n; i++) escaped[k] += from[i * 3 + k] * (1 - given[i]); } return to; };
  for (let k = 0; k < 3; k++) { let landed = 0; for (let i = 0; i < n; i++) landed += start[i * 3 + k]; escaped[k] += emitted[k] - landed; }

  // What glows is often small, and few rays would find it. So its first light is worked out from the glowing triangles themselves, with the shadows that others throw.
  const glowing = new Map(); list.forEach((p, i) => { const t = tris[p.t]; if (!t.emit.some((x) => x > 0)) return; if (!glowing.has(t.surface)) glowing.set(t.surface, []); glowing.get(t.surface).push(i); });
  const work = 500000, tested = [...glowing.values()].reduce((a, l) => a + l.length, 0) * n;
  for (const [surface, l] of glowing) {
    const emit = scene.surfaces[surface].emit, sum = new Float64Array(l.length + 1); l.forEach((i, k) => { sum[k + 1] = sum[k] + own[i]; }); const whole = sum[l.length], share = new Float64Array(n), room = Math.max(8, Math.floor(work * l.length / tested)), few = l.length > room, spots = few ? 1 : clamp(Math.floor(work / tested), 1, 4); let landed = 0, seen = 0, away = 0;
    for (let i = 0; i < n; i++) {
      const wide = Math.sqrt(area[i]); let got = 0;
      const from = (j, q, weight, o, up, times) => { const z = list[j], t = tris[z.t]; if (dot(sub(o, z.a), t.n) <= 0) return; const f = reach(o, up, z.a, z.b, z.c); if (!(f > 0)) return; const u = inside(z, (q * .7548776662466927 + r()) % 1, (q * .5698402909980532 + r()) % 1), d = sub(u, o), far = len(d); if (far > tiny * 8) { const h = hit(add(o, mul(up, tiny)), mul(d, 1 / far), tiny, far - tiny * 4, true); if (h) return; } got += f * weight / times; };
      const spot = (q, times, use) => { const p = pick(i, (q + r()) / times), a = (q * .7548776662466927 + .5) % 1, b = (q * .5698402909980532 + .5) % 1; use(inside(p, a, b), normal(p), times); };
      if (few) { const shift = r(); let k = 0; const p = []; spot(0, 1, (o, up) => p.push(o, up)); for (let q = 0; q < room; q++) { const x = (q + shift) / room * whole; while (k < l.length - 1 && sum[k + 1] <= x) k++; if (group[l[k]] !== i || has[i].length > 1) from(l[k], q, whole / room / own[l[k]], p[0], p[1], 1); } }
      else for (const j of l) { if (group[j] === i && has[i].length === 1) continue; const near = len(sub(list[j].a, list[has[i][0]].a)) < 3 * (wide + Math.sqrt(own[j])), times = near ? spots * 4 : spots; for (let q = 0; q < times; q++) spot(q, times, (o, up) => from(j, q, 1, o, up, times)); }
      share[i] = got * area[i] / whole; landed += share[i];
    }
    for (const i of l) { seen += own[i] * open[group[i]]; away += own[i]; }
    // From a closed room nothing gets away; anywhere never more lands than was given
    const fit = landed > 0 && (landed > 1 || seen >= away * (1 - 1e-9)) ? 1 / landed : 1;
    for (let k = 0; k < 3; k++) { const power = emit?.[k] ? emit[k] * whole : 0; emitted[k] += power; escaped[k] += power * (1 - landed * fit); for (let i = 0; i < n; i++) start[i * 3 + k] += power * share[i] * fit; }
  }
  // The light that met anything at all: of a far sun that is little, and what is still on its way is measured against it
  const met = [0, 1, 2].map((k) => { let s = 0; for (let i = k; i < n * 3; i += 3) s += start[i]; return s; }); flux = land(start, direct);
  const left = () => [0, 1, 2].map((k) => { let s = 0; for (let i = k; i < n * 3; i += 3) s += flux[i]; return s; }), rest = () => Math.max(...left().map((x, k) => met[k] > 0 ? x / met[k] : 0));
  residuals.push(rest()); while (residuals.length <= iterations && residuals.at(-1) > tolerance) { flux = land(pass(flux), total); residuals.push(rest()); }
  // What is handed back: every piece, so that a surface is covered without gaps. A surface whose small triangles were gathered gives one triangle for each patch instead, the largest, with the area of all.
  const made = new Map(), faces = new Map(), patchesOf = new Map(); for (const t of tris) if (!t.back) faces.set(t.surface, (faces.get(t.surface) || 0) + 1); for (let g = 0; g < n; g++) patchesOf.set(face(g).surface, (patchesOf.get(face(g).surface) || 0) + 1);
  const coarse = new Set([...faces.keys()].filter((k) => many && patchesOf.get(k) < faces.get(k))), give = []; list.forEach((p, i) => { const g = group[i]; if (!coarse.has(tris[p.t].surface)) give.push([i, own[i]]); else if (!made.has(g)) { made.set(g, give.length); give.push([i, area[g]]); } else if (own[give[made.get(g)][0]] < own[i]) give[made.get(g)][0] = i; });
  // A lamp lights each piece by itself, all other light is even over a patch
  const straight = new Float32Array(give.length * 3), round = new Float32Array(give.length * 3), lamps = new Float64Array(n * 3); list.forEach((_, i) => { for (let k = 0; k < 3; k++) lamps[group[i] * 3 + k] += beam[i * 3 + k]; });
  give.forEach(([i], q) => { const g = group[i], all = coarse.has(tris[list[i].t].surface); for (let k = 0; k < 3; k++) { straight[q * 3 + k] = all ? direct[g * 3 + k] / area[g] : beam[i * 3 + k] / own[i] + Math.max(0, direct[g * 3 + k] - lamps[g * 3 + k]) / area[g]; round[q * 3 + k] = total[g * 3 + k] / area[g]; } });
  return { direct: straight, indirect: round, residuals, converged: residuals.at(-1) <= tolerance, reduced: many, coarse: [...coarse], key: key(scene), energy: { emitted, absorbed, escaped, remaining: left() }, patches: give.map(([i, area_]) => { const p = list[i], t = tris[p.t]; return { a: p.a, b: p.b, c: p.c, n: t.n, area: area_, surface: t.surface, tri: t.tri, back: t.back, color: t.color, emit: t.emit }; }) };
}
/** The mean light on one surface: {direct, indirect}, three numbers each. */
export function onSurface(result, surface) { const d = [0, 0, 0], e = [0, 0, 0]; let all = 0; result.patches.forEach((p, i) => { if (p.surface !== surface) return; all += p.area; for (let k = 0; k < 3; k++) { d[k] += result.direct[i * 3 + k] * p.area; e[k] += result.indirect[i * 3 + k] * p.area; } }); return { direct: mul(d, 1 / (all || 1)), indirect: mul(e, 1 / (all || 1)) }; }
/** The patches of one surface (or all) as a mesh with light: three linear numbers a corner, evened out between neighbours. mode: 'both', 'direct' or 'indirect'. With shown, colour and own light are worked in. */
export function litMesh(result, surface = null, { mode = 'both', shown = true } = {}) {
  const pos = [], nor = [], uv = [], idx = [], light = [], at = new Map(), use = result.patches.map((p, i) => [p, i]).filter(([p]) => surface === null || p.surface === surface);
  const value = (p, i) => [0, 1, 2].map((k) => { const x = (mode !== 'indirect' ? result.direct[i * 3 + k] : 0) + (mode !== 'direct' ? result.indirect[i * 3 + k] : 0); return shown ? p.emit[k] + p.color[k] * x : x; });
  const spot = (p, q) => `${p.surface} ${p.back} ${q.map((x) => Math.round(x * 1e5))} ${p.n.map((x) => Math.round(x * 20))}`;
  for (const [p, i] of use) for (const q of [p.a, p.b, p.c]) { const k = spot(p, q), s = at.get(k) ?? at.set(k, [0, 0, 0, 0]).get(k); value(p, i).forEach((x, j) => { s[j] += x * p.area; }); s[3] += p.area; }
  for (const [p] of use) for (const q of [p.a, p.b, p.c]) { const s = at.get(spot(p, q)); idx.push(pos.length / 3); pos.push(...q); nor.push(...p.n); uv.push(0, 0); light.push(s[0] / s[3], s[1] / s[3], s[2] / s[3]); }
  return { pos: Float32Array.from(pos), nor: Float32Array.from(nor), uv: Float32Array.from(uv), idx: Uint32Array.from(idx), groups: [{ start: 0, count: idx.length, mat: 0 }], light: Float32Array.from(light) };
}
