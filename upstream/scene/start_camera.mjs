// Starter scene: a folding camera in an exploded view. Its parts float in the order in which they belong together; in six seconds they come together,
// then the lens slides out on its rails, the bellows follow and the iris opens. All shapes are made here from a few numbers, all of it can be edited.
// Lengths are metres, angles are degrees. In the camera +Z is forward, out of the lens; zero is the middle of the body.
import { apply, emptyScene, makeAsset, packMesh } from './model.mjs';
import { encodePNG } from './codec.mjs';
import { finish, texture } from './looks.mjs';
import { rng } from './math.mjs';

const TAU = 2 * Math.PI, RAD = TAU / 360, r5 = x => Math.round(x * 1e5) / 1e5 + 0;

// ---- The sizes that belong together ----
const WIDE = .150, TALL = .090, ROUND = .017, DEEP = .034;   // the body, seen from the front
const OPEN = .076, HINGE = -.0365;                           // the square opening for the bellows, and the height of the hinge of the bed
const NEAR = .064, FAR = .080, BACK = .012;                  // the lens on its rails: pushed in, pulled out; where the bellows begin
const BLADES = 7, LEAF = .0150;                              // iris: number of blades, distance of their pins from the middle

// ---- Shapes: outlines, and what is stretched between them ----
// An outline is a closed line of points [x, y, and the way outwards], counter-clockwise.
function panel(w, h, r, steps = 7) {
  const out = [];
  for (let q = 0; q < 4; q++) for (let i = 0; i <= steps; i++) { const a = (q + i / steps) * TAU / 4, c = Math.cos(a), s = Math.sin(a); out.push([(q % 3 ? -1 : 1) * (w / 2 - r) + r * c, (q < 2 ? 1 : -1) * (h / 2 - r) + r * s, c, s]); }
  return out;
}
// A round outline with ridges to grip
const ridged = (r, ridges, deep) => Array.from({ length: ridges * 4 }, (_, i) => { const a = (i + .5) / (ridges * 4) * TAU, w = Math.cos(a * ridges), k = r - deep + deep * Math.sign(w) * Math.abs(w) ** .6, n = [Math.cos(a), Math.sin(a)], t = .7 * Math.sin(a * ridges), l = Math.hypot(1, t); return [k * n[0], k * n[1], (n[0] - n[1] * t) / l, (n[1] + n[0] * t) / l]; });
const inset = (line, d) => line.map(([x, y, a, b]) => [x - a * d, y - b * d, a, b]);
/** strips: lists of rings [outline, z, out, forward]; the last two are the direction of the light on that ring. caps: rings to close with a flat side. */
function skin(strips, caps = [], grain = .05) {
  const pos = [], nor = [], uv = [], idx = [], put = (x, y, z, a, b, c) => { pos.push(x, y, z); nor.push(a, b, c); uv.push((x + z * a) / grain, (y + z * b) / grain); return pos.length / 3 - 1; };
  for (const strip of strips) {
    const rows = strip.map(([line, z, o, f]) => line.map(([x, y, a, b]) => put(x, y, z, a * o, b * o, f)));
    for (let i = 0; i + 1 < rows.length; i++) for (let j = 0, n = rows[i].length; j < n; j++) { const k = (j + 1) % n, [a, b, c, d] = [rows[i][j], rows[i][k], rows[i + 1][k], rows[i + 1][j]]; idx.push(a, b, c, a, c, d); }
  }
  for (const [line, z, f] of caps) { const m = put(0, 0, z, 0, 0, f), row = line.map(([x, y]) => put(x, y, z, 0, 0, f)); row.forEach((a, j) => { const b = row[(j + 1) % row.length]; idx.push(m, ...(f > 0 ? [a, b] : [b, a])); }); }
  return { pos: Float32Array.from(pos), nor: Float32Array.from(nor), uv: Float32Array.from(uv), idx: Uint32Array.from(idx), groups: [{ start: 0, count: idx.length, mat: 0 }] };
}
// The side of a plate from back to front, with round rims
const rim = (line, thick, r, way = 1, steps = 3) => [-1, 1].flatMap(s => Array.from({ length: steps + 1 }, (_, i) => { const a = (s < 0 ? steps - i : i) / steps * TAU / 4; return [inset(line, way * r * (1 - Math.cos(a))), s * (thick / 2 - r * (1 - Math.sin(a))), way * Math.cos(a), s * Math.sin(a)]; }));
const plate = (line, thick, r = .0006, grain = .05) => skin([rim(line, thick, r)], [[inset(line, r), -thick / 2, -1], [inset(line, r), thick / 2, 1]], grain);
const round = (r, steps) => Array.from({ length: steps }, (_, i) => { const a = i / steps * TAU; return [r * Math.cos(a), r * Math.sin(a), Math.cos(a), Math.sin(a)]; });
const frame = (outer, inner, thick, r = .0006) => {
  const h = thick / 2, a = inset(outer, r), b = inset(inner, -r);
  return skin([rim(outer, thick, r), [[a, h, 0, 1], [b, h, 0, 1]], rim(inner, thick, r, -1).reverse(), [[b, -h, 0, -1], [a, -h, 0, -1]]]);
};
/** Bellows of length 1 along Z: folds that go in and out and grow narrower to the front. Its length is its scale. */
function bellows(from, to, deep, folds) {
  const rings = Array.from({ length: folds * 2 + 1 }, (_, i) => { const t = i / (folds * 2), w = from + (to - from) * t - (i % 2 ? deep : 0) * 2; return [panel(w, w, .004, 3), t]; });
  const made = skin(rings.slice(1).map(([line, z], i) => { const [last, y] = rings[i], out = line[0][0] - last[0][0], l = Math.hypot(.06 * (z - y), out), n = [.06 * (z - y) / l, -out / l], ridge = [n[0] + .9, n[1]].map(x => x / Math.hypot(n[0] + .9, n[1])), valley = [n[0] * .25, n[1]].map(x => x / Math.hypot(n[0] * .25, n[1]));
    return [[last, y, ...(i % 2 ? valley : ridge)], [line, z, ...(i % 2 ? ridge : valley)]]; }));   // softer light on the ridges, less in the folds
  const wide = rings[0][0].length; for (let i = 0; i < made.uv.length / 2; i++) { made.uv[i * 2] = .5; made.uv[i * 2 + 1] = (Math.floor(i / wide) + 1 >> 1) % 2 ? .25 : .75; }   // the picture of the cloth: dark at .25 in the folds, light at .75 on the ridges
  return made;
}
/** A piece of a flat ring, for the blades of the iris */
function arcBand(r1, r2, degrees, thick, steps = 18) {
  const half = [...Array(steps + 1).keys()], side = r => half.map(i => { const a = i / steps * degrees * RAD; return [r * Math.cos(a), r * Math.sin(a)]; }), a = side(r1), b = side(r2), pos = [], nor = [], idx = [];
  const quad = (p, n) => { const k = pos.length / 3; for (const q of p) { pos.push(...q); nor.push(...n); } idx.push(k, k + 1, k + 2, k, k + 2, k + 3); }, h = thick / 2;
  for (let i = 0; i < steps; i++) { const j = i + 1, m = (i + .5) / steps * degrees * RAD, c = Math.cos(m), s = Math.sin(m); quad([[...a[i], h], [...b[i], h], [...b[j], h], [...a[j], h]], [0, 0, 1]); quad([[...a[j], -h], [...b[j], -h], [...b[i], -h], [...a[i], -h]], [0, 0, -1]); quad([[...b[i], -h], [...b[j], -h], [...b[j], h], [...b[i], h]], [c, s, 0]); quad([[...a[j], -h], [...a[i], -h], [...a[i], h], [...a[j], h]], [-c, -s, 0]); }
  quad([[...a[0], -h], [...b[0], -h], [...b[0], h], [...a[0], h]], [0, -1, 0]); const e = degrees * RAD; quad([[...b[steps], -h], [...a[steps], -h], [...a[steps], h], [...b[steps], h]], [-Math.sin(e), Math.cos(e), 0]);
  return { pos: Float32Array.from(pos), nor: Float32Array.from(nor), uv: new Float32Array(pos.length / 3 * 2), idx: Uint32Array.from(idx), groups: [{ start: 0, count: idx.length, mat: 0 }] };
}
// Corners of a turned profile made round: [distance from the middle, height, radius of the corner]
const soften = (points, steps = 3) => points.flatMap(([x, y, r = 0], i) => {
  const a = points[i - 1], b = points[i + 1]; if (!r || !a || !b) return [[r5(x), r5(y)]];
  const to = p => { const l = Math.hypot(p[0] - x, p[1] - y), c = Math.min(r, l / 2) / l; return [x + (p[0] - x) * c, y + (p[1] - y) * c]; }, s = to(a), e = to(b);
  return Array.from({ length: steps + 1 }, (_, j) => { const t = j / steps, w = 1 - t; return [0, 1].map(k => r5(w * w * s[k] + 2 * w * t * [x, y][k] + t * t * e[k])); });
});

/** The cloth of the bellows from fold to ridge: worn light on the ridge, dark where no light gets in. */
const pleats = () => Uint8Array.from({ length: 8 * 64 * 4 }, (_, i) => { const t = Math.max(0, Math.min(1, (1 - (Math.floor(i / 32) + .5) / 64) * 2 - .5)); return i % 4 === 3 ? 255 : Math.round(80 + 175 * t ** 1.5); });
/** Pebbled leather as a picture that repeats: small raised cells with dark creases between them. */
function pebbles(n = 256, cells = 40, seed = 7) {
  const dice = rng(seed), spots = Array.from({ length: cells * cells }, () => [.5 + .8 * (dice() - .5), .5 + .8 * (dice() - .5), dice()]), out = new Uint8Array(n * n * 4).fill(255);
  for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) {
    const u = x / n * cells, v = y / n * cells, i = Math.floor(u), j = Math.floor(v); let a = 9, b = 9, tone = 0;
    for (let q = j - 1; q < j + 2; q++) for (let p = i - 1; p < i + 2; p++) { const s = spots[(q + cells) % cells * cells + (p + cells) % cells], d = Math.hypot(p + s[0] - u, q + s[1] - v); if (d < a) { b = a; a = d; tone = s[2]; } else if (d < b) b = d; }
    const k = Math.min(1, (b - a) / .5), g = Math.round((158 + 80 * k * k * (3 - 2 * k)) * (.90 + .10 * tone)) & ~3; out.fill(g, (y * n + x) * 4, (y * n + x) * 4 + 3);
  }
  return out;
}

function make() {
  const edits = [], stored = new Set(); let next = 1;
  const set = (id, path, value) => edits.push({ op: 'set', id, path, value });
  const add = (letter, type, value) => { const id = letter + next++; edits.push({ op: 'add', type, id, value }); return id; };
  const mat = (name, look, change = {}) => { const { map, ...m } = finish(look); return add('m', 'material', { ...m, name, ...change }); };
  const obj = (name, kind, source, material, parent = null, t = [0, 0, 0], r = [0, 0, 0], s = [1, 1, 1]) => add('o', 'object', { name, kind, parent, source, mat: material, transform: { t: t.map(r5), r, s } });
  const group = (name, parent, t, r) => obj(name, 'group', {}, null, parent, t, r);
  // A shape made here is kept as a small file of the scene, once for each key
  const shape = (name, key, mesh, ...rest) => { const id = key + '.mesh'; if (!stored.has(id)) { stored.add(id); edits.push({ op: 'add', type: 'asset', id, value: makeAsset('model/x-denbox-mesh', packMesh(mesh())) }); } return obj(name, 'mesh', { shape: 'asset', asset: id, mats: [] }, ...rest); };
  const FRONT = [90, 0, 0];   // turned parts stand along Y; this tips them to look forward
  const turned = (name, profile, ...rest) => obj(name, 'mesh', { shape: 'lathe', profile: soften(profile), segs: Math.max(...profile.map(p => p[0])) > .012 ? 56 : 28 }, ...rest);
  const rod = (name, radius, height, ...rest) => obj(name, 'mesh', { shape: 'cylinder', radius, top: radius, height, segs: 24 }, ...rest);
  const box = (name, [w, h, d], ...rest) => obj(name, 'mesh', { shape: 'box', w, h, d }, ...rest);
  const keys = (id, path, ...list) => { for (const [t, value] of list) edits.push({ op: 'keyframe', id, path, t, value: Array.isArray(value) ? value.map(r5) : r5(value), ease: 'ease-in-out' }); };
  /** A group that begins away from its place and comes home between two times. */
  const flies = (name, parent, home, away, from, to) => { const g = group(name, parent, home); keys(g, 'transform.t', [0, home.map((x, i) => x + away[i])], [from, home.map((x, i) => x + away[i])], [to, home]); return g; };

  set('anim', 'length', 6); set('camera', 'eye', [0, .245, 1.07]); set('camera', 'target', [0, .097, 0]); set('camera', 'fov', 27);

  // ---- Finishes ----
  const wood = texture('wood', 256, 3), brush = texture('brushed', 256, 4); edits.push({ op: 'add', type: 'asset', id: 'leather.png', value: makeAsset('image/png', encodePNG(pebbles(), 256, 256)) }, { op: 'add', type: 'asset', id: 'pleats.png', value: makeAsset('image/png', encodePNG(pleats(), 8, 64)) }, { op: 'add', type: 'asset', id: 'wood.png', value: makeAsset('image/png', encodePNG(wood.rgba, wood.w, wood.h)) }, { op: 'add', type: 'asset', id: 'brushed.png', value: makeAsset('image/png', encodePNG(brush.rgba, brush.w, brush.h)) });
  const leather = mat('Leather', 'clay', { color: [.345, .215, .16], rough: .46, map: 'leather.png' }), metal = mat('Satin silver', 'aluminium', { color: [.95, .945, .935], rough: .27, metal: 1, brush: .5, map: 'brushed.png' }), brass = mat('Brass', 'brass', { color: [.95, .775, .53], rough: .28 }), steel = mat('Steel', 'steel', { rough: .3 }), blade = mat('Blade steel', 'steel', { color: [.62, .63, .66], rough: .32 });
  const black = mat('Black enamel', 'lacquer', { color: [.085, .085, .095], rough: .3 }), matt = mat('Matt black', 'rubber', { color: [.10, .10, .11], rough: .75 }), cloth = mat('Bellows cloth', 'rubber', { color: [.46, .11, .115], rough: .7, double: true, map: 'pleats.png' });
  const glass = mat('Coated glass', 'glass', { color: [.80, .86, .97], alpha: .05, rough: .03, double: false }), pupil = mat('Dark glass', 'glass', { color: [.05, .06, .10], alpha: .82, rough: .04, double: false }), film = mat('Film', 'amber', { color: [.30, .20, .16], alpha: 1, rough: .18, double: true }), paper = mat('Film paper', 'paper', { color: [.86, .66, .22], rough: .7 }), ruby = mat('Ruby window', 'amber', { color: [.75, .06, .07], alpha: .85, rough: .05 }), white = mat('White marks', 'porcelain', { rough: .4 }), walnut = mat('Walnut', 'walnut', { color: [.52, .365, .26], rough: .44, map: 'wood.png' }), room = mat('Backdrop', 'clay', { color: [.43, .53, .60], rough: .96, double: true });

  // ---- Backdrop: one smooth sheet of three Bezier patches ----
  const row = (y, z) => [-14, -5, 5, 14].map(x => [x, y, z]), end = -.75;
  obj('Backdrop', 'patch', { patches: [[...row(0, 9), ...row(0, 5), ...row(0, .4), ...row(0, end + .4)], [...row(0, end + .4), ...row(0, end + .18), ...row(.18, end), ...row(.4, end)], [...row(.4, end), ...row(1.4, end), ...row(2.8, end), ...row(5, end)]], tolerance: .0005, budget: 3000 }, room);

  // ---- The stand, and the camera on it. All of it comes nearer and turns to us while it is put together ----
  const show = group('Display', null, [.012, 0, .30]), stand = group('Stand', show), LIFT = .120; keys(show, 'transform.t', [0, [.050, 0, 0]], [2.2, [.050, 0, 0]], [5.0, [.012, 0, .30]]);
  shape('Stand base', 'base', () => plate(round(.056, 80), .015, .0055, .14), walnut, stand, [0, .0075, 0], [-90, 0, 0]);
  turned('Stand post', [[0, .014], [.012, .014, .001], [.012, .018, .001], [.0042, .021, .003], [.0042, LIFT - TALL / 2 - .007, .003], [.013, LIFT - TALL / 2 - .003, .001], [.013, LIFT - TALL / 2, .0005], [0, LIFT - TALL / 2]], brass, stand);
  const camera = group('Camera', show, [0, LIFT, 0], [0, -30, 0]); keys(camera, 'transform.r.1', [0, -54], [.4, -54], [3.6, -30]);

  // ---- Body ----
  const body = group('Body', camera);
  shape('Body frame', 'body', () => frame(panel(WIDE, TALL, ROUND, 10), panel(WIDE - .008, TALL - .008, ROUND - .004, 10), DEEP, .0012), metal, body);
  const front = flies('Front cover', camera, [0, 0, DEEP / 2 + .0006], [0, 0, .038], .9, 1.9);
  shape('Front leather', 'front', () => frame(panel(WIDE - .005, TALL - .005, ROUND - .0025, 10), panel(OPEN, OPEN, .004, 10), .0036, .0011), leather, front);
  shape('Front trim', 'trim', () => frame(panel(OPEN + .0035, OPEN + .0035, .0055), panel(OPEN - .0005, OPEN - .0005, .0038), .0048, .0005), brass, front);
  for (const s of [-1, 1]) { turned(s < 0 ? 'Left button' : 'Right button', [[0, 0], [.0042, 0], [.0042, .0012, .0006], [.0018, .0018, .0005], [.0018, .0034, .0003], [.0034, .0042, .0006], [.0030, .0056, .001], [0, .006]], brass, body, [s * WIDE / 2, .024, 0], [0, 0, s * -90]); }

  // ---- Top: comes down from above ----
  const top = flies('Top', camera, [0, TALL / 2, 0], [0, .036, 0], 1.3, 2.4);
  shape('Top plate', 'top', () => plate(panel(.112, .028, .010), .004, .001), metal, top, [0, .0015, 0], [-90, 0, 0]);
  const finder = flies('Viewfinder', top, [-.006, .0125, 0], [0, .040, 0], 1.6, 2.6); set(finder, 'transform.s', [.88, .88, .88]);
  shape('Housing', 'finder', () => frame(panel(.040, .022, .005), panel(.029, .013, .0025), .030, .0012), black, finder);
  shape('Finder rim', 'finder-rim', () => frame(panel(.034, .017, .0035), panel(.028, .012, .002), .003, .0006), brass, finder, [0, 0, .0148]); shape('Finder glass', 'finder-glass', () => plate(panel(.0288, .0128, .0024), .0012, .0002), glass, finder, [0, 0, .0125]); shape('Eyepiece', 'finder-eye', () => frame(panel(.034, .017, .0035), panel(.012, .009, .002), .003, .0006), matt, finder, [0, 0, -.014]);
  const winder = flies('Winder', top, [.040, .0035, 0], [0, .024, 0], 1.7, 2.7);
  rod('Axle', .003, .014, steel, winder, [0, -.003, 0]); shape('Grip', 'winder', () => plate(ridged(.0115, 28, .0009), .008, .0003), metal, winder, [0, .0052, 0], [-90, 0, 0]); turned('Cap', [[0, .009], [.0086, .009], [.0086, .0100, .0005], [.0070, .0104, .0003], [0, .0100]], black, winder); box('Arrow', [.0009, .0004, .005], white, winder, [0, .0103, .0015]);
  const button = flies('Shutter button', top, [-.041, .0035, 0], [0, .020, 0], 1.75, 2.75);
  turned('Button collar', [[0, 0], [.0070, 0], [.0070, .003, .001], [.0052, .0038, .0005], [0, .0038]], brass, button); turned('Button', [[0, .003], [.0042, .003], [.0042, .0072, .0012], [0, .0066]], steel, button);

  // ---- Behind the body: frame for the picture, film, pressure plate, door ----
  const gate = flies('Film gate', camera, [0, 0, BACK - .004], [0, 0, -.050], .7, 1.7);
  shape('Gate plate', 'gate', () => frame(panel(WIDE - .010, TALL - .010, ROUND - .005), panel(.056, .056, .002), .003, .0004), matt, gate);
  const roll = flies('Film', camera, [0, 0, -.003], [0, 0, -.074], .5, 1.5), HIGH = .062;
  for (const s of [-1, 1]) {
    const spool = group(s < 0 ? 'Full spool' : 'Empty spool', roll, [s * .0555, 0, 0]), r = s < 0 ? .0088 : .0055;
    for (const e of [-1, 1]) turned(e < 0 ? 'Lower disc' : 'Upper disc', [[0, 0], [.0108, 0, .0004], [.0108, .0014, .0004], [.0040, .0014], [.0040, .0045, .0006], [0, .0045]], matt, spool, [0, e * HIGH / 2, 0], [e < 0 ? 180 : 0, 0, 0]);
    rod('Wound paper', r, HIGH, paper, spool); if (s < 0) rod('Paper label', r + .0002, .012, white, spool, [0, .012, 0]);
  }
  box('Film strip', [.105, HIGH - .003, .0004], film, roll, [0, 0, -.0066]); box('Backing paper', [.106, HIGH - .001, .0004], paper, roll, [0, 0, -.0073]);
  const press = flies('Pressure plate', camera, [0, 0, -.0125], [0, 0, -.103], .3, 1.3);
  shape('Plate', 'press', () => plate(panel(.064, .066, .004), .0016, .0004), steel, press); for (const s of [-1, 1]) obj(s < 0 ? 'Left spring' : 'Right spring', 'curve', { points: [[s * .02, -.026, -.0008], [s * .02, -.012, -.0035], [s * .02, .012, -.0035], [s * .02, .026, -.0008]], radius: .0006, end: .0006, bend: 0, segs: 16, sides: 8 }, brass, press);
  const door = flies('Back door', camera, [0, 0, -DEEP / 2 - .0012], [0, 0, -.136], .1, 1.1);
  shape('Door plate', 'door', () => plate(panel(WIDE, TALL, ROUND, 10), .0024, .0008), metal, door); shape('Door leather', 'door-leather', () => plate(panel(WIDE - .006, TALL - .006, ROUND - .003, 10), .002, .0008), leather, door, [0, 0, -.0018]);
  turned('Window rim', [[.0058, 0], [.0085, 0], [.0085, .0016, .0006], [.0058, .0016, .0004], [.0058, 0]], brass, door, [.022, 0, -.0026], [-90, 0, 0]); rod('Window', .006, .0012, ruby, door, [.022, 0, -.003], FRONT);

  // ---- The bed: hinged below the opening, so turning "Bed" by -90 degrees about X would close it ----
  const bed = flies('Bed', camera, [0, HINGE, DEEP / 2 + .0012], [0, -.034, .066], 1.5, 2.6), LONG = .073;
  shape('Bed plate', 'bed', () => plate(panel(OPEN - .006, LONG, .005), .0022, .0008), metal, bed, [0, 0, LONG / 2 + .001], [-90, 0, 0]); shape('Bed leather', 'bed-leather', () => plate(panel(OPEN - .009, LONG - .003, .004), .0016, .0006), leather, bed, [0, -.0016, LONG / 2 + .001], [-90, 0, 0]);
  rod('Hinge', .0018, OPEN - .010, brass, bed, [0, -.0004, .0005], [0, 0, 90]);
  for (const s of [-1, 1]) {
    const side = s < 0 ? 'Left ' : 'Right '; rod(side + 'rail', .0014, LONG - .008, steel, bed, [s * .014, .0024, LONG / 2 + .001], FRONT);
    box(side + 'stay', [.0011, .0040, .0585], steel, bed, [s * .0357, .0215, .0195], [45, 0, 0]); turned(side + 'screw', [[0, 0], [.0030, 0], [.0030, .0010, .0005], [0, .0014]], brass, bed, [s * .0361, .0025, .0385], [0, 0, s * -90]); turned(side + 'pin', [[0, 0], [.0026, 0], [.0026, .0008, .0004], [0, .0011]], brass, bed, [s * .0361, .0408, .0002], [0, 0, s * -90]);
  }

  // ---- Bellows: their length is the scale along Z ----
  const LAST = 5.3, fold = flies('Bellows', camera, [0, 0, BACK], [0, 0, .066], 2.0, 3.0), skinned = shape('Pleats', 'bellows', () => bellows(.067, .049, .0062, 8), cloth, fold, [0, 0, 0], [0, 0, 0], [1, 1, FAR - BACK]);
  keys(skinned, 'transform.s.2', [0, .058], [2.0, .058], [3.0, NEAR - BACK], [4.4, NEAR - BACK], [LAST, FAR - BACK]);
  shape('Rear frame', 'bellows-frame', () => frame(panel(.070, .070, .004), panel(.056, .056, .003), .0024, .0005), black, fold, [0, 0, .0004]);

  // ---- The lens on its standard ----
  const standard = group('Lens standard', camera, [0, 0, FAR]); keys(standard, 'transform.t.2', [0, .180], [2.3, .180], [3.3, NEAR], [4.4, NEAR], [LAST, FAR]);
  shape('Lens board', 'board', () => frame(panel(.055, .055, .005), panel(.027, .027, .01349), .003, .0007), black, standard); shape('Board trim', 'board-trim', () => frame(panel(.057, .057, .006), panel(.0525, .0525, .004), .0042, .0006), brass, standard);
  shape('Slider', 'slider', () => plate(panel(.040, .014, .002), .0062, .0008), steel, standard, [0, -.0312, 0], [-90, 0, 0]); for (const s of [-1, 1]) turned(s < 0 ? 'Left catch' : 'Right catch', [[0, 0], [.0022, 0], [.0022, .003], [.0042, .003, .0005], [.0042, .006, .0008], [0, .006]], brass, standard, [s * .020, -.0312, 0], [0, 0, s * -90]);
  const part = (name, z, away, from) => flies(name, standard, [0, 0, z], [0, 0, away], from, from + 1);
  const lens = (name, r, bulge, ...rest) => obj(name, 'mesh', { shape: 'lathe', closed: false, segs: 48, profile: [...Array.from({ length: 9 }, (_, i) => [r5(r * i / 8), r5(-bulge * (1 - (i / 8) ** 2) - .001)]), ...Array.from({ length: 9 }, (_, i) => [r5(r * (1 - i / 8)), r5(bulge * (1 - (1 - i / 8) ** 2) + .001)])] }, ...rest);
  const rear = part('Rear lens', -.006, -.018, 2.4);
  lens('Rear glass', .0112, .0022, pupil, rear, [0, 0, 0], FRONT); turned('Rear ring', [[.0108, -.003], [.0130, -.003, .0004], [.0130, .003, .0004], [.0108, .003], [.0108, -.003]], brass, rear, [0, 0, 0], FRONT);
  const shutter = part('Shutter', .0015, .026, 2.7);
  turned('Shutter case', [[.0140, 0], [.0235, 0], [.0235, .0085, .0012], [.0215, .0098, .0006], [.0180, .0098, .0004], [.0180, .0070], [.0140, .0070], [.0140, 0]], matt, shutter, [0, 0, 0], FRONT); turned('Shutter rim', [[.0232, .002], [.0242, .002, .0003], [.0242, .0055, .0003], [.0232, .0055], [.0232, .002]], brass, shutter, [0, 0, 0], FRONT);
  for (let i = 0; i < 9; i++) { const a = (150 - i * 15) * RAD; box('Speed mark ' + (i + 1), [.0022, .0005, .0004], white, shutter, [.0198 * Math.cos(a), .0198 * Math.sin(a), .0098], [0, 0, 150 - i * 15]); }
  const lever = group('Shutter lever', shutter, [0, 0, .005], [0, 0, 38]); rod('Lever arm', .0010, .008, steel, lever, [0, .0258, 0]); obj('Lever tip', 'mesh', { shape: 'sphere', radius: .0022, segs: 24 }, ruby, lever, [0, .0298, 0]);
  const iris = part('Iris', .0095, .050, 3.0);
  turned('Iris ring', [[.0132, -.0008], [.0178, -.0008, .0003], [.0178, .0006, .0003], [.0132, .0006], [.0132, -.0008]], brass, iris, [0, 0, 0], FRONT);
  for (let i = 0; i < BLADES; i++) {
    const a = i * 360 / BLADES, pin = group('Blade ' + (i + 1), iris, [LEAF * Math.cos(a * RAD), LEAF * Math.sin(a * RAD), .0010 + i * .00022], [4, 0, a + 19]);
    shape('Blade steel', 'blade', () => arcBand(LEAF - .0026, LEAF + .0024, 118, .00018), blade, pin, [-LEAF, 0, 0]); keys(pin, 'transform.r.2', [0, a + 34], [3.4, a + 34], [4.4, a + 40], [LAST, a + 40], [LAST + .6, a + 19]);
  }
  const focus = part('Focus ring', .0128, .076, 3.2);
  shape('Focus grip', 'focus', () => frame(ridged(.0184, 56, .0005), panel(.0290, .0290, .01449, 55), .0050, .0003), metal, focus);
  const eye = part('Front lens', .0150, .100, 3.4); lens('Front glass', .0128, .0030, glass, eye, [0, 0, 0], FRONT);
  const name = part('Front ring', .0160, .123, 3.6); turned('Ring', [[.0116, 0], [.0170, 0, .0004], [.0170, .0022, .0006], [.0148, .0032, .0004], [.0122, .0012, .0003], [.0116, .0012], [.0116, 0]], black, name, [0, 0, 0], FRONT); turned('Ring edge', [[.0168, .0004], [.0175, .0004, .0002], [.0175, .0016, .0002], [.0168, .0016], [.0168, .0004]], brass, name, [0, 0, 0], FRONT);

  // ---- Light ----
  add('l', 'light', { name: 'Lamp', type: 'spot', pos: [-.85, 1.15, 1.15], dir: [.62, -.76, -.86], color: [1, .94, .85], intensity: 8.2, angle: 88, size: .07 });
  add('l', 'light', { name: 'Edge light', type: 'spot', pos: [1.35, .19, -.20], dir: [-.94, .006, .35], color: [.95, .97, 1], intensity: 3, angle: 15, size: .10, shadow: false });
  set('look', 'backdrop', [.29, .36, .39]);
  return apply(emptyScene('Folding camera'), edits).scene;
}

/** One entry for the list of starter scenes: {id, name, about, make}. make() gives a new, checked scene. */
export const start_camera = { id: 'camera', name: 'Folding camera', about: 'A camera in pieces puts itself together, from the back door to the front glass. Then the lens slides out and the iris opens.', make };
