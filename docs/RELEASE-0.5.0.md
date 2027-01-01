# DENBOX AI for Windows v0.5.0: a fifth preview, not signed

> **What was checked:** the app has the shared files of the Mac app 0.24.0. Its checks on GitHub's Windows Server 2025 have not run yet; the number of the run comes here before anything is given out. **What is new here, buying and the shared tab, was tried with made-up shops, orders and pages only.** No real shop was asked, nothing was ordered or paid, and the extension was not tried in a real Chrome or Edge on Windows. That machine has no graphics card: **how fast 3D is on a PC is not known.** The speed and memory figures below are from earlier builds with the files of 0.17.1.

Chat with a small AI model that runs on your own PC. Your chats stay there, and you need no account.

This is still an early preview for people who like to try things and to tell us what breaks. Before you download it:

- **It is not signed. Windows warns before running it.**
- **Smart App Control blocks it.** With Smart App Control on, it cannot run on your PC.
- **It was tested only on GitHub's Windows Server 2025, and on no real PC.**

Please do not use it for anything that matters, and keep your own copy of what you need.

**Terms:** the programs of Python, which come with DENBOX AI, have code of Microsoft inside. To install, use or pass on DENBOX AI you have to accept
[the terms for that code](https://github.com/OpenIteration/DENBOX-AI-for-Windows/blob/v0.5.0/installer/TERMS.txt), and who passes it on has to require the same.
The installer shows them first; the ZIP has them as `TERMS.txt`.

## What it can do

- **Start without knowing about AI.** Write your first message and send it. DENBOX AI takes the one of its three models that suits your PC and downloads it, 0.6 to 2.5 GB from huggingface.co, with progress and **Cancel**. When it is
  ready, it answers your message by itself. Over a connection that Windows calls metered, it asks first. After that, answers need no internet.
- **Chats** with projects, notes, saved prompts, assistants, search, new versions of an answer, temporary chats, export and import.
- **Files in a message:** PDF, Word, Excel, PowerPoint, text, and the text in pictures. Each is read by a separate, closed-off program.
- **Knowledge:** answers from your own documents, with file and page below them. It finds documents by their words, not by meaning.
- **Linked documents**: from a brief and a cost sheet DENBOX AI makes an invitation, a budget and three slides that belong together. When a number or a file changes, it shows which places change with it, before anything is replaced.
  You can keep versions and branches, and save as Word, Excel, PowerPoint or a web page. **There is no PDF on Windows.** Only one kind of gathering can be made. It works without a model, too.
- **3D workspace**: a scene with a time axis that belongs to its chat, with movements for figures and things. You can save it as a file and open it again.
- **Buying** (new): “Find me the cheapest black Sony WH-1000XM5, new, from an authorized seller, for under $300 including tax and shipping.” DENBOX AI asks before it looks, shows the first offer that fits, and compares whole prices. “Why not the others?” gives the reasons. Add “and prepare the order”, or say “order it” to an offer: then it shows the order to you once, with the total, the day and the returns. Later “how much did I pay?” is answered from its own record.
  **It does not pay.** You press the button of the shop yourself, and in many shops **Checkout** too. [How, and what stays yours](https://github.com/OpenIteration/DENBOX-AI-for-Windows/blob/v0.5.0/docs/CHAT_AGENT.md#buying). [One order from the message to the end](https://github.com/OpenIteration/DENBOX-AI-for-Windows/blob/v0.5.0/docs/examples/order-from-a-message.md), with made-up shops
- **One tab of your own Chrome or Edge** (new), only if you share it: so that DENBOX AI can see your orders, your member price and your cart. If you want only your orders looked at, nothing can be pressed there. It is off until you allow a browser and load an extension by hand. It ends after 30 minutes at most. It never sees other tabs, passwords, cookies or cards.
  [How to set it up](https://github.com/OpenIteration/DENBOX-AI-for-Windows/blob/v0.5.0/docs/BROWSER-TAB.md)
- **Scores and news** (new), with the source and the time, and for news the day of the report and of the event. If two pages differ, you see both. A sentence that no page carries is left out. There is no place of its own for the NBA. [Examples](https://github.com/OpenIteration/DENBOX-AI-for-Windows/blob/v0.5.0/docs/examples/scores-and-news.md), with made-up pages
- **Looking things up**: ask “How is the weather in San Mateo?” or about a page whose address you give. DENBOX AI asks first, shows what goes out and to whom, and then answers with its sources and the time. It can look again for a while
  and tell you when something changes. Without a connection it says so, and goes on when it is back. [How, and what stays yours](https://github.com/OpenIteration/DENBOX-AI-for-Windows/blob/v0.5.0/docs/CHAT_AGENT.md)
- **Forms**: it drafts the answers in your message, fills in the page after your yes, and sends once after a last look. Paying, passwords, codes, signatures and every “I agree” stay yours. **It cannot pay.** Tried with made-up pages only.
- **Better names for files**: “Give these files better names”. You name one, and it makes named copies of the others, with an index. The originals are only read.
- **A task in another program:** write “Multiply 24 by 7 in Calculator”. The panel opens in your message; the button below the message box is gone. The model shows its plan, and one yes covers the plain steps in it, once each. Sending, deleting, saving and buying ask by themselves. **Stop** or Ctrl+Alt+F10 ends it.
  DENBOX AI knows such steps by the names of the buttons, so read the plan first. Only the app's own model is used, and only after it passed a test on your PC, which the panel offers.
  **Use it with Qwen3 4B, so on a PC with about 12 GB of memory or more.** A pass is no promise: Qwen3 4B passed it 14 of 17 times, Qwen3 1.7B once in 12.
  It was not tried in the programs of Windows 11, or in large windows. [How often it went well](https://github.com/OpenIteration/DENBOX-AI-for-Windows/blob/v0.5.0/docs/COMPCONTROL.md#what-was-tried)
- **Flight mode**: one press on the plane, and DENBOX AI uses no internet. The sign beside it shows how fast DENBOX AI uses it, and which address it is at.
- **Secure Folder**, off until you switch it on: your name and address for forms, encrypted by Windows for your account.
- **Backup and restore**, removing your data, and a report about faults without chats or names in it.
- **Ollama and LM Studio** on the same PC, if you use one and connect it.
- **Where help is:** words about danger to life bring up a card that says to call for help. Not yet seen in the Windows window.

Not seen working on Windows yet: buying with a real model, a real shop or a real shared tab, a real search at DuckDuckGo, the 3D workspace on a PC with a graphics card, a model that writes words for linked documents or changes a scene, saved documents opened in Office, and a real model answering from Knowledge. Answers from Ollama and LM Studio were tried with made-up servers only.

## New since v0.4.0

- **Buying from an ordinary message**, **one shared tab** of Chrome or Edge, and **scores and news**. They are marked above.
- **Search without a key.** DENBOX AI looks for pages by itself, through DuckDuckGo, Wikipedia and Crossref. DuckDuckGo has not agreed to be asked by a program. It may refuse, and then DENBOX AI says so.
- **It keeps to the rules of sites for programs** (robots.txt), and reads fewer sites because of that.
- **Only the record says what was done.** Orders, forms and steps in other windows are written down before they happen. If a model claims that something was ordered, sent or saved and the record does not have it, the sentence is left out. It goes by words, so an unusual wording can be missed.
- **“Don’t” starts nothing,** in nine languages and wherever it stands in the sentence. If it is not clear what it covers, DENBOX AI asks.
- **It does not order the same thing twice by itself.** If nobody can tell whether an order went through, it says so, and you look at the shop first.
- **Fewer questions.** The pages that a search found are asked about in one question.
- **Sums, conversions, the day and the time** are worked out by the program, not guessed by a model. English and German.
- **An answer cannot say that it looked something up when nobody did.** DENBOX AI takes such a sentence out and says so. It goes by words, in English and German.
- **“Do the rest”:** a file that cannot be read is named with its reason, and the others go on. A date like 04/02/2026 is read as your example shows, or asked about. A copy that you deleted can be made again. After an ordinary answer “do the rest” means that answer, unless you name files.
- **The Secure Folder** closes in Preferences too, when its five minutes are over.
- **All corrections of v0.4.1** are in it.
- **An entry in Windows for each browser that you allow**, for your account only. Taking it back, removing your chats and uninstalling take it away.

## What it cannot do yet

- **Legal cases.**
- **Cloud models.** Answers come from this PC only; the parts for cloud models are not in this preview yet, and the app says so.
- **Voice**, recordings and videos.
- **PDF files:** it reads them, and saves none. A page of a cited PDF is not shown as a picture either; the file opens in your own program.
- **Pictures:** neither understand nor make them. It only reads text in them.
- **Code:** no workspace, no terminal, no coding agent.
- **A search service of your own.** It cannot be set up here yet.
- **Your own browser with your sign-ins**, but for the one tab that you share. All other pages are opened in a window of their own, which is signed in nowhere.
- **Paying.** No payment service is joined to it. You pay on the page of the shop.
- **Browsers other than Chrome and Edge** for the shared tab.
- **Plugins** and other connections, scheduled tasks.
- **Long tasks that DENBOX does alone**, which are in the Mac app.
- **A task in another program without a yes, or by voice.** It works in one window only, and not in browsers, terminals, or programs for passwords and money.

Buttons for these are not shown. Some pages of Preferences and some articles in Help come from the Mac app and say in their first line what is not on Windows yet.
In the app, Help has the whole list: **What Windows cannot do yet**.

## The models are small

| Model | Download | Chosen, for example, for a PC with |
|---|---|---|
| Qwen3 0.6B | 0.6 GB | 4 GB of memory |
| Qwen3 1.7B | 1.8 GB | 8 GB |
| Qwen3 4B | 2.5 GB | 12 GB or more |

The processor and the free memory and storage count, too. The app says which one it takes and why, before anything is downloaded, and **More choices** has the others. This is a careful rule, not a measurement of
people's PCs: yours may be faster or slower than expected. **All three can be wrong and sound sure of themselves**, the smallest one often. Check everything that matters. By themselves they know nothing newer than themselves.
In this version, no other model can be used inside DENBOX AI. They run on the processor only; a graphics card is not used.

**How long an answer takes** depends on your processor. These numbers are from one server of GitHub with Windows Server 2025 and a fast server processor (AMD EPYC 9V45), of which the app used two threads. They are no promise for your PC.

| On that machine | Qwen3 1.7B | Qwen3 4B |
|---|---|---|
| First word after a short question | less than 1 second | less than 1 second |
| First word after a message of about 500 words | 9 seconds | 9 seconds |
| First word after one of about 1,200 words | 25 seconds | 27 seconds |
| The next short question in the same chat, after a short answer | about 1 second | 1 to 2 seconds |
| Then, words in a second | 12 to 15 | 8 to 12 |

An earlier build of the model engine, on a slower server of GitHub, needed four to six times as long for the first word after a long message. Your PC may be anywhere in between, or slower.

After a long answer, the next question may take longer, because the model reads its own answer again. While it reads, the window says how far it is, and Stop works.

## What your PC needs

| | |
|---|---|
| Windows | Windows 11, 64 bit. Not Windows 11 in S mode, which opens only apps from the Microsoft Store. Windows 10 from version 2004 may work, but we do not support it, and Microsoft ended its support in October 2025. Tested on neither, only on GitHub's Windows Server 2025 |
| Processor | Intel or AMD, 64 bit. Not made for ARM (Snapdragon) |
| Memory | In our test the two larger models took about 2.3 and 3.1 GB. In a test of an earlier build the smallest took about 1.2 GB and the window about 0.5 GB. So 8 GB should be enough for the first two. A model is taken only if it needs no more than a third of the memory and no more than is free. We have not tried a PC with 8 GB |
| Disk | 3 to 6 GB free: about 0.1 GB for the app, 0.6 to 2.5 GB for the model, and 2 GB that stay free. A download starts by itself only if 6 GB stay free after it; the button does it with less |
| Also | Microsoft Edge WebView2, which most PCs have. If not, DENBOX AI says so and names Microsoft's page |
| Also | The Microsoft Visual C++ Redistributable (X64), which many PCs have. **DENBOX AI does not come with it.** If it is missing or too old, DENBOX AI says so and names [Microsoft's page](https://learn.microsoft.com/cpp/windows/latest-supported-vc-redist) |

DENBOX AI itself needs no administrator. Installing Microsoft's Redistributable, if your PC does not have it, may ask for one.

## Install

**This version is not signed: Windows cannot check who made it, and warns before running it.** Do not switch any protection of Windows off for it.

1. Take the files only from this page. `Setup.exe` installs the app for you. The ZIP does the same without installing: unpack all of it, then open `DENBOX AI.exe`. The folder has to be on the PC's own disk, not on a USB stick or memory card.
2. Compare the file with `SHA256SUMS.txt` from this page. Open the app **Terminal** and enter the line for your file, if it is in your Downloads folder:
   - Installer: `Get-FileHash "$HOME\Downloads\DENBOX-AI-0.5.0-Windows-x64-Setup.exe"`
   - ZIP: `Get-FileHash "$HOME\Downloads\DENBOX-AI-0.5.0-Windows-x64.zip"`

   Large and small letters make no difference. If the numbers differ, delete the file.
3. Open it. Windows shows **Windows protected your PC**, with "Unknown publisher" under **More info**. That is expected for a program without a signature. It does not mean that Windows found something
   harmful, and also not that Windows found it safe. Only if you trust this page and the numbers are the same: **More info**, then **Run anyway**. Otherwise **Don't run**.
4. **Smart App Control blocks it.** With Smart App Control on there is no such button, and DENBOX AI cannot run on this PC yet. Please leave Smart App Control on.
   Windows in S mode does not open it either. Please do not leave S mode only for this preview; that cannot be undone.
5. If Windows or your virus scanner names a **virus or a threat**, do not open the file, and tell us.
6. Read the terms, choose **I accept the agreement** and **Next**, press **Install**, then **Finish**. You find DENBOX AI in the Start menu. Without a yes to the terms, nothing is installed.

## Update and remove

- A new version goes over the old one. Your chats and the model stay. DENBOX AI does not look for new versions by itself.
- If you allowed Chrome or Edge to share a tab: remove the extension in the browser yourself. The app from the ZIP has no uninstaller, so press **Take back** in Preferences, Privacy before you delete its folder.
- To remove it: Settings, Apps, Installed apps, DENBOX AI, **Uninstall**. Windows then asks whether your chats, files, models and saved keys go, too. If you just press Enter, they stay.
- The installed app and the one from the ZIP use the same chats, in `%LOCALAPPDATA%\DENBOX AI`. Deleting the unpacked folder does not delete them.

## Known faults

- The window may take long to show its page on a slow PC (see "What was checked" at the top).
- Not signed. Not tried on an ordinary PC, with a screen reader, with several screens, or beside other virus scanners than Microsoft's.
- Files that came with chats from the Mac app are listed, but cannot be opened.
- The 3D workspace needs WebGL 2 from Microsoft Edge WebView2. It opened on GitHub's Windows Server, which has no graphics card. How fast it is there or on a PC was not measured.
- Some texts still speak of things that only the Mac has.
- On a PC that reaches the internet only through the proxy of a company, nothing can be looked up.
- DuckDuckGo may refuse to be asked by a program. Then only Wikipedia, Crossref and addresses that you name are left.
- It compares the shops that it found, not every shop. Some good offers stay “not certain”, because their page does not say enough. Prices can be wrong or change; look at the page of the shop before you pay.
- If the sign-in or the paying of a shop is on another address, sharing the tab ends there. Come back to the shop, say that you are done, and share the tab once more. Otherwise DENBOX AI cannot see whether the order went through, and says so.
- Buying works best in English. A wish in German gets a German answer, but some questions are in English.
- The extension for the shared tab is in no store. Chrome and Edge may remind you that an extension in developer mode is on, and after an update it may have to be loaded again.
- On a USB stick or another disk without rights no tab can be shared.
- While something is looked up, a second message has to wait. DENBOX AI says so, and keeps what you wrote.
- Ollama and LM Studio were tried with made-up servers only.
- Restore only backups that you made yourself.
- The window is drawn by Microsoft Edge WebView2, a part of Windows, which can send diagnostic data to Microsoft. DENBOX AI cannot switch that off. How much is set in Windows under Privacy & security, Diagnostics & feedback.
- Your chats are not encrypted. Whoever can use your Windows account can read them.
- More of what we know: https://github.com/OpenIteration/DENBOX-AI-for-Windows/blob/v0.5.0/docs/KNOWN_ISSUES.md
- What works and what does not, point by point: https://github.com/OpenIteration/DENBOX-AI-for-Windows/blob/v0.5.0/parity/parity.json

## Tell us

https://github.com/OpenIteration/DENBOX-AI-for-Windows/issues. Say which Windows you have, what you did and what happened. Everybody can read it, so leave out chats, documents, names and passwords.
**Preferences, Diagnostics, Export Diagnostic Report** saves a text without chats and names. Read it before you attach it.
A security problem: https://github.com/OpenIteration/DENBOX-AI-for-Windows/blob/v0.5.0/SECURITY.md

Free and open source, MIT licence. Parts by others: https://github.com/OpenIteration/DENBOX-AI-for-Windows/blob/v0.5.0/THIRD_PARTY_NOTICES.md
