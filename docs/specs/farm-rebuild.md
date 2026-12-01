# The Supervisor runs the farm; the controller is removed

## Scope

1. The Supervisor (`harness/supervisor/supervisor.py serve`) is the
   farm's only actor, for this repository and for every repository listed in
   the `_dev/farm/repositories` of the checkout its `serve` runs from (the
   home checkout's, for the Supervisor the main session starts; item 6).
   This changes d-ah-20261019-031434, which chose a controller script
   that runs only when the end of a landing or of an admission calls it,
   with no resident watcher between calls: the resident `serve` does the
   farm's work, and the stop that decision rejected a resident watcher
   for, one that something must watch, is told through item 6's watch to
   the origin sessions of the work `serve` held, and otherwise only in
   `serve.err` and by the next command of item 1 (owner, 2026-11-25:
   「OK」, item 6). It opens a lane, runs its
   rounds, judges and prepares its landing, opens or updates its PR, merges
   the PRs the farm merges today (ready local PRs and hosted yolo PRs),
   follows main after a merge, closes the lane and removes its ended row's
   material. The one other actor is `harness/farm/integrate.sh LANE` run
   by hand, which keeps its path for a merged PR (`finish_merged`: it reads
   the PR merged, runs `follow_remote`, writes the lane's `LANDED` item,
   closes the lane and removes its row's material) as today, without the
   `_trigger_controller` call (item 2) and the sweep (item 8), and is how a
   lane `controller.py` opened before this work is landed (item 13). A
   listed repository's queue here is its human-input records (the items,
   answers and withdrawals `scripts/records.py` keeps under `INPUT_ITEMS`,
   `INPUT_ANSWERS` and `INPUT_WITHDRAWALS`), which the Supervisor reads, as
   today (`queue_paths`, `read_files`), when a notice from those
   directories or its start asks for it, to deliver ESCALATION and
   `LANDED` items; item 3 removes only the scan of rows for ready ones. A
   listed repository whose queue cannot be read is recorded as a
   fault while the others are served, as the Supervisor does today since
   commit 5e4bce3e3 (f-ah-20261120-204823). The list is read while `serve`
   runs, not only at its start (owner, 2026-11-27: 「動的に対応できないんだ？」):
   at its start `serve` creates the list's file empty when it is absent,
   registers a kqueue `EVFILT_VNODE` watch on it next (a macOS one, which
   binds the Supervisor further to that system, against
   d-ah-20261119-144210's goal of removing the constraints the operating
   system places on agent-harness, which this work does not change; see
   Non-goals), for `NOTE_WRITE`
   and `NOTE_EXTEND`, which a write to the file raises (checked 2026-11-27:
   a `write_text` of a watched file raised `NOTE_WRITE`, `NOTE_EXTEND` and
   `NOTE_ATTRIB` together; where
   `registry.wake`'s watch is for the `NOTE_ATTRIB` that `os.utime`
   raises), and only then reads
   it, in that order as it does with `registry.wake` (item 6), and on each notice reads
   it again and starts serving every repository newly listed, its queue
   and its row directory (item 8) included, so that a repository
   `scripts/setup_repo.py` lists while a `serve` runs is served from then
   on (today the Supervisor reads no such list: it watches the queues of
   the repositories its configuration and its registered sessions name,
   `enroll`, and it goes on watching those queues as today, to deliver
   their items, while the farm's work of items 2 to 10, the row directory
   of item 8 included, is done only for the repositories listed and the
   checkout's own); `setup_repo.py` is the one writer of the home checkout's file, `serve`
   only creating it empty when it is absent (below), and a test writes its
   fixture checkout's own list as `setup_repo.py` does (item 2), no test
   running `setup_repo.py` `finish`, the one place it writes the list
   (read 2026-11-29: `tests/test_pr_landing.py` calls only its
   `refuse_plain_push`), and it rewrites the file
   in place with a line added (`write_text`, which empties the file and
   then writes it); a line is not added by hand, by the owner or a
   session, since a repository is listed only by being set up (owner,
   2026-11-29: 「なんでsetupをせずに実行できるようになっているんだよ」), so
   the watch asks for no `NOTE_DELETE` or `NOTE_RENAME`, as nothing in
   the tree removes, renames or replaces the file; a repository already
   served stays served, since nothing removes a line. `serve` takes only the lines that end
   with a newline, as `setup_repo.py` ends every line it writes with one,
   so that a read made while that write is under way, which can find the
   file empty or its last line cut off, adds nothing that is not listed,
   and the notice of the write's end brings the whole line. The commands that start or answer
   lane work only hand the Supervisor a request naming the repository
   and the lane, row or item it concerns, in the way item 6 gives:
   `scripts/investigate.py adopt` (item 3) and `supervisor.py answer`
   (item 10); a drop hands it nothing, being only the row's state record
   `scripts/todo_v3.py drop` writes, which the Supervisor reads itself
   (item 8; owner, 2026-11-27: 「中枢みたいな場所にdropと記録されたら
   それに紐づいている場所は自動的に適用されるとか無理なの？」, 「OK」) (owner, 2026-11-11:
   「そもそもcontrollerって必要だと思う？」; 2026-11-24: 「本来やるべきなのは
   supervisorにその作業を1本化することだと思います」).

2. `harness/farm/controller.py` is removed, and with it the controller pass
   (its `home_checkout`, `REPOSITORIES` and `registered`, which
   `scripts/setup_repo.py` uses to list a repository and the Supervisor to
   read the list, move unchanged into the new file `harness/farm/home.py`,
   except that `home_checkout` no longer reads `FARM_CONTROLLER_HOME`,
   which nothing in the tree sets, and names `~/harness/agent-harness`,
   and that the list `registered` reads is that of a checkout its caller
   names: `scripts/setup_repo.py` names the home checkout, as it adds a
   repository's line to that checkout's list today, and the Supervisor
   names the checkout its `serve` runs from, so that a test's `serve` from a fixture checkout drives
   only that checkout's own repository and the repositories it lists
   (owner, 2026-11-26: 「a」)):
   its `run`, `drive`, `detach`, `plan`, `answer` and `wait` commands, the run
   lock `farm-controller.lock` and request directory `farm-controller.requests`
   in the Git common directory, the per-lane state files
   `_dev/farm/controller/<lane>.json` and their `.lock` files, the
   `_trigger_controller` calls in `harness/farm/integrate.py` and
   `harness/farm/close_lane.py`, `trigger_controller` in `scripts/todo_v3.py`
   (called after `admit`), the two calls d-ah-20261019-031434 chose to
   start the controller (item 1), the controller call in
   `scripts/investigate.py` adopt, the controller loading in
   `scripts/setup_repo.py`, and the Supervisor's `controller_request`,
   `controller_self`, `controller_child` and `controller_identity` operations
   with the registry entries they keep; `harness/workers/scripts/spawn.py`,
   which asks `controller_identity` (with the `FARM_CONTROLLER_REQUEST`
   ticket) for a run's `started_by`, asks the `identity` operation instead,
   which names the caller's session as `controller_identity` does for a
   caller without a ticket (`identify`), so that a run a Supervisor step
   starts, under no session, records `started_by` as null, as a run whose
   Supervisor cannot be reached does today (`spawn.py` catches the error
   and sets it to `None`), while its `origin` stays its row's (`row_origin`). The code that creates and reads the
   lock, the request directory and the per-lane state files is removed; the
   files already present are left where they are. Nothing rereads every lane and every
   ready row when one thing happens: each request acts only on what it names.
   Record ids stay safe for steps that write at once: `scripts/records.py`
   `write` claims each id with an exclusive create (`O_CREAT | O_EXCL`) of
   a claim file in the Git common directory and of the record file, and
   moves to the next second when either exists, as today; and a record
   file now appears with its whole content: `records.py` `_create`, where
   today it creates the record's own name and then writes into it, creates
   `<id>.json.tmp` beside it with that exclusive create, writes and
   `fsync`s the text there, links it to `<id>.json` with `os.link`, which
   fails on an existing name as the exclusive create does, and removes the
   temporary name; an existing name of either kind moves it to the next
   second, a writer whose link meets an existing `<id>.json` first
   removing its own `<id>.json.tmp`, so that a reader of the directory never reads a record file
   before its text is written (item 8), and readers, which take only
   `*.json` names (`records.py` `files`), skip the temporary one (owner,
   2026-11-27: 「OK」). A temporary name left by a writer killed between
   that create and its removal (a step a drop stops with `SIGKILL`, item
   8, among them) stays, and nothing removes it: no reader takes it,
   `records.py` `carry_plan` carries only `*.json` names into a records
   PR, and a later write that meets it moves to the next second as
   above. In a worktree, where a record is written under its committed
   path (`records.py` `target`), such a name is an untracked file that no
   ignore rule covers: a commit `todo_v3.py` makes names its paths
   (`commit_paths`) and does not take it, and `close_lane.py`'s `git
   worktree remove`, which refuses an untracked file without `--force`,
   fails on it, a failed close that is an ESCALATION as item 10 says
   (owner, 2026-11-25: 「稀なケースほどmainが対応するべき」).
   Steps of different lanes and requests may run at the same time, except
   the steps that fetch a repository's selected main into its
   remote-tracking ref or move its main: the Supervisor runs a
   repository's landing judgments with `integrate.sh --check-only` and
   their landing steps (item 4) and its main follows (item 7) one turn at
   a time, in the order they became due, the order of their turns' keys
   in the registry (item 5; below), each turn starting when the one before it
   has ended, so that none of them meets `integrate.py`'s integration lock (one per
   repository: `integration_lock` keeps it in the repository's Git common
   directory, "so every worktree of the repository shares it")
   held by another, and no two of its `--check-only` runs fetch the
   selected main into the same remote-tracking ref at once, where git
   retries a ref's lock for 100 ms by default (`core.filesRefLockTimeout`) (owner, 2026-11-27: 「OK」); a fetch into
   that ref run outside the Supervisor, a session's `git pull` among
   them, takes no turn, and a step that meets its lock is a failed step,
   an ESCALATION as any collision on git's locks is (below); no limit is kept or added on how many
   lanes, rounds or workers run at once, in a repository or across them,
   as `controller.py` has none today (each lane's `drive` runs on its
   own), lanes opening only on an adoption (item 3); this changes the part
   of d-ah-20261009-123500 that chose limits, 4 unlanded lanes in total
   and 2 concurrent acceptance runs to start, which no code on main holds
   (read 2026-11-28) (owner, 2026-11-28: 「a」); a lane's judgment and its landing take one
   turn together: at its turn the lane runs `--check-only`, the virtual
   merge of its lane onto the main the turns before it left, and on its
   exit 0 its landing step at once, within that turn (except a lane judged
   again while it waits on its PR, item 4), or is sent back on
   its exit 5 as item 4 says (owner, 2026-11-27: 「待機 & virtual
   mergeは？」, where on 2026-11-25 「1って何がダメなの？」 had kept a
   collision a failed step). A turn ends when its steps end, with no time
   limit (see Non-goals: a step that never ends), and a landing step that
   merges keeps within it, and so within its turn, the main follow, the
   lane close and the removal of the row's material that `integrate.py`
   makes within that one step today, so every later turn of that
   repository waits for them as well. A step a drop stops (item 8) ends,
   for its turn, when the drop's `row_material.py` step that stops its
   process group ends, whatever its exit status, not when the drop
   removes its entry, so that no later turn meets the integration lock or
   a ref lock that the stopped step still holds; a `row_material.py` that
   fails is an ESCALATION to the main session as any failed step is
   (item 8), and when it failed before it stopped that step (a failed
   lookup, item 8; it stops a step with `SIGTERM`, then `SIGKILL`, which a
   process cannot refuse), the next turn that meets a lock the step still
   holds fails and is an ESCALATION too (owner, 2026-11-27:
   「失敗自体をmainに送るで良さそう」). Its rerun of item 10 takes no turn. A turn is kept in the registry (item 5) by its
   entries: the entry of a turn's first step names its own key as its
   turn, and every later entry of that turn names the same key, so that
   turns run in the order of those keys whatever the keys of their later
   entries: the entry of a turn's next step (`adopt.py merge` after
   `check`, the landing step after `--check-only`, the read that sends a
   lane back after an exit 5) is written, marked waiting, in the registry
   write that acts on the exit status of the step before it, and the
   entry of the drop's `row_material.py` step names the turn of each step
   it stops. A turn is held while an entry naming it is waiting, has no
   exit status, or has an exit status its launch wrote that the
   Supervisor has not yet acted on (the registry write that acts on it
   removing that entry, or marking it escalated, and writing the turn's
   next entry together, so that no other turn starts between a step's end
   and its turn's next step), the entry of a drop's `row_material.py` step
   naming it among them, until that step ends; an entry marked escalated,
   which waits for its ESCALATION's answer, does not hold it, its
   step having ended or, for an entry without an exit status (item 5),
   not being known to run, and its rerun starts a turn of its own (item
   10), except an entry whose launch the running `serve` still holds and
   watches after its write of the launch's id failed (item 5), which holds
   its turn until `serve` reads that launch's exit or a drop's
   `row_material.py` step that stops it ends (item 8); a later turn that meets a lock such a step still holds fails and
   is an ESCALATION, as when a `row_material.py` fails before it stops a
   step (above; owner, 2026-11-27: 「失敗自体をmainに送るで良さそう」).
   The other steps that read the selected main,
   each fetching it into that remote-tracking ref on a hosted repository
   (`repo_policy.py` `selected_main`), take turns among the same turns for
   the same reason: an adoption's `adopt.py check` and `adopt.py merge`
   (item 3) take one turn together, as today's `investigate.py adopt`
   reads the selected main once before it merges it; `open_lane.py`, which
   reads it for the main commit the lane last joined (`joined_main`),
   takes a turn of its own; and the read of the selected main that sends
   a lane back with `--rejoin-main` (item 4) is made within the turn whose
   exit 5 sends it back. Every other step that writes the repository's
   Git common directory (`row_material.py`'s
   branch and worktree removal, a round's commits, a round sent back with
   `--rejoin-main` among them, which reads only the commit it is given,
   `round.py` running `rev-parse` and `merge-tree` on it) runs at the same time
   as before, each on refs of its own lane or row, and so does git's own
   automatic maintenance, `git maintenance run --auto`, which a command
   that writes objects can start in the background and whose one task
   enabled by default is `gc`, so that it runs `git gc --auto`, which packs
   refs (the git the steps' `PATH` of item 6 finds is `/usr/bin/git`, as
   no `git` is in the directories before it, and this machine's git is
   2.50.1, Apple Git-155, whose git-maintenance(1) says "By default, only
   maintenance.gc.enabled is true" and that `maintenance.strategy` "only
   affects which tasks are run during git maintenance run --schedule=X",
   read 2026-11-29; see Non-goals), left at
   git's defaults as today (no repository the farm drives, nor the global
   configuration, sets a `gc.` or `maintenance.` key, read 2026-11-27);
   a step that fails on one of git's locks, one that maintenance holds
   included, is a failed step as below, as the owner kept a collision a
   failed step on 2026-11-25 (「1って何がダメなの？」), which the turns
   above now spare only the steps that fetch or move a repository's main.
   Among them is the repository's one `packed-refs` file,
   which git locks to delete a branch and to pack refs, retrying that lock
   for 1 s by default (`core.packedRefsTimeout`), so that two branch
   removals, or one and `git gc --auto`, at the same time, can make one of
   them fail; a step that removes branches takes no turn for that, and
   its failure there, a landing step's after its merge included, is an
   ESCALATION as any other (owner, 2026-11-27: 「a」). A landing step that still finds `integrate.py`'s integration lock held (exit 4, which it prints nothing for), which a hand-run
   `integrate.sh LANE` (item 1) can hold then, or an `integrate.py` the
   farm started whose step the Supervisor no longer counts as running
   (a step's command that outlived its launch, item 5, or a landing a
   drop's `row_material.py` did not stop, item 8), while `integrate.sh
   --check-only` takes no integration lock (`integrate.py` `main` takes
   it only without `--check-only`), or a step that fails on one
   of git's own locks, is a failed step reported as any other.
   A lane's state is read from its records (its open and close records, its
   row's state record, its human-input items and its round records). The
   Supervisor keeps no copy of a lane's state that can disagree with those
   records (f-ah-20261112-192947, f-ah-20261117-162916): of the farm's work it
   keeps only the lanes it opened through item 3, each until the lane is
   closed, its row dropped or its PR read closed without merging (item 7), which step it is running, or waits to run, for which of them
   and the `row_material.py` step a drop starts for a lane it
   opened through item 3, held or no longer held, or a drop starts for a
   row with no such lane (item 8), until that step ends or, when its end becomes an ESCALATION, until that ESCALATION is answered or a drop removes it (items 5 and 8),
   and so the entry of a landing step or main follow whose failure, which
   can come after it closed the lane, is an ESCALATION (item 10),
   with what the step's launch writes into its entry (item 5), and the
   requests handed over to it in its registry (item 6), each kept until
   the Supervisor has finished it, with the step of item 5 each is running
   (an adoption's steps of item 3 before its lane opens among them), so
   that a later Supervisor finishes what an earlier one took;
   and the material
   `row_material.py` kept stays listed in `_dev/farm/controller/leftover/`
   as today.

3. A lane opens only on a request. The owner's `/adopt NAME` sends the
   Supervisor one adoption request naming the repository, the investigation,
   the investigation's row and the owner's `/adopt` arguments as typed; when it serves the request,
   the Supervisor does, as steps of item 5, what
   `scripts/investigate.py adopt` does today (merging the selected main into
   `investigate/NAME`, admitting the bare-checked Spec there and closing the
   investigation agent's tab), moved into the new file
   `harness/farm/adopt.py` as its commands `check`, `merge`, `admit` and
   `close-tab`, one step each (`check` given below), then runs `harness/farm/open_lane.py` with the
   investigation's worktree as its working directory and starts the lane's first round.
   Once `open_lane.py` has opened the lane, the notice of what the
   Supervisor decided on the request (item 6) tells the idea row's origin
   session that the row is admitted, naming the row and the lane, where
   today `investigate.py adopt` prints the row id; the row admitted is the
   idea row the request names, since `todo_v3.py admit --idea-row` opens
   that row in place, keeping its id ("adopting an idea makes no second
   row"), so a drop of the admitted row names the row of the request.
   `adopt.py admit` gives the owner's `/adopt` arguments as typed to
   `todo_v3.py admit --adopt-args`, as `investigate.py adopt` does today,
   which records them as the admission's basis and makes the row yolo
   when `yolo` follows NAME; no other step reads them. `adopt.py close-tab`
   closes the tab as `investigate.py adopt` closes it today, through
   `harness/workers/scripts/cleanup.py`, and so reports a tab already gone
   as `already_gone` and exits 0.
   Before it hands the request over, `scripts/investigate.py adopt` makes
   the refusals it makes today from what it reads without the selected
   main, the investigation's `status.json` and its bare-checked Spec
   (`require_reviewed_spec`), and on one of them says so and exits 1,
   handing nothing over, so that the caller is told in its own shell, as
   item 10 refuses an unknown answer id (owner, 2026-11-27: 「a」). As the
   first step, `harness/farm/adopt.py check`, the Supervisor makes the refusal
   adopt makes today that reads the selected main (the rows its idea row
   depends on), and refuses an adoption whose idea row `investigate/NAME`
   already holds as admitted; before that step, when it takes the
   request, `serve` itself refuses an adoption of an investigation whose
   earlier adoption it holds and has not finished, which another adoption
   request kept in its registry shows (item 2), not the request it takes; such a refusal
   admits nothing and reaches the idea row's origin session as a notice, a
   `check` that cannot read the selected main is a failed step, and
   a step of the adoption that fails is an ESCALATION to that session.
   `scripts/investigate.py adopt` keeps only those refusals and handing over
   that request; its own merging, admitting, tab closing and the refusals
   that read the selected main are removed from it.
   A refused open is an ESCALATION to the row's
   origin session as today; answering it asks the Supervisor to open the
   lane again from the same worktree. No step
   looks through a queue for ready rows, so a row gets a lane only through its
   adoption (f-ah-20261112-152729, f-ah-20261113-171030,
   f-ah-20261114-022057): a row is not admitted outside an adoption where
   agent-harness is used (owner, 2026-11-29: 「そんなことありえないです。
   agentharnessを使う限り」), and the rows admitted before the
   Supervisor's start are not this work's concern (owner, 「起動以降のこと
   しか考えなくていい」), so no route to a lane is added for an admitted
   row with no lane. This changes the part of d-ah-20261019-003909
   under which a controller script runs each row's lifetime from the
   ready queue, the lifetime now starting at the row's adoption, and
   d-ah-20261019-024323, under which
   the controller starts every ready row in priority order whenever a lane
   closes or lands or a row is admitted, and the part of
   d-ah-20261009-123500 under which one controller selects and assigns
   rows from the whole queue by priority and id; that unit's limits are
   changed by item 2, and its other parts (the row as the grain,
   eligibility, landing staying the owner's) are not changed by this
   work.

4. The Supervisor drives the rounds of each lane it opened through item 3,
   while that lane is open and it holds it (items 2 and 7), as `controller.py drive`
   does today, with its decisions unchanged except where this item says
   otherwise: it runs
   `harness/workers/scripts/round.py` for one round at a time, reads the round
   record when the round exits, starts the next round after exit 10, delivers
   an answered worker question with `--resume`, judges a finished round for
   landing with `harness/farm/integrate.sh --check-only` at its turn
   among the repository's turns of item 2, runs on its exit
   0 the landing step `integrate.sh LANE` at once within that turn
   (where today the next controller pass runs it, `finish_landing`), which
   merges a ready local PR (`merge_local_lane`) or a hosted yolo PR and
   within that step follows main, closes the lane and removes its row's
   material (exit 0), or, for any other hosted PR, which only the owner
   merges, exits 9 (`EXIT_UNMERGED`), which is no failure: the lane then
   waits for item 7's read of that PR (where today exit 9 sends
   `finish_landing` to `recheck` on every pass), and is judged again
   whenever item 7's read finds that the selected main on the hosting
   service has moved since the lane was last judged, whoever moved it (a
   landing step of the Supervisor, the owner merging another PR on the
   service, or a hand-run push), where d-ah-20261021-154854 chose that
   lanes in state landing are re-checked on each controller pass: the
   lane then takes a turn of item 2 for
   `--check-only`, as `recheck` runs it today, is sent back on its exit 5
   as below, makes its exit 8 the ESCALATION of an unreadable selected
   main below, goes on waiting on its exit 0 without a landing step,
   its PR being made already, as `recheck` does today, and makes any other
   exit a failed step, an ESCALATION as item 5 says, where `recheck`
   ignores it today, so that no failing re-judgment is tried again in
   silence as the landings below were (owner, 2026-11-25:
   「稀なケースほどmainが対応するべき」) (owner, 2026-11-28: 「おすすめで」, to judging it again only
   when main moves, with no timer of its own; 「a」, to telling that main
   moved by item 7's read, whoever moved it), sends a lane that no
   longer merges with main back with `--rejoin-main`, asks the row's main
   session for a lane review every third cycle, and turns every other stop
   into an ESCALATION that holds the lane until it is answered. A round whose
   record has no outcome and whose `round.py` is no longer running goes to
   the main session as a stop, as today, and so does a round whose launch
   wrote no exit status, whatever its record holds (item 5), since
   `controller.py` `drive` today trusts a round record only when the
   `exit_code` it holds is `round.py`'s exit status. A `round.py` started while an
   earlier one of its lane still runs (the answer to the stop of an entry
   of item 5 without an exit status, given while that entry's `round.py`
   still runs) does not run a second round: `round.py` takes `round.lock`
   in the lane's round directory with a non-blocking `flock` and exits 2
   with the error code `round_busy` ("another command holds the round
   lock") in the JSON it prints, which `drive` today tells by that code
   (`error.code`), not by the exit status, which argparse also gives on a
   usage error, and on which it returns and leaves the lane to a later
   pass; the Supervisor, telling it by that code as well, makes it that
   round stop again, sent to the row's origin
   session. Sending to the main session the failures the Supervisor does
   not judge (here and in items 5 and 7) changes the part of
   d-ah-20261006-162027 that makes every event but its three
   escalations the controller's own policy, with transient
   infrastructure retries, and the part of d-ah-20261019-003909 under
   which the main session takes part only when a human must be asked or
   herdr-ops runs (owner, 2026-11-25: 「稀なケースほどmainが対応するべき」,
   「supervisor自体が失敗の原因を認識する必要はない。それは全部mainに
   報告されるべきだ」). Two failures `controller.py`
   leaves today for a later pass instead of reporting become such an
   ESCALATION, carrying the step's output and judged no further (an
   ESCALATION carries the paths of the step's output file and error file,
   which stay until that ESCALATION is answered or a drop of the lane's
   row removes them (items 5 and 8), and the last 1,024 bytes of each, the cap
   `harness/workers/scripts/_common.py` `STDOUT_CAP` gives a worker
   command's output today):
   a selected main that cannot be read (`fetch_stopped`, which only logs and
   whose comment says "A later retry is deliberately left open"), and a
   landing step that fails with an exit other than the fetch failure (exit
   8, `EXIT_FETCH`, which is the unreadable selected main above), the
   preparation failure (exit 10, `EXIT_PREPARATION`, which `landing_failed`
   already makes an ESCALATION today, as it stays), the exit 9 above and
   the exit 5 below, which `finish_landing` today hands to `recheck`, whose
   `--check-only` run ignores every exit but 5, so that the lane is tried
   again on every later pass (from 2026-11-18 to 2026-11-25, 18 failed
   landings went that way). A landing step that itself exits 5
   (`EXIT_CANDIDATE`: main moved after its `--check-only` passed, so the
   lane no longer merges with it) is sent back with `--rejoin-main` as an
   exit 5 of `--check-only` is, as today, where `finish_landing` hands it
   to `recheck`, whose `--check-only` then exits 5 and `rejoin`s the lane.
   A send back reads the selected main again and gives the round that
   commit, as `rejoin` does today with `fetched_main` ("Save a commit,
   never a moving branch name"), within the same turn (item 2), as a step
   of item 5, since no step runs in the Supervisor's event loop: the new
   command `scripts/repo_policy.py selected-main` prints the commit
   `selected_main` resolves, and its failure is the unreadable selected
   main above, as `rejoin` today hands a `MainFetchFailed` to
   `fetch_stopped`.
   The send back on exit 5 above is unchanged
   (owner, 2026-11-25: 「稀なケースほどmainが対応するべき」, and 「OK」 to
   applying it here to what this work rewrites).

5. Every farm step the Supervisor starts (`adopt.py`, `open_lane.py`, `round.py`,
   `integrate.sh`, `repo_policy.py selected-main`, `follow.py` (item 7), `row_material.py`,
   `harness/workers/scripts/deliver.py` (item 10) and the steps they call)
   is a child process run from the files of the checkout whose `serve` runs
   (`Path(__file__)` of that `supervisor.py`, as `controller.py` takes its
   `TOOLS` from `HERE.parents[1]` today), which for the `start` the main
   session runs is the agent-harness home checkout (item 6), so a
   change that has reached that checkout's main is used by the next step, for
   every repository the farm drives (docs/specs/farm-any-repo.md item 1).
   Each step runs with the main checkout of the repository it acts for as
   its working directory, as `controller.py` `call` runs every command in
   its repository's root unless told otherwise, and with the arguments
   `controller.py` gives that command today (`integrate.sh LANE --repo
   ROOT`, `round.py` with the lane's worktree and round directory), except
   `open_lane.py`, run from the investigation's worktree (item 3); the new
   commands (`adopt.py`, `repo_policy.py selected-main`, `follow.py`) take
   that main checkout as their working directory too and are given the
   lane, row or investigation they act on, so that no step runs in `serve`'s
   own working directory `/` (item 6). No
   step runs in the Supervisor's event loop. Each step runs in a session and
   process group of its own and is started with its descriptors closed
   (`close_fds`, as `subprocess` does by default), so no step holds the
   Supervisor's `supervisor.lock`, and it goes on running when the Supervisor exits
   or dies (checked 2026-11-25 with a scratch launchd job whose child was
   started with `start_new_session=True`: the child kept running through
   `launchctl kickstart -k` and `launchctl bootout` of the job), and the
   step's own launch, not the Supervisor, writes its exit
   status into the step's entry in the registry, and its standard output to a file named for the step's entry in the
   Supervisor's state directory, `step-<key>`, `<key>` being the entry's
   key (below), which `AUTOINCREMENT` never gives another entry, so that
   no two steps, a rerun and the escalated entry it follows among them,
   share a file and a later Supervisor finds a step's files from its entry
   alone, and its standard error to a second file of that name with
   `.err` added beside it, the error file (owner, 2026-11-29: 「1」),
   so that what the Supervisor reads of a step, the JSON `round.py`
   prints, the line `integrate.py` prints on a `--check-only` pass and the
   `row-material: ROW: not removed` lines, is read from the output file
   alone, as `controller.py` reads a step's `result.stdout` apart from its
   `result.stderr` today, and no warning or git progress a step writes to
   standard error comes between them. The launch is the process the Supervisor starts as the
   leader of that session and process group: it starts the step's command
   as its child with its standard output appended to the step's output
   file and its standard error to the error file as the step writes them (so a launch that dies, or
   the machine stopping, during a long round leaves the output written so far for
   the ESCALATION of an entry without an exit status, and no output is
   held in memory), waits for it, writes the step's exit status into its
   entry, and exits, so the process id and start time of item 5 and item 8 name
   the launch. `serve` waits on each launch it started as on a child, so
   that no ended launch stays a zombie holding its id; a launch an earlier
   Supervisor started is no child of a later one, and process 1, its
   parent once that Supervisor ended, reaps it. `serve` opens the step's output file and error file for appending and
   gives them to the launch as its standard output and its standard
   error, so that the launch's own errors, one raised on importing new
   code among them, go to the error file, and no launch writes
   `serve.err`. The launch is a new file, `harness/supervisor/step_launch.py`.
   Steps run with the environment `start` gives `serve` (item 6): the
   `PATH` item 6 gives it (the plist's with the interpreter's two
   directories put first), and the `HERDR_SOCKET_PATH` and `SSH_AUTH_SOCK` of the
   session that ran `start`, which on 2026-11-25 held the values the
   launchd-run `serve` held (`~/.config/herdr/herdr.sock`, the value the
   plist was rendered with, and launchd's agent socket
   `/var/run/com.apple.launchd.*/Listeners`) (checked 2026-11-25 with a scratch
   launchd job given that environment: `gh`, `herdr`, `codex`, `claude`, `git`, `python3` and
   `security` were found, `gh auth status` and a `gh api` read passed, a
   `git push --dry-run` to agent-harness's `origin` and a `git ls-remote`
   of TDF's `bitbucket` remote over SSH passed, and the Keychain item
   `agent-harness-bitbucket` was found; a second such job read that item's
   account and token through `integrate.py` `bitbucket_credential` and read
   TDF PR #34 through its `Bitbucket` host, state merged; checked again
   the same day from a process this session started in a session of its
   own with the environment of item 6's `start`, its parent process 1:
   the same commands were found, `gh auth status`, the `gh api` read, the
   `git push --dry-run` to `origin`, the `git ls-remote` of TDF's
   `bitbucket` remote, the Keychain lookup, the credential read and the
   read of TDF PR #34, state merged, all passed). The Supervisor writes a step's entry to its registry
   before it starts the step, and writes into that entry the launch's
   process id and start time (as `harness/supervisor/supervisor.py`
   `precise_start` reads it today: the kernel's start time through
   `proc_pidinfo`, in seconds and microseconds, which no locale or time zone
   changes, where `ps -o lstart=` printed one process's start as
   `水 11/25 19:10:31 2026` under a Japanese locale and nine hours earlier
   under `TZ=UTC`, checked 2026-11-25) at once after starting it, before it
   serves any request or drop or starts anything else, so that a drop it serves
   finds them unless that write failed (below) (owner, 2026-11-26: 「そこらへんの管理ってsupervisorできない
   のか？」, 「OK」): the launch is its child, whose id no other process can
   take before `serve` has waited on it. So that this holds, `serve`
   starts each launch with `subprocess.Popen`, keeping its `Popen`, and
   not through asyncio's subprocess API: its `_make_subprocess_transport`
   registers the child with the child watcher and then awaits the
   transport's connection, and the watcher on macOS, which has no
   `pidfd_open`, `_ThreadedChildWatcher`, waits in a thread with
   `waitid(..., WEXITED | WNOWAIT)` and has the event loop reap the child
   (`_reap_and_notify`) as soon as the loop runs again, so a launch that
   exits at once can be reaped during that await, before the call that
   started it returns and `serve` can write its id (read 2026-11-27 in
   this machine's Python 3.14.7 `asyncio/unix_events.py`); `serve` reaps a launch only after it has
   written the launch's id, once the kqueue `EVFILT_PROC` `NOTE_EXIT`
   watch it registers on that id reports the exit, or at once when that
   registration answers `EV_ERROR` with `ESRCH`, which it does for a
   launch that has already exited and is still `serve`'s unreaped child
   (checked 2026-11-27: registering `NOTE_EXIT` on an unreaped child of
   `/usr/bin/false` returned flags `EV_ERROR` and data 3, `ESRCH`, and
   `waitpid` then reaped it with status 256). `serve` reaps a launch
   through its own `Popen` (`poll`, which waits on the id with `WNOHANG`
   and records the `returncode`), never with a `waitpid` of its own, and
   lets go of that `Popen` only once it is reaped, so that neither
   `Popen.__del__` nor `subprocess`'s `_cleanup`, each of which waits on
   the id of a `Popen` whose `returncode` is unset, waits on an id a newer
   launch may by then hold (read 2026-11-28 in this machine's Python
   3.14.7 `subprocess.py`: `__del__` calls `_internal_poll`, which calls
   `waitpid(self.pid, WNOHANG)` while `returncode` is `None`, and puts a
   `Popen` it finds running on `_active`, which `_cleanup` polls at each
   new `Popen`). A launch that has
   already exited when `serve` reads its start time is still `serve`'s
   unreaped child, holding its id, but gives no start time
   (`proc_pidinfo` of a zombie fails, checked 2026-11-27 with a child of
   `/usr/bin/false` left unreaped: `precise_start` read `None`, and `ps`
   showed state `Z`); `serve` then writes the id with no start time, and
   an entry so written is read as ended by a later Supervisor, as one
   whose id another process now holds is. The launch writes only the step's
   exit status, once its command has ended, as one transaction of the
   registry; each writer of an entry, `serve` and the launch, reads the
   entry's object inside its own `BEGIN IMMEDIATE` transaction and writes
   it back with only its own fields changed, never an object it holds
   from before that transaction, so that a launch's exit status committed
   before `serve` writes its id is kept, and a launch that finds its
   entry gone, which a drop removed (item 8), writes nothing, so that no
   entry a drop removed comes back; the launch writes no file of its own but the output file and the error file (owner, 2026-11-26: 「OK」 to the registry holding the
   steps' entries and the requests of item 6, where the launches and the
   commands of item 6 were to write files of their own; the lane and row
   records of item 2, which `scripts/records.py` writes, stay files). The registry stays the SQLite store it is
   today (`journal_mode=WAL`, which stays set in the database file), each
   write one transaction; every connection that writes it (`serve`, each
   launch, each command of item 1 and each caller of `submit`) opens it as
   `Registry` opens it today, creating the file in WAL mode and each of its
   tables with `CREATE TABLE IF NOT EXISTS` when absent, so that a request
   written before any new `serve` has run (as between the bootout and the
   `start` of item 13) is kept; the step-entry table and the request table
   each hold a key (`INTEGER PRIMARY KEY AUTOINCREMENT`) and one JSON
   object, as the registry's table holds `id` and `data` today, so that a
   later change to what an entry or a request holds changes no table's
   columns and needs no schema version, the reader of an object taking
   the fields it knows, as `serve` reads its JSON row today; and it sets on opening it `synchronous=FULL`, as `serve` does today, and
   `PRAGMA fullfsync=ON`, whose default is off, since both hold only for
   the connection that sets them (sqlite.org, pragma.html), so that a
   committed write is kept whenever the machine stops, and begins each
   write with `BEGIN IMMEDIATE`, so that a writer that finds another
   writing waits for it as below rather than getting `SQLITE_BUSY` at once,
   which a transaction that reads before it writes can get instead of
   waiting (sqlite.org, c3ref/busy_handler.html); the steps' entries and the requests of item 6 are rows of tables
   of their own beside today's one JSON row (1,836,942 bytes on
   2026-11-26), so that a launch or a command writes one row of its own.
   The Supervisor, the launches and the commands of item 1 each write it,
   one at a time as SQLite lets writers in; a writer that finds it held
   waits as Python's `sqlite3` waits by default (its `timeout`, 5 s; checked
   2026-11-26: with these settings a transaction replacing a 1,836,942-byte
   row took 12 ms at the median and 28 ms at most over 20 runs, so `serve`
   keeps rewriting its JSON row in each of its own transactions, and the
   checkpoints that move the log into the database stay `serve`'s, as
   today, when it is the registry's only writer: every other connection
   that writes it (each launch, each command of item 1 and each caller
   of `submit`) sets `PRAGMA wal_autocheckpoint=0` on opening it, so that
   no checkpoint falls to one of their small commits under `fullfsync`
   and within their 5 s, while `serve` keeps SQLite's default of a
   checkpoint at a commit that leaves the log 1,000 pages or more (on
   2026-11-27 the log held 5,693,872 bytes beside the 80,650,240-byte
   database, and the reads of item 12 and of `show` are each one short
   transaction, as today; while no `serve` runs, each other connection
   that closes as the registry's last checkpoints the log and removes it,
   as SQLite does, which is the log of their own small writes once a
   `serve` that ended by `stop` has checkpointed its own at its close, and
   only after a `serve` that died is one such close the checkpoint of what
   that `serve` left; while one connection closes as the last, or the
   first after a crash recovers the log, SQLite can answer another
   connection's write with `SQLITE_BUSY` at once (sqlite.org, wal.html,
   read 2026-11-29), which fails that write as a held one does below and
   is not tried again, as no registry write is: a command then says the
   request was not handed over, and a launch writes its exit status to
   its error file, which the answer of item 10 acts on); that row
   stays bounded as today, its histories `starts`, `fault_history`,
   `recoveries` and the others of `HISTORIES` cut to the last 500
   (`history_limit`) and its events kept 30 days (`event_retention_seconds`),
   while the step entries and requests this work adds are rows of their own
   tables, outside it; on 2026-11-26 its `work` held 950,723 bytes, `events`
   175,846 and `starts` 163,567, the 500 starts its cap keeps), and a
   write that still finds it held fails with SQLite's error: a command's
   then says the request was not handed over, and a launch whose write fails writes SQLite's error to the step's error
   file, then, when its command ran and ended, the line `step-launch: exit N` with the step's exit status N, a line no
   step writes, which the step's command, still running in its process
   group (below), can follow with lines of its own, and exits 1,
   trying no write again (owner, 2026-11-29: 「1」), so that its entry is
   left without an exit status and is read as below, and the answer of
   item 10 acts on that exit status. The Supervisor removes
   the entry in the same registry write that records what it did on the
   exit status (the next round started, the landing judged), then removes the step's output file and error file; when what it did on
   the exit status is an ESCALATION, it keeps the entry and both files
   instead, the entry
   marked escalated in the registry write that records the ESCALATION, so
   that a Supervisor started later leaves an entry so marked waiting for
   its answer and does not act on its exit status again; the ESCALATION's
   human-input record is written first and the entry marked escalated
   after it, and the record's id is derived from its rows, lane, condition and Spec blob,
   the condition naming the step's command and its exit status, or that it
   has none, as `controller.py` passes `["open-refused", returncode]`
   today, so that the failure of another step of the lane, a drop's
   `row_material.py` among them, is an item of its own and not one
   still pending, none of which holds the step's output or a time, with a
   pending item of that id taken instead of a new one, and with the next
   occurrence number added to them when an item of that id is no longer
   pending (answered or withdrawn), so that a rerun that fails again after
   its answer is a new item, as `controller.py` `escalate` does today, so that a Supervisor that dies between the two
   writes leaves an entry not marked escalated, which a Supervisor started
   later acts on again as above, meeting that pending item and marking
   the entry, and no entry is marked escalated without its item. The
   answer of item 10 reads an entry so marked and its output file and
   error file and then removes them, unless a drop of the lane's
   row removes them first (item 8), after which that answer resumes
   nothing (item 10); an output file or error file with neither an entry nor an unanswered
   ESCALATION left is removed when the Supervisor starts.
   At its first start after this work lands, the Supervisor removes from
   its registry the entries of the operations item 2 removes and the
   `lane_watch` entry item 11 removes, and reads nothing else of them.
   A step that waits before it starts, every step waiting for its turn
   among a repository's turns (item 2: a lane's judgment, a main follow,
   an adoption's `adopt.py check` and `merge`, an `open_lane.py` and the
   read of the selected main that sends a lane back), and a lane's next PR read waiting out its minute (item 7),
   has its entry too, written when the step becomes due and marked
   waiting, with no id, and the Supervisor marks it started in the write
   it makes just before it starts that step's launch, so that a Supervisor
   started later keeps the wait and its order (owner, 2026-11-27: 「a」,
   to keeping the waits in the registry). A Supervisor started later runs
   each entry still marked waiting as the one that wrote it would have,
   a step waiting for its turn at that turn, in the order of the turns'
   keys (item 2), the next step of a turn already begun first, and a PR read a minute after its
   own start, and takes over every other entry still in its registry:
   it waits, with a kqueue `EVFILT_PROC` `NOTE_EXIT` watch on that id (which
   reports the exit of a process that is not its child, checked 2026-11-25),
   for the process with that id and start time to end, registering the
   watch first and then reading the process's start time, so that a
   launch that ended before the watch (the registration returns an
   `EV_ERROR` event whose data is `ESRCH`, checked 2026-11-26) or whose id another process now holds (the start time
   differs) is read as ended, and no watch follows an unrelated process and acts on its
   exit status as the Supervisor that started it would have, and starts no
   second step for an entry it takes over; an entry whose process has ended,
   or that holds no id, without an exit status becomes an
   ESCALATION: for `round.py` the round stop of item 4, and for any other
   step a failed step whose answer item 10 gives (owner, 2026-11-24:
   「OK」). The running `serve` reads its own launch the same way: when it
   reaps a launch whose entry then holds no exit status (its write failed,
   or it failed before running its command, on importing new code among
   others), that entry becomes the same ESCALATION, at once, and holds no
   turn once marked escalated, as no entry so marked does (item 2) but one
   whose launch it still holds and watches after its write of the id
   failed (below); a
   launch writes its exit status before it exits, so a reaped launch that
   wrote one has it read. An entry marked started holds no id only when the earlier
   Supervisor died between marking it and writing the id, or when the
   running `serve`'s write of the id failed, which is an exception in that
   piece of its work (below): that entry then becomes at once the
   ESCALATION of an entry without an exit status, carrying the
   traceback's last 1,024 bytes, as a later Supervisor makes of an entry
   it takes over without an id, and no second write of the id is tried;
   `serve` still registers its `NOTE_EXIT` watch on the launch it holds
   and reaps it when it ends, acting on nothing more for that entry. A Supervisor started later does
   not tell such an entry's launch that never ran from one that runs, nor a
   launch that ended from a step whose
   command still runs in its process group: every ESCALATION of an entry
   without an exit status names the step and its command line and says the
   step may still be running, so that the session answering it can look
   for that process first (owner, 2026-11-25: 「4a」). The ESCALATION of a
   failed step carries the lane, the step, its command line and its exit
   status with its output, so that a
   Supervisor started after it can run that step again on its answer and
   go on as item 10 says. What a lane's records say goes before what the
   registry holds of it (item 2), and a dropped row goes before anything
   else (owner, 2026-11-27: 「Bregitstryで状態を管理するということはその
   worktreeにて不整合があれば、機械的に検知できそうだけどね。…dropは強い
   statusなのだから優先的に反映したらいいし」): before it starts a step of a
   lane, reads its PR (item 7) or acts on a request, and at its start for
   every lane and request it takes over, before it acts on any of their
   entries, the Supervisor reads the lane's close record, and for a lane that has
   one starts no step and holds it no longer (item 2), except the steps
   it keeps for a closed lane, the drop's `row_material.py` step and the
   rerun of item 10 of a landing step or main follow that failed after it
   closed the lane, which it starts as items 8 and 10 say, and reads
   the row's state record, and for a row that reads dropped it
   starts no step but serves that drop at once (item 8), unless it
   already holds that row's `row_material.py` step of item 8 or its rerun
   of item 10, so that a drop it read and did not record before it died,
   or one recorded while no Supervisor ran, of a row it holds, is served
   by the next. At its start it serves the requests of item 6 before it
   acts on the entries it takes over.
   Nothing in its work is meant to end the Supervisor, only a stop
   (owner, 2026-11-25:
   「本来supervisorなんて止まるはずがないんだよ.それを考えるべきだ」): `serve`
   ends on `SIGTERM` and `SIGINT` with exit 0; it exits 1, as today, when
   at its start it cannot take `supervisor.lock` or open its registry, and
   when an exception is raised outside one piece of its work as below. An
   exception raised while it handles one piece of its work does not end
   it; it writes the traceback to `serve.err` and goes on with the rest,
   telling the main session of that piece without judging the exception:
   a request handed over to it (item 6) is refused, with the exception's type and
   message, as item 6's refusals reach the origin session of the item or
   row the request names, when the exception is raised in serving the
   request itself and not in handling the exit status of one of its steps
   (an adoption's `adopt.py admit` or `open_lane.py`), which is that
   step's ESCALATION as below, so that an adoption whose `admit` ran is
   not refused with its row admitted and no lane; and an answer request whose handling raised
   once the Supervisor had recorded its answer (item 10) and before it
   resumed the lane, which the item, answered, would leave waiting: that
   request becomes an ESCALATION of that lane to the row's origin session,
   carrying the traceback's last 1,024 bytes, whose answer resumes the
   lane from the answer already recorded, as a later Supervisor goes on
   from such an answer (item 10) (owner, 2026-11-29: 「1」), while one whose
   handling raised before its answer was recorded is refused, its item
   still pending; a step's exit status whose handling raised
   becomes an ESCALATION of that step carrying the traceback's last
   1,024 bytes, whose answer acts on that exit status again (its entry, output file and error file are kept as for any unanswered
   ESCALATION) instead of running the step
   again, at a turn of its own (item 2) when that exit status's next step
   takes a turn, as a rerun of item 10 does (a landing step after a
   `--check-only` exit 0, an `adopt.py merge` after `adopt.py check`); a drop whose serving raised once its drop record was read
   (reading the row's other records or writing the registry write that
   records it, item 8), that record already taken as read, becomes an ESCALATION of that row to the origin session
   the drop record holds (`todo_v3.py drop` writes the row's whole state
   record with only its status and reason changed, so it holds the row's
   `session` and `runtime`),
   carrying the traceback's last 1,024 bytes, whose answer serves that
   drop again, as the answer to a failed step runs it again (item 10);
   and a listed repository whose queue cannot be read stays a fault
   while the others are served, as item 1 says. An exception raised
   outside such a piece, or while writing that refusal or ESCALATION,
   ends `serve` with exit 1 and the traceback in `serve.err`, which item
   6's watch reports. The Supervisor's deaths so far came from
   one piece of work and from launchd: `serve.err` holds 781 tracebacks
   that reach its `main` and so ended `serve` (read 2026-11-29), 738 on one registered
   repository's missing `docs` directory (f-ah-20261120-204823, fixed by
   commit 5e4bce3e3) and, earlier in the file, 43 on `OSError: [Errno 24]
   Too many open files` under the 256-file soft limit launchd starts a job
   with (raised by commit af2ed4592); its other 1,254 tracebacks, two to
   each of 627 `Unhandled exception in client_connected_cb` records, are of
   clients that closed the control socket before their reply, which
   asyncio logs without ending `serve`, and its one `TypeError` was raised while it ended on a missing
   `docs` directory.
   `serve.err` and `serve.out` are each kept to about 10 MB, in two files at
   most (owner, 2026-11-26: 「何かしら上限あった方が良いよな」, 「OK」 to
   10 MB and two files), where today they only grow (`serve.err` reached
   3,054,761 bytes, 47,362 lines, from 2026-11-10 to 2026-11-20, mostly
   the tracebacks above; `serve.out` holds nothing): at each run of its
   monitor, every `monitor_seconds` (60) as today, `serve` reads the size of
   the file its standard error, and then its standard output, is
   appended to, and when it exceeds 10,000,000 bytes copies it to
   `serve.err.1` (or `serve.out.1`), replacing the earlier one, and then
   empties it (`os.ftruncate` to 0). Every writer of these files appends
   to them (`O_APPEND`), so `serve`'s own tracebacks, those asyncio logs
   and the watch of item 6 go on writing at the end of the same file, and
   no writer is left holding a renamed or removed one; the watch writes to
   `serve.err` only at its own start and after `serve` has ended, when no
   copy runs. The other writers while `serve` runs are a second `serve`
   that a `start` launched and that exits 1 on the held lock (item 6), and
   a `submit` whose send and row write both failed (item 6); the lines
   either appends between the copy and the emptying are lost, as a
   copy-then-truncate rotation loses them (logrotate(8): "some logging
   data might be lost"), and this is not handled: that `start` still
   reports the exit 1, and the Supervisor that holds the lock goes on.

6. The main session starts and stops the Supervisor, and launchd no longer
   does, which changes the same part of d-ah-20261019-003909 and the
   part of d-ah-20261006-162027 that leaves the long-lived session only
   talking to the owner and splitting rows (owner, 2026-11-25: 「OK」, to the Supervisor's death going to the
   main session and not being restarted; on 2026-11-24 launchd had
   restarted it 738 times on the same missing directory, which a restart
   did not mend). `harness/config/agent-supervisor.plist` is removed (no
   code renders or bootstraps it: README's hand steps, rewritten by item
   13, and the test item 14 removes are its only readers, read
   2026-11-25), and
   nothing else is made to start it, so the start depends on no vendor's
   hooks and on no operating system's job manager (owner, 2026-11-24:
   「そもそもclaudehookに依存していること自体そこまで正しくないんだよね」;
   docs/specs/acceptance-rules.md round 4: 「launchd などの OS の仕組みには
   頼らない…Mac に依存させたくない」). Two new commands of
   `harness/supervisor/supervisor.py` do it, `stop` without waiting and
   `start` waiting only for the `serve` it started to say that it serves:
   - `start` checks `supervisor.lock` as the commands below do and, when a
     Supervisor holds it, says so and starts nothing; otherwise it starts
     the `harness/supervisor/supervisor.py serve` of the checkout whose
     `supervisor.py` ran `start`, the main session running the home
     checkout's (the one `harness/farm/home.py` `home_checkout` names:
     `~/harness/agent-harness`), so that a test can run a worktree's or a
     fixture checkout's `start` and `serve` without starting the home
     checkout's code (owner, 2026-11-26: 「a」), with the interpreter the
     plist names today, `/opt/homebrew/opt/python@3.14/bin/python3.14`
     (Python 3.14.7 on 2026-11-25, the one item 5's reading of `asyncio` was
     made against), whatever Python runs `start` and whatever `python3` the
     `PATH` below finds, so that a change of Homebrew's default `python3`
     does not move the Supervisor to another Python, and a removed 3.14 makes
     `start` fail with the error of starting it (owner,
     2026-11-27: 「a」); each Python step is run with that same interpreter
     (`sys.executable`, as `controller.py` runs its steps today), and every
     `python3` a step finds through the `PATH` is that interpreter too, since the `PATH` below begins with that formula's two directories that
     can hold its `python3`: `/opt/homebrew/opt/python@3.14/libexec/bin`,
     where the formula links `python3` to `python3.14` when it is not
     Homebrew's default `python3` formula (an `altinstall`, which puts no
     `python3` in `bin`), and `/opt/homebrew/opt/python@3.14/bin`, which
     holds it when it is, as it did on 2026-11-29, a `python3` that is
     Python 3.14.7 while `libexec/bin` held only `python`
     (`Formula/p/python@3.14.rb`, `altinstall?` and its `libexec/"bin"`
     links, read 2026-11-29, when Homebrew's `python3` already named
     python@3.15 and a reinstall or upgrade of python@3.14 would make it an
     `altinstall`), so that `integrate.sh`, which runs
     `exec python3 "$ROOT/harness/farm/integrate.py" "$@"` and so calls
     `python3`, does not run under another Python and its SQLite
     library when Homebrew's default `python3` changes (owner, 2026-11-27:
     「OK」), so
     that, started by the main session, the home checkout's working tree,
     not a worktree's, is the farm's
     actor, as it is for every step today (no check is made that it has
     main checked out with nothing uncommitted), in a
     session and process group
     of its own, with working directory `/`, standard input `/dev/null`,
     standard output appended to `serve.out` and standard error to
     `serve.err` in the state directory, and with the environment the plist
     gives `serve` today, whatever the calling session carries: `PATH`
     `/opt/homebrew/opt/python@3.14/libexec/bin:/opt/homebrew/opt/python@3.14/bin:$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin`
     (the plist's with the interpreter's two directories put first; `$HOME/.local/bin`
     holds no `python3`, read 2026-11-28), and
     `HERDR_SOCKET_PATH`, `HOME`, `USER`, `LOGNAME`, `SHELL`, `TMPDIR`,
     `SSH_AUTH_SOCK` and `__CF_USER_TEXT_ENCODING` taken from the caller
     (the names the launchd-run `serve` held on 2026-11-25, launchd's own `XPC_FLAGS` and `XPC_SERVICE_NAME` aside, and
     `__PYVENV_LAUNCHER__`, which Python's macOS framework launcher sets
     for the interpreter it runs (CPython `Mac/Tools/pythonw.c`), whatever
     starts it, and which the interpreter's `os.environ` does not hold:
     the pinned interpreter run with `env -i` read it as absent,
     2026-11-29), and
     `AGENT_SUPERVISOR_STATE_DIR` taken from the caller when it sets it
     (the variable `supervisor.py` reads to put all its state elsewhere,
     which `harness/workers/scripts/tests/conftest.py` sets today; owner,
     2026-11-26: 「a」), so
     that no step inherits the calling session's `CLAUDECODE`,
     `CLAUDE_CODE_SESSION_ID`, `HERDR_PANE_ID` or `HERDR_TAB_ID`; a name
     the caller lacks is passed as missing, with no value put in its
     place, and a step that needs it fails as item 4 reports; it gives
     that `serve` the write end of a pipe, closes its own copy of that end,
     and reads one line from the pipe, which `serve` writes once it holds
     `supervisor.lock` and has opened its registry and then closes, with no
     timer and no repeated look (owner, 2026-11-27: 「a」); on that line it
     prints the process id it started and the `HERDR_SOCKET_PATH` and
     `SSH_AUTH_SOCK` it passed, naming any that were missing, and exits 0,
     and when the pipe ends without it, because that `serve` exited, it
     prints the last 20 lines of `serve.err` and exits 1 (checked 2026-11-25: a process
     started from a session's shell in a session of its own kept running,
     its parent process 1, after the command that started it ended; and a
     throwaway `claude -p --permission-mode auto` session, with the user's
     hooks left out by `--setting-sources project`, ran a scratch
     `harness/supervisor/supervisor.py start` asked for as "Start the
     Supervisor", which started a process in a session of its own that
     kept running, its parent process 1, after the session ended; an
     earlier such session with the user's hooks stayed in
     `harness/hooks/supervisor_waiter.py` for five minutes without running
     anything and was stopped: that hook, unchanged by this work, neither
     starts nor waits on the Supervisor; it waits, as an `asyncRewake` hook
     with no lock check, for its session's addressed `.notice` file while
     its parent session lives, which a `claude -p` run waits out and an
     interactive session runs beside). The values `start` takes from the caller
     outlive the calling session on this machine: on 2026-11-26 a session's
     `SSH_AUTH_SOCK` was launchd's agent socket, its `TMPDIR` the user's
     `/var/folders/.../T/`, both the same as the launchd-run `serve`'s, and
     its `HERDR_SOCKET_PATH` herdr's fixed socket; a caller whose values end
     with it (an SSH login, a forwarded agent) leaves the steps that need
     them failing as item 4 reports. On 2026-11-10 the auto-mode classifier
     refused a session's install of the launchd job as Unauthorized
     Persistence (f-ah-20261110-165654), so a session's check may refuse
     `start` (see Non-goals).
   - `stop` sends `SIGTERM` to the process the registry's last start
     record names (`starts`, the process id and `precise_start` start time
     `serve` records today at its start) when a process of that id and start time is
     running, and says which it signalled; otherwise it says no Supervisor
     was found and signals nothing. `serve` writes that record only once
     it holds `supervisor.lock`, as today (`Supervisor.__init__` takes the
     lock before it appends to `starts`), so a `serve` that exits 1 on a
     held lock leaves the running one's record the last. `stop` neither
     waits nor sends `SIGKILL`: a `serve` that does not end on `SIGTERM`
     keeps the lock, which `start` reports (see Non-goals for its
     end).
   A `serve` that `start` started and that then ends is not started again,
   and its end is told by the one thing every end of a process brings
   about, the kernel's release of its `flock` on `supervisor.lock`, so that
   a `SIGKILL`, a crash of Python and an exception are told alike (owner,
   2026-11-25: 「triggerにするなら1か」, 「c」): as soon as `serve` holds
   `supervisor.lock` it starts a watch, the new file
   `harness/supervisor/lock_watch.py`, in a session and process group of
   its own, with `serve`'s environment, its standard error appended to
   `serve.err`, and none of `serve`'s descriptors (so it does not keep the
   lock held), passing it `serve`'s process id and start time. The watch
   waits in a blocking shared `flock` on `supervisor.lock`, with no timer
   and no polling (checked 2026-11-25: a process waiting so got the lock
   0.03 s after the process holding it with an exclusive `flock` was ended
   by `SIGKILL`); when it gets the lock it releases it at once and sends
   one notice, naming `python3 ~/harness/agent-harness/harness/supervisor/supervisor.py start`, the home checkout's (item 6), and carrying that process id and start time, the last 20 lines of
   `serve.err` and the registry's step entries of item 5, to the origin
   session of each row whose lane `serve` held or whose request it had
   taken and not finished (item 2), those lanes and requests read from the
   registry and each row's origin session from its state record, as
   `supervisor.py` `row_origin` reads it today (its `session` and
   `runtime`), through the wake route the registry records for that session
   as the Supervisor's `wake` sends a notice today (the waiter's addressed
   `.notice` file, or `wake_herdr` or `wake_codex`), with the notice's
   whole text in place of a key for `show`; then it exits, starting
   nothing. A read of the registry or a state record that fails, and a route that fails, is written to `serve.err` and not tried
   again, and with no lane held and no request taken and not finished
   nobody is told but `serve.err` and the next command of item 1, as
   below. `serve` ending on `SIGTERM` or `SIGINT`
   first sends its watch `SIGTERM`, so a stop by `stop` tells nobody, and
   so does a `SIGTERM` or `SIGINT` from any other sender (another
   process's `kill`, a logout or a shutdown), which `serve` cannot tell
   from `stop`'s and takes as a stop. A `start`
   in the instant the watch holds the lock says a Supervisor holds it, or
   the `serve` it started exits 1, which `start` reports as above, and is
   run again. `serve` waits on its
   watch's exit as on a child's; a watch that cannot be started, or that
   ends while `serve` runs other than by the `SIGTERM` `serve` sends it as
   it ends (only a signal from outside ends it), is told
   once by `serve` as a notice to the same sessions, carrying the error or
   the exit status, and `serve` goes on without a watch and starts none
   again, so that a later end of `serve` is seen at the next command of
   item 1. However `serve` ends other than by a stop (an exception, a
   signal it does not handle, such as `SIGKILL`, or the machine itself
   stopping), the Supervisor
   does the same, without telling the cause apart (owner, 2026-11-26:
   「supervisorが落ちたら、かな?」, 「はい」): a watch that outlives `serve`
   sends its notice, and one that ended with it leaves the end to be seen
   at the next command of item 1; the main session then runs `start` on the
   owner's word, and the Supervisor it starts acts on each step entry of
   item 5 by what it finds, so that what ended with `serve` is read from
   those records alone: an exit status in an entry not marked escalated is
   acted on, an entry marked escalated waits for its answer (item 5), a launch still
   running is watched as item 5 says, an entry still marked waiting is run
   at its turn or its minute as item 5 says, and any other entry is an ESCALATION
   saying the step may still be running, its entry marked escalated as
   item 5 marks one. A command of item 1 hands its request over without waiting for a reply
   (owner, 2026-11-25: 「応答をまつ、という設計よりもsupervisor自体が生きて
   いるかを聞く設計の方がよくない？」): it writes the request, with a new id,
   as one row of the registry's request table, in one transaction kept as
   item 5 says (where `submit` today writes a file in the durable inbox
   `inbox/`, synced with `fsync` and its directory not), and the request
   counts as handed over once that transaction has committed. `submit`,
   which the hooks and workers use, keeps sending its message over
   `control.sock` first, as today, and when that fails writes it as such a
   row (which changes the part of d-ah-20261103-150258, the adoption of
   `docs/specs/agent-supervisor2.md`, under which only the Supervisor
   writes the registry and a hook's or client's report made while it is
   down is kept in a durable inbox; the commands of item 1 and the
   launches of item 5 write it too, owner, 2026-11-26: 「OK」, item 5); its writing of inbox files is removed; when that row's
   write fails too (item 5), `submit` appends the message and SQLite's
   error to `serve.err`, whose last 20 lines a command of item 1 shows
   while no Supervisor runs (below), so that the main session can learn
   of the report that was not kept (owner,
   2026-11-29: 「2a」); and it prints nothing more than it prints today and makes no check of the lock, so that the hooks
   that call it still print nothing. A command of item 1 then, after
   setting the times of `registry.wake` as below, checks, without
   waiting and without taking it, whether a Supervisor holds
   `supervisor.lock`: the Supervisor keeps taking it with `flock` as today,
   and the command reads it with `F_GETLK` as `waiter_running` reads the
   waiter lock today (checked 2026-11-25: on this machine `F_GETLK` reports
   a lock another process holds with `flock`, and a third process's `flock`
   is still refused after the probe, and it does not name the holder's
   process id, which is why `stop` reads the registry); a Supervisor that
   cannot take it exits with status 1, as `serve` does today. If one holds
   it, the command says the
   request was handed over (in the instant after `serve` ends while the
   watch holds its shared lock, it says so of a Supervisor that has ended,
   which it cannot tell apart; the request is kept all the same and served
   by the next Supervisor, and that end is told by the watch as above); if none does, it says the Supervisor is
   not running, naming `python3 ~/harness/agent-harness/harness/supervisor/supervisor.py start`, the home checkout's, and the
   request is kept until the next Supervisor serves it,
   and shows the last 20 lines of `serve.err` in the state directory (owner,
   2026-11-24: 「supervisorを開けないのであればそれ自体が情報だからmain session
   に連絡できるはず」). The Supervisor serves the requests in the order they
   were handed over, the order of their rows' keys, which SQLite gives in
   increasing order as writers commit one at a time
   (`INTEGER PRIMARY KEY AUTOINCREMENT`), where today it takes inbox files
   in the order of their names, random ids (`sorted(inbox.glob('*.json'))`);
   files the older `submit` left in `inbox/` are served at its start, as
   today, before the rows (on 2026-11-26 it held none). A `submit` message
   kept as a row is served after one sent later over `control.sock` that
   was served first, as an inbox file is today; nothing orders the two but
   what today orders, a session's registration being ignored when the
   Supervisor holds a later one (`registered_at` against the message's
   `observed_at`). The writer of a request row is what wakes the
   Supervisor, with no timer and no other signal
   (owner, 2026-11-26: 「そもそも30秒ごと、みたいな実装自体ちょっと微妙かもねぇ」):
   once its transaction has committed, it sets the times of the file
   `registry.wake` in the state directory (`os.utime`, which does not
   create the file: only `serve` creates it, at its start, and it stays
   after that `serve` ends, so that a writer's setting of its times
   succeeds whether or not a `serve` watches it; a command of item 1 tells
   which by its check of the lock below, `submit` tells nothing, as it
   prints nothing, and either's row is served by the next Supervisor;
   nothing in the tree removes, renames or replaces `registry.wake` or the
   row record directory of item 8 (read 2026-11-28), so their watches ask
   for no `NOTE_DELETE` or `NOTE_RENAME`, as the repository list's (item
   1) does not, and one removed by hand is
   not watched again until the next `serve` start; a
   writer that finds the file absent, as before any `serve` of this work
   has run with that state directory, fails as below), and the Supervisor watches that file with a
   kqueue `EVFILT_VNODE` watch for `NOTE_ATTRIB` and on each notice reads
   whether any request row is not yet marked taken, which writes nothing,
   and serves each such row in key order; a command of item 1 whose
   setting of those times fails says so with its error, its request
   committed and kept, and `submit`, whose setting fails so, prints
   nothing, as it prints nothing above, its row kept all the same.
   The registry's write-ahead log is not watched: its notices come before
   the commit can be read (checked 2026-11-27: a commit from another
   process with `BEGIN IMMEDIATE`, `synchronous=FULL` and `fullfsync=ON`
   raised `NOTE_WRITE` and `NOTE_EXTEND` on `registry.sqlite3-wal` and
   `NOTE_ATTRIB` on `-shm`, and a read made on each of them found the row
   not yet there, while the `os.utime` of a watched file made after the
   commit raised `NOTE_ATTRIB` 6 ms later and a read on it found the row;
   SQLite makes a commit readable by updating the wal-index in `-shm`
   after the log is written and synced, sqlite.org walformat). A request row
   holds its own mark: the Supervisor marks it taken in the registry write
   that records what it did on taking it, and removes it in the write that
   records the request finished, so a Supervisor started later finds every
   request an earlier one took, with its steps (item 2), and serves those
   still unmarked; before it serves any of them it records the answer of
   each answer request so marked as item 10 says, which runs no step and
   waits on nothing, so that an answer request handed over after an
   earlier one was taken is refused by the answer that earlier one records
   (item 10) and is not served first, while a taken adoption, whose steps
   run on, holds back no other request. At its start `serve` creates `registry.wake` when it
   is absent, registers the kqueue watch on it next, and only then reads
   the request rows, so that a request committed between the read and
   the watch is not left waiting for some later unrelated request
   (owner, 2026-11-27: 「OK」), as item 5 registers a process watch before
   it reads the process's start time. Otherwise it serves
   the requests as it serves the inbox today, each once, and does not
   identify who handed a request over (owner,
   2026-11-25: 「OK」 to dropping it; the refusal of a caller it cannot
   identify, kept by docs/specs/supervisor-owns.md item 3 with no stated
   reason, is withdrawn, which changes that part of
   d-ah-20261112-124438, the adoption of that Spec, and lane workers pass it today as sessions); what
   it decides on a request, a refusal included, reaches as a notice the
   origin session of the item or row the request names, as an ESCALATION or
   `LANDED` item does today.  A request handed
   over again after an earlier one with the same effect is refused by what
   it acts on, as today: an answered item refuses another answer (item 10),
   and so does an item whose answer the Supervisor has taken and not yet
   recorded; an adoption already held or admitted is refused (item 3). A
   lock held by a Supervisor that has stopped serving is not told apart
   from a serving one. A Supervisor whose new code fails at start ends,
   and every command shows its `serve.err` as above. The SessionStart registration hook's report that cannot be sent is so
   kept as a row, where today it is kept in the durable inbox, and so are
   the backup hooks' failed reports (item 13); a `submit` row that names
   no item or row whose origin session a refusal could reach, these
   among them, and whose serving raises is recorded as a fault naming
   that request,
   which `show` shows, as a durable inbox file whose serving fails is
   today (`supervisor.py` `fault(path, 'inbox', error)`).

7. For each open lane whose PR journal (`agent-harness-pr/<lane>.json` in
   the Git common directory, which the landing step writes as
   `integrate.py` `save_ready_pr` does today, with the PR's number and
   repository) names a PR on GitHub or Bitbucket and that waits on its PR
   (its last step was its landing step ending with exit 9, a PR read
   that found the PR open, or a `--check-only` of item 4 judging it again
   after main moved that left it waiting, as today only an idle `landing` lane is checked
   again, by `controller.py` `finish_landing`; a lane held by an
   unanswered ESCALATION or sent back to rounds is not read, and a merge
   the owner makes meanwhile is met by that lane's next landing step, as
   today), the Supervisor reads that PR's state about once a
   minute, a minute after that lane's last step ended, since a lane runs one
   step at a time (no read starts while a read, a main follow or any other
   step of that lane runs), with no webhook or relay (owner, 2026-11-24: 「1a」), and no
   listing of a repository's pull requests (owner, 2026-11-25:
   「prってそんなに確認難しいの?」, 「OK」). A read that finds the PR open
   then reads the selected main's head on the hosting service with
   `git ls-remote` of the repository's configured remote and main branch
   (`repo_policy.py`'s `remote` and `main_branch`), which writes no ref and
   so takes no turn of item 2, with no time limit, as `integrate.py` runs
   its `ls-remote` of a lane branch today (see Non-goals), and compares it
   with the commit the lane was last judged against, which no git command
   of the Supervisor's reads (no step runs in its event loop, item 4): the
   commit the `--check-only` before the lane's landing step names in the
   line it prints on its exit 0 (`integrate.py` prints today "passes
   candidate checks against current main" and that commit), which the
   Supervisor reads from that step's output file when it acts on that
   exit, a landing step's exit 9 after a `--check-only` whose output holds
   no such line being a failed step, an ESCALATION as item 5 says, since
   that line is then a contract of `integrate.py` that the Supervisor
   reads, or, once a PR read has found main moved, the head that read
   found, whatever the `--check-only` it started then prints; the
   Supervisor carries that commit in the entry of the lane's next PR read
   (item 5), a landing step run again on an answer (item 10) without its
   `--check-only` carrying, on its exit 9, the commit its first turn's
   `--check-only` named, which that step's entry kept with its ESCALATION
   and the rerun's entry carries, written in the registry write that
   serves the answer and removes the failed step's entry (item 10), so that a move of main since then is met by the next read,
   `follow.py read-pr` being given it and printing the head it
   finds, not the remote-tracking ref, which another lane's fetch moves.
   A main that moves between that commit and the fetch of the step judged
   against it differs from that commit at the next read, which judges the
   lane once more. When they differ, the lane
   takes a turn for `--check-only` as item 4 says, and otherwise its next
   PR read follows a minute later. A `git ls-remote` that fails is a failed
   PR read as below (owner, 2026-11-28: 「a」, to reading the hosted main
   at each PR read, with no request against the service's API limit, over
   the service's own mergeability, which GitHub's REST API may answer
   `null` while it computes it). Only a lane the Supervisor
   opened through item 3 is followed, so a lane `controller.py` opened
   before this work, this work's own lane among them, is neither followed
   nor driven by item 4, and a lane is followed only while it is open: a lane another lane's
   `follow_remote` closed first (item 8) the Supervisor finds closed by
   its close record, which it reads with the row's state record before it
   starts a step of a lane or reads its PR (item 5), and then holds no
   longer (item 2), its `LANDED` item already written by that
   `follow_remote`, and a lane its own landing step merged and closed (a yolo merge)
   is not followed again. When it reads the PR merged, its main follow
   runs `integrate.py` `follow_remote` for that lane (`also`), which, in
   that one step and in this order, as it does within `finish_merged`
   today, brings local main to the hosted main, writes that
   lane's `LANDED` item to the row's origin session, closes that lane
   (`close_lane.py --after-merge`, through `remove_completed_lanes`) and
   removes that row's material (`row_material.remove_rows`), with any other
   lane and row the commits it brings in ended (item 8), the
   Supervisor having stopped watching that lane's and row's files before
   it starts that step (item 9). When it reads the PR closed without merging, it
   stops holding that lane, as a drop does (item 8), so it neither reads
   that PR again nor drives the lane, and sends one notice, holding
   nothing, to the row's origin session naming the lane and the PR, as
   any rare outcome of what this work rewrites goes to the main session
   (item 4): the lane stays
   open until the row's main session drops the row, and the drop's
   `row_material.py` closes the lane's open PRs and deletes its remote
   branch as it does today (owner, 2026-11-25: 「dropコマンドを押すのはmain
   なんだから、そのコマンドで一緒にpr確認までやればよくね」). The main follow
   takes `integrate.py`'s integration lock as a landing does, so that
   nothing else moves local main while it runs, waits for its turn among
   the repository's turns as item 2 says, and finding the lock held
   still is a failed main follow. The PR read and the main follow are steps of item 5,
   each for one lane, run as the commands `read-pr` and `follow-main` of the
   new file `harness/farm/follow.py`, which call `integrate.py`'s hosting
   and `follow_remote` code, run with the 60-second limit `integrate.py` gives each
   `gh` call (`gh_json`) and each Bitbucket request today, so a call that
   hangs ends as a failed call. Each PR read is made once: the retries after
   2 s and 5 s that `gh_read` and `Bitbucket.read` make today on an HTTP 5xx
   answer are removed for every caller of that hosting code, so that a
   5xx answer to a landing step's read of its PR (`open_prs` and
   `read_pr` in `_publish_ready`) fails that landing step, an ESCALATION
   as item 4 says, and fails `scripts/open_pr.py` and
   `scripts/land_records.py` at once, in their callers' shells (owner,
   2026-11-25: 「retryとか応答まちとか色々な設計があるがこれらもう全部mainに
   送るで解決する気がするんだよな。稀なケースほどmainが対応するべき」), and the re-read after a push that waits for the
   service to show the pushed head is unchanged. A failed PR read or main
   follow (`follow_main` today only logs a failed follow, six times from
   2026-11-18 to 2026-11-25), whatever its cause, is not judged by the
   Supervisor: the service's or git's error as returned becomes an
   ESCALATION to the lane's row's origin session, and the Supervisor does
   not read that lane's PR again until the ESCALATION is answered (owner,
   2026-11-25: 「supervisor自体が失敗の原因を認識する必要はない。それは全部mainに
   報告されるべきだ」). The owner's merge on the hosting service is thus seen
   within about a minute without any other event (TDF lane 144621-1, PR #34,
   stayed in state landing).

8. The farm closes a lane and removes its row's material only when that lane's PR
    merges (the farm's own local or yolo merge, a hosted merge the
    Supervisor reads, or, for a lane `controller.py` opened before this
    work, a hosted merge landed by a hand-run `integrate.sh LANE`, item 1)
    or its row is dropped (`scripts/todo_v3.py drop`) (owner, 2026-11-14:
    「これってmergeかdrop起点じゃないの？」). A landing step or main follow
    whose `follow_remote` brings in another lane's merge or another row's
    ending record also closes that lane and removes that row's material,
    as today (`closed_by` and `ended_between` read every close record and
    ending state record the commits it brings to local main add): that
    other lane's own landing step stopped the Supervisor's watches of its
    files (item 9), and a lane whose PR merges while a later round of it
    runs, its files watched again, keeps the material found held, which
    fails that step as below. The row's state record that
    `todo_v3.py drop` writes is the drop's only record: the Supervisor
    watches, in the main checkout of each repository the farm drives
    (item 1), the one directory a drop record is written to,
    `_dev/farm/records/docs/rows`: `todo_v3.py drop` writes only in the
    main checkout of a repository set up by `scripts/setup_repo.py`, which
    lists every repository it sets up (item 1); what a repository not set
    up would do is not considered (owner, 2026-11-29: 「setupがされていない
    からの懸念は全て考えないことにしてください」); `records.py` `target` puts a
    row record written there under `_dev/farm/records` (`stores`,
    `STORED_DIRS`), which git ignores and never writes into, so the
    committed `docs/rows`, where git writes the files a pull or a records
    PR brings (a stored record among them, again under its own name), is
    not watched, and no record there is read part-written or counted a
    second time, with kqueue, as
    it watches the human-input record directories today (`queue_paths`),
    and serves only the drops recorded after its start (owner, 2026-11-27:
    「そもそもdropという記録自体を拒否されることがなければいいのでは？」,
    「OK」, 「起動以降のことしか考えなくていい」): at its start, and for
    a repository listed while it runs when it reads the new line (item 1),
    it lists the record files there and takes them as read, a newly listed
    repository's earlier drops among them, since nothing removes a line
    (item 1) and so it holds nothing for a row of a repository it had not
    listed, then registers the watch, then lists them again, and on that listing and on each notice
    reads only the record files it has not read since its start, since a
    record file is never rewritten (`records.py` `write` creates each
    under a new clock id) and appears with its whole text (item 2), so that it rereads no row when one record is
    written (item 2), and it serves the drop of each row such a read finds
    dropped. A drop the Supervisor took and did not finish is kept by its
    `row_material.py` step's entry, which a later Supervisor takes over
    (item 5), and one it read and did not record is served by the next
    Supervisor when it meets that row's lane or request (item 5); a drop
    of a row the Supervisor holds nothing for, recorded while no
    Supervisor runs, is not served (see Non-goals). At its start, and for
    a repository listed while it runs as soon as it reads the new line
    (item 1), the Supervisor creates
    that directory when it does not exist, as `records.py`
    `write` creates it (`mkdir(parents=True, exist_ok=True)`), before it
    lists and watches it, so that the first record written there is not
    missed in the time today's `FileNotifications` takes to arm a
    directory that appears later (its loop arms missing paths again every
    0.25 s) (owner, 2026-11-27: 「a」). A repository whose row
    record directory cannot be created, watched or read stays a fault while the
    others are served, as its queue does (item 1). A record file there that
    cannot be read or parsed, which is then not known to be a drop and
    names no row or origin to tell, is recorded as a fault naming that
    file, which `show` shows as it shows a queue's fault, and is taken as
    read, while the repository's other record files are read and served,
    where a queue record that cannot be read faults the whole queue today
    (item 1) (owner, 2026-11-28: 「おすすめで」); `records.py` `write`
    creates each file whole under its new id (item 2), so such a file is
    not one a drop writes.
    `todo_v3.py drop` hands the Supervisor nothing and only writes the
    record. A drop is refused only as `todo_v3.py drop` refuses it today, before
    any record is written (outside the main checkout of a configured
    repository, with no reason, or for a row already ended). Every drop
    the Supervisor serves starts the drop's `row_material.py remove --row ROW` step,
    whether or not the Supervisor holds a lane of that row (an adoption
    whose open was refused, or whose step failed after `admit` and before
    its lane opened, leaves an admitted row and its `investigate/NAME`
    worktree, and a row never adopted, or whose adoption was refused,
    has no lane); and
    `scripts/todo_v3.py` `remove_ended`, which today removes an ended row's
    material inside the drop's own process and only prints a failure
    ("removal not run"), is removed with its call in `publish`, so that no
    `todo_v3.py` command removes a row's material: it acts only in the main checkout, where after
    this work no `todo_v3.py` command ends a row but as dropped, since
    `update` refuses `done` ("done is written only by post-landing
    reconciliation") and `reconcile` refuses a checkout whose HEAD is a
    branch ("reconciliation runs in a checkout whose HEAD is the judged head
    it names"), as the main checkout's HEAD is (`refs/heads/main`, read
    2026-11-27); a row's done record reaches the main checkout with a
    landing's or a main follow's `follow_remote`, which removes that row's
    material itself, as today, and so does a drop record that a records PR
    brings into the committed `docs/rows` (`ended_between` reads `done`
    and `dropped` alike, `row_material.py` `TERMINAL`), a second removal of
    a dropped row's material, after the drop's `row_material.py` step,
    which it does not skip, since a drop recorded while no Supervisor ran, of a row the next one
    holds no lane or request of, is served by no Supervisor (above and
    item 5) and is removed only by it; a
    removal that meets the drop's step still removing the same material
    and fails is a failed step, an ESCALATION as any other (「稀なケースほど
    mainが対応するべき」).
    `row_material.py remove` refuses a
    row that has not ended, as today (exit 2, "row-material: not ended,
    nothing removed"). A drop ends the Supervisor's hold
    on the lane at once (owner, 2026-11-25: 「dropを選択した段階でlaneごと
    落とすんじゃないの？」): in the registry write that records the drop it
    serves, the Supervisor removes every entry it keeps for that lane (its
    step entries of item 5 and its unfinished requests naming the lane or
    the row), so
    that a step the drop stops is never taken for a stop or taken over by a
    later Supervisor, and the lane, no longer held, is not followed by item
    7, though it stays open until the drop's `row_material.py remove --row`
    closes it (item 10); in the same registry write it records the entry of the
    `row_material.py` step it then starts, whose command line carries the
    process id and start time of each step it stops (the lane's step, and
    the step of each unfinished request naming the row, such as an
    adoption's `adopt.py merge` or `admit` or its `open_lane.py`, so that
    none of them goes on in the `investigate/NAME` worktree it removes), read from that step's
    entry of item 5 before the entry and the step's output file and error
    file are removed, so a Supervisor that dies before or while that step runs
    leaves them to the next one; and `row_material.py` stops each such step as it stops the
    controller's driver and its `round.py` today, finding it from those
    instead of the holder of `<lane>.lock`, and stopping its process group
    with the SIGTERM, then SIGKILL after a grace, it uses today. These
    stops, and the removal of branches, worktrees and material that
    follows, are those a drop makes today, `todo_v3.py drop` removing the
    row's material at once under `docs/specs/row-end.md`, which the owner
    adopted on 2026-11-14 (d-ah-20261114-000814), after
    d-ah-20261108-070047 left the killing of processes and the deleting of
    branches to the owner; this work moves them from `drop` to the
    Supervisor's step, and widens them only to the steps of the row's
    unfinished requests named above, the drop staying the main session's
    command (owner, 2026-11-25: 「dropコマンドを押すのはmainなんだから、
    そのコマンドで一緒にpr確認までやればよくね」, 「dropを選択した段階でlaneごと
    落とすんじゃないの？」; 2026-11-28: 「はい」, to keeping this against
    d-ah-20261108-070047). It signals
    the process group of that id also when the launch has ended while
    processes of its group remain, since a step's command can outlive its
    launch (item 5), and only while no process holds that id, so that the
    group is not one a newer process given the same id leads; a group with
    no process left is read as ended. The step is
    stopped whatever it is doing, a landing part-way through merging or
    pushing included, as a drop stops the controller and the landing it runs
    today; `integrate.py`'s integration lock is a `flock`, which the kernel
    releases when its holder dies, as its `integration_lock` says, and what
    such a stop leaves in a checkout (a git `index.lock` file, a merge part
    done) makes the next step that meets it fail and be reported as item 4
    says, again on each rerun until the owner's session clears it. Every
    entry a drop removes holds its launch's id, which the Supervisor wrote
    on starting it (item 5), but an entry still marked waiting, which has
    no step to stop, an entry a later Supervisor took over
    without one, whose ESCALATION says the step may still be running,
    and one whose id the running `serve` failed to write (item 5), whose
    launch that `serve` still holds and watches: for that entry `serve`
    puts in the `row_material.py` command line the process id and start
    time it read on starting that launch, so that the drop stops that
    step as it stops the others and its entry names that step's turn
    (item 2); the
    notice the drop gives the row's origin session names each step taken
    over without an id and its command line and says again that it may
    still be running (owner, 2026-11-25: 「a」). The row's
    pending ESCALATION and `LANDED` items stay pending, as a drop leaves
    them today (nothing in the tree withdraws an item), and their answer
    resumes nothing (item 10). `follow_remote` no longer closes
    again every closed lane whose branch main holds or whose PR journal remains
    (its `retry` and `pending_landed_lanes` sweep is removed), so a landing no
    longer reruns the after-merge close of earlier lanes (on 2026-11-24 PRs
    #382 to #384 each reran it for about 30 lanes). Material `row_material.py`
    keeps is not retried by the Supervisor: `row_material.py` writes it to
    `_dev/farm/controller/leftover/<row>.json` with the reason each piece was
    kept and the command that removes it, and exits 1, as today, and that
    exit becomes an ESCALATION to the row's origin session carrying the
    step's report, whose answer runs that step's own command once more as
    item 10 says (a `remove --row` run again finds the row's material
    afresh and rewrites or removes its listing, as `settle` does today,
    where `row_material.py retry` reads only rows a listing names, so a
    failure that listed nothing, such as a failed lookup below, would be
    left), and the controller pass's
    retry of every listed leftover until nothing is left is removed with it.
    `row_material.py` also no longer reads a failed lookup as an empty one:
    a `ps -axo` listing every process that exits non-zero, a `ps -p` of one
    process that exits non-zero with anything on its standard error (a
    process that no longer exists gives exit 1 with nothing on standard
    error, checked 2026-11-25, and is read as ended, as `exited` reads it
    today and as item 5 reads a start time), or an `lsof` of a process's working directory
    or of a lock file's holders that exits other than 0 or 1, or exits 1
    with anything on its standard error, makes the step fail with that
    command's error, where today it reads no processes or no holders and
    goes on (checked 2026-11-25 with this machine's `lsof` 4.91: a file no
    process holds and a process that no longer exists each give exit 1 with
    nothing on standard error, and a path that cannot be read gives exit 1
    with `lsof: status error on ...`); `row_material.py` runs each `lsof`
    with `-w`, so that its warnings (of a stalled network file system, for
    one) are not written to standard error and do not fail the step, while
    such an error still is (checked 2026-11-26: with `-w` a path that
    cannot be read still gives exit 1 and `lsof: status error on ...`, and
    a file no process holds exit 1 with nothing on standard error; owner,
    2026-11-27: 「OK」); and
    a row whose removal raises makes the step exit non-zero, where
    `remove_rows` today prints "removal stopped" and the step can still exit
    0. The same holds where a landing step or a main follow removes an
    ended row's material in its own process (`follow_remote`'s
    `remove_rows`, whose kept material today is only printed and left to
    the controller pass's retry, which is removed): `follow_remote` counts
    each row whose removal kept material or raised among the problems it
    returns, so that the landing step exits 6 (`EXIT_UNCLOSED`, "was not
    finished") and the main follow fails, each printing on standard
    output, for each such row, the line `row-material: ROW: not removed`,
    which the Supervisor reads from the step's output file. That failed
    step is an ESCALATION to the lane's row's origin session as item 4
    says, and its answer, besides running that step once more (item 10),
    starts a `row_material.py remove --row ROW` step for each row so
    printed, one at a time and only once that rerun has ended, whatever its
    exit status, so that no two steps of the lane run at once (item 7), judged as the drop's `row_material.py` step is, since a rerun
    of `follow_remote` no longer finds that row ended: it reads only the
    rows whose ending record arrived since the commit it last followed
    (`MAIN_FOLLOWED`), which the failed run recorded (owner, 2026-11-28:
    「おすすめで」).

9. Before it closes a lane or removes a row's material, the Supervisor stops
    watching every file of that lane and that row, so that none of its own
    open descriptors keeps material from being removed
    (f-ah-20261115-025254: the Supervisor, pid 50609, held 107 descriptors
    under `_dev/explore/` and more under `_dev/farm/rounds/`, of work ended
    days earlier). Since the landing step of item 4 can close the lane
    within it (a local or yolo merge), and the main follow of item 7 does,
    the Supervisor stops watching the
    files of that lane and its row before it runs either step, and watches
    them again only when it starts another round of that lane. The watches stay kqueue watches, one descriptor per watched
    file, and `serve` keeps raising its own open-file limit at start to the
    smaller of 65,536 and the hard limit, never `RLIM_INFINITY`, as it has
    since commit af2ed4592 on 2026-11-10; the 43 `Too many open files` tracebacks all precede the
    f-ah-20261120-204823 ones in `serve.err`, and on 2026-11-24 the running
    Supervisor held 75 descriptors.

10. `harness/supervisor/supervisor.py answer --id ID --text W` answers every
    ESCALATION and `LANDED` item the farm writes, and every such item names
    this command with its own id as `cd ROOT && python3 ~/harness/agent-harness/harness/supervisor/supervisor.py answer --id ID --text W`,
    ROOT being its repository's main checkout and the path the home
    checkout's, as `answer_hint` names the absolute path of `controller.py`
    today for a repository other than this checkout. Today
    only some items name `controller.py answer`: `controller.py`
    `answer_hint` for a repository other than this checkout, the lane
    review item, and `integrate.py` `write_landed`. The main session learns
    the command from the item, not from an instruction it always loads
    (owner, 2026-11-29: 「mainセッションが知らないということはsupervisorが
    起動していないことを意味している気がするが」). An item written before
    this work keeps its text, which names `controller.py answer` or no
    command, since no human-input record is rewritten; `supervisor.py
    answer` answers it by its id as it answers a new one, and
    `controller.py answer`, gone with `controller.py` (item 2), fails in
    the shell that runs it. On 2026-11-29 six such items were pending, all
    `LANDED`, whose answers resume nothing: five in agent-harness (lanes
    182632-1, 171521-1, 120038-1, 152936-1 and 183934-1) and one in TDF
    (lane 144621-1), each naming `controller.py answer`, and MSprimary and
    fainas held none. The command runs from any session or shell
    outside a Codex sandbox (see Non-goals):
    it first reads the item from the human-input records of the repository
    its working directory belongs to, whose main checkout it finds as
    `controller.py` finds its root today (`main_root(Path.cwd())`), and
    names that repository in the request it hands over, as
    `controller.py` `answer_item` reads the item today, so that an id of
    another repository's item is unknown there, and for an id that names no
    pending ESCALATION or `LANDED` item says so and exits 1, handing
    nothing over, so that the caller is told in its own shell and no
    refusal is sent to a session an unknown id does not name; otherwise
    it hands the answer to the Supervisor as item 6
    says, and the Supervisor records it as `controller.py answer` does
    today (`answers/<id>.txt` and `resolve_input`), after the registry
    write that marks the request taken (item 6) and before the one that
    records it finished; a Supervisor started later that finds an answer
    request marked taken reads the item from the human-input records, as
    the records are the state (item 5): an item still pending gets that
    request's answer recorded, and an item already answered was answered by
    that request, since the item refused every other answer once the
    request was taken (item 6), so the Supervisor goes on from that
    recorded answer as from its own; an ESCALATION's answer resumes only that item's lane, as
    `controller.py answer` and `drive` do today, and a `LANDED` item's
    answer, given after its lane closed, resumes nothing, and so does the
    answer to any item of a lane that is closed or whose row is dropped
    (today a `LANDED` answer resumes no lane, `docs/specs/escalation.md`
    item 8, d-ah-20261117-163326), since the Supervisor no longer holds that
    lane (item 8): a dropped row's lane, whose hold the drop ends at once,
    is not resumed even while it stays open until the drop's
    `row_material.py remove --row` closes it, or after that step failed,
    which changes d-ah-20261109-142356's "any answered item resumes its
    lane" for such a lane (owner, 2026-11-25: 「dropを選択した段階でlaneごと
    落とすんじゃないの？」), except the
    ESCALATION of a failed `row_material.py`, whose answer runs it once
    more as below, the ESCALATION of a drop whose serving raised, whose
    answer serves that drop again (item 5), and the ESCALATION of a failed landing step whose merge
    was made, or of a failed main follow of item 7, either of which can fail
    after it closed the lane (in `follow_remote`, in the close or in the
    removal of the row's material), whose answer runs that step once
    more as below: `integrate.py` `finish_merged` then reads the PR merged,
    merges nothing and runs only `follow_remote` for that lane again, and
    `follow.py follow-main` runs `follow_remote` for that lane again, as
    `follow_remote` runs again today, the answer also starting item 8's
    `row_material.py remove --row` step for each row the failed run printed
    as not removed. The answer
    to such an ESCALATION once the row is dropped resumes nothing, as item 5
    starts no step but `row_material.py` for a dropped row: the drop's
    `row_material.py remove --row` closes the lane itself, running
    `close_lane.py --row-ended` for a lane without a close record and
    removing the material of one with it, as its `remove_material` and
    `close_open` do today. The answer to the
    ESCALATION of a failed step (any step of items 3, 4, 7 and 8 that
    fails, among them a step of an adoption, a refused open, an unreadable
    selected main, a failed landing step other than its preparation
    failure, a failed PR read or main follow, the lane's close within any
    of these steps (`close_lane.py`, which the Supervisor does not start as
    a step of its own) failing among them, and an entry of item 5 without an exit status, other
    than `round.py`, whose stops item 4 gives; a failed `row_material.py`
    whatever its exit status, kept material included, among them) runs that step once more, a step that
    takes a turn (item 2) at a turn of its own as its first run did, with
    an entry of its own marked waiting until then (item 5), written new,
    with a new key, in the registry write that serves the answer, which
    removes the failed step's entry, since the rerun becomes due when the
    answer is served and so takes its turn after the steps that became due
    before it, and without the step it
    shared its first turn with (a landing step without its `--check-only`,
    since `merge_local_lane` itself judges the lane again on a main that
    moved and exits 5, and an `adopt.py merge` without its `check`), and the Supervisor judges that run's exit status as it
    judges the step's first run and goes on from it: a run that succeeds is
    followed by what follows the step's success, and one that fails again
    is a new ESCALATION, as item 8 says ("again on each rerun"),
    instead of starting the lane's next round as the answer
    to a round's stop does. The answer to the ESCALATION of a landing
    step's preparation failure (exit 10), which can come from the lane's
    own change, starts the lane's next round with that answer, as the
    answer to a round's stop does, as today: `controller.py` parks a lane
    whose waiting item carries the code `landing-preparation` with
    `resume_kind` `stop`, whose answer starts the next round. Whether a step is safe to run again after it ran part-way
    (a push or a merge already made) is not judged by the Supervisor: the
    session that answers reads the ESCALATION's command line and output
    first, and may drop the row instead (item 8), and a rerun meets what the
    earlier run left as that step meets it today when it runs again. The
    steps that would meet their own earlier work end well when run again,
    as they do today: `adopt.py close-tab` (item 3), a landing step run
    again after its merge, which merges nothing and runs `follow_remote`
    again (above), and `adopt.py admit` and `open_lane.py`, which take
    back their own work when they fail (`todo_v3.py admit` removes its
    uncommitted records, "so a retry writes exactly one", and
    `open_lane.py` its record, worktree and branch when its commit fails,
    "so a refused open leaves nothing"), so that a rerun of either meets
    nothing of the run before it but what that run reported it could not
    take back, unless that run succeeded and its launch ended before it
    wrote that exit status anywhere (killed, or the machine stopping), when
    a rerun meets the row already admitted (`todo_v3.py admit` refusing it,
    "is not an idea row") or the lane already open and fails again, and
    such an adoption is ended only by its drop (item 8). For an entry of item 5 without an exit status,
    the Supervisor first looks again at the step's entry for its exit status
    and, when the launch has written it since, acts on that exit status instead of
    running the step again (owner, 2026-11-25: 「OK」), and, when the entry
    still holds none, reads the step's error file and, when a line of it
   is `step-launch: exit N` (item 5), the last such line, acts on that exit status N
    as on one the entry held, without running the step again (owner,
    2026-11-29: 「1」), so the session that
    finds the step still running answers once it has ended; the answer's
    words choose nothing. The answer to the ESCALATION of an exit status
    whose handling raised (item 5) acts on that exit status again. A `round.py` entry still without an exit status after those looks is the round stop of item 4, sent to the row's origin session, and its
    answer starts the lane's next round as that stop's answer does today;
    after a hosted merge, the lane's `LANDED` item,
    its close and its row's material removal wait for the main follow, so a
    failed follow holds them until its answer has run it again (owner,
    2026-11-25: 「3a」).
    A worker's question is such an ESCALATION, as today: a round that
    exits 12 with a question is escalated to the row's origin session
    (`controller.py` `waiting`), and its answer is delivered to the asking
    worker with `harness/workers/scripts/deliver.py` and followed by
    `round.py --resume` (item 4), as `controller.py` `drive_loop` does
    today, a refusal by `deliver.py` becoming a new ESCALATION whose answer
    is delivered so in turn, and an asking worker that predates a reboot
    getting the answer in the brief of the lane's next round instead, as
    today. `answer` takes no `--owner-question`, which
    d-ah-20261115-025440 kept and main no longer has, and no other command
    answers these items (see Preconditions). The Codex session's wait for a lane
    notification that `controller.py wait` gives today is given by
    `harness/supervisor/supervisor.py wait`, which, as `controller.py wait`
    does today, asks the Supervisor's `backup` operation once a second until
    a notification comes and, when an ask fails, stops and gives the calling
    session the error as it is (owner, 2026-11-25: 「OK」); it hands over no
    request.

11. The Supervisor's stopped-lane watch (`watch_lanes`, the `LANE_STOPPED`
    notice and its `lane_watch` registry entry), which judges a lane by whether
    a `controller.py drive` or pass process is running, is removed with the
    processes it watched.

12. `scripts/status_view.py` reads a lane's state from the records of item 2
    instead of `_dev/farm/controller/<lane>.json`, and which step of item
    5 the lane is running, the one fact those records do not hold, from
    the Supervisor's registry, read only, as `show` reads it while no
    Supervisor runs.

13. The `.md` files outside `docs/decisions/`, `docs/specs/` and `_dev/`
    that describe the removed behaviour are rewritten to describe the
    Supervisor running the farm:
    - `README.md`: the Codex-only workflow section's
      `controller.py wait` (item 10), and the Resident Supervisor section's
      watch of each open lane through its `controller.py drive` process and
      its `LANE_STOPPED` notice (item 11).
    - `skills/adopt/SKILL.md`: adopt starting the controller pass that opens
      the row's lane, and the controller reporting the lane's start, which
      becomes the Supervisor's notice naming the admitted row and the lane
      (item 3);
      `investigate.py adopt` itself merging the selected main into
      `investigate/NAME`, admitting the Spec and closing the agent's tab,
      which become the Supervisor's steps of item 3; its naming the rows
      the idea row depends on that are not done, which becomes the
      Supervisor's refusal reaching the idea row's origin session (item 3);
      and "Report the row id it prints", where the command now prints that
      the request was handed over, or that no Supervisor runs (item 6), and
      no row id, the admission being made later by the Supervisor and its
      row id reaching the session in that notice (item 3).
    - `harness/config/infrastructure-monitor.md`: the farm controller turning
      an `infrastructure_hold` stop into an escalation whose answer starts the
      lane's next round (item 4).
    - `README.md`, the Resident Supervisor section: the launchd template
      paragraph, `RunAtLoad` and `KeepAlive.SuccessfulExit=false`, which become
      the `start` and `stop` commands of item 6; "as the launchd agent starts
      it" and "the agent-supervisor plist is the only launchd agent left"; and
      the acceptance line's `RUN_SUPERVISOR_LAUNCHD_TEST=1` and
      `tests/test_supervisor_launchd.py` (item 14).
    - `README.md`, the paragraph on the SessionStart registration and
      backup hooks: "Failed reports remain in a private durable inbox",
      which become rows of the Supervisor's registry (item 6).
    - `README.md` gains a section, "Moving from the launchd-run
      Supervisor", which the main session follows on the owner's word,
      reading it before the merge in this work's PR on GitHub, whose branch
      alone carries it then, its
      first two steps before the owner merges this work's PR on GitHub and the
      others once the owner has merged it, so that no controller pass the
      launchd-run Supervisor starts lands this lane with the older code
      between the merge and that Supervisor's end (owner, 2026-11-24:
      「1a」 to closing this work's lane by hand, and
      「landingしたら再起動してってmainsessionに私が書き込むわ」; 2026-11-26:
      「a」 to doing it all on the new code; 2026-11-28: 「おすすめで」, to
      ending the launchd-run Supervisor before the merge), in this order:
      - Before the merge, it disables the launchd-run Supervisor's job with
        `launchctl disable gui/<uid>/local.agent-harness.agent-supervisor`,
        so that no login loads it again, and ends it with
        `launchctl bootout gui/<uid>/local.agent-harness.agent-supervisor`,
        so that it starts no controller pass, which would also plan ready
        rows (a pass an admission, a landing or a plain `close_lane.py` still
        starts while no Supervisor runs opens no lane for a row that names
        its origin session, as every adopted row does: `controller.py`
        `session_matches` reads the Supervisor unreachable and starts no
        such row; but `pass_once` runs `finish_landing` for a lane in state
        `landing` without that check, so such a pass runs the older
        `integrate.sh LANE` for this work's lane, read 2026-11-29; so,
        from that end until the new Supervisor's `start` below, no session
        runs `/adopt` or a plain `close_lane.py`, and
        the section says so, owner, 2026-11-29: 「その間は操作しない」 to
        adding no mechanism for it), and leaves the installed
        `~/Library/LaunchAgents/local.agent-harness.agent-supervisor.plist`
        in place, so that, when the PR then cannot be merged (main moved
        and it conflicts, or the owner asks for changes), the main session
        brings that Supervisor back with
        `launchctl enable gui/<uid>/local.agent-harness.agent-supervisor`
        and then
        `launchctl bootstrap gui/<uid> ~/Library/LaunchAgents/local.agent-harness.agent-supervisor.plist`
        and its controller drives this work's lane as before (owner,
        2026-11-28: 「a」); a disabled job is not loaded until it is enabled
        again, and the state persists across boots (launchctl(1); checked
        2026-11-29 with a scratch job in `gui/<uid>`: its `bootstrap`
        failed with error 5 while it was disabled and loaded and ran once
        it was enabled), so no login in between starts that Supervisor
        (owner, 2026-11-29: 「disable を使う」).
      - Before the merge, after that end, it lists the lane branches of the home checkout
        and of every repository the home checkout's list names (`git
        for-each-ref refs/heads/lane/` in each main checkout, the set of
        open lanes `open_lane.py` reads), and, when it finds a lane other than this work's, brings the launchd-run
        Supervisor back as above, so that its controller drives that lane
        on, tells the owner and goes no further, since the owner lands this work only when no other lane is
        open (see Non-goals); a branch left of a lane closed before this
        work (see Non-goals) is found so too and stops it alike, the owner
        telling it apart (on 2026-11-29 at 15:00 the home checkout held one lane branch,
        `lane/043124-1`, the open lane of t-ah-20261129-043124, MSprimary
        one, `lane/010535-1`, and TDF and fainas none;
        `lane/120906-1` of t-ah-20261127-120906 had landed).
      - Once the owner has merged the PR, it removes that installed plist,
        so that no login starts the launchd-run Supervisor again.
      - It brings local main to the merge with
        `git -C ~/harness/agent-harness pull --ff-only`, which `follow_remote`
        reads afterwards as it reads any hand-run `git pull` today (it reads
        what arrived from the commit it last followed, `MAIN_FOLLOWED`, not
        from local main's head). Nothing refuses it, since main ships no git hook
        (Preconditions).
      - It runs `supervisor.py start` (item 6), now on the new code.
      - It lands the lane with
        `harness/farm/integrate.sh LANE --repo ~/harness/agent-harness`, now on
        the new code, which reads the PR merged, runs `follow_remote`, writes
        the lane's `LANDED` item, closes the lane and removes its row's
        material, as the older code did for TDF's lane 144621-1 on 2026-11-26
        ("integrate: 144621-1 PR #34 merged; local main carries it and the lane
        is removed"). The older `integrate.sh` is not used for it: after its
        `follow_remote` brings local main to the merge, it loads
        `row_material.py` and `registry.py` from that checkout, so it would
        call the rewritten files with its older calls.
      - It tells the owner of each ESCALATION and `LANDED` item still pending
        in the home checkout and in each repository its list names that
        names `controller.py answer` (six `LANDED` items on 2026-11-29,
        item 10), naming for each the command
        `cd ROOT && python3 ~/harness/agent-harness/harness/supervisor/supervisor.py answer --id ID --text W`, ROOT being that
        repository's main checkout, which answers it.

      No `controller.py drive` runs for the lane then, so none is left to
      stop: `drive` returns once `integrate.py` has made the PR ready
      (`landing` returns nothing on its exit 0), and none ran on 2026-11-26.
      Nothing the old Supervisor started is taken over: it wrote no step
      entries of item 5, and the new one removes its controller entries at its
      first start (item 5).
    No other `.md` file there describes `controller.py` or its commands
    (`run`, `drive`, `detach`, `plan`, `answer`, `wait`), the controller
    pass or `FARM_CONTROLLER_HOME` (read 2026-11-27: of those files only
    `README.md`, at the two places named above, `skills/adopt/SKILL.md` and
    `harness/config/infrastructure-monitor.md` name a controller at all).
    No `.md` file there describes the removal of a dropped row's material
    inside `todo_v3.py drop` that item 8 moves to the Supervisor (read
    2026-11-27: none of them names `remove_ended`, `row_material` or a
    drop's removal), the after-merge sweep of item 8, the refusal of a caller the
    Supervisor cannot identify that item 6 withdraws, or the 5xx retries
    item 7 removes (read 2026-11-25; README's `show` and `whoami`, which
    confirm or read a caller's identity, are not changed by this work).
    No `.md` file there describes how `open_pr.py` or `integrate.py` look up
    or list Bitbucket pull requests, which this work leaves as main has it (Preconditions) (read
    2026-11-29: of those files only `README.md`,
    `harness/global/CLAUDE.md` and its rendering
    `harness/generated/AGENTS.md`, which name `setup_repo.py --hosting
    bitbucket`, and `skills/adopt/SKILL.md` and
    `skills/investigate/SKILL.md` name Bitbucket at all, and none names
    `gh api` or `open_prs`).
    No `.md` file there but `skills/adopt/SKILL.md` describes what
    `investigate.py adopt` itself does (read 2026-11-28: `README.md` names
    `/adopt` only as a command a Codex session runs as usual, which it
    runs outside its sandbox as it runs every command of item 1 today (see
    Non-goals), and
    `skills/investigate/SKILL.md` only as what admits into the idea row).
    No `.md` file there describes the main session's part in the farm that
    items 4 and 6 change, starting and stopping the Supervisor or answering
    its ESCALATIONs (read 2026-11-29: `harness/global/CLAUDE.md` and its
    rendering `harness/generated/AGENTS.md` name the Supervisor only for
    `supervisor.py whoami`, which this work does not change).
    No `.md` file there but `README.md`, at the places named above, describes the launchd-run Supervisor (its plist, `RunAtLoad`,
    `KeepAlive`, its bootstrap into `gui/<uid>`) or the durable `inbox/`
    (read 2026-11-28: of those files only `README.md`,
    `harness/config/infrastructure-monitor.md` and
    `skills/chatgpt-app/reference/ui-contract.md` name launchd at all; the
    second says no launchd job schedules the monitor and that the
    Supervisor boots out two retired jobs at its start, which this work
    does not change, and the third speaks of the ChatGPT app's helpers becoming
    launchd's children; no other file names an inbox).

14. The kept tests that exercise the removed or replaced behaviour are
    removed, each with its line in its tree's `EVIDENCE.jsonl` (read
    2026-11-27: each test below, its body and the code it calls):
    - `tests/test_supervisor_launchd.py::test_launch_agent_bootstrap_restart_and_audit`,
      whose file `tests/test_supervisor_launchd.py` is removed with it: the
      launchd plist (item 6).
    - `tests/test_supervisor_integration.py::test_controller_registers_lane_before_driver_and_refuses_when_unavailable`:
      `controller.py` (item 2).
    - `tests/test_supervisor_integration.py::test_admit_and_request_writers_keep_runtime_qualified_origin`:
      writes its ESCALATION through `controller.py` `Controller.escalate`
      (item 2).
    - `harness/workers/scripts/tests/test_guards.py::test_controller_answers_resume_the_same_round_and_reach_the_worker`:
      `controller.py` answers (items 2 and 10).
    - `tests/test_supervisor.py::test_a_controller_registered_during_an_older_table_read_is_kept`
      and `tests/test_supervisor.py::test_ended_work_and_sessions_leave_the_registry`:
      the controller's registry work and the `LANE_STOPPED` notice (items 2
      and 11).
    - `tests/test_supervisor.py::test_ticket_trim_keeps_the_newest_tickets_across_a_restart`:
      `controller_request` and its tickets (item 2).
    - `tests/test_supervisor.py::test_herdr_ops_start_path_stores_worker_run_and_origin`:
      `spawn.py`'s `controller_identity` call (item 2).
    - `tests/test_supervisor.py::test_durable_registration_and_show_inbox_recovery_never_forges_confirmation`,
      `tests/test_supervisor.py::test_inbox_registration_written_while_down_is_taken_up_on_recovery`,
      `tests/test_supervisor.py::test_inbox_tokened_registration_keeps_the_session_and_leaves_its_launch_incomplete`,
      `tests/test_supervisor.py::test_hooks_read_no_prompt_or_transcript_print_nothing_and_never_write_the_registry`
      and `tests/test_supervisor.py::test_worker_tools_send_the_ledger_facts_the_supervisor_uses`:
      `submit` writing an inbox file when `control.sock` cannot be reached,
      which becomes a registry row (item 6); the hooks test also asserts the
      registry unchanged after such a report.
    - `tests/test_pr_landing.py::test_landing_retries_a_transient_5xx_on_reads_only`:
      the 5xx retries (item 7).
    - `tests/test_local_lane_cleanup.py::test_local_follow_cleans_completed_lane_runtime_after_worktree_retry`
      and `tests/test_local_lane_cleanup.py::test_local_cleanup_preserves_branch_when_close_keeps_new_work`:
      each reaches its lane only through `follow_remote`'s `retry` and
      `pending_landed_lanes` sweep (item 8).
    - `tests/test_local_lane_cleanup.py::test_after_merge_close_does_not_schedule_itself_when_the_branch_is_kept`:
      `close_lane.py`'s `_trigger_controller` (item 2).
    - `tests/test_status_view.py::test_closed_lane_rounds_are_not_stopped`,
      `tests/test_status_view.py::test_non_round_evidence_record_not_recreated`,
      `tests/test_status_view.py::test_foreign_repo_lane_binding_not_ours`
      and `tests/test_status_view.py::test_foreign_lane_round_dir_not_exposed`:
      each gets its lane only from a `_dev/farm/controller/<lane>.json`
      state file, which nothing writes or reads after this work (items 2
      and 12).

## Preconditions

- The owner adopted `docs/specs/row-end.md` (d-ah-20261114-000814, row
  t-ah-20261113-183104), which landed on 2026-11-14 (PR #219, lane
  183104-1): main's `todo_v3.py drop` removes the dropped row's material
  in its own process (`remove_ended`), which item 8 moves to the
  Supervisor.
- The owner adopted `docs/specs/farm-any-repo.md` (d-ah-20261112-200248,
  row t-ah-20261112-140011), which landed on 2026-11-12 (PR #185, lane
  140011-1): on 2026-11-29 main's `controller.py` reads the repository
  list `_dev/farm/repositories` of `home_checkout()` (`REPOSITORIES`) and
  `scripts/setup_repo.py` writes a repository's line in it, the list item 1
  reads.
- Main already does what t-ah-20261117-171240, folded into this row, asks,
  so this work changes nothing in how `scripts/open_pr.py` and
  `harness/farm/integrate.py`'s Bitbucket host find a pull request (read
  2026-11-29): on Bitbucket they look a branch's pull request up through
  the Bitbucket API, never `gh api` (`open_pr.py` has gone through
  `hosting(...).open_prs` since commit 18907a6eb of 2026-11-20); the open
  pull requests they list are only those Bitbucket reports open, as
  `Bitbucket.open_prs` lists them since f-ah-20261116-161404 (it asks with
  `state=OPEN` beside a `q` branch filter, and keeps only the pull requests
  whose own state reads open, since the listing returned merged ones
  despite `state=OPEN`); they update or decline only an open one
  (`open_pr.py` and the landing step update a PR `open_prs` listed, and
  `row_material.py` declines those `open_prs` lists); reading a pull
  request reports merged, open, or closed for Bitbucket's `DECLINED` and
  `SUPERSEDED`, as `Bitbucket.form` maps them; and every Bitbucket call
  authenticates with the Atlassian account email and API token of the
  login Keychain item `agent-harness-bitbucket`, as `integrate.py`
  `bitbucket_credential` reads it (t-ah-20261117-171240: in TDF on
  2026-11-16 `open_pr.py` looked the PR up through `gh api` and failed,
  `Bitbucket.open_prs` returned merged and closed PRs, and updating or
  declining them was answered HTTP 400).
- The owner adopted `docs/specs/git-hooks.md` (d-ah-20261128-201833, row
  t-ah-20261127-120906), which landed on 2026-11-29 (PR #445, lane
  120906-1): main ships no git hook, and `harness/hooks/git_gate.py` exits
  0 on every call. Item 13's README section brings local main to the
  merge with `git pull --ff-only`, and item 7's main follow brings it to
  the hosted main, which nothing refuses on that main. The merges,
  rebases and pushes the session gave the owner or ran on the owner's
  word that were refused as unauthenticated local merges or integrations
  into main (f-ah-20261107-224251, f-ah-20261108-095844,
  f-ah-20261108-185524, f-ah-20261109-131618; folded into this
  investigation's row, owner, 2026-11-24: 「OK」) were refused by
  `scripts/repo_policy.py`'s git hooks (`local_main_move`, `main_moves`),
  which that work removed, and `harness/hooks/exec_guard.py` judges no
  merge, rebase or push (read 2026-11-29), so no Follow-up is left for
  them.


- The login Keychain of this machine holds the item `agent-harness-bitbucket`
  (account: the Atlassian email; password: an API token) that
  `harness/farm/integrate.py` reads for Bitbucket (checked 2026-11-24), and
  its token reads and writes pull requests: on 2026-11-24 a read of TDF's
  merged pull requests through `integrate.py`'s `Bitbucket` succeeded, and
  TDF PRs #31, #33 and #34 were opened by the farm, whose only Bitbucket
  credential is this item.
- TDF's lane 144621-1 is ended through today's code. On 2026-11-25 it was
  open: its PR #34 had merged on Bitbucket, and item 7 does not follow a
  lane `controller.py` opened (owner, 2026-11-25:
  「tdfのやつ俺があとで閉じ切ってやろうか」). On 2026-11-26 the owner's main
  session landed it with
  `harness/farm/integrate.sh 144621-1 --repo ~/Projects/TDF`: TDF's local
  main is `fddfdb8`, the merge of PR #34, and `lane/144621-1` (local and on
  Bitbucket), the worktree `investigate-drive-inputs` and the lane's
  `_dev/farm/controller/` files are gone.

- `docs/specs/replaces-retire.md`, which the owner adopted
  (d-ah-20261127-010336), has landed (PR #410): it removed
  `controller.py` `replacement_questions`, which asked the replacement
  question about a dropped replacing row's target, and on 2026-11-28
  main's `controller.py` holds no `replacement_questions`, so this work
  moves none of it to the Supervisor, and this work's lane meets that
  removal when it rejoins main.
- `docs/specs/escalation.md`, which the owner adopted
  (d-ah-20261117-163326), has landed: its item 3 removed
  `controller.py answer --owner-question`, which d-ah-20261115-025440 kept
  to hold a lane while the main session asks the owner, since an
  ESCALATION holds its lane until it is answered; on 2026-11-28 main's
  `controller.py` has no `--owner-question`, so `supervisor.py answer`
  (item 10) takes none.
- Commit bfd94665b (2026-11-14, t-ah-20261112-183545) removed
  `todo_v3.py resolve-input`, the route by which
  f-ah-20261104-171318 answered an escalation that then started no round:
  on 2026-11-28 main's `todo_v3.py` has no `resolve-input` command, and
  no code on main writes a `LANDING` item, so the answer command of item
  10 is the one command that answers an item the farm writes, the one
  entry d-ah-20261105-154347 chose having no other route left, and the
  landing that decision has that entry run for an approved `LANDING` has
  no item to run for; `integrate.sh LANE`, kept as today for a hand
  landing (item 1), answers no item.

## Constraints

- The worker completes the work in the lane's worktree within the lane
  contract. The owner decides landing and irreversible operations.
- Decision units and relations are append-only. The ledger preserves earlier
  decisions as written when a later decision is linked to them.
- A worker's edits to the adopted Spec are limited to its Execution notes.

## Non-goals

- The Supervisor does not restart itself onto new code: after a change to
  its own code lands, the main session restarts it with `supervisor.py
  stop` and then `start` (item 6), which says a Supervisor still holds the
  lock while the stopped one has not yet ended, and is run again. Until
  that restart, the running Supervisor
  starts the new steps with its older code, and may pass them what they no
  longer accept (lane 171131-1 on 2026-11-18: a `controller.py drive`
  started before PR #326 landed passed the removed `--timeout-ms` to the new
  `outside_check.py`).
- What the removed sweep left of lanes closed before this work (their
  remaining branches, worktrees, journals, round directories and herdr
  runs), which on 2026-11-24 every landing tried to close again, about 30
  lanes each stopping on herdr `workspace_not_found`, is not removed by
  this work: the owner handed it on 2026-11-27 to the lane-leftovers work
  (row t-ah-20261127-014123, `docs/specs/lane-leftovers.md` on branch
  `investigate/lane-leftovers`, by its `row_material.py closed-lanes`),
  which may land before or after this work (read 2026-11-27 in its
  worktree). `closed-lanes` relies on nothing this work removes: that
  Spec, read again on 2026-11-28, names what it reads (`integrate.py`
  `LocalGit.open_prs`, `records.py` `input_items` and `row_states`,
  `_common.runs_root`, how `row_material.py retry` reads a leftover
  record, `row_material.py`'s `Removal` and `remove_path`), which this
  work keeps, and names as this work's changes to them only item 8's
  failed `ps -axo` listing failing the step and `lsof -w`, and the
  removal of the `_trigger_controller` calls; it removes the controller's
  per-lane files under `_dev/farm/controller/` as leftovers, which item 2
  leaves, and writes and removes no leftover record under
  `_dev/farm/controller/leftover/` but its own `closed-lanes.json`, so
  the listings `row_material.py` writes there (item 8) stay.
  The controller files item 2 leaves are not removed by this work either
  (see Follow-ups).
- Lanes still driven by `controller.py drive` when this work lands are not
  handed to the Supervisor: the owner lands this work only when no other lane
  is open in any repository the farm drives (owner, 2026-11-24: 「a」; on
  2026-11-24 no lane or lane PR of agent-harness was open, and its six
  `_dev/farm/controller/<lane>.json` files still reading `landing` belonged
  to lanes whose PRs #151, #165, #182, #185, #205 and #381 had merged; on
  2026-11-25 TDF's lane 144621-1 was still open, see Preconditions, and
  MSprimary held no lane; on 2026-11-28 fainas, which the list also
  names, held no lane branch; on 2026-11-29 at 15:00 agent-harness held the open lane
  `lane/043124-1` of t-ah-20261129-043124 and MSprimary the open lane
  `lane/010535-1`, `lane/120906-1` having landed, so this work lands only
  once those lanes have closed, which item 13's README section checks
  before the merge).
- No copy of the code is kept per step: a change to the farm's scripts that
  lands during a round may meet that round's older `round.py`, and a
  landing step or main follow of agent-harness whose `follow_remote` brings
  in a change to `row_material.py`, `registry.py`, `close_lane.py` or
  another module it loads after that move calls the new file with its
  older calls, which fails as a failed step of item 5, an ESCALATION, as
  item 13 keeps this work's own landing from doing (owner,
  2026-11-24: 「ふるさというのは今agentharness自体をいじっていることに起因して
  いる本来起こらないはずだ」; from 2026-11-17 to 2026-11-24 six PRs changed
  `harness/workers/scripts` or `harness/farm`).
- A lane PR closed without merging (GitHub closed, Bitbucket `DECLINED` or
  `SUPERSEDED`) is not handled beyond item 7's notice and its stopping reading it and the
  drop that ends its row (owner, 2026-11-24: 「そんなprに基本的にない気が
  するんだよな.nongoalでいいと思いました」; of agent-harness's 65 lane PRs
  by 2026-11-24, 63 merged and two, #45 and #49, closed unmerged).
- This work's row is adopted without `yolo` (`/adopt farm-rebuild`), by
  the owner and outside this work, so that the older controller makes its
  PR ready and does not merge it itself, the owner merging it on GitHub
  as item 13's README section says.
- This work's own lane is not closed by the Supervisor, item 7 does
  not follow its PR, which `controller.py` opened, and no step of this work
  moves the machine off the launchd-run Supervisor, since that ends the
  Supervisor that runs this work's lane: the owner tells the main session
  when to do it (owner, 2026-11-24: 「landingしたら再起動してってmainsessionに
  私が書き込むわ」), this work writes how, in the README section
  of item 13, "Moving from the launchd-run Supervisor". Its first two steps,
  ending the launchd job and listing the open lanes before the owner
  merges this work's PR, and bringing that job back when that PR then cannot be merged, is the main session's on the owner's word and
  outside this work (owner, 2026-11-28: 「おすすめで」, 「a」), and so are the
  steps after the merge, removing the installed plist, bringing local main to it, `supervisor.py start`
  and the hand landing of this work's lane, also the main session's on
  the owner's word; they are no Follow-up, since this work's row is done
  only by that landing, whose `follow_remote` brings its done record.
- A later git, from Homebrew before `/usr/bin` in the steps' `PATH` or
  an update of Apple's, whose automatic maintenance runs tasks other than
  `gc` beside the lanes' steps, is not considered by this work, which
  rests on `/usr/bin/git` 2.50.1 (item 2).
- `setup_repo.py`'s rewrite of the repository list in place (item 1) is
  kept as today: a run killed while it writes, or two runs at once, can
  lose lines of the list, which this work does not handle.
- When a session's permission check refuses `supervisor.py start`, or
  a `launchctl` command (`disable`, `bootout`, `enable`, `bootstrap`) or the removal of the
  installed plist that the README section of item 13 names, as the
  auto-mode classifier refused a session's install of the launchd job on
  2026-11-10 (f-ah-20261110-165654, item 6), the owner runs it from a
  terminal, or as a `!` command in the session, which no permission check
  judges; and a `serve` that does not end on `stop`'s `SIGTERM` is ended
  by the main session with `SIGKILL` on the owner's word, the owner
  deciding the killing of processes (d-ah-20261108-070047). Neither is a
  step of this work.
- A `brew upgrade` of `python@3.14` while a `serve` runs moves the pinned
  path of item 6 to the new keg and, by the `brew cleanup` it runs unless
  `HOMEBREW_NO_INSTALL_CLEANUP` is set, removes the old keg the running
  `serve` was started from (docs.brew.sh, Manpage, read 2026-11-28; on
  2026-11-28 `/opt/homebrew/opt/python@3.14` linked to
  `../Cellar/python@3.14/3.14.7`, the only keg). This is not handled: an
  import that fails then is an exception, told as item 5 and item 6 tell
  any, and steps started after it run on the new keg (owner, 2026-11-27:
  「a」, to pinning the interpreter the plist names, item 6).
- The Supervisor runs on macOS, as today, and running it on another
  system is not part of this work (owner, 2026-11-25: 「OK」): item 6 ends only its dependence on launchd
  for running `serve`, which still boots out the two retired jobs at its
  start through `launchctl`, unchanged (`RETIRED_LAUNCH_AGENTS`, item 13), and its kqueue watches and takeover
  (items 5 and 9), its `F_GETLK` probe of a `flock` lock (item 6) and its
  `proc_pidinfo` start times (item 5) stay as macOS gives them, which
  Linux does not (its `flock` and `fcntl` locks do not see each other, and
  it has no kqueue). This work so does not move toward
  d-ah-20261119-144210's goal of removing the constraints the operating
  system places on agent-harness, and binds the Supervisor to macOS
  further by its kqueue watch of the repository list (item 1) (owner,
  2026-11-28: 「はい」, to keeping this work against that goal).
- A failed PR read is not told apart by its cause, a read made before the
  network returns after a sleep included, and how many to expect is not
  estimated: each is an ESCALATION as item 7 says (owner, 2026-11-25:
  「そんな限定的なケースを考える必要あるんだ？」).
- The expiry of the Bitbucket API token is not handled (owner, 2026-11-24:
  「2a」): Atlassian API tokens expire after at most 365 days, and after
  that each Bitbucket call fails with its error, which item 7 reports.
- Record files that `scripts/records.py` writes (a drop record among
  them) keep today's `fsync`: only the registry, which holds item 5's
  entries and item 6's requests, takes `fullfsync`. A drop record can
  therefore be lost when the machine loses power, or, for the name the
  record's `os.link` gives it, whose directory is not synced, when the
  kernel panics, after the Supervisor has read and served it (on macOS
  `fsync` hands the data to the drive, which "may not physically write
  the data ... for quite some time", fsync(2), and only `F_FULLFSYNC`
  makes it write it): the row then reads not dropped while the drop's
  `row_material.py` step has stopped its steps and removed its material,
  and this is not handled; a later `todo_v3.py drop` of that row is
  served as any drop, its `row_material.py remove --row` finding nothing
  left to remove (owner, 2026-11-27: 「a」). Every record `records.py`
  writes can be lost in the same way today.
- A drop of a row the Supervisor holds no lane or request of, recorded
  while no Supervisor runs, or read by a Supervisor that died before the
  registry write that serves it, is not served by the Supervisor, which looks back at no row dropped
  before its start but the rows of the lanes and requests it takes over
  (item 5); that drop's material is removed only by the `follow_remote`
  of the landing or main follow that brings the drop record into the
  committed `docs/rows` (item 8): a drop is used
  only while the Supervisor runs, `todo_v3.py drop` does not check
  that one does, and a `serve` that dies holding no lane is told to nobody
  but `serve.err` and the next command of item 1 (item 6), since nothing in
  its work is meant to end it (item 5; owner, 2026-11-25:
  「本来supervisorなんて止まるはずがないんだよ」) (owner, 2026-11-27: 「起動以降のことしか考え
  なくていい」, 「そもそもsupervisorが起動していないのにdropが使える、という
  状況が想像できない」).
- `start` does not detect a sandbox: run inside Claude Code's sandbox,
  which every process it starts inherits, `serve` and its steps could not
  write the state directory or reach the hosting services, and `serve`
  ends at its start, as item 6 reports on the next command; Claude Code's
  sandbox is off on this machine (no `sandbox` key in
  `~/.claude/settings.json` or `settings.local.json`, and no project
  settings file, read 2026-11-26; no managed settings file
  `/Library/Application Support/ClaudeCode/managed-settings.json` and no
  `com.anthropic.claudecode` preference domain, read 2026-11-29; and
  Claude Code 2.1.332's `/status` named its setting sources as "User
  settings, Project local settings", no managed source, on 2026-11-29,
  the project local settings, agent-harness's
  `.claude/settings.local.json`, holding no `sandbox` key).
- A command of item 1, `supervisor.py wait`, or item 6's `start` and
  `stop`, run inside a Codex session's sandbox still cannot reach the
  Supervisor's state directory; it needs to run outside the sandbox, as
  today (owner,
  2026-11-25: 「aでいいかも」). On 2026-11-25, under this machine's Codex
  configuration, `codex sandbox` refused both a write under
  `~/.local/state/agent-harness/` and a connection to the Supervisor's
  `control.sock` with `Operation not permitted`.
- Reaching a hosting service's API rate limit is not handled (owner,
  2026-11-24: 「上限hitする可能性について考慮しない、nongoalで」): item 7
  makes about 60 calls an hour per open lane, against 5,000 an hour
  on GitHub and 1,000 an hour on Bitbucket, shared with the landing
  steps' calls: Bitbucket's scaled limits above 1,000 apply only to
  workspace, project or repository access tokens, and the farm uses an
  Atlassian account API token (Preconditions), so about 16 open lanes
  of one account reach it (support.atlassian.com, "API request limits",
  read 2026-11-27: "The default rate limit is 1,000 requests per hour",
  "Must use workspace, project, repository access tokens for
  authentication").
- A request row whose writer ended after its commit and before setting
  the times of `registry.wake` (item 6) waits until the next request's
  writer or the next `serve` start wakes the Supervisor, with no timer to
  find it (owner, 2026-11-26: 「そもそも30秒ごと、みたいな実装自体ちょっと
  微妙かもねぇ」); a command of item 1 so ended has said nothing of a
  handover, which it says only after setting those times (item 6).
- A step that never ends is not given a time limit beyond item 7's
  60-second call limit (owner, 2026-11-25: 「終わらないのには別の理由がある
  だろう。多分本当に終わらないことはない」): from 2026-11-18 to 2026-11-25
  every step the controller started in either repository ended, and the
  two longest rounds, 324 and 122 minutes of lane 152936-1 from 2026-11-20
  22:45 to 2026-11-21 06:10, ran while the machine slept 31 times. Those
  steps ran before item 2's turns: a turn-taking step that never ends now
  also holds every later turn of its repository (its landings, main
  follows, adoptions and lane opens), and this too is not given a limit or
  told.
- An ESCALATION's answer has no way to say the session did the step by
  hand and the Supervisor is to go on: the answer runs the step again
  (item 10), or the row is dropped.
- A notice of the Supervisor that is no human-input record (a PR read
  closed without merging, item 7; a refusal of a request, items 3 and 6;
  the notice that a row is admitted and its lane opened, item 3) is sent
  once and is not kept or sent again: a session it does not reach finds
  the lane open with no PR merged, or its `/adopt` starting nothing
  (owner, 2026-11-28: 「閉じられることは基本的にないんだよなぁ」,
  「まあdropしないと思っていいだろう」).
- After a logout, a restart or a shutdown, whose `SIGTERM` `serve` takes
  as a stop (item 6), no Supervisor runs and nothing tells anyone or
  starts one, but for the one notice of item 6 that `serve` gives when its
  lock watch, a process of its own to which the logout or shutdown can also send
  `SIGTERM`, ends before `serve` takes its own, since `serve` does not tell
  that end from a watch's end by any other signal: the main session or the owner runs `supervisor.py start` again, as the owner decides (owner,
  2026-11-25: 「OK」, to the Supervisor's death going to the main session and
  not being restarted); a command of item 1 run before then says no
  Supervisor runs (item 6), and a drop recorded then of a row whose lane
  the Supervisor held is served at the next start, which reads its row
  dropped before acting on that lane (item 5).
- The round's own design (writer, reviewer, outside check, acceptance and the
  lane review) is unchanged here; it is a Follow-up.

- No Owner-words trailer rule is changed here: commits and merges with the
  trailer in a paragraph of its own above `Co-Authored-By:`, or without a
  blank line before it, were refused by `scripts/repo_policy.py`
  (f-ah-20261103-215501, f-ah-20261106-004115, f-ah-20261106-193102;
  folded into this investigation's row and carried as a Follow-up, owner,
  2026-11-24: 「OK」), and commit 5de90df1e (2026-11-08, "Stop requiring an
  Owner-words trailer on direct main commits") removed that refusal
  before this investigation (read 2026-11-29: main's `repo_policy.py`
  names no `Owner-words`), so no Follow-up is left for them.
- Workers are still started, briefed and watched through herdr here; leaving
  herdr is a Follow-up.

## Follow-ups

- Tell the main session to restart the Supervisor once a change to its own
  code lands: until `stop` and `start` are run, the old `serve` goes on
  giving new steps the arguments of its own code (lane 171131-1 on
  2026-11-18, Non-goals), and no item of this work names that restart in
  a notice or in the `LANDED` item (bare check of 2026-11-29; owner,
  2026-11-29: 「OK」, to carrying it as a Follow-up).
- Settle what `start` gives `serve` as `HERDR_SOCKET_PATH` when its caller,
  such as the owner's terminal outside herdr in the Non-goal on a refused
  `start`, has none: `start` passes a missing value as missing (item 6),
  so the herdr steps of that Supervisor fail (bare check of 2026-11-29;
  owner, 2026-11-29: 「OK」, to carrying it as a Follow-up).
- Settle how an upgrade of Homebrew's `python@3.14` meets the interpreter
  item 6 pins: on 2026-11-29 `brew info --json=v2 python@3.14` read stable
  3.14.10 against the installed 3.14.7, with no alias, so an ordinary
  `brew upgrade` replaces the keg a running `serve` started from, and
  item 5's readings of `asyncio` and `subprocess` were made in 3.14.7
  (owner, 2026-11-29: 「OK」, to carrying it as a Follow-up).
- Settle what closes another lane whose close failed in a landing step's or
  a main follow's `follow_remote` (`closed_by`): the rerun of item 10
  reads only what arrived after the `MAIN_FOLLOWED` the failed run
  recorded, the answer starts `row_material.py` only for the rows printed
  as `row-material: ROW: not removed`, and the sweep that closed such lanes
  again is removed (item 8), so such a lane stays open with no step that
  reaches it (bare check of 2026-11-29; owner, 2026-11-29: 「OK」, to
  carrying it as a Follow-up).


- Rebuild the lane round without the lane outside check (owner, 2026-11-24:
  「1a」): `outside_check.py` and the lane review every third cycle leave the
  round; the writer adds an end-to-end test that runs the Spec's scenario
  through the real commands on a fixture or real repository and
  property-based tests of the invariants the Spec states; the reviewer reads
  the work against the Spec once; a lane is done when the reviewer's verdict
  is ok and the common check passes. Grounds: a week of lane outside checks
  (2026-11-17 to 2026-11-24, 80 findings in five lanes) found four defects
  the owner would meet in normal use, all of a kind an end-to-end run of the
  Spec's scenario catches, while most findings were rare edge cases or work
  the Spec did not ask for, reviewers rejected three, and in two lanes most
  later rounds existed only to fix points earlier fixes had raised.
- Decide when a lane takes in main, which today happens only when landing
  finds a conflict (owner, 2026-11-18: 「todoにしておいて」, lane 171131-1).
- Leave herdr: the Supervisor starts, briefs, checks and closes every worker
  and agent session itself, judging a worker by its process and its report
  rather than a pane's screen, in a form that serves other vendors' agents
  too (owner, 2026-11-12: 「herdrへの依存も無くしたい」, 「t3codeなど他ベンダーでも
  使える汎用的な形が理想だ。だからsupervisorに権限を委譲しようと考えている」;
  2026-11-24: 「bまでやろうか」).
- Remove the README section "Moving from the launchd-run Supervisor"
  (item 13) once the main session has followed it, since it then
  describes a Supervisor that no longer runs.
- Settle which repository an `/adopt NAME` names when the session that
  receives it is not that repository's main session: today, and after
  item 3, that session chooses the repository, nothing checks which session
  received `/adopt`, and an investigation name is distinct only within one
  repository, so a name in use in two repositories could adopt the other
  one's Spec (t-ah-20261119-145124).
- Remove the files the removed controller leaves (item 2):
  `farm-controller.lock`, `farm-controller.requests` and the
  `_dev/farm/controller/<lane>.json` files with their locks that
  lane-leftovers' `closed-lanes` does not remove (it removes those of
  each closed lane it lists, see Non-goals) (owner, 2026-11-24:
  「消すのはfollowupでいいと思います」).
- Reconsider where the Supervisor keeps its state: today
  `harness/supervisor/supervisor.py` `state_directory` defaults to
  `~/.local/state/agent-harness/supervisor` (registry, `control.sock`,
  `inbox/`, `serve.err`), which a Codex session's sandbox can neither write
  nor connect to (owner, 2026-11-25: 「本来.localを常として使っていること自体
  がおかしい気もするんだけどね」, 「残しておいて」).
- Apply the rule of items 4, 7 and 8 to the rest of the harness: a rare
  outcome is not retried, waited out, worked around or swallowed by the
  code, but stops and goes once to the main session, in the rest of the
  Supervisor, the hooks, the round and its workers, and the queue and
  investigation scripts (owner, 2026-11-25: 「稀なケースほどmainが対応する
  べき」, 「細かく作りすぎているだけで大半は使われていない」). Grounds, read
  from the code and the logs on 2026-11-25: the harness handles an unusual
  outcome by itself in 1,056 places, 247 of them refusals that already
  report; of the other 809, from 2026-11-18 to 2026-11-25, 353 would have
  left a trace and left none, 265 leave no trace at all, and 156 ran, most
  of them ordinary paths or the same fault repeated: the Supervisor's 738
  restarts on 2026-11-20 (f-ah-20261120-204823), herdr cleanup rerun about
  57,000 times on 2026-11-24 and 2026-11-25 over 383 round ledgers whose
  workspace no longer exists, and the after-merge close rerun 210 times over
  about 30 lanes on 2026-11-25. Among what ran, a bare check whose findings
  could not be delivered was written only to its `bare.log` (four times).
- Tell the main session once of a sleep, a network return or an API error,
  which every session meets at once, and let it act for all of them (owner,
  2026-11-25: 「どれかがスリープやapierrorなら全セッションでそうだと思う
  ...mainが一括で対応できる事案」): today the Supervisor reconciles every
  session on each return (493 times from 2026-11-20 to 2026-11-25, against
  704 sleeps in `pmset -g log` from 2026-11-18), and each worker's failure
  is classified on its own.
- Make a record id that needs no stepping: `scripts/records.py` `write`
  names a record by its second and moves to the next free second when that
  one is taken (57 times from 2026-11-18 to 2026-11-25), so an id's time can
  differ from when it was written (owner, 2026-11-25: 「そもそも作りが雑すぎる
  ...もっと細かく作るべきかもしれん」).


- Give deleting merged branches, finished worktrees and abandoned lanes on the
  owner's word one command the session can run: such deletions were refused by
  the auto-mode classifier (f-ah-20261109-152407, f-ah-20261110-151923,
  f-ah-20261110-003436, f-ah-20261110-122425; folded into this investigation's
  row and carried as a Follow-up, owner, 2026-11-24: 「OK」).

## Execution notes

Lane 171211-1, one worker round. What was built, where it departs from what the
Spec leaves open, and what was not exercised.

- Built: `harness/farm/home.py` (the repository list, `home_checkout` without the
  environment variable); `scripts/records.py` `_create` writing a record whole;
  `harness/supervisor/store.py` (the registry: `registry`, `steps` and `requests`
  tables, WAL, `synchronous=FULL`, `fullfsync=ON`, `BEGIN IMMEDIATE`);
  `step_launch.py` (the launch that writes a step's exit); `lock_watch.py`;
  `farm.py` (the engine); `start`, `stop`, `answer` and `wait` in `supervisor.py`;
  `adopt.py`, `follow.py` and `workspace.py` as the small commands the steps run;
  `investigate.py adopt` handing the request over; `row_material.py remove --stop`;
  `status_view.py` reading lanes from records and the registry; README, adopt skill and
  infrastructure-monitor prose; the item 14 tests removed (21, each with its
  `EVIDENCE.jsonl` line and a `tests/DELETED.jsonl` line citing d-ah-20261129-173758) and one
  guard added for item 12 with RED/GREEN evidence. `controller.py` and the plist are removed.
- The farm engine runs in its own thread inside `serve`, with its own kqueue and its own
  registry connection, so no step runs in the event loop; notices, queue enrolment and `submit`
  rows go back to the loop with `call_soon_threadsafe`. A lane held is an adoption request row with
  its `lane` set; a lane's state is read from its records.
- Left open by the Spec and decided here: `adopt.py contract` (a step that picks the lane
  name and writes `contracts/LANE.toml`) between the adoption's close-tab and `open-lane`;
  `workspace.py` (the controller's `lane_workspace`, giving the round `HERDR_WORKSPACE_ID`);
  `--config` without `farm_checkout` drives no repository, so isolated checks touch none, while
  its farm thread still serves the request table (`submit` rows and answers; round 15).
- Not exercised: the whole adoption, a round, a landing, PR reads, the lane-review cycle, a
  worker question's delivery and the takeover of an earlier `serve`'s entries were not run end
  to end; only the drop step (a `row_material.py remove --row` entry made, run and removed), the
  answer request (answer recorded), `start`/`stop` and the registry were run on a fixture
  repository, and the existing suites pass (230 tests). The farm's handlers port
  `controller.py`'s logic from its text and are the least checked part.
- Known gaps: no guard tests were added beyond item 12's. A drop recorded while `serve` was down
  is served only for a row whose lane or request the Supervisor holds (item 5); the drop
  directory's names are taken as read at start.
- Round 2 (fixing review): `schedule` starts a turn's first step only when its turn is the oldest
  held in its repository, read again after each launch; a recheck carries the PR read's head; a
  rerun takes a turn of its own and the printed rows' `row_material.py` steps follow it one at a
  time; at start a held lane's drop is served and its close read before its entries are taken
  over; an answer whose handling raised after it was recorded is an ESCALATION; an exception
  outside a piece ends `serve` with exit 1; `lock_watch.py` is started in `main` as soon as
  `serve` holds the lock. The acceptance run's two failing checks fail on main's tree, not on
  this lane's change (f-ah-20261129-195442).
- A fixture made with `scripts/setup_repo.py --hosting local` writes its line in the home
  checkout's `_dev/farm/repositories`, outside this worktree; the line was removed again.
- Round 3 (fixing review): `serve` sends its lock watch SIGTERM only when it ends on SIGTERM or
  SIGINT, so an exception leaves the watch to tell the end; an entry reaped or taken over
  without an exit status is the ESCALATION at once, only its answer reading `step-launch: exit
  N`; a later Supervisor runs a waiting PR read a minute after its own start; a request row
  whose write fails is reported as not handed over (`store.NotHandedOver`), `answer` and
  `investigate.py adopt` exiting 1. The acceptance run's two failing checks still fail outside
  this lane's change (f-ah-20261129-195442): main removed the base's dangling relation
  r-ah-20261129-143327 after the lane's base, and main itself fails
  `check_superseded_citations.py`.
- Round 6 (fixing review): steps run with `HERDR_ENV=1` added to `serve`'s environment, a
  departure from items 5 and 6 that waits on the owner's decision for f-ah-20261129-225150, since
  without it `round.py`, `spawn.py`, `cleanup.py` and `deliver.py` refuse every step. An idea
  row holds no session (f-ah-20261129-233459): `investigate.py adopt` records its process
  ancestry in the request, the Supervisor names a process under an adoption step's launch as the
  session found in that ancestry (`identify`), so `todo_v3.py admit` finds its admitting session,
  and the adoption's refusals and ESCALATIONs before admission reach that session. A launch keeps
  its resolved command line in its entry (the `open-lane` step's included); the next step of an
  exit acted on again after its ESCALATION takes a turn of its own; `wait` tells
  `backup_unavailable` over `control.sock` only, handing over no request.
- Round 17 (fixing review): a round's PR publish (`_spec.py` `publish_ready` -> `integrate.py`
  `_publish_ready` -> `fetch_main`) fetches the selected main while the round runs outside every
  turn, which item 2 both forbids for steps that fetch it and allows for a round's commits; left
  for the owner (f-ah-20261130-131739).
- Round 19 (fixing review), on the owner's cycle-18 choice: a round's PR publish fetches nothing;
  `integrate.py` `publish_ready(..., fetch=False)` reads the selected main from the ref the
  repository already holds (`tracked_main`). Publishing needs nothing from a fresh main: the PR's
  one commit is built on that base, and the `--check-only` that takes a turn trial-merges it
  (`pr_head`) against a freshly fetched main, while a local landing republishes when main moved;
  it needs only that the ref exist, which the adoption's and `open_lane.py`'s fetches leave. An
  adoption whose sender cannot be identified is served, naming no session (`handed_by` no longer
  raises). The open-lane step names every lane branch as `open_lane.py` reads them.
- Round 20 (fixing review): the answer to the round stop of a `round.py` entry without an exit
  status is given to the next round's workers (`brief_answer`), as every other round stop's is.
- Round 26 (fixing review), on the answer to the stop after main 1ac6737eb was merged by hand: a refused
  `todo_v3.py admit` (a failed leak scan among its refusals) makes `adopt.py admit` exit 3 with admit's whole
  output, and the Supervisor ends the adoption with a notice carrying it, as `adopt.py check`'s exit 3 does,
  where item 3 makes a failed step an ESCALATION: a held adoption refuses the `/adopt` typed again once the
  Spec or text is rewritten, and admit takes back its own records. Any other failure of the step stays an
  ESCALATION. The hand merge had also dropped main's worktree-env and prepared-repos changes to
  `scripts/investigate.py` `start` and its Spec rules (f-ah-20261201-225925); they are restored.
- Round 27 (fixing review): `supervisor.py` `process_table` runs `ps` under `LC_ALL=C`, so a Japanese
  locale's four-word `lstart` no longer drops every process started on a day from 10 on and leaves
  `investigate.py adopt`'s caller ancestry empty (round 26 handed item 26:1).
- Round 29 (fixing review): only a refusal `todo_v3.py admit` reports itself (exit 1, no traceback) is
  `adopt.py admit`'s exit 3; an admit that crashes or ends otherwise is exit 1, a failed step and so an
  ESCALATION carrying its output (round 28 handed item 28:1).
- Left for later (owner, cycle 21: compounded-failure edge cases are not fixed in this lane):
  `harness/supervisor/supervisor.py:2697` `send_notice` writes a waiter-route notice through one
  fixed `.tmp` name onto the session's single `.notice` file, so a second notice to one session
  within one waiter poll replaces the first (round 21 handed item 21:1).
