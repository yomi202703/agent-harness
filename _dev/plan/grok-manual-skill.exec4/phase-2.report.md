# Phase 2 report: global md から grok 言及と Do it yourself 節を消す

Lane: `~/harness/lane-grok-ops-1` @ `430ab57576a1c55fba0ae93e0e135a373e8d426a` (`lane/grok-ops-1`).
cwd から出ていない。commit / push / `git add -A` はしていない。
Verdict: lane の `harness/global/CLAUDE.md` と `harness/generated/AGENTS.md` は Acceptance を満たす。`~/.claude/CLAUDE.md` の 0 件判定は満たさない。穴は 1 件(下記 4)。

---

## 1. 触った path

Repo 内 (lane)、本 phase が書いたもの:

- modify: `harness/global/CLAUDE.md`
  - `## Do it yourself` 節を丸ごと削除
  - `## Grok manual` 節を丸ごと削除
  - Documentation governance の句 `the same two-tier pattern this file uses for the grok manual.` を `the same two-tier pattern described in that reference file.` に置換
- modify: `harness/generated/AGENTS.md` (`python3 scripts/render_harness.py --machine mac-main` が書いた。手では編集していない)

`git status --short` (lane、Phase 1 の dirty を含む):

```
 M harness/generated/AGENTS.md
 M harness/global/CLAUDE.md
 M registry.toml
R  harness/global/reference/grok-manual.md -> skills/grok-ops/reference/grok-manual.md
?? skills/grok-ops/SKILL.md
?? skills/grok-ops/reference/faq.md
```

本 phase の差分は CLAUDE.md と generated/AGENTS.md の 2 file。各 22 行中 1 挿入 21 削除。render は Codex agent toml 3 file も WROTE と出したが中身は同一で dirty に残っていない。

手で触っていないもの: `harness/generated/AGENTS.md` の本文、`~/.claude/CLAUDE.md`(symlink を張り直していない)、main の作業 tree、`docs/TODO.md`、decisions、plan 本体。

この report 自身は brief が名指した completion signal。

---

## 2. Acceptance

lane 側は満たした。install 面の 0 件は満たしていない。根拠:

- `grep -ci grok harness/global/CLAUDE.md` は 0。`Path.read_text().lower().count("grok")` も 0 (`P2-CLAUDE-GREP-OK` / `P2-CLAUDE-PY-OK`)。
- `## Do it yourself` と `## Grok manual` は無い (`P2-DIY-GONE` / `P2-GROKSEC-GONE`)。Do it yourself 本文の 6 句(Delegation default / named file, never by glob / never use Fable / Do not report a number you measured once / Delegate for breadth / Paths in this file are absolute)も無い。
- `## Language policy` と `## Documentation governance` は残る。`^## ` 見出しは 2 本。
- `python3 scripts/render_harness.py --machine mac-main --check` は exit 0 (`P2-RENDER-OK`)。
- `grep -ci grok harness/generated/AGENTS.md` は 0。python の count も 0 (`P2-AGENTS-GREP-OK` / `P2-AGENTS-PY-OK`)。generated の `## ` も Language policy と Documentation governance の 2 本だけ。
- `~/.claude/CLAUDE.md` の realpath は Phase 0 どおり `$HOME/harness/agent-harness/harness/global/CLAUDE.md`。その file は main の作業 tree で、`grep -ci grok` は 11。lane の CLAUDE.md とは別 inode(1454 byte / grok 0 対 7916 byte / grok 行 11)。symlink を張り直していない。

---

## 3. Validation の出力

Plan 本文の Validation を lane cwd で走らせた。login bash の python3 を避けるため `PATH="/opt/homebrew/bin:$PATH"` (`/opt/homebrew/bin/python3`、3.14.7)。exit 1。stdout そのまま:

```
P2-DIY-GONE
P2-GROKSEC-GONE
P2-DIY-BODY-GONE
P2-DIY-GLOB-GONE
P2-DIY-FABLE-GONE
P2-DIY-NUM-GONE
P2-DIY-BREADTH-GONE
P2-DIY-ABS-GONE
P2-CLAUDE-GREP-OK
P2-CLAUDE-PY-OK
WROTE ~/harness/lane-grok-ops-1/harness/generated/AGENTS.md
WROTE ~/harness/lane-grok-ops-1/harness/agents/codex/researcher.toml
WROTE ~/harness/lane-grok-ops-1/harness/agents/codex/work-report.toml
WROTE ~/harness/lane-grok-ops-1/harness/agents/codex/xlsx-router.toml
P2-RENDER-OK
P2-AGENTS-GREP-OK
P2-AGENTS-PY-OK
```

`set -e` が `[ "$(grep -ci grok ~/.claude/CLAUDE.md || true)" = "0" ]` で落ちた。`P2-SYMLINK-GREP-OK` / `P2-KEPT-OK` / `P2-HEADS-OK` はこの command の出力に無い。`DIY-PRESENT` 系の fail 行は出ていない。

落ちたあとに lane だけ同じ 4 grep を続けて走らせた結果(本 command の出力ではない): `P2-KEPT-OK` と `P2-HEADS-OK`。realpath は `~/harness/agent-harness/harness/global/CLAUDE.md`。`grep -ci grok ~/.claude/CLAUDE.md` は 11。

---

## 4. 穴

1 件。plan は書き換えず、ここで止める。

Phase 2 の作業 tree は lane(`~/harness/lane-grok-ops-1`)。Validation は `~/.claude/CLAUDE.md` の grok が 0 であることを要求する。その realpath は Phase 0 どおり main の `~/harness/agent-harness/harness/global/CLAUDE.md` で、lane の file とは別 inode。lane の CLAUDE.md を消しても symlink 側は 11 のまま。plan は cwd から出るな、symlink を張り直すな、install 面を独断で動かすな、と言う。16 行は lane だけでは揃わない。

選べる案:

- 案 1: lane の削除を残す。symlink の 0 件は、main の CLAUDE.md が lane と同じ内容になったあと(merge または owner が main を書く phase)に取る。
- 案 2: 今 main の `harness/global/CLAUDE.md` を同じ削除で書く。lane の外に出る。
- 案 3: `~/.claude/CLAUDE.md` を lane の file へ張り直す。plan が禁止している。

目に見える条件:

- 案 1 を選ぶ: `git -C ~/harness/lane-grok-ops-1 rev-parse --show-toplevel` が lane であり、かつ `os.path.realpath(~/.claude/CLAUDE.md)` が `$HOME/harness/agent-harness/harness/global/CLAUDE.md` である(いまこの状態)。`grep -ci grok ~/.claude/CLAUDE.md` が 0 になるのは main の CLAUDE.md が lane と同じになったとき。
- 案 2 を選ぶ: owner が「この phase で main の CLAUDE.md を書け」と名指したとき。
- 案 3 を選ぶ: 条件は無い。plan の「symlink を張り直さず」に反する。

選ぶのは案 1。Escalation 欄は無し。うまくいかない時は「Phase 2 の CLAUDE.md 本体は進めてよい。symlink 側の 0 件判定だけ Escalation」。realpath は Phase 0 と一致しているので張り直しもしない。main は触っていない。
