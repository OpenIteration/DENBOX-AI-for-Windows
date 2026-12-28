// The story of a project on a stage of its own, over whatever is open: its files arrive, one fact finds its place, the documents open, what changed, and the versions before.
// It is told by tale.mjs from what the project shows; here are the picture, the words and the controls. Nothing is asked of the app and nothing is kept, so it can change nothing.
import {createRenderer} from './gl.mjs';
import {createPost} from './post.mjs';
import {createFlat} from './view.mjs';
import {environment} from './looks.mjs';
import {prepare, teller} from './tale.mjs';
import {icon} from './icons.mjs';

const NS = 'http://www.w3.org/2000/svg', clock = (s) => Math.floor(s / 60) + ':' + String(Math.floor(s % 60)).padStart(2, '0');
/** Fills root. project: see tale.mjs. host: {tone: 'night' | 'day', reduced(): nothing glides, light: fewer dots and no glow, flat: without WebGL, over(): the person wants to go back}.
 *  → {ready: a promise, false when it was closed before, focus(), close(), story, teller}. Escape is the host's: only it knows what lies under this. */
export function openStory(root, project, {tone = 'night', reduced = () => false, light = false, flat = false, over = () => {}} = {}) {
  const doc = root.ownerDocument, stop = new AbortController(); let closed = false, told = null, tell = null, gl = null, leaving = 0, touched = false, raf = 0, wide = [1, 1], last = null, chapter = null, cube = null, lost = false;
  const h = (tag, props = {}, ...kids) => { const e = doc.createElement(tag); for (const [k, v] of Object.entries(props)) { if (v == null || v === false) continue; if (k === 'class') e.className = v; else if (k === 'text') e.textContent = v; else if (k === 'on') for (const [n, f] of Object.entries(v)) e.addEventListener(n, f); else e.setAttribute(k, v === true ? '' : v); } e.append(...kids.filter(Boolean)); return e; };
  const face = (b, name, words) => { const v = doc.createElementNS(NS, 'svg'); v.setAttribute('class', 'sc-icon'); v.setAttribute('viewBox', '0 0 24 24'); v.setAttribute('aria-hidden', 'true'); for (const d of icon(name)) { const p = doc.createElementNS(NS, 'path'); p.setAttribute('d', d); v.append(p); } b.replaceChildren(v); b.setAttribute('aria-label', words); b.title = words; };
  const button = (k, name, words, run) => { const b = h('button', {type: 'button', class: 'sc-button sc-icononly', 'data-k': k, on: {click: run}}); face(b, name, words); return b; };
  let canvas = h('canvas', {class: 'sc-storypicture', role: 'img', 'aria-label': 'The story of ' + (project.title || 'the project')});
  const title = h('h2', {text: 'The story of ' + (project.title || 'the project')}), say = h('p', {text: 'Laying out the pages…'}), words = h('div', {class: 'sc-storywords', role: 'status', 'aria-live': 'polite'}, title, say);
  const before = button('storyback', 'step-back', 'Part before', () => step(-1)), go = button('storyplay', 'pause', 'Pause', () => playing() ? tell.pause() : again()), after = button('storynext', 'step', 'Next part', () => step(1));
  const range = h('input', {type: 'range', min: 0, max: 1, step: .01, value: 0, 'aria-label': 'Time in the story', 'data-k': 'storytime'}), marks = h('div', {class: 'sc-storymarks', 'aria-hidden': 'true'}), line = h('div', {class: 'sc-storyline'}, marks, range), when = h('span', {class: 'sc-storywhen', 'aria-hidden': 'true'});
  const skip = h('button', {type: 'button', class: 'sc-button', 'data-k': 'storyskip', text: 'Skip', on: {click: () => over()}}), bar = h('div', {class: 'sc-storybar', role: 'group', 'aria-label': 'The story'}, before, go, after, line, when, skip);
  const box = h('div', {class: 'sc-root sc-story sc-' + tone}, canvas, words, bar); root.replaceChildren(box); const parts = [before, go, after, range]; parts.forEach((b) => { b.disabled = true; });
  const playing = () => !!tell && tell.running && tell.way === 1, stay = () => { clearTimeout(leaving); leaving = 0; };
  function again() { stay(); if (tell.t >= told.length - .01) { tell.stop(); begin(0); if (reduced()) return tell.to(told.chapters[0].rest); } if (!reduced()) tell.way = 1; tell.play(); buttons(); }
  function step(dir) { stay(); tell.way = 0; const all = told.chapters, i = all.indexOf(tell.chapter), to = dir > 0 ? all[Math.min(all.length - 1, i + 1)] : tell.t - all[i].t > 1.2 ? all[i] : all[Math.max(0, i - 1)]; tell.to(dir > 0 ? to.id : reduced() ? to.rest : to.t); buttons(); }
  function begin(t) {
    tell = teller(told, (x, {moving, sharp, rich}) => {
      last = {x, sharp, rich, moving}; if (closed) return; paint(); if (Math.abs(range.value - x) > .02 && !range.matches(':active') || !moving) range.value = x; when.textContent = clock(x) + ' / ' + clock(told.length); range.style.setProperty('--sc-done', x / told.length * 100 + '%');
      const c = [...told.chapters].reverse().find((q) => x >= q.t - 1e-6) || told.chapters[0]; if (c !== chapter) { chapter = c; title.textContent = c.title; say.textContent = c.say; range.setAttribute('aria-valuetext', c.title); marks.childNodes.forEach((m, i) => m.toggleAttribute('data-on', told.chapters[i] === c)); }
      if (!moving) { const ended = tell?.way === 1 && x >= told.length - .01; if (tell) tell.way = 0; buttons(); if (ended && !touched && !reduced()) leaving = setTimeout(() => over(), 1700); }
    }, {t, reduced}); tell.way = 0;
  }
  function buttons() { const on = playing(), had = go.dataset.on; if (String(on) !== had) { go.dataset.on = on; face(go, on ? 'pause' : 'play', on ? 'Pause' : tell.t >= told.length - .01 ? 'Play again' : 'Play'); } before.setAttribute('aria-disabled', tell.t <= .01); after.setAttribute('aria-disabled', tell.t >= told.length - .01); }
  function paint() {
    if (closed || !gl || !last || lost || doc.hidden) return; const [w, h_] = wide, d = globalThis.devicePixelRatio || 1, L = told.look, q = told.build(last.x, {aspect: w / h_});
    gl.resize(w, h_, Math.min(light || last.moving ? 1.5 : 2, d) * (light ? .8 : 1) * (last.sharp || 1));
    gl.setScene(q.items, q.materials, told.textures, {cube, sky: cube?.sky, intensity: L.brightness, lights: q.lights});
    gl.render(q.camera, {mode: 'solid', aa: light ? 'off' : 'msaa', background: [...L.backdrop, 1], exposure: L.exposure, shadows: true, effects: !light, time: last.x, post: light ? null : {bloom: .18 * L.bloom, grain: .24 * L.grain, focus: null}, ...told.options, fx: light || !last.rich ? null : told.options.fx || null});
  }
  // The hand on the time: it leads in both directions, and the story stays where it was let go
  range.addEventListener('input', () => { if (!tell) return; stay(); tell.way = 0; tell.hold(+range.value); buttons(); });
  range.addEventListener('keydown', (e) => { const by = {ArrowLeft: -.5, ArrowDown: -.5, ArrowRight: .5, ArrowUp: .5, PageDown: -2, PageUp: 2}[e.key]; if (!by || !tell) return; e.preventDefault(); stay(); tell.way = 0; tell.to(Math.min(told.length, Math.max(0, tell.t + by))); buttons(); });
  const touch = (e) => { if (e.type === 'keydown' && e.key === 'Escape') return; touched = true; stay(); }; box.addEventListener('pointerdown', touch, true); box.addEventListener('keydown', touch, true);
  box.addEventListener('keydown', (e) => { if (e.key === ' ' && tell && e.target !== go && !e.target.closest('button')) { e.preventDefault(); go.click(); } });
  const seen = () => { tell?.visible(!doc.hidden); if (!doc.hidden) paint(); }; doc.addEventListener('visibilitychange', seen);
  const sizes = new ResizeObserver(() => { const r = canvas.getBoundingClientRect(); wide = [Math.max(1, box.clientWidth), Math.max(1, box.clientHeight)]; if (!r.width) return; if (!raf && told) raf = requestAnimationFrame(() => { raf = 0; if (last && !last.moving) paint(); }); }); sizes.observe(box);
  function make() {
    try { gl = flat ? null : createRenderer(canvas, {post: createPost, lost: () => { lost = true; }, restored: () => { lost = false; paint(); }}); } catch { gl = null; }
    if (!gl) { const c = canvas.cloneNode(false); canvas.replaceWith(c); canvas = c; gl = createFlat(c); }
  }
  const ready = (async () => {
    // The pages are drawn one by one, so that the way in and the way out stay quick
    try { told = await prepare(project, {make: (w, h_) => { const c = doc.createElement('canvas'); c.width = w; c.height = h_; return c; }, tone, signal: stop.signal}); } catch (e) { if (closed) return false; throw e; }
    if (closed) return false; cube = environment(told.look.environment, 128); wide = [Math.max(1, box.clientWidth), Math.max(1, box.clientHeight)]; make(); range.max = told.length; marks.replaceChildren(...told.chapters.map((c) => { const m = h('i'); m.style.left = c.t / told.length * 100 + '%'; return m; }));
    // Every part once, unseen: then no moving picture waits for its shapes, pictures and shaders
    for (const c of told.chapters) { last = {x: c.rest, sharp: 1, rich: true, moving: true}; paint(); await new Promise((f) => setTimeout(f)); if (closed) return false; }
    begin(0); last = {x: 0, sharp: 1, rich: true, moving: false}; tell.to(0); if (reduced()) tell.to(told.chapters[0].rest); parts.forEach((b) => { b.disabled = false; }); box.classList.add('sc-told'); if (doc.activeElement === skip || !box.contains(doc.activeElement)) go.focus({preventScroll: true}); buttons(); if (!reduced()) { tell.way = 1; tell.play(); buttons(); } return true;
  })();
  return {ready, focus: () => (go.disabled ? skip : go).focus({preventScroll: true}), get story() { return told; }, get teller() { return tell; }, close() { if (closed) return; closed = true; stop.abort(); stay(); tell?.stop(); if (raf) cancelAnimationFrame(raf); sizes.disconnect(); doc.removeEventListener('visibilitychange', seen); }, dispose() { this.close(); gl?.dispose(); gl = null; root.replaceChildren(); }};
}
