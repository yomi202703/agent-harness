# Active

- P1: Create GitHub private remotes for agent-harness, tabby-claude-status, pdftomd, and 産業関係論_試行問題集 after per-repo secret scans; verify agent-harness fresh clone renders (plan: second-machine-transport phase 1).
- P1: Push lab_akatsuki_pipeline's two ahead commits and reconcile ai-wiki-skill's diverged history, local 16 versus origin 19 (plan: phase 2).
- P1: Owner-assisted: join Mac and the always-on desktop to one tailnet, then stand up desktop bare repos for personal-ops, personal-recommender, and recall (plan: phases 3-4).
- P1: Verify clone, fast-forward sync, render, and doctor on a second environment (plan: phase 5; full Windows install verification stays W1).

# Deferred

- P2: Add the first shared MCP declaration after its non-secret fields are selected [owner selects a shared MCP].
- P2: Vendor wrapper-piercing destructive-command classification (ssh, bash -c, docker exec) from the Apache-2.0 anywhere-agents guard [owner decides whether the capability is wanted].
- P2: Reconcile the machine identity the two renderers default to, `platform.node()` in render_harness against the literal `default` in harnessctl, which leaves machine-scoped config with no name to key on [owner decides which identity is canonical].
- P2: Scope the tabby-claude-status hook to machines that run Tabby, so probe stops reporting its script missing on machines without it [second PC is provisioned].
- P2: Prune a retired skill's symlinks from both surfaces on install, since removing it from the registry leaves them behind and `--retire-legacy` covers only the retired Codex location [owner decides whether retirement should prune automatically].
- P2: Take a per-user lock around the `~/.claude` writes, since two concurrent installs both write settings.json [owner hits a concurrent install].
- P2: Measure what `orchestrate` costs on a real run, since the yolo retirement was decided on yolo's measurement and orchestrate's SKILL.md alone [orchestrate runs on real work].
