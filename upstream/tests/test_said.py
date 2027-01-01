"""An answer that goes round in circles ends by itself, words are not taken for work, and the weather is what the service says (said.py, weather.py).    build/runtime/bin/python3 -I tests/test_said.py"""
import datetime, pathlib, re, runpy, time, types
HERE = next(p for p in pathlib.Path(__file__).resolve().parents if (p / 'said.py').exists()); S, W = (types.SimpleNamespace(**runpy.run_path(str(HERE / n))) for n in ('said.py', 'weather.py'))
begin = 'I am making a weather page for you.\nHere is what I will do:\n- Fetch the weather\n\nHere is the code, paste it in and open it, with a live update'
round_ = ' — and a real-time display — and a real-time update'


def ends(text, step=60):
    """As it arrives: how much was written when it was ended, or None."""
    return next((n for n in range(step, len(text) + step, step) if S.loop(text[:n]) is not None), None)


n = ends(begin + round_ * 200); assert n and n < len(begin) + 520, n
wavy = begin + ''.join(round_ if k % 6 else round_.replace(' — ', '— ') for k in range(80)); n = ends(wavy); assert n and n < len(begin) + 520, n   # the spaces differ now and then
prose = ' '.join('Station %d lies %d metres above the sea and has %d rooms, %s.' % (k, k * 37 % 911, k * 13 % 57, ('a garden', 'no lift', 'two doors', 'a view of the lake', 'old stairs')[k * 7 % 5]) for k in range(150))
text = begin + round_ * 9; head = S.ended(text, S.loop(text)); assert head.startswith('I am making a weather page') and head.count('real-time display') <= 1 and len(head) < len(begin) + 80, head
assert S.short(begin + round_ * 200 + ' — *and') == S.ROUND and S.short(prose + '\n' + round_ * 90).startswith(prose[:3000]) and len(S.short(prose + '\n' + round_ * 90)) < len(prose) + 200 and S.short('Hello.' + S.AGAIN) == 'Hello.' == S.short('Hello.' + S.MADE)
assert ends('Yes. ' * 400) and ends('no ' * 900) and ends('All work and no play makes Jack a dull boy.\n' * 60)
print('ok   an answer that repeats itself ends after a few rounds, also when the spaces differ')
table = '| Name | Value |\n|---|---|\n' + '\n'.join('| row %d | %d |' % (k, k * k) for k in range(200))
board = '```html\n<table>' + '<tr>' + '<td></td>' * 64 + '</tr></table>\n```'; rule = 'Title\n' + '-' * 200 + '\nText'; poem = '\n\n'.join('Verse %s of the sea\n%s\nAnd the bells ring out, and the bells ring in, and the bells ring over the sea.' % (a, b) for a, b in (('one', 'Ships go by'), ('two', 'Gulls cry'), ('three', 'Fog falls'), ('four', 'Lamps burn')))
for t in (prose, table, board, rule, poem, 'x = [' + ', '.join(str(k) for k in range(900)) + ']', '```css\n' + '.a{color:red;margin:0}\n' * 25 + '```'): assert ends(t) is None and S.short(t) == t, t[:80]
assert ends('```\n' + 'a = a + 1;\n' * 900) and S.WANTED.search('Write “I will not talk in class” 100 times') and S.WANTED.search('repeat after me') and not S.WANTED.search('real one')
big = prose * 1; began = time.monotonic(); [S.loop(big) for _ in range(50)]; assert (time.monotonic() - began) / 50 < .02
print('ok   long lists, tables, code, verses and wished repetition go on')
for t in ('I’ve just created a real-time weather app for San Mateo — right here — in your Denbox panel.', "I have saved the file to your desktop.", 'Done! I sent it to your boss.', "I've added it to your calendar"): assert S.honest(t) == S.MADE, t
for t in ('It’s live — right now — in your panel.', 'It’s in your panel — just open it.', 'I’m building it now — a live weather app — in your Denbox panel.', 'Yes — I made it. It’s ready.', 'It’s running in your Denbox panel now.'): assert S.honest(t) == S.MADE, t
for t in ('I created the file report.docx for you and saved it.', 'Done! I have created budget-2027.xlsx.', 'Your PDF is ready to download.'): assert S.honest(t) == S.MADE and not S.honest(t, files=True), t
for t in ('I created index.html:\n```html\n<p>Hi</p>\n```', 'You can save it as report.docx.', 'If I made report.pdf, it would be there.', 'Is the file ready to download?'): assert not S.honest(t), t
for t in ('It is in the panel beside the chat.', 'It’s live in your panel.'): assert not S.honest(t, files=True), t
for t in ('A page that is made appears in the panel.', 'It can run in the panel once it is made.', 'Would you like it in the panel?', 'The oil light is live in your car.', 'If I made it, it would be in the panel.'): assert not S.honest(t), t
O = types.SimpleNamespace(**runpy.run_path(str(HERE / 'outgoing.py'))); past = [('go', 'I’ve just made it. It’s live in your Denbox panel.', '[]'), ('real one', begin + round_ * 200, '[]')]
for more in (O.MORE, None): h = [m['content'] for m in O.history(past, more)]; assert h[1] == S.NOTHING and h[3] == S.ROUND and O.history([('go', past[0][1], '["a.html"]')], more)[1]['content'].endswith('Files: ["a.html"]'), h
for t in ('I can’t open files here.', 'If I made a page, it would appear in the panel.', 'I made a mistake in the second step.', 'You put it in your folder yourself.', 'I built the sentence in this order on purpose.', '```\n# I saved this in your folder\n```', 'I would put the lamp on the desktop.', 'Shall I make a page?'): assert not S.honest(t), t
print('ok   words that claim a file or a message get a line that says what is true')

now = datetime.datetime(2026, 12, 30, 21, 45)   # a Wednesday
for t, p, d in (('how is the weather in san mateo', 'san mateo', []), ('San Mateo weather', 'San Mateo', []), ("what's the weather like in San Mateo, CA right now?", 'San Mateo, CA', []), ('weather', '', []), ('Will it rain tomorrow in Berlin?', 'Berlin', [1]), ('is it raining', '', []), ('Do I need an umbrella in Paris today', 'Paris', []), ('weather san mateo', 'san mateo', []),
                ('wie ist das Wetter in München heute?', 'München', []), ('forecast for next week in New York City please', 'New York City', list(range(5, 12))), ("what's the forecast for London this weekend", 'London', [3, 4]), ('check the weather for me in san mateo california', 'san mateo california', []), ('Can you tell me the weather for Friday in St. Louis, Missouri?', 'St. Louis, Missouri', [2]),
                ('how is the weather today', '', []), ('how is the weather in my area', '', []), ('is it cold outside', '', [])): assert W.about(t) and (W.place(t), W.days(t, now)) == (p, d), (t, W.place(t), W.days(t, now))
for t in ('make a weather app', 'sales forecast for 2027', 'how does weather work', 'what is the weather like in Rome in April', 'write a poem about the weather', 'Regenschirm kaufen', 'Wo kaufe ich einen Schirm?', 'I feel under the weather'): assert not W.about(t), t
for t in ('And tomorrow?', 'what about Oakland', 'and in Oakland?', 'on Friday?'): assert W.follows(t), t
for t in ('Thanks!', 'Why?', 'And how do I bake bread for a crowd', 'make it blue'): assert not W.follows(t), t
for t in ('what is the weather usually like in Rome in April?', 'how hot is it in Spain in summer'): assert W.climate(t), t
assert not W.climate('how is the weather in Rome today') and not W.climate('will it rain this April in Rome')
thursday = datetime.datetime(2026, 12, 31, 14)   # a question about days that are over never gets those to come
for t, p, d, gap in (('Did it rain in Hamburg on Monday?', 'Hamburg', [-3], ''), ('What was the weather in Berlin yesterday?', 'Berlin', [-1], ''), ('Did it rain yesterday in Hamburg?', 'Hamburg', [-1], ''), ('What was the weather like in Rome last weekend?', 'Rome', [-5, -4], ''), ('Did it rain in Hamburg on December 27?', 'Hamburg', [-4], ''), ('Did it rain in Paris three days ago?', 'Paris', [-3], ''), ('Wie war das Wetter in Köln am Montag?', 'Köln', [-3], ''),
                     ('Did it rain in London on Thursday?', 'London', [-7], ''), ('weather in Berlin yesterday and tomorrow', 'Berlin', [-1, 1], ''), ('What was the weather in Berlin last month?', 'Berlin', [], 'last month'), ('Did it rain in Paris three weeks ago?', 'Paris', [], 'three weeks ago'), ('Will it rain in Rome on January 20?', 'Rome', [], 'on january 20'), ('How is the weather in Rome on January 3?', 'Rome', [3], ''), ('Did it rain in Berlin this morning?', 'Berlin', [0], 'this morning')):
    assert W.about(t) and (W.place(t), W.days(t, thursday), W.untold(t, thursday)) == (p, d, gap), (t, W.place(t), W.days(t, thursday), W.untold(t, thursday))
for t, p, d in (('Guten Morgen, wie ist das Wetter in Köln?', 'Köln', []), ('Guten Morgen! Wie ist das Wetter in Köln?', 'Köln', []), ('Morgen, wie wird das Wetter in Essen?', 'Essen', []), ('Regnet es heute Morgen in Köln?', 'Köln', []), ('Wie wird das Wetter morgen früh in Essen?', 'Essen', [1]), ('Wie wird das Wetter morgen in Wien?', 'Wien', [1]), ('Weather in Berlin the day after tomorrow', 'Berlin', [2]),
                ('weather in Berlin today and tomorrow', 'Berlin', [0, 1]), ('Will it rain in Paris on Saturday or Sunday?', 'Paris', [2, 3]), ('What will the weather be like in Tokyo on January 3?', 'Tokyo', [3]), ('Give me the weather for Berlin for the next 3 days', 'Berlin', [0, 1, 2, 3]), ('Wetter in Berlin am Montag', 'Berlin', [4]), ('Wetter in Bonn am Freitag', 'Bonn', [1]), ('weather in Vienna for tomorrow morning', 'Vienna', [1]),
                ('Wie wird das Wetter am Montag in Berlin?', 'Berlin', [4]), ('Wetter nächste Woche in Stuttgart', 'Stuttgart', list(range(4, 11))), ('Wie warm wird es übermorgen in Kairo?', 'Kairo', [2]), ('Weather in Berlin in two weeks', 'Berlin', [14]), ('weather in Lisbon in 5 days', 'Lisbon', [5]), ('Wird es am Sonntag in München schneien?', 'München', [3]), ('Hat es gestern in Kiel geregnet?', 'Kiel', [-1]), ('Weather in Mumbai next Monday', 'Mumbai', [4]),
                ('weather in Paris in fahrenheit', 'Paris', []), ('Is it hot in Phoenix right now? in celsius please', 'Phoenix', []), ('Wetter in Tokio in drei Tagen', 'Tokio', [3]), ('Wetter Graz Wochenende', 'Graz', [2, 3]), ('Brauche ich am Samstag in Trier einen Schirm?', 'Trier', [2])):
    assert W.about(t) and (W.place(t), W.days(t, thursday)) == (p, d), (t, W.about(t), W.place(t), W.days(t, thursday))
for t in ('und morgen?', 'und in Bremen?', 'und am Samstag?', 'and in celsius?', 'und in Fahrenheit?'): assert W.follows(t), t
assert (W.unit('and in celsius?'), W.unit('Wetter in Berlin in Fahrenheit'), W.unit('in °C please'), W.unit('weather in Berlin')) == ('°C', '°F', '°C', '')
print('ok   which place and which days are meant, in the words of the message')


def spot(name, land, code, state, zone, people): return dict(name=name, country=land, country_code=code, admin1=state, timezone=zone, population=people, latitude=1.23456, longitude=2.34567)
SPOTS = [spot('San Mateo', 'Philippines', 'PH', 'Calabarzon', 'Asia/Manila', 134327), spot('San Mateo', 'United States', 'US', 'California', 'America/Los_Angeles', 103536), spot('Paris', 'United States', 'US', 'Texas', 'America/Chicago', 24171), spot('Paris', 'France', 'FR', 'Île-de-France', 'Europe/Paris', 2138551)]
SKY = dict(current=dict(time='2026-12-30T21:45', temperature_2m=50.2, apparent_temperature=45.4, relative_humidity_2m=77, weather_code=3, wind_speed_10m=7.3, wind_gusts_10m=24.8),
           daily=dict(time=[str(datetime.date(2026, 12, 30) + datetime.timedelta(k)) for k in range(9)], weather_code=[53, 63, 51, 0, 1, 2, 3, 45, 95], temperature_2m_max=[58.1, 55.6, 53, 50, 51, 52, 53, 54, 55], temperature_2m_min=[49.2, 47.4, 43.9, -.4, 41, 42, 43, 44, 45], precipitation_probability_max=[90, 94, 58, None, 1, 2, 3, 4, 5]))


class Service:
    def __init__(self, sky=SKY, fail=None): self.asked, self.sky, self.fail = [], sky, fail
    def __call__(self, url):
        import urllib.parse
        self.asked.append(url); q = dict(urllib.parse.parse_qsl(url.split('?')[1]))
        if self.fail: raise self.fail
        return dict(results=[s for s in SPOTS if s['name'].casefold() == q['name'].casefold()]) if 'name' in q else self.sky


def asked(words, home=('US', 'America/Los_Angeles'), which=(), **k):
    g = Service(**k); s = W.Sky(g, lambda: home, lambda: 5.); s.search(words); return ' '.join(W.said(s.last, list(which))), s.last, g


# a look on the web is told only where one took place: what a model writes about one is taken out by the program
SOUGHT = """Ich habe nach aktuellen Informationen zur Fähre in Seaford gesucht – und hier ist was: Die Fähre fährt.|I searched for the latest news and found that the ferry is running.|I've looked it up: the shop closes at 8.
I just checked online and the price is $40.|According to my search, the mayor is Ann Lee.|Based on a quick web search, the score is 2:1.|My search shows that the bridge is closed.|Laut meiner Recherche ist die Brücke gesperrt.
Ich habe kurz im Internet nachgesehen: Der Laden hat offen.|Ich habe das gegoogelt, es kostet 40 Euro.|After searching the web, I found three shops.|Let me look that up. The answer is 42.
Here are the search results for the ferry: it runs.|Ich habe online gefunden, dass die Fähre fährt.|I looked up the current rate, which is 1.08.|I have checked their website and it is open.|The search results show that he won.
Meine Suche ergab, dass er gewonnen hat.|I googled it and it is true.|Basierend auf meiner Websuche kostet es 30 €.|I'm searching the web now… The shop is open.|Ich schaue online nach. Der Laden hat bis 20 Uhr offen.""".replace('\n', '|').split('|')
SPOKEN = """You can search the web for the opening hours.|I cannot search the web.|I have not looked it up, so check their site.|Ich habe nichts gesucht.|Ich kann nicht im Internet nachsehen.|To search a list, use binary search.
I looked at your text and found two mistakes.|Look it up in a dictionary if you are unsure.|Ich habe in Ihrem Text nach Fehlern gesucht.|Police searched the house on Monday.|He looked up at the sky and smiled.
Google was founded in 1998.|I searched my memory, but the name does not come back.|If I had searched, I would have told you.|You could say: “I looked it up online.”|The search for the missing boat goes on.
A search engine ranks pages.|Suchen Sie auf der Webseite der Stadt.|I would check their website for today's hours.|Research shows that sleep helps memory.|Studies found that tea helps.
I looked through your list and the third item is missing.|The function searches the array.|Ich habe Ihre Liste durchgesehen.|Das Ergebnis der Suche nach Atlantis ist bekannt.""".replace('\n', '|').split('|')
if hasattr(S, 'unsought'):
    for t in SOUGHT: assert S.sought(t) and not S.SOUGHT.search(S.OWN.sub('', S.unsought(t))) and re.search('looked up for this answer|did not look anything up|nichts nachgesehen', S.unsought(t)), (t, S.unsought(t))
    for t in SPOKEN: assert not S.sought(t) and S.unsought(t) == t, t
assert S.unsought('I searched the web. The ferry runs every hour.') == 'The ferry runs every hour.' + S.UNSOUGHT[0] and S.unsought('Ich habe im Internet gesucht. Die Fähre ist in Betrieb.') == 'Die Fähre ist in Betrieb.' + S.UNSOUGHT[1]
assert S.unsought('I searched the text for “fee” and found two.', files=True).startswith('I searched') and not S.sought('I looked it up in the hall and wept.', 'Write a story about a clerk') and S.OWN.sub('', S.unsought('I googled it. It is true.')).strip() == 'It is true.'
c = time.thread_time(); S.unsought('I looked ' * 700); S.unsought('ich habe ' * 700); S.unsought('a ' * 3000 + '. ' * 2000); assert time.thread_time() - c < .5
print('ok   only a real look on the web is told as one')
t, last, g = asked('san mateo'); assert t.startswith('**San Mateo, California, United States**: **50 °F** and overcast at 9:45 pm there. It feels like 45 °F. Wind 7 mph, gusts up to 25 mph, humidity 77%.') and 'Tomorrow: rain, 47 to 56 °F, 94% chance' in t and 'Friday: light drizzle' in t and last['other'] == 'San Mateo, Calabarzon, Philippines', (t, last)
assert len(g.asked) == 2 and 'California' not in ''.join(g.asked) and 'Los_Angeles' not in ''.join(g.asked) and all(a.startswith('https://') and '.open-meteo.com/v1/' in a for a in g.asked), g.asked   # the region of this Mac chooses, and is not sent
assert 'Philippines' in asked('San Mateo', ('PH', 'Asia/Manila'))[0] and '°C' in asked('San Mateo', ('PH', 'Asia/Manila'))[0] and 'France' in asked('Paris')[0] and 'Texas' in asked('Paris, TX')[0] and 'Texas' in asked('Paris Texas')[0] and 'California' in asked('San Mateo, USA', ('PH', 'Asia/Manila'))[0]
assert asked('San Mateo', which=[1])[0] == '**San Mateo, California, United States**, tomorrow: rain, 47 to 56 °F, 94% chance of rain or snow.' and asked('San Mateo', which=[3])[0].endswith('Saturday: clear, 0 to 50 °F.')
was = dict(SKY, daily={k: ([str(datetime.date(2026, 12, 30) - datetime.timedelta(2 - n)) for n in range(2)] if k == 'time' else [61, 61] if k == 'weather_code' else [50, 51]) + v for k, v in SKY['daily'].items()} | dict(precipitation_sum=[.43, 0] + [0] * 9))
g = Service(sky=was); s = W.Sky(g, lambda: ('US', ''), lambda: 5.); s.back = 14; s.search('San Mateo'); t = ' '.join(W.said(s.last, [-2, -1, 1])); assert 'past_days=14' in g.asked[1] and 'Monday, December 28: light rain, 50 to 50 °F, 0.43 in of rain or snow.' in t and 'Yesterday: dry or nearly dry' in t and 'Tomorrow: rain' in t and 'chance' not in t.split('Tomorrow')[0], (t, g.asked)
assert 'past_days' not in asked('San Mateo')[2].asked[1]   # and only then
for bad in ('Atlantis', 'Paris, Ohio'):
    try: asked(bad); raise SystemExit('a place was made up: ' + bad)
    except W.Lost as e: assert bad in str(e)
for bad in ({}, dict(SKY, current=dict(SKY['current'], temperature_2m=None)), dict(SKY, daily={}), dict(SKY, current=dict(SKY['current'], temperature_2m=True)), dict(SKY, current=dict(SKY['current'], temperature_2m=float('nan')))):
    try: asked('San Mateo', sky=bad); raise SystemExit('figures were made up')
    except ValueError: pass
NAMES = {'Wien': [('Wien', 'Wisconsin', 'US', None, 'Wien'), ('Vienna', 'State of Vienna', 'AT', 1691468, 'Wien')], 'Rom': [('Romania', None, 'RO', 19020271, 'Rumänien'), ('Rome', 'Lazio', 'IT', 2318895, 'Rom'), ('Rom', 'New Aquitaine', 'FR', 818, 'Rom')], 'Köln': [('Cologne', 'North Rhine-Westphalia', 'DE', 1024621, 'Köln')], 'Koeln': [('Koelnoah', 'East Nusa Tenggara', 'ID', None, 'Koelnoah')],
         'Genf': [('Genfeld', 'North Rhine-Westphalia', 'DE', None, 'Genfeld')], 'LA': [('La', 'Kampong Speu Province', 'KH', None, 'La')], 'Los Angeles': [('Los Angeles', 'California', 'US', 3820914, 'Los Angeles')], 'San Francisco': [('San Francisco', 'California', 'US', 827526, 'San Francisco')], 'Frankfurt': [('Frankfurt', 'Bavaria', 'DE', None, 'Frankfurt'), ('Frankfurt am Main', 'Hesse', 'DE', 650000, 'Frankfurt am Main')], 'Germany': [('Germany', None, 'DE', 83491249, 'Deutschland')]}


class Tongues(Service):   # the service finds a town by its German name in English too, and then calls it by the English one, if it finds it at all
    def __call__(self, url):
        import urllib.parse
        q = dict(urllib.parse.parse_qsl(url.split('?')[1])); self.asked.append(url)
        if 'name' not in q: return self.sky
        return dict(results=[dict(id=n, name=de if q['language'] == 'de' else en, country=land, country_code=land, admin1=state, timezone='', population=people, latitude=n, longitude=1., feature_code='PPL' if state else 'PCLI') for n, (en, state, land, people, de) in enumerate(NAMES.get(q['name'], []), 1) if (q['language'], en) != ('en', 'Vienna')])


def found(words, de=False, unit=''):
    g = Tongues(); s = W.Sky(g, lambda: ('US', ''), lambda: 5.); s.de, s.unit = de, unit; s.search(words); return ' '.join(W.said(s.last, [])), s
for de in (True, False):
    for words, land in (('Wien', 'AT'), ('Rom', 'IT'), ('Köln', 'DE'), ('Koeln', 'DE'), ('LA', 'California'), ('LA, California', 'California'), ('SF', 'California'), ('Frankfurt', 'DE')): t, s = found(words, de); assert land in t.split('**')[1] and 'Wisconsin' not in t and 'Bavaria' not in t, (words, de, t)
    for words in ('Genf', 'Germany'):   # only something that begins like it, and a whole country: asked about, and no figures
        try: t, s = found(words, de); raise SystemExit('told for another place: ' + t)
        except W.Unsure as e: assert e.places == (['Genfeld, North Rhine-Westphalia, DE'] if words == 'Genf' else []), (words, e.places)
t, s = found('Köln', True); assert '10 °C' not in t and 'bedeckt um 21:45 Uhr Ortszeit' in t and 'Morgen: Regen, 47 bis 56 °F, Regen oder Schnee zu 94 %.' in t, t
assert 'temperature_unit=celsius' in found('Köln', True, '°C')[1].get.asked[-1] and 'temperature_unit=fahrenheit' in found('Köln', True, '°F')[1].get.asked[-1]
print('ok   a place by its name in German or English, and none that is only called something like it')
print('ok   the weather: the right one of several places, units of the region, only figures that came back')
print('PASS answers without circles, true words about work, and the weather')
