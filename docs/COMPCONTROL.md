# DENBOX CompControl on Windows

**Computer use**, below the message box, opens a small panel: write what is to be done, choose the window and the model, press Start. A model of DENBOX AI works in that one window, step by step, and you agree first.

**It has never run on Windows.** The parts in Python and the panel were tested on a Mac with made-up windows and a stand-in for the model. The part in C# was written there too, where nothing could compile it. It is in no
published version. What the Mac app can do, and how it did with a real model, is in the Mac project's own `docs/COMPCONTROL.md`; those results say nothing about Windows.

## Using it

1. Choose **Computer use**, or write it in the message box: “Computer use, multiply 24 by 7 in Calculator” opens the panel with that task. Nothing starts by itself.
2. Choose the **window**. Another **model** can be taken for this one task; the usual one stays as it is.
3. If the model was not tested, choose **Test this model**: twelve made-up tasks, all of which have to be right. Nothing on the PC is read or pressed by it.
4. **Start.** DENBOX AI reads the window and shows the steps. One yes covers the plain ones in that list, in their order and once each. Sending, deleting, saving, buying, links, controls without a name or with a name that is there twice, and fields that already hold text ask by themselves, always. DENBOX AI knows such steps by their names: a button with a name it does not know, such as “Convert”, counts as plain, so read the list. The yes ends when a step fails, when you pause, and when anything else is done in between.
5. **Pause**, **Take over** (pauses and brings the window to the front for you) and **Stop** stay in sight. Ctrl+Alt+F10 stops it while the other program is in front; it is taken only during a task, and when another program has it, the panel names no keys.
6. At the end: what the model says, what was checked in the window, and what is not certain.

## Which model

Only a model that DENBOX AI runs itself, and only when it passed the test on this PC. The record belongs to exactly this model, its file, the engine and its settings, the rules, the test and the PC. The size of the context is not
part of it. A model without the record says so and does not start, and no other one is loaded instead. Models in the cloud, in Ollama or in LM Studio cannot be used here: what a window shows does not leave the app.
No model has taken this test on Windows yet, so nobody knows whether one of the three passes it.

## How one step is done

1. The host makes the session and knows the window. The page has only a key for it, and the service only its name.
2. `host/DesktopTarget.cs` reads the window with UI Automation, as screen readers do, on a thread of its own. If the program does not answer within 12 seconds, that thread is given up and the window of DENBOX AI goes on.
3. The model answers with one JSON object, held to a schema by the engine and checked again by `service/skydive.py`. Broken JSON, a key twice, two commands, unknown words or fields, wrong types and numbers that are not there are
   refused. Nothing is put right by guessing.
4. `service/compcontrol.py` asks the person. The host sees the question and the answer itself and keeps what the yes covers. A step without a yes that names the same control, kind, window and text is refused there, whatever the service or the page says.
5. The host reads the control again: the same program with the same start, the same window, control, kind, name and content, switched on, visible, and not behind a dialog. If anything differs, nothing is done.
6. The step is sent once. Stop, Pause and a program that hangs cannot be overtaken: one switch decides whether it was sent or called off.
7. The window is read again. The result is **verified**, **failed** or **uncertain**, and an uncertain step is not repeated by itself.

Locking the PC, sleep, closing the window, a new page and the end of the service all end the task. The record of the steps stays in the panel and names controls, never what was typed; nothing of the window is saved, and nothing of it gets into a chat.

**Never available:** a mouse or keyboard that is imitated, a shell or script, starting programs, DENBOX AI itself, programs that run as administrator, the secure screen of Windows, browsers, terminals, tools for code, File Explorer and the Start menu,
settings and system tools, remote control, passwords, finance, other AI apps, and fields for passwords. A program is known by its file name and by what the file says about itself, so an unknown one of these kinds can still be in the list.

## What comes from MiniSkydive

[MiniSkydive](https://github.com/MiG-NJU/MiniSkydive), commit `534249bbfd4bccb3e56d906384c21806aca17037`, Apache License 2.0. The text and the list of changes: [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md).
`service/skydive.py` and `service/labels.py` are the files of the Mac app, byte for byte. `tests/test_compcontrol.py` holds their SHA-256 and the commit they came with, so a change on one side only is noticed. A fault is mended there first.

| Part of MiniSkydive | Here |
|---|---|
| The JSON command with a verb, the grid from 0 to 1000, plan, one step at a time and the second look, the bounded context | **Adapted** in `service/skydive.py`, as on the Mac |
| Session, pause, stop, model client | **DENBOX's own**: `service/compcontrol.py`, `host/CompControl.cs`, the engine in its container |
| `actions/windows_executor.py`: mouse and keys by `SendInput`, pictures of the screen, opening programs | **Not taken.** Controls are named and used through UI Automation |
| `windows/miniskydive_win.py`: a window of its own | **Not taken.** The panel is in the page |
| Shell tool, servers, history of screens, drawing on the screen, acting on half-heard words, Android, Linux, the games | **Left out** |

## Not there yet

| | Why |
|---|---|
| Speaking a task, and hearing the result | DENBOX AI for Windows has no microphone and no voice yet. The words that open the panel are understood only when they are written |
| Pointing at something that only a picture shows | It needs a model that can see, and none of the three can; and nothing here takes a picture of a window. The checks for such places are in `service/skydive.py`, unused |
| Pausing when you use the other program yourself | Windows tells this only to programs that watch every key and click, and this app does not. What you change is still noticed: the control or its content is no longer the same, and nothing is done |
| Dragging, drawing, shortcuts, and controls that a program does not describe to screen readers | No way without imitating the mouse and the keyboard |

## Files

| File | What it does |
|---|---|
| `host/adapter.js` | the button and the panel, only for Windows; `upstream/` is unchanged |
| `host/CompControl.cs` | the session on the side of the host: answers of the person, what a yes covers, Stop, lock, sleep |
| `host/DesktopTarget.cs` | which windows can be chosen, reading, one step, looking again |
| `service/compcontrol.py` | the session in the service: model, states, questions, record, result |
| `service/skydive.py`, `service/labels.py` | the command language, and which names always ask |
| `service/comptest.py` | the test of twelve tasks |
| `contracts/bridge.json` | `compControl`, `compPlan`, `compStop` from the page; `compResult` from the host only |

## Building and trying it

`./build.ps1` builds it like the rest, see [CONTRIBUTING.md](../CONTRIBUTING.md). Without Windows, `python tests/test_compcontrol.py` runs whole sessions with made-up windows, and the panel with Node.
On Windows, `check.ps1` also runs `tests/host/Comp.cs`: the rules of the host with made-up windows, Notepad with a file of the test, and the panel in the real window.

The first tries on Windows should be: does it compile; does Notepad take a text and Calculator a sum; does a program that hangs leave the window of DENBOX AI alone; do Stop, Ctrl+Alt+F10, locking and sleep end a task in the middle of a
step; does a real model pass the test, and how long does one step take on a processor; Narrator, a contrast theme, and two screens with different scalings.
