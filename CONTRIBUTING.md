# Working on DENBOX AI for Windows

Ideas, questions and faults are welcome as [issues](../../issues). For a security problem, read [SECURITY.md](SECURITY.md) first.
For a larger change, please open an issue before you write it, so that nobody works for nothing. What you contribute is under the [MIT License](LICENSE).

## Build and test

You need 64-bit Windows 11 and PowerShell 7. Nothing is installed: the scripts download the tools named in `parts.json`, compare them with their hashes, and work in `out\`.

```
.\build.ps1                                                builds the app into out\app
.\out\app\runtime\python.exe -X utf8 -B tools\tests.py     runs the tests of the Python part
```

This source has run only on GitHub's Windows Server 2025, never on a PC that people use. Your PC needs Microsoft's Visual C++ Redistributable (X64) to run it. A copy built this way has **no model engine**, and says so: the engine is a build of our own, which `engines\build.ps1` makes on GitHub's machine.
`check.ps1` goes further. It uses the real window, changes the firewall and makes a Windows user for a moment, so it is meant for GitHub's throwaway machine and **not for your own PC**.

`package.ps1` makes the installer and the portable ZIP into `out\dist`. It needs the model engine in `out\engine` and stops without it. It signs nothing and publishes nothing. `installer\check.ps1` tries both files and makes a Windows user for that, so it, too, is
only for GitHub's machine.

## Rules

- `upstream/` holds files of the Mac app, unchanged except for what `UPSTREAM.json` names under `changed`. A change to them belongs in [DENBOX-AI](https://github.com/OpenIteration/DENBOX-AI). What Windows needs differently goes into `host/`, `service/` or `words.json`.
- A message between page, host and service is described in `contracts/bridge.json` first.
- A download, package or library needs its hash and its licence in `parts.json`.
- Say what you tried, and where. "Passed" is for what somebody saw pass; what was tried with stand-ins, or on a Mac, is called that. The rows of `parity/parity.json` follow this, too. After a change there, or of the version, run `parity/audit.py` and `parity/abilities.py --write`: the second makes the list of what the app can do for its built-in engine, only from rows with a run.
- Never make a test, a limit or a refusal weaker to get a change through.
- No chats, names, keys or paths of real people in tests, texts or pictures.

## What the card numbers mean

Comments and documents name cards such as W17 or W34. A card is one piece of work in the plan of this project, and `W` stands for Windows. The plan itself is not in this repository, and you do not need it: a number only
says which texts, scripts and rows of `parity/parity.json` belong together. In that table `F` rows are features of the Mac app, and `X` rows were added while the Windows version was made.

## Checks on GitHub, for whoever may set labels

The check `check` builds and tests every pull request and every push to `main`, on three machines at the same time: two run one half of the Python tests each, one uses the app. Its last job, `windows`, is green only when all three are. The others are long or download models, so they start only when a label is set on a pull request, or by hand. No workflow publishes anything: none makes a release or a tag. Only `package` keeps a built app, for 7 days.

| Label | What it does |
|---|---|
| `engine-build` | Builds the model engine from its source, about 497 MB of downloads. It can also be started by hand; started on `main`, its result can be used by the checks of all pull requests |
| `window` | Uses the whole app with the real model, 639 MB. It can also be started by hand |
| `engine-fence` | Tries to get out of the container of the engine. It can also be started by hand |
| `engine-second` | Runs the built-in engine beside the model of a person, both with the real engine and the smallest model, 639 MB. It can also be started by hand |
| `engine-real` | The same, and measures how long the true built-in engine needs for a decision, 2.5 GB more |
| `engine-package` | Makes the installer and the ZIP and tries them (`installer/trial.ps1`), once with a made-up model file of 1,870,000,000 bytes and once with the true one of the manifest, 2.5 GB, in pieces. Neither is kept; only pictures and logs are |
| `engine-answer` | Asks two larger models, 1.8 and 2.5 GB, and measures how fast they are. It can also be started by hand |
| `commands` | Gives the two larger models the test for Computer use, for up to 80 minutes, and lets the largest one work in the calculator and Notepad of Windows. It can also be started by hand |
| `engines` | Compares model engines |

`package` has no label: it is started by hand on `main`. It makes the installer, the portable ZIP and `SHA256SUMS.txt`, tries them as an ordinary user, and keeps them as files of its run for 7 days. Whoever is signed in to GitHub can download them; they are no release.

**Read a stranger's change completely before you set a label or allow its checks to run, and look again after every new commit.** All of these run the code of the pull request, also its changed scripts and workflows. They get no
secrets and may only read the repository. The machine they run on has a network, though, and what they print is public.
