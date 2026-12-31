# How DENBOX sees a game and presses its keys (Windows)

The host watches **one** window that the person approved and presses **only** the keys of a short permission, the lease. It reads no memory of the game, puts nothing into it and never asks for more
rights. It sees what the window shows, and it sends ordinary input with a mark of its own (31 bits: Windows hands on no more of an event of the mouse). It never tries to look like a person, and where a
game or Windows refuses, it stops.
The messages are the ones of DENBOX Game on the Mac: `service/gamewire.py` is the same file, and the page of the Mac app about it describes every field.

**What was tried, and what was not.** Everything below ran on GitHub's Windows Server 2025, which has a screen but no graphics card, with test windows of our own and made input that plays the person
(`tests/game.ps1`, 31 December 2026). It was **not** tried with a commercial game, a real keyboard or mouse, a graphics card, Windows 10 or 11, a game that has the screen to itself, several screens, HDR,
a screen that is really locked, exchanged mouse buttons, or a program that runs as administrator beside an app that does not.

| What was measured there | How often | Median | 99 of 100 | Longest |
|---|---|---|---|---|
| The person stops (key, mouse, click, wheel, stop keys, the button), until our last key is up | 512 | 1.0 ms | 24 ms | 31 ms |
| Another window comes to the front | 469 | 5.2 ms | 15 ms | 40 ms |
| All interruptions that were measured, these two among them | 1,399 | 1.4 ms | 22 ms | 40 ms |
| The host is ended by force | 25 | 13 ms | 15 ms | 15 ms |
| The host is stopped in the middle; the second process waits a second before it acts | 10 | 1,053 ms | 1,079 ms | 1,079 ms |
| Age of a picture when it is seen, Windows.Graphics.Capture, some 30 in a second | 59 | 36 ms | 65 ms | 65 ms |
| Age of a picture when it is seen, PrintWindow, some 20 in a second | 37 | 55 ms | 88 ms | 88 ms |

There were 1,100 random interruptions and 400 more in which another window came to the front, and afterwards no key was down. "The screen is locked" was only said to the host there, and the service that
goes silent was made up.

**A press can still reach a window that nobody approved.** In two such runs another window came to the front 938 times. 24 presses and movements of ours were held back at the last moment, and **one press
got through**; every key was up again within 18 ms of the change in that run. The check in `tests/game.ps1` allows none, so it fails now and then, and that is left so.

## The parts

| File | What it does |
|---|---|
| `service/gamewish.py`, `service/gameroom.py` | what a message wants of a game, the card, the line while it plays, and the way back; the files of the Mac app ([CHAT_AGENT.md](CHAT_AGENT.md)) |
| `host/games.js` | their part of the page |
| `service/gamewin.py` | the service's end: gives `gamewire.py` a link, and opens the pictures |
| `host/GamePlay.cs` | takes the lines of the service and answers them; one link at a time |
| `host/GameHands.cs` | the lease, the watchdog on a thread of its own, and the second process |
| `host/GameWindow.cs` | the window, sending, the ear for the person, and the banner |
| `host/GameCapture.cs`, `host/GameEyes.cs` | pictures of the window, text in them, and the ring in memory |

The service asks with a step `gameStep`, which the page never gets, and hears `gameSaid`. Both stand in `contracts/bridge.json` and are checked at both ends.
`DENBOX AI.exe --game-release` is the second process. The host starts it before the first key and gives it three handles. It lets go of the keys if the host ends or stands still for a second.

## What is different from the Mac

- **Two ways to send, and only one is switched on.** `app` gives a key to the approved window alone, as a message to it (`WM_KEYDOWN`, `WM_KEYUP`). No other window can get it, but games that do not look
  at messages do not react, and nothing of the mouse goes this way: a lease with a button or a movement is refused as `shared`. `session` is the stream that all programs share (`SendInput`), and Windows
  gives it to the window that is in front when it arrives. That one is **switched off** and refused as `barred`; only the checks switch it on, to count it ([why](#a-press-and-another-window)).
  Both need the approved window in front. When another one comes there the lease is over and every key is let go.
- **No permissions.** Windows asks nobody before a program sees a window or sends a key, so `access`, `listen` and `screen` are always true.
- **Rights.** A program that runs as administrator takes no input from DENBOX AI. It is refused as `barred` with "runs as administrator", and DENBOX AI never asks to run as one.
- **Pictures** come from Windows.Graphics.Capture, from Windows 10 1903 on. Where that fails the window is asked to draw itself (PrintWindow); many games give black there, and then `black` is told.
  Windows may draw a coloured line around a window that is captured. It is left there.
- **The ring** has no name and no file. The service gets a handle to it that can only read. The service itself has the rights of the person; it is not in the closed place where models and files are read.
- **Text** is read by Windows, for the languages that are installed. Windows does not say how sure it is, so `sure` is always 0.5, which means that nobody knows.
- **The stop keys** are Ctrl+Alt+F10. The first of the three already counts as a key of the person and ends the lease.

**Never pressed**: the Windows key, and Ctrl or Alt together with any other key or a button of the mouse. Alone, Ctrl and Alt are keys of the game. Ctrl+Alt, Ctrl+Shift and Alt+Shift are not pressed either.

## A press and another window

The rule is that no press ever reaches a window that nobody approved. With the shared stream that was tried in several ways, each 5,200 times on GitHub's machine while another of our own windows came to
the front, with half of the presses aimed at that very moment. "Ear" is the hook in which the host sees its own press last and holds it back if another window is in front.

| Keys through the stream of all programs | Presses that got through |
|---|---|
| A look right before the press, and one in the ear | 1 |
| The same, and keys such as Enter wait until nothing has moved among the windows for 150 ms | 2 |
| The same with 250 ms | 3 |

So a look in the ear, which is the last place where a program can look, is not enough: Windows hands the press on only after the ear has answered. Waiting did not help, and the numbers are too small to
say which of the three is better, so the simple rule without the wait is the one that is left. An already open window gives no sign before it comes to the front.

A message to a window goes to that window and to no other, whatever is in front.

## Limits, said plainly

- **Input that was sent is no proof that the game took it.** `sent_ns` says when Windows had it. Only a later picture shows an effect.
- While the pointer is hidden, a movement goes out as from the mouse itself, so the pointer speed and the acceleration that are set in Windows change it: 15 came out as 13 to 20.
- Games that read the devices themselves, or that ignore made input, do not react. DENBOX does not get around that. There is no made-up controller.
- A text field that belongs to Windows is noticed. One that the game draws itself, such as its chat, is not. The part that reads the screen has to.
- A game that has the screen to itself can hide the banner. Any key of the person still ends the lease.
- Windows from the Store that live in a frame of Windows are not offered.
- The list of programs that are left alone goes by words, so it also refuses some harmless games.
- If the host **and** its second process are ended in the same moment, a key can stay down until it is pressed once by hand.

## Checking it

`check.ps1` runs `tests/test_gamewin.py` and the part of `out\checks\Checks.exe` that touches nothing: 1,100 random interruptions with a list in place of Windows, a player that is ended by force, the
pictures, and the whole way of the messages with a made-up window (`tests/host/Game.cs`).

`tests/game.ps1` does it for real and refuses to run anywhere but on GitHub's own machine, because it takes the keyboard and the mouse (`tests/host/GameLive.cs`, `.github/workflows/game.yml`; the label
"game" starts it). It builds the same sources once more as `Boats.exe`, because DENBOX AI never plays in a window of its own. That one opens a window to play in and one beside it. The check plays the
person with input that has no mark, and measures how long it takes until the last key is up.

## Where the calls are described

Microsoft: [SendInput](https://learn.microsoft.com/windows/win32/api/winuser/nf-winuser-sendinput), [hearing the keyboard](https://learn.microsoft.com/windows/win32/winmsg/lowlevelkeyboardproc),
[capturing a window](https://learn.microsoft.com/windows/win32/api/windows.graphics.capture.interop/nf-windows-graphics-capture-interop-igraphicscaptureiteminterop-createforwindow),
[the time of a picture](https://learn.microsoft.com/uwp/api/windows.graphics.capture.direct3d11captureframe.systemrelativetime).
