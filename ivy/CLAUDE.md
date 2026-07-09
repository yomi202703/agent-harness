# CLAUDE.md — Ivy(統合ワークベンチ)作業スコープ

ここは Ivy stream の作業ホーム。ivy の殻と第2層は単体完結 skill ── render/serve/刺し層/rebake を自前で持ち、他 skill を実行時に参照しない(旧 throughline/grill-me を吸収済み)。例外は lavish 口のみ(下記・(c) 決着 2026-07-08)。四役ガバナンスは global CLAUDE.md の定義に従い、ここでは enact のみ。

## server を立てる(セッション開始・これで :8090 に立つ)
- 1コマンド: `sh ~/.claude/skills/ivy/.ivy/serve.sh` → http://localhost:8090/。serve.sh が cwd を .ivy に固定してから templates/ivy-serve.py を exec する(手で cd しない ── ROOT がずれると /file 404 で poll が立たない)。
- 既に :8090 が LISTEN していれば立て直し不要(server は session を跨いで生きる)。落ちている時だけ上記。他 skill は不要。
- workbench は各 repo の view server(:8077〜)を lsof で集約して同じ画面に載せる(ivy-serve.py の /api/scan・dir 名非依存)。

## セッション開始時に必ず(watcher 再起動)
- strikes watcher は session と共に死ぬ。開始時に再起動する。スコープは script にコードとして焼いてある ── 自分で HOME 横断の列挙を書かない(それが cross-repo 横取りの原因だった。bugs/2026-07-07_cross-repo-watcher-wake.md)。
- 起動: `sh ~/.claude/skills/ivy/scripts/watch_strikes.sh` を harness 追跡の background task(Bash の run_in_background)で。引数なしで ivy 自身の .ivy「1ディレクトリだけ」を見張る(単一 dir・maxdepth 1・構造的に他 repo を見張れない)。nohup 等で切り離すと exit が通知されず沈黙する(bugs/2026-07-07_watcher-wake-silent.md)。
- 他 repo は横取りしない ── 各 repo の session が自分の workspace を引数に渡して同 script を起こす(view/write-back は既に origin/ROOT で分離済み。wake だけこれで閉じる=repo ごとに完全独立)。
- 開始時点で非空の自 strikes は startup で畳む対象(script は watch しない)。起きたら該当 strikes を読んで畳み、0 バイトに戻し、watcher を再起動する。

## 1窓の殻(収束仮決め 2026-07-08 夜間 yolo ── owner 追認待ち)
- 人が見張る面は :8090 の1 URL に収束させる(判定基準=見る場所の数・owner 2026-07-08)。端末もタブで呑む: tabbar 右端の「+ ⌨ 端末」→ /api/term が ttyd(127.0.0.1:8091〜)+tmux を確保。真実は tmux session(ivy-<name>)── タブを閉じても reload しても中のプロセスは生きる(orca の host-owned 原則の翻訳・_dev/archive/shell-analysis-2026-07-08.md)。Cmd+数字でタブ切替。
- presence チップ(右ペイン頭): watcher✓/✗ と選択中 view の lavish presence(listening/working/waiting)。「刺しても誰も起きない沈黙」を殻の側で可視化(/api/watcherstatus・/api/lavishpresence)。
- genre 作法は `python3 scripts/playbook.py` の索引 → 該当 id だけ本文を開く(全 reference の常時読み込みをしない)。

## lavish 口((c) 決着 2026-07-08・pilot 実測済み)
- 1枚の view の刺し loop は lavish-axi(外部 MIT CLI)に委ねられる ── workbench 右ペイン「lavish」ボタン → GET /api/lavish?name= が `npx -y lavish-axi <view> --no-open` で session を立て、右ペインに iframe で載る。殻(workbench・集約・差分・チャット面)と第2層(木・凍結・台帳・畳み)は自前のまま。
- agent 側: `npx -y lavish-axi poll <view の絶対パス>` を harness 追跡の background task で張る(watcher と同じ「exit=通知」パターン・nohup 切り離し禁止も同じ)。feedback は CSS selector+選択文字列で届く ── 畳みは文字列主・selector 従で木のノードに対応付け、真実(木/TODO/decisions)を先に更新してから `poll --agent-reply "<返信>"` で張り直す。owner が End session したら再 open しない(--reopen は明示依頼の時だけ)。
- session 開始時: 引数なし `npx -y lavish-axi` で open session を確認し、自分の view に session が生きていれば poll を張る(strikes watcher と並走)。
- 刺し層 gen=3 は lavish 配信下で沈黙する(window.lavish 検知)── 同じ view を :8090(自前層)でも lavish でも開ける。

## commit 規約(owner 決定 2026-07-07)
- 成果物更新のたびに commit ── ドキュメント更新と commit を同一化する。号令を待たない。

## セッション開始の読み順
- STATUS.md(現在地)→ TODO.md(次と blocker)→ _dev/decisions.md(なぜ)→ _dev/architecture.md(器の確定設計)→ SKILL.md(前向き命令)。genre 別の作法は SKILL.md の参照表から reference/ を開く。

## 四役+器の置き場
- TODO = TODO.md / STATUS = STATUS.md / decisions = _dev/decisions.md(追記のみ・過去を書き換えない)/ 設計(保守)= _dev/architecture.md / 凍結 narrative = narrative/ / bugs = bugs/(症状台帳・1件1md・修正しても消さない・teardown の scar 燃料)。
- 器の実体 = templates/(ivy-serve.py〔9口の契約は冒頭コメント〕・workbench.html・strike-layer.js〔刺し層 canonical〕・briefing.html〔grill genre テンプレ〕。logic.html は退役・見本は .ivy/logic-ivy.html)+ scripts/{rebake.py・token_report.py} + reference/(genre doctrine: grill-genre・logic-genre・poll-mechanism・aggregation・migration)。

## grill は1枚(owner 決定 2026-07-07)
- live な grill/decision は .ivy/decision-ivy-dogfooding.html の1枚だけ(=TODO.md と同期する常設の木)。決めごとを別ページに乱立させない。TODO を更新したらこの木も更新する。TODO に無い要望もこの木の「要望・設計中」に集める。決着した単発決定は narrative/ へ凍結して live から外す。
- agent の返答面 = workbench 右サイドバーの agent チャット面(.ivy/agent-chat.md・追記のみ・POST /api/chatappend)。端末回答は最小限にし、返答はチャット面へ畳む。

## 生きている外部ポインタ(移設せず辿る)
- P0(poll/server 堅牢化)の handoff(完了・要約は _dev/decisions.md)→ ../handoffs/2026-07-06_poll-server-hardening/(skills/ 直下)
- 命名の grill(settle 済み)→ narrative/2026-07-06_decision-workbench-name.html
- fold と個数指定の決定(凍結)→ narrative/2026-07-07_decision-physical-fold.html・narrative/2026-07-07_decision-grill-count.html
- founding〜P1 の詳細決定は _dev/decisions.md に要約済み(原文の throughline/_dev/decisions.md は fold で削除・git 履歴に残る)。

## gate-bridge(worker の質問の triage・v3 2026-07-09 朝で確定)
- 宛先は main(owner 決定: 「agent の疑問はまず実装を最も理解している main に投げ、人間に聞くべきは枠(framework/制約)だけ」)。流れ: worker ask → gate(escalated=0)→ scripts/watch_gates.sh が main を起こす → main が triage:
  - 枠・好みの本丸 → `POST /api/ade/gate/escalate {gateId}` で木に出す(+chat で owner に一言)。owner の刺しは v2 の自動 resolve(/save)が逐語で返す ── main は記録だけ畳む。
  - それ以外 → main が `POST /api/ade/gate/resolve {gateId, resolution}` でベスト案を即答(「(main の判断)」プレフィクス+理由)。重要なら decisions に記録。
- セッション開始時: watch_strikes.sh と並んで watch_gates.sh も background task で張る(どちらも exit=通知・nohup 禁止)。
- worker の既定モデルは opus(owner 決定 2026-07-09: fable は token 消費が重い)── runtime.ts が焼く。spawn/run の body.model で上書き可。
- 木の HTML は触らない ── 節は台帳の窓(escalated のみ表示)。canonical は templates/gate-bridge.js(rebake step5 が焼く)。
