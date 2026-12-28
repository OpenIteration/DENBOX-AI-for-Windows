// Starter scene: an architect's paper model of a small house, 1:50. The roof lifts, the upper floor follows on brass pins and the front wall folds down; then it closes again.
// Every sheet is one thing with a plain name. A layer is a group: move, hide or turn it and all that stands on it comes along.
import { apply, emptyScene, makeAsset, packMesh } from './model.mjs';
import { box, cylinder, merge, transform, triangulate, mesh } from './mesh.mjs';
import { compose, RAD } from './math.mjs';
import { encodePNG } from './codec.mjs';
import { finish, texture } from './looks.mjs';

const r5 = x => { const y = Math.round(x * 1e5) / 1e5; return y === 0 ? 0 : y; }, sorted = list => [...new Set(list.map(r5))].sort((a, b) => a - b);

// ---- Shapes ----
// A sheet of card, standing up: x to both sides of the middle, y from 0 to its upper edge, t thick.
// top is the upper edge as [x, height] from left to right; holes are [left, low, right, high] and stay below the lowest place of that edge.
function sheet(top, t, holes = []) {
  const pos = [], nor = [], uv = [], idx = [], xs = sorted([...top.map(p => p[0]), ...holes.flatMap(h => [h[0], h[2]])]), low = Math.min(...top.map(p => p[1])), ys = sorted([0, low, ...holes.flatMap(h => [h[1], h[3]])]), z = t / 2;
  const face = (n, ...p) => { const k = pos.length / 3; for (const q of p) { pos.push(...q); nor.push(...n); uv.push(...n[2] ? [q[0] / .16 + .5, q[1] / .16] : [(q[0] + q[1]) / .16, q[2] / .16]); } for (let i = 2; i < p.length; i++) idx.push(k, k + i - 1, k + i); };
  const both = p => { face([0, 0, 1], ...p.map(([x, y]) => [x, y, z])); face([0, 0, -1], ...p.map(([x, y]) => [x, y, -z]).reverse()); };
  const edge = ([ax, ay], [bx, by]) => { const l = Math.hypot(bx - ax, by - ay); face([(by - ay) / l, (ax - bx) / l, 0], [ax, ay, z], [ax, ay, -z], [bx, by, -z], [bx, by, z]); };   // the card is on the left when going from a to b
  const height = x => { const i = Math.max(1, top.findIndex(p => p[0] >= x - 1e-9)), [a, b] = [top[i - 1], top[i]]; return Math.max(low, r5(a[1] + (b[1] - a[1]) * (x - a[0]) / (b[0] - a[0]))); };
  const card = (i, j) => { if (i < 0 || j < 0 || i > xs.length - 2 || j > ys.length - 2) return false; const x = (xs[i] + xs[i + 1]) / 2, y = (ys[j] + ys[j + 1]) / 2; return !holes.some(h => x > h[0] && x < h[2] && y > h[1] && y < h[3]); };
  for (let i = 0; i < xs.length - 1; i++) {
    const a = xs[i], b = xs[i + 1], ha = height(a), hb = height(b), more = ha > low || hb > low;
    for (let j = 0; j < ys.length - 1; j++) if (card(i, j)) {
      const c = ys[j], d = ys[j + 1]; both([[a, c], [b, c], [b, d], [a, d]]);
      if (!card(i, j - 1)) edge([a, c], [b, c]); if (!card(i + 1, j)) edge([b, c], [b, d]); if (!card(i - 1, j)) edge([a, d], [a, c]); if (!card(i, j + 1) && !(more && j === ys.length - 2)) edge([b, d], [a, d]);
    }
    if (!more) continue;
    both([[a, low], [b, low], ...hb > low ? [[b, hb]] : [], ...ha > low ? [[a, ha]] : []]); edge([b, hb], [a, ha]);
    if (!i && ha > low) edge([a, ha], [a, low]); if (i === xs.length - 2 && hb > low) edge([b, low], [b, hb]);
  }
  return mesh(pos, nor, uv, idx);
}
const put = (m, t, r = [0, 0, 0], s) => transform(m, compose(t, r.map(x => x * RAD), s));
// Blocks glued to one thing: [x, floor, z, width, height, depth]
const blocks = list => merge(list.map(([x, y, z, w, h, d]) => put(box(w, h, d), [x, y + h / 2, z])));
// A tree top: round discs that cross each other, as cut from card
const crown = r => merge([...[0, 60, 120].map(a => put(cylinder(r, .0012, 48), [0, 0, 0], [90, a, 0])), ...[-.5, 0, .5].map(h => put(cylinder(r * Math.sqrt(1 - h * h) * .97, .0012, 48), [0, h * r, 0]))]);
// Card cut along any outline, standing up like sheet(). The outline goes counter-clockwise.
function cutout(line, t) {
  const pos = [], nor = [], uv = [], idx = [], z = t / 2, n = line.length, tris = triangulate(line.map(([x, y]) => [x, y, 0]), [0, 0, 1]), add = (p, d) => { pos.push(...p); nor.push(...d); uv.push(p[0] / .16, p[1] / .16); };
  for (const side of [1, -1]) { const k = pos.length / 3; for (const [x, y] of line) add([x, y, side * z], [0, 0, side]); for (const [a, b, c] of tris) idx.push(k + a, ...side > 0 ? [k + b, k + c] : [k + c, k + b]); }
  line.forEach(([ax, ay], i) => { const [bx, by] = line[(i + 1) % n], l = Math.hypot(bx - ax, by - ay), d = [(by - ay) / l, (ax - bx) / l, 0], k = pos.length / 3; add([ax, ay, z], d); add([ax, ay, -z], d); add([bx, by, -z], d); add([bx, by, z], d); idx.push(k, k + 1, k + 2, k, k + 2, k + 3); });
  return mesh(pos, nor, uv, idx);
}
// A flat sheet w by d with one round opening. edge(angle) is how far the opening reaches from its middle, which lies at [cx, cz].
function opened(w, d, t, [cx, cz], edge) {
  const pos = [], nor = [], uv = [], idx = [], corners = [[1, 1], [-1, 1], [-1, -1], [1, -1]].map(([x, z]) => Math.atan2(z * d / 2 - cz, x * w / 2 - cx)), turn = a => (a + 2 * Math.PI) % (2 * Math.PI), y = t / 2;
  const angles = [...Array.from({ length: 96 }, (_, i) => i * Math.PI / 48).filter(a => corners.every(c => Math.abs(turn(c) - a) > .004)), ...corners.map(turn)].sort((a, b) => a - b);
  const inner = angles.map(a => { const l = edge(a); return [cx + l * Math.cos(a), cz + l * Math.sin(a)]; }), outer = angles.map(a => { const x = Math.cos(a), z = Math.sin(a), l = Math.min((w / 2 - Math.sign(x) * cx) / Math.max(1e-12, Math.abs(x)), (d / 2 - Math.sign(z) * cz) / Math.max(1e-12, Math.abs(z))); return [cx + l * x, cz + l * z]; });
  const quad = (n, ...p) => { const k = pos.length / 3; for (const q of p) { pos.push(...q); nor.push(...n); uv.push((q[0] + (n[1] ? 0 : q[2])) / .16, (n[1] ? -q[2] : q[1]) / .16); } idx.push(k, k + 1, k + 2, k, k + 2, k + 3); };
  angles.forEach((_, i) => {
    const j = (i + 1) % angles.length, [a, b, c, e] = [inner[i], inner[j], outer[j], outer[i]], at = ([x, z], h) => [x, h, z], wall = (p, q) => { const l = Math.hypot(q[0] - p[0], q[1] - p[1]); quad([(q[1] - p[1]) / l, 0, (p[0] - q[0]) / l], at(p, y), at(q, y), at(q, -y), at(p, -y)); };
    quad([0, 1, 0], at(a, y), at(b, y), at(c, y), at(e, y)); quad([0, -1, 0], at(e, -y), at(c, -y), at(b, -y), at(a, -y)); wall(e, c); wall(b, a);
  });
  return mesh(pos, nor, uv, idx);
}
// People are cut from card too and stand on a small round foot; 35 mm is 1.75 m
const person = () => {
  const right = [[.055, 0], [.145, 0], [.12, .30], [.112, .44], [.15, .44], [.172, .47], [.142, .76], [.10, .815], [.036, .838]], left = [[-.036, .838], [-.10, .815], [-.15, .74], [-.168, .47], [-.145, .44], [-.12, .45], [-.125, .30], [-.165, 0], [-.075, 0], [-.004, .36]];
  const head = Array.from({ length: 19 }, (_, i) => { const a = (-62 + i * 304 / 18) * RAD; return [.076 * Math.cos(a), .922 + .078 * Math.sin(a)]; });
  return merge([put(cutout([...right, ...head, ...left].map(([x, y]) => [x * .031, .0006 + y * .034]), .0012), [0, 0, 0]), put(cylinder(.0072, .0007, 32), [0, .00035, 0])]);
};
// A tuft of reed, cut as one comb of blades
const reed = (n, tall) => { const line = [[-n * .0011, 0], [n * .0011, 0]]; for (let i = n - 1; i >= 0; i--) { const x = (i - (n - 1) / 2) * .0022, h = tall * (.62 + .38 * Math.sin(i * 2.4 + 1)), lean = x * .55; if (i < n - 1) line.push([x + .0011, .0022]); line.push([x + lean + .0005, h * .8], [x + lean * 1.25, h], [x + lean - .0005, h * .8]); } return cutout(line, .0008); };

// ---- Pictures ----
const kept = new Map(), once = (key, make) => { if (!kept.has(key)) kept.set(key, makeAsset('image/png', make())); return kept.get(key); };
const fibre = () => once('fibre', () => { const { rgba, w, h } = texture('paper', 256, 7); return encodePNG(rgba, w, h); });
// The drawing the model stands on: front view, side view and plan in blue lines. Units are parts of 1000 of the width.
const drawing = () => once('drawing', () => {
  const w = 1200, h = 900, rgba = new Uint8Array(w * h * 4), k = w / 1000, ink = [58, 92, 128];
  for (let i = 0; i < rgba.length; i += 4) rgba.set([248, 246, 239, 255], i);
  let line = (ax, ay, bx, by, wide = 1.6, dark = 1) => {
    [ax, ay, bx, by, wide] = [ax, ay, bx, by, wide].map(x => x * k); const dx = bx - ax, dy = by - ay, l = dx * dx + dy * dy || 1;
    for (let y = Math.max(0, Math.floor(Math.min(ay, by) - wide)); y <= Math.min(h - 1, Math.max(ay, by) + wide); y++) for (let x = Math.max(0, Math.floor(Math.min(ax, bx) - wide)); x <= Math.min(w - 1, Math.max(ax, bx) + wide); x++) {
      const t = Math.max(0, Math.min(1, ((x - ax) * dx + (y - ay) * dy) / l)), c = dark * Math.max(0, Math.min(1, wide / 2 - Math.hypot(x - ax - dx * t, y - ay - dy * t) + .5)), i = (y * w + x) * 4; if (c) for (let j = 0; j < 3; j++) rgba[i + j] += (ink[j] - rgba[i + j]) * c;
    }
  };
  const path = (wide, ...p) => { for (let i = 2; i < p.length; i += 2) line(p[i - 2], p[i - 1], p[i], p[i + 1], wide); }, frame = (x, y, a, b, wide) => path(wide, x, y, x + a, y, x + a, y + b, x, y + b, x, y);
  for (let x = 40; x <= 960; x += 20) line(x, 30, x, 720, .8, .13); for (let y = 40; y <= 720; y += 20) line(30, y, 970, y, .8, .13);
  frame(30, 30, 940, 690, 2.4);
  // Front view and side view are drawn smaller in the strip that the model leaves free
  const whole = line, small = (dx, dy, s) => { line = (a, b, c, d, wide, dark) => whole(dx + a * s, dy + b * s, dx + c * s, dy + d * s, wide, dark); };
  small(180, 208, .72);
  line(60, 660, 470, 660, 3); frame(120, 536, 240, 124); path(2, 108, 540, 120, 536, 120, 500, 360, 500, 360, 536, 372, 540); path(2, 108, 502, 132, 440, 348, 440, 372, 502, 108, 502); line(120, 598, 360, 598);
  for (const x of [138, 168, 198, 290, 318]) frame(x, 614, 24, 30, 1.4); for (const x of [146, 172, 226, 280, 306]) frame(x, 552, 22, 28, 1.4); frame(246, 612, 24, 48, 2);
  // Side view, with the slope of the ground
  line(520, 660, 940, 660, 3); path(2, 620, 660, 620, 536, 702, 484, 784, 536, 784, 660); path(2, 606, 545, 702, 484, 798, 545); path(1.4, 520, 632, 560, 634, 590, 648, 620, 652); for (let i = 0; i < 24; i++) line(702 + 11 * Math.cos(i * .2618), 526 + 11 * Math.sin(i * .2618), 702 + 11 * Math.cos((i + 1) * .2618), 526 + 11 * Math.sin((i + 1) * .2618), 1.4); frame(650, 612, 34, 32, 1.4); frame(720, 612, 34, 32, 1.4);
  small(200, 208, .72);
  // Measures: a thin line with a slanted stroke at each end
  for (const [a, b, y] of [[120, 360, 690], [620, 784, 690]]) { line(a - 10, y, b + 10, y, 1.2); for (const x of [a, (a + b) / 2, b]) line(x - 6, y + 6, x + 6, y - 6, 2); }
  line = whole;
  // Plan
  frame(330, 90, 340, 230, 4); frame(338, 98, 324, 214, 1.4); line(520, 98, 520, 312, 3); for (let i = 0; i < 8; i++) line(530 + i * 12, 98, 530 + i * 12, 138, 1.2);
  return encodePNG(rgba, w, h);
});

// ---- The scene ----
function house() {
  const edits = [], stored = new Set(); let next = 1;
  const add = (letter, type, value) => { const id = letter + next++; edits.push({ op: 'add', type, id, value }); return id; };
  const asset = (key, value) => { if (!stored.has(key)) { stored.add(key); edits.push({ op: 'add', type: 'asset', id: key, value: value() }); } return key; };
  const mat = (id, name, change = {}) => add('m', 'material', { ...finish(id), map: null, name, ...change });
  const thing = (name, parent, source, material, t = [0, 0, 0], r = [0, 0, 0], s = [1, 1, 1], kind = 'mesh') => add('o', 'object', { name, kind, parent, source, mat: material, transform: { t: t.map(r5), r: r.map(r5), s } });
  const group = (name, parent = null, t, r) => thing(name, parent, {}, null, t, r, undefined, 'group');
  const made = (name, parent, shape, ...rest) => thing(name, parent, { shape: 'asset', asset: asset(name.toLowerCase().replace(/[^a-z0-9]+/g, '-') + '.mesh', () => makeAsset('model/x-denbox-mesh', packMesh(shape))), mats: [] }, ...rest);
  const block = (name, parent, [w, h, d], material, [x, y, z], r) => thing(name, parent, { shape: 'box', w, h, d }, material, [x, y + h / 2, z], r);
  const rod = (name, parent, radius, height, ...rest) => thing(name, parent, { shape: 'cylinder', radius, height, top: radius, segs: 24 }, ...rest);
  const keys = (id, path, ...list) => { for (const [t, value] of list) edits.push({ op: 'keyframe', id, path, t, value, ease: 'ease-in-out' }); };
  const set = (id, path, value) => edits.push({ op: 'set', id, path, value });
  set('anim', 'length', 6); set('camera', 'eye', [.47, .53, .80]); set('camera', 'target', [.005, .098, .0]); set('camera', 'fov', 29);
  set('look', 'backdrop', [.37, .44, .42]);

  const grain = asset('paper.png', fibre), card = (name, color) => mat('paper', name, { color, map: grain });
  const white = card('White card', [.955, .945, .92]), grey = card('Grey board', [.74, .72, .68]), ochre = card('Ochre paper', [.87, .69, .42]), rose = card('Rose paper', [.85, .62, .54]), wood = card('Veneer', [.80, .62, .42]), red = card('Red paper', [.77, .30, .22]), sage = card('Sage paper', [.60, .68, .54]), blue = card('Blue paper', [.42, .58, .66]), ink = card('Ink paper', [.17, .19, .23]), slate = card('Roof board', [.62, .60, .58]), moss = card('Moss card', [.66, .71, .55]), paper = mat('paper', 'Drawing paper', { color: [.96, .95, .91], map: grain }), lichen = card('Lichen card', [.80, .80, .69]);
  const brass = mat('brass', 'Brass', { color: [.90, .70, .38], metal: .45, rough: .45 }), water = mat('porcelain', 'Water', { color: [.42, .63, .68], rough: .06 }), depth = mat('porcelain', 'Deep water', { color: [.20, .39, .48], rough: .06 }), table = mat('rubber', 'Table top', { color: [.34, .41, .42], rough: .85 }), plan = mat('paper', 'Drawing', { color: [1, 1, 1], map: asset('drawing.png', drawing) });

  // Sizes in metres. W and D: the house, T: the card, H1 and H2: the walls of the two floors, UP: the gable above them, Y: the top of the base board
  const W = .22, D = .15, T = .0024, SLAB = .003, H1 = .054, H2 = .037, UP = .047, Y = .0105, half = D / 2, level = [[-W / 2, 1], [W / 2, 1]], wide = h => level.map(([x]) => [x, h]), side = h => [[-half + T, h], [half - T, h]];
  thing('Table', null, { shape: 'plane', w: 3.2, d: 3.6 }, table, [-.23, 0, -.38], [0, 30, 0]);
  thing('Drawing', null, { shape: 'plane', w: .56, d: .42 }, plan, [-.045, .0006, .062], [0, 7, 0]);

  const site = group('Site');
  const deep = .0073, sheets = (Y - deep) / 2, shore = [.170, .0845], bank = more => a => (.0375 + .0095 * Math.cos(2 * a - 2.75) + .0032 * Math.cos(3 * a + 1.1)) + more;
  block('Base board', site, [.43, deep - .0008, .325], grey, [-.015, .0008, -.0075]);
  made('Shore sheet', site, opened(.428, .323, sheets, shore, bank(-.0045)), lichen, [-.015, deep + sheets / 2, -.0075]); made('Ground sheet', site, opened(.426, .321, sheets, shore, bank(0)), white, [-.015, deep + sheets * 1.5, -.0075]);
  // Water in two sheets: the darker one shows where it is deep
  const pool = (more, t) => put(cutout(Array.from({ length: 96 }, (_, i) => { const a = i * Math.PI / 48, l = bank(more)(-a); return [l * Math.cos(a), l * Math.sin(a)]; }), t), [0, 0, 0], [-90, 0, 0]);
  made('Pond', site, pool(-.0040, .0006), water, [shore[0] - .015, deep + .0003, shore[1] - .0075]); made('Deep water', site, pool(-.0135, .0006), depth, [shore[0] - .013, deep + .0009, shore[1] - .006]);
  // The hill: each sheet is cut along one height line
  for (let i = 0; i < 4; i++) {
    const line = Array.from({ length: 79 }, (_, j) => { const x = -.228 + j * .426 / 78, rise = 1 / (1 + Math.exp((x + .139 + i * .019) / .008)); return [r5(x), r5(.053 - i * .009 + .0035 * Math.sin(x * 38 + i) + rise * (.205 - i * .042) - Math.max(0, x - .11) * (.15 - i * .05))]; });
    made('Hill sheet ' + (i + 1), site, sheet(line, .0034), i % 2 ? lichen : moss, [0, Y + .0017 + i * .0034, -.168], [90, 0, 0]);
  }
  made('Garden path', site, blocks([0, 1, 2, 3, 4, 5].map(i => [.018 + Math.sin(i * .9) * .003 + i * i * .0008, 0, .054 + i * .0158, .025, .0007, .0125])), grey, [0, Y, 0]);
  // A deck beside the dining room and a jetty that reaches over the water
  const deck = group('Deck', site, [0, Y, 0]), boards = (x, z, w, n, y) => Array.from({ length: n }, (_, i) => [x, y, z + (i + .5) * .0049, w, .0012, .0043]);
  made('Deck boards', deck, blocks([[.117, 0, -.030, .0015, .0016, .110], [.133, 0, -.030, .0015, .0016, .110], ...boards(.125, -.0853, .025, 22, .0016)]), wood);
  made('Jetty', deck, blocks([[.1295, .0002, .0475, .0013, .0014, .046], [.1385, .0002, .0475, .0013, .0014, .046], ...boards(.134, .0228, .0135, 10, .0016)]), wood);
  made('Reeds left', site, reed(7, .019), sage, [.122, deep, .098], [0, -38, 0]); made('Reeds right', site, reed(9, .023), sage, [.178, deep, .052], [0, 24, 0]);
  const tree = (n, x, z, y, tall, r, long = 1) => { const g = group('Tree ' + n, site, [x, y, z], [0, n * 37, 0]); rod('Trunk', g, .0010, tall, brass, [0, tall / 2, 0]); thing('Crown', g, { shape: 'asset', asset: asset('crown.mesh', () => makeAsset('model/x-denbox-mesh', packMesh(crown(.02)))), mats: [] }, sage, [0, tall, 0], [0, 0, 0], [r / .02, r / .02 * long, r / .02].map(r5)); };
  tree(1, -.176, -.092, Y + .0102, .060, .027); tree(2, -.172, .046, Y + .0034, .044, .021); tree(3, .158, -.090, Y, .050, .023, 1.35); tree(4, .181, -.020, Y, .032, .0135, 1.5); tree(5, -.149, .112, Y, .030, .0145); tree(6, -.112, .128, Y, .021, .0095);
  made('Visitor', site, person(), ink, [.082, Y, .124], [0, 28, 0]); thing('Child', site, { shape: 'asset', asset: 'visitor.mesh', mats: [] }, red, [.101, Y, .119], [0, 12, 0], [.66, .66, .66]);

  // ---- Ground floor ----
  const ground = group('Ground floor', null, [0, Y, -.03]);
  block('Ground floor sheet', ground, [W, SLAB, D - T], ochre, [0, 0, -T / 2]);
  made('Ground back wall', ground, sheet(wide(H1), T, [[-.09, .016, -.05, .042], [.03, .024, .052, .042], [.0545, .024, .0765, .042]]), white, [0, SLAB, -half + T / 2]);
  made('Ground left wall', ground, sheet(side(H1), T, [[-.04, .012, -.004, .044], [-.0015, .012, .0345, .044]]), white, [-W / 2 + T / 2, SLAB, 0], [0, 90, 0]);
  made('Ground right wall', ground, sheet(side(H1), T, [[-.052, .004, -.027, .045], [-.0245, .004, .0005, .045], [.026, .024, .050, .045]]), white, [W / 2 - T / 2, SLAB, 0], [0, 90, 0]);
  made('Room divider', ground, sheet([[-half + T, H1 - .0005], [half - T - .001, H1 - .0005]], T, [[-.032, 0, -.010, .042]]), white, [.036, SLAB, 0], [0, 90, 0]);
  made('Stairs', ground, blocks(Array.from({ length: 12 }, (_, i) => [-.088 + i * .0068, 0, 0, .0068, .0045 * (i + 1), .021])), white, [.0135, SLAB, -.0585]);
  made('Sofa', ground, blocks([[0, 0, 0, .048, .0085, .019], [0, 0, -.0115, .048, .017, .004], [-.026, 0, -.002, .004, .0125, .023], [.026, 0, -.002, .004, .0125, .023]]), red, [-.066, SLAB, -.018], [0, 0, 0]);
  made('Low table', ground, blocks([[0, .0065, 0, .026, .0013, .015], [-.0115, 0, 0, .0013, .0065, .013], [.0115, 0, 0, .0013, .0065, .013]]), white, [-.066, SLAB, .010]);
  thing('Rug', ground, { shape: 'cylinder', radius: .034, top: .034, height: .0005, segs: 64 }, blue, [-.066, SLAB + .0003, .008], [0, 0, 0], [1.05, 1, .85]);
  made('Dining table', ground, blocks([[0, .0145, 0, .022, .0015, .046], [0, 0, -.018, .016, .0145, .0015], [0, 0, .018, .016, .0145, .0015], [-.0175, .0078, 0, .0075, .0013, .042], [-.0175, 0, -.015, .006, .0078, .0013], [-.0175, 0, .015, .006, .0078, .0013], [.0175, .0078, 0, .0075, .0013, .042], [.0175, 0, -.015, .006, .0078, .0013], [.0175, 0, .015, .006, .0078, .0013]]), white, [.074, SLAB, .026]);
  made('Kitchen', ground, blocks([[0, 0, 0, .062, .0175, .012], [0, .0175, 0, .064, .0012, .0132], [-.0245, .0187, 0, .013, .024, .012]]), sage, [.073, SLAB, -.0645]);
  made('Hob and sink', ground, blocks([[-.004, 0, 0, .012, .0004, .0085], [.018, 0, 0, .014, .0004, .0075], [.018, .0004, -.0047, .0007, .0055, .0007], [.018, .0052, -.003, .0007, .0007, .004]]), ink, [.073, SLAB + .0187, -.0645]);
  const fold = group('Front wall fold', ground, [0, .0009, half]), panes = [[-.098, .013, -.0745, .046], [-.072, .013, -.0485, .046], [-.046, .013, -.0225, .046], [.007, 0, .029, .045], [.050, .023, .0725, .046], [.075, .023, .0975, .046]];
  made('Front wall', fold, sheet(wide(H1 + SLAB - .001), T, panes), white, [0, 0, -T / 2]);
  const door = group('Door hinge', fold, [.0074, .0006, -.0014], [0, 32, 0]); block('Door', door, [.0212, .0438, .0012], red, [.0106, 0, 0]);

  // ---- Upper floor ----
  const low = Y + SLAB + H1, upper = group('Upper floor', null, [0, low, -.03]);
  // The floor is a sheet that lies flat, with an opening for the stairs
  made('Upper floor sheet', upper, sheet(wide(D), SLAB, [[-.076, D - .029, -.002, D - .005]]), rose, [0, SLAB / 2, half], [-90, 0, 0]);
  made('Upper front wall', upper, sheet(wide(H2), T, [[-.092, .011, -.0705, .031], [-.068, .011, -.0465, .031], [-.0115, .004, .0115, .031], [.0465, .011, .068, .031], [.0705, .011, .092, .031]]), white, [0, SLAB, half - T / 2]);
  made('Upper back wall', upper, sheet(wide(H2), T, [[-.07, .012, -.03, .029], [.04, .012, .08, .029]]), white, [0, SLAB, -half + T / 2]);
  const gable = [[-half + T, H2], [0, H2 + UP], [half - T, H2]], eye = (name, x, holes) => {
    const plain = made(name + ' sheet', upper, sheet(gable, T, holes), white, [x, SLAB, 0], [0, 90, 0]), hole = thing(name + ' round window', upper, { shape: 'cylinder', radius: .0105, top: .0105, height: .02, segs: 48 }, white, [x, SLAB + H2 + .0145, 0], [0, 0, 90]);
    edits.push({ op: 'csg', how: 'subtract', a: plain, b: hole, name, id: 'o' + next++ });
  };
  eye('Left gable', -W / 2 + T / 2, [[-.045, .010, -.012, .031]]); eye('Right gable', W / 2 - T / 2, [[-.040, .010, -.018, .031], [.018, .010, .040, .031]]);
  made('Bedroom wall', upper, sheet([[-half + T, H2 - .001], [0, H2 + UP * .55], [half - T, H2 - .001]], T, [[-.022, 0, -.001, .034]]), white, [.014, SLAB, 0], [0, 90, 0]);
  made('Bed', upper, blocks([[0, 0, 0, .040, .006, .033], [.0205, 0, 0, .002, .015, .035]]), white, [.081, SLAB, -.012]); made('Blanket', upper, blocks([[0, .006, 0, .0275, .0022, .0345]]), sage, [.0745, SLAB, -.012]); made('Pillows', upper, blocks([[0, .006, -.0085, .008, .0028, .013], [0, .006, .0085, .008, .0028, .013]]), white, [.094, SLAB, -.012]);
  made('Desk', upper, blocks([[0, .0145, 0, .042, .0014, .017], [-.0195, 0, 0, .0014, .0145, .016], [.0195, 0, 0, .0014, .0145, .016], [.004, 0, -.017, .010, .009, .010], [.004, .009, -.0215, .010, .011, .0014]]), ochre, [-.056, SLAB, .056]);
  made('Shelf', upper, blocks([[0, 0, 0, .009, .030, .0014], [0, 0, -.017, .009, .030, .0014], [0, 0, .017, .009, .030, .0014], ...[0, .0095, .019, .0286].map(y => [0, y, 0, .009, .0014, .0354])]), white, [-.1025, SLAB, .034]);
  made('Person upstairs', upper, person(), ink, [-.022, SLAB, .024], [0, 40, 0]);
  made('Stair rail', upper, blocks([[-.039, .0172, 0, .0755, .0012, .0014], [-.039, .0088, 0, .0745, .0008, .0008], ...Array.from({ length: 8 }, (_, i) => [-.0762 + i * .01063, 0, 0, .0009, .0174, .0009])]), white, [0, SLAB, -.0445]);

  // ---- Roof ----
  const pitch = Math.atan(UP / (half - T)), RT = .002, long = (half + .0095) / Math.cos(pitch), top = low + SLAB + H2 + UP, roof = group('Roof', null, [0, top + RT / 2 / Math.cos(pitch), -.03]), lean = 90 + pitch / RAD, eaves = h => [[-W / 2 - .009, h], [W / 2 + .009, h]];
  const front = made('Front slope', roof, sheet(eaves(long), RT, [[.040, .030, .061, .060], [.0635, .030, .0845, .060]]), slate, [0, 0, 0], [lean, 0, 0]), rear = made('Back slope', roof, sheet(eaves(long), RT), slate, [0, 0, 0], [-lean, 0, 0]);
  const battens = Array.from({ length: 12 }, (_, i) => -.1133 + i * .0206), seam = (x, a, b, out) => [x, a, out * (RT / 2 + .0006), .0013, b - a, .0012];
  made('Front battens', front, blocks(battens.flatMap(x => x > .038 && x < .087 ? [seam(x, .004, .028, -1), seam(x, .062, long - .001, -1)] : [seam(x, .004, long - .001, -1)])), slate); made('Back battens', rear, blocks(battens.map(x => seam(x, .004, long - .001, 1))), slate);
  block('Ridge strip', roof, [W + .018, .0014, .0075], slate, [0, .0006, 0]);
  made('Chimney', roof, blocks([[0, 0, 0, .017, .043, .013], [0, .043, 0, .020, .0018, .016], [0, .0448, 0, .011, .005, .007]]), red, [-.062, -.024, -.021]);

  // ---- Brass pins that guide the layers ----
  const tall = SLAB + H1 + SLAB + H2 - .002, pins = group('Guide pins', null, [0, Y, -.03]); [[-1, 1], [1, 1], [1, -1], [-1, -1]].forEach(([x, z], i) => rod('Pin ' + (i + 1), pins, .0008, tall, brass, [x * (W / 2 - T - .0012), tall / 2, z * (half - T - .0012)]));

  // ---- On the table ----
  const pencil = group('Pencil', null, [.275, .0042, .085], [0, 58, 0]); thing('Pencil wood', pencil, { shape: 'cylinder', radius: .0041, top: .0041, height: .13, segs: 6 }, red, [0, 0, 0], [0, 0, 90]); thing('Pencil point', pencil, { shape: 'cylinder', radius: .0040, top: .0007, height: .015, segs: 24 }, ochre, [-.0725, 0, 0], [0, 0, 90]); thing('Pencil lead', pencil, { shape: 'cylinder', radius: .0008, top: .0001, height: .003, segs: 12 }, ink, [-.0805, 0, 0], [0, 0, 90]);
  const ruler = group('Ruler', null, [-.279, .0008, -.052], [0, 95, 0]); block('Ruler body', ruler, [.216, .0014, .024], wood, [0, 0, 0]); made('Ruler marks', ruler, blocks(Array.from({ length: 41 }, (_, i) => { const l = i % 10 ? i % 5 ? .0045 : .0065 : .0095; return [-.1 + i * .005, .0014, -.012 + l / 2, .0004, .00012, l]; })), ink);
  // What the model was made from: a rolled-up drawing and a fan of the coloured cards
  const roll = group('Drawing roll', null, [-.402, .0156, -.262], [0, 52, 0]), pipe = (r, t, l) => { const n = 72, ring = (q, back) => Array.from({ length: n + 1 }, (_, i) => { const a = (back ? n - i : i) * 2 * Math.PI / n * .9999; return [q * Math.cos(a), q * Math.sin(a)]; }); return put(cutout([...ring(r, false), ...ring(r - t, true)], l), [0, 0, 0], [0, 90, 0]); };
  made('Outer turn', roll, pipe(.0150, .0007, .26), paper); made('Middle turn', roll, pipe(.0128, .0007, .263), paper, [0, -.0012, 0]); made('Inner turn', roll, pipe(.0104, .0007, .266), paper, [0, -.0029, 0]); made('Band', roll, pipe(.0156, .0006, .012), red, [.045, 0, 0]);
  const fan = group('Card samples', null, [.004, 0, -.422], [0, 4, 0]); [['Slate', slate], ['Moss', moss], ['Blue', blue], ['Rose', rose], ['Ochre', ochre], ['Red', red]].forEach(([name, m], i) => { const a = -38 + i * 14, turn = a * RAD; block(name + ' sample', fan, [.046, .0014, .130], m, [-Math.sin(turn) * .055, i * .0015, -Math.cos(turn) * .055], [0, a, 0]); });

  add('l', 'light', { name: 'Morning sun', type: 'sun', dir: [.56, -.60, -.57], color: [1, .94, .84], intensity: 2.1, size: .045 });
  // ---- Time: the layers open one after another, wait, and close in reverse order ----
  const lift = (id, y, by, a, b, c, d) => keys(id, 'transform.t.1', [a, y], [b, r5(y + by)], [c, r5(y + by)], [d, y]);
  const roofY = r5(top + RT / 2 / Math.cos(pitch)); lift(roof, roofY, .128, .3, 1.9, 4.1, 5.7); lift(upper, r5(low), .064, .9, 2.2, 3.8, 5.1);
  keys(pins, 'transform.s.1', [.3, 1], [1.9, r5(1 + .128 / tall)], [4.1, r5(1 + .128 / tall)], [5.7, 1]); keys(fold, 'transform.r.0', [1.6, 0], [2.7, 90], [3.5, 90], [4.5, 0]);
  return apply(emptyScene('Paper house'), edits).scene;
}

/** One entry of the list of starter scenes: {id, name, about, make}. */
export const start_house = { id: 'house', name: 'Paper house', about: 'An architect\'s card model. The roof lifts, the upper floor follows and the front wall folds down to show the rooms.', make: house };
