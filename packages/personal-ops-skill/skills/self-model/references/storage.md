# Self-model storage

Persist only after the user asks to save or accepts the proposed model.

Store under:

```text
~/personal-ops/30-reviews/self-model/
  INDEX.md
  observations/
    YYYY-MM-DD.json
  weekly/
    YYYY/
      YYYY-MM-DD.json
    latest-summary.txt
  features/
    <feature-id>/
      CURRENT.md
      evidence/
        YYYY-MM-DD-<study>.md
      history/
        YYYY-MM-DD.md
```

`CURRENT.md` is the compact working model for one feature. Evidence files contain bounded observations and source references. Before a material revision, copy the old `CURRENT.md` into `history/`; then update the current file and `INDEX.md`.

Keep source locations local and portable where possible. Do not copy whole transcripts into the model. Store a short paraphrase, timestamp or line reference, surface, device, session ID, and the interpretation boundary.

Raw prompts and bounded analysis packs are not part of the synced self-model store. Keep them device-local under:

```text
~/.local/share/personal-ops-self-model/
  raw/chatgpt/
  packs/
  logs/
  chatgpt-extension/
```

Daily observation files are generated reductions, not stable traits. Weekly compilation is the only automatic writer for feature `CURRENT.md`; it must archive the previous version first and enforce the model-contract evidence ceiling in deterministic code.

The self-model describes; it does not schedule. It has no downstream route: `stream`, which
used to take ideas, commitments, and behaviour experiments, was retired on 2026-07-23 and
nothing replaced it. Ideas and design questions go to `grill`; anything scoped to a repository
goes to that repository's own TODO, STATUS, and decisions. `10-ideas`, `20-work`, and
`40-investigations` under `~/personal-ops` are frozen and take no new writes.
