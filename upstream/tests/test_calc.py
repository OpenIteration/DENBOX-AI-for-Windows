"""Sums, conversions and the calendar: the app works them out itself and no model guesses them (calc.py, coordinator.py, outgoing.py). Made-up messages, a fixed clock, nothing leaves this computer."""
import datetime, json, os, pathlib, runpy, subprocess, sys, time
HERE = next(p for p in pathlib.Path(__file__).resolve().parents if (p / 'calc.py').exists()); os.chdir(HERE)
CALC = runpy.run_path(str(HERE / 'calc.py')); NOW = datetime.datetime(2026, 12, 31, 9, 41); wrong = []
def check(ok, *what): ok or wrong.append(what)
said = lambda q: CALC['said'](q, NOW) if 'said' in CALC else None
if 'said' not in CALC: wrong.append(('only bare sums are worked out',))

# ---- what is worked out, each with a figure that has to stand in the answer
for q, want in (('What is 1234 * 5678?', '7,006,652'), ('What is 9876 x 5432?', '53,646,432'), ('What is 4821 + 7596 + 1388 + 9047?', '22,852'), ('What is 1/3 + 1/4?', '7/12'), ('Wie viele Kilometer sind 26.2 Meilen?', '42,16'), ('What is 5 feet 11 inches in cm?', '180.3'),
                ('What is 12 miles per gallon in liters per 100 km?', '19.6'), ('calculate 0.1 + 0.2', '0.3'), ('calculate 4.35*100', '435'), ('calculate 49.95*2+4.90', '104.8'), ('compute 100-99.9', '0.1'), ('calculate 1.1*1.1', '1.21'), ('calculate 80 * 15%', '12'), ('What is 17.5% of 1,240?', '217'),
                ('Was sind 19 % von 1.250,50 Euro?', '237,60'), ('Wie viel sind 3,5 mal 2,25?', '7,875'), ('Convert 72 °F to Celsius', '22.2'), ('How many ounces are in 350 grams?', '12.3'), ('Was ist 7 * 8 - 6 / 2?', '53'), ('100 pounds in kg', '45.359'), ('Wie viel Grad Celsius sind 100 Fahrenheit?', '37,77'),
                ('How many minutes are in 3.5 hours?', '210'), ('What is the square root of 144?', '12'), ('Was ist 2 hoch 10?', '1.024'), ('What is 20% off $80?', '64'), ('calculate 10 / 0', 'zero'),
                ('What day is it today?', 'Thursday'), ('What day of the week is January 15, 2027?', 'Friday'), ('Welcher Tag ist heute?', 'Donnerstag'), ('Wie spät ist es?', '9:41'), ('What day is tomorrow?', 'Friday'), ('What year is it?', '2026')):
    got = said(q); check(got is not None and want in got, 'worked out', q, want, got)
# ---- what only looks like it, or cannot be known here, is left to the model
for q in ('What is 9/11?', 'What is 24/7?', 'What is a 4x4?', 'What is 4x4?', 'What is 1920x1080?', 'What is 555-1234?', '2026-12-31', 'What is 0170 - 1234567', 'What is 16:9?', 'Explain 4-4-2', 'how much is 5 pounds in dollars', 'How many calories are in a banana?', '350 g of flour in cups',
          'What time is it in Tokyo right now?', 'What day is the concert?', 'What is the best day?', 'What is 5 km?', 'Write a story about 12 * 7 cats', 'What happened on 9/11?', 'Is 5G in Bonn?', 'Hello', 'What is the date of Easter 2027?', 'ISBN 978-3-16-148410-0', 'Call 030 1234 5678', 'Seite 12-15', 'What is 1-800-273-8255?'):
    check(said(q) is None, 'left to the model', q, said(q))
# ---- in the app: the calculator answers before any model, and nobody is asked for a yes to a model somewhere else
OUT = runpy.run_path(str(HERE / 'outgoing.py'))
for q in ('What is 1234 * 5678?', 'Convert 72 °F to Celsius', 'What day is it today?', 'calculate 6*7'): check(OUT['here'](q), 'no model is needed', q)
for q in ('What is 9/11?', 'Write a poem', 'What is love?'): check(not OUT['here'](q), 'a model answers', q)
# ---- however long a message is, this takes no time
for t in ('1+' * 3000, '1 ' * 3000, '(' * 6000, '1,000.' * 1000, 'what is ' * 750, '12 miles ' * 660, '9' * 6000, '2**' * 2000, '9**9**9**9', '(9**9)**(9**9)', ' ' * 6000, 'how many days ' * 420):
    best = 9
    for _ in range(20):
        c = time.thread_time(); CALC.get('said', CALC['calculate'] if 'calculate' in CALC else str)(t); best = min(best, time.thread_time() - c)
        if best < .05: break
    check(best < .05, 'quick', t[:12], round(best, 3))

# the calculator itself (answer), for “calculate …”
C, says = CALC, CALC['answer']
for s, want in (('0.1+0.2', '0.3'), ('4.35*100', '435'), ('49.95*2+4.90', '104.80'), ('100-99.9', '0.1'), ('1.1*1.1', '1.21'), ('200+10%', '220'), ('200-10%', '180'), ('(100+100)+10%', '220'), ('9.99+10%', '10.989'), ('50%', '0.5'), ('20%*80', '16'), ('10%3', '1'), ('7/2', '3.5'),
                ('1/3', '0.333333333333'), ('2**10', '1024'), ('2**0.5', '1.41421356237'), ('1.50*3', '4.50'), ('2.675*2', '5.35'), ('0.07*3', '0.21'), ('19.99*3', '59.97'), ('1000000*1000000', '1000000000000'), ('-3**2', '-9'), ('10//3', '3'), (' 1 + 1 ', '2'), ('3.0', '3')): assert says(s) == want, (s, says(s), want)
for s in ('10/0', '1/(2-2)', '5%0', '0**-1'): assert says(s) == 'Nothing can be divided by zero.', (s, says(s))
for s in ('9**50*9**50*9', '2**51', '10**80*10**20'): assert 'beyond' in says(s), s
for s in ('(1+2', '5 5', '1+', '007', '200+10%-5', '5+5+10%*2+', '1..2', '', '()'): assert says(s) is None, (s, says(s))
for s, want in (('0.1+0.2', 0.3), ('4/2', 2), ('1/4', 0.25)): assert C['calc'](s) == want and repr(C['calc'](s)) == repr(want), s
for s in ('__import__("os")', 'a+1', '[1]', '"a"*9'):
    try: C['calc'](s); raise SystemExit('read ' + s)
    except (ValueError, SyntaxError): pass
for w in wrong: print('FAIL', *w)
if wrong: raise SystemExit('%d wrong' % len(wrong))
print('PASS sums, conversions and the calendar are worked out, and what only looks like a sum is not')
