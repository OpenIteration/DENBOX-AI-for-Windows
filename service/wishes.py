"""The small closed words of a wish in many languages: how much, in which money, by when, how many, which colour, new or used (docs/CHAT_AGENT.md, “Buying”). Shared by all systems; no model, no web and no clock in here.

deal.py knows these words in English and German. Here the others are turned into those, so that there is one reader and not eight. What the thing is called is an open word: no list has it, and a model may
copy it out of the message (deal.understood). But a figure, a currency, a day and a number of pieces count only if they are read in the person's own message, and that is done here."""
import re, unicodedata

_MARKS = '\u0900-\u0903\u093a-\u094f\u0951-\u0957\u0962\u0963'   # signs of Devanagari, which belong to the word and are no letters for re
_A, _Z = r'(?<![\w%s])' % _MARKS, r'(?![\w%s])' % _MARKS
WORD = re.compile(r'[^\W\d_](?:[\w%s]|[-’\'](?=[^\W\d_]))*' % _MARKS)


def level(text):
    """The message in one way of writing: figures of every script as 0 to 9, and Hindi and Nepali without the dots that some keyboards leave out."""
    t = unicodedata.normalize('NFC', str(text).replace('\u200d', '').replace('\u200c', '')).replace('\u093c', '').replace('\u0901', '\u0902')
    return ''.join(str(unicodedata.digit(c)) if c.isdigit() and not c.isascii() and unicodedata.category(c) == 'Nd' else c for c in t)


def _low(c):
    b = unicodedata.normalize('NFD', c)[0]; b = b if b.isascii() else c
    return "'" if c in '’‘´`' else x if len(x := b.lower()) == 1 else c


def low(t): return ''.join(map(_low, t))   # small letters without accents, and exactly as long as before
def _re(p, flags=0): return re.compile(_A + '(?:' + low(level(p)) + ')' + _Z, flags)


# ---- which languages a message is written in
_SIGNS_OF = {
    'en': 'i me my the a an is are for find get buy need want new one under with and of to please look it can you some',
    'de': 'ich mir mich der die das den ein eine einen ist sind fur mit und bitte brauch brauche such suche besorg kauf hol bis unter neue neuen neues hochstens nicht mal nen ne',
    'es': 'necesito quiero busco buscame encuentra encuentrame dame compra comprame una unos unas por menos hasta para maximo mas los las el la de que con como mucho falta hace mano se me mi pero mejor nueva nuevo nuevas nuevos entre y barato barata otro sitio vale del en',
    'fr': "il faut me je cherche trouve moins pour une des un le la les est sans mon ma mes plus de du achete acheter besoin veux voudrais jusqu'a neuf neuve pas cher en avec ailleurs plutot maximum d'ici avant entre et",
    'it': 'vorrei cerco mi serve servono trovami compra comprami meno di un una uno gli della nuovo nuova massimo per entro con non piu fino euro il la',
    'pt': 'preciso quero procuro um uma uns umas ate menos de para nao mais maximo compra compre me novo nova no na por com o os',
    'hi': 'mujhe muje mujhko chahiye chaiye chahie chahiyen hai ke ka ki ko se kam tak andar naya nayi naye nai nahi nahin nhi mera meri mere dila mangwa mangva manga kharab gaya gayi bhai yaar wala wali wale kharidna lena sasta saste achha accha acha ek hazaar hazar rupaye rupay dikhao dhundo zyada jyada hua do kal hain',
    'ne': 'malai chahiyo chaiyo chahiyeko samma bhanda bhitra hajar euta duita mero khojideu khojdinu kina kinideu kinidinu dinus bigriyo chha cha saya naya lai yo hamilai rupaiya parsi bholi ko'}
_FIRM = {'es': 'necesito quiero busco buscame encuentrame comprame hasta', 'fr': "faut cherche moins jusqu'a voudrais neuve", 'it': 'vorrei cerco servono trovami comprami entro fino', 'pt': 'preciso quero procuro ate',
         'hi': 'mujhe muje mujhko chahiye chaiye chahie chahiyen mangwa mangva hazaar hazar rupaye rupay kharidna nahin nhi dikhao zyada jyada sasta saste wala wali wale andar tak', 'ne': 'malai chahiyo chaiyo samma bhanda bhitra khojideu khojdinu kinideu kinidinu hajar euta duita hamilai'}
_SIGNS_OF, _FIRM = ({k: set(v.split()) for k, v in d.items()} for d in (_SIGNS_OF, _FIRM))
_NEPALI = _re('भन्दा|सम्म|चाहियो|चाहिएको|मलाई|मेरो|भित्र|एउटा|दुईटा|दुई|छ|भयो|बिग्रियो|नयां|किनिदेऊ|किनिदिनुस्|हामीलाई|खोजिदेऊ|भोलि|पर्सि|हजुर|रुपैयां|सय|कालो|रातो')


def tongues(text):
    """The languages of a message, the surest first: 'en', 'de', 'es', 'fr', 'it', 'pt', 'hi', 'ne'. Hindi and Nepali also in Latin letters, and mixed with English."""
    f = low(level(text)); ws = re.findall(r"[a-z]+(?:'[a-z]+)?", f); out = {}
    if re.search('[\u0904-\u0939]', f): out['ne' if _NEPALI.search(f) else 'hi'] = 50
    for k, signs in _SIGNS_OF.items():
        n = sum(w in signs for w in ws); firm = sum(w in _FIRM.get(k, ()) for w in ws)
        if k in ('en', 'de') and n or firm or n > 1: out[k] = max(out.get(k, 0), n + 2 * firm)
    most = max(out.values(), default=0); return sorted((k for k, n in out.items() if n * 2 >= most or k in ('en', 'hi', 'ne')), key=lambda k: -out[k])


# ---- numbers in words
def _numbers():
    out = {}
    def put(text, *lang):
        for part in text.split(','):
            n, *ws = part.split()
            for w in ws:
                for k in lang: out.setdefault(k, {})[low(level(w))] = float(n)
    put('1 one,2 two,3 three,4 four,5 five,6 six,7 seven,8 eight,9 nine,10 ten,11 eleven,12 twelve,13 thirteen,14 fourteen,15 fifteen,16 sixteen,17 seventeen,18 eighteen,19 nineteen,20 twenty,30 thirty,40 forty fourty,50 fifty,60 sixty,70 seventy,80 eighty,90 ninety,100 hundred,1000 thousand k grand', 'en')
    put('1 ein eine einen eins,2 zwei zwo,3 drei,4 vier,5 fünf fuenf,6 sechs,7 sieben,8 acht,9 neun,10 zehn,11 elf,12 zwölf,13 dreizehn,14 vierzehn,15 fünfzehn,16 sechzehn,17 siebzehn,18 achtzehn,19 neunzehn,20 zwanzig,30 dreißig dreissig,40 vierzig,50 fünfzig fuenfzig,60 sechzig,70 siebzig,80 achtzig,90 neunzig,100 hundert,1000 tausend', 'de')
    put('1 un uno una,2 dos,3 tres,4 cuatro,5 cinco,6 seis,7 siete,8 ocho,9 nueve,10 diez,11 once,12 doce,13 trece,14 catorce,15 quince,16 dieciséis,17 diecisiete,18 dieciocho,19 diecinueve,20 veinte,21 veintiuno,22 veintidós,25 veinticinco,30 treinta,40 cuarenta,50 cincuenta,60 sesenta,70 setenta,80 ochenta,90 noventa,100 cien ciento cientos,200 doscientos doscientas,300 trescientos trescientas,400 cuatrocientos,500 quinientos quinientas,600 seiscientos,700 setecientos,800 ochocientos,900 novecientos,1000 mil', 'es')
    put('1 un une,2 deux,3 trois,4 quatre,5 cinq,6 six,7 sept,8 huit,9 neuf,10 dix,11 onze,12 douze,13 treize,14 quatorze,15 quinze,16 seize,20 vingt vingts,30 trente,40 quarante,50 cinquante,60 soixante,70 septante,80 huitante octante,90 nonante,100 cent cents,1000 mille', 'fr')
    put('1 un uno una,2 due,3 tre,4 quattro,5 cinque,6 sei,7 sette,8 otto,9 nove,10 dieci,12 dodici,15 quindici,20 venti,25 venticinque,30 trenta,35 trentacinque,40 quaranta,50 cinquanta,60 sessanta,70 settanta,80 ottanta,90 novanta,100 cento,200 duecento,300 trecento,1000 mille mila', 'it')
    put('1 um uma,2 dois duas,3 três,4 quatro,5 cinco,6 seis,7 sete,8 oito,9 nove,10 dez,12 doze,15 quinze,20 vinte,30 trinta,40 quarenta,50 cinquenta,60 sessenta,70 setenta,80 oitenta,90 noventa,100 cem cento,200 duzentos,300 trezentos,500 quinhentos,1000 mil', 'pt')
    put('1 ek एक,2 do दो,3 teen तीन,4 chaar char चार,5 paanch panch पांच,6 chhe chhah छह छः छे,7 saat सात,8 aath आठ,9 nau नौ,10 das dus दस,11 gyarah ग्यारह,12 barah baarah बारह,15 pandrah पंद्रह पन्द्रह,20 bees बीस,25 pachees pachis पच्चीस,30 tees तीस,35 paintis पैंतीस,40 chalis chaalis चालीस,45 paintalis पैंतालीस,50 pachas pachaas पचास,60 saath sath साठ,70 sattar सत्तर,75 pachattar पचहत्तर,80 assi अस्सी,90 nabbe नब्बे,100 sau सौ,1000 hazaar hazar hajaar hajar hazzar हजार हज़ार,100000 lakh lac लाख,1.5 dedh डेढ़,2.5 dhai dhaai ढाई', 'hi')
    put('1 ek euta एक एउटा,2 dui duita duitaa दुई दुईटा दुइटा,3 tin tinta teen तीन तीनटा तीनवटा,4 char chaar चार चारवटा,5 panch paanch पांच,6 chha छ,7 saat सात,8 aath आठ,9 nau नौ,10 das दश दस,12 barha बाह्र,15 pandhra पन्ध्र,20 bis बीस,25 pachis पच्चीस,30 tis तीस,40 chalis चालीस,50 pachas पचास,60 sathi साठी,70 sattari सत्तरी,80 asi असी,90 nabbe नब्बे,100 saya saye सय,1000 hajar hazar hajaar हजार,100000 lakh लाख', 'ne')
    return out


NUMBERS = _numbers()
_JOINS = dict(en=('and',), es=('y',), fr=('et',), pt=('e',), it=('e',))
_DE_BIG = re.compile(r'(?:(?P<h>[a-z]*?)hundert)?(?:und)?(?:(?P<e>ein|zwei|drei|vier|funf|sechs|sieben|acht|neun)und)?(?P<t>[a-z]*)')


def _word(w, lang):
    """The value of one word in a language, or None. German writes 250 as one word."""
    ns = NUMBERS[lang]
    if w in ns: return ns[w]
    if lang != 'de' or len(w) > 40 or not (m := _DE_BIG.fullmatch(w)) or not (m['h'] is not None or m['e']): return None
    n = (ns.get(m['h'], 1 if not m['h'] else None) if m['h'] is not None else 0)
    if n is None or m['t'] and m['t'] not in ns or m['e'] and ns.get(m['t'], 0) < 20: return None
    return n * 100 + (ns[m['e']] if m['e'] else 0) + (ns[m['t']] if m['t'] else 0)


def _spell(f, langs):
    """Every number that is written in words: [(value, from, to)]."""
    ws = [(m[0], m.start(), m.end()) for m in re.finditer(r'[^\W\d_](?:[^\W\d_]|[%s])*' % _MARKS, f)]; out = []
    for lang in langs:
        i = 0
        while i < len(ws):
            vs, j = [], i
            while j < len(ws) and (not vs or re.fullmatch(r'[\s-]+', f[ws[j - 1][2]:ws[j][1]])):
                v = _word(ws[j][0], lang)
                if v is None and vs and ws[j][0] in _JOINS.get(lang, ()) and j + 1 < len(ws) and _word(ws[j + 1][0], lang) is not None: j += 1; continue
                if v is None or vs and vs[-1] < 100 and v < 100 and v >= vs[-1] and not (lang == 'fr' and (vs[-1], v) == (4, 20) or lang == 'en' and len(vs) == 1 and vs[0] < 10 <= v): break   # “five six” are two numbers
                vs.append(v); j += 1
            if not vs: i += 1; continue
            total = now = 0
            for v in vs:
                if v >= 1000: total += (now or 1) * v; now = 0
                elif v == 100: now = (now or 1) * 100 if now < 100 else now + 100
                elif lang == 'fr' and v == 20 and now % 100 == 4: now += 76   # quatre-vingts
                elif lang == 'en' and 0 < now < 10 and 10 <= v < 100: now = now * 100 + v   # “two fifty”
                else: now += v
            out.append((total + now, ws[i][1], ws[j - 1][2])); i = j
    return sorted(set(out), key=lambda x: (x[1], -x[2]))


_FIGURE = re.compile(r"(?<![\w.,])\d{1,3}(?:[., '\u00a0\u202f]\d{2,3})+(?:[.,]\d{1,2})?(?![\d])|(?<![\w.,])\d+(?:[.,]\d{1,2})?(?![\d])")
_TIMES_ = _re('k|t|tsd|grand|thousand|hundred|tausend|hundert|mil|mille|mila|hazaar|hazar|hajaar|hajar|sau|lakh|lac|saya|हजार|सौ|लाख|सय')
_TIMES = {**{low(level(w)): n for n, ws in ((1000, 'k t tsd grand thousand tausend mil mille mila hazaar hazar hajaar hajar हजार'), (100, 'hundred hundert sau saya सौ सय'), (100000, 'lakh lac लाख')) for w in ws.split()}}


def figure(x):
    """What a figure means as it is written: 1.299,00 and 1,299.00 and 1 299 and 1,50,000. None if it cannot be read in one way."""
    x = re.sub(r"[ '\u00a0\u202f]", '', x); m = re.fullmatch(r'(.*?)(?:([.,])(\d+))?', x); head, dot, tail = m[1], m[2], m[3] or ''
    if dot and '.' in x and ',' in x: return float(re.sub('[.,]', '', head) + '.' + tail) if head.count(dot) == 0 and len(tail) < 3 else None
    parts = re.split('[.,]', x)
    if len(parts) == 1: return float(x)
    if len(parts[-1]) == 3 and all(len(p) in (2, 3) for p in parts[1:]) and len(parts[0]) < 4: return float(''.join(parts))
    return float(head + '.' + tail) if len(parts) == 2 else None


# ---- which money
_CUR = [(cur, _re(p)) for cur, p in (
    ('EUR', r'euros?|eur|eurs|euronen|यूरो|युरो'), ('MXN', r'pesos mexicanos|mxn'), ('USD', r"dollars?(?: americains?)?|dollers?|dolares(?: americanos)?|dolar|dollari|bucks?|usd|डॉलर|डलर"), ('GBP', r'quid|pounds?|gbp|libras(?: esterlinas)?|livres(?: sterling)?|sterline|pfund|पाउंड'),
    ('NPR', r'npr|nepali rupees?|rupaiya|rupaiyan|रुपैयां|रुपिया|रुपियाँ|ने\.?रु\.?'), ('INR', r'inr|indian rupees?|rupees?|rupaye|rupaya|rupay|rupiya|rupye|rupaiye|rupies?|rs|रुपये|रुपए|रुपया|रुपयों|रूपये|रु'),
    ('CHF', r'chf|franken|francs(?: suisses)?|fr'), ('JPY', r'yen|jpy'), ('BRL', r'reais|brl'), ('?', r'pesos?|kronen|kroner|coronas|couronnes|dinars?|dirhams?'))]
_SIGN = {'us$': 'USD', '€': 'EUR', '£': 'GBP', '$': 'USD', '₹': 'INR', '¥': 'JPY', '₩': 'KRW', '₨': 'INR', 'रु': 'INR', 'रु.': 'INR', 'rs.': 'INR', 'rs': 'INR', 'npr': 'NPR', 'inr': 'INR'}
_CODES = 'USD EUR GBP JPY INR KRW CAD AUD NZD CHF SEK NOK DKK PLN CZK HUF SGD HKD CNY MXN BRL KWD BHD JOD OMR TND VND CLP ISK NPR'.split()
_AHEAD = re.compile(r'(?:(?<![\w%s])(us\$|npr\.?|inr|rs\.?|रु\.?|%s)|([€£$₹¥₩₨]))\s*$' % (_MARKS, '|'.join(c.lower() for c in _CODES)))


def _money(f, a, b, langs):
    """(currency, from, to) of the figure between a and b, with the sign that stands beside it. '?' for a money that several countries have."""
    home = lambda c: 'NPR' if c == 'INR' and 'ne' in langs else c   # a rupee is that of the country whose language it is
    if m := _AHEAD.search(f[:a]): w = (m[1] or m[2]).rstrip('.'); return home(_SIGN.get(w) or w.upper()) if m[0].strip() not in ('₹', 'inr') else 'INR', m.start(), b
    if m := re.match(r'\s*([€£$₹¥₩₨])(?!\w)', f[b:]): return home(_SIGN[m[1]]) if m[1] != '₹' else 'INR', a, b + m.end()
    if m := re.match(r'[\s-]*(?:de |d\')?(%s)(?!\w)' % '|'.join(c.lower() for c in _CODES), f[b:]): return m[1].upper(), a, b + m.end()
    s = re.match(r"[\s-]*(?:de |d')?", f[b:]).end()
    for cur, r in _CUR:
        if m := r.match(f, b + s): return home(cur) if cur != 'INR' or 'indian' not in m[0] else cur, a, m.end() + (1 if f[m.end():m.end() + 1] == '.' and m[0] in ('rs', low(level('रु'))) else 0)
    return '', a, b


# ---- what a figure is meant to be: the most, or the least
_PRE = {
    'en': dict(under='under|below|less th[ae]n|cheaper th[ae]n|beneath', most=r'up ?to|at (?:the )?most|max(?:imum)?(?: of| is)?|(?:no|not|nothing) (?:more|higher) th[ae]n|(?:not|nothing) (?:over|above)|(?:cap|keep|limit)(?: it| that| them)? (?:at|to|under|below)|within|(?:my |our )?(?:budget|limit)(?: is| of|:)?|tops', least='at least|min(?:imum)?|(?:no|not) less than', over='over|above|more than|from'),
    'de': dict(under='unter|weniger als|günstiger als|billiger als', most='bis(?: zu)?|höchstens|hoechstens|maximal|max|(?:nicht|nich|net) (?:mehr als|über|teurer als)|(?:mein )?(?:budget|limit)(?: ist| von|:)?', least='mindestens|nicht unter|ab', over='über|mehr als'),
    'es': dict(under='(?:por )?(?:menos|debajo) de|por debajo de|inferior a', most='hasta|como (?:máximo|mucho)|máximo(?: de)?|max|(?:que )?no (?:más de|pasen? de|supere|cueste más de)|tope(?: de)?|(?:mi )?presupuesto(?: es(?: de)?| de|:)?', least='al menos|como mínimo|mínimo|a partir de|desde|no menos de', over='más de'),
    'fr': dict(under="(?:à |pour )?moins (?:de|d')|en dessous de|sous(?: les)?", most="jusqu'à|jusqua|au (?:maximum|max|plus)|maximum(?: de)?|max|(?:pas|sans) (?:plus (?:de|que)|dépasser)|(?:mon |un )?budget(?: est)?(?: de|:)?", least="au moins|(?:au )?minimum|à partir de|pas moins de", over="plus de"),
    'it': dict(under='(?:a )?meno di|sotto (?:i|gli)|sotto', most='fino a|al massimo|massimo|max|non (?:più di|oltre)|entro (?:i|gli)|(?:il mio )?budget(?: è| di)?', least='almeno|minimo|a partire da', over='più di|oltre'),
    'pt': dict(under='(?:por )?menos de|abaixo de', most='até|no máximo|máximo(?: de)?|max|não mais (?:de|que)|(?:meu )?orçamento(?: é| de)?', least='pelo menos|no mínimo|a partir de', over='mais de|acima de'),
    'hi': dict(under='under|below', most='max(?:imum)?|(?:mera |मेरा )?(?:budget|बजट)(?: hai| है)?|zyada se zyada|jyada se jyada|ज्यादा से ज्यादा|अधिकतम|up ?to', least='kam se kam|कम से कम|minimum', over='over'),
    'ne': dict(under='under', most='max(?:imum)?|(?:mero |मेरो )?(?:budget|बजेट)|badhima|badhi ma|बढीमा', least='kamtima|कम्तीमा|कम्तिमा', over='over')}
_POST = {
    'en': dict(most='tops|max(?:imum)?|at (?:the )?most|or (?:less|under|below|cheaper)|(?:(?:is|are|as|would be) )?(?:(?:my|the|our) )?(?:absolute |upper )?(?:limit|budget|max(?:imum)?|ceiling|most)'), 'de': dict(most='(?:ist|sind|ware|waren|als) (?:mein\\w* |das |die )?(?:limit|budget|maximum|grenze|obergrenze|hochstes)|maximal|höchstens|max|maximum|oder (?:weniger|günstiger|billiger)|tops|obergrenze|(?:reicht|darf es) höchstens'),
    'es': dict(most='(?:es|son) (?:mi |el )?(?:límite|tope|máximo|presupuesto)|como (?:mucho|máximo)|máximo|máx|max|o menos|a lo sumo|tope|de presupuesto'), 'fr': dict(most="(?:c'est|est|sont) (?:mon |le )?(?:max|maximum|budget|limite|plafond)|(?:grand |au )?(?:maxi|max|maximum)|au (?:grand )?(?:max|maximum|plus)|tout au plus|ou moins|de budget"), 'it': dict(most='(?:al )?massimo|max|o meno|di budget'), 'pt': dict(most='(?:no )?máximo|max|ou menos'),
    'hi': dict(under='se (?:kam|neeche|niche|nicha)(?: me| mein| ka| ki| ke)?|(?:से|इससे) (?:कम|नीचे)(?: में| मे| का| की| के)?|(?:ke|k) (?:neeche|niche)|के नीचे', most='mein|me|में|मे|(?:ke|k|me|mein) (?:andar|ander|andr|bheetar|bhitar)|के (?:अंदर|अन्दर|भीतर)|tak(?: ka| ki| ke| me| mein)?|तक(?: का| की| के| में)?|se (?:zyada|jyada|jada|zada|adhik|upar|uper) (?:ka |ki |ke )?(?:nahi|nahin|nhi|na|mat|nai)(?: ho| hona chahiye)?|से (?:ज्यादा|अधिक|ऊपर) (?:का |की |के )?(?:नहीं|नही|ना|न|मत)|max', over='se (?:zyada|jyada|adhik|upar)|से (?:ज्यादा|अधिक|ऊपर)'),
    'ne': dict(under='bhanda (?:kam|tala|sasto)(?: ma| ko)?|भन्दा (?:कम|तल|सस्तो)(?: मा| को)?|भन्दा कममा', most='samma|sama|सम्म(?:को|मा)?|bhitra(?:ko)?|भित्र(?:को)?|bhanda (?:badhi|bhadi|mathi|dherai) (?:hoina|haina|nahos|nahune|na)|भन्दा (?:बढी|माथि|धेरै) (?:होइन|हैन|नहोस्|नहुने|न)|max|ko budget|को बजेट', over='bhanda (?:badhi|bhadi|mathi)|भन्दा (?:बढी|माथि)')}
_RULE = dict(under='under', most='at most', least='at least', over='over')
_PRE_, _POST_ = ({k: [(_RULE[r], re.compile((_A + '(?:%s)' % low(level(p)) + end) if ahead else r'[\s,]*(?:%s)' % low(level(p)) + _Z)) for r, p in d.items()] for k, d in t.items()} for t, ahead, end in ((_PRE, True, r"(?:\s+(?:like|about|around|etwa|so|rund|unos|unas|los|les|about the|quelque|lagbhag|i|the|only|just|von|of|is))?[\s:]*$"), (_POST, False, '')))
_IT = r"(?:make (?:it|that|them)|set (?:it|that|the (?:limit|budget))(?: to| at)?|change (?:it|that|the (?:limit|budget))? ?to|(?:raise|lower|bump|push|drop|bring|increase|reduce)(?: (?:it|that|the (?:limit|budget)))?(?: up| down)?(?: to)?|go(?: up| down)? to|let'?s say|say|mach(?:e|en)?(?: sie)? (?:es |das |mal )?|sagen wir(?: mal)?|geh(?:e|en)? (?:mal )?auf|setz\w*(?: es| das)?(?: auf)?|ponlo en|que sean|sube(?:lo)? a|baja(?:lo)? a|disons|mets|mettons|facciamo|diciamo|kar do|karo)"
_WONT = re.compile(r"[^,.;!?]{0,24}(?<!\w)(?:nicht|not|won't|wont|don't|no|pas|nahi)(?!\w)[^,.;!?]{0,16}?(?<!\w)(?:aus|ausgeben|zahlen|bezahlen|spend\w*|pay\w*|going to)(?!\w)")
_MAKE = re.compile(_A + _IT + r'\s*$')
_BARE_END = re.compile(r"\s*(?:$|[,;!?)]|\.(?:\s|$)|(?:please|pls|plz|bitte|then|now|instead|incl\w*|with|for|if|and|or|but|und|oder|mejor|mieux|meglio|better|besser|lieber|would|ware|waren|mit|inkl\w*|dann|jetzt|statt\w*|por|para|pour|s'il|per|ok|okay|thanks?|danke|chahiye|chalega|hoga|karo|kar|draus|daraus|mal|total|altogether|insgesamt|all|max|reicht)(?!\w))")


_RANGE = _re('to|-|–|bis|a|et|y|e|and|und|se|dekhi|से|देखि'); _FROM = re.compile(_A + '(?:(?:somewhere |anything )?(?:between|from)|zwischen|von|entre|de|tra|da)\\s*$')


def purse(text, cur='', langs=None):
    """Every amount in a message: [dict(n, cur, rule, a, b)]. n is a number, cur a code, '?' or '', rule 'under', 'at most', 'at least', 'over' or ''. cur: the money that was spoken of before; with it “under 270” is an amount too.
    A figure without money and without such a word is not an amount: it could be a size, a year or a number of pieces. A money that nobody named has the cur ''."""
    f = low(level(text)); langs = tongues(text) if langs is None else langs; ks = list(dict.fromkeys([*langs, 'en', 'de'] if not set(langs) - {'en', 'de'} else [*langs, 'en'])); out, found = [], []
    for m in _FIGURE.finditer(f):
        n, b = figure(m[0]), m.end()
        if (t := re.match(r'[ -]?', f[b:])) is not None and (x := _TIMES_.match(f, b + t.end())): n, b = n and n * _TIMES[x[0]], x.end()
        elif re.match(r'(?:k|t)(?!\w)', f[b:]): n, b = n and n * 1000, b + 1
        if n: found.append((n, m.start(), b))
    found += [x for x in _spell(f, ks) if not any(a < x[2] and x[1] < b for _, a, b in found)]; last = -1; found.sort(key=lambda x: (x[1], -x[2]))
    for i, (n, a, b) in enumerate(found):
        if a < last: continue
        c, a_, b_ = _money(f, a, b, langs); rule, a2, b2 = '', a_, b_
        if i + 1 < len(found) and found[i + 1][0] > n and _RANGE.fullmatch(f[b_:found[i + 1][1]].strip(' €$£₹')) and _money(f, *found[i + 1][1:], langs)[0]:   # “250 to 300 euros”: the upper end is the most
            n, _, b = found[i + 1]; c, _, b_ = _money(f, found[i + 1][1], b, langs); m = _FROM.search(f[:a_]); rule, a2, b2 = 'at most', m.start() if m else a_, b_
        for k in ks:
            if rule: break
            for r, p in _PRE_[k]:
                if (m := p.search(f[max(0, a_ - 40):a_])) and not (rule in ('at most', 'at least') and r in ('over', 'under')): rule, a2 = r, max(0, a_ - 40) + m.start()
        for k in ks:
            if rule: break
            for r, p in _POST_[k]:
                if m := p.match(f, b_): rule, b2 = r, m.end(); break
        if rule == 'over' and _WONT.match(f, b2): rule = 'at most'   # “more than forty I will not spend”
        if not c:
            if not rule and cur and n > 12 and (m := _MAKE.search(f[:a_])): rule, a2 = 'at most', m.start()
            if not rule or n < 2 or not _BARE_END.match(f, b2) and not (n >= 100 and set(langs) & set(HOME)): continue   # “under 40 cm”, “bis 20 Uhr” and “max two of them” are no money
            if n < 13 and re.search(r'(?:by|bis|until|before|vor|hasta|tak|samma)\W*$', f[a2:a_]): continue
        out.append(dict(n=n, cur=c, rule=rule, a=a2, b=b2)); last = b2
    return out


# ---- colours, new or used, days
_HUES = {
    'es': 'black negro negra negros negras,white blanco blanca blancos blancas,red rojo roja rojos rojas,blue azul azules celeste,green verde verdes,yellow amarillo amarilla amarillos amarillas,grey gris grises,brown marrón marrones café,pink rosa rosado rosada,purple morado morada violeta,orange naranja,silver plateado plateada plata,gold dorado dorada',
    'fr': 'black noir noire noirs noires,white blanc blanche blancs blanches,red rouge rouges,blue bleu bleue bleus bleues,green vert verte verts vertes,yellow jaune jaunes,grey gris grise grises,brown marron brun brune,pink rose roses,purple violet violette mauve,silver argenté argentée,gold doré dorée',
    'it': 'black nero nera neri nere,white bianco bianca bianchi bianche,red rosso rossa rossi rosse,blue blu azzurro azzurra,green verde verdi,yellow giallo gialla gialli gialle,grey grigio grigia grigi grigie,brown marrone,pink rosa,purple viola,orange arancione,silver argento,gold dorato oro',
    'pt': 'black preto preta pretos pretas,white branco branca brancos brancas,red vermelho vermelha vermelhos vermelhas,blue azul azuis,green verde verdes,yellow amarelo amarela,grey cinza cinzento,brown marrom castanho,pink rosa,purple roxo roxa,silver prateado prata,gold dourado',
    'hi': 'black kala kaala kali kaali kale kaale काला काली काले,white safed safaid सफेद,red laal lal लाल,blue neela nila neeli neele नीला नीली नीले,green hara hari hare हरा हरी हरे,yellow peela pila peeli pili पीला पीली पीले,grey salety स्लेटी,brown bhura bhoora bhuri भूरा भूरी भूरे,pink gulabi गुलाबी,purple baingani jamuni बैंगनी जामुनी,orange narangi नारंगी,gold sunehra सुनहरा,silver chandi चांदी',
    'ne': 'black kalo kaalo kali कालो काली,white seto सेतो,red rato raato rati रातो राती,blue nilo neelo नीलो निलो,green hariyo हरियो,yellow pahelo pahenlo पहेंलो पहेलो,brown khairo खैरो,pink gulabi गुलाबी,purple pyaji प्याजी'}
_FRESH = {'es': 'nuev[oa]s?', 'fr': 'neu(?:f|ve|fs|ves)|nouve(?:au|lle)s?', 'it': 'nuov[oaie]', 'pt': 'nov[oa]s?', 'hi': 'nay[aei]+|nai|nayi|नया|नई|नयी|नए|नये', 'ne': 'nay[ao]n?|नयां|नया|नयाँ'}
_WORN = {'es': 'de segunda mano|segunda mano|usad[oa]s?|reacondicionad[oa]s?|de ocasión', 'fr': "d'occasion|occasion|(?:re|ré)conditionnée?s?|de seconde main|seconde main|usagée?s?", 'it': 'usat[oaie]|di seconda mano|ricondizionat[oaie]', 'pt': 'usad[oa]s?|de segunda mão|recondicionad[oa]s?', 'hi': 'second ?hand|purana|purani|purane|पुराना|पुरानी|पुराने|सेकंड ?हैंड|used', 'ne': 'purano|पुरानो|second ?hand'}
_NOPE = _re("no|sin|ni|pas|sans|non|senza|nao|sem|nahi|nahin|nhi|mat|bina|नहीं|नही|मत|बिना|hoina|haina|होइन|हैन|not|nicht|kein\\w*|ohne|without")
_DAY = {
    'es': 'today hoy,tomorrow mañana,day after tomorrow pasado mañana,Monday lunes,Tuesday martes,Wednesday miércoles,Thursday jueves,Friday viernes,Saturday sábado,Sunday domingo',
    'fr': "today aujourd'hui,tomorrow demain,day after tomorrow après-demain,Monday lundi,Tuesday mardi,Wednesday mercredi,Thursday jeudi,Friday vendredi,Saturday samedi,Sunday dimanche",
    'it': 'today oggi,tomorrow domani,day after tomorrow dopodomani,Monday lunedì,Tuesday martedì,Wednesday mercoledì,Thursday giovedì,Friday venerdì,Saturday sabato,Sunday domenica',
    'pt': 'today hoje,tomorrow amanhã,Monday segunda-feira segunda,Tuesday terça-feira terça,Wednesday quarta-feira quarta,Thursday quinta-feira quinta,Friday sexta-feira sexta,Saturday sábado,Sunday domingo',
    'hi': 'today aaj आज,tomorrow kal कल,day after tomorrow parso parson परसों,Monday somvar somwar monday सोमवार,Tuesday mangalvar mangalwar tuesday मंगलवार,Wednesday budhvar budhwar wednesday बुधवार,Thursday guruvar guruwar thursday गुरुवार,Friday shukravar shukrawar friday शुक्रवार,Saturday shanivar shaniwar saturday शनिवार,Sunday ravivar raviwar itvar sunday रविवार इतवार',
    'ne': 'today aaja आज,tomorrow bholi भोलि,day after tomorrow parsi पर्सि,Monday sombar सोमबार,Tuesday mangalbar मंगलबार,Wednesday budhabar बुधबार,Thursday bihibar बिहीबार बिहिबार,Friday sukrabar shukrabar शुक्रबार,Saturday sanibar shanibar शनिबार,Sunday aaitabar आइतबार'}
_BY = {'es': (r'(?:para|hasta|antes del?|a más tardar)(?: el| la)?(?: próximo)? ', ''), 'fr': (r"(?:pour|d'ici|avant|au plus tard)(?: le)? ", ''), 'it': (r'(?:per|entro|prima di)(?: il| la)? ', ''), 'pt': (r'(?:para|até|antes de)(?: o| a)? ', ''), 'hi': (r'(?:by )?', ' (?:tak|se pehle|ko|तक|से पहले|को)'), 'ne': ('', ' ?(?:samma|bhitra|agadi|सम्म|भित्र|अगाडि)')}
_BEFORE = _re("antes(?: del?)?|avant|prima di|se pehle|से पहले|agadi|अगाडि")


def _table(d): return {k: {low(level(w)): p.split()[0] for p in v.split(',') for w in p.split()[1:]} for k, v in d.items()}


def _days(v):
    out = {}
    for p in v.split(','):
        head = 'day after tomorrow' if p.startswith('day after') else p.split()[0]
        ws = p[len(head):].split(); ws = [' '.join(ws)] if head == 'day after tomorrow' and ws[0] == 'pasado' else ws
        for w in ws: out[low(level(w))] = head
    return out


HUES = _table(_HUES)
_HUE = {k: _re('|'.join(sorted(map(re.escape, v), key=len, reverse=True))) for k, v in HUES.items()}
_FRESH_, _WORN_ = {k: _re(v) for k, v in _FRESH.items()}, {k: _re(v) for k, v in _WORN.items()}
DAYS = {k: _days(v) for k, v in _DAY.items()}
_LATEST = re.compile(_A + r'(?:allerspatestens|spatestens|bis spatestens)(?: am| bis)? (?=(?:heute|morgen|ubermorgen|montag|dienstag|mittwoch|donnerstag|freitag|samstag|sonntag|\d)(?!\w))')
for _k in HUES:   # the closed words tell the language too
    _SIGNS_OF[_k] |= {w for d in (HUES[_k], NUMBERS[_k], DAYS[_k]) for w in d if w.isascii() and ' ' not in w} - _SIGNS_OF['en'] - _SIGNS_OF['de'] - set(NUMBERS['en']) - {'an'}
_DAYS = {k: re.compile(_A + low(level(_BY[k][0])) + '(?P<d>%s)' % '|'.join(sorted(map(re.escape, v), key=len, reverse=True)) + low(level(_BY[k][1])) + _Z + '(?! en (?:huit|quinze))') for k, v in DAYS.items()}
_GERMAN_DAY = re.compile(_A + r'(?:am |schon |bis |spatestens )*(?P<d>heute|morgen|ubermorgen|montag|dienstag|mittwoch|donnerstag|freitag|samstag|sonntag)(?= (?:da sein|da|hier|ankommen|geliefert|bei mir|eintreffen)(?!\w))')


HOME = dict(hi='INR', ne='NPR')   # who counts in hazaar and names no money means rupees; it is shown with the wish


_DAYNAMES = 'tomorrow Monday Tuesday Wednesday Thursday Friday Saturday Sunday Montag Dienstag Mittwoch Donnerstag Freitag Samstag Sonntag'.split(); _DAYLOW = {low(d) for d in _DAYNAMES}
_TYPED = re.compile(r'((?<![\w])(?:by|until|till|before|on|it|them|bis|am|next|this|for|here|vor) )([^\W\d_]{5,10})(?!\w)', re.I)
_NEEDED = re.compile(_A + r'((?:need(?:ed)?|want|have|get|arrives?|arriving|delivered|here)(?: it| them| that| this)?)(?: on| for| in time for)? (?P<d>today|tomorrow|monday|tuesday|wednesday|thursday|friday|saturday|sunday)(?!\w)')


def english(text, known=None, cur='', near=0, langs=None):
    """The message with its closed words as deal.py knows them: “2 hazaar ke andar” is “at most 2000 INR”, “para el viernes” is “by Friday”. The rest stays as it was typed. known(text): whether the readers of deal.py find a limit by themselves;
    then an English or German message is left alone. cur, near: the money of the limit so far, and how much it was; a bare figure far from it is none."""
    t = level(text)
    if len(t) > 2000: return t
    t = _TYPED.sub(lambda m: m[1] + (next((d for d in _DAYNAMES if _close(low(m[2]), d.lower())), m[2]) if low(m[2]) not in _DAYLOW else m[2]), t)   # “tomorow”
    langs = tongues(t) if langs is None else langs; far = [k for k in langs if k in HUES]; f, put = low(t), []
    old = not far and known and known(t)
    for x in [] if old else purse(t, cur, langs):
        c = x['cur'] if x['cur'] not in ('', '?') else '' if x['cur'] else cur if cur and near / 20 <= x['n'] <= near * 20 else HOME.get(langs[0], '') if not cur and langs and x['rule'] else ''
        if not c or not far and x['rule'] in ('', 'at least', 'over'): continue
        n = x['n']; put.append((x['a'], x['b'], '%s%s %s' % (x['rule'] + ' ' if x['rule'] else '', '%d' % n if n == int(n) else '%.2f' % n, c)))
    for k in far:
        for m in _DAYS[k].finditer(f):
            put.append((m.start(), m.end(), ('before ' if _BEFORE.search(m[0]) else 'by ') + DAYS[k][m['d']]))
        for m in _HUE[k].finditer(f): put.append((m.start(), m.end(), HUES[k][m[0]]))
        for m in _WORN_[k].finditer(f): put.append((m.start(), m.end(), 'not refurbished' if _near_no(f, m) else 'used is fine,'))
        for m in _FRESH_[k].finditer(f): put.append((m.start(), m.end(), 'new'))
    put += [(m.end(1), m.end(), ' by ' + t[m.start('d'):m.end('d')]) for m in _NEEDED.finditer(f)]   # “need it tomorrow”
    if 'de' in langs: put += [(m.start(), m.end(), 'bis ' + t[m.start('d'):m.end('d')]) for m in _GERMAN_DAY.finditer(f)] + [(m.start(), m.end(), 'bis ') for m in _LATEST.finditer(f)]
    out, at = [], 0
    for a, b, w in sorted(put, key=lambda x: (x[0], -x[1])):
        if a < at: continue
        out += [t[at:a], w]; at = b
    return ''.join([*out, t[at:]])


_EXACT = _re('inr|npr|indian|nepali|nepalese|rupaiyan|रुपैयां|ने\\.?रु\\.?')


def guessed(text, cur):
    """Whether the message leaves open which country's money it means, so that the program took one: rupees, or a figure beside which no money stands."""
    return cur in ('INR', 'NPR') and '₹' not in level(text) and not _EXACT.search(low(level(text)))


def own(text, field, value, langs=None):
    """The words of the person that another word stands for in the wish, or '': “kaala” for black, “viernes” for Friday, “tomorow”. field: colour, condition, day or count."""
    t = level(text); f = low(t); ks = [k for k in (tongues(t) if langs is None else langs) if k in HUES]; ks += [k for k in HUES if k not in ks]
    if field == 'colour': return next((w for k in ks for w in words(t) if HUES[k].get(low(w)) == value and low(w) != value), '')
    if field == 'condition': return next((t[m.start():m.end()] for k in ks for m in [(_FRESH_ if value == 'new' else _WORN_)[k].search(f)] if m), '')
    if field == 'count': return next((w for k in ks for w in words(t) if NUMBERS[k].get(low(w)) == value), '')
    if (m := next((m for k in ks for m in _DAYS[k].finditer(f) if DAYS[k][m['d']].lower() in value.lower()), None)): return t[m.start():m.end()].strip()
    return next((w for w in words(t) for d in _DAYNAMES if d.lower() in value.lower().split() and _close(low(w), d.lower())), '')


def _near_no(f, m): return bool(_NOPE.search(f[max(0, m.start() - 14):m.start()]) or re.match(r'\s*(?:wala |wali |wale |वाला |वाली )?', f[m.end():]) and _NOPE.match(f, m.end() + re.match(r'\s*(?:wala |wali |wale |वाला |वाली )?', f[m.end():]).end()))


# ---- how many, beside the name of the thing
_BETWEEN = _A + r"(?:(?:new|neue?[nrs]?|schwarze?[nrs]?|wei(?:ss|ß)e?[nrs]?|rote?[nrs]?|blaue?[nrs]?|grune?[nrs]?|graue?[nrs]?|gute?[nrs]?|cheap|good|nice|small|big|large|kleine?[nrs]?|grosse?[nrs]?|gro(?:ss|ß)e?[nrs]?|black|white|red|blue|green|grey|gray|yellow|pink|brown|used|pairs? of|paar|pieces? of|stuck|x|of|the|de|achhe|acche|sasta|saste|sasto|ta|wata|वटा|ओटा|bons?|bonnes?|buenos|buenas|petits?|petites?|grands?|grandes?)\s+)"


def counted(text, thing, langs=None):
    """How many pieces a message names right before the thing: a number, or 0 if it names none. “do lal chadar” are two; the “do” of “mangwa do” is not."""
    t = level(text); f = low(t); langs = tongues(t) if langs is None else langs; first = low(level(thing)).split()[:1]; ks = [k for k in langs if k in NUMBERS] or ['en']
    if not first: return 0
    hues = '|'.join(re.escape(w) for k in langs if k in HUES for w in HUES[k]) or '(?!)'; fresh = '|'.join(low(level(_FRESH[k])) for k in langs if k in _FRESH) or '(?!)'
    for m in re.finditer(_A + re.escape(first[0]), f):
        head = re.sub(r'(?:(?:%s|%s)\s+|%s){0,4}$' % (hues, fresh, _BETWEEN), '', f[:m.start()]).rstrip()
        if re.search(r'(?:size|grosse|gr\.?|talla|taille|taglia|number|nummer|nr\.?|no\.?)\s*\S+$', head): continue
        if (d := re.search(r'(?<![\w.,/$€£₹-])(\d{1,2})\s*(?:x|×|ta|wata|वटा|ओटा)?$', head)) and 0 < int(d[1]): return int(d[1])
        w = re.search(r'([^\W\d_](?:[^\W\d_]|[%s])*)$' % _MARKS, head)
        for k in ks if w else ():
            if (v := NUMBERS[k].get(w[1])) and 1 <= v < 100 and v == int(v): return int(v)
    return 0


def figures(text):
    """Every number that stands in a message, as a figure or in words, in any of the languages."""
    t = level(text); f = low(t); return {x for m in _FIGURE.finditer(f) if (x := figure(m[0]))} | {p['n'] for p in purse(t, 'EUR')} | {x[0] for x in _spell(f, list(NUMBERS))}


def words(text): return [m[0] for m in WORD.finditer(level(text))]


def _close(a, b):
    """Whether two words are the same but for one letter: “wireles”."""
    if a == b: return True
    if min(len(a), len(b)) < 5 or abs(len(a) - len(b)) > 1: return False
    i = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    return a[i + 1:] == b[i + 1:] or a[i:] == b[i + 1:] or a[i + 1:] == b[i:] or a[i:i + 2] == b[i:i + 2][::-1] and a[i + 2:] == b[i + 2:]


def stands(part, text):
    """Whether words were copied out of a text: 'yes', 'nearly' if one was only put right (“wireless” for “wireles”), or ''. Their order counts, and nothing may stand between them but one small word."""
    p, t = [low(w) for w in words(part)] or re.findall(r'\d+', part), [low(w) for w in words(text)] + re.findall(r'\d+', low(level(text)))
    if not p: return ''
    for same, says in ((lambda a, b: a == b, 'yes'), (_close, 'nearly')):
        for i in range(len(t)):
            j, k = i, 0
            while k < len(p) and j < len(t) and j - i <= len(p) + 1:
                if same(p[k], t[j]): k += 1
                elif not k: break
                j += 1
            if k == len(p): return says
    return ''
