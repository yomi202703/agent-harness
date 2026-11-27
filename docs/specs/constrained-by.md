# Investigation bare checks report the decisions a Spec conflicts with

## Scope

- Every bare check of an investigation, whether it is started by the owner's
  `/barecheck NAME` or by a yolo agent's `idle`, does more than review the
  Spec. It also finds the recorded decisions that the current Spec
  conflicts with, and the investigate agent receives them in the same
  `[bare check]` message, before `/adopt`. A conflict is reported in two
  ways:
  - a Spec that cites a superseded decision unit without naming its
    successor, as `docs/specs/decisions-json.md` did when its lane's
    `scripts/check.py` stopped it (f-ah-20261114-032003);
  - a Spec that requires a change a current decision forbids, as
    `docs/specs/failures-json.md` required changing committed failure
    records that d-ah-20261005-013713 makes append-only, which the lane's
    commit hook refused (f-ah-20261104-015022).

  The goal: for an investigation, a Spec that does either is reported to
  the investigate agent by the investigation's own bare check, rather than
  first being stopped by a lane's check or hook. A superseded citation is
  found by a fixed rule. A forbidden change is found by the ledger
  review, which is a model's search of the ledger, so which conflicts it
  names can differ from run to run and between runtimes. That search is
  a best effort on each run: a run can miss a conflict, and a lane's
  checks and hooks stay as they are behind it (Preconditions). On the
  two cases:
  - on the rendered text of `docs/specs/decisions-json.md`, the
    superseded-citation step reports a `superseded-citation` for
    d-ah-20260730-018, which d-ah-20260730-037 superseded;
  - on the rendered text of `docs/specs/failures-json.md`, the ledger
    review searches the ledger for the decisions it conflicts with and
    reports those it finds as `decision-conflict`s. Preconditions records
    what the probes of that search reported.

  A Spec whose Scope names a unit by its id and states the behaviour that
  replaces it is changing that decision. It is not a Spec that requires a
  change a decision forbids.
- `SPEC_RULES` in `scripts/investigate.py` asks for this before any check
  runs. Its line "When a decision changes, Scope states the new
  behaviour." becomes "When a decision changes, Scope states the new
  behaviour, and names the decision's unit by its id when the ledger
  records one." That text reaches the investigate agent's brief and the
  investigation review, as `SPEC_RULES` does now.
  - The old line is part of what d-ah-20261120-123920 adopted: the
    adoption of `docs/specs/lane-decision-units.md`, whose Scope set
    "When a decision changes, Scope states the new behaviour." This work
    replaces that part of it with the line above and leaves the rest of
    that Spec's rules as they are.
  - A change of behaviour that no unit records has no id to name. The
    ledger review cites only units, so it reports no `decision-conflict`
    for that change.
  - No tracked file outside `docs/decisions/`, `docs/specs/` and `_dev/`
    other than `scripts/investigate.py` holds the old line (2026-11-27),
    so no `.md` file is rewritten for it.
- Each bare check reads one ledger. It is `docs/decisions/` as the
  repository's selected main holds it, in the commit that
  `scripts/investigate.py`'s `selected_main` resolves when the check
  starts. `adopt` merges selected main as it resolves at adoption, which
  may be a later commit; the bare check does not re-judge against it
  (Non-goals).
  - The check writes a copy of that `docs/decisions/` at the same relative
    path, `docs/decisions/`, inside a scratch directory of its own. The
    superseded-citation step reads that copy.
  - The copy holds exactly what that commit holds under `docs/decisions/`.
    A part the commit lacks, such as `docs/decisions/relations/`, is
    absent from the copy, and its absence is not a failure.
    `check_superseded_citations.py`'s `supersessions` already returns no
    supersessions for a missing relations directory, so the step then
    finds nothing, and the ledger review reads what the copy holds.
  - Each ledger review attempt reads a fresh copy of the same commit, in a
    scratch directory of the attempt's own (below).
- `scripts/investigate.py` finds superseded citations itself, with no model
  session:
  - It imports `supersessions` and `names` from
    `scripts/check_superseded_citations.py`. `supersessions` takes a
    relations directory, here the copy's `docs/decisions/relations`, and
    `names` takes any text, here the rendered Spec the bare check reviews.
    So an untracked draft is judged as that check judges a tracked live
    file.
  - When the Spec cites a superseded unit and names none of the units that
    superseded it anywhere in its text, each line that cites the unit is
    one finding of kind `superseded-citation`, as that check reports a
    file. As in that check, a `partial` supersession counts as a `whole`
    one.
  - The finding's passage is that Spec line. Its sources are the `object`
    lines of every `supersedes` relation file that names the unit as its
    object. Each is cited by its path relative to the copy's root,
    `docs/decisions/relations/<file>`, which is the same path in the
    repository, so it still points at the relation after the scratch
    directory is removed.
  - For a unit superseded in part, the two parts ask different things,
    and the agent can meet both. A citation of the unit names its
    successors (superseded-citation). A Scope that conflicts with the part
    the successors left standing is a `decision-conflict` (ledger review).
- A ledger review runs as part of each bare check. It is a fresh session on
  the investigation's runtime (Claude or Codex), separate from the
  investigation review.
  - This changes part of what d-ah-20261120-150547 adopted, which is
    `docs/specs/bare-check-authority.md`. That Spec removed the
    repository snapshot and the look-up of past decisions from the
    investigation check.
  - The investigation review keeps both removals. The bare check now
    also reads the ledger, through this separate review.
  - Working directory: the attempt's scratch directory, which holds the
    copy. On both runtimes it is outside any checkout, in the system
    temporary directory as `codex_review_directory` places the Codex
    scratch, so no `.gitignore` hides the copy from Grep, Glob or a shell
    search.
    `bare-clones.txt` records the Claude working directory, as it does
    now. Each scratch directory, with its copy, is removed when its
    attempt or step ends, as the existing reviews' temporary directories
    are.
  - Inputs: the ledger review's text and the rendered current Spec. The
    copy is its only repository material, and it is given no index or
    precomputed set of current units. It is not asked to search the web.
  - Search: the review searches the copy for the units that govern what
    the Spec changes. It searches by the paths, decision ids and terms the
    Spec names, and by other words for the behaviour the Spec changes,
    since a unit may record a decision in words the Spec does not use.
    It does not read every unit.
  - Model and effort: those the existing reviews use on each runtime. On
    Claude, `bare.py`'s `argv` pins Opus at high effort. On Codex, the run
    passes `review=True`, so `codex_client`'s `MODEL` runs at its
    `REVIEW_EFFORT` (`high`).
  - Claude: built with `skills/barecheck/scripts/bare.py`'s `argv`, as the
    other reviews are, with `--tools Read,Glob,Grep` and `--restricted`.
    - `--tools` gives the review Read, Glob and Grep as its file tools,
      and no web or shell tool. Glob comes with Read, as it does in
      `bare.py`'s implementation verification tools.
    - `argv` already passes `--strict-mcp-config` and `--safe-mode`, so no
      MCP server and none of its tools load.
    - `--restricted` keeps the file tools inside the working directory.
  - Codex: a run through `exec_argv(access=ISOLATED)` under a profile from
    `harness/workers/scripts/codex_client.py`'s `isolated_profile`.
    - Codex has no Read or Grep tool. It reads through its shell, using
      inspection commands such as `grep` and `sed`, which sit in
      `/usr/bin` and run under the profile below (Preconditions). The
      text names them rather than `rg`, which runs under the profile only
      because it shares the `/opt/homebrew` prefix that `isolated_profile`
      grants for the codex binary on this machine.
    - The profile's only readable and writable root is the scratch
      directory. Besides that root, `isolated_profile` grants only the
      reads it always grants: `:minimal` and the codex binary's prefixes.
      So the shell runs, reads elsewhere are closed, and network is off.
      The root is writable because `isolated_profile` requires the working
      directory among its writable paths; the change check below catches
      a write anywhere in it.
    - It runs under a `HOME` and a `CODEX_HOME` of its own, the latter
      holding only a link to the owner's login, as `prompt_only` sets up
      with `_prompt_environment`. So the owner's own `AGENTS.md`, config,
      skills under `$HOME/.agents/skills` and hooks do not load.
    - Both homes sit beside the scratch directory, outside it, as
      `prompt_only` places them beside its working directory. So what
      Codex writes there is outside the change check.
    - Both homes are removed with the attempt, whatever its outcome, as
      `prompt_only` removes every directory its call made. Removal removes
      the link, not the owner's login. When Codex refreshed the login
      during the attempt, `_keep_refreshed_login` first writes it back
      over the owner's, as `prompt_only` does.
    - It passes `-c web_search="disabled"`, as `PROMPT_ONLY_ARGS` does.
      Unlike `prompt_only`, it keeps the shell, so the review can read the
      copy.
    - The scratch directory is outside any checkout, as the investigation
      review's Codex scratch from `codex_review_directory` is.
      `exec_argv` passes `--skip-git-repo-check` for every access mode, so
      Codex runs there.
  - Findings: each passage of the Spec's Scope that requires a change a
    current decision forbids is one finding of kind `decision-conflict`.
    - A current unit forbids what contradicts its `choice` and what it
      lists among its `rejected` alternatives. A passage requires such a
      change when what it requires does either.
    - A passage that departs from a unit in a way neither of those covers
      is not a finding.
    - Its passage is that Spec line.
    - Its sources are the lines of files under `docs/decisions/units/` and
      `docs/decisions/relations/` that establish the conflict. They are
      cited with those paths, which are the same in the copy and in the
      repository.
    - The answer form checks the shape of each source, as the existing
      answer forms do. A source's path must match
      `^docs/decisions/(units|relations)/`, as the existing web source's
      URL must match its pattern. The form describes the path as relative
      to the working directory, as the existing file source describes its
      path as relative to the tree to check.
    - An answer whose source does not match, such as one citing the
      scratch directory's absolute path, is not the answer form. Its
      attempt fails, as `bare.py`'s `findings_of` fails an attempt whose
      web source does not match its pattern now. Nothing rewrites such a
      path, including a `./` prefix: rewriting it would be the automatic
      recovery d-ah-20261018-042132 rules out.
  - Current decisions: the review follows `supersedes` relations from
    object to subject to the current answer, as `scripts/new_decision.py
    show` does. A unit a `whole` supersession replaces is not current, and
    a `partial` one leaves the rest of its object standing. A `supersedes`
    relation with no `extent` is read as `partial`, as `new_decision.py`'s
    `extent` and `harness/global/reference/governance-decisions.md` read
    it.
    - For a partly superseded unit, the review reads the unit in full
      beside its successors, and each relation's `description` or `note`
      where it has one. It treats as standing what the successors do not
      replace. `new_decision.py show` prints such a unit the same way and
      leaves that reading to its reader. The ledger has no field naming
      the replaced part, so the review adds none.
    - The review also follows `constrained-by` relations from a decision
      that governs the work, as their `subject`, to their `object`s. Those
      are the decisions that narrowed it, since
      `harness/global/reference/governance-decisions.md` defines
      `constrained-by` as "object narrowed subject's options".
    - It follows them from every unit it reaches this way, with no limit
      on how many relations deep. Following them only leads the review to
      units: a unit it reaches is a source only when it is current under
      the `supersedes` rule above, like any other unit.
    - It does not follow `enabled-by` relations, whose object only "made
      subject possible".
    - A unit's other fields, such as the `follow-up (...)` notes, `defect-N`,
      `spec_ref` and `todo-done` fields some units carry (Preconditions),
      are neither its `choice` nor its `rejected`. So by these rules they
      change neither what the unit forbids nor whether it is current.
    - The review reads only the ledger. So a unit that no `supersedes`
      relation names is current, even when a landed Spec replaced it
      without one being recorded. (`docs/specs/bare-check-authority.md`
      did record one: `r-ah-20261120-151120`, by which
      d-ah-20261120-151115 supersedes d-ah-20261109-030817, extent
      `whole`.)
  - Not reported: a passage where the Spec's Scope names the unit by its
    id and states the behaviour that replaces it, or replaces the part of
    it the passage changes.
    - The id lets the review tell a deliberate change from one the Spec
      did not see, as `docs/specs/bare-check-authority.md` named
      `d-ah-20261109-030817` for the rule it retired.
    - So a passage that requires what a current unit forbids, and does
      not name that unit by its id, is a finding. That is the one test
      above, not a second one.
  - A `decision-conflict` counts as the ledger review reports it, from its
    one pass.
  - The review changes nothing in its copy.
    - Each attempt's change check compares the whole scratch directory
      with that commit's `docs/decisions/`. The directory must hold the
      copy unchanged and nothing else.
    - The copy is written from the commit's tree: each file is the bytes
      of its blob, as `git cat-file blob` gives them, with no
      `.gitattributes` attribute, filter or line-ending conversion
      applied. So it holds that tree's files, byte for byte, and the
      directories that hold them, and no empty directory. (`git archive`
      would apply `export-ignore`, `export-subst` and line-ending
      attributes; none of the three repositories' `.gitattributes` sets
      the first two, but the copy does not rest on that.)
    - The check compares the paths of every file, directory and link in
      the scratch directory, and each file's bytes, with that tree.
    - A tree entry under `docs/decisions/` that is not a regular file, such
      as a symlink or a gitlink, is not copied. The copy step fails, and
      so the bare check fails, naming the entry (Preconditions). A
      path added, removed or changed in kind, or a file whose bytes
      differ, is a change. Modes and timestamps are not compared, as the
      investigation review's check now looks only at which entries its
      directory holds.
    - A failed change check fails the attempt, as a file written in the
      investigation review's empty working directory fails that attempt
      now.
- Text that describes the bare check changes as follows:
  - `skills/barecheck/reference/check.md` gains the ledger review's text as
    its own part beside "Investigation review".
    - That part, under the heading "Ledger review", is this text, which
      states this Scope's rules for the ledger review:

      ```text
      Your working directory holds `docs/decisions/`, a read-only copy
      of a repository's decision ledger: one JSON unit per decision
      under `docs/decisions/units/` and one JSON relation per edge
      under `docs/decisions/relations/`. It is your only repository
      material. Read only; change no file. If your runtime uses the
      shell to read files, use inspection commands such as `grep` and
      `sed`.

      Review the `## Scope` of the Spec supplied at the end of this
      prompt against the ledger. Do not judge `## Preconditions`,
      `## Non-goals` or `## Follow-ups`. Report each Scope passage that
      requires what a current unit forbids: what contradicts the
      unit's `choice`, or what the unit lists among its `rejected`
      alternatives. A passage that departs from a unit in a way
      neither of those covers is not a finding.

      Find the units that govern what the Spec changes by searching
      the ledger for the paths, decision ids and terms the Spec names,
      and also by other words for the same things. Do not try to read
      every unit.

      Current decisions: follow `supersedes` relations from object to
      subject to the current answer. A unit a `supersedes` relation
      with `"extent": "whole"` names as its `object` is not current. A
      `partial` supersession, and a `supersedes` relation with no
      `extent`, which is read as `partial`, leaves the rest of its
      object standing: read the object in full beside its successors,
      and each relation's `description` or `note` where it has one,
      and treat as standing what the successors do not replace. A unit
      that no `supersedes` relation names is current.

      For a decision that governs the work, also follow
      `constrained-by` relations where it is the `subject` to their
      `object`s: those decisions narrowed it. Follow them from every unit you
      reach this way, with no limit on depth. A unit you reach is a
      source only when it is current. Do not follow `enabled-by`
      relations.

      Do not report a passage where the Spec's Scope names the unit by
      its id and states the behaviour that replaces it, or replaces
      the part of it the passage changes.

      Each finding's passage is the Spec line; its sources are the
      lines of files under `docs/decisions/units/` or
      `docs/decisions/relations/` that establish the conflict, cited
      with those paths.
      ```

    - It is the text the fifth set of probes in Preconditions ran on both
      runtimes, with the ledger review's answer form. Its reading sentence
      follows the one the "Checking" part already gives a runtime that
      reads files with the shell.
  - The opening paragraph of `skills/barecheck/reference/check.md` now
    says only that an investigation sends "Investigation review", the Spec
    writing rules and the current Spec. It is rewritten to also name the
    ledger review and the superseded-citation findings.
  - `skills/barecheck/scripts/bare.py` sends that part with the rendered
    Spec. It gives the ledger review an answer form of its own, which
    accepts only `decision-conflict` findings with file sources. The
    investigation review's answer form and kinds stay as they are.
  - The `bare.py` and `scripts/investigate.py` module docstrings describe
    the ledger review beside the investigation review.
  - No other `.md` file outside `docs/decisions/`, `docs/specs/` and `_dev/`
    describes what an investigation's bare check reads or reports: its
    finding kinds, its report or `[bare check]` message, or when a yolo
    agent's checking ends (searched 2026-11-27).
    `skills/barecheck/SKILL.md` and `skills/investigate/SKILL.md` name the
    bare check and say its findings reach the agent's tab, without its
    inputs or kinds. `README.md` and
    `skills/codex-ops/reference/codex-manual.md` say only that Codex bare
    checks use `gpt-6.2-sol` at `high`, which the ledger review on Codex
    also does through `review=True`. They all stay as they are.
- The investigation review is unchanged but for the revised `SPEC_RULES`
  line above, which it receives as it receives `SPEC_RULES` now. It still
  reads the current Spec as its only repository material, with web tools,
  and it still makes the findings `docs/specs/bare-check-authority.md`
  gave it.
  - `skills/barecheck/reference/check.md` already confines its
    rule check to "violations you can establish from its text". Whether
    the ledger records a unit cannot be established from the Spec's text,
    so the investigation review does not judge that clause. Only the
    ledger review bears on it: a Scope that requires what a current unit
    forbids, without naming that unit by its id, is a `decision-conflict`
    the ledger review can report. Its search is a best effort, so a
    missing id can go unreported. A change that departs from a unit
    without contradicting its `choice` or `rejected` draws no finding.
- The rest of the bare check treats the new findings like its existing
  ones:
  - A bare check first writes the copy and runs the superseded-citation
    step. When either fails, the bare check is `failed` and neither review
    runs, since a failed bare check reports no findings (below).
  - Otherwise it runs both reviews:
    - Each review has the bare check's existing number of attempts.
    - Each call has the existing `BARE_TIMEOUT`, as every call of a bare
      check does (Preconditions). No turn or spend limit is added.
    - A ledger review attempt whose fresh copy cannot be written is a
      failed attempt.
    - The two reviews run one after the other on both runtimes, as the
      bare check's calls run one at a time now. Both use the owner's one
      login on their runtime. On Codex the ledger review writes a
      refreshed login back over it, and OpenAI's guidance for `auth.json`
      is "one `auth.json` per runner or per serialized workflow stream"
      and "Do not share the same file across concurrent jobs"
      (https://learn.chatgpt.com/docs/auth/ci-cd-auth.md, read
      2026-11-27). They run in either order, by the implementer's choice.
      When the first fails, the bare check is `failed` and the second does
      not run, as neither review runs after the copy or the
      superseded-citation step fails. The order changes only which
      review's time is spent before such a failure; the findings of a
      completed check are reported in the fixed order below either way.
    - The Spec is rendered once, when `bare` starts, as `bare` reads it
      once now with `review_spec`. The superseded-citation step and both
      reviews read that one text, and the check records its SHA-256 as
      `spec_sha256`, the Spec `/adopt` compares against. An edit made while
      the check runs reaches none of them.
    - Nothing waits on a bare check with a limit of its own. `idle`
      starts `bare` as a detached process and returns at once, and the
      result reaches the agent's tab as the `[bare check]` message
      (Preconditions). A check that runs its reviews one after the other
      takes longer and is otherwise the same.
  - One bare check's findings are the superseded-citation findings, the
    ledger review's findings and the investigation review's findings, in
    that order.
  - They are written to `bare-findings.json` and appended to
    `bare-history.json` as one run.
  - In the published report and the `[bare check]` message, they count as
    concrete findings, beside the open design choices.
  - A bare check completes only when the copy, the superseded-citation
    step and both reviews complete. Otherwise its state is `failed`.
    - Its record lists each failure.
    - Its `[bare check]` message reports the failures and no findings, as
      a failed bare check's message does now.
    - `bare-findings.json` is written only by a completed check, as it is
      now.
    - So a ledger review that fails, by timing out or otherwise, also
      withholds the investigation review's findings from that check, as a
      failed bare check reports no findings now. Reporting the findings of
      the parts that completed when another part failed would be a
      fallback no one asked for (d-ah-20261018-042132). Only a completed
      check can end a yolo agent's checking, and only when it finds
      nothing.
  - The yolo brief's existing "Stop when a bare check of the current Spec
    finds nothing" covers the new findings, so a yolo agent keeps checking
    while any of them remains. One completed bare check that finds
    nothing ends its checking, as it does now for the investigation
    review's single pass.
  - A `decision-conflict` the investigate agent judges false is handled
    as any concrete finding is now. The brief `scripts/investigate.py`
    writes tells the agent to check each finding, fix those the owner's
    words, a source or existing behaviour settles, and ask the owner the
    rest. The same brief already says "Put in the Spec only what the
    owner's words, a source you read or existing behaviour leads to." So
    the agent cannot name a unit by its id and state a replacement only
    to clear a finding: that would write a decision change nothing led
    to. It asks the owner instead. The owner may then type `/adopt`, which
    requires only that the latest bare check read the current Spec
    (Non-goals).
  - A `decision-conflict` that one check reports and a later one does not
    has still reached the agent, and is handled before that later check
    runs. The yolo brief tells the agent to run `idle` "again after you
    have fixed findings", and to fix each concrete finding the owner's
    words, a source or existing behaviour settles and ask the owner the
    rest. So each finding of a check is fixed or put to the owner before
    the next check starts, as investigation review findings, which also
    vary from run to run, are now.

## Preconditions

- On 2026-11-26 the owner chose a separate ledger review. The owner
  preferred it to a check limited to superseded citations, and to giving
  the investigation review back the repository snapshot that
  `docs/specs/bare-check-authority.md` removed from it. In the option the
  owner chose, the ledger review's material is the Spec and a copy of
  main's `docs/decisions/`, and nothing else, and it named Read and Grep
  as the way the review reads the copy. On 2026-11-27 the owner accepted
  Read, Glob and Grep on Claude, and on Codex a shell confined to a
  writable scratch directory whose writes fail the attempt.
- On 2026-11-26 the owner chose to record no relations for the decisions a
  bare check finds.
- On 2026-11-27, shown the second probe set below, the owner chose to
  give `decision-conflict`s no second check before they reach the
  investigate agent. One the agent judges false goes to the owner, who
  may `/adopt` regardless.
- On 2026-11-27, shown that the Claude probe with every rule reported
  `docs/specs/failures-json.md` through d-ah-20261026-035402 and not
  d-ah-20261005-013713, the owner chose that the goal is met when a
  Spec that requires a forbidden change is reported at all. The check
  need not name the decision a lane's check or hook enforces; those stay
  as they are (Non-goals).
- On 2026-11-27 the owner chose that an investigation checks only the
  investigated repository's own ledger, also outside agent-harness.
- On 2026-11-27 the owner chose that the ledger review is a best-effort
  search on each run, not a promise that every run reports a conflicting
  Spec. Only the superseded-citation step is a fixed rule.
- Of the 160 `supersedes` relations on main on 2026-11-27, 152 have no
  `extent`, 7 are `partial` and 1 is `whole`. Eleven of the 160 carry a
  `description` or a `note`.
- On 2026-11-27 every entry under `docs/decisions/` on the main of this
  repository (1449), MSprimary (592) and TDF (407) was a regular file,
  mode `100644`.
- On 2026-11-27 every unit on the main of this repository (1097), MSprimary
  (359) and TDF (330) parsed as JSON and carried `choice` and `rejected`.
  No unit carries a status, withdrawn or similar field. 18 MSprimary units
  and 2 units here, and 1 in TDF, carry extra fields beyond the
  documented ones (`follow-up (...)` notes, `defect-N`, `spec_ref`,
  `todo-done`).
- d-ah-20261018-042132, current on main, holds the harness-wide rule that
  an agent adds no behaviour the Spec or an existing contract does not
  lead to, "including unrequested exception handling, retries,
  fallbacks, automatic recovery and input limits, and a failure is not
  hidden".
- The owner's `/barecheck NAME` runs the same `investigate.py idle --name
  NAME`, as `skills/barecheck/SKILL.md` instructs, so it starts the
  same detached `bare`.
- `scripts/investigate.py`'s `idle` starts `bare` with `subprocess.Popen`
  in a new session and returns `{"state": "checking"}` without waiting.
  Nothing in `idle` or `bare` limits the whole check's time; only each
  call has `BARE_TIMEOUT`.
- Every repository an investigation can start in has passed
  `scripts/setup_repo.py`, since `investigate.py start` refuses a root
  without `.agent-harness.json`. Setup commits a first decision unit
  under `docs/decisions/units/` when the ledger holds none. On 2026-11-27
  the main of this repository and of each repository listed in
  `_dev/farm/repositories` (MSprimary: 359 units, 230 relations; TDF:
  330 units, 76 relations) held both `docs/decisions/units/` and
  `docs/decisions/relations/`.
- `check_superseded_citations.py` reads any unit id of the form
  `d-<prefix>-<date>-<number>` and any relation file named `r-*.json`. On
  2026-11-27 its `supersessions` read 100 supersessions from MSprimary's
  main and 50 from TDF's, whose ids all use the `d-ah-` and `r-ah-`
  prefixes.
- On 2026-11-13 the owner set that each `claude` call of a bare check gets
  the whole `BARE_TIMEOUT`, as `scripts/investigate.py` records beside the
  constant. `bare_check` passes the same `BARE_TIMEOUT` to the
  investigation review on Codex too.
- Ledger facts Scope relies on, read on main on 2026-11-26 and 2026-11-27:
  - d-ah-20261120-123920 records the owner's adoption of
    `docs/specs/lane-decision-units.md`, whose Scope set the `SPEC_RULES`
    line "When a decision changes, Scope states the new behaviour." No
    relation names it, so it is current. The line reached
    `scripts/investigate.py` in commit 241c9d8c5 (2026-11-20).
  - d-ah-20261120-150547 is the unit that records what
    `docs/specs/bare-check-authority.md` set for the bare check. No unit's
    text holds "repository snapshot", "sole repository material" or "look
    up past decisions". d-ah-20261120-151115, recorded in the same work,
    answers "Should agent-harness retain a repository-wide rule on
    exceptional cases ...", not what the bare check reads.
  - `r-ah-20260730-015` is a `supersedes` relation with subject
    d-ah-20260730-037 and object d-ah-20260730-018.
    `docs/specs/decisions-json.md` cites d-ah-20260730-018 at line 163 and
    nowhere names d-ah-20260730-037. Run on its text,
    `check_superseded_citations.py`'s `supersessions` and `names` give
    that one pair.
  - d-ah-20261005-013713 is current: `new_decision.py show` prints "same
    as looked up", and the only relations naming it as object are
    `enabled-by`. `docs/specs/failures-json.md` does not name it.
  - Units and relations reach main as `scripts/new_decision.py` lands them
    from a main checkout. `repo_policy.selected_main` fetches the hosted
    main fresh on each call (`origin/main` for agent-harness, where
    landing merges the record's PR), or reads `refs/heads/main` for a
    local repository, which landing fast-forwards. So the decisions the
    owner records during an investigation are on selected main once
    landed.
  - The ledger's unit files are about 3.7 MB, which is why the review
    searches rather than reads every unit.
- Tool premises probed on this machine on 2026-11-26:
  - Claude Code 2.1.332, with `bare.py`'s flags and `Read` allowed by its
    bare name: a read of a file outside the working directory returned
    the file. With `--restricted` added, the same read was denied as
    outside the working directory.
  - With `--restricted` and `--tools Read,Glob,Grep`, Glob and Grep both
    ran on this macOS machine and found files in subdirectories of the
    working directory. Given the parent of the working directory as their
    path (2026-11-27), both were refused: "is outside ... --restricted
    confines the file tools to the working directory".
  - On 2026-11-27, Claude CLI 2.1.332 with the same flags, started in a
    directory `tempfile.mkdtemp()` made under the system temp directory
    (`/var/folders/.../T/`, reached through the `/var` to `/private/var`
    link), found and read a unit file under `docs/decisions/units/` there
    with Glob, Grep and Read, and none was refused.
  - codex-cli 0.171.0, with `_prompt_environment`, an `isolated_profile`
    profile, `exec_argv(access=ISOLATED)` and `-c web_search="disabled"`:
    - `grep -r`, `rg` (`/opt/homebrew/bin/rg`) and `sed -n` each read a
      file in the copy (2026-11-27 for `rg` and `sed`);
    - `cat` of a file outside the scratch directory gave "Operation not
      permitted";
    - `$HOME/.codex/config.toml` was the run's own, which did not exist;
    - `curl` could not resolve its host.
  - This machine has no `/etc/codex`.
  - This machine has no local Claude Code managed settings. There is no
    `/Library/Application Support/ClaudeCode/` and no
    `/Library/Managed Preferences/`, and the `com.anthropic.claudecode`
    defaults domain does not exist. The `com.openai.codex` defaults domain
    holds no `requirements_toml_base64` (2026-11-27).
- A first set of ledger review probes ran once on each runtime on
  2026-11-27. It used a draft of the ledger review's text that lacked
  three rules this Scope states: searching by other words, judging Scope
  only, and reading "forbids" as a unit's `choice` and `rejected`. It ran
  `docs/specs/failures-json.md` over a copy of `origin/main`'s
  `docs/decisions/` (1096 units).
  - Claude (Opus at high effort) finished in 164 seconds and 42 turns.
    It reported five conflicts, citing d-ah-20261005-013713,
    d-ah-20261026-035402 and d-ah-20261007-005440.
  - Codex (`review=True`) answered within the probe command's own
    600-second limit. Among its findings, one cited
    d-ah-20261005-013713.
  - Each scratch directory was unchanged afterwards, and Codex's homes sat
    outside it.
- A second set ran on 2026-11-27 with a text that states every rule of the
  ledger review in this Scope, over a copy of `origin/main`'s
  `docs/decisions/` (1097 units). Each runtime ran it on two Specs.
  - On `docs/specs/failures-json.md`:
    - Claude took 246 seconds and 48 turns. It reported three conflicts,
      all citing d-ah-20261026-035402.
    - Codex took 1106 seconds. Its findings cited d-ah-20261005-013713,
      d-ah-20261026-035402, d-ah-20261007-005440 and
      d-ah-20261026-035919.
  - On `docs/specs/bare-check-authority.md`, which landed with no lane
    check or hook stopping it:
    - Claude took 292 seconds and 58 turns. It reported one conflict:
      that Scope removes the `over-built` judgment that
      d-ah-20261109-175951 chose, without naming that unit.
    - Codex took 227 seconds. Its findings included the same one and one
      citing d-ah-20261111-122803, whose adopted reconsideration turn that
      Scope removes. They also included one citing
      d-ah-20261125-130509, a decision adopted after that Spec landed, and
      one citing d-ah-20261105-124000, about lanes committing
      owner-approved changes to their own Spec.
    - `docs/specs/bare-check-authority.md` names neither
      d-ah-20261109-175951 nor d-ah-20261111-122803, and no relation names
      either.
  - Every call finished within `BARE_TIMEOUT` (1800 s). Each scratch
    directory was unchanged afterwards.
- In the probes that ran every rule Scope states (the second and third
  sets), each runtime reported `decision-conflict`s on
  `docs/specs/failures-json.md`. Codex cited d-ah-20261005-013713,
  whose append-only records are the rule the lane's commit met. Claude
  cited d-ah-20261026-035402, which chose one JSON object per line and
  four states where that Spec chose files and two.
- A third set ran on 2026-11-27 with the text Scope quotes, but for `rg`
  in place of `grep`, on
  `docs/specs/failures-json.md`, over the same copy.
  - Claude took 132 seconds and 36 turns. It reported two conflicts,
    both citing d-ah-20261026-035402.
  - Codex took 444 seconds. Its findings cited d-ah-20261005-013713,
    d-ah-20261026-035402, d-ah-20261007-005440, d-ah-20261009-144302,
    d-ah-20261109-141610 and d-ah-20261014-120258.
  - Each scratch directory was unchanged afterwards.
- A fourth probe ran on 2026-11-27 on Codex with the text Scope quotes,
  `grep` included, on `docs/specs/failures-json.md` over the same copy.
  It took 571 seconds and left its scratch directory unchanged. Its
  findings cited d-ah-20261005-013713, d-ah-20261026-035402,
  d-ah-20261007-005440, d-ah-20261014-120258 and d-ah-20261006-210203,
  each source by its relative path.
- A fifth set ran on 2026-11-27 with the text Scope quotes and the ledger
  review's answer form, on `docs/specs/failures-json.md` over the same
  copy. The form was `bare.py`'s `answer_schema` shape with the one kind
  `decision-conflict`, the investigation review's passage, and sources
  whose path must match `^docs/decisions/(units|relations)/`. Claude got
  it through `--json-schema` beside `--tools Read,Glob,Grep` and
  `--restricted`. Codex got it through `exec_argv(schema_path=)` as
  `strict_schema` writes it, under the `isolated_profile` run.
  - Claude answered in 29 turns, with `structured_output` set. Its own
    `duration_ms` was 162 seconds. The machine slept during that run, so
    its wall time is not recorded. Its three findings cited
    d-ah-20261005-013713 and d-ah-20261026-035402.
  - Codex answered in 474 seconds, in a second run made awake; the
    machine slept during its first. Its eight findings cited, among
    others, d-ah-20261005-013713, d-ah-20261026-035402,
    d-ah-20261108-054540 and d-ah-20261109-035754, both current on main.
  - Both answers passed `bare.py`'s `findings_of` with the kind
    `decision-conflict`. Every source matched the pattern, and each
    scratch directory was unchanged afterwards.
- Ten probe answers were kept: every run in the sets above but the first
  Codex run and the fifth set's first Codex run. The Codex answers of
  the second, third and fourth sets were kept as far as the probe printed
  them. In all ten, every source cites its path relative to the working
  directory.
- Every unit the probes cited was current on main, except
  three that are partly superseded, each by a relation with no `extent`:
  d-ah-20261006-210203, by d-ah-20261007-021526 (itself superseded by
  d-ah-20261013-122756 and d-ah-20261016-171129, the latter by
  d-ah-20261019-003909); d-ah-20261001-214241,
  by d-ah-20261001-222844 and d-ah-20261001-223631; and
  d-ah-20261014-120258, which d-ah-20261014-133351 supersedes in part
  (for two skills only), with no `extent`.

## Constraints

- The worker completes the work in the lane's worktree within the lane
  contract. The owner decides landing and irreversible operations.
- Decision units and relations are append-only. The ledger preserves earlier
  decisions as written when a later decision is linked to them.
- A worker's edits to the adopted Spec are limited to its Execution notes.

## Non-goals

- Neither adoption nor the bare check records a `constrained-by`, or any
  other, relation for the decisions a bare check finds.
- The work does not change what `/adopt` requires. `/adopt` still requires
  only that the Spec is the one the latest bare check read, whatever that
  check found and whether it completed or failed. It does not re-judge the
  Spec against main as it stands at adoption.
- The work adds no way to dismiss or dispute a finding.
- No further session validates a `decision-conflict`.
- The ledger review does not judge `## Preconditions`, `## Non-goals` or
  `## Follow-ups`. These record completed outside work, exclusions and
  later work, not changes the Spec requires.
- The work records no missing `supersedes` relation for a unit a landed
  Spec replaced. That belongs to the question of who records decisions,
  named below.
- The work does not keep a bare check's Codex reviews from running at the
  same time as other Codex sessions on the machine that use the owner's
  login.
- The work guards against no managed settings or requirements that an
  organization delivers to Claude Code or Codex, locally or from their
  servers. The ledger review is exposed to them as the existing reviews
  are.
- The bare check does not record which selected-main commit it read the
  ledger from.
- The work does not change `BARE_TIMEOUT` or `BARE_ATTEMPTS`, and keeps
  no margin under them as the ledger grows.
- An investigation in a repository other than agent-harness does not check
  against agent-harness's ledger. A conflict there with a harness-wide
  decision recorded only in agent-harness's ledger is left to the lane's
  checks and hooks.
- The work checks no usage allowance of the owner's Claude or Codex plan
  before a review runs. A call a usage limit refuses fails its attempt,
  as any refused call of a bare check does now.
- The work sets no share of false `decision-conflict`s as acceptable,
  and measures none. The owner chose no second check and a best-effort
  search having seen the probes (Preconditions).
- The work does not make the ledger review's findings the same from run to
  run, or across runtimes.
- A ledger review reports its findings only, not what it searched or read.
- The work does not bound how long a yolo investigation keeps checking
  while a finding remains. `docs/specs/bare-check-authority.md` left that
  question as later work in its Follow-ups: whether to keep yolo
  investigations and how open design questions affect when they end.
- The work does not check a finding's cited text against the copy, beyond
  the shape the answer form checks.
- The work does not check that a `decision-conflict`'s passage lies in
  `## Scope` or that its text matches the Spec's line. The investigation
  review's passages are not checked so either; the investigate agent
  checks each finding itself before acting on it, as its brief says.
- The work does not settle who records the decision unit and `supersedes`
  relation when a Spec that changes a decision lands. That question is the
  first Follow-up of `docs/specs/new-repo-shape.md`: whether agents
  working in lane and investigate worktrees record decision units,
  relations or failures at all.
- The ledger review does not judge whether a Spec that changes a decision
  also changes the scripts that enforce it. It reads only the ledger.
- The work does not change the lane's checks or hooks, including
  `scripts/check_superseded_citations.py` and
  `scripts/check_failure_records.py`.
- The investigate agent's start brief changes only through the
  `SPEC_RULES` line above.
