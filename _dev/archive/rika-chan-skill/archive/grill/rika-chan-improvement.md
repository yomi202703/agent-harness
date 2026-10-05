# rika-chan 改善(grill・決着)

owner の見立て: 総合走行がこんなに引っかかるなら rika-chan を改善したい。

## 主題(決着)

「blind-sweep を確実に完走する必須パスにする」硬化。縮小ではない。owner の2択で私の初期方向(commit を避ける・blind-sweep を軽く/gate する)は両方否定された:
- commit モデルは変えない(owner「全体commitで問題ない」)。C0 の commit 所有前提はこのまま。
- blind-sweep は軽く/opt-in/gate しない。必須で走らせる。

## 「必須」の定義(決着)

verdict まで完走しないと走行が「完了」しない(Q4 = ii)。partial evidence で閉じたら走行を blocked にし、blocker を must-fix として上げる。これで reject_clean のような「partial で逃げて2走行再発」が構造的に止まる(1走行目で修正を強制)。代償: 完走できない間は走行が止まりうる。

## 一番あやうい前提の実測(owner「先に検証する」)── 完了・肯定

full pipeline を実 agent-harness で端から端まで通し、verdict まで到達することを確認した(run verify-e2e-111957):
- catalog: reject_clean が唯一の catalog 段 blocker。修正済み(commit 34378fd)。記録できる。
- report ×3 lane / synthesize / vacuous-check / close: 全て構造 blocker なく通る。
- finalize: 安定 target(init から不変)で `"clean": true` の verdict を産出。reject_clean 級の未知 blocker は lane 以降に無い。
- 判明した構造制約: finalize は「target が snapshot から不変」を要求する(変わっていれば DagViolation で recheck を要求)。よって mandatory-to-verdict では、full cycle(catalog→lane→synthesize→close→finalize)を C0 と全 mutation pass の前に完走させ、その間 target を一切編集しないことが必須。
- bootstrap の性質: target を編集しないと直せない blocker(reject_clean 型)を掴んだ走行は、その走行では finalize 到達不能 ── 直して次走行の頭で verdict を取る。既に skill の「順序違反として返し次走行でやり直す」に沿う。

硬化の計画は隠れ blocker が無いぶん小さい。

## grill-plan への入力(硬化のスコープ)

1. 必須ゲート化(Q4 ii): blind-sweep が verdict(finalize)に到達しない走行を「未完了/blocked」として返す。partial evidence + finding で「逃げて続行」する現行の閉じ方を、必須走行では blocked に格上げ。owner が明示 skip した時だけ免除。
2. 順序の厳格化: full cycle 全体(finalize まで)を C0 と全 mutation pass の前に置く。現行 SKILL は「blind-sweep は C0 前」までは言うが、「finalize まで完走してから初めて target を触ってよい」を明文化する。
3. bootstrap 例外の明記: target 編集が要る blocker を掴んだ走行は finalize 不能を正常系として扱い、修正 → 次走行で verdict、と返す。
4. 触ってはいけない線: commit モデル(A)は不変。他 pass の安い自己 skip は不変。reject_clean 修正は済み。primitive 契約(finalize の target 不変要求・reject_clean の authored-only 走査)は硬化の土台であって緩めない。

## 決まったこと(参照)

- A(commit モデル)変更なし / blind-sweep 必須・gate しない / 必須 = verdict 完走まで / full pipeline は実測で完走(隠れ blocker なし)。
- reject_clean バグは対象外(修正済み・commit 34378fd / decisions 2026-07-22-reject-clean-authored-only)。
- heavy-by-default pass は blind-sweep のみ。他 pass は既に安く自己 skip。
