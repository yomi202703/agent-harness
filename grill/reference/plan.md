# plan

詰めきった問い木を、AI が yolo で走れる実装 plan にする。

## 入力
- 決着した `<repo>/_dev/grill/<topic>.md`(開いた問いが無く、終端の判断が下っている)。
- 開いた問いが残っているなら plan には落とさない ── forge に戻す。

## grill ⇄ plan は双方向
- ループ1: grill に開いた問いが残るうちは plan に落とさない(上記)。詰まる/問いが尽きて初めて compile。
- ループ2: plan を書く行為そのものが新しい問いを生む ── grill 時点では見えず、実装を具体化して初めて見える判断。これは失敗でなく想定内。plan を無理に書き進めず forge に戻し、選択肢+完了条件に鍛造してから plan へ返す。何度でも往復してよい。

## settle
- plan に落とし切り、問い木に開いた問いが無くなった(全問決着)ら、その `_dev/grill/<topic>.md` は役目を終える ── plan が土台の上に乗ったので、live な `_dev/grill/` に置き続けると土台が汚れる。
- 決着した問い木は `<repo>/_dev/archive/grill/<topic>.md` へ移す(frozen history 役・global CLAUDE.md「archive = frozen history」)。`_dev/grill/` は live(まだ開いた問いのある木)だけを持つ。
- plan(`_dev/plan/<topic>.md`)は durable な役として残る(archive しない・TODO はここから切り出す)。知見は decisions 台帳へ。
- この移動は保守走行で enact される ── rika-chan doc-sync が決着問い木を plan/TODO へ畳む時に、併せて archive へ移す(契約はこの skill・enact は rika-chan)。手で settle した時はその場で移してよい。

## plan.md の構造 ── built-in /plan と同じ
`<repo>/_dev/plan/<topic>.md` に md で書く。構成は built-in の /plan(Plan mode / ExitPlanMode)が出す実装 plan とそのまま揃える ── 独自スキーマを持たない。目的・禁止線(触ってはいけない/壊してはいけない挙動・依存)・受入基準(何が出たら成功か・観測可能な形で)・順序つき phase(各 phase に「すること」と「検証」)は /plan の実装 plan がそのまま持つ形。

grill が /plan に足すのは1つだけ ── 各 phase の「失敗時の代替」を先に書く点(と下記「可逆なら止まらない」規則)。これが「yolo で走れる plan」にする肝:
- 失敗時の代替 ── うまくいかなかった時に、衝突を避けて実装できる代替を採る。分岐が要る phase では代替を1つでなく取り得る選択肢の列挙にし、各選択肢に「これを選ぶ完了条件(観測可能)」を付ける(一本道の phase は単一代替のままでよい ── 自明な phase まで冗長化しない)。真に代替が無い時だけ gate を立てて人へエスカレーション(escalation=normal・但し常態化させない)。

## 失敗代替の書き方(この skill の肝)
- 各 phase について「この手が通らなかったら何をするか」を先に書く。条件は観測可能に(「rg が無い環境なら grep に落とす」「worktree が衝突するなら別 branch 名で退避」等)。
- 代替は「plan の中で衝突を避けながら実装できる行動」を優先し、人待ちを最後の手段にする。
- 判断点は plan 段階で先に「選択肢 + 各選択肢の選択完了条件」で詰めておく。そうすれば実行中は plan を辿るだけで止まらない。詰めきれず実行中に出た未知の判断だけ、開いた問い(「どうすべき?」)でなく grill 様式(選択肢+完了条件)で人へ出す ── その時点で plan に穴があるので forge へ戻す(plan に落とさず問い木へ)。

## 可逆なら止まらない(git 追跡=可逆の判定)
実行中に止まる無駄(可逆な操作でも確認を挟む)を消す規則。plan 実行者が判断点で最初に当てるフィルタ:
- 可逆性の判定 = git に commit 済みで履歴から revert できるか。可逆なら問わず自決(pass)。未 commit でも当該変更が自分の diff 内で機械的に revert 可能なら可逆扱い。
- grill 様式で人へ出すのは 真に不可逆(git で戻せない: 外向き送信/削除済み履歴/PII 露出)or 枠の穴 だけ。可逆自決をこの不可逆線へ広げない。
- 真に決められない事(枠の穴)だけ gate を立てる。判断は grill 側の問いへ戻す。

## 四役との関係
- plan は _dev/plan/ に溜まる durable な役(plan をここに書き足していく)。
- TODO は plan から切り出した「次にやる実行断片」で、真実は TODO 側のまま(単一ソース)。plan⇔TODO を反転させない。
- 完了した phase の知見は decisions 台帳へ。plan は将来の作業を生む上流参照として残す。

## 実装状況
- 現状 骨子。問い木→plan の自動 compile(構造抽出・phase 割り・失敗代替の下書き)は次段。今は main が手でこの構造に沿って plan.md を書く前提の手続き記述。
