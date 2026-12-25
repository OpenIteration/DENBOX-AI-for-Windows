// Denbo, alive: puts his mind and his picture together. One part for the Mac app, the Windows app and the website.
// It knows nothing about any of them: it gets a canvas, the bytes of denbo.glb and lines to say. It listens to nothing, loads nothing and keeps nothing.
import { readModel } from './model.mjs';
import { createView, lens, project } from './view.mjs';
import { createMind } from './mind.mjs';
export { ACTS } from './mind.mjs';

/** Gives back null where WebGL2 is missing; then the drawing simply stays.
 *  options: lines, told (a Set that remembers what he said, for a page that makes him anew), place ('app' or 'website'), talk, lively (1 lively, less is calmer), night (true on a dark ground), camera (see view.mjs), still (degrees: begin exactly like a still picture turned that far), busy,
 *  onLine({text, gesture, seconds, ask}) and onLine(null) when it ends, onEvent(name, asked),
 *  onAct(name, speed, asked) when a gesture begins (asked: a person caused it just now; sounds belong only to those), onLost(), and eyelid: false leaves out the lid behind his window; then the light itself closes. */
export function createDenbo(canvas, bytes, options = {}) {
  const model = readModel(bytes), o = { camera: undefined, night: false, onLost: () => {}, ...options }, view = createView(canvas, model, o.camera);
  if (!view) return null;
  const mind = createMind(model, options); let live = false, gone = false, wait = 0, ask = 0, last = 0, was = null, pictures = 0;
  const lost = (e) => { e.preventDefault(); if (gone) return; stop(); o.onLost(); };
  canvas.addEventListener('webglcontextlost', lost);
  // At most 30 pictures a second, fewer while he sleeps or keeps in the background. A timer waits for the next one, so nothing runs in between.
  const pace = () => (mind.options.busy ? 1000 / 12 : mind.state().asleep ? 1000 / 15 : 1000 / 30);
  const soon = () => { wait = setTimeout(() => { ask = requestAnimationFrame(tick); }, pace() - 4.5); };
  function tick(now) { if (!live) return; const dt = Math.min(0.1, (now - last) / 1000); last = now; try { frame(dt); if (live) soon(); } catch (e) { stop(); o.onLost(e); } }
  function frame(dt) { view.draw(mind.step(dt), o.night ? 1 : 0); pictures++; }
  function start() { if (live || gone) return; live = true; last = performance.now(); ask = requestAnimationFrame(tick); }
  function pause() { live = false; clearTimeout(wait); cancelAnimationFrame(ask); }
  function stop() { if (gone) return; pause(); gone = true; canvas.removeEventListener('webglcontextlost', lost); view.free(); }
  /** From a place in the picture (0 to 1 from the left and from the top, also outside of it) to his own units, from the middle of his body. */
  const place = (u, v) => { const { eye } = lens(canvas.width / canvas.height, o.camera), [a, b] = project(eye, [0, 2.5, 0]), [c, d] = project(eye, [1, 3.5, 0]); return [(u - a) / (c - a), (v - b) / (d - b)]; };
  const told = (name) => (...at) => { if (live || o.byHand) return mind[name](...at); return undefined; };
  return {
    start, pause, resume: start, stop, frame, pictures: () => pictures, running: () => live,
    /** The first time he is shown: true lets him unfold from his cube before he waves. */
    hello: (first) => mind.hello(first), back: told('back'), unfold: () => told('unfold')() ?? false,
    /** The pointer or a finger, 0 to 1 in the picture. ms: a time stamp, to know how fast it goes. */
    pointer(u, v, ms = performance.now()) { const [x, y] = place(u, v), dt = was ? Math.max(4, ms - was[2]) : 1e9, speed = was ? Math.hypot(x - was[0], y - was[1]) / dt * 1000 : 0; was = [x, y, ms]; told('pointer')(x, y, speed); },
    leave() { was = null; told('leave')(); },
    /** press gives back what was touched ('' for nothing), touches does the same without doing anything. */
    press: (u, v) => told('press')(...place(u, v)) ?? '', release: told('release'), touches: (u, v) => mind.zone(...place(u, v)), elsewhere: (u, v) => told('elsewhere')(...place(u, v)),
    scroll: told('scroll'), key: told('key'),
    /** Where the message box and the progress line are, 0 to 1 in the picture, or null. */
    text: (at) => mind.text(at && place(...at)), bar: (at) => mind.bar(at && place(...at)),
    does: (what) => mind.does(what), play: (name, side) => mind.play(name, side), say: (line) => mind.say(line), clicked: () => mind.clicked(),
    set(change) { Object.assign(o, change); mind.set(change); }, state: () => mind.state(), mind, model,
  };
}
