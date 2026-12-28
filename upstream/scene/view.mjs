// The picture of the scene and everything the hand does in it: looking around, picking, moving things, bending curves.
// It draws only after something changed and only while it can be seen. Without WebGL it draws flat with a plain 2D canvas.
import {add, sub, mul, dot, cross, len, norm, lerp, clamp, identity, multiply, invert, perspective, lookAt, apply, apply4, applyDir, compose, quatAxis, quatMatrix, rayTri, srgbToLinear, linearToSrgb, RAD} from './math.mjs';
import {createRenderer, lens} from './gl.mjs';
import {createPost} from './post.mjs';
import {createTracer} from './trace.mjs';

const SVG = 'http://www.w3.org/2000/svg';
const svg = (name, attrs = {}) => { const e = document.createElementNS(SVG, name); for (const k in attrs) e.setAttribute(k, attrs[k]); return e; };
const AXES = [{name: 'X', color: '#ff6a5e', dir: [1, 0, 0]}, {name: 'Y', color: '#7ddc6f', dir: [0, 1, 0]}, {name: 'Z', color: '#6fb1ff', dir: [0, 0, 1]}];

// Angles about X, then Y, then Z of a matrix without uneven size, in degrees
export function turnsOf(m) {
  const y = Math.asin(clamp(-m[2], -1, 1)), flat = Math.abs(m[2]) > .999999;
  const x = flat ? Math.atan2(-m[9], m[5]) : Math.atan2(m[6], m[10]), z = flat ? 0 : Math.atan2(m[1], m[0]);
  return [x, y, z].map((a) => { const d = Math.round(a / RAD * 1e4) / 1e4; return d === 0 ? 0 : d; });
}

// A camera as a place on a ball around what it looks at, so that turning it never drifts
export function orbitCamera(start) {
  let yaw, pitch, roll, away, target, fov;
  const base = () => { const c = Math.cos(pitch); return [Math.sin(yaw) * c, Math.sin(pitch), Math.cos(yaw) * c]; };
  const level = () => { const s = Math.sin(pitch); return [-Math.sin(yaw) * s, Math.cos(pitch), -Math.cos(yaw) * s]; };
  const camera = {
    set(c) {
      target = [...c.target]; fov = c.fov || 40; const v = sub(c.eye, target); away = Math.max(1e-3, len(v)); const d = norm(v);
      pitch = Math.asin(clamp(d[1], -1, 1)); yaw = Math.abs(d[1]) > .99999 ? 0 : Math.atan2(d[0], d[2]);
      const up = norm(c.up || [0, 1, 0]), y = level(), x = cross(y, d); roll = Math.atan2(dot(up, x), dot(up, y)); if (Math.abs(roll) < 1e-7) roll = 0;
    },
    get() { const d = base(), y = level(), x = cross(y, d); return {eye: add(target, mul(d, away)), target: [...target], up: add(mul(y, Math.cos(roll)), mul(x, Math.sin(roll))), fov}; },
    orbit(dx, dy) { const c = Math.cos(roll), s = Math.sin(roll); yaw += dx * c + dy * s; pitch = clamp(pitch + dy * c - dx * s, -89 * RAD, 89 * RAD); },
    roll(a) { roll = Math.atan2(Math.sin(roll + a), Math.cos(roll + a)); },
    // A large thing may be looked at from further away than the usual limit; going out from there never comes closer
    zoom(k) { away = clamp(away * k, Math.min(.01, away), Math.max(5000, away)); },
    // dx, dy are parts of the height of the picture
    pan(dx, dy) { const c = camera.get(), z = norm(sub(c.eye, c.target)), x = norm(cross(c.up, z)), y = cross(z, x), h = 2 * away * Math.tan(fov * RAD / 2); target = add(target, add(mul(x, -dx * h), mul(y, dy * h))); },
    // From where it looks now, as close as all eight corners of the box are still in the free part of the picture. free: how far that reaches from the middle to the left, right, top and bottom, as tangents
    frame(box, free) {
      const c = camera.get(), z = norm(sub(c.eye, c.target)), x = norm(cross(c.up, z)), y = cross(z, x), mid = lerp(box.min, box.max, .5), most = [-Infinity, -Infinity, -Infinity, -Infinity], [l, r, t, b] = free; let near = -Infinity;
      for (let i = 0; i < 8; i++) { const d = sub([i & 1 ? box.max[0] : box.min[0], i & 2 ? box.max[1] : box.min[1], i & 4 ? box.max[2] : box.min[2]], mid), X = dot(d, x), Y = dot(d, y), Z = dot(d, z); [l * Z - X, r * Z + X, t * Z + Y, b * Z - Y].forEach((v, k) => { most[k] = Math.max(most[k], v); }); near = Math.max(near, Z); }
      const D = Math.max((most[0] + most[1]) / (l + r), (most[2] + most[3]) / (t + b), near + .01); away = clamp(D, .01, 5000);
      target = add(mid, add(mul(x, (most[1] - most[0] + (l - r) * D) / 2), mul(y, (most[2] - most[3] + (b - t) * D) / 2)));
    },
    away: () => away,
  };
  camera.set(start);
  return camera;
}

// Where a thing is in the world, through everything it hangs on. Turns are kept in degrees.
export function placeOf(scene, id) {
  let m = identity();
  for (let i = 0, o = scene.objects[id]; o && i < 64; i++, o = scene.objects[o.parent]) { const {t, r, s} = o.transform; m = multiply(compose(t, r.map((a) => a * RAD), s), m); }
  return m;
}

// Drawing without WebGL: shaded triangles from far to near on a 2D canvas. Fewer tricks, the same shapes, the same picking.
export function createFlat(canvas) {
  const x = canvas.getContext('2d', {willReadFrequently: true}); if (!x) return null;
  let items = [], mats = {}, css = [1, 1], dpr = 1, views = [], last = {}, bounds = null, maps = {}; const sheets = new WeakMap();
  // A picture on a surface, small enough to be drawn piece by piece
  const sheet = (k) => { const t = k && maps[k], w = t?.naturalWidth || t?.width || t?.w, h = t?.naturalHeight || t?.height || t?.h; if (!w || !h) return null; if (sheets.has(t)) return sheets.get(t); let out = null; try { const c = canvas.ownerDocument.createElement('canvas'), f = Math.min(1, 768 / Math.max(w, h)); c.width = Math.max(1, Math.round(w * f)); c.height = Math.max(1, Math.round(h * f)); let from = t; if (t.data || t.rgba) { from = canvas.ownerDocument.createElement('canvas'); from.width = w; from.height = h; from.getContext('2d').putImageData(new ImageData(new Uint8ClampedArray(t.data || t.rgba), w, h), 0, 0); } const g = c.getContext('2d'); g.imageSmoothingQuality = 'high'; g.drawImage(from, 0, 0, c.width, c.height); out = c; } catch { /* drawn in its colour */ } sheets.set(t, out); return out; };
  const boxOf = (pos, m) => { const a = [Infinity, Infinity, Infinity], b = [-Infinity, -Infinity, -Infinity]; for (let i = 0; i < pos.length; i += 3) { const p = apply(m, [pos[i], pos[i + 1], pos[i + 2]]); for (let k = 0; k < 3; k++) { if (p[k] < a[k]) a[k] = p[k]; if (p[k] > b[k]) b[k] = p[k]; } } return {min: a, max: b}; };
  const area = (o) => { const r = o.rect || [0, 0, 1, 1]; return {x: r[0] * css[0], y: r[1] * css[1], w: Math.max(1, r[2] * css[0]), h: Math.max(1, r[3] * css[1])}; };
  const viewAt = (px, py) => { for (let i = views.length - 1; i >= 0; i--) { const a = area(views[i].o); if (px >= a.x && px < a.x + a.w && py >= a.y && py < a.y + a.h) return {...views[i], a}; } return null; };
  const flat = {
    flat: true,
    setScene(list, materials = {}, textures = {}) {
      maps = textures; mats = materials; items = list.filter((i) => i.visible !== false && (i.mesh || i.points)).map((i) => ({...i, box: boxOf((i.mesh || i.points).pos, i.matrix)}));
      bounds = items.length ? items.reduce((b, i) => ({min: b.min.map((v, k) => Math.min(v, i.box.min[k])), max: b.max.map((v, k) => Math.max(v, i.box.max[k]))}), items[0].box) : null;
    },
    render(camera, o = {}) {
      if (!o.keep) views = []; views.push({camera, o, items, mats}); const a = area(o), L = flat.lens(camera, a), draw = [], start = performance.now(), sun = norm([.4, 1, .55]);
      x.setTransform(dpr, 0, 0, dpr, 0, 0); x.save(); x.beginPath(); x.rect(a.x, a.y, a.w, a.h); x.clip(); x.clearRect(a.x, a.y, a.w, a.h);
      if (o.background) { x.fillStyle = `rgba(${o.background.slice(0, 3).map((c) => Math.round(c * 255)).join()},${o.background[3] ?? 1})`; x.fillRect(a.x, a.y, a.w, a.h); }
      const at = (p) => { const q = apply4(L.vp, p); return q[3] > L.near * .5 ? [a.x + (q[0] / q[3] + 1) / 2 * a.w, a.y + (1 - q[1] / q[3]) / 2 * a.h, q[3]] : null; };
      // A triangle that reaches behind the eye is cut at the near plane
      const nearCut = (t) => { const w = (p) => apply4(L.vp, p)[3] - L.near, out = []; for (let i = 0; i < 3; i++) { const p = t[i], q = t[(i + 1) % 3], a = w(p), b = w(q); if (a >= 0) out.push(at(p)); if (a >= 0 !== b >= 0) out.push(at(lerp(p, q, a / (a - b)))); } return out.filter(Boolean); };
      let total = 0; const outline = [].concat(o.outline || []), wire = o.mode === 'wire';
      for (const it of items) {
        const {pos} = it.mesh || it.points, n = pos.length / 3, world = new Array(n), seen = new Array(n), low = it.box.max[1] - it.box.min[1] < .02 * Math.max(it.box.max[0] - it.box.min[0], it.box.max[2] - it.box.min[2]);
        for (let i = 0; i < n; i++) { world[i] = apply(it.matrix, [pos[i * 3], pos[i * 3 + 1], pos[i * 3 + 2]]); seen[i] = at(world[i]); }
        if (it.points) { const c = (it.points.col || it.points.color), k = c && c.length / n; for (let i = 0; i < n; i += Math.max(1, Math.floor(n / 20000))) if (seen[i]) draw.push({far: seen[i][2], dot: seen[i], size: it.size || 3, fill: c ? `rgb(${[0, 1, 2].map((j) => Math.round(c instanceof Float32Array ? c[i * k + j] * 255 : c[i * k + j]))})` : '#8a8378'}); continue; }
        const idx = it.mesh.idx, groups = it.mesh.groups?.length ? it.mesh.groups : [{start: 0, count: idx.length}];
        for (const g of groups) {
          const m = mats[g.mat] || mats[it.mat] || {color: [.8, .8, .8]}, skin = g.count < 12000 && (!o.mode || o.mode === 'solid') ? sheet(m.map) : null, uv = it.mesh.uv, glow = Math.min(1, m.emit || 0);
          for (let i = g.start; i < g.start + g.count && draw.length < 60000; i += 3) {
            const [i0, i1, i2] = [idx[i], idx[i + 1], idx[i + 2]], A = seen[i0], B = seen[i1], C = seen[i2]; if (!A && !B && !C) continue; const shape = A && B && C ? [A, B, C] : nearCut([world[i0], world[i1], world[i2]]); if (shape.length < 3) continue; total++;
            const nrm = norm(cross(sub(world[i1], world[i0]), sub(world[i2], world[i0]))), front = dot(nrm, sub(L.eye, world[i0])) > 0; if (!front && !m.double && !wire) continue;
            const light = glow + .34 + .66 * Math.max(0, dot(front ? nrm : mul(nrm, -1), sun)), depth = shape.reduce((n, p) => n + p[2], 0) / shape.length;
            let rgb = m.color.map((c) => clamp(linearToSrgb(srgbToLinear(c) * light))); if (o.mode === 'normals') rgb = nrm.map((c) => c / 2 + .5); if (o.mode === 'depth') rgb = Array(3).fill(clamp(1 - (depth - L.near) / Math.max(1e-6, L.far - L.near)));
            draw.push({far: depth + (low ? 1e6 - it.box.max[1] * 1e4 : 0), p: shape, alpha: o.mode && o.mode !== 'solid' ? 1 : m.alpha ?? 1, fill: `rgb(${rgb.map((c) => Math.round(c * 255))})`, face: o.face && o.face.object === it.id && o.face.face === i / 3, lit: outline.includes(it.id) ? it.id : null, dim: 1 - Math.min(1, light), skin: skin && shape.length === 3 && A && B && C && uv?.length ? skin : null, uv: skin && uv ? [i0, i1, i2].flatMap((k) => [uv[k * 2], uv[k * 2 + 1]]) : null});
          }
        }
      }
      const rim = new Map(), dressUp = (d) => { const [A, B, C] = d.p, W = d.skin.width, H = d.skin.height, [ua, va, ub, vb, uc, vc] = d.uv.map((v, i) => i % 2 ? (1 - v) * H : v * W), q = (ub - ua) * (vc - va) - (uc - ua) * (vb - va); if (Math.abs(q) < 1e-9) return; const a = ((B[0] - A[0]) * (vc - va) - (C[0] - A[0]) * (vb - va)) / q, c = ((C[0] - A[0]) * (ub - ua) - (B[0] - A[0]) * (uc - ua)) / q, b = ((B[1] - A[1]) * (vc - va) - (C[1] - A[1]) * (vb - va)) / q, e = ((C[1] - A[1]) * (ub - ua) - (B[1] - A[1]) * (uc - ua)) / q; x.save(); x.clip(); x.transform(a, b, c, e, A[0] - a * ua - c * va, A[1] - b * ua - e * va); x.drawImage(d.skin, 0, 0); x.restore(); if (d.dim > 0) { x.fillStyle = `rgba(20,16,12,${(d.dim * .6).toFixed(3)})`; x.fill(); } };
      draw.sort((p, q) => q.far - p.far); x.lineJoin = 'round';
      for (const d of draw) {
        if (d.dot) { x.fillStyle = d.fill; x.fillRect(d.dot[0] - d.size / 2, d.dot[1] - d.size / 2, d.size, d.size); continue; }
        x.beginPath(); d.p.forEach((p, i) => i ? x.lineTo(p[0], p[1]) : x.moveTo(p[0], p[1])); x.closePath();
        if (!wire) { x.globalAlpha = d.alpha; x.fillStyle = d.face ? '#0e8cbf' : d.fill; x.fill(); if (d.alpha === 1) { x.strokeStyle = x.fillStyle; x.lineWidth = .6; x.stroke(); } if (d.skin && d.uv.every((v) => v > -.01 && v < 1.01)) dressUp(d); x.globalAlpha = 1; }
        if (wire) { x.strokeStyle = '#4a453d'; x.lineWidth = .5; x.stroke(); }
        if (d.lit != null) d.p.forEach((p, i) => { const q = d.p[(i + 1) % d.p.length], a = p[0].toFixed(1) + ' ' + p[1].toFixed(1), b = q[0].toFixed(1) + ' ' + q[1].toFixed(1); if (a === b) return; const k = d.lit + (a < b ? a + ' ' + b : b + ' ' + a), had = rim.get(k); if (had) had.n++; else rim.set(k, {n: 1, p, q}); });
      }
      // Around what is selected: the edges that only one of the faces towards the eye has
      x.strokeStyle = 'rgb(14,140,191)'; x.lineWidth = 2; x.lineCap = 'round'; x.beginPath(); for (const e of rim.values()) if (e.n === 1) { x.moveTo(e.p[0], e.p[1]); x.lineTo(e.q[0], e.q[1]); } x.stroke();
      for (const l of o.lines || []) { x.strokeStyle = `rgba(${(l.color || [.1, .1, .1]).slice(0, 3).map((c) => Math.round(c * 255))},${l.color?.[3] ?? 1})`; x.lineWidth = l.width || 2; x.beginPath(); for (let i = 0; i < l.points.length / 3; i++) { const p = at([l.points[i * 3], l.points[i * 3 + 1], l.points[i * 3 + 2]]); if (!p) continue; if (l.separate ? i % 2 === 0 : i === 0) x.moveTo(p[0], p[1]); else x.lineTo(p[0], p[1]); } x.stroke(); }
      x.restore(); last = {mode: o.mode || 'solid', draws: draw.length, triangles: total, hidden: 0, total: items.length, width: canvas.width, height: canvas.height, target: '2D canvas', samples: 0, cpuMs: performance.now() - start}; return true;
    },
    lens(camera, a) { const box = bounds, d = box ? len(sub(lerp(box.min, box.max, .5), camera.eye)) + len(sub(box.max, box.min)) / 2 : 100, near = Math.max(1e-3, d / 2000), far = Math.max(d, near * 2), vp = multiply(perspective(camera.fov, a.w / a.h, near, far), lookAt(camera.eye, camera.target, camera.up)); return {vp, inv: invert(vp), eye: camera.eye, near, far}; },
    pick(px, py) {
      const v = viewAt(px, py); if (!v) return null; const L = flat.lens(v.camera, v.a), n = [(px - v.a.x) / v.a.w * 2 - 1, 1 - (py - v.a.y) / v.a.h * 2], o = v.camera.eye, d = norm(sub(apply(L.inv, [...n, 1]), o)); let best = null;
      for (const it of v.items) if (it.mesh) { const {pos, idx} = it.mesh, p = (i) => apply(it.matrix, [pos[idx[i] * 3], pos[idx[i] * 3 + 1], pos[idx[i] * 3 + 2]]); for (let i = 0; i < idx.length; i += 3) { const g = (it.mesh.groups || []).find((q) => i >= q.start && i < q.start + q.count), mat = g && v.mats[g.mat] ? g.mat : it.mat, A = p(i), B = p(i + 1), C = p(i + 2), h = rayTri(o, d, A, B, C, 1e-6, best ? best.depth : Infinity); if (h && (h.front || v.mats[mat]?.double)) best = {object: it.id, face: i / 3, bary: [h.u, h.v, h.w], point: add(o, mul(d, h.t)), normal: norm(cross(sub(B, A), sub(C, A))), material: mat, depth: h.t, front: h.front, uv: null}; } }
      return best;
    },
    readPixel(px, py, {radius = 0} = {}) { const X = Math.floor(px * dpr), Y = Math.floor(py * dpr), size = radius * 2 + 1, block = x.getImageData(X - radius, Y - radius, size, size).data, rgba = [...block.slice((radius * size + radius) * 4, (radius * size + radius) * 4 + 4)]; return {x: X, y: Y, rgba, premultiplied: rgba.map((c, i) => i < 3 ? Math.round(c * rgba[3] / 255) : c), linear: rgba.map((c, i) => i < 3 ? srgbToLinear(c / 255) * rgba[3] / 255 : c / 255), stage: {target: '2D canvas', bits: 8, samples: 0, supersample: 1, output: 'sRGB, 8 bits'}, block: {size, data: block}}; },
    capture({w, h, transparent, camera} = {}) { const keep = [canvas.width, canvas.height, css, dpr], v = views.at(-1); if (!v) return null; css = [w || css[0], h || css[1]]; dpr = 1; canvas.width = css[0]; canvas.height = css[1]; flat.render(camera || v.camera, {...v.o, rect: null, keep: false, ...(transparent ? {background: null} : {})}); const d = x.getImageData(0, 0, canvas.width, canvas.height), out = {width: d.width, height: d.height, data: new Uint8Array(d.data.buffer), depth: 8, stored: 'rgba8', rendered: '2D canvas'}; [canvas.width, canvas.height, css, dpr] = keep; flat.render(v.camera, v.o); return out; },
    resize(w, h, k) { css = [Math.max(1, w), Math.max(1, h)]; dpr = k; const W = Math.max(1, Math.round(w * k)), H = Math.max(1, Math.round(h * k)); if (canvas.width !== W) canvas.width = W; if (canvas.height !== H) canvas.height = H; },
    stats: () => ({lost: false, items: items.length, bytes: 0, gpuMs: null, ...last}), capabilities: () => ({backend: '2D canvas', api: null, renderer: null, software: true, maxTexture: 0, floatTargets: false, maxSamples: 0}),
    compileMaterial: () => ({ok: false, log: 'Shaders need WebGL, which this browser does not offer here.'}), surfaceSource: () => '', isLost: () => false, setQuality() {}, dispose() { items = []; views = []; },
  };
  return flat;
}

const HELD = {bg: [.93, .905, .865, 1], night: [.105, .112, .128, 1]};

/** The picture in el. on(name, data) hears: pick, edit, curve, camera, pixel, lost, restored, state, frame.
 *  Give things to show with show({parts, materials, textures, env, scene, other}); other is a second time for the right half. */
export function createViewport(el, scene, opts = {}) {
  const on = opts.on || (() => {}), doc = el.ownerDocument, canvas = doc.createElement('canvas'), over = svg('svg', {class: 'sc-over', role: 'group', 'aria-label': 'Handles'});
  canvas.className = 'sc-canvas'; canvas.tabIndex = 0; canvas.setAttribute('role', 'application'); canvas.setAttribute('aria-label', opts.label || '3D picture'); canvas.setAttribute('aria-roledescription', '3D picture'); if (opts.describedBy) canvas.setAttribute('aria-describedby', opts.describedBy);
  let gl = null, why = '', waitForChip = 0, plainOne = null, main = null; try { gl = opts.flat ? null : createRenderer(canvas, {post: createPost, lost: () => { on('lost'); clearTimeout(waitForChip); waitForChip = setTimeout(simple, 5000); }, restored: () => { clearTimeout(waitForChip); if (plainOne) back(); applyScene(); request(); on('restored'); }}); if (!gl) why = 'This browser offers no WebGL2 here.'; } catch (e) { why = e.message || String(e); }
  let shownCanvas = canvas; if (!gl) { const again = canvas.cloneNode(false); shownCanvas = again; gl = createFlat(again); }
  const stage = shownCanvas; el.append(stage, over);
  // The chip stopped and does not come back: the same scene as a simple picture, under the canvas that still hears hands and keys. Should it come back later, it takes over again.
  function simple() { if (closed || plainOne || gl.flat || !gl.isLost()) return; const c = doc.createElement('canvas'), f = createFlat(c); if (!f) return; c.className = 'sc-canvas-plain'; c.setAttribute('aria-hidden', 'true'); stage.before(c); stage.style.opacity = 0; main = gl; gl = f; plainOne = c; tracer = null; why = 'the graphics chip did not come back.'; applyScene(); request(); on('simple'); }
  function back() { plainOne.remove(); plainOne = null; stage.style.opacity = ''; gl.dispose(); gl = main; main = null; why = ''; }
  const cam = orbitCamera(scene.camera), home = {...scene.camera};
  let toldAt = 0; const o = {quality: opts.quality || 'auto', mode: 'solid', aa: 'msaa', skybox: false, cull: true, tool: 'select', snap: true, step: {move: .01, turn: 15, size: .1}, dark: false, target: '16f', trace: false, bounds: null, effects: true, post: {bloom: .5, grain: .5}, fx: null, focus: null, exposure: 1, inset: {top: 24, right: 24, bottom: 24, left: 24}};
  let data = {parts: [], materials: {}, textures: {}, env: {}, scene, other: null}, sel = {object: null, face: null, bary: null}, marks = [], w = 1, h = 1, raf = 0, dirty = true, seen = true, closed = false, moving = -1e9, asked = 0, side = 0, tracer = null, traceNote = '', tracing_ = '', nameKeep = new Map(), nameAt = 0, times = [], lastAt = 0, lost = false, stale = true, still = 0, curveAt = null, grips = [], held = null, names = [];
  // In a tall or halved picture the lens opens so that as much is seen from side to side as in a wide one
  const open = () => { const f = cam.get().fov * RAD, a = aspect(); return a < 1.1 ? Math.min(2.2, 2 * Math.atan(Math.tan(f / 2) * 1.1 / a)) : f; }, rad = () => ({...cam.get(), fov: open()});
  const compare = () => !!data.other, aspect = () => (compare() ? w / 2 : w) / h;

  function applyScene() { stale = true; tracer?.reset?.(); }
  // Surroundings that cannot be used are said once, and the scene is shown without them
  let refused = ''; function give(parts, materials, textures, env) { try { gl.setScene(parts, materials, textures, env); refused = ''; } catch (e) { if (!env?.cube && !env?.sky) throw e; gl.setScene(parts, materials, textures, {...env, cube: null, sky: null}); if (refused !== e.message) { refused = e.message; on('problem', {message: e.message}); } } }
  function request() { if (!dirty) asked = performance.now(); dirty = true; if (!raf && !closed && seen && !doc.hidden) raf = requestAnimationFrame(frame); }
  function touch() { moving = performance.now(); clearTimeout(still); still = setTimeout(() => request(), 260); request(); }
  const fast = () => performance.now() - moving < 240;
  function options(extra = {}, look = null) {
    const L = look ? {...o, ...look} : o, light = o.quality === 'light' || easy(), bg = L.backdrop || (o.dark ? HELD.night : HELD.bg);
    return {mode: o.mode, aa: light ? 'off' : o.aa, skybox: L.skybox && o.mode === 'solid', cull: o.cull, target: o.target, background: bg, effects: !light && o.effects, shadows: true, outline: sel.object || sel.also?.length ? [sel.object, ...(sel.also || [])].filter(Boolean) : null, outlineColor: o.dark ? [.33, .87, .94, 1] : [.05, .5, .62, 1], face: sel.face != null ? {object: sel.object, face: sel.face} : null, lines: marks, time: data.time || 0, exposure: L.exposure, post: light || !o.effects ? null : {bloom: .09 * L.post.bloom * 2, grain: .12 * L.post.grain * 2, focus: L.focus}, fx: light || !o.effects ? null : L.fx, ...extra};
  }
  // A slow machine draws a simpler and smaller picture while something moves, and the full one as soon as it stands still
  let weak = !gl.flat && gl.capabilities().software === true, slowFor = 0; const easy = () => weak && o.quality === 'auto' && fast();
  function scale() { const d = globalThis.devicePixelRatio || 1; if (easy()) return .6 * Math.min(1, d); return o.quality === 'light' ? Math.min(1, d) : o.quality === 'high' ? Math.min(3, d) : fast() ? Math.min(1.5, d) : Math.min(2, d); }
  function frame(now) {
    raf = 0; if (closed || !w || !h) return; const begun = performance.now(), wasDirty = dirty; dirty = false;
    gl.resize(w, h, scale());
    if (o.trace && !tracer && !gl.flat && !gl.isLost()) { try { tracer = createTracer(gl); } catch (e) { traceNote = e.message; } }
    const tracing = o.trace && tracer && !fast() && !held && !compare() && o.mode === 'solid' && !gl.flat && !gl.isLost(); let more = false;
    if (compare()) {
      give(data.parts, data.materials, data.textures, data.env); gl.render(rad(), options({rect: [0, 0, .5, 1]}));
      give(data.other.parts, data.other.materials || data.materials, data.textures, data.other.env || data.env); gl.render(rad(), options({rect: [.5, 0, .5, 1], keep: true}, data.other.look)); stale = true;
    } else {
      if (stale) { give(data.parts, data.materials, data.textures, data.env); stale = false; }
      if (!tracing || wasDirty) gl.render(rad(), options());
    }
    if (tracing) { const t = tracer.frame(rad(), options({ms: 14, samples: 512})) || {}; more = t.state === 'tracing'; if (more && t.samples < 16 && !weak) gl.render(rad(), options()); if (t.state !== tracing_ || more && performance.now() - toldAt > 500) { tracing_ = t.state; toldAt = performance.now(); on('trace', t); } if (t.state === 'unsupported') { o.trace = false; traceNote = t.reason; on('trace', t); request(); } }
    place(); placeNames(); if (!weak && o.quality === 'auto' && !gl.flat && fast() && lastAt && now - lastAt < 1000) { slowFor = now - lastAt > 45 && asked - lastAt < 20 ? slowFor + 1 : Math.max(0, slowFor - 1); if (slowFor > 12) weak = true; } if (lastAt && now - lastAt < 200) { times.push(now - lastAt); if (times.length > 240) times.shift(); } lastAt = now;
    on('frame', {ms: performance.now() - begun}); if (more && !raf && seen && !doc.hidden) raf = requestAnimationFrame(frame);
  }

  // ---- From the world to the picture and back
  function lensNow() { return gl.flat ? gl.lens(rad(), {w: compare() ? w / 2 : w, h}) : lens(rad(), aspect(), boundsOf()); }
  function boundsOf() { const b = o.bounds; return b || {min: [-1, -1, -1], max: [1, 1, 1]}; }
  function spot(p, L = lensNow()) { const q = apply4(L.vp, p); return q[3] > 1e-6 ? [(q[0] / q[3] + 1) / 2 * (compare() ? w / 2 : w), (1 - q[1] / q[3]) / 2 * h] : null; }
  function rayAt(px, py) { const L = lensNow(), W = compare() ? w / 2 : w, n = [(px - side * W) / W * 2 - 1, 1 - py / h * 2], a = apply(L.inv, [...n, -1]), b = apply(L.inv, [...n, 1]); return {o: a, d: norm(sub(b, a))}; }
  const perDot = (p) => { const c = cam.get(); return 2 * Math.max(1e-4, dot(sub(p, c.eye), norm(sub(c.target, c.eye)))) * Math.tan(open() / 2) / h; };
  const here = (e) => { const r = stage.getBoundingClientRect(); return [(e.clientX - r.left) * w / (r.width || 1), (e.clientY - r.top) * h / (r.height || 1)]; };

  // ---- Names of things, where a scene asks for them
  function labelled(look = true) {
    const out = [], halves = compare() ? [[data.parts, 0], [data.other.parts, w / 2]] : [[data.parts, 0]], W = compare() ? w / 2 : w, L = lensNow(), size = clamp(h / 40, 12, 18);
    if (!opts.boxOf || o.mode === 'plain') return out;
    for (const [id, x] of Object.entries(data.scene.objects)) if (x.label) for (const [parts, left] of halves) {
      const b = opts.boxOf(id, parts); if (!b) continue; const rim = [Infinity, Infinity, -Infinity, -Infinity]; let all = true;
      for (let i = 0; i < 8; i++) { const p = spot([0, 1, 2].map((k) => (i >> k & 1 ? b.max : b.min)[k]), L); if (!p) { all = false; break; } rim[0] = Math.min(rim[0], p[0]); rim[1] = Math.min(rim[1], p[1]); rim[2] = Math.max(rim[2], p[0]); rim[3] = Math.max(rim[3], p[1]); }
      if (!all || rim[0] > W || rim[2] < 0 || rim[1] > h || rim[3] < 0) continue; const seen_ = [Math.max(0, rim[0]), Math.max(0, rim[1]), Math.min(W, rim[2]), Math.min(h, rim[3])], mid = lerp(b.min, b.max, .5);
      out.push({key: id + (left ? ' b' : ''), text: x.name, size, left, b, mid, rim: seen_, half: Math.min(W / 2 - 4, x.name.length * size * .29 + 4)});
    }
    // Where each thing can really be seen, looked up anew only while the picture rests: a name ends there, and the name of a hidden thing is not shown
    const again = look && (!fast() || performance.now() - nameAt > 400); if (again) nameAt = performance.now();
    for (const n of out) {
      let had = nameKeep.get(n.key); if (!had) nameKeep.set(n.key, had = {}); const [x0, y0, x1, y1] = n.rim;
      if (again || had.seen == null) { had.seen = false; for (const [u, v] of [[.5, .5], [.5, .25], [.5, .75], [.25, .5], [.75, .5], [.5, .06], [.5, .94], [.12, .12], [.88, .12], [.12, .88], [.88, .88]]) { const at = [x0 + (x1 - x0) * u, y0 + (y1 - y0) * v], q = gl.pick(n.left + at[0], at[1]); if (q && n.b.ids?.has(q.object)) { had.seen = true; had.by = sub(q.point, n.mid); break; } if (!n.b.ids || n.b.dots) { had.seen = true; had.by = [0, 0, 0]; break; } } }
      n.keep = had; n.tip = had.seen ? spot(add(n.mid, had.by), L) : null; if (n.tip) n.tip = [clamp(n.tip[0], 0, W), clamp(n.tip[1], 0, h)];
    }
    // Beside its own thing where there is room: above, right, left, below, on it. Names do not lie on each other, nor on another thing that has a name; the place of before is kept while it is good.
    const list = out.filter((n) => n.tip), put = [], hit = (a, c) => Math.max(0, Math.min(a[2], c[2]) - Math.max(a[0], c[0])) * Math.max(0, Math.min(a[3], c[3]) - Math.max(a[1], c[1])); list.sort((a, c) => (a.rim[2] - a.rim[0]) * (a.rim[3] - a.rim[1]) - (c.rim[2] - c.rim[0]) * (c.rim[3] - c.rim[1]) || (a.key < c.key ? -1 : 1));
    for (const n of list) {
      const [x0, y0, x1, y1] = n.rim, cx = clamp((x0 + x1) / 2, x0, x1), cy = (y0 + y1) / 2, up = size * .75, far = size * .9, spots = [[cx, y0 - far], [x1 + n.half + size * .5, cy], [x0 - n.half - size * .5, cy], [cx, y1 + far], [n.tip[0], n.tip[1]], [cx, y0 - far - size * 1.6], [x1 + n.half + size * .5, y0 - far], [x0 - n.half - size * .5, y0 - far], [x1 + n.half + size * .5, y1 + far], [x0 - n.half - size * .5, y1 + far], [cx, y0 - far - size * 3.2], [cx, y1 + far + size * 1.6]]; let best = null;
      spots.forEach(([x, y], i) => { const a = [x - n.half, y - up, x + n.half, y + up], out_ = Math.max(0, 4 - a[0]) + Math.max(0, a[2] - W + 4) + Math.max(0, o.inset.top - 8 - a[1]) + Math.max(0, a[3] - h + 4), own = 4 * n.half * up; let bad = i * .05 + (i === 4 ? .5 : 0) + out_ * .4 - (n.keep.way === i ? .3 : 0); for (const c of put) if (c.left === n.left) bad += hit(a, c.area) / own * 9; for (const c of list) if (c !== n && c.left === n.left) bad += hit(a, c.rim) / own * 2; if (!best || bad < best.bad) best = {bad, x, y, i}; });
      n.keep.way = best.i; n.x = n.left + clamp(best.x, n.half + 4, Math.max(n.half + 4, W - n.half - 4)); n.y = clamp(best.y, up + 2, h - up - 2); n.area = [n.x - n.left - n.half, n.y - up, n.x - n.left + n.half, n.y + up]; n.tip = [n.left + n.tip[0], n.tip[1]]; put.push(n);
      // The line begins at the edge of the word that looks towards the thing. A name that lies on its thing needs none.
      const dx = n.tip[0] - n.x, dy = n.tip[1] - n.y, k = Math.min(1, Math.min(n.half / Math.max(1e-6, Math.abs(dx)), up / Math.max(1e-6, Math.abs(dy)))); n.from = [n.x + dx * k, n.y + dy * k];
    }
    return list;
  }
  const NAMED = {ink: '#ffffff', edge: '#16181c'};   // as every other word on the picture (scene.css)
  function placeNames() {
    const list = labelled(); while (names.length > list.length) names.pop().remove();
    list.forEach((n, i) => { let g = names[i]; if (!g) { g = names[i] = svg('g', {class: 'sc-named', 'aria-hidden': 'true', 'pointer-events': 'none'}); g.append(svg('line', {stroke: NAMED.edge, 'stroke-width': 3.5, 'stroke-linecap': 'round'}), svg('line', {stroke: NAMED.ink, 'stroke-width': 1.5, 'stroke-linecap': 'round'}), svg('text', {'text-anchor': 'middle', 'dominant-baseline': 'central', 'stroke-linejoin': 'round'})); }
      if (g.parentNode !== over) over.prepend(g); const [l, l2, t] = g.children; for (const q of [l, l2]) { q.setAttribute('x1', n.tip[0]); q.setAttribute('y1', n.tip[1]); q.setAttribute('x2', n.from[0]); q.setAttribute('y2', n.from[1]); } t.setAttribute('x', n.x); t.setAttribute('y', n.y); t.style.fontSize = n.size + 'px'; if (t.textContent !== n.text) t.textContent = n.text; });
  }
  // The same names in a picture that is taken out, laid over it with straight alpha, where the lens of that picture has the things.
  function namesInto(out, c) {
    const list = Object.values(data.scene.objects).some((x) => x.label) && opts.boxOf ? labelled(false) : []; if (!out || !list.length || compare()) return out; const W = out.width, H = out.height, k = H / h, page = doc.createElement('canvas'); page.width = W; page.height = H; const x = page.getContext('2d'); if (!x) return out;
    const z = Math.tan(open() / 2) / Math.tan((c?.camera?.fov ?? open()) / 2), X = (v) => W / 2 + (v - w / 2) * k * z, Y = (v) => H / 2 + (v - h / 2) * k * z;
    x.textAlign = 'center'; x.textBaseline = 'middle'; x.lineJoin = 'round'; for (const n of list) { const size = n.size * k; x.font = `600 ${size}px system-ui, sans-serif`; x.lineCap = 'round'; const tx = X(n.x), ty = Y(n.tip[1]) + (n.y - n.tip[1]) * k; for (const [ink, wide] of [[NAMED.edge, 3.5], [NAMED.ink, 1.5]]) { x.strokeStyle = ink; x.lineWidth = wide * k; x.beginPath(); x.moveTo(X(n.tip[0]), Y(n.tip[1])); x.lineTo(tx + (n.from[0] - n.x) * k, ty + (n.from[1] - n.y) * k); x.stroke(); } x.strokeStyle = NAMED.edge; x.lineWidth = 3 * k; x.strokeText(n.text, tx, ty); x.fillStyle = NAMED.ink; x.fillText(n.text, tx, ty); }
    const top = x.getImageData(0, 0, W, H).data, d = out.data, most = out.depth === 16 ? 65535 : 255, up = most / 255; for (let i = 0; i < top.length; i += 4) { const A = top[i + 3] / 255; if (!A) continue; const B = d[i + 3] / most, all = A + B * (1 - A); for (let j = 0; j < 3; j++) d[i + j] = Math.round((top[i + j] * up * A + d[i + j] * B * (1 - A)) / all); d[i + 3] = Math.round(all * most); } return out;
  }

  // ---- Handles
  function build() { const had = doc.activeElement?.dataset?.grip && over.contains(doc.activeElement); rebuild(); aim(); if (had && !over.contains(doc.activeElement)) stage.focus({preventScroll: true}); }
  // What Enter takes, while the picture has the focus of the keyboard
  let pressed = false; function aim() { over.querySelector('.sc-aim')?.remove(); if (pressed || !stage.matches(':focus-visible')) return; const x = (compare() ? w / 4 : w / 2), y = h / 2, d = `M${x - 9} ${y}h6M${x + 3} ${y}h6M${x} ${y - 9}v6M${x} ${y + 3}v6`; over.append(svg('g', {class: 'sc-aim', 'aria-hidden': 'true'})); over.lastChild.append(svg('path', {d, fill: 'none', stroke: '#16181c', 'stroke-width': 4}), svg('path', {d, fill: 'none', stroke: '#fff', 'stroke-width': 2})); }
  stage.addEventListener('focus', () => setTimeout(aim)); stage.addEventListener('blur', () => setTimeout(aim)); stage.addEventListener('pointerdown', () => { pressed = true; aim(); }); stage.addEventListener('keydown', () => { pressed = false; if (!over.querySelector('.sc-aim')) aim(); });
  function rebuild() {
    held?.cancel();   // the grip in the hand is about to go: what it began is put back
    const had = doc.activeElement?.dataset?.grip; over.replaceChildren(); grips = []; const obj = sel.object && data.scene.objects[sel.object];
    if (!obj && sel.light && data.scene.lights[sel.light] && o.mode !== 'plain') { buildLight(data.scene.lights[sel.light]); if (had) over.querySelector(`[data-grip="${CSS.escape(had)}"]`)?.focus(); place(); return; }
    if (!obj || o.mode === 'plain') return;
    if (o.tool !== 'select') {
      const name = {move: 'Move', turn: 'Turn', size: 'Size'}[o.tool];
      for (const a of [...AXES, ...(o.tool === 'turn' ? [] : [{name: 'all', color: '#ffffff', dir: null}])]) {
        const g = svg('g', {class: 'sc-grab', tabindex: 0, role: 'slider', 'data-grip': o.tool + a.name, 'aria-label': a.dir ? `${name} along ${a.name}`.replace('Turn along', 'Turn about') : o.tool === 'move' ? 'Slide on the table' : 'Size evenly', 'aria-valuenow': 0});
        const halo = svg(o.tool === 'turn' ? 'path' : 'line', {class: 'sc-halo', 'stroke-width': 6, 'stroke-linecap': 'round', fill: 'none'}), line = svg(o.tool === 'turn' ? 'path' : 'line', {stroke: a.color, 'stroke-width': 3, 'stroke-linecap': 'round', fill: 'none'}), wide = svg(o.tool === 'turn' ? 'path' : 'line', {stroke: 'transparent', 'stroke-width': 18, fill: 'none', 'pointer-events': 'stroke'});
        const dot_ = o.tool === 'size' && a.dir ? svg('rect', {class: 'sc-dot', width: 13, height: 13, rx: 2.5, fill: a.color, stroke: '#16181c', 'stroke-width': 1.2}) : svg('circle', {class: 'sc-dot', r: a.dir ? 7.5 : 8, fill: a.color, stroke: '#16181c', 'stroke-width': 1.2}), text = svg('text', {'text-anchor': 'middle', 'dominant-baseline': 'central'}); if (a.dir) text.textContent = a.name;
        g.append(halo, line, wide, dot_, text); over.append(g); grips.push({g, a, halo, line, wide, dot: dot_, text, kind: o.tool}); g.addEventListener('pointerdown', (e) => grab(e, grips.find((x) => x.g === g))); g.addEventListener('keydown', (e) => nudge(e, a));
      }
    }
    const pieces = obj.kind === 'curve' && opts.curveOf ? opts.curveOf(obj) : null;
    if (pieces && o.tool === 'select') {
      pieces.forEach((p, i) => { for (const [from, to] of [[0, 1], [3, 2]]) { const l = svg('line', {stroke: '#fff', 'stroke-width': 1.6, 'stroke-dasharray': '4 3'}), b = svg('line', {class: 'sc-halo', 'stroke-width': 4}); over.append(b, l); grips.push({kind: 'arm', i, from, to, line: l, halo: b}); } });
      pieces.forEach((p, i) => p.forEach((q, k) => { if (k === 0 && i > 0) return; const end = k === 0 || k === 3, g = svg('g', {class: 'sc-grab', tabindex: 0, role: 'slider', 'data-grip': `curve${i}.${k}`, 'aria-valuenow': 0, 'aria-label': `Curve ${end ? 'point' : 'handle'} ${i * 3 + k + 1} of ${pieces.length * 3 + 1}`}), hit = svg('circle', {r: 16, fill: 'transparent'}), d = end ? svg('rect', {class: 'sc-dot', width: 12, height: 12, rx: 2, fill: '#fff', stroke: '#16181c', 'stroke-width': 1.6}) : svg('circle', {class: 'sc-dot', r: 7, fill: '#ffc53d', stroke: '#16181c', 'stroke-width': 1.6}); g.append(hit, d); over.append(g); const grip = {kind: 'curve', g, hit, dot: d, i, k}; grips.push(grip); g.addEventListener('pointerdown', (e) => grab(e, grip)); g.addEventListener('keydown', (e) => nudgeCurve(e, grip)); }));
    }
    if (had) over.querySelector(`[data-grip="${CSS.escape(had)}"]`)?.focus();
    place();
  }
  // A light has no shape: its place gets a mark, and a second point shows where it shines
  function buildLight(l) {
    const grip = (part, label, fill, r) => { const g = svg('g', {class: 'sc-grab', tabindex: 0, role: 'slider', 'data-grip': 'light' + part, 'aria-valuenow': 0, 'aria-label': label}), hit = svg('circle', {r: 18, fill: 'transparent'}), d = svg('circle', {class: 'sc-dot', r, fill, stroke: '#16181c', 'stroke-width': 1.6}), text = svg('text', {'text-anchor': 'middle', 'dominant-baseline': 'central'}); g.append(hit, d, text); const x = {kind: 'light', part, g, hit, dot: d, text}; g.addEventListener('pointerdown', (e) => grabLight(e, x)); g.addEventListener('keydown', (e) => nudgeLight(e, x)); return x; };
    const ray = svg('line', {stroke: '#ffd873', 'stroke-width': 2, 'stroke-dasharray': '5 4'}), halo = svg('line', {class: 'sc-halo', 'stroke-width': 5}); if (l.type !== 'point') { over.append(halo, ray); grips.push({kind: 'ray', line: ray, halo}); }
    if (l.type !== 'point') { const x = grip('aim', l.type === 'sun' ? 'Where the sun stands' : 'Where the light points', '#ffd873', 7); over.append(x.g); grips.push(x); }
    if (l.type !== 'sun') { const x = grip('place', 'Place of the light', '#fff6d8', 10); over.append(x.g); grips.push(x); }
  }
  const lightParent = (l) => l.parent && data.scene.objects[l.parent] ? placeOf(data.scene, l.parent) : identity();
  function lightAt() { const l = data.scene.lights[sel.light], P = lightParent(l), way = norm(applyDir(P, l.dir)), at = l.type === 'sun' ? cam.get().target : apply(P, l.pos), R = 96 * perDot(at); return {l, P, way, at, aim: add(at, mul(way, l.type === 'sun' ? -R : R))}; }
  function grabLight(e, x) {
    if (e.button > 0 || held) return; e.preventDefault(); e.stopPropagation(); x.g.focus(); x.g.setPointerCapture(e.pointerId); const id = sel.light, A = lightAt(), inv = invert(A.P) || identity(), start = here(e), r0 = rayAt(...start), look = norm(sub(cam.get().target, cam.get().eye)), from = x.part === 'aim' ? A.aim : A.at, h0 = plane(r0, from, look), flatWay = x.part === 'place' && Math.abs(look[1]) > .15; let last = null, moved = false;
    const go = (ev) => { const p = here(ev); if (!moved && Math.hypot(p[0] - start[0], p[1] - start[1]) < 3) return; moved = true; touch(); const n = flatWay && !ev.altKey ? [0, 1, 0] : look, a = plane(r0, from, n) || h0, b = plane(rayAt(...p), from, n); if (!a || !b) return; const to = add(from, sub(b, a)); if (x.part === 'place') last = {pos: apply(inv, to).map((v) => tidy(snapTo(v, o.step.move, ev)))}; else { const d = applyDir(inv, norm(mul(sub(to, A.at), A.l.type === 'sun' ? -1 : 1))); last = {dir: norm(d).map(tidy)}; } on('light', {id, ...last, done: false}); };
    letGo(e, x.g, go, (ok) => on('light', {id, ...(last || {}), done: true, cancelled: !(ok && moved && last)}));
  }
  function nudgeLight(e, x) {
    const w_ = WAY[e.key]; if (!w_ || e.metaKey || e.ctrlKey) return; e.preventDefault(); e.stopPropagation(); const id = sel.light, A = lightAt(), side = e.key === 'ArrowLeft' || e.key === 'ArrowRight', far = e.shiftKey ? 10 : 1;
    if (x.part === 'place') { const pos = [...A.l.pos], k = side ? 0 : e.altKey ? 2 : 1; pos[k] = tidy(pos[k] + w_ * far * o.step.move); on('light', {id, pos, done: true, key: true}); }
    else { const c = cam.get(), z = norm(sub(c.eye, c.target)), right = norm(cross(c.up, z)), up = cross(z, right), d = norm(add(A.way, mul(side ? right : up, w_ * far * .06 * (A.l.type === 'sun' ? -1 : 1)))); on('light', {id, dir: norm(applyDir(invert(A.P) || identity(), d)).map(tidy), done: true, key: true}); }
  }
  const plane = (r, p, n) => { const d = dot(r.d, n); if (Math.abs(d) < 1e-3) return null; const t = dot(sub(p, r.o), n) / d; return t > 0 ? add(r.o, mul(r.d, t)) : null; };
  // From pressing to letting go. Escape, a lost pointer and a handle that goes away put everything back; other fingers have no say in it.
  function letGo(e, el_, go, done) {
    let over_ = false; const heard = {pointermove: (ev) => { if (ev.pointerId === e.pointerId) go(ev); }}; for (const n of ['pointerup', 'pointercancel', 'lostpointercapture']) heard[n] = (ev) => { if (ev.pointerId === e.pointerId) end(n === 'pointerup'); };
    const end = (ok) => { if (over_) return; over_ = true; for (const n in heard) el_.removeEventListener(n, heard[n]); doc.removeEventListener('keydown', stop, true); held = null; done(ok); side = 0; request(); }, stop = (ev) => { if (ev.key === 'Escape') { ev.preventDefault(); ev.stopPropagation(); end(false); } };
    for (const n in heard) el_.addEventListener(n, heard[n]); doc.addEventListener('keydown', stop, true); held = {pointer: e.pointerId, cancel: () => end(false)};
  }
  const axisOf = (a, id = sel.object) => { const p = data.scene.objects[id]?.parent, m = p ? placeOf(data.scene, p) : identity(); return norm(applyDir(m, a.dir)); };
  // Where a grip may be: not outside the picture and not under the buttons on it
  const inside = (p, more = 0) => { const n = o.inset, W = compare() ? w / 2 : w; return p[0] >= n.left - more && p[0] <= W - n.right + more && p[1] >= n.top - more && p[1] <= h - n.bottom + more; };
  // The end of an axis in reach: the usual way, else the other way round, else shorter
  function within(at, e, back) {
    if (!inside(at) || inside(e)) return [e, 1]; if (back && inside(back)) return [back, -1]; const part = (q) => { let f = 1; const n = o.inset, W = compare() ? w / 2 : w, d = [q[0] - at[0], q[1] - at[1]]; for (const [v, from, lo, hi] of [[d[0], at[0], n.left, W - n.right], [d[1], at[1], n.top, h - n.bottom]]) { if (v > 0) f = Math.min(f, (hi - from) / v); if (v < 0) f = Math.min(f, (lo - from) / v); } return Math.max(0, f); };
    const a = part(e), b = back ? part(back) : 0, long = (q, f) => f * Math.hypot(q[0] - at[0], q[1] - at[1]), [q, f, way] = back && long(back, b) > long(e, a) ? [back, b, -1] : [e, a, 1], keep_ = Math.max(f, Math.min(1, 26 / Math.max(1, Math.hypot(q[0] - at[0], q[1] - at[1])))); return [[at[0] + (q[0] - at[0]) * keep_, at[1] + (q[1] - at[1]) * keep_], way];
  }
  function placeLight() {
    const A = lightAt(), L = lensNow(), a = spot(A.at, L), b0 = spot(A.aim, L), b = a && b0 ? within(a, b0)[0] : b0;
    for (const x of grips) { if (x.kind === 'ray') { for (const l of [x.line, x.halo]) { l.style.display = a && b ? '' : 'none'; if (a && b) { l.setAttribute('x1', a[0]); l.setAttribute('y1', a[1]); l.setAttribute('x2', b[0]); l.setAttribute('y2', b[1]); } } continue; } const p = x.part === 'aim' ? b : a; x.g.style.display = p ? '' : 'none'; if (p) for (const d of [x.dot, x.hit]) { d.setAttribute('cx', p[0]); d.setAttribute('cy', p[1]); } }
  }
  function place() {
    if (grips.length && !sel.object && sel.light && data.scene.lights[sel.light]) return placeLight(); if (!grips.length || !sel.object || !data.scene.objects[sel.object]) return; const L = lensNow(), m = placeOf(data.scene, sel.object), c = [m[12], m[13], m[14]], at = spot(c, L), R = 84 * perDot(c), put = (l, a, b) => { l.setAttribute('x1', a[0]); l.setAttribute('y1', a[1]); l.setAttribute('x2', b[0]); l.setAttribute('y2', b[1]); };
    const dotAt = (d, p, s) => { if (d.tagName === 'rect') { d.setAttribute('x', p[0] - s); d.setAttribute('y', p[1] - s); } else { d.setAttribute('cx', p[0]); d.setAttribute('cy', p[1]); } };
    const obj = data.scene.objects[sel.object], pieces = obj.kind === 'curve' && opts.curveOf ? opts.curveOf(obj).map((l) => l.map((p) => spot(apply(m, p), L))) : null, t = obj.transform;
    for (const x of grips) {
      if (x.kind === 'arm' || x.kind === 'curve') { if (!pieces?.[x.i]) continue; if (x.kind === 'arm') { const a = pieces[x.i][x.from], b = pieces[x.i][x.to]; if (a && b) { put(x.line, a, b); put(x.halo, a, b); } } else { const p = pieces[x.i][x.k]; x.g.style.display = p ? '' : 'none'; if (p) { dotAt(x.dot, p, 6); dotAt(x.hit, p, 0); } } continue; }
      x.g.style.display = at ? '' : 'none'; if (!at) continue; const k = AXES.indexOf(x.a);
      if (k >= 0) { const v = x.kind === 'move' ? t.t[k] : x.kind === 'turn' ? t.r[k] : t.s[k]; x.g.setAttribute('aria-valuenow', v); x.g.setAttribute('aria-valuetext', opts.words ? opts.words(x.kind, v) : String(v)); }
      if (x.kind === 'turn') {
        const n = axisOf(x.a), u = norm(cross(Math.abs(n[1]) < .9 ? [0, 1, 0] : [1, 0, 0], n)), v = cross(n, u), way = norm(sub(cam.get().eye, c)); let d = '', open = false, mark = null, far = -Infinity;
        for (let i = 0; i <= 64; i++) { const a = i / 32 * Math.PI, dir = add(mul(u, Math.cos(a)), mul(v, Math.sin(a))), f = dot(dir, way), p = spot(add(c, mul(dir, R)), L); if (f < -.12 || !p) { open = false; continue; } d += (open ? 'L' : 'M') + p[0].toFixed(1) + ' ' + p[1].toFixed(1); open = true; const s = f * .4 + dot(dir, [.5, .6, .62]) - (inside(p) ? 0 : 9); if (s > far) { far = s; mark = p; } }
        for (const l of [x.halo, x.line, x.wide]) l.setAttribute('d', d); if (mark) { dotAt(x.dot, mark, 6.5); x.text.setAttribute('x', mark[0]); x.text.setAttribute('y', mark[1] - 16); }
      } else if (x.a.dir) { const n = axisOf(x.a); let e = spot(add(c, mul(n, R)), L); if (!e) continue; if (held) { if (x.way < 0) e = spot(add(c, mul(n, -R)), L) || e; } else [e, x.way] = within(at, e, spot(add(c, mul(n, -R)), L)); for (const l of [x.halo, x.line, x.wide]) put(l, at, e); dotAt(x.dot, e, 6.5); const s = norm([e[0] - at[0], e[1] - at[1], 0]); x.text.setAttribute('x', e[0] + s[0] * 17); x.text.setAttribute('y', e[1] + s[1] * 17); }
      else { for (const l of [x.halo, x.line, x.wide]) put(l, at, at); dotAt(x.dot, at, 8); }
    }
  }
  const snapTo = (v, step, e) => (o.snap !== !!(e && (e.ctrlKey || e.metaKey))) ? Math.round(v / step) * step : v, tidy = (v) => { const r = Math.round(v * 1e5) / 1e5; return r === 0 ? 0 : r; };
  const intoParent = (id) => invert(data.scene.objects[id].parent ? placeOf(data.scene, data.scene.objects[id].parent) : identity()) || identity();
  // How far a thing reaches along one of its own axes
  function span(id, k) { const it = data.parts.find((p) => p.id === id && p.mesh); if (!it) return null; let a = Infinity, b = -Infinity; const q = it.mesh.pos; for (let i = k; i < q.length; i += 3) { if (q[i] < a) a = q[i]; if (q[i] > b) b = q[i]; } return a < b ? [a, b] : null; }
  function grab(e, x) {
    if (e.button > 0 || held) return; e.preventDefault(); e.stopPropagation(); if (x.at) x.g.focus({preventScroll: true}); else x.g.focus(); x.g.setPointerCapture(e.pointerId); side = compare() && here(e)[0] >= w / 2 ? 1 : 0; const id = sel.object, obj = data.scene.objects[id], T = structuredClone(obj.transform), M = placeOf(data.scene, id), c = [M[12], M[13], M[14]], start = here(e), r0 = rayAt(...start), inv = intoParent(id), R = 84 * perDot(c);
    const n = x.a?.dir ? axisOf(x.a) : null, k = AXES.indexOf(x.a), look = norm(sub(cam.get().target, cam.get().eye));
    const along = (r) => { const q = sub(r.o, c), b = dot(n, r.d), d = 1 - b * b; return d < 1e-4 ? null : (dot(q, n) - b * dot(q, r.d)) / d; }, onPlane = (r, p, normal) => { const d = dot(r.d, normal); return Math.abs(d) < 1e-3 ? null : add(r.o, mul(r.d, dot(sub(p, r.o), normal) / d)); };
    const s0 = n && x.kind !== 'turn' ? along(r0) : 0, grabbed = x.at || c, floor = x.kind === 'move' && !n && Math.abs(look[1]) > .15, p0 = x.kind === 'curve' ? null : onPlane(r0, x.kind === 'turn' ? c : grabbed, x.kind === 'turn' ? n : look), f0 = floor && onPlane(r0, grabbed, [0, 1, 0]), pieces = x.kind === 'curve' ? opts.curveOf(obj) : null, q0 = pieces && apply(M, pieces[x.i][x.k]), hit0 = q0 && onPlane(r0, q0, look), Minv = pieces && invert(M), edge = x.kind === 'turn' && Math.abs(dot(look, n)) < .2;
    let last = null, moved = false;
    const go = (ev) => {
      const p = here(ev); if (!moved && Math.hypot(p[0] - start[0], p[1] - start[1]) < 3) return; moved = true; const r = rayAt(...p); touch();
      if (x.kind === 'curve') { const q = onPlane(r, q0, look); if (!q) return; last = {index: x.i, handle: x.k, to: apply(Minv, add(q0, sub(q, hit0))).map(tidy)}; on('curve', {id, ...last, done: false}); return; }
      const t = structuredClone(T);
      if (x.kind === 'move') { let by; if (n) { const s = along(r); if (s == null || s0 == null) return; by = mul(applyDir(inv, n), snapTo(s - s0, o.step.move, ev)); } else { const flat_ = f0 && !ev.altKey, q = onPlane(r, grabbed, flat_ ? [0, 1, 0] : look); if (!q || flat_ && dot(sub(q, r.o), r.d) <= 0) return; let d = sub(q, flat_ ? f0 : p0); if (!f0 && !ev.altKey && Math.abs(look[1]) <= .15) { /* seen almost from the side: up and down on the screen is away and nearer */ const c = cam.get(), ahead = norm([look[0], 0, look[2]]), side = norm(cross(ahead, [0, 1, 0])); d = add(mul(side, dot(d, side)), mul(ahead, dot(d, c.up) * 3)); } by = applyDir(inv, d).map((v) => snapTo(v, o.step.move, ev)); } t.t = T.t.map((v, i) => tidy(v + by[i])); }
      else if (x.kind === 'size') { if (n) { const s = along(r); if (s == null) return; const f = snapTo(clamp(1 + (x.way || 1) * (s - s0) / R, .05, 100), o.step.size, ev) || o.step.size; t.s[k] = tidy(T.s[k] * f); const b = ev.altKey ? null : span(id, k); if (b) { const keep = (x.way || 1) > 0 ? b[0] : b[1], R0 = compose([0, 0, 0], T.r.map((a) => a * RAD)), axis = [0, 0, 0]; axis[k] = 1; t.t = add(T.t, mul(applyDir(R0, axis), keep * (T.s[k] - t.s[k]))).map(tidy); } } else { const f = snapTo(clamp(1 + (p[0] - start[0] - p[1] + start[1]) / 120, .05, 100), o.step.size, ev) || o.step.size; t.s = T.s.map((v) => tidy(v * f)); } }
      else { let a; if (edge) a = (p[0] - start[0] - (p[1] - start[1])) / 90; else { const q = onPlane(r, c, n); if (!q || !p0) return; const A = sub(p0, c), B = sub(q, c); a = Math.atan2(dot(cross(A, B), n), dot(A, B)); } t.r = turned(T.r, k, snapTo(a / RAD, o.step.turn, ev)); }
      last = t; on('edit', {id, transform: t, done: false});
    };
    letGo(e, x.g, go, (up_) => { const ok = up_ && moved && last; on(x.kind === 'curve' ? 'curve' : 'edit', x.kind === 'curve' ? {id, ...(last || {}), done: true, cancelled: !ok} : {id, transform: last, done: true, cancelled: !ok}); if (x.at && !moved && up_) on('pick', {hit: gl.pick(...start), at: start, add: false}); });
  }
  // Turning about one axis of the parent, written back as X, Y, Z in degrees
  function turned(r, k, by) { if (r.filter((v, i) => i !== k && Math.abs(v) > 1e-9).length === 0) { const q = [...r]; q[k] = tidy(q[k] + by); return q; } const axis = [0, 0, 0]; axis[k] = 1; return turnsOf(multiply(quatMatrix(quatAxis(axis, by * RAD)), compose([0, 0, 0], r.map((a) => a * RAD)))).map(tidy); }
  const WAY = {ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1};
  function nudge(e, a) {
    const w_ = WAY[e.key]; if (!w_ || e.metaKey || e.ctrlKey) return; e.preventDefault(); e.stopPropagation(); const id = sel.object, t = structuredClone(data.scene.objects[id].transform), k = AXES.indexOf(a), far = e.shiftKey ? 10 : 1;
    if (o.tool === 'move') { if (k >= 0) t.t[k] = tidy(t.t[k] + w_ * far * o.step.move); else { const i = e.key === 'ArrowUp' || e.key === 'ArrowDown' ? 1 : 0; t.t[i] = tidy(t.t[i] + w_ * far * o.step.move); } } else if (o.tool === 'turn') t.r = turned(t.r, k, w_ * (e.shiftKey ? 45 : o.snap ? o.step.turn : 1)); else for (const i of k >= 0 ? [k] : [0, 1, 2]) t.s[i] = tidy(Math.max(.01, t.s[i] + w_ * far * o.step.size / 2));
    on('edit', {id, transform: t, done: true, key: true});
  }
  function nudgeCurve(e, x) {
    const c = cam.get(), z = norm(sub(c.eye, c.target)), right = norm(cross(c.up, z)), up = cross(z, right), d = {ArrowRight: right, ArrowLeft: mul(right, -1), ArrowUp: up, ArrowDown: mul(up, -1)}[e.key]; if (!d || e.metaKey || e.ctrlKey) return; e.preventDefault(); e.stopPropagation();
    const id = sel.object, M = placeOf(data.scene, id), p = apply(M, opts.curveOf(data.scene.objects[id])[x.i][x.k]); on('curve', {id, index: x.i, handle: x.k, to: apply(invert(M), add(p, mul(d, (e.shiftKey ? 5 : 1) * .01))).map(tidy), done: true, key: true});
  }

  // ---- Looking around: one finger or button turns, two fingers or the other button shift, wheel or pinch goes closer
  let hovered = 0; const fingers = new Map(); let travel = 0, downAt = null, spread = null;
  const pair = () => { const [a, b] = [...fingers.values()]; return {x: (a[0] + b[0]) / 2, y: (a[1] + b[1]) / 2, d: Math.hypot(a[0] - b[0], a[1] - b[1]), a: Math.atan2(b[1] - a[1], b[0] - a[0])}; };
  const mine = (p) => { if (o.tool !== 'move' || !sel.object || o.pixel) return null; const q = gl.pick(...p); return q && (q.object === sel.object || (sel.also || []).includes(q.object)) ? q : null; };
  const down = (e) => { if (held) return; if (!fingers.size && !e.button && !e.shiftKey && !e.altKey) { const q = mine(here(e)); if (q) return grab(e, {kind: 'move', a: {dir: null}, g: stage, at: q.point}); } stage.focus({preventScroll: true}); stage.setPointerCapture(e.pointerId); fingers.set(e.pointerId, here(e)); if (fingers.size === 1) { travel = 0; downAt = here(e); } else { travel = 99; spread = pair(); } };
  const move = (e) => {
    if (globalThis.devicePixelRatio !== density) denser();
    if (!fingers.has(e.pointerId)) { if (o.pixel) on('pixel', {at: here(e), hover: true}); else if (o.tool === 'move' && sel.object && !held && performance.now() - hovered > 60) { hovered = performance.now(); stage.style.cursor = mine(here(e)) ? 'move' : ''; } return; } const was = fingers.get(e.pointerId), p = here(e), dx = p[0] - was[0], dy = p[1] - was[1]; fingers.set(e.pointerId, p); travel += Math.abs(dx) + Math.abs(dy); if (travel < 4) return;
    if (fingers.size >= 2) { const n = pair(); cam.zoom(spread.d / Math.max(8, n.d)); cam.pan((n.x - spread.x) / h, (n.y - spread.y) / h); const a = Math.atan2(Math.sin(n.a - spread.a), Math.cos(n.a - spread.a)); if (Math.abs(a) > .004) cam.roll(-a); spread = n; }
    else if (e.altKey) cam.roll(dx * .006); else if (e.shiftKey || e.buttons & 6) cam.pan(dx / h, dy / h); else cam.orbit(-dx * .0075, dy * .0075);
    looked();
  };
  const up = (e) => { if (!fingers.delete(e.pointerId)) return; if (fingers.size >= 2) spread = pair(); if (e.type === 'pointerup' && travel < 4 && e.button === 0 && !fingers.size) { const p = here(e); if (o.pixel) on('pixel', {at: p}); else on('pick', {hit: gl.pick(...p), at: p, add: e.shiftKey || e.metaKey || e.ctrlKey}); } else if (!fingers.size) on('camera', {done: true}); };
  const free = () => { if (doc.activeElement === stage) return true; for (let x = el.parentElement; x; x = x.parentElement) if (x.scrollHeight > x.clientHeight + 1 && /auto|scroll/.test(getComputedStyle(x).overflowY)) return false; return doc.documentElement.scrollHeight <= innerHeight + 1; };
  const wheel = (e) => { if (!e.ctrlKey && !e.metaKey && !free()) return; e.preventDefault(); const k = e.deltaMode === 1 ? 16 : 1; cam.zoom(Math.exp(clamp(e.deltaY * k, -240, 240) * (e.ctrlKey ? .01 : .0016))); looked(); };
  function looked() { touch(); on('camera', {done: false}); }
  const key = (e) => {
    if (e.metaKey || e.ctrlKey) return; const s = e.shiftKey, a = {ArrowLeft: () => s ? cam.pan(.05, 0) : cam.orbit(-.09, 0), ArrowRight: () => s ? cam.pan(-.05, 0) : cam.orbit(.09, 0), ArrowUp: () => s ? cam.pan(0, .05) : cam.orbit(0, .09), ArrowDown: () => s ? cam.pan(0, -.05) : cam.orbit(0, -.09), '+': () => cam.zoom(.88), '=': () => cam.zoom(.88), '-': () => cam.zoom(1.14), '_': () => cam.zoom(1.14), '[': () => cam.roll(-.09), ']': () => cam.roll(.09)}[e.key];
    if (a) { e.preventDefault(); a(); looked(); } else if (e.key === 'Enter') { e.preventDefault(); on('pick', {hit: gl.pick((compare() ? w / 4 : w / 2), h / 2), at: [w / 2, h / 2]}); }
  };
  const handlers = [['pointerdown', down], ['pointermove', move], ['pointerup', up], ['pointercancel', up], ['keydown', key], ['contextmenu', (e) => e.preventDefault()]]; for (const [n, f] of handlers) stage.addEventListener(n, f); for (const n of [stage, over]) n.addEventListener('wheel', wheel, {passive: false}); over.addEventListener('contextmenu', (e) => e.preventDefault());   // also over a handle
  const size = new ResizeObserver(() => { const r = el.getBoundingClientRect(); w = Math.max(1, Math.round(el.clientWidth || r.width)); h = Math.max(1, Math.round(el.clientHeight || r.height)); over.setAttribute('viewBox', `0 0 ${w} ${h}`); if (over.querySelector('.sc-aim')) aim(); request(); }); size.observe(el);
  // Another screen, or the zoom of the page: as many dots as it has now
  let dots = null, density = 0; const denser = () => { density = globalThis.devicePixelRatio; dots?.removeEventListener('change', denser); dots = matchMedia(`(resolution: ${globalThis.devicePixelRatio || 1}dppx)`); dots.addEventListener('change', denser); request(); }; denser();
  const watch = new IntersectionObserver((l) => { seen = l.at(-1).isIntersecting; if (seen) request(); else if (raf) { cancelAnimationFrame(raf); raf = 0; dirty = true; } }); watch.observe(el);
  const hide = () => { if (doc.hidden) { if (raf) { cancelAnimationFrame(raf); raf = 0; dirty = true; } } else request(); }; doc.addEventListener('visibilitychange', hide);
  { const r = el.getBoundingClientRect(); w = Math.max(1, Math.round(r.width)); h = Math.max(1, Math.round(r.height)); over.setAttribute('viewBox', `0 0 ${w} ${h}`); }

  return {
    canvas: stage, get renderer() { return gl; }, get flat() { return !!gl.flat; }, get why() { return why; }, options: o,
    show(next) { if (weak && next.time != null && next.time !== data.time) { moving = performance.now(); clearTimeout(still); still = setTimeout(() => request(), 260); } data = {...data, ...next}; stale = true; tracer?.reset?.(); if (sel.object && !data.scene.objects[sel.object]) sel = {object: null}; request(); },
    select(next) { held?.cancel(); sel = {object: null, face: null, ...next}; build(); request(); },
    set(next) { if ('tool' in next || 'mode' in next) held?.cancel(); Object.assign(o, next); if ('quality' in next) gl.setQuality(o.quality); if ('tool' in next || 'mode' in next) { build(); stage.style.cursor = ''; } tracer?.reset?.(); request(); },
    setMarks(list) { marks = list || []; request(); },
    /** Whether the middle of the selected thing, where its handles sit, can be reached. */
    reachable() { const c = sel.object && data.scene.objects[sel.object]; if (!c) return true; if (o.tool === 'select') { if (c.kind !== 'curve' || !opts.curveOf) return true; const M = placeOf(data.scene, sel.object); return opts.curveOf(c).flat().every((q) => { const p = spot(apply(M, q)); return p && inside(p, 4); }); } const m = placeOf(data.scene, sel.object), p = spot([m[12], m[13], m[14]]); return !!p && inside(p); },
    rebuildHandles: build, request, placeHandles: place,
    /** Draws what is due at once, in this turn: nobody sees it when something else is drawn right after. copy() → a canvas with it, to be laid over what comes next. */
    draw() { if (closed) return; cancelAnimationFrame(raf); raf = 0; dirty = true; frame(); },
    copy() { this.draw(); const c = doc.createElement('canvas'); c.width = stage.width; c.height = stage.height; c.getContext('2d')?.drawImage(plainOne || stage, 0, 0); return c; },
    camera: () => cam.get(), setCamera(c) { cam.set(c); touch(); }, orbit(a, b) { cam.orbit(a, b); looked(); }, roll(a) { cam.roll(a); looked(); }, zoom(k) { cam.zoom(k); looked(); }, pan(a, b) { cam.pan(a, b); looked(); },
    /** Shows the whole box as large as fits between what lies over the picture. A thing that is already whole in it is never shown smaller. */
    frame(box) { const c = cam.get(), W = compare() ? w / 2 : w, n = o.inset, t = Math.tan(open() / 2), a = aspect(), side = (v, all) => Math.max(.2, 1 - 2 * v / all) * .92, was = cam.away(), whole = [0, 1, 2, 3, 4, 5, 6, 7].every((i) => { const p = spot([0, 1, 2].map((k) => (i >> k & 1 ? box.max : box.min)[k])); return p && inside(p, 4); }); cam.frame(box, [t * a * side(n.left, W), t * a * side(n.right, W), t * side(n.top, h), t * side(n.bottom, h)]); if (whole && cam.away() > was) cam.set(c); looked(); }, reset(c) { cam.set(c || home); looked(); },
    spot, pick: (x, y) => gl.pick(x, y), pickPoint: (x, y) => gl.pickPoint ? gl.pickPoint(x, y) : null, readPixel: (x, y, r) => gl.readPixel(x, y, {radius: r}), capture(c = {}) { if (!gl.flat) { give(data.parts, data.materials, data.textures, data.env); gl.render(rad(), options({outline: null, face: null, lines: []})); } const out = gl.capture({...c, options: {outline: null, face: null, lines: [], aa: 'supersample'}}); stale = true; request(); return namesInto(out, c); },
    stats() { const t = [...times].sort((a, b) => a - b), at = (p) => t.length ? t[Math.min(t.length - 1, Math.floor(t.length * p))] : null; return {...gl.stats(), median: at(.5), p95: at(.95), trace: tracer && o.trace ? tracer.stats() : null, traceNote}; }, capabilities: () => gl.capabilities(),
    visible: () => seen && !doc.hidden, moving: fast, size: () => [w, h],
    close() { if (closed) return; held?.cancel(); closed = true; dots?.removeEventListener('change', denser); clearTimeout(still); if (raf) cancelAnimationFrame(raf); size.disconnect(); watch.disconnect(); doc.removeEventListener('visibilitychange', hide); tracer?.dispose?.(); clearTimeout(waitForChip); main?.dispose(); gl.dispose(); plainOne?.remove(); stage.remove(); over.remove(); },
  };
}
