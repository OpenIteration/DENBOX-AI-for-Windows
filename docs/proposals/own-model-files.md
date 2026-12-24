# Opening a model file that is not on our list

Today the app opens only the files under `MODELS` in `service/backends.py`, byte for byte. A person's own GGUF file is refused in words. This says what has to be true before that rule can go.

A GGUF file is data, but the engine that reads it is C++ and has had faults in reading such files. So a file from anywhere counts as hostile: it may take over the engine.

**True already** (runs 51461898776 and 51474917467 on GitHub's Windows Server 2025)

- The engine runs only in a container without a capability. Seen there: a program in its place could not read or change the files that were tried, reach a site on the internet, look up a name, reach a program on the same PC outside
  of the container, or open the process of the service. The engine itself may start no program; the go-between beside it may, because it starts the engine. Not tried: other devices in the network of the PC. When Windows does not
  allow the container, nothing starts.
- The container may read one model file, and only while it is loaded.
- What comes out of the container is limited in length and checked, and the page shows it as text.

**Missing**

1. **A hostile engine, not only a polite one.** So far a small program tried the way out of the container. Needed: the go-between is replaced by one that sends wrong, endless and damaged messages, through the real
   service. It must end in a sentence, with no engine left and the rights of the file taken back.
2. **Limits for what it uses.** The Job Object ends the engine with the app, but sets no limit. Needed: a limit of memory from the estimate, so that a wrong header cannot fill the PC, and an end when loading takes too long.
3. **What stays in the container.** Its own folder outlives a run. Needed: it is emptied after each model, so that one file cannot leave something for the next.
4. **Damaged files.** A set of made-up files goes through `service/doctor.py` and the engine on GitHub's machine: cut off, wrong lengths, huge counts, odd templates. Each must be refused in words.
5. **Models we do not know.** The template in the file decides who speaks and where an answer ends. Needed: the test answer before a model can be chosen, as after a download, and words that say that nobody has tried this model.
6. **Fixes in time.** Somebody watches the security notes of llama.cpp, and a new engine can be built and given out within days. That is a duty for as long as the app exists, so it is not promised until it is settled who does it.

**Order.** 2 and 3 are small. 1 and 4 need one run of the label `engine-fence`. 5 uses what the download has. 6 has to be settled first.
Until then nothing changes, and there is no switch to get round the rule.
