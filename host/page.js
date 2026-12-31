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
const said = e => !e.shadowRoot && e.localName !== 'slot' && !e.querySelector?.('slot') ? small(e) ? shows(e) : e.innerText : [...inside(e)].map(c => c.nodeType === 3 ? c.data : c.nodeType !== 1 || ['script', 'style', 'template'].includes(c.localName) || getComputedStyle(c).display !== 'contents' && !drawn(c) ? '' : said(c) ?? c.textContent).join(' ')
// A small figure that is raised or lowered beside another one is no more of its digits: $39<sup>99</sup> is 39.99, 10<sup>3</sup> is 10^3, 1<sup>1</sup>/<sub>2</sub> is 1 1/2, and 120<sup>3</sup> metres have a note.
// How it is written in plain text after `before`, or null if it is nothing of the kind. Only signs that stay apart when a text is brought into one form (NFKC makes ³ a 3).
const SMALL = 'sup,sub,small,span,b,strong,i,em,font,div,p,bdi,a', COIN = '[$€£¥₹₽₩₺₫฿₴₦]|\\b(?:USD|EUR|GBP|CHF|CAD|AUD|NZD|SEK|NOK|DKK|PLN|CZK|INR|JPY|kr|zł|Kč|Fr)\\b\\.?'
const PRICED = new RegExp(`(?:${COIN})\\s*\\d[\\d.,'’\\u00a0\\u202f ]*$`, 'i'), COINED = new RegExp(`^\\s*(?:${COIN})`, 'i')
function raised(e, before) {
  if (!/\d\s*$/.test(before) || !e.matches(SMALL)) return null
  before = before.replace(/\s+/g, ' ')
  let t = e.textContent.trim(); if (!/^(?:[-−–+]?\d[\d., ]{0,7}|[a-z*†‡])$/.test(t) || !/\d/.test(t) && !/^su[pb]$/.test(e.localName)) return null
  let s = getComputedStyle(e), p = e.parentElement, small = parseFloat(s.fontSize) <= .85 * parseFloat(getComputedStyle(p).fontSize), up_ = e.localName === 'sup' || /^(?:super|top|text-top)$/.test(s.verticalAlign) || parseFloat(s.verticalAlign) > 0 || parseFloat(s.top) < 0 && s.position === 'relative', low = e.localName === 'sub' || s.verticalAlign === 'sub'
  if (!small && !up_ && !low || e.querySelector('sup,sub,small')) return null
  let after = '', x = e; for (let n = 0; n < 3 && !after.trim() && x; n++) { while (x && !x.nextSibling && x.parentElement && /^(?:inline|contents|flex|inline-flex|block)/.test(getComputedStyle(x.parentElement).display) && x.parentElement.textContent.length < 60) x = x.parentElement; x = x?.nextSibling; after += x?.textContent.slice(0, 20) ?? '' }
  let digits = before.match(/[\d.,'’\u00a0\u202f ]*\d\s*$/)[0].trim(), note = !!e.querySelector('a') || e.localName === 'a' || !!e.closest('a[href^="#"]')
  if (/^\d\d$/.test(t) && !low && !note && (PRICED.test(before) || COINED.test(after)) && !/[.,]\d{1,2}$/.test(digits)) return (/^(?:de|fr|es|it|nl|pt|pl|cs|sk|da|sv|no|nb|nn|fi|tr|ru|uk|ro|hu|bg|el|hr|sl|lt|lv|et|id)\b/i.test(document.documentElement.lang) || !PRICED.test(before) || /\.\d{3}$/.test(digits) ? ',' : '.') + t
  if (!up_ && !low) return / $/.test(before) ? null : ' ' + t
  if (low) return '_' + t
  if (/^\s*[/⁄]/.test(after) && /^\d+$/.test(t)) return ' ' + t   // the upper half of a fraction
  let power = !note && (/^[-−–+a-z]/.test(t) || /(?:^|[^\d.,])(?:10|2|e)$/.test(before) || /[×x*·^=]\s*[\d.,]+$/.test(before) || !/^\s*\p{L}{2}/u.test(after) && !PRICED.test(before) && !COINED.test(after))
  return power && !/[*†‡]/.test(t) ? '^' + t.replace(/[−–]/, '-') : ` [${t}]`
}
const small = e => { let t = e.innerText ?? ''; return t.length < 2000 && /\d/.test(t) && !!e.querySelector?.('sup,sub,small,span,b,strong,i,em,font,div,p') && splits(e) }
// Whether such a figure stands somewhere in e: then its words are put together one by one.
function splits(e) { let before = '', hit = false; const go = n => { for (let c of n.childNodes) { if (hit) return; if (c.nodeType === 3) before = (before + c.data).slice(-40); else if (c.nodeType === 1) { if (raised(c, before) !== null) { hit = true; return } go(c) } } }; go(e); return hit }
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
  let t = e.localName, r = attr(e, 'role') || ''
  if (t === 'input') return ({ checkbox: 'tick box', radio: 'tick box', submit: 'button', button: 'button', image: 'button', reset: 'button', file: 'file picker', hidden: '' })[e.type] ?? 'text field'
  if (t === 'textarea' || e.isContentEditable && !e.parentElement?.isContentEditable || r === 'textbox' || r === 'searchbox') return 'text field'
  if (t === 'select') return 'list'
  if (t === 'a' && e.href || t === 'area' && e.href) return /^https?:/.test(e.href) && !/^#?!?$/.test(e.getAttribute('href') || '') ? 'link' : 'button'   // one that leads nowhere is there for the page's own script
  if (t === 'button' || t === 'summary' || ['button', 'link', 'tab', 'menuitem', 'checkbox', 'radio', 'switch', 'option', 'combobox'].includes(r) || attr(e, 'onclick') !== null) return 'button'
  return ''
}
// A label that wraps its control should not repeat the control's own choices or text.
const caption = l => { if (!l) return ''; if (!l.querySelector('select,textarea,button,[contenteditable]')) return said(l); let c = l.cloneNode(true); for (let x of c.querySelectorAll('select,textarea,button,[contenteditable],script,style')) x.remove(); return c.textContent }
// A field called “elements” or “getAttribute” hides what its form has under that name, so both are taken from where they come from.
const attr = (e, name) => Element.prototype.getAttribute.call(e, name), partsOf = f => f ? [...Object.getOwnPropertyDescriptor(HTMLFormElement.prototype, 'elements').get.call(f)] : []
const byOf = e => (e.getAttribute('aria-labelledby') || '').split(/\s+/).filter(Boolean).map(i => { let x = e.getRootNode().getElementById?.(i); return x && said(x) }).join(' ')
// Words that stand in a part for programs that read aloud, and that nobody sees: cut down to nothing, see-through, or too small.
const veiled = x => { let s = getComputedStyle(x), r = x.getBoundingClientRect(); if (s.display === 'contents') return false; return !drawn(x) || s.display !== 'inline' && (r.width <= 2 || r.height <= 2) || s.position === 'absolute' && /^rect\((0px|1px)/.test(s.clip) || /inset\((50|100)%/.test(s.clipPath) || parseFloat(s.fontSize) < 5 || /^rgba\(.*, 0\)$/.test(s.color) }
const drawing = (e, at) => { let s = getComputedStyle(e, at), t = s.content; return !t || !/"/.test(t) || s.display === 'none' || s.opacity === '0' ? '' : [...t.split('" / "')[0].matchAll(/"((?:[^"\\]|\\.)*)/g)].map(m => m[1]).join('').replace(/[\ue000-\uf8ff]/g, '') }   // words that the look of the page adds; signs of a font for pictures are none
// The words that a person sees on a control, also inside web components. Those that only a program reads go to `aside`.
function shows(e, aside = []) {
  if (veiled(e) && !faces(e).length) { aside.push(squash(e.textContent)); return '' }
  let out = drawing(e, '::before')
  for (let c of inside(e)) {
    if (c.nodeType === 3) out += c.data
    else if (c.nodeType === 1 && !['script', 'style', 'template', 'noscript', 'svg'].includes(c.localName)) { let r = raised(c, out); if (r !== null && !veiled(c)) { out = out.trimEnd() + r; continue } let t = shows(c, aside); out += c.localName === 'br' ? ' ' : /^(inline|contents)$/.test(getComputedStyle(c).display) ? t : ` ${t} ` }
    else if (c.localName === 'svg') { for (let t of c.querySelectorAll('text')) out += ` ${t.textContent} `; for (let t of c.querySelectorAll('title,desc')) aside.push(squash(t.textContent)) }
  }
  return out + drawing(e, '::after')
}
const ticks = e => e.localName === 'input' && (e.type === 'checkbox' || e.type === 'radio')
// Every name that a control has: seen, the words on it, and all the others that the page gives it.
function namesOf(e) {
  let others = [], input = e.localName === 'input', seen = ticks(e) ? [...e.labels || []].map(l => shows(l, others)).join(' ') : input ? (e.type === 'image' ? '' : e.value || (e.type === 'submit' ? 'Submit' : e.type === 'reset' ? 'Reset' : '')) : shows(e, others)
  others.push(e.getAttribute('aria-label'), byOf(e), e.title, e.getAttribute('alt'), e.getAttribute('aria-description'), ...input ? [] : [e.getAttribute('value')])
  for (let x of [e, ...ticks(e) ? e.labels || [] : []]) for (let i of (x.shadowRoot || x).querySelectorAll?.('img,[aria-label],[title],input') || []) others.push(i.getAttribute('alt'), i.getAttribute('aria-label'), i.getAttribute('title'))
  return { seen: squash(seen, 400), others: [...new Set(others.map(t => squash(t, 400)).filter(Boolean))] }
}
function labelOf(e) {
  let by = byOf(e), button = e.localName === 'input' && ['submit', 'button', 'reset'].includes(e.type), kind = kindOf(e), told = e.getAttribute('aria-label') || by
  // What stands on a button, a link or beside a tick box counts, whatever it is called for programs that read aloud. Only what shows no words goes by its other names.
  if (told && !button && (kind === 'button' && e.getAttribute('role') !== 'combobox' && !wraps(e, kind) || kind === 'link' || ticks(e))) { let seen = squash(ticks(e) ? [...e.labels || []].map(l => shows(l)).join(' ') : shows(e)); if (/\p{L}/u.test(seen)) return seen; if (/\d/.test(seen) && !told.includes(seen)) told = `${told} (${seen})` }
  if (button && /\p{L}/u.test(e.value)) return squash(e.value)
  return squash(told || (button ? e.value || e.type : '') || caption(e.labels?.[0]) || (['input', 'select', 'textarea'].includes(e.localName) || e.isContentEditable ? '' : squash(said(e))) || e.querySelector?.('img[alt]')?.alt || e.alt || e.title || e.placeholder || e.name || e.id)
}
const PRIVATE = secrets ? new RegExp(secrets) : null, asks = new Map(), names = t => { if (!t) return false; if (!asks.has(t)) asks.set(t, SECRET.test(t.replace(/([a-z])([A-Z])/g, '$1 $2')) || !!PRIVATE?.test(wordsOf(t))); return asks.get(t) }
const up = e => e.assignedSlot || e.parentElement || e.getRootNode().host
const WRITES = 'input:not([type="hidden" i]):not([type="checkbox" i]):not([type="radio" i]):not([type="submit" i]):not([type="button" i]):not([type="image" i]):not([type="reset" i]):not([type="file" i]):not([type="range" i]):not([type="color" i]):not([type="search" i])'
// Codes that are no secret: a voucher, a postcode, a country. With them the names of the form around it count as well.
const MILD = /discount|promo|coupon|voucher|gift|referral|referr|invit|affiliate|offer|campaign|zip|postal|post.?code|pin.?code|country|area|region|product|article|item|sku|\bean\b|\bqr\b|bar.?code|store|branch|language|currency|dial|colou?r|tracking|delivery|shipping|error|status|gutschein|rabatt|aktion|\bplz\b|postleitzahl|länder|vorwahl|artikel|filial|réduction|postal|pays|descuento|cup[oó]n|sconto|desconto|cupom|korting|kortings|rabat|промо|купон|индекс|郵便|邮编|郵遞|优惠|優惠|折扣|クーポン|우편|쿠폰|할인|quellcode|source|class|course|member|loyalty|booking|reservation/i
const DIGITS = /\b\d\s*-?\s*(?:digits?|numbers?|characters?)\b|\bdigits?\b|\b\d\s*-?\s*(?:stellig|ziffern|chiffres|d[ií]gitos|cifre|cijfers|siffror|sifre|cyfr|číslic|číslice|цифр|ψηφ)|[0-9０-９]\s*(?:位|桁|자리)|\bziffern\b|\bchiffres\b/i
const CODE = /(?:^|[^\p{L}])(?:code|kode|kod|kód|codice|c[oó]digo|codigo|koodi|код\p{L}{0,2}|κωδικ\p{L}*|otp|mfa|2fa)(?![\p{L}])|(?:^|[a-z])Code(?![a-z])|(?:sms|einmal|zugangs|login|bestätigungs|prüf).?code|コード|代码|代碼|코드/iu
const UNTIL = /(?<!(?:\b(?:d{1,2}|t{1,2}|j{1,4}|y{2,4}|a{2,4})|\d)\s*[/\-. |]\s*)\bmm\s*[/\-. |]\s*(?:yy|jj|aa|гг|rr|åå)|\bexpir(?:y|es|ation|ed)?\b|\bexp\.?\s*(?:date|month|year|mm)\b|good.?thr|valid.?(?:thr|until|to\b)|ablaufdatum|g[üu]ltig bis|date d.?expiration|caducidad|vencimiento|scadenza|validade|vervaldatum|udløb|utgångsdatum|срок действия|有効期限|有效期|유효기간/i
const HOLDER = /name.{0,20}\bon (?:the |your )?card|card.?holder|name of (?:the )?card|karteninhaber|name auf der karte|titulaire de la carte|nom sur la carte|titular de la tarjeta|nombre en la tarjeta|titolare della carta|intestatario|titular do cart|nome no cart|kaarthouder|kortinnehav|kortholder|posiadacz|держател|カード名義|持卡人/i
const BOX = /^\W*(?:please enter |enter )?(?:the )?(?:verification |security |one.?time |otp |pin )?(?:digit|character|code|otp|pin|box|ziffer|stelle|chiffre|d[ií]gito|cifra|cijfer|цифра)\W*(?:no\.?\s*|character |digit |code )?\d{1,2}\b/i
// Words beside a field that has no name of its own: what stands just before it.
function beside(e) {
  for (let x = e, n = 0; x && n < 3; x = up(x), n++) { let p = x.previousSibling; const other = p => p.nodeType === 1 && (p.matches('input,select,textarea,button,[contenteditable]') || !!p.querySelector('input,select,textarea,button')); while (p && !(p.textContent || '').trim() && !other(p)) p = p.previousSibling; if (p) return other(p) ? '' : squash(p.nodeType === 3 ? p.data : said(p) || p.textContent, 200) }
  return ''
}
const callsOf = e => { let named = [e.getAttribute('aria-label'), byOf(e), ...[...e.labels || []].map(caption), e.placeholder, e.title].map(t => squash(t, 300)).filter(Boolean); return named.length ? named : [beside(e)].filter(Boolean) }
// Fields in one row that are as narrow as each other hold one sign, or four, of a code or card, also if each of them stands in a web component of its own.
function row(e) {
  if (e.localName !== 'input' || !/^(text|tel|number|password)$/.test(e.type) || !(e.maxLength === 1 || e.maxLength === 4 || e.maxLength < 0)) return false
  let r = e.getBoundingClientRect(); if (r.width > 110 || r.width < 3 || /\D/.test(e.value) && e.maxLength !== 1) return false
  if (e.maxLength !== 1 && [e.getAttribute('aria-label'), ...[...e.labels || []].map(caption)].some(t => /\p{L}/u.test(t || '') && !CODE.test(t) && !DIGITS.test(t) && !BOX.test(t))) return false   // how many of each size, for example
  let near = [], find = root => { for (let x of root.querySelectorAll('*')) { if (x.localName === 'input' && x.type === e.type && x.maxLength === e.maxLength) { let q = x.getBoundingClientRect(); if (Math.abs(q.top - r.top) < 4 && Math.abs(q.width - r.width) < 6) near.push(q) } if (x.shadowRoot) find(x.shadowRoot) } }
  let top = e, n = 0; while (n++ < 6 && up(top) && near.length < 4) { top = up(top); near = []; find(top.shadowRoot || top); if (top.shadowRoot) find(top) }
  near.sort((a, b) => a.left - b.left); return near.length >= 4 && near.length <= 10 && near.every((q, i) => !i || q.left - near[i - 1].right < 60)
}
const boxes = e => e.maxLength === 1 && [...e.getRootNode().querySelectorAll('input[maxlength="1"]')].length > 3 || row(e)   // one box for each sign of a code
// A code that somebody was sent, or a part of a card, by all the names of a field and by what stands in it.
function codeOf(e) {
  if (!e.matches(WRITES + ',select,textarea')) return false
  let calls = callsOf(e), inner = [e.name, e.id].filter(Boolean).map(t => t.replace(/([a-z])([A-Z])/g, '$1 $2').replace(/[_\-[\].:]+/g, ' ')), around = [], value = e.localName === 'select' ? '' : String(e.value || '').trim()
  for (let p = up(e), n = 0; p && n < 4 && p !== document.body; p = up(p), n++) around.push(...['id', 'class', 'aria-label', 'name'].map(a => attr(p, a)))
  let mild = MILD.test([...calls, ...inner, beside(e).slice(0, 80)].join(' ')) || MILD.test(around.filter(Boolean).join(' ')) && !calls.some(t => DIGITS.test(t)), all = [...calls, ...inner]
  if (calls.some(t => BOX.test(t)) || all.some(t => HOLDER.test(t))) return true
  if (/^(?:\d{4}[ -]){2,4}\d{1,4}$/.test(value) || /^(?:[\dx•*·_]{4}[ -]){2,4}[\dx•*·_]{1,4}$/i.test(e.placeholder || '')) return true
  if (!mild && all.some(t => UNTIL.test(t) && t.length < 80)) return true
  if (!mild && /^(?:0[1-9]|1[0-2])\s?\/\s?(?:\d\d|20\d\d)$/.test(value) && !/date|day|deliver|arriv|birth|check|datum|fecha|data\b|дата/i.test(all.join(' '))) return true
  if (!mild && all.some(t => (DIGITS.test(t) || CODE.test(t)) && t.length < 120)) return true
  return !mild && !calls.length && !inner.length && e.maxLength >= 6 && e.maxLength <= 8 && (e.inputMode === 'numeric' || e.type === 'tel' || /\\d|0-9/.test(e.pattern))
}
// Private is what the page says to be, what is called so, what looks so, and what was a password before the page showed it.
const secretField = e => { if (e.type === 'password') S.once.add(e); return S.once.has(e) || /cc-|password|one-time/i.test(e.getAttribute('autocomplete') || '') || [e.name, e.id].some(t => t !== 'code' && names(t)) || [labelOf(e), e.placeholder, ...callsOf(e).filter(t => t.length < 120)].some(names) || codeOf(e) || boxes(e) || kindOf(e) === 'text field' && looksPrivate(whole(e)) }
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
const OPTIONS = 1000   // of one list: all countries, years, stations of a line
function describe(e) {
  let kind = kindOf(e), d = { kind, label: labelOf(e) }, form = e.form || e.closest('form')
  if (kind === 'link') { d.href = e.href; return d }
  if (kind === 'text field' || kind === 'list' || kind === 'tick box') { d.secret = secretField(e); d.value = d.secret ? (valueOf(e) ? '[hidden]' : '') : valueOf(e); if (kind === 'text field' && !d.secret) { if (whole(e).length > MOST) d.long = true; if (rich(e)) d.rich = true } }
  if (kind === 'list') d.options = [...e.options].slice(0, OPTIONS).map(o => squash(o.text, 80))
  if (kind === 'button' && e.getAttribute('role') === 'combobox') { let now = squash(said(e)); if (now && now !== d.label) d.value = now }   // a drop-down of the page's own making: what is chosen in it
  if (form) {
    d.submit = kind !== 'button' || (e.localName === 'input' ? ['submit', 'image'].includes(e.type) : e.localName === 'button' && e.type === 'submit')
    d.to = new URL(e.getAttribute('formaction') || attr(form, 'action') || location.href, document.baseURI).href
    d.fields = partsOf(form).filter(x => kindOf(x) && kindOf(x) !== 'button' && x.type !== 'file').slice(0, 60).map(x => [labelOf(x) || x.type, secretField(x) ? (valueOf(x) ? '[hidden]' : '') : valueOf(x).slice(0, 300).toWellFormed()]).filter(f => f[1] && f[1] !== 'off')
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
const ONWARD = /\b(?:next|older|earlier|more|previous|orders?|purchases|cart|basket|bag|check ?out|account|weiter|nächste|ältere|mehr|bestellungen|warenkorb|kasse|konto|suivant|commandes|panier|siguiente|pedidos|carrito|successiv|ordini|carrello|próxim|encomendas|carrinho|volgende|bestellingen|winkel(?:wagen|mand))|[›»→]|次|注文|カート|下一|订单|訂單|购物车|購物車|다음|주문|장바구니|заказ|корзин|далее/i   // links that a long page still gives after the first 600
// The menu, the head and the foot of a page: what stands there is about the site and not about what the page shows. Not where the main headline stands in it.
const EDGE = 'nav,header,footer,[role="navigation"],[role="banner"],[role="contentinfo"]', edged = n => n.matches(EDGE) && !n.closest('main,article,[role="main"]') && !n.querySelector('h1')
// What a shop writes for machines about the condition of its things (schema.org, itemCondition): [[name of the thing, new | used | refurbished | damaged]].
function conditions() {
  let out = [], left = 4000
  const add = (name, c) => { let m = /(?:^|[/#])\s*(new|used|refurbished|damaged)(?:condition)?\s*$/i.exec(String(c?.['@id'] ?? c ?? '')); if (m && out.length < 60) out.push([squash(typeof name === 'string' ? name : '').slice(0, 200).toWellFormed(), m[1].toLowerCase()]) }
  const go = (v, name, deep) => {
    if (!v || typeof v !== 'object' || deep > 9 || left-- < 0) return
    if (Array.isArray(v)) { for (let x of v) go(x, name, deep + 1); return }
    if (/Product/.test(String(v['@type'])) && typeof v.name === 'string') name = v.name
    for (let c of [v.itemCondition].flat()) if (c) add(name, c)
    for (let k in v) if (!/^(?:review|isRelatedTo|isSimilarTo|isAccessoryOrSparePartFor|itemCondition)$/.test(k)) go(v[k], name, deep + 1)
  }
  for (let s of [...document.querySelectorAll('script[type="application/ld+json"]')].slice(0, 30)) try { if (s.textContent.length < 5e5) go(JSON.parse(s.textContent), '', 0) } catch { }
  for (let e of [...document.querySelectorAll('[itemprop~="itemCondition"]')].slice(0, 60)) { let n = e.closest('[itemtype*="schema.org/Product"]')?.querySelector('[itemprop~="name"]'); add(n?.getAttribute('content') || n?.textContent, e.getAttribute('href') || e.getAttribute('content') || e.textContent) }
  return out
}
// Whether the page asks here and now whether a person is there. Many pages only carry the sign of such a service in a corner, or a check that nobody sees: that asks nothing.
function asksWho() {
  const quiet = e => /invisible/i.test(e.dataset?.size || '') || !!e.closest('.grecaptcha-badge')
  const big = f => { let r = f.getBoundingClientRect(); return r.width >= 100 && r.height >= 40 && shown(f) }
  let asks = f => /recaptcha|hcaptcha|turnstile|challenges\.cloudflare|arkoselabs|captcha/i.test(f.src) && !/[?&#]size=invisible/i.test(f.src) && !quiet(f) && big(f)
  const find = root => { for (let e of root.querySelectorAll('*')) { if (e.localName === 'iframe' && asks(e)) return true; if (e.matches('.g-recaptcha,.h-captcha,.cf-turnstile') && !['button', 'input'].includes(e.localName) && !quiet(e) && e.dataset.appearance !== 'interaction-only' && e.checkVisibility({ visibilityProperty: true })) return true; if (e.shadowRoot && find(e.shadowRoot)) return true } return false }
  return find(document)
}
function read() {
  let edge = [], within = false, out = [], frames = new Set(), links = []
  const walk = n => {
    if (n.nodeType === 3) { let t = n.data.replace(/\s+/g, ' '), p = n.assignedSlot || n.parentElement || n.parentNode.host; if (!t.trim()) { if (t && !/\s$/.test(out.at(-1) ?? ' ')) out.push(' ') } else if (!(p && parseFloat(getComputedStyle(p).fontSize) < 5)) out.push(t); return }   // too small to be seen
    if (n.nodeType !== 1 || ['script', 'style', 'noscript', 'template', 'svg', 'head', 'canvas'].includes(n.localName)) return
    if (n.localName === 'iframe') { let h = ''; try { h = new URL(n.src).host } catch { } if (h && sized(n) && shown(n)) frames.add(h); return }
    if (getComputedStyle(n).display !== 'contents' && !holds(n)) return
    let k = kindOf(n), around = k && wraps(n, k)
    if (k && !around && getComputedStyle(n).display !== 'contents' && !shown(n)) return
    if (k && !sized(n) && parseFloat(getComputedStyle(n).fontSize) < 5) return
    if (k && !(around && n === document.body)) {
      let d = describe(n), r = refOf(n); if (!d.label && k === 'button' && !sized(n) && !around) return
      if (k === 'link' && d.label && (links.length < 600 || links.length < 900 && ONWARD.test(d.label))) links.push([d.label, d.href])
      out.push(` [${r} ${k} "${d.label}"` + (d.secret ? ', private: only the owner fills it' : k === 'text field' ? held(whole(n)) : d.value ? ` = "${d.value.slice(0, 200).toWellFormed()}"` : '') + (k === 'list' ? ' options: ' + d.options.slice(0, 25).join(' | ') + (n.options.length > 25 ? ` | and ${n.options.length - 25} more` : '') : '') + (d.off ? ', switched off' : '') + '] ')
    }
    if (k && !around) return
    if (!k) { let was = out.slice(-6).join('').slice(-40), r = /\n\s*$/.test(was) && !/flex/.test(getComputedStyle(n.parentElement || n).display) ? null : raised(n, was); if (r !== null && shown(n)) { while (out.length && !out.at(-1).trim()) out.pop(); if (out.length) out[out.length - 1] = out.at(-1).trimEnd(); out.push(r); return } }
    let from = !within && edged(n) ? out.length : -1, block = !/^(inline|contents)/.test(getComputedStyle(n).display)
    if (block) out.push('\n'); if (/^h[1-6]$/.test(n.localName)) out.push('# '); else if (n.localName === 'li') out.push('- '); else if (n.localName === 'img' && n.alt) out.push(`[picture: ${squash(n.alt)}]`)
    if (from >= 0) within = true
    for (let c of inside(n)) walk(c); if (n.localName === 'td' || n.localName === 'th') out.push(' | '); if (block) out.push('\n')
    if (from >= 0) { edge = edge.concat(out.slice(from)); within = false }
  }
  if (document.body) walk(document.body)
  const lines = parts => parts.join('').replace(/[ \t]*\n[ \t]*/g, '\n').replace(/\n{2,}/g, '\n').replace(/\u2028/g, '\n').trim().toWellFormed()
  return { text: lines(out), edge: lines(edge), offers: conditions(), frames: [...frames], links, gate: asksWho() }
}
const found = r => { let e = S.refs.get(r)?.deref(); return e?.isConnected && shown(e) ? e : null }
// Many pages let a part fade in only once it has been scrolled to, and some let it fade out again when it is left. If something waits like that outside what is
// seen, also in a panel that scrolls by itself or in a web component, each such part is gone to once and then all is put back where it was. What faded in while it
// was on the screen on the way is read, also if it has faded out again since. What a page keeps see-through there stays unread, and is not gone to again.
const LONGEST = 6000   // milliseconds for this in one reading: in a window that nobody sees, every pause can take much longer. The next reading goes on from there
async function reveal() {
  const began = performance.now(), pause = t => new Promise(r => setTimeout(r, t))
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
// What a button sends without showing it: its own name and value, and the hidden fields of its form.
const givesOf = (e, f) => [[e.name || '', e.getAttribute('value') || ''], ...partsOf(f).filter(x => x.localName === 'input' && x.type === 'hidden').map(x => [x.name, x.value])].filter(([a, b]) => a || b).slice(0, 80).map(p => p.map(t => String(t).slice(0, 200).toWellFormed()))
// All that says what a control does, for whoever looks once more before it is pressed (S.may, set by extension/tab.js).
function factsOf(e) {
  let kind = kindOf(e), form = e.form || e.closest('form'), d = describe(e), group = '', links = [], marks = [], n = namesOf(e)
  for (let p = e, i = 0; p && i < 12; p = up(p), i++) {
    if (p !== e && (p.localName === 'a' && p.href)) links.push(p.href)
    if (p !== e && !group && p.localName !== 'form' && p.matches('fieldset,[role="group"],[role="radiogroup"],[role="listbox"]')) group = squash(p.getAttribute('aria-label') || (p.localName === 'fieldset' && p.querySelector('legend') ? shows(p.querySelector('legend')) : '') || byOf(p), 120)
    if (i < 2) for (let a of p.localName === 'form' ? [] : p.attributes) if (!/^(?:class|style|id|href|src|srcset|title|alt|aria-.*|name|value|action|formaction)$/.test(a.name) && a.value && a.value.length < 2000) marks.push(a.value)
  }
  let fields = form ? partsOf(form).filter(x => kindOf(x) && kindOf(x) !== 'button' && (shown(x) || faces(x).length)) : [], search = !!fields.length && fields.filter(x => kindOf(x) === 'text field').length > 0 && fields.every(x => x.type === 'search' || kindOf(x) !== 'text field' || /^(?:q|query|search|keywords?|k|s|term)$/i.test(x.name) || x.closest('[role="search"]') !== null)
  return { ...n, kind, submit: !!d.submit, to: kind === 'link' ? e.href : d.submit ? d.to : '', links, marks, pictures: [...e.querySelectorAll?.('img') || [], ...e.localName === 'input' && e.type === 'image' ? [e] : []].map(i => i.getAttribute('src') || '').filter(t => !t.startsWith('data:')), gives: d.submit ? givesOf(e, form) : [[e.name || '', kind === 'button' ? e.getAttribute('value') || '' : '']], id: e.id || '', group, fields: fields.map(labelOf), search }
}
const open = e => { let r = e.shadowRoot; if (!r) try { r = globalThis.chrome?.dom?.openOrClosedShadowRoot?.(e) } catch { } return r }   // an extension may look into closed web components too
// For a button that leads from the cart to the next page: where its form goes, everything that would be sent, the words beside it and on the page, and whether this is a cart.
function besideOf(e) {
  let form = e.form, own = [[e.name || '', e.value || '']], ticked = []
  let blind = false   // something is drawn there that cannot be read
  // The lines of a part as they are seen, each button and each box by itself, with the words drawn by the look of the page, in web components and in frames of this site.
  const texts = (root, near) => {
    let out = [''], end = () => { if (out.at(-1).trim()) out.push('') }
    const walk = n => {
      if (n.nodeType === 3) { out[out.length - 1] += n.data; return }
      if (n.nodeType !== 1 || ['script', 'style', 'noscript', 'template', 'head'].includes(n.localName)) return
      let s = getComputedStyle(n), through = s.display === 'contents'; if (!through && !drawn(n)) return
      if (/^(?:iframe|frame|object|embed|canvas)$/.test(n.localName)) { let d = null; if (!sized(n)) return; try { d = n.contentDocument } catch { } if (d?.body?.innerText.trim()) { end(); out.push(...texts(d.body, near), '') } else if (near && !/button|express|messag/i.test(n.src || '')) blind = true; return }
      let apart = !through && s.display !== 'inline'; if (apart || n.localName === 'br') end()
      if (n.localName === 'input') { if (n.type !== 'hidden' && !ticks(n)) out[out.length - 1] += ' ' + n.value } else if (n.localName === 'select') { end(); for (let o of n.selectedOptions) out.push(o.text, '') } else if (n.localName === 'textarea') out[out.length - 1] += ' ' + n.value
      else { let r = open(n); if (near && !r && n.localName.includes('-') && sized(n) && !n.innerText.trim() && !n.children.length) blind = true; out[out.length - 1] += drawing(n, '::before'); for (let c of r && !n.shadowRoot ? r.childNodes : inside(n)) walk(c); out[out.length - 1] += drawing(n, '::after') }
      if (apart) end()
    }
    walk(root); return out.map(t => squash(t, 400)).filter(Boolean)
  }
  const glued = root => String(root.innerText).split('\n').map(t => squash(t, 400)).filter(Boolean)
  const called = root => [...root.querySelectorAll('button,a,img,input,[role="button"],[aria-label],[title]')].filter(x => x !== e && drawn(x)).flatMap(x => { let n = [x.getAttribute('aria-label'), x.getAttribute('alt'), x.getAttribute('title')]; return n.map(t => squash(t, 200)).filter(Boolean) })
  for (let x of partsOf(form)) {
    if (x === e || x.disabled || /^(?:submit|image|button|reset|fieldset|output)$/.test(x.type) || x.localName === 'button') continue
    if (ticks(x)) { if (!x.checked) continue; ticked.push(labelOf(x), x.name) }
    own.push([x.name || '', String(x.value ?? '')])
  }
  const next = (x, way) => { for (let n = 0; x && n < 4 && x !== document.body && !/^(?:main|body)$/.test(x.localName); x = up(x), n++) { let p = x[way]; while (p && !(squash(p.innerText) || p.querySelector('img,iframe') || p.localName.includes('-'))) p = p[way]; if (p) return p } return null }   // what stands just before and after the form
  let box = form; while (box && up(box) && box !== document.body && up(box) !== document.body && squash(up(box).innerText, 5000).length < 1500) box = up(box)
  return { form: !!form, ids: [e.id, e.className, form && attr(form, 'id'), form && attr(form, 'name'), form && attr(form, 'class')].map(t => String(t || '')), about: ['aria-describedby', 'aria-details', 'aria-errormessage'].flatMap(k => (e.getAttribute(k) || '').split(/\s+/)).filter(Boolean).map(i => squash(e.getRootNode().getElementById?.(i)?.textContent, 400)).filter(Boolean), how: (e.getAttribute('formmethod') || form && attr(form, 'method') || 'get').toLowerCase(), target: e.getAttribute('formtarget') || form && attr(form, 'target') || '', own, ticked, beside: box ? [...texts(box, true), ...called(box)] : [], glued: box ? glued(box) : [], links: box ? [...box.querySelectorAll('a[href]')].filter(a => a.origin === location.origin && /\/(?:p|pd|dp|gp\/product|products?|items?|artikel|produkte?|produits?|productos?|prodott[oi]|producten|produk\w*|tuote)\//i.test(a.pathname)).flatMap(a => [...texts(a), ...glued(a), ...called(a)]) : [], leads: factsOf(e).links, close: form ? [form, next(form, 'previousElementSibling'), next(form, 'nextElementSibling')].filter(Boolean).flatMap(x => { let links = [...x.querySelectorAll('a[href]')].flatMap(a => texts(a)); return [...texts(x, true), ...called(x)].filter(t => !links.includes(t)) }) : [], blind, away: [...document.querySelectorAll('a[href]')].filter(drawn).flatMap(a => texts(a)), page: document.body ? [...texts(document.body), ...glued(document.body), ...called(document.body)] : [], heads: [document.title, ...[...document.querySelectorAll('h1,h2')].filter(shown).map(x => squash(said(x), 200))] }
}
// Sends the form as it was looked at, to the address that was looked at. What scripts of the page would do with a press does not happen.
function leadOn(e) { const set = Element.prototype.setAttribute, f = e.form; let x = null; if (e.name) { x = document.createElement('input'); x.type = 'hidden'; x.name = e.name; x.value = e.value; Element.prototype.append.call(f, x) } if (e.hasAttribute('formaction')) set.call(f, 'action', e.getAttribute('formaction')); if (e.hasAttribute('formmethod')) set.call(f, 'method', e.getAttribute('formmethod')); HTMLFormElement.prototype.submit.call(f); x?.remove() }
const sendsOf = e => partsOf(e.form).filter(x => /^(?:submit|image)$/.test(x.type) && !x.disabled).map(factsOf)
// Whether the page asks for something private anywhere, also in web components and in frames of the same site: '', password or card (a card, a code, a paper). A field for a gift or customer card that is still empty does not count.
function privacy() {
  const EMPTY = /gift|loyalty|member|customer|club|bonus|reward|geschenk|kundenkart|cadeau|regalo|fidel|presente|omaggio/i
  let out = ''
  const look = (root, inner) => {
    for (let e of root.querySelectorAll('*')) {
      if (out === 'password') return
      if (e.localName === 'iframe' || e.localName === 'frame') { let d = null; try { d = e.contentDocument } catch { } if (d?.body && sized(e) && drawn(e)) look(d, true) }
      let r = open(e); if (r) look(r, inner)
      let kind = ['input', 'select', 'textarea'].includes(e.localName) || e.isContentEditable ? kindOf(e) : ''
      if (kind !== 'text field' && kind !== 'list' || e.disabled && !e.value) continue
      let glass = !drawn(e) && e.localName === 'input' && getComputedStyle(e).opacity === '0' && drawn(up(e) || document.body)   // a see-through field over boxes that are only drawn
      if (!sized(e) || !(drawn(e) || glass) || !inner && !placed(e)) continue
      if (e.type === 'password' && !glass) { S.once.add(e); out = 'password'; return }
      if (!secretField(e) || glass && !codeOf(e) && !/one-time/i.test(e.autocomplete) && e.type !== 'password') continue
      let calls = [...callsOf(e), e.name, e.id].join(' ')
      if (e.localName !== 'select' && (!whole(e) && EMPTY.test(calls) && !S.once.has(e) && !/cc-/.test(e.autocomplete || '') || /deliver|shipping|area|zip|postal|availab/i.test(calls) && /pin.?code/i.test(calls))) continue
      out = S.once.has(e) ? 'password' : 'card'
    }
  }
  look(document, false); return out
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
    if (kind === 'button') { if (d.submit || !f && !d.off) sends.push({ ref: refOf(e), of, label: d.label.slice(0, 160), to: d.to || '', off: !!d.off, form: !!d.submit, names: (n => [n.seen, ...n.others].filter(Boolean))(namesOf(e)), gives: d.submit ? givesOf(e, f) : [], get: !!f && (e.getAttribute('formmethod') || f.method) === 'get' }); continue }
    if (d.off) continue
    let q = { ref: refOf(e), of, under: above && (!f || f.contains(above)) ? squash(said(above), 120) : '', kind, label: d.label.slice(0, 200), type: e.localName === 'textarea' ? 'long' : e.type || '', auto: e.autocomplete || '', group: group(e), required: !!e.required || e.getAttribute('aria-required') === 'true' || /\*\s*$|\((?:required|pflichtfeld)\)/i.test(caption(e.labels?.[0])), secret: !!d.secret, value: (d.value || '').slice(0, 6000).toWellFormed(), hint: squash([e.placeholder, told(e)].filter(Boolean).join(' '), 200), wrong: wrong(e), max: e.maxLength > 0 ? e.maxLength : 0, low: e.min || '', high: e.max || '', long: !!d.long, rich: !!d.rich }
    if (kind === 'list') { q.options = d.options; if (e.options.length > OPTIONS) { q.more = true; if (q.value && !q.options.includes(q.value)) q.options = [...q.options, q.value] }; if (e.options[0] && !e.options[0].value) q.empty = d.options[0] }
    if (e.type === 'radio') {
      let key = e.name || q.group, g = groups.get(key), o = { ref: q.ref, label: q.label, on: e.checked }
      if (g) { g.options.push(o.label); g.refs.push(o.ref); g.required ||= q.required; g.wrong ||= q.wrong; if (o.on) g.value = o.label; continue }
      q = { ...q, kind: 'choice', label: q.group || e.name || q.label, options: [o.label], refs: [o.ref], value: o.on ? o.label : '' }; groups.set(key, q)
    }
    out.push(q)
  }
  let alerts = [...document.querySelectorAll('[role="alert"],[aria-live="assertive"]')].filter(shown).map(e => squash(said(e), 300)).filter(Boolean).slice(0, 5)
  return { questions: out.slice(0, 150), sends: sends.slice(0, 60), alerts, more: out.length > 150 || all.length > 1200, gate: asksWho(), born: performance.timeOrigin, at: location.href }
}
if (op === 'private') return { private: laidOut(privacy) }
if (op === 'form') return laidOut(form)
if (op === 'read') { let short = await reveal(); return { ...laidOut(read), short } }
let e = laidOut(() => found(ref)); if (!e) return { gone: true }
// What may not be pressed here, whoever says so. Only in the tab that the person shares.
let leads = false   // this button only leads on, and is pressed as one that does
function barred(how = op) {
  if (!S.may || how === 'fill' && e.localName !== 'select') return null
  if (how === 'click' && /^checkout(?:\n|$)/.test(value)) try { let v = laidOut(() => S.may({ ...factsOf(e), ...besideOf(e), things: value.split('\n').slice(1) }, 'checkout'))   // things: what was read as the content of the cart
   ; leads = !!v?.leads; return leads ? null : v || { pays: true } } catch { return { pays: true } }
  try { return laidOut(() => how === 'fill' ? S.may({ seen: value }, how) : S.may(factsOf(e), how, how === 'enter' ? sendsOf(e) : [])) } catch { return { left: true } }   // a form can hide what it is behind names of its fields
}
if (op === 'describe') { let no = ['button', 'tick box'].includes(kindOf(e)) && barred('click'); return no || laidOut(() => ({ ...describe(e), at: location.href, near: near(e), ...leads && { leads: true } })) }
{ let no = barred(); if (no) return no }
// What the owner agreed to must still be what is there: the same page, the same control with the same name and content, in the same place.
const asked = JSON.parse(expect), same = () => laidOut(() => { let n = near(e); return e.isConnected && shown(e) && location.href === asked.at && JSON.stringify(describe(e)) === JSON.stringify(asked.was) && (n[0] === asked.near[0] || n[1] === asked.near[1]) })
if (!same()) return { changed: true }
e.scrollIntoView({ block: 'center' }); let mark = faces(e)[0] || e, old = mark.style.outline; mark.style.outline = '3px solid #375dc5'; await new Promise(r => setTimeout(r, 350)); mark.style.outline = old
if (!same()) return { changed: true }
e.scrollIntoView({ block: 'center' })   // looking at the page laid out all of it, which can have moved what is shown
if (covered(e)) return { covered: true }
if (S.halt?.()) return { over: true }
if (op === 'click') {
  if (leads) { if (!same()) return { changed: true }; let no = barred(); if (no) return no; leadOn(e); return { ok: true } }
  if (S.may && kindOf(e) === 'link') { let to = e.href, no = barred(); if (no) return no; location.assign(to); return { ok: true } }   // its address as it was looked at, and nothing that the page does with the click
  if (e.localName === 'a' && e.target) e.target = '_self'
  e.focus?.()
  if (S.may) { if (!same()) return { changed: true }; let no = barred(); if (no) return no; if (covered(e)) return { covered: true } }   // a page can change a button when it is gone to
  if (e.getAttribute('role') === 'combobox') for (let t of ['mousedown', 'mouseup']) e.dispatchEvent(new MouseEvent(t, { bubbles: true, cancelable: true }))   // some open on the press, not on the click
  { let no = barred(); if (no) return no }
  e.click()
}
else if (op === 'enter') { let f = e.form; if (!f) return { noform: true }; HTMLFormElement.prototype.requestSubmit.call(f) }
else if (op === 'fill') {
  if (laidOut(() => secretField(e))) return { secret: true }; e.focus()
  if (e.localName === 'select') { let o = [...e.options].find(o => squash(o.text) === squash(value)) || [...e.options].find(o => o.value === value); if (!o) return { nooption: true }; e.value = o.value }
  else if (e.isContentEditable) e.innerText = value
  else Object.getOwnPropertyDescriptor(e.localName === 'textarea' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype, 'value').set.call(e, value)
  e.dispatchEvent(new InputEvent('input', { bubbles: true, data: value })); e.dispatchEvent(new Event('change', { bubbles: true }))
}
return { ok: true, now: laidOut(() => describe(e).value) }
