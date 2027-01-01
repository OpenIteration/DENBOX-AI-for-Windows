"""Removes secrets and personal details from text that may leave this Mac (diagnostic reports) or be kept for a long time
(the event journal). DNA V6: VIS-04-T03, VIS-14-T03, FLEX-15-R01.

What is removed: access tokens and API keys in their known shapes (Hugging Face, OpenAI, Anthropic, GitHub, Slack, AWS,
Google, Stripe, JSON web tokens), bearer tokens, private key blocks, passwords and keys written as name=value or name: value,
passwords inside web addresses, secret query parameters, e-mail addresses, and home-folder, temporary-folder and disk names
in paths. What is kept: everything else, including checksums, model names, version numbers and speeds, so the report stays
useful. Redaction is a safety net, not a licence to log secrets: the app still never writes chats or tokens on purpose.
"""
import base64, hashlib, pathlib, re, runpy, unicodedata

MARK = '[removed]'

_SHAPES = [
    ('Hugging Face token', r'hf_[A-Za-z0-9]{20,}'),
    ('Anthropic key', r'sk-ant-[A-Za-z0-9_-]{10,}'),
    ('OpenAI or similar key', r'sk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{16,}'),
    ('Stripe key', r'(?:sk|rk|pk)_(?:live|test)_[A-Za-z0-9]{10,}'),
    ('GitHub token', r'gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}'),
    ('GitLab token', r'glpat-[A-Za-z0-9_-]{20,}'),
    ('Slack token', r'xox[baprs]-[A-Za-z0-9-]{10,}'),
    ('AWS access key', r'(?:AKIA|ASIA)[0-9A-Z]{16}'),
    ('Google key', r'AIza[0-9A-Za-z_-]{30,}'),
    ('SendGrid key', r'SG\.[A-Za-z0-9_-]{16,}\.[A-Za-z0-9_-]{16,}'),
    ('npm token', r'npm_[A-Za-z0-9]{30,}'), ('PyPI token', r'pypi-[A-Za-z0-9_-]{30,}'), ('DigitalOcean token', r'do[opr]_v1_[a-f0-9]{40,}'), ('Docker token', r'dckr_pat_[A-Za-z0-9_-]{20,}'),
    ('Shopify token', r'shp(?:at|ca|pa|ss)_[A-Fa-f0-9]{24,}'), ('Slack app token', r'xapp-[A-Za-z0-9-]{20,}'), ('Groq key', r'gsk_[A-Za-z0-9]{30,}'), ('Replicate token', r'r8_[A-Za-z0-9]{30,}'),
    ('Google secret', r'GOCSPX-[A-Za-z0-9_-]{20,}'), ('Mailgun key', r'key-[a-f0-9]{32}'), ('Notion token', r'(?:secret|ntn)_[A-Za-z0-9]{40,}'), ('Stripe key', r'whsec_[A-Za-z0-9+/=]{24,}'),
    ('Perplexity key', r'pplx-[A-Za-z0-9]{30,}'), ('xAI key', r'xai-[A-Za-z0-9]{30,}'), ('Tavily key', r'tvly-[A-Za-z0-9-]{20,}'), ('Linear key', r'lin_(?:api|oauth)_[A-Za-z0-9]{30,}'),
    ('Telegram token', r'(?<!\d)\d{8,10}:[A-Za-z0-9_-]{35}'), ('Discord token', r'[MNO][A-Za-z0-9_-]{22,27}\.[A-Za-z0-9_-]{6}\.[A-Za-z0-9_-]{27,}'),
    ('sign-in token', r'eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}(?:\.[A-Za-z0-9_-]+)?'),   # JSON web token
]
_TOKENS = re.compile('|'.join(shape for _, shape in _SHAPES))
_PEM = re.compile(r'-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?(?:-----END [A-Z0-9 ]*PRIVATE KEY-----|\Z)', re.S)
_BEARER = re.compile(r'(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/=-]{8,}')
_URL_AUTH = re.compile(r'(?i)\b([a-z][a-z0-9+.-]{0,40}://)[^/\s:@]*:[^/\s@]+@')   # the name may be empty: redis://:password@host
_QUERY = re.compile(r'(?i)([?&](?:token|access_token|api_key|apikey|key|sig|signature|password|secret)=)[^&#\s]+')
# A name may carry words in front of it (DB_PASSWORD, AWS_SECRET_ACCESS_KEY, clientSecret). "token" alone does so only for the known
# kinds, so that the settings of a language model (eos_token) are not taken for secrets. A value in quotes goes up to its closing quote.
# PASS and PW count only in capitals behind another word (DB_PASS, DB_PW), so that first_pass=True in a program does not.
# A name starts where no earlier word is joined to it: tried at every joint, a long line of joined words would take minutes.
_NAMED = re.compile(r'(?i)(?<![A-Za-z0-9])(?<![A-Za-z0-9][_-])((?:(?:[A-Za-z0-9]+[_-])*(?:[A-Za-z]*(?:passwords?|passwd|passcodes?|passphrases?|passw(?:ort|\u00f6rter)|kennwort|secret|(?:api|access|account|secret|private)[ _-]?keys?)|[A-Za-z]*pwd|(?-i:(?<=[A-Z0-9][_-])(?:PASS|PW))|(?:access|auth|refresh|api|github|gitlab|session|bot|npm|hf)[_-]?token|seed[ _-]?phrase|mnemonic)'
                    r'|(?<!_)token|pin(?=["\'*`]{0,3}\s*[=:][\s*`"\']{0,6}\d))["\'*`]{0,3}\s*[=:]\s*(?:[*`]{1,3}\s*)?)(["\']?)(?:(?<=")[^"\n]{4,}(?=")|(?<=\')[^\'\n]{4,}(?=\')|[^\s"\',;}]{4,})')
# Several words that together are one secret: all of them, up to the end of the line.
_PHRASE = re.compile(r'(?i)(?<![A-Za-z0-9])((?:pass[ _-]?phrase|(?:seed|recovery)[ _-]?phrase|mnemonic)["\'*`]{0,3}\s*[=:]\s*["\'*`]{0,3})([a-z]+(?:[ \t]+[a-z]+){2,})')
_SAID = re.compile(r'(?i)\b(password|passcode|passphrase|pin|passwort|kennwort|(?:api|secret|access|private)[ _-]?key(?=\s+\w+\s+\S{0,200}\d))\s+(?:is|was|ist|war|lautet)\s+["\'“]?([^\s"\'”,;]{4,})')   # only for secrets(): reports hold no such sentences
_EMAIL = re.compile(r'(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}')
_USERS = re.compile(r'/Users/(?!Shared/)[^/\s:"\']+')
_TEMP = re.compile(r'/(?:private/)?var/folders/[^/\s]+/[^/\s]+')
_VOLUMES = re.compile(r'/Volumes/[^/\s:"\']+')


def redact(text, home=None):
    """The text with secrets and personal details replaced. `home`: this user's home folder (default: the real one)."""
    s = str(text)
    s = _PEM.sub(MARK, s)
    s = _URL_AUTH.sub(lambda m: m.group(1) + MARK + '@', s)
    s = _QUERY.sub(lambda m: m.group(1) + MARK, s)
    s = _BEARER.sub(lambda m: m.group(1) + ' ' + MARK, s)
    s = _TOKENS.sub(MARK, s)
    s = _PHRASE.sub(lambda m: m.group(1) + MARK, s)
    s = _NAMED.sub(lambda m: m.group(1) + m.group(2) + MARK, s)
    s = _EMAIL.sub('[e-mail removed]', s)
    home = str(home or pathlib.Path.home())
    if len(home) > 1: s = s.replace(home, '~')
    s = _USERS.sub('/Users/[user]', s)
    s = _TEMP.sub('[temporary folder]', s)
    s = _VOLUMES.sub('/Volumes/[disk]', s)
    return s


def secrets(text):
    """What in a text looks like a key, token or password: [dict(id, kind, hint)], each value once. The value itself is not
    repeated: `id` stands for it, `hint` lets the owner find it. It finds known shapes, not every secret there is."""
    s, found, out = str(text), [], {}
    found += [('private key', m.group()) for m in _PEM.finditer(s)]
    for kind, shape in _SHAPES: found += [(kind, m.group()) for m in re.finditer(shape, s)]
    found += [('password in a web address', m.group()) for m in _URL_AUTH.finditer(s)]
    found += [('key in a web address', m.group()[len(m.group(1)):]) for m in _QUERY.finditer(s)]
    found += [('sign-in token', m.group().split(None, 1)[1]) for m in _BEARER.finditer(s) if re.search(r'\d', m.group())]
    found += [('passphrase', m.group(2)) for m in _PHRASE.finditer(s)]
    found += [('key or password', m.group()[len(m.group(1)) + len(m.group(2)):]) for m in _NAMED.finditer(s)]
    found += [('password', m.group(2)) for m in _SAID.finditer(s)]
    for kind, value in found:
        value = value.rstrip('.')
        if value.startswith(MARK) or value == '[e-mail' or any(value in known for known in out): continue   # our own marks; part of one already named
        out[value] = dict(id=hashlib.sha256(value.encode()).hexdigest()[:24], kind=kind, hint='%d characters, starting with “%s”' % (len(value), value[:2]))
    return list(out.values())


# ---------- what is never searched for on the web (gate.py, research.py)
# A password, a PIN or a key that the person names as one, in more ways than a report ever holds: “my password for the shop: …”, “die PIN lautet …”
_NAME = r"(?:pass ?words?|passwd|pass ?code|pass ?phrase|passwort|passwörter|kennwort|kennwörter|zugangs(?:code|daten)|geheimzahl|pin(?:[ -]?(?:code|nummer|number))?|puk|tan|cvv|cvc|pw|pwd|(?:login|unlock|entry|door|alarm|security|access|safe|entsperr|tür)[ -]?code|(?:api|secret|access|private|auth|license|geheimer|privater)[ _-]?(?:key|token|schlüssel)|token|secret)"
_TELLS = re.compile(r"(?<!\w)" + _NAME + r"(?!\w)(?! (?:manager|generator|hash\w*|polic\w*|strength|reset|length|rules?|requirements?)\b)(?P<gap>(?:[ \t]+(?!(?:is|was|are|ist|war|lautet|heißt|sind)\b)[\w’'.@-]{1,30}){0,5}?)[ \t]*(?P<how>[:=]|(?<=\s)(?:is|was|are|ist|war|lautet|heißt|sind)(?=\s))(?: (?:now|still|currently|jetzt|noch|immer noch|also|always|immer))?[ \t]*[\"'“„‘*`]*(?P<value>[^\s\"”“„’`,;]{3,})", re.I)
_BESIDE = re.compile(r"(?<!\w)(?:pin(?:[ -]?code)?|puk|tan|cvv|cvc|geheimzahl|pass ?code|passwort|password|kennwort|pw)[ \t]+[\"'“„]?(?P<value>(?=[^\s,;]*\d)[^\s\"”“„,;]{3,})", re.I)   # “PIN 4711”, “password Hunter2x”
_STATE = re.compile(r"(?:not|no|too|wrong|incorrect|invalid|expired|rejected|refused|denied|blocked|locked|lost|gone|forgotten|forgot|required|needed|necessary|missing|empty|weak|strong|short|long|broken|working|changed|reset|safe|secure|unsafe|stolen|leaked|hacked|compromised|the|a|an|in|on|at|for|to|from|of|used|being|asked|what|why|always|never|only|very|so|still|accepted|correct|right|valid|unknown|case-sensitive|recommended|better|stored|saved|encrypted|hashed|"
                    r"nicht|kein\w*|zu|falsch|ungültig|abgelaufen|gesperrt|weg|vergessen|verloren|nötig|notwendig|erforderlich|leer|schwach|stark|kurz|lang|kaputt|geändert|sicher|unsicher|gestohlen|der|die|das|ein\w*|im|in|auf|für|von|immer|nie|nur|sehr|noch|richtig|korrekt|gültig|unbekannt|gespeichert|verschlüsselt|wrong[.!?]*)[.!?:]*", re.I)
_WORDS = re.compile(r"(?i)(?<!\w)(?:(?:seed|recovery|backup|secret|wallet|mnemonic|pass)[ _-]?(?:phrases?|words?|seed)|mnemonic|seed|wiederherstellungs-?(?:phrase|wörter|satz)|seed-?wörter|sicherungs-?(?:phrase|wörter)|(?:my|meine) (?:12|24|twelve|twenty-four|zwölf) (?:words|wörter))(?!\w)[^\n:=]{0,40}?(?:[:=]|\b(?:is|are|was|ist|sind|lautet|lauten)\b)[\s\"'“„*`]*((?:[a-zäöüß]{3,12}[ ,\t]+){2,}[a-zäöüß]{3,12})")
_plain = lambda t: re.sub(r'[\W_]', '', str(t)).lower()


def _random(word):
    """Whether a long run of signs without a gap looks as if a machine had made it: letters and figures, or small and capital letters, that change all the time. Not a name of a product or a model, which is made of words and numbers."""
    w = re.sub(r'[^A-Za-z0-9]', '', word); n = len(w)
    if n < 12 or w.isdigit(): return False
    if n >= 32 and re.fullmatch('[0-9a-fA-F]+', w): return True
    runs = re.findall(r'[A-Z]?[a-z]+|[A-Z]+|[0-9]+', ' '.join(re.findall('[A-Za-z0-9]+', word))); named = sum(len(r) for r in runs if len(r) > 3 and re.search('[aeiouyAEIOUY]', r) and not r.isdigit())
    if any(len(x) >= 20 and len(re.findall(r'\d+', x)) > 3 and re.search('[A-Za-z]', x) for x in re.findall('[A-Za-z0-9]+', word)): return True   # one piece with figures all over it
    kinds = len({'0' if c.isdigit() else c.isupper() for c in w})
    if n >= 20: return kinds > 1 and sum(c.isalpha() for c in w) > 4 and n / len(runs) < (3.4 if kinds == 3 else 2.9) and named < .35 * n or n >= 40 and kinds > 1 and named < .5 * n and not re.search(r'[a-z]{4,}[-_./][A-Za-z]?[a-z]{3,}[-_./]', word)
    return kinds == 3 and n / len(runs) < 2 and named < .35 * n


def random_words(text):
    """The words of a text that look like a key, whatever kind it is, also one that was cut into parts. Known kinds are found by their form (secrets)."""
    ws = re.findall(r'[^\s"“”„,;()<>\[\]{}|]+', str(text)); out = [w for w in ws if _random(w)]
    part = lambda w: len(w) > 5 and len({'0' if c.isdigit() else c.isupper() for c in w if c.isalnum()}) == 3 and len(w) / len(re.findall(r'[A-Z]?[a-z]+|[A-Z]+|[0-9]+', w)) < 2
    return out + [a + b for a, b in zip(ws, ws[1:]) if part(a) and part(b)]


def values(text):
    """The keys, passwords, PINs and phrases that stand in a text of the person, themselves: only to compare them with words that are about to leave. In doubt a word counts as one."""
    s, out = str(text)[:200_000], []
    out += [m.group() for m in _PEM.finditer(s)] + [m.group() for m in _TOKENS.finditer(s)] + [m.group() for m in _URL_AUTH.finditer(s)] + [m.group()[len(m.group(1)):] for m in _QUERY.finditer(s)]
    out += [m.group().split(None, 1)[1] for m in _BEARER.finditer(s) if re.search(r'\d', m.group())] + [m.group()[len(m.group(1)) + len(m.group(2)):] for m in _NAMED.finditer(s)]
    out += [m['value'] for p in (_TELLS, _BESIDE) for m in p.finditer(s) if not _STATE.fullmatch(m['value'])] + random_words(s)
    out += [m.group(2) for m in _PHRASE.finditer(s)] + [m.group(1) for m in _WORDS.finditer(s)]
    return list(dict.fromkeys(v for v in (v.strip(' .!?*`\'"') for v in out) if len(v) > 2 and MARK not in v))


def repeats(words, kept):
    """Whether words that are about to leave hold one of these values, or a part of it, however it is written: in small letters, cut into pieces, without its beginning."""
    text, whole = _plain(words), re.findall(r'[^\W_]+', str(words).lower())
    for v in kept:
        parts, p = re.findall(r'[^\W_]+', v.lower()), _plain(v)
        if len(parts) > 2 and all(x.isalpha() and len(x) < 13 for x in parts):   # several words that together are one secret
            if len(set(parts) & set(whole)) > 2: return True
        elif len(p) > 11:
            if any(p[i:i + 8] in text for i in range(len(p) - 7)): return True
        elif p and (p in whole or len(p) > 5 and p in text or any(''.join(whole[i:j]) == p for i in range(len(whole)) for j in range(i + 2, min(len(whole), i + 6) + 1))): return True
    return False


# ---------- what is written in another way. For texts that would leave this computer or be kept as an example: not for reports, and never the only guard, because a list like this ends somewhere
LOOKS = str.maketrans({**dict(zip('аеорсухіјѕԁԛԝһӏкмтвнгпиАЕОРСУХІЈЅԚԜВКМНТҮ', 'aeopcyxijsdqwhlkmtbhrnuAEOPCYXIJSQWBKMHTY')), **dict(zip('αοιρνυκτχγεηςϲϳΑΒΕΖΗΙΚΜΝΟΡΤΥΧϹ', 'aoipvukxxyenccjABEZHIKMNOPTYXC')),
                       'ı': 'i', 'ł': 'l', 'ø': 'o', 'đ': 'd', 'ɑ': 'a', 'ɡ': 'g', 'ⅼ': 'l', 'ո': 'n', 'ѵ': 'v', 'ԍ': 'g', '։': ':', '٠': '0'})
_HEAD = re.compile(r'(?<![A-Za-z0-9])(?:sk-(?:proj-|ant-|svcacct-)?|hf_|gh[pousr]_|github_pat_|glpat-|xox[baprs]-|(?:sk|rk|pk)_(?:live|test)_|AIza|AKIA|ASIA)', re.I)
_SIGN = r'(?:is|was|are|ist|war|lautet|est|es|è|e|é|är|er|on|to|jest|je|=|:)'
_VALUE = r'["\'“”„«*`]{0,3}(?=[^\s"”»]*\d)(?=[^\s"”»]*[^\W\d_])[^\s"”»,;]{4,}'   # letters and digits together
_HOLDER = re.compile(r'(?i)(?<![^\W_])(?:(?:log-?in|sign-?in|wi-?fi|wlan|router|network|door|gate|garage|alarm|safe|locker|unlock|entry|access|guests?|secret|pass|zugangs?|tür|einwahl|anmelde|geheim)[ -]?(?:word|code|key|phrase|combination|number|wort|nummer|kode|schlüssel)|passphrase|passcode)(?![^\W_])\W{0,3}(?:%s\W{0,3}\s*)?(?:%s|\d(?:[ -]?\d){3,})' % (_SIGN, _VALUE))
_HOLDS = re.compile(r'(?i)(?<![^\W_])(?:wi-?fi|wlan|router|network|door|gate|garage|alarm|safe|locker|tür|garten|haustür)(?![^\W_])[^.!?\n]{0,40}?(?<![^\W_])(?:code|key|word|pin|schlüssel|kode)\W{0,3}(?:%s\W{0,3}\s*)?(?:%s|\d(?:[ -]?\d){3,})' % (_SIGN, _VALUE))
_ICON = re.compile(r'[\U0001F510-\U0001F513\U0001F5DD]\ufe0f?\s*(?:%s\s*)?(?=\S*\d)\S{4,}' % _SIGN)
_ONES = {w: str(n) for n, ws in enumerate(('zero null zéro cero nul oh нуль ноль', 'one eins ein un uno een um jeden один', 'two zwei zwo deux dos due twee dois dwa два', 'three drei trois tres tre drie três trzy три', 'four vier quatre cuatro quattro quatro cztery четыре',
                                           'five fünf cinq cinco cinque vijf pięć пять', 'six sechs seis sei zes sześć шесть', 'seven sieben sept siete sette zeven sete siedem семь', 'eight acht huit ocho otto oito osiem восемь', 'nine neun neuf nueve nove negen dziewięć девять')) for w in ws.split()}
_PINS = re.compile(r'(?i)(?<![^\W_])(?:pin|cvv|cvc|puk|tan|otp|code|kode|passcode|geheimzahl|código|codice|número|number|nummer)(?![^\W_])')
_PERSONAL = [(what, re.compile(r)) for what, r in (
    ('an e-mail address', r'(?i)(?<![\w.+-])[\w.+-]{1,64} ?[(\[{<]? ?@ ?[)\]}>]? ?[\w-]{1,63}(?: ?\. ?[\w-]{1,63}){1,6}'), ('an e-mail address', r'(?i)(?<![\w.+-])[\w.+-]{1,64} ?(?:[(\[{] ?(?:at|ät) ?[)\]}]| at ) ?[\w-]{1,63}(?: ?(?:[(\[{] ?(?:dot|punkt) ?[)\]}]| dot | punkt ) ?[\w-]{1,63}){1,6}'),
    ('what looks like a telephone number', r'(?<![\w.])(?!0\d[./-]\d\d[./-]\d{2,4}(?!\d))(?:\+\d|0\d)\d{0,3}(?:[./ -]{1,3}\d{2,5}){2,5}(?![\w])'), ('an address inside your network', r'(?i)(?<![\w.-])[a-z0-9-]{1,63}\.(?:local|internal|lan|corp|intranet)(?![\w-])'),
    ('the address of a device', r'(?i)(?<![\w:])(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}(?![\w:-])'), ('the address of a computer', r'(?i)(?<![\w:.])(?=[0-9a-f:]*[0-9a-f]:)(?:(?:[0-9a-f]{1,4}:){7}[0-9a-f]{1,4}|(?:[0-9a-f]{1,4}:){1,7}:(?:[0-9a-f]{1,4}(?::[0-9a-f]{1,4}){0,6})?|::(?:[0-9a-f]{1,4}:){1,6}[0-9a-f]{1,4})(?![\w:])'),
    ('a birthday', r"(?i)(?<![^\W_])(?:born|birth ?day|date of birth|dob|geboren|geburtstag|geburtsdatum|née?|naissance|nacid[oa]|nacimiento|nat[oa]|nascita|nascid[oa]|nascimento|geboortedatum|urodzon\w+|родил\w+|рождения)(?![^\W_])[^\n]{0,24}?\d"),
    ('the number of a paper or a person', r'(?i)(?<![^\W_])(?:passport|reisepass|passeport|pasaporte|passaporto|paspoort|(?:personal)?ausweis|identity card|id card|id number|driv\w+ licen[cs]e|führerschein|social security|ssn|steuer-?(?:id|nummer)|tax id|insurance|versicherungsnummer|national id|dni|nie|bsn|pesel|cpf|nif)(?![^\W_])[^\n]{0,20}?(?:\d[ -]?){4,}'),
    ('a user name', r'(?i)(?<![^\W_])(?:user ?names?|user ?id|log-?in name|account name|benutzername|nutzername|nom d.utilisateur|nombre de usuario|nome utente|gebruikersnaam|screen name)(?![^\W_])\W{0,3}(?:%s\s+|[:=]\s*)["“\']?(?=\S*[\d_.@-]\w|\S*[A-Z])\S{3,}' % _SIGN),
    ('an address that holds more than a page', r'(?i)(?<![\w@.-])(?:https?://)?[a-z0-9-]{1,63}(?:\.[a-z0-9-]{1,63}){0,6}\.[a-z][a-z0-9-]{1,23}/(?=\S*[0-9])(?=\S*[a-z])\S*(?:(?<=/)|(?<=[=_-]))(?=[a-z0-9_-]*\d)(?=[a-z0-9_-]*[a-z])[a-z0-9_-]{8,}'),
    ('the name of a file', r'(?i)(?<![\w.])[\w-]{1,80} ?\. ?(?:pdf|docx?|xlsx?|pptx?|csv|rtf|odt|ods|eml|jpe?g|png|heic|mov|mp[34]|m4a|zip|dwgx?|psd|key|pages|numbers|sqlite)\b'), ('the name of a file', r'(?i)(?<![^\W_])(?:file|datei|document|dokument|fichier|archivo|bestand)(?: (?:named|called|namens))? ["“\']?[\w-]*\w\.[a-z][a-z0-9]{1,4}(?![\w.])'),
    ('what looks like a street or postal address', r'(?<![^\W_])(?:[A-ZÄÖÜ][\w.-]+ ){1,3}(?i:street|road|avenue|lane|drive|boulevard|court|square|terrace|close|crescent|st|rd|ave|ln|dr|blvd)\.? ?(?:no\.? ?)?\d{1,5}[a-z]?(?![\w.])'), ('what looks like a street or postal address', r'\b[A-ZÄÖÜ][\w.-]*(?:[Ss]tra(?:ß|ss)e|[Ss]tr\.|weg|gasse|allee|platz|ring|damm|ufer) ?\d{1,4}'))]


PIECE = 4000   # a long text is looked at in pieces that overlap


def latin(text):
    """A text with the letters and digits that look like others written as those: one that is read as “Ida” is “Ida”."""
    t = ''.join(c for c in unicodedata.normalize('NFKC', str(text)) if c in '\n\t' or unicodedata.category(c) not in ('Cc', 'Cf', 'Cs', 'Co', 'Cn')).translate(LOOKS)
    return ''.join(str(d) if not c.isascii() and (d := unicodedata.digit(c, None)) is not None else c for c in t)


def _luhn(d): return sum(int(c) if i % 2 else sum(divmod(2 * int(c), 10)) for i, c in enumerate(reversed(d), 1) for _ in (0,)) % 10 == 0 if d else False


def readings(text):
    """The text as it can be read: as it stands, with ordinary letters, and with what is s p a c e d out joined again. The usual rules are used on each."""
    t = latin(text); return list(dict.fromkeys((str(text), t, re.sub(r'(?<!\S)(?:\S ){7,}\S(?!\S)', lambda m: m[0].replace(' ', ''), t))))


def _mixed(s, most=40): s = s[:most]; return bool(re.search(r'\d', s) and re.search('[a-z]', s) and re.search('[A-Z]', s))


def _spoken(t):
    """Runs of single digits, said in words or written: [(the digits, how many were words, where it begins)]."""
    out, run, words_, at, last = [], '', 0, 0, 0
    for m in re.finditer(r'[^\W_]+', t):
        w = m[0].casefold(); d = _ONES.get(w) or (w if w.isdigit() else '')
        if d and (not run or re.fullmatch(r'[\s,.\-/]{1,3}', t[last:m.start()])): at = at if run else m.start(); run += d; words_ += w in _ONES
        else:
            if run: out.append((run, words_, at))
            run, words_, at = d, int(w in _ONES), m.start()
        last = m.end()
    return out + ([(run, words_, at)] if run else [])


def disguised(text, deep=True):
    """What a text holds in another form than the usual one: [(what it is, whether it is a secret)]. A key with a line break or a word in it, one that is turned round or encoded, letters that only look the same, a code in words, and
    passwords in the languages of labels.py. It finds forms, not everything there is: whoever sends or keeps a text shows it to the person as well."""
    text = str(text)
    if len(text) > PIECE: return list(dict.fromkeys(f for i in range(0, len(text), PIECE - 400) for f in disguised(text[i:i + PIECE], deep)))
    t, out = latin(text), []; flat = ' '.join(t.split())
    for m in _HEAD.finditer(t):
        rest = re.sub(r'\s+', '', t[m.end():m.end() + 240]); body = re.match(r'[A-Za-z0-9_-]*', rest)[0]
        if len(body) >= 8 and (_mixed(body, 24) or m[0].upper() in ('AKIA', 'ASIA') and re.search(r'\d', body[:16])): out.append(('a key', True)); break
    if any(_mixed(m[0], 80) for m in _TOKENS.finditer(flat[::-1])): out.append(('a key', True))
    if any(_luhn(re.sub(r'\D', '', m[0])) for m in re.finditer(r'(?<!\d)\d{4}(?:\D{1,14}\d{4}){3}(?!\d)', t)): out.append(('a card number', True))
    if _HOLDER.search(t) or _HOLDS.search(t) or _ICON.search(unicodedata.normalize('NFKC', str(text))): out.append(('a password or code', True))
    for digits, said, at in _spoken(t):
        if said >= 3 and (len(digits) >= 7 or len(digits) >= 3 and _PINS.search(t[max(0, at - 30):at])): out.append(('a number in words', True)); break
    if deep:
        L = _labels(); w = L['words'](t)
        for m in L['HIDING'].rule.finditer(w):
            if any(re.search(r'\d', x) and re.search(r'[^\W\d_]', x) or len(x) > 5 and re.search(r'[^\w\s.,;:!?-]', x[:-1]) for x in w[m.end():m.end() + 60].split()[:4]) or re.search(r'(?<!\w)(?=\S*\d)(?=\S*[^\W\d_])\S{4,}', _after(t, m[0])): out.append(('a password or code', True)); break
        for m in re.finditer(r'(?<![A-Za-z0-9+/_=-])(?:[A-Za-z0-9+/_-]{16,}={0,2}|(?:[0-9a-fA-F]{2}){12,})(?![A-Za-z0-9+/_=-])', t):   # what stands in a coded word
            for f in (lambda s: base64.b64decode(s.replace('-', '+').replace('_', '/') + '=' * (-len(s) % 4), validate=True), bytes.fromhex):
                try: s = f(m[0]).decode('ascii')
                except ValueError: continue
                if s.isprintable() and (secrets(s) or _EMAIL.search(s) or _USERS.search(s)): out.append(('a key' if secrets(s) else 'an e-mail address', bool(secrets(s))))
    out += [(what, False) for what, r in _PERSONAL if r.search(t)]
    return list(dict.fromkeys(out))


def _labels(kept=[]):
    if not kept: kept.append(runpy.run_path(str(pathlib.Path(__file__).resolve().with_name('labels.py'))))
    return kept[0]


def _after(t, word):
    """The next words behind a word for a password, as they were written."""
    w = [x for x in re.findall(r'[^\W_]+', word) if x]; m = w and re.search(re.escape(w[-1]), t, re.I); return ' '.join(t[m.end():m.end() + 80].split()[:4]) if m else ''


def called(text, names):
    """The names of these that stand in a text, also with other letters, joined, taken apart, with an ending, with digits in place of letters, or with one letter wrong."""
    fold = lambda s: ''.join(c for c in unicodedata.normalize('NFKD', latin(s).casefold()) if not unicodedata.combining(c)); have = re.findall(r'[^\W_]+', fold(text)); leet = str.maketrans('01345789@$', 'oieastbgas'); out = []
    single = [''.join(m[0].split()) for m in re.finditer(r'(?<![^\W_])(?:[^\W\d_][ .\-]{1,2}){2,}[^\W\d_](?![^\W_])', fold(text))]
    words_ = {*have, *(w.translate(leet) for w in have if re.search(r'\d', w) and re.search(r'[^\W\d_]', w)), *single}; pairs = {a + b for a, b in zip(have, have[1:])}; run = ' %s ' % ' '.join(have)
    for n in names:
        p = re.findall(r'[^\W_]+', fold(n)); j = ''.join(p)
        if len(j) < 2: continue
        if ' %s ' % ' '.join(p) in run or len(p) == 1 and (j in words_ or len(j) > 2 and any(w in (j + 's', j + 'es', j + 'n', j + 'en') for w in words_)) or len(j) > 6 and (j in ''.join(have) or any(_near(j, w) for w in words_ | pairs)) or any(j == s for s in single): out.append(n)
    return out


def _near(a, b):
    """Whether two words differ by one letter: another one, one too many, one too few, or two that changed places."""
    if a == b: return True
    if abs(len(a) - len(b)) > 1 or a[0] != b[0]: return False
    n = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b))); return a[n + 1:] == b[n + 1:] or a[n:] == b[n + 1:] or a[n + 1:] == b[n:] or a[n:n + 2] == b[n:n + 2][::-1] and a[n + 2:] == b[n + 2:]


_PAIR = re.compile(r"(?<![^\W_])[^\W\d_a-zß-öø-ÿ][^\W\d_]*[a-zß-öø-ÿ][^\W\d_]*(?:[ '’-](?:(?:von|van|de|di|da|der|den|la|le|el|bin|al|du|dos) )?[^\W\d_a-zß-öø-ÿ][^\W\d_]*[a-zß-öø-ÿ][^\W\d_]*)+")


def doubts(text, most=5):
    """Words that a program can only guess about, for the eyes of the person: names of people and firms, by their capitals. Shown beside the text, not taken out."""
    return list(dict.fromkeys(m[0] for m in _PAIR.finditer(' '.join(str(text).split()))))[:most]
