# B11 — 日本語/CJK 確定が二重入力

- 症状: 日本語を確定すると同じ文字列が二度シェルに入る(特に長め・変換なしの確定でたまに)。確定後に入力が効かなくなることも。
- 原因(要約): xterm.js CompositionHelper が commit 時に `_inputEvent` と `_finalizeComposition`(setTimeout(0))の二経路で同じ文字列を送る。2発目が遅延すると固定時間窓の dedup をすり抜ける。詳細は decisions。
- ガード(別プラグイン tabby-ime-fix/src/decorator.ts):
  - composition 単位の transaction dedup。compositionstart で sentTexts/candidateTexts をリセット(世代スコープが主たる正しさ)。
  - first-send-wins: 最初の送出は常に通し、同一 composition 内の既送＆候補の完全一致だけ捨てる。
  - looksLikeTextCommit が C0制御/DEL/ESC前置(矢印・Backspace・改行)を候補から除外→確定直後のキーリピートを食わない。
  - compositionend 後 watchdog で wedged フラグを世代ガード付きで解除。
  - 窓値(armMs/dedupMs/watchdogMs)と debug は `window.__imeFix` で live 可変。
- 所在: tabby-ime-fix/src/decorator.ts(triggerDataEvent ラップ / looksLikeTextCommit / watchdog / knobs)。
- 再発チェック: dedup を固定時間窓だけに戻すと長文で再発。compositionend.data を唯一の真実にすると本物を消す事故(Chromium で不確実)。世代リセットを外さないこと。
- decisions: 2026-06-28「tabby-ime-fix: 二重入力の取りこぼし対策を transaction-scoped dedup へ作り直し」「同 live グローバル化」。
