# Parity audit: DENBOX AI for Windows against the Mac app

Made from [parity.json](../parity/parity.json) by `parity/audit.py`, table of 2026-12-31. Do not change this file by hand.

## What this rests on

- Run 51555873133: check, windows-2025, commit 22fd845: every test file, the fence, and the real window without a model; passed.
- Run 51555920059: package, windows-2025, commit 22fd845: installer and portable ZIP; passed.
- Run 51474917467: window, windows-2025, commit fe8053e: a real small model, chosen as a file, answers in the real window; passed.
- Run 51712757484: check, windows-2025, commit 58f28e5: every test file, the fence, and the real window without a model; passed.
- Run 51712760332: package, windows-2025, commit 58f28e5: installer and portable ZIP, installed, updated and removed by an ordinary user; passed.
- Run 51712757087: window, windows-2025, commit 58f28e5: the smallest model is downloaded over a real connection, with Cancel and a cut connection, and answers in the real window, also about an attached file; passed.
- Run 51709853733: engine-answer, windows-2025, commit 2b34f1d: the engine built with llvm-mingw answers with the two larger models; passed.
- Run 51709856848: engine-fence, windows-2025, commit 2b34f1d: that engine in its container; passed.
- Run 51728228662: check, windows-2025, commit cbfc01a, with the shared files of 0.18.0: every test file, the fence, and the real window without a model; passed.
- Run 51724996821: window, windows-2025, commit 7b579ac, with the shared files of 0.18.0: the smallest model is downloaded and answers in the real window; passed.
- Run 52343088196: check, windows-2025, commit d67bcfd, with the shared files of 0.19.0: every test file, the fence, and the real window without a model, with documents made from two files and a 3D scene saved and opened again; passed.
- Run 52873493355: check, windows-2025, commit 0643e6f, with the shared files of 0.19.0: every test file, the fence, the real window without a model, and Computer use in Notepad and the calculator without a model; passed.
- Run 52873418855: commands, windows-2025, commit 4c4c504: Qwen3 4B passed the test for Computer use three times and Qwen3 1.7B failed it twice; Qwen3 4B did two of three sums in the calculator, and pressed nothing for the third, and typed into Notepad, in the real window; the run counts as failed because of the third sum.
- Run 52875383864: check, windows-2025, commit 6d10f54, with the shared files of 0.19.0: the same as run 52873493355; passed.
- Run 52875386422: commands, windows-2025, commit 6d10f54: Qwen3 4B passed the test for Computer use twice and failed it once, in the window, so no task was started; Qwen3 1.7B passed once and failed once; the run counts as failed because of the test in the window.
- Run 52929452994: check, windows-2025, commit f3b5736, with the shared files of 0.23.0: every test file, the fence, the real window without a model, the window for pages, and tasks in Notepad and the calculator without a model; passed.
- Run 52929600122: commands, windows-2025, commit f3b5736: Qwen3 4B gave the real weather of a place and the newest finished version from a real page of python.org, after a yes each; and it worked in the real calculator (2 of 3 sums) and Notepad.
- Run 53071122692: check, windows-2025, commit 95d2e5d, with the shared files of 0.23.1, the built-in engine and the replies: every test file, the fence, and the real window without a model; passed.
- Run 53076715905: engine-second, windows-2025, commit eceeb43: as 53063696572, with pages that the app's own search had found, read one after the other; no circle of the model came about; passed.
- Run 53071208909: engine-second, windows-2025, commit 95d2e5d: as 53063696572, and a question that had waited, looked up on real pages from a made-up list of results; the demonstration of a circle did not come about, so the run as a whole did not pass.
- Run 53063582429: check, windows-2025, commit cdb74ff, with the shared files of 0.23.1 and the built-in engine: every test file, the fence, and the real window without a model; passed.
- Run 53063696572: engine-second, windows-2025, commit cdb74ff: the true Qwen3 4B as the built-in engine beside a real Qwen3 0.6B as the model of the person, each in its container, and the seven demonstrations as far as they can be there.
- Run 53063704891: engine-package, windows-2025, commit cdb74ff: installer and ZIP at their true size, installed, repaired, updated, taken back and removed by an ordinary user; passed.

Run 52929452994 (the main checks) used the shared files of the Mac app 0.23.0. The ones here now are those of 0.24.0, and no run has used them yet. A row that names an older run was not tried again by hand with them.

A pass is a pass of the commit that its run names; a row that names an older run was not read again. All runs were on rented Windows Server 2025 machines without
a graphics card. Never done: a PC that people use, Windows 11 or 10 itself, a screen reader, a real cloud account, the real Ollama, LM Studio or PerfLimiter, a
download of a model over a home or a metered connection, a signed build.

## Counts

65 rows.

| Result for Windows | Rows |
|---|---|
| unbuilt | 16 |
| untested | 9 |
| partial | 40 |
| implemented | 0 |
| verified | 0 |
| blocked | 0 |
| unavailable | 0 |

## Partly checked on Windows (40)

A run on Windows saw part of the feature. What is under "Open" was not seen there.

- **F01 Chats, drafts, versions, trash, temporary chats** (run 51555873133)
  Open: Sending, and a temporary chat whose words were in no file that could be read, were seen in window run 51474917467 (commit fe8053e). Versions and trash were tried by tests only, not in the window.
- **F02 Answer again, edit, branches** (run 51555873133)
  Open: Not tried by hand in the window. A real small model answered in the window run 51712757087; a history with its answers was not compared with the Mac.
- **F03 Chat and settings search** (run 51555873133)
  Open: Not tried by hand in the window. The search in Preferences was not tried.
- **F04 Projects, instructions, notes** (run 51555873133)
  Open: Making and editing projects and notes was not tried by hand in the window.
- **F05 Compare answers of two models** (run 51555873133)
  Open: Not tried in the window, the view side by side was not seen there, and no two real models were run. The measurement of two models is row X10.
- **F06 Prompt library** (run 51555873133)
  Open: Not tried by hand in the window.
- **F07 Assistants with documents** (run 51555873133)
  Open: Not tried by hand in the window. No real model answered.
- **F09 Attachments: PDF, Office, pictures, text** (run 51555873133, 51712757087)
  Open: A real model has answered about a file there with the smallest model and two made-up files only. No sound, video or preview.
- **F10 Text in pictures (Apple Vision)** (run 51555873133)
  Open: Tried only with the languages of GitHub's machine, and with made-up pictures; it knows only the languages of the person's Windows.
- **F12 Knowledge library with citations** (run 51555873133)
  Open: No real model has answered from a document there yet. The page of a cited PDF is not shown as a picture, as the Mac app does; the file opens in the program of the person. It searches by words only; docs/proposals/meaning-search.md says what the search by meaning needs. Folder grants of W14: the first feature that asks for a folder, this one or F25, brings the window for it, keeps the real path that was allowed, can take it back, and reads and writes only through service/places.py.
- **F17 Model hub: search, download, check** (run 51555873133)
  Open: Only the three checked models of service/backends.py can be downloaded or opened. Search and details of GGUF models (service/hub.py) ran with made-up answers only, never against huggingface.co, and a variant that was found there cannot be downloaded. A download over a real connection ran for the smallest listed model only (window run 51712757087). GGUF instead of MLX.
- **F18 Model doctor for own folders** (run 51555873133)
  Open: One GGUF file with its numbered parts, read by the shared upstream/doctor.py; tried with made-up files only. Other formats are only named.
- **F19 Running GGUF models** (run 51474917467, 51555873133)
  Open: One very small model, on the processor, on GitHub's machine only. Not tried: larger models, graphics cards, PCs of people, and any file that is not on the list of the app (docs/proposals/own-model-files.md).
- **F20 Local servers (Ollama, LM Studio)** (run 51555873133)
  Open: Answers were tried with the made-up servers of the Mac app only. Only a program on the same PC, no pictures or files, not in temporary chats. Neither app was ever run with the real programs.
- **F21 Model per project or task** (run 51555873133)
  Open: Not tried in the window, with stand-in models only. None for documents or coding.
- **F22 Cloud answers after consent** (run 51555873133)
  Open: The page and the question before sending were not seen in the window, and it never ran with a real account or provider. The text of attached files goes along only if the person asks to see it in the question; pictures and temporary chats never. A cloud model that reasons without being asked gets no extra room for it, which the Mac gives since 0.17. The app that build.ps1 makes does not hold upstream/cloud.py, outgoing.py and redact.py, so there it only says that cloud answers are not a part of this copy.
- **F26 Computer use** (run 52873418855, 52873493355)
  Open: Not tried on Windows 11 or a PC that people use, in large windows, with a program that really hangs, or with locking and sleep during a task. Qwen3 1.7B passed the test once in twelve times, and the smallest model was not tried. Without voice, pictures of a window and a pause when the person uses the other program (docs/COMPCONTROL.md).
- **F27 Browsing with approval** (run 52929452994, 52929600122)
  Open: Not tried on Windows 11 or a PC that people use, behind the proxy of a company, or with the window in the hands of a person. Forms were tried with a stand-in for the window only (docs/CHAT_AGENT.md). The search without a key is X24.
- **F30 Help before a model is there** (run 51555873133)
  Open: The text and the search of Help come from the shared page, with articles of Windows (host/adapter.js) for what goes wrong before and after the start and for what Windows is asked for. Their search passes tests/test_page.py on a Mac; searching and reading articles were never tried in the window.
- **F32 Diagnostics, safe mode, report** (run 51555873133)
  Open: Checks and a report without personal data; safe mode, the check of the app files, opening the log and starting an AI engine again are not built.
- **F33 Backup and restore** (run 51555873133)
  Open: A large backup and one from a real Mac were not tried in the window. The app goes on meanwhile, shows how far it is, and can cancel it; other clicks wait only while the chats are copied. Projects, notes, prompts and settings are part of the history. Models and plugins are not in a backup.
- **F34 Removing data** (run 51555873133)
  Open: Nothing was removed in the window yet. Chats with their spare copy, data set aside by restores, and the log go to the Recycle Bin. The files of WebView2 and the passwords in Windows stay, and the page says so.
- **F35 First start without a model** (run 51555873133, 51712757087)
  Open: A message without a model starts the download of the one that suits the PC (service/download.py, service/pick.py), and the message waits and is answered by itself; Cancel, Pause, a deleted model and a metered connection hold. Downloads over a real connection ran on GitHub's server only, never on a home connection or a metered one. The permissions of the Mac are not shown.
- **F36 Looks and contrast** (run 51555873133)
  Open: The looks by day and night come from the shared page and were not looked at there. A contrast theme of Windows was tried only in Chrome's imitation of one, not in WebView2.
- **F37 VoiceOver names and keyboard** (run 51555873133)
  Open: Narrator was never used, and the names that screen readers hear and the order of the focus were never checked there.
- **F38 Disk image (on Windows: installer and portable ZIP)** (run 51555920059)
  Open: Not signed, so SmartScreen warns. Never installed on a PC that people use. An update from a really older version, a full disk and an ending in the middle are W58. Published only as an unsigned preview.
- **X01 Export and import chats (Markdown, HTML, JSON)** (run 51555873133)
  Open: The export of one chat as Markdown or HTML was not tried through the page. A path of more than 260 characters in the file windows, and a real network drive, need a real PC.
- **X03 Privacy page: what is stored and what is sent** (run 51555873133)
  Open: The text describes Windows and names the spare copy of the chats (words.json). Its buttons were not all pressed in the window.
- **X04 Passwords and tokens** (run 51555873133)
  Open: The keys for Ollama and LM Studio and the Hugging Face token are kept by the Credential Manager. No real key of any of them was tried.
- **X05 Menus and shortcuts** (run 51555873133)
  Open: No menu bar. No key for the code workspace.
- **X06 Window, one running copy, clean end** (run 51555873133)
  Open: Not tried with a real screen reader, several screens or a PC that people use.
- **X07 What may leave the computer, and what stays** (run 51555873133)
  Open: No page or list of what may leave the PC yet. Cloud models were tried with a made-up provider only. What goes to huggingface.co, its cloud models, Ollama and LM Studio is in docs/ARCHITECTURE.md.
- **X08 PerfLimiter link** (run 51555873133)
  Open: No link. PerfLimiter 0.2.0-preview.3 has no interface for other programs, so the page only names the profile that fits and opens PerfLimiter (docs/proposals/perflimiter.md); never tried with the real PerfLimiter. Giving a profile back on stop, crash and silence is simulated only (tests/companion.py).
- **X15 Projects with linked documents: invitation, budget and slides (Make something)** (run 52343088196)
  Open: There is no PDF on Windows: the Mac app draws it with a part of macOS, so the page offers Word, Excel, PowerPoint and web page only. The service is tested with stand-ins for the model and the reader's container; not seen on Windows: a real model at work, a source that is replaced through its file window, Word, PowerPoint and web page files, and any of them in Office. Only one kind of gathering can be made.
- **X16 3D workspace: a scene with a time axis, saved in its chat** (run 52343088196)
  Open: The page has it since the files of 0.19.0. Never seen in WebView2: a graphics card, a lost graphics process and the return of the scene after it, the two file windows, large scenes in parts, sleep, speed and memory. The suggested file name is always Scene, not the title of the scene.
- **X17 Ordinary messages that need more: lookups, the weather, watches, forms (0.23)** (run 52929452994, 52929600122)
  Open: Watches and forms ran with stand-ins only, and nobody has used them by hand. The models are small and the context is 4,096 tokens (docs/CHAT_AGENT.md).
- **X18 Do the rest: names for files by one example (0.23)** (run 52929452994)
  Open: The file windows and the reading of the index in another program were not tried with real programs there. No microphone.
- **X19 Flight mode and the sign of the internet (0.22, 0.23)** (run 52929452994)
  Open: No real network was switched off, and nobody has compared the figures of the sign with those of Windows.
- **X20 Secure Folder for details of forms and receipts (0.23)** (run 52929452994)
  Open: Windows does not ask who is there when it is opened, and that is said in the app. The Credential Manager and DPAPI were tried by tests/test_vault.py for other keys, not by hand for this one.
- **X26 The DENBOX engine: a small model of the app's own, its rules, repairs, memory and page** (run 53063696572, 53071122692, 53071208909, 53076715905)
  Open: As it is given out, the engine is asked by no rule, because it has not shown yet that it helps; the rules, their buttons and the memory work without it. The PC of a person, a graphics card and a virus scanner were not tried. An AI service was never asked.

## There, and unproven on Windows (9)

The code is in the app. No run on Windows has used it.

- **F08 Companion with modes and moods**. The page, the store and the drawings are there, and saving the settings of the companion to a file was seen in the window; its modes and moods were never tried there. Answers need a model.
- **X11 Denbo, the living robot on the start page (0.17)**. The page of Windows carries the module, his model and his sounds (imported from 0.17.1); he was never drawn, heard or clicked in WebView2, and what he costs on a PC was not measured.
- **X12 A chat from a damaged history stays on the computer until it is allowed (0.17)**. tests/test_chats.py, tests/test_servers.py and tests/test_spare_torn.py pass on a Mac. The button was never pressed in a window. A damaged history is read with the spare copy, not with the page by page reader of the Mac (rescue.py uses calls that Windows does not have), and damage to an index alone is not looked for.
- **X13 The licences of everything in the app, from the app (0.17)**. The button only says where the folder with the licences is; it does not open it.
- **X21 Buying from an ordinary message: offers compared by their whole price (0.24)**. The Mac's tests of the same modules passed on a Mac with the copies that are here (tests/test_mac.py, tests/test_mac_pages.py). No real shop and no real model.
- **X22 One shared tab of the own browser, Chrome or Edge (0.24)**. The pipe, the program and the entry in the registry have tests that run only there (tests/test_tabwin.py, tests/host/Tab.cs). The extension was not tried in a real Chrome or Edge, and nobody has set it up by hand.
- **X23 An order prepared, shown once, and paid by the person on the page of the shop (0.24)**. No payment service is joined, so DENBOX AI cannot pay. No real order was made.
- **X24 Search without a key, the rules of sites, scores and news (0.24)**. DuckDuckGo was not asked from there, and it has not agreed to be asked by a program. A search service of the person's own cannot be set up.
- **X25 Sums, conversions, the day and the time without a model (0.24)**. The Mac's own test passed on a Mac with the copies that are here (tests/test_mac.py).

## Not built for Windows (16)

There is nothing to try.

- **F11 Video and recordings**. Decoder and speech engine have to be chosen.
- **F13 Legal cases, local only**. Not built.
- **F14 Live voice chat**. Windows microphone, voices and speech engine.
- **F15 Documents, tables, slides from chat**. Not built.
- **F16 Picture, music and film making**. The Mac engines need Apple silicon.
- **F23 Code workspace**. Recycle Bin instead of the Trash.
- **F24 Terminal**. ConPTY instead of a Unix terminal.
- **F25 Coding agent with approvals**. macOS sandbox-exec has no direct equivalent.
- **F28 Connections, skills, plugins**. Needs the sandbox first.
- **F29 Scheduled tasks**. Not built.
- **F31 Modes and readings**. No modes and no readings. What a model needs in memory is worked out before it is loaded (service/memory.py), from one measured model.
- **F39 Donation page**. QR check uses Quartz on the Mac.
- **X02 File library, versions, edit and compare files**. Pages made in a chat need their own address in WebView2.
- **X09 Repairs that show first what they change**. Not built.
- **X10 Measure two models**. Not built.
- **X14 Tasks that DENBOX works through alone (0.18)**. Its ways in, and the setting for a search service, are hidden (host/adapter.js).
