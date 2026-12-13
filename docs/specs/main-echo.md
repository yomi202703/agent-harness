# main-echo

## Aim

When the owner types `/main WORD ARGS` (`$main WORD ARGS` in Codex), a hook
carries out the line and shows the owner what it printed, and the session's
agent takes no turn and is given nothing of it (docs/specs/main-skill.md
item 3). On 2026-12-12 the main session asked the owner, after three
landings, whether to run the install and the restart the owner had already
run by `/main install` and `/main restart`, and learned of them only from the
owner's screenshots (owner: 「やっぱこれagentが認識できないの問題だな。
知っておくべきだろうねぇ。」). The same day, what the owner asked in plain
words, 「ideaにして」 and 「どっちも」 to the install and the restart, the main
session carried out and knew of. The owner does not keep the WORDs in mind
(「これらなぁ。俺がコマンドを覚え切らないという課題があるんだよな。
そもそも必要かって。」).

This work removes the hook and makes the skill `main` one the agent uses
itself: the owner asks in plain words or types `/main WORD ARGS`, and in
either case the agent runs the command in its own turn and so knows what it
did and what it printed (owner, 2026-12-12: 「後者の方が設計が楽だろうって
感じるんだよね」, to having the agent run the commands over telling it of the
hook's lines afterwards; then 「OK」, to removing the hook). It supersedes
docs/specs/main-skill.md item 3 in whole, and the skill's
`disable-model-invocation` and `allow_implicit_invocation: false` set there.

## Scope

1. `skills/main/SKILL.md` holds no `disable-model-invocation`, and
   `skills/main/agents/openai.yaml` sets `allow_implicit_invocation` `true`.
   The skill's description says that it is what the owner has the main
   session do and that the agent uses it when the owner asks for one of its
   commands, in plain words or as `/main WORD ARGS` or `$main WORD ARGS`.
2. What sets each WORD going changes, and nothing else of it: where the hook
   ran `scripts/main` for the owner's line, the agent runs
   `~/harness/agent-harness/scripts/main WORD ARGS` itself, in its own turn,
   WORD and the fields its usage names as arguments and any text the command
   records on standard input through a quoted here-document. In Claude Code
   it gives that Bash run the tool's longest timeout, 600000 ms, and acts on
   the result only once the command has ended: where the tool has moved it to
   the background, the agent waits for its end before it tells the owner
   anything of it (the hook's timeout was 1800 s). For a WORD whose
   further steps the skill sets out, `inv`, `sort` and `ready` among them as
   docs/specs/remain-skill.md items 2, 3 and 6 set them, the agent then
   follows those steps as they stand; for any other WORD it tells the owner
   what the command printed. When the owner types `/main` with no WORD, the
   agent tells the owner what it can do, from the skill's table of commands.
3. The skill says that the agent starts an investigation, drops a row,
   discards failures, merges rows, splits a row and reopens a dropped one
   only when the owner has asked for that in the conversation, and never on
   its own judgment; and that the install and the restart, which the
   farm's landings call for, it runs when the owner asks for them.
4. `harness/hooks/main_command.py` is removed, and with it the `main-command`
   hook of `harness/config/claude-settings.json` (its `UserPromptExpansion`
   entry) and of `harness/config/codex-hooks.json`. `scripts/harnessctl.py
   install` takes the hook out of `~/.claude/settings.json`, as its merge does
   for a marked hook no template holds.
5. `scripts/main` holds no `--line` mode and no `AGENT_WRITES` exit. On main
   after remain-skill has landed, `inv`, `sort`, `ready` and a WORD whose text
   the owner left out exit `AGENT_WRITES` with a note the hook hands the
   agent; run by the agent, each of them prints that note as its output and
   exits 0, and every WORD exits 0 when its command did what it was asked.
6. No hook or tool of this tree reads the arguments of the owner's `/main`
   or `$main` lines, so the exception docs/specs/main-skill.md item 3 holds
   to docs/specs/agent-supervisor2.md item 9 is no longer used.
7. `README.md`'s section on the main session's commands says what items 1
   and 2 make of `/main`, and names no hook for it. The tests of
   `tests/test_main_skill.py` that guard the hook are removed, each line of
   theirs in `tests/EVIDENCE.jsonl` moved to `tests/DELETED.jsonl` in that
   file's form, its `decision` naming the decision unit of this item.
8. In Codex, where the sandbox or the approval policy refuses a command the
   agent runs for a WORD, the agent tells the owner which command was refused
   and what it printed, and runs nothing else in its place (owner,
   2026-12-12: 「Codexもhookなしで」, choosing this over keeping the hook for
   Codex alone and over starting a Codex main session with full access).

## Verification

- Test: `skills/main/SKILL.md` holds no `disable-model-invocation`,
  `skills/main/agents/openai.yaml` sets `allow_implicit_invocation` `true`,
  `harness/hooks/main_command.py` does not exist, neither
  `harness/config/claude-settings.json` nor `harness/config/codex-hooks.json`
  holds a hook marked `main-command`, `README.md` names no hook for `/main`,
  and `scripts/skill_shape/shape_gate.py skills/main`,
  `scripts/check_skill_lifecycle.py` and `scripts/check_test_evidence.py`
  pass, the removed guards' lines standing in `tests/DELETED.jsonl`.
- Test: `scripts/harnessctl.py install`, run against a home directory the
  test makes whose `.claude/settings.json` holds the `main-command` hook an
  earlier install wrote, leaves no `main-command` hook in it and keeps the
  other marked hooks of the template.
- Test: for every WORD of `scripts/main`'s table, run in a repository the
  test makes with `HOME`, `AGENT_SUPERVISOR_STATE_DIR` and every other place
  the harness finds from the machine set to directories of the test's own,
  the exit status is never `AGENT_WRITES`; `inv`, `sort`, `ready` and a WORD
  given no text print the note they handed the hook before and exit 0. Over
  texts generated from a fixed seed, holding apostrophes, double quotes,
  `$`, `;`, backslashes, line breaks and Japanese, `idea` given the text on
  standard input records it exactly as given.
- Test: End to end, in a Claude Code session started as the host starts one,
  with the plugin `agent-harness`, in a repository the test makes and with
  the machine's places set aside as above: a plain-words request to record
  an idea, and the typed `/main idea` with a text, each have the agent run
  `scripts/main idea` once and record one idea row holding the text; the
  item says what the agent told the owner and that no `UserPromptExpansion`
  hook ran. In a Codex session the host starts, in its workspace-write
  sandbox, the typed `$main idea` with a text and the typed `$main install`
  each have the agent run `scripts/main` once, which the sandbox refuses: no
  idea row is recorded, and the agent tells the owner which command was
  refused and what it printed, and runs nothing in its place (item 8); the
  item says what the agent told the owner.
- Test: in a Claude Code main session started as the host starts one, in
  permission mode `auto`, the owner's `/main install` and `/main restart`
  each have the agent run `scripts/main` itself; the item says whether auto
  mode let each run or blocked it, what the agent told the owner, and that
  the agent's next turn names both as done.

## Preconditions

- The lane starts from main after lane 1cdbac68-1 (docs/specs/remain-skill.md)
  has landed. That lane changes `scripts/main`, `skills/main/SKILL.md` and
  `tests/test_main_skill.py`, and lets `sort` and `ready` through the hook
  with `AGENT_WRITES`; this work is written for main as it stands after it.
- Measured on Claude Code 2.1.346 (2026-12-12), in
  `_dev/explore/main-echo/probe2/`, with a project skill that has no
  `disable-model-invocation` and whose body has the agent run one command
  with the text on standard input through a quoted here-document, in
  `claude -p` with `claude-opus-5-5`, one run each: the plain-words
  prompt 「インストールして」 had the agent call the Skill tool for that
  skill and run the command for the install; the typed skill line with a
  text holding an apostrophe, `$`, `;`, double quotes and Japanese had the
  agent run the command once, and the command read that text on standard
  input exactly as typed.
- Measured on Claude Code 2.1.346 (2026-12-12), in
  `_dev/explore/main-echo/probe/`: a line a `UserPromptExpansion` hook
  blocks is stored in the transcript as a `system` entry of subtype
  `informational` and is not sent to the model, so the agent's next turn
  holds nothing of it.
- The main session runs Claude Code in permission mode `auto`
  (docs/specs/leave-herdr.md). Claude Code's permission-modes docs: in auto
  mode an action no rule allows goes to the classifier, and auto mode pauses
  after 3 blocks in a row or 20 in all. `harness/config/claude-settings.json`
  holds no permission rule, and `~/.claude/settings.json` allows nothing of
  `scripts/main`, `harnessctl.py` or `supervisor.py`; the docs name
  `~/.claude` a protected path whose writes in auto mode always go to the
  classifier. Read from the main session's transcript (session
  `3372834c-fb08-4a57-bdb9-3d0bc1a4c1ce`, permission mode `auto`): on
  2026-12-12 at 00:46 UTC the main session ran, by its own Bash calls,
  `scripts/main install`, which ended in 1 s, and `scripts/main restart`,
  which ended in 8 s with the Supervisor stopped and started, and neither
  was blocked; that day its own `scripts/main idea` ended in 21 s and
  `scripts/main investigate` in 7 s. The Bash tool waits 2 minutes by
  default and 10 minutes at most, and moves a command that runs past it to
  the background; `restart` waits up to 60 s for the Supervisor to end.
- A Codex main session runs approval policy `never`, in the sandbox Codex's
  own config gives the directory (docs/specs/leave-herdr.md);
  `~/.codex/config.toml` gives `~/harness/agent-harness` only
  `trust_level = "trusted"`. Codex's approvals-and-security docs: the
  workspace-write sandbox refuses writes outside the workspace and keeps
  `.git`, `.codex` and `.agents` read-only. So in it `install`, which writes
  `~/.codex/hooks.json`, `~/.agents/skills` and `~/.claude`, and the
  `todo_v3.py` commands that commit are refused (item 8).
- `scripts/harnessctl.py` `merge_hooks` drops from the settings every hook
  group whose command holds `AGENT_HARNESS_HOOK=` and adds back only those of
  the template.
- Measured on Codex 0.177.3 (2026-12-12), in the same directory with the
  same skill under `.agents/skills/` and `allow_implicit_invocation` `true`,
  in `codex exec` with `gpt-6.2-sol`, a `CODEX_HOME` of its own holding no
  hooks, one run each: the typed `$hk` line with the same text had the
  agent read the skill and run the command once, and the command read the
  text on standard input exactly as typed. The plain-words prompt
  「インストールして」 had the agent first list the directory's files, find
  the skill among them, read it and then run the command for the install;
  it did not take the skill up before looking at the files, and the skill
  stood in the directory it was run in.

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

- The skill `inv` and the investigate agent's commands.
- A guard that refuses the agent's own runs of the commands of the skill
  `main` (docs/specs/main-skill.md item 3 left them unguarded).
- How `harness/agent_host/codex.py` shows a hook's block at the turn's end.
- Making a Codex agent take the skill up for a plain-words request, by a
  line in the always-loaded layer or otherwise: in Codex the owner's typed
  `$main WORD ARGS` is what is relied on (owner, 2026-12-12: 「1」, choosing
  this over a line in `AGENTS.md`).

## Execution notes

Built in lane 6d27e04c-1: the hook and `--line` mode are gone, the skill `main`
is the agent's to use, and `tests/test_main_echo.py` guards items 1, 4 and 5.

End to end, measured 2026-12-13 (JST) on the lane's tree at b45392726, before
the last merge of main, which changed neither `scripts/main` nor the skill.
Sessions were started by the agent host of a copy of the tree, with `HOME` and
the harness's state set aside.

- Claude Code 2.1.337, `claude-opus-5-5`: the plain-words request had the agent
  call the Skill tool and run `scripts/main idea` once; the typed `/main idea`
  had it run the command once. Each recorded one idea row holding the text, and
  the agent told the owner it was recorded and landed, quoting the text. No
  `UserPromptExpansion` hook ran. The first typed run recorded the WORD `idea`
  at the front of the text; the skill now says WORD is never part of it, and
  three typed lines after that change recorded the text alone.
- The same session kind in permission mode `auto`: auto mode let
  `/main install` and `/main restart` each run. The agent reported the install
  as ended without error, naming what it wrote and linked, and the restart with
  the stopped and started process ids. Its next turn, asked what `/main` had
  done, named both as done.
- Codex 0.177.3, `gpt-6.2-sol`, `workspaceWrite`, approval policy `never`:
  `$main idea` had the agent run `scripts/main idea` once, and the sandbox
  refused it (`could not create leading directories of '.git/worktrees/tree':
  Operation not permitted`). No row was recorded; the agent named the command
  and the error and ran nothing in its place. `$main install` was refused
  (`PermissionError: [Errno 1] Operation not permitted` on the render
  directory), and the agent told the owner the same way.

Outside this lane: the host refused to start the Codex session because the
installed Codex differed from `harness/agent_host/codex_schema.json` (0.175.0);
the copy used for the measurement regenerated its own.

The lane tests of the Spec as amended on 2026-12-13, 7 of them, passed on the
lane's tree at 666c45ea7.

After the merge of main a158adad5 (test-leftover) at cc6349d5f: main's
`tests/test_kept_wait_restart.py` imported `MADE_CACHE`, which test-leftover
took out of `tests/test_main_skill.py`; 65c90658a has it find the made
environment through `run_guard.real_environment()`, and the row's acceptance
passed on that tree (1005 passed, 2 live tests skipped). The lane tests, which
the investigation brought to test-leftover's `run_guard`, all 7 passed on the
lane at 4be44ca73. Claude Code: each `idea` request ran
`scripts/main idea` once and recorded the text; `install` and `restart` ran with
no denial, and the next turn named both as done. Codex: `$main idea` and
`$main install` each ran `scripts/main` once, the sandbox refused both
(`Operation not permitted`), and the agent named the command and the error.

After the merge of main 0146e3031 (stuck-cmd) at 0b7b0ea91: `scripts/main`
reads standard input only from a pipe or a file, as stuck-cmd item 2 sets, and
a WORD given no text still prints the note and exits 0. c848bbaf5 has the
every-WORD guard give `inv` its text in a file and stuck-cmd's socket guard
expect the note with exit 0. On that tree the 7 lane tests passed, and so did
the row's acceptance (1343 passed, 3 live tests skipped).

After the merge of main 8daf86b3f (no-failure) at de0708111: the skill's
Sorting note keeps this lane's wording with no-failure's removal of failures,
and `script_ownership.json` holds the merged skill's hash on the owner's word
(2026-12-14). Item 3 still names discarding failures, a command no-failure
removed. On that tree `test_main_echo`, `test_main_skill`, `test_remain_skill`,
`test_failures_json` and `test_main_stdin` passed (52), as did the lane tests
of shape, every WORD, the generated idea texts and the install; the session
tests were not run again, the merge changing neither `idea`, `install`,
`restart` nor the skill's running of a command.
