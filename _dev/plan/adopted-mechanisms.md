# plan: 採用済み 2 機構の実装(metacognitive-gate / 縮小 stigmergy)

grill: `_dev/archive/grill/adopted-mechanisms.md`(2026-07-17 決着)。出自: superdeepresearch vault `agent-design` の adopted ideas 2 本(反証・promotion gate 通過済み)。

## 目的(生まれる変化)

- gate: ループの「続ける/上げる/切り替える/止めて報告」が機械信号から型付きで判定され、判定規則が1箇所で点検・調整できる。最初の消費者 = superdeepresearch の P0/P5。
- stigmergy 縮小版: 家中のファイル痕跡(strikes・TTL・via)が1つの規約(deposit/sense/decay)になり、gate の verdict 自体が最初の新規減衰痕跡として置かれる(2機構が繋がる)。

## 決定事項(grill の結論 + main の配置判断)

- gate pilot = superdeepresearch。実装形 = 小さな共有 CLI(信号 JSON 契約 + 判定規則を読める設定に外出し)。
- 配置: pilot 期は `skills/superdeepresearch/scripts/gate.py` + `gate_rules.json`。信号契約は初日から skill 非依存に設計し、第2消費者(orchestrate)が来た時に独立の家へ昇格(skills/ 直下に消費者ゼロの skill を作らない)。
- 禁止入力(反証で確定): モデルの自己申告 confidence。入力は機械信号のみ(gaps.py 全 field・lint 結果・TTL・反証記録)。
- stigmergy: 規約 doc 1 本(deposit の形式: 書き手/日付/TTL/消費者/畳み方)+ global CLAUDE.md に 1 行ポインタ + 追認 2 種(ivy strikes・vault TTL)+ 新規 1 種(gate verdict trace)。
- 減衰の対象外を明記: decisions 台帳(append-only 恒久)。減衰するのは状態・信号系の痕跡のみ。

## 触ってはいけない線

- promotion gate・SKILL.md の doctrine 本体を弱めない(gate CLI は判定の「置き場」であって規律の変更ではない)。
- trawl の契約・bench 凍結データ・vault の既存 frontmatter 契約(追加のみ)。
- global CLAUDE.md への追記は 1 行まで。
- gaps.py の既存出力を変えない(gate は gaps.py の消費者)。

## 受け入れ基準(目に見える形)

1. `python3 scripts/gate.py --vault ~/superdeepresearch/agent-design` が実信号から `{verdict: continue|escalate|switch|stop-and-report, reasons[], signals_used}` を返す。規則は `gate_rules.json` にあり、コードを読まずに閾値が読める。
2. SKILL.md の P0/P5 が gate 参照を含み、cycle 報告に verdict が載る形になっている。
3. verdict が減衰痕跡(TTL つき)として vault に deposit され、期限内の再走行はそれを sense し、期限切れは無視して再生成する ── 規約 doc の形式に準拠。
4. 痕跡規約 doc が存在し、ivy strikes と vault TTL が「既準拠」として追認され、global CLAUDE.md に 1 行ポインタがある。
5. 実 vault で P0 相当の consult を1回実走: 現状(負債清算済み)なら continue/generative 系の verdict が根拠つきで出る。

## 段階

### Phase 1: gate CLI(pilot 配線まで)

すること:
- 信号 JSON 契約を README/docstring で定義(gaps.py 出力の該当 field + lint 結果 + 任意拡張点)。gate.py は `--vault` を受け、内部で gaps.py/lint.py を呼ぶか `--signals <json>` で外部信号も受ける(第2消費者への口)。
- `gate_rules.json`: 順序付き規則(条件 → verdict + reason)。初期規則は実史から: 反証負債しきい値(cycle 3 の実トリガー: unrefuted ≥ 10 or assumption_risk ≥ 5 → switch to refutation-first)/ frontier 空 + 全ノード fresh → stop-and-report(converged as of date)/ 大結論前に assumption_risk 非空 → escalate / それ以外 → continue。
- SKILL.md P0/P5 と loop-controller.md に consult を1-2 行で配線。

確かめ方: 受け入れ基準 1・2・5。規則変更(しきい値を書き換え)だけで verdict が変わることを1例実測(= 点検・調整可能の実証)。

うまくいかない時の代替: 規則が JSON で表現しづらい条件(複合比較)は、条件式の小さな DSL に逃げず「名前付き規則を Python 側に持ち、有効/無効と閾値だけ JSON」に落とす(読める設定、という核だけ守る)。

### Phase 2: 痕跡規約 doc + verdict の deposit

すること:
- 規約 doc を agent-harness の適所(worker が AGENTS.md/docs/ の既存構造を見て 1 箇所選ぶ。skills/ 直下の新 skill にはしない)に書く: deposit 形式(writer / date / ttl / consumer / 畳み方)、sense-and-act、decay(TTL+gc)、対象外(decisions 台帳)。追認 2 種(ivy strikes = 畳んで truncate、vault TTL = 減衰)を「既準拠の実例」として記載。
- gate.py に deposit を実装: `<vault>/gate-verdict.json`(writer/date/ttl/verdict/reasons)。P0 は期限内 verdict を sense して報告に載せ、期限切れは無視・再生成。
- global CLAUDE.md に 1 行ポインタを追記(1 行厳守)。

確かめ方: 受け入れ基準 3・4。deposit → 期限内 sense → 期限切れ再生成、の 3 状態を実測。

うまくいかない時の代替: global CLAUDE.md の 1 行が既存節のどこにも収まらなければ、追記せず規約 doc への参照を ivy/rika-chan の SKILL.md 側に置く(global 肥大より skill 側参照を優先)。

### Phase 3: 実走検収

すること: 実 vault で gate consult を実走(P0 相当)。cycle 4 は回さない(consult の検収のみ)。ideas/metacognitive-gate.md と stigmergic-coordination.md に「実装済み・実装先」の dated 追記(採用の真値が実装まで到達した記録)。

確かめ方: 受け入れ基準 5 + 両 idea ページの追記。

うまくいかない時の代替: verdict が直感に反する場合(例: continue のはずが escalate)は規則のバグか信号の実態かを gaps.py 生出力で切り分け、規則側なら gate_rules.json の修正だけで直す(コード改修に走らない)。
