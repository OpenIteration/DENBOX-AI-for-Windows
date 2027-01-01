# Parts made by others

The code of DENBOX AI for Windows is under the [MIT License](LICENSE). It uses parts made by others, and each keeps its own licence. This page says where to find them, so that there is only one list to keep right.

| Where | What is there |
|---|---|
| [`parts.json`](parts.json) | Every part the app is built from: its version, licence, address and hash, the files it brings into the app, and which text is its licence. `tools/parts.py` compares it with the finished app: a file without a part, or a part without its text, fails |
| [`licences/files.txt`](licences/files.txt) | Every file of others that may be in the app. A new one is refused until somebody has looked where it comes from and added it |
| [`licences/`](licences) | The licence texts that a download does not bring by itself. [`licences/index.json`](licences/index.json) names the address each text came from, and its hash |
| [`upstream/THIRD_PARTY_NOTICES.md`](upstream/THIRD_PARTY_NOTICES.md) | The libraries inside the page, under "The page". The rest of that file is about the Mac app |
| [`upstream/docs/ARTWORK-LICENSE.md`](upstream/docs/ARTWORK-LICENSE.md) | The artwork of Denbo, which is not under the MIT License |

The parts are, in short: Python with OpenSSL, SQLite and others inside; pypdf; the WebView2 SDK and JSON packages of Microsoft; llama.cpp with others inside, built with llvm-mingw, with LLVM OpenMP, libc++, libunwind, compiler-rt and the MinGW-w64 runtime; the libraries of the page; pieces of MiniSkydive, changed, for Computer use; and Inno Setup in the installer.
The app that is built from this holds no file of Microsoft's C++ runtime, and the model engine has no code of it. The programs of Python have code of Microsoft inside; the terms for it are in [`installer/TERMS.txt`](installer/TERMS.txt), which the installer shows first and which lies beside the app. See `microsoft` in `parts.json`.
What is given out brings a list of all parts with it, `NOTICES.txt`, made from the same `parts.json`.

**MiniSkydive.** `service/skydive.py`, the command language of Computer use, is adapted from [MiniSkydive](https://github.com/MiG-NJU/MiniSkydive), commit `534249bbfd4bccb3e56d906384c21806aca17037`, under the Apache License 2.0. The text is in [`licences/texts/skydive/miniskydive.license`](licences/texts/skydive/miniskydive.license); that commit has no NOTICE file. What was changed:

- One command as a JSON object with a verb is kept. Other names for a verb, repairs, several commands in one answer and Python text are refused instead of put right.
- The grid from 0 to 1000 is kept. Every place says its unit, and none is told from the size of a number.
- The plan, one step at a time and the second look are kept. The rules for the model, the form of its answer and the check come from one table of verbs, and controls are named by number instead of by place.
- The record of steps is kept, bounded. The cache and the search in it are left out.
- The cleaning of text that is read aloud is kept, with fewer rules.
- Left out are the shell, the mouse and keyboard, pictures of the screen, drawing on it, the history, the servers and the voice. Nothing in the file can press anything.

No other file, picture, sound, voice, model or program of MiniSkydive is in the app. [docs/COMPCONTROL.md](docs/COMPCONTROL.md) says part by part what became of it.

**The built-in engine.** The model Qwen3 4B, and Qwen3 8B in the extended edition, by Alibaba Cloud, under the Apache License 2.0. The text is in [`engine/LICENSE`](engine/LICENSE). [`engine/manifest.json`](engine/manifest.json) names the exact files, where they come from, and what was changed in them.

**Not part of the app:** the .NET Framework and the WebView2 Runtime belong to Windows, and the AI models that a person chooses come from their publishers. Each has terms of its own.
