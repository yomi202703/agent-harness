# intake

The run-bootstrap phase. Runs ONCE at the start of a run, before cycle 1's P0. It fixes the owner's INTENT for this run so the loop never silently invents a scope, a constraint, or a stop condition (the failure this phase exists to prevent: the skill drifting into constraints nobody asked for). It borrows /grill's method (a few sharp questions; never ask what the research itself would answer) but does NOT invoke grill and does NOT emit a plan md ── its output is written into the vault.

## When it runs (kick-off only; this skill is unattended-first)
Intake runs ONCE, at the birth of a run, never per cycle and never mid-run. This skill is unattended-first: a human touches it only at the kick-off, and only if present. The three cases:
- Attended kick-off (a human is present when the run starts ── this INCLUDES starting a night-run before sleeping: the kick-off is attended even though every cycle after it is autonomous): FIRST orient with a light WebSearch (see "Orient before asking"), THEN ask the owner a small set of sharp questions via AskUserQuestion, applying the Scope question-design discipline ── the unconstrained / "none" / "until I stop it" option is ALWAYS present as an EQUAL, never a lone pinning option. A loop-authored option selected here does not pin a free variable; only an explicit owner commitment pins (recorded in the assumptions register). The owner answers (or accepts the defaults in one tap), then the loop drives unattended.
- Continuation (a later cycle, or an auto-wakeup / TTL-refresh of an EXISTING run): no intake ── the run's scope is already in the vault STATUS.md; read it and carry on. Intake is once, at birth.
- Headless kick-off only (a NEW run started by cron / CI with nobody to ask): SKIP the questions, use the defaults below, and defer every intake question into the report's question candidates. Never block an autonomous run on intake. This is consistent with Night-run conduct (no mid-run AskUserQuestion) ── intake is the one attended touch point, at the kick-off, and it is simply skipped when there is no one to ask.

## Orient before asking (counter the training-cutoff)
On an attended kick-off, BEFORE asking anything, do a light WebSearch orientation on the topic (a few queries: current state, active sub-areas, live terminology, what changed recently). Why: otherwise the questions get framed on the model's TRAINING-CUTOFF priors, which are stale and a bias source (the same prior-anchoring the hermetic rule fights) ── a quick read of the CURRENT landscape makes the questions sharp and, crucially, surfaces the REAL current sub-directions so they can be offered as EQUAL options, instead of the model's guess at what matters. This is the fix for asking a mis-framed question from a cutoff-era prior.
- Anchor to the REAL current date (the harness injects it, e.g. 2026-07; the model's training-cutoff sense of "now" lags reality ── never search from it). Apply it per deep-strict's two-axis craft, NOT by year-tagging everything: the literal current year-month rides the FRESHNESS axis (latest), while the CANONICAL axis stays undated so foundational works are not buried (year tokens hide the standard answer ── that is why the axes are split).
- Time-box it: orientation for question-design, not research ── a few searches, minutes, not a cycle.
- It informs the OPTIONS you present (real current directions as equals beside "explore freely"); it never pins a direction you pre-decide. Authoring or selecting an option still never pins ── only an owner commitment pins.
- Do NOT write it to the vault: findings belong to P2+; here they only shape the questions.
- Not a hermetic-rule violation: that rule forbids reading other VAULTS / past runs as priors, not reading the current public landscape of the topic.
- Skipped on a headless kick-off (no questions to sharpen) and on a continuation (scope already set).

## What it asks (comprehensive in coverage, small in count)
Four things, each with the unconstrained answer as an equal default:
1. Direction / sub-question: a specific angle to converge on, OR explore the whole space freely. Default = free exploration.
2. Constraints for THIS run: any real constraint (exclude X, only open-weight, a hardware/time/language bound, ...), OR none. Default = none. Constraints are a per-run input, never structural.
3. Completion condition: run to N rounds / a coverage target / until a specific question is answered / until the owner stops it. Default = until stopped.
4. Deliverable shape: the vault map + per-cycle report (default), plus any extra the owner wants (e.g. an HTML report at the end). Default = vault map + report.

Keep it to a few questions. Do not ask what a cycle would discover (that is research, not intake). Do not enumerate constraints FOR the owner ── ask whether there are any, with "none" first.

## Defaults (the unconstrained baseline)
Direction = free exploration; constraints = none; completion = until stopped; deliverable = vault map + report. These are what an unattended run uses, and the one-keystroke equal-default an attended run can accept as-is.

## Where the answers are written (anchor to owner-stated intent)
- The vault STATUS.md `## scope` block (the top block of STATUS, preserved verbatim across the per-cycle rewrite): direction, constraints, completion condition, deliverable shape ── verbatim as the owner stated them (or the defaults above). Every cycle re-reads this at P0, so the run stays anchored to OWNER intent, not loop-invented scope. There is no per-vault schema file; the schema lives once in the skill (reference/vault-schema.md).
- The assumptions register: each owner commitment recorded with owner-committed = yes (the only things that may become pinned / load-bearing). Anything the loop assumed on the owner's behalf stays owner-committed = no.

## The completion condition is honored
The intake's completion condition is a real stop trigger, ADDITIONAL to the never-stall convergence stop: when the owner set N rounds or a target question, the loop fires `stop-and-report` when it is met, not only on frontier-empty convergence. "Until stopped" keeps the autonomous-continuation behavior (the convergence stop rule governs). Record the completion condition where the coordinator can check it each cycle (vault STATUS.md scope + the cycle report's gate line).

## Re-intake on steer
If the owner steers mid-run (a new direction, a new constraint, a changed stop), that is a fresh partial intake: update the vault STATUS.md scope + assumptions register with the new commitment and carry on. The loop never re-invents; it only records what the owner newly stated.
