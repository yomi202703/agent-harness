# Configure the investigation and landing workflow per repository

## Scope

`scripts/setup_repo.py --hosting github|bitbucket|local` records the explicit
hosting choice in the target repository's `.agent-harness.json`.
`scripts/repo_policy.py` and the workflow tools use that repository's setting
to select the source of main and the PR and merge operations. The local
setting names `main` in a Git repository with no Git remote. It replaces
shape-only local setup and the farm's requirement for a GitHub or Bitbucket
setting. Setup before use replaces the startup rule in
`docs/specs/branch-lanes.md` item 1 that selected local `main` when
`.agent-harness.json` was absent. If the setting file is missing,
`scripts/investigate.py start` directs the caller to `scripts/setup_repo.py`
and stops before creating an investigation.

Setup supplies the repository's common check and initial decision unit when
needed, and `.gitignore` covers the farm runtime and record paths required by
`harness/farm/controller.py`. For a new local repository,
`scripts/setup_repo.py --hosting local` creates `main` with its initial
commit containing the setup files. When local `main` already has a commit,
setup lands its files through the local PR route. The main checkout is
registered with the farm after setup is on `main`.

| Repository setting | Source of main | Lane PR and merge |
| --- | --- | --- |
| GitHub | Freshly fetched main of the configured GitHub remote | The owner merges the PR on GitHub. The farm merges yolo lane PRs. Local main follows the remote. |
| Bitbucket | Freshly fetched main of the configured Bitbucket remote | The owner merges the PR on Bitbucket. The farm merges yolo lane PRs. Local main follows the remote. |
| Local Git | The repository's `refs/heads/main` | The farm records a local PR and automatically merges its checked candidate into local `main`. |

For a repository explicitly set up for local Git, automatic merge of ready
lane PRs replaces the yolo-only rule in `d-ah-20261111-124815`.

- **Idea, investigate, bare check and adopt.** The three settings use the
  same workflow. `scripts/todo_v3.py` records the idea, and
  `scripts/land_records.py` lands the records PR through the repository's
  configured route. `scripts/records.py carry` compares its stored records
  with the selected main and lands eligible records through that same route.
  `scripts/investigate.py start` creates `investigate/NAME` from the selected
  main, opens the investigate agent's herdr tab in
  `investigate-NAME` beside the main checkout, and prepares
  `docs/specs/NAME.md` in that worktree. The bare check reviews the current
  Spec against the investigation worktree and delivers its findings to the
  agent. Adoption requires a completed check of the current Spec, joins the
  selected main, and admits the Spec and its idea row on the investigation
  branch. `harness/farm/controller.py` and `harness/farm/open_lane.py` open
  the lane from that branch and worktree.
- **Readiness and landing.** `harness/farm/integrate.py` uses the same lane
  readiness checks for all three settings, including review and the common
  check for the judged commit and a trial merge against the selected main.
  `scripts/check_decision_records.py` identifies new decision units and
  relations against `refs/heads/main` for local Git and the configured
  remote-tracking main for GitHub and Bitbucket.
  A ready lane has one PR carrying the Spec, admission, implementation, and
  row and lane records. `scripts/repo_policy.py` and `harness/farm/integrate.py`
  apply initial publication confirmation (`publicationBase`) and outgoing
  history scans to the hosted publication route. The local route creates and
  merges its PR within the repository using the shared readiness checks.
- **Advancing local main.** For the local Git setting, the
  `reference-transaction` policy in `scripts/repo_policy.py` replaces the
  remote-tracking tip requirement with the local landing rule. Setup can
  create `refs/heads/main` at the initial setup commit. After that, `main`
  advances from the main commit used for the merge checks to the result of
  merging the exact head recorded in the local PR.
  With a hosted setting, the policy allows a fast-forward to the configured
  remote's main.
- **After landing.** The row records its outcome and the farm closes the lane
  in each setting. `harness/farm/controller.py` and
  `harness/farm/row_material.py` finish local cleanup from the merged local
  `main`, removing the completed lane's worktree, branch and runtime
  material. The local PR record remains available with the checked commit,
  review verdict, common check result and merge result. Remote main sync
  and remote PR and branch cleanup apply to the hosted settings.
- Document the standard hosting choice and local setup in `README.md`.
  Rewrite the startup and adoption descriptions in
  `skills/investigate/SKILL.md` and `skills/adopt/SKILL.md` to describe the
  repository settings and shared workflow, and update their reviewed
  `skills/investigate/scripts/script_ownership.json` and
  `skills/adopt/scripts/script_ownership.json` records to match. Update the
  corresponding command descriptions in `scripts/setup_repo.py`,
  `scripts/investigate.py`, `scripts/land_records.py`, and
  `harness/farm/integrate.py`.
- Rewrite the description of how setup updates `main` in
  `harness/global/CLAUDE.md` to cover the local initial commit, local setup
  PRs, and hosted setup PRs. Regenerate `harness/generated/AGENTS.md` from
  that source with `scripts/render_harness.py`.
- Rewrite `harness/leak-check/reference/new-repository.md` so the first-commit
  audit is in place before local setup creates the initial commit, and the
  guide identifies setup as the operation that creates that commit.

## Preconditions

- The owner chose a shared workflow for GitHub, Bitbucket, and local Git,
  configured per repository, and authorised automatic merge for local PRs.
- The owner set GitHub as the standard hosting choice. The owner directed
  that Bitbucket and local Git be considered on an explicit request or when
  the repository's circumstances make GitHub difficult to use.
- The owner required repository setup before investigative work starts.

## Constraints

- The worker completes the work in the lane's worktree within the lane
  contract. The owner decides landing and irreversible operations.
- Decision units and relations are append-only. The ledger preserves earlier
  decisions as written when a later decision is linked to them.
- A worker's edits to the adopted Spec are limited to its Execution notes.

## Follow-ups

- After the workflow changes land, have the owner start an investigation for
  a recorded idea in an already configured local Git repository with no Git
  remote and confirm that its herdr tab opens, its separate worktree starts
  at the repository's local `main` commit, and the Spec draft is in that
  worktree.

## Execution notes

- Local PR records live in `agent-harness-local-prs/` in the common Git
  directory. The reference-transaction hook checks the recorded base, source
  head and candidate before main advances. The merge route records the exact
  checked candidate. Opening a session PR records a candidate for review.
- Hosted landing retains the yolo and records routes, including the updates
  to idea and discard records in d-ah-20261115-025426 and d-ah-20261117-153314.
- A disposable repository with no remote exercised setup, idea and record
  landing, investigation and adoption with stubbed herdr and Supervisor
  handoffs, and automatic landing and cleanup of a non-yolo lane after main
  advanced. It also verified refusal of a failed common check and an
  unrecorded merge candidate.
- An eligible local PR whose base has moved goes through readiness again
  before merging. The controller escalates a failed preparation check and
  logs an unreadable main as a stop without a verdict. Under the queue lock,
  the farm reads the latest row record
  across main, the controller's store and the lane worktree. Ended-row
  cleanup closes the local PR even when a process still holds the worktree.
  The merge requires the recorded candidate and the main commit it was
  checked against.
- After-merge cleanup stops the lane's workers, driver and round before
  removing its worktree, branch and runtime. In all three settings, an
  incomplete close is recorded in the row's leftover file for retry,
  including when a live session holds the Claude project. A foreign Claude
  project is kept while cleanup of the lane's own material proceeds. The
  shared close does not queue a controller pass. Closing a dropped lane's local PR
  releases its candidate ref. Hosted cleanup deletes the remote lane
  branch only when its advertised tip is in local main.
- The owner merges a local session PR with `scripts/open_pr.py merge NUMBER
  --head COMMIT`. It runs the common check at the recorded merge candidate
  and advances main through the same reference-transaction policy.
  Record carry uses the selected main's
  records together with the controller's stored records to determine lane
  eligibility.
- The local route runs the common check on the exact trial-merge candidate
  before recording it, and local auto-merge applies the controller's
  replacement hold. The records route refuses `investigate/` and `lane/`
  branches. Ended-row cleanup leaves every lane the shared close handled to
  it, the close reruns while the lane's Claude project remains, and a
  project another cwd owns is kept without its live session holding cleanup.
