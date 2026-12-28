// Files: PNG and ZIP, and GLB in both directions. No library, nothing asynchronous, the same in Node and in a browser. What comes from outside is checked before it is used.
import { srgbToLinear, linearToSrgb, quatXYZ, quatMatrix, quatNorm, quatAxis, slerp, lerp, sub, cross, dot, norm, len, clamp, RAD } from './math.mjs';
import { normals, merge } from './mesh.mjs';
import { placeMatrix } from './looks.mjs';
import { apply, emptyScene, validateScene, sceneAt, buildMeshes, field, decompose, worldMatrix, makeAsset, fromBase64, packMesh, packPoints, LOOK, LIMITS } from './model.mjs';

const need = (ok, why) => { if (!ok) throw new Error(why); };
const utf8 = s => new TextEncoder().encode(s);
const join = list => { let n = 0; for (const b of list) n += b.length; const out = new Uint8Array(n); n = 0; for (const b of list) { out.set(b, n); n += b.length; } return out; };
const bytesOf = b => b instanceof Uint8Array ? b : b instanceof ArrayBuffer ? new Uint8Array(b) : ArrayBuffer.isView(b) ? new Uint8Array(b.buffer, b.byteOffset, b.byteLength) : (() => { throw new Error('This is not file data.'); })();

const CRC = (() => { const t = new Uint32Array(256); for (let n = 0; n < 256; n++) { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1; t[n] = c >>> 0; } return t; })();
export function crc32(bytes, start = 0) { let c = ~start >>> 0; for (let i = 0; i < bytes.length; i++) c = CRC[(c ^ bytes[i]) & 255] ^ (c >>> 8); return ~c >>> 0; }
function adler32(bytes) { let a = 1, b = 0; for (let i = 0; i < bytes.length;) { const end = Math.min(i + 3800, bytes.length); for (; i < end; i++) { a += bytes[i]; b += a; } a %= 65521; b %= 65521; } return ((b << 16) | a) >>> 0; }

const LEN_BASE = [3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31, 35, 43, 51, 59, 67, 83, 99, 115, 131, 163, 195, 227, 258], LEN_BITS = [0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 0];
const DIST_BASE = [1, 2, 3, 4, 5, 7, 9, 13, 17, 25, 33, 49, 65, 97, 129, 193, 257, 385, 513, 769, 1025, 1537, 2049, 3073, 4097, 6145, 8193, 12289, 16385, 24577], DIST_BITS = [0, 0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7, 8, 8, 9, 9, 10, 10, 11, 11, 12, 12, 13, 13];
const ORDER = [16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15];

function huffman(lengths) {
  const count = new Uint16Array(16), at = new Uint16Array(16), symbol = new Uint16Array(lengths.length);
  for (const l of lengths) count[l]++;
  let left = 1, used = lengths.length - count[0];
  for (let i = 1; i < 16; i++) { left = (left << 1) - count[i]; need(left >= 0, 'The compressed data is damaged.'); }
  need(left === 0 || used <= 1, 'The compressed data is damaged.');
  count[0] = 0;
  for (let i = 1; i < 16; i++) at[i] = at[i - 1] + count[i - 1];
  for (let s = 0; s < lengths.length; s++) if (lengths[s]) symbol[at[lengths[s]]++] = s;
  // One look-up for codes of up to 9 bits, which is nearly all of them; longer ones are walked bit by bit.
  const fast = new Uint16Array(512); let code = 0, k = 0;
  for (let l = 1; l <= 9; l++) { for (let i = 0; i < count[l]; i++, code++, k++) { let r = 0; for (let b = 0; b < l; b++) if (code >> b & 1) r |= 1 << (l - 1 - b); for (; r < 512; r += 1 << l) fast[r] = l << 9 | symbol[k]; } code <<= 1; }
  return { count, symbol, fast };
}
const FIXED = (() => { const l = new Uint8Array(288).fill(8, 0, 144).fill(9, 144, 256).fill(7, 256, 280).fill(8, 280); return [huffman(l), huffman(new Uint8Array(32).fill(5))]; })();

// Raw deflate data. max: never makes more than this many bytes, so a tiny file cannot fill the memory.
function inflateRaw(src, max) {
  let out = new Uint8Array(Math.min(max, Math.max(1024, src.length * 4))), n = 0, pos = 0, hold = 0, bits = 0;
  const room = more => { need(n + more <= max, 'The compressed data unpacks to more than it says.'); if (n + more > out.length) { const big = new Uint8Array(Math.min(max, Math.max(out.length * 2, n + more))); big.set(out.subarray(0, n)); out = big; } };
  const take = c => { while (bits < c) { need(pos < src.length, 'The compressed data ends too early.'); hold |= src[pos++] << bits; bits += 8; } const v = hold & ((1 << c) - 1); hold >>>= c; bits -= c; return v; };
  const symbol = h => {
    while (bits < 15 && pos < src.length) { hold |= src[pos++] << bits; bits += 8; }
    const f = h.fast[hold & 511], l = f >> 9;
    if (l && l <= bits) { hold >>>= l; bits -= l; return f & 511; }
    let code = 0, first = 0, index = 0;
    for (let i = 1; i < 16; i++) { need(i <= bits, 'The compressed data ends too early.'); code |= hold >> (i - 1) & 1; const c = h.count[i]; if (code - c < first) { hold >>>= i; bits -= i; return h.symbol[index + (code - first)]; } index += c; first = (first + c) << 1; code <<= 1; }
    throw new Error('The compressed data is damaged.');
  };
  for (let last = 0; !last;) {
    last = take(1); const kind = take(2);
    if (kind === 0) {
      pos -= bits >> 3; hold = 0; bits = 0;
      need(pos + 4 <= src.length, 'The compressed data ends too early.');
      const size = src[pos] | src[pos + 1] << 8; need((size ^ 0xffff) === (src[pos + 2] | src[pos + 3] << 8), 'The compressed data is damaged.');
      pos += 4; need(pos + size <= src.length, 'The compressed data ends too early.'); room(size); out.set(src.subarray(pos, pos + size), n); n += size; pos += size; continue;
    }
    need(kind < 3, 'The compressed data is damaged.');
    let [lit, dist] = FIXED;
    if (kind === 2) {
      const nl = take(5) + 257, nd = take(5) + 1, nc = take(4) + 4, cl = new Uint8Array(19), l = new Uint8Array(nl + nd);
      need(nl <= 286 && nd <= 30, 'The compressed data is damaged.');
      for (let i = 0; i < nc; i++) cl[ORDER[i]] = take(3);
      const h = huffman(cl);
      for (let i = 0; i < nl + nd;) { const s = symbol(h); if (s < 16) { l[i++] = s; continue; } need(s !== 16 || i, 'The compressed data is damaged.'); const v = s === 16 ? l[i - 1] : 0; let r = s === 16 ? 3 + take(2) : s === 17 ? 3 + take(3) : 11 + take(7); need(i + r <= nl + nd, 'The compressed data is damaged.'); while (r--) l[i++] = v; }
      need(l[256], 'The compressed data is damaged.');
      lit = huffman(l.subarray(0, nl)); dist = huffman(l.subarray(nl));
    }
    for (;;) {
      const s = symbol(lit);
      if (s < 256) { if (n >= out.length) room(1); out[n++] = s; continue; }
      if (s === 256) break;
      need(s < 286, 'The compressed data is damaged.');
      const size = LEN_BASE[s - 257] + take(LEN_BITS[s - 257]), d = symbol(dist); need(d < 30, 'The compressed data is damaged.');
      const back = DIST_BASE[d] + take(DIST_BITS[d]); need(back <= n, 'The compressed data is damaged.');
      room(size); for (let i = 0; i < size; i++, n++) out[n] = out[n - back];
    }
  }
  return { out: out.subarray(0, n), used: pos - (bits >> 3) };
}
// zlib data (RFC 1950), as in a PNG. Works the same in Node and in a browser, at once, without either one's own inflate.
export function inflate(data, max = 1 << 28) {
  const src = bytesOf(data);
  need(src.length >= 6 && (src[0] & 15) === 8 && src[0] >> 4 <= 7 && !((src[0] << 8 | src[1]) % 31) && !(src[1] & 32), 'This is not zlib data.');
  const { out, used } = inflateRaw(src.subarray(2), max), a = used + 2;
  need(a + 4 <= src.length, 'The compressed data ends too early.');
  need(((src[a] << 24 | src[a + 1] << 16 | src[a + 2] << 8 | src[a + 3]) >>> 0) === adler32(out), 'The compressed data is damaged: its checksum is wrong.');
  return out;
}

// One block with the fixed code and a short search for repeats: small enough to read, good on flat areas. Stored blocks if that would be longer.
export function deflate(data) {
  const src = bytesOf(data), n = src.length, storedSize = n + 5 * Math.max(1, Math.ceil(n / 65535)) + 6;
  const out = new Uint8Array(storedSize + 64); out[0] = 0x78; out[1] = 0x01;
  let at = 2, hold = 0, bits = 0, tooLong = false;
  const put = (v, c) => { hold |= v << bits; bits += c; while (bits >= 8) { out[at++] = hold & 255; hold >>>= 8; bits -= 8; } };
  const flip = (v, c) => { let r = 0; while (c--) { r = r << 1 | v & 1; v >>= 1; } return r; };
  const code = new Uint16Array(288), size = new Uint8Array(288), dcode = new Uint8Array(30).map((_, i) => flip(i, 5));
  for (let i = 0; i < 288; i++) { const [v, c] = i < 144 ? [48 + i, 8] : i < 256 ? [400 + i - 144, 9] : i < 280 ? [i - 256, 7] : [192 + i - 280, 8]; code[i] = flip(v, c); size[i] = c; }
  const lenSym = new Uint8Array(259); for (let s = 0; s < 29; s++) for (let l = LEN_BASE[s]; l <= 258 && l < LEN_BASE[s] + (1 << LEN_BITS[s]); l++) lenSym[l] = s;
  const distSym = d => { let s = 29; while (DIST_BASE[s] > d) s--; return s; };
  const head = new Int32Array(32768).fill(-1), prev = new Int32Array(32768);
  const hash = i => ((src[i] << 10 ^ src[i + 1] << 5 ^ src[i + 2]) * 40503 >>> 3) & 32767;
  put(1, 1); put(1, 2);
  for (let i = 0; i < n;) {
    if (at > storedSize) { tooLong = true; break; }
    let best = 0, back = 0;
    if (i + 2 < n) {
      const h = hash(i), most = Math.min(258, n - i);
      for (let p = head[h], tries = 12; p >= 0 && i - p <= 32768 && tries--; p = prev[p & 32767]) {
        if (src[p + best] !== src[i + best]) continue;
        let l = 0; while (l < most && src[p + l] === src[i + l]) l++;
        if (l > best) { best = l; back = i - p; if (l === most) break; }
      }
      prev[i & 32767] = head[h]; head[h] = i;
    }
    if (best >= 4 || best === 3 && back < 4096) {
      const s = lenSym[best], d = distSym(back); put(code[257 + s], size[257 + s]); put(best - LEN_BASE[s], LEN_BITS[s]); put(dcode[d], 5); put(back - DIST_BASE[d], DIST_BITS[d]);
      const end = i + best; for (i++; i < end; i++) if (best < 64 && i + 2 < n) { const h = hash(i); prev[i & 32767] = head[h]; head[h] = i; }
    } else { put(code[src[i]], size[src[i]]); i++; }
  }
  if (!tooLong) { put(code[256], 7); if (bits) put(0, 8 - bits); }
  if (tooLong || at > storedSize - 4) {
    at = 2; let i = 0;
    do { const c = Math.min(65535, n - i); out[at++] = i + c >= n ? 1 : 0; out[at++] = c & 255; out[at++] = c >> 8; out[at++] = ~c & 255; out[at++] = ~c >> 8 & 255; out.set(src.subarray(i, i + c), at); at += c; i += c; } while (i < n);
  }
  const sum = adler32(src); for (const s of [24, 16, 8, 0]) out[at++] = sum >>> s & 255;
  return out.slice(0, at);
}

const PNG = [137, 80, 78, 71, 13, 10, 26, 10], SIDE = 16384, PIXELS = 1 << 26;
// rgba: straight (not premultiplied) sRGB values, row by row from the top. Uint8Array 0..255, Uint16Array 0..65535, or Float32Array 0..1.
// With depth 16 all 16 bits are written; 8-bit input is widened exactly (255 → 65535).
export function encodePNG(rgba, w, h, { depth = 8 } = {}) {
  need(Number.isInteger(w) && Number.isInteger(h) && w > 0 && h > 0 && w <= SIDE && h <= SIDE && w * h <= PIXELS, 'A picture can have up to ' + SIDE + ' pixels a side and ' + PIXELS + ' in all.');
  need(depth === 8 || depth === 16, 'A PNG here has 8 or 16 bits per channel.');
  need(rgba && rgba.length === w * h * 4, 'The picture data does not fit ' + w + ' × ' + h + ' pixels.');
  const float = rgba instanceof Float32Array || rgba instanceof Float64Array, wide = rgba instanceof Uint16Array;
  need(float || wide || rgba instanceof Uint8Array || rgba instanceof Uint8ClampedArray, 'The picture data has an unknown number format.');
  const bpp = depth / 2, row = w * bpp, flat = new Uint8Array(row * h);
  if (depth === 8) { if (float) for (let i = 0; i < rgba.length; i++) flat[i] = Math.round(Math.min(1, Math.max(0, rgba[i] || 0)) * 255); else if (wide) for (let i = 0; i < rgba.length; i++) flat[i] = Math.round(rgba[i] / 257); else flat.set(rgba); }
  else for (let i = 0; i < rgba.length; i++) { const v = float ? Math.round(Math.min(1, Math.max(0, rgba[i] || 0)) * 65535) : wide ? rgba[i] : rgba[i] * 257; flat[i * 2] = v >> 8; flat[i * 2 + 1] = v & 255; }
  const raw = new Uint8Array((row + 1) * h);
  for (let y = 0; y < h; y++) {
    // Of nothing, left and above, the row filter with the smallest differences; those compress best.
    const o = y * row, sums = [0, 0, 0];
    for (let x = 0; x < row; x++) { const v = flat[o + x], a = x >= bpp ? flat[o + x - bpp] : 0, b = y ? flat[o + x - row] : 0, l = v - a & 255, u = v - b & 255; sums[0] += v < 128 ? v : 256 - v; sums[1] += l < 128 ? l : 256 - l; sums[2] += u < 128 ? u : 256 - u; }
    const f = sums[2] <= sums[1] && sums[2] <= sums[0] ? 2 : sums[1] <= sums[0] ? 1 : 0, r = y * (row + 1); raw[r] = f;
    for (let x = 0; x < row; x++) raw[r + 1 + x] = flat[o + x] - (f === 1 ? x >= bpp ? flat[o + x - bpp] : 0 : f === 2 && y ? flat[o + x - row] : 0);
  }
  const chunk = (type, data) => { const b = new Uint8Array(data.length + 12), v = new DataView(b.buffer); v.setUint32(0, data.length); b.set(utf8(type), 4); b.set(data, 8); v.setUint32(data.length + 8, crc32(b.subarray(4, data.length + 8))); return b; };
  const top = new Uint8Array(13), v = new DataView(top.buffer); v.setUint32(0, w); v.setUint32(4, h); top[8] = depth; top[9] = 6;
  return join([new Uint8Array(PNG), chunk('IHDR', top), chunk('sRGB', new Uint8Array([0])), chunk('IDAT', deflate(raw)), chunk('IEND', new Uint8Array(0))]);
}

// Any still PNG → {w,h,depth:8|16,data}: straight RGBA, Uint8Array, or Uint16Array for a 16-bit file. colorType and bits tell what was in the file.
export function decodePNG(input) {
  const b = bytesOf(input), v = new DataView(b.buffer, b.byteOffset, b.byteLength);
  need(b.length > 45 && PNG.every((x, i) => b[i] === x), 'This is not a PNG picture.');
  let head = null, palette = null, clear = null, ended = false; const data = [];
  for (let at = 8; at < b.length && !ended;) {
    need(at + 12 <= b.length, 'The PNG picture ends too early.');
    const size = v.getUint32(at), type = String.fromCharCode(...b.subarray(at + 4, at + 8)); need(size <= b.length - at - 12, 'The PNG picture ends too early.');
    const body = b.subarray(at + 8, at + 8 + size); need(v.getUint32(at + 8 + size) === crc32(b.subarray(at + 4, at + 8 + size)), 'The PNG picture is damaged: a checksum is wrong.');
    at += size + 12;
    if (!head) { need(type === 'IHDR' && size === 13, 'The PNG picture has no header.'); head = { w: v.getUint32(16), h: v.getUint32(20), bits: b[24], color: b[25], lace: b[28] }; need(!b[26] && !b[27] && head.lace < 2, 'The PNG picture has an unknown format.'); }
    else if (type === 'PLTE') { need(size && size <= 768 && size % 3 === 0, 'The PNG picture has a damaged palette.'); palette = body; }
    else if (type === 'tRNS') clear = body;
    else if (type === 'IDAT') data.push(body);
    else if (type === 'IEND') ended = true;
    else need(type.charCodeAt(0) & 32, 'The PNG picture needs "' + type.replace(/[^A-Za-z]/g, '?') + '", which is not supported.');
  }
  need(ended && data.length, 'The PNG picture ends too early.');
  const { w, h, bits, color, lace } = head, parts = { 0: 1, 2: 3, 3: 1, 4: 2, 6: 4 }[color];
  need(w && h && w <= SIDE && h <= SIDE && w * h <= PIXELS, 'The PNG picture is too large.');
  need(parts && ({ 0: [1, 2, 4, 8, 16], 3: [1, 2, 4, 8] }[color] || [8, 16]).includes(bits) && (color !== 3 || palette), 'The PNG picture has an unknown format.');
  const perPixel = parts * bits, bpp = Math.max(1, perPixel >> 3);
  const passes = (lace ? [[0, 0, 8, 8], [4, 0, 8, 8], [0, 4, 4, 8], [2, 0, 4, 4], [0, 2, 2, 4], [1, 0, 2, 2], [0, 1, 1, 2]] : [[0, 0, 1, 1]]).map(([x, y, dx, dy]) => ({ x, y, dx, dy, w: Math.ceil((w - x) / dx), h: Math.ceil((h - y) / dy) })).filter(p => p.w > 0 && p.h > 0);
  const total = passes.reduce((s, p) => s + (Math.ceil(p.w * perPixel / 8) + 1) * p.h, 0), raw = inflate(join(data), total);
  need(raw.length === total, 'The PNG picture ends too early.');
  const deep = bits === 16, out = deep ? new Uint16Array(w * h * 4) : new Uint8Array(w * h * 4), full = deep ? 65535 : 255, wide = 255 / ((1 << Math.min(bits, 8)) - 1);
  const key = clear && (color === 0 || color === 2) && clear.length >= parts * 2 ? Array.from({ length: parts }, (_, i) => clear[i * 2] << 8 | clear[i * 2 + 1]) : null;
  let at = 0; const c = [0, 0, 0, 0];
  for (const p of passes) {
    const row = Math.ceil(p.w * perPixel / 8); let above = new Uint8Array(row);
    for (let y = 0; y < p.h; y++) {
      const f = raw[at++], line = raw.subarray(at, at + row); at += row; need(f < 5, 'The PNG picture is damaged.');
      for (let x = 0; f && x < row; x++) {
        const l = x >= bpp ? line[x - bpp] : 0, u = above[x];
        if (f === 1) line[x] += l; else if (f === 2) line[x] += u; else if (f === 3) line[x] += l + u >> 1;
        else { const d = x >= bpp ? above[x - bpp] : 0, q = l + u - d, a = Math.abs(q - l), e = Math.abs(q - u), g = Math.abs(q - d); line[x] += a <= e && a <= g ? l : e <= g ? u : d; }
      }
      above = line;
      for (let x = 0; x < p.w; x++) {
        for (let i = 0; i < parts; i++) { const k = x * parts + i; c[i] = deep ? line[k * 2] << 8 | line[k * 2 + 1] : bits === 8 ? line[k] : line[k * bits >> 3] >> 8 - bits - (k * bits & 7) & (1 << bits) - 1; }
        const o = ((p.y + y * p.dy) * w + p.x + x * p.dx) * 4;
        if (color === 3) { need(c[0] * 3 < palette.length, 'The PNG picture has a damaged palette.'); for (let i = 0; i < 3; i++) out[o + i] = palette[c[0] * 3 + i]; out[o + 3] = clear && c[0] < clear.length ? clear[c[0]] : 255; continue; }
        const seen = key && key.every((k, i) => k === c[i]) ? 0 : full, scaled = i => deep ? c[i] : Math.round(c[i] * wide);
        if (color === 0 || color === 4) { out[o] = out[o + 1] = out[o + 2] = scaled(0); out[o + 3] = color === 4 ? c[1] : seen; }
        else { out[o] = c[0]; out[o + 1] = c[1]; out[o + 2] = c[2]; out[o + 3] = color === 6 ? c[3] : seen; }
      }
    }
  }
  return { w, h, depth: deep ? 16 : 8, colorType: color, bits, data: out };
}

// Files side by side in one ZIP, uncompressed: numbered frames are PNG already. files: [{name,bytes}]. The same files make the same ZIP.
export function zipStore(files) {
  need(files.length <= 65534, 'A ZIP here holds up to 65,534 files.');
  const seen = new Set(), parts = [], list = []; let at = 0;
  for (const f of files) {
    const name = String(f.name), bytes = bytesOf(f.bytes);
    need(name && name.length < 200 && !/[\\:*?"<>|\u0000-\u001f]/.test(name) && !name.split('/').some(x => !x || x === '.' || x === '..'), 'A file in a ZIP cannot be named "' + name.slice(0, 60) + '".');
    need(!seen.has(name.toLowerCase()), 'Two files in the ZIP have the name "' + name + '".'); seen.add(name.toLowerCase());
    const n = utf8(name), sum = crc32(bytes), local = new Uint8Array(30 + n.length), v = new DataView(local.buffer);
    v.setUint32(0, 0x04034b50, true); v.setUint16(4, 20, true); v.setUint16(6, 0x800, true); v.setUint16(12, 0x21, true); v.setUint32(14, sum, true); v.setUint32(18, bytes.length, true); v.setUint32(22, bytes.length, true); v.setUint16(26, n.length, true); local.set(n, 30);
    const entry = new Uint8Array(46 + n.length), e = new DataView(entry.buffer);
    e.setUint32(0, 0x02014b50, true); e.setUint16(4, 20, true); entry.set(local.subarray(4, 30), 6); e.setUint32(42, at, true); entry.set(n, 46);
    parts.push(local, bytes); list.push(entry); at += local.length + bytes.length; need(at < 0xfffffff0, 'The ZIP would be larger than 4 GB.');
  }
  const size = list.reduce((s, x) => s + x.length, 0), end = new Uint8Array(22), v = new DataView(end.buffer);
  v.setUint32(0, 0x06054b50, true); v.setUint16(8, list.length, true); v.setUint16(10, list.length, true); v.setUint32(12, size, true); v.setUint32(16, at, true);
  return join([...parts, ...list, end]);
}

// ---- GLB ----
const GL_TYPE = { 5120: [Int8Array, 1, 127], 5121: [Uint8Array, 1, 255], 5122: [Int16Array, 2, 32767], 5123: [Uint16Array, 2, 65535], 5125: [Uint32Array, 4, 0], 5126: [Float32Array, 4, 0] }, GL_SIZE = { SCALAR: 1, VEC2: 2, VEC3: 3, VEC4: 4, MAT4: 16 };
const WRAPS = { repeat: 10497, clamp: 33071, mirror: 33648 }, READS = ['KHR_lights_punctual', 'KHR_materials_ior', 'KHR_materials_emissive_strength', 'KHR_materials_transmission', 'KHR_mesh_quantization'];
export const GLB_LIMITS = Object.freeze({ bytes: 134217728, json: 16777216, items: 20000, nodes: 2000, depth: 64, vertices: 2000000, indices: 6000000, keys: 2000, textureSide: 8192, pixels: 268435456 });
const quatOf = r => quatXYZ(...r.map(x => x * RAD));
const pictureSize = b => {   // width and height from the first bytes, without unpacking the picture
  if (b.length > 24 && PNG.every((x, i) => b[i] === x)) { const v = new DataView(b.buffer, b.byteOffset); return ['image/png', v.getUint32(16), v.getUint32(20)]; }
  if (b[0] === 255 && b[1] === 216) for (let i = 2; i + 9 < b.length && b[i] === 255;) { const m = b[i + 1]; if (m >= 0xc0 && m <= 0xcf && ![0xc4, 0xc8, 0xcc].includes(m)) return ['image/jpeg', b[i + 7] << 8 | b[i + 8], b[i + 5] << 8 | b[i + 6]]; i += 2 + (b[i + 2] << 8 | b[i + 3]); }
  return null;
};

/** The scene at t seconds as one GLB file: {bytes, notes}. animation: also the moving parts, as glTF node animation. notes has a sentence for everything that GLB cannot hold or that is not carried over. */
export function exportGLB(scene, t = 0, { animation = false } = {}) {
  const now = sceneAt(scene, t), built = buildMeshes(scene, t), notes = new Set(), note = s => notes.add(s), parts = []; let size = 0;
  const g = { asset: { version: '2.0', generator: 'DENBOX AI' }, scene: 0, scenes: [{ name: now.name, nodes: [] }], nodes: [], meshes: [], materials: [], accessors: [], bufferViews: [] }, uses = new Set();
  const view = (bytes, target) => { const at = size; parts.push(bytes); size += bytes.length; const pad = -size & 3; if (pad) { parts.push(new Uint8Array(pad)); size += pad; } g.bufferViews.push({ buffer: 0, byteOffset: at, byteLength: bytes.length, ...target && { target } }); return g.bufferViews.length - 1; };
  const accessor = (list, type, target, range = false) => { const n = GL_SIZE[type], a = { bufferView: view(bytesOf(list), target), componentType: list instanceof Float32Array ? 5126 : list instanceof Uint8Array ? 5121 : 5125, count: list.length / n, type, ...list instanceof Uint8Array && { normalized: true } }; if (range) { a.min = Array(n).fill(Infinity); a.max = Array(n).fill(-Infinity); for (let i = 0; i < list.length; i++) { const k = i % n; if (list[i] < a.min[k]) a.min[k] = list[i]; if (list[i] > a.max[k]) a.max[k] = list[i]; } } g.accessors.push(a); return g.accessors.length - 1; };
  // Pictures, each once for every way it is laid out
  const images = new Map(), textures = new Map(), texture = m => {
    const a = now.assets[m.map], b = fromBase64(a.bytes); if (!['image/png', 'image/jpeg'].includes(a.type)) { note('The picture "' + m.map + '" is ' + a.type + '; GLB holds only PNG and JPEG, so it is left out.'); return null; }
    if (!images.has(m.map)) { (g.images ||= []).push({ name: m.map, mimeType: a.type, bufferView: view(b) }); images.set(m.map, g.images.length - 1); }
    const key = m.map + ' ' + m.wrap + ' ' + m.filter; if (!textures.has(key)) { (g.samplers ||= []).push({ wrapS: WRAPS[m.wrap], wrapT: WRAPS[m.wrap], magFilter: m.filter === 'nearest' ? 9728 : 9729, minFilter: { mip: 9987, linear: 9729, nearest: 9728 }[m.filter] }); (g.textures ||= []).push({ sampler: g.samplers.length - 1, source: images.get(m.map) }); textures.set(key, g.textures.length - 1); } const out = { index: textures.get(key) };
    // The extension counts from the top left corner, with v downwards and the size as how often the picture fits
    if (m.place) { const p = m.place, [, , c, d, e, f] = placeMatrix(p); uses.add('KHR_texture_transform'); out.extensions = { KHR_texture_transform: { offset: [c + e, 1 - d - f], rotation: -p.turn * RAD, scale: [1 / p.sx, 1 / p.sy] } }; } return out;
  };
  const mats = new Map(), material = id => {
    if (id == null) return undefined; if (mats.has(id)) return mats.get(id); const m = now.materials[id], base = m.color.map(srgbToLinear), tex = m.map ? texture(m) : null, out = { name: m.name, pbrMetallicRoughness: { baseColorFactor: [...base, m.alpha], metallicFactor: m.metal, roughnessFactor: m.rough, ...tex && { baseColorTexture: tex } }, doubleSided: m.double, alphaMode: 'OPAQUE', extras: { denbox: id } };
    let clear = m.alpha < 1; if (m.map && now.assets[m.map].type === 'image/png') { try { const p = decodePNG(fromBase64(now.assets[m.map].bytes)), full = p.depth === 16 ? 65535 : 255; for (let i = 3; !clear && i < p.data.length; i += 4) clear = p.data[i] < full; } catch { note('The picture "' + m.map + '" could not be checked for transparency.'); } } if (clear) out.alphaMode = 'BLEND';
    const ext = {}; if (Math.abs(m.ior - 1.5) > 1e-9) { ext.KHR_materials_ior = { ior: m.ior }; uses.add('KHR_materials_ior'); }
    if (m.emit > 0) { const top = Math.max(...base), k = m.emit * top; out.emissiveFactor = top ? base.map(x => x / top * Math.min(1, k)) : [0, 0, 0]; if (k > 1) { ext.KHR_materials_emissive_strength = { emissiveStrength: k }; uses.add('KHR_materials_emissive_strength'); } }
    if (m.alpha < 1 && m.ior > 1) note('"' + m.name + '" is see-through in the GLB. How it bends light depends on the program that opens it.');
    if (m.brush > 0) note('"' + m.name + '" is brushed here; the GLB shows it evenly polished.'); if (m.through > 0) note('"' + m.name + '" lets light through here; in the GLB it does not.');
    if (Object.keys(ext).length) out.extensions = ext; g.materials.push(out); mats.set(id, g.materials.length - 1); return mats.get(id);
  };
  const shapes = new Map(), item = new Map(built.items.map(x => [x.id, x])), shape = x => {
    if (x.points) {
      const p = x.points, attributes = { POSITION: accessor(p.pos, 'VEC3', 34962, true) }; note('"' + x.name + '" is a cloud of points; its point size and level of detail are not in the GLB.');
      if (p.col) { const lin = new Float32Array(p.col.length); for (let i = 0; i < lin.length; i++) lin[i] = srgbToLinear(p.col[i] / 255); attributes.COLOR_0 = accessor(lin, 'VEC3', 34962); } return [{ attributes, mode: 0, material: material(x.mat) }];
    }
    let a = shapes.get(x.mesh); if (!a) { const uv = Float32Array.from(x.mesh.uv, (v, i) => i % 2 ? 1 - v : v); a = { POSITION: accessor(x.mesh.pos, 'VEC3', 34962, true), NORMAL: accessor(unit(x.mesh.nor), 'VEC3', 34962), TEXCOORD_0: accessor(uv, 'VEC2', 34962) }; shapes.set(x.mesh, a); }
    return x.mesh.groups.filter(q => q.count).map(q => ({ attributes: a, indices: accessor(x.mesh.idx.slice(q.start, q.start + q.count), 'SCALAR', 34963), material: material(x.mats.length > 1 ? q.mat : x.mat), mode: 4 }));
  };
  // Nodes in the same tree as the scene. A cut keeps its result, not its two shapes.
  const place = new Map(), kids = new Map(), hidden = [], ids = Object.keys(now.objects); for (const id of ids) { const p = now.objects[id].parent; if (!kids.has(p)) kids.set(p, []); kids.get(p).push(id); }
  const local = o => { const n = {}, tf = o.transform; if (tf.t.some(x => x)) n.translation = [...tf.t]; if (tf.r.some(x => x)) n.rotation = quatOf(tf.r); if (tf.s.some(x => x !== 1)) n.scale = [...tf.s]; return n; };
  const walk = (list, into) => { for (const id of list) {
    const o = now.objects[id]; if (!o.visible) { hidden.push(o.name); continue; } const n = { name: o.name, ...local(o), extras: { denbox: id } }, at = g.nodes.push(n) - 1; into.push(at); place.set(id, at);
    if (item.has(id)) { const primitives = shape(item.get(id)); if (primitives.length) { g.meshes.push({ name: o.name, primitives }); n.mesh = g.meshes.length - 1; } }
    if (o.kind === 'csg') { note('"' + o.name + '" is in the GLB as its finished shape; the two shapes it was made from are not.'); continue; }
    if (o.kind === 'curve' || o.kind === 'patch') note('Curves and curved sheets are in the GLB as triangles; their handles are not.'); const below = []; walk(kids.get(id) || [], below); if (below.length) n.children = below;
  } };
  walk(kids.get(null) || [], g.scenes[0].nodes);
  for (const x of hidden) note('"' + x + '" is hidden and is left out.'); for (const e of built.errors) note(e.why + ' It is left out.');
  const attach = (n, parent) => { const at = g.nodes.push(n) - 1; if (parent == null) g.scenes[0].nodes.push(at); else (g.nodes[parent].children ||= []).push(at); return at; }, turnTo = (from, to) => { const a = norm(from), b = norm(to), d = dot(a, b); if (d < -.999999) return quatAxis(norm(Math.abs(a[0]) < .9 ? cross(a, [1, 0, 0]) : cross(a, [0, 1, 0])), Math.PI); return quatNorm([...cross(a, b), 1 + d]); };
  for (const [id, l] of Object.entries(now.lights)) {
    if (!l.visible || l.parent && !place.has(l.parent)) { note('The light "' + l.name + '" is off or hidden and is left out.'); continue; } const list = ((g.extensions ||= { KHR_lights_punctual: { lights: [] } }).KHR_lights_punctual.lights), half = l.angle * RAD / 2; uses.add('KHR_lights_punctual');
    list.push({ name: l.name, type: l.type === 'sun' ? 'directional' : l.type, color: l.color.map(srgbToLinear), intensity: l.intensity, ...l.type === 'spot' && { spot: { innerConeAngle: half * .65, outerConeAngle: Math.min(half, Math.PI / 2) } } });
    attach({ name: l.name, ...l.pos.some(x => x) && { translation: [...l.pos] }, rotation: turnTo([0, 0, -1], l.dir), extensions: { KHR_lights_punctual: { light: list.length - 1 } }, extras: { denbox: id } }, l.parent ? place.get(l.parent) : null); if (l.size || l.glow) note('The size, glow and shadow settings of lights are not in the GLB; shadows can look sharper elsewhere.');
  }
  const c = now.camera, back = norm(sub(c.eye, c.target)), right = norm(cross(c.up, back)); if (len(right) > 0) { const up = cross(back, right), d = decompose([...right, 0, ...up, 0, ...back, 0, ...c.eye, 1]); g.cameras = [{ type: 'perspective', name: 'Camera', perspective: { yfov: c.fov * RAD, znear: .001 } }]; attach({ name: 'Camera', camera: 0, translation: d.t, rotation: quatOf(d.r) }, null); }
  if (animation) moving(); else if (scene.anim.tracks.length) note('The GLB shows the scene at ' + t + ' s; its animation is not included.');
  function moving() {
    const channels = [], samplers = [], groups = new Map(), left = new Set();
    for (const k of scene.anim.tracks) { const m = /^transform\.([trs])(\.\d)?$/.exec(k.path); if (!m) { left.add(k); continue; } if (!place.has(k.id)) { note('The movement of "' + scene.objects[k.id].name + '" is not in the GLB, because it is hidden or part of a cut.'); continue; } const key = k.id + ' ' + m[1]; if (!groups.has(key)) groups.set(key, []); groups.get(key).push(k); }
    for (const k of left) note('The change over time of ' + field(scene, k.id, k.path).label + ' cannot be in the GLB; it has the value at ' + t + ' s.');
    for (const [key, tracks] of groups) {
      const [id, what] = key.split(' '), value = time => sceneAt(scene, time).objects[id].transform[what]; let times = [...new Set(tracks.flatMap(k => k.keys.map(x => x.t)))].sort((a, b) => a - b), eases = new Set(tracks.flatMap(k => k.keys.slice(0, -1).map(x => x.ease))), step = eases.size === 1 && eases.has('step');
      // Quaternions turn evenly only about one axis and less than half a turn at a time; everything else is written frame by frame.
      let exact = step || [...eases].every(e => e === 'linear'); if (what === 'r' && !step) { const v = times.map(value), moves = [0, 1, 2].filter(i => v.some(x => x[i] !== v[0][i])); if (moves.length > 1) exact = false; else if (exact && moves.length) { const i = moves[0], more = []; times.forEach((a, n) => { more.push(a); if (n + 1 < times.length) { const parts = Math.ceil(Math.abs(v[n + 1][i] - v[n][i]) / 120); for (let p = 1; p < parts; p++) more.push(a + (times[n + 1] - a) * p / parts); } }); times = more; } }
      // Times are stored as Float32 and have to rise: the real keys come first, frames fill what is left of the keys that a scene can hold.
      const real = times.filter((x, i) => !i || Math.fround(x) > Math.fround(times[i - 1])), room = GLB_LIMITS.keys - real.length; times = real;
      if (!exact) {
        const from = real[0], to = real.at(-1), want = Math.ceil((to - from) * scene.anim.fps - 1e-6), n = Math.max(1, Math.min(want, Math.max(0, room))), frames = Array.from({ length: room > 0 ? n + 1 : 0 }, (_, i) => from + (to - from) * i / n), all = [...real]; let k = 0;
        for (const x of frames) { while (k + 1 < real.length && real[k + 1] <= x) k++; const near = y => Math.abs(y - x) < 1e-5 || Math.fround(y) === Math.fround(x); if (!near(real[k]) && !(k + 1 < real.length && near(real[k + 1])) && x > from && x < to) all.push(x); } times = all.sort((a, b) => a - b).filter((x, i, l) => !i || Math.fround(x) > Math.fround(l[i - 1]));
        note('The movement of "' + scene.objects[id].name + '" is written frame by frame, ' + (n < want ? 'about ' + Math.max(.1, Math.round(n / (to - from) * 10) / 10) : scene.anim.fps) + ' a second' + (n < want ? ' (it is long, so that is coarser than the ' + scene.anim.fps + ' of the scene)' : '') + ', because its easing or its turning about several axes has no exact form in a GLB.');
      }
      let last = null; const out = times.flatMap(x => { let v = value(x); if (what === 'r') { v = quatOf(v); if (last && dot4(last, v) < 0) v = v.map(y => -y); last = v; } return v; });
      samplers.push({ input: accessor(Float32Array.from(times), 'SCALAR', 0, true), output: accessor(Float32Array.from(out), what === 'r' ? 'VEC4' : 'VEC3'), interpolation: step ? 'STEP' : 'LINEAR' }); channels.push({ sampler: samplers.length - 1, target: { node: place.get(id), path: { t: 'translation', r: 'rotation', s: 'scale' }[what] } });
    }
    if (channels.length) g.animations = [{ name: 'Animation', channels, samplers }];
  }
  if (JSON.stringify(Object.entries(now.look || LOOK).sort()) !== JSON.stringify(Object.entries(LOOK).sort())) note('The look of the scene (surroundings, exposure, glow, focus, backdrop) is not in the GLB.');
  if (Object.values(now.objects).some(o => o.label)) note('Names are in the GLB, but not that some are shown in the picture.');
  if (now.links.length) note('Links to artifacts are not in the GLB.');
  if (uses.size) g.extensionsUsed = [...uses].sort(); for (const k of ['meshes', 'materials', 'accessors', 'bufferViews', 'nodes']) if (!g[k].length) delete g[k]; if (!g.scenes[0].nodes.length) delete g.scenes[0].nodes; if (size) g.buffers = [{ byteLength: size }];
  const json = utf8(JSON.stringify(g)), jn = json.length + 3 & ~3, total = 20 + jn + (size ? 8 + size : 0), head = new Uint8Array(20 + jn).fill(32), v = new DataView(head.buffer); need(total < 4294967295, 'The GLB would be larger than 4 GB.');
  v.setUint32(0, 0x46546c67, true); v.setUint32(4, 2, true); v.setUint32(8, total, true); v.setUint32(12, jn, true); v.setUint32(16, 0x4e4f534a, true); head.set(json, 20); const bin = new Uint8Array(size ? 8 : 0); if (size) { const w = new DataView(bin.buffer); w.setUint32(0, size, true); w.setUint32(4, 0x4e4942, true); }
  return { bytes: join([head, bin, ...parts]), notes: [...notes] };
}
const dot4 = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2] + a[3] * b[3];
const unit = n => { const out = new Float32Array(n.length); for (let i = 0; i < n.length; i += 3) { const l = Math.hypot(n[i], n[i + 1], n[i + 2]); if (l > 0) { out[i] = n[i] / l; out[i + 1] = n[i + 1] / l; out[i + 2] = n[i + 2] / l; } else out[i + 1] = 1; } return out; };

/** A GLB from anywhere → {scene, notes}: a whole scene of its own; put it into another with the edit {op:'merge', scene}. Every number in the file is checked before it is used, nothing outside the file is opened. */
export function importGLB(input, { name = 'Imported' } = {}) {
  const b = bytesOf(input), v = new DataView(b.buffer, b.byteOffset, b.byteLength), notes = new Set(), note = s => notes.add(s), bad = why => { throw new Error('This GLB cannot be opened: ' + why); }, sure = (ok, why) => { if (!ok) bad(why); };
  sure(b.length <= GLB_LIMITS.bytes, 'it is larger than ' + GLB_LIMITS.bytes / 1048576 + ' MB.'); sure(b.length >= 20 && v.getUint32(0, true) === 0x46546c67, 'it is not a GLB file.'); sure(v.getUint32(4, true) === 2, 'only version 2 is supported.'); sure(v.getUint32(8, true) === b.length, 'its length is wrong.');
  let json = null, bin = null; for (let at = 12, i = 0; at < b.length; i++) { sure(at + 8 <= b.length, 'it ends too early.'); const n = v.getUint32(at, true), type = v.getUint32(at + 4, true); sure(n % 4 === 0 && n <= b.length - at - 8, 'a part reaches outside the file.'); const part = b.subarray(at + 8, at + 8 + n); if (i === 0) { sure(type === 0x4e4f534a, 'its description is missing.'); json = part; } else if (type === 0x4e4942 && i === 1) bin = part; else note('A part of an unknown kind was passed over.'); at += 8 + n; }
  sure(json.length <= GLB_LIMITS.json, 'its description is too large.'); let g; try { g = JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(json)); } catch { bad('its description cannot be read.'); }
  const obj = x => x !== null && typeof x === 'object' && !Array.isArray(x), has = (o, k) => obj(o) && Object.prototype.hasOwnProperty.call(o, k), get = (o, k, d) => has(o, k) ? o[k] : d; sure(obj(g) && obj(g.asset) && /^2\./.test(String(g.asset.version)), 'it is not glTF 2.');
  const lists = {}; for (const k of ['accessors', 'animations', 'buffers', 'bufferViews', 'cameras', 'images', 'materials', 'meshes', 'nodes', 'samplers', 'scenes', 'skins', 'textures']) { const l = get(g, k, []); sure(Array.isArray(l) && l.every(obj), 'its list of ' + k + ' is damaged.'); sure(l.length <= (k === 'nodes' ? GLB_LIMITS.nodes : GLB_LIMITS.items), 'it has too many ' + k + '.'); lists[k] = l; }
  const item = (k, i) => { sure(Number.isInteger(i) && i >= 0 && i < lists[k].length, 'it points to ' + k + ' ' + String(i).slice(0, 20) + ', which does not exist.'); return lists[k][i]; }, whole = (x, what, d) => { if (x === undefined && d !== undefined) return d; sure(Number.isSafeInteger(x) && x >= 0, what + ' is not a usable number.'); return x; };
  const nums = (x, n, what, d, lo = -1e6, hi = 1e6) => { if (x === undefined) return d; sure(Array.isArray(x) && x.length === n && x.every(y => typeof y === 'number' && Number.isFinite(y) && y >= lo && y <= hi), what + ' is not usable.'); return x; }, numb = (x, what, d, lo, hi) => { if (x === undefined) return d; sure(typeof x === 'number' && Number.isFinite(x), what + ' is not a number.'); if (x < lo || x > hi) { note(what + ' was ' + x + ' and is now within ' + lo + ' to ' + hi + '.'); return clamp(x, lo, hi); } return x; };
  const label = (x, d) => { const s = typeof x === 'string' ? x.replace(/[\u0000-\u001f\u007f\u2028-\u202e\u2066-\u2069]/g, ' ').trim().slice(0, 80).replace(/\p{Surrogate}/gu, '').trim() : ''; return s || d; };
  const needs = get(g, 'extensionsRequired', []), used = get(g, 'extensionsUsed', []); sure(Array.isArray(needs) && Array.isArray(used), 'its list of extensions is damaged.'); for (const x of needs) sure(READS.includes(x), 'it needs "' + label(x, '?') + '", which is not supported.'); for (const x of used) if (!READS.includes(x)) note('The extension "' + label(x, '?') + '" is not converted.');
  sure(lists.buffers.length <= 1, 'it has more than one buffer.'); if (lists.buffers.length) { sure(!has(lists.buffers[0], 'uri'), 'it refers to a file outside itself. Export it with everything in one file.'); const n = whole(lists.buffers[0].byteLength, 'The length of its data'); sure(bin && n <= bin.length && bin.length - n < 4, 'its data does not have the stated length.'); bin = bin.subarray(0, n); }
  const region = i => { const w = item('bufferViews', i); sure(w.buffer === 0 && bin, 'a view has no data.'); const at = whole(w.byteOffset, 'An offset', 0), n = whole(w.byteLength, 'A length'), stride = whole(w.byteStride, 'A stride', 0); sure(at + n <= bin.length, 'a view reaches outside the data.'); sure(!stride || stride >= 4 && stride <= 252 && stride % 4 === 0, 'a stride is not allowed.'); return { bytes: bin.subarray(at, at + n), stride }; };
  let budget = 40000000; const cache = new Map();
  // The numbers of an accessor, copied out and checked: inside its view, finite, and not more altogether than a scene may hold.
  const numbers = (i, type, what, { max = GLB_LIMITS.vertices, float = true } = {}) => {
    const key = i + ' ' + float; if (cache.has(key)) { const c = cache.get(key); sure(type.includes(c.type) && c.count <= max, what + ' has the wrong kind of numbers.'); return c; }
    const a = item('accessors', i), n = GL_SIZE[a.type], kind = Object.hasOwn(GL_TYPE, a.componentType) ? GL_TYPE[a.componentType] : null, count = whole(a.count, 'A count'); sure(n && type.includes(a.type) && kind, what + ' has the wrong kind of numbers.'); sure(count > 0 && count <= max, what + ' has too many or no entries (' + count + ').'); sure(!has(a, 'sparse'), 'it uses sparse numbers, which are not supported.'); sure(has(a, 'bufferView'), what + ' has no data.');
    const { bytes, stride } = region(a.bufferView), [Type, size, scale] = kind, step = stride || n * size, at = whole(a.byteOffset, 'An offset', 0); sure(at % size === 0 && step % size === 0 && at + step * (count - 1) + n * size <= bytes.length, what + ' reaches outside its data.'); budget -= count * n; sure(budget >= 0, 'it would unpack to too much data.');
    const out = float ? new Float32Array(count * n) : new Uint32Array(count * n), d = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength), read = { 5120: 'getInt8', 5121: 'getUint8', 5122: 'getInt16', 5123: 'getUint16', 5125: 'getUint32', 5126: 'getFloat32' }[a.componentType]; sure(float || [5121, 5123, 5125].includes(a.componentType), what + ' has the wrong kind of numbers.');
    for (let k = 0; k < count; k++) for (let j = 0; j < n; j++) { let x = d[read](at + k * step + j * size, true); if (float) { if (a.normalized && scale) x = Math.max(-1, x / scale); sure(Number.isFinite(x) && Math.abs(x) <= 1e6, what + ' has something that is not a usable number.'); } out[k * n + j] = x; }
    const c = { data: out, count, n, type: a.type }; cache.set(key, c); return c;
  };
  const edits = [], assets = new Map(), store = (type, bytes) => { const v = makeAsset(type, bytes), k = 'a' + v.sha256.slice(0, 16); if (!assets.has(k)) { assets.set(k, 1); edits.push({ op: 'add', type: 'asset', id: k, value: v }); } return k; };
  sure(lists.materials.length <= LIMITS.materials, 'it has more than ' + LIMITS.materials + ' materials; the limit is that of a scene.');
  const imageKeys = new Map(), checked = new Map(); let pixels = GLB_LIMITS.pixels; const picture = i => {
    if (imageKeys.has(i)) return imageKeys.get(i); const x = item('images', i); sure(!has(x, 'uri'), 'a picture is outside the file. Export it with everything in one file.'); const bytes = region(x.bufferView).bytes, place_ = bytes.byteOffset + ' ' + bytes.length; if (checked.has(place_)) { imageKeys.set(i, checked.get(place_)); return checked.get(place_); } const seen = pictureSize(bytes); let key = null;
    if (!seen) note('The picture "' + label(x.name, i + 1) + '" is neither PNG nor JPEG and is left out.'); else { sure(seen[1] > 0 && seen[2] > 0 && seen[1] <= GLB_LIMITS.textureSide && seen[2] <= GLB_LIMITS.textureSide, 'a picture is larger than ' + GLB_LIMITS.textureSide + ' pixels.'); if (seen[0] === 'image/png') { pixels -= seen[1] * seen[2]; sure(pixels >= 0, 'its pictures are too large together.'); try { decodePNG(bytes); } catch (e) { bad('a picture is damaged. ' + e.message); } } key = store(seen[0], bytes.slice()); } checked.set(place_, key); imageKeys.set(i, key); return key;
  };
  let next = 1; const materials = lists.materials.map((m, i) => {
    const title = label(m.name, 'Material ' + (i + 1)), q = get(m, 'pbrMetallicRoughness', {}), x = get(m, 'extensions', {}), c = nums(q.baseColorFactor, 4, 'A colour', [1, 1, 1, 1], 0, 1), id = 'm' + next++, value = { name: title, color: c.slice(0, 3).map(y => clamp(linearToSrgb(y))), alpha: 1, metal: numb(q.metallicFactor, '"' + title + '" metal', 1, 0, 1), rough: numb(q.roughnessFactor, '"' + title + '" roughness', 1, 0, 1), ior: numb(get(x.KHR_materials_ior, 'ior'), '"' + title + '" ior', 1.5, 1, 3), double: m.doubleSided === true };
    const mode = get(m, 'alphaMode', 'OPAQUE'); if (mode === 'BLEND') value.alpha = c[3]; else if (mode === 'MASK') { note('"' + title + '" cuts its picture out at an edge; here it is blended.'); value.alpha = c[3]; } else if (c[3] < 1) note('"' + title + '" has an opacity that its file does not use; it stays opaque.');
    const e = nums(m.emissiveFactor, 3, 'A glow', [0, 0, 0], 0, 1), k = numb(get(x.KHR_materials_emissive_strength, 'emissiveStrength'), '"' + title + '" glow', 1, 0, 1000); if (Math.max(...e) > 0) { const base = c.slice(0, 3), top = base.indexOf(Math.max(...base)); value.emit = base[top] > 0 ? Math.min(100, Math.max(...e) * k / base[top]) : 0; if (!base[top] || base.some((y, j) => Math.abs(e[j] * k - y * value.emit) > .02 * Math.max(1, value.emit))) note('"' + title + '" glows in another colour than its own; here a surface glows in its own colour.'); }
    const trans = numb(get(x.KHR_materials_transmission, 'transmissionFactor'), '"' + title + '" transmission', 0, 0, 1); if (trans > 0) { value.alpha = Math.min(value.alpha, Math.max(.05, 1 - trans * .8)); note('"' + title + '" lets light through; here that is shown as opacity ' + Math.round(value.alpha * 100) / 100 + '.'); }
    const t = q.baseColorTexture; if (obj(t)) { const tx = item('textures', t.index); if (whole(t.texCoord, 'A picture place', 0)) note('"' + title + '" uses a second set of picture places, which is not converted.'); if (has(t.extensions, 'KHR_texture_transform')) {
        const w = get(t.extensions, 'KHR_texture_transform', {}); sure(obj(w), 'the place of a picture is damaged.'); const o = nums(w.offset, 2, 'The place of a picture', [0, 0]), k = nums(w.scale, 2, 'The size of a picture', [1, 1]), turn = numb(w.rotation, '"' + title + '" picture turn', 0, -60, 60), fine = z => Math.round(z * 1e6) / 1e6; if (w.texCoord) note('"' + title + '" uses a second set of picture places, which is not converted.');
        const size = k.map(z => 1 / z), c = Math.cos(turn), s = Math.sin(turn), a = o[0] - .5, b = .5 - o[1], place = { x: fine(-.5 - size[0] * (c * a + s * b)), y: fine(.5 - size[1] * (-s * a + c * b)), sx: fine(size[0]), sy: fine(size[1]), turn: fine(-turn / RAD) };
        if (size.every(z => Math.abs(z) >= .01 && Math.abs(z) <= 100) && Math.abs(place.x) <= 100 && Math.abs(place.y) <= 100) { value.place = place; note('The picture of "' + title + '" is moved, sized or turned in the file; it is placed the same way here.'); } else note('The picture of "' + title + '" was moved, sized or turned too far; that is not converted.'); } if (tx.source === undefined) note('The picture of "' + title + '" has a format that is not converted.'); else value.map = picture(tx.source); if (tx.sampler !== undefined) { const s = item('samplers', tx.sampler); value.wrap = Object.keys(WRAPS).find(w => WRAPS[w] === get(s, 'wrapS', 10497)) || 'repeat'; if (get(s, 'wrapS', 10497) !== get(s, 'wrapT', 10497)) note('The picture of "' + title + '" repeats differently in its two directions; here both do as the first.'); value.filter = s.magFilter === 9728 ? 'nearest' : s.minFilter === 9729 ? 'linear' : 'mip'; } }
    for (const [has_, what] of [[q.metallicRoughnessTexture, 'metal and roughness picture'], [m.normalTexture, 'normal picture'], [m.occlusionTexture, 'shading picture'], [m.emissiveTexture, 'glow picture']]) if (has_ !== undefined) note('The ' + what + ' of "' + title + '" is not converted.'); for (const y of Object.keys(x)) if (!READS.includes(y)) note('"' + title + '": the extension "' + label(y, '?') + '" is not converted.');
    edits.push({ op: 'add', type: 'material', id, value }); return id;
  });
  // One mesh from the triangles of several materials on the same corners. Corners that none of them uses are left out.
  const gathered = ({ pos, nor, uv, runs }) => {
    const idx = new Uint32Array(runs.reduce((n, [ix]) => n + ix.length, 0)), groups = [], n = pos.length / 3, to = new Uint32Array(n).fill(0xffffffff); let at = 0, used = 0;
    for (const [ix, mat] of runs) { groups.push({ start: at, count: ix.length, mat }); idx.set(ix, at); at += ix.length; } for (const i of idx) if (to[i] === 0xffffffff) to[i] = used++;
    if (used < n) { const pick = (l, k) => { const o = new Float32Array(used * k); for (let i = 0; i < n; i++) if (to[i] !== 0xffffffff) for (let j = 0; j < k; j++) o[to[i] * k + j] = l[i * k + j]; return o; }; pos = pick(pos, 3); uv = pick(uv, 2); nor = nor && pick(nor, 3); for (let i = 0; i < idx.length; i++) idx[i] = to[idx[i]]; }
    return nor ? { pos, nor, uv, idx, groups } : normals({ pos, nor: new Float32Array(pos.length), uv, idx, groups }, .5);
  };
  let vertices = 0, indices = 0; const cloudKeys = new Map(), made = new Map(), meshOf = i => {
    if (made.has(i)) return made.get(i); const m = item('meshes', i), title = label(m.name, 'Mesh ' + (i + 1)), solid = [], clouds = [], mats = [], shared = new Map(); sure(Array.isArray(m.primitives) && m.primitives.length && m.primitives.length <= 256 && m.primitives.every(obj), 'a mesh has no usable parts.'); if (has(m, 'weights')) note('"' + title + '" changes its shape (morph targets); only its first shape is converted.');
    for (const p of m.primitives) {
      const at = get(p, 'attributes', {}), mode = whole(p.mode, 'A drawing mode', 4), mat = p.material === undefined ? null : (item('materials', p.material), materials[p.material]); sure(obj(at) && has(at, 'POSITION'), 'a part of "' + title + '" has no places.'); sure(mode <= 6, 'a drawing mode is unknown.');
      for (const x of Object.keys(at)) if (!['POSITION', 'NORMAL', 'TEXCOORD_0', 'TANGENT'].includes(x) && !(x === 'COLOR_0' && mode === 0)) note('"' + title + '": ' + (/^COLOR/.test(x) ? 'colours on corners' : /^(JOINTS|WEIGHTS)/.test(x) ? 'bones' : '"' + label(x, '?') + '"') + ' are not converted.'); if (has(p, 'targets')) note('"' + title + '" changes its shape (morph targets); only its first shape is converted.'); if (has(p.extensions, 'KHR_draco_mesh_compression')) bad('it is compressed with Draco, which is not supported.');
      const pos = numbers(at.POSITION, ['VEC3'], 'The places of "' + title + '"'), n = pos.count; if (mode >= 1 && mode <= 3) { note('"' + title + '" has lines, which are not converted.'); continue; }
      if (mode === 0) {
        const same = [at.POSITION, at.COLOR_0, p.indices].join(' '); if (cloudKeys.has(same)) { clouds.push({ asset: cloudKeys.get(same), mat }); continue; }
        let col = null; if (has(at, 'COLOR_0')) { const c = numbers(at.COLOR_0, ['VEC3', 'VEC4'], 'The colours of "' + title + '"'); sure(c.count === n, 'a part has not one colour for each point.'); col = new Uint8Array(n * 3); for (let k = 0; k < n; k++) for (let j = 0; j < 3; j++) col[k * 3 + j] = Math.round(clamp(linearToSrgb(clamp(c.data[k * c.n + j]))) * 255); if (c.n === 4) note('The points of "' + title + '" lose their opacity.'); } let where = pos.data; if (has(p, 'indices')) { const ix = numbers(p.indices, ['SCALAR'], 'The order of points', { max: GLB_LIMITS.vertices, float: false }).data; vertices += ix.length; sure(vertices <= GLB_LIMITS.vertices, 'it has too many points.'); const w = new Float32Array(ix.length * 3), c = col && new Uint8Array(ix.length * 3); for (let k = 0; k < ix.length; k++) { sure(ix[k] < n, 'it uses a point that does not exist.'); for (let j = 0; j < 3; j++) { w[k * 3 + j] = where[ix[k] * 3 + j]; if (c) c[k * 3 + j] = col[ix[k] * 3 + j]; } } where = w; col = c; } else { vertices += n; sure(vertices <= GLB_LIMITS.vertices, 'it has too many points.'); }
        const key = store('model/x-denbox-points', packPoints({ pos: where, col })); cloudKeys.set(same, key); clouds.push({ asset: key, mat }); continue;
      }
      let ix; if (has(p, 'indices')) ix = numbers(p.indices, ['SCALAR'], 'The triangles of "' + title + '"', { max: GLB_LIMITS.indices, float: false }).data; else { sure(n <= GLB_LIMITS.indices, 'it has too many triangles.'); ix = Uint32Array.from({ length: n }, (_, k) => k); } for (let k = 0; k < ix.length; k++) sure(ix[k] < n, 'a triangle uses corner ' + ix[k] + ', which does not exist.');
      if (mode === 4) { sure(ix.length % 3 === 0, 'corners of triangles are missing.'); ix = ix.slice(); } else { const o = []; for (let k = 2; k < ix.length; k++) { const q = mode === 6 ? [ix[0], ix[k - 1], ix[k]] : k % 2 ? [ix[k - 1], ix[k - 2], ix[k]] : [ix[k - 2], ix[k - 1], ix[k]]; if (q[0] !== q[1] && q[1] !== q[2] && q[0] !== q[2]) o.push(...q); } ix = Uint32Array.from(o); }
      // Parts that use the same corners (one shape in several materials) stay one shape, so its corners are kept once
      let slot = mats.indexOf(mat); if (slot < 0) slot = mats.push(mat) - 1; const same_ = [at.POSITION, at.NORMAL, at.TEXCOORD_0].join(' '), had = shared.get(same_);
      vertices += had ? 0 : n; indices += ix.length; sure(vertices <= GLB_LIMITS.vertices && indices <= GLB_LIMITS.indices, 'it has too many triangles.'); if (!ix.length) continue; if (had) { had.runs.push([ix, slot]); continue; } const part = { pos: pos.data.slice(), nor: null, uv: new Float32Array(n * 2), runs: [[ix, slot]] };
      if (has(at, 'TEXCOORD_0')) { const t = numbers(at.TEXCOORD_0, ['VEC2'], 'The picture places of "' + title + '"'); sure(t.count === n, 'a part has not one picture place for each corner.'); for (let k = 0; k < n; k++) { part.uv[k * 2] = t.data[k * 2]; part.uv[k * 2 + 1] = 1 - t.data[k * 2 + 1]; } }
      if (has(at, 'NORMAL')) { const t = numbers(at.NORMAL, ['VEC3'], 'The normals of "' + title + '"'); sure(t.count === n, 'a part has not one normal for each corner.'); part.nor = unit(t.data); } else note('"' + title + '" came without normals; its faces are flat.'); shared.set(same_, part);
    }
    for (const p of shared.values()) solid.push(gathered(p));
    const out = { title, clouds, mesh: solid.length ? store('model/x-denbox-mesh', packMesh(solid.length > 1 ? merge(solid) : solid[0])) : null, mats }; made.set(i, out); return out;
  };
  // Only what the shown scene reaches. A node has one parent and no circle.
  const roots = lists.scenes.length ? get(item('scenes', get(g, 'scene', 0)), 'nodes', []) : lists.nodes.map((_, i) => i).filter(i => !lists.nodes.some(n => Array.isArray(n.children) && n.children.includes(i))); sure(Array.isArray(roots), 'its scene is damaged.'); if (lists.scenes.length > 1) note('The file has ' + lists.scenes.length + ' scenes; only the one it shows first is converted.');
  const lamps = get(get(g, 'extensions', {}).KHR_lights_punctual, 'lights', []); sure(Array.isArray(lamps) && lamps.every(obj) && lamps.length <= GLB_LIMITS.items, 'its lights are damaged.');
  const nodeOf = new Map(), seen = new Set(), stack = roots.map(i => [i, null, 1]).reverse(), extra = [], lampOf = new Map(); let camera = null, lights = 0;
  while (stack.length) {
    const [i, parent, deep] = stack.pop(), n = item('nodes', i); sure(!seen.has(i), 'a node is inside itself or in two places.'); sure(deep <= GLB_LIMITS.depth - 2, 'its groups are too deep.'); seen.add(i); const id = 'o' + next++, title = label(n.name, 'Part ' + (i + 1)); let tf;
    if (has(n, 'matrix')) { const d = decomposed(nums(n.matrix, 16, 'A matrix'), title); tf = { t: d.t, r: d.r, s: d.s }; if (d.sheared) note('"' + title + '" is slanted by its matrix; that is not converted.'); } else { const q = nums(n.rotation, 4, 'A rotation', [0, 0, 0, 1], -1.001, 1.001); sure(Math.hypot(...q) > .5, 'a rotation is not usable.'); tf = { t: nums(n.translation, 3, 'A place', [0, 0, 0], -1000, 1000), r: angles(q), s: nums(n.scale, 3, 'A size', [1, 1, 1], -1000, 1000).map(x => { if (Math.abs(x) >= 1e-4) return x; note('"' + title + '" was flat or had no size; it is as small as possible.'); return x < 0 ? -1e-4 : 1e-4; }) }; }
    const m = n.mesh === undefined ? null : meshOf(n.mesh), one = m && m.mesh && !m.clouds.length, base = { name: title, parent, transform: tf }; nodeOf.set(i, { id, title, tf });
    edits.push({ op: 'add', type: 'object', id, value: one ? { ...base, kind: 'mesh', source: { shape: 'asset', asset: m.mesh, mats: m.mats } } : { ...base, kind: 'group' } });
    if (m && !one) { if (m.mesh) extra.push({ name: m.title, parent: id, kind: 'mesh', source: { shape: 'asset', asset: m.mesh, mats: m.mats } }); for (const c of m.clouds) extra.push({ name: m.title, parent: id, kind: 'points', mat: c.mat, source: { asset: c.asset } }); }
    if (n.skin !== undefined) note('"' + title + '" is moved by bones, which are not converted.');
    if (n.camera !== undefined) { const c = item('cameras', n.camera); if (camera) note('The camera "' + title + '" is not converted; a scene has one.'); else if (c.type !== 'perspective') note('The camera "' + title + '" has no perspective and is not converted.'); else camera = { i, id, fov: numb(get(get(c, 'perspective', {}), 'yfov'), 'The camera angle', .7, .09, 2.09) / RAD }; }
    const li = get(get(n, 'extensions', {}).KHR_lights_punctual, 'light'); if (li !== undefined) { sure(Number.isInteger(li) && li >= 0 && li < lamps.length, 'it points to a light that does not exist.'); if (++lights > 32) note('The light "' + title + '" is left out; a scene has up to 32.'); else { const l = lamps[li], type = { directional: 'sun', point: 'point', spot: 'spot' }[l.type]; sure(type, 'a light has an unknown kind.'); extra.push({ light: { name: title, type, parent: id, pos: [0, 0, 0], dir: [0, 0, -1], color: nums(l.color, 3, 'The colour of a light', [1, 1, 1], 0, 1).map(x => clamp(linearToSrgb(x))), intensity: numb(l.intensity, 'The strength of "' + title + '"', 1, 0, 100000), angle: type === 'spot' ? clamp(numb(get(get(l, 'spot', {}), 'outerConeAngle'), 'A cone', Math.PI / 4, 0, Math.PI / 2) / RAD * 2, 3, 170) : 90 } }); if (has(l, 'range')) note('The range of "' + title + '" is not converted; its light fades with distance.'); } }
    const c = get(n, 'children', []); sure(Array.isArray(c) && c.length <= GLB_LIMITS.nodes, 'a list of children is damaged.'); sure(stack.length + seen.size + c.length <= GLB_LIMITS.nodes + 1, 'a node is inside itself or in two places.'); for (const k of [...c].reverse()) stack.push([k, id, deep + 1]);
  }
  for (const { light, ...value } of extra) edits.push(light ? { op: 'add', type: 'light', id: 'l' + next++, value: light } : { op: 'add', type: 'object', id: 'o' + next++, value }); if (lists.nodes.length > seen.size) note('Some parts of the file are not in its scene and are left out.');
  // Animation: the first one, as keys. Turning is kept key by key when it is about one of our axes, otherwise frame by frame.
  if (lists.animations.length) {
    const a = lists.animations[0]; if (lists.animations.length > 1) note('The file has ' + lists.animations.length + ' animations; only the first, "' + label(a.name, 'without a name') + '", is converted.'); sure(Array.isArray(a.channels) && Array.isArray(a.samplers) && a.channels.every(obj) && a.samplers.every(obj) && a.channels.length <= GLB_LIMITS.items, 'its animation is damaged.'); const tracks = []; let end = 0; const taken = new Set();
    for (const c of a.channels) {
      const target = get(c, 'target', {}), path = target.path; sure(Number.isInteger(c.sampler) && c.sampler >= 0 && c.sampler < a.samplers.length, 'its animation is damaged.'); const s = a.samplers[c.sampler]; if (path === 'weights') { note('A change of shape over time is not converted.'); continue; } sure(['translation', 'rotation', 'scale'].includes(path), 'its animation moves something unknown.'); if (target.node === undefined) continue; item('nodes', target.node); const node = nodeOf.get(target.node); if (!node) continue; const key = target.node + path; sure(!taken.has(key), 'its animation moves one thing twice.'); taken.add(key); sure(!has(lists.nodes[target.node], 'matrix'), 'its animation moves a part that has a matrix.');
      const mode = get(s, 'interpolation', 'LINEAR'), n = path === 'rotation' ? 4 : 3; sure(['LINEAR', 'STEP', 'CUBICSPLINE'].includes(mode), 'its animation has an unknown kind of movement.'); const time = numbers(s.input, ['SCALAR'], 'The times of its animation'), val = numbers(s.output, [n === 4 ? 'VEC4' : 'VEC3'], 'The movement'); sure(val.count === time.count * (mode === 'CUBICSPLINE' ? 3 : 1), 'its animation has not one value for each time.'); const T0 = [...time.data].map(x => Math.round(x * 1e6) / 1e6); T0.forEach((x, i) => sure(x >= 0 && x <= 3600 && (!i || x > T0[i - 1]), 'the times of its animation are not in order.')); let T = T0;
      const row = k => [...val.data.subarray(k * n, k * n + n)], point = k => { const q = row(mode === 'CUBICSPLINE' ? k * 3 + 1 : k); return n === 4 ? quatNorm(q) : q; }, value = x => { if (x <= T0[0]) return point(0); if (x >= T0.at(-1)) return point(T0.length - 1); let k = 0, end_ = T0.length - 1; while (end_ - k > 1) { const m = k + end_ >> 1; if (T0[m] <= x) k = m; else end_ = m; } const d = T0[k + 1] - T0[k], u = (x - T0[k]) / d; if (mode === 'STEP') return point(k); if (mode === 'LINEAR') return n === 4 ? slerp(point(k), point(k + 1), u) : lerp(point(k), point(k + 1), u); const p = row(k * 3 + 1), o = row(k * 3 + 2), i = row(k * 3 + 3), q = row(k * 3 + 4), y = p.map((_, j) => (2 * u ** 3 - 3 * u * u + 1) * p[j] + d * (u ** 3 - 2 * u * u + u) * o[j] + (3 * u * u - 2 * u ** 3) * q[j] + d * (u ** 3 - u * u) * i[j]); return n === 4 ? quatNorm(y) : y; };
      const bake = why => { const long = T0.at(-1) - T0[0], want = Math.max(0, Math.ceil(long * 30 - 1e-6) - 1), many = Math.min(want, Math.max(0, GLB_LIMITS.keys - T0.length)), more = Array.from({ length: many }, (_, i) => Math.round((T0[0] + long * (i + 1) / (many + 1)) * 1e6) / 1e6); T = [...new Set([...T0, ...more])].sort((p, q) => p - q); note('The movement of "' + node.title + '" is written as keys ' + (many < want ? 'about ' + Math.max(1, Math.round(T.length / long)) : 30) + ' times a second, because ' + why + '.'); }; let out; const unroll = list => list.map((r, i) => i ? list[i] = nearest(r, list[i - 1]) : r);
      if (n === 4) { if (mode === 'CUBICSPLINE') bake('it is a smooth curve'); out = unroll(T.map(x => angles(value(x)))); if (mode === 'LINEAR') { const off = T.slice(1).some((x, i) => { const m = (T[i] + x) / 2, q = quatOf(lerp(out[i], out[i + 1], .5)); return Math.abs(dot4(q, value(m))) < 1 - 1e-7; }); if (off) { bake('it turns about a slanted axis'); out = unroll(T.map(x => angles(value(x)))); } } } else { if (mode === 'CUBICSPLINE') bake('it is a smooth curve'); out = T.map(value); if (path === 'scale') out = out.map(r => r.map(x => Math.abs(x) < 1e-4 ? 1e-4 : x)); }
      sure(T.length <= GLB_LIMITS.keys, 'its animation has too many keys.'); sure(out.every(r => r.every(x => Math.abs(x) <= (n === 4 ? 3600 : 1000))), 'its animation moves something too far.'); end = Math.max(end, T.at(-1)); const base = 'transform.' + { translation: 't', rotation: 'r', scale: 's' }[path], moves = [0, 1, 2].filter(j => out.some(r => Math.abs(r[j] - out[0][j]) > 1e-9)), keys = f => T.map((x, i) => ({ t: x, v: f(out[i]), ease: mode === 'STEP' ? 'step' : 'linear' })); const rest = node.tf[{ translation: 't', rotation: 'r', scale: 's' }[path]];
      if (moves.length === 1 && [0, 1, 2].every(j => j === moves[0] || Math.abs(out[0][j] - rest[j]) < 1e-5)) tracks.push({ id: node.id, path: base + '.' + moves[0], keys: keys(r => r[moves[0]]) }); else tracks.push({ id: node.id, path: base, keys: keys(r => r) });
    }
    if (tracks.length) edits.push({ tracks, length: Math.max(.1, end) });
  }
  const build = edits.filter(e => e.op), move = edits.find(e => e.tracks); let scene = apply(emptyScene(label(name, 'Imported')), build).scene; const raw = { ...scene }; if (move) raw.anim = { ...scene.anim, length: move.length, tracks: move.tracks };
  if (camera) { const m = worldMatrix(scene, camera.id), eye = [m[12], m[13], m[14]], fwd = norm([-m[8], -m[9], -m[10]]); let far = 1; const o = scene.objects; if (Object.keys(o).length > 1) far = Math.max(.05, len(eye) || 1); raw.camera = { eye, target: eye.map((x, i) => x + fwd[i] * far), up: norm([m[4], m[5], m[6]]), fov: camera.fov }; }
  return { scene: validateScene(raw), notes: [...notes] };
  function decomposed(m, title) { try { return decompose(m); } catch { bad('"' + title + '" has a matrix without size.'); } }
}
const angles = q => decompose(quatMatrix(q)).r.map(x => Math.abs(x) < 1e-5 ? 0 : Math.round(x * 1e5) / 1e5);
// The same turn written with the angles closest to the last ones, so that nothing spins the long way round
const nearest = (r, last) => { const near = v => v.map((x, i) => x + 360 * Math.round((last[i] - x) / 360)), a = near(r), b = near([r[0] + 180, 180 - r[1], r[2] + 180]), far = v => v.reduce((s, x, i) => s + Math.abs(x - last[i]), 0); return far(a) <= far(b) + 1e-6 ? a : b; };
