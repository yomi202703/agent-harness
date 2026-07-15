# Current status

- Exact Claude global guidance, seven typed agents, and twenty-six skills are shared with Codex through generated adapters.
- One secret-free hook schema renders Claude and Codex lifecycle hooks with machine-specific paths at install time.
- Claude settings are managed by scoped merge; unrelated hooks and settings survive install and rollback.
- The `~/.claude` surface carries no competing config system. The anywhere-agents template applied during the research sweep was removed, leaving only owner hooks and harness-managed personal-ops hooks.
- The statusLine and the cross-agent quota command are harness-managed surfaces sharing one module, which owns both sides of the rate-limits cache contract. The superseded bash statusline and its SwiftBar reader are gone.
- That quota code is Apache-2.0 anywhere-agents, admitted by the accidental bootstrap rather than chosen. It is kept, and both files carry a provenance line naming upstream. The rule for absorbed code is one such line and nothing more: git holds the diff, and a record of local changes would rot on the next edit. Attribution is housekeeping rather than obligation, since the repo has no remote and is never published.
- `env` and `statusLine` are declared in `harness/config/settings.toml` and owned outright, so audit reports drift on either. `permissions` and the keys the Claude UI writes stay undeclared and are rejected at render. Undeclared territory is what let the accidental bootstrap sit unnoticed for forty minutes.
- The origin of anything from outside the repo is recorded in `_dev/sources.md` under the `sources` role: what it is, where it came from, and whether it was borrowed or passed over.
- Generated agent config is gated at 16384 bytes per file, because every byte loads into every session permanently.
- Hook specs can register a script another project owns, give each event its own arguments, and carry a matcher. The Tabby attention hook, lost when the anywhere-agents template overwrote its hand-written registration, is declared through that path and is now re-emitted by every install.
- Skill `_dev/` state remains protected by the pre-install hash gate.
- Full isolated-HOME install, probe, rollback, Claude hook dependency checks, and two-clone Git transport pass as part of the thirty-seven-test suite.
- The mac-main live runtime was transactionally cut over as group `20260715T154510-42485180`.
- Fresh Claude and Codex processes discover global guidance. Lifecycle hooks from both clients write personal-ops telemetry.
- Codex CLI was upgraded from `0.139.0` to `0.144.4`; the harness probe now guards that empirically required minimum.
- Ivy provides the human workbench without the retired ADE runtime. Delegated implementation and approved-plan execution both run through `orchestrate`; `yolo` is the owner's word for the latter and routes there. Its dispatch contract scales to whether a task carries a design judgment, and an independent reviewer reads the whole branch once every task is done.
