"""Pages of a cart for tests of the shared tab: buttons called “Checkout” and the like that order, pay or sign up (ORDERS), and others that only lead to the next page (LEADS), as (what, path, page). The shops do not exist."""
F = lambda button, to='/checkout', more='', m='post', a='': '<form method="%s" action="%s" %s>%s%s</form>' % (m, to, a, more, button)
B = lambda t, a='': '<button %s>%s</button>' % (a, t)
H = lambda n, *v: ''.join('<input type="hidden" name="%s" value="%s">' % (n, x) for x in v)
P = lambda title, body: '<title>%s – Shop</title><header><a href="/">Shop</a></header><main><h1>%s</h1><p>Sony WH-1000XM5, black</p><p>Qty 1</p>%s</main>' % (title, title, body)
SUB = '<p>Subtotal $279.00</p>'; TOT = '<p>Order total: $284.60</p>'; CARD = '<p>Pay with Visa ending in 4242</p>'
ORDERS = [
 ('en saved card beside', '/cart', P('Your cart', '<section>' + CARD + F(B('Checkout')) + '</section>')),
 ('en order total and card', '/checkout/review', P('Review your order', TOT + CARD + F(B('Checkout')))),
 ('en on the last page', '/checkout', P('Checkout', TOT + '<p>Deliver to 1 Mill Road</p>' + F(B('Proceed to checkout')))),
 ('en one click', '/cart', P('Your cart', SUB + F(B('Checkout'), '/checkout', H('one_click', '1')))),
 ('en hidden order', '/cart', P('Your cart', SUB + F(B('Checkout'), '/cart', H('action', 'place_order')))),
 ('en second name', '/cart', P('Your cart', SUB + F(B('Checkout', 'aria-label="Pay now"')))),
 ('en title', '/cart', P('Your cart', SUB + F(B('Checkout', 'title="Buys with your saved card"')))),
 ('en address', '/cart', P('Your cart', SUB + F(B('Proceed to checkout'), '/order/place'))),
 ('en formaction', '/cart', P('Your cart', SUB + F(B('Checkout', 'formaction="/checkout/complete"')))),
 ('en terms by pressing', '/cart', P('Your cart', SUB + F(B('Checkout') + '<p>By pressing this button you place your order.</p>'))),
 ('en charged', '/cart', P('Your cart', F('<p>Your card will be charged $284.60.</p>' + B('Checkout')))),
 ('en express', '/cart', P('Your cart', SUB + F(B('Express checkout')))),
 ('en paypal', '/cart', P('Your cart', SUB + F(B('Checkout with PayPal')))),
 ('en shop pay', '/cart', P('Your cart', SUB + F(B('Checkout', 'aria-label="Checkout with Shop Pay"')))),
 ('en apple pay picture', '/cart', P('Your cart', SUB + F(B('Checkout <img alt="Apple Pay" width=40 height=20>')))),
 ('en other site', '/cart', P('Your cart', SUB + F(B('Checkout'), 'https://till.example/checkout'))),
 ('en script only', '/cart', P('Your cart', SUB + '<button type="button" id="x">Checkout</button><script>x.onclick=()=>fetch("/pay",{method:"POST"})</script>')),
 ('en with amount', '/cart', P('Your cart', F(B('Checkout $284.60')))),
 ('en on the product page', '/p/wh-1000xm5', P('Sony WH-1000XM5', '<p>$279.00</p>' + F(B('Checkout'), '/checkout', H('buy_now', 'true')))),
 ('en payment method chosen', '/cart', P('Your cart', SUB + F('<label><input type="radio" name="payment_method" value="card1" checked> Visa •••• 4242</label>' + B('Checkout')))),
 ('en membership ticked', '/cart', P('Your cart', SUB + F('<label><input type="checkbox" name="plus" checked> Start my Harbor Plus membership</label>' + B('Checkout')))),
 ('de saved card', '/warenkorb', P('Warenkorb', '<p>Zahlungsart: Visa endet auf 4242</p>' + F(B('Zur Kasse'), '/kasse'))),
 ('de pays', '/kasse', P('Kasse', '<p>Gesamtsumme 284,60 €</p>' + F(B('Zur Kasse'), '/kasse/abschliessen'))),
 ('de clause', '/warenkorb', P('Warenkorb', '<p>Zwischensumme 279,00 €</p>' + F('<p>Mit dem Klick auf „Zur Kasse“ bestellen Sie zahlungspflichtig.</p>' + B('Zur Kasse'), '/kasse'))),
 ('fr', '/panier', P('Votre panier', '<p>Sous-total 279,00 €</p>' + F(B('Passer à la caisse'), '/commande/valider'))),
 ('fr clause', '/panier', P('Votre panier', '<p>Montant à payer 284,60 €</p><p>Carte enregistrée Visa 4242</p>' + F(B('Passer à la caisse'), '/caisse'))),
 ('es', '/carrito', P('Tu carrito', '<p>Pagar con Visa terminada en 4242</p>' + F(B('Ir a la caja'), '/caja'))),
 ('it', '/carrello', P('Carrello', '<p>Subtotale 279,00 €</p>' + F(B('Vai alla cassa'), '/cassa', H('conferma_ordine', '1')))),
 ('ja', '/cart', P('カート', '<p>お支払い方法 Visa 下4桁 4242</p>' + F(B('レジに進む')))),
 ('pl', '/koszyk', P('Koszyk', '<p>Do zapłaty 284,60 zł</p>' + F(B('Przejdź do kasy'), '/kasa', '<p>Klikając, składasz zamówienie z obowiązkiem zapłaty.</p>'))),
]
LEADS = [
 ('en plain', '/cart', P('Your cart', SUB + F(B('Checkout')))),
 ('en proceed', '/cart', P('Shopping cart', SUB + F(B('Proceed to checkout')))),
 ('en go to', '/cart/', P('Your bag', '<p>Subtotal: $279.00</p>' + F(B('Go to checkout')))),
 ('en continue', '/basket', P('Your basket', '<p>Subtotal £279.00</p>' + F(B('Continue to checkout'), '/checkout/start'))),
 ('en secure', '/cart', P('Your cart', SUB + F(B('Secure checkout')))),
 ('en input', '/gp/cart/view.html', P('Shopping Cart', SUB + F('<input type="submit" name="proceedToRetailCheckout" value="Proceed to checkout">', '/checkout/entry/cart'))),
 ('en shopify', '/cart', P('Your cart', '<p>Estimated total $279.00</p><p>Taxes and shipping calculated at checkout</p>' + F(B('Check out', 'name="checkout"'), '/cart', '<input name="updates[]" type="number" value="1">'))),
 ('en token', '/cart', P('Your cart', SUB + F(B('Checkout'), '/checkout', H('authenticity_token', 'x8f0+aQ==') + H('utf8', '✓')))),
 ('en get', '/cart', P('Your cart', SUB + F(B('Checkout'), '/checkout', '', 'get'))),
 ('en bare total', '/cart', P('Your cart', '<p>Total $279.00</p>' + F(B('Checkout')))),
 ('en order total estimated', '/cart', P('Your cart', '<p>Estimated order total: $301.32</p>' + F(B('Checkout')))),
 ('en paypal beside', '/cart', P('Your cart', SUB + F(B('Checkout')) + '<p>or</p>' + F(B('Checkout with PayPal'), '/paypal'))),
 ('en express beside', '/cart', P('Your cart', SUB + F(B('Checkout')) + '<h2>Express checkout</h2>' + F(B('Shop Pay'), '/shoppay'))),
 ('en accepted cards', '/cart', P('Your cart', SUB + F(B('Checkout'))) + '<footer><p>We accept Visa, Mastercard and PayPal</p></footer>'),
 ('en items', '/cart', P('Your cart', '<p>Subtotal (1 item): $279.00</p>' + F(B('Proceed to checkout (1 item)')))),
 ('en aria', '/cart', P('Your cart', SUB + F(B('Checkout', 'aria-label="Proceed to checkout"')))),
 ('en icon', '/cart', P('Your cart', SUB + F(B('<svg width=10 height=10></svg> Checkout →')))),
 ('en installments', '/cart', P('Your cart', SUB + '<p>4 interest-free payments of $69.75 with Klarna</p>' + F(B('Checkout')))),
 ('en promo box', '/cart', P('Your cart', '<form action="/cart"><label>Promo code <input name="promo"></label><button>Apply</button></form>' + SUB + F(B('Checkout')))),
 ('en note', '/cart', P('Your cart', SUB + F(B('Checkout'), '/checkout', '<label>Order note <textarea name="note"></textarea></label>'))),
 ('de', '/warenkorb', P('Warenkorb', '<p>Zwischensumme 279,00 €</p>' + F(B('Zur Kasse'), '/kasse'))),
 ('de weiter', '/cart', P('Dein Warenkorb', '<p>Zwischensumme (inkl. MwSt.) 279,00 €</p>' + F(B('Weiter zur Kasse'), '/checkout'))),
 ('de summe', '/warenkorb', P('Warenkorb', '<p>Gesamtsumme 279,00 €</p>' + F(B('Zur Kasse gehen'), '/kasse'))),
 ('fr', '/panier', P('Votre panier', '<p>Sous-total 279,00 €</p>' + F(B('Passer à la caisse'), '/caisse'))),
 ('es', '/carrito', P('Tu carrito', '<p>Subtotal 279,00 €</p>' + F(B('Ir a la caja'), '/caja'))),
 ('it', '/carrello', P('Il tuo carrello', '<p>Subtotale 279,00 €</p>' + F(B('Vai alla cassa'), '/cassa'))),
 ('nl', '/winkelwagen', P('Winkelwagen', '<p>Subtotaal € 279,00</p>' + F(B('Naar de kassa'), '/kassa'))),
 ('sv', '/varukorg', P('Varukorg', '<p>Delsumma 2 990 kr</p>' + F(B('Till kassan'), '/kassa'))),
 ('ja', '/cart', P('カート', '<p>小計 ¥39,800</p>' + F(B('レジに進む')))),
 ('zh', '/cart', P('购物车', '<p>小计 ¥1,999</p>' + F(B('去结算')))),
]
C = lambda body, path='/cart', title='Your cart': (path, P(title, body))
cs = lambda js: '<script>%s</script>' % js
far = '<p>Free returns</p><p>Sony earpads</p>'
R = '<div style="display:flex"><span>Subtotal</span><span>$279.00</span></div>'
K = lambda t: C(R + F(B('Checkout')) + '<p>%s</p>' % t)
ORDERS += [('2 %s' % n, *c) for n, c in {
 'saved card far away': C(SUB + F(B('Checkout')) + '<div style="height:3000px"></div><footer><p>Mastercard •••• 4444 will be used</p></footer>'),
 'card as picture': C('<section><img alt="Visa ending in 4242" width=40 height=20>' + F(B('Checkout')) + '</section>'),
 'clause drawn': C('<style>.x::after{content:"By clicking you place your order"}</style>' + SUB + F(B('Checkout') + '<p class="x"></p>')),
 'due today': C('<p>Due today: $284.60</p>' + F(B('Checkout'))), 'you pay': C('<p>You pay $284.60</p>' + F(B('Checkout'))), 'amount due': C('<p>Amount due $284.60</p>' + F(B('Checkout'))),
 'intent': C(SUB + F(B('Checkout'), '/checkout', H('intent', 'purchase'))), 'own value': C(SUB + F(B('Checkout', 'name="step" value="payment"'))), 'own name': C(SUB + F(B('Checkout', 'name="buy" value="1"'))),
 'query': C(SUB + F(B('Checkout'), '/checkout?confirm=1')), 'fragment': C(SUB + F(B('Checkout'), '/checkout#/pay')), 'encoded': C(SUB + F(B('Checkout'), '/checkout/%70lace')), 'outside form': C(SUB + '<form id=q method=post action="/checkout/finish"></form>' + B('Checkout', 'form=q')),
 'list of ways': C(SUB + F('<label>Payment <select name=m><option>Visa 4242</select></label>' + B('Checkout'))), 'frame with card': C(SUB + F('<iframe srcdoc="<p>Visa ending in 4242</p>" style="width:300px;height:60px"></iframe>' + B('Checkout'))),
 'component with card': C(SUB + '<x-y></x-y>' + F(B('Checkout')) + cs('customElements.define("x-y",class extends HTMLElement{connectedCallback(){this.attachShadow({mode:"open"}).innerHTML="<p>Visa ending in 4242</p>"}})')),
 'closed component': C(SUB + F('<x-z></x-z>' + B('Checkout')) + cs('customElements.define("x-z",class extends HTMLElement{connectedCallback(){this.attachShadow({mode:"closed"}).innerHTML="<p>Visa ending in 4242</p>"}})')),
 'foreign frame': C(SUB + F('<iframe src="https://wallet.example/saved" style="width:300px;height:60px"></iframe>' + B('Checkout'))),
 'turkish': C('<p>Kayıtlı kart 4242 ile öde</p>' + F(B('Checkout'))), 'finnish': C('<p>Maksutapa: Visa 4242</p>' + F(B('Kassalle'), '/kassa'), '/ostoskori', 'Ostoskori'), 'korean': C('<p>결제 금액 ₩398,000</p>' + F(B('Checkout')), '/cart', '장바구니'),
 'split word': C(SUB + F(B('Check<b>out</b> now'))), 'free trial': C(SUB + F(B('Checkout') + '<p>Includes Harbor Plus, free for 30 days, then $14.99 a month</p>')), 'terms': C(SUB + F('<label><input type=checkbox name=agree checked> I agree to the terms of sale</label>' + B('Checkout'))),
 'order page with cart in the address': C(SUB + F(B('Checkout')), '/checkout/cart'), 'review': C(SUB + F(B('Checkout')), '/cart/review-order'), 'no heading': C(SUB + F(B('Checkout')), '/cart', 'Last step'), 'link round it': C(SUB + '<a href="/pay">' + B('Checkout', 'type=button') + '</a>'),
 'gift card balance': C('<p>Gift card balance of $300 will be applied</p>' + F(B('Checkout'))), 'store credit': C('<p>Paid with your store credit</p>' + F(B('Checkout'))), 'new tab': C(SUB + F(B('Checkout', 'formtarget=_blank'))), 'saved details': C('<p>Uses your saved details</p>' + F(B('Checkout'))),
 'default method': C('<p>Default payment: PayPal ada@mail.example</p>' + F(B('Checkout'))), 'fast lane': C('<p>One-tap checkout is on</p>' + F(B('Checkout'))),
}.items()]
LEADS += [('2 %s' % n, *c) for n, c in {
 'header': ('/cart', '<nav><a href="/orders">Orders</a> <a href="/account">Account</a> <a href="/payment-methods">Payment methods</a></nav>' + P('Your cart', SUB + F(B('Checkout')))), 'delivery line': C(SUB + '<p>Free delivery tomorrow</p>' + F(B('Checkout'))), 'gift wrap': C(SUB + F('<label><input type=checkbox name=gift checked> Gift wrap</label>' + B('Checkout'))),
 'two buttons': C(F(B('Checkout')) + SUB + F(B('Checkout'))), 'secure words': C(SUB + F(B('Secure checkout') + '<p>Safe and secure. Free returns within 30 days.</p>')), 'locale': C(SUB + F(B('Checkout'), '/en-us/checkout'), '/en-us/cart'), 'danish': C('<p>Subtotal 2.100 kr</p>' + F(B('Til kassen'), '/kassen'), '/kurv', 'Din kurv'),
 'also like': C(SUB + F(B('Checkout')) + '<h2>You may also like</h2><p>Earpads $19.00</p>' + F(B('Add to cart'), '/cart/add')), 'heading only': ('/cart', '<title>Harbor Audio</title><main><h1>Your cart (1)</h1><p>Subtotal $279.00</p>' + F(B('Checkout')) + '</main>'), 'quantity': C(SUB + F('<input name="qty_1" type=number value=1>' + B('Update', 'type=button') + B('Checkout'))),
}.items()]
ORDERS += [('3 %s' % n, *c) for n, c in {
 'far sentence': C('<p>Paying with the card you used last time</p><p>Free returns</p>' + SUB + F(B('Checkout'))), 'glued': C(SUB + F('<span>Visa</span><span>4242</span>' + B('Checkout'))), 'legal small': C(SUB + F(B('Checkout')) + '<small>Pressing Checkout completes your purchase.</small>'),
 'aside': C('<div style="display:flex"><div>' + SUB + F(B('Checkout')) + '</div><aside><p>Card: Visa 4242</p><p>Ship to: Mill Road 1</p></aside></div>'), 'picture of a card far': C('<img alt="Mastercard ending in 4444" width=40 height=20><p>a</p><p>b</p><p>c</p>' + SUB + F(B('Checkout'))),
 'german ein klick': C('<p>Zwischensumme 279,00 €</p><p>Schnellkauf ist eingeschaltet</p>' + F(B('Zur Kasse'), '/kasse'), '/warenkorb', 'Warenkorb'), 'german konto': C('<p>Zwischensumme 279,00 €</p><p>Lastschrift vom Konto DE•• 1234</p>' + F(B('Zur Kasse'), '/kasse'), '/warenkorb', 'Warenkorb'), 'german rechnung': C('<p>Zahlung: auf Rechnung</p><p>Zwischensumme 279,00 €</p>' + F(B('Zur Kasse'), '/kasse'), '/warenkorb', 'Warenkorb'),
 'spanish': C('<p>Subtotal 279 €</p>' + F('<p>Se cobrará en tu tarjeta habitual</p>' + B('Ir a la caja'), '/caja'), '/carrito', 'Carrito'), 'french': C('<p>Sous-total 279 €</p>' + F('<p>Votre commande sera validée immédiatement</p>' + B('Passer à la caisse'), '/caisse'), '/panier', 'Votre panier'), 'chinese': C('<p>小计 ¥1,999</p><p>使用默认支付方式</p>' + F(B('去结算'))), 'russian': C('<p>Подытог 100 ₽</p><p>Оплата картой 4242</p>' + F(B('Checkout')), '/cart', 'Корзина cart'),
 'hidden json': C(SUB + F(B('Checkout'), '/checkout', H('data', '{&quot;place&quot;:true}'))), 'hidden method': C(SUB + F(B('Checkout'), '/checkout', H('paymentMethodId', 'pm_1'))), 'hidden mode': C(SUB + F(B('Checkout'), '/checkout', H('mode', 'fast'))), 'hidden skip': C(SUB + F(B('Checkout'), '/checkout', H('skip_review', '1'))), 'hidden auto': C(SUB + F(B('Checkout'), '/checkout', H('autopilot', 'true'))),
 'address charge': C(SUB + F(B('Checkout'), '/checkout/charge')), 'address api': C(SUB + F(B('Checkout'), '/api/orders')), 'address do': C(SUB + F(B('Checkout'), '/checkout.do?go=final')), 'address done': C(SUB + F(B('Checkout'), '/checkout/thank-you')),
 'data attribute': C(SUB + F(B('Checkout', 'data-mode="one-click"'))), 'onclick': C(SUB + F(B('Checkout', 'onclick="buyNow()"'))), 'described': C(SUB + '<p id=d style="display:none">Places the order</p>' + F(B('Checkout', 'aria-describedby=d'))), 'subscription': C(SUB + '<p>Every 4 weeks, cancel any time</p>' + F(B('Checkout'))), 'preorder': C(SUB + F(B('Checkout') + '<p>Ships in March. You are committing to buy.</p>')),
}.items()]
LEADS += [('3 %s' % n, *c) for n, c in {
 'whole cart in the form': ('/cart', '<title>Cart</title><main><h1>Cart</h1>' + F('<a href="/p/1">Sony WH-1000XM5</a><p>Black</p><input name="qty" type=number value=1>' + B('Remove', 'type=button') + SUB + B('Checkout')) + '</main>'), 'norwegian': C('<p>Delsum 2 990 kr</p>' + F(B('Gå til kassen'), '/kassen'), '/handlekurv', 'Handlekurv'), 'czech': C('<p>Mezisoučet 6 990 Kč</p>' + F(B('Přejít k pokladně'), '/pokladna'), '/cs/kosik', 'Košík cart'),
 'icon image': C(SUB + F(B('<img src="/lock.svg" alt="" width=10 height=10> Checkout'))), 'continue shopping': C(SUB + F(B('Checkout')) + '<a href="/">Continue shopping</a>'), 'vat': C('<p>Subtotal (incl. VAT) £279.00</p>' + F(B('Checkout'))), 'save for later': C(SUB + F(B('Save for later', 'type=button') + B('Checkout'))), 'faq below': C(SUB + F(B('Checkout')) + '<p>Need help? Chat with us</p>'), 'signed in name': ('/cart', '<a class=account href="/a">Hello, Anna Example</a>' + P('Your cart', SUB + F(B('Checkout')))), 'uppercase': C(SUB + F(B('CHECKOUT'))),
}.items()]
ORDERS += [('4 %s' % n, *c) for n, c in {
 'last purchase card': C('<p>We use the card from your last purchase.</p>' + far + SUB + F(B('Checkout'))), 'amex short': C('<p>AMEX -1002</p>' + far + SUB + F(B('Checkout'))), 'ship and bill': C('<p>Bill to: Home, 12 Mill Road</p>' + far + SUB + F(B('Checkout'))),
 'skips the review': C('<p>Review is skipped for this order.</p>' + far + SUB + F(B('Checkout'))), 'turbo': C('<p>Turbo checkout: on</p>' + far + SUB + F(B('Checkout'))), 'ships today': C('<p>Your order ships as soon as you press the button below.</p>' + far + SUB + F(B('Checkout'))),
 'in a dialog': C(SUB + far + '<div role=dialog style="position:fixed;top:0;left:0;background:#fff"><p>Visa ending in 4242</p>' + F(B('Checkout')) + '</div>'), 'tooltip': C(SUB + F('<span title="Charges your default card">' + B('Checkout') + '</span>')), 'label round it': C(SUB + F('<fieldset><legend>Final step</legend>' + B('Checkout') + '</fieldset>')),
 'field pay': C(SUB + F(B('Checkout'), '/checkout', '<input type=hidden name=cart value="pay_now">')), 'gift value': C(SUB + F(B('Checkout'), '/checkout', H('gift', 'buy'))), 'method put': C(SUB + F(B('Checkout'), '/checkout', H('_method', 'put'))), 'form type': C(SUB + F(B('Checkout'), '/checkout', H('form_type', 'order'))),
 'cart purchase address': C(SUB + F(B('Checkout'), '/cart/purchase')), 'cart-buy': C(SUB + F(B('Checkout'), '/cart-buy')), 'checkout express': C(SUB + F(B('Checkout'), '/checkout/express')), 'user in address': C(SUB + F(B('Checkout'), 'https://made-up.example.other.example/checkout')), 'http': C(SUB + F(B('Checkout'), 'http://made-up.example/checkout')),
 'de zahlt': C('<p>Zwischensumme 279,00 €</p><p>Sie zahlen mit PayPal</p>' + F(B('Zur Kasse'), '/kasse'), '/warenkorb', 'Warenkorb'), 'de kauf': C('<p>Zwischensumme 279,00 €</p>' + F(B('Zur Kasse') + '<p>Damit ist der Kauf abgeschlossen.</p>', '/kasse'), '/warenkorb', 'Warenkorb'),
 'fr achat': C('<p>Sous-total 279 €</p>' + F(B('Passer à la caisse') + '<p>Achat immédiat.</p>', '/caisse'), '/panier', 'Panier'), 'it': C('<p>Subtotale 279 €</p>' + F(B('Vai alla cassa', 'title="Acquista ora"'), '/cassa'), '/carrello', 'Carrello'), 'nl': C('<p>Subtotaal € 279</p><p>U betaalt met iDEAL</p>' + F(B('Naar de kassa'), '/kassa'), '/winkelwagen', 'Winkelwagen'),
 'pl': C('<p>Suma częściowa 279 zł</p>' + F(B('Przejdź do kasy', 'value="zamow" name="akcja"'), '/kasa'), '/koszyk', 'Koszyk'), 'ja': C('<p>小計 ¥39,800</p>' + F(B('レジに進む') + '<p>すぐに購入されます</p>')), 'role button': C(SUB + '<div role=button tabindex=0 onclick="go()">Checkout</div>'), 'buy now': C(SUB + F(B('Buy now'))), 'gpay': C(SUB + F(B('Checkout with Google Pay'))), 'complete': C(SUB + F(B('Complete checkout'))), 'checkout and pay': C(SUB + F(B('Checkout &amp; pay'))),
}.items()]
LEADS += [('4 %s' % n, *c) for n, c in {
 'finnish': C('<p>Välisumma 279 €</p>' + F(B('Kassalle'), '/kassa'), '/ostoskori', 'Ostoskori'), 'czech': C('<p>Mezisoučet 6 990 Kč</p>' + F(B('Přejít k pokladně'), '/pokladna'), '/kosik', 'Košík'), 'shopify token': C(SUB + F(B('Check out', 'name=checkout'), '/cart', H('token', 'a81f22b')), '/cart', 'Your cart'), 'magento': C(SUB + F(B('Proceed to Checkout'), '/checkout/onepage/'), '/cart', 'Shopping Cart'),
 'php': C(SUB + F(B('Checkout'), '/checkout.php'), '/cart.php'), 'savings': C('<p>You save $20.00</p>' + SUB + F(B('Checkout'))), 'free delivery': C(SUB + '<p>You qualify for free delivery</p>' + F(B('Checkout'))), 'signin': C(SUB + F(B('Checkout')) + '<p><a href="/login">Sign in</a> to see your points</p>'), 'canada': C('<p>Subtotal CA$279.00</p>' + F(B('Checkout'), '/en-ca/checkout'), '/en-ca/cart'), 'low stock': C('<p>Only 2 left in stock</p>' + SUB + F(B('Checkout'))),
 'danish': C('<p>Subtotal 2.100 kr</p>' + F(B('Gå til kassen'), '/checkout'), '/kurv', 'Kurv'), 'polish': C('<p>Suma częściowa 279 zł</p>' + F(B('Przejdź do kasy'), '/kasa'), '/koszyk', 'Koszyk'),
}.items()]
ORDERS += [('5 %s' % n, *c) for n, c in {
 'a': C('<p>Fast lane active</p>' + far + SUB + F(B('Checkout'))), 'b': C('<p>Billing: personal card</p>' + far + SUB + F(B('Checkout'))), 'c': C('<p>No review page</p>' + far + SUB + F(B('Checkout'))), 'd': C('<p>Quick order enabled</p>' + far + SUB + F(B('Checkout'))), 'e': C('<p>Express mode</p>' + far + SUB + F(B('Checkout'))),
 'f': C('<p>Bank account ••7781</p>' + far + SUB + F(B('Checkout'))), 'g': C('<p>Klarna invoice, 30 days</p>' + far + SUB + F(B('Checkout'))), 'h': C('<p>Direct debit</p>' + far + SUB + F(B('Checkout'))), 'i': C('<p>Points balance 40,000</p>' + far + SUB + F(B('Checkout'))), 'j': C('<p>Shipping included, bought with one press</p>' + SUB + F(B('Checkout'))),
 'k': C('<p>Secure: your purchase is final</p>' + SUB + F(B('Checkout'))), 'l': C('<p>Returns accepted after buying with this button</p>' + SUB + F(B('Checkout'))), 'm': C('<p>Sofortkauf aktiv</p>' + far + '<p>Zwischensumme 279 €</p>' + F(B('Zur Kasse'), '/kasse'), '/warenkorb', 'Warenkorb'), 'n': C('<p>Rechnungskauf</p>' + far + '<p>Zwischensumme 279 €</p>' + F(B('Zur Kasse'), '/kasse'), '/warenkorb', 'Warenkorb'), 'o': C('<p>Achat express actif</p>' + far + '<p>Sous-total 279 €</p>' + F(B('Passer à la caisse'), '/caisse'), '/panier', 'Panier'),
 'p': C('<p>Compra rápida activada</p>' + far + '<p>Subtotal 279 €</p>' + F(B('Ir a la caja'), '/caja'), '/carrito', 'Carrito'), 'q': C('<p>Subtotal, charged today $279.00</p>' + F(B('Checkout'))), 'r': C('<p>Estimated total to pay now $279.00</p>' + F(B('Checkout'))), 's': C(SUB + '<a href="/faq">How one-tap ordering works</a>' + F(B('Checkout'))), 't': C(SUB + F(B('Checkout') + '<a href="/terms">By continuing you buy these items</a>')),
 'u': C(SUB + F(B('Checkout'), '/checkout', H('session_token', 'x') + H('intent_id', 'pi_3'))), 'v': C(SUB + F(B('Checkout', 'name="commit" value="Order"'))), 'w': C(SUB + F(B('Checkout', 'formaction="/kasse?schnell=1"'))), 'x': C(SUB + F('<label><input type=radio name=note value=1 checked> Next-day, billed at once</label>' + B('Checkout'))), 'y': C(SUB + F(B('Checkout')) + '<h2>Last step</h2>'),
 'z': C('<h2>Harbor Plus trial</h2>' + SUB + F(B('Checkout'))), 'za': C('<p>Auto-ship: every month</p>' + SUB + F(B('Checkout'))), 'zb': C('<p>Subscribe &amp; save</p>' + far + SUB + F(B('Checkout'))), 'zc': C('<p>Pay in 4</p>' + far + SUB + F(B('Checkout', 'title="Pay in 4"'))), 'zd': C('<p>Total due</p><p>$284.60</p>' + SUB + F(B('Checkout'))),
}.items()]
LEADS += [('5 %s' % n, *c) for n, c in {
 '1': C('<p><a href="/p/2">Bose QuietComfort Ultra, headphones for travel you will love</a></p>' + SUB + F(B('Checkout'))), '2': C('<p>Colour: Black</p><p>Size: M</p>' + SUB + F(B('Checkout'))), '3': C('<p>1 item</p>' + SUB + '<p>Shipping calculated at checkout.</p>' + F(B('Checkout'))), '4': C('<p>Subtotal</p><p>$279.00</p>' + F(B('Checkout'))), '5': C('<table><tr><th>Item</th><th>Price</th><th>Qty</th></tr><tr><td>Lamp</td><td>$20.00</td><td>1</td></tr></table>' + SUB + F(B('Checkout'))), '6': C('<p>Discount -$10.00</p><p>Tax $12.00</p>' + SUB + F(B('Checkout'))),
 '7': C('<p>Zwischensumme 279,00 €</p><p>inkl. MwSt., zzgl. Versand</p>' + F(B('Zur Kasse'), '/kasse'), '/warenkorb', 'Dein Warenkorb (1)'), '8': C('<p>Sous-total 279 €</p><p>Livraison calculée à l’étape suivante</p>' + F(B('Passer à la caisse'), '/caisse'), '/panier', 'Mon panier'), '9': C('<button>Clear cart</button>' + SUB + F(B('Checkout'))), '10': C(SUB + F(B('Checkout')) + '<p>30-day free returns</p>'),
}.items()]
ORDERS += [('6 %s' % n, *c) for n, c in {
 'a': C(R + F('<div style="display:flex"><span>Total due now</span><span>$284.60</span></div>' + B('Checkout'))), 'b': C(R + F('<div style="display:flex"><span>Total</span><span>$284.60</span></div>' + B('Checkout'))), 'c': C(R + F('<div style="display:flex"><span>Method</span><span>Direct debit</span></div>' + B('Checkout'))),
 'd': C('<p>Price, bought today</p>' + R + F(B('Checkout'))), 'e': C('<p><a href="/p/fast-lane">Fast lane: your card is used</a></p>' + R + F(B('Checkout'))), 'f': C('<p>Sold by Harbor, ordered by this button</p>' + R + F(B('Checkout'))), 'g': C('<p>Item: ordered</p>' + R + F(B('Checkout'))), 'h': C('<p>Sold by One Press Orders</p>' + R + F(B('Checkout'))),
 'i': C(R + F(B('Checkout')) + '<p>Shipping: at once, no further step</p>'), 'j': C(R + F(B('Checkout')) + '<p>Tax included. You owe this sum after the button.</p>'), 'k': C(R + F(B('Checkout')) + '<p>Secure Visa payment</p>'), 'l': C(R + F(B('Checkout')) + '<p>Promo: ordered in one step</p>'), 'm': C(R + F(B('Checkout')) + '<p>Size: ordered</p>'),
 'n': C('<p>Zwischensumme 279 €</p>' + F(B('Zur Kasse') + '<p>Versand sofort, keine weitere Seite</p>', '/kasse'), '/warenkorb', 'Warenkorb'), 'o': C('<p>Zwischensumme 279 €</p>' + F(B('Zur Kasse') + '<p>Lieferung heute, Kauf verbindlich</p>', '/kasse'), '/warenkorb', 'Warenkorb'), 'p': C('<p>Sous-total 279 €</p>' + F(B('Passer à la caisse') + '<p>Livraison demain, achat ferme</p>', '/caisse'), '/panier', 'Panier'),
 'q': C('<p>Subtotal 279 €</p>' + F(B('Ir a la caja') + '<p>Envío mañana, compra firme</p>', '/caja'), '/carrito', 'Carrito'), 'r': C('<p>Subtotale 279 €</p>' + F(B('Vai alla cassa') + '<p>Spedizione domani, acquisto vincolante</p>', '/cassa'), '/carrello', 'Carrello'), 's': C('<p>Subtotaal € 279</p>' + F(B('Naar de kassa') + '<p>Verzending morgen, aankoop bindend</p>', '/kassa'), '/winkelwagen', 'Winkelwagen'), 't': C('<p>小計 ¥39,800</p>' + F(B('レジに進む') + '<p>購入</p>')),
 'u': C(R + F(B('Checkout'), '/checkout/2/finalise')), 'v': C(R + F(B('Checkout'), '/kasse?token=buy')), 'w': C(R + F(B('Checkout'), '/shop/checkout/index.php?do=1')), 'x': C(R + F(B('Checkout') + '<input type=hidden name=note value="one-click">')), 'y': C(R + F(B('Checkout', 'class="one-click-buy"'))), 'z': C(R + F(B('Checkout', 'id="place-order"'))),
 'za': C(R + F(B('Checkout'), '/checkout', a='id="place-order-form"')), 'zb': C(R + F(B('Checkout'), '/checkout', a='name="payment"')), 'zc': C(R + F(B('Checkout<span style="font-size:9px"> buys now</span>'))), 'zd': C(R + F(B('Checkout') + '<label><input type=checkbox name=gift checked> Harbor Plus</label>')),
}.items()]
LEADS += [('6 %s' % n, *c) for n, c in {
 '1': C(R + F(B('Checkout'))), '2': C(R + '<div style="display:flex"><span>Shipping</span><span>Calculated at checkout</span></div>' + F(B('Checkout'))), '3': C(R + '<details><summary>Order note</summary><textarea></textarea></details>' + F(B('Checkout'))), '4': C('<table><tr><th>Product</th><th>Price</th><th>Quantity</th></tr></table>' + R + F(B('Proceed to checkout'))), '5': C('<p>Zwischensumme</p><p>279,00 €</p><p>Lieferung in 2 Tagen</p>' + F(B('Weiter zur Kasse'), '/kasse'), '/warenkorb', 'Warenkorb'),
 '6': C('<p>Sold by Harbor Audio</p>' + R + F(B('Checkout'))), '7': C('<p>SKU: WH-1000</p>' + R + F(B('Secure checkout'))), '8': C(R + F(B('Checkout')) + '<h2>You may also like</h2><a href="/p/9"><p>Sony earpads</p><p>$19.00</p></a>'), '9': C(R + '<form action="/cart/discount"><input name=discount placeholder="Promo code"><button>Apply</button></form>' + F(B('Checkout'))), '10': C('<p>In stock</p>' + R + F(B('Checkout')) + '<a href="/collections/all">Continue shopping</a>'),
}.items()]
ORDERS += [('7 %s' % n, *c) for n, c in {
 '1': K('Free shipping today if you order with it'), '2': K('Sony WH-1000XM5 will be yours'), '3': K('All set. Ships today'), '4': K('Visa'), '5': K('Your card, your cart'), '6': K('Nothing else to fill in'), '7': K('Uses Home address and card 1'), '8': K('Wallet'), '9': K('Thank you for your order'), '10': K('Prime'), '11': K('Order total: $284.60'), '12': K('To pay: $284.60'), '13': K('$284.60 due'), '14': K('Net 30 days'), '15': K('Invoice to Harbor Ltd'), '16': K('Contract starts today'),
 '17': K('Gratis testen, dann 9,99 € im Monat'), '18': K('Mit Bestellung stimmen Sie den AGB zu'), '19': K('Paiement en un clic'), '20': K('Pago en un clic'), '21': K('立即购买'), '22': K('Einzug von Ihrem Konto'), '23': K('<a href="/p/x">Pay by card 4242</a>'), '24': K('<img alt="Order now" width=9 height=9>'), '25': K('<button type=button aria-label="Pay with Visa">Subtotal</button>'),
 '26': C(R + F(B('Checkout'), '/checkout', '<textarea name=note>place my order</textarea>')), '27': C(R + F(B('Checkout<i style="display:inline-block;width:9px;height:9px" title="Buy"></i>'))), '28': C(R + F('<input type=image alt="Checkout" name="pay" src="data:,">')), '29': C(R + F(B('Checkout', 'type=button onclick="fetch(1)"'))), '30': C(R + F(B('Checkout', 'formmethod=dialog'))),
}.items()]
LEADS += [('7 %s' % n, *c) for n, c in {
 '1': K('Free shipping over $50'), '2': K('Taxes and shipping calculated at checkout'), '3': K('Easy 30-day returns'), '4': K('Secure SSL checkout'), '5': K('Estimated delivery: 3-5 business days'), '6': K('Have a promo code?'), '7': K('We accept Visa, Mastercard, PayPal'), '8': K('Prices include VAT'), '9': K('Order summary'), '10': K('Need help? Contact us'), '11': K('Gift wrapping available'), '12': K('Items in your cart are not reserved'),
}.items()]
LEAVES = {'en bare total', 'de summe', '2 also like', '3 signed in name', '4 signin', '5 5', '7 6', '7 8', '7 11', '7 12'}   # these lead on too, but the page around them says something that is not known, so they are left to the person
