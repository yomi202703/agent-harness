# confirm-remove

## Aim

The section `## Confirmation questions` that investigation confirm-rule
landed at the end of `harness/global/CLAUDE.md` is gone from main, and
`harness/generated/AGENTS.md` is rendered from the file without it, so that
no agent session on this machine that starts after the change reaches the
main checkout is told to end a question with a `[確認待ち]` line or to
proceed on a 10-minute timeout. The owner, 2026-12-16, of that
section: 「やっぱこれいらねーや」.

What stands today:

- `harness/global/CLAUDE.md` ends with a blank line, the heading
  `## Confirmation questions`, a blank line and the two bullets of Scope
  item 1 of `docs/specs/confirm-rule.md`, landed by its narrow-path item N1
  in commit 07f71c16d; `harness/generated/AGENTS.md` holds the same lines.
  No other file of the tree names `[確認待ち]`, `await-confirm.sh`,
  `mark-prompt.sh` or `askUserQuestionTimeout` as a rule; the rows that name
  them are records.
- Outside the tree, the main session removed on the owner's word
  (2026-12-16) the Stop hook entry for `~/.claude/hooks/await-confirm.sh`
  and the UserPromptSubmit hook entry for `~/.claude/hooks/mark-prompt.sh`
  in `~/.claude/settings.json`, the key `askUserQuestionTimeout`, and both
  hook files. Nothing acts on a `[確認待ち]` line or on a timeout of
  AskUserQuestion, and agents still write the line because the section
  remains.

## Repository

~/harness/agent-harness

## Scope

1. `harness/global/CLAUDE.md` holds no section `## Confirmation questions`:
   it ends with the line on the main session's handbook, which ends the
   section `## Asking the owner`, and nothing after that line.
   `harness/generated/AGENTS.md` is the rendering of that file by
   `scripts/render_harness.py`.

## Verification

- Test: In the lane's worktree, neither `harness/global/CLAUDE.md` nor
  `harness/generated/AGENTS.md` holds the text `Confirmation questions`,
  `[確認待ち]`, `await-confirm.sh` or `askUserQuestionTimeout`, and the last
  line of `harness/global/CLAUDE.md` is the line on the main session's
  handbook.
- Test: In the lane's worktree, `python3 scripts/render_harness.py --check`
  and `python3 scripts/check_always_loaded.py harness/global/CLAUDE.md`
  exit 0.
- Test: The repository's common check, `.agent-harness-check`, passes.

## Preconditions

## Narrow path

### N1
- change: The section `## Confirmation questions` at the end of
  `harness/global/CLAUDE.md`, with the blank line before it, is removed, as
  Scope item 1 says, and `harness/generated/AGENTS.md` is rendered again
  from the file with `scripts/render_harness.py`.
- reason: The change is the removal of fixed text the owner no longer
  wants, the same for every run, from one document, and its rendering into
  the file generated from it; the common check runs over it at once
  (`render_harness.py --check` and `check_always_loaded.py` among it). No
  code changes, and the hooks the section names are already gone.
- script: _dev/explore/confirm-remove/n1_remove_confirmation_questions.py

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

- Changing `docs/specs/confirm-rule.md` or the rows that name the section,
  the hooks or `askUserQuestionTimeout`.
- Any rule in place of the section, for AskUserQuestion or for a question
  in plain text.
- Anything outside the tree; the hooks, their entries and
  `askUserQuestionTimeout` are already removed.
- Agent sessions already running when the change reaches the main
  checkout, which keep the section they loaded until they are restarted,
  cleared or compacted.
