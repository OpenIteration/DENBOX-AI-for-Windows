// The part of host/adapter.js that belongs to the receipt and the line, with a clock and a page that are made up. tests/test_replies.py puts that part and SCRIPTS before this, reads what comes out, and compares it with replies.page().
const out = [], sent = [], runs = [], ok = (c, name) => out.push((c ? 'ok   ' : 'FAIL ') + name)
const world = () => {
  const w = {now: 0, jobs: [], seen: [], given: []}
  w.desk = replyDesk({post: m => { sent.push(m); w.seen.push([w.now, 'ask', '']) }, say: code => w.seen.push([w.now, 'line', code]), back: m => { w.given.push(m.q); w.seen.push([w.now, 'restore', '']) }, later: (f, ms) => w.jobs.push([w.now + ms / 1000, f])})
  w.go = to => { while (w.now < to) { w.now++; w.before?.(); for (const j of w.jobs.filter(j => j[0] <= w.now)) { w.jobs.splice(w.jobs.indexOf(j), 1); j[1]() } } }
  return w
}
const ID = replyNumber(), OTHER = replyNumber()
ok(/^m[0-9a-f]{32}$/.test(ID) && ID !== OTHER, 'a number has its form, and no two are the same')
for (const script of SCRIPTS) {
  const w = world(); w.desk.sent(ID, {q: 'one'})
  w.before = () => { for (const [at, status] of script) if (at === w.now) w.desk.receipt({mid: ID, status}) }
  w.go(12); runs.push(w.seen)
}
{ const w = world(); w.desk.sent(ID, {q: 'one', room: 2}); w.desk.given(2); w.desk.receipt({mid: ID, status: 'rejected'}); ok(!w.given.length, 'what the service gave back itself does not come twice') }
{ const w = world(); w.desk.sent(ID, {q: 'one'}); w.go(9); w.desk.take(ID); w.desk.take(ID); w.desk.receipt({mid: ID, status: 'unknown'}); ok(w.given.join() === 'one' && !w.desk.waits(), 'the person takes the text back once') }
{ const w = world(); w.desk.sent(ID, {q: 'one'}); w.desk.sent(OTHER, {q: 'two'}); w.desk.receipt({mid: OTHER, status: 'accepted_saved'}); w.desk.receipt({mid: 'm0', status: 'unknown'}); ok(w.desk.waits() === 1 && !w.given.length, 'a receipt counts for its own message alone')
  w.now = 1; w.desk.lost(); ok(w.seen.some(s => s[0] === 1 && s[1] === 'ask'), 'after a new start of the service it is asked at once') }

class Node {
  constructor(nodeName) { Object.assign(this, {nodeName, kids: [], dataset: {}, attributes: {}, hidden: true, own: ''}) }
  set textContent(v) { this.own = String(v) } get textContent() { return this.own }
  get firstChild() { return this.kids[0] }
  replaceChildren(...a) { this.kids = a } setAttribute(k, v) { this.attributes[k] = v }
}
const place = new Node('DIV'), pressed = [], make = (at, tag, text) => { const n = new Node(tag.toUpperCase()); n.textContent = text; at.kids.push(n); return n }
const line = replyLine({place, make, press: (v, what) => pressed.push([v.turn, v.gen, what])}), names = () => place.kids.slice(1).map(n => n.textContent).join()
const wait = {turn: 7, room: 2, gen: 1, text: 'No new text for 120 seconds.', actions: [{do: 'wait', label: 'Wait'}, {do: 'stop', label: 'Stop'}], fresh: true}
line.line(wait); const button = place.kids[1]
ok(!place.hidden && names() === 'Wait,Stop' && place.attributes['aria-live'] === 'polite', 'a line has its sentence and its buttons')
line.line({...wait, text: 'No new text for 150 seconds.', fresh: false})
ok(place.kids[1] === button && place.firstChild.textContent.includes('150') && place.attributes['aria-live'] === 'off', 'a larger number leaves the buttons where they are and is not read aloud')
button.onclick(); ok(pressed.at(-1).join() === '7,1,wait', 'a button names the message and the number of the try')
line.line({...wait, gen: 2}); place.kids[1].onclick(); ok(pressed.at(-1).join() === '7,2,wait', 'and after a new try the new number')
line.told({text: 'Your message arrived.', turn: 7, happened: {do: 'happened', label: 'What happened?'}}); ok(names() === 'What happened?,OK', 'an answer about the app can be put away')
line.shut(); ok(place.firstChild.textContent.startsWith('No new text'), 'then the line of now is there again')
line.own('x', [{do: 'take', label: 'Put the text back'}]); ok(place.firstChild.textContent === 'x', 'a message without a receipt comes first')
line.own(''); line.line({turn: 7, room: 2, gen: 2, text: '', actions: [], fresh: true}); ok(place.hidden && !place.kids.length, 'an empty line is no line')
line.line({...wait, text: '<img src=x onerror=alert(1)>'}); ok(place.firstChild.textContent.startsWith('<img'), 'words stay words')
sent.push({action: 'ask', q: 'one', room: 2, mid: ID}, {action: 'unsent', text: 'why?', room: 2, mid: ID}, {action: 'replyDo', turn: 7, room: 2, gen: 1, do: 'happened'}, {action: 'snapshot'}, {action: 'undrawn', turn: 7})
console.log(JSON.stringify({out, sent, runs, says: REPLY_SAYS}))
