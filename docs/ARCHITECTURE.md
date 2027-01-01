# Architecture

**Status: a first version.** The window shows the page of the Mac app, built from `upstream/` ([UPSTREAM.md](UPSTREAM.md)), and the
service keeps chats and settings with the Mac app's `store.py`. One small, checked AI model can answer, got by the app or chosen by its file. What is listed under
`unavailable` in `contracts/bridge.json` only answers that it is not available on Windows yet; of `models`, the service does what `act()` in `service/denbox_service.py` names. What was
checked on Windows is in `parity/parity.json`.

```
DENBOX AI.exe (C#, Windows Forms)                    python.exe (service/)                       in an AppContainer
  window, WebView2, clipboard          JSON lines      chats in SQLite, questions    JSON lines    python.exe (between.py)
  checks every message  ── standard input and output ─▶ checks every message again  ── pipes ────▶ llama-server.exe
```

## Why this host

| Option | For | Against |
|---|---|---|
| **Windows Forms + WebView2, .NET Framework 4.8** (chosen) | Part of Windows since Windows 10 1903, with its security fixes: nobody installs anything, and we pass on nothing of it. Small: the window is one control. Direct use of Job Objects, ConPTY, UI Automation and DPAPI | A second language. Newer parts are missing: the JSON reader is a package of Microsoft (MIT), the rest is in `host/Net48.cs` |
| The same on .NET 10 (until December 2026) | Newer language and parts | An ordinary PC does not have it. Its installer asks for an administrator. Passing it on means Microsoft's terms for `coreclr.dll` |
| WPF + WebView2 | Better for native controls | We have none, and WebView2 always covers WPF content |
| pywebview or pythonnet | One language | Window, web view and model code share one process and one lock. A hang or crash in Python takes the window with it, and process control needs native code anyway |

These are design reasons, not measurements. Start time and memory are measured by `check.ps1`.

## Rules

- **One contract.** `contracts/bridge.json` lists every action, its fields and all size limits. `host/Contract.cs` and
  `service/contract.py` read that file; `contracts/cases.json` tests both. A new action is added there first.
- **Three messages for Computer use** pass through `host/CompControl.cs` before the service gets them, and what comes back of a step, `compResult`, is taken from the host only: [COMPCONTROL.md](COMPCONTROL.md).
- **One answer per request.** Requests are numbered upwards, so a repeated line is refused. The next words of an
  answer come without a request, as lines of the type `step`. The contract has a version, 2 now; a host and a service of different versions refuse each
  other, and the person is told that the parts do not belong together.
- **Cancelling.** A new search cancels the older ones, waiting or at work, and each still gets its one answer. Only actions listed
  under `latest` in the contract can be cancelled. They only read, so stopping one in the middle loses nothing.
- **No door from outside, but for one that the person opens.** The service has no port, and what the host and the service say to each other has no name that another program could use: only the host
  holds the two ends. After the person has allowed Chrome or Edge in Preferences, Privacy, and only then, the service has one named pipe for `DENBOX Tab.exe`, which the browser starts
  (`service/tabwin.py`, `tab/Program.cs`). It is open to this person only, to no program in a sandbox and to no other computer; its name is new at each start; both sides show that they know the secret of this start;
  and through it comes only what an extension says about the one tab that the person shared. It opens no file, starts nothing and gives no yes. It is no wall against another program that runs as the same person,
  which could read the chats anyway. [CHAT_AGENT.md](CHAT_AGENT.md) has the rest.
- **One page.** The page comes from the app's own folder as `https://app.denbox.example`, a name no real site can have. The
  host refuses every other address, new windows, downloads, permissions and requests over http and https. It checks the sender of each
  message, so a page in a frame cannot use the bridge. The page's content security policy is the first barrier, not the only one. For WebSocket it is the only one, because the host
  is not asked about those. It says nothing about WebRTC, so `host/adapter.js` takes that out of every document. `Listeners` in `tests/host/Checks.cs` tries both, also from
  an empty frame, which has a window of its own: nothing came through (check run 51493001285). We found no better switch (read on 2026-12-23): neither the settings nor the
  [policies](https://learn.microsoft.com/en-us/deployedge/microsoft-edge-webview-policies) of WebView2 name WebRTC, its event for a new frame names no way to refuse one, and Microsoft
  [advises against](https://learn.microsoft.com/en-us/microsoft-edge/webview2/concepts/webview-features-flags) start options in finished apps and lists none that switches WebRTC off.
- **Known parts only.** `parts.json` names every download with its hash, and every file that ships with its licence. The build stops
  at a changed download, a file that belongs to no part, or a missing licence text. The packages for the host come the same way, and NuGet gets no other address. Texts that a
  download does not bring are in `licences/`, with their addresses in `licences/index.json`. The .NET SDK is a copy in `out\sdk`, not the one
  of the PC. `out\files.txt` has the SHA-256 of each file; the same sources must give the same list.
- **No network needed.** All files of the page are in the app. If the WebView2 Runtime is missing or older than the app needs,
  `host/WebView.cs` says so, names Microsoft's offline installer, and tries again. The app does not download or install WebView2 itself. The one thing the app downloads is an AI model, see below.
- **Microsoft's C++ runtime.** Python cannot start without it. The app does not come with it: it looks for it beside Python and then in Windows
  (`host/VisualC.cs`), and when it is missing or too old it says so in the same way and names Microsoft's page. No file of that runtime is given out, and the
  model engine has no code of it, because it is built with llvm-mingw. `tools/parts.py` refuses an app that breaks either rule. The programs of Python itself
  have code of Microsoft inside, which may be passed on under terms only: `installer/TERMS.txt`, which the installer shows first and which lies beside the app.
- **Files a person picks.** For the actions under `picked` in the contract the host opens a file window of Windows and adds the
  chosen path; the page cannot name one. `service/places.py` checks every path: it follows links and junctions to where they really
  lead, refuses devices, pipes and hidden streams, and takes a file on another computer only when the person picked exactly that
  file. It can also keep a path inside one allowed folder; nothing in the app asks for a folder yet. After opening, it asks
  Windows where the open file really is, and holds the folder while it writes, so a junction put in between is noticed.
- **Engines by ID.** `service/backends.py` is the one list of engines and of what each was shown to do on Windows. A record of a chosen model with
  an unknown or a Mac ID runs nothing; there is no default. A folder in the MLX, safetensors, ONNX or pickle format is not opened further, and the
  person is told to look for a GGUF version. The app opens only the models of its own list,
  `MODELS`, each known by its size and SHA-256, compared at the choice and before every load. A model gets into the list after it has passed on Windows. What would have to be true for any
  other file is in [own-model-files.md](proposals/own-model-files.md).
- **Memory first.** `service/memory.py` works out what a model needs before it is loaded, and compares that with the free memory. With too little, the model gets a shorter context and the
  person is told; below 2,048 tokens nothing is loaded and the message stays in its box. The chat itself is never shortened. The numbers are in [ENGINES.md](ENGINES.md).
- **Files from strangers.** Whatever a person attaches is copied into `drafts` and read at once by `service/reader.py`, a program of its own in a second closed
  container without any capability, and may use 1.5 GB of memory and two minutes. As with the engine, Windows should refuse it the network, the person's files and other programs. On GitHub's server it did (check run 51493001285). The file comes in through a pipe. Word, PowerPoint and Excel are read
  with Python's own zip and XML parts (`office.py`), PDF text with pypdf, scanned pages and pictures by the text recognition of Windows (`ocr.py`). There is
  no way around the container: when Windows does not make it, the file is not read. `files.py` believes nothing that comes out of it: a reason is a code, for which
  it has the sentence, and one that says more than four million characters is ended and not believed at all. When the recognition of a scanned page breaks it, a second one reads the PDF without recognition in the time that is left, so that the pages with a text of their own are kept. Every page keeps its number, and every page, footnote or picture that was not read is named, to the person and to the model.
- **Files and a small model.** `service/attach.py` gives each file its share of the room that the model has, and says how much of a long one that was and up to which page. Only the
  model in DENBOX AI gets them, never another program. A temporary chat takes no file, because its copy would be on the disk.
- **Knowledge.** The documents, the search, the check of an answer and the words around it are the Mac app's own `knowledge.py`, `casestore.py` and `caseingest.py`, unchanged in `upstream/`. `service/knowledge.py`
  gives them files that were read in the closed container, and one thread that adds them. The search goes by words, because the model for the meaning of sentences is a part of macOS
  ([meaning-search.md](proposals/meaning-search.md)). `tests/knowledge_by_mac.py` makes a reference with the Mac's code; the same files give the same passages and the same hits here. The model gets the best
  passages with their numbers, and `finished()` puts file and page below the answer and names numbers and quotations that are in none of them. When nothing is found, no model is asked.
  From the first such question on, the chat is marked and never goes to another program. An assistant with documents searches only those. The page cannot name a file to open: the service gives the host the name
  of our own copy, after comparing it with its hash, and the host opens nothing but such a name in that one folder.
- **The check of a model file.** `service/doctor.py` says what is wrong with a GGUF file or a set of numbered parts, and what to do: cut off, missing, from
  another model, a kind the engine does not read, too large for this PC. It reads only the headers, with the Mac's `upstream/doctor.py`, looks into the one
  folder only and follows no link. The same check runs before a model is chosen. A good report is about the files; it does not say that the app may open the model.
- **Going online.** `service/online.py` is the one way to a site, for the download, the catalogue and cloud answers. Windows itself checks the certificate, before a word is sent: it fetches a root that is still missing on a
  new PC (from Microsoft, as for other programs) and follows what a company or a protection program has set up. Python alone knows only the roots that are there already. A certificate that is not accepted has a sentence and
  a line in the log of its own, and is never called a lost connection. The proxy of Windows is read anew for every request; a setup script for a proxy is not supported. Tried with a stand-in for Windows; `engines/window.ps1`
  removes the roots before the real download, and passed in window run 51712757087 (commit 58f28e5).
- **Looking things up, forms and tasks from a message.** One turn at a time, by the modules of the Mac app: [CHAT_AGENT.md](CHAT_AGENT.md). `service/webfetch.py` is the way to the weather service, Wikipedia and Crossref: Windows checks the certificate, the address that was looked at is the one that is used, no redirect is followed, and size and time have a limit.
  Pages are read by a second program, `DENBOX AI.exe --pages` (`host/PagesWindow.cs`), with a WebView2 profile of its own that is not kept. It takes commands from the service only, over its standard input, and opens nothing by itself.
  A yes is kept by `service/gate.py` for one step. The model's words cannot make one.
- **Finding models.** `service/hub.py` goes online only after the person has opened the catalogue: to huggingface.co over HTTPS, without an account, and it follows no
  redirect. It shows each GGUF variant of a repository as a choice of its own, with its exact revision, size and licence as the publisher states them. What comes back is checked like the words of a
  stranger. No test goes online.
- **Downloading** (what starts it, and which model, is in [ONBOARDING.md](ONBOARDING.md)). `service/download.py` gets a model after a press, or when a message is sent while there is none, by an address with its exact revision; size and SHA-256 are in the program.
  `service/pick.py` names the largest model for the memory, disk and processor of the PC, out of a list of three that answered on Windows (the run is in [ENGINES.md](ENGINES.md)). A graphics card changes nothing, because
  this engine does not use it. Without a press nothing is downloaded over a metered connection, nor after Cancel or after deleting the model. It goes on from the
  bytes that are here after a lost connection, a sleep and a restart, leaves 2 GB free, asks for one more press when Windows calls the connection metered, compares every byte, and lets the model give a test answer
  before it is used. It follows a redirect only over HTTPS and only to servers of huggingface.co and hf.co. One download at a time.
  In the checks `DENBOX_NO_NET` is set: then both refuse to go online, and on GitHub's machine a firewall rule holds the app's Python back as well.
- **Another AI program.** `service/servers.py` lets Ollama or LM Studio answer, if the person already runs one and has connected it. Only 127.0.0.1 and [::1] are possible, nothing is asked before
  Connect, and no redirect or proxy is used (`upstream/servers.py`). A key is kept by the Windows Credential Manager only. That program gets the question, the last messages, the notes and the
  instructions, and may keep them or pass them on; the page says so. Legal cases, Knowledge, what the agent read, chats with files and temporary chats are refused, once before the question is stored and
  once right before it is sent. Models that Ollama marks as running online are not offered. If the program does not answer, no other model answers instead. Tried with made-up servers only.
- **A cloud model.** `service/cloud.py` lets a model at Hugging Face Inference Providers answer, with the person's own token, as the Mac app does. The address, the request, the search for secrets and the list of
  chats that never go out are the Mac app's (`upstream/cloud.py`, `outgoing.py`, `redact.py`). It needs the consent in Preferences, a token, and a chosen model with the company that runs it, which the question names; and then a yes for every answer: `service/answers.py`
  builds the messages, the page shows them, and the yes carries a hash of the model and these very messages. If anything in them is different by then, the question is shown again. Right before the request the
  hash, the secrets, the chat and the consent are checked once more, from the history itself. The token goes to huggingface.co and router.huggingface.co only, and no redirect is followed. Different from the Mac
  app: the text of attached files is not in the first question, only on request; temporary chats are refused; and a consent never comes back with a backup, the spare copy or a damaged history that was read again. No other model answers instead, in
  either direction. Tried on a Mac with a made-up provider on the same computer, not on Windows and never with a real account.
- **The model behind a fence.** `service/guard.py` is the only way to run DENBOX AI's own engine: in an AppContainer without any capability, where Windows
  should refuse it the network and the person's files ([engine-fence.md](proposals/engine-fence.md)). On GitHub's server it refused a site on the internet, the look-up of a name, a program on the same PC, and every file
  that was tried; devices of a home network were not tried. The engine may start no other program. The small program beside it, `service/between.py`, may, because it starts the engine; what it starts is in the same
  container. If Windows does not allow the container, nothing is started. The model file gets
  one more entry in its rights while it is open. The old list is written down first, so the entry is also taken back after a crash. That record counts only on this PC and for this user,
  can only take away our own entry, and is in no backup. What comes out of the
  container is checked and limited like the words of a stranger.
- **Answers.** `service/answers.py` asks one question at a time. The text so far is saved every second, so a crash or Stop leaves it, marked as unfinished. The
  model stays loaded after it (`service/loaded.py`), so only the first question waits. It goes after five minutes without a question, when less than a sixteenth of the memory is free,
  before another model, before the PC sleeps, when a temporary chat is left, before a restore or removal, and at the end. Until then its file is held and its rights stay on record.
  The files that were attached last go along with every later question in the last eight messages, read again from our own copies and in the same place, so that the engine can use what it has read before.
  When there is too little room, the oldest question goes first; the newest one and its answer only lose their middle. A line below the answer says what the model did not get.
- **Which model answers.** `service/routes.py` decides it for every message, in the order of the Mac: the model for this message only, for its project, for all projects, the usual one. The page shows
  the result before anything is sent, and a question is held back when another model would answer than the one shown. On Windows a chosen model is often missing, because the choice came with a backup of a
  Mac. The usual model then answers, and a remark below the answer names both; no model gets that remark to read. When the usual model is in another program, nothing is sent.
- **No answers from legal cases.** They can be read, not asked. `documents()` in `service/answers.py` refuses them, so that no model answers as if it had read the case. Knowledge finds by words only.
  A legal case from a Mac can be read. `tests/test_chats.py` holds this, on a history that the code of the Mac app has written (`tests/chats_by_mac.py`).
- **Temporary chats** are not saved by the app, also not half an answer: the database gets a random mark in the place of the words
  (`service/private.py`). `tests/test_answers.py` searches every file of the data folder for them. In the real window they were in no file that could be read, either; some files of WebView2 are locked while the
  window is open and could not be searched. Windows may still put memory into its page file or its file for hibernation, and WebView2 may leave a file with parts of its memory after a crash.
- **After a crash** of the service the host starts it again, three times in five minutes at most, and the page tells the person. A page that crashes is loaded again, three times in a minute
  at most, with what was typed; then a button offers a new chat, because the open one may be the cause. The menu of the right mouse button has nothing but the entries for text, so nobody reloads the page by accident. `host/Reports.cs` asks Windows to make no report of a crash, for the app and for all it starts; SECURITY.md says what stays.
- **Clean end.** On closing, the host closes the service's input; the service saves and ends. If the host is killed, Windows
  closes its Job Object and ends the service. A Job Object is about lifetime. It is **not** a sandbox for files or network.
- **One copy.** An open file in the data folder marks it as taken. A second start tells the first copy to show its window, through a
  Windows event that carries no data, and ends. The folder with the chats is open only to its owner, Windows and administrators. That needs a disk that keeps rights. FAT and exFAT, as on most USB sticks, do
  not: then, or when Windows refuses the change, the page tells the person at every start (`Keeps` in `host/OneCopy.cs`). This message has not been tried on Windows yet, and never with such a disk.
- **A spare copy.** At every clean end the service copies the history to `history.spare.db` (`service/spare.py`). If the history is
  missing or damaged at the next start, the chats come back from it, the person is told, and the damaged file is kept. Deleting
  something for good deletes the copy first, and temporary chats never get into it. The copy is on the same disk, so it does not replace a backup.
- **Backup and restore** (`service/backup.py`). A backup is one .zip in the format of the Mac app, so each app can restore those of the
  other. Only named places get into it, never the Credential Manager, a temporary chat or a model. It is not encrypted, and the person
  is told so. A restore first checks the whole archive, unpacks it beside the data in use, and tries to open its chats. Only after the yes it closes
  the chats, moves the present data to `data\Backups\`, puts the backup in its place, and has the page load again. What was agreed to is
  written down before the first file moves, so a start after a stop goes on with it. If a file cannot be moved, everything goes back.
  What was unpacked and never agreed to is removed at the next start; nothing is ever taken from there. Windows removes no open file, so every database that may be damaged or from
  somebody else is opened with `spare.opened()`, which really closes it, also after an error. On the Mac the tests look for files that are still open at each such removal.
- **A history from somewhere else** (`service/door.py`). A backup can be made up, and its history is read by the ordinary service, not in a container. So before a restore, every name of a file in it must have
  the exact form of our own names, and every table, index and trigger in it must be one that a version of the app has made, word for word (`service/parts.py`; the same for the documents of Knowledge and for legal cases). Otherwise the backup is refused, and nothing is changed. **Whoever adds a table or a column adds it to that list**, or people could not restore their own backups; a test holds this for all three databases. A new backup is written with the same parts, on a copy, so that the app always takes back what it has made; what this version does not know is left out and named, and a row that does not fit stops the backup with a sentence. The trial then builds all that a start
  builds. A backup with a folder `.git` is refused, too, and what the history says about where a text came from is forgotten, so no restored chat goes to a connected program. The same holds for a chat from an imported file. Every start puts the same right in the history that is there, without refusing: a wrong name becomes one of
  a file that is missing. A text that is too long for one line to the host is shown cut, and says so; a block of code or a formula that is open there is closed. When the page sends such a text back, to ask again or to save an answer as a file, the service puts back what was cut off. `tests/test_door.py`, `test_door_kept.py` and `test_door_long.py` hold this.
- **What a restore leaves out.** A file whose name Windows cannot have (`? * < > " |`), or whose path through its folders is too long, is left out and named before the person says yes. Any other name that is not
  allowed still refuses the whole backup, and the message names it. Documents without the database that lists them go to `cases\aside` or `knowledge\aside`; originals are read-only again, and those of Knowledge get the mark of the internet.
- **Removing data.** The person ticks what goes: chats, data that restores have set aside, the log. Only those names in the data folder
  move to the Recycle Bin, and a link is left alone. `webview\` stays, because it is in use while the app runs.
- **The report** of the page Diagnostics (`service/health.py`) holds only what that file writes: numbers, parts of the PC, and lines of the
  log in one of the forms listed under `KNOWN`. A new line in the log is added there, too; a test looks for it.
- **While a backup is made or checked** the app goes on: a thread of its own does it, one at a time, and `host/adapter.js` shows how far it is, with a
  button to cancel. Other clicks wait only for the first moment, in which the chats are copied. The backup holds the chats as they were then; it says how many files were
  removed meanwhile. The chats of a backup are tried by a short second Python process. If the app is closed in the middle, the next start says that there is no backup.
- **What is given out** is made by `package.ps1`: an installer and a portable ZIP of the same files, with their hashes in `SHA256SUMS.txt`. The build stops when one of our files
  names the machine or the folder it was built in. The installer (`installer/DENBOX.iss`, made with Inno Setup) works for one person, in `%LOCALAPPDATA%\Programs\DENBOX AI`, and never asks for an administrator.
  It asks an open app to close with `DENBOX AI.exe --close`, so that typed text is saved, and removes the older files before it writes the new ones. Uninstalling runs `service/leave.py`: it takes back what
  the app has changed in Windows for this person. Chats, models and saved keys go only after a Yes. Both forms use the same data folder. Neither is signed, and Windows warns about that. The check that uses both as an ordinary user, `installer/check.ps1`, passed on GitHub's Windows Server 2025; neither has been tried on an ordinary PC.
- **No workflow publishes anything.** A person makes a release by hand, from the files of a `package` run that passed. `package.ps1` refuses an app without the engine or `TERMS.txt`, with runtime files of
  Microsoft, or with an engine that has that runtime's code inside. Nothing in it publishes.
- **Data** is in `%LOCALAPPDATA%\DENBOX AI`: `data\` (chats), `webview\`, and `host.log`, which holds no chat text. The app's own
  code sends no crash report and no usage data. WebView2 is a program of Microsoft with rules of its own. The app switches SmartScreen off and has crash files kept on the PC
  (`IsReputationCheckingRequired`, `IsCustomCrashReportingEnabled`). For the rest there is no switch for an app: Microsoft writes that WebView2 always collects required diagnostic data, and optional data by the
  setting *Diagnostic data* of Windows ([Data and privacy in WebView2](https://learn.microsoft.com/en-us/microsoft-edge/webview2/concepts/data-privacy), read on 2026-12-23). During a start without a network, and in the
  first seconds of one with it, the check on GitHub's server saw no connection to another computer. That is a look at a moment, no proof that nothing is ever sent.

## Shared files and Windows

The files in `upstream/` run as they are. `tests/test_shared.py` gives them the same chats, settings and 0.16.0 data as the Mac app's
own tests, and checks that nothing that ships imports a module of macOS or Unix. What differs has one place on this side:

| The shared files expect | On Windows |
|---|---|
| A window with `webkit.messageHandlers` | `host/adapter.js` and `host/MainWindow.cs` |
| The macOS clipboard | `host/MainWindow.cs` |
| Sentences about "this Mac" for errors, and files that can be deleted while open | `service/windows.py` |
| An unreadable `history.db` that can be moved while the store still has it open | `store()` in `service/windows.py`. Proposed to the Mac project: [store-open-files.patch](proposals/store-open-files.patch) |
| The macOS Keychain (`extend.py`) | `service/vault.py`, on the Credential Manager. `service/servers.py` keeps the keys for Ollama and LM Studio there, and `service/cloud.py` the token for Hugging Face |
| `/bin/cp` for attachments above 50 MB (`store.py`) | Never reached: files can be up to 50 MB on Windows. Proposed to the Mac project: [store-large-files.patch](proposals/store-large-files.patch) |
| The helper for other apps, on macOS Accessibility (`control.py`) | Not called. `host/DesktopTarget.cs` and `host/CompControl.cs` do that with UI Automation: [COMPCONTROL.md](COMPCONTROL.md) |
| The macOS sandbox and process groups (`agent.py`) | Not called. The agent needs its own Windows design |

Stored data keeps the words of the Mac app, also "Stayed on this Mac", because the store finds its own remarks by them.

`words.json` replaces the sentences of the page that are wrong on Windows, after the page was checked.

The page listens for the Mac's Command key. `host/adapter.js` turns Ctrl with N, Shift+N, F, K, B, comma or Enter into that, and F1 into Help; all other keys stay as Windows has them.
`words.json` shows these names, and no key where Windows has none. The Mac's keys for its code workspace and for stopping its agent follow with those parts.

Open: sentences with "your Mac", "This Mac" or macOS in parts that are not built here (W32), and window sizes and scaling.
