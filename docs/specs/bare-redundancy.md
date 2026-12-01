# Reduce the investigate agent's part to setting a state, retire yolo investigations and /barecheck, and remove the rules that keep exceptions and unrequested behaviour out of Specs, lanes and checks

## Scope

- The investigate agent's brief (`scripts/investigate.py` `ROLE`, filled by
  `brief_text`) no longer explains the bare check, says of its messages only
  the instruction below, and no longer explains how to record decisions:
  - `OWNER_CHECKS` ("You do not aim to finish; the owner decides when the
    investigation ends." and "A bare check of the Spec starts only when the
    owner types `/barecheck {name}`, in this tab or the main session; run it
    then, and never otherwise.") and `YOLO_CHECKS` are removed. In their place
    every brief carries two instructions, the same for every investigation:
    - When the agent has a question for the owner it runs
      `python3 {script} state --name {name} escalation`, and when it has none
      it runs `python3 {script} state --name {name} checking`, `{script}`
      being `scripts/investigate.py`'s resolved path.
    - A message that begins with `[review] ` puts the investigation in
      `escalation`, whatever it says (findings, none, a failed review or a
      review of an earlier version). The agent does not change the Spec for
      it: it measures and
      works out what each point concerns, and puts to the owner what it found
      and the change it proposes; it changes the Spec once the owner has
      decided (the owner, 2026-11-29:
      「そもそも修正をしようとせず実測や理解、修正案の提案だけしてエスカレーション維持、みたいなのもアリかもしれないよね。」,
      then 「このspecに入れようか。bareがくると自動的にstatusがエスカレーションになる、までも」).
  - The paragraph from "A message that begins with `[bare check] ` lists
    findings on the Spec." to "Talk to the owner only about the topic, never
    about these commands or messages." is removed.
  - The paragraph from "You record a decision unit, relation or failure only
    by running" to "is the tool's own record, not one you file." is removed,
    and `brief_text` no longer fills `{main_checkout}`,
    `{harness_main_checkout}`, `{new_decision}` or `{land_records}`, which
    appear nowhere else in `ROLE` or `PROHIBITIONS`.
  - The sentence "When replacing behaviour, inspect the repository for
    Markdown files that describe that behaviour and name them in Scope as the
    Spec writing rules require." is removed.
- `scripts/investigate.py` has a `state --name NAME escalation|checking`
  command (the owner, 2026-11-29:
  「agentがやるべきなのは、人間にエスカレーションするべきかしないべきか、そのstatusを変更することだと思うんだよ。」,
  and 「checkingになったら自動で回す。」), and the investigation's `status.json` records the agent's state
  under `agent_state`; `start` records `escalation`.
  - `escalation` records the state and starts nothing. A review already
    running when it is set runs on and its message is delivered (the owner,
    2026-11-29: 「そのまま届ける」).
  - `checking` records the state and does what `idle` does now, in this
    order: it returns `form` when the Spec breaks the form (below), returns
    `unchanged` when a completed review already read the current Spec
    (its rendering by `review_spec`, as `idle` compares now, so a Spec whose
    rendered Constraints changed is not `unchanged`),
    returns `running` when a review is running, and otherwise starts a review
    in the background and returns `checking`. A review is running when
    `bare_running` finds its process group or process alive, as `idle` judges
    now, so a review whose process has died leaves nothing that reads as
    running.
  - `state` and `notify` each change `agent_state` by reading `status.json`,
    setting that key and writing the file back, under the investigation's
    lock (`investigation_lock.locked`, which `accepting_bare` holds and
    `idle` takes now), so neither write loses the other's or the file's other
    keys. `state ... checking` writes `agent_state` in the same hold of the
    lock in which it makes `idle`'s checks and starts the review, since a
    second hold taken inside the first would wait on itself.
    `bare`'s write of the completed review's record (`bare` and
    `state` in `status.json`), which reads and writes the file outside the
    lock now, reads and writes it under that lock too; `start` writes the
    file before the brief is delivered or once its delivery has failed, when
    the agent has no brief to run `state` from. That lock
    waits (`fcntl.flock` with `LOCK_EX`) and is held only while `status.json`
    is read and written, not while the review runs, so `state escalation`
    does not wait for a running review. `bare` calls `notify` after its own
    locked blocks have ended, so `notify` takes the lock while no one in its
    process holds it.
  - The `idle` command is removed; `state ... checking` takes its place.
  - `notify` sets `agent_state` to `escalation` when it delivers a message
    to the agent's tab, whatever the message says (findings, none, a failed
    review or a changed Spec).
  - Nothing decides by `agent_state`; it records the state last set. A
    review completed before this work lands read a rendered Spec with the
    old Constraints, so `admit` refuses that Spec until a review of the
    current rendering completes. An
    investigation open when this work lands, whose `status.json` holds no
    `agent_state` or still holds `yolo`, works as any other: `state` writes
    `agent_state`, and nothing reads `yolo`.
- The message `notify` in `scripts/investigate.py` delivers to the investigate
  agent's tab begins with `[review] ` in place of `[bare check] `. A failed
  check's message reads "the review failed: " followed by the failure, and
  when the Spec changed while the check ran, the message ends "This review
  read an earlier version of {spec}; it has changed since." with no mention of
  `/adopt` or `/barecheck`. The names inside the code and files (`bare`,
  `bare-history.json`, `skills/barecheck/`) stay as they are.
- Yolo investigations are removed. `start` no longer reads `yolo` after NAME
  in the owner's `/investigate` arguments, which leaves `yolo` there ignored
  as `start` already ignores every other word after NAME, requires no `## Goal` in the
  understanding and records no `yolo` in `status.json`; `brief_text` takes no
  `yolo`; `goal`, whose only caller is that requirement, is removed; and
  `notify` has no message for a yolo investigation. The yolo row that
  `/adopt NAME yolo` makes is a separate thing and stays.
- The owner's `/barecheck NAME` is removed: `skills/barecheck/SKILL.md`, the
  `[skills.barecheck]` entry of `registry.toml`, `barecheck` in
  `SPEC_SKILLS` of `scripts/non_grill_inventory.py` (with its comment line)
  and `skills/barecheck/scripts/script_ownership.json` are removed.
  `skills/barecheck/scripts/` and `skills/barecheck/reference/` stay, read by
  `scripts/investigate.py` and the lane's outside check from the checkout
  itself (`scripts/investigate.py` and `harness/workers/scripts/outside_check.py`
  put `skills/barecheck/scripts` on `sys.path` relative to their own path, and
  `bare.py` reads `check.md` relative to its own), not through the installed
  skill links. A `skills/`
  directory without `SKILL.md` is judged by neither `scripts/skillctl.py`
  nor `scripts/non_grill_inventory.py`, which both look only at
  `skills/*/SKILL.md`. The refusal in
  `scripts/todo_v3.py` `require_reviewed_spec` no longer names
  `/barecheck {name}`; it reads "{path} differs from the Spec the review read;
  adopt after a review of the current Spec completes".
- The investigation review's answer form carries no `sources`: each finding
  holds `finding` and `passage` only. `skills/barecheck/scripts/bare.py`
  builds `INVESTIGATION_SCHEMA` without `sources` and accepts an investigation
  answer whose findings hold those two fields; the implementation verification
  form (`ANSWER_SCHEMA`) keeps `sources`. The "Investigation review" part of
  `skills/barecheck/reference/check.md` ends, after "Report concrete
  conflicts within the Spec, and concrete feasibility problems, including
  mismatches with external documentation.", with these sentences in place of
  the paragraph that begins "Cite the relevant Spec passage for every
  finding": "Cite the relevant Spec passage for every finding using its
  supplied path, one-based line number counted from the start of the Spec,
  and literal text. For an open choice or premise, state the question to
  settle and why it matters. Return an empty findings list when you find
  none." (the owner,
  2026-11-29, on the sources making the investigate agent stop checking for
  itself: 「これってinvestigateが自分で検算することを止める、楽しようとする方向に行きそうなんだよなぁ。」).
- `SPEC_RULES` in `scripts/investigate.py`, given to the investigate agent and
  to the investigation review, no longer holds these sentences:
  - "The Spec has no Phase, Forbidden changes, Verification, Authority or
    ownership section." and "Give a new draft a descriptive H1 title for
    ordinary adoption." A script checks the Spec's level-two headings instead
    (below), and the prepared Spec starts with a title line (below). Deeper
    headings and whether the title is descriptive are stated and checked
    nowhere.
  - "The template supplies `## Constraints`. Edit the sections for this work
    and leave the fixed Constraints text to the template." `render_spec`
    already replaces a Spec's `## Constraints` with the template's fixed text
    for review and for admission.
  - From the `## Follow-ups` rule, "Omit the heading when there is no such
    work.", which a script checks instead (below), and "The lane's worker and
    checks treat these items as later work. Adoption makes each item an
    `after` row. It becomes an `idea` row once this Spec's row is done and
    reaches a lane through its own investigation."
  - "When a decision changes, Scope states the new behaviour."
  - "Each `## Scope` item is deliverable by the worker in the lane's worktree
    without anyone acting while the lane runs, under the lane contract and the
    worker instructions in `scripts/todo_v3.py` and
    `harness/workers/scripts/_common.py`." The sentence after it, "Scope
    respects Constraints and excludes outcomes assigned to Non-goals or
    Follow-ups.", stays.
  - "A decision record the lane relies on belongs in Preconditions once it is
    available for the lane to use."
  - "Other work outside the worker's reach that the Spec mentions belongs in
    `## Non-goals`."
  - The paragraph from "A premise of the work that you can confirm during the
    investigation" to "whether an input the work reads exists where the lane
    will run."

  Nothing takes the place of these sentences beyond the checks named below
  and, for the paragraph on confirming premises, the template's new
  Constraints item (below) (the owner, 2026-11-29: 「4も削ろう。」 and, for the rest, 「削る」).

  The rule on replaced behaviour names every `.md` file outside `docs/specs/`
  and `_dev/` that describes the old version; `docs/decisions/` is no longer
  excluded (the owner, 2026-11-29). Its `.md` files are `README.md` files,
  which `scripts/check_decision_records.py` skips (`SKIP_NAMES`), so a later
  Spec can have them rewritten.
- A script checks the form these removed sentences stated. The check is one
  function in `scripts/todo_v3.py`, which `scripts/investigate.py` already
  imports (`row_failures`); `todo_v3.py` runs its command line only under
  `__main__`:
  - A Spec breaks the form when it has a level-two heading, as
    `scan_spec_headings` in `scripts/todo_v3.py` reads them (exact names,
    outside fences, ending at `## Source text`, which `execution_header` adds
    before a headerless reply's opaque original), whose name is not one of
    `Scope`, `Preconditions`, `Constraints`, `Non-goals`, `Follow-ups` and
    `Next step of`, the headings `execution_header` already names as a Spec's
    authored headings. It also breaks the form when its `## Follow-ups`
    section, as `sections` in `scripts/todo_v3.py` reads it, gives no item to
    `follow_ups`, the function admission makes `after` rows from. A missing
    or empty `## Scope` and a repeated level-two heading also break it, as
    `read_spec` and `sections` in `scripts/todo_v3.py` already refuse them at
    admission; the order of the headings is not judged.
  - `state ... checking` checks the rendered Spec (`review_spec`) before it
    starts a review, unless a row already names the Spec (a refined Spec
    that was admitted before, found as `admit` finds it to treat an
    admission as a readmission), whose form neither `checking` nor `admit`
    judges. When that Spec breaks the form, it starts no review and returns the state `form`, a return value
    only (`agent_state` stays `checking`), with each
    break, a heading named by its name and its line in the rendered text and
    a missing or empty `## Scope` named as that, the text
    whose lines a review's findings cite. A review therefore starts only on a
    Spec that keeps the form, and `notify`'s message names no break.
  - `scripts/todo_v3.py admit` refuses a Spec that breaks this form, naming
    each break. It checks the text `render_spec` prepares on a first
    admission, the one `require_completed_review` compares with the completed
    review, the same rendered text `state ... checking` checks, so its line
    numbers are those it gives; that text holds no
    `## Execution notes`, which a worker adds after admission. It runs on a
    first admission only, not on a readmission and not in `read_spec` or
    `validate_rows`, so the Specs already admitted, 156 of which hold `##
    Owned paths`, are not judged by it.
- The Spec template `scripts/investigation-spec.md` starts with a `# ` title
  line, and when `scripts/investigate.py` prepares a new investigation's Spec
  (where it now writes the template's bytes unchanged) it writes the
  investigation's name on that line, `# NAME`. A Spec that already exists is
  refined as it is, as now. `admit` keeps taking that title as the
  admission's reason when no `--why` is given (`spec_title` in
  `scripts/todo_v3.py`), so the reason is the investigation's name unless the
  agent writes another title (the owner, 2026-11-29, chose this, told that the
  reason would stay the name), and it keeps refusing with "admission requires
  a reason" a Spec with neither, such as an existing Spec with no title line.
- The template no longer holds the `## Constraints` item "Decision units and
  relations are append-only. The ledger preserves earlier decisions as
  written when a later decision is linked to them." and gains, after its
  other two items, the item "What can be measured now is measured now, not
  left for later. When a measurement needs the owner's action, everything
  that action makes measurable is measured once the owner has taken it." So
  the prepared Spec the investigate agent edits, and every Spec `render_spec`
  gives a review or an admission from then on, carry these three
  Constraints items (the owner, 2026-11-29:
  「仮にownerが必要であってもownerが着手したら測れることは全部やる、が必要だ」).
  It takes the place of the removed paragraph on confirming premises during
  the investigation, and binds the investigate agent and the lane worker
  alike; it asks no one to wait for the owner. The template's level-two
  headings are `## Scope` and `## Constraints`, both allowed by the form
  check; its `## Scope` is empty, so a freshly prepared Spec gets `form` from
  `checking` until the agent writes its Scope.
- `scripts/investigate.py` `PROHIBITIONS` no longer holds the sentence "Put in
  the Spec only what the owner's words, a source you read or existing
  behaviour leads to." nor the sentence "Write into it no behaviour that these
  do not lead to: no unrequested exception handling, retries, fallbacks,
  automatic recovery or input limits, and no failure hidden
  (d-ah-20261018-042132)." Nothing takes their place (the owner, 2026-11-29:
  「例外まで本来把握し切るべきだろう」); the investigate agent's
  start brief carries the rest of `PROHIBITIONS` as before.
- `scripts/todo_v3.py` no longer holds `NO_UNASKED_BEHAVIOUR` or the comment
  above it, and `worker_brief` no longer adds that text to the lane worker's
  brief. Nothing takes its place.
- The lane outside check's prompt (`harness/workers/scripts/outside_check.py`
  `prompt`) no longer asks for the "code to spec" direction (no behaviour was
  added that the Spec or an existing contract does not lead to) or the "code to
  generality" direction (no exception handling, special case or fine-grained
  branch the Spec does not ask for), and no longer says "Do not report a
  missing handler for a rare case the Spec does not name." It asks for the
  remaining two directions, spec to code and code to existing behaviour, and
  names their number as two.
- The "Checking" part of `skills/barecheck/reference/check.md`, sent for
  implementation verification, reports defects in three kinds: contradiction,
  unworkable and design-gap. The `over-built` kind is removed, and so is the
  sentence "A rare case, input or failure the authority does not name is not a
  defect when left unhandled." `design-gap` reads as a case left open, or
  behaviour the authority requires is missing, without the narrowing to a case
  the ordinary path always reaches. `skills/barecheck/scripts/bare.py` `KINDS`
  drops `over-built`, so the implementation verification answer form
  (`ANSWER_SCHEMA`, the only user of `KINDS`) offers the three kinds; the
  investigation review's form carries no kind and is unchanged.
- The `.md` files outside `docs/specs/` and `_dev/` that describe the old
  version are rewritten in the same work:
  - `skills/investigate/SKILL.md` loses the sentence from "The owner's
    `/investigate NAME yolo` starts a yolo investigation" to "runs its bare
    checks itself until one finds nothing.", and its "bare-check summary"
    reads "review summary".
  - `README.md` no longer names `/barecheck` among the commands a registered
    Codex session runs ("Use a registered Codex session in herdr to run
    `/investigate`, `/barecheck` and `/adopt` as usual.").
  - `skills/barecheck/reference/check.md`, as above.

  No other such file describes the removed rules, the outside check's four
  directions, the `over-built` kind, the `[bare check] ` message, the removed
  brief text, `/barecheck`, `idle` or yolo investigations; the docstring at
  the top of `scripts/investigate.py`, which describes `/barecheck` and yolo
  investigations, is rewritten for the `state` command. The decision records are `.json` files; the `.md` files under
  `docs/decisions/` are `README.md` and `relations/README.md`, which describe
  none of these.

## Follow-ups

- Once this work has landed, reinstall the harness (`scripts/harnessctl.py
  install`) so that the installed `barecheck` skill, whose declaration this
  work removes, leaves each agent's skill listing. Its links
  (`~/.claude/skills/barecheck`, `~/.agents/skills/barecheck`) are recorded in
  the harness's managed-surface state, and `install_surfaces` in
  `scripts/harnessctl.py` removes a recorded path that no declaration renders
  any more.

## Non-goals

- Beyond the two instructions in Scope, the brief does not say what a review
  is or what a state does, and nothing replaces the removed text on the bare check, on
  recording decisions or on finding the `.md` files of replaced behaviour (the
  owner, 2026-11-29: 「bareについて全く知る必要ないなぁって。これ造語だし、第三者チェックみたいな名前で知らないagentにもわかるようにする、そして説明は一切与えないとかの方が良さそう」).
- Nothing is added to stop the investigate agent from admitting its own Spec once the brief no longer says the owner decides when
  the investigation ends: `skills/adopt/SKILL.md`, whose description says it
  runs only when the owner types `/adopt NAME`, and `admit` are not changed
  (the owner, 2026-11-29, chose this). Nothing is added for the owner to
  start a review other than asking the agent. Nothing is added on how a
  question
  reaches the owner while the state is `escalation` (the owner, 2026-11-29:
  「これは何も指定しない、ただbareが出ないだけ、という意味です。質問がある状態でbareが回ることを防ぎたいだけなので。」).
- How decisions are recorded does not change: the global layer every agent
  loads (`harness/global/CLAUDE.md`, linked as `~/.claude/CLAUDE.md`, and for
  Codex `harness/generated/AGENTS.md`, rendered from it and linked as
  `~/.codex/AGENTS.md`) still names `docs/decisions/units/` as
  where a decision is written when it is reached, and points to
  `harness/global/reference/governance-decisions.md`, which names
  `scripts/new_decision.py`.
- The investigation review is not given the owner's rulings or earlier
  checks' findings: it keeps reading only the current Spec with the Spec
  writing rules in a fresh session.
- Apart from the citing of sources in Scope, the "Investigation review" part
  of `skills/barecheck/reference/check.md` is not changed: it keeps reporting missing premises behind a choice the Spec
  already states, and its web search for how comparable work is designed.
- The decision ledger does not change: its records stay append-only, and
  `scripts/check_decision_records.py` still refuses a change that rewrites
  or deletes one, run by `scripts/check.py`, the common check a lane runs.
- No script analyses the bare-check histories, and how those histories are
  kept or removed does not change.

## Constraints

- The worker completes the work in the lane's worktree within the lane
  contract. The owner decides landing and irreversible operations.
- Decision units and relations are append-only. The ledger preserves earlier
  decisions as written when a later decision is linked to them.
- A worker's edits to the adopted Spec are limited to its Execution notes.

## Execution notes

- Rejoining main at dfc0caa00 met the prepared-repos lane (t-ah-20261129-043124),
  which added a sentence to `SPEC_RULES` excepting the `setup_repo.py` state
  from the paragraph on confirming premises, and a fourth Constraints item to
  `scripts/investigation-spec.md`. The paragraph is removed here, and its
  exception with it, since it names no rule once the paragraph is gone; the
  template's `setup_repo.py` item states the same exception. The template keeps
  both new items: the measurement item, then the `setup_repo.py` item.
- Rejoining main at e3f1b1a96 met the worktree-env lane (t-ah-20261201-132402),
  which added a "Linked inputs" section to the investigate agent's brief and a
  `linked` parameter to `brief_text`. Both stay: the section is not about the
  review, decisions or replaced behaviour, so this Spec's brief changes leave it
  as it is. `brief_text` takes `linked` but no `root` or `yolo`, and the
  linking text added to `skills/investigate/SKILL.md` stays without the yolo
  sentence.
