# main-skill

## Aim

The owner has the main session make new repositories, record, drop, merge and
discard idea rows and failures, and start investigations. This work
gathers what the owner has the main session do into one skill that holds them as
one list of commands, each run to its end by the one line the owner types. The
investigate agent's commands, the skill `inv`, stay outside it. The global
`CLAUDE.md`, which every session loads, keeps only what every session needs:
what is the main session's moves into the skill, and the sections read only
when governance itself is changed are removed.

## Scope

1. One skill holds, as one list of commands, what the owner has the main
   session do: making a new repository (`scripts/setup_repo.py`); recording an
   idea row (`todo_v3.py idea`); dropping a row (`todo_v3.py drop`); reopening a
   dropped row (`todo_v3.py reopen`); merging rows and failures
   (`todo_v3.py merge`); splitting a row (`todo_v3.py split`); discarding
   failures (`todo_v3.py discard`); listing idea rows, ready rows and failures
   (`todo_v3.py ideas`, `ready`, `failures`); starting an investigation
   (`investigate.py start`); messaging investigate agents
   (`investigate.py tell`); placing originals into `data/` (item 7);
   installing the harness after a landing (`scripts/harnessctl.py install`);
   and restarting the Supervisor (`harness/supervisor/supervisor.py stop`,
   then `start`) (owner, 2026-12-10: 「確かに。全部入れる。」, to the rest of
   `todo_v3.py` and `tell`; 「OK」, to the install and the restart and to
   leaving the other commands of the farm and the Supervisor out).
2. `investigate.py tell` takes `--name` more than once and delivers the one
   TEXT to the agent of each investigation named. Every name is checked before
   anything is sent, and a name with no agent refuses the whole command with
   nothing sent. Its result names each investigation and whether its message
   was delivered.
3. The skill is invoked only by the owner's typed `/main WORD ARGS`, and
   `$main WORD ARGS` in Codex (`disable-model-invocation: true`, and
   `allow_implicit_invocation: false` in its `agents/openai.yaml`). The
   owner's line is carried out by a hook, with no tool call of the agent: in Claude Code a `UserPromptExpansion` hook whose
   matcher is `main|agent-harness:main`, the latter its name in a host
   agent's `agent-harness` plugin, in Codex a `UserPromptSubmit`
   hook that acts on a prompt beginning `$main` and passes every other
   prompt untouched; both stand in the templates
   `harness/config/claude-settings.json` and
   `harness/config/codex-hooks.json` (never `~/.codex/hooks.json`), each with
   a timeout that covers the longest WORD and marked as the templates' other
   hooks are, the Codex one declared with no matcher. The hook runs
   agent-harness's `scripts/main`, by its absolute path, with the session's
   `cwd` from its input and the text after `main` exactly as it came, as
   arguments and never through a shell. `scripts/main` reads
   WORD and the fields its usage names from that text, takes the rest of the
   line after them as the text the command records (an idea row's summary, a
   merge's summary, a drop's or a discard's reason), as typed, and runs the
   command for WORD to its end, with the main checkout of the repository of
   that `cwd` as the command's `--root`; making a new
   repository passes the PATH the owner typed as `setup_repo.py --root`, and
   the install and the restart, which act on the machine and not on a
   repository, take no `--root` (owner, 2026-12-10: 「OK 直して」). The hook then blocks the line, with what `scripts/main`
   printed as the reason the owner is shown, and the agent takes no turn for
   it; `/main` with no WORD prints so the list of WORDs with their usage,
   from a table `scripts/main` holds, not from help text or a docstring
   (owner, 2026-12-10: 「2直して.」). Where
   the line needs a text only the agent can write, which is `investigate`,
   whose understanding the agent writes, and a WORD whose text the owner left
   out, `scripts/main` says so and the hook lets the line through: the
   skill's body then has the agent write that text from the conversation and
   run `~/harness/agent-harness/scripts/main WORD ARGS` once, the text given
   on standard input through a quoted here-document, and nothing else for it
   (owner, 2026-12-10: 「b.」). This hook reads the arguments of the owner's
   `/main` and `$main` lines to run them, an exception the owner allows to
   docs/specs/agent-supervisor2.md item 9; it opens no transcript (owner,
   2026-12-10: 「まあいっか。例外として受け入れよう」). A Supervisor notice
   the backup hook prints for a blocked line reaches no agent turn and is
   handed again as for a turn with no `show` (owner, 2026-12-10:
   「mainが決められないものは私に質問してくるはずだから、普通に見えないで良さそうだけどな」).
   No hook refuses the agent's own runs of the
   commands of item 1 (owner, 2026-12-10:
   「でも実装が簡単なのって3だよね。まあ別に制御しなくても悪くはないのかもなぁ。」,
   then 「OK」).
4. The skill `investigate` is retired: `skills/investigate/` and its entry in
   `registry.toml` are removed, and the install takes its links out as it
   does for a retired skill. An investigation is started by the owner's
   `/main investigate NAME`, whose words after `investigate` are what
   `investigate.py start --args` takes; the main session's part of the
   skill's text is the skill `main`'s, and the rest is `README.md`'s
   (owner, 2026-12-10: 「2直して.」). Every file outside `docs/`, `_dev/`
   and `contracts/` that names `/investigate` or `skills/investigate` names
   `/main investigate` or the skill `main` instead (owner, 2026-12-10: 「a」;
   「OK 全部直して」); `contracts/` holds the frozen contracts of past lanes,
   which stay as they are (owner, 2026-12-11: 「a」).
5. `harness/global/CLAUDE.md` holds no `## Repository shape`, with its tree,
   its three rules on `data/` and its paragraph naming `scripts/setup_repo.py`;
   no `## Failures`, whose rule the `what went wrong` row of its governance
   table holds; and no `## Authoring a rule` or
   `## When the always-loaded layer is full`. `harness/generated/AGENTS.md` is
   rendered from it, and `scripts/check_repo_shape.py` says that its
   `REQUIRED` draws a repository's shape and nothing else does (Narrow path N1
   to N4; owner, 2026-12-10: 「消します。」, to the paragraph naming
   `scripts/setup_repo.py`, the skill `main` holding the command; then
   「Repository shapeとかいらない気もする. Failuresもあのtableにまとめられるはずだし
   Authoring a ruleやAuthorityもいらなそうWhen the always-loaded layer is fullも
   Where the detail isもいらない気がするんだよな。別にみる必要がないから。こういう大改修の時以外。」,
   and 「これに関しては inv narrowで先に消しておくべきだと思う。だってそのほうが再現性高いもん」).
6. `harness/global/CLAUDE.md` holds no `## Authority` and no
   `## Where the detail is`; the line naming `supervisor.py whoami` stays, at
   the file's end. With them go
   `tests/test_review_rethink.py::test_the_authority_section_says_the_narrow_path_rests_on_adopt`,
   whose line of `tests/EVIDENCE.jsonl` moves to `tests/DELETED.jsonl` in that
   file's form, its `decision` naming the decision unit of this item; and the
   rule of `scripts/check_doc_pointers.py` that each document of
   `harness/global/reference/` is named by exactly one `- Read` pointer of the
   always-loaded layer, while its rule that a pointer standing anywhere
   resolves stays. `harness/generated/AGENTS.md` is rendered again.
7. `/main receive PATH ...` places originals exchanged with people: it copies
   each PATH, byte-identical, into `data/received/DAY/` of the main checkout,
   DAY being today in the machine's local time, or the day `--day YYYYMMDD`
   names; then runs `scripts/check_repo_shape.py --data --root` on that
   checkout, moves each entry the check names that this run placed to where
   the check says it belongs, and nothing else, runs the check again, and
   prints what that second run names, or that the check could not run. The
   skill `main` says that only the main session writes into `data/` (owner,
   2026-12-10: 「a」, to moving the rules on `data/` into the skill `main`).
8. Nothing of a row's work is lost when its material is removed
   (f-ah-20261130-150413). `harness/farm/row_material.py` `remove` and
   `stop-investigation`, after stopping the row's processes and before
   removing anything, save into `outputs/removed/ROW/` of the main checkout,
   ROW being the row's id: for each worktree of the row's lanes and
   investigation, its uncommitted changes and untracked files, and its commits
   not on main as a git bundle; and each investigation's whole
   `_dev/explore/NAME/` directory, its draft Spec included. Their report names
   that directory and what it holds. `scripts/main drop` prints, before it
   writes the drop, what of this the row holds now and where it will be saved,
   and does not stop for it (owner, 2026-12-10: 「b」, to saving and going on
   rather than refusing until the owner types the drop again). What it
   could not save it leaves in place, and the report names it with the
   reason (owner, 2026-12-10: 「ok」). A later save of the same row replaces
   the earlier one (owner, 2026-12-10: 「ok」); nothing else removes
   `outputs/removed/`.
9. No test of this work reaches the machine's own state: each sets `HOME`,
   `AGENT_SUPERVISOR_STATE_DIR` and every other place the harness finds
   from the machine to directories of its own, so that
   `scripts/setup_repo.py` and every other command it runs registers nothing
   in `~/harness/agent-harness/_dev/farm/repositories` and gives the live
   Supervisor no step (f-ah-20261211-033501; owner, 2026-12-11: 「入れて」).

## Verification

- Test: `skills/main/SKILL.md` is named `main` with `disable-model-invocation`
  `true`, its `agents/openai.yaml` sets `allow_implicit_invocation` `false`,
  `registry.toml` holds `[skills.main]`, and `scripts/skill_shape/shape_gate.py
  skills/main` and `scripts/check_skill_lifecycle.py` pass.
- Test: `scripts/main` with no WORD prints each WORD of item 1 with what it
  does; in a repository the test makes, each WORD with ARGS writes the same
  records and prints the same result as the command item 1 names run
  directly with those arguments, a text typed in ARGS recorded as typed; an
  unknown WORD is refused, naming the WORDs. The install runs against a home
  directory the test makes, and the restart stops and starts a Supervisor the
  test runs with a state directory of its own.
- Test: run from the main checkout and from a linked worktree of a second
  repository the test makes, outside agent-harness, by its absolute path,
  `scripts/main idea`, `drop`, `discard`, `ideas` and `receive` write their
  records and copies into that repository's main checkout and none into
  agent-harness; `scripts/main` for a new repository sets up the PATH given
  and not the repository it is run from, and the install and the restart
  pass no `--root`.
- Test: `investigate.py tell` with two `--name`s delivers the TEXT, prefixed
  `[main session] `, to each of two investigations the test makes, and its
  result names both as delivered; with a name
  that has no agent ledger it is refused and nothing is delivered to either.
- Test: `skills/investigate/` and `[skills.investigate]` are gone;
  `scripts/harnessctl.py install`, run against a home directory the test
  makes holding the links an earlier install wrote, leaves no `investigate`
  link in `~/.claude/skills/` or `~/.agents/skills/`; no file of the tree
  outside `docs/`, `_dev/`, `contracts/` and `tests/DELETED.jsonl` names
  `/investigate`,
  with or without words after it, or `skills/investigate`.
- Test: `harness/global/CLAUDE.md` holds none of the headings items 5 and 6
  remove and holds the line naming `supervisor.py whoami`;
  `scripts/render_harness.py --check`, `scripts/check_always_loaded.py
  harness/global/CLAUDE.md`, `scripts/check_doc_roles.py`,
  `scripts/check_doc_pointers.py` and `scripts/check_test_evidence.py` pass;
  `check_doc_pointers.py` refuses a `- Read` pointer that does not resolve.
- Test: `scripts/main receive` with a file and a directory, in a repository
  the test makes, puts byte-identical copies under `data/received/` of the
  day the test's clock gives, and of the day `--day` names; a placed entry
  the check names is moved where the check says and the second run's
  findings are printed; an entry of `data/` the run did not place is left
  where it is; a check that cannot run is reported as such.
- Test: in a repository the test makes, a row with an open lane whose
  worktree holds an uncommitted change, an untracked file and a commit not
  on main, and an investigation with a draft Spec, is dropped with
  `scripts/main drop`, which prints those four with their paths and
  `outputs/removed/ROW/` before the drop; after `row_material.py remove`,
  `outputs/removed/ROW/` holds the change, the untracked file, a bundle that
  `git bundle verify` accepts and from which the commit can be fetched, and
  the investigation's `_dev/explore/NAME/` with its draft Spec, and the
  removal's report names them; with saving made to fail, the worktree is
  left and named. `stop-investigation` saves the same for an investigation
  alone.
- Test: the hook script, given a `UserPromptExpansion` input and a Codex
  `UserPromptSubmit` input whose arguments hold quotes, `$`, `;` and
  Japanese text, passes them to `scripts/main` unchanged and records the
  drop's reason exactly as given; it blocks with `scripts/main`'s output as
  the reason; it lets `/main investigate NAME` and a drop with no reason
  through; and it passes a Codex prompt not beginning `$main` untouched.

## Preconditions

- `disableSkillShellExecution` is `true` in
  `harness/config/claude-settings.json` (2026-07-21: a `!` line runs
  outside the permission layer and the PreToolUse guards). Measured on
  2.1.341 (2026-12-10): with it `true`, neither a project skill's nor a
  plugin skill's `!` line ran. Claude Code's docs
  (code.claude.com/docs/en/skills) exempt only bundled skills and skills
  deployed through managed settings.
- docs/specs/tool-approval.md (landed 2026-12-11, 6b7b82240): every agent
  the host starts gets `harness/config/claude-settings.json` or
  `harness/config/codex-hooks.json`, each hook marked
  `AGENT_HARNESS_HOOK=<id>` and naming `{python}` and `{root}`; a host
  Codex thread trusts each by the hash Codex computes and takes no prompt
  unless `hooks/list` shows each once, as declared, enabled and trusted;
  until leave-herdr's switch, a herdr agent gets them by the install's
  marker merge into `~/.claude/settings.json`, and in Codex by `-c` with a
  trusted `hooks.state`; the herdr hooks, `human-input-stale` among them,
  run only in herdr agents; a host Claude Code agent loads the
  repository's skills by `--plugin-dir` as the plugin `agent-harness`.
  docs/specs/leave-herdr.md starts the main session from the page through
  the host.
- Measured on 2.1.341 (2026-12-11), in `_dev/explore/main-skill/probe/`
  with `--plugin-dir` naming a plugin `probeplug`: the typed `/probe2 a b`
  reached the `UserPromptExpansion` hook as `command_name`
  `probeplug:probe2`; matcher `probe2` did not fire, and
  `probe2|probeplug:probe2` did.
- docs/specs/agent-supervisor2.md item 9 and docs/specs/discard-words.md: no
  hook or tool reads prompt text or a transcript to tell that the owner typed
  a line; item 3 holds the owner's exception.
- Measured on Claude Code 2.1.341 (2026-12-10), in
  `_dev/explore/main-skill/probe/`, with `disableSkillShellExecution` `true`:
  a `UserPromptExpansion` hook with matcher `probe` ran on the typed
  `/probe drop t-1 Don't expand $HOME; keep "quotes"`, its input holding
  `command_args` exactly as typed and `cwd`; its `decision` `block` with
  a `reason` showed the reason, and the model took no turn; with
  `additionalContext` instead, the model took its turn after the hook; when
  the model called the Skill tool for `probe` on its own, the call was
  refused for `disable-model-invocation` and the hook did not run. Claude
  Code's hooks reference (code.claude.com/docs/en/hooks) documents the
  event for typed slash commands and skills, not for the model's own Skill
  tool calls. A `UserPromptSubmit` hook ran before it, and its
  `additionalContext` reached no turn when the line was blocked.
- Codex's hooks page (developers.openai.com/codex/hooks) gives
  `UserPromptSubmit` the prompt and a `decision` `block` with a `reason`; its
  matcher is ignored; whether `hooks/list` reports a declared one back as
  declared is not measured.
- Measured 2026-12-10: the governance table of `harness/global/CLAUDE.md`
  is 1195 bytes and `scripts/check_always_loaded.py` refuses a block over
  1200, so N2 rewrites the `what went wrong` row whole. N1 to N4, run in
  order in a clone of main at 60f10d3cb, left
  `scripts/render_harness.py --check`, `scripts/check_always_loaded.py
  harness/global/CLAUDE.md`, `scripts/check_doc_roles.py` and
  `scripts/check_doc_pointers.py` passing, and 97 tests of
  `tests/test_harnessctl.py`, `tests/test_review_rethink.py`,
  `tests/test_supervisor.py` and `tests/test_tool_approval.py` passing; the
  other 2 fail alike on main, `claude_agent_sdk` missing.

## Narrow path

### N1

- change: Removes `## Repository shape` from `harness/global/CLAUDE.md`,
  renders `harness/generated/AGENTS.md` from it, and has the docstring and
  the comment over `REQUIRED` of `scripts/check_repo_shape.py` name
  `REQUIRED` in place of that tree as what draws a repository's shape.
- reason: It deletes text of the always-loaded layer and rewords a
  docstring and a comment; no test reads the section, and no rule of any
  check needs it.
- script: _dev/explore/main-skill/narrow_n1_repository_shape.py

### N2

- change: Rewrites the `what went wrong` row of the governance table of
  `harness/global/CLAUDE.md` to hold the rule of `## Failures`, removes
  that section, and renders `harness/generated/AGENTS.md` from it.
- reason: It moves one rule within the always-loaded layer, and the table
  stays within the 1200 bytes `scripts/check_always_loaded.py` allows a
  block.
- script: _dev/explore/main-skill/narrow_n2_failures.py

### N3

- change: Removes `## Authoring a rule` from `harness/global/CLAUDE.md`
  and renders `harness/generated/AGENTS.md` from it.
- reason: It deletes text of the always-loaded layer that no test and no
  check reads.
- script: _dev/explore/main-skill/narrow_n3_authoring_a_rule.py

### N4

- change: Removes `## When the always-loaded layer is full` from
  `harness/global/CLAUDE.md` and renders `harness/generated/AGENTS.md`
  from it.
- reason: It deletes text of the always-loaded layer that no test and no
  check reads.
- script: _dev/explore/main-skill/narrow_n4_layer_full.py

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

- A guard that refuses the main session's own runs of the commands of item 1
  outside `/main`, and the `!` lines of a skill: item 3.
- `harness/farm/integrate.py`, `close_lane.py --abandon`, the commands of
  `harness/farm/row_material.py`, and `supervisor.py answer` and `show`: a
  lane is given up by dropping its row, which item 8 keeps from losing work.
- The skill `inv` and the investigate agent's commands.

## Follow-ups

## Execution notes

Built in lane 3e2c65ef-1: `scripts/main`, `harness/hooks/main_command.py`,
`skills/main/`, `harness/farm/row_save.py`, `tell` to several investigations,
the retirement of the skill `investigate`, and items 5 and 6. Guards are in
`tests/test_main_skill.py`.

Premises that turned out wrong:

- A Codex prompt for the skill does not always begin `$main`. Codex 0.175.0
  names every skill of this repository `agent-harness:NAME`, and picking `main`
  in its composer submits `$agent-harness:main`; the hook acts on both.
- A host Codex agent did not show the reason of a blocked line: the block
  arrives as `hook/completed`, which `harness/agent_host/codex.py` dropped.
  The adapter now puts it in the turn's end, as Claude Code's result holds it.
- Verification cannot hold for `contracts/`: 35 files there name
  `skills/investigate` or `/investigate`, and the lane contract forbids
  `contracts/**`. They are the path lists of past lanes and are unchanged; no
  other file outside `docs/`, `_dev/`, `tests/DELETED.jsonl` and the guard of
  this rule names either.
- Item 7's move never has anything to do today:
  `check_repo_shape.py --data` judges nothing under `data/received/DAY/`, the
  only place `receive` writes, apart from directories it creates itself, which
  are always rightly named. The move follows the check's two messages that say
  where an entry belongs, and is guarded by calling it with the check's own
  findings.

Choices the Spec left open:

- `investigate`: the agent's standard input begins with `idea-row: ID`, or
  `summary: TEXT` to record the idea row first, then the understanding.
- `tell`: `tell NAME[,NAME...] TEXT`.
- A save holds `worktrees/<lane-L|investigate-N>/` (`uncommitted.patch`,
  `staged.patch`, `untracked/`, `commits.bundle`) and `_dev/explore/NAME/`.
  While a removal is incomplete, a run again adds to its save, so that a retry
  does not replace what an earlier run saved and then removed.

Measured 2026-12-11 on Claude Code (host agent and herdr agent) and Codex
0.175.0 (host and herdr), from a disposable copy of this tree with a stand-in
`investigate.py`: `/main ideas` and `$main ideas` showed the list with no model
turn; `/main investigate NAME` had the agent run `scripts/main investigate`
once with its understanding; the Skill tool refused `main` and the hook did not
run; `hooks/list` by the thread's id showed the hook once, enabled and trusted.
The herdr agents took the hooks by `--settings` and `-c`, as the real install
was not run.
