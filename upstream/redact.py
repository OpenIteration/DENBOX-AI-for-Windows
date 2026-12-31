"""Removes secrets and personal details from text that may leave this Mac (diagnostic reports) or be kept for a long time
(the event journal). DNA V6: VIS-04-T03, VIS-14-T03, FLEX-15-R01.

What is removed: access tokens and API keys in their known shapes (Hugging Face, OpenAI, Anthropic, GitHub, Slack, AWS,
Google, Stripe, JSON web tokens), bearer tokens, private key blocks, passwords and keys written as name=value or name: value,
passwords inside web addresses, secret query parameters, e-mail addresses, and home-folder, temporary-folder and disk names
in paths. What is kept: everything else, including checksums, model names, version numbers and speeds, so the report stays
useful. Redaction is a safety net, not a licence to log secrets: the app still never writes chats or tokens on purpose.
"""
import hashlib, pathlib, re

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
