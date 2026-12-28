// The invitation, the budget and the slides as pictures for the paper in the scene. The words and numbers are the blocks linked_core.py renders and linked.js
// shows ({block, role, pinned, runs: [{text, field?, gap?}]}): nothing is worked out here but where they go. The host may pass the 2D canvas.
// A picture is {w, h, rgba} with straight alpha, first row on top; it also has the names the renderer reads: width, height, data.
import {clamp, rng, srgbToLinear} from './math.mjs';

export const THEMES = {
  ivory: {paper: '#f6eddc', ink: '#2a2320', muted: '#685c4f', line: '#cbbda5', wait: '#7d4d00', bad: '#96301f', grain: 1},
  white: {paper: '#fbfaf6', ink: '#22201f', muted: '#5f5b56', line: '#cfcac1', wait: '#7d4d00', bad: '#96301f', grain: .6},
  kraft: {paper: '#dcc4a0', ink: '#241a12', muted: '#54422f', line: '#ae936c', wait: '#6b3f00', bad: '#7d2416', grain: 1.7},
};
export const SHAPES = {invitation: [1448, 2048], budget: [1448, 2048], slides: [2048, 1152]};
const WORDS = {budget: 'Budget', income: 'Income', costs: 'Costs', totals: 'Result', per_head: 'per person', once: 'once', shortfall: 'Shortfall', more: (n) => `… and ${n} more`};
const DEVA = '"Kohinoor Devanagari","ITF Devanagari","Nirmala UI","Noto Sans Devanagari",Mangal';
const FACES = {serif: `"Iowan Old Style","Palatino Linotype",Palatino,Georgia,"Noto Serif Devanagari",${DEVA},serif`, sans: `"Avenir Next","Segoe UI Variable Text","Segoe UI",${DEVA},system-ui,sans-serif`};
const MAX = {blocks: 160, block: 4000, all: 24000, side: 4096};
const INDIC = /[\u0900-\u0dff]/, TALL = /[\u0600-\u06ff\u0900-\u0eff\u1000-\u109f\u1780-\u17ff]/, RTL = /^[^A-Za-z\u0900-\u0dff]*[\u0590-\u08ff]/;

// ---- text ----

// Joiners stay, Nepali needs them. Marks that turn the direction of what follows do not.
const clean = (t, n = MAX.block) => String(t ?? '').slice(0, n).replace(/\r\n?/g, '\n').replace(/[\t\u2028\u2029]/g, ' ').replace(/[\u0000-\u0009\u000b-\u001f\u007f-\u009f\u202a-\u202e\u2066-\u2069\ufeff]/g, '');
const cutter = globalThis.Intl?.Segmenter ? new Intl.Segmenter(undefined, {granularity: 'grapheme'}) : null;
/** The smallest pieces a line may break between: a consonant stays with its signs, and a joined pair of consonants stays whole. */
export function clusters(text) {
  const raw = cutter ? Array.from(cutter.segment(text), (s) => s.segment) : text.match(/\P{M}\p{M}*/gu) || (text ? [text] : []), out = [];
  for (const s of raw) { const last = out[out.length - 1]; if (last && /[\u094d\u09cd\u0a4d\u0acd\u0b4d\u0bcd\u0c4d\u0ccd\u0d4d\u200d]$/.test(last) && /^[\u0900-\u0dff\u200c\u200d]/.test(s)) out[out.length - 1] += s; else out.push(s); }
  return out;
}
const spansOf = (runs) => {
  const out = []; let left = MAX.block;
  for (const r of Array.isArray(runs) ? runs.slice(0, 200) : []) {
    let t = clean(r?.text, left); left -= t.length; if (!t) continue;
    if (r.field && !r.gap && t.length <= 24 && /\p{Nd}/u.test(t)) t = t.replace(/ /g, '\u00a0');   // an amount is not taken apart
    const last = out[out.length - 1]; if (last && last.gap === !!r.gap) last.text += t; else out.push({text: t, gap: !!r.gap});
  }
  return out;
};
const plain = (spans) => spans.map((s) => s.text).join('');

// Words with the blank before each; a word may hold a filled-in value and the letters around it
function words(spans) {
  const lines = [[]]; let word = null;
  for (const s of spans) for (const bit of s.text.match(/\n|[^\S\n\u00a0]+|[^\s]*\u00a0[^\s]*(?:\u00a0[^\s]*)*|[^\s]+/g) || []) {
    if (bit === '\n') { lines.push([]); word = null; } else if (/^[^\S\u00a0]+$/.test(bit)) word = null;
    else if (word || lines[lines.length - 1].length && /^[।॥,.;:!?)\]»”]+$/.test(bit)) { (word || lines[lines.length - 1].at(-1)).push({text: (word ? '' : '\u00a0') + bit, gap: s.gap}); }
    else { word = [{text: bit, gap: s.gap}]; lines[lines.length - 1].push(word); }
  }
  return lines;
}

const fontOf = (st, k) => `${st.italic ? 'italic ' : ''}${st.weight || 400} ${Math.max(1, st.size * k).toFixed(2)}px ${FACES[st.face] || FACES.serif}`;
// Large Latin letters stand a little closer. Scripts whose letters join are never pulled apart or together.
function use(ctx, st, k) { ctx.font = fontOf(st, k); if ('letterSpacing' in ctx) ctx.letterSpacing = `${(st.track ? st.track * st.size * k : 0).toFixed(2)}px`; }
const wide = (ctx, pieces) => pieces.reduce((n, p) => n + ctx.measureText(p.text).width, 0);
function push(line, pieces, blank) {
  if (blank) { const last = line[line.length - 1]; if (last.gap && !pieces[0].gap) line.push({text: ' ', gap: false}); else last.text += ' '; }   // the blank before a missing value is not underlined
  for (const p of pieces) { const last = line[line.length - 1]; if (last && last.gap === p.gap) last.text += p.text; else line.push({text: p.text, gap: p.gap}); }
}

/** The largest of `sizes` at which a title stands in `most` lines without a broken word. */
function display(ctx, spans, width, style, sizes, most = 2, last = most) {
  const text = plain(spans), joined = TALL.test(text), latin = !joined && !RTL.test(text), st = (size) => ({...style, size: size * (joined ? .8 : 1), track: latin ? -.014 : 0, lead: joined ? 1.42 : 1.06});
  for (const size of sizes) { const t = st(size); use(ctx, t, 1); if (words(spans).every((p) => p.every((q) => wide(ctx, q) <= width)) && wrap(ctx, spans, width).lines.length <= most) return t; }
  return last > most ? display(ctx, spans, width, style, sizes, last) : st(sizes[sizes.length - 1]);
}

/** Breaks text into lines of at most `width`; a word that is too long breaks between its clusters. `most` lines, the last with an ellipsis. */
function wrap(ctx, spans, width, most = Infinity) {
  const out = [], gap = ctx.measureText(' ').width; let line, used;
  const start = () => { line = []; used = 0; }, end = () => out.push(line);
  for (const para of words(spans)) {
    start();
    for (const word of para) {
      const w = wide(ctx, word);
      if (line.length && used + gap + w <= width) { push(line, word, true); used += gap + w; continue; }
      if (line.length) { end(); start(); }
      if (w <= width) { push(line, word); used = w; continue; }
      for (const p of word) for (const c of clusters(p.text)) { const n = ctx.measureText(c).width; if (line.length && used + n > width) { end(); start(); } push(line, [{text: c, gap: p.gap}]); used += n; }
    }
    end();
  }
  while (out.length > 1 && !out[out.length - 1].length) out.pop();
  if (out.length <= most) return {lines: out, short: false};
  const lines = out.slice(0, Math.max(1, most)), last = lines[lines.length - 1];
  if (!last.length) last.push({text: '', gap: false});
  const tail = last[last.length - 1], cut = tail.text.lastIndexOf(' '); if (cut > tail.text.length * .5 && wide(ctx, [...last.slice(0, -1), {text: tail.text + '…'}]) > width) tail.text = tail.text.slice(0, cut);
  for (;;) {
    const p = last[last.length - 1], t = p.text.replace(/[\s,;:.।]+$/, '') + '…'; if (wide(ctx, [...last.slice(0, -1), {text: t}]) <= width || last.length === 1 && !p.text) { p.text = t; break; }
    p.text = clusters(p.text).slice(0, -1).join(''); if (!p.text && last.length > 1) last.pop();
  }
  return {lines, short: true};
}

// Centred text in lines of about the same length, so that no word stands alone below
function even(ctx, spans, width, most) {
  const got = wrap(ctx, spans, width, most), n = got.lines.length; if (n < 2 || n > 8 || got.short) return got;
  let lo = Math.min(width, Math.max(width * .5, ...words(spans).flat().map((q) => wide(ctx, q)))), hi = width, best = got;   // never narrower than a word
  for (let i = 0; i < 7; i++) { const m = (lo + hi) / 2, t = wrap(ctx, spans, m, most); if (t.lines.length === n && !t.short && t.lines.every((l) => wide(ctx, l) <= m + 1)) { hi = m; best = t; } else lo = m; }
  return best;
}

// Digits of one width, so that amounts stand under each other
function digits(ctx, text, own) {
  if (own) return {parts: [[text, ctx.measureText(text).width, 0]], w: ctx.measureText(text).width};
  let cell = 0; for (const d of new Set(text.match(/\p{Nd}/gu) || [])) cell = Math.max(cell, ctx.measureText(d).width);
  const at = text.search(/\p{Nd}/u), head = at < 0 ? text : text.slice(0, at), parts = head ? [[head, ctx.measureText(head).width, 0]] : [];
  if (at >= 0) for (const c of clusters(text.slice(at))) { const w = ctx.measureText(c).width, n = /^\p{Nd}$/u.test(c) ? cell : w; parts.push([c, n, (n - w) / 2]); }
  return {parts, w: parts.reduce((n, p) => n + p[1], 0)};
}

// ---- colours ----

const hex = (c) => [1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16) / 255), isHex = (c) => typeof c === 'string' && /^#[0-9a-f]{6}$/i.test(c);
const toHex = (c) => '#' + c.map((x) => Math.round(clamp(x) * 255).toString(16).padStart(2, '0')).join('');
const bright = (c) => { const [r, g, b] = hex(c).map((x) => srgbToLinear(x)); return .2126 * r + .7152 * g + .0722 * b; };
export const contrast = (a, b) => { const x = bright(a), y = bright(b); return (Math.max(x, y) + .05) / (Math.min(x, y) + .05); };
/** The owner's colour, darker only as far as it takes to be read on this paper. */
export function inkOn(color, paper, least = 4.5) {
  let c = isHex(color) ? hex(color) : hex('#7a3b2e'); for (let i = 0; i < 60 && contrast(toHex(c), paper) < least; i++) c = c.map((x) => x * .94); return toHex(c);
}
const veil = (c, a) => { const [r, g, b] = hex(c).map((x) => Math.round(x * 255)); return `rgba(${r},${g},${b},${a})`; };

// ---- a column of things that must fit ----

// item: {id, type: text|row|rule|split|space, spans, style, before, max, soft, drop}. Sizes are for k = 1.
const leading = (it) => it.lead || it.style?.lead || (TALL.test(plain(it.spans || []) + (it.amount ? plain(it.amount) : '')) ? 1.55 : it.style?.size > 60 ? 1.14 : 1.42);
const small = (it) => ({...it.style, size: it.style.size * .8, weight: 400});
function measure(ctx, it, width, k) {
  width -= (it.inset || 0) * k;
  const lh = it.style ? it.style.size * k * leading(it) : 0;
  if (it.type === 'text') { use(ctx, it.style, k); const got = (it.align === 'center' ? even : wrap)(ctx, it.spans, width, it.max); return {...got, lh, h: got.lines.length * lh}; }
  if (it.type === 'row') {
    const st = it.strong || it.style, size_ = it.style.size * k, pad = (it.pad || 0) * k, gapped = it.amount.some((r) => r.gap); let value, size = 1;
    use(ctx, st, k); const text = plain(it.amount).replace(/^-/, '−').replace(/\n/g, ' ');
    if (it.blank) value = {blank: true, w: size_ * 3.4};
    else if (gapped || !/\p{Nd}/u.test(text)) { use(ctx, it.style, k); value = {...even(ctx, it.amount, width * .5, 4), words: true}; value.w = Math.max(0, ...value.lines.map((l) => wide(ctx, l))); }
    else { value = digits(ctx, text, it.own); if (value.w > width * .62) { size = width * .62 / value.w; use(ctx, st, k * size); value = digits(ctx, text, it.own); } }
    use(ctx, it.style, k); const free = Math.max(width * .3, width - value.w - size_), got = wrap(ctx, it.spans, free, it.max), big = value.parts ? st.size * k * size : size_;
    let inline = 0; if (it.note) { const end = wide(ctx, got.lines[got.lines.length - 1]) + size_ * .5; use(ctx, small(it), k); if (end + ctx.measureText(it.note).width <= free) inline = end; }
    // the name and the amount stand on one line, whatever their sizes
    const base = pad + Math.max(lh / 2 + size_ * .33, big * (value.parts && TALL.test(text) ? 1.12 : .94)), under = lh / 2 - size_ * .33, n = Math.max(got.lines.length, value.words ? value.lines.length : 1);
    return {...got, lh, value, size, base, inline, h: base + (n - 1) * lh + Math.max(under, big * .3) + (it.note && !inline ? size_ * .95 : 0) + pad};
  }
  return {lines: [], lh, h: (it.height || 0) * k};
}

function fit(ctx, items, width, room, least, more) {
  const total = (sizes, k) => sizes.reduce((n, s, i) => n + s.h + (i ? (items[i].before || 0) * k : 0), 0), all = (k) => items.map((it) => measure(ctx, it, width, k));
  let k = 1, sizes = all(1), hidden = 0, short = 0;
  if (total(sizes, 1) > room) {
    let lo = least, hi = 1; sizes = all(lo); k = lo;
    if (total(sizes, lo) <= room) for (let i = 0; i < 8; i++) { const m = (lo + hi) / 2, s = all(m); if (total(s, m) <= room) { lo = k = m; sizes = s; } else hi = m; }
  }
  // Smaller could not be read. The longest texts end earlier, then lines are left out; the count is told on the paper and in the answer.
  for (let guard = 0; guard < 2000 && total(sizes, k) > room; guard++) {
    let at = -1; items.forEach((it, i) => { if (it.soft && sizes[i].lines.length > (it.keep || 2) && (at < 0 || sizes[i].lines.length > sizes[at].lines.length)) at = i; });
    if (at >= 0) { const n = sizes[at].lines.length, off = clamp(Math.ceil((total(sizes, k) - room) / sizes[at].lh), 1, Math.max(1, Math.ceil(n / 4))); items[at] = {...items[at], max: Math.max(items[at].keep || 2, n - off)}; sizes[at] = measure(ctx, items[at], width, k); continue; }
    at = items.findLastIndex((it) => it.drop); if (at < 0) break;
    hidden++; const last = items.findIndex((it) => it.more), note = {...more(hidden), more: true};
    if (last < 0) { items[at] = note; sizes[at] = measure(ctx, note, width, k); } else { items[last] = note; sizes[last] = measure(ctx, note, width, k); items.splice(at, 1); sizes.splice(at, 1); }
  }
  sizes.forEach((s) => { if (s.short) short++; });
  return {items, sizes, k, hidden, short, height: total(sizes, k), over: total(sizes, k) > room + 1};
}

function drawLine(ctx, line, x, y, width, align, color, wait, size) {
  const w = wide(ctx, line), back = RTL.test(plain(line)); let at = align === 'right' ? x + width - w : align === 'center' ? x + (width - w) / 2 : x;
  ctx.direction = back ? 'rtl' : 'ltr';
  for (const p of back ? [...line].reverse() : line) {
    const n = ctx.measureText(p.text).width; ctx.fillStyle = p.gap ? wait : color; ctx.fillText(p.text, at, y);
    if (p.gap) { ctx.strokeStyle = wait; ctx.lineWidth = Math.max(1, size * .05); ctx.setLineDash([size * .14, size * .14]); ctx.beginPath(); ctx.moveTo(at, y + size * .26); ctx.lineTo(at + n, y + size * .26); ctx.stroke(); ctx.setLineDash([]); }
    at += n;
  }
  return w;
}

/** Light coming up over a level line, drawn as an engraver would: the disc in lines that swell towards the horizon, the glow in rings that thin out.
 *  One drawing for all three papers, original to DENBOX. fine: the narrowest line that still holds. */
function dawn(ctx, x, y, r, color, fine, rings = 9) {
  const q = r * .36, m = clamp(Math.round(q / (fine * 4.4)), 5, 22), step = q / m; ctx.fillStyle = color;
  ctx.beginPath(); ctx.arc(x, y, q, Math.PI, 0); ctx.closePath();
  if (m < 9) ctx.fill();   // too small for lines: they would look like steps
  else { ctx.save(); ctx.clip(); for (let i = 0; i < m; i++) { const t = step * (.8 - .56 * i / (m - 1)); ctx.fillRect(x - q, y - i * step - t, q * 2, t); } ctx.restore(); ctx.strokeStyle = color; ctx.lineWidth = fine; ctx.stroke(); }
  for (let i = 1; i <= rings; i++) { const f = i / rings; ctx.strokeStyle = veil(color, .85 * (1 - f) ** 1.25 + .1); ctx.lineWidth = Math.max(fine * .8, step * .42 * (1 - f)); ctx.beginPath(); ctx.arc(x, y, q + (r - q) * f ** 1.12, Math.PI, 0); ctx.stroke(); }
}

function drawItems(ctx, got, x, y, width, c, regions) {
  const {k} = got;
  got.items.forEach((it, i) => {
    const s = got.sizes[i], align = it.align || 'left'; if (i) y += (it.before || 0) * k; const top = y, span = width; width -= (it.inset || 0) * k;
    if (it.type === 'text') { use(ctx, it.style, k); const size = it.style.size * k; for (const line of s.lines) { drawLine(ctx, line, x, y + s.lh / 2 + size * .33, width, align, it.style.color, c.wait, size); y += s.lh; } }
    else if (it.type === 'rule') { const w = Math.min(width, it.width || width), a = align === 'right' ? x + width - w : align === 'center' ? x + (width - w) / 2 : x; ctx.fillStyle = it.color || c.line; ctx.fillRect(Math.round(a), Math.round(y + s.h / 2), Math.round(w), Math.max(1, Math.round((it.thick || 1.6) * k))); }
    else if (it.type === 'split') {   // one length of money: what it goes to, and what is left or missing
      const all = it.parts.reduce((n, p) => n + p.n, 0) || 1, t = 13 * it.u * k, size = it.style.size * k, gap = it.parts.length > 1 ? 4 * it.u * k : 0; let at = x; use(ctx, it.style, k);
      it.parts.forEach((p, j) => {
        const long = Math.max(t * .5, (width - gap * (it.parts.length - 1)) * p.n / all), l = Math.min(at, x + width - long); ctx.fillStyle = p.color;
        if (p.open) { ctx.save(); ctx.beginPath(); ctx.rect(l, y, long, t); ctx.clip(); ctx.strokeStyle = p.color; ctx.lineWidth = t * .16; ctx.beginPath(); for (let q = l - t; q < l + long; q += t * .5) { ctx.moveTo(q, y + t); ctx.lineTo(q + t, y); } ctx.stroke(); ctx.restore(); } else ctx.fillRect(l, y, long, t);
        at += long + gap; const name = wrap(ctx, [{text: p.name, gap: false}], width * .45, 1).lines[0], w = wide(ctx, name), b = y + t + size * 1.5, dot = size * .5, from = j ? x + width - w - dot * 1.7 : x;
        ctx.fillStyle = p.color; ctx.globalAlpha = p.open ? .55 : 1; ctx.fillRect(from, b - size * .56, dot, dot); ctx.globalAlpha = 1; drawLine(ctx, name, from + dot * 1.7, b, w, 'left', c.muted, c.wait, size);
      });
    } else if (it.type === 'row') {
      const st = it.strong || it.style, size = it.style.size * k, color = it.valueColor || st.color, base = y + s.base; use(ctx, it.style, k);
      s.lines.forEach((line, j) => drawLine(ctx, line, x, base + j * s.lh, width, 'left', it.style.color, c.wait, size));
      if (it.note) { use(ctx, small(it), k); const b = base + (s.lines.length - 1) * s.lh; drawLine(ctx, [{text: it.note, gap: false}], x + s.inline, s.inline ? b : b + size * 1.05, width, 'left', c.muted, c.wait, size * .8); }
      if (s.value.blank) { ctx.strokeStyle = c.wait; ctx.lineWidth = Math.max(1, size * .05); ctx.setLineDash([size * .14, size * .14]); ctx.beginPath(); ctx.moveTo(x + width, base + size * .2); ctx.lineTo(x + width - s.value.w, base + size * .2); ctx.stroke(); ctx.setLineDash([]); }
      else if (s.value.words) { use(ctx, it.style, k); s.value.lines.forEach((line, j) => drawLine(ctx, line, x, base + j * s.lh, width, 'right', color, c.wait, size)); }
      else { use(ctx, st, k * s.size); ctx.fillStyle = color; ctx.direction = 'ltr'; let at = x + width - s.value.w; for (const [t, w, in_] of s.value.parts) { ctx.fillText(t, at + in_, base); at += w; } }
      if (it.under) { ctx.fillStyle = it.under; ctx.fillRect(x, Math.round(y + s.h), width, Math.max(1, Math.round((it.thick || 1.3) * k))); }
    }
    width = span;
    y = top + s.h; if (it.id) regions.push({block: it.id, x, y: top, w: width, h: s.h});
  });
}

// ---- the three documents ----

const textItem = (b, style, more = {}) => ({type: 'text', id: b.block, spans: spansOf(b.runs), style, soft: true, ...more});
const italicOk = (b) => !INDIC.test(plain(spansOf(b.runs))) && !TALL.test(plain(spansOf(b.runs)));
const note = (c, u, face, align, say) => (n) => ({type: 'text', spans: [{text: clean(say(n), 200), gap: false}], style: {size: 26 * u, face, color: c.muted}, align, before: 14 * u});

function invitation(ctx, d, w, h, c, regions) {
  const u = Math.min(w / 1000, h / 1414), align = d.style.align, face = d.style.face, side = Math.max(142 * u, (w - 880 * u) / 2 + 80 * u), width = w - side * 2, edge = 46 * u, fine = Math.max(1, 1.5 * u);
  // the mark of a printing plate: the sheet lies a little lower inside, shaded where the light comes from and lit on the far side
  ctx.fillStyle = 'rgba(255,255,255,.11)'; ctx.fillRect(edge, edge, w - edge * 2, h - edge * 2);
  for (let i = 0; i < 4; i++) { const e = edge + i * fine, l = w - e * 2, t = h - e * 2; ctx.fillStyle = veil(c.ink, .075 * (1 - i / 4)); ctx.fillRect(e, e, l, fine); ctx.fillRect(e, e + fine, fine, t - fine); ctx.fillStyle = `rgba(255,255,255,${.5 * (1 - i / 4)})`; ctx.fillRect(e + fine, e + t - fine, l - fine, fine); ctx.fillRect(e + l - fine, e + fine, fine, t - fine * 2); }
  const line = edge + 26 * u, ground = h - line; ctx.strokeStyle = veil(c.accent, .8); ctx.lineWidth = fine; ctx.strokeRect(line, line, w - line * 2, h - line * 2);
  const items = []; let fixed = false, body = false;
  const S = (size, more) => ({size: size * u, face, color: c.ink, ...more});
  for (const b of d.blocks) {
    const first = !items.length;
    if (b.role === 'title') { const spans = spansOf(b.runs), st = display(ctx, spans, width, S(0, {color: c.accent, weight: 500}), [150, 134, 118, 104, 92, 80, 70, 62].map((x) => x * u), plain(spans).length > 44 ? 3 : 2); items.push(textItem(b, st, {align, before: first ? 0 : 40 * u, keep: 3})); }
    else if (b.role === 'when') items.push(textItem(b, S(40), {align, before: 50 * u}));
    else if (b.pinned || b.role === 'pinned') { items.push(textItem(b, S(32, {italic: italicOk(b), color: c.muted}), {align, before: (fixed ? 20 : 48) * u, keep: 6})); fixed = true; }
    else if (b.role === 'price') items.push(textItem(b, S(40), {align, before: 22 * u}));
    else { if (!body && !first) items.push({type: 'rule', height: 2 * u, thick: 1.5 * u, width: 54 * u, color: c.accent, align, before: 40 * u}); items.push(textItem(b, S(33), {align, before: (body ? 20 : 36) * u, drop: true})); body = true; }
  }
  const room = ground - line - 150 * u, got = fit(ctx, items, width, room, .46, note(c, u, face, align, c.words.more)), free = room - got.height, r = Math.min((w - line * 2) * .47, free * .72);
  ctx.save(); ctx.beginPath(); ctx.rect(line, line, w - line * 2, h - line * 2); ctx.clip();
  if (r > 64 * u) dawn(ctx, align === 'left' ? side + r * .36 : align === 'right' ? w - side - r * .36 : w / 2, ground, r, c.accent, fine, r > 200 * u ? 11 : 6);
  ctx.restore();
  drawItems(ctx, got, side, line + 75 * u + Math.max(0, free - Math.max(0, r > 64 * u ? r - 40 * u : 0)) * .5, width, c, regions); return got;
}

const amountOf = (runs) => { const m = plain(spansOf(runs)).match(/(\d[\d,]*(?:\.\d+)?)\s*\D*$/), t = plain(spansOf(runs)); return m && !/^[-−]/.test(t.trim()) ? Number(m[1].replace(/,/g, '')) : null; };

function budget(ctx, d, w, h, c, regions) {
  const u = Math.min(w / 1000, h / 1414), face = d.style.face, side = Math.max(96 * u, (w - 1100 * u) / 2), width = w - side * 2, items = [], fields = d.fields, fine = Math.max(1, 1.5 * u), sun = 74 * u;
  const S = (size, more) => ({size: size * u, face: 'sans', color: c.ink, ...more}), title = d.title && d.title !== c.words.budget ? d.title : '', head = [{text: title || c.words.budget, gap: false}];
  if (title) items.push({type: 'text', spans: [{text: c.words.budget, gap: false}], style: S(29, {color: c.muted}), inset: sun * 2.4});
  items.push({type: 'text', spans: head, style: display(ctx, head, width - sun * 2.4, S(0, {face, color: c.accent, weight: 500}), [84, 74, 64, 54, 46].map((x) => x * u), 1, 2), soft: true, keep: 2, max: 3, inset: sun * 2.4, before: 4 * u});
  items.push({type: 'rule', height: 2 * u, thick: 1.6 * u, color: c.accent, before: 26 * u, ground: true});
  const role = (b) => fields[b.block]?.role || '', part = (r) => ({count: 1, price: 1, revenue: 1, cost: 2, per_head: 2, fixed: 2, total: 2, surplus: 3, min_tickets: 3})[r] || 0, by = {}, told = new Set(); let was = null;
  for (const b of d.blocks) {
    const r = role(b), p = part(r), f = fields[b.block] || {}, label = clean(b.runs[0]?.text).replace(/:\s*$/, ''), amount = spansOf(b.runs.slice(1)), sum = r === 'revenue' || r === 'total', end = r === 'surplus', quiet = r === 'per_head' || r === 'fixed', first = p !== was; by[r] = b;
    if (first && p && p !== 3) items.push({type: 'text', spans: [{text: p === 1 ? c.words.income : c.words.costs, gap: false}], style: {size: 36 * u, face, color: c.accent, weight: 500}, before: (p === 1 ? 40 : 46) * u}, {type: 'rule', height: 2 * u, thick: 1.6 * u, color: c.ink, before: 7 * u});
    // What is missing is told once. After that the place stays open, as on a form.
    const need = amount.some((q) => q.gap) ? plain(amount) : '', blank = !!need && told.has(need); if (need) told.add(need);
    was = p; const minus = /^\s*[-−]/.test(plain(amount)), basis = r === 'cost' ? c.words[f.basis || b.basis] || '' : '', at = items.length;
    if (end) items.push({type: 'rule', height: 4 * u, thick: 3.2 * u, color: c.ink, before: 44 * u});
    items.push({type: 'row', id: b.block, u, blank, spans: [{text: label || ' ', gap: false}], amount: amount.length ? amount : [{text: '–', gap: false}], style: S(end ? 34 : 30, sum || end ? {weight: 600} : quiet ? {color: c.muted} : {}), own: end, strong: end ? S(92, {face, weight: 500}) : S(31, {weight: sum ? 600 : 500, ...(quiet ? {color: c.muted} : {})}),
      valueColor: minus ? c.bad : end ? c.accent : null, note: basis, pad: (end ? 14 : 10) * u, under: end || r === 'min_tickets' ? null : sum ? null : veil(c.line, .85), before: first && p === 3 && !end ? 24 * u : 0, soft: true, keep: 2, drop: r === 'cost' || !r});
    if (sum && items[at - 1]?.type === 'row') { items[at - 1].under = c.ink; items[at - 1].thick = 1.6 * u; }   // a sum stands under a full line
  }
  const got_ = by.revenue && amountOf(by.revenue.runs.slice(1)), cost = by.total && amountOf(by.total.runs.slice(1)), whole = (b) => !b.runs.some((r) => r.gap), name = (b) => clean(b.runs[0].text).replace(/:\s*$/, '');
  if (got_ > 0 && cost > 0 && by.surplus && whole(by.revenue) && whole(by.total) && whole(by.surplus)) {
    const less = cost > got_, parts = less ? [{n: got_, color: c.accent, name: name(by.revenue)}, {n: cost - got_, color: c.bad, name: c.words.shortfall, open: true}] : [{n: cost, color: c.muted, name: name(by.total)}, {n: got_ - cost, color: c.accent, name: name(by.surplus)}];
    items.splice(items.findIndex((it) => it.id === by.surplus.block) + 1, 0, {type: 'split', u, height: 58 * u, style: S(23), parts: parts.filter((p) => p.n > 0), before: 8 * u}, {type: 'space', height: 18 * u});
  }
  const top = 96 * u, room = h - top * 2, got = fit(ctx, items, width, room, .58, note(c, u, 'sans', 'left', c.words.more));
  let y = top; for (let i = 0; i < got.items.length && !got.items[i].ground; i++) y += got.sizes[i].h + (i ? (got.items[i].before || 0) * got.k : 0);
  dawn(ctx, w - side - sun, y + 27 * u * got.k, sun, c.accent, fine, 5);
  drawItems(ctx, got, side, top, width, c, regions); return got;
}

function slide(ctx, d, w, h, c, regions, n) {
  const u = Math.min(w / 1600, h / 900), face = d.style.face, side = Math.max(116 * u, w * .072), first = n === 0, inner = w - side * 2, width = first ? inner * .66 : inner, fine = Math.max(1, 1.6 * u), ground = Math.round(first ? h * .8 : h - 112 * u);
  const items = [], S = (size, more) => ({size: size * u, face, color: c.ink, ...more}), list = d.slides[n] || [];
  const pair = (b) => { const tail = b.runs.length > 1 ? b.runs[b.runs.length - 1] : null, lead = clean(b.runs.slice(0, -1).map((r) => r.text).join('')); return b.role !== 'heading' && tail?.field && /:\s*$/.test(lead) && lead.length < 90 && (tail.gap || /\p{Nd}/u.test(tail.text) && tail.text.length < 40) ? {lead: spansOf(b.runs.slice(0, -1).map((r, i, all) => i === all.length - 1 ? {...r, text: r.text.replace(/\s*:\s*$/, '')} : r)), tail} : null; };
  const rows = list.filter(pair).length; let head = 0;
  for (const b of list) {
    const spans = spansOf(b.runs), two = pair(b), before = items.at(-1);
    if (b.role === 'heading') { items.push(textItem(b, display(ctx, spans, width, S(0, {color: c.accent, weight: 500}), (first ? [176, 156, 138, 120, 104, 90, 76] : [84, 74, 64, 56]).map((x) => x * u), plain(spans).length > 44 ? 3 : 2), {keep: 2, before: 20 * u})); if (items.length === 1) head = 1; }
    else if (two && !two.tail.gap && rows === 1 && list.length < 4 && !first) items.push({type: 'text', id: b.block, spans: two.lead, style: S(44), soft: true, keep: 1, before: 40 * u}, {type: 'text', id: b.block, spans: [{text: two.tail.text.replace(/^-/, '−').replace(/ /g, '\u00a0'), gap: false}], style: display(ctx, spansOf([two.tail]), width, S(0, {color: /^[-−]/.test(two.tail.text) ? c.bad : c.ink}), [250, 210, 170, 130, 100].map((x) => x * u), 1), before: 0});   // one number is the whole slide
    else if (two) items.push({type: 'row', id: b.block, u, spans: two.lead, amount: spansOf([two.tail]), own: true, style: S(46), strong: S(92), valueColor: /^[-−]/.test(two.tail.text) ? c.bad : null, pad: 18 * u, under: c.line, before: before?.type === 'row' ? 0 : 26 * u, soft: true, keep: 2, drop: true});
    else items.push(textItem(b, S(first ? 50 : 46), {before: (before?.style?.size > 60 * u ? 54 : 22) * u, drop: true}));
  }
  const top = (first ? 90 : 96) * u, room = ground - top - (first ? 60 : 70) * u, got = fit(ctx, items, width, room, .44, note(c, u, face, 'left', c.words.more)), free = Math.max(0, room - got.height);
  if (!first && head && got.items.length > 1) got.items[1] = {...got.items[1], before: (got.items[1].before || 0) + free * .5 / got.k};   // the heading keeps its place from slide to slide
  drawItems(ctx, got, side, first ? top + free * .5 : top, width, c, regions);
  // The light stands on the horizon; from slide to slide it moves along it, so it also tells how far the talk is.
  ctx.fillStyle = veil(c.accent, .8); ctx.fillRect(first ? 0 : side, ground, first ? w : inner, fine);
  if (first) {
    const text = Math.max(0, ...got.items.map((it, i) => { if (it.type !== 'text') return it.type === 'row' ? width : 0; use(ctx, it.style, got.k); return Math.max(...got.sizes[i].lines.map((l) => wide(ctx, l))); }));
    const r = Math.max(120 * u, Math.min(400 * u, w * .3, ground - 60 * u, (inner - text - 30 * u) / 1.36)), x = w - side - r * .36; ctx.save(); ctx.beginPath(); ctx.rect(0, 0, w, ground); ctx.clip(); dawn(ctx, x, ground, r, c.accent, fine, 11); ctx.restore();
    ctx.fillStyle = c.accent; for (let i = 0; i < 6; i++) { const half = r * .36 * (.86 - i * .12), t = Math.max(fine, (6 - i) * 1.1 * u); ctx.globalAlpha = .75 - i * .1; ctx.fillRect(x - half, ground + (18 + i * 17) * u, half * 2, t); } ctx.globalAlpha = 1;
  } else { const r = 44 * u; dawn(ctx, side + r + (inner - r * 2) * n / Math.max(1, d.slides.length - 1), ground, r, c.accent, fine, 4); }
  const foot = S(25, {face: 'sans'}), y = h - 50 * u, name = d.title ? [{text: d.title, gap: false}] : []; use(ctx, foot, 1);
  if (!first && name.length) drawLine(ctx, wrap(ctx, name, inner * .7, 1).lines[0], side, y, inner, 'left', c.muted, c.wait, 25 * u);
  drawLine(ctx, [{text: `${n + 1} / ${d.slides.length}`, gap: false}], side, y, inner, first ? 'left' : 'right', c.muted, c.wait, 25 * u); return got;
}

// ---- what comes in ----

/** One document of what linked.py sends as `view`, with the names of its fields and, for the budget, the look of the invitation. */
export function fromView(view, kind = 'invitation') {
  const want = kind === 'slide' ? 'slides' : kind, a = (view?.artifacts || []).find((x) => x.kind === want || x.id === want); if (!a) return null;
  return {...a, title: view.title, fields: view.fields, style: a.style || view.artifacts.find((x) => x.style)?.style};
}
function read(doc, kind) {
  if (doc?.artifacts && Array.isArray(doc.artifacts)) doc = fromView(doc, kind || 'invitation');
  if (!doc || !Array.isArray(doc.blocks)) throw new Error('There is no document to put on the paper.');
  const k = {slide: 'slides'}[doc.kind || kind] || doc.kind || kind || 'invitation'; if (!SHAPES[k]) throw new Error('This kind of document cannot be put on paper.');
  let left = MAX.all; const blocks = [];
  for (const b of doc.blocks.slice(0, MAX.blocks)) {
    const runs = []; for (const r of (Array.isArray(b?.runs) ? b.runs : [{text: b?.text}]).slice(0, 200)) { const text = clean(r?.text, Math.min(MAX.block, left)); left -= text.length; runs.push({text, field: r?.field ? String(r.field) : null, gap: !!r?.gap}); }
    if (runs.some((r) => r.text.trim()) || k === 'budget') blocks.push({block: String(b.block ?? b.id ?? ''), role: String(b.role || (k === 'slides' ? 'body' : k === 'budget' ? '' : 'line')), pinned: !!b.pinned, basis: b.basis, runs});
  }
  const s = doc.style || {}, fields = Object.create(null), list = Array.isArray(doc.fields) ? doc.fields : Object.entries(doc.fields || {}).map(([id, f]) => ({id, ...f}));
  for (const f of list.slice(0, 1000)) if (f?.id) fields[f.id] = {role: f.role, basis: f.basis};
  const by = new Map(blocks.map((b) => [b.block, b])), ids = Array.isArray(doc.slides) ? doc.slides.slice(0, 100) : null;
  return {kind: k, blocks, fields, title: clean(doc.title, 300).trim(), style: {face: s.face === 'sans' ? 'sans' : 'serif', accent: s.accent, align: ['left', 'center', 'right'].includes(s.align) ? s.align : 'center'},
    slides: k !== 'slides' ? null : ids ? ids.map((x) => (Array.isArray(x) ? x : []).map((i) => by.get(String(i))).filter(Boolean)) : [blocks], lost: Math.max(0, doc.blocks.length - MAX.blocks)};
}
function colours(theme, accent, said) {
  const base = THEMES[typeof theme === 'string' ? theme : theme?.name] || THEMES.ivory, c = {...base}; if (theme && typeof theme === 'object') for (const k of ['paper', 'ink', 'muted', 'line', 'wait', 'bad']) if (isHex(theme[k])) c[k] = theme[k];
  for (const k of ['ink', 'muted', 'wait', 'bad']) c[k] = inkOn(c[k], c.paper, k === 'ink' ? 7 : 4.5);
  const words_ = {...WORDS}; for (const k in WORDS) if (typeof said?.[k] === typeof WORDS[k]) words_[k] = k === 'more' ? said[k] : clean(said[k], 80);
  return {...c, accent: inkOn(accent, c.paper), words: words_};
}
function sizeOf(kind, o) {
  const [a, b] = SHAPES[kind], ok = (x) => Number.isFinite(x) && x > 0; let w = ok(o.w) ? o.w : ok(o.h) ? o.h * a / b : a, h = ok(o.h) ? o.h : w * b / a;
  const k = Math.min(1, MAX.side / Math.max(w, h)); return [Math.max(64, Math.round(w * k)), Math.max(64, Math.round(h * k))];
}
function board(o, w, h) {
  const canvas = o.canvas || (o.make ? o.make(w, h) : globalThis.OffscreenCanvas ? new OffscreenCanvas(w, h) : globalThis.document?.createElement('canvas')); if (!canvas) throw new Error('There is no canvas to draw on.');
  canvas.width = w; canvas.height = h; const ctx = canvas.getContext('2d', {willReadFrequently: true}); if (!ctx) throw new Error('This canvas cannot be drawn on.');
  ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.globalAlpha = 1; ctx.globalCompositeOperation = 'source-over'; ctx.textAlign = 'left'; ctx.textBaseline = 'alphabetic'; ctx.setLineDash([]); if ('fontKerning' in ctx) ctx.fontKerning = 'normal'; return ctx;
}
// The sheet itself: a soft cloudiness, as in paper held to the light, and a fine tooth. Both far below what would disturb a letter.
function tooth(rgba, w, h, grain, seed, random) {
  const cell = Math.max(8, Math.min(w, h) / 14), cols = Math.ceil(w / cell) + 2, rows = Math.ceil(h / cell) + 2, cloud = Float32Array.from({length: cols * rows}, () => (random() - .5) * 1.5 * grain), ease = (t) => t * t * (3 - 2 * t), fx = new Float32Array(w), ix = new Uint16Array(w);
  for (let x = 0; x < w; x++) { ix[x] = x / cell; fx[x] = ease(x / cell - ix[x]); }
  let s = Math.imul(seed, 2654435761) >>> 0 || 1, i = 0; const above = new Float32Array(w), g = 4.6 * grain;
  for (let y = 0; y < h; y++) {
    const r = Math.floor(y / cell), f = ease(y / cell - r), a = r * cols, b = a + cols; let left = 0;
    for (let x = 0; x < w; x++, i += 4) {
      s ^= s << 13; s ^= s >>> 17; s ^= s << 5; const q = ix[x], k = fx[x], up = cloud[a + q] + (cloud[a + q + 1] - cloud[a + q]) * k, low = cloud[b + q] + (cloud[b + q + 1] - cloud[b + q]) * k;
      left = above[x] = ((s >>> 0) / 4294967296 - .5) * g * .62 + left * .3 + above[x] * .3;
      const e = up + (low - up) * f + left + .5; rgba[i] = clamp(rgba[i] + e, 0, 255); rgba[i + 1] = clamp(rgba[i + 1] + e, 0, 255); rgba[i + 2] = clamp(rgba[i + 2] + e, 0, 255);
    }
  }
}
function turned(rgba, w, h) { const out = new Uint8Array(rgba.length), n = w * 4; for (let y = 0; y < h; y++) out.set(rgba.subarray(y * n, y * n + n), (h - 1 - y) * n); return out; }
const mark = (text) => { let a = 0x811c9dc5, b = 5381; for (let i = 0; i < text.length; i++) { const c = text.charCodeAt(i); a = Math.imul(a ^ c, 16777619); b = Math.imul(b, 33) ^ c; } return (a >>> 0).toString(36) + (b >>> 0).toString(36); };

/** Changes only when the picture would. */
export function paperKey(doc, o = {}) {
  const d = read(doc, o.kind), [w, h] = sizeOf(d.kind, o), {more, ...said} = o.words || {}; return mark(JSON.stringify([d, w, h, o.theme || 'ivory', d.kind === 'slides' ? o.slide || 0 : 0, !!o.flip, o.grain ?? true, o.seed ?? 7, said, more ? more(2) : '']));
}

/** The picture of a document. doc: one artifact ({kind, blocks, style, slides, fields, title}) or the whole view with opts.kind.
 *  opts: {w, h, theme: ivory|white|kraft or colours, slide, canvas | make(w, h), words, grain, seed, flip}. flip: the first row is the bottom one, for a surface whose v runs upwards.
 *  Also in the answer: regions [{block, box: [x, y, w, h]}] in parts of the picture from its top left, notes with what did not fit, and key. */
export function drawArtifact(doc, o = {}) {
  const d = read(doc, o.kind), [w, h] = sizeOf(d.kind, o), c = colours(o.theme, d.style.accent, o.words), ctx = board(o, w, h), places = [], random = rng(o.seed ?? 7), notes = [], grain = o.grain === false ? 0 : c.grain * clamp(Number(o.grain ?? 1) || 0, 0, 3);
  ctx.fillStyle = c.paper; ctx.fillRect(0, 0, w, h);
  if (grain) { // a few short fibres pressed into the sheet, hardly seen, always the same ones
    const u = Math.min(w, h) / 1000; ctx.lineWidth = Math.max(.6, .8 * u);
    for (let i = 0; i < 110; i++) { const x = random() * w, y = random() * h, a = random() * Math.PI * 2, l = (5 + random() * 12) * u, bend = (random() - .5) * l * .35; ctx.strokeStyle = random() < .4 ? veil(c.ink, .022 * grain) : `rgba(255,255,255,${.16 * grain})`; ctx.beginPath(); ctx.moveTo(x, y); ctx.quadraticCurveTo(x + Math.cos(a) * l / 2 - Math.sin(a) * bend, y + Math.sin(a) * l / 2 + Math.cos(a) * bend, x + Math.cos(a) * l, y + Math.sin(a) * l); ctx.stroke(); }
  }
  let got = null, n = 0;
  if (d.kind === 'invitation') got = invitation(ctx, d, w, h, c, places);
  else if (d.kind === 'budget') got = budget(ctx, d, w, h, c, places);
  else { n = clamp(Math.floor(Number(o.slide) || 0), 0, Math.max(0, d.slides.length - 1)); got = slide(ctx, d, w, h, c, places, n); }
  const missing = got.hidden + d.lost;
  if (missing) notes.push(missing === 1 ? 'One line does not fit on the paper.' : `${missing} lines do not fit on the paper.`); if (got.short) notes.push(got.short === 1 ? 'One text is shortened on the paper.' : `${got.short} texts are shortened on the paper.`); if (got.over) notes.push('This document is too long for paper of this shape.');
  let rgba = new Uint8Array(ctx.getImageData(0, 0, w, h).data.buffer);
  if (grain) tooth(rgba, w, h, grain, o.seed ?? 7, random);
  if (o.flip) rgba = turned(rgba, w, h);
  return {w, h, rgba, width: w, height: h, data: rgba, kind: d.kind, slide: n, slides: d.slides ? d.slides.length : 0, flip: !!o.flip, scale: got.k, notes, key: paperKey(doc, o), regions: places.map((p) => ({block: p.block, box: [p.x / w, p.y / h, p.w / w, p.h / h]}))};
}

/** After an accepted edit: the same picture object while nothing on it changed, so the renderer sends nothing to the graphics chip. */
export function refreshArtifact(last, doc, o = {}) { return last && last.key === paperKey(doc, o) ? last : drawArtifact(doc, o); }

/** The block under a texture place, for a click on the paper in the scene; null beside the text. */
export function blockAt(art, u, v) {
  const x = u - Math.floor(u), y0 = v - Math.floor(v), y = art.flip ? 1 - y0 : y0, r = art.regions.find(({box: b}) => x >= b[0] && x <= b[0] + b[2] && y >= b[1] && y <= b[1] + b[3]); return r ? r.block : null;
}

/** A small tag, only as large as its text. opts: {size, face, weight, ink, paper: colour or null for none, edge, pad, width, lines, align, canvas, flip}. */
export function label(text, o = {}) {
  const size = clamp(Number(o.size) || 44, 6, 400), pad = clamp(Number(o.pad ?? size * .5) || 0, 0, 400), st = {size, weight: clamp(Math.round(Number(o.weight) || 600), 100, 900), face: o.face === 'serif' ? 'serif' : 'sans'}, paper = o.paper === null ? null : isHex(o.paper) ? o.paper : THEMES.ivory.paper, ink = isHex(o.ink) ? o.ink : THEMES.ivory.ink;
  const said = clean(text, 600).trim() || ' ', spans = [{text: said, gap: false}], lh = size * (TALL.test(said) ? 1.5 : 1.25); let ctx = board(o, 8, 8); use(ctx, st, 1);
  const got = wrap(ctx, spans, clamp(Number(o.width) || 1600, 16, MAX.side) - pad * 2, clamp(Math.floor(Number(o.lines) || 3), 1, 20)), wide_ = Math.max(...got.lines.map((l) => wide(ctx, l))), w = clamp(Math.ceil(wide_ + pad * 2), 8, MAX.side), h = clamp(Math.ceil(got.lines.length * lh + pad), 8, MAX.side);
  ctx = board({...o, canvas: ctx.canvas}, w, h);
  if (paper) { const r = Math.min(h / 2, size * .45), e = Math.max(1, size * .035); ctx.beginPath(); if (ctx.roundRect) ctx.roundRect(e, e, w - e * 2, h - e * 2, r); else ctx.rect(e, e, w - e * 2, h - e * 2); ctx.fillStyle = paper; ctx.fill(); ctx.strokeStyle = isHex(o.edge) ? o.edge : veil(ink, .22); ctx.lineWidth = e; ctx.stroke(); }
  use(ctx, st, 1); got.lines.forEach((l, i) => drawLine(ctx, l, pad, pad / 2 + (i + .5) * lh + size * .34, w - pad * 2, ['left', 'right'].includes(o.align) ? o.align : 'center', ink, ink, size));
  let rgba = new Uint8Array(ctx.getImageData(0, 0, w, h).data.buffer); if (o.flip) rgba = turned(rgba, w, h); return {w, h, rgba, width: w, height: h, data: rgba, aspect: w / h, flip: !!o.flip, short: got.short};
}
