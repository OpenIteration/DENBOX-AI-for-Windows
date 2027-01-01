// DENBOX Tab: lets DENBOX AI, a program on this computer, read one tab that the person shared by pressing Share this tab. docs/TAB_SHARING.md.
// It may see a tab only because the person pressed its button there (activeTab), and only while that tab stays on the same site. It keeps nothing: when the
// browser ends this worker, the connection to DENBOX AI ends with it and nothing is shared any more. DENBOX AI is reached through a small program, never over the network.
const HOST = 'local.denbox.tab', VERSION = 1, MOST = 900000   // bytes of one answer. The browser and DENBOX AI both refuse more than 1 MB
let host = null, said = 0, heard = 0      // the connection, and the numbers of the last message each way
let app = 'closed', ask = null, grant = null, note = ''   // app: closed, opening, open, or why not. ask: what DENBOX AI asks for. grant: the one tab that is shared
const popups = new Set()

const say = v => { if (host) host.postMessage({ ...v, n: ++said }) }
const view = () => ({ app, note, ask: ask && { id: ask.id, purpose: ask.purpose, access: ask.access, minutes: ask.minutes, site: ask.site }, grant: grant && { tab: grant.tab, site: grant.site, access: grant.access, purpose: grant.purpose, until: grant.until, why: grant.why } })
const show = () => { for (const p of popups) p.postMessage(view()) }
const text = (v, most) => typeof v === 'string' ? v.slice(0, most) : ''

function reach() {
  if (host) return
  app = 'opening'; ask = null; note = ''; said = heard = 0
  const mine = host = chrome.runtime.connectNative(HOST)
  mine.onMessage.addListener(m => { if (host === mine) hear(m) })
  mine.onDisconnect.addListener(() => {
    const why = chrome.runtime.lastError?.message || ''
    if (host !== mine) return
    host = null; ask = null; if (grant) halt(grant); drop()
    if (app === 'opening' || app === 'open') app = /not found|forbidden|failed to start/i.test(why) ? 'missing' : 'away'
    show()
  })
  say({ op: 'hello', v: VERSION, version: chrome.runtime.getManifest().version, browser: /\bEdg\//.test(navigator.userAgent) ? 'edge' : 'chrome' })
}
/// When nothing is shared and nobody looks, there is no connection.
function rest() { if (!popups.size && !grant && !sharing && host) { const was = host; host = null; ask = null; app = 'closed'; was.disconnect() } }

function mark() { if (grant) { chrome.action.setBadgeText({ tabId: grant.tab, text: grant.why ? '!' : 'ON' }).catch(() => {}); chrome.action.setBadgeBackgroundColor({ tabId: grant.tab, color: grant.why ? '#9a5b00' : '#1f6f43' }).catch(() => {}); chrome.action.setTitle({ tabId: grant.tab, title: 'This tab is shared with DENBOX AI' }).catch(() => {}) } }
function drop() {
  const was = grant; grant = null; if (!was) return
  chrome.action.setBadgeText({ tabId: was.tab, text: '' }).catch(() => {}); chrome.action.setTitle({ tabId: was.tab, title: '' }).catch(() => {})
}
/// What was begun in the tab and has not been pressed or typed yet does not happen any more.
function halt(g) { chrome.scripting.executeScript({ target: { tabId: g.tab }, func: id => globalThis.denboxTab?.halt(id), args: [g.id] }).catch(() => {}) }
function end(why) { const was = grant; if (!was) return; halt(was); drop(); say({ op: 'gone', grant: was.id, tab: was.tab, why }); show(); rest() }

// ---- what DENBOX AI says
function hear(m) {
  if (!m || typeof m !== 'object') return
  if (m.n === undefined && heard === 0 && (m.op === 'away' || m.op === 'stranger')) { app = m.op; return show() }   // from the small program itself, which found no DENBOX AI
  if (!Number.isSafeInteger(m.n) || m.n <= heard) return   // an old message, or one that was there before
  heard = m.n
  if (m.op === 'waiting') { app = 'open'; ask = m.ask && typeof m.ask.id === 'string' ? { id: m.ask.id, purpose: text(m.ask.purpose, 300), access: ['fill', 'open'].includes(m.ask.access) ? m.ask.access : 'read', minutes: Number(m.ask.minutes) || 0, site: text(m.ask.site, 200), salt: text(m.ask.salt, 100) } : null; return show() }
  if (m.op === 'off') { app = 'missing'; ask = null; return show() }   // the person did not allow this browser, or took it back
  if (m.op === 'update') { app = 'update'; return show() }
  if (m.op === 'no') { note = text(m.why, 300); if (pending?.ask === m.ask) pending = null; sharing = 0; show(); return rest() }
  if (m.op === 'granted') return granted(m)
  if (!grant || m.grant !== grant.id) return m.op === 'read' || m.op === 'act' ? say({ op: 'answer', re: m.n, grant: text(m.grant, 100), over: true }) : undefined
  if (m.op === 'end') { note = text(m.why, 300); halt(grant); drop(); show(); return rest() }
  if (m.op === 'state') { grant.why = text(m.why, 300); mark(); return show() }
  if (m.op === 'read' || m.op === 'act') return answer(m)
}

// ---- sharing: only from the popup, for the tab and the site that stood in it
let pending = null, sharing = 0   // sharing: until when an answer of DENBOX AI to Share is waited for, also if the popup is closed meanwhile
const site = url => { try { const u = new URL(url); return u.protocol === 'https:' || u.protocol === 'http:' && ['127.0.0.1', 'localhost'].includes(u.hostname) ? u.origin : '' } catch { return '' } }
async function share(m) {
  const mine = sharing = Date.now(); setTimeout(() => { if (sharing === mine) { sharing = 0; pending = null; rest() } }, 10000)
  if (!await offer(m)) { sharing = 0; show(); rest() }
}
async function offer(m) {
  const a = ask; note = ''
  if (!a || a.id !== m.ask) { note = 'DENBOX AI does not ask for this any more.'; return false }
  let t; try { t = await chrome.tabs.get(m.tab) } catch { t = null }
  if (!t || !site(t.url) || site(t.url) !== m.origin) { note = 'The page changed. Look at what it is now, and press the button again.'; return false }
  let v; try { v = await inside(m.tab, 'look', { salt: a.salt }) } catch { v = null }
  if (!v || v.origin !== m.origin) { note = 'This page cannot be read by the browser extension, so it was not shared.'; return false }
  if (!host || ask !== a) return false
  pending = { ask: a.id, tab: m.tab, origin: m.origin, access: a.access, purpose: a.purpose, minutes: a.minutes, salt: a.salt, marks: v.marks }
  say({ op: 'share', ask: a.id, tab: m.tab, origin: m.origin, marks: v.marks }); return true
}
function granted(m) {
  const p = pending; pending = null; sharing = 0
  if (!p || p.ask !== m.ask || typeof m.grant !== 'string') return say({ op: 'gone', grant: text(m.grant, 100), tab: p?.tab ?? 0, why: 'stopped' })
  drop(); ask = null; note = ''
  const until = Math.min(Number(m.until) || 0, Date.now() + Math.min(p.minutes, 30) * 60000)
  grant = { id: m.grant, tab: p.tab, origin: p.origin, site: new URL(p.origin).host, access: p.access, purpose: p.purpose, salt: p.salt, marks: p.marks, until, why: '', end: performance.now() + until - Date.now() }   // end: by a clock that nobody sets back
  const id = grant.id; setTimeout(() => { if (grant?.id === id) end('over') }, Math.max(0, until - Date.now()))
  mark(); show(); checked()   // it may have gone on while DENBOX AI was asked
}

// ---- in the tab
async function inside(tab, how, given) {
  const target = { tabId: tab }
  await chrome.scripting.executeScript({ target, files: ['page.js', 'tab.js'] })
  const [r] = await chrome.scripting.executeScript({ target, func: (how, given) => globalThis.denboxTab[how](given), args: [how, given] })
  if (!r || !r.result) throw new Error('no answer')
  return r.result
}
const wait = ms => new Promise(r => setTimeout(r, ms))
/// The tab once it is no longer loading. Its address can be seen only as long as the browser lets this extension see the tab, which ends on another site.
async function settled(g, most = 20000) {
  for (let end = Date.now() + most; ; await wait(150)) {
    let t; try { t = await chrome.tabs.get(g.tab) } catch { return 'closed' }
    if (t.status === 'complete') return t.url ? site(t.url) !== g.origin ? 'elsewhere' : '' : g.aim ? 'lost' : 'elsewhere'
    if (Date.now() > end) return 'slow'
  }
}
/// After each page that was loaded, and each change of the address: still this site, and which account now. No text of the page goes out here.
let looks = 0
/// A name can come late, or come back. Until then the app says that nobody is known; it takes that back as soon as the page does.
async function later(g, mine, marks) {
  for (const ms of [1500, 1500, 2000, 3000, 5000, 8000, 10000]) {
    await wait(ms); if (grant !== g || mine !== looks) return
    let v; try { v = await inside(g.tab, 'look', { salt: g.salt, marks: g.marks }) } catch { return }
    if (grant !== g || mine !== looks || v.origin !== g.origin) return
    if (JSON.stringify(v.marks) !== JSON.stringify(marks)) { marks = v.marks; say({ op: 'moved', grant: g.id, tab: g.tab, origin: v.origin, marks }) }
    if (!v.why) return
  }
}
async function checked() {
  const g = grant, mine = ++looks; if (!g) return
  const now = await settled(g); if (grant !== g || mine !== looks) return
  if (['closed', 'elsewhere', 'lost'].includes(now)) return end(now)
  if (now) return
  let v; try { v = await inside(g.tab, 'look', { salt: g.salt, marks: g.marks }) } catch { return }   // the next reading looks again before it says anything
  if (grant !== g || mine !== looks) return
  if (v.origin !== g.origin) return end('elsewhere')
  say({ op: 'moved', grant: g.id, tab: g.tab, origin: v.origin, marks: v.marks })
  if (v.why) later(g, mine, v.marks)
}
async function answer(m) {
  const g = grant, back = v => { if (host && (v.over || grant === g)) { let a = { ...v, op: 'answer', re: m.n, grant: g.id }; if (new TextEncoder().encode(JSON.stringify(a)).length > MOST) a = { op: 'answer', re: m.n, grant: g.id, big: true }; say(a) } }
  if (Date.now() >= g.until || performance.now() >= g.end) { back({ over: true }); return end('over') }
  if (m.tab !== g.tab || m.origin !== g.origin || m.op === 'act' && !(g.access === 'fill' || g.access === 'open' && ['open', 'back', 'read', 'describe', 'form'].includes(m.act))) return back({ over: true })
  let now = await settled(g); if (grant !== g) return
  if (['closed', 'elsewhere', 'lost'].includes(now)) return end(now)
  if (now) return back({ failed: 'The page is still loading.' })
  if (m.marks) g.marks = m.marks
  const given = { origin: g.origin, grant: g.id, marks: m.marks, salt: g.salt, op: m.act, ref: m.ref, value: m.value, expect: m.expect, ...m.act === 'open' && { url: text(m.url, 8000) } }
  let v
  try {
    if (m.op === 'read') v = await inside(g.tab, 'read', given)
    else if (m.act === 'open' || m.act === 'back') {
      v = await inside(g.tab, 'may', given); if (grant !== g) return   // the same looks as before any other step
      if (v.ok && m.act === 'open') { if (site(m.url) !== g.origin) v = { blocked: text(m.url, 200) }; else { await chrome.tabs.update(g.tab, { url: m.url }); v = { ok: true } } }
      else if (v.ok) v = await chrome.tabs.goBack(g.tab).then(() => ({ ok: true, can: true }), () => ({ ok: true, can: false }))
    } else v = await inside(g.tab, 'act', given)
  } catch { v = m.op === 'act' && !['read', 'describe', 'form'].includes(m.act) ? { ok: true } : { failed: 'The page went on to another one meanwhile.' } }   // a step after which the page was gone before it could answer: the next reading shows what came of it
  if (grant !== g) return
  if (m.op === 'act' && ['open', 'back', 'click', 'enter', 'fill'].includes(m.act) && v.ok) {   // what it led to: still this site, still this account
    await wait(m.act === 'fill' ? 50 : 300); now = await settled(g); if (grant !== g) return
    if (['closed', 'elsewhere', 'lost'].includes(now)) return end(now)
    const look = () => inside(g.tab, 'look', { salt: g.salt, marks: g.marks })
    try { v = { ...v, ...await look().catch(async () => { await wait(500); const at = await settled(g); if (at) throw new Error(at); return look() }) } } catch { v = { lost: true } }   // the browser shows that it could not load the page: there is nothing to look at
    if (grant !== g) return
  }
  if (v.elsewhere) return end('elsewhere')
  let t; try { t = await chrome.tabs.get(g.tab) } catch { return end('closed') }
  delete v.why
  if (v.account && v.account !== 'other') later(g, looks, v.marks)
  if (v.private || v.account) return back({ ...v, at: g.origin + '/' })   // nothing of the page, so not its name or its whole address either
  back({ ...v, at: text(t.url, 4000), title: text(t.title, 300) })
}

// ---- what happens to the shared tab. For all others nothing is looked at
chrome.tabs.onUpdated.addListener((id, change, tab) => { if (grant?.tab !== id || !(change.status || change.url)) return
  if (change.status === 'loading') grant.aim = site(change.url ?? tab?.url ?? '') === grant.origin   // where it goes to can be seen only for this site. If the tab cannot be seen any more after that, the page did not load, or the shop sent it on
  mark(); checked() })
chrome.tabs.onRemoved.addListener(id => { if (grant?.tab === id) end('closed') })
chrome.tabs.onReplaced.addListener((now, before) => { if (grant?.tab === before) end('closed') })

chrome.runtime.onConnect.addListener(p => {
  if (p.name !== 'popup' || p.sender?.id !== chrome.runtime.id || p.sender?.url?.split(/[?#]/)[0] !== chrome.runtime.getURL('popup.html')) return p.disconnect()
  popups.add(p); note = ''
  p.onDisconnect.addListener(() => { popups.delete(p); rest() })
  p.onMessage.addListener(m => {
    if (m.do === 'share') share(m)
    else if (m.do === 'notnow') { if (ask && ask.id === m.ask) { say({ op: 'notnow', ask: ask.id }); ask = null; show() } }
    else if (m.do === 'stop') end('stopped')
  })
  try { reach() } catch { host = null; app = 'missing' }
  p.postMessage(view())
})
