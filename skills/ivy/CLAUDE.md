# ivy (thin skill) ── doctrine and baking tools only

The ivy app (server, templates, canonical strike layer, tests, .ivy views, bugs/, narrative/) lives in its own repo: `~/Projects/ivy` (independence 2026-07-17, subtree split with history). Do not add app code here; fix app issues there.

This directory keeps only what an agent needs to bake and judge views in any repo:

- SKILL.md ── entry point (serve command points at `~/Projects/ivy/.ivy/serve.sh`, :8090).
- reference/ ── view doctrine (design, strike mechanism, onboarding, aggregation, migration, view-style; grill-genre is a pointer to the grill skill).
- scripts/playbook.py ── index into reference/; open only the section you need.
- scripts/repro_gate.sh, scripts/mutate_gate.sh + tests/*_fake.ts ── test-forge gates (fakes exercise `../scripts/<gate>.sh`, so they must stay side by side).
- templates/verifier-prompt.md, templates/mutant-adversary-prompt.md ── executor prompts.
- agents/openai.yaml ── Codex `$ivy` interface.

Governance (_dev four-role ledgers) for ivy lives in the app repo, not here.
