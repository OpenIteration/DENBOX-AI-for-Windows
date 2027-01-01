"""Pages of made-up shops where somebody is signed in (shoppages.py): lists of orders and baskets in several forms, and what must not be believed."""
import datetime, pathlib, runpy
HERE = next(p for p in pathlib.Path(__file__).resolve().parents if (p / 'deal.py').exists()); S = runpy.run_path(str(HERE / 'shoppages.py')); D = S['D']; at = datetime.datetime(2026, 12, 28, 10)
Q = 'Find me the cheapest pair of black Sony WH-1000XM5 headphones, new, delivered to my saved address by Friday for under $300 including tax and shipping.'; w = D['wanted'](Q, at)

# ---- orders
A = '''Your orders
2 orders placed in the past 3 months
Order placed November 3, 2026 | Total $41.20 | Order # HB-20391
Delivered November 6
Acme kettle K2, steel
Buy it again
Order placed October 21, 2026 | Total $318.50 | Order # HB-19822
Delivered October 24
Sony WH-1000XM5 Wireless Headphones, Silver
Buy it again'''
h = S['orders'](A, at); assert h['complete'] and h['since'] == 'the past 3 months' and [(o['number'], o['items'], o['date']) for o in h['orders']] == [('HB-20391', ['Acme kettle K2, steel'], 'November 3, 2026'), ('HB-19822', ['Sony WH-1000XM5 Wireless Headphones, Silver'], 'October 21, 2026')], h
B = '''Order history
All orders
Order #55120
Placed on 12 March 2026
Lark 14 charger
Status: Shipped
Order #55011
Placed on 2 January 2026
Garden hose, 10 m
Cancelled'''
h = S['orders'](B, at); assert not h['complete'] and 'how many' in h['why'] and len(h['orders']) == 2 and h['orders'][1]['state'] == 'Cancelled', h
assert S['orders'](B + '\n2 orders', at)['complete'] and not S['orders'](B + '\n2 orders\nShow older orders', at)['complete'] and not S['orders'](B + '\n2 orders', at, ['Next page'])['complete'] and not S['orders'](B + '\nShowing 1-2 of 14 orders', at)['complete']
assert 'does not say how far back' in S['orders'](B.replace('All orders\n', '') + '\n2 orders', at)['why']
h = S['orders']('My orders\nLast 6 months\nYou have not placed any orders in this time.', at); assert h['orders'] == [] and h['complete'] and h['empty'], h
h = S['orders']('My orders\nSomething went wrong', at); assert not h['complete'] and not h['empty'], h
for t in ('Please sign in to see your orders', 'Welcome to Harbor Audio\nHeadphones from $20'): h = S['orders'](t, at); assert h['orders'] is None and h['why'], h

# what is not shown is not read
K = 'Your orders\n1 order placed in the past 3 months\nOrder placed November 3, 2026 | Order # HB-20391\nDelivered November 6\nAcme kettle K2, steel\n'; whole = lambda t, more=(): S['orders'](t, at, more)
assert whole(K)['complete'] and whole(K)['orders'][0]['items'] == ['Acme kettle K2, steel']
for l in ('and 2 more items', '+ 2 more', '+1 other item', '1 more item', 'View 3 more items in this order', 'Show all 5 items', 'See all items', 'Show other items', 'Other items in this order', '3 weitere Artikel', 'und 2 weitere Artikel', '2 items', 'Items: 4', '4 products in this order', 'Orders before October 2026', 'View orders placed before 2026', 'Older purchases', 'Archived orders', 'Page 1 of 2', 'Next', 'Some orders are not shown here', 'Only your open orders are listed', 'Filtered by: delivered'):
    for more in ((), (l,)): assert not whole(K + l, more)['complete'], l
for l in ('1 item', 'Qty: 2', '2 items\nQty: 2', 'Items: 1', 'Buy it again', 'View order details', 'Track package', 'Return or replace items', 'Write a product review', 'Get invoice', 'Total: $41.20', 'Contact us', 'Filter orders', 'Search all orders'): assert whole(K + l, (l,))['complete'], (l, whole(K + l, (l,)))
assert not S['orders']([dict(text=K, cut=True)], at)['complete']; h = whole('Your orders\nlast 30 days\npast 3 months\n2026\n1 order\nOrder placed November 3, 2026 | Order # HB-20391\nAcme kettle K2, steel'); assert not h['complete'] and 'several times' in h['why'], h
P1, P2 = 'Your orders\nShowing 1-1 of 2 orders in the past 3 months\nOrder # HB-2\nLark 14 charger\nNext', 'Your orders\nShowing 2 of 2 orders in the past 3 months\nOrder # HB-1\nGarden hose'
h = S['orders']([dict(text=P1, done=['Next']), dict(text=P2)], at); assert h['complete'] and [o['number'] for o in h['orders']] == ['HB-2', 'HB-1'], h; assert not S['orders']([dict(text=P1, more=['Next']), dict(text=P2)], at)['complete']
E_ = 'Your orders\nOrders before October 2026\n1 order\nOrder # HB-1\nGarden hose'; h = S['orders']([dict(text=K + 'Orders before October 2026', done=['Orders before October 2026']), dict(text=E_)], at); assert h['complete'] and h['since'] == 'the past 3 months and your orders before October 2026', h
assert not S['orders']([dict(text=K + 'Older orders', done=['Older orders']), dict(text=E_.replace('1 order', '2 orders'))], at)['complete']
U = 'https://shop.example/orders?page=1'; assert [n for n, _ in S['onward'](dict(url=U, links=[('Home', 'https://shop.example/'), ('2', 'https://shop.example/orders?page=2'), ('3', 'https://shop.example/orders?page=3'), ('7', 'https://shop.example/cart'), ('Archived orders', 'https://shop.example/old'), ('2 items', 'https://shop.example/x')]))] == ['2', '3', 'Archived orders']
assert {'HB-20391', 'HB-19822'} <= S['numbers'](A)

# ---- baskets
C = '''Review your order
Ships to: Home, 12 Harbor Lane, Oakland, CA 94607
Paying with Visa ending in 4242
Sony WH-1000XM5 Wireless Headphones, Black
Qty: 1
$263.00
Subtotal (1 item): $263.00
Shipping: $0.00
Estimated tax: $21.60
Order total: $284.60
Arrives Thursday, December 31
Free returns within 30 days
You can cancel until it ships
Place your order'''
b = S['basket'](C, at, w); assert b['lines'] == (('Sony WH-1000XM5 Wireless Headphones, Black', 1, 26300),) and (b['total'], b['tax'], b['delivery'], b['currency']) == (28460, 2160, 0, 'USD') and b['method'] == 'Visa •••• 4242' and b['destination'] == 'Home, your saved address' and b['by'] == '2026-12-31' and not b['open'], b
assert not any(x in str(b) for x in ('Harbor Lane', '94607', 'Oakland')) and S['right'](b, w, at) == [], S['right'](b, w, at)
def said(text): b = S['basket'](text, at, w); return b, ' | '.join(S['right'](b, w, at))
b, r = said(C.replace('$263.00', '$279.60').replace('$284.60', '$301.20')); assert 'your limit is under $300.00' in r and not b['open'], (b, r)
b, r = said(C.replace('Estimated tax: $21.60', 'Protection plan: $29.99\nEstimated tax: $21.60').replace('$284.60', '$314.59')); assert 'added something that you did not ask for: Protection plan, $29.99' in r and not b['open'], (b, r)
b, r = said(C.replace('$284.60', '$289.60')); assert any('make up the total' in o for o in b['open']), b
b, r = said(C.replace('Qty: 1', 'Qty: 2').replace('Subtotal (1 item): $263.00', 'Subtotal (2 items): $526.00').replace('$284.60', '$547.60')); assert b['lines'][0][1:] == (2, 26300) and 'There are 2 of it, and you wanted 1' in r and not b['open'], (b, r)
b, r = said(C.replace('Black', 'Silver')); assert 'It is silver, not black' in r, r
b, r = said(C.replace('WH-1000XM5', 'WH-1000XM4')); assert 'The exact thing is not in it' in r, r
b, r = said(C.replace('Arrives Thursday, December 31', 'Arrives Monday, January 4')); assert 'It arrives by Monday, January 4, and you wanted it by Friday' in r, r
b, r = said(C.replace('Qty: 1\n$263.00\n', 'Qty: 1\n$263.00\nCarrying case for WH-1000XM5\nQty: 1\n$19.00\n').replace('$284.60', '$303.60').replace('Subtotal (1 item): $263.00', 'Subtotal (2 items): $282.00')); assert 'Something else is in it: “Carrying case for WH-1000XM5”' in r, (b, r)
b, r = said(C.replace('Shipping: $0.00', 'Member discount: -$20.00\nShipping: $0.00').replace('$284.60', '$264.60')); assert b['lines'][0][2] == 24300 and b['member'].startswith('Member discount') and not b['open'] and not r, (b, r)
b, r = said(C.replace('Shipping: $0.00\n', '').replace('Paying with Visa ending in 4242\n', '').replace('Ships to: Home, 12 Harbor Lane, Oakland, CA 94607\n', '')); assert {'what delivery costs', 'how it is paid', 'where it goes'} <= set(b['open']), b
b, r = said(C.replace('Home, 12', '12')); assert b['destination'] == 'Your address at the shop' and '12' not in b['destination']
b, r = said(C.replace('Order total', 'or 4 payments of $71.15 every month\nList price $399.99\nOrder total')); assert not b['open'] and not r, (b, r)
b, r = said(C + '\nYou may also like\nSony WH-1000XM4\n$198.00'); assert not b['open'] and not r
b, r = said('''Cart
Sony WH-1000XM5, Black  $263.00
Plus membership, renews at $12.99 per month, included in your order: $12.99
Shipping $4.95
Tax $20.05
Total $300.99
Deliver to Work
PayPal payment'''); assert b['extras'] and b['extras'][0][0] in ('membership', 'subscription') and 'did not ask for' in r and b['destination'] == 'Work, your saved address' and b['method'] == 'PayPal', (b, r)
print('PASS: orders and baskets of made-up shops, read only as far as they say something')
