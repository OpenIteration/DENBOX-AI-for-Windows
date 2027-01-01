# How DENBOX sees a game and presses its keys (Windows)

The host watches **one** window that the person approved and presses **only** the keys of a short permission, the lease. It reads no memory of the game, puts nothing into it and never asks for more
rights. It sees what the window shows, and it sends keys as messages to that window. It never tries to look like a person, and where a game or Windows refuses, it stops.
The messages are the ones of DENBOX Game on the Mac: `service/gamewire.py` is the same file, and the page of the Mac app about it describes every field.

**What was tried, and what was not.** Everything below ran on GitHub's Windows Server 2025, which has a screen but no graphics card, with test windows of our own and made input that plays the person
(`tests/game.ps1`, 31 December 2026). It was **not** tried with a commercial game, a real keyboard or mouse, a graphics card, Windows 10 or 11, a game that has the screen to itself, several screens, HDR,
a screen that is really locked, exchanged mouse buttons, or a program that runs as administrator beside an app that does not.

| What was measured there, with keys as messages to the game alone | How often | Median | 99 of 100 | Longest |
|---|---|---|---|---|
| The person stops (key, mouse, click, wheel, stop keys, the button), until the game has heard our last key come up | 513 | 1.1 ms | 26 ms | 29 ms |
| Another window comes to the front | 469 | 7.1 ms | 8.4 ms | 10 ms |
| All interruptions that were measured, these two among them | 1,390 | 1.5 ms | 23 ms | 29 ms |
| The host is ended by force | 25 | 18 ms | 23 ms | 23 ms |
| The host is stopped in the middle; the second process waits a second before it acts | 10 | 1,073 ms | 1,101 ms | 1,101 ms |
| Age of a picture when it is seen, Windows.Graphics.Capture, some 30 in a second | 59 | 36 ms | 65 ms | 65 ms |
| Age of a picture when it is seen, PrintWindow, some 20 in a second | 37 | 55 ms | 88 ms | 88 ms |

There were 1,100 random interruptions and 400 more in which another window came to the front, and afterwards no key was down. "The screen is locked" was only said to the host there, and the service that
goes silent was made up.

**No press reached another window**: 0 in 26,000 changes of the window in front, and 0 in the 1,500 interruptions ([below](#a-press-and-another-window)).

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
- **The ear is asked whether it hears.** A message does not come by at the hooks that notice the person. So every 200 ms the host sends the release of a key that no keyboard has (0xE8), with a mark of its own, and takes it out
  again in its hook. If it does not come by within half a second, nobody could take over, and the lease ends.
- **No permissions.** Windows asks nobody before a program sees a window or sends a key, so `access`, `listen` and `screen` are always true.
- **Rights.** A program that runs as administrator takes no input from DENBOX AI. It is refused as `barred` with "runs as administrator", and DENBOX AI never asks to run as one.
- **Pictures** come from Windows.Graphics.Capture, from Windows 10 1903 on. Where that fails the window is asked to draw itself (PrintWindow); many games give black there, and then `black` is told.
  Windows may draw a coloured line around a window that is captured. It is left there.
- **The ring** has no name and no file. The service gets a handle to it that can only read. The service itself has the rights of the person; it is not in the closed place where models and files are read.
- **Text** is read by Windows, for the languages that are installed. Windows does not say how sure it is, so `sure` is always 0.5, which means that nobody knows.
- **The stop keys** are Ctrl+Alt+F10. The first of the three already counts as a key of the person and ends the lease.

**Never pressed**: the Windows key, and Ctrl or Alt together with any other key or a button of the mouse. Alone, Ctrl and Alt are keys of the game. Ctrl+Alt, Ctrl+Shift and Alt+Shift are not pressed either.

## A press and another window

The rule is that no press ever reaches a window that nobody approved. With the shared stream that was tried in several ways, thousands of times each on GitHub's machine while another of our own windows came to
the front, with half of the presses aimed at that very moment. "Ear" is the hook in which the host sees its own press last and holds it back if another window is in front.

| Keys through the stream of all programs | Changes of the window in front | Presses that got through |
|---|---|---|
| A look right before the press, and one in the ear | 5,200 | 1 |
| The same, and keys such as Enter wait until nothing has moved among the windows for 150 ms | 5,200 | 2 |
| The same with 250 ms | 10,400 | 5 |
| No wait, and the press is sent on the thread of the ear itself, so that nothing lies between the two | 7,800 | 3 |

So a look in the ear, which is the last place where a program can look, is not enough: Windows hands the press on only after the ear has answered. Waiting did not help, and the numbers are too small to
say which of these is better, so the simple rule at the top is the one that is left, for the checks alone. An already open window gives no sign before it comes to the front.

**Keys as messages to the game alone: 0 in 26,000**, and the other window did not hear a key come up either. In that count 32,417 presses reached the game. These are five runs of the same 5,200 planned
changes; only their timing differs from run to run. The 0 does not rest on luck or speed: Windows itself
puts a message into the line of the window that it names, whatever is in front. The host names the approved window or a part of it, and looks right before whether that still belongs to the same thread.

What the message costs, with three windows of our own (`tests/host/GameWays.cs`), 24 presses each:

| How a window takes its keys | Through the stream of all programs | As messages to it alone |
|---|---|---|
| From messages | 24 | 24 |
| A page in WebView2 (`keydown`, `keyup`) | 24, and the picture changed 24 times | 24, and the picture changed 24 times |
| Raw input, `GetAsyncKeyState` or `GetKeyState` | 24 each | 0 |

So a game that asks the keyboard itself does not react, and only its picture shows that. Which commercial games do is not known: none was tried. The test game Night Courier was not tried here either.

There is one more difference. While keys go through the stream, Windows holds back a program that pushes itself to the front: such a window came up 0 of 60 times. With messages it came up 60 of 60 times. No
key of ours gets there, but the game can lose the front more often, and then the lease is over.

## Limits, said plainly

- **Many games will not react.** A key that is a message is not seen by raw input, `GetAsyncKeyState` or `GetKeyState`, and DirectInput, which was not tried, is not expected to see it either. The other way to send is switched off, because it cannot keep the rule above.
- **No mouse**: no button, no wheel, no turning of the view.
- **Input that was sent is no proof that the game took it.** `sent_ns` says when Windows had it. Only a later picture shows an effect.
- DENBOX does not get around a game that ignores made input. There is no made-up controller.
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
person with input that has no mark, and measures how long it takes until the last key is up. Keys go as in the app, as messages to the game
alone. With `-Way session` it counts the way that is switched off; none may get through there either, so that one fails now and then.

## Where the calls are described

Microsoft: [SendInput](https://learn.microsoft.com/windows/win32/api/winuser/nf-winuser-sendinput), [hearing the keyboard](https://learn.microsoft.com/windows/win32/winmsg/lowlevelkeyboardproc),
[capturing a window](https://learn.microsoft.com/windows/win32/api/windows.graphics.capture.interop/nf-windows-graphics-capture-interop-igraphicscaptureiteminterop-createforwindow),
[the time of a picture](https://learn.microsoft.com/uwp/api/windows.graphics.capture.direct3d11captureframe.systemrelativetime).
