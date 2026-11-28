# A closed lane's herdr runs stop being kept once their workspace is gone, and what earlier lanes left is removed

## Scope

1. `harness/workers/scripts/scratch.py` `Tabs.of` counts herdr's
   `workspace_not_found` answer to `herdr tab list --workspace W` as that
   workspace holding no open tabs, as `harness/workers/scripts/cleanup.py`
   `list_tabs` has done since commit 0ff0b11e3 (2026-11-11: "A closed
   workspace took its tabs with it, so they are already gone"). Every other
   nonzero answer still raises as today, and the run stays kept and named.
   The old handling, under which `Tabs.of` raised on `workspace_not_found`
   too and `scratch.py` kept such a run as `unreadable: herdr tab list
   failed: code=workspace_not_found`, is removed.
   So `scratch.py lane` and `scratch.py sweep` treat a run whose recorded
   workspace herdr no longer has as having no open worker tab: its scratch
   is removed (by `sweep` only when the run has no open question, as
   today), its records are kept, and it is not reported under `kept`;
   `scratch.py lane --check-only` reports no working tab for such a run
   and, as today, removes nothing. `close_lane.py` then no longer reports
   "herdr runs tied to the lane were kept" for such a lane, its
   `--after-merge` close no longer exits 1 for it, and
   `harness/farm/row_material.py` `lane_runtime` runs on that pass and
   removes the lane's round directories and lane-run index, and its PR
   journal `.git/agent-harness-pr/<lane>.json` when nothing else of the
   lane is kept, as today (a lane whose Claude project directory or held
   path is kept keeps its journal and its leftover record).
   The answer is a nonzero exit whose code `_common.error_code` reads from
   the JSON `_common.run_herdr` parses (stdout, else stderr), matched by
   that exact code, as `cleanup.py` and `harness/farm/controller.py`
   `workspace_exists` match it: on 2026-11-27
   `herdr tab list --workspace wZZZ` answered
   `{"error":{"code":"workspace_not_found","message":"workspace wZZZ not found"}}`.
   This item changes nothing of how `scratch.py` keeps the clause of
   d-ah-20261013-205244 that a run with a live worker or an open question
   is never touched, which holds today as follows and holds so after it:
   the live-worker half for both `lane` and `sweep`, herdr's answer
   staying the source of liveness, and a workspace herdr answers
   `workspace_not_found` for holding no worker tab of the herdr session
   asked; the open-question half for `sweep`, which reads an open
   question from the run's own files whatever herdr answers; and not the
   open-question half for `lane`, which commit `be60a9445` of 2026-10-25
   set aside for a closing lane on the owner's order of that day to fix
   every open failure record ("a closing lane's unanswered questions no
   longer keep its runs"), no relation recording it. Item 2 sets both
   halves aside for its own lanes, as it says.
   herdr is asked through the session the calling process is attached to,
   as every herdr-ops call is today; on 2026-11-27 `herdr session list`
   listed only `default`.
   The `scratch.py` module docstring and the `harness/farm/close_lane.py`
   docstring that
   describe when a lane's run is kept say so; no `.md` file outside
   `docs/decisions/`, `docs/specs/` and `_dev/` describes that keeping
   (searched 2026-11-27 for `workspace_not_found`, "runs tied to the lane",
   kept herdr runs, `scratch.py` and lane-runs).
   Grounds: on 2026-11-27, every landing re-closed about 30 lanes closed
   between 2026-10-15 and 2026-11-20, about 360 herdr calls and 5-10+
   minutes per landing (owner, 2026-11-27: 「これなんでこんなに時間かかるの？」):
   `harness/farm/integrate.py` `follow_remote` (`pending_landed_lanes`)
   selected each because its PR journal remained, and `row_material.py`
   `lane_runtime` keeps a journal while anything of the lane was kept. The
   main session then moved those 30 journals, 152936-1's among them, out
   of `.git/agent-harness-pr/` into its own session's scratchpad, and
   by 2026-11-29 into `~/harness/agent-harness/.git/agent-harness-pr-parked/`
   in the repository's Git common directory, which lasts across restarts
   and which no code reads, where all 30 lay, the same as the scratchpad
   copies (owner, 2026-11-29) (to be put back before the first listing; see Follow-ups). Afterwards `scratch.py lane --lane 152936-1
   --check-only` and `--lane 120304-1 --check-only` in the main checkout
   each kept every run (8 and 2) with `unreadable: herdr tab list failed:
   code=workspace_not_found`. 120304-1's material was removed later that day
   by the controller's `row_material.py retry`, which no longer ran its
   after-merge close once its journal was gone; 152936-1's leftover record
   stayed, because its Claude project directory
   `~/.claude/projects/-Users-ivymee-harness-investigate-local-main-investigate`
   still made each retry run its after-merge close, which failed on
   `scratch.py lane` (the record was last rewritten 2026-11-27 02:53), until
   by 15:44 that day the record, the lane's lane-run index and its round
   directories were gone (owner, 2026-11-27: 「対応した」), its Claude project
   directory still there at 15:47. Of the runs the closed lanes' lane-run
   indexes listed that morning, 590 had
   their scratch removed already, 206 ledgers no longer existed, and the
   other 20, 8 of 152936-1 and 12 of lanes 010451-1, 022512-1, 034625-1,
   035535-1, 043109-1 (2), 132553-1, 132553-2, 150938-1, 182433-1,
   210908-1 and controller-1, were in workspaces `wB1`, `wZ`, `w18` and
   `wBH`, which herdr answered `workspace_not_found` for; by 15:47 the 12
   remained, 152936-1's index being gone. A workspace herdr
   restores after a restart keeps its id, so it is listed and not taken
   for gone: herdr saves each workspace's `id` in
   `~/.config/herdr/session.json`, and the installed herdr 0.9.0 restores
   a saved workspace under that id (`src/persist/restore.rs`
   `restore_workspace` takes the snapshot's `id` and generates one only
   when the snapshot has none, at tag `v0.9.0` of
   github.com/ogulcancelik/herdr); workspaces `w1A` and `w1C`, recorded
   in lane-round and investigation ledgers on 2026-11-20 and 2026-11-24,
   were still listed on 2026-11-27 after the herdr server's start on
   2026-11-26 13:39 (its socket's creation time).
2. `harness/farm/row_material.py closed-lanes --repo REPO` removes, in one
   run, the files that lanes closed earlier left and nothing removes now
   (owner, 2026-11-27: paths only). It resolves REPO as `Removal` does,
   to the repository's main checkout (`records.main_checkout`) and its
   Git common directory (`records.common_dir`), so that each
   `_dev/farm/...` and `docs/...` path below is the main checkout's and
   each `.git/...` path, `.git/herdr-ops/lane-runs/` and
   `.git/agent-harness-pr/` among them, is the common directory's,
   whichever of the repository's checkouts REPO names. It finds lanes as `row_material.py`
   does, through `scripts/records.py` `lanes`: each lane's open record
   under `docs/lanes/opened/` with its close record's fields from
   `docs/lanes/closed/`, a lane being closed when it has `closed_at`, its
   row being the record's `row_id` and its worktree the record's
   `worktree`; a record with no `row_id` is a lane with no row. A failed
   `records.lanes` read, a record of any lane, selected or not, whose
   `worktree` is not a nonempty string (all 375 entries `records.lanes`
   gave late on 2026-11-28 held one: 374 lanes, grill-run-p0 twice, every
   one of them closed), or a `.agent-harness.json` that cannot be read stops
   the run as a run that stops on an error below, since the worktree path
   decides both whether a lane is kept whole and which Claude Code
   project directory is its. Material named after no lane those records list is not
   touched: on 2026-11-27 every lane-run index, PR journal and
   `_dev/farm/controller/<lane>.json` named a listed lane, every one of the
   371 closed lanes' records named a worktree at 15:47, and the only round
   directories named after no listed lane were the six Non-goals name.
   Its lanes are the closed lanes whose
   row is `done` or `dropped` and the closed lanes whose record names no
   row; a row's status is read as `row_material.py remove` reads it
   (`row_status`, the last state `records.row_states` lists), and a lane
   whose row is neither (including a row no state record lists) is left
   untouched, as `remove` refuses such a row: it is neither listed nor
   written to FILE nor counted in the exit status as a lane, while a path
   it names that a listed lane names too is kept as that listed lane's,
   with this lane as its reason, below, since `row_material.py
   remove --row` removes the material of every lane of its row once the
   row ends (on 2026-11-27 no closed lane had such a row: 160 had a `done`
   row, 14 a `dropped` row and 197 no row, at 15:47; the one open lane, 183930-1,
   belonged to row t-ah-20261126-183930, then `idea`).
   A lane's paths, its runs' records among them, are those
   `Removal.lane_runtime` removes for it on
   2026-11-27, which removes each run directory whole, its `report.md`,
   ledger, events and trace included, as `docs/specs/work-placement.md`
   (adopted by d-ah-20261111-122356; owner, 2026-11-11: 「a」 to removing
   the records herdr-ops keeps for a lane's runs) replaced the clause of
   d-ah-20261013-205244 that kept them in every case, and with it the
   ground of d-ah-20261015-144840, which removes a closed lane's Claude
   Code project directory because what the work was stays in those kept
   reports and ledgers, among other records; that unit's choice to
   remove the project directory stands, and what the work was stays in
   the commits, decisions and TODO rows it also names, while its "and
   nothing else" was set aside before this work by
   `docs/specs/work-placement.md` item 2 (adopted by d-ah-20261111-122356),
   which has a lane's close also remove the worktree's Claude Code
   temporary tree with its project, as `close_lane.py`
   `close_claude_project` does today through `remove_claude_temp` since
   commit `94da4d5f3` of 2026-11-11, no relation recording it; of the
   Claude Code directories this item removes only what
   `close_claude_project` removes today, as below. The paths
   `Removal.lane_runtime` removed for a lane on 2026-11-27, named here so
   that a later change to it does not change them, are: its round directories (`<lane>` and `<lane>-c<N>` under
   `_dev/farm/rounds/`, `<N>` being digits, as `Removal.round_dirs`
   found them on 2026-11-27),
   `_dev/farm/controller/<lane>.json` and `<lane>.lock`, its review record
   and lock `_dev/farm/controller/reviews/<lane>.json` and `<lane>.lock`,
   the answer files `_dev/farm/controller/answers/<id>.txt` and
   `<id>.owner` of each human-input item `scripts/records.py`
   `input_items` lists with that `lane` (a failed read of those items
   keeps every lane whole, where `lane_runtime` today reads it as no
   items), the run directories its lane-run index
   `.git/herdr-ops/lane-runs/<lane>.txt` lists (the parent directory of
   the ledger each of its lines names, as `Removal.lane_ledgers` read it
   on 2026-11-27, removed only when it lies inside a round directory
   listed for removal or under the herdr-ops runs root
   `harness/workers/scripts/_common.py` `runs_root` names; a run directory
   inside a round directory listed for removal, the lane's own or another
   listed lane's, is not listed apart from it and goes with it; one
   inside a round directory of the lane that is kept is kept with that
   directory, not removed apart from it, and so keeps the index; and a
   run directory elsewhere, such as one inside the six round directories
   the main session deletes by hand (see Non-goals), is kept and
   reported, and so keeps the index (on 2026-11-27, of the 598 closed
   lanes' run directories on disk, 530 lay inside their own lanes' round
   directories, 68 inside the six, and none inside another lane's round
   directory or under the runs root)), that index, and its PR journal `.git/agent-harness-pr/<lane>.json`; and the
   Claude Code project directory and temporary tree `close_lane.py`
   `close_claude_project` removes for the lane's worktree, the project
   directory kept when that
   function keeps it (a transcript in it naming another cwd than the
   worktree, so another path whose name Claude Code flattens the same way
   keeps it; a directory holding files none of which names the worktree
   as its cwd; or a live session; a directory holding no file is
   removed), and also kept, with its reason reported, when any file in
   it was modified after the lane's `closed_at` (each regular file under
   it, at any depth, compared by its `st_mtime` with `closed_at`
   read as the UTC time it records, as `2026-11-22T14:47:36Z`, in the
   form `%Y-%m-%dT%H:%M:%SZ` that `close_lane.py` writes it in (all 375
   closed entries `records.lanes` gave late on 2026-11-28 held that form); a selected
   lane's `closed_at` not in that form stops the run, a lane outside the
   selection needing no `closed_at`, since it keeps any path it shares
   whatever its file times, as a run that stops on an error below,
   which then removes nothing but, under `--dry-run`, the earlier FILE
   it removed first, since the lanes and paths are worked out before any
   other removal; a
   directory's own time does not count, since a removal inside it changes
   that time), so that a later session run
   at the same path is not removed with the lane's (owner, 2026-11-27:
   keep it when a record follows the close; 152936-1's newest transcript
   was written at 23:24 on 2026-11-22, before its close at 23:47 that day,
   and in 182433-1's and 181937-1's no file was newer than the lane's
   close, the newest 2 seconds and about 5 minutes older, read on
   2026-11-27;
   on 2026-11-27 the three directories left held only
   transcripts and `<session>/tool-results/` files, both of which Claude
   Code's `cleanupPeriodDays` sweep deletes, while auto memory is kept per
   repository, not in a worktree's directory, so a directory that sweep
   has emptied holds no file and is removed), a project directory named after an investigation's worktree
   that the lane took over included (`open_lane.py --existing` makes an
   investigation's worktree its lane's, of the same row; owner,
   2026-11-27: delete it too; on 2026-11-27 lane
   152936-1's was `~/.claude/projects/-Users-ivymee-harness-investigate-local-main-investigate`,
   holding 10 entries; in it and in the two others left that day,
   182433-1's and 181937-1's, every transcript named its lane's worktree as
   its cwd, and each of 152936-1's six transcripts began with a prompt to
   read a file under `_dev/farm/rounds/152936-1/`, a round session's). A round directory goes whether or not a failure
   record names it: 31 of the closed lanes' directories on disk at 15:47
   on 2026-11-27 were named as `_dev/farm/rounds/<name>` in records under
   `docs/failures/records/` (among them `034625-2-c2` and `010451-1`), and those records keep their text and the
   files they name go, as at any row's end today.
   It closes no lane, removes no worktree, deletes no branch, closes no PR,
   stops no process, closes no herdr tab, and runs neither `close_lane.py`
   nor `cleanup.py`. A lane that still has a worktree on disk, a local or
   remote `lane/<lane>` branch, or an open PR from that branch is kept
   whole: none of its paths is removed, and it is reported with what it
   still has. A worktree is on disk when `os.lstat` finds its path; an
   `lstat` that fails other than with `FileNotFoundError` keeps the lane
   whole. The local branches are read from one `git for-each-ref
   refs/heads/lane/` listing, and a listing that exits non-zero keeps
   every lane whole. It asks herdr nothing and runs no `scratch.py`: a run
   directory is removed or kept by the rules of this item alone, none of
   which asks herdr (owner, 2026-11-27: leave the herdr check out), so
   for these lanes it does not keep the clause of d-ah-20261013-205244
   that a run with a live worker is never touched: on 2026-11-28 `herdr
   workspace list` listed `w5`, `w0`, `w1A`, `w1C` and `w1F`, none of
   `wB1`, `wBM` and `wBH`, the workspaces all 598 of the closed lanes'
   run ledgers record. Nor does it keep that unit's clause that a run
   with an open question is never touched: an unanswered question keeps
   no run of these closed lanes, as `scratch.py lane` keeps none of a
   closed lane's run for one since commit `be60a9445` of 2026-10-25,
   made on the owner's order of that day to fix every open failure
   record ("a closing lane's unanswered questions no longer keep its
   runs"; its docstring: "An unanswered question no longer keeps a closed
   lane's run"); five human-input items of item 2's lanes were pending on
   2026-11-28 (lanes 182632-1, 171521-1, 120038-1, 152936-1 and
   183934-1), whose records under `docs/human-input/` it does not touch,
   removing only their answer files as `lane_runtime` does, which change
   no item's state: an answer file is the copy of an answer's words that
   `harness/farm/controller.py` writes for delivery to a worker once an
   item is answered, while each item's state is the records under
   `docs/human-input/`, and none of the five had an answer file under
   `_dev/farm/controller/answers/` on 2026-11-28; all five were
   `LANDED` items, which `integrate.py` `write_landed` writes to tell a
   row's origin session that its lane landed, each saying "Nothing waits
   on this item", and whose answer resumes nothing (`write_landed`'s
   docstring), so they stay pending for that session to answer as any
   `LANDED` item does. Its worktree is the path its open record names, which is
   also the path Claude Code names its project directory after, so a
   project directory whose path a later worktree or investigation uses
   again is kept with the lane: while that later worktree is on disk,
   the lane is kept whole, and once it is gone, the project directory is
   kept by the file-time rule above while the lane's other paths go by
   their own rules. A path can be
   used again: `scripts/investigate.py start` refuses a name only while
   `_dev/explore/NAME/` exists and opens its worktree at
   `investigate-NAME` beside the main checkout; on 2026-11-28, none of
   the 39 investigation worktrees the closed lanes took over
   (`~/harness/investigate-local-main-investigate` among them) was on
   disk. A path that more than one lane names, two lanes at one
   reused worktree path or one lane with two open records (lane
   `grill-run-p0` had two under `docs/lanes/opened/` on 2026-11-28, the
   only path two closed lanes' records named that day), is listed once,
   and is kept when any lane naming it keeps it, a lane outside the
   selection (an open lane, or a closed lane whose row is neither `done`
   nor `dropped`) counting as one that keeps it, reported with that
   lane, so that the material of a row not yet ended is not removed with
   another lane's (earlier on 2026-11-28 the one lane outside the
   selection, the open lane 202535-1, named no path a selected lane names;
   later that day it had closed and no lane was outside the selection), a project
   directory's file times checked
   against each such lane's `closed_at` and the temporary tree following
   the project directories as above, so that a later lane's session
   at the path keeps it (owner, 2026-11-27: keep it when a record follows
   the close); each lane is handled once, with the `row_id`, `worktree`
   and `closed_at` its entries in `records.lanes` give, and a lane whose
   entries give differing values for any of them is kept whole and
   reported with those values (on 2026-11-28 grill-run-p0's two open
   records held the same fields, and `records.lanes` gives every entry of
   a lane the close fields of the same close record, the first it lists). `closed-lanes` runs only for a
   repository whose `.agent-harness.json` names `github` or `local` under
   `service`; for any other service it stops, its error shown, as a run
   that stops on an error below (owner, 2026-11-28: GitHub and local
   only), since it reads a lane's open PRs on a hosted service only
   through its remote branch, and GitHub closes a branch's open pull
   requests when the branch is deleted ("If the branch is associated with
   at least one open pull request, deleting the branch closes the pull
   requests", GitHub Docs), while on Bitbucket Cloud such a pull request
   stays open: Atlassian's own issue BCLOUD-21850 (2022) states "The pull
   request will remain open with the deleted branch as its source", and
   BCLOUD-23041 (2024, unresolved) asks for an "Option to decline PR whose
   source branch is deleted"; Atlassian's Bitbucket Cloud documentation
   read on 2026-11-28 says nothing either way. For `github` the remote branch is
   read from one live `git ls-remote REMOTE 'refs/heads/lane/*'` listing
   of the remote the repository's `.agent-harness.json` names under
   `remote`, which `pr_material` reads too (`origin` for this repository
   on 2026-11-27, whose `.agent-harness.json` named `github` under
   `service` on 2026-11-28); for the `local` service no remote is read, as
   `pr_material` reads none for it, and the local branch above is the
   lane's branch (a `refs/heads/` pattern, as `pr_material`'s `git ls-remote
   --exit-code REMOTE refs/heads/lane/LANE` names one); a listing that
   fails keeps whole every lane, as `pr_material` keeps a lane whose
   remote it cannot read. For `github` no PR is asked: a lane
   whose remote branch that listing shows is kept whole for it, and
   `pr_material` ends its check at a branch gone from the remote without
   asking the service. For the `local` service, whose PRs
   `harness/farm/integrate.py` `LocalGit` keeps in the Git common
   directory, the lane's open PRs are read with `LocalGit.open_prs` for
   its branch, which only reads, and a read that fails keeps the lane
   whole. `closed-lanes` does not call `pr_material`, which closes PRs and
   deletes remote branches. A directory a
   process holds is kept, as `remove_path` keeps one, and so is a single
   file a process holds open, such as `_dev/farm/controller/<lane>.lock`
   or `reviews/<lane>.lock`, which `remove_path` does not ask about today
   (owner, 2026-11-27: check files too). `closed-lanes` takes its own one
   `lsof -n -Fpn +w` listing of every open file and working directory,
   taken once before anything is removed and not again before each path,
   as `Removal.held` reads one `open_files` listing for every path of its
   removal today, in
   place of `row_material.py` `open_files`, which it leaves as it is, and
   reads it as `Removal.held` does, a path being held when a process other than
   this run and its ancestors has it or anything under its resolved path
   open or as its working directory, and every path kept when that
   listing exits other than 0, since `lsof` exits 1 when it detected any
   error, or writes anything to its standard error, since `lsof` can warn
   and go on with a partial listing, that standard error shown in the
   report; on 2026-11-27 `lsof -n
   -Fpn` (4.91) here exited 0 with nothing on its standard error, and
   on 2026-11-28 `lsof -n -Fpn +w` did the same. The
   ancestors are read from one `ps -axo pid=,ppid=` listing, as
   `row_material.py` `process_table` and `ancestors` read them, taken
   before anything is listed; a listing that exits non-zero stops the
   run, which then removes nothing but, under `--dry-run`, the earlier
   FILE it removed first (below), and writes no FILE, as the
   farm-rebuild Spec's item 9 makes a failed `ps -axo` listing fail the
   step (owner, 2026-11-27 there: 「OK」).
   `closed-lanes` finds a lane's round and run directories by the rules
   above, not through `round_dirs` or `lane_ledgers`, and calls the other
   functions named here (`scripts/records.py` `lanes`, `row_material.py`
   `row_status`, `close_lane.py`
   `claude_project_dirs`, `claude_temp_dir` and `claude_project_problem`) as
   they stand in the tree it runs from. It does not call `remove_path`,
   which takes its holder check from `Removal`'s own listing: it checks
   each path, file or directory alike, against its own one listing above
   and then removes it as `remove_path` does, a directory with
   `shutil.rmtree` and a file or a symbolic link with `unlink`. The farm-rebuild Spec, read on
   2026-11-27 on branch `investigate/farm-rebuild`, names no change to
   these but this: its item 9, which also removes the controller pass's
   retry, makes a failed `ps -axo` listing, which a `Removal` reads when
   it is built, fail the step, and has `row_material.py` run each `lsof`
   with `-w`, which suppresses `lsof`'s warnings; `closed-lanes`' own
   listing does not use `-w`, so that a warning reaches its standard
   error and keeps every path, as above; the lsof manual leaves whether
   warnings are on by default to the build, and `lsof -h` (4.91) here
   printed `+|-w  Warnings (+)` on 2026-11-28, which lsof 4.91's
   `usage.c` prints only when it is built without `WARNINGSTATE`, the
   build whose `store.c` starts `Fwarn`, the suppression flag `-w` sets,
   at 0, so warnings are on by default here; `closed-lanes` passes `+w`,
   which turns warnings on whatever the build's default, so that the rule
   that any standard-error output keeps every path does not rest on how
   lsof was built: lsof 4.91's `main.c` sets `Fwarn = (GOp == '+') ? 0 :
   1` for `w`, so `+w` sets `Fwarn` to 0, and its `misc.c` prints each
   warning only `if (!Fwarn)`; the manual's line "+|-w Enables (+) or
   disables (-) the suppression of warning messages" reads the other way,
   and the source, which the installed 4.91 is built from, decides. Its `close_lane.py` change is the removal of the
   `_trigger_controller` calls, and a drop's `row_material.py` closes a
   lane's open PRs "as it does today". It names no change either to the
   other things `closed-lanes` reads: `integrate.py` `LocalGit.open_prs`,
   `records.py` `input_items` (the Supervisor reads the human-input
   records "as today") and `row_states`, `_common.runs_root`, or how
   `row_material.py retry` reads a leftover record's `row` and
   `completed_lane` (read again on 2026-11-27 at 18:48, the draft not yet
   adopted).
   With `--dry-run --plan FILE` it first removes FILE if a file is at
   that path, before it reads anything else, so that a FILE an earlier
   run wrote is never left to look like this run's (owner, 2026-11-28:
   remove the old FILE first); apart from that it removes nothing,
   writes nothing but FILE, and prints each lane it would handle with each path it would
   remove and each path it would keep with its reason, and each lane it
   would keep whole with what it still has, and ends that printed listing
   with one line of totals: the lanes it would handle, the lanes it would
   keep whole, the paths it would remove with the bytes they hold, and
   the paths it would keep (owner, 2026-11-28: totals of counts and
   size); the bytes are the space the paths take as `du` counts it,
   labelled in that line as space taken, not as space freed, since a file
   whose data APFS shares with a copy elsewhere, or that has a hard link
   outside the removed paths, frees nothing when removed:
   the allocated blocks (`st_blocks` × 512) that `os.lstat` gives for
   each file under the paths it would remove, without following a
   symbolic link, each file counted once by its device and inode, so that
   a hard-linked file is not counted twice (`du -sk` gave 418.57 MiB,
   about 439 MB, for the 133 round directories of item 2's lanes on
   2026-11-28, the "about 419 MiB" below); a file whose `lstat` fails is left out of the sum and
   counted in that line as a file not measured; FILE, written in one atomic
   write once the listing is complete, so that a run that stops on an
   error writes none, is a JSON file holding
   exactly those lanes, each lane's paths to remove apart from its paths
   kept, each kept path and each lane kept whole with its reason. It exits 1 when
   that listing holds anything it would keep (a lane kept whole, a path
   a process holds, another leftover record that names a lane it would
   handle, a lane it would handle being a selected lane with at least
   one path on disk that this listing removes or keeps, so that a record
   naming only lanes whose paths are all gone does not count (owner,
   2026-11-27: exit 1), an index or journal kept as below, or a Claude Code
   project directory or temporary tree kept as above), and 0 otherwise
   (owner, 2026-11-27: exit 1). A leftover record under
   `_dev/farm/controller/leftover/` other than `.closed-lanes.json` names
   a lane when it holds a field `Removal.settle` writes that points at
   the lane: its `row` is the lane's `row_id`; an item's `completed_lane`
   is the lane; or an item's `path`, which `Removal.keep` writes, is one
   of the lane's paths or lies under one (matched as paths are, below),
   or ends in the lane's branch `lane/<lane>`, as `pr_material` keeps a
   branch as `lane/<lane>` or `REMOTE lane/<lane>`. `.closed-lanes.json`
   is never read as such a record, so the `command` it records can give a
   listing that exits 0 once nothing is kept. A run that stops on an error (a
   service other than `github` or `local`, a failed `ps -axo` listing,
   a selected lane's `closed_at` not in the form above, a failed
   `records.lanes` read, a record of any lane with no worktree, an unreadable
   `.agent-harness.json`,
   or, in the real run, a FILE that cannot be read, below) exits 1 too
   and writes no FILE and no record, its error shown (owner, 2026-11-27:
   keep the exit code as it is); it is told apart from a listing that
   keeps something by that error, and a `--dry-run` that stops also by
   FILE not being there, since it removed the earlier FILE first, while
   the real run, which reads FILE and does not remove it, leaves it as
   it was. A write of FILE that fails is an error stop too, exiting 1
   with its error shown; since the write is atomic and the earlier FILE
   was removed first, no FILE is then there. A removal of the earlier FILE that fails stops the run there
   as an error stop, exiting 1 with its error shown and writing no FILE;
   the earlier FILE, not removed, is then still there, and that error
   tells the run apart. `--plan FILE` is required with `--dry-run` as well
   as without it, so every run has the FILE path its recorded `command`
   names.
   A path is written
   and matched with `~` expanded (`os.path.expanduser`), made absolute,
   and its parent directory resolved with `os.path.realpath` while its own
   name is kept, so the Claude Code temporary tree under `/tmp` appears as
   `/private/tmp/...` on macOS and a path that is itself a symbolic link
   is listed, and removed, as the link, which `remove_path` unlinks
   without following today, except a Claude Code project directory or
   temporary tree that is a symbolic link, which is kept and reported, as
   `remove_claude_project` keeps such a project directory (and
   `remove_claude_temp` leaves such a temporary tree in place). A lane's lane-run index is removed only once
   every run directory it lists is gone, and its PR journal only when
   none of that lane's other paths is kept, as `lane_runtime` removes them
   today, so a run directory that is kept or fails to go keeps the index
   that finds it for the next listing. `--dry-run` lists the index for
   removal when every run directory the index names is either already
   gone, listed for removal, or inside a round directory listed for
   removal,
   and the journal when every other path of the lane is either already
   gone or listed for removal, none of them kept, and otherwise as kept
   with the path that keeps it; the real
   run removes the temporary tree only after every project directory of
   the lane is gone, keeping it when one of them is kept or fails to go,
   and removes every lane's index and journal last, after the other
   paths of every lane, so that a run directory inside another lane's
   round directory is gone before the index naming it is judged, by the
   same rules: the index once every run directory it names
   is gone, and the journal only when none of the lane's other paths is
   kept, each kept, as kept, with the path that keeps it otherwise. A lane's Claude Code project
   directories are those `close_lane.py` `claude_project_dirs` names for
   its worktree, and its temporary tree the one `claude_temp_dir` names,
   both named after the worktree's own path, as `close_claude_project`
   takes them today, and not after a directory below it or a round or run
   directory (on 2026-11-28 no directory under `~/.claude/projects/` or
   `/private/tmp/claude-501/` was named after a closed lane's worktree
   with more path after it, none after `_dev/farm/rounds/`, and no
   closed lane's temporary tree was on disk); both are found where
   `claude_projects` and `claude_temp_dir` find them, under
   `CLAUDE_CONFIG_DIR` and `CLAUDE_CODE_TMPDIR` when set, as
   `close_claude_project` finds them (on 2026-11-28 neither variable was
   set in the main session's environment, in `~/.claude/settings.json`
   or in `~/.zshrc`, `~/.zprofile` or `~/.zshenv`, and none of the
   workers the 676 ledgers under `_dev/farm/rounds/` record was spawned
   with an `--env` key);
   `closed-lanes` does not call `close_claude_project`, which removes what
   it decides on its own. It keeps a project directory for the reasons
   `remove_claude_project` keeps one (a symbolic link or not a directory,
   or a reason `claude_project_problem` gives, without its wait for a live
   session to end) and for a file newer than the lane's `closed_at`. It
   keeps the temporary tree whenever a project directory of the lane is
   kept, as `close_claude_project` does, and for no file time of its own
   (owner, 2026-11-28: keep it with the transcripts it keeps), since
   Claude Code keeps each session's scratchpad there "as long as the
   session's transcript" and its retention sweep "deletes the directory
   when it deletes the transcript" (Claude Code documentation, `.claude`
   directory page), and Claude Code 2.1.332 here kept pasted images in an
   `images/` directory of a session there (four such directories under
   `/private/tmp/claude-501/` on 2026-11-28); a process holding it, as for
   any path, or its being a symbolic link, as above, keeps it too. It
   removes both as it removes any other path
   only when FILE names them for removal, so a held one is kept as above;
   `--dry-run` applies the same rules without removing anything. Without
   `--dry-run`, `--plan FILE` is required; a FILE that is missing, is not
   JSON or does not hold the form `--dry-run` writes stops the run, with
   that error shown, before it removes anything or writes or removes
   `.closed-lanes.json`. The run then works out its lanes
   and paths afresh, as `--dry-run` does, and removes only the paths both
   FILE names for removal and that fresh selection produces (owner,
   2026-11-27: the real run acts only on what the listing named); a path
   FILE names as kept, or under a lane FILE keeps whole, is not removed
   even when the fresh selection would now remove it, and counts as a path
   FILE does not name. A path the fresh
   selection produces and FILE does not name for removal is left and kept (owner,
   2026-11-27: a leftover). A path FILE names for removal that the fresh
   selection now keeps (its lane now kept whole, a directory now held, or
   any other keep above) is kept as the fresh selection keeps it, below.
   A path FILE names that the fresh selection no longer produces at all,
   or that is already gone when the run reaches it,
   removed first by another process included, is reported as such, writes
   no leftover record and does not make the run exit 1 (owner, 2026-11-27:
   report only).
   What it keeps (a lane kept whole, a held path, a path FILE does not
   name for removal, a path whose removal fails, an index or journal kept as above, a
   Claude Code project directory or temporary tree kept as above) is
   reported, as `Removal.keep` keeps a lane's project directory today, written to one record of
   its own, `_dev/farm/controller/leftover/.closed-lanes.json`, a name
   no other leftover record can take, since `Removal.settle` names each
   after a row id, which begins `t-`, or after a lane, whose branch
   `lane/<lane>` can have no name beginning with `.` (`git
   check-ref-format refs/heads/lane/.closed-lanes` exits 1), while
   `row_material.py retry`'s `glob("*.json")` still reads it and passes
   over it as below, written in
   one atomic write with `atomic_write_json`, as `Removal.settle` writes
   each leftover record, and not one of the other leftover records the
   run reads, in the
   leftover record's form (`kept`, each item with its `path`, its
   `reason` and its `lane`, and `command`), with no `row` and no item's
   `completed_lane`, so `row_material.py retry`, which acts only on a
   record's `row` and its items' `completed_lane`, passes over it; and it
   makes the run exit 1. A directory kept for a reason
   `close_claude_project` marks as one a retry will not clear is kept
   again on every later run, which exits 1 again, a later real run
   being made, like the first, only on the owner's word after its own
   listing; its
   `command` is the runnable `closed-lanes --dry-run` line for that run,
   joined as `Removal.command` joins its own (the running interpreter,
   `row_material.py`'s absolute path, the repository and the FILE path the
   run was given), so what it kept is taken up again through a new
   listing. Each
   real run rewrites that record with what it kept and removes it when it
   kept nothing. It writes and removes no other leftover record (owner,
   2026-11-27: a record of its own); `--dry-run` reports each other
   leftover record that names a lane it would handle, which makes it exit
   1 as above. A record
   under `_dev/farm/controller/leftover/` that cannot be read or is not
   JSON is reported with its error as one that may name a lane it would
   handle, so it too makes `--dry-run` exit 1. The real run, which runs on
   the owner's word after that listing, removes those lanes' paths as
   FILE names them and prints each such record, leaving it as it is,
   without making the run exit 1 and without writing it into
   `.closed-lanes.json` (owner, 2026-11-28: remove, and only show it).
   A failed write of `.closed-lanes.json` stops the run there as an error
   stop, exiting 1 with its error shown, after the removals it has made;
   what it kept is then in its printed report only, as the error says.
   It takes no lock: it runs after the farm-rebuild work has removed
   `controller.py` and its pass (farm-rebuild item 2; see Follow-ups);
   `closed-lanes` is the one writer of `.closed-lanes.json`, since
   `row_material.py` writes its other records under the row or lane it
   removes; and a path another removal still running then takes first,
   such as the `scratch.py sweep` `cleanup.py` runs after closing a
   lane's run, is reported as already gone, as above. A file or
   directory another removal takes from inside a directory `closed-lanes`
   is removing does not make that removal fail: `shutil.rmtree` has
   ignored `FileNotFoundError` for all but its top-level path since
   Python 3.13, and the `python3` that `row_material.py`'s
   `#!/usr/bin/env python3` line finds first on `PATH` here was
   `/opt/homebrew/bin/python3` 3.14.7 on 2026-11-28;
   `closed-lanes`, like `remove_path`, gives `rmtree` no error handler
   and checks no Python version, so under an older interpreter such a
   removal fails and is kept and reported as above. The module docstring's usage lines name the
   command, its `--dry-run` and its `--plan`.
   `follow_remote` re-closes none of this item's lanes before the
   listing: a closed lane it closes again is one its fast-forward brought
   the close record of, one whose `lane/<lane>` branch main holds, or one
   whose PR journal names a head main holds (`pending_landed_lanes`), and
   on 2026-11-28 no closed lane had a branch, and the heads the two
   remaining journals name, 181937-1's `49fb4c6f` and 185042-1's
   `01c0124c`, were not on main.
   Grounds: on 2026-11-27 `~/.claude/history.jsonl` held 1430 lines
   whose `project` was a lane worktree, which item 2 leaves, and
   `~/.claude.json` held no `projects` entry for one. On 2026-11-27 at 15:47, with
   `_dev/farm/controller/leftover/` empty, the main checkout still held
   127 lane-run indexes of closed lanes under `.git/herdr-ops/lane-runs/`:
   93 of lanes of `done` rows, 11 of lanes of `dropped` rows and 23 of
   lanes with no row. It held 133 round directories under
   `_dev/farm/rounds/` (about 419 MiB as `du -sk` counts it) of closed lanes: 100 of 75 lanes of
   `done` rows and 33 of 11 lanes of `dropped` rows. Among the dropped
   rows' lanes are 181937-1 and 185042-1, whose PR journals remain for PRs
   #45 and #49, closed without merging on 2026-11-09 with their remote
   branches gone. No leftover record names most of this material, because
   `row_material.py` handles only an ending it sees, so no retry reaches
   it; with that directory empty the controller's retry would remove
   nothing, and the `scratch.py sweep` only the scratch of the 12 runs
   item 1 names, keeping their records. 598 run directories the closed
   lanes' lane-run indexes listed were on disk, and the ledger of every
   one recorded a workspace (`wB1` 591, `wBM` 5, `wBH` 2) that `herdr
   workspace list` no longer listed; 530 of them lay inside their lane's
   own round directories, 68 inside the six hand-run ones (lanes
   120056-1, 034149-1, chatgpt-uncertain-2 and owned-derive-1), and none
   under the runs root, where the 149 the indexes named were already
   gone. Of the 371 closed lanes this item selected then, none had a
   worktree on disk, a local or remote `lane/` branch, or a row ended
   while it stayed open; the 77 `_dev/farm/controller/<lane>.lock` files
   among their paths were held by no process; and three had a Claude Code
   project directory left (182433-1, 181937-1 and 152936-1).

## Preconditions

- The owner's choices of 2026-11-27 and 2026-11-28 that Scope item 2 and
  the Follow-ups rest on: `closed-lanes` asks herdr nothing before it
  removes a closed lane's run directories, and so does not keep for its
  lanes the clause of d-ah-20261013-205244 that a run with a live worker
  is never touched (2026-11-27: 「外す」 to leaving the herdr check out);
  the remaining material of closed lanes that
  the existing removals do not take is removed by a command this work
  adds, the existing `scratch.py sweep` taking first the scratch of the
  12 runs item 1 lets it finish, their records kept (2026-11-28: let it
  remove them first), which the main session runs for
  real only on the owner's word after the owner has seen its listing,
  whose printed form ends with a line of totals of counts and bytes,
  first once,
  after this work and the farm-rebuild work have landed (the owner
  decides deleting data); it runs only for the `github` and `local`
  services (2026-11-28); its listing mode first removes an earlier plan
  FILE at its path (2026-11-28); the command removes paths only, and a
  lane that still has a worktree, branch or open PR is kept whole; it has
  a listing mode run before the removal, which exits 1 when it lists
  anything it would keep or another leftover record naming one of its
  lanes; a file a process holds open is kept as a held directory is; the removal acts only on the
  paths that listing named; a path it finds outside the listing is a
  leftover and makes it exit 1, while a listed path no longer there is
  only reported; round directories a failure record names and a Claude
  Code project directory named after an investigation's worktree are
  removed too, though a project directory holding a file newer than its
  lane's close is kept; the 30 PR journals the main session moved out of
  `.git/agent-harness-pr/` on 2026-11-27 are put back there by the main
  session before the first listing, after farm-rebuild has removed the
  re-close sweep, so that the command lists and removes each with its
  lane (2026-11-28: put them back before the listing); the six hand-named round directories are deleted by hand by
  the main session, before the listing; what it keeps goes into one leftover record of its
  own; and the per-landing re-close sweep is left to farm-rebuild; the
  real run removes a lane another leftover record names and only shows
  that record (2026-11-28); the Claude Code temporary tree is kept when a
  project directory of the lane is kept and for no file time of its own
  (2026-11-28).
- d-ah-20261111-122356, which adopted `docs/specs/work-placement.md`,
  whose removal of every run a lane-run index lists, records included,
  `Removal.lane_runtime` carries out and Scope item 2 follows, in place
  of the keep-in-every-case clause of d-ah-20261013-205244, and so of the
  kept reports and ledgers d-ah-20261015-144840 names among the records
  that keep what a lane's work was when its Claude Code project directory
  goes.
- The 30 PR journals the main session moved out of
  `.git/agent-harness-pr/` on 2026-11-27 lie in
  `~/harness/agent-harness/.git/agent-harness-pr-parked/`, each under its
  own name (owner, 2026-11-29: moved there, contents checked equal), from
  which the Follow-ups put them back.
- d-ah-20261015-144840, whose choice that a closed lane's Claude Code
  project directory named after its worktree is removed Scope item 2
  follows, with the worktree's temporary tree that
  `docs/specs/work-placement.md` item 2 has go with it.

## Non-goals

- `closed-lanes` does not remove a Claude Code project directory or
  temporary tree named after a directory below a lane's worktree or after
  a round or run directory; it matches no name by prefix.
- `closed-lanes` does not run for a Bitbucket repository or any service
  other than `github` and `local` (owner, 2026-11-28: GitHub and local
  only), and `row_material.py` `pr_material`, which ends its check at a
  branch gone from the remote on every hosted service, is not changed.
- `harness/farm/integrate.py` `follow_remote` still closes again, on every
  landing, each closed lane whose branch main holds or whose PR journal
  names a head main holds (`retry` and `pending_landed_lanes`); the farm-rebuild Spec
  (`docs/specs/farm-rebuild.md` on branch `investigate/farm-rebuild`, row
  t-ah-20261124-171211) removes that sweep (owner, 2026-11-27: leave it to
  farm-rebuild).
- This work does not keep the existing `row_material.py retry` and
  `scratch.py sweep` from removing, without item 2's listing, what they
  already retry once item 1 lets them finish (owner, 2026-11-28: let the
  sweep remove the 12 runs' scratch first); on 2026-11-28, with
  `_dev/farm/controller/leftover/` empty, that is the scratch of the 12
  runs alone, their records kept, as item 2's grounds say. The controller pass runs
  that retry (`controller.py` `pass_once` calls `retry_leftovers` after
  `follow_main`) until the farm-rebuild work removes it; the sweep, which
  `cleanup.py` runs after closing a lane's run, farm-rebuild does not
  change.
- `closed-lanes` neither rewrites nor removes another leftover record that
  names a lane it handles (owner, 2026-11-27: on
  152936-1's record, 「対応した」).
- Apart from the Claude Code project directory and temporary tree of a
  worktree a lane took over, which item 2 removes as the lane's, as
  `close_lane.py` `close_claude_project` removes both for the lane's
  worktree today, `closed-lanes` does not
  remove an investigation's material, which
  `row_material.py remove --row ROW` removes for an ended row whose
  `status.json` names it, and drops no Supervisor work record, which
  `remove` drops; it removes only the lane paths item 2 names.
- `closed-lanes` removes none of the Claude Code state outside a lane's
  project directory and temporary tree: no `history.jsonl` line and no
  `~/.claude.json` `projects` entry, which `close_lane.py` does not remove
  today either (owner, 2026-11-27: paths only).
- `closed-lanes` does not check that the farm-rebuild work has landed
  and does not refuse to run while `harness/farm/controller.py` or its
  pass is present; the main session runs it after that landing, on the
  owner's word (owner,
  2026-11-27: run it after farm-rebuild; see Follow-ups).
- This work sets no landing order against the farm-rebuild work; either
  may land first, and `closed-lanes` is run only after both have landed
  (see Follow-ups).
- `closed-lanes` does not ask `lsof` again just before each removal, so
  a process that opens a path after its one listing is not seen, as
  `Removal.held` does not see one today.
- `closed-lanes` neither answers nor withdraws a human-input item of its
  lanes; a pending `LANDED` item stays for its row's origin session.
- `closed-lanes` does not refuse a `--plan FILE` that lies inside a path
  it reads or removes; the Follow-ups place FILE outside them.
- Two `closed-lanes` runs at once are not kept apart; the main session
  runs it for real only on the owner's word, one run at a time (see
  Follow-ups).
- A plan FILE records no repository or time and is not refused as stale or
  foreign; an entry it names that the fresh selection does not produce is
  only reported, as item 2 says.
- `closed-lanes` removes no directory under `_dev/farm/rounds/` whose name
  is not one `Removal.round_dirs` gives for a lane (`<lane>` or
  `<lane>-c<N>`). The six such directories that rounds run by hand with
  `round.py --round-dir` left in October, and that no lane record names
  (`034149-1-s1`, `120056-1-s1`, `chatgpt-uncertain-2-r21`,
  `chatgpt-uncertain-2-r22`, `chatgpt-uncertain-2-r23` and
  `owned-derive-1-r3`), are deleted by hand in the main checkout by the
  main session, outside this work, before the listing the Follow-up
  runs, `034149-1-s1` included although a
  failure record's provenance names it (owner, 2026-11-27: the main
  session deletes them; delete them anyway).
- `closed-lanes` keeps no round or run directory for its age: age is not
  among the reasons item 2 keeps one, as it is not among those
  `lane_runtime` keeps one for when it removes them at a lane's close,
  where a process holding it is the only one.
- `closed-lanes` does not ask herdr whether a closed lane's run still has
  a working tab before it removes the run's directory, and this work
  removes no other dependence on herdr; leaving herdr is the work of row
  t-ah-20261124-165428 (owner, 2026-11-12: 「herdrへの依存も無くしたい」;
  2026-11-27: leave the herdr check out of `closed-lanes`).
- A herdr-ops run records no herdr session or server, and `scratch.py` does
  not tell a workspace another session holds from one that is gone; it asks
  the session it is attached to, as `cleanup.py` does.
- A run whose recorded workspace herdr still lists, one herdr restored
  after a restart or one whose id herdr gave again to another workspace
  included, is handled as today: `scratch.py` keeps the run while one of
  its tabs there is neither `idle` nor `done`, and closes a tab only when
  `cleanup.py` `owned_tab` confirms the run's pane.
- No other herdr answer than `workspace_not_found` counts as the workspace
  being gone; a herdr that answers a closed workspace with another code
  keeps the run as today, and `close_lane --after-merge` then exits 1
  naming that code, as it does today for `workspace_not_found`. This work
  pins no herdr version and checks no herdr code beyond that match: the
  installed herdr 0.9.0 answered `herdr tab list --workspace wZZZ` with
  `workspace_not_found` on 2026-11-28, while the socket API page of
  herdr's documentation (0.9.5) lists no such code.

## Follow-ups

- After this work and the farm-rebuild work (row t-ah-20261124-171211,
  `docs/specs/farm-rebuild.md` on branch `investigate/farm-rebuild`, whose
  item 2 removes `controller.py` and its pass, and whose item 9 removes
  that pass's retry of every listed leftover) have both landed, the main
  session deletes by hand the six hand-run round directories Non-goals
  names (owner, 2026-11-27: delete them first, so that the 68 run
  directories inside them no longer keep four lanes' indexes).
- After both works have landed, the main session reads what the landed
  farm-rebuild work changed in the functions Scope item 2 names and tells
  the owner of any change, since item 2 read them in farm-rebuild's
  unadopted draft.
- After both works have landed, the main session moves the 30 PR
  journals it moved out of `.git/agent-harness-pr/` on 2026-11-27 back
  there from `~/harness/agent-harness/.git/agent-harness-pr-parked/`,
  each under its own name, so that the listing names each with its
  lane's other paths and the real run removes it after them (owner,
  2026-11-28: put them back before the listing; farm-rebuild's item 9
  has by then removed the `pending_landed_lanes` sweep that would re-close
  them on every landing).
- Once the six round directories are gone, the 30 journals are back and
  the owner has heard what farm-rebuild changed, the main session runs
  `harness/farm/row_material.py closed-lanes --repo
  ~/harness/agent-harness --dry-run --plan FILE` in the main checkout,
  FILE being `closed-lanes-plan.json` in the repository's Git common
  directory (`~/harness/agent-harness/.git/closed-lanes-plan.json`), a
  path that lasts across restarts and sessions, so that the `command`
  `.closed-lanes.json` records can be run again, and that lies outside
  the main checkout's tree and every path the listing reads or removes,
  shows the owner its listing, and on the owner's word runs it once with
  the same `--plan FILE` and without `--dry-run`, then reports to the
  owner what it kept, removing nothing by hand.
- Once a real `closed-lanes` run has kept nothing, or the owner has
  decided, for each thing its last real run kept, whether it is removed
  by hand or stays, remove the `closed-lanes` subcommand from
  `harness/farm/row_material.py`, with its docstring lines, and
  `_dev/farm/controller/leftover/.closed-lanes.json` and the plan FILE
  `~/harness/agent-harness/.git/closed-lanes-plan.json` if they remain (owner,
  2026-11-27: remove it once the cleanup is done, since its fixed list of
  paths would drift from `lane_runtime`; done when the owner has decided
  what remains).

## Constraints

- The worker completes the work in the lane's worktree within the lane
  contract. The owner decides landing and irreversible operations.
- Decision units and relations are append-only. The ledger preserves earlier
  decisions as written when a later decision is linked to them.
- A worker's edits to the adopted Spec are limited to its Execution notes.
