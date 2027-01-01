// Gives the page the same bridge as on the Mac: webkit.messageHandlers.bridge.postMessage(text) and receive(data).
// WebView2 runs this before any script of a new document. Only the app's own page gets the bridge.
(() => {
  // WebRTC and WebTransport can send without a request that the host sees, and the page needs neither. They go in every document, also in a frame.
  for (const name of ['RTCPeerConnection', 'webkitRTCPeerConnection', 'WebTransport']) delete window[name]
  if (window !== window.top || location.href.split('#')[0] !== 'PAGE') return
  const host = window.chrome.webview, unseen = []   // unseen: what the page confirmed as drawn while its window lay in the taskbar. It is said when the window is back
  let inSight = true
  // A dropped or pasted file goes in parts, each small enough for one message. The service asks for every next one, so nothing else waits long.
  const PART = 900000   // characters of Base64; four of them are three bytes
  const sending = []
  const sendPart = () => {
    const f = sending[0]
    if (!f) return
    const data = f.data.slice(f.at, f.at + PART), last = f.at + PART >= f.data.length
    host.postMessage(JSON.stringify({...f, data, at: f.at / 4 * 3, last}))
    f.at += PART
    if (last) { sending.shift(); sendPart() }
  }
  const sent = v => {   // what the page is told about the file that is on its way
    if (!sending[0] || ![].concat(v.nextPart ?? v.prepareFailed ?? []).includes(sending[0].tokens[0])) return
    if (v.nextPart === undefined || !preparing.some(p => p.token === v.nextPart)) sending.shift()   // refused, or cancelled on the page
    sendPart()
  }
  // 3D scenes. What the page sends about one can be larger than a message, with its pictures or as a film in frames. Then `data` goes ahead in parts, and the answer to each asks for the
  // next one; the message follows with the number of its parts. What the page sends meanwhile waits behind it, so everything keeps its order. A large scene, or a project with much text, comes back in parts, too.
  const SMALL = 300000, SLICE = 675000   // characters that surely fit into one message, whatever they are; bytes of a part, which are 900000 characters of Base64
  // What was sent and not yet answered is noted, so that the page hears of it when the service ends in the middle. As on the page (scene.js), an answer belongs to the first one of its kind.
  const ANSWER = {list: 'list', rename: 'list', delete: 'list', create: 'view', open: 'view', restore: 'view', save: 'saved', revisions: 'revisions', checkpoint: 'revisions', ask: 'reply', sceneImport: 'imported', sceneSave: 'file'}
  const scenes = []
  let going = null, parts = 0, coming = [], posted = [], shownRoom = null
  const scenePost = m => {
    const op = m.op || m.action
    if (op === 'stop') posted = posted.filter(p => p !== 'ask')   // the page does not wait for it any more
    else posted.push(op)
    host.postMessage(JSON.stringify(m))
  }
  const sceneAnswered = v => {
    if (v.rows && v.current !== shownRoom) { shownRoom = v.current; posted = [] }   // in another chat the page lets go of all it waited for
    const x = v.scene
    if (!x) return v
    const kind = x.saved?.format ? 'file' : ['list', 'view', 'saved', 'revisions', 'reply', 'imported'].find(k => k in x)
    const n = posted.findIndex(op => x.error ? op === x.error.op : kind && ANSWER[op] === kind)
    if (n >= 0) posted.splice(n, 1)
    return v
  }
  const base64 = bytes => { let s = ''; for (let i = 0; i < bytes.length; i += 32768) s += String.fromCharCode(...bytes.subarray(i, i + 32768)); return btoa(s) }
  const scenePart = () => {
    const at = going.at, data = going.slice(at)
    going.at += SLICE
    going.last = going.at >= going.size
    host.postMessage(JSON.stringify({action: 'scenePart', part: going.message.part, at, data, last: going.last}))
  }
  const sceneSend = text => {
    if (going) { scenes.push(text); return }
    const all = JSON.parse(text), {data, ...message} = all
    if (text.length <= SMALL || typeof data !== 'string') { scenePost(all); return }
    message.part = ++parts
    if (message.action === 'sceneSave') going = {message, at: 0, size: data.length / 4 * 3, slice: at => data.slice(at / 3 * 4, (at + SLICE) / 3 * 4)}   // it is Base64 already
    else { const bytes = new TextEncoder().encode(data); going = {message, at: 0, size: bytes.length, slice: at => base64(bytes.subarray(at, at + SLICE))} }
    scenePart()
  }
  const sceneHeard = v => {   // what the page is to receive, or nothing
    const p = v.scenePart
    if (!p) return sceneAnswered(v)
    if (!('part' in p)) {
      if (!p.at) coming = []
      coming.push(p.data)
      if (!p.last) return
      const whole = coming.join('')
      coming = []
      return sceneAnswered(JSON.parse(whole))
    }
    if (going?.message.part !== p.part) return
    if (p.whole && !going.last) { scenePart(); return }
    scenePost(going.message)   // also when a part was refused: the answer to the message says why
    going = null
    while (!going && scenes.length) sceneSend(scenes.shift())
  }
  const sceneLost = open => {   // the service was started again. What was on its way is gone, and the page still waits for an answer
    const at = posted.lastIndexOf(open), kept = at < 0 ? [] : posted.splice(at, 1)   // `open`: its file window is still there, so the answer comes when that is closed
    const lost = [...posted, ...[going?.message, ...scenes.map(t => JSON.parse(t))].filter(Boolean).map(m => m.op || m.action)]
    going = null; scenes.length = 0; coming = []; posted = kept
    return lost.map(op => ({scene: {error: {kind: 'refused', op, message: 'A part of DENBOX AI stopped before this was done. Try it again.'}}}))
  }
  // end of the 3D scenes
  // A setting works on the page at once. An answer that was made before the last press comes later and would undo it for a moment: the list on the left closes again
  // under the hands, and the focus is lost. So for ten seconds what was chosen here counts more than what an answer says.
  const chosen = new Map()
  const keep = prefs => { for (const [key, [value, until]] of chosen) if (Date.now() < until) prefs[key] = value; else chosen.delete(key) }
  // Whoever asks for a new chat writes at once, while the page still has the old one until the answer comes. What is written until then belongs to the new chat: it is not
  // saved with the old one, which would put words for a temporary chat on the disk, it moves on with the box, and a message that was sent goes when the new chat is there.
  let opening = 0, before = '', early = null
  const written = text => text.startsWith(before) ? text.slice(before.length) : text   // without the draft of the old chat
  const opened = (v, take) => {
    const there = v.rows && v.rooms && !all.some(r => r[0] === v.current), text = written(q.value)
    take(v)
    if (there && current === v.current) {
      before = ''
      if (text) q.value = text
      if (--opening) return
      if (early?.q.trim()) postMessage(JSON.stringify({...early, room: current}))
    }
    else if (v.notice) {   // refused, or the service was started again: there will be no new chat
      opening = 0
      if (early && !q.value) q.value = before + early.q
    }
    else return
    early = null
    q.oninput()
  }
  // DENBOX replies: from Send to the receipt, and the line about an answer (docs/REPLIES.md). It stands here only until the page of the Mac app does the same by itself.
  // One entry for each message without a receipt. The steps and times are those of page() in service/replies.py; tests/test_replies.py compares the two.
  const REPLY_TAKEN = ['accepted_saved', 'accepted_in_memory', 'waiting_for_model', 'awaiting_consent'], REPLY_ASK = 2000, REPLY_OFFER = 8000
  const REPLY_SAYS = {checking: 'I’m checking whether your message arrived. Your draft is still here.', unknown: 'I can’t confirm that your message arrived. Your text is still here.', not_arrived: 'Your message did not arrive. Your text is still here.'}
  const replyDesk = ({post, say, back, later}) => {
    const open = new Map()
    const look = mid => {
      const m = open.get(mid)
      if (!m) return
      if (m.step === 'sending') { m.step = 'checking'; post({action: 'askStatus', mid}); say('checking', mid); later(() => look(mid), REPLY_OFFER - REPLY_ASK) }
      else if (m.step === 'checking') { m.step = 'offering'; post({action: 'askStatus', mid}); say('unknown', mid) }
    }
    return {
      sent(mid, message) { open.set(mid, {...message, step: 'sending'}); later(() => look(mid), REPLY_ASK) },
      receipt({mid, status}) {
        const m = open.get(mid)
        if (!m || status === 'cannot_tell') return   // the text stays, and it is asked again
        open.delete(mid)
        if (REPLY_TAKEN.includes(status)) return say('', mid)
        say(status === 'unknown' ? 'not_arrived' : '', mid)
        if (!m.given) back(m)
      },
      given(room) { const m = [...open.values()].find(m => !m.given && (room == null || m.room === undefined || m.room === room)); if (m) m.given = true },   // the service gave the text back itself, and its receipt comes next
      take(mid) { const m = open.get(mid); if (m) { open.delete(mid); say('', mid); if (!m.given) back(m) } },   // the person takes the text back
      lost() { for (const [mid, m] of open) if (m.step !== 'offering') { m.step = 'checking'; post({action: 'askStatus', mid}); say('checking', mid) } },   // the service was started again
      waits: () => open.size
    }
  }
  const replyNumber = () => 'm' + [...crypto.getRandomValues(new Uint8Array(16))].map(n => n.toString(16).padStart(2, '0')).join('')
  // The line stands above the message box, not in the chat: it is in no copy, no question to a model and nothing that is read aloud with an answer.
  const replyLine = ({place, post, press, make}) => {
    let own = null, now = null, told = null
    const draw = fresh => {
      const v = own || told || now
      place.hidden = !v?.text
      place.setAttribute('aria-live', fresh ? 'polite' : 'off')   // a number that grew is not read aloud again
      if (!v?.text) return place.replaceChildren()
      if (place.firstChild?.nodeName !== 'SPAN' || place.dataset.of !== v.of) { place.replaceChildren(); make(place, 'span', v.text); for (const a of v.actions || []) make(place, 'button', a.label).onclick = () => press(v, a.do); place.dataset.of = v.of }
      else if (place.firstChild.textContent !== v.text) place.firstChild.textContent = v.text   // the buttons stay, so that nobody clicks beside one
    }
    const mark = v => [v.turn, v.gen, ...(v.actions || []).map(a => a.do)].join()
    return {
      own(text, actions = []) { own = text ? {text, actions, of: 'own' + actions.map(a => a.do)} : null; draw(true) },
      line(v) { now = v.text ? {...v, of: mark(v)} : null; told = null; draw(v.fresh) },
      told(v) { told = {...v, actions: [...(v.happened ? [v.happened] : []), {do: 'shut', label: 'OK'}], of: 'told' + v.text}; draw(true) },
      passed(v) { if (now?.text === v.text) { now = null; draw(false) } },
      shut() { told = null; draw(false) },
      now: () => now
    }
  }
  // end of DENBOX replies
  let desk = null, unsentNow = null   // unsentNow: the number of the message that waits in the page
  const postMessage = text => {
    if (text.startsWith('{"action":"new"') && !opening++) before = q.value
    if (opening && /^{"action":"(typing|draft)"/.test(text)) return
    if (text === '{"action":"more"}' && jump) text = JSON.stringify({action: 'more', turn: jump})   // up to this message at once, not 36 at a time
    if (opening && text.startsWith('{"action":"ask"')) { const m = JSON.parse(text); early = {...m, q: written(m.q), files: [], replace: undefined, edit: undefined}; return }
    if (desk && text.startsWith('{"action":"ask"')) { const m = JSON.parse(text); if (!m.mid) { m.mid = replyNumber(); text = JSON.stringify(m) } desk.sent(m.mid, m) }
    if (desk && text.startsWith('{"action":"unsent"')) { const m = JSON.parse(text); if (!m.mid) { m.mid = replyNumber(); if (typeof current === 'number') m.room = current; text = JSON.stringify(m) } unsentNow = m.mid }
    if (text.startsWith('{"action":"pref"')) { const m = JSON.parse(text); chosen.set(m.key, [String(m.value).slice(0, 120), Date.now() + 10000]) }
    if (text.startsWith('{"action":"characterReset"')) { const own = JSON.parse(text).character + '.'; for (const key of chosen.keys()) if (key.startsWith(own)) chosen.delete(key) }
    if (text.startsWith('{"action":"stageData"')) { sending.push({...JSON.parse(text), at: 0}); if (sending.length === 1) sendPart(); return }
    if (/^{"action":"scene(Save|Import)?"/.test(text)) { sceneSend(text); return }
    // Other files are not taken yet. Their contents are left out here, so a large one still gets its answer.
    if (text.length > 100000) { const m = JSON.parse(text); if ('data' in m) { m.data = ''; text = JSON.stringify(m) } }
    // A model file is picked in a window of Windows, which the host opens. `again` means the file that was checked last; the service knows it.
    if (/"op":"(import|doctor)"/.test(text)) { const m = JSON.parse(text); if (m.action === 'models' && !m.again) text = JSON.stringify({action: m.op === 'import' ? 'modelPick' : 'modelCheck', id: m.id}) }
    if (text.startsWith('{"action":"models","op":"doctorSave"')) text = JSON.stringify({action: 'modelReport', id: JSON.parse(text).id})
    if (text.startsWith('{"action":"health","op":"export"')) text = JSON.stringify({action: 'healthReport', id: JSON.parse(text).id})   // the host asks where to save it
    if (text.startsWith('{"action":"knowledge"')) { const m = JSON.parse(text); text = JSON.stringify(m.op === 'add' ? {action: 'knowledgeAdd', id: m.id} : {action: m.action, op: m.op, id: m.id, ...m.args}) }   // the host opens the window for the documents
    // The built-in engine has its arguments as one piece of JSON: service/enginepage.py looks at them. A file is chosen in a window of Windows, which the host opens.
    if (/^{"action":"(engine|learn)"/.test(text)) { const {action, op, id, args = {}} = JSON.parse(text); if (op === 'drawn' && !inSight) return void unseen.push(text); text = JSON.stringify(op === 'export' ? {action: 'engineSave', id} : {action, op, id, data: JSON.stringify(args)}) }
    // The agent's questions and the Secure Folder have their fields in an object of their own; the bridge takes only plain ones.
    if (text.startsWith('{"action":"agent"')) {
      const {op, id, args} = JSON.parse(text), m = {action: 'agent', op, id}
      for (const k of ['ask', 'ok', 'always', 'note', 'on', 'run', 'turn', 'n', 'to']) if (args?.[k] !== undefined && args[k] !== null) m[k] = args[k]
      if (typeof args?.id === 'string') m.ref = args.id
      text = JSON.stringify(m)
    }
    // So has “Do the rest”. What needs files, a folder or a rule file goes to the host, which opens the window for it.
    if (text.startsWith('{"action":"rest"')) {
      const {op, id, args = {}} = JSON.parse(text), action = {choose: 'restPick', more: 'restPick', learn: 'restPick', place: 'restFolder', bring: 'restRule'}[op]
      const m = action === 'restPick' ? {action, id, op, ...(args.text ? {text: args.text} : {})} : action ? {action, id} : {action: 'rest', op, id}
      if (!action) {
        for (const k of ['text', 'n', 'name', 'rule', 'app', 'model']) if (args[k] !== undefined && args[k] !== null) m[k] = args[k]
        if (args.id !== undefined) m.item = String(args.id)
        if (args.names) { m.keys = Object.keys(args.names); m.names = m.keys.map(k => String(args.names[k])) }
      }
      text = JSON.stringify(m)
    }
    if (text.startsWith('{"action":"health","op":"folder"')) { const m = JSON.parse(text); if (m.values) m.values = Object.entries(m.values).flat().map(String); text = JSON.stringify(m) }
    host.postMessage(text)
    if (text.startsWith('{"action":"pref","key":"zoom"')) zoom(JSON.parse(text).value)
  }
  // The size of everything: the window does it, so the page is laid out again for the room that is left.
  let zoomed = 0   // so that every page that is loaded says its size once: after a restore it can be another one
  const zoom = v => { const n = parseInt(v) || 100; if (n !== zoomed) host.postMessage(JSON.stringify({action: 'zoom', percent: zoomed = n})) }
  // The page listens for the Command key of the Mac. Here Ctrl does the same, and F1 opens Help. words.json shows these keys, and no key for what Windows does not have.
  const KEYS = ['n', 'f', 'k', 'b', ',']
  window.addEventListener('keydown', e => {
    if (e.key === 'F1') { e.preventDefault(); if (!e.repeat) helpOpen(); return }
    const size = e.ctrlKey && !e.altKey && !e.metaKey && {'+': 1, '=': 1, '-': -1, 0: 0}[e.key]
    if (typeof size === 'number') { e.preventDefault(); if (!e.repeat) zoomStep(size); return }
    const key = e.key.toLowerCase(), send = key === 'enter' && ['q', 'agenttask'].includes(e.target.id)
    // In the workspace of a project and of a 3D scene also Ctrl+S, and Ctrl+Z and Ctrl+Y where no text is typed: there they take back the typing, as everywhere.
    const project = (document.getElementById('linked')?.hidden === false || document.querySelector('.sc-root')?.checkVisibility()) && (key === 's' || ['z', 'y'].includes(key) && !e.target.matches?.('input,textarea,[contenteditable]'))
    if (!e.ctrlKey || e.altKey || e.metaKey || !KEYS.includes(key) && !send && !project) return   // AltGr counts as Ctrl and Alt
    e.preventDefault()
    e.stopImmediatePropagation()
    if (!e.repeat) e.target.dispatchEvent(new KeyboardEvent('keydown', {key: send ? 'Enter' : key, metaKey: true, shiftKey: e.shiftKey, isComposing: e.isComposing, bubbles: true, cancelable: true}))
  }, true)
  // In the list of keys, a line without a key is for something that Windows does not have.
  const style = new CSSStyleSheet()
  // Models for messages with documents and for coding cannot be chosen, because Windows has neither yet.
  // Legal cases do not exist here yet, so none is offered: neither in the list on the left nor among the commands, see below. The service refuses them, too.
  style.replaceSync('.shortcut:has(> kbd:empty), [onclick="newCase()"], #codebutton, #agentuse, #talkbutton, #support, header [title="Workspace"], [title="Read aloud or stop"], [title="Open as a new file in Code"], #library [title="Save a copy"], #library [title="Move to Trash"], .perms > h3, .perms .perm, .websearch, .routes label:has(select:is([aria-label^="Messages with documents"], [aria-label^="Coding and agent tasks"])) { display: none } kbd { font-family: inherit }')
  // Nothing in an answer is drawn over what stands beside it, so no formula covers a question of the app. And a message from the person has the direction of its own script.
  style.insertRule('.assistant { clip-path: inset(-4px) }')
  style.insertRule('.bubble, #heading, #rooms button span { unicode-bidi: plaintext }')
  for (const rule of [`#comppanel:not([hidden]) { display: grid; gap: 8px; max-height: min(52vh, 460px); overflow: auto; box-sizing: border-box; width: 100%; max-width: 760px; margin: 0 auto 8px; padding: 12px 14px; border: 1px solid var(--line); border-radius: 13px; background: var(--card); font-size: 13px }`,
    '#comppanel header { display: flex; align-items: center; gap: 10px; min-height: 0; padding: 0; border: 0 }', '#comppanel header span { flex: 1; color: var(--muted) }',
    '#compform:not([hidden]) { display: grid; grid-template-columns: max-content minmax(0, 1fr); gap: 6px 10px; align-items: center }', '#compform > small { grid-column: 1 / -1 }',
    '#comppanel :is(textarea, select) { width: 100%; min-width: 0; font: inherit; padding: 6px 8px; border: 1px solid var(--line); border-radius: 8px; background: var(--bg); color: var(--text) }',
    '#comppanel .row { display: flex; flex-wrap: wrap; gap: 6px; align-items: center }', '#comppanel #compform .row { flex-wrap: nowrap }', '#compform .row > :not(select) { flex: none }', '#comppanel .row button { border: 1px solid var(--line) }',
    '#comppanel [hidden] { display: none !important }', '#compask { border: 1.5px solid var(--accent); border-radius: 10px; padding: 10px; display: grid; gap: 6px }', '#comppanel :is(p, ul, ol) { margin: 0; overflow-wrap: anywhere }',
    '#comppanel :is(ul, ol) { padding-left: 20px; max-height: 180px; overflow: auto }', '#comppanel #compask ul { padding: 0; list-style: none }']) style.insertRule(rule)
  // In a contrast theme Windows takes the page's own colours away, and with them what shows that something is on or chosen. These are the colours that the person has set for it.
  const ON = ':is([aria-pressed=true], [aria-selected=true], [aria-checked=true], [aria-current]:not([aria-current=false]), .selected, .room.active)'
  style.insertRule(`@media (forced-colors: active) {
    button { border: 1px solid ButtonText !important }
    button:disabled { border-color: GrayText !important }
    ${ON} { forced-color-adjust: none; background: Highlight !important; color: HighlightText !important }
    ${ON} :not(input) { background: none !important; color: inherit !important }
    ${ON}:focus-visible, ${ON} :focus-visible { outline: 2px solid HighlightText !important; outline-offset: -5px !important }
    button[aria-label^="Accent "] { forced-color-adjust: none }
  }`)
  document.adoptedStyleSheets = [style]
  // The setting keeps the name it has on the Mac, because it comes along in a backup. Only what is shown is different.
  new MutationObserver(() => document.querySelectorAll('option').forEach(o => { if (o.textContent === 'Command Enter') { o.value = 'Command Enter'; o.textContent = 'Ctrl Enter' } })).observe(document, {childList: true, subtree: true})
  // The engine on Windows reads GGUF only, so the catalogue offers no other format.
  new MutationObserver(() => document.querySelectorAll('select[aria-label="Model format"] option:not([value=gguf])').forEach(o => o.remove())).observe(document, {childList: true, subtree: true})
  // PerfLimiter for Windows cannot be asked or told anything by another program. In place of the Mac's connection the page Performance names the profile that fits,
  // and the person chooses it there. The table is the one of docs/proposals/perflimiter.md.
  const WORK = [
    ['Short answers in a chat, voice', 'Balanced', 'Nothing has to be changed for it.'],
    ['Long work on the processor while plugged in: many documents, a long answer', 'Local AI', 'The PC does not fall asleep in the middle, and Windows prefers speed.'],
    ['Long work on a graphics card', 'Local AI', 'Only so that the PC stays awake. No profile changes the graphics card.'],
    ['A large download, or work overnight', 'Local AI', 'The PC does not fall asleep in the middle.'],
    ['Work that should make less noise and heat', 'Quiet', 'The processor works without its highest speeds, so answers can take longer.'],
    ['Work on battery', 'Power saving', 'Slower, and the battery lasts longer. Not Local AI: that keeps the PC awake on battery, too.'],
    ['Comparing the speed of models or engines', 'Balanced', 'Every run then has the same settings.'],
    ['A model that does not fit into memory', '', 'None gives more memory. A smaller model or a shorter conversation does.']
  ]
  const LIMITER = {
    open: () => 'PerfLimiter is opening. ' + (advice[1] ? `Choose ${advice[1]} there yourself. ` : '') + 'DENBOX AI cannot see which profile is on.',
    page: () => 'The page of PerfLimiter opens in your browser. It is a preview that is not signed, so Windows may warn you about it.',
    missing: () => 'PerfLimiter is not in its usual place. If you have it, open it yourself. Otherwise choose Get PerfLimiter.',
    failed: () => 'Windows did not open it. Open it yourself.'
  }
  let advice = WORK[0], told = null
  const handOver = () => {
    const about = document.getElementById('linkabout')
    if (!about) return
    while (about.nextSibling) about.nextSibling.remove()   // the connection of the Mac: it is the last part of the page
    const add = (parent, name, text = '', css = '') => { const n = parent.appendChild(document.createElement(name)); n.textContent = text; n.className = css; return n }
    const pane = about.parentNode, label = add(pane, 'label', 'What do you want to do?'), pick = add(pane, 'select')
    about.remove()
    pane.insertBefore(add(pane, 'p', 'PerfLimiter is a separate app with settings for how fast and how long this PC works. DENBOX AI works without it, can only say which profile fits, and does not see or change anything there.', 'muted'), label)
    pick.id = 'limiterwork'
    label.htmlFor = pick.id
    WORK.forEach(([work], n) => { add(pick, 'option', work).value = n })
    const says = add(pane, 'p'), row = add(pane, 'div', '', 'healthacts')
    says.setAttribute('role', 'status')
    told = add(pane, 'p', '', 'muted')
    told.setAttribute('role', 'status')
    const show = () => {
      const [, profile, why] = advice = WORK[pick.value]
      says.textContent = (profile ? `Profile ${profile}. ` : 'No profile helps. ') + why + (profile === 'Local AI' ? ' Plug the PC in: this profile keeps it awake on battery, too, and can empty it. It ends when PerfLimiter ends.' : '') + (profile ? ' This is advice from what the profiles do; it was not measured.' : '')
      told.textContent = ''
    }
    pick.value = WORK.indexOf(advice)
    pick.onchange = show
    show()
    for (const [text, what] of [['Open PerfLimiter', 'app'], ['Get PerfLimiter', 'page']]) add(row, 'button', text).onclick = () => host.postMessage(JSON.stringify({action: 'perflimiter', show: what}))
  }
  new MutationObserver(handOver).observe(document, {childList: true, subtree: true})
  // What could only answer that Windows cannot do it yet is not offered: here in Commands, on the start page and in the settings of a character, and above with
  // `style` its buttons. Help lists it in one place, so that nobody has to look for it.
  const GONE = ['Task that DENBOX does alone', 'New legal case', 'Code workspace', 'Memory for answers', 'Open folder', 'Go to file', 'Search in all files', 'New terminal', 'Coding agent', 'Go to line', 'Read file or transcribe',
    'Task for the agent in apps', 'Task for the agent on the web', 'Connected tools', 'Read a web page', 'Voice chat', 'Scheduled tasks', 'Search the web', 'Buy me a beer', 'Toggle workspace',
    'What DENBOX AI can do: tools and places', 'Model Lab: your own versions of a model', 'Team: one model in several roles']
  const START = ['Illustrate', 'Make a video', 'Research']
  const label = b => [...b.childNodes].filter(n => n.nodeName !== 'KBD').map(n => n.textContent).join('').trim()
  const drop = (where, names) => document.querySelectorAll(where).forEach(b => { if (names.includes(label(b))) b.remove() })
  // Help of Windows for what can go wrong before and after the start, and for what the Mac app's articles say about the Mac. What stands in “ ” is said by host/,
  // installer/ or service/; tests/test_page.py looks that it still does, and asks the search of the page some questions.
  const SETUP = [
    {id: 'windows-warns', topic: 'Fix a problem', title: 'Windows warns before the installer or the app opens', words: 'smartscreen protected unknown publisher unsigned signature blocked warning virus safe trust run anyway installer open',
      text: ['DENBOX AI for Windows is not signed yet, so Windows cannot tell who made it. It may show “Windows protected your PC” and “Unknown publisher”. That does not mean that something harmful was found, and also not that the file is safe.'],
      steps: [{text: 'Go on only with a file from a place you trust. Its number must be the one in [[SHA256SUMS.txt]] from the same place: in PowerShell, [[Get-FileHash]] followed by the file shows it.'},
        {text: 'If both fit, choose [[More info]], then [[Run anyway]]. Otherwise choose [[Don’t run]].'}, {text: 'Do not switch off SmartScreen or your protection program for it.'}], see: ['windows-install']},
    {id: 'windows-install', topic: 'Fix a problem', title: 'DENBOX AI cannot be installed on this PC', words: 'install setup requirements arm snapdragon processor bit version old supported framework s mode administrator',
      text: ['It needs Windows 11, or Windows 10 from version 2004 on, and a 64-bit processor from Intel or AMD. It does not run on PCs with an ARM processor, such as Snapdragon. Windows 11 in S mode opens only apps from the Microsoft Store.',
        'Only Windows 11 is supported. It has been tested on Windows Server 2025 alone, not yet on the PCs of people.'],
      steps: [{text: 'In Windows Settings, open [[System]], then [[About]], to see the version of Windows and the type of the processor.'},
        {text: 'If the installer says that .NET Framework 4.8 is needed, install the updates of Windows and start it again.'}, {text: 'The installer installs DENBOX AI for you alone and needs no administrator.'}], see: ['this-mac']},
    {id: 'windows-part', topic: 'Fix a problem', title: 'A part from Microsoft is missing or too old', words: 'webview2 webview edge runtime visual c++ redistributable vcruntime dll missing old window start',
      text: ['DENBOX AI draws its window with the Microsoft Edge WebView2 Runtime, and it needs the Microsoft Visual C++ runtime to keep your chats. If one is missing or too old, a message says which. DENBOX AI downloads and installs neither by itself. Your chats are not affected.'],
      steps: [{text: 'In the message, choose [[Open Microsoft’s page]].'}, {text: 'For WebView2 get the “Evergreen Standalone Installer” for x64. For Visual C++ get the latest “X64” version; Windows may ask for an administrator.'},
        {text: 'Install it, then choose [[Try again]].'}, {text: 'Without internet on this PC, download the installer on another PC and bring it here, for example on a USB stick.'}], see: ['windows-start']},
    {id: 'windows-start', topic: 'Fix a problem', title: 'DENBOX AI does not open', words: 'start open nothing happens launch files missing zip extract usb stick memory card already open answer data folder again restart',
      text: ['A message says what is in the way. Your chats are kept.'],
      steps: [{text: '“Some files of DENBOX AI are missing here”: if you opened it inside the ZIP, right-click the ZIP, choose [[Extract All]], and open DENBOX AI in the new folder. Otherwise run the installer again.'},
        {text: '“cannot run an AI model or read your files from this disk”, as on many USB sticks and memory cards: copy the whole folder to the PC’s own disk, for example to Documents.'},
        {text: '“is already open but does not answer”: wait a moment and try again. It may still be closing, or be open in another session of this PC.'},
        {text: '“could not open its data folder”: check that the disk has free space and that you may write to it.'},
        {text: '“could not start”: restart the PC and try again. If it still fails, install DENBOX AI again.'}], see: ['windows-part', 'windows-warns']},
    {id: 'windows-download', topic: 'Fix a problem', title: 'The AI model cannot be downloaded', words: 'download model fails stuck metered mobile hotspot proxy certificate company work network firewall hugging face internet space disk',
      text: ['The model comes from huggingface.co, 0.6 to 2.5 GB depending on the PC. Until it is there, your message waits in its chat.'],
      steps: [{text: '“a metered connection”: Windows says that this connection costs by use or is limited. Press the download button again to use it all the same, or change to another network first.'},
        {text: '“Not enough free disk space”: the message says how much is needed, with 2 GB in reserve. A download that starts by itself also leaves 6 GB free.'},
        {text: '“could not confirm that the site that answered is really Hugging Face”: check the date and the time of this PC. A protection program, or a network that wants a sign-in first, can also cause this.'},
        {text: '“The proxy server that is set in Windows did not let DENBOX AI through”: a proxy that wants a sign-in, or one that a setup script chooses, is not supported.'},
        {text: 'A download that stopped goes on where it ended: choose [[Go on]] above the message box, or [[Resume]] on the page Model.'}], see: ['download-stopped', 'disk-full']}
  ]
  // Articles of the Mac app that would send a person on Windows to places that are not there.
  const OURS = {
    permissions: {words: 'permission allow access microphone camera screen recording accessibility administrator privacy',
      text: ['DENBOX AI for Windows asks you to allow nothing: it uses no microphone, no camera and no screen recording, and it needs no administrator. It reads a file of yours when you choose it or drop it. For a task with Computer use it reads the one window that you choose, in the way screen readers do, until the task ends.'],
      steps: [], see: ['privacy']},
    'computer-use': {title: 'Let a model work in a window of another program', words: 'computer use compcontrol control program window app click press type calculator notepad agent task',
      text: ['Computer use lets a model work in one window of another program. Write the task as an ordinary message, for example [[Multiply 24 by 7 in Calculator]]; there is no button for it. It has not been tried on the PCs of people yet.',
        'The model sees the names of the controls and the text of that one window, never the rest of the screen. Only a model that DENBOX AI runs itself on this PC can be used, and only after it has passed a test there.',
        'Browsers, terminals, File Explorer, other AI apps, and programs for passwords, money or the system cannot be chosen. A field for a password is never read or filled in.'],
      steps: [{text: 'Write in the message box what is to be done and in which program, and send it. In the message, choose the window. If you wanted an answer in words, choose [[Answer as a message]].'}, {text: 'If the panel says that the model was not tested, choose [[Test this model]]. It works on made-up tasks and touches nothing on this PC.'},
        {text: 'Choose [[Start]]. Before anything is pressed or typed you are asked. One yes can cover the plain steps of a plan; what sends, deletes, buys or saves always asks by itself.'},
        {text: '[[Pause]], [[Take over]] and [[Stop]] stay in sight. The panel also names keys that stop it while the other program is in front.'}], see: ['privacy', 'permissions']},
    'engine-missing': {text: ['The engine is the part of DENBOX AI that runs a model. If it is missing, the app was not copied completely, or a file was removed, for example by a protection program.'],
      steps: [{text: 'Close DENBOX AI and install it again. Your chats are kept in another place and stay.'}, {text: 'If your protection program took a file away, look there first.'}]},
    'app-changed': {text: ['A file of the app is missing or was changed. DENBOX AI does not repair itself. Your chats are kept in another place.'],
      steps: [{text: 'Close DENBOX AI, get it again from where you got it, and install it again.'}]}
  }
  const NOT_YET = {
    id: 'windows-not-yet', topic: 'Start', title: 'What Windows cannot do yet', words: 'missing not available yet mac difference feature voice code agent picture video web legal case schedule skill plugin tool tip donate support',
    text: ['The Mac app of DENBOX AI can do more than this first version for Windows. Missing here so far:',
      'Voice chat, reading answers aloud, and writing down sound or video.',
      'Making pictures, videos and PDF files, and other files from an answer. Linked documents can be saved as Word, Excel, PowerPoint or a web page, and a 3D scene as a file of its own.',
      'Showing the page of a cited PDF. The file opens in your own program. Files in chats that came from the Mac app are kept and listed, but they cannot be opened, saved elsewhere or deleted one by one here.',
      'Looking at pictures. Only text in them is read.',
      'The workspace for code, the coding agent, and tasks that DENBOX does alone. In another program a task works in one window that you choose.',
      'Opening links that a model wrote into an answer. The address of a link stands behind its words. The sources of something that was looked up do open, in your own browser.',
      'Settings for the engine of one answer, one model in several roles, Model Lab, and the local API for other programs.',
      'Models in MLX format, and model files other than the three that Preferences, Model, names.',
      'Scheduled tasks, skills, plugins and connected tools.',
      'Legal cases.',
      'Cloud models. Answers come from this PC, or from Ollama or LM Studio on it.',
      'Performance modes, readings of heat and battery, and safe mode. The page [[DENBOX engine]] in Preferences lists what is looked after here. Not among it: drawing the whole window anew, a voice chat, the local API, downloads, and files that were made.',
      'Showing the assistant in a small window or beside the clock, and leaving a tip.',
      'Buttons for these things are not shown. A page of Preferences that is about one of them says so in its first line.'],
    steps: [], see: ['this-mac', 'no-model']
  }
  const windowsHelp = () => {   // before the first search, which reads the articles
    HELP.articles.forEach(a => { if (OURS[a.id]) Object.assign(a, {after: ''}, OURS[a.id]) })
    HELP.articles.unshift(NOT_YET, ...SETUP)
  }
  // end of the Help of Windows
  // An answer is shown as the model wrote it. The page alone reads $20 to $35 as a formula, gives every step the number 1, makes 108 out of 10<sup>8</sup>, and drops ticks and <words>.
  const TAGS = 'p div span em strong b i u sup sub del code pre ul li ol blockquote h1 h2 h3 h4 h5 h6 br hr a table thead tbody th tr td'.split(' ')
  const asWritten = () => {
    const other = new RegExp(`<(?!/?(?:${TAGS.join('|')})\\b|!--)`, 'gi'), clean = DOMPurify.sanitize, math = renderMathInElement
    marked.use({renderer: {checkbox: ({checked}) => checked ? '☑ ' : '☐ ', html: ({text}) => text.replace(other, '&lt;')}})   // DOMPurify still looks at everything afterwards
    DOMPurify.sanitize = (text, rules) => {
      const all = clean.call(DOMPurify, text, {...rules, ALLOWED_TAGS: TAGS, ALLOWED_ATTR: ['href', 'class', 'start'], RETURN_DOM: true})
      // No link opens here, so its address stands behind its words, once. The page adds it too, so it gets no link to treat; the address stays to be read on hovering.
      for (const a of all.querySelectorAll('a[href]')) {
        const href = a.getAttribute('href'), at = href.replace(/^mailto:/i, '')
        if (href && !href.startsWith('#') && !at.startsWith(a.textContent.trim() || ' ')) a.after(` (${at})`)
        a.title = href
        a.removeAttribute('href')
      }
      for (const part of all.querySelectorAll('p, ul, ol, h1, h2, h3, h4, h5, h6, blockquote, table')) part.dir = 'auto'   // Arabic and Hebrew begin on the right
      return all.innerHTML
    }
    window.renderMathInElement = (node, rules) => {
      // $x$ is a formula, $5 and $10 are amounts: no space inside beside the signs, and no digit after the second one.
      for (let walk = document.createTreeWalker(node, NodeFilter.SHOW_TEXT), t; t = walk.nextNode();) if (!t.parentElement.closest('pre, code')) t.data = t.data.replace(/(^|[^$\\])\$(?![\s$])([^$]*[^\s$])\$(?![\d$])/g, '$1\\($2\\)')
      try { math(node, {...rules, delimiters: [{left: '$$', right: '$$', display: true}, {left: '\\(', right: '\\)', display: false}]}) }
      finally { for (const m of node.querySelectorAll('.katex-mathml')) if (m.querySelector('mfrac '.repeat(12))) m.remove() }   // the hidden copy of fractions deep inside each other can take a browser forever
    }
  }
  // What is longer than the app keeps is not cut without a word: it cannot be saved or sent before it is shorter.
  const MOST = {'Chat instructions': 1800, 'Note for every chat': 1000, 'Edit note': 1000}
  const notCut = () => {
    const ask = form, wait = queueMessage
    window.form = (title, ...more) => {
      ask(title, ...more)
      const most = MOST[title], box = modal.querySelector('textarea, input'), save = box?.nextElementSibling
      if (!most || !save) return
      box.setAttribute('aria-describedby', 'toolong')
      box.after(Object.assign(document.createElement('p'), {id: 'toolong', className: 'muted', role: 'status'}))
      const look = () => {
        const long = box.value.trim().length
        save.disabled = long > most
        box.nextElementSibling.textContent = long > most ? `${long.toLocaleString('en-US')} of ${most.toLocaleString('en-US')} characters. Shorten it, then it can be saved.` : ''
      }
      box.addEventListener('input', look)
      look()
    }
    window.queueMessage = () => q.value.trim().length > 12000 ? message('This message is longer than 12,000 characters. Shorten it, or attach the text as a file.') : wait()
  }
  // Joins the two parts above to the page.
  let replyHeard = null, plainOnly = 0   // plainOnly: the answer that could not be drawn, and is shown as it was written
  const replies = () => {
    const place = Object.assign(document.createElement('div'), {id: 'replyLine', className: 'muted', hidden: true})
    place.setAttribute('role', 'status')
    queueBar.before(place)
    const send = m => postMessage(JSON.stringify(m)), missing = new Set()
    const textOf = turn => rows.find(r => r[0] === turn)?.[2] ?? document.querySelector('#t' + turn + '>.assistant')?.textContent ?? ''
    const line = replyLine({place, post: send, make: (at, tag, text) => el(at, tag, text), press: (v, what) => {
      if (what === 'shut') return line.shut()
      if (what === 'take') return desk.take(v.actions[0].mid)
      if (what === 'other_model') return document.getElementById('modelChip')?.click()
      if (what === 'copy') return send({action: 'copy', text: textOf(v.turn)})
      send({action: 'replyDo', turn: v.turn, room: v.room, gen: v.gen, do: what})
    }})
    desk = replyDesk({
      post: send, later: (f, ms) => setTimeout(f, ms),
      say: (code, mid) => line.own(REPLY_SAYS[code] || '', code === 'unknown' ? [{do: 'take', label: 'Put the text back', mid}] : []),
      back: m => {
        submitting = false; composer()
        if (!m.q?.trim() || m.made || m.replace && !m.edit) return   // Continue and Regenerate: no text of the person
        if (m.room === undefined || m.room === current) return giveBack(m.q, m.skill)
        const at = all.find(r => r[0] === m.room)
        if (at) { at[10] = at[10] && at[10] !== m.q ? m.q + '\n\n' + at[10] : m.q; send({action: 'draft', id: m.room, text: at[10]}) }
        message('Your message did not arrive. Its text was kept in its chat.')
      }
    })
    const answered = mid => { if (queued && mid && mid === unsentNow) { setQueue(null); send({action: 'draft', id: current, text: q.value}) } }   // such a question does not wait for the model
    const happened = v => {
      answered(v.mid)
      if (v.gone) { modal.close(); return message('This list was deleted.') }
      modalStart('What happened?')
      const list = el(modal, 'ul')
      for (const [at, text] of v.rows) el(list, 'li', at === null ? text : `${at} s: ${text}`)
      const choice = el(modal, 'label', '', 'consentline'), tick = el(choice, 'input'), says = el(choice, 'span')
      tick.type = 'checkbox'; tick.checked = v.auto !== false
      el(says, 'b', 'Try once more when an answer stops or repeats itself')
      el(says, 'small', 'With the same model, once for each message. When this is off, DENBOX still says what is going on, and Stop still works.').style.display = 'block'
      tick.onchange = () => send({action: 'replyDo', turn: v.turn, room: v.room, gen: v.gen, do: tick.checked ? 'auto_on' : 'auto_off'})
      if (v.can_forget) command('trash-2', 'Delete this list', () => send({action: 'replyDo', turn: v.turn, room: v.room, gen: v.gen, do: 'forget'}))
      icons()
    }
    replyHeard = r => {
      if (r.receipt) return desk.receipt(r.receipt)
      if (r.timeline) return happened(r.timeline)
      if (r.told) {
        answered(r.told.mid)
        return r.told.room === current && line.told(r.told)
      }
      if (!r.line || r.line.room !== current) return
      line.line(r.line)
      if (r.line.passing) setTimeout(() => line.passed(r.line), 12000)
      if (r.line.turn && r.line.text && !missing.has(r.line.turn) && !rows.some(x => x[0] === r.line.turn)) { missing.add(r.line.turn); send({action: 'snapshot'}) }   // the page lost the packet with this message
    }
    workAround('renderText', was => (node, text) => {
      const turn = +node.closest?.('section')?.id.slice(1) || 0
      if (plainOnly && turn === plainOnly) { node.textContent = text; return }
      try { return was(node, text) } catch (e) { node.textContent = text; if (turn) send({action: 'undrawn', turn}) }   // one answer that cannot be drawn does not take the others along
    })
  }
  document.addEventListener('DOMContentLoaded', () => {
    asWritten()
    notCut()
    q.dir = 'auto'
    const take = receive
    // The built-in engine works in the background. The line below the message box says so, and only while it does; the whole sentence is its title. Nothing waits for it.
    const inBack = document.createElement('span')
    inBack.id = 'inBack'; inBack.hidden = true
    statusText.after(inBack)
    const ownEngine = v => { inBack.hidden = v.state !== 'working'; inBack.textContent = inBack.hidden ? '' : ' · A check runs in the background'; inBack.title = inBack.hidden ? '' : v.why || '' }
    // What the built-in engine asks this page, and what it says to the person: a sentence, or a question that stays until it is answered or over.
    const seen = more => host.postMessage(JSON.stringify({action: 'seen', on: inSight && !document.hidden, ...more}))
    const chatNow = () => typeof current === 'number' ? {room: current} : {}
    const pageLook = ({ask, turn}) => {
      const s = document.getElementById('t' + turn), a = s?.querySelector('.assistant')
      seen({ask, ...chatNow(), there: !!s, done: !!s?.querySelector('.tools'), chars: a ? a.textContent.trim().length : 0})
    }
    const engineSays = v => {
      if (!v) { if (noticeKept.delete('repair')) noticeRest(); return }
      const press = n => postMessage(JSON.stringify({action: 'chosen', ask: v.ask, n}))
      const way = v.help ? ['What to do', () => helpOpen(v.help)] : v.page ? ['Open Preferences', () => settings(v.page)] : []
      if (!v.options.length) message(v.text, ...way)
      else if (v.options.length === 1) noticeKeep('repair', v.text, v.options[0][1], () => press(v.options[0][0]))
      else noticeKeep('repair', v.text, v.offer ? 'Choose' : 'Answer', () => {
        modalStart(v.offer ? 'What shall DENBOX do?' : 'What happened?')
        el(modal, 'p', v.text, 'muted')
        for (const [n, words] of v.options) command('check', words, () => press(n))
        command('x', v.offer ? 'Leave it as it is' : 'I do not know', () => {})
        icons()
      })
    }
    if (!/\.reply\b/.test(String(take))) replies()
    document.addEventListener('visibilitychange', () => seen({}))
    seen({})
    window.receive = v => { if (v.ownEngine) return ownEngine(v.ownEngine)
      if (v.pageLook) return pageLook(v.pageLook)
      if ('engineSays' in v) return engineSays(v.engineSays)
      if ('inSight' in v) { inSight = v.inSight; seen({}); if (inSight) { drawnSoon(); unseen.splice(0).forEach(postMessage) } return }
      if (v.prefs) keep(v.prefs)
      if (v.keep !== undefined) desk?.given(v.retryRoom)
      plainOnly = v.plain || 0
      try { opening ? opened(v, take) : take(v) } catch (e) { if ('rows' in v) seen({...chatNow(), refused: true}); throw e }
      finally { plainOnly = 0 }
      if (v.reply) replyHeard?.(v.reply)
      if (v.line) replyHeard?.({line: {...v.line, fresh: false}})   // it comes with the chat
      if (v.stay === 'restart') { ownEngine({}); desk?.lost() }   // the service was started again, and nothing of it goes on
      if (v.stay === 'restart' && chatComing) { chatComing.count = 1; chatOpened() }   // the service was started again: the answer to `opened` will not come
      if (v.notice && !v.stay) { clearTimeout(timer); timer = setTimeout(noticeRest, Math.max(2300, Math.min(15000, v.notice.length * 60))) }   // time enough to read it
    }
    // A file that came with a chat cannot be shown here yet. The page opens the newest one by itself, then with a third argument; that is passed over.
    window.loadFile = (name, slot, quiet) => { if (quiet === undefined) message('Files cannot be opened on Windows yet. They are kept with the chat.') }
    // A model that could not be tried, because something of the app or of Windows is in the way, did not fail its test: no smaller one is offered for that.
    const look = setupLook, short = setupWords
    window.setupLook = v => v.broken && v.state === 'INSTALLED' ? {id: 'cut', icon: 'triangle-alert', text: 'The AI model is on this PC, but it could not be tried. ' + sentence(v.message || v.error || ''), go: ['check', 'Try again']} : look(v)
    // The line below the message box says "waiting for the internet" also when Hugging Face was reached and is busy.
    window.setupWords = () => { const w = short(); return w && typeof firstNow()?.lost === 'string' ? [w[0].replace('waiting for the internet', 'waiting for Hugging Face'), w[1]] : w }
    const keys = commandKeys   // it takes the list of commands over when all are there
    window.commandKeys = filter => { drop('dialog[open] button', GONE); keys(filter) }
    window.computeChip = () => { const b = document.getElementById('computeButton'); if (b) b.hidden = true }   // the settings of the engine for one answer are not on Windows yet
    window.workSearch = async () => {}   // the search on the web for tasks, which Windows does not have, is not asked about
    windowsHelp()
    const tell = (op, turn) => askAgent(op, {turn}).catch(e => message(e.message))
    comp = compPanel(m => host.postMessage(JSON.stringify(m)), {over: t => tell('compover', t), again: t => tell('compagain', t), plain: (t, text) => compPlain(t, text)})
    const boxed = stats => { try { return JSON.parse(stats || '{}').win } catch { return null } }
    workAround('agentTurn', was => (section, answer, stats) => { if (boxed(stats)) section.dataset.win = stats; else was(section, answer, stats) })
    workAround('agentReport', was => (section, ...more) => {
      const v = boxed(section.dataset.win)
      if (!v) return was(section, ...more)
      comp({message: {section, turn: +section.id.slice(1), text: String(v.text || ''), over: !!v.over, last: section === thread.lastElementChild}})
    })
    workAround('draw', was => (...a) => { comp({drawing: true}); try { return was(...a) } finally { comp({drawn: true}) } })
  })
  new MutationObserver(() => {
    drop('.examples button', START)
    document.querySelectorAll('.assistant a[href]').forEach(a => { a.title = a.href; a.onclick = null; a.removeAttribute('href') })   // Windows does not open them yet: the address can be read
    drop('#menu button', ['Small window on top', 'Back to the usual window', 'DENBOX does it alone', 'How this answer was made…', 'Model Lab…'])
    document.querySelectorAll('#char-talk option').forEach(o => { if (o.value.startsWith('Voice')) o.remove() })
    for (const id of ['char-top', 'char-menubar']) { const s = document.getElementById(id); if (s) { s.previousSibling.remove(); s.remove() } }
    drop('dialog .settings button', ['Small window on top', 'Back to the usual window'])
    drop('dialog[open] button', ['Set up cloud'])   // build.ps1 leaves the files for cloud models out
    document.querySelectorAll('dialog h3').forEach(h => {
      if (h.textContent === 'Model Lab') { for (const n of ['P', 'DIV', 'BUTTON']) if (h.nextElementSibling?.nodeName === n) h.nextElementSibling.remove(); h.remove(); return }
      if (h.textContent === 'What DENBOX sees now') h.closest('section')?.remove()   // the look of Help at this PC is not on Windows yet
      if (h.textContent !== 'Cloud AI (optional)') return
      h.nextElementSibling?.remove()
      h.replaceWith(Object.assign(document.createElement('p'), {className: 'muted', textContent: 'Cloud models are not part of this version of DENBOX AI for Windows.'}))
    })
    document.querySelectorAll('dialog .settings h3').forEach(h => { if (h.textContent === 'Window') h.remove() })
  }).observe(document, {childList: true, subtree: true})
  // The page and Help come from the Mac app, which can do more. What Windows cannot do yet says so where it stands, and its controls are off.
  const LATER = 'DENBOX AI cannot do this on Windows yet. What stands here describes the Mac app.'
  const ONLY_MAC = ['Schedule', 'Voice', 'Tools', 'Skills', 'Plugins', 'Computer use', 'Local API']
  const PARTLY = {
    Setup: 'The checks of this PC work on Windows. DENBOX AI needs no permissions here, so none is listed.',
    Performance: 'Of this page only the advice for PerfLimiter, at its end, works on Windows so far. The other settings are kept, but they change nothing yet, and DENBOX AI does not save power by itself.',
    Diagnostics: 'Of this page Run Full Diagnostics and Export Diagnostic Report work on Windows so far.'
  }
  const ARTICLES = {
    performance: LATER, voice: LATER, tools: LATER, microphone: LATER, 'safe-mode': LATER, cloud: LATER, team: LATER, compute: LATER, 'model-lab': LATER, 'local-api': LATER,
    offline: 'Of what needs the internet, these exist on Windows so far: finding and downloading a model, and looking something up for a message.',
    'no-model': 'A model folder cannot be chosen on Windows yet.',
    'own-model': 'On Windows only the GGUF files that Preferences, Model, names can be used so far. A folder or an MLX model cannot.',
    slow: 'The page Performance does not show memory pressure, temperature or the speed of the last answers on Windows yet.',
    'engine-failing': 'Restart AI Engine and Verify Model Files do not work on Windows yet. Close DENBOX AI and open it again instead.',
    'model-damaged': 'Verify Model Files does not work on Windows yet. Choose Check a model file… instead.',
    'restore-waiting': 'There is nothing to do on Windows. The steps are those of the Mac app.',
    'removal-waiting': 'There is nothing to do on Windows. The steps are those of the Mac app.',
    'ends-unexpectedly': 'There is no safe mode on Windows yet.'
  }
  new MutationObserver(() => {
    if (!document.querySelector('dialog[open] .settings')) return   // before that, the page has no such place
    const off = ONLY_MAC.includes(settingsPage), says = settingsPage === 'Computer use' ? 'On Windows a task for a window starts from the message box as well, and there is nothing to set. What can be switched here belongs to the Mac app.' : off ? LATER : settingsPage === 'Help' ? ARTICLES[helpAt] : PARTLY[settingsPage]
    if (!says) return
    if (!pane.querySelector(':scope > .later')) {
      const p = document.createElement('p'), title = pane.querySelector(':scope > h2')
      p.className = 'later'
      p.textContent = says
      p.setAttribute('role', 'note')
      p.style.fontWeight = '600'
      title ? title.after(p) : pane.prepend(p)
    }
    if (!off) return
    pane.querySelectorAll('button, input, select, textarea').forEach(e => { e.disabled = true })
    pane.querySelectorAll('.muted, p').forEach(e => { if (/^Checking\b.*…$/.test(e.textContent)) e.remove() })   // nothing is on its way
  }).observe(document, {childList: true, subtree: true})
  window.webkit = {messageHandlers: {bridge: {postMessage}}}
  // DENBOX CompControl: a task in one window of another program (docs/COMPCONTROL.md). There is no button for it: its panel stands in the message that asked for the task.
  // Here is only the panel. What may be done, and whether the person has said yes to it, is decided by the host and the service; the words of a window or a model are
  // put in as text and never as part of the page.
  const STATES = {ready: 'Ready', observing: 'Reading the window', planning: 'Planning', reviewing: 'Waiting for your answer', acting: 'Doing one step', verifying: 'Checking the result', paused: 'Paused', testing: 'Testing the model',
    completed: 'Done', cancelled: 'Stopped', blocked: 'Ended', failed: 'Ended with an error'}
  // `hub`: over(turn) closes the box in a message, again(turn) opens it once more, plain(turn, text) has the words answered as a message.
  const compPanel = (say, hub) => {
    const made = (name, props = {}, ...inside) => { const n = Object.assign(document.createElement(name), props); n.append(...inside); return n }
    const button = (text, does, props = {}) => made('button', {type: 'button', textContent: text, onclick: does, ...props})
    let session = '', state = 'ready', once = '', view = {}, asked = 0, waits = false   // `once`: the model for the next task only; `waits`: Start was pressed, and the answer is not here yet
    let turn = 0, section = null, back = null, fresh = false   // the message that the panel belongs to, where it stands now, what had the focus before the chat was drawn anew, and whether it has just been opened
    const task = made('textarea', {id: 'comptask', rows: 2, maxLength: 4000, dir: 'auto', placeholder: 'For example: multiply 24 by 7'})
    const model = made('select', {id: 'compmodel'}), where = made('select', {id: 'compwindow'})
    const about = made('small', {className: 'muted'}), why = made('p', {hidden: true}), keys = made('small', {className: 'muted', hidden: true})
    const status = made('span', {role: 'status', textContent: STATES.ready}), now = made('p', {className: 'muted', hidden: true})
    status.setAttribute('role', 'status')
    why.setAttribute('role', 'alert')
    const ask = made('div', {id: 'compask', hidden: true, tabIndex: -1}), steps = made('ol', {hidden: true}), result = made('div', {id: 'compresult', hidden: true})
    ask.setAttribute('role', 'group')
    result.setAttribute('role', 'status')
    steps.setAttribute('aria-label', 'What was done')
    const going = () => !!session || waits
    const send = (op, more = {}) => say({action: 'compControl', op, ...more})
    const look = () => send('open', {model: once})
    const start = button('Start', () => { if (going()) return; waits = true; clear(); draw(); send('start', {task: task.value, model: once, target: where.value}) }, {className: 'primary'})
    const test = button('Test this model', () => { if (going()) return; waits = true; clear(); draw(); send('test', {model: once}) }, {title: 'Twelve made-up tasks. Nothing on this PC is read or pressed. It can take some minutes.'})
    const pause = button('Pause', () => send(state === 'paused' ? 'resume' : 'pause', {session}))
    const over = button('Take over', () => send('takeover', {session}), {title: 'Pauses and brings the window to the front for you'})
    const stop = button('Stop', () => say(session && state !== 'testing' ? {action: 'compStop', session} : {action: 'compStop'}))
    const again = button('Look again', () => send('windows'), {title: 'Look again which windows are open'})
    const close = button('Close', () => { if (!going()) hub.over(turn) })
    const plain = button('Answer as a message', () => { if (!going()) hub.plain(turn, task.value.trim()) }, {title: 'The model writes an answer. No window is read.'})
    const head = made('header', {}, made('b', {id: 'comptitle', textContent: 'DENBOX CompControl'}), status, close)
    const form = made('div', {id: 'compform'}, made('label', {htmlFor: 'comptask', textContent: 'What is to be done'}), task,
      made('label', {htmlFor: 'compwindow', textContent: 'Window'}), made('div', {className: 'row'}, where, again), made('label', {htmlFor: 'compmodel', textContent: 'Model'}), made('div', {className: 'row'}, model, about),
      made('small', {className: 'muted', textContent: 'Input: typing. A task cannot be spoken on Windows yet. Browsers, terminals, and programs for passwords, money or the system are not listed.'}))
    const panel = made('section', {id: 'comppanel', hidden: true}, head, form, now, why, ask, steps, result, made('div', {className: 'row', id: 'compacts'}, start, test, plain, pause, over, stop), keys)
    panel.setAttribute('role', 'region')
    panel.setAttribute('aria-labelledby', 'comptitle')
    panel.addEventListener('keydown', e => { if (e.key === 'Escape' && !going()) { e.stopPropagation(); hub.over(turn) } })
    task.oninput = () => draw()
    where.onchange = () => draw()
    model.onchange = () => { once = model.value; look() }
    const clear = () => { why.hidden = steps.hidden = result.hidden = ask.hidden = now.hidden = true; asked = 0 }
    // The chat is drawn anew with every change, and the message with it. The panel is always the same one, so what is typed and what goes on in it stays.
    const placed = v => {
      if (v.over) {
        if (v.last && v.text && !going()) v.section.append(made('div', {className: 'row'}, button('Do it again', () => hub.again(v.turn), {title: 'Opens the window list for the same task'})))
        return
      }
      if (going() && v.turn !== turn) return
      if (v.turn !== turn) { turn = v.turn; task.value = v.text; once = ''; clear(); look() }
      section = v.section
      section.append(panel)
      panel.hidden = false
    }
    const drawn = () => {
      if (!section) {
        if (going()) { document.getElementById('composerBox').before(panel); panel.hidden = false }   // another chat is open: Stop has to stay in sight
        else { panel.hidden = true; turn = 0 }
      }
      if (back) back.focus({preventScroll: true})
      back = null
    }
    const draw = () => {
      const on = going(), testing = state === 'testing'
      status.textContent = waits ? 'Starting' : STATES[state] || STATES.ready
      form.hidden = on
      close.hidden = on
      start.hidden = on
      start.disabled = !task.value.trim() || !where.value || !!view.why
      test.hidden = on || !view.test
      plain.hidden = on
      pause.hidden = over.hidden = !session || testing
      pause.textContent = state === 'paused' ? 'Resume' : 'Pause'
      stop.hidden = !on
    }
    const options = (list, items, had) => { list.replaceChildren(...items.map(([value, text]) => made('option', {value, textContent: text}))); if (items.some(i => i[0] === had)) list.value = had }
    const tell = text => { why.textContent = text; why.hidden = !text }
    const question = v => {
      if (!v) { asked = 0; ask.hidden = true; return }
      if (v.id === asked) return
      asked = v.id
      const inside = ask.contains(document.activeElement) || panel.contains(document.activeElement)
      const answer = a => () => { if (asked !== v.id) return; question(null); say({action: 'compPlan', session, ask: v.id, answer: a}) }
      const lines = made(v.lines.length > 1 ? 'ul' : 'p')
      v.lines.length > 1 ? lines.append(...v.lines.map(l => made('li', {textContent: l, dir: 'auto'}))) : lines.textContent = v.lines[0]
      ask.replaceChildren(made('b', {id: 'compasktitle', textContent: v.title}), lines, made('small', {className: 'muted', textContent: v.note}),
        made('div', {className: 'row'}, button(v.yes, answer('yes')), ...(v.each ? [button(v.each, answer('each'))] : []), button(v.no, answer('no'))))
      ask.setAttribute('aria-labelledby', 'compasktitle')
      ask.hidden = false
      if (inside) ask.focus()   // the question itself, not a button, so that a key that was meant for something else agrees to nothing
      window.announceText?.(v.title + ' ' + v.lines.join(' '))
    }
    const ended = v => {
      const list = (title, items) => items?.length ? [made('b', {textContent: title}), made('ul', {}, ...items.map(i => made('li', {textContent: i, dir: 'auto'})))] : []
      const word = {yes: 'Done', unclear: 'It is not certain that this is done', no: state === 'cancelled' ? 'Stopped' : 'Not done'}[v.met]
      result.replaceChildren(made('b', {textContent: word}), made('p', {textContent: v.said, dir: 'auto'}), ...(v.evidence ? [made('small', {className: 'muted', textContent: 'The model says why: ' + v.evidence, dir: 'auto'})] : []),
        ...list('Checked in the window', v.checked), ...list(v.head, v.outstanding))
      result.hidden = false
    }
    let place = ''   // the chat and the model that the panel shows
    const take = v => {   // everything that the host and the service say about it
      if (v.message) return placed(v.message)
      if (v.drawing) { back = panel.contains(document.activeElement) ? document.activeElement : null; section = null; return }
      if (v.drawn) return drawn()
      if (v.place !== undefined) { if (v.place !== place) { place = v.place; if (!panel.hidden && !going()) { once = ''; look() } } return }
      if (v.opened !== undefined) { if (!going()) { fresh = true; draw(); (v.opened ? where : task).focus() } return }
      if (v.windows) {
        options(where, [['', v.windows.length ? 'Choose a window' : 'No window that can be used is open'], ...v.windows.map(w => [w.key, w.title === w.app ? w.app : w.title + ' · ' + w.app])], '')
        const words = ' ' + task.value.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, ' ') + ' ', named = v.windows.filter(w => { const a = w.app.toLowerCase().replace(/\.exe$/, '').replace(/[^\p{L}\p{N}]+/gu, ' ').trim(); return a.length > 2 && words.includes(' ' + a + ' ') })
        if (fresh && named.length === 1) where.value = named[0].key   // the one program that the message names; the person still starts it
        fresh = false
        if (v.trouble) tell(v.trouble)
        return draw()
      }
      if (v.refused !== undefined) { waits = false; tell(v.refused); if (v.test) view.test = true; return draw() }
      if (v.stopKeys !== undefined) { keys.textContent = v.stopKeys && 'Stop from anywhere: ' + v.stopKeys; keys.hidden = !v.stopKeys; session = v.session; waits = false; return draw() }
      if (v.open) {
        view = v
        options(model, [['', once ? 'The usual choice' : v.model.name || 'No model'], ...v.choices.filter(c => once || c.key !== v.model.key).map(c => [c.key, c.name + ', only for this task'])], once)
        about.textContent = once ? '' : v.model.about
        if (!v.session) { tell(v.why || ''); return draw() }
      }
      if (v.started) { session = v.session; waits = false }
      if (!v.session || v.session !== session) return   // of a task that is over
      state = v.state || state
      now.textContent = v.said || (v.state === 'paused' ? 'Nothing is done until you choose Resume. Then the window is read again.' : v.task ? v.task + ' · ' + v.title : now.textContent)
      now.hidden = !now.textContent
      question(v.ask)
      if (v.steps) { steps.replaceChildren(...v.steps.map(s => made('li', {textContent: s.step + ': ' + s.result, dir: 'auto'}))); steps.hidden = !v.steps.length }
      if (['completed', 'cancelled', 'blocked', 'failed'].includes(state)) {
        session = ''; waits = false; now.hidden = keys.hidden = true
        if (v.result) { ended(v.result); if (v.result.met === 'yes') task.value = '' }   // otherwise the words stay, for another try
        else tell(v.said || '')
        if (!v.testing) { once = ''; look() }   // the model for one task was for this one
        draw()
        state = 'ready'
        return
      }
      draw()
    }
    draw()
    return take
  }
  // end of DENBOX CompControl
  let comp = null
  // How far a backup is, with a button to cancel it. The page of the Mac has only a short notice for this.
  let line = null, clock = 0
  const working = v => {
    if (!v) { clearInterval(clock); line?.remove(); line = null; return }
    if (!line) {
      line = document.createElement('div')
      line.id = 'working'
      line.setAttribute('role', 'group')
      line.setAttribute('aria-label', 'Backup')
      line.style.cssText = 'position:fixed;right:16px;top:110px;z-index:9;width:max-content;max-width:calc(100vw - 32px);box-sizing:border-box;margin:0;display:flex;gap:10px;align-items:center;padding:8px 14px;border-radius:10px;background:var(--text);color:var(--bg);font-size:13px'
      const [text, bar, stop] = ['span', 'progress', 'button'].map(n => line.appendChild(document.createElement(n)))
      bar.setAttribute('aria-label', 'Progress of the backup')
      stop.textContent = 'Cancel'
      stop.style.cssText = 'width:auto;margin:0;padding:2px 8px;font-weight:600;text-decoration:underline'
      bar.style.width = '120px'
      text.style.whiteSpace = 'nowrap'
      stop.onclick = () => { stop.disabled = true; stop.textContent = 'Cancelling…'; host.postMessage('{"action":"backupStop"}') }
      // An open dialog covers everything outside of it, and the page empties its dialog for each new one.
      const place = () => { const to = document.querySelector('dialog[open]') || document.body; if (line.parentNode !== to) to.append(line) }
      place()
      clock = setInterval(place, 200)
    }
    const [text, bar] = line.children, mb = n => Math.round(n / 1e6).toLocaleString('en-US')
    text.textContent = v.text + (v.total ? ` ${mb(v.done)} of ${mb(v.total)} MB` : '')
    if (v.total) { bar.max = v.total; bar.value = v.done }
  }
  host.addEventListener('message', e => {
    sent(e.data)
    if ('nextPart' in e.data) return
    const page = sceneHeard(e.data)
    if (!page) return
    if (page !== e.data) { receive(page); return }
    if (e.data.stay === 'restart') sceneLost(e.data.picking).forEach(v => receive(v))
    if (e.data.stay === 'restart' && preparing.length) {   // the service that was reading them is gone
      sending.length = 0
      receive({prepareFailed: preparing.map(p => p.token), error: 'This file was not ready when a part of DENBOX AI stopped. Attach it again.'})
    }
    if (e.data.reopen) location.reload()   // other chats are there now, so nothing of the old ones may stay on the page
    else if ('comp' in e.data) comp?.(e.data.comp)
    else if ('working' in e.data) working(e.data.working)
    else if ('perflimiter' in e.data) { if (told) told.textContent = LIMITER[e.data.perflimiter]() }
    else {
      receive(e.data)
      if (e.data.prefs) zoom(e.data.prefs.zoom)
      comp?.({place: JSON.stringify([typeof current === 'undefined' ? '' : current, typeof hubState === 'undefined' ? '' : hubState?.active?.key])})   // another chat or model: the panel asks again what is true there
      if (e.data.cloudAsk?.files) {   // the text of files stays here, unless the person asks to see it in the question
        const show = command('file-text', 'Show it with the text of my files', () => postMessage(JSON.stringify({action: 'cloudFiles', mark: e.data.cloudAsk.mark})))
        modal.insertBefore(show, modal.lastChild.previousSibling)
        icons()
      }
    }
  })
})()
