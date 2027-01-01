"""What a chat model wrote, looked at before it stays in the chat: text that goes round in circles, and work that it says it did although nothing was done. Used by worker4.py and outgoing.py."""
import re
AGAIN = '\n\n*The model began to repeat itself, so the answer ends here. Ask again in other words, or choose a larger model.*'
MADE = '\n\n*No file or app was made, opened or sent with this answer. To get one, ask for it by its kind, for example: Make a timer as an HTML page.*'
OWN = re.compile(r'\n\n\*(?:The model began to repeat itself|No file or app was made)[^\n]*\*\s*(?=\n|\Z)')   # these remarks, for the history that the model gets
WANTED = re.compile(r"\b(?:repeat\w*|again and again|over and over|times|twice|copies|lines|rows|song|lyrics|chorus|poem|refrain|mantra|chant|pattern|filler|placeholder|lorem|fill(?:ed|s)?|wiederhol\w*|lied\w*|gedicht\w*|zeilen|füll\w*|r[ée]p[èée]t\w*|fois|chanson|po[èe]me|rempli\w*|repet\w*|repit\w*|veces|canci[óo]n|poema|llena\w*|rellena\w*|ripet\w*|volte|riemp\w*|vezes|preench\w*|herhaal\w*|keer|gånger|razy|kez|kere|baar|dohra\w*)\b|(?:\d|\b(?:zwei|drei|vier|fünf|sechs|sieben|acht|neun|zehn|zwanzig|dreißig|fünfzig|hundert|tausend|viele|mehrere|paar|hundred|many|several|ten|twenty|fifty))\s*(?:x|×|mal|times)\b|повтор|заполн|(?:\d|сто|десять|двадцать|пятьдесят|много|тысячу)\s*раз|बार|दोहरा|भर दो|[\d一二三四五六七八九十百千两]\s*[遍次回]|重复|重複|繰り返|반복|\d\s*번", re.I)   # words with which the same is asked for many times. Only a hint: what stands in the question itself is found by loop() without any list
SHEET = re.compile(r"_{3}|\.{5}|…{2}|\[[ xX]?\]|[☐□☑✓]|\|[^\n]*\||(?m:^[^\s,;\t][^\n,;\t]*(?:[,;\t][^\s,;\t][^\n,;\t]*){2,}$)")   # rows to fill in or to tick off, a table, values with commas
CLAIM = re.compile(r"(?<!if )(?<!when )(?<!once )(?<!unless )(?<!until )\bI(?:['’]ve| have|['’]m done| just)?\s+(?:just |now |already |also )*(?:created|made|built|added|saved|put|dropped|placed|generated|set up|installed|uploaded|written|wrote|launched|deployed|opened|sent|emailed|booked|ordered)\b[^.!?\n]{0,140}?\b(?:(?:in|into|to|on|onto) (?:your|the|this) (?:\w+ ){0,2}(?:panel|workspace|desktop|downloads?|folder|computer|mac|pc|disk|drive|calendar|inbox|browser)|to your (?:\w+ )?(?:email|contact|boss|friend|team|customer|teacher)s?)\b", re.I)
NAMED = re.compile(r"(?<!if )(?<!when )(?<!once )(?<!unless )(?<!until )\bI(?:['’]ve| have| just)?\s+(?:just |now |already |also )*(?:created|made|generated|saved|exported|attached|prepared)\b[^.!?\n]{0,60}?\b[\w-]+\.(?:docx?|pdf|xlsx?|pptx?|html?|csv|txt|zip|png|jpe?g|mp[34])\b|\b(?:file|document|pdf|spreadsheet|presentation)\b[^.!?\n]{0,30}\bis (?:now )?(?:ready|available) (?:to|for) (?:open|download)", re.I)   # a file by its name. Where the answer holds code, the name is that of the code
THERE = re.compile(r"(?:\b(?:it|app|game|tool|file)(?:['’]s| is)(?: \w+){0,3}\W{1,3}|\b(?:live|running|ready|open|waiting|already there)\b[^.!?\n]{0,40}?)\b(?:in|beside) (?:your|the) (?:\w+ )?(?:panel|workspace)\b|\bI(?:['’]m| am) (?:now |already )?(?:making|building|creating|putting)\b[^.!?\n]{0,100}\bin (?:your|the) (?:\w+ )?(?:panel|workspace)\b|\bI(?:['’]ve| have)? (?:just )?(?:made|built|created) it\b", re.I)   # only where no file was ever made in the chat
NOTHING = 'I have only written text. No file, page or app was made, and nothing was sent or looked up.'   # stands in the history for an answer that said otherwise: a model that reads its own promise takes it for true
ROUND = 'That answer went in circles and said nothing.'
TAIL = 6000   # as much of the end is looked at


def _same(part, question):
    """Whether what comes again and again stands in the question itself, wherever the round begins: then the person may have asked for it, in a language that WANTED does not know. It is no proof: a model that goes round mostly repeats what it was asked about."""
    p, q = (re.sub(r'[\W_]+', '', t).casefold() for t in (part, question)); p = p[:(p + p).find(p, 1)]   # “hellohello” is “hello”
    return bool(p) and (len(p) >= 4 or not p.isascii() and len(p) >= 2) and len(p) <= 300 and any(p[n:] + p[:n] in q for n in range(len(p)))


def loop(text, tail=TAIL, question='', patience=3000):
    """Where a text began to go round: the place behind the first round, or None. Spaces and line ends do not count. In code the same line may stand many times, and so may the rows of a table, a list to tick off or a sheet to fill in. question: what stands in it may have been asked for, so it is a circle only after `patience` letters: about a page."""
    start = max(0, len(text) - tail); at = [n for n in range(start, len(text)) if not text[n].isspace()]
    s = ''.join(text[n].casefold()[:1] for n in at)
    if len(s) < 260: return None
    code = text.count('```') % 2 == 1; end, last = len(s), s[-24:]; seek = end - 24
    for _ in range(60):
        k = s.rfind(last, 0, seek + 23) if seek > 0 else -1
        if k < 0: return None
        seek = k; p = end - 24 - k
        if p > 1200: return None
        n = p
        while n < end and s[end - 1 - n] == s[end - 1 - n + p]: n += 1   # how far back the same round goes
        rounds = n / p
        if not ((rounds >= 30 and n >= 2400) if code else rounds >= 5 and n >= (600 if p < 8 else 260)): continue
        part = text[at[end - 2 * p]:at[end - 1] + 1]   # two rounds, so that whole lines are seen wherever the round begins
        if not code and SHEET.search(part) and not (rounds >= 60 and n >= 5000): return None
        if question and (rounds < patience / 50 or at[end - 1] - at[end - n] < patience) and _same(text[at[end - p]:at[end - 1] + 1], question): return None
        return at[end - n + p - 1] + 1
    return None


def ended(text, cut):
    """The text up to there, to the last whole sentence or line if one ends near it."""
    head = text[:cut].rstrip(); stop = max((m.end() for m in re.finditer(r'[.!?…][)”"*]*(?=\s)|\n', head)), default=0)
    head = head[:stop].rstrip() if stop > max(40, len(head) - 700) else head.rstrip(' ,;:–—-') + ' …'
    return head + ('\n```' if head.count('```') % 2 else '')


def short(text):
    """An earlier answer for the history: without these remarks, and without the rounds of an answer that went in circles, because a model goes on as it sees."""
    text = OWN.sub('', str(text or '')); tail = re.sub(r'(?:\n\n\*[^\n]+\*)+\s*\Z', '', text)
    for t in (text, tail, tail[:-40]):   # the last words are often the start of another round
        if (cut := loop(t, len(t))) is not None: head = ended(t, cut); return head if len(head) > 400 else ROUND
    return text


def past(text, files=False):
    """An earlier answer as the model gets it. files: some were made in this chat."""
    text = short(text); return NOTHING if '```' not in text and honest(text, files) else text


def honest(text, files=False):
    """What the program has to say below an answer that was only words. files: an earlier answer of the chat made some, so it can speak of those."""
    bare = re.sub(r'```.*?(?:```|\Z)', ' ', str(text or ''), flags=re.S)
    return MADE if CLAIM.search(bare) or not files and '```' not in str(text or '') and NAMED.search(bare) or not files and any(not re.search(r"\b(?:if|when|once|would|could|can|can['’]t|cannot|not|until|want me to|shall i|will)\b", re.split(r'[.!?\n]', bare[:m.start()])[-1] + ' ' + m[0], re.I) for m in THERE.finditer(bare)) else ''
