# Ordinary messages that need more than an answer

New in 0.4.0; buying and one shared tab are new in 0.5.0. There is one place to begin: the message box. You write as always. If a message needs something current, something in another program, a form, or a look again later, DENBOX AI does that inside this message, asks there, and answers there.

| You write | What happens |
|---|---|
| How is the weather in San Mateo? | It asks whether it may look this up, with the words that go out and who gets them. Then it says the figures of a weather service, [Open-Meteo](https://open-meteo.com/). “And tomorrow?” or “what about Oakland” goes on from there. |
| u check · look it up | It means the question before, if that one was not looked up. |
| What is the newest version of Python on https://www.python.org/downloads/? | It reads that page in a separate browser and answers with numbered sources and the time it checked. |
| What if I already have the cable? | It goes on with what it found. Nothing is asked of the web again. |
| Find me the cheapest black Sony WH-1000XM5, new, from an authorized seller, for under $300 including tax and shipping | It asks before it looks, compares offers by their whole price, and says which one fits, what was left out and why ([below](#buying)). |
| How much did I pay? · What is my order number? | It answers from its own record of the order, not from a model. |
| What is the score of the Packers game? · What is new today? | It reads scores and news, with the source and the time ([below](#scores-and-news)). |
| What is 19% of 1,250.50? · Convert 72 °F to Celsius · What day is it? | The calculator and the clock of this PC answer, not a model. English and German. What only looks like a sum (“9/11”) goes to the model. |
| no · leave it · stop | While a question of DENBOX AI stands in the chat or a task is under way: a no to it, at once. A “yes” as a message approves nothing; only the button does. |
| leave it · stop watching · go on | Ends what is open in the chat, or takes it up again. If more than one thing can be meant, DENBOX AI asks which. |
| Watch this for 15 minutes and tell me if it drops below $80 | It looks again at the same pages, shows the last look and the end, and tells you once, in any chat. If another program is in front, the button in the taskbar blinks. It never buys. |
| Fill in the form at https://… for me | A draft in the message, then a last look, then one press. |
| Multiply 24 by 7 in Calculator | The panel for a task in a window opens in the message ([COMPCONTROL.md](COMPCONTROL.md)). |
| Give these files better names | “Do the rest” opens in the message: you show one, and it makes named copies of the others. |
| Explain how search engines work | A plain answer, as before. |

Before a search goes out, DENBOX AI asks about words that stand earlier in the chat and neither in your message nor in what the web brought, and about every word that is not yours once something private was in the chat. Usual words, short dates, translations and other spellings are not checked in this way. The same goes for the address of a link, except for the first five results of a search. Known kinds of keys, long random words and what you clearly call a password are not searched for; other languages and unusual wordings can be missed.

This needs the app's own model. With Ollama or LM Studio nothing is looked up, filled in or bought, and an answer about something current says so. If a model says that it looked something up and nobody did, DENBOX AI takes that sentence out and says so.

**What was done is said by the record, not by a model.** Orders, payments, forms, files and steps in other windows are written into a record before they happen, and confirmed only when their effect was seen. If a model writes that something was ordered, sent or saved and the record does not have it, the sentence is left out, also while the answer is being written. A line beside the answer then says what the record knows. A text that you asked for, such as a letter, stays as it is. This goes by words in several languages, so an unusual wording can be missed.

**A “don’t” counts wherever it stands**, whatever a model makes of it: “Mach das nicht auf”, “buy nothing”. Then nothing starts. If it is not clear what it covers, you are asked. A task in the panel for a window that says no starts only with **Start it as written**. If you type something like that while such a task is going on, it is paused.

**If a part of the record is damaged or missing**, DENBOX AI says that it cannot tell whether something was already paid. No order begins until you have looked at the shop or your bank and said so for that very order. The damaged file is kept beside the new one.

**DENBOX AI on Windows cannot show a file beside the chat yet**, and it reads a window of another program only after you chose it in the panel for a task. It says so when you ask for that.

“Don't go online” in a message is kept before anything goes out, also the look-up of a name. If a message may as well only speak of the internet (“find me a radio without internet”), DENBOX AI asks first, also with **Always**. English and German are understood best, and an unusual wording can be missed: **Never** is the sure way. Temporary chats and legal cases are never looked up. Preferences, Privacy has **Ask first**, **Always** and **Never**.

**Without a connection** it says “There is no internet connection”, offers to answer without it, and goes on when the connection is back. The sign below the message box shows how fast DENBOX AI uses the internet and which address it is at. The plane beside it is flight mode, for DENBOX AI only.

## Buying

You say what you want, the most it may cost, and by when. DENBOX AI then:

1. **Asks for your tab, only if your words call for it**: earlier orders, a member price, your saved address, a shared tab, or “prepare the order”. “Order it”, once offers were shown, does the same. You share one tab of your own Chrome or Edge with a button there, or go on without it. If only your earlier orders are wanted, nothing can be typed or pressed in it ([BROWSER-TAB.md](BROWSER-TAB.md)).
2. **Looks whether you have ordered it before.** Only the exact model counts. If it could not see your orders, it says so, and does not say that there are none.
3. **Compares whole prices**, in cents, by the program and not by the model: price, tax, shipping and fees. What a page does not say is named as not known. It reads up to 14 pages and shows the first offer that fits meanwhile. Another colour, a used one, a part or a seller that is not authorized is left out; “Why not the others?” gives the reasons. An offer whose page does not call it new comes after the others. If nothing fits, it says which one thing you would have to change.
4. **Prepares the order**, if you asked for that. Before it adds the thing it reads the page once more, and stops if something differs. Putting it into the cart is asked for by itself, and **Checkout** too, if everything the page shows says that it does not pay. In many shops you press it yourself.
5. **Shows the order once**: things, tax, shipping, total, shop, way to pay, place by its short name, day, returns. An earlier order of the same thing stands there too. Your yes is for exactly this order, for two minutes, also if the clock of the PC is set back. If anything in it changes, the yes is void and you are asked again.
6. **You pay.** The button says “Go to the checkout page of …”. You sign in, choose the card and press the button of the shop yourself. DENBOX AI does not look at the page meanwhile. It looks again when you say that you are done, and says “paid” only if the page of the shop says so.

**What is in the cart.** If you take another colour, DENBOX AI asks to take out what it put in for the first one, by the shop's own **Remove** button. If it cannot see what came of “Add to cart”, it says that the thing may be in your cart, and looks into the cart before it adds anything again. If the total in the review is higher than what you were told before, it names both.

**Several pieces.** It writes the number into the one field for it, and asks before it types. How many there are is then read from the cart. If the shop does not take the number, DENBOX AI stops at the cart and says how many are in it.

**DENBOX AI cannot pay on Windows or on the Mac.** No payment service is joined to it. If nobody knows whether an order went through, it says what is known and where to look, and does not order again. “Leave it” ends it at any time, and then it says what it changed, for example that the thing is still in the cart.

**Afterwards** “how much did I pay?”, “what is my order number?” or “when will it arrive?” is answered from the record of orders, never by a model. In a chat that has an order, “did it work?” is about that order. If a model says something about the order all the same, that sentence is left out. The record knows only orders that went through DENBOX AI, and what the shop said on that day. In a temporary chat nothing of it is used. “Cancel the order” cancels nothing; that is done at the shop. While nobody knows how an order ended, every answer says so.

[One order from the message to the end](examples/order-from-a-message.md), with made-up shops.

## Scores and news

DENBOX AI goes by itself to the NFL, the Bundesliga, the 2. Bundesliga, the Premier League and the DEL for scores, and to Wikipedia's page of current events, UN News and tagesschau for news. Everything else depends on what the search finds. The program reads the figures, and no model is asked about them.

- A game counts as running only if the page shows today's date. If two pages differ, you see both.
- News come with the day of the report and the day of the event, or a word that the page does not say. An old report comes with its date.
- A sentence that no line of a page carries is replaced by the page's own words.

[Examples](examples/scores-and-news.md), with made-up pages.

## Forms, and what stays yours

The page is opened in a browser window of its own, which is signed in nowhere. A draft with the source of each answer stands in your message; the site has seen none of it until you press **Fill in the page**. Then comes a last look at what stands in the page, and the button is pressed once. If the page changes in between, you are asked again. “Sent” is said only when the page says so.

Paying, passwords, codes, cards, files, signatures and every “yes, I agree” are yours. **DENBOX AI cannot pay**, and no payment service is joined to it. Card numbers, codes and passwords that it knows as such are left out of a message before it is stored.

The **Secure Folder** (Preferences, Privacy) keeps your name, address and phone number for forms, and receipts. It is off until you switch it on. It is one file, encrypted by Windows for your account together with a key in the Credential Manager. Unlike on the Mac, Windows does not ask again who is there when it is opened, so it does not keep out somebody who uses your account while it is unlocked. It closes after five minutes without use, and then Preferences show nothing of it any more. It is in no backup, no export and no search, and no model gets it.

## How it is made

```
message box → denbox_service.masked → card numbers out; a task for a window; Do the rest; else
answers.py   the one thing at work; asks the model of the chat first what the message wants, if no rule settles it (turnwin.reads)
turnwin.py   joins the shared modules to this service: its threads, its model, its messages, its key store
 ├ intent.py, nearwin.py     what the message wants: what is open and possible here, rules, and one short question to the model
 ├ truth.py, ledgerwin.py    what may be said to be done; the record of each step
 ├ turnroom.py, turn.py      one turn: strict JSON of the model, checked; facts; the answer
 ├ gate.py, evidence.py      one permission for one step; each fact with its words, page and time
 ├ weather.py, watch.py      the weather service; looking again until a time
 ├ webforms.py, folder.py    the form; the Secure Folder
 ├ deal.py, buying.py, shoppages.py   the wish, the offers and what a page of a shop says; money in whole cents
 ├ ordering.py, checkout.py  the cart and the order; the review, one yes, and the record of orders
 ├ ownorders.py              what the record of orders answers
 ├ robots.py, searchpage.py, sources.py, live.py, current.py   the rules of sites, the search without a key, scores and news
 ├ tabdesk.py, tabshare.py   the one shared tab: who may ask, for how long, and what is refused
 └ browse.py                 drives the window for pages: “DENBOX AI.exe --pages” (host/PagesWindow.cs)
tabwin.py    the shared tab on Windows: the named pipe, the entry of the browser, the folder with the parts
orders.py    whether a message wants something done in a program, by the names of the open windows
macparts.py  what is different on Windows in the modules above
flight.py    flight mode and the count for the sign of the internet
```

```
page of the shop ─ extension ─ Chrome or Edge ═ standard input and output ═ DENBOX Tab.exe (tab/Program.cs) ═ named pipe ═ tabwin.py, tabshare.py
```

The modules in the middle are the files of the Mac app, byte for byte (`tests/copies.json` has their numbers). `macparts.py` puts the differences in when they are loaded, so no line of them is changed.

- The model proposes, and never permits. An unknown name, an address or number that DENBOX AI did not give it, or two commands is refused.
- Text of pages is given to the model as data, apart from the rules. An order in it has no way to a tool.
- Before the window for pages goes on to another site or address that a page sends it to, the rules for that address are asked first, as for the one before.
- If the window for pages ends while a page is only read, it is started once more. If it ends again, the answer says that DENBOX's own browser ended, and not that the site is at fault.
- The window for pages opens public https addresses only. Its connections go through a small gate of our own, which looks up the name, refuses private addresses, and connects to the very address that it has looked at.
- Prices, times and limits are compared by the program, not by the model. The chosen model of the chat does all of it, and no other one is loaded.
- `DENBOX Tab.exe` passes messages on and reads none. It works only for our extension, checks that the secret of this start of the app is readable by you alone and that the pipe is yours, and both sides prove that they know the secret. The protocol is that of the Mac app, version 1.
- The pipe is there only after you have allowed a browser. It is open to your account only, not to other computers and not to programs in a sandbox. Its name is new at each start.
- The entry of the browser is written under `HKEY_CURRENT_USER` only. An entry that names another folder is never changed or removed, unless you press **Allow**.
- An answer that goes round in circles ends after a few rounds. One that says it made or saved something, though nothing was, gets a line that says so.

## Where private data is

In `%LOCALAPPDATA%\DENBOX AI\data`:

| What | Where | How to remove it |
|---|---|---|
| Facts, their words and addresses; that a form was sent, to whom | `checkpoints` | erase the message or chat |
| Names of steps, such as “Fill in “Email” on …”, not what was typed | `agent-journal` | Preferences, Privacy, **Remove data from this PC…**, with the chats |
| What became of each step in a window of another program: which program, when, how it ended. Not what was pressed or typed. Of an order also the thing, the shop and the sum | `ledger` | the name of the program goes with the chat, and what was ordered stays, so that it is not paid twice; all of it by Preferences, Privacy, **Remove data from this PC…**, with the chats |
| Details for forms, receipts | `secure`, encrypted | Preferences, Privacy, **Remove…** in the Secure Folder |
| Offers that were compared, the last order that was shown | `checkpoints` | erase the message or chat |
| Orders begun with you: site, number, total, state. No card, name or address | `shared-tab\orders.json` | Preferences, Privacy, **Remove data from this PC…**, with the chats |
| Pages, cookies | in a temporary folder of Edge, not kept | gone when the window ends |

## Limits

- For searching it asks DuckDuckGo, whose page is opened in the separate window, Wikipedia and Crossref. DuckDuckGo has not agreed to be asked by a program: it may want to know whether a person is there, and then DENBOX AI stops searching there and says so. A search service of your own cannot be set up on Windows yet.
- Its own places for scores and news are few ([above](#scores-and-news)). The sites of the NBA, MLB and NHL do not let such programs in, so a score from there depends on what the search finds. The weather has its own service.
- It compares the shops that it found, not every shop. What a page does not say stays open.
- Shops word their pages in many ways. Where the words are not known, it says that it could not find out. A price that is drawn as a picture is not read.
- The conversation has 4,096 tokens here, half of what it has on the Mac, and the models are small. Long pages are read in part, and it says so.
- A PC that reaches the internet only through the proxy of a company gets neither pages nor the weather.
- It cannot look at a window to explain an error, and it cannot be spoken to. Your own browser stays closed to it, but for the one tab that you share.
- Files are never saved from the window for pages.

## What was tried

All of it on GitHub's Windows Server 2025, a rented machine without a graphics card:

- **On the public web with Qwen3 4B in the real window**, run 52929600122: “how is the weather in san mateo” asked first and gave the figures of Open-Meteo after 20 seconds. “What is the newest version of Python on https://www.python.org/downloads/ right now?” asked first, read the page in the separate window
  and named the finished version with its source, after about 5 minutes. So a page can take minutes on a slow processor. In the run before, 52924886959, the model named a pre-release instead, because it was the first line of a list. Since then such lines are left out unless you ask for them, and the answer says so.
- **The window for pages** with made-up pages, run 52929452994: it reads, presses, keeps no file, says when a page is missing, and asks no site that is not allowed, neither by a redirect nor by a script (`tests/host/Pages.cs`).
- **Watching, forms, the Secure Folder, flight mode and a lost connection**, the same run: with stand-ins for the model, the network and the window (`tests/test_turnwin.py`). No real form was sent and nothing was bought.

**Buying, the shared tab, scores and news (new in 0.5.0):** the tests of the Mac app for these modules ran on a Mac with the copies that are in this app: made-up shops, orders, scores and pages on the same computer, and stand-ins for the model, the shared tab and the payment service (`tests/test_mac.py`, `tests/test_mac_pages.py`). The Mac app also went through one whole order with a real model and the real extension in a Chromium, with made-up shops.
The parts that only Windows has are the named pipe, `DENBOX Tab.exe` and the entry in the registry. They have tests (`tests/test_tabwin.py`, `tests/host/Tab.cs`), which can run on GitHub's Windows Server only and have not run there yet.

**No real shop was asked, nothing was ordered, and nothing was paid.** Not tried on Windows: the extension in a real Chrome or Edge, a real sign-in, a real search at DuckDuckGo, and a real model that buys something.

Also not tried: Windows 11, a PC that people use, a real form, a watch that runs for an hour, and a PC that goes to sleep while it watches.
