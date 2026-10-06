# 2026-07-17: adopted-mechanisms 実装 grill 決着

superdeepresearch vault (agent-design) の gate 通過 idea 2 本を実装する。決定: gate pilot = superdeepresearch(consumer-first・shelf-ware 防止)/ gate は信号 JSON 契約 + 読める規則設定の小 CLI(禁止入力: モデル自己申告 confidence)/ stigmergy 縮小版は規約 doc 1 本 + global 1 行 + 追認 2 種 + gate verdict を新規減衰痕跡に。

won't do: gate の独立 skill 化(消費者ゼロの skill が skill 一覧を汚す。第2消費者到来時に昇格)/ global CLAUDE.md への規約本文(context 恒久消費)/ doctrine のみで適用ゼロ(shelf-ware)。減衰対象外 = decisions 台帳(append-only 恒久)。

経緯: grill 木は _dev/archive/grill/adopted-mechanisms.md、計画は _dev/plan/adopted-mechanisms.md。

## 2026-07-17 implementation complete (same day)

All three phases landed. gate = `skills/superdeepresearch/scripts/gate.py` + `gate_rules.json` (machine signals from gaps.py/lint.py; self-reported confidence forbidden; `--signals` is the second-consumer port), wired into SKILL.md P0/P5, the Return shape, and reference/loop-controller.md. Traces convention = `docs/traces.md` (deposit/sense/decay; decisions ledgers never decay) with a one-line global CLAUDE.md pointer, rendered to the Codex AGENTS.md. Acceptance measured live on the agent-design vault: verdict continue (rule `default`) with signals attached; a threshold edit alone flipped it to switch (rule `refutation-debt`) and back; trace lifecycle deposit → fresh sense (previous_verdict surfaced) → 30h-backdated trace ignored and regenerated. Both idea pages carry a dated Implemented section naming the implementation home.
