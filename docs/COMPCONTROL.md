# DENBOX CompControl on Windows

Write a task for another program into the message box, such as “Multiply 24 by 7 in Calculator”. A small panel opens in that message: look at the task, choose the window and the model, press Start. A model of DENBOX AI works in that one window, step by step, and you agree first. The button of 0.3.0 is gone.

**It was tried only on GitHub's Windows Server 2025, and on no PC that people use.** What happened there is under [What was tried](#what-was-tried). What the Mac app can do, and how it did with a real model, is in the Mac
project's own `docs/COMPCONTROL.md`; those results say nothing about Windows.

## Using it

1. Write the task and name the program. If DENBOX AI is not sure that you want something done there, the model of the chat is asked. “Computer use: …” before the task always opens the panel. Nothing starts by itself. When the task has ended, the message says how.
2. Choose the **window**. Another **model** can be taken for this one task; the usual one stays as it is.
3. If the model was not tested, choose **Test this model**: twelve made-up tasks, all of which have to be right. Nothing on the PC is read or pressed by it.
4. **Start.** If the task itself says no, such as “don’t send it”, or it is not clear what its “don’t” covers, nothing starts: write it in other words, or press **Start it as written**. DENBOX AI reads the window and shows the steps. One yes covers the plain ones in that list, in their order and once each. Sending, deleting, saving, buying, links, controls without a name or with a name that is there twice, and fields that already hold text ask by themselves, always. DENBOX AI knows such steps by their names: a button with a name it does not know, such as “Convert”, counts as plain, so read the list. The yes ends when a step fails, when you pause, and when anything else is done in between.
5. **Pause**, **Take over** (pauses and brings the window to the front for you) and **Stop** stay in sight. Ctrl+Alt+F10 stops it while the other program is in front; it is taken only during a task, and when another program has it, the panel names no keys.
6. At the end: what the model says, what was checked in the window, and what is not certain.

## Which model

Only a model that DENBOX AI runs itself, and only when it passed the test on this PC. The record belongs to exactly this model, its file, the engine and its settings, the rules, the test and the PC. The size of the context is not
part of it. A model without the record says so and does not start, and no other one is loaded instead. Models in the cloud, in Ollama or in LM Studio cannot be used here: what a window shows does not leave the app.
The tasks are new each time, so a model can pass once and fail another time. On GitHub's Windows Server 2025, Qwen3 4B passed 14 of 17 tests and Qwen3 1.7B 1 of 12; Qwen3 0.6B was not tried. So use it
with Qwen3 4B, which needs a PC with about 12 GB of memory. A model that passes after several tries was lucky: a pass is no promise, and what protects you is that you read the steps before you say yes. One answer of that model took 6 to 11 seconds there, on 4 processor threads.

## How one step is done

1. The host makes the session and knows the window. The page has only a key for it, and the service only its name.
2. `host/DesktopTarget.cs` reads the window with UI Automation, as screen readers do, on a thread of its own. If the program does not answer within 12 seconds, that thread is given up and the window of DENBOX AI goes on.
3. The model answers with one JSON object, held to a schema by the engine and checked again by `service/skydive.py`. Broken JSON, a key twice, two commands, unknown words or fields, wrong types and numbers that are not there are
   refused. Nothing is put right by guessing.
4. `service/compcontrol.py` asks the person. The host sees the question and the answer itself and keeps what the yes covers. A step without a yes that names the same control, kind, window and text is refused there, whatever the service or the page says.
5. The host reads the control again: the same program with the same start, the same window, control, kind, name and content, switched on, visible, and not behind a dialog. If anything differs, nothing is done.
   The plain text box with several lines of older programs cannot be filled through UI Automation. There, and only there, the text goes to the box by message, as from an input method.
6. The step is sent once. Stop, Pause and a program that hangs cannot be overtaken: one switch decides whether it was sent or called off.
7. The window is read again. The result is **verified**, **failed** or **uncertain**, and an uncertain step is not repeated by itself.

Locking the PC, sleep, closing the window, a new page and the end of the service all end the task. The record of the steps stays in the panel and names controls, never what was typed; nothing of the window is saved, and nothing of it gets into a chat.

**Never available:** a mouse or keyboard that is imitated, a shell or script, starting programs, DENBOX AI itself, programs that run as administrator, the secure screen of Windows, browsers, terminals, tools for code, File Explorer and the Start menu,
settings and system tools, remote control, passwords, finance, other AI apps, and fields for passwords, codes and cards. Where a window asks for a card, none of its fields is read or filled in. A button that shows other words than its name says is written with both, and is always asked about by itself (new in 0.5.0, not run on Windows yet). A program is known by its file name and by what the file says about itself, so an unknown one of these kinds can still be in the list.

## What comes from MiniSkydive

[MiniSkydive](https://github.com/MiG-NJU/MiniSkydive), commit `534249bbfd4bccb3e56d906384c21806aca17037`, Apache License 2.0. The text and the list of changes: [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md).
`service/skydive.py` and `service/labels.py` are the files of the Mac app, byte for byte. `tests/test_compcontrol.py` holds their SHA-256 and the commit they came with, so a change on one side only is noticed. A fault is mended there first.

| Part of MiniSkydive | Here |
|---|---|
| The JSON command with a verb, the grid from 0 to 1000, plan, one step at a time and the second look, the bounded context | **Adapted** in `service/skydive.py`, as on the Mac |
| Session, pause, stop, model client | **DENBOX's own**: `service/compcontrol.py`, `host/CompControl.cs`, the engine in its container |
| `actions/windows_executor.py`: mouse and keys by `SendInput`, pictures of the screen, opening programs | **Not taken.** Controls are named and used through UI Automation, and an older text box is filled by message |
| `windows/miniskydive_win.py`: a window of its own | **Not taken.** The panel is in the page |
| Shell tool, servers, history of screens, drawing on the screen, acting on half-heard words, Android, Linux, the games | **Left out** |

## Not there yet

| | Why |
|---|---|
| Speaking a task, and hearing the result | DENBOX AI for Windows has no microphone and no voice yet. The words that open the panel are understood only when they are written |
| Pointing at something that only a picture shows | It needs a model that can see, and none of the three can; and nothing here takes a picture of a window. The checks for such places are in `service/skydive.py`, unused |
| Pausing when you use the other program yourself | Windows tells this only to programs that watch every key and click, and this app does not. What you change is still noticed: the control or its content is no longer the same, and nothing is done |
| Pages that WebView2 draws inside a program | They belong to another process, so they are not read. The panel then says that there is more in the window than is shown |
| Dragging, drawing, shortcuts, and controls that a program does not describe to screen readers | No way without imitating the mouse and the keyboard |

## Files

| File | What it does |
|---|---|
| `host/adapter.js` | the panel in the message, only for Windows; `upstream/` is unchanged |
| `service/orders.py` | whether a message is such a task, by its words and the names of the open programs |
| `host/CompControl.cs` | the session on the side of the host: answers of the person, what a yes covers, Stop, lock, sleep |
| `host/DesktopTarget.cs` | which windows can be chosen, reading, one step, looking again |
| `service/ledger.py`, `service/ledgerwin.py` | the record on the disk of what became of each step. A step stands in it before the host gets it. If it cannot be written down, the step is not done. What the window did not show, and what was under way when the app ended, is unknown there and never “done” |
| `service/compcontrol.py` | the session in the service: model, states, questions, record, result |
| `service/skydive.py`, `service/labels.py` | the command language, and which names always ask |
| `service/comptest.py` | the test of twelve tasks |
| `contracts/bridge.json` | `compControl`, `compPlan`, `compStop` from the page; `compResult` from the host only |

## Building and trying it

`./build.ps1` builds it like the rest, see [CONTRIBUTING.md](../CONTRIBUTING.md). Without Windows, `python tests/test_compcontrol.py` runs whole sessions with made-up windows, and the panel with Node.
On Windows, `check.ps1` also runs `tests/host/Comp.cs`: the rules of the host with made-up windows, Notepad with a file of the test, the calculator, and the panel in the real window. The workflow `commands`, only by hand, gives the
two larger models the test and lets Qwen3 4B work in the real calculator and Notepad (`tests/host/Desk.cs`).

## What was tried

**With 0.4.0**, run 52929600122: started from ordinary messages in the real window, Qwen3 4B passed the test in the panel. In the calculator it worked out 24 times 7 and 96 divided by 8, and the calculator showed 168 and 12. For 350 plus 275 it made no whole
plan again, nothing was pressed, and the message said so. It typed three words into Notepad after a yes. It asked after 5 to 30 seconds. Stop and Ctrl+Alt+F10 ended a task before anything was pressed. The test itself was given twice more to each of the two larger models: Qwen3 1.7B failed both, Qwen3 4B passed one
and failed the other at its ninth task. So the 4B model passes often, not always, and the panel lets you take the test again.

The runs below are those of 0.3.0. On GitHub's Windows Server 2025, a rented machine without a graphics card, as an ordinary user and without a network:

- **The test of models**, runs 52869178250, 52871591613, 52873418855 and 52875386422: the numbers are under [Which model](#which-model). The app starts no task with a model that failed; the test can be taken again.
- **Real tasks with Qwen3 4B in the real window**, runs 52871591613 and 52873418855: the model was chosen as a file and passed the test in the panel. In the calculator it worked out 24 times 7 twice and 96 divided by 8 once. For 350 plus 275 it made no whole
  plan, so nothing was pressed, and the panel said so. It typed three words into Notepad twice, and nothing was saved. Each time it asked first. One sum took 36 to 67 seconds, the text 30 to 45.
- **Stop** and **Ctrl+Alt+F10**, the latter while Notepad was in front, ended a task while the model was planning, after 0.6 to 1.1 seconds, and nothing was pressed.
- **The rules of the host**, run 52873493355: no step after Stop or without the right yes, a control with another name is left alone, a window that was closed ends the task, and a program that hangs (made up) leaves the window of DENBOX AI alone.

In the fourth run the model failed the test in the panel, so no task could start. In the second one the calculator showed the right sum and the panel still said “Not done”, because the record of a step did not say what the window showed after it. Now it does. The sentence at the end comes from the model and can be
clumsy: once it was only “Running History”, a word of the calculator. So look at the window itself.

**Not tried:** Windows 11 or 10 and a PC that people use; the calculator and Notepad of Windows 11, which are built in another way; large or crowded windows; a program that really hangs (a made-up one was); locking and sleep during a
task; Narrator, a contrast theme, and two screens with different scalings.
