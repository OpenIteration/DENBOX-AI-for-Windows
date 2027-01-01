// Runs in the shared tab, apart from the page's own scripts, and only when DENBOX AI asks for something there. page.js reads and acts by the same rules as in DENBOX's
// own browser. This file looks first, each time, whether that may happen now: the same site, the same account, no private step. What it says about the account is a sum, never a name.
globalThis.denboxTab ??= (() => {
  const squash = (t, n = 200) => String(t || '').replace(/\s+/g, ' ').trim().slice(0, n)
  const seen = e => { const r = e.getBoundingClientRect(); return r.width > 2 && r.height > 2 && e.checkVisibility({ opacityProperty: true, visibilityProperty: true }) }
  function* all(select, root = document) { for (const e of root.querySelectorAll('*')) { if (e.matches(select)) yield e; if (e.shadowRoot) yield* all(select, e.shadowRoot) } }

  // ---- a private step: signing in, a card, a code. Nothing is read while the person is at one
  const PART = /(?:credit|debit).?card|card.?(?:number|no\b|holder|details|input|entry|form|field|payment|data)|cvc|cvv|expir|security.?code|\b3-?ds|3-?d.?secure|\bacs\b|payment.?(?:field|element|form|input|method)|(?:hosted|secure).?(?:field|input|payment)|\biban\b|one.?time.?(?:code|pass|pin)|passcode/i
  const TILL = /(?:^|\.)(?:stripe\.com|adyen\.com|braintreegateway\.com|braintree-api\.com|paypal\.com|checkout\.com|klarna\.com|squarecdn\.com|squareup\.com|worldpay\.com|cardinalcommerce\.com|mollie\.com|cybersource\.com|authorize\.net|spreedly\.com|rapyd\.net|computop\.com|datatrans\.com|six-payment-services\.com|amazonpay\.com|shopifyinc\.com|shopifycs\.com|shop\.app|bluesnap\.com|paymentus\.com|2checkout\.com|paddle\.com|recurly\.com|chargebee\.com|verygoodvault\.com|basistheory\.com|evervault\.com|tokenex\.com|payu\.\w+|razorpay\.com|mercadopago\.com|mercadolibre\.com|sagepay\.com|opayo\.\w+|nets\.eu|payone\.com|heidelpay\.com|unzer\.com|riverty\.com|riskified\.com|affirm\.com|afterpay\.com|bolt\.com|primer\.io|forter\.com|paymentsos\.com|globalpay\.com|heartlandportico\.com|nmi\.com|elavon\.\w+|wpstn\.com|ingenico\.com|wirecard\.com|paysafe\.com|moneris\.com|bamboraeurope\.com|bambora\.com|przelewy24\.pl|tpay\.com|iyzipay\.com|payplug\.com|alma\.eu|scalapay\.com|buckaroo\.nl|multisafepay\.com|icepay\.com|vivapayments\.com)$/i
  const VAULT = /(?:^|[.-])(?:pci|pay|payments?|cards?|vault|hosted-?fields|secure-?fields)(?=[.-])/i   // how such a service often calls its own computers
  const FIELD = /card.?(?:number|no\b|holder)|cvc|cvv|security.?code|field.?container|secure.?(?:field|input)|\b3-?ds|\biban\b|one.?time.?(?:code|pass|pin)|passcode/i   // a frame for a field, whatever else it is called
  const SIGN = /button|banner|message|messaging|badge|logo|\bmark\b|metrics|controller/i   // a button or an advertisement of a payment service, as many product pages have it
  const PLAIN = /(?:^|\.)(?:youtube|youtube-nocookie|vimeo|dailymotion|wistia|tiktok|instagram|facebook|doubleclick|googlesyndication|adnxs|criteo)\.(?:com|net)$/i   // videos and advertisements, whatever their titles talk about
  const ROBOT = /recaptcha|hcaptcha|turnstile|challenges\.cloudflare|arkoselabs|captcha/i   // asks whether a person is there. page.js tells that (gate)
  const BANK = /(?:^|[/_-])(?:challenge|3ds\w*|acs)(?:$|[/_.?-])/i, ENTER = /(?:^|[/_-])(?:sign.?in|log.?in)(?:$|[/_.?-])/i
  /// What a frame of the page is for: 'payment', 'password', or '' for anything else.
  function frame(f) {
    let host = ''; let path = ''; try { const u = new URL(f.src || f.data || 'about:blank', location.href); host = u.hostname; path = u.pathname } catch { }
    const says = [f.title, f.name, f.id, f.getAttribute('aria-label'), path].join(' ')
    if (PLAIN.test(host) || ROBOT.test(host + path) || /captcha|cloudflare security challenge/i.test(f.title) || /^accounts\.google\.com$/i.test(host) && /^\/gsi\//.test(path)) return ''
    if (FIELD.test(says) || !SIGN.test(says) && (PART.test(says) || TILL.test(host) || host !== location.hostname && VAULT.test(host) || [path, f.name, f.id].some(t => BANK.test(t || '')) || /challenge/i.test(f.title) && /bank|3.?d|secure|authenti|verif/i.test(f.title))) return 'payment'
    return !SIGN.test(says) && [path, f.name, f.id].some(t => ENTER.test(t || '')) ? 'password' : ''
  }
  async function hush() {
    let e = document.activeElement; while (e?.shadowRoot?.activeElement) e = e.shadowRoot.activeElement
    if (e?.localName === 'iframe' && e.src && document.hasFocus()) { let own = false; try { own = new URL(e.src).origin === location.origin } catch { } if (!own) return 'frame' }
    if (e && (e.matches('input,textarea') || e.isContentEditable)) {
      const S = window[Symbol.for('denbox')] ||= { n: 0, refs: new Map(), ids: new WeakMap(), once: new WeakSet() }
      let n = S.ids.get(e); if (!n) { n = ++S.n; S.ids.set(e, n); S.refs.set(n, new WeakRef(e)) }
      if (e.type === 'password' || S.once.has(e) || (await denboxPage('describe', n)).secret) return 'field'
    }
    const { private: why } = await denboxPage('private'); if (why) return why   // one private field that can be seen makes the whole page private
    for (const f of all('iframe,frame,object,embed')) { const r = f.getBoundingClientRect(); if (r.width > 20 && r.height > 10 && seen(f)) { const what = frame(f); if (what) return what } }
    return ''
  }

  // ---- which account the page shows
  const PLACE = /account|profile|user|customer|member|konto|profil|kunde|compte|cuenta|avatar|greeting|sign.?(?:in|out)|log.?(?:in|out)/i
  const ASIDE = /service|support|help|hilfe|contact|kontakt|imprint|impressum/i, OTHERS = /review|testimonial|comment|feedback|rating|bewertung|kommentar|\bavis\b|reseña|opinion|recensi/i   // where a shop speaks of itself, and where other people speak
  const GREET = /^(?:hello|hi|hey|welcome(?: back)?|good (?:morning|afternoon|evening)|hallo|guten (?:tag|morgen|abend)|willkommen(?: zurück)?|bonjour|bonsoir|salut|hola|ciao|ol[áa])\b[,!:]?\s+(.{1,60})$/iu
  const NAMED = /\b(?:signed in as|logged in as|account of|account:|angemeldet als|eingeloggt als|konto von|konto:|connecté en tant que|sesión iniciada como)\s*(.{1,60})$/iu
  const OWNED = /^(\p{L}[\p{L}\p{M} .-]{0,40}?)['’]s (?:account|profile)$/iu
  const NOBODY = /^(?:guest|there|stranger|visitor|customer|member|friend|user|you|back|gast|kunde|invité|invitado|to\b.*|(?:please )?(?:sign|log).?(?:in|on|up)\b.*|register\b.*|anmelden\b.*|einloggen\b.*|bitte\b.*|identifiez.*|iniciar\b.*)$/i
  // Words of a greeting that is an advertisement and names nobody: “Welcome offer”, “Hello free shipping”.
  const CHEERS = /[%€$£¥\d]\s*(?:%|off\b)|[€$£¥]|(?<!\p{L})(?:i|i['’]m|it|is|are|was|were|these|those|have|bought|ich|wir|ist|offers?|sales?|free|shipping|delivery|gifts?|deals?|discounts?|savings?|save|orders?|first|new|now|today|here|everyone|all|your|our|we|the|this|shoppers?|shop|store|customers?|members?|guests?|rewards?|club|bonus|angebote?|gratis|kostenlos|versand|rabatte?|neue?[nrs]?|ihre?|unsere?|alle|zusammen|willkommensangebot|offres?|soldes?|livraison|gratuite?|notre|votre|nos|vos|tous|ofertas?|env[ií]o|nuestr[oa]s?|tod[oa]s|offerta|sconto|spedizione|tutti)(?!\p{L})/iu
  const DESK = /^(?:help|info|support|service|contact|contacto|contatti|sales|kontakt|hello|hallo|hi|office|orders?|no.?reply|shop|store|team|mail|e?mail|press|presse|jobs|careers|care|customers?|customer.?(?:care|service)|kunden.*|bestellung(?:en)?|verkauf|admin|privacy|datenschutz|webmaster|returns?|billing|feedback|marketing|news(?:letter)?|enquir(?:y|ies)|inquir(?:y|ies)|ayuda|aide|hilfe|assistenza|atencion.*)$/i   // of a shop, not of a person
  const MAIL = /[\p{L}\p{N}._%+-]+@[\p{L}\p{N}-]+(?:\.[\p{L}\p{N}-]+)+/u
  const INTO = /^(?:(?:hello|hi|welcome|hallo)[,!]? )?(?:please )?(?:sign ?in|log ?in|log ?on|sign ?in or (?:register|join|create.*)|log ?in or .*|sign ?in \/ .*|anmelden|einloggen|se connecter|s'identifier|iniciar sesión|accedi|inloggen)$/i
  const OUT = /^(?:sign ?out|log ?out|log ?off|abmelden|ausloggen|se déconnecter|déconnexion|cerrar sesión|esci|uitloggen)$/i
  const tidy = t => squash(t, 80).normalize('NFKC').toLowerCase().replace(/^[\s,.!:;(]+|[\s,.!:;)]+$/g, '')
  const decodeURI_ = t => { try { return decodeURIComponent(t) } catch { return t } }
  function who() {
    let name = '', mail = '', into = false, out = false, sure = false; const looked = new Set(), written = new Set()   // sure: it is said in words that somebody is signed in. A greeting alone does not say it: some pages greet whoever was there last. written: addresses to write to
    const own = a => { const d = a.split('@')[1], h = location.hostname; return h === d || h.endsWith('.' + d) || d.endsWith('.' + h.replace(/^www\./, '')) }
    // An address is the account's only where it stands for somebody: alone in the place of the account, or in “Signed in as …”. Not one to write to, and none of the shop's own.
    const whose = (t, place) => {
      const a = tidy(t.match(MAIL)?.[0]); if (!a) return ''
      if (NAMED.test(t) && (tidy(t.match(NAMED)[1]).startsWith(a) || !written.has(a) && !DESK.test(a.split('@')[0]))) return a
      const alone = tidy(t) === a || tidy(t.match(GREET)?.[1]) === a, beside = GREET.test(t) && tidy(t.match(GREET)[1]).replace(a, '').split(' ').length < 5
      return (alone && (place || GREET.test(t)) || beside) && !written.has(a) && !DESK.test(a.split('@')[0]) && !own(a) ? a : ''
    }
    const nobody = n => NOBODY.test(n) || CHEERS.test(n) || !/\p{L}/u.test(n) || n.split(' ').length > 5 || location.hostname.split('.').some(l => l.length > 2 && l.replace(/-/g, '') === n.replace(/[^\p{L}\p{N}]/gu, ''))
    const take = (t, place) => {
      t = squash(t, 160); if (!t) return
      if (!mail && (mail = whose(t, place)) && NAMED.test(t)) sure = true
      if (!name) { const m = t.match(GREET) || t.match(NAMED) || t.match(OWNED), n = m ? tidy(m[1].replace(MAIL, '').split(/[!?|•·(,;:–—]|\s-\s|\.\s|\s(?=\d)/)[0].replace(/\s(?:your|my|ihr|mein|you|du|sie|vous|tienes|tiene|hai)(?!\p{L}).*$/iu, '')) : ''; if (n && !nobody(n)) { name = n; sure ||= NAMED.test(t) || OWNED.test(t) } }
    }
    const aside = (e, what, most) => { for (let n = 0; e && n < most; e = e.parentElement, n++) if (!/^(?:a|button|body|html)$/.test(e.localName) && what.test(e.id + ' ' + (e.getAttribute('class') || ''))) return true; return false }
    const head = e => !!e.closest('header,nav,[role="banner"],[role="navigation"]')
    const others = e => !head(e) && (aside(e, OTHERS, 8) || !!e.closest('article,blockquote,[itemprop="review"]') || aside(e, ASIDE, 4))
    const lines = (e, place) => { if (looked.has(e)) return; looked.add(e); const t = squash(e.innerText, 1000); if (t.length > 300 || MAIL.test(t) && aside(e, ASIDE, 4) && !NAMED.test(t) || others(e)) return; for (const l of [...String(e.innerText).split('\n'), t, e.getAttribute('aria-label'), e.title]) take(l, place) }
    for (const e of all('a,button,summary,[role="button"],[role="menuitem"]')) {
      const label = squash(e.innerText || e.textContent || e.getAttribute('aria-label') || e.title, 80)
      if (OUT.test(label)) out = true   // also one in a menu that is closed
      if (seen(e) && INTO.test(label)) into = true
      if (/^mailto:/i.test(e.getAttribute('href') || '')) for (const t of [decodeURI_(e.getAttribute('href').slice(7).split('?')[0]), label]) { const a = tidy(t.match(MAIL)?.[0]); if (a) written.add(a) }
    }
    for (const e of all(':is([id],[class],[href],[aria-label],[data-testid],[title]):not(form)')) if (PLACE.test([e.id, e.getAttribute('class'), e.getAttribute('href')?.split('?')[0], e.getAttribute('aria-label'), e.getAttribute('data-testid'), e.title].join(' ')) && !/^(?:html|body|main|form|input|textarea|select|article)$/.test(e.localName) && seen(e)) lines(e, true)
    for (const top of all('header,nav,[role="banner"],[role="navigation"]')) for (const e of top.querySelectorAll('*')) if (!e.childElementCount && seen(e)) lines(e)
    if (into && !out && !sure) name = mail = ''   // the page asks somebody to sign in and lets nobody out: what looked like a greeting or an address is not of a person who is signed in
    return { state: name || mail ? 'named' : into && !out ? 'out' : out ? 'in' : 'unknown', name, mail }
  }
  async function marks(salt) {
    const v = who(), out = { state: v.state }, code = new TextEncoder(), key = await crypto.subtle.importKey('raw', code.encode(String(salt)), { name: 'HMAC', hash: 'SHA-256' }, false, ['sign'])
    for (const k of ['name', 'mail']) if (v[k]) out[k] = [...new Uint8Array(await crypto.subtle.sign('HMAC', key, code.encode(k + '\n' + v[k])))].map(b => b.toString(16).padStart(2, '0')).join('').slice(0, 32)
    return out
  }
  /// Whether the page still shows the account it was shared with. tabshare.py (differs) has the same rule and decides once more; here it keeps the text in the tab.
  function differs(was, now) {
    if (was.state === 'named') { const both = ['mail', 'name'].filter(k => was[k] && now[k]); return both.some(k => was[k] !== now[k]) ? 'other' : both.length ? '' : now.state === 'out' ? 'out' : 'unsure' }
    if (was.state === 'out') return now.state === 'named' || now.state === 'in' ? 'other' : was.left && now.state === 'unknown' ? 'new' : ''
    return now.state === 'out' ? 'out' : was.left || was.state === 'unknown' && now.state !== 'unknown' ? 'new' : ''   // left: somebody was signed out, or signing in, or another account showed up, since it was shared
  }

  // ---- the looks before and after each step
  // Many shops draw the name of the account a moment after the page. On a page that is still young nobody is called signed out before that moment is over.
  const YOUNG = 4000
  async function settledMarks(q) {
    for (;;) {
      const now = await marks(q.salt), why = q.marks ? differs(q.marks, now) : now.state === 'named' || now.state === 'in' ? '' : 'unsure'
      if (!why || why === 'other' || performance.now() > YOUNG) { now.why = why; return now }
      await new Promise(r => setTimeout(r, 150))
    }
  }
  async function may(q) {
    if (location.origin !== q.origin) return { elsewhere: true }
    const why = await hush(); if (why) return { private: why }
    const { why: _, ...now } = await settledMarks(q), account = differs(q.marks, now)
    if (account) return { account, marks: now }
    return q.url !== undefined && deed(q.url) ? { pays: true } : { ok: true, marks: now }
  }
  const TEXT = 200000
  // ---- what may be pressed. A page can call a button what it likes, in any language. So only a name that is known to be harmless is pressed (webforms.py, known), and only if nothing else speaks against it:
  // its other names, where it leads, what its form sends. All the rest is left to the person.
  const D = denboxPays, plain = t => D.words(t).trim(), letters = t => /\p{L}/u.test(t)
  const totals = () => { const t = document.body.innerText; return !D.later.test(t) && t.split('\n').some(l => D.total.test(l) && /[1-9]/.test(l) && D.amount.test(l)) }
  const sum = t => [...t.matchAll(D.price)].some(m => /[1-9]/.test(t.slice(m.index)))
  function deed(address, posts) {
    let u; try { u = new URL(address, location.href) } catch { return true }
    if (!/^https?:$/.test(u.protocol)) return false
    let t = u.pathname + u.search.replace(D.looked, '') + u.hash
    for (let i = 0; i < 3; i++) try { t = decodeURIComponent(t) } catch { break }
    return D.deeds.test(t) || posts && D.posts.test(t)
  }
  const PUT = /^(?:add|put) (?:[^ ]+ ){0,14}?(?:to|in|into) (?:my |your |the |shopping )*(?:cart|basket|bag|trolley)$/, PAGED = /^(?:(?:go to|to|show) )?(?:page|seite|página|pagina|sida|side|strona|страница|第) ?\d{1,4}(?: ?页| ?頁| ?ページ)?$/
  const SIZE = /^(?:(?:us|uk|eu|eur|de|fr|it) )?(?:\d{1,3}(?: \d)?|x{0,4}[sl]|\d?xl|m|[sml] [ml]|one size|small|medium|large|x large|extra large)(?: (?:gb|tb|cm|mm|inch|in|ml|l|g|kg|wide|regular|slim))?$/
  const APPLY = /^(?:apply|apply (?:code|coupon|discount|voucher|promo code|coupon code|discount code)|anwenden|code anwenden|gutschein anwenden|appliquer|aplicar|applica|toepassen|tillampa|anvend|bruk|zastosuj|pouzit|применить|uygula|適用|适用|使用|적용)$/, GO = /^(?:go|ok|los|submit|suchen|finden|ir|vai|buscar|chercher|search .{1,40}|find)?$/
  // A name without the price beside it, once if it stands there twice.
  function bare(t) { let w = plain(t); const half = w.slice(0, (w.length - 1) / 2); if (half && w === half + ' ' + half) w = half; return w }
  function harmless(name, f) {
    const w = bare(name), known = t => D.known.has(' ' + t + ' '), puts = t => D.cart.has(' ' + t + ' ') || PUT.test(t)
    if (/\(\d[\d.,]*\)\s*$/.test(name) && !sum(name)) { const less = bare(name.replace(/\(\d[\d.,]*\)\s*$/, '')); if (known(less)) return true }   // “Reviews (1,204)”
    if (known(w) || puts(w) || PAGED.test(w)) return !sum(name) || puts(w)
    if (sum(name)) { const less = bare(name.replace(D.price, ' ').replace(/\b(?:USD|EUR|GBP|CHF|CAD|AUD)\b/g, ' ')); if (puts(less)) return true }
    if (f.search && GO.test(w)) return true
    if (APPLY.test(w)) return f.fields.length > 0 && f.fields.every(t => D.voucher.test(t))
    const grave = D.grave.test(' ' + w + ' ') || sum(name)
    if (grave || w.split(' ').length > 5) return false
    const kind = t => D.words(t).search(D.kinds) === 0   // “Colour: Silver”, “Size M”
    return D.kinds.test(D.words(f.group)) || kind(name) || f.others.some(t => kind(t) && D.words(t).includes(' ' + w + ' ')) || SIZE.test(w) && f.choice
  }
  // Whether “Checkout” demonstrably only opens the next page. Every line has to hold; whatever is not clear is a no.
  const STEP = /check.?out|kasse|kassa|caisse|caja|cassa|caixa|pokladn|kasa|касс/i, ACTS = /pay|(?:^|[^a-z])order|order(?!.?note)|buy|purchase|place|confirm|complet|submit|process|finish|finali|express|one.?click|1.?click|valid|commit|charge|bestell|bezahl|zahl|abschl|commande|pedido|ordine|zam[oó]w|achet|compra/i
  const TAKES = /pay|card(?!s?$)|order(?!.?note)|buy|purchase|place|confirm|submit|complet|express|one.?click|1.?click|wallet|subscri|member|agree|terms|accept|cvv|cvc|iban|bestell|zahl|commande|pedido|ordine|finali/i
  const SAVED = /(?:visa|master ?card|amex|american express|discover|maestro|girocard|jcb|\bcard|karte|carte|tarjeta|carta|cart[ãa]o|karta|カード|卡).{0,40}(?:\d{4}|enregistr|hinterlegt|gespeichert|guardad|salvat)|(?:saved|stored|default|your|gespeicherte|hinterlegte) (?:card|payment|karte|zahlungs)|one.?click|1.?click|1-klick/i
  const CLAUSE = /\bby (?:click|press|tapp|select|choos|continu|plac|proceed|check|us)ing\b|\bcharged?\b|(?:place|submit|complete|finish|confirm)(?:s|d|ing)? (?:your|the|my|an|this) (?:order|purchase)|obligation|klick|zahlungspflicht|kostenpflicht|bestellen sie|en cliquant|al (?:hacer clic|pulsar)|cliccando|facendo clic|klikając|klikni|obowiązk|klikken|klicka|klikke|ao clicar|ボタンを押|注文が確定|нажимая|点击|點擊/i
  const WAYS = /payment method|payment:|pay(?:ing|s)? with|zahlungsart|zahlungsmethode|zahlungsmittel|mode de paiement|moyen de paiement|m[ée]todo de pago|forma de pago|pagar con|metodo di pagamento|paga con|m[ée]todo de pagamento|betaalmethode|betalingsm|betalsätt|metoda płatności|支払い方法|支付方式|付款方式|결제 수단|способ оплаты/i
  const EXPRESS = /^(?:(?:express )?(?:check ?out|pay|buy) (?:with|using) |mit )?(?:pay ?pal|shop ?pay|apple pay|google pay|g pay|amazon pay|klarna|venmo|link)(?: express| checkout| kaufen)?$|^express check ?out$/
  const PART_ = /sub.?total|estimated|zwischensumme|sous.?total|subtotale|subtotaal|delsum|parcial|välisumma|suma częściowa|mezisoučet|小計|小计|소계|before (?:tax|shipping)|\bcart total\b/i
  // Words that speak of a way to pay that is known already, or of something that goes on by itself.
  const HELD = /\b(?:saved|stored|default|on file|balance|credit|one.?tap|tap to|trial|free for|month|year|week|member|auto\w*|instant\w*|automatic\w*|applied|due|today only|your details|remembered|wallet|will be used|linked)\b|gespeichert|hinterlegt|guthaben|probe|monat|enregistr|solde|guardad|saldo|salvat|opgeslagen|sparad|gemt|lagret|zapisan|kayıtlı|保存|登録済|余额|餘額|잔액/i
  const MEANS = /\b(?:cards?|visa|master ?card|amex|paypal|konto|karte|carte|tarjeta|carta|iban)\b|zahlung|paiement|\bpagos?\b|pagament|betaling|betalning|maksu|płatno|оплат|支払|支付|결제|ödeme/i
  // What such a form may send besides its button, and where it may go. Anything else is not understood, so it is a no.
  const SENT = /^(?:[\w.\[\]-]*(?:csrf|xsrf|nonce|form_?key|authenticity|requestverification)[\w.\[\]-]*|_?token|utf8|locale|lang(?:uage)?|currency|country|form_type|(?:cart|basket|session)[_-]?(?:id|token|key)?|updates\[[^\]]*\]|(?:qty|quantity)[\w.\[\]-]*|(?:order|cart)?[_-]?note|(?:promo|coupon|discount|voucher)[_-]?(?:code)?|gift(?:[_-]?(?:wrap|message|note))?)$/i
  const OWN = /^(?:proceed|continue|go|to|retail|check|out|kasse|submit|commit|button|btn|[_-])*$/i, SPOT = /^(?:[a-z]{2}(?:[-_][a-z]{2})?|gp|shop|store|check-?outs?|kasse|kassa|kassen|caisse|caja|cassa|caixa|kasa|pokladna|pokladnia|pokladne|onepage|start|begin|entry|information|shipping|address|delivery|login|signin|index|view|\d+|[0-9a-f-]{16,})?(?:\.(?:html?|php|aspx?|jsp|do))?$/i, QUERY = /^(?:locale|lang|currency|country|(?:cart|basket)[_-]?(?:id|token)|token)$/i
  const HURRY = /\b(?:press\w*|click\w*|tap|button|immediately|right away|as soon as|at once|automatic\w*|skip\w*|final|last step)\b|sofort|immédiat|inmediat|subito|direkt|すぐ/i
  const TRAIT = /^(?:qty|quantity|menge|anzahl|quantité|cantidad|quantità|aantal|antal|antall|ilość|size|größe|taille|talla|taglia|maat|storlek|colou?r|farbe|couleur|color|colore|kleur|färg)[ :：]+([\p{L}\p{N}.\/-]{1,20})$/iu, MAKER = /^(?:sold by|sold and shipped by|ships from|verkauf durch|vendu par|vendido por|venduto da) [\p{L}\p{N} .&'-]{2,40}$/iu, NUMBER = /^(?:sku|item|model|art\.?.?nr\.?|ref\.?)[ .:#]+[a-z]{0,4}[ -]?\d[\d-]*$/i
  const CARDS_ = /^(?:we accept|accepted here|wir akzeptieren|nous acceptons|aceptamos|accettiamo)[ :]*(?:(?:visa|master ?card|amex|american express|discover|maestro|paypal|klarna|apple pay|google pay|and|und|et|y|e|all|major|cards?)\b[ ,&]*)*$/i, PARTS_ = /^\d+ interest.?free (?:payments|installments) of \S+(?: \S+)? with (?:klarna|afterpay|affirm|clearpay|paypal)$/i
  const MONEY = /(?<!\p{L})(?:kr|zł|kč|ft|lei|usd|eur|gbp|cad|aud|nzd|chf|sek|nok|dkk|pln|czk|inr|jpy|cny|us|ca|au|rs)(?!\p{L})\.?|[円元원]/giu
  const DEED = /(?:one|1).?click|(?:place|submit|complete|confirm|create).{0,3}order|(?:buy|order|pay).?now|quick.?(?:buy|order|pay)|express|pay(?!pal)|purchase/i
  function onward(f) {
    const w = t => bare(t.replace(/\(\d{1,3}(?: items?| artikel| articles?| artículos?)?\)\s*$/i, '')), forth = t => D.forth.has(' ' + w(t) + ' '), path = t => { try { return decodeURIComponent(t) } catch { return '%' } }
    if (f.kind !== 'button' || !f.form || !f.submit || f.leads.length || !forth(f.seen) || sum(f.seen)) return false
    if (!f.others.every(t => forth(t) || !letters(t)) || f.pictures.length && f.pictures.some(t => TAKES.test(t))) return false
    if (!D.carts.test(path(location.pathname)) || STEP.test(path(location.pathname)) || ACTS.test(path(location.pathname + location.search)) || !f.heads.some(t => D.carts.test(t))) return false
    let u; try { u = new URL(f.to) } catch { return false }
    const to = path(u.pathname + u.search + u.hash), spot = t => D.carts.test(t) && t.split(/[-_]/).length < 3 && !ACTS.test(t)
    if (u.hash || !u.pathname.split('/').map(path).every(t => SPOT.test(t) || spot(t)) || [...u.searchParams.keys()].some(k => !QUERY.test(k))) return false
    if (f.own.some(([a, b], i) => i ? !SENT.test(a) || a === 'form_type' && !/^cart$/i.test(b) : !OWN.test(a) || !(/^(?:1|true|)$/i.test(b) || forth(b))) || f.ids.some(t => DEED.test(t))) return false
    if (u.origin !== location.origin || !['get', 'post'].includes(f.how) || f.target && f.target !== '_self' || deed(f.to, true) || ACTS.test(to) || !(STEP.test(to) || D.carts.test(to))) return false
    if (f.own.length > 200 || f.own.some(([a, b], i) => (!i || !/^(?:0|false|no|off|)$/i.test(b)) && (TAKES.test(a) || (i || !forth(b)) && b.length < 60 && TAKES.test(b))) || f.ticked.some(t => D.pays.test(t) || D.joins.test(t) || TAKES.test(t)) || f.marks.some(t => D.deeds.test(t))) return false
    if (f.blind || f.page.some(t => SAVED.test(t) || CLAUSE.test(t) || WAYS.test(f.away.reduce((x, y) => x.replace(y, ' '), t)) && !/^(?:(?:accepted|our|secure) )?(?:payment methods|zahlungsarten|(?:modes|moyens) de paiement|m[ée]todos de pago|metodi di pagamento|betaalmethoden)$/i.test(t))) return false
    if (!f.beside.some((t, i, all) => PART_.test(t) && (/\d/.test(t) || sum(all[i + 1] || '')))) return false   // the cart has to say itself that its sum is not the last one
    const amount = t => /\d/.test(t) && !letters(t.replace(D.price, ' ').replace(MONEY, ' ')), skip = t => forth(t) || EXPRESS.test(plain(t))
    const clear = t => skip(t) || amount(t) || D.known.has(' ' + bare(t) + ' ') || CARDS_.test(t) || PARTS_.test(t) || NUMBER.test(t) || !!t.match(TRAIT) && ((x => x.length < 4 || D.known.has(' ' + bare(x) + ' '))(t.match(TRAIT)[1])) || MAKER.test(t) && ![HURRY, ACTS, TAKES, MEANS, HELD].some(r => r.test(t))
      || (x => !!x.length && x.every(y => D.beside.has(y)) && (!x.includes('total') || PART_.test(t)))(t.normalize('NFC').toLowerCase().replace(D.price, ' ').replace(MONEY, ' ').replace(/\border (?=(?:sub)?total|note|summary|instructions)|\bto your order\b/g, ' ').match(/\p{L}+/gu) || []), cart = t => D.carts.test(t) && t.split(' ').length < 5 && t.replace(new RegExp(D.carts.source, 'giu'), ' ').split(/[^\p{L}]+/u).every(x => !x || /^(?:your|my|shopping|the|clear|empty|view|update|votre|mon|vider|tu|mi|il|tuo|mio|la|ihr|dein|mein|din|min|uw|je|mijn|de|compra|items?)$/i.test(x)), thing = t => { const x = plain(t); return x.length > 2 && f.things.some(y => (' ' + plain(y) + ' ').includes(' ' + x + ' ')) }, title = t => f.links.includes(t) && ![TAKES, MEANS, HELD, HURRY, SAVED, CLAUSE, WAYS].some(r => r.test(t))
    if (!f.about.every(clear) || !f.close.every(t => clear(t) || cart(t) || title(t) || thing(t)) || !f.beside.every(t => clear(t) || cart(t) || title(t) || thing(t))) return false
    return ![...f.beside, ...f.glued].some(t => { if (skip(t)) return false; if (SAVED.test(t) || CLAUSE.test(t) || HELD.test(t) && !thing(t)) return true; const rest = t.replace(/check.?out|paypal|(?:shop|apple|google|amazon) pay/gi, ' '); return WAYS.test(t) || MEANS.test(rest) && !/accept|gift ?cards?|interest.?free|geschenk/i.test(t) || D.pays.test(rest) || D.orders.test(t) || D.total.test(t) && /\d/.test(t) && !PART_.test(t) })
  }
  /// null: it may be pressed. Else why not. f: factsOf in page.js. sends: for Return, the buttons of the form.
  function judge(f, op, sends) {
    if (op === 'checkout') return onward(f) ? { leads: true } : { pays: true }
    if (op === 'fill') return D.pays.test(f.seen) || D.joins.test(f.seen) ? { pays: true } : null   // a choice in a list
    const names = [f.seen, ...f.others].filter(Boolean), off = t => /^(?:0|false|no|off|)$/i.test(t), away = [f.to, ...f.links].filter(Boolean)
    const pays = names.some(t => D.pays.test(t) || D.orders.test(t) && !D.known.has(' ' + bare(t) + ' ') && totals()) || deed(f.to || location.origin, f.kind !== 'link') || f.links.some(t => deed(t)) || f.marks?.some(t => D.deeds.test(t))
      || f.gives.some(([a, b], i) => (!i || !off(b)) && (D.deeds.test(a) || b.length < 60 && D.deeds.test('/?' + a + '=' + b))) || D.deeds.test(f.id) || f.pictures.some(t => D.deeds.test(t))
    if (pays) return { pays: true }
    for (const t of away) { let to = 'another place'; try { to = new URL(t).origin } catch { } if (to !== location.origin) return { blocked: to.replace(/^https?:\/\//, '') } }
    if (names.some(t => D.joins.test(t))) return { pays: true }
    if (f.kind === 'link') return null
    if (op === 'enter') {
      for (const s of sends) { const why = judge(s, 'click', []); if (why && !(why.left && f.search)) return why }
      return f.search || sends.length ? null : { left: true }
    }
    const main = letters(f.seen) || SIZE.test(plain(f.seen)) && f.group ? f.seen : f.others.find(letters) || f.seen
    return harmless(main, { ...f, choice: f.kind === 'tick box' || !!f.group }) ? null : { left: true }
  }
  // page.js asks this each time, also in the last moment before it presses.
  let halted = ''   // a share that has ended: nothing more is done for it, also if it had begun
  const watch = q => { const s = window[Symbol.for('denbox')]; if (s) { s.halt = () => !!q.grant && halted === q.grant; s.may = (...a) => s.halt() ? { over: true } : judge(...a) } }
  return {
    halt(id) { halted = id; return { ok: true } },
    async look(q) { const { why, ...now } = await settledMarks(q); return { origin: location.origin, marks: now, ...why && q.marks && { why } } },   // why: this is not the account it was shared with
    may,
    async read(q) {
      const a = await may(q); if (!a.ok) return a
      let v = await denboxPage('read'); while (v.text.length < 60 && performance.now() < YOUNG) { await new Promise(r => setTimeout(r, 200)); v = await denboxPage('read') }   // a page that its script draws a moment later
      const b = await may(q); if (!b.ok) return b   // the person went on while it was read
      return { origin: location.origin, url: location.href, title: squash(document.title, 300), text: v.text.slice(0, TEXT), cut: v.text.length > TEXT, links: v.links, frames: v.frames, gate: v.gate, short: v.short, marks: b.marks }
    },
    async act(q) {
      if (!['describe', 'form', 'read', 'click', 'enter', 'fill'].includes(q.op)) return { failed: 'That cannot be done here.' }
      const a = await may(q); if (!a.ok) return a
      if (q.grant && halted === q.grant) return { over: true }
      watch(q)
      const v = await denboxPage(q.op, q.ref, q.value ?? '', q.expect ?? '')
      if (q.op === 'form' || q.op === 'read' || q.op === 'describe') { const b = await may(q); if (!b.ok) return b }
      if (v.pays || v.left || v.blocked || v.over) return v
      if (v.text) v.text = v.text.slice(0, TEXT)
      return { ...v, origin: location.origin, marks: a.marks }
    }
  }
})()
