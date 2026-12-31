# Files from the Mac app

`upstream/` holds files of [DENBOX AI for Mac](https://github.com/OpenIteration/DENBOX-AI), byte for byte, from the commit in
[UPSTREAM.json](../UPSTREAM.json). Their code is MIT licensed (`upstream/LICENSE`). **The artwork of Denbo inside them is not:** all rights reserved, and only unchanged
copies of DENBOX AI, its source code and its website may be passed on with it ([ARTWORK-LICENSE.md](../upstream/docs/ARTWORK-LICENSE.md)). The libraries among them keep their own licences
(`upstream/THIRD_PARTY_NOTICES.md`, texts in `upstream/vendor/`).

The app's icon, `host/app.ico`, shows Denbo too, and the same holds for it. The picture beside the name in the page is the icon in `upstream/`, the same as on the Mac.

| Files | Why they are here |
|---|---|
| `studio.html`, `workspace.css`, the `.js` files, `help.json`, the icon, `vendor/` | The page people see |
| `bundle.py` | Builds the page. The result must have the SHA-256 in `page_sha256`, which is the page the Mac app shows |
| `store.py`, `characters.py`, `agent.py` | Chats, settings and characters. Only the wording of agent reports is used from `agent.py`; its macOS parts are not called |
| `linked*.py`, `linked.js` | Projects with linked documents (Make something). `service/linkedwin.py` brings them the text of files and the replies of the model |
| `scene.js`, `scene/`, `scene_store.py` | The 3D workspace and its movements: its page, whose parts `bundle.py` packs together, and its place in the database. `service/scenewin.py` calls the store, and the host opens the windows for files |
| `flow.js`, `flow.css` | The movement of the page itself |
| `turn.js`, `netuse.js`, `flight.js`, `safe.js`, `rest.js`, `rest.css`, `compcontrol.js` | The parts of the chat agent in the page: questions in a message, the sign of the internet, flight mode, the Secure Folder, “Do the rest” |
| `extension/` | The extension DENBOX Tab for Chrome and Edge, the same as for the Mac. `service/tabwin.py` copies it into the data folder when a browser is allowed |
| `outgoing.py`, `cloud.py`, `servers.py`, `redact.py`, `resolve.py` | What may leave the PC, how the answers of other programs are read, and which words look like keys |
| `rescue.py` | Reads the projects out of a damaged history for `service/spare.py`. Its reader of single pages is for the Mac only |
| `docs/ARTWORK-LICENSE.md`, `licences/texts/katex/` | The licences of Denbo's artwork and of the fonts for formulas, which are both in the page |
| `shared/fixtures/`, `tests/made_by_0.16.0.json` | Test data that both apps must pass |
| The other files of `tests/` | The Mac's own tests of the modules for buying, orders, the shared tab, scores and news, with their made-up shops and pages. `tests/test_mac.py` and `tests/test_mac_pages.py` run them on the copies in `service/`, and `tests/talks.py` has whole conversations with the same shops |

Some modules of the Mac's service run here unchanged, too. They are in `service/`, because that is what the app is made of, and `tests/copies.json` has their SHA-256. `service/macparts.py` puts in what is different on Windows when it loads them.
Two have another name here, because ours had it first: the Mac's `online.py` is `offline.py`, and its `orders.py`, which answers from the record of orders, is `ownorders.py`. `host/page.js` is the Mac's `browser/page.js`.
`tab/Program.cs` is written new for Windows. It does what `tab/main.swift` of the Mac app does, by the protocol in the Mac's `docs/TAB_SHARING.md`. When that changes there, it has to change here.
`service/ledger.py` (what became of every step that matters) and `service/nearby.py` (what is known when a message comes) are newer than the commit in `tools/import_mac.py`: they were taken from the Mac's `1ace37ee`, which is not published. The next import needs a commit that has both. `service/ledgerwin.py` and `service/nearwin.py` hold what is different on Windows.
`service/skydive.py` stays at the one of 0.22.0: the newer one has steps that the host here cannot do yet.

Not taken: Swift programs, Mac packaging, built files, models, and every part that needs macOS or MLX. The published package
records in `vendor/*.npm` are left out too, because they list the mail addresses of strangers.

## Rules

- Nobody edits `upstream/`. `python tools/upstream.py check` fails if a file differs, is missing or was added.
- Two answers come from a module and not from a model: the record of orders (`ownorders.py`), and sums, conversions, the day and the time (`calc.py`, by `worked()` in `service/turnwin.py`).
- Windows code goes in the other folders. If a shared file has to change, the change is proposed to the Mac project and comes back
  with the next import.
- Nothing goes from here into the Mac project by itself.

## Where Windows is ahead of these files

Corrected here around the files of `upstream/`, until an import brings the same from the Mac app. Then compare, and take ours out where theirs does it.

| What | Where |
|---|---|
| Every passage of a table in Knowledge begins with its first row; the fields of a PDF form are read | `passages()` in `service/knowledge.py`, `service/office.py`, `filled()` in `service/reader.py` |
| Attached files count beside the passages when the numbers of an answer are looked at, and `\[1\]` counts as a source | `finished()` in `service/knowledge.py` |
| A page whose address stands in the message is opened before a search, and a message that names another page begins a new question | `asked_first()` in `service/macparts.py`, `elsewhere()` in `service/turnwin.py` |
| The number of a removed document, or of a message with files after the history was lost, is not given again | `last()` in `service/knowledge.py`, `open()` in `service/denbox_service.py` |
| Later questions get the attached files whole and the end of the last answer. A cloud model still gets what `outgoing.py` sends: 1,200 characters of a question and 3,000 of an answer | `earlier()`, `less()` and `ends()` in `service/answers.py` |
| A short notice stays long enough to be read | `window.receive` in `host/adapter.js` |
| Results of a legal case from versions of the Mac app before 0.17.0 carry its warning, after a restore, an import and the start with a copied history | `distrust()` in `service/door.py`, `act()` in `service/chatfiles.py`. The store's own `distrust()` is switched off in `service/windows.py` |
| A chat out of a damaged history is held until the person allows it, as on the Mac | `gathered()` in `service/spare.py`, `stays()` in `service/servers.py`, `held()` in `service/chatfiles.py` |

## Taking a newer commit

1. Run `python tools/import_mac.py <folder of the Mac repository> <commit>`. It takes the files of `upstream/`, the copies in `service/` with their SHA-256 and `host/page.js`, writes the commit down, and lists what changed. It only reads that repository. New files go into `NEW` in it first.
2. Read the changes: new imports, new files a program loads, new messages of the page (`contracts/bridge.json`), changes to stored data,
   new licences.
3. The commit must be on GitHub. An import from a commit that no branch of the GitHub repository has, as far as the folder knows from its last fetch, records
   `"published": false` in `UPSTREAM.json`, and `package.ps1` then stops.
4. `python tools/page.py <a new file>` says which words of the page are found more or less often than `words.json` expects. Look at each new place before you change the number.
5. Run all checks, on Windows too, and commit the import by itself.
