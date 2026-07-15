# Current status

- Exact Claude global guidance, seven typed agents, and twenty-seven skills are shared with Codex through generated adapters.
- One secret-free hook schema renders Claude and Codex lifecycle hooks with machine-specific paths at install time.
- Claude settings are managed by scoped merge; unrelated hooks and settings survive install and rollback.
- The `~/.claude` surface carries no competing config system. The anywhere-agents template applied during the research sweep was removed, leaving only owner hooks and harness-managed personal-ops hooks.
- The statusLine and the cross-agent quota command are harness-managed surfaces sharing one module, which owns both sides of the rate-limits cache contract. The superseded bash statusline and its SwiftBar reader are gone.
- Hook specs can register a script another project owns, give each event its own arguments, and carry a matcher. The Tabby attention hook, lost when the anywhere-agents template overwrote its hand-written registration, is declared through that path and is now re-emitted by every install.
- Skill `_dev/` state remains protected by the pre-install hash gate.
- Full isolated-HOME install, probe, rollback, Claude hook dependency checks, and two-clone Git transport pass as part of the twenty-test suite.
- The mac-main live runtime was transactionally cut over as group `20260715T154510-42485180`.
- Fresh Claude and Codex processes discover global guidance. Lifecycle hooks from both clients write personal-ops telemetry.
- Codex CLI was upgraded from `0.139.0` to `0.144.4`; the harness probe now guards that empirically required minimum.
- Ivy provides the human workbench without the retired ADE runtime. Delegated implementation uses `orchestrate`, while `yolo` continuously executes an approved plan.
