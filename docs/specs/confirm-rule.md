# confirm-rule

## Aim

The rule the owner wrote for confirmation questions is on main, in
`harness/global/CLAUDE.md`, and `harness/generated/AGENTS.md` is rendered
from it, so that `harnessctl.py install` and the follow of main pass again.
The owner, 2026-12-16, of the uncommitted addition of the section
`## Confirmation questions` in the main checkout: it is theirs, and it lands
on main by the narrow path, after which follow-main is run again and the
harness installed (「はい」).

What stands today:

- The main checkout holds that addition uncommitted on main at 4df6c02a7:
  a blank line, the heading `## Confirmation questions`, a blank line and two
  bullets, after the last line of the file. `harness/generated/AGENTS.md`
  was not rendered from it, so `render_harness.py --check` reports it stale
  and `harnessctl.py install` exits 2. This failed the install after records
  PR #1200 and the follow-main of lane f6472973-1, which ended with exit
  status 6.
- `git merge --ff-only` refuses to overwrite a file holding a change not
  committed, even one equal to the content it merges in, so the follow of
  main fails for as long as the main checkout holds the addition
  uncommitted.
- The Stop hook `~/.claude/hooks/await-confirm.sh`, the hook
  `~/.claude/hooks/mark-prompt.sh` that records the owner's last prompt, and
  `askUserQuestionTimeout` in `~/.claude/settings.json` lie outside the
  tree; `merge_hooks` and `merge_settings` of `scripts/harnessctl.py` keep a
  hook group and a key the harness does not manage, so the install leaves
  them as they are.

## Repository

~/harness/agent-harness

## Scope

1. `harness/global/CLAUDE.md` ends, after the line on the main session's
   handbook, with a blank line, the heading `## Confirmation questions`, a
   blank line and these two bullets, each one line in the file. They are the
   owner's addition with the changes the owner made on 2026-12-16 after the
   bare check (「ok」): the AskUserQuestion timeout runs only while the
   terminal window is not focused and submits the options the owner had
   selected, and a landing, an irreversible act, a recurrence and a change
   to a Spec still wait for the owner's word.

   ```
   - When a decision needs the owner's word, state a recommended option. With AskUserQuestion, put it first with "(Recommended)"; while the terminal window is not focused, it may time out after 10 minutes (`askUserQuestionTimeout`), submitting the options the owner had selected. With a question in plain text, end the message with a line `[確認待ち] 推奨: <the option>`; the Stop hook `~/.claude/hooks/await-confirm.sh` wakes the session if the owner sends nothing for 10 minutes.
   - On such a timeout, take it as no objection, proceed with the options the owner had selected or else the recommended option, and say so in the report. A landing, an irreversible act, a recurrence and a change to a Spec still wait for the owner's word.
   ```

   `harness/generated/AGENTS.md` is the rendering of that file by
   `scripts/render_harness.py`.

## Verification

- Test: In the lane's worktree, `harness/global/CLAUDE.md` holds the
  heading `## Confirmation questions` once, and the file ends with the lines
  of Scope item 1, the two bullets byte for byte as Scope item 1 quotes
  them.
- Test: In the lane's worktree, `python3 scripts/render_harness.py --check`
  and `python3 scripts/check_always_loaded.py harness/global/CLAUDE.md`
  exit 0.
- Test: The repository's common check, `.agent-harness-check`, passes.

## Preconditions

## Narrow path

### N1
- change: `harness/global/CLAUDE.md` gains at its end the section
  `## Confirmation questions` of Scope item 1, and
  `harness/generated/AGENTS.md` is rendered again from it with
  `scripts/render_harness.py`.
- reason: The change is the owner's own text, fixed and the same for every
  run, added to one document and rendered into the file generated from it;
  the common check runs over it at once (`render_harness.py --check` and
  `check_always_loaded.py` among it). No code changes, and until it lands
  the install and the follow of main fail.
- script: _dev/explore/confirm-rule/n1_confirmation_questions.py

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

- Bringing the hooks `await-confirm.sh` and `mark-prompt.sh`, or
  `askUserQuestionTimeout`, into the tree or the install.
- A rule for Codex sessions, which read the same section through
  `harness/generated/AGENTS.md` and have neither AskUserQuestion nor the
  Stop hook.
- Removing the uncommitted addition from the main checkout, which is the
  owner's: once N1 has landed, the owner discards it
  (`git -C ~/harness/agent-harness checkout -- harness/global/CLAUDE.md`)
  and the main session then runs follow-main again and installs the harness
  (the owner, 2026-12-16: 「OK」).
