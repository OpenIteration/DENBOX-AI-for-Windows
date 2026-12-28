// Point clouds: reading XYZ and PLY, showing fewer points, clipping and picking.
// Cloud = {pos: Float32Array, col: Uint8Array of sRGB or null, count, bounds}. Readers add errors: [{row, why}] (the first 100) and refused, the number of all rows left out.
import { sub, dot, norm, len, rng } from './math.mjs';

export const MAX_POINTS = 2000000;
export const FARTHEST = 1e6;
const MANY = `This file has more than ${MAX_POINTS} points.`;

function cloud(pos, col, more = {}) {
  const min = [Infinity, Infinity, Infinity], max = [-Infinity, -Infinity, -Infinity];
  for (let i = 0; i < pos.length; i++) { const k = i % 3; if (pos[i] < min[k]) min[k] = pos[i]; if (pos[i] > max[k]) max[k] = pos[i]; }
  const none = !pos.length; return { pos, col, count: pos.length / 3, bounds: { min: none ? [0, 0, 0] : min, max: none ? [0, 0, 0] : max, empty: none }, ...more };
}
const wrong = (p) => p.every(Number.isFinite) ? (p.some((x) => Math.abs(x) > FARTHEST) ? 'A place is too far away.' : '') : 'A place is not a number.';
const NUMBER = /^[+-]?(\d+\.?\d*|\.\d+)(e[+-]?\d+)?$/i, num = (s) => NUMBER.test(s ?? '') ? Number(s) : NaN;
function report() { const r = { errors: [], refused: 0 }; r.no = (row, why, n = 1) => { r.refused += n; if (r.errors.length < 100) r.errors.push({ row, why }); }; return r; }
const finish = (pos, col, r) => { if (!pos.length) throw new Error(r.errors.length ? `No row could be used. Row ${r.errors[0].row}: ${r.errors[0].why}` : 'This file has no points.'); return cloud(Float32Array.from(pos), col, { errors: r.errors, refused: r.refused }); };

// Columns 4 to 6 are directions and not colours when some are below zero and none is beyond 1. A file of colours is clear after a few rows.
function directions(text) {
  let below = false;
  for (let at = 0; at <= text.length;) {
    let end = text.indexOf('\n', at); if (end < 0) end = text.length; const line = end - at > 1000 ? '' : text.slice(at, end).replace(/#.*/, '').trim(); at = end + 1; if (!line) continue; const w = line.split(/\s*[,;]\s*|\s+/); if (w.length !== 6) continue;
    for (let k = 3; k < 6; k++) { const x = num(w[k]); if (!Number.isFinite(x)) break; if (Math.abs(x) > 1.0001) return false; if (x < 0) below = true; }
  }
  return below;
}
/** One point a row: x y z, then red green blue from 0 to 255 if wanted. Six columns with directions are read too, without the directions. Spaces, commas or semicolons between. # starts a remark. Rows count from 1. */
export function parseXYZ(text, { limit = MAX_POINTS } = {}) {
  if (typeof text !== 'string') throw new Error('This is not a text file.');
  const pos = [], col = [], r = report(); let coloured = false, row = 0, first = true; const ways = directions(text);
  for (let at = 0; at <= text.length;) {
    let end = text.indexOf('\n', at); if (end < 0) end = text.length; row++;
    if (end - at > 1000) { r.no(row, 'The row is too long.'); at = end + 1; first = false; continue; }
    const line = text.slice(at, end).replace(/#.*/, '').trim(); at = end + 1; if (!line) continue;
    const w = line.split(/\s*[,;]\s*|\s+/); if (first && w.length === 1 && /^\d+$/.test(w[0])) { first = false; continue; } first = false;
    if (w.length !== 3 && w.length !== 6) { r.no(row, `A row needs 3 or 6 numbers, not ${w.length}.`); continue; }
    const p = w.map(num), why = wrong(p.slice(0, 3)) || (p.length === 6 && !ways && !p.slice(3).every((x) => x >= 0 && x <= 255) ? 'A colour is not a number from 0 to 255.' : ''); if (why) { r.no(row, why); continue; }
    if (pos.length / 3 >= limit) throw new Error(MANY.replace(MAX_POINTS, limit));
    pos.push(p[0], p[1], p[2]); if (p.length === 6 && !ways) { coloured = true; col.push(p[3], p[4], p[5]); } else col.push(255, 255, 255);
  }
  return finish(pos, coloured ? Uint8Array.from(col, Math.round) : null, r);
}

const TYPES = { char: ['getInt8', 1], int8: ['getInt8', 1], uchar: ['getUint8', 1], uint8: ['getUint8', 1], short: ['getInt16', 2], int16: ['getInt16', 2], ushort: ['getUint16', 2], uint16: ['getUint16', 2], int: ['getInt32', 4], int32: ['getInt32', 4], uint: ['getUint32', 4], uint32: ['getUint32', 4], float: ['getFloat32', 4], float32: ['getFloat32', 4], double: ['getFloat64', 8], float64: ['getFloat64', 8] };
/** PLY as text or binary little-endian. Only the points are read; faces and other lists are passed over. Rows count from 1 among the points. */
export function parsePLY(bytes, { limit = MAX_POINTS } = {}) {
  const b = bytes instanceof Uint8Array ? bytes : new Uint8Array(bytes), text = (from, to) => { let s = ''; for (let i = from; i < to; i++) s += String.fromCharCode(b[i]); return s; };
  let at = 0; const line = () => { let e = at; while (e < b.length && b[e] !== 10) { e++; if (e - at > 1000) throw new Error('A line in this PLY file is too long.'); } if (e >= b.length) throw new Error('This PLY file ends too early.'); const s = text(at, e).trim(); at = e + 1; return s; };
  if (b.length < 4 || text(0, 3) !== 'ply' || line() !== 'ply') throw new Error('This is not a PLY file.');
  const elements = []; let format = '';
  for (let i = 0; ; i++) {
    if (i > 500) throw new Error('The start of this PLY file is too long.'); const w = line().split(/\s+/); if (w[0] === 'end_header') break;
    if (w[0] === 'format') format = w[1]; else if (w[0] === 'element') { if (!/^\d{1,10}$/.test(w[2] ?? '')) throw new Error('This PLY file has a wrong count.'); elements.push({ name: w[1], count: Number(w[2]), props: [] }); }
    else if (w[0] === 'property') { const e = elements.at(-1), types = w[1] === 'list' ? [w[2], w[3]] : [w[1]]; if (!e || !types.every((t) => Object.hasOwn(TYPES, t))) throw new Error(`This PLY file has a property that is not known: ${w.slice(1).join(' ').slice(0, 60)}.`); e.props.push({ name: w.at(-1), type: types.at(-1), list: w[1] === 'list' ? w[2] : null }); }
    else if (!['comment', 'obj_info', ''].includes(w[0])) throw new Error('The start of this PLY file cannot be read.');
  }
  if (!['ascii', 'binary_little_endian'].includes(format)) throw new Error(format === 'binary_big_endian' ? 'Big-endian PLY files cannot be read. Save it as little-endian or text.' : 'The format of this PLY file is not known.');
  const which = elements.findIndex((e) => e.name === 'vertex'), e = elements[which]; if (!e) throw new Error('This PLY file has no points.'); if (e.count > limit) throw new Error(MANY.replace(MAX_POINTS, limit));
  const place = (...names) => e.props.findIndex((p) => names.includes(p.name) && !p.list), xyz = [place('x'), place('y'), place('z')], rgb = [place('red', 'r', 'diffuse_red'), place('green', 'g', 'diffuse_green'), place('blue', 'b', 'diffuse_blue')];
  if (xyz.includes(-1)) throw new Error('The points of this PLY file have no x, y and z.');
  const coloured = !rgb.includes(-1), scale = rgb.map((i) => !coloured ? 1 : /float|double/.test(e.props[i].type) ? 255 : /16|short/.test(e.props[i].type) ? 255 / 65535 : 1), pos = [], col = [], r = report();
  const take = (v, row) => {
    const p = xyz.map((i) => v[i]), why = wrong(p); if (why) return r.no(row, why);
    if (coloured) { const c = rgb.map((i, k) => v[i] * scale[k]); if (!c.every((x) => x >= 0 && x <= 255.001)) return r.no(row, 'A colour is out of range.'); col.push(...c.map(Math.round)); } pos.push(...p);
  };
  if (format === 'ascii') {
    const next = () => { if (at >= b.length) return null; let end = b.indexOf(10, at); if (end < 0) end = b.length; const s = end - at > 10000 ? '?' : text(at, end).trim(); at = end + 1; return s; };
    for (let k = 0; k < which; k++) for (let i = 0; i < elements[k].count; i++) if (next() === null) throw new Error('This PLY file ends too early.');
    for (let i = 1; i <= e.count; i++) {
      const s = next(); if (s === null) { r.no(i, `The file ends too early: ${e.count - i + 1} rows are missing.`, e.count - i + 1); break; }
      const w = s.split(/\s+/), v = []; let j = 0; for (const p of e.props) { if (p.list) { const n = num(w[j++]); if (!(n >= 0)) { j = -1; break; } j += n; v.push(0); } else v.push(num(w[j++])); }
      if (j !== w.length) r.no(i, 'The row does not have the right number of values.'); else take(v, i);
    }
  } else {
    const d = new DataView(b.buffer, b.byteOffset, b.byteLength), one = (t) => { const [f, n] = TYPES[t]; if (at + n > b.length) return null; const x = d[f](at, true); at += n; return x; };
    const read = (el) => { const v = []; for (const p of el.props) { if (p.list) { const n = one(p.list); if (n === null || !(n >= 0) || at + n * TYPES[p.type][1] > b.length) return null; at += n * TYPES[p.type][1]; v.push(0); } else { const x = one(p.type); if (x === null) return null; v.push(x); } } return v; };
    for (let k = 0; k < which; k++) if (elements[k].props.length) for (let i = 0; i < elements[k].count; i++) if (!read(elements[k])) throw new Error('This PLY file ends too early.');
    for (let i = 1; i <= e.count; i++) { const v = read(e); if (!v) { r.no(i, `The file ends too early: ${e.count - i + 1} rows are missing.`, e.count - i + 1); break; } take(v, i); }
  }
  return finish(pos, coloured ? Uint8Array.from(col) : null, r);
}

// Keeps the points at these places; from tells where each one was in the cloud given
function keep(c, list) {
  const pos = new Float32Array(list.length * 3), col = c.col ? new Uint8Array(list.length * 3) : null;
  list.forEach((i, k) => { for (let j = 0; j < 3; j++) { pos[k * 3 + j] = c.pos[i * 3 + j]; if (col) col[k * 3 + j] = c.col[i * 3 + j]; } });
  return cloud(pos, col, { from: Uint32Array.from(list) });
}
/** Level 0 has all points, each further level about half. A level is always part of the one before, and the bounds stay the same. */
export function lod(c, level = 0) {
  level = Math.min(31, Math.max(0, Math.round(level) || 0)); const ends = new Set(), list = [], limit = 1 / 2 ** level;
  for (let k = 0; k < 3; k++) { let lo = -1, hi = -1; for (let i = 0; i < c.count; i++) { const x = c.pos[i * 3 + k]; if (lo < 0 && x === c.bounds.min[k]) lo = i; if (hi < 0 && x === c.bounds.max[k]) hi = i; } if (lo >= 0) ends.add(lo); if (hi >= 0) ends.add(hi); }
  for (let i = 0; i < c.count; i++) { if (rng(i)() < limit || ends.has(i)) list.push(i); }
  return keep(c, list);
}
/** Keeps what lies inside a box {min, max} and in front of a plane {n, d}, edges included. */
export function clip(c, { box = null, plane = null } = {}) {
  const list = [];
  for (let i = 0; i < c.count; i++) { const p = [c.pos[i * 3], c.pos[i * 3 + 1], c.pos[i * 3 + 2]]; if ((!box || p.every((x, k) => x >= box.min[k] && x <= box.max[k])) && (!plane || dot(plane.n, p) >= plane.d)) list.push(i); }
  return keep(c, list);
}
/** The first point along a ray that is nearer to it than radius + spread * distance: {index, t, off, point} or null. */
export function pick(c, origin, direction, { radius = .01, spread = 0 } = {}) {
  const d = norm(direction); let best = null; if (!len(d)) return null;
  for (let i = 0; i < c.count; i++) { const p = [c.pos[i * 3], c.pos[i * 3 + 1], c.pos[i * 3 + 2]], w = sub(p, origin), t = dot(w, d); if (t < 0 || (best && t >= best.t)) continue; const off = Math.sqrt(Math.max(0, dot(w, w) - t * t)); if (off <= radius + spread * t) best = { index: i, t, off, point: p }; }
  return best;
}
