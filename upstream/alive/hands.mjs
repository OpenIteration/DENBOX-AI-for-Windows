// Takes what happens in a window to Denbo: pointer, finger, wheel and keys. Of a key he learns only that there was one: 'key', 'space', 'delete' or 'return'.
// Kept apart from him, so that a page with other wishes can bring its own. Everything only listens: nothing is stopped or slowed, except Space for a hop where it would do nothing else.
const TYPES = 'input, textarea, select, [contenteditable=""], [contenteditable=true]', BUSY = TYPES + ', button, a[href], summary, video, audio, [role=button], [role=menuitem], [role=option], [role=tab], [tabindex]:not([tabindex="-1"]):not(#chat)';
/** What he may know about a key. */
export const kindOf = (key) => (key === ' ' ? 'space' : key === 'Backspace' || key === 'Delete' ? 'delete' : key === 'Enter' ? 'return' : key.length === 1 || key === 'Process' || key === 'Dead' ? 'key' : '');
export function giveHands(denbo, canvas, { inside = canvas, hops = true, moves = () => {} } = {}) {
  const away = new AbortController(), on = (what, name, does, more) => what.addEventListener(name, does, { signal: away.signal, passive: true, ...more }); let down = false, moved = null, waits = false;
  const at = (e) => { const b = canvas.getBoundingClientRect(); return [(e.clientX - b.left) / b.width, (e.clientY - b.top) / b.height]; };
  // Many moves come between two pictures. Only the last one counts, and it is handed on once per picture.
  const send = () => { waits = false; if (moved) { const m = moved; moved = null; denbo.pointer(...m); } };
  on(window, 'pointermove', (e) => { moved = [...at(e), e.timeStamp]; if (!waits) { waits = true; requestAnimationFrame(send); } moves(e); });
  on(window, 'pointerdown', (e) => { if (e.button || e.ctrlKey || !e.isPrimary) return; const p = at(e); if (inside.contains(e.target) && denbo.press(...p)) { down = true; denbo.pointer(...p, e.timeStamp); } else denbo.elsewhere(...p); });
  for (const n of ['pointerup', 'pointercancel']) on(window, n, () => { if (down) { down = false; denbo.release(); } });
  on(document.documentElement, 'pointerleave', () => { moved = null; if (!down) denbo.leave(); });
  on(window, 'wheel', (e) => { denbo.scroll(e.deltaY); });
  on(window, 'keydown', (e) => {
    if (e.metaKey || e.ctrlKey || e.altKey) return; const kind = kindOf(e.key); if (!kind) return;
    if (e.target.closest?.(TYPES)) { denbo.key(kind, true); return; }
    if (kind === 'space' && hops && !e.target.closest?.(BUSY) && !document.querySelector('dialog:modal')) { e.preventDefault(); if (!e.repeat) denbo.key('space', false); }
  }, { passive: false });
  return () => away.abort();
}
