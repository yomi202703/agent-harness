# narrow-path

## Aim

A small fix that an investigation finds can be made apart from the part of
its work that needs a lane is written in the Spec as an item of its
`## Narrow path` section, with a script that makes it, and Scope is written
with that fix as done. When the Spec is adopted after a review that
found nothing in it, its items reach main together before the lane opens,
run and checked by the Supervisor with no agent taking part. In use this
shows as an adopted Spec whose lane starts from a main that already holds
its narrow-path items, landed by one PR the Supervisor merged.

## Scope

1. `Narrow path` is one of `SPEC_HEADINGS` of `scripts/todo_v3.py`, between
   `Preconditions` and `Constraints`, so that a Spec holds a
   `## Narrow path` section, once and in that place, and one without it
   breaks the form. `scripts/investigation-spec.md` holds it, empty, in that
   place. The section may be empty, and otherwise holds items and nothing
   else; blank lines may stand anywhere in it and belong to nothing. An
   item begins with a level-three heading whose text is the letter `N` followed directly, with
   no space, by a positive whole number written in digits without a leading
   zero; that text is the item's id, used once in the Spec. After the heading
   come exactly these fields, each a line beginning `- `, the field's name
   and `: `, going on over indented lines after it, in this order:
   - `change`: what the fix changes into what;
   - `reason`: why the fix may reach main without a lane;
   - `script`: the path, relative to the top of the main checkout, of a file
     under that investigation's `_dev/explore/NAME/` directory.

   The rule of the Spec form that a Spec holds no heading besides the
   fixed ones holds for every heading but an item's heading in
   `## Narrow path`. `spec_form_breaks` names, besides the breaks it names
   today, as a break with its line, a level-three heading in that section
   not of that form, a repeated id, text in the section that belongs to no field of an
   item, and an item with a field missing, extra, repeated or out of order;
   its message says the item form as it says the order of the headings.
   The rule of the Spec form that a Spec gives no reason for what it says
   does not hold for an item's `reason` field. Scope is written with each
   item's change as done, which the main a Spec is reviewed against does
   not hold yet.
   The checks that judge a Spec's form through `spec_form_breaks` today,
   the state command `checking` of `scripts/investigate.py` and the
   adoption, thereby judge the section, a draft without it included.
   The kept agent's amendment of an adopted Spec, in `amended_text` of
   `harness/farm/lane_agent.py`, refuses an amendment that changes
   `## Narrow path`, adds it or removes it, as it refuses one that changes
   `## Follow-ups`; it judges an adopted Spec whose only break is a missing
   `## Narrow path` by the form with that break left out, as it judges one
   that breaks nothing.
2. The step `check` of `harness/farm/adopt.py`, which the Supervisor runs
   first in an adoption's turn, lands the items of the Spec it adopts once
   its check of today finds nothing to refuse. In this item:
   - the selected main is the main `scripts/land_records.py` judges a branch
     against, read once when the landing starts;
   - the order of the items is the increasing order of the number in their
     ids;
   - the step's branch is `narrow/` followed by the investigation's name; it
     leaves the step when it is pushed or, on the local service, when its PR
     is opened, and it stands when it stands on the remote or, on the local
     service, has an open PR;
   - the step's directories are at a place fixed by the repository and the
     investigation's name, outside every git repository;
   - the step's git runs in the environment of the adoption's other steps,
     without `AGENT_HARNESS_GIT_GUARD`.

   The landing first removes what an earlier run of it left: its
   directories, the registration of its worktree, and the step's branch
   among the local branches when it does not stand. The landing is:
   - a copy of the files of the selected main's tree, and nothing else, in
     one of the step's directories, in which each item's script runs in
     turn, in the order of the items, with `python3`, that directory as its
     working directory, for at most ten minutes, and an environment holding
     only `PATH`, `LANG` and every variable whose name begins `LC_` as the
     step has them, and `HOME` naming another of the step's directories;
   - each item's change: every path of that directory its script modified,
     deleted or added, an added path counting unless git ignores it in the
     worktree of the common check;
   - the path checks: no item's change touches a path under `contracts/` or
     `docs/specs/`, or one `scripts/land_records.py` lands as a record;
   - a detached worktree in the step's directories at the selected main,
     holding the names `link_untracked` of
     `harness/workers/scripts/_worktree.py` links into a lane's worktree,
     linked the same way, and every item's change, in which the common
     check runs for at most sixty minutes: the command
     `.agent-harness-check` of that worktree names, or the common one where
     there is none, as the lane's acceptance chooses it;
   - one commit per item on the step's branch, in the order of the items,
     its subject naming the investigation and the item, its body holding the
     item's `change` and `reason`; the PR's title names the investigation,
     and its body holds the headings `docs/specs/pr-format.md` sets:
     `## What`, naming the investigation; `## Check`, naming the common
     check that ran and its result; and an empty `## Left out`;
   - a check, just before the branch leaves the step, that the
     investigation's idea row has not ended;
   - the landing of that branch through `merge_branch` of
     `scripts/land_records.py`, the publication scan included, after which
     local main follows as after a record's landing.

   Each script and the common check run in a process group of their own,
   the whole group being stopped when the script or the check ends or its
   time runs out. The step's
   directories and the registration of its worktree are removed when the
   step ends. A main that has moved since the step read it is
   merged into as `merge_branch` merges; a conflict there is a failure
   after the branch left the step. The step goes as this table says, its
   states being those of the adoption's entry in the Supervisor: `check`,
   the step due; `worktree`, the step `worktree` due; `refused`, the
   adoption refused; `held`, the step escalated as a failed step:

   | row | current state | event | condition | next state | action |
   | --- | --- | --- | --- | --- | --- |
   | T1 | check | the step runs | its check of today refuses | refused | as today |
   | T2 | check | the step runs | the Spec holds no item | worktree | none |
   | T3 | check | the step runs | the step's branch stands | refused | the step exits 3, naming the branch and its PR when there is one |
   | T4 | check | the step runs | an item's `script` names no regular file under `_dev/explore/NAME/` once symbolic links are resolved, a script exits non-zero, runs past its time or leaves no change, a path check refuses, the common check fails or runs past its time, the publication scan refuses, the idea row has ended, or another failure comes before the branch leaves the step | refused | the step exits 3, naming the item and why; nothing leaves the step, and the local branch is removed |
   | T5 | check | the step runs | a failure comes after the branch left the step and before the merge | refused | the step exits 3, naming the branch left and its PR |
   | T6 | check | the step runs | the step ends with no exit status, or with a status other than 0 and 3 | held | as for a step that ends so today |
   | T7 | check | the step runs | otherwise | worktree | the landing, the step exiting 0 |
   | T8 | check | * | — | check | as today |
   | T9 | held | the escalation is answered | — | check | the step runs again |
   | T10 | held | * | — | held | as today |
   | T11 | worktree | * | — | worktree | as today, the adoption going on from the selected main that holds the items |
   | T12 | refused | * | — | refused | as for a refused adoption today, the message to the agent naming what the row's action names |

3. The docstring of `scripts/land_records.py` names the investigation's
   branch of item 2 beside the setup PR among the branches a script merges
   through `merge_branch`. The docstring of `harness/farm/adopt.py` says
   that `check` lands the Spec's narrow-path items.
4. The Authority section of `harness/global/CLAUDE.md`, where it says how a
   session's change reaches main and which landings the owner does not
   decide, says that the items of a Spec's narrow-path section reach main
   without a lane, landed by the Supervisor at the Spec's adoption, which
   follows a review that found nothing; where the section says that a
   session's change reaches main only through a lane, it names this landing
   as one more exception to that. `harness/generated/AGENTS.md` is
   rendered again. The explanation of the states in
   `scripts/investigation_states.py` says that the adoption lands a Spec's
   narrow-path items first, before the lane opens. The investigation
   paragraph of `README.md` says that a Spec's narrow-path items land at its
   adoption.

## Verification

- Test: From the lane's worktree, in a scratch configured repository on the
  local service, the adoption of a Spec whose review found nothing, holding
  Scope text and items `N2` and `N10` whose scripts each change one tracked
  file, the second also adding a file the repository's ignore rules ignore
  and recording its environment, lands both items before the lane opens:
  main holds both changes and not the ignored file, by one merged PR whose
  title names the investigation and whose body holds `## What` naming the
  investigation, `## Check` naming the common check and its result, and an
  empty `## Left out`, with one commit per item, `N2` first, holding its
  `change` and `reason`; the script's environment held only `PATH`,
  `LANG`, the `LC_` variables and a `HOME` of the step's own; the common
  check that ran is the one `.agent-harness-check` names, and in a
  repository without that file the common one; the lane's worktree starts
  from a main holding the items; no directory or worktree registration of
  the step is left.
- Test: From the lane's worktree, in such a repository, the adoption of a
  Spec whose `## Narrow path` is empty makes no branch, PR or commit and
  goes on to `worktree` as it does today.
- Test: From the lane's worktree, in such a repository, the adoption is
  refused, naming the item and why, with the investigation back in
  `escalation`, main unchanged, nothing pushed and no directory, worktree
  registration or local branch of the step left: a script that
  exits non-zero, leaves no change, or runs past its time with a child
  process it started, which is stopped with it; a `script`
  outside the investigation's directory, also through a symbolic link; a
  change touching
  `contracts/`, `docs/specs/` or a record directory; a repository whose
  `.agent-harness-check` fails on the change. An idea row dropped before
  the branch leaves the step ends the investigation, with main unchanged,
  nothing pushed and no directory, worktree registration or local branch
  of the step left.
- Test: From the lane's worktree, a script that runs `git commit` and
  `git push`, run by a step whose environment holds `GIT_DIR` and
  `GIT_WORK_TREE` naming the repository, finds no repository, and nothing it
  ran reaches a branch; a common check that reads a name the repository
  links into a lane's worktree finds it in the step's worktree.
- Test: From the lane's worktree, with the hosting service replaced by a
  stand-in that refuses the merge, the adoption is refused naming the branch
  left and its PR, and a later adoption is refused by T3; once that branch
  is gone, a later adoption lands the items.
- Test: From the lane's worktree, a step killed after it made its branch and
  before the branch left is escalated as a failed step, and answering runs
  it again, which removes what the killed run left and lands the items.
- Test: From the lane's worktree, with the GitHub API replaced by a stand-in
  that records what it is asked, the step for a GitHub-configured scratch
  repository pushes the branch, opens the PR, merges it and local main
  follows it; a change the publication scan refuses there is refused by T4
  with nothing pushed and no host called.
- Test: From the lane's worktree, `spec_form_breaks` passes a Spec with an
  empty `## Narrow path` in its place, one with it holding well-formed
  items separated by blank lines; it names a break for a Spec without
  `## Narrow path`, for each malformed form of item 1 and for empty Scope
  and for Verification without items, whatever the section holds; the
  state command `checking` and `todo_v3.py admit` each refuse a draft
  without the section and one whose section breaks that form;
  `scripts/investigation-spec.md` holds an empty `## Narrow path` in its
  place.
- Test: From the lane's worktree, the kept agent's amendment of an adopted
  Spec without `## Narrow path` is refused when it breaks another rule of the
  form and when it adds the section, and is not refused for lacking it; the
  amendment of an adopted Spec with the section is refused when it changes
  the section or removes it.
- Test: In the lane's worktree, `harness/generated/AGENTS.md` is the
  rendering of the changed `harness/global/CLAUDE.md`, and the
  Authority section says what item 4 says; the explanation in
  `scripts/investigation_states.py` and the investigation paragraph of
  `README.md` say what item 4 says; and the docstrings of
  `scripts/land_records.py` and `harness/farm/adopt.py` say what item 3
  says.

## Preconditions

- The work of investigation lane-only is on main.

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

- It sets no bound on the size of a fix and no rule on how an item relates
  to the Spec's Aim.
- It runs no lane round or lane test for an item.
- It does not change the lists of the git guard.
- It does not look at open lanes or at the paths their branches change.
- It does not remove a step's branch or PR that a failure left; those are
  the owner's.
- An adoption run again after the items landed, and a later investigation
  of the same name, meet T3 or T4 and are refused; the investigate agent
  takes the landed items out of the section, and a step's branch left on
  the remote after its merge is the owner's.
- It does not hold the idea row from the check that it has not ended
  through the merge.
- It does not give the review the scripts, nor stop a script changed after
  the review.
- It handles no failure that comes after the merge of the step's PR, a
  step that ends after the merge without an exit status and is run again
  included.
- It does not confine a script's access to files or the network beyond the
  directory it runs in and its environment.
- It does not run the common check again on a main that moved while the step
  ran.
- It takes the result of `merge_branch` as a record's landing takes it, a
  merge the host finishes after answering and a repository whose main
  takes merges only through a merge queue included.
- It does not stop a process that left the process group of a script or
  of the common check.
- It does not change a Spec already under `docs/specs/`.

## Follow-ups

- t-ah-80044e368cb2f51e0f5bed23ab477b76: Once the work of narrow-path is on main, put one narrow-path item in the Spec of a real investigation of agent-harness, and report to the owner whether, after the review found nothing, the item reached main at the adoption with no agent taking part and the lane then opened from a main holding it.
- t-ah-cfca4abcc426cdd557acd0e943e56ba8: Make merge_branch of scripts/land_records.py land through GitHub's asynchronous merge API, so that a repository whose main takes merges only through a merge queue can take records, setup PRs and narrow-path landings.

## Execution notes

Lane c4fa24ec-1, round 1.

- Where it is: the form in `scripts/todo_v3.py` (`SPEC_HEADINGS`, `NARROW_PATH_HOLDS`, `narrow_path_items`, `narrow_path`, `spec_form_breaks(..., narrow_path_required=)`); the landing in `harness/farm/narrow_path.py`, called by `check` of `harness/farm/adopt.py`; `merge_branch` of `scripts/land_records.py` takes `before_leaving` and `left` callbacks; the amendment rule in `amended_text` of `harness/farm/lane_agent.py`. The Supervisor's handling of the step's exit (0, 3, other, none) is unchanged.
- Details chosen: the step's directories are `.narrow-<repository's directory name>-<hash of its path>-NAME/` beside the main checkout (`copy/`, `home/`, `tree/`); the step refuses (T4) when its copy lies inside a git repository. Besides `AGENT_HARNESS_GIT_GUARD`, the step's git also drops `GIT_DIR`, `GIT_WORK_TREE` and `GIT_INDEX_FILE`. Each item's commit is made in the detached worktree before the common check, and the branch is made at that head once the check passes. The local branch `narrow/NAME` is left after a successful landing; the next run removes it when it does not stand. A path with a `.git` component that a script adds is not part of a change. Every break of the form carries `NARROW_PATH_HOLDS`, as it carries the order of the headings. On the local service a conflict with a main that moved is raised while the PR is opened, so nothing has left the step and it is refused as T4.
- Precondition: lane-only is given up, not on main, and the Authority section holds no sentence saying a session's change reaches main only through a lane; the narrow-path landing is written there among the landings the owner does not decide (f-ah-20261208-042126).
- Verification, run from this worktree against scratch repositories set up by `scripts/setup_repo.py --hosting local`: N2 and N10 landed by one merged PR with the three headings, N2's commit first, the ignored file left out, the own `.agent-harness-check` run and, without that file, `python3 scripts/check.py`; `worktree`, `admit`, `contract` and `open_lane.py` then opened a lane whose branch holds both items, and no directory or worktree registration of the step was left. An empty section changed no ref, PR or main. Each refusal of the third Test item exited 3 naming the item and why, left main, PRs, directories, registrations and the local branch as they were, and `investigation_states.refused` put the investigation back in `escalation`; the timed-out script's child was gone; a drop during the step was refused before the branch left and `current` read the investigation as `ended`. A script's `git commit` and `git push` under a step environment with `GIT_DIR` and `GIT_WORK_TREE` found no repository; the check read `.env` through its link. A host stand-in refusing the merge gave T5 naming the branch and PR, the next run T3, and after the PR was closed the items landed. A step killed in `merge_branch` exited with no status and left its directory, registration and branch; the next run removed them and landed. A GitHub stand-in `gh` with a bare remote was asked for the open PRs, the new PR and the merge, and local main followed; a change holding the owner's home path was refused by the publication scan with no host call and nothing pushed. On macOS a script's `os.environ` also holds `__CF_USER_TEXT_ENCODING`, which the step does not pass (f-ah-20261208-043902). `checking` and `todo_v3.py admit` refused a draft without the section and one whose section breaks the form; the amendment checks behaved as item 1 says. `python3 scripts/todo_v3.py acceptance --row t-ah-c4fa24ec24ab337a77cd3da32c529218` and `python3 scripts/check.py` passed.
