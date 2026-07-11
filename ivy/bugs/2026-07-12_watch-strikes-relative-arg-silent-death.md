# watch_strikes.sh に相対リポ名を渡すと cwd 次第で起動時 silent death(刺しが畳まれない)

日付: 2026-07-12
症状: lab_akatsuki_pipeline で決定ビューにオーナーが刺したのに main が起きず「poll 帰ってない」。
strikes watcher の background task は出力ゼロのまま生きているように見えたが、実は起動直後に死んでいた。

根因: watcher を `sh watch_strikes.sh lab_akatsuki_pipeline`(相対リポ名)で起動したが、
その時の cwd が既に repo ルート(~/Projects/<repo>)だった。
script は WS=$1 → `WS=$(CDPATH= cd -- "$WS" && pwd)` で正規化する(line 32 付近)。
`cd -- lab_akatsuki_pipeline` は「repo の中の lab_akatsuki_pipeline サブディレクトリ」を探して失敗
(No such file or directory)。`set -eu` によりそこで即 exit。よって1件も見張らずに死ぬ。
出力が空なので「立っている」ように見え、次の刺しでも起きない。

誘発要因: global CLAUDE.md / SKILL.md の起動例が `watch_strikes.sh <repo>` と書かれ、<repo> を
「リポ名」と読める。だが引数解決は `[ -d "$WS/.ivy" ]` で <repo> をパスとして扱う ── cwd が repo 内だと
相対リポ名は自分の子を指してしまう。絶対パス、または `.ivy` を直接渡せば解決する。

回避/正しい起動: 絶対パスを渡す。
  sh watch_strikes.sh /abs/path/to/repo          # または
  sh watch_strikes.sh /abs/path/to/repo/.ivy
(実測: 相対名は `cd: lab_akatsuki_pipeline: No such file or directory` で死ぬ・絶対 .ivy は解決する)

直し(未実施・候補):
- watch_strikes.sh: WS 解決前に「相対で cd 失敗したら、次に $PWD 起点でなく repo ルート探索へ落とす」か、
  少なくとも `cd` 失敗を握って「解決できない workspace: $1」と stderr へ出して非ゼロ終了を可視化する
  (silent death をやめる)。set -eu の即死は wake 不発を沈黙させるのが最悪。
- 起動ドキュメントの例を絶対パスに統一(global CLAUDE.md の「自 repo の strikes watcher を張る」節)。

教訓(harness): watcher の「生きている」を出力ゼロで判定しない。刺しが畳まれない時は、まず
/file?src で strikes を直読みして刺しの有無を確認する(今回もそれで拾って畳めた)。wake 層は
view/write-back と違い唯一の沈黙点なので、起動失敗が見えるようにするのが要る。
