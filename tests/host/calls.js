// For the window check with hostile text. Runs before the page's own scripts and notes every message the page sends, with its origin.
// `own` is true only for what no chat text can have caused: a message sent before the first text came from the service, or from a
// one-time timer that was set before that. The page has such a timer: it asks once for the models, 0.3 seconds after its start.
// The answer to that makes it ask once more, how much memory answers may take. That one counts as its own only in exactly this form,
// which it has without a model: nothing of a chat can be in it.
// When the first chat is there, the page asks once for its documents and once for its 3D scenes. These two count as its own only in
// exactly this form, and only once each.
(() => {
  if (window !== window.top) return
  Error.stackTraceLimit = 100
  const bridge = webkit.messageHandlers.bridge, post = bridge.postMessage, timeout = window.setTimeout
  let texts = false, own = false, clicked = '', asked = false
  const memory = text => !asked && (asked = /^\{"action":"health","op":"budget","id":\d+,"key":"","pictures":0\}$/.test(text))
  const lists = new Set(['{"action":"linked","op":"list"}', '{"action":"scene","op":"list"}'])
  const early = () => {   // `receive` takes the first chats in and puts them into the page's list `all`, which does not exist before its script runs
    try { texts ||= all.length > 0 } catch { }
    return !texts && !/\breceive\b/.test(new Error().stack)
  }
  addEventListener('click', e => { clicked = e.target.outerHTML.slice(0, 80) }, true)
  window.testCalls = []
  window.setTimeout = (what, ms, ...rest) => timeout(typeof what !== 'function' || !early() ? what
    : (...x) => { own = true; try { what(...x) } finally { own = false } }, ms, ...rest)
  bridge.postMessage = text => {
    testCalls.push({action: JSON.parse(text).action, own: own || early() || memory(text) || lists.delete(text), at: Math.round(performance.now()), clicked,
      stack: new Error().stack.split('\n').slice(2, 6).map(s => s.trim()).join(' < ')})
    post(text)
  }
})()
