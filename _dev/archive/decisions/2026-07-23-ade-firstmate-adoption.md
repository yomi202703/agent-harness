# 2026-07-23: Adopt Kun Chen ADE agent layer; dev-work entry point moves to firstmate; cmux heads to retirement

## Decision

- The default entry point for development work moves from cmux (and from orchestrate-driven delegation in main) to the firstmate captain-and-crew model: the owner talks to one captain session in `~/harness/firstmate`; crewmates run in isolated treehouse worktrees under the herdr backend with the no-mistakes pipeline as the quality gate. Non-dev flows (catchup, stream, zeitgeist, personal-ops) stay on the existing ~/.claude harness. The orchestrate skill remains available but is no longer the default for dev work.
- Terminal base for dev work moves to WezTerm (config now in ~/dotfiles, Kun Chen's base merged with the owner's workspace declarations). The owner's daily terminal had been the cmux app itself.
- cmux is NOT removed yet: it stays installed until firstmate has run real work for ~2 weeks stably (TODO Deferred item carries the trigger). This supersedes the earlier cmux-vs-Tabby parallel-trial direction (`_dev/plan/cmux-migration.md`, TODO item "run the cmux parallel trial"): the comparison target changed from Tabby-vs-cmux to cmux-vs-(WezTerm+herdr+firstmate).

## Why

Owner's stated pains with cmux: no visibility into what each agent is doing, and the cognitive load of directly managing N concurrent agents. Kun Chen's stack (video 5N-okeDdIuI + repos firstmate/treehouse/no-mistakes/herdr) removes both by construction: herdr gives semantic per-agent state (working/blocked/done) instead of pane polling, and firstmate makes one captain the only conversation partner. Owner explicitly framed this as "I adapt to the ADE standard", not "bend it to my habits". Design and acceptance: agent-harness `_dev/plan/ade-absorption.md` (approved via superpowers brainstorming, executed same night).

## What happened (evidence, same night)

- Setup: WezTerm config merged + Hack Nerd Font (dotfiles 90fcfa2), herdr 0.7.5/protocol 17 with Kun's keybinds (f113c63), firstmate cloned with `config/backend=herdr` and `config/crew-dispatch.json` pinning crew models to claude opus/sonnet only (policy: no Fable subagents). BOOTSTRAP_INFO confirmed the dispatch config active.
- Pilot run on private repo yomi202703/fm-pilot: 3 tasks through the captain only. Scout report (171 lines, evidence-grounded) at firstmate `data/pilot-audit/report.md`; README ship → PR #1 checks green; wordcount ship → no-mistakes review found 2 real findings, fixes applied, re-review passed → PR #2. Both PRs left unmerged per standing order. Crew meta recorded harness=claude model=sonnet; herdr API showed both agents with semantic working state and task-titled tabs; worktrees isolated under ~/.treehouse. Entire crew run happened with no attached client (detach survival).
- leak-check unaffected: agent-harness hooks live via core.hooksPath=scripts/git-hooks (pre-commit/pre-push intact), `leak_scan.sh --tracked` passes (one known template binary warn).

## Constraints learned

- The Claude Code auto-mode classifier does not let a controller session approve another session's permission prompts (send-keys of "1"/"2" and skip-permissions launches are blocked). Captain permission gates therefore need the human, or a launch-time permission posture the human sets. Recorded in ~/dotfiles/docs/ade.md.
- Driving a Claude Code TUI via tmux: a standalone Enter can silently fail to submit; send clear+text+Enter in one tmux command.
- The no-mistakes fix loop can churn (worker restarted the run once instead of letting it finish); the captain caught and reported it correctly. Watch for convergence on bigger diffs.

## Deferred (backlog lives in `_dev/plan/ade-absorption.md`)

Nix/nix-darwin base, Neovim diff-review flow, gnhf, axi CLIs, voice input, statusline; brainstorm reserved on md/ascii vs lavish HTML planning (owner has prior adopt-then-drop history with HTML planning surfaces).
