# The fence around the model engine

**In use.** This began as a proposal. `service/guard.py` runs the engine in this way and in no other: when Windows does not allow the container, no model is started. The app opens only models on its own list,
each known by its hash; what is missing before it may open others is in [own-model-files.md](own-model-files.md).

**Tried on Windows and passed** (run 51461898776 on GitHub's Windows Server 2025, as an ordinary user, with our engine and a real model): an AppContainer
without any capability, with a go-between in it. Two programs in one container can talk over 127.0.0.1, so way 1 below works. The app itself was seen
in the same way: its engine runs in the container while it answers in the window (run 51474917467). Neither has run on a PC of a person or on Windows 11.

## Why

A model file is made by strangers, and `llama-server.exe` is a large C++ program that reads it. A fault in it could let a file run code. Without a fence, that
code could do everything the person can: read the chats and documents, change them, and send them away. On the Mac a sandbox
prevents this. A Job Object does not: it only ends programs.

## What each way keeps away

| Way | Reading the person's files | Changing them | Network | Other programs | Administrator needed |
|---|---|---|---|---|---|
| Without a fence: Job Object, own key, small environment | no | no | no | no | no |
| Low integrity level | **no**, by default only writing up is refused [1] | yes [1] | not named in [1] | partly [1] | no |
| Restricted token | possible with restricting SIDs [2] | possible [2] | not named in [2] | needs a desktop of its own [2] | no, for a restricted copy of our own token [2] |
| **AppContainer without capabilities** (in use) | yes, unless a file is opened to it [3] [4] | yes [4] | yes, without a network capability [4] | yes [3] [4] | not named in [5]; it makes a profile for the current user |
| Less privileged AppContainer | as above, and also fewer system files, registry and COM [4] | yes | yes | yes | as above |
| Firewall rule for the engine | no | no | outgoing yes [6] | no | **yes** [6] |
| Win32 app isolation | a sandbox, too; not looked at closer, because it is a preview, for Windows 11 24H2 and later, and needs a package [7] | | | | |

In the four columns before the last, "yes" means: it is kept away.

**Chosen: an AppContainer without any capability, inside the Job Object.** It is the only one that keeps files and network away and, as far
as the documentation says, needs neither an administrator nor a preview. The firewall rule needs an administrator, so it is left out. The less
privileged kind is stricter; try it second, because the engine may then miss something it needs.

## The difficulty: the app can no longer talk to the engine directly

The engine listens on 127.0.0.1. Windows blocks such connections into and out of an AppContainer. Lifting that needs an administrator and a
Microsoft tool that keeps running, and Microsoft allows it only for development [8] [9]. So this must not be the way. Three others:

1. **A small go-between inside the same container** (chosen). The service starts it with two pipes, and it starts the engine and talks to it. The
   service only reads and writes the pipes, which it hands over when it starts the go-between. The Mac app has such a go-between already, its guard. Microsoft says that loopback
   is allowed "within the same process" [8] and does not say so for two processes of one container. This decided the way, so it was tried first.
2. **A socket that is a file.** Our llama.cpp can listen on one (`--host name.sock`), and its source has the code for Windows. Python 3.12 on Windows
   does not offer such sockets, and I found nothing from Microsoft about them in an AppContainer.
3. **The engine as a library in the go-between**, without any socket. Safest, but a program of our own instead of llama.cpp's server.

The trial answered the question: inside the container both programs could talk, and a program outside of it could not reach the engine.

## How it works

1. The app makes one AppContainer profile for its own use, `CreateAppContainerProfile` [5]. Its folder is the only place the engine can write to. The
   files of the app itself get one entry for this container and keep it, because they are no secret and it is the app's own folder.
2. The app opens its folder with the engine and **one** model file, or the app's own model folder, to that container for reading. This changes the
   rights of the person's file by one entry. The list of rights before that is written down and put back byte for byte; `icacls` did not bring back the
   same list in the first trial. No other folder is opened. A disk that knows no rights, such as many USB sticks (FAT, exFAT), gives the app nothing to
   set and nothing to rely on: there the app must say no, or copy the model first.
3. The go-between starts in the container (`PROC_THREAD_ATTRIBUTE_SECURITY_CAPABILITIES`) and in the Job Object, and gets only the handles it needs
   (`PROC_THREAD_ATTRIBUTE_HANDLE_LIST`). The engine itself is started so that it cannot start programs
   (`PROCESS_CREATION_CHILD_PROCESS_RESTRICTED`; Microsoft says this holds only in a sandbox such as an AppContainer) [10].
4. Of the variables, the container needs `LOCALAPPDATA`: without it Windows refused the start (error 203, run 51459772812), and Chromium passes it to
   its containers, too [11]. Windows should then show the container's own folder instead; the trial checks that. The name of the Windows user is in the
   path of that folder, so the engine can learn it. This way cannot avoid that.
5. If any of this fails, the engine does not start, and the person is told. There is no way around the fence.
6. The app or the PC may stop while a model is open. So the app writes the path and the old list of rights into its own data folder before it changes
   anything, and takes back what is left over at its next start.
7. The person may change the rights of the file while it is open. So the app compares first: only when the list is exactly the one it made does it put
   the old one back. Otherwise it takes out its own entry and nothing else. The trial does not do 6 and 7; the app does (`service/guard.py`).
8. When the app is removed, the profile and the rights are removed, too.

## The test

On GitHub's machine, as the ordinary user of `engines/ordinary.ps1`, whose network is **not** blocked this time, or the test would prove nothing.
A small program takes the engine's place in the container, and each point is first done outside of it, where it must work:

- read the history, a document and another model; write into Documents and into the app's folder;
- reach a site on the internet and a listener on 127.0.0.1 outside of the container;
- start `cmd.exe`; open the service's process.

All of them must fail inside, and did. Other devices in the network of the PC were not tried. "Start a program" also fails in the program outside, because it has the same ban on starting programs as the engine. So that
line alone does not show that the container refuses anything; a program without the ban, which could start another, is the comparison for it. Then the real engine must load the small model, answer, stop and end as in `engines/answer.py`, and the time per word is
compared with and without the fence.

## What stays open

- What the fence does not do: the engine still sees the question and the answer. A harmful file could give wrong answers. It could also try a fault
  in Windows itself.
- Graphics cards: whether CUDA and Vulkan work in an AppContainer is unknown. That belongs to card W19 and needs a real PC.
- Whether virus scanners or company rules get in the way, and how Windows 11 Home behaves: only a real PC shows that.

## Sources

1. <https://learn.microsoft.com/en-us/windows/win32/secauthz/mandatory-integrity-control>
2. <https://learn.microsoft.com/en-us/windows/win32/secauthz/restricted-tokens>
3. <https://learn.microsoft.com/en-us/windows/win32/secauthz/appcontainer-isolation>
4. <https://learn.microsoft.com/en-us/windows/win32/secauthz/implementing-an-appcontainer>
5. <https://learn.microsoft.com/en-us/windows/win32/api/userenv/nf-userenv-createappcontainerprofile>
6. <https://learn.microsoft.com/en-us/windows/security/operating-system-security/network-security/windows-firewall/configure>
7. <https://learn.microsoft.com/en-us/windows/win32/secauthz/app-isolation-overview>
8. <https://learn.microsoft.com/en-us/previous-versions/windows/apps/hh780593(v=win.10)>
9. <https://learn.microsoft.com/en-us/windows/uwp/communication/interprocess-communication>
10. <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-updateprocthreadattribute>
11. <https://chromium.googlesource.com/chromium/src/+/main/sandbox/win/src/broker_services.cc>
