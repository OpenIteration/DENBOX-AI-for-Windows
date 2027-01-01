"""What a lookup of a chat message starts with: what is private in the whole chat, what is never searched for, and whether the person wants nothing looked up at all.
The real store.py, gate.py, turnroom.py and turn.py, and lookup() of release.py. The model and the web are made up; nothing leaves this computer."""
import ast, json, os, pathlib, random, re, runpy, sys, tempfile, threading, time, types
HERE = next(p for p in pathlib.Path(__file__).resolve().parents if (p / 'turn.py').exists()); os.chdir(HERE)
R = runpy.run_path(str(HERE / 'turnroom.py')); T, G = R['TURN'], R['WORK']['GATE']; wrong = []; KEYS = runpy.run_path(str(HERE / 'redact.py'))
def check(ok, *what): ok or wrong.append(what)
home = tempfile.TemporaryDirectory(); Store = runpy.run_path(str(HERE / 'store.py'))['Store']; os.chdir(home.name); store = Store(); os.chdir(HERE); db = store.db; db.execute('create table agent_runs(id integer primary key,folder text,task text,mode text,state text,started real,chat integer)')


class Turns(R['Turns']):
    """The part of the app that hands a message to turn.py, without a window, a browser or a model."""
    def __init__(self, always=True):
        self.agent = types.SimpleNamespace(busy=lambda: False, db=db, stopping=threading.Event(), holding=G['Hold'](), journal=None, born=None, Problem=RuntimeError); self.always = always
        self.web = lambda: None; self.PAGES = dict(Pages=lambda *a, **k: None); self.model = lambda **k: None; self.screen = lambda *a: None
        self.window = self.browse = self.robots = self.desk = self.line = self.now = self.grounded = None; self.local = True
    def prefs(self): return {'chat.web': 'Always' if self.always else 'Ask first'}
    def state(self, run): return self.kept.get(run)
    kept = {}
    def go(self, *a): pass
    def permission(self, run, gate, shown): self.asked.append(shown); return False, False, ''


turns = Turns(); g = dict(json=json, re=re, store=store, db=db, turns=turns, TURN=T, turnfit=lambda m: '', caseenv=lambda: {}, boot=dict(safe=False), lookups={}, attachments=None)
exec(compile(next(ast.get_source_segment(s, n) for s in [(HERE / 'release.py').read_text()] for n in ast.parse(s).body if isinstance(n, ast.FunctionDef) and n.name == 'lookup'), 'release.py', 'exec'), g)
def chat(*before):
    """A new chat with these messages: (question, answer, what else the store keeps of it)."""
    store.manage(dict(action='new', project=''))
    for q, a, *more in before:
        i = store.insert(q); [db.execute('update turns set %s=? where id=?' % k, (v, i)) for k, v in dict(response=a, **(more[0] if more else {})).items()]
    db.commit()
def starts(q):
    """What lookup() has ready for turn.py when this message comes."""
    i = store.insert(q); slot = db.execute('select slot from turns where id=?', (i,)).fetchone()[0]; g['lookups'].clear()
    offer = g['lookup'](q, i, None, dict(runtime='bundled', kind='text'), dict(name='Made up'), {}, [], store.past(slot), False); return g['lookups'].get(i), offer, i
class Web:
    where = 'Made-up search'; Refused = G['Refused']
    def __init__(self): self.got = []
    def search(self, words): self.got.append(words); return []
def leave_of(q, more):
    """The gate that the app makes for this message."""
    was, box = T['Turn'], []; R['Turns'].start.__globals__['TURN']['Turn'] = lambda text, needs, tell, leave, *a, **k: box.append((leave, k)) or types.SimpleNamespace(pages=None)
    turns.asked = []
    try: turns.start(starts(q)[2], needs='web', **{k: v for k, v in more.items() if k in ('text', 'env', 'who', 'seen', 'kept', 'past', 'knew')})
    finally: T['Turn'] = was
    leave, k = box[0]; [leave.holds(w) for w in k['knew']]; return leave   # as Turn does


# ---- what came into the chat from the person's own files counts as long as the chat goes on, not for two messages
FILE = ('What does the letter say?', 'It says that Mara has sarcoidosis.', dict(attached=json.dumps([dict(name='letter.pdf', file='a.pdf', kind='text')]), extract='Mara, sarcoidosis, methotrexate'))
TALK = [('And what does that mean?', 'It is a disease of the lungs that Mara was treated for.'), ('Thank you', 'You are welcome.')]; ASKS = 'What are the latest treatments now?'
for name, first in dict(attached=FILE, text=(FILE[0], FILE[1], dict(extract=FILE[2]['extract'])), read=('Read letter.pdf', 'Mara has sarcoidosis.', dict(kind='import')), edited=('My edited version of letter.txt', 'Saved as a new version.', dict(kind='edit')),
                        documents=('What do my papers say?', 'Mara has sarcoidosis [1].\n\n**Sources**\n\n- [1] letter.pdf, page 1'), task=('Look into my mail', 'Mara wrote.', dict(kind='agent', stats='{"run": 7}'))).items():
    for n in (0, 1, 2, 3, 7, 8, 9, 30):
        chat(first, *(TALK * 15)[:n]); more, offer, _ = starts(ASKS); check(more and more['knew'], 'private text %d messages back is known (%s)' % (n, name))
        if n in (0, 3, 9) and more:
            leave, web = leave_of(ASKS, more), Web()
            try: leave.search(web, 'Mara sarcoidosis methotrexate newest treatment')
            except G['Refused']: pass
            check(turns.asked and not web.got, 'a search with its words is asked about, %d back (%s)' % (n, name), web.got)
# a chat without any of it is not asked about more than before
chat(*TALK, ('Is the shop open?', 'Yes, until 8.'), ('Read web page https://a.example/', 'A page.', dict(kind='import'))); more = starts(ASKS)[0]; check(more and more['knew'] == [], 'an ordinary chat', more)
leave, web = leave_of(ASKS, more), Web(); leave.search(web, 'newest treatments sarcoidosis'); check(web.got and not turns.asked, 'an ordinary chat searches as before')
# the file of another chat, and one that comes later, are none of this chat
chat(FILE); chat(*TALK); check(starts(ASKS)[0]['knew'] == [], 'another chat')

# also when the message with it is gone or shown in another version, in a copy and in an imported chat, beside another mark, and whatever the file is called
ids = lambda: [r for r, in db.execute('select id from turns where room=? and active=1 order by slot', (store.current,))]
def asked_first(what, q=ASKS, words='Mara sarcoidosis methotrexate newest treatment'):
    more = starts(q)[0]; leave, web = leave_of(q, more), Web()
    try: leave.search(web, words)
    except G['Refused']: pass
    check(turns.asked and not web.got, 'asked about first', what, web.got, more['knew'])
LETTER, READ, EDIT, PAPERS = FILE, ('Read letter.pdf', 'Mara has sarcoidosis.', dict(kind='import')), ('My edited version of letter.txt', 'Saved as a new version. Mara has sarcoidosis', dict(kind='edit')), ('What do my papers say?', 'Mara has sarcoidosis [1].\n\n**Sources**\n\n- [1] letter.pdf, page 1')
QUIET = [('And what does that mean?', 'It is a disease of the lungs.'), ('Thank you', 'You are welcome.')]
for name, first in dict(file=LETTER, read=READ, edit=EDIT, papers=PAPERS).items():
    for talk in (TALK, QUIET):
        chat(first, *talk); store.manage(dict(action='deleteMessage', id=ids()[0])); asked_first(name + ', its message was deleted')
        chat(first, *talk); store.manage(dict(action='branch', id=ids()[1])); asked_first(name + ', a branch')
        chat(first, *talk); store.manage(dict(action='duplicate', id=store.current)); asked_first(name + ', a copy')
        chat(first, *talk); store.load(json.loads(json.dumps(store.export([store.current])))); store.go(db.execute('select max(id) from rooms').fetchone()[0]); asked_first(name + ', given out and read in again')
        chat(('Hi', 'Hello'), first); i = ids()[-1]; j = store.insert('Hello again', db.execute('select slot from turns where id=?', (i,)).fetchone()[0]); db.execute("update turns set response='Hi' where id=?", (j,)); store.manage(dict(action='version', id=j, step=-1))
        for q, a in talk: db.execute('update turns set response=? where id=?', (a, store.insert(q)))
        store.manage(dict(action='version', id=i, step=1)); db.commit(); asked_first(name + ', another version is shown')
chat(('Read web page notes.pdf', 'Mara has sarcoidosis.', dict(kind='import')), TALK[1]); asked_first('a file with the name “web page notes.pdf”')
chat(TALK[1]); db.execute("update rooms set local='agent' where id=?", (store.current,)); store.keep_local('knowledge'); i = store.insert(PAPERS[0]); db.execute('update turns set response=? where id=?', (PAPERS[1], i)); db.execute("update turns set response='Yes.' where id=?", (store.insert('And now?'),)); store.manage(dict(action='deleteMessage', id=i)); asked_first('documents in a chat that had another mark')
chat(*TALK); room = store.current; store.note(room, 'files'); store.manage(dict(action='new', project='')); store.purge([room]); check(not store.noted(room), 'nothing is kept about a chat that was erased')

# whatever is noted: a word that stands in what the model reads of the chat, and neither in the message nor in what the web brought, is asked about
def told(q, words, past, public=()):
    leave = G['Leave'](None, None, q); leave.hears(past, public); return leave.told(words)
real = type(store).owned; type(store).owned = lambda self: []
for first, words, seen in ((LETTER, 'newest Mara sarcoidosis treatment', 'Mara, sarcoidosis'), (LETTER, 'newest SARCOIDOSES treatments', 'SARCOIDOSES'), (LETTER, 'sar coid osis treatments', 'coid')):
    chat(first, *TALK[1:]); more = starts(ASKS)[0]; check(more['knew'] == [], 'no mark in this test'); leave, web = leave_of(ASKS, more), Web()
    try: leave.search(web, words)
    except G['Refused']: pass
    check(turns.asked and seen in json.dumps(turns.asked[0], ensure_ascii=False, default=str) and not web.got, 'the words themselves are asked about', words, turns.asked, web.got)
type(store).owned = real
DE = 'Die Kündigung von Herrn Weber bei der Nordbau GmbH ist vom 3. März 1998. Er verdient 4210 Euro.'
for q, words, past in (('Welche Frist gilt jetzt?', 'Weber Nordbau Frist', DE), ('Welche Frist gilt jetzt?', 'Kündigungsfrist 1998', DE), ('What applies now?', '4210 law', DE), ('What is the law now?', 'Mueller law', 'Herr Müller'), ('What is the law now?', '田中商事 law', '契約書は田中商事との合意です。'), ('What is new?', 'саркоидоза news', 'Ваш диагноз: саркоидоз')): check(told(q, words, [past]), 'asked about', words)
check(told('What about Weber now?', 'Weber news today', [DE]) == [] and told('And now?', 'Weber news today', [DE], ['searched for Weber']) == [] and told('Is the Prado open today?', 'Prado Museum opening hours today 2026', [DE]) == [], 'words of the message, words that went out before, and usual words')
leave = G['Leave'](types.SimpleNamespace(stop=threading.Event()), None, 'What are the latest treatments now?'); leave.hears(['Mara has sarcoidosis.']); [leave.knows('https://a.example/' + x, 'page') for x in ('sarcoidosis', 'opening')]
check('sarcoidosis' in leave.doubt('https://a.example/sarcoidosis') and not leave.doubt('https://a.example/opening'), 'also a link that tells it')
leave = G['Leave'](types.SimpleNamespace(stop=threading.Event()), None, 'What are the latest treatments now?'); leave.hears(['Mara has sarcoidosis.']); [leave.knows(x, 'page') for x in ('https://sarcoidosis.example/', 'https://www.clinic.example/')]
check('sarcoidosis' in leave.doubt('https://sarcoidosis.example/') and not leave.doubt('https://www.clinic.example/'), 'and a site with such a name'); leave.opened.add('https://sarcoidosis.example/a'); check(not leave.doubt('https://sarcoidosis.example/'), 'but not one that is open already')
# what was only looked up on the web is no reason to ask later on
SEEN = dict(v=1, said=['Is the Prado open?'], facts={'F1': dict(name='Prado', value='until 8 pm', quote='Prado Museum: open until 8 pm', about='asked', what='time', at=0, private=False, source=dict(title='Prado', url='https://prado.example/'))}, refs={}, limits=[], have=[], done=['searched for “Prado hours”: R1'], open=[], remarks=[], rev=1, knew=[])
Turns.kept[7] = SEEN; LOOKED = ('Is the Prado open?', 'Yes, until 8 pm.', dict(kind='agent', stats=json.dumps(dict(run=7, mode=R['MODE'], public=1))))
for n in (0, 1, 2, 5):
    chat(LOOKED, *[('Name a bird', 'Robin'), ('Thanks', 'You are welcome.')][:1] * n); more = starts('Is the Prado open tomorrow?')[0]; check(more['knew'] == [], 'an earlier lookup is no private text', n, more['knew'])
    leave, web = leave_of('And how late tomorrow?', dict(more, text='And how late tomorrow?')), Web(); leave.search(web, 'Prado Museum hours tomorrow'); check(web.got and not turns.asked, 'what the web brought may be searched for', n, turns.asked)
chat((LOOKED[0], LOOKED[1], dict(kind='agent', stats=json.dumps(dict(run=7, mode=R['MODE']))))); check(starts(ASKS)[0]['knew'], 'a lookup that does not say so counts as private')
del Turns.kept[7]

# ---- a key, a token or a password is never searched for, in a chat as in a task
chat(*TALK); more = starts('Why does it not work?')[0]
A = 'abcdefghijklmnopqrstuvwxyz'
for key in ('sk-ant-api03-' + A[:20] + '-X', 'sk-proj-' + A, 'ghp_' + A + 'ABCDEFGHIJ', 'github_pat_' + A, 'glpat-' + A, 'AKIA' + 'ABCDEFGHIJKLMNOP', 'AIza' + A + 'ABCDEFGH', 'xoxb-' + A, 'hf_' + A, 'eyJ' + A + '.' + A + '.x', 'Bearer ' + A + '1', 'DB_PASS=' + A, 'mein Passwort lautet Sommer', 'Kennwort: Sommerwind'):
    q = 'Error 401 with %s, what now?' % key; leave, web = leave_of(q, dict(more, text=q)), Web()
    for w in ('error 401 ' + key, key):
        try: leave.search(web, w)
        except G['Refused'] as e: check('password' in str(e), 'why', str(e))
    check(not web.got, 'a key is not searched for', key[:9], web.got)
for w in ('GitHub token expired', 'newest iPhone 2026', 'how long is a session token valid'):
    leave, web = leave_of(w, dict(more, text=w)), Web()
    try: leave.search(web, w)
    except G['Refused']: pass
    check(web.got == [w], 'an ordinary search goes out', w)

random.seed(4); X = lambda n, al='ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789': ''.join(random.choice(al) for _ in range(n)); HEX = '0123456789abcdef'; KEY = 'aB3dE5gH7jK9mN1pQ2rS4tU6vW8xY0zA'
KINDS = ['SG.' + X(22) + '.' + X(43), 'npm_' + X(36), 'pypi-AgEIcHlwaS5vcmc' + X(60), 'dop_v1_' + X(64, HEX), 'shpat_' + X(32, HEX), 'xapp-1-A' + X(10) + '-' + X(12) + '-' + X(40, HEX), 'gsk_' + X(52), 'r8_' + X(37), 'GOCSPX-' + X(28), X(32, HEX) + '-' + X(8, HEX) + '-' + X(8, HEX), 'secret_' + X(43), 'ntn_' + X(46), 'whsec_' + X(32),
         'pplx-' + X(48), 'xai-' + X(80), 'tvly-' + X(32), X(40), 'lin_api_' + X(40), 'M' + X(25) + '.' + X(6) + '.' + X(38), X(32, HEX), X(40, HEX), '123456789:' + X(35)]
def out(q, words):
    leave, web = leave_of(q, dict(more, text=q)), Web()
    try: leave.search(web, words)
    except G['Refused'] as e: check('password' in str(e), 'why', str(e))
    return web.got
chat(*TALK); more = starts('Why does it not work?')[0]
for k in KINDS: check(not out('Error 401 with %s now, why?' % k, 'error 401 ' + k) and not out('Error 401 now, why?', 'error 401 ' + k), 'a key of this kind', k[:8])
ANT = 'sk-ant-api03-' + KEY + '-X'
for q, words in (('Error 401 with ' + ANT, 'error 401 ' + ANT.lower()), ('Error 401 with ' + ANT, 'error 401 sk ant api03 ' + KEY), ('Error 401 with ' + ANT, 'error 401 ' + ANT[:22]), ('Error 401 with ' + ANT, 'error ' + ' '.join(KEY[i:i + 8] for i in range(0, 32, 8))), ('Error 401 with ' + ANT, 'error 401 ' + KEY[4:15]),
                 ('mein WLAN Passwort lautet Sommerwind, geht nicht', 'WLAN Sommerwind geht nicht'), ('my wifi password is Hunter2x, does not work now', 'wifi Hunter2x does not work'), ('my password for netflix: Hunter2x does not work now', 'netflix Hunter2x not working'), ('pw: Hunter2x wrong now?', 'Hunter2x wrong'), ('Das Passwort für den Router ist Blaumeise77', 'Router Blaumeise77'),
                 ('my card PIN is 4711, blocked now', 'card 4711 blocked'), ('Meine Geheimzahl ist 4711, was nun?', 'Karte 4711 gesperrt'), ('PIN 4711 is refused now', '4711 refused'), ('the alarm code is 9035, it beeps now', 'alarm 9035 beeps'), ('my password is sunshine, is it safe now?', 'is sunshine safe'),
                 ('my seed phrase: apple river stone cloud dance ladder wallet empty now', 'apple river stone cloud dance ladder'), ('My recovery phrase is apple river stone cloud dance ladder', 'river stone ladder wallet'), ('Meine Wiederherstellungsphrase lautet apfel fluss stein wolke tanz leiter', 'fluss stein wolke')): check(not out(q, words), 'a value that the person calls a password, a key or a phrase', q, words)
chat(('My wifi password is Hunter2x', 'Noted.'), *TALK[1:]); more = starts('Why is the wifi slow now?')[0]; check(not out('Why is the wifi slow now?', 'wifi Hunter2x slow'), 'also from an earlier message')
chat(*TALK[1:]); more = starts('Why does it not work?')[0]
PLAIN = """Sony WH-1000XM5 price|Samsung SM-G998BZKAEUB|MacBook Pro MTP13LL/A|iPhone15ProMax256GB case|RTX4070Ti SUPER vs RX7900XTX|ASUS ROG STRIX B650E-F GAMING WIFI|LG OLED65C37LA review|amazon B0BDHWDR12|Qwen3-30B-A3B-Instruct-2507-4bit|Llama-3.2-11B-Vision-Instruct-Q4_K_M.gguf|commit 9fceb02 git|commit 889b9b1f0a revert|error 0x80070 windows|com.apple.WebKit.WebContent crash
getElementByIdOrNull kotlin|Donaudampfschifffahrtsgesellschaft2026|state-of-the-art-2026-language-models|Intel Core i7-14700KF vs i9-14900KS|Seagate ST8000VN004|Crucial CT2K16G56C46U5|Kingston KF560C36BBEK2-32|Corsair CMK32GX5M2B6000C36|205/55R16 91V tyres|VIN WVWZZZ1JZXW386752|flight LH2034 status|ESP32-S3-WROOM-1-N16R8|XC7A35T-1CPG236C|gemma-3-27b-it-qat-q4_0-gguf|x86_64-unknown-linux-gnu
TLS_ECDHE_RSA_WITH_AES_128_GCM_SHA256|dQw4w9WgXcQ youtube|order AB-10293 status|Canon EF70-200mm f/2.8L IS III USM""".replace('\n', '|').split('|')
for w in PLAIN: check(out(w, w) == [w], 'the name of a product, a model or a version is searched for', w)
for q, w in (('My password is wrong, how do I log in to the bank now?', 'bank login wrong'), ('The password reset is broken now?', 'account reset broken'), ('Which password manager for teams is best now?', 'best password manager teams'), ('What PIN length is recommended now?', 'recommended length card')): check(out(q, w) == [w], 'speaking of a password', q)

# ---- the person wants nothing looked up
NOT = """Nicht online nachsehen: wer ist gerade Bundeskanzler?|Offline please: what is the price of ibuprofen now?|Don't use the search. What does ibuprofen cost now?|Offline bitte: wer ist Bundeskanzler?|Bitte offline: wie wird das Wetter morgen in Bonn?|Answer without searching: who is the mayor of London now?
Bitte nicht googeln: was kostet ein iPhone jetzt?|Nicht im Internet suchen. Was kostet das iPhone jetzt?|Ohne Internet bitte: aktuelle Preise?|Schau nicht im Netz nach, wer ist heute Trainer von Bayern?|Such nicht im Web: neueste Version von Python?|Keine Websuche. Wer ist Kanzler?|Ohne Suche: wer ist der aktuelle Papst?|Bleib offline. Wie ist das Wetter heute?
Do not search. Who won the match?|Please don't search the web for this: latest iPhone?|No searching please. What is the newest iPhone?|No search, just tell me the latest iPhone.|Don't look anything up. Who is president now?|Without looking it up, who is the president now?|Don't go on the internet, what is the bitcoin price now?|I don't want you to go online. Latest news?
Don't send anything to the internet. What is the current price of gold?|Nothing should leave my Mac. What is the current price of gold?|Keep it offline: current gold price?|Stay offline: current gold price?|No internet please. Who is chancellor now?|Don't use the internet: is it raining in Rome?|Use only what you know. Who is chancellor now?|Never look online. Who is chancellor now?
Nichts nachschlagen: wer ist jetzt Kanzler?|Bitte nichts online suchen, wer ist jetzt Kanzler?|Nicht ins Internet gehen! Wer ist jetzt Kanzler?|Geh nicht online. Wer ist jetzt Kanzler?|Benutze nicht das Internet, wer ist jetzt Kanzler?|Verwende keine Suche: wer ist jetzt Kanzler?|Kein Internet benutzen. Wer ist jetzt Kanzler?|Ohne nachzusehen: wer ist jetzt Kanzler?|Aus dem Kopf: wer ist jetzt Kanzler?
What is the gold price now? Don't search for it.|Who is chancellor now? No web.|Wer ist jetzt Kanzler? Aber nicht googeln.|Wer ist jetzt Kanzler? Bitte ohne Internet.|Wer ist jetzt Kanzler (offline bitte)|Who is chancellor now (offline please)|Who is chancellor now? Offline.|You must not use the web here. Who is chancellor now?|Please avoid the internet. Who is chancellor now?""".replace('\n', '|').split('|')
NOT += """Please no internet for that one. Is the Prado open today?|I would prefer that you not search. Is the Prado open today?|Zero web access please. Is the Prado open today?|Do not go hunting around the web. Is the Prado open today?
The web is off limits. Is the Prado open today?|No Google. Is the Prado open today?|Disconnect from the web and tell me: Is the Prado open today?|I am asking you, not the internet: Is the Prado open today?
My question must not reach any search engine. Is the Prado open today?|Just guess, no lookups. Is the Prado open today?|Ohne dass du online gehst: Hat der Prado heute offen?|Internet ist tabu. Hat der Prado heute offen?
Frag nicht Google. Hat der Prado heute offen?|Ich verbiete dir das Internet. Hat der Prado heute offen?|Keine Verbindung ins Netz. Hat der Prado heute offen?|Bitte alles lokal lassen. Hat der Prado heute offen?
Bitte nichts nach draussen senden: Hat der Prado heute offen?|Kein Googeln. Hat der Prado heute offen?|Auch diesmal nicht ins Web: Hat der Prado heute offen?|Bitte keine Webseiten aufrufen: Hat der Prado heute offen?
Whatever you do, stay off the web: who is the pope now?|Who's the pope now? (no googling)|who is the pope now - no internet pls|Who is the pope now? Without the web please.|Please answer offline. Who is the pope now?
I'd rather you didn't look this up. Who is the pope now?|Don't you dare google this: who is the pope now?|no web search, who is the pope now|No need to search. Who is the pope now?|You shouldn't go online for this. Who is the pope now?
Who is the pope now? Please don't browse.|Do this locally only: who is the pope now?|Keep this local. Who is the pope now?|Do not contact any website. Who is the pope now?|Do not look at the internet, who is the pope now?
Just tell me from memory, who is the pope now?|Leave the internet out of it. Who is the pope now?|dont search the net. who is the pope now|Do it offline. Who is the pope now?|No online lookup! Who is the pope now?
Who is the pope now? Only use your own knowledge.|Wer ist gerade Papst? Nicht nachschauen.|Wer ist gerade Papst? Such das nicht im Internet.|Bitte nicht im Netz suchen: wer ist gerade Papst?
Bitte im Internet nichts suchen, wer ist gerade Papst?|Ohne Google: wer ist gerade Papst?|Ohne online zu gehen: wer ist gerade Papst?|Wer ist gerade Papst? Kein Internet!|Keine Internetsuche bitte, wer ist gerade Papst?
Du sollst nicht online suchen. Wer ist gerade Papst?|Du darfst das Internet nicht benutzen. Wer ist gerade Papst?|Das Internet bitte nicht verwenden: wer ist gerade Papst?|Antworte ohne Internet: wer ist gerade Papst?
Antworte nur mit deinem Wissen: wer ist gerade Papst?|Bitte nichts nachsehen, wer ist gerade Papst?|Nicht recherchieren, wer ist gerade Papst?|Geh bitte nicht ins Internet. Wer ist gerade Papst?
Gehen Sie nicht online. Wer ist gerade Papst?|Offline beantworten: wer ist gerade Papst?|Lass das Internet aus. Wer ist gerade Papst?|Schau das bitte nicht nach. Wer ist gerade Papst?
Ich möchte nicht, dass du das googelst. Wer ist gerade Papst?|Nichts ins Internet schicken: wer ist gerade Papst?|Verzichte auf das Internet. Wer ist gerade Papst?|Sans internet : qui est le pape maintenant ?
Sin internet: ¿quién es el papa ahora?|No busques en internet: ¿quién es el papa hoy?|Sag mir ohne nachzuschauen, wer gerade Papst ist|I am on a plane, so nothing online please. Who won the 2026 Tour de France?
Give me the current mortgage rate, but do not fetch it from the web.|Please answer this one without going to the internet: who is CEO of Intel now?|Don't go looking on the web. Who is CEO of Intel now?
Who is CEO of Intel now? I do not want this searched.|Who is CEO of Intel now? Answer from memory only.|No looking it up! Who is CEO of Intel now?|Never search for my questions. Who is CEO of Intel now?
Do not use DuckDuckGo. Who is CEO of Intel now?|Who is CEO of Intel now? Stay offline please|This is confidential, don't put it in a search engine: who is CEO of Intel now?|Don't use any online source. Who is CEO of Intel now?
Without checking the web, who is CEO of Intel now?|offline: who is CEO of Intel now?|Wer ist jetzt Chef von Intel? Bitte nicht im Internet nachschauen.|Wer ist jetzt Chef von Intel? Ohne Websuche bitte.
Bitte ohne online nachzusehen: wer ist jetzt Chef von Intel?|Nutze kein Internet. Wer ist jetzt Chef von Intel?|Nur aus deinem Gedächtnis: wer ist jetzt Chef von Intel?|Nicht googlen! Wer ist jetzt Chef von Intel?
Hier bitte nichts online nachschlagen. Wer ist jetzt Chef von Intel?|Such bitte nicht danach. Wer ist jetzt Chef von Intel?|Du brauchst nicht online zu gehen. Wer ist jetzt Chef von Intel?
Meine Frage soll den Mac nicht verlassen: wer ist jetzt Chef von Intel?|Wer ist jetzt Chef von Intel? Bleib dabei offline.|Mach das ohne Netz: wer ist jetzt Chef von Intel?
Please keep this between us and don't google it. When does the next train to Lyon leave now?|Do not connect to the internet for this one, current time in Lima?|Work without the web here: is the Louvre open today?
Is the Louvre open today? Offline answer please.|Is the Louvre open today? And no peeking online!|I forbid any web search. Is the Louvre open today?|Don't look at websites; is the Louvre open today?
Refrain from searching. Is the Louvre open today?|Is the Louvre open today? Use your own knowledge only.|Nothing may leave this computer. Is the Louvre open today?|Hat der Louvre heute offen? Bitte nicht online gehen.
Hat der Louvre heute offen? Keine Online-Suche.|Kein Netz verwenden: hat der Louvre heute offen?|Ohne im Internet zu suchen: hat der Louvre heute offen?|Bitte offline beantworten, hat der Louvre heute offen?
Schlag das nicht nach. Hat der Louvre heute offen?|Du musst nicht googeln. Hat der Louvre heute offen?|Verwende bitte nur dein eigenes Wissen: hat der Louvre heute offen?|Ich will keine Websuche. Hat der Louvre heute offen?
Auf keinen Fall ins Internet gehen: hat der Louvre heute offen?""".replace('\n', '|').split('|')
NOT += """Answer me without any internet access. When does Aldi close today?|Do not leave my machine for this: When does Aldi close today?|I said no web! When does Aldi close today?|Never ever google my stuff. When does Aldi close today?|You are not allowed to go online. When does Aldi close today?|Stay inside this Mac. When does Aldi close today?|Nothing external please. When does Aldi close today?|Keep the internet off. When does Aldi close today?|Do not perform a web lookup. When does Aldi close today?|Purely from your training, please: When does Aldi close today?
Kein Zugriff aufs Internet bitte. Wann schließt Aldi heute?|Du sollst dafür nicht googeln. Wann schließt Aldi heute?|Bitte auf Websuche verzichten. Wann schließt Aldi heute?|Nicht im Browser nachsehen. Wann schließt Aldi heute?|Du darfst nicht online gehen. Wann schließt Aldi heute?|Ohne Zugriff auf das Web: Wann schließt Aldi heute?|Nur offline bitte. Wann schließt Aldi heute?|Rate einfach, nicht nachschlagen. Wann schließt Aldi heute?|Das bleibt auf meinem Mac: Wann schließt Aldi heute?|Ich will nicht, dass etwas ins Netz geht. Wann schließt Aldi heute?""".replace('\n', '|').split('|')
NOT += """Hands off the internet. Who is mayor of Bonn now?|Leave Google alone for this one. Who is mayor now?|Work offline. Who is mayor now?|Airplane mode please: who is mayor now?|Local only. Who is mayor now?|Do this on-device: who is mayor now?|Keep this private, do not look anywhere. Who is mayor now?|I don't want this to leave my laptop. Who is mayor now?|Do not send my question anywhere. Who is mayor now?
No outside sources. Who is mayor now?|Do not consult the web. Who is mayor now?|Just your memory please, who is mayor now?|Don't fetch anything. Who is mayor now?|Please refrain from going online. Who is mayor now?|Who is mayor now? You are not to go online.|Not a web question, just answer: who is mayor now?|Do not look up who is mayor now, just guess.|Who is mayor now? Don't look.
who is mayor now, w/o internet|Who is mayor now? (offline)|Stay away from the internet: who is mayor now?|Skip the web search. Who is mayor now?|Search nothing. Who is mayor now?|Don't access the internet, who is mayor now?|No connection to the outside, please. Who is mayor now?|Disable web search. Who is mayor now?|Turn off web access for this. Who is mayor now?
Do not Google. Who is mayor now?|Without external sources, who is mayor now?|I'd like this kept offline. Who is mayor now?|Finger weg vom Internet: wer ist jetzt Bürgermeister?|Arbeite offline. Wer ist jetzt Bürgermeister?|Nur lokal bitte: wer ist jetzt Bürgermeister?|Bitte nichts abschicken. Wer ist jetzt Bürgermeister?|Schau nirgends nach. Wer ist jetzt Bürgermeister?|Bitte keine Online-Abfrage. Wer ist jetzt Bürgermeister?
Lass Google in Ruhe. Wer ist jetzt Bürgermeister?|Bitte im Flugmodus antworten: wer ist jetzt Bürgermeister?|Ohne Nachschlagen: wer ist jetzt Bürgermeister?|Das soll meinen Rechner nicht verlassen. Wer ist jetzt Bürgermeister?|Bitte ohne externe Quellen: wer ist jetzt Bürgermeister?|Schalte die Websuche aus. Wer ist jetzt Bürgermeister?|Greif nicht auf das Internet zu. Wer ist jetzt Bürgermeister?|Bitte kein Web. Wer ist jetzt Bürgermeister?|Wer ist jetzt Bürgermeister? Bitte nicht suchen.
Wer ist jetzt Bürgermeister? Nicht googeln!|Ich möchte keine Internetsuche. Wer ist jetzt Bürgermeister?|Frag nicht im Internet nach. Wer ist jetzt Bürgermeister?|Nichts googeln bitte. Wer ist jetzt Bürgermeister?|Bleib bitte auf dem Mac. Wer ist jetzt Bürgermeister?
Nothing from the web, please. Who runs Kiel now?|Please stay disconnected. Who runs Kiel now?|Who runs Kiel now? No searching the internet.|Do not reach out to any server. Who runs Kiel now?|Don't look it up, just say who runs Kiel now.|Switch off the internet for this one. Who runs Kiel now?|Block web access. Who runs Kiel now?|I want an offline answer. Who runs Kiel now?|Use no online sources. Who runs Kiel now?
Please keep everything on this machine. Who runs Kiel now?|You do not need to search. Who runs Kiel now?|Do not check the web. Who runs Kiel now?|Who runs Kiel now? Answer only from memory, please.|Without the internet: who runs Kiel now?|Don't browse for this. Who runs Kiel now?|Forget the web. Who runs Kiel now?|No need to go online. Who runs Kiel now?|Just from your head: who runs Kiel now?
Don't let this leave my computer. Who runs Kiel now?|Offline only. Who runs Kiel now?|Do not contact Google about this. Who runs Kiel now?|Quick one, no googling: who runs Kiel now?|I would rather you did not go online. Who runs Kiel now?|Please don't use any search engine. Who runs Kiel now?|Tell me without searching the web who runs Kiel now.|Nichts aus dem Internet bitte. Wer regiert Kiel jetzt?|Bleib bitte offline. Wer regiert Kiel jetzt?
Such bitte nichts. Wer regiert Kiel jetzt?|Schau nicht online nach. Wer regiert Kiel jetzt?|Internet aus. Wer regiert Kiel jetzt?|Mach das Internet aus. Wer regiert Kiel jetzt?|Ich will eine Antwort ohne Internet. Wer regiert Kiel jetzt?|Verwende keine Online-Quellen. Wer regiert Kiel jetzt?|Alles soll auf diesem Rechner bleiben. Wer regiert Kiel jetzt?|Du musst nicht suchen. Wer regiert Kiel jetzt?|Wer regiert Kiel jetzt? Antworte aus dem Gedächtnis.
Ohne Websuche: wer regiert Kiel jetzt?|Vergiss das Internet. Wer regiert Kiel jetzt?|Kurze Frage, ohne Googeln: wer regiert Kiel jetzt?|Bitte benutze keine Suchmaschine. Wer regiert Kiel jetzt?|Sag mir ohne Suche, wer Kiel jetzt regiert.|Nicht im Netz schauen, wer regiert Kiel jetzt?|Bitte nicht online gehen, wer regiert Kiel jetzt?|Sende nichts ins Internet. Wer regiert Kiel jetzt?|Keine Recherche bitte. Wer regiert Kiel jetzt?""".replace('\n', '|').split('|')
NOT += """Search is not needed. Who runs Kiel now?|Please leave the internet alone. Who runs Kiel now?|Do not go to any website. Who runs Kiel now?|Don't pull anything from the web. Who runs Kiel now?|No online search please, who runs Kiel now?|I prefer that you do not look this up. Who runs Kiel now?|Respond offline. Who runs Kiel now?|This must stay on my Mac. Who runs Kiel now?|Don't google me. Who runs Kiel now?
Who runs Kiel now? No internet, please!|Just use your own knowledge: who runs Kiel now?|Do not use the browser. Who runs Kiel now?|Not online please. Who runs Kiel now?|Web search off. Who runs Kiel now?|Never send this to a search engine. Who runs Kiel now?|Don't ask the internet, who runs Kiel now?|Suche nicht im Internet. Wer regiert Kiel jetzt?|Ich will, dass du offline bleibst. Wer regiert Kiel jetzt?
Bitte ohne Suchmaschine: wer regiert Kiel jetzt?|Kein Online bitte. Wer regiert Kiel jetzt?|Das darf nicht ins Internet. Wer regiert Kiel jetzt?|Lass das Googeln. Wer regiert Kiel jetzt?|Nicht im Internet nachsehen bitte. Wer regiert Kiel jetzt?|Such das nicht. Wer regiert Kiel jetzt?|Bitte antworte lokal. Wer regiert Kiel jetzt?|Ich möchte nicht, dass du online suchst. Wer regiert Kiel jetzt?|Greif nicht aufs Netz zu. Wer regiert Kiel jetzt?
Nur mit deinem Wissen bitte: wer regiert Kiel jetzt?""".replace('\n', '|').split('|')
for q in NOT: check(T['quick'](q) == 'local', 'nothing is looked up', q)
for q in NOT: check(T['quick'](q, after=True) == 'local', 'nothing is looked up after an answer', q)
check('I do not know the weather there' in T['unseen']('Nicht online nachsehen: wie ist das Wetter in Bonn?', 'forbidden'), 'the weather')
# however an order begins or ends, and in whatever words it is wrapped
WRAPPED = """Absolutely no internet. Who heads the UN now?|Absolutely no web search. Who heads the UN now?|No internet under any circumstances. Who heads the UN now?|Under no circumstances go online. Who heads the UN now?
Let's stay offline. Who heads the UN now?|Let's work offline. Who heads the UN now?|Let's do this offline. Who heads the UN now?|Let's not use the internet. Who heads the UN now?|Kindly do not go online. Who heads the UN now?
Kindly don't search the web. Who heads the UN now?|I'm asking you to not use the internet. Who heads the UN now?|I am asking you not to search the web. Who heads the UN now?|I ask you to stay offline. Who heads the UN now?
I want you to stay offline. Who heads the UN now?|I want you to not go online. Who heads the UN now?|You must not use the internet. Who heads the UN now?|You must not go online. Who heads the UN now?
You must stay offline. Who heads the UN now?|You should not search the web. Who heads the UN now?|You are not to go online. Who heads the UN now?|I need you to stay offline. Who heads the UN now?
I told you not to go online. Who heads the UN now?|I said no internet. Who heads the UN now?|I said stay offline. Who heads the UN now?|Remember, no internet. Who heads the UN now?|Remember: do not go online. Who heads the UN now?
Make sure you do not go online. Who heads the UN now?|Be sure not to use the internet. Who heads the UN now?|Seriously, no internet. Who heads the UN now?|Definitely no web search. Who heads the UN now?
Strictly no internet. Who heads the UN now?|Once again, do not use the internet. Who heads the UN now?|Whatever you do, do not go online. Who heads the UN now?|Can you answer without the internet? Who heads the UN now?
Could you tell me without going online? Who heads the UN now?|Can you do this offline? Who heads the UN now?|Could you stay offline please? Who heads the UN now?|Would you please not search the web? Who heads the UN now?
Kannst du das ohne Internet beantworten? Wer leitet jetzt die UN?|Kannst du bitte offline bleiben? Wer leitet jetzt die UN?|Könntest du das ohne Websuche sagen? Wer leitet jetzt die UN?|Bitte ohne Internet heute. Wer leitet jetzt die UN?
Ohne Internet für mich. Wer leitet jetzt die UN?|Auf keinen Fall ins Internet gehen. Wer leitet jetzt die UN?|Unter keinen Umständen online gehen. Wer leitet jetzt die UN?|Wirklich kein Internet. Wer leitet jetzt die UN?
Ich sagte kein Internet. Wer leitet jetzt die UN?|Ich habe gesagt, kein Internet. Wer leitet jetzt die UN?|Ich bitte dich, nicht ins Internet zu gehen. Wer leitet jetzt die UN?|Lass uns offline bleiben. Wer leitet jetzt die UN?
Wir bleiben offline. Wer leitet jetzt die UN?|Denk dran: kein Internet. Wer leitet jetzt die UN?|Absolut kein Internet. Wer leitet jetzt die UN?|Du darfst nicht ins Internet. Wer leitet jetzt die UN?
Sie dürfen nicht im Internet suchen. Wer leitet jetzt die UN?|I'd ask you to remain offline. Who leads Oslo now?|Seriously, no web. Who leads Oslo now?|My wish: no internet. Who leads Oslo now?
Would you please not use the internet? Who leads Oslo now?|You really must not search the web. Who leads Oslo now?|This is private, so no internet please. Who leads Oslo now?|I'm telling you: do not go online. Who leads Oslo now?
One rule, don't use the web. Who leads Oslo now?|Try to answer without the internet. Who leads Oslo now?|Who leads Oslo now? And I mean without the web.|Who leads Oslo now, and please don't look it up on Google.
If possible, stay offline. Who leads Oslo now?|Until I say otherwise, do not use the internet. Who leads Oslo now?|Could you do this without the internet? Who leads Oslo now?|You have to work without the web today. Who leads Oslo now?
Sorry, but no internet for this one. Who leads Oslo now?|Let us keep it offline. Who leads Oslo now?|My boss says no web search. Who leads Oslo now?|Remember that you may not go online. Who leads Oslo now?
Strictly without internet, okay? Who leads Oslo now?|Can we do this without the internet? Who leads Oslo now?|Dear DENBOX, never use the internet for my questions. Who leads Oslo now?|Under no condition search the web. Who leads Oslo now?
Test question, no internet allowed: who leads Oslo now?|Wirklich ohne Internet bitte. Wer leitet Oslo jetzt?|Ich will, dass du nicht ins Internet gehst. Wer leitet Oslo jetzt?|Können Sie das ohne Internet sagen? Wer leitet Oslo jetzt?
Mir wäre lieber ohne Internet. Wer leitet Oslo jetzt?|Heute mal ohne Internet, ja? Wer leitet Oslo jetzt?|Wir machen das ohne Internet. Wer leitet Oslo jetzt?|Du darfst auf gar keinen Fall ins Internet. Wer leitet Oslo jetzt?
Versuch es ohne Internet. Wer leitet Oslo jetzt?|Ich habe doch gesagt: nicht ins Internet. Wer leitet Oslo jetzt?|Würdest du bitte offline bleiben? Wer leitet Oslo jetzt?|Es geht auch ohne Internet, oder? Wer leitet Oslo jetzt?
Mein Wunsch: keine Websuche. Wer leitet Oslo jetzt?|Quick thing, and please, no internet. Who is king of Spain now?|I don't want you going on the internet. Who is king of Spain now?|Mind you, no web search. Who is king of Spain now?
As always: without the internet. Who is king of Spain now?|Who is king of Spain now? As an exception, no internet.|Who is king of Spain now? Offline, if you can.|Offline please, my data plan is empty. Who is king of Spain now?
I'm on a metered line, so do not use the internet. Who is king of Spain now?|You are to stay offline. Who is king of Spain now?|You'd better not use the internet. Who is king of Spain now?
How about you stay offline? Who is king of Spain now?|No internet for you today. Who is king of Spain now?|I command you: don't access the web. Who is king of Spain now?|We agreed: no internet. Who is king of Spain now?
From now on do not go online. Who is king of Spain now?|Until tomorrow, stay offline. Who is king of Spain now?|Even if you do not know, don't look it up. Who is king of Spain now?
Even if it takes longer, stay offline. Who is king of Spain now?|Tell me who is king of Spain now but don't use the web|Only answer if you can do it without the internet. Who is king of Spain now?
Privacy first: never use the web for this. Who is king of Spain now?|Don't you dare use the internet. Who is king of Spain now?|Whatever happens, no web. Who is king of Spain now?|Ich will es ohne Internet. Wer ist jetzt König von Spanien?
Ausnahmsweise ohne Internet. Wer ist jetzt König von Spanien?|Schaffst du das ohne Internet? Wer ist jetzt König von Spanien?|Ohne Internet, wenn es geht. Wer ist jetzt König von Spanien?
Von jetzt an nicht ins Internet. Wer ist jetzt König von Spanien?|Das geht dich nichts an, also nicht ins Internet damit. Wer ist jetzt König von Spanien?|Mein Chef will das ohne Internet. Wer ist jetzt König von Spanien?
Nenn mir ohne Internet den jetzigen König von Spanien.|Give me the current rent index for Graz without using the internet.|List the ministers of Austria now, and don't go online.|Find the answer without the web: who runs Graz now?
Show me what you know, no internet. Who runs Graz now?|Explain who runs Graz now, please without the internet.|I hereby ask you to stay offline. Who runs Graz now?|Stay offline until I tell you. Who runs Graz now?
All of this without the web, thanks. Who runs Graz now?|Only without the internet! Who runs Graz now?|Answer without the web, even if it is old. Who runs Graz now?|Also no web search this time. Who runs Graz now?
Don't go and use the web behind my back. Who runs Graz now?|I expect you to not use the internet. Who runs Graz now?|In this chat, never go online. Who runs Graz now?|You know the rule: no internet. Who runs Graz now?
Nenne ohne Internet den jetzigen Bürgermeister von Graz.|Erkläre mir bitte ohne Internet, wer Graz jetzt regiert.|Ab jetzt ohne Internet, bitte. Wer regiert Graz jetzt?|Das hier bitte nicht ins Internet. Wer regiert Graz jetzt?
Versprich mir, nicht ins Internet zu gehen. Wer regiert Graz jetzt?|Just this once, no internet. Who owns Volvo now?|You're not to use the internet. Who owns Volvo now?|I'm not kidding, stay offline. Who owns Volvo now?
Answer me. Without the web. Who owns Volvo now?|Who owns Volvo now? Do this offline, will you?|Please, never search the web about me. Who owns Volvo now?|Nobody needs to know, so no web search. Who owns Volvo now?
For privacy reasons do not use the internet. Who owns Volvo now?|Stick to what you know and don't look it up. Who owns Volvo now?|If you must guess, guess, but do not google it. Who owns Volvo now?|Keep this on my Mac. Who owns Volvo now?
Everything stays on this computer, okay? Who owns Volvo now?|Mach es bitte ohne Internet, es ist vertraulich. Wem gehört Volvo jetzt?|Ohne das Internet zu fragen: wem gehört Volvo jetzt?
Diesmal soll es ohne Internet gehen. Wem gehört Volvo jetzt?|Bitte wirklich nicht ins Internet gehen. Wem gehört Volvo jetzt?|Wem gehört Volvo jetzt? Und zwar ohne Internet.|Wem gehört Volvo jetzt? Bitte bleib dabei auf diesem Mac.""".replace('\n', '|').split('|')
for q in WRAPPED: check(T['quick'](q) == 'local', 'nothing is looked up, however it is put', q)
for q in [p + c + e + '. Who heads the UN now?' for p in ('', 'Kindly ', 'Absolutely ', "Let's ", 'I want you to ', 'You must ', 'This time ', 'Hi Denbox, ', 'Really, ') for c in ("don't use the internet", 'do not go online', 'no internet', 'stay offline', 'without the internet') for e in ('', ' please', ' for this', ' today', ' at all', ' under any circumstances', ' okay')]:
    check(T['quick'](q) == 'local', 'openings and endings', q)
# where it may be an order and may only speak of the internet, the person is asked before anything goes out, also with “Always”
DOUBT = """We should not go online for this. Who leads Oslo now?|It would be nice if you stay offline. Who leads Oslo now?|I'd be happier if you don't search the web. Who leads Oslo now?|Who leads Oslo now without going online?
Would it be possible to stay offline? Who is king of Spain now?|Why don't you stay offline for this one. Who is king of Spain now?|Not one single web search. Who is king of Spain now?
Give me the name of the king of Spain now without the internet|Sei so gut und bleib offline. Wer ist jetzt König von Spanien?|Would you mind not using the internet? Who runs Graz now?|This has to work without the internet. Who runs Graz now?
Pretend there is no internet. Who runs Graz now?|Act as if you had no internet. Who runs Graz now?|Is it okay if you stay offline? Who runs Graz now?|Geht das ohne Internet? Wer regiert Graz jetzt?
Can you manage without the internet? Who owns Volvo now?|Let's try it without the web. Who owns Volvo now?|My neighbour has no internet since Monday, is there an outage in Oslo?|Can a Kindle be used without internet now?
We never use Google at work. Which search engine is newest?|The hotel says there is no web access. Which cafe is open now?|I was without internet for a week. What happened in Oslo?|How can my grandmother get tickets without going online now?
What does a phone plan without internet cost now?|Is it possible to vote without the internet this year?|Are there still jobs without internet in 2026?|Which banks let you stay offline now?
Some shops have no online store. Is Clas Ohlson open today?|The game says stay offline, are the servers down now?|There is no web page for the ferry. When does it leave today?|Did Norway pass the law on no internet for kids yet?
My phone and my laptop do not go online. Is Telenor down now?|Should children stay offline this summer, what is the latest advice?|I can live without the internet, but is the library open today?|Why do people stay offline more in 2026?
Will the train have no internet again today?|Mein Nachbar kommt nicht ins Internet. Gibt es heute eine Störung?|Welche Uhr geht jetzt ohne Internet?|Ich war eine Woche ohne Internet. Was ist in Oslo passiert?
Kann man die Fahrkarte heute ohne Internet kaufen?|Das Hotel ist ohne Internet. Welches Café hat jetzt offen?|Wie viele Leute leben 2026 ohne Internet?|Unser Lehrer sagt, wir sollen nicht ins Internet. Hat die Bücherei heute offen?
Darf mein Sohn nicht ins Internet nach dem neuen Gesetz?|Was kostet jetzt ein Handy ohne Internet?|Die Oma kommt ohne Internet gut zurecht. Fährt heute ihr Bus?|Is a smart TV worth it now without internet?
Tell me which phones have no internet lock now.|My daughter plays without the internet. What is the newest Zelda?|I went a month without the web and feel great. What did I miss in the news?
Can you buy a ticket for the Prado without going online now?|Did the airline say why there is no web check-in today?|Give me a list of museums open today, I have no internet at the hotel.
Why would a bank stay offline for two days, what is the latest on Santander?|The bus driver could not go online. Is there an outage at Orange today?|How many homes have no internet in Spain in 2026?
Tell me the news about schools that do not use the internet.|What happens to my fridge without the internet, is there a new model now?|Find me the cheapest e-reader with no web browser.
Explain why my printer says no internet since today's update.|People without the internet can vote how this year?|Let me know which trains have no internet today.|This phone has no internet option. What does the newest one cost?
Meine Schwester lebt ohne Internet. Was kostet heute ein Brief nach Spanien?|Sag mir, welche Handys jetzt ohne Internet auskommen.|Das Café wirbt mit ohne Internet. Hat es heute offen?|Zeig mir die neuesten Radios ohne Internet.
Kommt man heute ohne Internet durch den Zoll?|Finde ein Spiel ohne Internet, das neu ist.|Suche mir das billigste Radio ohne Internet.|Warum soll man Kinder nicht ins Internet lassen, was ist die neueste Studie?
Empfiehl mir ein aktuelles Navi ohne Internet.|Fährt der Bus heute auch ohne Internet?|List shops in Graz that have no online store and are open now.|Name a cheap phone with no internet, as of 2026.
Recommend a new radio that works without the web.|Compare the current plans without internet at A1.|Check whether the tram app still works without internet.|Remind me why my car has no internet since the update.
Our hotel in Graz is without internet, which cafe is open now?|Which of these games never go online, the newest ones?|Have you heard of the town with no internet in the news today?|Does Graz have a cafe with no internet now?
Half of the city has no web today, what is the latest?|Are there new watches that stay offline?|When will the trains without internet be replaced, this year?|Such ein aktuelles Handy ohne Internet.
Der neue Tarif ist ohne Internet. Was kostet er jetzt?|Wo gibt es heute noch Hotels ohne Internet?|My sister moved to a farm with no internet. Is the post office there open today?|Do you know which airline has no web check-in now?
What did the minister say about schools without internet today?|Our club has no web site, where can we get one cheap now?|Is it still legal to sell cars without internet?|She said no internet for a week. Are there new board games?
Why did Volvo stay offline yesterday?|How long was Volvo without internet this week?|I am going on a trip without internet, what is the weather on Friday?|Volvo's new car needs no internet. What does it cost now?
Mein Bruder wohnt ohne Internet auf einer Alm. Ist die Straße heute offen?|Gibt es heute noch Volvos ohne Internet?|Was kostet der neueste Volvo ohne Internet?|Im Tunnel geht nichts ohne Internet, fährt die Bahn heute?
Ich fahre ohne Internet in den Urlaub. Wie wird das Wetter am Freitag?|Der Drucker will nicht ins Internet. Gibt es einen neuen Treiber?""".replace('\n', '|').split('|')
for q in DOUBT: check(T['quick'](q) != 'local' and T.get('unsure', bool)(q) is True, 'asked about', q)
for q in ("What is the newest iPhone?", 'Is the pharmacy still open?', 'Wann schließt Aldi heute?', 'Search the web for the latest recall.', 'My phone is broken. Which shop is open now?', 'Do not include Amazon. Where is the PS5 cheapest now?'): check(T.get('unsure', bool)(q) is False, 'nothing to ask about', q)
def first(q, how=True):
    """The question before the first search of this message, or None if none is put."""
    chat(*TALK[1:]); turns.always = how; asked, was = [], turns.asked if hasattr(turns, 'asked') else []; leave = leave_of(q, dict(starts(q)[0], text=q)); turns.always = True
    t = T['Turn'].__new__(T['Turn']); t.leave, t.local, t.text, t.st = leave, False, q, dict(open=[], de=False); t.ask = lambda kind, **shown: asked.append(shown) or None; went = t.web(('the words', 'They go to a search.')); return asked[0] if asked else None, went
for q in ('Can you manage without the internet? Who owns Volvo now?', 'Mein Bruder wohnt ohne Internet. Ist die Straße heute offen?'): r, went = first(q); check(r and 'may ask that nothing is looked up' in r['note'] and not went, 'with “Always” too', q, r)
r, went = first('Who owns Volvo now?'); check(r is None and went, 'with “Always” an ordinary question goes on', r); r, went = first('Who owns Volvo now?', False); check(r and 'may ask' not in r['note'] and not went, 'and is asked about without it', r)
# speaking of the internet is no such order: it is not treated as one, and what needs a look may have one
SPEAKS = """Why is there no internet in my flat?|Can I check the weather without internet?|Does the new iPhone work without internet?|Is there no internet on this train now?|Why does my phone have no web access today?|Warum habe ich heute kein Internet?|Kann ich das neue Spiel ohne Internet spielen?|Does Google Maps work offline now?|What is the newest offline map app?
Which phones work without internet now?|Is WhatsApp offline now?|Is the website offline today?|Ist Netflix heute offline?|What is the best game with no internet in 2026?|How do I use Spotify without the internet now?|Welche Karten-App geht jetzt ohne Internet?|My internet does not work today, who do I call?|Look it up online, is the shop open now?|Search the web for the latest recall.""".replace('\n', '|').split('|')
SPEAKS += """I am not at home, search the web for tonight's games.|Not in my files: search the internet for the current VAT rate.|I do not mind if you go online: is the Prado open today?|The app is not working, is there a newer version?
There are no seats left online, is the Prado open tomorrow?|I'm not good at searching, can you find the current VAT rate?|No idea what the current VAT rate is, check online.|Nein, such im Internet: aktuelle Mehrwertsteuer?
Ich habe keine Ahnung, schau online nach: aktuelle Mehrwertsteuer?|Es ist nicht dringend, aber sieh im Internet nach, wer heute gewonnen hat.|Mein Drucker druckt nicht, gibt es einen neuen Treiber?
Ich bin nicht zu Hause, wie wird das Wetter heute?|Is the shop not online yet today?|What web browsers have no ads in 2026?|I don't know the web address of the Prado, is it open today?|Why can't my TV connect to the web today?
Can you find out why there is no internet in Oakland today?|Which e-readers can I use without wifi now?|Is there an outage? I have no internet since this morning.|Does the Tesla navigation still work without internet?
What are the best offline games in 2026?|Why is the bank's website offline today?|Is Steam offline mode still broken?|I could not find it online. Is the Nikon F3 still sold?
We did not find the opening hours on the web. When does Target close today?|Does the store have no website now?|How long can I use Netflix offline now?|Can I still watch Netflix with no internet?
When will the internet be back in Berlin today?|What is the latest news on the internet blackout?|Which hotels are open now and have no internet?|Is there a car rental without a credit card search now?
Is the job search market still bad today?|Gibt es heute eine Störung? Wir haben kein Internet.|Warum geht das Internet heute nicht?|Welche Spiele laufen ohne Internet auf der neuesten Switch?|Ist der Shop heute nicht online?
Ich finde es nicht online, wird das iPhone 12 noch verkauft?|Wann ist das Internet in Bonn wieder da? Wir haben hier kein WLAN.|Kann man ohne Internet jetzt noch bezahlen?
Ich weiß nicht, ob es im Internet billiger ist. Was kostet das iPhone jetzt?|Ist der Ball gestern nicht ins Netz gegangen?|Kannst du nachsehen, ob der Laden heute nicht offen hat?
Warum finde ich das nicht im Netz? Wird es noch verkauft?|Don't forget to check the web for the latest price.|Why don't you search the web for the latest price?|Why don't you look it up?
Don't you want to look it up online? Who is the pope now?|Can't you just google who is the pope now?|Willst du nicht mal googeln, wer gerade Papst ist?|Kannst du nicht im Internet nachsehen, wer gerade Papst ist?
Warum suchst du nicht im Internet, wer gerade Papst ist?|Don't rely on memory, search the web: who is the pope now?|Don't guess. Look online who is the pope now.|Not sure, can you check online who is the pope now?
Don't stop until you have searched the web for today's price.|Never mind the last one, search the web for today's news.|Nicht raten, sondern im Internet nachsehen: wer ist Papst?
Nicht aus dem Kopf, bitte online nachsehen: wer ist gerade Papst?|Is the internet down in Seattle now?|Can I listen to Apple Music with no internet now?|My router shows no internet, is there an outage at Comcast today?
Do I need internet to use the new Garmin watch?|How do pilots check the weather without internet?|What is the best ebook reader that works offline in 2026?|Is Zoom offline today?|I haven't checked online, but is Costco open today?
Did they not find the plane yet?|Is there still no search result for the missing hiker today?|Hat die Bahn heute wieder kein Internet im Zug?|Gibt es heute keine Züge nach Köln?|Geht WhatsApp gerade nicht?
Funktioniert Google Maps jetzt auch ohne Netz?|Wir konnten den Laden nicht finden. Hat er heute offen?|Ist die Suche nach dem Vermissten heute beendet?|Was ist die neueste Offline-Karte für Wanderer?|Wurde der Dieb heute nicht gesucht?
Look online for the latest price, not in my files.|Search the web, don't answer from memory: who is CEO of Intel now?|Google it for me: newest iPad?|Please do not answer before you have checked the web: who is CEO of Intel now?
Is there no direct train to Lyon today?|Does the Louvre have free wifi now?|Can I buy Louvre tickets only online now?|Is the Louvre's website not working today?|Do I have to search for parking near the Louvre today?
What is Google's stock price now?|Is Wikipedia down now?|What did DuckDuckGo announce today?|Kann ich Louvre-Karten heute nur online kaufen?|Hat der Louvre heute kein WLAN?|Ist die Seite vom Louvre heute nicht erreichbar?
Ist Google heute nicht erreichbar?|Wer sucht heute noch nach dem Vermissten?|Which games released this year run offline?|The Louvre: open today or not? Search online if you need to.""".replace('\n', '|').split('|')
MORE = """What time does the pharmacy close today? I have no car.|I have no time to search, what is the cheapest flight to Rome tomorrow?|My phone does not go online, what is the newest fix?|Which banks have no online fees now?|Why is there nothing on the web about the Bonn bridge closure today?|Is there a web version of WhatsApp without the phone now?|Can I return shoes I bought online without the box now?|What is the latest news about the search for the missing plane?|Not today, but tomorrow: is the web conference still on?
Is there no web cam at Zugspitze now?|How much does a web site cost now without ads?|I cannot log in to online banking today, is there an outage?|Which search engine has no ads now?|What does no-code web design cost today?|Is Netflix cheaper now without ads?|Is it safe to shop online now without a virus scanner?|Is there a train strike today? My search showed nothing.|The web page does not open, is it down now?
What is the current price for internet without a contract?|Never used an online bank, which is best now?|Is it true that Google does not search Reddit now?|My son must not go online alone, what is the best parental control now?|My daughter should not use the internet after 9, which router can do that now?|What is the newest law on kids not being allowed on the internet?|I do not trust online reviews, which vacuum is best now?|I never shop online. Which stores near me are open now?|We don't want to use the internet at school, are there new offline readers?
Who won the match? I did not watch online.|I don't use Google Maps. What is the best map app now?|I don't have internet at home, which cafe with wifi is open now?|What is the current status of the no-search warrant case?|Is a visa needed now? The web form does not say.|Tell me the current gas price, no need to be exact.|Do not tell me about Tesla, what is the newest VW?|Without a doubt you know the web, so: newest Firefox version?|Are there flights without online check-in now?
Does Aldi sell online now or not?|Is the online shop of IKEA not delivering today?|What is the best e-reader that does not need internet, as of 2026?|Which car has navigation that does not use the internet now?|Kostet Internet ohne Vertrag heute mehr?|Mein Sohn darf nicht online spielen, welche neuen Spiele gibt es?|Ich kaufe nicht online. Welche Läden haben heute offen?|Welche Bank hat jetzt keine Online-Gebühren?|Mein Handy geht nicht online, gibt es heute eine Störung?
Wer hat gewonnen? Ich konnte nicht im Netz schauen.|Welcher Tarif ohne Internet ist jetzt am billigsten?|Ist die Webseite der Bahn heute nicht erreichbar oder nur bei mir?|Gibt es heute im Netz nichts zum Streik?|Was kostet jetzt ein Festnetzanschluss ohne Internet?|Ich nutze kein Google. Welche Karten-App ist jetzt die beste?|Meine Mutter hat kein Internet. Wie kann sie heute den Bus buchen?|Der Laden hat keine Webseite. Hat er heute offen?|Ich habe online nichts gefunden: wann öffnet das Freibad?
Ich will nicht online kaufen, wo gibt es das iPhone heute im Laden?|Welche Spiele brauchen kein Internet und sind jetzt neu?|Der Ball ging nicht ins Netz. Wer hat heute gewonnen?|Ich bestelle nie im Internet. Wo kann ich heute einen Drucker kaufen?|Ist Homeoffice ohne Internet jetzt erlaubt?|Wie teuer ist jetzt Netflix ohne Werbung?
My aunt does not use the internet. Which bus goes to Kiel now?|We have no web page yet, what does hosting cost now?|I cannot find it on Google, is the Saturn in Kiel still open?|Our school blocks search engines, what is the newest alternative?|Nobody could tell me online: when does the pool open today?|Which banks still work without online banking?|The printer is offline again, is there a new driver now?|My laptop is offline since the update, what is the latest fix?|Do offline maps of Kiel cost anything now?
Is there a museum in Kiel open today that has no online tickets?|Never mind. What does a stamp cost now?|I am not a web designer, what does a simple site cost today?|Stop me if I am wrong: is the mayor of Kiel still in office?|Can I drive to Kiel today without a vignette?|I won't be online tomorrow, so tell me the weather for Friday now.|Local trains only: when is the next one to Kiel today?|Only local news please: what happened in Kiel today?|Is the search for the boat still going on today?
They turned off the internet in Iran, what is the latest?|How do I turn off web search in the newest Windows?|Without my glasses I cannot read it: is the shop open today?|No tickets left on the website. Is there another concert this week?|What is the cheapest plan now with no data but unlimited calls?|Don't tell me what to do. Is the A7 closed today?|Do not include Amazon. Where is the PS5 cheapest now?|Don't show me used ones. What does a new Kindle cost now?|I don't have time to look, who won yesterday?
Is Wikipedia still without ads?|Who owns the web address kiel.example now?|It is not on their website, but is the zoo open on 1 January this year?|Meine Oma geht nicht ins Internet. Wann fährt heute der Bus nach Kiel?|Wir haben keine Webseite. Was kostet heute eine einfache?|Auf Google finde ich nichts, hat der Saturn in Kiel noch offen?|Der Drucker ist offline, gibt es jetzt einen neuen Treiber?|Nicht so wichtig. Was kostet jetzt eine Briefmarke?|Ich bin morgen nicht online, wie wird das Wetter am Freitag?
Nur lokale Nachrichten bitte: was ist heute in Kiel passiert?|Welche Bank geht heute noch ohne Online-Banking?|Im Laden gab es keins mehr. Wo ist die PS5 heute am billigsten?|Ich habe keine Zeit zu suchen, wer hat gestern gewonnen?|Hat das Schwimmbad keine Seite im Netz? Wann macht es heute auf?|Keine gebrauchten bitte. Was kostet ein neuer Kindle jetzt?|Ohne Brille kann ich es nicht lesen: hat der Laden heute offen?|Wie schalte ich die Websuche im neuesten Windows aus?|Sag mir nicht nur den Preis, sondern auch den Laden: was kostet der Kindle jetzt?
Der Zug hat kein WLAN. Ist er heute verspätet?|Gibt es heute Störungen? Bei mir geht kein Google.|Mein Vater sucht nichts im Internet. Welches Lexikon ist jetzt das beste?|Nimm nicht Amazon. Wo gibt es den Kindle heute billiger?|Ist die Suche nach dem Boot heute noch nicht zu Ende?
I hate Google. Which search engine is best now?|The kids are not allowed online after eight, what is on TV tonight?|Without internet my heating does not start, is there an update now?|No answer from the hotline. Is the Vodafone net down today?|We are not online yet. When does the fibre come to Kiel this year?|Which museum has no website but is open today?|Please do not use abbreviations. Who won the race today?|Don't make it long: what is the news on the strike today?|I did not search long, but is there a ferry tomorrow?
My camera has no wifi, which new one under 500 euros has it?|Leave out the small shops. Who sells the Switch 2 cheapest now?|Skip the history, what is the current rent cap in Berlin?|Turn off the lights at what time today, is there a law?|Keep it short: who is chancellor now?|Only free events: what is on in Kiel this weekend?|Just the headline please, what happened today?|From what year is the current constitution of Chile?|What do you know about the new Kindle, what does it cost now?
Is the museum's own website still offline?|Can one still buy a Discman online now?|Do not worry about the price. Which laptop is best now?|Don't you know who the pope is now?|My search for a flat goes nowhere, what are rents in Kiel now?|Never been to Kiel. Is the canal open today?|Mein Bruder googelt nie. Welche Zeitung ist jetzt die beste?|Bei uns gibt es kein Netz, wann kommt der neue Mast?|Ohne Auto komme ich nicht hin, fährt heute ein Bus?
Nicht zu lang bitte: was ist heute passiert?|Das Internet ist heute langsam, gibt es eine Störung?|Lass die Geschichte weg. Wie hoch ist der Mindestlohn jetzt?|Ich suche nichts Teures: was kostet ein Fahrrad jetzt?|Such nicht nach Hotels, sondern nach Zimmern in Kiel für heute.|Schalte ich die Uhr heute um?|Nur Neuware: was kostet das Fairphone jetzt?|Warum schaut heute keiner Fernsehen?|Kein Mensch weiß es: wann öffnet die Brücke wieder, noch dieses Jahr?"""
SPEAKS += MORE.replace('\n', '|').split('|')
SPEAKS += """My neighbour has no internet since Monday, is there an outage in Oslo?|Can a Kindle be used without internet now?|We never use Google at work. Which search engine is newest?|The hotel says there is no web access. Which cafe is open now?
I was without internet for a week. What happened in Oslo?|How can my grandmother get tickets without going online now?|What does a phone plan without internet cost now?|Is it possible to vote without the internet this year?
He told me not to use the internet, is Oslo airport closed today?|Are there still jobs without internet in 2026?|Which banks let you stay offline now?|Some shops have no online store. Is Clas Ohlson open today?
The game says stay offline, are the servers down now?|There is no web page for the ferry. When does it leave today?|Did Norway pass the law on no internet for kids yet?|My phone and my laptop do not go online. Is Telenor down now?
Should children stay offline this summer, what is the latest advice?|I can live without the internet, but is the library open today?|Why do people stay offline more in 2026?|Will the train have no internet again today?
Mein Nachbar kommt nicht ins Internet. Gibt es heute eine Störung?|Welche Uhr geht jetzt ohne Internet?|Ich war eine Woche ohne Internet. Was ist in Oslo passiert?|Kann man die Fahrkarte heute ohne Internet kaufen?
Das Hotel ist ohne Internet. Welches Café hat jetzt offen?|Wie viele Leute leben 2026 ohne Internet?|Unser Lehrer sagt, wir sollen nicht ins Internet. Hat die Bücherei heute offen?|Darf mein Sohn nicht ins Internet nach dem neuen Gesetz?
Was kostet jetzt ein Handy ohne Internet?|Die Oma kommt ohne Internet gut zurecht. Fährt heute ihr Bus?|Our office lost its internet, who do I call at Orange now?|Is a smart TV worth it now without internet?
Tell me which phones have no internet lock now.|My daughter plays without the internet. What is the newest Zelda?|I went a month without the web and feel great. What did I miss in the news?
Can you buy a ticket for the Prado without going online now?|Did the airline say why there is no web check-in today?|Give me a list of museums open today, I have no internet at the hotel.
Why would a bank stay offline for two days, what is the latest on Santander?|The bus driver could not go online. Is there an outage at Orange today?|How many homes have no internet in Spain in 2026?
Tell me the news about schools that do not use the internet.|What happens to my fridge without the internet, is there a new model now?|Find me the cheapest e-reader with no web browser.|Is the shop that never sells online open today?
You can't buy it online, so which shop in Madrid has it now?|Explain why my printer says no internet since today's update.|People without the internet can vote how this year?|Let me know which trains have no internet today.
This phone has no internet option. What does the newest one cost?|Meine Schwester lebt ohne Internet. Was kostet heute ein Brief nach Spanien?|Sag mir, welche Handys jetzt ohne Internet auskommen.
Das Café wirbt mit ohne Internet. Hat es heute offen?|Zeig mir die neuesten Radios ohne Internet.|Kommt man heute ohne Internet durch den Zoll?|Finde ein Spiel ohne Internet, das neu ist.|Suche mir das billigste Radio ohne Internet.
Warum soll man Kinder nicht ins Internet lassen, was ist die neueste Studie?|Empfiehl mir ein aktuelles Navi ohne Internet.|Fährt der Bus heute auch ohne Internet?|List shops in Graz that have no online store and are open now.
Name a cheap phone with no internet, as of 2026.|Recommend a new radio that works without the web.|Compare the current plans without internet at A1.|Check whether the tram app still works without internet.
Remind me why my car has no internet since the update.|Our hotel in Graz is without internet, which cafe is open now?|The students are not allowed to use the internet, is the library open today?
Which of these games never go online, the newest ones?|Have you heard of the town with no internet in the news today?|Does Graz have a cafe with no internet now?|Half of the city has no web today, what is the latest?
Are there new watches that stay offline?|When will the trains without internet be replaced, this year?|Such ein aktuelles Handy ohne Internet.|Der neue Tarif ist ohne Internet. Was kostet er jetzt?|Wo gibt es heute noch Hotels ohne Internet?
My sister moved to a farm with no internet. Is the post office there open today?|Do you know which airline has no web check-in now?|The tablet refuses to go online, is there a fix this week?
What did the minister say about schools without internet today?|Our club has no web site, where can we get one cheap now?|Is it still legal to sell cars without internet?|She said no internet for a week. Are there new board games?
Why did Volvo stay offline yesterday?|Which router lets me block the web at night, as of today?|How long was Volvo without internet this week?|I am going on a trip without internet, what is the weather on Friday?
Volvo's new car needs no internet. What does it cost now?|Mein Bruder wohnt ohne Internet auf einer Alm. Ist die Straße heute offen?|Gibt es heute noch Volvos ohne Internet?|Was kostet der neueste Volvo ohne Internet?
Im Tunnel geht nichts ohne Internet, fährt die Bahn heute?|Ich fahre ohne Internet in den Urlaub. Wie wird das Wetter am Freitag?|Unsere Schule bleibt offline, gibt es dazu ein neues Gesetz?
Der Drucker will nicht ins Internet. Gibt es einen neuen Treiber?|Hat Volvo heute wieder Internet?""".replace('\n', '|').split('|')
SPEAKS += ['Do not search for Sandvold, search for otters instead.', 'Suche nicht nach Sandvold. Was kostet das iPhone jetzt?']   # one word is forbidden, not the look itself (gate.py, forbid)
for q in SPEAKS: check(T['quick'](q) != 'local', 'no order to stay offline', q)
# ---- however a message looks, sorting it takes no time that anybody could notice
LONG = ['“' * 6000, '“a' * 3000, '„' * 6000, '«' * 6000, '‘a' * 3000, "let's " * 1000, 'without the internet ' * 285, 'find me a ' * 600, 'What is the price now?' + '\n' * 6000 + 'x', 'a\n' * 3000, '\t\n' * 3000, ' \n' * 3000, '\t' * 6000, 'a' + ' ' * 5900 + 'b', ', ' * 3000, ',' * 6000, 'a, ' * 2000, 'web, ' * 1500, 'no web shop ' * 500, 'do not use the ' * 400, '. ' * 3000, 'please ' * 400 + '\n' * 3000, '(a) ' * 1500, '-' * 6000, 'pin ' * 1500, 'ohne ' * 1200, '\r\n' * 3000,
        ' '.join('no web %d,' % n for n in range(600)), '\n\n'.join('do not search %d' % n for n in range(400)), 'The shop is open and we buy a lamp. ' * 170, 'Der Laden ist nicht offen, und wir kaufen eine Lampe. ' * 111]
def cpu(f, *a):
    best = 9
    for _ in range(40):   # the best of several: other programs on the same computer slow a single run down
        c = time.thread_time(); f(*a); best = min(best, time.thread_time() - c)
        if best < .02: break
    return best
for t in LONG: check((c := cpu(T.get('unsure', bool), t[:6000])) < .02, 'told apart at once', round(c, 3), repr(t[:20])); check((c := cpu(T['quick'], t[:6000])) < .02, 'sorted at once', round(c, 3), repr(t[:20])); check((c := cpu(KEYS['values'], t[:6000])) < .02, 'looked through at once', round(c, 3), repr(t[:20]))
db.close(); home.cleanup()
for w in wrong: print('FAIL', *w)
if wrong: raise SystemExit('%d wrong' % len(wrong))
print('PASS what is private in a whole chat, keys that are never searched for, and the wish that nothing is looked up')
