# DENBOX AI for Windows v0.1.0: a first preview, not signed

> **Draft. Not published.** No release of DENBOX AI for Windows exists, and there is nothing to download. This text is kept for a later release.

Chat with a small AI model that runs on your own PC. Your chats stay there, and you need no account.

This is an early preview for people who like to try things and to tell us what breaks. **It was tested only on a server of GitHub, Windows Server 2025. Nobody has tried it on an ordinary PC yet.**
Please do not use it for anything that matters, and keep your own copy of what you need.

## What it can do

- **Start without knowing about AI.** Write your first message and send it. DENBOX AI takes the one of its three models that suits your PC and downloads it, 0.6 to 2.5 GB from huggingface.co, with progress and **Cancel**. When it is
  ready, it answers your message by itself. Over a connection that Windows calls metered, it asks first. After that, answers need no internet.
- **Chats** with projects, notes, saved prompts, assistants, search, new versions of an answer, temporary chats, export and import.
- **Files in a message:** PDF, Word, Excel, PowerPoint, text, and the text in pictures. Each is read by a separate, closed-off program.
- **Knowledge:** answers from your own documents, with file and page below them. It finds documents by their words, not by meaning.
- **Backup and restore**, removing your data, and a report about faults without chats or names in it.
- **Ollama and LM Studio** on the same PC, if you use one and connect it.
- **Cloud models** through Hugging Face, with your own account and token, only if you switch them on. You see the text before each answer, and nothing goes out without your yes.

Not seen working on Windows yet: a real model answering about a file or from Knowledge, and the download of the model over a real connection.

## What it cannot do yet

- **Legal cases.**
- **Voice**, recordings and videos.
- **Pictures:** neither understand nor make them. It only reads text in them.
- **Code:** no workspace, no terminal, no coding agent.
- **Plugins** and other connections, browsing, scheduled tasks.
- **Computer use:** it does nothing in other programs.

Buttons for these are not shown. Some pages of Preferences and some articles in Help come from the Mac app and say in their first line what is not on Windows yet.
In the app, Help has the whole list: **What Windows cannot do yet**.

## The models are small

| Model | Download | Chosen, for example, for a PC with |
|---|---|---|
| Qwen3 0.6B | 0.6 GB | 4 GB of memory |
| Qwen3 1.7B | 1.8 GB | 8 GB |
| Qwen3 4B | 2.5 GB | 12 GB or more |

The processor and the free memory and storage count, too. The app says which one it takes and why, before anything is downloaded, and **More choices** has the others. This is a careful rule, not a measurement of
people's PCs: yours may be faster or slower than expected. **All three can be wrong and sound sure of themselves**, the smallest one often. Check everything that matters. They know nothing newer than themselves.
In this version, no other model can be used inside DENBOX AI. They run on the processor only; a graphics card is not used.

**How long an answer takes** depends on your processor, and we have measured it on one machine only: a server of GitHub with Windows Server 2025, of which the app had two threads. It is no promise for your PC.

| On that machine | Qwen3 1.7B | Qwen3 4B |
|---|---|---|
| First word after a short question | about 1 second | 1 to 2 seconds |
| First word after a message of about 500 words | 38 seconds | 57 seconds |
| First word after one of about 1,200 words | 2 minutes and 25 seconds | 2 minutes and 40 seconds |
| The next short question in the same chat, after a short answer | 3 to 5 seconds | 4 to 9 seconds |
| Then, words in a second | 3 to 6 | 2 to 4 |

After a long answer, the next question takes longer, because the model reads its own answer again. While it reads, the window says how far it is, and Stop works.

## What your PC needs

| | |
|---|---|
| Windows | Windows 11, 64 bit. Not Windows 11 in S mode, which opens only apps from the Microsoft Store. Windows 10 from version 2004 may work, but we do not support it, and Microsoft ended its support in October 2025. Tested on neither, only on Windows Server 2025 |
| Processor | Intel or AMD, 64 bit. Not made for ARM (Snapdragon) |
| Memory | In our test the models took about 1.2, 2.3 and 3.1 GB and the window about 0.5 GB, so 8 GB should be enough for the first two. A model is taken only if it needs no more than a third of the memory and no more than is free. We have not tried a PC with 8 GB |
| Disk | 3 to 6 GB free: about 0.1 GB for the app, 0.6 to 2.5 GB for the model, and 2 GB that stay free. A download starts by itself only if 6 GB stay free after it; the button does it with less |
| Also | Microsoft Edge WebView2, which most PCs have. If not, DENBOX AI says so and names Microsoft's page |

You need no administrator.

## Install

**This version is not signed: Windows cannot check who made it.** So expect a warning, and do not switch any protection of Windows off for it.

1. Take the files only from this page. `Setup.exe` installs the app for you. The ZIP does the same without installing: unpack all of it, then open `DENBOX AI.exe`. The folder has to be on the PC's own disk, not on a USB stick or memory card.
2. Compare the file with `SHA256SUMS.txt` from this page. Open the app **Terminal** and enter the line for your file, if it is in your Downloads folder:
   - Installer: `Get-FileHash "$HOME\Downloads\DENBOX-AI-0.1.0-Windows-x64-Setup.exe"`
   - ZIP: `Get-FileHash "$HOME\Downloads\DENBOX-AI-0.1.0-Windows-x64.zip"`

   Large and small letters make no difference. If the numbers differ, delete the file.
3. Open it. Windows will probably show **Windows protected your PC**, with "Unknown publisher" under **More info**. That is expected for a program without a signature. It does not mean that Windows found something
   harmful, and also not that Windows found it safe. Only if you trust this page and the numbers are the same: **More info**, then **Run anyway**. Otherwise **Don't run**.
4. If Smart App Control blocks it, there is no such button, and DENBOX AI cannot run on this PC yet. Please leave Smart App Control on.
   Windows in S mode does not open it either. Please do not leave S mode only for this preview; that cannot be undone.
5. If Windows or your virus scanner names a **virus or a threat**, do not open the file, and tell us.
6. Press **Install**, then **Finish**. You find DENBOX AI in the Start menu.

## Update and remove

- A new version goes over the old one. Your chats and the model stay. DENBOX AI does not look for new versions by itself.
- To remove it: Settings, Apps, Installed apps, DENBOX AI, **Uninstall**. Windows then asks whether your chats, files, models and saved keys go, too. If you just press Enter, they stay.
- The installed app and the one from the ZIP use the same chats, in `%LOCALAPPDATA%\DENBOX AI`. Deleting the unpacked folder does not delete them.

## Known faults

- Not signed. Not tried on an ordinary PC, with a screen reader, with several screens, or beside other virus scanners than Microsoft's.
- Files that came with chats from the Mac app are listed, but cannot be opened.
- Some texts still speak of things that only the Mac has.
- Ollama, LM Studio and cloud models were tried with made-up servers only.
- Restore only backups that you made yourself.
- The window is drawn by Microsoft Edge WebView2, a part of Windows, which can send diagnostic data to Microsoft. DENBOX AI cannot switch that off. How much is set in Windows under Privacy & security, Diagnostics & feedback.
- Your chats are not encrypted. Whoever can use your Windows account can read them.
- What works and what does not, point by point: https://github.com/OpenIteration/DENBOX-AI-Windows/blob/v0.1.0/parity/parity.json

## Tell us

https://github.com/OpenIteration/DENBOX-AI-Windows/issues. Say which Windows you have, what you did and what happened. Everybody can read it, so leave out chats, documents, names and passwords.
**Preferences, Diagnostics, Export Diagnostic Report** saves a text without chats and names. Read it before you attach it.
A security problem: https://github.com/OpenIteration/DENBOX-AI-Windows/blob/v0.1.0/SECURITY.md

Free and open source, MIT licence. Parts by others: https://github.com/OpenIteration/DENBOX-AI-Windows/blob/v0.1.0/THIRD_PARTY_NOTICES.md
