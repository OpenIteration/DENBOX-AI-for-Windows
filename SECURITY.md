# Security

## Reporting a problem

Please report security problems privately. When **Report a vulnerability** appears on this repository's Security tab, use it. Until then, open an issue titled
"Security contact" that contains no details, and you will be given a private way to send them. Please do not describe a security problem in a public issue.
Say which version or commit you used, what you did, and what happened. Leave out real chats, documents, passwords and keys.

## Supported versions

There are previews only, and only the newest one gets corrections. Nothing is signed. This source has been tested only on GitHub's Windows Server 2025 and on no PC that people use; where this page says that something was seen on GitHub's server, it may have been with an earlier version.

## Corrected in 0.4.1

These problems are in 0.4.0 only. Please update.

- **Looking things up from a chat with your files.** Affected: Preferences, Privacy lets DENBOX AI always look things up, and there was an attached file or an answer from Knowledge in the same chat, also in a chat that came from the Mac app, or after the message with the file was deleted.
  Words from it could go out with a search to Wikipedia and Crossref without the question that is asked for private things. With **Ask first**, the default, you saw the words before the first search of a message. What was sent cannot be called back.
- **Access keys in a message.** Affected: you wrote or pasted one into a message that was looked up. It could go out with the search, and so could a password that you wrote there. Make a new one where it came from. Known kinds of keys, long random words, and what you clearly call a password, a PIN or a key are not searched for now.
- **“Do not go online.”** Affected: you wrote this in a message, and DENBOX AI looked something up all the same. More wordings are understood now, and where a message may only speak of the internet, DENBOX AI asks before it looks. Other languages and unusual wordings can still be missed; **Never** in Preferences, Privacy is the sure way.
- **Temporary chats.** Affected: in a temporary chat you asked for a task in another program. That message, and what came of the task, stood in the history on your disk while the chat was open; other messages did not.
  They were removed when you left the chat, or at the next start if DENBOX AI had ended without that. There is nothing to do after the update, but whoever could read your disk meanwhile could read them.
- **What can still be missed.** A password or a PIN that nothing clearly calls one, also in another language or an unusual wording, a short random password, usual words, short dates, a word that the model translated, spelled or wrote in another way, and an unusual order to stay offline.

## What the app is designed to do

- **The engine is fenced in.** The app's own model engine runs in an AppContainer of Windows without any capability. If Windows does not allow that, no model is started. On GitHub's server a test program
  in such a container could not read the history, a document or another model, and could not reach a site on the internet or a program on the same PC. Other devices in a home network were
  not tried. The container is there to keep a harmful model file away from your data. It does not make answers true.
- **Attached files and documents of Knowledge are read in a closed place, too.** A program of its own reads them, in a second container without any capability and with limits for time and memory. If Windows does not
  allow that, the file is not read. This is new. Its check passed on GitHub's server, not on an ordinary PC. Other files are not read there, see below.
- **Known models only.** The engine opens only models on the list of the app, compared by size and SHA-256 before every load.
- **The page stays alone.** The window shows only the app's own page and runs no script from elsewhere. The host refuses other addresses, new windows, downloads and permissions, and checks every message.
  WebRTC, a way for pages to connect directly, does not pass the host. The app takes it out of the page. On GitHub's server nothing came through, neither from the page nor from an empty frame in it.
- **Keys** for Ollama and LM Studio are kept by the Windows Credential Manager, and are in no backup or report.
- **No cloud models in this version.** The app as it is built has no part that sends a question to a provider of cloud models, and it says so where the page offered them.
- **Looking something up** asks first and names what goes out and who gets it, unless you chose **Always** in Preferences, Privacy. A yes is for one step, for 60 seconds, and is used once. Pages are opened in a window of their own with an empty profile
  that is not kept. It takes public https addresses only, saves no files, gets no camera, microphone or place, and its connections go through a gate of the app that looks up each name itself and refuses private addresses. Text of a page is handed to the model as data; what may be done is decided by the program.
- **The shared tab** of Chrome or Edge is off until you allow a browser. Then the app opens one named pipe on this PC for the small program that the browser starts. Only your account can open it, no other computer and no program in a sandbox; its name is new at each start, and both sides prove that they know the secret of that start. The browser gets an entry
  under `HKEY_CURRENT_USER`, for our extension only, and no other entry is touched. You share one tab for one task, for 30 minutes at most. The extension has no permission for cookies, passwords or history, reads nothing while a password, card or code is asked for, and refuses to press what pays or orders. No text of a page can give a yes. The parts for Windows were not tried yet, neither on GitHub's server nor in a real browser.
- **Orders** are shown once, with everything the page of the shop says. A yes is for exactly that order, for two minutes. You pay on the page of the shop; no payment service is joined to the app. The record of an order has the site, number, total and state, and no card, name or address.
- **Forms** are drafted in the chat. A site gets something only after your yes, and a form is sent once, after a last look at what stands in the page. Passwords, codes, cards, files and consent are left to you, and the app has no way to pay.
- **Before a search from a chat**, everything of yours in the whole chat counts as private: files, answers from Knowledge, and what came with a chat from the Mac app. If words of a search do not come from you, you are asked, also with **Always**. What looks like an access key is never searched for.
- **Card numbers, codes and passwords** in a message are left out before it is stored, where the app knows them as such. It does not know all of them, so do not write any into a chat.
- **The Secure Folder** is encrypted with a key in the Credential Manager and by Windows for your account (DPAPI). Another program that you start could open it as the app does. It is in no backup, export or search.
- **A task in another program** reads and works in the one window that you choose, and only during a task that you start. It asks before it presses or types, and the part that does it checks your yes itself, so neither the model nor the text of a
  window can give one. Only the app's own model is used. Browsers, terminals, and programs for passwords, money or the system are left out, as far as their names are known. This was tried only on GitHub's Windows Server 2025: [docs/COMPCONTROL.md](docs/COMPCONTROL.md#what-was-tried).
- **Model downloads** come from huggingface.co over HTTPS, and their SHA-256 is compared before they are used.

The details, with what was tried and what was not, are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## What the app does not protect

- **A wrong step in another program.** In a task there a model can misread a window and propose something wrong, and what a program does after a press cannot always be taken back. Read the steps before you agree.
- **Chats and backups are not encrypted** by the app. Whoever uses your Windows account, an administrator, or somebody with the disk in hand may read them. On a disk that keeps no rights, as most USB
  sticks, every user of the PC can. The app tells you when it finds that.
- **Temporary chats** are not saved by the app, and take no files. Windows can still put memory into its page file or its file for hibernation, and after a crash WebView2 can leave a file with parts of its memory in the
  data folder.
- **Backups, imported chats and the first part of a model file** are read by the app itself, with your rights, and not in a closed place. The app checks them, but a made-up file could use a fault in these checks.
  Restore only backups that you made yourself, and import only chats from people you trust.
- **Text that you delete for good** can remain in older copies: in backups that you saved, in the folder `Backups` that a restore makes, and in a damaged history that was set aside. The last two are in the data folder.
- **Crash reports.** After a crash, Windows can make a report with parts of the memory of a program. The app asks Windows not to do that, for itself and for the programs it starts, which are its service, the reader of files
  and the model engine ([SetErrorMode](https://learn.microsoft.com/en-us/windows/win32/api/errhandlingapi/nf-errhandlingapi-seterrormode)). Some things stay: some kinds of errors may go to Windows directly, crash
  files that an administrator has switched on for this PC, a memory file that somebody makes in the Task Manager, and WebView2, which has crash files of its own in the data folder. Chat text can be in all of them.
- **A company or a protection program** that has put a certificate of its own into Windows can read what the app sends over HTTPS and what it gets, as with a browser. The app follows Windows there.
- **Another program that you start** has the same rights as DENBOX AI, and can read what you can read. It could also read the secret for the shared tab, or your browser itself.
- **Ollama and LM Studio** are programs of others. What they do with your question is up to them.
- **Hugging Face** sees your internet address and what you ask it for: the model you download, and the words you browse its catalogue with.
- **Sites that you agree to** see your internet address and what is asked: the weather service the place, DuckDuckGo, Wikipedia and Crossref the words, a page its address and what a form has in it.
- **WebView2 is Microsoft's.** The app switches SmartScreen off for the window of the chat, because that one opens no website. In the window for pages it stays as Windows has it. The app tells WebView2 not to send crash files to Microsoft. It cannot switch off the rest: Microsoft writes that
  WebView2 always collects required diagnostic data, and optional data by the setting *Diagnostic data* of Windows
  ([Data and privacy in WebView2](https://learn.microsoft.com/en-us/microsoft-edge/webview2/concepts/data-privacy), read on 2026-12-23). We have not measured what is sent.
