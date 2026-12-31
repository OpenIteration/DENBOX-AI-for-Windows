# How DENBOX sees a game and presses its keys (Windows)

The host watches **one** window that the person approved and presses **only** the keys of a short permission, the lease. It reads no memory of the game, puts nothing into it and never asks for more
rights. It sees what the window shows, and it sends ordinary input with a mark of its own (31 bits: Windows hands on no more of an event of the mouse). It never tries to look like a person, and where a game or Windows refuses, it stops.
The messages are the ones of DENBOX Game on the Mac: `service/gamewire.py` is the same file, and the page of the Mac app about it describes every field.

**What was tried, and what was not.** So far only the Python side: the messages, the pictures in memory and the real service with a made-up host (`tests/test_gamewin.py`). The C# was written on a Mac.
It has **not been compiled or run**, no picture was taken and no key was sent. No commercial game was tried. The two ways to do that are at the end of this page.

## The parts

| File | What it does |
|---|---|
| `service/gamewin.py` | the service's end: gives `gamewire.py` a link, and opens the pictures |
| `host/GamePlay.cs` | takes the lines of the service and answers them; one link at a time |
| `host/GameHands.cs` | the lease, the watchdog on a thread of its own, and the second process |
| `host/GameWindow.cs` | the window, sending, the ear for the person, and the banner |
| `host/GameCapture.cs`, `host/GameEyes.cs` | pictures of the window, text in them, and the ring in memory |

The service asks with a step `gameStep`, which the page never gets, and hears `gameSaid`. Both stand in `contracts/bridge.json` and are checked at both ends.
`DENBOX AI.exe --game-release` is the second process. The host starts it before the first key and gives it three handles. It lets go of the keys if the host ends or stands still for a second.

## What is different from the Mac

- **One stream of input.** Windows gives keys to the window in front, and no program can send them to one window alone in a way that games take. So `app` and `session` both mean that shared stream.
  Right before each act the host asks whether the approved window is in front and, for the mouse, whether it lies under the pointer. It looks once more in its keyboard and mouse hook, where the event
  passes last, and holds a press or a movement of its own back there if another window has come to the front. A moment remains between that and the window, so this is **no promise**. After the front is lost every key is let go, and the window that is in front then can hear a key come up.
- **No permissions.** Windows asks nobody before a program sees a window or sends a key, so `access`, `listen` and `screen` are always true.
- **Rights.** A program that runs as administrator takes no input from DENBOX AI. It is refused as `barred` with "runs as administrator", and DENBOX AI never asks to run as one.
- **Pictures** come from Windows.Graphics.Capture, from Windows 10 1903 on. Where that fails the window is asked to draw itself (PrintWindow); many games give black there, and then `black` is told.
  Windows may draw a coloured line around a window that is captured. It is left there.
- **The ring** has no name and no file. The service gets a handle to it that can only read. The service itself has the rights of the person; it is not in the closed place where models and files are read.
- **Text** is read by Windows, for the languages that are installed. Windows does not say how sure it is, so `sure` is always 0.5, which means that nobody knows.
- **The stop keys** are Ctrl+Alt+F10. The first of the three already counts as a key of the person and ends the lease.

**Never pressed**: the Windows key; Ctrl with Alt; Shift with Ctrl or Alt; Alt with Tab, Escape, Space, Return, ` or F1 to F10; Ctrl with Escape, Space or F4.

## Limits, said plainly

- **Input that was sent is no proof that the game took it.** `sent_ns` says when Windows had it. Only a later picture shows an effect.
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
"game" starts it). It opens a window to play in and one beside it, plays the person with input that has no mark, and measures how long it takes until the last key is up. It cannot show a real keyboard,
a real game, a screen that is locked, or a program that runs as administrator beside an app that does not.

## Where the calls are described

Microsoft: [SendInput](https://learn.microsoft.com/windows/win32/api/winuser/nf-winuser-sendinput), [hearing the keyboard](https://learn.microsoft.com/windows/win32/winmsg/lowlevelkeyboardproc),
[capturing a window](https://learn.microsoft.com/windows/win32/api/windows.graphics.capture.interop/nf-windows-graphics-capture-interop-igraphicscaptureiteminterop-createforwindow),
[the time of a picture](https://learn.microsoft.com/uwp/api/windows.graphics.capture.direct3d11captureframe.systemrelativetime).
