# Current status

- Three canonical skills are implemented: stream, self-model, and self-harness. pattern-coach was retired into stream's investigation route.
- Stream is scoped to capture, review, attention, and investigation. Walling routes to grill and repo-scoped tasks/decisions route to the owning repository; `20-work/` is legacy and read-only.
- personal-ops delegates to stream as a compatibility alias.
- The package is integrated into `~/Projects/agent-harness`; the parent registry owns Claude and Codex installation.
- Codex and Claude Code trajectory collection, stream daily-review compilation, daily self-model compilation, ChatGPT prompt collection, and daily harness evaluation have macOS installers.
- Self-harness classifies proposals through a durable fail-closed state machine, auto-applies only the narrow managed-skill description allowlist, recovers or isolates interrupted mutations, and supports immediate explicit approval with backup and rollback.
- Proposals stamp a falsifiable `predicted_impact`; the `verify` command grades it against later trajectory evidence into a keep|revert|partial verdict artifact, without mutating any target or the proposal state.
- `deliver-next` gives Codex automations one idempotent daily boundary; a separate monthly automation asks for behavior corrections without taskifying the answer.
- Stream reviews pending ingress through yesterday at 03:00 into validated source-backed projections without automatic idea capture, promotion, or task creation.
- Raw evidence stays machine-local; bounded derived state uses the personal-ops data root.
- The test suite contains 151 passing tests.
- The parent repository has no configured remote.
- The next operational edge is sustained dogfood of automatic proposal delivery across natural sessions and a second machine.
