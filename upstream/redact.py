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
