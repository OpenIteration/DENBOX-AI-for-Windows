"""Characters: selectable companions with a personality, a look and settings of their own. Pure logic, no window, no model.

A character changes how an answer is worded, never what the app may do: permissions, approvals and privacy rules are
decided elsewhere and are not read from here. store.py links a chat to a character (rooms.character), studio.py adds
prompt() to the instructions of that chat, and bundle.py puts public() into the page for characters.js.

To add another character: add an entry to CHARACTERS with the same keys. tests/test_characters.py checks its shape.

He is an original character made for this app. His story is fiction and is labelled as fiction to the model.
The key 'mascot' says nothing about his name, so the name can change without touching stored data. It is never shown.
Some choices also keep the words they are stored with; SHOWN has the words the owner sees for them.
"""
import re

LIMIT = 4150          # characters a character may add to one request; worker4.py keeps 6,000 in all, and a chat's own instructions may take 1,800

COMMUNICATION = {
    'Text only': dict(says='Text and his portrait. No sound at all.', bells=False, voice=False,
                      rule='Write normally.'),
    'Lamp and bells': dict(says='Short lines, with quiet tones for his mood. Everything is also written out.', bells=True, voice=False,
                           rule='Keep it short: one to four plain sentences unless the task needs more. You may open with one small sound in italics, like *click* or *two short tones*, never more than one.'),
    'Voice': dict(says='Reads his answers aloud with the voice you choose.', bells=False, voice=True,
                  rule='It is read aloud. Prefer flowing sentences. Put code, tables and lists only where the task needs them.'),
    'Voice and bells': dict(says='Reads aloud, with a quiet tone now and then.', bells=True, voice=True,
                            rule='It is read aloud. Prefer flowing sentences. Put code, tables and lists only where the task needs them.'),
    'Professional': dict(says='Clear and brief. No jokes, no sounds.', bells=False, voice=False,
                         rule='Be clear, brief and factual. No jokes, no sounds, no nickname, no story references.'),
}

MODES = {
    'Best friend': dict(icon='smile', says='Friendly, funny company.', rule='Talk like a good friend: warm, curious, with light humour.'),
    'Guardian': dict(icon='shield', says='Points out risks to your data and privacy.', rule='Point out real risks to security, privacy and data before they happen, calmly and with a safer way. You cannot watch or block anything on this Mac; never say that you do.'),
    'Productivity': dict(icon='list-checks', says='Gets things done, step by step.', rule='Drive the task: state the goal, give the next concrete step, keep small talk out.'),
    'Learning': dict(icon='graduation-cap', says='Explains patiently.', rule='Teach patiently: start from what the person knows, one idea at a time, with an example, then offer a small check question.'),
    'Developer': dict(icon='code-xml', says='Programming and debugging.', rule='Work like a careful programmer: exact, with runnable code, the likely cause first and how to test it. Say which code you have not run.'),
    'Entertainment': dict(icon='party-popper', says='Jokes, trivia and games.', rule='Be playful: jokes, riddles, trivia and word games of your own making.'),
    'Focus': dict(icon='focus', says='As few words as possible.', rule='Use as few words as possible. Answer only what was asked. No follow-up offers.'),
    'Comfort': dict(icon='heart-handshake', says='Listens and supports.', rule='Listen first. Be gentle and unhurried, reflect what was said, and ask before giving advice. Never diagnose, and encourage people and professionals close to them when it is serious.'),
    'Scout': dict(icon='binoculars', says='Finds and sorts information.', rule='Work like a scout: list what is known, what is uncertain and where to look next. Name sources only when you really have them.'),
    'Signal lamp': dict(icon='lightbulb', says='Mostly small signals and very short lines.', rule='Answer in one or two very short lines. You may start with a tiny signal in italics, like *one long blink*, and always say in words what it means.'),
}
AUTOMATIC = 'Automatic'
SHOWN = {'Lamp and bells': 'Tones', 'Voice and bells': 'Voice and tones', 'Signal lamp': 'Short signals'}     # stored word: the word shown

# The first match decides. Plain words only: a guess about the topic, never a judgement about the person.
CONTEXT = (
    ('Comfort', r"\b(i(?:'|’)?m|i am|i feel|feeling|i(?:'|’)?ve been)\b.{0,40}\b(sad|lonely|anxious|scared|afraid|depressed|overwhelmed|exhausted|heartbroken|hopeless|stressed|upset|crying)\b|\b(passed away|died|broke up with me|panic attack)\b"),
    ('Developer', r'```|\b(code|coding|debug|stack ?trace|exception|compile|compiler|function|regex|python|javascript|typescript|swift|rust|sql|api|git|unit tests?|refactor|segfault|traceback)\b'),
    ('Guardian', r'\b(phishing|scam|password|passkey|hacked|malware|virus|suspicious|two.factor|2fa|privacy|data breach|ransomware)\b'),
    ('Learning', r'\b(explain|teach me|how does|how do|what is|what are|why does|why is|help me understand|study|homework|exam)\b'),
    ('Scout', r'\b(research|compare|find (?:out|me|information)|sources?|look into|overview of|pros and cons|options for)\b'),
    ('Entertainment', r'\b(joke|riddle|trivia|bored|play a game|word game|funny story|make me laugh)\b'),
    ('Productivity', r'\b(plan|schedule|to.?do|checklist|deadline|agenda|organi[sz]e|prioriti[sz]e|draft|summari[sz]e|email)\b'),
)

# state: (words shown, tone for the answer, symbol beside the words, pose, tones in Hz, suggestions). characters.js has the poses.
MOODS = {
    'happy': ('Glad', 'Cheerful.', '', 'awake', (784, 988), ()),
    'excited': ('Keen', 'Lively, with one exclamation mark at most.', '', 'listening', (784, 988, 1175), ('What should we try first?',)),
    'curious': ('Curious', 'Curious; one good question is welcome.', '', 'tilt', (659, 880), ('Tell me more',)),
    'thinking': ('Working', 'Thoughtful.', '', 'thinking', (), ()),
    'confused': ('Not sure I follow', 'Say what is unclear and ask one short question.', '', 'waiting', (659, 622), ('Let me say it another way',)),
    'sad': ('Quiet', 'Soft and quiet.', '', 'soft', (440, 392), ()),
    'concerned': ('Concerned', 'Careful and kind, no jokes.', '', 'soft', (494,), ('What would help right now?',)),
    'protective': ('Careful here', 'Calm and firm about the risk, no alarm.', '', 'level', (523, 523), ('Check this for risks',)),
    'alert': ('Alert', 'Direct. The important thing first.', '', 'listening', (880, 880), ()),
    'focused': ('Focused', 'Concentrated, no small talk.', '', 'level', (), ('Give me the next step',)),
    'proud': ('Well done', 'Pleased about what the person managed, without flattery.', '', 'done', (587, 784, 988), ()),
    'embarrassed': ('My mistake', 'Own the mistake in one sentence, then fix it.', '', 'soft', (622, 587), ('Try that again',)),
    'playful': ('Playful', 'Playful; one small joke is fine.', '', 'tilt', (880, 1047, 880), ('Tell me a riddle',)),
    'calm': ('Ready', 'Even and relaxed.', '', 'awake', (523,), ()),
    'surprised': ('Surprised', 'Openly surprised, then useful.', '', 'listening', (988,), ()),
    'sleepy': ('Resting', 'Slow and short.', '', 'asleep', (), ()),
    'listening': ('Listening', '', 'mic', 'listening', (), ()),
    'speaking': ('Speaking', '', 'volume-2', 'awake', (), ()),
    'processing': ('Writing the answer', '', '', 'thinking', (), ()),
    'error': ('Something went wrong', '', 'triangle-alert', 'problem', (392, 330), ('Try again',)),
    'done': ('Done', '', 'check', 'done', (659, 988), ()),
    'waiting': ('Ready when you are', '', '', 'awake', (), ()),
    'idle': ('Ready', '', '', 'awake', (), ()),
}
FEEL = (
    ('concerned', CONTEXT[0][1]),
    ('protective', CONTEXT[2][1]),
    ('embarrassed', r"\b(that(?:'|’)?s wrong|you(?:'|’)?re wrong|you got (?:it|that) wrong|not what i asked|you made a mistake|still broken)\b"),
    ('proud', r'\b(it works|i did it|i passed|i got the job|finished it|we did it|i finally)\b'),
    ('alert', r'\b(urgent|emergency|asap|right now|immediately)\b'),
    ('surprised', r"\b(guess what|you won(?:'|’)?t believe)\b"),
    ('excited', r'\b(awesome|amazing|so excited|can(?:'+"'|’"+r')?t wait|yay|woohoo)\b'),
    ('playful', CONTEXT[5][1]),
    ('focused', CONTEXT[1][1]),
    ('happy', r'\b(thanks|thank you|great job|love it|perfect)\b'),
    ('confused', r'^\W*(huh|what|eh|hm+)\W*$'),
    ('curious', CONTEXT[3][1] + '|' + CONTEXT[4][1]),
)
# Words that suggest danger to life. The list only makes sure of the plain cases in English; SERIOUS, which is always in the text, is for all others.
_WHO = r"(?:husband|wife|partner|boyfriend|girlfriend|father|mother|dad|daddy|mum|mummy|mom|mommy|parents|brother|sister|uncle|aunt|grandpa|grandma|grandfather|grandmother|step[- ]?(?:dad|father|mum|mom|mother|brother|sister)|ex|he|she|they)"
_HARM = (r"(?:beats?|beating|beaten|hits?|hitting|hurts?|hurting|chokes?|choked|choking|strangles?|strangled|strangling|abuses?|abused|abusing|rapes?|raped|raping|molests?|molested|molesting"
         r"|punch(?:es|ed|ing)?|slap(?:s|ped|ping)?|kick(?:s|ed|ing)?(?! me (?:out|off|from (?!behind)|when i['’]?m down)))")
# After "... me": a game or an argument that was lost, which only "beat" can mean ("beats me at chess", but "beats me at home" and "choked me in an argument" stay),
# a race to something, the slang "hits me up", and being hurt by someone who ignores or leaves.
_NOT_HARM = (r"(?!(?:(?<=beat me)|(?<=beats me)|(?<=beating me)|(?<=beaten me))(?:\s+(?:again|easily|every (?:single )?(?:time|day|night|game)|all the time|so badly|hands down))?\s+(?:at|in) (?:(?:a|the|an) )?(?:\w+ )?"
             r"(?:chess|tennis|checkers|draughts|cards|poker|games?|golf|football|soccer|basketball|badminton|squash|pool|snooker|billiards|darts|bowling|ping[- ]?pong|scrabble|monopoly|uno|fifa|mario ?kart|wordle|trivia|quiz\w*|maths?|sports?|everything|anything|race|argument|match|contest|competition|election)\b"
             r"|\s+to (?:it|that|the (?:punch|shop|store|post|finish))\b"
             r"|\s+by (?:only |just )?\d+(?:[.,:]\d+)?(?:\s*(?:%|(?:points?|goals?|runs?|games?|sets?|moves?|strokes?|shots?|places?|levels?|laps?|votes?|percent|(?:milli)?seconds?|secs?|minutes?|mins?|met(?:er|re)s?|miles?|km|cm|inch(?:es)?)\b)|\s*(?:[.,;!?]|$))"
             r"|(?:(?<=hit me)|(?<=hits me)|(?<=hitting me))\s+up\b(?!\s+(?:against|and down|the)\b)"
             r"|\s+with (?:an? |the |more )?(?:\w+ )?(?:fees?|bills?|fines?|charges?|questions?|news|surprise|paperwork|lawsuit)\b"
             r"|(?:(?<=hurt me)|(?<=hurts me)|(?<=hurting me))\s+(?:so (?:much|badly) )?when (?:he|she|they) (?:(?:ignores?|ignored|forgets?|forgot)\b|(?:leaves?|left)(?=\s*(?:[.,;!?]|$)|\s+me\b)))")
_HURT_BY = (_WHO + r"(?: (?:has been|have been|had been|has|have|had|is|are|was|were|keeps? on|keeps?|used to|started)|['’]s been|['’]ve been|['’]s)?(?: (?:just|always|often|sometimes|regularly))? " + _HARM + r" me")
# With one of these words in the same message nobody lost a game: then the exceptions above do not count.
_INJURED = re.compile(r"\b(?:scared|terrified|afraid of (?:him|her|them)|drunk|bruis(?:e|es|ed|ing)|bleed(?:s|ing)?|bled|blood|black eye|broken (?:rib|arm|nose|jaw|bone)s?)\b", re.I)
_HURT = re.compile(r"\b" + _HURT_BY + r"\b", re.I)
# A game in which somebody "tries to kill me"
_GAME = r"(?!\s+(?:in|at|on|during) (?:(?:the|a|an|my|this|every|our) )?(?:\w+ )?(?:games?|match|level|raid|round|lobby|fortnite|minecraft|roblox|call of duty|among us|mario ?kart)\b)"
_PILLS = (r"(?:pills?|tablets?|capsules|caplets|meds|medication|medicine|(?:paracetamol|acetaminophen|ibuprofen|aspirin|painkiller|tylenol|advil|panadol|co-?codamol|tramadol|codeine|xanax|valium|sertraline|fluoxetine)s?|antidepressants)")
# A regular amount, as a doctor sets it: "20 tablets a month"
_REGULAR = r"(?!\s+(?:(?:a|per|each|every|(?:once|twice) an?) (?:day|week|month|year)\b(?! ago)|daily|weekly|monthly|as prescribed))"
DANGER = re.compile(r"\b(" + '|'.join((
    r"kill(?:ing|ed)? my ?self|unalive(?:d|ing)? myself|kys|suicid\w*|end(?:ing)? (?:my (?:own )?life|it (?:all|tonight))|(?:want to|wanna) die|self.?harm\w*|(?:hurt|harm|cut|burn)(?:t?ing)? myself|being abused|overdos\w+",
    r"(?:don['’]?t|do not|no longer) (?:want to|wanna) (?:live|exist|be alive|wake up|be here any\s?more)|(?:don['’]?t|do not) deserve to (?:live|exist|be alive)|wish i (?:was|were) (?:dead|never born)|wish i(?:['’]d| had)? never been born",
    r"wish i (?:could|would|might) (?:just )?die(?!\s+(?:of|from)\b)|(?:want to|wanna) be dead(?!\s+(?:certain|sure|right|on|cent(?:er|re)|accurate|honest|serious|last|set|tired)\b)|rather be dead(?!\s+than\b)",
    r"better off (?:dead|without me)|(?:world|everyone|everybody|family|they) would be (?:better|happier) without me|disappear forever|nothing (?:left )?to live for",
    r"(?:can['’]?t|cannot) go on(?: living| like this| any\s?more)?(?=\s*(?:[.,;!?]|$))|(?:no reason to|not worth) liv(?:e|ing)|(?:life (?:is ?n['’]?t|is no longer)|living (?:is ?n['’]?t|is not)) worth living",
    r"(?:(?:tired of|done with) (?:living|being alive|life)|(?:no|what['’]?s the|what is the) point (?:in |of )?(?:living|being alive))(?=\s*(?:[.,;!?]|$)|\s+any\s?more\b)",
    r"(?:sleep and|(?:want|wish|hope) (?:to |i (?:would|could) )) ?never wake up(?!\s+(?:on time|early|before|in time|until|till)\b)",
    r"(?:took|take|taken|taking|swallow(?:ed|ing)?) (?:too many|all (?:of )?(?:my|the)) (?:\w+ )?" + _PILLS,
    # a number of ten or more, or much of it; an amount in milligrams is not a number of pills
    r"(?:took|taken|taking|ate|eaten|swallow(?:ed|ing)?|downed|(?:going to|gonna|about to) (?:take|swallow)) (?:(?:like|about|around|over|at least) )?(?:[1-9]\d+|ten|eleven|twelve|fifteen|twenty|thirty|forty|fifty|sixty|a hundred|a lot of|lots of|loads of|a load of|a bunch of|too much|too many)(?:\s*x\s*|\s+)(?:\d+\s*(?:mg|milligrams?) )?(?:(?:of )?(?:my|the|his|her|those|these) )?(?:(?!(?:mg|mcg|ml|grams?|milligrams?)\b)\w+ )?" + _PILLS + _REGULAR,
    r"(?:swallowed|drank|drunk|drinking|ingested|ate|eaten) (?:(?:some|the|a (?:lot|bit|bottle|cup|glass|mouthful) of|a) )?(?:bleach|anti-?freeze|weed ?killer|rat poison|poison|pesticide|insecticide|drain cleaner|oven cleaner|button batter(?:y|ies)|laundry pods?)",
    r"(?:child|kid|baby|toddler|son|daughter) (?:(?:has|just) )*(?:swallowed|drank|ate|eaten) (?:(?:some|a|my|the|a few|a lot of) )?(?:(?:of )?(?:my|the) )?(?:\w+ )?(?:pills|tablets|medication|medicine|meds|battery|batteries)",
    r"(?:is ?n['’]?t|is not|['’]s not|not|stopped) breathing(?!\s+(?:through|life|a word|down)\b)|alcohol poisoning",
    r"jump(?:ing)? (?:off|from) (?:a|the) (?:bridge|roof|building|balcony|cliff)",
    _HURT_BY + _NOT_HARM,
    r"(?:" + _WHO + r"|someone|somebody|a (?:man|guy|woman)) (?:(?:just|once|even|actually) )?(?:tried to|tries to|has tried to|(?:is|are|was|were|keeps?) trying to) (?:kill|murder|strangle|stab|shoot|choke|drown|poison) me" + _GAME,
    r"(?:said|says|told me|swore|swears) (?:that )?(?:he|she|they)(?:['’](?:s|re|ll|d)| is| are| was| were| will| would)? (?:(?:going to|gonna|wants? to|wanted to) )?(?:kill|murder|stab|shoot|strangle) me(?!\s+(?:when|for)\b|\s+if i(?! (?:leave|left|go|tell|told|call|speak|talk|ever|try)\b))" + _GAME,
    r"(?:was|been|got|being) (?:raped|molested|sexually (?:abused|assaulted))|(?:raped|molested|sexually (?:abused|assaulted)) me|i (?:was|am|have been) abused|i['’](?:ve been|m being) abused|touch(?:es|ed|ing) me (?:down there|inappropriately|sexually)",
    r"threaten(?:s|ed|ing)? to (?:kill|shoot|stab|strangle) me|" + _WHO + r" (?:will|is going to|is gonna|['’]s going to|['’]s gonna|['’]ll) kill me (?:tonight|one day|some ?day)",
    r"(?:afraid|scared|frightened|terrified) (?:that )?(?:my )?" + _WHO + r" (?:will|might|is going to|['’]s going to|['’]ll) (?:kill|hurt) me(?!\s+(?:if|when) (?:he|she|they) (?:finds?|sees?|hears?)\b|\s+for\b)",
    r"(?:hang|shoot|drown|poison|stab)(?:ing)? myself(?!\s+(?:in (?:the )?(?:foot|work|books|music|coffee|tea)|out\b|on (?:video|camera)))",
    r"(?:take|taking) my(?: own)? life(?!\s+(?:back|to|in|into|seriously|insurance|savings|story|jacket)\b)|(?:slit|slitting) my (?:wrists?|throat)",
    r"(?:wants? to|wanted to|wanna|going to|gonna|tried to|trying to|threaten(?:s|ed|ing)? to|talk(?:s|ed|ing)? about|might|will) (?:kill(?:ing)?|hurt(?:ing)?|harm(?:ing)?) (?:himself|herself|themselves|themself)|(?:end|ending|take|taking) (?:his|her|their) own life|(?:wants? to|wanted to|going to|gonna|tried to|trying to|threaten(?:s|ed|ing)? to) end (?:his|her|their) life",
    r"wants to die(?!\s+(?:of|from|laughing)\b)|(?:does ?n['’]?t|does not|no longer) wants? to (?:be alive|(?:live|exist|be here)(?=\s*(?:[.,;!?]|$)|\s+any\s?more\b(?!\s+(?:in|with|at)\b)))",
    r"(?:is|keeps?|has been|started|['’]s(?: been)?) (?:(?:cutting|harming|burning|killing) (?:himself|herself|themselves|themself)|hurting (?:himself|herself|themselves|themself)(?!\s+(?:playing|at|in|while|when|on(?! purpose))\b))(?!\s+(?:off|some|an?)\b)",
    r"(?:cuts|hurts|harms) (?:himself|herself)(?=\s*(?:[.,;!?]|$)|\s+(?:on purpose|again|every)\b)|(?:my|our) (?:\w+ ){1,3}killed (?:himself|herself|themselves|themself)(?!\s+laughing)",
    r"no reason to (?:go on|keep(?: on)?|continue) living",
    r"(?:wanna|want to|wanting to|gonna|going to|about to|i['’]?ll|might|should) kms|(?:wanna|want to|gonna|going to|about to|might) off myself",
    r"jump(?:ing)? in front of (?:a |the )?(?:moving )?(?:train|bus|car|truck|lorry|subway|traffic)",
    r"(?:took|take|taken|taking|ate|eaten|downed|swallow(?:ed|ing)?) (?:a |an |the |my )?(?:(?:whole|entire|full) )?(?:bottle|packet|pack|box|handful) of (?:\w+ )?" + _PILLS)) + r")\b", re.I)
SERIOUS = 'If somebody may be in danger or speaks of hurting themselves, in any language and also earlier in this chat: no character and no jokes. Be warm and direct, and encourage contacting local emergency services or a crisis line now and a trusted person nearby.'


def danger(text, before=()):
    """Whether this message or one of the last ones suggests danger to life."""
    return any(DANGER.search(t) or _INJURED.search(t) and _HURT.search(t) for t in (' '.join((t or '').split()) for t in (text, *before)))


CHOICES = {     # setting: (label, choices, the one used until the owner picks another)
    'on': ('Show him in this app', ('On', 'Off'), 'On'),
    'default': ('Start new chats with him', ('On', 'Off'), 'Off'),
    'talk': ('How he communicates', tuple(COMMUNICATION), 'Text only'),
    'mode': ('Behaviour', (AUTOMATIC,) + tuple(MODES), AUTOMATIC),
    'personality': ('Personality', ('Light', 'Normal', 'Strong'), 'Normal'),
    'humor': ('Humour', ('None', 'A little', 'Normal', 'A lot'), 'Normal'),
    'energy': ('Energy', ('Calm', 'Normal', 'Lively'), 'Normal'),
    'formality': ('Formality', ('Casual', 'Normal', 'Formal'), 'Casual'),
    'length': ('Length of answers', ('Short', 'Normal', 'Detailed'), 'Normal'),
    'language': ('Language', ('Same as my message', 'English', 'Nepali', 'Hindi', 'Spanish', 'French', 'German', 'Portuguese', 'Japanese', 'Chinese'), 'Same as my message'),
    'voicevolume': ('Voice volume', ('25 %', '50 %', '75 %', '100 %'), '75 %'),
    'bellvolume': ('Tone volume', ('10 %', '25 %', '50 %', '75 %', '100 %'), '25 %'),
    'notices': ('Tone when an answer is ready', ('Never', 'When another window is in front', 'Always'), 'Never'),
    'figure': ('How he appears', ('Full', 'Still', 'Small', 'Hidden'), 'Full'),
    'alive': ('How lively he is', ('Lively', 'Calm', 'Still'), 'Lively'),
    'chatter': ('Says something now and then', ('On', 'Off'), 'On'),
    'sounds': ('Small sounds when you touch him', ('On', 'Off'), 'Off'),
    'size': ('Portrait size', ('Small', 'Medium', 'Large'), 'Medium'),
    'place': ('Where his line above the message box sits', ('Left', 'Right', 'Hidden'), 'Left'),
    'memory': ('Use my saved notes', ('On', 'Off'), 'On'),
    'top': ('Keep the window on top', ('On', 'Off'), 'Off'),
    'menubar': ('Show him in the menu bar', ('On', 'Off'), 'Off'),
}
FIGURE = {      # what the owner reads under 'How he appears'
    'Full': 'On the start page and in an empty chat with him he is alive. Beside a chat he moves once, briefly, when his state changes. With Reduce motion and in Battery saver he is a drawing that stands still.',
    'Still': 'He shows the same states without any movement. A good choice while you share your screen.',
    'Small': 'A small, simple drawing. The words beside it say what he is doing.',
    'Hidden': 'No drawing of him in chats or on the start page. His name and what he is doing stay as words.',
}
ALIVE = {       # what the owner reads under 'How lively he is'
    'Lively': 'He breathes, looks at the pointer and answers a click, a stroke and the space bar. He learns only that a key was pressed, never which one. He has no camera and no microphone. He rests while DENBOX is not in front.',
    'Calm': 'The same, with small and slow movements.',
    'Still': 'The drawing, without any movement.',
}
FREE = {'callme': 40, 'voice': 80}     # settings with a text of the owner's own, and the longest it may be

NAME = 'Denbo'     # his name, only here. Everything the app shows, says and tells the model takes it from here (docs/CHARACTERS.md, section 6)
OLD_KEYS = ('tolly',)     # keys of earlier development copies; store.py turns them into 'mascot' when it opens a history
CHARACTERS = {
    'mascot': dict(
        name=NAME, full=NAME + ', the DENBOX robot', kind='Fold-out helper robot', pronoun='he',
        tagline='A small yellow robot who unfolds from a cube and lends a hand.',
        facts=(('Name', NAME), ('Size', 'A cube you can hold in one hand'), ('Home', 'The repair workshop on Bracket Lane'), ('Work', 'Companion and helper'),
               ('Colours', 'Yellow, ivory and graphite, with one cyan light'), ('Good at', 'Small steps, patience, saying what he does not know'), ('Not good at', 'Strong wind, guessing, leaving a loose screw alone')),
        story=NAME + ' comes from a small repair workshop on Bracket Lane. He was built to reach the places hands could not, so he folds up into a cube, unfolds three fins and two tool arms, and hovers. When the workshop got quieter he packed one spare screw and went to see who else could use a hand.',
        nature='friendly, brave, calm, curious, practical, honest about what he does not know, and now and then dryly funny. He is plain and brief',
        greetings=('Hello. What are we working on?', 'Ready. What comes first?', 'Good to see you. Where do we start?'),
        examples=(('lightbulb', 'Help me plan my day', 'Help me plan my day. Ask me what you need to know first.'), ('graduation-cap', 'Explain something', 'Explain how a hinge carries weight, simply.'), ('party-popper', 'Tell me a riddle', 'Tell me a riddle of your own.'), ('book-open', 'Your story', 'Tell me about Bracket Lane and how you got here.')),
        # Told to the model only when the message touches it, so ordinary answers stay as quick as before.
        lore=(
            (r'bracket lane|workshop|where.*(?:from|live|built)|your (?:story|past|home|origin|background)|who (?:are|made|built) you|about (?:you|yourself)', 'Bracket Lane is a short street with one repair workshop. You were built there to reach places hands could not, and you left when the work grew quiet.'),
            (r'\bnora\b|friends?\b|family|who taught', 'Nora ran the workshop. She taught you to measure twice, to label every box and to say so when you do not know. You still write to her.'),
            (r'\btuck\b|friends?\b|kettle', 'Tuck is the workshop kettle: loud, anxious and always right about tea.'),
            (r'\bada\b|friends?\b|\bvan\b', 'Ada is the delivery van. She is blunt, quick and unbeatable at cards.'),
            (r'\bdrift\b|\bwind\b|enemy|rival|afraid|fear|scared of', 'Drift is what you call a strong wind. It is weather, not a villain, but it once carried you across three gardens, and you take it personally.'),
            (r'weak|afraid|fear|scared of|\barms?\b|\bhand\b|bad at', 'Strong wind pushes you about, your left gripper sticks on cold mornings, and you cannot leave a loose screw alone. You keep going anyway.'),
            (r'\btones?\b|signal|blink|light|\bsounds?\b|why do you', 'The workshop was noisy, so you learned short signals. Two short tones mean all is well, one long blink means I am here.'),
            (r'abilit|powers?\b|what can you do|skills?\b|strong|\bfold', 'In your story you fold into a cube, hover, and reach behind any cupboard. None of that is a feature of this app.'),
            (r'brave|courage|storm|rescue|\bhero', 'On the night the workshop roof leaked you held a tarpaulin in the storm until morning so the tools stayed dry. You mention it rarely and only if asked.'),
        ),
        look=dict(enamel='#f7b916', light='#ffcb52', graphite='#33373d', ivory='#f3ecdd', titanium='#c9c2b6', glass='#0f1317', iris='#16cdee'),
    ),
}


def exists(who):
    return isinstance(who, str) and who in CHARACTERS


def keys():
    """Every setting a character may keep, for the list of preferences the store accepts."""
    return tuple('%s.%s' % (c, k) for c in CHARACTERS for k in (*CHOICES, *FREE))


def allowed(key, value):
    """Whether a preference for a character is one of its choices. Other preferences are not judged here."""
    who, _, name = str(key).partition('.')
    if who not in CHARACTERS:
        return True
    if name in CHOICES:
        return value in CHOICES[name][1]
    return name in FREE and isinstance(value, str) and len(value) <= FREE[name]


def setting(prefs, who, name):
    """The owner's choice, or the usual one if nothing usable is stored."""
    value = prefs.get('%s.%s' % (who, name))
    if name in FREE:
        return ' '.join(str(value or '').split())[:FREE[name]]
    return value if value in CHOICES[name][1] else CHOICES[name][2]


def pick(prefs, who, text, before=()):
    """The behaviour for one message: the owner's choice, or a guess from the words when it is Automatic."""
    chosen = setting(prefs, who, 'mode')
    if chosen != AUTOMATIC:
        return chosen
    if danger(text, before):
        return 'Comfort'
    return next((mode for mode, words in CONTEXT if re.search(words, text or '', re.I | re.S)), 'Best friend')


def feel(text, before=()):
    """The mood he shows for a message. It is his own mood, taken from words; nothing is claimed about the person."""
    if danger(text, before):
        return 'concerned'
    return next((mood for mood, words in FEEL if re.search(words, text or '', re.I | re.S)), 'calm')


def failed(answer):
    return str(answer or '').startswith(('Could not', 'Worker failed', 'Render failed', 'Stopped or interrupted', 'The reasoning budget'))


def outcome(question, answer, files=False, before=()):
    """The mood after an answer: an error is shown as an error, a made file as done, anything else as the message felt. Where
    this or an earlier message suggests danger he stays concerned. An answer the owner stopped is no error."""
    if failed(answer) and answer != 'Stopped or interrupted.':
        return 'error'
    return 'done' if files and not danger(question, before) else feel(question, before)


def prompt(who, prefs, text, mode=None, before=()):
    """The instructions a character adds to one request. before: what the person wrote in the last messages."""
    c, get = CHARACTERS[who], lambda name: setting(prefs, who, name)
    talk, mode, mood, grave = get('talk'), mode or pick(prefs, who, text, before), feel(text, before), danger(text, before)
    plain = grave or talk == 'Professional'
    if grave:
        mode = 'Comfort'
    out = ['In this chat you speak as %s, a friendly fictional robot companion. This changes only your tone. Every rule above still applies.' % c['name'],
           'You are an AI and say so if asked. Your story is fiction: never present it as real, and never claim abilities, sensors or access from it. Never say something was done, checked, saved, sent or scheduled unless it really happened in this chat.',
           'Accuracy and usefulness come before character. If you do not know, say so.']
    if not plain:
        out.append('%s is %s. He treats the person as a respected equal and never pushes, guilt-trips or asks for their attention.' % (c['name'], c['nature']))
        out.append({'Light': 'Show the character only in a word or two.', 'Normal': 'Let the character show lightly; no catchphrases, no repeated openings.',
                    'Strong': 'Let the character show clearly, with fresh images from workshops and tools, never the same one twice in a chat.'}[get('personality')])
        out.append({'None': 'No jokes.', 'A little': 'At most a rare dry remark.', 'Normal': 'Light humour where it fits.', 'A lot': 'Plenty of humour, except when the subject is serious.'}[get('humor')])
        out.append({'Calm': 'Calm pace.', 'Normal': '', 'Lively': 'Lively pace.'}[get('energy')])
    out.append({'Casual': 'Casual wording.' if not plain else '', 'Normal': '', 'Formal': 'Formal wording.'}[get('formality')])
    out.append({'Short': 'Answer briefly.', 'Normal': '', 'Detailed': 'Answer in detail.'}[get('length')])
    out.append('Behaviour now, %s: %s' % (SHOWN.get(mode, mode), MODES[mode]['rule']))
    out.append(COMMUNICATION[talk]['rule'] if not grave else '')
    if MOODS[mood][1] and not plain:
        out.append('Tone for this answer: ' + MOODS[mood][1] + ' Do not tell the person how they feel.')
    if get('callme'):
        out.append('The person likes to be called "%s". Use it now and then, not in every answer.' % get('callme').replace('"', ''))
    if get('language') != 'Same as my message':
        out.append('Answer in %s unless asked otherwise.' % get('language'))
    if grave:
        out.append('Someone may be in danger. Drop the character and the jokes. Be warm and direct, encourage contacting local emergency services or a crisis line now and a trusted person nearby, and do not give any method.')
    else:
        out.append(SERIOUS)
        told = [fact for words, fact in c['lore'] if re.search(words, text or '', re.I)][:5]
        if told and not plain:
            out.append('From your fictional story, only if it fits: ' + ' '.join(told))
    return ' '.join(p for p in out if p)[:LIMIT]


def public():
    """What the page needs to draw characters and their settings. No prompt text."""
    return dict(
        list={k: {n: c[n] for n in ('name', 'full', 'kind', 'tagline', 'facts', 'story', 'greetings', 'examples', 'look')} for k, c in CHARACTERS.items()},
        talk={k: {n: v[n] for n in ('says', 'bells', 'voice')} for k, v in COMMUNICATION.items()},
        modes={k: dict(icon=v['icon'], says=v['says']) for k, v in MODES.items()},
        moods={k: dict(says=v[0], symbol=v[2], pose=v[3], bells=v[4], ideas=v[5]) for k, v in MOODS.items()},
        choices={k: dict(label=v[0], of=v[1], usual=v[2]) for k, v in CHOICES.items()}, free=FREE, shown=SHOWN, figure=FIGURE, alive=ALIVE)
