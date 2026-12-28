// A starter scene: a small living room as a plan you can walk around. Everything has its real size in metres.
// Change a number below, or pick a thing in the scene and change its width, height and depth there.
import { apply, emptyScene, makeAsset, packMesh } from './model.mjs';
import { finish, texture } from './looks.mjs';
import { encodePNG } from './codec.mjs';

// The room: x goes from the window wall to the right, z from the door wall to the front, y up. The middle of the floor is 0, 0.
const ROOM = { w: 5, d: 4, h: 2.5, wall: .12 };
const DOOR = { x: 1.15, w: .9, h: 2.05 };            // x: the hinge side
const WINDOW = { z: .15, w: 1.7, h: 1.35, sill: .85 };
const LENGTH = 5;

const TAU = 2 * Math.PI, r5 = x => { const y = Math.round(x * 1e5) / 1e5; return y === 0 ? 0 : y; };

// A box with round edges for everything soft. Its pattern repeats every 0.6 m.
function pillow(w, h, d, r, steps = 3) {
  const half = [w / 2, h / 2, d / 2], pos = [], nor = [], uv = [], idx = [], bend = Array.from({ length: steps + 1 }, (_, i) => Math.tan(i / steps * TAU / 8));
  const line = m => [...bend.map(t => [r - half[m], -t]).reverse(), ...bend.map(t => [half[m] - r, t])];
  for (const [a, b, c] of [[2, 1, 0], [0, 2, 1], [0, 1, 2]]) for (const side of [1, -1]) {
    const U = line(a), V = line(b), k = pos.length / 3, n = U.length, turn = ((a + 1) % 3 === b ? 1 : -1) * side;
    for (const [v, tv] of V) for (const [u, tu] of U) {
      const q = [0, 0, 0], p = [0, 0, 0]; q[a] = tu; q[b] = tv; q[c] = side; p[a] = u; p[b] = v; p[c] = side * (half[c] - r);
      const l = Math.hypot(...q), at = p.map((x, i) => x + q[i] / l * r); pos.push(...at); nor.push(...q.map(x => x / l)); uv.push(at[a] / .6, at[b] / .6);
    }
    for (let j = 0; j < n - 1; j++) for (let i = 0; i < n - 1; i++) { const x = k + j * n + i, y = x + n; idx.push(...turn > 0 ? [x, x + 1, y + 1, x, y + 1, y] : [x, y + 1, x + 1, x, y, y + 1]); }
  }
  return { pos: Float32Array.from(pos), nor: Float32Array.from(nor), uv: Float32Array.from(uv), idx: Uint32Array.from(idx), groups: [{ start: 0, count: idx.length, mat: 0 }] };
}

// An open sheet: at(a, b) gives the place for a and b from 0 to 1, a to the right and b up as seen from the front. Its pattern repeats every 0.6 m.
function sheet(nx, ny, at, wide = 1, high = 1) {
  const pos = [], nor = [], uv = [], idx = [], e = 1e-3;
  for (let j = 0; j <= ny; j++) for (let i = 0; i <= nx; i++) {
    const a = i / nx, b = j / ny, [p, l, m, u, v] = [[a, b], [a - e, b], [a + e, b], [a, b - e], [a, b + e]].map(q => at(...q)), x = m.map((c, k) => c - l[k]), y = v.map((c, k) => c - u[k]);
    const n = [x[1] * y[2] - x[2] * y[1], x[2] * y[0] - x[0] * y[2], x[0] * y[1] - x[1] * y[0]], s = Math.hypot(...n) || 1; pos.push(...p); nor.push(...n.map(c => c / s)); uv.push(a * wide / .6, b * high / .6);
    if (i < nx && j < ny) { const k = j * (nx + 1) + i, o = k + nx + 1; idx.push(k, k + 1, o + 1, k, o + 1, o); }
  }
  return { pos: Float32Array.from(pos), nor: Float32Array.from(nor), uv: Float32Array.from(uv), idx: Uint32Array.from(idx), groups: [{ start: 0, count: idx.length, mat: 0 }] };
}
// A curtain of width w along z that hangs in folds and opens a little towards the floor.
const drape = (w, h, folds) => sheet(folds * 10, 6, (a, b) => { const k = a * folds * TAU, out = 1 - b, turn = Math.sin(k) + .25 * Math.sin(k * .5 + 1); return [(.022 + .014 * out) * turn, (b - .5) * h, -(a - .5) * w * (.9 + .16 * out) + .012 * out * Math.sin(k * .5)]; }, w * 1.7, h);
// The hills of the picture: flat, with a bent upper edge.
const hill = (w, h, low, turn, from) => sheet(32, 1, (a, b) => [(a - .5) * w, b * (low + (h - low) * (.5 + .5 * Math.sin(from + a * turn))), 0]);

// A pattern of looks.mjs in pale grey: the color of the material tints it.
const painted = new Map();
function picture(pattern) {
  if (!painted.has(pattern)) {
    const { rgba, w, h } = texture(pattern, 256, 7), out = new Uint8Array(rgba.length);
    for (let i = 0; i < out.length; i += 4) { const g = rgba[i] * .2126 + rgba[i + 1] * .7152 + rgba[i + 2] * .0722; out[i] = out[i + 1] = out[i + 2] = Math.round(236 + (g - 236) * .6); out[i + 3] = 255; }
    painted.set(pattern, makeAsset('image/png', encodePNG(out, w, h)));
  }
  return painted.get(pattern);
}

function room() {
  const edits = [], stored = new Set(); let next = 1;
  const add = (letter, type, value) => { const id = letter + next++; edits.push({ op: 'add', type, id, value }); return id; };
  const set = (id, path, value) => edits.push({ op: 'set', id, path, value });
  const store = (key, make) => { if (!stored.has(key)) { stored.add(key); edits.push({ op: 'add', type: 'asset', id: key, value: make() }); } return key; };
  const mat = (id, name, color, more = {}) => { const { map, ...m } = finish(id); return add('m', 'material', { ...m, name, ...color && { color }, ...more }); };
  const obj = (name, kind, source, m, parent, t = [0, 0, 0], r = [0, 0, 0]) => add('o', 'object', { name, kind, parent, source, mat: m, transform: { t: t.map(r5), r, s: [1, 1, 1] } });
  const group = (name, parent = null, t, r) => obj(name, 'group', {}, null, parent, t, r);
  // Places are [x, height of the underside, z], so that a thing stands where its numbers say.
  const up = ([x, y, z], h) => [x, y + h / 2, z];
  const box = (name, [w, h, d], m, parent, at, r) => obj(name, 'mesh', { shape: 'box', w, h, d }, m, parent, up(at, h), r);
  const rod = (name, [radius, h, top = radius, segs = 32], m, parent, at, r) => obj(name, 'mesh', { shape: 'cylinder', radius, height: h, top, segs }, m, parent, up(at, h), r);
  const soft = (name, [w, h, d], round, m, parent, at, r) => obj(name, 'mesh', { shape: 'asset', asset: store(['soft', w, h, d].join('-') + '.mesh', () => makeAsset('model/x-denbox-mesh', packMesh(pillow(w, h, d, round)))), mats: [] }, m, parent, up(at, h), r);
  const shaped = (name, key, make, m, parent, at, r) => obj(name, 'mesh', { shape: 'asset', asset: store(key + '.mesh', () => makeAsset('model/x-denbox-mesh', packMesh(make()))), mats: [] }, m, parent, at, r);
  const turned = (name, profile, m, parent, at) => obj(name, 'mesh', { shape: 'lathe', profile, segs: 48 }, m, parent, at);
  const wire = (name, points, radius, m, parent, at, r) => obj(name, 'curve', { points: points.map(p => p.map(r5)), radius, segs: 16, sides: 10 }, m, parent, at, r);
  const cut = (a, b, name) => { const id = 'o' + next++; edits.push({ op: 'csg', how: 'subtract', a, b, name, id }); return id; };
  const legs = (parent, m, [w, d], [radius, h, top]) => [[-1, -1], [1, -1], [1, 1], [-1, 1]].forEach(([x, z], i) => rod('Leg ' + (i + 1), [radius, h, top, 16], m, parent, [x * w / 2, 0, z * d / 2]));
  const keys = (id, path, ...list) => { for (const [t, value] of list) edits.push({ op: 'keyframe', id, path, t, value, ease: 'ease-in-out' }); };

  set('anim', 'length', LENGTH); set('camera', 'eye', [6.75, 6.7, 9.85]); set('camera', 'target', [.02, .62, .0]); set('camera', 'fov', 30);

  const linen = store('linen.png', () => picture('linen')), grain = store('wood.png', () => picture('wood'));
  const paint = mat('ivory', 'Wall paint', [.86, .835, .785], { rough: .9 }), sage = mat('ivory', 'Sage paint', [.58, .645, .575], { rough: .9 }), trim = mat('ivory', 'White trim', [.95, .94, .91], { rough: .4 });
  const section = mat('graphite', 'Cut wall', [.17, .18, .20], { metal: 0, rough: .6 }), graphite = mat('graphite', 'Dark metal', [.16, .16, .17], { metal: 0, rough: .35 }), brass = mat('brass', 'Brass', [.95, .775, .53]);
  const oaks = [[.735, .605, .465], [.70, .565, .425], [.77, .645, .505]].map((c, i) => mat('oak', 'Oak floor ' + (i + 1), c, { map: grain, rough: .62 }));
  const oak = mat('oak', 'Oak', [.80, .665, .50], { map: grain }), walnut = mat('walnut', 'Walnut', [.47, .31, .21], { map: grain });
  const rust = mat('linen', 'Rust fabric', [.72, .39, .27], { map: linen }), cream = mat('linen', 'Cream fabric', [.87, .83, .75], { map: linen }), blue = mat('linen', 'Blue fabric', [.25, .37, .47], { map: linen }), mustard = mat('linen', 'Mustard fabric', [.87, .66, .27], { map: linen });
  const leafy = mat('felt', 'Leaves', [.25, .42, .24], { rough: .5, double: true }), clay = mat('clay', 'Clay', [.80, .52, .40]), glass = mat('glass', 'Window glass', null, { ior: 1.12 }), shade = mat('glow', 'Lamp shade', [1, .86, .66], { emit: .12, double: true }), mark = mat('paper', 'Plan line', [.97, .95, .90]);
  const drapes = mat('linen', 'Curtain linen', [.90, .87, .80], { map: linen, double: true }), screen = mat('glow', 'Screen', [.72, .82, .88], { emit: .55 }), green = mat('felt', 'Book green', [.33, .42, .33], { rough: .7 });

  const { w: W, d: D, h: H, wall: T } = ROOM;
  // ---- The shell ----
  const walls = group('Walls');
  const back = box('Door wall solid', [W + T, H, T], paint, walls, [-T / 2, 0, -(D + T) / 2]), way = box('Door opening', [DOOR.w, DOOR.h * 2, T * 3], trim, walls, [DOOR.x + DOOR.w / 2, -DOOR.h, -(D + T) / 2]); cut(back, way, 'Door wall');
  const side = box('Window wall solid', [T, H, D], sage, walls, [-(W + T) / 2, 0, 0]), hole = box('Window opening', [T * 3, WINDOW.h, WINDOW.w], trim, walls, [-(W + T) / 2, WINDOW.sill, WINDOW.z]); cut(side, hole, 'Window wall');
  box('Door wall top', [W + T, .02, T], section, walls, [-T / 2, H, -(D + T) / 2]); box('Window wall top', [T, .02, D], section, walls, [-(W + T) / 2, H, 0]);
  const skirt = (name, a, b) => box(name, [r5(b - a), .09, .016], trim, walls, [(a + b) / 2, 0, -D / 2 + .008]); skirt('Skirting left', -W / 2, DOOR.x - .07); skirt('Skirting right', DOOR.x + DOOR.w + .07, W / 2); box('Skirting window', [.016, .09, D], trim, walls, [-W / 2 + .008, 0, 0]);

  // ---- The window ----
  const win = group('Window', null, [-(W + T) / 2, WINDOW.sill, WINDOW.z]), f = .05;
  box('Frame bottom', [.07, f, WINDOW.w], trim, win, [0, 0, 0]); box('Frame top', [.07, f, WINDOW.w], trim, win, [0, WINDOW.h - f, 0]);
  [['left', -1], ['middle', 0], ['right', 1]].forEach(([n, s]) => box('Frame ' + n, [.07, WINDOW.h - 2 * f, f], trim, win, [0, f, s * (WINDOW.w - f) / 2]));
  box('Cross bar', [.05, .035, WINDOW.w - f], trim, win, [0, WINDOW.h * .66, 0]); box('Glass', [.008, WINDOW.h - f, WINDOW.w - f], glass, win, [0, f / 2, 0]); box('Window sill', [.2, .03, WINDOW.w + .02], trim, win, [T / 2 + .06, -.03, 0]);

  const rail = 2.3, hang = group('Curtains', null, [-W / 2 + .085, 0, WINDOW.z]), reach = WINDOW.w / 2 + .16; rod('Curtain rail', [.011, WINDOW.w + .68, .011, 16], brass, hang, [0, rail - (WINDOW.w + .68) / 2, 0], [90, 0, 0]);
  for (const [n, s] of [['left', 1], ['right', -1]]) { shaped('Curtain ' + n, 'curtain', () => drape(.27, rail - .02, 5), drapes, hang, [0, rail / 2 + .012, s * reach]); obj('Rail end ' + n, 'mesh', { shape: 'sphere', radius: .022, segs: 24 }, brass, hang, [0, rail, s * (WINDOW.w / 2 + .35)]); }

  // ---- The door: turn "Door hinge" about Y, 0 is closed and -90 is open ----
  const door = group('Door', null, [DOOR.x, 0, -D / 2]);
  box('Casing left', [.07, DOOR.h + .07, .024], trim, door, [-.035, 0, .012]); box('Casing right', [.07, DOOR.h + .07, .024], trim, door, [DOOR.w + .035, 0, .012]); box('Casing top', [DOOR.w, .07, .024], trim, door, [DOOR.w / 2, DOOR.h, .012]);
  box('Threshold', [DOOR.w, .02, T + .02], oak, door, [DOOR.w / 2, -.018, -T / 2]);
  const hinge = group('Door hinge', door, [.005, .008, 0]), lw = DOOR.w - .01, lh = DOOR.h - .014; box('Door leaf', [lw, lh, .04], blue2(), hinge, [lw / 2, 0, -.02]);
  function blue2() { return mat('ivory', 'Door paint', [.24, .36, .43], { rough: .85 }); }
  const panel = mat('ivory', 'Door panels', [.28, .41, .485], { rough: .85 });
  for (const [n, y, h] of [['lower', .18, .72], ['upper', 1.08, .78]]) for (const [s, z] of [['front', .003], ['back', -.043]]) box(`Panel ${n} ${s}`, [lw - .28, h, .012], panel, hinge, [lw / 2, y, z]);
  for (const [s, z] of [['front', 1], ['back', -1]]) { rod('Handle stem ' + s, [.011, .05, .011, 16], brass, hinge, [lw - .07, .975, -.02 + z * .045], [90, 0, 0]); box('Handle ' + s, [.13, .02, .016], brass, hinge, [lw - .115, .99, -.02 + z * .072]); }
  // The swing, drawn on the floor as on a plan: a quarter circle and the line of the open door
  const q = .5523 * lw; wire('Door swing', [[lw, 0, 0], [lw, 0, q], [q, 0, lw], [0, 0, lw]], .009, mark, door, [.005, .004, .02]);
  box('Door open line', [.018, .006, lw], mark, door, [.005, 0, lw / 2]);

  // ---- Furniture ----
  const rug = group('Rug', null, [-.07, 0, .08]); box('Rug border', [2.3, .012, 1.96], blue, rug, [0, 0, 0]); soft('Rug field', [2.18, .016, 1.84], .004, cream, rug, [0, 0, 0]);
  [-.9, -.83, .83, .9].forEach((x, i) => box('Rug stripe ' + (i + 1), [.03, .0175, 1.84], blue, rug, [x, 0, 0]));

  const sofa = group('Sofa', null, [-.66, 0, -1.49]); legs(sofa, walnut, [1.7, .7], [.014, .13, .022]);
  soft('Sofa base', [1.9, .2, .86], .03, rust, sofa, [0, .12, 0]); soft('Sofa back', [1.9, .62, .2], .07, rust, sofa, [0, .2, -.34]);
  for (const [n, s] of [['left', -1], ['right', 1]]) { soft('Sofa arm ' + n, [.17, .46, .88], .06, rust, sofa, [s * .875, .14, 0]); soft('Seat ' + n, [.775, .16, .68], .05, rust, sofa, [s * .391, .3, .1]); soft('Back cushion ' + n, [.76, .4, .17], .07, rust, sofa, [s * .391, .44, -.17], [-10, 0, 0]); }
  soft('Pillow mustard', [.42, .42, .13], .06, mustard, sofa, [-.58, .45, .0], [-20, 14, 6]); soft('Pillow cream', [.38, .38, .13], .06, cream, sofa, [.6, .45, .0], [-20, -16, -5]);

  const coffee = group('Coffee table', null, [-.4, .016, -.06]); turned('Table top', [[0, .34], [.41, .34], [.425, .347], [.43, .36], [.425, .373], [.41, .38], [0, .38]], walnut, coffee);
  for (let i = 0; i < 3; i++) { const a = (i / 3 + .08) * TAU; rod('Table leg ' + (i + 1), [.014, .345, .022, 16], walnut, coffee, [.28 * Math.sin(a), 0, .28 * Math.cos(a)]); }
  box('Book blue', [.24, .025, .17], blue, coffee, [-.13, .38, .06], [0, 24, 0]); box('Book cream', [.2, .02, .15], cream, coffee, [-.13, .405, .06], [0, 10, 0]);
  turned('Bowl', [[0, .38], [.05, .38], [.06, .39], [.115, .45], [.107, .45], [.055, .4], [0, .396]], clay, coffee, [.17, 0, -.07]);

  const pouf = group('Pouf', null, [-.28, .016, .75]); turned('Pouf cushion', [[0, 0], [.17, 0], [.215, .012], [.248, .055], [.262, .13], [.262, .2], [.248, .275], [.21, .325], [.15, .345], [.06, .35], [.03, .343], [0, .34]], mustard, pouf);
  for (const [n, y, q] of [['lower', .013, .216], ['upper', .322, .214]]) turned('Pouf seam ' + n, Array.from({ length: 13 }, (_, i) => [q + .007 * Math.cos(i / 12 * TAU), y + .007 * Math.sin(i / 12 * TAU)]), rust, pouf);

  const chair = group('Armchair', null, [1.14, 0, .2], [0, -66, 0]); legs(chair, walnut, [.56, .56], [.013, .17, .021]);
  soft('Chair base', [.56, .14, .68], .03, cream, chair, [0, .165, .01]); soft('Chair seat', [.52, .15, .6], .05, cream, chair, [0, .29, .06]); soft('Chair back', [.7, .6, .15], .055, cream, chair, [0, .2, -.29], [-8, 0, 0]);
  for (const [n, s] of [['left', -1], ['right', 1]]) soft('Chair arm ' + n, [.11, .4, .72], .045, cream, chair, [s * .32, .16, .03]); soft('Chair pillow', [.36, .3, .12], .055, rust, chair, [0, .42, -.12], [-18, 0, 4]);

  const shelf = group('Bookshelf', null, [.68, 0, -1.83]); for (const [n, s] of [['left', -1], ['right', 1]]) box('Shelf side ' + n, [.025, 1.9, .3], oak, shelf, [s * .3375, 0, 0]);
  const levels = [.06, .43, .8, 1.17, 1.54, 1.875]; levels.forEach((y, i) => box('Shelf ' + (i + 1), [.65, .025, .3], oak, shelf, [0, y, 0])); box('Shelf back', [.65, 1.8, .008], paint, shelf, [0, .07, -.145]);
  const books = group('Books', shelf), covers = [rust, blue, cream, mustard, green, clay, trim]; let n = 0;
  for (const [y, from, to] of [[1.565, -.31, -.02], [1.195, -.05, .3], [.825, -.31, .12], [.455, -.12, .31]]) for (let x = from; x < to;) { const w = .026 + .02 * ((n * 7 % 5) / 4), h = .2 + .075 * ((n * 5 % 7) / 6), d = .17 + .03 * (n % 3) / 2; box('Book ' + (n + 1), [r5(w), r5(h), r5(d)], covers[(n * 3 + (n >> 2)) % 7], books, [x + w / 2, y, .02]); x += w + .003; n++; }
  turned('Vase', [[0, 0], [.045, 0], [.07, .04], [.075, .09], [.05, .16], [.024, .2], [.03, .235], [.022, .235], [0, .1]], trim, shelf, [.17, 1.565, .02]); turned('Small pot', [[0, 0], [.05, 0], [.065, .1], [.055, .1], [0, .08]], clay, shelf, [-.2, 1.195, .02]);
  box('Storage box', [.3, .22, .24], mustard, shelf, [-.16, .085, .01]); box('Storage box 2', [.24, .17, .22], blue, shelf, [.17, .085, .01]); obj('Globe', 'mesh', { shape: 'sphere', radius: .075, segs: 32 }, brass, shelf, [.215, .9, .03]);

  const desk = group('Desk', null, [-2.055, 0, .36]); box('Desk top', [.62, .03, 1.4], oak, desk, [0, .71, 0]); legs(desk, graphite, [.56, 1.28], [.013, .71, .018]);
  box('Drawer', [.5, .1, .42], oak, desk, [.03, .61, .4]); obj('Drawer knob', 'mesh', { shape: 'sphere', radius: .013, segs: 20 }, brass, desk, [.29, .66, .4]); box('Laptop', [.22, .014, .32], graphite, desk, [.04, .74, -.05]); box('Laptop screen', [.008, .21, .32], graphite, desk, [-.1, .75, -.05], [0, 0, 14]); box('Laptop picture', [.002, .185, .295], screen, desk, [-.0944, .763, -.05], [0, 0, 14]); box('Laptop keys', [.09, .002, .27], section, desk, [.0, .754, -.05]); rod('Mug', [.036, .09, .04], clay, desk, [.12, .74, .32]); box('Notebook', [.15, .012, .21], mustard, desk, [.13, .74, -.42], [0, -12, 0]);
  const seat = group('Desk chair', null, [-1.64, 0, .31], [0, -90, 0]); soft('Desk chair seat', [.44, .06, .43], .025, blue, seat, [0, .43, 0]); soft('Desk chair back', [.42, .24, .045], .02, blue, seat, [0, .64, -.21], [-8, 0, 0]); legs(seat, oak, [.36, .36], [.014, .44, .019]); for (const x of [-.15, .15]) box('Back post ' + (x < 0 ? 1 : 2), [.022, .3, .022], oak, seat, [x, .43, -.2], [-8, 0, 0]);

  const lamp = group('Floor lamp', null, [-2.08, 0, -1.55]); turned('Lamp foot', [[0, 0], [.14, 0], [.145, .008], [.14, .018], [.02, .024], [0, .024]], graphite, lamp); rod('Lamp pole', [.012, 1.4, .012, 20], brass, lamp, [0, .02, 0]);
  turned('Lamp cover', [[.19, 1.32], [.13, 1.62], [.126, 1.62], [.186, 1.32]], shade, lamp);
  const plant = group('Plant', null, [-2.02, 0, 1.68]); turned('Pot', [[0, 0], [.12, 0], [.135, .01], [.175, .3], [.17, .31], [.155, .3], [.15, .26], [0, .26]], clay, plant);
  for (let i = 0; i < 13; i++) {
    const a = 95 + 145 * Math.sin(i * 2.4 + .6), lean = .1 + .16 * ((i * 5 % 13) / 12), h = .95 - .045 * i, l = .3 + .1 * ((i * 7 % 5) / 4), stem = group('Branch ' + (i + 1), plant, [0, .26, 0], [0, r5(a), 0]);
    wire('Stem', [[0, 0, .02], [0, h * .4, .03], [0, h * .8, lean * .5], [0, h, lean]], .006, leafy, stem);
    obj('Leaf', 'patch', { patches: [[[0, .02, 0], [.3, 1.1, .1], [.72, .95, .06], [1, .03, -.12]].flatMap(([z, wide, y]) => [-1, -.33, .33, 1].map(x => [x * wide * l * .42, y * l + Math.abs(x) * wide * l * .12, z * l].map(r5)))], tolerance: .0008, budget: 500 }, leafy, stem, [0, h, lean - .01], [12 + 3 * i, 0, 0]);
  }
  const art = group('Picture', null, [-.66, 1.3, -1.985]); box('Picture frame', [.95, .68, .03], oak, art, [0, 0, 0]); box('Picture paper', [.89, .62, .032], mark, art, [0, .03, .001]);
  const disc = (name, r, m, x, y, z) => rod(name, [r, .004, r, 48], m, art, [x, y, z], [90, 0, 0]); disc('Sun', .13, mustard, .17, .4, .018); shaped('Hill far', 'hill1', () => hill(.89, .3, .16, 4.2, .4), sage, art, [0, .03, .019]); shaped('Hill near', 'hill2', () => hill(.89, .21, .05, 3.4, 1.2), rust, art, [0, .03, .023]); shaped('Water', 'hill3', () => hill(.89, .1, .03, 3.6, 3.6), blue, art, [0, .03, .027]);

  const pegs = group('Coat hooks', null, [2.28, 1.62, -D / 2]); box('Hook board', [.34, .07, .018], oak, pegs, [0, 0, .009]); for (const x of [-.11, 0, .11]) rod('Hook ' + (x < 0 ? 1 : x ? 3 : 2), [.008, .06, .012, 16], brass, pegs, [x, .005, .045], [90, 0, 0]);
  wire('Bag strap', [[-.09, -.31, .05], [-.085, -.16, .05], [-.03, .046, .052], [0, .048, .052], [.03, .046, .052], [.085, -.16, .05], [.09, -.31, .05]], .006, walnut, pegs); soft('Bag', [.27, .33, .07], .025, rust, pegs, [0, -.62, .05]);

  // ---- The floor, last in the list because it has many boards ----
  const ground = mat('felt', 'Base', [.50, .53, .53]); box('Model base', [W + .92, .07, D + .92], ground, null, [.03, -.168, .03]);
  const floor = group('Floor'); box('Floor slab', [W + T, .08, D + T], section, floor, [-T / 2, -.098, -T / 2]);
  const rows = 18, each = D / rows, split = [[-1.1, .9], [-.3, 1.7], [-1.6, .35], [-.7, 1.25], [-1.9, .1]]; let b = 0;
  for (let i = 0; i < rows; i++) { const z = -D / 2 + (i + .5) * each, ends = [-W / 2, ...split[i % 5], W / 2]; for (let j = 0; j < 3; j++) { const from = ends[j], to = ends[j + 1]; box('Board ' + ++b, [r5(to - from - .005), .018, r5(each - .005)], oaks[(i * 2 + j * 4 + (i % 3)) % 3], floor, [(from + to) / 2, -.018, z], [0, b % 2 * 180, 0]); } }

  // A measure along the two open sides: each piece is one metre.
  const ruler = group('Metre ruler'); for (let i = 0; i < W; i++) box('Width metre ' + (i + 1), [1, .008, .045], i % 2 ? mark : section, ruler, [-W / 2 + i + .5, -.1, D / 2 + .24]); for (let i = 0; i < D; i++) box('Depth metre ' + (i + 1), [.045, .008, 1], i % 2 ? mark : section, ruler, [W / 2 + .24, -.1, D / 2 - i - .5]);

  // ---- Light ----
  add('l', 'light', { name: 'Sun', type: 'sun', dir: [.62, -.68, -.27], color: [1, .92, .80], intensity: 4.6, size: .012 });
  // The shade lets the lamp shine down in a wide cone and up in a narrow one
  const down = add('l', 'light', { name: 'Lamp light', type: 'spot', parent: lamp, pos: [0, 1.46, 0], dir: [0, -1, 0], color: [1, .80, .56], intensity: .2, angle: 112, size: .05, shadow: true });
  const high = add('l', 'light', { name: 'Lamp light up', type: 'spot', parent: lamp, pos: [0, 1.46, 0], dir: [0, 1, 0], color: [1, .80, .56], intensity: .1, angle: 78, size: .05, shadow: false });

  // ---- Movement: the door opens, someone could sit down, the lamp comes on; then all goes back ----
  keys(hinge, 'transform.r.1', [.3, 0], [1.7, -90], [3.2, -90], [4.6, 0]);
  keys(seat, 'transform.r.1', [1, -90], [2, -40], [3.3, -40], [4.4, -90]); keys(seat, 'transform.t.0', [1, -1.64], [2, -1.5], [3.3, -1.5], [4.4, -1.64]);
  keys(down, 'intensity', [1.4, .2], [2.2, 3], [3.4, 3], [4.6, .2]); keys(high, 'intensity', [1.4, .1], [2.2, 1.6], [3.4, 1.6], [4.6, .1]); keys(shade, 'emit', [1.4, .12], [2.2, .85], [3.4, .85], [4.6, .12]);
  return apply(emptyScene('Room planner'), edits).scene;
}

export const start_room = { id: 'room', name: 'Room planner', about: 'A living room in real metres. The door shows the space it needs; move the furniture until everything fits.', make: room };
