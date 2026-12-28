// What does not have to be drawn: things outside the view and things fully behind others. In doubt a thing is drawn.
// All in the numbers of one picture, so what comes into view shows at once. Boxes are {min, max} in the world.
import { sub, dot, cross, len, norm, apply4, invert, transpose } from './math.mjs';
import { topology, transform, triangle, weld } from './mesh.mjs';

/** The six sides of the view as [a, b, c, d]; inside is where a x + b y + c z + d is not below zero. */
export function frustum(m) { const row = (i) => [m[i], m[4 + i], m[8 + i], m[12 + i]], w = row(3); return [0, 1, 2].flatMap((i) => { const r = row(i); return [w.map((x, k) => x + r[k]), w.map((x, k) => x - r[k])]; }); }
/** False only when the box lies fully on the wrong side of one side of the view. */
export function inFrustum(box, sides) {
  return !sides.some(([a, b, c, d]) => { const x = a > 0 ? box.max[0] : box.min[0], y = b > 0 ? box.max[1] : box.min[1], z = c > 0 ? box.max[2] : box.min[2]; return a * x + b * y + c * z + d < -1e-6 * (Math.abs(a * x) + Math.abs(b * y) + Math.abs(c * z) + Math.abs(d)); });
}

/** Cuts a triangle of clip-space corners [x, y, z, w] with the view. Gives a list of {p, weights}, where weights belong to the three corners; empty when nothing is left. */
export function clipTriangle(a, b, c) {
  let ring = [{ p: a, weights: [1, 0, 0] }, { p: b, weights: [0, 1, 0] }, { p: c, weights: [0, 0, 1] }];
  for (const [k, s] of [[2, 1], [2, -1], [0, 1], [0, -1], [1, 1], [1, -1]]) {
    const out = [], far = (q) => q.p[3] + s * q.p[k];
    ring.forEach((q, i) => { const r = ring[(i + 1) % ring.length], x = far(q), y = far(r); if (x >= 0) out.push(q); if ((x < 0) !== (y < 0)) { const t = x / (x - y), mix = (u, v) => u.map((n, j) => n + (v[j] - n) * t); out.push({ p: mix(q.p, r.p), weights: mix(q.weights, r.weights) }); } });
    ring = out; if (ring.length < 3) return [];
  }
  return ring;
}

/** Bodies that can hide others, from [{mesh, matrix, opaque, double}]. Bulging closed meshes count as a whole; of others the largest flat sides are used. A lone side hides only from the front unless double.
 *  Things that can be seen through must have opaque: false. The answer can be kept until something moves. */
export function occluders(items, { limit = 64 } = {}) {
  const out = [];
  for (const item of items) {
    if (item.opaque === false || !item.mesh.idx.length || item.mesh.idx.length > 60000) continue;
    const m = item.matrix ? transform(item.mesh, item.matrix) : item.mesh, n = m.idx.length / 3, planes = [], size = Math.max(...m.pos.map(Math.abs)), eps = size * 1e-5, tris = [];
    for (let t = 0; t < n; t++) { const c = triangle(m, t), x = cross(sub(c[1], c[0]), sub(c[2], c[0])), a = len(x); if (a > 1e-14) tris.push({ t, c, n: norm(x), area: a / 2 }); }
    for (const { c, n } of tris) { const d = dot(n, c[0]); if (!planes.some((p) => dot(p.n, n) > 1 - 1e-9 && Math.abs(p.d - d) < eps)) planes.push({ n, d }); if (planes.length > 400) break; }
    let bulging = planes.length > 3 && planes.length <= 400 && topology(m).closed;
    for (let i = 0; bulging && i < m.pos.length; i += 3) for (const p of planes) if (p.n[0] * m.pos[i] + p.n[1] * m.pos[i + 1] + p.n[2] * m.pos[i + 2] > p.d + eps) { bulging = false; break; }
    // Drawn a hair smaller than it is, so that rounding never hides too much
    if (bulging) { out.push({ planes: planes.map((p) => ({ n: p.n, d: p.d - eps })), area: tris.reduce((s, t) => s + t.area, 0) / 2 }); continue; }
    out.push(...sheets(m, tris, eps, !!item.double));
  }
  return out.sort((a, b) => b.area - a.area).slice(0, limit);
}
// Flat parts with a bulging outline: neighbours in one plane whose outer edges all turn the same way
function sheets(m, tris, eps, double) {
  const to = weld(m.pos), at = new Map(), key = (a, b) => a * 4294967296 + b, seen = new Set(), out = []; for (const x of tris) { x.v = [0, 1, 2].map((k) => to[m.idx[x.t * 3 + k]]); for (let k = 0; k < 3; k++) at.set(key(x.v[k], x.v[(k + 1) % 3]), x); }
  for (const s of tris) {
    if (seen.has(s)) continue; const part = [s], d = dot(s.n, s.c[0]); seen.add(s);
    for (let i = 0; i < part.length; i++) for (let k = 0; k < 3; k++) { const x = at.get(key(part[i].v[(k + 1) % 3], part[i].v[k])); if (x && !seen.has(x) && dot(x.n, s.n) > 1 - 1e-9 && x.c.every((p) => Math.abs(dot(s.n, p) - d) < eps)) { seen.add(x); part.push(x); } }
    const own = new Set(part), sides = []; for (const x of part) for (let k = 0; k < 3; k++) if (!own.has(at.get(key(x.v[(k + 1) % 3], x.v[k])))) { const a = x.c[k], e = norm(cross(sub(x.c[(k + 1) % 3], a), s.n)), f = dot(e, a); if (!sides.some((p) => dot(p.n, e) > 1 - 1e-9 && Math.abs(p.d - f) < eps)) sides.push({ n: e, d: f }); }
    const area = part.reduce((n, x) => n + x.area, 0); if (sides.length > 64) continue;
    if (part.every((x) => x.c.every((p) => sides.every((q) => dot(q.n, p) <= q.d + eps)))) { // An outline with a hole or a dent is not enclosed by its own edges
      out.push({ sheet: { n: s.n, d }, double, planes: sides.map((q) => ({ n: q.n, d: q.d - eps })), area });
    }
  }
  return out;
}

/** Which boxes have to be drawn. visible: 1 or 0 for each box; outside and hidden count the others. One small depth picture is made, in which a cell counts as covered only when it is covered everywhere. */
export function visible(boxes, hiders, viewProj, { width = 160, height = 90, occlusion = true } = {}) {
  const out = new Uint8Array(boxes.length).fill(1), sides = frustum(viewProj), depth = new Float64Array(width * height).fill(Infinity), inverse = invert(viewProj); let outside = 0, hidden = 0;
  const X = (i) => i / width * 2 - 1, Y = (j) => j / height * 2 - 1;
  if (occlusion && inverse) {
    // Planes move with the turned-around inverse. Then the depth of a plane at a place in the picture is a plain sum.
    const turn = transpose(inverse), flat = ({ n, d }) => apply4(turn, n, -d), front = new Float64Array((width + 1) * (height + 1));
    for (const h of hiders) {
      const list = h.planes.map(flat), face = h.sheet ? flat(h.sheet) : null; if (face && (!(Math.abs(face[2]) > 1e-12) || (face[2] > 0 && !h.double))) continue;
      const near = face ? [face] : list.filter((p) => p[2] < 0), depthAt = (p, x, y) => -(p[0] * x + p[1] * y + p[3]) / p[2]; if (!near.length) continue;
      let any = false;
      for (let j = 0; j <= height; j++) for (let i = 0; i <= width; i++) {
        const x = X(i), y = Y(j); let from = -Infinity, till = 1; for (const p of near) from = Math.max(from, depthAt(p, x, y));
        if (face) { for (const p of list) if (p[0] * x + p[1] * y + p[2] * from + p[3] > 0) { from = Infinity; break; } }
        else for (const p of list) { if (p[2] > 0) till = Math.min(till, depthAt(p, x, y)); else if (p[2] === 0 && p[0] * x + p[1] * y + p[3] > 0) from = Infinity; }
        const yes = from >= -1 && from <= till; front[j * (width + 1) + i] = yes ? from : Infinity; if (yes) any = true;
      }
      if (!any) continue;
      for (let j = 0; j < height; j++) for (let i = 0; i < width; i++) {
        const k = j * (width + 1) + i, z = Math.max(front[k], front[k + 1], front[k + width + 1], front[k + width + 2]); if (z >= depth[j * width + i]) continue;
        // One front plane must lie behind the near side of the view over the whole cell, or the drawn front could be cut open there
        if (near.some((p) => Math.min(depthAt(p, X(i), Y(j)), depthAt(p, X(i + 1), Y(j)), depthAt(p, X(i), Y(j + 1)), depthAt(p, X(i + 1), Y(j + 1))) >= -1)) depth[j * width + i] = z;
      }
    }
  }
  boxes.forEach((b, n) => {
    if (![...b.min, ...b.max].every(Number.isFinite)) return;
    if (!inFrustum(b, sides)) { out[n] = 0; outside++; return; } if (!occlusion || !hiders.length) return;
    const lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity];
    for (let c = 0; c < 8; c++) { const p = [c & 1 ? b.max[0] : b.min[0], c & 2 ? b.max[1] : b.min[1], c & 4 ? b.max[2] : b.min[2]], q = apply4(viewProj, p); if (!(q[3] > 0) || q[2] < -q[3]) return; const x = q[0] / q[3], y = q[1] / q[3]; lo[0] = Math.min(lo[0], x); lo[1] = Math.min(lo[1], y); lo[2] = Math.min(lo[2], q[2] / q[3]); hi[0] = Math.max(hi[0], x); hi[1] = Math.max(hi[1], y); }
    const cell = (v, size, up) => Math.min(size - 1, Math.max(0, Math.floor((v + 1) / 2 * size + (up ? 1e-6 : -1e-6)))), i0 = cell(lo[0], width), i1 = cell(hi[0], width, true), j0 = cell(lo[1], height), j1 = cell(hi[1], height, true);
    for (let j = j0; j <= j1; j++) for (let i = i0; i <= i1; i++) if (!(lo[2] > depth[j * width + i] + 1e-6)) return;
    out[n] = 0; hidden++;
  });
  return { visible: out, drawn: boxes.length - outside - hidden, outside, hidden, depth, width, height };
}
