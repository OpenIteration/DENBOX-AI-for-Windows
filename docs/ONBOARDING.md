# First start on Windows

Somebody without a model sees one sentence and one button, **Download and start chatting**, with the size on it. Opening the app and typing download nothing.
Or they just write: a message that no model can answer starts the same download, and the line above the message box says so before it is sent. The question
stands in its chat with the progress, Pause and Cancel under it. When the model has passed its test answer, the question is answered without another press.

This is the page of the Mac app. Its [own description](https://github.com/OpenIteration/DENBOX-AI/blob/main/docs/ONBOARDING.md) has the sentences; here is what decides on Windows
(`service/download.py`, `service/pick.py`, `waiting()` in `service/answers.py`), and where it differs.

## What starts nothing by itself

| When | Then |
|---|---|
| Cancel was pressed, or the model was deleted, also with "Remove data" | Nothing starts any more, also not after a restart, until somebody presses the button |
| Paused | It waits for Go on |
| Windows calls the connection metered | The size and one press. A download that has begun waits there, and goes on by itself on another connection |
| Less than 6 GB of storage would be left, or too little memory is free | The reason. It looks again by itself; a press may use the storage down to 2 GB |
| A model was chosen and is missing or damaged, or its program does not answer or was disconnected | The reason and the button. The choice is never replaced by itself |
| A temporary chat | The text stays in the message box, because a waiting question would be on the disk |
| No internet | The question waits, and the download begins when there is a connection |

A question that waited goes by itself only to a model inside DENBOX AI, never to Ollama or LM Studio. For those it takes a press.

## Which model

Only models that passed `engines/answer.ps1` on Windows are on the list (`MODELS` in `service/backends.py`). Out of these the largest one is taken that has room.

## Where this differs from the Mac, and why

- **The processor decides, not the graphics card.** The engine of this version runs on the processor alone. A graphics card is named under "More choices" as not used, and never raises the choice.
  A model of more than 3 GB needs 6 cores, one below that 4 cores, and both need AVX2. **This is a careful rule and not a measurement** of people's PCs: a machine with
  other cores is faster or slower.
- **A third of the memory**, and no more than is free now. On the Mac the limit is 80 % of the memory, because macOS and the graphics chip share it in another way. A PC often has other programs open, and
  Windows gets slow when it has to move them to the disk.
- **What that gives**, with the memory that Windows usually shows: Qwen3 0.6B needs 1.3 GB, 1.7B 2.5 GB, and 4B 3.3 GB ([how that is counted](ENGINES.md)). So a PC with 8 GB gets 1.7B, one with
  12, 16 or 32 GB gets 4B, and any of them a smaller one when less than that is free at the moment. A PC with 8 GB whose graphics chip keeps more than half a gigabyte for itself gets 0.6B, and one that shows less than 9.8 GB gets 1.7B.
- **A chosen model that is gone is never replaced**, also when its folder was only moved. It may be on a disk that comes back.
- **GB are counted as in Windows**, 1,073,741,824 bytes, so a file has the size here that File Explorer shows.
- **The memory button is hidden.** What it shows on the Mac is read from macOS. For Windows this is not made yet.
- **No connection to PerfLimiter.** It cannot be asked for a limit on Windows, see [perflimiter.md](proposals/perflimiter.md).

Which of this was seen on Windows is in [parity.json](../parity/parity.json), F35.
