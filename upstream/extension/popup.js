// What the person sees when they press the button of the extension. It only shows and asks: the worker does the rest. Every text from DENBOX AI or a page is put in as plain text.
const at = id => document.getElementById(id), show = (id, on) => { at(id).hidden = !on }
const SAYS = {
  opening: 'Looking for DENBOX AI…',
  missing: 'This browser is not joined to DENBOX AI yet. In DENBOX AI, open Preferences, Privacy, and allow sharing a tab with this browser. Then press this button again.',
  away: 'DENBOX AI is not open. Open it, and press this button again.',
  stranger: 'What answered could not show that it is your DENBOX AI, so nothing was shared. Close DENBOX AI, open it, and press this button again.',
  update: 'This extension and DENBOX AI are not of the same version. Load the extension again from the folder that DENBOX AI shows you.'
}
const MAY = {
  read: 'Read this tab, also after you go to other pages of this site in it. It cannot press or type anything.',
  open: 'Read this tab and open other pages of this site in it, without asking each time. It cannot press or type anything.',
  fill: 'Read this tab and open other pages of this site in it, without asking each time. Before it types or presses something, or opens an address that may do more than show a page, it asks you in DENBOX AI. It never pays.'
}
const worker = chrome.runtime.connect({ name: 'popup' })
let tab = null, now = null, busy = false, focused = ''
const site = url => { try { const u = new URL(url); return u.protocol === 'https:' || u.protocol === 'http:' && ['127.0.0.1', 'localhost'].includes(u.hostname) ? u : null } catch { return null } }
const clock = ms => new Date(ms).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })

function draw() {
  if (!now || !tab) return
  const here = site(tab.url), { grant, ask, app } = now, mine = grant && grant.tab === tab.id
  let head = 'DENBOX AI', says = SAYS[app] || '', facts = null, first = ''
  if (grant) {
    head = mine ? 'This tab is shared' : 'Another tab is shared'
    says = grant.why || (mine ? 'DENBOX AI can read this tab until you stop it.' : 'DENBOX AI reads that tab, not this one.')
    facts = { site: grant.site, purpose: grant.purpose, access: MAY[grant.access], until: clock(grant.until) }; first = 'stop'
  }
  if (!grant && app === 'open' && !ask) says = 'DENBOX AI has not asked for a tab. Ask it something in its chat first. Nothing is shared in this browser.'
  if (ask) {
    if (!here) { head = 'This page cannot be shared'; says = 'Only pages whose address begins with https can be shared. Go to the page you want to share, and press this button there.' }
    else {
      head = 'Share this tab with DENBOX AI?'; first = 'share'
      says = grant ? (mine ? 'It is shared for something else now. That ends then.' : 'Then the other tab is not shared any more.') : ask.site && ask.site.replace(/^www\./, '') !== here.host.replace(/^www\./, '') ? 'DENBOX AI asked for ' + ask.site + '. This is another site.' : 'DENBOX AI on this computer asks to use this one tab.'
      facts = { site: here.host, purpose: ask.purpose, access: MAY[ask.access], until: ask.minutes + ' minutes from now, or until you stop it, close the tab, or go to another site' }
    }
  }
  at('head').textContent = head; at('says').textContent = says; at('note').textContent = now.note; show('note', !!now.note); show('facts', !!facts); show('never', !!facts)
  if (facts) for (const k of Object.keys(facts)) at(k).textContent = facts[k]
  show('share', first === 'share'); show('notnow', first === 'share'); show('stop', !!grant); at('stop').classList.toggle('first', first === 'stop'); show('buttons', !!first || !!grant)
  at('share').disabled = busy && !now.note
  if (first && first !== focused) { focused = first; at(first === 'share' ? 'notnow' : first).focus() }   // no yes by an accidental Return
}
worker.onMessage.addListener(v => { if (v.note || !v.ask) busy = false; now = v; draw() })
worker.onDisconnect.addListener(() => { now = { app: 'away', ask: null, grant: null, note: '' }; draw() })
at('share').addEventListener('click', e => { if (!e.isTrusted || busy || !now?.ask) return; busy = true; at('share').disabled = true; worker.postMessage({ do: 'share', ask: now.ask.id, tab: tab.id, origin: site(tab.url).origin }) })
at('notnow').addEventListener('click', () => { worker.postMessage({ do: 'notnow', ask: now.ask.id }); close() })
at('stop').addEventListener('click', () => worker.postMessage({ do: 'stop' }))
chrome.tabs.query({ active: true, currentWindow: true }).then(([t]) => { tab = t || { id: -1, url: '' }; draw() })
