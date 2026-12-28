// Starter scene: a table clock on a turning foot. From the front it tells the time, from the open back its wheels can be watched.
// The wheels really fit: each turn follows from the number of teeth. All of it is edits and small meshes made here, so all of it can be changed.
import { apply, emptyScene, makeAsset, packMesh } from './model.mjs';
import { encodePNG } from './codec.mjs';
import { finish, texture } from './looks.mjs';

const TAU = 2 * Math.PI, FLAT = [90, 0, 0];   // FLAT: a turned part whose axis points at the viewer
const r5 = x => { const y = Math.round(x * 1e5) / 1e5; return y === 0 ? 0 : y; }, tidy = p => p.map(r5);
const polar = (r, degrees) => [r * Math.cos(degrees * TAU / 360), r * Math.sin(degrees * TAU / 360)];

// ---- Shapes ----
// Corners of a profile made round. Each point is [distance from the axis, height, radius of the corner].
function soften(points, steps = 4) {
  return points.flatMap(([x, y, r = 0], i) => {
    const a = points[i - 1], b = points[i + 1]; if (!r || !a || !b) return [tidy([x, y])];
    const la = Math.hypot(a[0] - x, a[1] - y), lb = Math.hypot(b[0] - x, b[1] - y), c = Math.min(r, la / 2, lb / 2);
    const s = [x + (a[0] - x) / la * c, y + (a[1] - y) / la * c], e = [x + (b[0] - x) / lb * c, y + (b[1] - y) / lb * c];
    return Array.from({ length: steps + 1 }, (_, j) => { const t = j / steps, w = 1 - t; return tidy([w * w * s[0] + 2 * w * t * x + t * t * e[0], w * w * s[1] + 2 * w * t * y + t * t * e[1]]); });
  });
}
// Flat parts cut from sheet metal. An outline goes against the clock; z is its thickness, with the middle at 0. Every edge has a small bevel that catches the light. scale: how often a picture repeats in a metre.
function sheet(scale = 8) {
  const pos = [], nor = [], uv = [], idx = [];
  const put = (p, n) => { pos.push(...p); nor.push(...n); uv.push(r5(p[0] * scale + .5), r5(p[1] * scale + .5)); return pos.length / 3 - 1; };
  const quad = (a, b, c, d) => {
    const u = b.map((x, i) => x - a[i]), v = d.map((x, i) => x - a[i]), n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]], l = Math.hypot(...n) || 1, m = n.map(x => x / l), k = put(a, m);
    put(b, m); put(c, m); put(d, m); idx.push(k, k + 1, k + 2, k, k + 2, k + 3);
  };
  const wall = (line, low, high) => line.forEach((p, i) => { const q = line[(i + 1) % line.length]; quad([...p, low], [...q, low], [...q, high], [...p, high]); });
  const smaller = (line, by) => line.map((p, i) => { const a = line[(i + line.length - 1) % line.length], b = line[(i + 1) % line.length], x = b[1] - a[1], y = a[0] - b[0], l = Math.hypot(x, y) || 1; return [p[0] - x / l * by, p[1] - y / l * by]; });
  const s = {
    // A plate without a hole; its outline has no dents
    plate(line, z, at = 0, bevel = Math.min(z * .22, .0004)) {
      const e = bevel, top = smaller(line, e), h = z / 2; wall(line, at - h + e, at + h - e);
      for (const side of [1, -1]) {
        line.forEach((p, i) => { const j = (i + 1) % line.length, ring = [[...p, at + side * (h - e)], [...line[j], at + side * (h - e)], [...top[j], at + side * h], [...top[i], at + side * h]]; quad(...side > 0 ? ring : ring.reverse()); });
        const k = top.map(p => put([...p, at + side * h], [0, 0, side])); for (let i = 1; i < k.length - 1; i++) idx.push(k[0], ...side > 0 ? [k[i], k[i + 1]] : [k[i + 1], k[i]]);
      }
      return s;
    },
    // A ring: as many points inside as outside
    ring(out, inn, z, at = 0) {
      const h = z / 2; wall(out, at - h, at + h); wall([...inn].reverse(), at - h, at + h);
      out.forEach((p, i) => { const j = (i + 1) % out.length; quad([...p, at + h], [...out[j], at + h], [...inn[j], at + h], [...inn[i], at + h]); quad([...inn[i], at - h], [...inn[j], at - h], [...out[j], at - h], [...p, at - h]); });
      return s;
    },
    done: () => makeAsset('model/x-denbox-mesh', packMesh({ pos: Float32Array.from(pos), nor: Float32Array.from(nor), uv: Float32Array.from(uv), idx: Uint32Array.from(idx), groups: [{ start: 0, count: idx.length, mat: 0 }] })),
  };
  return s;
}
const circle = (r, n) => Array.from({ length: n }, (_, i) => polar(r, i / n * 360));
// A bar with round ends from a to b
const capsule = (a, b, ra, rb = ra) => { const way = Math.atan2(b[1] - a[1], b[0] - a[0]) * 360 / TAU, end = (c, r, from) => Array.from({ length: 13 }, (_, i) => { const p = polar(r, from + i * 15); return [c[0] + p[0], c[1] + p[1]]; }); return [...end(b, rb, way - 90), ...end(a, ra, way + 90)]; };
const TOOTH = .0009;   // pitch radius for each half tooth: wheels fit when they share it
const reach = teeth => teeth * TOOTH / 2;
function gear(teeth, z, spokes) {
  const r = reach(teeth), shape = [[-.34, -1.15], [-.25, 0], [-.11, .85], [.11, .85], [.25, 0], [.34, -1.15]];
  const out = Array.from({ length: teeth }, (_, i) => shape.map(([a, h]) => polar(r + h * TOOTH, (i + a) / teeth * 360))).flat(), rim = r - TOOTH * 1.15 - (spokes ? .0022 : r * .55);
  const s = sheet().ring(out, out.map((_, i) => { const p = out[i]; return polar(rim, Math.atan2(p[1], p[0]) * 360 / TAU); }), z);
  if (spokes) { const hub = r * .17; s.ring(circle(hub + .0012, 32), circle(.0011, 32), z * 1.3); for (let i = 0; i < spokes; i++) s.plate(capsule(polar(hub + .0004, i / spokes * 360), polar(rim + .0004, i / spokes * 360), .0013, .0010), z * .8); }
  return s.done();
}
// The escape wheel: slanting teeth like a saw
function saw(teeth, r, z) {
  const out = Array.from({ length: teeth }, (_, i) => [[0, r], [.16, r * .985], [.62, r * .80], [.9, r * .79]].map(([a, d]) => polar(d, (i + a) / teeth * 360))).flat(), s = sheet().ring(out, out.map(p => polar(r * .66, Math.atan2(p[1], p[0]) * 360 / TAU)), z);
  s.ring(circle(r * .2, 24), circle(.0009, 24), z); for (let i = 0; i < 4; i++) s.plate(capsule(polar(r * .16, i * 90), polar(r * .69, i * 90), .0008), z * .8); return s.done();
}
function balanceWheel(r) {
  const s = sheet().ring(circle(r, 72), circle(r - .0024, 72), .0026).ring(circle(.0030, 24), circle(.0008, 24), .0030).plate(capsule([-r + .0016, 0], [r - .0016, 0], .0011), .0016);
  for (let i = 0; i < 12; i++) if (i % 6) { const c = polar(r + .0006, i * 30); s.plate(circle(.0011, 10).map(p => [p[0] + c[0], p[1] + c[1]]), .0022); } return s.done();
}
// A flat spiral as Bezier pieces of an eighth turn
function spiral(from, to, turns) {
  const n = turns * 8, at = i => { const a = i / n * turns * TAU, r = from + (to - from) * i / n, d = (to - from) / (turns * TAU); return { p: [r * Math.cos(a), r * Math.sin(a)], v: [d * Math.cos(a) - r * Math.sin(a), d * Math.sin(a) + r * Math.cos(a)] }; }, f = TAU / 24, out = [[...at(0).p, 0]];
  for (let i = 0; i < n; i++) { const a = at(i), b = at(i + 1); out.push([a.p[0] + a.v[0] * f, a.p[1] + a.v[1] * f, 0], [b.p[0] - b.v[0] * f, b.p[1] - b.v[1] * f, 0], [...b.p, 0]); } return out;
}
// A turned part cut from one board: the grain runs straight across it. The profile is smooth and starts and ends at the axis.
function board(profile, segs, scale) {
  const pos = [], nor = [], uv = [], idx = [], n = profile.length, w = segs + 1;
  profile.forEach(([r, y], i) => {
    const a = profile[Math.max(0, i - 1)], b = profile[Math.min(n - 1, i + 1)], l = Math.hypot(b[0] - a[0], b[1] - a[1]), out = (b[1] - a[1]) / l, up = (a[0] - b[0]) / l;
    for (let j = 0; j < w; j++) { const [x, z] = polar(1, -j / segs * 360), k = i * w + j; pos.push(x * r, y, z * r); nor.push(x * out, up, z * out); uv.push(r5((x * r + y * .3) * scale), r5((z * r - y) * scale)); if (i < n - 1 && j < segs) { if (r > 0) idx.push(k, k + 1, k + w + 1); if (profile[i + 1][0] > 0) idx.push(k, k + w + 1, k + w); } }
  });
  return makeAsset('model/x-denbox-mesh', packMesh({ pos: Float32Array.from(pos), nor: Float32Array.from(nor), uv: Float32Array.from(uv), idx: Uint32Array.from(idx), groups: [{ start: 0, count: idx.length, mat: 0 }] }));
}
// Polishing marks as on a good movement: round spots in rows, each lying over the one before. One spot fills the picture and repeats.
let polish = null;
function spots(n = 128) {
  if (polish) return polish; const rgba = new Uint8Array(n * n * 4).fill(255);
  for (let i = 0; i < n * n; i++) {
    const x = (i % n + .5) / n, y = (Math.floor(i / n) + .5) / n; let v = .8;
    look: for (let b = 1; b > -2; b--) for (let a = 1; a > -2; a--) { const dx = x - a - .5, dy = y - b - .5, d = Math.hypot(dx, dy); if (d < .74) { v = .86 + .10 * Math.min(1, d * 5) * Math.cos(2 * Math.atan2(dy, dx) + 1.2) + .03 * Math.sin(d * 75) - (d > .70 ? .08 : 0); break look; } }
    rgba.fill(Math.round(v * 255), i * 4, i * 4 + 3);
  }
  return polish = makeAsset('image/png', encodePNG(rgba, n, n));
}
let grain = null;   // wood in grey, tinted by its material; painted once
function wood() { if (!grain) { const { rgba, w, h } = texture('wood', 256, 7); for (let i = 0; i < rgba.length; i += 4) rgba[i] = rgba[i + 1] = rgba[i + 2] = Math.round(110 + .56 * (rgba[i] * .2126 + rgba[i + 1] * .7152 + rgba[i + 2] * .0722)); grain = makeAsset('image/png', encodePNG(rgba, w, h)); } return grain; }

// ---- The scene ----
function clock() {
  const edits = [['anim', 'length', 6], ['camera', 'eye', [.05, .215, .70]], ['camera', 'target', [.014, .098, 0]], ['camera', 'fov', 23], ['look', 'backdrop', [.76, .60, .50]], ['look', 'exposure', .95], ['look', 'grain', .3]].map(([id, path, value]) => ({ op: 'set', id, path, value })); let next = 1;
  const add = (letter, type, value) => { const id = letter + next++; edits.push({ op: 'add', type, id, value }); return id; };
  const mat = (look, change = {}) => { const { map, ...m } = finish(look); return add('m', 'material', { ...m, ...change }); }, asset = (id, value) => { edits.push({ op: 'add', type: 'asset', id, value }); return id; };
  const obj = (name, kind, source, material, parent = null, t = [0, 0, 0], r = [0, 0, 0], s = [1, 1, 1]) => add('o', 'object', { name, kind, parent, source, mat: material, transform: { t: tidy(t), r: tidy(r), s } });
  const group = (name, parent, t, r) => obj(name, 'group', {}, null, parent, t, r), mesh = (name, key, ...rest) => obj(name, 'mesh', { shape: 'asset', asset: key, mats: [] }, ...rest);
  const turned = (name, profile, segs, ...rest) => obj(name, 'mesh', { shape: 'lathe', profile: soften(profile), segs }, ...rest), hoop = (name, profile, segs, ...rest) => obj(name, 'mesh', { shape: 'lathe', closed: true, profile: soften(profile), segs }, ...rest);
  const rod = (name, radius, height, segs, ...rest) => obj(name, 'mesh', { shape: 'cylinder', radius, height, segs }, ...rest), ball = (name, radius, ...rest) => obj(name, 'mesh', { shape: 'sphere', radius, segs: 16 }, ...rest);
  const torus = (radius, thick, n = 10) => Array.from({ length: n }, (_, i) => { const p = polar(thick, i / n * 360); return tidy([radius + p[0], p[1]]); });
  const keys = (id, path, list) => { for (const [t, value, ease = 'linear'] of list) edits.push({ op: 'keyframe', id, path, t, value, ease }); };

  const table = mat('ivory', { name: 'Table', color: [.80, .755, .69], rough: .5 }), walnut = mat('walnut', { map: asset('wood.png', wood()) });
  const green = mat('lacquer', { name: 'Case green', color: [.09, .24, .20], rough: .16 }), brass = mat('brass', { color: [.95, .775, .53], brush: .4 }), copper = mat('copper', { name: 'Copper', rough: .26 }), dial = mat('ivory', { name: 'Dial', color: [.85, .825, .77], rough: .5 }), track = mat('porcelain', { name: 'Hour track', color: [.915, .90, .865], rough: .35 });
  const dark = mat('graphite', { name: 'Hands and marks', color: [.055, .07, .085], metal: 0, rough: .35 }), coral = mat('lacquer', { name: 'Coral', color: [.86, .32, .22], rough: .3 }), plate = mat('aluminium', { name: 'Back plate', color: [.49, .525, .55], rough: .4, map: asset('spots.png', spots()) }), steel = mat('steel', { name: 'Steel', rough: .28 }), nickel = mat('steel', { name: 'Nickel bridges', color: [.80, .785, .755], rough: .3 }), blue = mat('steel', { name: 'Blue steel', color: [.20, .33, .66], rough: .24 }), ruby = mat('lacquer', { name: 'Ruby', color: [.74, .05, .13], rough: .06 });
  const glass = mat('glass', { name: 'Clock glass', alpha: .02, double: false });

  // A round table and nothing behind it: a wall would take most of the shadow picture and leave the hands without a shadow
  turned('Table', [[0, -.022], [.560, -.022, .004], [.575, -.010, .012], [.572, 0, .006], [0, 0]], 160, table, null, [0, 0, -.02]);
  mesh('Foot', asset('foot.mesh', board(soften([[0, 0], [.058, 0, .002], [.060, .010, .005], [.052, .0165, .004], [.030, .019, .003], [0, .019]], 5), 72, 7)), walnut);

  // On the table: what a clockmaker left there
  const tools = group('Tools', null, [0, 0, 0]);

  // Everything on the foot turns together, so that the open back comes round to the viewer
  const turn = group('Clock', null, [0, .019, 0], [0, -24, 0]); keys(turn, 'transform.r.1', [[0, -24], [1.2, -24, 'ease-in-out'], [2.7, 160], [4.6, 160, 'ease-in-out'], [6, 336]]);
  turned('Neck', [[0, 0], [.021, 0, .001], [.021, .003, .001], [.0095, .0065, .004], [.0075, .015, .003], [.013, .0235, .004], [.016, .030, .001], [0, .030]], 40, brass, turn);
  const body = group('Body', turn, [0, .100, 0]);
  const shell = group('Case', body);
  hoop('Drum', [[.0690, 0], [.0690, -.0235, .001], [.0740, -.0235, .003], [.0768, 0, .03], [.0740, .0235, .003], [.0690, .0235, .001]], 96, green, shell, [0, 0, 0], FLAT);
  hoop('Front rim', torus(.0716, .0030), 96, brass, shell, [0, 0, .0235], FLAT); hoop('Back rim', torus(.0716, .0026), 96, brass, shell, [0, 0, -.0235], FLAT);
  turned('Glass', [[0, .0225], [.0690, .0225], [.0690, .0231], [0, .0231]], 96, glass, shell, [0, 0, 0], FLAT);
  turned('Handle knob', [[0, 0], [.0062, 0, .001], [.0062, .003, .001], [.0040, .005, .001], [.0046, .0105, .002], [0, .012]], 24, brass, shell, [0, .0755, 0]);
  hoop('Handle ring', torus(.0105, .0014), 48, brass, shell, [0, .0935, 0], [90, 0, 0]);

  // ---- Front: the dial and the hands. One hour goes by in six seconds ----
  const face = group('Dial', body);
  turned('Dial plate', [[0, .0120], [.0690, .0120], [.0690, .0140], [0, .0140]], 96, dial, face, [0, 0, 0], FLAT);
  hoop('Hour track', [[.0480, .0145], [.0480, .0138], [.0650, .0138], [.0650, .0148, .0004], [.0480, .0148, .0004]], 80, track, face, [0, 0, 0], FLAT);
  const dots = sheet(); for (let i = 0; i < 60; i++) if (i % 5) dots.plate([[.0609, -.0003], [.0631, -.0003], [.0631, .0003], [.0609, .0003]].map(([x, y]) => polar(Math.hypot(x, y), i * 6 + Math.atan2(y, x) * 360 / TAU)), .0005); mesh('Minute marks', asset('minute-marks.mesh', dots.done()), dark, face, [0, 0, .0150]);
  const bar = asset('hour-mark.mesh', sheet().plate(capsule([0, -.0046], [0, .0046], .0009), .0012).done()), marks = group('Hour marks', face);
  for (let h = 1; h <= 12; h++) { const p = polar(.0562, 90 - h * 30), at = z => [p[0], p[1], z]; if (h === 12) { mesh('12 left', bar, copper, marks, [-.0018, p[1], .0154]); mesh('12 right', bar, copper, marks, [.0018, p[1], .0154]); } else mesh(String(h), bar, h % 3 ? dark : copper, marks, at(.0154), [0, 0, -h * 30]); }
  // The hands turn about the middle of the dial. The hour hand goes back one hour while only the back can be seen, so the loop has no jump.
  const minute = 54, hour = 10.15 * 30, back = 3.6, after = back + 1 / 30, hourHand = group('Hour hand', body, [0, 0, .0166], [0, 0, -hour]), minuteHand = group('Minute hand', body, [0, 0, .0184], [0, 0, -minute]);
  mesh('Hour blade', asset('hour-hand.mesh', sheet().plate(capsule([0, -.009], [0, .036], .0023, .0013), .0010).done()), dark, hourHand); mesh('Minute blade', asset('minute-hand.mesh', sheet().plate(capsule([0, -.012], [0, .0555], .0017, .0007), .0009).done()), dark, minuteHand);
  turned('Hand cap', [[0, 0], [.0042, 0], [.0042, .0052, .0008], [0, .0058]], 40, coral, body, [0, 0, .0148], FLAT);
  keys(minuteHand, 'transform.r.2', [[0, -minute], [6, -minute - 360]]); keys(hourHand, 'transform.r.2', [[0, -hour], [back, r5(-hour - 30 * back / 6), 'step'], [after, r5(-hour + 30 * (1 - after / 6))], [6, -hour]]);

  // ---- Back: the movement. Places are seen from the front, z goes towards the back ----
  const works = group('Movement', body), jewel = (name, p, z, r = .0014) => { turned(name + ' setting', [[0, 0], [r + .0011, 0], [r + .0011, .0007, .0003], [0, .0007]], 20, brass, works, [...p, z], [-90, 0, 0]); ball(name + ' jewel', r, ruby, works, [...p, z - .0007], [0, 0, 0], [1, 1, .45]); };
  const screw = (name, p, z) => { mesh(name, screwKey, blue, works, [...p, z], [0, 0, 20 + next * 37 % 180]); }, half = Array.from({ length: 15 }, (_, i) => polar(.0023, 10 + i * 160 / 14)); const screwKey = asset('screw.mesh', sheet().plate(circle(.0022, 24), .0004, .0003).plate(half, .0011, -.0002).plate(half.map(([x, y]) => [-x, -y]), .0011, -.0002).done());
  mesh('Back plate', asset('back-plate.mesh', sheet(180).plate(circle(.0688, 96), .0068).done()), plate, works, [0, 0, .0084]);
  const middle = [0, 0], barrel = polar(reach(60) + reach(40), 236), third = polar(reach(60) + reach(30), 128), escape = polar(reach(45) + reach(30), 8).map((x, i) => x + third[i]), balance = [.0390, -.0090];
  // Which way a wheel must stand at the start so that its teeth meet the gaps of the wheel that drives it
  const fit = (from, a, start, to, b) => { const way = Math.atan2(to[1] - from[1], to[0] - from[0]) * 360 / TAU, part = (way - start) * a / 360; return r5(way + 180 - (.5 - (part - Math.floor(part))) * 360 / b); };
  const spin = (id, from, by) => keys(id, 'transform.r.2', [[0, r5(from)], [6, r5(from + by)]]), wheelKey = (teeth, z, spokes) => asset(`gear-${teeth}.mesh`, gear(teeth, z, spokes));
  const big = wheelKey(60, .0022, 5), pinion = wheelKey(30, .0040, 0), small = wheelKey(45, .0020, 5), ring = wheelKey(40, .0026, 0);

  const centre = group('Centre wheel', works, [...middle, .0010]); mesh('60 teeth', big, brass, centre); rod('Centre axle', .0014, .0175, 20, steel, centre, [0, 0, -.0045], FLAT); spin(centre, 0, -360);
  const a = fit(middle, 60, 0, barrel, 40), spring = group('Spring barrel', works, [...barrel, .0010], [0, 0, a]); mesh('40 teeth', ring, brass, spring); spin(spring, a, 540);
  turned('Barrel drum', [[0, -.003], [.0132, -.003], [.0132, .0075, .0008], [.0118, .0080, .0004], [.0112, .0072, .0004], [0, .0072]], 40, copper, spring, [0, 0, 0], [-90, 0, 0]); for (let i = 0; i < 4; i++) mesh('Barrel screw ' + (i + 1), screwKey, blue, spring, [...polar(.0078, 45 + i * 90), -.0076]);
  const key = group('Winding key', spring); rod('Key stem', .0017, .028, 20, steel, key, [0, 0, -.018], FLAT); for (const [name, x] of [['left', -1], ['right', 1]]) hoop('Key wing ' + name, torus(.0050, .0011), 36, steel, key, [x * .0058, 0, -.0345], FLAT);
  const b = fit(middle, 60, 0, third, 30), second = group('Third wheel', works, [...third, 0], [0, 0, b]); mesh('30 teeth', pinion, steel, second, [0, 0, .0010]); mesh('45 teeth', small, brass, second, [0, 0, -.0055]); rod('Third axle', .0012, .021, 16, steel, second, [0, 0, -.0055], FLAT); spin(second, b, 720);
  const c = fit(third, 45, b, escape, 30), last = group('Escape wheel', works, [...escape, 0], [0, 0, c]); mesh('30 teeth', pinion, steel, last, [0, 0, -.0055]); mesh('Saw teeth', asset('escape-wheel.mesh', saw(15, .0150, .0014)), copper, last, [0, 0, -.0108]); rod('Escape axle', .0010, .018, 16, steel, last, [0, 0, -.007], FLAT); spin(last, c, -1080);

  const lean = group('Leaning wheel', tools, [0, 0, 0], [0, 40, 0]); mesh('Spare wheel', small, brass, lean, [0, .0128, .0595], [-57, 0, 0]);
  const dish = group('Dish', tools, [.118, 0, .050]); turned('Saucer', [[0, 0], [.013, 0, .001], [.015, .002, .001], [.0250, .0072, .0006], [.0243, .0082, .0006], [.0140, .0034, .002], [0, .0030]], 64, track, dish);
  for (let i = 0; i < 3; i++) { const way = 25 + i * 120, p = polar(.0068, way), q = polar(.0033, way + 90), one = group('Loose screw ' + (i + 1), dish, [p[0] + q[0], .0051, p[1] + q[1]], [0, -way - 90, 0]); turned('Screw', [[0, -.0065], [.0009, -.0065, .0002], [.0009, 0], [.0021, 0, .0002], [.0021, .0012, .0002], [0, .0012]], 20, blue, one, [0, 0, 0], [0, 0, -101]); }
  ball('Loose ruby', .0020, ruby, dish, [0, .0050, 0]);
  const driver = group('Screwdriver', tools, [-.122, .0052, .066], [0, -16, 0]); turned('Handle', [[0, 0], [.0044, 0, .001], [.0052, .008, .003], [.0040, .020, .004], [.0046, .034, .003], [.0030, .038, .001], [0, .038]], 24, coral, driver, [0, 0, 0], [0, 0, -90]); turned('Blade', [[0, .036], [.0032, .036, .0004], [.0032, .042, .0008], [.0012, .043, .0004], [.0012, .078, .0006], [0, .079]], 16, steel, driver, [0, 0, 0], [0, 0, -90]);

  // The balance swings once a second just behind the lever, which rocks with it
  const swing = (id, middleOf, by) => keys(id, 'transform.r.2', Array.from({ length: 13 }, (_, i) => [i / 2, r5(middleOf + (i % 2 ? by : -by)), 'ease-in-out']));
  const wheel = group('Balance', works, [...balance, -.0140], [0, 0, -80]); mesh('Balance wheel', asset('balance.mesh', balanceWheel(.0205)), brass, wheel); obj('Hairspring', 'curve', { points: spiral(.0026, .0135, 5).map(tidy), radius: .00028, segs: 4, sides: 6 }, blue, wheel, [0, 0, -.0028]); rod('Balance axle', .0009, .0155, 16, steel, wheel, [0, 0, .00125], FLAT); swing(wheel, 0, 80);
  const span = [balance[0] - escape[0], balance[1] - escape[1]], along = Math.atan2(span[1], span[0]) * 360 / TAU, lever = group('Lever', works, [escape[0] + span[0] * .46, escape[1] + span[1] * .46, -.0108], [0, 0, r5(along - 5)]);
  mesh('Lever arm', asset('lever.mesh', sheet().plate(capsule([-.004, 0], [.0232, 0], .0016, .0009), .0012).plate(capsule([-.004, 0], [-.0095, .0075], .0014, .0009), .0012).plate(capsule([-.004, 0], [-.0095, -.0075], .0014, .0009), .0012).done()), steel, lever); for (const y of [1, -1]) ball(y > 0 ? 'Upper pallet' : 'Lower pallet', .0013, ruby, lever, [-.0096, y * .0076, 0], [0, 0, 0], [1.3, .8, 1]); swing(lever, along, -5);

  // Bridges hold the free ends of the axles
  const bridge = (name, from, to, wide, z, eyes = []) => { const m = [(from[0] + to[0]) / 2, (from[1] + to[1]) / 2], off = p => [p[0] - m[0], p[1] - m[1]]; mesh(name, asset(name.toLowerCase().replace(/ /g, '-') + '.mesh', [from, to, ...eyes].reduce((s, p) => s.plate(circle(wide * 1.5, 36).map(([x, y]) => [x + off(p)[0], y + off(p)[1]]), .0028, 0, .0006), sheet().plate(capsule(off(from), off(to), wide), .0024, 0, .0006)).done()), nickel, works, [...m, z]); };
  const post = (name, p, z) => { rod(name + ' post', .0030, .0050 - z, 28, brass, works, [...p, (z + .0050) / 2], FLAT); screw(name + ' screw', p, z - .0016); }, rim = degrees => polar(.0610, degrees);
  // The long bridge runs over the axles of the third wheel and the escape wheel, from edge to edge
  const ends = [-1, 1].map(side => { const [x, y] = polar(1, 8), m = third[0] * x + third[1] * y, s = -m + side * Math.sqrt(m * m + .061 ** 2 - third[0] ** 2 - third[1] ** 2); return [third[0] + x * s, third[1] + y * s]; });
  bridge('Train bridge', ends[0], ends[1], .0030, -.0165, [third, escape]); post('Train left', ends[0], -.0165); post('Train right', ends[1], -.0165); jewel('Third', third, -.0177); jewel('Escape', escape, -.0177);
  bridge('Balance bridge', rim(-13 - 22), balance, .0030, -.0195); post('Balance', rim(-35), -.0195); jewel('Balance', balance, -.0207, .0016);
  bridge('Centre bridge', middle, rim(-78), .0032, -.0125); post('Centre', rim(-78), -.0125); jewel('Centre', middle, -.0137, .0018);

  edits.push({ op: 'add', type: 'light', id: 'l' + next++, value: { name: 'Window light', type: 'sun', dir: [.55, -.62, -.56], color: [1, .955, .89], intensity: 2, size: .06 } });
  edits.push({ op: 'add', type: 'light', id: 'l' + next++, value: { name: 'Bench lamp', type: 'point', pos: [-.16, .26, .50], color: [1, .93, .84], intensity: .24, size: .03, shadow: false } });   // reaches into the open back
  return apply(emptyScene('Table clock'), edits).scene;
}

export const start_clock = { id: 'clock', name: 'Table clock', about: 'An hour goes by in six seconds. The clock turns to show its open back, where every wheel fits the next.', make: clock };
