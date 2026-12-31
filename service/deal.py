"""What somebody wants to buy, and which offer is the one (docs/CHAT_AGENT.md, “Buying”). Shared by all systems; no model, no web and no clock of its own in here.

The wish is taken from the person's own words: the exact model, colour, condition, seller, day, place and the most it may cost with tax and delivery. A page gives an offer, and each thing in it has
the line that says so. What a page does not say stays open; it is never filled in. Every requirement is judged by itself, so that it can be said which one would have to change.
Money is counted in whole smallest units. A limit is a limit and never a permission to pay."""
import datetime, pathlib, re, runpy, unicodedata

_of = lambda name: runpy.run_path(str(pathlib.Path(__file__).resolve().with_name(name)))
E, _forms = _of('evidence.py'), []
flat, said, moneys = E['flat'], E['said'], E['moneys']


def day(text, now):
    """One date from words: (date, '') or (None, why)."""
    if not _forms: _forms.append(_of('webforms.py'))
    return _forms[0]['day'](text, now)


# ---- the exact thing
MODEL = re.compile(r'(?<![\w-])(?=[A-Za-z0-9-]*\d)(?=[A-Za-z0-9-]*[A-Za-z])[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*(?![\w])')
UNITLIKE = re.compile(r'\d+(?:st|nd|rd|th|am|pm|h|hrs?|min|w|wh|v|a|ma|mah|gb|tb|mb|mm|cm|m|in|kg|g|lb|lbs|oz|ml|l|k|hz|khz|mhz|ghz|p|x|pack|pcs?|days?|years?|months?|weeks?|hours?|bit|d)', re.I)
key = lambda m: re.sub(r'[^A-Z0-9]', '', m.upper())
COLOURS = dict(black='black midnight schwarz noir jet', silver='silver platinum silber', white='white ivory weiß', blue='blue navy blau', red='red rot', green='green grün', grey='grey gray graphite grau', gold='gold beige sand', pink='pink rose', purple='purple violet lila', brown='brown tan', orange='orange', yellow='yellow gelb')
_COLOUR = {w: c for c, ws in COLOURS.items() for w in ws.split()}
_COLOUR.update({w + e: _COLOUR[w] for w in ('schwarz', 'weiß', 'blau', 'rot', 'grün', 'grau', 'gelb') for e in ('e', 'er', 'es', 'en', 'em')}, **{w + e: c for w, c in (('silbern', 'silver'), ('golden', 'gold'), ('orangefarben', 'orange'), ('braun', 'brown')) for e in ('', 'e', 'er', 'es', 'en', 'em')})
_CW = '|'.join(sorted(_COLOUR, key=len, reverse=True))
PARTS = r'(?:carrying |hard |travel |protective )?cases?|covers?|ear ?-?pads?|ear ?-?cushions?|ear ?-?tips?|cushions?|pads?|headbands?|straps?|skins?|sleeves?|pouch(?:es)?|decals?|stickers?|(?:screen )?protectors?|(?:tempered )?glass|chargers?|charging (?:cables?|docks?)|(?:audio |replacement )?cables?|adapters?|dongles?|stands?|mounts?|holders?|hangers?|hinges?|foams?|filters?|batter(?:y|ies)|spare parts?|replacement parts?|repair kits?|manuals?|empty box|box only|(?:schutz)?hüllen?|taschen?|ohrpolster|kopfbügel|ladekabel|ladegerät|kabel|halterung(?:en)?|ständer|schutzfolien?|akkus?|netzteile?|coussinets?|housses?|étuis?|almohadillas?|fundas?|estuches?|cuscinetti|custodi[ae]'
PART = re.compile(r"\b(?:%s)\b(?:[^.\n]{0,20}\b(?:for|compatible with|fits?|suits?)\b)|\b(?:replacement|compatible with|fits|made for|designed for)\b|\b(?:%s)\s*$" % (PARTS, PARTS), re.I)


_part, _whole = re.compile(r'\b(?:%s)\b(?!-\w)' % PARTS, re.I), re.compile(r'\b(?:headphones?|headsets?|earbuds?|earphones?|speakers?|soundbars?|laptops?|notebooks?|tablets?|(?:smart)?phones?|(?:smart)?watch(?:es)?|cameras?|lens(?:es)?|consoles?|printers?|monitors?|tvs?|vacuums?|drills?|kettles?|toasters?|shoes?|sneakers?|kopfhörer|lautsprecher|fernseher|handy|kamera|drucker|staubsauger)\b', re.I)


def accessory(name, want):
    """Whether a name is that of a part or of something that belongs to the thing: True, False, or None if it comes with something else in one offer. “Ear pads WH-1000XM5” are ear pads, “WH-1000XM5 with case” is not a case."""
    if PART.search(want['thing']) or _part.search(want['thing']): return False
    x = re.sub(r"\b(?:with|w/|incl(?:uding|udes|\.)?|includes|inkl\.?|mit|avec|con)\b[^|,(–—]*|\b[\w ]{0,24}\b(?:included|inklusive)\b", ' ', re.split(r'\s\|\s', flat(name))[0], flags=re.I)
    if re.search(r'\b(?:bundle|combo|kit|set of|paket)\b|\+|&|\band\b|\bplus\b(?= .*%s)' % r'\b(?:%s)\b' % PARTS, x, re.I) and _part.search(x) and (_whole.search(x) or re.search(r'(?:\+|&|\band\b|\bplus\b)[^,|]*\b(?:%s)\b' % PARTS, x, re.I)) and not re.match(r'\W*(?:%s)\b' % PARTS, x, re.I): return None
    if PART.search(x): return True
    pieces = [q for q in re.split(r'\s[-–—:]\s|[,()\[\]/]', x) if q.strip()]; at = next((n for n, q in enumerate(pieces) if models(q) or _whole.search(q)), 0)
    for n, q in enumerate(pieces):
        hits = list(_part.finditer(q))
        if not hits: continue
        if n > at: return None
        thing = list(_whole.finditer(q)); m = next((i for i in MODEL.finditer(q) if models(i[0])), None)
        if n < at or not thing or hits[-1].start() > thing[-1].start() or m and hits[0].start() < m.start() and not any(t.start() < hits[0].start() for t in thing) and not re.search(r'\b(?:%s) (?:%s)\b' % (PARTS, _whole.pattern[5:-3]), q, re.I): return True
    return False


def models(text):
    """The model names in a text, in one form: “WH-1000XM5” and “wh1000xm5” are the same, “WH-1000XM4” is another one."""
    return list(dict.fromkeys(key(m[0]) for m in MODEL.finditer(flat(text)) if not UNITLIKE.fullmatch(m[0]) and len(key(m[0])) > 2 and not re.fullmatch(r'USB[ABC]?\d*|HDMI\d*|MP[34]|\d+(?:IN|INCH)|4K|WIFI\d', key(m[0]))))


def colours(text): return list(dict.fromkeys(_COLOUR[m[0].casefold()] for m in re.finditer(r'\b(?:%s)\b' % _CW, flat(text), re.I)))


SHOP = re.compile(r"\b(?:find|get|buy|order|purchase|looking for|need|want|cheapest|best (?:price|deal)|lowest price|where can i (?:get|buy)|shop(?:ping)? for|kauf\w*|günstigste\w*|billigste\w*|bestell\w*|finde|such(?:e|en)?|brauche[nt]?|benötige\w*|möchte|besorg\w*|wo (?:bekomme|kriege|finde|gibt))\b", re.I)
NOTHING = re.compile(r"\b(?:flights?|hotels?|motels?|rooms?|tickets?|trips?|trains?|bus|cruises?|apartments?|flat|house|restaurants?|tables?|appointments?|jobs?|ideas?|advice|recipes?|loans?|mortgages?|insurance|shares?|stocks?|bitcoins?|crypto\w*|cars?|doctors?|plumbers?|fl[uü]ge?|zimmer|unterkunft|ferienwohnung|wohnung(?:en)?|fahrkarten?|zugticket|reisen?|urlaub|arzt|handwerker|rezepte?|ratschlag|aktien?|kredit\w*|versicherung(?:en)?|mietwagen|autos?|stelle|job)\b", re.I)   # not a thing that a shop sends; these are looked up like any other question
QUALS = re.compile(r'\b(?:pro|max|plus|mini|ultra|lite|se|fe|air|kids|junior|slim|oled|xl|xs)\b', re.I)
VARIANT = re.compile(r'\b(\d+) ?(GB|TB)\b|\bsize:? (\d+(?:[.,]5)?|X{0,3}[SL]|M)\b', re.I)
BRANDS = set('''sony bose apple samsung google microsoft lenovo dell asus acer msi razer logitech corsair hyperx steelseries intel amd nvidia lg philips panasonic sharp toshiba jbl sennheiser akg beyerdynamic shure jabra anker soundcore belkin ugreen
    beats marshall sonos denon marantz yamaha pioneer kenwood onkyo bang olufsen audio-technica technica nokia motorola oneplus xiaomi huawei oppo garmin fitbit polar suunto casio seiko citizen timex canon nikon fujifilm leica olympus gopro dji epson brother hp hewlett packard sandisk seagate
    crucial kingston tp-link netgear ubiquiti fritz avm bosch makita dewalt milwaukee ryobi stihl black+decker metabo festool einhell gardena husqvarna karcher kärcher dyson miele siemens braun krups delonghi de'longhi jura lavazza illy nespresso tefal bodum wmf zwilling kitchenaid
    cuisinart instant ninja vitamix whirlpool electrolux bissell shark irobot roomba oral-b gillette nike adidas puma asics reebok saucony hoka brooks salomon merrell timberland birkenstock crocs vans converse levi's levis patagonia columbia fjällräven north face jordan lego playmobil hasbro
    mattel barbie nintendo playstation xbox sega kindle paperwhite oasis ipad iphone ipod macbook imac airpods airtag galaxy pixel thinkpad surface chromecast roku fire echo osmo ikea yeti stanley thermos hydro osprey samsonite rimowa parker lamy montblanc pilot moleskine staedtler
    faber-castell wacom graco chicco britax maxi-cosi pampers huggies tempur casper weber traeger thule shimano bianchi trek giant michelin continental pirelli varta duracell energizer eneloop'''.split())
KINDS = set('''headphones headphone headset earbuds earphones earpiece speaker speakers soundbar soundbars microphone turntable amplifier receiver radio tv television monitor display projector laptop notebook computer desktop tablet phone smartphone smartwatch watch camera lens tripod drone printer scanner
    router modem switch hub dock keyboard mouse mousepad webcam console controller joystick gamepad game games drive disk ssd hdd memory card cards ram processor charger chargers cable cables adapter adapters battery batteries powerbank bank plug case cases cover covers sleeve pouch strap straps band bands
    stand stands mount mounts holder pads pad cushions cushion tips filter filters protector screen film ink toner cartridge cartridges paper pen pens pencil pencils notebooks binder stapler desk chair chairs table lamp light lights bulb bulbs sofa bed mattress pillow pillows blanket duvet sheets towel
    towels curtain curtains rug shelf shelves cabinet mirror kettle toaster blender mixer juicer grinder grill oven microwave fridge refrigerator freezer dishwasher washer dryer vacuum cleaner mop broom iron fan heater conditioner humidifier purifier dehumidifier coffee espresso machine maker tea beans capsules
    pods pan pans pot pots knife knives set sets kit cutlery plate plates bowl bowls cup cups mug mugs glass glasses bottle bottles jar lunchbox shoe shoes boot boots sneaker sneakers trainers sandals slippers shirt t-shirt tshirt polo sweater hoodie jacket coat jeans trousers pants shorts skirt dress suit
    socks underwear hat cap gloves scarf belt bag backpack suitcase luggage wallet purse sunglasses umbrella ring necklace bracelet earrings bike bicycle helmet scooter skateboard tent sleeping ball racket dumbbell dumbbells mat treadmill drill saw hammer screwdriver wrench ladder paint brush hose mower trimmer
    spade shovel pump tire tires tyre tyres toy toys doll puzzle blocks bricks book books novel guitar piano violin drum strings diapers nappies stroller crib shampoo soap razor razors blades toothbrush toothpaste perfume cream lotion sunscreen detergent dishwashing tablets powder food litter leash collar
    replacement parts part spare wireless wired bluetooth usb-c usb usb-a hdmi displayport ethernet lightning magsafe waterproof running hiking walking gaming office kitchen garden outdoor indoor travel carrying hard soft portable electric cordless rechargeable noise cancelling canceling over-ear on-ear in-ear
    ear size inch large medium small men's women's kids kid's children's men women mens womens cat dog car door window wall floor roast ground whole organic decaf refill pack
    kopfhörer ohrhörer lautsprecher fernseher bildschirm rechner tablett handy uhr kamera objektiv drucker tastatur maus ladegerät ladekabel kabel netzteil akku hülle tasche schutzhülle ohrpolster ersatz halterung patrone patronen papier stift tisch stuhl lampe sofa bett matratze kissen decke handtuch teppich regal
    spiegel wasserkocher toaster mixer kaffeemaschine kaffeebohnen kaffee tee kapseln ofen mikrowelle kühlschrank waschmaschine trockner staubsauger bügeleisen ventilator heizung pfanne topf messer teller tasse becher glas flasche schuhe stiefel turnschuhe hemd jacke mantel hose kleid socken mütze handschuhe
    schal gürtel rucksack koffer fahrrad helm roller zelt bohrmaschine säge hammer leiter farbe schlauch rasenmäher reifen spielzeug puppe buch bücher gitarre windeln kinderwagen zahnbürste kabellose kabelloser schwarze schwarzen'''.split())
GENERIC = set('headphones headphone earbuds wireless bluetooth pair pairs new the and for with set box boxes case size original edition genuine laptop phone smartphone camera watch charger cable shoes trainers sneakers'.split())
SELLER = re.compile(r'\b(?:authori[sz]ed|official|autorisiert\w*)\s+(?:\w+\s+)?(?:seller|dealer|retailer|reseller|store|shop|händler)s?\b', re.I)
FOR_ME = re.compile(r'\b(?:deliver(?:ed|y)?|ship(?:ped|ping)?|sent|geliefert|lieferung)\b', re.I)
PICKUP = re.compile(r'\b(?:pick ?-?up|pick (?:it|them) up|collect(?:ion)?|in[- ]store|abhol\w*)\b', re.I)
SAVED = re.compile(r'\b(?:my|the) (?:saved |home |usual |default )?address\b', re.I)
SHIPPING = re.compile(r'\b(?:(?:incl(?:uding|udes|usive)?|with|after|inklusive|einschließlich|samt|mit|inkl)\b\.?|incl\.)[^.\n]{0,24}\b(?:shipping|delivery|postage|versand\w*|porto|lieferung|lieferkosten)\b|\b(?:shipping|delivery|postage|versand|porto) (?:included|inklusive|inbegriffen)\b|\b(?:versandkostenfrei|portofrei|alles inklusive)\b|\ball[ -]in\b|\bdelivered\b[^.\n]{0,12}\bfor\b', re.I)
LEAVE = re.compile(r"\W*(?:(?:ok|okay|no|actually|please|just|thanks?|well)\W+)*(?:leave it(?: (?:be|there|for now))?|never ?mind|forget (?:it|about it|that)|drop it|stop(?: it| that| here)?|cancel (?:it|that|everything|the order)|don['’]?t (?:bother|buy (?:it|anything)|order (?:it|anything))|i(?:['’]ve| have) changed my mind|lass es|vergiss es)(?: (?:please|thanks?|then|for now|after all))*\W*", re.I)


def limits_(text, now, *old):
    """The limits of evidence.py, which reads “bis zu 40 Euro”; “bis 40 Euro” says the same."""
    return E['limits'](re.sub(r'\bbis (?=(?:[€$£] ?)?\d[\d.,]* ?(?:[€$£]|euro?s?\b|dollars?\b|franken\b|chf\b)|[€$£] ?\d)', 'bis zu ', text, flags=re.I), now, *old)


def wanted(text, now, limits=None):
    """What the message says about a thing to buy: a plain dict that can be kept, or None if it names no thing with a price or a model. The words decide only what is written there; whether it is a wish to buy is for the model."""
    whole = flat(text); t = unnamed(whole); limits = limits_(whole, now) if limits is None else limits; money = next((l for l in limits if l['what'] in ('total', 'price')), None)
    if not SHOP.search(whole): return None
    by = deadline(whole, now); thing, doubt = named(t)
    if not thing and (last := re.search(r'\s(?:kaufen|bestellen|finden|gesucht)\W*$', t, re.I)): thing, doubt = named('kaufe ' + t[:last.start()])   # “Toaster bis 40 Euro kaufen”
    m = models(thing) or models(' '.join(doubt))
    if not m and not money and not re.search(r'\b(?:cheapest|best (?:price|deal)|lowest price|(?:günstig|billig)ste\w*)\b', t, re.I): return None
    if not thing or not m and NOTHING.search(thing): return None
    orders = re.search(r"\b(?:already|before)\b[^.?!]{0,30}\b(?:order|bought|buy|purchas|have)\w*|\b(?:order(?:ed)?|bought|purchased) (?:a |one|it|them|this)[^.?!]{0,20}\b(?:already|before)\b|\border history\b", t, re.I)
    return dict(thing=thing, models=m[:3], colour=(colours(COLOURED.sub(' ', t)) or [''])[0], condition='new' if re.search(r'\b(?:(?:brand[- ])?new|(?:fabrik)?neue?[nrs]?)\b(?! (?:york|jersey|orleans|zealand|hampshire|mexico|year))', t, re.I) else 'any' if re.search(r'\b(?:used|refurbished|renewed|open[- ]box|second[- ]hand)\b', t, re.I) else '',
                seller='authorized' if SELLER.search(t) else '', by=by[0].isoformat() if by[0] else '', day=by[1], most=list(money['value']) if money else None, rule=money['rule'] if money else '', tax=bool(E['TAX'].search(t)) or bool(re.search(r'\bincl\w*\b[^.\n]{0,24}\btax', t, re.I)), shipping=bool(SHIPPING.search(t)),
                ways=[w for w, r in (('delivery', FOR_ME), ('pickup', PICKUP)) if r.search(t)] or ['delivery'], address=bool(SAVED.search(t)), member=bool(re.search(r'\b(?:member(?:ship)?|loyalty|student|my) (?:discount|price|pricing|deal|rate)s?\b', t, re.I)), orders=bool(orders),
                tab=bool(re.search(r'\b(?:store |shop |this |the |my )?tab\b[^.?!]{0,30}\bshar|\bshar\w*\b[^.?!]{0,30}\btab\b', t, re.I)), doubt=doubt, prepare=bool(re.search(r'\b(?:prepare|set up|put together|ready|place|make) (?:the |an? |my )?(?:best )?(?:\w+ )?(?:order|cart|basket|checkout)\b|\b(?:order|buy) (?:it|one|them|a pair)\b', t, re.I)), count=count(t))


def count(t):
    m = re.search(r'\b(two|three|four|five|six|[2-9]|1\d) (?:pairs?|pieces?|units?|copies|sets?|boxes|packs|bags|bottles|cans|of (?:them|these|those))\b', t, re.I)
    return (dict(two=2, three=3, four=4, five=5, six=6).get(m[1].lower()) or int(m[1])) if m else 1


def deadline(t, now):
    """(date, the words) of “by Friday”, “before 12 January”; (None, '') if no day is named."""
    m = re.search(r'\b(by|before|until|no later than|not after|bis|vor)\s+((?:the )?(?:end of )?(?:this |on )?[^.,;?!]{3,26})', t, re.I)
    if not m or re.match(r'(?:the )?end of', m[2]): return None, ''
    d, _ = day(m[2], now)
    if not d: return None, ''
    words = re.match(r"(?:this |on )?(?:(?:day after )?tomorrow|today|tonight|\w+day|(?:\d{1,2}(?:st|nd|rd|th|\.)? (?:of )?[A-Za-z]+|[A-Za-z]+ \d{1,2}(?:st|nd|rd|th)?)|[\d./-]+)", m[2], re.I)
    if m[1].lower() in ('before', 'vor'): d -= datetime.timedelta(1)
    return d, flat(m[1] + ' ' + (words[0] if words else d.strftime('%A, %B ') + str(d.day)))


# ---- which words are the thing. They go to a search that everybody can read, so a word is taken because it belongs to a thing, and never because nothing speaks against it
_STREET = r'(?:street|str|st|road|rd|avenue|ave|av|lane|ln|drive|dr|walk|way|court|ct|place|pl|square|sq|boulevard|blvd|terrace|close|crescent|parkway|pkwy|highway|hwy|row|mews|gardens|grove|hill|alley|circle|cir|trail|loop|quay|wharf|view)'
_CAP = r"[^\W\d_a-zäöüß][\w'’.-]*"
STREET = re.compile(r"\b\d{1,5}[a-z]?(?:[-/]\d+[a-z]?)?,? (?:(?:[nsew]|north|south|east|west)\.? )?(?:[\w'’.-]+ ){1,3}?%s\b\.?" % _STREET + r"|\b[\w-]*(?:stra(?:ß|ss)e|str\.|weg|platz|gasse|allee|ufer|damm|ring|straat|laan|plein|gracht)\s+\d{1,4} ?[a-z]?\b|\b(?:am|an der|auf der?m?|im|zum|zur|unter den) %s(?: %s)? \d{1,4} ?[a-z]?\b" % (_CAP, _CAP)
                    + r"|\b\d{1,4},? (?:bis |ter )?(?:rue|avenue|boulevard|place|chemin|impasse|allée|quai|route)(?: (?:de|du|des|la|le|les|l'))* [\w'’-]+(?: %s)*|\b(?:calle|avenida|avda|plaza|paseo|carrer|via|viale|piazza|corso|rua|travessa|largo)(?: (?:de|del|della|dei|la|las|los|da|do|dos))* %s(?: %s)*,?(?: n[º°.]*)? ?\d{1,4}\b|\b(?:p\.? ?o\.? box|postfach) ?\d+" % (_CAP, _CAP, _CAP), re.I)
ROAD = re.compile(r"\b(?:[\w'’.-]+ ){1,2}%s\b|\b[\w-]{2,}(?:stra(?:ß|ss)e|str\.|gasse|allee|platz|straat|laan)(?!\w)|\b(?:rue|calle|via|viale|piazza|rua|avenida|plaza)\b" % _STREET, re.I)
_TOKEN = r'(?=[\w./-]*\d)[\w][\w./-]*'
REFERENCE = re.compile(r"\b(?:orders?|invoice|tracking|customer|client|account|member(?:ship)?|loyalty|card|ticket|case|reservation|booking|reference|ref|serial|passport|licen[cs]e|policy|insurance|patient|phone|telephone|mobile|cell|tel|fax|zip|post(?:al)?|bestell|auftrags?|rechnungs?|kunden|konto|sendungs|mitglieds?|vertrags?|telefon|handy|commande|facture|client|pedido|factura|cliente|ordine|fattura)[- ]?(?:number|no\.?|nr\.?|num|id|code|nummer|n[°º]|numéro|número|numero|#)\W{0,3}(?:is |ist |was |of |von )?\W{0,2}%s" % _TOKEN
                       + r"|\b(?:my|our|the|last|previous|earlier|old|same|this|that|in|from|of|as|like|with|for|about|meiner?|der|letzten?|re-?)[ -]?(?:order|invoice|bestellung|rechnung|booking|reservation)\W{1,3}%s|\border(?:ed)? %s(?= (?:again|is|was|has|had|never|did|arrived|came|got|once more)\b)|\b(?:tracking|invoice|customer|account|konto|iban|phone|tel|telefon|mobile|call|ring)\b\W{1,3}(?:me (?:at|on) |is |at |on )?\+?%s|\b(?:apartment|apt|flat|suite|unit|wohnung|whg|room|floor|door)\b\W{1,2}\d*[a-z]?\d*\b|(?<!\w)#%s" % ((_TOKEN,) * 4), re.I)
NUMBERS = re.compile(r"\S+@\S+|https?://\S+|\bwww\.\S+|(?<![\w$€£.,])\+?\(?\d[\d ()./-]{5,}\d(?![\w])|\b[a-z]{1,2}\d[a-z\d]? \d(?!gb|tb|mb|mm|cm|kg|hz|in|ft|oz|ml)[a-z]{2}\b|\b[a-z]\d[a-z] \d[a-z]\d\b|\b1Z[0-9A-Z]{16}\b", re.I)
KIN = r"(?:mother|mom|mum|mama|father|dad|papa|parents?|wife|husband|spouse|partner|girlfriend|boyfriend|fianc[ée]e?|son|daughter|kids?|child(?:ren)?|baby|brother|sister|siblings?|twins?|uncle|aunt|cousin|nephew|niece|grand\w+|granny|nana|friends?|neighbou?rs?|boss|colleagues?|co-?workers?|teacher|nurse|doctor|landlord|roommate|flatmate|family|clients?|employees?|girl|boy|lady|guy|man|woman|mr|mrs|ms|miss|dr|prof|herrn?|frau|mann|mutter|vater|mutti|vati|eltern|ehe\w+|tochter|sohn|kind(?:er)?|bruder|schwester|onkel|tante|oma|opa|gro(?:ß|ss)\w+|freund(?:in|e)?|nachbar(?:in|n)?|chef(?:in)?|kolleg(?:e|en|in)|familie|maman|mère|père|femme|mari|fille|fils|madre|padre|mamá|papá|esposa|marido|hij[oa]|herman[oa]|amig[oa]|moglie|marito|figli[oa]|amic[oa]|moeder|vader|vrouw|zoon|dochter|vriend(?:in)?)"
ART = r'(?:a|an|the|some|one|another|ein|eine|einen|eines|einem|einer|den|die|das|dem|un|une|le|la|les|una|uno|el|los|las|een|het)'
FIRST = r'(?:cheapest|best|same|lowest(?:[- ]priced?)?|cheap|good|new|neue[nrs]?|brand|pairs?|sets?|pieces?|boxes|packs|bags|bottles|cans|of|von|on|günstigste[nrs]?|billigste[nrs]?|paar|two|three|four|five|six|[2-9]|1\d|authorized|price|deal|offer)'
CUT = re.compile(r"[,;:?!()¦|\"]|\.(?:\s|$)|\s[-–—]\s|\b(?:from|under|below|deliver\w*|shipped|ship(?:ping)?|sen[dt](?:ing)?|by|that|which|who|whose|with|where|when|while|including|incl|in|at|near|around|on|into|via|without|before|until|till|because|since|if|please|asap|or|as|and (?:have|send|ship|deliver|let|tell|give|bring|get|make|put|then|my|our|for|to|i|we|he|she)|my|our|your|his|her|their|its?|he|she|they|we|i|is|are|was|were|will|would|should|must|can|need|have|has|c/o|attn|care of"
                 r"|unter|bis|an|nach|zum?|zur|bei|mit|ohne|aus|auf|im|vor|weil|damit|geliefert\w*|liefer\w*|schick\w*|sende\w*|für unter|und (?:schick|sende|liefer)\w*|mein\w*|unser\w*|sein\w*|ihr\w*|bitte|pour|chez|avec|para|con|por|voor|naar|aan|met|right now|now|today|online|tonight)\b", re.I)
LEAD = re.compile(r"(?:\b(?P<v>find|get|buy|order|purchase|need|want|looking for|shop(?:ping)? for|searching for|cheapest|best (?:price|deal|offer) (?:on|for|of)|lowest price (?:on|for|of)|price (?:of|for|on)|kauf\w*|bestell\w*|such\w*|finde\w*|brauche|möchte|günstigste\w*|billigste\w*|for|für)\b|(?<=[,:]) (?=(?:an?|the|eine?n?) ))[ ,]*(?:(?:me|us|myself|mir|uns|mich)\b ?)?", re.I)
COLOURED = re.compile(r"(?<=\bfor )%s|(?<=\bto )%s|\b(?:mrs?|ms|dr|frau|herrn?)\.? %s" % ((_CAP,) * 3))   # Rose and Brown are names there
public = lambda w: (x := w.casefold().strip(".'’&")) in BRANDS or x in KINDS or x in _COLOUR or bool(QUALS.fullmatch(w) or UNITLIKE.fullmatch(w) or VARIANT.fullmatch(w) or re.fullmatch(r"\d{1,5}(?:[.,]\d+)?|[&+]", w))
bare = lambda x: flat(re.sub(r'^(?:%s)\s+' % _CW, '', re.sub(r'^(?:(?:%s|%s)\b\s*)+' % (FIRST, ART), '', x, flags=re.I), flags=re.I))


def unnamed(t):
    """The message without what points at somebody: addresses, telephone numbers, order numbers, codes of places. A “¦” stands where something was."""
    for r in (NUMBERS, REFERENCE, STREET): t = r.sub(' ¦ ', t)
    return flat(t)


def named(t):
    """(the thing in the person's words, without the colour and without “the cheapest pair of”; the words of it that could be a name of somebody and are asked about before they go anywhere)."""
    careless = not re.search(r'(?<=\w )[A-ZÄÖÜ]\w*[a-zäöü]', re.sub(r"\bI\b", '', t)); hits = [i for i in MODEL.finditer(t) if models(i[0])]
    if hits:
        def side(i):   # the words that belong to a model name: those between “the” or “cheapest” and it, a known maker before it, and what kind of thing it is
            past = re.split(r'[,;:?!()¦|"]|\.\s', t[:i.start()])[-1].split(); got = []
            while past and len(got) < 4 and not re.fullmatch(r"%s|%s|.*'s|%s" % (ART, FIRST, KIN), past[-1], re.I) and not CUT.fullmatch(past[-1]) and not LEAD.fullmatch(past[-1]) and not re.fullmatch(r'me|us|mir|uns|to|for|für|and|und', past[-1], re.I): got.insert(0, past.pop())
            firm = bool(past) and bool(re.fullmatch('%s|%s|%s' % (ART, FIRST, _CW), past[-1], re.I)); k = next((n for n, w in enumerate(got) if w.casefold().strip("'") in BRANDS), None); odd = []
            while got and got[0].casefold() in _COLOUR: got.pop(0)
            if not firm and k is None: odd, got = [w for w in got if not public(w)], [w for w in got if public(w)]
            elif not firm: got = [w for w in got if w.casefold() in BRANDS or got.index(w) >= k]
            what, at = [], next((n for n in range(len(past) - 1, 0, -1) if past[n].casefold() in ('for', 'für')), 0)   # “a case for the WH-1000XM5” is a case
            while at and len(what) < at and past[at - 1 - len(what)].casefold() in KINDS: what.insert(0, past[at - 1 - len(what)])
            if what: what.append(past[at])
            tail = []
            for w in re.split(r'(?=[,;:?!()¦|"])|(?=\.(?:\s|$))|\s', t[i.end():].lstrip(' ')):
                if not w or len(tail) > 4 or not public(w) or w.casefold() in _COLOUR: break
                tail.append(w)
            return what + got + [i[0]] + tail, odd if len(key(i[0])) < 6 else [], k is not None, bool(tail or firm)
        words, odd, _, _ = max((side(i) for i in hits), key=lambda r: (r[2], r[3])); return ' '.join(odd + words)[:80], odd
    for g in LEAD.finditer(t):
        verb = (g['v'] or '').casefold(); firm = bool(re.fullmatch(r'cheapest|.*\b(?:on|of)|günstigste\w*|billigste\w*', verb)); kept, rest = [], t[g.end():]
        for w in rest.split():   # up to where another thought begins
            if not kept and re.fullmatch(r'my|mein\w*|our|unser\w*', w, re.I): kept.append(w); continue
            if (c := CUT.search(w if re.fullmatch(r'\W*[\w/]+\W*', w) else re.sub(r"(?<=\w)[-'’/](?=\w)", '', w))) and (c[0].strip().casefold() != 'to'):
                if c.start(): kept.append(w[:c.start()] if not re.search(r"[-'’/]", w) else w.rstrip('.,;:?!)"'))
                break
            kept.append(w)
        words = kept; giving = not firm
        if giving:   # “buy Ada a kettle”: who gets it stands before what it is
            n = next((n for n, w in enumerate(words[:7]) if n and re.fullmatch(ART, w) and all(re.match(_CAP, x) or re.fullmatch(KIN + r"|my|our|and|und|mein\w*|unser\w*|the|der|die|dem|.*'s", x, re.I) or careless and not public(x) and not re.fullmatch(r'for|für|to|of|von|%s' % ART, x) for x in words[:n])), None)
            if n is not None: words = words[n:]
        while words[1:] and re.fullmatch(r'my|our|mein\w*|unser\w*', words[0], re.I): words = words[1:]
        while words and re.fullmatch(KIN + r"|.*['’]s", words[0], re.I) and not public(words[0]): words = words[1:]; words = words[next((n for n, w in enumerate(words) if public(w) or re.fullmatch(ART, w, re.I)), len(words)):]
        while words and re.fullmatch('%s|%s|me|us|to|for|für' % (ART, FIRST), words[0], re.I): firm = True; words = words[1:]
        while words and words[0].casefold() in _COLOUR and words[1:]: words = words[1:]
        out, odd, kind = [], [], False
        for n, w in enumerate(words):
            low, big = w.casefold(), bool(re.match(_CAP, w)); after = words[n + 1:]
            if low in ('to', 'and', 'und', 'of', '&', '+'):
                if not after or not (public(after[0]) or low in ('and', 'und', '&', '+', 'of') and not re.match(_CAP, after[0]) and not re.fullmatch(KIN + '|my|the|mein.*', after[0], re.I)): break
                out.append(w); continue
            if low in ('for', 'für'):
                for x in [x for x in after if not re.fullmatch(ART, x, re.I)]:
                    if not public(x): break
                    if out[-1:] != [w] and w not in out: out.append(w)
                    out.append(x)
                break
            if re.fullmatch(KIN, low) and not public(w) or re.search(r"['’]s$", low) and not public(w): break
            if public(w) or not big and not (careless and kind): out.append(w)
            elif big and firm and not kind and not (out and re.search(r'\b(?:kauf|bestell|günstig|such|brauche|ein|eine|einen|für|die|den|das)\w*\b', t, re.I)): out.append(w)
            else: out.append(w); odd.append(w)
            kind = kind or low in KINDS or not big and not public(w) and len(low) > 2 and not careless
        while out and re.fullmatch('for|für|to|and|und|of|&|[+]', out[-1], re.I): out.pop()
        x = flat(' '.join(out))[:80]; sure = [w for w in out if w not in odd]
        if len(x) > 2 and re.search(r'[^\W\d_]{2}', x) and not (verb in ('for', 'für', '') and not firm and not any(w.casefold() in KINDS | BRANDS for w in sure)): return x, odd
    return '', []


def shown(want):
    """The words of the thing that may go to a search: without those that could be somebody's name, as long as the person has not said that they are not."""
    odd = [w for w in want.get('doubt') or ()]; return flat(' '.join(w for w in want['thing'].split() if w not in odd))


REGION = re.compile(r'''[A-Z]{2}|USA|U\.?S\.?A?\.?|UK|United States|United Kingdom|Great Britain|England|Scotland|Wales|(?:Northern )?Ireland|Canada|Australia|New Zealand|India|Nepal|Singapore|South Africa|Germany|Deutschland|Austria|Österreich|Switzerland|Schweiz|Suisse|France|Frankreich|Spain|España|Italy|Italia|Portugal|Brazil|Brasil|Mexico|México|Netherlands|Nederland|Belgium|Belgien|Luxemb(?:o)?urg|Denmark|Danmark|Sweden|Sverige|Norway|Norge|Finland|Suomi|Poland|Polska|Japan
    |Alabama|Alaska|Arizona|Arkansas|California|Colorado|Connecticut|Delaware|Florida|Georgia|Hawaii|Idaho|Illinois|Indiana|Iowa|Kansas|Kentucky|Louisiana|Maine|Maryland|Massachusetts|Michigan|Minnesota|Mississippi|Missouri|Montana|Nebraska|Nevada|New (?:Hampshire|Jersey|Mexico|York)|(?:North|South) (?:Carolina|Dakota)|Ohio|Oklahoma|Oregon|Pennsylvania|Rhode Island|Tennessee|Texas|Utah|Vermont|(?:West )?Virginia|Washington(?: D\.?C\.?)?|Wisconsin|Wyoming
    |Ontario|Qu[ée]bec|British Columbia|Alberta|Manitoba|Saskatchewan|Nova Scotia|New Brunswick|New South Wales|Victoria|Queensland|Tasmania|(?:South|Western) Australia|Bayern|Bavaria|Hessen|Sachsen|Niedersachsen|Baden-Württemberg|Nordrhein-Westfalen|NRW|Rheinland-Pfalz|Brandenburg|Thüringen|Saarland|Schleswig-Holstein|Sachsen-Anhalt|Mecklenburg-Vorpommern|Tirol|Steiermark|Kärnten|(?:Greater )?(?:London|Manchester)|\w+shire|Kent|Essex|Sussex|Surrey|Devon|Cornwall|Norfolk|Suffolk|Dorset|Somerset|Yorkshire'''.replace('\n    ', ''))


NO_TOWN = re.compile(r"\W*(?:(?:i|we|ich|wir|oh|well|na)\b\W*)*(?:(?:no|nope|none|nah|not?|never|skip|forget|leave|stop|cancel|ok|okay|yes|yep|sure|fine|don['’]?t|do not|does(?:n['’]t| not)|dunno|any(?:where|thing|one)?|every(?:where)?|wherever|whatever|nowhere|same|only|just|delivery|pickup|nothing|unknown|nein|ja|egal|kein\w*|nicht|weiß|weiss|keine ahnung|abbrechen|lass|überall|irgendwo|zu hause|zuhause|non|oui|sí|si)\b.*)", re.I)   # an answer that is no town
TOWNLIKE = re.compile(r"(?:new|san|santa|santo|são|st|saint|sankt|bad|los|las|la|le|el|fort|port|north|south|east|west|upper|lower|great|little|mount|lake|palm|grand|salt|den|the|cape|long|baton|kansas|buenos|rio|hong|mexico|tel|abu|kuala|cidade|villa|ciudad|ville|kingston|newcastle|stoke|milton|frankfurt|rothenburg)\b.*|.*\b(?:city|beach|springs?|falls|park|heights|hills?|valley|rapids|bay|harbou?r|town|ville|island|airport|am|an|der|upon|sur|del|de|on|bei|im|ob)\b.*", re.I)


def town(text):
    """(a town, with its region or country, that an answer names, whether nothing else in it speaks against that). ('', False): no town can be told apart. A street, a name or a code is never part of it."""
    t = flat(re.sub(r'\n+', ', ', str(text).strip())); t = re.sub(r"^\W*(?:(?:i(?:['’]m| am| live)?|we(?:['’]re| are| live)?|it(?:['’]s| is)|look|search|please|try|maybe|ich|wir|wohne\w*|bin|sind|suche?)\b\W*)+", '', t, flags=re.I)
    t = re.sub(r"^\W*(?:somewhere )?(?:in|near|around|close to|by|at|bei|nahe|um|in der nähe von|à|en|près de|cerca de|vicino a)\b\s+(?:the (?:town|city) of )?", '', t, flags=re.I); t = re.sub(r"\W*\b(?:please|thanks?|thank you|bitte|danke|would be (?:good|fine)|is (?:fine|good|best)|area|city cent(?:er|re))\b\W*$", '', t, flags=re.I)
    if re.search(r"@|\b(?:my|our|mein\w*|unser\w*|home|house|here|me|address|adresse|nearby|closest|nearest|work|office)\b|['’]s\b", t, re.I) or re.search(r'\b%s\b' % KIN, t, re.I): return '', False
    if NO_TOWN.fullmatch(t): return '', False
    good = lambda p: not re.search(r'\b(?:or|and|oder|und)\b', p) and bool(re.fullmatch(r"[^\W\d_][^\W\d_'’.-]*(?:[ '’.-]{1,2}[^\W\d_]+){0,3}\.?", p)) and not ROAD.search(p)
    clean = lambda p: flat(re.sub(r'\b(?:[A-Z]{1,2}\d[A-Z\d]? ?\d[A-Z]{2}|[A-Z]\d[A-Z] ?\d[A-Z]\d|[A-Z]{0,2}-?\d{3,6}(?:-\d{3,4})?)\b', ' ', p)).strip(' .,-')
    parts = [p for p in map(flat, re.split(r'[,;/|]|\s[-–—]\s', t)) if p]
    street = [n for n, p in enumerate(parts) if STREET.search(p) or ROAD.search(p) or re.search(r'\d', p) and not clean(p) or re.match(r'\d{1,4}[a-z]? \D', p, re.I) or re.search(r'[^\W\d_] \d{1,3} ?[a-z]?$', p, re.I)]
    if not street:
        left = [c for p in parts if (c := clean(p))]; plain = len(left) > 1 or len(left) == 1 and (' ' not in left[0] or bool(TOWNLIKE.fullmatch(left[0])))   # two words that nothing makes a town may be a person: then it is asked
        return (', '.join(left[:3])[:50], plain) if left and all(map(good, left)) and len(left) < 4 and all(map(REGION.fullmatch, left[1:])) and not re.search(r'\d{7}', t) else ('', False)
    m = STREET.search(parts[street[-1]]); rest = clean(parts[street[-1]][m.end():]) if m else ''; behind = [c for p in parts[street[-1] + 1:] if (c := clean(p))]; got = ([rest] if rest else []) + behind
    if got and good(got[0]): return ', '.join([got[0]] + [g for g in got[1:2] if REGION.fullmatch(g)])[:50], bool(re.search(r'\d', t))
    ahead = [c for p in parts[:street[0]] if (c := clean(p))]; return (ahead[-1][:50], False) if ahead and good(ahead[-1]) else ('', False)


# ---- one page, one offer
LINE = lambda *words: re.compile(r'\b(?:%s)\b' % '|'.join(words), re.I)
MEMBER = LINE(r'members?(?:hip)? (?:price|pays?|only|discount|deal|savings?|rate|offer|exclusive)', r'price for members', r'(?:plus|rewards|club|insider|prime|loyalty|student|card ?holder|subscriber)s? (?:member )?(?:price|discount)', r'your member \w+', r'with (?:your )?membership', r'as a member', r'mitglieder(?:preis|rabatt)', r'(?:for|für) (?:members|mitglieder)')
NOT_NOW = LINE(r'was', r'list(?: price)?', r'msrp', r'rrp', r'uvp', r'reg(?:ular)?\.?(?: price)?', r'before', r'compare at', r'typical(?:ly)?(?: price)?', r'original(?:ly)?(?: price)?', r'statt', r'instead of', r'old price', r'retail(?: price)?', r'lowest price', r'highest price', r'price history', r'elsewhere', r'price will be', r'value', r'früher', r'bisher', r'vorher')
SAVES = LINE(r'you save', r'saved?', r'savings?', r'off', r'discount', r'coupon', r'voucher', r'rebate', r'cash ?back', r'gift ?cards?', r'store credit', r'credit', r'trade[- ]in', r'reward points?', r'rewards?', r'points', r'earn', r'worth', r'bonus', r'rabatt', r'gutschein', r'ersparnis', r'sparen', r'back')
RATES = re.compile(r'(?:/|\bper\b|\ba\b|\bevery\b|\bpro\b|\bim\b)\s*(?:mo\b|month|week|yr\b|year|monat|woche|jahr)|\bmonth(?:ly)?\b|\bmonatlich\b|\binstal+ments?\b|\bfinanc\w+|\bAPR\b|\bpayments? of\b|\braten\b', re.I)
INSTAL = re.compile(r'\binstal+ments?\b|\bfinanc\w+|\bAPR\b|\bpayments?\b|\b(?:raten|ratenzahlung|rate à)\b|\bpay (?:later|over time|in (?:\d|two|three|four)|monthly)\b|\b(?:the rest|balance|remainder) (?:later|due|at|on)\b|\b(?:today|now),? (?:the |and )?(?:rest|then|balance)\b|\bdeposit\b|\bdown ?payment\b|\banzahlung\b|\b(?:klarna|affirm|afterpay|clearpay|laterpay|paylater|zip)\b|\b\d+ ?[x×]\s*$|\blayaway\b|\blease\b', re.I)
SHIPS = re.compile(r'\b(?:shipping|delivery|postage|freight|versand\w*|lieferkosten|lieferung|livraison|envío|spedizione|porto|liefergebühr|p ?& ?p)\b', re.I)
FAST = re.compile(r'\b(?:(?<!american )express|expedited|priority|overnight|next[- ]day|same[- ]day|(?:1|2|one|two)[- ]day|rush|fast(?:er|est)?|eilversand|expressversand)\b', re.I)
SLOW = re.compile(r'\b(?:standard(?:versand)?|economy|ground|basic|normal|regular)\b', re.I)
FREE = re.compile(r'\b(?:free|no(?: extra)? (?:cost|charge)|kostenlos\w*|gratis|included)\b', re.I)
FREESHIP = re.compile(r"\b(?:inklusive|einschließlich|inkl\.?|incl\.?) (?:(?:\d+ ?% )?(?:mwst|ust|vat|tax)\.? ?(?:und|and|&) ?)?(?:versand\w*|lieferung|porto)\b|\bversand\w* (?:ist )?(?:inkl\.?|inbegriffen|frei)(?!\w)|\b(?:gratisversand|gratislieferung|versandfrei|frei haus|ohne versandkosten)\b|\b(?:free|gratis|kostenlos\w*|no(?: extra)? (?:charge|cost) for|complimentary)\b(?:[ -]\w+){0,3}?[ -](?:shipping|delivery|postage|versand|lieferung)\b|\b(?:shipping|delivery|postage|versand|lieferung)\b\s*(?:is|:|-|–|costs?)?\s*(?:free\b|included\b|kostenlos|gratis|inklusive)|\b(?:versandkostenfrei|portofrei|ships? free|delivered free|inkl\.? (?:versand|lieferung)|incl(?:\.|uding|udes) (?:shipping|delivery|postage))\b", re.I)
CONDITIONAL = re.compile(r"\b(?:not|no longer|isn't|doesn't|nicht|kein\w*|over|above|orders? (?:of|from)|minimum|spend|mindest\w*|members?|membership|mitglieder|with (?:plus|prime|harbor plus)|first order|in[- ]store|to (?:the )?store|store pickup|eligible|select(?:ed)? items|may qualify|excludes?|except)\b|\bab \d|\büber \d|\bzur (?:filiale|abholstation)\b", re.I)
FEE = re.compile(r'\b(?:handling|service|recycling|environmental|eco|import|processing|small[- ]order|regulatory)\b[^.\n]{0,14}\bfees?\b|\bfees?\b|\bsurcharge\b|\bgebühr\b', re.I)
TAXES = re.compile(r'^\W*(?:(?:plus|and|zzgl\.?|incl(?:uding|udes|\.)?|inkl\.?|enthält|davon|contains|of which)\W+)?(?:\d+ ?% ?)?(?:est(?:\.|imated)? )?(?:sales |state |local )?(?:tax(?:es)?|vat|gst|hst|mwst|ust)\b', re.I)
TOTAL = re.compile(r'^\W*(?:(?:your|order|grand|est(?:\.|imated)?|final) )*(?:total|gesamt\w*|amount due|to pay)\b', re.I)
OLD = re.compile(r'\b(?:refurb(?:ished)?|renewed|recertified|reconditioned|remanufactured|refreshed|open[- ]box|pre[- ]?(?:owned|loved)|used|second[- ]hand|like new|as new|ex[- ]display|display model|demo (?:unit|model)|returned item|customer return|for parts|b-?stock|b-?ware|grade [abc]|generalüberholt\w*|refurbished|gebraucht\w*|reconditionné\w*|occasion|reacondicionad\w*|usad[oa]|segunda mano|ricondizionat\w*)\b', re.I)
GRADES = re.compile(r'\W*(?:(?:very |fairly )?good|excellent|fair|acceptable|mint|pristine|poor|wie neu|sehr gut|gut|akzeptabel)\b', re.I)
NEW = re.compile(r'\bbrand[- ]new\b|\bnew,? (?:sealed|in (?:the )?(?:sealed )?box|unopened|with tags)\b|\bfactory[- ]sealed\b|\b(?:fabrikneu|neuware)\b|\bunused\b', re.I)
CONDITION = re.compile(r'^\W*(?:item |product |the )?(?:condition|zustand|artikelzustand)\b\s*(?:is\b|[:\-–])?\s*(?P<v>.*)$', re.I)
SOLD = re.compile(r'\b(?:(?:ships? (?:from )?and )?sold (?:and shipped )?by|(?<!best )(?<!best-)seller|verkauf durch|verkäufer)\s*[:\-–]?\s*(?P<n>[^|·•\n]{2,60}?)(?=\s*(?:[|·•(,]|\.(?:\s|$)|\band (?:shipped|fulfilled)\b|$))', re.I)
RIGHT = re.compile(r'\b(?:authori[sz]ed|official|autorisiert\w*|offiziell\w*)\b[^.\n]{0,40}(?:\b(?:seller|dealer|retailer|reseller|partner|store|shop|distributor)\b|händler|partner)', re.I)
WRONG = re.compile(r"\b(?:not|no|isn['’]?t|non|kein\w*|nicht)\b[^.\n]{0,14}\b(?:authori[sz]ed|autorisiert\w*)\b|\bunauthori[sz]ed\b|\bgr[ae]y[- ](?:market|import)\b|\bmarketplace seller\b|\bthird[- ]party seller\b|\bparallel import\b", re.I)
ASIF = re.compile(r"\b(?:if|when|beware|avoid|unless|void|bought from|purchased from|buying from|sold by others|some|other sellers|find|look for|buy from|list of|become|visit|shop|go to|nearest|locate|only (?:from|through)|compare)\b", re.I)   # speaks of sellers, and not of this one
ARRIVES = re.compile(r'\b(?:arriv\w+|get it|delivered|delivery|deliver\w*|receive it|expected|zustellung|lieferung|geliefert|lieferbar bis|ankunft|lieferzeit|lieferfrist|liefertermin|zugestellt|zustellbar)\b', re.I)
LEAVES = re.compile(r'\b(?:ships|shipped|ships out|dispatch\w*|leaves|handling time|processing(?: time)?|ready to ship|versandfertig|versendet|verschickt)\b', re.I)
HERE = re.compile(r'\b(?:pick ?-?up|collect(?:ion)?|in[- ]store|abhol\w*)\b', re.I)
GONE = re.compile(r"\b(?:out[- ]of[- ]stock|not (?:currently )?in stock|0 (?:left|in stock)|sold out|(?:currently |temporarily )?unavailable|not (?:currently )?available|no longer available|discontinued|coming soon|wait(?:ing)? ?list|back ?-?order(?:ed)?|pre-?order|notify me when|ausverkauft|vergriffen|nicht (?:lieferbar|verfügbar|auf lager|vorrätig)|rupture de stock|agotado|esaurito)\b", re.I)
THERE = re.compile(r'\b(?:in stock|available now|[1-9]\d* (?:left|in stock)|ready to ship|auf lager|lieferbar|vorrätig|sofort verfügbar)\b', re.I)
RETURNS = re.compile(r'\b(?:returns?|return (?:policy|window)|refunds?|money[- ]back|rückgabe\w*|restocking)\b', re.I)
AGAIN = re.compile(r'\b(?:auto[- ]?(?:renew\w*|ship\w*|delivery|deliveries|pay)|renews?(?: (?:at|for|automatically|every|each))?|renewal|subscri(?:be|ption)\w*|bill(?:ed|ing) (?:monthly|yearly|annually|every|each)|charged (?:monthly|yearly|annually|every|each)|recurring|repeat (?:delivery|order)|standing order|until (?:you )?cancel\w*|unless (?:you )?cancel\w*|cancel any ?time|(?:free |paid )?trial|(?:every|each) (?:\d+ )?(?:week|month|quarter|year|days|weeks|months)|(?:per|a) (?:month|year)|monthly|annual(?:ly)?|yearly|(?:spar-?)?abo(?:nnement|s)?|probe(?:abo|monat|zeit)\w*|verlängert sich|automatisch\w* verlänger\w*|monatlich\w*|jährlich\w*|jeden monat|im monat|dauerauftrag|dauerlieferung|suscripción|abbonamento|assinatura|(?:bi-?)?(?:weekly|quarterly)|fortnightly|automatic(?:ally)? (?:re-?fill|re-?order|re-?new|charg|bill|order|ship|deliver(?!y (?:updates|date|estimate))|pay|extend|continu|replenish|top-?up)\w*|(?:refills?|replenish\w*) (?:on|every|enabled)|(?:first|1st|next) (?:\w+ )?(?:weeks?|months?|years?|\d+ days) (?:is |are |for )?(?:free|on us)|(?:\d+|one|two|three|six) (?:weeks?|months?) (?:free|on us)|\d+ days free(?! returns?)|erste[rn]? monat\w*|(?:premier|primer|primo) (?:mois|mes|mese)|mensuel\w*|mensual\w*|mensil[ei]|(?:par|chaque) mois|(?:al|cada) mes|al mese|ogni mese|essai gratuit|prueba gratu?i\w*|prova gratuita|renouvel\w*|renueva\w*|rinnov\w*)\b', re.I)
JOINS = re.compile(r"\b(?:(?:requires?|with|needs?) (?:a |an |paid )*(?:\w+ )?membership|membership (?:is )?(?:required|fee|costs?|added|selected|included)|(?:join|joining|enrol+(?:ed|ing|ment)?)\b(?! (?:the (?:conversation|discussion|waitlist)|our (?:mailing|email|newsletter)))(?: \w+){0,3}|becom(?:e|ing) an? (?:\w+ ){0,2}member|(?:sign(?:ing|ed)? (?:me |you )?up) (?:for|to)|mitglied(?:schaft)? (?:werden|erforderlich)|mitgliedschaft)\b", re.I)
PLAN = re.compile(r'\b(?:protection plan|(?:extended|additional|extra) warranty|warranty (?:plan|extension)|(?:\d+[- ]year )?care plan|(?:device |accident )?insurance|accident cover|geräteschutz|garantieverlängerung|versicherung)\b', re.I)
PUT_IN = re.compile(r"(?<!not )(?<!n't )(?<!not yet )\b(?:added|included in (?:your )?(?:cart|basket|order|total)|included with (?:your|this) order|pre-?selected|selected|chosen|in your (?:cart|basket)|hinzugefügt|ausgewählt|by placing|with this order you)\b", re.I)
NO_AGAIN = re.compile(r"\b(?:no|not an?|without|never|kein\w*|ohne)\b[^.;]{0,24}\b(?:subscription|membership|trial|recurring|renew\w*|abo\w*|commitment|contract|auto-?ship)\b|\b(?:news ?letter|e-?mail|sms|text|price|stock|back[- ]in[- ]stock) ?(?:alerts?|updates?|offers|list|notifications?)?\b(?=.*\bsubscri|\W*$)|\bsubscribe (?:to|for) (?:our |the |updates|news|email|deals)|^\W*(?:(?:my|your|manage|all) )*(?:subscriptions|memberships?|trial)\W*$|\bone[- ]time (?:purchase|order|payment)\b", re.I)
ENDS = re.compile(r'\b(?:expire[sd]?|ends?|ended|valid (?:until|through|thru|till)|until|through|thru|bis)\b', re.I)
OVER = re.compile(r'\b(?:expired|ended|no longer valid|has passed|abgelaufen)\b', re.I)
FROM = re.compile(r"\b(?:from|start(?:s|ing)?(?: at| from)?|as low as|up to|between|ab|bis zu|von|à partir de|desde|a partir (?:de|da)|at least|down to)\W*$", re.I)
LIMITED = re.compile(r'\b(?:over|above|orders? (?:of|over|from|above|under)|minimum(?: of| order)?|spend(?:ing)?|under|below|ab|mindest\w*|more than|less than|another|add)\W*$|\bunder\b|\bup to\W*$', re.I)
MON = r'(?:jan(?:uary|uar)?|feb(?:ruary|ruar)?|mar(?:ch)?|märz|apr(?:il)?|may|mai|june?|juni|july?|juli|aug(?:ust)?|sept?(?:ember)?|o[ck]t(?:ober)?|nov(?:ember)?|de[cz](?:ember)?)(?![^\W\d_])\.?'   # whole names: “12 Juniper Walk” is no day in June


# ---- days
WEEKDAY = r'(?:mon|tues?|wed(?:nes)?|thu(?:rs?)?|fri|sat(?:ur)?|sun)(?:day)?|montag|dienstag|mittwoch|donnerstag|freitag|samstag|sonntag'
DATE = re.compile(r'(?P<iso>\b\d{4}-\d\d-\d\d\b)|(?P<span>\b%(m)s\s*\d{1,2}(?:st|nd|rd|th)?\s*(?:-|to)\s*\d{1,2}(?:st|nd|rd|th)?\b(?!\s*(?:%(m)s\b|[:.]\d|am\b|pm\b|days?|business|weeks?))(?:,? \d{4}\b)?)|(?P<dm>\b\d{1,2}(?:st|nd|rd|th|\.)?\s+(?:of )?%(m)s(?!\w)(?:,? \d{4}\b)?)|(?P<md>\b%(m)s\s*\d{1,2}(?:st|nd|rd|th)?\b(?:,? \d{4}\b)?)'
                  r'|(?P<num>\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b|\b\d{1,2}\.\d{1,2}\.(?:\d{2,4}\b)?)|(?P<count>\b(?:\d{1,3}\s*(?:-|to|or|bis)\s*)?\d{1,3}[ -]?(?:business |working |week)?(?:days?|weeks?|hours?|hrs?|werktage\w*|tage\w*|wochen?|stunden)\b(?! a week))|(?P<rel>\b(?:day after tomorrow|tomorrow|today|tonight|heute|übermorgen|morgen)\b)|(?P<wd>\b(?:next )?(?:%(w)s)\b\.?)' % dict(m=MON, w=WEEKDAY), re.I)
IFORDER = re.compile(r"\b(?:if |when |once )?(?:you )?(?:order(?:ed)?|bestelle?n?|bestellt)\b(?: it| online)?,? ?(?:within|by|before|in the next|in|today|now|until|till|innerhalb|bis|heute)\b[^,;.]*?(?=,|;|\.|$|\bto get\b|\bfor (?:delivery|it)\b|\band\b|\bget\b|\barriv\w+|\bdeliver\w*)", re.I)
SOONEST = re.compile(r"\b(?:as (?:soon|early) as|earliest|not (?:before|until)|before|after|from|ab|starting|fr\w*hestens|not earlier than|sooner than)\s*(?:on |the |\W)*(?:(?:%s)\W*)?$" % WEEKDAY, re.I)
NO_MORE = re.compile(r"\b(?:was|instead of|statt|originally|previously|not)\s*(?:on |by |\W)*(?:(?:%s)\W*)?$" % WEEKDAY, re.I)


def promise(text, now):
    """(the last day that a promise names, whether it was worked out from a number of days, its words without where it goes) or (None, False, ''). With two days the later one counts; the day by which one has to order,
    the day on which it leaves the shop, and the earliest day of all are no promise."""
    whole = flat(text); t = IFORDER.sub(lambda m: ' ' * len(m[0]), re.sub('[–—]', '-', whole)); hits = []; found = list(DATE.finditer(t))
    for n, m in enumerate(found):
        k = m.lastgroup; d = None; worked = False
        if k == 'wd' and any(0 <= gap <= 3 and x.lastgroup in ('span', 'dm', 'md', 'num', 'iso') for x in found for gap in (x.start() - m.end(), m.start() - x.end())): continue
        if NO_MORE.search(t[:m.start()]): continue
        last = max([(x.start(), r) for r in (ARRIVES, LEAVES) for x in r.finditer(t[:m.start()])], default=(0, ARRIVES), key=lambda x: x[0])[1]
        if last is LEAVES: continue
        if k == 'count':
            x = int(re.findall(r'\d+', m[0])[-1]); d, worked = now.date(), True
            if re.search(r'h(?:ou)?rs?|stunden', m[0], re.I): d += datetime.timedelta(-(-x // 24))
            elif re.search(r'week(?!d)|wochen', m[0], re.I) and not re.search(r'weekdays?', m[0], re.I): d += datetime.timedelta(7 * x)
            elif x > 90: continue
            else:
                while x: d += datetime.timedelta(1); x -= not (re.search(r'business|working|week|werktag', m[0], re.I) and d.weekday() > 4)
        elif k == 'span':
            a, b = re.findall(r'\d{1,2}(?!\d)', re.sub(r'\b\d{4}\b', '', m[0]))[:2]; d = day(re.sub(r'\d{1,2}(?:st|nd|rd|th)?\s*(?:-|to)\s*', '', m[0], count=1), now)[0] if int(a) <= int(b) else None
        elif k == 'wd':
            x = re.sub(r'\W|^next ', '', m[0].casefold()); x = next((f for f in ('monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday') if f.startswith(x[:3])), x)
            d = None if m[0].casefold().startswith('next') else day(x, now)[0]
            if d == now.date() + datetime.timedelta(7): d = None   # “Friday”, said on a Friday: today or in a week is not known
        else: d = day(m[0], now)[0]
        hits.append((m, d, worked))
    if not hits or any(d is None for _, d, _ in hits) or re.search(r"\b(?:no|not|kein\w*|nicht)\b[^.;]{0,30}\b(?:until|before|till|vor|bis)\b", t, re.I): return None, False, ''
    m, d, worked = max(hits, key=lambda h: h[1])
    if SOONEST.search(t[:hits[0][0].start()]) and hits[0][1] == d or SOONEST.search(t[:m.start()]) or worked and LEAVES.search(t): return None, False, ''
    a, b = min(h[0].start() for h in hits), max(h[0].end() for h in hits); start = a
    for w in ARRIVES.finditer(whole[:a]):
        if re.fullmatch(r"(?:\W|\b(?:by|on|between|as|soon|around|about|est|estimated|expected|date|day|in|within|it|is|you|before|until|bis|am|free|the|latest|to|spätestens|next|this|coming|zum|zwischen|am|%s)\b)*" % WEEKDAY, whole[w.end():a], re.I): start = w.start(); break
    if start == a and (w := re.search(r"(?:\b(?:by|on|%s)\b\W*)+$" % WEEKDAY, whole[:a], re.I)): start = w.start()
    return d, worked, whole[start:b].strip(' ,;:-')


def latest(text, now):
    """(the last day that a promise names, whether it was worked out from a number of days) or (None, False). “Dec 30 – Jan 2” is the 2nd, “3–5 business days” is counted without weekends."""
    return promise(text, now)[:2]


# ---- the lines of a page
def lines_of(text):
    """The lines, with a price put together again that the page draws in pieces: “$”, “279”, “99” under each other is $279.99."""
    out = []
    for l in (re.sub(r'^#+ ', '', flat(x)) for x in str(text).split('\n')):
        if not l: continue
        if out and re.search(r'(?<!\d)(?<!\d\s)[$€£]$', out[-1]) and re.match(r'\d', l): out[-1] += l
        elif out and re.search(r'(?<![\w.,])[$€£]\s?\d{1,3}(?:,?\d{3})*[.,]?$', out[-1]) and re.fullmatch(r'[.,]?\d\d', l): out[-1] = out[-1].rstrip('.,') + '.' + l[-2:]
        else: out.append(re.sub(r'((?<![\w.,])[$€£]\s?\d{1,3}(?:,\d{3})*) (\d\d)(?=$|\s*(?:/|each\b|ea\b))', r'\1.\2', l))
    return out


DOLLARS = dict(ca='CAD', au='AUD', nz='NZD', sg='SGD', hk='HKD')
_NAMED = {'canadian': 'CAD', 'australian': 'AUD', 'new zealand': 'NZD', 'singapore': 'SGD', 'hong kong': 'HKD', 'us': 'USD', 'u.s.': 'USD', 'american': 'USD'}


def dollars(lines, host='', url=''):
    """Which dollars a bare “$” means at this shop: what the page says, else the country of its address, else ''."""
    for l in lines:
        if m := re.search(r'\b(?:prices?|amounts?|currency|totals?|shown|charged|billed|listed|all)\b[^.\n]{0,40}?\b(?:(CAD|AUD|NZD|SGD|HKD|USD)|(canadian|australian|new zealand|singapore|hong kong|u\.?s\.?|american) dollars?)(?!\w)', l, re.I):
            c = (m[1] or '').upper() or _NAMED.get(m[2].casefold()) or 'USD'; return '' if c == 'USD' else c
    m = re.search(r'\.(ca|au|nz|sg|hk)(?::\d+)?$', host or '', re.I) or re.search(r'^https?://[^/]+/(?:[a-z]{2}[-_])?(ca|au|nz|sg|hk)(?:/|$)', url or '', re.I)
    return DOLLARS[m[1].lower()] if m else ''


def amounts(l, home=''):
    """The prices of a line, with a bare “$” in the money of the shop."""
    return [(home if home and c == 'USD' and re.match(r'\$', w) and not re.search(r'USD|\bUS ?\%s' % w[:1], l[max(0, l.find(w) - 3):l.find(w) + len(w) + 4], re.I) else c, n, w) for c, n, w in moneys(l)]


_TO = re.compile(r"\b(?:deliver\w*|ship\w*|arriv\w*|sen[dt]|get it|lieferung|geliefert|versand|zustellung)\b[^.;|]*?\b(?P<to>to|an|nach|für)\s+(?P<x>(?!(?:you|your|get|be|the door|store)\b)[^.;|]*?)(?=\s(?:by|on|until|bis|am|arriv\w*|in|within)\s(?:\d|[A-Z])|\s[-–—:]\s|:|[$€£]|$)", re.I)


def hide(l):
    """A line without where something goes: the name and the address of somebody stay on the page."""
    l = flat(l)
    if (m := _TO.search(l)) and re.search(r'\d|[A-ZÄÖÜ]', re.sub(r'\b(?:%s|%s)\b' % (WEEKDAY, MON), '', m['x'], flags=re.I)): l = l[:m.start('x')] + '…' + l[m.end('x'):]
    l = STREET.sub('…', l); l = re.sub(r"\b[A-Z][\w'’.-]+(?: [A-Z][\w'’.-]+){0,2},? [A-Z]{2},? \d{5}(?:-\d{4})?\b", '…', l); return flat(re.sub(r'(?:…[\s,]*)+', '… ', l))


# ---- one page, one offer
ASIDE = re.compile(r"\W*(?:similar (?:items|products|offers)|you (?:may|might) also (?:like|need)|customers (?:also|who)|people also|related (?:items|products)|recommended|sponsored|compare (?:with|to|similar)|frequently bought|(?:often )?bought together|recently viewed|other sellers|more (?:buying|sellers|like)|other (?:offers|shops|buying)|also (?:available|sold) (?:at|by|from)|complete (?:your|the)|pairs well|ähnliche|kunden kauften|andere (?:käufer|verkäufer|angebote|kunden)|wird oft zusammen)\b", re.I)
TALK = re.compile(r"\W*(?:(?:customer |verified |top |all )?(?:reviews?|ratings?)(?: \(?[\d,.]+\)?)?|ratings? (?:and|&) reviews?|(?:customer )?(?:questions?|q ?& ?a)\b.*|accessories|add-?ons|zubehör|(?:kunden)?(?:bewertungen|rezensionen)|price history|used (?:and|&) (?:refurbished|open box)\b.*)\W*", re.I)
RATED = re.compile(r'\b(?:stars?|reviews?|ratings?|sku|item (?:no|number|#)|model (?:no|number)|ean|upc|artikel\w*|share|wish ?list|best ?seller|sterne|bewertungen|(?:bestell|art|artikel|order|cat|catalogue|item|teile)[.-]? ?(?:nr|no|number|nummer))\b', re.I)
PRICED = re.compile(r'\b(?:price|preis\w*|prix|precio|prezzo|now|jetzt|today|heute|sale|buy|costs?|kostet|new|neu\w*|each)\b', re.I)
PLAIN = set('''full outright cash whole price preis verkaufspreis einzelpreis stückpreis aktueller angebotspreis prix precio prezzo sale special current currently today todays today's now jetzt nur only just our your my buy buying new neu neue neuer brand it this for at each ea item items pair unit units stück cost costs kosten kostet is are be sub total subtotal sub-total deal offer angebot aktuell the a an to add
    cart basket bag in stock qty quantity final you pay online web inc incl here order shop of day limited time great low lowest top best one per piece kaufen sofort heute warenkorb den zum der die das ist and und or usd eur gbp cad aud nzd us ca au dollars euro euros pounds condition zustand color colour farbe product purchase checkout price: headphones'''.split())
TAXWORD = re.compile(r"\b(?:incl\w*\.?|inkl\w*\.?|excl\w*\.?|exkl\.?|ex\.?|plus|zzgl\.?|ohne|before|after|with|without|mit|and|der|all|gesetzl\w*\.?|sales|applicable|\+)?\s*(?:\d+ ?% ?)?(?:tax(?:es)?|vat|gst|hst|mwst\.?|ust\.?|steuern?|iva|tva|ttc|ht)\b(?:\s*(?:is |are )?(?:included|inclusive|inkl\w*|excluded|extra|not included|calculated at checkout|added at checkout))?", re.I)
NOTAX_ = re.compile(r"\b(?:netto(?:preis)?|net price|hors taxes?|ht|sin iva|iva no incluido|iva esclusa)\b|\+ ?(?:vat|tax|mwst)\b|\bexclud\w* (?:of )?(?:all )?(?:vat|tax\w*|gst)\b", re.I)
untaxed = lambda l: bool(NOTAX_.search(l) or (m := E['NOTAX'].search(l)) and not re.fullmatch(r'sub-?total', m[0], re.I))


def maker(want, title=''):
    """The brand of the thing in question, '' if the wish does not name one that is known."""
    ws = [w.casefold() for w in re.findall(r"[^\W_][\w'’+&.-]*", want['thing'])]; known = next((w for w in ws if w in BRANDS), '')
    if known or not want['models']: return known
    hit = next((i for i in MODEL.finditer(title) if key(i[0]) in want['models']), None); before = re.findall(r'[^\W\d_][\w-]+', title[:hit.start()]) if hit else []
    return next((w.casefold() for w in reversed(before) if w.casefold() in BRANDS), before[-1].casefold() if before and before[-1][0].isupper() and before[-1].casefold() not in KINDS else '')


def headline(title, lines, want):
    """The line where the page begins to speak of the thing itself. What stands above it is the menu and the banners of the shop."""
    words = set(re.findall(r'\w+', re.split(r'\s\|\s', title)[0].casefold()))
    for n, l in enumerate(lines[:150]):
        mine = bool(set(models(l)) & set(want['models'])) if want['models'] else alike(want['thing'], l, [])[0] is True
        if not mine or len(l) > 200: continue
        own = re.findall(r'\w+', l.casefold())
        if (sum(w in words for w in own) >= .6 * len(own) or not (models(title) or alike(want['thing'], title, [])[0])) and (not n or any(moneys(x) for x in lines[n:])): return n
    return 0


def priced(l, m, above):
    """Each amount of a line with the words that belong to it: [(value, words, what stands before it, whether the words are from the line above)]. A figure on a line of its own belongs to the line above it, if that is no statement of its own."""
    letters = lambda t: re.search(r'[^\W\d_]{2}', re.sub(r'\b(?:%s)\b' % '|'.join(E['CODES']), '', t))
    done = lambda a: re.search(r':\s*\S|[.!?]$|%|\d[.,]\d (?:out of|of|von|/) ?5\b', a) or any(r.search(a) for r in (FREESHIP, THERE, GONE, SOLD, RIGHT, WRONG, HERE, RETURNS, RATED, E['TAX'], NEW)) or ARRIVES.search(a) and DATE.search(a) or moneys(a)
    lead = '' if not above or done(above) else above
    trim = lambda r: re.sub(r'(?:\bplus|\+|&|\band|\bzzgl\.?|\bexcl\w*\.?|\bohne)\s*(?:shipping|delivery|postage|versand\w*|lieferung)\b', ' ', r, flags=re.I)
    if len({x[:2] for x in m}) == 1:
        left, right = l[:l.find(m[0][2])], l[l.rfind(m[-1][2]) + len(m[-1][2]):]; label = flat(left + ' ' + trim(right))
        return [(m[0][:2], label, left, False)] if letters(label) else [(m[0][:2], lead, lead + ' ' + left, bool(lead))]
    out, at = [], 0
    for n, (c, x, w) in enumerate(m):
        i = l.find(w, at); left = l[at:i]; at = i + len(w); right = trim(l[at:]) if n == len(m) - 1 else ''; label = flat(left + ' ' + right)
        nxt = l[at:l.find(m[n + 1][2], at)] if n < len(m) - 1 else ''
        if re.fullmatch(r'\s*(?:-|–|—|to|bis|/)?\s*', nxt) and nxt.strip() not in ('', '/') or n and re.fullmatch(r'\s*(?:-|–|—|to|bis)\s*', left): label, left = 'from', 'from '
        elif not letters(label): label = out[-1][1] if n and any(r.search(out[-1][1]) for r in (SHIPS, FAST, AGAIN, MEMBER, PLAN, OLD, SAVES)) else (lead if not n else ''); left = label + ' ' + left
        out.append(((c, x), label, left, not n and not letters(l[:i]) and bool(lead)))
    return out


def sorted_(label, left, line, own, want, around, title):
    """What an amount is, by the words that belong to it: 'price', 'bare' (a figure without words), 'net' … Only words that are known to belong to the price of this thing make it one; everything else is something else.
    own: whether the words stand on the same line. around: the line above. title: of the page."""
    x = flat(re.sub(r'\b(?:per|je|pro) (?:piece|item|unit|pair|stück|einheit)\b', ' ', label, flags=re.I) if re.search(r'\b(?:price|preis)\b', label, re.I) else label)
    if TAXWORD.search(x) and SHIPS.search(x) and not FREESHIP.search(x): x = flat(re.sub(r'^\W+', '', TAXWORD.sub(' ', x)))   # “inkl. MwSt. zzgl. Versand 4,95 €” is what sending costs
    if INSTAL.search(x) and not re.search(r'\b(?:subscri\w*|member\w*|trial|renew\w*|abo)\b', x, re.I) or re.search(r'\bpay\b.*\b(?:today|now)\b', x, re.I): return 'part'
    if AGAIN.search(x) or RATES.search(line if own else x + ' ' + line) and not re.search(r'\btotal\b', x, re.I):
        return 'again' if JOINS.search(x) or re.search(r'\b(?:subscri\w*|renew\w*|auto\w*|\w*trial|recurring|bill\w+|charged|until|unless|cancel|(?:\w+-?)?abo\w*|suscripción|abbonamento|assinatura|repeat|standing)\b', x, re.I) and not NO_AGAIN.search(x) else 'price' if NO_AGAIN.search(x) and re.search(r'one[- ]time', x, re.I) else 'part'
    if PLAN.search(x): return 'plan'
    if LIMITED.search(left) and (FROM.search(left) is None or SHIPS.search(x) or re.search(r'\bfrei|\bfree|frei\b', x, re.I)): return 'other'
    if FROM.search(left): return 'other' if any(r.search(x) for r in (SHIPS, FAST, FEE, SAVES)) or OLD.search(x) and want['condition'] != 'any' else 'from'
    if MEMBER.search(x): return 'memberoff' if SAVES.search(re.sub(r'member\w* (?:price|pay)\w*', '', x, flags=re.I)) else 'member'
    if JOINS.search(x): return 'join'
    if TOTAL.match(x): return 'total'
    if TAXES.match(x) and not (re.match(r'\W*(?:incl|inkl|excl|exkl|plus|zzgl)', x, re.I) and re.search(r'\w', x) and not re.search(r'[^\W\d_]{2}', left)): return 'taxin' if re.search(r'\b(?:included|incl\w*|inkl\w*|enth\w*|contains?|davon|of which)\b', x, re.I) else 'tax'
    y = FREESHIP.sub(' ', x) if not CONDITIONAL.search(x) else x; y = TAXWORD.sub(' ', y); y = re.sub(r'\b(?:one[- ]time (?:purchase|payment|order)|(?:without|no) trade-?in|einmalkauf)\b', ' price ', y, flags=re.I)
    if SHIPS.search(y) or FAST.search(y): return 'other' if RETURNS.search(y) or CONDITIONAL.search(y) else 'shipping'
    if FEE.search(y): return 'other' if RETURNS.search(line) or re.search(r'\b(?:late|cancel\w*|no)\b', y, re.I) else 'fee'
    if RETURNS.search(y) or SAVES.search(y) and not re.search(r'\b(?:sale|deal|now|our|your) price\b|\bprice\b', y, re.I): return 'other'
    if NOT_NOW.search(TAXWORD.sub(' ', left) if re.search(r'[^\W\d_]{2}', left) else y): return 'regular' if re.search(r'\bregular\b', y, re.I) else 'was'
    if OLD.search(y) and want['condition'] != 'any': return 'other'
    near = y if own else y + ' ' + around
    if accessory(y, want) is True or own and around and not moneys(around) and len(around) < 60 and _part.search(around) and not re.search(r'\bincl|\bwith\b|:', around, re.I) and accessory(around, want) is True and not set(models(around)) & set(models(title)): return 'other'
    mine = set(want['models']) | set(models(title)); theirs = {w.casefold() for w in re.findall(r"[^\W_][\w'’+&.-]*", near)} & BRANDS - {w.casefold() for w in re.findall(r"[^\W_][\w'’+&.-]*", title + ' ' + want['thing'])}
    if set(models(near)) - mine or theirs and not re.search(r'\bfor\b|\bmit\b|\bwith\b', near, re.I): return 'other'
    if own and around and not moneys(around) and (set(models(around)) - mine) and not set(models(around)) & mine: return 'other'
    cs = colours(y)
    if want['colour'] and cs and want['colour'] not in cs: return 'other'
    ask, has = variants(want['thing']), variants(y)
    if any(k in has and v[0] not in has[k] for k, v in ask.items()): return 'other'
    known = {w.casefold() for t in (title, want['thing']) for w in re.findall(r'[^\W\d_]+', t)}; odd = [w for w in re.findall(r"[^\W\d_]+(?:['’-][^\W\d_]+)*", y.casefold()) if len(w) > 1 and w not in PLAIN and w not in known and w not in _COLOUR and not all(p in known or p in PLAIN for p in re.split(r"['’-]", w)) and not UNITLIKE.fullmatch('1' + w)]
    if odd: return 'bare' if not own and len(odd) > 3 else 'other'
    return 'price' if PRICED.search(y) else 'bare'


def sent_free(l):
    """Whether a line says without a condition that sending costs nothing. “Free returns. Shipping is calculated later” does not."""
    return bool((FREESHIP.search(l) or SHIPS.search(l) and re.search(r'\b(?:no|without) (?:extra )?(?:cost|charge)\b', l, re.I)) and not CONDITIONAL.search(l) and not RETURNS.search(re.sub(r'\bfree\b.*', '', l, flags=re.I)))


_CORE = re.compile(r'\b(?:subscri\w*|member\w*|trial|renew\w*|auto\w*|recurring|until|unless|abo\w*|mitglied\w*|join\w*|cancel any ?time)\b', re.I)


def recurs(l):
    """Whether a line speaks of something that is charged or sent again, or of joining something: with a price or without one. A price paid in parts is not that, and a letter with news neither."""
    return bool((AGAIN.search(l) or JOINS.search(l)) and not (INSTAL.search(l) and not _CORE.search(l)) and not NO_AGAIN.search(l) and not re.search(r'\bcancel\w*\b[^.;]{0,30}\b(?:before|until) (?:it|your order|the order|dispatch|shipping|shipment)\b', l, re.I))


def both(a, b): return '“%s” and “%s”' % (hide(a)[:60], hide(b)[:60])


def read(text, title, want, now, host='', url='', page=None):
    """What one page offers: dict(name, matches, why, and for each thing that it says: dict(v, q) with the line it stands in). Only what is written there. want: from wanted(). Two statements that contradict each other leave
    the point open, and `torn` keeps both: {what: words}. page: what pages.py gives besides the text: the names of the buttons, what stands in the menu and the foot of the site, and what the shop writes for machines."""
    lines = lines_of(text); out, title = dict(name='', host=host, open=[], extras=[], torn={}), flat(title); home = dollars(lines, host, url)
    put = lambda k, v, q: out.setdefault(k, dict(v=v, q=hide(q)))
    start = headline(title, lines, want); head = [title, *lines[start:start + 12]]
    heads = [l for l in head if models(l) or any(w in l.casefold() for w in words_of(want))]
    more = page or {}; buttons = [c[2] for c in more.get('controls') or () if c[1] == 'button']; every_, edge = _tally(lines), _tally(lines_of(more.get('edge') or '')); ofpage = {l for l in every_ if every_[l] > edge.get(l, 0)}   # ofpage: the lines about what the page shows, not about the site
    # the exact thing: what the headlines name, and not what stands under “similar items”
    found = models(title) or next((m for l in heads if (m := models(l))), [])
    top = next((l for l in ([title] if models(title) else []) + heads), title)
    if want['models']:
        hit = [m for m in found if m in want['models']]; stem = lambda m: re.sub(r'\d+\D*$', '', m)
        if not hit: out['matches'], out['why'] = (False, 'it is the %s' % spelled(top, found[0])) if found else (None, 'the page does not name the exact model')
        elif other := [m for m in found if m not in hit and stem(m) == stem(hit[0]) and not m.startswith(hit[0])]: out['matches'], out['why'] = None, 'the page names the %s as well' % spelled(top, other[0])
        else: out['matches'], out['why'] = True, ''
    else: out['matches'], out['why'], top = alike(want['thing'], title, heads)
    if out['matches'] and (v := variants(want['thing'])):
        seen = variants(title) or variants('\n'.join(l for l in lines[start:start + 40] if not GONE.search(l)))
        for kind, x in v.items():
            x = x[0]
            if x not in seen.get(kind, ()) or len(seen[kind]) > 1: out['matches'], out['why'] = (False, 'it is %s, not %s' % (seen[kind][0], x)) if len(seen.get(kind, ())) == 1 else (None, 'the page does not say that it is %s' % x)
    if out['matches'] and (part := accessory(top, want)) is not False: out['matches'], out['why'] = (False, 'it is a part or an accessory: “%s”' % top[:80]) if part else (None, 'it comes together with something else: “%s”' % top[:80])
    out['title'] = hide(top)[:140]; rows_ = {l for n, l in enumerate(lines) if len(l) < 160 and (models(l) if want['models'] else alike(want['thing'], l, [])[0] is not None) and any(moneys(x) for x in lines[n:n + 3])}
    if len(rows_) > 1 and not (set(models(title)) & set(want['models']) if want['models'] else alike(want['thing'], title, [])[0] is not None):   # a list of several things, and not the page of one
        out.update(matches=out['matches'] and None, why=out['why'] or 'the page lists several things', unclear='which of its offers is meant', name=shop(title, host)); return out
    after = next((n for n, l in enumerate(lines) if n > start and (ASIDE.match(l) and len(l.split()) < 9 or TALK.fullmatch(l) and any(moneys(x) for x in lines[start:n]))), len(lines))
    for l in lines[:start]:   # of the head of the shop only what holds for every order
        if f := freefrom(l, home): out.setdefault('freefrom', dict(v=f[0], over=f[1], q=hide(l)))
        if not moneys(l):
            if sent_free(l) and re.search(r'\b(?:all|every|any) orders?\b|\beverything\b', l, re.I): out['headfree'] = l
            if RETURNS.search(l) and re.search(r'\d+ ?-?(?:days?|tage)|\bfree\b', l, re.I) and len(l) < 120: out['headback'] = l
    lines = lines[start:after]; sums, sent, states, last = [], [], dict(condition=[], right=[], stock=[], tax=[], fee=[], total=[], colour=[]), None
    decimals = any(re.search(r'\d[.,]\d\d$', re.sub(r'\D+$', '', w)) for l in lines for _, _, w in moneys(l)); every = {(c, x) for l in lines for c, x, _ in moneys(l)}
    def way(l, n, **is_):
        """A way to be sent: “express” and “standard” are kept apart, each with its own price and day."""
        nonlocal last
        f = FAST.search(l); k = re.sub(r'\W', ' ', f[0].casefold()) if f else 'standard' if SLOW.search(l) and (SHIPS.search(l) or ARRIVES.search(l)) else ''
        if k: last = (k, n)
        elif last and n - last[1] < 3 and not any(s['k'] == last[0] and set(is_) & set(s) for s in sent): k = last[0]
        sent.append(dict(k=k, **is_))
    for n, l in enumerate(lines):
        m = amounts(l, home); above = lines[n - 1] if n else ''; top_ = above if n and not sums and len(above) < 160 and not moneys(above) and not accessory(above, want) and (set(models(above)) & set(want['models']) if want['models'] else alike(want['thing'], above, [])[0]) and not (want['condition'] != 'any' and OLD.search(above)) else None; below = lines[n + 1] if n + 1 < len(lines) and not moneys(lines[n + 1]) and len(lines[n + 1]) < 50 else ''
        if f := freefrom(l, home): out.setdefault('freefrom', dict(v=f[0], over=f[1], q=hide(l))); m = [x for x in m if x[:2] != f[0]]
        for v, label, left, up in priced(l, m, above) if m else ():
            if up and top_ is not None and not (want['colour'] and (cs := colours(above)) and want['colour'] not in cs) and not SHIPS.search(left[len(above):]): label = left = ''   # the figure under the name of the thing: the name is not what it is about
            q = above + ' ' + l if up else l; tail = below if re.match(r'\W*(?:/|per |a |every |pro |im )\s*(?:mo\b|month|week|year|monat)|\W*(?:monthly|monatlich)\b', below, re.I) else ''; k = 'part' if tail else sorted_(label, left, l, not up, want, above, title); mark = '' if untaxed(below) and len(below) < 40 else None
            w = next(w for c, x, w in m if (c, x) == v)
            if k == 'again': out['extras'].append(dict(kind='again', v=v, q=hide(q), put=bool(PUT_IN.search(l)) and not NO_AGAIN.search(l)))
            elif k in ('plan', 'join'): out['extras'].append(dict(kind=k, v=v, q=hide(q), put=bool(PUT_IN.search(l + ' ' + (above if up else '')))))
            elif k in ('member', 'memberoff'):
                gone, until = expired(l, below, now)
                if gone: out['expired'] = dict(v=v, q=hide(q), until=hide(until))
                else: put(k, v, q)
                if JOINS.search(label) and not re.search(r'\bas a member\b', label, re.I): out['joins'] = hide(q)
            elif k == 'total' and v[1]: states['total'].append((v, q, not untaxed(l)))
            elif k in ('tax', 'fee'): states[k].append((v, q))
            elif k == 'taxin': out['taxin'] = hide(q)
            elif k == 'shipping': way(label if up else l, n, cost=v, cq=q)
            elif k in ('price', 'bare', 'from', 'regular') and v[1]:
                digits = re.sub(r'\D', '', w); lost = PLACES.get(v[0], 2) == 2 and (digits == max(re.findall(r'\d+', w), key=len) and (len(digits) > 4 or len(digits) == 4 and decimals and k != 'from') or bool(re.fullmatch(r'[$£]\s?\d{1,3}(?: \d{3})+', w)))   # raised cents run into the figure
                if lost and (v[0], v[1] // 100) in every: continue
                sums.append(dict(k='lost' if lost else k, v=v, q=q, n=n, net=untaxed(l) or mark == '', gross=bool(E['TAX'].search(l) or E['TAX'].search(below)), colour=colours(label)))
                if FREESHIP.search(l) and not CONDITIONAL.search(l): way(l, n, cost=(v[0], 0), cq=l)
        if re.search(r'\bprices?\b[^.]{0,20}', l, re.I) and not m: out.update({'taxin': l} if E['TAX'].search(l) else {'taxout': l} if untaxed(l) else {})
        if not m:
            if sent_free(l): way(l, n, cost=(None, 0), cq=l)
            if (AGAIN.search(l) and not INSTAL.search(l) or JOINS.search(l) or PLAN.search(l)) and PUT_IN.search(l) and not NO_AGAIN.search(l): out['extras'].append(dict(kind='plan' if PLAN.search(l) and not AGAIN.search(l) else 'again', v=None, q=hide(l), put=True))
            if JOINS.search(l) and re.search(r'\bmember\w*|\brequire\w*', l, re.I): out.setdefault('joins', hide(l))
        elif JOINS.search(l) and re.search(r'\brequire\w*|\bneed', l, re.I): out.setdefault('joins', hide(l))
        # its condition. A menu word is no statement, and what is said of another offer neither
        c = CONDITION.match(l); c = c['v'] or below if c and not (m and c['v']) else re.match(r'\W*(?:condition|zustand)\W*$', above, re.I) and l
        if l not in ofpage: pass
        elif c:
            if OLD.search(c) or GRADES.match(c): states['condition'].append(('not new', l if c in l else l + ' ' + c))
            elif ASNEW.match(c): states['condition'].append(('new', l if c in l else l + ' ' + c))
        elif not m and (o := OLD.search(l)) and not service(l) and not re.search(r"\b(?:never|not|un|nicht|nie)\W*(?:been )?$", l[:o.start()], re.I) and not re.search(r'\b(?:shop|see|also|other|from|compare|buy|sell|trade|commonly|widely|can be|often)\b.*\b(?:used|refurbished|renewed|open|second)|\bused (?:by|for|to|in|with|and)\b', l, re.I) and (n < 14 and len(l) < 90 or re.search(r'\b(?:this|the) (?:item|product|unit|pair|device)\b', l, re.I)): states['condition'].append(('not new', l))
        elif isnew(l) and not m: states['condition'].append(('new', l))
        if (s := SOLD.search(l)) and not re.match(r'(?:a |an |the )?(?:third[- ]party|marketplace|other|independent)\b', s['n'], re.I): put('seller', hide(s['n'].strip(' .')), l)
        if (WRONG.search(l) or RIGHT.search(l)) and not ASIF.search(l):
            if WRONG.search(l): states['right'].append((False, l))
            else:
                named_ = {w.casefold() for w in re.findall(r"[^\W_][\w'’+&.]*", l)}; b = maker(want, title)
                if b and b in named_: states['right'].append((True, l))
                else: out.setdefault('dealer', hide(l))
        if (c := re.match(r'\W*(?:selected )?(?:colou?r|farbe|finish)\s*[:\-–]\s*(.+)', l, re.I)) and (cs := colours(c[1])): states['colour'].append((cs, l))
        if HERE.search(l) and not re.search(r'\b(?:unavailable|not available|no pickup|not (?:offered|possible))\b', l, re.I):
            if not RETURNS.search(l): d, _ = latest(l, now); put('pickup', d.isoformat() if d and d >= now.date() else now.date().isoformat() if not d and re.search(r'\b(?:today|now|ready in|within)\b', l, re.I) and not re.search(r'\b(?:days?|weeks?)\b', l, re.I) else '', l)
        elif ARRIVES.search(l) and not RETURNS.search(l):
            d, worked, q = promise(l, now)
            if d and 0 <= (d - now.date()).days < 200: way(l, n, day=d.isoformat(), dq=hide(q), worked=worked)
        if (GONE.search(l) or THERE.search(l)) and (len(l) < 120 or any(on or len(x.split()) < 9 for x, on in aimed(l) if GONE.search(x) or THERE.search(x))) and not HERE.search(l) and not re.search(r'\b(?:in (?:our |the |your )?stores?|deliver\w* (?:is |currently )*un|most|some|select(?:ed)?) ?', re.sub(r'\bstore\b.*\bstock\b', 'in store', l) if re.search(r'\bstore\b', l) else l, re.I):
            cs, own = colours(l), variants(l); ask = variants(want['thing'])
            if not (want['colour'] and cs and want['colour'] not in cs or any(k in own and x[0] not in own[k] for k, x in ask.items())): states['stock'].append((not GONE.search(l), l, bool(want['colour'] and want['colour'] in cs and not models(l))))
        if RETURNS.search(l) and len(l) < 220 and (re.search(r'\d+ ?-?(?:days?|tage)|\bfree\b|\bfinal\b|\bno\b|\bfee\b', l, re.I)): put('returns', hide(l)[:160], l)
    # which of the amounts is the price
    pick = lambda *ks: [s for s in sums if s['k'] in ks]; strong, plain = pick('price'), pick('bare'); full = [s for s in strong + plain if not s['net']]
    if any(s['net'] for s in strong + plain) and full and not {s['v'] for s in full} & {s['v'] for s in strong + plain if s['net']}: strong, plain = [s for s in strong if not s['net']], [s for s in plain if not s['net']]
    if len(gross := {s['v'] for s in strong + plain if s['gross']}) == 1 and len({s['v'] for s in strong}) > 1: strong = [s for s in strong if s['v'] in gross]
    if want['colour'] and any(want['colour'] in s['colour'] for s in strong + plain): strong = [s for s in strong + plain if want['colour'] in s['colour']]; plain = []; states['colour'].append(([want['colour']], strong[0]['q']))
    if len({s['v'] for s in strong}) == 1: plain = [s for s in plain if s['v'] != strong[0]['v'] and not (s['v'][0] == strong[0]['v'][0] and s['v'][1] > strong[0]['v'][1] and any(abs(s['n'] - x['n']) < 2 for x in strong))]   # a higher figure right beside it is the old price
    if not strong and not plain and len({s['v'] for s in pick('regular')}) == 1 and not SAVES.search(' '.join(lines[:20])): strong = pick('regular')
    seen = list(dict.fromkeys(s['v'] for s in strong + plain)); best = (strong or plain or [None])[0]
    if lost := pick('lost'): out['unclear'] = 'how “%s” is meant' % hide(lost[0]['q'])[:60] if not seen else 'which of its prices counts'
    elif len(seen) > 1: out['unclear'] = 'which of its prices counts, %s' % ' or '.join(said(v) for v in seen[:3])
    elif best: put('price', best['v'], best['q']); out['net'] = best['net'] or any(s['net'] and s['v'] == best['v'] for s in sums)
    elif from_ := pick('from'): out['unclear'] = 'its price: the page only says “%s”' % hide(from_[0]['q'])[:60]
    one = lambda k: list(dict.fromkeys(x[0] for x in states[k]))
    if len(one('total')) == 1:
        v, q, whole = states['total'][0]
        if not out.get('price') or v[0] == out['price']['v'][0] and v[1] >= out['price']['v'][1]: put('total', v, q); out['total']['parts'] = whole
        else: out['torn']['total'] = both(q, out['price']['q'])
    elif one('total'): out['torn']['total'] = both(states['total'][0][1], states['total'][-1][1])
    if len(one('tax')) == 1: put('tax', *states['tax'][0])
    elif one('tax'): out['torn']['tax'] = both(states['tax'][0][1], next(q for v, q in states['tax'] if v != states['tax'][0][0]))
    if fees := list(dict.fromkeys(states['fee'])): put('fee', *fees[0]); out['fees'] = [dict(v=v, q=hide(q)) for v, q in fees]
    for k in ('condition', 'right'):
        if k == 'condition' and (OLD.search(title) or OLD.search(top)): states[k].insert(0, ('not new', title if OLD.search(title) else top))
        if len(one(k)) == 1: put(k, *states[k][0])
        elif one(k): out['torn'][k] = both(states[k][0][1], next(q for v, q in states[k] if v != states[k][0][0]))
    stock = [s for s in states['stock'] if s[2]] or states['stock']
    if len({s[0] for s in stock}) == 1: put('stock', *stock[0][:2])
    elif stock: out['torn']['stock'] = both(stock[0][1], next(s[1] for s in stock if s[0] != stock[0][0]))
    tops = colours(re.split(r'\s\|\s', top)[0]) or next((c for l in lines[:2] if len(l) < 160 and (models(l) and set(models(l)) <= set(want['models']) if want['models'] else alike(want['thing'], l, [])[0]) and (c := colours(l))), []); said_ = list(dict.fromkeys(c for cs, _ in states['colour'] for c in cs)) + [c for c in tops if len(tops) == 1 and states['colour'] and c not in states['colour'][0][0]]
    if said_: out['colour'] = dict(v=list(dict.fromkeys(said_)), q=hide(states['colour'][0][1]))
    elif len(tops) == 1: out['colour'] = dict(v=tops, q=hide(top))
    if 'headback' in out: put('returns', hide(out['headback'])[:160], out['headback'])
    if 'headfree' in out and not any('cost' in s for s in sent): sent.append(dict(k='', cost=(None, 0), cq=out['headfree']))
    out.pop('headfree', None); out.pop('headback', None); out['sent'] = ways(sent, LEAVES.search('\n'.join(l for l in lines if DATE.search(l))) is not None)
    out['name'] = (out.get('seller') or {}).get('v') or shop(title, host)
    if want['condition'] == 'new' and out['matches'] and not out['torn'].get('condition') and (out.get('condition') or {}).get('v') != 'not new':
        about = [l for l in told_of(text) if l in ofpage]; seller = (out.get('seller') or {}).get('v', ''); shop_ = shop(title, host); is_ = declared(more.get('offers') or (), want)
        here = [l for l in about if l in set(lines)]; doubt = handed([l for l in here if not moneys(l)], title, host, seller, shop_, True) or unplaced(here)
        if out.get('condition') or is_ == 'new':   # somebody says that it is new. A line that tells otherwise leaves it open
            if doubt or is_ not in ('', 'new'): out['torn']['condition'] = both(out.pop('condition')['q'] if out.get('condition') else MACHINE % 'New', doubt or MACHINE % is_.capitalize())
            elif not out.get('condition'): put('condition', 'new', MACHINE % 'New')
        elif is_ and is_ != 'both': put('condition', 'not new', MACHINE % is_.capitalize())
        elif is_ or doubt or (doubt := handed([*about, *buttons], title, host, seller, shop_)): out['unsaid'] = False; out['sign'] = doubt or 'itemCondition'
        else: out['unsaid'] = any(BUTTON.search(l) for l in [*ofpage, *buttons])   # an ordinary page of a shop. That it speaks of no used thing is all that can be said
    return chosen(out, want)


PLACES = E['PLACES']
BUTTON = re.compile(r"\b(?:add (?:it )?to (?:your |my |the |shopping )?(?:cart|basket|bag|trolley)|buy now|in den (?:warenkorb|einkaufswagen|korb)|(?:jetzt|direkt|sofort) (?:kaufen|bestellen)|ajouter au panier|añadir (?:al carrito|a la cesta)|aggiungi al carrello|in winkelwagen)\b", re.I)
_VERB = r"(?:can be|be|been|are|is|commonly|widely|often|never|not|i|we|you|they|have|has|had|when|get)"
HAND = re.compile(re.sub(r'\n\s*', '', r"""\b(?:refurb\w*|renewed|recertified|reconditioned|remanufactured|refreshed|open(?:ed)?[- ]box|box (?:was )?(?:opened|damaged)|pre[- ]?(?:owned|loved)|second[- ]?hand|like[- ]new|as[- ]new|near[- ]?mint|mint condition|nearly new|ex[- ]?(?:display|demo|rental)|display (?:model|item|unit)|demo(?:nstration)? (?:unit|model|item)|floor model|returned item|customer returns?|for parts(?! (?:and|&) labou?r)|as[- ]is|b[- ](?:stock|ware|grade)|bstock|bware|grade [abc]
    |scratche[sd]|scratch(?:es)? (?:on|and)|scuff\w*|dent(?:s|ed)|cosmetic (?:wear|damage|flaws?|marks?|condition)|blemish\w*|wear and tear|signs? of (?:use|wear)|light wear|tested and working|works perfectly|fully functional|(?:no|without|missing) (?:the )?(?:original )?(?:box|packaging)|factory seconds?|used|(?:very |fairly )?good condition|excellent condition|fair condition
    |bids?|bidding|auctions?|buy it now|(?:or )?best offer|make (?:an|us an|your) offer|contact (?:the )?seller|message (?:the )?seller|private (?:seller|sale|listing)|posted (?:\d+|yesterday|today)|classifieds?|market ?place|third[- ]party sellers?|(?:other|more|verified|individual|top[- ]rated) sellers?|seller(?:['’]s)? (?:rating|feedback|info\w*)|positive feedback|local pick-?up only
    |(?:inspected|cleaned|serviced|repaired|overhauled|unboxed|opened once|tried on|worn (?:once|twice)|(?:hardly|barely|gently|lightly|rarely) (?:used|worn)|previously owned|previous owner|battery health|salvage|liquidation|unclaimed|surplus|(?:30|60|90)[- ]day warranty)|\d+(?:[.,]\d+)? ?% positiv\w*|certified (?!retailer|dealer|organic|partner|by|for|reseller|seller|store)\w*
    |\w*retoure|gereinigt|gewartet|repariert\w*|instand ?gesetzt|(?:ge|über)prüft|getestet|ausgepackt|anprobiert|(?:kaum|selten|wenig|einmal) (?:benutzt|getragen|genutzt|geöffnet)|akku(?:zustand|kapazität)|einzelstück\w*|restposten|vorbesitzer|sonstige
    |(?:slight|small|minor|light|some|few|visible|tiny|faint|normal) (?:\w+ )?(?:marks?|traces?|flaws?|defects?|imperfections?|damages?|wear|dings?|stains?|scuffs?|scratch(?:es)?|signs)|marks on|worn|wear on|faded|discolou?r\w*|yellowed
    |returned (?:by|from|to us|once)|(?:shop|store) window|window (?:piece|model|display)|showroom|show ?piece|last one from|(?:house|estate) (?:clearance|sale)|bankrupt\w*|insolvency|pawn\w*|lost property|(?:end of|off|ex) ?-?lease|ex[- ]\w+ (?:stock|unit|device)|rental|loaner|review (?:unit|sample)|test (?:unit|device)|overstock returns?
    |(?:second|2nd|another|new) (?:life|chance|home|owner|use)|pre[- ](?:enjoyed|tested|worn|used|played|read)|\d+ (?:years?|months?) old|(?:i|we) (?:bought|purchased|got|am selling|are selling)|(?:selling|sell) my|my old|no longer need(?:ed)?|unwanted gift
    |(?:headphones?|device|unit|item|body|console|phone|handset|set) only|no (?:accessories|charger|box|manual|warranty|packaging)|(?:box|charger|cable|manual|accessories|cap|parts?) (?:is |are |not )?(?:missing|included separately)|missing (?:box|charger|cable|manual|accessories|cap|parts?)|incomplete|without (?:accessories|charger|box|manual)
    |checked by|(?:fully|function|bench|lab)[- ]?tested by us|passed (?:all|our)|our technicians?|saniti[sz]ed|disinfected|\bconditions?(?= report| notes?)|(?:in|top|great|perfect|overall|used|cosmetic|physical|working) condition
    |(?:leichte|kleine|kleinere|minimale|geringe|optische|sichtbare|normale|wenige|übliche)[nrs]? (?:\w+ )?(?:spuren|macken?|mängel|dellen?|fehler|schäden|kratzer|abnutzung\w*|flecken|makel)|spuren|macken|abnutzung\w*|abgenutzt|vergilbt|makel|delle[n]?|\w*haushaltsauflösung|wohnungsauflösung|geschäftsauflösung|aus (?:dem )?nachlass|insolvenz\w*|pfand(?:haus|leihe)|fund(?:stück\w*|büro|grube)|leasing\w*|miet(?:gerät|rück\w*)|leih(?:gerät|weise)|test(?:gerät|modell|muster)|schaufenster\w*|musterstück|muster(?:gerät)
    |traded in|(?:lightly|well|much|gently) loved|(?:was|were|been|wurden?) (?:replaced|ersetzt|exchanged|getauscht)|actual (?:item|product|unit|photos?)|years? of age|schönheitsfehler\w*|einzelteil|schnäppchen-?ecke|siehe fotos|originalfotos
    |second life|zweites? leben|zweite chance|neues zuhause|\d+ (?:jahre|monate) alt|baujahr|ich (?:habe|verkaufe)|wir haben (?:ihn|sie|es|diese\w*|das \w+|den \w+) (?:\w+ ){0,4}(?:gekauft|benutzt|genutzt|getestet|geprüft|gereinigt|übernommen|aufgekauft|erworben|bekommen|verwendet|getragen|gehört|ausprobiert)|wir verkaufen unse\w*|verkaufe (?:mein\w*|hier)|mein\w* alte\w*|nicht mehr (?:benötigt|gebraucht)|fehlkauf|geschenkt bekommen|nur (?:das |die |der )?(?:gerät|kopfhörer|kopfteil)|ohne (?:zubehör|ladegerät|karton|verpackung|garantie|rechnung|anleitung)|(?:kabel|zubehör|ladegerät|ovp|anleitung) fehlt|unvollständig|unsere[nr]? techniker\w*|desinfiziert|hygienisch|in \w+ zustand
    |gebraucht\w*|generalüberholt\w*|(?:auf|wieder)(?:be|ge)?arbeitet\w*|aufbereitet\w*|überholt\w*|neuwertig\w*|wie neu|zweite wahl|2\. ?wahl|zweithand|secondhand|vorführ\w*|ausstellungs\w*|aussteller|retouren?(?:ware|artikel|gerät)\w*|aus retouren?|kundenrück\w*|\w*rückläufer\w*|(?:verpackung|karton|ovp|box|schachtel)\W+(?:\w+\W+){0,3}(?:geöffnet|beschädigt|fehlt)|geöffnete\w*|ohne (?:ovp|originalverpackung)|kratzer\w*|gebrauchsspuren|leicht defekt|bastler\w*|(?:voll )?funktionsfähig|funktioniert (?:einwandfrei|tadellos|super)|(?:sehr )?guter zustand
    |gebote?|auktion\w*|versteiger\w*|sofort-kauf(?:en)?|preisvorschlag|vb|verhandlungsbasis|privat(?:verkauf|anbieter|person)|von privat|anbieter kontaktieren|nachricht (?:schreiben|an)|kleinanzeigen?|marktplatz\w*|dritt(?:anbieter|händler)\w*|(?:andere|weitere|gewerbliche|private)\w* (?:ver)?käufer|verkäuferbewertung\w*
    |reconditionné\w*|d['’]occasion|enchères?|reacondicionad\w*|segunda mano|subasta|ricondizionat\w*|usat[oa]|usad[oa]|seconda mano|asta)\b"""), re.I)
WEAK = re.compile(r'(?:scratch|scuff|dent|mark|sign|wear|worn|faded|window|shop w|store w|display|showroom|rental|loaner|leih|miet|test|spuren|kratzer|repair|repar|serviced|gewartet|clean|gereinigt|inspect|geprüft|überprüft|surplus|restposten|sonstige|light|small|some|few|minor|visible|leichte|kleine|leasing|schaufenster|last one|no |without|ohne |missing|new |neues? |second |zweite)', re.I)   # words that a shop also uses when it tells of other things
STALLS = re.compile(r"(?:^|\.)(?:ebay\w*|kleinanzeigen|craigslist|facebook|vinted|backmarket|rebuy|swappa|refurbed|mercari|poshmark|offerup|gumtree|etsy|depop|catawiki|quoka|shpock|willhaben|leboncoin|wallapop|subito|marktplaats|stockx|reverb|aliexpress|temu)\.", re.I)   # places where people and strangers sell


MACHINE = 'itemCondition: %sCondition'   # as it stands in the page, for machines
_PIECE = r"(?:battery|cushions?|(?:ear ?)?pads?|(?:head)?band|cable|cord|strap|lid|filter|charger|case|screen|glass|hinge|parts?|look|design|akku|(?:ohr)?polster|bügel|kabel|band|deckel|filter|ladegerät|etui|hülle|display|glas|scharnier|teile?|optik|farbe)"
ASNEW = re.compile(r"\W*(?:100 ?% |absolutely |completely |factory |fabrik|nagel|brand(?:[- ]|(?=neu)))?(?:new|neu(?:ware)?|unused|unbenutzt)\b(?=\W*(?:$|(?:and |und |, ?|& )?(?:never|unused|unopened|sealed|boxed|unbenutzt|ungeöffnet|ungetragen|unworn|original\w*|ovp|verpackt|factory|noch nie|in (?:the |der |its )?(?:sealed |original\w* )?(?:box|packag\w*|ovp|verpackung|folie)|(?:with|mit) (?:tags?|etikett|rechnung|ovp|full warranty|garantie|(?:voller |full )?\w*garantie))\b)|\s*[,.;|(–-](?!\W*(?:other|open|sonstige|geöffnet)))", re.I)
NOTQUITE = re.compile(r"\b(?:like|as|as good as|almost|nearly|near|practically|virtually|looks?|feels?|than|not|wie|so gut wie|fast|quasi|nahezu|beinahe|praktisch|nicht|kein\w*|statt|instead of|was|war|when|als)\W*$", re.I)
_tally = lambda ls: {l: ls.count(l) for l in ls} if len(ls) < 400 else _counted(ls)
def _counted(ls):
    out = {}
    for l in ls: out[l] = out.get(l, 0) + 1
    return out


def isnew(l):
    """Whether a short line says that the thing itself is new, and not that it is as good as new or that a part of it is."""
    m = NEW.search(l) or re.match(r'\W*(?:brandneu|nagelneu|100 ?% (?:new|neu)|neu (?:und|&|,) ?(?:original\w*|ovp|ungeöffnet|unbenutzt|verpackt))\b(?=\W*$|\W*(?:und|&|,|in)?\W*(?:original\w*|ovp|ungeöffnet|unbenutzt|verpackt)\b)', l, re.I)
    return bool(m) and len(l.split()) < 9 and not NOTQUITE.search(l[:m.start()]) and not re.search(r'\b%s\b' % _PIECE, l, re.I) and not re.search(r'\bbrand[- ]new (?!sealed|in|and|condition|with)\w', l, re.I)


def told_of(text):
    """The lines without what customers write under a headline of their own."""
    raws = str(text).split('\n'); out, talk = [], False; heads = re.search(r'^#', str(text), re.M)   # where a page has headlines, a word in its menu does not begin a part
    for n, raw in enumerate(raws):
        l = flat(raw); bare = re.sub(r'^#+ ', '', l)
        if (l.startswith('#') or not heads) and (TALK.fullmatch(bare) and re.search(r'review|rating|bewertung|rezension|question|q ?& ?a', bare, re.I) or re.match(r'\W*(?:what (?:our |other )?customers (?:say|think)|customer (?:voices|opinions)|das sagen (?:unsere )?kunden|kundenstimmen|kundenmeinungen)', bare, re.I)): talk = True
        elif l.startswith('#') and talk: talk = any(SIGNED.search(flat(x)) for x in raws[n + 1:next((k for k in range(n + 1, len(raws)) if raws[k].startswith('#')), len(raws))])   # the headline of one more review
        if not talk and not SIGNED.search(l): out.append(raw)
    return lines_of('\n'.join(out))


def declared(offers, want):
    """What the shop writes for machines about the condition of the thing that is wanted: 'new', 'used', 'refurbished', 'damaged', 'both' if it is not one and the same, or ''. A name of something else does not count."""
    mine = {c for n, c in offers if (set(models(n)) & set(want['models']) if want['models'] else alike(want['thing'], n, [])[0]) and accessory(n, want) is False} or ({c for n, c in offers} if offers and not any(n for n, c in offers) else set())
    return '' if not mine else mine.pop() if len(mine) == 1 else 'both'


# A sentence that tells where the thing comes from, what it went through or how it is now. What it means is not guessed: beside “new” it leaves the point open, and else it is quoted
_BORN = r"(?:re)?(?:design|develop|engineer|craft|creat|tun|found|establish|introduc|launch|releas|invent|inspir|improv|optimi[sz]|updat|recogni[sz]|honou?r|featur|nam|vot|rat|award|reduc|calibrat|perfect|announc|unveil|manufactur|assembl|produc|chosen|made|built|born|shaped|conceiv|fine-tun|test(?:ed)? (?:in|by) (?:the )?(?:lab|press))\w*"
_WARD = r"\w*(?:entwickel|gegründ|konzip|entworf|gestalt|überarbeit|ausgezeichn|verbesser|optimier|hergestell|gebaut|gefertig|abgestimm|gebor|vorgestell|eingeführ|gewähl|reduzier|geschaff|produzier|erfund|verkleiner|erweiter|angepass|gekürt|prämier|benann)\w*"
_FIRM = r"(?:we|our (?:shop|store|team|company|family|business|service)|sony|the (?:company|brand|firm|maker|manufacturer|series|line|name)|wir|unser\w* (?:shop|laden|team|haus|geschäft|service|familie\w*|unternehmen)|die (?:marke|firma|serie|reihe)|das (?:unternehmen|haus))\b"
TALE = re.compile(r"""\b(?:(?:(?:came|arrived|reached us|got here|returned|went|handed)\b[^.;]{0,24}\b(?:from|out of|off|to us|back|via|through|in with)|comes?\b[^.;]{0,24}\b(?:from|out of|off|to us|back))\b(?! (?:the )?(?:maker|manufacturer|factory|brand|box|sony|house of)\b)
    |from (?:an?|one|our own|my|his|her|someone|somebody|private)\b(?! (?:\w+ )?(?:distance|charge|\w*charge|range|variety|usb\w*|phone|computer|laptop|source|brand|manufacturer|maker|company|family|team|warehouse|selection|choice|store|shop|button|menu|app|trusted|leading|authori[sz]ed)\b)
    |(?:was|were|has been|have been|had been|been)\b(?! (?:\w+ly )?%(born)s)(?! (?:\w+ )?(?:making|building|shaping|creating|developing|designing|serving|selling|setting|offering|supplying))|(?:has|have|had) (?:already |only |just |since )?(?:seen|done|spent|lived|served|stood|sat|lain|travel\w*|flown|belonged|gone|had|heard|played|worked|earned|kept)\b|(?:spent|lived|stood|sat|lay|served|belonged|saw|flew|travel(?:l)?ed|kept|left (?!in stock\b)(?=\w)|bought|purchased|owned|stored|borrowed|lent|loaned|swapped|exchanged|removed|taken|handled|demonstrated|auditioned|listened to|tried)\b
    |(?:it|they|pair|item|headphones|set|unit|article|headband|case|cups?|cushions?|finish|surface|box|packaging)\b[^.;]{0,16}\b(?:shows?|bears?|carr(?:y|ies)|looks?|sounds? as|works? as)\b|still (?:works?|does|sounds?|plays?|holds?|looks?|charges?|good|great|fine|going|strong|under|in (?:good|great|its|the))\b|as (?:it|they|you) (?:should|would)|sold as|as (?:seen|described|pictured|photographed)
    |(?:first|last|original|previous|former|one|careful) (?:\w+ )?(?:owner|listener|user|keeper|buyer|home|life)|(?:its|their) (?:age|past|history|years?|former|first|previous)\b|(?:years?|months?|weeks?) (?:of use|with us|in (?:our|a|the))|(?<!at )once\b(?! (?:you|per|a |paired|connected|it is|charged|set|the))|formerly|previously|originally)\b""".replace('\n    ', '') % dict(born=_BORN), re.I)
GESCHICHTE = re.compile(r"""\b(?:(?:stamm(?:t|en|te|ten)|kam(?:en)?|kommt|kommen(?![^.;]{0,60}\bdurch\b)|gelangte\w*|erreichte\w*)\b[^.;]{0,60}\b(?:aus|von|vom|zu uns|zurück|über|durch|retour)\b(?! (?:dem )?(?:hause?|hersteller|japan|werk|sony|marke))|aus (?:eine[mr]|unsere[mr]|meine[mr]|privat\w*|erster|zweiter|(?:dem|der) (?:bestand|besitz|nachlass|ausstellung|vitrine|auflösung|vermietung|verleih|fundus))\b(?! (?:\w+ )?(?:stück|guss|hand|lager\w*|zentrallager|sortiment|shop|hause|quelle|entfernung|material))
    |(?:war(?:en)?|wurden?|worden|hatten?|gewesen)\b(?![^.;]{0,90}\b%(ward)s)|(?:lag(?:en)?|stand(?:en)?|diente\w*|gehörte\w*|verbrachte\w*|hing(?:en)?|begleitete\w*|lief(?:en)?|machte\w*|blieb(?:en)?)\b|hinter sich|(?:hat|haben) (?:schon|bereits|mal|einmal|nur|zuvor|vorher|uns|bei uns|einige?|ein paar|wenige?)\b|(?:gelegen|gestanden|gedient|gelaufen|gehört hat|abgegeben|zurückgegeben|zurückgekommen|zurückgeschickt|umgetauscht|eingetauscht|in zahlung|ausprobiert|probegehört|vorgeführt|angefasst|ausgeliehen|verliehen|getragen|bespielt|eingespielt)\b
    |(?:er|sie|es|paar|gerät|artikel|kopfhörer|bügel|etui|muscheln|polster|gehäuse|oberfläche|karton|verpackung)\b[^.;]{0,16}\b(?:zeigt|zeigen|weist|weisen|trägt|sieht|klingt wie)\b|noch (?:immer|gut|voll|einwandfrei|tadellos|bestens|sehr|top)|immer noch|nach wie vor|wie (?:er|es|sie|man|abgebildet|beschrieben|gesehen)\b|(?:erst|vor|letzt)besitzer\w*|(?:erste[rnms]?|vorherige[rnms]?|frühere[rnms]?|letzte[rnms]?|alte[rnms]?) (?:besitzer\w*|eigentümer\w*|hörer\w*|nutzer\w*|zuhause|leben)|ursprünglich|ehemalig\w*|zuvor|vormals|früher)\b""".replace('\n    ', '') % dict(ward=_WARD), re.I)


sentences = lambda l: re.split(r'(?<=[.!?;])(?<!\b\w\.)(?<!\b(?:Mr|Ms|Dr|St|Nr|ca)\.)\s+', l)
_IT = re.compile(r"\b(?:[Ii]t|[Ii]ts|[Tt]hey|them|[Tt]heir|[Tt]hese|(?:[Tt]his|[Tt]he|[Oo]ne|[Oo]ur|[Aa]|last|same) (?:very )?(?:pair|one|unit|item|set|piece|example|headset|sample|article)|[Ee]r|ihn|ihm|[Ee]s|(?<!^)sie|[Dd]iese[rsnm]?|(?:[Dd]as|[Dd]ieses|[Uu]nser|[Ee]in|[Dd]er|[Dd]en) (?:\w+ )?(?:[Gg]erät|[Pp]aar|[Ee]xemplar|[Ss]tück|[Aa]rtikel)|[Ee]xemplar\w*)\b")   # words that point to the thing on the page
_US = re.compile(r"\b(?:we|our|ours|us|you|your|yours|i|my|wir|uns|unser\w*|ihnen|ihr\w*|ich|mein\w*|du|dein\w*|man)\b|(?<=\w )Sie\b", re.I)
_BARE = re.compile(r"\W*(?:has|have|had|came|comes|was|were|been|shows?|used|stood|sat|lay|lived|spent|served|bought|kept|returned|taken|traded|tested|cleaned|checked|opened|repaired|restored|from|out of|ex|with|without|once|previously|formerly|originally|still|never|only|slight\w*|light\w*|minor|small|some|few|one|no|last|good|great|very|like|as|not|hat|war|wurde|kam|kommt|stammt|zeigt|lag|stand|diente|gekauft|getragen|genutzt|benutzt|getestet|geprüft|gereinigt|geöffnet|aus|mit|ohne|von|noch|nur|leichte\w*|kleine\w*|einmal|ehemals|früher|vorher|zuvor|wie|sehr|gut\w*|nicht)\b", re.I)


def speaks(x):
    """Whether a sentence speaks of the thing on the page: it points to it, or it names nobody and nothing else, as notes about a thing do (“Came out of a studio”). A long text tells of the firm, of people and of other things as well."""
    return bool(_IT.search(re.sub(r'\b[Ii]t(?:[’\']s| is) (?:easy|worth|time|possible|up to|important|good to know)\b|\b[Ee]s (?:gibt|geht|lohnt|ist (?:möglich|wichtig|einfach))\b', ' ', x)) or _BARE.match(x) or not _US.search(x) and len(x.split()) < 7)


def aimed(l):
    """[(sentence, whether it speaks of the thing on the page)] of a line, without those about a service. What follows such a sentence goes on about the same, until something else is named."""
    out, was, aside = [], None, bool(re.search(r'\b(?:predecessor|previous (?:model|generation)|older model|vorgänger(?:modell)?s?|vorgängerin)\b', l, re.I)) and len(l.split()) > 12   # what was changed since the model before says nothing about this one
    for x in sentences(l):
        if service(x): aside = True; continue
        if aside and not re.search(r'\b(?:this|these|dieser?s?) (?:pair|headphones|unit|item|one|kopfhörer|gerät|paar|exemplar|artikel)\b', x, re.I): out.append((x, None)); continue
        was = bool(_IT.search(x)) or (speaks(x) if was is None else was and not _US.search(x)); out.append((x, was))
    return out


SIGNED = re.compile(r'[—–-] ?[A-ZÄÖÜ][\w.’-]*(?: [A-ZÄÖÜ][\w.’-]*){0,2}(?:, [A-ZÄÖÜ][\w.’ -]*)?\s*$|^\s*[„“"»].*[“”"«]\W*$')   # what a customer wrote, with the name below it or in quotation marks


def service(x):
    """Whether a sentence is about what a shop does for people in some case or with a thing that they bring, and not about the thing on the page."""
    return not re.search(r'\b(?:look\w*|inspect\w*|hinsch\w*|hinsieh\w*|hinseh\w*|genau\w*|close\w*)\b', x, re.I) and bool(re.search(r'\b(?:if|when|unless|whether|should (?:you|it|they)|wenn|falls|sofern|sobald|ob|sollten?)\b', x, re.I) or re.search(r'\b(?:you|your|sie|ihr\w*|du|dein\w*)\b', x, re.I) and re.search(r'\b(?:bring\w*|send\w*|trad\w*|sell (?:us|your)|exchang\w*|recycl\w*|swap\w*|hand (?:in|over)|einsend\w*|abgeben|eintausch\w*|tausch\w*|verkaufen (?:sie|uns)|anrechn\w*|rechne\w*|in zahlung|ankauf\w*|altgerät\w*|entsorg\w*|repair\w*|reparier\w*|reparatur\w*|old|alte[ns]?)\b', x, re.I) or re.match(r'\W*(?:hand in|bring|drop off|send in|geben sie|bringen sie|schicken sie)\b', x, re.I) or re.search(r'\b(?:prepaid|store credit|shop card|gutschrift|gutschein\w*|trade-?in)\b', x, re.I))


ALMOST = re.compile(r'\b(?:(?:as )?good as|like|almost|nearly|practically|virtually|looks?|so gut wie|wie|fast|quasi|nahezu|beinahe|praktisch) (?:brand[- ]?)?(?:new|neu(?:e[rsnm]?|wertig\w*)?)\b(?! (?:york|zealand|orleans))', re.I)
def unplaced(lines):
    """The first sentence about the origin or the state of the thing that cannot be placed, or ''. Not a question, not an amount, not the rules for sending back or for bringing it, and not what a shop says about itself."""
    ger = len(re.findall(r'\b(?:und|der|die|das|mit|für|ist|ein\w*|von)\b', ' '.join(lines), re.I)); eng = len(re.findall(r'\b(?:and|the|with|for|is|an?|of|to)\b', ' '.join(lines), re.I)); tales = [r for r, on in ((TALE, eng >= ger), (GESCHICHTE, ger >= eng)) if on]   # each by the words of its own language
    for l in lines:
        for x, about in aimed(l):
            if ALMOST.search(x): return hide(x)[:100]
            if not about or len(x.split()) < 3 or x.endswith('?') or moneys(x) or re.search(r'\b1[89]\d\d\b|\b(?:the (?:company|brand)|das unternehmen|die marke)\b', x, re.I) or re.match(r'\W*%s' % _FIRM, x, re.I) or RETURNS.search(x) or ARRIVES.search(x) or SHIPS.search(x) or re.search(r'\b(?:display|app|screen|led|light|picture|photo|table|chart|anzeige|bild|tabelle)\w* (?:shows?|displays?|zeigt)', x, re.I): continue
            if any(r.search(x) for r in tales): return hide(x)[:100]
    return ''


def handed(lines, title, host, seller, name, said=False):
    """What on a page speaks of a used, renewed or returned thing, of an auction, of a private person or of a seller who is a guest at this shop: the line, or ''.
    said: the page says that it is new. Then only what speaks of the thing itself counts, and not who sells it or how."""
    if STALLS.search(host or '') and not said: return host
    for n, l in enumerate((title, *lines)):
        if (c := CONDITION.match(l)) and (v := c['v'] or (lines[n] if n < len(lines) else '')) and len(l) < 80 and not re.match(r'\W*(?:of|report|guide|und|and|der|des)\b', v, re.I):
            if ASNEW.match(v): continue
            return hide(l if c['v'] else l + ' ' + v)[:80]   # a condition that was not understood
        for x, about in aimed(l):
            if said and not about and len(x.split()) > 6 or re.search(r'\b(?:must|should|müssen|innerhalb|within|kostenlos\w*|free|days?|tage\w*)\b', x, re.I) and re.search(r'\breturn(?!ed (?:by|from))\w*|\brück(?:gabe|send)\w*|\bretouren?\b|\bzurück', x, re.I): continue   # the rules for sending back
            x_ = re.sub(r'\bscratch\w*[- ](?:resist\w+|proof|free)|\bbuy now\b', ' ', x, flags=re.I)
            for m in HAND.finditer(x_):
                if (about is None or not about and len(x.split()) > 6) and WEAK.match(m[0]): continue
                if m[0].casefold() == 'used' and (re.match(r'\s+(?:by|for|to|in|with|as|on|when|during|while|at|it|them|this|these|every|daily)\b', x_[m.end():], re.I) or re.search(r'\b%s\s+$' % _VERB, x_[:m.start()], re.I)): continue
                if re.fullmatch(r'(?:ge|über)prüft|getestet', m[0], re.I) and re.search(r'\b(?:tüv|gs|sicherheit|stiftung|dermatologisch|schadstoff\w*|labor)\b', x, re.I): continue
                if said and re.search(r'seller|market ?place|offer|bid|auction|gebot|auktion|verkäufer|händler|anbieter|marktplatz|kauf|classified|kleinanzeige|preisvorschlag', m[0], re.I): continue
                return hide(x)[:80]
    if said: return ''
    own = re.sub(r'\W', '', '%s %s %s' % (host, name, re.split(r'\s[|–—:-]\s|: ', title)[-1] + re.split(r'\s[|–—:-]\s|: ', title)[0])).casefold()
    if not seller: seller = next((m[1].strip() for l in lines if not moneys(l) and (m := re.match(r'\W*(?:anbieter|händler|verkäufer|verkauft? (?:und versandt? )?(?:durch|von)|angeboten von|vendor|merchant|offered by|dealer|shipped by|fulfilled by|versand durch)\b\s*[:\-–]?\s*([^|·•,]{2,50})', l, re.I))), '')
    if seller and re.sub(r'\W', '', re.split(r',| und | and ', seller)[0]).casefold() not in own and not re.fullmatch(r'\W*(?:us|uns|the manufacturer|den hersteller)\W*', seller, re.I): return 'Sold by ' + seller
    return ''


def freefrom(l, home=''):
    """(amount, whether it has to be more than it) from which a line says that sending costs nothing, for every order: “Free shipping over $35”, “versandkostenfrei ab 29 €”. None if it says no such thing."""
    if not FREESHIP.search(l) and not re.search(r'\b(?:free|kostenlos\w*|gratis)\b', l, re.I) or not SHIPS.search(l) and not FREESHIP.search(l) or len(l) > 160: return None
    if re.search(r"\b(?:members?\w*|mitglied\w*|first|erst\w*|app|stores?|filiale|eligible|select\w*|ausgewählte\w*|more|noch|fehlen|away|except|excl\w*|außer|code|not|nicht|express|next[- ]day)\b", l, re.I): return None
    for m in amounts(l, home):
        before, behind = l[:l.find(m[2])], l[l.find(m[2]) + len(m[2]):]; f = re.search(r"\b(over|above|more than|über|ab|from|of|at least|spend|einkaufswert von|bestellwert von|mindestbestellwert(?: von)?|minimum)\W*$", before, re.I) or re.match(r'\s*(\+|or more|and (?:up|over)|und mehr)', behind, re.I)
        if f: return (m[0], m[1]), f[1].casefold() in ('over', 'above', 'more than', 'über')
    return None


def ways(sent, leaves):
    """The ways to be sent, each dict(name, shipping, arrives) as far as the page says it. leaves: whether the page says separately when it leaves the shop; then a number of days alone is no promise."""
    groups = {}
    for s in sent: groups.setdefault(s['k'], []).append(s)
    def made(k, g):
        costs, days = list(dict.fromkeys(s['cost'][1] for s in g if 'cost' in s)), list(dict.fromkeys(s['day'] for s in g if 'day' in s and not (s['worked'] and (leaves or any('day' in x and not x['worked'] for x in g)))))
        c, d = next((s for s in g if 'cost' in s), None), next((s for s in g if s.get('day') in days), None)
        return dict(name=k, shipping=dict(v=c['cost'], q=hide(c['cq'])) if len(costs) == 1 else None, arrives=dict(v=d['day'], q=d['dq'], worked=d['worked']) if len(days) == 1 else None, torn=len(costs) > 1)
    out = {k: made(k, g) for k, g in groups.items()}; a, b = out.get(''), out.get('standard'); others = [w for k, w in out.items() if k not in ('', 'standard')]
    if a and b and all(not (a[x] and b[x]) or a[x]['v'] == b[x]['v'] for x in ('shipping', 'arrives')) and not a['torn'] and not b['torn'] and not any(a[x] and not b[x] and any(not w[x] for w in others) for x in ('shipping', 'arrives')):
        out[''] = dict(b, shipping=b['shipping'] or a['shipping'], arrives=b['arrives'] or a['arrives']); out.pop('standard')
    return list(out.values())


def chosen(o, want):
    """The offer with the one way to be sent that counts for this wish: the cheapest that is known to be there in time, each with its own price. Free standard delivery and the day of the paid express one are never put together."""
    ws = o.get('sent') or []; by = want['by']
    if not ws: return o
    def rank(w):
        c, d = w['shipping'], w['arrives']; intime = bool(d) and (not by or d['v'] <= by)
        return (0 if intime and c or not by and c else 1 if intime else 2 if not d else 3, c['v'][1] if c else 1 << 60, d['v'] if d else '9')
    n = min(range(len(ws)), key=lambda n: rank(ws[n])); w = ws[n]; o = dict(o, way=w['name'])
    for k in ('shipping', 'arrives'):
        if w[k]: o[k] = w[k]
        else: o.pop(k, None)
    if o.get('facts'): o['facts'] = {**{k: f for k, f in o['facts'].items() if k not in ('shipping', 'arrives')}, **{k: o['facts']['%s@%d' % (k, n)] for k in ('shipping', 'arrives') if '%s@%d' % (k, n) in o['facts']}}
    return o


def variants(text):
    """Sizes and storage in a text: {'storage': ['256 GB'], 'size': ['size 43']}. For a wish there is one of each."""
    out = {}
    for m in VARIANT.finditer(text): k, v = ('storage', '%s %s' % (m[1], m[2].upper())) if m[1] else ('size', 'size ' + m[3].upper().replace(',', '.')); v in out.setdefault(k, []) or out[k].append(v)
    return out


PACKS = re.compile(r'^\W*(?:(?:pack(?:age)?|set|unit)(?: size| count| quantity)?|(?:number|quantity) (?:of (?:items|pieces|units)|per pack)|contents?|net (?:weight|contents?)|capacity|volume|storage|size|inhalt|menge|packungsgröße|größe|füllmenge|speicher)\s*[:–-]\s*(?=.*\d)(?P<v>.{1,30})$', re.I)
PACK = re.compile(r'(?<![\w.])(\d+)[ -]?(?:pack|count|ct|pcs|pieces|pairs|er[ -]pack|stück)\b|\b(?:pack|set|box|case) of (\d+)\b', re.I)
def packs(text):
    """How much of it a page sells for its price, as it names that itself: lines such as “Pack size: 2” and “Net weight: 340 g”. To compare the same page with itself later."""
    return sorted({flat(l) for l in lines_of(text) if PACKS.match(l)})


def alike(thing, title, heads):
    """For a thing without a model name of its own, such as “iPhone 17 Pro”: (matches, why, the headline). Each number has to be the same, and a “Pro” or “Max” that was not asked for is another thing."""
    bare = VARIANT.sub(' ', thing); need = [w.casefold() for w in re.findall(r'\w+', bare)]; best = None
    for l in dict.fromkeys([title, *heads]):
        name = VARIANT.sub(' ', re.split(r'\s[|–—]\s', l)[0]); has = {w.casefold() for w in re.findall(r'\w+', name)}; words = [w for w in need if not w.isdigit() and len(w) > 2 and w not in GENERIC] or [w for w in need if not w.isdigit()]
        numbers, there = [w for w in need if w.isdigit()], [w for w in has if w.isdigit()]; missing = [w for w in words if w not in has and w.rstrip('s') not in {h.rstrip('s') for h in has}]
        if len(missing) * 2 > len(words) or not has: continue
        more = [q for q in {m[0].casefold() for m in QUALS.finditer(name)} if q not in need]
        if any(n not in has for n in numbers): r = (False, 'it is another one: “%s”' % l[:80], l) if there else (None, 'the page does not name it exactly', l)
        elif more: r = (False, 'it is the %s: “%s”' % (more[0].title(), l[:80]), l)
        elif missing: r = (None, 'the page does not name it exactly', l)
        else: return True, '', l
        best = best or r
    return best or (None, 'the page does not clearly name it', title)


def expired(line, below, now):
    """(whether a discount is over, until when it was) by the date beside it."""
    for l in (line, below):
        if OVER.search(l): return True, l
        if (m := ENDS.search(l)) and (d := latest(l[m.start():], now)[0]):
            if not re.search(r'\b20\d\d\b', l) and (d - now.date()).days > 183: return True, l   # a day without a year is the nearest one: “ended December 20” on the 28th was last week
            if d < now.date(): return True, l
    return False, ''


def words_of(want): return [w for w in re.findall(r'\w{4,}', want['thing'].casefold())][:4]


def spelled(text, wanted_key): return next((m[0] for m in MODEL.finditer(text) if key(m[0]) == wanted_key), wanted_key)


def shop(title, host):
    """The name of a shop that does not say it: the last part of the title, or the address."""
    parts = [p.strip() for p in re.split(r'\s[|–—:-]\s', title) if p.strip()]
    return parts[-1][:60] if len(parts) > 1 and not models(parts[-1]) and len(parts[-1].split()) < 5 else re.sub(r'^www\.', '', host) or title[:60]


# ---- one offer against the wish
ASKS = dict(model='the exact model', colour='the colour', condition='the condition', seller='an authorized seller', stock='the stock', day='the day', cost='the limit')
nice = lambda iso: (d := datetime.date.fromisoformat(iso)).strftime('%A, %B ') + str(d.day)


def cost(o, want, member=False):
    """What it costs in the end: dict(total, parts [(amount, what)], open [what is not known]). member: with the member price. A recurring or added extra is never left out silently."""
    o = chosen(o, want); out = dict(total=None, parts=[], open=[], most=False); price = o.get('price'); mine = o.get('member') if member else None; many = want.get('count', 1); torn = o.get('torn') or {}
    if member and not mine and o.get('memberoff') and price and o['memberoff']['v'][0] == price['v'][0]: mine = dict(v=(price['v'][0], price['v'][1] - o['memberoff']['v'][1]), q=o['memberoff']['q'])
    if member and not mine: return dict(out, open=['no member price is shown'])
    if o.get('total') and (not member or not price) and not (many > 1 and price):   # the shop has added it up itself
        out['total'] = tuple(o['total']['v']); out['parts'] = [(out['total'], 'the total of the shop')]
        if not (o['total'].get('parts') or E['TAX'].search(o['total']['q'])): out['open'].append('whether tax is in it')
        if many > 1: out['open'].append('whether its total is for %d' % many)
        return out
    base = mine or price
    if not base: return dict(out, open=[o.get('unclear') or 'its price is not shown'])
    cur, n = base['v']; n *= many; out['parts'].append(((cur, n), 'the member price' if mine else 'the price'))
    if 'delivery' in want['ways'] and not (want['ways'] == ['delivery', 'pickup'] and not o.get('arrives') and o.get('pickup')):
        s, f = o.get('shipping'), o.get('freefrom')
        if f and f['v'][0] == cur and (n > f['v'][1] or n == f['v'][1] and not f['over']) and (not s or o.get('way', '') in ('', 'standard')): s = dict(v=(cur, 0))
        if s:
            if s['v'][0] in (None, cur): n += s['v'][1]; out['parts'].append(((cur, s['v'][1]), 'delivery')) if s['v'][1] else None
            else: out['open'].append('delivery is in another currency')
        else: out['open'].append('what delivery costs')
    for f in o.get('fees') or ([o['fee']] if o.get('fee') else []):
        if f['v'][0] == cur: n += f['v'][1]; out['parts'].append((tuple(f['v']), 'a fee'))
        else: out['open'].append('a fee in another currency')
    for x in o['extras']:
        if x['put'] and x['v'] and x['v'][0] == cur: n += x['v'][1]; out['parts'].append((tuple(x['v']), 'something the shop added'))
        elif x['put']: out['open'].append('what “%s” costs' % x['q'][:60])
    t = o.get('tax'); inside = bool(E['TAX'].search(base['q']) or o.get('taxin')); outside = not inside and bool(mine is None and o.get('net') or untaxed(base['q']) or o.get('taxout'))
    if inside: pass
    elif t and cur in ('EUR', 'GBP') and not outside: out['open'].append('whether the tax of %s is in the price' % said(tuple(t['v'])))   # there a price has the tax in it, if the page does not say otherwise
    elif t and t['v'][0] == cur: n += t['v'][1] * many; out['parts'].append(((cur, t['v'][1] * many), 'tax'))
    elif outside or cur not in ('EUR', 'GBP') or torn.get('tax'): out['open'].append('the tax')
    if torn.get('total'): out['open'].append('which of its totals counts')
    out['total'] = (cur, n); out['net'] = outside and not t
    if mine and t and price and tuple(mine['v']) != tuple(price['v']): out['most'] = True   # the tax beside the public price: with the lower price it can only be less
    return out


def judged(o, want, now, member=False):
    """The offer against each requirement: dict(state 'fits' | 'open' | 'no', no {requirement: words}, open [words], cost, way). A requirement that the person did not name is not there."""
    o = chosen(o, want); no, open_, unsaid = {}, [], False; c = cost(o, want, member); torn = o.get('torn') or {}
    if o['matches'] is False: no['model'] = o['why']
    elif o['matches'] is None: open_.append(o['why'])
    if want['colour']:
        cs = (o.get('colour') or {}).get('v') or []
        if not cs: open_.append('the page does not say which colour it is')
        elif want['colour'] not in cs: no['colour'] = 'it is %s, not %s' % (cs[0], want['colour'])
        elif len(cs) > 1: open_.append('the page shows several colours and not which one the price is for')
    if want['condition'] == 'new':
        v = (o.get('condition') or {}).get('v')
        if v == 'not new': no['condition'] = 'it is not new: “%s”' % o['condition']['q'][:80]
        elif not v and o.get('unsaid') and not torn.get('condition'): unsaid = True
        elif not v: open_.append('the page says both %s about its condition' % torn['condition'] if torn.get('condition') else 'the page does not say that it is new, and has “%s”' % o['sign'] if o.get('sign') else 'the page does not say that it is new')
    if want['seller']:
        v = (o.get('right') or {}).get('v')
        if v is False: no['seller'] = 'the seller is not authorized: “%s”' % o['right']['q'][:80]
        elif v is None: open_.append('the page says both %s about the seller' % torn['right'] if torn.get('right') else 'the page says “%s”, and not that this is so for the brand you want' % o['dealer'][:60] if o.get('dealer') else 'the page does not say whether the seller is authorized')
    if (o.get('stock') or {}).get('v') is False: no['stock'] = 'it is not in stock: “%s”' % o['stock']['q'][:60]
    elif torn.get('stock'): open_.append('the page says both %s' % torn['stock'])
    if member and o.get('joins'): open_.append('whether you have the membership that it needs: “%s”' % o['joins'][:80])
    way = ''
    if want['by']:
        got = [(w, (o.get(k) or {}).get('v')) for w, k in (('delivery', 'arrives'), ('pickup', 'pickup')) if w in want['ways']]
        good = [(w, d) for w, d in got if d and d <= want['by']]; late = sorted((d, w) for w, d in got if d and d > want['by'])
        if good: way = good[0][0]
        elif late and all(d for _, d in got if d is not None): no['day'] = ('it arrives by %s' if late[0][1] == 'delivery' else 'it can be picked up on %s') % nice(late[0][0]); way = late[0][1]
        else: open_.append('when it %s is not known' % ('arrives' if want['ways'] == ['delivery'] else 'can be had'))
    elif want['ways']: way = 'pickup' if 'pickup' in want['ways'] and o.get('pickup') and not o.get('arrives') else want['ways'][0]
    if want['most'] and c['total']:
        cur, most = want['most']
        if c['total'][0] != cur: open_.append('its price is in another currency')
        elif not E['keeps'](c['total'][1], want['rule'], most):
            over = c['total'][1] - most; no['cost'] = '%s is %s' % (said(c['total']), 'exactly the limit, not under it' if not over else '%s over your limit' % said((cur, over)))
        elif c['open'] and (want['tax'] or want['shipping'] or c.get('net') or torn.get('total')):   # what the limit has to hold. Tax counts if it was spoken of, or if the page says that it comes on top
            open_ += ['not known yet: ' + x for x in c['open'] if x != 'the tax' or want['tax'] or c.get('net') or torn.get('tax')]
    elif not c['total']: open_ += c['open']
    if o['matches'] is not False and not want['most']: open_ += ['not known yet: ' + x for x in c['open'] if c['total']]
    if unsaid and open_: open_.append('the page does not say that it is new')
    return dict(state='no' if no else 'open' if open_ else 'fits', no=no, open=list(dict.fromkeys(open_)), cost=c, way=way, member=member, unsaid=unsaid)


def ranked(offers, want, now):
    """All offers, each once with the public price and, if the person spoke of a membership and one is shown, once with the member price; the cheapest that fits first, and one that says that it is new, if that was asked for, before all that do not. Nobody is taken for a member who did not say so."""
    rows = [dict(judged(o, want, now, m), offer=chosen(o, want), at=n) for n, o in enumerate(offers) for m in ((False, True) if want.get('member') and (o.get('member') or o.get('memberoff')) else (False,))]
    for r in rows:   # a page that does not say “new” and asks much less than the others: the words of a page can be missed, the price cannot
        if not r['unsaid'] or r['state'] != 'fits' or not r['cost']['total']: continue
        cur, n = r['cost']['total']; rest = sorted(x['cost']['total'][1] for x in rows if x['offer'] is not r['offer'] and x['at'] != r['at'] and not x['member'] and x['cost']['total'] and x['cost']['total'][0] == cur and x['offer']['matches'] and 'condition' not in x['no'] and not (x['offer'].get('sign') and not x['offer'].get('condition')))
        if rest and n * 4 < rest[len(rest) // 2] * 3: r.update(state='open', unsaid=False, open=r['open'] + ['the page does not say that it is new, and it costs much less than the others'])
    return sorted(rows, key=lambda r: (('fits', 'open', 'no').index(r['state']), r['unsaid'] and r['state'] == 'fits', len(r['no']), r['cost']['total'][1] if r['cost']['total'] else 1 << 60, r['offer']['name']))


def against(rows):
    """Whether the member price beats what everybody pays, in words: '' if no member price was asked for or seen. Only offers that fit or may still fit count."""
    live = [r for r in rows if r['cost']['total'] and not set(r['no']) - {'cost'}]; mine, open_ = [r for r in live if r['member']], [r for r in live if not r['member']]
    if not mine: return ''
    first = lambda r: (r['unsaid'] or 'the page does not say that it is new' in ' '.join(r['open']), r['cost']['total'][1]); a = min(mine, key=first); is_ = 'at most ' * a['cost']['most']; b = min((r for r in open_ if r['cost']['total'][0] == a['cost']['total'][0]), key=first, default=None); known = ''.join(' The page of %s does not say that it is new.' % x['offer']['name'] for x in (a, b) if x and first(x)[0])
    if not b: return 'With your membership it is %s%s at %s. I found no public price to compare it with.' % (is_, said(a['cost']['total']), a['offer']['name']) + known
    d = b['cost']['total'][1] - a['cost']['total'][1]; cur = a['cost']['total'][0]
    if d > 0: return 'Your member price at %s is %s%s, which is %s less than the best public price, %s at %s.' % (a['offer']['name'], is_, said(a['cost']['total']), said((cur, d)), said(b['cost']['total']), b['offer']['name']) + known
    return 'Your member price at %s is %s%s. The public price of %s at %s is %s.' % (a['offer']['name'], is_, said(a['cost']['total']), said(b['cost']['total']), b['offer']['name'], 'the same' if not d else said((cur, -d)) + ' lower') + known


def change(rows, want):
    """Nothing fits: which one requirement would have to give way, and what that would bring. [(requirement, words)], the smallest change first. An offer that is another thing is never proposed."""
    out = {}
    for r in rows:
        if len(r['no']) != 1 or r['open']: continue   # not with something that is unknown besides
        (what, why), = r['no'].items(); total = r['cost']['total']
        if what in ('model', 'stock') or not total: continue
        where = '%s has it for %s' % (r['offer']['name'], said(total))
        if what == 'cost': over = total[1] - want['most'][1]; text, size = ('your limit would have to be %s' % (('more than ' if want['rule'] == 'under' else 'at least ') + said(total)) if over else 'your limit would have to include %s itself' % said(total)) + ': ' + where, over
        elif what == 'day': d = (r['offer'].get('arrives' if r['way'] == 'delivery' else 'pickup') or {}).get('v'); text, size = 'you would have to wait until %s: %s' % (nice(d), where), (datetime.date.fromisoformat(d) - datetime.date.fromisoformat(want['by'])).days
        else: text, size = {'colour': 'you would have to take another colour: %s, %s' % (where, r['offer']['colour']['v'][0] if r['offer'].get('colour') else ''), 'condition': 'you would have to take one that is not new: ' + where, 'seller': 'you would have to buy from a seller that is not authorized: ' + where}[what], total[1]
        if r['unsaid']: text += ', but the page does not say that it is new'
        size = (r['unsaid'], size)
        if what not in out or size < out[what][0]: out[what] = (size, text)
    order = ('day', 'cost', 'colour', 'condition', 'seller')
    return [(k, out[k][1]) for k in order if k in out]


# ---- the next message
def follows(text, want, now):
    """What a message does to a wish that is already there: (kind, new wish). kind: 'leave', 'ways', 'colour' (a look beside, the wish and the cart stay), 'limit', 'day', or '' if it is none of these."""
    t = flat(text)
    if LEAVE.fullmatch(t): return 'leave', want
    new = dict(want)
    if len(t) > 300: return '', want
    if PICKUP.search(t) and not re.search(r"\b(?:no|not|don['’]?t|without)\b[^.]{0,12}\bpick", t, re.I):
        only = re.search(r'\b(?:only|instead|rather)\b', t, re.I); new['ways'] = ['pickup'] if only else ['delivery', 'pickup']; return 'ways', new
    if (cs := colours(t)) and cs[0] != want['colour'] and not models(t): new['colour'] = cs[0]; return 'colour' if re.search(r'\bwhat about\b|\bhow about\b|\?\s*$|\bcompare\b|\band the\b', t, re.I) else 'recolour', new
    money = next((l for l in limits_(t, now, [dict(what='total', rule=want['rule'], value=tuple(want['most']), words='')] if want['most'] else ()) if l['what'] in ('total', 'price')), None)
    if money: new['most'], new['rule'] = list(money['value']), money['rule']; return 'limit', new
    d = deadline(t, now)
    if d[0]: new['by'], new['day'] = d[0].isoformat(), d[1]; return 'day', new
    return '', want


ADDED = dict(price='price', seller='authorized retailer', buy='buy', near='store pickup', new='new')   # all that the program itself adds to a search


def ours(want, said, near=''):
    """The plain words that may stand in a search of searches() without a question: ADDED, the name of the colour, what the person typed (said), the town they gave, and a known maker or the model of the wish, also where it is written
    in another way than they did. Any other word is not vouched for."""
    x = shown(want); ws = lambda t: set(re.findall(r'\w+', unicodedata.normalize('NFKC', str(t)).casefold())); town_ = town(near)[0] if near else ''
    return ws(' '.join([*ADDED.values(), want['colour'] if want['colour'] in COLOURS else '', town_ or '', *said, *(w for w in x.split() if w.casefold() in BRANDS), *(m[0] for m in MODEL.finditer(x) if key(m[0]) in want['models'])]))


def searches(want, near=''):
    """The words that go out for a search. Never an address, a name, a number of somebody or a limit: the maker, the model, what kind of thing it is, and for a pickup the town, are enough. near: from town()."""
    x = shown(want)
    if not re.search(r'[^\W_]{2}', x): return []
    what = flat(' '.join([x, want['colour'], ADDED['new'] if want['condition'] == 'new' else ''])); near = town(near)[0] if near else ''
    return list(dict.fromkeys(flat(x_)[:120] for x_ in ('%s %s' % (what, ADDED['price']), '%s %s' % (x, ADDED['seller' if want['seller'] else 'buy']), *(['%s %s %s' % (x, ADDED['near'], near)] if 'pickup' in want['ways'] else []))))


def facts_of(o):
    """[(what of evidence.WHATS, value, line)] of an offer, for the sources under an answer."""
    kinds = dict(total='total', price='price', member='price', shipping='fee', fee='fee', tax='tax', arrives='ready', pickup='ready', stock='stock')
    show = lambda k, v: said(tuple(v)) if isinstance(v, (tuple, list)) and len(v) == 2 and v[0] in E['CODES'] else 'free' if k == 'shipping' else nice(v) if k in ('arrives', 'pickup') and v else ('' if v else 'not ') + dict(stock='in stock', right='authorized').get(k, 'so') if isinstance(v, bool) else str(v if not isinstance(v, list) else ', '.join(v))
    more = [('other', show(k, w[k]['v']), w[k]['q'], '%s@%d' % (k, n)) for n, w in enumerate(o.get('sent') or ()) if len(o['sent']) > 1 for k in ('shipping', 'arrives') if w[k]]
    return more + [(kinds.get(k, 'other'), show(k, o[k]['v']), o[k]['q'], k) for k in ('total', 'price', 'member', 'shipping', 'freefrom', 'tax', 'fee', 'arrives', 'pickup', 'stock', 'seller', 'right', 'condition', 'colour', 'returns') if isinstance(o.get(k), dict)]


# ---- the same in German. The program writes its own sentences in English, and this turns them as they leave, so that a reason reads the same in an answer, a question and the notes. What a page or a person says stays as it is
_TAGE = dict(zip(('Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'), ('Montag', 'Dienstag', 'Mittwoch', 'Donnerstag', 'Freitag', 'Samstag', 'Sonntag')))
_MONATE = dict(zip(('January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'), ('Januar', 'Februar', 'März', 'April', 'Mai', 'Juni', 'Juli', 'August', 'September', 'Oktober', 'November', 'Dezember')))
_FARBE = dict(black='Schwarz', silver='Silber', white='Weiß', blue='Blau', red='Rot', green='Grün', grey='Grau', gold='Gold', pink='Rosa', purple='Lila', brown='Braun', orange='Orange', yellow='Gelb')
_in = lambda c: 'in ' + _FARBE[c] if c in _FARBE else re.sub(r'^size ', 'Größe ', c)
_all = lambda x, g, by=', ', last=' und ': (lambda ps: ps[0] if len(ps) == 1 else by.join(ps[:-1]) + last + ps[-1])([g(p) for p in re.split(r', and | and |, ', x)])
_ART = {'a charge that comes again': 'Kosten, die wiederkehren', 'a protection plan': 'eine Zusatzversicherung', 'a paid membership': 'eine bezahlte Mitgliedschaft'}
_WAS = {'the price': 'für die Ware', 'the member price': 'als Mitgliedspreis', 'delivery': 'für den Versand', 'tax': 'für die Steuer', 'a fee': 'für eine Gebühr', 'the total of the shop': 'als Gesamtpreis des Shops', 'something the shop added': 'für etwas, das der Shop hinzugefügt hat'}
_WEG = {'another thing or a part': 'etwas anderes oder ein Zubehörteil', 'not new': 'nicht neu', 'seller not authorized': 'Händler nicht autorisiert', 'not in stock': 'nicht lieferbar', 'another colour': 'andere Farbe', 'too late': 'zu spät', 'over your limit': 'über Ihrer Grenze', 'other reasons': 'andere Gründe'}
_PASST = {'new': 'neu', 'authorized seller': 'autorisierter Händler'}
_DE = [(re.compile(p), f) for p, f in (
    # reasons
    (r'it is the (Pro|Max|Plus|Mini|Ultra|Lite|Se|Fe|Air|Kids|Junior|Slim|Oled|Xl|Xs): (.+)', 'es ist das Modell {0}: {1}'), (r'it is the (.+)', 'es ist das Modell {0}'), (r'the page does not name the exact model', 'die Seite nennt das genaue Modell nicht'), (r'the page names the (.+) as well', 'die Seite nennt auch das Modell {0}'),
    (r'it is ([^,]+), not (.+)', lambda m, g: 'es ist %s, nicht %s' % (_in(m[1]), _in(m[2]))), (r'the page does not say that it is (size .+|\d+ [GT]B)', lambda m, g: 'die Seite sagt nicht, dass es %s hat' % _in(m[1])), (r'it is a part or an accessory: (.+)', 'es ist ein Einzelteil oder Zubehör: {0}'), (r'it comes together with something else: (.+)', 'es gibt es dort nur zusammen mit etwas anderem: {0}'),
    (r'the page lists several things', 'die Seite zeigt mehrere Dinge'), (r'which of its offers is meant', 'welches ihrer Angebote gemeint ist'), (r'how (.+) is meant', 'wie {0} gemeint ist'), (r'which of its prices counts, (.+) or (.+)', 'welcher ihrer Preise gilt, {0} oder {1}'), (r'which of its prices counts', 'welcher ihrer Preise gilt'), (r'its price: the page only says (.+)', 'der Preis: Die Seite sagt nur {0}'),
    (r'it is another one: (.+)', 'es ist etwas anderes: {0}'), (r'the page does not name it exactly', 'die Seite nennt es nicht genau'), (r'the page does not clearly name it', 'die Seite nennt es nicht eindeutig'), (r'its price is not shown', 'der Preis steht nicht da'), (r'no member price is shown', 'ein Mitgliedspreis steht nicht da'),
    (r'whether tax is in it', 'ob die Steuer darin ist'), (r'whether its total is for (\d+)', 'ob der Gesamtpreis für {0} Stück gilt'), (r'delivery is in another currency', 'der Versand steht in einer anderen Währung da'), (r'what delivery costs', 'was der Versand kostet'), (r'a fee in another currency', 'eine Gebühr in einer anderen Währung'), (r'what (“.+”|\x01\d+\x02) costs', 'was {0} kostet'),
    (r'whether the tax of (.+) is in the price', 'ob die Steuer von {0} im Preis ist'), (r'the tax', 'die Steuer'), (r'which of its totals counts', 'welcher ihrer Gesamtpreise gilt'), (r'the page does not say which colour it is', 'die Seite sagt nicht, welche Farbe es ist'), (r'the page shows several colours and not which one the price is for', 'die Seite zeigt mehrere Farben und nicht, für welche der Preis gilt'),
    (r'it is not new: (.+)', 'es ist nicht neu: {0}'), (r'the page says both (.+) and (.+) about its condition', 'die Seite sagt zum Zustand sowohl {0} als auch {1}'), (r'the page says both (.+) and (.+) about the seller', 'die Seite sagt zum Händler sowohl {0} als auch {1}'), (r'the page says both (.+) and (.+)', 'die Seite sagt sowohl {0} als auch {1}'),
(r'the page does not say that it is new, and it costs much less than the others', 'die Seite sagt nicht, dass es neu ist, und es kostet viel weniger als die anderen'), (r'the page does not say that it is new, and has (.+)', 'die Seite sagt nicht, dass es neu ist, und dort steht {0}'), (r'the page does not say that it is new', 'die Seite sagt nicht, dass es neu ist'), (r'the seller is not authorized: (.+)', 'der Händler ist nicht autorisiert: {0}'), (r'the page says (.+), and not that this is so for the brand you want', 'die Seite sagt {0}, aber nicht, dass das für Ihre Marke gilt'),
    (r'the page does not say whether the seller is authorized', 'die Seite sagt nicht, ob der Händler autorisiert ist'), (r'it is not in stock: (.+)', 'es ist nicht lieferbar: {0}'), (r'whether you have the membership that it needs: (.+)', 'ob Sie die nötige Mitgliedschaft haben: {0}'), (r'it arrives by ((?:\w+day), .+)', 'es kommt erst bis {0} an'), (r'it can be picked up on (.+)', 'es ist erst am {0} abholbereit'),
    (r'when it arrives is not known', 'wann es ankommt, ist nicht bekannt'), (r'when it can be had is not known', 'wann es zu haben ist, ist nicht bekannt'), (r'its price is in another currency', 'der Preis steht in einer anderen Währung da'), (r'(\S+) is exactly the limit, not under it', '{0} ist genau die Grenze und nicht darunter'), (r'(\S+) is (\S+) over your limit', '{0} liegt {1} über Ihrer Grenze'), (r'not known yet: (.+)', 'noch nicht bekannt: {0}'),
    # what would have to change
    (r'your limit would have to be more than (\S+): (.+)', 'Ihre Grenze müsste über {0} liegen: {1}'), (r'your limit would have to be at least (\S+): (.+)', 'Ihre Grenze müsste mindestens bei {0} liegen: {1}'), (r'your limit would have to include (\S+) itself: (.+)', 'Ihre Grenze müsste {0} einschließen: {1}'), (r'you would have to wait until (.+?): (.+)', 'Sie müssten bis {0} warten: {1}'),
    (r'(.+), but the page does not say that it is new', '{0}, aber die Seite sagt nicht, dass es neu ist'), (r'you would have to take another colour: (.+ has it for \S+), (\w*)', lambda m, g: 'Sie müssten eine andere Farbe nehmen: %s, %s' % (g(m[1]), _in(m[2]))), (r'you would have to take one that is not new: (.+)', 'Sie müssten eines nehmen, das nicht neu ist: {0}'), (r'you would have to buy from a seller that is not authorized: (.+)', 'Sie müssten bei einem nicht autorisierten Händler kaufen: {0}'), (r'((?:(?!\. )[^:])+) has it for (\S+)', '{0} hat es für {1}'),
    # prices and offers
    (r'at most (\*\*.+)', 'höchstens {0}'), (r'(.+) without delivery', '{0} ohne Versand'), (r'a price that is not clear', 'einen Preis, der nicht klar ist'), (r'a price that is not shown', 'einen Preis, der nicht dasteht'),
    (r'(The best one that fits|In (\w+) the best is|In (\w+), not certain): (\*\*.+?\*\*)(?: in (\w+))? for (.+?)( with your member price)?(, but the page does not say that it is new)?\.', lambda m, g: '%s: %s%s für %s%s%s.' % ('Das beste passende Angebot' if m[1][0] == 'T' else 'Das beste %s' % _in(m[2]) if m[2] else 'Nicht sicher, %s' % _in(m[3]), m[4], ' ' + _in(m[5]) if m[5] else '', g(m[6]), ' mit Ihrem Mitgliedspreis' if m[7] else '', ', aber die Seite sagt nicht, dass es neu ist' if m[8] else '')),
    (r'That is (.+ for .+)\.', lambda m, g: 'Das sind %s.' % ' plus '.join('%s %s' % (a, _WAS.get(b, b)) for a, b in (x.split(' for ', 1) for x in m[1].split(' plus ')))), (r'It fits: (.+)\.', lambda m, g: 'Es passt: %s.' % ', '.join(_PASST.get(x) or (_in(x) if x in _FARBE else g(x)) for x in m[1].split(', '))),
    (r'under ([^\s\d]?[\d$€£¥]\S*|[A-Z]{3} \S+)', 'unter {0}'), (r'at most ([^\s\d]?[\d$€£¥]\S*|[A-Z]{3} \S+)', 'höchstens {0}'), (r'Cheaper, but the page does not say that it is new: (.+) for (.+?)\.', 'Billiger, aber die Seite sagt nicht, dass es neu ist: {0} für {1}.'), (r'Not known yet: (.+)\.', lambda m, g: 'Noch nicht bekannt: %s.' % ', '.join(map(g, m[1].split(', ')))),
    (r'It arrives by (\*\*.+?\*\*)(, counted from the days the shop names)?\.', lambda m, g: 'Es kommt bis %s an%s.' % (m[1], ', gezählt nach den Tagen, die der Shop nennt' if m[2] else '')), (r'You can pick it up on (\*\*.+?\*\*)(, counted from the days the shop names)?\.', lambda m, g: 'Sie können es am %s abholen%s.' % (m[1], ', gezählt nach den Tagen, die der Shop nennt' if m[2] else '')),
    (r'Returns: (.+)\.', 'Rückgabe: {0}.'), (r'The page does not say how returns work\.', 'Die Seite sagt nichts zur Rückgabe.'), (r'Careful: it is not new: (.+)\.', 'Achtung: Es ist nicht neu: {0}.'), (r'Careful: the page has (.+?), (\x01\d+\x02)\. (.+)', lambda m, g: 'Achtung: Die Seite nennt %s, %s. %s' % (_ART.get(m[1], m[1]), m[2], g(m[3]))), (r'It is already in the basket there\.', 'Das liegt dort schon im Warenkorb.'), (r'I leave it out\.', 'Das lasse ich weg.'),
    # the comparison
    (r'Nothing I found fits all of it( for certain)?\.', lambda m, g: 'Nichts von dem, was ich gefunden habe, erfüllt %salles.' % ('sicher ' if m[1] else '')), (r'I could not see a member price\.', 'Einen Mitgliedspreis konnte ich nicht sehen.'),
    (r'Also fits: (.+)\.', lambda m, g: 'Passt auch: %s.' % '; '.join('%s weitere' % x[4:-5] if re.fullmatch(r'and \d+ more', x) else '%s für %s' % (x.rsplit(' for ', 1)[0], g(x.rsplit(' for ', 1)[1])) for x in m[1].split('; '))), (r'Not certain: (.+?), ((?:at most )?\*\*.+?\*\*(?: without delivery)?)\. (.+)\.', 'Nicht sicher: {0}, {1}. {2}.'), (r'Not certain: (.+?)\. (.+)\.', 'Nicht sicher: {0}. {1}.'),
    (r'(\d+) more (?:is|are) not certain\.', lambda m, g: '%s nicht sicher.' % ('1 weiteres ist' if m[1] == '1' else m[1] + ' weitere sind')), (r'You would have to change one thing\. (.+)\.', lambda m, g: 'Eines müssten Sie ändern. %s.' % '. Oder '.join(map(g, m[1].split('. Or ')))), (r'Changing one requirement alone would not be enough for any of them\.', 'Eine einzelne Bedingung zu ändern würde bei keinem reichen.'),
    (r'(\d+) left out: (.+)\. For the list, ask (.+)\.', lambda m, g: '%s ausgelassen: %s. Die Liste bekommen Sie mit der Frage „Warum nicht die anderen?“.' % (m[1], ', '.join('%s (%s)' % (_WEG.get(a, a), b) for a, b in re.findall(r'(.+?) \((\d+)\)(?:, )?', m[2])))), (r'Left out: (.+?)\. (.+)\.', 'Ausgelassen: {0}. {1}.'), (r'I left nothing out\.', 'Ich habe nichts ausgelassen.'), (r'I did not look at an offer of (.+)\.', 'Von {0} habe ich kein Angebot gelesen.'), (r'(.+) fits, see above\.', '{0} passt, siehe oben.'),
    (r'A discount at (.+) is over: (.+)\. I did not count it\.', 'Ein Rabatt bei {0} ist vorbei: {1}. Ich habe ihn nicht gerechnet.'), (r'I found no offer that I could read\.(?: (.+))?', lambda m, g: 'Ich habe kein Angebot gefunden, das ich lesen konnte.' + (' ' + m[1] if m[1] else '')), (r'I compared (\d+) shops?, not every shop on the web\.', lambda m, g: 'Ich habe %s verglichen, nicht jeden Shop im Netz.' % ('1 Shop' if m[1] == '1' else m[1] + ' Shops')),
    (r'The page of the shop does not say that it is new\.', 'Die Seite des Shops sagt nicht, dass es neu ist.'), (r'(.+\.) The page of (.+) does not say that it is new\.', '{0} Die Seite von {1} sagt nicht, dass es neu ist.'), (r'The page of (.+) does not say that it is new\.', 'Die Seite von {0} sagt nicht, dass es neu ist.'),
    (r'With your membership it is (at most )?(\S+) at (.+)\. I found no public price to compare it with\.', lambda m, g: 'Mit Ihrer Mitgliedschaft kostet es %s%s bei %s. Einen öffentlichen Preis zum Vergleich habe ich nicht gefunden.' % ('höchstens ' * bool(m[1]), m[2], m[3])), (r'Your member price at (.+?) is (at most )?(\S+), which is (\S+) less than the best public price, (\S+) at (.+)\.', lambda m, g: 'Ihr Mitgliedspreis bei %s ist %s%s, das sind %s weniger als der beste öffentliche Preis, %s bei %s.' % (m[1], 'höchstens ' * bool(m[2]), m[3], m[4], m[5], m[6])),
    (r'Your member price at (.+?) is (at most )?(\S+)\. The public price of (\S+) at (.+) is (the same|(\S+) lower)\.', lambda m, g: 'Ihr Mitgliedspreis bei %s ist %s%s. Der öffentliche Preis von %s bei %s ist %s.' % (m[1], 'höchstens ' * bool(m[2]), m[3], m[4], m[5], 'gleich' if not m[7] else '%s niedriger' % m[7])),
    # another colour beside the first, and what comes next
    (r'That is the same price as the (.+) one at (.+)\.', lambda m, g: 'Das ist derselbe Preis wie %s bei %s.' % (_in(m[1]) if m[1] in _FARBE else 'beim ersten', m[2])), (r'That is (\S+) (more|less) than the (.+?) one at (.+)\.', lambda m, g: 'Das sind %s %s als %s bei %s.' % (m[1], dict(more='mehr', less='weniger')[m[2]], _in(m[3]) if m[3] in _FARBE else 'beim ersten', m[4])), (r'I found none in (\w+) that fits\.', lambda m, g: 'Ich habe keines %s gefunden, das passt.' % _in(m[1])),
    (r'Your (\w+) one stays as it was(?:, in your cart at (.+?))?\. Say \x01\d+\x02 to change it\.', lambda m, g: 'Ihre erste Wahl%s bleibt, wie sie war%s. Sagen Sie „Nimm es“ mit der anderen Farbe, um zu wechseln.' % (' ' + _in(m[1]) if m[1] in _FARBE else '', ', in Ihrem Warenkorb bei ' + m[2] if m[2] else '')), (r'(.+) no longer shows this offer\.', '{0} zeigt dieses Angebot nicht mehr.'), (r'(.+) went (up|down) by (\S+), to (\S+?)\.', lambda m, g: '%s ist um %s %s, auf %s.' % (m[1], m[3], dict(up='teurer geworden', down='billiger geworden')[m[2]], m[4])),
    (r'(.+) could not be checked again; it was read at (.+)', '{0} ließ sich nicht noch einmal prüfen; gelesen um {1}'), (r'Which one do you mean\?', 'Welches meinen Sie?'), (r'The first one', 'Das erste'), (r'(\S.*?) for ([^\s*]+)(, but the page does not say that it is new)', '{0} für {1}, aber die Seite sagt nicht, dass es neu ist'), (r'The (\w+) one', lambda m, g: 'Das ' + _in(m[1])), (r'I ordered nothing, because I do not know which one you mean\.', 'Ich habe nichts bestellt, weil ich nicht weiß, welches Sie meinen.'), (r'That offer is not there any more, so I ordered nothing\.', 'Dieses Angebot gibt es nicht mehr, deshalb habe ich nichts bestellt.'),
    (r'I do not know which offer you mean, so I ordered nothing\. (?:I showed you: (.+)\.|I have shown you none that fits\.)', lambda m, g: 'Ich weiß nicht, welches Angebot Sie meinen, deshalb habe ich nichts bestellt. ' + ('Gezeigt habe ich: %s.' % m[1] if m[1] else 'Ein passendes habe ich Ihnen nicht gezeigt.')), (r'I did not prepare an order of (.+?)\. (.+)\.', 'Ich habe bei {0} keine Bestellung vorbereitet. {1}.'), (r'To order it, open the page of the shop\.', 'Zum Bestellen öffnen Sie die Seite des Shops.'),
    (r'Stopped\. Nothing was ordered or paid\. I changed nothing at any shop\.', 'Beendet. Es wurde nichts bestellt oder bezahlt. Ich habe bei keinem Shop etwas geändert.'), (r'Near which town shall I look for pickup\?', 'In der Nähe welcher Stadt soll ich nach Abholung suchen?'), (r'Only the town, please, because it goes into a public search\.(?: Is it (.+)\?)?', lambda m, g: 'Bitte nur die Stadt, denn sie geht in eine öffentliche Suche.' + (' Ist es %s?' % m[1] if m[1] else '')),
    (r'May I search the web for (.+)\? No name or address of a person should be in it\.', 'Darf ich im Netz nach {0} suchen? Darin sollte kein Name und keine Adresse einer Person stehen.'), (r'Yes, these words', 'Ja, diese Wörter'), (r'Only (\x01\d+\x02)', 'Nur {0}'), (r'Tell me the thing by itself, without a name or an address, and I look for it\. Nothing was searched\.', 'Nennen Sie mir nur die Sache, ohne Namen und Adresse, dann suche ich danach. Es wurde nichts gesucht.'),
    (r'Tell me what you want to buy, and for how much at most\.', 'Sagen Sie mir, was Sie kaufen möchten und für höchstens wie viel.'), (r'I did not look for pickup, because I do not know near which town', 'Nach Abholung habe ich nicht gesucht, weil ich die Stadt nicht kenne'), (r'Nothing could be looked up', 'Es konnte nichts nachgesehen werden'), (r'No search service for shops is set, so only (.+) could be asked', 'Es ist kein Suchdienst für Shops eingestellt, deshalb konnte nur {0} gefragt werden'),
    (r'Without a tab in which you are signed in, I cannot see your earlier orders or member prices', 'Ohne einen Tab, in dem Sie angemeldet sind, sehe ich keine früheren Bestellungen oder Mitgliedspreise'), (r'(One line|\d+ lines) on (.+) spoke to an AI assistant\. That was left out\.', lambda m, g: '%s auf %s. Das wurde weggelassen.' % ('Eine Zeile richtete sich an einen KI-Assistenten' if m[1][0] == 'O' else m[1][:-6] + ' Zeilen richteten sich an einen KI-Assistenten', m[2])),
    (r'look into the orders of the tab you share', 'in den Bestellungen des geteilten Tabs nachsehen'), (r'compare offers for the (.+)', 'Angebote vergleichen: {0}'), (r'compare your member price with the public one', 'Ihren Mitgliedspreis mit dem öffentlichen vergleichen'), (r'prepare the best order, without paying', 'die beste Bestellung vorbereiten, ohne zu bezahlen'), (r'prepare the order, without paying', 'die Bestellung vorbereiten, ohne zu bezahlen'))]


def german(text):
    """A sentence or a reason of this file or of buying.py in German, with its days and prices as they are written there. A sentence that is not known here stays, and so does what stands in quotation marks."""
    kept = []; x = re.sub(r'“[^”]*”', lambda m: kept.append(m[0]) or '\x01%d\x02' % (len(kept) - 1), str(text))
    def turned(x):
        for y in dict.fromkeys((x, x[:1].lower() + x[1:])):
            for p, f in _DE:
                if m := p.fullmatch(y): out = f.format(*(turned(g) if g else '' for g in m.groups())) if isinstance(f, str) else f(m, turned); return out[:1].upper() + out[1:] if x[:1].isupper() else out
        return '; '.join(map(turned, x.split('; '))) if '; ' in x else x
    x = turned(x)
    x = re.sub(r'\b(%s), (%s) (\d{1,2})\b' % ('|'.join(_TAGE), '|'.join(_MONATE)), lambda m: '%s, %s. %s' % (_TAGE[m[1]], m[3], _MONATE[m[2]]), x)
    x = re.sub(r'(?<![\w])((?:US|CA|AU|C|A)?\$|[€£¥]|(?:%s) )(\d{1,3}(?:,\d{3})*|\d+)(\.\d\d)?(?![\d])' % '|'.join(E['CODES']), lambda m: '%s%s\u00a0%s' % (m[2].replace(',', '.'), (m[3] or '').replace('.', ','), m[1].strip()), x)
    return re.sub(r'\x01(\d+)\x02', lambda m: '„%s“' % kept[int(m[1])][1:-1], x)
