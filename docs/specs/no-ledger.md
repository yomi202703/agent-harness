# Investigation bare checks read nothing under docs/ but the Spec, and report findings without kinds

## Scope

- Every bare check of an investigation, whether the owner's `/barecheck NAME`
  or a yolo agent's `idle` starts it, reads nothing under `docs/` but the
  current Spec. It runs the investigation review alone, on the current Spec
  with the Spec writing rules and web sources. Those are the inputs it had
  before `docs/specs/constrained-by.md` landed (main at `cd7892a27`, the
  commit before the merge of PR #426). The review itself differs from that
  commit only as the items below say: it runs on Claude from a working
  directory outside the checkout, and its findings carry no kind. The
  `SPEC_RULES` line it receives is again the one it received at that
  commit (below).
  - Between `cd7892a27` and main on 2026-11-28, only PR #426 changed
    `scripts/investigate.py`, `skills/barecheck/scripts/bare.py` and
    `skills/barecheck/reference/check.md`. The "Investigation review" part
    of `check.md` is the same at both, and PR #426 left the investigation
    review's tools, flags, answer form, placement and attempts as they
    were. So the review as it is now and as it was at that commit are one
    baseline, but for the `SPEC_RULES` id clause and the review labels in
    a failed check's record, which this work removes. Its findings are the investigation review's
  findings only, so the `[bare check]` message the investigate agent
  receives no longer shows how the Spec departs from recorded decisions.
  - Once the ledger copy and the ledger review are gone (below), the
    current Spec is the only file under `docs/` a bare check reads
    (2026-11-28). `review_spec` reads the draft from the investigation
    worktree and renders it with the fixed Constraints of
    `scripts/investigation-spec.md`. `SPEC_RULES` is text in
    `scripts/investigate.py`, and the review text is
    `skills/barecheck/reference/check.md`. The review session has no file
    tool: on Claude its tools are WebSearch and WebFetch in an empty
    working directory, and on Codex its shell is disabled.
  - Its web tools reach no repository's `docs/` either. agent-harness is
    private on GitHub (`gh repo view`, 2026-11-28), fainas has no remote,
    and MSprimary and TDF are private on Bitbucket (`is_private` true from
    the repository API, read with the credential
    `harness/farm/integrate.py`'s `bitbucket_credential` reads,
    2026-11-28). So `WebFetch` and Codex's web search stay as they are.
    A bare check publishes its report with `harness/workers/scripts/publish_report.py`,
    which renames a local file under the investigation directory and
    writes its receipt beside it. The report holds the investigation's
    name, the Spec's path, the check's state, its summary count and the
    time, and no finding. It is on no host either.
- On Claude, the investigation review runs from a working directory outside
  the checkout, as it does on Codex now. It sits in the scratch directory
  `codex_review_directory` makes, under the system temporary directory, or
  under `/tmp` when the system temporary directory or a directory above it
  holds a `.git`, whatever repository that is. On 2026-11-28 neither
  `/private/var/folders/.../T` nor `/private/tmp` had a `.git` in itself or
  above it. `bare` inherits the environment of the shell that ran `idle`.
  In the investigate agent's tab, which runs `idle` in a yolo
  investigation, `TMPDIR` was `/var/folders/.../T/` and Python's
  `tempfile.gettempdir()` gave that directory (2026-11-28), the one the
  probes above ran in. `bare-clones.txt` still
  records the Claude working directory, and the scratch directory is still
  removed when its attempt ends.
  - Claude Code's own state for that working directory is removed as it is
    now. `bare.py`'s `forget` removes the session's transcript under
    `~/.claude/projects` when the call ends. When the row ends,
    `harness/farm/row_material.py` removes, for each path
    `bare-clones.txt` lists, the project directory `close_lane`'s
    `claude_project_name` names and the temporary tree `claude_temp_dir`
    names. Both take any path: for a session started under
    `/var/folders/.../T/`, Claude Code named its project directory from the
    resolved `/private/var/...` path, as `claude_project_name` gives it for
    the path `bare-clones.txt` records (2026-11-28). The Claude ledger
    review is placed and cleaned up this way now.
  - The work does not change how Claude Code's local state is cleaned up:
    `forget` and the row-end removal serve every Claude call of a bare
    check, wherever it runs, as they do now. Of what Claude Code keeps
    beside `projects/`, `~/.claude/session-env/` held 1224 entries on
    2026-11-28, every one an empty directory, so a review leaves none of
    its text there.
  - A `claude -p` session leaves no project entry in `~/.claude.json` and
    no line in `~/.claude/history.jsonl`: on 2026-11-28 neither held an
    entry for the probe sessions started inside the checkout and under
    `/var/folders/.../T/`, or for any `investigate-bare-<hex>` scratch
    directory the Claude ledger review ran in.
  - Started inside the checkout, under the investigation directory, the
    review received the checkout's git status from Claude Code: its branch,
    untracked and changed paths such as `docs/specs/no-ledger.md`, and the
    latest commit subjects. `GIT_CEILING_DIRECTORIES`, which `bare.py`'s
    `call` sets to the working directory's parent, did not stop that
    (f-ah-20261128-160911). Started under the system temporary directory,
    the same session received no git status (Claude Code 2.1.332,
    2026-11-28).
  - No `GIT_DIR` or `GIT_WORK_TREE` points the review back at a checkout:
    neither `scripts/investigate.py` nor `bare.py` sets them, and the
    investigate agent's tab, which runs `idle` in a yolo investigation,
    held neither on 2026-11-28.
  - The owner's `/barecheck NAME` runs `idle` from the Bash tool of the
    session it is typed in: this tab for every check of this
    investigation, or the main session. On 2026-11-28 both running main
    sessions' processes (`claude --resume`) held `TMPDIR` as
    `/var/folders/.../T/`, the directory `getconf DARWIN_USER_TEMP_DIR`
    gives, and neither `GIT_DIR` nor `GIT_WORK_TREE`. No `sandbox` setting
    is set in `~/.claude/settings.json`, `~/.claude/settings.local.json`
    or agent-harness's `.claude/settings.local.json`, and agent-harness
    has no `.claude/settings.json` (2026-11-28), so the Bash tool runs
    unsandboxed and inherits that `TMPDIR`, as this tab's Bash did.
  - This replaces the in-checkout placement `scripts/investigate.py` keeps
    for the Claude investigation review ("Keep Claude's cleanup placement
    for the investigation review."), which is removed with that comment.
    The comment came with commit `fe20cc327` of the
    `docs/specs/bare-check-authority.md` lane, and no unit under
    `docs/decisions/units/` records that placement (searched 2026-11-28).
    No `.md` file outside `docs/decisions/`, `docs/specs/` and `_dev/`
    describes where the review runs (searched 2026-11-28).
  - The review's other context stays as `bare.py`'s `argv` sets it now.
    `--safe-mode` keeps CLAUDE.md from loading, and `--setting-sources ""`
    loads no user, project or local settings. Started with those flags,
    both inside the checkout and under the system temporary directory, the
    session reported no CLAUDE.md, AGENTS.md or auto memory in its context
    (Claude Code 2.1.332, 2026-11-28).
  - This replaces the part of d-ah-20261127-141626, the adoption of
    `docs/specs/constrained-by.md`, that added the superseded-citation step
    and the ledger review to the bare check. What
    d-ah-20261120-150547 (`docs/specs/bare-check-authority.md`) removed
    from the investigation check stays removed.
- The superseded-citation step is removed from `scripts/investigate.py`:
  `object_line`, `superseded_findings` and the import of
  `check_superseded_citations`. No bare check reports a
  `superseded-citation` finding.
- The copy of `docs/decisions/` from selected main is removed from
  `scripts/investigate.py`: `LEDGER`, `REGULAR_MODES`, `ledger_tree`,
  `write_ledger_copy` and `ledger_changes`. A bare check no longer reads
  selected main's tree, so `bare_check` no longer takes the repository
  root. `selected_main` stays for its other callers.
- The ledger review is removed:
  - from `scripts/investigate.py`: its run in `bare_check`, its brief
    `bare-ledger-brief.md` and its attempt answers `bare-ledger-N.json`,
    and the "ledger review" and "investigation review" labels that
    distinguish two reviews' failures in a failed check's record;
  - from `skills/barecheck/scripts/bare.py`: `LEDGER_KINDS`,
    `LEDGER_TOOLS`, `LEDGER_PROFILE`, `LEDGER_PATH`, `LEDGER_SCHEMA`,
    `ledger_prompt`, `codex_ledger`, `check_ledger`, the `ledger`
    parameters of `findings_of` and `call`, `argv`'s `restricted`
    parameter, and the `pattern` and `sources` parameters
    `file_source` and `answer_schema` gained for it. `parts` returns the
    three parts it returned before;
  - from `skills/barecheck/reference/check.md`: its "Ledger review" part.
    Its opening paragraph again says that for an investigation it sends
    "Investigation review", the Spec writing rules and the current Spec in
    a fresh session.
- `SPEC_RULES` in `scripts/investigate.py` goes back to the line it held
  before: "When a decision changes, Scope states the new behaviour, and
  names the decision's unit by its id when the ledger records one." becomes
  "When a decision changes, Scope states the new behaviour." That text
  reaches the investigate agent's brief and the investigation review, as
  `SPEC_RULES` does now.
  - The id clause was part of what d-ah-20261127-141626 adopted. It let the
    ledger review tell a deliberate change from one the Spec did not see.
    With no ledger review, the investigate agent is not asked to look up
    unit ids in the ledger.
  - Nothing else reads the unit ids a Spec names. `todo_v3.py`'s `admit`,
    which `/adopt` runs, and `scripts/check.py` parse no unit id from a
    Spec. `scripts/check_superseded_citations.py` reports a superseded
    unit a file cites, and needs no id named for a changed decision
    (2026-11-28).
  - The restored line is the one d-ah-20261120-123920 adopted, through
    `docs/specs/lane-decision-units.md`.
  - No tracked file outside `docs/decisions/`, `docs/specs/` and `_dev/`
    other than `scripts/investigate.py` holds the id clause (searched
    2026-11-28), so no `.md` file is rewritten for it.
- The module docstrings of `scripts/investigate.py` and
  `skills/barecheck/scripts/bare.py` again describe one investigation
  review, with no ledger copy, superseded-citation step or ledger review.
- The guard `skills/barecheck/scripts/tests/test_bare_failed_record.py`,
  which holds that a failed check's record lists both reviews' failures, is
  removed. Its line leaves `skills/barecheck/scripts/tests/EVIDENCE.jsonl`
  and a line for it is added to `tests/DELETED.jsonl` with the revision that
  held it, as each removed test is recorded there now, those of
  `skills/*/` directories included.
  - It is the only test that the removed code leaves without a purpose
    (searched 2026-11-28). The kept tests that reach `bare_check` set up
    the ledger copy only to get past it:
    `skills/barecheck/scripts/tests/test_investigation.py` stubs
    `selected_main` and `ledger_tree` and passes the repository root, and
    `tests/test_codex_workflow.py` commits a decision unit and answers the
    ledger review's Codex call. Those set-ups go with the code they serve,
    and the tests keep what they guard. No test holds an investigation
    finding's kind or the Claude review's placement inside the checkout.
- The investigation review is unchanged but for the restored `SPEC_RULES`
  line, which reaches it as `SPEC_RULES` does now, its Claude placement
  above and the finding kinds it no longer gives (below): its tools, Codex
  placement and attempts, and the rest of its review text and answer form,
  are those it has now.
  The opening paragraph of `skills/barecheck/reference/check.md` is not
  sent to it, since `bare.py`'s `parts` sends only the parts from
  "## Checking" on. A failed bare
  check still reports its failures and no findings; a completed one writes
  `bare-findings.json`, appends to `bare-history.json`, publishes its
  report and delivers the `[bare check]` message as now.
- The investigation review's findings carry no kind. It still reports
  what it reports now: the material choices and premises the Spec leaves
  open, found by searching the web for how comparable work is designed;
  conflicts within the Spec; concrete feasibility problems, including
  mismatches between the Spec's claims about outside tools and services and
  their official documentation; and violations of the writing rules. Each finding is
  its sentence, its Spec passage and its sources, with no class among
  them.
  - This replaces the part of d-ah-20261120-150547
    (`docs/specs/bare-check-authority.md`) that made the report distinguish
    open design choices from concrete findings and the agent's brief treat
    the two apart.
  - `skills/barecheck/scripts/bare.py`: `INVESTIGATION_KINDS` is removed,
    and `INVESTIGATION_SCHEMA` and `findings_of` take investigation
    findings with no `kind` field. As now, `findings_of` takes only a
    finding with exactly the form's fields, so an answer whose finding
    still carries `kind` is not the answer form and its attempt fails. No
    test supplies an investigation answer with a finding in it (searched
    2026-11-28). `findings_of` reads only a fresh answer: `bare` writes
    `bare-findings.json` and appends to `bare-history.json` without
    reading their findings back through it, so entries that carry a kind
    stay as they are. The agent's brief is delivered once, when `start`
    launches the agent, so an investigation started before this work
    lands keeps the brief it was given; its later bare checks deliver
    findings without kinds, which that brief's instruction to check each
    finding and fix it or ask the owner still covers. The implementation verification answer
    form and its `KINDS` stay as they are. The docstring no longer says the
    answer form "identifies open design choices".
  - `skills/barecheck/reference/check.md`, in its "Investigation review"
    part, rewrites two paragraphs to name no kind. The other paragraphs
    of that part already ask for open choices and premises, documentation
    mismatches and writing-rule violations, and stay as they are.
    - The paragraph that assigns `open-design-choice`, `contradiction`,
      `unworkable` and `spec-rule` becomes this text, which keeps what
      only it asks for:

      ```text
      Report concrete conflicts within the Spec, and concrete feasibility
      problems, including mismatches with external documentation.
      ```

    - The paragraph that says what each finding cites becomes:

      ```text
      Cite the relevant Spec passage for every finding using its supplied path,
      one-based line number counted from the start of the Spec, and literal text.
      For a conflict within the Spec, cite the conflicting passage as a source.
      For an open choice or premise, state the question to settle and why it
      matters, and cite a source only where the finding rests on one. For an
      external mismatch, cite the official documentation that establishes the
      mismatch. Cite web sources by HTTP or HTTPS URL and the text relied on.
      Return an empty findings list when you find none.
      ```
  - `scripts/investigate.py`'s `notify`: the report summary and the
    `[bare check]` message give one count, "N findings", in place of
    "N open design choices, M concrete findings". The rest of the message
    is as now. No test holds the old wording (searched 2026-11-28).
  - The investigate agent's brief in `scripts/investigate.py` treats every
    finding one way. Its paragraph on the `[bare check]` message becomes:

    ```text
    A message that begins with `[bare check] ` lists findings on the Spec.
    They are your starting point: check each finding yourself, using the
    repository, the web and the other tools this session holds, before
    acting on it, and write into the Spec nothing you have not confirmed.
    Act on each finding the owner's words, a source you read or existing
    behaviour settles; ask the owner about each one your own check cannot
    settle, including one nothing you reach backs up, saying what you
    checked and what you found.
    ```

  - Nothing else reads an investigation finding's kind: `notify`'s count
    is the only reader in the tree (searched 2026-11-28).
- `skills/barecheck/reference/check.md` is the only `.md` file outside
  `docs/decisions/`, `docs/specs/` and `_dev/` that describes the ledger
  review, the superseded-citation step or the investigation review's
  finding kinds (searched 2026-11-28). `skills/barecheck/SKILL.md`,
  `skills/investigate/SKILL.md` and `README.md` name the bare check without
  its inputs or finding kinds, and stay as they are.

## Preconditions

- On 2026-11-28 the owner chose that a bare check reads nothing under
  `docs/` but the Spec: 「decisionを読まないというかdocs/を読まないというか。
  specはもちろん読むぞ」.
- On 2026-11-28 the owner chose to restore the `SPEC_RULES` line without
  the id clause, to record no relation to d-ah-20261127-141626 or
  d-ah-20261120-150547, to run the
  Claude investigation review outside the checkout, and to keep the git
  status out by that placement alone, without
  `CLAUDE_CODE_DISABLE_GIT_INSTRUCTIONS`, to add no handling for a
  `/tmp` inside a git work tree, and to leave how a Claude review's
  session is kept or removed as it is, and the review's tools as they
  are.
- On 2026-11-28 the owner chose to drop the investigation review's
  classification of findings and keep what it reports, in this work:
  「そもそもなんでbareは未決とかconcreteとか考える必要があるんだこれいらないだろ」.

## Constraints

- The worker completes the work in the lane's worktree within the lane
  contract. The owner decides landing and irreversible operations.
- Decision units and relations are append-only. The ledger preserves earlier
  decisions as written when a later decision is linked to them.
- A worker's edits to the adopted Spec are limited to its Execution notes.

## Non-goals

- The work does not change `scripts/check.py`, which still runs
  `scripts/check_superseded_citations.py`, or the commit hooks.
- The work does not remove `scripts/check_superseded_citations.py`.
- The work does not change what `/adopt` requires.
- The work does not set `CLAUDE_CODE_DISABLE_GIT_INSTRUCTIONS` for the
  Claude review.
- The work does not change how a Claude review's session is kept or
  removed: it does not pass `--no-session-persistence` or run
  `claude purge`.
- The work gives the Claude review no tool beyond WebSearch and WebFetch,
  including none to read the large tool results Claude Code saves to
  files.
- The work adds no handling for a `/tmp` that itself lies inside a git work
  tree. `codex_review_directory` chooses the scratch directory's place as
  it does now.
- Neither the work nor its adoption records a `supersedes`, or any other,
  relation to d-ah-20261127-141626 or d-ah-20261120-150547.
