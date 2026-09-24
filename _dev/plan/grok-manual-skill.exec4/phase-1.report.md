# Phase 1 report: grok-ops skill package

Lane: `~/harness/lane-grok-ops-1` @ `430ab57576a1c55fba0ae93e0e135a373e8d426a` (`lane/grok-ops-1`).
cwd から出ていない。commit / push / `git add -A` はしていない。
Verdict: Acceptance を満たす。Validation の期待 12 行が揃った。

---

## 1. 触った path

Repo 内 (lane):

- create: `skills/grok-ops/SKILL.md`
- create: `skills/grok-ops/reference/` (directory)
- create: `skills/grok-ops/reference/faq.md`
- modify: `harness/global/reference/grok-manual.md` → `skills/grok-ops/reference/grok-manual.md` (`git mv`、中身 0 byte 変更)
- modify: `registry.toml` (末尾に `[skills.grok-ops]` 1 block)

`git status --short` (lane):

```
 M registry.toml
R  harness/global/reference/grok-manual.md -> skills/grok-ops/reference/grok-manual.md
?? skills/grok-ops/SKILL.md
?? skills/grok-ops/reference/faq.md
```

`git mv` が rename を index に載せている。`SKILL.md` / `faq.md` / `registry.toml` は untracked または unstaged の dirty。`git add -A` はしていない。

作っていないもの: `skills/grok-ops/scripts/`、`skills/grok-ops/tests/`、空の scaffolding。

この report 自身は brief が名指した completion signal。

---

## 2. Acceptance

満たした。根拠:

- `skills/grok-ops/` が runtime に 3 file だけ持つ: `SKILL.md`、`reference/faq.md`、`reference/grok-manual.md`。directory は `reference` のみ。symlink なし (`P1-ONLY-THREE-OK`)。
- `SKILL.md` frontmatter `name: grok-ops`。最初の `##` が見出し `## Hot path`。Hot path に `operator card`。`Read next` は `reference/faq.md` が `reference/grok-manual.md` より先 (`P1-CARD-OK`)。
- 全文は `SKILL.md` に無い。Hot path は operator card の規則だけ。計測台帳は移した `reference/grok-manual.md`。
- 旧 path `harness/global/reference/grok-manual.md` は file でも symlink でも無い (`P1-OLD-GONE`)。
- 移した file の sha256 は 2 経路で `03bcd31f73f574177e83d720a1d26a614e64f54b5984dfc44381a1d73a08a3fc`。byte 数 124742、行数 948 (`P1-SHA-OK`; `shasum -a 256` と `hashlib.sha256(Path.read_bytes())`)。
- `registry.toml` に `[skills.grok-ops]`、続く 3 行の中に `targets = ["claude", "codex"]` (`P1-REG-OK`)。
- `python3 scripts/skillctl.py validate grok-ops` が `VALID 1 skills` (`P1-VALIDATE-OK`)。
- SKILL.md body は `shape_gate.BODY_CAP` 未満 (`P1-SIZE-OK`)。faq.md は 8000 byte 未満 (`P1-FAQ-OK`)。
- detect.sh は SKILL.md と faq.md に対して `bold-emphasis` / `em-dash` / `history-voice` を出さない (`P1-NO-BOLD` / `P1-NO-EMDASH` / `P1-NO-HIST`)。

Phase 2 が CLAUDE.md から Do it yourself 節と Grok manual 節を消す。本 phase の対象外。

---

## 3. Validation の出力

Plan 本文の Validation を lane cwd で走らせた。login bash の python3 を避けるため `PATH="/opt/homebrew/bin:$PATH"` (`/opt/homebrew/bin/python3`、3.14.7)。exit 0。stdout そのまま:

```
P1-FILES-OK
P1-OLD-GONE
P1-SHA-OK
P1-CARD-OK
P1-FAQ-OK
P1-SIZE-OK
P1-NO-BOLD
P1-NO-EMDASH
P1-NO-HIST
P1-VALIDATE-OK
P1-REG-OK
P1-ONLY-THREE-OK
```

12 行。`P1-DETECT-NO-LINE` / `P1-BOLD-HIT` / `P1-EMDASH-HIT` / `P1-HIST-HIT` は出ていない。

補足 (expected ではない): detect.sh は `negative-no-positive` を SKILL.md / faq.md に出す。Validation はその 3 種だけを fail 条件にしており、gate は通っている。

---

## 4. 穴

なし。Escalation 欄は「なし」。plan を書き換えずに完走した。
