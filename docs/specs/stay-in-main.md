# stay-in-main

## Aim

An investigate agent runs its commands from the main checkout its investigation
was started in, and the rules of its work are kept by commands, guards and
launch settings instead of by the text of its start brief, on Claude and on
Codex alike. It is reached when, in investigations started after the work
lands, no agent asks the owner to run a command because of the folder it is in,
and no rule taken out of the brief has to be put back.

## Scope

The *investigate agent* is the agent `scripts/investigate.py start` launches.
Its *start brief* is what `brief_text` of that file makes. Its *own directory*
is `_dev/explore/NAME/` of the main checkout, NAME being its investigation. An
agent *runs on* the provider, `claude` or `codex`, that its investigation's
choice names.

1. **The place.** A shell command of an investigate agent starts in the main
   checkout the agent was started in, unless that call itself names another
   folder. The folder a command went into, or a call named, does not carry over
   to the next call.
   - On Claude, `harness/workers/scripts/flags.py` puts
     `CLAUDE_BASH_MAINTAIN_PROJECT_WORKING_DIR` with the value `1` into the
     `env` of the `--settings` of the investigate agent, and of no other role.
   - On Codex nothing is added for this.
2. **The guard on writes.** `harness/hooks/spec_guard.py` refuses an
   investigate agent's recognised writes onto any path of the main checkout
   outside its own directory on Codex as it does on Claude.
   - On Codex it recognises the shell writes it recognises on Claude, and each
     file an `apply_patch` call adds, updates, deletes or moves to, a relative
     path being read from the folder the call runs in.
   - On Codex the arguments that register the guard name the agent's
     investigation and the main checkout it was started in. The guard judges
     every call of that session by them, whatever folder the call runs in and
     whether or not the investigation's ledger holds the session's id.
   - The refusal is the one a Claude agent gets and reaches the agent as the
     result of its call.
   - The launch arguments of a Codex investigate agent register the guard as a
     `PreToolUse` hook for that session alone and trust that one hook by the
     hash Codex gives for it (`currentHash` of the app server's `hooks/list`),
     without `--dangerously-bypass-hook-trust`. Every other hook is trusted or
     skipped as in any Codex session, no other Codex session gets the guard,
     and the hooks `harness/config/hooks.toml` registers for Codex stay as they
     are. `harness/workers/scripts/providers.py` makes these arguments.
   - Before it launches a Codex investigate agent, `start` asks `hooks/list`
     with the same arguments. When the guard is not listed as enabled and
     trusted, or the list cannot be had, `start` launches no agent and fails as
     it does today when a launch fails, with the reason.
   - The comment on `spec-guard` in `harness/config/hooks.toml` and the
     docstring of `spec_guard.py` no longer say that the guard is for Claude
     only, and say where it is registered for Codex.
3. **Follow-ups.** `form_breaks` of `scripts/investigation_states.py` names as a
   break of the form each item of `## Follow-ups` that does not begin with the
   id of a row `investigate.py follow-up` recorded for this investigation,
   followed by a colon, as the command writes it. The break names the
   `follow-up --text` command that records such an item. `checking` and
   `approved` therefore answer `form` for a Spec with an item written by hand.
   The text after the id is not compared, and a recorded row without an item is
   no break.
4. **A decision that does not land.** `unit` and `relation` of
   `scripts/new_decision.py` say themselves what to do when their record does
   not reach main.
   - Where a run lands its record, it prints on stderr, after the body is
     accepted and before it commits, the id of the record, and that unless the
     run ends with a result that says `"landed": true` the agent does not run
     the command again for this record or a newer one in its place, but tells
     the owner the reason and what the run left, and waits for what the owner
     says. So the text is there also when the run is killed while it lands.
   - Run in a main checkout whose HEAD is a branch other than main, where the
     record is written and not committed, it prints on stderr the files it
     wrote, that they are not committed, and the same instruction.
   - A run that refuses before it writes anything keeps the message it has
     today. One that refuses the body also says that nothing was written and to
     correct the body and run again.
   - `failure`, and a run in a lane's worktree, print what they print today.
5. **The start brief.** It holds, in this order, the main session's
   understanding, the failure records the work started from where there are
   any, the agent's role, the inputs and the writing rules of item 6.
   - The role says only: that the agent talks with the owner in its tab and
     writes the Spec in the prepared file, whose path it gives; that it asks
     the owner what only the owner can answer and writes no open choice as
     settled; that before it offers a choice it looks up the decision units
     that bear on it, shows each with its reason and asks whether to keep or
     change it; that it records a choice the owner settles when it changes an
     earlier decision or its reason will be wanted later, with its relations to
     the earlier units; that it runs `follow-up` at once when the owner
     decides on later work, also while the lane is open; that before it gives the investigation up it asks the
     owner which of the units it recorded no longer hold, and records newer
     ones for those; that it shows the owner what of the work only the owner's
     eye can judge, and saves the references the owner hands over in
     `references/` of its own directory; that it runs `checking` by itself once
     the Spec holds every change decided and no question to the owner is open;
     and that `approved` and `stopped` are run only on the owner's word.
   - The role names these commands with their arguments: `new_decision.py show`
     and `unit`, and of `investigate.py` `follow-up`, `state checking`,
     `state approved` and `state stopped`.
   - The inputs are the list of gitignored paths the brief names today, with
     the limit on the use of the credentials among them that `LINK_RULES`
     states today.
   - Everything else in `ROLE` and `LINK_RULES` is removed, as is the checklist.
     The review goes on reading the checklist.
6. **The writing rules.** `SPEC_RULES` of `scripts/investigate.py`, which the
   agent and the review read, no longer states what `spec_form_breaks` of
   `scripts/todo_v3.py` checks or `render_spec` puts in place: the title line,
   the names, order and number of the headings, and that the writer does not
   change `## Constraints`. It keeps what each section holds, that a section
   other than `## Scope` may be empty, and its other rules.
7. **The messages of an investigation.** The `[review] ` messages
   `scripts/investigation_states.py` makes no longer tell the agent to run
   `state escalation`. The command stays as it is, and the `[lane] ` messages of
   `harness/farm/kept.py` go on asking for it.
8. **Documents.** `skills/investigate/SKILL.md` says of the start brief what
   item 5 makes it hold, and no longer that the brief tells the agent not to
   edit, create or delete anything in the gitignored paths or where a tool's
   write into a dependency directory lands.
   `skills/investigate/scripts/script_ownership.json` follows it.
9. **What is running.** An investigation started before the work lands keeps
   its start brief and launch settings. Items 3, 4 and 7 apply to it from the
   landing on.

## Judged by the owner

## Preconditions

## Constraints

- The worker completes the work in the lane's worktree within the lane
  contract. The owner decides landing and irreversible operations.
- A worker's edits to the adopted Spec are limited to its Execution notes.
- What can be measured now is measured now, not left for later. When a
  measurement needs the owner's action, everything that action makes
  measurable is measured once the owner has taken it.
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
- The Spec writes no illustrative example: no made-up value, path, name or
  text that stands for a kind of thing.

## Non-goals

- The settings, guards and briefs of lane workers and of main sessions do not
  change.
- The guard does not become a complete barrier: a write it does not recognise
  on Claude today, such as one from inside an interpreter, stays unrecognised.
- What items 1 and 2 add to the launch arguments holds for the process `start`
  launches. An agent resumed in a new process, as herdr does after a restart,
  is not given them again.

## Follow-ups

- t-ah-20261205-005943: Make an investigate agent that is brought back after a restart of herdr or of the machine run with everything it was launched with: model, effort, permission mode, the settings and environment of its role, and on Codex the guard on writes outside its own directory. herdr resumes a restored agent with a fixed command, claude --resume ID or codex resume ID, and by its published source adds none of the launch arguments; this was read on 2026-12-05 and not tried on this machine. Find out what a resumed agent really runs with, and whether lane workers are affected too.

## Execution notes

- Item 1: `flags.py` `CLAUDE_INVESTIGATE_ENV`, passed when the role is the investigate agent.
- Item 2: `providers.py` makes the Codex arguments (`hooks.PreToolUse` and `hooks.state` as `-c` overrides, the hash read through `hooks_list` of `skills/codex-ops/scripts/client.py`) and refuses with `guard_unlisted`; `spawn.py` hands it the investigation and the main checkout; `spec_guard.py` takes `--investigation` and `--main`. A shell `apply_patch`/`applypatch` reaches a hook only as a shell call, so its heredoc or argument is read too. What Codex 0.174.0 gives a hook is recorded in `skills/codex-ops/reference/codex-manual.md` §13.
- Items 3 to 7: `investigation_states.py` (`hand_written_follow_ups`, the `[review]` texts), `new_decision.py` (`BodyRefused`, `NOT_AGAIN`, `file_record`), `investigate.py` (`ROLE`, `LINK_RULES`, `SPEC_RULES`, `brief_text`).
- Item 8: the two named files; the docstring of `checklist()` in `harness/barecheck/scripts/bare.py` no longer says the agent judges by it.
- Measured with a local stand-in for the model, on Claude Code 2.1.337 and Codex 0.174.0: with the item 1 setting each Claude Bash call starts at the project root, also after a call that named a folder outside it, and without the setting the folder carries over; Codex carries no folder over; the guard arguments refuse the recognised writes with the workspace-write sandbox on and show no hook-review prompt in the TUI.
- Not measured: a run with a real model, and `investigate.py start` launching a real agent through herdr. No test was added.
