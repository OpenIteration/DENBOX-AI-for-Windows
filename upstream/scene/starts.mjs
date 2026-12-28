// Starter scenes: small original still lifes to open, take apart and change. Each one is made only of edits, so all of it can be edited, and each shows another way to build.
// They are pure data. The same start always gives the same scene. The pictures they need are painted here from a seed.
import { apply, emptyScene, lamp, makeAsset, packMesh, packPoints } from './model.mjs';
import { finish, texture } from './looks.mjs';
import { rng, clamp, mix } from './math.mjs';

// ---- Helpers ----
const TAU = 2 * Math.PI, r5 = x => { const y = Math.round(x * 1e5) / 1e5; return y === 0 ? 0 : y; }, tidy = p => p.map(r5);
// Collects edits and counts ids, so that a scene reads as a list of things.
function kit(name, { eye, target, fov = 30, length = 3 }) {
  const edits = [{ op: 'set', id: 'anim', path: 'length', value: length }, { op: 'set', id: 'camera', path: 'eye', value: eye }, { op: 'set', id: 'camera', path: 'target', value: target }, { op: 'set', id: 'camera', path: 'fov', value: fov }], stored = new Set(); let next = 1;
  const add = (letter, type, value) => { const id = letter + next++; edits.push({ op: 'add', type, id, value }); return id; };
  const k = {
    // A finish of looks.mjs under its own name. Its pattern comes along only where picture() stored it.
    mat(id, change = {}) { const { map, ...m } = finish(id); if (id === 'brass') m.color = [.95, .775, .53]; return add('m', 'material', { ...m, ...change }); },
    picture(pattern) { const key = pattern + '.png'; if (!stored.has(key)) { stored.add(key); edits.push({ op: 'add', type: 'asset', id: key, value: pattern === 'plaster' ? plaster() : picture(pattern) }); } return key; },
    // A printed page: pages[name] draws it. Letters and lines are strokes, so no font is needed.
    print(name, w, h, draw) { const key = name + '.png'; edits.push({ op: 'add', type: 'asset', id: key, value: printed(name, w, h, draw) }); return key; },
    points(id, cloud) { edits.push({ op: 'add', type: 'asset', id, value: makeAsset('model/x-denbox-points', packPoints(cloud)) }); return id; },
    obj: (name, kind, source, mat = null, parent = null, t = [0, 0, 0], r = [0, 0, 0], s = [1, 1, 1]) => add('o', 'object', { name, kind, parent, source, mat, transform: { t: tidy(t), r, s } }),
    group: (name, parent = null, t, r, s) => k.obj(name, 'group', {}, null, parent, t, r, s),
    box: (name, [w, h, d], ...rest) => k.obj(name, 'mesh', { shape: 'box', w, h, d }, ...rest),
    // A box with round edges, which catch the light as real ones do. Its pattern has the same size on every side: scale is how far it goes before it repeats.
    soft(name, [w, h, d], r, scale, ...rest) { const key = ['box', w, h, d, r, scale].join('-') + '.mesh'; if (!stored.has(key)) { stored.add(key); edits.push({ op: 'add', type: 'asset', id: key, value: makeAsset('model/x-denbox-mesh', packMesh(softBox(w, h, d, r, scale))) }); } return k.obj(name, 'mesh', { shape: 'asset', asset: key, mats: [] }, ...rest); },
    plane: (name, [w, d], ...rest) => k.obj(name, 'mesh', { shape: 'plane', w, d }, ...rest),
    rod: (name, [radius, height, top = radius, segs = 48], ...rest) => k.obj(name, 'mesh', { shape: 'cylinder', radius, height, top, segs }, ...rest),
    ball: (name, radius, ...rest) => k.obj(name, 'mesh', { shape: 'sphere', radius, segs: 64 }, ...rest), coarse: (name, radius, segs, ...rest) => k.obj(name, 'mesh', { shape: 'sphere', radius, segs }, ...rest),   // coarse: for cutting, where every triangle costs time
    // A table turned to the camera, from under it to just beyond the top of the picture. A larger one would cost thin shadows, whose precision depends on the size of the scene.
    ground(mat) { const x = target[0] - eye[0], z = target[2] - eye[2], l = Math.hypot(x, z), down = Math.atan2(eye[1] - target[1], l) - fov * TAU / 720, far = r5(clamp(eye[1] / Math.tan(Math.max(.05, down)) * 1.1, 1.2, 7)); return k.plane('Table', [r5(far * 1.6), far], mat, null, [eye[0] + x / l * far / 2, 0, eye[2] + z / l * far / 2], [0, r5(Math.atan2(-x, -z) * 360 / TAU), 0]); },
    turned: (name, profile, ...rest) => k.obj(name, 'mesh', { shape: 'lathe', profile: soften(profile), segs: 96 }, ...rest),
    ring: (name, radius, thick, ...rest) => k.obj(name, 'mesh', { shape: 'lathe', closed: true, segs: 128, profile: Array.from({ length: 14 }, (_, i) => tidy([radius + thick * Math.cos(i / 14 * TAU), thick * Math.sin(i / 14 * TAU)])) }, ...rest),
    wire: (name, points, radius, ...rest) => k.obj(name, 'curve', { points: points.map(tidy), radius, segs: 24, sides: 12 }, ...rest),
    cut(how, a, b, name) { const id = 'o' + next++; edits.push({ op: 'csg', how, a, b, name, id }); return id; },
    light: (name, value) => add('l', 'light', { name, ...value }),
    keys(id, path, ...list) { for (const [t, value, ease = 'ease-in-out'] of list) edits.push({ op: 'keyframe', id, path, t, value, ease }); },
    link: (object, artifact) => edits.push({ op: 'link', object, artifact }),
    // Boards side by side. Each board carries the grain once, so it stays sharp near the camera.
    boards(mat, [w, d], n = 6, y = 0) { const g = k.group('Table'), each = d / n; for (let i = 0; i < n; i++) k.soft('Board ' + (i + 1), [w, .018, each - .0006], .0011, 0, mat, g, [i % 2 ? .021 : -.013, y - .009, (i + .5) * each - d / 2], [0, i % 2 ? 180 : 0, 0]); return g; },
    // A twig with leaves on both sides. Each leaf is one Bezier patch, folded along its middle.
    twig(name, path, size, leafMat, stemMat, parent, t, r, n = 9) {
      const g = k.group(name, parent, t, r); k.wire('Twig', through(path), .0011, stemMat, g);
      for (let i = 0; i < n; i++) { const u = .16 + .84 * i / (n - 1), at = u * (path.length - 1), j = Math.min(path.length - 2, Math.floor(at)), a = path[j], b = path[j + 1], p = a.map((x, q) => x + (b[q] - x) * (at - j)), way = Math.atan2(b[0] - a[0], b[2] - a[2]) * 360 / TAU, side = i % 2 ? 1 : -1, l = size * (1 - .42 * u) * (1 + .1 * Math.sin(i * 5));
        k.obj('Leaf ' + (i + 1), 'patch', { patches: [leaf(l, l * .24)], tolerance: .0002, budget: 400 }, leafMat, g, p, [-9 - 7 * Math.sin(i * 2.3), r5(way + (i === n - 1 ? 4 : side * (50 - 12 * u))), side * (8 + 6 * Math.cos(i * 1.7))].map(r5)); }
      return g;
    },
    done: () => apply(emptyScene(name), edits).scene,
  };
  return k;
}
// Corners of a profile made round. Each point is [distance from the middle, height, radius of the corner].
function soften(points, steps = 5) {
  return points.flatMap(([x, y, r = 0], i) => {
    const a = points[i - 1], b = points[i + 1]; if (!r || !a || !b) return [tidy([x, y])];
    const la = Math.hypot(a[0] - x, a[1] - y), lb = Math.hypot(b[0] - x, b[1] - y), c = Math.min(r, la / 2, lb / 2), s = [x + (a[0] - x) / la * c, y + (a[1] - y) / la * c], e = [x + (b[0] - x) / lb * c, y + (b[1] - y) / lb * c];
    return Array.from({ length: steps + 1 }, (_, j) => { const t = j / steps, w = 1 - t; return tidy([w * w * s[0] + 2 * w * t * x + t * t * e[0], w * w * s[1] + 2 * w * t * y + t * t * e[1]]); });
  });
}
// Every side is a net of squares whose outer rows are bent around the edge.
function softBox(w, h, d, r, scale, steps = 3) {
  const half = [w / 2, h / 2, d / 2], pos = [], nor = [], uv = [], idx = [], long = w >= d ? 0 : 2, big = scale || Math.max(w, d), other = scale || Math.min(w, d);
  for (const [a, b, c] of [[2, 1, 0], [0, 2, 1], [0, 1, 2]]) for (const side of [1, -1]) {
    const line = m => { const bend = Array.from({ length: steps + 1 }, (_, i) => Math.tan(i / steps * TAU / 8)); return [...bend.map(t => [-(half[m] - r), -t]).reverse(), ...bend.map(t => [half[m] - r, t])]; }, U = line(a), V = line(b), k = pos.length / 3, turn = ((a + 1) % 3 === b ? 1 : -1) * side;
    for (const [v, tv] of V) for (const [u, tu] of U) {
      const n = [0, 0, 0]; n[a] = tu; n[b] = tv; n[c] = side; const l = Math.hypot(...n), p = [0, 0, 0]; p[a] = u; p[b] = v; p[c] = side * (half[c] - r); const q = p.map((x, i) => x + n[i] / l * r); pos.push(...q); nor.push(...n.map(x => x / l));
      const along = c === long ? a === 1 ? b : a : long, across = [0, 1, 2].find(i => i !== c && i !== along); uv.push(r5(q[along] / big + .5), r5((q[across] + (c === 1 ? 0 : c * .013)) / other + .5));
    }
    const n = U.length; for (let j = 0; j < V.length - 1; j++) for (let i = 0; i < n - 1; i++) { const x = k + j * n + i, y = x + n; idx.push(...turn > 0 ? [x, x + 1, y + 1, x, y + 1, y] : [x, y + 1, x + 1, x, y, y + 1]); }
  }
  return { pos: Float32Array.from(pos), nor: Float32Array.from(nor), uv: Float32Array.from(uv), idx: Uint32Array.from(idx), groups: [{ start: 0, count: idx.length, mat: 0 }] };
}
const leaf = (l, w) => [[0, .06, 0], [.30, 1.15, .10], [.72, .95, .13], [1, .03, .02]].flatMap(([z, wide, up]) => [-1, -.33, .33, 1].map(x => tidy([x * wide * w, up * l + Math.abs(x) * wide * w * .30, z * l])));
const straight = (a, b) => [0, 1, 2, 3].map(i => a.map((x, k) => x + (b[k] - x) * i / 3));
// A smooth rod through points: each handle follows the line between its neighbours.
function through(list) {
  const way = i => { const a = list[Math.max(0, i - 1)], b = list[Math.min(list.length - 1, i + 1)], f = i && i < list.length - 1 ? 6 : 3; return a.map((x, k) => (b[k] - x) / f); }, out = [list[0]];
  for (let i = 1; i < list.length; i++) { const a = way(i - 1), b = way(i); out.push(list[i - 1].map((x, k) => x + a[k]), list[i].map((x, k) => x - b[k]), list[i]); } return out;
}
// A round arch with straight legs, lying flat: legs from z = foot, top at z = -radius
function arch(r, foot) { const h = r * .5523; return [...straight([-r, 0, foot], [-r, 0, 0]), [-r, 0, -h], [-h, 0, -r], [0, 0, -r], [h, 0, -r], [r, 0, -h], [r, 0, 0], ...straight([r, 0, 0], [r, 0, foot]).slice(1)]; }

// Pictures as PNG. Repeated bytes are stored as a reference with the fixed code of deflate, so a printed page stays small and no asynchronous step is needed.
const TABLE = Uint32Array.from({ length: 256 }, (_, n) => { for (let i = 0; i < 8; i++) n = n & 1 ? 0xedb88320 ^ n >>> 1 : n >>> 1; return n; });
function deflate(raw) {
  let out = new Uint8Array(raw.length + raw.length / 8 + 64), at = 2, hold = 0, bits = 0; out[0] = 0x78; out[1] = 1;
  const put = (v, n) => { hold |= v << bits; bits += n; while (bits >= 8) { out[at++] = hold & 255; hold >>>= 8; bits -= 8; } }, code = (v, n) => { let q = 0; for (let i = 0; i < n; i++) q |= (v >> i & 1) << n - 1 - i; put(q, n); };
  const letter = v => v < 144 ? code(48 + v, 8) : v < 256 ? code(256 + v, 9) : v < 280 ? code(v - 256, 7) : code(v - 88, 8), split = (v, first) => { if (v < 1 << first) return [v, 0, 0]; const e = 31 - Math.clz32(v) - first + 1; return [((e - 1) << first - 1) + (v >> e) + (1 << first - 1), e, v & (1 << e) - 1]; };
  put(1, 1); put(1, 2); const seen = new Int32Array(65536).fill(-1);
  for (let i = 0; i < raw.length;) {
    let n = 0, from = -1; if (i + 3 < raw.length) { const h = Math.imul(raw[i] | raw[i + 1] << 8 | raw[i + 2] << 16 | raw[i + 3] << 24, 0x9e3779b1) >>> 16; from = seen[h]; seen[h] = i; if (from >= 0 && i - from <= 32768) while (n < 258 && i + n < raw.length && raw[from + n] === raw[i + n]) n++; }
    if (n < 4) { letter(raw[i++]); continue; }
    if (n === 258) letter(285); else { const [c, e, x] = split(n - 3, 3); letter(257 + c); put(x, e); } const [c, e, x] = split(i - from - 1, 2); code(c, 5); put(x, e); i += n;
  }
  letter(256); if (bits) put(0, 8 - bits); let a = 1, b = 0; for (const x of raw) { a = (a + x) % 65521; b = (b + a) % 65521; }
  out = out.slice(0, at + 4); new DataView(out.buffer).setUint32(at, b * 65536 + a); return out;
}
function png(data, w, h) {
  const wide = data.length / h, raw = new Uint8Array((wide + 1) * h); for (let y = 0; y < h; y++) raw.set(data.subarray(y * wide, y * wide + wide), y * (wide + 1) + 1);
  const head = new Uint8Array(13), hv = new DataView(head.buffer); hv.setUint32(0, w); hv.setUint32(4, h); head[8] = 8; head[9] = wide === w ? 0 : 2;
  const parts = [['IHDR', head], ['IDAT', deflate(raw)], ['IEND', new Uint8Array(0)]], out = new Uint8Array(8 + parts.reduce((s, p) => s + p[1].length + 12, 0)), v = new DataView(out.buffer); out.set([137, 80, 78, 71, 13, 10, 26, 10]); let at = 8;
  for (const [name, d] of parts) { v.setUint32(at, d.length); for (let i = 0; i < 4; i++) out[at + 4 + i] = name.charCodeAt(i); out.set(d, at + 8); let c = 0xffffffff; for (let i = at + 4; i < at + 8 + d.length; i++) c = TABLE[(c ^ out[i]) & 255] ^ c >>> 8; v.setUint32(at + 8 + d.length, ~c >>> 0); at += d.length + 12; }
  return out;
}
const painted = new Map(), once = (key, make) => { if (!painted.has(key)) painted.set(key, makeAsset('image/png', make())); return painted.get(key); };
// A pattern of looks.mjs in grey, tinted by the color of its material. Wood is painted larger and calmer: on a whole table a strong grain would shout.
const picture = pattern => once(pattern, () => { const calm = pattern === 'wood' ? .55 : 1, { rgba, w } = texture(pattern, pattern === 'wood' ? 512 : 256, 7), grey = new Uint8Array(w * w); for (let i = 0; i < grey.length; i++) grey[i] = Math.round(mix(238, rgba[i * 4] * .2126 + rgba[i * 4 + 1] * .7152 + rgba[i * 4 + 2] * .0722, calm)); return png(grey, w, w); });

// A wall washed with lime: only broad, soft clouds
const plaster = () => once('plaster', () => {
  const n = 256, r = rng(11), out = new Float32Array(n * n), ease = t => t * t * (3 - 2 * t);
  for (const [f, k] of [[4, .5], [9, .3], [22, .14], [64, .06]]) { const net = Array.from({ length: f * f }, () => r() * 2 - 1), at = (i, j) => net[j % f * f + i % f]; for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) { const u = x / n * f, v = y / n * f * .8, i = Math.floor(u), j = Math.floor(v), s = ease(u - i), t = ease(v - j); out[y * n + x] += k * mix(mix(at(i, j), at(i + 1, j), s), mix(at(i, j + 1), at(i + 1, j + 1), s), t); } }
  return png(Uint8Array.from(out, v => Math.round(238 + v * 24)), n, n);
});

// Capital letters as strokes in a box of height 1: [width, stroke...]. A stroke is a list of points, or an arc {middle, radii, from, to in degrees}.
const bow = (x, y, rx, ry, from, to) => Array.from({ length: 25 }, (_, i) => { const a = (from + (to - from) * i / 24) * TAU / 360; return [x + rx * Math.cos(a), y + ry * Math.sin(a)]; });
const pen = (...p) => Array.from({ length: p.length / 2 }, (_, i) => [p[i * 2], p[i * 2 + 1]]);
const LETTERS = {
  A: [.76, pen(0, 1, .38, 0, .76, 1), pen(.13, .67, .63, .67)], B: [.54, pen(0, 0, 0, 1), [[0, 0], ...bow(.26, .24, .22, .24, -90, 90), [0, .48]], [[.26, .48], ...bow(.28, .74, .26, .26, -90, 90), [0, 1]]], C: [.84, bow(.5, .5, .5, .5, -46, -314)], D: [.76, [[0, 0], ...bow(.27, .5, .49, .5, -90, 90), [0, 1], [0, 0]]],
  E: [.48, pen(.48, 0, 0, 0, 0, 1, .48, 1), pen(0, .48, .42, .48)], F: [.46, pen(.46, 0, 0, 0, 0, 1), pen(0, .48, .4, .48)], G: [.94, [...bow(.5, .5, .5, .5, -44, -358), [.62, .52]]], H: [.68, pen(0, 0, 0, 1), pen(.68, 0, .68, 1), pen(0, .48, .68, .48)], I: [0, pen(0, 0, 0, 1)], J: [.38, [[.38, 0], ...bow(.18, .78, .2, .22, 0, 150)]],
  K: [.56, pen(0, 0, 0, 1), pen(.53, 0, 0, .6), pen(.19, .4, .56, 1)], L: [.44, pen(0, 0, 0, 1, .44, 1)], M: [.86, pen(0, 1, .08, 0, .43, .8, .78, 0, .86, 1)], N: [.7, pen(0, 1, 0, 0, .7, 1, .7, 0)], O: [1, bow(.5, .5, .5, .5, 0, 360)], P: [.5, pen(0, 0, 0, 1), [[0, 0], ...bow(.24, .27, .26, .27, -90, 90), [0, .54]]],
  Q: [1, bow(.5, .5, .5, .5, 0, 360), pen(.62, .74, .92, 1.06)], R: [.52, pen(0, 0, 0, 1), [[0, 0], ...bow(.24, .27, .26, .27, -90, 90), [0, .54]], pen(.22, .54, .52, 1)], S: [.5, [...bow(.26, .25, .22, .25, -38, -270), ...bow(.25, .75, .25, .25, -90, 146)]], T: [.58, pen(0, 0, .58, 0), pen(.29, 0, .29, 1)], U: [.64, [[0, 0], ...bow(.32, .68, .32, .32, 180, 0), [.64, 0]]],
  V: [.7, pen(0, 0, .35, 1, .7, 0)], W: [1.04, pen(0, 0, .27, 1, .52, .1, .77, 1, 1.04, 0)], X: [.62, pen(0, 0, .62, 1), pen(.62, 0, 0, 1)], Y: [.62, pen(0, 0, .31, .5, .62, 0), pen(.31, .5, .31, 1)], Z: [.58, pen(0, 0, .58, 0, 0, 1, .58, 1)],
  0: [.6, bow(.3, .5, .3, .5, 0, 360)], 1: [.24, pen(0, .2, .24, 0, .24, 1)], 2: [.54, [...bow(.27, .27, .26, .27, -165, 38), [0, 1], [.54, 1]]], 3: [.52, bow(.25, .24, .21, .24, -155, 90), bow(.25, .74, .27, .26, -90, 150)], 4: [.6, pen(.46, 1, .46, 0, 0, .7, .6, .7)], 5: [.52, [[.47, 0], [.1, 0], [.05, .45], ...bow(.25, .69, .27, .31, -128, 142)]],
  6: [.56, bow(.28, .69, .28, .31, 0, 360), pen(.44, 0, .05, .54)], 7: [.52, pen(0, 0, .52, 0, .16, 1)], 8: [.54, bow(.27, .24, .21, .24, 0, 360), bow(.27, .74, .27, .26, 0, 360)], 9: [.56, bow(.28, .31, .28, .31, 0, 360), pen(.12, 1, .51, .46)], ',': [.04, pen(.04, .94, 0, 1.14)], '.': [.02, pen(0, .98, .02, .98)], '/': [.4, pen(.4, -.05, 0, 1.05)], '+': [.5, pen(0, .55, .5, .55), pen(.25, .3, .25, .8)], ' ': [.34],
};
/** A sheet to print on: line, text, disc and block in dots, colors 0..1. */
function printed(name, w, h, draw) {
  return once(name, () => {
    const rgb = new Float32Array(w * h * 3).fill(1), blend = (x, y, c, k) => { const i = (y * w + x) * 3; for (let j = 0; j < 3; j++) rgb[i + j] = mix(rgb[i + j], c[j], k); };
    const over = (x0, y0, x1, y1, c, cover) => { for (let y = Math.max(0, Math.floor(y0)); y < Math.min(h, y1); y++) for (let x = Math.max(0, Math.floor(x0)); x < Math.min(w, x1); x++) { const k = clamp(cover(x + .5, y + .5)); if (k) blend(x, y, c, k); } };
    const page = {
      w, h,
      block: (x, y, ww, hh, c) => over(x, y, x + ww + 1, y + hh + 1, c, (a, b) => clamp(Math.min(a - x, x + ww - a) + .5) * clamp(Math.min(b - y, y + hh - b) + .5)),
      disc: (x, y, r, c, inside = 0) => over(x - r - 1, y - r - 1, x + r + 2, y + r + 2, c, (a, b) => { const d = Math.hypot(a - x, b - y); return Math.min(clamp(r - d + .5), inside ? clamp(d - inside + .5) : 1); }),
      line(points, wide, c) { const xs = points.map(p => p[0]), ys = points.map(p => p[1]), m = wide / 2 + 1; over(Math.min(...xs) - m, Math.min(...ys) - m, Math.max(...xs) + m + 1, Math.max(...ys) + m + 1, c, (a, b) => { let best = 1e9; for (let i = 1; i < points.length; i++) { const [px, py] = points[i - 1], dx = points[i][0] - px, dy = points[i][1] - py, t = clamp(((a - px) * dx + (b - py) * dy) / (dx * dx + dy * dy || 1)); best = Math.min(best, Math.hypot(a - px - dx * t, b - py - dy * t)); } return wide / 2 - best + .5; }); },
      // way: -1 begins at x, 0 is centered on it, 1 ends there; y is the top of the capitals
      text(words, x, y, size, c, { way = 0, gap = .32, wide = size * .085 } = {}) { const all = [...words].map(q => LETTERS[q] || LETTERS[' ']), full = all.reduce((s, q) => s + q[0] + gap, -gap) * size; let at = x - full * (way + 1) / 2; for (const [step, ...strokes] of all) { for (const s of strokes) page.line(s.map(([a, b]) => [at + a * size, y + b * size]), wide, c); at += (step + gap) * size; } },
    };
    draw(page); return png(Uint8Array.from(rgb, v => Math.round(clamp(v) * 255)), w, h);
  });
}

// ---- 1. A card that opens ----
function invitation() {
  const k = kit('Folding invitation', { eye: [.03, .37, .40], target: [-.022, .012, -.012], fov: 41, length: 3 });
  const oak = k.mat('oak', { name: 'Pale oak', color: [.80, .70, .57], rough: .62, map: k.picture('wood') }), paper = k.mat('paper', { name: 'Card' }), cover = k.mat('lacquer', { name: 'Cover blue', color: [.17, .25, .33], rough: .72 }), copper = k.mat('copper', { name: 'Copper foil', rough: .22, brush: 0 }), sage = k.mat('paper', { name: 'Envelope', color: [.66, .70, .60] }), wax = k.mat('clay', { name: 'Wax', color: [.56, .17, .13], rough: .34 }), china = k.mat('porcelain'), tea = k.mat('amber', { name: 'Tea', alpha: 1, color: [.40, .155, .04], rough: .03 }), brass = k.mat('brass'), graphite = k.mat('graphite');
  k.boards(oak, [2.1, 2.1], 14);
  const navy = [.17, .24, .32], rust = [.70, .40, .28], arches = (p, x, y, r, n, gap, wide, c, leg) => { for (let i = 0; i < n; i++) { const q = r - i * gap; p.line([[x - q, y + leg], ...bow(x, y, q, q, 180, 360), [x + q, y + leg]], wide, c); } };
  const lining = k.mat('paper', { name: 'Lining', color: [1, 1, 1], map: k.print('lining', 512, 730, p => { p.block(-1, -1, 514, 732, [.225, .315, .39]); for (let j = 29; j >= -1; j--) for (let i = -1; i < 6; i++) { const x = (i + (j % 2 ? .5 : 0)) * 102.4, y = 730 - j * 25.6; p.disc(x, y, 51.2, [.225, .315, .39]); for (const r of [50.4, 38, 26, 14]) p.disc(x, y, r, [.60, .66, .67], r - 1.5); } }) });
  const words = k.mat('paper', { name: 'Printed page', color: [.985, .965, .925], map: k.print('invitation', 640, 912, p => {
    arches(p, 320, 190, 74, 4, 15, 3.4, rust, 52); p.disc(320, 198, 13, rust); p.line([[232, 262], [408, 262]], 3, rust);
    p.text('YOU ARE INVITED', 320, 330, 19, rust, { way: 0, gap: .62, wide: 2.6 }); p.text('SUPPER', 320, 402, 62, navy, { gap: .34, wide: 4.4 }); p.text('IN THE GARDEN', 320, 490, 30, navy, { gap: .46, wide: 3.2 });
    p.line([[290, 566], [350, 566]], 2.4, rust); p.text('SATURDAY 14 JUNE', 320, 612, 20, navy, { gap: .56, wide: 2.5 }); p.text('SEVEN IN THE EVENING', 320, 656, 20, navy, { gap: .56, wide: 2.5 }); p.text('WILLOW LANE 9', 320, 700, 20, navy, { gap: .56, wide: 2.5 });
  }) });
  const card = k.group('Invitation card', null, [0, .0004, .035], [0, 5, 0]), W = .127, D = .18;
  k.soft('Back page', [W, .0011, D], .0003, 0, paper, card, [0, .00055, 0]); const page = k.plane('Inside page', [W - .0012, D - .0012], words, card, [0, .00118, 0]);
  const hinge = k.group('Fold', card, [-W / 2, .0014, 0], [0, 0, 162]);
  k.soft('Cover', [W, .0011, D], .0003, 0, cover, hinge, [W / 2, .0004, 0]); k.plane('Inside of the cover', [W - .009, D - .009], lining, hinge, [W / 2, -.0008, 0], [180, 0, 0]); k.plane('Lining edge', [W - .0012, D - .0012], paper, hinge, [W / 2, -.0004, 0], [180, 0, 0]);
  const art = k.group('Foil', hinge, [W / 2, .0011, -.006]);
  for (let i = 0; i < 5; i++) k.wire('Arch ' + (i + 1), arch(.0135 + i * .0085, .058), .0008 - i * .00006, copper, art);
  k.ball('Sun', .0075, copper, art, [0, 0, .012], [0, 0, 0], [1, .12, 1]); k.wire('Horizon', straight([-.0475, 0, .064], [.0475, 0, .064]), .0006, copper, art);
  const letter = k.group('Envelope', null, [.105, 0, -.115], [0, -17, 0]);
  k.soft('Back', [.19, .0018, .134], .0006, 0, sage, letter, [0, .0008, 0]); k.rod('Flap', [.0775, .0009, .0772, 3], sage, letter, [0, .0022, -.0283], [0, 0, 0], [1.4, 1, .98]); for (const x of [-1, 1]) k.wire(x < 0 ? 'Left seam' : 'Right seam', straight([x * .0935, .0017, .065], [x * .012, .0017, .004]), .00035, sage, letter);
  k.turned('Seal', [[0, 0], [.0125, 0, .001], [.0132, .0022, .0014], [.0098, .0031, .0008], [.0088, .0022, .0006], [0, .0022]], wax, letter, [0, .0024, .036]); k.ball('Seal mark', .0036, wax, letter, [0, .0047, .036], [0, 0, 0], [1, .3, 1]);
  const cup = k.group('Cup', null, [-.165, 0, -.135], [0, -38, 0]);
  k.turned('Saucer', [[0, 0], [.034, 0, .002], [.066, .009, .004], [.0672, .0108, .001], [.036, .0034, .004], [0, .003]], china, cup); k.turned('Bowl', [[0, .0036], [.021, .0036, .002], [.024, .009, .003], [.041, .026, .014], [.0435, .056], [.0415, .056], [.039, .027, .013], [.02, .0125, .006], [0, .0125]], china, cup);
  k.wire('Handle', [[.041, .046, 0], [.070, .056, 0], [.066, .016, 0], [.0365, .021, 0]], .0027, china, cup); k.rod('Tea', [.0408, .0006, .0408, 96], tea, cup, [0, .0455, 0]); k.ring('Gold rim', .0425, .0007, brass, cup, [0, .0561, 0]); k.ring('Gold line', .0668, .0005, brass, cup, [0, .0106, 0]);
  const spoon = k.group('Spoon', cup, [.004, .0112, .053], [0, 78, 3]); k.wire('Spoon handle', through([[-.012, 0, 0], [.012, .0042, 0], [.045, .0035, 0], [.070, .0012, 0]]), .0013, brass, spoon); k.ball('Spoon bowl', .0095, brass, spoon, [-.021, -.0004, 0], [0, 0, 0], [1.35, .26, .92]);
  const green = k.mat('felt', { name: 'Olive leaves', color: [.45, .52, .37], rough: .7, double: true }), bark = k.mat('clay', { name: 'Twig', color: [.42, .33, .24] });
  k.twig('Olive twig', [[0, 0, 0], [.05, .005, .012], [.10, .007, .012], [.152, .004, -.004]], .044, green, bark, null, [-.075, .0035, -.315], [0, -33, 0], 11);
  const pencil = k.group('Pencil', null, [.128, .0042, .062], [0, 64, 0]);
  k.rod('Shaft', [.0041, .128, .0041, 6], cover, pencil, [0, 0, 0], [0, 0, 90]); k.rod('Point', [.0040, .014, .0008, 24], oak, pencil, [-.071, 0, 0], [0, 0, 90]); k.rod('Lead', [.0009, .003, .0001, 16], graphite, pencil, [-.0793, 0, 0], [0, 0, 90]); k.rod('Ferrule', [.0043, .01, .0043], brass, pencil, [.069, 0, 0], [0, 0, 90]);
  k.light('Morning', { type: 'sun', dir: [.62, -.64, -.26], color: [1, .93, .82], intensity: 2.2, size: .05 }); k.keys(hinge, 'transform.r.2', [0, 16], [.3, 16], [2.5, 162]); k.link(page, 'invitation');
  return k.done();
}

// ---- 2. A budget to walk around ----
function budget() {
  const k = kit('Paper budget', { eye: [.26, .41, .57], target: [-.008, .062, .024], fov: 39, length: 3 });
  const table = k.mat('linen', { name: 'Table', color: [.83, .79, .72] }), board = k.mat('walnut', { map: k.picture('wood') }), card = k.mat('paper', { name: 'Card' }), brass = k.mat('brass'), ink = [.20, .24, .28], pale = [.72, .70, .65], rust = [.72, .33, .22];
  // [name, planned, spent, color]; the brass frame is the plan, the paper block inside is what was spent
  const rows = [['Venue', 4200, 3900, [.24, .39, .45]], ['Food', 3100, 3420, [.80, .41, .29]], ['Music', 1500, 1200, [.91, .69, .34]], ['Flowers', 1100, 860, [.50, .60, .45]], ['Printing', 700, 540, [.73, .58, .55]]], tall = .15 / 4200, step = .074, money = v => String(v).replace(/(\d)(\d{3})$/, '$1,$2');
  const back = k.mat('paper', { name: 'Printed scale', color: [.985, .97, .94], map: k.print('scale', 1024, 460, p => { const dot = 1024 / .41; p.text('PLANNED AND SPENT', 992, 26, 17, ink, { way: 1, gap: .5, wide: 2.3 }); for (let i = 0; i <= 4; i++) { const y = 460 - (.004 + i * 1000 * tall) * dot; if (i) { p.line([[32, y], [992, y]], 1.6, pale); p.text(money(i * 1000), 992, y + 9, 13, ink, { way: 1, wide: 1.8 }); } } }) });
  k.ground(table); k.soft('Board', [.43, .016, .165], .003, 0, board, null, [0, .008, -.005]);
  k.soft('Back card', [.41, .184, .0022], .0006, 0, card, null, [0, .108, -.075]); k.plane('Scale', [.41, .184], back, null, [0, .108, -.0738], [90, 0, 0]);
  // The outline of a plan: four posts and a rail with round corners
  const rail = (a, r) => { const f = r * .5523, c = a - r, at = (x, z) => [x, 0, z]; return [at(0, a), ...straight(at(0, a), at(c, a)).slice(1), at(c + f, a), at(a, c + f), at(a, c), ...straight(at(a, c), at(a, -c)).slice(1), at(a, -c - f), at(c + f, -a), at(c, -a), ...straight(at(c, -a), at(-c, -a)).slice(1), at(-c - f, -a), at(-a, -c - f), at(-a, -c), ...straight(at(-a, -c), at(-a, c)).slice(1), at(-a, c + f), at(-c - f, a), at(-c, a), ...straight(at(-c, a), at(0, a)).slice(1)]; };
  rows.forEach(([name, plan, spent, color], i) => {
    const mat = k.mat('paper', { name: name + ' paper', color }), light = k.mat('paper', { name: name + ' top', color: color.map(v => r5(mix(v, 1, .28))) }), x = (i - 2) * step, g = k.group(name + ': ' + spent + ' of ' + plan, null, [x, .016, -.022]), grow = k.group(name + ' spent', g), high = plan * tall, a = .0262;
    k.soft('Paper block', [.042, spent * tall, .042], .0009, 0, mat, grow, [0, spent * tall / 2, 0]); k.box('Top sheet', [.0405, .0006, .0405], light, grow, [0, spent * tall + .0002, 0]);
    const frame = k.group(name + ' planned', g); k.obj('Rail', 'curve', { points: rail(a, .004).map(tidy), radius: .001, segs: 156, sides: 10 }, brass, frame, [0, high, 0]); for (const [n, px, pz] of [[1, -1, -1], [2, 1, -1], [3, 1, 1], [4, -1, 1]]) k.rod('Post ' + n, [.001, high, .001, 12], brass, frame, [px * (a - .0012), high / 2, pz * (a - .0012)]);
    const tag = k.mat('paper', { name: name + ' tag', color: [.985, .97, .94], map: k.print('tag-' + name.toLowerCase(), 384, 176, p => { const size = name.length > 6 ? 34 : 38; p.text(name.toUpperCase(), 192, 34, size, ink, { gap: .36, wide: 4.6 }); p.text(money(spent) + ' / ' + money(plan), 192, 108, 30, spent > plan ? rust : ink, { gap: .28, wide: 3.6 }); }) }), stand = k.group(name + ' tag', g, [0, 0, .0545], [-24, 0, 0]);
    k.box('Tag card', [.058, .0266, .001], card, stand, [0, .0133, -.0006]); k.plane('Tag print', [.058, .0266], tag, stand, [0, .0133, 0], [90, 0, 0]);
    k.keys(grow, 'transform.s.1', [i * .22, .02, 'ease-out'], [i * .22 + 1.5, 1]);
  });
  const total = n => rows.reduce((q, r) => q + r[n], 0), list = k.mat('paper', { name: 'Printed sheet', color: [.985, .97, .94], map: k.print('budget', 640, 905, p => {
    p.text('BUDGET', 64, 78, 46, ink, { way: -1, gap: .36, wide: 4.6 }); p.text('PLAN', 420, 178, 17, ink, { way: 1, gap: .5, wide: 2.4 }); p.text('SPENT', 576, 178, 17, ink, { way: 1, gap: .5, wide: 2.4 }); p.line([[64, 216], [576, 216]], 3, ink);
    [...rows, ['Total', total(1), total(2)]].forEach(([name, plan, spent, color], i) => { const y = 252 + i * 84, last = !color, wide = last ? 4 : 3; if (color) p.disc(74, y + 13, 10, color); p.text(name.toUpperCase(), last ? 64 : 102, y, 26, ink, { way: -1, gap: .36, wide }); p.text(money(plan), 420, y, 26, ink, { way: 1, gap: .26, wide }); p.text(money(spent), 576, y, 26, spent > plan ? rust : ink, { way: 1, gap: .26, wide }); p.line([[64, y + 56], [576, y + 56]], i === 4 ? 3 : 1.4, i === 4 ? ink : pale); });
  }) }), sheet = k.plane('Budget sheet', [.105, .1485], list, null, [-.137, .0006, .172], [0, 9, 0]); k.link(sheet, 'budget');
  const coin = [[0, 0], [.0125, 0, .0004], [.0125, .0021, .0004], [.0112, .0021, .0002], [.0108, .0017, .0002], [0, .0017]], coins = k.group('Coins', null, [.082, .0002, .142]);
  for (let i = 0; i < 6; i++) k.turned('Coin ' + (i + 1), coin, brass, coins, [Math.sin(i * 2.4) * .0008, i * .0022, Math.cos(i * 1.7) * .0008]); k.turned('Coin 7', coin, brass, coins, [.031, 0, .012]); k.turned('Coin 8', coin, brass, coins, [.0225, .0045, .0065], [0, 28, -24]);
  k.light('Daylight', { type: 'sun', dir: [.50, -.74, -.40], color: [1, .95, .87], intensity: 1.9, size: .06 });
  return k.done();
}

// ---- 3. A bottle and its other side ----
// A mirror here is an opening with half-silvered glass, and behind it the same things reversed. So the quick picture and the traced one agree.
function mirror() {
  const k = kit('Bottle and mirror', { eye: [.30, .245, .74], target: [.030, .146, -.06], fov: 27, length: 4 });
  const wall = k.mat('clay', { name: 'Plaster', color: [.86, .765, .67], rough: 1, ior: 1, map: k.picture('plaster') }), floor = k.mat('ivory', { name: 'Floor', color: [.83, .77, .70], rough: .5 }), marble = k.mat('marble', { map: k.picture('marble') }), amber = k.mat('amber', { color: [.60, .33, .13], alpha: .5, double: false }), brass = k.mat('brass'), dark = k.mat('lacquer', { name: 'Stopper' }), silver = k.mat('glass', { name: 'Mirror glass', color: [1, .985, .97], alpha: .02, rough: .02, double: false });
  const label = k.mat('paper', { name: 'Printed label', color: [.985, .965, .925], map: k.print('label', 640, 420, p => { const c = [.18, .20, .24]; p.line([[24, 24], [616, 24], [616, 396], [24, 396], [24, 24]], 3, [.72, .52, .32]); p.text('NIGHT GARDEN', 320, 236, 36, c, { gap: .44, wide: 4.4 }); p.line([[290, 300], [350, 300]], 3, [.72, .52, .32]); p.text('FIG AND AMBER', 320, 328, 20, c, { gap: .56, wide: 2.8 }); }) });
  const face = -.19;   // the front of the wall
  k.plane('Floor', [4, 4], floor); k.plane('Far wall', [2.6, 1.3], wall, null, [0, .65, -1.1], [90, 0, 0]);
  const slab = k.box('Wall slab', [2, 1, .03], wall, null, [0, .5, face - .015]), hole = k.rod('Round opening', [.135, .08, .135, 128], wall, null, [.045, .185, face - .015], [90, 0, 0]); k.cut('subtract', slab, hole, 'Wall');
  k.rod('Mirror', [.135, .001, .135, 128], silver, null, [.045, .185, face - .004], [90, 0, 0]); k.ring('Mirror frame', .1365, .0032, brass, null, [.045, .185, face + .001], [90, 0, 0]);
  const arc = (r, half, h) => { const f = 4 / 3 * Math.tan(half / 2) * r, s = Math.sin(half), c = Math.cos(half), row = y => [[-s * r, y, c * r], [-s * r + c * f, y, c * r + s * f], [s * r - c * f, y, c * r + s * f], [s * r, y, c * r]]; return [0, 1, 2, 3].flatMap(j => row(h * (j / 3 - .5))).map(tidy); };
  const still = (parent, more) => {
    k.turned('Plinth' + more, [[0, 0], [.074, 0, .002], [.074, .092, .002], [0, .092]], marble, parent);
    const turn = k.group('Bottle' + more, parent, [0, .0922, 0], [0, 24, 0]);
    k.turned('Flask' + more, [[0, 0], [.036, 0, .006], [.036, .078, .012], [.0125, .094, .008], [.0125, .106], [0, .106]], amber, turn); k.turned('Collar' + more, [[0, .1], [.0155, .1, .0012], [.0155, .1065, .0012], [0, .1065]], brass, turn); k.turned('Stopper' + more, [[0, .1067], [.0125, .1067, .001], [.0165, .118, .006], [.0125, .134, .006], [0, .1355]], dark, turn);
    k.obj('Label' + more, 'patch', { patches: [arc(.0364, .92, .046)] }, label, turn, [0, .040, 0]); k.ball('Label sun' + more, .0068, brass, turn, [0, .0508, .0364], [0, 0, 0], [1, 1, .12]);
    k.ring('Back ring' + more, .013, .0011, brass, turn, [0, .042, -.0352], [90, 0, 0]); k.ball('Back seal' + more, .0085, brass, turn, [0, .042, -.036], [0, 0, 0], [1, 1, .2]);
    k.keys(turn, 'transform.r.1', [0, 24], [2, -34], [4, 24]);
  };
  still(k.group('Still life'), ''); still(k.group('Reflection', null, [0, 0, 2 * face], [0, 0, 0], [1, 1, -1]), ' (reflected)');
  k.light('Side light', { type: 'sun', dir: [.72, -.69, 0], color: [1, .93, .84], intensity: 2.1, size: .05 });
  return k.done();
}

// ---- 4. One smooth skin of Bezier patches ----
// A net of points, closed around and open from bottom to top, as cubic Bezier patches. Neighbours share position, slope and curvature.
function skin(net) {
  const n = net[0].length, m = net.length, lin = (a, x, b, y) => a.map((v, i) => v * x + b[i] * y), row = j => j < 0 ? net[0].map((p, i) => lin(p, 2, net[1][i], -1)) : j >= m ? net[m - 1].map((p, i) => lin(p, 2, net[m - 2][i], -1)) : net[j];
  const four = (a, b, c, d) => [a.map((x, i) => (x + 4 * b[i] + c[i]) / 6), lin(b, 2 / 3, c, 1 / 3), lin(b, 1 / 3, c, 2 / 3), b.map((x, i) => (x + 4 * c[i] + d[i]) / 6)], out = [];
  for (let j = 0; j < m - 1; j++) for (let i = 0; i < n; i++) { const rows = [-1, 0, 1, 2].map(v => { const r = row(j + v); return four(r[(i + n - 1) % n], r[i], r[(i + 1) % n], r[(i + 2) % n]); }), cols = [0, 1, 2, 3].map(u => four(...rows.map(r => r[u]))); out.push([0, 1, 2, 3].flatMap(v => [0, 1, 2, 3].map(u => tidy(cols[u][v])))); }
  return out;
}
function vase() {
  const k = kit('Sculpted vase', { eye: [0, .30, .98], target: [0, .226, 0], fov: 33, length: 4 });
  const glaze = k.mat('porcelain', { name: 'Glaze', color: [.80, .845, .80], rough: .24 }), wood = k.mat('walnut', { map: k.picture('wood') }), wall = k.mat('clay', { name: 'Backdrop', color: [.88, .81, .72], rough: 1, ior: 1, map: k.picture('plaster') }), graphite = k.mat('graphite'), stem = k.mat('felt', { name: 'Stems', color: [.50, .46, .29] }), pod = k.mat('clay', { name: 'Seed heads', color: [.62, .44, .29] }), bloom = k.mat('clay', { name: 'Buds', color: [.78, .47, .37], rough: .8 }), leaves = k.mat('felt', { name: 'Leaves', color: [.52, .54, .40], rough: .8, double: true });
  // [distance, height, how strong the four folds are]: up the outside, over the lip and down the inside
  const line = [[.004, 0, 0], [.040, 0, 0], [.052, .004, .1], [.068, .035, .7], [.083, .080, 1], [.075, .128, 1], [.047, .168, .8], [.031, .200, .5], [.036, .226, .8], [.054, .243, 1.3], [.053, .247, 1.3], [.033, .229, .8], [.026, .200, .5], [.040, .160, .6], [.004, .130, 0]];
  const net = line.map(([r, h, f]) => Array.from({ length: 16 }, (_, i) => { const a = i / 16 * TAU, q = r * (1 + .22 * f * Math.cos(4 * a - h * 15)); return [Math.sin(a) * q, h + .012 * Math.max(0, f - 1) / .3 * Math.cos(4 * a - h * 15) * .6, Math.cos(a) * q]; }));
  k.plane('Backdrop', [3.4, 2.4], wall, null, [0, .85, -.9], [90, 0, 0]); k.boards(wood, [2, .9], 5);
  k.turned('Wheel base', [[0, 0], [.05, 0, .002], [.05, .010, .002], [0, .010]], graphite); const wheel = k.group('Wheel', null, [0, .0105, 0]); k.turned('Wheel plate', [[0, 0], [.100, 0, .002], [.100, .009, .003], [0, .009]], k.mat('marble', { name: 'Stone plate', color: [.90, .86, .80], rough: .35, map: k.picture('marble') }), wheel);
  k.obj('Vase', 'patch', { patches: skin(net), tolerance: .0002, budget: 36000 }, glaze, wheel, [0, .0092, 0]);
  const twigs = [[[0, .13, 0], [.004, .24, .002], [.022, .33, .008], [.058, .405, .012]], [[.004, .13, .004], [-.004, .24, -.004], [-.03, .325, -.006], [-.075, .372, .006]], [[-.004, .13, 0], [.002, .245, -.006], [-.004, .34, -.02], [-.012, .455, -.022]]], branches = k.group('Dried stems', wheel);
  twigs.forEach((t, i) => { k.wire('Stem ' + (i + 1), through(t), .0013, stem, branches); const p = t.at(-1), q = t.at(-2), tip = k.group('Seed head ' + (i + 1), branches, p, [Math.atan2(p[2] - q[2], p[1] - q[1]) * 57.3, 0, -Math.atan2(p[0] - q[0], p[1] - q[1]) * 57.3].map(r5)); k.turned('Pod', [[0, -.004], [.004, -.002, .002], [.0125, .010, .007], [.0085, .023, .004], [.006, .0245], [.0125, .0265, .0008], [.0118, .0285, .0006], [0, .0275]], pod, tip); });
  for (const [i, [a, b, c, d]] of [[[.012, .29, .004], [.03, .31, .014], [.05, .325, .03], [.066, .352, .034]], [[-.012, .29, -.005], [-.03, .283, .012], [-.05, .29, .03], [-.062, .312, .038]]].entries()) { k.wire('Side stem ' + (i + 1), [a, b, c, d], .0009, stem, branches); k.ball('Bud ' + (i + 1), .0085, bloom, branches, d, [0, 0, 0], [1, 1.25, 1]); }
  // A window that the camera does not see: its bars draw the light on the wall
  const pane = k.group('Window (out of view)', null, [-.96, .95, .38], [0, 129, 0]); for (const [n, w, h, x, y] of [['Upright', .035, 1.3, .06, 0], ['Crossbar', 1.3, .035, 0, .02], ['Left side', .4, 2, -.83, 0], ['Right side', .4, 2, .83, 0], ['Sill', 1.3, .35, 0, -.83], ['Top', 1.3, .35, 0, .83]]) k.box(n, [w, h, .02], wall, pane, [x, y, 0]);
  k.light('Low sun', { type: 'sun', dir: [.70, -.42, -.58], color: [1, .90, .76], intensity: 2.5, size: .012 }); k.keys(wheel, 'transform.r.1', [0, -90], [4, 0]);   // four folds: after a quarter turn the vase looks the same again
  return k.done();
}

// ---- 5. Solid shapes cut from each other ----
function puzzle() {
  const k = kit('Puzzle cube', { eye: [.29, .39, .48], target: [.012, .104, 0], fov: 31, length: 3 });
  const table = k.mat('felt', { name: 'Table', color: [.60, .66, .63] }), grain = k.picture('wood'), walnut = k.mat('walnut', { name: 'Walnut', color: [.50, .33, .23], map: grain }), maple = k.mat('oak', { name: 'Maple', color: [.90, .77, .58], map: grain }), brass = k.mat('brass'), ivory = k.mat('ivory'), S = .12;
  k.ground(table);
  // A frame is half of a cube with a ball taken out of it; what is left are its rounded windows. Pins of one half fit the holes of the other.
  const spots = [[-1, -1], [1, -1], [1, 1], [-1, 1]].map(p => p.map(x => x * .0535)), cube = k.group('Cube', null, [0, .0002, 0], [0, 18, 0]);
  const half = (name, up, mat) => {
    const g = k.group(name, cube, [0, S / 2, 0]), y = up ? S / 4 : -S / 4, block = k.soft(name + ' block', [S, S / 2, S], .0028, .16, mat, g, [0, y, 0]), ball = k.coarse(name + ' ball', .0715, 40, mat, g); let solid = k.cut('subtract', block, ball, name + ' frame');
    spots.forEach(([x, z], i) => { if (up) solid = k.cut('subtract', solid, k.rod('Hole ' + (i + 1), [.0034, .024, .0034, 12], mat, g, [x, 0, z]), name + ' cut ' + (i + 1)); else k.rod('Pin ' + (i + 1), [.0030, .020, .0030, 24], brass, g, [x, 0, z]); }); return g;
  };
  half('Lower half', false, walnut); const top = half('Upper half', true, maple);
  // The heart: a ball with flat sides and three round tunnels, and a brass bead that they all lead to
  const heart = k.group('Heart', cube, [0, S / 2, 0]), body = k.box('Heart block', [.092, .092, .092], ivory, heart), round = k.coarse('Heart ball', .0595, 40, ivory, heart); let core = k.cut('intersect', body, round, 'Rounded heart');
  for (const [name, r] of [['Tunnel across', [0, 0, 90]], ['Tunnel up', [0, 0, 0]], ['Tunnel through', [90, 0, 0]]]) core = k.cut('subtract', core, k.rod(name, [.0225, .14, .0225, 32], brass, heart, [0, 0, 0], r), 'Heart without ' + name.toLowerCase());
  k.ball('Bead', .027, brass, heart);
  k.keys(top, 'transform.t', [.2, [0, S / 2, 0]], [2.4, [0, .176, 0]]); k.keys(top, 'transform.r.1', [.9, 0], [2.8, 45]);
  k.keys(heart, 'transform.t', [.4, [0, S / 2, 0]], [2.5, [0, .098, 0]]); k.keys(heart, 'transform.r.1', [.8, 0], [3, 90]);
  k.light('Window', { type: 'sun', dir: [.60, -.70, -.40], color: [1, .95, .87], intensity: 2.3, size: .05 });
  return k.done();
}

// ---- 6. A garden made of points ----
function garden() {
  const k = kit('Point garden', { eye: [.32, .42, .56], target: [.004, .050, .000], fov: 36, length: 4 }), r = rng(20), near = (s = 1) => (r() + r() + r() - 1.5) * s;
  const table = k.mat('linen', { name: 'Table', color: [.80, .77, .71] }), tray = k.mat('walnut', { map: k.picture('wood') }), water = k.mat('lacquer', { name: 'Water', color: [.20, .34, .36], rough: .04 }), earth = k.mat('felt', { name: 'Earth', color: [.27, .31, .16] }), stone = k.mat('rubber', { name: 'Stones', color: [.60, .59, .56] });
  const pond = [-.052, .040], W = .19, D = .135, wide = .058, dist = (x, z) => Math.hypot((x - pond[0]) / 1.2, z - pond[1]), hill = (x, z) => { const bank = clamp((dist(x, z) - wide * .84) / .035); return .010 + bank * (.008 + .020 * Math.exp(-((x - .085) ** 2 + (z + .055) ** 2) / .0055) + .010 * Math.exp(-((x + .12) ** 2 + (z + .08) ** 2) / .003) + .0022 * Math.sin(x * 61 + z * 37)); };
  const cloud = () => { const pos = [], col = []; return { put(x, y, z, c, shade = 1) { pos.push(x, y, z); for (const v of c) col.push(Math.round(255 * clamp(v * shade * (.92 + r() * .16)))); }, end: () => ({ pos: Float32Array.from(pos), col: Uint8Array.from(col), count: pos.length / 3 }) }; };
  const moss = [[.55, .62, .36], [.64, .69, .42], [.48, .57, .35]], path = (x, z) => Math.abs(z - (.012 + .030 * Math.sin(x * 21 + 2.2)) - x * .55 + .04);
  k.ground(table); const box = k.group('Tray'); k.box('Tray floor', [W * 2 + .012, .006, D * 2 + .012], tray, box, [0, .003, 0]); k.box('Earth', [W * 2 + .012, .004, D * 2 + .012], earth, box, [0, .0085, 0]); for (const s of [-1, 1]) { k.soft(s < 0 ? 'Back edge' : 'Front edge', [W * 2 + .024, .022, .006], .0014, 0, tray, box, [0, .011, s * (D + .009)]); k.soft(s < 0 ? 'Left edge' : 'Right edge', [.006, .022, D * 2 + .012], .0014, 0, tray, box, [s * (W + .009), .011, 0]); }
  const ground = cloud(); for (let i = 0; i < 26000; i++) { const x = (r() * 2 - 1) * W, z = (r() * 2 - 1) * D; if (dist(x, z) < wide * .86) continue; const y = hill(x, z), light = .82 + (hill(x - .004, z - .002) < y ? .0 : .22) + near(.12), way = path(x, z); if (way < .011 && x > .01) ground.put(x, y + r() * .0008, z, [.80, .74, .62], .8 + light * .22); else if (dist(x, z) < wide * 1.1) ground.put(x, y + r() * .001, z, [.62, .58, .49], light); else ground.put(x, y + r() * r() * .0045, z, moss[Math.floor(r() * 3)], light); }
  k.obj('Moss and path', 'points', { asset: k.points('ground.points', ground.end()), size: 3.2 });
  k.rod('Pond', [wide * .93, .001, wide * .93, 96], water, null, [pond[0], .0118, pond[1]], [0, 0, 0], [1.2, 1, 1]); for (const [i, [x, z, s]] of [[-.088, .078, .0105], [-.066, .083, .0075], [.018, .060, .012], [-.112, .012, .009]].entries()) k.ball('Stone ' + (i + 1), s, stone, null, [x, .0135, z], [0, i * 50, 8], [1.3, .62, 1]);
  const pad = k.mat('felt', { name: 'Lily pads', color: [.50, .62, .38], rough: .6 }), petal = k.mat('porcelain', { name: 'Lily', color: [.97, .88, .86], rough: .5 }); for (const [i, [x, z, q]] of [[-.030, .056, .0085], [-.019, .046, .0062], [-.036, .044, .0052], [-.082, .024, .0066], [-.093, .031, .0046]].entries()) k.rod('Lily pad ' + (i + 1), [q, .0006, q, 40], pad, null, [x, .0127, z]);
  const lily = k.group('Lily', null, [-.029, .0130, .056]); for (let i = 0; i < 9; i++) { const a = i * 40, up = i % 3 ? 28 : 58; k.obj('Petal ' + (i + 1), 'patch', { patches: [leaf(.0078, .0024)], tolerance: .0002, budget: 200 }, petal, lily, [0, 0, 0], [-up, a, 0]); }
  // A tree: branches divide, and leaves gather at their ends. Light comes from the upper left, so leaves on that side are brighter.
  const tree = (name, x, z, tall, leaves, count, delay) => {
    const c = cloud(), ends = []; const grow = (p, way, l, thick, left) => { const q = p.map((v, i) => v + way[i] * l), n = Math.round(l * 9000 * (thick / .003 + .3)); for (let i = 0; i < n; i++) { const t = r(), a = r() * TAU; c.put(p[0] + (q[0] - p[0]) * t + Math.cos(a) * thick, p[1] + (q[1] - p[1]) * t, p[2] + (q[2] - p[2]) * t + Math.sin(a) * thick, [.47, .36, .28], .85 - Math.cos(a) * .3); } if (left < 2) ends.push(q); if (!left) return; const turn = r() * TAU; for (let i = 0; i < 3; i++) { const a = turn + i * TAU / 3 + near(.5), d = [way[0] * .75 + Math.cos(a) * .62, way[1] * .8 + .12, way[2] * .75 + Math.sin(a) * .62], s = Math.hypot(...d); grow(q, d.map(v => v / s), l * .66, thick * .6, left - 1); } };
    grow([0, -.002, 0], [near(.12), 1, near(.12)].map((v, i, a) => v / Math.hypot(...a)), tall * .42, tall * .026, 2); const mid = [0, 1, 2].map(i => ends.reduce((s, e) => s + e[i], 0) / ends.length);
    for (let i = 0; i < count; i++) { const e = ends[Math.floor(r() * ends.length)], p = e.map((v, j) => v + near(tall * (j === 1 ? .13 : .15))); c.put(...p, leaves[Math.floor(r() * leaves.length)], clamp(.86 + ((mid[0] - p[0]) * .55 + (p[1] - mid[1]) * .9 + (mid[2] - p[2]) * -.15) / tall * 1.5, .60, 1.22)); }
    // The shade on the moss belongs to the tree, so it grows with it. Points let light through.
    const lie = [.62 / .70, -.35 / .70].map((v, i) => mid[0] * (1 - i) + mid[2] * i + v * mid[1]); for (let i = 0; i < count / 9; i++) { const a = r() * TAU, d = Math.sqrt(r()) * tall * .36, sx = lie[0] + Math.cos(a) * d, sz = lie[1] + Math.sin(a) * d; if (Math.abs(x + sx) < W && Math.abs(z + sz) < D && dist(x + sx, z + sz) > wide * 1.12) c.put(sx, hill(x + sx, z + sz) - hill(x, z) + .0046, sz, [.40, .47, .28]); }
    const g = k.group(name, null, [x, hill(x, z), z]); k.obj(name + ' points', 'points', { asset: k.points(name.toLowerCase().replace(/ /g, '-') + '.points', c.end()), size: 3 }, null, g); k.keys(g, 'transform.s', [delay, [.3, .3, .3], 'ease-out'], [delay + 1.7, [1, 1, 1]]);
  };
  tree('Cherry', .088, -.058, .150, [[.95, .72, .72], [.97, .82, .80], [.90, .60, .62]], 7000, 0); tree('Maple', -.122, -.080, .115, [[.83, .42, .20], [.90, .56, .25], [.72, .31, .17]], 5000, .4); tree('Olive', .140, .070, .070, [[.56, .62, .42], [.65, .69, .50], [.46, .53, .36]], 2600, .8);
  const reeds = cloud(); for (let b = 0; b < 46; b++) { const a = 2.5 + r() * 1.9, at = wide * (.98 + r() * .22), x = pond[0] + Math.cos(a) * at * 1.2, z = pond[1] + Math.sin(a) * at, h = .018 + r() * .026, lx = near(.012), lz = near(.012); for (let i = 0; i < 34; i++) { const t = i / 34; reeds.put(x + lx * t * t, .013 + h * t, z + lz * t * t, [.50, .60, .30], .6 + t * .55); } if (b % 3 === 0) for (let i = 0; i < 40; i++) reeds.put(x + lx + near(.0022), .013 + h + near(.0022), z + lz + near(.0022), b % 2 ? [.98, .80, .35] : [.92, .90, .84]); } k.obj('Reeds and flowers', 'points', { asset: k.points('reeds.points', reeds.end()), size: 2.6 });
  const petals = cloud(); for (let i = 0; i < 90; i++) { const a = r() * TAU, d = .025 + r() * .07, x = Math.cos(a) * d, z = Math.sin(a) * d, y = r() * .10; for (let j = 0; j < 5; j++) petals.put(x + near(.0011), y + near(.0005), z + near(.0011), [.97, .80, .79]); } const fall = k.group('Falling petals', null, [.075, .075, -.045]); k.obj('Petals', 'points', { asset: k.points('petals.points', petals.end()), size: 3 }, null, fall);
  k.keys(fall, 'transform.t', [0, [.075, .075, -.045], 'linear'], [4, [.02, .024, .005]]); k.keys(fall, 'transform.r.1', [0, 0, 'linear'], [4, 70]); k.keys(fall, 'visible', [0, false, 'step'], [1.7, true, 'step']);
  k.light('Afternoon', { type: 'sun', dir: [.62, -.70, -.35], color: [1, .93, .82], intensity: 2, size: .05 });
  return k.done();
}

// ---- 7. Groups inside groups ----
function orrery() {
  const k = kit('Desk orrery', { eye: [.352, .478, .797], target: [0, .094, 0], fov: 28, length: 24 });
  const table = k.mat('lacquer', { name: 'Table', color: [.12, .15, .20], rough: .27, ior: 1.42 }), wood = k.mat('walnut', { map: k.picture('wood') }), brass = k.mat('brass', { brush: .4 }), glow = k.mat('glow', { name: 'Sun', color: [1, .86, .66], emit: 2 }), clay = k.mat('clay', { rough: .6 }), blue = k.mat('porcelain', { name: 'Blue glaze', color: [.25, .45, .54] }), ivory = k.mat('ivory'), sand = k.mat('marble', { name: 'Sand', color: [.86, .69, .48], rough: .4 }), steel = k.mat('steel');
  k.ground(table); k.turned('Base', [[0, 0], [.078, 0, .003], [.078, .010, .004], [.060, .020, .006], [0, .020]], wood); k.turned('Column', [[0, .020], [.016, .020, .002], [.0065, .030, .008], [.0048, .078, .004], [.0085, .084, .002], [.0048, .090, .002], [.0040, .116], [0, .116]], brass); k.ball('Sun', .0235, glow, null, [0, .136, 0]);
  const mark = k.group('Hour ring', null, [0, .0205, 0]); k.ring('Ring', .052, .0011, brass, mark); for (let i = 0; i < 12; i++) k.ball('Hour ' + (i + 1), i % 3 ? .0014 : .0024, brass, mark, [Math.sin(i / 12 * TAU) * .052, .0008, Math.cos(i / 12 * TAU) * .052]);
  // Each arm turns evenly and only in whole turns, so the end of the animation is its beginning.
  // Each arm turns about the column; what sits on it comes along, and a moon turns about its planet in the same way
  const arm = (name, y, reach, size, mat, from, by) => { const g = k.group(name + ' arm', null, [0, y, 0], [0, from, 0]); k.turned(name + ' hub', [[0, -.0032], [.0088, -.0032, .0008], [.0088, .0032, .0008], [0, .0032]], brass, g); k.wire(name + ' rod', [[.007, 0, 0], [reach * .5, -.004, 0], [reach, -.006, 0], [reach, .136 - y - size, 0]], .0014, brass, g); k.keys(g, 'transform.r.1', [0, from, 'linear'], [24, from + by, 'linear']); const p = k.group(name, g, [reach, .136 - y, 0]); k.ball(name + ' ball', size, mat, p); return p; };
  arm('Ember', .070, .056, .0070, clay, 58, 1440); const home = arm('Home', .061, .098, .0125, blue, 342, 1080), far = arm('Giant', .052, .168, .0195, sand, 196, 360);
  const moon = k.group('Moon arm', home, [0, 0, 0], [14, 0, 0]), spin = k.group('Moon turn', moon); k.wire('Moon rod', straight([.012, 0, 0], [.0245, 0, 0]), .0007, steel, spin); k.ball('Moon', .0042, ivory, spin, [.0265, 0, 0]); k.keys(spin, 'transform.r.1', [0, 0, 'linear'], [24, 2880, 'linear']);
  k.obj('Rings', 'mesh', { shape: 'lathe', closed: true, segs: 128, profile: [[.0245, -.0003], [.0365, -.0003], [.0365, .0003], [.0245, .0003]] }, brass, far, [0, 0, 0], [16, 0, 12]);
  k.light('Sun light', { type: 'point', pos: [0, .136, 0], color: [1, .80, .55], intensity: .055, size: .0235, shadow: false }); k.light('Evening window', { type: 'sun', dir: [.55, -.72, -.42], color: [.86, .91, 1], intensity: 1.1, size: .08 });
  return k.done();
}

/** What a person can begin with: [{id, name, about, make}]. make() gives a new, checked scene. The lamp is the first scene of the workspace, so it stays at the top. */
export const starts = [
  { id: 'lamp', name: 'Folding desk lamp', about: 'A lamp opens over your invitation and budget. Its arm is one curve that you can bend.', make: lamp },
  { id: 'invitation', name: 'Folding invitation', about: 'A card with foil arches opens on a desk. Your invitation is its inside page.', make: invitation },
  { id: 'budget', name: 'Paper budget', about: 'Paper blocks show what was spent, brass frames what was planned. Where a block stands above its frame, the plan was passed.', make: budget },
  { id: 'mirror', name: 'Bottle and mirror', about: 'A bottle turns on marble and the round mirror shows its other side. The reflection is a reversed copy: change both.', make: mirror },
  { id: 'vase', name: 'Sculpted vase', about: 'One smooth skin of Bezier patches turns in the light of a window.', make: vase },
  { id: 'puzzle', name: 'Puzzle cube', about: 'Solid shapes joined and cut from each other. It opens and shows its heart.', make: puzzle },
  { id: 'garden', name: 'Point garden', about: 'Trees, moss and reeds of colored points grow in a wooden tray.', make: garden },
  { id: 'orrery', name: 'Desk orrery', about: 'Planets on brass arms: groups inside groups, each with its own turn.', make: orrery },
];
