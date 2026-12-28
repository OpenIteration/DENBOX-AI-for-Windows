// Finishes, patterns and studio light for the 3D workspace. Everything is computed here from a seed; no picture is loaded.
// Colours of a finish are sRGB 0..1, a pattern is multiplied with the colour, light in an environment is linear.
import {clamp,mix,rng,srgbToLinear,linearToSrgb} from './math.mjs';

/** How a placed picture (place of a material: {x, y, sx, sy, turn} or null) is looked up: [a, b, c, d, e, f] with u' = a u + c v + e, v' = b u + d v + f. u runs to the right and v up, before the picture is turned over for the graphics chip.
 *  The point is taken back by x, y from the middle of the side, divided by sx, sy, turned back, and given back to the middle. */
export function placeMatrix(place) {
  if (!place) return [1, 0, 0, 1, 0, 0]; const { x = 0, y = 0, sx = 1, sy = 1, turn = 0 } = place, w = turn * Math.PI / 180, c = Math.cos(w), s = Math.sin(w), a = c / sx, b = -s / sx, k = s / sy, d = c / sy, p = .5 + x, q = .5 + y;
  return [a, b, k, d, .5 - a * p - k * q, .5 - b * p - d * q].map((v) => Math.abs(v) < 1e-15 ? 0 : v);
}
const F = (id, name, group, color, metal, rough, more = {}) => ({ id, name, group, color, metal, rough, ior: 1.5, emit: 0, brush: 0, through: 0, alpha: 1, double: false, map: null, ...more });
/** Metals: the colour is what they reflect head on. Everything else: the colour is the diffuse part and ior sets the shine. */
export const presets = [
  F('ivory', 'Warm ivory', 'Painted', [.93, .895, .82], 0, .42),
  F('graphite', 'Polished graphite', 'Metal', [.36, .36, .375], 1, .24),
  F('copper', 'Brushed copper', 'Metal', [.95, .70, .59], 1, .34, { map: 'brushed', brush: .6 }),
  F('brass', 'Brass', 'Metal', [.935, .815, .55], 1, .2),
  F('steel', 'Satin steel', 'Metal', [.79, .785, .77], 1, .38, { map: 'brushed', brush: .5 }),
  F('aluminium', 'Soft aluminium', 'Metal', [.91, .915, .915], 1, .52),
  F('mirror', 'Mirror', 'Metal', [.97, .965, .955], 1, .03),
  F('glass', 'Spectral glass', 'Clear', [.965, .985, .975], 0, .03, { ior: 1.52, alpha: .05, double: true }),
  F('amber', 'Amber glass', 'Clear', [.86, .55, .27], 0, .05, { ior: 1.52, alpha: .42, double: true }),
  F('frosted', 'Frosted insert', 'Clear', [.985, .94, .845], 0, .62, { ior: 1.49, alpha: .58, double: true }),
  F('paper', 'Paper', 'Natural', [.965, .95, .915], 0, .92, { ior: 1.45, double: true, map: 'paper' }),
  F('linen', 'Linen', 'Natural', [.88, .825, .73], 0, .95, { ior: 1.45, double: true, map: 'linen' }),
  F('felt', 'Olive felt', 'Natural', [.47, .475, .375], 0, 1, { ior: 1.4, map: 'felt' }),
  F('walnut', 'Walnut', 'Natural', [.52, .365, .26], 0, .46, { map: 'wood' }),
  F('oak', 'Pale oak', 'Natural', [.86, .74, .57], 0, .56, { map: 'wood' }),
  F('clay', 'Matte clay', 'Natural', [.75, .5, .4], 0, .94, { map: 'clay' }),
  F('marble', 'Marble', 'Natural', [.95, .94, .92], 0, .16, { map: 'marble' }),
  F('porcelain', 'Porcelain', 'Painted', [.94, .935, .915], 0, .1),
  F('lacquer', 'Midnight lacquer', 'Painted', [.105, .14, .215], 0, .08, { ior: 1.55 }),
  F('rubber', 'Soft rubber', 'Painted', [.17, .165, .16], 0, .8),
  F('glow', 'Warm light', 'Light', [1, .87, .7], 0, .6, { emit: 2 }),
];
/** A copy of one finish without the parts that only the list needs, ready for the materials of a scene. */
export function finish(id) {
  const p = presets.find((x) => x.id === id); if (!p) throw new Error(`There is no finish called ${String(id).slice(0, 40)}.`);
  const { id: _, group, ...m } = p; return { ...m, color: [...p.color], wrap: 'repeat', filter: 'mip' };
}

export const textures = [
  { id: 'paper', name: 'Paper fibre' }, { id: 'brushed', name: 'Brushed metal' }, { id: 'wood', name: 'Wood grain' }, { id: 'linen', name: 'Linen weave' },
  { id: 'felt', name: 'Felt' }, { id: 'clay', name: 'Fired clay' }, { id: 'marble', name: 'Marble veins' }, { id: 'checker', name: 'Checkerboard' }, { id: 'grid', name: 'Numbered grid' },
];
/** The two greys of the checkerboard, for checks of zoom and export: the first square at the top left is the light one. */
export const CHECKER = { squares: 8, light: [236, 236, 236], dark: [52, 52, 52] };

// ---- Patterns. Each one repeats without a seam because every lattice, stroke and thread count wraps around.
const wrap = (i, n) => ((i % n) + n) % n, soft = (a, b, x) => { const t = clamp((x - a) / (b - a)); return t * t * (3 - 2 * t); };
function spline(n, f) {
  const at = new Int32Array(n * 4), w = new Float32Array(n * 4);
  for (let x = 0; x < n; x++) { const p = (x + .5) / n * f - .5, i = Math.floor(p), t = p - i, s = 1 - t, k = x * 4; for (let j = 0; j < 4; j++) at[k + j] = wrap(i - 1 + j, f); w[k] = s * s * s / 6; w[k + 1] = (4 - 6 * t * t + 3 * t * t * t) / 6; w[k + 2] = (4 - 6 * s * s + 3 * s * s * s) / 6; w[k + 3] = t * t * t / 6; }
  return { at, w };
}
/** Smooth noise around 0, about -1..1, with fx by fy bumps. Two passes, so that a big picture costs little. */
function noise(n, fx, fy, r) {
  fx = Math.max(1, Math.min(n, Math.round(fx))); fy = Math.max(1, Math.min(n, Math.round(fy)));
  const X = spline(n, fx), Y = spline(n, fy), rows = new Float32Array(fy * n), out = new Float32Array(n * n), line = new Float32Array(fx);
  for (let j = 0; j < fy; j++) { for (let i = 0; i < fx; i++) line[i] = (r() * 2 - 1) * 1.7; for (let x = 0, k = 0; x < n; x++, k += 4) rows[j * n + x] = line[X.at[k]] * X.w[k] + line[X.at[k + 1]] * X.w[k + 1] + line[X.at[k + 2]] * X.w[k + 2] + line[X.at[k + 3]] * X.w[k + 3]; }
  for (let y = 0; y < n; y++) { const k = y * 4, a = Y.at[k] * n, b = Y.at[k + 1] * n, c = Y.at[k + 2] * n, d = Y.at[k + 3] * n, p = Y.w[k], q = Y.w[k + 1], s = Y.w[k + 2], t = Y.w[k + 3], o = y * n; for (let x = 0; x < n; x++) out[o + x] = rows[a + x] * p + rows[b + x] * q + rows[c + x] * s + rows[d + x] * t; }
  return out;
}
function cloud(n, f, octaves, r, keep = .5) {
  const out = new Float32Array(n * n); let k = 1, sum = 0;
  for (let i = 0; i < octaves && f <= n; i++, f *= 2, k *= keep) { const a = noise(n, f, f, r); for (let j = 0; j < a.length; j++) out[j] += a[j] * k; sum += k; }
  for (let j = 0; j < out.length; j++) out[j] /= sum || 1; return out;
}
/** Short bent hairs, each one a soft line that goes on at the other side when it leaves the picture. */
function hairs(n, count, long, r, bend = .12) {
  const out = new Float32Array(n * n);
  for (let i = 0; i < count; i++) {
    let x = r() * n, y = r() * n, a = r() * Math.PI * 2, turn = (r() - .5) * bend; const steps = Math.max(2, Math.round(long * (.4 + r()))), k = (r() < .5 ? -1 : 1) * (.4 + r() * .6);
    for (let s = 0; s < steps; s++) {
      x += Math.cos(a); y += Math.sin(a); a += turn; if (r() < .06) turn = (r() - .5) * bend;
      const ix = Math.floor(x), iy = Math.floor(y), fx = x - ix, fy = y - iy, x0 = wrap(ix, n), x1 = wrap(ix + 1, n), y0 = wrap(iy, n) * n, y1 = wrap(iy + 1, n) * n, v = k * Math.sin(Math.PI * (s + .5) / steps);
      out[y0 + x0] += v * (1 - fx) * (1 - fy); out[y0 + x1] += v * fx * (1 - fy); out[y1 + x0] += v * (1 - fx) * fy; out[y1 + x1] += v * fx * fy;
    }
  }
  return out;
}
/** Reads a picture of numbers between its dots, around the edges. */
function read(a, n, x, y) { const i = Math.floor(x), j = Math.floor(y), s = x - i, t = y - j, x0 = wrap(i, n), x1 = wrap(i + 1, n), y0 = wrap(j, n) * n, y1 = wrap(j + 1, n) * n; return mix(mix(a[y0 + x0], a[y0 + x1], s), mix(a[y1 + x0], a[y1 + x1], s), t); }

// Letters as strokes: x 0..1, y 0..1.4 downwards.
const bow = (x, y, rx, ry, from, to) => Array.from({ length: 19 }, (_, i) => { const a = (from + (to - from) * i / 18) * Math.PI / 180; return [x + rx * Math.cos(a), y + ry * Math.sin(a)]; });
const six = [bow(.5, .96, .42, .42, 0, 360), Array.from({ length: 13 }, (_, i) => { const t = i / 12, s = 1 - t; return [s * s * .74 + 2 * s * t * .13 + t * t * .08, s * s * .02 + 2 * s * t * .42 + t * t * .96]; })];
const GLYPHS = {
  0: [bow(.5, .7, .42, .68, 0, 360)], 1: [[[.2, .3], [.56, .02], [.56, 1.38]]], 2: [[...bow(.5, .42, .4, .4, 190, 395), [.08, 1.38], [.94, 1.38]]],
  3: [bow(.46, .37, .36, .35, 200, 450), bow(.46, 1.05, .42, .33, 270, 520)], 4: [[[.72, 1.38], [.72, .02], [.06, .95], [.98, .95]]], 5: [[[.86, .02], [.24, .02], ...bow(.48, .93, .42, .45, 225, 500)]],
  6: six, 7: [[[.06, .02], [.92, .02], [.36, 1.38]]], 8: [bow(.5, .37, .34, .35, 0, 360), bow(.5, 1.05, .42, .33, 0, 360)], 9: six.map((l) => l.map(([x, y]) => [1 - x, 1.4 - y])),
  '+': [[[.08, .7], [.92, .7]], [[.5, .28], [.5, 1.12]]], '-': [[[.1, .7], [.9, .7]]], X: [[[.05, .02], [.95, 1.38]], [[.95, .02], [.05, 1.38]]], Y: [[[.05, .02], [.5, .72], [.95, .02]], [[.5, .72], [.5, 1.38]]], Z: [[[.08, .02], [.92, .02], [.08, 1.38], [.94, 1.38]]],
};
/** Draws strokes into a picture of how much each dot is covered. */
function ink(cover, n, lines, wide) {
  for (const l of lines) for (let i = 1; i < l.length; i++) {
    const [ax, ay] = l[i - 1], [bx, by] = l[i], dx = bx - ax, dy = by - ay, q = dx * dx + dy * dy || 1, pad = wide + 1;
    for (let y = Math.max(0, Math.floor(Math.min(ay, by) - pad)); y <= Math.min(n - 1, Math.max(ay, by) + pad); y++) for (let x = Math.max(0, Math.floor(Math.min(ax, bx) - pad)); x <= Math.min(n - 1, Math.max(ax, bx) + pad); x++) {
      const t = clamp(((x + .5 - ax) * dx + (y + .5 - ay) * dy) / q), c = clamp(wide - Math.hypot(x + .5 - ax - dx * t, y + .5 - ay - dy * t) + .5), k = y * n + x; if (c > cover[k]) cover[k] = c; }
  }
}
function write(cover, n, text, cx, cy, high, wide) { const s = high / 1.4, step = s * 1.32, left = cx - (step * (text.length - 1) + s) / 2; [...text].forEach((c, i) => ink(cover, n, (GLYPHS[c] || []).map((l) => l.map(([x, y]) => [left + step * i + x * s, cy - high / 2 + y * s])), wide)); }

const PAINT = {
  paper(n, r, put) {
    const form = cloud(n, 4, 4, r, .62), grain = noise(n, n / 2, n / 2, r), fine = hairs(n, n * n / 110, n / 18, r), long = hairs(n, n * n / 1500, n / 7, r, .05);
    for (let i = 0; i < n * n; i++) { const v = .955 + form[i] * .016 + grain[i] * .011 + clamp(fine[i], -1.5, 1.5) * .009 + clamp(long[i], -1, 1) * .016; put(i, v, v * .997 - .001, v * .988 - .003); }
  },
  brushed(n, r, put) {
// Only hairlines, each as thin as a dot and faint: broad or dark stripes on a turned part read as the grain of wood. The long shine across them comes from "brush".
    const a = noise(n, 3, n, r), b = noise(n, 9, n, r), c = noise(n, 30, n, r);
    for (let i = 0; i < n * n; i++) { const v = .972 + a[i] * .013 + b[i] * .012 + c[i] * .008; put(i, v, v, v); }
  },
  // A flat sawn board: the rings are cut at a slant, so they run along u and close into long arches here and there.
  wood(n, r, put) {
    const rings = 26, arch = noise(n, 1, 3, r), bend = noise(n, 2, 2, r), sway = noise(n, 4, 9, r), small = noise(n, 14, 40, r), fibre = noise(n, n / 40, n / 2, r), long = noise(n, 4, n / 4, r), pores = noise(n, n / 26, n / 1.7, r), broad = noise(n, 2, 5, r), fade = noise(n, 5, 12, r), tone = Array.from({ length: rings }, () => r());
    for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) {
      const i = y * n + x, p = (y + .5) / n * rings + arch[i] * 2.6 + bend[i] * 2.7 + sway[i] * .3 + small[i] * .07, ring = Math.floor(p), t = p - ring, here = mix(tone[wrap(ring, rings)], tone[wrap(ring + 1, rings)], soft(.8, 1, t));
      const late = (soft(.1, .8, t) * .3 + soft(.56, .84, t) * .7) * (1 - soft(.88, 1, t)), open = soft(.42, .95, pores[i]) * (.45 + .55 * (1 - Math.abs(t * 2 - 1)));
      const dark = late * (.06 + here * .1) * (1 + fade[i] * .4) + (here - .5) * .03 + broad[i] * .035 - fibre[i] * .022 - long[i] * .03 + open * .13, v = .915 - dark; put(i, v + .022, v - dark * .16, v - .026 - dark * .34);
    }
  },
  linen(n, r, put) {
    const threads = Math.max(2, Math.round(n / 18) * 2), one = () => Array.from({ length: threads }, () => [(r() - .5) * .07, .46 + r() * .06]), over = one(), up = one(), slubX = noise(n, 9, threads, r), slubY = noise(n, threads, 9, r), hair = hairs(n, n * n / 260, 9, r, .3), grain = noise(n, n, n, r);
    for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) {
      const i = y * n + x, u = (x + .5) / n * threads, v = (y + .5) / n * threads, a = Math.floor(u), b = Math.floor(v), s = u - a - .5, t = v - b - .5, flat = (a + b) % 2 === 0;
      const h1 = 1 - Math.pow(Math.abs(t) / (over[b][1] + slubX[i] * .05), 2.4), h2 = 1 - Math.pow(Math.abs(s) / (up[a][1] + slubY[i] * .05), 2.4), z1 = h1 * .5 + (flat ? 1 : -1) * Math.cos(s * Math.PI) * .5, z2 = h2 * .5 + (flat ? -1 : 1) * Math.cos(t * Math.PI) * .5, top = z1 > z2, h = top ? h1 : h2;
      const twist = Math.sin((top ? s * 2 + t * 1.6 : t * 2 + s * 1.6) * Math.PI * 2) * .018, k = h <= 0 ? .62 : .69 + .235 * Math.pow(h, .6) * (.72 + .28 * clamp(Math.max(z1, z2))) + (top ? over[b][0] + slubX[i] * .03 : up[a][0] + slubY[i] * .03) + twist, c = clamp(k + clamp(hair[i], -1, 1) * .03 + grain[i] * .018, .4, .985); put(i, c, c * .994, c * .975);
    }
  },
  felt(n, r, put) {
    const form = cloud(n, 5, 4, r, .6), a = hairs(n, n * n / 26, n / 20, r, .34), b = hairs(n, n * n / 190, n / 11, r, .22), grain = noise(n, n / 2, n / 2, r);
    for (let i = 0; i < n * n; i++) { const v = .83 + form[i] * .035 + clamp(a[i], -2, 2) * .042 + clamp(b[i], -1.4, 1.4) * .05 + grain[i] * .02; put(i, v, v * .996, v * .976); }
  },
  clay(n, r, put) {
    const form = cloud(n, 3, 5, r, .55), grain = noise(n, n / 2, n / 2, r), grit = noise(n, n / 3.4, n / 3.4, r), warm = noise(n, 6, 6, r);
    for (let i = 0; i < n * n; i++) { const v = .91 + form[i] * .05 + grain[i] * .028 - soft(.7, 1.15, grit[i]) * .12 + soft(.8, 1.2, -grit[i]) * .045; put(i, v, v - warm[i] * .008, v - warm[i] * .012 - .016); }
  },
  // Veins run on a slant: a stripe that repeats once or twice across the picture, bent by coarse and fine noise. They swell, thin out and stop.
  marble(n, r, put) {
    const big = cloud(n, 2, 3, r, .45), mid = cloud(n, 5, 6, r, .56), side = cloud(n, 3, 6, r, .55), fog = cloud(n, 2, 5, r, .55), force = cloud(n, 3, 3, r), thin = cloud(n, 4, 3, r), T = Math.PI * 2;
    const line = (a, wide) => Math.exp(-Math.abs(a) / wide);
    for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) {
      const i = y * n + x, u = x / n, w = y / n, bend = big[i] * 2.3 + mid[i] * .85, a = Math.sin(T * (u + w) * .5 * 2 + bend) , b = Math.sin(T * (2 * u - w) + side[i] * 3.4 + 1.3), c = Math.sin(T * (u - 2 * w) + side[i] * 2.6 - mid[i] * 1.7);
      const k = clamp(.5 + force[i] * 1.7), q = clamp(thin[i] * 2.1 + .12), m = clamp(.05 - thin[i] * 2.1), vein = line(a, .012 + .022 * k) * (.1 + .3 * k) + line(a, .16) * .1 * k + line(b, .011) * .17 * q + line(b, .1) * .035 * q + line(c, .009) * .13 * m, v = .972 - vein - Math.max(0, fog[i]) * .075;
      put(i, v, v + vein * .01 - .002, v + vein * .035 - .008);
    }
  },
  checker(n, r, put) { for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) { const c = (Math.floor(x * 8 / n) + Math.floor(y * 8 / n)) % 2 ? CHECKER.dark : CHECKER.light; put(y * n + x, c[0] / 255, c[1] / 255, c[2] / 255); } },
  // 1 is at the top left and the numbers go to the right and down. The two arrows show where u and v grow.
  grid(n, r, put) {
    const c = n / 8, cover = new Float32Array(n * n), big = Math.max(.5, c * .034); for (let j = 0; j < 8; j++) for (let i = 0; i < 8; i++) write(cover, n, String(j * 8 + i + 1), (i + .5) * c, (j + .53) * c, c * .38, big);
    const arrow = new Float32Array(n * n), m = c * .13; ink(arrow, n, [[[m, m], [c * .8, m]], [[c * .68, m * .35], [c * .82, m], [c * .68, m * 1.65]], [[m, m], [m, c * .8]], [[m * .35, c * .68], [m, c * .82], [m * 1.65, c * .68]]], Math.max(.5, c * .02));
    const A = [.955, .93, .875], B = [.86, .60, .47], C = [.47, .60, .64];
    for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) {
      const i = y * n + x, u = x / c, v = y / c, a = Math.floor(u), b = Math.floor(v), odd = (a + b) % 2, rim = Math.min(u - a, 1 - (u - a), v - b, 1 - (v - b)) * c < Math.max(.5, c * .012) ? 1 : 0, k = odd ? .1 : .34;
      const o = [0, 1, 2].map((q) => { const tint = mix(mix(A[q], B[q], a / 7 * k * 2), C[q], b / 7 * k * 1.6), base = mix(tint, .42, rim * .5); return mix(mix(base, [.2, .19, .19][q], cover[i]), [.72, .27, .16][q], arrow[i]); }); put(i, o[0], o[1], o[2]);
    }
  },
};
/** A square picture that repeats: {w,h,rgba}, first row on top. width, height and data are the same thing under the names of ImageData. */
export function texture(name, size = 512, seed = 1) {
  if (!Object.hasOwn(PAINT, name)) throw new Error(`There is no pattern called ${String(name).slice(0, 40)}.`);
  const n = Math.round(clamp(Number.isFinite(size) ? size : 512, 8, 2048)), rgba = new Uint8Array(n * n * 4), byte = (x) => x <= 0 ? 0 : x >= 1 ? 255 : Math.round(x * 255);
  PAINT[name](n, rng((seed >>> 0) + name.length * 7919 + name.charCodeAt(0)), (i, a, b, c) => { i *= 4; rgba[i] = byte(a); rgba[i + 1] = byte(b); rgba[i + 2] = byte(c); rgba[i + 3] = 255; });
  return { name, w: n, h: n, rgba, width: n, height: n, data: rgba };
}

// ---- Light around the scene.
export const environments = [
  { id: 'softbox', name: 'Soft box', about: 'A wide soft light over the left shoulder and a thin one at the right.' },
  { id: 'window', name: 'Window', about: 'Daylight from a tall window at the left of a warm room.' },
  { id: 'evening', name: 'Evening', about: 'A lamp at the right of a dim room and the last blue light in the window.' },
  { id: 'neutral', name: 'Neutral', about: 'Even grey light without a tint, to judge colours.' },
  { id: 'directions', name: 'Labelled directions', about: 'Six named sides, to check the sky and reflections. Readable in the sky, reversed in a mirror.' },
];
/** The direction through a dot of a side; s and t from -1 to 1, t downwards. Sides: +x -x +y -y +z -z. */
export function faceDirection(face, s, t) { return [[1, -t, -s], [-1, -t, s], [s, 1, t], [s, -1, -t], [s, -t, 1], [-s, -t, -1]][face]; }
/** A flat lamp seen from the middle: 0 outside, 1 inside. at: where it hangs, half: half its size at distance |at|. Also gives the place on it. */
function lamp(at, half, edge) {
  const l = Math.hypot(...at), z = at.map((x) => x / l), h = Math.hypot(z[2], z[0]) || 1, x = [z[2] / h, 0, -z[0] / h], y = [z[1] * x[2], z[2] * x[0] - z[0] * x[2], -z[1] * x[0]], w = half[0] / l, v = half[1] / l;
  return (d, spot) => { const k = d[0] * z[0] + d[1] * z[1] + d[2] * z[2]; if (k <= 0) return 0; const a = (d[0] * x[0] + d[2] * x[2]) / k, b = (d[0] * y[0] + d[1] * y[1] + d[2] * y[2]) / k; if (spot) { spot[0] = a / w; spot[1] = b / v; } return (1 - soft(-edge, edge, Math.abs(a) - w)) * (1 - soft(-edge, edge, Math.abs(b) - v)); };
}
/** Where a look from inside a room hits its walls. half: the distances to the walls. Gives the side and the place, and how close a corner is. */
function room(d, low, high, out) {
  let t = Infinity, side = 0; for (let k = 0; k < 3; k++) if (d[k]) { const q = (d[k] > 0 ? high[k] : low[k]) / d[k]; if (q < t) { t = q; side = k * 2 + (d[k] > 0 ? 0 : 1); } }
  let near = Infinity; const p = out.p; for (let k = 0; k < 3; k++) { p[k] = d[k] * t; if (k !== side >> 1) near = Math.min(near, p[k] - low[k], high[k] - p[k]); } out.side = side; out.corner = 1 - .34 * Math.exp(-near * 2.6); return out;
}
const add = (c, k, r, g, b) => { c[0] += k * r; c[1] += k * g; c[2] += k * b; }, set = (c, k, r, g, b) => { c[0] = mix(c[0], r, k); c[1] = mix(c[1], g, k); c[2] = mix(c[2], b, k); };
const LIGHT = {
  softbox(edge) {
    const key = lamp([-.72, .8, .42], [.58, .4], .012 + edge), strip = lamp([.98, .32, -.1], [.085, .62], .01 + edge), back = lamp([-.15, .42, -1], [.8, .05], .012 + edge), q = [0, 0];
    return { mean: .52, at(d, c) {
      const y = d[1], up = soft(-.1, .95, y), floor = soft(.16, -.62, y); c[0] = mix(.31, .47, up); c[1] = mix(.285, .45, up); c[2] = mix(.25, .43, up); set(c, floor, .17, .145, .12); set(c, soft(-.45, -1, y) * .6, .105, .088, .072);
      const near = Math.max(0, d[0] * -.62 + y * .69 + d[2] * .37); add(c, near ** 5, .34, .31, .27);
      let k = key(d, q); if (k) { const f = 1 - .3 * (q[0] * q[0] + q[1] * q[1]) * .5; set(c, k, 7.4 * f, 7 * f, 6.35 * f); } k = strip(d, q); if (k) { const f = 1 - .35 * q[1] * q[1]; set(c, k, 3.1 * f, 3.3 * f, 3.55 * f); } k = back(d); if (k) set(c, k, 1.7, 1.52, 1.3);
    } };
  },
  window(edge) {
    const at = { p: [0, 0, 0] }, low = [-1.7, -.85, -2.4], high = [2.6, 1.75, 2.1], e = .015 + edge * 2;
    const pane = (z, y) => { const a = (z + 1.15) / 1.9, b = (y + .1) / 1.55; if (a < -.05 || a > 1.05 || b < -.05 || b > 1.05) return 0; const bar = (v, n, thick, size) => { const q = v * n - Math.round(v * n); return soft(thick - e, thick + e, Math.abs(q) / n * size); }; return bar(a, 2, .035, 1.9) * bar(b, 3, .026, 1.55) * soft(0, .02, a) * soft(1, .98, a) * soft(0, .02, b) * soft(1, .98, b); };
    return { mean: .55, at(d, c) {
      const { p, side, corner } = room(d, low, high, at), far = 1 / (1 + .28 * ((p[0] - low[0]) ** 2 + (p[1] - .7) ** 2 * .5 + (p[2] + .2) ** 2 * .6));
      if (side === 3) { const plank = .92 + .08 * Math.sin(Math.floor((p[2] + 9) * 5) * 12.99); c[0] = .27 * plank; c[1] = .185 * plank; c[2] = .118 * plank; } else if (side === 2) { c[0] = .62; c[1] = .59; c[2] = .54; } else if (side === 1) { c[0] = .3; c[1] = .275; c[2] = .24; } else { c[0] = .58; c[1] = .525; c[2] = .445; }
      const k = (.35 + 1.15 * (side === 1 ? .35 : far)) * corner; c[0] *= k; c[1] *= k; c[2] *= k;
      if (side === 1) { const w = pane(p[2], p[1]); if (w) { const h = clamp((p[1] + .1) / 1.55), tree = soft(.3, .22, h + .045 * Math.sin(p[2] * 9) + .02 * Math.sin(p[2] * 23)); set(c, w, mix(5.8, 5, h), mix(5.75, 5.45, h), mix(5.3, 6.2, h)); set(c, w * tree * .8, 1.5, 1.65, 1.2); } }
      if (side === 3) { const back = (p[0] - low[0]) * 1.05 - .35, w = pane(p[2] - back * .3, back - .1); add(c, w, 1.05, .74, .44); }
    } };
  },
  evening(edge) {
    const at = { p: [0, 0, 0] }, low = [-2.2, -.8, -2], high = [1.9, 1.7, 2.3], bulb = [1.3, .62, .1], bl = Math.hypot(...bulb), b = bulb.map((x) => x / bl), dusk = lamp([-.95, .4, -2], [.62, .72], .012 + edge);
    return { mean: .24, at(d, c) {
      const { p, side, corner } = room(d, low, high, at), r2 = (p[0] - bulb[0]) ** 2 + (p[1] - bulb[1]) ** 2 + (p[2] - bulb[2]) ** 2, warm = .44 / (.22 + r2) * corner;
      if (side === 3) { c[0] = .05; c[1] = .038; c[2] = .032; add(c, warm, .19, .112, .06); } else { c[0] = .055; c[1] = .056; c[2] = .068; add(c, warm, .62, .41, .245); }
      const w = dusk(d); if (w && side !== 2) { const h = clamp(p[1] / 1.7 + .25); set(c, w, mix(1.15, .2, h), mix(.72, .36, h), mix(.55, .78, h)); if (Math.abs(p[0] / p[2] - .475) < .012 + edge) set(c, .85, .04, .036, .035); }
      const l = Math.hypot(...d), a = (d[0] * b[0] + d[1] * b[1] + d[2] * b[2]) / l, angle = Math.acos(clamp(a, -1, 1)); add(c, Math.exp(-angle * 7), .72, .46, .24); const q = 1 - soft(.15 - edge, .15 + edge, angle); if (q) { const f = 1 - .4 * (angle / .15) ** 2; set(c, q, 14.4 * f, 10.2 * f, 6.2 * f); }
    } };
  },
  neutral(edge) {
    const top = lamp([-.35, 1, .3], [.62, .5], .09 + edge);
    return { mean: .55, at(d, c) { const l = Math.hypot(...d), y = d[1] / l, v = mix(.36, .56, soft(-.25, 1, y)) - .2 * soft(.05, -.8, y) + top(d) * 2.7; c[0] = c[1] = c[2] = v; } };
  },
};
/** Six sides of linear light {size,faces,name,mean}: rows from the top, order +x -x +y -y +z -z. mean is the average colour around the scene. sky: three colours for a renderer that paints its own studio. */
export function environment(name, size = 128, seed = 1) {
  const n = Math.round(clamp(Number.isFinite(size) ? size : 128, 8, 1024)), known = environments.some((e) => e.id === name); if (!known) throw new Error(`There is no light set called ${String(name).slice(0, 40)}.`);
  const faces = [], c = [0, 0, 0], d = [0, 0, 0];
  if (name === 'directions') {
    const tint = [[.86, .47, .37], [.93, .73, .62], [.62, .73, .52], [.40, .50, .36], [.45, .60, .68], [.71, .80, .84]];
    tint.forEach((rgb, f) => { const cover = new Float32Array(n * n), a = new Float32Array(n * n * 3), base = srgbToLinear(rgb), m = n * .06; write(cover, n, ['+X', '-X', '+Y', '-Y', '+Z', '-Z'][f], n / 2, n * .56, n * .3, Math.max(.6, n * .02)); ink(cover, n, [[[m, m], [n - m, m], [n - m, n - m], [m, n - m], [m, m]], [[n * .43, n * .25], [n / 2, n * .17], [n * .57, n * .25]]], Math.max(.5, n * .007)); for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) for (let k = 0; k < 3; k++) a[(y * n + x) * 3 + k] = mix(base[k], .028, cover[y * n + n - 1 - x]); faces.push(a); });
  } else {
    const { at } = LIGHT[name](1.2 / n);
    for (let f = 0; f < 6; f++) { const a = new Float32Array(n * n * 3); for (let y = 0, i = 0; y < n; y++) for (let x = 0; x < n; x++, i += 3) { const s = (x + .5) / n * 2 - 1, t = (y + .5) / n * 2 - 1, w = faceDirection(f, s, t); d[0] = w[0]; d[1] = w[1]; d[2] = w[2]; if (name === 'softbox') { const l = Math.hypot(d[0], d[1], d[2]); d[0] /= l; d[1] /= l; d[2] /= l; } at(d, c); a[i] = c[0]; a[i + 1] = c[1]; a[i + 2] = c[2]; } faces.push(a); }
  }
  // The same amount of light in every set, dimmer in the evening, so that a change of light needs no change of exposure.
  const sum = [0, 0, 0], third = [[0, 0, 0], [0, 0, 0], [0, 0, 0]], weights = [0, 0, 0]; let total = 0;
  const each = (go) => faces.forEach((a, f) => { for (let y = 0, i = 0; y < n; y++) for (let x = 0; x < n; x++, i += 3) { const s = (x + .5) / n * 2 - 1, t = (y + .5) / n * 2 - 1; go(a, i, f, (1 + s * s + t * t) ** -1.5, t); } });
  each((a, i, f, w, t) => { const k = f === 2 ? 0 : f === 3 ? 2 : 1; total += w; weights[k] += w; for (let q = 0; q < 3; q++) { sum[q] += a[i + q] * w; third[k][q] += Math.min(a[i + q], 1) * w; } });
  const bright = (sum[0] * .2126 + sum[1] * .7152 + sum[2] * .0722) / total, gain = name === 'directions' ? 1 : LIGHT[name](0).mean / bright; if (gain !== 1) for (const a of faces) for (let i = 0; i < a.length; i++) a[i] *= gain;
  const col = (k) => third[k].map((x) => x / weights[k] * gain); return { name, size: n, faces, mean: sum.map((x) => x / total * gain), sky: { top: col(0), side: col(1), low: col(2) } };
}
/** The same six sides as 8-bit sRGB pictures {width,height,data}, for a renderer that takes only those. Light above 1 is cut off. */
export function environmentPictures(env, exposure = 1) {
  return env.faces.map((a) => { const n = env.size, data = new Uint8Array(n * n * 4); for (let i = 0, k = 0; i < a.length; i += 3, k += 4) { for (let q = 0; q < 3; q++) data[k + q] = Math.round(linearToSrgb(clamp(a[i + q] * exposure)) * 255); data[k + 3] = 255; } return { width: n, height: n, data }; });
}
