# From Send to the answer

What happens to a message, who decides when something on its way breaks, and what the person sees. The contract is the same as in the Mac app; the files that decide, `service/replies.py` and `service/said.py`, are the Mac app's own, byte for byte (`tools/copies.py replies`).

## Who looks after what

| Part | Notices | May do |
|---|---|---|
| `service/replies.py` | nothing by itself: it gets events and gives commands | decides everything about one answer |
| `service/replywin.py` | what the model does, whether the answer was saved and drawn | begins, ends, shows again, as `replies.py` says |
| `host/Watch.cs` | a service that is there and does not answer | ends the service. Starting it again stays with `MainWindow.Ended`: three times in five minutes |
| `host/adapter.js` | a message without a receipt | asks for the receipt, puts the text back |

The window looks at the service alone, the service at the model alone, so the two never do the same repair.

## The way of a message

1. The page gives each message a number, `mid`. The service writes the receipt in the same step as the message. The same number again brings the same receipt and begins nothing; with other words it is refused. A receipt holds no words, only a mark of the words that the chat keeps of it, and goes with its message. What was left out of a message, such as a card number, is not in the mark: the same number with the same kept words is the same message, also after a new start. Receipts of temporary chats are never written down.
2. Without a receipt the page asks after 2 seconds (`askStatus`) and offers after 8 to put the text back. It stands before what was typed since, never in its place. After a new start of the service it asks at once.
3. While nothing comes, one line above the message box says what is known. It is not part of the chat: it is in no copy, in no question to a model and is not read aloud with an answer.
4. If the model ends, goes round in circles, says nothing or stands still, the same model is asked once more, within the same message. An answer that only seems to repeat itself is not ended: the line says so, with Stop, and goes as soon as something new comes. That is one try for all reasons together. A model in another program or in the cloud is never asked again by itself, and after three failures in ten minutes none is.
5. A step that reaches beyond this PC, such as a form that is sent, is known only from the record that the gate writes before it lets the step out (`gate.py`), and from the ledger of the app where there is one (`Keeper.known_steps` asks it, in the words of `replies.ledger()`, and writes nothing into it). A step that stands in only one of the two counts as well. A receipt says nothing about it, and what a model says about it changes nothing. As long as its end is not known, nothing of this message is tried again, and the line says so. If the end is found out later, that is said, and nothing begins.
6. The words of a model leave through one function, `answers.out()`: what is drawn, what is kept of a half answer, what is saved and what a lookup answers. What is saved is what was shown, and a saved answer that is shown again goes through once more. The built-in engine has a rule of its own for an answer that is not on the page (`not_shown`). For every answer that the keeper knows it does nothing by itself: the keeper shows it, writes that into the counts of the rule, and keeps to its switch.
7. Stop, a deleted message and a withdrawn permission come first: what waits is dropped, and what comes late is not taken.
8. A saved answer that the page has not confirmed is sent again after 3 and 6 more seconds, then once as plain text. No model has to do with it.
9. “Why aren’t you answering?” is answered at once from what was measured, and is no message of the chat. “What happened?” is, unless an answer is on its way or the last one went wrong: it could be about a story. “Stop”, sent while an answer is on its way, is Stop.

## Switching it off

“What happened?” below such a line shows what was noted about an answer (times and kinds of events, no words of the chat), can delete that, and has the switch for the second try. Off, nothing is asked again by itself; the line, Stop and showing a saved answer stay. A rule of the DENBOX engine that was switched off counts here, too.

## What is not kept

After a new start of the service nothing of an open answer goes on. It stands in the chat as interrupted, the line says so with its buttons, and the person decides. How the last 50 answers stood, with their lists of events, is kept in the settings (`reply:<number>`), without a word of the chat. Of a temporary chat nothing is kept, a deleted message takes its row along, and a backup that is brought back brings none.

## Tests

`tests/test_replies.py` runs the real service with a made-up model, window and page that lose, double and stop messages on purpose. `contracts/cases.json` has the cases for the messages and for `Watch.cs`, for Python and C# alike.
