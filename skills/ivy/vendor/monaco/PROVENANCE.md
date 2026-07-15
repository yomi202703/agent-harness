# Monaco Editor (vendored)

- source: npm `monaco-editor@0.52.2` の `min/vs`(prebuilt AMD 資産)
- 再生成: `python3 scripts/vendor_monaco.py 0.52.2`
- 配信: ivy-serve の `/vendor/monaco/*`(SKILL_DIR/vendor/monaco から)
- 本体(vs/)は .gitignore ── version 固定で再取得できる生成状態扱い。
- 改変禁止(逐語 vendoring)。翻訳・改造は vendor の外(`templates/monaco-loader.js` 側)で行う。
- 取り込み時点: 103 files / 13.9 MB
