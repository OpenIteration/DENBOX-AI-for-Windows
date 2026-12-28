// Vectors, turns, 4 by 4 matrices, triangles and colour. Column-major, right-handed, Y up, metres, radians.
export const EPS = 1e-9;
export const RAD = Math.PI / 180;
export const clamp = (x, lo = 0, hi = 1) => Math.min(hi, Math.max(lo, x));
export const mix = (a, b, t) => a + (b - a) * t;

export const add = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
export const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
export const mul = (a, s) => [a[0] * s, a[1] * s, a[2] * s];
export const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
export const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
export const len = (a) => Math.hypot(a[0], a[1], a[2]);
export const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
export const norm = (a) => { const l = len(a); return l > 0 ? [a[0] / l, a[1] / l, a[2] / l] : [0, 0, 0]; };
export const lerp = (a, b, t) => [mix(a[0], b[0], t), mix(a[1], b[1], t), mix(a[2], b[2], t)];

// Matrices are plain arrays of 16
export const identity = () => [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1];
export const translate = (t) => [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, t[0], t[1], t[2], 1];
export const scale = (s) => { const v = typeof s === 'number' ? [s, s, s] : s; return [v[0], 0, 0, 0, 0, v[1], 0, 0, 0, 0, v[2], 0, 0, 0, 0, 1]; };
// a after b: apply(multiply(a, b), p) = apply(a, apply(b, p))
export function multiply(a, b) {
  const o = new Array(16);
  for (let c = 0; c < 4; c++) for (let r = 0; r < 4; r++) o[c * 4 + r] = a[r] * b[c * 4] + a[4 + r] * b[c * 4 + 1] + a[8 + r] * b[c * 4 + 2] + a[12 + r] * b[c * 4 + 3];
  return o;
}
// Turns about X first, then Y, then Z: Rz * Ry * Rx. Takes [x, y, z] or three numbers.
export function rotateXYZ(x, y, z) {
  if (typeof x !== 'number') [x, y, z] = x;
  const a = Math.cos(x), b = Math.sin(x), c = Math.cos(y), d = Math.sin(y), e = Math.cos(z), f = Math.sin(z);
  return [c * e, c * f, -d, 0, b * d * e - a * f, b * d * f + a * e, b * c, 0, a * d * e + b * f, a * d * f - b * e, a * c, 0, 0, 0, 0, 1];
}
// Place, turn (radians, or a quaternion of four) and size as one matrix: T * R * S
export function compose(t = [0, 0, 0], r = [0, 0, 0], s = [1, 1, 1]) {
  const m = r.length === 4 ? quatMatrix(r) : rotateXYZ(r), v = typeof s === 'number' ? [s, s, s] : s;
  for (let c = 0; c < 3; c++) for (let k = 0; k < 3; k++) m[c * 4 + k] *= v[c];
  m[12] = t[0]; m[13] = t[1]; m[14] = t[2];
  return m;
}
export function determinant(m) {
  const a = m[0] * m[5] - m[1] * m[4], b = m[0] * m[6] - m[2] * m[4], c = m[0] * m[7] - m[3] * m[4], d = m[1] * m[6] - m[2] * m[5], e = m[1] * m[7] - m[3] * m[5], f = m[2] * m[7] - m[3] * m[6];
  const g = m[8] * m[13] - m[9] * m[12], h = m[8] * m[14] - m[10] * m[12], i = m[8] * m[15] - m[11] * m[12], j = m[9] * m[14] - m[10] * m[13], k = m[9] * m[15] - m[11] * m[13], l = m[10] * m[15] - m[11] * m[14];
  return a * l - b * k + c * j + d * i - e * h + f * g;
}
// null when the matrix has no inverse
export function invert(m) {
  const a = m[0] * m[5] - m[1] * m[4], b = m[0] * m[6] - m[2] * m[4], c = m[0] * m[7] - m[3] * m[4], d = m[1] * m[6] - m[2] * m[5], e = m[1] * m[7] - m[3] * m[5], f = m[2] * m[7] - m[3] * m[6];
  const g = m[8] * m[13] - m[9] * m[12], h = m[8] * m[14] - m[10] * m[12], i = m[8] * m[15] - m[11] * m[12], j = m[9] * m[14] - m[10] * m[13], k = m[9] * m[15] - m[11] * m[13], l = m[10] * m[15] - m[11] * m[14];
  const det = a * l - b * k + c * j + d * i - e * h + f * g;
  if (!det || !Number.isFinite(1 / det)) return null;
  return [
    m[5] * l - m[6] * k + m[7] * j, m[2] * k - m[1] * l - m[3] * j, m[13] * f - m[14] * e + m[15] * d, m[10] * e - m[9] * f - m[11] * d,
    m[6] * i - m[4] * l - m[7] * h, m[0] * l - m[2] * i + m[3] * h, m[14] * c - m[12] * f - m[15] * b, m[8] * f - m[10] * c + m[11] * b,
    m[4] * k - m[5] * i + m[7] * g, m[1] * i - m[0] * k - m[3] * g, m[12] * e - m[13] * c + m[15] * a, m[9] * c - m[8] * e - m[11] * a,
    m[5] * h - m[4] * j - m[6] * g, m[0] * j - m[1] * h + m[2] * g, m[13] * b - m[12] * d - m[14] * a, m[8] * d - m[9] * b + m[10] * a,
  ].map((x) => x / det);
}
export const transpose = (m) => [m[0], m[4], m[8], m[12], m[1], m[5], m[9], m[13], m[2], m[6], m[10], m[14], m[3], m[7], m[11], m[15]];
// fov is the full angle from bottom to top in radians; depth runs from -1 to 1 as in WebGL
export function perspective(fov, aspect, near, far) {
  const f = 1 / Math.tan(fov / 2), n = 1 / (near - far);
  return [f / aspect, 0, 0, 0, 0, f, 0, 0, 0, 0, (far + near) * n, -1, 0, 0, 2 * far * near * n, 0];
}
export function lookAt(eye, target, up = [0, 1, 0]) {
  let z = norm(sub(eye, target)); if (!len(z)) z = [0, 0, 1];
  let x = cross(up, z); if (len(x) < 1e-6) x = cross(Math.abs(z[1]) > .9 ? [0, 0, -Math.sign(z[1])] : [0, 1, 0], z);
  x = norm(x); const y = cross(z, x);
  return [x[0], y[0], z[0], 0, x[1], y[1], z[1], 0, x[2], y[2], z[2], 0, -dot(x, eye), -dot(y, eye), -dot(z, eye), 1];
}
// apply moves a point and divides by w; applyDir turns a direction; apply4 keeps w
export const apply4 = (m, p, w = 1) => [0, 1, 2, 3].map((r) => m[r] * p[0] + m[4 + r] * p[1] + m[8 + r] * p[2] + m[12 + r] * w);
export function apply(m, p) {
  const w = m[3] * p[0] + m[7] * p[1] + m[11] * p[2] + m[15], k = w === 1 || w === 0 ? 1 : 1 / w;
  return [(m[0] * p[0] + m[4] * p[1] + m[8] * p[2] + m[12]) * k, (m[1] * p[0] + m[5] * p[1] + m[9] * p[2] + m[13]) * k, (m[2] * p[0] + m[6] * p[1] + m[10] * p[2] + m[14]) * k];
}
export const applyDir = (m, d) => [m[0] * d[0] + m[4] * d[1] + m[8] * d[2], m[1] * d[0] + m[5] * d[1] + m[9] * d[2], m[2] * d[0] + m[6] * d[1] + m[10] * d[2]];
// Turns normals right under uneven and mirrored sizes (cofactors, so it also works without an inverse)
export function normalMatrix(m) {
  const x = [m[0], m[1], m[2]], y = [m[4], m[5], m[6]], z = [m[8], m[9], m[10]];
  const a = cross(y, z), b = cross(z, x), c = cross(x, y), s = dot(x, a) < 0 ? -1 : 1;
  return [a[0] * s, a[1] * s, a[2] * s, 0, b[0] * s, b[1] * s, b[2] * s, 0, c[0] * s, c[1] * s, c[2] * s, 0, 0, 0, 0, 1];
}

// Quaternions are [x, y, z, w]
export const quat = () => [0, 0, 0, 1];
export function quatNorm(q) { const l = Math.hypot(q[0], q[1], q[2], q[3]); return l > 0 ? [q[0] / l, q[1] / l, q[2] / l, q[3] / l] : [0, 0, 0, 1]; }
export function quatAxis(axis, angle) { const a = norm(axis), s = Math.sin(angle / 2); return [a[0] * s, a[1] * s, a[2] * s, Math.cos(angle / 2)]; }
export const quatMul = (a, b) => [a[3] * b[0] + a[0] * b[3] + a[1] * b[2] - a[2] * b[1], a[3] * b[1] - a[0] * b[2] + a[1] * b[3] + a[2] * b[0], a[3] * b[2] + a[0] * b[1] - a[1] * b[0] + a[2] * b[3], a[3] * b[3] - a[0] * b[0] - a[1] * b[1] - a[2] * b[2]];
export function quatXYZ(x, y, z) { if (typeof x !== 'number') [x, y, z] = x; return quatMul(quatAxis([0, 0, 1], z), quatMul(quatAxis([0, 1, 0], y), quatAxis([1, 0, 0], x))); }
export function quatMatrix(q) {
  const [x, y, z, w] = quatNorm(q);
  return [1 - 2 * (y * y + z * z), 2 * (x * y + z * w), 2 * (x * z - y * w), 0, 2 * (x * y - z * w), 1 - 2 * (x * x + z * z), 2 * (y * z + x * w), 0, 2 * (x * z + y * w), 2 * (y * z - x * w), 1 - 2 * (x * x + y * y), 0, 0, 0, 0, 1];
}
export function slerp(a, b, t) {
  let d = a[0] * b[0] + a[1] * b[1] + a[2] * b[2] + a[3] * b[3]; const s = d < 0 ? -1 : 1; d = Math.min(1, d * s);
  const w = Math.acos(d), n = Math.sin(w), p = n < 1e-6 ? 1 - t : Math.sin((1 - t) * w) / n, q = (n < 1e-6 ? t : Math.sin(t * w) / n) * s;
  return quatNorm([0, 1, 2, 3].map((i) => a[i] * p + b[i] * q));
}

// How much of each corner makes up p. Negative outside, null for a triangle without area.
export function bary(p, a, b, c) {
  const e = sub(b, a), f = sub(c, a), n = cross(e, f), d = dot(n, n), long = Math.max(dot(e, e), dot(f, f));
  if (!(d > 1e-20 * long * long) || !Number.isFinite(d)) return null;
  const q = sub(p, a), v = dot(cross(q, f), n) / d, w = dot(cross(e, q), n) / d;
  return [1 - v - w, v, w];
}
// The hit of a ray with a triangle: {t, u, v, w, front} or null. u, v, w belong to a, b, c.
export function rayTri(o, d, a, b, c, min = 0, max = Infinity) {
  const e = sub(b, a), f = sub(c, a), h = cross(d, f), k = dot(e, h);
  if (!(Math.abs(k) > 1e-14 * len(e) * len(f) * len(d))) return null;
  const s = sub(o, a), v = dot(s, h) / k; if (v < 0 || v > 1) return null;
  const q = cross(s, e), w = dot(d, q) / k; if (w < 0 || v + w > 1) return null;
  const t = dot(f, q) / k;
  return t >= min && t <= max ? { t, u: 1 - v - w, v, w, front: k > 0 } : null;
}

// Single numbers, or arrays of colour channels
const each = (f) => (x) => typeof x === 'number' ? f(x) : Array.from(x, f);
export const srgbToLinear = each((x) => x <= .04045 ? x / 12.92 : ((x + .055) / 1.055) ** 2.4);
export const linearToSrgb = each((x) => x <= .0031308 ? x * 12.92 : 1.055 * x ** (1 / 2.4) - .055);
export const premultiply = (c) => [c[0] * c[3], c[1] * c[3], c[2] * c[3], c[3]];
export const unpremultiply = (c) => c[3] > 0 ? [c[0] / c[3], c[1] / c[3], c[2] / c[3], c[3]] : [0, 0, 0, 0];

// The same seed gives the same numbers from 0 up to 1. Two counters walk with odd steps of their own; the second also takes a step whenever the first runs over,
// so together they only repeat after 2^64 numbers. What is handed out is both, folded and multiplied until every bit depends on every other.
export function rng(seed = 1) {
  const blend = (x) => { x = Math.imul(x ^ (x >>> 15), 0x5a3c9b2d); x = Math.imul(x ^ (x >>> 13), 0x3f61d4e5); return x ^ (x >>> 16); };
  let near = blend((seed >>> 0) ^ 0x2545a1d3) >>> 0, far = blend(near + (seed >>> 0) + 0x71c6e34b | 0) >>> 0;
  return () => { const was = near; near = (near + 0x8d2f1ac7) >>> 0; far = (far + 0x4be98f35 + (near < was ? 1 : 0)) >>> 0; return (blend(near ^ blend(far)) >>> 0) / 4294967296; };
}
