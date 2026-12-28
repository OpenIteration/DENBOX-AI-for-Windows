// Time in a scene. The saved scene holds the keys; a moment is always worked out from them again, so going back gives the very same picture.
import { sampleTrack, sceneAt, EASES } from './model.mjs';

/** The kinds of easing, each for the stretch after its key. */
export const eases = EASES;
/** The value of a track {keys:[{t, v, ease}]} at t: exact at the keys, held before the first and after the last. */
export const sample = (track, t) => sampleTrack(track, t);
/** The scene at t seconds, as a new scene. The saved one is never changed. */
export const at = (scene, t) => sceneAt(scene, t);
/** The time of a frame, and the frame of a time. Counted from the frame number, so no error adds up. The last frame is the very end, also when the length is not a whole number of frames. */
const lastFrame = scene => Math.ceil(scene.anim.length * scene.anim.fps - 1e-6);
export const timeOf = (scene, frame) => Math.min(scene.anim.length, Math.max(0, frame / scene.anim.fps));
export const frameOf = (scene, t) => t >= scene.anim.length - 1e-9 ? lastFrame(scene) : Math.min(lastFrame(scene), Math.round(Math.max(0, t) * scene.anim.fps));
/** The times of all frames from one time to another, both ends included, for a numbered sequence: [{frame, t, name}]. */
export function frames(scene, from = 0, to = scene.anim.length, limit = 3600) {
  const a = frameOf(scene, from), b = frameOf(scene, to), n = Math.abs(b - a) + 1, way = b < a ? -1 : 1; if (n > limit) throw new Error('That would be ' + n + ' frames; the limit is ' + limit + '.');
  return Array.from({ length: n }, (_, i) => { const frame = a + i * way; return { frame, t: timeOf(scene, frame), name: String(i + 1).padStart(5, '0') }; });
}
/** The next moment while playing: seconds passed, speed (below zero runs back), loop. → {t, ended} */
export function advance(scene, t, seconds, { speed = 1, loop = false } = {}) {
  const l = scene.anim.length, n = t + seconds * speed; if (n >= 0 && n <= l) return { t: n, ended: false };
  return loop ? { t: ((n % l) + l) % l, ended: false } : { t: n < 0 ? 0 : l, ended: true };
}
