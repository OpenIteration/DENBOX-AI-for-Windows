// The panel of DENBOX CompControl from host/adapter.js with a page and a host that are made up. tests/test_compcontrol.py puts the panel before this and reads what is printed.
// It shows what the panel sends and when, and that it never makes a part of the page out of a text. How it looks is not shown here.
const known = {}, SENT = [], out = []
let front = null
class Node {
  constructor(name) { Object.assign(this, {name, kids: [], up: null, hears: {}, attributes: {}, hidden: false, own: '', _value: ''}) }
  set id(v) { known[v] = this; this._id = v } get id() { return this._id || '' }
  set innerHTML(v) { throw Error('a text became a part of the page') }
  set textContent(v) { this.kids = []; this.own = String(v) } get textContent() { return this.own + this.kids.map(k => typeof k === 'string' ? k : k.textContent).join('') }
  append(...a) { for (const k of a) { if (k instanceof Node) { if (k.up && k.up !== this) k.up.kids = k.up.kids.filter(x => x !== k); k.up = this } this.kids.push(k) } }
  replaceChildren(...a) { this.kids = []; this.own = ''; if (this.name === 'select') this._value = a[0]?.value ?? ''; this.append(...a) }
  set value(v) { this._value = v } get value() { return this._value }
  before(n) { n.up = this.up || null }
  setAttribute(k, v) { this.attributes[k] = v }
  addEventListener(k, f) { this.hears[k] = f }
  focus() { front = this }
  contains(n) { for (; n; n = n.up) if (n === this) return true; return false }
  all() { return this.kids.flatMap(k => k instanceof Node ? [k, ...k.all()] : []) }
  get shown() { for (let n = this; n; n = n.up) if (n.hidden) return false; return true }
}
globalThis.window = {}
globalThis.document = {createElement: n => new Node(n), getElementById: i => known[i], get activeElement() { return front }}
new Node('button').id = 'talkbutton'; new Node('div').id = 'composerBox'
const HUB = [], HOST = compPanel(m => SENT.push(m), {over: t => HUB.push(['over', t]), again: t => HUB.push(['again', t]), plain: (t, text) => HUB.push(['plain', t, text])})
const chat = new Node('section'), show = more => { chat.kids = []; HOST({drawing: true}); if (more) HOST({message: {section: chat, turn: 5, text: '', over: false, last: true, ...more}}); HOST({drawn: true}) }
const ok = (c, name) => out.push((c ? 'ok   ' : 'FAIL ') + name), $ = i => known[i], last = a => SENT.filter(m => m.action === a).at(-1), same = (a, b) => JSON.stringify(a) === JSON.stringify(b)
const button = t => $('comppanel').all().find(n => n.name === 'button' && n.textContent === t && n.shown), said = t => $('comppanel').all().some(n => n.shown && n.textContent.includes(t))
const row = {key: 'a', name: 'Qwen3 4B'}, open = more => HOST({open: true, model: {...row, about: 'the usual model', once: ''}, choices: [row, {key: 'b', name: 'Qwen3 1.7B'}], why: '', test: false, ...more})

show({text: 'What is 24 times 7?'})
ok(chat.kids.length === 1 && known.comppanel.up === chat && $('comppanel').shown && same(last('compControl'), {action: 'compControl', op: 'open', model: ''}) && $('comptask').value === 'What is 24 times 7?', 'it stands in the message that asked, with its words, and asks for the windows')
HOST({opened: 'What is 24 times 7?'}); ok(front === $('compwindow'), 'the choice of the window comes first')
HOST({windows: [{key: 'w1', app: 'Calculator', title: 'Calculator'}, {key: 'w2', app: 'Cards', title: 'Cards'}]}); ok($('compwindow').value !== 'w1', 'no window is taken that the words do not name')
$('comptask').value = 'Multiply 24 by 7 in the calculator'; HOST({opened: 'x'}); HOST({windows: [{key: 'w1', app: 'Calculator', title: 'Calculator'}, {key: 'w2', app: 'Cards', title: 'Cards'}]}); ok($('compwindow').value === 'w1' && !SENT.some(m => m.op === 'start'), 'the one that they name is chosen, and nothing starts')
{ const asked = () => SENT.filter(m => m.op === 'open').length, n = asked()
  HOST({place: 'chat 1, model a'}); HOST({place: 'chat 1, model a'}); const one = asked(); HOST({place: 'chat 2, model a'})
  ok(one === n + 1 && asked() === n + 2, 'another chat or model of the app: it asks again, once') }
HOST({windows: [{key: 'w1', app: 'Calculator', title: 'Calculator'}, {key: 'w2', app: 'Cards', title: '<img src=x>'}], trouble: ''})
open({why: 'This model has not been tested.', test: true})
$('comptask').value = 'What is 24 times 7?'; $('comptask').oninput(); $('compwindow').value = 'w1'; $('compwindow').onchange()
ok(button('Start').disabled && button('Test this model') && said('has not been tested'), 'a model without its test cannot start, and the test is offered')
$('compmodel').value = 'b'; $('compmodel').onchange()
ok(last('compControl').op === 'open' && last('compControl').model === 'b', 'a model for one task is asked about first')
open(); ok(!button('Start').disabled, 'a tested one can start')
const start = button('Start'); start.onclick(); start.onclick()
ok(SENT.filter(m => m.op === 'start').length === 1 && same(last('compControl'), {action: 'compControl', op: 'start', task: 'What is 24 times 7?', model: 'b', target: 'w1'}), 'start is sent once')
HOST({refused: 'The model is busy.'})
ok($('comptask').value === 'What is 24 times 7?' && button('Start') && said('The model is busy.'), 'a refusal is shown and keeps the words')
HOST({refused: 'It has not started.', sure: true}); button('Start it as written').onclick()
ok(same(last('compControl'), {action: 'compControl', op: 'start', task: 'What is 24 times 7?', model: 'b', target: 'w1', sure: true}), 'a task with a no in it begins as written only with this button')
HOST({refused: 'It has not started.', sure: true}); $('comptask').oninput(); ok(!button('Start it as written'), 'and other words are asked about anew')
start.onclick(); HOST({session: 's', stopKeys: 'KEYS'}); HOST({session: 's', state: 'observing', started: true, task: 'What is 24 times 7?', title: 'Calculator', steps: [], ask: null})
ok(!button('Close') && button('Stop') && button('Pause') && button('Take over') && said('KEYS'), 'Stop stays in sight, with its keys')
show(null); ok($('comppanel').shown && $('comppanel').up !== chat, 'and in another chat it stands above the message box'); show({text: 'x'}); ok($('comppanel').up === chat && $('comptask').value === 'What is 24 times 7?', 'back in its own chat it is in its message again, unchanged')
$('comppanel').hears.keydown({key: 'Escape', stopPropagation() {}}); ok(!HUB.length, 'and Escape does not close it over a task')
const ask = {id: 7, title: 'Do these steps?', lines: ['1. Press “2”', '2. Press “<b>x</b>”'], note: 'n', yes: 'Allow these steps', each: 'Ask me at each step', no: 'Do not do this'}
front = button('Stop'); HOST({session: 's', state: 'reviewing', ask, steps: []}); ok(front === $('compask'), 'a question gets the focus, and not its yes')
front = null; HOST({session: 's', state: 'reviewing', ask, steps: []}); ok(front === null && button('Allow these steps'), 'the same question again changes nothing, and one elsewhere on the page loses no focus')
HOST({session: 'other', state: 'completed', result: {met: 'yes', said: 'x'}}); ok(button('Allow these steps'), 'a message about another task is passed over')
const yes = button('Allow these steps'); yes.onclick(); yes.onclick()
ok(SENT.filter(m => m.action === 'compPlan').length === 1 && same(last('compPlan'), {action: 'compPlan', session: 's', ask: 7, answer: 'yes'}) && !$('compask').shown, 'a yes is sent once, with the number of its question')
HOST({session: 's', state: 'reviewing', ask: {id: 8, title: 'Press “Delete”?', lines: ['It deletes.'], note: 'n', yes: 'Yes', each: null, no: 'Do not do this'}, steps: []})
ok(!button('Ask me at each step'), 'one step has no choice for each step'); button('Do not do this').onclick(); ok(last('compPlan').ask === 8 && last('compPlan').answer === 'no', 'a no is sent')
button('Pause').onclick(); ok(last('compControl').op === 'pause' && last('compControl').session === 's', 'Pause is sent')
HOST({session: 's', state: 'paused', ask: null, steps: [{step: 'Press “2”', state: 'verified', result: 'It is now on.'}]})
button('Resume').onclick(); ok(last('compControl').op === 'resume', 'and Resume'); button('Take over').onclick(); ok(last('compControl').op === 'takeover', 'and Take over')
button('Stop').onclick(); ok(same(last('compStop'), {action: 'compStop', session: 's'}), 'and Stop')
HOST({session: 's', state: 'cancelled', ask: null, steps: [], result: {met: 'no', said: 'You stopped the task.', evidence: '', checked: ['Press “2”: It is now on.'], head: 'Not certain or not done', outstanding: ['<i>y</i>']}})
ok(said('Stopped') && said('Checked in the window') && said('Not certain or not done') && button('Start') && $('comptask').value !== '' && !button('Stop'), 'the end says what was checked and what is open, and the words stay')
ok(last('compControl').op === 'open' && last('compControl').model === '', 'the model for one task was for that one')
open({why: '', test: true}); button('Test this model').onclick(); ok(last('compControl').op === 'test' && button('Stop'), 'a test can be stopped')
button('Stop').onclick(); ok(same(last('compStop'), {action: 'compStop'}), 'without a session'); HOST({session: 't', state: 'cancelled', started: true, testing: true, tested: false, said: 'You stopped the test.'})
ok(said('You stopped the test.') && button('Start'), 'and says so')
const starts = SENT.filter(m => m.op === 'start').length
show({turn: 6, text: 'multiply 24 by 7'}); HOST({opened: 'multiply 24 by 7'}); ok($('comptask').value === 'multiply 24 by 7' && SENT.filter(m => m.op === 'start').length === starts, 'words of the message box fill in the task and start nothing')
ok($('comppanel').all().filter(n => ['textarea', 'select'].includes(n.name)).every(f => $('comppanel').all().some(l => l.name === 'label' && l.htmlFor === f.id)), 'every field has its label')
$('comppanel').hears.keydown({key: 'Escape', stopPropagation() {}}); ok(same(HUB.at(-1), ['over', 6]), 'Escape closes it, which the service keeps in the message')
$('comptask').value = 'Is it raining?'; button('Answer as a message').onclick(); ok(same(HUB.at(-1), ['plain', 6, 'Is it raining?']), 'the words can be answered as a message')
show({turn: 6, text: 'What is 24 times 7?', over: true}); ok(!$('comppanel').shown, 'a message whose box is closed has none')
chat.all().find(n => n.name === 'button').onclick(); ok(same(HUB.at(-1), ['again', 6]), 'and offers to do it again')
console.log(JSON.stringify({out, sent: SENT, states: STATES}))
