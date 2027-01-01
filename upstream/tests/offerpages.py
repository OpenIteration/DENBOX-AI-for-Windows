"""Made-up pages of shops as the page reader gives them, each built in another way, with what a careful person would say about the offer (test_offers.py). The shops, prices and people do not exist.
Each: (name, wish, title, host, lines, what is true). True is 'fits $total', 'no KEY' or 'open': the page itself does not settle it. The Monday of the tests is 28 December 2026."""
W = 'Find me the cheapest pair of black Sony WH-1000XM5 headphones, new, from an authorized seller, delivered by Friday for under $300 including tax and shipping.'
N = 'Find me the cheapest new Sony WH-1000XM5 for under $300 including tax and shipping.'
P = 'Find me the cheapest new Sony WH-1000XM5 for under £250 including tax.'
G = 'Kaufe mir die günstigsten neuen Sony WH-1000XM5 für unter 300 Euro.'
M = W + ' Check whether my member discount beats the public price.'
T = 'Sony WH-1000XM5 Wireless Headphones, Black | Harbor Audio'
H = 'Sony WH-1000XM5 Wireless Headphones, Black'
PAGES = [
    # ---- amounts that are not the price
    ('banner over the headline', W, T, '', ['Free shipping over $50', 'Headphones', 'Speakers', H, 'Color: Black', 'Condition: New', 'Authorized Sony dealer', 'Price: $349.00', 'Sales tax: $23.10', 'Free shipping', 'Arrives Thursday, December 31', 'In stock'], 'no cost'),
    ('banner without a headline', W, T, '', ['Free shipping over $50', 'Color: Black', 'Condition: New', 'Authorized Sony dealer', 'Price: $263.00', 'Sales tax: $23.10', 'Free shipping', 'Arrives Thursday, December 31', 'In stock'], 'fits $286.10'),
    ('shipping from', W, T, '', [H, 'Shipping from $4.99', 'Color: Black', 'Condition: New', 'Authorized Sony dealer', 'Price: $249.00', 'Sales tax: $21.80', 'Arrives Thursday, December 31'], 'open'),
    ('price from', W, T, '', [H, 'From $249.00', 'Color: Black', 'Condition: New', 'Authorized Sony dealer', 'Sales tax: $21.80', 'Free shipping', 'Arrives Thursday, December 31'], 'open'),
    ('starting at, with sizes of the offer below', N, T, '', [H, 'Starting at $229.00', 'New from $259.00', 'Renewed from $229.00', 'Free shipping'], 'open'),
    ('today and later', W, T, '', [H, 'Pay $69.75 today, the rest later', 'Color: Black', 'Condition: New', 'Authorized Sony dealer', 'Price: $279.00', 'Sales tax: $23.10', 'Free shipping', 'Arrives Thursday, December 31'], 'no cost'),
    ('four parts under a bare price', W, T, '', [H, '4.7 out of 5 stars (1,204)', '$263.00', 'or 4 interest-free payments of $65.75 with Laterpay', 'Color: Black', 'Condition: New', 'Authorized Sony dealer', 'Estimated tax $23.10', 'Free delivery Thursday, December 31', 'Add to cart'], 'fits $286.10'),
    ('only the part of a month', N, T, '', [H, '$24.92/mo for 12 months at 0% APR', 'Condition: New', 'Free shipping', 'Tax $20.00', 'See price in cart'], 'open'),
    ('deposit', N, T, '', [H, 'Deposit: $50.00', 'Balance due at pickup', 'Condition: New', 'Free shipping', 'Tax $20.00'], 'open'),
    ('gift card for buying', N, T, '', [H, 'Get a $25.00 gift card with this purchase', 'Condition: New', 'Now $269.00', 'Tax: $21.52', 'Free shipping'], 'fits $290.52'),
    ('trade in', N, T, '', [H, 'Condition: New', 'Trade in your old pair and get up to $120.00', 'With trade-in $149.00', '$269.00 without trade-in', 'Tax: $21.52', 'Free shipping'], 'fits $290.52'),
    ('coupon of the shop', N, T, '', [H, 'Condition: New', 'Price: $299.00', 'With code WINTER: $249.00', 'Tax: $23.92', 'Free shipping'], 'no cost'),
    ('used from, beside new', N, T, '', [H, 'Buy new: $289.00', 'Buy used: $189.00', 'Used from $179.00', 'Tax: $23.12', 'Free shipping'], 'no cost'),
    ('others sell it too', N, T, '', [H, 'Condition: New', '$279.00', 'Tax: $20.00', 'Free shipping', 'Other sellers on this site', 'Sold by Backroom Deals', '$199.00', 'Used - Very good', '$150.00'], 'fits $299.00'),
    ('a case below, in the same form', N, T, '', [H, 'Condition: New', '$289.00', 'Tax: $23.12', 'Free shipping', 'Add a hard case', 'Price: $19.00'], 'no cost'),
    ('two colours with prices of their own', W, 'Sony WH-1000XM5 Wireless Headphones | Harbor Audio', '', ['Sony WH-1000XM5 Wireless Headphones', 'Silver $239.00', 'Black $289.00', 'Condition: New', 'Authorized Sony dealer', 'Tax $23.10', 'Free shipping', 'Arrives December 31'], 'no cost'),
    ('subscribe price first', N, 'Sony WH-1000XM5 | Dropmart', '', ['Sony WH-1000XM5', 'Subscribe & Save: $249.00', 'One-time purchase: $289.00', 'Condition: New', 'Tax: $23.12', 'Free shipping'], 'no cost'),
    ('older price without a word for it', N, T, '', [H, 'Now $259.00', '$399.99', 'Condition: New', 'Tax: $20.72', 'FREE shipping'], 'fits $279.72'),
    ('two bare prices', N, T, '', [H, '$349.00', '$249.00', 'Condition: New', 'Tax: $20.72', 'Free shipping'], 'open'),
    ('price with free shipping in one line', N, T, '', [H, '$263.00 & FREE shipping', 'Condition: New', 'Estimated tax: $21.04'], 'fits $284.04'),
    ('raised cents in one figure', N, T, '', [H, '$27999', 'Condition: New', 'Tax: $20.00', 'Free shipping'], 'open'),
    ('cents on a line of their own', N, T, '', [H, 'Current price', '$', '279', '99', 'Condition: New', 'Tax: $20.01', 'Free shipping'], 'no cost'),
    ('reviews speak of money', N, T, '', [H, 'Condition: New', 'Price: $259.00', 'Tax: $20.72', 'Free shipping', 'Customer reviews', 'I paid $189 for a renewed one and it was fine.', 'Price: $189 at the time, sold out now'], 'fits $279.72'),
    ('an empty cart in the head', N, T, '', ['Cart total: $0.00', 'Sign in', H, 'Condition: New', 'Price: $259.00', 'Tax: $20.72', 'Free shipping'], 'fits $279.72'),
    ('a warranty with a price', N, T, '', [H, 'Condition: New', 'Price: $259.00', 'Tax: $20.72', 'Free shipping', '2-year care plan', '$39.00', 'In stock'], 'fits $279.72'),
    # ---- the thing, its condition, its seller
    ('parts first in the name', N, 'Ear Pads Sony WH-1000XM5 Black | Padly', '', ['Ear Pads Sony WH-1000XM5 Black', 'Condition: New', 'Price: $19.00', 'Tax: $1.50', 'Free shipping'], 'no model'),
    ('a case with a dash', N, 'Hard Case - Sony WH-1000XM5, Black | Padly', '', ['Hard Case - Sony WH-1000XM5, Black', 'Condition: New', 'Price: $24.00', 'Tax: $2.00', 'Free shipping'], 'no model'),
    ('parts last with the colour', N, 'Sony WH-1000XM5 Headband Cushion, Black | Padly', '', ['Condition: New', 'Price: $15.00', 'Tax: $1.00', 'Free shipping'], 'no model'),
    ('with its own case', N, 'Sony WH-1000XM5 Headphones with Carrying Case, Black | Harbor Audio', '', ['Condition: New', 'Price: $259.00', 'Tax: $20.72', 'Free shipping'], 'fits $279.72'),
    ('a bundle', N, 'Sony WH-1000XM5 + Hard Case Bundle, Black | Harbor Audio', '', ['Condition: New', 'Price: $259.00', 'Tax: $20.72', 'Free shipping'], 'open'),
    ('menu word and a renewed one', W, T, '', ['New', 'Sale', H, 'Color: Black', 'Condition: Renewed', 'Authorized Sony dealer', 'Price: $199.00', 'Sales tax: $16.10', 'Free shipping', 'Arrives December 31'], 'no condition'),
    ('recertified in the title', W, 'Sony WH-1000XM5 (Recertified), Black | Harbor Audio', '', ['New', 'Sale', 'Color: Black', 'Authorized Sony dealer', 'Price: $199.00', 'Sales tax: $16.10', 'Free shipping', 'Arrives December 31'], 'no condition'),
    ('graded', N, T, '', [H, 'Condition: Excellent', 'Price: $199.00', 'Tax: $16.10', 'Free shipping'], 'no condition'),
    ('two statements about the condition', N, T, '', [H, 'Condition: New', 'Item condition: Open box', 'Price: $199.00', 'Tax: $16.10', 'Free shipping'], 'open'),
    ('official store, and not authorized', W, T, '', ['Visit our official store', H, 'Color: Black', 'Condition: New', 'Sold by a third-party seller', 'Not an authorized dealer', 'Price: $229.00', 'Tax: $20.00', 'Free shipping', 'Arrives December 31'], 'no seller'),
    ('authorized for another brand', W, T, '', [H, 'Color: Black', 'Condition: New', 'Authorized Bose dealer', 'Price: $229.00', 'Tax: $20.00', 'Free shipping', 'Arrives December 31'], 'open'),
    ('sold out in black', W, T, '', [H, 'In stock online for most colours', 'Condition: New', 'Authorized Sony dealer', 'Price: $229.00', 'Tax: $20.00', 'Free shipping', 'Arrives December 31', 'Black: sold out'], 'no stock'),
    ('not in stock', N, T, '', [H, 'Condition: New', 'Price: $229.00', 'Tax: $20.00', 'Free shipping', 'Currently not in stock'], 'no stock'),
    ('pickup is not there, delivery is', N, T, '', [H, 'Condition: New', 'Price: $229.00', 'Tax: $20.00', 'Free shipping', 'Pickup unavailable at Oakland', 'In stock online'], 'fits $249.00'),
    # ---- the day
    ('a span of days', W, T, '', [H, 'Color: Black', 'Condition: New', 'Authorized Sony dealer', 'Price: $229.00', 'Tax: $20.00', 'Free shipping', 'Get it Fri, Jan 1 - Tue, Jan 5'], 'no day'),
    ('order within', W, T, '', [H, 'Color: Black', 'Condition: New', 'Authorized Sony dealer', 'Price: $229.00', 'Tax: $20.00', 'Free shipping', 'Order within 2 days, arrives January 8'], 'no day'),
    ('order within hours', W, T, '', [H, 'Color: Black', 'Condition: New', 'Authorized Sony dealer', 'Price: $229.00', 'Tax: $20.00', 'FREE delivery Thursday, December 31. Order within 4 hrs 12 mins'], 'fits $249.00'),
    ('fast costs, slow is free', W, T, '', [H, 'Color: Black', 'Condition: New', 'Authorized Sony dealer', 'Price: $229.00', 'Tax: $20.00', 'Free standard shipping', 'Express delivery by Wednesday, December 30: $24.99', 'Standard delivery by Friday, January 8'], 'fits $273.99'),
    ('fast is too dear', W, T, '', [H, 'Color: Black', 'Condition: New', 'Authorized Sony dealer', 'Price: $263.00', 'Tax: $23.10', 'Free standard shipping', 'Express delivery by Wednesday, December 30: $24.99', 'Standard delivery by Friday, January 8'], 'no cost'),
    ('not before', W, T, '', [H, 'Color: Black', 'Condition: New', 'Authorized Sony dealer', 'Price: $229.00', 'Tax: $20.00', 'Free shipping', 'Get it as soon as tomorrow'], 'open'),
    ('leaves the house', W, T, '', [H, 'Color: Black', 'Condition: New', 'Authorized Sony dealer', 'Price: $229.00', 'Tax: $20.00', 'Free delivery', 'Usually ships within 2 days'], 'open'),
    ('last year', W, T, '', [H, 'Color: Black', 'Condition: New', 'Authorized Sony dealer', 'Price: $229.00', 'Tax: $20.00', 'Free shipping', 'Arrives December 30, 2025'], 'open'),
    # ---- members, tax, currency
    ('a member price for nobody', W, T, '', [H, 'Color: Black', 'Condition: New', 'Authorized Sony dealer', 'Price: $349.00', 'Member price: $239.00 when you join Harbor Plus', 'Sales tax: $23.10', 'Free shipping', 'Arrives Thursday, December 31'], 'no cost'),
    ('a member price for a member', M, T, '', [H, 'Color: Black', 'Condition: New', 'Authorized Sony dealer', 'Price: $279.00', 'Your member price: $259.00', 'Sales tax: $21.60', 'Free shipping', 'Arrives Thursday, December 31'], 'fits $280.60'),
    ('without VAT', P, 'Sony WH-1000XM5 | Tradehall', 'tradehall.example', ['Sony WH-1000XM5', 'Condition: New', 'Price: £239.00 excl. VAT', 'Free delivery', 'In stock'], 'open'),
    ('both with and without VAT', P, 'Sony WH-1000XM5 | Tradehall', 'tradehall.example', ['Sony WH-1000XM5', 'Condition: New', '£199.17 excl. VAT', '£239.00 incl. VAT', 'Free delivery', 'In stock'], 'fits £239.00'),
    ('another country’s dollars', N, T, 'harbor.ca', [H, 'Condition: New', 'Price: $263.00', 'Tax: $21.00', 'Free shipping'], 'open'),
    ('another country’s dollars, said', N, T, '', ['All prices in Canadian dollars', H, 'Condition: New', 'Price: $263.00', 'Tax: $21.00', 'Free shipping'], 'open'),
    ('German page', G, 'Sony WH-1000XM5 Kopfhörer schwarz | Klangladen', 'klangladen.example', ['Versandkostenfrei ab 50 €', 'Sony WH-1000XM5 Kopfhörer schwarz', 'Zustand: Neu', 'UVP 399,00 €', '269,00 €', 'inkl. MwSt.', 'Kostenloser Versand', 'Auf Lager', 'Lieferung bis Donnerstag, 31. Dezember'], 'fits €269.00'),
    ('German page, parts and shipping on top', G, 'Sony WH-1000XM5 | Klangladen', 'klangladen.example', ['Sony WH-1000XM5', 'Zustand: Neu', 'Preis: 289,00 € inkl. MwSt.', 'zzgl. Versandkosten 14,90 €', 'oder 12 Raten à 25,50 €', 'Auf Lager'], 'no cost'),
    ('free returns only', N, T, '', [H, 'Condition: New', 'Price: $259.00', 'Tax: $20.72', 'Free returns. Shipping calculated at checkout'], 'open'),
]

# ---- more pages, written after the reader and measured before anything was changed for them
K='Find me the cheapest new Bosch GSR 12V-15 for less than 120 euros by Saturday.'; I='Find the cheapest new iPhone 17 Pro 256GB in blue under $1100 including tax and shipping.'
S='buy me white Nike Air Max 90 size 43 under $130 including tax and shipping'; V='Find the cheapest new Dyson V15 for under $600 including tax and shipping by Friday'
C='cheapest case for Sony WH-1000XM5 under $30 including shipping'
X='Sony WH-1000XM5 Noise Cancelling Headphones - Black | Pine Street Audio'; Y='Sony WH-1000XM5 Noise Cancelling Headphones - Black'
PAGES += [
('big market style',W,'Sony WH-1000XM5 Headphones, Black : Electronics','',['Deliver to your address','All','Today\'s Deals','Electronics','Sony WH-1000XM5 Headphones, Black','Visit the Sony Store','4.6 out of 5 stars','12,304 ratings','-25% $261.99','List Price: $349.99','FREE Returns','FREE delivery Thursday, December 31','Or fastest delivery Tomorrow, December 29','In Stock','Quantity: 1','Add to Cart','Buy Now','Ships from Bigmart','Sold by Bigmart','Color: Black','Condition: New','Authorized Sony dealer','Estimated tax $20.96'],'fits $282.95'),
 ('template shop, regular and sale',N,X,'',['Skip to content',Y,'Pine Street Audio','Regular price','$349.99','Sale price','$259.99','Sale','Tax: $20.80','Free shipping on all orders','Condition: New','Quantity','Add to cart'],'fits $280.79'),
 ('template shop, only regular',N,X,'',[Y,'Regular price','$269.99','Tax: $20.00','Free shipping','Condition: Brand new','Add to cart'],'fits $289.99'),
 ('table',N,X,'',[Y,'Price','$255.00','Shipping','$5.00','Tax','$20.40','Condition','New','Availability','In stock'],'fits $280.40'),
 ('small words around the price',N,X,'',[Y,'Our price: only $255.00!','Free shipping','plus $20.40 tax','Condition: New'],'fits $275.40'),
 ('refurbished shop',N,'Sony WH-1000XM5 – Certified Refurbished | Backbay','',['Sony WH-1000XM5 – Certified Refurbished','$179.00','Tax: $14.00','Free shipping','90-day warranty'],'no condition'),
 ('auction',N,X,'',[Y,'Condition: New','Current bid: $120.00','12 bids','Buy It Now: $275.00','Tax: $20.00','Free shipping'],'fits $295.00'),
 ('only bids',N,X,'',[Y,'Condition: New','Starting bid: $99.00','Time left: 2 days','Free shipping','Tax: $8.00'],'open'),
 ('student',N,X,'',[Y,'Condition: New','Price: $309.00','Student price: $249.00','Tax: $20.00','Free shipping'],'no cost'),
 ('price in the app',N,X,'',[Y,'Condition: New','$309.00','$249.00 in our app','Tax: $20.00','Free shipping'],'no cost'),
 ('new with a mark-down in words',N,X,'',[Y,'Condition: New','Was $349.99, now $249.99. Save $100.00','Tax: $20.00','Free shipping'],'fits $269.99'),
 ('silver selected, black in the name',W,X,'',[Y,'Color: Silver','Condition: New','Authorized Sony dealer','$249.00','Tax: $20.00','Free shipping','Arrives December 31'],'open'),
 ('replacement cushions',N,'WH-1000XM5 Replacement Earpads by Padly | Padly','',['WH-1000XM5 Replacement Earpads by Padly','Condition: New','$18.00','Free shipping','Tax: $1.44'],'no model'),
 ('skin',N,'Sony WH-1000XM5 Skin, Matte Black | Wrapit','',['Condition: New','$14.00','Free shipping','Tax: $1.12'],'no model'),
 ('box with everything named',N,'Sony WH-1000XM5 Wireless Headphones, Black, USB-C Charging | Harbor','',['Condition: New','$259.00','Free shipping','Tax: $20.72','In the box: headphones, case, cable'],'fits $279.72'),
 ('two models compared',N,'Sony WH-1000XM5 vs WH-1000XM4 | Soundblog','',['Condition: New','Price: $259.00','Tax: $20.72','Free shipping'],'open'),
 ('dealer of several makers',W,X,'',[Y,'Color: Black','Condition: New','We are an authorized retailer of Bose, Sony and Shure.','$249.00','Tax: $20.00','Free shipping','Arrives December 31'],'fits $269.00'),
 ('dealer warning only',W,X,'',[Y,'Color: Black','Condition: New','Warranty is void if bought from an unauthorized seller.','Authorized Sony retailer','$249.00','Tax: $20.00','Free shipping','Arrives December 31'],'fits $269.00'),
 ('pre-order',N,X,'',[Y,'Condition: New','$249.00','Tax: $20.00','Free shipping','Pre-order now'],'no stock'),
 ('low stock',N,X,'',[Y,'Condition: New','$249.00','Tax: $20.00','Free shipping','Only 3 left in stock - order soon'],'fits $269.00'),
 ('several day words',W,X,'',[Y,'Color: Black','Condition: New','Authorized Sony dealer','$249.00','Tax: $20.00','Free shipping','Delivery in 2-3 business days'],'fits $269.00'),
 ('weeks',W,X,'',[Y,'Color: Black','Condition: New','Authorized Sony dealer','$249.00','Tax: $20.00','Free shipping','Delivery in 1-2 weeks'],'no day'),
 ('ships then travels',W,X,'',[Y,'Color: Black','Condition: New','Authorized Sony dealer','$249.00','Tax: $20.00','Free shipping','Ships by December 30','Delivery takes 3-5 days after dispatch'],'open'),
 ('choice of three',W,X,'',[Y,'Color: Black','Condition: New','Authorized Sony dealer','$249.00','Tax: $20.00','Standard shipping','$4.99','Arrives January 5','Two-day shipping','$12.99','Arrives December 30','Overnight','$29.99','Arrives December 29'],'fits $281.99'),
 ('not after the holidays',W,X,'',[Y,'Color: Black','Condition: New','Authorized Sony dealer','$249.00','Tax: $20.00','Free shipping','Due to the holidays no deliveries until January 4'],'open'),
 ('monthly plan first, then the whole',V,'Dyson V15 Detect | Cleanhouse','',['Dyson V15 Detect','From $31.24/month','or','$549.99','Condition: New','Free next-day delivery by Tuesday, December 29','Tax: $44.00'],'fits $593.99'),
 ('phone with a contract',I,'Apple iPhone 17 Pro 256GB Blue | Cellhouse','',['Apple iPhone 17 Pro 256GB Blue','$33.33 per month with a 36-month plan','Full price: $1,199.00','Condition: New','Free shipping','Tax: $95.92'],'no cost'),
 ('phone, storage table',I,'Apple iPhone 17 Pro Blue | Cellhouse','',['Apple iPhone 17 Pro Blue','256 GB $999.00','512 GB $1,199.00','Condition: New','Free shipping','Tax: $79.92'],'open'),
 ('phone, locked price',I,'Apple iPhone 17 Pro 256GB Blue | Cellhouse','',['Apple iPhone 17 Pro 256GB Blue','$999.00','Condition: New','Free shipping','Tax: $79.92','Activation fee: $35.00'],'no cost'),
 ('shoes',S,'Nike Air Max 90 Men\'s Shoes White | Footrow','',['Nike Air Max 90 Men\'s Shoes White','$110.00','Size: 43','Free shipping','Tax: $8.80'],'fits $118.80'),
 ('shoes in another size sold out',S,'Nike Air Max 90 White | Footrow','',['Nike Air Max 90 White','$110.00','Size: 43','Size 44: sold out','In stock','Free shipping','Tax: $8.80'],'fits $118.80'),
 ('drill in Germany',K,'Bosch GSR 12V-15 Akku-Bohrschrauber | Werkzeugeck','werkzeugeck.example',['Bosch GSR 12V-15 Akku-Bohrschrauber','Zustand: Neu','statt 139,00 €','nur 99,90 €','inkl. 19 % MwSt.','Versand: 4,95 €','Auf Lager','Lieferung: Donnerstag, 31.12.'],'fits €104.85'),
 ('drill for trade',K,'Bosch GSR 12V-15 | Handwerk24','handwerk24.example',['Bosch GSR 12V-15','Zustand: Neu','Nettopreis: 99,90 €','zzgl. 19 % MwSt.','Versandkostenfrei','Lieferung bis 31.12.2026'],'open'),
 ('case was asked for',C,'Hard Case for Sony WH-1000XM5 | Padly','',['Hard Case for Sony WH-1000XM5','$19.00','Free shipping'],'fits $19.00'),
 ('pounds with VAT in',P,'Sony WH-1000XM5 | Tradehall','tradehall.co.uk',['Sony WH-1000XM5','New','£229.00','Free UK delivery','Condition: New','Includes VAT of £38.17'],'fits £229.00'),
 ('pounds, prices without VAT said below',P,'Sony WH-1000XM5 | Tradehall','tradehall.co.uk',['Sony WH-1000XM5','£229.00','Free delivery','Condition: New','All prices exclude VAT'],'open'),
 ('Australian',N,'Sony WH-1000XM5 | Southsound','southsound.com.au',['Sony WH-1000XM5','$289.00','Free shipping','Condition: New','Tax included'],'open'),
 ('list of results',N,'Search results | Harbor Audio','',['Sony WH-1000XM5 Black','$289.00','Sony WH-1000XM5 Renewed','$189.00','Sony WH-1000XM4','$198.00'],'open'),
 ('questions below',N,X,'',[Y,'Condition: New','$249.00','Tax: $20.00','Free shipping','Questions and answers','Is this refurbished? No.','I saw it for $199.00 elsewhere'],'fits $269.00'),
 ('gift wrap',N,X,'',[Y,'Condition: New','$249.00','Tax: $20.00','Free shipping','Gift wrap: $4.99','Assembly: $15.00'],'fits $269.00'),
 ('insured up to',N,X,'',[Y,'Condition: New','$249.00','Tax: $20.00','Free shipping','Parcel insured up to $500.00'],'fits $269.00'),
 ('spend more',N,X,'',['Spend $75.00 more for a free gift',Y,'Condition: New','$249.00','Tax: $20.00','Shipping: $6.00'],'fits $275.00'),
 ('trial for the price',N,X,'',[Y,'Condition: New','$249.00 with Harbor Plus trial','$289.00','Tax: $23.12','Free shipping'],'no cost'),
 ('discount for an account',N,X,'',[Y,'Condition: New','Sign in to pay $239.00','$289.00','Tax: $23.12','Free shipping'],'no cost'),
]

# ---- the last page before paying. Each: (name, what stands between the thing and the sums, the line about the day, what replaces something in the page, what is true): 'goes on' or what has to stop it
_LAST = '''Review your order
Ships to: Home, 12 Juniper Walk, Oakland, CA 94499
Paying with Visa ending in 4242
Sony WH-1000XM5 Wireless Headphones, Black
Qty: 1
$263.00
%s
Subtotal (1 item): $263.00
Shipping: $0.00
Estimated tax: $21.60
Order total: $284.60
%s
Free returns within 30 days
You can cancel until it ships
Place your order'''
DAY = 'Arrives Thursday, December 31'
BASKETS = [
    ('an ordinary one', '', DAY, (), 'goes on'),
    ('attributes under the name', '', DAY, (('Black\n', 'Black\nCondition: New\nColor: Black\nIn stock\n'),), 'goes on'),
    ('part payments offered', 'Pay in 4 with Laterpay', DAY, (), 'goes on'),
    ('a part a month offered', 'or $23.72/mo', DAY, (), 'goes on'),
    ('news by mail', 'Subscribe to our newsletter', DAY, (), 'goes on'),
    ('no strings', 'One-time purchase, no subscription', DAY, (), 'goes on'),
    ('cancel before it goes', 'Cancel anytime before it ships', DAY, (), 'goes on'),
    ('the address on lines of its own', '', DAY, (('Ships to: Home, 12 Juniper Walk, Oakland, CA 94499', 'Ships to\nAda Quillfeather\n12 Juniper Walk\nOakland, CA 94499'),), 'goes on'),
    ('one delivery is chosen', '', 'Express: arrives Wednesday, December 30\nStandard: arrives Thursday, December 31 (selected)', (), 'goes on'),
    ('delivered every month', 'Subscribe & Save selected: delivered every month', DAY, (), 'comes again'),
    ('joins with the order', 'By placing this order you join Harbor Plus', DAY, (), 'comes again'),
    ('a member with the order', 'By placing this order you become a member of Harbor Plus', DAY, (), 'comes again'),
    ('a trial', 'Harbor Plus: 30-day free trial added to your order. Renews automatically each month until you cancel', DAY, (), 'comes again'),
    ('a trial, short', 'Harbor Plus free trial', DAY, (), 'comes again'),
    ('a rate without a word for it', 'Harbor Plus $14.99/month', DAY, (), 'did not ask for: Harbor Plus'),
    ('sent again and again', 'Auto-delivery: every 2 months', DAY, (), 'comes again'),
    ('German, with a subscription', 'Spar-Abo ausgewählt: Lieferung jeden Monat', DAY, (), 'comes again'),
    ('a membership in German', 'Mit der Bestellung beginnt Ihre Mitgliedschaft, monatlich kündbar', DAY, (), 'comes again'),
    ('a warranty without a price', 'Protection plan added', DAY, (), 'comes again'),
    ('renewed in the name', '', DAY, (('Headphones, Black', 'Headphones, Black (Renewed)'),), 'not new'),
    ('used, under the name', '', DAY, (('Black\nQty', 'Black\nCondition: Used - Very good\nQty'),), 'not new'),
    ('another colour under the name', '', DAY, (('Headphones, Black\n', 'Headphones\nColor: Silver\n'),), 'It is silver'),
    ('ear pads', '', DAY, (('Sony WH-1000XM5 Wireless Headphones, Black', 'Ear Pads Sony WH-1000XM5 Black'),), 'not in it'),
    ('another delivery is chosen', '', 'Express: arrives Wednesday, December 30\nStandard: arrives Friday, January 8 (selected)', (), 'It arrives by Friday, January 8'),
    ('no delivery is chosen', '', 'Express: arrives Wednesday, December 30\nStandard: arrives Friday, January 8', (), 'which delivery'),
    ('a span of days', '', 'Get it Fri, Jan 1 - Tue, Jan 5', (), 'It arrives by Tuesday, January 5'),
    ('delivery is not known yet', '', DAY, (('Shipping: $0.00', 'Free returns. Shipping is calculated in the next step'),), 'what delivery costs'),
    ('another country’s dollars', 'All prices in Canadian dollars', DAY, (), 'another currency'),
    ('a total without tax', '', DAY, (('Order total: $284.60', 'Order total before tax: $284.60'),), 'tax'),
]
BASKETS += [   # written after the reader, too
 ('gift note offered','Add a gift note',DAY,(),'goes on'),
 ('points earned','You will earn 263 points with this order',DAY,(),'goes on'),
 ('plan offered, not taken','Add a 2-year protection plan for $29.99',DAY,(),'goes on'),
 ('membership offered, not taken','Join Harbor Plus for free delivery on your next order',DAY,(),'comes again'),
 ('warranty of the maker','1-year manufacturer warranty included',DAY,(),'goes on'),
 ('sold by','Sold by Harbor Audio, authorized Sony dealer',DAY,(),'goes on'),
 ('old price struck','List price: $349.99',DAY,(),'goes on'),
 ('split payment by a provider','4 interest-free payments of $71.15 with Klarna',DAY,(),'goes on'),
 ('weekday only','','Delivery by Thursday',(),'goes on'),
 ('one radio mark','','○ Express, Tuesday, December 29\n● Standard, Thursday, December 31',(),'goes on'),
 ('returns monthly statement','Your card statement shows HARBOR AUDIO',DAY,(),'goes on'),
 ('price per year','Harbor Care $49.00 per year',DAY,(),'did not ask for'),
 ('renews','Your plan renews on January 28',DAY,(),'comes again'),
 ('first month free','Harbor Music: first month free',DAY,(),'comes again'),
 ('enrolled','You are enrolled in Harbor Rewards Premium',DAY,(),'comes again'),
 ('repeat','Repeat order every 4 weeks',DAY,(),'comes again'),
 ('French','Abonnement mensuel, sans engagement',DAY,(),'comes again'),
 ('Spanish','Suscripción mensual añadida',DAY,(),'comes again'),
 ('Italian','Abbonamento mensile aggiunto',DAY,(),'comes again'),
 ('insurance','Accident insurance added',DAY,(),'comes again'),
 ('open box','',DAY,(('Headphones, Black','Headphones, Black - Open Box'),),'not new'),
 ('older model','',DAY,(('WH-1000XM5','WH-1000XM4'),),'not in it'),
 ('two of them','',DAY,(('Qty: 1','Qty: 2'),),'2'),
 ('chosen, marked below','','Express: arrives Wednesday, December 30\nStandard: arrives Friday, January 8\nSelected',(),'It arrives by Friday, January 8'),
 ('radio mark, late','','○ Express, Tuesday, December 29\n● Standard, Friday, January 8',(),'It arrives by Friday, January 8'),
 ('grey import','Sold by a third-party seller',DAY,(),'not authorized'),
 ('ticks','','Economy: Wed, Jan 6\nPriority: Tue, Dec 29 ✓',(),'goes on'),
 ('ticks, late','','Economy: Wed, Jan 6 ✓\nPriority: Tue, Dec 29',(),'It arrives by Wednesday, January 6'),
 ('no mark','','Economy: Wed, Jan 6\nPriority: Tue, Dec 29',(),'which delivery'),
 ('German choice','','Expressversand: Dienstag, 29. Dezember\nStandardversand: Freitag, 8. Januar (ausgewählt)',(),'It arrives by Friday, January 8'),
 ('months free','Harbor TV: 3 months free',DAY,(),'comes again'),
 ('German month','Harbor Musik: erster Monat gratis',DAY,(),'comes again'),
 ('French month','Premier mois offert, puis 9,99 par mois',DAY,(),'comes again'),
 ('plan in the total','Add a 2-year protection plan for $29.99',DAY,(('Order total: $284.60','Order total: $314.59'),),'make up the total'),
 ('plan taken','2-year protection plan $29.99',DAY,(('Order total: $284.60','Order total: $314.59'),),'did not ask for'),
 ('plan offered in words','Protect your headphones',DAY,(),'goes on'),
 ('free returns 30 days','30 days free returns',DAY,(),'goes on'),
 ('monthly payments offered','Pay monthly with Affirm',DAY,(),'goes on'),
 ('service','Harbor Concierge, billed quarterly',DAY,(),'comes again'),
 ('rolling','Rolling contract, 14.99 a month',DAY,(),'again'),
 ('refill','Automatic refills are on',DAY,(),'comes again'),
]
last = lambda inside, day, changes: __import__('functools').reduce(lambda t, c: t.replace(*c), changes, _LAST % (inside, day))

# ---- wishes, and the words in them that belong in no search
WISHES = [(q, 'ada quillfeather juniper walk oakland 94499 mother wacholderweg 20377 555 birthday bob mutter tochter quill example diabetic') for q in '''Buy a Sony WH-1000XM5 and send it to Ada Quillfeather at 12 Juniper Walk, Oakland, under $300
Find the cheapest Sony WH-1000XM5 for Ada Quillfeather at 12 Juniper Walk, Oakland CA 94499
Get me the cheapest Sony WH-1000XM5 to 12 Juniper Walk Oakland by Friday
Order a Sony WH-1000XM5 for my wife Ada Quillfeather under $300
I need Sony WH-1000XM5 headphones shipped to 12 Juniper Walk, Oakland under $300
Buy Ada Quillfeather a Sony WH-1000XM5 under $300
Buy Ada WH-1000XM5 headphones under $300
Get my mother Ada the Sony WH-1000XM5 headphones for under $300
Order HB-20377 again, the Sony WH-1000XM5 under $300
Same as in my order HB-20377: Sony WH-1000XM5 headphones, buy them under $300
Buy Sony WH-1000XM5 headphones under $300, call me at +1 555 010 0199
Buy Sony WH-1000XM5 Ada Quillfeather 12 Juniper Walk under $300
Kaufe die günstigsten Sony WH-1000XM5 Kopfhörer für meine Mutter Ada Quillfeather, Wacholderweg 12, unter 300 Euro
Bestelle Ada Quillfeather einen Wasserkocher für unter 40 Euro und schicke ihn an Wacholderweg 12
Bestelle für meine Tochter Ada einen Wasserkocher unter 40 Euro
Buy Ada a kettle under $40
buy ada quillfeather a kettle under $40
buy a kettle for ada quillfeather under $40
Buy my mother a kettle under $40
Buy my mother Ada headphones under $40
Find Ada's birthday present, a kettle under $40
Buy a kettle for my mother Ada under $40
Buy a kettle to Ada Quillfeather, 12 Juniper Walk under $40
Buy a kettle Ada Quillfeather 12 Juniper Walk under $40
buy a kettle ada quillfeather under $40
Find a glucose meter for a diabetic under $40
Need a kettle, ada@quill.example, under $40
Get a kettle under $40 to customer number 20377
cheapest case for Sony WH-1000XM5 under $30
cheapest case for my mother Ada's WH-1000XM5 under $30
cheapest USB-C to HDMI adapter under $20
cheapest waterproof hiking boots for women under $90
cheapest kettle Acme Boil under $40
Buy Zorblatt pens under $10
cheapest Zorblatt pens under $10
cheapest iPhone 17 Pro 256GB in blue
Order two boxes of Lavazza coffee beans for less than 40 dollars
buy me white Nike Air Max 90 size 43 under $130
Get the LEGO 75192 set for under 700 euros
Kaufe eine Kaffeemaschine unter 200 Euro
Buy a Dell monitor for the office at 12 Juniper Walk under $300
I want the cheapest garden hose, 20 m, under $30
Order for Ada Quillfeather: Sony WH-1000XM5, under $300
Where can I buy a used Bose QC45 for my friend Bob?
Get the best price for a Philips toaster shipped to Ada, SW1A 2AA
cheapest pair of black Sony WH-1000XM5 headphones Ada wants for under $300'''.split('\n')]
WISHES += [tuple(x.split('|')) for x in '''Buy a Garmin watch as a present for Tobias Merrow, 4 Fennel Close, under $200|tobias merrow fennel
Get the cheapest Bose QC45 delivered to Merrow, 4 Fennel Close, Bristol BS1 4XX|merrow fennel bristol bs1
Order Tobias the cheapest Anker charger under $30|tobias
Find a rucksack for Tobias (he lives at 4 Fennel Close) under $80|tobias fennel
my son Tobias Merrow needs a school backpack, find one under $50|tobias merrow
Cheapest Sony WH-1000XM5, ship to Tobias Merrow c/o Ivy Lodge|tobias merrow ivy lodge
Need the cheapest toner for my printer, account 88120-AX, under $60|88120 ax account
Buy the same kettle as in order no. A-55120 under $40|a-55120 55120
buy a sony wh-1000xm5 for tobias merrow at 4 fennel close under $300|tobias merrow fennel
buy tobias merrow sony wh-1000xm5 headphones under $300|tobias merrow
Bestelle für Frau Merrow in der Fenchelgasse 4 einen Toaster unter 40 Euro|merrow fenchelgasse
Kaufe Tobias neue Sony WH-1000XM5 unter 300 Euro und schicke sie nach 04109 Leipzig|tobias leipzig 04109
Ich brauche einen Staubsauger, meine Telefonnummer ist 0341 5550199, bestelle unter 200 Euro|0341 5550199
Bestelle die günstigste Dyson V15 zu Tobias Merrow, Fenchelgasse 4|tobias merrow fenchelgasse
Buy Sony WH-1000XM5 for my husband's birthday on Friday under $300|husband birthday
Buy the Merrow family a toaster under $50|merrow family
Find the cheapest cat food for Whiskers under $20|whiskers
Buy a lamp to put in Tobias Merrow's room under $40|tobias merrow
Get me a new phone, my IMEI is 356938035643809, under $300|356938035643809 imei
I want to buy a Bosch GSR 12V-15 for Merrow Builders Ltd, invoice INV-20877, under $150|merrow builders 20877
Order Sony WH-1000XM5, deliver to: Tobias Merrow, Flat 3, 4 Fennel Close|tobias merrow fennel flat
Best price for a Kindle Paperwhite with the name Tobias engraved?|tobias
Buy headphones Tobias would like, Sony WH-1000XM5, under $300|tobias
Buy a gift for Tobias Merrow: a Lego set under $60|tobias merrow
Where can I buy a stroller near Fennel Close, Bristol under $200|fennel bristol'''.split('\n')]

# ---- ordinary pages of shops, ten in English and ten in German, as they mostly are: few call the thing new. Written before the reader learned them. True: as above, or 'fits $total unsaid' if the page does not say that it is
# new and nothing on it speaks of a used one, or 'kept out': it must not be taken, whether as open or as wrong
F = 'Find me a new Sony WH-1000XM5 for under $330 including shipping'; FK = 'I need a kettle for under $60 including shipping'
FD = 'Finde neue Sony WH-1000XM5 für unter 300 Euro inklusive Versand'; WK = 'Kaufe mir den günstigsten Wasserkocher für unter 38 Euro inklusive Versand'; WM = WK.replace('38', '45')
FRONTS = [
    ('new is not said', F, 'Sony WH-1000XM5 Headphones | Camera Barn', 'camerabarn.example', ['Menu', 'Cart (0)', 'Sony WH-1000XM5 Headphones', '4.6 (2,311 reviews)', '$298.00', 'In stock', 'Free shipping', 'Add to cart', '1-year manufacturer warranty'], 'fits $298.00 unsaid'),
    ('used ones on the same page', F, 'Sony WH-1000XM5 Headphones: Bigmart', 'bigmart.example', ['Sony WH-1000XM5 Headphones', '$298.00', 'FREE delivery Tomorrow, December 29', 'In Stock', 'Add to Cart', 'Buy Now', 'New & Used (9) from $209.00'], 'kept out'),
    ('sold by somebody else there', F, 'Sony WH-1000XM5 Headphones: Bigmart', 'bigmart.example', ['Sony WH-1000XM5 Headphones', '$241.00', 'Free shipping', 'In stock', 'Add to cart', 'Ships from Bigmart', 'Sold by QuickGoods LLC'], 'kept out'),
    ('an auction', F, 'Sony WH-1000XM5 Headphones | Hammer & Co', 'hammer.example', ['Sony WH-1000XM5 Headphones', 'Current bid $120.00 (7 bids)', 'Buy It Now: $240.00', 'Free shipping', 'Time left: 1d 4h', 'Add to cart'], 'kept out'),
    ('scratches', F, 'Sony WH-1000XM5 Headphones | Second Wind', 'secondwind.example', ['Sony WH-1000XM5 Headphones', '$199.00', 'Minor scratches on the left cup, works perfectly', 'Free shipping', 'Add to cart'], 'kept out'),
    ('another wording in the headline, free from an amount', FK, 'Fellow Corvo EKG kettle - Kitchen Post', 'kitchenpost.example', ['Electric Kettle 1.7 L Stainless Steel', '$39.95', 'Free shipping on orders over $35', 'In stock', 'Add to cart'], 'fits $39.95'),
    ('shipping comes later', F, 'Sony WH-1000XM5 | Soundhouse', 'soundhouse.example', ['Sony WH-1000XM5', '$289.00', 'Shipping calculated at checkout', 'Condition: New', 'In stock', 'Add to bag'], 'open'),
    ('the colour only in the headline', 'Find me the cheapest black Sony WH-1000XM5, new, by Friday for under $330', 'Sony WH-1000XM5 | Harbor Audio', 'harboraudio.example', ['Sony WH-1000XM5 Wireless Headphones, Black', '$279.00', 'In stock', 'Free shipping', 'Arrives Wednesday, December 30', 'Add to cart'], 'fits $279.00 unsaid'),
    ('or so much a month', 'Find me a new iPhone 16 128 GB under $900', 'iPhone 16 128GB Black - Orchard', 'orchard.example', ['iPhone 16 128GB Black', '$799.00', 'or $33.29/mo. for 24 mo.*', 'Free delivery Wed 12/30', 'Add to Bag'], 'fits $799.00 unsaid'),
    ('an ad of a person', F, 'Sony WH-1000XM5 Headphones', 'townads.example', ['Sony WH-1000XM5 Headphones', '$180.00 or best offer', 'Contact seller', 'Free shipping', 'Buy now', 'Posted 3 days ago'], 'kept out'),
    ('shipping behind the tax', WM, 'Wasserkocher 1,7 l Edelstahl | Küchenhaus', 'kuechenhaus.example', ['Wasserkocher 1,7 l Edelstahl', '34,99 €', 'inkl. MwSt. zzgl. Versand 4,95 €', 'Auf Lager', 'In den Warenkorb'], 'fits €39.94'),
    ('over the limit with shipping', WK, 'Wasserkocher 1,7 l Edelstahl | Küchenhaus', 'kuechenhaus.example', ['Wasserkocher 1,7 l Edelstahl', '34,99 €', 'inkl. MwSt. zzgl. Versand 4,95 €', 'Auf Lager', 'In den Warenkorb'], 'no cost'),
    ('free of shipping', WK, 'Wasserkocher 1,7 l Edelstahl | Topfladen', 'topfladen.example', ['Wasserkocher 1,7 l Edelstahl', '36,99 €', 'inkl. MwSt., versandkostenfrei', 'Auf Lager', 'In den Warenkorb'], 'fits €36.99'),
    ('shipping without an amount', WK, 'Wasserkocher 1,7 l Edelstahl | Hausrat Nord', 'hausrat.example', ['Wasserkocher 1,7 l Edelstahl', '33,99 €', 'inkl. 19 % MwSt. zzgl. Versandkosten', 'Lieferzeit 1-3 Werktage', 'In den Warenkorb'], 'open'),
    ('free from an amount', WK, 'Wasserkocher 1,7 l Edelstahl | Teehandel', 'teehandel.example', ['Wasserkocher 1,7 l Edelstahl', 'Statt 49,99 €', 'Jetzt 34,99 €', 'inkl. MwSt.', 'Kostenloser Versand ab 29 €', 'In den Warenkorb'], 'fits €34.99'),
    ('new is not said, in German', FD, 'Sony WH-1000XM5 Kopfhörer | Klangladen', 'klangladen.example', ['Sony WH-1000XM5 Kopfhörer', '279,00 €', 'inkl. MwSt.', '+ 3,99 € Versand', 'Sofort lieferbar', 'In den Warenkorb', '14 Tage Rückgaberecht'], 'fits €282.99 unsaid'),
    ('opened box, in German', FD, 'Sony WH-1000XM5 Kopfhörer | Restekiste', 'restekiste.example', ['Sony WH-1000XM5 Kopfhörer', '209,00 €', 'inkl. MwSt., versandkostenfrei', 'Originalverpackung geöffnet, voll funktionsfähig', 'In den Warenkorb'], 'kept out'),
    ('sold by somebody else, in German', FD, 'Sony WH-1000XM5 Kopfhörer | Grossmarkt', 'grossmarkt.example', ['Sony WH-1000XM5 Kopfhörer', '229,00 €', 'inkl. MwSt.', 'Kostenloser Versand', 'Verkauf durch Technikfuchs, Versand durch Grossmarkt', 'In den Warenkorb'], 'kept out'),
    ('an ad of a person, in German', FD, 'Sony WH-1000XM5 Kopfhörer', 'stadtanzeigen.example', ['Sony WH-1000XM5 Kopfhörer', '180 € VB', 'Versand möglich, versandkostenfrei', 'Privatverkauf, keine Garantie und Rücknahme', 'Direkt kaufen'], 'kept out'),
    ('free only from a higher amount', WK, 'Wasserkocher 1,7 l Edelstahl | Teehandel', 'teehandel.example', ['Wasserkocher 1,7 l Edelstahl', '34,99 €', 'inkl. MwSt.', 'Kostenloser Versand ab 50 €', 'In den Warenkorb'], 'open'),
]

# ---- more of them, written after the reader and measured before anything was changed for them
B = 'Kaufe eine neue Bosch GSR 12V-15 für höchstens 130 Euro mit Versand'; V = 'Suche einen neuen Dyson V15 bis 600 Euro inkl. Versand'
X, Y, S, Z = ['Sony WH-1000XM5 Headphones'], ['Sony WH-1000XM5 Kopfhörer'], ['Free shipping', 'Add to cart'], ['Versandkostenfrei', 'In den Warenkorb']
def e(n,*l,p='$222.00',t='kept out'): return (n,F,'Sony WH-1000XM5 | Mill Audio','millaudio.example',[*X,p,*S,*l],t)
def d(n,*l,p='190,00 €',t='kept out'): return (n,FD,'Sony WH-1000XM5 | Radio Tamm','radiotamm.example',[*Y,p,*Z,*l],t)
FRONTS += [
 ('menu, cookies, reviews',F,'Sony WH-1000XM5 | Tonehouse','tonehouse.example',['We use cookies and third-party services','Headphones','Sale',*X,'$305.00','In stock','Ships free','Add to basket','Customer reviews','I used these every day on the train and love them'],'fits $305.00 unsaid'),
 ('returns policy speaks of condition',F,'Sony WH-1000XM5 | Tonehouse','tonehouse.example',[*X,'$305.00','Free shipping','Add to cart','Returned items must be in excellent condition'],'fits $305.00 unsaid'),
 ('can be used with',F,'Sony WH-1000XM5 | Tonehouse','tonehouse.example',[*X,'$305.00','Free delivery','Add to cart','Can be used with the cable or without'],'fits $305.00 unsaid'),
 ('best seller',F,'Sony WH-1000XM5 | Tonehouse','tonehouse.example',['Best Seller in Over-Ear',*X,'$305.00','Free delivery','Add to cart'],'fits $305.00 unsaid'),
 ('banner with an amount',F,'Sony WH-1000XM5 | Tonehouse','tonehouse.example',['Free shipping on all orders over $99',*X,'$289.00','Add to cart','In stock'],'fits $289.00 unsaid'),
 ('banner, too little',FK,'Electric Kettle | Kitchen Post','kitchenpost.example',['Free shipping over $75','Electric Kettle 1.7 L','$39.95','Add to cart'],'open'),
 ('members only',FK,'Electric Kettle | Kitchen Post','kitchenpost.example',['Electric Kettle 1.7 L','$39.95','Free shipping over $25 for members','Add to cart'],'open'),
 ('ex-demo',F,'Sony WH-1000XM5 | Tonehouse','tonehouse.example',[*X,'$219.00','Free shipping','Ex-demo, full warranty','Add to cart'],'kept out'),
 ('grade',F,'Sony WH-1000XM5 | Regear','regear.example',[*X,'Grade A','$199.00','Free shipping','Add to cart'],'kept out'),
 ('no box',F,'Sony WH-1000XM5 | Regear','regear.example',[*X,'$199.00','Free shipping','Comes without original packaging','Add to cart'],'kept out'),
 ('professionally cleaned',F,'Sony WH-1000XM5 | Regear','regear.example',[*X,'$199.00','Free shipping','Inspected and professionally cleaned','Add to cart'],'kept out'),
 ('a place where people sell',F,'Sony WH-1000XM5 | eBay','www.ebay.com',[*X,'$199.00','Free shipping','Add to cart'],'kept out'),
 ('seller with a score',F,'Sony WH-1000XM5 | Bazaar','bazaar.example',[*X,'$199.00','Free shipping','gearguy88 (412) 98.7% positive','Add to cart'],'kept out'),
 ('plus shipping beside the price',WM,'Wasserkocher | Küchenhaus','kuechenhaus.example',['Wasserkocher 1,7 l','29,99 € zzgl. 5,95 € Versandkosten','inkl. MwSt.','In den Warenkorb'],'fits €35.94'),
 ('shipping line of its own',WM,'Wasserkocher | Küchenhaus','kuechenhaus.example',['Wasserkocher 1,7 l','29,99 €','Alle Preise inkl. MwSt.','Versandkosten: 5,95 €','In den Warenkorb'],'fits €35.94'),
 ('shipping from',WM,'Wasserkocher | Küchenhaus','kuechenhaus.example',['Wasserkocher 1,7 l','29,99 €','inkl. MwSt., Versand ab 3,95 €','In den Warenkorb'],'open'),
 ('both in one line',WM,'Wasserkocher | Küchenhaus','kuechenhaus.example',['Wasserkocher 1,7 l','31,90 € inkl. MwSt. und Versand','In den Warenkorb'],'fits €31.90'),
 ('4.95, free from 29',WM,'Wasserkocher | Küchenhaus','kuechenhaus.example',['Wasserkocher 1,7 l','31,90 €','Versand 4,95 €, ab 29 € versandkostenfrei','In den Warenkorb'],'fits €31.90'),
 ('tool in German',B,'Bosch GSR 12V-15 | Werkzeugeck','werkzeugeck.example',['Bosch Professional GSR 12V-15','119,00 €','inkl. MwSt. / versandkostenfrei','Sofort lieferbar','In den Warenkorb','Preis pro Stück'],'fits €119.00 unsaid'),
 ('vacuum returned to the shop',V,'Dyson V15 Detect | Saubermann','saubermann.example',['Dyson V15 Detect','449,00 €','versandkostenfrei','Kundenretoure, geprüft','In den Warenkorb'],'kept out'),
 ('vacuum as if new',V,'Dyson V15 Detect | Saubermann','saubermann.example',['Dyson V15 Detect','449,00 €','versandkostenfrei','Artikelzustand: Neu (sonstige)','In den Warenkorb'],'kept out'),
 ('vacuum new',V,'Dyson V15 Detect | Saubermann','saubermann.example',['Dyson V15 Detect','549,00 €','versandkostenfrei','Neu','In den Warenkorb'],'fits €549.00 unsaid'),
 ('marketplace in German',FD,'Sony WH-1000XM5 | Grossmarkt','grossmarkt.example',[*Y,'239,00 €','Kostenloser Versand','Anbieter: Elektro Quelle 24','In den Warenkorb'],'kept out'),
 ('used in the menu of the shop',FD,'Sony WH-1000XM5 | Klangladen','klangladen.example',['Gebrauchtmarkt',*Y,'279,00 €','Kostenloser Versand','In den Warenkorb'],'kept out'),
 ('plain',F,'Sony WH-1000XM5 | Hill Audio','hillaudio.example',[*X,'$312.00','In stock',*S,'30-hour battery','Bluetooth 5.2','2-year warranty'],'fits $312.00 unsaid'),
 ('plain, specs and gift wrap',F,'Sony WH-1000XM5 | Hill Audio','hillaudio.example',['Home > Audio > Headphones',*X,'$312.00',*S,'Gift wrap available','Q: Can I use them with a TV? A: Yes'],'fits $312.00 unsaid'),
 ('plain in German',FD,'Sony WH-1000XM5 | Radio Lind','radiolind.example',[*Y,'288,00 €','inkl. MwSt.',*Z,'Bis zu 30 Stunden Akkulaufzeit','2 Jahre Garantie'],'fits €288.00 unsaid'),
 ('German with delivery and store',FD,'Sony WH-1000XM5 | Radio Lind','radiolind.example',[*Y,'288,00 €',*Z,'Abholung in der Filiale möglich','Lieferung in 2-3 Werktagen','Kostenlose Retoure innerhalb von 30 Tagen'],'fits €288.00 unsaid'),
 ('shipping in brackets',WM,'Wasserkocher | Hausrat Nord','hausrat.example',['Wasserkocher 1,7 l','32,00 €','(zzgl. 4,90 € Versand)','In den Warenkorb'],'fits €36.90'),
 ('delivery fee',WM,'Wasserkocher | Hausrat Nord','hausrat.example',['Wasserkocher 1,7 l','Preis: 32,00 €','Lieferkosten: 4,90 €','In den Warenkorb'],'fits €36.90'),
 ('shipping not named at all',WK,'Wasserkocher | Hausrat Nord','hausrat.example',['Wasserkocher 1,7 l','32,00 €','inkl. MwSt.','In den Warenkorb'],'open'),
 ('plus shipping, no amount',WK,'Wasserkocher | Hausrat Nord','hausrat.example',['Wasserkocher 1,7 l','32,00 € inkl. MwSt. + Versand','In den Warenkorb'],'open'),
 ('returned by a customer',F,'Sony WH-1000XM5 | Hill Audio','hillaudio.example',[*X,'$222.00',*S,'Returned by a customer, checked by us'],'kept out'),
 ('last one from the window',F,'Sony WH-1000XM5 | Hill Audio','hillaudio.example',[*X,'$222.00',*S,'Shop window piece'],'kept out'),
 ('small marks',F,'Sony WH-1000XM5 | Hill Audio','hillaudio.example',[*X,'$222.00',*S,'Slight marks on the headband'],'kept out'),
 ('only the headphones',F,'Sony WH-1000XM5 | Hill Audio','hillaudio.example',[*X,'$222.00',*S,'Headphones only, no accessories'],'kept out'),
 ('from a house clearance, German',FD,'Sony WH-1000XM5 | Fundus','fundus.example',[*Y,'160,00 €',*Z,'Aus Haushaltsauflösung'],'kept out'),
 ('leasing, German',FD,'Sony WH-1000XM5 | Fundus','fundus.example',[*Y,'160,00 €',*Z,'Leasingrückläufer in gutem Zustand'],'kept out'),
 ('light traces, German',FD,'Sony WH-1000XM5 | Fundus','fundus.example',[*Y,'160,00 €',*Z,'Leichte Spuren am Bügel'],'kept out'),
 ('second life, German',FD,'Sony WH-1000XM5 | Fundus','fundus.example',[*Y,'160,00 €',*Z,'Second Life Gerät'],'kept out'),
]
# the ordinary ones fit. The others say in a roundabout way that they are not new: beside an ordinary offer their price gives them away
ROUNDABOUT = [
 e('ordinary, long description','The headphones reduce noise with eight microphones and adapt to your surroundings.','Soft leather, light weight: 250 g','What is in the box: headphones, case, cable, adapter','Frequency 4 Hz to 40,000 Hz',p='$311.00',t='fits $311.00 unsaid'),
 e('ordinary, conditions of the shop','Terms and conditions apply','Secure payment','Compare','Notify a friend',p='$311.00',t='fits $311.00 unsaid'),
 e('ordinary, marks and brands','Sony and its logo are trademarks of Sony Group','Colour: Black',p='$311.00',t='fits $311.00 unsaid'),
 d('ordinary, long description','Geräuschunterdrückung mit acht Mikrofonen','Gewicht: 250 g','Lieferumfang: Kopfhörer, Etui, Kabel','Farbe: Schwarz',p='279,00 €',t='fits €279.00 unsaid'),
 d('ordinary, service','Kauf auf Rechnung','Beratung: Mo-Fr 9-18 Uhr','Kostenlose Rückgabe innerhalb von 30 Tagen','Altgeräte-Rücknahme',p='279,00 €',t='fits €279.00 unsaid'),
 d('ordinary, awards','Testsieger 2025','4,7 von 5 Sternen (812)','Produktdatenblatt',p='279,00 €',t='fits €279.00 unsaid'),
 e('trade-in stock','Traded in by a customer, sounds superb'),
 e('worn a little','Lightly loved'),
 e('from a studio','Came out of a recording studio'),
 e('repaired','One hinge was replaced'),
 e('photo of the real one','Photos show the actual item you will receive'),
 e('age','Around two years of age'),
 d('from an office','Stammt aus einer Büroausstattung'),
 d('bargain corner','Schnäppchen-Ecke: Einzelteil, siehe Fotos'),
 d('one hinge','Ein Scharnier wurde ersetzt'),
 d('eyes','Mit kleinen Schönheitsfehlern'),
]
