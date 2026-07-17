# B14 — scroll-fix: chunk 境界で割れた escape が素通り

- 症状(潜在): claude の TUI 再描画時、`\x1b[3J`/`\x1b[2J` が PTY の read 境界で2つの write() に割れて届くと、除去されず viewport ジャンプ/フリッカが断続的・再現困難に復活。
- 原因(要約): middleware の `data.includes(TOKEN)` が「トークンは1 chunk に収まる」前提。frontend.write は read 単位で呼ばれ、4バイトのトークンは容易に跨る。chunk 単位の独立 match ではすり抜ける。
- ガード: `createTerminalOutputFilter()` を frontend ごとに1個持ち、呼び出し跨ぎで carry buffer。末尾がトークンの前置(最大 len-1=3)なら hold し、次 chunk に prepend してから match。emit するのは「トークン先頭になり得ない」部分だけ。
- 所在: tabby-scroll-fix/src/middleware.ts(boundaryHoldLength / createTerminalOutputFilter)、decorator.ts(frontend ごとに filter 生成)。
- 再発チェック: フィルタを chunk 単位の pure `filterTerminalOutput` 直呼びに戻すと再発。carry を frontend 間で共有すると別ストリームが混線(B15 と対)。テスト: byte 単位供給で pure(whole) と一致すること(scratchpad t.js)。
- decisions: 2026-07-01「scar-dict audit で発見した scroll-fix の潜在2件を修正」。
- 関連: B15(同修正の idempotent guard、carry の単一所有が前提), atomicity-io 系(partial-view)。
