// Starter scene: gears that really mesh. A hand crank turns a gear of 18 teeth, the wheel of 36 teeth goes round once for every two of its turns,
// and a rod from that wheel lifts a small sun. The teeth are involutes, the curve of real gears: they touch without cutting into each other at any moment.
// Lengths are metres, angles are degrees. The wheels turn about Z, towards the viewer. Shapes that the workspace has no word for are made here as meshes.
import { apply, emptyScene, makeAsset, packMesh } from './model.mjs';
import { encodePNG } from './codec.mjs';
import { finish, texture } from './looks.mjs';

const TAU = 2 * Math.PI, RAD = TAU / 360, r5 = x => { const y = Math.round(x * 1e5) / 1e5; return y === 0 ? 0 : y; };

// ---- The sizes that belong together ----
const MODULE = .004;                                  // pitch diameter for each tooth; gears mesh only when it is the same
const PRESSURE = 25 * RAD, PLAY = .00016;             // the slope of the teeth, and the free space between two of them
const BIG = 36, CRANK = 18, SMALL = 12;               // teeth: ratios 2 and 3
const TURN = 6;                                       // seconds for one turn of the big wheel, then everything stands as at the start
const PIN = .028, ROD = .124, START = 60;             // crank pin from the middle of the wheel, length of the rod, angle of the pin at 0 s
const pitch = teeth => teeth * MODULE / 2, at = (r, deg) => [r * Math.cos(deg * RAD), r * Math.sin(deg * RAD)];
// How far a gear must be turned so that its gap meets a tooth of the big wheel, which has a tooth at every 10 degrees
const meshed = (teeth, way) => way + 180 - 180 / teeth;

// ---- Shapes ----
/** The outline of a gear, counter-clockwise, with a tooth in the direction of angle 0. */
function gearOutline(teeth) {
  const rp = pitch(teeth), rb = rp * Math.cos(PRESSURE), tip = rp + MODULE, root = rp - 1.25 * MODULE, inv = a => Math.tan(a) - a, out = [];
  const half = r => Math.PI / (2 * teeth) - PLAY / (2 * rp) + inv(PRESSURE) - inv(Math.acos(Math.min(1, rb / r)));   // half the angle a tooth fills at this distance
  const low = Math.max(rb, root + .0007), side = [[root, half(low) + .0008 / root], [root + .0002, half(low) + .0003 / root], [root + .0007, half(low) + .00002 / root]];
  for (let i = low > root + .00071 ? 0 : 1; i <= 6; i++) { const r = low + (tip - .0003 - low) * i / 6; side.push([r, half(r)]); }
  side.push([tip, half(tip) - .0003 / tip]);
  for (let i = 0; i < teeth; i++) for (const [r, a] of [...side.map(([r, a]) => [r, -a]), ...side.map(([r, a]) => [r, a]).reverse()]) { const w = i / teeth * TAU + a; out.push([r * Math.cos(w), r * Math.sin(w)]); }
  return out;
}
/** An outline given thickness along Z, with rounded rims. hole: radius of a round opening. Without one, the outline must read the same from its middle point backwards (left and right sides in pairs). */
function solid(outline, thick, { hole = 0, round = .0004, steps = 1, grain = .1 } = {}) {
  const pos = [], nor = [], uv = [], idx = [], n = outline.length;
  const put = (x, y, z, a, b, c) => { pos.push(x, y, z); nor.push(a, b, c); uv.push(x / grain + .5, (y - z) / grain + .5); return pos.length / 3 - 1; };
  const levels = []; for (const s of [-1, 1]) for (let i = 0; i <= steps; i++) { const a = (s < 0 ? steps - i : i) / steps * TAU / 4; levels.push([round * (1 - Math.cos(a)), s * (thick / 2 - round * (1 - Math.sin(a))), Math.cos(a), s * Math.sin(a)]); }
  // One wall along a closed line. Corners sharper than 35 degrees stay edges.
  const wall = line => {
    const m = line.length, way = line.map((p, i) => { const q = line[(i + 1) % m], l = Math.hypot(q[0] - p[0], q[1] - p[1]); return [(q[1] - p[1]) / l, (p[0] - q[0]) / l]; });
    const cols = line.map((p, i) => {
      const a = way[(i + m - 1) % m], b = way[i], c = [a[0] + b[0], a[1] + b[1]], l = Math.hypot(...c), miter = [c[0] / l, c[1] / l], k = Math.min(1.5, 2 / l);
      const col = q => levels.map(([d, z, out, up]) => put(p[0] - miter[0] * d * k, p[1] - miter[1] * d * k, z, q[0] * out, q[1] * out, up));
      if (l > 2 * Math.cos(17.5 * RAD)) { const one = col(miter); return [one, one]; } return [col(a), col(b)];
    });
    for (let i = 0; i < m; i++) { const a = cols[i][1], b = cols[(i + 1) % m][0]; for (let j = 0; j + 1 < levels.length; j++) idx.push(a[j], b[j], b[j + 1], a[j], b[j + 1], a[j + 1]); }
    return cols.map(c => c[0]);
  };
  const outer = wall(outline), inner = hole ? wall(outline.map(([x, y]) => { const l = Math.hypot(x, y); return [x / l * hole, y / l * hole]; }).reverse()).reverse() : null;
  for (const top of [0, levels.length - 1]) {
    const s = top ? 1 : -1, flat = c => { const v = c[top] * 3; return put(pos[v], pos[v + 1], pos[v + 2], 0, 0, s); }, a = outer.map(flat), face = (p, q, r) => idx.push(p, ...(top ? [q, r] : [r, q]));
    if (inner) { const b = inner.map(flat); for (let i = 0; i < n; i++) { const j = (i + 1) % n; face(b[i], a[i], a[j]); face(b[i], a[j], b[j]); } }
    else for (let i = 0; i < n / 2 - 1; i++) { face(a[i], a[i + 1], a[n - 2 - i]); face(a[i], a[n - 2 - i], a[n - 1 - i]); }
  }
  return { pos: Float32Array.from(pos), nor: Float32Array.from(nor), uv: Float32Array.from(uv), idx: Uint32Array.from(idx), groups: [{ start: 0, count: idx.length, mat: 0 }] };
}
// Outlines from the lower right corner around to the lower left one. Both sides have the same points, mirrored.
const both = right => [...right, ...right.map(([x, y]) => [-x, y]).reverse()];
const arc = (x, y, r, from, to, n) => Array.from({ length: n + 1 }, (_, i) => { const [a, b] = at(r, from + (to - from) * i / n); return [x + a, y + b]; });
const panel = (w, h, r) => both([...arc(w / 2 - r, r - h / 2, r, -89, 0, 8), ...arc(w / 2 - r, h / 2 - r, r, 0, 89, 8)]);
const arch = (w, h) => both([...arc(w / 2 - .006, .006, .006, -89, 0, 6), ...arc(0, h - w / 2, w / 2, 0, 89.5, 40)]);
// A flat shape between a lower and an upper line, both from left to right
const between = (from, to, low, high, n = 32) => { const x = Array.from({ length: n + 1 }, (_, i) => from + (to - from) * i / n); return [...x.map(x => [x, low(x)]), ...x.map(x => [x, high(x)]).reverse()]; };
// A spoke along +Y that grows wider where it meets the hub and the rim
const spoke = (from, to, thin, wide) => both(Array.from({ length: 13 }, (_, i) => { const t = i / 12; return [thin + (wide - thin) * Math.abs(2 * t - 1) ** 3.2, from + (to - from) * t]; }));
// Corners of a turned profile made round: [distance from the middle, height, radius of the corner]
const soften = (points, steps = 3) => points.flatMap(([x, y, r = 0], i) => {
  const a = points[i - 1], b = points[i + 1]; if (!r || !a || !b) return [[r5(x), r5(y)]];
  const la = Math.hypot(a[0] - x, a[1] - y), lb = Math.hypot(b[0] - x, b[1] - y), c = Math.min(r, la / 2, lb / 2);
  return Array.from({ length: steps + 1 }, (_, j) => { const t = j / steps, w = 1 - t; return [0, 1].map(k => { const p = [x, y][k]; return r5(p + w * w * (a[k] - p) / la * c + t * t * (b[k] - p) / lb * c); }); });
});

function gears() {
  const edits = [], set = (id, path, value) => edits.push({ op: 'set', id, path, value }); let next = 1;
  const add = (letter, type, value) => { const id = letter + next++; edits.push({ op: 'add', type, id, value }); return id; };
  const mat = (id, name, change = {}) => { const { map, ...m } = finish(id); return add('m', 'material', { ...m, name, ...change }); };
  const obj = (name, kind, source, m, parent = null, t = [0, 0, 0], r = [0, 0, 0], s = [1, 1, 1]) => add('o', 'object', { name, kind, parent, source, mat: m, transform: { t: t.map(r5), r: r.map(r5), s } });
  const group = (name, parent, t, r) => obj(name, 'group', {}, null, parent, t, r);
  const shape = (key, mesh) => { edits.push({ op: 'add', type: 'asset', id: key + '.mesh', value: makeAsset('model/x-denbox-mesh', packMesh(mesh)) }); return { shape: 'asset', asset: key + '.mesh', mats: [] }; };
  const made = (name, source, ...rest) => obj(name, 'mesh', source, ...rest), box = (name, [w, h, d], ...rest) => made(name, { shape: 'box', w, h, d }, ...rest), ball = (name, radius, ...rest) => made(name, { shape: 'sphere', radius, segs: radius > .01 ? 48 : 28 }, ...rest);
  // Turned parts stand along Y. Those that lie along Z, like every axle here, are tipped by FRONT.
  const turned = (name, profile, segs, ...rest) => made(name, { shape: 'lathe', profile: soften(profile), segs }, ...rest), pin = (name, r, long, ...rest) => turned(name, [[0, 0], [r, 0, .0005], [r, long, .0008], [0, long]], 32, ...rest), FRONT = [90, 0, 0];
  const keys = (id, path, list) => { for (const [t, value] of list) edits.push({ op: 'keyframe', id, path, t: r5(t), value: r5(value), ease: 'linear' }); };

  set('anim', 'length', TURN); set('camera', 'eye', [.40, .36, 1.09]); set('camera', 'target', [.004, .221, 0]); set('camera', 'fov', 26.5);
  const n = 512, wood = texture('wood', n, 7).rgba.slice(); for (let i = 0; i < wood.length; i += 4) { const g = 105 + .56 * (wood[i] * .21 + wood[i + 1] * .72 + wood[i + 2] * .07) & ~3; wood[i] = wood[i + 1] = wood[i + 2] = g; }
  edits.push({ op: 'add', type: 'asset', id: 'wood.png', value: makeAsset('image/png', encodePNG(wood, n, n)) });
  const ivory = mat('ivory', 'Ivory plate'), brass = mat('brass', 'Brass', { color: [1, .745, .455], rough: .34, metal: .7, brush: .6 }), graphite = mat('graphite', 'Graphite', { color: [.42, .45, .49], rough: .36, metal: .6, brush: .6 }), copper = mat('copper', 'Copper', { color: [.93, .575, .43], rough: .34, metal: .7 }), steel = mat('steel', 'Steel', { rough: .3, metal: .85 }), walnut = mat('walnut', 'Walnut', { map: 'wood.png' }), sun = mat('lacquer', 'Sun red', { color: [.86, .33, .16], rough: .22 }), enamel = mat('porcelain', 'White enamel'), room = mat('clay', 'Paper backdrop', { color: [.63, .745, .73], rough: .96 }), sage = mat('clay', 'Sage paint', { color: [.64, .71, .60], rough: .7 }), pine = mat('clay', 'Pine paint', { color: [.27, .44, .43], rough: .62 });

  // A sheet of paper that bends up behind the machine: one row of Bezier patches
  const line = [[0, 1.5], [0, .8], [0, .1], [0, -.3], [0, -.62], [.10, -.85], [.42, -.85], [1.0, -.85], [1.5, -.85], [2.0, -.85]], sheet = [0, 3, 6].map(i => line.slice(i, i + 4).flatMap(([y, z]) => [-2.1, -.7, .7, 2.1].map(x => [x, y, z])));
  obj('Backdrop', 'patch', { patches: sheet, tolerance: .001, budget: 1200 }, room);

  const machine = group('Machine', null, [0, .028, 0]), Y = .15;   // Y: height of the big wheel above the base
  made('Base', shape('base', solid(panel(.33, .15, .016), .024, { round: .003, steps: 4, grain: .34 })), walnut, machine, [0, -.012, .012], [-90, 0, 0]);
  for (const [i, [x, z]] of [[-.14, -.045], [.14, -.045], [-.14, .069], [.14, .069]].entries()) turned('Foot ' + (i + 1), [[0, 0], [.009, 0, .001], [.010, .0045], [0, .0045]], 32, graphite, machine, [x, -.028, z]);
  made('Back plate', shape('plate', solid(arch(.27, .346), .01, { round: .0018, steps: 3 })), ivory, machine, [0, 0, -.005]);
  // Painted hills under the sun, framed by a brass line that lies half in the plate. Every line of hills is thicker than the one behind it.
  const inside = .1285, foot = .0065, layer = (key, thick, high) => shape(key, solid(between(.0012 - inside, inside - .0012, () => foot + .0012, high), thick, { round: .0005, steps: 2 }));
  made('Far hills', layer('far-hills', .0026, x => .094 + .013 * Math.sin(x * 23 + .5) + .004 * Math.sin(x * 51)), sage, machine, [0, 0, .0003]);
  made('Near hills', layer('near-hills', .004, x => .040 + .012 * Math.sin(2.4 - x * 21)), pine, machine, [0, 0, .001]);
  const top = .346 - .135, c = .0045, straight = (a, b) => [1 / 3, 2 / 3, 1].map(t => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t]), bow = (x, y, r, from, to) => { const k = 4 / 3 * Math.tan((to - from) * RAD / 4), [a, b] = at(r, from), [e, f] = at(r, to); return [[x + a - b * k, y + b + a * k], [x + e + f * k, y + f - e * k], [x + e, y + f]]; };
  const frame = [[0, foot], ...straight([0, foot], [inside - c, foot]), ...bow(inside - c, foot + c, c, -90, 0), ...straight([inside, foot + c], [inside, top]), ...bow(0, top, inside, 0, 90), ...bow(0, top, inside, 90, 180), ...straight([-inside, top], [-inside, foot + c]), ...bow(c - inside, foot + c, c, 180, 270), ...straight([c - inside, foot], [.0004, foot])];
  obj('Brass line', 'curve', { points: frame.map(([x, y]) => [r5(x), r5(y), .0006]), radius: .0015, segs: 32, sides: 10 }, brass, machine);
  for (const [i, [x, y, z, way]] of [[-.116, .019, .003, 24], [.116, .019, .003, -38], [-.084, .286, 0, 62], [.084, .286, 0, 8]].entries()) {
    const g = group('Plate screw ' + (i + 1), machine, [x, y, z], [0, 0, way]); turned('Screw head', [[0, 0], [.0052, 0], [.0052, .0012, .0006], [.0034, .0029, .002], [0, .0031]], 32, brass, g, [0, 0, 0], FRONT); box('Screw slot', [.0074, .001, .0012], graphite, g, [0, 0, .0026]);
  }
  // Behind the plate: two brackets that hold it up
  const brace = shape('brace', solid(between(0, .046, () => 0, x => .007 + .105 * (1 - x / .046) ** 2.2, 20), .012, { round: .0014, steps: 3, grain: .2 }));
  for (const side of [-1, 1]) made(side < 0 ? 'Left bracket' : 'Right bracket', brace, walnut, machine, [side * .112, 0, -.0096], [0, 90, 0]);

  // Gears. Each group turns about its own middle; what is inside turns with it. The big axle is shorter: the connecting rod passes in front of it.
  const wheel = (name, teeth, way, hole, m, turns) => {
    const [x, y] = way === null ? [0, 0] : at(pitch(BIG) + pitch(teeth), way), first = way === null ? 0 : meshed(teeth, way);
    pin(name + ' axle', .0046, way === null ? .0252 : .0275, steel, machine, [x, Y + y, 0], FRONT); turned(name + ' spacer', [[0, 0], [.0098, 0, .001], [.0098, .0105, .001], [0, .0105]], 40, steel, machine, [x, Y + y, 0], FRONT);
    turned(name + ' nut', [[0, 0], [.0098, 0], [.0098, .0045, .0008], [0, .0045]], 6, steel, machine, [x, Y + y, -.0098], [-90, 0, 0]);
    const g = group(name, machine, [x, Y + y, .016], [0, 0, first]); keys(g, 'transform.r.2', [[0, first], [TURN, first + 360 * turns]]);
    made(name + ' teeth', shape(teeth + '-teeth', solid(gearOutline(teeth), .01, { hole })), m, g); return g;
  };
  const big = wheel('Big wheel', BIG, null, .0575, brass, 1), arm = shape('spoke', solid(spoke(.009, .0582, .0031, .0062), .0062, { round: .0009, steps: 2 }));
  for (let i = 0; i < 6; i++) made('Spoke ' + (i + 1), arm, brass, big, [0, 0, 0], [0, 0, START - 90 + i * 60]);
  turned('Big wheel hub', [[0, -.005], [.0135, -.005, .0008], [.0135, .0052, .0012], [.0085, .0066, .001], [.0085, .0072, .0004], [0, .0072]], 48, brass, big, [0, 0, 0], FRONT);

  const crank = wheel('Crank gear', CRANK, -40, .0255, graphite, -2);
  turned('Crank gear web', [[0, -.003], [.026, -.003], [.026, .003], [.0125, .003, .001], [.0115, .0052, .0008], [0, .0052]], 64, graphite, crank, [0, 0, 0], FRONT);
  // The handle: arm in front of the gear, and a grip to hold
  const handle = group('Hand crank', crank, [0, 0, .012], [0, 0, 118]), reach = .043;
  made('Crank arm', shape('crank-arm', solid(both([...arc(0, 0, .0085, -89, 40, 8), [.0045, .0115], [.004, reach - .0095], ...arc(0, reach, .0065, -38, 89, 8)]), .005, { round: .0012, steps: 3 })), brass, handle);
  turned('Crank cap', [[0, 0], [.0058, 0], [.0058, .0028, .0012], [0, .0032]], 32, steel, handle, [0, 0, .0025], FRONT);
  turned('Grip', [[0, 0], [.0042, 0, .0006], [.0046, .003, .001], [.0072, .016, .012], [.0058, .031, .004], [0, .0335]], 40, walnut, handle, [0, reach, .0025], FRONT);

  const small = wheel('Small gear', SMALL, 220, .0085, copper, -3);
  turned('Small gear hub', [[0, -.004], [.0088, -.004], [.0088, .0062, .0008], [.0062, .0085, .0008], [0, .0085]], 40, copper, small, [0, 0, 0], FRONT);
  const whirl = group('Whirl', small, [0, 0, .0125]);
  for (let i = 0; i < 3; i++) { const [x, y] = at(.0315, 90 + i * 120), g = group('Whirl arm ' + (i + 1), whirl, [0, 0, 0], [0, 0, i * 120]); made('Rod', { shape: 'cylinder', radius: .0015, height: .028, segs: 16 }, steel, g, [0, .014, 0]); ball('Weight', .0062, brass, g, [0, .0305, 0]); }
  turned('Whirl cap', [[0, 0], [.0064, 0], [.0064, .0062, .002], [0, .0076]], 32, steel, whirl, [0, 0, -.004], FRONT);

  // The rod joins a pin on the wheel to the slider. Its lower end rides on the wheel, so only its angle needs keys.
  const steps = 36, sway = a => Math.asin(PIN * Math.cos(a * RAD) / ROD) / RAD, height = a => Y + PIN * Math.sin(a * RAD) + ROD * Math.cos(sway(a) * RAD), times = Array.from({ length: steps + 1 }, (_, i) => [i / steps * TURN, i / steps * 360]);
  const [px, py] = at(PIN, START); pin('Crank pin', .0036, .017, steel, big, [px, py, .001], FRONT); turned('Pin seat', [[0, 0], [.0082, 0], [.0082, .0055, .0008], [0, .0055]], 36, brass, big, [px, py, .003], FRONT);
  const rod = group('Connecting rod', big, [px, py, .013], [0, 0, sway(START)]); keys(rod, 'transform.r.2', times.map(([t, a]) => [t, sway(START + a) - a]));
  made('Rod shank', shape('rod', solid(spoke(.005, ROD - .005, .0029, .0046), .0048, { round: .0011, steps: 2 })), graphite, rod);
  for (const [name, y, r] of [['Lower eye', 0, .0082], ['Upper eye', ROD, .007]]) turned(name, [[0, -.0032], [r, -.0032, .0008], [r, .0032, .0008], [0, .0032]], 40, graphite, rod, [0, y, 0], FRONT);

  // Two steel bars guide the slider, so that it can only go up and down
  const guide = group('Guide', machine), low = Y + .0825, high = Y + .168, bar = .024;
  for (const [name, y] of [['Lower bridge', low], ['Upper bridge', high]]) made(name, y === low ? shape('bridge', solid(panel(.068, .0085, .0035), .0215, { round: .0008, steps: 2 })) : { shape: 'asset', asset: 'bridge.mesh', mats: [] }, brass, guide, [0, y, .01075]);
  for (const s of [-1, 1]) made(s < 0 ? 'Left bar' : 'Right bar', { shape: 'cylinder', radius: .0026, height: high - low, segs: 24 }, steel, guide, [s * bar, (low + high) / 2, .0145]);
  const slider = group('Slider', machine, [0, height(START), .0145]); keys(slider, 'transform.t.1', times.map(([t, a]) => [t, height(START + a)]));
  made('Slider block', shape('slider', solid(panel(.052, .0095, .003), .0075, { round: .0009, steps: 2 })), graphite, slider);
  for (const s of [-1, 1]) turned(s < 0 ? 'Left sleeve' : 'Right sleeve', [[0, -.0068], [.0056, -.0068, .0008], [.0056, .0068, .0008], [0, .0068]], 32, brass, slider, [s * bar, 0, 0]);
  pin('Slider pin', .0032, .019, steel, slider, [0, 0, .002], FRONT);
  made('Lift rod', { shape: 'cylinder', radius: .0024, height: .088, segs: 24 }, steel, slider, [0, .046, 0]); turned('Sun collar', [[0, 0], [.0048, 0, .0006], [.0036, .006, .001], [0, .006]], 32, brass, slider, [0, .0865, 0]); 
  const dawn = group('Sun', slider, [0, .1045, 0]); ball('Sun ball', .0135, sun, dawn);
  // A flat crown of rays around the ball, long and short in turn, without the one that would lie on the rod
  const rays = Array.from({ length: 96 }, (_, i) => { const k = i % 8, w = Math.abs(k - 4) / 4, long = i % 16 < 4 || i % 16 >= 12; return at(.0165 + (long ? .0095 : .0055) * (i > 43 && i < 53 ? 0 : Math.max(0, w * 1.12 - .12)), i * 3.75 + 90); });
  made('Rays', shape('rays', solid(rays, .0026, { hole: .0125, round: .0004, steps: 2 })), brass, dawn);

  // White dots: the two dots of the first pair meet again after each turn of the big wheel
  const dot = (name, g, r, way) => made(name, { shape: 'cylinder', radius: .0021, height: .0006, segs: 24 }, enamel, g, [...at(r, way), .0052], FRONT);
  dot('Big wheel dot', big, pitch(BIG) - .0095, -40); dot('Crank gear dot', crank, pitch(CRANK) - .0075, 140 - meshed(CRANK, -40)); dot('Small gear dot', small, pitch(SMALL) - .0085, 90);

  // A lamp with a cone, not a sun: its shadows stay sharp although the backdrop is large. It is aimed so that the edge of the light stays out of the picture
  add('l', 'light', { name: 'Lamp', type: 'spot', pos: [-.72, 1.12, 1.24], dir: [.328, -.392, -.858], color: [1, .945, .86], intensity: 7.4, angle: 64, size: .035 });
  return apply(emptyScene('Gears and crank'), edits).scene;
}

/** An entry for the list of starts: make() gives a new, checked scene. */
export const start_gears = { id: 'gears', name: 'Gears and crank', about: 'A hand crank turns three gears with real teeth, and a rod on the big wheel lifts a small sun.', make: gears };
