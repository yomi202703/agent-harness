# Check what leaves the machine in the push scripts, and ship no git hooks

## Scope

1. No git hook remains in this tree. The following are removed:
   - all of `scripts/git-hooks/`: `pre-commit`, `post-commit`, `post-merge`,
     `pre-push` and `reference-transaction`;
   - all of `scripts/git-hooks-global/`: `pre-commit`, `post-commit`,
     `pre-push` and `reference-transaction`;
   - `harness/leak-check/hooks/` (`pre-commit`, `post-commit`, `pre-push`);
   - from `scripts/repo_policy.py`:
     - the hook events `pre-commit`, `post-commit`, `pre-push` and
       `reference-transaction`;
     - the actions `install` and `hooks`;
     - what only those use: `ignored_additions` as a commit-time check (its
       test moves into `publication_scan`, item 3), `push_updates`, `main_moves`,
       `local_main_move`, `pruned`, `wiring`, the leak-check hook
       delegation, and `main`'s handling of `GIT_DIR` and of bare
       repositories for hooks;
   - the settings that only the removed hooks read:
     - `agent-harness.localPR`, which `harness/farm/integrate.py`
       `fast_forward_main` passes;
     - `agent-harness.initialSetup`, which `scripts/setup_repo.py` passes to
       its initial commit;
     - `agent-harness.installRoot` and `agent-harness.mainBranch`, which
       `install` wrote.

     The code stops reading and writing these. The values already stored
     stay: `installRoot` and `mainBranch` are in the local config of
     agent-harness, TDF, MSprimary and fainas, and nothing reads them after
     this work. `localPR` and `initialSetup` are passed with `-c` for one
     command and stored nowhere (read 2026-11-28).

   `repo_policy.py`'s module docstring states what remains. Nothing then
   refuses:
   - a move of local main that is not a checked local PR merge or a
     fast-forward to the remote's main;
   - a push that deletes, rewinds or adds a new root to remote main, when it
     names the remote's URL, clears the `pushurl` for the command as the
     scripts do (item 4), or comes from a repository whose remote has no
     `pushurl` set. A plain push to a remote with the `pushurl` of item 4
     fails whatever it would do to main.

     This is what nothing in this tree refuses. On Bitbucket, TDF's and
     MSprimary's own branch restrictions refuse a delete or a force push to
     `main` (Preconditions).

   Nor does anything refuse, at commit time, a commit that:
   - adds a path the common ignore block matches (the scan before a push
     refuses it instead, item 3);
   - carries an author email that is not noreply;
   - holds the owner's home path.

   Nothing rewrites such paths at commit time either:
   `harness/leak-check/relativize.py`'s
   `stage` and `restage` are removed. `relativize_text` stays, since
   `scripts/todo_v3.py` `relativize_own_home` and `scripts/investigate.py`
   use it. `harness/leak-check/leak_scan.sh` stays a scanner run by hand or
   by a script. Its `install` keeps only the global denylist initialisation,
   and `doctor` no longer reads hook wiring. Removing the wiring part of
   `install` also removes the overwrite of whatever directory
   `git rev-parse --git-path hooks` names (failures f-ah-20261127-023214,
   f-ah-20261127-023445).

2. The branch `harness/farm/integrate.py` pushes for a lane, in
   `_publish_ready`, holds one commit. Its parent is the main commit the lane
   is judged against (`base` there). For a hosted service `base` is the
   remote's main: `fetch_main` returns `repo_policy.selected_main`, which
   fetches `refs/heads/MAIN` into `refs/remotes/REMOTE/MAIN` and resolves
   that ref, not local main. So the remote already holds `base`, and the
   push carries only the one commit, whatever local main holds. Its tree is the tree of the record
   commit merged with `base`, which `build_candidate(repo, lane, base,
   pr_head)` already returns as the first element of `combined`.
   - It is not the record commit's own tree. A lane need not hold current
     main: `gather_issues` judges it from where it last joined main. Over a
     lane that forked from an older main, the record commit's tree lacks
     main's later changes, and a commit with that tree on `base` would undo
     them.
   - On a local service, `LocalGit` records as the PR's candidate the merge
     of `base` and that one commit. `build_candidate` always writes it with
     two parents, `base` and that commit, so it is a merge commit even
     though that commit's parent is `base`. Local main then holds that
     commit as a second parent, as hosted main does. And `merge_pr` fast-forwards local main
     to it only while local main is still `base`, as it does today. When
     local main has moved, `merge_pr` refuses ("needs merge checks against
     current main"), and the next publish builds the one commit again on the
     new `base`.
   - The lane's own commits are neither pushed nor merged into main, on hosted
     and local services alike.
   - `publication_scan` runs on that one commit before the push, as it does
     today.
   - Publishing the lane again, after a further lane commit, replaces the
     pushed commit with the new one. This is the
     `--force-with-lease=refs/heads/lane/LANE:LEASE` push `_publish_ready`
     already makes, the lease being the PR head last pushed. That this
     force push of a work branch runs without the owner is today's,
     unchanged by this work. Only the command gains the cleared `pushurl` of
     item 4.
   - The commit's message is the lane PR's title, a blank line, and its body:
     `pr_title(lane, contract)` and `pr_body(...)` as `_publish_ready` builds
     them. The commit is written with `git commit-tree`, as `build_candidate`
     writes its merge commit, with no editor.
     - `commit-tree` keeps the message as given. With
       `commit.cleanup=strip` set, a message holding `## What` and
       `# heading one` lines came out with both lines in place (checked
       2026-11-27).
     - The body's `## ` heading lines therefore stay in the message that is
       pushed and scanned.
   - The message's text comes from these sources, with the home directory
     written as `~/` (`_shared_pr_record`):
     - the title: the Spec's file stem and the lane id;
     - the body: the row id and Spec path, the reviewer's verdicts, and the
       acceptance and checks records;
     - the round record's open items, under `## Left out`.

     A further lane commit starts a new round, whose record and therefore
     body replace these. So a leak the scan finds in the body is fixed the
     same way as one in the tree. Today that body reaches the host through
     its API, and no scan reads it.
     - Some of the body is written by the harness, not changed by a lane
       commit: the row id, the Spec path, the verdict words, and the
       acceptance record's command, commit, exit, output path and failed
       tests. A round record, for one, holds the acceptance command
       `python3 …/scripts/todo_v3.py acceptance --row ROW` with the home
       directory written as `~/`.
     - That text holds names, fixed words, numbers and a commit id.
       Publishing requires a passing acceptance, so the failed tests are none
       and the exit is 0. The verdict words come from a fixed set (`ok`). The
       acceptance commit is the hex id of the commit judged, which a further
       lane commit changes. The rest is the row id, lane id, Spec path,
       paths under `_dev/farm/rounds/LANE`, and the acceptance command,
       whose script path the harness writes from its install location.
     - A hit in the row id, lane id, Spec path, those paths or the
       acceptance command is therefore a
       hit in a name the lane cannot change, since the contract that names the row and the Spec is
       anchored by its hash. No lane commit clears it (Non-goals).
     - The row id and the Spec path are in the lane's tree as well, which
       today's push already sends and scans, so a hit on either blocks
       today too.
   - The title and body that `_publish_ready` sends through the host's API
     (`open_pr`, `update_pr`) are the same two strings the message is built
     from. That call comes only after the scan has passed and the push has
     succeeded, in that order, as `_publish_ready` orders them today.
   - When the PR is merged by a merge commit, main keeps that commit, as
     scanned, as the merge commit's second parent. A squash or rebase merge,
     which the owner can pick on the service, leaves main the commit's
     changes, applied to main as it then stands, but not the commit itself
     (see below). The scripts' own merges use a merge
     commit: GitHub through
     `merge_method=merge` with the PR head's `sha`, Bitbucket through
     `merge_strategy=merge_commit` (`integrate.py`). When main has moved past
     `base` by then, the merge commit joins the two, and the lane commit is
     unchanged. A hosted PR is merged as today: by the owner on the service,
     or by `finish_merged` for a yolo row. Neither re-judges against a main
     that has moved past `base`, and this work adds no such check.
   - The commit's author and committer are git's configured identity, as for
     the record commit `record_commit` writes today. In agent-harness, TDF
     and MSprimary, the configured `user.email` is a noreply address
     (checked 2026-11-27). GitHub's block on pushes that expose a private
     email therefore does not apply to it.
     - No fixed author is given to the commit.
     - In a repository whose configured email is a private one on a GitHub
       account that has the block on, GitHub refuses the push. The publish
       then fails with GitHub's message.
     - The record commit pushed today is that push's most recent commit
       too, so this is as it is today.
   - A blob that a lane commit added and a later lane commit removed is
     therefore not in what is pushed or scanned.
   - Since main never holds the lane's own commits, a landed lane is known by
     its PR's state on the configured service, not by ancestry. Today
     `harness/farm/close_lane.py` `delete_lane_branch` deletes a landed lane's
     branch only when `rev-list TARGET..lane/LANE` counts nothing and
     `git branch -d` agrees. Otherwise it reports "branch kept", and
     `row_material.remove_completed_lane` then keeps the lane's runtime and
     PR journal ("after-merge close kept the worktree or branch").
     - A lane has landed when the PR its journal (`integrate.pr_journal`)
       names by `number` reads as `merged` through
       `hosting(repo, config).read_pr`, that PR's number, destination and
       source are those `pr_identity` requires, and either its head is the
       journal's `pr_head` (`head_matches`) or main holds that `pr_head` by
       ancestry (`is_landed(repo, main, pr_head)`, the test hosted lanes
       use today). This covers GitHub, Bitbucket and the local service
       alike.
       - `pr_identity` already requires that the PR's destination repository
         and branch are the configured repository and main, and that its
         source is `lane/LANE` in that repository. A PR retargeted to
         another branch and merged there does not pass.
       - A PR whose head the service moved by merging main into it, as
         GitHub's "Update branch" (its merge form) and Bitbucket's merge
         sync do, and that the owner then merged by a merge commit, passes
         through the ancestry test: main holds the moved head, and
         `pr_head` beneath it, as today.
       - It does not pass when the head was moved by a rebase (GitHub's
         "Update with rebase", Bitbucket's rebase sync), which leaves
         `pr_head` beneath nothing main holds, nor when the PR was merged by
         squash or rebase. Its removal then stays pending, reported as
         "branch kept"; today's ancestry test does not pass for it either.
         Main then holds a rewritten copy of the scanned commit, not the
         commit itself. `finish_merged` still refuses to merge such a PR
         itself, through the full `pr_identity` ("The PR head must be the
         record commit the farm prepared"). The next publish's
         `--force-with-lease` against the last pushed head fails then, as it
         does today.
       - Whether a later round can be published after the PR merged depends
         on whether the service keeps the PR's source branch:
         - agent-harness on GitHub deletes it: the repository's
           `delete_branch_on_merge` is `true` (read 2026-11-28). The later
           round's push, `--force-with-lease` against the journal's
           `pr_head`, then meets no remote branch and is refused, so the
           journal keeps the merged `pr_head`. The lane has landed by the
           test above, and its local branch, which has moved past `judged`,
           is kept and reported as "branch kept" on each `follow_remote`
           call, as a lane with commits past its merge is today. The owner
           decides what becomes of those commits, through `--abandon` or a
           new lane.
         - On Bitbucket the source branch stays unless the owner's merge
           closes it: `integrate.py` sends no `close_source_branch`, and
           TDF's last five merged PRs read `close_source_branch: false`
           (read 2026-11-28). A merge that closes it, by the dialog's "Close
           source branch" or a repository default, goes as on GitHub.
         - Nor does `follow_remote` delete it first. `remove_completed_lane`
           reaches `pr_material(..., landed=True)` only once the lane's
           worktree and local branch are both gone, and a lane whose branch
           has moved past `judged` keeps both ("after-merge close kept the
           worktree or branch"). Where the branch stays, the later round is
           published as follows.
       - A PR merged at an earlier published commit, before a later round
         was published, does not pass. The journal's `pr_head` is then the
         later commit. What follows is what `_publish_ready` does today:
         - `open_prs` lists only open PRs on both services (GitHub
           `state=open`; Bitbucket `state OPEN`, with each PR's state read
           again). So the later round's publish finds no PR, opens a new
           one with the later commit as its head, and `save_ready_pr`
           records its `number`. The lane has landed when that PR merges,
           and stays pending while it is open.
         - If the earlier PR merges after `open_prs` read it but before the
           push, the read-back of that PR never shows the pushed head, and
           `pr_identity` raises after the journal already holds the later
           `pr_head` with the earlier `number`. The publish fails, and the
           next publish opens a new PR as above. On GitHub the merge has
           deleted the branch, so the push is refused instead, as above.
         - Hosted lanes today are in the same place: `is_landed(repo,
           main, pr_head)` with the later commit does not hold either.
       - GitHub's `read_pr` gives `merged` from the PR's `merged` field;
       - Bitbucket's from the state `MERGED`;
       - `LocalGit`'s from its journal.
     - For a PR whose head is still `pr_head`, the test holds whatever merge
       strategy the owner picks on the service, squash and rebase included,
       since it reads the PR's merged state and head, not main. With those,
       main holds the published commit's changes, applied to main as it
       then stands, but not the commit itself. Only a PR whose head the
       service moved needs a merge commit to pass, through the ancestry
       test above.
       - Bitbucket lets an administrator choose only the default strategy in
         the merge dialog, not restrict the strategies offered (Atlassian,
         "Pull request and merge settings").
       - TDF's and MSprimary's default is `merge_commit` (read 2026-11-27).
     - `delete_lane_branch` also deletes `lane/LANE` when the lane has landed
       by that test. The deletion is
       `git update-ref --no-deref -d refs/heads/lane/LANE`, with the journal's
       `judged` head as the expected value, as the abandoned-lane path in the
       same function already deletes.
     - A branch that has moved past `judged` is kept and reported as today.
     - `close_lane.py` `worktree_issues` refuses today to remove a worktree
       whose `HEAD` holds commits the target lacks ("removing the worktree
       abandons them"). With main never holding a lane's own commits, every
       landed lane's close would be refused there. For a lane that has
       landed by that test, it counts as unlanded only the commits past the
       journal's `judged` head (`rev-list --count JUDGED..HEAD`), so a
       worktree at `judged` is removed and one past it is refused as
       today.
     - Lane branches that main holds by ancestry, such as those landed before
       this work, are deleted through `git branch -d` as today.
     - The lane's own commits then leave this machine's refs too, and nothing
       keeps them.
     - `harness/farm/row_material.py` `pr_material` deletes the remote
       `lane/LANE` of a landed lane by the same test. Today it deletes it
       only when local main holds the remote tip by ancestry, and otherwise
       keeps it ("tip is outside local main"), so a lane merged by squash or
       rebase on Bitbucket, where the source branch stays, would stay
       pending on every call. Instead it deletes the branch when the remote
       tip is the journal's `pr_head`, or when main holds that `pr_head` by
       ancestry, with that tip as the lease, as today. Any other tip is kept
       and reported as today. On GitHub the merge has already deleted the
       branch (`delete_branch_on_merge`), and `pr_material` finds it gone,
       as today.
     - `integrate.check_candidate` answers that a lane has already landed
       (`already_landed`) by that test only for the head the journal names as
       `judged`, as well as when main holds the head being judged. A lane
       head past `judged` is judged as today.
     - `_publish_ready` stops when that answer is `already_landed`. Today
       `already_landed` returns `EXIT_READY`, the code of a lane ready to
       publish, so `_publish_ready` goes on: it builds a new commit, pushes
       it to the merged PR's branch, finds no open PR there and opens a new
       one. This happens when the owner merges the PR while a round of the
       same judged head is still running. Instead, `_publish_ready` prints
       `already_landed`'s message and returns the PR journal entry as it
       stands, building, scanning and pushing nothing, and `follow_remote`
       removes the lane as for any landed lane.
     - Each publish builds its one commit again with `git commit-tree`, so
       a publish retried at the same judged head gets a new commit id, as
       `record_commit` does today. Its dates and the close record's time
       (`record_commit`'s `registry.close(tree, lane, _now())`) are those of
       the build. So when a push succeeded but the `save_pr_journal` call
       after it failed, the journal keeps the earlier `pr_head` as the
       lease, and each later publish's push is refused and reported until
       the owner deals with the lane by hand. Checked on 2026-11-28 against a scratch bare remote: a
       `--force-with-lease` push with a stale lease succeeded, printing
       "Everything up-to-date", only when the commit pushed was the one the
       remote already held; a new id does not meet that.
     - `integrate.pending_landed_lanes` uses that test for every service. For
       hosted services it read `is_landed(repo, main, pr_head)` until now.
       - It is given the lanes whose close record main holds
         (`committed_closed`). It reads the PR only of those whose PR
         journal is still present, as it does for the local service today.
         A journal goes once its lane's removal is complete. So each
         `follow_remote` call reads one PR per landed lane whose removal is
         still pending.
       - The answer is not kept between calls. A lane whose removal stays
         pending, such as one whose branch moved past `judged`, is read
         again on each call, and reported again as "branch kept".
       - The controller calls `follow_remote` once per pass (`follow_main`
         at the start of `pass_once`). Passes run on request, through
         `_trigger_controller` and the request files they leave, not on a
         timer.
       - `follow_remote` finds landed lanes for a retried removal through
         it. Its `for-each-ref --merged` list keeps finding only branches
         main holds by ancestry.
       - The close record reaches main with the PR itself: `record_commit`
         writes it (`registry.close(tree, lane, ...)`) into the record
         commit's tree, and the published commit's tree, that tree merged
         with `base`, holds it as well. So when the owner
         merges a hosted lane's PR on the service, by any strategy, main
         holds the lane's close record after the next fetch, and the lane
         is among `committed_closed`. Nothing else has to notice the merge.
     - A `read_pr` that fails raises the host's error (`GhError`, or
       `BitbucketError`, which derives from it, both `ValueError`). It is
       handled as each place handles that error today.
       - In `pending_landed_lanes`, it is confined to that lane. The lane is
         not yielded, so its removal stays pending. The error, naming the
         lane, is added to `follow_remote`'s problems. The other lanes, the
         material removal and `record_followed` go on.
       - In `check_candidate`, it ends the call, and the caller reports it as
         it reports the call's other errors.
       - In `delete_lane_branch`, the branch is kept and reported as
         "branch kept" with the error, as other unreadable states are.
       - Nothing retries the read within the call. The next
         `follow_remote` call reads it again.

3. `scripts/open_pr.py` `open_pr` and `scripts/land_records.py`
   `merge_branch` call `repo_policy.publication_scan` on the head they push,
   before the push. Today they rely on the pre-push hook. The comment above
   each push ("The pre-push hook runs the leak scan on what is pushed") is
   removed with it.
   - Given that head, `publication_scan` reads every commit reachable from it
     that no ref of the configured remote holds, with those commits' blobs,
     deleted ones included, their messages and their author and committer
     identities, as it reads them today. It leaves out the pusher's own
     configured identity and the identities the remote's refs already hold.
     - Counting only the configured remote's refs, not every remote's, is
       today's code (`publication_scan`'s docstring), and this work does not
       change it.
   - `publication_scan` also refuses a scanned commit that adds a path the
     common ignore block (`harness/global/gitignore.common`) matches.
     - The match is the one `ignored_additions` makes today: against that
       block alone (`--exclude-from`), not the repository's own
       `.gitignore`.
     - The paths are those the commit adds: present in the commit and in
       none of its parents. For the lane's one commit that is against
       `base`. For a merge commit, a path that either parent already holds
       is not added, so what a merge brings in from main is not counted. Today the block holds `/.env`,
       `/.env.*` (except `/.env.example`), `/.secrets`, `/data/` and
       `/_dev/explore/`, among others.
     - The refusal names each path. For a lane, a further lane commit that
       removes the path fixes it, as for a leak in content (item 2). For
       `open_pr.py` and `land_records.py`, the branch is made again from
       the remote's main, as below.
     - A commit with no parent adds every path it holds. When the remote
       holds no ref, as for a first push from a hosted repository being set
       up, the scan reads all of local history, and a path an earlier
       commit added is refused there as in any other commit. Making the
       branch again from main does not clear it when main holds that
       commit (Non-goals).
     - `setup_repo.py` writes the common block at the head of the
       repository's `.gitignore` before it commits, and `setup_files` lists
       the setup files through `git status`, which leaves out what git
       ignores. So a setup file matches the block only where a later line
       of the repository's own `.gitignore` re-includes it (a `!` pattern,
       such as one for `.env`). The setup PR's scan then refuses that path
       as any other.
     - `agent-harness.initialSetup` exempted only the initial commit setup
       makes for the local service (`local and not has_commit` in
       `land_setup`) from the main-move check. A local service pushes
       nothing, so that commit is neither pushed nor scanned. A hosted
       setup starts its branch from an existing main and makes no initial
       commit; its first push is the case above.
   - A failed scan stops the push.
   - The PR's title and body, which these scripts send through the host's
     API and no scan reads today, are scanned as well.
     - Each script writes the title, a blank line and the body to one file
       in a temporary directory outside the repository, as
       `publication_scan` already writes what it scans
       (`tempfile.TemporaryDirectory`). The directory goes when the scan
       ends, so nothing is left in the repository, whichever repository
       `land_records.py` or `setup_repo.py` runs in and whatever its
       `.gitignore` holds. The session's body file
       `_dev/explore/pr/<branch>.md` is left as it is.
     - The scanner is the one `publication_scan` runs,
       `repo_policy.INSTALL / 'harness/leak-check/leak_scan.sh'`, given
       that file's path, with the repository as its working directory, so
       that repository's denylist applies. A hit stops the script before
       the push and before any host call.
     - `leak_scan.sh` given a file path reads that file whether or not it
       is in the repository or ignored there. Checked on 2026-11-28 from
       this repository: a file outside it, in a scratch directory, and a
       file at `_dev/explore/pr/x.scan.md`, which `.gitignore`'s
       `/_dev/explore/` matches, each holding a token of the `ghp_` form,
       were each reported under `[SECRET]`, the `[SCAN-SET]` line counting
       one file listed and one read, and the scan exited 1.
     - The texts are:
       - `open_pr.py`'s: the branch name and the session's body file;
       - `land_records.py`'s: "Land records from BRANCH" and the commit
         subjects `records_body` lists;
       - the setup PR's, which `setup_repo.py` passes to `merge_branch`:
         its title and `pr_body`'s list of setup files.
     - A local service sends nothing to a host, and nothing is scanned
       there.
   - `scripts/setup_repo.py` pushes only through `land_records.merge_branch`
     (`land_setup`). The `## Check` line its `pr_body` writes for a hosted
     setup PR ("The pre-push hook ran the leak scan on what was pushed.")
     names `repo_policy.publication_scan` instead.
   - A further commit on the same branch does not clear the failure. The scan
     still reads the earlier commit that holds the leak.
     - For `open_pr.py` and `land_records.py` the fix is a new branch from
       the remote's main (`refs/remotes/REMOTE/MAIN` after a fetch) that
       holds the corrected content. These branches are made by the session,
       not by the scripts, from whatever it starts them on (Non-goals). With the
       reference-transaction hook gone, local main can hold commits the
       remote's main lacks (item 1). A branch made from local main then
       carries them, and the scan reads them as the branch's own; a branch
       made again from local main would carry them again. The scripts do
       not check where a branch started.
     - A setup PR's branch is made by `setup_repo.py` itself: each run
       switches to local main and starts a new `setup/<time>-<pid>` branch
       from it (`land_setup`), so a later run starts from main again
       (Non-goals).
   - Both scripts push the commit id they scanned, `<head>:refs/heads/<branch>`
     (`open_pr.py` `open_pr`, `land_records.py` `merge_branch`), as they do
     today, so a branch that moves after the scan does not change what is
     pushed.
   - The scan reads only commits that no tracking ref of the remote holds,
     and git moves the tracking ref on these scripts' pushes through the
     remote's fetch refspec (item 4). Under the refspec
     `+refs/heads/*:refs/remotes/<remote>/*`, none of the commits it
     refuses has been pushed by these scripts. Every repository set up
     today has it, and so does every repository Follow-ups names but one:
     `~/.codex/vendor_imports/skills` fetches only
     `+refs/heads/main:refs/remotes/origin/main`, a partial clone
     (checked 2026-11-28). Under a narrower one, such
     as a single-branch clone's, a pushed branch gets no tracking ref, and
     a later scan reads its pushed commits again (Non-goals). A
     commit pushed by hand to the URL leaves the tracking refs where they
     were, so it can be read and refused again, for example after the
     denylist gains a word. A new branch then does not take back what is
     already on the host (Non-goals).

4. A plain `git push` to the remote of a repository that `setup_repo.py` sets
   up from then on fails, whichever agent CLI or person runs it, through
   git's own configuration and not a hook.
   - `scripts/setup_repo.py` sets `remote.<name>.pushurl` to
     `/dev/null/push-only-through-the-pr-scripts` for every remote the
     repository has when it runs, the configured one (`remote` in
     `.agent-harness.json`) among them.
   - It replaces every `pushurl` the remote already has
     (`git config --replace-all`), so the scripts' pushes go to the remote's
     `url` even where an earlier `pushurl` named another address. No
     repository set up today has a `pushurl` (agent-harness, TDF, MSprimary;
     fainas has no remote; checked 2026-11-27). Nor does any repository
     Follow-ups names to be set up (`~/dotfiles`, `~/harness/xlsx-jsf`,
     `~/Projects/ivy`, `~/Projects/lifeplan`,
     `~/Projects/lab_akatsuki_pipeline`), nor any of the outside clones
     Follow-ups names that is a repository (`~/.codex/vendor_imports/skills`,
     `~/.codex/.tmp/marketplaces/claude-plugins-official` and
     `~/Documents/Codex/2026-10-23/git-github-com-tsxk1san-car-damage/car-damage-analysis`),
     and the global
     configuration holds no `pushurl` or `pushInsteadOf` (checked
     2026-11-28). Setup neither
     keeps an earlier `pushurl` nor refuses a remote that has one: a clone
     set up later whose `pushurl` named another address, such as an SSH
     push address beside an HTTPS fetch one, pushes to its `url` from then
     on.
   - Git reads that value as a local path. Nothing can exist under
     `/dev/null`, which is not a directory, so no push can reach it. A
     relative value would not do: with `pushurl` set to
     `push-only-through-the-pr-scripts` and a bare repository of that name
     in the working directory, `git push origin` succeeded into it.
   - The scripts that push still name the remote, and clear its `pushurl`
     for that one command: `git -c remote.<remote>.pushurl= push <remote> ...`.
     They are `scripts/open_pr.py`, `scripts/land_records.py`,
     `harness/farm/integrate.py` (`_publish_ready`) and
     `harness/farm/row_material.py` (the branch deletion).
     `--force-with-lease` keeps the explicit expected value it carries today.
     - Git's documentation of `remote.<name>.pushurl`: "Setting this key to
       the empty string clears the list of urls, allowing you to override
       earlier config." With no `pushurl` left, git pushes to the remote's
       `url`, as it did before setup set the `pushurl`.
     - No git version is checked (Preconditions). The one git on this machine is
       `/usr/bin/git`, git 2.50.1 (Apple Git-155), whose own manual
       (`git-config`) documents that reset. A git without it would add the
       empty value to the list instead, which keeps the `/dev/null` value,
       so the push would fail with git's error rather than go elsewhere.
     - The rest of a push to the remote's name stays as it is today. Git
       moves the remote-tracking ref through the remote's fetch refspec,
       and removes it for a deletion. It applies `url.<base>.insteadOf` and
       the remote's own settings, and it pushes to every `url`. The scripts
       add no step after the push, and `publication_scan`, which leaves out
       what `--remotes=REMOTE` holds, reads the tracking refs as today.
   - Checked with git 2.50.1 against a scratch bare remote, with the
     `pushurl` of this item:
     - on 2026-11-27, `git push origin` failed with
       `fatal: '/dev/null/push-only-through-the-pr-scripts' does not appear to be a git repository`,
       and `git fetch origin` still fetched;
     - on 2026-11-28, `git push origin lane/x` failed again, while
       `git -c remote.origin.pushurl= push origin HEAD:refs/heads/lane/x`
       succeeded: the remote's `lane/x` and `refs/remotes/origin/lane/x`
       both held the pushed commit;
     - `git -c remote.origin.pushurl= push origin :refs/heads/lane/x` then
       deleted the branch and removed `refs/remotes/origin/lane/x`.

     A commit already pushed is then left out of a later scan, as today.
   - Nothing else in these scripts relies on the tracking refs after a push:
     - `_publish_ready` reads the pushed branch back with `ls-remote`;
     - the fetch in `follow_remote` refreshes main;
     - PRs are opened and found through the hosts' APIs, naming the branch,
       not through `gh pr create`. On GitHub, `repos/OWNER/NAME/pulls` is
       listed with `head=OWNER:BRANCH` and created with `head=BRANCH`
       (`integrate.py` `GitHub`). On Bitbucket, `pullrequests` is filtered
       and created by `source.branch.name`.
   - Those scripts refuse a repository without `.agent-harness.json`
     (`repo_policy.settings(root, required=True)`). They publish from a
     repository only after `setup_repo.py` has set it up, the setup the
     global instructions already require.
   - The `git-gate` entry in `harness/config/hooks.toml` is removed. With no
     hook left to keep on, it has no rule left.
     - `harness/hooks/git_gate.py` itself stays in this work, reduced to a
       script that exits 0 on every call. Unchanged, its `hooks-absent` rule
       would refuse every commit and push issued through Claude's Bash once
       the hooks are gone. That rule refuses a work tree whose `pre-commit`
       or `pre-push` is missing or is not a leak-check hook.
       Only Claude calls it: its `hooks.toml` entry has `codex_events = []`,
       and of `~/.codex/hooks.json`, `~/.codex/config.toml`, `~/.config`,
       `~/.pi` and `~/.gemini`, no file names `git_gate` (searched
       2026-11-28); `~/.claude/settings.json` does.
       `~/.claude/settings.json` calls it by its path in the installed
       checkout (`render_harness.py` `hook_invocation` writes
       `context.repo / spec["script"]`), with the matcher `Bash`. A missing
       script makes `python3` exit 2, which Claude Code treats as a refusal.
       If the file went with this landing, every Bash call in every Claude
       session would be refused until an install rewrote the settings.
     - A running session picks up that rewrite: "Claude Code watches your
       settings files and reloads them when they change, so it applies most
       edits to the running session without a restart, including edits to
       `permissions`, `hooks`, ..." (Claude Code settings, "When edits take
       effect"). So the file can go once the settings no longer name it
       (Follow-ups).
     - `follow_remote` cannot run that install at this landing: the landing
       runs the `integrate.py` from before it.

5. `scripts/harnessctl.py sync push`, a plain `git push` of the current
   branch outside the PR workflow, is removed. `sync status` and `sync pull`
   stay.

6. agent-harness's render, always-loaded, roles and skills checks no longer
   run at commit. `scripts/check.py`, the common check that judges a lane,
   already runs each of them (`render_harness.py --check`,
   `skillctl.py validate --all`, `check_always_loaded.py`,
   `check_doc_roles.py`).

7. `integrate.follow_remote` takes over what `scripts/git-hooks/post-merge`
   did. It runs the install when it is run in the installed agent-harness
   tree and local main there holds commits past the commit it last followed
   (`MAIN_FOLLOWED`, read by `followed_base`). The command is
   `scripts/harnessctl.py --machine PROFILE install --replace --retire-legacy`.
   - PROFILE is `AGENT_HARNESS_MACHINE` in `follow_remote`'s own
     environment, or `mac-main` when it is unset or empty, as `post-merge`
     read it from the environment git ran it in. Nothing on this machine
     sets the variable: no code in this tree, no zsh startup file, no
     LaunchAgent, not launchd's environment and not the running `herdr`
     server (read 2026-11-28). So every caller installs `mac-main`, as
     `post-merge` did.
   - The installed tree is the checkout `harnessctl` installs from, on
     `main`. `follow_remote` takes `repo` to be that tree when its top level
     is the tree holding `integrate.py` itself
     (`Path(__file__).resolve().parents[2]`) and its `HEAD` is
     `refs/heads/main`. `post-merge` made the same test with its own
     location. It needs no setting, so `agent-harness.installRoot` goes
     (item 1).
     - TDF and MSprimary run `integrate.py` from agent-harness, so their top
       level differs.
     - A lane worktree holding its own `integrate.py` is not on `main`.
   - The condition covers every way local main moves forward:
     `follow_remote`'s own fast-forward, a local PR merge through
     `fast_forward_main`, and a hand-run `git pull`. A move after which
     local main holds no commit past the followed one, such as a rewind by
     `git reset`, runs no install. `post-merge`, which git runs only after a
     merge, ran none for it either.
   - The install runs at the next `follow_remote` call, not when main moves.
     `post-merge` ran at the merge itself. The callers are the controller's
     `follow_main`, `scripts/open_pr.py`, `scripts/land_records.py` and
     `integrate.py`'s landing. Until one of them runs, the harness installed
     before the move stays in place.
   - The controller loads `integrate.py` from the file on each `follow_main`
     (`controller.py`), so a running controller uses the landed code.
   - The landing of this work is followed by the `integrate.py` from before
     it, which records the new main in `MAIN_FOLLOWED` and runs no install.
     The first install that this item runs therefore comes after local main
     next moves past that landing. Until then:
     - the global `core.hooksPath` names a missing directory (item 8);
     - `~/.claude/settings.json` still calls the `git_gate.py` that exits
       0 (item 4).
   - Only that landing's own process runs the old code. Each later
     `follow_remote` call loads the landed `integrate.py`, and
     `remove_closed` runs `close_lane.py` from its file
     (`HERE / "close_lane.py"`). So a lane closed after the landing meets the
     new test at once. The lane of this work is itself published and landed
     by the old code, as the lane's own commits, so main holds its branch by
     ancestry and `git branch -d` removes it as today.
   - The test compares, with local main after the call's own fast-forward,
     the `old` that `follow_remote` already takes at its start:
     `followed_base(repo) or main_head(repo)`. With no recorded commit, as
     on a fresh machine, `old` is local main before the fast-forward, and
     the install runs when the fast-forward moved it. The install runs before
     `record_followed`.
   - `record_followed` still records the new main when the install fails,
     and the failure is returned among `follow_remote`'s problems. This is
     how `post-merge` treated a failed install: it reported it ("run it by
     hand") and did not retry. Nothing retries it here either. The next
     install runs when local main next moves, or when the owner runs it by
     hand. The Follow-up that removes `git_gate.py` waits on
     `~/.claude/settings.json` no longer naming it, which a skipped install
     leaves as it was.
     - Each caller handles that problem as it handles `follow_remote`'s other
       problems today, and none stops a later publish:
       - `finish_merged` prints it and exits `EXIT_UNCLOSED`;
       - `open_pr.py` and `land_records.py` return it as
         `main_not_followed`. Each calls `follow_remote` only after its
         push and merge (`land_records.py` `land`, `open_pr.py` `merge_pr`).
         `open_pr.py open` does not call it at all. So no failed install
         stops a push;
       - the controller's `follow_main` logs it.
   - Two callers can reach the install at once, each having read the same
     `followed_base`. `harnessctl.py` holds `mutation_lock`
     (`scripts/mutation_guard.py`) over `install`, so the two runs never
     overlap.
     - The second waits up to 10 seconds for the lock, then fails with
       "agent-harness mutation lock is busy".
     - That failure comes back as a failed install, as above.
     - The first run's install stands.
     - A busy lock counts as a failed install even so. Its holder may be
       another mutation, such as `skillctl.py`, and not that install. So a
       landing that loses the lock to a concurrent install still exits
       `EXIT_UNCLOSED`.
     - No caller of `follow_remote` holds `mutation_lock` itself. Only
       `scripts/harnessctl.py` and `scripts/skillctl.py` take it, and
       `harness/farm/row_material.py` imports only `atomic_write_json` from
       `mutation_guard.py`.

8. `scripts/harnessctl.py install` no longer points the global
   `core.hooksPath` anywhere, and `scripts/global_hooks.py` is removed.
   - Today `_install_global_hooks` sets the global `core.hooksPath` to the
     installed tree's `scripts/git-hooks-global` whenever it finds it unset,
     and accepts the copy `global_hooks.py` made. It is removed.
   - Instead, `install` unsets the global `core.hooksPath` when it names
     either of those two directories. The copy is
     `~/.local/share/agent-harness/git-hooks-global`, or
     `AGENT_HARNESS_GLOBAL_HOOKS` when set.
     - "Names" is the test `_install_global_hooks` makes today, for an
       absolute value or one starting with `~`: the value, expanded with
       `os.path.expanduser` and resolved, equals either directory
       resolved. A relative value is foreign whatever the directory
       `install` runs in, and is left as it is.
     - The stored value today is the absolute path of the main checkout's
       `scripts/git-hooks-global`, as `_install_global_hooks` writes
       `str(desired)`.
   - `install` then removes the copy whenever it exists, whatever the global
     `core.hooksPath` names. `global_hooks.py install` already removes and
     rewrites that same directory on each run.
   - Today, `git config --global --show-origin --get-all core.hooksPath`
     prints `~/.gitconfig` naming the main checkout's
     `scripts/git-hooks-global` (read 2026-11-27, after 17:05). Until the
     landing, that directory holds the current hooks. With the landing it
     goes, and the setting names a missing directory. The copy, installed
     2026-11-09 and holding only `pre-commit` and `pre-push`, is not named
     by any setting and stays unused until the install removes it.
   - `scripts/setup_repo.py` no longer runs `repo_policy.py install`.
   - A local `core.hooksPath` that still names the removed
     `scripts/git-hooks` is left as it is: with git 2.50.1, a commit in a
     repository whose `core.hooksPath` names a missing directory runs no hook
     and succeeds (checked 2026-11-27). The repositories outside scratch
     directories that hold one are agent-harness, TDF, MSprimary and fainas.
     In each it is the absolute path of the main checkout's
     `scripts/git-hooks` (`~/harness/agent-harness/scripts/git-hooks`,
     expanded), in
     `.git/config` with no worktree configuration. So their linked
     worktrees, lane worktrees forked before the landing among them, name
     the main checkout's directory too, and not a copy of their own.
   - Until the landing, a commit in the lane that does this work still runs
     those hooks from the main checkout. Each hook finds `repo_policy.py`
     beside itself, through `$(dirname "$0")/../..`, so it runs the main
     checkout's `repo_policy.py`, which still has every event. The lane's
     own `repo_policy.py`, with the events removed, is not called. That
     `repo_policy.py` takes the leak-check hooks it delegates to from its
     own tree as well (`INSTALL / 'harness/leak-check/hooks/...'`, `INSTALL`
     being its checkout), so the lane's removal of them is not reached
     either. The
     scripts the `pre-commit` hook runs from the lane's tree
     (`render_harness.py --check`, `check_always_loaded.py`,
     `check_doc_roles.py`, `skillctl.py validate --all`) all stay.
   - Once no global `core.hooksPath` is set, git runs a repository's own
     `.git/hooks`. Every `.git/hooks` and every local `core.hooksPath` under
     `~` was read at any depth, leaving out `~/Library`, `~/.Trash` and
     `node_modules` (2026-11-27):
     - no `.git/hooks` holds anything but `.sample` files, except one
       `docs.url` (`~/.codex/memories`) and a `reject` hook in five pytest
       repositories under one farm round's `scratch/`;
     - no copy that `leak_scan.sh install --copy` wrote is left;
     - every other local `core.hooksPath` names a directory under a scratch
       or `_dev/explore` tree, or a missing one (`~/.claude` names
       `skills/rika-chan/reference/hooks`, which does not exist). Those
       directories hold copies of their own and call nothing this work
       removes.

9. These Markdown files describe the removed behaviour and are rewritten in
   the same work:
   - `README.md` (the `scripts/git-hooks/post-merge` paragraph);
   - `harness/leak-check/reference/new-repository.md` (steps 2, 3 and 5: the
     pre-commit email refusal, `leak_scan.sh install`'s hook wiring and
     `git-gate`, the installed pre-commit scan);
   - `harness/leak-check/reference/operating-notes.md` (the hook wiring
     note).

   No other tracked `.md` file outside `docs/specs/` and `_dev/` names
   `sync push`, `global_hooks`, `core.hooksPath`, `git-gate`, `git_gate`,
   `repo_policy.py install`, `scripts/git-hooks`, `leak-check/hooks`,
   `leak_scan.sh install` or a hook event (searched 2026-11-27 and
   2026-11-28). `skills/deadcode/reference/protocol.md` mentions git hooks
   only as a kind of entry point a detector cannot see.

   Nor does any such file describe the other behaviour this work replaces.
   Searched for: `record commit`, `pr_head`, `relativiz`, `is_landed`,
   `branch -d`, `git push`, `lane branch`, `squash`, `merge commit`,
   `tracking ref`, `lane PR`, `lane's commits`, `pushurl`, `landed lane`,
   `localPR`, `initialSetup`, `installRoot`, `agent-harness.mainBranch` and
   `ignored_additions`. The last five appear in no such file (searched
   2026-11-28; they appear only under `docs/specs`). What the search found
   is outside this work:
   - `harness/leak-check/reference/operating-notes.md` line 11 asks for
     relativizing by hand before pasting;
   - `README.md` (lines 62–63) says the farm merges ready local lane PRs
     and keeps their checks and merge results under
     `agent-harness-local-prs/`. It does not say which commits the merge
     brings into main, so it stays true when the PR's source is the one
     commit of item 2.

## Preconditions

- The owner settled the shape of this work on 2026-11-27 and 2026-11-28:
  - Pushes go only through the PR workflow scripts, for agent-harness and for
    TDF alike (「どちらもprを出すワークフローに現在は固定している。agentharnessの設計思想的に」).
  - An agent's own `git push` is refused (「gitpushは拒否する」). It is refused
    through git's own configuration, so the refusal does not depend on the
    agent's CLI (「切り替える」, after the owner asked whether it had to depend
    on the model provider). Deliberate ways around it are not chased. That
    was the form put to the owner with the answer 「gitpushは拒否する」.
  - Nothing checks a commit's content at commit time. A lane instead
    reaches its remote as one commit, scanned before it is pushed. A leak the scan finds is not
    pushed, and a further lane commit fixes it, without rewriting the lane's
    commits (the owner chose this option).
  - That commit's message is the lane PR's title and body (「a」).
  - For `open_pr.py` and `land_records.py`, a leak the scan finds is fixed
    by making the branch again from main, not by a published single commit
    as for lanes (「a」).
  - Once the lane has landed, its local branch is deleted with the lane's
    own commits, and nothing keeps them (「a」, chosen over keeping the branch
    and over keeping the commits under another ref).
  - Git hooks no longer protect main (「やめる」).
  - The titles and bodies `open_pr.py`, `land_records.py` and the setup PR
    send through the host's API are scanned before they are sent (「a」,
    over leaving them unscanned as today).
  - The refusal of added paths the common ignore block matches moves from
    commit time to the scan before a push (「a」, over dropping it).
  - A PR that cannot be read holds up only its own lane's removal, not the
    rest of `follow_remote` (「a」, over ending the whole call).
  - Repositories without `.agent-harness.json` lose the global hooks' scan
    with this work, and those that publish are set up afterwards (「a」,
    over keeping a global pre-push scan and over leaving them as they are).
  - agent-harness on GitHub is to merge PRs by merge commit only, set by the
    owner after the landing (「a」, over relying on the owner choosing a
    merge commit each time). Each of the last 200 PRs that reached its main
    did so by a merge commit (checked 2026-11-27).
  - A landed lane is known by its PR's merged state on the configured
    service, for GitHub and Bitbucket as for the local service, and not by
    main holding the published commit alone (「a」); a later choice below
    adds ancestry for a PR whose head the service moved. The owner was told that
    Bitbucket offers no way to restrict merge strategies, only to set the
    default one. An earlier choice to make TDF and MSprimary merge by merge
    commit only is dropped with it.
  - `git_gate.py` leaves in a later step, after an install has rewritten the
    settings, rather than with this landing. The owner sets `pushurl` in the
    repositories already set up after the landing (「おすすめで」, the two
    options put to the owner on 2026-11-27).
  - A path the common ignore block matches, added in history the remote
    does not hold, is refused on the first push as in any other commit, with
    no remedy added (「a」, over checking only the pushed head's tree and
    over skipping the check when the remote holds no ref).
  - The scripts push to the remote's name with its `pushurl` cleared for
    the one command, so git keeps the tracking refs as it does today (「a」,
    2026-11-28, over pushing to the URL and setting the tracking ref with
    `git update-ref`; that in turn had been chosen over not updating the
    tracking refs at all).
  - Setup replaces an earlier `pushurl` without keeping it or refusing it
    (「a」, over setup stopping on a `pushurl` that differs from the `url`
    and over keeping the earlier `pushurl` to push to).
  - A lane whose merged PR's head the service moved past `pr_head` has
    landed when main holds `pr_head` by ancestry (「a」, 2026-11-28, over
    reporting it as "branch kept" until the owner abandons the lane).
  - A later round's commits after a GitHub merge stay as "branch kept" for
    the owner (「a」, 2026-11-28, over pushing them as a new branch with a
    new PR).
  - A landed lane's remote branch is deleted by the landed test, not by
    local main holding its tip (「a」, 2026-11-28, over leaving a squash or
    rebase merge on Bitbucket for the owner to delete).
  - The stored `installRoot` and `mainBranch` values stay where they are
    (「a」, 2026-11-28, over `install` unsetting them in each repository).
  - The push scripts run on this machine only, so no git version is
    checked (「a」, 2026-11-28, over checking the version at start). The
    machine profiles are `harness/machines/default.toml` and
    `mac-main.toml`; the `agent-fleet` profile and the always-on-host plan
    left in commit `caff15490` (2026-11-05). This machine's only git is
    `/usr/bin/git` 2.50.1.
  - The one commit is built anew on each publish, not made reproducible, and
    a push refused after a failed journal save is left to the owner (「a」,
    2026-11-28, over taking its dates and the close record's time from the
    judged head).
  - `_publish_ready` publishes nothing for a lane already landed at the
    judged head (「a」, 2026-11-28, over leaving today's new PR for the owner
    to close).
  - A failed install of the agent-harness tree is not retried: the next
    install runs when local main next moves, or when the owner runs it by
    hand, as `post-merge` treated a failed install (「a」, 2026-11-28, over
    recording the installed main apart from `MAIN_FOLLOWED` and retrying on
    each `follow_remote` call).
- On Bitbucket, TDF (`concierge_tarou/lab_tdf_agent`) and MSprimary
  (`concierge_tarou/lab_primarylife`) already guard `main`, set by hand and
  by nothing in this tree. On the branching model's development branch,
  which is `main` in both, they hold the restrictions `delete` and `force`,
  and `push` and `restrict_merges` limited to one user (read through the
  `branch-restrictions` API, 2026-11-27).

## Constraints

- The worker completes the work in the lane's worktree within the lane
  contract. The owner decides landing and irreversible operations.
- Decision units and relations are append-only. The ledger preserves earlier
  decisions as written when a later decision is linked to them.
- A worker's edits to the adopted Spec are limited to its Execution notes.

## Non-goals

- No git hook or script checks a commit's content when it is made, and
  nothing reports a commit after it is made: the Supervisor does not watch
  commits. The one commit-time refusal that stays is `main_commit_guard.py`
  (below), which judges where a session commits from, not what it commits.
- The pusher's own author and committer identity stays outside the publication
  scan, as it is today, so nothing in this tree refuses a personal
  `user.email` (「mailはもういっか」, 2026-11-27).
- Repositories on this machine without `.agent-harness.json` are not set up
  by this work. No scan stays for them either.
  - Those with no local `core.hooksPath` have run the global hooks. Once the
    global hooks go, nothing in this tree scans what they commit or push,
    unless `leak_scan.sh` is run by hand.
- `harness/hooks/main_commit_guard.py`, the Claude hook that refuses a commit
  from a session in a main checkout, stays as it is. It is not a git hook and
  uses nothing this work removes.
- A push that names the remote's URL itself is not refused, nor one that
  clears the `pushurl` for the command as the scripts do, nor a push to a
  remote added after `setup_repo.py` ran.
- This work does not remove from the host a leak that the scan missed and
  that was pushed, even once a later publish replaces the commit holding it.
- A plain `git push` from a repository that `setup_repo.py` has not set up
  is not refused.
- No remedy within a lane is added for a scan hit in a name the harness
  writes into the body (item 2): the row id, lane id, Spec path, a path
  under `_dev/farm/rounds/LANE`, or the acceptance command.
- Nothing publishes a later round's commits after the lane's PR merged and
  the merge deleted `lane/LANE`, as GitHub's does and a Bitbucket merge that
  closes the source branch does (item 2).
- No remedy is added for a lane whose push succeeded but whose
  `save_pr_journal` call after it failed (item 2).
- The one commit is not made reproducible from the judged head (item 2).
- No remedy is added for a refused push of history the remote does not hold
  when main itself holds the refused commit (item 3). The owner deals with
  that history by hand, as with a leak in content that today's pre-push scan
  finds in such history.
- Neither `open_pr.py` nor `land_records.py` builds the new branch that
  clears a refused scan (item 3), and neither checks where a branch
  started.
- Nothing is added for a refused setup PR (item 3). The owner corrects the
  cause, such as a `!` line in the repository's `.gitignore`, and runs
  setup again.
- Nothing checks a remote's fetch refspec. Under a refspec that maps no
  tracking ref for a pushed branch, already pushed commits are scanned, and
  can be refused, again (item 3).
- Between the landing and the owner setting `pushurl`, a plain `git push`
  from agent-harness, TDF or MSprimary is not refused.
- Beyond the `pushurl` of item 4, which refuses a plain push once the
  owner sets it (Follow-ups), nothing guards agent-harness's remote main
  against a push that deletes, rewinds or re-roots it: a push naming the
  URL, or one made with the `pushurl` cleared or changed, is not refused. No branch
  protection or ruleset is set up on
  GitHub: for agent-harness, a private repository on GitHub's free plan,
  both API calls answer 403 "Upgrade to GitHub Pro or make this repository
  public" (checked 2026-11-27).
- Bitbucket's branch restrictions are neither set nor changed by this work.

## Follow-ups

- After this work lands, set `remote.<remote>.pushurl` to
  `/dev/null/push-only-through-the-pr-scripts` in the repositories set up
  before it that have a remote: agent-harness (`origin`), TDF (`bitbucket`)
  and MSprimary (`bitbucket`). Each of them has that one remote. fainas,
  set up with service `local`, has none (checked 2026-11-27).
  Setting it before the landing would stop the scripts from before the
  landing, which push to the remote's name.
- After this work lands, turn off squash and rebase merging for agent-harness
  on GitHub (`allow_squash_merge` and `allow_rebase_merge`, both `true` on
  2026-11-27), leaving merge commits only. A lane is seen as landed either
  way (item 2), but only a merge commit keeps on main the commit the scan
  read, as item 2 describes.
- After this work lands, the owner chooses which of these repositories
  publish, and sets each of those up with `scripts/setup_repo.py`. Each has
  a remote, no `.agent-harness.json` and no local `core.hooksPath`, read
  2026-11-27 under `~`, leaving out `~/Library`, `~/.local`, `_dev`,
  `scratch` and pytest directories:
  - `~/dotfiles`
  - `~/harness/xlsx-jsf`
  - `~/Projects/ivy` and its worktree `~/harness/wt-ivy-todo-1`
  - `~/Projects/lifeplan`
  - `~/Projects/lab_akatsuki_pipeline`
  - clones of outside projects: `~/.codex/vendor_imports/skills`,
    `~/.codex/.tmp/marketplaces/claude-plugins-official`, and
    `~/Documents/Codex/2026-10-23/git-github-com-tsxk1san-car-damage/car-damage-analysis`
- Once `harnessctl.py install` has run after this work lands, and
  `~/.claude/settings.json` no longer names `harness/hooks/git_gate.py`,
  remove that file.

## Execution notes

Worker attempt 0f81756af94f4758aec76c018fe389df, lane `lane/120906-1`. Items 1 to 9
are implemented; the points below are what the Spec left to the worker or what
differs from a literal reading.

- `repo_policy.py begin-publication` is removed. The `publicationPending` value
  it wrote was read only by `pending`, which only the removed `push_updates`
  called; `confirm-publication` no longer unsets it.
- `harnessctl doctor` no longer prints a global-hooks line; the setting it read
  is unset by `install` (item 8).
- `leak_scan.py` lost the `HOMEPATH-OWN` code (`own_home_only`) with the
  `relativize.py` `stage` and `restage` that fed it, and with it `home_foreign`
  and `OWN_HOME`, which only that line read. `no_writes.py` no longer maps the
  commit-time `[HOMEPATH]` header or drops a `HOMEPATH-OWN` line, neither of
  which the scanner prints now.
- `integrate.fast_forward_main` lost its `local_pr` parameter with the setting.
- The `leak_scan.sh doctor` identity check is a warn only, since no hook fails
  on it.
- The tests of removed behaviour are removed under this Spec's adoption unit
  (`tests/DELETED.jsonl`): `test_hooks_let_git_create_a_repository`,
  `test_owner_phase0_may_create_or_replace_remote_main_before_confirmation` and
  the leak-check `test_push_scan_enumerates_deleted_versions_and_every_published_alias`.
  `test_owner_merges_reviewed_non_record_local_session_pr` lost only its hook
  setup. Two guards are added with RED/GREEN evidence: the publication scan
  refuses an added common-ignore path (item 3), and `refuse_plain_push` makes a
  plain push fail on every remote (item 4).
- `harness/hooks/git_gate.py` still exists and exits 0 (item 4); the Follow-up
  removes it after `harnessctl install`.
- While editing, the installed `git-gate` hook refused one Bash command that only
  quoted the flag it matches in a comment being removed; the edit script was
  written with the Write tool instead. No command ran with that flag.
- `docs/failures/records/f-ah-20261127-171828.json` was untracked before the
  work started. Round 2 committed it, as a record left in the lane worktree is
  committed rather than removed.
- A PR that cannot be read in `check_candidate` raises the host's error out of
  the call (item 2), rather than returning a refusal of the lane's checks.
- Round 2: `installed_tree` also accepts the main checkout of the repository
  holding `integrate.py` when that file is a worktree's copy (item 7). A
  `land_records.py` run from a session worktree loads that worktree's
  `integrate.py` and follows the main checkout, and `record_followed` then
  records the move, so that call has to install or the move's install is lost.
  This widens two sentences of Scope item 7: "its top level is the tree
  holding `integrate.py` itself" and "A lane worktree holding its own
  `integrate.py` is not on `main`". The rule `installed_tree` implements is:
  `repo` is the installed tree when its `HEAD` is `refs/heads/main` and its
  top level is the tree holding `integrate.py` or, when that file is a
  worktree's copy, the main checkout of its repository (the parent of its
  `--git-common-dir`). So a `land_records.py` run from a session worktree
  installs into the main checkout, and following a lane worktree, whose own
  top level is not on `main`, installs nothing. This note, not those Scope
  sentences, describes `installed_tree`.
  The owner approved this widening on 2026-11-29, choosing 「Scope の変更を認める」
  (accept the Scope change) when the main session put the difference to them:
  `installed_tree` keeps accepting the main checkout, and the narrower Scope
  item 7 sentences give way to it.
- Round 7: `test_setup_refuses_a_plain_push_on_every_remote` now gives the
  repository a commit and creates each bare remote, so its plain push fails
  only through the `pushurl`; it also pushes with `-c remote.<name>.pushurl=`
  and checks that the remote and its tracking ref hold the commit. Its
  `tests/EVIDENCE.jsonl` line records a RED with `refuse_plain_push` made a
  no-op.
- Round 16: the `--abandon` that item 2 names for a landed lane whose branch
  moved past `judged` is `close_lane.py --after-merge --abandon`. Main holds
  that lane's close record, so `--abandon` alone is refused as already closed.
  Combined, it removes the worktree, force-deletes the branch at its tip and
  names the commits past `judged` as abandoned; as `--after-merge`, it writes
  no record.
