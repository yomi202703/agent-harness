# claude 常設端末が自動起動しない ── send-keys の tmux target が "=ivy-<name>"(コロン欠落)

## 症状
Phase 0/2 の claude 常設端末で、新規 tmux session を開いても claude が自動起動せず素の zsh のまま。
workbench 上はタブも xterm も正常 mount するので気づきにくい(端末を開くと空シェルが出るだけ)。
既存の ivy-main は生きた claude を握って見えるが、これは Phase 0 導入(2026-07-15)より前(07-13)に
手打ちで起動した claude が tmux に残っていただけで、自動起動経路を一度も通っていなかった。

## 原因
tmux 3.7 では target の解決が command の種類で違う:
- session を取る command(has-session / attach / kill-session)は "=ivy-<name>"(exact-match の = 前置)で解決する。
- pane を取る command(send-keys / display-message / capture-pane)は "=ivy-<name>"(コロン無し)を
  「pane 名」として探し `can't find pane: =ivy-<name>` で **rc=1・黙って失敗**する。exact-match の = を効かせて
  pane も取るには session 形の末尾コロン "=ivy-<name>:" が要る(= が exact・: が「その session の既定 window/pane」)。
Phase 0/2 の claude 投入は send-keys / display-message を "=ivy-{name}"(コロン無し)で叩いていたため、
guard(display-message の pane_current_command)は "" を返して素通り、続く send-keys が silent-fail し claude が
入らなかった。この作法は 2026-07-08 に ADE runtime 側で既に確立していた(ivy-serve.py 内 "tmux target は常に
f\"=ivy-{name}:\"" のコメント)── Phase 0/2 実装がその doctrine を落として回帰させた。

## 修正
_ensure_term の claude 投入で target を `term_t = f"=ivy-{name}:"` に統一(display-message + send-keys 両方)。
has-session / attach / kill-session は session target なのでコロン無しの "=ivy-{name}" のままで正しい(変えない)。
この1修正で Phase 0(main 常設)・Phase 2(workspace)・Phase 3(hook つき glow claude)の起動が同時に通る。

## 再発チェック
- tmux の pane を取る command(send-keys / display-message / capture-pane / respawn-pane 等)の target は
  必ず session 形 "=<session>:"(末尾コロン)を使う。"=<session>"(コロン無し)は pane 解決で silent-fail。
- 端末自動起動の類は「タブ/xterm が出た」では検収にならない ── pane_current_command が claude か、
  あるいは hook state file が書かれたかを実測する(このバグは xterm mount 検証を通り抜けた)。
- 検出は実起動 e2e(/api/term?...&claude=1 → capture-pane で投入コマンド確認 → 状態ファイル待ち)。

## 経緯
2026-07-15。Phase 3(完了 glow)の live e2e 検証中に、hook つき claude が起動せず state file が書かれない
ことから発覚。掘ると Phase 0/2 の claude 自動起動もずっと silent-fail していた(未検出の潜在バグ)。
decisions 2026-07-15「Phase 3」参照。
