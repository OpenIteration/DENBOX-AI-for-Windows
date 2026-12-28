// A starter scene: a map of a mountain lake, cut from sheets of colored paper. Every sheet is one contour step and one object, so any step can be recolored, moved or taken off.
// The land is a formula, height(x, z). Change it, STEPS or ROUTE, and the sheets, the trail, the trees and the walk follow. Pure data: the same every time.
import { apply, emptyScene, makeAsset, packMesh } from './model.mjs';
import { encodePNG } from './codec.mjs';
import { finish, texture } from './looks.mjs';
import { rng, clamp, mix } from './math.mjs';
import { normals } from './mesh.mjs';

const TAU = 2 * Math.PI, r5 = x => { const y = Math.round(x * 1e5) / 1e5; return y === 0 ? 0 : y; }, tidy = p => p.map(r5);

// ---- The land ----
const W = .42, D = .30;   // the size of the map in metres
// [name, the height where this sheet begins, how thick it is, color], from the bottom up
const STEPS = [
  ['Deep water', -9, .003, [.08, .27, .37]], ['Water', -.52, .003, [.16, .43, .52]], ['Shallows', -.24, .003, [.47, .70, .69]], ['Shore', 0, .0044, [.95, .87, .72]],
  ['Meadow 100 m', .10, .0050, [.76, .77, .55]], ['Meadow 200 m', .20, .0050, [.61, .68, .46]], ['Woods 300 m', .31, .0054, [.44, .56, .39]], ['Woods 400 m', .42, .0058, [.29, .42, .33]],
  ['Heath 500 m', .53, .0064, [.88, .71, .44]], ['Heath 600 m', .64, .0070, [.86, .55, .34]], ['Rock 700 m', .75, .0076, [.73, .39, .30]], ['Rock 800 m', .86, .0082, [.52, .29, .28]], ['Snow 900 m', .97, .0088, [.90, .90, .89]], ['Snow 1000 m', 1.10, .0088, [.98, .965, .93]],
];
const LAKE = [.062, .052], ROUTE = [[-.0075, .066], [-.026, .078], [-.060, .080], [-.098, .066], [-.112, .036], [-.092, .012], [-.050, .014], [-.022, -.004], [-.030, -.028], [-.054, -.038], [-.066, -.056]];
const hill = (x, z, a, b, wide, deep = wide) => Math.exp(-(((x - a) / wide) ** 2) - ((z - b) / deep) ** 2);
// The distance to a line through points
const away = (x, z, line) => Math.min(...line.slice(1).map((b, i) => { const a = line[i], u = b[0] - a[0], v = b[1] - a[1], t = clamp(((x - a[0]) * u + (z - a[1]) * v) / (u * u + v * v)); return Math.hypot(x - a[0] - u * t, z - a[1] - v * t); }));
const RIVER = curved([[.070, .058], [.104, .072], [.126, .092], [.124, .114], [.140, .134], [.144, .158], [.128, .190], [.150, .240], [.140, .300]], 6);
function height(x, z) {
  const u = x + .006 * Math.sin(z * 58 + 1) + .003 * Math.sin(z * 131), v = z + .006 * Math.sin(x * 49 + 2) + .003 * Math.sin(x * 117 + 1);
  const land = .15 + 1.02 * hill(u, v, -.076, -.054, .062, .054) + .30 * hill(u, v, -.020, -.094, .070, .045) + .56 * hill(u, v, .122, -.082, .056, .048) + .30 * hill(u, v, -.158, .070, .052, .060) + .13 * hill(u, v, .205, .020, .050, .060) + .17 * hill(u, v, -.040, -.030, .020, .016) + .15 * hill(u, v, -.118, -.046, .020, .018) - .16 * hill(u, v, -.082, -.012, .016, .022) - .14 * hill(u, v, -.036, -.072, .014, .018) + .10 * hill(u, v, .150, -.060, .018, .014) + .022 * Math.sin(u * 47 + v * 31) + .016 * Math.sin(u * 83 - v * 67 + 2);
  return land - 1.02 * hill(u, v, ...LAKE, .056, .040) - .30 * hill(u, v, .020, .030, .030, .022) - .30 * hill(u, v, .113, .090, .016, .012) - .42 * Math.exp(-((away(u, v, RIVER) / .0085) ** 2));
}
const HOUSES = [[-.052, .112, 24, .015, .020, .0085], [-.026, .122, -18, .013, .016, .0075], [-.078, .124, 62, .013, .017, .0080], [-.104, .122, 8, .011, .014, .0070]];   // [x, z, turned, wide, deep, high]
/** The land around the map, for the drawing under it: the same hills, and a few more beyond the edge. */
const around = (x, z) => height(x, z) + .42 * hill(x, z, -.33, .20, .11, .10) + .36 * hill(x, z, .34, .19, .10, .12) + .40 * hill(x, z, -.30, -.17, .09, .11) + .34 * hill(x, z, .03, -.27, .15, .08) + .40 * hill(x, z, .34, -.16, .10, .10) + .16 * hill(x, z, .02, .29, .12, .06);
/** How high the paper is at a place. */
const top = (x, z) => { const h = height(x, z); return STEPS.reduce((y, s) => h >= s[1] ? y + s[2] : y, 0); };

// ---- Scissors: a flat shape from a formula ----
// The outlines of the places in a rectangle where f(x, z) > 0, as closed loops with the paper on their left. The rectangle cuts them off cleanly.
function outlines(f, w, d, step, gap) {
  const n = Math.round(w / step), m = Math.round(d / step), px = i => (clamp(i - 1, 0, n) / n - .5) * w, pz = j => (clamp(j - 1, 0, m) / m - .5) * d, wide = n + 3, val = [];
  for (let j = 0; j < m + 3; j++) for (let i = 0; i < wide; i++) val.push(i && j && i < n + 2 && j < m + 2 ? f(px(i), pz(j)) || 1e-9 : -1);
  const next = new Map(), spot = new Map(), loops = [];
  for (let j = 0; j < m + 2; j++) for (let i = 0; i < n + 2; i++) {
    const c = [[i, j], [i + 1, j], [i + 1, j + 1], [i, j + 1]], cross = [];
    c.forEach((a, k) => { const b = c[(k + 1) % 4], va = val[a[1] * wide + a[0]], vb = val[b[1] * wide + b[0]]; if (va > 0 === vb > 0) return; const key = [a[1] * wide + a[0], b[1] * wide + b[0]].sort((p, q) => p - q).join(), t = va / (va - vb); spot.set(key, [mix(px(a[0]), px(b[0]), t), mix(pz(a[1]), pz(b[1]), t)]); cross.push([key, va > 0]); });
    cross.forEach(([key, out], k) => { if (out) next.set(key, cross[(k + 1) % cross.length][0]); });
  }
  while (next.size) {
    const all = []; let key = next.keys().next().value; while (next.has(key)) { all.push(spot.get(key)); const to = next.get(key); next.delete(key); key = to; }
    // Points that are too close go, but never a corner of the rectangle
    const corner = p => Math.abs(Math.abs(p[0]) - w / 2) < 1e-7 && Math.abs(Math.abs(p[1]) - d / 2) < 1e-7, near = (a, b, l) => Math.hypot(a[0] - b[0], a[1] - b[1]) < l, loop = [];
    for (const p of all) { const q = loop.at(-1); if (!q || !near(p, q, gap)) loop.push(p); else if (corner(p) && !corner(q)) loop[loop.length - 1] = p; }
    while (loop.length > 3 && near(loop[0], loop.at(-1), gap * .6)) { if (corner(loop.at(-1))) loop.shift(); else loop.pop(); }
    // Two soft passes take the steps of the grid out of the line; the cut at the edge of the map stays straight
    const fixed = p => Math.abs(Math.abs(p[0]) - w / 2) < 1e-7 || Math.abs(Math.abs(p[1]) - d / 2) < 1e-7;
    for (let k = 0; k < 2; k++) { const old = loop.map(p => [...p]); old.forEach((p, i) => { const a = old[(i + old.length - 1) % old.length], b = old[(i + 1) % old.length]; if (!fixed(p) && !fixed(a) && !fixed(b)) loop[i] = [p[0] * .5 + (a[0] + b[0]) * .25, p[1] * .5 + (a[1] + b[1]) * .25]; }); }
    // On a straight stretch the points between its ends say nothing
    for (let i = loop.length - 1; i >= 0 && loop.length > 8; i--) { const a = loop[(i + loop.length - 1) % loop.length], p = loop[i], b = loop[(i + 1) % loop.length], s = Math.hypot(b[0] - a[0], b[1] - a[1]); if (!corner(p) && s && Math.abs(turn(a, p, b)) / s < 1.5e-7 && (p[0] - a[0]) * (b[0] - p[0]) + (p[1] - a[1]) * (b[1] - p[1]) > 0) loop.splice(i, 1); }
    if (loop.length > 7 && Math.abs(size(loop)) > 1e-5) loops.push(loop);
  }
  return loops;
}
const size = l => l.reduce((s, a, i) => { const b = l[(i + 1) % l.length]; return s + a[0] * b[1] - b[0] * a[1]; }, 0) / 2, turn = (a, b, c) => (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]);
const within = (p, l) => l.reduce((s, a, i) => { const b = l[(i + 1) % l.length]; return a[1] > p[1] !== b[1] > p[1] && p[0] < (b[0] - a[0]) * (p[1] - a[1]) / (b[1] - a[1]) + a[0] ? !s : s; }, false);
// An outline with holes as triangles. Points are [x, z, number]. Each hole is joined to the outline by a cut, then corners are clipped off one by one.
function fill(outer, holes) {
  let ring = [...outer]; const right = h => h.reduce((m, p, i) => p[0] > h[m][0] ? i : m, 0), out = [];
  for (const h of [...holes].sort((a, b) => b[right(b)][0] - a[right(a)][0])) {
    const at = right(h), p = h[at], meets = (a, b) => turn(a, b, p) * turn(a, b, a) < 0, all = [ring, ...holes], clear = q => all.every(l => l.every((a, i) => { const b = l[(i + 1) % l.length]; return [a, b].some(e => e[2] === p[2] || e[2] === q[2]) || !(turn(p, q, a) > 0 !== turn(p, q, b) > 0 && turn(a, b, p) > 0 !== turn(a, b, q) > 0); }));
    const to = ring.map((q, i) => [Math.hypot(q[0] - p[0], q[1] - p[1]), i]).sort((a, b) => a[0] - b[0]).find(([, i]) => { const q = ring[i], a = ring[(i + ring.length - 1) % ring.length], b = ring[(i + 1) % ring.length], open = turn(a, q, b) > 0 ? turn(a, q, p) > 0 && turn(q, b, p) > 0 : turn(a, q, p) > 0 || turn(q, b, p) > 0; return open && clear(q); })[1];
    ring = [...ring.slice(0, to + 1), ...h.slice(at), ...h.slice(0, at + 1), ...ring.slice(to)];
  }
  for (let i = 0, idle = 0; ring.length > 3 && idle <= ring.length;) {
    const n = ring.length; i %= n; const a = ring[(i + n - 1) % n], b = ring[i], c = ring[(i + 1) % n], lo = Math.min(a[0], b[0], c[0]), hi = Math.max(a[0], b[0], c[0]);
    if (turn(a, b, c) > 1e-13 && !ring.some(p => p[0] >= lo && p[0] <= hi && p[2] !== a[2] && p[2] !== b[2] && p[2] !== c[2] && turn(a, b, p) >= 0 && turn(b, c, p) >= 0 && turn(c, a, p) >= 0)) { out.push([a[2], b[2], c[2]]); ring.splice(i, 1); idle = 0; i++; } else { i++; idle++; }
  }
  out.push(ring.map(p => p[2])); return out;
}
/** A sheet, thick from y = 0 up, with a small bevel that catches the light, or an edge as round as round says. grain: metres before its pattern repeats. */
function sheet(f, w, d, thick, { step = .0036, gap = .0024, bevel = .0005, round = 1, grain = .16 } = {}) {
  const loops = outlines(f, w, d, step, gap), pos = [], nor = [], uv = [], idx = [], put = (x, y, z, n, v = 0) => { pos.push(x, y, z); nor.push(...n); uv.push(x / grain, v || z / grain); return pos.length / 3 - 1; };
  let count = 0; const lines = loops.map(l => l.map((p, i) => {
    const way = (a, b) => { const x = b[0] - a[0], z = b[1] - a[1], s = Math.hypot(x, z); return [z / s, -x / s]; }, a = way(l[(i + l.length - 1) % l.length], p), b = way(p, l[(i + 1) % l.length]), m = [a[0] + b[0], a[1] + b[1]], s = Math.hypot(...m) || 1, mid = m.map(v => v / s), sharp = a[0] * b[0] + a[1] * b[1] < .72, far = bevel * Math.min(1.5, 2 / s);
    return { p, before: sharp ? a : mid, after: sharp ? b : mid, inner: [p[0] - mid[0] * far, p[1] - mid[1] * far, count++] };
  }));
  // Top and underside
  for (const [y, up] of [[thick, 1], [0, -1]]) { const k = pos.length / 3; for (const l of lines) for (const q of l) { const [x, z] = up > 0 ? q.inner : q.p; put(x, y, z, [0, up, 0]); }
    lines.forEach((l, i) => { if (size(loops[i]) < 0) return; const holes = lines.filter((h, j) => size(loops[j]) < 0 && within(loops[j][0], loops[i]) && !loops.some((o, q) => q !== i && size(o) > 0 && size(o) < size(loops[i]) && within(loops[j][0], o))); for (const [a, b, c] of fill(...[l, holes].map((v, n) => n ? v.map(h => h.map(q => q.inner)) : v.map(q => q.inner)))) idx.push(k + a, k + (up > 0 ? c : b), k + (up > 0 ? b : c)); }); }
  // The cut edge and its bevel
  for (const l of lines) l.forEach((a, i) => {
    const b = l[(i + 1) % l.length], rows = [[0, 0, 0], [thick - bevel, 0, 0]]; if (round < 2) rows.push([thick - bevel, 0, .5], [thick, 1, .5]); else for (let k = 0; k <= round; k++) { const v = k / round * TAU / 4; rows.push([thick - bevel + bevel * Math.sin(v), 1 - Math.cos(v), k / round]); }
    const side = (e, n) => rows.map(([y, inside, up]) => { const v = up * TAU / 4, x = mix(e.p[0], e.inner[0], inside), z = mix(e.p[1], e.inner[1], inside); return put(x, y, z, [n[0] * Math.cos(v), Math.sin(v), n[1] * Math.cos(v)], (z + y) / grain); });
    const s = side(a, a.after), t = side(b, b.before); for (let j = 0; j + 1 < rows.length; j++) if (rows[j][0] !== rows[j + 1][0]) idx.push(s[j], s[j + 1], t[j + 1], s[j], t[j + 1], t[j]);
  });
  return { pos: Float32Array.from(pos), nor: Float32Array.from(nor), uv: Float32Array.from(uv), idx: Uint32Array.from(idx), groups: [{ start: 0, count: idx.length, mat: 0 }] };
}
// Folded paper: a roof one metre wide, high and long, with a sharp ridge. An object's size makes it fit.
function fold() {
  const a = [-.5, 0], b = [.5, 0], c = [0, 1], pos = [], nor = [], uv = [], idx = [], face = (points, n) => { const k = pos.length / 3, l = Math.hypot(...n); for (const p of points) { pos.push(...p); nor.push(...n.map(v => v / l)); uv.push((p[0] + p[2]) * .1, (p[1] + p[2]) * .1); } for (let i = 2; i < points.length; i++) idx.push(k, k + i - 1, k + i); };
  face([[...a, .5], [...b, .5], [...c, .5]], [0, 0, 1]); face([[...b, -.5], [...a, -.5], [...c, -.5]], [0, 0, -1]); for (const [p, q, n] of [[b, c, [1, .5, 0]], [c, a, [-1, .5, 0]], [a, b, [0, -1, 0]]]) face([[...p, .5], [...p, -.5], [...q, -.5], [...q, .5]], n);
  return { pos: Float32Array.from(pos), nor: Float32Array.from(nor), uv: Float32Array.from(uv), idx: Uint32Array.from(idx), groups: [{ start: 0, count: idx.length, mat: 0 }] };
}
// A closed form from points and faces of 3 or 4 corners. Faces that meet at a wide angle look round. parts: how many faces each finish gets.
function solid(points, faces, crease = 40, parts = [faces.length]) {
  const pos = [], uv = [], idx = [], ends = []; for (const p of points) { pos.push(...p); uv.push((p[0] + p[2]) / .1, (p[1] + p[2]) / .1); }
  faces.forEach((f, i) => { for (let k = 2; k < f.length; k++) idx.push(f[0], f[k - 1], f[k]); ends[i] = idx.length; });
  let last = 0, start = 0; const groups = parts.map((n, mat) => { last += n; const g = { start, count: ends[last - 1] - start, mat }; start = ends[last - 1]; return g; });
  return normals({ pos: Float32Array.from(pos), nor: new Float32Array(pos.length), uv: Float32Array.from(uv), idx: Uint32Array.from(idx), groups }, crease);
}
// A flat piece with straight edges, standing: points [x, y] go round to the left, z is its thickness.
function plate(points, thick, crease = 20) { const n = points.length, ring = points.map((_, i) => i); return solid([1, -1].flatMap(k => points.map(p => [...p, k * thick / 2])), [ring, ring.map(i => 2 * n - 1 - i), ...ring.map(i => [i, n + i, n + (i + 1) % n, (i + 1) % n])], crease); }
// A pennant that the wind has bent
function pennant(long, high, wave, thick = .0004, n = 18) {
  const points = [], faces = []; for (let i = 0; i <= n; i++) { const u = i / n, h = high / 2 * (1 - u * .94), z = wave * Math.sin(u * 5.6) * Math.min(1, u * 2.2); for (const [y, k] of [[-h, 1], [h, 1], [h, -1], [-h, -1]]) points.push([u * long, y, z + k * thick / 2]); }
  for (let i = 0; i < n; i++) for (let k = 0; k < 4; k++) { const a = i * 4 + k, b = i * 4 + (k + 1) % 4; faces.push([a, a + 4, b + 4, b]); } faces.push([0, 1, 2, 3], [n * 4 + 3, n * 4 + 2, n * 4 + 1, n * 4]); return solid(points, faces);
}
// An open boat: a flared hull, a rim and a floor inside. The floor has its own finish.
function hull(long, wide, high, n = 36) {
  const rings = [[.80, .50, 0], [.92, .82, .45], [1, 1, 1], [.90, .80, 1], [.84, .72, .62]], points = [], faces = [], at = (r, i) => r * n + i % n;
  for (const [a, b, y] of rings) for (let i = 0; i < n; i++) { const v = -i / n * TAU, x = Math.cos(v), s = Math.sin(v); points.push([x * a * long / 2, y * high + (y > .5 ? .0009 * x * x * x * x : 0), Math.sign(s) * Math.abs(s) ** 1.45 * b * wide / 2]); }
  for (let r = 0; r + 1 < rings.length; r++) for (let i = 0; i < n; i++) faces.push([at(r, i), at(r, i + 1), at(r + 1, i + 1), at(r + 1, i)]); faces.push(Array.from({ length: n }, (_, i) => n - 1 - i)); const outside = faces.length; faces.push(Array.from({ length: n }, (_, i) => at(4, i))); return solid(points, faces, 38, [outside, 1]);
}
// The plan on the table: height lines of the land around the map in thin ink, a frame and a scale. Returns a picture of w by h metres.
function plan(w, d, midZ, wide) {
  const tall = Math.round(wide * d / w), out = new Uint8Array(wide * tall * 4).fill(255), cell = 4, nx = Math.ceil(wide / cell) + 1, m = w / wide, grid = [];
  for (let j = 0; j <= Math.ceil(tall / cell); j++) for (let i = 0; i < nx; i++) grid.push(around((i * cell / wide - .5) * w, (j * cell / tall - .5) * d + midZ));
  const land = (x, y) => { const i = Math.floor(x / cell), j = Math.floor(y / cell), a = x / cell - i, b = y / cell - j, k = j * nx + i; return mix(mix(grid[k], grid[k + 1] ?? grid[k], a), mix(grid[k + nx] ?? grid[k], grid[k + nx + 1] ?? grid[k], a), b); };
  const frame = Math.round(.016 / m), line = 1.5;
  for (let y = 0; y < tall; y++) for (let x = 0; x < wide; x++) {
    const near = Math.min(x, y, wide - 1 - x, tall - 1 - y); let ink = clamp(1.6 - Math.abs(near - frame)) * .8;
    if (near > frame + 2) {
      const v = land(x, y), slope = Math.max(.0004, Math.hypot(land(Math.min(x + 1, wide - 1), y) - v, land(x, Math.min(y + 1, tall - 1)) - v)), water = v < 0, gap = water ? .16 : .05, k = Math.round(v / gap), main = k % 4 === 0 || k === 0;
      ink = Math.max(ink, clamp((main ? line : line * .62) + .4 - Math.abs(v - k * gap) / slope) * (main ? .85 : .5)); if (water) ink = Math.max(ink, .13);
    }
    if (ink > 0) { const o = (y * wide + x) * 4, c = [92, 112, 122]; for (let q = 0; q < 3; q++) out[o + q] = Math.round(mix(255, c[q], ink)); }
  }
  // The scale: ten centimetres in five parts
  const X = Math.round(.290 / m), Y = tall - frame - Math.round(.012 / m), part = Math.round(.020 / m), h = Math.round(.0028 / m);
  for (let y = -8; y <= h + 8; y++) for (let x = -10; x <= part * 5 + 10; x++) { const inside = y >= 0 && y <= h && x >= 0 && x <= part * 5, dark = inside && (y < 2 || y > h - 2 || x < 2 || x > part * 5 - 2 || Math.floor(x / part) % 2 === 0), o = ((Y + y) * wide + X + x) * 4; for (let q = 0; q < 3; q++) out[o + q] = dark ? [70, 84, 92][q] : 255; }
  return encodePNG(out, wide, tall);
}
// Shapes to cut out: above 0 is inside
const roundRect = (w, d, r) => (x, z) => { const a = Math.abs(x) - w / 2 + r, b = Math.abs(z) - d / 2 + r; return r - Math.hypot(Math.max(a, 0), Math.max(b, 0)) - Math.min(Math.max(a, b), 0); };
const puffs = list => (x, z) => Math.max(...list.map(([a, b, r]) => r - Math.hypot(x - a, z - b)));

// A smooth rod through points: each handle follows the line between its neighbors.
function through(list) {
  const way = i => { const a = list[Math.max(0, i - 1)], b = list[Math.min(list.length - 1, i + 1)], f = i && i < list.length - 1 ? 6 : 3; return a.map((x, k) => (b[k] - x) / f); }, out = [list[0]];
  for (let i = 1; i < list.length; i++) { const a = way(i - 1), b = way(i); out.push(list[i - 1].map((x, k) => x + a[k]), list[i].map((x, k) => x - b[k]), list[i]); } return out.map(tidy);
}
// Points along that rod on the ground, n for each piece
function curved(list, n) { const p = through(list.map(([x, z]) => [x, 0, z])), out = []; for (let i = 0; i + 3 < p.length; i += 3) for (let j = 0; j < n; j++) { const t = j / n, s = 1 - t; out.push([0, 2].map(k => s ** 3 * p[i][k] + 3 * s * s * t * p[i + 1][k] + 3 * s * t * t * p[i + 2][k] + t ** 3 * p[i + 3][k])); } out.push(list.at(-1)); return out; }
// The trail: points at even distances along ROUTE. It climbs just before each step, as a cord laid over the paper would.
function trail(count) {
  const fine = curved(ROUTE, 24);
  const sum = [0]; for (let i = 1; i < fine.length; i++) sum.push(sum[i - 1] + Math.hypot(fine[i][0] - fine[i - 1][0], fine[i][1] - fine[i - 1][1]));
  const long = sum.at(-1), out = Array.from({ length: count }, (_, i) => { const l = long * i / (count - 1), j = clamp(sum.findIndex(s => s >= l), 1, fine.length - 1), t = (l - sum[j - 1]) / (sum[j] - sum[j - 1] || 1), x = mix(fine[j - 1][0], fine[j][0], t), z = mix(fine[j - 1][1], fine[j][1], t); let y = 0; for (let a = 0; a < 12; a++) for (const r of [0, .0014, .0028]) y = Math.max(y, top(x + r * Math.cos(a * TAU / 12), z + r * Math.sin(a * TAU / 12))); return [x, y, z]; });
  // Nothing falls straight down: from each ledge the cord leans to the next sheet
  return out.map(([x, , z], i) => [x, Math.max(...out.map((p, j) => p[1] - Math.max(0, Math.abs(i - j) * long / (count - 1) - .0008) * 1.9)), z]);
}

// ---- The scene ----
let made = null;   // cutting takes a moment, so it is done once; a finished scene is frozen and can be shared
function make() {
  if (made) return made;
  const eye = [.214, .496, .648], target = [.004, .012, .048], edits = [{ op: 'set', id: 'anim', path: 'length', value: 8 }, { op: 'set', id: 'look', path: 'backdrop', value: [.84, .655, .54] }, ...Object.entries({ eye, target, fov: 34 }).map(([path, value]) => ({ op: 'set', id: 'camera', path, value }))]; let next = 1;
  const add = (letter, type, value) => { const id = letter + next++; edits.push({ op: 'add', type, id, value }); return id; }, store = (id, value) => { edits.push({ op: 'add', type: 'asset', id, value }); return id; };
  const obj = (name, kind, source, mat = null, parent = null, t = [0, 0, 0], r = [0, 0, 0], s = [1, 1, 1]) => add('o', 'object', { name, kind, parent, source, mat, transform: { t: tidy(t), r: tidy(r), s: tidy(s) } });
  const group = (name, ...rest) => obj(name, 'group', {}, null, ...rest), rod = (name, [radius, height, upper = radius, segs = 32], ...rest) => obj(name, 'mesh', { shape: 'cylinder', radius, height, top: upper, segs }, ...rest), box = (name, [w, h, d], ...rest) => obj(name, 'mesh', { shape: 'box', w, h, d }, ...rest), turned = (name, profile, segs, ...rest) => obj(name, 'mesh', { shape: 'lathe', profile, segs }, ...rest), cord = (name, points, radius, segs, ...rest) => obj(name, 'curve', { points, radius, segs, sides: 8 }, ...rest);
  const cut = (name, mesh, ...rest) => obj(name, 'mesh', { shape: 'asset', asset: store(name.toLowerCase().replace(/ /g, '-') + '.mesh', makeAsset('model/x-denbox-mesh', packMesh(mesh))), mats: [] }, ...rest);
  const creased = store('fold.mesh', makeAsset('model/x-denbox-mesh', packMesh(fold()))), folded = (name, ...rest) => obj(name, 'mesh', { shape: 'asset', asset: creased, mats: [] }, ...rest);
  const mat = (id, name, change = {}) => { const { map, ...m } = finish(id); return add('m', 'material', { ...m, name, ...change }); }, keys = (id, path, ...list) => { for (const [t, value, ease = 'ease-in-out'] of list) edits.push({ op: 'keyframe', id, path, t, value, ease }); };
  // A pattern in grey, which the color of each material tints
  const picture = (name, side, calm) => { const { rgba, w, h } = texture(name, side, 7), out = new Uint8Array(rgba.length).fill(255); for (let i = 0; i < out.length; i += 4) out.fill(Math.round(mix(242, rgba[i] * .2126 + rgba[i + 1] * .7152 + rgba[i + 2] * .0722, calm)), i, i + 3); return store(name + '.png', makeAsset('image/png', encodePNG(out, w, h))); };
  const fibre = picture('paper', 256, .8), wood = picture('wood', 256, .6), paper = (name, color) => mat('paper', name, { color, double: false, map: fibre });

  const table = mat('linen', 'Table', { color: [.70, .575, .50] }), walnut = mat('walnut', 'Walnut', { map: wood }), brass = mat('brass', 'Brass', { color: [.95, .775, .53], rough: .32 }), white = paper('White paper', [.98, .965, .93]), red = paper('Red paper', [.84, .23, .17]), cherry = mat('lacquer', 'Red cord', { color: [.80, .16, .12], rough: .45 }), graphite = mat('graphite', 'Graphite'), oak = mat('oak', 'Cut wood'), pines = [paper('Pine dark', [.16, .34, .27]), paper('Pine light', [.30, .48, .31])];
  const x = target[0] - eye[0], z = target[2] - eye[2], l = Math.hypot(x, z); obj('Table', 'mesh', { shape: 'plane', w: 3.2, d: 3.6 }, table, null, [eye[0] + x / l * 1.2, 0, eye[2] + z / l * 1.2], [0, Math.atan2(-x, -z) * 360 / TAU, 0]);

  // The plan the map was cut from. Its lines go on where the paper ends.
  const PLAN = [.64, .50, .036]; obj('Plan', 'mesh', { shape: 'plane', w: PLAN[0], d: PLAN[1] }, mat('paper', 'Plan paper', { color: [.97, .955, .915], map: store('plan.png', makeAsset('image/png', plan(...PLAN, 1280))) }), null, [0, .0004, PLAN[2]]);

  // The map: a board, and the sheets on it
  const BOARD = .012, map = group('Map'); cut('Board', sheet(roundRect(W + .03, D + .03, .012), W + .03, D + .03, BOARD, { step: .002, gap: .0015, bevel: .0034, round: 6, grain: .45 }), walnut, map);
  const land = group('Paper sheets', map, [0, BOARD, 0]); let y = 0; for (const [name, from, thick, color] of STEPS) { cut(name, sheet((a, b) => height(a, b) - from, W, D, thick), paper(name, color), land, [0, y, 0]); y += thick; }

  // The route: a red cord from the jetty to the summit, with a stop on the way and a pin that walks it
  const way = trail(129), first = way[0], last = way.at(-1), camp = way[64], route = group('Route', map, [0, BOARD, 0]);
  for (const [name, part] of [['Trail to the camp', way.slice(0, 65)], ['Trail to the summit', way.slice(64)]]) cord(name, through(part.map(p => [p[0], p[1] + .0008, p[2]])), .0011, 2, cherry, route);
  for (const [name, p] of [['Start', first], ['Camp', camp], ['Summit', last]]) turned(name + ' button', [[0, 0], [.0042, 0], [.0044, .0008], [.0038, .0018], [0, .0022]], 32, white, route, p);
  const pin = group('Walking pin', route, [first[0], first[1] + .002, first[2]]); turned('Pin', [[0, 0], ...Array.from({ length: 15 }, (_, i) => { const v = mix(-.377, TAU / 4, i / 14); return tidy([.007 * Math.cos(v), .019 + .007 * Math.sin(v)]); })], 48, cherry, pin); turned('Pin eye', [[0, 0], [.0031, 0], [.0031, .0009], [.0026, .0012], [0, .0013]], 40, white, pin, [.0025, .0202, .0052], [78, 26, 0]);
  // It walks up, hops on the summit, and glides back to the start, so the end meets the beginning
  const steps = way.filter((_, i) => i % 8 === 0), up = p => tidy([p[0], p[1] + .002, p[2]]), glide = Array.from({ length: 11 }, (_, i) => { const u = (i + 1) / 12, k = u * u * (3 - 2 * u); return [r5(5.8 + 1.6 * u), tidy([mix(last[0], first[0], k), mix(last[1], first[1], k) + .002 + .034 * Math.sin(Math.PI * u) + .010 * (1 - k), mix(last[2], first[2], k)]), 'linear']; });
  keys(pin, 'transform.t', [0, up(first)], ...steps.map((p, i) => [r5(.4 + 4 * i / (steps.length - 1)), up(p), i ? i === steps.length - 2 ? 'ease-out' : 'linear' : 'ease-in']), [4.65, up([last[0], last[1] + .011, last[2]]), 'ease-in'], [4.9, up(last), 'ease-in-out'], [5.4, up(last), 'ease-in'], [5.8, up([last[0], last[1] + .010, last[2]]), 'linear'], ...glide, [7.4, up(first)], [8, up(first)]);
  const pole = [last[0] + .012, last[2] - .004], flag = group('Summit flag', route, [pole[0], top(...pole), pole[1]]); rod('Flagpole', [.0006, .036, .0006, 12], brass, flag, [0, .018, 0]); turned('Flagpole tip', [[0, 0], [.0008, .0002], [.0012, .0009], [.0012, .0015], [.0008, .0022], [0, .0024]], 24, brass, flag, [0, .0358, 0]); const cloth = group('Cloth', flag, [0, .0300, 0], [0, 6, 0]); cut('Pennant', pennant(.0195, .0098, .0016), red, cloth, [.0004, 0, 0]);
  keys(cloth, 'transform.r.1', [0, 6], [1.3, -6], [2.6, 10], [3.8, -4], [4.5, 8], [4.8, -30], [5.15, 28], [5.5, -14], [6, 14], [7, -2], [8, 6]);
  const at = tentAt(camp), tent = group('Tent', route, [at[0], top(...at), at[1]], [0, 30, 0]); folded('Tent cloth', white, tent, [0, 0, 0], [0, 0, 0], [.0135, .0115, .0145]); folded('Tent door', graphite, tent, [0, 0, .0073], [0, 0, 0], [.0060, .0072, .0004]);

  // A village on the lower meadow, and the jetty where the boat lands
  const village = group('Village', map, [0, BOARD, 0]), roofs = [paper('Roof red', [.80, .34, .24]), paper('Roof yellow', [.93, .66, .30])];
  HOUSES.forEach(([a, b, way, w, d, h], i) => { const g = group('House ' + (i + 1), village, [a, top(a, b), b], [0, way, 0]); box('Walls', [w, h, d], white, g, [0, h / 2, 0]); folded('Roof', roofs[i % 2], g, [0, h, 0], [0, 0, 0], [w + .003, .0095, d + .003]); box('Door', [.0026, .0046, .0004], graphite, g, [-w * .18, .0023, d / 2]); box('Window', [.0026, .0024, .0004], graphite, g, [w * .22, .0044, d / 2]); box('Side window', [.0004, .0024, .0040], graphite, g, [w / 2, .0044, 0]); box('Chimney', [.0024, .0070, .0024], white, g, [-w * .24, h + .0068, -d * .24]); });
  const from = ROUTE[0], jetty = group('Jetty', route, [from[0] + .0052, first[1], from[1] - .0004], [0, 6, 0]);
  for (let i = 0; i < 10; i++) box('Plank ' + (i + 1), [.0028, .0009, .0085], oak, jetty, [i * .0033, .0016, 0]); for (const v of [-1, 1]) { box(v < 0 ? 'Left beam' : 'Right beam', [.0325, .0012, .0011], walnut, jetty, [.0149, .0006, v * .0030]); for (const a of [.0150, .0285]) rod('Post', [.0006, .0130, .0006, 12], walnut, jetty, [a, -.0036, v * .0044]); }

  // On the water
  const water = STEPS[0][2], lake = group('Lake', map, [LAKE[0], BOARD + water, LAKE[1]]), boat = group('Boat', lake, [.004, -.0006, .000], [0, -14, 0]);
  obj('Hull', 'mesh', { shape: 'asset', asset: store('hull.mesh', makeAsset('model/x-denbox-mesh', packMesh(hull(.031, .0125, .0052)))), mats: [red, oak] }, null, boat, [0, 0, 0]); rod('Mast', [.0005, .0245, .0005, 12], oak, boat, [.0010, .0145, 0]); rod('Boom', [.0004, .0125, .0004, 10], oak, boat, [-.0056, .0072, 0], [0, 0, 90]);
  cut('Sail', plate([[-.0112, .0082], [.0002, .0082], [.0002, .0256]], .0004), white, boat, [0, 0, 0]); cut('Jib', plate([[.0022, .0080], [.0130, .0068], [.0018, .0222]], .0004), white, boat, [0, 0, 0]);
  keys(boat, 'transform.t', [0, [.004, -.0006, .000]], [4, [.026, -.0006, .007]], [8, [.004, -.0006, .000]]); keys(boat, 'transform.r.1', [0, -14], [2, -20], [4, -4], [6, 4], [8, -14]); keys(boat, 'transform.r.0', [0, 0], [1.6, 4], [3.2, -2], [5, 4], [6.6, -3], [8, 0]);

  // Trees stand where the paper is flat around them, on green sheets, away from the cord and not in front of it as the camera sees it (BACK points away from the camera)
  const BACK = [-.33, -.944];
  const forest = group('Trees', map, [0, BOARD, 0]), r = rng(11), taken = [];
  for (let i = 0; i < 4000 && taken.length < 46; i++) {
    const a = (r() - .5) * (W - .02), b = (r() - .5) * (D - .02), h = height(a, b), s = .75 + r() * .5, foot = top(a, b);
    if (h < .20 || h > .53 || taken.some(q => Math.hypot(q[0] - a, q[1] - b) < .0098) || away(a, b, ROUTE) < .011 || [.010, .016, .022].some(k => away(a + BACK[0] * k, b + BACK[1] * k, ROUTE) < .006) || HOUSES.some(q => Math.hypot(q[0] - a, q[1] - b) < .02) || Math.hypot(a - tentAt(camp)[0], b - tentAt(camp)[1]) < .014 || [0, 1, 2, 3, 4, 5].some(k => top(a + .0048 * Math.cos(k), b + .0048 * Math.sin(k)) !== foot)) continue;
    taken.push([a, b]); turned('Pine ' + taken.length, [[0, 0], [.0011, 0], [.0011, .0026], [.0054, .0026], [.0024, .0086], [.0042, .0086], [.0017, .0136], [.0029, .0136], [0, .0200]], 20, pines[r() < .6 ? 0 : 1], forest, [a, foot, b], [0, 0, 0], [s, s * (.9 + r() * .3), s]);
  }

  // Two paper clouds on brass wires, which sway a little
  const sky = group('Clouds', map, [0, BOARD, 0]), pale = paper('Pale blue paper', [.68, .78, .80]);
  for (const [name, list, a, b, high, lean] of [['Large cloud', [[-.021, -.004, .009], [-.008, -.011, .014], [.011, -.008, .012], [.024, -.003, .008]], .166, -.112, .078, 2.4], ['Small cloud', [[-.013, -.003, .007], [-.001, -.008, .010], [.012, -.003, .007]], -.186, -.066, .064, -3]]) {
    const g = group(name, sky, [a, top(a, b), b], [0, 20, 0]), wide = list.at(-1)[0] - list[0][0], card = (more, x) => sheet((x, z) => Math.min(puffs(list)(x, z), .0045 - z) + more, .09, .06, .0012, { step: .0016, gap: .0012, bevel: .0002 });
    rod(name + ' wire', [.0005, high, .0005, 10], brass, g, [0, high / 2, 0]); turned(name + ' foot', [[0, 0], [.0030, 0], [.0030, .0008], [.0024, .0012], [0, .0012]], 28, brass, g); const both = group(name + ' cards', g, [0, high, 0], [-32, 0, 0]); cut(name + ' back', card(.0016), pale, both, [wide * .10, .0035, -.0030], [90, 0, 0]); cut(name + ' paper', card(0), white, both, [0, 0, 0], [90, 0, 0]);
    keys(g, 'transform.r.2', [0, 0], [2, lean], [4, 0], [6, -lean], [8, 0]);
  }

  // Beside the map
  const compass = group('Compass', null, [-.150, .0004, .222], [0, -12, 0]); turned('Case', [[0, 0], [.027, 0], [.0285, .0015], [.0285, .0080], [.0275, .0094], [.0255, .0094], [.0250, .0080], [.0250, .0060], [0, .0060]], 72, brass, compass); turned('Dial', [[0, .0060], [.0249, .0060], [.0249, .0064], [0, .0064]], 64, white, compass);
  for (let i = 0; i < 12; i++) box('Mark ' + (i + 1), [i % 3 ? .0006 : .0011, .0003, i % 3 ? .0026 : .0046], graphite, compass, [Math.sin(i / 12 * TAU) * .0212, .0065, Math.cos(i / 12 * TAU) * .0212], [0, i * 30, 0]);
  rod('Loop post', [.0022, .0060, .0022, 20], brass, compass, [0, .0048, -.0300], [90, 0, 0]); const ring = Array.from({ length: 9 }, (_, i) => [Math.sin(i / 8 * TAU) * .0062, .0048, -.0382 - Math.cos(i / 8 * TAU) * .0062]), k8 = 4 / 3 * Math.tan(TAU / 32) * .0062, dir = i => [Math.cos(i / 8 * TAU) * k8, 0, Math.sin(i / 8 * TAU) * k8]; cord('Loop', ring.slice(1).reduce((l, p, i) => [...l, ring[i].map((x, k) => x + dir(i)[k]), p.map((x, k) => x - dir(i + 1)[k]), p], [ring[0]]).map(tidy), .0010, 6, brass, compass);
  const needle = group('Needle', compass, [0, .0078, 0], [0, 30, 0]), half = plate([[-.0027, 0], [.0027, 0], [0, .0195]], .0006); cut('North half', half, red, needle, [0, 0, 0], [-90, 0, 0]); cut('South half', half, graphite, needle, [0, 0, 0], [-90, 180, 0]); turned('Needle cap', [[0, -.0004], [.0021, -.0004], [.0021, .0008], [.0015, .0014], [0, .0016]], 28, brass, needle);
  keys(needle, 'transform.r.1', [0, 30], [1.2, 16], [2.6, 40], [4.1, 24], [5.8, 34], [8, 30]);
  const pencil = group('Pencil', null, [.052, .00395, .212], [0, 6, 0]), six = Array.from({ length: 6 }, (_, i) => [Math.cos(i / 6 * TAU) * .0041, Math.sin(i / 6 * TAU) * .0041]); cut('Shaft', plate(six, .122), red, pencil, [-.004, 0, 0], [0, 90, 0]); rod('Point', [.0037, .015, .0008, 32], oak, pencil, [-.0725, 0, 0], [0, 0, 90]); rod('Lead', [.0009, .003, .0001, 16], graphite, pencil, [-.0814, 0, 0], [0, 0, 90]); rod('Ferrule', [.0042, .009, .0042, 40], brass, pencil, [.0615, 0, 0], [0, 0, 90]); turned('Eraser', [[0, 0], [.0037, 0], [.0037, .0060], [.0031, .0072], [0, .0076]], 32, paper('Eraser', [.87, .56, .52]), pencil, [.0660, 0, 0], [0, 0, -90]);

  add('l', 'light', { name: 'Morning sun', type: 'sun', dir: [.44, -.62, -.42], color: [1, .93, .83], intensity: 2.2, size: .04 });
  return made = apply(emptyScene('Paper mountain map'), edits).scene;
}
const tentAt = camp => [camp[0] + .020, camp[2] + .021];

export const start_terrain = { id: 'terrain', name: 'Paper mountain map', about: 'A mountain lake cut from sheets of paper, one for each contour step, with a trail to the summit.', make };
