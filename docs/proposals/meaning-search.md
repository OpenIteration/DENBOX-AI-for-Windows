# Finding documents by meaning on Windows

Knowledge on Windows finds passages by their words. The Mac app also compares the meaning of sentences, with a model that is a part of macOS. Windows has no such part that every PC has. This says what would bring it, and what to decide. For the first preview it stays like this, and the app says so.

**What is missing without it.** A question in other words than the document finds nothing: "What do we pay for the flat?" does not find "rent". Then DENBOX AI says so, and that it searches by words. Nothing is made up.
Measured with 30 made-up questions about 8 made-up documents and the code of the Mac app: by words, 24 questions find something. For 15 of these the first passage is the same as with the search by meaning.
The search by meaning always gives six passages, also for a question that has nothing to do with the documents, so it needs more care from the model that answers. The set is small and shows no more than that.

**Proposal: a small model for sentences, run by the engine that is there already.**

1. `llama-server` can turn text into vectors (`--embedding`, `/v1/embeddings`). So there is no new program and no new library, and the model runs in the same closed container. To be seen on our own build first.
2. The model is one more GGUF file on our list with its hash, and is downloaded only after a yes, on the page Knowledge. Until then the search goes by words, as now.
3. The vectors go into the table `sentences` of the Mac's database, but not beside those of the Mac: vectors of two models cannot be compared. The database has to say which model made them. That is a change in `knowledge.py`
   of the Mac app: today it knows one model, and takes `numpy` for the comparison. A column for the name of the model, and a comparison without `numpy`, would let both apps use the same file. Documents from the other app are then found by words until they are read again.
4. The model for sentences and the one for answers are not in memory at the same time on a PC with little of it: vectors are made while documents are added, and one for each question.

**Candidates.** From memory, not looked up: names, licences and sizes have to be checked at the source before anything is chosen.

| Model | Licence | About | Speaks for it, and against |
|---|---|---|---|
| multilingual-e5-small | MIT | 120 million parameters, 384 numbers for a sentence | small, many languages; needs the words "query:" and "passage:" before each text |
| Qwen3-Embedding-0.6B | Apache 2.0 | 600 million parameters | the maker offers GGUF, many languages; as large as the model that answers, so slow on an old PC |
| all-MiniLM-L6-v2 | Apache 2.0 | 22 million parameters | the smallest; English only |

First to be tried: the first one, because of its size and languages.

**To be measured before a decision**, on GitHub's machine and on an old PC: seconds for 100 pages, memory, and with at least 100 questions in two languages how often the right passage is among the first six, by words, by meaning and by both.

**Still to be decided:** whether a second download, of some 100 MB or more, is worth it, or whether the search by words is enough for the first version. Nothing of this is begun.
