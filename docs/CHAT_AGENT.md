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
| Watch this for 15 minutes and tell me if it drops below $80 | It looks again at the same pages, shows the last look and the end, and tells you once, in any chat. If another program is in front, the button in the taskbar blinks. It never buys. |
| Fill in the form at https://… for me | A draft in the message, then a last look, then one press. |
| Multiply 24 by 7 in Calculator | The panel for a task in a window opens in the message ([COMPCONTROL.md](COMPCONTROL.md)). |
| Give these files better names | “Do the rest” opens in the message: you show one, and it makes named copies of the others. |
| Explain how search engines work | A plain answer, as before. |

“Don't go online” in a message is kept before anything goes out, also the look-up of a name. Temporary chats and legal cases are never looked up. Preferences, Privacy has **Ask first**, **Always** and **Never**.

**Without a connection** it says “There is no internet connection”, offers to answer without it, and goes on when the connection is back. The sign below the message box shows how fast DENBOX AI uses the internet and which address it is at. The plane beside it is flight mode, for DENBOX AI only.

## Buying

You say what you want, the most it may cost, and by when. DENBOX AI then:

1. **Asks for your tab, only if your words call for it**: earlier orders, a member price, your saved address, a shared tab, or “prepare the order”. “Order it”, once offers were shown, does the same. You share one tab of your own Chrome or Edge with a button there, or go on without it. If only your earlier orders are wanted, nothing can be typed or pressed in it ([BROWSER-TAB.md](BROWSER-TAB.md)).
2. **Looks whether you have ordered it before.** Only the exact model counts. If it could not see your orders, it says so, and does not say that there are none.
3. **Compares whole prices**, in cents, by the program and not by the model: price, tax, shipping and fees. What a page does not say is named as not known. It reads up to 14 pages and shows the first offer that fits meanwhile. Another colour, a used one, a part or a seller that is not authorized is left out; “Why not the others?” gives the reasons. An offer whose page does not call it new comes after the others. If nothing fits, it says which one thing you would have to change.
4. **Prepares the order**, if you asked for that. Before it adds the thing it reads the page once more, and stops if something differs. Putting it into the cart is asked for by itself, and **Checkout** too, if everything the page shows says that it does not pay. In many shops you press it yourself.
5. **Shows the order once**: things, tax, shipping, total, shop, way to pay, place by its short name, day, returns. An earlier order of the same thing stands there too. Your yes is for exactly this order, for two minutes, also if the clock of the PC is set back. If anything in it changes, the yes is void and you are asked again.
6. **You pay.** The button says “Go to the checkout page of …”. You sign in, choose the card and press the button of the shop yourself. DENBOX AI does not look at the page meanwhile. It looks again when you say that you are done, and says “paid” only if the page of the shop says so.

**DENBOX AI cannot pay on Windows or on the Mac.** No payment service is joined to it. If nobody knows whether an order went through, it says what is known and where to look, and does not order again. “Leave it” ends it at any time, and then it says what it changed, for example that the thing is still in the cart.

**Afterwards** “how much did I pay?”, “what is my order number?” or “when will it arrive?” is answered from the record of orders, never by a model. The record knows only orders that went through DENBOX AI, and what the shop said on that day. While nobody knows how an order ended, every answer says so.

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

The **Secure Folder** (Preferences, Privacy) keeps your name, address and phone number for forms, and receipts. It is off until you switch it on. It is one file, encrypted by Windows for your account together with a key in the Credential Manager. Unlike on the Mac, Windows does not ask again who is there when it is opened, so it does not keep out somebody who uses your account while it is unlocked. It is in no backup, no export and no search, and no model gets it.

## How it is made

```
message box → denbox_service.masked → card numbers out; a task for a window; Do the rest; else
answers.py   the one thing at work; asks the model of the chat first what the message needs (turnwin.needs)
turnwin.py   joins the shared modules to this service: its threads, its model, its messages, its key store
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
