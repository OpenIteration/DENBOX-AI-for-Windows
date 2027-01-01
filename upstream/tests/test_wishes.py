"""What a wish says in other words than the lists know: Hindi, Hinglish, Nepali, Spanish, French, Italian, Portuguese, misspelt, slang (deal.understood, deal.checked, wishes.py), and how buying.py shows it and lets it be changed.
A made-up model fills in the form; no web and no real model. What a real one reads is measured elsewhere.
    build/runtime/bin/python3 -I tests/test_wishes.py"""
import copy, datetime, json, pathlib, random, re, sys, types
src = pathlib.Path(__file__).with_name('test_wishwords.py').read_text(encoding='utf-8'); exec(compile(src[:src.index("t, st, text = chat(Q); same('the first answer'")], 'test_wishwords.py', 'exec'))   # its stand-ins: Turn, Order, same()
W_ = D['W']
FULL = lambda **v: dict(dict(thing='', name='', most='', currency='', day='', count='', colour='', condition=''), **v)

# ---- each line: the message | an earlier one | the thing as the model copies it | its English name | the thing that is looked for, if it is another word | the most | pieces | colour | condition | in how many days | the words for the day
for l in """my kettle died, get me a new one |  | kettle | kettle |  |  |  |  | new |  | 
headphones under fifty bucks |  | headphones | headphones |  | USD 5000 |  |  |  |  | 
kettle pls, not more than 30 quid |  | kettle | kettle |  | GBP 3000 |  |  |  |  | 
yo find me sum cheap earbuds, 25 dollars tops |  | earbuds | earbuds |  | USD 2500 |  |  |  |  | 
our toaster gave up this morning. can you hunt down a red one for 40€ max |  | toaster | toaster |  | EUR 4000 |  | red |  |  | 
i ned a wireles mouse by friday, budget 20 euros |  | wireles mouse | wireless mouse | wireless mouse | EUR 2000 |  |  |  | 4 | 
two black umbrellas, no more than £15 |  | umbrellas | umbrellas |  | GBP 1500 | 2 | black |  |  | 
looking to replace my broken desk lamp, second hand is fine, up to $30 |  | desk lamp | desk lamp |  | USD 3000 |  |  | any |  | 
get one of those for me, a blue one | my suitcase lost a wheel, what do new ones cost? | suitcase | suitcase |  |  |  | blue |  |  | 
a rice cooker for under 1.5k rupees |  | rice cooker | rice cooker |  | INR 150000 |  |  |  |  | 
brauch neue Kopfhörer, max 50€ |  | Kopfhörer | headphones |  | EUR 5000 |  |  | new |  | 
mein wasserkocher ist hin, besorg mir einen neuen für höchstens dreißig euro |  | wasserkocher | kettle |  | EUR 3000 |  |  | new |  | 
ne schwarze Maus bis 20 €, muss morgen da sein |  | Maus | mouse |  | EUR 2000 |  | black |  | 1 | 
Suche Monitor, darf 1.299,00 € kosten |  | Monitor | monitor |  | EUR 129900 |  |  |  |  | 
zwei Schreibtischlampen, zusammen nicht über 60 Euro |  | Schreibtischlampen | desk lamps |  | EUR 6000 | 2 |  |  |  | 
hol mir mal nen rucksack, gebraucht geht auch, so bis 35 euro |  | rucksack | backpack |  | EUR 3500 |  |  | any |  | 
मुझे 2000 रुपये से कम में हेडफोन चाहिए |  | हेडफोन | headphones | headphones | INR 200000 |  |  |  |  | 
मेरी केतली खराब हो गई, नई दिला दो |  | केतली | kettle | kettle |  |  |  | new |  | 
काला बैग चाहिए, ₹1,500 तक |  | बैग | bag | bag | INR 150000 |  | black |  |  | 
दो तकिये मंगवा दो, ८०० रुपये के अंदर |  | तकिये | pillows | pillows | INR 80000 | 2 |  |  |  | 
कल तक एक चार्जर चाहिए, पाँच सौ रुपये से ज़्यादा नहीं |  | चार्जर | charger | charger | INR 50000 |  |  |  | 1 | 
mujhe 2 hazaar ke andar headphones chahiye |  | headphones | headphones |  | INR 200000 |  |  |  |  | 
bhai ek achha sa pankha dila do 1500 rupaye tak |  | pankha | fan | fan | INR 150000 |  |  |  |  | 
mera charger kharab ho gaya, naya mangwa do under 500 rs |  | charger | charger |  | INR 50000 |  |  | new |  | 
kale joote chahiye, teen hazar se zyada nahi |  | joote | shoes | shoes | INR 300000 |  | black |  |  | 
kal tak do lal chadar chahiye yaar |  | chadar | bed sheets | bed sheets |  | 2 | red |  | 1 | 
मलाई हेडफोन चाहियो, रु ३००० भन्दा कम |  | हेडफोन | headphones | headphones | NPR 300000 |  |  |  |  | 
malai naya jhola chahiyo, 2 hajar samma |  | jhola | bag | bag | NPR 200000 |  |  | new |  | 
मेरो केटल बिग्रियो, नयाँ किनिदेऊ न |  | केटल | kettle | kettle |  |  |  | new |  | 
euta kalo chhata khojideu, panch saya bhitra |  | chhata | umbrella | umbrella | NPR 50000 |  | black |  |  | 
भोलि सम्म दुईटा तकिया चाहियो |  | तकिया | pillows | pillows |  | 2 |  |  | 1 | 
necesito unos auriculares por menos de 50€ |  | auriculares | headphones |  | EUR 5000 |  |  |  |  | 
se me rompió la tetera, búscame una nueva |  | tetera | kettle |  |  |  |  | new |  | 
quiero dos lámparas negras, cuarenta euros como mucho |  | lámparas | lamps |  | EUR 4000 | 2 | black |  |  | 
un ratón inalámbrico hasta 1.299,50 pesos mexicanos |  | ratón inalámbrico | wireless mouse |  | MXN 129950 |  |  |  |  | 
me hace falta una mochila azul para el viernes, máximo 35 € |  | mochila | backpack |  | EUR 3500 |  | blue |  | 4 | 
una tostadora, vale de segunda mano, no más de treinta y cinco euros |  | tostadora | toaster |  | EUR 3500 |  |  | any |  | 
il me faut un casque à moins de 50 € |  | casque | headphones |  | EUR 5000 |  |  |  |  | 
ma bouilloire est morte, trouve-m'en une neuve |  | bouilloire | kettle |  |  |  |  | new |  | 
je cherche deux coussins rouges, trente euros maximum |  | coussins | cushions |  | EUR 3000 | 2 | red |  |  | 
une souris sans fil pour demain, 25€ grand max |  | souris sans fil | wireless mouse |  | EUR 2500 |  |  |  | 1 | 
un sac à dos noir, occasion ok, pas plus de quatre-vingts euros |  | sac à dos | backpack |  | EUR 8000 |  | black | any |  | 
hey my hairdryer burnt out, need a replacement, 35 bucks is my limit |  | hairdryer | hair dryer |  | USD 3500 |  |  |  |  | 
three white mugs, nothing over twelve pounds |  | mugs | mugs |  | GBP 1200 | 3 | white |  |  | 
can u get me a yoga mat thats less then 20$ |  | yoga mat | yoga mat |  | USD 2000 |  |  |  |  | 
i could really use a bigger monitor. 250 to 300 euros is ok |  | monitor | monitor |  | EUR 30000 |  |  |  |  | 
ok then find that one for me but in green | what is a good garden hose? | garden hose | garden hose |  |  |  | green |  |  | 
wanna replace my old vacuum, refurbished would be fine too, cap it at 120 quid |  | vacuum | vacuum cleaner |  | GBP 12000 |  |  | any |  | 
a drill, one hundred and twenty euros at most |  | drill | drill |  | EUR 12000 |  |  |  |  | 
gibts irgendwo nen günstigen Toaster für unter fünfundzwanzig Euro? |  | Toaster | toaster |  | EUR 2500 |  |  |  |  | 
drei rote Kissen, je höchstens 15 Euro |  | Kissen | pillows |  | EUR 4500 | 3 | red |  |  | 
Der Drucker streikt endgültig. Ein anderer muss her, spätestens Donnerstag, 90 Euro Maximum |  | Drucker | printer |  | EUR 9000 |  |  |  | 3 | 
मेरा टोस्टर जल गया, 1500 के अंदर दूसरा दिला दो |  | टोस्टर | toaster | toaster | INR 150000 |  |  |  |  | 
तीन लाल तौलिये चाहिए परसों तक |  | तौलिये | towels | towels |  | 3 | red |  | 2 | 
एक अच्छी सी घड़ी ढूंढो, बजट ढाई हजार रुपये |  | घड़ी | watch | watch | INR 250000 |  |  |  |  | 
पुराना लैपटॉप भी चलेगा, बीस हजार तक |  | लैपटॉप | laptop | laptop | INR 2000000 |  |  | any |  | 
yaar ek mixer grinder dhundo na, dhai hazaar se neeche |  | mixer grinder | mixer grinder |  | INR 250000 |  |  |  |  | 
mere earphones kho gaye, 800 ke andar kuch acha dikhao |  | earphones | earphones |  | INR 80000 |  |  |  |  | 
safed rang ki chaadar leni hai, Rs. 1,200 max |  | chaadar | bed sheet | bed sheet | INR 120000 |  | white |  |  | 
do steel ki botal order karni hai friday tak |  | steel ki botal | steel bottle | steel bottle |  | 2 |  |  | 4 | 
purani cycle bhi chalegi, 4k tak ki |  | cycle | bicycle | bicycle | INR 400000 |  |  | any |  | 
मलाई एउटा रातो छाता किन्नु छ, सात सय रुपैयाँ सम्म |  | छाता | umbrella | umbrella | NPR 70000 |  | red |  |  | 
mero phone ko charger haraayo, 1 hajar bhitra naya chahiyo |  | charger | phone charger |  | NPR 100000 |  |  | new |  | 
तीनवटा कप चाहियो पर्सि सम्म |  | कप | cups | cups |  | 3 |  |  | 2 | 
hajur malai seto jutta dekhaunus na, pandhra saya bhanda mathi hoina |  | jutta | shoes | shoes | NPR 150000 |  | white |  |  | 
mi aspiradora ya no aspira, quiero otra por debajo de los 120 euros |  | aspiradora | vacuum cleaner |  | EUR 12000 |  |  |  |  | 
tres camisetas blancas para mañana |  | camisetas | t-shirts |  |  | 3 | white |  | 1 | 
ando buscando un reloj, mi presupuesto es de 80 dólares |  | reloj | watch |  | USD 8000 |  |  |  |  | 
me vale una bici usada, tope 150€ |  | bici | bicycle |  | EUR 15000 |  |  | any |  | 
ne trouverais-tu pas une lampe bleue à 20€ maxi ? |  | lampe | lamp |  | EUR 2000 |  | blue |  |  | 
mon sèche-cheveux a rendu l'âme, il m'en faut un avant jeudi |  | sèche-cheveux | hair dryer |  |  |  |  |  | 2 | 
quatre chaises vertes, budget 200 euros |  | chaises | chairs |  | EUR 20000 | 4 | green |  |  | 
j'aimerais un vélo d'occasion, 150 euros grand maximum |  | vélo | bicycle |  | EUR 15000 |  |  | any |  | 
mi serve un bollitore nuovo, massimo 30 euro |  | bollitore | kettle |  | EUR 3000 |  |  | new |  | 
preciso de uma mochila preta até 40 euros |  | mochila | backpack |  | EUR 4000 |  | black |  |  | 
Bosch Akkuschrauber 12V, 1.099,50 € wären mein Limit |  | Bosch Akkuschrauber 12V | Bosch cordless screwdriver |  | EUR 109950 |  |  |  |  | 
gimme a sony wh-1000xm5 in silver under two fifty dollars |  | sony wh-1000xm5 | headphones |  | USD 25000 |  | silver |  |  | 
कॉफी मशीन चाहिए, ₹12,500 से ज्यादा नहीं |  | कॉफी मशीन | coffee machine | coffee machine | INR 1250000 |  |  |  |  | 
the zipper on my sleeping bag is bust, time for another, not a penny over 60 dollars |  | sleeping bag | sleeping bag |  | USD 6000 |  |  |  |  | 
scouting for a purple duvet, 1,150.50 USD is the ceiling |  | duvet | duvet |  | USD 115050 |  | purple |  |  | 
four pairs of black socks for less than £9 |  | socks | socks |  | GBP 900 | 4 | black |  |  | 
same thing but brand new and in yellow please | any used raincoats around here? | raincoats | raincoats |  |  |  | yellow | new |  | 
Ich hätte gern einen Mixer, zwischen 30 und 45 Euro |  | Mixer | blender |  | EUR 4500 |  |  |  |  | 
Fahrradschloss gesucht, mehr als vierzig Euro geb ich nicht aus |  | Fahrradschloss | bike lock |  | EUR 4000 |  |  |  |  | 
sechs weiße teller, muss bis samstag hier sein, hundertzwanzig euro limit |  | teller | plates |  | EUR 12000 | 6 | white |  | 5 | bis samstag
मुझे एक नीली कमीज़ दिलाओ, सात सौ से कम |  | कमीज़ | shirt | shirt | INR 70000 |  | blue |  |  | 
पंखा खराब है भाई, नया चाहिए, बजट 1800 |  | पंखा | fan | fan | INR 180000 |  |  | new |  | 
चार कुर्सियाँ, 5 हज़ार से ऊपर नहीं |  | कुर्सियाँ | chairs | chairs | INR 500000 | 4 |  |  |  | 
bhaiya ek geyser dekho na, saat hazaar se upar nahi jana |  | geyser | water heater | water heater | INR 700000 |  |  |  |  | 
mummy ke liye hari saree chahiye 3000 tak ki, sunday se pehle |  | saree | saree |  | INR 300000 |  | green |  | 5 | sunday se pehle
teen notebook aur kuch nahi, sau rupay ke andar |  | notebook | notebook |  | INR 10000 | 3 |  |  |  | 
jhadu toot gaya, naya wala lana hai |  | jhadu | broom | broom |  |  |  | new |  | 
मलाई नीलो झोला चाहियो, १५०० भन्दा माथि होइन |  | झोला | bag | bag | NPR 150000 |  | blue |  |  | 
daju euta heater khojnu paryo, tin hajar bhitra |  | heater | heater |  | NPR 300000 |  |  |  |  | 
purano sofa bhaye ni huncha, das hajar samma |  | sofa | sofa |  | NPR 1000000 |  |  | any |  | 
चारवटा गिलास शुक्रबार सम्म चाहिएको छ |  | गिलास | glasses | glasses |  | 4 |  |  | 4 | शुक्रबार सम्म
oye, consígueme una silla gris que no pase de 75 euros |  | silla | chair |  | EUR 7500 |  | grey |  |  | 
dos almohadas nuevas, entre 20 y 30 euros |  | almohadas | pillows |  | EUR 3000 | 2 |  | new |  | 
mi cafetera murió. otra, porfa, cien euros a lo sumo, antes del jueves |  | cafetera | coffee maker |  | EUR 10000 |  |  |  | 2 | antes del jueves
mon grille-pain ne marche plus, il m'en faudrait un autre à moins de trente-cinq euros |  | grille-pain | toaster |  | EUR 3500 |  |  |  |  | 
six verres blancs d'ici samedi |  | verres | glasses |  |  | 6 | white |  | 5 | d'ici samedi
une valise noire, je ne veux pas dépasser 1 200 € |  | valise | suitcase |  | EUR 120000 |  | black |  |  | 
deux oreillers neufs, soixante-dix euros max |  | oreillers | pillows |  | EUR 7000 | 2 |  | new |  | 
cerco due sedie rosse, non più di 80 euro |  | sedie | chairs |  | EUR 8000 | 2 | red |  |  | 
quero um relógio usado, no máximo cinquenta euros |  | relógio | watch |  | EUR 5000 |  |  | any |  | 
NEED A FAN ASAP!!! $45 LIMIT |  | FAN | fan |  | USD 4500 |  |  |  |  | 
Dyson V8 filter, original, 25 to 30 pounds |  | Dyson V8 filter | vacuum filter |  | GBP 3000 |  |  |  |  | 
I want to spend no more than 1.5k usd on a used macbook |  | macbook | macbook |  | USD 150000 |  |  | any |  | 
tent leaks. find me a two-person one, sixty quid ceiling |  | tent | tent |  | GBP 6000 |  |  |  |  | 
a pair of grey slippers, 12 euros or less |  | slippers | slippers |  | EUR 1200 |  | grey |  |  | 
chek for a usb hub under 18 pounds, need it tomorow |  | usb hub | usb hub |  | GBP 1800 |  |  |  | 1 | tomorow
something to boil water with, max $25 |  | something to boil water with | kettle | kettle | USD 2500 |  |  |  |  | 
five notebooks, a4, not above €8 altogether |  | notebooks | notebooks |  | EUR 800 | 5 |  |  |  | 
brauche dringend Winterreifen, Budget liegt bei 400 Euro |  | Winterreifen | winter tyres |  | EUR 40000 |  |  |  |  | 
such mir bidde ne lila Decke, darf auch second hand sein, 20 Tacken |  | Decke | blanket |  |  |  | purple | any |  | 
एक सफेद मेज चाहिए चार हजार रुपये तक |  | मेज | table | table | INR 400000 |  | white |  |  | 
जूते फट गए, सेकंड हैंड नहीं चाहिए, 2,500 से नीचे |  | जूते | shoes | shoes | INR 250000 |  |  | new |  | 
bhai cooker ki seeti kho gayi nayi mangwani hai |  | cooker ki seeti | cooker whistle | cooker whistle |  |  |  | new |  | 
ek hazaar mein koi kaala chashma mil jaye to le lo |  | chashma | sunglasses | sunglasses | INR 100000 |  | black |  |  | 
paanch glass chahiye somvar tak, 300 rupees se kam |  | glass | drinking glasses |  | INR 30000 | 5 |  |  | 7 | somvar tak
मलाई सेतो पर्दा चाहिएको थियो, बाह्र सय भित्र |  | पर्दा | curtain | curtain | NPR 120000 |  | white |  |  | 
quisiera un paraguas rojo que cueste menos de 18 euros |  | paraguas | umbrella |  | EUR 1800 |  | red |  |  | 
cinco platos hondos, máx 25€, para el lunes |  | platos hondos | soup plates |  | EUR 2500 | 5 |  |  | 7 | para el lunes
se nos ha roto el microondas, uno reacondicionado también vale |  | microondas | microwave |  |  |  |  | any |  | 
je voudrais une écharpe grise, vingt-deux euros tout au plus |  | écharpe | scarf |  | EUR 2200 |  | grey |  |  | 
il nous faut trois tabourets avant dimanche, 90 € de budget |  | tabourets | stools |  | EUR 9000 | 3 |  |  | 5 | avant dimanche
vorrei una lampada verde entro venerdì, meno di 40 € |  | lampada | lamp |  | EUR 4000 |  | green |  | 4 | entro venerdì""".split('\n'):
    text, before, thing, name, right, most, n, hue, state, days, day = (x.strip() for x in l.split(' | ')) if l.count(' | ') == 10 else [x.strip() for x in (l + ' ').split(' | ')]
    form = FULL(thing=thing, name=name, day=day); before = [before] if before else []; got = D['checked'](D['understood'](text, before, lambda *a: json.dumps(form), at), text, before, at); v = (got or {}).get('want') or {}
    same(text, (v.get('thing', '').casefold(), v.get('most'), v.get('count'), v.get('colour'), v.get('condition'), v.get('by'), got and got['missing']),
         ((right or thing).casefold(), [most.split()[0], int(most.split()[1])] if most else None, int(n or 1), hue, state, (at.date() + datetime.timedelta(int(days))).isoformat() if days else '', []))
    for de in (False, True):   # the line on the card says the same, and is read back as the same
        x = D['worded'](v, de) if v else ''; r = D['lined'](x, at) or {}; same('“%s” read back' % x, *([q.get(k) for k in ('thing', 'most', 'rule', 'count', 'colour', 'condition', 'by')] for q in (r, v)))
    for name_ in ('Dyson V15 for Rosa Quill, 12 Birch Street', 'visit bad.example now', 'www.bad.example/buy'):   # whatever a model makes up: no figure, money, day, number, colour, maker, person or address comes from it
        g = D['checked'](FULL(thing=thing, name=name_, most='777', currency='EUR', day='January 19', count='77', colour='gold', condition='any'), text, before, at)['want']
        same('made up: ' + text, ([g[k] for k in ('most', 'count', 'asked', 'colour', 'by')], [w for w in ('v15', 'rosa', 'quill', 'birch', 'street', 'example', 'www') if w in g['thing'].casefold().split()]), ([v.get(k) for k in ('most', 'count', 'asked', 'colour', 'by')], []))
# no wishes: the words alone take none of them for one
for t in ['what does fifty shades mean', 'ich hab gestern neue Kopfhörer für 50€ bekommen', 'mera charger kharab ho gaya, kya karu?', '¿cuánto cuestan unos auriculares buenos?', "j'ai acheté un casque à moins de 50 €", 'the kettle is under the table', 'मैंने कल हेडफोन खरीदे', 'two of my friends own black umbrellas', 'is 2 hazaar a lot of money?', 'my kettle died last year, that was sad', 'write a poem about a red lamp under 40 words', 'les chaussures rouges sont jolies', 'pankha band kar do', 'hasta mañana', 'tak tak tak', 'wie viel sind 50€ in dollar?', 'my two red mugs broke yesterday, so sad', 'is thirty pounds too much for a kettle?', 'Kissen je 15 Euro gab es gestern im Laden', 'यह घड़ी बहुत अच्छी है', 'maine kal 800 ka charger liya', 'a mi hermana le gustan los relojes azules', 'la lampe bleue est cassée', 'how do i clean a vacuum under 5 minutes', 'mero jutta seto chha', 'what if I needed a drill for under 50 dollars', 'il bollitore costa 30 euro', 'teen hazar log aaye the', 'explain what a mixer grinder is', 'der Drucker druckt bis 20 Seiten', 'three black cats sat under 20 cars', 'my budget meeting is at 5 dollars tree', 'kya 700 ka shirt mehnga hai?', 'tengo dos sillas grises', 'il fait moins de 5 degrés', 'मेरा बजट कम है', 'yo jhola kati ho?', 'I sold my sofa for 100 euros', 'Erzähl mir was über Mixer', 'deux euros de plus', 'sechs Teller sind zerbrochen', 'the tent cost sixty quid', "j'ai vingt-deux euros", 'do glass toot gaye', 'Decke war lila', 'मेज सफेद है']: same('no wish: ' + t, D['wanted'](t, at), None)
# after the wish for black headphones under $300
black = D['wanted']('Find me black Sony WH-1000XM5 headphones, new, under $300', at)
for t, kind, most, hue in [('make it under 270', 'limit', 27000, 'black'), ('make it 240', 'limit', 24000, 'black'), ('max 250 please', 'limit', 25000, 'black'), ('unter 270 bitte', 'limit', 27000, 'black'), ('mach 260 draus', 'limit', 26000, 'black'), ('nicht mehr als 280', 'limit', 28000, 'black'), ('250 ke andar', 'limit', 25000, 'black'), ('menos de 260 mejor', 'limit', 26000, 'black'), ('plutôt moins de 255', 'limit', 25500, 'black'), ('say two hundred and fifty', 'limit', 25000, 'black'), ('en blanco mejor', 'recolour', 30000, 'white'), ('plutôt en rouge', 'recolour', 30000, 'red'), ('safed wala chahiye', 'recolour', 30000, 'white'), ('raato ma chahiyo', 'recolour', 30000, 'red'), ('doch lieber in blau', 'recolour', 30000, 'blue'), ('cheaper anywhere else?', 'again', 30000, 'black'), ('gibt es die woanders billiger?', 'again', 30000, 'black'), ('aur kahin sasta milega?', 'again', 30000, 'black'), ('¿los hay más baratos en otra tienda?', 'again', 30000, 'black'), ('on les trouve moins chers ailleurs ?', 'again', 30000, 'black'), ('any better price somewhere?', 'again', 30000, 'black'), ('kein besserer Preis zu finden?', 'again', 30000, 'black'), ('which one is the cheapest?', '', 30000, 'black'), ('does it weigh under 270 grams?', '', 30000, 'black'), ('is it over 200?', '', 30000, 'black'), ('wie lange hält der Akku, unter 20 Stunden?', '', 30000, 'black'), ('nimm den zweiten', 'order', 30000, 'black'), ('gracias, muy bien', '', 30000, 'black'), ('el negro me gusta', '', 30000, 'black'), ('make it under 255 instead', 'limit', 25500, 'black'), ('bring it down to 220', 'limit', 22000, 'black'), ('höchstens 240 dann', 'limit', 24000, 'black'), ('lieber unter 200', 'limit', 20000, 'black'), ('do sau ke andar karo', 'limit', 20000, 'black'), ('250 भन्दा कम', 'limit', 25000, 'black'), ('mejor por menos de 210', 'limit', 21000, 'black'), ('finalement 230 max', 'limit', 23000, 'black'), ('meno di 260 per favore', 'limit', 26000, 'black'), ('lo quiero azul', 'recolour', 30000, 'blue'), ('neela wala dikhao', 'recolour', 30000, 'blue'), ("en vert s'il te plaît", 'recolour', 30000, 'green'), ('can i find it for less elsewhere?', 'again', 30000, 'black'), ('noch günstiger irgendwo?', 'again', 30000, 'black'), ('isse sasta kahin aur?', 'again', 30000, 'black'), ('il y a moins cher ailleurs ?', 'again', 30000, 'black'), ('hay algo más barato?', 'again', 30000, 'black'), ('arko pasal ma sasto cha?', 'again', 30000, 'black'), ('und in anderen Läden?', 'again', 30000, 'black'), ('ist das unter 300 Gramm?', '', 30000, 'black'), ("c'est le moins cher ?", '', 30000, 'black'), ('es el más barato?', '', 30000, 'black'), ('why is it over 250?', '', 30000, 'black'), ('sabse sasta kaun sa hai?', '', 30000, 'black'), ('I have 250 songs on it', '', 30000, 'black'), ('drop it to 199', 'limit', 19900, 'black'), ('less than 230 pls', 'limit', 23000, 'black'), ('maximal 245', 'limit', 24500, 'black'), ('en gris plutôt', 'recolour', 30000, 'grey'), ('neelo rang ko', 'recolour', 30000, 'blue'), ('menos de doscientos', 'limit', 20000, 'black'), ('find it cheaper in other shops', 'again', 30000, 'black'), ("geht's irgendwo billiger?", 'again', 30000, 'black'), ('encuéntralo más barato en otro sitio', 'again', 30000, 'black'), ('are these under 250 grams?', '', 30000, 'black'), ("merci, c'est moins cher que je pensais", '', 30000, 'black')]:
    k, n = B['reads'](t, dict(want=dict(black)), at); same(t, (k, n['most'][1], n['colour']), (kind, most, hue))
same('the second one', B['reads']('nimm den zweiten', dict(want=dict(black)), at)[1]['pick']['nth'], 'second')

# ---- amounts as they are written
for t, n, cur in (('50€', 50, 'EUR'), ('€50', 50, 'EUR'), ('₹2,000', 2000, 'INR'), ('Rs. 2,000/-', 2000, 'INR'), ('2 hazaar rupaye', 2000, 'INR'), ('1.299,00 €', 1299, 'EUR'), ('1,299.00 USD', 1299, 'USD'), ('₹1,50,000', 150000, 'INR'), ('1.5k dollars', 1500, 'USD'), ('dedh lakh rupaye', 150000, 'INR'), ('साढे', None, ''), ('२ हजार रुपये', 2000, 'INR'), ('रु ५००', 500, 'INR'),
        ('fifty bucks', 50, 'USD'), ('two fifty dollars', 250, 'USD'), ('three hundred and twenty pounds', 320, 'GBP'), ('zweihundertfünfzig Euro', 250, 'EUR'), ('quatre-vingt-dix euros', 90, 'EUR'), ('mil doscientos euros', 1200, 'EUR'), ('treinta y cinco euros', 35, 'EUR'), ('1 200 €', 1200, 'EUR'), ('50 pesos', 50, '?')):
    same(t, [(p['n'], p['cur']) for p in W_['purse'](t)], [(n, cur)] if n else [])
for t in ('under 40 cm', 'bis 20 Uhr', 'max 2 days', 'WH-1000XM5', 'by 5', 'in 1984', 'under 5 minutes'): same('no amount: ' + t, W_['purse'](t), [])

# ---- the form: once more if it cannot be used, and never a second time. What the words settle by themselves is not asked
def model(*says):
    calls = []; return calls, lambda talk, limit, form: (calls.append(talk), says[min(len(calls), len(says)) - 1])[1]
good = json.dumps(FULL(thing='Kopfhörer', name='headphones')); T = 'meine Kopfhörer sind hin, da muss Ersatz her, max 50€'
for says, n, ok in (((good,), 1, True), (('Sure! ' + good, good), 2, True), (('nonsense', '{"thing": 1}'), 2, False), ((json.dumps(dict(FULL(), more='x')), good), 2, True), ((json.dumps(FULL(colour='schwarz')), good), 2, True), (('```json\n' + good + '\n```',), 1, True)):
    calls, choose = model(*says); got = D['understood'](T, [], choose, at); same('the form ' + says[0][:20], (len(calls), bool(got)), (n, ok))
calls, choose = model(good); same('the words are enough', (D['understood']('Find me the cheapest Sony WH-1000XM5 under $300', [], choose, at), calls), (None, [])); same('no model', D['understood'](T, [], None, at), None)
for junk in (dict(thing=['x']), 'x', 7, [], dict(FULL(), thing=None, most={}), {'thing': 'x' * 9000}): same('a damaged form does no harm', (D['checked'](junk, T, [], at) or dict(want={}))['want'].get('most'), ['EUR', 5000])

# ---- a whole turn. The words, the figures and the day on the card are those that were understood, and can be put right there
def turn(text, form=None, answers=(), kept=None, force='prepare', always=False, change=(), of=None, by='model', web=None):
    t = Turn(web or WEB, kept, answers); t.wish = None; t.leave.covered = {'search'} if always else set(); t.reading = dict(force=force, way='buy', of=of, by=by); t.fields = D['understood'](text, t.st['said'], lambda *a: json.dumps(FULL(**form)), at) if form is not None else None
    t.st['de'] = E['tongue'](text) == 'de'; t.st['said'].append(text); b = B['Buy'](t, None, order); real, t.cards, change = t.search, [], list(change)
    def search(words, ours=None, later=None):
        w = t.wish or dict(line='', text=''); t.cards.append((w['line'], w['text'], words, sorted(set(re.findall(r'\w+', words.casefold())) - ours)))
        if change: raise D['Changed'](change.pop(0))
        return real(words, ours, later)
    t.search = search; st = b.go(text); return t, st, ' '.join(x['text'] for x in st['clauses'])
PAN = "bhai ek achha sa pankha dila do 1500 rupaye tak"
t, st, text = turn('मुझे 2000 रुपये से कम में हेडफोन चाहिए', dict(thing='हेडफोन', name='headphones')); same('Hindi', t.cards[0], ('Looking for (your word: “हेडफोन”; the money is my guess: Indian rupees)', 'headphones, under ₹2,000', 'headphones price', [])); same('nothing was asked, and no line above', (t.asked, 'Looking for' in text), ([], False))
t, st, text = turn(PAN, dict(thing='pankha', name='fan'), always=True); same('looking up always: the line stands above the result', text.startswith('Looking for: fan, up to ₹1,500 (your word: “pankha”; the money is my guess: Indian rupees).'), True)
t, st, text = turn('brauch neue Kopfhörer, max 50€', dict(thing='Kopfhörer', name='headphones')); same('German', t.cards[0][:2], ('Gesucht', 'Kopfhörer, neu, bis 50\u00a0€'))
t, st, text = turn('hol mir mal nen Mückenschutz fürs Fenster, max 50€', dict(thing='Mückenschutz', name='fly screen'), always=True); same('German, above', text.startswith('Gesucht: Mückenschutz, bis 50\u00a0€.'), True)
t, st, text = turn('my kettle died, get me a new one', dict(thing='kettle', name='kettle'), change=['new red kettle, up to 40€, by Friday', 'red teapot, 2 pieces']); v = st['deal']['want']
same('put right on the card, twice', ([c[1] for c in t.cards[:3]], v['thing'], v['count'], v['most'], v['colour']), (['new kettle', 'new red kettle, up to €40, by Friday', 'red teapot, 2 pieces'], 'teapot', 2, None, 'red')); same('the new words are theirs', t.cards[-1][3], [])
t, st, text = turn('my kettle died, get me a new one', dict(thing='kettle', name='kettle'), change=['up to 40€']); same('no thing is left', (len(t.cards), text), (1, B['NAME_IT']))
# what is missing is asked, once, and only that
for text, form, answers, asked, want in (("headphones under fifty", dict(thing='headphones', name='headphones', most='50'), ['€50'], 'In which money is your limit of 50?', ('headphones', ['EUR', 5000])), ("headphones under fifty", dict(thing='headphones', name='headphones'), [], 'In which money is your limit of 50?', ('headphones', None)),
        ("busco patines, 40€", dict(thing='patines', name='skates', most='40'), ['Yes, at most that'], 'Is €40 the most you want to pay?', ('patines', ['EUR', 4000])), ("busco patines, 40€", dict(thing='patines', name='skates', most='40'), ['No, that is no limit'], 'Is €40 the most you want to pay?', ('patines', None)),
        ("I need something", dict(), ['a red kettle under $30'], 'What shall I look for?', ('kettle', ['USD', 3000])), ("get me a new one please", dict(thing='kettle', name='kettle', most='499', currency='USD'), ['Yes, look for it'], 'Shall I look for “kettle”?', ('kettle', None)),
        ("un lampe pour mercredi en huit svp", dict(thing='lampe', name='lamp', day='mercredi en huit'), ['January 6'], 'By which day do you need it? You wrote “mercredi en huit”.', ('lampe', None))):
    t, st, said_ = turn(text, form, answers); same(text, ([q for q, _ in t.asked], (st['deal']['want']['thing'], st['deal']['want']['most'])), ([asked], want))
    if not answers: same('and it is said', any('without a limit' in x for x in st['open']), True)
for text, form, says in (("I need something", dict(), B['NAME_IT']), ("get me a new one please", dict(thing='kettle', name='kettle'), B['NAME_IT']), ("busco un hotel barato en Oporto", dict(thing='hotel', name='hotel'), 'I can only look for things that a shop sends, and “hotel” is none.')): t, st, said_ = turn(text, form); same(text, (said_, t.cards), (says, []))
t, st, text = turn("a birthday present for my sister Ada Quill under $20", dict(thing='birthday present for my sister Ada Quill', name='birthday present')); same('nobody is named in a search', [c[2] for c in t.cards], ['birthday present price', 'birthday present buy'])
# what the program filled in itself is marked: translated, put right, from an earlier message, the money. What the person wrote is not
def marks(text, before=(), form=None, de=False): v = D['checked'](FULL(**form) if form else None, text, list(before), at)['want']; return D['noted'](v, de)
HEAD = dict(thing='headphones', name='headphones')
for text, before, form, want in (('2 hazaar ke andar headphones chahiye', (), HEAD, 'the money is my guess: Indian rupees'), ('headphones under 2000 rupees', (), None, 'the money is my guess: Indian rupees'), ('headphones under Rs. 2,000', (), None, 'the money is my guess: Indian rupees'),
        ('मलाई हेडफोन चाहियो, ३००० भन्दा कम', (), dict(thing='हेडफोन', name='headphones'), 'your word: “हेडफोन”; the money is my guess: Nepali rupees'), ('headphones under ₹2,000', (), None, ''), ('headphones under 2000 Indian rupees', (), None, ''), ('headphones under 2000 INR', (), None, ''),
        ('kaala chashma mil jaye 500 tak', (), dict(thing='chashma', name='sunglasses'), 'your words: “chashma”, “kaala”; the money is my guess: Indian rupees'), ('do lal chadar chahiye kal tak', (), dict(thing='chadar', name='bed sheets'), 'your words: “chadar”, “kal tak”, “do”, “lal”'),
        ('necesito dos sillas usadas para mañana', (), dict(thing='sillas', name='chairs'), 'your words: “para mañana”, “dos”, “usadas”'), ('need a red lamp by tomorow', (), None, 'you wrote “tomorow”'), ('my wireles hedphones are gone, get me others under $40', (), dict(thing='wireless headphones', name='wireless headphones'), 'you wrote “wireles hedphones”'),
        ('get me a new one, under 50', ('my kettle died, the old one was 30€',), dict(thing='kettle', name='kettle'), 'from an earlier message: “kettle”, the money'), ('yes find that for me', ('I need a kettle under $40',), dict(thing='kettle', name='kettle', most='40', currency='USD'), 'from an earlier message: “kettle”, the limit'),
        (Q, (), None, ''), ('Ich brauche zwei neue schwarze Kopfhörer bis Freitag, max 50€', (), None, ''), ('my kettle died, get me a new one under forty dollars', (), dict(thing='kettle', name='kettle'), '')): same('marked: ' + text, marks(text, before, form), want)
for t in ('get me others under $40', 'find some more under $20', 'I need those by Friday', 'buy two under 30 dollars', 'get me a new pair under $60', 'Ich brauche welche unter 40 Euro', 'such mir noch einen bis 30 €'): same('it names no thing: ' + t, (D['wanted'](t, at), D['certain'](t, at)), (None, None))
same('marked in German', marks('2 hazaar ke andar headphones chahiye', (), HEAD, True), 'die Währung habe ich angenommen: indische Rupien')
RS = '2 hazaar ke andar headphones chahiye'; line = 'Looking for (the money is my guess: Indian rupees)'
t, st, text = turn(RS, HEAD); same('the guessed money is marked on the card', t.cards[0][:2], (line, 'headphones, up to ₹2,000'))
t, st, text = turn('headphones under 2000 rupees', always=True); same('… and above the result, also if the words settled the wish', text.startswith('Looking for: headphones, under ₹2,000 (the money is my guess: Indian rupees).'), True)
t, st, text = turn(RS, HEAD, change=['headphones, up to 2500', 'red headphones, up to 2500 NPR']); same('changed on the card: a figure keeps the money of the wish, and what is typed is no guess any more', [c[:2] for c in t.cards[:3]], [(line, 'headphones, up to ₹2,000'), ('Looking for (the money is the same as before)', 'headphones, up to ₹2,500'), ('Looking for', 'red headphones, up to NPR 2,500')])
t, st, text = turn('kaala chashma chahiye', dict(thing='chashma', name='sunglasses'), change=['white sunglasses']); same('a mark goes with its field', [c[0] for c in t.cards[:2]], ['Looking for (your words: “chashma”, “kaala”)', 'Looking for (your word: “chashma”)'])
t, st, text = turn('my kettle died, get me a new one', dict(thing='kettle', name='kettle'), change=['new kettle, up to 45'], answers=['€45']); same('a limit without its money is asked about and never dropped', (t.asked, st['deal']['want']['most'], t.cards[1][:2]), ([('In which money is your limit of 45?', ['$45', '€45', '£45'])], ['EUR', 4500], ('Looking for', 'new kettle, up to €45')))
t, st, text = turn('my kettle died, get me a new one', dict(thing='kettle', name='kettle'), change=['new kettle, up to 45']); same('… and without an answer it is said', (st['deal']['want']['most'], any(B['NO_MONEY'] in x for x in st['open'])), (None, True))
t, st, text = turn('headphones under fifty', HEAD, ['€50']); same('what the person chose is no guess', t.cards[0][0], 'Looking for')

# another thing is a wish of its own, a change keeps the thing, and nothing of this orders anything
order.got.clear(); t, first, text = turn(Q, always=True); keep = lambda: copy.deepcopy(first); same('what the words settle needs no line', text.startswith('The best one that fits'), True)
t, st, text = turn('necesito una tetera por menos de 30€', dict(thing='tetera', name='kettle'), kept=keep()); same('another thing', (st['deal']['want']['thing'], st['deal']['want']['most']), ('tetera', ['EUR', 3000]))
t, st, text = turn('necesito auriculares por menos de 270 dólares', dict(thing='auriculares', name='headphones'), kept=keep()); same('the same thing in another language', (st['deal']['want']['models'], st['deal']['want']['most']), (['WH1000XM5'], ['USD', 27000]))
t, st, text = turn('una tetera mejor', dict(thing='tetera', name='kettle'), kept=keep(), force='change', answers=['Still the same']); same('a change that names another thing is asked about', (len(t.asked), st['deal']['want']['models']), (1, ['WH1000XM5']))
t, st, text = turn('250 ke andar', dict(), kept=keep(), force='change'); same('a lower limit', (st['deal']['want']['most'], t.cards[0][1]), (['USD', 25000], 'new black Sony WH-1000XM5 headphones, up to $250'))
# “go on” in any language, after a stop
for no, yes in (('Leave it', 'sigue'), ('déjalo', 'aage badho'), ('ach nee, lass gut sein', 'mach mal weiter')):
    t, st, text = turn(no, kept=keep(), force='cancel', by='rule'); same(no, 'Say “go on” to take it up again.' in text or 'Sagen Sie „weiter“' in text, True); t, st, text = turn(yes, kept=st, force='go', by='rule', of='wish:3'); same(yes, 'Alder Audio' in text, True)
# two colours beside each other, and nobody has chosen: “go on” shows the offers each time, prepares nothing, and an order asks which one
TWO = dict(WEB, **{'https://elm.example/x': ('Sony WH-1000XM5 | Elm Audio', ('Sony WH-1000XM5', 'Black $250.00', 'Silver $240.00', 'Condition: New', 'Free shipping', 'Tax $10.00', 'Arrives December 31'))}); two = lambda text, st, force, by='rule', of=None: turn(text, kept=copy.deepcopy(st), force=force, by=by, of=of, web=TWO)
for wish in (Q, Q + ', and prepare the order'):
    t, st, text = turn(wish, web=TWO); order.got.clear(); t, st, text = two('What about the silver ones?', st, 'change'); same('silver stands beside black', st['deal'].get('aside'), 'silver')
    for no, yes in (('Leave it', 'go on'), ('déjalo', 'sigue'), ('rehne do', 'aage badho')): t, st, text = two(no, st, 'cancel'); t, st, text = two(yes, st, 'go', of='wish:3'); same(yes + ': ' + wish[-9:], (t.asked, st['deal'].get('pick'), st['deal'].get('aside'), 'PREPARED' in text, 'Audio' in text, order.got), ([], None, 'silver', False, True, []))
    t, st, text = two('Order it', st, 'go'); same('an order asks which of the two', t.asked[:1], [('Which one do you mean?', ['The black one', 'The silver one'])])
order.got.clear(); t, st, text = turn('sigue', kept=dict(two('Leave it', turn(Q, web=TWO)[1], 'cancel')[1]), force='go', by='rule', of='wish:3', web=TWO); same('nothing was ordered', order.got, [])
begin = time.monotonic()
for x in ('1 ' * 9000, 'under 5 ' * 2000, 'पा' * 9000, '2.000,' * 3000, 'do ' * 9000): D['checked'](FULL(thing='lamp', name='lamp', most='5'), x, [x] * 6, at)
same('time', time.monotonic() - begin < 20, True)
if bad: print('%d of %d are wrong' % (len(bad), num), *bad, sep='\n  '); raise SystemExit(1)
print('PASS: %d wishes in many languages, what is asked, shown and changed' % num)
