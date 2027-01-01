# DENBOX AI for Windows

> **The previews are on the [Releases page](https://github.com/OpenIteration/DENBOX-AI-for-Windows/releases).** The files here are those of v0.5.0. **Please replace v0.4.0:** it has faults of privacy that v0.4.1 corrects ([who is affected, and what to do](SECURITY.md#corrected-in-041)).
> It is not signed, so Windows warns before running it. It was tested only on GitHub's Windows Server 2025, and on no real PC.

A private AI workspace that runs language models on your own PC. This is the Windows version of
[DENBOX AI](https://github.com/OpenIteration/DENBOX-AI), built as its own product.

**Status: an early preview, still being built.** Before you use any of it, please know:

- **Tested only on GitHub's Windows Server 2025 on x64.** There the checks of this repository build the app, test it, use the real window and ask a real model.
- **The shared files are those of the Mac app 0.24.0.** The checks with them have not run on that server yet. The last full run, 52929452994, was with those of 0.23.0: documents and a 3D scene in the real window. The speed and memory figures, and the answers of the three models, are from earlier builds with the files of 0.17.1.
- **Nobody has tried it on a real PC.** Not on Windows 11, and not on Windows 10.
- **Nothing is signed.** Windows warns before running it, and **Smart App Control blocks it**: with Smart App Control on, it cannot run.
- **It needs Microsoft's Visual C++ Redistributable**, which many PCs have. DENBOX AI does not come with it; if it is missing, the app says so and names Microsoft's page.
- **Parts of it have code of Microsoft inside:** the programs of Python. Whoever installs, uses or passes on DENBOX AI has to accept [the terms for that code](installer/TERMS.txt).
- **Take it only from the Releases page.** A workflow of this repository also builds the installer and the ZIP and keeps them for 7 days, for testing. Please do not pass on such a build as if it were a release.
- **Three small AI models**, Qwen3 0.6B, 1.7B and 4B, which can be wrong. The app takes the one that suits the PC, and opens no other model in its own engine yet.

## What is built

"Tried" and "Tested" below mean GitHub's server, Windows Server 2025. "Earlier" marks what was seen only with an earlier version, built in a private repository.

| | How far it was |
|---|---|
| Chats that stay on the PC, export and import, backup and restore | Tried in the real window on GitHub's server |
| Answers from the smallest model, Stop, temporary chats | Tried there, too. The model runs in a closed container of Windows ([how](docs/proposals/engine-fence.md)) |
| Getting the model: the first message starts the download from huggingface.co, 0.6 to 2.5 GB depending on the PC, with progress and Cancel | Tried there with the smallest model and a real download, also with Cancel and a connection that was cut |
| Projects, notes, prompts, assistants, new versions of an answer, search | Compared on Windows with chats of the Mac app, by a test with a stand-in for the model. Not yet tried by hand in the window |
| Files in a message: PDF, Word, Excel, PowerPoint, text, and the text in pictures | Read there by tests. In the window, the smallest model was asked about a PDF and a picture |
| Linked documents: an invitation, a budget and slides made from a brief and a cost sheet, which change together. Saved as Word, Excel, PowerPoint or a web page; no PDF | Built. Tested on a Mac with stand-ins only, and never seen on Windows |
| 3D workspace: a scene with a time axis and movements, saved in its chat | Built. Tested on a Mac with stand-ins only, and never seen on Windows |
| Knowledge: answers from your own documents, with file and page below them. It finds documents by their words, not yet by meaning | Tested there with a stand-in for the model. In the window only earlier. No real model has answered from a document there yet |
| Answers from Ollama or LM Studio, if you run one on the same PC and connect it | Built. Tried with made-up servers only |
| From an ordinary message, after a yes: the weather, a page you name, looking again later, forms ([how](docs/CHAT_AGENT.md)) | New in v0.4.0. On that server Qwen3 4B gave the real weather and read a real page of python.org. Watching and forms were tried with stand-ins and made-up pages only |
| Buying from an ordinary message: whole prices compared, the order prepared and shown once. **You pay yourself** ([how](docs/CHAT_AGENT.md#buying)) | New in v0.5.0. Tried with made-up shops only, on a Mac with the same modules. No real shop, no order, no payment |
| One tab of your own Chrome or Edge, shared by you for one task ([set it up](docs/BROWSER-TAB.md)) | New in v0.5.0. The parts for Windows have tests of their own. The extension was not tried in a real browser on Windows |
| Search without a key, scores and news | New in v0.5.0. Tried with made-up pages only |
| Named copies of files by one example ([how](docs/DO_THE_REST.md)) | New in v0.4.0. Tested there with eight made-up receipts, real copies and undo. The file windows were not tried by hand |
| A task in one window of another program, after your yes to the steps ([how](docs/COMPCONTROL.md)) | Since v0.3.0, now from a message. A real model worked in the calculator and in Notepad there. Only the largest of the three models is good enough for it as a rule; [what was tried](docs/COMPCONTROL.md#what-was-tried) |
| Answers from a cloud model through Hugging Face, with your own account, after your yes to the exact text each time | Written, but not yet part of the app as it is built, which says so. Tried on a Mac and in a check on Windows with a made-up provider only, never with a real account |

## What does not work on Windows yet

Saving a PDF, answers from legal cases, understanding or making pictures, film and music, voice, plugins and connections, the coding agent, the
code workspace and the terminal, a search service of your own, scheduled tasks, paying, and the long tasks that DENBOX does alone, which are in the Mac app. Buttons for these are not shown, and pages of
Preferences about them say so. In the app, Help lists them under **What Windows cannot do yet**.

Every feature has a row in [parity/parity.json](parity/parity.json), with what was seen on Windows and what is missing;
[docs/PARITY-AUDIT.md](docs/PARITY-AUDIT.md) puts them together. The faults and limits that we know are in [docs/KNOWN_ISSUES.md](docs/KNOWN_ISSUES.md). The supported
systems are in [docs/SUPPORT.md](docs/SUPPORT.md), and how the app is made is in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## What leaves your PC

Your chats are kept on your PC, and the answers of the app's own model are made there. The app goes online to get the model, after you press the button or send a message
while there is none, and when you open the catalogue of models. Both are at huggingface.co, which then sees your internet address.
It also goes online to look something up: it asks first and shows what goes out, unless you chose **Always** for that in Preferences, Privacy. Also then it asks about words from your files and from earlier messages. The weather comes from open-meteo.com, which gets the name of the place. For other things the search words go to DuckDuckGo, Wikipedia and Crossref, and the pages that it found are opened. Your shared tab stays between your browser and DENBOX AI on this PC; what is pressed or typed there after your yes goes to that shop.
Flight mode stops all of it. A connected Ollama or LM Studio gets your question and may pass it on. Cloud models are not part of this version,
so no question goes to a provider of one. The window is drawn by Microsoft Edge
WebView2, a part of Windows that can send diagnostic data to Microsoft. More about this is in [SECURITY.md](SECURITY.md).

## Help

In the app, Help (F1) works without a model and without internet. If a copy of DENBOX AI does not install or open:

- **Windows protected your PC:** the app is not signed. Go on (**More info**, **Run anyway**) only with a file from a place you trust, whose number is in `SHA256SUMS.txt`.
- **Smart App Control blocks it:** then it cannot run on this PC. Please leave Smart App Control on.
- **It cannot be installed:** it needs Windows 11 (Windows 10 from version 2004 may work) and a 64-bit Intel or AMD processor, not ARM.
- **Some files are missing:** if you opened it inside the ZIP, choose **Extract All** first.
- **A part from Microsoft is missing:** the message says which one and opens Microsoft's page.

Something does not work, or you have a question? [Open an issue](../../issues) and say which Windows you have, what you did, and what
happened. Everybody can read issues, so leave out chats, documents, passwords and keys. For a security problem, read [SECURITY.md](SECURITY.md) first.

## Licence

The code of DENBOX AI for Windows is under the [MIT License](LICENSE). The artwork of Denbo, the robot in the app and in its icon, is not: all rights reserved, see
[ARTWORK-LICENSE.md](upstream/docs/ARTWORK-LICENSE.md). Parts made by others keep their own licences: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
The programs of Python that come with the app have code of Microsoft inside, under [terms of their own](installer/TERMS.txt).
AI models are not part of it. They come from their publishers, under the publishers' licences.

The files in `upstream/` come from the Mac app, at the version named in [UPSTREAM.json](UPSTREAM.json). They are unchanged, except for one line named there under `changed`.
