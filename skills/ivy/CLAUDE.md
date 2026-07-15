ここは Ivy stream の作業ホーム。ivy は render/serve/刺し層/rebake を自前で持つ単体完結 skill。外部口は lavish-axi と claude CLI だけで、端末は in-process PTY を使う。四役ガバナンスは global CLAUDE.md の定義に従い、ここでは enact のみ。

## セッション開始時に必ず
- server: 既に :8090 が LISTEN していれば触らない(session を跨いで生きる)。落ちている時だけ `sh ~/.claude/skills/ivy/.ivy/serve.sh`。ivy が立てる常駐は :8090 だけ。
- watcher を harness 追跡の background task で張り直す(session と共に死ぬ・nohup 切り離しは exit が通知されず沈黙する):
  - `sh ~/.claude/skills/ivy/scripts/watch_strikes.sh` ── 引数なしで ivy 自身の .ivy 1ディレクトリだけ。他 repo は横取りしない(各 repo の session が引数付きで自分の分を張る)。
- 開始時点で非空の自 strikes は startup で畳む(watcher は既存内容を watch しない): 読む → 畳む → 0 バイトに戻す → watcher 再起動。
- 読み順: _dev/STATUS.md → _dev/TODO.md → _dev/decisions.md(末尾)→ _dev/architecture.md → SKILL.md。genre 作法は `python3 scripts/playbook.py` の索引から該当だけ開く。

## 器の不変条件(次の session が間違える所)
- canonical 単一ソースは templates/ に集約: 刺し層 = strike-layer.js、Monaco ローダー = monaco-loader.js(window.IvyMonaco)、端末 = ivy-term.js(window.IvyTerm)+ terminal.py(server 側 PTY registry)、読む面の基礎様式+部品 kit = view-style.css(ivy:view-style マーカーへ rebake が焼き込む・詳細 reference/view-style.md)、読む面の禁則 registry(機械可読)= view-rules.json(rebake 步6 の検証層が data-style 宣言 view の page CSS に照合・id/severity/detector/alternative・詳細 reference/design.md)、view の見本 = view-editorial.html(読む資料)/ view-deck.html(会議資料)── いずれも配信時/rebake 時に展開される。view や workbench に手写しコピーしない。新規 view は必ず見本のコピーから(様式の原則・禁則台帳・4層ハーネス = reference/design.md ── 見た目への owner 刺しを直したら同 commit で禁則に1行足す)。canonical ファイルのコメントにマーカーの逐語文字列を書かない。API 契約の一次記述 = templates/ivy-serve.py 冒頭コメント(口を増減したら必ず更新)。
- ivy-serve.py / templates/*.js を編集したら :8090 を立て直す(常駐が古いコードを握る)。走っているブラウザタブも reload が要る ── 古いページが消えた口を叩き続ける。
- 生成状態(.ivy/*.seen.html / *.layout.json / attachments / __pycache__)は commit しない(.gitignore 済み)。view 本体(.ivy/*.html)は commit する(人の面 ── 意図的例外)。
- テストは tests/。.ivy/gate.sh = 安価な green ゲート(repro_gate / mutate_gate / rebake_lint / residue_lint ── 実サーバ非依存)。residue_lint = テストが残骸を残す字面(finally を持つ try の中の process.exit / HOME 直下の mkdtemp)を落とす ── 使い捨て root は tmpdir() 既定、under_home を通す必要がある時だけ HOME の部分ディレクトリへ(bugs/2026-07-15_test-residue-in-home.md)。実サーバ依存の e2e(e2e_monaco / e2e_term / e2e_bell / e2e_search / e2e_ivyignore / e2e_bottompanel / e2e_tree / e2e_annotate / e2e_watch)は :8090 を上げて手で流す。
- 端末は素の login shell だけを起こす ── claude は owner が自分で打つ(固定名だと同名 PTY を冪等再利用して前の claude へ再接続し、claude+MCP の boot で数秒待たされる)。完了 glow は client が xterm の `onBell` で拾う ── server 側の配線は無い。ベルは誰がどう起動したかに依存しないので、hook 方式(ivy が claude を起動する時しか効かない)へ戻さない。
- 左サイドバーの検索はファイル名検索(⌘P 相当・scope = 今のフォルダ)。中身の検索は端末で rg を打つ ── 全文 grep へ戻さない(scope 既定 HOME で必ず 8s timeout し、例外を握り潰してゼロ件を「一致なし」と表示していた)。
- ツリーと検索から「人の目で隠す」台帳 = `<treeRoot>/.ivyignore`(gitignore の人間版・👁 の選択モードが書く)。UI は自分が書いた "/rel" 行だけを足し引きし、人が手で書いたパターンや注釈には触らない。

## 人の面(注記画面)の規約
- 決めごとの問い木は独立 skill grill の md(`_dev/grill/`)で扱い、実行キューは `_dev/TODO.md` に置く。owner は IDE で md を直接触る。live な html view は logic/review だけにし、決着した単発 review は narrative/ へ凍結する。
- agent の返答面 = agent チャット面(.ivy/agent-chat.md・追記のみ・人の送信は POST /api/chatappend)。端末回答は最小限にし、返答はチャット面へ畳む。
- lavish 口: 1枚の view の刺し loop は lavish-axiに委ねられる。agent 側は `npx -y lavish-axi poll <view 絶対パス>` を background task で張り、feedback を木に畳んでから `--agent-reply` で返す。owner が End session したら再 open しない。

## 実装の配り方
- 分解できる実装は native subagent へ配り、同時writeが衝突する時だけworktree isolationを使う。回収は main が現物 diff を読んで判断し、判断は decisions に記録する。
- owner 枠の判断が要る時は main が md 問い木(grill 作法・`_dev/grill/`)に問いを育て、owner が IDE で md を編集して返す ── main が読んで畳む。

## commit 規約
- 成果物更新のたびに commit ── ドキュメント更新と commit を同一化する。号令を待たない。TODO を更新したら木も更新する。

## 四役の置き場
- TODO = _dev/TODO.md / STATUS = _dev/STATUS.md / decisions = _dev/decisions.md(追記のみ)/ 設計(保守)= _dev/architecture.md / 凍結 = narrative/ と _dev/archive/ / bugs = bugs/(1件1md・修正しても消さない)/ grill(役)= _dev/grill/(作る前に決める問い木)+ _dev/plan/(plan ── grill skill の出力先)。_dev は gitignore(governance/planning の working doc は on-disk 運用)・bugs/ と narrative/ は tracked(凍結した人の面)。

## 生きている外部ポインタ(移設せず辿る)
- 凍結済みの単発決定 → narrative/(workbench-name・physical-fold・grill-count)
