// A small table as a still life of paper and glass that can be measured: bars, stacked bars, lines and a ring. Everything is an ordinary part of a scene, so it can be edited like any other.
// Kept true: every length starts at zero, both versions share one scale, marks stand in one plane, and a long lens far away looks at that plane (see evenness).
// While a chart moves from one version to the next no number is shown, because what lies between two versions is not data.
//
// table   {title, currency, labels:[text], series:[{name, values:[number | numeric text | null]}]}   or, for one chart of two versions,
//         {title, currency, labels, versions:[{name:'16 guests', series:[...]}, {name:'24 guests', series:[...]}]}     artifact: name for a link
// currency   'EUR', '€' or {code, sign, places}, as in linked_core.py. A value that is null has no mark; it is never drawn as zero.
import { mesh } from './mesh.mjs';
import { texture } from './looks.mjs';
import { emptyScene, makeAsset, packMesh, validateScene } from './model.mjs';
import { encodePNG } from './codec.mjs';
import { contrast, inkOn, label } from './paper.mjs';
import { RAD, clamp, dot, norm, sub } from './math.mjs';

export const CHART_KINDS = [
  { id: 'bars', name: 'Bars', about: 'Compare amounts side by side.' }, { id: 'stacked', name: 'Stacked bars', about: 'Parts that add up to a total.' },
  { id: 'line', name: 'Line ribbon', about: 'How something moves along an order, such as guests or months.' }, { id: 'ring', name: 'Ring', about: 'Shares of one whole.' },
];
export const CHART_LIMITS = Object.freeze({ labels: 12, series: 4, stacked: 8, ring: 8, versions: 2, marks: 32 });
/** Colours of the series in their order, light and dark. Neighbours stay apart with the common kinds of colour blindness; names stand beside them all the same. */
export const CHART_COLORS = Object.freeze({ light: ['#34639f', '#c4521f', '#0f8369', '#a8720c', '#b34a7c', '#467a28', '#6f52b8', '#a93a36'], dark: ['#4c86d0', '#e2703c', '#2ba58c', '#c98f22', '#d5608f', '#5a9e36', '#9581e0', '#dd5f58'] });
export const CHART_THEMES = Object.freeze({
  ivory: { wall: '#e4e0d9', table: '#d7d1c7', plinth: '#f4eee3', tag: '#fdf9f1', ink: '#2a2320', muted: '#62564a', line: '#8d7c66', edge: '#cbbda5' },
  white: { wall: '#eceae5', table: '#dcd9d2', plinth: '#faf9f6', tag: '#ffffff', ink: '#22201f', muted: '#5b5752', line: '#8f8a82', edge: '#cfcac1' },
  kraft: { wall: '#ccb595', table: '#b89e7b', plinth: '#ead6b6', tag: '#f6e8cf', ink: '#241a12', muted: '#4f3d2a', line: '#7b603e', edge: '#ae936c' },
  night: { wall: '#343c50', table: '#262d3e', plinth: '#3a4359', tag: '#38415a', ink: '#f7efdf', muted: '#c9c6bf', line: '#7d879c', edge: '#5b6783', dark: true },
});
const WORDS = { none: '–', total: 'in total', glass: (n) => `Glass: ${n}`, net: (n) => `net ${n}` };

// ---- The table ----
const refuse = (why) => { throw new Error(why); }, need = (ok, why) => ok || refuse(why);
const said = (x, max = 60) => { const t = String(x ?? '').replace(/[\u0000-\u001f\u007f-\u009f\u2028-\u202e\u2066-\u2069\ufeff]+/g, ' ').replace(/\s+/g, ' ').trim(), l = [...t]; return l.length > max ? l.slice(0, max - 1).join('') + '…' : t; };
function amount(x, where) {
  if (x === null || x === undefined || x === '') return null;
  const n = typeof x === 'number' ? x : typeof x === 'string' && /^\s*[-+]?(\d+\.?\d*|\.\d+)\s*$/.test(x) ? Number(x) : NaN; need(Number.isFinite(n) && Math.abs(n) <= 1e12, `${where} is not a number that can be drawn.`); return n + 0;
}
const SIGNS = { EUR: '€', USD: '$', GBP: '£', INR: '₹', JPY: '¥', NPR: 'Rs' };
/** The number as people read it. The same rules as money() in linked_core.py: whole amounts without decimals. */
export function moneyText(value, currency) {
  const c = typeof currency === 'string' ? { code: currency, sign: SIGNS[currency] } : currency || {}, places = Number.isInteger(c.places) ? clamp(c.places, 0, 4) : 2, a = Math.abs(value);
  const lost = a > 0 && a < (c.sign || c.code ? .5 * 10 ** -places : .001), text = a.toLocaleString('en-US', lost ? { maximumSignificantDigits: 3 } : a === Math.round(a) ? { maximumFractionDigits: 0 } : c.sign || c.code ? { minimumFractionDigits: places, maximumFractionDigits: places } : { maximumFractionDigits: 4 }), sign = said(c.sign || c.code || '', 6);
  return (value < 0 ? '−' : '') + sign + (/\p{L}$/u.test(sign) ? ' ' : '') + text;
}
/** A checked copy of the table with versions of the same shape, or a sentence that says what is wrong. */
export function readTable(data, kind = 'bars') {
  need(data && typeof data === 'object', 'There is no table to draw.'); need(CHART_KINDS.some((k) => k.id === kind), `There is no chart called ${said(kind, 20)}. There is ${CHART_KINDS.map((k) => k.id).join(', ')}.`);
  const labels = (Array.isArray(data.labels) ? data.labels : []).map((l, i) => said(l) || `Row ${i + 1}`), most = kind === 'ring' ? CHART_LIMITS.ring : CHART_LIMITS.labels; need(labels.length, 'The table has no rows.');
  need(labels.length <= most, `This chart can show up to ${most} rows; the table has ${labels.length}. Choose the rows that matter most.`);
  const raw = Array.isArray(data.versions) && data.versions.length ? data.versions : [{ name: data.version || '', series: data.series }]; need(raw.length <= CHART_LIMITS.versions, 'A chart can move between two versions, not more.');
  const versions = raw.map((v, i) => ({ name: said(v?.name, 30) || (raw.length > 1 ? `Version ${i + 1}` : ''), series: (Array.isArray(v?.series) ? v.series : []).map((s, k) => {
    const name = said(s?.name, 40) || `Series ${k + 1}`, list = Array.isArray(s) ? s : s?.values; need(Array.isArray(list) && list.length === labels.length, `"${name}" needs one value for each of the ${labels.length} rows.`);
    return { name, values: list.map((x, j) => amount(x, `"${name}", ${labels[j]}`)) }; }) }));
  const names = versions[0].series.map((s) => s.name), top = kind === 'stacked' ? CHART_LIMITS.stacked : CHART_LIMITS.series; need(names.length, 'The table has no values.');
  need(names.length <= top, `This chart can show up to ${top} series; the table has ${names.length}.`); need(kind !== 'ring' || names.length === 1, 'A ring shows one series. Choose one of them.');
  for (const v of versions) need(v.series.length === names.length && v.series.every((s, i) => s.name === names[i]), 'Both versions need the same series in the same order.');
  need(labels.length * names.length <= CHART_LIMITS.marks, `This chart can show up to ${CHART_LIMITS.marks} values; the table has ${labels.length * names.length}.`);
  need(kind !== 'line' || labels.length > 1, 'A line needs at least two rows.');
  if (kind === 'ring') for (const v of versions) { const l = v.series[0].values; need(l.every((x) => x === null || x >= 0), 'A ring shows parts of a whole, so it cannot show a value below zero. Use bars.'); need(l.some((x) => x > 0), 'A ring needs at least one value above zero.'); }
  need(versions.some((v) => v.series.some((s) => s.values.some((x) => x !== null))), 'The table has no values.');
  return { title: said(data.title, 80), currency: data.currency ?? null, labels, names, versions, artifact: data.artifact ? said(data.artifact, 200) : null };
}
/** The costs of a Linked Artifacts budget (the view linked.py sends) for one or two numbers of guests: a cost per person is multiplied, a cost paid once stays.
 *  A chart holds 12 rows: with more costs the 11 largest stay and the last row is the sum of the others. words.others(n) and words.cost say it in another language. */
export function budgetTable(view, guests = null, words = {}) {
  const fields = Array.isArray(view?.fields) ? view.fields : [], counted = fields.find((f) => f.role === 'count'), had = Number(counted?.value), list = (guests || [had]).slice(0, 2), costs = fields.filter((f) => f.role === 'cost'), places = view?.currency?.places ?? 2;
  need(costs.length, 'This budget has no costs yet.'); need(list.length && list.every((n) => Number.isInteger(n) && n > 0 && n <= 1e6), 'The number of people must be a whole number above zero.');
  const sums = list.map((n) => costs.map((f) => { const v = amount(f.value, `"${said(f.label)}"`); if (v === null || !['per_head', 'once'].includes(f.basis)) return null; return Number((f.basis === 'per_head' ? v * n : v).toFixed(places)); }));
  need(sums.some((l) => l.some((v) => v !== null)), 'No cost of this budget can be drawn yet. Give a cost an amount, and say if it is per person or once.');
  const size = costs.map((_, i) => Math.max(...sums.map((l) => Math.abs(l[i] ?? 0)))), order = costs.map((_, i) => i).sort((a, b) => size[b] - size[a] || a - b), most = CHART_LIMITS.labels, stay = costs.length <= most ? null : new Set(order.slice(0, most - 1)), kept = costs.map((_, i) => i).filter((i) => !stay || stay.has(i)), rest = costs.map((_, i) => i).filter((i) => stay && !stay.has(i));
  const row = (l) => { const o = rest.map((i) => l[i]).filter((v) => v !== null); return [...kept.map((i) => l[i]), ...rest.length ? [o.length ? Number(o.reduce((a, b) => a + b, 0).toFixed(places)) : null] : []]; };
  const unit = said(counted?.unit, 20) || 'people', labels = [...kept.map((i) => costs[i].label), ...rest.length ? [said(words.others?.(rest.length)) || `Other (${rest.length} costs)`] : []];
  return { title: said(view.title, 60) || 'Budget', currency: view.currency, artifact: 'budget', labels, versions: list.map((n, i) => ({ name: n === 1 ? `${unit[0].toUpperCase() + unit.slice(1)}: 1` : `${n} ${unit}`, series: [{ name: said(words.cost, 40) || 'Cost', values: row(sums[i]) }] })) };
}
// Round steps from zero up and down to beyond the largest values: [lowest, highest, step]. No step is finer than the numbers can be written (places).
function steps(low, high, places = 9) {
  low = Math.min(0, low); high = Math.max(0, high); if (high === low) high = 1; const rough = (high - low) / 4.2, p = 10 ** Math.floor(Math.log10(rough)), fine = 10 ** -places, whole = (x) => x > fine * .999 && Math.abs(x / fine - Math.round(x / fine)) < 1e-6 || x > 1e6 * fine, step = high - low < fine * 4 ? rough : [1, 2, 2.5, 5, 10].map((x) => x * p).find((x) => x >= rough * .999 && whole(x)) || 10 * p, up = (x) => Math.ceil(x / step - 1e-9);
  return [-up(-low) * step + 0, up(high) * step, step];
}

// ---- Shapes ----
const EASE = (u) => u * u * (3 - 2 * u), r6 = (x) => { const y = Math.round(x * 1e6) / 1e6; return y === 0 ? 0 : y; }, tidy = (p) => p.map(r6), rgb = (hex) => [1, 3, 5].map((i) => r6(parseInt(hex.slice(i, i + 2), 16) / 255));
// An upright bar one metre high from its foot at 0, with round upright edges and a flat top, so its size along y is the height in metres and nothing bends when it changes.
function prism(w, d, r, n = 4) {
  const ring = [], pos = [], nor = [], uv = [], idx = [];
  for (const [sx, sz, from] of [[1, 1, 0], [1, -1, 1], [-1, -1, 2], [-1, 1, 3]]) for (let i = 0; i <= n; i++) { const a = (from + i / n) * Math.PI / 2, x = Math.sin(a), z = Math.cos(a); ring.push([sx * (w / 2 - r) + x * r, sz * (d / 2 - r) + z * r, x, z]); }
  const k = ring.length; for (let i = 0; i <= k; i++) { const [x, z, a, b] = ring[i % k]; for (const y of [0, 1]) { pos.push(x, y, z); nor.push(a, 0, b); uv.push(i / k, y); } }
  for (let i = 0; i < k; i++) { const a = i * 2; idx.push(a, a + 2, a + 3, a, a + 3, a + 1); }
  for (const y of [1, 0]) { const c = pos.length / 3; pos.push(0, y, 0); nor.push(0, y * 2 - 1, 0); uv.push(.5, .5); for (const [x, z] of ring) { pos.push(x, y, z); nor.push(0, y * 2 - 1, 0); uv.push(x / w + .5, z / d + .5); } for (let i = 0; i < k; i++) { const a = c + 1 + i, b = c + 1 + (i + 1) % k; idx.push(c, y ? a : b, y ? b : a); } }
  return mesh(pos, nor, uv, idx);
}
const card = ([x0, y0, x1, y1], [u0, v0, u1, v1]) => mesh([x0, y0, 0, x1, y0, 0, x1, y1, 0, x0, y1, 0], [0, 0, 1, 0, 0, 1, 0, 0, 1, 0, 0, 1], [u0, v0, u1, v0, u1, v1, u0, v1], [0, 1, 2, 0, 2, 3]);
// Slopes for a smooth line that never goes above or below its neighbouring values (Fritsch and Carlson).
function slopes(xs, ys) {
  const n = xs.length, d = Array.from({ length: n - 1 }, (_, i) => (ys[i + 1] - ys[i]) / (xs[i + 1] - xs[i])); if (n === 2) return [d[0], d[0]];
  const m = ys.map((_, i) => i === 0 ? d[0] : i === n - 1 ? d[n - 2] : d[i - 1] * d[i] <= 0 ? 0 : 2 * d[i - 1] * d[i] / (d[i - 1] + d[i])); return m.map((v, i) => { const l = Math.min(...[d[i - 1], d[i]].filter((x) => x !== undefined).map(Math.abs)) * 3; return clamp(v, -l, l); });
}
function smooth(xs, ys) { const m = slopes(xs, ys), out = [[xs[0], ys[0], 0]]; for (let i = 1; i < xs.length; i++) { const h = (xs[i] - xs[i - 1]) / 3; out.push([xs[i - 1] + h, ys[i - 1] + m[i - 1] * h, 0], [xs[i] - h, ys[i] - m[i] * h, 0], [xs[i], ys[i], 0]); } return out.map(tidy); }
// Part of a circle, clockwise from the top, as cubic pieces
function arc(r, from, to, n = 4) { const out = [], a = (to - from) / n, k = 4 / 3 * Math.tan(a / 4) * r, at = (t, q = 0) => [r * Math.sin(t) + q * k * Math.cos(t), r * Math.cos(t) - q * k * Math.sin(t), 0]; for (let i = 0; i < n; i++) { const t = from + a * i; if (!i) out.push(at(t)); out.push(at(t, 1), at(t + a, -1), at(t + a)); } return out.map(tidy); }

// ---- The chart ----
const PLOT = { w: .5, h: .32, front: .012, wall: -.082, foot: .046, plate: .007, head: .15 }, VIEW = { fov: 7, pitch: 4 }, TIME = { from: .4, to: 2.4, length: 3, flip: .22 }, DOTS = 40;
/** The scene of a chart together with what a person should know about it: {scene, notes:[sentence], table}. opts as in chartScene. */
export function makeChart(data, o = {}) {
  const kind = o.kind || 'bars', T = readTable(data, kind), theme = typeof o.theme === 'object' && o.theme ? { ...CHART_THEMES.ivory, ...o.theme } : CHART_THEMES[o.theme || 'ivory']; need(theme, `There is no theme called ${said(o.theme, 20)}. There is ${Object.keys(CHART_THEMES).join(', ')}.`);
  const words = { ...WORDS, ...o.words }, title = said(o.title ?? T.title, 80) || CHART_KINDS.find((k) => k.id === kind).name, V = T.versions, two = V.length > 1, colors = CHART_COLORS[theme.dark ? 'dark' : 'light'], money = (v) => moneyText(v, T.currency), notes = [];
  const scene = { ...structuredClone(emptyScene(title)), next: 1 }, cards = [], stored = new Map(), R = -VIEW.pitch; scene.anim = { length: TIME.length, fps: 30, tracks: [] };
  const id = (c) => c + scene.next++, track = (o_, path, keys) => scene.anim.tracks.push({ id: o_, path, keys: keys.map(([t, v, ease = 'ease-in-out']) => ({ t: r6(t), v, ease })) });
  const mat = (name, color, more = {}) => { const m = id('m'); scene.materials[m] = { name, color: typeof color === 'string' ? rgb(color) : color, rough: .88, ior: 1.42, ...more }; return m; };
  const put = (name, kind_, source, m = null, parent = null, t = [0, 0, 0], r = [0, 0, 0], s = [1, 1, 1]) => { const k = id('o'); scene.objects[k] = { name: said(name, 80) || 'Part', kind: kind_, parent, source, mat: m, visible: true, transform: { t: tidy(t), r, s: s.map((x) => Math.abs(x) < 1e-4 ? 1e-4 : r6(x)) } }; return k; };
  const group = (name, parent = null, t, r) => put(name, 'group', {}, null, parent, t, r), box = (name, [w, h, d], ...rest) => put(name, 'mesh', { shape: 'box', w: r6(w), h: r6(h), d: r6(d) }, ...rest);
  const kept = (key, make) => { if (!stored.has(key)) { stored.set(key, 1); scene.assets[key] = makeAsset('model/x-denbox-mesh', packMesh(make())); } return { shape: 'asset', asset: key, mats: [] }; };
  const bar = (w, d) => kept(`bar-${r6(w)}-${r6(d)}.mesh`, () => prism(w, d, Math.min(w, d) * .1)), high = (h) => Math.abs(h) < 1e-4 ? 1e-4 : r6(h);
  // Both versions of one number: a straight key pair for lengths and places, nothing at all when they are equal.
  const move = (o_, path, a, b) => { if (two && Math.abs(a - b) > 1e-7) track(o_, path, [[TIME.from, r6(a)], [TIME.to, r6(b)]]); };

  // -- the lens, first of all, because what is printed on the wall is placed by it
  // The plot takes the shape of the picture: higher in a narrow one, wider in a wide one. A ring keeps its size.
  const ring = kind === 'ring', aspect = clamp(Number(o.aspect) || 1.125, .5, 3), rest = PLOT.head + PLOT.foot + PLOT.plate, tall_ = ring ? PLOT.h : clamp((PLOT.w + .108) / aspect - rest, .3, .4), P = { ...PLOT, h: tall_, w: ring ? PLOT.w : clamp((tall_ + rest) * aspect - .108, PLOT.w, .78) };
  const stacked = kind === 'stacked', values = V.flatMap((v) => stacked ? T.labels.flatMap((_, i) => [1, -1].map((s) => v.series.reduce((a, x) => a + Math.max(0, s * (x.values[i] ?? 0)) * s, 0))) : v.series.flatMap((s) => s.values.filter((x) => x !== null)));
  const [low, top, step] = steps(Math.min(...values), Math.max(...values), !T.currency ? 4 : Number.isInteger(T.currency.places) ? clamp(T.currency.places, 0, 4) : 2), unit = P.h / (top - low), y = (v) => r6(v * unit), y0 = ring ? 0 : y(low), y1 = ring ? P.h : y(top), left = -P.w / 2 - .084, right = P.w / 2 + .024, side = ring ? 0 : (left + right) / 2;
  const headroom = P.head, floor = y0 - P.foot - P.plate, seen = Math.max((y1 + headroom - floor) * 1.05, (right - left) * 1.05 / aspect), away = seen / 2 / Math.tan(VIEW.fov * RAD / 2), target = [r6(side), r6((y1 + headroom + floor) / 2 + .006), P.front], eye = [target[0], target[1] + away * Math.sin(VIEW.pitch * RAD), target[2] + away * Math.cos(VIEW.pitch * RAD)];
  scene.camera = { eye: tidy(eye), target, up: [0, 1, 0], fov: VIEW.fov };
  const far = (P.wall - eye[2]) / (P.front - eye[2]), onWall = (x, h, off = .0006) => { const k = (P.wall + off - eye[2]) / (P.front - eye[2]); return [eye[0] + (x - eye[0]) * k, eye[1] + (h - eye[1]) * k, P.wall + off]; };
  // The height at which something a little behind the plane of the marks looks as high as h in that plane
  const level = (h, z) => r6(eye[1] + (h - eye[1]) * (z - eye[2]) / (P.front - eye[2]));

  // -- the stage
  const fibre = texture('paper', 256, 3); scene.assets['paper.png'] = makeAsset('image/png', encodePNG(fibre.rgba, fibre.w, fibre.h));
  const wall = mat('Wall paper', theme.wall, { rough: 1, ior: 1, map: 'paper.png' }), table = mat('Table paper', theme.table, { rough: .95, ior: 1.2 }), plinth = mat('Plinth', theme.plinth, { rough: .5 }), hair = mat('Scale lines', theme.line, { rough: .8 }), zero = mat('Zero line', inkOn(theme.ink, theme.wall, 7), { rough: .6 }), clearGlass = two && !ring && !stacked && T.names.length === 1 ? mat('Glass', ...(kind === 'line' ? [theme.dark ? [.86, .9, .95] : [.5, .56, .58], { rough: .5, ior: 1.2, alpha: .3, double: true }]
    // A solid piece of glass multiplies what is behind it by its colour, so it has to be pale for the new bar to stay visible inside.
    : [theme.dark ? [.9, .94, .98] : [.74, .83, .86], { rough: .05, ior: 1.25, alpha: theme.dark ? .16 : .14, double: true }])) : null, plate = mat('Frosted plate', theme.dark ? [.27, .35, .43] : [.93, .955, .945], { rough: .55, ior: 1.5, alpha: theme.dark ? 1 : .85, double: true });
  const stage = group('Stage'), wide = right - left; put('Wall', 'mesh', kept('wall.mesh', () => card([-1.3, 0, 1.3, 1.3], [0, 0, 13, 6.5])), wall, stage, [0, floor, P.wall]); put('Table', 'mesh', { shape: 'plane', w: 5, d: 2.4 }, table, stage, [0, floor, .86]);
  const from_ = -P.w / 2 - .009, middle = (from_ + right) / 2, base = ring ? .3 : right - from_; put('Plinth', 'mesh', bar(base, .1), plinth, stage, [ring ? 0 : middle, floor, -.01], [0, 0, 0], [1, P.foot, 1]); put('Glass plate', 'mesh', bar(base + .006, .106), plate, stage, [ring ? 0 : middle, y0 - P.plate, -.01], [0, 0, 0], [1, P.plate, 1]);
  scene.lights[id('l')] = { name: 'Daylight', type: 'sun', dir: norm([.27, -.72, -.62]), color: [1, .975, .94], intensity: theme.dark ? 2.1 : 1.85, size: kind === 'line' ? .4 : .1 };
  if (theme.dark) scene.lights[id('l')] = { name: 'Evening lamp', type: 'spot', pos: [-.35, .95, .75], dir: norm([.3, -.72, -.85]), color: [1, .82, .58], intensity: 2.6, angle: 58, size: .06 };

  // -- printed words. Each is a card cut from one shared picture, so the graphics chip holds a single texture however many there are.
  // Not wholly opaque: such a card throws no shadow, so the shadows on the wall are those of the marks alone.
  const print = mat('Print', [1, 1, 1], { rough: .95, ior: 1, double: true, alpha: .9995 }); let short = 0;
  const text = (words_, size, more = {}) => { const { maxWidth, ...rest } = more, l = label(words_, { size: DOTS, ink: theme.ink, paper: null, pad: 8, canvas: o.canvas, make: o.make, ...rest, width: maxWidth ? Math.floor(maxWidth / size * DOTS) : 1600 }); short += l.short ? 1 : 0; return { l, w: l.w * size / DOTS, h: l.h * size / DOTS }; };
  // ax, ay: which place of the card is its origin, 0..1 from its lower left; lift moves it from there
  const show = (name, x, parent, t, { ax = .5, ay = .5, lift = 0, tilt = R, m = print, scale = 1 } = {}) => { const k = `card-${cards.length + 1}.mesh`, w = x.w * scale, h = x.h * scale; cards.push({ k, l: x.l, at: [-ax * w, -ay * h + lift, (1 - ax) * w, (1 - ay) * h + lift] }); return put(name, 'mesh', { shape: 'asset', asset: k, mats: [] }, m, parent, t, [tilt, 0, 0]); };
  // A card of the first version folds away before the change, the one of the second unfolds when it is over.
  const turn = (o_, which, tilt = R) => { if (!two) return; const out = which === 0, a = out ? TIME.from - .02 : TIME.to, b = a + TIME.flip; track(o_, 'transform.r.0', out ? [[a, tilt], [b, tilt - 88]] : [[a, tilt - 88], [b, tilt]]); track(o_, 'visible', out ? [[0, true, 'step'], [b, false, 'step']] : [[0, false, 'step'], [a, true, 'step']]); };
  const tag = (words_, size = .0128, more = {}) => text(words_, size, { paper: theme.tag, edge: theme.edge, pad: 11, weight: 650, ...more });

  const heads = group('Headline'), titleInk = inkOn(theme.ink, theme.wall, 7), quiet = inkOn(theme.muted, theme.wall, 4.5), textLeft = ring ? -wide / 2 : left, textRight = ring ? wide / 2 : right;
  show('Title', text(title, .025, { face: 'serif', weight: 600, ink: titleInk, align: 'left', maxWidth: wide * (V[0].name ? .72 : 1), lines: 1 }), heads, onWall(textLeft - .004, y1 + .094), { ax: 0, tilt: 0, scale: far });
  V.forEach((v, i) => { if (!v.name) return; const c = show(`Version: ${v.name}`, tag(v.name, .0165), heads, onWall(textRight, y1 + .083, .004), { ax: 1, ay: 0, tilt: 0, scale: far }); turn(c, i, 0); });
  if (two) { const c = show('Between the versions', tag(`${V[0].name} → ${V[1].name}`, .0135, { weight: 500 }), heads, onWall(textRight, y1 + .085, .004), { ax: 1, ay: 0, tilt: 0, scale: far }); track(c, 'visible', [[0, false, 'step'], [TIME.from + TIME.flip, true, 'step'], [TIME.to, false, 'step']]); }
  const paint = colors.map((c) => null), colorOf = (i, name) => paint[i] ||= mat(name, colors[i], ring ? { rough: .07, ior: 1.5, alpha: .58, double: true } : { rough: .46, ior: 1.42 });
  // What the colours mean, printed on the wall with a real piece of each
  const late = (o_) => track(o_, 'visible', [[0, false, 'step'], [TIME.to, true, 'step']]);
  const legend = (list, after = false) => { let x = textLeft, h = y1 + .06; for (const [name, m] of list) { const t = text(name, .0135, { weight: 550, ink: quiet, align: 'left', lines: 1, maxWidth: .2 }); if (x + t.w + .022 > textRight && x > textLeft) { x = textLeft; h -= .02; } const a = put(`Sample: ${name}`, 'mesh', bar(.0125, .006), m, heads, onWall(x + .006, h - .0062, .006), [0, 0, 0], [far, .0125 * far, 1]); const b = show(`Name: ${name}`, t, heads, onWall(x + .0125, h), { ax: 0, tilt: 0, scale: far }); if (after) { late(a); late(b); } x += t.w + .026; } };
  const single = T.names.length === 1;

  if (!ring) {
    const n = T.labels.length, slot = P.w / n, even_ = (i) => -P.w / 2 + slot * (i + .5), front = P.front, ruler = group('Scale');
    // Rows of a line that are numbers (8, 12, 16, 32 guests) stand as far apart as the numbers are, or the slope would mislead.
    const marksAt = kind === 'line' ? T.labels.map((l) => l.match(/^(-?\d+(?:\.\d+)?)(\D*)$/)) : [], amounts = marksAt.length && marksAt.every((q) => q && q[2] === marksAt[0][2]) ? marksAt.map((q) => Number(q[1])) : null, rising = amounts && amounts.every((x, i) => !i || x > amounts[i - 1]);
    let places = T.labels.map((_, i) => even_(i)), near = slot; if (rising) { const list = amounts.map((x) => even_(0) + (even_(n - 1) - even_(0)) * (x - amounts[0]) / (amounts[n - 1] - amounts[0])), gap = Math.min(...list.slice(1).map((x, i) => x - list[i])); if (gap >= slot * .4) { places = list; near = gap; } else notes.push('The rows are drawn at even distances, although their numbers are not.'); }
    const mid = (i) => places[i];
    // -- the scale: a paper ruler and hair lines in the very plane of the marks, so that nothing seen at an angle can mislead
    // The ruler with its numbers is one printed strip: rulerW by rulerH metres, from a little above the highest number down to the foot
    const dots = DOTS / .0118, rulerW = .066, rulerH = y1 + .013 - floor, strip = { w: Math.round(rulerW * dots), h: Math.round(rulerH * dots) }, tagRgb = rgb(theme.tag).map((x) => x * 255), inkRgb = rgb(inkOn(theme.ink, theme.tag, 7)).map((x) => x * 255); strip.rgba = new Uint8Array(strip.w * strip.h * 4);
    const dot4 = (px, py, c, a) => { if (px < 0 || py < 0 || px >= strip.w || py >= strip.h) return; const i = (py * strip.w + px) * 4; for (let j = 0; j < 3; j++) strip.rgba[i + j] = Math.round(strip.rgba[i + j] + (c[j] - strip.rgba[i + j]) * a); strip.rgba[i + 3] = 255; };
    for (let py = 0; py < strip.h; py++) for (let px = 0; px < strip.w; px++) dot4(px, py, tagRgb, 1);
    const zBack = r6(front - (kind === 'line' ? .0075 : .0045)), rowAt = (h) => Math.round((y1 + .013 - h) * dots), tick = (h, long, thick) => { for (let py = 0; py < thick; py++) for (let px = strip.w - Math.round(long * dots); px < strip.w; px++) dot4(px, rowAt(h) - (thick >> 1) + py, inkRgb, thick > 2 ? 1 : .55); };
    // Long round numbers are written short (€2.5M) on the ruler, all in one size; they stay exact.
    const ticks = []; for (let k = Math.round(low / step); k <= Math.round(top / step); k++) ticks.push(Number((k * step).toPrecision(12)));
    // A shortened number has decimals of its own: 1.5M stays 1.5M in a currency without cents
    const short_ = T.currency ? { ...typeof T.currency === 'string' ? { code: T.currency, sign: SIGNS[T.currency] } : T.currency, places: 2 } : null;
    const brief = (v) => { const full = money(v), a = Math.abs(v); if (Math.max(Math.abs(low), top) < 1e6) return full; const [u, l] = a >= 1e9 ? [1e9, 'B'] : a >= 1e6 ? [1e6, 'M'] : a >= 1e3 ? [1e3, 'K'] : [1, '']; return moneyText(Number((v / u).toPrecision(12)), short_).replace(/(\.\d*?)0+$/, '$1').replace(/\.$/, '') + l; };
    const drawn = (size) => ticks.map((v) => label(brief(v), { size, ink: inkOn(theme.ink, theme.tag, 7), paper: null, pad: 2, weight: v ? 500 : 700, lines: 1, canvas: o.canvas, make: o.make })); let size = DOTS, written = drawn(size); while (Math.max(...written.map((t) => t.w)) > .0525 * dots && size > 14) written = drawn(size *= .92);
    const parts = /^2(e|$)/.test(step.toExponential()) ? 4 : 5; for (let k = Math.round(low / step) * parts; k <= Math.round(top / step) * parts; k++) if (k % parts) tick(y(k * step / parts), .0042, 2);
    ticks.forEach((v, j) => { const h = y(v), t = written[j]; box(v ? `Line at ${money(v)}` : 'Zero line', [P.w + .02, v ? .0007 : .0018, .0007], v ? hair : zero, ruler, [.004, level(v ? h : h + .0009, zBack), zBack]); tick(h, .0085, v ? 3 : 5);
      const x0 = strip.w - Math.round(.0105 * dots) - t.w, up = clamp(rowAt(h) - Math.round(t.h / 2), 0, strip.h - t.h); for (let py = 0; py < t.h; py++) for (let px = 0; px < t.w; px++) { const i = (py * t.w + px) * 4; if (t.rgba[i + 3]) dot4(x0 + px, up + py, [t.rgba[i], t.rgba[i + 1], t.rgba[i + 2]], t.rgba[i + 3] / 255); } });
    // The ruler stands on the table beside the plinth, its marks in the plane of the bars
    show(`Numbers from ${money(low)} to ${money(top)}`, { l: strip, w: rulerW, h: rulerH }, ruler, [-P.w / 2 - .047, floor, front], { ay: 0, tilt: 0 });
    const rows = group('Rows'); T.labels.forEach((l, i) => show(l, text(l, n > 8 ? .0112 : .0135, { ink: inkOn(theme.ink, theme.plinth, 7), maxWidth: near * .98, lines: 2, pad: 6 }), rows, [mid(i), y0 - P.plate - P.foot * .5, .0406], { tilt: 0 }));

    // -- a number over (or under) its mark. all: for each version {at, value, below}
    const said_ = (v) => v === null ? words.none : money(v), wordsOf = (q) => q.words || said_(q.value), look = (q) => q.value === null ? { ink: inkOn(theme.muted, theme.tag, 4.5), weight: 500 } : {}, widest = Math.max(...V.flatMap((v) => v.series.flatMap((s) => s.values.filter((x) => x !== null).map((x) => tag(money(x)).w)))), numbers = group('Numbers'), numberZ = r6(front + .0075);
    // Room for the numbers: each may be as wide as the marks and numbers at its own height allow, and all get one size. If many do not fit, all stand upright.
    // tags: [{k: version, x, at, below, value}]   marks: [{k, x, w, lo, hi}]
    const plan = (tags, marks) => {
      const tryIt = (upright, least) => {
        const list = tags.map((q) => { const t = tag(wordsOf(q), .0128, { ...look(q), ...(upright ? { pad: 7 } : {}) }), w = upright ? t.h : t.w, h = upright ? t.w : t.h; return { q, w, h, lo: q.below ? q.at - .005 - h : q.at + .0085, hi: q.below ? q.at - .005 : q.at + .0085 + h }; });
        for (const a of list) { let half = Math.min(a.q.x + P.w / 2 + .012, P.w / 2 + .022 - a.q.x); for (const b of list) if (b !== a && b.q.k === a.q.k && b.lo < a.hi && b.hi > a.lo) { const far_ = Math.abs(a.q.x - b.q.x) - .0016; half = Math.min(half, Math.max(far_ / 2, far_ - b.w / 2)); }
          for (const m of marks) if (m.k === a.q.k && Math.abs(m.x - a.q.x) > 1e-6 && m.lo < a.hi && m.hi > a.lo) half = Math.min(half, Math.abs(m.x - a.q.x) - m.w / 2 - .0012); a.fit = half * 2 / a.w; }
        const good = list.filter((a) => a.fit >= least), scale = Math.min(1, ...good.map((a) => a.fit)); return { upright, scale, ok: new Set(good.map((a) => a.q)), missing: list.length - good.length };
      };
      const flat = tryIt(false, .74); if (flat.missing <= tags.length * .1) return flat; const up = tryIt(true, .56); return up.missing < flat.missing ? up : flat;
    };
    // all: for each version {at, value, below} or nothing
    const number = (name, x, all, { scale = 1, upright = false } = {}, holder = null) => {
      const made = all.map((q) => q && tag(wordsOf(q), .0128, { ...look(q), ...(upright ? { pad: 7 } : {}) })); if (!made.some(Boolean)) return;
      const g = holder || group(name, numbers, [x, (all[0] || all[1]).at, numberZ]), equal = two && all[0] && all[1] && all[0].value === all[1].value && all[0].at === all[1].at && all[0].below === all[1].below && all[0].ax === all[1].ax; if (!holder && all[0] && all[1]) move(g, 'transform.t.1', all[0].at, all[1].at);
      made.forEach((t, k) => { if (!t || equal && k) return; const q = all[k], c = show(`${name}${V[k].name ? ', ' + V[k].name : ''}: ${said_(q.value)}`, t, g, [0, 0, holder ? .008 : 0], { ax: upright ? (q.below ? 1 : 0) : q.ax ?? .5, ay: upright ? .5 : q.below ? 1 : 0, lift: upright ? 0 : q.below ? -(q.gap || .005) : q.gap || .0085, scale });
        if (upright) { const o_ = scene.objects[c].transform; o_.t[1] = q.below ? -.005 : .0085; o_.r = [R, 0, 90]; } if (!equal) turn(c, k); });
    };
    let hidden = 0; const old = two && single && !stacked;

    if (kind !== 'line') {
      const m = stacked ? 1 : T.names.length, gap = .0035, w = Math.min(.062, (slot * (m > 1 ? .9 : .56) - gap * (m - 1)) / m), d = .024, across = (i, s) => mid(i) + (s - (m - 1) / 2) * (w + gap), marks = group(stacked ? 'Stacks' : 'Bars'), later = [], obstacles = [];
      if (stacked || m > 1) legend(T.names.map((s, i) => [s, colorOf(i, s)])); else if (old) legend([[words.glass(V[0].name), clearGlass], [`${V[1].name}`, colorOf(0, T.names[0])]], true);
      if (stacked) T.labels.forEach((l, i) => {
        const g = group(l, marks, [mid(i), 0, 0]), sums = V.map(() => [0, 0]);
        T.names.forEach((name, s) => {
          const is = V.map((v, k) => { const x = v.series[s].values[i] ?? 0, a = sums[k][x < 0 ? 1 : 0]; sums[k][x < 0 ? 1 : 0] += x; return { v: v.series[s].values[i], a: y(a), h: y(x) }; });
          // Two parts are told apart by a hair of air at the far end of the lower one; the end of the whole stack is exact.
          const last = (k) => T.names.slice(s + 1).every((_, j) => { const x = V[k].series[s + 1 + j].values[i] ?? 0; return !x || x < 0 !== is[k].h < 0; }), air = (q, k) => last(k) ? q.h : Math.sign(q.h) * Math.max(0, Math.abs(q.h) - .0011), a = is[0], b = is.at(-1); if (is.every((q) => q.v === null)) return;
          const o_ = put(`${l}, ${name}: ${is.map((q) => q.v === null ? words.none : money(q.v)).join(' → ')}`, 'mesh', bar(w, d), colorOf(s, name), g, [0, a.a, 0], [0, 0, 0], [1, high(air(a, 0)), 1]); if (two) { move(o_, 'transform.t.1', a.a, b.a); move(o_, 'transform.s.1', high(air(a, 0)), high(air(b, 1))); }
          is.forEach((q, k) => { if (!q.v || two && k && is[0].v === q.v && is[0].a === q.a) return; const ink = contrast('#ffffff', colors[s]) > contrast('#1c1714', colors[s]) ? '#ffffff' : '#1c1714', t = text(money(q.v), .0122, { ink, weight: 650, pad: 4, lines: 1 }), fit = Math.min(1, (w - .003) / t.w); if (Math.abs(q.h) < t.h * fit * .82 || fit < .68) { hidden++; return; }
            const c = show(`${l}, ${name}${V[k].name ? ', ' + V[k].name : ''}: ${money(q.v)}`, t, g, [0, q.a + air(q, k) / 2, d / 2 + .0007], { tilt: 0, scale: fit }); if (!two || is[0].v === is[1].v && is[0].a === is[1].a) return; turn(c, k, 0); });
        });
        const total = V.map((v, k) => { const up = sums[k][0], down = sums[k][1], any = v.series.some((s) => s.values[i] !== null), value = any ? Number((up + down).toPrecision(12)) : null; obstacles.push({ k, x: mid(i), w, lo: y(down), hi: y(up) }); return { k, x: mid(i), value, words: up && down ? words.net(money(value)) : null, at: y(up || down), below: up === 0 && down < 0 }; }); later.push([`${l} ${words.total}`, mid(i), total]);
      });
      else T.labels.forEach((l, i) => T.names.forEach((name, s) => {
        const is = V.map((v) => v.series[s].values[i]), h = is.map((v) => y(v ?? 0)), x = across(i, s);
        if (is.some((v) => v !== null)) {
          const o_ = put(`${single ? l : l + ', ' + name}: ${is.map((v) => v === null ? words.none : money(v)).join(' → ')}`, 'mesh', bar(w, d), colorOf(s, name), marks, [x, 0, 0], [0, 0, 0], [1, high(h[0]), 1]);
          if (two) { if (is.every((v) => v !== null)) move(o_, 'transform.s.1', high(h[0]), high(h[1])); else { scene.objects[o_].transform.s[1] = high(h[is[0] === null ? 1 : 0]); track(o_, 'visible', [[0, is[0] !== null, 'step'], [TIME.to, is[1] !== null, 'step']]); } }
          // The first version stays as a sleeve of clear glass around the new bar, so both can be read at the end.
          if (old && is[0] !== null && is[0] !== is[1]) { const g = put(`${l} before: ${money(is[0])}`, 'mesh', bar(w + .009, d + .009), clearGlass, marks, [x, 0, 0], [0, 0, 0], [1, high(h[0]), 1]); track(g, 'visible', [[0, false, 'step'], [TIME.from, true, 'step']]); }
        }
        is.forEach((v, k) => { const all = old && k ? h : [h[k]]; obstacles.push({ k, x, w: old && k ? w + .009 : w, lo: Math.min(0, ...all), hi: Math.max(0, ...all) }); });
        later.push([single ? l : `${l}, ${name}`, x, is.map((v, k) => ({ k, x, value: v, at: h[k], below: v < 0 })), is, h, s]);
      }));
      const P_ = plan(later.flatMap((q) => q[2]), obstacles);
      later.forEach(([name, x, all, is, h, s]) => {
        number(name, x, all.map((q) => P_.ok.has(q) ? q : null), P_); hidden += all.filter((q, k) => !P_.ok.has(q) && !(two && k && all[0].value === q.value && !P_.ok.has(all[0]))).length;
        // The first version stays readable as a number too: on the bar below the rim of the glass, or over the rim when the new bar is shorter.
        if (!old || !is || is.includes(null) || is[0] === is[1]) return; const sign = Math.sign(h[0]) || 1, over = Math.sign(h[1]) === sign && Math.abs(h[1]) >= Math.abs(h[0]), color = colors[s], t = text(money(is[0]), .0108, { weight: 600, pad: 3, lines: 1, ink: over ? contrast('#ffffff', color) > contrast('#1c1714', color) ? '#ffffff' : '#1c1714' : quiet }), fit = Math.min(1, (over ? w - .003 : slot * .9) / t.w), room = over ? Math.abs(h[0]) - .003 : Math.sign(h[1]) === sign ? Math.abs(h[0] - h[1]) - .0305 * P_.scale + t.h : 1;
        if (fit < .74 || room < t.h * fit || P_.upright) { hidden++; return; }
        turn(show(`${name}, ${V[0].name}: ${money(is[0])}`, t, numbers, [x, r6(h[0] + (over ? -sign * .0022 : sign * .004)), r6(front + .0056)], { ay: over === sign > 0 ? 1 : 0, tilt: 0, scale: fit }), 1, 0);
      });
    } else {
      const lines = group('Lines'), deep = .012; if (!single) legend(T.names.map((s, i) => [s, colorOf(i, s)])); else if (old) legend([[words.glass(V[0].name), clearGlass], [V[1].name, colorOf(0, T.names[0])]], true);
      const shrink = Math.min(1, Math.max(.74, near * 1.02 / widest)), taken = V.map(() => []), hit = (k, b) => taken[k].some((q) => b[0] < q[2] && b[2] > q[0] && b[1] < q[3] && b[3] > q[1]), box_ = (x, h, w, below) => below ? [x - w / 2, h - .034, x + w / 2, h - .008] : [x - w / 2, h + .008, x + w / 2, h + .034];
      V.forEach((v, k) => v.series.forEach((s) => s.values.forEach((x, i) => { if (x !== null) taken[k].push([mid(i) - .006, y(x) - .006, mid(i) + .006, y(x) + .006]); })));
      // Where the lines run, as small dots, so that a number covers as little of them as possible
      const trail = V.map((v) => v.series.flatMap((s) => { const know = s.values.map((x, i) => [mid(i), x]).filter((q) => q[1] !== null); if (know.length < 2) return []; const c = smooth(know.map((q) => q[0]), know.map((q) => y(q[1]))), out = []; for (let i = 0; i + 3 < c.length; i += 3) for (let j = 0; j < 16; j++) { const t = j / 16, u = 1 - t; out.push([0, 1].map((a) => u * u * u * c[i][a] + 3 * u * u * t * c[i + 1][a] + 3 * u * t * t * c[i + 2][a] + t * t * t * c[i + 3][a])); } return out; })); if (old) trail[1].push(...trail[0]);
      T.names.forEach((name, s) => {
        const runs = V.map((v) => { const out = []; v.series[s].values.forEach((x, i) => { if (x === null) return; if (i && v.series[s].values[i - 1] !== null && out.length) out.at(-1).push(i); else out.push([i]); }); return out; }), g = group(name, lines, [0, 0, front]), same = two && JSON.stringify(runs[0]) === JSON.stringify(runs[1]);
        const path = (k, run) => smooth(run.map(mid), run.map((i) => y(V[k].series[s].values[i])));
        const ribbon = (title_, points, m, r = .0034, parent = g) => put(title_, 'curve', { points, radius: r, segs: 14, sides: 20 }, m, parent, [0, 0, 0], [0, 0, 0], [1, 1, r6(deep / 2 / r)]);
        const morph = (o_, field, a, b) => a.forEach((p, i) => { if (Math.abs(p[1] - b[i][1]) > 1e-7) track(o_, `source.${field}.${i}.1`, [[TIME.from, p[1]], [TIME.to, b[i][1]]]); });
        (same || !two ? [0] : [0, 1]).forEach((k) => runs[k].forEach((run) => {
          if (run.length < 2) return; const a = path(k, run), b = same ? path(1, run) : null, o_ = ribbon(name, a, colorOf(s, name)); if (b) morph(o_, 'points', a, b); else if (two) track(o_, 'visible', [[0, k === 0, 'step'], [TIME.to, k === 1, 'step']]);
          if (same && old && JSON.stringify(a) !== JSON.stringify(b)) { const g_ = ribbon(`${name} before: ${V[0].name}`, a, clearGlass, .0038); track(g_, 'visible', [[0, false, 'step'], [TIME.from, true, 'step']]); }
          // One line alone hangs a sheet of tinted glass down to zero: the area below it is really there.
          if (single && (same || !two)) { const sheet = (c) => Array.from({ length: run.length - 1 }, (_, j) => Array.from({ length: 16 }, (_, q) => { const p = c[j * 3 + q % 4], down = 1 - (q >> 2) / 3; return tidy([p[0], p[1] * down, 0]); })), p = sheet(a), veil = mat('Sheet of glass', CHART_COLORS.dark[s], { rough: .6, ior: 1.2, alpha: .3, double: true }), f = put('Down to zero', 'patch', { patches: p, tolerance: .0004, budget: 3000 }, veil, g); if (b) sheet(b).forEach((l, i) => l.forEach((q, j) => { if (Math.abs(q[1] - p[i][j][1]) > 1e-7) track(f, `source.patches.${i}.${j}.1`, [[TIME.from, p[i][j][1]], [TIME.to, q[1]]]); })); }
        }));
        T.labels.forEach((l, i) => {
          const is = V.map((v) => v.series[s].values[i]); if (is.every((v) => v === null)) return; const at = is.map((v, k) => y(v ?? is[1 - k])), p = group(`${single ? l : l + ', ' + name}`, g, [mid(i), at[0], deep / 2]); if (two) move(p, 'transform.t.1', at[0], at[1]);
          const dot_ = put('Point', 'mesh', { shape: 'sphere', radius: .0056, segs: 32 }, colorOf(s, name), p); if (two && is.includes(null)) track(dot_, 'visible', [[0, is[0] !== null, 'step'], [TIME.to, is[1] !== null, 'step']]);
          const spots = is.map((v, k) => { if (v === null) return null; const w = text(money(v), .0128, { pad: 11, weight: 650 }).w * shrink; let best = null;
            for (const below of v < 0 ? [true, false] : [false, true]) for (const ax of [.5, .9, .1]) { const b = box_(mid(i) + (.5 - ax) * w, at[k], w, below); if (b[1] < y0 + .001 || hit(k, b)) continue; const covers = trail[k].filter((q) => q[0] > b[0] - .002 && q[0] < b[2] + .002 && q[1] > b[1] - .004 && q[1] < b[3] + .004).length + (ax === .5 ? 0 : .6) + (below === v < 0 ? 0 : .3); if (!best || covers < best.covers) best = { covers, b, below, ax }; }
            if (best) { taken[k].push(best.b); return { value: v, at: 0, below: best.below, ax: best.ax, gap: .0095 }; } hidden++; return null; });
number(single ? l : `${l}, ${name}`, mid(i), spots, { scale: shrink }, p);
        });
      });
    }
    if (hidden) notes.push(hidden === 1 ? 'One number has no room in the picture. It is in the name of its part.' : `${hidden} numbers have no room in the picture. They are in the names of their parts.`);
    if (values.length && T.versions.some((v) => v.series.some((s) => s.values.includes(null)))) notes.push('A value that is missing has no mark. It is not zero.');
  } else {
    // -- a ring of glass rods: the length along the ring is the share
    const r = .136, thick = .0215, middle_ = [0, r + thick, 0], g = group('Ring', null, middle_, [R, 0, 0]), pad = .007 / r, all = V.map((v) => v.series[0].values.map((x) => x ?? 0)), totals = all.map((l) => l.reduce((a, b) => a + b, 0)), ends = all.map((l, k) => { let a = 0; return l.map((x) => { const from = a; a += x / totals[k] * 2 * Math.PI; return [from, a]; }); });
    const shape = ([a, b]) => { const p = Math.min(pad / 2, (b - a) * .15); return arc(r, a + p, Math.max(b - p, a + p + 1e-4)); }, share = (x, k) => { const p = x / totals[k] * 100; return p > 0 && p < 1 ? '<1%' : p > 99 && p < 100 ? '>99%' : `${Math.round(p)}%`; };
    T.labels.forEach((l, i) => {
      if (all.every((v) => v[i] === 0)) return; const o_ = put(`${l}: ${V.map((v, k) => v.series[0].values[i] === null ? words.none : `${money(all[k][i])}, ${share(all[k][i], k)}`).join(' → ')}`, 'curve', { points: shape(ends[0][i]), radius: thick, segs: 14, sides: 36 }, colorOf(i, l), g, [0, 0, 0], [0, 0, 0], [1, 1, .62]);
      // On a circle the straight way between two places would cut the corner, so the way is given in small steps.
      if (two && (Math.abs(ends[0][i][0] - ends[1][i][0]) > 1e-6 || Math.abs(ends[0][i][1] - ends[1][i][1]) > 1e-6)) { const K = 10, list = Array.from({ length: K + 1 }, (_, k) => { const u = EASE(k / K); return shape([0, 1].map((q) => ends[0][i][q] + (ends[1][i][q] - ends[0][i][q]) * u)); }); list[0].forEach((_, j) => track(o_, `source.points.${j}`, list.map((p, k) => [TIME.from + (TIME.to - TIME.from) * k / K, p[j], 'linear']))); }
      if (two && all.some((v) => v[i] === 0)) track(o_, 'visible', [[0, all[0][i] > 0, 'step'], [all[0][i] > 0 ? TIME.to : TIME.from, all[1][i] > 0, 'step']]);
    });
    const heart = group('Middle', g), paper = mat('Paper', theme.tag, { rough: .9 }); put('Paper disc', 'mesh', { shape: 'cylinder', radius: .088, height: .003, segs: 128 }, paper, heart, [0, 0, -.004], [90, 0, 0]);
    V.forEach((v, k) => { const same = two && totals[0] === totals[1], a = same && k ? null : show(`Total ${money(totals[k])}`, text(money(totals[k]), .034, { face: 'serif', lines: 1, maxWidth: .3, pad: 4 }), heart, [0, .008, -.0018], { tilt: 0, scale: Math.min(1, .15 / (money(totals[k]).length * .019)) }); if (a && !same) turn(a, k, 0); });
    const under = show('In total', text(single && T.names[0] !== 'Series 1' && T.names[0] !== 'Cost' ? T.names[0] : words.total, .0135, { ink: inkOn(theme.muted, theme.tag, 4.5), weight: 500, maxWidth: .15, lines: 1 }), heart, [0, -.022, -.0018], { tilt: 0 }); if (two && totals[0] !== totals[1]) track(under, 'visible', [[0, true, 'step'], [TIME.from + TIME.flip, false, 'step'], [TIME.to, true, 'step']]);
    // -- names beside the ring, on both sides, spread so that none covers another
    const names = group('Names', null, middle_, [R, 0, 0]), wire = mat('Leader', theme.line, { rough: .6 }), tall = .047;
    V.forEach((v, k) => { const holder = two ? group(v.name, names) : names; for (const way of [1, -1]) {
      const list = T.labels.map((l, i) => ({ l, i, a: (ends[k][i][0] + ends[k][i][1]) / 2 })).filter((q) => all[k][q.i] > 0 && (Math.sin(q.a) >= 0 ? 1 : -1) === way).map((q) => ({ ...q, y: Math.cos(q.a) * (r + .03) })).sort((a, b) => b.y - a.y), hi = r + thick, lo = -r - thick + .012;
      list.forEach((q, j) => { q.y = Math.min(q.y, j ? list[j - 1].y - tall : hi); }); for (let j = list.length - 1; j >= 0; j--) list[j].y = Math.max(list[j].y, j === list.length - 1 ? lo : list[j + 1].y + tall);
      for (const q of list) { const from = [Math.sin(q.a) * (r + thick + .002), Math.cos(q.a) * (r + thick + .002), 0], x = way * (r + thick + .026), to = [x, q.y, 0], bend = way * Math.max(.006, Math.abs(x - from[0]) * .55); put(`Line to ${q.l}`, 'curve', { points: [from, [from[0] + Math.sin(q.a) * .008, from[1] + Math.cos(q.a) * .008, 0], [to[0] - bend, q.y, 0], to].map(tidy), radius: .0006, segs: 16, sides: 8 }, wire, holder);
        const t = tag(`${q.l}\n${money(all[k][q.i])} · ${share(all[k][q.i], k)}`, .0136, { align: way > 0 ? 'left' : 'right', lines: 2, weight: 600, pad: 13 }), c = show(`${q.l}${v.name ? ', ' + v.name : ''}: ${money(all[k][q.i])}`, t, holder, to, { ax: way > 0 ? 0 : 1, tilt: 0, scale: Math.min(1, .134 / t.w) }); turn(c, k, 0); } }
      if (two) track(holder, 'visible', k ? [[0, false, 'step'], [TIME.to, true, 'step']] : [[0, true, 'step'], [TIME.from + TIME.flip, false, 'step']]); });
    if (V.some((v) => v.series[0].values.some((x) => !x))) notes.push('A row without an amount has no part of the ring.');
  }
  if (short) notes.push(short === 1 ? 'One text is shortened in the picture.' : `${short} texts are shortened in the picture.`);

  // -- all cards on one sheet, packed in rows
  const W = 2048, gap = 6; let x = gap, at = gap, row = 0; for (const c of [...cards].sort((a, b) => b.l.h - a.l.h)) { if (x + c.l.w + gap > W) { x = gap; at += row + gap; row = 0; } c.x = x; c.y = at; x += c.l.w + gap; row = Math.max(row, c.l.h); }
  const H = Math.ceil((at + row + gap) / 4) * 4, sheet = new Uint8Array(W * H * 4); need(H <= 4096, 'There are too many words for one chart. Use fewer rows or shorter names.');
  for (const c of cards) { for (let q = 0; q < c.l.h; q++) sheet.set(c.l.rgba.subarray(q * c.l.w * 4, (q + 1) * c.l.w * 4), ((c.y + q) * W + c.x) * 4); scene.assets[c.k] = makeAsset('model/x-denbox-mesh', packMesh(card(c.at, [c.x / W, 1 - (c.y + c.l.h) / H, (c.x + c.l.w) / W, 1 - c.y / H]))); }
  scene.assets['print.png'] = makeAsset('image/png', encodePNG(sheet, W, H)); scene.materials[print].map = 'print.png'; scene.materials[print].wrap = 'clamp';
  if (T.artifact) scene.links.push({ object: stage, artifact: T.artifact }); if (!two) scene.anim = { length: 2, fps: 30, tracks: [] };
  return { scene: validateScene(scene), notes, table: T };
}
/** The chart of a table as a scene. opts: {kind: bars|stacked|line|ring, title, theme: ivory|white|kraft|night or colours, aspect: width by height of the view, words, canvas | make(w, h)}. */
export const chartScene = (data, opts = {}) => makeChart(data, opts).scene;
/** How evenly the camera of a scene shows the plane of the marks: the largest length of 1 mm in the picture over the smallest, minus 1. 0 is perfect; below .02 no eye sees it. */
export function evenness(scene) {
  const { eye, target } = scene.camera, z = norm(sub(target, eye)), depth = (x, y) => dot(sub([x, y, PLOT.front], eye), z), list = [-.4, .4].flatMap((x) => [-.05, .4].map((y) => depth(x, y))); return Math.max(...list) / Math.min(...list) - 1;
}
