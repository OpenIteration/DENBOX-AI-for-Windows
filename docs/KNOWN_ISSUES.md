# Known issues

For 0.5.0. This is a preview, not signed, and tried on no real PC. What was tried, and where, is in [CHAT_AGENT.md](CHAT_AGENT.md#what-was-tried) and [parity.json](../parity/parity.json).

## Buying and orders

- Tried by programs, with made-up shops only. No real shop was used, no real order was placed, and nothing was paid. Look at your orders in the shop afterwards.
- **DENBOX AI cannot pay.** You do that on the page of the shop.
- It compares the pages that it could read, not every shop. An offer whose page leaves the exact model, the seller or the day open stays “not certain”, and some good ones are among them.
- An offer that its page does not call new comes after the others and says so. If it also costs much less, it is “not certain”.
- If a page does not say what shipping costs, the price is told as “without delivery”. A price that is drawn as a picture is not read.
- Your orders and your member price are looked at only if the message with the wish says so, or once you say “order it”. A small model can miss such a sentence.
- A shop that takes the order at once when **Checkout** is pressed, and says nothing about it in its cart, cannot be told from others.
- It works best in English. A wish in German gets a German answer, but some questions are in English.
- The record of orders knows only orders that went through DENBOX AI, and what the shop said on that day. It is in no backup, and a restore leaves the one on this PC as it is.
- After a move to another PC with a backup, the history knows that there were orders, and the record of them is not there. Then DENBOX AI asks for each new order whether you have looked at the shop. The same happens if a part of the record is damaged or missing.
- If somebody puts back an older copy of all files of DENBOX AI at once, nothing on that disk shows that a newer order is missing. Look at your orders in the shop first.
- At a shop that cannot be asked, an order whose answer was lost stays “unknown”. If you order again after you have looked, you can be paying twice, and the question says so.

## The shared tab

- Only Google Chrome and Microsoft Edge. The extension is in no store, and you load it from a folder.
- The extension was tried in no real browser on Windows. Its program, the pipe and the entry in the registry have tests of their own.
- Only buttons with names that are known to be harmless are pressed. Many ordinary ones, such as “Save for later”, are yours, and **Checkout** is yours in many carts.
- A page with a field for a password, a card or a code is not read at all.
- If a shop signs you in or lets you pay at another address, sharing ends there. Come back to the shop, say that you are done, and share the tab once more. Otherwise DENBOX AI cannot see whether the order went through.
- “The extension has not called yet” in Preferences can stand there although all is in place. It connects only while its small window is open or a tab is shared.
- On a USB stick or another disk without rights no tab can be shared.

## Scores, news and looking things up

- Only the NFL, three football leagues (Bundesliga, 2. Bundesliga, Premier League) and the ice hockey league DEL have a place for scores that DENBOX AI goes to by itself. The NBA, NHL, MLB and others depend on the search.
- A running game was never read from a real page. A game counts as running only if its page shows today's date; otherwise the score stays open. A page can be some minutes behind.
- DuckDuckGo has not agreed to be asked by a program and may stop it at any time. Then only Wikipedia, Crossref, the few places for scores and news, and addresses that you give are left. It was not asked from Windows. A search service of your own cannot be set up yet.
- A PC that reaches the internet only through the proxy of a company gets no pages.
- “Don't go online” is recognized by its wording, best in English and German, and an unusual one can be missed. **Never** in Preferences, Privacy is the sure way. Where a message may only speak of the internet, DENBOX AI asks, and rather too often.
- Known kinds of keys, long random words and what you clearly call a password or a PIN are not searched for. A password that nothing calls one, a short random one, and a word that the model translated or spelled in another way can still be missed. Some ordinary long numbers, such as an ISBN, are refused too.
- A small model can misunderstand a message or a page. A page can take minutes on a slow processor. If your message has the address of a page, that page is opened first.
- Before many messages the model is first asked one short question: what the message wants. Without a graphics card that can take some seconds more. A model file below 1 GB, such as Qwen3 0.6B, is asked only if a word of the message or something open gives a reason; so an unusual wording can stay a plain question there. If DENBOX AI cannot tell what you mean, it asks.
- Sentences of a model that say that something was ordered, sent, saved or opened are left out unless the record of what was done has it. That goes by words in several languages, so an unusual wording can be missed, and now and then a harmless sentence goes, too. The line beside the answer comes from the record.
- A “don’t” is found by rules for English, German, Spanish, Portuguese, Italian, French, Dutch, Hindi and Nepali. Some wordings are missed, and in other languages it depends on the model. Nothing is paid, sent or pressed without your press of a button either way.

## The rest

- Not signed: Windows warns, and Smart App Control blocks it. DENBOX AI does not look for new versions by itself.
- Not tried on Windows 11, on a PC that people use, with a screen reader, with several screens, or beside other virus scanners than Microsoft's.
- Tasks in another program work in one window only. How often they went well is in [COMPCONTROL.md](COMPCONTROL.md#what-was-tried).
- The 3D workspace needs WebGL 2 from Microsoft Edge WebView2. How fast it is on a PC was not measured.
- Files that came with chats from the Mac app are listed, but cannot be opened. Some texts still speak of things that only the Mac has.
- Your chats are not encrypted. Whoever can use your Windows account can read them.
- What Windows cannot do yet is in the [README](../README.md#what-does-not-work-on-windows-yet), and in Help in the app.
