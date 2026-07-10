# CLAUDE.md - transplant 保守スコープ

Mac の setup を別 PC へ移す単体 skill。四役ガバナンスは global CLAUDE.md に従い、ここは enact のみ。小さく安定した skill なので STATUS.md / TODO.md は持たない(空役を置かない)。

## 不変条件(次の session が壊す所)

- secret を bundle に入れない: capture は `.zshrc` の API key を redact して template 化し、gh token/history/鍵は最初から捕捉しない。最後に `secret_scan.sh` を bundle へ当てて既知パターンで止める。捕捉範囲を広げたら reference/scope.md の台帳と走査パターンを同 commit で追従する。
- bootstrap を再実装しない: 復元の背骨は `~/dotfiles/bootstrap.sh` へ委譲する。restore_mac はそこへ足すだけ。
- `~/.claude` は clone(同梱しない): remote 有り。manifest に URL を書くだけ。
- Windows 写像の一次記述は reference/windows.md。パッケージ ID を直したらここ。
- 検証境界: 移植先 PC が無い環境では restore は dry-run まで。capture と secret_scan は実走(negative test 込み)で検証する。

## 四役の置き場

- decisions = _dev/decisions.md(追記のみ)。scope/windows の判断台帳 = reference/。STATUS/TODO/archive/bugs は現状不要(発生したら global の定義で置く)。

## 生きている外部ポインタ(移設せず辿る)

- 背骨 = `~/dotfiles`(Brewfile・bootstrap.sh・shell・starship.toml)。
- 自作 Tabby プラグイン = `~/Projects/tabby-claude-status`(remote 無し・生ファイルで運ぶ)。
- agent brain = `~/.claude`(remote `https://github.com/yomi202703/claude-skills.git`)。
