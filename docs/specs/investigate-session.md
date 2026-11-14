# An investigation is one live agent in its own herdr tab, which the owner talks to directly

## Scope

### The owner's words (verbatim, investigation `investigate-session`)

「investigate のやり方を変える。最初の「こういうのをやりたい」という話は main
  でする。main はその理解を渡して、herdr-ops のように investigate の agent
  を起動する。私はその agent
  のタブに移って直接議論する。agent は今と同じテンプレートとルールで Spec
  を書き、会話の中でどんどん更新し、疑問は私に直接聞く。agent は自分が investigate の agent
  だと分かっていて、疑問がなくなったら bare check を自分で走らせ、指摘はその会話で直す。終わったら main
  に報告して閉じ、採用は main で /adopt する。main は動いている agent に直接伝えて、agent
  同士の食い違いを直せる。ラウンド、自動ラウンド、毎回新しい agent を呼ぶこと、質問の仲介はやめる。」

The owner's answers to the first questions:

「1. bare check は最低1回は走らせる。それ以上は、もっと探索が必要だと私が感じたら走らせ、感じなければやらない
  。回数の決まりは作らない。2. /investigate NAME は区切りとして残す。言葉は要らない。main の理解だけを渡す。3.
  保存しない。」

### Now

- `scripts/investigate.py` runs an investigation as numbered rounds. `brief`
  starts round 1 and `answer` starts every later round. Each round runs a
  fresh, non-interactive `claude -p` (`claude_answer`: `--model opus`,
  `--tools Read,Glob,WebSearch,WebFetch,Edit`, `--allowedTools Read Glob
  WebSearch WebFetch Edit(docs/specs/NAME.md)`, `--permission-mode dontAsk`,
  `--no-session-persistence`, `--json-schema` with `SCHEMA`) in the
  background (`_run`), in a temporary clone of the round's snapshot commit
  (`snapshot_commit`: HEAD plus `visible_files`). A completed round publishes
  the clone's `docs/specs/NAME.md` into the repository (`check_clone`,
  `publish_spec`).
- The investigator cannot talk to the owner. It returns `owner_questions` in
  its JSON answer; the main session shows them, and the owner's next
  `/investigate` is passed with `answer` to a new instance. The next brief
  carries every earlier round's owner words (`owner_words_text`), questions
  (`earlier_questions`) and bare-check findings (`earlier_findings`).
- A round whose investigator asked nothing runs a bare check (`bare_check`:
  `BARE_BRIEF`, `BARE_SCHEMA`, up to `BARE_ATTEMPTS` = 3 attempts, each a
  fresh `claude -p` with `Read,Glob,WebSearch,WebFetch` in a fresh clone).
  Findings start the next round by themselves (`run`), at most
  `AUTO_ROUNDS` = 3 in a row (`auto_round`, `next_round`).
- `wait`, and `brief`/`answer` with `--wait`, block until `status.json`
  leaves `running`; `round_summary` writes `spec.diff` and the
  `owner_words_quoted` check.
- `brief` and `answer` check every owner-words value against the main
  session's transcript: it must be the verbatim arguments of a human
  `/investigate` command (`check_owner_words`, d-ah-20261020-133142).
  `brief` writes them to `_dev/explore/NAME/owner-words.md`, which
  `visible_files` shows to later investigations as
  `_dev/owner-words/NAME.md`.
- `scripts/todo_v3.py` `completed_investigation` admits only when
  `_dev/explore/NAME/status.json` has `state` `completed` and its `bare` is
  not `failed`; `/adopt NAME` runs it (`skills/adopt/SKILL.md`).
- herdr-ops starts an interactive agent in a new tab of the current herdr
  workspace with `skills/herdr-ops/scripts/spawn.py` (`tab create
  --no-focus`; a Claude agent is left `deferred`) and launches it with its
  first `deliver.py`, which writes the brief to a file and starts the agent
  with one line naming that file. A later `deliver.py --target NAME --text
  TEXT` types a message into the running agent. The agent publishes its
  result with `publish_report.py`; `wait_report.py` reads it and
  `cleanup.py` closes the tab.

### Finished behaviour

1. **One live agent per investigation.** An investigation is one
   interactive Claude agent, the investigate agent, in a herdr tab of its
   own. There are no rounds: no `answer` subcommand, no `_run` background
   worker, no automatic rounds, and no new instance per owner answer. The
   following go from `scripts/investigate.py`: `answer`, `_run`, `run`,
   `run_round`, `start_round`, `AUTO_ROUNDS`, `auto_round`, `next_round`,
   `earlier_questions`, `earlier_findings`, `round_questions`,
   `owner_words`, `owner_words_text`, `round_summary`, `spec.diff`,
   `check_clone`, `publish_spec`, `claude_answer`, `SCHEMA`, `ANSWER_FORMAT`
   and the `round-N/` directories. The main session relays no question and
   no finding.

2. **Starting it from main.** The owner first says in the main session
   what they want. The owner then types `/investigate NAME`, which marks
   the start of the investigation and carries no other words. The main
   session then runs `python3 /path/to/agent-harness/scripts/investigate.py
   start --understanding FILE --args TEXT` from the investigated
   repository, TEXT being the arguments of the owner's `/investigate` as
   typed, which the session passes; no tool reads a transcript to check
   that the owner typed them (docs/specs/discard-words.md item 4).
   - NAME is TEXT's first word. `start` keeps `brief`'s refusals, made
     before anything is written: `_dev/explore/NAME/` already exists, or
     `docs/specs/NAME.md` is not a regular file (`current_spec`). NAME must also be a name
     herdr-ops `spawn.py` accepts (`NAME_RE`), since the agent's herdr name
     is NAME.
   - `FILE` holds the main session's understanding of what the owner wants,
     written by the main session to a file outside `_dev/explore/NAME/`,
     which `start` requires not to exist yet; it is the only text the main
     session passes to the agent. This reverses the rule of
     `docs/specs/investigate-one-role.md` item 5 that the main session
     supplies no text beyond the owner's words. The agent, not the main
     session, still writes the Spec (d-ah-20261021-161654).
   - It prepares the Spec file as the round code does today
     (`current_spec`): an existing `docs/specs/NAME.md` is kept and refined
     under its own name (d-ah-20261105-124214); when there is none, `start`
     creates it empty in the checkout, so the agent edits a prepared file.
   - It writes `_dev/explore/NAME/status.json` with `state` `running` and
     `spec` `docs/specs/NAME.md`. It writes no `owner-words.md`: what the
     owner says to the agent is kept only in the agent's conversation and
     in what the agent quotes in the Spec. `visible_files` shows no
     `owner-words.md` of earlier investigations; those files stay where
     they are (docs/specs/discard-words.md item 11).
   - It then starts the agent the herdr-ops way, with absolute paths in the
     investigated repository: the ledger `_dev/explore/NAME/herdr/ledger.json`
     and the report `_dev/explore/NAME/report.md`. First `spawn.py --name
     NAME --created-file LEDGER --report REPORT --cwd` the investigated
     repository, no `--write`, and the Claude argv of item 4 after `--`;
     `spawn.py` leaves the agent `deferred` and returns its `attempt_id`.
     Then `start` writes `_dev/explore/NAME/brief.md` (item 3), which names
     that `attempt_id`, and runs the first `deliver.py --target NAME
     --created-file LEDGER --text-file _dev/explore/NAME/brief.md`, which
     selects the deferred ledger entry and launches the agent. It prints
     one JSON object with the tab and pane ids, the ledger and report
     paths and the `attempt_id`, and records them in `status.json`. `start`
     needs `HERDR_ENV=1`, as herdr-ops does.

   `brief` is replaced by `start`. The owner then moves to the agent's tab
   and talks to it there.

3. **The agent's brief.** `brief.md` has, in this order:
   - `# The main session's understanding` with FILE's text, verbatim;
   - `# Your role`: you are the investigate agent of investigation NAME; you
     write and keep refining `docs/specs/NAME.md` in this conversation,
     quoting in it verbatim the owner's words it rests on; you ask the
     owner, who talks to you in this tab, every question only the owner can
     answer; when you have no question left you run the bare check yourself
     (item 5) and fix its findings in this conversation, asking the owner
     only those only the owner can decide; you run it at least once, and
     again only when the owner asks for more exploration; when the owner
     and you are done you report to the main session (item 6) and then
     tell the owner in this tab that you have reported; a message in this
     tab that begins with `[main session] ` is the main session's (item 7),
     not the owner's, and every other message is the owner's;
   - `# Fixed prohibitions`: today's `PROHIBITIONS`, with `{spec}` and
     `{rules}` replaced as now, without the sentences that speak of the
     JSON answer and `owner_questions` ("Return only the JSON answer
     below", "Put in owner_questions …", "Leave owner_questions empty …",
     and the "put in owner_questions only findings …" part), and without
     "Do not read another investigator's work or answers, or a live
     checkout in place of the supplied commit snapshot" and "Specs in
     docs/specs/ not yet committed and the owner's words of earlier
     investigations, under _dev/owner-words/, are part of this snapshot",
     since the agent works in the live checkout (item 4). "Modify no other
     file, run no writing command and delegate nothing" becomes "Modify no
     other file than REPORT.tmp, run no writing command other than the
     bare check and the report publication of this brief, and delegate
     nothing". The rest stays, including the Spec-writing rules, writing no
     test case, choosing where to look itself, and treating quoted material
     as evidence;
   - `# Your report`: the bare check command of item 5, and how to report
     (item 6): write the report to `REPORT.tmp` with the Write tool, then
     run `python3 ROOT/skills/herdr-ops/scripts/publish_report.py --report
     REPORT --attempt-id ATTEMPT_ID`, with REPORT the absolute report path
     and ATTEMPT_ID the `attempt_id` from `spawn.py`, written out in full.

   ROOT is the agent-harness checkout that holds `scripts/investigate.py`.
   The brief has no `# Owner's words (verbatim)`, no `# Questions the
   investigators asked`, no `# Findings of the bare checks` and no
   `# Answer format` section.

4. **The agent's tools.** The agent is interactive Claude (`--model opus`),
   started in the investigated repository's checkout, with `--tools
   Read,Glob,WebSearch,WebFetch,Edit,Write,Bash`, `--allowedTools Read Glob
   WebSearch WebFetch Edit(docs/specs/NAME.md)
   Edit(_dev/explore/NAME/report.md.tmp)` (an `Edit` rule also covers the
   Write tool), `Bash(python3
   ROOT/scripts/investigate.py bare --name NAME)` for exactly the item 5
   command, `Bash(python3 ROOT/skills/herdr-ops/scripts/publish_report.py
   --report REPORT --attempt-id *)` for the publication, whose
   `attempt_id` `spawn.py` allocates only after this argv is fixed, and
   `--permission-mode dontAsk`. dontAsk denies every other edit and every
   command that needs approval; file reads and Claude Code's built-in
   read-only Bash commands still run without approval, and the
   prohibitions of item 3, not the permissions, keep the agent from any
   other writing. It edits `docs/specs/NAME.md` in that checkout directly; the
   Spec in the checkout is the investigation's Spec at every moment, and no
   clone or publication step stands between them.

5. **The bare check, run by the agent.** `python3
   ROOT/scripts/investigate.py bare --name NAME`, run by
   the agent from the investigated repository, runs today's bare check on
   the current `docs/specs/NAME.md`: a snapshot commit of HEAD plus
   `visible_files` (which include the uncommitted Spec), then up to
   `BARE_ATTEMPTS` attempts, each a fresh `claude -p` in a fresh clone with
   `BARE_BRIEF`, `BARE_SCHEMA`, the tools, model, isolation options and
   timeout it has now. `BARE_BRIEF`, `BARE_SCHEMA`, the four kinds,
   `bare_findings` and the retry rule are unchanged. It prints the findings
   as one JSON object and writes them to `_dev/explore/NAME/bare-findings.json`.
   It sets `status.json` `bare` to `{"state": "completed", "findings": N,
   "attempts": A}` or `{"state": "failed", "failed": [REASON, ...],
   "attempts": 3}`, and `state` to `completed` when the bare check completed.
   Each run replaces the previous run's `bare-findings.json` and `bare`;
   `bare` sets no limit on how many times it runs. The agent reads the
   findings and fixes them in the same conversation.

6. **Finishing.** The agent asks the owner every open question in its tab
   before it finishes, so its report carries no question. When the agent
   is done it writes a short report for the main session to `REPORT.tmp`
   and runs the `publish_report.py` command of its brief (item 3), which
   moves it to REPORT: whether the bare check completed, and how many
   findings it fixed and how many remain. It then tells the owner in its
   tab that it has reported.
   The main session does not wait while the owner and the agent talk,
   since `wait_report.py` treats an idle pane without a report as a
   protocol violation and the agent sits idle whenever it waits for the
   owner. The owner returns to the main session after the agent has
   reported; the main session then reads the report with `wait_report.py`,
   tells the owner what it says, and closes the agent's tab with
   `cleanup.py`, both with the ledger recorded in `status.json`. The owner
   adopts in the main session with `/adopt NAME`.

7. **Main talks to a running agent.** While an agent runs, the main
   session may send it a message with herdr-ops `deliver.py --target NAME
   --created-file LEDGER --text TEXT`, with the ledger recorded in its
   `status.json`. `deliver.py` types TEXT into the pane through `herdr
   agent prompt`, the way the owner's typing arrives, so TEXT always
   begins with `[main session] ` and the agent tells the two apart by that
   prefix (item 3). It is used, for example to correct a disagreement between two running
   investigate agents. No `investigate.py` subcommand is added for this.

8. **Admission.** `completed_investigation` in `scripts/todo_v3.py` is
   unchanged: `/adopt NAME` admits only when `status.json` has `state`
   `completed` and `bare` is not `failed`. `bare` is the latest run's
   (item 5), so the investigation can be adopted when the agent's latest
   bare check completed, also when the Spec changed after it; one such run
   is enough. When the latest run failed it cannot be adopted until a later
   run completes.

9. **`wait`.** The `wait` subcommand and the `--wait` flag go; the main
   session reads the agent's report with `wait_report.py` after the owner
   returns to it (item 6).

10. **Skill files.** `skills/investigate/SKILL.md` keeps its frontmatter,
    title and caller-choice table; its "When to use" and "Owner authority"
    rows say that the owner's `/investigate NAME` makes the main session
    start one investigate agent in its own tab, passing it only the main
    session's understanding, that the owner talks to that
    agent directly, and that adoption needs the owner's `/adopt NAME` in
    the main session. Its description no longer says "disposable rounds".
    `skills/investigate/scripts/script_ownership.json` records the new
    `reviewed_sha256` and `caller_choices`, so that
    `skills/herdr-ops/scripts/non_grill_inventory.py` exits 0.

This supersedes, for investigations, the rounds, round answers and
per-round fresh instances of `docs/specs/investigate-one-role.md`, the
automatic rounds and the round-scoped bare check of
`docs/specs/spec-bare-check.md` (its `BARE_BRIEF`, `BARE_SCHEMA`, kinds and
`BARE_ATTEMPTS` retry stay), and the main session's relaying of questions.
It keeps d-ah-20261021-161654 (the investigation agent writes the Spec);
NAME comes from the owner's `/investigate NAME` arguments as the session
passes them, not from a transcript (docs/specs/discard-words.md item 12). The `/investigate` words are no
longer passed or saved.

## Owned paths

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
- `docs/specs/chatgpt-app-helper-orphans.md`
- `docs/specs/codex-prompt-stdin.md`
- `docs/specs/commit-auto.md`
- `docs/specs/continue-outcome.md`
- `docs/specs/controller-exhausted-tabs.md`
- `docs/specs/controller-placeholder-and-answers.md`
- `docs/specs/controller-resume-exhausted.md`
- `docs/specs/controller-terminal-resume.md`
- `docs/specs/controller.md`
- `docs/specs/cross-platform-compat.md`
- `docs/specs/cross-platform-mac-linux.md`
- `docs/specs/direct-fix.md`
- `docs/specs/explainer-skill.md`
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
- `docs/specs/herdr-agent-identity.md`
- `docs/specs/herdr-ops-quotation-base.md`
- `docs/specs/herdr-ops-reviewer-tests.md`
- `docs/specs/herdr-ops-whole-tree-quotes.md`
- `docs/specs/human-input-notify.md`
- `docs/specs/human-input-stale.md`
- `docs/specs/infra-failure-phase2.md`
- `docs/specs/infra-failure-phase3.md`
- `docs/specs/inv-ask-owner.md`
- `docs/specs/inv-outside-codex4.md`
- `docs/specs/inv-pr-landing6.md`
- `docs/specs/investigate-answers-file.md`
- `docs/specs/investigate-formal-spec.md`
- `docs/specs/investigate-one-role.md`
- `docs/specs/investigate-records-out-of-explore.md`
- `docs/specs/investigate-spec-writer.md`
- `docs/specs/investigate-tool.md`
- `docs/specs/lane-owned-not-forbidden.md`
- `docs/specs/leak-check-supervisor.md`
- `docs/specs/local-main-pr-only.md`
- `docs/specs/main-sync.md`
- `docs/specs/overlap-lanes.md`
- `docs/specs/owned-paths-derived.md`
- `docs/specs/readmit-open-lane.md`
- `docs/specs/retire-tabby-cmux-grok.md`
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/row-replacement.md`
- `docs/specs/script-owned-chatgpt-app.md`
- `docs/specs/script-owned-codex-ops.md`
- `docs/specs/script-owned-deadcode.md`
- `docs/specs/script-owned-herdr-ops.md`
- `docs/specs/script-owned-leak-check.md`
- `docs/specs/script-owned-opencode-ops.md`
- `docs/specs/script-owned-work-report.md`
- `docs/specs/script-owned-xlsx-router.md`
- `docs/specs/session-claim-unchecked.md`
- `docs/specs/session-peer-identity.md`
- `docs/specs/skill-commands.md`
- `docs/specs/skill-doc-decision-ids.md`
- `docs/specs/sleep-timeout-spent-retry.md`
- `docs/specs/spec-bare-check.md`
- `docs/specs/spec-format-behaviour.md`
- `docs/specs/spec-writing.md`
- `docs/specs/start-check-git-ref.md`
- `docs/specs/start-check-path-guess.md`
- `docs/specs/start-check-program-body.md`
- `docs/specs/status-view.md`
- `docs/specs/t-ah-20261009-162134.md`
- `docs/specs/t-ah-20261014-133428.md`
- `docs/specs/t-ah-20261015-182507.md`
- `docs/specs/t-ah-20261015-213020.md`
- `docs/specs/t-ah-20261016-182655.md`
- `docs/specs/todo-drop.md`
- `docs/specs/todo-order.md`
- `docs/specs/todo-v3-blocked-wording.md`
- `docs/specs/todo-v3.md`
- `docs/specs/tool-simplify.md`
- `harness/config/hooks.toml`
- `harness/farm/close_lane.py`
- `harness/farm/controller.py`
- `harness/farm/spec.py`
- `harness/hooks/human_input_stale.py`
- `harness/hooks/spec_guard.py`
- `harness/verify/receipt_run.py`
- `scripts/check.py`
- `scripts/check_repo_shape.py`
- `scripts/check_superseded_citations.py`
- `scripts/check_todo.py`
- `scripts/explore_sweep.py`
- `scripts/investigate.py`
- `scripts/new_todo.py`
- `scripts/run_todo_done.py`
- `scripts/todo_v3.py`
- `skills/adopt/SKILL.md`
- `skills/codex-ops/reference/codex-manual.md`
- `skills/herdr-ops/scripts/_common.py`
- `skills/herdr-ops/scripts/_reports.py`
- `skills/herdr-ops/scripts/_spec.py`
- `skills/herdr-ops/scripts/_start.py`
- `skills/herdr-ops/scripts/_worktree.py`
- `skills/herdr-ops/scripts/cleanup.py`
- `skills/herdr-ops/scripts/deliver.py`
- `skills/herdr-ops/scripts/deny_herdr_commands.py`
- `skills/herdr-ops/scripts/flags.py`
- `skills/herdr-ops/scripts/non_grill_inventory.py`
- `skills/herdr-ops/scripts/pending.py`
- `skills/herdr-ops/scripts/publish_report.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/herdr-ops/scripts/scratch.py`
- `skills/herdr-ops/scripts/smoke_live.py`
- `skills/herdr-ops/scripts/spawn.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/tests/conftest.py`
- `skills/herdr-ops/scripts/tests/test_guards.py`
- `skills/herdr-ops/scripts/tests/test_scratch.py`
- `skills/herdr-ops/scripts/wait_report.py`
- `skills/investigate/SKILL.md`
- `skills/investigate/scripts/script_ownership.json`
- `tests/DELETED.jsonl`
- `tests/test_pr_landing.py`

Generated by `scripts/todo_v3.py admit`.

## Execution notes

Reconciliation d6d06fe09a7af0ab0714a23d883ae0184077ce87 t-ah-20261110-120304 DONE: Landed PR #53 for 120304-1 at d74e5d9a805d30b938d3cac111f0aa7785acc470

