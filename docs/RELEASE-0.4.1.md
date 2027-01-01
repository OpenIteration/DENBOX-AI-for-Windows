# DENBOX AI for Windows v0.4.1: a preview, not signed

**Please update from v0.4.0.** This version corrects faults of privacy: when an ordinary message is looked up, and in temporary chats. Otherwise it is v0.4.0. Your chats, files, models and settings stay as they are.

> **What was checked:** the app has the shared files of the Mac app 0.23.1. The corrections were tested by programs, with made-up chats, a made-up search and a stand-in for the model. The rest was checked for v0.4.0, with the files of 0.23.0, on GitHub's Windows Server 2025: in the real window there, documents were made from two files and a budget was saved as an Excel file, and a 3D scene was opened, saved and opened again. No model took part in that. That machine has no graphics card: **how fast 3D is on a PC is not known.** The speed and memory figures below are from earlier builds with the files of 0.17.1.

Chat with a small AI model that runs on your own PC. Your chats stay there, and you need no account.

This is still an early preview for people who like to try things and to tell us what breaks. Before you download it:

- **It is not signed. Windows warns before running it.**
- **Smart App Control blocks it.** With Smart App Control on, it cannot run on your PC.
- **It was tested only on GitHub's Windows Server 2025, and on no real PC.**

Please do not use it for anything that matters, and keep your own copy of what you need.

**Terms:** the programs of Python, which come with DENBOX AI, have code of Microsoft inside. To install, use or pass on DENBOX AI you have to accept
[the terms for that code](https://github.com/OpenIteration/DENBOX-AI-for-Windows/blob/v0.4.1/installer/TERMS.txt), and who passes it on has to require the same.
The installer shows them first; the ZIP has them as `TERMS.txt`.

## Corrected

These problems are in v0.4.0 only. The first two matter most if Preferences, Privacy has **Always** for looking things up. With **Ask first**, the default, you saw the words before the first search of a message.

- **Files and documents in a chat.** After a further message, words from an attached file in the same chat could go into a search without the question that is asked for private things. For answers from Knowledge, and for files in chats that came from the Mac app, this could happen at once.
  Now everything of yours in the whole chat counts, however long ago, also when the message with the file was deleted, is shown in another version, or came with an imported chat. And whatever is noted about a chat, a word of a search that stands earlier in it, and neither in your message nor in what the web brought, is asked about first. Usual words, short dates, translations and other spellings are not checked in this way.
- **Access keys and passwords.** A key or a password in a message could go into a search. Now a search with a known kind of key, a long random word, or something that you clearly call a password, a PIN, a key or a recovery phrase is not made, also if only a part of it is in there.
- **“Do not go online.”** Several ways of saying this were not understood, in English and in German, and some questions that only speak of having no internet were taken for it. Now there are three outcomes:
  a command to DENBOX AI (“work offline”, “no web search please”) means that nothing is looked up, and the answer says so. What you say about yourself or a thing (“I never shop online”) is no command. Where it may be either (“find me a radio without internet”), DENBOX AI asks before it looks, also with **Always**.
  It is still a list of wordings, so other languages and unusual ones can be missed: the sure way is **Never** in Preferences, Privacy.
- **Temporary chats.** If you asked there for a task in another program, that message and what came of the task stood in the history on your disk until you left the chat. Now they stay in memory, as all other messages of a temporary chat.

If you had **Always** on and private things in such a chat, words from them may have reached Wikipedia or Crossref. What was sent cannot be called back. If an access key or a password was in such a message, make a new one where it came from.
For temporary chats there is nothing to do: the messages were removed when you left the chat, or at the next start.

**What can still be missed:** a password or a PIN that nothing clearly calls one, also in another language or an unusual wording, a short random password, usual words, short dates, a word that the model translated, spelled or wrote in another way, and an unusual order to stay offline.
In a check on the Mac with 48 new sentences, 11 such orders were still missed, for example “No surfing, please”. The file that decides this is the same here.

With **Always**, DENBOX AI now asks at other moments, and in some chats more often: when a search holds words of earlier messages, and when your message may ask for no lookup. Chats in which v0.4.0 looked something up ask more often, because it did not note whether that was private. Some ordinary long numbers, such as an ISBN, are not searched for either.

## What it can do

- **Start without knowing about AI.** Write your first message and send it. DENBOX AI takes the one of its three models that suits your PC and downloads it, 0.6 to 2.5 GB from huggingface.co, with progress and **Cancel**. When it is
  ready, it answers your message by itself. Over a connection that Windows calls metered, it asks first. After that, answers need no internet.
- **Chats** with projects, notes, saved prompts, assistants, search, new versions of an answer, temporary chats, export and import.
- **Files in a message:** PDF, Word, Excel, PowerPoint, text, and the text in pictures. Each is read by a separate, closed-off program.
- **Knowledge:** answers from your own documents, with file and page below them. It finds documents by their words, not by meaning.
- **Linked documents**: from a brief and a cost sheet DENBOX AI makes an invitation, a budget and three slides that belong together. When a number or a file changes, it shows which places change with it, before anything is replaced.
  You can keep versions and branches, and save as Word, Excel, PowerPoint or a web page. **There is no PDF on Windows.** Only one kind of gathering can be made. It works without a model, too.
- **3D workspace**: a scene with a time axis that belongs to its chat, with movements for figures and things. You can save it as a file and open it again.
- **Looking things up**: ask “How is the weather in San Mateo?” or about a page whose address you give. DENBOX AI asks first, shows what goes out and to whom, and then answers with its sources and the time. It can look again for a while
  and tell you when something changes. Without a connection it says so, and goes on when it is back. [How, and what stays yours](https://github.com/OpenIteration/DENBOX-AI-for-Windows/blob/v0.4.1/docs/CHAT_AGENT.md)
- **Forms**: it drafts the answers in your message, fills in the page after your yes, and sends once after a last look. Paying, passwords, codes, signatures and every “I agree” stay yours. **It cannot pay.** Tried with made-up pages only.
- **Better names for files**: “Give these files better names”. You name one, and it makes named copies of the others, with an index. The originals are only read.
- **A task in another program:** write “Multiply 24 by 7 in Calculator”. The panel opens in your message; the button below the message box is gone. The model shows its plan, and one yes covers the plain steps in it, once each. Sending, deleting, saving and buying ask by themselves. **Stop** or Ctrl+Alt+F10 ends it.
  DENBOX AI knows such steps by the names of the buttons, so read the plan first. Only the app's own model is used, and only after it passed a test on your PC, which the panel offers.
  **Use it with Qwen3 4B, so on a PC with about 12 GB of memory or more.** A pass is no promise: Qwen3 4B passed it 14 of 17 times, Qwen3 1.7B once in 12.
  It was not tried in the programs of Windows 11, or in large windows. [How often it went well](https://github.com/OpenIteration/DENBOX-AI-for-Windows/blob/v0.4.1/docs/COMPCONTROL.md#what-was-tried)
- **Flight mode**: one press on the plane, and DENBOX AI uses no internet. The sign beside it shows how fast DENBOX AI uses it, and which address it is at.
- **Secure Folder**, off until you switch it on: your name and address for forms, encrypted by Windows for your account.
- **Backup and restore**, removing your data, and a report about faults without chats or names in it.
- **Ollama and LM Studio** on the same PC, if you use one and connect it.
- **Where help is:** words about danger to life bring up a card that says to call for help. Not yet seen in the Windows window.

Not seen working on Windows yet: the 3D workspace on a PC with a graphics card, a model that writes words for linked documents or changes a scene, saved documents opened in Office, and a real model answering from Knowledge. Answers from Ollama and LM Studio were tried with made-up servers only.

## New in v0.4.0

- **One place to begin.** Lookups, watching, forms, better names and tasks in other programs start from an ordinary message, ask there, and end there.
- **An answer that goes round in circles ends** after a few rounds.
- **If the model says that it made or saved something, though nothing was,** a line below it says so.
- **“u check” or “look it up”** means the question before.
- **Card numbers, codes and passwords** that DENBOX AI knows as such are left out of a message before it is stored.
- **3D and the look** of the page as in the Mac app 0.23.

## What it cannot do yet

- **Legal cases.**
- **Cloud models.** Answers come from this PC only; the parts for cloud models are not in this preview yet, and the app says so.
- **Voice**, recordings and videos.
- **PDF files:** it reads them, and saves none. A page of a cited PDF is not shown as a picture either; the file opens in your own program.
- **Pictures:** neither understand nor make them. It only reads text in them.
- **Code:** no workspace, no terminal, no coding agent.
- **A general search of the web.** Without a search service of your own it knows the weather, Wikipedia, Crossref, and addresses that you or a page name. So no shops, prices, scores or news by itself.
- **Your own browser with your sign-ins.** It is left alone. Pages are opened in a window of their own, which is signed in nowhere.
- **Paying.**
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
   - Installer: `Get-FileHash "$HOME\Downloads\DENBOX-AI-0.4.1-Windows-x64-Setup.exe"`
   - ZIP: `Get-FileHash "$HOME\Downloads\DENBOX-AI-0.4.1-Windows-x64.zip"`

   Large and small letters make no difference. If the numbers differ, delete the file.
3. Open it. Windows shows **Windows protected your PC**, with "Unknown publisher" under **More info**. That is expected for a program without a signature. It does not mean that Windows found something
   harmful, and also not that Windows found it safe. Only if you trust this page and the numbers are the same: **More info**, then **Run anyway**. Otherwise **Don't run**.
4. **Smart App Control blocks it.** With Smart App Control on there is no such button, and DENBOX AI cannot run on this PC yet. Please leave Smart App Control on.
   Windows in S mode does not open it either. Please do not leave S mode only for this preview; that cannot be undone.
5. If Windows or your virus scanner names a **virus or a threat**, do not open the file, and tell us.
6. Read the terms, choose **I accept the agreement** and **Next**, press **Install**, then **Finish**. You find DENBOX AI in the Start menu. Without a yes to the terms, nothing is installed.

## Update and remove

- A new version goes over the old one. Your chats and the model stay. DENBOX AI does not look for new versions by itself.
- To remove it: Settings, Apps, Installed apps, DENBOX AI, **Uninstall**. Windows then asks whether your chats, files, models and saved keys go, too. If you just press Enter, they stay.
- The installed app and the one from the ZIP use the same chats, in `%LOCALAPPDATA%\DENBOX AI`. Deleting the unpacked folder does not delete them.

## Known faults

- The window may take long to show its page on a slow PC (see "What was checked" at the top).
- Not signed. Not tried on an ordinary PC, with a screen reader, with several screens, or beside other virus scanners than Microsoft's.
- Files that came with chats from the Mac app are listed, but cannot be opened.
- The 3D workspace needs WebGL 2 from Microsoft Edge WebView2. It opened on GitHub's Windows Server, which has no graphics card. How fast it is there or on a PC was not measured.
- Some texts still speak of things that only the Mac has.
- On a PC that reaches the internet only through the proxy of a company, nothing can be looked up.
- “Do not go online” is known by its wording, best in English and German, so an unusual one can be missed (see “Corrected”), and it holds for its own message only. **Never** in Preferences, Privacy is the sure way.
- While something is looked up, a second message has to wait. DENBOX AI says so, and keeps what you wrote.
- Ollama and LM Studio were tried with made-up servers only.
- Restore only backups that you made yourself.
- The window is drawn by Microsoft Edge WebView2, a part of Windows, which can send diagnostic data to Microsoft. DENBOX AI cannot switch that off. How much is set in Windows under Privacy & security, Diagnostics & feedback.
- Your chats are not encrypted. Whoever can use your Windows account can read them.
- What works and what does not, point by point: https://github.com/OpenIteration/DENBOX-AI-for-Windows/blob/v0.4.1/parity/parity.json

## Tell us

https://github.com/OpenIteration/DENBOX-AI-for-Windows/issues. Say which Windows you have, what you did and what happened. Everybody can read it, so leave out chats, documents, names and passwords.
**Preferences, Diagnostics, Export Diagnostic Report** saves a text without chats and names. Read it before you attach it.
A security problem: https://github.com/OpenIteration/DENBOX-AI-for-Windows/blob/v0.4.1/SECURITY.md

Free and open source, MIT licence. Parts by others: https://github.com/OpenIteration/DENBOX-AI-for-Windows/blob/v0.4.1/THIRD_PARTY_NOTICES.md
