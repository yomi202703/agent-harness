# pr-close

## Aim

When a lane merges the head of someone else's pull request, the commits of
that pull request reach main as they were written, so the hosting service
marks the pull request merged on its own.

On 2026-12-12 this did not happen in TDF. The lane tgroup-land (7cf8abc4-1)
merged 1cd3586, the head of 市谷颯梧's #164, which holds 8f0bd14, the head of
#163. It landed as PR #191 (merge 6c00bf5). Neither head is an ancestor of
TDF's main, so #163 and #164 stayed open. The main session commented on both
(comments 924756395, 924756404) and declined them by hand on 2026-12-14.

Why it happened, and what the fix rests on:

- Since docs/specs/git-hooks.md (adopted 2026-11-28, d-ah-20261128-201833),
  `_publish_ready` in `harness/farm/integrate.py` builds the commit a lane
  pushes with `git commit-tree TREE -p BASE`. BASE is the selected main
  `_publish_ready` reads (`fetch_main`, or `tracked_main` with no fetch on a
  round's publish) and is the only parent, and TREE is BASE merged with the commit
  `record_commit` makes on the judged head, which adds the lane's records
  (`combined[0]` of `build_candidate`). The lane's own
  commits are neither pushed nor merged, by that Spec's item 2. 8403772,
  which #191 merged, has the single parent 46d2b39. The lane's merge of
  1cd3586 (d799b13) and everything under it stayed in the lane's branch.
- The Precondition of TDF's docs/specs/tgroup-land.md said that the farm's
  `merge_strategy='merge_commit'` "makes 8f0bd14 and 1cd3586 reachable from
  main, so #163 and #164 close as merged". That held only for the lane's own
  commit, not for the commits under it.
- Bitbucket Cloud marks an open pull request merged when its commits reach
  the destination through another merge. The documentation says that
  merging a branch marks "any other pull requests that are composed only of
  commits from the branch you are merging as 'merged'"
  (https://support.atlassian.com/bitbucket-cloud/docs/merge-a-pull-request/).
  TDF shows it twice:
  - #92 (`feat/tdf-17-20-lit-row`, head 4140c26) is MERGED with
    merge_commit 318a78d. That is the merge of #127 (`merge/pr-92-author`),
    whose head 05134f4 is "Merge PR #92 head 4140c26 so its commit and
    author stand on main".
  - #88 (`feat/kanri-multi-select`) is MERGED with merge_commit equal to its
    own head 7b3b52c, which reached main without a merge through #88.
  Of TDF's 221 merged pull requests, these are the only two whose
  merge_commit is not their own merge.
- The publication scan (`scripts/repo_policy.py` `publication_scan`) scans
  `rev-list REFS --not --remotes=REMOTE`, so commits the remote-tracking
  refs already hold are not scanned again and are not new to the remote.
- GitHub lanes merge with `merge_method=merge` (`integrate.py`), which also
  keeps a merge commit's parents.

## Repository

~/harness/agent-harness

## Scope

1. The commit `_publish_ready` builds for a lane has, after BASE, one more
   parent for each commit H that meets all of the following:
   - H is reachable from the judged head and not from BASE.
   - H is reachable from a commit T that `git ls-remote --heads REMOTE`
     reports, at that moment, as the tip of a branch on the remote, and that
     the lane's repository holds. Nothing is fetched and no ref is written:
     a round's PR publish calls `publish_ready(..., fetch=False)`
     (`harness/workers/scripts/_spec.py`) and fetches nothing, by the
     owner's choice recorded in docs/specs/farm-rebuild.md (Round 19), and
     only the Supervisor's turns fetch a repository's main. Reading the
     remote's tips at that moment keeps out the head of a branch deleted on
     the remote since the lane fetched it, whose commits the push would
     otherwise carry past the publication scan, which takes
     `refs/remotes/REMOTE/*` as published. Owner 2026-12-14, on a review's
     finding, offered `ls-remote`, the remote-tracking refs as they stand,
     or a fetch of every branch but main: `ls-remote`.
   - No other commit that meets the first two conditions has H as an
     ancestor.

   Its tree and message stay as they are. With no such H, the commit is as
   today: one parent, BASE. Owner 2026-12-14, offered adding such parents,
   naming the pull requests in the Spec and declining them after landing,
   or both: the first.
2. `publication_scan` in `scripts/repo_policy.py` reads a merge commit's
   blobs from its diff against its first parent only
   (`git log --diff-merges=first-parent`, in place of `-m`), for every
   caller. Every blob of an unpublished commit is then either in its first
   parent's tree, which is published or scanned in turn, or in that diff, so
   nothing unpublished goes unread. With `-m`, a lane commit with an added
   parent H would also be read against H, which brings in every change main
   took after H branched off: content this machine did not publish, whose
   hit would refuse a publish the lane cannot fix. With the first parent
   alone, the scan of the published commit reads its diff against BASE.
   Over the lane's own changes that is the diff the early scan of
   `_publish_ready` (the commit `publication_commit` builds on BASE) already
   reads, before `record_commit` runs the tests. The records
   `record_commit` adds (the lanes-closed record of `registry.close` and the
   row records of `spec.finish`) are read by the final scan only, as today. Owner
   2026-12-14, on a review's findings, offered this or a separate scan of a
   BASE-only commit inside `_publish_ready`: this.
3. On the local service (`LocalGit`) there is no remote, so no parent is
   added and its commit stays as today.
4. A decision unit records the change, with the body line
   `- supersedes: d-ah-20261128-201833 partial the commit a lane publishes may also have, as parents after BASE, the remote-held heads it merged`.
5. Measured on a trial (agent-harness main a38a3e442; the parents added in
   `_publish_ready` through a helper that reads the remote's tips with
   `git ls-remote --heads` as item 1 sets out, then runs `git rev-list` and
   `git merge-base --independent`; `publication_scan` reading with
   `--diff-merges=first-parent`):
   - The repository's check passes whole: 1411 passed, 3 skipped
     (`trial-check-0004.log`). No kept test observes the single parent or
     the scan's reading of a merge commit against each parent.
   - On a bare remote whose main took a file after the colleague's branch
     forked, the commit built as item 1 sets out, with BASE and the
     colleague's head as parents, has its blobs read as `-m` reads them
     (the colleague's files, the lane's file and that later main file) and
     as `--diff-merges=first-parent` reads them (the colleague's files and
     the lane's file alone).
   - On a bare remote with two stacked branches by another author and a lane
     that merged the upper head and added a commit of its own, the helper
     returned the upper head alone. With the upper branch deleted on the
     remote and its remote-tracking ref left in place, it returned the lower
     head, and the lane's repository's refs were unchanged.
   - The trial could not observe a real Bitbucket pull request turning
     MERGED. The first lane to land after this work, merging a head that a
     pull request on the remote has as its source, shows it.

## Verification

- Test: End to end: a bare repository stands in for the remote. A
  colleague's branch is pushed to it, and a lane in a repository the test
  sets up merges that branch's head. `_publish_ready` runs to publish the
  lane. The pushed lane commit's parents are BASE and that head. Merged as
  the farm merges it, the remote's main holds that head as an ancestor, and
  the colleague's commits keep their ids and author.
- Test: End to end on the same setup with no colleague's branch: the pushed
  commit has one parent, BASE, as today.
- Test: End to end on the first setup, with text the leak scanner refuses
  added to the remote's main after the colleague's branch forked and before
  BASE: `_publish_ready` publishes the lane, and the scan passes. The same
  text added by the lane itself refuses the publish at the early scan,
  before `record_commit` runs.
- Test: A property over seeded random histories (the seed printed). A lane
  branches from BASE, merges a random subset of random remote branches,
  some of them stacked on one another, and adds commits of its own. The
  parents after BASE are exactly the maximal remote-held commits that the
  head reaches and BASE does not reach. The lane's own commits are never
  among them and are never reachable from the pushed commit.

## Preconditions

- A lane that merges the head of another person's pull request in TDF, such
  as 市谷's coming pull request of the 社員コード list for Jira TDF-3, is not
  opened until this work is on main. Owner 2026-12-14, offered waiting or
  landing it as tgroup-land landed and declining the pull request by hand:
  waiting. The main session was told on 2026-12-14.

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

- #163 and #164 stay declined, and 市谷's commits under 1cd3586 are not
  merged into TDF's main afterwards. Owner 2026-12-14, offered leaving them
  or a later TDF lane merging 1cd3586 with main's tree: leaving them.

- A lane PR merged on the service by squash, `Rebase, merge` or
  `Rebase, fast-forward`, which a person can pick in Bitbucket's merge
  dialog and which Bitbucket offers no way to turn off (docs/specs/git-hooks.md),
  puts the other person's commits on main with new ids or not at all, and
  leaves that person's pull request open; it is handled by hand. The farm
  merges with `merge_commit`, and TDF's default strategy is `merge_commit`.
  Owner 2026-12-14, offered this or a check after landing that tells the
  main session: this.
- The other person's pull request counts as merged without its own
  approvals or merge checks, since the service marks it merged when its
  commits reach main through the lane's PR (GitHub calls this an indirect
  merge). The owner's Spec decides to take it, and the lane's review and
  checks stand in for them. Owner 2026-12-14, offered this or refusing to
  add the head of a pull request that lacks its approvals: this.
- A lane that takes another person's work without merging its head (a
  cherry-pick, a squash or a rewrite) leaves that person's pull request
  open. Its own Spec says what happens to that pull request.

## Execution notes

- Item 1: `remote_held_heads` in `harness/farm/integrate.py` reads `git ls-remote --heads REMOTE`,
  keeps the tips the lane's repository holds (`git cat-file --batch-check`), and
  takes the commits of `rev-list --parents HEAD --not BASE` that `rev-list --stdin TIPS ^BASE` also
  lists. It returns those that are not a parent of another one. This is the same set
  `git merge-base --independent` gives, because the found set holds every commit between a
  member and BASE, so a member that is a parent of another has a descendant in it. It takes
  no pipe-length limit and one `rev-list` for each side. `_publish_ready` calls it when it builds
  `pr_head`, after `record_commit` has run the tests, for every service but `local`; a failed
  `ls-remote` stops the publish as `publish_ready`'s other git failures do.
- Item 2: `publication_scan` reads with `--diff-merges=first-parent` in place of `-m`. Run
  with `-m` restored and item 1 in place, the test of text that main took after the fork
  fails at the scan of the published commit, so the change is what lets that publish through.
- Item 3: no change was needed; the helper is not called for `local`.
- Item 4: `d-ah-20261214-201200`, with its `supersedes` relation to `d-ah-20261128-201833`.
- Verification: `tests/test_pr_close.py` holds the four tests as the Spec sets them out, with the
  property in two forms: the helper over ten seeds against a brute-force oracle with
  `merge-base --is-ancestor`, and the whole `_publish_ready` over two seeds, each printing its
  seed. Each branch of a random history is deleted on the remote after the lane fetched it
  with chance 0.3; six of the twelve seeds (1, 4, 5, 6, 100 and 101) delete one or more. A `_publish_ready` takes about fifteen seconds in the test fixtures, so the whole-publish
  property runs two seeds only. Against the base commit, fourteen of the sixteen tests fail; the
  test with no colleague's branch and the one with the text added by the lane itself pass
  there, as they hold behaviour that does not change.
- Main's test-prune (a705e4768, 7164964b0), merged into the lane at 13edd3a8d, deleted the test
  modules `tests/test_pr_close.py` imported from and makes `scripts/check_test_evidence.py` refuse a
  `contract` line a lane adds, so the lane drops `tests/test_pr_close.py` and its six lines. Run once
  more on the merged tree with those modules restored outside git, its sixteen tests passed.
- No premise of the Spec turned out wrong. The trial's real Bitbucket pull request is still
  to be observed on the first lane that lands after this work.
