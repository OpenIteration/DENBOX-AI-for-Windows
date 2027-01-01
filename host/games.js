// A message about a game (service/gameroom.py) in the page: the card, which window, the line while DENBOX plays, and the end. The functions are those of turn.js in the Mac app. The turn.js in upstream/
// is older and does not have them yet: this file goes when an import brings it (docs/UPSTREAM.md). It is run with adapter.js, and begins when the scripts of the page are there.
if (window === window.top && location.href.split('#')[0] === 'PAGE') document.addEventListener('DOMContentLoaded', () => {
  if (typeof workAround !== 'function' || typeof turnAsk !== 'function' || 'gameLine' in window) return
  const look = new CSSStyleSheet()
  for (const rule of ['.gameline{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin:0 0 var(--space-3);padding:10px 12px;border:1px solid var(--line);border-radius:var(--round-control)}', '.gameline .grow{display:grid;gap:2px;min-width:180px}',
    '.gameline small{color:var(--muted)}', '.gamesays{overflow-wrap:anywhere}', '.gamecard .turnreview{max-height:none}', '.gametick{display:flex;align-items:center;gap:8px;margin:var(--space-2,8px) 0;overflow-wrap:anywhere}',
    '.gamewhich{display:grid;gap:6px;margin:var(--space-2,8px) 0;justify-items:start}', '.gamewhich button{max-width:100%;text-align:left;white-space:normal;overflow-wrap:anywhere}', '.gameend{display:flex;align-items:center;gap:6px;margin:0 0 6px;font-weight:550}', '.gameend svg{flex:none}']) look.insertRule(rule, look.cssRules.length)
  document.adoptedStyleSheets = [...document.adoptedStyleSheets, look]
  const GAME_MARK = {completed: 'circle-check', checkpoint_reached: 'flag', partially_completed: 'circle-dot', handed_back: 'hand', cancelled: 'square', blocked: 'octagon-x', failed: 'circle-x', unknown: 'circle-help'}
  let ticked = null   // the card whose tick is set: it can be drawn anew, and the tick stays

  function question(end, w) {
    const a = el(end, 'div', '', 'approval turnask')
    a.setAttribute('role', 'group')
    a.setAttribute('aria-label', 'DENBOX asks')
    let done = false
    const reply = (ok, always, note = '') => {
      if (done) return
      done = true
      if (a.contains(document.activeElement)) { a.tabIndex = -1; a.focus({preventScroll: true}) }
      for (const b of a.querySelectorAll('button')) b.disabled = true
      askAgent('decide', {ask: w.ask, ok, always, note})
    }
    el(a, 'b', w.title)
    if (w.kind === 'chatgame') which(a, w, reply)
    else card(a, w, reply)
  }
  function card(a, w, reply) {
    a.classList.add('turnform', 'turnorder', 'gamecard')
    const d = el(a, 'dl', '', 'turnreview')
    for (const [k, v] of w.rows) { el(d, 'dt', k); el(d, 'dd', v) }
    for (const x of w.flags || []) { const p = el(a, 'p', '', 'turnopen'); icon(p, 'triangle-alert'); p.append(' ' + x) }
    let tick
    if (w.names) { const l = el(a, 'label', '', 'gametick'); tick = el(l, 'input'); tick.type = 'checkbox'; tick.checked = ticked === w.ask; l.append(' “' + w.names + '” is the game that I mean') }
    if (w.note) el(a, 'small', w.note)
    const r = el(a, 'div', '', 'row')
    const yes = btn(r, 'gamepad-2', w.yes, () => { if (!tick || tick.checked) reply(true, false, w.digest + (tick ? '|' + w.names : '')) })
    yes.className = 'primary'
    if (tick) { yes.disabled = !tick.checked; tick.onchange = () => { ticked = tick.checked ? w.ask : null; yes.disabled = !tick.checked } }
    btn(r, 'x', w.no || 'Not now', () => reply(false, false))
  }
  function which(a, w, reply) {
    if (w.note) el(a, 'small', w.note)
    const l = el(a, 'div', '', 'gamewhich')
    for (const c of w.choices || []) btn(l, 'app-window', c, () => reply(true, false, c))
    const r = el(a, 'div', '', 'row')
    btn(r, 'refresh-cw', w.again, () => reply(true, false, ''))
    btn(r, 'x', w.no, () => reply(false, false))
  }
  // Only the words change while it plays: a button that is made anew loses the keyboard.
  function gameLine(box, g) {
    let line = box.querySelector(':scope>.gameline')
    if (!g || g.state !== 'playing') { line?.remove(); return }
    if (!line) {
      line = document.createElement('div')
      line.className = 'gameline'
      line.setAttribute('role', 'group')
      line.setAttribute('aria-label', 'DENBOX has the controls')
      icon(line, 'gamepad-2')
      const t = el(line, 'div', '', 'grow')
      el(t, 'b'); el(t, 'small'); el(t, 'span', '', 'gamesays')
      btn(line, 'hand', 'Take over', () => agentTry('gamemine', {}), 'Take the controls back now').className = 'primary'
      btn(line, 'square', 'Stop', () => post('stop'), 'Stop playing')
      box.prepend(line)
      icons()
      const log = document.getElementById('chat')
      log.scrollTop = log.scrollHeight   // Take over is in sight from the first moment
    }
    const [b, s, m] = line.querySelectorAll('.grow>*'), put = (n, v) => { if (n.textContent !== v) n.textContent = v }
    put(b, (g.keys ? 'DENBOX plays ' : 'DENBOX looks at ') + g.app)
    put(s, (g.keys ? 'Press any key to take over. ' : '') + 'At most ' + g.minutes + (g.minutes === 1 ? ' minute.' : ' minutes.'))
    put(m, g.says || '')
    m.hidden = !g.says
  }
  function gameEnd(section, reply, g) {
    const p = document.createElement('p')
    p.className = 'gameend'
    p.dataset.is = g.outcome || 'none'
    icon(p, GAME_MARK[g.outcome] && g.played ? GAME_MARK[g.outcome] : 'info')
    p.append(' ' + g.label + (g.app ? ' · ' + g.app : ''))
    reply.prepend(p)
    if (g.learned?.length) { const d = el(reply, 'details', '', 'turnsources'); el(d, 'summary', 'What I learned'); const l = el(d, 'ul'); for (const x of g.learned) el(l, 'li', x) }
    const id = +section.id.slice(1), row = rows.find(r => r[0] === id)
    if (!row || id !== rows.at(-1)[0]) { icons(); return }
    const r = el(reply, 'div', '', 'row'), ask = said => { if (busy || submitting) return; submitting = true; composer(); post('ask', routeSend({q: said, room: current, files: []})) }
    if (g.again) btn(r, 'gamepad-2', g.looks ? 'Continue' : 'Take over again', () => ask(g.looks ? 'Continue' : 'Take over again'), g.looks ? 'Look at the game again, without the controls' : 'Ask me for the controls again')
    if (g.look) btn(r, 'search', 'Look it up', () => ask('What is the latest news about ' + g.look + '?'), 'Look up the newest about ' + g.look)
    if (!g.played) btn(r, 'message-square', 'Answer as a message', () => compPlain(id, row[1]))
    if (!r.children.length) r.remove()
    icons()
  }

  workAround('agentApproval', was => (box, w) => w.kind === 'chatplay' || w.kind === 'chatgame' ? question(box, w) : was(box, w))
  workAround('guardInto', was => (box, v) => was(box, v?.chat?.game ? null : v))   // the line has its own Take over and Stop
  workAround('chatLive', was => () => {
    const v = agentUI.live, g = v?.mode === 'Chat' ? v.chat?.game : null, plays = g?.state === 'playing' && !v.waiting
    const news = 'DENBOX has the controls. Press any key to take over.', said = turnUI.said
    if (plays) turnUI.said = v.paused ? 'Paused' : v.status   // each small step is shown, and not read out
    was()
    if (!g) return
    const box = document.getElementById('agentchat')
    if (box && box.parentElement.id === 't' + v.turn) gameLine(box, v.waiting ? null : g)
    if (plays) { turnUI.said = news; if (said !== news) announceText(news) }
  })
  workAround('agentReport', was => (section, reply, facts, own, imported) => {
    was(section, reply, facts, own, imported)
    const info = !imported && turnInfo(section.dataset?.chat || '')
    if (info?.game) gameEnd(section, reply, info.game)
  })
  // While a game is played, what is typed is looked at before it waits: “stop” and “I’ve got this part” give the controls back at once.
  workAround('queueMessage', was => () => {
    const text = q.value.trim()
    if (!text || !agentUI.live?.chat?.game) return was()
    askAgent('gamesaid', {text}).then(r => {
      if (!r?.took) return was()
      if (q.value.trim() === text) { q.value = ''; q.style.height = 'auto'; clearTimeout(draftTimer); draftSave = null; post('draft', {id: current, text: ''}); composer() }
    }, was)
  })
})
