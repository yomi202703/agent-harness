# Reviewer smoke wrote test strikes into the real workbench.strikes.md

- Date: 2026-07-17 / found by main during T9 integration (foundation-fixes round)
- Symptom: after T13 (fresh review of the terminal retirement), the real
  `.ivy/workbench.strikes.md` contained two test strikes ("T11 review test
  strike"), and main's `git add -A skills/ivy` swept them into commit 4192930.
  Zeroed in the follow-up commit.
- Mechanism: the reviewer ran its own ivy-serve on an alternate port and used a
  disposable fixture root for TREE operations, but the strike layer's write
  target comes from `main[data-strikes]` + server ROOT (= the real skill dir,
  because the self-server was started from the real checkout). A fixture root
  redirects the tree, not the strikes resolution. So "alt port + fixture root"
  is NOT sufficient isolation for strike-write tests; the strikes file must
  itself live under a disposable copy of the skill dir (as tests/e2e_webview.mjs
  does with its own root + view + strikes fixture).
- Same family as bugs/2026-07-15_e2e-tree-writes-into-home.md: isolation that
  covers one axis (tree root) silently misses another (strikes ROOT). Textual
  linters do not catch it; humans reviewing new e2e/smoke code must check every
  write axis: tree root, strikes ROOT, localStorage, user-data-dir.
- Standing rule for worker briefs: "strike tests write only into a disposable
  copy of the whole skill dir (own ROOT), never merely an alt port."
