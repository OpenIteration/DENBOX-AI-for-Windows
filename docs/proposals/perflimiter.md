# PerfLimiter for Windows and DENBOX AI

**Result: PerfLimiter 0.2.0-preview.3 has no interface for other programs.** DENBOX AI can neither ask it for a state nor switch a profile. What is left
is a hand-over: DENBOX says which profile fits, the person opens PerfLimiter and chooses it there.

Read on 2026-12-23 from the source. PerfLimiter was not started, not changed, and no connection was tried. The facts are in
`tests/perflimiter.json`; `tests/test_perflimiter.py` compares them with a clone of its repository.

## Version

| | |
|---|---|
| Repository | <https://github.com/OpenIteration/PerfLimiter-Windows>, MIT licence |
| Release | `v0.2.0-preview.3`, commit `189be96`, a preview, not signed, published 2026-12-23 04:14 UTC |
| Source read | commit `be31465`. `main` was at `6864ca1` that day; only the website, its tests and its workflow are newer there |
| Place | `%LOCALAPPDATA%\Programs\PerfLimiter\PerfLimiter.exe` from the installer, or any folder from the ZIP |
| Tested by its makers | on virtual machines only. No PC with a graphics card, a battery or Windows 10 |

## What its program accepts

All of `src/Program.cs`. None is described for other programs.

| Start with | What it does | For DENBOX |
|---|---|---|
| nothing | Opens the window. A second start shows the window of the first | The hand-over. It is the same as a click on its icon |
| `--tray` | The same without a window, used at sign-in | No |
| `--guard` | Its recovery process | No |
| `--gpu-agent` and a pipe name | Its administrator part, for the NVIDIA limit | No. Windows asks for administrator rights |
| `--restore` | Puts the power plan back, at the next sign-in after a crash | No, it changes the PC |
| `--quit` | For the installer: puts everything back and ends the running copy | No, it ends what the person has chosen |
| `--report` and a file | Writes the text of its page This PC | **No. It is not only a report:** it makes a whole engine, and that puts the power plan back at its start and end. A profile in use would be lost |

- **Its pipe** belongs to `--gpu-agent`. It has a new random name each time, is open to one client, and knows only the power limit of an NVIDIA card.
- **Its events** `PerfLimiter.Wake.v1` and `PerfLimiter.Quit.v1` show its window and end it. They carry no answer.
- **Its file** `settings.txt` is no state: the last profile stays there after PerfLimiter has ended or gone back to Balanced.

## What the profiles do

| Profile | Processor boost | Energy preference | Highest processor state | Keeps awake | When |
|---|---|---|---|---|---|
| Balanced | – | – | – | no | changes nothing |
| Gaming | 2 | 0 | – | no | plugged in |
| **Local AI** | 1 | 20 | – | **yes** | boost and preference only plugged in; awake always |
| Quiet | 0 | 60 | – | no | always |
| Power saving | 0 | 90 | 60% | no | always |

Boost 0 is off, 1 on, 2 the highest that Windows asks for on some processors [1]. The preference goes from 0 for speed to 100 for saving energy [2].

What this means for **Local AI**:

- The sure use is that the PC does not fall asleep during long work. This ends with PerfLimiter. Closing the lid or pressing the power button still
  sends the PC to sleep [3].
- **On battery it still keeps the PC awake**, while its speed settings do not apply. A long run can then empty the battery.
- More speed is not promised. Where the power plan already has boost 2, the profile lowers it to 1. Its button "Check the effect" measures the
  processor, not a model. We have measured nothing.
- It touches neither the graphics card nor memory. It knows nothing about a model, and it does not notice when one runs.

## Which profile for which work

This is advice for the hand-over, from what the profiles do. It is not measured.

| Work in DENBOX | Profile | Why |
|---|---|---|
| Short answers in a chat, voice | Balanced | Nothing has to be changed for it |
| Long work on the processor while plugged in: many documents, a long answer | Local AI | No sleep in the middle; speed is preferred |
| Long work on a graphics card | Local AI | Only for staying awake. No profile changes the card |
| A large download, or work overnight | Local AI | No sleep. Plug the PC in |
| Work that should make less noise and heat | Quiet | No boost. Answers from the processor can take longer |
| Work on battery | Power saving | Slower. Not Local AI, see above |
| Comparing the speed of models or engines | Balanced | The same settings for every run, and none that ends in between |
| A model that does not fit into memory | None | Nothing in PerfLimiter gives more memory. A smaller model or a shorter context does |

A **limit for one app** (5 to 95%) goes by the program file. Our Python and the engine are other files than
`DENBOX AI.exe`, so a limit on the app does not reach them if they already run; what a limited program starts later inherits the limit. A limit on the
engine slows the answers. DENBOX does not notice any of this today.

## What it cannot do

- **No memory limit for the graphics card.** On the Mac DENBOX reads such a number from PerfLimiter. There is none on Windows, so the size of a model has
  to be judged from our own reading (`service/hardware.py`), and the page must not offer "Connect PerfLimiter" as on the Mac.
- **AMD and Intel graphics:** readings only. **NVIDIA:** a lower power limit, off until allowed, needs an administrator, tried only with a simulated card.
- **Fans, charge limit, voltage, overclocking, temperature limits:** not offered. A faster fan on a Corsair Commander PRO is built, but locked.
- **Temperature of the processor:** not available without a driver, and it installs none.
- **Sleep and wake, Windows 10, real PCs:** not tested by its makers.

## Proposal

1. **Built (W53): only the hand-over.** The page Performance asks what the person wants to do, names the fitting profile and why, with the warning about the battery. "Open PerfLimiter" starts it
   from the folder of its installer, without any switch. The person chooses the profile there, and DENBOX AI says that it cannot see which one is on. "Get PerfLimiter" opens the page of its releases in the
   browser. Nothing in DENBOX may start PerfLimiter with a switch, or use its events, pipe or files.
2. **What DENBOX can do itself:** ask Windows to stay awake while an answer is being written. That is one documented call [3], ends with the
   answer, and needs no PerfLimiter. It would take away the main reason for the profile. On battery only if the person has chosen that. A proposal; not
   built.
3. **An interface, if PerfLimiter wants one (W52), tried with stand-ins in [companion-pipe.md](companion-pipe.md).** Its running copy would have to offer it, because only that knows the state. Smallest useful form: one named pipe with a
   known name and a version, open to the same user only and to no other computer; one line of JSON as the question `status`, one as the answer: version, profile, since when, what
   Windows really has now, what ends it. Reading comes first. Switching a profile needs a question to the person in PerfLimiter itself, and an answer
   read back from Windows. DENBOX would check which program holds the other end. What was chosen would be lent only: given back when the work ends,
   when DENBOX stops working or after 30 seconds without a word, and never over a choice made by hand. Until PerfLimiter has this, tests can only use a
   stand-in, and that is not a connection; giving back is simulated there.

## Sources

PerfLimiter: `src/Program.cs`, `Engine.cs`, `PowerPlan.cs`, `GpuAgent.cs`, `Report.cs`, `Data.cs`, `docs/COMPATIBILITY.md`, `installer/PerfLimiter.iss` at the commit above.

1. <https://learn.microsoft.com/en-us/windows-hardware/customize/power-settings/options-for-perf-state-engine-perfboostmode>
2. <https://learn.microsoft.com/en-us/windows-hardware/customize/power-settings/options-for-perf-state-engine-perfenergypreference>
3. <https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-setthreadexecutionstate>
