# Parts made by others

The code of DENBOX AI for Windows is under the [MIT License](LICENSE). It uses parts made by others, and each keeps its own licence. This page says where to find them, so that there is only one list to keep right.

| Where | What is there |
|---|---|
| [`parts.json`](parts.json) | Every part the app is built from: its version, licence, address and hash, the files it brings into the app, and which text is its licence. `tools/parts.py` compares it with the finished app: a file without a part, or a part without its text, fails |
| [`licences/files.txt`](licences/files.txt) | Every file of others that may be in the app. A new one is refused until somebody has looked where it comes from and added it |
| [`licences/`](licences) | The licence texts that a download does not bring by itself. [`licences/index.json`](licences/index.json) names the address each text came from, and its hash |
| [`upstream/THIRD_PARTY_NOTICES.md`](upstream/THIRD_PARTY_NOTICES.md) | The libraries inside the page, under "The page". The rest of that file is about the Mac app |
| [`upstream/docs/ARTWORK-LICENSE.md`](upstream/docs/ARTWORK-LICENSE.md) | The artwork of Denbo, which is not under the MIT License |

The parts are, in short: Python with OpenSSL, SQLite and others inside; pypdf; the WebView2 SDK and JSON packages of Microsoft; llama.cpp with others inside, built with llvm-mingw, with LLVM OpenMP, libc++, libunwind, compiler-rt and the MinGW-w64 runtime; the libraries of the page; and Inno Setup in the installer.
The app that is built from this holds no file of Microsoft's C++ runtime, and the model engine has no code of it. The programs of Python have code of Microsoft inside; the terms for it are in [`installer/TERMS.txt`](installer/TERMS.txt), which the installer shows first and which lies beside the app. See `microsoft` in `parts.json`.
What is given out brings a list of all parts with it, `NOTICES.txt`, made from the same `parts.json`.

**Not part of the app:** the .NET Framework and the WebView2 Runtime belong to Windows, and AI models come from their publishers. Each has terms of its own.
