# PR body format

Owner's words (2026-11-10, row `t-ah-20261110-164840`): 「pr文章も機械的なフォーマットにするべきですねぇ.」

Owner's words (2026-11-12): 「全部同じフォーマット。　2機械的というよりも、報告文の形式をagentの考え方に依存させないという意味です。見出しの構成とかかな。mergeするときにみたいなのはそれがそもそも何のlaneなのか、何を得られるのか、かな」

Owner's words (2026-11-12): 「## Depends onはいらないと思う。 ## Changeもいらないかなだってgithubがすでに持っているもの. 2 1.中身を書くだけ、にする。だからwriteよりもeditという感じだね。 3あー。laneの名前使おうか。ここでいうprformatとか」

Owner's words (2026-11-12): 「gaiinsやめようか。 2a 3いa 4外す」

## Scope

### One heading structure

Every pull request agent-harness opens on GitHub has a body with these three
headings, in this order, and no other heading. The structure is the same for
every kind of PR and does not depend on how the writing agent chooses to
report.

| heading | contents |
| --- | --- |
| `## What` | what the work is: its row id and Spec, where they exist |
| `## Check` | the checks run and their results |
| `## Left out` | what the work leaves undone or deliberately excludes |

The body carries no diffstat, no list of dependencies and no
`🤖 Generated with [Claude Code]` line: GitHub already shows the changed files.

### Titles

- A lane PR's title is the file stem of the lane's Spec followed by the lane
  id in parentheses, for example `todo-drop (032005-2)` for lane `032005-2` of
  `docs/specs/todo-drop.md`, in place of today's `Land lane <lane id>`.
- A session PR's title is its branch name, for example
  `remove/remainder-consolidate`.
- A records PR keeps its title `Land records from <branch>`.

### Lane PRs

`harness/farm/integrate.py` `pr_body()` builds a lane PR's body under the three
headings from the lane's records; the present Why, Change, Verification,
Limitations and Depends on sections are gone.

- `## What`: the row id and the Spec path.
- `## Check`: the reviewer's verdict, the acceptance result at the judged head
  and the checks, as the Verification section states them today.
- `## Left out`: the round's findings left unfixed, or a sentence saying the
  round's record holds none, as the Limitations section states them today.

### Records PRs

`scripts/land_records.py` builds a records PR's body under the three headings.

- `## What`: the fixed sentence of today saying the PR carries records only
  and lands without the owner's merge, followed by the branch's commit
  subjects.
- `## Check`: the leak scan the pre-push hook runs on what is pushed.
- `## Left out`: a fixed sentence saying nothing is left out.

### Session PRs

Create `scripts/open_pr.py`. A main session opens a session PR through it, in
place of writing the body with `gh pr create`. The script places
the three headings; the session only edits the text under each.

1. `scripts/open_pr.py draft` writes a body file holding the three headings
   with nothing under them and prints its path. The path is fixed per branch:
   `_dev/explore/pr/<branch>.md`, with each `/` of the branch name replaced by
   `-`, under the gitignored `_dev/explore/`.
2. The session edits that file, writing the text under each heading.
3. `scripts/open_pr.py open` pushes the current branch to the remote, as
   `scripts/land_records.py` pushes before opening its PR, and then opens the
   PR for that branch with the branch name as its title and the file at the
   branch's fixed path as its body.

## Owned paths

- `.gitignore`
- `_dev/demo/stage5-violation.log`
- `docs/failures/collected.jsonl`
- `docs/failures/failures.jsonl`
- `docs/human-input.jsonl`
- `docs/specs/abandon-live-lane.md`
- `docs/specs/acceptance-rules.md`
- `docs/specs/acceptance-scope-gate.md`
- `docs/specs/admit-dropped-paths.md`
- `docs/specs/admit-placeholder-id.md`
- `docs/specs/agent-supervisor.md`
- `docs/specs/agent-supervisor2.md`
- `docs/specs/agent-whoami.md`
- `docs/specs/away-mode.md`
- `docs/specs/branch-lanes.md`
- `docs/specs/check-skill.md`
- `docs/specs/commit-auto.md`
- `docs/specs/continue-outcome.md`
- `docs/specs/controller-exhausted-tabs.md`
- `docs/specs/controller-no-main.md`
- `docs/specs/controller-placeholder-and-answers.md`
- `docs/specs/controller-resume-exhausted.md`
- `docs/specs/controller-terminal-resume.md`
- `docs/specs/controller.md`
- `docs/specs/cross-platform-mac-linux.md`
- `docs/specs/direct-fix.md`
- `docs/specs/failure-auto-resolve.md`
- `docs/specs/failure-group-f-ah-20261005-012844.md`
- `docs/specs/failure-group-f-ah-20261005-013018.md`
- `docs/specs/failure-group-f-ah-20261005-013019.md`
- `docs/specs/failure-group-f-ah-20261005-013020.md`
- `docs/specs/failure-group-f-ah-20261005-015947.md`
- `docs/specs/failures-json.md`
- `docs/specs/farm-other-repo.md`
- `docs/specs/farm-session-rows.md`
- `docs/specs/followup-todo.md`
- `docs/specs/guard-removal.md`
- `docs/specs/herdr-agent-identity.md`
- `docs/specs/herdr-ops-reviewer-tests.md`
- `docs/specs/human-input-notify.md`
- `docs/specs/human-input-stale.md`
- `docs/specs/idea-merge.md`
- `docs/specs/infra-failure-phase2.md`
- `docs/specs/infra-failure-phase3.md`
- `docs/specs/inv-ask-owner.md`
- `docs/specs/inv-outside-codex4.md`
- `docs/specs/inv-pr-landing6.md`
- `docs/specs/investigate-answers-file.md`
- `docs/specs/investigate-formal-spec.md`
- `docs/specs/investigate-one-role.md`
- `docs/specs/investigate-session.md`
- `docs/specs/investigate-tool.md`
- `docs/specs/lane-owned-not-forbidden.md`
- `docs/specs/lane-review.md`
- `docs/specs/local-main-pr-only.md`
- `docs/specs/main-sync.md`
- `docs/specs/overlap-lanes.md`
- `docs/specs/readmit-open-lane.md`
- `docs/specs/review-recheck.md`
- `docs/specs/row-replacement.md`
- `docs/specs/script-owned-herdr-ops.md`
- `docs/specs/session-claim-unchecked.md`
- `docs/specs/setup-command.md`
- `docs/specs/skill-commands.md`
- `docs/specs/sleep-timeout-spent-retry.md`
- `docs/specs/spec-bare-check.md`
- `docs/specs/start-check-git-ref.md`
- `docs/specs/start-check-path-guess.md`
- `docs/specs/start-check-program-body.md`
- `docs/specs/status-view.md`
- `docs/specs/t-ah-20261015-132553.md`
- `docs/specs/team-repo.md`
- `docs/specs/todo-drop.md`
- `docs/specs/todo-order.md`
- `docs/specs/todo-v3-after-landing.md`
- `docs/specs/tool-simplify.md`
- `docs/specs/work-placement.md`
- `harness/farm/close_lane.py`
- `harness/farm/controller.py`
- `harness/farm/integrate.py`
- `harness/farm/integrate.sh`
- `harness/farm/row_material.py`
- `scripts/land_records.py`
- `scripts/open_pr.py`
- `scripts/todo_v3.py`
- `skills/herdr-ops/scripts/_spec.py`
- `skills/herdr-ops/scripts/round.py`
- `tests/DELETED.jsonl`
- `tests/EVIDENCE.jsonl`
- `tests/test_pr_landing.py`


## Execution notes

- Lane 164840-1: `integrate.py` `pr_title()` gives `<Spec stem> (<lane>)`; an
  open lane PR whose title or body differs is patched to both.
- `scripts/open_pr.py open` patches the title and body of an open PR the
  branch already has instead of opening a second; `draft` keeps a body file
  already at the branch's path.
