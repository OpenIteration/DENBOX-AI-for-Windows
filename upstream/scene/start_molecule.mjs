// A starter scene: a ball and stick model of caffeine, C8H10N4O2, that turns on a brass stem.
// The places below are in ångström (1 Å = 0.1 nm). They follow usual measured bond lengths and angles of caffeine, laid flat, as the molecule really is.
import { apply, emptyScene, makeAsset } from './model.mjs';
import { finish, texture } from './looks.mjs';
import { encodePNG } from './codec.mjs';

const SCALE = .021, TAU = 2 * Math.PI, TURN = 12, START = 345;   // metres in the scene for one ångström; seconds for one turn; degrees at which the turn begins, where the two rings lie open to the camera
const ELEMENTS = { C: ['Carbon', .40], N: ['Nitrogen', .39], O: ['Oxygen', .38], H: ['Hydrogen', .27] };   // name, size of the ball in ångström
// name: [element, x, y]. Numbers follow the usual count around the two rings; C1M is the methyl carbon on N1.
const FLAT = {
  N1: ['N', -2.346, .641], C2: ['C', -2.375, -.759], N3: ['N', -1.163, -1.408], C4: ['C', 0, -.685], C5: ['C', 0, .685], C6: ['C', -1.193, 1.454],
  N7: ['N', 1.331, 1.051], C8: ['C', 2.031, -.096], N9: ['N', 1.264, -1.189], O2: ['O', -3.428, -1.375], O6: ['O', -1.265, 2.675],
  C1M: ['C', -3.648, 1.320], C3M: ['C', -1.136, -2.875], C7M: ['C', 1.872, 2.414],
};
// from, to, and 1 for a single or 2 for a double bond
const BONDS = [['N1', 'C2', 1], ['C2', 'N3', 1], ['N3', 'C4', 1], ['C4', 'C5', 2], ['C5', 'C6', 1], ['C6', 'N1', 1], ['C5', 'N7', 1], ['N7', 'C8', 1], ['C8', 'N9', 2], ['N9', 'C4', 1], ['C2', 'O2', 2], ['C6', 'O6', 2], ['N1', 'C1M', 1], ['N3', 'C3M', 1], ['N7', 'C7M', 1]];

// All 24 atoms and 25 bonds. A methyl group is a tripod: three hydrogens, 109.5 degrees from the bond that holds it.
function caffeine() {
  const atoms = Object.entries(FLAT).map(([name, [element, x, y]]) => ({ name, element, at: [x, y, 0] })), bonds = BONDS.map(b => [...b]);
  const hydrogen = (name, on, at) => { atoms.push({ name, element: 'H', at }); bonds.push([on, name, 1]); };
  const away = (from, to) => { const x = to[0] - from[0], y = to[1] - from[1], l = Math.hypot(x, y); return [x / l, y / l]; };
  const [, x8, y8] = FLAT.C8, middle = [(FLAT.N7[1] + FLAT.N9[1]) / 2, (FLAT.N7[2] + FLAT.N9[2]) / 2], out = away(middle, [x8, y8]);
  hydrogen('H8', 'C8', [x8 + out[0] * 1.08, y8 + out[1] * 1.08, 0]);
  for (const [carbon, holder, side] of [['C1M', 'N1', 1], ['C3M', 'N3', -1], ['C7M', 'N7', -1]]) {
    const [, x, y] = FLAT[carbon], u = away(FLAT[holder].slice(1), [x, y]), along = 1.09 * Math.cos(70.5 / 360 * TAU), wide = 1.09 * Math.sin(70.5 / 360 * TAU);
    for (let i = 0; i < 3; i++) { const a = i / 3 * TAU, flat = wide * side * Math.cos(a); hydrogen('H' + carbon[1] + 'abc'[i], carbon, [x + u[0] * along - u[1] * flat, y + u[1] * along + u[0] * flat, wide * Math.sin(a)]); }
  }
  return { atoms, bonds };
}

function molecule() {
  const edits = [], round = v => v.map(x => Math.round(x * 1e5) / 1e5 + 0); let next = 1;
  const set = (id, path, value) => edits.push({ op: 'set', id, path, value }), add = (letter, type, value) => { const id = letter + next++; edits.push({ op: 'add', type, id, value }); return id; };
  const mat = (look, change) => { const { map, ...m } = finish(look); return add('m', 'material', { ...m, ...change }); };
  const obj = (name, kind, source, mat = null, parent = null, t = [0, 0, 0], r = [0, 0, 0]) => add('o', 'object', { name, kind, source, mat, parent, transform: { t: round(t), r: round(r), s: [1, 1, 1] } });
  const group = (name, parent, t, r) => obj(name, 'group', {}, null, parent, t, r), ball = (name, radius, segs, ...rest) => obj(name, 'mesh', { shape: 'sphere', radius, segs }, ...rest);
  const rod = (name, radius, height, ...rest) => obj(name, 'mesh', { shape: 'cylinder', radius, height, top: radius, segs: 24 }, ...rest), turned = (name, profile, ...rest) => obj(name, 'mesh', { shape: 'lathe', profile, segs: 80 }, ...rest);
  set('anim', 'length', TURN); set('camera', 'eye', [.088, .352, .462]); set('camera', 'target', [-.002, .116, 0]); set('camera', 'fov', 31.5);

  // One finish for each element, in the colours that chemists use
  const paint = {
    C: mat('porcelain', { name: 'Carbon', color: [.25, .26, .285], rough: .24 }), N: mat('porcelain', { name: 'Nitrogen', color: [.16, .36, .74], rough: .18 }),
    O: mat('porcelain', { name: 'Oxygen', color: [.80, .17, .13], rough: .18 }), H: mat('porcelain', { name: 'Hydrogen', color: [.95, .94, .91], rough: .2 }),
  };
  const sticks = mat('aluminium', { name: 'Bonds', color: [.80, .80, .78], metal: .25, rough: .34 }), brass = mat('brass', { name: 'Brass', color: [.95, .70, .38], metal: .3, rough: .28 }), table = mat('linen', { name: 'Table', color: [.20, .36, .385] });
  const grain = texture('wood', 256, 7).rgba.slice(); for (let i = 0; i < grain.length; i += 4) grain[i] = grain[i + 1] = grain[i + 2] = 105 + .56 * (grain[i] * .21 + grain[i + 1] * .72 + grain[i + 2] * .07) & ~3;
  edits.push({ op: 'add', type: 'asset', id: 'wood.png', value: makeAsset('image/png', encodePNG(grain, 256, 256)) });
  const foot = mat('walnut', { name: 'Walnut foot', color: [.40, .275, .20], map: 'wood.png' });

  // The stand. Its stem ends behind the bond between the two rings, and the molecule turns there.
  const hub = [0, .150, 0], lean = [-34, 24, 0], base = [-.0145, 0, -.036], stand = group('Stand');
  // The table is round, so its far edge is a level line from every side; from the first view it stays out of the picture
  turned('Table', [[0, -.02], [2.38, -.02], [2.4, -.018], [2.4, -.002], [2.398, 0], [0, 0]], table);
  turned('Foot', [[0, 0], [.036, 0], [.0375, .0012], [.038, .003], [.038, .0085], [.0374, .0104], [.0358, .0116], [.0335, .012], [0, .012]], foot, stand, base);
  turned('Collar', [[0, .012], [.0068, .012], [.0072, .0125], [.0072, .0142], [.0066, .0150], [.0042, .0158], [.0036, .0172], [.0036, .0196], [.0030, .0204], [0, .0204]], brass, stand, base);
  const tilt = group('Tilt', null, hub, lean), model = group('Caffeine', tilt), atomsGroup = group('Atoms', model), bondsGroup = group('Bonds', model);
  // It rises straight and then bends into the axis of the turn, which it meets in a ball joint
  obj('Stem', 'curve', { points: [[base[0], .014, base[2]], [base[0], .062, base[2]], [-.0150, .1220, -.0350], [-.0032, .1447, -.0072]].map(round), radius: .0021, segs: 48, sides: 24 }, brass, stand);
  ball('Ball joint', .0046, 36, brass, tilt, [0, 0, -.0080]);
  // The clip turns with the molecule and holds the double bond between the two rings
  rod('Clip', .0056, .0022, brass, model, [0, 0, -.0024], [90, 0, 0]);

  const { atoms, bonds } = caffeine(), at = Object.fromEntries(atoms.map(a => [a.name, a.at.map(x => x * SCALE)]));
  for (const { name, element } of atoms) ball(ELEMENTS[element][0] + ' ' + name, ELEMENTS[element][1] * SCALE, element === 'H' ? 36 : 48, paint[element], atomsGroup, at[name]);
  for (const [a, b, order] of bonds) {
    const d = at[b].map((x, i) => x - at[a][i]), l = Math.hypot(...d), mid = at[a].map((x, i) => x + d[i] / 2), turn = [Math.asin(d[2] / l) * 360 / TAU, 0, Math.atan2(-d[0], d[1]) * 360 / TAU];
    if (order === 1) { rod('Bond ' + a + '–' + b, .095 * SCALE, l, sticks, bondsGroup, mid, turn); continue; }
    const pair = group('Double bond ' + a + '=' + b, bondsGroup, mid, turn); for (const side of [-1, 1]) rod(side < 0 ? 'First rod' : 'Second rod', .068 * SCALE, l, sticks, pair, [side * .135 * SCALE, 0, 0]);
  }
  // One full turn, at an even speed, so that it can repeat without a jump
  for (const [t, value] of [[0, START], [TURN, START + 360]]) edits.push({ op: 'keyframe', id: model, path: 'transform.r.2', t, value, ease: 'linear' });
  add('l', 'light', { name: 'Lamp', type: 'spot', pos: [-.40, 1.02, .46], dir: [.40, -.98, -.47], color: [1, .945, .87], intensity: 1.2, angle: 84, size: .03, shadow: false });
  add('l', 'light', { name: 'Window', type: 'sun', dir: [.34, -.85, -.38], color: [1, .95, .88], intensity: 2.1, size: .03 });
  add('l', 'light', { name: 'Cool edge', type: 'point', pos: [.24, .30, -.26], color: [.72, .86, 1], intensity: .05, size: .05, shadow: false });
  return apply(emptyScene('Caffeine molecule'), edits).scene;
}

/** An entry for the list of starts: {id, name, about, make}. */
export const start_molecule = { id: 'molecule', name: 'Caffeine molecule', about: 'What wakes you up in coffee, one ball for each atom. Carbon is black, nitrogen blue, oxygen red, hydrogen white. Two rods are a double bond.', make: molecule };
