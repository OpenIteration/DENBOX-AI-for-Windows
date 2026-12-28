// Starter scene: a paper pop-up book of a garden. The right cover swings over, the garden stands up, the gate opens and the sun rises.
// It folds like a real one. Every row is one sheet with a crease above the spine: its left half is glued to the left page and its right half to the right page.
// The angle of the halves follows from the angle of the pages, so nothing stretches and the crease stays closed. Everything is cut from flat paper.
// Pure data, made only of edits, like the scenes of starts.mjs.
import { apply, emptyScene, makeAsset, packMesh } from './model.mjs';
import { finish, texture } from './looks.mjs';
import { triangulate } from './mesh.mjs';
import { encodePNG } from './codec.mjs';
import { mix } from './math.mjs';

const TAU = 2 * Math.PI, DEG = TAU / 360, r5 = x => Math.round(x * 1e5) / 1e5 + 0;
const WIDE = .2, DEEP = .28, THICK = .010, CARD = .0011, YAW = 15;   // a page, one half of the book, the paper; YAW: how far a row turns back from the crease
const OPEN = [.25, 3.25], CLOSED = 146, STEPS = 12;                               // seconds of the opening, how far the right half is folded over at first (180 is shut)

// ---- Outlines: lists of [x, y] ----
const arc = (r, from, to, n, x = 0, y = 0, q = r) => Array.from({ length: n + 1 }, (_, i) => { const a = (from + (to - from) * i / n) * DEG; return [x + r * Math.cos(a), y + q * Math.sin(a)]; });
const round = (r, n = 28) => arc(r, 0, 360, n).slice(1);
const rect = (x, y, w, h) => [[x, y], [x + w, y], [x + w, y + h], [x, y + h]];
// A flower or a tree crown: n round lobes
const lobes = (r, n, deep = .12, per = 8) => Array.from({ length: n * per }, (_, i) => { const a = i / (n * per) * TAU, q = r * (1 - deep + deep * 2 * Math.abs(Math.sin(a * n / 2)) ** .8 - deep); return [q * Math.cos(a), q * Math.sin(a)]; });
const rays = (r, n) => Array.from({ length: n * 4 }, (_, i) => { const a = (i + .5) / (n * 4) * TAU, q = i % 4 < 2 ? r : r * .74; return [q * Math.cos(a), q * Math.sin(a)]; });
// A leaf from the origin upwards; fat 0..1 puts its widest place lower or higher
const leaf = (l, w, low = .42, n = 9) => { const side = Array.from({ length: n - 1 }, (_, i) => { const t = (i + 1) / n, k = Math.log(.5) / Math.log(low); return [w / 2 * Math.sin(Math.PI * t ** k) ** .85, l * t]; }); return [[0, 0], ...side, [0, l], ...side.map(([x, y]) => [-x, y]).reverse()]; };
// Ground with a wavy or tufted upper edge from a to b; high(x) is its height
const land = (a, b, high, n = 40) => [[a, -.002], [b, -.002], ...Array.from({ length: n + 1 }, (_, i) => { const x = b + (a - b) * i / n; return [x, high(x)]; })];
const bumps = (x, size, deep) => deep * Math.abs(Math.sin(x / size * Math.PI)) ** .7;
// How ground ends at its outer side x = b: a round shoulder instead of a straight cut
const shoulder = (x, b, w = .014) => Math.sqrt(Math.max(0, 1 - Math.max(0, 1 - (b - x) / w) ** 2));
// Rounds the corners of an outline, except those in `sharp`
const soft = (p, sharp = [], times = 2) => { let list = p.map(([x, y], i) => [x, y, sharp.includes(i)]); for (; times > 0; times--) list = list.flatMap((a, i) => { const b = list[(i + 1) % list.length], at = t => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, false]; return [...a[2] ? [a] : [at(.25)], ...b[2] ? [] : [at(.75)]]; }); return list.map(([x, y]) => [x, y]); };
const TULIP = soft([[0, 0], [.0055, .002], [.0075, .008], [.0068, .017], [.0034, .0115], [0, .018], [-.0034, .0115], [-.0068, .017], [-.0075, .008], [-.0055, .002]], [3, 4, 5, 6, 7]);
const mirror = p => p.map(([x, y]) => [-x, y]);

// A flat outline as a sheet of card. Its front is at z = 0, so a thing at z = one card lies on it.
function sheet(points, thick) {
  let p = points, area = 0; p.forEach(([x, y], i) => { const [u, v] = p[(i + 1) % p.length]; area += x * v - u * y; }); if (area < 0) p = [...p].reverse();
  const cut = triangulate(p.map(([x, y]) => [x, y, 0]), [0, 0, 1]); if (!cut) throw new Error('This outline crosses itself: ' + JSON.stringify(points.slice(0, 4)));
  const pos = [], nor = [], uv = [], idx = [], put = (x, y, z, n) => { pos.push(x, y, z); nor.push(...n); uv.push(x / .09, (y + z) / .09); return pos.length / 3 - 1; };
  for (const [z, s] of [[0, 1], [-thick, -1]]) { const at = p.map(([x, y]) => put(x, y, z, [0, 0, s])); for (const [a, b, c] of cut) idx.push(...s > 0 ? [at[a], at[b], at[c]] : [at[a], at[c], at[b]]); }
  p.forEach(([x, y], i) => { const [u, v] = p[(i + 1) % p.length], l = Math.hypot(u - x, v - y), n = [(v - y) / l, (x - u) / l, 0], a = put(x, y, -thick, n), b = put(u, v, -thick, n), c = put(u, v, 0, n), d = put(x, y, 0, n); idx.push(a, b, c, a, c, d); });
  return { pos: Float32Array.from(pos), nor: Float32Array.from(nor), uv: Float32Array.from(uv), idx: Uint32Array.from(idx), groups: [{ start: 0, count: idx.length, mat: 0 }] };
}
let kept = null;   // the fibre of the paper, painted once
function fibre() { if (!kept) { const { rgba, w, h } = texture('paper', 256, 7); for (let i = 0; i < rgba.length; i += 4) rgba[i] = rgba[i + 1] = rgba[i + 2] = Math.round(mix(244, rgba[i], .7)); kept = makeAsset('image/png', encodePNG(rgba, w, h)); } return kept; }

// ---- How the book folds ----
const ease = t => t * t * t * (t * (6 * t - 15) + 10);
const foldAt = i => CLOSED * (1 - ease(i / STEPS)), timeAt = i => r5(OPEN[0] + (OPEN[1] - OPEN[0]) * i / STEPS);
// How far a row leans to the viewer when the right half still has `fold` degrees to go: 0 = it stands, 90 = it lies in the shut book
function lean(fold) { const half = fold / 2 * DEG, up = Math.atan2(Math.sin(YAW * DEG), Math.cos(YAW * DEG) * Math.sin(half)); return half < 1e-6 ? 0 : Math.acos(Math.sin(up) * Math.cos(half)) / DEG; }

function make() {
  const edits = [], stored = new Set(); let next = 1;
  const set = (id, path, value) => edits.push({ op: 'set', id, path, value });
  const add = (letter, type, value) => { const id = letter + next++; edits.push({ op: 'add', type, id, value }); return id; };
  const asset = (id, value) => { if (!stored.has(id)) { stored.add(id); edits.push({ op: 'add', type: 'asset', id, value: value() }); } return id; };
  const mat = (name, look, change = {}) => { const { map, ...m } = finish(look); return add('m', 'material', { ...m, name, ...change }); };
  const obj = (name, kind, source, material, parent = null, t = [0, 0, 0], r = [0, 0, 0], s = [1, 1, 1]) => add('o', 'object', { name, kind, parent, source, mat: material, transform: { t: t.map(r5), r: r.map(r5), s } });
  const group = (name, parent, t, r, s) => obj(name, 'group', {}, null, parent, t, r, s);
  const keys = (id, path, ...list) => { for (const [t, value, how = 'ease-in-out'] of list) edits.push({ op: 'keyframe', id, path, t, value, ease: how }); };
  const folds = (id, path, value) => keys(id, path, ...Array.from({ length: STEPS + 1 }, (_, i) => [timeAt(i), r5(value(foldAt(i))), 'linear']));
  // A piece of card. The same outline is stored once, under the name `key`.
  const cut = (name, key, outline, material, parent, t, r, s, thick = CARD) => obj(name, 'mesh', { shape: 'asset', asset: asset(key + '.mesh', () => makeAsset('model/x-denbox-mesh', packMesh(sheet(outline, thick)))), mats: [] }, material, parent, t, r, s);
  const wire = (name, points, radius, material, parent) => obj(name, 'curve', { points: points.map(p => p.map(r5)), radius, segs: 10, sides: 6 }, material, parent);

  set('look', 'brightness', .82); set('look', 'backdrop', [.93, .81, .69]); set('anim', 'length', 5.5); set('camera', 'eye', [.150, .375, .815]); set('camera', 'target', [-.006, .068, .010]); set('camera', 'fov', 31);

  // ---- Papers ----
  const grain = asset('paper.png', fibre), paper = (name, color) => mat(name, 'paper', { color, map: grain });
  const cream = paper('Cream paper', [.97, .94, .87]), glow = paper('Window paper', [1, .90, .62]), white = paper('White paper', [.985, .975, .95]), sky = paper('Sky paper', [.58, .80, .88]), night = paper('Night paper', [.24, .34, .55]), lawn = paper('Lawn paper', [.67, .75, .47]), sage = paper('Sage paper', [.50, .66, .47]), moss = paper('Moss paper', [.33, .53, .36]), pine = paper('Pine paper', [.15, .35, .29]);
  const coral = paper('Coral paper', [.93, .43, .34]), blush = paper('Blush paper', [.97, .72, .67]), butter = paper('Butter paper', [.985, .79, .38]), sand = paper('Sand paper', [.93, .82, .65]), bark = paper('Bark paper', [.52, .36, .27]), pond = paper('Pond paper', [.36, .62, .70]), plum = paper('Plum paper', [.52, .30, .46]), lilac = paper('Lilac paper', [.71, .47, .61]);
  const cloth = mat('Cover cloth', 'linen', { color: [.13, .37, .41], map: grain }), foil = mat('Gold foil', 'brass', { color: [1, .84, .56], rough: .4, metal: .4 }), table = mat('Table', 'clay', { color: [.86, .74, .66], rough: .95 });
  const eye = [.156, .805], l = Math.hypot(...eye); obj('Table top', 'mesh', { shape: 'plane', w: 4, d: 5.2 }, table, null, [eye[0] - eye[0] / l * 2, 0, eye[1] - eye[1] / l * 2], [0, Math.atan2(eye[0], eye[1]) / DEG, 0]);

  // ---- The book: two halves that meet at the hinge, a hair above the pages ----
  const book = group('Pop-up book', null), flat = [-90, 0, 0]; keys(book, 'transform.t.0', [OPEN[0], .085], [OPEN[1], 0]);
  const hinge = { '-1': group('Left half', book, [0, THICK, 0]), 1: group('Right half', book, [0, THICK, 0]) }; folds(hinge[1], 'transform.r.2', f => f);
  const word = s => s < 0 ? 'left' : 'right', own = s => s < 0 ? '-left' : '', way = (s, p) => s < 0 ? mirror(p) : p;
  const corner = (w, d, r) => [[0, -d / 2], ...arc(r, -90, 0, 6, w - r, r - d / 2), ...arc(r, 0, 90, 6, w - r, d / 2 - r), [0, d / 2]];
  for (const s of [-1, 1]) {
    const half = hinge[s];
    cut('Cover', 'cover' + own(s), way(s, corner(WIDE + .007, DEEP + .014, .007)), cloth, half, [0, .0028 - THICK, 0], flat, undefined, .0028);
    // Three thick pages, each a little shorter than the one below, so that the edge shows them
    for (let i = 0; i < 3; i++) cut('Page ' + (i + 1), 'page' + (i + 1) + own(s), way(s, corner(WIDE - i * .0007, DEEP - i * .0012, .003)), cream, half, [0, .0019 * (i + 1) + .0028 - THICK, 0], flat, undefined, .0018);
    const edge = .009, bend = z => .006 * Math.sin(z * 26 + 1), wide = z => .0165 + .012 * Math.max(0, z / DEEP + .1), ends = [.5 * DEEP - edge, edge - .5 * DEEP], line = Array.from({ length: 25 }, (_, i) => ends[0] + (ends[1] - ends[0]) * i / 24);
    // Lying things: x to the outside, y away from the viewer
    cut('Lawn', 'lawn' + own(s), way(s, corner(WIDE - edge, DEEP - 2 * edge, .006)), lawn, half, [0, -.0010, 0], flat, undefined, .0006);
    cut('Garden path', 'path' + own(s), [[0, -ends[0]], [0, -ends[1]], ...line.map(z => [s * wide(z) + bend(z), -z]).reverse()], sand, half, [0, -.0005, 0], flat, undefined, .0006);
  }
  const spine = group('Spine', book); obj('Spine cloth', 'mesh', { shape: 'box', w: 2 * THICK, h: .0016, d: DEEP + .014 }, cloth, spine, [THICK, .0008, 0]);
  folds(spine, 'transform.r.2', f => f / 2); folds(spine, 'transform.s.0', f => Math.max(.002, Math.sin(f / 2 * DEG)));

  // ---- Rows, from the back to the front ----
  // draw(s, half, put): s is -1 on the left and 1 on the right. put() mirrors outlines and places, and lays `level` cards on the row.
  const row = (name, z, draw) => { for (const s of [-1, 1]) {
    const g = group(name + ', ' + word(s), hinge[s], [0, 0, z], [0, s * YAW, 0]); folds(g, 'transform.r.0', lean);
    draw(s, g, (what, key, outline, material, x = 0, y = 0, level = 0, turn = 0, size = 1, parent = g) => cut(what, key + own(s), way(s, outline), material, parent, [s * x, y, level * CARD], [0, 0, s * turn], [size, size, 1]));
  } };
  const sway = (id, by, late) => keys(id, 'transform.r.2', [3.25 + late, 0], [3.75 + late, by], [4.5 + late, -by * .5], [5 + late, 0]);
  const crown = (put, name, x, y, r, dark, light, dots) => { put(name + ' trunk', 'trunk', rect(-.0022, -.002, .0044, .07), bark, x, 0, 1); put(name + ' crown', 'crown', lobes(.03, 9), dark, x, y, 2, 0, r / .03); put(name + ' light', 'crown', lobes(.03, 9), light, x - .004, y + .004, 3, 20, r / .03 * .68); if (dots) for (const [i, [u, v]] of [[-.45, -.36], [.30, -.58], [.52, .19], [-.15, .60], [-.04, 0], [-.62, .22], [.24, .42]].entries()) put(name + ' blossom ' + (i + 1), 'blossom', lobes(.0042, 5, .16, 6), dots, x + u * r, y + v * r, 4, i * 31); };
  const cypress = (put, name, x, tall, dark, light) => { put(name, 'cypress', leaf(.12, .034, .36, 14), dark, x, .002, 1, 0, tall / .12); put(name + ' light', 'cypress', leaf(.12, .034, .36, 14), light, x - .001, .010, 2, 0, tall / .12 * .72); };

  row('Sky', -.090, (s, g, put) => {
    put('Sky', 'sky', land(0, .176, x => .205 - 2.9 * x * x + bumps(x + .014, .028, .009), 60), sky);
    // The other side is the night: it is what shows while the book is still nearly shut
    put('Night', 'sky', land(0, .176, x => .205 - 2.9 * x * x + bumps(x + .014, .028, .009), 60), night, 0, 0, -1, 0, .985);
    if (s < 0) put('Moon', 'moon', [...arc(.022, 60, 300, 26), ...arc(.0191, 268, 92, 20, .0113, 0)], butter, .078, .122, -2);
    const star = Array.from({ length: 10 }, (_, i) => { const a = (90 + i * 36) * DEG, q = i % 2 ? .0022 : .0052; return [q * Math.cos(a), q * Math.sin(a)]; });
    for (const [i, [x, y, q]] of (s < 0 ? [[.030, .165, 1], [.036, .105, .6], [.120, .140, .7], [.142, .092, 1], [.056, .066, .8], [.108, .058, .6]] : [[.028, .140, .7], [.062, .168, .9], [.086, .118, 1.1], [.128, .130, .7], [.146, .078, .9], [.050, .080, .6], [.102, .056, .8]]).entries()) put('Star ' + (i + 1), 'star', star, butter, x, y, -2, i * 23, q);
    const lump = (x, at, r) => Math.sqrt(Math.max(0, r * r - (x - at) ** 2)), cloud = land(-.028, .028, x => Math.max(.001, lump(x, -.018, .009), lump(x, -.003, .015), lump(x, .015, .012)), 44);
    put('Cloud', 'cloud', cloud, white, s < 0 ? .098 : .050, s < 0 ? .118 : .152, 1.5); if (s < 0) put('Small cloud', 'cloud', cloud, white, .042, .158, 1.5, 0, .7);
    if (s > 0) { const sun = group('Sun', g, [.104, .058, CARD]); cut('Sun rays', 'rays', rays(.034, 16), butter, sun, [0, 0, 0]); cut('Sun face', 'disc', round(.021, 36), coral, sun, [0, 0, CARD]); keys(sun, 'transform.t.1', [3.25, .058], [4.75, .128]); keys(sun, 'transform.r.2', [3.25, 0], [5.5, 45]); }
    put('Far hill', 'far-hill', land(0, .176, x => .076 + .020 * Math.sin(x * 34 + (s < 0 ? 2.4 : -.9)) + (s < 0 ? -.004 : .004)), sage, 0, 0, 3);
    put('Near hill', 'near-hill', land(0, .176, x => .052 + .014 * Math.sin(x * 40 + (s < 0 ? -.4 : 1.9))), moss, 0, 0, 4);
  });

  row('Glasshouse', -.046, (s, g, put) => {
    const R = .056, wall = .062, roof = .052, high = x => wall + roof * Math.sqrt(Math.max(0, 1 - (x / R) ** 2));
    put('Glass', 'glass', [[0, -.002], [R, -.002], ...arc(R, 0, 90, 16, 0, wall, roof)], glow);
    for (const [i, [turn, size]] of [[-62, .62], [-34, .86], [-6, 1], [24, .9], [52, .66]].entries()) put('Palm leaf ' + (i + 1), 'big-leaf', leaf(.05, .013), i % 2 ? sage : moss, .028, .018, .5 + i % 2 * .4, turn, size);
    put('Palm pot', 'pot', [[-.0062, 0], [.0062, 0], [.0085, .011], [-.0085, .011]], cream, .028, .009, 1.4);
    const bar = (name, key, p) => put(name, key, p, pine, 0, 0, 2);
    bar('Frame', 'frame', [[R + .001, 0], [R + .001, wall], ...arc(R + .001, 0, 90, 16, 0, wall, roof + .001).slice(1), ...arc(R - .0025, 90, 0, 16, 0, wall, roof - .0025), [R - .0025, 0]]);
    for (const [i, x] of [0, .0185, .037].entries()) bar('Upright ' + (i + 1), 'upright' + i, rect(x - (i ? .0008 : 0), 0, i ? .0016 : .0009, high(x) - .001));
    for (const [i, y] of [.032, wall, .088].entries()) { const w = y > wall ? R * Math.sqrt(1 - ((y - wall) / roof) ** 2) : R; bar('Crossbar ' + (i + 1), 'crossbar' + i, rect(0, y, w - .001, .0016)); }
    put('Low wall', 'low-wall', rect(0, -.002, R + .003, .012), coral, 0, 0, 3); put('Roof tip', 'tip', [[0, 0], [.003, 0], [.0014, .005], [.0036, .009], [0, .016]], butter, 0, wall + roof - .001, 1);
    put('Bushes', 'bushes', land(R + .002, .172, x => (.016 + bumps(x, .023, .010)) * shoulder(x, .172), 56), pine);
    if (s < 0) { cypress(put, 'Cypress 1', .078, .112, pine, moss); crown(put, 'Plum tree', .112, .078, .027, plum, lilac, blush); cypress(put, 'Cypress 2', .149, .096, moss, sage); }
    else { crown(put, 'Orange tree', .084, .080, .027, moss, sage); for (const [i, [x, y]] of [[.072, .070], [.092, .064], [.098, .085], [.080, .096], [.083, .080]].entries()) put('Orange ' + (i + 1), 'berry', round(.0032, 14), coral, x, y, 4); cypress(put, 'Cypress 3', .121, .118, pine, moss); crown(put, 'Round tree', .154, .055, .020, pine, moss); }
  });

  // Roses: a dark flower, a lighter one on it and a heart
  const rose = (put, n, x, y, r, a, b, level) => { put('Rose ' + n, 'rose', lobes(.008, 7, .16, 7), a, x, y, level, n * 37, r / .008); put('Rose ' + n + ' inside', 'rose', lobes(.008, 7, .16, 7), b, x, y, level + 1, n * 61, r / .008 * .58); };
  row('Hedge', -.004, (s, g, put) => {
    put('Hedge', 'hedge', land(.034, .172, x => (.030 + .008 * Math.cos((x - .034) * 45) + bumps(x - .034, .0172, .006)) * shoulder(x, .172), 64), moss);
    put('Hedge light', 'hedge-light', land(.040, .168, x => (.018 + bumps(x - .034, .0125, .005)) * shoulder(x, .168), 60), sage, 0, 0, 1);
    put('Arch', 'arch', [[.030, -.002], [.038, -.002], [.038, .052], ...arc(.038, 0, 90, 14, 0, .052).slice(1), ...arc(.030, 90, 0, 14, 0, .052)], white, 0, 0, 1.5);
    for (let i = 0; i < 9; i++) { const a = -18 + i * 13, low = Math.min(0, a), x = .034 * Math.cos(Math.max(0, a) * DEG), y = .052 + .034 * Math.sin(Math.max(0, a) * DEG) + low * .0009; put('Arch leaf ' + (i + 1), 'small-leaf', leaf(.012, .0065), i % 3 ? moss : pine, x, y, 2.5, a - 90 + (i % 2 ? 62 : -62)); }
    [[.036, .026, .0062], [.0335, .058, .0075], [.027, .074, .0062], [.013, .084, .0076]].forEach(([x, y, r], i) => rose(put, i + 1, x, y, r, i % 2 ? coral : blush, i % 2 ? blush : white, 3.5));
    [[.062, .026, .0070], [.083, .016, .0055], [.104, .027, .0068], [.127, .018, .0058], [.150, .028, .0068]].forEach(([x, y, r], i) => rose(put, i + 5, x, y, r, i % 2 ? white : coral, i % 2 ? butter : blush, 2));
  });

  row('Flowers', .038, (s, g, put) => {
    put('Path step', 'step', land(0, .026, () => .0045, 4), sand);
    put('Grass', 'grass', [[.026, -.002], [.172, -.002], ...Array.from({ length: 53 }, (_, i) => [.172 - i * .146 / 52, i % 2 ? .015 + .004 * Math.sin(i * 1.9) : .007])], sage, 0, 0, 1);
    const kinds = s < 0 ? 'tdtbdtbd' : 'tdbdtbtd', count = { t: 0, d: 0, b: 0 }, names = { t: 'Tulip', d: 'Daisy', b: 'Bellflower' };
    [...kinds].forEach((k, i) => {
      const x = .036 + i * .0178, tall = .034 + .011 * Math.sin(i * 2.3 + s) + (i % 2 ? .009 : 0), f = group(names[k] + ' ' + ++count[k], g, [s * x, 0, 0]), on = (what, key, p, m, y, level, turn = 0, size = 1, dx = 0) => put(what, key, p, m, dx, y, level, turn, size, f);
      on('Stem', 'stem' + i, rect(-.0007, -.002, .0014, tall + (k === 't' ? .006 : k === 'd' ? .010 : .012)), pine, 0, 0);
      on('Leaf left', 'blade', leaf(.024, .0055), moss, .002, -1, 24); on('Leaf right', 'blade', leaf(.024, .0055), moss, .002, -1, -20, .85);
      if (k === 't') { on('Flower', 'tulip', TULIP, i % 3 ? coral : butter, tall, 1); on('Petal', 'petal', leaf(.0125, .0075), i % 3 ? blush : coral, tall + .001, 2); }
      if (k === 'd') { on('Flower', 'daisy', lobes(.0098, 10, .2, 6), white, tall + .008, 1, i * 11); on('Heart', 'berry', round(.0032, 14), butter, tall + .008, 2); }
      if (k === 'b') { for (let j = 0; j < 4; j++) on('Bell ' + (j + 1), 'bell', leaf(.0095, .0085, .6), j % 2 ? blush : plum, tall - .006 + j * .0055, 1 + j % 2, j === 3 ? 0 : j % 2 ? 58 : -58, 1 - j * .1); }
      sway(f, (i % 2 ? 1 : -1) * 4, i % 3 * .25);
    });
  });

  row('Fence', .092, (s, g, put) => {
    const comb = []; for (let i = 0; i < 13; i++) { const x = .032 + i * .0109; comb.push([x, .006], [x, .021], [x + .0032, .0255], [x + .0064, .021], [x + .0064, .006]); }
    put('Pickets', 'pickets', [[.032, 0], ...comb.slice(1), [.1692, 0]], white); put('Rail', 'rail', rect(.030, .0125, .140, .0028), white, 0, 0, 1);
    put('Gate post', 'post', [[.0255, -.002], [.0305, -.002], [.0305, .030], [.028, .0335], [.0255, .030]], white, 0, 0, 1); put('Step', 'gate-step', rect(0, -.002, .0255, .0035), sand);
    const gate = group('Gate ' + word(s), g, [s * .0255, .003, 0]), leafs = [[0, 0]]; for (let i = 0; i < 3; i++) { const x = -.0012 - i * .0082, y = .023 - i * .0035; leafs.push([x, .003], [x, y - .003], [x - .003, y], [x - .006, y - .003], [x - .006, .003]); } leafs.push([-.0250, .003], [-.0250, 0]); leafs.splice(1, 1, [0, .003], [-.0012, .003]);
    cut('Gate pickets', 'gate' + own(s), way(s, leafs), white, gate); cut('Gate rail', 'gate-rail' + own(s), way(s, rect(-.0250, .009, .0250, .0025)), white, gate, [0, 0, CARD]);
    keys(gate, 'transform.r.1', [3, 0], [4.25, s * -68]);
  });

  // ---- On the lawn, in front of the flowers ----
  const lie = (name, key, p, m, half, x, z, level, turn = 0, size = 1) => cut(name, key, p, m, half, [x, level * .0008 - .0004, z], [-90, turn, 0], [size, size, 1], .0008);
  const water = Array.from({ length: 40 }, (_, i) => { const a = i / 40 * TAU; return [.040 * Math.cos(a) * (1 + .10 * Math.sin(2 * a + 1)), .0155 * Math.sin(a) * (1 + .14 * Math.cos(3 * a))]; });
  const left = hinge[-1], right = hinge[1];
  lie('Pond bank', 'pond', water, white, left, -.108, .104, 0, 0, 1.12); lie('Pond', 'pond', water, pond, left, -.108, .104, 1);
  for (const [i, [x, z, q]] of [[-.124, .093, .9], [-.082, .108, 1.25], [-.090, .099, .75]].entries()) lie('Lily pad ' + (i + 1), 'pad', [[0, 0], ...arc(.0052, 25, 335, 16)], sage, left, x, z, 2, i * 80, q);
  lie('Water lily', 'daisy', lobes(.0098, 10, .2, 6), blush, left, -.081, .107, 3, 0, .5);
  for (const [i, [x, z, m]] of [[.052, .098, blush], [.071, .117, butter], [.146, .088, white], [.162, .114, blush], [.170, .086, butter], [.092, .090, white]].entries()) lie('Lawn flower ' + (i + 1), 'daisy', lobes(.0098, 10, .2, 6), m, right, x, z, 0, i * 40, .55);

  // Small things that lie flat and lift on a tab when the pages are open
  const tab = (name, half, x, z, y, turn, late, size) => { const g = group(name, half, [x, y, z], [0, turn, 0], [size, size, 1]); keys(g, 'transform.r.0', [3.25 + late, -90], [4 + late, 0]); return g; };
  const duck = soft([[-.0125, .0105], [-.009, .003], [-.004, 0], [.006, 0], [.010, .003], [.0105, .008], [.009, .013], [.0045, .013], [.0035, .009], [-.002, .0072], [-.007, .0076]], [0]);
  for (const [i, [x, z, size]] of [[-.106, .105, 1.15], [-.1345, .111, .60]].entries()) {
    const g = tab(i ? 'Duckling' : 'Duck', left, x, z, .0022, -6, i * .25, size), on = (name, key, p, m, u, v, level, turn = 0, q = 1) => cut(name, key, p, m, g, [u, v, level * CARD * .7], [0, 0, turn], [q, q, 1], CARD * .7);
    on('Body', 'duck', duck, butter, 0, 0, 0); on('Beak', 'beak', soft([[0, .0016], [.0055, -.0002], [0, -.0016]], [0, 2]), coral, .0100, .0140, 0); on('Head', 'duck-head', round(.0041, 24), butter, .0072, .0143, 1); on('Eye', 'duck-eye', round(.0007, 10), pine, .0084, .0152, 1.6); on('Wing', 'duck-wing', leaf(.0115, .0062, .38), sand, .0050, .0036, 1, 76);
    keys(g, 'transform.r.2', [4 + i * .25, 0], [4.5 + i * .25, i ? -5 : 4], [5.25 + i * .25, 0]);
  }
  const can = tab('Watering can', right, .118, .104, .0012, 8, .25, 1.15), piece = (name, key, p, m, x, y, level, turn = 0) => cut(name, key, p, m, can, [x, y, level * CARD], [0, 0, turn]);
  piece('Handle', 'can-handle', [...arc(.0078, -80, 100, 18, 0, 0, .0072), ...arc(.0060, 100, -80, 18, 0, 0, .0054)], coral, .0075, .0100, 0); piece('Spout', 'can-spout', [[0, 0], [0, .0045], [-.0105, .0145], [-.0125, .0130]], coral, -.0055, .0030, 0); piece('Rose head', 'can-head', soft([[-.0032, -.0012], [.0032, -.0012], [.0022, .0014], [-.0022, .0014]], [], 1), butter, -.0170, .0168, 1, 42);
  piece('Can', 'can', [[-.0082, 0], [.0082, 0], [.0070, .0150], [-.0070, .0150]], coral, 0, 0, 1); piece('Band', 'can-band', [[-.0079, 0], [.0079, 0], [.0076, .0026], [-.0076, .0026]], butter, 0, .0040, 1.6); piece('Rim', 'can-rim', rect(-.0077, 0, .0154, .0018), butter, 0, .0142, 1.6);

  // ---- Foil on the cover: an arch, a tulip under it and small stars. Seen from outside, so it lies on the back of the right half ----
  const sign = group('Cover foil', right, [.104, -THICK - .0001, 0], [-90, 0, 180]), stamp = (name, key, p, x = 0, y = 0, turn = 0, size = 1) => cut(name, key, p, foil, sign, [x, y, .0004], [0, 0, turn], [size, size, 1], .0004);
  const hoop = (r, foot) => [[r, foot], ...arc(r, 0, 180, 28), [-r, foot], [.0012 - r, foot], ...arc(r - .0012, 180, 0, 28), [r - .0012, foot]];
  for (const [i, r] of [.068, .063, .050].entries()) stamp('Foil arch ' + (i + 1), 'hoop' + i, hoop(r, -.080), 0, .030);
  stamp('Foil ground', 'foil-ground', rect(-.068, -.0512, .136, .0012)); stamp('Foil stem', 'foil-stem', rect(-.0009, -.050, .0018, .062)); stamp('Foil tulip', 'tulip-foil', TULIP, 0, .012, 0, 2);
  for (const [i, [y, turn, size]] of [[-.048, 38, 1], [-.048, -38, 1], [-.026, 44, .7], [-.026, -44, .7]].entries()) stamp('Foil leaf ' + (i + 1), 'foil-leaf', leaf(.038, .010), 0, y, turn, size);
  for (let i = 0; i < 9; i++) { const a = (i * 22.5) * DEG; stamp('Foil dot ' + (i + 1), 'foil-dot', round(.0016, 12), .0565 * Math.cos(a), .030 + .0565 * Math.sin(a)); }

  // ---- Left over from the making ----
  const rest = group('Paper scraps', null), scrap = (name, key, p, m, x, z, turn, size) => cut(name, key, p, m, rest, [x, .0012, z], [-90, turn, 0], [size, size, 1]);
  scrap('Loose leaf 1', 'big-leaf', leaf(.05, .015), moss, -.122, .200, 62, .7); scrap('Loose leaf 2', 'big-leaf', leaf(.05, .015), sage, -.084, .206, -40, .5); scrap('Loose daisy', 'daisy', lobes(.0098, 10, .2, 6), white, -.160, .176, 10, 1.1); scrap('Loose heart', 'berry', round(.0032, 14), butter, -.104, .186, 0, 1.2);

  // ---- Butterflies on wires. In the shut book their wings are flat ----
  const parts = { row: edits.filter(e => e.type === 'object').map(e => [e.value.name, e.id]) }, find = name => parts.row.find(p => p[0] === name)[1];
  const wing = [[0, .001], [.004, .0095], [.0115, .0125], [.0135, .007], [.009, .0005], [.0105, -.0055], [.006, -.0095], [.0008, -.003]], round2 = soft(wing, [0, 7]);
  for (const [i, [where, x, y, x2, y2, size, a, b]] of [['Flowers, left', -.070, .02, -.052, .086, 1.1, coral, butter], ['Hedge, right', .050, .02, .056, .128, 1.05, coral, butter], ['Flowers, right', .140, .02, .148, .084, .9, blush, white]].entries()) {
    const g = find(where); wire('Butterfly wire ' + (i + 1), [[x, y, -.002], [x, y + .03, -.002], [x2, y2 - .03, -.002], [x2, y2, -.002]], .00035, foil, g);
    const fly = group('Butterfly ' + (i + 1), g, [x2, y2, 0], [0, 0, i % 2 ? 14 : -16], [size, size, size]); cut('Body', 'body', leaf(.014, .0024, .5), pine, fly, [0, -.006, .0008]);
    for (const s of [-1, 1]) { const w = group('Wing ' + word(s), fly); cut('Wing paper', 'wing' + own(s), way(s, round2), a, w); cut('Wing spot', 'spot' + own(s), way(s, round2.map(([p, q]) => [p * .5 + .003, q * .5 + .001])), b, w, [0, 0, .0006], undefined, undefined, .0006);
      keys(w, 'transform.r.1', [3 + i * .25, 0], ...[62, 18, 62, 18, 40].map((v, j) => [3.25 + i * .25 + j * .25, -s * v])); }
  }

  // ---- Light ----
  add('l', 'light', { name: 'Morning sun', type: 'sun', dir: [.36, -.70, -.60], color: [1, .945, .86], intensity: 2.7, size: .018 });
  return apply(emptyScene('Pop-up garden'), edits).scene;
}

/** One entry for the list of starter scenes: {id, name, about, make}. make() gives a new, checked scene. */
export const start_garden = { id: 'popup', name: 'Pop-up garden', about: 'A paper book opens and a garden stands up on its pages. Every row folds with the covers, like a real one.', make };
