# 2026-07-25 leak_scan: stop passing while not looking (enumeration, published blob, skip ledger)

## What happened

`leak_scan.sh` enumerated its scan set with plain `git ls-files` and plain
`git diff --cached --name-only`, and `hooks/pre-push` did the same with
`git diff --name-only` / `git ls-tree -r --name-only`. Git's `core.quotePath`
defaults to `true`, so any path containing a non-ASCII byte comes back as a
double-quoted, octal-escaped string: `"\346\227\245\346\234\254\350\252\236.md"`.
That string does not name a file on disk. The scanner's `os.path.exists(f)`
guard then dropped the entry, silently, and the gate printed `GATE: pass`.

Measured on a client repository whose `core.quotePath` is unset, 664 of 842
tracked files returned escaped: 79 percent of the tracked surface was never
read while the gate reported clean. Two other repositories were unaffected only
because a local git config happened to be set. That is the actual defect: the
instrument's coverage depended on per-machine configuration and gave no signal
when the configuration was absent.

Three independent audits (`firstmate/data/gate-audit-1..3`) then examined the
whole gate rather than that one bug. They converged, without coordination, on
the same three priorities, which became the scope of this change:

1. Path enumeration (the quotePath class, generalised to every enumeration
   path and every C-quoted character, not only non-ASCII).
2. The scan reads the working tree rather than the object being committed or
   pushed.
3. There is no skip count, so every skip path is invisible.

## Why it stayed invisible

A leak gate has two ways to report zero, and they printed identically:

- the detectors ran over the subject and found nothing, and
- the subject never reached the detectors.

`[DENY-INSTRUMENT]` already separated those two readings for one detector (an
empty denylist is not a clean DENY result). Nothing did it for the scan set as
a whole, which is the larger hole: a dead detector loses one category, an empty
scan set loses everything at once and still exits 0. Every skip in the scan
loop was a bare `continue`, so `hard == 0` printed `GATE: pass` whether the
gate had looked or not.

This is an instance of the failure shape TODO already names ("a measurement
that renders 'instrument absent' as a real value"), found in the harness's own
gate.

## What changed

Enumeration, on all three paths (tracked, staged, push diff):

- `git -c core.quotePath=false … -z`. The config is forced per invocation, not
  requested of the repository. Telling repositories to set
  `core.quotePath=false` was rejected explicitly: it leaves the instrument
  dependent on configuration, which is what made this invisible. It is also
  insufficient on its own, since git 2.50 still C-quotes a tab without `-z`.
- The shell/Python handoff is NUL-delimited end to end, so a path containing a
  newline or a tab cannot split a record. `--files-from` still reads a
  newline-delimited list when the file contains no NUL, so older callers keep
  working.
- Enumeration now carries mode and blob oid, not just the path
  (`ls-files -s -z`, `diff --raw -z`, `ls-tree -r -z`). Mode makes a gitlink
  identifiable; oid is what makes reading the published object possible.
- Paths are decoded with `os.fsdecode`, preserving the real on-disk bytes
  through surrogateescape, so a path that is not valid UTF-8 still opens.
- `pre-push` dropped its `sort -u`: BSD `sort` has no `-z`, and a line-oriented
  sort would re-introduce the newline split it was there to help avoid.
  `leak_scan.sh` de-duplicates the list itself.
- `--staged` includes `R` and `T` in its diff filter. With `ACM` only, a
  rename-only commit produced an empty subject and passed without reading
  anything.

Content source, the second converged priority:

- `--staged` and `--auto` read the index blob; `--records-from` (the new
  pre-push interface) reads the blob of the commit being pushed. Content comes
  from `git cat-file --batch`, fed oids only, so the batch protocol cannot be
  broken by a path containing a newline.
- `--tracked` and explicit file arguments still read the working tree, falling
  back to the object when the file cannot be read from disk. That closes
  sparse-checkout, deleted-on-disk, and permission-denied holes; the fallback
  count and the affected paths are printed.
- `pre-push` refuses to run against a scanner too old to accept
  `--records-from` rather than silently degrading to the working-tree path.
- `pre-push` now always invokes the scanner. Previously an empty file list
  skipped it entirely and the hook exited 0 having printed no `GATE:` line.

Reporting, the durable half:

- `[SCAN-SET] 列挙 N 件 / 本文走査 S (読んだ中身: object x, 作業ツリー y)` prints
  on every outcome, including `N = 0`.
- Every skip path increments a named counter. The invariant is that no
  `continue` in the scan loop leaves without accounting for itself. Reasons:
  binary data file (by extension), binary skip (NUL in the first 2 KiB of an
  unknown extension), submodule/gitlink, unreadable. Paths that yielded no
  bytes at all, and gitlinks, are named individually as `[UNSCANNED]`.
- Any unscanned entry downgrades the outcome from `pass` to `warn`.
- `n_scanned == 0` with unreadable entries is `GATE: error`, exit 2. The
  original quotePath defect had exactly that shape and printed a pass.

The enumeration bug is one instance; the ledger is what makes the next instance
detectable. No detector changed behaviour, and no detector was weakened.

## Verification

Seven before/after scenarios in scratch repositories, synthetic values only
(script retained at `scratchpad/verify.sh` for the session, not committed):

- T1 enumeration: 7 tracked files, 6 armed, names carrying non-ASCII, a space,
  a tab, a newline, and non-ASCII-plus-space. Before 2 of 6 hits; after 6 of 6
  on both `--tracked` and `--staged`.
- T2 the headline shape: secrets only in escaped paths. Before `GATE: pass`,
  exit 0, with 2 of 3 tracked files never opened. After `GATE: fail` with both
  hits. Same before/after through the `pre-push` hook.
- T3 index blob vs working tree: secret staged, working tree then cleaned.
  Before pass; after fail, `読んだ中身: object 1`.
- T4 push blob vs working tree: secret in `HEAD`, working tree cleaned after
  committing. Before the push hook passed; after it blocks.
- T5 skip ledger: submodule, deleted-on-disk, chmod 000, and a NUL-bearing
  unknown extension in one tree. Before 1 hit and no mention of the rest;
  after 3 hits, `未走査 2 件` naming the gitlink, and the two files recovered
  from the object store, each named with its reason.
- T6 total blindness: every listed path missing. Before `GATE: pass` exit 0;
  after `GATE: error` exit 2.
- T7 rename-only staged set: before `GATE: pass (走査対象ファイルなし)`; after
  the renamed file is scanned and fails.

On this repository: `列挙 673 件 / 本文走査 672`, against a real tracked count of
673. The one non-scanned file is `skills/work-report/template.xlsx`, the known
empty template, now named in the count rather than absorbed into a pass.

`shellcheck` is clean on `leak_scan.sh` and on `hooks/pre-push` (the latter
improved: SC2162 and two SC2034 removed). The pre-existing SC2016 in
`hooks/pre-commit` is untouched, as that file did not need to change.

## Deliberately not fixed

The audits found more than the three converged priorities. The rest is recorded
in SKILL.md under 既知の穴 so the contract does not imply coverage it lacks, and
is left for a follow-on: DATAFILE content (csv especially) is never read;
submodule interiors are named but not scanned; UTF-16 bodies defeat the
detectors; the assignment pattern requires quotes; HOMEPATH usernames are
ASCII-only; the EMAIL allow-list matches by substring; `leak-ok` suppresses a
whole line for every detector; and hooks can simply not be installed.

Splitting there was deliberate. The three converged findings are all "the gate
did not look at its subject"; the remainder are "the gate looked and the
pattern missed". The first class is what makes a pass meaningless, and it is
the class the new ledger keeps visible.

## Note for whoever runs this next

`leak_scan.sh` resolves the global denylist relative to its own directory, so a
copy running from a git worktree sees no global denylist and reports
`[DENY-INSTRUMENT] 検出器 inactive`. That is pre-existing and correct as
designed (the denylist is gitignored, machine-local state), but it means a
worktree run and an installed run are not the same audit. Read the
`[DENY-INSTRUMENT]` line before trusting a worktree `--tracked` pass.

## Follow-up, same day: three more shapes of the same defect

Review of the commit above found that the doctrine had been applied to the scan
loop but not to the step before it. Appended rather than folded in, per this
repo's append-only ledger rule; nothing above this heading was changed.

- Enumeration failure is now its own outcome class. Every enumeration command
  (`ls-files -s -z`, `diff --cached --raw -z` on both the `--staged` and the
  `--auto` branch, and the `cat` behind `--records-from` / `--files-from`) has
  its exit status captured. A non-zero status prints `GATE: error` and exits 2
  instead of writing an empty list that the scanner then reported as
  `GATE: pass (走査対象ファイルなし)`. A genuinely empty subject still exits 0:
  the distinction the code was missing is between "returned nothing" and "did
  not run". The `--auto` branch keeps falling through to `ls-files` on an empty
  staged diff, since an empty result there is expected and only the status is
  evidence of failure.
- `hooks/pre-push` does the same and blocks the push (exit 1), naming the
  failed command. This one was reachable in normal use, not only in theory:
  `remote_sha` comes from the remote's advertised ref, so on a machine that has
  not fetched it names an object the local repository does not have,
  `git diff` exits 128 with empty stdout, and the hook handed the scanner an
  empty file list. A `--force` push then went out with nothing scanned. Fail
  closed matches the `scanner absent is not a clean scan` branch directly above
  it.
- Object-fallback now downgrades `pass` to `warn`, and the affected paths are
  named as `[SUBJECT-MISMATCH]`. When the published blob cannot be read the
  scanner falls back to the working tree, which means it read something other
  than what is being published. That is a case of not having looked at the
  subject, which is the doctrine of this whole entry, so it is counted with the
  unscanned rather than reported as a footnote under a pass. `n_wt_absent`
  deliberately stays out of the downgrade: falling back from a missing working
  tree file to the object moves toward what actually gets published, not away
  from it.

Two implementation notes from the same review. `Blobs.read` now consumes the
declared `<size>` payload plus its trailing LF for any object that is not a
blob, because `git cat-file --batch` has already written those bytes; returning
early left the pipe desynchronised and every following file in the batch
silently received another object's content. A header it cannot parse at all
kills the reader rather than guessing an offset. And the binary decision sniffs
a head chunk before the body is read, on both the working-tree and the object
path, so a large tracked binary is no longer loaded whole into memory only to
be discarded; the object path still drains the payload in chunks to keep the
batch in sync.

The `未走査/対象ずれ` total counts distinct records, incremented once per record
inside the loop rather than summed from the per-reason counters. One record can
carry two reasons at once (a binary whose blob could not be read is both
`binary skip` and `対象ずれ`), and a summed total therefore exceeded the number
of records enumerated. The per-reason breakdown is still printed and may not
add up to the total; the total is the figure the verdict uses. An instrument
whose whole purpose is honest counting does not get to overstate.

Correcting a number in this entry rather than restating it: the Verification
section above records `列挙 673 件 / 本文走査 672` against a real tracked count
of 673. That measurement was taken before this ledger file was itself tracked,
so it did not include its own subject. The figure on the committed tree is
`列挙 674 件 / 本文走査 673`, matching `git ls-files` exactly, with the same one
unscanned file (`skills/work-report/template.xlsx`). A count measured before the
thing it counts existed is the same defect class this entry exists to remove,
which is why it is named here instead of being quietly edited above.

Correcting a claim in this entry the same way. The "What changed" section above
says "`--tracked` and explicit file arguments still read the working tree,
falling back to the object when the file cannot be read from disk". That is an
incorrect statement of what the gate does, not an ambiguity. Object fallback
requires a blob oid, and only the enumeration paths that emit `fmt=records`
carry one:

- Falls back to the object: `--tracked` (`ls-files -s -z`), `--staged` and the
  staged branch of `--auto` (`diff --cached --raw -z`), and `--records-from`
  (mode/oid records from `pre-push`). For these an unreadable working-tree file
  is recovered from the object store and counted as read.
- Cannot fall back: explicit file arguments and `--files-from`. Both set
  `fmt=names` and produce records with no oid, so `get_content()` returns
  unreadable and the entry is counted as unscanned, named under `[UNSCANNED]`,
  and downgrades the outcome to `warn`.

The implemented behaviour is the intended one and is left as is: an explicit
file argument may name a file outside any repository, so there is no oid to
resolve, and `--files-from` is the legacy interface that the current `pre-push`
no longer uses. What was wrong was the sentence, which stated coverage the gate
does not have: the same defect class as a gate that prints `pass` without
looking. `SKILL.md` and the `leak_scan.sh` header comment state the implemented
behaviour and are the contract to read; this correction exists so the ledger
does not remain the one surface that overstates it.
