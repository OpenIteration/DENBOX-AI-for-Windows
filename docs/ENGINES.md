# Model engines for Windows

Cards W16 and W17, 2026-12-23. The engine is in the app: our own build of llama.cpp, with one small model on the list (see [For W17](#for-w17)). An app built without the engine
says so.

**Result:** llama.cpp. It does everything that was tried, it is the engine of the Mac app, and it can be built from its source with only the
parts we need. Speed is **not** the reason: the numbers below come from one small model on one server and say nothing about the PCs people have.

## Measured

Run 51443359568 on GitHub's windows-2025 machine: Windows 10.0.26100, an AMD server processor of which the machine has **2 threads**. Model:
**Qwen3-0.6B-Q8_0**, 0.6 GB, the reference model of the Mac app. An ordinary user without administrator rights, network blocked.
Same questions and options for all, 64 tokens per answer, context of 4,096 tokens. Middle of three runs; llama.cpp with only its plain part ran once.

| | llama.cpp 1.2.0 (b13368) | the same with only its plain x64 part | llamafile 0.10.7 |
|---|---|---|---|
| Start until ready | 0.8 s | 0.8 s | 0.7 s |
| First token, 18 tokens asked | 0.25 s | 0.70 s | 0.45 s |
| First token, 763 tokens asked | **5.7 s** | **33.8 s** | **9.2 s** |
| Tokens per second, short and long question | 31.2 and 24.9 | 16.9 and 9.9 | 11.1 and 6.6 |
| Most memory, in use and reserved | 1,163 and 610 MB | 1,163 and 609 MB | 1,184 and 738 MB |
| Answers come word by word | yes | yes | yes |
| A stopped answer ends, and the next one works | yes, within 2 s | yes, within 2 s | yes, within 2 s |
| Gone when its host is killed | yes, 0.1 s | yes, 0.1 s | yes, 0.1 s |
| Works without a network | yes | yes | yes |
| Model in a folder with Chinese letters and an emoji, or at a path of 340 characters | yes | yes | yes |

- **People with old PCs will feel the third line.** Attached text makes questions long, and usual models are many times larger than this one.
- The plain column shows that the program works without the faster processor parts. It is not a test on an old processor.
- Which part llama.cpp chose by itself is not in its log.
- Both servers warn that any page may talk to them unless they get a key. The Mac app starts its server with a key, and Windows must, too.

## Files and licences

The whole list, with sizes and hashes, is in the evidence of the run (`files.json`, 235 files). `inside` there only means that a name was found in a file.
That list still says UNKNOWN for 183 files; the table has them with the rules added afterwards in `engines/engines.json`.

| Package | Files | Licence |
|---|---|---|
| llama.cpp | 50 programs and libraries of llama.cpp and ggml | MIT. No text of it is beside them; `llama.exe` holds the texts of BoringSSL, LLVM OpenMP, Wuffs, cpp-httplib, nlohmann/json, shaderc and llama.cpp |
| | `libomp.dll`, LLVM OpenMP 22.1.8, and its licence text | Apache-2.0 with the LLVM exception |
| | **BoringSSL** in `llama-server-impl.dll`, `llama-common.dll`, `llama-cli-impl.dll`, `llama-connect.exe` and `llama.exe` | Its own text, not checked here. The server cannot do without the first two files |
| llamafile | the program, with Mbed TLS, Cosmopolitan, miniaudio and others inside | Apache-2.0, and theirs |
| | 76 source files of ggml | MIT |
| | 90 files with time zones | public domain |
| | 13 files with public certificates | **not checked** |
| | 2 lists of function names, 1 empty mark | its own |

## Read on a page, not tried

From the projects' own pages on 2026-12-23.

| Engine | Licence | GGUF | Processor | What else was read |
|---|---|---|---|---|
| llama.cpp | MIT | yes, its own format | x64; faster parts from SSE4.2 up to AVX-512 and AMX are chosen at the start | Its build files do not build Microsoft's C++ runtime in, so a PC without that runtime may not start the package |
| llamafile | Apache-2.0 | yes, through an older llama.cpp | x64 with AVX, otherwise it refuses to start | Its own sandbox does not work on Windows; the log of the run says so, too |
| Ollama 0.40.25, 1.8 GB | MIT | not checked | not checked | Not tried because of its size and its own store of models |
| ONNX Runtime GenAI 0.20.0 | MIT | only by converting a float16 or float32 file first | not checked | Cannot open the reference model |
| Foundry Local 2.5.0 | MIT for the SDK; other terms for its command line program | not checked | not checked | Those terms forbid passing it on inside another app and allow it to send usage data to Microsoft |
| llama-cpp-python 0.3.38, 476 MB | MIT | yes, through llama.cpp | not checked | Works inside our service, so a crash would end that, too |
| KoboldCpp 1.127.1 | AGPL-3.0 | not checked | not checked | Left out because of its licence |

## Not checked

PCs that people use, processors without AVX2, Intel, ARM, graphics cards (card W19), battery and heat, how a virus scanner treats the programs,
a PC without Microsoft's C++ runtime, models larger than 2.5 GB, the first start after a download, and more than one question at a time.

## For W17

Our own build of the source the Mac takes (b13368), without web page and TLS. The finished package cannot be cut down to that, because BoringSSL is
built into the server's own files. `engines/build.json` says what is built and from what, `engines/build.ps1` builds it on GitHub's Windows machine.
It is built with llvm-mingw 20260616 (Clang and LLVM 22.1.8), so that no code of Microsoft's C++ runtime is in it. llvm-mingw publishes no signed record of
its builds, so its file is checked by size and SHA-256 only. An ordinary user without a network built it there in 316 seconds (run 51707907713): 31 files,
41 MB, for x64, and a second build in the same run gave the same files. The engine starts and says its version. Its files need parts of Windows, among them
the C runtime of Windows, and three files of llvm-mingw beside them: libc++, libunwind and libomp. The check reads the imports of every file, and Microsoft's
`dumpbin` reads them a second time.

**With llvm-mingw, on 25 December 2026 (UTC)**, every point passed of the window check (run 51709850723, with a real download that was cancelled and cut), of the fence (run 51709856848: 33 tokens a second
with the small model, inside and outside) and of the two larger models (run 51709853733). That last one ran on an AMD EPYC 9V45 with 2 cores, 4 threads and `ggml-cpu-zen4.dll`:

| | Qwen3-1.7B-Q8_0 | Qwen3-4B-Q4_K_M |
|---|---|---|
| Loading | about 1 s | 1.5 to 1.8 s |
| A short question, 22 tokens: first word, then tokens per second | 0.3 s, 20.3 | 0.3 s, 17.0 |
| A first message of 767 tokens | 8.7 s, 19.0 | 9.0 s, 13.5 |
| One of 2,009 tokens | 24.6 s, 16.6 | 26.6 s, 11.2 |
| The next question in each of these chats | 0.7, 0.8 and 1.0 s | 0.6, 1.0 and 1.6 s |
| Memory with 4,096 tokens: in use, and its own | 2,261 and 2,307 MB | 3,028 and 3,090 MB |
| Easy questions right, a very small sample | 5 of 6 | 6 of 6 |

The machine is not the one of the tables further down, so the two do not compare the compilers. **The other runs and numbers below are of the earlier build, made with Microsoft's compiler.**

`engines/answer.ps1` asked it with the small model on 23 December 2026 (runs 51457460510 and 51459485107), as an ordinary user without a network, on 2 threads of a server
processor: 22 tokens per second, the first step after 0.5 s, 1138 MB of memory at most. It listens on this PC only, refuses a request without the key, and ends
with its Job Object. An answer and a start can be stopped. The first run found that a stopped start said so a moment before the server had ended; that is
corrected, and the second run passed every point. These numbers say nothing about PCs that people use.
Run 51472935651 (b45ef12) asked two kinds of model, Qwen3 0.6B and Granite 4.0 350M. Every point passed for both but one: Granite answered the question that should fill the context too briefly, so a full
context is shown for Qwen only. The estimate of memory held for both: 1162 of 1133 to 1344 MB, and 531 of 413 to 605 MB. Since then the script asks the models under `candidates` in `engines/engines.json`.

Two runs asked Qwen3 1.7B and Qwen3 4B, each on 2 threads of a server processor. GitHub gives another machine each time:

| | 1.7B, Q8_0 | 4B, Q4_K_M |
|---|---|---|
| Answers, Stop, a full context, a conversation it remembers, in both runs | every point passed | every point passed |
| Tokens per second, AMD EPYC (family 25, run 51505977920) | 9.5 to 9.8 | 8.3 to 9.4 |
| Tokens per second, Intel with AMX (family 6, model 173, run 51510571123) | 7.4 to 7.5 | 2.7 to 3.3; 2.1 to 2.2 after 767 tokens, which took 34 s to read |
| Easy questions right, out of 6. A small sample | 5, it said 17 + 25 is 32 | 6 |
| Most memory with 4,096 tokens, AMD and Intel | 2327 and 4276 MB | 4754 and 5472 MB |

**Both runs were red: the memory was 0.4 to 1.7 GB over the estimate.** The first explanation here, a rule by number type and processor, fitted only the first machine. This is the whole of it, from the source of b13368:

- The engine makes a copy of weights in an order that suits the processor. There are two kinds: `CPU_REPACK` (`repack.cpp`, on x64 for a few types, of these models only the Q4_K of the 4B), and `AMX` (`amx/amx.cpp`, for nearly every type, only
  on some Intel server processors). It maps the file as well, and on Windows it lets go of nothing of it (`unmap_fragment` in `llama-mmap.cpp` does nothing there). So most of the file was in memory twice.
- **So the app starts it with `--load-mode none`.** Then no file is mapped (`init_mappings` in `llama-model-loader.cpp`), and each matrix has one place, in the order of the processor or in the one of the file. While loading, `load_all_data` reads a matrix straight into its place, or
  through one buffer of the size of that matrix, the largest first while the rest is still empty, and frees the buffer at the end. So loading needs no more than answering. In run 51510571123 the 4B took 2 GB less this way, was as fast, and loaded in the same time.
  The price: these are now the engine's own bytes, which Windows can only move to its page file, while it can drop a mapped file. So the app also compares with what programs may still ask for.
- A start that is cancelled or fails: the engine is a program of its own, and Windows takes back everything when it ends. The app ends it and waits for that (`close()` in `service/engine.py`). Too little memory is one failed request at the start, before a matrix is read, and the app has a sentence for it.
- Even then that Intel machine needed 351 MB more than the file has. All of it is `AMX`: the table of the words is also the last matrix of these models, and `AMX` takes only the second use, so it was there twice (304.3 MB); and every 144 bytes in Q4_K get 4 more (46.8 MB; in Q8_0 it would be 4 for 34).
  The engine's own figures, 2421.92 and 305.03 MB, agree with that to the hundredth. **So the app leaves out the part for AMX**, `ggml-cpu-sapphirerapids.dll` (`left_out` in `engines/built.json`). These processors are in servers and a few workstations; they take the next part, the one for AVX-512.
  Then no part of the engine keeps any weights of these three models twice, and the estimate needs no table of processors.

`engines/answer.ps1` now looks at this for every model: the engine's own figures must add up to the file and no more, the estimate must hold for the memory in use and for what the engine asked for as its own, and an engine that gets too little must end with the right sentence.
On a processor with AMX it also tells what the part that is left out would change. In run 51516349119 both larger models passed all of it. No machine with AMX has come since, so that comparison is still open.

**How fast it is on a PC** is not known. The same model wrote 8 to 9 tokens per second on one machine and 2 to 3 on the other, already for a short question, so most of the difference is the machine and not the length of the chat. How much of it was the part for AMX is not known.
What a long chat costs, run 51516349119 has measured, on one machine of GitHub with two threads and `ggml-cpu-haswell.dll`, and with steps of 512 tokens while reading:

| | Qwen3-1.7B-Q8_0 | Qwen3-4B-Q4_K_M |
|---|---|---|
| Loading | 1.3 to 14.6 s | 13.0 and 13.1 s |
| A short question, 22 tokens: first word, then tokens per second | 1.0 s, 8.7 | 1.7 s, 5.4 |
| A first message of 767 tokens | 38.1 s, 7.5 | 56.7 s, 4.4 |
| One of 2,009 tokens | 145.3 s, 4.2 | 160.5 s, 3.3 |
| The next question in each of these chats, after an answer of 32 tokens | 2.5, 3.2 and 4.7 s | 3.9, 5.7 and 9.3 s |
| Memory with 4,096 tokens: in use, and its own | 2,327 and 2,384 MB | 3,089 and 3,190 MB |
| Easy questions right, a very small sample | 5 of 6 | 6 of 6 |

**Reading takes most of the time**, so the app does three things about it. The engine reads in steps of 64 tokens and says after each how far it is (`return_progress`); in a trial on a Mac that was as fast as steps of 512, and Stop did not hold up the next question. What changes from
question to question stands right before the question, because the engine reads everything again that comes after the first change. And when the oldest messages of a chat go, the rest is moved and not read again (`n_cache_reuse`). One thing stays: the engine compares tokens, and it often
cuts its own words into other tokens than the same words in a message. So it reads its last answer again. `reading()` in `engines/answer.py` measures all of this; it has not run on Windows yet. The time that the app names comes only from how fast this PC has read before.

**Memory before loading (W20).** `service/memory.py` adds up the parts before a model is loaded: the size of its files, the conversation (4 bytes for each layer, head and number
of a head, for every token of the context; the head of the file has these numbers), and working space. For the checked model that is 610 + 448 MB, and 1137 to 1163 MB were measured, so
79 to 105 MB of working space; the two larger models left 113 to 162 MB. The app counts 256 MB and a twentieth of the weights, which is a guess on the careful side: **only models up to 2.5 GB were measured**.
A model whose table of words is also its last matrix, in one of the types that `CPU_REPACK` takes, would have that table twice; none of the three is one, and the check above would show it. Pictures, graphics
cards and models with another kind of memory than keys and values are not covered; what the file does not say is left to the engine, which explains itself when it gets too little.
With little free memory the context gets smaller, in steps of 512 from 4,096 down to 2,048 tokens, and the person is told. Below that nothing is loaded, and the message stays in the box.

No code of Microsoft's C++ runtime is inside its files, and `tools/parts.py` refuses to make files to give out with an engine that has some. The C runtime, `ucrtbase.dll`, is the one of Windows.

`build.ps1` puts this engine into the app when it finds it in `out/engine`, and only if every file has the size and hash of `engines/built.json`, and takes out what `left_out` names there. An
app built without it is complete otherwise and says that it has no engine. The licence texts of what is inside llama.cpp are in `licences/texts/llama`.

`engines/window.ps1` (the label `window`) uses the whole app with the checked model, as an ordinary user without a network: it chooses the file, asks, stops, kills the
service and the app during an answer, and looks for the words of a temporary chat in every file of the app.
Run 51469368786 (0be9d23, the version that unloaded the model after each answer) showed on Windows: a question gets a real answer in the real window, the next question uses it, the first words
come after 3.5 to 3.9 seconds with 1.8 to 2.5 seconds of loading, a file whose rights the person may not change is refused in words, no engine and no changed rights are left after an answer, a crash
of the service, the end of the window and a new start, and the words of a temporary chat were in no file that could be read. Some files of WebView2 were locked and could not be searched. The long
question of that run got a short answer, so Stop and the end by force came with the next run.

Run 51474917467 (fe8053e, the model stays loaded) passed every point. On GitHub's machine, with 2 processor threads and this very small model, so these numbers say nothing about other PCs:

| What | Measured |
|---|---|
| First answer, with checking and loading the model | first words after 4.6 s |
| Next questions, the model still loaded | first words after 0.67 and 0.71 s, 19 to 20 tokens per second |
| Stop during a long answer | the page is ready after 0.15 s, the half answer is kept and marked |
| Ready for the sleep of the PC during an answer | 0.04 s |

It also showed, in the real window: one engine runs, in its container, seen from outside. While the model is loaded the container may read this one file, and that is on record. After sleep, a killed
service, closing the window and ending the app by force during an answer, no engine was left. The rights of the file were as before: at once, and after the end by force with the next start. The
half answer was there each time. The words of a temporary chat were in no file that could be read; some files of WebView2 are locked while the window is open.

Since then the script first lets the app get its model by itself: a message begins the download, Cancel ends it and holds after a new start, and the button begins it again. Then, with other data, a message
begins it, the firewall cuts the connection in the middle, and the rest up to the answer needs no press. Meanwhile
`engines/alone.py` looks whether the container of the engine reaches the network that the app has. Run 51709850723 passed this part: outside the network was reached, inside it was refused.

`engines/fence.ps1` tried the fence of `docs/proposals/engine-fence.md` with this engine and the small model, as an ordinary user with a working
network (run 51461898776, windows-2025, no graphics card). Every point passed: files, documents, another model, the internet, names, programs outside of
the container and starting a program were all refused inside. The engine inside loaded the model in 1.8 s (outside 2.7 s, which ran first) and wrote
13.5 tokens per second (outside 12.5, middle of three; the machine is shared, so this only shows that the fence costs nothing one would notice).
Afterwards the rights of all 750 files and folders were as before, byte for byte.

## The built-in engine

DENBOX AI comes with a model of its own (Qwen3 4B, in the extended edition Qwen3 8B as well) that does its own thinking. It is not a model for the chat.

- **Files.** `engine/manifest.json` alone says which files there are; it has the form of the one in the Mac app, and another model needs a change there and nowhere else. In the app they lie in `builtin\`, because `engine\` is llama.cpp. `tools/builtin.py` fetches them (`get`), puts them into the app (`put`), and writes the lines for the installer (`lines`). `tools/parts.py` refuses a release without them, or without a file that the manifest names.
- **Running.** `service/builtin.py`: a second llama-server in a container of its own, `DENBOX.AI.Builtin`, with a record of its own for the rights of its file. It is not started when less than its need and 1 GB, or a sixteenth of the memory, would stay free, and not while the person's model is being loaded. It goes when that model needs the room, when memory gets short, before the PC sleeps, and 75 seconds after the last question. There is never more than one model of its own in memory.
- **For the shared code.** `service/brain.py`, `broker.py` and `brainworker.py` are the files of the Mac app, byte for byte. `Engine.brain()` gives a `Brain` with this engine. `Engine.make` gives it the model, and `Engine.worker` runs it on a thread for `brain.py`; there is no second Python process, because the container already holds what the Mac's process keeps apart. A request that did not fit is told as a wrong request, not as a broken engine. The engine notes how long its start, the first answer and the last one took (`Engine.last`), as numbers in `engine-kept/times.json`, so that they are known after a new start of the app.
- **On a slow PC.** The limits come from these numbers. A decision may take three times what it took here before, 15 seconds at least and 120 at most, and 120 while nothing is known (`limit()`). All decisions about one event may take half as much again as a first one and five others, 90 seconds at least and 300 at most (`patience()`). What cannot come in time is not asked at all (`timely()`). A PC that was too slow is tried again after 10 minutes, and each time that it was too slow again after twice as long, up to a day.
- **The person goes first.** While an answer is being written, or something else of the person waits for the model, the engine is not asked, and what it was deciding is given up (`waits`). Nothing that a person waits for ever waits for it: the sentence that a rule has for the case without the engine stands at once. When it works for more than a second, the line below the message box says “A check runs in the background”, with the rest as its title: that one can go on, and how long a step takes on this PC when it is 5 seconds or more (`view()`). It is loaded only for a decision, only when enough memory is free, and it leaves after 75 seconds.
- **No download by itself.** While the built-in engine is there, a question does not start the download of a model for the chat, as on the Mac: a press does. Without the engine, or with a damaged one, it starts as before.
- **Installing.** The large files are stored as they are (`nocompression`) and written first; only then the older program goes. A large file that is there already, byte for byte, is not written again, and one that is damaged is. The installer looks for enough free space before it changes anything, and an installer in pieces first looks whether all of them lie beside it and those with the program are whole. Between the large files and the program minutes can go by, so an app that was opened again is closed once more before the old program goes.
- **After an update.** What has worked once keeps a second name in the data folder (`engine-kept`, a hard link, so it takes no room as long as the app has the same file). If the files of a new version are damaged or do not work on the PC, that one is used until the app is repaired. Only a decision in its form counts as working. An engine that gives none in two tries is not used again for a week, or until other files lie there. One that only ended by itself gives way until the next start; that counts for a week only if it happens again later, and not at all while memory is short. A copy of the ZIP on another disk than the data has no such second name.
- **Sizes.** GitHub takes no release file of 2 GiB (2,147,483,648 bytes) or more, so `package.ps1` makes none: an app that is smaller goes into one Setup.exe and one ZIP; a larger one gets files `Setup-1.bin` and so on beside Setup.exe, and a ZIP in pieces, of 1,900,000,000 bytes at most. `SHA256SUMS.txt` has the number of each piece and that of the whole ZIP.

Tried on 31 December 2026 on GitHub's Windows machine (an AMD EPYC with 2 cores and 4 threads, 16 GB, no graphics card), by an ordinary user without a network (`engines/second.ps1`): the real engine beside another one, each in its container, Stop, making room, and going back after a damaged update. With the true Qwen3 4B Q4_K_M and decisions of `brain.py` on made-up events:

| | First run | Second run, the same day, another machine under the same name (its processor was not noted) |
|---|---|---|
| Loading for the first decision; the file may still have been in the memory of Windows | 3.0 s | 3.4 s |
| First decision after a start, with it | 40.8 s; 1,344 tokens are read, 42 a second | 22.0 s; 85 a second |
| Later decisions, the middle one of five | 9.9 s; 192 tokens are read again, 39 a second, and 21 written, 8 a second | 5.7 s; 75 and 12 a second |
| Memory | 2.2 GB less were free; 3.0 GB are counted | 2.1 GB; 3.0 GB |
| The smallest model of a person, Qwen3 0.6B | 44.5 tokens a second alone, 44.1 with the engine at rest beside it, 27.8 while it decides | 56.5, 56.4 and 33.2 |
| A decision while that model writes | 12.7 s | 8.2 s |
| The person asks for something in the middle of a decision: until the engine is quiet | not tried | 0.7 s; 0.9 s in the first one after a start |

The two runs differ by nearly half, on machines that GitHub gives the same name. That is why the limits are not written down anywhere but measured on each PC: in the second run a first decision got 60 seconds, a later one 25, one event 93, and a new start of the app still knew it.

An answer of the person's model would come at about 60 % of its speed beside a decision, so a decision gives way to it. That is what the lower priority of the built-in engine is worth: in a run before, where both had the same one, it was a third (34.8 and 12.1 tokens a second). It is one kind of machine, and two runs. Not tried: a PC of a person, one with a graphics card, and a larger model of the person beside it.

### At its true size

`installer/trial.ps1` (label `engine-package`) makes the installer and the ZIP, tries them with `installer/check.ps1` as an ordinary user, and deletes them. Run 52986662338 of 31 December 2026, GitHub's windows-2025, was green with both files: one that is made up, of 1,870,000,000 bytes that cannot be compressed, and the public Qwen3 4B Q4_K_M. The made-up one cannot think, so that part shows the way of the files only.

| | Made up, 1,870,000,000 bytes | Qwen3 4B Q4_K_M, 2,497,280,256 bytes |
|---|---|---|
| Installer | Setup.exe, 1,890,364,883 bytes | Setup.exe 2,439,705, Setup-1.bin 1,897,559,808, Setup-2.bin 617,695,576 |
| ZIP | 1,901,598,270 bytes | 1,900,000,000 and 628,891,162 |
| The app without its uninstaller | 1,958,583,089 bytes | 2,585,863,425 |
| Making all of it | 73 s | 107 s |
| Installing | 15 to 18 s; 1,971,367,936 bytes more in use at most | 29 s; 2,598,977,536 |
| The same version again, nothing damaged: the large file is only read | 13 s; 10,600,448 bytes | 28 s; 10,604,544 |
| Repairing the damaged large file | 24 s; 1,879,166,976 bytes | 53 s; 2,506,498,048 |
| Over 0.4.0, the published version | 19 s; 1,880,809,472 bytes | 29 s; 2,507,554,816 |
| Back to 0.4.0 | 3 s | 5 s |
| Forward again: the large file is still there and is not written again | 13 s | 28 s |
| Uninstalling | 1.3 s | 1.5 s |
| Unpacking the ZIP | 27 s | 52 s |
| Reading every file and comparing it with SHA256SUMS.txt | 1.4 s | 2.4 s |

The installer of 0.4.0 does not know the large file, so after going back 1,870,038,048 bytes stay in `builtin\` until the next update or until the app is uninstalled; the uninstaller of 0.4.0 takes them along. The chats were the same after each step. The installer asks for all that it writes and 1 GB more, which was enough each time. With the other files as they are now, one Setup.exe and one ZIP are possible up to a model of about 2,058,900,000 bytes. Not tried: the disk, the virus scanner and SmartScreen of a person's PC, which can make all of this slower.

### For what it is asked, and how often

`brain.py` knows 13 kinds of decision: observe, request_context, return_evidence, propose_tool, run_workflow, request_research, request_deep, verify, recover, ask_user, wait, stop, complete. They are the answers that the model may give, not reasons to ask it. Only those that are possible at that moment are offered to it, and the host looks at every one again.

Whether it is asked at all is decided by rules, without a model. The list of the Mac app (`triggers.json`) is the one of this app, too. 30 of its 81 rules have a place on Windows, that is an event that this app can send, and only these stand on the page “DENBOX engine”. `tests/test_engineplaces.py` makes each of them begin in the real service. The others are about parts that are not here: tasks in the shell and in the browser, voice, the local API, planned tasks, files that a model makes, a page that is loaded again. Four more, about a model that is quiet or hangs, are not here because the replies look after it alone (docs/REPLIES.md).

Two of the 30 may ask the engine, and only after their plain way did not help. **As the app is given out, neither does:** `passed` in `engine/manifest.json` names the rules in which this model has shown that it helps, and the list is empty, as on the Mac. The rules, their buttons, the memory and what worked before go on without it.

| Rule | When | What it may point to |
|---|---|---|
| errors | the same error of the app five times in ten minutes | the button “Let go of the unused model”, a text of the help, or nothing |
| asked_often | the same request four times | a text of the help, or nothing |

The engine does nothing by itself. It reads what the program wrote and the help of the app, and points to a text or offers a button. A repair begins with a rule or with a press, never with a decision.

How often that is on an ordinary day is **an estimate, nobody has counted it**: on most days never. After an installation or an update there is one decision as a trial.

### Joined to the service

The parts of the Mac app run here as they are, byte for byte. `tests/copies.json` has their sums. One command takes them all anew, and one says whether they are still the same:

    python -X utf8 -B tools/copies.py take <folder of the Mac app> [commit]
    python -X utf8 -B tools/copies.py check

The engine and version 0.23.1 stand on two lines of the Mac app that are not joined there yet. Three files have something from both: `gate.py`, `redact.py` and the help. The command joins them with git, from the last version that both lines have, and stops if they contradict each other; `joined` in `tests/copies.json` names them. Once the Mac app has joined them, its own file is taken.

| Runs as it is | Has a Windows side |
|---|---|
| `events.py` with `triggers.json`, `mend.py`, `enginectx.py`, `enginepace.py`, `enginepage.py`, `experience.py`, `enginelearn.py`, `specialist.py`, `dataset.py`, `live.py`, `sources.py`, `robots.py`, `redact.py`, `gate.py`, `pages.py`, `ledger.py`, `broker.py`, `brain.py`, `brainworker.py`, `enginefile.py`; in the page `engine.js` | `enginehost.py`, the same file: `service/enginewin.py` stands above it and gives the ways of this service. What is asked, saved, drawn and ended goes through `answers.py`, `denbox_service.py` and `turnwin.py`, as without the engine |
| | `macpace.py`: `service/winpace.py` reads the same numbers from Windows. Windows says nothing about heat and has no word for short memory, so both are “not known”, and more room is kept free |

**Messages.** `contracts/bridge.json` has them: `engine`, `learn`, `chosen`, `seen` and `engineSave` from the page, `pageLook` and `engineSays` to it. The place of a saved file comes from a window of Windows, never from the page. Only the service allows something: the page can ask for a switch, and a decision of the engine can switch nothing on.

**Two switches**, looking things up and asking an AI outside, are off at the start and stand for themselves: neither opens the other, and no setting of the chat opens one of them. The second one is on the page only when a rule of the app can use it, so not now. A third one, learning from examples, is not here, because this app trains nothing.

**What worked before.** When a press of the person repaired something, and the proof was seen, the same button is offered at once the next time, without a model. The page shows these ways, and each can be switched off or forgotten.

**Without a connection.** When an answer had to do without the internet, its question can be kept until there is a connection, if looking things up is switched on. An ordinary answer is never offered for that.

**A repair that this app does not have is not offered**, neither to the engine nor in the page.

**A temporary chat** leaves no words: not in the history, not in the record of the rules, not in the ledger, and the engine does not read it.

**The ledger.** `service/ledger.py` is the file of the Mac app, byte for byte, and the one place that says what became of a step that has an effect. `service/effects.py` joins it to Computer use in Notepad and the calculator: a step stands on the disk before the window hears of it; it is confirmed only by what the window then showed; and what was cut off is unknown, also after a crash, and is not done again by itself. If it cannot be written down, it is not done. No typed text is in it. Its file is `ledger\ledger.jsonl` in the data folder. It is in no backup, the names in it go with their chat, and all of it goes with “Remove data from this PC…”, chats. Forms, “Do the rest”, and the steps of the chat agent still have the files from before it (`webforms.py`, `rest.py`, `gate.py`); they come to the ledger with the next import of these parts from the Mac.

In this table, “unit tests” of the Mac are those of its repository. The Windows column says what the app does; the last one says how it was seen, and on what. The runs are on GitHub's windows-2025, not on the PC of a person.

| Capability | Mac | Windows | Seen on Windows |
|---|---|---|---|
| The engine in the package, offline, nothing to set up | manifest and files; Qwen3 4B on an M4 Max | the same manifest; in a container of its own without a network | real engine, run 53063696572; as an installer and a ZIP at true size, run 53063704891 |
| The first decision after a start, a later one | 2.2 to 3.0 s; 0.65 s | 23.5 s; 5.8 s (41.4 and 9.9 s in run 53063696572, on a slower machine) | real engine, run 53060909460 |
| Gives way to the person | yes; the person's model keeps 58 % of its speed beside it | yes, after 0.6 to 0.7 s; 61 % | real engine beside a real Qwen3 0.6B, run 53063696572 |
| Memory | counts the pressure that macOS tells | counts free bytes; no pressure and no heat are told | real engine: 2,063 MB less were free, 3,033 MB are counted |
| Rules that watch | 81 | 30 of the same list; a model that is quiet is looked after by the replies | each of the 30 began in the real service with made-up faults, `check` run 53071122692 |
| An answer that is saved and not on the page comes back | yes | yes, by drawing the chat anew; the page itself is not loaded again | made-up fault, real model of the person, run 53063696572 |
| An answer that broke off, came empty, repeats itself, or has no room | goes on or asks once more | the same; a circle is ended by `answers.py` itself, and nothing is asked again after it | a real circle of Qwen3 0.6B, run 53063696572; the others with a stand-in |
| A text that could not be saved | saved later | the same | a stand-in for the full or locked disk, `check` |
| Let go of an unused model, start the engine of the chat anew | yes | yes, after a rule or a press | real models: 7.6 s, run 53002607217 |
| Load the page again, voice, local API, planned tasks, safe mode, leftovers, making a file again, downloads | yes | no: not offered. A download goes on by a press or by itself, as before | – |
| What became of a step that has an effect | the ledger, for all of them | the same file, for steps in a window. Forms, “Do the rest” and the steps of the chat agent follow | real files and programs ended by force, a made-up window, `check` run 53063582429 |
| A way that worked before | offered at once | the same | the engine's button, pressed once and offered again, run 53063696572 |
| Steps of a task: failed, in doubt, repeated | said and asked | no: a looked-up message says in its answer how it ended. Only a yes that nobody sees is called to mind | unit tests |
| Memory: corrections, preferences, examples, with view, change, export and removal | yes | the same file | one correction reached a request in another chat, real model of the person, run 53063696572 |
| Looking things up, while the connection is there, and later when it was not | yes | the same file, the browser of the app | only the wanted question went out. The browser of the app then read three real pages and kept “Release date: Oct. 2, 2023” from python.org with its source, its time and an end, run 53071208909. In that run the list of results was made up. In run 53076715905 nothing of it was: the app’s own search found pages of Wikipedia, its browser read two of them, and one fact was kept. Wikipedia refuses several pages at the same moment and gives them one after the other, so they are read one by one; the first page of each search was still refused, twice |
| Asking an AI outside, after a yes to the exact words | yes | the same file. The app that is given out has the web only, because it has no cloud answers, and no switch for an AI service, because no rule can use one yet | the card with the exact words, run 53063696572; an AI service was not asked |
| Learning from examples | keeps them, and trains with a switch and a yes | keeps them; there is no training on a PC | – |
| An update of the engine that does not work | the kept one takes over at once | the same | real engine, made-up faulty update, run 53063696572 |
| The page “DENBOX engine” | yes | the same file | the real window with the real service without a model, `check` run 53063582429 |

### The seven demonstrations

Played by `engines/demos.py` in run 53063696572 and again in run 53076715905, by an ordinary user, with the true Qwen3 4B Q4_K_M as the engine and Qwen3 0.6B as the model of the person. The page is a stand-in that draws and answers as `engine.js` does; the service, the database, the containers and both models are the real ones.

| | Seen | Made up | Not shown |
|---|---|---|---|
| 1. Without a network, nothing set up | as given out the engine is not asked, and the button of the rule stands. For the trial it counted as if it had shown that it helps: it decided in 31.8 s, chose “ask the person” and pointed to no button. The button of the rule was pressed, the unused model went, and the next time the same button was there at once without the engine | the error that came five times | a repair that the true 4B itself pointed to |
| 2. The model of the person stays theirs | both answers are by the chosen model, also after a new start | – | a stronger internal route: this edition has one engine |
| 3. Recovery by itself | the answer came back and the model was asked once; a real circle was ended, with what came before it kept (run 53063696572; in run 53076715905 the model went round in none of eight questions) | the lost drawing | a program that ends by itself with the real models; that is in the tests |
| 4. Learning from a correction | it reached a request in another chat, by the memory alone | – | a training: there is none on a PC |
| 5. From offline to online | in flight mode two questions waited; afterwards only the wanted one went out, with nothing of the chats in it. The app’s own search found the pages, its browser read two of them at Wikipedia, and a fact was kept with source, time and end (run 53076715905) | – | the first page that was asked for, which Wikipedia refused twice, and a scientific paper, whose address leads on to another site. Whether the fact answers the question well was not judged |
| 6. An update that does not work | it was not taken, the one from before decided in 33.9 s, and the model of the person answered | the update | – |
| 7. A failure that nobody described before | the engine read it and left it to the person: 62.5 s. The person sees the exact words before anything is looked up, and then quotations from two pages that the app’s own search had found (run 53076715905) | the error | a page that leads on to another site, where the app does not go by itself. One failure is no procedure, and none is kept by itself |

Not tried anywhere: the PC of a person, its virus scanner, a graphics card, and a larger model of the person beside the engine.
