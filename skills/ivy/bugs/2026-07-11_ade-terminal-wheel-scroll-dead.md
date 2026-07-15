# ADE: 端末でホイールスクロールが効かず履歴を遡れない

- 症状: ADE の端末ペインでマウスホイールを回しても何も起きず、流れ去った出力を遡れない。owner 反復指摘(2026-07-11「やっぱり機能していない」)。
- 機構: 端末は ttyd(xterm.js)iframe。中で走る tmux が代替画面(全画面)を握るため、xterm 自身の scrollback は常に空(scrollHeight==clientHeight を CDP で実測)。履歴は tmux 側の history-buffer に貯まるが、tmux の mouse オプションが off だと wheel が copy-mode に入らず、xterm にも tmux にもスクロール手段が無い。
- 修正: session 作成直後に `tmux set-option -t <session> mouse on` を付ける。ADE worker は runtime.ts、plain terminal は ivy-serve の _ensure_term の両経路。session 単位で付け、利用者の ~/.tmux.conf は触らない。TUI(claude)実行中はアプリ側が mouse を要求するので tmux が転送し共存する。
- 検証: CDP で mouse on を付けた session に wheel-up を実 dispatch → `#{pane_in_mode}`=1・`#{scroll_position}`=20 で copy-mode に入り履歴を遡ることを実測。mouse off では pane_in_mode=0(無反応)。
- 教訓: ttyd の端末スクロールは xterm ではなく中の tmux が握る。全画面 TUI をぶら下げる端末では mouse on が履歴閲覧の前提。
