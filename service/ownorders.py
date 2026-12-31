"""What a person asks about an order of their own (“how much did I pay?”), answered from the record of orders alone (checkout.Orders, docs/CHAT_AGENT.md, “Buying”). Shared by all systems.
No model takes part, and no offer is looked at: the price of an offer is not what was paid. What the record does not hold is said, and an order whose end nobody knows stays that way in every answer."""
import datetime, pathlib, re, runpy

_of = lambda name: runpy.run_path(str(pathlib.Path(__file__).resolve().with_name(name)))
said = _of('evidence.py')['said']
OPEN, HAD = ('pending', 'unknown'), ('authorized', 'captured', 'ordered')   # as in checkout.py

# ---- which question it is
ASKS = re.compile(r"\?\s*$|^\W*(?:what|when|where|which|who|how|did|do|does|is|was|were|has|have|can|could|will|(?:please )?(?:tell|show|give|remind) me|wann|wo|welche[mnrs]?|in welchem|bei wem|wie|habe?|hat|ist|kann|wird|nenn\w*|(?:my )?order (?:number|no|id)|meine bestellnummer)\b", re.I)
ABOUT = [(k, re.compile(x, re.I)) for k, x in (
    ('fees', r"\b(?:how much|what|wie ?viel|was)\b.*\b(?:shipping|delivery cost|delivery fee|delivery|tax(?:es)?|versand\w*|steuern?|mwst)\b(?! date)"),
    ('number', r"\b(?:my|the|your|our|meine|die) (?:order|confirmation|purchase) ?(?:number|no\b|id\b)|^\W*(?:order|confirmation) (?:number|no|id)\W*$|\b(?:bestell|auftrags)nummer\b"),
    ('card', r"\b(?:which|what|welche[rn]?) (?:card|account|address|karte|adresse|konto)\b|\bhow did (?:i|we) pay\b|\bwie habe? (?:ich|wir) (?:be)?zahlt\b"),
    ('when', r"\bwhen did (?:i|we|you)\b.*\b(?:order|buy|pay|purchase)\b|\bwann habe? (?:ich|wir)\b.*\b(?:bestellt|gekauft|bezahlt)\b"),
    ('what', r"\bwhat (?:did|have) (?:i|we|you)\b.*\b(?:order(?:ed)?|buy|bought|purchased?)\b|\bwhich one did (?:i|we)\b|\bwas habe? (?:ich|wir)\b.*\b(?:bestellt|gekauft)\b"),
    ('shop', r"\b(?:which|what) (?:shop|store|seller|site)\b|\bwhere did (?:i|we|you) (?:buy|order)\b|\bfrom whom\b|\bwelche[mnrs]? (?:shop|laden|händler|geschäft)\b|\bwo habe? (?:ich|wir)\b.*\b(?:bestellt|gekauft)\b|\bbei wem\b"),
    ('back', r"\b(?:return|send|give|bring)\b.*\b(?:it|them|back|order)\b|\breturn policy\b|\bmoney back\b|\brefund\b|\bzurück\w*|\brückgabe\w*|\bumtausch\w*"),
    ('cancel', r"\bcancel\b|\bstornier\w*"),
    ('arrive', r"\bwhen\b.*\b(?:arrives?|comes?|get|delivered|here)\b|\bwill (?:it|they|that|my|the)\b.*\b(?:arrive|come|here|delivered)\b|\bdelivery date\b|\bwann\b.*\b(?:komm\w*|geliefert|da|an|liefer\w*)\b|\bliefer(?:termin|datum)\b"),
    ('where', r"\b(?:shipped|dispatched|on its way|track\w*|verschickt|versandt|unterwegs)\b|\bwhere(?: is|['’]s| are)\b|\bwo (?:ist|bleibt|sind)\b"),
    ('pay', r"\bhow much\b|\bwhat did\b.*\bcost\b|\bwhat (?:did|have) (?:i|we)\b.*\b(?:pay|paid|spend|spent)\b|\bwhat was the (?:total|price)\b|\bwie ?viel\b|\bwas hat\b.*\bgekostet\b|\bwas habe? (?:ich|wir)\b.*\bzahlt\b|\bwie teuer war\b"),
    ('any', r"\b(?:did|have|has|do(?= (?:i|we) have an? order\b)) (?:i|we|you|anything|something)\b.*\b(?:order\w*|buy|bought|purchase\w*|pay|paid)\b|\bwas (?:anything|something|it|that) (?:ordered|bought|paid)\b|\b(?:did|has|is|was) (?:my|the) (?:order|payment|purchase)\b|\bhabe? (?:ich|wir|du)\b.*\b(?:bestellt|gekauft|bezahlt)\b|\bwurde\b.*\bbestellt\b|\bist (?:die|meine) bestellung\b"),
    ('any', r"\b(?:i|we|you|it)\b.*\b(?:ordered|bought|paid|purchased)\b|\bmy (?:order|payment|purchase)\b|\b(?:bestellt|gekauft|bezahlt)\b|\bmeine[rn]? bestellung\b"))]
NAMED = re.compile(r'\b(?:order(?!ly)\w*|bestell\w*)\b', re.I)   # speaks of an order by itself, so it can be asked in another chat too
SMALL = set("""a an the my your our it its that this these those them they i we you me us one ones of at in on to for from by with and or so then now yet already still again ever just really actually please thanks thank ok okay hey hi
 what when where which who whom how much many did do does is are was were be been has have had can could will would should s re ve ll tell show give remind get got go went come comes arrive arrives here there back anything something else all total altogether exactly
 pay paid spend spent cost costs price order orders ordered ordering buy bought purchase purchased payment through placed confirmed confirmation number no id shop store seller site shipping shipped delivery delivered deliver date fee tax taxes send return returned policy money refund give bring cancel canceled cancelled dispatched way track tracking package parcel status
 card account address use used pair thing item today tomorrow yesterday week monday tuesday wednesday thursday friday saturday sunday
 der die das den dem des ein eine einen es sie ich wir du mir mich uns mein meine meinen meiner bitte danke schon noch jetzt denn eigentlich überhaupt etwas was wann wo wie wer wem viel wieviel welche welcher welches welchem welchen bei von für mit und oder zu zum zur im am an auf insgesamt genau
 habe hab haben hat hatte ist sind war wurde wird werden kann können bezahlt gezahlt zahlen kostet gekostet kosten preis teuer bestellt bestellung bestellen bestellnummer auftragsnummer gekauft kaufen lautet heißt nenne nenn sag kommt kommen angekommen da geliefert lieferung liefertermin lieferdatum versand versandkosten versandt verschickt unterwegs bleibt paket steuer steuern mwst
 shop laden händler geschäft karte konto adresse zurück zurückgeben zurückschicken rückgabe umtausch umtauschen stornieren storniert geld heute morgen gestern montag dienstag mittwoch donnerstag freitag samstag sonntag""".split())
words = lambda t: re.findall(r'[^\W_]+', t.casefold())


def _own(row):
    """The words by which an order can be named: its things and its shop."""
    w = set(words(' '.join([*(row.get('things') or ()), row.get('shop') or '', re.sub(r':\d+$', '', row.get('host') or '')]))); return w | {x[:-1] for x in w if len(x) > 4 and x.endswith('s')} | {x + 's' for x in w if len(x) > 3}


def asks(text, rows=(), here=False):
    """What a message asks about an order: the name of a topic, or ''. rows: the orders that it can be about. here: they are from this chat, so “it” can mean one of them. Any word that belongs to nothing here makes it another question."""
    t = ' '.join(str(text).split())
    if len(t) > 160 or not ASKS.search(t) or not (rows or here): return ''
    what = next((k for k, x in ABOUT if x.search(t)), ''); named = bool(NAMED.search(t))
    if not what or not named and not (here and rows): return ''
    rest = {w for w in words(t) if w not in SMALL}
    if any(rest <= _own(r) for r in rows) or not rest: return what
    return 'any' if here and named and len(rest) < 3 and what in ('any', 'what', 'where', 'when') and not any(re.search(r'\d', w) for w in rest) and not re.search(r'\bif\b|\bwenn\b', t, re.I) else ''   # “did I order the kettle?”: which orders there are answers it


def about(text, all_, deal=None):
    """(what is asked, the orders it is about, whether these are from this chat) or None. all_: the record. deal: the state of buying in this chat, if there is one; it knows the names of
    the shops, of which the record has only the site."""
    names = [*(deal or {}).get('earlier', ()), *(deal or {}).get('orders', ())]; mine = [dict(all_[n], shop=((deal or {}).get('shops') or {}).get(n)) for n in names if n in all_]; rest = sorted(all_.values(), key=lambda r: r.get('at') or 0)
    if mine and (k := asks(text, mine, True)): return k, mine, True
    if rest and (k := asks(text, rest, False)): return k, rest, False
    if (deal or {}).get('want') and not mine and (k := asks(text, [], True)): return k, rest if k == 'any' else [], False
    return None


# ---- the answer
def money(t):
    try: n, cur = t.split(); return said((cur, int(n.replace('.', ''))))
    except Exception: return str(t or '')


def day(at, de):
    d = datetime.datetime.fromtimestamp(at); return d.strftime('%d.%m.%Y') if de else '%s, %s %d, %d' % (d.strftime('%A'), d.strftime('%B'), d.day, d.year)


def _one(what, r, de, many):
    """The sentences about one order."""
    shop = r.get('shop') or r.get('host') or ('dem Shop' if de else 'the shop'); total = money(r.get('total')); thing = ', '.join('“%s”' % x for x in (r.get('things') or ())[:4]) or ('etwas' if de else 'something'); s = r['state']; hand = r.get('way') == 'hand'
    number = r.get('number') or ''; no = (', Bestellung %s' if de else ', order %s') % number if number else ''; when = (' am %s' if de else ' on %s') % day(r['at'], de) if r.get('at') else ''; say = lambda en, d: d if de else en; when_ = ',' * bool(no and when) + when
    look = say('Look at your orders at %s.', 'Sehen Sie bei %s in Ihren Bestellungen nach.') % shop
    if s in OPEN:
        did = say('I opened its checkout page for you%s, and nobody has confirmed the end.', 'Ich habe Ihnen dort die Kasse geöffnet%s, und niemand hat das Ende bestätigt.') if hand else say('I sent this payment once%s and got no clear answer.', 'Ich habe die Zahlung einmal gesendet%s und keine klare Antwort bekommen.')
        return ' '.join((say('I do not know whether your order at %s went through: %s for %s.', 'Ich weiß nicht, ob Ihre Bestellung bei %s zustande kam: %s für %s.') % (shop, thing, total), did % when, say('You told me that it did not.', 'Sie haben mir gesagt, dass sie es nicht tat.') if r.get('released') else say('Look at your orders there, or at your bank, before you order again.', 'Sehen Sie dort in Ihren Bestellungen oder bei Ihrer Bank nach, bevor Sie noch einmal bestellen.')))
    if s not in HAD:
        if hand and s == 'cancelled': return say('You said that you did not pay for %s at %s (%s). I did not look at the page, so I cannot confirm it. If you did press the button there, it stands in your orders.', 'Sie haben gesagt, dass Sie %s bei %s (%s) nicht bezahlt haben. Ich habe die Seite nicht angesehen und kann es nicht bestätigen. Falls Sie dort doch gedrückt haben, steht es in Ihren Bestellungen.') % (thing, shop, total)
        return say('The payment of %s at %s for %s was %s. Nothing was charged.', 'Die Zahlung von %s bei %s für %s wurde %s. Es wurde nichts abgebucht.') % (total, shop, thing, say(*(('declined', 'abgelehnt') if s == 'declined' else ('cancelled', 'abgebrochen'))))
    head = {'captured': say('You paid **%s** at %s for %s%s%s.', 'Sie haben **%s** bei %s bezahlt, für %s%s%s.') % (total, shop, thing, no, when_), 'authorized': say('**%s** at %s for %s is reserved%s, and not charged yet%s.', '**%s** bei %s für %s sind reserviert%s und noch nicht abgebucht%s.') % (total, shop, thing, no, ''),
            'ordered': say('%s has your order over **%s** for %s%s%s. Its page did not say that it is paid.', '%s hat Ihre Bestellung über **%s** für %s%s%s. Die Seite sagte nicht, dass sie bezahlt ist.') % (shop, total, thing, no, when_)}[s]
    silent = lambda en, d: say('My record does not say %s. ' % en, 'In meinen Aufzeichnungen steht nicht, %s. ' % d) + look; quote = say('When you ordered, %s said: “%s”.', 'Als Sie bestellten, stand bei %s: „%s“.')
    promise = r.get('promise') or r.get('by') and say('by ', 'bis ') + day(datetime.datetime.fromisoformat(r['by'] + 'T12:00').timestamp(), de); later = say(' I have not looked since then. A delay would show in your orders there.', ' Ich habe seitdem nicht mehr nachgesehen. Eine Verspätung stünde dort in Ihren Bestellungen.')
    out = dict(pay=head, any=head, number=say('Your order number at %s is **%s**.', 'Ihre Bestellnummer bei %s ist **%s**.') % (shop, number) if number else silent('an order number', 'welche Bestellnummer Sie haben') + (say(' The number of the payment is %s.', ' Die Nummer der Zahlung ist %s.') % r['reference'] if r.get('reference') else ''),
               arrive=quote % (shop, promise) + later if promise else silent('when it arrives', 'wann es ankommt'), shop=say('You ordered it at **%s**%s%s.', 'Sie haben es bei **%s** bestellt%s%s.') % (shop, no, when_), what=say('You ordered %s at %s%s%s, for %s.', 'Sie haben %s bei %s bestellt%s%s, für %s.') % (thing, shop, no, when_, total),
               when=say('You ordered it%s, at %s%s.', 'Sie haben es%s bestellt, bei %s%s.') % (when, shop, no) if when else silent('when that was', 'wann das war'), back=quote % (shop, r['returns']) + say(' You send it back yourself, from your orders there.', ' Zurückschicken können Sie es selbst, über Ihre Bestellungen dort.') if r.get('returns') else silent('how returns work', 'wie die Rückgabe geht'),
               cancel=quote % (shop, r['cancel']) + say(' I cannot cancel it. You can do it in your orders there.', ' Ich kann sie nicht stornieren. Das geht in Ihren Bestellungen dort.') if r.get('cancel') and r['cancel'] != 'The shop does not say' else silent('whether it can be cancelled', 'ob sie sich stornieren lässt'), card=say('I do not keep which card or address was used. ', 'Welche Karte oder Adresse es war, merke ich mir nicht. ') + look,
               fees=say('Of the %s at %s, %s was tax and %s was delivery.', 'Von den %s bei %s waren %s Steuer und %s Versand.') % (total, shop, money(r['tax']), money(r['delivery'])) if r.get('tax') and r.get('delivery') else silent('what tax and delivery cost', 'was Steuer und Versand kosteten'))
    out['where'] = say('I do not know where it is now. ', 'Wo es jetzt ist, weiß ich nicht. ') + (quote % (shop, promise) + ' ' if promise else '') + look
    return (thing + ': ' if many and what in ('number', 'arrive', 'where', 'back', 'cancel', 'fees', 'when', 'shop', 'card') else '') + out[what]


def answer(what, text, rows, de=False, here=True):
    """The answer to about(), in sentences. rows: as it gave them, the last one last."""
    say = lambda en, d: d if de else en; only = say('I know only the orders that went through DENBOX.', 'Ich kenne nur die Bestellungen, die über DENBOX liefen.')
    none = say('No order went through DENBOX%s. ', 'Über DENBOX lief%s keine Bestellung. ') % ('' if here is None else say(' in this chat', ' in diesem Chat'))
    if not rows: return none + only
    rest = {w for w in words(text) if w not in SMALL}; rows = [r for r in rows if rest and rest <= _own(r)] or rows; had = [r for r in rows if r['state'] in HAD]; loose = [r for r in rows if r['state'] in OPEN and not r.get('released')]
    if not here: rows = rows[-3:] if what == 'any' else [r for r in rows if r['state'] in HAD + OPEN][-1:] or rows[-1:]
    elif what != 'any': rows = [r for r in rows if r in had or r in loose] or rows[-1:]
    more = len(rows) - 5; rows = rows[-5:]
    return ' '.join([_one(what, r, de, len(rows) > 1) for r in rows] + ([say('%d older ones are in my record too.', '%d ältere stehen auch in meinen Aufzeichnungen.') % more] if more > 0 else []) + ([only] if what == 'any' else []))
