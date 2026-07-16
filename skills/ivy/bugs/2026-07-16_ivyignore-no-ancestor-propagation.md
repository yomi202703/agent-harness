# .ivyignore が「子供だけ表示」になる ── 祖先伝播が無い + 検索が根をスコープと取り違える

## 症状
owner 報告: 親フォルダを `.ivyignore` で隠しても、その中身(子孫)がツリーや検索に見えてしまう面が
ある(「子供だけ表示」)。gitignore なら「親 dir が除外されればその中身は無条件で除外」だが、ivy の
実装はそうなっていなかった。

## 機構
2つの独立した穴が重なっていた。

1. `_ivyignore_hidden(rules, rel, is_dir)`(templates/ivy-serve.py)は `rel` そのものだけを規則群に
   照合しており、**祖先(親・祖父母…)が隠れているかは一切見ていなかった**。例えば `.ivyignore` に
   `/hidden-parent` の1行があっても、`hidden-parent/child.txt` を直接 `_ivyignore_hidden` に渡すと
   `rel="hidden-parent/child.txt"` はどの規則にも一致しない(パターンは `hidden-parent` 単体を指して
   いるため)ので `hidden=False` になり、選択モードで直接その dir を開いた時などに子が普通に見えていた。

2. `/api/search` は `scope`(検索対象の部分木)をそのまま `.ivyignore` の根として使っていた
   (`_search_index(root)` の `root` が walk の起点と ignore 規則の根を兼ねていた)。CLAUDE.md の掟
   どおり `.ivyignore` の実体はツリー根に1枚しか無いため、`scope` がツリー根そのものでない限り
   `scope/.ivyignore` は存在せず `rules=[]` になり、**検索は隠した物を無条件で拾ってしまう**。

## 修正
1. `_ivyignore_hidden` を「1階層分の直接照合」(`_ivyignore_direct`、旧実装そのまま)と「祖先伝播込みの
   公開関数」に分離した。`rel` の各祖先プレフィックス(`a` → `a/b` → `a/b/c` …)を `is_dir=True` で
   `_ivyignore_direct` に順に照合し、どれか1つでも隠れていれば即 `True` を返す(gitignore の
   「隠れた dir の中身は全部隠れる」意味論)。negation(`!`)は「親が隠れていれば子の `!` は効かない」
   で扱う(gitignore の完全な再実装より単純さ優先・コメントに明記)。
2. `_search_index(root)` を `_search_index(walk_root, ig_root)` に分け、`.ivyignore` の規則読み込みと
   隠す判定用の `rel` 計算を `ig_root`(ツリー根)基準に揃えた。表示用の `rel`(検索結果の相対パス)は
   従来どおり `scope`(= walk_root)基準のまま(隠す判定と表示は別腹)。`/api/search` に `root=` を
   新設(`_api_ls` の `path`+`root` と同じ形)し、省略時は `scope` をそのまま根とみなす(旧呼び手互換)。
   client(workbench.html の `runSearch`)も `treeRoot` を `root=` として渡すよう対で直した。

## 検証(要約)
- fixture(`root/.ivyignore` に `/hidden-parent` の1行、`root/hidden-parent/child.txt` を用意):
  - `GET /api/ls?path=root/hidden-parent&root=root` → `child.txt` が `hidden:true`(隠れる対象と判定)。
  - `GET /api/search?q=child&scope=root&root=root` と `scope=root/hidden-parent&root=root` の両方で
    `hidden-parent` 配下がヒットしない。
  - 選択モード(`showhidden=1`)では親・子とも `hidden:true` つきで見える(隠すか選べる状態)。
- `tests/e2e_ivyignore.mjs` を実サーバで green 確認済み(既存 FLOW が壊れていないこと)。

## 再発防止
- `.ivyignore` のような「根が1つに決まっている」規則ファイルを複数の口(ls・search・…)から読む時は、
  各口が「根をどう決めるか」を必ず揃える。scope/path のような「その口固有の対象範囲」と「規則の根」は
  別概念であり、同じ変数を兼用すると根が動く経路(検索の scope 絞り込み等)で静かにズレる。
