# path-e2e

## Aim

A new investigation's Spec starts with end-to-end tests named among the
examples of what its `## Verification` may hold, so that the agent and the
owner weigh one for each work. Naming it requires nothing: what a Spec
checks, and how, stays chosen for each work.

## Repository

~/harness/agent-harness

## Scope

The owner's words:

- 2026-12-16: 「やっぱe2eって価値あったのかもなぁ。急にバグとか増えてきた気がした」
  (end-to-end tests may have been worth it after all; bugs seemed to
  increase all of a sudden).
- 2026-12-17, after M1 to M7: 「e2eをverificationの例の１つに入れる、かもしくはなんだろうな。今って何個か書いてあると思うんだが、そこから最低1こ選ぶようにする特価なぁ。e2eむずいんだよなあぁ。資源的な意味で。」
  (put e2e among the Verification's examples, or require at least one
  chosen from the examples listed; e2e is hard in terms of resources).
- 2026-12-17, offered end-to-end tests back among the examples with nothing
  required, together with a gate that checks call arguments statically
  (M6): 「1だけでいっか。」 (the first alone).

What is there today, measured on 2026-12-17 on main at 71feed6e6 unless a
line says otherwise:

- M1: the first bug of 2026-12-16. Lane agent-forum (647e5575-1, merged
  2026-12-15 22:51 as 76f2661f3) added `board_moved(self, herdr, status)`
  and `board_gone`, which calls it with `herdr` alone, both in
  `harness/supervisor/board_farm.py`. Lane forum-fix (aa0bc092-1, merged
  2026-12-16 01:59 as 509477c7b) dropped `status`. The wrong call was
  introduced and met within the same day, in the lane that wrote both
  functions; no test kept on main or made by that lane ran `board_gone`
  for an investigation whose agent is alive.
- M2: the second bug of 2026-12-16. A kept agent's item is typed again when
  its turn ends after its `supervisor.py answer` was handed to the
  Supervisor and before the farm recorded it (`Carrier.turn_ended` of
  `harness/farm/lane_agent.py`). Investigation delivery-faults holds it,
  with three sightings and 18 redelivered items counted, and the owner
  agreed there (2026-12-17, 「はい」) to removing that redelivery.
- M3: tests on main by date, counted as `def test_` in `tests/*.py`:
  2026-12-05 147 in 21 files; 2026-12-11 329 in 52; 2026-12-13 399 in 62;
  2026-12-15 17:38 38 in 14; 2026-12-17 50 in 23. Investigation test-prune
  deleted the tests whose ground was a Spec by the narrow path (merged
  2026-12-15 01:05, e5ad1211a, 92 files, 16986 lines removed), on the
  owner's words of 2026-12-14 (「でなんでtests/はこんなにも数が多いんだ。基本全部使い捨てだったはずだが」);
  the repository check had taken 50 to 70 minutes. Its M16 at test-kinds
  counted 49 of 52 test files then running real git, real scripts or real
  subprocesses.
- M4: decisions in force on tests. A Spec's `## Verification` says what is
  checked; the kept agent makes the lane tests from it once, and they do
  not reach main (d-ah-20261205-005924, d-ah-20261203-224916). Only tests
  reproducing a defect someone found are kept (test-prune). The Spec of
  agent-forum held the item "End to end where it can be: the work is
  started from where it is started in use and runs for real as far as can
  be undone".
- M5: investigation test-kinds (2026-12-11) left a type checker out of
  every check because Pyright in its default mode reported 1263 errors in
  agent-harness (owner: 「OK」).
- M6: Pyright 1.1.408 (installed on this machine, not in
  `harness/requirements.txt`) with `typeCheckingMode` off and only
  `reportCallIssue` on, over `harness`, `scripts` and `skills` outside
  `_dev` and `tests`, with `scripts` and the tree's top on its import
  path, took about 14 s wall clock:
  - at 76f2661f3 (agent-forum merged): 136 findings; one is not of the
    form "No overloads for ... match", and it is M1's call
    (`board_farm.py:401`, "Argument missing for parameter \"status\"").
  - at 71feed6e6: 136 findings; one is not of that form, at
    `harness/supervisor/supervisor.py:3427`, "Object of type
    \"OneLineParser\" is not callable". It is a live bug: `main()` there
    assigns `stop = commands.add_parser('stop-run')` (lane idle-nudge,
    586a5f86-1, merged 2026-12-16 02:35), so `stop` is a local name in the
    whole function and `supervisor.py stop`, the first step of `/main
    restart` in `skills/main/SKILL.md`, raises `TypeError`. Not run, as a
    working run would stop the Supervisor. Recorded as a candidate row.
  - the 135 "No overloads" findings are `dict.get`, `__getitem__` and
    `setdefault` on values Pyright cannot type; none was read as a bug.
- M8: the Spec template's `## Verification` (`scripts/investigation-spec.md`)
  by date. From lane verify-kinds (2026-12-10) it held a `- Test:` item
  "End to end where it can be: the work is started from where it is
  started in use and runs for real as far as can be undone, and the item
  says what is seen" and a property item, plus a mutation item from
  2026-12-11 to 2026-12-13. Investigation load-cause removed the end-to-end
  item by the narrow path on 2026-12-15 11:57 (3e669e4df), on the owner's
  request through the main session, after load averages of 50 to 60 that
  the owner tied to end-to-end runs (test-kinds, 2026-12-11:
  「e2eを結構回していることがあってそれが原因に直接繋がっています」).
  Investigation text-trim replaced the remaining item on 2026-12-15 16:03
  (c42b35ced) with the one line
  `(Replace this line with the Verification, for example property-based tests, ARIA snapshot tests, metamorphic tests.)`,
  which `VERIFICATION_PLACEHOLDER` in `scripts/todo_v3.py` refuses at
  adoption. An item is `- Test:` or `- Owner:` (`VERIFICATION_ITEM` there);
  nothing names or requires a kind of test.
- M9: d-ah-20261205-005924 rejected "one list for all work of what is not
  run for real", the owner holding that whether the real thing is used is
  not to be written as such a rule.
- M10: the load gate of lane-load (2026-12-12) made every agent wait and was
  taken out by load-line (2026-12-13); a lane test's time limit counts CPU
  time since then. Load average at 21:17 on 2026-12-17: 6.38, 12.92, 12.28.
- M7: `tests/stand_in_claude.py` and `tests/supervisor_support.py` (kept)
  stand in for a Claude agent and drive the Supervisor's engine in a
  temporary directory.

The change:

1. The line under `## Verification` in `scripts/investigation-spec.md`
   becomes
   `(Replace this line with the Verification, for example end-to-end tests, property-based tests, ARIA snapshot tests, metamorphic tests.)`.
   Every other byte of the template stays.
2. `scripts/todo_v3.py` refuses that line at `/inv adopt` and at an
   amendment as it refuses the line of M8 today: one break, with its line,
   saying it is the template's line to replace. The line of M8 is refused
   the same way, so that a draft begun before the change and still holding
   it gets that break, not one saying it belongs to no item.

## Verification

- Test: A draft made by `spec_draft` of `scripts/investigate.py` holds, under
  `## Verification`, the line of change item 1 alone, and the rest of the
  draft is as before the change.
- Test: The form check of `scripts/todo_v3.py` gives a Spec whose
  `## Verification` holds the line of change item 1, and one that holds the
  line of M8, each one break naming the line as the template's line to
  replace, and gives none for a Spec whose `## Verification` holds a
  `- Test:` item written for its work.

## Preconditions

`spec_draft` reads `scripts/investigation-spec.md` for the ordinary launcher
and for `harness/supervisor/hosted.py` alike (load-cause, Preconditions).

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

- Requiring a Spec to choose at least one kind of test from a list, or
  naming a kind in each item (M8, M9; owner, 2026-12-17: 「1だけでいっか。」).
- A gate that checks call arguments statically (M6; same words).
- The live bug of `supervisor.py stop` (M6): recorded as a candidate row.
- The redelivery of a kept agent's item (M2): investigation delivery-faults.
- A kept end-to-end suite over the investigation, lane and kept-agent paths
  on main (M3, M4).
