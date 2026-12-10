# allowlist-setup

## Aim

`scripts/setup_repo.py` makes a repository whose `.gitignore` ignores every
top-level path (`/*`) and re-includes a list ready for the farm in the same
way it makes any other repository ready: the governance files it writes are
not ignored by git and land in its setup PR, so the repository's ledgers and
Specs can be tracked. Where setup cannot get a drawn entry tracked, the run
names the entry and the `.gitignore` line that ignores it, and its last line
does not call the repository ready. The aim is reached when setup, run on a
copy of `~/Projects/jev-radar` as it stood before its setup (commit
`0f6d2f9`), lands `AGENTS.md`, `CLAUDE.md`, `TEAM.md`, `CONTRIBUTING.md`,
the first decision unit and `tests/EVIDENCE.jsonl` on main with no step by
hand, and `scripts/check_repo_shape.py` names every drawn entry that git
would keep out of history.

## Scope

**The owner's words (verbatim).**

2026-12-11, to the main session, on setup_repo.py merging jev-radar's setup
PR #1 with the governance files left ignored (f-ah-20261211-010905),
choosing both the fix to `scripts/setup_repo.py` for a repository whose
`.gitignore` is an allow-list and the repair of `~/Projects/jev-radar` by
hand now: 「両方.」

2026-12-11, in this investigation, asked what to do with jev-radar's
`/tests/*`, chose "remove it by hand now": 「1」

2026-12-11, in this investigation, asked whether setup re-includes `_dev/`
and `_dev/archive/` as well, chose "leave `_dev/` to the existing rule":
「1」

**Now.**

- `setup_repo.py` lands only the files `git status` lists, and status leaves
  out what git ignores. `farm_ignores` re-includes `.agent-harness.json` and
  `.agent-harness-check` and nothing else. On jev-radar on 2026-12-11 setup
  wrote `AGENTS.md`, `CLAUDE.md`, `TEAM.md`, `CONTRIBUTING.md`, `docs/`,
  `_dev/` and `tests/EVIDENCE.jsonl`, all ignored by `/*` or `/tests/*`, and
  PR #1 carried none of them.
- `check_repo_shape.py` has no rule about a drawn entry that git ignores
  except the one about `_dev/` with no ledger tracked; that rule is what
  setup printed on jev-radar. Setup then printed "ready for the farm" and
  exited 1.
- The repair by hand, jev-radar PR #2, merged on 2026-12-10T16:17:57Z as
  `4f07081`. It appended `!/AGENTS.md`,
  `!/CLAUDE.md`, `!/TEAM.md`, `!/CONTRIBUTING.md`, `!/contracts/`,
  `!/docs/`, `!/_dev/` and `!/tests/EVIDENCE.jsonl`.
- After PR #2 a file placed in jev-radar's `tests/` is still ignored, by
  `.gitignore:24:/tests/*`; `tests/test_org_source_coverage.py` reached
  history on 2026-12-09 (`ebb3ffb`) with no `.gitignore` change, so it was
  added past the ignore. A kept test a lane writes there is ignored.
  On the owner's choice of removing the line by hand now, jev-radar PR #4
  removed `/tests/*` and `!/tests/test_site_company.py`; the owner merged
  it on 2026-12-10T16:43:50Z (`8669549` on the remote's main). With that
  `.gitignore`, a new file in `tests/`, `docs/` and `_dev/archive/` is not
  ignored, and `tests/.env`, `tests/__pycache__/`, `.env`, `data/`,
  `outputs/` and `_dev/explore/` still are (2026-12-11).
- Measured 2026-12-11 over the nine repositories of agent-harness
  `_dev/farm/repositories`, asking `git check-ignore --no-index` for each
  entry of `REQUIRED` of `check_repo_shape.py` (a probe path inside each
  directory): MSprimary, TDF, sonylife/demo and jev-radar have an allow-list
  `.gitignore`. Ignored drawn entries are MSprimary's `AGENTS.md`, which the
  index holds, ivy's `_dev/` and `_dev/archive/`, which ivy ignores on
  purpose with its ledgers tracked (d-ah-20261001-121754), and jev-radar's
  `tests/` contents, which PR #4 has since un-ignored. Nothing else.
- Git, checked 2026-12-11: `!/DIR/` makes the directory itself not ignored
  and leaves a pattern such as `**/.env` still ignoring `DIR/.env`; a
  wildcard such as `!/tests/*` un-ignores `tests/.env` too. A directory-only
  pattern (`docs/`) matches a directory's own path only while it exists.

**Terms.**

The *drawn tracked entries* are the entries of `shape_entries` of
`scripts/setup_repo.py` and `CLAUDE.md`, less those the shape tree of
`harness/global/CLAUDE.md` draws as gitignored (`.env`, `.secrets/`,
`data/` and every entry under it, `outputs/`, `_dev/explore/`) and less
`_dev/` and `_dev/archive/`, which the existing rule of
`check_repo_shape.py` about `_dev/` and a tracked ledger governs.

**Items.**

1. **Setup re-includes each drawn tracked entry git ignores.** In the step
   that writes the farm's ignore lines, after them, `setup_repo.py` takes the
   drawn tracked entries in their order in `shape_entries`, and before each
   entry every directory on its path from the root that is not itself a drawn
   tracked entry and has not been taken yet (`docs/lanes/` for
   `docs/lanes/opened/`), so a directory is always taken before anything
   under it. Git cannot re-include a path while a parent directory of it is
   excluded (gitignore(5), PATTERN FORMAT), so `!/docs/lanes/opened/` alone
   leaves `docs/lanes/opened` ignored under a `/docs/*` line (scratch
   repository, 2026-12-11). For each path taken whose own path
   `git check-ignore --no-index` calls ignored, judged with the lines already
   added in this step, it appends `!/PATH` to `.gitignore`, with a trailing
   slash for a directory. It writes no line holding a wildcard and no line
   for any other path. The files these lines un-ignore are then setup files
   and land in the setup PR as item 3 of `docs/specs/setup.md` lands them.
2. **Setup refuses an entry it cannot un-ignore.** When, after item 1, the
   own path of a drawn tracked entry is still ignored, as a `.gitignore` in
   a subdirectory can keep it (gitignore(5): patterns in lower-level files
   override those in higher-level ones), setup exits 2 before anything is
   committed, naming each such entry with the source, line and pattern
   `git check-ignore -v --no-index` gives for it.
3. **The shape check names a drawn tracked entry git keeps out.**
   `check_repo_shape.py` reports a violation for each drawn tracked entry
   (README.md, `REQUIRED` and `CLAUDE.md` under the exclusions of Terms;
   no source directory) when it is a file that git ignores and the index
   does not hold, or a directory in which a path placed inside it is
   ignored (`ignores_contents`). The violation names the entry and the
   source, line and pattern `git check-ignore -v` gives. On the nine
   registered repositories as measured above, with jev-radar's PR #4
   merged, it reports nothing.
4. **Setup reports the shape as it stands after the run.** Today
   `configure` prints the shape check's violations and decides from them
   whether the run exits 1 right after it writes the shape files, before the
   farm's ignore lines, item 1's lines, the first decision unit and the
   landing; so a violation the rest of the run removes is printed and still
   decides the exit. After this work, the check made at that point only
   confirms that the check can run (setup exits 2 when it cannot) and
   prints nothing. After the landing and the registration, setup checks the
   shape again on local main's working tree; that check's violations are
   the ones it prints, and they alone decide item 5 and exit 1.
5. **Setup's last line says what remains.** When the check of item 4 keeps
   a violation, setup's last line on stdout states that the repository is
   set up and registered and that the shape keeps the violations printed
   above, and does not say "ready for the farm". This replaces the choice of
   item 4 of `docs/specs/setup-command.md` that the ready line means only
   that setup succeeded. The exit codes do not change.
6. **The docstring of `setup_repo.py`** states items 1, 2, 4 and 5 in its
   step 3 and its closing lines.

## Verification

- Test: End to end: a repository the test makes, with one commit holding
  a `README.md` and, as its `.gitignore`, the text of jev-radar's
  `.gitignore` at commit `0f6d2f9` (before its setup) carried in the test,
  set up by `scripts/setup_repo.py --root ROOT --hosting local` run as a
  command with `HOME` set to a directory of the test's own, so the farm
  registry and `~/.claude.json` it writes are the test's: the run lands its
  PR on local main; `git ls-tree -r main` holds `AGENTS.md`, `CLAUDE.md`,
  `TEAM.md`, `CONTRIBUTING.md`, `.env.example`, `.agent-harness.json`,
  `.agent-harness-check`, `tests/EVIDENCE.jsonl` and one file under
  `docs/decisions/units/`; `git check-ignore` still calls `.env`, a path
  inside `data/`, `outputs/` and `_dev/explore/`, and `tests/.env`,
  ignored; stderr names `tests/` with `.gitignore` and the line `/tests/*`,
  and no other violation; the last line of stdout is item 5's; the exit
  code is 1.
- Test: A property, checked over many reproducibly generated `.gitignore`
  files built from the patterns `/*`, `/DIR/*`, `DIR/`, `**/.env`,
  `**/__pycache__/`, the common block and `!` lines for drawn and undrawn
  paths, in any order, with a result that depends neither on chance nor on
  how fast the test runs: after item 1 every drawn tracked entry's own path
  is not ignored, and item 2 refuses only where a `.gitignore` in a
  subdirectory, which the generator also writes, ignores it; every path
  that was ignored before stays ignored unless it is a path item 1 took or
  every pattern that ignored it matched such a path itself; and each
  appended line is `!/` followed by a path item 1 took.
- Test: End to end: the lane's `check_repo_shape.py --root`, run as a
  command on each repository of agent-harness `_dev/farm/repositories` as
  it stands when the lane runs, gives no violation of item 3; one it gives
  is reported by the lane with the repository, entry and pattern it names.

## Preconditions

## Constraints

- The worker completes the work in the lane's worktree within the lane
  contract. The owner decides irreversible operations, and the farm merges the
  finished lane's PR.
- What can be measured now is measured now, not left for later. When a
  measurement needs the owner's action, everything that action makes
  measurable is measured once the owner has taken it.
- The Spec writes no illustrative example: no made-up value, path, name or
  text that stands for a kind of thing.
- A worker's edits to the adopted Spec are limited to its Execution notes.
- Every repository the work touches, whether it is done in, changes or
  reads it, the repository of the lane's own worktree included and a
  repository the work itself creates excluded, is taken to hold everything the
  latest `scripts/setup_repo.py` on agent-harness's main sets up in it,
  without this work's own change to it. What a repository has since
  written into a file that `setup_repo.py` only creates is part of the
  rest of its content. This is taken as given: an
  investigation does not confirm it, and a difference from it that an
  investigation or a bare check sees is not raised. A lane that cannot
  finish because of such a difference reports that as it reports any
  other reason it cannot finish. The work does not handle any way a
  repository differs from it, whatever the cause. This item does not
  bind what the work's own Scope sets out to change. What the hosting
  service holds or allows, and the rest of a repository's content, are
  not covered by this item.

## Non-goals

- Turning an allow-list `.gitignore` into a deny-list, or reordering or
  removing any line a repository wrote.
- Un-ignoring the contents of a directory that a repository's own pattern
  ignores (`/tests/*`): setup reports it (item 3) and leaves it.
- `_dev/` and `_dev/archive/`, which stay with the existing rule.
- `outputs/` not ignored in ivy and lab_msad_damage, and the common block
  repeated in MSprimary's, TDF's and sonylife/demo's `.gitignore`.
- Changing what `setup_refusal` of `harness/farm/controller.py` checks.

## Follow-ups

## Execution notes

- 2026-12-11, premise that was wrong: `--hosting local` could not land on a
  repository with commits and no `.agent-harness.json` on main, allow-list or
  not. Setup switches to main before merging its PR, and `fast_forward_main`
  read main's name from the file the PR adds (`repository is not configured`,
  reproduced on the lane's base). `LocalGit.merge_pr` now passes the ref from
  the setting it was given.
- Item 1's lines make the drawn files visible to `setup_files`, which lands
  the files setup creates or edits as before. A file a repository already held
  under a re-included directory shows in `git status` afterwards and is not
  committed.
- 2026-12-11: setup on a clone of jev-radar at `0f6d2f9`, with `--hosting
  local`, landed the files of the Aim and reported only `tests/`
  (`.gitignore:24:/tests/*`); a second run committed nothing.
- 2026-12-11, third Verification item: the lane's `check_repo_shape.py --root`
  on each of the nine registered repositories gave no violation of item 3. It
  was run by hand and is not a kept test, since it reads this machine's
  repositories.
- 2026-12-11, merge of main `3ba3c36`: main removed the shape tree from
  `harness/global/CLAUDE.md` (narrow path of main-skill), which Terms cites
  for the entries git is to ignore. `NOT_TRACKED` of `check_repo_shape.py` and
  step 3 of `setup_repo.py`'s docstring now name those entries instead.
