ここは Ivy stream の作業ホーム。ivy は単体完結 skill(render/serve/刺し層/rebake を自前・他 skill を実行時に参照しない。外部口は lavish-axi と tmux(ADE worker 端末のみ ── 人間端末は in-process PTY へ de-tmux 済み 2026-07-15)/claude CLI のみ)。四役ガバナンスは global CLAUDE.md の定義に従い、ここでは enact のみ。

## セッション開始時に必ず
- server: 既に :8090 が LISTEN していれば触らない(session を跨いで生きる)。落ちている時だけ `sh ~/.claude/skills/ivy/.ivy/serve.sh`。ADE daemon(:8123)は /api/ade/* が自動で立てる。
- watcher 2本を harness 追跡の background task で張り直す(session と共に死ぬ・nohup 切り離しは exit が通知されず沈黙する):
  - `sh ~/.claude/skills/ivy/scripts/watch_strikes.sh` ── 引数なしで ivy 自身の .ivy 1ディレクトリだけ。他 repo は横取りしない(各 repo の session が引数付きで自分の分を張る)。
  - `sh ~/.claude/skills/ivy/scripts/watch_idle.sh` ── worker のターン終端(idle='waiting')と stall(working のまま既定30分無イベント)で起きる。worker は完了/質問を専用コマンドで報せない ── ターンが終われば main が transcript+差分を読んで triage する。main が並走している気配(自分の知らない worker が state に居る)があれば、spawn に body.owner を付けて `OWNER=<tag>` で張る。
- 開始時点で非空の自 strikes は startup で畳む(watcher は既存内容を watch しない): 読む → 畳む → 0 バイトに戻す → watcher 再起動。
- 読み順: _dev/STATUS.md → _dev/TODO.md → _dev/decisions.md(末尾)→ _dev/architecture.md → SKILL.md。genre 作法は `python3 scripts/playbook.py` の索引から該当だけ開く。

## 器の不変条件(次の session が間違える所)
- canonical 単一ソースは templates/ に集約: 刺し層 = strike-layer.js、ADE 画面 = ade-icons.js + ade-screen-*.js、読む面の基礎様式+部品 kit = view-style.css(ivy:view-style マーカーへ rebake が焼き込む・詳細 reference/view-style.md)、読む面の禁則 registry(機械可読)= view-rules.json(rebake 步6 の検証層が data-style 宣言 view の page CSS に照合・id/severity/detector/alternative・詳細 reference/design.md)、view の見本 = view-editorial.html(読む資料)/ view-deck.html(会議資料)── いずれも配信時/rebake 時に展開される。view や workbench に手写しコピーしない。新規 view は必ず見本のコピーから(様式の原則・禁則台帳・4層ハーネス = reference/design.md ── 見た目への owner 刺しを直したら同 commit で禁則に1行足す)。canonical ファイルのコメントにマーカーの逐語文字列を書かない。API 契約の一次記述 = templates/ivy-serve.py 冒頭コメント(口を増減したら必ず更新)。
- ade/vendor/ は orca の逐語 vendoring ── 改変禁止。翻訳・修正は vendor の外(runtime.ts / server.ts / stores.ts)。再生成は scripts/vendor_orca.py。
- ade/ を編集したら daemon を kill(常駐が古いコードを握る): `kill $(cat ~/.ivy-ade/daemon.pid)` → 次の /api/ade/* が立て直す。同様に ivy-serve.py を編集したら :8090 を立て直す。
- 生成状態(.ivy/*.seen.html / *.layout.json / attachments / __pycache__)は commit しない(.gitignore 済み)。view 本体(.ivy/*.html)は commit する(人の面 ── 意図的例外)。
- テストは tests/(.ivy/gate.sh = node tests/e2e_fake.ts + guard_fake.ts が安価な green ゲート・e2e_runtime は実 worktree を作るため gate 外)。

## 人の面(注記画面)の規約
- html grill genre は 2026-07-14 撤去。決めごとの問い木は独立 skill grill の md(`_dev/grill/`)+ 真実は `_dev/TODO.md` ── owner は IDE で md を直接触る。旧 live view は narrative/2026-07-14_decision-ivy-dogfooding.html に凍結。live な html view は logic/review のみ。決着した単発 review は narrative/ へ凍結して live から外す。
- agent の返答面 = agent チャット面(.ivy/agent-chat.md・追記のみ・人の送信は POST /api/chatappend)。端末回答は最小限にし、返答はチャット面へ畳む。
- lavish 口: 1枚の view の刺し loop は lavish-axiに委ねられる。agent 側は `npx -y lavish-axi poll <view 絶対パス>` を background task で張り、feedback を木に畳んでから `--agent-reply` で返す。owner が End session したら再 open しない。

## AI の面(ADE)の規約
- worker への配り方(タスク固有の目的だけ書く)・回収(diff 現物読み→adopt→cleanup)・並列の使い分けは SKILL.md「ADE 画面」節が一次記述。
- 回収の起床: worker は完了/質問を専用コマンドで報せない ── 普段の Claude としてターンを終えるだけ。Claude Code の Stop hook が worker を 'waiting' にし、watch_idle.sh がそれで main を起こす。main は worker の transcript(/api/ade/transcript)と worktree 差分(/api/ade/agentdiff)を読んで三択で捌く: adopt / 追加指示(/steer)/ 出力の最後に書かれた詰まり・質問に答える。重要な判断は decisions に記録。真に owner 枠なら main が md 問い木(grill 作法・`_dev/grill/`)に問いを育て、owner が IDE で md を編集して返す ── main が読んで畳んでから worker へ返す(md 編集は watch_strikes 起床を経ない in-session 応答前提・SKILL.md 参照)。
- worker の既定モデルは opus(spawn/run の body.model で上書き可)。
- harness の機械層: 禁止線は PreToolUse guard の機械層(canonical = templates/worker-guard.sh・daemon が hook-settings.json に配線)。watch_idle は stall(working のまま既定30分無イベント)でも起きる。回収前に `sh scripts/triage_gate.sh <worktree>` で repo の green gate(.ivy/gate.sh)を流す。worker 台帳 = ~/.ivy-ade/worker-ledger.jsonl(spawn/adopt/cleanup の1行 JSONL)。/state は亡霊 handle を has-session 突合で落とす。harness 追加の gate =「モデルが賢くなったら消せるか」(protocol 再導入・preamble 肥大はしない)。

## commit 規約
- 成果物更新のたびに commit ── ドキュメント更新と commit を同一化する。号令を待たない。TODO を更新したら木も更新する。

## 四役の置き場
- TODO = _dev/TODO.md / STATUS = _dev/STATUS.md / decisions = _dev/decisions.md(追記のみ)/ 設計(保守)= _dev/architecture.md / 凍結 = narrative/ と _dev/archive/ / bugs = bugs/(1件1md・修正しても消さない)/ grill(役)= _dev/grill/(作る前に決める問い木)+ _dev/plan/(plan ── grill skill の出力先)。_dev は gitignore(governance/planning の working doc は on-disk 運用)・bugs/ と narrative/ は tracked(凍結した人の面)。

## 生きている外部ポインタ(移設せず辿る)
- 凍結済みの単発決定 → narrative/(workbench-name・physical-fold・grill-count)
