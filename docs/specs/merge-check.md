# merge-check

## Aim

Before a lane lands in a repository whose `.agent-harness.json` service is
`github` or `bitbucket`, the farm runs that repository's gate (main's check
line) on the tree that lands: the lane with its records commit, merged with
the main it lands on. Today that tree is checked only for service `local`,
which no repository the farm serves uses (M1, M2), and nothing on GitHub or
Bitbucket checks it either (M3). The owner, 2026-12-15: 「main と合わせた結果を
誰もテストしていない？」.

Measured 2026-12-15 on this machine at main `e828b0e49`:

- M1: `_publish_ready` calls `check_merge_candidate` only when the service is
  `local` (`harness/farm/integrate.py` lines 1605 to 1609); for the others
  the gate runs in `record_commit` (line 1519 to 1520) on the lane head with
  its records commit, main's records overlaid, and is skipped when the
  acceptance run was fresh with main's check line (line 1468 to 1471, added
  by land-wait `d5884f350`). `check_merge_candidate` came in local-only with
  `18907a6eb` (2026-11-20). `merge_hosted_lane` (line 1237 to 1250) builds a
  candidate with current main only to see that it merges cleanly, then
  merges. Failure f-ah-20261211-190837 still holds.
- M2: the farm's repositories with an `.agent-harness.json` under
  `~/harness` and `~/Projects`: agent-harness, ivy, jev-radar, kotodane,
  name-that-llm, newsdesk, SHAREBOARD on `github`; TDF, MSprimary,
  lab_msad_damage on `bitbucket`. None is `local`.
- M3: agent-harness on GitHub: `main` is not protected (branch protection
  404), `GET /repos/{owner}/{repo}/rules/branches/main` and
  `GET /repos/{owner}/{repo}/rulesets` both answer `[]`, so no ruleset
  requires a check, no `.github` directory has ever been tracked, and
  auto-merge is off.
  TDF's Pipelines are off and MSprimary's have never run (text-screen M5,
  M6).
- M4: the PR head is a commit made by `commit-tree` with the tree of
  `build_candidate(base, record_head)` and `base` as its first parent
  (line 1602 to 1603). When main has not moved by the merge, the landed tree
  is exactly that tree.
- M5: of the 84 lane PRs merged into agent-harness's main from 2026-12-01 to
  2026-12-15, 58 merged onto the main their PR head was made on; 21 onto a
  main moved only by commits under `docs/` and `contracts/`; 5 onto a main
  that had changed other files, 4 of them because another lane had landed in
  between (PR #1099 after #1097, #708 after #697, #1156 after #1155, #1072
  after #1071).
- M6: the 2026-12-15 example (agent-forum, lane 647e5575-1, PR #1184): its
  PR head `76f2661f3` changed both `harness/farm/integrate.py` and
  `scripts/investigation_links.py` and removed `tell_landed` from the latter;
  the merged tree fits together. The `integrate.py` already running
  (pre-merge form) imported the new module and called the removed function,
  as in f-ah-20261209-194544. That failure is only listed among the failures
  of row t-ah-6092784d0dd584771b8e62e36921e95c.
- M7: agent-harness's check line on main `e828b0e49`, run in a detached
  worktree: 66 s, exit 0 (pytest 47 passed in 57.48 s). The farm's
  `gate_command` part (`scripts/comment_gate.py --root . --skip
  skills/xlsx-router/converter`) on the same commit: 5 s, exit 0. One gate
  run on agent-harness is therefore about 71 s.

## Repository

~/harness/agent-harness

## Scope

1. In `_publish_ready` (`harness/farm/integrate.py`), for every service, run
   the gate on the PR head, whose tree is already the merge of the lane's
   records commit with the main read at that moment (M4), as
   `check_merge_candidate` does for `local` today. When it fails, no PR is
   opened or updated (owner, 2026-12-15: 「はい」).
2. The run in `record_commit` on the lane head with its records commit is
   dropped, since item 1 checks a tree that holds it: one run per landing
   (owner, 2026-12-15: 「はい」).
3. The run is skipped only when that main is an ancestor of the judged head
   and the acceptance run was fresh with main's check line: the merged tree
   is then the records commit's tree, which is the case `record_commit`
   skips today (owner, 2026-12-15: 「はい」).
4. In `merge_hosted_lane`, when main has moved since the PR head was made
   and the move changes a file outside `docs/` and `contracts/`, the PR head
   is made again on the current main and checked again before the merge, by
   running the hosted part of `_publish_ready` again: the remade PR head
   carries the remote-held heads the lane merged as added parents (pr-close
   item 3), passes `publication_scan` before its push (git-hooks item 2),
   and is the `pr_head` the PR journal holds afterwards, so `pr_identity`
   and the landed test still match (owner, 2026-12-15: 「はい」 to the bare
   check's finding). A move that changes only files under
   `docs/` and `contracts/` (the farm's records, decision units, Specs and
   lane contracts) is merged as published (owner, 2026-12-15: 「b」; 5 of the
   84 in M5 would have been made again).
5. A failing gate on the merged tree is not a send-back with exit 5. The
   lane stops with an item that names main's check command and the tail of
   its output, as a failing landing check stops it today (at
   `landing_input` in the round, as landing preparation at the merge); the
   answer to that item starts a round that takes main in and tells its
   workers why it stopped. When main alone fails the same gate, which is run
   on main only after the merged tree has failed, the item says so and waits
   for the owner (owner, 2026-12-15: 「c」, then 「はい」 to the bare check's
   findings that an exit 5 round's brief carries no gate failure and that a
   lane changing its own `.agent-harness-check` would be sent back until its
   round budget ran out). At the merge, `merge_hosted_lane` then returns
   exit 10, as `merge_local_lane` does; the Supervisor already turns exit 10
   of a landing into such an item for any service (`harness/supervisor/farm.py`
   lines 1217 to 1220; answering it runs `next_round`, which takes main in
   with `--rejoin-main` and briefs the round with the item's text), so
   automerge T12 ("exit 10, of a local PR only") widens to hosted PRs with
   no change to `farm.py`. An exception left to escape would end the landing
   with another exit and send the lane to `failed` (T13), whose answer only
   runs the same step again (owner, 2026-12-16: 「はい」 to the bare check's
   finding).

## Verification

- Test: V1, end to end: a lane whose own tree passes the gate and a main whose
  tree passes it, whose merge fails it: no PR is opened or updated, the
  lane stops with an item naming main's check command and the tail of its
  output, and the round the answer starts takes main in and its brief
  carries that failure. The same at the merge: main moves by a file outside
  `docs/` and `contracts/` after the PR head, the remade PR head fails the
  gate, `integrate.sh LANE` exits 10 for the hosted PR, the Supervisor
  raises the item, and its answer starts a round with `--rejoin-main`.
  Every test here runs in `tests/` on git repositories made in a temporary
  directory, with the stand-in hosts `tests/pr_landing_support.py` already
  gives for `github`, and counts the gate's runs by a check line that writes
  a mark each time it runs (owner, 2026-12-15: 「はい」).
- Test: V2, end to end: the same, with main alone failing the gate: the item
  says main fails alone and waits for the owner; no round starts.
- Test: V3, end to end: a lane that already holds main, with a fresh acceptance
  run on main's check line: no gate run; a lane that does not hold main: one
  run, on the PR head, and none in `record_commit`.
- Test: V4, a property (`hypothesis`): over generated sequences of commits to
  main between the PR head and the merge, each touching only `docs/` and
  `contracts/` or touching some other file, the tree that lands either is a
  tree the gate passed, or differs from one only under `docs/` and
  `contracts/`; and the PR head is made again exactly when some commit
  touched another file; a remade PR head carries the remote-held heads as
  parents, passed `publication_scan`, and equals the journal's `pr_head`.
  Each example builds git repositories and runs a landing, so the test sets
  `deadline=None` and a small `max_examples`, and makes its temporary
  directories inside the test, not from a function-scoped fixture such as
  `tmp_path`, which Hypothesis's `function_scoped_fixture` health check
  rejects (bare check, 2026-12-15; owner: 「はい」). It also leaves
  `Phase.shrink` and `Phase.explain` out of `phases`, since after a failing
  example Hypothesis calls the test again in those phases beyond what
  `max_examples` bounds, and a lane test has a CPU limit (bare check,
  2026-12-16; owner: 「OK」).
- Test: V5, metamorphic: for a generated lane and main, the gate's result on the
  PR head equals its result in a worktree of `git merge` of the same two
  commits made apart from the farm.

## Preconditions

None: the work is in `harness/farm/integrate.py`, the round's handling of a
landing that exits 5, and their tests, all in this repository.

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

- An `integrate.py` process that is already running when a landing changes
  the modules it imports (M6): a check of the merged tree passes there, since
  the tree itself fits together.

- Moving `merge_hosted_lane` to GitHub's `PUT .../pulls/{n}/merge-async`.
  GitHub's REST docs recommend it over `PUT .../merge` for every merge: it
  runs in the background, retries certain errors and lowers the risk of
  timeouts, and the synchronous call supports neither stacked pull requests
  nor merge queues. The farm today retries the synchronous call's 405 by
  hand, three times after 2, 5 and 10 s (`merge_retrying`,
  `harness/farm/integrate.py` lines 335 to 345). Moving would change how a
  merge gets through, not which tree is checked, so it is its own matter,
  sent to the main session (owner, 2026-12-16: 「はい」). The synchronous
  call already passes the expected head as `sha` and is refused with 409
  when the PR head differs; neither call guards against main moving in the
  seconds between the gate and the host's merge.

## Execution notes

- Built in `harness/farm/integrate.py`: `check_landing_tree` runs main's check line once on the PR head in `_publish_ready`, for every service, before any push, PR open or update, and skips only when main is an ancestor of the judged head and the acceptance run was fresh with main's check line. `record_commit` no longer runs the gate and lost its `accepted` parameter. `run_common_check` raises `CheckFailed` (a `ValueError` carrying the command and the output tail). When the merged tree fails, the gate runs once on main alone; the error says main fails alone and waits for the owner, otherwise it names the command and the tail and says main passes alone.
- `merge_hosted_lane` reads the first parent of the journal's `pr_head`; when main differs from it and the diff holds a path outside `docs/` and `contracts/`, it takes the queue lock, runs `_publish_ready` again from the journal's record (the same path `merge_local_lane` takes), reads the PR and checks its identity against the remade head, then fetches main again for the clean-merge check. Any `ValueError`, `OSError`, `KeyError`, `SubprocessError` or `SystemExit` other than `FetchFailed` returns exit 10 with `PR readiness stopped: ...` on stderr; a combine refusal returns exit 5. `harness/supervisor/farm.py` is unchanged: `on_landing` already turns exit 10 into the `landing-preparation` item.
- No change was needed in the round: a gate failure in `_publish_ready` is a `ValueError`, which `publish_ready` passes up and `round.py` `open_pr` turns into a `landing_input` refusal, so the existing item and `--rejoin-main` round carry the text. The Spec's Preconditions line on "the round's handling of a landing that exits 5" therefore touched nothing.
- Premise that differed: `tests/pr_landing_support.py` holds a repository fixture configured for `github` and no stand-in host for it. Verification was run with a throwaway stand-in host (a bare remote plus a `GitHub`-shaped class whose `merge_pr` refuses a differing `sha` and merges with `git merge-tree`), outside the tree, since the brief allows a permanent test only as the reproduction of a found defect.
- Measured with that harness, all passing: V1 (lane passes, main passes, merge fails: `ValueError` naming the command and tail, no PR, no push, no journal; two gate runs, merged tree then main alone; at the merge, a main moved by a non-docs file gives exit 10 with nothing pushed or merged), V2 (main alone fails: message says so and waits for the owner), V3 (lane holding main with a fresh acceptance run: 0 runs; lane not holding main: 1 run, none in `record_commit`, whose source no longer names `run_common_check`), V4 as 12 seeded sequences of docs-only and other commits to main (remade exactly when a non-docs file moved; remade head is the journal's `pr_head`, is on the remote, passed `publication_scan`; the landed tree differs from a gated tree only under `docs/` and `contracts/`), V5 as 16 seeded lane and main file sets (gate result on the PR head equals the result in a worktree of a plain `git merge`). The Supervisor's exit 10 handling and the answer's `--rejoin-main` round were read, not run.
- `docs/specs/automerge.md` T12 still reads "exit 10, of a local PR only"; it is another Spec and was not edited.
- Fixing review, round 1: the main-alone message of `check_landing_tree` went on after a full stop, so `scripts/check_error_text.py` failed the lane head's own check line; it is now one sentence. `moved_beyond_records` read `git diff --name-only`, whose rename detection names only a renamed file's new path, so main moving a file from outside `docs/` and `contracts/` into them was taken as a records-only move; it now passes `--no-renames` (guard `tests/test_pr_landing.py::test_main_moving_a_file_into_docs_remakes_the_pr_head`, RED/GREEN in `tests/EVIDENCE.jsonl`).
- Merge of main `761f26c06` (round 2): main's `ac097b9b9` removed `row_session` and the `lane` parameter of `run_common_check`; the lane keeps `CheckFailed` and the gate's removal from `record_commit`, and `check_merge_candidate` lost the `lane` parameter it only passed on. The lane tests' fixture (`_dev/explore/merge-check/lane-tests/common.py` of the main checkout) still stubs `integrate.row_session`, so every lane test stops with `AttributeError` on the merged tree; with that one stub left out, all 8 pass.
- Fixing review, round 3: the eight handed lane-test items (2:1 to 2:8) all stop on the lane tests' stub of `integrate.row_session`, which main's `ac097b9b9` removed; the lane code is not at fault. With that one stub left out of a copy of the lane tests, all eight pass at `ba54b63aa` and again after this round's change. The stub lives in the lane tests outside this tree, so the round could not drop it there. `merge_hosted_lane` had copied `merge_local_lane`'s block that makes the PR ready again; both now call `ready_again`.
