# xterm.js (vendored)

- `@xterm/xterm@6.0.0`(prebuilt UMD 資産)
- `@xterm/addon-fit@0.11.0`(prebuilt UMD 資産)
- `@xterm/addon-webgl@0.19.0`(prebuilt UMD 資産)
- `@xterm/addon-unicode11@0.9.0`(prebuilt UMD 資産)
- `@xterm/addon-serialize@0.14.0`(prebuilt UMD 資産)
- 再生成: `python3 scripts/vendor_xterm.py`
- 配信: ivy-serve の `/vendor/xterm/*`(SKILL_DIR/vendor/xterm から)
- 本体(*.js/*.css)は .gitignore ── version 固定で再取得できる生成状態扱い。
- 改変禁止(逐語 vendoring)。翻訳・改造は vendor の外(IvyTerm / ivy-serve)で。
- 取り込み時点: xterm.js, xterm.css, addon-fit.js, addon-webgl.js, addon-unicode11.js, addon-serialize.js  (814 KB)
