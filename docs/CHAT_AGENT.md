# Ordinary messages that need more than an answer

New in 0.4.0. There is one place to begin: the message box. You write as always. If a message needs something current, something in another program, a form, or a look again later, DENBOX AI does that inside this message, asks there, and answers there.

| You write | What happens |
|---|---|
| How is the weather in San Mateo? | It asks whether it may look this up, with the words that go out and who gets them. Then it says the figures of a weather service, [Open-Meteo](https://open-meteo.com/). “And tomorrow?” or “what about Oakland” goes on from there. |
| u check · look it up | It means the question before, if that one was not looked up. |
| What is the newest version of Python on https://www.python.org/downloads/? | It reads that page in a separate browser and answers with numbered sources and the time it checked. |
| What if I already have the cable? | It goes on with what it found. Nothing is asked of the web again. |
| Watch this for 15 minutes and tell me if it drops below $80 | It looks again at the same pages, shows the last look and the end, and tells you once. It never buys. |
| Fill in the form at https://… for me | A draft in the message, then a last look, then one press. |
| Multiply 24 by 7 in Calculator | The panel for a task in a window opens in the message ([COMPCONTROL.md](COMPCONTROL.md)). |
| Give these files better names | “Do the rest” opens in the message: you show one, and it makes named copies of the others. |
| Play the level in Tidal Drift for me until the checkpoint | A card says what it wants to do, with which keys, for how long and what stays yours. After one yes DENBOX has the controls of that one window (below). |
| Explain how search engines work | A plain answer, as before. |

Before a search goes out, DENBOX AI asks about words that stand earlier in the chat and neither in your message nor in what the web brought, and about every word that is not yours once something private was in the chat. Usual words, short dates, translations and other spellings are not checked in this way. The same goes for the address of a link, except for the first five results of a search. Known kinds of keys, long random words and what you clearly call a password are not searched for; other languages and unusual wordings can be missed.

“Don't go online” in a message is kept before anything goes out, also the look-up of a name. If a message may as well only speak of the internet (“find me a radio without internet”), DENBOX AI asks first, also with **Always**. English and German are understood best, and an unusual wording can be missed: **Never** is the sure way. Temporary chats and legal cases are never looked up. Preferences, Privacy has **Ask first**, **Always** and **Never**.

**Without a connection** it says “There is no internet connection”, offers to answer without it, and goes on when the connection is back. The sign below the message box shows how fast DENBOX AI uses the internet and which address it is at. The plane beside it is flight mode, for DENBOX AI only.

## Forms, and what stays yours

The page is opened in a browser window of its own, which is signed in nowhere. A draft with the source of each answer stands in your message; the site has seen none of it until you press **Fill in the page**. Then comes a last look at what stands in the page, and the button is pressed once. If the page changes in between, you are asked again. “Sent” is said only when the page says so.

Paying, passwords, codes, cards, files, signatures and every “yes, I agree” are yours. **DENBOX AI cannot pay**, and no payment service is joined to it. Card numbers, codes and passwords that it knows as such are left out of a message before it is stored.

The **Secure Folder** (Preferences, Privacy) keeps your name, address and phone number for forms, and receipts. It is off until you switch it on. It is one file, encrypted by Windows for your account together with a key in the Credential Manager. Unlike on the Mac, Windows does not ask again who is there when it is opened, so it does not keep out somebody who uses your account while it is unlocked. It is in no backup, no export and no search, and no model gets it.

## Games

**This copy has no part that plays yet.** The message, the card, the way to the window and the way back are there, and were tried with a made-up player. Until that part comes, such a message is answered with this sentence.

- **Only games.** It takes a game that it finds in the lists of Steam or the Epic launcher, or that lies in their folders. Another window that you name needs a tick that it is the game that you mean. Browsers, terminals, shops,
  windows of Windows itself and programs that run as administrator are refused. Games with a guard against cheating, ranked and online games are refused, too.
- **One yes** counts for this game, these keys and this time. The same card says what is never done: buying, chat, accounts, terms, overwriting a save, a decision of the story that cannot be taken back.
- **The controls come back at once** when you press any key, move the mouse, press Ctrl+Alt+F10, press **Take over** or **Stop**, write “I’ve got this part” or “stop”, or when another window comes to the front. After that it needs a new yes.
- **Its keys go to the window of the game alone**, so no other window gets one, whatever comes to the front. The price is that some games do not listen to such keys, and that it cannot use the mouse in a game. The card says so ([GAME_INPUT.md](GAME_INPUT.md)).
- Pictures and words of the game stay on this PC, so it needs a model that runs in DENBOX AI itself. A model of another program or of a service on the internet is refused for this. It is off in temporary chats, and when tasks in windows are switched off.

## How it is made

```
message box → denbox_service.masked → card numbers out; a task for a window; Do the rest; else
answers.py   the one thing at work; asks the model of the chat first what the message needs (turnwin.needs)
turnwin.py   joins the shared modules to this service: its threads, its model, its messages, its key store
 ├ turnroom.py, turn.py      one turn: strict JSON of the model, checked; facts; the answer
 ├ gate.py, evidence.py      one permission for one step; each fact with its words, page and time
 ├ weather.py, watch.py      the weather service; looking again until a time
 ├ webforms.py, folder.py    the form; the Secure Folder
 ├ gamewish.py, gameroom.py  whether a message wants something of a game; its card, its line and its end
 │   gamewin.py, gamewire.py    the way to the window, and which games are here (docs/GAME_INPUT.md)
 └ browse.py                 drives the window for pages: “DENBOX AI.exe --pages” (host/PagesWindow.cs)
orders.py    whether a message wants something done in a program, by the names of the open windows
macparts.py  what is different on Windows in the modules above
flight.py    flight mode and the count for the sign of the internet
```

The modules in the middle are the files of the Mac app, byte for byte (`tests/copies.json` has their numbers). `macparts.py` puts the differences in when they are loaded, so no line of them is changed.

- The model proposes, and never permits. An unknown name, an address or number that DENBOX AI did not give it, or two commands is refused.
- Text of pages is given to the model as data, apart from the rules. An order in it has no way to a tool.
- The window for pages opens public https addresses only. Its connections go through a small gate of our own, which looks up the name, refuses private addresses, and connects to the very address that it has looked at.
- Prices, times and limits are compared by the program, not by the model. The chosen model of the chat does all of it, and no other one is loaded.
- An answer that goes round in circles ends after a few rounds. One that says it made or saved something, though nothing was, gets a line that says so.

## Where private data is

In `%LOCALAPPDATA%\DENBOX AI\data`:

| What | Where | How to remove it |
|---|---|---|
| Facts, their words and addresses; that a form was sent, to whom | `checkpoints` | erase the message or chat |
| Names of steps, such as “Fill in “Email” on …”, not what was typed | `agent-journal` | Preferences, Privacy, **Remove data from this PC…**, with the chats |
| Details for forms, receipts | `secure`, encrypted | Preferences, Privacy, **Remove…** in the Secure Folder |
| Pages, cookies | in a temporary folder of Edge, not kept | gone when the window ends |

## Limits

- Without a search service of your own, only Wikipedia, Crossref and addresses that you or a page name can be used. They do not know shops, opening hours, prices and news. The weather has its own service.
- The conversation has 4,096 tokens here, half of what it has on the Mac, and the models are small. Long pages are read in part, and it says so.
- A PC that reaches the internet only through the proxy of a company gets neither pages nor the weather.
- It cannot look at a window to explain an error, and it cannot be spoken to. Your own browser with your sign-ins stays closed to it.
- Files are never saved from the window for pages.
- In a game it cannot be spoken to. Games from other shops than Steam and Epic are not found by themselves; name their window.

## What was tried

All of it on GitHub's Windows Server 2025, a rented machine without a graphics card:

- **On the public web with Qwen3 4B in the real window**, run 52929600122: “how is the weather in san mateo” asked first and gave the figures of Open-Meteo after 20 seconds. “What is the newest version of Python on https://www.python.org/downloads/ right now?” asked first, read the page in the separate window
  and named the finished version with its source, after about 5 minutes. So a page can take minutes on a slow processor. In the run before, 52924886959, the model named a pre-release instead, because it was the first line of a list. Since then such lines are left out unless you ask for them, and the answer says so.
- **The window for pages** with made-up pages, run 52929452994: it reads, presses, keeps no file, says when a page is missing, and asks no site that is not allowed, neither by a redirect nor by a script (`tests/host/Pages.cs`).
- **Watching, forms, the Secure Folder, flight mode and a lost connection**, the same run: with stand-ins for the model, the network and the window (`tests/test_turnwin.py`). No real form was sent and nothing was bought.

Not tried: Windows 11, a PC that people use, a real form, a watch that runs for an hour, and a PC that goes to sleep while it watches.
