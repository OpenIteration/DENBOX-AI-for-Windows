// Starter scene: a truss bridge between two towers. A small truck carries a heavy weight across, and every beam shows what it feels:
// blue while it is pulled, red while it is pushed, ivory while it rests. The colours are not painted by hand: the forces are worked out below, joint by joint.
// Pure data, made only of edits, like the scenes of starts.mjs.
import { apply, emptyScene, makeAsset, packMesh } from './model.mjs';
import { finish } from './looks.mjs';

const TAU = 2 * Math.PI, r5 = x => Math.round(x * 1e5) / 1e5 + 0;
const PANELS = 6, STEP = .09, TALL = .088, HALF = PANELS * STEP / 2;   // the bridge: number of triangles, their width and height, half its length
const ROAD = .142, SIDE = .062, FACE = .288;                           // height of the lower beams; distance of each side from the middle; where a tower begins
const LENGTH = 6, HIDDEN = .354, AXLES = [-.0285, .029];               // seconds; where the truck is out of sight in a tower; its two axles
const REST = [.93, .90, .83], PULL = [.05, .33, .80], PUSH = [.88, .17, .10];

// ---- The truss ----
// Joints from left to right, and the beams between them. 13 joints and 23 beams: just enough that every force follows from balance alone.
function truss() {
  const low = Array.from({ length: PANELS + 1 }, (_, i) => [i * STEP - HALF, 0]), high = Array.from({ length: PANELS }, (_, i) => [(i + .5) * STEP - HALF, TALL]);
  const joints = [...low, ...high], top = i => PANELS + 1 + i, beams = [];
  for (let i = 0; i < PANELS; i++) beams.push(['Road beam ' + (i + 1), i, i + 1]);
  for (let i = 0; i < PANELS - 1; i++) beams.push(['Top beam ' + (i + 1), top(i), top(i + 1)]);
  for (let i = 0; i < PANELS; i++) beams.push(['Slanted beam ' + (2 * i + 1), i, top(i)], ['Slanted beam ' + (2 * i + 2), top(i), i + 1]);
  return { joints, beams };
}
// Forces in all beams for a load of 1 on each lower joint: forces[joint][beam], above 0 is pulled. At every joint all forces must add up to nothing.
function influence({ joints, beams }) {
  const n = joints.length * 2, m = Array.from({ length: n }, () => new Array(n + PANELS + 1).fill(0));
  beams.forEach(([, a, b], k) => { const x = joints[b][0] - joints[a][0], y = joints[b][1] - joints[a][1], l = Math.hypot(x, y); m[2 * a][k] = x / l; m[2 * a + 1][k] = y / l; m[2 * b][k] = -x / l; m[2 * b + 1][k] = -y / l; });
  m[0][n - 3] = 1; m[1][n - 2] = 1; m[2 * PANELS + 1][n - 1] = 1;   // the left end is held, the right end may slide
  for (let j = 0; j <= PANELS; j++) m[2 * j + 1][n + j] = 1;
  for (let c = 0; c < n; c++) {
    let p = c; for (let r = c + 1; r < n; r++) if (Math.abs(m[r][c]) > Math.abs(m[p][c])) p = r;
    [m[c], m[p]] = [m[p], m[c]]; const d = m[c][c]; m[c] = m[c].map(x => x / d);
    for (let r = 0; r < n; r++) if (r !== c && m[r][c]) { const f = m[r][c]; m[r] = m[r].map((x, i) => x - f * m[c][i]); }
  }
  return Array.from({ length: PANELS + 1 }, (_, j) => beams.map((_, k) => m[k][n + j]));
}
// The truck starts in the middle, leaves to the right and comes back from the left, so that the film can repeat without a jump
const place = t => t < LENGTH / 2 ? HIDDEN * 2 * t / LENGTH : HIDDEN * 2 * (t / LENGTH - 1);
function forces(unit, t) {
  const out = unit[0].map(() => 0);
  for (const axle of AXLES) { const u = (place(t) + axle + HALF) / STEP, i = Math.floor(u); if (u > 0 && u < PANELS) out.forEach((_, k) => { out[k] += (unit[i][k] * (1 - u + i) + unit[i + 1][k] * (u - i)) / 2; }); }
  return out;
}

// ---- Shapes ----
function builder() {
  const pos = [], nor = [], uv = [], idx = [];
  const b = {
    // Three or four corners against the clock, with one flat side
    face(...p) { const [a, q, d] = p, u = q.map((x, i) => x - a[i]), v = d.map((x, i) => x - a[i]), n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]], l = Math.hypot(...n) || 1, k = pos.length / 3; for (const c of p) { pos.push(...c); nor.push(...n.map(x => x / l)); uv.push(r5(c[0] * 4 + .5), r5((c[1] + c[2]) * 4 + .5)); } idx.push(k, k + 1, k + 2); if (p.length > 3) idx.push(k, k + 2, k + 3); return b; },
    done: () => makeAsset('model/x-denbox-mesh', packMesh({ pos: Float32Array.from(pos), nor: Float32Array.from(nor), uv: Float32Array.from(uv), idx: Uint32Array.from(idx), groups: [{ start: 0, count: idx.length, mat: 0 }] })),
  };
  return b;
}
// A flat part with a small bevel that catches the light. Its outline goes against the clock and has no dents; z is the thickness.
function plate(line, z, bevel, b = builder(), [ox, oy, oz] = [0, 0, 0]) {
  const put = (...p) => b.face(...p.map(c => [c[0] + ox, c[1] + oy, c[2] + oz])), n = line.length, h = z / 2, e = bevel, mid = [0, 1].map(k => line.reduce((s, p) => s + p[k], 0) / n);
  const inner = line.map((p, i) => { const a = line[(i + n - 1) % n], c = line[(i + 1) % n], side = (s, t) => { const x = t[1] - s[1], y = s[0] - t[0], l = Math.hypot(x, y); return [x / l, y / l]; }, u = side(a, p), v = side(p, c), k = e / (1 + u[0] * v[0] + u[1] * v[1]); return [p[0] - (u[0] + v[0]) * k, p[1] - (u[1] + v[1]) * k]; });
  line.forEach((p, i) => {
    const j = (i + 1) % n, q = line[j], a = inner[i], c = inner[j]; put([...p, e - h], [...q, e - h], [...q, h - e], [...p, h - e]);
    put([...p, h - e], [...q, h - e], [...c, h], [...a, h]); put([...a, -h], [...c, -h], [...q, e - h], [...p, e - h]);
    put([...mid, h], [...a, h], [...c, h]); put([...mid, -h], [...c, -h], [...a, -h]);
  });
  return b.done();
}
const oblong = (w, h, r, n = 5) => [[1, -1, 270], [1, 1, 0], [-1, 1, 90], [-1, -1, 180]].flatMap(([x, y, from]) => Array.from({ length: n + 1 }, (_, i) => { const a = (from + i / n * 90) * TAU / 360; return [x * (w / 2 - r) + r * Math.cos(a), y * (h / 2 - r) + r * Math.sin(a)]; }));
// A bank of the river: straight outside, winding along the water. side is -1 for left and 1 for right.
function bank(side, outer, wide, shore, low, high) {
  const b = builder(), n = 40, e = .0015, at = i => { const z = (i / n - .5) * wide; return [side * shore(z), z]; }, o = side * outer, put = (...p) => b.face(...side > 0 ? p : p.reverse());
  for (let i = 0; i < n; i++) {
    const [x, z] = at(i), [u, v] = at(i + 1), k = side * e;
    put([o, high, z], [x + k, high, z], [u + k, high, v], [o, high, v]); put([x + k, high, z], [x, high - e, z], [u, high - e, v], [u + k, high, v]); put([x, high - e, z], [x, low, z], [u, low, v], [u, high - e, v]);
    put([o, low, z], [o, high, z], [o, high, v], [o, low, v]);
  }
  for (const [[x, z], turn] of [[at(0), 0], [at(n), 1]]) { const p = [[o, low, z], [x, low, z], [x, high, z], [o, high, z]]; put(...turn ? p.reverse() : p); }
  return b.done();
}

// Many small bevelled boxes as one part: [[width, height, depth, x, y, z]...]
function boxes(list, bevel) { const b = builder(); for (const [w, h, d, ...at] of list) plate([[-w / 2, -h / 2], [w / 2, -h / 2], [w / 2, h / 2], [-w / 2, h / 2]], d, bevel, b, at); return b.done(); }
// A roof with four slopes and rows of tiles, each row a little over the one below. w and d are half the width and depth at the bottom.
function roof(w, d, tall, ridge, rows) {
  const b = builder(), lip = .0024, ring = (k, y, out) => { const x = ridge + (w - ridge) * (1 - k) + out, z = ridge + d - w + (w - ridge) * (1 - k) + out; return [[x, y, z], [x, y, -z], [-x, y, -z], [-x, y, z]]; };
  const band = (p, q) => p.forEach((a, i) => { const j = (i + 1) % 4; b.face(a, p[j], q[j], q[i]); });
  for (let i = 0; i < rows; i++) { const y = tall * i / rows, a = ring(i / rows, y, lip), c = ring(i / rows, y + lip, lip), e = ring((i + 1) / rows, tall * (i + 1) / rows + lip, 0); band(ring(i / rows, y, -lip), a); band(a, c); band(c, e); if (i === rows - 1) b.face(...e); }
  return b.done();
}
// A small open boat, pointed at both ends: outside, inside and the rim between them
function hull(long, wide, tall) {
  const b = builder(), n = 14, wall = .0011, at = i => { const u = 2 * i / n - 1, k = 1 - u * u; return [u * long / 2, Math.sqrt(k) * k ** .25 * wide / 2, tall * (1 + .35 * u * u)]; };
  const line = (i, gap) => { const [x, z, y] = at(i), w = Math.max(0, z - gap), f = gap ? .0045 : 0; return [[x, y, w], [x, y * .45 + f / 2, w * .86], [x, f + (gap ? 0 : y * .12 * (2 * i / n - 1) ** 2), w * .45], [x, f + (gap ? 0 : y * .12 * (2 * i / n - 1) ** 2), -w * .45], [x, y * .45 + f / 2, -w * .86], [x, y, -w]]; };
  for (let i = 0; i < n; i++) {
    const p = line(i, 0), q = line(i + 1, 0), u = line(i, wall), v = line(i + 1, wall);
    for (let j = 0; j < 5; j++) { b.face(p[j], p[j + 1], q[j + 1], q[j]); b.face(u[j], v[j], v[j + 1], u[j + 1]); }
    b.face(p[0], q[0], v[0], u[0]); b.face(p[5], u[5], v[5], q[5]);
  }
  return b.done();
}

function bridge() {
  const edits = [], stored = new Set(); let next = 1;
  const set = (id, path, value) => edits.push({ op: 'set', id, path, value });
  const add = (letter, type, value) => { const id = letter + next++; edits.push({ op: 'add', type, id, value }); return id; };
  const mat = (name, look, change = {}) => { const { map, ...m } = finish(look); return add('m', 'material', { ...m, name, ...change }); };
  const obj = (name, kind, source, material, parent = null, t = [0, 0, 0], r = [0, 0, 0], s = [1, 1, 1]) => add('o', 'object', { name, kind, parent, source, mat: material, transform: { t: t.map(r5), r: r.map(r5), s } });
  const group = (name, parent, t, r) => obj(name, 'group', {}, null, parent, t, r);
  const shape = (name, key, make, ...rest) => { key += '.mesh'; if (!stored.has(key)) { stored.add(key); edits.push({ op: 'add', type: 'asset', id: key, value: make() }); } return obj(name, 'mesh', { shape: 'asset', asset: key, mats: [] }, ...rest); };
  // A box with bevelled edges
  const block = (name, [w, h, d], ...rest) => shape(name, ['block', w, h, d].map(x => typeof x === 'number' ? Math.round(x * 1e4) : x).join('-'), () => plate([[-w / 2, -h / 2], [w / 2, -h / 2], [w / 2, h / 2], [-w / 2, h / 2]], d, Math.min(w, h, d) * .14), ...rest);
  const rod = (name, radius, height, segs, ...rest) => obj(name, 'mesh', { shape: 'cylinder', radius, top: radius, height, segs }, ...rest);
  const ball = (name, radius, segs, ...rest) => obj(name, 'mesh', { shape: 'sphere', radius, segs }, ...rest);
  const turned = (name, profile, segs, ...rest) => obj(name, 'mesh', { shape: 'lathe', profile, segs }, ...rest);
  const keys = (id, path, list) => { for (const [t, value, ease = 'linear'] of list) edits.push({ op: 'keyframe', id, path, t, value, ease }); };

  set('anim', 'length', LENGTH); set('camera', 'eye', [.50, .76, 1.96]); set('camera', 'target', [.004, .128, 0]); set('camera', 'fov', 24.4); set('look', 'backdrop', [.332, .374, .406]); set('look', 'brightness', .9);

  // ---- Finishes ----
  const table = mat('Table', 'linen', { color: [.30, .35, .40] }), walnut = mat('Walnut', 'walnut'), grass = mat('Meadow', 'clay', { color: [.50, .60, .42], rough: .9 }), hill = mat('Upper meadow', 'clay', { color: [.60, .68, .48], rough: .9 });
  const water = mat('Water', 'porcelain', { color: [.16, .47, .54], rough: .12 }), stone = mat('Sandstone', 'clay', { color: [.76, .64, .50], rough: .85 }), corner = mat('Corner stones', 'clay', { color: [.85, .75, .62], rough: .85 }), copper = mat('Weathered copper', 'clay', { color: [.36, .56, .51], rough: .6 }), sand = mat('Sand', 'clay', { color: [.84, .75, .58], rough: .95 }), rock = mat('River stones', 'clay', { color: [.60, .60, .57], rough: .85 }), wave = mat('Ripples', 'porcelain', { color: [.36, .64, .69], rough: .3 }), dark = mat('Tunnel', 'clay', { color: [.13, .12, .12], rough: 1 }), trim = mat('Pale stone', 'ivory', { color: [.91, .86, .77], rough: .7 });
  const road = mat('Road', 'graphite', { color: [.24, .25, .27], metal: 0, rough: .8 }), brass = mat('Brass', 'brass', { color: [.92, .72, .42] }), iron = mat('Iron', 'graphite'), tyre = mat('Tyre', 'graphite', { color: [.09, .09, .10], metal: 0, rough: .75 });
  const paint = mat('Truck paint', 'porcelain', { color: [.93, .66, .16], rough: .2 }), glass = mat('Window glass', 'porcelain', { color: [.10, .15, .19], rough: .06 }), leaves = mat('Leaves', 'clay', { color: [.29, .46, .28], rough: .95 }), fresh = mat('Young leaves', 'clay', { color: [.43, .57, .29], rough: .95 }), bark = mat('Bark', 'walnut');

  const deck = ROAD + .0105;   // the top of the road

  // ---- Bridge ----
  const net = truss(), { joints, beams } = net, whole = group('Bridge', null, [0, ROAD, 0]);
  const lane = group('Road', whole); block('Road deck', [2 * FACE + .1, .006, .094], road, lane, [0, .0075, 0]);
  for (const [name, s] of [['Near kerb', 1], ['Far kerb', -1]]) block(name, [2 * FACE - .006, .013, .007], trim, lane, [0, .0085, s * .0470]);
  shape('Centre line', 'dashes', () => boxes(Array.from({ length: 13 }, (_, i) => [.022, .0008, .0026, (i - 6) * .045, 0, 0]), .0001), trim, lane, [0, .0107, 0]);
  // One finish for each beam, shared by the near and the far side
  const feel = beams.map(([name]) => mat(name, 'porcelain', { color: REST, rough: .34 }));
  for (const [name, s] of [['Near side', 1], ['Far side', -1]]) {
    const g = group(name, whole, [0, 0, s * SIDE]), pins = group('Joints', g);
    beams.forEach(([called, a, b], k) => {
      const [x, y] = joints[a], [u, v] = joints[b], slant = v !== y; block(called, [Math.hypot(u - x, v - y) - .006, slant ? .0088 : .0115, slant ? .0066 : .0090], feel[k], g, [(x + u) / 2, (y + v) / 2, 0], [0, 0, Math.atan2(v - y, u - x) * 360 / TAU]);
    });
    joints.forEach(([x, y], i) => { const p = group('Joint ' + (i + 1), pins, [x, y, 0], [90, 0, 0]); turned('Plate', [[0, -.0058], [.0098, -.0058], [.0104, -.0052], [.0104, .0052], [.0098, .0058], [0, .0058]], 28, trim, p); turned('Pin', [[0, -.0076], [.0036, -.0076], [.0044, -.0068], [.0044, .0068], [.0036, .0076], [0, .0076]], 18, brass, p); });
  }
  const cross = group('Cross beams', whole); joints.forEach(([x, y], i) => { rod((y ? 'Top bar ' : 'Road bar ') + (y ? i - PANELS : i + 1), y ? .0030 : .0034, 2 * SIDE, 14, trim, cross, [x, y, 0], [90, 0, 0]); });
  // Colours over time
  const unit = influence(net), times = Array.from({ length: LENGTH * 4 + 1 }, (_, i) => i / 4), table2 = times.map(t => forces(unit, t)), most = Math.max(...table2.flat().map(Math.abs));
  const colour = f => { const k = Math.min(1, Math.abs(f) / most * 1.25) ** .7, to = f > 0 ? PULL : PUSH; return REST.map((x, i) => Math.round((x + (to[i] - x) * k) * 1000) / 1000); };
  feel.forEach((id, k) => { const row = times.map((t, i) => [t, colour(table2[i][k])]), same = (a, b) => a && b && a[1].join() === b[1].join(); keys(id, 'color', row.filter((x, i) => !(same(row[i - 1], x) && same(x, row[i + 1])))); set(id, 'color', row[0][1]); });

  // ---- Truck ----
  const truck = group('Truck', null, [0, deck, 0]), wheel = HIDDEN * 2 / (TAU * 9), up = wheel + .003;   // nine full turns of a wheel from tower to tower
  block('Frame', [.092, .005, .026], iron, truck, [0, up, 0]); block('Load bed', [.058, .006, .046], paint, truck, [-.017, up + .006, 0]); block('Head board', [.004, .016, .046], paint, truck, [.0105, up + .015, 0]);
  const cab = group('Cab', truck, [.0315, up + .001, 0]);
  shape('Cabin', 'cabin', () => plate([[-.0165, 0], [.0165, 0], [.0175, .004], [.0165, .017], [.0100, .0375], [.0070, .0395], [-.0145, .0395], [-.0165, .0375]], .044, .0016), paint, cab);
  shape('Side windows', 'window', () => plate([[-.0100, .0185], [.0125, .0185], [.0072, .0345], [-.0100, .0345]], .0446, .0002), glass, cab);
  shape('Windscreen', 'screen', () => plate(oblong(.036, .0155, .002), .0012, .0003), glass, cab, [.0135, .0268, 0], [0, 90, 0]);
  set('o' + (next - 1), 'transform.r', [-17.6, 90, 0]);
  block('Bumper', [.004, .006, .044], iron, cab, [.0185, .0015, 0]); const lamp = mat('Headlight', 'glow', { color: [1, .90, .66], emit: 2.5 });
  for (const [name, s] of [['Near headlight', 1], ['Far headlight', -1]]) turned(name, [[0, 0], [.0038, 0], [.0034, .0012], [0, .0018]], 20, lamp, cab, [.0168, .0095, s * .0145], [0, 0, -90]);
  for (const [name, x] of [['Rear wheels', AXLES[0]], ['Front wheels', AXLES[1]]]) {
    const g = group(name, truck, [x, wheel, 0]); keys(g, 'transform.r.2', [[0, 0], [LENGTH, -3240]]); rod('Axle', .002, .044, 12, iron, g, [0, 0, 0], [90, 0, 0]);
    for (const [side, s] of [['Near', 1], ['Far', -1]]) { const w = group(side + ' wheel', g, [0, 0, s * .0235], [90, 0, s > 0 ? 0 : 180]), h = .0045; turned('Tyre', [[0, -h], [wheel - .0015, -h], [wheel, .0015 - h], [wheel, h - .0015], [wheel - .0015, h], [.0078, h], [.0072, h - .001], [0, h - .001]], 32, tyre, w); turned('Hub', [[0, .003], [.0068, .003], [.0062, .0040], [.003, .0044], [.0026, .0056], [0, .0058]], 24, trim, w); for (let i = 0; i < 4; i++) rod('Bolt ' + (i + 1), .0009, .001, 8, iron, w, [.0046 * Math.cos(i * TAU / 4), .0046, .0046 * Math.sin(i * TAU / 4)]); }
  }
  const load = group('Heavy weight', truck, [-.019, up + .009, 0]);
  turned('Iron weight', [[0, 0], [.0200, 0], [.0212, .0012], [.0212, .0205], [.0206, .0222], [.0190, .0236], [.0100, .0256], [.0068, .0272], [.0060, .0290], [.0064, .0308], [.0102, .0326], [.0116, .0350], [.0110, .0376], [.0084, .0396], [0, .0404]], 56, iron, load);
  turned('Brass band', [[0, .0070], [.0214, .0070], [.0219, .0075], [.0219, .0135], [.0214, .0140], [0, .0140]], 56, brass, load);
  const last = LENGTH / 2 - .01; keys(truck, 'transform.t.0', [[0, 0], [last, r5(place(last)), 'step'], [LENGTH / 2, -HIDDEN], [LENGTH, 0]]);

  // ---- Colour key, let into the front of the base: arrows that meet are a push, arrows that part are a pull ----
  const key = group('Colour key', null, [0, -.003, .1755], [90, 0, 0]);
  block('Sign', [.262, .004, .036], trim, key); for (const [name, s] of [['Left screw', -1], ['Right screw', 1]]) turned(name, [[0, 0], [.0030, 0], [.0024, .0010], [0, .0013]], 20, brass, key, [s * .1225, .0019, 0]);
  for (const [name, x, s, look] of [['Pushed', -.058, 1, mat('Pushed', 'porcelain', { color: PUSH })], ['Pulled', .058, -1, mat('Pulled', 'porcelain', { color: PULL })]]) {
    const g = group(name, key, [x, .0028, 0]); block('Beam', [.040, .003, .0115], look, g);
    for (const [side, d] of [['Left arrow', -1], ['Right arrow', 1]]) rod(side, .0125, .003, 3, look, g, [d * (s > 0 ? .0365 : .0302), 0, 0], [0, d * s > 0 ? -90 : 90, 0]);   // the same gap to the beam both ways
  }

  // ---- Towers: a block with an arch cut into it, where the truck disappears ----
  const low = .051, high = ROAD + .128, deep = .142;   // the ends of a tower
  for (const [name, s] of [['Left', -1], ['Right', 1]]) {
    const g = group(name + ' tower', null, [s * (FACE + deep / 2), 0, 0]), cut = (a, b, called) => { const id = 'o' + next++; edits.push({ op: 'csg', how: 'subtract', a, b, name: called, id }); return id; };
    const body = obj('Block', 'mesh', { shape: 'box', w: deep, h: high - low, d: .168 }, stone, g, [0, (high + low) / 2, 0]), wall = .008;
    const arch = rod('Round cutter', .041, deep, 40, dark, g, [-s * wall, deck + .040, 0], [0, 0, 90]), door = obj('Door cutter', 'mesh', { shape: 'box', w: deep, h: .0505, d: .082 }, dark, g, [-s * wall, deck + .01475, 0]);
    cut(cut(body, arch, 'Block with round top'), door, 'Walls');
    const legs = (y, z) => [0, 1, 2, 3].map(i => [0, y + (.040 - y) * i / 3, z]), r = .0435, k = r * .5523;
    obj('Arch trim', 'curve', { points: [...legs(0, r), [0, .040 + k, r], [0, .040 + r, k], [0, .040 + r, 0], [0, .040 + r, -k], [0, .040 + k, -r], ...legs(0, -r).reverse()].map(p => p.map(r5)), radius: .0036, segs: 12, sides: 12 }, trim, g, [-s * deep / 2, deck, 0]);
    block('Foot', [deep + .012, .014, .180], trim, g, [0, low + .007, 0]); block('Ledge', [deep + .014, .008, .182], trim, g, [0, high + .004, 0]); block('Belt', [deep + .007, .006, .175], trim, g, [0, ROAD - .003, 0]);
    shape('Corner stones', 'corners', () => boxes([1, -1].flatMap(x => [1, -1].flatMap(z => Array.from({ length: 7 }, (_, i) => { const w = i % 2 ? .020 : .032, d = i % 2 ? .032 : .020, out = .0022; return [w, .0262, d, x * (deep / 2 + out - w / 2), .0147 + i * .0292, z * (.084 + out - d / 2)]; }))), .0012), corner, g, [0, low + .014, 0]);
    shape('Roof', 'roof', () => roof(.076, .089, .066, .007, 6), copper, g, [0, high + .008, 0]); block('Ridge', [.019, .006, .045], trim, g, [0, high + .078, 0]); rod('Mast', .0016, .020, 14, brass, g, [0, high + .090, 0]); ball('Mast ball', .0052, 28, brass, g, [0, high + .103, 0]);
    for (const [side, at, turn] of [['Front', [0, .206, .084], [90, 0, 0]], ['Back', [0, .206, -.084], [-90, 0, 0]], ['End', [s * deep / 2, .206, 0], [0, 0, -90 * s]]]) { const w = group(side + ' window', g, at, turn); turned('Frame', [[.0150, 0], [.0215, 0], [.0215, .003], [.0200, .0045], [.0165, .0045], [.0150, .003]], 40, trim, w); rod('Glass', .0155, .003, 40, glass, w); for (const [bar, turn] of [['Upright bar', 90], ['Level bar', 0]]) block(bar, [.031, .003, .0024], trim, w, [0, .0018, 0], [0, turn, 0]); }
    block('Bridge seat', [.046, ROAD - .012 - low, .158], stone, g, [-s * (deep / 2 + .013), (ROAD - .012 + low) / 2, 0]); block('Seat plate', [.050, .006, .162], trim, g, [-s * (deep / 2 + .013), ROAD - .009, 0]);
  }

  // ---- Table and landscape ----
  turned('Table', [[1.5, 0], [0, 0]], 96, table, null, [0, -.028, 0]);   // no wider: a very wide floor makes all shadows coarse. The backdrop has its colour, so the edge does not show
  const land = group('Landscape');
  shape('Wooden base', 'base', () => plate(oblong(.93, .35, .014), .050, .0025), walnut, land, [0, -.003, 0], [-90, 0, 0]);
  block('River', [.60, .008, .326], water, land, [0, .025, 0]);
  const shore = z => .185 + .022 * Math.sin(z * 17 + .6), upper = z => .222 + .016 * Math.sin(z * 21 + 1.4);
  for (const [name, s] of [['Left', -1], ['Right', 1]]) {
    const g = group(name + ' bank', land), a = s < 0 ? shore : z => shore(z + .19), b = s < 0 ? upper : z => upper(z + .15);
    shape('Beach', 'beach' + s, () => bank(s, .445, .3284, z => a(z) - .011 - .004 * Math.sin(z * 31 + s), .021, .0315), sand, g);
    shape('Meadow', 'bank' + s, () => bank(s, .453, .33, a, .021, .040), grass, g); shape('Upper meadow', 'hill' + s, () => bank(s, .447, .318, b, .038, .052), hill, g);
  }
  // Low waves that drift a little to and fro
  const ripples = group('Ripples', land);
  [[-.095, .128, 1], [-.02, .092, .8], [.075, .066, .7], [-.055, .040, .75], [.03, -.012, .9], [-.10, -.045, .7], [.01, -.085, 1], [-.075, -.125, .8], [.055, -.135, .7]].forEach(([x, z, k], i) => {
    const g = obj('Ripple ' + (i + 1), 'curve', { points: [[-.026, 0, 0], [-.016, 0, -.007], [-.009, 0, -.007], [0, 0, 0], [.009, 0, .007], [.016, 0, .007], [.026, 0, 0]], radius: .0011, segs: 10, sides: 8 }, wave, ripples, [x, .0290, z], [0, 0, 0], [k, .35, k]), far = i % 2 ? .007 : -.007;
    keys(g, 'transform.t.0', [[0, x, 'ease-in-out'], [LENGTH / 2, r5(x + far), 'ease-in-out'], [LENGTH, x]]);
  });
  const stones = group('River stones', land), pebble = [[-.011, -.006], [.003, -.009], [.012, -.003], [.010, .007], [-.003, .009], [-.012, .003]];
  [[-.165, .142, 1.1, 20], [-.181, .118, .7, 80], [.170, .098, .8, 140], [.158, .118, 1.1, 200], [-.196, -.02, .9, 60], [.186, -.06, 1, 10], [-.158, -.13, .9, 120]].forEach(([x, z, k, turn], i) => shape('Stone ' + (i + 1), 'stone', () => plate(pebble, .012, .0034), rock, stones, [x, .0315, z], [-90, 0, turn], [k, k, k]));
  const boat = group('Rowing boat', land, [.058, .0262, .112], [0, 14, 0]); keys(boat, 'transform.r.0', [[0, -2.5, 'ease-in-out'], [1.5, 2.5, 'ease-in-out'], [3, -2.5, 'ease-in-out'], [4.5, 2.5, 'ease-in-out'], [6, -2.5]]);
  shape('Hull', 'hull', () => hull(.074, .027, .0125), walnut, boat); for (const [name, x, w] of [['Front seat', -.016, .0168], ['Rear seat', .014, .0176]]) block(name, [.007, .0014, w], trim, boat, [x, .0098, 0]);
  for (const [name, s] of [['Near oar', 1], ['Far oar', -1]]) { const oar = group(name, boat, [-.001, .0136, s * .0075], [0, s * 5, 0]); rod('Pole', .0009, .044, 10, trim, oar, [0, 0, 0], [0, 0, 90]); block('Blade', [.013, .0012, .005], trim, oar, [.026, 0, 0]); }
  const trees = group('Trees', land);
  [[-.262, .124, 1.1], [-.420, .130, .95], [-.385, .143, .6], [.268, .130, .85], [.415, .134, 1.05], [-.262, -.124, 1], [-.40, -.128, .8], [.27, -.126, 1.1], [.42, -.130, .85]].forEach(([x, z, s], i) => {
    const g = obj('Tree ' + (i + 1), 'group', {}, null, trees, [x, .0515, z], [0, i * 67, 0], [s, s, s]), look = i % 3 === 1 ? fresh : leaves; rod('Trunk', .0028, .030, 12, bark, g, [0, .014, 0]);
    for (const [part, radius, at] of [['Crown', .0170, [0, .040, 0]], ['Side leaves', .0125, [.0105, .034, .004]], ['Back leaves', .0115, [-.0095, .036, -.006]], ['Top leaves', .0118, [-.001, .054, .001]]]) ball(part, radius, 24, look, g, at);
  });
  const shrubs = group('Shrubs', land); [[-.337, .138, 1], [-.318, .144, .7], [.345, .142, .9], [.366, .138, .65], [-.33, -.138, .9], [.35, -.138, 1]].forEach(([x, z, k], i) => obj('Shrub ' + (i + 1), 'mesh', { shape: 'sphere', radius: .012, segs: 24 }, i % 2 ? leaves : fresh, shrubs, [x, .054, z], [0, 0, 0], [k * 1.2, k * .8, k]));

  add('l', 'light', { name: 'Sun', type: 'sun', dir: [.50, -.74, -.45], color: [1, .94, .84], intensity: 2.6, size: .03 });
  return apply(emptyScene('Truss bridge'), edits).scene;
}

/** An entry for the list of starts: {id, name, about, make}. */
export const start_bridge = { id: 'bridge', name: 'Truss bridge', about: 'A truck takes a heavy weight across. Each beam shows the force it feels: blue is pulled, red is pushed, and ivory rests.', make: bridge };
