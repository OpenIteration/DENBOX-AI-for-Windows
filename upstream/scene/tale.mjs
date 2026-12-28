// The signature sequence, led by light. Two source files settle as paper tabs, a thread of light goes from one fact to its number on a sheet,
// the sheet stands up and folds outward into the invitation, the budget and three slides, one number changes and only what depends on it lights up,
// and the sheets line up as their earlier versions on a line of brass. The lamp follows: it turns to every sheet as the story arrives there.
// Everything is a pure function of t. Nothing remembers what was drawn before, so it can be dragged to any moment and back.
import { add, sub, mul, dot, cross, norm, lerp, clamp, mix, identity, multiply, invert, translate, rotateXYZ, scale, applyDir, RAD } from './math.mjs';
import { apply, emptyScene, buildMeshes, decompose, lamp, makeAsset } from './model.mjs';
import { ease, flight, spring } from './motion.mjs';
import { texture } from './looks.mjs';
import { encodePNG } from './codec.mjs';
import { drawArtifact, paperKey, label, inkOn, THEMES, SHAPES } from './paper.mjs';

const move = (m, p) => [0, 1, 2].map((k) => m[k] * p[0] + m[4 + k] * p[1] + m[8 + k] * p[2] + m[12 + k]);
// ---- Sizes in metres and the plan of the desk ----
const W = .148, H = .21, GAP = -.00015, FH = (H - 2 * GAP) / 3, FW = FH * 16 / 9;     // a page; a slide frame: three of them are as high as the page
const Z0 = -.055, STAND = 83, WING = 17, DEEP = .112, SIDE = .014;                    // where the screen stands, how upright, how far its wings come forward, the step from version to version
const PILE = { x: .092, z: .034 };                                                      // where a sheet that was put away lies
const PAGES = [{ w: .122, h: .090, x: -.206, z: .196, r: 6 }, { w: .112, h: .082, x: -.082, z: .247, r: -3 }], TAB = .0165;
const HUES = 14, SOFT = [64, 32], MOST = 5, LIT = 16;                                  // versions that are shown, numbers that light up

const span = (t, a, b, f = ease.inOut) => f((t - a) / (b - a));
const hill = (t, a, b) => { const s = clamp((t - a) / (b - a)); return 16 * s * s * (1 - s) * (1 - s); };     // 0 at both ends, without a corner
const turnX = (deg) => rotateXYZ(deg * RAD, 0, 0), turnY = (deg) => rotateXYZ(0, deg * RAD, 0), chain = (...m) => m.reduce((a, b) => multiply(a, b));

// ---- Paper: a sheet bends without stretching. A point of it for (x, y) in metres on the sheet. ----
// kx, ky, kb: how strongly it is bent (1/m): from its fixed edge x = 0, above the height cy, and below it.
const turned = (deg) => Math.cos(deg * RAD), arc = (k, s) => Math.abs(k * s) < 1e-5 ? [s, k * s * s / 2, k * s] : [Math.sin(k * s) / k, (1 - Math.cos(k * s)) / k, k * s];
function bent(b, x, y) {
  const side = x < 0 ? -1 : 1, [a, za, ta] = arc(b.kx || 0, Math.abs(x)), up = y - (b.cy || 0), way = up < 0 ? -1 : 1, [c, zc, tc] = arc(up > 0 ? b.ky || 0 : b.kb || 0, Math.abs(up));
  return { p: [side * a, (b.cy || 0) + way * c, za + zc], n: norm([-side * Math.sin(ta) * Math.cos(tc), -way * Math.sin(tc) * Math.cos(ta), Math.cos(ta) * Math.cos(tc)]) };
}
/** A rectangle of a sheet: box [x0, y0, x1, y1] on it, uv the part of its picture. lift: how far above the paper. back: also the other side, as a second group. */
function piece(b, [x0, y0, x1, y1], { uv = [0, 0, 1, 1], lift = 0, back = false, y = 0, mats = [0, 1] } = {}) {
  const bends = Math.abs(b.ky || 0) > .01 || Math.abs(b.kb || 0) > .01, nx = Math.abs(b.kx || 0) > .01 ? Math.max(1, Math.ceil(16 * Math.min(1, (x1 - x0) / .12))) : 1, ny = bends ? Math.max(1, Math.ceil(16 * Math.min(1, (y1 - y0) / .12))) : 1, n = (nx + 1) * (ny + 1), layers = back ? 2 : 1, pos = new Float32Array(n * 3 * layers), nor = new Float32Array(n * 3 * layers), uvs = new Float32Array(n * 2 * layers), idx = new Uint32Array(nx * ny * 6 * layers);
  for (let l = 0, i = 0, q = 0; l < layers; l++) {
    const way = l ? -1 : 1, from = l * n;
    for (let j = 0; j <= ny; j++) for (let k = 0; k <= nx; k++, i++) {
      const u = k / nx, v = j / ny, s = bent(b, mix(x0, x1, u), mix(y0, y1, v) + y), h = l ? lift - .00012 : lift;
      pos.set([s.p[0] + s.n[0] * h, s.p[1] + s.n[1] * h - y, s.p[2] + s.n[2] * h], i * 3); nor.set([s.n[0] * way, s.n[1] * way, s.n[2] * way], i * 3); uvs.set([mix(uv[0], uv[2], u), mix(uv[1], uv[3], v)], i * 2);
    }
    for (let j = 0; j < ny; j++) for (let k = 0; k < nx; k++) { const a = from + j * (nx + 1) + k, c = a + nx + 1; idx.set(l ? [a, c + 1, a + 1, a, c, c + 1] : [a, a + 1, c + 1, a, c + 1, c], q); q += 6; }
  }
  const one = nx * ny * 6; return { pos, nor, uv: uvs, idx, groups: Array.from({ length: layers }, (_, l) => ({ start: l * one, count: one, mat: mats[l] })) };
}
/** A folder tab cut out of card: slanted sides, round shoulders, standing on the height y of its sheet from x to x + w. */
function ear(b, x, y, w, h, lift, mats, uv_ = [0, 0, 1, 1]) {
  const lean = h * .42, r = h * .38, edge = [[-w / 2, 0], [w / 2, 0]]; for (const s of [1, -1]) for (let i = 0; i <= 6; i++) { const a = (s > 0 ? i : 6 - i) / 6 * Math.PI / 2 * .85 + .12; edge.push([s * (w / 2 - lean - r + Math.cos(a) * r), h - r + Math.sin(a) * r]); }
  const all = [[0, h / 2], ...edge], n = all.length, pos = new Float32Array(n * 6), nor = new Float32Array(n * 6), uv = new Float32Array(n * 4), idx = [];
  for (const l of [0, 1]) { all.forEach(([px, py], i) => { const s = bent(b, x + w / 2 + px, y + py), k = l * n + i, d = lift - l * .00012; for (let c = 0; c < 3; c++) { pos[k * 3 + c] = s.p[c] + s.n[c] * d; nor[k * 3 + c] = s.n[c] * (l ? -1 : 1); } uv[k * 2] = mix(uv_[0], uv_[2], px / w + .5); uv[k * 2 + 1] = mix(uv_[1], uv_[3], py / h); }); for (let i = 1; i < n; i++) { const j = i % (n - 1) + 1; idx.push(...(l ? [n, n + j, n + i] : [0, i, j])); } }
  const one = (n - 1) * 3; return { pos, nor, uv, idx: Uint32Array.from(idx), groups: [{ start: 0, count: one, mat: mats[0] }, { start: one, count: one, mat: mats[1] }] };
}
/** Something that lies flat on the desk */
const flat = (x0, z0, x1, z1, mat, y = 0, uv = [0, 0, 1, 1]) => ({ pos: Float32Array.from([x0, y, z1, x1, y, z1, x1, y, z0, x0, y, z0]), nor: Float32Array.from([0, 1, 0, 0, 1, 0, 0, 1, 0, 0, 1, 0]), uv: Float32Array.from([uv[0], uv[1], uv[2], uv[1], uv[2], uv[3], uv[0], uv[3]]), idx: Uint32Array.from([0, 1, 2, 0, 2, 3]), groups: [{ start: 0, count: 6, mat }] });
// ---- Thread: a fine tube along points, open at its ends. Its colour runs through the spectrum, so it has one group for every hue. ----
function strand(points, radius, mats, from = 0) {
  const n = points.length, sides = 6, pos = new Float32Array(n * (sides + 1) * 3), nor = new Float32Array(pos.length), uv = new Float32Array(n * (sides + 1) * 2), idx = new Uint32Array((n - 1) * sides * 6), groups = []; let x = null;
  for (let i = 0; i < n; i++) {
    const g = norm(sub(points[Math.min(n - 1, i + 1)], points[Math.max(0, i - 1)])); x = norm(sub(x || cross(Math.abs(g[1]) < .9 ? [0, 1, 0] : [1, 0, 0], g), mul(g, x ? dot(x, g) : 0))); const y = cross(g, x), r = typeof radius === 'function' ? radius(i / (n - 1)) : radius;
    for (let j = 0; j <= sides; j++) { const a = j % sides / sides * 2 * Math.PI, c = Math.cos(a), s = Math.sin(a), k = i * (sides + 1) + j; for (let d = 0; d < 3; d++) { const v = x[d] * c + y[d] * s; nor[k * 3 + d] = v; pos[k * 3 + d] = points[i][d] + v * r; } uv[k * 2] = j / sides; uv[k * 2 + 1] = i / (n - 1); }
  }
  for (let i = 0, q = 0; i < n - 1; i++) { for (let j = 0; j < sides; j++) { const k = i * (sides + 1) + j, l = k + sides + 1; idx.set([k, k + 1, l + 1, k, l + 1, l], q); q += 6; } const mat = mats[((Math.round(from) + i) % mats.length + mats.length) % mats.length], last = groups.at(-1); if (last && last.mat === mat) last.count += sides * 6; else groups.push({ start: i * sides * 6, count: sides * 6, mat }); }
  return { pos, nor, uv, idx, groups };
}
const bezier = (c, t) => { const u = 1 - t, a = u * u * u, b = 3 * u * u * t, d = 3 * u * t * t, e = t * t * t; return [0, 1, 2].map((k) => a * c[0][k] + b * c[1][k] + d * c[2][k] + e * c[3][k]); };
const shiftZ = (m, z) => { for (let i = 2; i < m.pos.length; i += 3) m.pos[i] += z; return m; };
const between = (c, a, b, n) => Array.from({ length: n + 1 }, (_, i) => bezier(c, mix(a, b, i / n)));


// ---- What a project gives ----
const listOf = (x) => Array.isArray(x) ? x : [], words = (b) => listOf(b?.runs).map((r) => r.text).join('');
const artifactIn = (view, kind) => listOf(view.artifacts).find((x) => x?.kind === kind), saidIn = (view, id) => { for (const kind of ['budget', 'invitation', 'slides']) for (const b of listOf(artifactIn(view, kind)?.blocks)) for (const r of listOf(b.runs)) if (r.field === id && !r.gap) return String(r.text); const f = listOf(view.fields).find((x) => x.id === id); return f ? String(f.text ?? f.value ?? '') : ''; };
const artifactOf = (view, kind) => { const a = artifactIn(view, kind); return a && { ...a, title: view.title, fields: view.fields, style: a.style || view.artifacts.find((x) => x.style)?.style }; };
const shows = (view) => JSON.stringify([String(view.title || '')].concat(listOf(view.artifacts).map((a) => [a.kind, a.style, a.slides, listOf(a.blocks).map((b) => [b.block, words(b)])])));
/** Any project as the story needs it: at most five versions, two files, and the fact whose way is told. Only what is there: a missing page, slide, file or place in a file is left out. */
function told(project) {
  const all = listOf(project?.versions).map((v, i) => ({ name: String(v?.name || '').trim() || 'Version ' + (i + 1), view: v?.view || v })).filter((v) => v.view && Array.isArray(v.view.artifacts)); if (!all.length) throw new Error('A story needs a project with at least one version.');
  const versions = all.slice(-MOST), now = versions.at(-1).view, before = versions.at(-2)?.view, files = listOf(project.sources || now.sources).filter((s) => s && typeof s.text === 'string' && s.name);
  const fields = listOf(versions[0].view.fields), later = (f) => listOf(now.fields).find((x) => x.id === f.id), prior = (f) => listOf(before?.fields).find((x) => x.id === f.id), read = (f) => f.ref && files.some((s) => s.key === f.ref.source) && Number.isInteger(f.ref.line), listed = new Set(listOf(artifactIn(now, 'budget')?.blocks).flatMap((b) => [b.block, ...listOf(b.runs).map((r) => r.field)]));
  const worth = (f) => (read(f) ? 8 : 0) + (listed.has(f.id) ? 4 : 0) + (before && later(f) && prior(f) && later(f).value !== prior(f).value ? 6 : 0) + (f.type === 'text' ? 0 : 1), fact = fields.find((f) => f.id === project.fact) || [...fields].sort((a, b) => worth(b) - worth(a))[0] || null;
  // What was changed by hand; the rest follows from it
  const moved = before ? listOf(now.fields).filter((f) => f.origin !== 'computed' && fields && prior(f) && prior(f).value !== f.value) : [], cause = moved.find((f) => f.id === fact?.id) || moved.find((f) => listed.has(f.id)) || moved[0] || null;
  const cited = fact && read(fact) ? files.find((s) => s.key === fact.ref.source) : null, two = files.slice(0, 2); if (cited && !two.includes(cited)) two[two.length ? two.length - 1 : 0] = cited;
  const kinds = (k) => versions.some((v) => artifactIn(v.view, k)), slides = Math.min(3, Math.max(0, ...versions.map((v) => { const a = artifactIn(v.view, 'slides'); return a ? Math.max(1, listOf(a.slides).length) : 0; })));
  // The sheet in the middle is the budget; without one, the invitation. Frames of the strip from above to below; one slide alone stands in the middle.
  const middle = kinds('budget') || !kinds('invitation') ? 'budget' : 'invitation', faces = [middle === 'budget' && kinds('invitation') ? ['invitation', 0] : null, [middle, 0], slides > 1 ? ['slides', 0] : null, slides ? ['slides', slides > 1 ? 1 : 0] : null, slides > 2 ? ['slides', 2] : null];
  return { title: String(project.title || now.title || 'Project'), versions, sources: two, fact, cause, cite: cited ? two.indexOf(cited) : -1, faces, changed: !!before && shows(before) !== shows(now) };
}

// ---- Pictures ----
function stamp(page, pic, x, y) { for (let j = Math.max(0, -y); j < pic.h && y + j < page.h; j++) for (let i = Math.max(0, -x); i < pic.w && x + i < page.w; i++) { const p = (j * pic.w + i) * 4, a = pic.rgba[p + 3] / 255; if (!a) continue; const q = ((y + j) * page.w + x + i) * 4; for (let k = 0; k < 3; k++) page.rgba[q + k] = page.rgba[q + k] * (1 - a) + pic.rgba[p + k] * a; } }
/** How a value may be written in a file: as it was read, as it is shown, without its cents, with commas. */
const spellings = (f) => { const v = String(f.original?.value ?? f.value ?? ''), whole = v.replace(/\.0+$/, ''), t = String(f.original?.text ?? f.text ?? ''); return [...new Set([v, whole, whole.replace(/\B(?=(\d{3})+(?!\d))/g, ','), t, t.replace(/^\D+/, '')])].filter(Boolean).sort((a, b) => b.length - a.length); };
const placeOf = (line, f) => { for (const w of spellings(f)) for (let i = line.toLowerCase().indexOf(w.toLowerCase()); i >= 0; i = line.toLowerCase().indexOf(w.toLowerCase(), i + 1)) if (!/\p{Nd}/u.test(line[i - 1] || '') && !/\p{Nd}/u.test(line[i + w.length] || '')) return [i, w.length]; return null; };
/** A source file as a card, its text as it is in the file, around the line that matters. fact: where the chosen words stand, in parts of the card, or null. */
function sourcePage(source, size, w, fact, o) {
  const h = Math.round(w * size.h / size.w), rgba = new Uint8Array(w * h * 4), grain = texture('paper', 256, 3), page = { w, h, width: w, height: h, rgba, data: rgba, fact: null }, paper = [250, 245, 234];
  for (let y = 0, i = 0; y < h; y++) for (let x = 0; x < w; x++, i += 4) { const g = ((y & 255) * 256 + (x & 255)) * 4; for (let k = 0; k < 3; k++) rgba[i + k] = Math.min(255, paper[k] + (grain.rgba[g + k] - 236) * .35); rgba[i + 3] = 255; }
  const table = /\.(csv|tsv)$/i.test(source.name), cut = /\.tsv$/i.test(source.name) ? /\t/ : /[,;\t]/, all = source.text.slice(0, 200000).split(/\r?\n/).map((text, i) => ({ text, line: i + 1 })).filter((l) => l.text.trim()), at = fact ? all.findIndex((l) => l.line === fact.ref.line) : -1, from = at > 4 ? at - 2 : 0, lines = all.slice(from, from + 8); if (table && from) lines.unshift(all[0]);
  const side = Math.round(w * .075), room = w - side * 2, fs = Math.round(w * .054), said = (text, more) => label(text, { ...o, size: fs, weight: 450, face: 'sans', ink: '#4c423b', paper: null, pad: 0, align: 'left', lines: 1, width: room, ...more }); let y = Math.round(h * .085);
  lines.forEach((l, n) => {
    const mine = at >= 0 && l.line === fact.ref.line, first = l === all[0], cells = table ? l.text.split(cut).slice(0, 4) : [l.text], how = { size: Math.round(fs * (mine && !table ? 1.24 : first && !table ? 1.12 : 1)), weight: first ? 700 : mine ? 600 : 450, ink: first || mine ? THEMES.ivory.ink : '#4c423b' }; let tall = 0; if (y + how.size > h * .97) return;
    const want = mine && table ? cells.findLastIndex((c) => placeOf(c, fact)) : 0;
    cells.forEach((cell, c) => {
      let text = cell.trim(); if (!text) return; const place = mine && c === want ? placeOf(text, fact) : null; if (place && place[0] > 26 && !table) { const cutAt = (text.lastIndexOf(' ', place[0] - 10) + 1) || place[0]; text = '… ' + text.slice(cutAt); place[0] += 2 - cutAt; }
      const last = table && c === cells.length - 1 && c > 0, col = .56 / Math.max(1, cells.length - 1), pic = said(text, { ...how, ...(table ? { width: Math.round(room * (cells.length > 1 ? c ? col - .03 : .42 : 1)) } : mine ? {} : { lines: 2 }) }), x = !table || !c ? side : last ? w - side - pic.w : side + Math.round(room * (.44 + (c - 1) * col)); stamp(page, pic, x, y); tall = Math.max(tall, pic.h, Math.round(how.size * 1.25));
      if (place) { const until = (k) => k > 0 ? said(text.slice(0, k).replace(/ $/, '\u00a0'), how).w : 0, name = String(fact.label || '').replace(/[^\p{L}\p{N} ]/gu, ''), more = name ? new RegExp('^\\s*' + name, 'iu').exec(text.slice(place[0] + place[1]))?.[0].length || 0 : 0, a = until(place[0]), b = Math.min(pic.w, until(place[0] + place[1] + more)); page.fact = [(x + a) / w, y / h, Math.max(fs * .4, b - a) / w, how.size * 1.25 / h]; }
    });
    if (mine && !page.fact) page.fact = [side / w, y / h, .3, how.size * 1.25 / h];
    y += Math.round(tall + fs * (table ? .62 : .42)); if (table && y < h) for (let x = side; x < w - side; x++) for (let e = 0; e < (n ? 1 : 3); e++) { const q = ((y - Math.round(fs * .34) + e) * w + x) * 4; if (q < rgba.length) for (let k = 0; k < 3; k++) rgba[q + k] *= n ? .86 : .5; }
  });
  return { ...page, version: 'source:' + source.key };
}
const inked = (p, x, y) => p.rgba[(y * p.w + x) * 4 + 1] < 176;
/** From some dots of a number to the whole number: outwards along the line until there is a gap. Pictures: the old one and the new one. box in dots [x0, y0, x1, y1]. */
function wholeWord(pics, [x0, y0, x1, y1]) {
  const { w } = pics[0], tall = y1 - y0 + 1, a = y0 + Math.floor(tall * .12), b = y1 - Math.floor(tall * .12), gap = Math.max(3, tall * .3), any = (x) => { for (let y = a; y <= b; y++) for (const p of pics) if (inked(p, x, y)) return true; return false; };
  for (const s of [-1, 1]) for (let x = s < 0 ? x0 : x1, blank = 0, n = 0; x > 0 && x < w - 1 && blank <= gap && n < w * .3; x += s, n++) if (any(x)) { blank = 0; if (s < 0) x0 = Math.min(x0, x); else x1 = Math.max(x1, x); } else blank++;
  return [x0, y0, x1, y1];
}
/** What differs between two pictures of the same size, as boxes in parts of the picture [x, y, w, h] from its upper left. A number that changed is one box, as a whole. */
export function changesIn(a, b, block = 8) {
  if (!a || !b || a === b || a.w !== b.w || a.h !== b.h) return []; const nx = Math.ceil(a.w / block), ny = Math.ceil(a.h / block), on = new Uint8Array(nx * ny), out = [];
  for (let y = 0; y < a.h; y++) for (let x = 0; x < a.w; x++) { const i = (y * a.w + x) * 4; if (Math.abs(a.rgba[i] - b.rgba[i]) + Math.abs(a.rgba[i + 1] - b.rgba[i + 1]) > 60) on[Math.floor(y / block) * nx + Math.floor(x / block)] = 1; }
  const far = 3; for (let s = 0; s < on.length; s++) if (on[s] === 1) { let q = [s], x0 = nx, x1 = 0, y0 = ny, y1 = 0; on[s] = 2; while (q.length) { const c = q.pop(), x = c % nx, y = Math.floor(c / nx); x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y); for (let j = -1; j <= 1; j++) for (let i = -far; i <= far; i++) { const X = x + i, Y = y + j, k = Y * nx + X; if (X >= 0 && Y >= 0 && X < nx && Y < ny && on[k] === 1) { on[k] = 2; q.push(k); } } } out.push(wholeWord([a, b], [x0 * block, y0 * block, Math.min(a.w, (x1 + 1) * block) - 1, Math.min(a.h, (y1 + 1) * block) - 1])); }
  // Two parts of one number have grown into each other
  for (let i = 0; i < out.length; i++) for (let j = out.length - 1; j > i; j--) { const p = out[i], q = out[j]; if (p[0] <= q[2] && q[0] <= p[2] && p[1] <= q[3] && q[1] <= p[3]) { out[i] = [Math.min(p[0], q[0]), Math.min(p[1], q[1]), Math.max(p[2], q[2]), Math.max(p[3], q[3])]; out.splice(j, 1); j = out.length; } }
  return out.map(([x0, y0, x1, y1]) => [x0 / a.w, y0 / a.h, (x1 - x0 + 1) / a.w, (y1 - y0 + 1) / a.h]);
}
/** The value at the end of a line of the budget */
function valueAt(p, [x, y, w, h]) {
  const y0 = Math.round((y + h * .3) * p.h), y1 = Math.round((y + h * .7) * p.h), left = Math.max(1, Math.round(x * p.w)); let right = Math.min(p.w - 2, Math.round((x + w) * p.w)); const any = (c) => { for (let r = y0; r <= y1; r++) if (inked(p, c, r)) return true; return false; };
  while (right > left && !any(right)) right--; const [a, , b] = wholeWord([p], [right, y0, right, y1]), high = clamp(h * .62, .012, .05); return [a / p.w, y + h / 2 - high / 2, (b - a + 1) / p.w, high];
}
const clear = (p, x, y, w, h) => { const X = Math.floor(x * p.w), Y = Math.floor(y * p.h); if (X < 1) return false; for (let j = 0; j < h * p.h; j += 2) for (let i = 0; i < w * p.w; i += 2) if (X + i < p.w && Y + j < p.h && inked(p, X + i, Y + j)) return false; return true; };
const MX = .0060, MY = .0040;   // how far the light reaches past a number, in metres
const wider = (b, f) => { const w = f < 2 ? W : FW, h = f < 2 ? H : FH; return [b[0] - MX / w, b[1] - MY / h, b[2] + 2 * MX / w, b[3] + 2 * MY / h]; };
/** The writing alone, cut out of a picture, so that it stays dark on a place that lights up. */
function writing(pic, box) {
  const x0 = Math.max(0, Math.floor(box[0] * pic.w)), y0 = Math.max(0, Math.floor(box[1] * pic.h)), w = Math.max(1, Math.min(pic.w - x0, Math.ceil(box[2] * pic.w))), h = Math.max(1, Math.min(pic.h - y0, Math.ceil(box[3] * pic.h))), rgba = new Uint8Array(w * h * 4), at = (x, y) => ((y0 + y) * pic.w + x0 + x) * 4; let dark = at(0, 0), light = 0;
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) { const i = at(x, y); if (pic.rgba[i + 1] < pic.rgba[dark + 1]) dark = i; light = Math.max(light, pic.rgba[i + 1]); }
  const low = pic.rgba[dark + 1], room = Math.max(20, light * .955 - low); for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) { const i = at(x, y), j = (y * w + x) * 4; for (let k = 0; k < 3; k++) rgba[j + k] = pic.rgba[dark + k]; rgba[j + 3] = Math.round(255 * clamp((light * .955 - pic.rgba[i + 1]) / room)); }
  return { w, h, width: w, height: h, rgba, data: rgba };
}

const CARD = '#ecdab9', MOON = [.50, .68, 1], ROOM = [1, .91, .85];   // the night is cool, so that the light of the lamp is the only warm thing
// Every picture the story needs, one after the other, so that a page can breathe in between. Equal pictures are drawn once.
function* draw(P, o) {
  const made = new Map(), width = clamp(Math.round(o.width || 1024), 256, 2048), out = { faces: [], sources: [], tabs: [], names: [], rail: [] }, opt = { ...(o.canvas ? { canvas: o.canvas } : {}), ...(o.make ? { make: o.make } : {}) }, raw = P.versions.at(-1).view.artifacts.find((a) => a.style)?.style.accent, accent = inkOn(raw, THEMES.ivory.paper);
  for (const v of P.versions) { const row = []; for (const face of P.faces) { const doc = face && artifactOf(v.view, face[0]); if (!doc || face[0] === 'slides' && face[1] >= Math.max(1, listOf(doc.slides).length)) { row.push(null); continue; } const [kind, slide] = face, p = { ...opt, w: width, h: Math.round(width * SHAPES[kind][1] / SHAPES[kind][0]), slide, theme: 'ivory' }, key = kind + slide + paperKey(doc, p); if (!made.has(key)) { made.set(key, { ...drawArtifact(doc, p), version: key }); yield; } row.push(made.get(key)); } out.faces.push(row); }
  const name = (text, ink, size = 48) => label(text, { ...opt, size, weight: 600, ink, paper: null, pad: 0, lines: 1, width: 560 });
  for (const [i, s] of P.sources.entries()) { out.sources.push(sourcePage(s, PAGES[i], Math.round(width * .875), i === P.cite ? P.fact : null, opt)); out.names.push(tabPicture(name(s.name, THEMES.ivory.ink), CARD)); yield; }
  P.versions.forEach((v, i) => { const now = i === P.versions.length - 1; out.tabs.push(tabPicture(name(v.name, now ? THEMES.ivory.paper : THEMES.ivory.ink), now ? accent : CARD)); out.rail.push(name(v.name, o.tone === 'day' ? '#170e08' : '#f3dfb8', 64)); });
  out.accent = accent; out.bound = yield* bound(out, o.tone === 'day'); return out;
}
function tabPicture(text, color) { const w = text.w + 116, h = 92, rgba = new Uint8Array(w * h * 4), c = [1, 3, 5].map((i) => parseInt(color.slice(i, i + 2), 16)); for (let i = 0; i < rgba.length; i += 4) { rgba.set(c, i); rgba[i + 3] = 255; } const p = { w, h, width: w, height: h, rgba, data: rgba }; stamp(p, text, 58, Math.round((h - text.h) / 2 + 1)); return p; }
function softLight(most) { const [w, h] = SOFT, rgba = new Uint8Array(w * h * 4); for (let y = 0, i = 0; y < h; y++) for (let x = 0; x < w; x++, i += 4) { const dx = Math.max(0, Math.abs((x + .5) / w * 2 - 1) - .45) / .55, dy = Math.max(0, Math.abs((y + .5) / h * 2 - 1) - .25) / .75, d = Math.min(1, Math.hypot(dx, dy)); rgba.set([255, 255, 255, Math.round(255 * most * (1 - d * d * (3 - 2 * d)))], i); } return { w, h, width: w, height: h, rgba, data: rgba, version: 'soft' }; }
const spectral = (i, n = HUES) => [0, 1, 2].map((k) => { const x = .5 + .5 * Math.cos(2 * Math.PI * (i / n - k / 3)); return .34 + .66 * x * x; });

// The wall behind the desk, painted once: the last warm light low behind the lamp, and the moon (by day the sun) through a window. Linear light, dithered, so that the dark shows no steps.
function backdrop(day) {
  const w = 768, h = 346, rgba = new Uint8Array(w * h * 4), soft = (v, s) => { const k = clamp(v / s + .5); return k * k * (3 - 2 * k); }, edge = (x, a, b, s) => soft(x - a, s) * soft(b - x, s), code = (x) => 255 * (x <= .0031308 ? 12.92 * x : 1.055 * x ** (1 / 2.4) - .055); let seed = 7;
  const [low, high, warm, pane] = day ? [[.56, .525, .47], [.66, .64, .60], [.12, .085, .04], [.34, .32, .27]] : [[.0110, .0105, .0150], [.0050, .0066, .0125], [.082, .050, .030], [.040, .074, .145]];
  for (let y = 0, i = 0; y < h; y++) for (let x = 0; x < w; x++, i += 4) {
    const X = -2 + 4 * (x + .5) / w, Y = 1.8 * (1 - (y + .5) / h), u = (X - .12 - Y * .28) / .56, v = 1 - (Y - .10) / .74, far = Math.hypot((X + .42) / .95, (Y + .02) / .50), glow = Math.exp(-far * far * 1.5), panes = (edge(u, .10, .47, .10) + edge(u, .53, .90, .10)) * (edge(v, .07, .34, .08) + edge(v, .38, .65, .08) + edge(v, .69, .95, .08)) * (.55 + .45 * clamp(1 - v * .6));
    for (let k = 0; k < 3; k++) { seed = (seed * 16807) % 2147483647; rgba[i + k] = clamp(code(mix(low[k], high[k], clamp(Y / .9)) + warm[k] * glow + pane[k] * panes) + seed / 2147483647 - .5, 0, 255); } rgba[i + 3] = 255;
  }
  return { w, h, width: w, height: h, rgba, data: rgba };
}
// ---- Many pictures on a few large ones. Ray tracing has room for eight, and the fast picture has less to change over: wood, the clear things, the small things, and at most five of pages. ----
const RIM = 12, PAGE_MAPS = 5;
/** list: [[key, picture]]. → {maps: [picture], where: {key: [number of the map, u0, v0, u1, v1]}}. Every picture gets a rim of its own edge, so that nothing of its neighbour shows from afar. */
function* pack(list, wide, most, ground) {
  const all = [...new Map(list).entries()].sort((a, b) => b[1].h - a[1].h || b[1].w - a[1].w), W = Math.min(4096, Math.max(wide, ...all.map(([, p]) => p.w + 2 * RIM))), high = Math.max(1, ...all.map(([, p]) => p.h + 2 * RIM)); let bins = [];
  for (const limit of [1, 1.45, 1.9, 2.4, 2.9, 4, 7, 14, 40, 200].map((k) => Math.min(4096, Math.ceil(high * k)))) {
    bins = []; for (const [key, p] of all) { const w = p.w + 2 * RIM, h = p.h + 2 * RIM; let spot = null; for (const b of bins) { const shelf = b.shelves.find((q) => q.x + w <= W && h <= q.h) || (b.y + h <= limit ? (b.shelves.push({ x: 0, y: b.y, h }), b.y += h, b.shelves.at(-1)) : null); if (shelf) { spot = [b, shelf]; break; } } if (!spot) { const b = { y: h, shelves: [{ x: 0, y: 0, h }], in: [] }; bins.push(b); spot = [b, b.shelves[0]]; } spot[0].in.push([key, p, spot[1].x, spot[1].y]); spot[1].x += w; }
    if (bins.length <= most) break;
  }
  const maps = [], where = {};
  for (const [n, b] of bins.entries()) {
    const used = Math.max(...b.shelves.map((q) => q.x)), H = b.y, rgba = new Uint8Array(used * H * 4); new Uint32Array(rgba.buffer).fill(new Uint32Array(Uint8Array.from(ground).buffer)[0]);
    for (const [key, p, X, Y] of b.in) {
      const x0 = X + RIM, y0 = Y + RIM; for (let y = 0; y < p.h; y++) { const at = ((y0 + y) * used + x0) * 4, row = p.rgba.subarray(y * p.w * 4, (y + 1) * p.w * 4); rgba.set(row, at); for (let k = 1; k <= RIM; k++) { rgba.set(row.subarray(0, 4), at - k * 4); rgba.set(row.subarray(row.length - 4), at + (p.w + k - 1) * 4); } }
      const wide_ = (p.w + 2 * RIM) * 4, line = (y) => (y * used + X) * 4; for (let k = 1; k <= RIM; k++) { rgba.copyWithin(line(y0 - k), line(y0), line(y0) + wide_); rgba.copyWithin(line(y0 + p.h - 1 + k), line(y0 + p.h - 1), line(y0 + p.h - 1) + wide_); }
      where[key] = [n, x0 / used, 1 - (y0 + p.h) / H, (x0 + p.w) / used, 1 - y0 / H];
    }
    maps.push({ w: used, h: H, width: used, height: H, rgba, data: rgba }); yield;
  }
  return { maps, where };
}
const packed = (...a) => { const g = pack(...a); let s; do s = g.next(); while (!s.done); return s.value; }, GROUND = [250, 245, 234, 255];
/** The pages on at most five large pictures, and everything small on one */
function* bound(pics, day) {
  const pages = yield* pack(pics.faces.flat().filter(Boolean).map((p) => [p.version, p]), 2 * Math.max(1, ...pics.faces.flat().map((p) => p?.w || 0)) + 4 * RIM, PAGE_MAPS, GROUND);
  const small = yield* pack([['wall', backdrop(day)], ...pics.sources.map((p, i) => ['source' + i, p]), ...pics.names.map((p, i) => ['name' + i, p]), ...pics.tabs.map((p, i) => ['tab' + i, p])], 1840, 1, GROUND); return { pages, small, day };
}

// ---- The lamp: where it stands, and how it must turn so that its light falls on a point ----
const BASE = [-.322, 0, -.130], SIZE = 1.04;
// joint: where the hinge is in the lamp; bulb: where the light is in the head; foot: the middle of the base. All three come from the lamp itself.
function lampTo(point, yaw0, { joint, bulb, foot }) {
  const level = Math.atan2(-(point[2] - BASE[2]), point[0] - BASE[0]) / RAD, yaw = yaw0 + (level - yaw0) * .3; let hinge = 90, roll = 0; const stand = chain(translate(BASE), turnY(yaw), scale(SIZE), translate([-foot[0], .0022 / SIZE, -foot[2]])), hold = (h, r) => chain(translate(joint), rotateXYZ(0, 0, h * RAD), rotateXYZ(r * RAD, 0, -90 * RAD));
  for (let i = 0; i < 5; i++) { const head = move(stand, move(hold(hinge, roll), bulb)), d = norm(applyDir(turnY(-yaw), sub(point, head))); roll = clamp(Math.asin(clamp(-d[2], -1, 1)) / RAD, -58, 58); hinge = 90 + clamp(Math.atan2(d[0], -d[1]) / RAD, -58, 42); }
  return { stand, yaw, hinge, roll, head: chain(stand, hold(hinge, roll)) };
}

// When everything happens, in seconds. A part that has nothing to tell is left out.
function planOf(P, late) {
  const N = P.versions.length - 1, threadAt = P.sources.length ? 2.25 : 1.2, unfoldAt = threadAt + (P.cite >= 0 ? 2.35 : .1), changeAt = unfoldAt + 3.75, step = N > 2 ? 1.35 : 1.65, timeAt = changeAt + (P.changed ? late : 0), restAt = timeAt + (N ? 1.45 + N * step + .25 : 0), home = 1.25 + .6 * N, length = N ? restAt + home + .6 : changeAt + .1;
  return { N, threadAt, unfoldAt, changeAt, timeAt, restAt, length, step, turnAt: timeAt + 1.35, home };
}

/** project: {title?, sources?: [{key, name, text}], fact?: field id, versions: [{name, view}] oldest first}, where a view is what linked.py sends: {title, fields, artifacts, sources}. What is left out comes from the newest view.
 *  options: {canvas | make(w, h)} for paper.mjs, {width} of a page picture, {tone: 'night' | 'day'}, {pictures} from prepare(). Without a canvas the sheets stay blank.
 *  → {scene, length, chapters: [{id, t, end, title, say, rest}], at(t, {aspect}), build(t, {aspect}), moment(back), textures, look, options, changes, pictures}. options are for render(): paper reflects nothing, so that work is left out; at night fx lights the air under the lamp, and a slow chip may leave fx away. textures are at most eight, as many as ray tracing can hold.
 *  at(t) is a scene document with flat sheets, for the workspace and for saving. build(t) is what to draw: {items, lights, camera, materials}, with bent paper, light and pictures. aspect: width by height of the window. */
export function tale(project, options = {}) {
  const P = told(project), day = options.tone === 'day'; let pics = options.pictures || null; if (!pics && (options.canvas || options.make || globalThis.OffscreenCanvas || globalThis.document)) { const g = draw(P, options); let s; do s = g.next(); while (!s.done); pics = s.value; }
  const shown = P.versions.length, last = shown - 1, was = Math.max(0, last - 1), { fact, cite, faces: FACES } = P, card = cite >= 0 ? PAGES[cite] : null;
  const textures = {}, spots = {}, desk = texture('wood', 512, 7); textures.wood = { ...desk, width: desk.w, height: desk.h, data: desk.rgba };
  // Every picture has a place on one of the large ones: spots[key] = [map, u0, v0, u1, v1]
  const hang = ({ maps, where }, name, only = '') => { maps.forEach((m, i) => { textures[name + (i || only)] = m; }); for (const [k, [n, ...uv]] of Object.entries(where)) spots[k] = [name + (n || only), ...uv]; }, clearly = [['soft', softLight(day ? .85 : .16)]], accent = pics?.accent || '#7a3b2e';
  if (pics) { if (pics.bound?.day !== day) { const g = bound(pics, day); let q; do q = g.next(); while (!q.done); pics = { ...pics, bound: q.value }; } hang(pics.bound.pages, 'pages', '0'); hang(pics.bound.small, 'small'); pics.rail.forEach((p, i) => clearly.push(['rail' + i, p])); } else hang(packed([['wall', backdrop(day)]], 64, 1, GROUND), 'small');
  const faceKey = (v, f) => pics?.faces[v]?.[f]?.version || null, spotOn = (box) => [box[0] + box[2] / 2, 1 - box[1] - box[3] / 2];
  // Where a place on a picture is on the open sheet, seen from the front
  const localOf = (f, box) => { const [u, v] = spotOn(box); return f === 0 ? [-W / 2 - W * (1 - u), v * H] : f === 1 ? [(u - .5) * W, v * H] : [W / 2 + u * FW, (4 - f) * (FH + GAP) + v * FH]; };
  // The number of the fact on the sheet in the middle, where the thread arrives. Without such a line it arrives at the title.
  const atBudget = (v) => { const p = pics?.faces[v]?.[1], r = fact && p?.regions?.find((x) => x.block === fact.id); return r ? valueAt(p, r.box) : null; }, goal = atBudget(was) || (pics ? [.40, .075, .20, .035] : [.86, .215, .05, .024]);
  // What the change touches, on every face: boxes in parts of the picture. A box on a line with words lights up; other marks, such as a bar, only change.
  let changes = []; if (pics && P.changed) FACES.forEach((_, f) => { const a = pics.faces[was][f], b = pics.faces[last][f]; if (!a || !b) return; for (const box of changesIn(a, b)) { const y = box[1] + box[3] / 2, line = b.regions?.find((r) => y > r.box[1] && y < r.box[1] + r.box[3]); changes.push({ face: f, box, block: line?.block || null, value: !!line && box[3] < .2 }); } });
  const [gx, gy] = localOf(1, goal), far = (c) => { const [x, y] = localOf(c.face, c.box); return Math.hypot(x - gx, y - gy); };
  const first = (P.cause && changes.find((c) => c.face === 1 && c.block === P.cause.id)) || changes.filter((c) => c.value).sort((a, b) => (a.face !== 1) - (b.face !== 1) || far(a) - far(b))[0] || changes[0] || null;
  if (first) { const [x0, y0] = localOf(first.face, first.box), away = (c) => { const [x, y] = localOf(c.face, c.box); return Math.hypot(x - x0, y - y0) + (c.face === first.face ? 0 : 1); }; changes.sort((a, b) => (a !== first) - (b !== first) || away(a) - away(b)); }
  let lit = 0; changes.forEach((c, i) => { if (c.value && ++lit > LIT) c.value = false; c.ink = 'ink' + i; if (c.value) { const [x, y, w, h] = c.box, m = MX / (c.face < 2 ? W : FW), p = pics.faces[last][c.face], q = pics.faces[was][c.face], dx = w + m * 2.7; c.slip = w < .34 && [p, q].every((k) => clear(k, x - dx - m * .3, y, w + m * .3, h)) ? dx : 0; clearly.push([c.ink, writing(p, wider(c.box, c.face))]); } });
  const others = changes.filter((c) => c !== first), near = others.filter((c) => c.face === first.face), away = others.filter((c) => c.face !== first.face), each = (n, all, most) => all < 2 ? 0 : n / (all - 1) * Math.min(most, .14 * (all - 1));
  // The first number, then what depends on it on the same sheet, then the other sheets, while the eye goes back
  if (first) first.at = .75; near.forEach((c, i) => { c.from = 1.35 + each(i, near.length, .75); c.at = c.from + .5; }); away.forEach((c, i) => { c.from = (near.length ? 2.35 : 1.5) + each(i, away.length, .8); c.at = c.from + .5; });
  const ended = Math.max(1.6, ...changes.map((c) => c.at + .7)), T_ = planOf(P, ended + 1.35), { N, threadAt, unfoldAt, changeAt, timeAt, restAt, length } = T_, told_ = cite >= 0, sure = P.changed, spreadAt = changeAt + (away.length ? away[0].from : ended), tuck = changeAt + ended + .55;
  if (pics?.faces[was][1]) clearly.push(['inkOld', writing(pics.faces[was][1], wider(goal, 1))]);
  const factBox = pics?.sources[cite]?.fact || [.08, .42, .28, .10]; if (pics && told_) clearly.push(['inkFact', writing(pics.sources[cite], [factBox[0] - MX / card.w, factBox[1] - MY / card.h, factBox[2] + 2 * MX / card.w, factBox[3] + 2 * MY / card.h])]);
  hang(packed(clearly, 1024, 1, [255, 255, 255, 0]), 'clear');
  const uvOf = (key) => spots[key]?.slice(1) || [0, 0, 1, 1], partOf = (key, [a, b, c, d]) => { const [u0, v0, u1, v1] = uvOf(key); return [mix(u0, u1, a), mix(v0, v1, b), mix(u0, u1, c), mix(v0, v1, d)]; };

  // ---- What stays the same from picture to picture ----
  const L = lamp(), kept = Object.fromEntries(Object.entries(L.objects).filter(([, o]) => { let r = o; while (r.parent) r = L.objects[r.parent]; return r.id === 'o1'; })), rest = buildMeshes({ ...L, objects: kept, links: [], anim: { ...L.anim, tracks: [] } }, 0), under = (id, top) => { for (let x = id; x; x = kept[x].parent) if (x === top) return true; return false; };
  const worldOf = (id) => { let m = identity(); for (let x = id; x; x = kept[x].parent) { const { t, r, s } = kept[x].transform; m = multiply(chain(translate(t), rotateXYZ(r.map((a) => a * RAD)), scale(s)), m); } return m; }, bodyInv = invert(worldOf('o1')), headInv = invert(worldOf('o9'));
  const lampParts = rest.items.map((it) => ({ ...it, head: under(it.id, 'o9'), rel: multiply(under(it.id, 'o9') ? headInv : bodyInv, it.matrix) })), glowMat = L.materials.m4 ? 'm4' : null, joints = { joint: kept.o8.transform.t, bulb: L.lights.l1.pos, foot: kept.o2.transform.t };
  const top = { ...flat(-2, -1.05, 2, 1.4, 0), uv: Float32Array.from([0, 0, 5.46, 0, 5.46, 3.35, 0, 3.35]) }, I = identity();
  const upright = (x0, y0, x1, y1, z) => { const m = piece({}, [x0, y0, x1, y1], { mats: [0] }); for (let i = 2; i < m.pos.length; i += 3) m.pos[i] += z; return m; }, wall = upright(-2, 0, 2, 1.8, -1.05); wall.uv = Float32Array.from([[0, 1], [2, 1], [0, 3], [2, 3]].flatMap(([a, b]) => [uvOf('wall')[a], uvOf('wall')[b]]));
  const RAIL = .218 + SIDE * N, back = Z0 - DEEP * N - .04, rail = flat(RAIL - .0011, back, RAIL + .0011, Z0 + .045, 'brass'), tick = flat(-.0085, -.0009, .0085, .0009, 'brass'), bead = strand([[0, 0, 0], [0, .0006, 0], [0, .0034, 0], [0, .0042, 0]], (u) => u > .9 ? .0036 : u > .5 ? .0052 : .0056, ['brass']), cap = flat(-.0036, -.0036, .0036, .0036, 'brass', .0042);
  { const n = 20, pos = [0, .0042, 0], nor = [0, 1, 0], uv = [.5, .5], idx = []; for (let i = 0; i < n; i++) { const a = i / n * 2 * Math.PI; pos.push(Math.cos(a) * .0037, .0042, -Math.sin(a) * .0037); nor.push(0, 1, 0); uv.push(0, 0); idx.push(0, i + 1, (i + 1) % n + 1); } Object.assign(cap, { pos: Float32Array.from(pos), nor: Float32Array.from(nor), uv: Float32Array.from(uv), idx: Uint32Array.from(idx), groups: [{ start: 0, count: n * 3, mat: 'brass' }] }); }
  const signs = P.versions.map((_, v) => { const p = pics?.rail[v]; if (!p) return null; const high = .036, wide = high * .50 * p.w / p.h, k = Math.min(1, .15 / wide); return flat(.0135, -high * k / 2, .0135 + wide * k, high * k / 2, 'sign' + v, 0, uvOf('rail' + v)); });
  const page = { rough: .9, metal: 0, wrap: 'clamp', color: [1, 1, 1] }, plain = { rough: .92, metal: 0, color: [.955, .925, .865] }, fixed = { ...rest.materials, desk: { color: day ? [.74, .645, .55] : [.46, .385, .335], rough: .40, map: 'wood' }, wall: { color: [1, 1, 1], rough: 1, map: spots.wall[0], wrap: 'clamp' }, plain, back: { ...plain, color: [.90, .86, .79] }, tab: { ...page, color: [.925, .855, .725] }, soft: { color: [0, 0, 0], rough: 1, map: 'clear', wrap: 'clamp', emit: [1, 1, 1] }, sheath: { color: [.98, .99, 1], rough: .06, alpha: .16, ior: 1.5 }, brass: { color: [.90, .70, .42], metal: 1, rough: .34, emit: day ? 0 : .34 } };
  for (const k of Object.keys(textures)) if (k !== 'wood') fixed['p:' + k] = { ...page, map: k };
  if (spots.soft) fixed.ink = { ...page, map: spots.soft[0], emit: [1e-4, 1e-4, 1e-4] };   // what shines, however little, throws no shadow when rays are traced
  const paperOf = (key, blank = 'plain') => spots[key] ? 'p:' + spots[key][0] : blank, hueMats = (set) => Array.from({ length: HUES }, (_, i) => set + i), RUN = hueMats('run'), PULSE = hueMats('pulse'), SEAM = hueMats('seam');
  // Sheets that did not bend since the last picture are given again as the same object, so that nothing is sent to the graphics chip twice
  const cache = new Map(), once = (slot, key, make) => { const c = cache.get(slot); if (c && c.key === key) return c.mesh; const mesh = make(); cache.set(slot, { key, mesh }); return mesh; }, r5 = (x) => Math.round((x || 0) * 2e3) / 2e3;

  // ---- Time ----
  /** How far back one looks: 0 is now, 1 the version before. Even in itself; each part of a step has its own softness. */
  // The way home is even too, with soft ends: every wing gets the time to open
  const homeward = (x) => { const r = .24, y = clamp(x), v = 1 / (1 - r); return y < r ? v * y * y / (2 * r) : y > 1 - r ? 1 - v * (1 - y) ** 2 / (2 * r) : v * (y - r / 2); };
  const past = (t) => { if (!N) return 0; const x = clamp((t - T_.turnAt) / T_.step, 0, N), i = Math.min(N - 1, Math.floor(x)); return (i + (x - i)) * (1 - homeward((t - restAt) / T_.home)); };
  // Where on the line of time that is, with a short stay at every version
  const seenAt = (t) => { const p = past(t), i = Math.floor(p); return i + ease.inOut((p - i - .10) / .72); };
  const apart = (t) => N ? span(t, timeAt + .05, timeAt + 1.25) * (1 - span(t, restAt + T_.home - .75, restAt + T_.home + .35)) : 0;
  // A sheet that comes to lie on the desk: down along a shallow way, its near edge first, then it rolls out flat
  const arrive = (t, a, from, time = 1.45) => { const s = clamp((t - a) / time), go = 1 - (1 - s) ** 3, lay = ease.inOut((s - .26) / .74); return { seen: s > .002, off: [from[0] * (1 - go), from[1] * (1 - ease.inOut(s / .84)) * (1 - go * .5), from[2] * (1 - go)], tilt: 46 * (1 - ease.inOut((s - .14) / .68)), ky: mix(7.5 * (1 - s * .4), 0, lay), lay }; };
  const sourcePose = (i, t) => { const p = PAGES[i], a = arrive(t, -.50 + i * .34, [-.05 + i * .11, .26, -.20], 1.6), curl = 3.4 * a.lay, m = chain(translate(add([p.x, .0004 + i * .0008, p.z], a.off)), turnY(p.r + (1 - a.lay) * (i ? 13 : -12)), turnX(-90 + a.tilt)); return { seen: a.seen, m, bend: { ky: a.ky + curl, cy: p.h * mix(0, .60, a.lay) }, p }; };

  // ---- The folding screen: faces hinged at their edges. The free end of a wing comes later than its hinge, so the paper bends by its speed. ----
  const wings = (t, i) => {
    const f = clamp(past(t) - i), shut = (a, b) => 1 - ease.inOut((f - a) / (b - a)), front = i === 0, open = (a, b) => front ? span(t, unfoldAt + a, unfoldAt + b) : 1, wing = WING;
    return { left: mix(-180, wing, open(.80, 2.10) * shut(.20, .62)), right: mix(180, -wing, open(1.25, 2.50) * shut(.12, .56)), // The two outer slides cover the same place, so one goes after the other: the upper one lies outside
      high: open(2.0, 2.85) * shut(.14, .34), low: open(2.5, 3.35) * shut(.0, .22) };
  };
  const LAG = .045;
  function screen(t, i) { // i: 0 is now
    const f = clamp(past(t) - i), sep = apart(t), front = i === 0, came = arrive(t, .15 + (P.sources.length ? .5 : -.65), [.20, .34, -.26], 1.6), before = front && t < unfoldAt, up = front ? span(t, unfoldAt, unfoldAt + 1.2) : 1, go = ease.inOut(f / .66), lay = ease.inOut((f - .46) / .54), tall = STAND * up * (1 - lay);
    const a_ = wings(t, i), b_ = wings(t - LAG, i), late = (k, g) => clamp((a_[k] - b_[k]) * RAD / LAG * g, -8, 8), still = (1 - lay), // Paper cannot go through the sheet it lies on: it bends no more than its hinge has opened
      own = (k, opened, wide) => Math.max(k, -1.5 * Math.max(0, opened) * RAD / wide), kl = own(-late('left', 1.25), a_.left + 180, W), kr = own(late('right', 1.25), 180 - a_.right, FW), kh = own(-late('high', Math.PI * 1.5), a_.high * 180, FH), kb = own(-late('low', Math.PI * 1.5), a_.low * 180, FH), left = (a_.left + 180) / (180 + WING), right = (180 - a_.right) / (180 + WING);
    const flex = (front ? -2.4 * hill(t, unfoldAt + .02, unfoldAt + 1.2) + (before ? came.ky + 1.6 * came.lay : 1.6 * (1 - up)) : 0) - 2.6 * hill(f, .46, 1) + 1.2 * lay, cy = before ? H * .66 * came.lay : front && up < 1 ? H * .66 * (1 - up) : H * .6 * lay, body = { ky: flex, cy }, folded = a_.high < .001 && a_.low < .001;
    const angle = before ? came.tilt : tall, z0 = Z0 - i * DEEP * sep, z = mix(z0, PILE.z - .002 * i, go), x = mix(i * SIDE * sep, PILE.x + .005 * i, go), off = before ? came.off : [0, 0, 0], a = angle * RAD;
    const root = (lift) => chain(translate([x + off[0], off[1] + lift, z + H * Math.cos(a) + off[2]]), turnY(lay * (i % 2 ? 2.2 : -2.6)), turnX(angle - 90)), folds = (o) => (1 - o) * 180, thin = .0004;
    // Hinges. Shut wings lie behind the sheet; each has its own place in the pile.
    const L_ = chain(translate([-W / 2, 0, -thin * (1 - left)]), turnY(a_.left)), R_ = chain(translate([W / 2 + GAP * right, 0, -thin * 4 * (1 - right)]), turnY(a_.right)), mid = FH + GAP, calm = .5 * still;
    const T_h = chain(R_, translate([0, mid + FH + GAP / 2, -2 * thin * (1 - a_.high)]), turnX(-folds(a_.high)), translate([0, GAP / 2, 0])), B_h = chain(R_, translate([0, mid - GAP / 2, -thin * (1 - a_.low)]), turnX(folds(a_.low)), translate([0, -GAP / 2 - FH, 0]));
    // A slide that is folded over lies on its face, so the bend of the strip is the other way round on it
    const over = (o) => Math.cos(folds(o) * RAD), kxR = kr + calm * right, faces = [{ m: L_, box: [-W, 0, 0, H], y: 0, bend: { ky: flex * turned(a_.left), cy, kx: kl + calm * left } }, { m: I, box: [-W / 2, 0, W / 2, H], y: 0, bend: body }, { m: T_h, box: [0, 0, FW, FH], y: 0, bend: { kx: kxR * over(a_.high), ky: kh, cy: 0 } }, { m: chain(R_, translate([0, mid, 0])), box: [0, 0, FW, FH], y: mid, bend: { kx: kxR, ky: folded ? flex * turned(a_.right) : 0, cy } }, { m: B_h, box: [0, 0, FW, FH], y: 0, bend: { kx: kxR * over(a_.low), kb, cy: FH } }];
    // A wing that is quite shut is hidden behind its sheet; left out, it cannot shine through from afar
    faces.forEach((q, k) => { q.shown = !!FACES[k] && !(k === 0 && left <= .001 || k > 1 && right <= .001 || k === 2 && a_.high <= .001 || k === 4 && a_.low <= .001); });
    // It never goes through the desk: whatever hangs lowest just touches it
    let lowest = Infinity; const r0 = root(0); for (const q of faces) if (q.shown) { const m = multiply(r0, q.m); for (const [px, py] of [[q.box[0], 0], [q.box[2], 0], [q.box[0], q.box[3]], [q.box[2], q.box[3]]]) { const s = bent(q.bend, px, py + q.y); lowest = Math.min(lowest, move(m, [s.p[0], s.p[1] - q.y, s.p[2]])[1] - off[1]); } }
    const m0 = root(-lowest + .0012 + hill(f, .1, .9) * .012 + lay * .0022 * (i + 1)); faces.forEach((q) => { q.world = multiply(m0, q.m); });
    const on = (face, u, v, h = .0004) => { const q = faces[face], s = bent(q.bend, mix(q.box[0], q.box[2], u), v * q.box[3] + q.y), p = add(s.p, mul(s.n, h)); return { p: move(q.world, [p[0], p[1] - q.y, p[2]]), n: norm(applyDir(q.world, s.n)) }; };
    return { faces, on, seen: front ? t >= unfoldAt || came.seen : sep > .004, up, f, sep };
  }

  // ---- The thread and where the lamp looks ----
  function thread(t, now_) {
    const [q, r] = spotOn(goal), end = now_.on(1, q, r, .0010); if (!told_) return { curve: [end.p, end.p, end.p, end.p], from: 1, to: 0, start: end.p, end };
    const src = sourcePose(cite, t), u = factBox[0] + factBox[2] / 2, v = 1 - factBox[1] - factBox[3] / 2, s = bent(src.bend, (u - .5) * card.w, v * card.h), a = move(src.m, add(s.p, mul(s.n, .0010))), taut = span(t, threadAt + 1.6, threadAt + 2.6), high = mix(.150, .100, taut), way = sub(end.p, a);
    const c = [a, add(a, [way[0] * .10, high, way[2] * .30]), add(end.p, add(mul(end.n, mix(high, .07, now_.up)), [mix(-.02, .05, now_.up), mix(0, .055, now_.up), 0])), end.p];
    // When the sheet stands, the light of the thread goes into it, and from there along its folded edges
    return { curve: c, from: span(t, unfoldAt - .05, unfoldAt + .95), to: span(t, threadAt + .55, threadAt + 1.85), start: a, end };
  }
  const middleOf = (t) => { const p = seenAt(t), i = Math.min(last, Math.floor(p)), k = p - i, a = i ? [i * SIDE, H / 2, Z0 - i * DEEP] : screen(t, 0).on(1, .5, .5).p, at_ = (n) => [n * SIDE, H * .5, Z0 - n * DEEP + .013]; return i === 0 && k < 1e-6 ? lerp(a, at_(0), span(t, timeAt, timeAt + 1)) : lerp(at_(i), at_(Math.min(last, i + 1)), k); };
  // While one number changes, the light closes in on its sheet; it opens again as the change reaches the others
  const closeIn = (t) => sure ? span(t, changeAt - .1, changeAt + .9) * (1 - span(t, spreadAt - .2, spreadAt + 1)) : 0;
  function aim(t, now_, line) {
    const middle = (k) => FACES[k] ? now_.on(k, .5, .5).p : now_.on(1, .5, .5).p, low = (p) => [p[0], p[1] * .4, p[2]], tip = bezier(line.curve, line.to), cards = P.sources.length > 1 ? [-.130, 0, .190] : P.sources.length ? [-.19, 0, .16] : middle(1);
    let p = told_ ? lerp(cards, lerp(line.start, cards, .35), span(t, threadAt - .7, threadAt + .3)) : cards; if (told_) p = lerp(p, low(tip), span(t, threadAt + .40, threadAt + .95)); p = lerp(p, middle(1), span(t, unfoldAt - .3, unfoldAt + .8));
    p = lerp(p, lerp(middle(1), middle(0), .55), span(t, unfoldAt + .9, unfoldAt + 1.8)); p = lerp(p, lerp(middle(1), middle(3), .85), span(t, unfoldAt + 1.75, unfoldAt + 2.8)); p = lerp(p, lerp(middle(1), middle(3), .16), span(t, unfoldAt + 2.7, unfoldAt + 3.7)); if (sure) p = lerp(p, middle(first?.face ?? 1), closeIn(t));
    if (!N) return p; const m = middleOf(t); return lerp(p, [m[0], m[1], mix(Z0, m[2], .3)], span(t, timeAt, timeAt + .9));   // the lamp leans back only a little, or its shade would hide the sheet
  }
  // The eye: [from, until, where it stands, where it looks, angle, half the width that must be seen there]. Between two of them it rests, or moves on slowly.
  // half may depend on the shape of the window: in a wide one the change is seen on all sheets at once, in a narrow one the eye goes to the number first.
  const HERO = [[-.022, .268, .925], [-.056, .158, -.03], 31, .30], shots = [[0, 0, [-.150, .335, 1.02], [-.105, .155, .02], 32, .30], [.10, 2.15, [-.110, .475, .585], [-.112, .012, .112], 32, .215]];
  if (told_) shots.push([threadAt + .15, threadAt + 2.1, [-.058, .455, .560], [-.086, .030, .078], 32, .215]);
  shots.push([unfoldAt - .1, unfoldAt + 2.9, ...HERO]);
  if (sure) shots.push([changeAt - .15, changeAt + 1.05, [.004, .168, .485], [-.012, .1065, Z0], 31, (a) => mix(.094, .232, clamp((a - .8) / .5))], [spreadAt - .35, spreadAt + 1.0, [.004, .168, .485], [-.012, .1065, Z0], 31, .232]);
  // The more versions, the further back the line of time goes, and the eye with it
  const more_ = Math.max(0, N - 2), line_ = [.026, .046, .010 - .042 * more_];
  if (N) shots.push([timeAt - .2, timeAt + 1.4, add(line_, mul([.164, .459, .790], 1 + .13 * more_)), line_, 32, (a) => mix(.46, .335, clamp((a - .5) / .8))], [restAt + .15, length - .1, ...HERO]);
  const cams = shots.map((s) => ({ eye: s[2], target: s[3], up: [0, 1, 0], fov: s[4] })), frames = new Map();
  // In a narrow window the eye stands further away, so that what matters stays in the picture
  const waysFor = (aspect) => { const a = Math.round(clamp(Number(aspect) || 1.6, .3, 4) * 50) / 50; if (!frames.has(a)) { const list = cams.map((c, i) => { const d = sub(c.eye, c.target), k = Math.max(1, (typeof shots[i][5] === 'function' ? shots[i][5](a) : shots[i][5]) / (Math.hypot(...d) * Math.tan(c.fov * RAD / 2) * a)); return { ...c, eye: add(c.target, mul(d, k)) }; }); if (frames.size > 40) frames.clear(); frames.set(a, { list, ways: list.slice(1).map((c, i) => flight(list[i], c, { arc: .35 })) }); } return frames.get(a); };
  const cameraAt = (t, aspect) => { const { list, ways } = waysFor(aspect); let i = 0; while (i < ways.length && t > shots[i + 1][0]) i++; const c = i ? ways[i - 1](span(t, shots[i][0], shots[i][1])) : list[0], z = -seenAt(t) * DEEP * .22 * (N ? 1 : 0); return z ? { ...c, eye: add(c.eye, [0, 0, z]), target: add(c.target, [0, 0, z]) } : c; };

  function state(t, aspect) {
    const screens = []; for (let i = 0; i < shown; i++) screens.push(screen(t, i)); const now_ = screens[0], line = thread(t, now_), target = aim(t, now_, line), whole = span(t, unfoldAt + .4, unfoldAt + 2.8), near_ = closeIn(t), on = mix(.72, 1, span(t, 0, 1.2)), sep = apart(t);
    return { screens, line, target, lamp: lampTo(target, mix(-14, -44, span(t, unfoldAt - .1, unfoldAt + 2.2)), joints), cone: mix(mix(mix(62, 128, whole), 132, sep), 104, near_), power: on * mix(mix(.235, .215, whole), .30, sep) * mix(1, 1.04, near_), fill: mix(mix(.42, .70, whole), .52, near_), on, whole, sep, camera: cameraAt(t, aspect) };
  }

  /** Everything to draw at t. The meshes belong to this story: do not change them. */
  function build(time, { aspect = 1.6 } = {}) {
    const t = clamp(Number.isFinite(time) ? time : 0, 0, length), s = state(t, aspect), now_ = s.screens[0], items = [], mats = { ...fixed }, lift = (set, k) => { for (let i = 0; i < HUES; i++) mats[set + i] = { color: day ? spectral(i) : [.02, .02, .02], rough: .4, emit: spectral(i).map((c) => c ** 1.6 * k) }; };
    const put = (id, mesh, matrix, more = {}) => { items.push({ id, mesh, matrix, mat: null, ...more }); }, glow = (color, k) => ({ ...fixed.soft, emit: color.map((c) => c * k) });
    put('desk', top, I, { mat: 'desk' }); put('wall', wall, I, { mat: 'wall', cast: false }); 
    for (const p of lampParts) items.push({ id: 'lamp:' + p.id, mesh: p.mesh, matrix: multiply(p.head ? s.lamp.head : s.lamp.stand, p.rel), mat: p.mat });
    if (glowMat) mats[glowMat] = { ...rest.materials[glowMat], emit: 1.7 * s.on };
    // The two files, each with its name on a tab
    for (let i = 0; i < P.sources.length; i++) {
      const p = sourcePose(i, t); if (!p.seen) continue; const b = { ky: r5(p.bend.ky), cy: r5(p.bend.cy) }, { w, h } = p.p, name = pics?.names[i], wide = name ? Math.min(w * .72, TAB * name.w / name.h) : .05, key = b.ky + ' ' + b.cy;
      put('source' + i, once('source' + i, key, () => piece(b, [-w / 2, 0, w / 2, h], { uv: uvOf('source' + i), back: true, mats: [paperOf('source' + i), 'back'] })), p.m);
      put('name' + i, once('name' + i, key, () => ear(b, -w / 2 + .007, h - .0012, wide, TAB, -.0002, [paperOf('name' + i, 'tab'), 'tab'], uvOf('name' + i))), p.m);
    }
    // The line of time: brass let into the desk, a mark and a name for every version, and a bead at the one in front
    if (s.sep > .004) {
      const long = (Z0 + .045 - back) * s.sep; put('rail', rail, chain(translate([0, .0003, (Z0 + .045) * (1 - s.sep)]), scale([1, 1, s.sep])), { cast: false });
      for (let i = 0; i <= last; i++) { const z = Z0 - i * DEEP, k = clamp(((Z0 + .045 - z) / long < 1 ? 1 : 0) * span(s.sep, clamp((Z0 + .045 - z) / (Z0 + .045 - back)) * .9, 1)); if (k <= .01) continue; put('tick' + i, tick, chain(translate([RAIL, .0004, z]), scale([k, 1, 1])), { cast: false }); const sign = signs[last - i]; if (sign) { const here = clamp(1 - Math.abs(seenAt(t) - i)), name = 'sign' + (last - i), bright = mix(.42, 1.5, here) * k; mats[name] = { ...fixed.ink, emit: (day ? [1e-4, 1e-4, 1e-4] : [1, .88, .68]).map((c) => c * bright) }; put(name, sign, translate([RAIL, .0005, z]), { cast: false }); } }
      const z = Z0 - seenAt(t) * DEEP, k = s.sep; put('bead', bead, chain(translate([RAIL, 0, z]), scale(k))); put('bead:top', cap, chain(translate([RAIL, 0, z]), scale(k)), { cast: false });
    }
    // The sheets, version by version
    const changing = sure && t < tuck + .5;
    s.screens.forEach((c, i) => {
      if (!c.seen) return; const v = last - i;
      c.faces.forEach((f, k) => {
        if (!f.shown) return; const mine = changes.filter((x) => x.face === k), done = i || !sure || !changing && t > changeAt || t > changeAt + 1 && !mine.length && t > changeAt + ended || mine.length && t >= changeAt + Math.max(...mine.map((x) => x.at)) + .6, key = faceKey(done ? v : was, k), b = { kx: r5(f.bend.kx), ky: r5(f.bend.ky), kb: r5(f.bend.kb), cy: r5(f.bend.cy) }, id = 'sheet' + v + '.' + k;
        f.done = done; put(id, once(id, [b.kx, b.ky, b.kb, b.cy, f.y, key].join(' '), () => piece(b, f.box, { uv: uvOf(key), back: true, y: f.y, mats: [paperOf(key), 'back'] })), f.world);
      });
      // A tab with the name of the version comes up behind the budget
      if (s.sep > .01 && N) { const p = pics?.tabs[v], wide = p ? Math.min(.085, TAB * p.w / p.h) : .05, x = -W / 2 + .006 + i % 3 * .046, f = c.faces[1], b = { ky: r5(f.bend.ky), cy: r5(f.bend.cy) }, rise = r5(TAB * 1.02 * ease.out(s.sep) * 50) / 50; put('tab' + v, once('tab' + v, [b.ky, b.cy, rise].join(' '), () => ear(b, Math.min(x, W / 2 - wide), H - TAB * 1.04 + rise, wide, TAB, -.00022, [paperOf('tab' + v, 'tab'), 'tab'], uvOf('tab' + v))), f.world); }
    });
    // Light on the fact and on the numbers: only on those that changed
    const halo = (id, f, box, k, matrix, ink) => { if (k < .004) return; const [x, y, w, h] = box, [x0, y0, x1, y1] = f.box, X = (u) => mix(x0, x1, u), Y = (v) => mix(y0, y1, v), at = [X(x) - MX, Y(1 - y - h) - MY, X(x + w) + MX, Y(1 - y) + MY], m = 'soft:' + id, bend = [f.bend.kx, f.bend.ky, f.bend.kb, f.bend.cy].map(r5).join(' ') + ink; mats[m] = day ? { ...fixed.soft, rough: .9, emit: [0, 0, 0], color: [1, mix(.92, .74, k), mix(.82, .30, k)] } : glow([1, .60, .17], 3.6 * k); if (spots[ink]) put(id + ':ink', once(id + ':ink', bend, () => piece(f.bend, at, { uv: uvOf(ink), y: f.y || 0, lift: .00046, mats: ['ink'] })), matrix, { cast: false }); put(id, once(id, bend, () => piece(f.bend, at, { uv: uvOf('soft'), y: f.y || 0, lift: .00026, mats: [m] })), matrix, { cast: false }); };
    const fade = 1 - span(t, unfoldAt + 2.6, unfoldAt + 3.6);
    if (told_) { const src = sourcePose(cite, t), found = span(t, threadAt + .02, threadAt + .5); halo('fact', { bend: src.bend, box: [-card.w / 2, 0, card.w / 2, card.h] }, factBox, found * mix(1, .55, span(t, threadAt + 1.2, threadAt + 2.1)) * mix(.45, 1, fade) * (1 - span(t, timeAt + .1, timeAt + .9) * (N ? 1 : 0)), src.m, 'inkFact'); }
    const budget = now_.faces[1], born = told_ ? span(t, threadAt + 1.65, threadAt + 2.05) : 0; if (t < changeAt + .6 || !sure) halo('number', budget, goal, born * mix(1, .55, span(t, unfoldAt, unfoldAt + .8)) * (sure ? 1 - span(t, changeAt + .1, changeAt + .55) : mix(.35, 1, fade)) * (N ? 1 - span(t, timeAt, timeAt + .7) : 1), budget.world, 'inkOld');
    // Old becomes new. The old number is a slip of paper: it moves aside and stays for a moment, so that both can be read, then it goes in under the new one.
    // Where there is no room beside the number, the slip opens upwards like a leaf. A mark without words changes from left to right.
    const bars = [];
    if (sure && t > changeAt && t < timeAt + .8) changes.forEach((c, n) => {
      const f = now_.faces[c.face], a = changeAt + c.at, k = span(t, a, a + (c === first ? .72 : .55)), [x, y, w, h] = c.box, [x0, , x1, y1] = f.box, X = (u) => mix(x0, x1, u), v0 = 1 - y - h, v1 = 1 - y, fresh = faceKey(last, c.face), old = faceKey(was, c.face); if (!spots[fresh] || !spots[old]) return;
      if (k > 0 && !f.done) { const until = c.value ? x + w : x + w * k; put('new' + n, piece(f.bend, [X(x), v0 * y1, X(until), v1 * y1], { uv: partOf(fresh, [x, v0, until, v1]), y: f.y, lift: .00012, mats: [paperOf(fresh)] }), f.world, { cast: false }); if (!c.value && k < 1) bars.push([now_.on(c.face, until, v0, .0007).p, now_.on(c.face, until, v1, .0007).p, Math.min(1, k * 8, (1 - k) * 8)]); }
      if (!c.value || k <= 0) return; const e = MY * .45 / y1, y0_ = Math.max(0, v0 - e), y1_ = Math.min(1, v1 + e);
      if (c.slip) {
        const end = changeAt + Math.max(c.at + 1.5, Math.min(ended + .1, c.at + 2.6)), gone = span(t, end, end + .55), at = -c.slip * k * (1 - gone), slot = gone > 0 ? x - (c.slip - w) * .5 : 2, m = .0012 / (c.face < 2 ? W : FW), from = x - m, to = Math.min(x + w + m, slot - at); // under the edge of the light it is out of sight
        if (gone < 1 && to - from > 1e-4) put('old' + n, piece(f.bend, [X(from + at), y0_ * y1, X(to + at), y1_ * y1], { uv: partOf(old, [from, y0_, to, y1_]), y: f.y, lift: .0009 + .0011 * Math.min(1, k * 5) * (1 - gone * .6), back: true, mats: [paperOf(old), 'back'] }), f.world);
      } else if (k < 1) { const turn = k * 96 * RAD, high = (y1_ - y0_) * y1 * (1 - ease.in((k - .55) / .45)), low = [0, 1].map((q) => { const s_ = bent(f.bend, X(x + w * q), y1_ * y1 + f.y), up = .0009 + Math.sin(turn) * high, p = add(s_.p, mul(s_.n, up)); return { t: add(s_.p, mul(s_.n, .0009)), b: [p[0], p[1] - Math.cos(turn) * high, p[2]] }; }), pts = [low[0].b, low[1].b, low[1].t, low[0].t].map((p) => [p[0], p[1] - f.y, p[2]]), nn = [0, Math.sin(turn), Math.cos(turn)], sides = [1, -1], [u0, w0, u1, w1] = partOf(old, [x, y0_, x + w, y1_]); put('old' + n, { pos: Float32Array.from([...pts, ...pts].flat()), nor: Float32Array.from(sides.flatMap((d) => [0, 1, 2, 3].flatMap(() => nn.map((q) => q * d)))), uv: Float32Array.from(sides.flatMap(() => [u0, w0, u1, w0, u1, w1, u0, w1])), idx: Uint32Array.from([0, 1, 2, 0, 2, 3, 4, 6, 5, 4, 7, 6]), groups: [{ start: 0, count: 6, mat: paperOf(old) }, { start: 6, count: 6, mat: 'back' }] }, f.world); }
      halo('lit' + n, f, c.box, (hill(t, a + .1, a + 1.1) * .45 + mix(1, .5, span(t, tuck, tuck + .6))) * span(t, a + .12, a + .5) * (1 - span(t, timeAt - .1, timeAt + .7)), f.world, c.ink);
    });
    // The thread itself, brighter while it runs
    const l = s.line, running = 1 - span(t, threadAt + 1.8, threadAt + 2.8), glass = (id, points, r) => put(id, strand(points, r, ['sheath']), I, { cast: false });
    lift('run', mix(1.25, 2.5, running) * (day ? .75 : 1)); if (l.to > .002 && l.from < .998) { const n = Math.max(6, Math.round(72 * (l.to - l.from))), p = between(l.curve, l.from, l.to, n); put('thread', strand(p, (u) => .00058 * Math.min(1, .35 + 9 * u), RUN, l.from * 72), I, { cast: false }); glass('thread:glass', p, .00125); }
    // Light that runs along the folded edges as they open, and stays there as a thin edge of glass
    const seam = (id, k, face, a, b) => { if (k <= .003 || !now_.faces[face].shown) return; const n = Math.max(3, Math.round(HUES * 2 * k)), p = Array.from({ length: n + 1 }, (_, i) => { const q = lerp([...a, 0], [...b, 0], k * i / n); return now_.on(face, q[0], q[1], .0008).p; }); put(id, strand(p, .00036, SEAM), I, { cast: false }); glass(id + ':glass', p, .0009); };
    if (t > unfoldAt) { const out = clamp(1 - now_.f * 12), lit_ = 1 - span(t, unfoldAt + 2.9, changeAt + .1); lift('seam', mix(.40, 1.7, lit_) * mix(1, .6, s.sep) * out); if (out > 0) { if (FACES[0]) seam('edge0', span(t, unfoldAt + .45, unfoldAt + 1.25) * out, 1, [0, 1], [0, 0]); if (FACES[3]) seam('edge1', span(t, unfoldAt + .95, unfoldAt + 1.75) * out, 1, [1, 1], [1, 0]); if (FACES[2]) seam('edge2', span(t, unfoldAt + 2.0, unfoldAt + 2.7) * out, 3, [0, 1], [1, 1]); if (FACES[4]) seam('edge3', span(t, unfoldAt + 2.2, unfoldAt + 2.9) * out, 3, [0, 0], [1, 0]); } }
    // From the changed number to all that depends on it, one after the other
    lift('pulse', day ? 1.7 : 2.3); if (first && t > changeAt + first.at && t < changeAt + ended + .4) { const [u, v] = spotOn(first.box), a = now_.on(first.face, u, v, .0010); others.forEach((c, i) => { if (!c.value) return; const g = t - changeAt - c.from, k = ease.inOut(g / .56), from = ease.inOut((g - .30) / .62); if (k <= 0 || from >= .995) return; const [q, r] = spotOn(c.box), b = now_.on(c.face, q, r, .0010), dist = Math.hypot(...sub(b.p, a.p)), out = .010 + dist * .20, side = c.face === first.face ? [.016 + dist * .20, 0, 0] : [0, .02 + dist * .10, 0], curve = [a.p, add(a.p, add(mul(a.n, out), side)), add(b.p, add(mul(b.n, out), side)), b.p]; if (k - from > .004) put('wave' + i, strand(between(curve, from, k, 26), (e) => .00036 * Math.min(1, .25 + 6 * e, .25 + 6 * (1 - e)), PULSE, k * 40), I, { cast: false }); }); }
    bars.forEach(([a, b, k], i) => { const p = between([a, lerp(a, b, .33), lerp(a, b, .67), b], 0, 1, 7); put('bar' + i, strand(p, .0002 + .0002 * k, PULSE, i * 3), I, { cast: false }); });
    // Only the strongest light throws shadows: soft shadows are most of the work of a picture.
    // Lights: the lamp, the window, the light that comes back from the room, and the small light at the end of the thread. Always four, so that none is taken away while something moves.
    const lp = move(s.lamp.head, joints.bulb), moving = told_ ? hill(clamp((t - threadAt - .35) / 1.75), 0, 1) : 0, lands = told_ ? hill(t, threadAt + 1.35, threadAt + 2.9) : 0, end = lerp(bezier(l.curve, l.to), l.end.p, 0);
    const lights = [{ id: 'l1', type: 'spot', pos: lp, dir: norm(sub(s.target, lp)), color: [1, .895, .76], intensity: s.power * (day ? .45 : 1), angle: s.cone * RAD / 2, size: .034, glow: 0, shadow: !day }, { id: 'l2', type: 'sun', pos: [-.6, 1, .9], dir: day ? [.42, -.70, -.58] : [.46, -.52, -.72], color: day ? [1, .97, .92] : MOON, intensity: day ? 1.75 : .34, size: .12, glow: 0, shadow: day },
      { id: 'l4', type: 'sun', pos: [.5, .6, 1], dir: norm([-.55, -.50, -.80]), color: day ? [1, .84, .66] : ROOM, intensity: (day ? .35 : 1) * s.fill, size: .3, glow: 0, shadow: false }, { id: 'l3', type: 'point', pos: add(end, mul(l.end.n, .010 * lands)), color: mix(0, 1, lands) > .5 ? [1, .84, .60] : [1, .88, .70], intensity: .0040 * Math.max(moving * (1 - .6 * span(t, threadAt + 1.3, threadAt + 1.9)), lands * .28), size: .004, glow: 1.4 * Math.max(moving, lands * .4), shadow: false }];
    return { items, lights, camera: s.camera, materials: mats };
  }

  // ---- The same moment as a document of model.mjs: flat sheets that know which artifact they show ----
  const deskKey = 'walnut.png'; let base = null; const idOf = (i, f) => 'o' + (51 + i * 10 + f);
  function document_() {
    if (base) return base; const edits = [], put = (type, id, value) => edits.push({ op: 'add', type, id, value }), size = 256, small = texture('wood', size, 7), node = (id, name, kind, parent, source, mat) => put('object', id, { name, kind, parent, source, mat }), named = (x, or) => [...String(x || or)].slice(0, 60).join('');
    const used = new Set(), files = new Set(); for (const o of Object.values(kept)) { if (o.mat) used.add(o.mat); (o.source.mats || []).forEach((m) => m && used.add(m)); if (o.source.asset) files.add(o.source.asset); } for (const m of used) if (L.materials[m].map) files.add(L.materials[m].map);
    for (const k of files) put('asset', k, L.assets[k]); put('asset', deskKey, makeAsset('image/png', encodePNG(small.rgba, small.w, small.h))); for (const [k, m] of Object.entries(L.materials)) if (used.has(k)) put('material', k, m);
    put('material', 'm20', { name: 'Desk', color: fixed.desk.color, rough: .44, map: deskKey }); put('material', 'm21', { name: 'Paper', color: [.965, .935, .875], rough: .9, double: true, wrap: 'clamp' }); put('material', 'm22', { name: 'File page', color: [.98, .965, .93], rough: .9, double: true, wrap: 'clamp' }); put('material', 'm23', { name: 'Thread of light', color: [.86, .92, 1], rough: .2, emit: 1.6 }); put('material', 'm24', { name: 'Brass', color: fixed.brass.color, metal: 1, rough: .3 });
    node('o40', 'Desk', 'mesh', null, { shape: 'plane', w: 4.4, d: 3.6 }, 'm20'); P.sources.forEach((q, i) => node('o' + (41 + i), named(q.name, 'File'), 'mesh', null, { shape: 'plane', w: PAGES[i].w, d: PAGES[i].h }, 'm22')); if (N) node('o46', 'Line of time', 'mesh', null, { shape: 'plane', w: .0022, d: Z0 + .045 - back }, 'm24');
    const names = ['Invitation', FACES[1][0] === 'budget' ? 'Budget' : 'Invitation', 'Slide 1', 'Slide ' + ((FACES[3]?.[1] || 0) + 1), 'Slide 3']; for (let i = 0; i < shown; i++) { const v = last - i, kinds = new Set(P.versions[v].view.artifacts.map((a) => a.kind)); node('o' + (50 + i * 10), named(P.versions[v].name, 'Version'), 'group', null, {}, null); FACES.forEach((q, f) => { if (!q) return; node(idOf(i, f), names[f], 'mesh', 'o' + (50 + i * 10), { shape: 'plane', w: f < 2 ? W : FW, d: f < 2 ? H : FH }, 'm21'); if (!i && kinds.has(q[0])) edits.push({ op: 'link', object: idOf(i, f), artifact: q[0] + (f > 1 ? '/' + (q[1] + 1) : '') }); }); }
    if (told_) node('o45', 'Thread', 'curve', null, { points: [[0, .1, 0], [.01, .1, 0], [.02, .1, 0], [.03, .1, 0]], radius: .0006, end: .0006, segs: 48, sides: 8 }, 'm23');
    put('light', 'l1', { name: 'Lamp light', type: 'spot', pos: [0, .4, 0], dir: [0, -1, 0], color: [1, .895, .76], intensity: .5, angle: 60, size: .034 }); put('light', 'l2', { name: 'Window', type: 'sun', pos: [-.6, 1, .9], dir: day ? [.42, -.70, -.58] : [.46, -.52, -.72], color: day ? [1, .97, .92] : MOON, intensity: day ? 1.75 : .34, size: .12 }); put('light', 'l3', { name: 'Room', type: 'sun', pos: [.5, .6, 1], dir: norm([-.55, -.50, -.80]), color: day ? [1, .84, .66] : ROOM, intensity: .3, size: .3, shadow: false });
    const empty = emptyScene(named(P.title, 'Project') + ', the story'), s = apply({ ...empty, next: 200 }, edits).scene; base = { ...s, name: empty.name, objects: { ...kept, ...s.objects }, look }; return base; // the lamp comes over as it is, with its cut-out base
  }
  const look = { environment: day ? 'window' : 'evening', brightness: day ? .85 : .66, exposure: 1, bloom: day ? .4 : .62, grain: .35, sky: false, backdrop: day ? [.80, .77, .72] : [.045, .038, .034], focus: null };
  const placed = (m) => { const { t, r, s } = decompose(m); return { t, r, s }; }, FLAT = turnX(90);
  function at(time, { aspect = 1.6 } = {}) {
    const t = clamp(Number.isFinite(time) ? time : 0, 0, length), s = state(t, aspect), d = document_(), o = { ...d.objects }, set = (id, more) => { o[id] = { ...o[id], ...more }; };
    set('o1', { transform: placed(s.lamp.stand) }); set('o8', { transform: { ...o.o8.transform, r: [0, 0, s.lamp.hinge] } }); set('o9', { transform: { ...o.o9.transform, r: [s.lamp.roll, 0, -90] } });
    P.sources.forEach((_, i) => { const q = sourcePose(i, t); set('o' + (41 + i), { visible: q.seen, transform: placed(chain(q.m, translate([0, q.p.h / 2, 0]), FLAT)) }); }); if (N) set('o46', { visible: s.sep > .5, transform: { t: [RAIL, .0004, (Z0 + .045 + back) / 2], r: [0, 0, 0], s: [1, 1, 1] } });
    s.screens.forEach((c, i) => { set('o' + (50 + i * 10), { visible: c.seen }); c.faces.forEach((f, k) => { if (FACES[k]) set(idOf(i, k), { visible: f.shown, transform: placed(chain(f.world, translate([(f.box[0] + f.box[2]) / 2, f.box[3] / 2, 0]), FLAT)) }); }); });
    const l = s.line; if (told_) { const seen = l.to > .01 && l.from < .99, p = [0, 1, 2, 3].map((i) => bezier(l.curve, mix(l.from, l.to, i / 3))), c1 = seen ? mul(add(add(mul(p[0], -5), mul(p[1], 18)), add(mul(p[2], -9), mul(p[3], 2))), 1 / 6) : p[1], c2 = seen ? mul(add(add(mul(p[0], 2), mul(p[1], -9)), add(mul(p[2], 18), mul(p[3], -5))), 1 / 6) : p[2]; set('o45', { visible: seen, ...(seen ? { source: { ...o.o45.source, points: [p[0], c1, c2, p[3]] } } : {}) }); }
    const lp = move(s.lamp.head, joints.bulb); return { ...d, objects: o, camera: { ...s.camera }, lights: { ...d.lights, l1: { ...d.lights.l1, pos: lp, dir: norm(sub(s.target, lp)), intensity: s.power, angle: clamp(s.cone, 3, 170) }, l3: { ...d.lights.l3, intensity: (day ? .35 : 1) * s.fill } }, materials: { ...d.materials, ...(glowMat && d.materials[glowMat] ? { [glowMat]: { ...d.materials[glowMat], emit: 1.7 * s.on } } : {}) } };
  }
  // ---- The parts of the story, in words. rest is the moment that stands for the chapter when nothing may move. ----
  const files = P.sources.map((s) => s.name), cause = P.cause, before = cause ? saidIn(P.versions[was].view, cause.id) : '', now = cause ? saidIn(P.versions[last].view, cause.id) : '', opens = [FACES[0] && 'the invitation', FACES[1][0] === 'budget' ? 'the budget' : 'the invitation', FACES[3] && ['one slide', 'two slides', 'three slides'][FACES.slice(2).filter(Boolean).length - 1]].filter(Boolean), numbers = changes.filter((c) => c.value).length;
  const list = [['drop', 0, threadAt, files.length > 1 ? 'Two files arrive' : files.length ? 'One file arrives' : 'A sheet arrives', files.length ? files.join(' and ') + (files.length > 1 ? ' settle' : ' settles') + ' on the desk.' : 'The sheet settles on the desk.', threadAt]];
  const first_ = told_ ? fact.original?.text ?? saidIn(P.versions[0].view, fact.id) : '', shown_ = told_ ? saidIn(P.versions[was].view, fact.id) : '', later_ = shown_ && shown_ !== first_ ? ` Later it became ${shown_}.` : '';
  if (told_) list.push(['thread', threadAt, unfoldAt, 'One fact finds its place', `${fact.label || 'A value'}, ${fact.original?.text ?? saidIn(P.versions[0].view, fact.id)}, was read from ${files[cite]}, line ${fact.ref.line}.${later_}`, unfoldAt]);
  list.push(['unfold', unfoldAt, N ? changeAt : length, 'The sheet opens', 'The sheet opens into ' + opens.join(', ').replace(/, ([^,]*)$/, ' and $1') + '.', N ? changeAt - .05 : length]);
  const called = [was, last].map((v) => String(P.versions[v].view.title || '')), renamed = before === now && called[0] !== called[1] && called[0] && called[1];
  if (sure) list.push(['change', changeAt, timeAt, before !== now ? 'One value changes' : renamed ? 'A new title' : 'Something changes', (before !== now ? `${cause.label || 'A value'} goes from ${before} to ${now}. ` : renamed ? `The title goes from ${called[0]} to ${called[1]}. ` : '') + (numbers ? `${numbers} place${numbers > 1 ? 's' : ''} on the sheet changed; everything else stays.` : renamed ? 'Everything else stays.' : 'Only what depends on it changes.'), changeAt + ended]);
  if (N) list.push(['time', timeAt, restAt, 'Earlier versions line up', 'Earlier versions: ' + P.versions.slice(0, last).reverse().map((v) => v.name).join(', ') + '.', restAt - .05], ['rest', restAt, length, 'Back to now', `Now: ${P.versions[last].name}.`, length]);
  return {
    length, at, build, look, options: { reflections: false, ...(day ? {} : { fx: { cone: .26, dust: .3 } }) }, textures, changes, pictures: pics, chapters: list.map(([id, t, end, title, say, r]) => ({ id, t, end, title, say, rest: r })), versions: P.versions.map((v) => v.name),
    /** The time at which an earlier version stands in front: 0 is now. For a slider with the versions on it. */
    moment(back) { const want = clamp(Number(back) || 0, 0, N); return N ? T_.turnAt + want * T_.step : length; },
    get scene() { return at(length); },
  };
}
/** The same, but the pictures are drawn one by one with a pause between them, so that the page stays quick. signal stops it. */
export async function prepare(project, options = {}) {
  const g = draw(told(project), options); let s = g.next(); while (!s.done) { await new Promise((f) => setTimeout(f)); if (options.signal?.aborted) throw new Error('Stopped.'); s = g.next(); } return tale(project, { ...options, pictures: s.value });
}

/** Moves through a story. show(t, {moving, sharp}) draws; it is called only while something moves, so at rest there is no work at all.
 *  play() from here to the end, to(t | chapter id), hold(t) while a hand drags, reverse(), pause(), stop(). Every one of them takes over in mid-air with the speed there is. visible(false) when the window is hidden: no frames until it is back.
 *  rich: false when a slow graphics chip should leave out the effects (fx, bloom) while things move. sharp: 1, or less when a slow graphics chip needs fewer dots (.8, .64) while things move; the last picture is always asked for with 1.
 *  reduced: true or a function. Then play() shows the still picture of the next chapter, to() the asked one, each with one call; the host may cross-fade. clock {frame, cancel} as in motion.mjs. */
export function teller(story, show, { t = 0, reduced = false, clock = null, rate = 1 } = {}) {
  const frame = clock ? clock.frame : globalThis.requestAnimationFrame?.bind(globalThis), cancel = clock ? clock.cancel : globalThis.cancelAnimationFrame?.bind(globalThis), quiet = () => typeof reduced === 'function' ? !!reduced() : !!reduced, hand = spring({ stiffness: 700, value: t, rest: 2e-3 });
  let x = clamp(Number(t) || 0, 0, story.length), v = 0, goal = x, mode = null, id = 0, before = null, came = x, over = false, way = 1, sharp = 1, rich = true, slow = 0, seen = true;
  const say = (moving) => { if (!moving) { sharp = 1; rich = true; slow = 0; } show(x, { moving, sharp, rich }); }, halt = () => { if (id) cancel?.(id); id = 0; before = null; }, settle = (to = goal) => { x = goal = to; v = 0; mode = null; halt(); say(false); }, wake = () => { if (!id && seen && !over && mode) { before = null; id = frame(tick); } };
  // Several slow pictures one after another: first without the air, the dust and the glow (rich: false), then with fewer dots, until it rests
  const pace = (gap) => { slow = gap > 21 ? slow + 1 : Math.max(0, slow - .5); if (slow >= 4 && rich) { rich = false; slow = 0; } else if (slow >= 4 && sharp > .65) { sharp = sharp > .9 ? .8 : .64; slow = 0; } };
  function tick(now) {
    id = 0; if (over || !mode || !seen) return; if (quiet() && mode !== 'hand') return settle(mode === 'stop' ? x : mode === 'play' ? goal : goal); if (before !== null) pace(now - before); const dt = before === null ? .008 : clamp((now - before) / 1000, 0, .05); before = now; const d = goal - x;
    if (mode === 'hand') { hand.to(goal).step(dt); x = clamp(hand.value, 0, story.length); v = hand.velocity; if (hand.still) return settle(); }
    else if (mode === 'stop') { const k = Math.exp(-dt / .09); x = clamp(x + v * .09 * (1 - k), 0, story.length); v *= k; if (Math.abs(v) < .03) return settle(x); }
    else { // Speed goes smoothly to what is wanted, and falls with the way that is left
      const most = mode === 'play' ? rate : Math.max(2.2, Math.abs(goal - came) / .75), want = Math.sign(d) * Math.min(most, Math.abs(d) * (mode === 'play' ? 5 : 7) + .02); v += (want - v) * (1 - Math.exp(-dt / .09)); const step = v * dt; if (Math.abs(d) < .004 || Math.sign(d) === Math.sign(v) && Math.abs(step) >= Math.abs(d)) return settle(); x = clamp(x + step, 0, story.length);
    }
    id = frame(tick); say(true);
  }
  const go = (to, how) => { if (over || !Number.isFinite(to)) return c; if (to !== x) way = Math.sign(to - x); came = mode === how && goal === to ? came : x; goal = clamp(to, 0, story.length); mode = how; if (!frame || quiet()) { settle(); return c; } if (!id && goal === x && !v) { mode = null; say(false); return c; } wake(); return c; };
  const still = (dir) => { const all = story.chapters.map((q) => q.rest); return dir > 0 ? all.find((r) => r > x + .01) ?? story.length : [...all].reverse().find((r) => r < x - .01) ?? 0; };
  const c = {
    get t() { return x; }, get velocity() { return v; }, get running() { return !!id; }, get chapter() { return [...story.chapters].reverse().find((q) => x >= q.t - 1e-6) || story.chapters[0]; },
    play: () => quiet() ? go(still(1), 'go') : go(story.length, 'play'), back: () => quiet() ? go(still(-1), 'go') : go(0, 'play'), reverse: () => x >= story.length - 1e-6 || x > 1e-6 && way > 0 ? c.back() : c.play(),
    to: (where) => go(typeof where === 'string' ? story.chapters.find((q) => q.id === where)?.rest ?? NaN : where, 'go'),
    // While a hand drags, the picture follows it closely; with reduced motion it is exactly where the hand is
    hold(to) { if (over || !Number.isFinite(to)) return c; goal = clamp(to, 0, story.length); if (quiet() || !frame) { settle(); return c; } if (mode !== 'hand') { hand.jump(x); mode = 'hand'; } wake(); return c; },
    pause() { if (over || !mode) return c; if (!v || quiet()) { settle(x); return c; } goal = x; mode = 'stop'; wake(); return c; }, stop() { over = true; mode = null; v = 0; halt(); },
    visible(yes) { seen = !!yes; if (!seen) halt(); else wake(); return c; },
  };
  return c;
}
