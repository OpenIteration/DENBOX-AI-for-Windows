# A pipe for a companion

**A proposal. No program offers this today, PerfLimiter included, and nothing in DENBOX AI uses it.** It shows what DENBOX AI would need before it may ask
another program for its state or for a change. `tests/companion.py` plays both ends, `tests/test_companion.py` tests it. The lines are tested everywhere,
the pipe itself only on Windows. A pass there says nothing about PerfLimiter.

## Who may talk

| | |
|---|---|
| Name | `\\.\pipe\DENBOX.Companion.v1.<SID of the person>`. All people who are signed in share one list of pipes, so each has a name of their own |
| Who makes it | The running companion, because only that knows the state. It must be the first with this name; if the name is taken, it offers nothing |
| Who may open it | Only the same person: the pipe's rights name nobody else. Programs of a lower level, such as a browser's sandbox, and other computers are refused |
| What DENBOX checks | Before the first byte: does the program behind the pipe run for the same person? A stranger could have taken the name first |
| What the companion checks | The same about the program that asks |
| What it may learn | Who asks. It cannot act in DENBOX's name (`SECURITY_IDENTIFICATION`) |

These checks are about people, not programs: any program of the same person can ask, and can play the companion. DENBOX must therefore show the state as
what the companion says, and never build a protection on it.

## What is said

One line of JSON each way, then the pipe is closed. A question has at most 1,024 bytes, an answer 4,096. DENBOX waits 2 seconds.

```
{"v": 1, "ask": "status"}
{"v": 1, "status": {"app": "…", "version": "…", "profile": "ai", "since": "2026-12-23T10:00:00Z", "power": "plugged in",
                    "now": {"cpu_max": 100, "boost": 1, "preference": 20, "awake": true}, "ends": "when the app ends"}}
{"v": 1, "ask": "choose", "profile": "ai"}
{"v": 1, "ask": "release"}
{"v": 1, "no": "version"}          or "question", "declined", "nothing"
```

- `now` is what the companion has just read from Windows, not what it has set.
- Each field must be there, of its kind, and no other. Everything else is no answer.

## When versions do not fit

`v` must be exactly 1 on both sides. The companion says `"no": "version"` and does nothing. For DENBOX any other version is as if there were no companion: it
shows the way by hand, sends nothing that could change something, and works as before.

## A change

1. The person says yes in DENBOX.
2. DENBOX asks for the state. Without a good answer it stops here.
3. DENBOX asks for the profile, and the companion asks the person in its own window. Any program of this person could have sent the line, so the yes in DENBOX is not enough.
4. DENBOX asks for the state again. Only if that shows the profile and its settings does DENBOX say that it is on. The answer to step 3 counts for nothing.

On battery the profiles Gaming and Local AI leave the processor as it is; then only the profile and `awake` are compared.

## Giving it back

A profile chosen over the pipe is lent, not given. The companion keeps what was on before and puts it back:

| When | How the companion knows |
|---|---|
| The work ends, or the person presses Stop | DENBOX sends `release`, then asks for the state |
| DENBOX stops working | The program that asked has ended |
| DENBOX says nothing any more | 30 seconds without a `status`. While DENBOX wants the profile, it asks more often than that |

A choice that the person makes in the companion ends the loan, and nothing is put back over it. Choosing and giving back set the profile and nothing else: what
the person has chosen for fans and graphics card stays. **All of this is simulated** (`Loan` in `tests/companion.py`, on a made-up PC with a made-up clock).
No companion does it, and the pipe's program has never watched a real process end.

## Not solved

- DENBOX does not check which program answers, only whose it is. The release of PerfLimiter that was read is not signed, so there is nothing to check it by.
- Nobody has tried it with two real people signed in at the same time. The tests take the part of the other person by its SID.
