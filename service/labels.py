"""What the words on a control say about it, in many languages. One rule for web pages and Mac apps, used by browse.py and control.py.

  grave     its effect reaches beyond the window (buy, send, delete, sign in, agree …), or it answers a question that the label does not show
            (OK, Yes, Continue), or its name is not written the way it looks. The owner is asked every single time.
  harmless  the whole name is on a list of names that show, hide, sort or look for something and no more. Only these are covered by "allow showing,
            hiding and sorting".
  named     the whole name is on a list of names that put something into a basket, play something or change how a text looks. The owner can allow
            exactly this label for the rest of the task.
  unknown   everything else, in whatever language. In one that is not below it might be a word for "buy", so it is asked about every time as well.

So a word that is missing here costs a question, never a purchase. The lists of grave words are long and the others short on purpose. Which language
a window is in does not count: macOS takes Tagalog for Indonesian and Afrikaans for Dutch, and is quite sure of it.
Private fields go by the same idea: by what the page says about them, by many words, and by the look of what stands in them.
"""
import re, unicodedata

# How a word is written here:  buy = also at the start of a longer word;  buy. = this word only;  *buy = anywhere in a word;  =buy = the whole label;
# sign_in = two words. Marks above and below letters do not count, nor does upper or lower case. Languages without spaces count anywhere.
NOSPACE = re.compile('[\u0e00-\u0eff\u1000-\u109f\u1780-\u17ff\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]')
MARKS = re.compile('[\u0300-\u036f\u0591-\u05c7\u064b-\u065f\u0670]')
SAME = str.maketrans({'ł': 'l', 'ø': 'o', 'đ': 'd', 'ı': 'i', 'ß': 'ss', 'æ': 'ae', 'œ': 'oe', 'ς': 'σ'})


def words(text, marks=False):
    """The words of a label with one blank around each. page.js and DENBOX Control do the same with the fields they see (tests/test_labels.py compares them)."""
    part = lambda t: ''.join(c if unicodedata.category(c)[0] in 'LNM' else '' if unicodedata.category(c) == 'Cf' else ' ' for c in t)
    t = re.sub('(?<=[a-z])(?=[A-Z])', ' ', part(str(text)))   # deleteAccount
    t = unicodedata.normalize('NFKD', t)
    t = unicodedata.normalize('NFC', t if marks else MARKS.sub('', t)).lower().replace('i\u0307', 'i').translate(SAME)
    return ' %s ' % ' '.join(part(t).split())


def pattern(text):
    """A list of words as one search over what words() gives. It uses nothing that differs between Python, a web page and Swift."""
    out = []
    for w in dict.fromkeys(text.split()):
        core = re.escape(words(w.replace('_', ' ')).strip())
        out.append('^ %s $' % core if w[0] == '=' or NOSPACE.search(w) and w[-1] == '.' else core if w[0] == '*' or NOSPACE.search(w) else ' ' + core + ' ' * (w[-1] == '.'))
    return '|'.join(out).replace('\\ ', ' ')


# ---- one form of a name, before it is compared
UNSEEN = re.compile('[\u034f\u115f\u1160\u2800\u3164\uffa0\ufe00-\ufe0f\U000e0100-\U000e01ef]')   # with Cc, Cf, Zl and Zp these are what the page writes out in a question
OVER = re.compile('[\u0300-\u036f\u0483-\u0489\u1ab0-\u1aff\u1dc0-\u1dff\u20d0-\u20ff]')
LOOKS = str.maketrans(dict('АA ВB ЕE ЅS ІI ЈJ КK МM НH ОO РP СC ТT УY ХX ҮY ԌG ԚQ ԜW ѴV аa еe оo рp сc уy хx іi јj ѕs һh ӏl ԁd ԍg ԛq ԝw ѵv кk мm тt вb нh пn гr иu ΑA ΒB ΕE ΖZ ΗH ΙI ΚK ΜM ΝN ΟO ΡP ΤT ΥY ΧX αa βb γy εe ηn ιi κk νv οo ρp σo τt υu χx ωw ϲc ցg հh ոn սu օo'.split()))


def visible(text):
    """A name without what does not show, in one line."""
    text = re.sub('(?<=[\u2190-\u2bff\U0001f000-\U0001faff])[\ufe0e\ufe0f]', '', re.sub(r'\s+', ' ', str(text)))   # after a sign these only say how it is drawn
    return ''.join(c for c in text if not UNSEEN.match(c) and unicodedata.category(c) not in ('Cc', 'Cf', 'Cn', 'Co', 'Cs'))


def tidy(name, most=200):
    """A name from a page or an app for a line of the record or an answer to the model: in one line, and nothing in it ends our quotation marks."""
    text = visible(re.sub('[“”„‟]', '"', str(name or ''))).strip()
    return text[:most] + '…' * (len(text) > most)


def odd(text):
    """Whether a name had to be put into this form first. Accents, and words of two scripts beside each other, are nothing odd."""
    t = unicodedata.normalize('NFC', re.sub('(?<=[\u2190-\u2bff\U0001f000-\U0001faff])[\ufe0e\ufe0f]', '', re.sub(r'\s+', ' ', str(text))))
    return visible(t) != t or bool(OVER.search(t)) or any(unicodedata.category(c)[0] == 'L' and c not in 'ªºำຳ' and unicodedata.normalize('NFKC', c) != c for c in t) or any(
        len({unicodedata.name(c, '?').split()[0] for c in w if unicodedata.category(c) in ('Lu', 'Ll', 'Lt')}) > 1 for w in re.findall(r'[^\W\d_]+', t))


def forms(text):
    """The words of a name, as they are and as their letters look."""
    t = visible(text)
    return {words(t), words(t.translate(LOOKS))}


class Words:
    def __init__(self, text):
        self.pattern = pattern(text)
        self.rule = re.compile(self.pattern)

    def search(self, label):
        return self.rule.search(words(label))


# In English these count in a link of any length as well.
FIRMLY = """buy. pay. order. purchas checkout. check_out book. reserve. donat subscri bid. sell. trade. transfer. withdraw. send. submit. post. publish. share. reply. comment. delet remov eras cancel. clos_account close_account deactivat sign. log_in log_out log_on login. logout. logon.
    register. join. create. agree. accept. allow. authorise. authorize. grant. approve. confirm. apply. save. upload. install. download. unsubscribe. reset. empty. invite. call. start_trial place. complete. finish."""
# ---- grave: a language stands here with its words for buying, sending, deleting, signing in, agreeing, saving, answering and the like
BEYOND = dict(
    en="""buy. buying. pay. paying. payment. order. purchas checkout. check_out book. reserve. rent. hire. donat subscri bid. bet. sell. trade. transfer. withdraw deposit. top_up redeem. refund. renew upgrade. send. submit. post. publish. share. reply. comment. tweet.
        forward_to delet remov eras clear. wipe. empty. trash. purge. destroy. discard. cancel clos_account close_account close_my_account close_the_account deactivat disable. uninstall unsubscribe. revoke. terminate. sign. log_in log_out log_on log_off login. logout.
        logon. logoff. register. join. leave. create. agree. accept. allow. authoris authoriz grant. approve. confirm consent. verify. activate. apply. save. upload. install. download. reset. restore. replace. overwrit revert. merge. move. rename. run. execute.
        restart. shut_down back_up backup invite. call. dial. start_trial free_trial place. complete. finish. turn_on turn_off don_t_save connect. disconnect. block. vote. upvote. downvote. follow. unfollow. =like opt_in opt_out export. update. decline. gift. claim.
        accept_all erase_all i_am_over""",
    de="""*kauf *bestell *bezahl zahlen. zahlung zahlungspflichtig jetzt_zahlen *überweis *spende spenden buchen. buchung *reservier *miete abonnier abo. *abonnement bieten. biete. gebot *senden *schick *übermittel *einreich *veröffentlich posten. teilen. antworten.
        kommentieren. zur_kasse kasse. *lösch *entfern *leeren. papierkorb verwerfen *kündig stornier storno *widerruf abmeld anmelden anmeldung anmelde. anmeldef einloggen ausloggen registrier beitreten mitglied_werden erstellen. anlegen. zustimm stimme_zu
        einverstanden *akzeptier annehmen *erlaub zulassen genehmig freigeben autorisier *bestätig einwillig speichern. sichern. übernehmen anwenden hochlad *installier *herunterlad zurücksetz wiederherstell ersetzen. überschreib *verschieb bewegen. umbenenn ausführ
        neu_start neustart ausschalt einschalt einladen. anrufen anruf. weiterleit abstimm =folgen melden. sperren. blockier verbinden. verbinde. abschließ beenden. verlassen. kostenpflichtig einlösen verlänger auszahl einzahl aufladen. wetten. unterschreib unterzeich
        beantrag bewerben. deaktivier aktivier probeabo vereinbaren vormerk ablehnen. trennen. einladung. teilnehmen. erneuern. entfolgen. nicht_mehr_folgen""",
    fr="""achet achat commander. commandez. commande. payer. payez. paiement régler. réserver. réservez. louer. donner. faire_un_don =don abonner. abonnez abonnement désabonn enchérir. enchère vendre. échanger. transférer. virement virer. retirer. déposer. envoyer.
        envoyez. envoi. soumettre publier. publiez. poster. partager. partagez répondre. commenter. supprim effac vider. corbeille enlever. annul résili clôturer désactiv activer. activez connexion connecter. connectez déconn inscri rejoindre. quitter. créer. créez
        accept autoris permettre. approuv confirm valider. validez consent appliquer. enregistrer. enregistrez sauvegard téléverser. importer. installer. désinstall télécharg réinitialis restaurer. remplac écraser. déplac renomm exécut lancer. redémarr éteindre. invit
        appeler. terminer. terminez. finalis signer. signez voter. suivre. bloquer. signaler. refuser. postuler. souscri renouvel prolong essai_gratuit jeter. choisir_ce prendre_rendez fermer_la_session terminé. mettre_à_jour mettre_à_niveau allumer. ignorer.
        conserver. associer. rétablir.""",
    es="""comprar compra. compre. cómpra pagar pago. paga. pague. pedir. pedido encarg tramitar. finaliz reserv alquil donar donación =dona suscri abonar. pujar. puja. vender. intercambi transfer. transferir. transferencia retirar. retira. deposit ingresar. recarg
        enviar. envía. envíe. envío. mandar. publicar. publica. compartir. comparte. responder. comentar. elimin borrar. borra. suprim quitar. vaciar vacía. papelera cancel anular. dar_de_baja darse_de_baja desactiv activar. iniciar_sesión inicia_sesión
        inicio_de_sesión acceder. entrar. cerrar_sesión cierra_sesión registr inscri unirse. únete crear. crea. acept de_acuerdo permitir. autoriz aprobar. confirm consent aplicar. guardar guarda. subir. instalar. instala. desinstal descarg restablec restaur reemplaz
        sustitu sobrescrib mover. renombr ejecut reinici apagar. encender. invit llamar. terminar. termina. completar. firmar. votar. bloque denunci reportar. rechaz solicit renovar prueba_gratis tirar. descartar. conectar. conectarse. desconect declinar. participar.
        cambiar_nombre cambio_de_nombre trasladar. borrado. basurero. revertir. desbloque""",
    it="""compra. comprare. compralo acquist ordina_ora ordinare. ordine. paga. pagare. pagamento prenot noleggi affitt donare. donazion =dona dona_ora abbon iscriv iscrizion vendi. vendere. trasfer bonific prelev deposit invia. inviare. invio. manda. spedisci. spedire.
        pubblica. pubblicare. condivid rispond commenta. elimin cancell rimuov svuot cestin annull disdi disattiv attiva. attivare. disiscriv accedi. accesso. esci. entra. registr unisciti crea. creare. accett accons consent permett autorizz approv conferm applica.
        applicare. salva. salvare. installa. disinstall scarica reimpost ripristin sostitu sovrascriv spost rinomin esegu avvia. riavvi spegn accend invit chiama. termina. completa. firma_ora firmare. =firma vota. segui. blocc segnala. rifiuta_l richied rinnov
        prova_gratuita azzera. connetti. disconnetti. scollega. collega. partecipa. abbandona. rifiuta. rifiuto.""",
    pt="""comprar compre. compra. pagar pague. pagamento encomend pedir. pedido finaliz reserv alug doar. doação =doe assinar. assine. assinatura subscrev inscrev vender. vende. troc transferir. transferência sacar. levantar. deposit enviar envie. envio. mandar.
        publicar. publique. partilh compartilh responder. comentar. excluir. exclua. apagar. apague. elimin remov limpar. esvazi lixeira. lixo. cancel anular. desativ desactiv ativar. activar. entrar. iniciar_sess acessar. aceder. sair. terminar_sess registr registar.
        cadastr criar. crie. aceit concord permitir. autoriz aprovar. confirm consent aplicar. guardar. salvar. salve. gravar. instalar. instale. desinstal baixar. baixe. descarreg redefin repor. restaur substitu mover. renome execut reinici deslig ligar. convid
        terminar. conclu completar. votar. seguir. bloque denunci recus rejeitar. solicit renovar período_de_teste carrinho_de descartar. conectar. desconectar. sobrescrever. zerar. participar. aderir. associar. alterar_nome alterar_o_nome discordar. convite.""",
    nl="""koop. kopen. betaal betalen betaling bestel reserveer reserver boeken. boek. huren. afrekenen. kassa. doneer doner donatie abonneer abonner bieden. bied. verkoop. verkopen. ruilen. overboek overmak storten. verstuur versturen verzenden. verzend. verzonden
        stuur. indienen dien_in plaatsen. plaats. publiceer publicer delen. =deel beantwoord antwoorden. reageer reager verwijder =wis =wissen alles_wissen leegmaken. maak_leeg legen. prullenmand annuleer annuler opzeg zeg_op deactiveer deactiver activeer. activeren.
        afmeld meld_af aanmeld meld_aan inlog uitlog log_in log_uit registreer registrer inschrijv schrijf_in uitschrijv lid_worden word_lid aanmaken. maak_aan accepteer accepter akkoord toestaan. sta_toe toestemming goedkeur keur_goed bevestig toepassen. pas_toe
        opslaan. sla_op bewaar bewaren. installeer installer deïnstall download herstel vervang overschrijf verplaats hernoem uitvoeren. voer_uit herstart uitnodig nodig_uit =bel bellen. afrond rond_af voltooi onderteken stemmen. =stem volgen. =volg blokkeer blokker
        rapporteer weiger. aanvra vraag_aan verleng proefperiode weggooi aankoop. meld_me_af wis. antwoord. sta_altijd opnieuw_in neem_deel verbind. verlaat. schakel zet_uit zet_aan zet_terug maak_ongedaan sla_af wijs_af vernieuw. verbreek wijzig_naam""",
    sv="""köp. köpa. betala beställ boka. boken. bokning reservera. hyr. hyra. donera skänk prenumerera lägg_bud bjuda. sälj. sälja. byt. överför ta_ut sätt_in skicka sänd lämna_in publicera posta. dela. svara. kommentera radera ta_bort rensa. =töm töm_papp papperskorg
        avbryt avbeställ avboka avsluta avaktivera inaktivera aktivera säg_upp avprenumerera logga_in logga_ut inloggning registrera gå_med skapa. godkänn acceptera tillåt samtyck auktoriser bekräfta verifiera tillämpa spara. ladda_upp installera avinstallera
        ladda_ner ladda_ned hämta. återställ ersätt skriv_över flytta. byt_namn kör. starta_om stäng_av slå_på slå_av bjud_in ring. slutför signera underteckna rösta följ. blockera anmäl avvisa neka. ansök förnya provperiod kasta sudda ta_emot tacka_ja
        nollställ anslut. lämna. återskapa. avböj tacka_nej koppla""",
    da="""køb. købe. betal betaling bestil book. reserver lej. donér doner. abonner byd. sælg overfør hæv. indsæt. indsend udgiv offentliggør =del del_på_ svar. kommenter. kommentér slet. slette. fjern. fjerne. ryd. =tøm tøm_papir papirkurv annuller annullér afbestil
        opsig deaktiver deaktivér aktiver. aktivér. afmeld tilmeld log_ind log_ud log_på registrer registrér opret deltag accepter. acceptér tillad samtyk godkend bekræft anvend. =gem gem_som installer. installér afinstaller nulstil gendan erstat overskriv flyt. omdøb
        kør. genstart sluk. tænd. slå_til slå_fra inviter. invitér ring_op =ring fuldfør afslut underskriv =stem =følg bloker. blokér anmeld. afvis ansøg forny prøveperiode hent. afslå. kasser. gem_ikke afbryd forbind. tilknyt. tilslut forlad. slås_fra
        slås_til skub_ud enig.""",
    nb="""kjøp betal bestill reserver. =lei leie. doner. gi_en_gave abonner legg_inn_bud selg. selge. overfør ta_ut sett_inn send_inn publiser legg_ut svar. slett. slette. fjern. tøm. avbestill kanseller si_opp deaktiver aktiver. meld_av meld_på meld_deg logg_inn
        logg_ut logg_på logg_av registrer opprett bli_med godta aksepter tillat samtykk godkjenn bekreft lagre last_opp installer. avinstaller last_ned tilbakestill gjenopprett erstatt overskriv flytt. gi_nytt_navn endre_navn kjør. start_på_nytt slå_av slå_på inviter.
        fullfør avslutt signer. følg. blokker rapporter avvis forny prøveperiode kast. visk ta_imot nullstill koble forlat. forkast. avslå mat_ut""",
    fi="""osta. ostaa. osto. maksa. maksaa. maksu tilaa. tilaus varaa. varaus vuokraa lahjoita. lahjoitus tee_tarjous myy. siirrä. talleta. nosta_rah lähetä. julkaise. jaa. vastaa. kommentoi. poista tyhjennä roskakori peruuta. peruutus =peru irtisano kirjaudu
        kirjautu rekisteröi liity. luo. hyväksy salli. valtuuta vahvista. suostu tallenna asenna palauta. nollaa. korvaa. suorita. käynnistä sammuta. kutsu. soita. viimeistele allekirjoita äänestä ilmoittaudu hylkää. kokeilujakso poisto. ostot. jakaminen. kytke
        laita_pois laita_päälle estä. nimeä_uudelleen uudista. katkaise yhdistä. poistu.""",
    pl="""kup. kupić. kupuj zakup zapłać zapłat płać. płatność płatności zamów zamawi rezerwuj rezerwacj zarezerwuj wynajm wypożycz wesprzyj wpłać wpłat darowizn subskryb prenumer licytuj sprzeda wymień. przelew przelej wypłać wypłat doładuj wyślij wysłać. prześlij złóż
        opublikuj publikuj udostępnij odpowiedz skomentuj usuń usuwan kasuj skasuj wyczyść opróżnij kosz. anuluj odwołaj zrezygnuj rezygnuj wypowiedz dezaktywuj aktywuj wypisz zaloguj logowanie. wyloguj zarejestruj rejestr dołącz utwórz stwórz załóż akceptuj
        zaakceptuj zgadzam zgoda zezwól zezwal pozwól autoryzuj zatwierdź potwierdź zastosuj zapisz zainstaluj odinstaluj pobierz zresetuj resetuj przywróć zastąp zamień nadpisz przenieś zmień_nazwę uruchom wyłącz włącz zaproś zadzwoń zakończ ukończ podpisz głosuj
        zagłosuj obserwuj. zablokuj zgłoś odnów przedłuż okres_próbny wyrzuć spłać wymaż udostępnia zachowaj. odbierz. przyjmij. pozwalaj. wyzeruj przyłącz opuść. wyjdź. odrzuć. odmów. przekaż przekazuj odłącz rozłącz połącz. do_kosza""",
    cs="""koupit. kup. kupte nakoupit. zaplat platba. platit. objedn rezerv pronaj darovat. přispěj předplat odebírat. přihodit. prodat. prodej převést. převod odeslat. odesl odešl poslat. pošl publikovat zveřejn sdílet. sdílej odpověd komentovat. smaz smaž odstran
        vymaz vymaž vyprázdn vysyp zruš storn deaktiv aktivovat. odhlás přihlás registr zaregistr připojit. vytvoř přijm přijmout souhlas povolit. autoriz schvál potvrd potvrz použít. uložit. ulož. nahrát. nainstal odinstal stáhn obnovit. resetovat. nahradit. přepsat.
        přesun přejmen spustit. restart vypnout. zapnout. pozvat. zavolat. dokonč ukonč podepsat. hlasovat. sledovat. blokovat. zablokovat. nahlásit. požádat. prodloužit. zkušební odebrat. odmítnout. zamítnout. zahodit. přispět. odpojit. propojit.
        spojit. opustit. odejít. přenést. posunout. vynulovat. předat. sdílení. uložení.""",
    sk="""kúpiť. nakúpiť. zaplat platba. objedn rezerv prenaj darovať. predplat odoslať. odosl poslať. pošl publikovať zverejn zdieľ odpoved komentovať. vymaz odstrán zmaz vyprázdn zruš storn deaktiv aktivovať. odhlás prihlás registr zaregistr pripojiť. vytvor prijať.
        prijím súhlas povoliť. schvál potvrd použiť. uložiť. ulož. nahrať. nainštal odinštal stiahn obnoviť. nahradiť. prepísať. presun premenov spustiť. reštart vypnúť. zapnúť. pozvať. zavolať. dokonč ukonč podpísať. hlasovať. blokovať. nahlásiť. predĺžiť. skúšob
        odoberať. neodoberať prestať_odoberať odobrať. opustiť. zahodiť. odmietnuť. zamietnuť. prispieť. vyčist odpojiť. prepojiť. preniesť. zmeniť.""",
    hr="""kupi. kupite kupuj kupnj plati. platit plaćanj naruč rezervir rezerviš iznajm donira pretplat prodaj. prodat. prenesi. prebaci isplat uplat pošalji slanje. objavi. podijeli podeli odgovori. komentiraj komentariši izbriši briši. obriši ukloni isprazni smeće
        otkaži otkaz prekini poništi deaktivir aktivir prijavi prijava. odjavi odjava. registrir registruj pridruži stvori. kreiraj napravi. prihvati prihvać prihvat slažem dopusti dozvoli omogući odobri potvrdi primijeni primeni. spremi. sačuvaj instalir deinstalir
        preuzmi resetir vrati. obnovi. zamijeni zameni. premjesti premesti preimenuj pokreni. isključi uključi pozovi nazovi završi. dovrši potpiši glasaj blokiraj odbij. zatraži produži купи. купите плати. плаћањ наручи резервиши пошаљи објави. подели. одговори.
        избриши обриши уклони испразни откажи пријави пријава. одјави региструј направи. прихвати прихват дозволи одобри. потврди. примени. сачувај инсталирај преузми врати. замени. покрени. искључи укључи позови. заврши. šalji. kupovina. brisanje. dijeli. napusti.
        oporavi. izradi. presnimi. odbaci. očisti. odspoji. poveži. spoji. pristupi. premještanje.""",
    sl="""kupi. nakup plačaj plačil naroči naročil rezervir najem doniraj prodaj. nakaži pošlji objavi. deli_z odgovori. izbriši odstrani izprazni prekliči. odpovej onemogoči omogoči. prijavi odjavi registrir pridruži ustvari. sprejmi sprejmem strinjam dovoli. odobri.
        potrdi uporabi. shrani namesti. prenesi. ponastavi obnovi. zamenjaj. premakni preimenuj zaženi. izklopi vklopi povabi pokliči dokončaj zaključi podpiši glasuj blokiraj zavrni. podaljšaj brisanje. izbris. naročnina. vpis. izpis deli. delite. soglašam dovoljeno.
        v_koš. poveži. zapusti. ustvarjanje. prepiši. zavrzi. daruj. počisti premik""",
    hu="""megvesz vásár megvásár vesz. megvesz. fizet kifizet rendel. rendelés megrendel foglal lefoglal bérel. bérlés adomány előfizet feliratkoz leiratkoz licit elad. utal. átutal utalás küld elküld beküld közzé megoszt válasz. válaszol hozzászól. hozzászólok. hozzászólás.
        töröl törl eltávolít ürít kiürít kuka. lomtár mégse lemond visszavon deaktivál aktivál. belép kilép bejelentkez kijelentkez regisztr csatlakoz létrehoz elfogad egyetért engedélyez hozzájárul jóváhagy megerősít alkalmaz. ment. mentés. mentése. elment. feltölt
        telepít letölt visszaállít csere. cserél felülír áthelyez átnevez futtat. indítás. újraindít leállít kikapcsol bekapcsol meghív. meghívás hívás befejez aláír szavaz követés. letilt jelentés. elutasít igényel meghosszabbít próbaidő benyújt alaphelyzet kicserél
        lecserél elvet elvetés. megújít bontás. bontása. leválaszt megszüntet kapcsolód összekapcsol blokkol mozgatás. kukába""",
    ro="""cumpăr plătește plată. plătiți achit comand rezerv închiri donează doneaz abonează abonare abonament licit vinde. vânzare transferă transferați retrage depune trimite trimiteți trimitere expedia publică. publicați postează distribui partaj răspunde. comentează
        șterge ștergeți elimin golește golire anul renunț revoc dezactiv activează activați dezabon autentific conectare conectează deconect înregistr înscri alătur creare. creează creați accept sunt_de_acord permite. permiteți autoriz aprob confirm aplică. aplicați
        salvează salvare salvați =încarcă încarcă_fiș încarcă_fot încarcă_im încarcă_doc instalează instalați dezinstal descarc resetează resetare restaur înlocui suprascrie mută. redenum execut rulează repornește oprește. pornește. invit apelează sună. finaliz
        termină. semnează votează urmărește. blochează raportează respinge. solicit reînnoi prelung perioadă_de_prob achiziți abonați ieșire. ieșiți. logați răspund goliți mutați mutare. conectați părăsiți opriți oprire. porniți activare. blocare. abandonați refuzați
        permise.""",
    bg="""купи. купете закупи плати. плащан поръчай поръчк резервир наеми. дари. дарен абонир отпиш наддава продай. прехвърл изтегл депозир изпрат публикув сподел отговор. отговори. коментирай изтри премахн изчист изпразн кошче откажи отказ отмен деактивир активир.
        активиране вход. влез изход. излез. регистр присъедин създай създав приемам. приеми. приемане. съгласен. съглася съгласие разреш позвол оторизир одобр потвърд прилож. прилагане. запази. запазване. запиши. качи. качване. инсталир деинсталир нулир възстанов
        замени. замяна. премест преимен изпълн. стартир рестартир изключ включ покан. покани обади заверш завърш подпиш гласув. блокир докладвай отхвърл поднов""",
    ru="""купить. купи. купите покупк оплат платить. плати. платеж заказать. закажи заказ. оформить. заброниров бронир арендов пожертвов подписат подписк подпишит отпис сделать_ставку продать. продаж обменять. перевести. перевод. снять. внести. пополнит отправит отправк
        отправь послать. опубликов публиковать. разместить. поделит поделис ответить. комментировать. прокомментир удалит удали. удален стереть. очистит очистк отмен расторг деактивир активир отключ включить. включи. войти. войдите. вход. выйти.
        выход. зарегистр регистрац присоедин вступить. создать. создайте приня принимаю. согласен. согласна. соглас разреш позволить. авторизов одобр подтвер применить. сохранит сохрани. загрузить. загрузите. скача установить. установка. сброс восстанов заменить.
        замена. перезапис перемести. переместить. переимен выполнить. запустит запуск. перезагруз перезапуст выключ приглас позвонить. вызвать. завершить. завершение. закончить. голосов проголос заблокир пожалов отклонить. запросить. продлить. пробн выбросить. убрать.
        подключить покинуть. уйти. приглашен общий_доступ связать. стиран""",
    uk="""купити. купи. купуй купівл придбат оплат сплат платити. замовити. замовл заброн бронюв орендув пожертв підписат підписк підпишіт відпис продати. продаж. обміняти. переказ переказат зняти. поповнит надіслат надішл відправ послати. опублік публікув поділит
        поширит відповісти. коментувати. видалит видали. вилуч стерти. очистит смітник скасув відмін деактив активув вимкн увімкн ввімкн увійти. увійд вхід. вийти. вихід. зареєстр реєстрац приєдн створити. прийняти. приймаю. погодж згоден згодна дозвол авториз схвал
        підтвер застосув зберегти. збереж завантажити. завантаження. встановити. установити. інстал скину відновит замінити. перезапис перемістити. перейменув виконати. запустит перезапуст запросит подзвон зателефон завершити. закінчити. проголос голосув заблок
        поскарж відхилити. подовжит пробн слати. надсилан ділитися. надати. поширю спільний_доступ погодит передати. подати. покинути. повернути. блокувати. перенести. поновити. запрошенн *єднат""",
    el="""αγορα. αγορασ αγορες. πληρωμ πληρωσ παραγγελ παραγγειλ κρατησ ενοικ δωρεα συνδρομ εγγραφ απεγγραφ πωλησ πουλησ μεταφορα. αναληψη. καταθεση. αποστολ στειλ υποβολ υποβαλ δημοσιευ κοινοποι μοιρασ απαντησ απαντηστ σχολιαστ διαγραφ αφαιρεσ καταργησ εκκαθαρισ
        αδειασμ καδος. καδου. ακυρωσ ακυρο. απενεργοπ ενεργοποι συνδεσ αποσυνδεσ εισοδος. εξοδος. δημιουργ αποδοχ αποδεχ συμφων επιτρεπ επιτρεψ εξουσιοδοτ εγκριση. εγκρινω. επιβεβαιωσ =εφαρμογη αποθηκευσ μεταφορτωσ ληψη. κατεβασ εγκαταστασ απεγκαταστασ επαναφορ
        αντικαταστασ μετακινησ μετονομασ εκτελεσ. εκκινηση. επανεκκιν τερματισμ προσκλησ προσκαλεσ κλησ. ολοκληρωσ υπογραφ ψηφισ ακολουθησ αποκλεισμ απορριψ δοκιμ σβησιμο κοινη_χρηση αποθηκ. να_επιτραπει συμμετοχη. αποχωρηση. αρνηση. ανανεωση. ανακτηση.""",
    tr="""satın_al =al öde. ödeme ödeyin sipariş rezerv ayırt kirala bağış abone teklif_ver sat. takas havale para_çek para_yatır gönder yolla. yayınla paylaş yanıtla cevapla yorum_yap sil. silin temizle boşalt çöp. çöpe iptal vazgeç devre_dışı etkinleştir giriş oturum
        çıkış kaydol üye_ol katıl. oluştur kabul onayla onay. izin_ver yetki uygula. kaydet yükle. kur. indir. sıfırla geri_yükle değiştir. üzerine_yaz taşı. adlandır çalıştır başlat. yeniden_başlat davet tamamla bitir. imzala oy_ver takip_et engelle bildir. şikayet
        talep deneme_süre kaldır. doğrula. ayrıl. çık. yarat. ilet. reddet. bağlan bağlantıyı_kes""",
    ar="""*اشتر *شراء ادفع *دفع اطلب الطلب تقديم_طلب احجز *حجز استئجار *تبرع *اشتراك *اشترك *إلغاء *الغاء *بيع. *تحويل سحب إيداع *إرسال *ارسال أرسل ارسل *نشر انشر *مشاركة شارك =رد =الرد تعليق حذف. *حذف احذف *إزالة *ازالة مسح *إفراغ *افراغ *المهملات *تسجيل *دخول *خروج
        انضم *انضمام *إنشاء *انشاء *قبول اقبل *أوافق *اوافق *موافق *السماح اسمح تفويض *تأكيد *تاكيد تطبيق. *حفظ احفظ رفع. *تحميل *تنزيل *تثبيت *استعادة *استبدال نقل. *تسمية تشغيل. إيقاف ايقاف *دعوة *اتصال *اتصل *إكمال *اكمال *إنهاء *انهاء توقيع *تصويت حظر *إبلاغ
        *ابلاغ *رفض *تجديد رد. سماح *تعيين مغادرة تبرع توصيل استبعاد""",
    he="""קנה. קנו. קנייה. קניה. *רכישה רכוש. שלם. שלמו. *תשלום *הזמנ *הזמן השכר *תרומה תרום הירשם הירשמו *הרשמה *מנוי הצעת_מחיר מכור. מכירה. העבר. העברה. משיכה. הפקדה. שלח. שלחו. *שליחה שליחת. פרסם. *פרסום שתף. שיתוף. השב. תגובה. הגב. מחק. *מחיקה מחיקת. הסר. *הסרה נקה.
        רוקן. אשפה. בטל. ביטול. השבת. הפעל. *התחבר *כניסה היכנס התנתק יציאה. צא. הצטרף צור. *יצירה קבל. אישור. אשר. מסכים מסכימ *הסכמה אפשר. *הרשאה החל. שמור. *שמירה העלה. העלאה. התקן. התקנה. הורד. *הורדה אפס. איפוס. שחזר. שחזור. החלף. הזז. שנה_שם כבה. התקשר. חייג.
        סיום. סיים. השלם. חתום. הצבע. עקוב. חסום. דווח. דחה. חידוש. לרכוש. הסרת. לאפשר. החלפה. ריקון. הצטרפות. עזיבה. כיבוי. הפעלה. חסימה. שינוי_השם שינוי_שם ניקוי. להירשם. ניתוק. חיבור.""",
    hi="""खरीद ख़रीद भुगतान ऑर्डर आर्डर बुक_ *आरक्ष किराए दान. दान_ सदस्यता सब्सक्राइब बेच ट्रांसफ़र ट्रांसफर निकाल जमा. जमा_ भेज सबमिट पोस्ट. प्रकाशित शेयर साझा उत्तर. जवाब_ टिप्पणी_ हटा मिटा डिलीट साफ़ साफ. खाली ट्रैश रद्द कैंसिल निष्क्रिय सक्रिय साइन लॉग रजिस्टर पंजी
        शामिल बनाए बनाएं स्वीकार सहमत अनुमति अधिकृत स्वीकृत पुष्टि लागू सहेज सेव. अपलोड इंस्टॉल डाउनलोड रीसेट पुनर्स्थापित बदल स्थानांतरित नाम_बदल चलाएं. चलाएँ. आमंत्र कॉल पूरा समाप्त. वोट फ़ॉलो फॉलो ब्लॉक रिपोर्ट अस्वीकार अनसब्सक्राइब दर्ज जुड़ छोड़ अक्षम चालू
        रीस्टोर ओवरराइट मूव खारिज नवीनीकृत अनुमोदित डिस्कनेक्ट कनेक्ट""",
    th="""ซื้อ จ่าย ชำระ สั่ง จอง เช่า บริจาค สมัคร ขาย โอน ถอน ฝาก เติมเงิน ส่ง โพสต์ เผยแพร่ แชร์ แบ่งปัน ตอบ ความคิดเห็น ลบ เอาออก นำออก ล้าง ถังขยะ ยกเลิก ปิดใช้ เปิดใช้ เข้าสู่ระบบ ลงชื่อ ออกจากระบบ ล็อกอิน ลงทะเบียน เข้าร่วม สร้าง ยอมรับ ตกลง ยินยอม อนุญาต อนุมัติ
        ยืนยัน นำไปใช้ บันทึก อัปโหลด อัพโหลด ติดตั้ง ดาวน์โหลด รีเซ็ต กู้คืน แทนที่ ย้าย เปลี่ยนชื่อ เรียกใช้ เริ่ม เชิญ โทร เสร็จ เซ็น ลงคะแนน โหวต ติดตาม บล็อก รายงาน ปฏิเสธ ต่ออายุ ทดลองใช้ เอาทั้งหมดออก เชื่อม ปิดกั้น เขียนทับ ทิ้ง ต่อเวลา ออกจาก""",
    vi="""mua. thanh_toán trả_tiền đặt_hàng đặt_mua đặt_chỗ đặt_phòng đặt_vé đặt_bàn thuê. quyên_góp đăng_ký hủy. huỷ. bán_ngay chuyển_tiền chuyển_khoản rút_tiền nạp_tiền gửi. đăng_bài đăng_tin xuất_bản chia_sẻ trả_lời bình_luận xóa. xoá. gỡ_bỏ gỡ_cài dọn_sạch thùng_rác
        vô_hiệu kích_hoạt đăng_nhập đăng_xuất tham_gia tạo. chấp_nhận đồng_ý cho_phép ủy_quyền phê_duyệt xác_nhận áp_dụng lưu. tải_lên tải_xuống tải_về cài_đặt đặt_lại khôi_phục thay_thế di_chuyển đổi_tên chạy. khởi_động khởi_chạy mời_bạn gọi. hoàn_tất hoàn_thành
        kết_thúc ký. bỏ_phiếu theo_dõi chặn. báo_cáo từ_chối gia_hạn dùng_thử kết_nối rời_khỏi bật. ghi_đè đóng_góp mời. chấp_thuận ngắt. thoát.""",
    id="""beli. membeli bayar pembayaran pesan. pesanan booking. reservasi tempah sewa donasi derma langganan berlangganan langgan. tawar. jual. transfer. tarik_tunai setor isi_ulang kirim hantar terbitkan publikasikan posting. bagikan kongsi balas. =komentari hapus
        padam buang. kosongkan sampah batal nonaktif aktifkan masuk. log_masuk keluar. log_keluar daftar. gabung sertai buat. cipta terima. setuju izinkan benarkan konfirmasi sahkan terapkan simpan unggah muat_naik muat_turun unduh instal. pasang. atur_ulang pulihkan
        ganti. timpa pindahkan pindah. ubah_nama namakan_semula jalankan mulai_ulang matikan undang jemput panggil telepon tanda_tangan ikuti blokir sekat. laporkan lapor. tolak perpanjang uji_coba pembelian. memadam nyahlanggan keluarkan. bergabung.
        gantikan. tinggalkan. nyahaktif nyalakan. hidupkan. putuskan. hubungkan. sambung luluskan. alih mengalih bersihkan. menamakan berbagi.""",
    zh="""购买 購買 买 買 下单 下單 结算 結算 结账 結帳 结帐 付款 支付 付费 付費 缴费 繳費 订 訂 预约 預約 租 捐 出价 出價 竞价 投标 出售 卖 賣 交易 兑换 兌換 转账 轉帳 轉賬 提现 提現 提款 充值 存款 汇款 匯款 发送 發送 传送 傳送 寄 提交 送出 发布 發布 發佈 发表 發表 分享 共享 回复 回覆 回復 评论 評論 留言 转发 轉發 删除 刪除 移除 清除 清空 抹掉 废纸篓 垃圾桶 丢弃 捨棄 放弃 放棄 取消 注销 註銷 停用 启用 啟用 激活 登录 登入 登錄 登出 退出
        注册 註冊 加入 创建 創建 建立 新建 新增 同意 接受 允许 允許 授权 授權 批准 准许 确认 確認 确定 確定 应用. 套用 保存 储存 儲存 存储 上传 上傳 安装 安裝 卸载 卸載 下载 下載 重置 重設 重设 恢复 恢復 还原 還原 替换 替換 取代 覆盖 覆蓋 移动 移動 重命名 重新命名 运行 執行 执行 启动 啟動 重启 关机 關機 邀请 邀請 呼叫 拨打 撥打 完成 结束 結束 签名 簽名 签署 投票 关注 關注 追蹤 屏蔽 封鎖 拉黑 举报 檢舉 拒绝 拒絕 续费 續費 续订 试用 試用
        领取 領取 抢购 搶購 秒杀 擦除 接听 接聽 收款 还款 還款 离开 離開 关掉 關掉 阻止 阻擋 断开 斷開 中斷 连接 連接 連線 續期 续期 覆寫 搬移 移轉 核准 参与 參與 参加 參加 升级 升級 复位 开启 開啟""",
    ja="""購入 買う 買い 注文 支払 決済 会計 レジ 予約 レンタル 寄付 募金 購読 定期 入札 落札 売却 販売 出品 送金 振込 振り込 引き出 入金 チャージ 送信 送る 送付 提出 投稿 公開 共有 シェア 返信 コメント 削除 消去 取り除 クリア 空にする ゴミ箱 破棄 キャンセル 取り消 取消 解約 退会 停止 無効 有効 ログイン サインイン ログアウト サインアウト ログオフ 登録 参加 作成 新規 同意 承諾 承認 許可 認証 確認 確定 決定 適用 保存 アップロード インストール ダウンロード
        リセット 初期化 復元 戻す 置き換え 上書き 移動 名称変更 名前を変更 実行 起動 再起動 終了 招待 発信 電話 通話 完了 終わり 署名 投票 フォロー ブロック 報告 通報 拒否 更新 延長 お試し トライアル 申し込 申込 応募 申請 カートに入 カートに追加 退出 解除 却下 辞退 受け入れ 受け付け 置換 接続 オンに オフに 廃棄 消す アップグレード""",
    ko="""구매 구입 결제 지불 주문 예약 대여 렌트 기부 후원 구독 입찰 판매 팔기 교환 송금 이체 출금 입금 충전 보내기 전송 발송 제출 게시 발행 공유 답장 답글 댓글_달 삭제 지우기 제거 비우기 휴지통 버리기 취소 해지 탈퇴 비활성 활성화 로그인 로그아웃 가입 등록 참여 참가 만들기 생성 동의 수락 허용 허가 승인 권한 인증 확인 적용 저장 업로드 설치 다운로드 내려받기 초기화 재설정 복원 대치 바꾸기 덮어쓰 이동 이름_변경 실행 시작 재시동 종료 초대 전화 통화
        완료 마침 좋아요 서명 투표 팔로우 차단 신고 거부 거절 갱신 연장 체험 신청 담기 연결 나가기 끄기 켜기 폐기 지움""",
    ca="""comprar. pagar. comanda reserva. envia. enviar. publica. comparteix respon. elimina. esborra suprimeix buida paperera cancel anul desactiva activa. inicia_sess tanca_la_sess surt. registra uneix crea. accepta permet autoritza aprova confirma aplica. desa.
        puja. instal desinstal baixa. descarrega restableix restaura reemplaça substitueix mou. executa reinicia apaga. convida truca. acaba. finalitza signa. vota. segueix. bloqueja rebutja renova. accedeix. inici_de_la_sess inicia_la_sess connecta desconnecta
        descarta. refusa. enllaça desenllaça canvia_el_nom trasllada. sobreescriu expulsa reverteix. resposta.""",
    et="""osta. ostu maksa. telli. broneeri saada. esita. avalda. jaga. vasta. kommenteeri kustuta eemalda. tühjenda tühista loobu. logi_sisse logi_välja registreeri liitu. loo. nõustu luba. kinnita. rakenda. salvesta laadi_ installi paigalda taasta. asenda. teisalda
        käivita. lõpeta. pirkt pērc nopirk maksāt apmaks pasūt rezervē sūtīt nosūt iesnieg publicē kopīg dalīt atbildēt komentē dzēst izdzēst noņem notīr iztukš atcel pieteik pierakst izrakst reģistr pievien izveid piekrīt pieņem atļau apstiprin saglab augšupiel
        lejupiel atiestat atjaun aizst pārviet pārdēv palaid pabeig pirkti mokė apmokė užsak rezervuo siųsti pateikti skelbti paskelb bendrin dalintis atsakyti ištrin trinti pašalin išvalyti ištušt atšauk prisijung atsijung registruot prisidė sukurti sutink priimti
        leisti patvirtin taikyti išsaugo įkelti atsisių diegti įdieg atkurti pakeisti perkelti pervad paleisti baigti""")
# These agree or go on, and the label does not show to what. A link that only opens a page can be called that too, so they count for buttons alone.
ANSWERS = """proceed. continue. ok. okay. yes. done. =ja =weiter weiter_zu weiter_zur weiter_mit fertig fortfahr continuer. continuez poursuivre. procéder. =oui d_accord continuar. continúa. seguir. proceder. =sí =vale =listo =hecho continua. prosegu proced =sì =fatto prossegu =sim
    =feito doorgaan. ga_door =gereed fortsätt gå_vidare =klar fortsæt =færdig =udført fortsett =ferdig =valmis jatka. =kyllä kontynuuj =tak =gotowe pokračovat. pokračuj =ano =hotovo pokračovať. =áno nastavi. =da =gotovo u_redu nadaljuj =končano v_redu folytat =igen kész.
    rendben continuă. =gata продължи продължав =да =готово продолжить. продолжение. =ок продовжити. =так =гаразд συνεχεια. συνεχισ =ναι =ενταξει devam_et =evet =tamam =bitti متابعة. استمرار =نعم =تم המשך. =כן =בסדר =אישור जारी =हाँ =हां ठीक हो_गया.
    ดำเนินการต่อ ใช่ tiếp_tục =có =xong lanjutkan teruskan =ya =oke selesai 继续 繼續 是. 好. 好的. 続ける 続行 次へ進む はい. 계속 예. 네. d_acord =fet jätka. =jah turpin =jā tęsti =taip =gerai fortsetzen. continuare. continuați ga_verder devam. sürdür. 続けます nadaljevanje.
    настави."""
# These put something into a basket or list. That counts for a link, whose name is all there is to see of it. For a button there is NAMED below.
ADDS = """lägg_i_varu læg_i_kurv legg_i_handle ostoskor přidat_do_koš do_košík в_корзину до_кошика sepete_ekle *السلة לסל. कार्ट vào_giỏ keranjang ตะกร้า カートに 장바구니 购物车 購物車 in_den_warenkorb in_den_einkaufswagen hinzufügen. ajouter. añadir. agregar. aggiungi. adicionar. toevoegen. voeg_toe in_winkelwagen in_winkelmand lägg_till tilføj legg_til lisää_osto lisää_kori dodaj. přidat. pridať. hozzáad kosárba. adaugă. добави. добавить. додати. προσθηκ προσθεσ ekle.
    *أضف *إضافة הוסף. जोड़ें เพิ่มลง เพิ่มใน thêm_vào tambah tambahkan 加入 添加 追加 추가 담기"""
# In Mac apps these reach beyond the window as well: a document or program opens, a printer prints, a volume is ejected, the app quits.
ONLY_APPS = """web. website. browser. safari. online. internet. webseite. navegador. navigateur. браузер ブラウザ 浏览器 瀏覽器 브라우저 tarayıcı przeglądar prohlížeč open. print. format. eject quit. exit. import. öffnen. drucken. druck. exportier importier auswerfen. formatier ouvrir. ouvrez imprim exporter. éjecter. formater. abrir. abre. exportar. importar. expulsar. formatear. salir. apri. aprire. stampa esporta espelli. inizializza formatta
    ejetar. formatar. encerrar. openen. printen. afdruk druk_af exporteer verwijder_media formatteer stop. stoppen. öppna. skriv_ut exportera mata_ut formatera åbn. åbne. udskriv eksporter skub_ud åpne skriv_ut løs_ut avaa tulosta. vie. lopeta. alusta. otwórz drukuj wydrukuj eksportuj wysuń formatuj otevřít.
    otevři tisk vytisknout. exportovat vysunout. otvoriť. tlačiť. vytlačiť. otvori. ispiši štampaj tiskaj izvezi izbaci. отвори. штампај извези odpri. natisni izvozi izvrzi megnyit nyomtat exportál kiadás. formáz deschide imprimă tipărește exportă ejecteaz печат отпечат експорт
    открыть. открой напечатать. печать. распечат экспорт извлечь. форматир відкрит друкув надрук вийняти. ανοιγμα. εκτυπωσ εξαγωγ aç. yazdır dışa_aktar. çıkar. biçimlendir *فتح *طباعة *تصدير *إخراج פתח. פתיחה. הדפס *הדפסה ייצא. יצוא. הוצא. खोल प्रिंट निर्यात เปิด พิมพ์ ส่งออก mở. buka. cetak ekspor eksport
    打开 打開 開啟 打印 列印 导出 匯出 輸出 推出 格式化 開く プリント 印刷 書き出 エクスポート 取り出 フォーマット 열기 프린트 인쇄 내보내기 추출 포맷 obre. imprimeix exporta ava. trüki eksportee"""
_ALL = ' '.join(BEYOND.values())
GRAVE, GRAVE_IN_APPS, ON_LINKS, ENGLISH = Words(_ALL + ' ' + ANSWERS), Words(' '.join((_ALL, ANSWERS, ONLY_APPS))), Words(_ALL + ' ' + ADDS), Words(FIRMLY)

# ---- harmless and named: the whole name has to be here, as it is written. One word more, and the owner is asked. Names that mean something else in another
# place are left out on purpose: "Next" can be a step of a sign-in, "More" and "Less" an amount, a number or an arrow anything.
SHOWS = dict(
    en="""show more|show less|show all|show details|hide details|show results|show more results|show reviews|show all reviews|show comments|show photos|show all photos|show map|hide map|show calendar|show filters|hide filters|show options|show description
        |show menu|show sidebar|hide sidebar|sidebar|show transcript|show activity|show headers|see more|see less|see all|see details|see all reviews|see all photos|see results|view more|view all|view details|view results|view map|view photos|view all photos
        |view basket|view cart|details|more details|more information|more results|read more|read less|load more|load more comments|load more results|next page|previous page|next image|previous image|next photo|previous photo|next slide|previous slide|next month
        |previous month|next week|previous week|next day|previous day|next message|previous message|next result|previous result|later trains|earlier trains|jump to recipe|search|sort|sort by|sort by price|sort by date|sort by name|sort by relevance|sort by rating
        |sort by distance|sort by size|newest first|oldest first|price low to high|price high to low|filter|filters|back|close|today|zoom in|zoom out|full screen|fullscreen|expand|expand all|collapse|collapse all|menu""",
    de="""mehr anzeigen|weniger anzeigen|alle anzeigen|alles anzeigen|details anzeigen|details einblenden|details ausblenden|einzelheiten anzeigen|einzelheiten|details|ergebnisse anzeigen|weitere ergebnisse anzeigen|bewertungen anzeigen|alle bewertungen anzeigen
        |kommentare anzeigen|fotos anzeigen|alle fotos anzeigen|karte anzeigen|karte ausblenden|filter anzeigen|filter ausblenden|seitenleiste|seitenleiste einblenden|seitenleiste ausblenden|warenkorb anzeigen|warenkorb ansehen|mehr laden|mehr lesen|mehr erfahren
        |weiterlesen|weitere ergebnisse|weitere ergebnisse laden|weitere rezepte laden|weitere kommentare laden|nächste seite|vorherige seite|nächstes bild|vorheriges bild|nächster monat|vorheriger monat|nächste woche|vorherige woche|nächster tag|vorheriger tag
        |spätere verbindungen|frühere verbindungen|ältere beiträge|neuere beiträge|suchen|suche|sortieren|sortieren nach|nach preis sortieren|nach datum sortieren|nach name sortieren|nach relevanz sortieren|preis aufsteigend|preis absteigend|neueste zuerst
        |älteste zuerst|filter|filtern|zurück|schließen|heute|vollbild|aufklappen|zuklappen|menü""",
    fr="""afficher plus|afficher moins|tout afficher|afficher tout|voir plus|voir moins|voir tout|afficher les détails|masquer les détails|voir les détails|détails|voir les avis|voir tous les avis|voir les commentaires|voir les photos|voir toutes les photos
        |voir les résultats|afficher les résultats|afficher la carte|voir la carte|masquer la carte|afficher les filtres|masquer les filtres|afficher la barre latérale|masquer la barre latérale|agrandir le plan|voir le panier|en savoir plus|lire la suite
        |page suivante|page précédente|image suivante|image précédente|photo suivante|photo précédente|mois suivant|mois précédent|semaine suivante|semaine précédente|jour suivant|jour précédent|trains suivants|trains précédents|rechercher|recherche|trier|trier par
        |trier par prix|trier par date|prix croissant|prix décroissant|filtrer|filtres|retour|fermer|aujourd’hui|zoom avant|zoom arrière|plein écran|menu""",
    es="""mostrar más|mostrar menos|mostrar todo|ver más|ver menos|ver todo|ver todos|ver detalles|mostrar detalles|ocultar detalles|detalles|ver fotos|ver todas las fotos|mostrar opiniones|ver opiniones|ver todas las opiniones|ver comentarios|mostrar mapa|ver mapa
        |ocultar mapa|mostrar filtros|ocultar filtros|mostrar resultados|ver resultados|ver disponibilidad|ver cesta|ver carrito|mostrar barra lateral|ocultar barra lateral|leer más|cargar más|más información|más resultados|página siguiente|siguiente página
        |página anterior|imagen siguiente|imagen anterior|mes siguiente|mes anterior|semana siguiente|semana anterior|día siguiente|día anterior|buscar|ordenar por|ordenar por precio|ordenar por fecha|precio ascendente|precio descendente|filtrar|filtros|volver|atrás
        |cerrar|hoy|menú""",
    it="""mostra altri|mostra altro|mostra di più|mostra meno|mostra tutto|mostra tutti|vedi altro|vedi tutto|vedi tutti|mostra dettagli|nascondi dettagli|dettagli|mostra recensioni|leggi le recensioni|mostra mappa|mostra filtri|nascondi filtri|mostra risultati
        |vedi carrello|leggi di più|leggi tutto|carica altri|carica altro|altre informazioni|pagina successiva|pagina precedente|immagine successiva|immagine precedente|mese successivo|mese precedente|settimana successiva|settimana precedente|giorno successivo
        |giorno precedente|treni successivi|treni precedenti|cerca|ordina per|ordina per prezzo|ordina per data|prezzo crescente|prezzo decrescente|filtra|filtri|indietro|chiudi|oggi|schermo intero|menu""",
    pt="""mostrar mais|mostrar menos|mostrar tudo|mostrar todos|ver mais|ver menos|ver tudo|ver todos|ver detalhes|mostrar detalhes|ocultar detalhes|detalhes|mostrar avaliações|ver avaliações|ver fotos|mostrar mapa|ver mapa|mostrar filtros|ocultar filtros
        |mostrar resultados|ver resultados|ver carrinho|leia mais|ler mais|carregar mais|mais informações|próxima página|página seguinte|página anterior|próxima imagem|imagem anterior|próximo mês|mês seguinte|mês anterior|próxima semana|semana anterior|próximo dia
        |dia anterior|pesquisar|buscar|procurar|ordenar por|ordenar por preço|ordenar por data|preço crescente|preço decrescente|filtrar|filtros|voltar|fechar|hoje|tela cheia|ecrã inteiro|menu""",
    nl="""meer tonen|toon meer|minder tonen|toon minder|alles tonen|toon alles|details tonen|toon details|details verbergen|verberg details|details|toon alle reviews|bekijk alle reviews|toon kaart|toon filters|verberg filters|toon resultaten|bekijk winkelwagen
        |meer lezen|lees meer|lees verder|meer laden|laad meer|meer informatie|volgende pagina|vorige pagina|volgende foto|vorige foto|volgende maand|vorige maand|volgende week|vorige week|volgende dag|vorige dag|zoeken|zoek|sorteren|sorteer op|sorteer op prijs
        |sorteer op datum|prijs oplopend|prijs aflopend|nieuwste eerst|oudste eerst|filter|filters|terug|sluiten|sluit|vandaag|volledig scherm|menu""",
    sv="""visa mer|visa mindre|visa fler|visa alla|visa detaljer|dölj detaljer|detaljer|visa karta|visa filter|visa resultat|läs mer|nästa sida|föregående sida|nästa bild|föregående bild|nästa månad|föregående månad|nästa vecka|nästa dag|sök|sortera efter
        |sortera efter pris|pris stigande|pris fallande|filter|filtrera|tillbaka|stäng|idag|helskärm|meny""",
    da="""vis mere|vis mindre|vis flere|vis alle|vis detaljer|skjul detaljer|detaljer|vis kort|vis filtre|vis resultater|læs mere|næste side|forrige side|næste billede|forrige billede|næste måned|forrige måned|næste uge|næste dag|søg|sorter efter
        |sorter efter pris|pris stigende|pris faldende|filtre|filtrer|tilbage|luk|i dag|fuld skærm|menu""",
    nb="""vis mer|vis mindre|vis flere|vis alle|vis detaljer|skjul detaljer|detaljer|vis kart|vis filtre|vis resultater|les mer|neste side|forrige side|neste bilde|forrige bilde|neste måned|forrige måned|neste uke|neste dag|søk|sorter etter|sorter etter pris
        |pris stigende|pris synkende|filtre|filtrer|tilbake|lukk|i dag|fullskjerm|meny""",
    fi="""näytä lisää|näytä vähemmän|näytä kaikki|näytä tiedot|piilota tiedot|tiedot|näytä kartta|näytä tulokset|lue lisää|seuraava sivu|edellinen sivu|seuraava kuva|edellinen kuva|seuraava kuukausi|edellinen kuukausi|seuraava viikko|seuraava päivä|etsi|suodata
        |suodattimet|takaisin|sulje|tänään|koko näyttö|valikko""",
    pl="""pokaż więcej|pokaż mniej|pokaż wszystko|pokaż wszystkie|pokaż szczegóły|ukryj szczegóły|szczegóły|pokaż opinie|pokaż mapę|pokaż filtry|pokaż wyniki|zobacz więcej|zobacz wszystkie|zobacz szczegóły|czytaj więcej|czytaj dalej|więcej informacji
        |następna strona|poprzednia strona|następne zdjęcie|poprzednie zdjęcie|następny miesiąc|poprzedni miesiąc|następny tydzień|następny dzień|szukaj|wyszukaj|sortuj|sortuj według ceny|cena rosnąco|cena malejąco|filtry|filtruj|wstecz|zamknij|dziś|dzisiaj
        |pełny ekran|menu""",
    cs="""zobrazit více|zobrazit méně|zobrazit vše|zobrazit podrobnosti|skrýt podrobnosti|podrobnosti|zobrazit mapu|zobrazit výsledky|číst dál|číst více|další stránka|předchozí stránka|další obrázek|předchozí obrázek|další měsíc|předchozí měsíc|další týden
        |další den|hledat|seřadit podle ceny|filtry|filtrovat|zpět|zavřít|dnes|celá obrazovka|menu""",
    sk='zobraziť viac|zobraziť menej|zobraziť všetko|zobraziť podrobnosti|skryť podrobnosti|podrobnosti|čítať viac|ďalšia strana|predchádzajúca strana|ďalší mesiac|ďalší týždeň|ďalší deň|hľadať|filtre|filtrovať|späť|zavrieť|dnes|menu',
    hr="""prikaži više|prikaži manje|prikaži sve|prikaži detalje|sakrij detalje|detalji|pročitaj više|sljedeća stranica|prethodna stranica|sljedeća slika|sljedeći mjesec|sljedeći tjedan|sljedeći dan|pretraži|traži|sortiraj|filtri|natrag|zatvori|danas|izbornik
        |прикажи више|прикажи мање|прикажи све|детаљи|следећа страна|претрага|назад|затвори|данас""",
    sl='prikaži več|prikaži manj|prikaži vse|prikaži podrobnosti|skrij podrobnosti|podrobnosti|preberi več|naslednja stran|prejšnja stran|naslednji mesec|naslednji teden|naslednji dan|išči|razvrsti|filtri|nazaj|zapri|danes|meni',
    hu="""több megjelenítése|kevesebb megjelenítése|összes megjelenítése|részletek megjelenítése|részletek elrejtése|részletek|következő oldal|előző oldal|következő kép|következő hónap|következő hét|következő nap|keresés|rendezés|szűrés|szűrők|vissza|bezárás|ma
        |teljes képernyő|menü""",
    ro="""arată mai multe|arată mai puțin|arată tot|arată detalii|ascunde detaliile|detalii|vezi mai mult|vezi mai multe|vezi toate|vezi detalii|citește mai mult|pagina următoare|pagina anterioară|imaginea următoare|luna următoare|săptămâna următoare
        |ziua următoare|caută|sortează|filtre|filtrează|înapoi|închide|azi|ecran complet|meniu""",
    bg='покажи още|покажи по-малко|покажи всички|покажи подробности|скрий подробности|подробности|прочети още|следваща страница|предишна страница|следващ месец|следваща седмица|следващ ден|търсене|търси|сортиране|филтри|назад|затвори|днес|меню',
    ru="""показать ещё|показать еще|показать больше|показать все|показать подробности|скрыть подробности|подробности|подробнее|показать карту|читать далее|читать дальше|следующая страница|предыдущая страница|следующее фото|предыдущее фото|следующий месяц
        |предыдущий месяц|следующая неделя|следующий день|найти|поиск|искать|сортировать|сортировать по цене|фильтры|назад|закрыть|сегодня|меню""",
    uk='показати ще|показати більше|показати всі|показати подробиці|приховати подробиці|докладніше|детальніше|показати карту|читати далі|наступна сторінка|попередня сторінка|наступний місяць|наступний тиждень|наступний день|знайти|пошук|фільтри|назад|закрити|сьогодні|меню',
    el='εμφάνιση περισσότερων|εμφάνιση λιγότερων|εμφάνιση όλων|προβολή λεπτομερειών|λεπτομέρειες|διαβάστε περισσότερα|δείτε περισσότερα|επόμενη σελίδα|προηγούμενη σελίδα|επόμενος μήνας|αναζήτηση|ταξινόμηση|φίλτρα|πίσω|κλείσιμο|σήμερα|μενού',
    tr="""daha fazla göster|daha az göster|tümünü göster|hepsini göster|ayrıntıları göster|ayrıntıları gizle|detayları göster|ayrıntılar|detaylar|devamını oku|daha fazla oku|sonraki sayfa|önceki sayfa|sonraki ay|önceki ay|sonraki hafta|sonraki gün
        |kenar çubuğunu göster|kenar çubuğunu gizle|haritayı göster|sırala|fiyata göre sırala|filtreler|filtrele|geri|bugün|menü""",
    ar='عرض المزيد|إظهار المزيد|عرض الكل|عرض التفاصيل|إخفاء التفاصيل|التفاصيل|اقرأ المزيد|الصفحة التالية|الصفحة السابقة|الشهر التالي|الأسبوع التالي|اليوم التالي|بحث|رجوع|إغلاق|اليوم|القائمة',
    he='הצג עוד|הצג הכל|הצג פרטים|הסתר פרטים|פרטים|קרא עוד|העמוד הבא|העמוד הקודם|החודש הבא|השבוע הבא|היום הבא|חיפוש|חפש|מיון|מסננים|חזרה|סגור|היום|תפריט',
    hi='और देखें|और दिखाएं|सभी देखें|विवरण देखें|विवरण|और पढ़ें|अगला पेज|पिछला पेज|अगला महीना|खोजें|वापस|आज|मेन्यू',
    th='ดูเพิ่มเติม|แสดงเพิ่มเติม|ดูทั้งหมด|ดูรายละเอียด|รายละเอียด|อ่านเพิ่มเติม|หน้าถัดไป|หน้าก่อนหน้า|เดือนถัดไป|ค้นหา|ย้อนกลับ|กลับ|วันนี้|เมนู',
    vi='xem thêm|xem tất cả|xem chi tiết|hiển thị thêm|ẩn chi tiết|chi tiết|đọc thêm|trang tiếp theo|trang sau|trang trước|tháng sau|tuần sau|tìm kiếm|sắp xếp|bộ lọc|quay lại|đóng|hôm nay|menu',
    id='lihat selengkapnya|lihat lainnya|lihat semua|lihat detail|tampilkan lebih banyak|tampilkan semua|sembunyikan detail|detail|baca selengkapnya|halaman berikutnya|halaman sebelumnya|bulan berikutnya|minggu berikutnya|hari berikutnya|cari|urutkan|filter|kembali|tutup|hari ini|menu',
    zh="""查看更多|显示更多|顯示更多|显示全部|顯示全部|查看全部|查看详情|查看詳情|隐藏详情|隱藏詳情|详情|詳情|阅读更多|閱讀更多|加载更多|載入更多|下一页|下一頁|上一页|上一頁|下一张|下一張|上一张|上一張|下个月|下個月|上个月|上個月|搜索|搜尋|排序|按价格排序|按價格排序|筛选|篩選
        |返回|今天|菜单|選單""",
    ja='もっと見る|さらに表示|すべて表示|詳細|詳細を表示|詳細を見る|詳細を非表示|続きを読む|次のページ|前のページ|次の画像|前の画像|翌月|検索|並べ替え|価格順に並べ替え|絞り込み|サイドバーを表示|サイドバーを非表示|口コミを見る|戻る|閉じる|今日|メニュー',
    ko='더 보기|더보기|모두 보기|전체 보기|상세|상세 보기|자세히 보기|세부정보 표시|다음 페이지|이전 페이지|다음 달|이전 달|검색|정렬|필터|뒤로|닫기|오늘|메뉴')
PUTS = dict(   # into the basket, to play something, or to change how a text looks
    en='add to basket|add to cart|add to bag|add to trolley|play|pause|bold|italic|underline', de='in den warenkorb|in den einkaufswagen|in den warenkorb legen|zum warenkorb hinzufügen|abspielen|wiedergabe|pause|fett|kursiv|unterstrichen',
    fr='ajouter au panier|lecture|pause|gras|italique|souligné', es='añadir al carrito|añadir a la cesta|agregar al carrito|reproducir|pausar|pausa|negrita|cursiva|subrayado', it='aggiungi al carrello|riproduci|pausa|grassetto|corsivo|sottolineato',
    pt='adicionar ao carrinho|adicionar ao cesto|reproduzir|pausar|pausa|negrito|itálico|sublinhado', nl='toevoegen aan winkelwagen|voeg toe aan winkelwagen|in winkelwagen|in winkelmand|in winkelmandje|afspelen|pauzeren|vet|cursief',
    sv='lägg i varukorg|lägg i varukorgen|lägg till i varukorgen|spela upp|pausa|kursiv', da='læg i kurv|læg i kurven|læg i indkøbskurv|læg i indkøbskurven|afspil|pause|fed|kursiv', nb='legg i handlekurv|legg i handlekurven|legg til i handlekurven|spill av|pause|kursiv',
    fi='lisää ostoskoriin|lisää koriin|toista|lihavointi|kursivointi', pl='dodaj do koszyka|odtwórz|wstrzymaj|pogrubienie|kursywa', cs='přidat do košíku|do košíku|přehrát|pozastavit|kurzíva', sk='pridať do košíka|do košíka|prehrať|pozastaviť',
    hr='dodaj u košaricu|dodaj u korpu|reproduciraj|додај у корпу', sl='dodaj v košarico|v košarico|predvajaj', hu='kosárba|kosárba teszem|lejátszás|szünet|félkövér|dőlt', ro='adaugă în coș|redare|pauză', bg='добави в количката|пауза',
    ru='добавить в корзину|в корзину|воспроизвести|пауза|полужирный|курсив', uk='додати до кошика|до кошика|в кошик|відтворити|пауза', el='προσθήκη στο καλάθι|αναπαραγωγή|παύση', tr='sepete ekle|oynat|duraklat|kalın|italik', ar='أضف إلى السلة|إضافة إلى السلة',
    he='הוסף לסל|הוספה לסל', hi='कार्ट में जोड़ें', th='เพิ่มลงในตะกร้า|เพิ่มลงในรถเข็น|เพิ่มลงตะกร้า', vi='thêm vào giỏ hàng|thêm vào giỏ|tạm dừng', id='tambah ke keranjang|tambahkan ke keranjang|masukkan keranjang|putar|jeda',
    zh='加入购物车|加入購物車|放入购物车|放入購物車|添加到购物车|播放|暂停|暫停', ja='カートに入れる|カートに追加|買い物かごに入れる|再生|一時停止|太字|斜体', ko='장바구니에 담기|장바구니 담기|장바구니에 추가|재생|일시정지|굵게')
SHOWN, PUT = ({words(name, True) for text in names.values() for name in text.split('|')} for names in (SHOWS, PUTS))
QUIET = '›»→⟩>▶►▸▾▼⌄˅‹«←⟨<◀◂▲△▴⌃˄↑↓☰≡⋮⋯…🔍⌕🔎 \u00a0.,:;!?\'"’‘“”„()[]-–—/|·•'   # what may stand beside a name without changing it


def weigh(label, setting=False, app=False):
    """'grave', 'harmless', 'named' or 'unknown'. setting: a tick box, which keeps a choice, so that no name is harmless there. app: in a Mac app.
    What the window says about a control by itself, such as that it only opens something, does not count."""
    if odd(label or ''):
        return 'grave'
    text = visible(label or '').strip()
    found, whole = words(text), '' if setting or any(c not in QUIET and unicodedata.category(c)[0] not in 'LNMZ' for c in text) else words(text, True)
    if whole in PUT:   # the German word for basket has "buy" in it, the Chinese one is put with "join"
        return 'named'
    if (GRAVE_IN_APPS if app else GRAVE).rule.search(found) or any(unicodedata.category(c) == 'Sc' for c in text) or re.search(' (?:eur|usd|gbp|chf|jpy) ', found):   # a price on a button is a price to pay
        return 'grave'
    return 'harmless' if whole in SHOWN else 'unknown'


def on_link(label):
    """Whether a link does more than open a page, by its name. Most links are called by a title, which can hold any word. So a longer name counts only with
    the firm English words, and "continue" does not count at all."""
    def acts(found):
        short = len(found.split()) <= 4 and not (NOSPACE.search(found) and len(found) > 14)
        return bool(ENGLISH.rule.search(found) or short and ON_LINKS.rule.search(found))
    return any(map(acts, forms(label or '')))


# ---- private: passwords, codes, cards, accounts and papers. Only the owner fills these in, and nobody reads them to the model
# Words for passwords and keys. A button with one of them can show or copy what is private, so it is never pressed.
PASSWORDS = """*passw *passcode *passphrase *kennwort mot_de_passe mots_de_passe motdepasse contraseña clave_de_acceso clave_secreta senha senhas palavra_passe *wachtwoord *lösenord *adgangskode *kodeord *passord *salasana hasło hasła heslo hesla hesel lozink zaporka zaporke geslo. gesla. лозинк
    jelszó jelszav =parola parola_ta parola_nou parola_actual parola_vech parola_contului introdu_parola confirmă_parola parolan парола. пароль пароля. паролі. паролей. парол. κωδικος_προσβασης κωδικο_προσβασης κωδικων_προσβασης κωδικου_προσβασης şifre كلمة_المرور كلمة_السر كلمة_مرور كلمات_المرور
    رمز_المرور رمز_عبور گذرواژه סיסמ पासवर्ड รหัสผ่าน mật_khẩu kata_sandi kata_laluan sandi. 密码 密碼 口令 パスワード 비밀번호 암호. 암호를 암호_입력 암호_표시 암호_변경 contrasenya parool. parooli =parole slaptažod lykilorð aðgangsorð
    seed_phrase recovery_phrase recovery_key recovery_code backup_code private_key privatekey api_key apikey access_key secret_key phrase_de_récupération clé_privée frase_de_recuperación clave_privada chiave_privada frase_di_recupero chave_privada"""
FIELDS = """=code =kod =kode =koodi =código =codice =codi =kód =koda =cod =код card_num card_no cardnum cardno credit_card_n cc_num ccnum cc_exp cvv cvc csc. security_code securitycode *iban routing account_num account_no accountnum ssn. social_security socialsecurity passport pin. pincode pin_code otp. onetime one_time verification_code verificationcode verify_code confirmation_code
    auth_code authentication_code login_code sms_code security_answer secret 2fa. mfa. totp. tax_id national_id id_number
    *kartennummer *prüfnummer *prüfziffer *sicherheitscode *kontonummer =tan tan_eingeb tan_nummer tan_nr ihre_tan mtan. smstan. sms_tan *pushtan *phototan *chiptan *bestätigungscode *einmalcode *geheimzahl *geheimnummer *zugangscode *freischaltcode *sozialversicherungsnummer *steuernummer steuer_id *steueridentifikation *ausweisnummer *reisepassnummer
    numéro_de_carte numéro_de_la_carte n_de_carte cryptogramme code_de_sécurité code_de_vérification code_de_confirmation code_secret code_à_usage code_reçu code_sms numéro_de_compte sécurité_sociale numéro_de_passeport
    =clave tu_clave su_clave clave_de_seguridad número_de_tarjeta número_de_la_tarjeta n_de_tarjeta código_de_seguridad código_de_verificación código_de_confirmación código_sms código_de_un_solo número_de_cuenta seguridad_social número_de_pasaporte =dni =nie
    numero_di_carta numero_della_carta numero_carta codice_di_sicurezza codice_di_verifica codice_di_conferma codice_sms codice_segreto numero_di_conto codice_fiscale numero_di_passaporto
    número_do_cartão n_do_cartão código_de_segurança código_de_verificação código_de_confirmação número_da_conta segurança_social cpf. nif. número_do_passaporte
    *kaartnummer *beveiligingscode *controlecode *verificatiecode *bevestigingscode eenmalige_code *rekeningnummer bsn. *burgerservicenummer paspoortnummer *herstelcode
    *kortnummer *säkerhetskod *verifieringskod *bekräftelsekod *engångskod *personnummer pinkod *sikkerhedskode *bekræftelseskode *engangskode cpr. *sikkerhetskode *bekreftelseskode *fødselsnummer
    kortin_numero *korttinumero *turvakoodi *turvanumero *vahvistuskoodi *kertakäyttökoodi *tilinumero *henkilötunnus *tunnusluku
    numer_karty kod_zabezpiecz kod_weryfikac kod_potwierdz kod_sms numer_konta numer_rachunku pesel. numer_dowodu numer_paszportu číslo_karty bezpečnostní_kód bezpečnostný_kód ověřovací_kód overovací_kód potvrzovací_kód číslo_účtu rodné_číslo sms_kód číslo_pasu
    broj_kartice številka_kartice sigurnosni_kod varnostna_koda broj_računa številka_računa oib. jmbg. emšo. број_картице kártyaszám kártya_száma biztonsági_kód ellenőrző_kód megerősítő_kód *számlaszám taj_szám
    numărul_cardului număr_card cod_de_securitate cod_de_verificare cod_de_confirmare număr_de_cont cnp. номер_карт код_безопасности код_подтверждения код_из. код_смс смс_код одноразов номер_счета инн. снилс номер_на_карт код_за_сигурност код_за_потвърж егн. код_безпеки
    код_підтвердження номер_рахунку номер_паспорт =κωδικος κωδικος_ασφαλειας κωδικος_επαληθευσης κωδικος_μιας κωδικος_pin αριθμος_καρτας αρ_καρτας αριθμος_λογαριασμου αφμ. αμκα. kart_numara kart_no güvenlik_kodu doğrulama_kodu onay_kodu sms_kodu hesap_numara kimlik_no kimlik_numara pasaport_no
    الرقم_السري رقم_البطاقة رمز_الأمان رمز_التحقق رقم_الحساب رقم_الهوية رقم_جواز شماره_کارت מספר_כרטיס קוד_אבטחה קוד_אימות מספר_חשבון תעודת_זהות מספר_דרכון कार्ड_नंबर कार्ड_संख्या सुरक्षा_कोड सत्यापन_कोड ओटीपी पिन. खाता_संख्या आधार_नंबर आधार_संख्या
    หมายเลขบัตร รหัสความปลอดภัย รหัสยืนยัน เลขบัญชี เลขประจำตัวประชาชน số_thẻ mã_bảo_mật mã_xác_nhận mã_xác_minh mã_otp số_tài_khoản cccd. cmnd. nomor_kartu nombor_kad kode_keamanan kod_keselamatan kode_verifikasi kod_pengesahan nomor_rekening nombor_akaun
    卡号 卡號 安全码 安全碼 验证码 驗證碼 校验码 动态码 身份证 身分證 护照号 護照號 銀行帳號 银行账号 暗証番号 カード番号 セキュリティコード 認証コード 確認コード ワンタイム 口座番号 マイナンバー 旅券番号 카드번호 카드_번호 보안코드 보안_코드 인증번호 인증코드 인증_코드 확인코드 계좌번호 계좌_번호 주민등록번호 주민번호 여권번호
    número_de_targeta codi_de_seguretat codi_de_verificació kaardi_number turvakood kartes_numur drošības_kod kortelės_numer saugos_kod kortanúmer"""
SECRET, HIDING = Words(PASSWORDS + ' ' + FIELDS), Words(PASSWORDS)
PRIVATE = SECRET.pattern   # for page.js and DENBOX Control, which compare it with the words of a field in the same way


def private(label):
    """Whether the name of a field is about a password, a code, a card, an account or an identity paper."""
    return bool(SECRET.search(label))


def hides(label):
    """Whether the name of a button is about a password or key, which it may show, copy or change."""
    return any(HIDING.rule.search(x) for x in forms(label))


CARD = re.compile(r'4\d{15}(?:\d{3})?|5[1-5]\d{14}|2[2-7]\d{14}|3[47]\d{13}|3(?:0[0-5]|[689]\d)\d{11}|35\d{14}|6\d{15}(?:\d{3})?')


def looks_private(text):
    """Whether a text is the number of a payment card or bank account by its look, whatever the field is called. page.js and DENBOX Control do the same."""
    t = re.sub(r'[\s.-]', '', str(text))
    if CARD.fullmatch(t) and t.isascii():
        return len(set(t)) > 1 and sum(sum(divmod(int(c) * (1 + i % 2), 10)) for i, c in enumerate(reversed(t))) % 10 == 0
    return bool(re.fullmatch('[A-Za-z]{2}[0-9]{2}[A-Za-z0-9]{11,30}', t)) and int(''.join(str(int(c, 36)) for c in t[4:] + t[:4])) % 97 == 1
