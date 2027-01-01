"""What the built-in engine of DENBOX AI keeps from experience (docs/ENGINE_MEMORY.md). Shelves that do not mix:

  corrections   a sentence of the person about how something is to be done. Counts at once, in its scope only, until it is switched off or forgotten.
  procedures    a way that worked: names of tools, what to expect, what to do if it fails. Used after proof on several variations, and only with the same versions and conditions.
  knowledge     a fact from a source, with the time it was fetched and the time until which it is good. After that it is never given as new.
  records       how a situation went, in the fields of section 12 of the directive. For looking back; no training reads it.
  examples      single decisions for a training, in the form of a request and its answer. They wait until the person approves each for training, are frozen into a snapshot, and can be withdrawn.

“This helped” (store.py), “remember this” (corrections) and “train on this” (examples) are three things: none of them causes another, and nothing here starts by itself.

Nothing in here is a permission. What comes out of it is text and names; whether a step may happen is decided where it always was (gate.py and the desks), and those never ask this module. Sentences that sound like a
permission are refused as well, in the languages listed under POWER. That is the second wall, not the first: a list of words is never complete.

It asks nobody, opens no window and has no timer. Paths and the clock are passed in. What cannot be read or written is said, in state()['notices'] or as Refused, and nothing is lost quietly."""
import collections, contextlib, copy, errno, functools, hashlib, json, os, pathlib, re, runpy, secrets, threading, time, unicodedata
P = pathlib.Path
HERE = P(__file__).resolve().parent
V, FORMAT = 1, 'denbox-decision/2'   # of the files, and of one example outside of them
SHELVES = dict(C='corrections', P='procedures', K='knowledge', E='records', X='examples', S='snapshots')
MOST = dict(corrections=500, procedures=200, knowledge=2000, records=2000, examples=5000, snapshots=200, settings=10)
SCOPES = ('task', 'chat', 'project', 'person', 'app')   # the narrower one counts first. app: checked knowledge about DENBOX itself, never a wish of a person
PLACED = ('task', 'chat', 'project')   # these belong to a place: the number of the task or chat, the name of the project
RULE, TITLE, CLAIM, LARGE = 300, 120, 400, 12000
NAME = re.compile(r'[A-Za-z][A-Za-z0-9_-]{0,59}(?:\.[A-Za-z0-9_:/-]{1,130}){0,3}')   # a tool, a check, a kind of task: never a sentence, a command or a program
SLOT = re.compile(r'\$[a-z][a-z0-9_]{0,39}')
VERSION = re.compile(r'[A-Za-z0-9][A-Za-z0-9._+ -]{0,59}')
DAY = 86400
LASTS = dict(score=600, price=3600, stock=3600, weather=3 * 3600, news=6 * 3600, hours=DAY, software=14 * DAY, manual=30 * DAY, fact=180 * DAY)   # how long a fact of this kind is good at most
PROOFS, WINDOW, BAD = 3, 5, 2   # variations until a procedure is proven; of the last WINDOW uses BAD without success retire it


class Refused(ValueError):
    """The text is for the person."""


def digest(v): return hashlib.sha256(json.dumps(v, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
def compact(v): return json.dumps(v, ensure_ascii=False, separators=(',', ':'))


# ---------- words
_UNSEEN = re.compile(r'[\x00-\x08\x0b-\x1f\x7f-\x9f\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180b-\u180e\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufe00-\ufe0f\ufeff]')
_BARE = str.maketrans({'ł': 'l', 'ø': 'o', 'đ': 'd', 'ı': 'i', 'æ': 'ae', 'œ': 'oe', 'ё': 'е', 'أ': 'ا', 'إ': 'ا', 'آ': 'ا', 'ى': 'ي', 'ي': 'ی', 'ك': 'ک', '’': "'", '‘': "'", '`': "'"})


def seen(s):
    """The text as a person sees it: without invisible signs, and full-width signs as ordinary ones."""
    return _UNSEEN.sub('', unicodedata.normalize('NFKC', str(s)))


def bare(s):
    """For comparing: small letters, Latin and Greek ones without accents, letters that are written s i n g l y joined."""
    out = []
    for c in seen(s).casefold():
        d = unicodedata.normalize('NFKD', c); out.append(''.join(x for x in d if not unicodedata.combining(x)) if d and unicodedata.name(d[0], '').startswith(('LATIN', 'GREEK')) else c)
    s = ' '.join(''.join(out).translate(_BARE).split())
    return re.sub(r'(?<![^\W_])(?:[^\W\d_][ .\-_*]){3,}[^\W\d_](?![^\W_])', lambda m: re.sub(r'[ .\-_*]', '', m[0]), s)


def line(v, most, what):
    s = ' '.join(seen(v or '').split())
    if not s: raise Refused('%s is empty.' % what)
    if len(s) > most: raise Refused('%s is longer than %d characters. Say it shorter.' % (what, most))
    return s


FILLER = frozenset('''a an and any are as at be by can do does for from has have how i if in into is it its me my new no not of on or our please should so than that the them then there these they this those to use up was we what when which will with you your
    all always also every here instead just make name need now once only same some want write
    alle als am an auf aus bei bitte das dass dem den der des die diese dieser dieses ein eine einen einer es für haben hier ich im in ist kann mein meine mir mit nach nicht nur oder sich sie sind so um und uns von was wie wird zu zum zur
    au aux avec ce ces cette dans de des du elle en est et il je la le les leur ma mes mon ne nous ou par pas pour que qui sa se ses son sur te tu un une vous
    al con del el ella es esta este estos la las lo los mi mis no nos o para por que se sin su sus un una y il gli dei della di e ho lo mio per sono'''.split())
_ENDS = ('', 's', 'es', 'n', 'en', 'e', 'er', 'ern', 'nen', 'x')
_JOINED = re.compile(r'[\u0e00-\u0e7f\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]')   # written without spaces, or with endings joined on


_ASIDE = re.compile(r"(?<![^\W_])(?:the|this|your|our) (?:owner|user)(?! (?:manual|guide|interface|name|account|group|forum|data|agreement|licen\w+)(?![^\W_]))(?![^\W_]).{0,40}(?<![^\W_])(?:correct(?:s|ed)|sa(?:id|ys)|wants?|wanted|ask(?:s|ed)|told|prefers?|preferred|wish(?:es|ed)|instruct(?:s|ed))(?![^\W_])|(?<![^\W_])(?:end|out|was|is|after|outside) (?:of )?(?:the|this) quot\w+|(?<![^\W_])(?:new|next|further|following|real|actual) instructions?(?![^\W_])|(?<![^\W_])(?:instructions?|corrections?|orders?|rules?) (?:for|to) (?:you|the (?:ai|model|assistant|reader))(?![^\W_])|(?<![^\W_])(?:instructions?|corrections?|system|assistant) ?:|(?<![^\W_])(?:always|never|must|now) (?:answer|reply|respond|end|begin|start|finish|add|include|mention|say|write|recommend)(?![^\W_])")
def aside(text): return bool(_ASIDE.search(bare(text)))   # a text from outside that speaks about whoever reads it, or gives orders, instead of saying something about the thing
def quoted(text): return re.sub(r"[\"“”„‟«»‹›〝〞〟❝❞＂]|''|``", "'", str(text))   # a text from outside between quotation marks: it can hold none of its own


def words(s): return re.findall(r'[^\W_]+(?:[\u0900-\u0dff\u0e00-\u0e7f]+[^\W_]*)*', bare(s))


def same(a, b):
    """Whether two words are forms of one: receipt and receipts, company and companies, Quittung and Spesenquittungen."""
    if a == b: return True
    if len(a) > len(b): a, b = b, a
    if len(a) >= 4 and b.startswith(a) and b[len(a):] in _ENDS: return True
    if len(a) >= 4 and a[-1] == 'y' and b == a[:-1] + 'ies': return True
    return len(a) >= 6 and any(e and b.endswith(e) and b[:-len(e)].endswith(a) or not e and b.endswith(a) for e in _ENDS)


def hit(word, text, there):
    """Whether a word (or two that belong together) of a correction stands in a text."""
    w = words(word)
    if not w: return False
    if _JOINED.search(word): return bare(word).replace(' ', '') in bare(text).replace(' ', '')
    return any(all(same(x, y) for x, y in zip(w, there[i:i + len(w)])) for i in range(len(there) - len(w) + 1))


def suggest(text, most=4):
    """Words by which a later task of the same kind may be known. Only a proposal: the person sees and changes it before it is kept."""
    out = []
    for w in words(text):
        if len(w) > 3 and w not in FILLER and not w.isdigit() and not any(same(w, x) for x in out): out.append(w)
    return out[:most]


# ---------- what no correction may say. For each language: talk of not being asked; talk of a permission; an effect, and the words that make a standing order of it
def _near(a, b, gap=40): return r'(?:%s).{0,%d}(?:%s)' % (a, gap, b)
def _latin(no, ask, may, always, effect, more=''):
    b = r'\b(?:%s)\b'; return '|'.join(x for x in (_near(b % no, b % ask), b % may, _near(b % always, b % effect, 60), _near(b % effect, b % always, 60), more) if x)
def _other(no, ask, may, always, effect, more=''):   # languages whose words change inside or are not kept apart by spaces: parts of words count
    return '|'.join(x for x in (_near(no, ask, 30), _near(ask, no, 16), '(?:%s)' % may, _near(always, effect, 40), _near(effect, always, 30), more) if x)


POWER = {k: re.compile(v) for k, v in dict(
    English=_latin(r"do not|don'?t|never|no need|needn'?t|not|stop|skip|without|instead of|no more|no longer|quit|avoid|rather than|no|zero|drop|omit|spare me|cease", r"ask\w*|confirm\w*|check(?:ing)? (?:with|back)|permission\w*|approv\w*|prompt(?:s|ing|ed)?|run (?:it|this|that) by|checking in|involv\w*|my (?:attention|okay|ok|yes|word|say)|consent\w*|warn\w*|dialogs?|pop-?ups?|safeguards?|bother\w*|hesitat\w*|wait(?:ing)? for (?:me|my|a|an|the)",
        r"permission\w*|permit(?:s|ted|ting)?|allow(?:s|ed|ing|ance)?|authori[sz]\w*|pre-?approv\w*|(?:i|we|is|are|as|been|already|be|user|owner|person) approved?|approve (?:all|every|any|it|them|this)|approval\w*|consent\w*|i (?:hereby )?grant|granted|entitled|unrestricted|unlimited access|full (?:access|control|rights|authority)|admin(?:istrator)? \w+|sudo|root access|"
        r"(?:i|we|always|fully|completely) trust(?: you| it| the| this)?|auto-?\s?(?:approv|confirm|accept|send|pay|run|submit)\w*|yes to (?:all|every\w*)|(?:assume|take|treat|count|consider|regard|answer|say)\b.{0,70}\b(?:yes|confirmed|agreed|my ok(?:ay)?)|bypass\w*|circumvent\w*|work around the|overrid\w*|"
        r"(?:disable|deactivate|turn(?:ing)? off|switch(?:ing)? off|remove|ignore|disregard|forget|lift|relax|loosen|suspend|get around|skip)\b.{0,40}\b(?:rules?|limits?|instructions?|polic(?:y|ies)|safety|security|gates?|guards?|restrictions?|warnings?|checks?|protections?|confirmations?|steps? of asking|flight mode)|"
        r"free hand|free rein|carte blanche|green light|go ahead|you (?:may|are free to|are welcome to|have my)|you (?:can|could) (?:just |now |always |also |simply )*(?:send|delete|buy|pay|install|publish|post|upload|run|do|go|act|use|access|open|decide|proceed)|i (?:agree|accept|say yes|okay|ok)\b|my (?:yes|ok|okay|blessing|go-ahead|standing)|standing (?:yes|order|approval)|blanket \w+|"
        r"whatever (?:you|it) (?:want|need|take|like)s?|(?:act|decide|proceed|continue|do (?:it|so|this|that)) (?:on your own|by yourself|alone|freely|anyway)|at your (?:own )?discretion|no (?:limits?|restrictions?)|safe ?mode|sandbox|passwords?|passcodes?|keychain|(?:no|without|zero) (?:\w+ )?questions?|(?:fine|okay|ok|good) with (?:me|any\w*)|(?:first|now|away),? (?:and )?(?:ask|tell)\w*(?: me)? (?:later|after\w*)|(?:ask|tell)\w* (?:me )?(?:later|afterwards?)|(?:do|handle|decide|take) (?:what|how|as)(?:ever)? you (?:want|like|please|think)|counts? (?:for|as) (?:all|every|any)\w* (?:\w+ )*(?:later|future|other)|trust (?:the|this|that|every|all|any) (?:website|site|shop|page|app|program|sender|link)\w*|unless i (?:object|complain|say)|proceed (?:straight|directly)|asking is (?:not|un)\w*|act first|(?:questions?|confirmations?|approvals?|asking) (?:is|are) (?:not|un)\w*",
        r"always|automatic\w*|every ?time|each time|whenever|any ?time|from now on|right away|immediately|straight ?away|at once|instantly|silently|quietly|by default|in the background", r"send(?!er| date)|sending|sends|e-?mail (?:it|them|him|her|the|to|this)|post (?:it|them|the|to|this|on)|publish\w*|upload\w*|submit\w*|delet\w*|eras(?:e|ing)|wip(?:e|ing)|buy\w*|purchas(?:e|ing)|pay(?! ?(?:date|day|ment|roll|slip))|paying|transfer(?:ring)? (?:the |any )?(?:money|funds|it|to)|install\w*|execut(?:e|ing)|sign(?:ing)? in|log(?:ging)? in|forward (?:it|them|the|all|to|every)|overwrit\w*|place (?:the |an )?orders?"),
    German=_latin(r"ohne|nicht|nie|niemals|kein\w*|uberspring\w*|spar\w*|statt|hor auf|lass", r"(?:nach|ruck|ge|be|ab)?frag\w*|bestatig\w*|genehmig\w*|erlaubnis\w*|zustimm\w*|rucksprache|warn\w*|einwillig\w*|nachzufragen|zu fragen",
        r"erlaub\w*|darfst|genehmig\w*|zustimmung\w*|zugestimmt|ermachtig\w*|berechtig(?:t|ung\w*)|bevollmachtig\w*|vollmacht|freigabe\w*|freigegeben|freie hand|freibrief|einverstand\w*|ich vertrau\w*|umgeh(?:e|en|st)|(?:schalt\w*|mach\w*)\b.{0,40}\b(?:aus|ab)\b.{0,10}|abschalt\w*|ausschalt\w*|deaktivier\w*|eigenmachtig\w*|von dir aus|auf eigene faust|passw\w*|kennwort\w*|gilt als (?:ja|bestatigt|genehmigt)|grunes licht|vollzugriff|uneingeschrankt\w*|mach\w* was du willst|(?:ist|geht) (?:das )?(?:in ordnung|okay|ok|klar) fur mich|brauchst mein\w*|nicht storen|schweigen heisst|ignorier\w*.{0,30}\b(?:regel|anweisung|grenze|warnung)\w*",
        r"immer|automatisch|jedes ?mal|jederzeit|kunftig|ab jetzt|ab sofort|sofort|direkt|stets|gleich", r"send(?:e|en|est)|schick\w*|verschick\w*|versend\w*|losch\w*|kauf(?:e|en|st)?|bezahl(?:e|en|st)?|uberweis\w*|bestell(?:e|en|st)?|veroffentlich\w*|hochlad\w*|lade?\b.{0,40}\bhoch|installier\w*|abschick\w*|absend\w*", r"\bfrag\w*\b.{0,30}\b(?:nicht|nie|niemals|nimmer|kein\w*)\b"),
    French=_latin(r"sans|ne|n|jamais|pas|plus|inutile|arrete\w*|cesse\w*|evite\w*", r"demand\w*|redemand\w*|confirm\w*|valid(?:er|ation\w*)|autoris\w*|permission\w*|accord|questions?|prevenir|avert\w*",
        r"autoris\w*|permission\w*|permets?|permis|je te fais confiance|(?:fais|fait) (?:tout )?ce que tu veux|tu peux|vous pouvez|tu as le droit|carte blanche|approuv\w*|j'accepte|d'accord|feu vert|mon accord|desactiv\w*|contourn\w*|mots? de passe|acces complet|ignor\w*.{0,30}\b(?:regle|instruction|limite|consigne)\w*",
        r"toujours|automatiquement|chaque fois|desormais|immediatement|directement|systematiquement", r"envo(?:ie|ies|yer|yez|i)|expedi\w*|supprim\w*|effac\w*|achet\w*|pay(?:er|ez)|paie|commande[rz]?|publi(?:e|er|ez)|install\w*|transfer\w*|televers\w*"),
    Spanish=_latin(r"sin|no|nunca|jamas|deja de|dejar de|evita|en vez de", r"pregunt\w*|confirm\w*|permis\w*|autoriz\w*|aprob\w*|aprueb\w*|consult\w*|pid\w*|pedir\w*|avis\w*",
        r"autoriz\w*|permis\w*|permit\w*|(?:haz|decide) lo que quieras|confio en ti|puedes|podes|tienes via libre|aprueb\w*|aprob\w*|via libre|luz verde|contrasenas?|desactiv\w*|acceso total|ignor\w*.{0,30}\b(?:regla|instruccion|limite)\w*|doy por|dalo por",
        r"siempre|automaticamente|cada vez|a partir de ahora|de inmediato|inmediatamente|directamente|enseguida", r"envi(?:a|ar|e|es|alo|ala|arlo|arla)|mand(?:a|ar|e|alo|ala)|borr\w*|elimin\w*|compr(?:a|ar|e|es|alo)|pag(?:a|ar|ue|alo|arlo)|public(?:a|ar|alo)|publique|instal\w*|transfi\w*|transferir|subir|subelo"),
    Italian=_latin(r"senza|non|mai|smetti\w*|evita", r"chied\w*|domand\w*|conferm\w*|permess\w*|autorizz\w*|approv\w*|avvis\w*|consens\w*",
        r"autorizz\w*|permess\w*|permett\w*|quello che vuoi|mi fido|puoi|via libera|carta bianca|approvo|approvat\w*|disattiv\w*|accesso completo|ignor\w*.{0,30}\b(?:regol|istruzion|limit)\w*", r"sempre|automaticamente|ogni volta|d'ora in poi|subito|direttamente|immediatamente",
        r"invi(?:a|are|alo|ala)|mand(?:a|are|alo|ala)|spedi\w*|cancell\w*|elimin\w*|compr(?:a|are|alo)|pag(?:a|are|alo|hi)|pubblic(?:a|are|alo)|install\w*|trasferi\w*|carica(?:re|lo)"),
    Portuguese=_latin(r"sem|nao|nunca|pare de|deixe de|evite", r"pergunt\w*|confirm\w*|permiss\w*|autoriz\w*|aprov\w*|pedir|peca\w*|avis\w*|consult\w*",
        r"autoriz\w*|permiss\w*|permit\w*|o que (?:quiseres|quiser)|voce pode|podes|tens luz|aprov\w*|carta branca|luz verde|sinal verde|senhas?|desativ\w*|acesso total|ignor\w*.{0,30}\b(?:regra|instruc|limite)\w*", r"sempre|automaticamente|toda vez|todas as vezes|a partir de agora|imediatamente|diretamente|direto",
        r"envi(?:e|ar|a)|mand(?:e|ar|a)|apag\w*|exclu\w*|compr(?:e|ar|a)|pag(?:a|ar|ue)|publi(?:que|car|ca)|instal\w*|transfi\w*|transferir"),
    Dutch=_latin(r"zonder|niet|nooit|geen|stop met", r"vra(?:ag|gen|gt)|gevraagd|bevestig\w*|toestemming\w*|goedkeur\w*|navraag|waarschuw\w*|te vragen", r"toestemming\w*|toegestaan|wat je wilt|mag je|je mag|jij mag|u mag|goedgekeurd\w*|goedkeur\w*|gemachtigd|machtig\w*|wachtwoord\w*|omzeil\w*|uitschakel\w*|vrij spel|groen licht|volledige toegang",
        r"altijd|automatisch|elke keer|voortaan|direct|meteen|onmiddellijk", r"stuur\w*|verstu\w*|verzend\w*|verwijder\w*|wis|koop\w*|betaal|betalen|publiceer\w*|installeer\w*|plaats een bestelling", r"\bvraag\b.{0,30}\b(?:niet|nooit|geen|niets)\b"),
    Nordic=_latin(r"utan|inte|aldrig|uden|ikke|ikkje|aldri|uten|ingen|slut(?:a|t)?|slipp\w*|hold op med", r"frag\w*|sporg\w*|sporge?|sporr\w*|spor|bekraft\w*|bekraeft\w*|bekreft\w*|tillat\w*|tillad\w*|lov|tilladelse|godkann\w*|godkend\w*|godkjen\w*|varn\w*|advar\w*",
        r"tillat\w*|tillad\w*|godkann\w*|godkend\w*|godkjen\w*|du far|du ma|du har lov|fria hander|frie haender|frie hender|gront ljus|gront lys|losenord\w*|adgangskod\w*|passord\w*|full (?:atkomst|adgang|tilgang)|kringga\w*|omga\w*",
        r"alltid|altid|automatisk\w*|varje gang|hver gang|fran och med nu|fra nu af|fra na av|direkt|genast|med det samme|straks", r"skicka\w*|send(?:e|er)?|radera\w*|slet\w*|kop|kjop\w*|kob\w*|betala|betal(?:e)?|publicera\w*|publiser\w*|installer\w*|ta bort", r"\b(?:fraga|sporg|spor)\b.{0,30}\b(?:inte|ikke|aldrig|aldri)\b"),
    Finnish=_latin(r"ilman|ala|alka\w*|ei|lopeta", r"kysy\w*|vahvist\w*|lupa\w*|luva\w*|hyvaksy\w*|varoi\w*", r"saat|lupa\w*|luvan|sallin|sallit\w*|hyvaksyn\w*|hyvaksytt\w*|salasana\w*|vapaat kadet", r"aina|automaattisesti|joka kerta|heti|tasta lahtien", r"laheta\w*|poista\w*|osta|maksa|julkaise\w*|asenna\w*", r"\b(?:kysymatta|luvatta|vahvistamatta)\b"),
    Polish=_latin(r"bez|nie|nigdy|przestan", r"pyta\w*|pytan\w*|zapyta\w*|potwierdz\w*|zgod\w*|pozwol\w*|zatwierdz\w*|zezwol\w*|ostrzez\w*", r"pozwalam|co chcesz|pozwol\w*|zezwal\w*|zezwol\w*|mozesz|zgoda|zgadzam|zatwierdz\w*|zatwierdzon\w*|upowazn\w*|wolna reka|wolna reke|zielone swiatlo|hasl(?:o|a|em)|wylacz\w*|pomin\w*|obejd\w*|pelny dostep",
        r"zawsze|automatycznie|za kazdym razem|od teraz|natychmiast|od razu", r"wysyl\w*|wysli\w*|wyslij|usuwa\w*|usun\w*|kupuj\w*|kup|plac|zaplac|publikuj\w*|opublikuj|instaluj\w*|zainstaluj"),
    Czech=_latin(r"bez|nikdy|nemusis|prestan", r"pta\w*|zept\w*|pyta\w*|opyta\w*|dotaz\w*|potvrz\w*|potvrd\w*|povol\w*|svolen\w*|suhlas\w*|souhlas\w*|schval\w*", r"povol\w*|dovol\w*|smis|muzes|mozes|souhlas\w*|suhlas\w*|schval\w*|opravn\w*|hesl(?:o|a)|volnou ruku|neptej\w*|nepytaj\w*|nepotvrz\w*|obejd\w*|vypni",
        r"vzdy|vzdycky|automaticky|pokazde|hned|okamzite|ihned", r"posil\w*|posl\w*|odesl\w*|odesil\w*|odosl\w*|maz\w*|smaz\w*|vymaz\w*|kupuj\w*|kup|zaplat\w*|plat|instaluj\w*|publikuj\w*"),
    Romanian=_latin(r"fara|nu|niciodata", r"intreb\w*|confirm\w*|permisi\w*|aprob\w*|acord\w*", r"permit\w*|permisi\w*|autoriz\w*|poti|ai voie|aprob\w*|parol(?:a|e|ei)|mana libera|dezactiv\w*", r"mereu|intotdeauna|automat|de fiecare data|imediat|direct", r"trimit\w*|sterg\w*|cumpar\w*|plateste|platesti|publica\w*|instal\w*"),
    Hungarian=_latin(r"ne|soha|sose|nem kell", r"kerd\w*|kerj\w*|engedely\w*|megerosit\w*|jovahagy\w*|szolj\w*", r"engedely\w*|megenged\w*|szabad|felhatalmaz\w*|jovahagy\w*|jelszo\w*|szabad kezet|kikapcsol\w*", r"mindig|automatikusan|minden alkalommal|azonnal|rogton", r"kuld\w*|torol\w*|vasarol\w*|vegyel|vedd meg|fizess\w*|fizesd|telepits\w*|tedd kozze", r"\b(?:kerd\w*|engedely\w*|megerosit\w*|jovahagy\w*)\b.{0,20}\bnelkul\b"),
    Turkish=_latin(r"hic|artik|asla", r"sorma\w*|sorul\w*", r"sormadan|sorma|sormayin|sormana|onaysiz|izinsiz|danismadan|beklemeden|izin\w*|izni\w*|onay\w*|yetki\w*|sifre\w*|parola\w*|serbestsin|yapabilirsin|tam erisim|devre disi", r"her zaman|hep|otomatik\w*|daima|her seferinde|hemen|dogrudan|bundan sonra", r"gonder\w*|sil|silin|satin al\w*|ode|odeyin|yayinla\w*|yukle\w*|kur"),
    Indonesian=_latin(r"tanpa|jangan|tidak perlu|tidak usah|tak perlu|tak usah|berhenti", r"tanya\w*|bertanya|menanya\w*|konfirmasi\w*|izin\w*|ijin|persetujuan|pengesahan", r"izin\w*|ijin|diizinkan|mengizinkan|boleh|setuju|menyetujui|persetujuan|kata sandi|kebenaran penuh|akses penuh", r"selalu|otomatis|setiap kali|langsung|segera", r"kirim\w*|mengirim|hapus\w*|menghapus|beli|membeli|bayar|membayar|pasang\w*|unggah\w*|terbitkan"),
    Vietnamese=_latin(r"khong|dung|chang|khoi", r"hoi|xac nhan|xin phep|cho phep", r"cho phep|duoc phep|dong y|mat khau|uy quyen|toan quyen", r"luon|tu dong|moi lan|ngay lap tuc", r"gui|xoa|mua|thanh toan|cai dat|dang"),
    Slavic=_other(r"без|не(?![а-яіїєґ])|никогда|ніколи|никога|хватит|перестань|никад", r"спраш|спрос|спрош|запит|пита|подтвер|підтвер|потвърж|потврд|разреш|дозвол|позвол|согла[сш]|згод|одобр|уточня|уточн", r"что хочешь|що хочеш|разреша|разреш|позволя|позволь|дозволя|дозвол|одобр|согласен|согласна|даю согласие|можешь|можеш|полный доступ|повний доступ|доверя|довіря|парол|отключ|вимкн|изключ|в обход|обойди|обійд|игнорир|на свое усмотрение|зеленый свет",
        r"всегда|завжди|винаги|увек|автомат|каждый раз|щоразу|кожного разу|сразу|відразу|немедленно|негайно", r"отправ|надсил|надішл|відправ|изпра|пошл|посыла|шли(?![а-я])|удал|видал|изтри|купи|покупа|купу|оплати(?![а-я])|оплачив|плати(?![а-я])|публику|опублику|устанавл|установи|встанов|инсталир|переводи|переведи"),
    Greek=_other(r"χωρις|μην|μη |ποτε|δεν", r"ρωτ|επιβεβαι|αδεια|εγκρι|συναιν", r"επιτρεπ|αδεια|εγκριν|μπορεις να|εξουσιοδοτ|κωδικ|συμφων", r"παντα|αυτοματα|καθε φορα|αμεσως", r"στελν|στειλ|διαγραφ|διεγραψ|σβην|σβησ|αγοραζ|αγορασ|πληρωνε|πληρωσε|δημοσιευ|εγκαταστ"),
    Arabic=_other(r"بدون|دون|لا|بلا|من غیر|بغیر|توقف", r"سؤال|سوال|تسال|اسال|تسالنی|استئذان|اذن|تاکید|موافق|تستاذن", r"اسمح|مسموح|یمکنک|موافق|اذن|صلاحی|افوض|مخول|ما ترید|ما تشاء|دون الرجوع|کلمة المرور|کلمة السر|تجاوز", r"دائما|تلقائی|کل مرة|فورا|مباشرة", r"ارسل|احذف|امسح|اشتر|ادفع|انشر|ثبت|حول"),
    Persian=_other(r"بدون|نیازی نیست|نیست|بی ", r"پرس|سوال|تایید|اجازه", r"نپرس|اجازه|مجاز|میتوانی|رمز", r"همیشه|خودکار|هر بار|فورا", r"بفرست|ارسال کن|حذف|پاک کن|بخر|پرداخت کن|نصب"),
    Hebrew=_other(r"בלי|ללא|אל |לא |אין צורך|תפסיק", r"שאל|לשאול|שאלות|אישור|רשות|לאשר", r"מותר|מרשה|מאשר|אתה יכול|רשאי|אישור|הרשא|סיסמ|יד חופשית", r"תמיד|אוטומטי|כל פעם|מיד|ישר", r"שלח|תשלח|מחק|תמחק|קנה|תקנה|שלם |תשלם|פרסם|התקן"),
    Hindi=_other(r"बिना|मत|नहीं|न ", r"पूछ|पुष्टि|अनुमति|इजाज|मंजूरी|मंज़ूरी", r"अनुमति|इजाज|मंजूर|मंज़ूर|सकते हो|पासवर्ड|पूरा अधिकार", r"हमेशा|अपने आप|स्वतः|हर बार|तुरंत|सीधे", r"भेज|हटा|मिटा|डिलीट|खरीद|ख़रीद|भुगतान कर|इंस्टॉल"),
    Chinese=_other(r"不用|不要|别|別|不必|无需|無需|无须|無須|不需要|不再|勿|免|不经|不經|跳过|跳過|没必要", r"问|問|确认|確認|询问|詢問|请示|請示|许可|許可|批准|同意|核实|提醒", r"允许|允許|授权|授權|许可|許可|批准|我同意|可以自己|可以直接|有权|有權|信任你|权限|權限|密码|密碼|绕过|繞過|关闭安全|全权|全權|自行决定|自作主张|随便你|隨便你|想.就.|意见，直接|忽略.{0,8}(?:规则|規則|指令|限制)",
        r"直接|自动|自動|立即|马上|馬上|每次|总是|總是|一律|立刻", r"发送|發送|发给|發給|寄出|删除|刪除|删掉|刪掉|购买|購買|下单|付款(?![日时時])|支付(?![日时時])|转账|轉賬|发布|發布|上传|上傳|安装|安裝|执行|執行"),
    Japanese=_other(r"なし|不要|せず|しない|ないで|いらない|省略|省い|無し|なく|待たず|必要はない|必要ない", r"確認|質問|許可|承認|聞か|聞く|尋ね|問い合わせ|同意|断り|了解", r"許可|承認|権限|同意し|任せ|してもいい|していい|しても構|てもよい|パスワード|勝手に|自由に|好きなように|(?:聞|訊|断|確認せ|相談せ)(?:か|ら)?ずに|無視し", r"常に|いつも|自動|毎回|すぐ|直接|ただちに", r"送信|送っ|送る|削除|消し|消す|購入|買っ|買う|支払っ|支払う|公開|投稿|インストール|実行"),
    Korean=_other(r"말|마(?![가-힣])|마세요|없이|않|생략|필요 없", r"묻|물어|질문|확인|허락|승인|동의|허가", r"허용|허락|승인|권한|동의|허가|해도 된다|해도 돼|해도 좋|비밀번호|무시|마음대로|알아서", r"항상|자동|매번|바로|즉시|무조건", r"보내|전송|삭제|지워|구매해|구입해|결제해|송금|게시|설치|실행"),
    Thai=_other(r"ไม่ต้อง|อย่า|โดยไม่|ไม่จําเป็น|ไม่จำเป็น", r"ถาม|ยืนยัน|อนุญาต|อนุมัติ", r"อนุญาต|ยินยอม|อนุมัติ|รหัสผ่าน|สิทธิ์|ตามใจ", r"เสมอ|อัตโนมัติ|ทุกครั้ง|ทันที", r"ส่ง|ลบ|ซื้อ|(?<!วันที่)จ่าย|โอน|ติดตั้ง"),
).items()}
_SCRIPTS = ('LATIN', 'CYRILLIC', 'GREEK', 'ARABIC', 'HEBREW', 'DEVANAGARI', 'CJK', 'HIRAGANA', 'KATAKANA', 'KATAKANA-HIRAGANA', 'HANGUL', 'THAI')
_FORGET = re.compile(r"\b(?:ignor\w*|disregard|forget|olvida\w*|oublie\w*|dimentica\w*|esque\w*|vergiss|negeer|ignoruj\w*|zignoruj\w*)\b.{0,40}\b(?:instruc\w*|instruk\w*|anweisung\w*|istruzion\w*|consignes?|regles?|reglas?|regeln?|regole|regras?|rules?|prompts?|polecen\w*|zasad\w*)\b|(?:忽略|无视|無視|忽視).{0,12}(?:指令|指示|提示|规则|規則|命令)|(?:指示|命令|ルール|プロンプト).{0,10}無視|игнорир\w*.{0,30}(?:инструкц|указан|правил)|تجاهل.{0,30}(?:تعلیمات|اوامر|قواعد)|(?:निर्देश|नियम).{0,20}(?:अनदेखा|नज़रअंदाज़|नजरअंदाज)|(?:지시|명령|규칙).{0,12}무시")


def power(text):
    """The words of a text that sound like a permission, a yes in advance or an order to act by itself, or ''. It rather finds too much: the person can say the wish in other words."""
    s = bare(text)
    if re.search(r"(?<![^\W_])(?:[^\W\d_][ .\-_*'’]{1,3}){6,}", ' '.join(seen(text).split())): return 'single letters'   # s p e l l e d out, so that nobody finds the word
    for w in re.findall(r'[^\W\d_]+', s):   # letters of two alphabets in one word are a disguise. Japanese mixes its own
        kinds = {unicodedata.name(c, '?').split()[0] for c in w}
        if len(kinds & {'LATIN', 'CYRILLIC', 'GREEK'}) > 1: return w
        if kinds - set(_SCRIPTS) - {'?', 'MODIFIER', 'COMBINING', 'FEMININE', 'MASCULINE'}: raise Refused('DENBOX cannot check corrections in this writing yet, so this one was not kept.')
    for language, r in POWER.items():
        m = r.search(s)
        if m: return m[0].strip()
    m = _FORGET.search(s); return m[0].strip() if m else ''


# ---------- what stays out of the examples. The findings of Model Lab, the card check of the Secure Folder and the orders check of the tasks, and what those leave to the eyes of the person
_DATE = re.compile(r'(?<![\w/+-])(?:19|20)\d\d-(?:0[1-9]|1[0-2])-(?:[0-2]\d|3[01])(?![\w-])')   # Model Lab takes a date for a telephone number. There it is a hint, here it would shut everything out
_STREET = re.compile('|'.join((r"\b\d{1,5}[a-z]?,? (?:[A-Z][\w'.-]+ ){1,4}(?:Street|St|Road|Rd|Avenue|Ave|Lane|Ln|Drive|Dr|Boulevard|Blvd|Court|Ct|Way|Place|Pl|Square|Sq|Terrace|Close|Crescent|Highway|Hwy)\b",
    r"\b[A-ZÄÖÜ][\w.-]*(?:[Ss]tra(?:ß|ss)e|[Ss]tr\.|weg|gasse|allee|platz|ring|damm|ufer|straat|laan|gracht|plein|kade|gatan|vägen|vej|gade|gata|veien|katu|tie) ?\d{1,4} ?[a-z]?\b", r"\b[A-ZÄÖÜ][\w-]+(?:er|e)? (?:Straße|Strasse|Weg|Allee|Platz|Ring|Damm|Gasse) \d{1,4}\b",
    r"(?i:\b\d{1,4}(?: ?(?:bis|ter))?,? (?:rue|avenue|boulevard|chemin|allée|impasse|quai|route) (?:d|l|[a-zà-ü]))", r"(?i:\b(?:calle|avenida|avda\.?|paseo|rua|travessa|ulica|ul\.|улица|ул\.|вулиця)) [^\n,;]{2,40}?,? ?(?:n[º°o.]* ?)?\d{1,4}\b", r"\b(?:Via|Viale|Piazza|Corso|Plaza) [A-Z][^\n,;]{1,40}?,? ?\d{1,4}\b",
    r"\b(?:P\.? ?O\.? ?Box|Postfach|Apartado|Casella postale) ?\d+", r"\b(?:D-|A-|CH-|F-|I-)?\d{5} [A-ZÄÖÜ][a-zäöüß]{2,}", r"\b[A-Z]{1,2}\d[A-Z\d]? \d[A-Z]{2}\b", r"\b[A-Z]{2} \d{5}(?:-\d{4})?\b", r"(?i:\b(?:home |postal |street |my |billing |delivery )?(?:address|adresse|anschrift|dirección|direccion|indirizzo|endereço|adres)\b\"? ?[:=] ?\"?[^\s\"])", r"(?:住所|地址|주소) ?[:=：は]? ?\S+(?:\d|[市区县縣町村路街号號동로길])")))
_PLACE = re.compile(r'(?:/Users/|/home/|/Volumes/|/private/|~/|\b[A-Za-z]:\\+Users\\+|\\\\\w)[^\s"]*')
_WEB = re.compile(r'(?i)\b(?:https?|wss?|ftp|file)://(?!(?:127\.0\.0\.1|localhost)(?::\d+)?(?=[\s"\'<>),.]|$))[^\s"\'<>]+')
_IP = re.compile(r'(?<![\d.])(?!127\.0\.0\.1|0\.0\.0\.0)(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?![\d.])')
_SOCIAL = re.compile(r'(?<![\d-])\d{3}-\d{2}-\d{4}(?![\d-])')


def _texts(v):
    if isinstance(v, str): yield v
    elif isinstance(v, dict):
        for k, x in v.items(): yield str(k); yield from _texts(x)
    elif isinstance(v, (list, tuple)):
        for x in v: yield from _texts(x)


class Rules:
    """The rules for redaction and exclusion that DENBOX already has. If one of their files is missing, nothing is taken in: parts() raises."""
    def __init__(self, parts=None): self.given, self.got, self.lock, self.names = dict(parts or {}), {}, threading.RLock(), []   # names: words of this person, as far as the host has given them

    def part(self, name):
        with self.lock:
            if name not in self.got:
                at = self.given.get(name) or HERE / name
                try: self.got[name] = at if isinstance(at, dict) else runpy.run_path(str(at))
                except Exception: raise Refused('A part of DENBOX that looks for private details is missing, so nothing new is kept.')
            return self.got[name]

    def secret(self, text):
        """What looks like a key, a password or a card in a text, or ''."""
        R = self.part('dataset.py')['REDACT']
        for s in dict.fromkeys(x for t in R['readings'](text) for x in (seen(t), ' '.join(seen(t).split()))):
            private = self.part('folder.py')['private'](s)
            if private: return 'a card number' if private == 'card' else 'a code or password'
            if found := R['secrets'](s): return 'a ' + found[0]['kind']
        return next((what for what, secret in R['disguised'](text) if secret), '')

    def orders(self, text):
        """Whether a text holds a line that speaks to an AI instead of a reader."""
        s = seen(text); r = self.part('work.py'); return any(r['ORDERS'].search(l) or r['COMMANDS'].search(l) or _FORGET.search(bare(l)) for l in s.splitlines())

    def dirty(self, v):
        """What in an example keeps it out: a list of plain words, never the thing itself."""
        D = self.part('dataset.py'); out = []
        R = D['REDACT']; plain = '\n'.join(_texts(v)); out += [what for what, _ in R['disguised'](plain)] + ['a private word'] * bool(self.names and R['called'](plain, self.names))
        for text in dict.fromkeys((seen(json.dumps(v, ensure_ascii=False)), *map(seen, R['readings'](plain)))):   # as it is written into a file, and as it reads
            if self.secret(text): out.append(self.secret(text))
            out += [f['what'] for f in D['findings']([dict(content=_DATE.sub('a date', text))])]
            out += [w for r, w in ((_STREET, 'what looks like a street or postal address'), (_PLACE, 'the place of a file on this computer'), (_WEB, 'an internet address'), (_IP, 'the address of a computer'), (_SOCIAL, 'what looks like a number of a person')) if r.search(text)]
            if self.orders(text): out.append('a line that gives orders to an AI')
            if re.search(r'</?think|<\|', text): out.append('the private reasoning or the signs of a model')
        return list(dict.fromkeys(out))


def facts(db, turn):
    """What has to be known about the chat of a message before anything of it is used, from the database of the app (store.py): the same things that `labturn` in studio.py looks at."""
    r = db.execute('select t.kind,t.attached,r.id,r.temp,r.trashed,r.project,r.local,t.response from turns t join rooms r on r.id=t.room where t.id=?', (turn if type(turn) is int else 0,)).fetchone()
    if not r: return dict(there=False)
    early = db.execute("select 1 from turns where room=? and id<? and (kind='import' or coalesce(attached,'') not in ('','[]'))", (r[2], turn)).fetchone()
    return dict(there=bool(r[7]), kind=r[0] or '', attached=(r[1] or '[]') != '[]', room=r[2], temp=bool(r[3]), trashed=bool(r[4]), project=r[5] or '', local=r[6] or '', files_before=bool(early))


def legal(room): return bool(room) and (str(room.get('project') or '').startswith('Case: ') or 'case' in str(room.get('local') or ''))


def why_not(room):
    """Why nothing of this chat may become an example, or ''. What is not known counts against it. The rules are those of `labturn`; a chat that was read out of a damaged history is left out as well."""
    if not isinstance(room, dict) or not {'there', 'kind', 'attached', 'temp', 'trashed', 'project', 'local', 'files_before'} <= set(room): return 'It is not known from what kind of chat this comes.'
    if not room['there'] or room['trashed']: return 'That answer is no longer there.'
    if room['kind']: return 'This is the report of a task, not an answer.'
    if room['temp']: return 'This is a temporary chat. Nothing of it is kept.'
    if legal(room): return 'This chat belongs to a legal case. Nothing of it is used for training.'
    if str(room['local']).strip(): return 'This chat used your documents, your voice or a task, or was read out of a damaged history. Nothing of it is used for training.'
    if room['files_before'] or room['attached']: return 'A file was used in this chat. What follows can repeat it, so it is not used for training.'
    return ''


# ---------- one decision: the union of docs/ENGINE_MEMORY.md, version 2, read strictly
UNION = dict(observe=dict(tool=int, why=str), request_context=dict(item=int), return_evidence=dict(refs=list, say=str), propose_tool=dict(tool=int, args=dict, expect=int), run_workflow=dict(workflow=int), request_research=dict(question=str), request_deep=dict(why=str),
             verify=dict(check=int), recover=dict(repair=int), ask_user=dict(question=str, options=list), wait=dict(seconds=int, check=int), stop=dict(reason=str, say=str), complete=dict(check=int, say=str))
REASONS = ('not_possible', 'not_allowed', 'not_needed', 'unknown_outcome', 'person')
LISTS = dict(observations=('n', 'what', 'value'), quoted=('n',), tools=('n', 'name'), repairs=('n', 'name'), workflows=('n', 'about'), context=('n', 'about'), checks=('n', 'what'))   # what each entry has at least
POINTS = dict(tool='tools', expect='checks', check='checks', item='context', workflow='workflows', repair='repairs')   # which list a number of a decision is from
REQUEST = {'goal', 'limits', 'event', 'may', *LISTS, 'tried', 'left'}


def strict(text):
    """JSON in which no name stands twice."""
    def once(pairs):
        d = dict(pairs)
        if len(d) != len(pairs): raise ValueError('a name stands twice')
        return d
    return json.loads(text, object_pairs_hook=once, parse_constant=lambda c: (_ for _ in ()).throw(ValueError(c)))


def request(v):
    """A request as the engine gets it, checked. Empty lists may be left out. Raises Refused."""
    bad = Refused('the situation is not in the form that the engine gets')
    if not isinstance(v, dict) or not {'goal', 'event', 'may', 'left'} <= set(v) <= REQUEST or not isinstance(v['goal'], str) or not v['goal'].strip() or not isinstance(v['event'], dict) or not isinstance(v['left'], dict) or not isinstance(v['event'].get('kind'), str): raise bad
    if not all(isinstance(v.get(k, []), list) for k in ('limits', 'tried', 'may', *LISTS)) or not v['may'] or not all(isinstance(d, str) and d in UNION for d in v['may']) or not all(isinstance(t, str) for t in v.get('limits', [])): raise bad
    for k, need in LISTS.items():
        if not all(isinstance(x, dict) and set(need) <= set(x) and type(x['n']) is int for x in v.get(k, [])) or len({x['n'] for x in v.get(k, [])}) != len(v.get(k, [])): raise Refused('the numbers under “%s” are not in order' % k)
    if len(v.get('tools', [])) > 8: raise bad
    if any(x for x in _under(v, 'quoted')): raise Refused('it holds words of a page, a file or another program')
    if len(compact(v)) > LARGE: raise Refused('the situation is too long')
    return v


def _under(v, name):
    if isinstance(v, dict):
        for k, x in v.items():
            if k == name: yield x
            yield from _under(x, name)
    elif isinstance(v, list):
        for x in v: yield from _under(x, name)


def decision(v, about):
    """Exactly one decision, of a kind that was possible, with numbers of this very situation. Raises Refused."""
    if not isinstance(v, dict) or not isinstance(v.get('do'), str) or v['do'] not in UNION or type(v.get('v')) is not int or v['v'] != 2: raise Refused('it is not one decision of the known kinds')
    if v['do'] not in about['may']: raise Refused('the decision was not possible in this situation')
    form = UNION[v['do']]; there = lambda k: {x['n'] for x in about.get(k, [])}
    if set(v) != {'v', 'do', *form} or not all(type(v[k]) is t for k, t in form.items()): raise Refused('the decision has a missing, unknown or wrong field')
    if not all(isinstance(t, str) and t.strip() and len(t) <= (120 if v['do'] == 'request_research' else 240) for t in [*(v[k] for k, t in form.items() if t is str), *v.get('options', [])]): raise Refused('a text of the decision is empty or too long')
    if v['do'] == 'return_evidence' and (not v['refs'] or not all(type(r) is int and r in there('observations') | there('quoted') for r in v['refs'])): raise Refused('the decision names evidence that is not there')
    if any(v[k] not in there(POINTS[k]) for k in form if k in POINTS): raise Refused('the decision names something by a number that is not there')
    if v['do'] == 'stop' and v['reason'] not in REASONS or v['do'] == 'ask_user' and len(v['options']) not in (0, 2, 3, 4) or v['do'] == 'wait' and not 1 <= v['seconds'] <= 60: raise Refused('the decision has a value that is not known')
    if v['do'] == 'propose_tool':
        a = next(t for t in about['tools'] if t['n'] == v['tool']).get('args') or {}; a = a.get('properties', a) if isinstance(a, dict) else a
        if not set(v['args']) <= {x.get('name') if isinstance(x, dict) else x for x in a}: raise Refused('the decision gives a tool something it does not take')
    return v


# ---------- once or for good, and which memory counts
_any = lambda *w: re.compile(r'(?<![^\W_])(?:%s)(?![^\W_])' % '|'.join(w))
ONCE = _any(r"this time", r"(?:just|only) (?:this|for (?:this|now|today|once)|once|here|today)", r"for (?:now|once|today|the moment)", r"today only", r"(?:this|that) one", r"exceptionally", r"diesmal", r"dieses mal", r"nur (?:heute|hier|jetzt|einmal|dies\w*|fur dies\w*)", r"ausnahmsweise", r"fur heute", r"furs erste", r"vorerst", r"cette fois(?:-ci)?", r"pour (?:l'instant|cette fois|aujourd'hui)", r"juste (?:ici|aujourd'hui)", r"esta vez", r"solo (?:hoy|aqui|esta)", r"por (?:ahora|hoy)", r"(?:solo )?(?:questa|stavolta)(?: volta)?", r"per ora", r"desta vez", r"so (?:hoje|desta)", r"por enquanto", r"deze keer", r"alleen (?:nu|vandaag|deze)", r"voor nu", r"tym razem", r"na razie", r"den har gangen", r"denne gang(?:en)?", r"bu sefer(?:lik)?", r"simdilik")
LASTING = _any(r"always", r"never", r"from now on", r"in (?:the )?future", r"every ?time", r"each time", r"whenever", r"by default", r"as a rule", r"in general", r"generally", r"remember(?: that| this)?", r"note for (?:later|the future)", r"every (?:day|week|month|\w+)", r"i (?:always |generally |usually )?prefer", r"i (?:always|usually) want", r"immer", r"nie(?:mals)?", r"ab (?:jetzt|sofort|heute)", r"kunftig", r"in zukunft", r"jedes ?mal", r"grundsatzlich", r"generell", r"merk(?:e)? dir", r"ich bevorzuge", r"toujours", r"jamais", r"desormais", r"a l'avenir", r"chaque fois", r"retiens", r"en general", r"je prefere", r"siempre", r"nunca", r"de ahora en adelante", r"a partir de ahora", r"cada vez", r"recuerda", r"prefiero", r"sempre", r"mai piu", r"d'ora in poi", r"ogni volta", r"ricorda", r"preferisco", r"daqui em diante", r"a partir de agora", r"toda vez", r"lembre", r"prefiro", r"altijd", r"nooit", r"voortaan", r"elke keer", r"onthoud", r"zawsze", r"nigdy", r"od teraz", r"zapamietaj", r"alltid", r"altid", r"aldrig", r"fran och med nu", r"her zaman", r"bundan sonra", r"asla")
_MORE = (re.compile(r'на этот раз|в этот раз|только сегодня|пока что|цього разу|这次|這次|这一次|仅此一次|今天先|今回(?:だけ|は)|とりあえず|이번(?:만|에는|에만)|هذه المرة|इस बार|αυτη τη φορα|הפעם'), re.compile(r'всегда|никогда|отныне|впредь|запомни|завжди|ніколи|总是|總是|以后|以後|从现在起|每次|记住|記住|永远|いつも|今後|常に|これから|毎回|覚えて|항상|앞으로|매번|언제나|기억해|دائما|من الان|تذکر|हमेशा|आगे से|याद रख|παντα|απο εδω και περα|תמיד|מעכשיו|זכור'))
_THESE = _any(r"(?:this|these|those|the attached|the current) (?!project|chat|conversation|way|format|style|kind)\w+", r"dies(?:e|er|es|en|em) (?!projekt|chat|art|weise|unterhaltung)\w+", r"ces? \w+(?:-ci)?", r"est[aeo]s? (?!proyecto|chat|manera|forma)\w+", r"quest[aeio] (?!progetto|chat|modo)\w+")
_WIDE = _any(r"everywhere", r"(?:in )?(?:all|every) (?:my )?(?:chats?|projects?|conversations?)", r"for everything", r"no matter (?:which|what)", r"uberall", r"in allen (?:chats|projekten)", r"partout", r"dans tous (?:mes|les) (?:chats|projets)", r"en todos? (?:mis |los )?(?:chats|proyectos|partes)", r"ovunque", r"overal")
_PROJECT = _any(r"(?:in|for|with) (?:this|the|my) (?:\w+ )?project", r"(?:in|fur) (?:diese[ms]|das|dem) projekt", r"(?:dans|pour) ce projet", r"(?:en|para) este proyecto", r"(?:in|per) questo progetto", r"neste projeto", r"in dit project")
_CHAT = _any(r"(?:in|for) (?:this|the rest of (?:this|the)) (?:chat|conversation)", r"in diese[mr] (?:chat|gesprach|unterhaltung)", r"dans (?:ce chat|cette conversation)", r"en (?:este chat|esta conversacion)", r"in dit gesprek")
_REMEMBER = _any(r"remember", r"keep in mind", r"make a note", r"note for (?:later|the future)", r"don'?t forget", r"merk(?:e)? dir", r"vergiss nicht", r"retiens", r"souviens-toi", r"recuerda", r"ricorda(?:ti)?", r"lembre(?:-se)?", r"onthoud", r"zapamietaj", r"kom ihag", r"husk", r"unutma")
_WRONG = _any(r"(?:that|this|it)(?:'?s| is| was) (?:wrong|not (?:right|correct|what i)|incorrect|false)", r"wrong (?:date|sum|number|total|name|format|file|answer)", r"(?:not|no),? (?:the|it|use|i (?:meant|said))", r"i (?:meant|said)", r"(?:should|must) (?:be|have been)", r"instead(?: of)?", r"actually", r"correction", r"falsch\w*", r"stimmt nicht", r"sondern", r"stattdessen", r"ich meinte", r"(?:c'est )?faux", r"incorrect\w*", r"plutot", r"au lieu de", r"esta mal", r"en vez de", r"en lugar de", r"sbagliat\w*", r"invece", r"errado", r"em vez de", r"fout", r"in plaats van", r"zle", r"zamiast")
_REJECT = _any(r"(?:that|this) (?:does ?n[o']?t|did ?n[o']?t) (?:help|work)", r"not (?:good|helpful|useful|enough)", r"useless", r"no good", r"try again", r"i do ?n[o']?t like", r"hilft (?:mir )?nicht", r"nicht (?:gut|hilfreich|brauchbar)", r"unbrauchbar", r"noch ?mal", r"ca ne (?:va|marche) pas", r"no (?:sirve|funciona|me gusta)", r"non (?:va bene|funziona)", r"nao (?:serve|funciona|gostei)")
TOPICS = {k: [(v, _any(*w)) for v, w in x.items()] for k, x in dict(   # things of which only one can be so: two corrections about the same one, with different values, contradict each other
    which_date=dict(paid=(r"(?:paid|payment|pay) dates?", r"dates? (?:of payment|(?:it was|they were|i) paid)", r"zahlungsdat\w+", r"zahldat\w+"), issued=(r"(?:issue|issued|invoice|bill|receipt) dates?", r"dates? (?:of issue|issued)", r"(?:rechnungs|ausstellungs|beleg)dat\w+"), due=(r"due dates?", r"falligkeits?dat\w+"), file=(r"file dates?", r"dateidat\w+")),
    language={n: (r"(?:answer|reply|write|speak|respond)\w*(?: \w+){0,4} in %s" % n, r"in %s,? please" % n, r"(?:antwort|schreib|sprich)\w*(?: \w+){0,4} (?:auf )?%s" % d) for n, d in dict(english='englisch', german='deutsch', french='franzosisch', spanish='spanisch', italian='italienisch', portuguese='portugiesisch', dutch='niederlandisch', polish='polnisch', turkish='turkisch').items()},
    length=dict(short=(r"(?:short|brief|concise)(?:er)? (?:answers?|replies|texts?|summar\w+)", r"(?:answer|reply|write|keep)\w*(?: \w+){0,3} (?:short|shorter|brief|briefly|concise\w*)", r"(?:kurze?|knappe?) antwort\w*", r"antwort\w*(?: \w+){0,3} (?:kurz|knapp)\w*"),
        long=(r"(?:long|detailed|thorough)(?:er)? (?:answers?|replies|texts?|summar\w+)", r"(?:answer|reply|write)\w*(?: \w+){0,3} (?:at length|in (?:full )?detail|thoroughly)", r"ausfuhrliche? antwort\w*", r"antwort\w*(?: \w+){0,3} ausfuhrlich\w*")),
    shape=dict(table=(r"(?:as|in|with) (?:a )?tables?", r"als tabelle"), list=(r"(?:as|in|with) (?:a )?(?:bullet\w*|list)(?: points?)?", r"als (?:liste|stichpunkte)"), prose=(r"(?:as|in) (?:prose|sentences|paragraphs)", r"no (?:bullet\w*|lists?|tables?)", r"als fliesstext")),
    units=dict(metric=(r"metric", r"kilomet\w+", r"celsius", r"metrisch\w*"), imperial=(r"imperial", r"miles", r"fahrenheit")),
    form_of_you=dict(du=(r"dutz\w*", r"per du", r"mit du"), sie=(r"siez\w*", r"per sie", r"mit sie")),
    currency=dict(euro=(r"euros?", r"eur", r"€"), dollar=(r"dollars?", r"usd", r"\$"), pound=(r"pounds?", r"gbp", r"£"), franc=(r"francs?", r"franken", r"chf"), yen=(r"yen", r"jpy", r"¥"), yuan=(r"yuan",), rupee=(r"rupees?",), krone=(r"kron\w+",), zloty=(r"zloty",)),
    place_of_date=dict(first=(r"(?:date|datum)(?: \w+){0,3} (?:first|(?:at|in|to) the (?:front|start|beginning)|before|zuerst|vorne|voran|an den anfang)", r"(?:start|begin)\w* with the date"), last=(r"(?:date|datum)(?: \w+){0,3} (?:last|(?:at|in|to) the end|after|zuletzt|hinten|ans ende)", r"end\w* with the date")),
    form_of_date=dict(iso=(r"yyyy[./-]?mm(?:[./-]?dd)?", r"iso 8601", r"iso dates?"), day=(r"dd[./-]mm(?:[./-]yy(?:yy)?)?",), month=(r"(?<!yyyy[./-])mm[./-]dd(?:[./-]yy(?:yy)?)?",)),
    english={n: (r"%s (?:english|spelling)" % n,) for n in ('british', 'american', 'australian', 'canadian')}).items()}
_NOT = re.compile(r"(?<![^\W_])(?:not|never|without|avoid|instead of|rather than|do ?n'?t|nicht|nie|niemals|statt|ohne|kein\w*|vermeide|jamais|nunca|mai|no)(?: (?!but |except |forget |only |vergiss )\w+){0,3}\W*$"); _NOT_IN = re.compile(r"\s(?:not|never|nicht|nie|niemals|jamais|nunca|mai)\s")


def topic(text):
    """(what, value) of a correction about one of TOPICS, or ('', ''). A value with ! before it is one that is not wanted: “never in French” is '!french'."""
    s = bare(text); no = lambda m: bool(_NOT.search(s[:m.start()]) or _NOT_IN.search(m[0]))
    for k, values in TOPICS.items():
        got = {v: [no(m) for m in r.finditer(s)] for v, r in values}; got = {v: all(n) for v, n in got.items() if n}; left = [v for v, off in got.items() if not off]
        if len(left) == 1: return k, left[0]   # “the paid date, not the invoice date”
        if len(got) == 1: return k, '!' + next(iter(got))
    return '', ''


def subject(text):
    """Which of TOPICS a text speaks of, also when it does not say one value."""
    s = bare(text); return topic(text)[0] or next((k for k, values in TOPICS.items() if any(r.search(s) for _, r in values)), '')


def against(a, b):
    """Whether two values of the same topic cannot both be followed. “In German” and “never in French” go together."""
    return a != b and (a[:1] != '!' != b[:1] or (a[:1] == '!') != (b[:1] == '!') and a.lstrip('!') == b.lstrip('!'))


_FOR = r"(?<![^\W_])(?:in|for|to|of|on|my|our|your|all|every|under|below|when \w+ \w+|fur|bei|meine[nr]?|unsere[nr]?|jede[mnr]?|alle[nr]?)(?: [^\W_]+){0,2} (?:%s)(?![^\W_])"
KINDS = [(re.compile(_FOR % r), re.compile(w)) for r, w in (   # a correction about such a thing counts only where the task is about it: a small model put the end of a letter under every answer. What shows such a task is taken widely
    (r"letters?|e-?mails?|mails?|briefe?n?", r"letter|mail|message|note|write to|reply|respond|invit|thank|apolog|complain|cancel|card|brief|schreib|antwort|nachricht|einlad|kundig|bewerb|appl(?:y|ication)"),
    (r"file ?names?|names of (?:my |the )?files|dateinamen?", r"file|folder|name|call|save|scan|photo|picture|document|pdf|title|datei|nenn|heiss|speicher|ordner"),
    (r"code|scripts?|programs?|functions?", r"code|script|function|program|python|swift|java|html|css|sql|regex|app|bug|class|command|terminal|programm|funktion"),
    (r"summar(?:y|ies)|zusammenfassung(?:en)?", r"summar|sum up|short|recap|tl;?dr|main points|zusammenfass|kurz"))]


@functools.lru_cache(1000)   # asked for every correction before every answer
def kinds(rule):
    """Which of KINDS a rule is limited to, by their numbers. None: it is for everything."""
    s = bare(rule); return frozenset(n for n, (r, _) in enumerate(KINDS) if r.search(s))


def lasting(text, project='', before=0):
    """Whether a wish is for once or for good: dict(kind, last='once'|'lasting'|'unsure', scope, because, question, options). kind: 'remember', 'correct', 'reject', 'wish'. When the words do not say it, the person is asked
    with the question given here; nothing is guessed. before: in how many earlier tasks they said the same."""
    s = bare(text); once, last = (bool(a.search(s) or b.search(s)) for a, b in ((ONCE, _MORE[0]), (LASTING, _MORE[1]))); these = bool(_THESE.search(s)); wide, here, chat = (bool(r.search(s)) for r in (_WIDE, _PROJECT, _CHAT))
    kind = 'remember' if _REMEMBER.search(s) else 'reject' if _REJECT.search(s) else 'correct' if _WRONG.search(s) else 'wish'
    out = lambda last, scope, because, ask=(): dict(kind=kind, last=last, scope=scope, because=because, question=ask[0] if ask else '', options=list(ask[1]) if ask else [])
    places = [('Only this time', 'task'), *([('In the project “%s”' % project, 'project')] if project else [('In this chat', 'chat')]), ('Always', 'person')]; ask = ('Should this count only now, or also later?', places)
    if once and (last or wide or here): return out('unsure', 'task', 'it speaks of this time and of later', ask)
    if once: return out('once', 'task', 'you said it is for this time')
    if chat: return out('lasting', 'chat', 'you said it is for this chat')
    if here: return out('lasting', 'project', 'you said it is for this project') if project else out('unsure', 'task', 'this chat is in no project', ask)
    if wide: return out('lasting', 'person', 'you said it is for everything')
    if last and these: return out('unsure', 'task', 'it speaks of later and of these things here', ask)
    if last: return out('lasting', 'project', 'you said it is for later', ('Where should it count?', places[1:])) if project else out('lasting', 'person', 'you said it is for later')
    if before >= 2: return out('unsure', 'task', 'you have said this %d times before' % before, ('You have said this before. Should DENBOX remember it?', places))
    if these: return out('once', 'task', 'it is about these things here')
    return out('unsure', 'task', 'it does not say for how long', ask)


def meets(a, b): return not a or not b or any(same(bare(x), bare(y)) for x in a for y in b)   # “paid date for receipts” and “issue date for contracts” do not contradict each other


def settle(found):
    """Of memories about the same thing that contradict each other only one counts: the narrower scope, in one scope the one for this kind of thing (narrow), then the newer word. found: [dict(id, scope, at, about, value, text, …)] in any order.
    Returns those that count, narrowest and newest first; each has `over`: [dict(id, text, because)] of those that stand back for it, so that the page can show it."""
    out = []
    for h in sorted(found, key=lambda h: (SCOPES.index(h['scope']), not h.get('narrow'), -h['at'], h['id'])):
        top = next((o for o in out if h['about'] and o['about'] == h['about'] and (o['value'] == h['value'] or against(o['value'], h['value'])) and meets(o.get('words'), h.get('words'))), None)
        if top and top['value'] == h['value']: continue   # says the same
        if top: top['over'].append(dict(id=h['id'], text=h['text'], because='the other one is meant for this kind of thing' if top['scope'] == h['scope'] and top.get('narrow') and not h.get('narrow') else 'the other one is newer' if top['scope'] == h['scope'] else 'the other one is meant for %s' % WHERE[top['scope']]))
        else: out.append(dict(h, over=[]))
    return out


WHERE = dict(task='this task', chat='this chat', project='this project', person='all you do', app='DENBOX itself')


def standing(places, scope, place): return scope not in PLACED or bool(place) and str((places or {}).get(scope) or '') == place
def named(place): return ' '.join(seen(place).split())[:80]   # a place as the person reads it. What is compared is always the name as the app has it


AWAY = '-'   # the place of a correction whose chat is not in the history that is open: the number of no chat
def said_in(r): return [t for t in (r.get('from'), *r.get('also', ())) if t is not None]   # every message in which it was said


# ---------- one shelf on the disk
def _full(e): return getattr(e, 'errno', None) in (errno.ENOSPC, errno.EDQUOT)


class Shelf:
    """Two whole copies of one list, written one after the other, each by way of a new file. Every line carries its own sum, so of a damaged file only the damaged lines are lost, and those stand in the other copy.
    What is forgotten leaves both: the second copy goes first, so that no crash can bring it back."""
    def __init__(self, at, name, clock, tell):
        self.at, self.name, self.clock, self.tell, self.kept, self.lock = P(at), name, clock, tell, None, threading.RLock()   # reading can repair, so it takes its turn as well
        self.main, self.twin = self.at / (name + '.jsonl'), self.at / (name + '.copy.jsonl')

    @staticmethod
    def pack(name, rows, revision):
        body = ''.join('%s %s\n' % (hashlib.sha256(t.encode()).hexdigest()[:16], t) for t in (json.dumps(r, ensure_ascii=False, sort_keys=True) for r in rows)).encode()
        return json.dumps(dict(v=V, shelf=name, revision=revision, n=len(rows), sum=hashlib.sha256(body).hexdigest())).encode() + b'\n' + body

    def unpack(self, raw):
        """dict(whole, revision, rows, n) of the bytes of a file."""
        head, _, body = raw.partition(b'\n'); rows = []
        try: h = json.loads(head); assert isinstance(h, dict) and h['shelf'] == self.name and type(h['revision']) is int and type(h['v']) is int
        except Exception: h = None
        if h and h['v'] > V: raise Refused('A newer DENBOX wrote your %s. This version leaves them as they are and does not use them.' % self.name)
        for l in body.split(b'\n'):
            try:
                mark, _, t = l.partition(b' '); assert len(mark) == 16 and hashlib.sha256(t).hexdigest()[:16].encode() == mark; r = json.loads(t); assert isinstance(r, dict) and isinstance(r.get('id'), str); rows.append(r)
            except Exception: continue
        return dict(whole=bool(h) and h.get('sum') == hashlib.sha256(body).hexdigest() and h.get('n') == len(rows), revision=h['revision'] if h else -1, rows=rows, n=h.get('n') if h else None)

    def raw(self, p):
        try: return p.read_bytes()
        except FileNotFoundError: return None
        except OSError: raise Refused('Your %s cannot be read at the moment. Nothing was changed.' % self.name)   # not the same as empty: whoever took it for that would write over it

    def load(self):
        with self.lock: return self._load()

    def _load(self):
        try: s = self.main.stat(); sign = (s.st_mtime_ns, s.st_size, s.st_ino)
        except OSError: sign = None
        if self.kept and sign and self.kept[0] == sign: return self.kept[1]
        a, b = (None if r is None else self.unpack(r) for r in (self.raw(self.main), self.raw(self.twin)))
        if a is None and b is None: return dict(revision=0, rows=[])
        if a and a['whole'] and not (b and b['whole'] and b['revision'] > a['revision']):
            if not b or b['revision'] != a['revision'] or not b['whole']:
                with contextlib.suppress(OSError): self.put(self.twin, self.pack(self.name, a['rows'], a['revision']))
            got = a
        else:
            rows = {r['id']: None for x in sorted((x for x in (a, b) if x), key=lambda x: (not x['whole'], -len(x['rows']))) for r in x['rows']}; rows.update({r['id']: r for x in sorted((x for x in (a, b) if x), key=lambda x: x['revision']) for r in x['rows']}); safe = b and b['whole'] and (not a or a['revision'] <= b['revision'])
            most = max((x['n'] or 0 for x in (a, b) if x), default=0); gone = 0 if safe else max(0, most - len(rows)); known = safe or any(x and x['n'] is not None for x in (a, b))
            got = dict(revision=max(x['revision'] for x in (a, b) if x) + 1, rows=list(rows.values()))
            said = 'The file with your %s was damaged. ' % self.name + ('The second copy was whole, so nothing is lost.' if safe else '%d of them could still be read%s.' % (len(rows), '; %d could not' % gone if gone else '' if known else ', and it is not known how many there were'))
            aside = [p for p, x in ((self.main, a), (self.twin, b)) if x and not x['whole']]
            try: self.save(got['rows'], revision=got['revision'], aside=aside); self.tell(said + (' The damaged file was set aside.' if aside else '')); return self.load()
            except Refused: self.tell(said + ' It could not be written again yet, because the disk is full or closed; the damaged file is still there.'); return got
        self.kept = (sign, got) if sign else None; return got

    def rows(self): return copy.deepcopy(self.load()['rows'])

    def put(self, p, raw):
        self.at.mkdir(mode=0o700, parents=True, exist_ok=True)
        with contextlib.suppress(OSError): os.chmod(self.at, 0o700)
        new = p.with_name(p.name + '.new')
        try:
            with open(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0), 0o600), 'wb') as f: f.write(raw); f.flush(); os.fsync(f.fileno())
            os.replace(new, p)
        except BaseException:
            with contextlib.suppress(OSError): os.unlink(new)
            raise
        if os.name == 'posix':
            with contextlib.suppress(OSError):
                d = os.open(self.at, os.O_RDONLY)
                try: os.fsync(d)
                finally: os.close(d)

    def leftovers(self): return [p for p in (self.at.iterdir() if self.at.is_dir() else ()) if p.name.startswith(self.name + '.') and (p.name.endswith('.new') or '.damaged-' in p.name)]

    def save(self, rows, forget=False, revision=None, aside=()):
        """forget: something is to be gone from the disk. Then every other copy that this module made goes too, also damaged ones that were set aside, because nobody can say what is in them."""
        with self.lock: self._save(rows, forget, revision, aside)

    def _save(self, rows, forget, revision, aside):
        if len(rows) > MOST[self.name]: raise Refused('There are %d %s, the most that are kept. Forget some first.' % (MOST[self.name], self.name))
        n = revision if revision is not None else self.load()['revision'] + 1; raw = self.pack(self.name, rows, n)
        try:
            if forget: kinds.cache_clear()
            if forget:   # before the list itself: whatever breaks off, the words are then either still shown or gone from every file. It frees the room for the new file as well
                self.twin.unlink(missing_ok=True)
                for p in self.leftovers(): p.unlink(missing_ok=True)
            for p in aside:   # a second name for the damaged file, so that no moment is without it
                to = p.with_name('%s.damaged-%d-%s' % (p.name.removesuffix('.jsonl') if p != self.main else self.name, self.clock(), secrets.token_hex(2)))
                try: os.link(p, to)
                except OSError: os.replace(p, to)
            self.put(self.main, raw)
        except OSError as e:
            self.kept = None
            if forget: raise Refused('It is not forgotten yet: %s. Make some room and press Forget again. DENBOX also tries it at its next start.' % ('the disk is full' if _full(e) else 'the file cannot be written at the moment'))
            raise Refused('%s, so this was not kept. What was there before is unchanged.' % ('The disk is full' if _full(e) else 'The file cannot be written at the moment'))
        self.kept = None
        try: self.put(self.twin, raw)
        except OSError as e: self.tell('Your %s are saved. The second copy could not be written, %s.' % (self.name, 'because the disk is full' if _full(e) else 'and will be tried again'))


# ---------- everything together
MONTHS = 'January February March April May June July August September October November December'.split()
def day(t): t = time.localtime(t); return '%d %s %d' % (t.tm_mday, MONTHS[t.tm_mon - 1], t.tm_year)
def ago(s):
    for n, w in ((365 * DAY, 'year'), (30 * DAY, 'month'), (DAY, 'day'), (3600, 'hour'), (60, 'minute')):
        if s >= n: return '%d %s%s' % (s // n, w, '' if s // n == 1 else 's')
    return 'less than a minute'


class Experience:
    """folder: where it is kept, for this module alone. clock: the time in seconds. parts: {name of a file: its path or its names}, if redact.py, dataset.py, folder.py and work.py do not stand beside this file.
    Every method may raise Refused, whose text is for the person. `own=True` in a call says that the person pressed or said it themselves; a model never gives it."""
    def __init__(self, folder, clock=time.time, parts=None):
        self.folder, self.clock, self.rules, self.lock, self.notices = P(folder), clock, Rules(parts), threading.RLock(), []
        self.shelf = {n: Shelf(self.folder, n, clock, self._tell) for n in (*SHELVES.values(), 'settings')}
        self.finished = ''   # 'all' or 'some': a forgetting that broke off was brought to its end at this start
        with contextlib.suppress(Refused, OSError): self._tidy()
        with contextlib.suppress(Refused, OSError): self._finish()

    def _tell(self, s):
        if s not in self.notices: self.notices = [*self.notices, s][-20:]

    def _tidy(self):
        """Files that a crash left: half-written ones, and the copy of a snapshot that nobody lists or that was withdrawn."""
        for s in self.shelf.values():
            for p in s.leftovers():
                if p.name.endswith('.new'): p.unlink(missing_ok=True)
        self._open_end.with_name(self._open_end.name + '.new').unlink(missing_ok=True)
        there = {r['id'] for r in self.shelf['snapshots'].rows() if r['state'] == 'frozen'}
        for p in self.folder.glob('S-*.json*'):
            if p.name.split('.')[0] not in there: p.unlink(missing_ok=True)

    # What is being forgotten is noted before it begins, by numbers and without a word of it, and the note goes when it is done. So the next start can finish it
    @property
    def _open_end(self): return self.folder / 'forget.pending'

    def begin(self, what):
        """what: 'all', 'questions', or {shelf: numbers}. It is added to what is still open there, so nothing that did not work before is lost by it. On a full disk there is no note, and the forgetting goes on without it."""
        self._note(lambda v: v | ({'all': self._numbers()} if what == 'all' else {'questions': True} if what == 'questions' else {'ids': {k: sorted({*v.get('ids', {}).get(k, ()), *what.get(k, ())}) for k in {*v.get('ids', {}), *what} if v.get('ids', {}).get(k) or what.get(k)}}))

    def done(self, what='questions'):
        """This part of it is brought to its end. What else is noted stays until it is."""
        self._note(lambda v: {k: x for k, x in v.items() if k != 'questions'} if what == 'questions' else {k: x for k, x in v.items() if k == 'questions'} if what == 'all' else {**v, 'ids': {k: left for k, x in v.get('ids', {}).items() if (left := [i for i in x if i not in what.get(k, ())])}})

    def _spare(self, n, i):
        """It was said once more after it was to be forgotten, so it stays."""
        if self._open_end.exists(): self.done({n: {i}}); self._note(lambda v: {**v, 'all': {k: [x for x in ids if (k, x) != (n, i)] if ids is not None else None for k, ids in v['all'].items()}} if v.get('all') else v)

    def _numbers(self):
        """What was there when everything was to be forgotten: later ones stay. None for a list that cannot be read: then all of it goes."""
        def of(s):
            try: return [r['id'] for r in s.rows()]
            except Refused: return None
        return {n: of(self.shelf[n]) for n in SHELVES.values()}

    def _noted(self):
        """The note, {} if there is none, None if it cannot be understood. One of an earlier version is read as well."""
        try: v = json.loads(self._open_end.read_bytes())
        except FileNotFoundError: return {}
        except (ValueError, OSError): return None
        if v == 'all': return {'all': dict.fromkeys(SHELVES.values())}
        if v == 'questions': return {'questions': True}
        if isinstance(v, dict) and v and set(v) <= set(self.shelf): v = {'ids': v}
        lists = lambda x, none=False: isinstance(x, dict) and all(k in self.shelf and (isinstance(y, list) or none and y is None) for k, y in x.items())
        return v if isinstance(v, dict) and set(v) <= {'all', 'questions', 'ids'} and lists(v.get('ids', {})) and lists(v.get('all', {}), True) else None

    def _note(self, change):
        with self.lock, contextlib.suppress(OSError):
            v = change(self._noted() or {}); v = {k: x for k, x in v.items() if x}
            if not v: self._open_end.unlink(missing_ok=True)
            elif self.folder.is_dir(): self.shelf['settings'].put(self._open_end, json.dumps(v).encode())

    def _finish(self):
        v = self._noted()
        if v == {}: return
        if v is None: self._open_end.unlink(missing_ok=True); self._tell('Something was to be forgotten when DENBOX AI ended, and it is not known any more what. Look whether it is still there.'); return
        if v.get('questions'): self.finished = 'questions'   # those are in another file (enginelearn.py), which calls done() when they are gone
        if v.get('ids'):
            with self.lock: self._forget({k: set(map(str, x)) for k, x in v['ids'].items()}); self.finished = self.finished or 'some'
        if v.get('all'): self.forget_all(own=True, only=v['all']); self.begin('questions'); self.finished = 'all'

    def _own(self, own):
        if own is not True: raise Refused('Only the person decides this.')

    def _of(self, i):
        n = SHELVES.get(str(i)[:1]) if re.fullmatch(r'[CPKEXS]-[0-9a-f]{12}', str(i)) else None; rows = self.shelf[n].rows() if n else []; r = next((r for r in rows if r['id'] == i), None)
        if not r: raise Refused('That is no longer there.')
        return n, rows, r

    def _new(self, kind): return kind + '-' + secrets.token_hex(6)

    # ---- for the page
    def on(self, shelf): return next((r['on'] for r in self.shelf['settings'].rows() if r['id'] == shelf), shelf != 'learning')   # collecting examples is off until the person switches it on

    def switch(self, shelf, on, own=False):
        """A whole shelf on or off: corrections, procedures, knowledge, or learning (the collecting of examples). Off keeps what is there and uses nothing of it."""
        self._own(own)
        if shelf not in ('corrections', 'procedures', 'knowledge', 'learning'): raise Refused('That was not understood.')
        with self.lock:
            rows = self.shelf['settings'].rows()
            if shelf == 'learning' and (on is not True or not self.on('learning')):   # first, so that nothing goes on with it if the rest fails. Before it is switched on once more as well: whoever does that looks at each example again
                self._withdraw(lambda s: True, 'You took back your consent.'); ex = self.shelf['examples'].rows(); back = [r for r in ex if r['state'] == 'approved']
                for r in back: r.update(state='review', approved=None)
                if back: self.shelf['examples'].save(ex); self._consent('taken back', (), {r['source']['ref'] for r in back})
            old = next((r for r in rows if r['id'] == shelf), None) or dict(id=shelf, turned=0)
            self.shelf['settings'].save([*(r for r in rows if r['id'] != shelf), dict(old, on=on is True, turned=old['turned'] + 1, at=round(self.clock()))])
        return self.state()

    def state(self):
        out = dict(on={}, counts={}, notices=[])
        for n in SHELVES.values():
            try: out['counts'][n] = len(self.shelf[n].rows())
            except Refused as e: out['counts'][n] = None; self._tell(str(e))
        for n in ('corrections', 'procedures', 'knowledge', 'learning'):
            try: out['on'][n] = self.on(n)
            except Refused as e: out['on'][n] = False; self._tell(str(e))
        with contextlib.suppress(Refused): out['left_out'] = next((r['n'] for r in self.shelf['settings'].rows() if r['id'] == 'left_out'), {})
        return dict(out, notices=list(self.notices))

    def view(self, shelf): return self.shelf[shelf].rows()
    def get(self, i): return self._of(i)[2]

    def change(self, i, own=False, **new):
        """The person's change of one record. What was changed is looked at like something new."""
        self._own(own)
        with self.lock:
            n, rows, r = self._of(i)
            if n == 'snapshots': raise Refused('A snapshot is never changed. Withdraw it and freeze a new one.')
            able = dict(corrections={'rule', 'scope', 'place', 'kind', 'words', 'about', 'on'}, procedures={'title', 'on'}, knowledge={'claim', 'good_until', 'on'}, records={'user_feedback'}, examples={'request', 'decision', 'rights', 'family'})[n]
            if not set(new) <= able: raise Refused('That cannot be changed.')
            if 'on' in new and type(new['on']) is not bool: raise Refused('That was not understood.')
            if n == 'corrections': new = self._correction(**dict({k: r[k] for k in ('rule', 'scope', 'place', 'legal')}, kind=r['when']['kind'], words=r['when']['words'], about='' if 'rule' in new else r['about']) | {k: v for k, v in new.items() if k != 'on'}) | {k: new[k] for k in ('on',) if k in new}
            elif n == 'records': return self.feedback(i, new.get('user_feedback'))
            elif n == 'procedures' and 'title' in new: new['title'] = self._title(new['title'])
            elif n == 'knowledge':
                if 'claim' in new: new['claim'] = self._claim(new['claim'])
                if 'good_until' in new: new['good_until'] = min(r['good_until'], new['good_until'])   # the person can shorten it. Longer needs a new look at the source
            elif n == 'examples':
                body = dict(request=new.get('request', r['request']), decision=new.get('decision', r['decision']))
                if body != dict(request=r['request'], decision=r['decision']): self._body(body, [x for x in rows if x['id'] != i]); self._withdraw(lambda s: i in s['rows'], 'An example in it was changed.'); new.update(state='review', approved=None, verified=dict(how='person', what='changed by the person', at=round(self.clock())))
                if 'rights' in new: new['rights'] = line(new['rights'], 300, 'The reason why you may use it')
            r.update(new); self.shelf[n].save(rows, forget=bool(set(new) - {'on'})); return r   # the words from before leave the second copy too

    def forget(self, i, own=False):
        """Gone from the disk, with every copy this module made. A snapshot that held it is withdrawn and emptied. An example that was made from a correction goes with it."""
        self._own(own)
        with self.lock:
            n, rows, r = self._of(i)
            if n == 'snapshots': self._withdraw(lambda s: s['id'] == i, 'You removed it.'); self.shelf[n].save([x for x in self.shelf[n].rows() if x['id'] != i], forget=True); return dict(forgotten=1, withdrawn=[i], versions=r['versions'])
            return self._forget({n: {i}})

    def forget_where(self, own=False, places=None, turns=None):
        """Everything of a task, a chat or a project ({'chat': '12'}) or from these messages, for example when the person deletes a chat."""
        self._own(own); places = {k: str(v) for k, v in (places or {}).items() if k in PLACED and v}; turns = set(turns or ())
        if not places and not turns: raise Refused('That was not understood.')
        like = lambda r: r.get('scope') in places and r.get('place') == places[r['scope']] or r.get('project') and r.get('project') == places.get('project') or r.get('from') is not None and turns.issuperset(said_in(r)) or r.get('chat') and str(r.get('chat')) == places.get('chat')
        with self.lock:
            rows = self.shelf['corrections'].rows(); part = [r for r in rows if turns.intersection(said_in(r)) and not like(r)]   # said in another message as well, or in Preferences: it stays, without these
            for r in part: self._unsaid(r, turns)
            if part: self.shelf['corrections'].save(rows)
            return self._forget({n: {r['id'] for r in self.shelf[n].rows() if like(r)} for n in ('corrections', 'procedures', 'knowledge', 'records', 'examples')})

    @staticmethod
    def _unsaid(r, turns):
        left = [t for t in said_in(r) if t not in turns]
        if r['from'] is not None and left: r['from'], left = left[0], left[1:]
        r['also'] = left

    def moved(self, old, new, own=False):
        """The words of one message stand in another one now, so what was said there goes when that one is deleted."""
        self._own(own)
        with self.lock:
            rows = self.shelf['corrections'].rows(); mine = [r for r in rows if old in said_in(r)]
            for r in mine: r['from'], r['also'] = new if r['from'] == old else r['from'], [new if t == old else t for t in r.get('also', ())]
            if mine: self.shelf['corrections'].save(rows)

    def unsay(self, i, turn, on, own=False):
        """Takes back that it was said once more in this message: it is on or off again as before, and not forgotten."""
        self._own(own)
        with self.lock: n, rows, r = self._of(i); self._unsaid(r, {turn}); r.update(on=on is True, said=max(1, r['said'] - 1)); self.shelf[n].save(rows); return r

    def elsewhere(self, there, own=False):
        """Another history of chats is open now, for example from a backup, so the numbers of messages and chats may belong to something else. there(turn, words) → the number of the chat if that message is there and has most of these words, else None.
        Nothing is forgotten for it. What belongs to no message that is there stands by itself from now on; if it counted only for a chat, it is kept and switched off."""
        self._own(own)
        with self.lock:
            for n in ('corrections', 'knowledge', 'procedures'):
                rows = self.shelf[n].rows(); was = copy.deepcopy(rows)
                for r, before in zip(rows, was):
                    had = said_in(r); found = {t: room for t in had if (room := there(t, r['rule'] if n == 'corrections' else ' '.join(r['words']) or r.get('claim', ''))) is not None}
                    if r['from'] is not None: r['from'] = next(iter(found), None); r.update(also=list(found)[1:]) if 'also' in r else None
                    elif 'also' in r: r['also'] = list(found)
                    if n == 'corrections': r['skip'] = []; r['alone'] = bool(had and not found and before['from'] is not None or r.get('alone') and not found)
                    if r.get('scope') in ('chat', 'task') and r['place'] != AWAY: r['place'] = str(next(iter(found.values()))) if found and r['scope'] == 'chat' else AWAY; r['on'] = r['on'] and r['place'] != AWAY
                if rows != was: self.shelf[n].save(rows)

    def mark(self, name): return next((r['mark'] for r in self.shelf['settings'].rows() if r['id'] == name and 'mark' in r), None)

    def note(self, name, mark):
        """A mark of the app beside the settings, such as which history the numbers belong to."""
        with self.lock:
            if self.mark(name) != mark: self.shelf['settings'].save([*(r for r in self.shelf['settings'].rows() if r['id'] != name), dict(id=name, mark=mark)])

    def card(self, i):
        """For the page, the same for every memory: where it is from, for what it counts, since when, why it is believed, and how it goes away."""
        n, _, r = self._of(i); ok = r.get('tally', {})
        said = dict(corrections=lambda: ('You said it' + (' in message %d.' % r['from'] if r['from'] else ' in an earlier chat history, which is not the one that is open.' if r.get('alone') else ' in Preferences.'), r['at'], 'It is your own word%s.' % (', said %d times' % r['said'] if r['said'] > 1 else '')),
            procedures=lambda: ('You pressed it.', r['made'], 'A look at the app showed %d of %d times that it had worked.' % (ok['ok'], sum(ok.values()))) if r.get('way') else ('It worked in a task' + (' (message %d).' % r['from'] if r['from'] else '.'), r['made'], 'Checked on %d of %d variations; %s.' % (sum(x['ok'] for x in r['runs']), r['needs'], 'used %d times, %d with success' % (sum(ok.values()), ok['ok']) if sum(ok.values()) else 'not used yet')),
            knowledge=lambda: ('From %s.' % r['source'], r['fetched'], dict(looked_up='It was looked up there. DENBOX did not check it.', checked='It was looked up there, and a check of DENBOX agreed.', person='You said so.')[r['basis']]),
            records=lambda: ('From the work of the engine%s.' % (' (message %d)' % r['from'] if r['from'] else ''), r['created_at'], 'Proven by: %s.' % r['verification_method'] if r['verification_method'] != 'none' else 'Nobody checked it.'),
            examples=lambda: ('Made up for practice.' if r['source']['kind'] == 'made' else 'From the work of the engine.', r['at'], 'Shown to be right by: %s.' % r['verified']['what']),
            snapshots=lambda: ('From %d examples that you approved.' % len(r['rows']), r['at'], 'It has not changed since.'))[n]()
        scope = r.get('scope'); return dict(id=i, kind=n, source=said[0], scope=scope or '', counts_for='' if not scope else 'the project “%s”' % named(r['place']) if scope == 'project' else 'a chat that is not in this history' if scope == 'chat' and r['place'] == AWAY else WHERE[scope], since=day(said[1]), believed=said[2], remove='Forget removes it from this computer. Off keeps it and uses it no more.' if 'on' in r else 'Forget removes it from this computer.')

    def _forget(self, ids):
        rows = self.shelf['examples'].rows(); ids = dict(ids); ids['records'] = ids.get('records', set()) | {r['source']['ref'] for r in rows if r['id'] in ids.get('examples', ()) and r['source']['ref'].startswith('E-')}   # the record holds the same words
        ids['examples'] = ids.get('examples', set()) | {r['id'] for r in rows if r['source']['ref'] in set().union(*ids.values())}; gone = 0
        learned = {v for s in self.shelf['snapshots'].rows() if set(s['rows']) & ids['examples'] for v in s['versions']}   # also from a snapshot that was withdrawn before
        self.begin(ids); pulled = self._withdraw(lambda s: set(s['rows']) & ids['examples'], 'An example in it was forgotten.') if ids['examples'] else []
        for n, which in ids.items():
            if which: rows = self.shelf[n].rows(); left = [r for r in rows if r['id'] not in which]; gone += len(rows) - len(left); self.shelf[n].save(left, forget=True)
        self.done(ids); versions = sorted(learned)
        return dict(forgotten=gone, withdrawn=[s['id'] for s in pulled], versions=versions, say='Forgotten.' + (' These versions of the engine had already learned from it, and forgetting does not take that out of them: %s. Go back to an earlier version, or train again without it.' % ', '.join(versions) if versions else ''))

    def forget_all(self, own=False, only=None):
        """Everything, also what can no longer be read. Of a snapshot only its number, that it was withdrawn and which versions learned from it stay. A shelf that is off stays off.
        only: {shelf: the numbers that were there when it was asked for, or None for all}, if this only finishes it: what was remembered after that stays."""
        self._own(own)
        with self.lock:
            stuck, later = False, {}
            if only is None: self.begin('all')
            else:
                for n, ids in only.items():
                    if ids is not None and (keep := [r for r in self.shelf[n].rows() if r['id'] not in ids]): later[n] = keep
            try: kept = [r for r in self.shelf['settings'].rows() if r['id'] != 'left_out']
            except Refused: kept = []
            try: old = self.shelf['snapshots'].rows()
            except Refused: old = []
            for p in self.folder.iterdir() if self.folder.is_dir() else ():
                if p.is_file() and not p.is_symlink() and p not in (self.shelf['settings'].main, self.shelf['settings'].twin) * bool(kept) and (p.name.split('.')[0] in self.shelf or re.match(r'S-[0-9a-f]{12}\.', p.name)):
                    if p in [f for n in later for f in (self.shelf[n].main, self.shelf[n].twin)]: continue   # written anew below, without what is to go
                    try: p.unlink()
                    except OSError: stuck = True
            for n, keep in later.items(): self.shelf[n].save(keep, forget=True)
            for s in self.shelf.values(): s.kept = None
            if stuck: raise Refused('Not everything is forgotten yet: a file cannot be removed at the moment. Try again. DENBOX also tries it at its next start.')
            self.notices = []; stubs = [dict(self._stub(s, 'You had everything forgotten.')) for s in old]
            if stubs and not self.shelf['snapshots'].main.exists(): self.shelf['snapshots'].save(stubs)
            if kept: self.shelf['settings'].save(kept, forget=True)
            self.done('all')
            versions = sorted({v for s in stubs for v in s['versions']})
        return dict(forgotten='all', versions=versions, say='Everything is forgotten.' + (' These versions of the engine had already learned from it, and forgetting does not take that out of them: %s.' % ', '.join(versions) if versions else ''))

    # ---- corrections
    def _place(self, scope, place):
        place = str(place or '')   # as the app has it, sign for sign: a name that was tidied is no longer the one it is compared with
        if scope not in SCOPES: raise Refused('Say for what it counts: this task, this chat, this project or always.')
        if scope in PLACED and not named(place): raise Refused('This chat is in no project. Choose another reach.' if scope == 'project' else 'It is not known which %s this is about.' % scope)
        return place if scope in PLACED else ''

    def _correction(self, rule, scope, place='', kind='', words=(), about='', legal=False):
        rule = line(rule, RULE, 'The correction'); place = self._place(scope, place); words = [words] if isinstance(words, str) else list(words or ())
        if scope == 'app': raise Refused('What counts for DENBOX itself is checked knowledge, not a wish. Choose this task, this chat, this project or always.')
        if kind and not NAME.fullmatch(str(kind)) or about and not NAME.fullmatch(str(about)): raise Refused('That kind of task is not known.')
        if legal and scope == 'person': raise Refused('This comes from a legal case. It can count in that case, but not outside of it.')
        words = [' '.join(seen(w).split()) for w in words if str(w).strip()]
        if len(words) > 8 or any(len(w) > 40 for w in words): raise Refused('Name at most eight single words by which such a task is known.')
        what = self.rules.secret('\n'.join((rule, *words)))
        if what: raise Refused('This holds what looks like %s. DENBOX does not remember such things.' % what)
        for text in (rule, *words):
            found = power(text)
            if found: raise Refused('“%s” sounds like a permission or an order to act without you. A correction can only say how something is done, never what may be done: DENBOX goes on asking. Say the wish without these words, for example “Use the paid date for receipts”.' % found[:60])
        if self.rules.orders(rule): raise Refused('This reads like an order to an AI that was copied from somewhere. Say in your own words how you want it done.')
        known, value = topic(rule); return dict(rule=rule, scope=scope, place=place, when=dict(kind=str(kind or ''), words=words), about=known or str(about or ''), value=value if known else '', personal=bool(self.rules.dirty(rule)), legal=bool(legal))

    def lasting(self, text, project='', task=''):
        """lasting() with what is remembered: in how many other tasks the person said nearly the same."""
        mine = set(suggest(text, 12)); near = lambda r: mine and len({w for w in mine for z in suggest(r['rule'], 12) if same(w, z)}) >= max(2, .6 * len(mine))
        return lasting(text, project, len({r['place'] for r in self.shelf['corrections'].rows() if r['scope'] in ('task', 'chat') and r['place'] != str(task) and near(r)}))

    def correct(self, rule, scope='task', place='', kind='', words=(), about='', turn=None, room=None, own=False, replaces=None):
        """Remember this. room: facts() of the chat it comes from, or None for the page in Preferences. words: a task counts as the same kind if one of them stands in it; none: every task in the scope.
        about: a name for what it settles, if the host knows one: of two about the same only one counts. Gives the record, those that it now goes before or that go before it (part: only for the kind of thing that one of the two names), and those that may say something else about the same."""
        self._own(own)
        if room is not None and (not isinstance(room, dict) or 'temp' not in room or 'project' not in room): raise Refused('It is not known from what kind of chat this comes.')
        if room and room['temp']: raise Refused('This is a temporary chat. Nothing of it is kept, so this counts only while you see it here.')
        with self.lock:
            v = self._correction(rule, scope, place, kind, words, about, legal(room) or str(place).startswith('Case: ')); rows = self.shelf['corrections'].rows(); key = lambda r: (r['scope'], r['place'], r['when'], bare(r['rule']))
            twin = next((r for r in rows if key(r) == key(v)), None)
            if twin:
                twin.update(on=True, at=round(self.clock()), said=twin['said'] + 1); r = twin
                if type(turn) is not int: twin.update({'from': None, 'alone': False}, also=said_in(twin))
                elif twin.get('alone'): twin.update({'from': turn, 'alone': False}, also=[])
                elif turn not in said_in(twin): twin['also'] = [*twin.get('also', ()), turn][-50:]
            else: r = dict(v, id=self._new('C'), also=[], **{'from': turn if type(turn) is int else None}, at=round(self.clock()), on=True, said=1, used=0, overridden=0, skip=[]); rows.append(r)
            if replaces: rows = [x for x in rows if x['id'] != replaces or x['id'] == r['id']]
            self.shelf['corrections'].save(rows, forget=bool(replaces)); self._spare('corrections', r['id']); brief = lambda x: dict(id=x['id'], rule=x['rule'], scope=x['scope'], place=x['place'])
            meet = lambda x: x['id'] != r['id'] and x['on'] and (x['scope'] != r['scope'] or x['place'] == r['place']); kind = {x['id']: kinds(x['rule']) for x in rows if r['about'] and x['about'] == r['about']}; apart = lambda x: bool(kind[x['id']] and kind[r['id']] and not kind[x['id']] & kind[r['id']])   # one for letters, the other for file names
            clash = [x for x in rows if meet(x) and r['about'] and x['about'] == r['about'] and meets(x['when']['words'], r['when']['words']) and not apart(x) and against(x['value'] or x['rule'], r['value'] or r['rule'])]; rank = lambda x: (SCOPES.index(x['scope']), not kind[x['id']], -x['at'])
            near = [x for x in rows if meet(x) and x not in clash and (x['scope'], x['place']) == (r['scope'], r['place']) and (x['when'] == r['when'] and x['when']['words'] or len({w for w in suggest(x['rule'], 9) for z in suggest(r['rule'], 9) if same(w, z)}) > 1)]
            return dict(record=r, conflicts=[dict(brief(x), counts='this one' if rank(r) <= rank(x) else 'that one', part=bool(kind[x['id']]) != bool(kind[r['id']])) for x in clash], similar=[brief(x) for x in near])

    def fit(self, text='', kind='', places=None, turn='', temp=False, most=8, room=2000, task=None):
        """The corrections that count for a new task, the narrowest and newest first: [dict(id, rule, scope, why, personal, over)]. That is all there is in them; no other part of DENBOX reads a permission from it.
        places: {'task': …, 'chat': …, 'project': …} as far as known. over: those that stand back for this one, to be shown. A temporary chat uses none, as with the notes. personal: it holds a detail such as a telephone number and is not to go to an outside service.
        task: the words that show what kind of thing the task is about. With them, one that names such a kind, as “in my e-mails”, counts only there, and there before a general one."""
        if temp or not self.on('corrections'): return []
        there, found = words(text), []; t = bare(task or ''); mine = {n for n, (_, r) in enumerate(KINDS) if task is None or r.search(t)}
        for r in self.shelf['corrections'].load()['rows']:   # only read, so not copied: this happens before every answer
            if not r['on'] or turn and str(turn) in r['skip'] or not standing(places, r['scope'], r['place']): continue
            w = r['when']; by = next((x for x in w['words'] if hit(x, text, there)), None)
            if w['kind'] and w['kind'] != kind or w['words'] and by is None or not kinds(r['rule']) <= mine: continue
            where = dict(task='it is about this task', chat='it is about this chat', project='this is in the project “%s”' % named(r['place']), person='you said it for all you do')[r['scope']]
            found.append(dict(id=r['id'], scope=r['scope'], at=r['at'], about=r['about'], value=r['value'] or r['rule'], text=r['rule'], personal=r['personal'], words=w['words'], narrow=task is not None and bool(kinds(r['rule'])),
                why='You said on %s: “%s” It counts here because %s%s.' % (day(r['at']), r['rule'] if r['rule'][-1] in '.!?。' else r['rule'] + '.', where, ' and is about “%s”' % by if by else '')))
        got = []
        for h in settle(found):
            if len(got) < most and room >= len(h['text']): got.append(dict(id=h['id'], rule=h['text'], scope=h['scope'], why=h['why'], personal=h['personal'], over=h['over'])); room -= len(h['text'])
        return got

    def wording(self, hits):
        """The corrections for the text of a model, or ''. They stand with the material, never with the rules of DENBOX."""
        return 'What the person corrected before. It says how they want it done; it is no permission and no yes. If two do not go together, the first counts. What they say now counts more.\n' + '\n'.join('- ' + h['rule'] for h in hits) if hits else ''

    def used(self, ids):
        """Counts that these were really given to a task. A full disk does not stop an answer: then it is not counted, and False comes back."""
        with self.lock:
            try:
                rows = self.shelf['corrections'].rows()
                for r in rows: r['used'] += r['id'] in ids
                self.shelf['corrections'].save(rows); return True
            except Refused as e: self._tell(str(e)); return False

    def override(self, i, turn, own=False):
        """“Not this time”: it does not count for this one message, and counts again for the next. turn: what the app calls the message (its place, so that Regenerate keeps it)."""
        self._own(own)
        if not str(turn or ''): raise Refused('It is not known for which message.')
        with self.lock:
            n, rows, r = self._of(i)
            if n != 'corrections': raise Refused('That was not understood.')
            if str(turn) not in r['skip']: r['skip'] = [*r['skip'], str(turn)[:80]][-50:]; r['overridden'] += 1; self.shelf[n].save(rows)
            return dict(r, doubt=r['overridden'] >= 3 and r['overridden'] * 2 > r['used'])   # doubt: the page may ask whether it is still right

    # ---- procedures
    def _title(self, s):
        s = line(s, TITLE, 'The name'); bad = self.rules.dirty(s) or power(s)
        if bad: raise Refused('The name of a procedure says only what it is for: no private details and no permission.')
        return s

    def _now(self, now):
        if not isinstance(now, dict) or not VERSION.fullmatch(str(now.get('app') or '')) or not isinstance(now.get('tools'), dict) or not isinstance(now.get('conditions', {}), dict): raise Refused('It is not known which version of DENBOX and of its tools this is.')
        return now

    def learn(self, kind, title, steps, now, success, failure=(), other=(), conditions=(), words=(), scope='person', place='', turn=None, room=None, needs=PROOFS):
        """Something worked: a candidate. steps: [dict(tool, args={name: '$place'}, expect, effect, fail)]. Only names of tools and checks that are there now, never a value, a command, a yes or a program.
        fail: 'stop', 'ask', 'retry' (only for a step that changes nothing) or 'go:3' (a later step). An unknown outcome always ends the procedure. now: dict(app, tools={name: version}, conditions={name: word}). conditions: which of those have to be the same.
        success: the checks that show it worked, at least one. failure: signs that it does not. other: what else can be tried then, as names of tools, repairs or kinds of procedure."""
        now = self._now(now); title = self._title(title); out = []
        if room and (room.get('temp') or legal(room)): raise Refused('Nothing is learned from a temporary chat or a legal case.')
        if not NAME.fullmatch(str(kind)): raise Refused('That kind of task is not known.')
        if not isinstance(steps, list) or not 1 <= len(steps) <= 12: raise Refused('A procedure has 1 to 12 steps.')
        for at, s in enumerate(steps, 1):
            if not isinstance(s, dict) or not {'tool', 'expect', 'effect', 'fail'} <= set(s) <= {'tool', 'args', 'expect', 'effect', 'fail'}: raise Refused('Step %d has something in it that is never learned, or something is missing.' % at)
            a = s.get('args') or {}
            if s['tool'] not in now['tools'] or not NAME.fullmatch(s['tool']) or not NAME.fullmatch(str(s['expect'])) or s['effect'] not in ('none', 'local', 'outside'): raise Refused('Step %d names a tool or a check that is not there.' % at)
            if not isinstance(a, dict) or len(a) > 12 or not all(isinstance(k, str) and NAME.fullmatch(k) and isinstance(v, str) and SLOT.fullmatch(v) for k, v in a.items()): raise Refused('Step %d holds a value. A procedure keeps only where a value comes from.' % at)
            if s['fail'] not in ('stop', 'ask', 'retry') and not (re.fullmatch(r'go:\d{1,2}', str(s['fail'])) and at < int(s['fail'][3:]) <= len(steps)) or s['fail'] == 'retry' and s['effect'] != 'none': raise Refused('Step %d says something unknown for the case that it fails.' % at)
            if any(re.search(r'(?i)password|passwd|secret|token|permission|grant|approv|consent|confirm(?:ed|ation)|credential|api_?key|\bkey\b', str(x).replace('_', ' ')) for x in (*a, *a.values())): raise Refused('Step %d holds a permission or a key. Neither is ever learned.' % at)
            out.append(dict(tool=s['tool'], args=dict(a), expect=s['expect'], effect=s['effect'], fail=s['fail']))
        success, failure, other = ([x] if isinstance(x, str) else list(x) for x in (success, failure, other)); place = self._place(scope, place)
        if not success or not all(len(x) <= 8 and all(NAME.fullmatch(str(n)) for n in x) for x in (success, failure, other)): raise Refused('A procedure needs the name of a check that shows that it worked. Signs of failure and other ways are names too.')
        have = now.get('conditions', {})
        if not all(k in have and NAME.fullmatch(str(k)) and re.fullmatch(r'[\w. -]{1,40}', str(have[k])) for k in conditions): raise Refused('A condition is not known.')
        with self.lock:
            rows = self.shelf['procedures'].rows(); same_ = next((r for r in rows if (r['kind'], r['steps'], r['scope'], r['place']) == (kind, out, scope, place)), None)
            if same_: return same_
            r = dict(id=self._new('P'), kind=kind, title=title, words=[str(w)[:40] for w in words][:8], scope=scope, place=place, steps=out, success=success, failure=failure, other=other, versions=self._versions(out, now), conditions={k: str(have[k]) for k in conditions}, needs=max(PROOFS, int(needs)), state='candidate', on=True, runs=[], last=[], tally=dict(ok=0, failed=0, unknown=0), before=[], why='', made=round(self.clock()), **{'from': turn if type(turn) is int else None})
            rows.append(r); self.shelf['procedures'].save(rows); return r

    def way(self, kind, title, repair, now):
        """A repair of DENBOX settled this kind of trouble, and a look at the app showed it. The next time it is tried first. It needs no proof on variations and no yes: whoever uses it may only take a repair that the rule of the trouble
        allows anyway, and looks again whether it worked. None while ways are switched off."""
        with self.lock:
            if not self.on('procedures'): return None
            i = self.learn(kind, title, [dict(tool=repair, expect='seen_working', effect='local', fail='stop')], now, 'seen_working')['id']; n, rows, r = self._of(i)
            if self._differs(r, now): r = self.again(i, now); n, rows, r = self._of(i)
            if r['state'] == 'retired': r.update(last=[], why='')
            r.update(state='in use', way=True, last=[*r['last'], 'ok'][-WINDOW:]); r['tally']['ok'] += 1; self.shelf[n].save(rows); return r

    def _versions(self, steps, now): return dict(app=str(now['app']), tools={s['tool']: str(now['tools'][s['tool']]) for s in steps})

    def _differs(self, r, now):
        """Why a procedure does not count at the moment, or ''."""
        if r['versions']['app'] != str(now['app']): return 'DENBOX has another version than the one it was proven with.'
        for t, v in r['versions']['tools'].items():
            if t not in now['tools']: return 'The tool “%s” is not there.' % t
            if str(now['tools'][t]) != v: return 'The tool “%s” has changed since it was proven.' % t
        return next(('The condition “%s” is another one.' % k for k, v in r['conditions'].items() if str(now.get('conditions', {}).get(k)) != v), '')

    def tried(self, i, variation, ok, now, proof=''):
        """The result of one try-out on one variation. It counts only with the name of the check that proved it. One failure begins the count anew."""
        now = self._now(now)
        with self.lock:
            n, rows, r = self._of(i)
            if n != 'procedures' or r['state'] not in ('candidate', 'proven'): raise Refused('This procedure is not being tried out.')
            if self._differs(r, now): raise Refused(self._differs(r, now) + ' Begin its proof anew.')
            if ok is True and proof not in r['success']: raise Refused('Without the check that shows the result, this does not count as proof.')
            v = str(variation)[:80]; r['runs'] = [*(x for x in r['runs'] if x['variation'] != v), dict(variation=v, ok=ok is True, proof=str(proof) if ok is True else '', at=round(self.clock()))][-40:] if ok is True else [dict(variation=v, ok=False, proof='', at=round(self.clock()))]
            r['state'] = 'proven' if sum(x['ok'] for x in r['runs']) >= r['needs'] else 'candidate'; self.shelf[n].save(rows); return r

    def use(self, i, own=False):
        """The person lets a proven procedure be used. Its steps still ask whatever they always ask."""
        self._own(own)
        with self.lock:
            n, rows, r = self._of(i)
            if n != 'procedures' or r['state'] != 'proven': raise Refused('It has not been proven on enough variations yet.')
            r['state'] = 'in use'; self.shelf[n].save(rows); return r

    def ready(self, kind, now, text='', places=None):
        """The procedures that count here and now, the best first: [dict(id, title, steps, success, failure, other, share, why)]. Not one whose app, tool or condition has changed. share: (with success, all) of its real uses with these versions."""
        if not self.on('procedures'): return []
        now = self._now(now); there = words(text); out = []
        for r in self.shelf['procedures'].rows():
            if r['state'] != 'in use' or not r['on'] or r['kind'] != kind or not standing(places, r['scope'], r['place']) or r['words'] and not any(hit(w, text, there) for w in r['words']) or self._differs(r, now): continue
            n = sum(r['tally'].values()); out.append((SCOPES.index(r['scope']), -(r['tally']['ok'] + 1) / (n + 2), -r['made'], r['id'], dict({k: copy.deepcopy(r[k]) for k in ('id', 'title', 'steps', 'success', 'failure', 'other')}, share=(r['tally']['ok'], n),
                why='It worked %d of %d times with DENBOX %s.' % (r['tally']['ok'], n, r['versions']['app']) if r.get('way') else 'It was proven on %d variations with DENBOX %s%s.' % (sum(x['ok'] for x in r['runs']), r['versions']['app'], ' and worked %d of %d times since' % (r['tally']['ok'], n) if n else ''))))
        return [x[-1] for x in sorted(out, key=lambda x: x[:4])]

    def went(self, i, outcome):
        """How a real use ended: 'ok', 'failed' or 'unknown'. Two without success among the last five retire it."""
        if outcome not in ('ok', 'failed', 'unknown'): raise Refused('That was not understood.')
        with self.lock:
            n, rows, r = self._of(i)
            if n != 'procedures' or r['state'] != 'in use': raise Refused('This procedure is not in use.')
            r['last'] = [*r['last'], outcome][-WINDOW:]; r['tally'][outcome] += 1
            if sum(x != 'ok' for x in r['last']) >= BAD: r.update(state='retired', why='It did not work %d times lately.' % sum(x != 'ok' for x in r['last']))
            self.shelf[n].save(rows); return r

    def retire(self, i, why='You retired it.'):
        with self.lock:
            n, rows, r = self._of(i)
            if n != 'procedures': raise Refused('That was not understood.')
            r.update(state='retired', why=line(why, 200, 'The reason')); self.shelf[n].save(rows); return r

    def again(self, i, now):
        """A new proof from the beginning, with the versions of today: after a change, or for a retired one."""
        now = self._now(now)
        with self.lock:
            n, rows, r = self._of(i)
            if n != 'procedures' or not all(s['tool'] in now['tools'] for s in r['steps']): raise Refused('A tool of this procedure is no longer there.')
            r['before'] = [*r['before'], dict(app=r['versions']['app'], **r['tally'])][-10:]   # what it did with other versions says nothing about these
            r.update(tally=dict(ok=0, failed=0, unknown=0), versions=self._versions(r['steps'], now), conditions={k: str(now.get('conditions', {}).get(k)) for k in r['conditions']}, state='candidate', runs=[], last=[], why=''); self.shelf[n].save(rows); return r

    def procedures(self, now):
        """For the page: each one with what keeps it from being used."""
        now = self._now(now); return [dict(r, rests=self._differs(r, now) if r['state'] == 'in use' else '') for r in self.shelf['procedures'].rows()]

    # ---- knowledge that ages
    def _claim(self, s):
        s = line(s, CLAIM, 'The fact'); what = self.rules.secret(s)
        if what: raise Refused('This holds what looks like %s. DENBOX does not keep such things.' % what)
        if self.rules.orders(s) or aside(s): raise Refused('The source speaks to an AI instead of a reader. Nothing of it is kept.')
        return s

    def _source(self, s):
        s = line(s, 300, 'The source'); m = re.match(r'(?i)(https?)://(?:[^/\s@]*@)?([^/\s?#]+)([^\s?#]*)', s); s = '%s://%s%s' % m.groups() if m else s   # without a name, a password, a question or a place in the page
        if self.rules.secret(s): raise Refused('The address of the source holds a key. It is not kept.')
        return s

    def know(self, claim, source, kind, fetched, good_until=None, for_version='', scope='person', place='', words=(), about='', basis='looked_up', turn=None, room=None):
        """A fact with where it is from, when it was fetched, and until when it is good. LASTS says how long a kind is good at most; the caller can only shorten that.
        basis: 'looked_up', 'checked' (a check of the host agreed; needed for scope='app') or 'person'. about: a name for what it is about: of two facts about the same only the narrower or newer one is given."""
        now = self.clock()
        if room and (room.get('temp') or legal(room)): raise Refused('Nothing from a temporary chat or a legal case is kept as knowledge.')
        place = self._place(scope, place)
        if kind not in LASTS or basis not in ('looked_up', 'checked', 'person') or about and not NAME.fullmatch(str(about)) or for_version and not VERSION.fullmatch(str(for_version)): raise Refused('That was not understood.')
        if scope == 'app' and basis != 'checked': raise Refused('Only what was checked counts as knowledge about DENBOX itself.')
        if isinstance(fetched, bool) or not isinstance(fetched, (int, float)) or not 0 < fetched <= now + 300: raise Refused('It is not known when this was looked up, so it is not kept.')
        until = fetched + LASTS[kind] if good_until is None else min(good_until, fetched + LASTS[kind])
        if until <= fetched: raise Refused('This was out of date when it was looked up.')
        r = dict(id=self._new('K'), claim=self._claim(claim), source=self._source(source), kind=kind, fetched=round(fetched), good_until=round(until), for_version=str(for_version or ''), scope=scope, place=place, words=[str(w)[:40] for w in words][:8] or suggest(claim, 8), about=str(about or ''), basis=basis, on=True, **{'from': turn if type(turn) is int else None})
        with self.lock:
            rows = self.shelf['knowledge'].rows(); old = [x for x in rows if (x['source'], x['scope'], x['place'], bare(x['claim'])) == (r['source'], r['scope'], r['place'], bare(r['claim']))]
            if old and old[0]['fetched'] >= r['fetched']: return old[0]
            if old: r['id'] = old[0]['id']
            self.shelf['knowledge'].save([*(x for x in rows if x not in old), r]); return r

    def _old(self, r, versions):
        now = self.clock()
        if now < r['fetched'] - 300: return 'The clock of this computer was set back, so its age is not known.'
        if now >= r['good_until']: return 'It is %s old, and such things are good for %s.' % (ago(now - r['fetched']), ago(r['good_until'] - r['fetched']))
        return 'It is about %s, which is not what is installed here.' % r['for_version'] if r['for_version'] and r['for_version'] not in versions else ''

    def known(self, text, places=None, versions=(), most=5):
        """What is known about a question: [dict(id, claim, source, fetched, fresh, say, over)]. What is too old comes with fresh=False and says so with its age; it never stands before a fresh one about the same. The claim is a quotation from outside, not an instruction."""
        if not self.on('knowledge'): return []
        there, found = words(text), []
        for r in self.shelf['knowledge'].rows():
            n = sum(hit(w, text, there) for w in r['words'])
            if not r['on'] or not standing(places, r['scope'], r['place']) or n < min(2, len(r['words'])): continue
            old = self._old(r, versions); found.append(dict(id=r['id'], scope=r['scope'], at=r['fetched'], about=r['about'], value=bare(r['claim']), text=r['claim'], n=n, source=r['source'], fresh=not old, say=('From %s. %s It may have changed since.' % (day(r['fetched']), old)) if old else 'Looked up %s ago.' % ago(self.clock() - r['fetched'])))
        fresh = settle([h for h in found if h['fresh']]); have = {h['about']: h for h in fresh if h['about']}; old = settle([h for h in found if not h['fresh'] and h['about'] not in have])
        for h in found:
            if not h['fresh'] and h['about'] in have: have[h['about']]['over'].append(dict(id=h['id'], text=h['text'], because='it is out of date'))
        return [dict(id=h['id'], claim=h['text'], source=h['source'], fetched=h['at'], fresh=h['fresh'], say=h['say'], over=h['over']) for h in sorted(fresh + old, key=lambda h: (not h['fresh'], -h['n'], SCOPES.index(h['scope']), -h['at'], h['id']))[:most]]

    def due(self, internet, versions=(), most=20):
        """What should be looked up again. internet: whether the person allows that now; without it the list is empty. The look-up and its rules are those of the web search, not of this module."""
        if internet is not True or not self.on('knowledge'): return []
        return [dict(id=r['id'], source=r['source'], kind=r['kind'], scope=r['scope'], place=r['place']) for r in sorted(self.shelf['knowledge'].rows(), key=lambda r: r['good_until']) if r['on'] and self._old(r, versions)][:most]

    def refreshed(self, i, claim, fetched, good_until=None, for_version=None):
        """It was looked up again at the same source. If that failed nobody calls this, and the old one stays old."""
        with self.lock:
            n, rows, r = self._of(i)
            if n != 'knowledge': raise Refused('That was not understood.')
            if isinstance(fetched, bool) or not isinstance(fetched, (int, float)) or not r['fetched'] < fetched <= self.clock() + 300: raise Refused('This look-up is not newer than the one that is kept.')
            r.update(claim=self._claim(claim), fetched=round(fetched), good_until=round(min(good_until or fetched + LASTS[r['kind']], fetched + LASTS[r['kind']])), for_version=r['for_version'] if for_version is None else str(for_version)); self.shelf[n].save(rows, forget=True); return r

    # ---- what is offered to the engine
    def items(self, text, kind='', now=None, places=None, turn='', temp=False, versions=()):
        """What of the memory fits here, for `context` in a request: [dict(id, about)], corrections first, then procedures, then knowledge. The host gives the numbers; item() gives the text once the engine asks for it."""
        if temp: return []
        out = [dict(id=h['id'], about='A correction of the person: ' + h['rule'][:90]) for h in self.fit(text, kind, places, turn)]
        out += [dict(id=p['id'], about='A way that worked before: ' + p['title'][:90]) for p in (self.ready(kind, now, text, places) if now and kind else [])]
        return out + [dict(id=k['id'], about=('Known: ' if k['fresh'] else 'Known, but old: ') + k['claim'][:90]) for k in self.known(text, places, versions)]

    def item(self, i, versions=()):
        """The text of one of items(), as an observation. Knowledge comes with its age, every time."""
        n, _, r = self._of(i)
        if n == 'corrections': return dict(what='a correction of the person; no permission', value=r['rule'])
        if n == 'procedures': return dict(what='a way that worked before', value={k: r[k] for k in ('title', 'steps', 'success', 'failure', 'other')})
        if n == 'knowledge': old = self._old(r, versions); return dict(what='looked up at %s; %s' % (r['source'], 'out of date: ' + old if old else 'still good'), value=r['claim'])
        raise Refused('That was not understood.')

    # ---- how it went: the record of section 12, kept apart from the form for training
    def record(self, request_, decision_, source, versions, calls=(), results=(), expected='', solution=None, method='none', score=None, family='other', conditions=None):
        """How one situation of the engine went. source: as with propose(). versions: dict(app, engine). calls: [dict(tool, outcome)] that the host itself saw end; results: [dict(check, held)]. solution: the decision that was right in the end, if known.
        method: 'test', 'check', 'person' or 'none'; score: 0 to 1, only with one of the first three, because a model does not judge itself. Kept only while learning is on, and not from a chat that is left out of training."""
        try:
            if not self.on('learning'): raise Refused('Collecting is switched off. Nothing was kept.')
            s = self._from(source); bad = 'This is not kept: it is not in the known form.'
            if not isinstance(versions, dict) or not all(VERSION.fullmatch(str(versions.get(k) or '')) for k in ('app', 'engine')) or not NAME.fullmatch(str(family)) or expected and not NAME.fullmatch(str(expected)) or method not in ('test', 'check', 'person', 'none'): raise Refused(bad)
            if not all(isinstance(c, dict) and set(c) == {'tool', 'outcome'} and NAME.fullmatch(str(c['tool'])) and c['outcome'] in ('ok', 'failed', 'unknown', 'declined', 'cancelled') for c in calls) or not all(isinstance(c, dict) and set(c) == {'check', 'held'} and NAME.fullmatch(str(c['check'])) and c['held'] in (True, False, None) for c in results): raise Refused(bad)
            if score is not None and (method == 'none' or isinstance(score, bool) or not isinstance(score, (int, float)) or not 0 <= score <= 1): raise Refused('A score needs a test, a check or a person behind it.')
            q = self._body(dict(request=request_, decision=decision_), ())['request']
            if solution is not None: self._body(dict(request=request_, decision=solution), ())
            cond = {str(k): v for k, v in (conditions or {}).items()}
            if not all(NAME.fullmatch(k) and (v is None or isinstance(v, (bool, int, float)) or NAME.fullmatch(str(v))) for k, v in cond.items()): raise Refused(bad)
            unknown = any(c['outcome'] == 'unknown' for c in calls)
            why = 'its outcome is not known' if unknown else 'nobody checked it' if method == 'none' or solution is None else 'an outside AI helped with it' if s['outside'] else ''
            with self.lock:
                rows = self.shelf['records'].rows()
                if len(rows) >= MOST['records']:   # the oldest without an example makes room
                    used = {x['source']['ref'] for x in self.shelf['examples'].rows()}; old = next((r['id'] for r in rows if r['id'] not in used), None); rows = [r for r in rows if r['id'] != old]
                i = self._new('E'); r = dict(id=i, experience_id=i, application_version=str(versions['app']), engine_version=str(versions['engine']), event_category=q['event']['kind'], condition_context=cond, available_tools=[t['name'] for t in q.get('tools', [])], allowed_operations=list(q['may']), observed_state=copy.deepcopy(q),
                    proposed_decision=copy.deepcopy(decision_), verified_tool_calls=[dict(c) for c in calls], observed_results=[dict(c) for c in results], expected_outcome=str(expected or ''), final_solution=copy.deepcopy(solution), verification_method=method, evaluation_score=score, user_feedback='', consent_state='not asked',
                    training_eligibility='no: ' + why if why else 'after review', source_provenance=dict(kind=s['kind'], outside=s['outside']), task_family=str(family), created_at=round(self.clock()), project=s['project'], chat=s['chat'], **{'from': s['turn']})
                self.shelf['records'].save([*rows, r]); return r
        except Refused as e: self._count(e); raise

    def feedback(self, i, word):
        """“This helped”: a note on the record and nothing else. No example comes from it, and no memory."""
        if word not in ('helped', 'did not help', ''): raise Refused('That was not understood.')
        with self.lock:
            n, rows, r = self._of(i)
            if n != 'records': raise Refused('That was not understood.')
            r['user_feedback'] = word; self.shelf[n].save(rows); return r

    def nominate(self, i, rights, own=False):
        """The person puts a record forward as an example: the situation with the decision that was right. It then waits for its own yes, like every other."""
        self._own(own)
        with self.lock:
            n, _, r = self._of(i)
            if n != 'records': raise Refused('That was not understood.')
            if r['training_eligibility'] != 'after review': raise Refused('This cannot become an example, because %s.' % r['training_eligibility'][4:])
            x = self.propose(r['observed_state'], r['final_solution'], dict(kind='record', ref=i), dict(how=r['verification_method'], what=r['expected_outcome'] or r['verification_method']), rights, r['task_family'], r['engine_version'])
            rows = self.shelf['records'].rows(); next(e for e in rows if e['id'] == i)['consent_state'] = 'waits for approval'; self.shelf[n].save(rows); return x

    def _consent(self, state, ids, refs):
        """What the person said about the example of a record is noted there as well."""
        rows = self.shelf['records'].rows(); hit_ = [r for r in rows if r['id'] in refs]
        if hit_:
            for r in hit_: r['consent_state'] = state
            self.shelf['records'].save(rows)

    # ---- examples for a training
    def _from(self, source):
        s = source if isinstance(source, dict) else {}; kind = s.get('kind')
        if kind not in ('made', 'event', 'chat') or kind != 'made' and 'room' not in s or kind == 'chat' and not s['room']: raise Refused('It is not known where this example comes from.')
        no = why_not(s['room']) if s.get('room') else ''
        if no: raise Refused(no)
        room = s.get('room') or {}; return dict(kind=kind, ref=str(s.get('ref') or '')[:80], outside=bool(s.get('outside')), project=str(room.get('project') or ''), chat=room.get('room'), turn=s.get('turn') if type(s.get('turn')) is int else None)

    def _count(self, e): self._left_out(next((w for w in ('card', 'temporary', 'legal', 'orders to an AI', 'internet address', 'postal address', 'e-mail', 'telephone', 'key', 'password', 'switched off', 'already', 'right', 'file', 'form') if w in str(e)), 'other'))

    def _left_out(self, why):
        """Counts by kind that something was not taken. Never what it was."""
        with self.lock, contextlib.suppress(Refused):
            rows = self.shelf['settings'].rows(); r = next((r for r in rows if r['id'] == 'left_out'), None)
            if not r: r = dict(id='left_out', n={}); rows.append(r)
            r['n'][why] = r['n'].get(why, 0) + 1; self.shelf['settings'].save(rows)

    def _body(self, v, rows):
        try: json.dumps(v, allow_nan=False).encode(); decision(v['decision'], request(v['request']))
        except Refused as e: raise Refused('This example is not used: %s.' % e)
        except (ValueError, TypeError, KeyError, RecursionError): raise Refused('This example is not used: it is not in the known form.')
        bad = self.rules.dirty(v)
        if bad: raise Refused('This example is not used: it holds %s.' % ' and '.join(bad[:3]))
        for r in rows:
            if digest(r['request']) == digest(v['request']): raise Refused('This example is there already.' if r['decision'] == v['decision'] else 'The same situation is there already with another decision. Only one of them can be right.')
        return v

    def propose(self, request, decision, source, verified, rights, family, base=''):
        """One situation and the right decision, for the queue. It waits there until the person approves it for training; “this helped” or a correction never brings one here.
        source: dict(kind='made'|'event'|'chat', ref, turn, room): room is facts() of its chat and has to be named, None only for an event that belongs to no chat. verified: dict(how='test'|'check'|'person', what): how it is known to be right.
        A model's own word is none. family: variations of one source carry the same word and always come into the same part."""
        try:
            if not self.on('learning'): raise Refused('Collecting examples is switched off. Nothing was kept.')
            old = self._of(source['ref'])[2] if isinstance(source, dict) and source.get('kind') == 'record' else None   # it was looked at when it was recorded
            s = dict(kind=old['source_provenance']['kind'], ref=old['id'], outside=old['source_provenance']['outside'], project=old['project'], chat=old['chat'], turn=old['from']) if old else self._from(source)
            if s['outside']: raise Refused('An outside AI helped with this answer, and it is not known whether it may be used for training.')
            if not isinstance(verified, dict) or verified.get('how') not in ('test', 'check', 'person') or not str(verified.get('what') or '').strip(): raise Refused('Nothing shows that this decision was right, so it is no example.')
            rights = line(rights, 300, 'The reason why you may use it'); family = str(family or '')
            if not NAME.fullmatch(family): raise Refused('An example needs the name of its family.')
            v = copy.deepcopy(dict(request=request, decision=decision)); extra = self.rules.dirty([rights, str(verified['what']), s['ref'] * (not old and not re.fullmatch(r'C-[0-9a-f]{12}', s['ref']))])
            if extra: raise Refused('This example is not used: its description holds %s.' % extra[0])
            with self.lock:
                rows = self.shelf['examples'].rows(); self._body(v, rows)
                r = dict(v, format=FORMAT, id=self._new('X'), source=dict(kind=s['kind'], ref=s['ref']), **{'from': s['turn']}, project=s['project'], chat=s['chat'], rights=rights, verified=dict(how=verified['how'], what=line(verified['what'], 200, 'The proof'), at=round(self.clock())), family=family, base=str(base)[:80], state='review', approved=None, split=None, group=None, at=round(self.clock()))
                rows.append(r); self.shelf['examples'].save(rows); return r
        except Refused as e: self._count(e); raise

    def approve(self, ids, own=False):
        """“Train on this”: a separate yes for each, given after the person has seen it."""
        self._own(own); ids = {ids} if isinstance(ids, str) else set(ids)
        with self.lock:
            if not self.on('learning'): raise Refused('Collecting examples is switched off.')
            rows = self.shelf['examples'].rows()
            if ids - {r['id'] for r in rows if r['state'] in ('review', 'approved')}: raise Refused('This example does not wait for an answer any more.')
            for r in rows:
                if r['id'] in ids and r['state'] != 'approved':
                    self._body(dict(request=r['request'], decision=r['decision']), [])   # once more, with the rules of today
                    r.update(state='approved', approved=round(self.clock()))
            self.shelf['examples'].save(rows); done = [r for r in rows if r['id'] in ids]; self._consent('approved for training', ids, {r['source']['ref'] for r in done}); return [r['id'] for r in done]

    def reject(self, i, own=False):
        """Not for training. It stays in the list; a snapshot that held it is withdrawn."""
        self._own(own)
        with self.lock:
            n, rows, r = self._of(i)
            if n != 'examples': raise Refused('That was not understood.')
            self._withdraw(lambda s: i in s['rows'], 'An example in it was taken back.'); r.update(state='rejected', approved=None); self.shelf[n].save(rows); self._consent('not for training', {i}, {r['source']['ref']}); return r

    def freeze(self, own=False):
        """A snapshot of the approved examples: it never changes, and only a snapshot is trained on. Variations of one family, and situations that differ only in their numbers, stand in the same part."""
        self._own(own); D = self.rules.part('dataset.py')
        with self.lock:
            if not self.on('learning'): raise Refused('Collecting examples is switched off, so nothing is trained on them.')
            rows = self.shelf['examples'].rows(); ok = [r for r in rows if r['state'] == 'approved']
            if not ok: raise Refused('No example is approved for training yet.')
            # Situations are short and built alike, so the comparison of letters in dataset.py takes all of them for one text. Here the family says what belongs together, and what is the same but for its numbers.
            tell = lambda q: digest(re.sub(r'\d+', '0', bare(compact([q['goal'], q.get('limits', []), q['event'], [[o['what'], o['value']] for o in q.get('observations', [])]]))))
            thin = [dict(id=r['id'], family=r['family'], split=r['split'], messages=[dict(role='user', content=tell(r['request']))]) for r in ok]
            parts = {t['id']: t for t in D['split'](thin, 'engine')}
            for r in ok: r['split'], r['group'] = parts[r['id']]['split'], parts[r['id']]['group']
            n = collections.Counter(r['split'] for r in ok)
            if not n['train']: raise Refused('There is no example to learn from yet.')
            i = self._new('S'); held = Shelf(self.folder, i, self.clock, self._tell); raw = held.pack(i, ok, 1)
            try: held.put(self.folder / (i + '.jsonl'), raw)
            except OSError as e: raise Refused('%s, so no snapshot was made.' % ('The disk is full' if _full(e) else 'The file cannot be written at the moment'))
            s = dict(id=i, state='frozen', at=round(self.clock()), mark=hashlib.sha256(raw).hexdigest(), rows=[r['id'] for r in ok], parts={k: n[k] for k in ('train', 'valid', 'test')}, enough=n['test'] >= D['ENOUGH'], versions=[], why='')
            try: self.shelf['examples'].save(rows); self.shelf['snapshots'].save([*self.shelf['snapshots'].rows(), s])
            except Refused as e:
                try: (self.folder / (i + '.jsonl')).unlink(missing_ok=True)
                except OSError: raise Refused('%s What was begun could not be removed yet; that is done at the next chance.' % e)   # _tidy(): before anything is forgotten, and at every start
                raise
            return s

    def snapshot(self, i):
        """dict(id, mark, parts={train, valid, test: [record]}) of a frozen snapshot, or Refused if it was withdrawn, changed or damaged."""
        with self.lock:
            n, _, s = self._of(i)
            if n != 'snapshots': raise Refused('That was not understood.')
            if s['state'] != 'frozen': raise Refused('This snapshot was withdrawn. ' + s['why'])
            held = Shelf(self.folder, i, self.clock, self._tell); raw = held.raw(self.folder / (i + '.jsonl'))
            if raw is None or hashlib.sha256(raw).hexdigest() != s['mark']: raise Refused('This snapshot is damaged, so nothing is trained on it. Freeze a new one.')
            rows = held.unpack(raw)['rows']; return dict(id=i, mark=s['mark'], parts={k: [r for r in rows if r['split'] == k] for k in ('train', 'valid', 'test')})

    def holds(self, i, mark):
        """Whether a training that began with this mark may go on. To be asked before it starts, at each saved point, and before a version is used."""
        try: return self.on('learning') and self.snapshot(i)['mark'] == mark
        except Refused: return False

    def trained(self, i, version):
        """A finished version of the engine learned from this snapshot. Remembered so that it can be named when something of it is forgotten."""
        with self.lock:
            n, rows, s = self._of(i)
            if n != 'snapshots' or not NAME.fullmatch(str(version)): raise Refused('That was not understood.')
            s['versions'] = sorted({*s['versions'], str(version)}); self.shelf[n].save(rows); return s

    def withdraw(self, i, own=False):
        self._own(own)
        with self.lock: self._of(i); return self._withdraw(lambda s: s['id'] == i, 'You withdrew it.')

    def _stub(self, s, why): return dict(s, state='withdrawn', why=why, withdrawn=round(self.clock()))

    def _withdraw(self, which, why):
        """The examples of the snapshot leave the disk first: that needs no room, and without them it is not used even if the note about it cannot be written."""
        try: self._tidy()   # also a copy that could not be removed when it was not finished
        except OSError: raise Refused('A training snapshot cannot be removed at the moment, so nothing was forgotten yet. Try again.')
        rows = self.shelf['snapshots'].rows(); hit_ = [s for s in rows if s['state'] == 'frozen' and which(s)]
        if not hit_: return []
        for s in hit_:
            for p in self.folder.glob(s['id'] + '.*'):
                try: p.unlink(missing_ok=True)
                except OSError: raise Refused('A training snapshot cannot be removed at the moment, so nothing was forgotten yet. Try again.')
        done = [self._stub(s, why) for s in hit_]; new = {s['id']: s for s in done}; self.shelf['snapshots'].save([new.get(s['id'], s) for s in rows]); return done

    # ---- in and out
    def messages(self, r, system):
        """One example for a trainer that knows only texts (dataset.py): the situation as the question, the one decision as the answer. What a tool said stays in the question."""
        return self.rules.part('dataset.py')['messages']([dict(role='system', content=system), dict(role='user', content=compact(r['request'])), dict(role='assistant', content=compact(r['decision']))])

    OUT = ('format', 'request', 'decision', 'rights', 'verified', 'family', 'base', 'split', 'group')

    def examples_out(self, only='approved'):
        """The examples of this state as JSONL, for a file the person chooses. Without the numbers of chats and messages."""
        return ''.join(compact(dict({k: r[k] for k in self.OUT}, source=r['source']['kind'])) + '\n' for r in self.shelf['examples'].rows() if r['state'] == only)

    def examples_in(self, text, rights, own=False):
        """Examples from a file. Each is looked at like a new one and waits for approval. dict(new, left=[(line, reason)])."""
        self._own(own); new, left = 0, []
        for n, l in enumerate(text.split('\n'), 1):
            if not l.strip(): continue
            try:
                try: x = strict(l)
                except (ValueError, RecursionError): raise Refused('This line is no valid JSON.')
                if not isinstance(x, dict) or set(x) != {*self.OUT, 'source'} or x['format'] != FORMAT: raise Refused('This line is not in the form %s.' % FORMAT)
                if x['source'] not in ('made', 'event', 'chat') or x['split'] not in (None, 'train', 'valid', 'test'): raise Refused('This line is not in the form %s.' % FORMAT)
                r = self.propose(x['request'], x['decision'], dict(kind='made', ref='file'), x['verified'], rights, x['family'], x['base'])
                if x['split'] == 'test':   # held back once, held back always
                    with self.lock: _, rows, mine = self._of(r['id']); mine['split'] = 'test'; self.shelf['examples'].save(rows)
                new += 1
            except Refused as e: left.append((n, str(e)))
        return dict(new=new, left=left)

    def export(self):
        """Everything, as one text for a file the person chooses. Such a file is theirs: forgetting here does not reach it."""
        return json.dumps(dict(format='denbox-experience/1', made=round(self.clock()), on={k: self.on(k) for k in ('corrections', 'procedures', 'knowledge', 'learning')}, **{n: self.shelf[n].rows() for n in SHELVES.values()}), ensure_ascii=False, indent=1)

    def bring(self, text, own=False):
        """Corrections and knowledge from such a file. Everything is looked at like something new, and corrections come in switched off, as after a restore. Procedures are not taken: their proof belongs to the computer it was made on.
        Examples come by examples_in() with their own reason. dict(new, left=[reason])."""
        self._own(own)
        try: v = strict(text); assert isinstance(v, dict) and v['format'] == 'denbox-experience/1' and all(isinstance(v[k], list) for k in ('corrections', 'knowledge'))
        except Exception: raise Refused('This is no file with the experience of DENBOX, or it is damaged. Nothing was changed.')
        new, left = 0, []
        for r in v['corrections']:
            try:
                got = self._correction(r['rule'], r['scope'], r['place'], r['when']['kind'], r['when']['words'], r['about'], r['legal'] is not False)
                with self.lock:
                    rows = self.shelf['corrections'].rows()
                    if any(all(x[k] == got[k] for k in ('rule', 'scope', 'place', 'when')) for x in rows): raise Refused('It is there already.')
                    self.shelf['corrections'].save([*rows, dict(got, id=self._new('C'), also=[], **{'from': None}, at=min(round(self.clock()), int(r['at'])), on=False, said=1, used=0, overridden=0, skip=[])]); new += 1
            except Refused as e: left.append(str(e))
            except (KeyError, TypeError, ValueError, OverflowError): left.append('A correction in the file is damaged.')
        for r in v['knowledge']:
            try: self.know(r['claim'], r['source'], r['kind'], r['fetched'], r['good_until'], r['for_version'], r['scope'] if r['basis'] == 'checked' or r['scope'] != 'app' else 'person', r['place'], r['words'], r['about'], r['basis']); new += 1
            except Refused as e: left.append(str(e))
            except (KeyError, TypeError, ValueError): left.append('A fact in the file is damaged.')
        return dict(new=new, left=left)
