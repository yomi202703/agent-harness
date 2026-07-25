# Delegation default becomes grok, not claude

Date: 2026-07-25
Status: adopted (global working preferences amended)

## Decision

Owner ruling: from now on a spawned worker defaults to grok rather than claude. `harness/global/CLAUDE.md`
"Do it yourself" now carries the rule, and `harness/generated/AGENTS.md` was re-rendered so the Codex
surface carries the same text.

The rule is scoped to spawns that actually choose a harness: a firstmate crewmate or scout, a
shell-launched worker, any dispatch that names a CLI. It pins `grok-4.5` and caps reasoning effort at
`high`.

## Why the scope is split rather than universal

The previous single bullet told every subagent spawn to pin opus or sonnet. That cannot simply be
replaced, because two different kinds of spawn were sharing one sentence.

The Agent tool and workflow agents inside a Claude Code session cannot launch another CLI; their model
axis accepts claude models only. Writing "default to grok" as a universal rule would produce an
instruction that surface structurally cannot honour, which is the failure class the same document
already names (a plan that stalls mid-execution). So the model-pinning rule stays, explicitly scoped to
the fixed-harness case, and the grok default governs the harness-choosing case.

## Measured facts behind the pins

- grok 0.2.112 accepts exactly one model, `grok-4.5`.
- Its reasoning-effort ceiling is `high`; both `xhigh` and `max` are rejected with
  "use one of: high, medium, low".
- Effort and model are per-spawn axes in firstmate's dispatch, so the pin is expressible where the rule
  applies.

## Known problem this decision inherits

Measured the same day: grok, pi, and opencode have no global instruction file on this machine, while
claude reads `~/.claude/CLAUDE.md` and codex reads `~/.codex/AGENTS.md` (a symlink to the rendered
global). So a grok worker does not read these working preferences at all - including this rule.

Making grok the default therefore makes the default worker the one blind to the owner's conventions.
Evidence: every grok scout run on 2026-07-25 produced its report without the house output style or the
language policy. The repair is tracked as firstmate backlog item `harness-global-prefs-gap`, and the
mechanism already exists and is proven for codex (`scripts/render_harness.py` plus a per-harness
adapter, then place the rendered file where that harness reads global instructions - verified
empirically per harness, never assumed from a filename).

Consequence recorded deliberately: firstmate's own crewmate default switch (`config/crew-harness`) was
NOT flipped to grok as part of this decision. Flipping it before the instruction-reach gap closes would
route ordinary work to a worker that cannot read the rules it is working under. Flip it once that gap is
closed, or accept the style rework knowingly.
