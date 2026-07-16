# 2026-07-17: English unification of model-facing natural language

Grill settled (tree frozen at `_dev/archive/grill/english-unification.md`, plan at `_dev/plan/english-unification.md`). Owner's calls:

- The motive was reframed during the grill. The entry request cited cost (Max x20, 440USD/mo) and Chinese models' weak Japanese; the owner's struck answer named the real driver: going English-native as an AI user, because every model's training corpus is English/Chinese-heavy and Japanese-thin, so English-written docs are "native" to all models and to agent-to-agent handoffs. Cost is secondary ("正直そこまで値段は気にしていない"); open-source catch-up interest is part of the driver.
- Language line: model-facing natural language (SKILL.md, reference/, agent definitions, LLM executor prompts, ledgers, commit messages) goes English, forward-only. Human-facing surfaces (ivy views, grill trees, plans, narrative, owner chat) stay Japanese. Owner named grill/plan explicitly as the human side.
- No bulk translation of the existing corpus (measured: 121 of 196 tracked md files, ~99k Japanese chars in this repo). Retro-translation only for docs a cheap model will actually consume, one file at a time with behavior verification.
- The premise "Chinese models are weak in Japanese" is accepted by the owner as certain (distillation-model fate) without an A/B pilot; the planned GLM 5.2 trial therefore tests capability in the mechanical-executor seat, not language.
- Kimi 3 (soft-launched 2026-07-15, API price unpublished) is not decidable today; GLM 5.2 represents the tier for now (API $1.40/$4.40 per MTok; Coding Plan $18/$72/$160 monthly, 3x peak quota clause).
- Judgment and owner chat stay on Claude; cheap models enter only the mechanical seat of the existing opus/sonnet two-tier policy.
