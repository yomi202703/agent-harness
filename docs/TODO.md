# Active

- P1: Owner-assisted: join the Windows desktop to the tailnet (mac-main already joined), enable its OpenSSH Server plus Git for Windows, stand up bare repos for personal-ops, personal-recommender, recall, and pdftomd, then set remotes and push from mac-main (plan: phase 4; the four repos are already local git on mac-main, secret-clean, remote-less).
- P1: Verify clone, fast-forward sync, render, and doctor on the second MacBook (plan: phase 5; W1 Windows verification now targets the desktop and waits on [owner decides to run Claude Code/Codex there]).
- P2: Decide whether agent-harness's sole branch migrate-agent-skills should be renamed to main before the second machine clones it [owner decides].
- P2: reference-polish wrapped (18 ideas adopted over 3 cycles; the best idea and one runner scripted as drift_scan.sh / detect.sh). Deferred candidates only, resume if wanted: leak-accept-hash-ledger (cycle 1, self-assessed thin), and a possible cycle 4 on a new angle (secret-scanner rule databases, presidio PII, or the Lua/AI validator families) [owner decides whether a further cycle earns its cost].

# Deferred

- P2: context-prepay mechanism grill (veins harvest item 2): generate a compressed structure diagram (mermaid or similar) once per work unit and preload it via --append-system-prompt to skip codebase exploration. Deferred from apply-veins-harvest (the other 3 harvest items were doc/principle edits; this is a new mechanism needing its own design: generation unit, generator, storage, injection point) [owner opens the grill].

- P1: Unstick the stream daily review: pending shards for 2026-07-14 (partial) / 07-15 / 07-16 stay in 00-inbox until the compile cost question is decided ── cheaper model (`PERSONAL_OPS_REVIEW_MODEL=haiku`), higher budget (~$2/day sonnet), or delta-only compile redesign (see decisions/daily-review-budget) [owner picks the cost option].
- P2: Run the GLM 5.2 mechanical-seat trial on the English test articles (implementer agent + xlsx-router) per english-unification phase 1 [owner subscribes GLM Coding Plan Lite].
- P2: Add the first shared MCP declaration after its non-secret fields are selected [owner selects a shared MCP].
- P2: Vendor wrapper-piercing destructive-command classification (ssh, bash -c, docker exec) from the Apache-2.0 anywhere-agents guard [owner decides whether the capability is wanted].
- P2: Reconcile the machine identity the two renderers default to, `platform.node()` in render_harness against the literal `default` in harnessctl, which leaves machine-scoped config with no name to key on [owner decides which identity is canonical].
- P2: Scope the tabby-claude-status hook to machines that run Tabby [owner wants Tabby-machine scoping]. The hook body is now harness-owned and installed on every machine, so the probe-missing report that motivated this is resolved (see `docs/decisions/2026-07-17-tabby-integration.md`); it is now an unconditional entry, so future scoping means reverting two places, the `entries()` SurfaceEntry and the `hooks.toml` registration.
- P2: Upstream the `tabby-scroll-fix` local fix, one commit (split-chunk escape and double-patch) not on the a-rank remote, so the README clone step reproduces it on a fresh machine, or accept the gap [owner pushes it to a personal fork or decides to drop scroll-fix].
- P2: Prune a retired skill's symlinks from both surfaces on install, since removing it from the registry leaves them behind and `--retire-legacy` covers only the retired Codex location [owner decides whether retirement should prune automatically].
- P2: Take a per-user lock around the `~/.claude` writes, since two concurrent installs both write settings.json [owner hits a concurrent install].
