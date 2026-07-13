# TODO — grill

do: 作る前の「何を決めるか」を複数 opus + main で鍛造し、詰めきった問いから plan(phase+失敗代替)まで落とす独立 skill。
output path: 方法論 = SKILL.md + reference/(forge.md / plan.md)。問い木 = <repo>/grill/<topic>.md。plan = <repo>/plan/<topic>.md。決定は _dev/decisions.md。

## Active(優先順)
- P1 実装 ── 骨子は済み。残: forge の N体 opus 配線(Agent fan-out・レンズ割り当て・統合の自動化)と plan compiler(詰めきった問い木 → plan.md の構造抽出・phase 割り・失敗代替の下書き)。今は main が手回し(dogfood 第1本 = grill/governance-5th-role.md は手回しで焼けた)。
- P1 ivy 自身で dogfooding を続ける ── 第1本(governance-5th-role.md)の問い木は焼き済み。owner が根 gate(G1-G5)から答える → main が畳み → plan に落とす、の1周を通し切る。
- P2 骨子の穴を埋める(dogfood 第1本で判明) ── (a)「5個目」が narrative(5th)/bugs(6th)と番号衝突、(b)役の物理 dir が grill/ か plan/ か未定、(c)plan↔TODO の追従機構が未記述、(d)repo-shape の universal/judgment 分類が未定、(e)受入基準が未定義。いずれも governance-5th-role.md の問いとして未決 ── 答えが出たら SKILL.md/reference へ反映。[dogfood の答えが出たら]
- P2 governance 大改修: grill/ を durable な役へ ── global CLAUDE.md の documentation governance(役の定義)+ rika-chan の repo-shape(repo ツリー整形)に波及。段階導入(骨子→実装→dogfooding→doctrine 改訂)。[実装が動き ivy dogfooding の実測が出たら]

## Deferred
- 他 repo での dogfooding(ivy 以外)。[ivy で1周が固まったら]
