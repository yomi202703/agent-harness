# B15 — scroll-fix: frontend.write の二重 patch でラッパ積層

- 症状(潜在): attach が frontend 在時 + frontendReady$ の両経路(または reconnect/restore の再発火)で patchFrontend を複数回走らせ、既 patch 済み write を origWrite として掴んで フィルタ層が積む。B14 修正後は各ラッパが独自 carry を持つため、二重化すると同一ストリームを2つの buffer が分割処理して破損。
- 原因(要約): monkeypatch が「一度きり」を保証していない。setup hook が複数回発火しうる箇所で無条件にラップした。
- ガード: 対象に冪等マーカー。`if (frontend.__scrollFixPatched) return; frontend.__scrollFixPatched = true` を patch 前段に。再入は no-op。
- 所在: tabby-scroll-fix/src/decorator.ts(patchFrontend 冒頭の __scrollFixPatched gate)。
- 再発チェック: gate を外すと再発。ready + present の二経路や reconnect で patchFrontend が2回到達しうる前提を消さないこと。B11(tabby-ime-fix の triggerDataEvent ラップ)も同じ monkeypatch 系=そちらを触るとき冪等性を確認。
- decisions: 2026-07-01「scar-dict audit で発見した scroll-fix の潜在2件を修正」。
- 関連: B14(carry の単一所有がこの gate に依存), B11(monkeypatch 家族), B06(restore/reconnect で再発火する家族)。
