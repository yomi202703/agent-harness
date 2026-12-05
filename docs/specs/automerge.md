# automerge

## Aim

A finished lane reaches main without the owner merging its PR and without anyone
asking the owner to, and every round of a lane from the second on works on the
newest main without an agent merging it in. It is reached when the first lane to
finish on GitHub and the first on Bitbucket, after the Supervisor runs this work,
each get their `LANDED` item without the owner having merged the PR, when no
session asks the owner to merge a lane's PR any more, and when the round records of
those lanes name the main each round took in or why it took in none. The
repository's common check calls no hosting service, so only those lanes show the
first of these.

## Scope

1. **Terms.**
   - *Lane PR*: the PR of branch `lane/LANE` that the farm opens once a round is
     ready. It holds one commit, the *PR commit* (`pr_head` in the lane's PR
     journal), made from the lane's judged commit.
   - *Hosted*: a repository whose `.agent-harness.json` names the service `github`
     or `bitbucket`; *local*: one that names `local`.
   - *Selected main*: the hosting service's main branch in a hosted repository and
     local main in a local one (`scripts/repo_policy.py` `selected_main`).
   - *Turn*: the Supervisor runs the steps that fetch or move a repository's main
     one turn at a time, each turn being one or more steps of one lane.
   - *Item*: a question or notice of the farm that waits for an answer, kept in
     `docs/human-input/`. A *failed step* of the Supervisor has one, which goes to
     the session that started the investigation and holds the step's output.
   - *Kept agent*: the investigate agent that stays with its lane until the lane
     closes.
2. **The farm merges an open hosted lane PR** in the landing step
   (`harness/farm/integrate.py` `finish_merged`), in every hosted repository. What
   must hold before a lane PR opens stays as it is, and nothing further is asked
   before its merge. The step
   - refuses, as today, a PR that is not the lane's or whose head is not the PR
     commit (`pr_identity`), and exits 9 when the PR is the lane's and is closed without
     a merge;
   - fetches the selected main, and exits 8 when it cannot;
   - merges the PR commit with it in the object store alone, and exits 5 when they
     conflict;
   - under the repository's queue lock (`scripts/todo_v3.py` `queue_lock`) requires,
     as `require_local_lane` does for a local PR, that the row is open and the lane
     not closed, closing the PR and exiting 1 when either has ended, and asks the
     service in the same hold of the lock to merge the PR commit (`merge_pr`). A drop
     of the row is so recorded before that check or after the service has answered;
   - reads the PR again. When the service shows it merged, the step brings local main
     up to it, writes the `LANDED` item and closes the lane, as it does today for a PR
     it finds merged. When the service shows it open or closed without a merge, the
     step exits 9.

   When GitHub answers 405, the merge is tried again after 2, 5 and 10 seconds, with
   the queue lock released in between and the row and the lane checked again before
   each try. `scripts/land_records.py` `merge_branch` has these waits today, and both
   use one function for them. Any other refusal, a 405 at the last try and a call that
   fails are exit 1, with the service's message in the output. The step run again
   finds a PR that was merged or closed meanwhile as such.
3. **The Supervisor** (`harness/supervisor/farm.py`) takes a lane from its round to
   main by the table below. Exit 9 means that the service took the merge and does not
   show it yet, or that the PR is closed without a merge; the read in `waiting` tells
   the two apart (T15 to T19). In `waiting` the Supervisor only reads the PR (T11, T17)
   and does not ask for the merge again; the step's entry in the Supervisor's registry
   keeps the time of the exit. The item of `overdue` goes to the session that started
   the investigation and says that the service took the merge at that time and the PR is
   still open.
   When the row is dropped in `waiting`, its PR is closed, as today, if it is still
   open; if the service finishes the merge first, the work is on main although the row
   is dropped, and nothing prevents that.

   Every event of the table is about one lane. `round` is a lane whose round runs, or
   which waits at an item whose answer starts or resumes a round; `failed` is a lane at
   a failed step; `overdue` is one at the item of a merge the service has not finished.
   The events "exit N" are the end of the state's own step: `judging` runs
   `integrate.sh LANE --check-only`, `merging` runs `integrate.sh LANE`, `waiting` runs
   `follow.py read-pr`, `following` runs `follow.py follow-main` and `taking` runs
   `repo_policy.py selected-main`. "Any other exit" includes a step that ended without
   an exit status, as by a kill or a restart of the machine; its item is today's item of
   such a step (`escalate_no_exit`).

   Two events go before every row of the table, in any state:
   - *The row is dropped*: the lane's steps are removed, as today, and the lane is `ended`.
   - *The lane is closed*, by another lane's landing that brought its close record to
     local main or in any other way: the lane is `ended`. The Supervisor finds this when
     a round or a step the table names is about to start for the lane, when one has
     ended, whatever its exit, and when its item is answered; it then removes the lane's steps
     (`lane_gone`), starts none and writes no item. A step of `merging` or `following`
     that has started, and its run after an answer, goes on and ends by the table, as
     today (`kept_after_close`).

   | row | current state | event | condition | next state | action |
   | --- | --- | --- | --- | --- | --- |
   | T1 | round | a round ends ready and does not stop for the kept agent | — | judging | the step takes a turn of its own |
   | T2 | round | a new round is due: the last one left open items, or an item's answer starts one | the lane has a round on record | taking | the step takes a turn of its own |
   | T3 | round | a new round is due: the last one left open items, or an item's answer starts one | otherwise | round | the lane's first round starts without a main to take in |
   | T4 | round | * | — | round | as today |
   | T5 | judging | exit 0 | — | merging | the step runs in the same turn |
   | T6 | judging | exit 5 | — | taking | the step runs in the same turn |
   | T7 | judging | any other exit | — | failed | none |
   | T8 | judging | * | — | judging | none |
   | T9 | merging | exit 0 | — | ended | none |
   | T10 | merging | exit 5 | — | taking | the step runs in the same turn |
   | T11 | merging | exit 9 | — | waiting | the step runs 60 seconds later, in no turn |
   | T12 | merging | exit 10, of a local PR only | — | round | an item, whose answer makes a new round due, as today |
   | T13 | merging | any other exit | — | failed | none |
   | T14 | merging | * | — | merging | none |
   | T15 | waiting | exit 0 | the PR is merged | following | the step takes a turn of its own |
   | T16 | waiting | exit 0 | the PR is closed without a merge | ended | the session that started the investigation is told, and the lane stays open until its row is dropped, as today |
   | T17 | waiting | exit 0 | the PR is open and the service took its merge less than 10 minutes ago | waiting | the step runs again 60 seconds later |
   | T18 | waiting | exit 0 | the PR is open and the step, stored before this work, holds no time of exit 9 | judging | the step takes a turn of its own |
   | T19 | waiting | exit 0 | otherwise | overdue | the item is written |
   | T20 | waiting | any other exit | — | failed | none |
   | T21 | waiting | * | — | waiting | none |
   | T22 | following | exit 0 | — | ended | none |
   | T23 | following | any other exit | — | failed | none |
   | T24 | following | * | — | following | none |
   | T25 | taking | exit 0 | — | round | a new round starts with the commit the step printed (item 6) |
   | T26 | taking | any other exit | — | failed | none |
   | T27 | taking | * | — | taking | none |
   | T28 | failed | the failed step's item is answered | — | the state the step failed in | the step runs again, in a turn of its own when it took one; when it had no exit status and its launch has written one since, that exit is acted on instead, as today |
   | T29 | failed | * | — | failed | none |
   | T30 | overdue | the item is answered | — | judging | the step takes a turn of its own |
   | T31 | overdue | * | — | overdue | none |
   | T32 | ended | * | — | ended | none |

4. **Removed from the landing**: the part of `finish_merged` that leaves a hosted PR
   to the owner, with its message; in `farm.py` the judging of a waiting PR that leads
   back to waiting (`recheck` and `judged` in a step's `ctx`), `check_main`, and the
   reading of the commit from the `--check-only` line; in `follow.py read-pr` the
   `git ls-remote` and the `main` and `moved` it prints. `read-pr` still accepts
   `--judged COMMIT` and ignores it.
5. **What the merge relies on.**
   - GitHub, `PUT /repos/{owner}/{repo}/pulls/{number}/merge`: merges only when the
     PR's head is the `sha` given; 200 merged, 405 not possible, 409 another head.
   - Bitbucket Cloud, `POST /2.0/repositories/{workspace}/{repo_slug}/pullrequests/{id}/merge`:
     200 merged; 202 accepted and not finished. It takes no expected head;
     `merge_pr` reads the PR just before and refuses another head.
   - The queue lock is held for the calls of one try, each limited to 60 seconds. What
     writes the repository's items meanwhile waits, the Supervisor included.
6. **Every new round from a lane's second on is given the newest selected main**, in
   hosted and local repositories alike: the Supervisor starts it with
   `round.py --rejoin-main COMMIT` (T25), after a step that takes a turn; the round
   waits for the repository's turns before it. A round that is taken up again
   (`--resume`, `--go-on`) is not a new one and takes nothing in. From an item's answer
   to the start of the new round, the `taking` step included, the lane counts as
   answered for `scripts/investigate.py amend`, as it does today up to the round.
   `scripts/status_view.py` shows a lane in `taking` as running, not as landing.

   What a lane changed is judged from where it last joined the selected main as the
   repository holds it (`selected_main_ref`), not local main, in `validate_lane` and
   `notes_only_issue` of `scripts/todo_v3.py` and in `judged_base` of `round.py`. A main
   the lane took in that local main has not reached yet is no change of the lane. These three fetch nothing.
7. **`harness/workers/scripts/round.py` merges that main into the lane** by the table
   below, after it has written the new round's record and before the round's first
   worker starts. It always makes a merge commit of two parents. No worker is told to
   run `git merge`.
   - *Putting the worktree back* is what `harness/workers/scripts/lane_tests.py`
     `restore` does: a hard reset to the lane's last commit, and the removal of
     untracked files that git does not ignore, except under `_dev/farm/`.
   - A round that ended or was killed in `merging` is followed by a new one. As today,
     `--resume` takes up only a worker's answered question and `--go-on` only a finished
     round.
   - The state is in the last round's record and is read together with the worktree: a
     merge is in progress when the worktree's Git directory holds `MERGE_HEAD`. A
     worktree is clean when `worktree_clean` of `round.py` finds it so. The round lock
     that `round.py` holds keeps two rounds of a lane from running at once.

   | row | current state | event | condition | next state | action |
   | --- | --- | --- | --- | --- | --- |
   | T33 | settled | a new round is given a main | the lane's last commit holds that main, or the worktree is not clean | settled | no merge; what is uncommitted stays for the round's workers, as today |
   | T34 | settled | a new round is given a main | otherwise | merging | the record is written first, then the merge starts |
   | T35 | settled | * | — | settled | none |
   | T36 | merging | the merge ends without a conflict | — | settled | the script commits it |
   | T37 | merging | the merge ends with conflicts | — | conflicted | the merge stays in progress in the worktree |
   | T38 | merging | git fails in any other way | the worktree can be put back | settled | it is put back, and the round stops with git's message, as at any error of its own |
   | T39 | merging | git fails in any other way | otherwise | merging | the round stops with git's message |
   | T40 | conflicted | a worker ends the merge without committing it | — | settled | none |
   | T41 | conflicted | a new round starts, given a main or not | — | conflicted | no newer main is taken in; the brief of item 8 names the main commit being merged and the files still conflicted |
   | T42 | conflicted | a worker commits the merge | — | settled | none |
   | T43 | conflicted | * | — | conflicted | none |
   | T44 | merging | a new round starts, given a main or not | the worktree can be put back | settled | it is put back; the new round's own start then follows from `settled` |
   | T45 | merging | a new round starts, given a main or not | otherwise | merging | the new round stops with git's message |
   | T46 | merging | * | — | merging | none |

8. **A conflict is resolved by the round's first worker**: the fixing reviewer, or the
   writer in a round that has one. Its brief says that the script has started the merge
   of that main commit, names the conflicted files, and tells it to resolve them within
   the row's requirements, to stage them and to finish the merge with a `git commit`
   that names no path. It also tells it to ask, as a worker asks any question, about
   what the Spec does not settle; a kept agent gets that question. The round is then
   reviewed and checked as any other.
9. **The round record** holds one main commit in `rejoin`. When a merge was started in
   the round, or was in progress when it started (T41), that is the commit being merged,
   with its state in the table of item 7 and the conflicted files, and not a newer one
   the round was given. Otherwise it is the commit the round was given, with the reason
   no merge was started: the lane has it already, or the worktree was not clean. A round
   whose judged commit lacks the commit being merged has an open item of source
   `rejoin`. While the merge is in progress, its text names the main commit and the files
   still conflicted and asks for what the brief of item 8 asks. When the merge was ended
   without a commit, its text says so, and that the script takes in main at the start of
   the next round and the item asks nothing of a worker.
10. **The owner's look** (`harness/workers/scripts/lane_stage.py` `look_due`). The merge
    commit that `round.py` makes without a conflict has a subject beginning `farm:`;
    `script_merge` recognises it, and no new look is due for it. The message prepared
    for a conflicted merge does not begin so. `script_merge` answers no, and does not
    fail, for a commit whose parents conflict.
11. **A correction of the Spec during a conflict.** While a merge is in progress in the
    lane's worktree, `investigate.py amend` changes no file of it and does what it does
    while a round runs: it notes that a correction is wanted and says to run it again
    when the lane has stopped for it. A round that ends with the merge still in progress
    does not stop for the correction, which stays wanted.
12. **Removed from the round**: the passage of `task_text` in `round.py` that tells a
    worker to run the merge and authorizes it; `latest_rejoin`, and with it the
    requirement on later rounds to merge a main not yet merged; and the refusal of
    `--rejoin-main` after a round that did not exit 0.
13. **The change-over.** The Supervisor starts `integrate.py`, `follow.py` and `round.py`
    anew for each step; they change as soon as this work is on main, while a running
    Supervisor keeps its old `farm.py` until it is stopped and started.
    - Until then a lane PR that gets ready is merged by the farm, one that already waits
      goes on waiting, and a lane takes in main only when it was sent back for a
      conflict. The new scripts take the old Supervisor's calls, and the old Supervisor
      the new scripts' output.
    - After the start, every lane PR still waiting is judged and merged (T18), and steps
      and round records stored before this work are served. A stored `rejoin` without a
      state counts as `settled`, or as `conflicted` when a merge is in progress in the
      worktree.
    - The owner merges this work's own PR.
    - Going back is a revert on main and a start of the Supervisor. A merge the farm has
      made is undone only by a further PR.
14. **Texts** that say the owner merges a lane's PR, that the owner decides every landing
    or that a worker merges main are rewritten to what this work does:
    - `harness/global/CLAUDE.md`, section Authority: the farm merges a finished lane's
      PR, and the owner still decides every other landing it names. Its render
      `harness/generated/AGENTS.md` is made again with `scripts/render_harness.py`.
    - `README.md`: the sentence that the farm merges ready local lane PRs, and the first
      paragraph of "Resident Supervisor".
    - `scripts/investigation-spec.md`, first bullet of Constraints: the owner decides
      irreversible operations, and the farm merges the finished lane's PR.
    - The message of `combine_refused` in `harness/farm/integrate.py`: the script takes
      main into the lane at the start of its next round, whose first worker resolves the
      conflict.
    - `scripts/todo_v3.py` `worker_brief`: landing is the farm's and not the worker's.
    - The docstrings and comments on this in `harness/farm/integrate.py`,
      `harness/farm/follow.py`, `harness/farm/spec.py`, `harness/workers/scripts/cleanup.py`,
      `harness/workers/scripts/round.py` and `scripts/land_records.py`.

## Judged by the owner

## Preconditions

- The credentials the farm uses on GitHub and on Bitbucket may merge a PR in each hosted
  repository it serves.

## Constraints

- The worker completes the work in the lane's worktree within the lane
  contract. The owner decides landing and irreversible operations.
- A worker's edits to the adopted Spec are limited to its Execution notes.
- What can be measured now is measured now, not left for later. When a
  measurement needs the owner's action, everything that action makes
  measurable is measured once the owner has taken it.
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
- The Spec writes no illustrative example: no made-up value, path, name or
  text that stands for a kind of thing.

## Non-goals

- PRs that a session opens outside a lane: the owner still merges them.
- Holding back a single lane from its merge.
- A run of the common check on the result of merging a hosted lane PR with main.
- Any handling of a main that fails its own common check: no comparison of a lane's
  failing checks with main's, and no waiting for main to become green.
- Telling other investigations, linked ones included, that a lane has landed.

## Follow-ups

- t-ah-20261205-002233: After the lane PR of docs/specs/automerge.md (the farm merges a finished lane's hosted PR itself and gives every round from a lane's second on the newest main) is on agent-harness's main: stop and start the Supervisor, so that it runs the new harness/supervisor/farm.py. Then check, on the first lane that finishes on GitHub and the first that finishes on Bitbucket, that the farm merged the PR without the owner, that the lane's LANDED item was written, and that its round records from the second round on name the main they took in or why they took in none.
- t-ah-20261205-002253: In the repository sonylife/demo, correct the line of AGENTS.md, section Authority, that says the owner lands work on main: once the work of agent-harness's docs/specs/automerge.md is on main, the farm merges a finished lane's PR there, and the owner still merges every other PR.

## Execution notes

- Precondition, measured on 2026-12-05 with read-only requests, in every hosted
  repository found on this machine. GitHub: the farm's credential has admin and push,
  merge commits are allowed, and no branch rule on `main` was found (in a private
  repository the plan offers none). Bitbucket: the token has `write:pullrequest` and
  admin; where a rule restricts who merges into `main`, the account that opens the lane
  PRs is the one it lets through. No merge was asked of either service: items 2 and 5
  are shown only by the first lanes after the change-over (t-ah-20261205-002233).
- `round.py` merges with `--no-commit` and then commits with the `farm:` subject, so the
  message git leaves for a conflicted merge does not begin so (item 10).
- Chosen where the Spec says nothing: the item of `overdue` has the kind
  `merge-unfinished`; a round that ends with a merge in progress returns from
  `lane_stage.end_of_round` before every stop and before the lane tests, whose run
  resets the worktree.
- While a merge is conflicted, `todo_v3.load` reads a conflicted Spec as the lane's last
  commit has it. A conflict that spans a heading repeats that heading in the file, and
  the round stopped on it before its first worker, who resolves the conflict, started.
- In a round that starts or finds a conflicted merge, the base the first worker gets is
  computed before the merge is committed, so the diff it is told to read also holds what
  main brought. Landing is judged from the join point at the time of the judgment.
- Checked with disposable scripts, outside the repository: rows T33, T34 and T36 to T45;
  the refusals and exits of the hosted landing step against a bare remote and a stand-in
  service; `amend` and the end of a round during a merge; rows T1 to T3, T5 to T7, T9 to
  T20, T23, T25, T26, T28, T30 and T31. No permanent test was added. The common check
  passed.
