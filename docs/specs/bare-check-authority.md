# What the investigation bare check reviews

## Scope

- `scripts/investigate.py` gives the investigation bare check the current Spec as its sole repository material. Remove the starting idea's `summary` and legacy `owner_words`, the originating failure records, and the repository snapshot from the investigation check's inputs. Update `harness/global/reference/governance-failures.md` to describe delivery of the failure records to the investigate agent's start brief.
- Remove the investigation check's resumed reconsideration turn that supplies earlier findings and their quotations. Each investigation review reads the current Spec as the source of settled design and scope decisions.
- The investigate agent's brief in `scripts/investigate.py` tells the agent to ask the owner about material design premises that only the owner can supply before writing the dependent choices as settled in the Spec. When the owner resolves a design question by leaving the matter out of the work, the agent records the exclusion in `## Non-goals`.
- `skills/barecheck/reference/check.md` defines an investigation review prompt that `skills/barecheck/scripts/bare.py` uses for investigation checks in place of the shared prompt for implementation verification. Remove the investigation check's comparison against the starting proposal, its `over-built` judgment, and its instruction to look up past decisions or other contracts in the repository. The investigation check reports contradictions within the current Spec and identifies material design choices and premises that the Spec leaves open, including premises behind choices it already states. The check treats exclusions under `## Non-goals` as settled scope decisions.
- `scripts/investigate.py` supplies `SPEC_RULES` as review instructions. The investigation check reports violations it can establish from the current Spec, including requests to rewrite admitted Specs. The investigate agent inspects the repository for Markdown files that describe the behaviour being replaced and names those files in Scope as required by `SPEC_RULES`.
- The investigation check searches the web for how comparable work is designed and uses those sources to identify choices worth considering, such as the expected workload for a database. When it reports a design choice the Spec leaves open, it cites the relevant passage and the sources that explain why the choice matters.
- The investigation check verifies claims the current Spec relies on about external tools and services against their current official documentation. When it finds a mismatch, it cites the Spec passage and the official source that establishes the mismatch.
- The investigation check's report distinguishes open design choices from concrete findings about the Spec. The investigate agent's brief in `scripts/investigate.py` directs the agent to ask the owner about the open design choices the check reports, using the cited sources to explain why each choice matters. The agent applies its existing instructions for resolving concrete findings.
- Retire the repository-wide rule on exceptional cases established by `d-ah-20261109-030817`. Remove the `## First principle` section from `AGENTS.md` and remove the opening paragraph's reference to that section and its decision. `CLAUDE.md` is a symlink to `AGENTS.md`. Record the retirement in a new decision unit under `docs/decisions/units/` with a `supersedes` relation of extent `whole` to `d-ah-20261109-030817` under `docs/decisions/relations/`.

## Follow-ups

- Measure which actionable findings the lane outside check adds beyond the other lane checks, whether it cites the starting idea to reopen exclusions settled in the adopted Spec, and how much time it adds, to decide whether the lane needs it.
- Decide whether to keep yolo investigations and, if retained, how open design questions affect when they end.

## Execution notes

- Investigation reviews receive the current Spec inline with `SPEC_RULES` and use a fresh web-enabled session. The history file remains an archive of delivered findings. Failure records reach the investigate agent in its start brief.
- The review labels open design choices separately from concrete findings. The agent brief connects those choices to owner questions and records owner-approved exclusions in `## Non-goals`.
- Decision `d-ah-20261120-151115` retires the repository-wide exceptional-case rule. Relation `r-ah-20261120-151120` records the whole supersession.
- The updated Codex workflow guard failed against the previous review path and passed after the change. A disposable Claude probe verified fresh sessions, web-only tools and the structured finding kinds.
- The row acceptance command passed all 29 checks with a short temporary directory. Failure record `f-ah-20261120-151345` captures the first run's socket path limit.
- Codex investigation reviews use disposable homes and an empty working directory outside the checkout. The review keeps live web search and disables local image reads. The fixing review reproduced global `AGENTS.md` loading on the previous path and verified its removal with Codex's prompt inspection. Failure record `f-ah-20261120-151837` and the updated Codex workflow guard record the result.
