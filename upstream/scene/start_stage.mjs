// Starter scene: a small product stage. Three plinths stand on a turntable; every two seconds the next one comes to the front and the light changes with it.
// The places turn against the table, so every plinth and product keeps its front to the viewer, also at the back.
// All plinths have the same height and stand at the middle of their place, so they can change places, and so can the products on them.
// Pure data, made only of edits, like the scenes of starts.mjs.
import { apply, emptyScene } from './model.mjs';
import { finish } from './looks.mjs';

const TAU = 2 * Math.PI, TALL = .11, FAR = .158;   // height of every plinth; distance of a place from the middle of the turntable
const r5 = x => Math.round(x * 1e5) / 1e5 + 0;

// Corners [distance from the middle, height, radius of the corner] made round, so that edges catch the light.
function round(points, steps = 4) {
  return points.flatMap(([x, y, r = 0], i) => {
    const a = points[i - 1], b = points[i + 1]; if (!r || !a || !b) return [[r5(x), r5(y)]];
    const to = p => { const l = Math.hypot(p[0] - x, p[1] - y), c = Math.min(r, l / 2) / l; return [x + (p[0] - x) * c, y + (p[1] - y) * c]; }, s = to(a), e = to(b);
    return Array.from({ length: steps + 1 }, (_, j) => { const t = j / steps, w = 1 - t; return [0, 1].map(k => r5(w * w * s[k] + 2 * w * t * [x, y][k] + t * t * e[k])); });
  });
}

function make() {
  const edits = []; let next = 1;
  const set = (id, path, value) => edits.push({ op: 'set', id, path, value });
  const add = (letter, type, value) => { const id = letter + next++; edits.push({ op: 'add', type, id, value }); return id; };
  const mat = (name, look, change = {}) => { const { map, ...m } = finish(look); return add('m', 'material', { ...m, name, ...change }); };
  const obj = (name, kind, source, material, parent = null, t = [0, 0, 0], r = [0, 0, 0], s = [1, 1, 1]) => add('o', 'object', { name, kind, parent, source, mat: material, transform: { t: t.map(r5), r, s } });
  const group = (name, parent, t, r) => obj(name, 'group', {}, null, parent, t, r);
  // Small things and things with many corners need fewer steps
  const turned = (name, profile, ...rest) => obj(name, 'mesh', { shape: 'lathe', profile: round(profile, profile.length > 12 ? 3 : 4), segs: Math.max(...profile.map(p => p[0])) < .022 ? 36 : 72 }, ...rest);
  const rod = (name, radius, height, ...rest) => obj(name, 'mesh', { shape: 'cylinder', radius, top: radius, height, segs: 48 }, ...rest);
  const ball = (name, radius, ...rest) => obj(name, 'mesh', { shape: 'sphere', radius, segs: 40 }, ...rest);
  const ring = (name, radius, thick, ...rest) => obj(name, 'mesh', { shape: 'lathe', closed: true, segs: 96, profile: Array.from({ length: 10 }, (_, i) => [r5(radius + thick * Math.cos(i / 10 * TAU)), r5(thick * Math.sin(i / 10 * TAU))]) }, ...rest);
  const light = (name, value) => add('l', 'light', { name, ...value });
  const keys = (id, path, ...list) => { for (const [t, value, ease = 'ease-in-out'] of list) edits.push({ op: 'keyframe', id, path, t, value, ease }); };
  // One value for each cue: hold for a second, then change for a second. The end is the beginning again, so the loop has no jump.
  const cues = (id, path, a, b, c) => keys(id, path, [0, a], [1, a], [2, b], [3, b], [4, c], [5, c], [6, a]);

  set('anim', 'length', 6); set('camera', 'eye', [.03, .35, 1.24]); set('camera', 'target', [0, .188, -.02]); set('camera', 'fov', 27);

  // ---- Finishes ----
  const wall = mat('Backdrop', 'clay', { color: [.53, .45, .42], rough: .96, double: true }), deck = mat('Stage', 'ivory', { color: [.50, .36, .31], rough: .5 }), tabletop = mat('Turntable', 'ivory', { color: [.84, .80, .74], rough: .42 }), brass = mat('Brass', 'brass', { color: [.95, .775, .53] });
  const clay = mat('Terracotta', 'clay', { color: [.70, .42, .33], rough: .8 }), plaster = mat('Plaster', 'ivory', { color: [.88, .85, .79], rough: .75 }), wood = mat('Walnut', 'walnut');
  const glass = mat('Green glass', 'amber', { color: [.15, .46, .34], alpha: .42, rough: .04, double: false }), dark = mat('Graphite', 'graphite'), rubber = mat('Black rubber', 'rubber', { color: [.13, .12, .12], rough: .55 });
  const glaze = mat('Ochre glaze', 'porcelain', { color: [.74, .53, .25], rough: .22 }), ink = mat('Ink lacquer', 'lacquer', { color: [.13, .19, .27], rough: .2 }), dial = mat('Dial', 'porcelain', { color: [.90, .88, .83], rough: .4 });
  const halo = mat('Halo light', 'glow', { color: [1, .74, .46], emit: 2 });

  // ---- Backdrop and stage ----
  // One smooth sheet: three Bezier patches for the floor, the bend and the wall
  const row = (y, z) => [-4.5, -1.5, 1.5, 4.5].map(x => [x, y, z]), k = .55 * .4, back = -.78;
  obj('Backdrop', 'patch', { patches: [[...row(0, 1.8), ...row(0, 1.1), ...row(0, .3), ...row(0, back + .4)], [...row(0, back + .4), ...row(0, back + .4 - k), ...row(.4 - k, back), ...row(.4, back)], [...row(.4, back), ...row(1.2, back), ...row(2, back), ...row(2.8, back)]], tolerance: .0005, budget: 3000 }, wall);
  ring('Halo', .235, .0038, halo, null, [0, .262, -.42], [90, 0, 0]); turned('Halo foot', [[0, 0], [.048, 0, .002], [.048, .010, .003], [.013, .013, .006], [.010, .034, .002], [0, .034]], brass, null, [0, 0, -.42]);
  const stage = group('Stage', null);
  turned('Stage base', [[0, 0], [.281, 0], [.281, .004], [.288, .004, .003], [.288, .022, .005], [0, .022]], deck, stage);
  ring('Brass edge', .2505, .0016, brass, stage, [0, .0222, 0]);
  const table = group('Turntable', stage, [0, .022, 0]);
  turned('Turntable top', [[0, 0], [.247, 0], [.247, .008, .003], [0, .008]], tabletop, table);
  keys(table, 'transform.r.1', [0, 0], [1, 0], [2, 120], [3, 120], [4, 240], [5, 240], [6, 360]);

  // ---- Three places, each with a plinth and a product ----
  // Where a place stands decides how far it turns to the middle: not at all in front, 22 degrees at the back right and back left
  const facing = [0, -22, 22], spot = (turn, step) => facing[(turn / 120 + step) % 3] - 120 * step;
  const place = (n, turn) => {
    const id = group('Place ' + n, table, [Math.sin(turn * TAU / 360) * FAR, .008, Math.cos(turn * TAU / 360) * FAR], [0, spot(turn, 0), 0]);
    keys(id, 'transform.r.1', ...[0, 1, 2, 3, 4, 5, 6].map(t => [t, spot(turn, Math.floor(t / 2))])); return id;
  };
  const product = (name, parent) => group(name, parent, [0, TALL, 0]);

  const one = place(1, 0), ribbed = group('Ribbed plinth', one);
  turned('Ribbed drum', [[0, 0], ...Array.from({ length: 6 }, (_, i) => [[.0595, i * TALL / 6, .002], [.0635, (i + .18) * TALL / 6, .003], [.0635, (i + .82) * TALL / 6, .003]]).flat(), [.0595, TALL, .002], [0, TALL]], clay, ribbed);
  const bottle = product('Bottle', one);
  turned('Flask', [[0, 0], [.036, 0, .006], [.040, .040, .02], [.030, .070, .016], [.0115, .080, .008], [.0115, .092], [0, .092]], glass, bottle);
  turned('Collar', [[0, .0885], [.0145, .0885, .001], [.0145, .0945, .001], [0, .0945]], brass, bottle); ball('Stopper', .0165, dark, bottle, [0, .108, 0]);

  const two = place(2, 240), arched = group('Arch plinth', two);
  // A block without its sharp corners, a round arch through it, and a shallow step around the opening
  const cut = (a, b, name, how = 'subtract') => { const id = 'o' + next++; edits.push({ op: 'csg', how, a, b, name, id }); return id; };
  const slab = (name, w, h, d, t, r) => obj(name, 'mesh', { shape: 'box', w, h, d }, plaster, arched, t, r), W = .112, bevel = (a, b, c) => (a + b - 2 * c) / Math.SQRT2;
  let solid = slab('Arch block', W, TALL + .003, W, [0, TALL / 2 - .0015, 0]);
  solid = cut(solid, slab('Corner cutter', bevel(W, W, .003), .3, bevel(W, W, .003), [0, TALL / 2, 0], [0, 45, 0]), 'Block with soft corners', 'intersect');
  for (const [name, r] of [['Side', [0, 0, 45]], ['Front', [45, 0, 0]]]) { const e = bevel(W, 2 * TALL, .0025); solid = cut(solid, slab(name + ' cutter', r[2] ? e : .4, e, r[2] ? .4 : e, [0, 0, 0], r), name + ' edges off', 'intersect'); }
  for (const [name, radius, deep, z] of [['Step', .041, .012, W / 2], ['Opening', .033, .2, 0]]) { solid = cut(solid, rod(name + ' top', radius, deep, plaster, arched, [0, .044, z], [90, 0, 0]), name + ' round'); solid = cut(solid, slab(name + ' door', radius * 2, .064, deep, [0, .012, z]), name === 'Step' ? 'Stepped block' : 'Arch'); }
  const speaker = product('Speaker', two);
  turned('Speaker foot', [[0, 0], [.021, 0, .001], [.019, .006, .001], [0, .006]], brass, speaker); ball('Body', .044, glaze, speaker, [0, .0425, 0], [0, 0, 0], [1, .98, .92]); turned('Speaker rim', [[0, 0], [.0285, 0], [.0285, .013, .0015], [.0255, .013, .001], [.0245, .010], [0, .010]], brass, speaker, [0, .044, .032], [90, 0, 0]);
  turned('Cone', [[0, 0], [.0244, 0], [.0244, .0036], [.0095, .0012], [0, .0012]], rubber, speaker, [0, .044, .0418], [90, 0, 0]); ball('Cone cap', .0088, brass, speaker, [0, .044, .0425], [0, 0, 0], [1, 1, .4]); rod('Knob', .0058, .007, brass, speaker, [0, .0885, 0]);

  const three = place(3, 120), balls = group('Ball plinth', three);
  for (const [name, y] of [['Lower disc', 0], ['Upper disc', TALL - .022]]) turned(name, [[0, 0], [.061, 0, .003], [.061, .022, .003], [0, .022]], wood, balls, [0, y, 0]);
  for (let i = 0; i < 3; i++) ball('Ball ' + (i + 1), .0332, brass, balls, [Math.sin(i * TAU / 3) * .0385, TALL / 2, Math.cos(i * TAU / 3) * .0385]);
  const clock = product('Clock', three), face = group('Clock face', clock, [0, .0475, 0], [90, 0, 0]);
  turned('Clock case', [[0, -.012], [.046, -.012, .004], [.046, .012, .003], [.042, .012, .001], [.0415, .009], [0, .009]], ink, face); rod('Dial', .0414, .001, dial, face, [0, .0094, 0]);
  const hand = (name, long, wide, turn) => { const g = group(name, face, [0, .0108, 0], [0, turn, 0]); obj(name + ' bar', 'mesh', { shape: 'box', w: wide, h: .0012, d: long }, dark, g, [0, 0, -long / 2 + .003]); };
  for (let i = 0; i < 12; i++) { const a = i * TAU / 12, long = i % 3 ? .004 : .0075; obj('Mark ' + (i || 12), 'mesh', { shape: 'box', w: i % 3 ? .0011 : .0019, h: .0008, d: long }, dark, face, [Math.sin(a) * (.0385 - long / 2), .0102, -Math.cos(a) * (.0385 - long / 2)], [0, r5(-a * 360 / TAU), 0]); }
  hand('Hour hand', .022, .0034, 60); hand('Minute hand', .033, .0022, -60); rod('Hand pin', .0028, .003, brass, face, [0, .011, 0]);
  turned('Winder', [[0, 0], [.0125, 0, .001], [.0125, .004, .001], [.006, .004], [.006, .009, .001], [0, .009]], brass, face, [0, -.0118, 0], [180, 0, 0]);
  obj('Clock foot', 'mesh', { shape: 'box', w: .046, h: .008, d: .026 }, brass, clock, [0, .004, 0]);

  // ---- Light cues: amber, rose, dusk ----
  const key = light('Front light', { type: 'spot', pos: [-.72, .98, .82], dir: [.72, -.86, -.82], color: [1, .90, .76], intensity: 4.2, angle: 105, size: .06 });
  // Stands low behind the stage, so the wall is bright inside the halo and falls off to all sides
  const wash = light('Wall light', { type: 'point', pos: [0, .37, -.50], color: [1, .62, .36], intensity: .30, size: .05, shadow: false });
  const edge = light('Edge light', { type: 'spot', pos: [.75, .62, -.45], dir: [-.75, -.46, .45], color: [1, .80, .62], intensity: 1.8, angle: 40, size: .05, shadow: false });
  cues(key, 'color', [1, .90, .76], [1, .84, .80], [.80, .90, 1]);
  cues(wash, 'color', [1, .62, .36], [.98, .46, .52], [.32, .56, .95]);
  cues(edge, 'color', [1, .80, .62], [1, .72, .74], [.62, .78, 1]);
  cues(halo, 'color', [1, .74, .46], [1, .60, .60], [.56, .78, 1]);
  // Between two cues the front light goes down, so the turn happens in half light
  keys(key, 'intensity', [0, 4.2], [1, 4.2], [1.5, 1.6], [2, 4.2], [3, 4.2], [3.5, 1.6], [4, 4.2], [5, 4.2], [5.5, 1.6], [6, 4.2]);
  // Three small lamps at the front edge show which cue is on
  for (let i = 0; i < 3; i++) {
    const own = [[1, .70, .38], [1, .50, .54], [.48, .70, 1]][i], tint = lit => own.map(x => r5(lit ? x : x * .45)), lamp = mat('Cue lamp ' + (i + 1), 'glow', { color: tint(!i), emit: i ? 0 : 2.6 }), a = (i - 1) * .085, on = [0, 1, 2].map(j => i === j ? 2.6 : 0);
    const at = group('Cue ' + (i + 1), stage, [Math.sin(a) * .2695, .022, Math.cos(a) * .2695]);
    turned('Socket', [[0, 0], [.0082, 0], [.0082, .002, .001], [0, .002]], brass, at); turned('Lamp', [[0, 0], [.0060, 0], [.0060, .003, .002], [0, .0045]], lamp, at, [0, .002, 0]); cues(lamp, 'emit', ...on); cues(lamp, 'color', ...on.map(x => tint(x > 0)));
  }
  return apply(emptyScene('Product stage'), edits).scene;
}

/** One entry for the list of starter scenes: {id, name, about, make}. make() gives a new, checked scene. */
export const start_stage = { id: 'stage', name: 'Product stage', about: 'Three plinths take turns at the front, each with its own light. Change their places or put your own product on top.', make };
