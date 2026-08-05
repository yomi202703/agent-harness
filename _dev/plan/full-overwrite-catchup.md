# 完全上書き ── 20 人の 8 族を owner 環境へ (2026-08-05)

## 前提

上位 20 operator の全数蒸留 (`~/harness/distill-all20-2026-08-05.md`) が
出した 8 機構族と実行順 (§11) を、owner 環境に実装として入れる program。
owner の決定事項は以下。設計中の対話で確定した。

- 上書き範囲: 文字通りの完全上書き。衝突したら外部の作法を採る。
- 例外は族 H のみ: aggregation screen と正面衝突するため、per-project 分離を保つ形
  (H') に変形して入れる。firstmate の自前失敗記録 (d-ah-20260730-008, -009) が根拠。
- unknown-then 欄は 20 人の誰も持たず上書き元が存在しないため現状維持。削除しない。
- 受入基準: 各段に「わざと違反を作ると実際に落ちる門」が 1 つ存在し、
  導入時に 1 回落として見せること。checklist (同形 artifact の存在確認) は完了と数えない。
- 族 G は賃借 GPU で完走 ($100 以下)。ただし撤退線: キュレート後の正負合計が
  500 件未満なら訓練を見送り、eval と jsonl を成果として残す。
- 経路: pilot 縦切り。pilot = worktree farm + agent-harness 自身。
  x-* 系 repo は段 8 の展開先に回す。

## 骨格

```structure
│ program: 完全上書き。経路: pilot 縦切り
│ 受入基準: 各段に「わざと違反 → 実際に落ちる」門
│
├─ 0 pilot 面: worktree farm + agent-harness 自身
│
├─ 1 [族C] 計測基盤 ── 半日
│    ├ store-stats.py (凍結必須、per-field max 畳み、層別 + cell n)
│    └ 門: --before 無しで exit 2。n 無し計測報告を gate_metrics.py が exit 1
│
├─ 2 [族B] 判定者の分離 ── 1-2日 (owner の password が要る step を含む)
│    ├ vault は専用 uid _hvault の 0700 (project ごと subdir、横断 index なし)
│    ├ 検収は sudoers NOPASSWD を wrapper 1 本に絞る。出力は score と receipt だけ
│    ├ 決定的 verifier: harness/verify/run.sh (receipt JSON を書く wrapper)
│    └ 門: 通常 uid からの 4 経路 (cat / Read tool / python open / grok worker) が EACCES
│
├─ 3 [族A] 受入契約 + receipt ── 3-5日
│    ├ contracts/<lane>.toml (owned/forbidden/acceptance/on_deviation + sha256)
│    ├ integrate.sh: clean / sha256 / diff⊆owned / receipt 全緑 / commit ID のみ
│    ├ fix 門: fix 系 commit にテスト変更が無ければ落とす
│    └ 門: 素の git merge を exec_guard が deny。integrate.sh のみ許可
│
├─ 4 [族E] 並列の構造 ── 段 3 の門が入ってから
│    ├ 逐次既定 + edge test 必須。1 task の fan-out 上限 4
│    ├ clean fork 既定 (task 文 + 契約 path のみ。親履歴は理由 1 行の opt-in)
│    └ 門: collision_check.py (owned 交差 / dirty 交差 / 生きた sibling → halt、
│         idle sibling の同一 file は WARN)
│
├─ 5 [族F] 再現機構 ── 1週間、対象は farm の lane 生涯
│    ├ harness/farm/sim/: 純関数の状態遷移 + seed 注入 (crash / 書きかけ / 時計ずれ)
│    ├ 不変条件 3-10 個の純述語
│    └ 門: 固定 seed 群 + 乱数 seed 1 つを CI で回し、落ちたら seed 付き issue 自動起票
│
├─ 6 [族G] 重みを動かす ── 賃借 GPU $100 以下
│    ├ 判断型: fan-out するか逐次にするか (段 4 で正解基準が機械可読になっている)
│    ├ 手順 1-3 (GPU 不要): eval 先行 (rubric / 別 family judge / noise 下限) → 正負 jsonl
│    ├ 撤退線: 正負合計 500 件未満なら訓練見送り、eval と jsonl を decisions に残す
│    ├ 手順 4-5: 小型 open model に QLoRA → golden → held-out の 2 段検収
│    └ 門: golden の合格記録なしに held-out を読もうとした runner が exit 1
│
├─ 7 [族H'] 形を変えた H ── 段 4-6 と並行
│    ├ env-parity.md (repo ごと。人が持ち agent が持たない道具の表)
│    ├ per-project に閉じた headless 経路 (lane 開設 / 照会 / 統合)。共通 queue は作らない
│    ├ prompt は宣言型を既定に
│    └ 門: env-parity.md が無い / 空欄ありの repo では lane 開設を拒否
│
├─ 8 全域展開 ── pilot の形を残り全部へ
│    ├ 展開先: 残りの repo + 36 skill。展開順は直近の活動量順
│    └ 門: 展開先ごとに同じ違反 demo を 1 回落とす。落ちない展開先は導入済みと数えない
│
└─ 横串
     ├ 各段の完了 = 違反 demo が落ちた記録 + decisions unit 1 件 (1 unit 1 commit)
     ├ 検収は VERIFIER_SEAT を持つ seat のみ。調律した seat は demo を打てない
     └ 概算工期: pilot (段 1-7) 3 週間弱。段 8 は展開先の数に比例
```

## 0. pilot 面の選定

pilot は農場 + agent-harness 自身。理由は 3 つ。

- 門の実装先と適用先が同じ repo になる (門を自分で踏む)。
- 統治 (docs/TODO、decisions unit form、STATUS) が最も整っている repo なので、
  横串の「完了 = demo 記録 + decisions unit」が最初から回る。
- hook 実体 (exec_guard / visual_guard / cut_watch) がここにある。
  ただし既存 hook の被覆は Bash / claude surface に限られる (§検収で落ちた前提 R1)。

## 1. 段 1 [族C] 計測基盤

作るものは 2 つ。

- `harness/metrics/store-stats.py`: kludgelog の script
  (note nfc93706106c2 §7) を owner の store に合わせて移植する。
  `--before <ISO8601>` を必須引数にし、無しで起動したら usage を出して exit 2 (これが門)。
  重複排除は uuid 単位に加えて、同一 `message.id` の複数 content-block 行を
  per-field max で畳む。これは kludgelog に無い処理で、42.1B 事故
  (`distill-cache-first-2026-08-05.md` §9 NE-001) の再発防止として owner 側から持ち込む差分。
  層別は model / cwd / effort / sidechain、cell の最小 n は 50。
  出力に凍結時刻と cell ごとの n を必ず含める。
- `harness/metrics/gate_metrics.py`: 数字を含む報告 (decisions unit、STATUS への計測値記載)
  を検査し、凍結時刻と n の無い数値主張を検出したら exit 1。
  適用点は報告を書く手順の中 (skill の手順に組み込む)。hook にはしない:
  数字はどこにでも書かれるため、hook で網を張ると誤検出が主になる。

違反 demo: `--before` 無し起動 → exit 2。n 無しの計測報告を gate に食わせる → exit 1。

## 2. 段 2 [族B] 判定者の分離

- held-out slice の境界は kernel に置く。理由: 実測で claude session も grok worker も
  同一の uid=501(ivymee) で走っており (`id`)、owner が読める file は owner の agent が
  必ず読める。hook は claude surface の Bash だけ、env 変数は 1 語前置き
  (`VERIFIER_SEAT=1 cat ...`) で満たせるので、どちらも同一 uid の内側では境界にならない。
  uid を分けることだけが executor に依存しない唯一の境界。
- 実装形 (form A): 専用 service account `_hvault` を作り、vault を
  `/opt/heldout/<project>/` に置いて `_hvault:_hvault` の 0700。
  home 配下には置かない (home path 判定と衝突し続けるため。leak-check が実際に掴んだ)。
  project ごとの subdir で、横断 index は作らない (aggregation screen)。
  検収は sudoers の NOPASSWD entry 1 行を wrapper script 1 本だけに絞り、
  wrapper の出力は score と receipt JSON だけ。held-out の中身は
  agent が読める path へ一度も出さない。`VERIFIER_SEAT` は残すが表示用の label で、
  境界ではない。account 作成と sudoers 追加は owner の password が要るので
  実装 plan の中で owner 実行の step (`! sudo ...`) として明示する。
- 退避形 (form B): 暗号化 sparsebundle を `hdiutil` で作り、検証時だけ owner が mount。
  設定コストは 0 だが検証ごとに owner の同席が要るので、headless worker が回る面には向かない。
  form A の account 作成を避けたい場合のみこちらを採る。
- これで段 2 の内部衝突も解ける: 違反の試行は通常 uid (=501) が行い、結果の記録は
  wrapper 側が行う。検収者が非特権の試行を起こす形になるので、
  「検収は VERIFIER_SEAT を持つ seat のみ」と demo は両立する。
- 決定的 verifier: `harness/verify/run.sh` を 1 本。テスト実行 + exit code + 実行時刻 +
  argv を JSON receipt に書く wrapper (solomonneas の receipt 形式)。
  receipt schema は段 3 と共通にして二度作らない。
- 採点経路の変更: arena/seats の LLM 合議は screening まで。「済み判定」に使えるのは
  receipt を持つ決定的 verifier の出力だけ、と統治文書ではなく門の側 (receipt schema と
  integrate.sh の検査) に書く。prose の教義を機械の門へ移す族 A の原理をここで先取りする。

違反 demo: 通常セッションから vault を読む 4 経路すべてが EACCES で落ちること。
(a) Bash の `cat`、(b) Claude の Read tool、(c) python の `open()`、
(d) `nohup grok` で起こした worker からの読取。hook を通らない (b)(c)(d) が
落ちることが、この段の主張の本体。

## 3. 段 3 [族A] 受入契約 + receipt

作るものは 3 つ。

- 契約 file: `contracts/<lane>.toml` を worktree ごとに 1 枚。欄は 4 つ:
  `owned_paths` (glob) / `forbidden_paths` / `acceptance` (lint 警告 0、行数上限、
  循環 import 0、テスト必須、の 4 門を repo の stack に合わせて具体化した
  コマンド列) / `on_deviation = "stop_and_report"`。
  doodlestein に倣い sha256 を末尾に置き、lane 開始後の契約書換えを検出可能にする。
- 統合門: `harness/farm/integrate.sh` を統合の唯一の経路にする。検査は順に
  (a) tree が clean、(b) 契約 sha256 が開始時と一致、(c) diff が owned_paths の内側で
  forbidden に触れていない、(d) acceptance 全コマンドの receipt が揃って全 exit 0、
  (e) 統合対象は branch 名ではなく commit object ID。
  1 つでも欠けたら exit 1 で止まり、欠けたものを 1 行ずつ出す
  (tetsuoai の committed_clean 判定と同じ形)。
- fix 門: commit subject が `^fix` (conventional-commit の fix / fix(scope)) に一致する時、
  同一 commit にテスト file の変更が無ければ integrate 段で落とす
  (Tebasaki_lab の「bugfix は再現テスト同梱」)。判定は subject の正規表現のみで、
  本文からの推測はしない。

enforcement: integrate.sh は「使うことになっている script」にしない。
exec_guard に「farm worktree 内での素の `git merge` / `git rebase` を deny、
integrate.sh 経由のみ許可」の規則を足して機械側で守らせる。

違反 demo: forbidden path へ 1 行書いて integrate → (c) で落ちる。
receipt を消して integrate → (d) で落ちる。素の `git merge` → exec_guard が block。

## 3.5 段 D [族D] context 経済 (後から足した段)

この段は最初の骨格に無かった。族 D だけ番号付きの段を持たないまま段 3 まで来て、
そこで owner が token 最小化を最優先に指定した。番号を 3.5 にしてあるのは、
段 4 以降を振り直すと既存の決定 unit が指す段番号がずれるためで、
順序上の格ではない。順序は「計測が先に来て段を要求した」であり、
他の段が「設計が先にあって実装した」のと出自が違う。それは隠さない。

作るものは 1 つ。

- 観測予算門: `harness/hooks/obs_budget.py` を PreToolUse に置き、matcher は
  `Bash|Read`。現在 context が 300,000 token 未満なら無条件通過。以上なら、
  bound を持たない `Bash` と `limit` の無い `Read` を exit 2 で拒否する。
  bound の語彙は `head` / `tail` / `wc` / `grep -c` / `-n <数>` / stdout redirect。
  現在 context は payload の `transcript_path` から読み、`cut_watch.py` の
  tail 機構を再利用する (2 個目の実装を持たない)。

fail 方向: transcript が読めない時は通す。同じ hooks file に居る `exec_guard` と
逆方向で、これは意図的。`exec_guard` はそれ自体が危険な行為を止めるので迷ったら
拒否が正しいが、この門が止めるのは「高いだけ」の行為で、読めない transcript は
回避より harness 変更の可能性がずっと高い。path が動いた瞬間に全 Bash が
壊れる門は、外される門になる。

ceiling の錨: 300,000 は `CLAUDE_AUTOCOMPACT_PCT_OVERRIDE = "30"` から導いてあり、
`CEILING == int(...) * 10_000` を test が主張する。2 つの数が黙って離れないため。

違反 demo: ceiling 超で bound 無しの `cat` → exit 2。同じ命令に `| head -50` を
足す → 通る。`limit` 無しの `Read` → exit 2。ceiling 下で同じ `cat` → 通る。
transcript が読めない → 通る。

決定: `d-ah-20260805-009`。

## 4. 段 4 [族E] 並列の構造

- 逐次既定: fan-out 判断を「並列にできそうか」から「独立性の証拠があるか」に反転する。
  spawn する側の skill (seats / parallel-ideation / farm 起動) の冒頭に edge test を
  必須手順として入れる: 提案した各辺について「B は A の出力を読むか」に答え、
  読まない辺は消す。答えられない辺が残るなら逐次。1 task の fan-out 上限 4
  (farm の総 worktree 数とは別で、同時に開く lane 数の方)。
- clean fork 既定: 子への prompt は task 文 + 契約 file の path のみ。
  親履歴の同梱は理由 1 行を書いた時だけの opt-in。
- 衝突門: `harness/farm/collision_check.py`。lane を開く前に純関数で判定:
  (a) 新 lane の owned_paths が既存 lane と交差 → halt、
  (b) dirty file ∩ owned_paths が非空 → halt、
  (c) 生きた process の cwd が sibling worktree → halt、
  (d) idle な sibling branch の同一 file は WARN で通す
  (Johnnysuede の配分は blocking かつ secret / live-worktree の時だけ halt、
  遊んでいる sibling は WARN。(c)(d) はその形を踏むが、(a)(b) は彼の配分には無い
  owner 側の追加であり、halt を広げた分は自前の判断として引き受ける)。
  lane 開設 script に組み込み、素通しの経路を残さない。

違反 demo: 同一 path を owned に持つ契約 2 枚で lane 2 本 → (a) halt。
dirty を残して lane 開設 → (b) halt。

決定: `d-ah-20260805-012`。実装時に 2 点ずれた。edge test と clean fork は
skill の手順文ではなく機械の門になった (spawn tool を PreToolUse で捕まえられる
ことを binary と headless 実行で確認した上で)。(d) は上の書き方だと (a) の部分集合に
なって発火しないので、(a) を宣言 glob の交差、(d) を sibling が実際に変更した
具体 file、と材料を割った。

## 5. 段 5 [族F] 再現機構

対象は段 3-4 で作った lane 状態機械 (開設 → 作業 → receipt → 統合)。
作った直後の機構に再現器を当てるのが最も安く、DominikTornow の
「設計反復は simulator の中で」をそのまま踏める。

- `harness/farm/sim/`: lane 生涯を純関数の状態遷移として再実装し、非決定性
  (process 死、receipt の書きかけ、契約 file の途中書換え、統合中 crash、時計ずれ) を
  すべて seed から注入する。実 I/O は持たない。
- 不変条件は 3-10 個の純述語から始める: 契約なしの lane は存在しない /
  receipt の揃わない統合は存在しない / journal 追記の前に親へ通知しない /
  crash 後の再起動で lane 状態が復元される、など。
- CI job: 固定 seed 一覧 + 毎回 1 つの乱数 seed。落ちたら seed と再現コマンドを本文に
  入れて issue を自動起票 (Resonate の DST issue の形)。

違反 demo: 不変条件を 1 つわざと破る変更を入れて sim を回す → seed 付き issue。

## 6. 段 6 [族G] 重みを動かす

- 判断型の選定: fan-out するか逐次にするか。段 4 で edge test を形式化した直後なので、
  正解基準が機械可読 (契約と衝突門の判定) になっており、transcript からの
  正負ラベルづけの規準が文書化しやすい。
- 手順 1-3 (GPU 不要): eval を先に書く (100 問級、rubric 固定、judge は被験系と別 family、
  再採点で noise 下限を先に測る。KSimback の形)。次に corpus (121,670 応答) から
  正負 jsonl。ラベル規準は文書化する (3nG1n33R_IT は指標も n も出さず、
  golden batch を訓練にも使っている。ここが真似してはいけない側)。
- 撤退線: キュレート後の正負合計が 500 件未満なら訓練を見送り、
  eval と jsonl を成果として decisions に記録して終了。
- 手順 4-5 (GPU): 小型 open model に QLoRA (Vast / Together、$100 以下)。
  具体 model は撤退線を越えた時点の実装 plan で確定する (件数と文脈長で決まるため)。
  golden で動かない限り held-out を回さない。運用規約ではなく、eval runner が
  golden の合格記録なしに held-out を読もうとしたら拒否する形の門にする。

違反 demo: golden 未合格のまま held-out 実行 → runner が exit 1。

## 7. 段 7 [族H'] 形を変えた H

- 環境等価の棚卸し: repo ごとに `env-parity.md` (人間が持ち agent が持たない
  依存 / lint / test / browser / MCP の表)。
- 制御面: per-project に閉じた headless 経路を 1 本 (lane 開設 / 状態照会 / 統合を
  script 経由で叩ける形)。全プロジェクト共通の queue は作らない。handoff inbox も
  repo ごと。aggregation screen はここで守られる。
- prompt は宣言型を既定にする。手順書き prompt を skill から段階的に外す
  (これは 20 人の誰の実装物でもなく owner 側の選択。族 H の一次資料に宣言型 prompt の記述は無い)。

違反 demo: env-parity.md が無い repo で lane 開設 → 拒否。

## 8. 段 8 全域展開

pilot で落ちることが確認された門一式を、残りの repo と skill に複製する。
展開先の skill 数は 2026-08-05 時点で canonical 28 個 (registry.toml の entry 29、
`~/.claude/skills` の実体 35 は plugin / system 込み)。ただし門の大半は lane 機構なので、
lane を開かない skill には同じ demo が当たらない (§検収で落ちた前提 R5)。
展開先ごとに同じ違反 demo を 1 回落として記録する。展開順は直近の活動量順。
demo が落ちない展開先は導入済みと数えない。checklist 化を防ぐ唯一の方法がこれ。

## 横串

- 各段の完了 = 違反 demo が落ちた記録 + decisions unit 1 件。1 unit 1 commit。
- 上書き規則: 衝突は外部の作法を採る。H のみ per-project 分離に変形。
  unknown-then 欄は上書き元が無いため現状維持 (削除しない。理由は decisions へ)。
- 検収の実行者: VERIFIER_SEAT を持つ seat のみ。調律した seat は demo を打てない。
- 概算工期: pilot (段 1-7) 3 週間弱。段 8 は展開先の数に比例。

## 検収で落ちた前提 (2026-08-05、seats 6 席)

実装 plan に入る前に潰す。R1 と R2 は §2 で解決済み (uid 分離。判断の預かりとして決定、
覆す場合は §2 の form B か別案へ差し替え)。R5 は段 5 の着手時に判断が要る。

- R1 既存 hook では届かない。`~/.claude/settings.json` の PreToolUse は matcher `Bash`
  のみで、`harness/hooks/exec_guard.py:93` は tool_name != "Bash" で 0 を返す。
  よって Read / Grep / Glob 経由の vault 読取は現行の門をそのまま通る。
  さらに exec_guard は claude surface だけで、delegation 既定である grok worker
  (`nohup grok ...`) はどの hook も通らない。段 2 の「規則 1 個追加で済む」は成り立たない。
  埋める先は PreToolUse matcher の追加 + Read payload の path 判定、および
  grok を含む全 executor に効く層 (vault の POSIX 権限 / 別 uid / 暗号化) のどちらか。
  → 解決: uid 分離 (§2 form A)。hook は第 2 層として残すが境界ではない。
  → 実装済 (2026-08-05)。vault は uid 450 (`_hvault`) 所有の `/opt/heldout` 0700、
  検査は `harness/verify/vault_check.py` (6dce4e5)。4 経路 (bash cat / Read tool /
  python open / grok worker) すべて EACCES で落ちるのを `_dev/demo/stage2-violation.log`
  に記録。うち 3 経路は hook が構造的に見られない経路で、止めたのは kernel だけ。
- R2 VERIFIER_SEAT の授受経路が無い。seats の launcher (`skills/seats/scripts/opus.py`,
  `grok.py`) は env を注入せず、`VERIFIER_SEAT` を設定・検査する箇所は harness 内に存在しない。
  加えて env 前置き 1 個 (`VERIFIER_SEAT=1 cat ...`) で literal check は満たせるので、
  env 変数単独では機械規則にならない。段 2 の検収は「検収 seat が非特権の子を起こして落とす」
  形を明文化しないと打てない。
  → 解決: 境界を uid にしたので `VERIFIER_SEAT` は label に降格し、
  試行は通常 uid、記録は wrapper という分担で衝突が消えた (§2 末尾)。
  → 実装済 (2026-08-05)。`harness/verify/heldout_run.py` の 3 相 (ingest / emit-questions
  / score、6dce4e5 と 49073b3)。emit は問題文だけを返し、score は集計だけを返す。
  投入は drop dir 0730 経由で、名前は呼び出し側が握るため path 区切り・親参照・symlink を
  拒否する (drop dir が任意 file の読取原始になるのを防ぐ)。
- R3 receipt が木に縛られていない。段 2 の receipt 欄は argv / exit / 時刻だけで commit も
  tree hash も持たないため、緑の commit で採った receipt を壊れた commit の統合に再利用できる。
  receipt に tree hash (または統合対象 commit ID) を含め、integrate 側で一致を見る。
  → 実装済 (2026-08-05)。`harness/verify/run.sh` (b266c58) が argv / exit / 開始終了時刻 /
  cwd に加えて `git rev-parse 'HEAD^{tree}'` を receipt に書く。integrate 側の照合は未実装で、
  段 4 (worktree farm) の統合口に置く。
- R4 契約 sha256 の錨が無い。「末尾に sha256」だけでは lane 側が owned_paths を広げて
  hash を打ち直せば (b) は自分自身と比較して通り、(c) は広げた契約で評価される。
  開始時 hash を契約 file の外 (lane registry / 開設時の commit) に置く。
- R5 段 5 の CI が無い。agent-harness に `.github` は存在せず、docs/STATUS.md も
  「no CI」と書いている。固定 seed + 乱数 seed の定期実行と issue 自動起票は、
  段 5 の前に CI 面そのものを建てる作業を含む。3 週間の見積りに入っていない。
- R6 sim と本番の結合が無い。不変条件は `harness/farm/sim/` の純関数側にしか無いので、
  integrate.sh 側の検査を消しても全 seed が緑のまま通る。sim の遷移関数と
  integrate.sh を同一の述語から呼ぶか、sim 由来の述語を integrate に埋める。
- R7 手順内 gate は落ちない。gate_metrics.py (段 1) と edge test / fan-out 上限 4 /
  clean fork (段 4) は skill の手順文にしか無く、呼ばなければ何も起きない。
  受入基準 (:14) が排除している形そのものなので、各々に落ちる機械側の足を 1 本ずつ与える。
  → 半分実装済 (2026-08-05)。段 1 側は解消: gate_metrics.py は
  `scripts/check_decision_records.py` から staged unit に対して呼ばれるので、
  手順文を読まなくても commit 前に落ちる (fc88c3f)。段 4 側 (edge test / fan-out 上限 4 /
  clean fork) は skill の手順文のまま。段 4 着手時に足を付ける。
- R8 段 6 は撤退線を踏むと門が 1 つも落ちない。撤退時の成果は eval と jsonl だけで、
  唯一の門 (golden 未合格で held-out 拒否) は GPU 側にある。撤退経路にも落ちる門
  (例: eval runner が rubric / judge family / noise 下限の記録なしに採点を拒否) を置く。

未被覆で、実装 plan で先に決めるもの:

- vault を誰がどこから満たすか (読取拒否は設計済み、投入経路と rotation が未定義)。
  投入は書込専用の経路になる: 通常 uid から write は要るが read は要らないので、
  drop dir を 0730 (`_hvault` 所有、staff に x のみ) で置く形を実装 plan で詰める。
- 段 6 の corpus は `~/.claude/projects/**/*.jsonl` であり repo 内には無い。
  field は実測で `uuid` / `cwd` / `effort` / `isSidechain` / `message.id` / `message.model`
  が存在する (611 行の 1 file で id 保持 212 行を確認) ので段 1 は建てられる。
  jsonl 化して賃借 GPU へ出す時に何が外へ出るか (path / token / 個人情報) の遮断は未設計。
- `on_deviation = "stop_and_report"` を lane 作業中に誰が観測して止めるか。
- 段 3 の acceptance 4 門を agent-harness の実 stack で何のコマンドにするか
  (警告 0 の lint / 循環 import 検査 / 行数上限が現状あるのか未確認)。
- 段 7 の headless 制御面の API 形と、既存 seats/dispatch との関係。

## 一次資料

- 全数蒸留: `~/harness/distill-all20-2026-08-05.md` (§10 誰も持っていない軸、
  §11 実行順、§12 本調査自身の負例)
- cache-first 蒸留: `~/harness/distill-cache-first-2026-08-05.md`
- doodlestein 蒸留: `~/harness/distill-doodlestein-2026-08-05.md`
- ranking: `~/harness/top-ai-operators-ranking-2026-08-05.md`
