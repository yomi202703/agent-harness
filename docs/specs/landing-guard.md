# landing-guard

## Aim

What a landing on main leaves behind in a repository the farm drives is
checked after every follow of main by one command, and what that command finds
reaches the main session as one item, instead of waiting for a review or the
owner to find it. The known ways a landing is left half done today are closed:
a follow that met a problem is done again in full, a PR merged on the hosting
service by anyone is followed, a landing that stopped after its merge can be
finished by answering its item, and a branch whose PR has merged does not
stay on the remote, whoever merged it. It is reached when, in every
repository listed in `_dev/farm/repositories`, the check run after this work lands names nothing
but what stood there before it (Scope item 2) less the followed commits and
the merged branches item 9 deletes, and when the owner's next merge of a
session PR on Bitbucket reaches local main without a hand-run pull.

## Scope

1. **Terms.**
   - *Selected main*, *hosted* and *local*: as in docs/specs/automerge.md
     item 1.
   - *Follow*: one run of `harness/farm/integrate.py` `follow_remote`, the
     part of the landing step, the `follow-main` step and
     `scripts/land_records.py` that brings local main to the selected main and
     removes what ended with that move.
   - *Followed commit*: the commit named in
     `_dev/farm/controller/main-followed` of the repository's main checkout.
   - *Finding*: one line the check of item 3 prints.
2. **What stands today**, read on 2026-12-08 in the eight repositories of
   `_dev/farm/repositories`; these are the findings the check of item 3
   would print before this work.
   - Local main is the selected main in every one of them.
   - The followed commit is behind local main in MSprimary,
     lab_sonylife_assessment and lab_msad_damage, whose local main the owner
     brought up by hand-run pulls (f-ah-20261205-113637), and is missing in
     ivy and kotodane.
   - Lane 152936-1 of agent-harness, closed on 2026-11-22, still has its
     `_dev/farm/controller/152936-1.json` and its PR journal. The
     Supervisor's registry holds the work entry `lane:152936-1` with status
     `landing`, so `harness/supervisor/supervisor.py` `watch_files` keeps that
     state file open; the material removal keeps a file a process holds open,
     and keeps the PR journal with it; and the entry is dropped only when the
     state file reads `closed` or is gone, while the state file, last written
     before the row was done, reads `landing` (f-ah-20261112-192947). No
     repository has a record under `_dev/farm/controller/leftover/`.
   - Branches other than main whose commit the selected main holds stand on
     the remotes: MSprimary 167 (152 of them `records/`), TDF 71 (53),
     lab_sonylife_assessment 24 (15), lab_msad_damage 3 (1), ivy 1 and
     kotodane 1 (none of them `records/`). agent-harness has none: its GitHub setting
     `delete_branch_on_merge` is on. On Bitbucket, the lane close deletes a
     lane's branch, and nothing deletes the branch of a records landing or
     of a session PR. Each of the 262 on the Bitbucket remotes has a merged
     PR on the service whose head is the branch's commit; the `setup/` branch
     of ivy and that of kotodane have no merged PR.
3. **The check**, `harness/farm/follow.py check --repo REPO`, reads the
   repository and prints one line for each of the following that holds, and
   nothing else. It exits 0 when it prints nothing, 1 when it prints a line,
   and 8 when it cannot read the selected main. It fetches the selected main
   as `follow_remote` does and changes nothing else.
   - In a hosted repository, local main is not the selected main: the line
     says whether local main is behind it, ahead of it, or both.
   - The followed commit is missing or is not local main.
   - A lane whose close record local main holds still has its worktree, its
     `lane/` branch in the main checkout, in a hosted repository its branch
     on the remote, its PR
     journal under the Git common directory's `agent-harness-pr/`, or its
     `_dev/farm/controller/LANE.json`: one line per lane, naming what is left.
   - A row has a record under `_dev/farm/controller/leftover/`: one line per
     row, naming the record.
   - In a hosted repository, a branch on the remote other than the main branch
     points at a commit that the selected main holds: one line giving how many
     such branches there are and how many of them are under each first path
     component of their names.
4. **The follow runs the check.** `follow.py follow-main` runs it after its
   follow, under the same `integration_lock`, and prints its lines after its
   own. The step's exit status stays as today; a finding does not change it.
   The Supervisor (`harness/supervisor/farm.py`) reads the lines of the
   finished step by the table of item 8.
5. **A follow that left something undone with no record of it is not
   recorded as done.** Material a follow keeps, a lane whose branch moved past
   its judged commit or a lane whose PR could not be read included, is kept
   in its row's record under `_dev/farm/controller/leftover/` and taken up
   from there, as today (`harness/farm/row_material.py` `settle` and
   `retry`), and the check of item 3 names that record. Three problems of a
   follow have no such record: a lane of the move with no close entry whose
   close failed, a linked investigation that was not told, and a
   `harnessctl install` that failed. `follow_remote` writes the followed
   commit unless it met one of these three; it writes it when every other
   problem it met was material kept in a leftover record. The next follow
   then starts again from the earlier followed commit and takes up every lane
   and row that came in since. What the earlier run finished is not done
   twice: a `LANDED` item already written is found by its id, as today; a
   linked investigation keeps one landing message per Spec, as today
   (`scripts/investigation_links.py` `tell_landing`); material already
   removed is not found again; and `harnessctl install` runs again, which
   installs the same tree.
6. **A follow without a lane.** `follow.py follow-main` takes `--lane` as
   optional; without it, it follows with no lane of its own (`also` empty).
   The Supervisor starts such a step for each repository of
   `_dev/farm/repositories` 10 minutes after that repository's last
   `follow-main` step ended, or 10 minutes after the Supervisor started when
   none has ended since, in a turn of its own. None is started while a
   `follow-main` step of the repository runs, waits to run, or waits at its
   item. While the repository's `integration_lock` is held the step exits 4;
   that is not a failure, and the next one starts 10 minutes later. Any exit
   other than 0 and 4 is handled as a failed `follow-main` step is today. A PR the owner or a
   session merged on the hosting service is so followed within 10 minutes and
   a turn (f-ah-20261205-113637).
7. **A landing that stopped after its merge is finished by its answer.** When
   the landing step (`integrate.sh LANE`) exits 6, the Supervisor keeps, in
   place of that step, a failed `follow-main` step of the same lane, with the
   landing step's output and its `row-material: ROW: not removed` rows in its
   item. Answering the item runs `follow.py follow-main --lane LANE`, which
   reads no PR journal; today the rerun of the landing step exits 1 on the PR
   journal its first run removed (f-ah-20261207-175137).
8. **The item of the findings.** Each repository has at most one pending item
   of findings, an ESCALATION without a row, addressed as one without a row is
   today (`farm.py` `escalate`). Its text holds the finding lines and the
   command of item 3, and its evidence holds the finding lines; answering it
   resumes nothing. The state of a repository is read from its newest item of
   findings: `none` when it has none or the newest was withdrawn, otherwise
   `pending` or `answered` as that item is. Each event is the end of a
   `follow-main` step of the repository whose output the Supervisor can read,
   with or without a lane, or the answer to the pending item.

   | row | current state | event | condition | next state | action |
   | --- | --- | --- | --- | --- | --- |
   | F1 | none | step ends | it printed no finding | none | none |
   | F2 | none | step ends | it printed findings | pending | the item is written |
   | F3 | pending | step ends | it printed the findings the item holds | pending | none |
   | F4 | pending | step ends | it printed other findings | pending | the item is withdrawn and a new one written |
   | F5 | pending | step ends | it printed no finding | none | the item is withdrawn |
   | F6 | pending | the item is answered | — | answered | none |
   | F7 | answered | step ends | it printed the findings the item holds | answered | none |
   | F8 | answered | step ends | it printed other findings | pending | a new item is written |
   | F9 | answered | step ends | it printed no finding | answered | none |
   | F10 | * | * | — | the same state | none |

   Two runs print the same findings when they print the same lines in any
   order. A step that exits 4 printed nothing and ends no state (F10).
9. **A merged branch is deleted from the remote, whoever merged it.**
   The follow deletes it; nothing in the harness asks Bitbucket to delete
   it at the merge. Bitbucket deletes a PR's source branch at its merge when
   `close_source_branch` is true, and how it treats the other open PRs of
   that branch then is not something the harness can read or rely on:
   Atlassian closed BCLOUD-21474, which asked that the merge not delete a
   source branch while another open PR comes from it, as Fixed on
   2022-08-30 without saying how the fix behaves or whether it reaches a
   merge asked for through the API; for an open PR that goes into that
   branch, the merge offers to retarget it, and the retargeting can fail
   without a word, leaving that PR on the deleted branch (BCLOUD-21623,
   closed on 2025-05-14 as Timed out, without a fix). The follow checks the
   conditions below itself, whatever the merge does. For a merge that does
   not send the flag, Bitbucket falls back to the value set when the PR was
   created, which defaults to false. So the Bitbucket host in
   `harness/farm/integrate.py` sends `close_source_branch: false` in the
   merge body of its `merge_pr`, which keeps the branch at a harness merge
   even when its PR was created with the box ticked, and its `open_pr` sends
   no flag, as today; a PR the owner merges on the Bitbucket web page loses
   its branch at the merge only when the owner ticks the box. GitHub's
   `delete_branch_on_merge` stays as it is: GitHub retargets each open PR
   into the deleted branch to the merged PR's base (GitHub changelog,
   2020-05-19). Every other merged branch is deleted by the
   follow: in a hosted repository, each follow, after its fast-forward,
   lists the branches on the remote and deletes each branch other than the
   main branch for which all of these hold:
   - the selected main holds the branch's commit;
   - the hosting service has a PR from that branch into the main branch that
     is merged and whose head is that commit (Bitbucket gives the head
     shortened; it is then a prefix of the commit);
   - the service has no open PR from that branch into any branch; on
     Bitbucket a PR whose source branch is deleted stays open, and
     BCLOUD-23041 asks for an option to decline such a PR;
   - the service has no open PR into that branch; on Bitbucket deleting the
     destination branch of an open PR leaves that PR unable to take comments
     and re-creates the branch when it is merged (BCLOUD-20758).

   The follow asks the service only about the branches that pass the first
   condition, and only for the merged and open PRs from them and the open
   PRs into them, filtered in the request: on Bitbucket one `pullrequests`
   listing with the parameter `state` given twice, `MERGED` and `OPEN`
   (without it the listing returns open PRs only) and `pagelen=50`, the
   largest page the listing gives, whose `q` names up to 20
   of those branches, each by `source.branch.name` and by
   `destination.branch.name`, read page by page; on GitHub, per branch, one
   `pulls` listing with `state=all` (its default is `open`) and `head` of the
   form `OWNER:BRANCH`, and one with `state=open` and `base` naming the
   branch. A branch is recorded as having no PR only from a listing
   read to its last page without a failure. It keeps, in `_dev/farm/controller/branches-without-pr.json`, each
   branch and commit for which the service had neither a merged nor an open
   PR, and does not ask about that branch again while it stands at that
   commit. The farm calls Bitbucket with the owner's Atlassian account email
   and API token (docs/specs/bitbucket-landing.md item 3), for which
   Atlassian allows 1,000 requests an hour to `/2.0/repositories/*`, counted
   over a rolling hour for the account and shared by every repository and
   the owner's other use of it; past that it answers 429. The first follows
   after this work ask 9 listings for MSprimary's 167 branches, 4 for TDF's
   71, 2 for lab_sonylife_assessment's 24 and 1 for lab_msad_damage's 3, each
   with its further pages. A request that fails, by a 429 or otherwise,
   deletes nothing in that follow and is not a problem of the follow.

   The deletion is `git push --delete` with `--force-with-lease` naming that
   commit, as `harness/farm/row_material.py` `pr_material` deletes a lane's
   branch today. The owner chose this deletion on 2026-12-08, and chose it
   as the only deletion of a merged branch on Bitbucket (item 13), so no
   further word of the owner is asked for it. A branch that cannot be
   read or deleted is left; that is not a problem of the follow, and the
   check of item 3 names what is left. This
   holds for the branches that stand on the remotes from before this work
   too. A lane's deletion at its close stays and finds its branch already
   gone.
10. **A merge asked for through `merge_branch` is waited for.** The
    Bitbucket host's `merge_pr` asks for the merge with the query parameter
    `async=true`, so Bitbucket answers at once with 202 and a `Location`
    header naming the merge's task,
    `.../pullrequests/{id}/merge/task-status/{task_id}`, and the call never
    runs into Bitbucket's 555 for a merge that ran too long.
    The task read answers 200 with `task_status` `PENDING` while the merge
    runs or waits in a queue, and also for a task Bitbucket does not know or
    that has expired, and 200 with `SUCCESS` and a `merge_result` once it has
    merged; it answers 400 with an error object when the merge failed or the
    PR left the merge queue without merging, and 409 when a ref changed
    during the merge. `merge_pr` returns the task link.
    `scripts/land_records.py` `merge_branch`, which `land`,
    `harness/farm/narrow_path.py` and `scripts/setup_repo.py` call, returns
    only once the PR has merged, and raises otherwise, naming the PR's number
    and URL and why. With the link, it reads the task every 5 seconds for up
    to 60 seconds:
    - `SUCCESS`: merged;
    - 400 or 409, still `PENDING` after 60 seconds, any other answer, or a
      read that fails: it reads the PR, since a 400 also answers a task ID
      that Bitbucket does not relate to this PR and so does not by itself
      tell that the merge failed. Merged is merged. Open, after a 400 or
      409, raises as a refusal of the merge with the HTTP status and the
      error object's message, and otherwise with the reason that the merge
      has not finished. Declined, or a read that fails, raises with the
      state or the failure.

    Without a link, as from GitHub, whose merge call answers once the merge
    is done, it reads the PR once: merged is merged, any other state or a
    read that fails raises.

    What each caller does with the raise stays as it does with a failure of
    the merge call today: `land` returns `landed: false` with the reason and
    runs no follow; the narrow-path step meets its T5, whose condition this
    work reads as "a failure comes after the branch left the step and before
    the merge is seen to have finished", so the adoption stops and no lane
    opens from a main that may not hold the items, and a merge that finishes
    later makes a rerun meet T3 (item 11); `setup_repo.py` reports the
    failure.
    The landing step of a lane does not go through `merge_branch`, and it
    reads a task link `merge_pr` returns as `merge_branch` does, with the
    same function: `SUCCESS` goes on as a merge does today; on any other
    answer it reads the PR again, as today: merged goes on; open after a
    400 or 409 is a refusal of the merge, and the step exits 1 with the HTTP
    status and the error object's message, as docs/specs/automerge.md item 2
    has a refusal exit; open otherwise exits 9 (docs/specs/automerge.md
    item 3); and closed without a merge exits 9 as today, the read in
    `waiting` telling it apart. Today `merge_branch` returns the
    PR without reading it again, so on Bitbucket a caller can go on before
    the merge is done.
11. **A narrow-path branch that merged still refuses a rerun.**
    docs/specs/narrow-path.md T3 refuses an adoption whose step branch
    `narrow/NAME` stands, and its Non-goals rely on a merged step branch
    standing on the remote so that a rerun, or a later investigation of the
    same name, meets T3. On GitHub, `delete_branch_on_merge`, on in
    agent-harness, deletes that branch at the merge already; item 9 deletes
    it on Bitbucket too. So `harness/farm/narrow_path.py` `standing` also
    finds the step's branch standing, for T3, when the hosting service, or
    the local service's PR record, has a merged PR from it into the main
    branch whose head the selected main holds; it names that PR as it names
    an open one today. This changes narrow-path's T3 and leaves its other
    rows as they are.
12. **The Supervisor lets go of a closed lane.** When the Supervisor reads a
    work entry of kind `lane`, it drops that entry, as it does today for a
    state file that reads `closed` or is gone, when the lane's close record
    is on the repository's local main (`scripts/records.py` `lanes`),
    whatever the state file reads. The first such read after this work drops
    `lane:152936-1`, and the watch of its state file is closed when the
    watched paths are next armed. Removing that lane's state file and PR
    journal stays as today: `harness/farm/row_material.py closed-lanes` run
    by the owner.
13. **Decision unit.** The work records one decision unit for items 3 to 12,
    its provenance the owner's words of 2026-12-08: 「あと、別件だが、landing
    あとの保証が薄いとの指摘がいろんなreviewからめちゃくちゃ出ている。守りが
    弱すぎてマイナーケースが大量にあるぞって。それらを出ないように、ideaにし
    て今防戦を設けたい。」, the choices of one check with the known gaps closed,
    no common check after a landing and no change to the review's
    instructions, and of the merged branches: 「そもそもmergeされたという状況
    自体を起点にすることはできないのかい？」, then the choice that the branches
    standing from before are deleted too, then, choosing between a deletion
    at the merge by Bitbucket and the follow's deletion with the conditions
    of item 9: 「followの削除だけにする」. Its relation supersedes
    d-ah-20261207-014828 in part: the owner no longer removes the merged
    branches left on the remotes; a follow deletes each one item 9 names.
    A second relation supersedes d-ah-20261208-041615, the adoption of
    docs/specs/narrow-path.md, in part: its T3 also refuses when a merged PR
    from the step's branch has landed (item 11), and its T5 also takes a
    merge not seen to have finished (item 10).
14. **Kept tests** under `tests/`, each with its line in
    `tests/EVIDENCE.jsonl`, show items 3 to 12. No test covers them
    today: `on_landing`, `on_read_pr`, `on_follow_main`, `fast_forward_main`,
    a rerun of `follow_remote`, the remote branch deletion of `pr_material`
    and a Bitbucket 202 have none.

## Verification

- Test: Run from the lane's worktree on a temporary repository whose remote
  is a bare repository in a temporary directory and whose hosting service is
  a stand-in that answers PR reads and listings from a file the test writes,
  `follow.py check` exits 0 and prints nothing when none of the cases of
  Scope item 3 holds; made one at a time, each case makes it exit 1 and
  print one line naming it; and a remote it cannot read makes it exit 8.
- Test: On such a repository, a follow whose `harnessctl install` fails
  leaves the followed commit where it was; a second follow after the cause
  is gone installs, writes the followed commit, and leaves one `LANDED` item
  for the lane and one landing message per linked investigation, not two. A
  follow that keeps a lane's worktree in the row's leftover record, and
  meets no other problem, writes the followed commit.
- Test: On such a repository with branches on the remote, a follow deletes
  each branch whose commit main holds and whose stand-in PR is merged at
  that commit with no open PR, and leaves a branch with only an open PR, a
  branch whose merged PR has another head, a branch with no PR, a branch
  whose commit main does not hold, and a branch that moved between the
  listing and the deletion.
- Test: With a stand-in Bitbucket that answers the merge with 202 and a
  `Location` header, the merge request carries `close_source_branch: false`
  and `async=true` and the PR creation carries no `close_source_branch`; `merge_branch`
  returns only after the task reads `SUCCESS`, and a narrow-path step whose
  task reads `PENDING` for longer than 60 seconds while the PR reads open
  exits 3 under its T5, naming the PR, and opens no lane; a lane's landing
  step whose task read answers 400 with an error object, and one whose task
  read answers 409, each while the PR reads open, exits 1 with the status
  and the error's message, and one whose task read answers 400 while the
  PR reads merged goes on as merged; and
  `scripts/land_records.py` returns `landed: true` when
  the task reads `SUCCESS` on its third read, when it reads `PENDING`
  for longer than 60 seconds while the PR reads merged, and when the task
  read answers 400 while the PR reads merged; `landed: false`,
  with the PR's number and URL and no follow, when the task reads `PENDING`
  for longer than 60 seconds while the PR reads open, and when the task read
  answers 400 or 409 while the PR reads open.
- Test: With a stand-in Bitbucket and 45 branches on the remote whose
  commits main holds, a follow makes 3 listings, each with `state` `MERGED`
  and `OPEN`, `pagelen=50` and a `q` naming its branches, reads each listing's further
  pages, leaves a branch whose open PR goes into a branch other than main
  and a branch that an open PR goes into,
  makes no read for a branch whose commit main does not hold, records no
  branch from a listing that failed, and, on the next follow,
  none for a branch recorded in `branches-without-pr.json` at the same
  commit; when a listing answers 429, the follow deletes nothing and returns
  no problem.
- Test: On a repository set up by `scripts/setup_repo.py --hosting local`,
  after an investigation's narrow-path items have landed and no `narrow/`
  branch or open PR of it is left, a second `harness/farm/adopt.py check`
  of the same name is refused by T3 naming the merged PR; the same holds
  with a stand-in GitHub whose listing shows the PR merged and the branch
  gone.
- Test: The Supervisor's farm, run with stand-in steps that exit as the test
  sets, starts a `follow-main` step without a lane 10 minutes after a
  repository's last one ended, starts none while one runs or waits at its
  item, takes an exit 4 as no failure, and writes, keeps and withdraws the
  item of findings as each row of the table of Scope item 8 says.
- Test: The Supervisor's farm, given a landing step that exits 6 with a
  `row-material: ROW: not removed` line, holds a failed `follow-main` step of
  that lane whose item names the row, and answering it runs
  `follow.py follow-main --lane LANE`.
- Test: The Supervisor, given a work entry of kind `lane` whose state file
  reads `landing` and whose close record is on the repository's local main,
  drops the entry and no longer holds the state file open after its next
  arming of watched paths.

## Preconditions

None.

## Narrow path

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

- Running the common check on main after a landing. A main that turns red is
  left to how docs/specs/red-main.md finds it.
- Changing what the review of a Spec or the investigate agent is told about
  landings (`SPEC_RULES`, `harness/barecheck/reference/check.md`).
- Merge queues, GitHub's and Bitbucket's. None can be on in the GitHub
  repositories the farm drives: agent-harness has no ruleset and no branch
  protection, and ivy and kotodane are private on a plan without rulesets
  (read 2026-12-08). In the four Bitbucket repositories the branch
  restrictions cover only the main branch and hold delete, force, merge and
  push restrictions, and the merge-queue listing
  (`/2.0/repositories/{workspace}/{repo_slug}/merge-queues`) holds no queue. When a queue is on, GitHub's synchronous merge call
  refuses the merge, and `merge_branch` raises that refusal; on Bitbucket,
  item 10 reports a merge still waiting in the queue after 60 seconds as not
  finished, and a later follow takes it up once it has merged.
- A webhook from the hosting service in place of the 10-minute follow of
  item 6. A webhook needs an address the service can reach, and the farm
  runs on the owner's machine with none. The follow fetches main with git,
  which Bitbucket's limit on `/2.0/repositories/*` does not count; it calls
  that API only when a branch on the remote is merged (item 9).
- GitHub's asynchronous merge API, which GitHub's documentation recommends
  over the synchronous call that `merge_pr` makes; moving `merge_branch` to it
  is the work of idea row t-ah-cfca4abcc426cdd557acd0e943e56ba8.
- Telling the owner to restart the Supervisor or a session after a landing
  changes the code they run; that is the work of idea row
  t-ah-4131ccfc2bb8823a3828ba97f69bfe7c.
- Bitbucket's branching-model setting "Delete source branch by default".
  It ticks `close_source_branch` on each PR created after it is turned on,
  so a merge on the web page with the box left ticked deletes the branch
  without the conditions of item 9. The owner, 2026-12-08, chose the follow's deletion alone, and
  the idea row t-ah-55ad48828ddb053dd8be29271d4fd7e1 that held this setting
  is dropped.
- Squash and rebase merges by hand, which leave no merge commit; turning
  them off is the work of idea row t-ah-0709f521a543f039a0418c2c29989c7d.

## Follow-ups

## Execution notes

- Lane f043fbd7-1, round 1. Items 3 to 12 are implemented in
  `harness/farm/follow.py` (`check`; `follow-main` with `--lane` optional,
  running the check after its follow under the same lock),
  `harness/farm/integrate.py` (`follow_remote` writes the followed commit
  unless an unrecorded problem was met; `delete_merged_branches`; Bitbucket
  `merge_pr` with `async=true` and `close_source_branch: false`;
  `await_merge`; `merged_prs` of each host), `harness/farm/row_material.py`,
  `scripts/land_records.py` (`merge_branch` raises `NotMerged`),
  `harness/farm/narrow_path.py` (`standing`), `harness/supervisor/farm.py`
  (items 6 to 8) and `harness/supervisor/supervisor.py` (item 12). The
  decision unit of item 13 is d-ah-20261208-123409, with relations
  r-ah-20261208-123410 and r-ah-20261208-123411. The kept tests are in
  `tests/test_landing_guard.py`.
- Each line the check prints starts with `finding: `; the Supervisor reads a
  finished `follow-main` step's lines by that prefix.
- The check exits 8 also when it cannot list the branches on the remote, as
  it cannot then read what item 3's last case asks.
- A lane's branch on the remote whose commit main holds is named both in its
  lane's line and in the count of merged branches.
- Premise found incomplete: item 5 says material a follow keeps is in its
  row's leftover record "as today"; a row whose removal raised had no record
  today. `remove_rows` now writes one for it, so it too is taken up by
  `retry` and named by the check.
- Only a `follow-main` step without a lane takes exit 4 as no failure (item
  6); a lane's `follow-main` step that exits 4 is escalated as today.
- How the Verification was run: the narrow-path tests call
  `narrow_path.land` (T3 on a repository made with `git init` and a local
  configuration, then with a stand-in GitHub; T5 with the step's item scripts
  and common check replaced by one commit landed through `merge_branch`)
  rather than `harness/farm/adopt.py check` on a repository set up by
  `scripts/setup_repo.py`; the Supervisor tests call the farm's handlers on
  entries whose exit the test sets rather than launching `step_launch.py`;
  the Bitbucket stand-in answers in place of `Bitbucket.exchange`, and the
  60-second wait is shortened in the tests.
- Not measured here: the Aim's two conditions, the check in each repository
  of `_dev/farm/repositories` after this work lands and the owner's next
  Bitbucket merge of a session PR, can be read only once the work has landed
  and a follow has run. The check was not run against the real repositories
  from this lane, since its fetch writes the remote-tracking ref of a main
  checkout outside the lane's worktree.
- Lane f043fbd7-1, fixing review. GitHub's `pulls` listing gives a merged
  PR's `merged_at` and no `merged` field (read on agent-harness's listing,
  2026-12-08), so `GitHub.form` now reads either; before, the follow of
  item 9 and `standing` of item 11 saw every listed merged PR on GitHub as
  closed. The kept tests' GitHub stand-in answers as the listing does.
