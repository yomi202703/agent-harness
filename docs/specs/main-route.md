# main-route

## Aim

A change an agent session makes to a repository configured by
`.agent-harness.json` reaches that repository's main only through a lane's PR,
a Spec's narrow path, or a harness script that writes and lands what it
commits (records, decisions, idea rows, setup). A main session or an
investigate agent that adds a worktree of such a repository can no longer
commit or push there, no harness script opens a PR for a session's own branch,
and no harness script merges a session's branch into local main. In use this
shows as no PR on a configured repository whose head branch is other than
`lane/`, `narrow/`, `records/` or `setup/` after the work lands.

The owner's words:

- 2026-12-05: 「mergeあとの処理ってsupervisorが担当しているはずだったんだけどな」,
  「まあセッションが作れること自体仕様だったのか覚えていないんだけどね。。。」,
  「でもgitguardで本来prすら,mainができたっけな？という印象なんだけどね.」
- 2026-12-15, in this investigation, to narrowing this row's work to the
  route to main, with the small deletions of agent-harness as narrow-path
  items and the rest sent on as ideas: 「1ok」; to a main session opening no
  PR of its own, only lanes, the narrow path and the harness scripts
  reaching main: 「3はい」 (d-ah-20261205-145730 stands, as narrowed by
  d-ah-20261207-173724 for the narrow path).
- 2026-12-15, on the direct pushes to jev-radar's main: 「jevrederってあれだ
  別件だ。俺dotsの環境で自動的にpushさせてたわ」.
- 2026-12-15, to the four changes proposed for the findings of the first
  bare check (both verbs of `open_session.py` and the Supervisor's launch
  route removed; the `closed-lanes` removal's condition shown as met;
  writing delegation outside a lane refused; a hosting rule as a Non-goal):
  「全部おすすめで」.
- 2026-12-15, to the changes proposed for the findings of the second bare
  check (item 3 limited to pushing commits and opening PRs, the follow's
  deletion of merged branches kept; the hosting-rule Non-goal kept without
  claims on which plans or services offer such rules): 「はい」.
- 2026-12-15, shown the guard judging by the open lane whose worktree a call
  runs in against lane-only's judging by the Supervisor's record of the
  calling session: 「場所での判定でいい」 (d-ah-20261215-233445, superseding
  d-ah-20261207-181220).

What stands today (agent-harness main 64b02ba4c, 2026-12-15):

- `harness/git-guard/git` applies the linked worktrees' list (`add`, `rm`,
  `mv`, `commit`, `restore`, `reset`, `clean`, `apply`, `am`,
  `format-patch`, `read-tree`, `update-index`, `checkout`, `switch`,
  `merge`, `rebase`, `cherry-pick`, `revert`, `bisect`, `pull`, `push`, and
  `stash`, `remote` and `config` in every form) in every linked worktree of a
  configured repository, and its main list holds `worktree` and `branch`. A
  main session therefore adds a worktree, commits and pushes there.
- `scripts/open_pr.py` `open` removes the guard's mark, scans and pushes the
  checkout's branch with the push URL unset, and opens or updates a PR for
  it on the configured service; `merge` merges such a PR on the local
  service. The README section on a local session PR (lines 72 to 76) tells
  a session to run it. agent-harness PRs #864, #912, #916 and #921
  (2026-12-07) and jev-radar PRs #2 and #4 (2026-12-10) were opened this way
  and merged within four minutes of opening.
- `scripts/open_session.py` `close` commits a session worktree's changes and
  merges its `session/` branch into the main checkout's local main with
  `git merge --no-edit`. No code calls it, and no `session/` branch or
  `session/` merge in the reflog of main stands in agent-harness, MSprimary,
  TDF, ivy, jev-radar or sonylife/demo. d-ah-20261205-161411 decided its
  removal.
- Since landing-guard (cc3bbd107, 2026-12-08) the Supervisor brings each
  served repository's local main to the hosted main every 600 seconds
  (`FOLLOW_PERIOD_SECONDS` of `harness/supervisor/farm.py`), whoever merged.

## Repository

~/harness/agent-harness

## Scope

1. `harness/git-guard/git` applies the linked worktrees' list in a linked
   worktree of a configured repository only when that worktree's top is the
   `worktree` of a lane that is open in the repository's main checkout: a
   lane record under `docs/lanes/opened/` or under
   `_dev/farm/records/docs/lanes/opened/` of the main checkout that no
   record under either `docs/lanes/closed/` names by its `lane`, the
   `worktree` path read with a leading `~` as the home directory and
   compared after resolving links. In every other linked worktree of a
   configured repository the guard applies the main worktree's list. The
   main worktree's list and the guard's other judgements stay as they are.
   A `deleg/` worktree that `harness/workers/scripts/spawn.py --write` cuts
   outside a lane is one such other worktree, so a marked worker there is
   refused `add`, `commit` and the rest of the linked worktrees' list:
   writing work is done only in an open lane's worktree. Only `round.py`
   runs `spawn.py --write`, on the lane's own worktree.
2. A refusal in a linked worktree that is not an open lane's worktree says
   so, names the main worktree's list as the one applied, and says that a
   change reaches main through an investigation's lane or narrow path. The
   refusal in the main worktree no longer names an investigation worktree as
   a place where work is committed.
3. `scripts/open_pr.py`, the tests that import it and the README section on
   a local session PR are removed. No harness script pushes commits to, or
   opens a PR for, a branch other than those of a lane, a narrow path, a
   record filing or `scripts/setup_repo.py`. The follow's deletion of merged
   branches from the remote (landing-guard item 9) is unchanged.
4. `scripts/open_session.py` is removed, both its `open` and its `close`,
   with any test of it, as d-ah-20261205-161411 decided: a further session
   the owner wants is opened by hand in a herdr tab and works in the main
   checkout under the same guard as a main session. With it go the ops
   `launch` and `launch_target` of `harness/supervisor/supervisor.py`, whose
   only caller it is, and what only they feed: the `launches` state, the
   binding of a session's `pending_token` to a launch, the `opener` and
   `opened_session` links that `whoami` prints, and `incomplete_launches` in
   the Supervisor's status. Every other part of `whoami` and of the
   Supervisor's registry is unchanged.
5. The `closed-lanes` subcommand of `harness/farm/row_material.py` is
   removed with the code only it uses (`ClosedLanes`, `ClosedLanesError`,
   `CLOSED_LANES_RECORD`, `HeldPaths`, `ps_pairs`, `lsof_listing` and the
   second `norm_path` and `_load_file`, as far as nothing else uses them) and
   its lines in the module's text; `remove` and `retry` behave as before.
   The condition lane-leftovers' Follow-up set for this removal holds: the
   last real run (2026-12-02) kept five paths, four of which were gone by
   2026-12-15, and on that day the owner had the fifth, lane 152936-1's PR
   journal `.git/agent-harness-pr/152936-1.json` (PR #381, merged
   2026-11-23, its lane closed 2026-11-22 and its worktree and round
   directory gone), removed by hand together with
   `_dev/farm/controller/leftover/.closed-lanes.json` and
   `.git/closed-lanes-plan.json` (「3ファイルも消しといて」), which also
   settles the leftovers of lane 152936-1 that landing-guard item 12 left to
   a `closed-lanes` run.

## Verification

- Test: In scratch configured repositories, for generated sets of lane
  records (open, closed, in either records place, with `~` or absolute
  worktree paths, with links in the path) and generated linked worktrees,
  every subcommand of the linked worktrees' list is run through the guard
  with the mark set: it runs in a worktree that is an open lane's worktree
  and is refused, with the text of Scope item 2, in every other linked
  worktree; the main worktree's judgements are unchanged for every
  subcommand.
- Test: The same calls with the mark unset run in every worktree.
- Test: A lane's round, from its first commit through the merge of main into
  its worktree, runs under the guard on the lane's own worktree as it ran
  before the work.
- Test: After the work `scripts/open_pr.py` and `scripts/open_session.py`
  are gone; no tracked file of agent-harness, outside `docs/`, `contracts/`,
  `_dev/archive/`, `tests/DELETED.jsonl` and `tests/EVIDENCE.jsonl`, names
  `open_pr.py`, `open_session.py` or `closed-lanes`; `row_material.py
  closed-lanes` is refused as a subcommand it does not know; and
  `row_material.py remove` and `retry` give the same exit code and output as
  before the work on a configured repository with no leftovers.
- Test: The Supervisor refuses the ops `launch` and `launch_target` as ops it
  does not know, starts from a state file that still holds `launches`, and
  prints for each session of generated registries the same `whoami` text as
  before the work but for the `opener` and `opened_session` lines.

## Preconditions

## Narrow path

### N1
- change: `harness/hooks/git_gate.py` and `harness/hooks/main_commit_guard.py`
  are deleted. `~/.claude/settings.json` and `~/.codex/config.toml` name
  neither, and no tracked file outside `docs/`, `contracts/` and `_dev/`
  names either.
- reason: Two files nothing runs or imports since the installs of git-hooks
  (2026-11-29) and main-guard (2026-12-03) took them out of the settings;
  the common check passes without them.
- script: _dev/explore/main-route/narrow/n1_old_hooks.py

### N2
- change: The README section "Moving from the launchd-run Supervisor"
  (from its heading to the end of the file) is removed.
- reason: It describes the move from a Supervisor that no longer runs; no
  launchd job of the Supervisor is installed, and nothing reads the section.
- script: _dev/explore/main-route/narrow/n2_readme_launchd.py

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

- A push to a hosted main from outside this machine, such as the owner's own
  automated pushes to jev-radar's main, and a rule on the hosting service
  that refuses such pushes.
- A rule on the hosting service, such as a GitHub ruleset restricting the
  creation of branches other than `lane/`, `narrow/`, `records/` and
  `setup/`, that would refuse a session branch's push made with the guard's
  mark removed or by the real git; the guard keeps to preventing accidents.
- A session that commits in an open lane's worktree, or writes a lane record
  by hand, is not told apart from the lane's worker; what it commits there
  reaches main only through that lane's PR.
- The hand steps of this row's other paragraphs, the leak scan before a
  plain push, setting up lab_akatsuki_pipeline, turning the home folder into
  `~` in published text, scripts deciding irreversible acts, and the fixes in
  MSprimary and sonylife/demo, which go to the main session as ideas of their
  own.
