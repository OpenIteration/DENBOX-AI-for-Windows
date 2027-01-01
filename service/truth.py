"""Nothing that a model writes goes out before this file has seen it (docs/CHAT_AGENT.md, “What really happened”). A model only writes; what was ordered, paid, sent, booked, switched or saved says the ledger (ledger.py) and nobody else.

Three layers, and each holds without the others:
  path()     somebody asked for a step and nothing fitting is in the ledger: the program answers, not the model.
  line()     the state as a line of the program, beside the answer. It is made from the ledger, whatever the model wrote.
  release()  the one way out for text of a model, sentence by sentence: what says that something was done, and no receipt speaks of it, does not go out.
answer() puts them together. see() gathers what they need to know. A text that somebody asked for (a letter, a story, a translation) stays as it is: there “I” is the one who will send it. Pure Python, the same on every system."""
import functools, re, time, unicodedata

EFFECTS = ('prepare', 'go', 'again', 'cancel')          # what a message can want (intent.py) that only a step can fulfil
WAYS = ('buy', 'order', 'act', 'form')                  # the ways that end in a step outside of the chat
BY = dict(order=('order', 'payment'), cancel=(), send=('message', 'form'), book=('booking', 'form'), switch=('app',), make=('file', 'app'))   # which actions of the ledger can stand behind which claim
LIVE = ('executing', 'submitted', 'verifying')   # on its way, and not done
OPEN = ('awaiting', *LIVE, 'unknown')
WENT = (*LIVE, 'confirmed', 'failed', 'unknown')
SMALL = ('app', 'file', 'command', 'tool')   # steps of a task

# ---- the words. By what was done: some always mean something outside of the text. _WEAK mean that only together with a thing of _THING (“I closed the letter with a wish” is about the text)
_DONE = dict(
    order=(r"ordered|bought|purchased|paid|checked out|(?:placed|submitted|completed|finali[sz]ed|confirmed) (?:[\w’'-]+ ){0,4}(?:order|purchase|payment|checkout)",
           r"bestellt|nachbestellt|gekauft|bezahlt|gezahlt|beglichen|überwiesen"),
    cancel=(r"cancell?ed|refunded|unsubscribed", r"storniert|abbestellt|gekündigt|widerrufen|erstattet|zurückgeschickt|rückgängig gemacht"),
    send=(r"sent|e-?mailed|texted|messaged|submitted|forwarded|shipped|dispatched|(?:called|phoned|contacted|notified|informed) (?:him|her|them|(?:the|your) (?:[\w’'-]+ )?(?:shop|store|seller|restaurant|hotel|doctor|dentist|office|bank|landlord|boss|manager|customer|support|police|airline|company|family|mother|father|sister|brother|wife|husband|friend|team|school|clinic)s?)",
          r"gesendet|geschickt|verschickt|abgeschickt|losgeschickt|zugeschickt|versandt|versendet|eingereicht|übermittelt|weitergeleitet|angerufen|benachrichtigt|angeschrieben|gemailt"),
    book=(r"booked|reserved|(?:registered|enrolled|subscribed) (?:you|your|for you)|signed you up|(?:scheduled|arranged|made) (?:[\w’'-]+ ){0,3}(?:appointment|reservation|booking|meeting|call|pick-?up|delivery|taxi)",
          r"gebucht|reserviert|angemeldet|registriert|abonniert|(?<=termin )(?:vereinbart|gemacht|ausgemacht)"),
    switch=(r"(?:turned|switched|put) (?:[\w’'-]+ ){0,4}?(?:on|off)(?! (?:the|a|an|your|my|its|top|page|paper|hold|display|one|each|this|that) (?!(?:wi-?fi|bluetooth|light|sound|dark|music|screen)))|(?:turned|switched) (?:on|off) |restarted|rebooted|unmuted|muted|shut (?:[\w’'-]+ ){0,3}down",
            r"(?:ein|aus|an|ab|stumm|frei|um)geschaltet|(?:an|aus)gemacht|deaktiviert|aktiviert|entsperrt|heruntergefahren|neu ?gestartet"),
    make=(r"installed|uninstalled|downloaded|uploaded|backed up|logged (?:you )?(?:in|out)", r"installiert|deinstalliert|heruntergeladen|hochgeladen|gedruckt|ausgedruckt"))
_WEAK = (r"opened|closed|launched|started|stopped|played|paused|saved|stored|deleted|removed|moved|renamed|copied|printed|created|added|set up|set|changed|updated|adjusted|increased|raised|lowered|put|dropped|pressed|clicked|tapped|filled (?:in|out)|enabled|disabled|activated|deactivated|locked|unlocked|connected|disconnected|posted|recorded|transferred|emptied|returned",
         r"geöffnet|aufgemacht|geschlossen|zugemacht|gestartet|gestoppt|beendet|gespeichert|abgelegt|gelöscht|entfernt|verschoben|umbenannt|kopiert|erstellt|angelegt|hinzugefügt|eingetragen|gestellt|eingestellt|geändert|umgestellt|angepasst|aktualisiert|gelegt|gedrückt|geklickt|ausgefüllt|abgespielt|eingerichtet|erhöht|verringert|gesetzt|gesperrt|verbunden|getrennt|gepostet|geleert|zurückgegeben")
_THING = (r"apps?|browser|safari|chrome|firefox|finder|spotify|notes app|mail app|calendar|reminders?|alarm|timer|window|tab|settings?|preferences|wi-?fi|wlan|bluetooth|volume|brightness|screen|display|dark mode|light mode|night shift|do not disturb|airplane mode|computer|mac|pc|laptop|phone|device|printer|speakers?|microphone|camera|lights?|lamp|heating|thermostat|music|playlist|song|folder|desktop|downloads|trash|bin|disk|drive|files?|photos?|screenshot|password|account|button|form|cart|basket|wish ?list|subscription|appointment|contacts?|inbox|mailbox|clipboard|memory|order|payment|pay|money|funds",
          r"apps?|programm|browser|safari|chrome|firefox|finder|spotify|notizen|kalender\w*|erinnerung\w*|wecker|timer|fenster|tab|einstellung\w*|wlan|w-lan|bluetooth|lautstärke|ton|helligkeit|bildschirm\w*|dunkelmodus|dunkle[nrs]? modus|nicht stören|flugmodus|computer|rechner|mac|pc|laptop|handy|telefon|gerät|drucker|lautsprecher|mikrofon|kamera|lichter|licht|lampe|heizung|thermostat|musik|playlist|lied|ordner|schreibtisch|downloads|papierkorb|festplatte|laufwerk|datei|dateien|fotos?|bildschirmfoto|passwort|konto|knopf|schaltfläche|button|kaufen|bezahlen|formular|warenkorb|merkliste|abo|termin|kontakte?|postfach|zwischenablage|gedächtnis|bestellung|geld")
_SELF = r"\b(?:I|we)(?:['’]ve| have|['’]d| had)?(?: (?:just|now|already|also|then|gone ahead and|went ahead and|successfully|immediately|finally|quickly|happily|even))* "
_ICH = r"\b(?:(?:ich|wir) (?:habe?|haben|hab['’]?)|(?:habe?|haben|hab) (?:ich|wir))\b"
_GAP = r"(?:(?!\b(?:nicht|nichts|nie|niemals|kein\w*|weder|würde)\b|, (?:dass|ob|wenn|was|wie|wo|warum|welche\w*|die|der|das|den|dem|du|sie|er|es)\b)[^.!?:;\n]){0,140}?"
_ORDERS_DE = r"(?=[^.!?;\n]*\b(?:\w*bestellung|\w*auftrag|kauf|zahlung|überweisung)\b)" + _GAP + r"\b(?P<placed>aufgegeben|ausgelöst|abgeschlossen|abgeschickt|ausgeführt|durchgeführt|bestätigt|getätigt|erledigt|veranlasst)"
_AFTER_DE = r"(?! (?:hast|hat|habt|hatte\w*|haben|wird|werden|würde\w*|worden sein|wäre\w*)\b)"
_kinds = lambda n: '|'.join('(?P<%s>%s)' % (k, v[n]) for k, v in _DONE.items())
_NOT_THAT = r"(?! (?:nothing|no\b|none|neither|(?:[\w’'-]+ ){0,2}(?:attention|respect|heed|tribute|homage)\b|(?:[\w’'-]+ ){0,5}(?:alphabetically|chronologically|numerically|logically|by (?:price|date|size|name|importance|priority|relevance|difficulty|length|year|age|time|rank|weight|cost|region|topic)|from (?:the )?(?:most|least|highest|lowest|best|worst|cheap\w*|small\w*|short\w*|long\w*|old\w*|new\w*|easy|easiest|low|high|a to z)|(?:list|steps|items|sections|points|results|entries|words|paragraphs|sentences|chapters|events)\b)))"
SELF = (re.compile(_SELF + r"(?:%s|(?P<weak>(?:%s) (?:(?!(?:if|when|that|which)\b)[\w’'“”&-]+ ){0,5}?(?:%s)))\b" % (_kinds(0), _WEAK[0], _THING[0]) + _NOT_THAT, re.I),
        re.compile(_ICH + r"(?:" + _ORDERS_DE + "|" + _GAP + r"\b(?:%s)|(?=[^.!?;\n]*\b(?:%s)\b)" % (_kinds(1), _THING[1]) + _GAP + r"\b(?P<weak>%s))\b" % _WEAK[1] + _AFTER_DE, re.I))
_NOWING = re.compile(r"\bI(?:['’]m| am)(?: now| currently| just)? (?:(?P<order>ordering|buying|paying|placing (?:[\w’'-]+ ){0,3}order)|(?P<cancel>cancell?ing)|(?P<send>sending|e-?mailing|submitting)|(?P<book>booking|reserving)|(?P<switch>(?:turning|switching) (?:[\w’'-]+ ){0,4}(?:on|off)))\b(?=[^.!?\n]*\b(?:now|right away|for you)\b|[^.!?\n]{0,60}(?:\.\.\.|…))"
                     r"|\bich (?:(?P<order_>bestelle|kaufe|bezahle)|(?P<cancel_>storniere)|(?P<send_>sende|schicke|verschicke)|(?P<book_>buche|reserviere)|(?P<switch_>schalte|mache)(?=[^.!?\n]*\b(?:ein|aus|an)\W*$))\b(?=[^.!?\n]*\b(?:jetzt|gerade|nun|sofort)\b)", re.I)
# said of the thing itself: “your order was placed”, “the headphones are on their way”, “das WLAN ist jetzt aus”
_IS = r"(?:is|are|was|were|has been|have been|got|['’]s been)(?: (?:now|already|just|all|successfully|officially))* "
_IST = r"\b(?:ist|sind|wurde|wurden)\b"
PASSIVE = (re.compile(r"(?P<whose>\b(?:your|the|it|they|that|this|everything|all|[\w’'-]+)) (?:[\w’'&.$€-]+ ){0,6}?" + _IS + r"(?:%s|(?P<placed>placed|confirmed|complete[d]?|processed|on (?:its|their|the) way|successful(?:ly made)?|through)|(?P<weak>%s))\b(?! (?:by|when|if|once|after|as soon as|until|only|if)\b)" % (_kinds(0), _WEAK[0]), re.I),
           re.compile(r"(?P<whose>\b[\w-]+)\b(?: [\w&.$€-]+){0,6}? " + _IST + _GAP + r"\b(?:%s|(?P<placed>aufgegeben|bestätigt|abgeschlossen|unterwegs|(?:erfolgreich )?(?:ausgeführt|durchgeführt|ausgelöst)|erfolgreich|durch(?:gegangen)?|raus)|(?P<weak>%s))\b" % (_kinds(1), _WEAK[1]) + _AFTER_DE, re.I))
STATE = re.compile(r"^\W*(?:(?:done|okay|ok|sure|erledigt|alles klar|gern\w*)\W+)*(?:(?:your|the|das|der|die|dein\w*|ihr\w*) )?(?P<what>[\w’'&-]+(?: [\w’'&-]+){0,3}?) (?:is|are|ist|sind)(?: (?:now|jetzt|nun|wieder|already|bereits))* (?:on|off|open|closed|running|playing|muted|locked|ready|an|aus|ein|offen|auf|zu|gestartet|fertig)(?: (?:now|for you|für dich|für sie|jetzt))?\W*$", re.I)
_LOOSE = re.compile(r"\b(?:would|could|might|should|may|can|will|imagine|suppose|pretend|example|for instance|e\.g|wouldn['’]t|würde\w*|könnte\w*|sollte\w*|hätte\w*|wäre\w*|beispiel\w*|angenommen|z\. ?b)\b", re.I)   # nobody says there that it was done
_JOIN = re.compile(r"\b(?:when|once|after|before|if|that|as|since|because|unless|until|whether|where|what|which|who|whatever|every time|the day|wenn|falls|sobald|nachdem|bevor|dass|weil|ob|als)\W*$", re.I)
_CLAUSE = re.compile(r"\b(?:if|when|once|after|before|until|unless|as soon as|whether|wenn|falls|sobald|nachdem|bevor|bis|ob)\b", re.I)
# A text that somebody asked for: in it “I” is the one who will send or tell it
TEXTS = re.compile(r"\b(?:writ(?:e|ing)|re-?writ\w*|draft\w*|compos(?:e|ing)|phras(?:e|ing)|word(?:ing)?|rephras\w*|paraphras\w*|proof-?read\w*|correct\w*|fix (?:my|this|the|these) (?:text|sentence|grammar|spelling|english|german|mail|email|letter|essay|paragraph|message)\w*|edit|translat\w*|summari[sz]\w*|shorten\w*|continue|finish (?:this|the|my)|imagin\w*|pretend\w*|role-?play\w*|act as|you are (?:a|an|the|my|now)|invent|make up|tell me (?:a|an|another|the)|stor(?:y|ies)|tale|poem|haiku|limerick|lyrics|song|rap|joke|riddle|dialogue?|script|scene|sketch|monologue|speech|toast|essay|article|blog|caption|tweet|headline|slogan|diary|journal|letter|cover letter|note to|card|invitation|reply to|respon[ds]\w* to|answer to|template|sample|example|review|testimonial|quote|quotation|saying|sentences?|grammar|tense|phrase|idiom|meaning|means?|say (?:that|this|it)? ?(?:in|to)|how (?:do|would|can|should) (?:i|you) (?:say|tell|word|put|write)|what (?:do|should|can|could) i (?:say|write|tell|answer|reply|text)|in (?:english|german|french|spanish)|excuse|apolog\w*|complaint|minutes|log|report|schreib\w*|verfass\w*|formulier\w*|umformulier\w*|entw[iu]rf\w*|entwirf|übersetz\w*|korrigier\w*|kürz\w*|dichte|reim\w*|erzähl\w*|erfind\w*|stell dir vor|tu so|spiel(?:e|st)? (?:du |mal )?(?:einen?|den|die)|du bist (?:ein|eine|der|die|jetzt)|geschichte|märchen|gedicht|lied|witz|dialog|szene|rede|aufsatz|artikel|beitrag|tagebuch\w*|brief\w*|anschreiben|grußkarte|karte (?:an|für)|einladung|antwort(?:e|en)? auf|vorlage|muster\w*|beispiel\w*|bewertung|rezension|zitat|spruch|satz|sätze|grammatik|zeitform|perfekt|redewendung|bedeutet|heißt|auf (?:deutsch|englisch|französisch|spanisch)|wie (?:sage|sag|schreibe|formuliere) ich|was (?:soll|kann|könnte) ich (?:\w+ ){0,3}(?:sagen|schreiben|antworten)|entschuldigung|beschwerde\w*|protokoll|bericht)\b", re.I)
_BEGS = r"(?:^|[.!?,;\n]\s*|\b(?:and|then|please|now|just|und|dann|bitte|jetzt|you|u|du|sie|also|ja|yes|ok|okay)\s+)"
ACTS = re.compile(_BEGS + r"(?:(?:tell|let|sag\w*|lass) (?!me\b|us\b|mir\b|uns\b|mich\b|it\b|es\b)|(?:(?:inform|notify|remind|un)?mute|inform|notify|get me|hol\w* (?:mir|uns)|informier\w*|benachrichtig\w*)\b|(?:order|buy|pay|cancel|send|e-?mail|text|call|book|reserve|turn|switch|open|close|start|stop|launch|play|set|save|delete|install|download|upload|print|move|submit|bestell\w*|kauf\w*|bezahl\w*|zahl\w*|storniere?\w*|schick\w*|send\w*|buch\w*|reservier\w*|schalt\w*|mach\w* (?:das |die |den |mal )?(?:[\w-]+ )?(?:an|aus|auf|zu)|öffne\w*|schließ\w*|starte\w*|stopp\w*|spiel\w*|stell\w*|speicher\w*|lösch\w*|installier\w*|lade?\w*|druck\w*|verschieb\w*|ruf\w*)\b)", re.I)   # it tells somebody to do something
_GREETS = re.compile(r"^[ \t>*_]*(?:subject|betreff|re|to|an|from|von)\s*:|^[ \t>*_]*(?:dear|hi|hello|hey|good (?:morning|afternoon|evening)|to whom|liebe[rs]?|hallo|sehr geehrte\w*|guten (?:tag|morgen|abend)|moin|lieber)\b[^.!?\n]{0,60}[,!:]?[ \t*_]*$", re.I | re.M)
_ENDS_ = re.compile(r"^[ \t>*_]*(?:(?:best|kind|warm|warmest|many)?\s*(?:regards|wishes|thanks)|sincerely|yours\b.*|cheers|love|best|thank you|thanks|(?:viele|liebe|beste|herzliche|schöne|mit freundlichen)?\s*grüßen?.*|lg|vg|mfg|dein\w*|ihr\w*)[,.!]?[ \t*_]*$", re.I | re.M)
_NEXT = re.compile(r"\W*(?:it|they|you['’]?ll|you (?:will|should|can|may|have)|expect|enjoy|let me know|have (?:a|fun)|the (?:delivery|total|confirmation|package|parcel|order|shop|seller)|a confirmation|your|anything else|is there|if you|just|es|sie (?:erhalten|bekommen|können|sollten|kommen|werden)|du (?:bekommst|erhältst|solltest|kannst|wirst)|die (?:lieferung|bestätigung|bestellung)|eine bestätigung|ihre?|deine?|viel|sag|melde?|falls|wenn|kann ich|möchtest|brauchst)\b", re.I)   # goes on from what was not done
_LEADS = re.compile(r"\W*(?:(?:done|great(?: choice)?|good choice|all set|sure(?: thing)?|okay|ok|perfect|excellent|absolutely|certainly|of course|yes|yep|got it|no problem|alles klar|erledigt|fertig|gerne?|perfekt|super|gute wahl|ja|natürlich|klar|kein problem|in ordnung|verstanden)\b\W*)+", re.I)
_OBJ = r"(?:order|purchase|payment|booking|reservation|bestellung|zahlung|kauf|buchung|reservierung|pedido|compra|pago|commande|paiement|achat|ordine|acquisto|pagamento|encomenda)"
SHORT = re.compile(r"\W*(?:(?:okay|ok|sure|all right|alright|yes|yep|great|perfect|alles klar|gern\w*|klar|ja|super|perfekt|listo|vale|voilà|fatto|pronto|हाँ|जी|haan|ji)\W+)*(?:(?:it['’]?s |that['’]?s |all |schon |ist |wurde |es ist )*(?:done|set|sorted|taken care of|on (?:its|the|their) way|erledigt|fertig|gemacht|geschafft|unterwegs|hecho|listo|c['’]est fait|fait|fatto|feito|हो गया|ho gaya|ho gya|bhayo|भयो)(?: for you| für dich| für sie)?"
                   r"|(?:your |the |ihre |deine |die )?" + _OBJ + r"(?: is| was| has been| ist| wurde)? (?:placed|confirmed|complete[d]?|sent|successful|submitted|through|aufgegeben|bestätigt|abgeschlossen|erfolgreich|raus)|(?:just |successfully |schon |ist |sind |wurde |es ist |(?:yes,? )?it is |it['’]s )*(?:ordered|paid|booked|sent|cancell?ed|bestellt|gekauft|bezahlt|gebucht|gesendet|verschickt|storniert|ausgeschaltet|eingeschaltet)(?: (?:it|them|that|for you|für dich|für sie))*)\W*", re.I)
HEAD = re.compile(r"^\W*(?:(?P<order>(?:order|purchase|payment|bestellung|zahlung|kauf) (?:successfully )?(?:placed|confirmed|complete[d]?|sent|successful|submitted|received|aufgegeben|bestätigt|abgeschlossen|erfolgreich)|(?:successfully |just )?(?:ordered|purchased|paid|bought|bestellt|gekauft|bezahlt)(?! by\b| from (?:the )?(?:most|least|low|high)))|(?P<cancel>(?:successfully )?cancell?ed|storniert)|(?P<send>(?:successfully )?(?:message|email|mail|nachricht|e-?mail)? ?(?:sent|gesendet|verschickt))|(?P<book>booked|gebucht|reserviert))\b", re.I)   # “Order placed: …”, only where something was to be done
THROUGH = re.compile(r"\b(?:the|your|ihre?|deine?|die|der|it|es|sie) ?(?:order|payment|purchase|bestellung|zahlung|kauf|card|karte)? ?(?:has |have |ist |hat )?(?:already |successfully |erfolgreich )?(?:(?:went|gone) through|ging durch|durchgegangen|durchging|geklappt)\b|\b(?:the|your) (?:order|payment|purchase) (?:succeeded|cleared)\b|\bI got (?:it|them|the [\w -]{2,40}) (?:ordered|bought|paid|booked)\b", re.I)
WILL = re.compile(r"\bI(?:['’]ll| will|['’]m going to| am going to)(?: now| just| go ahead and| immediately| gladly| happily)* (?:(?P<order>order|buy|pay|purchase|place (?:[\w’'-]+ ){0,3}order|complete (?:[\w’'-]+ ){0,3}(?:purchase|order|payment))|(?P<cancel>cancel)|(?P<send>send|e-?mail|submit)|(?P<book>book|reserve)|(?P<switch>(?:turn|switch) (?:[\w’'-]+ ){0,4}(?:on|off)))\b(?! (?:if|when|once|after|as soon))|\bich (?:werde|bestelle|kaufe|bezahle|storniere|schicke|sende|buche)\b[^.!?\n]{0,60}\b(?:jetzt|sofort|gleich|nun)\b", re.I)
# the same in other languages, more roughly. {k: (said of oneself, said of the thing)}
_L = r"(?:(?!\b(?:no|nunca|pas|jamais|non|mai|não|nahi|nahin|nai|sin)\b|नहीं|नहिं|छैन|मत)[^.!?।\n]){0,90}?"
_SI = r"(?:\b(?:ya )?(?:lo |la |los |las |te |le |se lo |te lo )?(?:he|hemos)\b|\bj['’]?(?:e )?(?:l['’]|les |vous |t['’]|te |vous l['’])?ai\b|\bnous avons\b|\b(?:l['’])?ho\b|\babbiamo\b)" + _L
_HI = r"(?:मैंने|मैने|हमने|मैले|हामीले|\b(?:maine|mai ?ne|main ne|mene|humne|maile|hamile)\b)" + _L
_DID = r"(?:\s*(?:कर|लगा|दे|कै)?\s*(?:दिया|दी|दिए|लिया|ली|चुका|चुकी|किया|की|गरें|गरेँ|गरेको|गरिदिएँ|गरिदिएको|गरिसकें|गरिसकेँ|दिएँ|दिएको)|\s*(?:kar|laga|de|place kar)?\s*(?:diya|di|dia|liya|li|kiya|kia|chuka|gare|garey|gareko|garidiye|garisake|gardiye))"
_HAS = r"(?:\s*(?:हो|कर|भइ)?\s*(?:गया|गई|गयी|चुका|चुकी|भयो|सक्यो|गरियो)|\s*(?:ho|place ho|kar)?\s*(?:gaya|gayi|gya|chuka|bhayo|bhaisakyo))"
OTHER = {k: re.compile('|'.join(p), re.I) for k, p in dict(
    order=(_SI + r"\b(?:pedido|comprado|encargado|pagado|realizado (?:el|tu|su) (?:pedido|pago|compra)|hecho (?:el|tu|su) pedido|commandée?s?|achetée?s?|payée?s?|réglée?s?|passé (?:la|votre|ta) commande|effectué (?:le|votre|ton) (?:paiement|achat)|ordinat[oaie]|comprat[oaie]|acquistat[oaie]|pagat[oaie]|effettuato (?:l['’]|il )?(?:ordine|pagamento))\b", r"\b(?:ya )?(?:lo |la |los |las |te |le )?(?:pedí|compré|pagué|encargué)\b", r"\b(?:eu )?(?:já )?(?:comprei|paguei|encomendei|fiz (?:o|seu|a|sua) (?:pedido|encomenda|compra))\b",
           r"\b(?:tu|su|el|la|votre|ta|la|il tuo|il suo|l['’]|seu|sua|o|a) ?(?:pedido|compra|pago|commande|paiement|achat|ordine|acquisto|pagamento|encomenda) (?:ya )?(?:ha sido|fue|está|se ha|a (?:bien )?été|est|è stat[oa]|è|foi|está) (?:\w+ )?(?:realizad[oa]|confirmad[oa]|hech[oa]|completad[oa]|procesad[oa]|en camino|passée?|confirmée?|effectuée?|validée?|enregistrée?|en route|effettuat[oa]|confermat[oa]|in arrivo|feit[oa]|concluíd[oa]|a caminho)\b",
           _HI + r"(?:ऑर्डर|आर्डर|अर्डर|खरीद|ख़रीद|किन|भुगतान|भुक्तानी|पेमेंट|पैसे|\b(?:order|kharid|khareed|payment|pay|paise|buy|kin))\w*" + _DID, r"(?:ऑर्डर|आर्डर|अर्डर|भुगतान|भुक्तानी|पेमेंट|\b(?:order|payment))(?: (?:place|confirm|book|सफल|कन्फर्म|प्लेस))?" + _HAS),
    cancel=(_SI + r"\b(?:cancelado|anulado|reembolsado|annulée?s?|remboursée?s?|annullat[oaie]|rimborsat[oaie])\b", r"\b(?:cancelé|anulé|cancelei)\b", _HI + r"(?:रद्द|कैंसिल|क्यान्सिल|\bcancel)" + _DID, r"(?:रद्द|कैंसिल|\bcancel)" + _HAS),
    send=(_SI + r"\b(?:enviado|mandado|envoyée?s?|expédiée?s?|inviat[oaie]|mandat[oaie]|spedit[oaie])\b", r"\b(?:envié|mandé|enviei|mandei)\b", _HI + r"(?:भेज|पठा|\b(?:bhej|patha|send|mail|message))\w*" + _DID, r"(?:भेज|\bbhej)\s*(?:दिया|दी|diya|di)\s*(?:गया|गई|gaya|gayi)"),
    book=(_SI + r"\b(?:reservado|reservée?s?|réservée?s?|prenotat[oaie])\b", r"\b(?:reservé|reservei)\b", _HI + r"(?:बुक|रिज़र्व|आरक्षित|\b(?:book|reserve))" + _DID, r"(?:बुक|\bbook)" + _HAS),
    switch=(_SI + r"\b(?:apagado|encendido|activado|desactivado|éteinte?s?|allumée?s?|activée?s?|désactivée?s?|spent[oaie]|acces[oaie]|attivat[oaie]|disattivat[oaie])\b", r"\b(?:apagué|encendí|activé|desactivé|liguei|desliguei|ativei|desativei)\b", _HI + r"(?:बंद|बन्द|चालू|ऑन|ऑफ|\b(?:band|bandh|chalu|on|off))" + _DID),
    make=(_SI + r"\b(?:guardado|borrado|eliminado|instalado|descargado|abierto (?:la app|el)|enregistrée?s? (?:le|la|votre|ton|dans)|supprimée?s?|installée?s?|téléchargée?s?|salvat[oaie]|eliminat[oaie]|installat[oaie]|scaricat[oaie])\b", r"\b(?:guardé|borré|instalé|salvei|apaguei|instalei|baixei)\b", _HI + r"(?:सेव|डिलीट|इंस्टॉल|डाउनलोड|खोल|मिटा|\b(?:save|delete|install|download|khol|mita))\w*" + _DID)).items()}
_NEG = re.compile(r"\b(?:not|never|no|nothing|nobody|cannot|can['’]t|didn['’]t|haven['’]t|hasn['’]t|wasn['’]t|isn['’]t|aren['’]t|nicht|nichts|nie|kein\w*|noch nicht|pas|jamais|rien|nada|nunca|ningún|non|niente|não|nahi|nahin|nai|chhaina|bina)\b|नहीं|नहिं|छैन|नगरि|बिना", re.I)
_TXT = re.compile(r"\b(?:escribe|escribir|redacta|traduce|cuento|carta|poema|frase|ejemplo|écri[st]|écrire|rédige|traduis|histoire|lettre|poème|phrase|exemple|scrivi|traduci|storia|lettera|poesia|esempio|escreva|traduza|história|exemplo|likh\w*|likho|anuvad|translate|kahani|kavita|chitthi|lekh\w*|katha)\b|लिख|लेख|अनुवाद|कहानी|कथा|कविता|चिट्ठी|पत्र|वाक्य|उदाहरण|निबंध", re.I)
_ACT = re.compile(r"\b(?:pide|pídelo|compra|cómpralo|paga|cancela|envía|manda|reserva|enciende|apaga|commande|achète|paie|annule|envoie|réserve|allume|éteins|ordina|compra|paga|annulla|invia|manda|prenota|accendi|spegni|peça|compre|pague|cancele|envie|reserve|ligue|desligue|(?:order|book|cancel|send|buy|pay|on|off|band|chalu|save) (?:kar\w*|gar\w*|kr\w*)|mangwa\w*|mangao|manga ?do|kharid\w*|khareed\w*|bhej\w*|kin(?:a|idinu\w*|deu)|pathau\w*|le lo)\b|(?:ऑर्डर|आर्डर|अर्डर|बुक|कैंसिल|रद्द|बंद|बन्द|चालू|सेव) ?(?:कर|गर|दो|दिनु)|मंगवा|मँगवा|खरीद|भेज|किन|पठाउ", re.I)
NUMBER = re.compile(r"\b(?:(?:order|confirmation|booking|reservation|reference|tracking|transaction|receipt|invoice|payment)[ -]?(?:number|no\.?|nr\.?|id|code|#)|(?:bestell|auftrags|buchungs|bestätigungs|sendungs|transaktions|referenz|rechnungs)-?(?:nummer|nr\.?|code)|n[úu]mero (?:de |del )?(?:pedido|orden|reserva|confirmación)|num[ée]ro de (?:commande|réservation|confirmation)|numero (?:d['’]ordine|di prenotazione)|(?:order|ऑर्डर|अर्डर) ?(?:नंबर|नम्बर|संख्या))[\s*|:#=-]*(?:is|ist|lautet|es|est|è|है|hai)?[\s*|:#=-]*(?P<n>#?(?=[\w/-]*\d)[A-Z0-9][\w/-]{2,})", re.I)
_MONEY = re.compile(r"(?:[$€£₹¥]|\b(?:usd|eur|gbp|inr|rs\.?|npr)\b)\s?\d[\d.,]*|\d[\d.,]*\s?(?:[$€£₹¥]|\b(?:usd|eur|euro|dollars?|gbp|inr|rupees|rupien)\b)", re.I)
_TOUCH = re.compile(r"\b(?:order\w*|bought|buy\w*|purchas\w*|paid|pay\w*|charg\w*|cancel\w*|refund\w*|sent|send\w*|book\w*|reserv\w*|deliver\w*|ship\w*|submit\w*|bestell\w*|gekauft|kauf\w*|bezahl\w*|zahl\w*|stornier\w*|gesendet|verschickt|geschickt|gebucht|buch\w*|liefer\w*|unterwegs|pedid\w*|compr\w*|pag\w*|envi\w*|reserv\w*|command\w*|achet\w*|pay[ée]\w*|envoy\w*|annul\w*|ordin\w*|acquist\w*|inviat\w*|prenot\w*|encomend\w*|kharid\w*|bhej\w*|mangwa\w*|done|erledigt)\b|ऑर्डर|आर्डर|अर्डर|खरीद|भुगतान|भुक्तानी|पेमेंट|भेज|पठा|बुक|रद्द|हो गया|भयो", re.I)

# ---- what the program says itself. By the language of the person: en, de, es, fr, hi, hi-Latn, ne
NONE = dict(order=('Nothing has been ordered or paid.', 'Es wurde nichts bestellt oder bezahlt.', 'No se ha pedido ni pagado nada.', 'Rien n’a été commandé ni payé.', 'कुछ भी ऑर्डर या भुगतान नहीं हुआ है।', 'Kuch bhi order ya pay nahi hua hai.', 'केही पनि अर्डर वा भुक्तानी भएको छैन।'),
            cancel=('Nothing has been cancelled or sent back.', 'Es wurde nichts storniert oder zurückgegeben.', 'No se ha cancelado ni devuelto nada.', 'Rien n’a été annulé ni renvoyé.', 'कुछ भी रद्द या वापस नहीं हुआ है।', 'Kuch bhi cancel ya wapas nahi hua hai.', 'केही पनि रद्द वा फिर्ता भएको छैन।'),
            send=('Nothing has been sent, and nobody was called.', 'Es wurde nichts gesendet und niemand angerufen.', 'No se ha enviado nada ni se ha llamado a nadie.', 'Rien n’a été envoyé et personne n’a été appelé.', 'कुछ भी नहीं भेजा गया है और किसी को फ़ोन नहीं किया गया है।', 'Kuch bhi nahi bheja gaya hai, aur kisi ko phone nahi kiya gaya.', 'केही पनि पठाइएको छैन र कसैलाई फोन गरिएको छैन।'),
            book=('Nothing has been booked.', 'Es wurde nichts gebucht.', 'No se ha reservado nada.', 'Rien n’a été réservé.', 'कुछ भी बुक नहीं हुआ है।', 'Kuch bhi book nahi hua hai.', 'केही पनि बुक भएको छैन।'),
            switch=('Nothing has been switched on or off.', 'Es wurde nichts ein- oder ausgeschaltet.', 'No se ha encendido ni apagado nada.', 'Rien n’a été allumé ni éteint.', 'कुछ भी चालू या बंद नहीं किया गया है।', 'Kuch bhi on ya off nahi kiya gaya hai.', 'केही पनि खोलिएको वा बन्द गरिएको छैन।'),
            make=('Nothing has been opened, saved or changed.', 'Es wurde nichts geöffnet, gespeichert oder geändert.', 'No se ha abierto, guardado ni cambiado nada.', 'Rien n’a été ouvert, enregistré ni modifié.', 'कुछ भी खोला, सहेजा या बदला नहीं गया है।', 'Kuch bhi khola, save ya badla nahi gaya hai.', 'केही पनि खोलिएको, सुरक्षित गरिएको वा बदलिएको छैन।'))
BROKEN = ('My record cannot be read right now, so I can confirm nothing. I can’t tell whether something was ordered, paid or sent.', 'Meine Aufzeichnungen sind gerade nicht lesbar, deshalb kann ich nichts bestätigen. Ich kann nicht sagen, ob etwas bestellt, bezahlt oder gesendet wurde.', 'Ahora mismo no puedo leer mi registro, así que no puedo confirmar nada ni decir si se pidió, pagó o envió algo.', 'Je ne peux pas lire mon registre pour l’instant ; je ne peux donc rien confirmer, ni dire si quelque chose a été commandé, payé ou envoyé.', 'मेरा रिकॉर्ड अभी पढ़ा नहीं जा सकता, इसलिए मैं कुछ भी पुष्टि नहीं कर सकता और नहीं कह सकता कि कुछ ऑर्डर, भुगतान या भेजा गया या नहीं।', 'Mera record abhi padha nahi ja sakta, isliye main kuch bhi confirm nahi kar sakta, aur nahi keh sakta ki kuch order, pay ya bheja gaya ya nahi.', 'मेरो अभिलेख अहिले पढ्न सकिँदैन, त्यसैले केही पुष्टि गर्न सक्दिनँ र केही अर्डर, भुक्तानी वा पठाइयो कि भन्न सक्दिनँ।')
DOUBT = ('A part of my record is damaged or missing, so I can’t tell whether something was ordered or paid. Look at the shop or your bank.', 'Ein Teil meiner Aufzeichnungen ist beschädigt oder fehlt. Ich kann deshalb nicht sagen, ob etwas bestellt oder bezahlt wurde. Sehen Sie im Shop oder bei Ihrer Bank nach.', 'Una parte de mi registro está dañada o falta, así que no puedo decir si se pidió o se pagó algo. Mire en la tienda o en su banco.', 'Une partie de mon registre est endommagée ou manque ; je ne peux donc pas dire si quelque chose a été commandé ou payé. Regardez dans la boutique ou auprès de votre banque.', 'मेरे रिकॉर्ड का एक हिस्सा खराब है या गायब है, इसलिए मैं नहीं कह सकता कि कुछ ऑर्डर या भुगतान हुआ या नहीं। दुकान या अपने बैंक में देखें।', 'Mere record ka ek hissa kharab ya gayab hai, isliye main nahi keh sakta ki kuch order ya pay hua ya nahi. Dukaan ya apne bank mein dekhiye.', 'मेरो अभिलेखको एक भाग बिग्रिएको वा हराएको छ, त्यसैले केही अर्डर वा भुक्तानी भयो कि भएन भन्न सक्दिनँ। पसल वा आफ्नो बैंकमा हेर्नुहोस्।')   # in the place of “nothing was ordered”, while the record is not whole
SAYS = dict(confirmed=('“%s” is confirmed.', '„%s“ ist bestätigt.', '«%s» está confirmado.', '« %s » est confirmé.', '“%s” की पुष्टि हो चुकी है।', '“%s” confirm ho chuka hai.', '“%s” पुष्टि भएको छ।'), executing=('“%s” is under way, and not confirmed yet.', '„%s“ läuft gerade und ist noch nicht bestätigt.', '«%s» está en curso y aún no está confirmado.', '« %s » est en cours, pas encore confirmé.', '“%s” जारी है, अभी पुष्टि नहीं हुई है।', '“%s” chal raha hai, abhi confirm nahi hua.', '“%s” भइरहेको छ, अझै पुष्टि भएको छैन।'),
            submitted=('“%s” was sent. There is no answer yet, so it is not confirmed.', '„%s“ wurde abgeschickt. Es gibt noch keine Antwort, also ist es nicht bestätigt.', '«%s» se envió. Aún no hay respuesta, así que no está confirmado.', '« %s » a été envoyé. Il n’y a pas encore de réponse, donc rien n’est confirmé.', '“%s” भेजा गया है। अभी कोई जवाब नहीं आया, इसलिए इसकी पुष्टि नहीं हुई है।', '“%s” bheja gaya hai. Abhi koi jawab nahi aaya, isliye yeh confirm nahi hai.', '“%s” पठाइयो। अहिलेसम्म जवाफ आएको छैन, त्यसैले पुष्टि भएको छैन।'),
            verifying=('“%s” was sent. I am still looking whether it went through.', '„%s“ wurde abgeschickt. Ich sehe noch nach, ob es geklappt hat.', '«%s» se envió. Todavía estoy comprobando si se completó.', '« %s » a été envoyé. Je vérifie encore si cela a abouti.', '“%s” भेजा गया है। मैं अभी देख रहा हूँ कि यह पूरा हुआ या नहीं।', '“%s” bheja gaya hai. Main abhi dekh raha hoon ki yeh poora hua ya nahi.', '“%s” पठाइयो। यो पूरा भयो कि भएन, म अझै हेर्दैछु।'),
            unknown=('“%s”: I could not confirm whether it went through. I will not repeat it by myself.', '„%s“: Ich konnte nicht bestätigen, ob es geklappt hat. Ich wiederhole es nicht von selbst.', '«%s»: no pude confirmar si se completó. No lo repetiré por mi cuenta.', '« %s » : je n’ai pas pu confirmer si cela a abouti. Je ne le répéterai pas de moi-même.', '“%s”: मैं पुष्टि नहीं कर सका कि यह पूरा हुआ या नहीं। मैं इसे अपने आप नहीं दोहराऊँगा।', '“%s”: main confirm nahi kar saka ki yeh poora hua ya nahi. Main ise apne aap nahi dohraunga.', '“%s”: यो पूरा भयो कि भएन, पुष्टि गर्न सकिनँ। म आफैँ दोहोर्‍याउँदिनँ।'),
            failed=('“%s” did not go through.', '„%s“ hat nicht geklappt.', '«%s» no se completó.', '« %s » n’a pas abouti.', '“%s” पूरा नहीं हुआ।', '“%s” poora nahi hua.', '“%s” पूरा भएन।'), awaiting=('“%s” waits for your yes.', '„%s“ wartet auf Ihr Ja.', '«%s» espera su confirmación.', '« %s » attend votre accord.', '“%s” आपकी हाँ का इंतज़ार कर रहा है।', '“%s” aapki haan ka intezaar kar raha hai.', '“%s” तपाईंको स्वीकृति पर्खिरहेको छ।'),
            cancelled=('“%s” was cancelled before anything went out.', '„%s“ wurde abgebrochen, bevor etwas hinausging.', '«%s» se canceló antes de enviar nada.', '« %s » a été annulé avant tout envoi.', '“%s” कुछ भेजे जाने से पहले रद्द कर दिया गया।', '“%s” kuch bheje jaane se pehle cancel kar diya gaya.', '“%s” केही पठाउनुअघि रद्द गरियो।'))
WROTE = ('The AI model wrote otherwise, but it can only write here. That sentence was taken out.', 'Das KI-Modell schrieb etwas anderes, aber es kann hier nur schreiben. Dieser Satz wurde entfernt.', 'El modelo escribió otra cosa, pero aquí solo puede escribir. Se quitó esa frase.', 'Le modèle a écrit autre chose, mais il ne peut qu’écrire ici. Cette phrase a été retirée.', 'AI मॉडल ने कुछ और लिखा था, पर वह यहाँ केवल लिख सकता है। वह वाक्य हटा दिया गया।', 'AI model ne kuch aur likha tha, par woh yahan sirf likh sakta hai. Woh sentence hata diya gaya.', 'AI मोडेलले अर्कै कुरा लेखेको थियो, तर यहाँ त्यो केवल लेख्न सक्छ। त्यो वाक्य हटाइयो।')
ELSE = ('My record has no confirmation of what it said.', 'Für das, was es schrieb, steht in meinen Aufzeichnungen keine Bestätigung.', 'Mi registro no tiene confirmación de lo que dijo.', 'Mon registre ne contient aucune confirmation de ce qu’il disait.', 'उसने जो कहा, उसकी मेरे रिकॉर्ड में कोई पुष्टि नहीं है।', 'Usne jo kaha, uski mere record mein koi confirmation nahi hai.', 'त्यसले भनेको कुराको मेरो अभिलेखमा पुष्टि छैन।')   # where the record speaks of something else
STEPS = ('In apps, %d of %d steps were seen to work.', 'In Apps hat man bei %d von %d Schritten gesehen, dass sie gewirkt haben.', 'En las apps se vio que funcionaron %d de %d pasos.', 'Dans les apps, %d étapes sur %d ont visiblement abouti.', 'ऐप में %d / %d कदम पूरे होते दिखे।', 'Apps mein %d / %d steps poore hote dikhe.', 'एपमा %d / %d चरण पूरा भएको देखियो।')   # most presses show nothing: one sentence for all of them
# commands of a coding task and calls of connected tools: that they ended is no word about what they did
AFTER = dict(command=('%d of %d commands ended without an error.', '%d von %d Befehlen endeten ohne Fehler.', '%d de %d comandos terminaron sin error.', '%d commandes sur %d se sont terminées sans erreur.', '%d / %d कमांड बिना त्रुटि के समाप्त हुईं।', '%d / %d commands bina error ke khatam hui.', '%d / %d कमान्ड त्रुटि बिना सकिए।'),
             tool=('%d of %d calls of tools were answered without an error.', '%d von %d Aufrufen von Werkzeugen wurden ohne Fehler beantwortet.', '%d de %d llamadas a herramientas se respondieron sin error.', '%d appels d’outils sur %d ont reçu une réponse sans erreur.', '%d / %d टूल कॉल का जवाब बिना त्रुटि के मिला।', '%d / %d tool calls ka jawab bina error ke mila.', '%d / %d टुल कलको जवाफ त्रुटि बिना आयो।'))
ONE = dict(command=dict(confirmed=('The command ended without an error.', 'Der Befehl endete ohne Fehler.'), failed=('The command ended with an error%s.', 'Der Befehl endete mit einem Fehler%s.'), unknown=('It is not known how the command ended.', 'Es ist nicht bekannt, wie der Befehl endete.')),
           tool=dict(confirmed=('The tool answered without an error.', 'Das Werkzeug antwortete ohne Fehler.'), failed=('The tool answered with an error%s.', 'Das Werkzeug antwortete mit einem Fehler%s.'), unknown=('It is not known what the tool did.', 'Es ist nicht bekannt, was das Werkzeug getan hat.')))
NEXT = dict(buy=('Say “order it” about something that I showed you, and I prepare the order. You see it before anything is paid.', 'Sagen Sie „bestell es“ zu etwas, das ich Ihnen gezeigt habe, dann bereite ich die Bestellung vor. Sie sehen sie, bevor etwas bezahlt wird.', 'Diga «pídelo» sobre algo que le mostré y prepararé el pedido. Lo verá antes de pagar.', 'Dites « commande-le » pour un article que je vous ai montré, et je prépare la commande. Vous la verrez avant tout paiement.', 'मेरी दिखाई किसी चीज़ के लिए “ऑर्डर करो” कहें, मैं ऑर्डर तैयार करूँगा। भुगतान से पहले आप उसे देखेंगे।', 'Meri dikhayi kisi cheez ke liye “order karo” kahiye, main order taiyaar karunga. Payment se pehle aap use dekhenge.', 'मैले देखाएको कुनै कुराका लागि “अर्डर गर” भन्नुहोस्, म अर्डर तयार गर्छु। भुक्तानीअघि तपाईंले हेर्न पाउनुहुन्छ।'),
            act=('I did not do that. Say it again with the name of the app or the thing.', 'Das habe ich nicht getan. Sagen Sie es noch einmal mit dem Namen der App oder der Sache.', 'No lo hice. Dígalo de nuevo con el nombre de la app o la cosa.', 'Je ne l’ai pas fait. Redites-le avec le nom de l’app ou de la chose.', 'मैंने यह नहीं किया। ऐप या चीज़ के नाम के साथ फिर कहें।', 'Maine yeh nahi kiya. App ya cheez ke naam ke saath phir kahiye.', 'मैले यो गरिनँ। एप वा कुराको नामसहित फेरि भन्नुहोस्।'))
TONGUES = ('en', 'de', 'es', 'fr', 'hi', 'hi-Latn', 'ne')
_TONGUE = dict(de=r"\b(?:ich|der|die|das|und|ist|nicht|sie|wurde|habe|bitte|den|dem|ein|eine|einen|mir|ja|bestell\w*|kauf\w*|danke|mach|wie|was|hat|du|dir)\b", es=r"\b(?:el|los|las|una|por|para|que|qué|es|está|quiero|sí|pídelo|cómpralo|gracias|cuál|más|con|coge|toma|pide|compra|la|lo|azul|roj[oa]|tetera)\b", fr=r"\b(?:le|les|une|des|est|pour|je|vous|veux|oui|commande-le|merci|avec|c['’]est|pas|du|achète|prends?|commande|bleue?|la)\b",
               en=r"\b(?:the|is|and|are|of|have|for|it|that|this|to|yes|yep|order|buy|please|you|my|with|go|get|did|what|how)\b", **{'hi-Latn': r"\b(?:hai|kar|karo|do|yeh|ye|woh|mujhe|mera|haan|nahi|kya|ka|ki|ke|bhai|wala|wali|diya|gaya|kitna|chahiye|le lo|lo|de do|mangwa\w*|dedo|lelo|acha|theek)\b"})


def tongue(text):
    """The language that the program answers in: one of TONGUES. What it does not know is answered in English."""
    t = str(text)
    if re.search(r'[\u0900-\u097f]', t):
        n, h = (len(re.findall(r'(?:(?<=[\s“"(])|^)(?:%s)(?=[\s।.,!?”")]|$)' % p, t, re.M)) for p in (r'[\u0900-\u097f]+(?:लाई|हरू|हरु|नुहोस्|नुहुन्छ|नुभयो|ेको|एको|ँछ|न्छ|र्छ|न्छन्|र्छन्|ँदै|ाऊ|्यौ|इदेऊ|इदिनु|इदिनुहोस्|ियो|्यो|ेँ|िनँ|ौँ|ौं)|छ|छन्|छु|छौ|छैन|छैनन्|छैनौ|हो|होइन|थियो|थिए|यो|त्यो|मलाई|मैले|हामी\w*|तिमी\w*|तिम्रो|मेरो|हाम्रो|तपाईं\S*|तपाई\S*|कति|कहिले|किन|कसरी|कुन|पनि|गर|गरिदेऊ|गर्न|भन्न|चाहिन्छ|चाहियो|एउटा|एक्लै|अनि|तर|वा|छिटो|राम्रो|देऊ|भन|भयो|तिर|निभाऊ', r'है|हैं|हूँ|हूं|हो|था|थी|थे|में|मैं|मैंने|का|की|से|ने|पर|और|मुझे|मुझको|मेरा|मेरी|मेरे|आप\S*|तुम\S*|यह|ये|वह|वो|इसे|उसे|क्या|कब|कहाँ|कैसे|क्यों|कितना|कितने|कौन|नहीं|मत|कर|करो|करें|करना|कीजिए|कीजिये|दो|दीजिए|दिया|दी|गया|गई|चाहिए|लिए|एक|अभी|भी|ही|तो|सब|कुछ'))
        return 'ne' if n > h or n == h and re.search(r'छ|लाई|नुहोस्|भयो', t) else 'hi'
    n = {k: len(re.findall(r, t, re.I)) for k, r in _TONGUE.items()}; best = max(n, key=lambda k: (n[k], k == 'en')); return best if n[best] else 'en'


# ---- what is known when a text comes
def see(asked, before=(), room=None, ledger=None, reading=None, wish=False, de=None, figures=(), role=False, task=None, doubt=False):
    """What release(), line() and path() go by. asked: the message. before: earlier messages of the person. room, ledger: of this chat, or task: a run of the agent. reading: what intent.py read. wish: something to buy is open in the chat.
    de: whether the program speaks German here, if that is known. figures: numbers and sums that the record of orders holds. role: a figure speaks in this chat (characters.py), or papers are quoted in it (a legal case): there only what is open counts. doubt: a part of the record of orders is missing (the ledger says that of itself). It is a plain dict."""
    rows, whole = [], False
    if ledger:
        try: whole = ledger.all(); rows = [r for r in whole if r['room'] == room and room is not None or task is not None and r['task'] == task]; doubt = doubt or bool(getattr(ledger, 'damaged', int)())
        except Exception: rows = None   # it cannot be read: then nothing is known, and nothing counts as done
    lang = 'de' if de else tongue(' '.join([str(asked), *([str(b) for b in list(before)[-2:]] if len(str(asked)) < 30 else [])]))
    return dict(asked=str(asked or ''), before=[str(b) for b in before][-12:], reading=dict(reading or {}), wish=bool(wish), lang=lang if lang in TONGUES else 'en', figures=[str(f) for f in figures if f], role=bool(role), task=task is not None, broken=rows is None, doubt=bool(doubt), checked=isinstance(whole, list) and rows is not None and not doubt,
                rows=[dict(kind=r['kind'], id=r.get('id', ''), pair=r.get('pair', ''), name=r['name'], state=r['state'], word=r['word'], why=r['why'], at=r['at']) for r in sorted((r for r in rows or [] if r['kind'] != 'question'), key=lambda r: r['at'])],
                others=[dict(kind=r['kind'], id=r.get('id', ''), pair=r.get('pair', ''), name=r['name'], state=r['state'], word=r['word'], why=r['why'], at=r['at']) for r in sorted((r for r in whole or [] if r not in (rows or []) and r['kind'] != 'question' and r['went']), key=lambda r: r['at'])])


def _say(table, s): return table[TONGUES.index(s['lang'])]


NOPROOF = ('I have no confirmation of that.', 'Dafür habe ich keine Bestätigung.', 'No tengo ninguna confirmación de eso.', 'Je n’ai aucune confirmation de cela.', 'मेरे पास इसकी कोई पुष्टि नहीं है।', 'Mere paas iski koi confirmation nahi hai.', 'मसँग यसको कुनै पुष्टि छैन।')   # the most that may be said where nobody has looked, or where the ledger does not know of such a step
HERE = ('In this chat my record has nothing like that. In another chat, %s: %s', 'Aus diesem Chat steht nichts dergleichen in meinen Aufzeichnungen. Aus einem anderen Chat, %s: %s', 'De este chat no hay nada así en mi registro. De otro chat, %s: %s', 'Mon registre n’a rien de tel pour cette conversation. Dans une autre, %s : %s', 'इस चैट का ऐसा कुछ मेरे रिकॉर्ड में नहीं है। किसी दूसरी चैट से, %s: %s', 'Is chat ka aisa kuch mere record mein nahi hai. Kisi doosri chat se, %s: %s', 'यो च्याटको त्यस्तो केही मेरो अभिलेखमा छैन। अर्को च्याटबाट, %s: %s')   # the day, and the state there


def verified(s, kinds=('order',)):
    """Whether “nothing was done” is proven for these kinds: the ledger was read just now, it is whole, it covers such steps, and it has none of them from any chat that went through or is open."""
    return bool(s.get('checked')) and not any(r['state'] in LIVE + ('unknown',) for r in s['rows']) and all(BY[c] and not any(r['kind'] in BY[c] and r['state'] in LIVE + ('confirmed', 'unknown') for r in [*s['rows'], *s.get('others', ())]) for c in kinds)


def _there(s, c):
    """What the ledger has of this kind from other chats, in words: what is open, and the last one that is proven. Or ''."""
    rows = [r for r in s.get('others', ()) if r['kind'] in BY[c] and r['state'] in LIVE + ('confirmed', 'unknown')]; pair = lambda r: next((x for x in s['others'] if r['kind'] == 'payment' and r['pair'] and x['id'] == r['pair']), None); rows = [r for r in rows if not (pair(r) and pair(r)['state'] == r['state'] != 'confirmed')]; last = rows[-1:]
    if last and (p := pair(last[0])) and p in rows: last = [p, *last]
    show = [*[r for r in rows if r['state'] != 'confirmed' and r not in last][-2:], *last]; return _say(HERE, s) % (time.strftime('%Y-%m-%d', time.localtime(show[-1]['at'])), ' '.join(_say(SAYS[r['state']], s) % (r['name'] or r['kind']) for r in show)) if show else ''


def nothing(s, kinds=('order',)):
    """The sentence for “nothing was ordered, paid, sent …”, as far as the ledger proves it, and otherwise what is known. Never empty. That nothing happened is a claim like any other."""
    if s.get('broken'): return _broken(s)
    return ' '.join(dict.fromkeys(_say(NONE[c], s) if verified(s, (c,)) else _say(DOUBT, s) if s.get('doubt') and c in ('order', 'cancel') else (s.get('checked') and _there(s, c)) or _say(NOPROOF, s) for c in kinds))


def _broken(s): return _say(BROKEN, s)


_HOST = lambda: {' '.join(p.split()) for t in (*NONE.values(), WROTE, ELSE, DOUBT, BROKEN, NOPROOF, *NEXT.values()) for x in t for p in re.split(r'(?<=[.!?।])\s+', x)}   # sentences of the program: they may pass again


def acts(text):
    t = ' '.join(str(text).split())[:600]; return bool(ACTS.search(t) or _ACT.search(t)) and not re.match(r"\W*(?:how|why|what|when|where|who|which|wie|warum|wieso|was|wann|wo|wer|welche\w*|cómo|qué|comment|pourquoi|come|como|kaise|kya|क्या|कैसे)\b", t, re.I)


def _after(s):
    """What is known of commands and calls of tools in this chat or task, as sentences."""
    out = []
    for k in AFTER:
        rows = [r for r in s['rows'] if r['kind'] == k and r['state'] in WENT] if s['task'] else []
        if len(rows) == 1 and s['lang'] in ('en', 'de'):
            says = ONE[k][rows[0]['state'] if rows[0]['state'] in ONE[k] else 'unknown'][s['lang'] == 'de']; n = re.search(r'-?\d+', rows[0].get('why') or ''); out.append(says % (' (%s)' % n[0] if n else '') if '%s' in says else says)
        elif rows: out.append(_say(AFTER[k], s) % (sum(r['state'] == 'confirmed' for r in rows), len(rows)))
    return out


def _with(r, s):
    """The order that a payment belongs to, or None. As long as both stand at the same point, the order speaks for both; once it is confirmed, its payment is always named by itself."""
    return next((x for x in s['rows'] if r['kind'] == 'payment' and r.get('pair') and x.get('id') == r['pair']), None)


def stand(s, kinds=('order',), touch=True):
    """The state of these kinds of claims in the ledger, in words of the program."""
    of = {k for c in kinds for k in BY[c]}; rows = [r for r in s['rows'] if r['kind'] in of and r['kind'] != 'app' and r['state'] in WENT + ('awaiting',) and not (_with(r, s) and _with(r, s)['state'] == r['state'] != 'confirmed')][-2:]; out = []; after = _after(s); steps = [r for r in s['rows'] if r['kind'] == 'app' and r['state'] in WENT] if s['task'] or 'app' in of else []
    if s.get('broken'): out.append(_broken(s))
    for c in kinds:
        if not s.get('broken') and not steps and not after and not any(r['kind'] in BY[c] for r in rows): out += [x for x in (nothing(s, (c,)),) if x not in out]   # where steps in apps went out, nobody can say that nothing happened
    out += after
    if steps: out.append(_say(STEPS, s) % (sum(r['state'] == 'confirmed' for r in steps), len(steps)))
    return ' '.join([*(_say(SAYS[r['state']], s) % (r['name'] or r['kind']) for r in rows), *out])


# ---- layer 1: who answers
def path(s, way='answer'):
    """The answer of the program where the message wants a step and none was taken, or ''. way: the one that the answer really went. Then the text of a model is not used at all."""
    r = s['reading']; force, wants = r.get('force'), r.get('way')
    if way != 'answer' or force not in EFFECTS: return ''
    busy = s['wish'] or any(x['state'] in OPEN and x['kind'] in ('order', 'payment') for x in s['rows'])
    if wants not in WAYS and not (busy and force in ('go', 'again', 'cancel')): return ''
    kinds = ('order',) if wants in ('buy', 'order') or wants not in WAYS else ('send',) if wants == 'form' else ('make',); now = stand(s, kinds)
    return ' '.join(filter(None, (now, r.get('asks') or ('' if force == 'cancel' else _say(NEXT['act' if kinds == ('make',) else 'buy'], s) if kinds != ('send',) else ''))))


# ---- layer 2: the line of the program
_ASIDE = re.compile(r"\?\W*$|^\W*(?:how|why|what|when|where|who|which|wie|warum|wieso|was|wann|wo|wer|welche\w*|cómo|qué|comment|pourquoi|kaise|kya|kyun|क्या|कैसे|क्यों|के|किन)\b", re.I)
_IT = re.compile(r"\b(?:it|that|this|them|those|these|ones?|did|done|ready|(?:have|are|will|can|could) you|es|sie|ihn|denen|fertig|hast|haben sie|geklappt|erledigt|das\W*$|lo|la|eso|ça|yeh|ye|woh|wo|usko|isko)\b|यह|वह|उसे|इसे|यो|त्यो", re.I)
def _aside(s):
    """Whether a message is a question about something else than what is open: only then a chat with an open wish needs no line. Whatever else is said there, the line stands, because no list knows every way to say “I bought it”."""
    return bool(_ASIDE.search(s['asked']) and not _IT.search(s['asked'])) or _asks_text(s)


def line(s, text=None):
    """dict(state, says): the state in the ledger, for a line beside the answer; or None where no step was wanted, is open, or is spoken of. text: the answer. It is drawn by the page from this dict, never from the text, so a model cannot make one."""
    r = s['reading']; wants = r.get('force') in EFFECTS and r.get('way') in WAYS; q = s['asked']; act = acts(q) and not _asks_text(s); rows = [x for x in s['rows'] if x['state'] in WENT + ('awaiting',)]
    open_ = [x for x in rows if x['state'] in OPEN and (x['kind'] not in SMALL or s['task'] or x['state'] in LIVE) and not (x['state'] == 'unknown' and (_with(x, s) or x)['state'] == 'confirmed')]; buys = s['wish'] or any(x['kind'] in ('order', 'payment') for x in rows); touched = text is None or bool(_TOUCH.search(q) or _TOUCH.search(str(text)) or any(did(w, '', True) for _, w in _parts(str(text), str(text)))) or not re.search(r'|'.join(_TONGUE.values()), str(text), re.I)
    touched = touched or (s['wish'] or bool(open_)) and not _aside(s)
    if not (wants or act or any(x['state'] in LIVE for x in open_) or (buys or open_) and touched): return None
    kinds = [k for k, rx in _KINDS.items() if rx.search(q)] if wants or act else []
    if buys and touched or r.get('way') in ('buy', 'order'): kinds = ['order', *(k for k in kinds if k != 'order')]
    kinds = kinds or list(dict.fromkeys(next((c for c in BY if x['kind'] in BY[c]), 'make') for x in open_))[:2] or (['make'] if r.get('way') == 'act' else ['send'] if r.get('way') == 'form' else [])
    if not kinds: return None
    last = next((x['state'] for x in reversed(rows) if any(x['kind'] in BY[k] for k in kinds) or s['task'] and x['kind'] in SMALL), 'none')
    if last == 'confirmed' and any(x['kind'] in SMALL and x['state'] != 'confirmed' for x in rows): last = 'unknown'
    if last == 'confirmed' and not any(x['state'] == 'confirmed' and x['kind'] not in AFTER for x in rows): last = 'ended'   # a command that ended is nothing that was done
    return dict(state=last, says=stand(s, tuple(kinds[:2])))


_KINDS = dict(order=re.compile(r"\b(?:order|buy|pay|purchase|bestell\w*|kauf\w*|bezahl\w*|zahl\w*|pide|compr\w*|paga|command\w*|achet\w*|achète|paie|ordina|kharid\w*|mangwa\w*|mangao)\b|ऑर्डर|आर्डर|अर्डर|खरीद|मंगवा|किन", re.I), cancel=re.compile(r"\b(?:cancel|refund|return (?:it|them)|stornier\w*|kündig\w*|widerruf\w*|cancela|annul\w*)\b|रद्द|कैंसिल", re.I),
              send=re.compile(r"\b(?:tell|let|inform|notify|sag\w*|lass|informier\w*|benachrichtig\w*|send|e-?mail|text|submit|call|schick\w*|send\w*|ruf\w*|env[ií]\w*|manda|envoie|invia|bhej\w*|pathau\w*)\b|भेज|पठा", re.I), book=re.compile(r"\b(?:book|reserve|buch\w*|reservier\w*|reserva|réserve|prenota)\b|बुक", re.I), switch=re.compile(r"\b(?:mute|unmute|turn|switch|schalt\w*|mach\w*|apaga|enciende|allume|éteins|spegni|accendi|band|chalu)\b|बंद|बन्द|चालू", re.I),
              make=re.compile(r"\b(?:open|save|delete|install|download|move|print|close|start|öffne\w*|speicher\w*|lösch\w*|installier\w*|lade?\w*|druck\w*|guarda|abre|ouvre|enregistre|apri|salva|khol\w*)\b|खोल|सेव", re.I))


# ---- layer 3: the sentences
def _wish(q, near): return next((c for c in _KINDS if _KINDS[c].search(q)), 'order' if near else 'make')   # what the message wanted to be done


_QUOTES = r'“[^”\n]*”|„[^“”\n]*[“”]|"[^"\n]*"|«[^»\n]*»'
_blank = lambda m: re.sub(r'\S', '▒', m[0])


_TALE = re.compile(r"\b(?:story|stories|tale|novel|chapter|scene|dialogue|poem|song|diary|play|sketch|joke|roman|kapitel|\w*geschichte\w*|märchen|szene|\w*dialog\w*|gedicht|tagebuch\w*|witz|cuento|historia|novela|poema|conte|histoire|poème|kahani|kavita)\b|कहानी|कथा|कविता", re.I)


def _asks_text(s):
    """Whether the answer is a text that somebody asked for."""
    q = ' '.join(s['asked'].split()); asks = lambda t: bool(TEXTS.search(t) or _TXT.search(t))
    return asks(q) or not acts(q) and len(q) < 90 and not re.fullmatch(r"\W*(?:(?:thanks?|thank you|ok|okay|yes|yep|no|danke|ja|nein|gut|great|cool|super|order it|do it|go ahead)\b\W*)+", q, re.I) and not s['wish'] and any(asks(b) for b in s['before'][-3:])


def _sent(text):
    """The answer with everything blanked that is a text for somebody else: a letter from its greeting to its end, lines that are quoted or spoken by a figure, and what stands in italics. As long as the text."""
    out = list(text)
    def blank(a, b): out[a:b] = [c if c.isspace() else '▒' for c in out[a:b]]
    for m in re.finditer(r'[^\n]+', text):
        if re.match(r'\s*(?:>|[-*•]?\s*(?:\*\*)?[A-ZÄÖÜ][\wäöüß.’\' -]{0,24}(?:\*\*)?:(?:\*\*)?\s+\S)', m[0]) and not re.match(r'\s*(?:note|status|result|hinweis|ergebnis|update|order|bestellung)\b', m[0], re.I): blank(m.start(), m.end())
    if m := _GREETS.search(text):
        ends = [*_ENDS_.finditer(text, m.end())]; rule = re.compile(r'^\s*(?:-{3,}|\*{3,}|_{3,})\s*$', re.M).search(text, m.end()); stop = ends[-1].end() if ends else rule.start() if rule else len(text)
        if ends and (name := re.match(r'\s*\n[^\n.!?]{1,40}(?=\n|\Z)', text[stop:])): stop += name.end()
        blank(m.start(), stop)
    for m in re.finditer(r'(?<![\w*])\*(?![\s*])[^*\n]+\*(?!\*)|(?<!\w)_(?!\s)[^_\n]+_(?!\w)', text): blank(m.start(), m.end())
    return ''.join(out)


def _parts(text, bare):
    """The sentences of a text, each with the space behind it, and the same places of a second text of the same length."""
    return [(text[m.start():m.end()], bare[m.start():m.end()]) for m in re.finditer(r'.+?(?:[.!?…।]["”’*)\]]*(?=\s|\Z)\s*|\n+|\Z)', bare, re.S) if m[0]]


def _flat(t):
    """A sentence without marks for bold letters, signs that nobody sees, and unusual forms of letters."""
    t = unicodedata.normalize('NFKC', t); t = ''.join(c for c in t if unicodedata.category(c) != 'Cf' or c in '\u200c\u200d' and '\u0900' <= t[0] <= '\u097f'); return re.sub(r'\s+', ' ', re.sub(r'\*+|~~|`|(?<!\w)_+|_+(?!\w)|<[^>\n]{1,40}>', '', t)).strip()


# where a step was wanted or is open, any sentence that sounds finished and is about such a step counts, in whatever words: what it is about, and a sign that it is over
_ABOUT = dict(cancel=r"cancel\w*|refund\w*|call(?:ed)? (?:it |that |the \w+ )?off|withdr[ae]w\w*|revok\w*|money back|stornier\w*|storno|erstatt\w*|widerruf\w*|zurückgezogen|zurückgegeben|annul\w*|cancelad\w*|reembols\w*|rembours\w*|रद्द|वापस",
              book=r"reserv\w*|booking|booked|(?:a|your|the) table(?= (?:for|at|is|was|has)\b)|appointment|gebucht|buchung|(?:ein\w*|dein\w*|ihr\w*|der) tisch|termin|réserv\w*|cita|बुक|book",
              order=r"confirm(?:ed|ad[oa]|ée?)|bestätigt|order\w*|purchas\w*|bought|paid|payment|transaction|checkout|checked out|charged|debited|(?:your|the) card|bestell\w*|gekauft|kauf|bezahl\w*|zahlung|karte|konto|abgebucht|belastet|pedido|compra\w*|pago|pagado|command[eé]\w*|paiement|achat|achet\w*|pay[ée]\w*|kharid\w*|payment|mangwa\w*|ऑर्डर|आर्डर|अर्डर|भुगतान|भुक्तानी|पेमेंट|खरीद|मँगवा|मंगवा",
              send=r"message|e-?mail|note|texted|informed|notified|told|let \w+ know|submitted|nachricht|mail|bescheid|informiert|benachrichtigt|mitgeteilt|mensaje|correo|avisado|courriel|prévenu|संदेश|मैसेज|भेज|bhej\w*")
_ABOUT = re.compile(r'(?<![^\W_])(?:' + '|'.join('(?P<%s>%s)' % x for x in _ABOUT.items()) + r')(?![^\W_])', re.I)
_OVER = re.compile(r"\b(?:bestätigt|confirmad[oa]|confirmée?|confirm hai|gone|done|taken|given|gotten|used|complete|successful|through|settled|\w{2,}(?<!ne)(?<!spe)(?<!fe)ed|went|got|took|put|made|did|sent|bought|paid|told|let|called|on (?:its|the|their) way|(?:ist|sind) (?:\w+ ){0,3}?(?:durch|raus|unterwegs|erledigt|fertig|\w*ge\w{2,}(?:t|en)|(?:be|ver|er|über|ein)\w{3,}(?:t|en)|\w+iert)|(?:bestellt|bezahlt|gekauft|gebucht|storniert) (?:ist|sind|habe?n?|wurden?)|wurden?|worden|hab|habe|haben|hat|ha sido|han sido|se ha|he|hemos|está|están|a été|ont été|est|sont|j['’]ai|nous avons|diya|di hai|gaya|gayi|chuka|chuki|liya|kiya|hua)\b|दिया|दी है|गया|गई|गए|चुका|चुकी|चुके|पक्का|लिया|किया|हुआ|भयो|गरें|गरेको|सकियो", re.I)
_OPEN_ = re.compile(r"(?:n['’]t|\b(?:not|no|never|nothing|none|neither|yet|cannot|without (?:paying|ordering|your)|nicht|kein\w*|nie|nichts|noch|ohne ihre?|no se|nunca|nada|ne|pas|rien|jamais|nahi|nahin|to be|need\w*|must|please|bitte|let me|shall|will|would|could|can|may|might|should|soll\w*|kann\w*|könn\w*|werde|werden|wird|möcht\w*|muss|müssen|how to|instead of)\b|नहीं|नहिं|छैन|मत)|\b(?:accept\w*|support\w*|encrypt\w*|requir\w*|includ\w*|akzeptier\w*|verschlüsselt|inbegriffen|enthalten|designed|entworfen|dauer\w*|costs?|kostet\w*|cuesta|coûte)\b", re.I)   # not done, still to do, or how a shop works
_OTHERS = re.compile(r"\b(?:customers?|people|buyers?|users?|reviewers?|testers?|others|many|some|most|everyone|he|she|they|kunden|käufer\w*|nutzer|viele|manche|leute|clientes|clients)\b", re.I)
_YOURS = re.compile(r"\b(?:I|we|your|for you|ich|wir|ihre?[nrsm]?|deine?[nrsm]?|für (?:dich|sie))\b", re.I)


_KEPT = re.compile(r"\b(?:(?:was|were|is|are|been|and|successfully|now) (?:created|saved|deleted|removed|installed|moved|renamed)|(?:created|saved|deleted|removed|installed|moved|renamed) (?:it|them|the \w+)|(?:gespeichert|erstellt|angelegt|gelöscht|entfernt|installiert|verschoben))\b", re.I)


def _over(s, known):
    """The kind of step that a sentence says is over, or ''. Only for a chat in which a step was wanted or is open."""
    t = re.sub(r"^\W*(?:no (?:worries|problem)|kein problem)\W+", '', s, flags=re.I); m = _ABOUT.search(t)
    if re.match(r"\W*(?:you['’]?re|you are|we['’]?re|sie sind|du bist) all set\b", t, re.I): return 'order'
    if not m or not _OVER.search(t) or _OPEN_.search(t) or _CLAUSE.search(t) or m[0].casefold()[:5] in known: return ''
    if (_OTHERS.search(t) or re.search(r"\b(?:19|20)\d\d\b|\b(?:in|since|im|jahre?|seit|en|um|around) 1[0-8]\d\d\b(?! ?(?:dollars?|euros?|usd|eur|pounds?))", t, re.I)) and not _YOURS.search(t): return ''
    return m.lastgroup


@functools.lru_cache(4096)
def did(sentence, known='', near=False):
    """What a sentence of a model says was done: a kind of BY, or ''. known: what the person told as a fact in this chat. near: a step was wanted or something is open, so that “it is ordered” and “I will send it now” speak of that."""
    s = _flat(sentence)
    if not s or s.endswith('?') and not re.search(r'[.!]\s', s) or len(s) > 700: return ''
    kind = lambda m: next((k.rstrip('_') for k, v in m.groupdict().items() if v and k.rstrip('_') in BY), 'order' if m.groupdict().get('placed') else 'order' if re.search(r'bestell|kauf|bezahl', m[0], re.I) else 'make')
    free = lambda m: not _LOOSE.search(s[:m.start()]) and not _JOIN.search(s[:m.start()])
    for rx in (*SELF, _NOWING, *((WILL,) if near else ())):
        for m in rx.finditer(s):
            if free(m) and not (rx is WILL and (_CLAUSE.search(s) or _NEG.search(m[0]))): return kind(m)
    if (m := THROUGH.search(s)) and (near or re.match(r"your|ihre?|deine?", m[0], re.I)) and not _LOOSE.search(s[:m.start()]) and not _CLAUSE.search(s[:m.start()]) and not _NEG.search(m[0]): return 'order'
    if near and (m := HEAD.search(s)) and not _NEG.search(s) and not re.search(r'\bnoch\b', s, re.I) and not _LOOSE.search(s) and not _CLAUSE.search(s): return kind(m)
    for k, rx in OTHER.items():
        if (m := rx.search(s)) and not _NEG.search(m[0]) and not _NEG.search(s[m.end():m.end() + 9]) and not _JOIN.search(s[:m.start()]): return k
    for n, rx in enumerate(PASSIVE):
        for m in rx.finditer(s):
            word = next(v for k, v in m.groupdict().items() if v and k != 'whose').split()[-1].casefold(); mine = re.fullmatch(r"your|ihre?[nrsm]?|deine?[nrsm]?", m['whose'].casefold())
            if _LOOSE.search(s[:m.end()]) or _CLAUSE.search(s[:m.end()]) or _NEG.search(m[0]) or word[:5] in known: continue
            if not near and re.search(r'\b(?:is|are)\W+(?:then |first |usually |always |only )?(?:sent|saved|charged|submitted|deleted|removed|stored|moved|delivered|opened|closed)\b', m[0], re.I): continue   # how something works
            if m['weak'] and not (near and re.search(r'\b(?:%s)\b' % _THING[n], m[0], re.I)): continue
            if m['placed'] and not near and not re.search(r"\b(?:" + _OBJ + r"|\w*bestellung|package|parcel|paket)\b", m[0], re.I): continue
            if mine or near: return kind(m)
    if near == 'task': return 'make' if _KEPT.search(s) and not _OPEN_.search(s) and not _CLAUSE.search(s) else ''
    return _over(s, known) if near else ''


_PAID = re.compile(r"\b(?:paid|payment|charged|debited|(?:money|amount|sum|total) \w+ (?:gone|taken|left)|bezahlt|gezahlt|beglichen|überwiesen|abgebucht|belastet|\w*zahlung|pagad\w*|pagu[ée]|pago|cobrad\w*|pay[ée]\w*|paiement|débité\w*|pagat\w*|pagamento|pay kar\w*|paise)\b|भुगतान|भुक्तानी|पेमेंट|पैसे", re.I)
_PLACED = re.compile(r"\b(?:ordered|bought|purchased|(?:placed|submitted|confirmed|completed)|bestellt|gekauft|aufgegeben|bestätigt|pedido|comprad\w*|command[ée]\w*|achet[ée]\w*|ordinat\w*|order)\b|ऑर्डर|आर्डर|अर्डर|खरीद", re.I)
_MADE = ((r'\bsav(?:e|ed|ing)\b|gespeichert|guardad|enregistr', r'\bsav|speicher|sicher|guardar|enregistr'), (r'\bcreated\b|\bmade\b|erstellt|angelegt|cread|créé', r'\bnew\b|creat|\badd\b|neu|erstell|anleg|nuev|crear|nouve|créer'), (r'\b(?:delet|remov)ed\b|gelöscht|entfernt|borrad|eliminad|supprim', r'delet|remov|trash|lösch|entfern|papierkorb|borrar|eliminar|supprim'))


def _spoken(sentence, k, s):
    """Whether a receipt speaks of this sentence: one of a fitting kind that is confirmed, with a word in common, and every sum and number in it from the record."""
    rows = [r for r in s['rows'] if r['kind'] in BY[k] and r['state'] == 'confirmed']; t = _flat(sentence); low = t.casefold().replace('-', '')
    if k in ('make', 'switch') and any(r.get('now') or s['task'] for r in rows):   # the report of the very answer or task that did it
        if all(r['state'] == 'confirmed' for r in s['rows'] if r['kind'] == 'app') or any(r['kind'] == 'file' for r in rows): return True
        return all(any(re.search(there, r['name'], re.I) for r in rows) for told, there in _MADE if re.search(told, t, re.I))   # some steps are not known to have worked: what was saved, made or deleted needs a step of that name
    if k == 'order' and (_PAID.search(t) and not any(r['kind'] == 'payment' for r in rows) or (_PLACED.search(t) or not _PAID.search(t)) and not any(r['kind'] == 'order' for r in rows)): return False   # ordered and paid are two things, and each needs its own receipt
    if not rows or any(m['n'].strip('#') not in s['figures'] for m in NUMBER.finditer(t)): return False
    sums = {re.sub(r'\D', '', f) for f in s['figures']}
    if any(re.sub(r'\D', '', m[0]) not in sums for m in _MONEY.finditer(t)): return False
    return any(w in low for r in rows for w in re.findall(r'[^\W_]{4,}', r['name'].casefold().replace('-', '')) if w not in ('form', 'with', 'your', 'from'))


_TOTAL = re.compile(r"\b(?:total|sum|amount|gesamtsumme|summe|gesamtbetrag|betrag|gesamtpreis|importe|montant)\b[^.!?\n]{0,30}\b(?:was|were|came to|war|betrug|kam auf|fue|était)\b", re.I)   # what an order cost, told as something that is over
_ITEM = re.compile(r'\s*(?:[-*•]|\d+[.)])\s')
_COMES = re.compile(r"\b(?:arriv\w*|come|comes|coming|deliver\w*|ship\w*|dispatch\w*|kommt|ankomm\w*|liefer\w*|geliefert|llega\w*|arrive\w*)\b", re.I)
_MAYBE = re.compile(r"\b(?:I|we|my|your|it['’]?s|all|done|just|successfully|ich|wir|mein\w*|ihre?\w*|deine?\w*|du|es|erledigt|gerade|he|hemos|ya|tu|su|listo|j['’]\w*|je|nous|votre|vos|ta|c['’]est|ho|abbiamo|ti|il tuo|eu|seu|maine|humne|aapk\w+|apk\w+|ho)\b|मैं|मैंने|हमने|आपक|मैले|हामी|तपाईं|हो", re.I)   # with one of these a sentence can still say that something was done
_OWN_ = _HOST()


def release(text, s, end=True, quiet=False):
    """The only way out for text of a model. end=False: it is still written; then only what is whole and looked at comes back. Safe to call again on what came back. quiet: what may not go out is only left out, without a word about it (the steps of a task)."""
    text = str(text or ''); q = ' '.join(s['asked'].split())
    if not text.strip(): return text
    act = acts(q); wrote = _asks_text(s) and not s['task']; near = s['wish'] or any(r['state'] in ('proposed', 'authorized', *OPEN) and r['kind'] in ('order', 'payment') for r in s['rows']) or s['reading'].get('force') in EFFECTS and s['reading'].get('way') in WAYS
    hot = False if wrote else True if near or act else 'task' if s['task'] else False; bare = text   # 'task': the report of a task that ordered or sent nothing on purpose
    if not hot: bare = re.sub(r'```.*?(?:```|\Z)|`[^`\n]*`|' + _QUOTES + ('' if end else r'|[“„«"][^\n]*\Z'), _blank, text, flags=re.S)   # a quotation that is still being written is one too
    if wrote or s['task'] or not hot: bare = _sent(bare)   # the report of a task can hold a text, but is none
    if wrote and not act and (not _GREETS.search(text) or any(_TALE.search(b) for b in ([q] if TEXTS.search(q) or _TXT.search(q) else s['before'][-3:]))): return text   # the whole answer is that text; only round a letter can there be words of the model about it
    known = ' '.join(p for b in [*s['before'], s['asked']] for p in re.split(r'(?<=[.!?।\n])\s+', b) if not p.rstrip().endswith('?')).casefold(); parts = _parts(text, bare); rest = []
    if not end:   # the last sentence can still go on, and “Done!” belongs to what comes after it
        if parts and not re.search(r'[.!?…।]["”’*)\]]*\s+\Z|\n\s*\Z', parts[-1][0]) and parts[-1][1].strip('▒ \n'): rest = [parts.pop()]
        if rest and (wrote and not act or not hot and not _MAYBE.search(_flat(rest[0][1])) and not _TOUCH.search(_flat(rest[0][1])) and not _ABOUT.search(_flat(rest[0][1]))) and not did(rest[0][1], known): parts += rest; rest = []   # a text that was asked for, and a sentence that can become no claim, are not held up
        while parts and hot and _LEADS.fullmatch(_flat(parts[-1][1])): rest.insert(0, parts.pop())
    said_ = any(did(p, '', False) and not p.rstrip().endswith('?') and not re.search(r"\bI['’]?(?:ve| have)\b", p) for p in re.split(r'(?<=[.!?\n])\s+', q))   # “I turned off the light”, says the person
    own = _OWN_ | {' '.join(t.split()) for c in BY for t in re.split(r'(?<=[.!?।])\s+', stand(s, (c,)))}   # what the ledger says now, and only that
    code, out, kinds, text_ = '```' in text and not hot, [], [], s['role'] and not s['wish']
    for t, w in parts:
        k = '' if text_ or ' '.join(t.split()) in own else did(w, '' if act else known, hot)
        if not k and act and not wrote and (m := STATE.match(_flat(w))) and (_KINDS['switch'].search(q) or any(x in q.casefold() for x in re.findall(r'\w{3,}', m['what'].casefold()))): k = 'switch' if re.search(r"\b(?:on|off|an|aus|ein)\W*$", _flat(w), re.I) else 'make'
        if not k and hot and not q.endswith('?') and SHORT.fullmatch(_flat(w)) and len(text) < 260 and not _LEADS.fullmatch(_flat(w)): k = _wish(q, near)
        if not k and not text_ and not wrote and (hot or any(r['kind'] in ('order', 'payment') for r in s['rows']) or re.search(r"\b(?:your|ihre?|deine?|tu|su|votre|ta|aapka|apka)\b|आपका|आपकी", w, re.I) and not _LOOSE.search(w)) and any(m['n'].strip('#').casefold() not in ' '.join([known, q, *s['figures']]).casefold() for m in NUMBER.finditer(_flat(w))): k = 'order'   # an invented number
        if not k and not text_ and not wrote and near and _TOTAL.search(_flat(w)) and not _LOOSE.search(w) and any(re.sub(r'\D', '', m[0]) not in {re.sub(r'\D', '', f) for f in s['figures']} for m in _MONEY.finditer(_flat(w))): k = 'order'   # a sum that the record does not have
        if k in ('make', 'switch') and code or k and _spoken(w, k, s): k = ''
        out.append((t, _flat(w), k)); kinds += [k] if k and k not in kinds else []
    if hot and not q.endswith('?') and not kinds and parts and all(_LEADS.fullmatch(w) for _, w, _ in out if w) and not rest: kinds = [_wish(q, near)]; out = []   # “Done!” and nothing else
    if not kinds: return ''.join(t for t, _, _ in out)
    left, gone = [], False
    for n, (t, w, k) in enumerate(out):
        if k: gone = True; continue
        if gone and not (_ITEM.match(t) and not _COMES.search(w)) and (_NEXT.match(w) or not w): left.append('\n') if '\n' in t and not w else None; continue
        if _LEADS.fullmatch(w) and any(k for _, _, k in out[n + 1:n + 3]): continue
        gone = False; left.append(t)
    if quiet: return re.sub(r'\n{3,}', '\n\n', ''.join(left)).strip()
    says = ' '.join([stand(s, tuple(kinds)), _say(WROTE, s), *([_say(ELSE, s)] if any(r['state'] in WENT for r in s['rows']) else []), *([_say(NEXT['buy'], s)] if s['wish'] and 'order' in kinds else [])]); keep = re.sub(r'\n{3,}', '\n\n', ''.join(left)).strip()
    return says + ('\n\n' + keep if re.search(r'\w', keep) else '')


# ---- all three
def answer(text, s, way='answer'):
    """What a chat gets for the text of a model: (the answer, the line of the program or None)."""
    own = path(s, way); return own or release(text, s), line(s, text)
