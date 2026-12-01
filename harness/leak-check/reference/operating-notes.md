# leak gate, operating notes

節: 既知の warn / 自分の commit で踏む形 / gate の効きの測り方 / 検出器が見ない面 / repo 単位の解除

What the scanner does that reading its source does not show. Open this when running the gate over a repository, not when changing the scanner.

## 既知の warn
A detector's own synthetic secret fixture carries a `leak-ok` with a reason. A home-path fixture takes a placeholder such as `/Users/user`.

## 自分の commit で踏む形
The usual way a HOMEPATH lands is pasting a guard's or an error's real output verbatim into a tracked file. Relativize to `~` before pasting: if the claim is that the root was HOME, `~` carries it unchanged.

The surface moves. Pasting into `bugs/` is one form; writing a manual from a tool run is another, where a CLI's JSON and status output carry HOME in `cwd` and `socket`. Neither is visible while writing, and both surface when the scanner is run by hand or before a push.

Run `--tracked` again at the end of the run. The gate is passed only when the post-repair pass is also seen.

## gate の効きの測り方
Measure by direction, not by count. When every hit is a string already committed at HEAD, that gate has prevented no new leak, whatever the number is.

## 検出器が見ない面
DATAFILE classification names an extension and never opens the file. A spreadsheet gets expanded every time and checked against real account numbers and real names. The scanner also holds no pattern matching verbatim customer speech, so its silence is not evidence of absence.

A PII scrub misses sibling renderings. The machine-readable side (tsv, json) gets untracked while a human-facing `.md` of the same content stays, and no detector reports it. What finds it is reading the scrub section of `.gitignore` and looking once, per line, for a same-named file with a different extension.

## repo 単位の解除
A word on the global denylist can be legitimately present in a given repository, such as a customer name in the minutes and ledger that track it. Do not remove the word from global: place `<repo root>/.leak-denyexempt` and release it for that repository alone. `leak_scan.sh doctor` lists it at the run's entrance, because C0 stops without it.

No git hook runs the scanner: `sh leak_scan.sh doctor` reads the declaration files and the identity, and `install` creates the global denylist. A hosted repository's push is scanned by `repo_policy.publication_scan` before the push scripts push, and its admission (`todo_v3.py admit`) scans the Spec and the adoption's text before writing anything. A local repository's admission does not.
