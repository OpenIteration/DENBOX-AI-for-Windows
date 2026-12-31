// Runs apart from the page's own scripts. Describes what a person would see and acts on one numbered control at a time.
const S = window[Symbol.for('denbox')] ||= { n: 0, refs: new Map(), ids: new WeakMap(), once: new WeakSet() }
// The words of a name with one blank around each, and the number of a card or account by its look. labels.py has both too (tests/test_labels.py compares
// them) and hands over `secrets`: words for private fields in many languages, as a search over such words.
const part = t => t.replace(/\p{Cf}/gu, '').replace(/[^\p{L}\p{N}\p{M}]+/gu, ' '), SAME = { ł: 'l', ø: 'o', đ: 'd', ı: 'i', ß: 'ss', æ: 'ae', œ: 'oe', ς: 'σ' }
const wordsOf = t => ' ' + part(part(String(t)).replace(/([a-z])(?=[A-Z])/g, '$1 ').normalize('NFKD').replace(/[\u0300-\u036f\u0591-\u05c7\u064b-\u065f\u0670]/g, '').normalize('NFC').toLowerCase().replace(/i\u0307/g, 'i').replace(/[łøđıßæœς]/g, c => SAME[c])).trim() + ' '
function looksPrivate(t) {
  t = String(t).replace(/[\s.-]/g, '')
  if (/^(4\d{15}(\d{3})?|5[1-5]\d{14}|2[2-7]\d{14}|3[47]\d{13}|3(0[0-5]|[689]\d)\d{11}|35\d{14}|6\d{15}(\d{3})?)$/.test(t)) return new Set(t).size > 1 && [...t].reverse().reduce((s, c, i) => s + (i % 2 && c > 4 ? c * 2 - 9 : c * (1 + i % 2)), 0) % 10 === 0
  return /^[A-Za-z]{2}[0-9]{2}[A-Za-z0-9]{11,30}$/.test(t) && [...t.slice(4) + t.slice(0, 4)].reduce((r, c) => (r + String(parseInt(c, 36))) % 97, 0) === 1
}
if (op === 'words') return { words: wordsOf(value), private: looksPrivate(value) }
const squash = (t, n = 160) => String(t || '').replace(/\s+/g, ' ').trim().slice(0, n).toWellFormed()   // a cut can fall inside an emoji, and half of one cannot be passed on
const SECRET = /passw|passcode|card.?(num|no)|\bcvv|\bcvc|security.?code|\biban|routing|account.?num|\bssn\b|social.?security|passport|\bpin\b|\botp\b|one.?time|verification.?code|seed.?phrase|private.?key|api.?key|secret/i
const drawn = e => e.checkVisibility({ opacityProperty: true, visibilityProperty: true })   // also what the browser has not painted yet, far down a long page
const sized = e => { let r = e.getBoundingClientRect(); return r.width > 2 && r.height > 2 }
// What draws a tick box or radio button whose own input is see-through: its label with words or a drawing, or a small wrapper with a drawing beside the input.
// Without one of these a person does not see it either.
function faces(e) {
  if (e.localName !== 'input' || e.type !== 'checkbox' && e.type !== 'radio' || drawn(e) || !e.checkVisibility({ visibilityProperty: true })) return []
  const paints = x => x !== e && !x.contains(e) && drawn(x) && sized(x), p = e.parentElement
  let out = [...e.labels || []].filter(l => drawn(l) && sized(l) && (!l.contains(e) || l.innerText.trim() || [...l.children].some(paints)))
  if (p && p.localName !== 'label' && drawn(p) && sized(p) && p.getBoundingClientRect().width <= 64 && p.getBoundingClientRect().height <= 64 && [...p.children].some(paints)) out.push(p)
  return out
}
// What panels that scroll by themselves have moved out above or to the left can be scrolled back: how far that is. Only the panels that really move this
// part count, so that what is parked off the screen beside such a panel stays out.
const fixes = s => s.transform !== 'none' || s.perspective !== 'none' || s.filter !== 'none' || /paint|layout|strict|content/.test(s.contain) || /transform|perspective|filter/.test(s.willChange)
function scrolled(e) {
  let x = 0, y = 0, at = getComputedStyle(e).position
  for (let p = e.assignedSlot || e.parentElement || e.getRootNode().host; p && p !== document.scrollingElement; p = p.assignedSlot || p.parentElement || p.getRootNode().host) {
    let s = getComputedStyle(p)
    if (s.display === 'contents' || at === 'fixed' && !fixes(s) || at === 'absolute' && s.position === 'static' && !fixes(s)) continue
    at = s.position
    if (/^(visible|clip)$/.test(s.overflowX) && /^(visible|clip)$/.test(s.overflowY)) continue
    x += Math.max(0, (s.direction === 'rtl') !== (s.flexDirection === 'row-reverse') ? p.scrollWidth - p.clientWidth + p.scrollLeft : p.scrollLeft)
    y += Math.max(0, s.flexDirection === 'column-reverse' ? p.scrollHeight - p.clientHeight + p.scrollTop : p.scrollTop)
  }
  return [x, y]
}
// Whether the box of a part is on the page, or can be scrolled onto it. edge: it may also just touch it.
function placed(e, edge) {
  let r = e.getBoundingClientRect(), on = (x, y) => edge ? r.right + x >= 0 && r.bottom + y >= 0 : r.right + x > 0 && r.bottom + y > 0
  if (r.left >= innerWidth + 4000) return false
  if (on(scrollX, scrollY)) return true
  let [x, y] = scrolled(e); return on(scrollX + x, scrollY + y)
}
const shown = e => (drawn(e) || faces(e).length > 0) && placed(e)
// A part with an empty box can hold what is seen (a root around parts that are placed by hand), so it may touch the edge of the page.
const holds = e => shown(e) || !sized(e) && drawn(e) && placed(e, true)
// What stands inside a part as a person sees it: a slot of a web component shows what was put into it, and only else what it holds itself.
const inside = n => n.localName === 'slot' && n.assignedNodes().length ? n.assignedNodes() : (n.shadowRoot || n).childNodes
const said = e => !e.shadowRoot && e.localName !== 'slot' && !e.querySelector?.('slot') ? e.innerText : [...inside(e)].map(c => c.nodeType === 3 ? c.data : c.nodeType !== 1 || ['script', 'style', 'template'].includes(c.localName) || getComputedStyle(c).display !== 'contents' && !drawn(c) ? '' : said(c) ?? c.textContent).join(' ')
// What the browser skips because it is far away (content-visibility: auto) has no innerText: a label would not name its field as private, and a text box would seem
// empty. While the page is looked at, all of it is laid out; then every such part is set back as it was. The same holds for what faded in when it was scrolled to
// and has faded out again (reveal): it is looked at as it was seen there.
function laidOut(look) {
  let was = []
  const find = root => { for (let e of root.querySelectorAll('*')) { if (e.style && getComputedStyle(e).contentVisibility === 'auto') was.push([e, e.hasAttribute('style'), e.style.getPropertyValue('content-visibility'), e.style.getPropertyPriority('content-visibility')]); if (e.shadowRoot) find(e.shadowRoot) } }
  find(document)
  for (let [e] of was) e.style.setProperty('content-visibility', 'visible', 'important')
  let faded = (S.faded || []).map(w => w.deref()).filter(e => e?.isConnected).map(e => [e, e.getAttribute('style'), e.style.cssText])
  for (let [e] of faded) { e.style.setProperty('transition', 'none', 'important'); e.style.setProperty('opacity', '1', 'important') }
  try { return look() } finally {
    for (let [e, had, style] of faded) { e.style.setProperty('opacity', '0', 'important'); getComputedStyle(e).opacity; e.style.cssText = style; if (had === null && e.getAttribute('style') !== null) e.removeAttribute('style') }   // back at once: nothing fades on the screen
    for (let [e, had, value, how] of was) { if (value) e.style.setProperty('content-visibility', value, how); else e.style.removeProperty('content-visibility'); if (!had) e.removeAttribute('style') }
  }
}
// Whether b is a, or stands within a: also through the slots and shadow roots of web components.
const within = (a, b) => { for (; b; b = b.assignedSlot || b.parentNode || b.host) if (b === a) return true; return false }
function kindOf(e) {
  let t = e.localName, r = e.getAttribute('role') || ''
  if (t === 'input') return ({ checkbox: 'tick box', radio: 'tick box', submit: 'button', button: 'button', image: 'button', reset: 'button', file: 'file picker', hidden: '' })[e.type] ?? 'text field'
  if (t === 'textarea' || e.isContentEditable && !e.parentElement?.isContentEditable || r === 'textbox' || r === 'searchbox') return 'text field'
  if (t === 'select') return 'list'
  if (t === 'a' && e.href || t === 'area' && e.href) return /^https?:/.test(e.href) && !/^#?!?$/.test(e.getAttribute('href') || '') ? 'link' : 'button'   // one that leads nowhere is there for the page's own script
  if (t === 'button' || t === 'summary' || ['button', 'link', 'tab', 'menuitem', 'checkbox', 'radio', 'switch', 'option', 'combobox'].includes(r) || e.hasAttribute('onclick')) return 'button'
  return ''
}
// A label that wraps its control should not repeat the control's own choices or text.
const caption = l => { if (!l) return ''; if (!l.querySelector('select,textarea,button,[contenteditable]')) return said(l); let c = l.cloneNode(true); for (let x of c.querySelectorAll('select,textarea,button,[contenteditable],script,style')) x.remove(); return c.textContent }
function labelOf(e) {
  let by = (e.getAttribute('aria-labelledby') || '').split(/\s+/).filter(Boolean).map(i => { let x = e.getRootNode().getElementById?.(i); return x && said(x) }).join(' ')
  let button = e.localName === 'input' && ['submit', 'button', 'reset'].includes(e.type)
  return squash(e.getAttribute('aria-label') || by || (button ? e.value || e.type : '') || caption(e.labels?.[0]) || (['input', 'select', 'textarea'].includes(e.localName) || e.isContentEditable ? '' : squash(said(e))) || e.querySelector?.('img[alt]')?.alt || e.alt || e.title || e.placeholder || e.name || e.id)
}
const PRIVATE = secrets ? new RegExp(secrets) : null, asks = new Map(), names = t => { if (!t) return false; if (!asks.has(t)) asks.set(t, SECRET.test(t.replace(/([a-z])([A-Z])/g, '$1 $2')) || !!PRIVATE?.test(wordsOf(t))); return asks.get(t) }
const boxes = e => e.maxLength === 1 && [...e.getRootNode().querySelectorAll('input[maxlength="1"]')].length > 3   // one box for each sign of a code
// Private is what the page says to be, what is called so, what looks so, and what was a password before the page showed it.
const secretField = e => { if (e.type === 'password') S.once.add(e); return S.once.has(e) || /cc-|password|one-time/.test(e.autocomplete || '') || [e.name, e.id].some(t => t !== 'code' && names(t)) || [labelOf(e), e.placeholder].some(names) || boxes(e) || kindOf(e) === 'text field' && looksPrivate(whole(e)) }
const MOST = 4000   // as much of one field as is read. Typing replaces a whole field, so nothing is typed into a longer one
const whole = e => String((e.isContentEditable ? e.innerText : e.value) ?? '')
// Whether there is more in it than plain text of one look.
function rich(e) {
  if (!e.isContentEditable) return false
  if (e.querySelector('a,img,picture,video,audio,canvas,svg,table,ul,ol,iframe,object,input,select,textarea,button,hr,[contenteditable="false"]')) return true
  let looks = new Set(), w = document.createTreeWalker(e, NodeFilter.SHOW_TEXT)
  for (let n; n = w.nextNode();) if (n.data.trim()) { let s = getComputedStyle(n.parentElement); looks.add([s.fontWeight, s.fontStyle, s.fontSize, s.fontFamily, s.color, s.backgroundColor, s.textDecorationLine, s.verticalAlign].join()) }
  return looks.size > 1
}
const valueOf = e => e.type === 'checkbox' || e.type === 'radio' ? (e.checked ? 'on' : 'off') : e.localName === 'select' ? squash(e.selectedOptions[0]?.text) : squash(whole(e), 20000)
const refOf = e => { let n = S.ids.get(e); if (!n) { n = ++S.n; S.ids.set(e, n); S.refs.set(n, new WeakRef(e)) } return n }
function describe(e) {
  let kind = kindOf(e), d = { kind, label: labelOf(e) }, form = e.form || e.closest('form')
  if (kind === 'link') { d.href = e.href; return d }
  if (kind === 'text field' || kind === 'list' || kind === 'tick box') { d.secret = secretField(e); d.value = d.secret ? (valueOf(e) ? '[hidden]' : '') : valueOf(e); if (kind === 'text field' && !d.secret) { if (whole(e).length > MOST) d.long = true; if (rich(e)) d.rich = true } }
  if (kind === 'list') d.options = [...e.options].slice(0, 80).map(o => squash(o.text, 80))
  if (kind === 'button' && e.getAttribute('role') === 'combobox') { let now = squash(said(e)); if (now && now !== d.label) d.value = now }   // a drop-down of the page's own making: what is chosen in it
  if (form) {
    d.submit = kind !== 'button' || (e.localName === 'input' ? ['submit', 'image'].includes(e.type) : e.localName === 'button' && e.type === 'submit')
    d.to = new URL(e.getAttribute('formaction') || form.getAttribute('action') || location.href, document.baseURI).href
    d.fields = [...form.elements].filter(x => kindOf(x) && kindOf(x) !== 'button' && x.type !== 'file').slice(0, 60).map(x => [labelOf(x) || x.type, secretField(x) ? (valueOf(x) ? '[hidden]' : '') : valueOf(x).slice(0, 300).toWellFormed()]).filter(f => f[1] && f[1] !== 'off')
  }
  if (e.matches(':disabled') || e.getAttribute('aria-disabled') === 'true') d.off = true
  return d
}
// The controls just before and after this one. If neither is the same any more, it stands in another place.
function near(e) {
  let all = [...e.getRootNode().querySelectorAll('a,area,button,input,select,summary,textarea,[role],[onclick],[contenteditable]')].filter(x => x === e || kindOf(x) && shown(x)), i = all.indexOf(e)
  return [all[i - 1], all[i + 1]].map(x => x ? kindOf(x) + ' ' + labelOf(x) : '')
}
// Whether something else would get a click at every point of the control that can be seen.
function covered(e) {
  let r = e.getBoundingClientRect(), root = e.getRootNode(), any = false, face = faces(e), own = h => within(e, h) || within(h, e) || [...e.labels || []].some(l => l.contains(h)) || face.some(f => within(f, h))
  for (let [x, y] of [[.5, .5], [.2, .5], [.8, .5], [.5, .2], [.5, .8]]) { let h = root.elementFromPoint(r.left + r.width * x, r.top + r.height * y); if (!h) continue; if (own(h)) return false; any = true }
  return any
}
// The text of a field as it is, with its line breaks: whoever types gives back all of it.
const held = t => t.trim() ? ` = "${t.slice(0, MOST).toWellFormed().replace(/\r?\n/g, '\u2028')}"` + (t.length > MOST ? `, cut here: the field holds ${t.length - MOST} more characters` : '') : ''
// A part that only reacts to clicks, around other controls or more words than a name holds: it is listed, and what it holds is read as well.
const wraps = (n, k) => k === 'button' && !['button', 'summary', 'input', 'a', 'area'].includes(n.localName) && ([n.shadowRoot, n].some(r => r?.querySelector('a[href],button,input,select,textarea,summary,[onclick],[role="button"],[role="link"]')) || squash(said(n), 1e6).length > 160)
function read() {
  let out = [], frames = new Set(), gate = false, links = []
  const walk = n => {
    if (n.nodeType === 3) { let t = n.data.replace(/\s+/g, ' '), p = n.assignedSlot || n.parentElement || n.parentNode.host; if (!t.trim()) { if (t && !/\s$/.test(out.at(-1) ?? ' ')) out.push(' ') } else if (!(p && parseFloat(getComputedStyle(p).fontSize) < 5)) out.push(t); return }   // too small to be seen
    if (n.nodeType !== 1 || ['script', 'style', 'noscript', 'template', 'svg', 'head', 'canvas'].includes(n.localName)) return
    if (n.localName === 'iframe') { let h = ''; try { h = new URL(n.src).host } catch { } if (/recaptcha|hcaptcha|turnstile|challenges\.cloudflare|arkoselabs|captcha/i.test(n.src)) gate = true; if (h && sized(n) && shown(n)) frames.add(h); return }
    if (getComputedStyle(n).display !== 'contents' && !holds(n)) return
    let k = kindOf(n), around = k && wraps(n, k)
    if (k && !around && getComputedStyle(n).display !== 'contents' && !shown(n)) return
    if (k && !sized(n) && parseFloat(getComputedStyle(n).fontSize) < 5) return
    if (k && !(around && n === document.body)) {
      let d = describe(n), r = refOf(n); if (!d.label && k === 'button' && !sized(n) && !around) return
      if (k === 'link' && d.label && links.length < 150) links.push([d.label, d.href])
      out.push(` [${r} ${k} "${d.label}"` + (d.secret ? ', private: only the owner fills it' : k === 'text field' ? held(whole(n)) : d.value ? ` = "${d.value.slice(0, 200).toWellFormed()}"` : '') + (k === 'list' ? ' options: ' + d.options.slice(0, 25).join(' | ') : '') + (d.off ? ', switched off' : '') + '] ')
    }
    if (k && !around) return
    let block = !/^(inline|contents)/.test(getComputedStyle(n).display)
    if (block) out.push('\n'); if (/^h[1-6]$/.test(n.localName)) out.push('# '); else if (n.localName === 'li') out.push('- '); else if (n.localName === 'img' && n.alt) out.push(`[picture: ${squash(n.alt)}]`)
    for (let c of inside(n)) walk(c); if (n.localName === 'td' || n.localName === 'th') out.push(' | '); if (block) out.push('\n')
  }
  if (document.body) walk(document.body)
  return { text: out.join('').replace(/[ \t]*\n[ \t]*/g, '\n').replace(/\n{2,}/g, '\n').replace(/\u2028/g, '\n').trim().toWellFormed(), frames: [...frames], links, gate: gate || !!document.querySelector('.g-recaptcha,.h-captcha,.cf-turnstile') }
}
const found = r => { let e = S.refs.get(r)?.deref(); return e?.isConnected && shown(e) ? e : null }
// Many pages let a part fade in only once it has been scrolled to, and some let it fade out again when it is left. If something waits like that outside what is
// seen, also in a panel that scrolls by itself or in a web component, each such part is gone to once and then all is put back where it was. What faded in while it
// was on the screen on the way is read, also if it has faded out again since. What a page keeps see-through there stays unread, and is not gone to again.
const LONGEST = 6000   // milliseconds for this in one reading: in a window that nobody sees, every pause can take much longer. The next reading goes on from there
async function reveal() {
  const began = performance.now(), pause = t => new Promise(r => setTimeout(r, t)), up = e => e.assignedSlot || e.parentElement || e.getRootNode().host
  S.faded = []; S.kept ||= new WeakSet()
  if (!document.body || !document.scrollingElement || !innerHeight) return false
  const above = e => { let out = []; for (let p = up(e); p; p = up(p)) out.push(p); return out }
  // Whether a part stands above or below what is seen, of the page or of a panel around it.
  const away = e => {
    let r = e.getBoundingClientRect(); if (r.top >= innerHeight || r.bottom <= 0) return true
    return above(e).some(p => { if (p === document.scrollingElement || p === document.body || p.scrollHeight <= p.clientHeight || !/auto|scroll/.test(getComputedStyle(p).overflowY)) return false; let q = p.getBoundingClientRect(); return r.top >= q.bottom || r.bottom <= q.top })
  }
  const onScreen = e => { let r = e.getBoundingClientRect(); return r.right > 0 && r.left < innerWidth && !away(e) }
  let waiting = [], seen = new Set(), met = new Set(), was = new Map(), short = false
  const find = root => { for (let e of root.querySelectorAll('*')) { if (getComputedStyle(e).opacity === '0' && !S.kept.has(e) && sized(e) && away(e)) waiting.push(e); if (e.shadowRoot) find(e.shadowRoot) } }
  find(document.body)
  if (!waiting.length) return false
  // How see-through a part is, or is about to be: a part that is fading counts as what it fades to.
  const ends = e => { let a = e.getAnimations().find(a => a.transitionProperty === 'opacity'); return a ? String(a.effect.getKeyframes().at(-1).opacity) : getComputedStyle(e).opacity }
  const look = () => { for (let e of waiting) if (!seen.has(e) && onScreen(e)) { met.add(e); if (ends(e) !== '0') seen.add(e) } }
  for (let e of waiting) for (let p of [document.scrollingElement, ...above(e)]) if (!was.has(p)) was.set(p, [p.scrollLeft, p.scrollTop])
  for (let e of waiting) {
    if (met.has(e)) continue
    if (performance.now() - began > LONGEST) { short = true; break }
    e.scrollIntoView({ block: 'center', inline: 'nearest', behavior: 'instant' })
    if (!onScreen(e)) { met.add(e); continue }   // it is parked where nobody can scroll to
    await pause(80); look()
  }
  await pause(80); look()
  for (let [p, [x, y]] of was) if (p.scrollLeft !== x || p.scrollTop !== y) p.scrollTo({ left: x, top: y, behavior: 'instant' })
  await pause(300)
  for (let e of met) if (!seen.has(e) && ends(e) === '0') S.kept.add(e)
  S.faded = [...seen].filter(e => ends(e) === '0').map(e => new WeakRef(e))
  return short
}
// All questions of the page at once, for webforms.py: what each asks for, what stands in it, what the page says is wrong with it, and the buttons that send. Choices of one group are one question.
function form() {
  let all = [], out = [], groups = new Map(), sends = [], head = null, forms = new Map()   // head: the heading above. forms: which question belongs to which form
  const find = root => { for (let e of root.querySelectorAll('*')) { if (/^h[1-6]$/.test(e.localName) && shown(e)) head = e; let k = kindOf(e); if (k && k !== 'link' || e.type === 'file') all.push([e, head]); if (e.shadowRoot) find(e.shadowRoot) } }
  find(document)
  const seen = e => shown(e) || [...e.labels || []].some(l => shown(l) && sized(l))   // a tick box that is drawn by its label
  const group = e => { let f = e.closest('fieldset,[role="group"],[role="radiogroup"]'); return f ? squash(f.getAttribute('aria-label') || (f.localName === 'fieldset' && f.querySelector('legend') ? said(f.querySelector('legend')) : '') || (f.getAttribute('aria-labelledby') || '').split(/\s+/).filter(Boolean).map(i => { let x = e.getRootNode().getElementById?.(i); return x ? said(x) : '' }).join(' '), 120) : '' }
  const told = e => (e.getAttribute('aria-errormessage') || e.getAttribute('aria-describedby') || '').split(/\s+/).filter(Boolean).map(i => { let x = e.getRootNode().getElementById?.(i); return x && shown(x) ? squash(said(x), 200) : '' }).filter(Boolean).join(' ')
  const wrong = e => e.getAttribute('aria-invalid') === 'true' ? told(e) || e.validationMessage || 'The page does not accept this.' : e.matches(':user-invalid') ? e.validationMessage : ''
  for (let [e, above] of all.slice(0, 1200)) {
    let kind = kindOf(e); if (!seen(e)) continue
    let d = describe(e), f = e.form || e.closest('form'), of = f ? refOf(f) : 0
    if (kind === 'button') { if (d.submit || !f && !d.off) sends.push({ ref: refOf(e), of, label: d.label.slice(0, 160), to: d.to || '', off: !!d.off, form: !!d.submit, get: !!f && (e.getAttribute('formmethod') || f.method) === 'get' }); continue }
    if (d.off) continue
    let q = { ref: refOf(e), of, under: above && (!f || f.contains(above)) ? squash(said(above), 120) : '', kind, label: d.label.slice(0, 200), type: e.localName === 'textarea' ? 'long' : e.type || '', auto: e.autocomplete || '', group: group(e), required: !!e.required || e.getAttribute('aria-required') === 'true' || /\*\s*$|\((?:required|pflichtfeld)\)/i.test(caption(e.labels?.[0])), secret: !!d.secret, value: (d.value || '').slice(0, 6000).toWellFormed(), hint: squash([e.placeholder, told(e)].filter(Boolean).join(' '), 200), wrong: wrong(e), max: e.maxLength > 0 ? e.maxLength : 0, low: e.min || '', high: e.max || '', long: !!d.long, rich: !!d.rich }
    if (kind === 'list') { q.options = d.options; if (e.options[0] && !e.options[0].value) q.empty = d.options[0] }
    if (e.type === 'radio') {
      let key = e.name || q.group, g = groups.get(key), o = { ref: q.ref, label: q.label, on: e.checked }
      if (g) { g.options.push(o.label); g.refs.push(o.ref); g.required ||= q.required; g.wrong ||= q.wrong; if (o.on) g.value = o.label; continue }
      q = { ...q, kind: 'choice', label: q.group || e.name || q.label, options: [o.label], refs: [o.ref], value: o.on ? o.label : '' }; groups.set(key, q)
    }
    out.push(q)
  }
  let alerts = [...document.querySelectorAll('[role="alert"],[aria-live="assertive"]')].filter(shown).map(e => squash(said(e), 300)).filter(Boolean).slice(0, 5)
  return { questions: out.slice(0, 150), sends: sends.slice(0, 60), alerts, more: out.length > 150 || all.length > 1200, gate: !!document.querySelector('.g-recaptcha,.h-captcha,.cf-turnstile'), born: performance.timeOrigin, at: location.href }
}
if (op === 'form') return laidOut(form)
if (op === 'read') { let short = await reveal(); return { ...laidOut(read), short } }
let e = laidOut(() => found(ref)); if (!e) return { gone: true }
if (op === 'describe') return laidOut(() => ({ ...describe(e), at: location.href, near: near(e) }))
// What the owner agreed to must still be what is there: the same page, the same control with the same name and content, in the same place.
const asked = JSON.parse(expect), same = () => laidOut(() => { let n = near(e); return e.isConnected && shown(e) && location.href === asked.at && JSON.stringify(describe(e)) === JSON.stringify(asked.was) && (n[0] === asked.near[0] || n[1] === asked.near[1]) })
if (!same()) return { changed: true }
e.scrollIntoView({ block: 'center' }); let mark = faces(e)[0] || e, old = mark.style.outline; mark.style.outline = '3px solid #375dc5'; await new Promise(r => setTimeout(r, 350)); mark.style.outline = old
if (!same()) return { changed: true }
e.scrollIntoView({ block: 'center' })   // looking at the page laid out all of it, which can have moved what is shown
if (covered(e)) return { covered: true }
if (op === 'click') {
  if (e.localName === 'a' && e.target) e.target = '_self'
  e.focus?.()
  if (e.getAttribute('role') === 'combobox') for (let t of ['mousedown', 'mouseup']) e.dispatchEvent(new MouseEvent(t, { bubbles: true, cancelable: true }))   // some open on the press, not on the click
  e.click()
}
else if (op === 'enter') { let f = e.form; if (!f) return { noform: true }; f.requestSubmit() }
else if (op === 'fill') {
  if (laidOut(() => secretField(e))) return { secret: true }; e.focus()
  if (e.localName === 'select') { let o = [...e.options].find(o => squash(o.text) === squash(value)) || [...e.options].find(o => o.value === value); if (!o) return { nooption: true }; e.value = o.value }
  else if (e.isContentEditable) e.innerText = value
  else Object.getOwnPropertyDescriptor(e.localName === 'textarea' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype, 'value').set.call(e, value)
  e.dispatchEvent(new InputEvent('input', { bubbles: true, data: value })); e.dispatchEvent(new Event('change', { bubbles: true }))
}
return { ok: true, now: laidOut(() => describe(e).value) }
