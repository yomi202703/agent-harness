---
name: grill
description: 作る前の「何を決めるか」を、人の要望を受けた main がその why/真意の本物の不確かさから数問に絞って鍛造し、詰めきった問いから実装 plan(phase + 失敗時の衝突回避分岐)まで落とす skill。問い鍛造 = main が生の会話文脈から「最も危うい問い」を精度優先で起こし、gate 先行で1本の md 問い木にする。詰めきったら plan compiler が実装計画+phase+各 phase の失敗代替を md で吐く。plan は _dev/plan/ に溜まる durable な役で、TODO は plan から切り出す次の単一ソースのまま(反転しない)。
---

# grill

作る前に「何を決めるか」を鍛造し、詰めきった問いから yolo で走れる plan まで落とす。発火するのは、人の要望を受けた main が「なぜこれをやりたいのか・何を本当に求めているのか」に本物の不確かさを得た時 ── その不確かさを少数の鋭い問いにして外部化する(資料を読めば分かる衛生ネタは grill の問いではない)。設計をストレステストしたい・詰まった時にも開く。いま動く仕組みの説明は ivy の logic genre、判定結果の一覧は review genre。この skill は「問いを立てて詰め、plan にする」ところだけを持つ。

built-in の /plan(Plan mode)とは過程の思想が違う(出力の plan.md 構成は /plan と同じ ── reference/plan.md)。/plan は実行前の1回の承認ゲート(read-only で調べる→plan→人が承認→実行の一方通行・「どう作るか」主眼・単発使い捨て)。grill は gate 先行(そもそも存在すべきか=drop/defer/もっと小さく を根に置く)で、grill ⇄ plan を何度も往復する反復鍛造の上流。plan は durable な役(_dev/plan/)で TODO はそこから切り出す。人の生の goal(セッション冒頭の言及等)は gate への入力であって、鍛造済みの完了条件そのものではない ── grill がそれを観測可能な受入基準+選択肢分岐に鍛造する。

## パイプライン(2段)
1. forge(問い鍛造)── 枠 or 詰まった設計を入力に、main が生の会話文脈から本物の不確かさが残る問いを精度優先で起こし、gate を根に1本の md 問い木にする。cold context の agent には投げない。推し禁止・土台を clean に保つ(下記「作法」)。手順は reference/forge.md。
2. plan compile ── 木に開いた問いが無くなったら、答えを土台に実装 plan を md で吐く。phase まで落とし、各 phase に失敗時の衝突回避代替を書く。手順は reference/plan.md。

## まず gate ── この仕事は存在すべきか
作る物でなく、生む観測可能な変化で測る。gate を木の根に置き、設計枝を伸ばす前に決着させる:
- これは何を生むか ── 観測可能な変化を1文で。
- 今ほんとうに必要か ── drop / defer / もっと小さく の具体的代替を挙げる。
- 最も危うい前提は何か、全部作る前に安く試せるか。
- blocker は症状か原因か。

正直な答えが drop / defer / もっと小さく なら、そこで止めて言う。存在すべきでない計画に枝を生やさない。

## 作法(問い木)
- 精度優先。本物の不確かさが残る数問に絞る。網羅で埋めない ── 資料を読めば分かる問い(docs が古い等の衛生ネタ)は自分で調べて答え済みノードにする。ノードは terse に(問い + 短く2行まで)。
- 木は plan を磨く土台でありアーカイブでない。決着は決定だけ簡潔に残し(plan がそこに乗る)、関係なくなった問い・棄却枝・審議の途中経過は消して理由は decisions へ dated で送る(grill md に「なぜ捨てたか」を溜めない ── 四役則と同型:won't-do は decisions のみ)。土台が汚いと良い plan は作れない。各問いは生まれた元の答えを名指す。
- 推し禁止。ページでも chat でも推奨を出さない(遅い同意へ誘導する)。事実はコードで見つけた事実として述べ、自分の見解は明示的に問われた時だけ。
- 些細で可逆な選択は自分で決め、答え済みノードとして見せる(問いにしない)。
- 先にコードを読む。何が変わるか・呼び出し元・直近の decisions/TODO を自分で調べ、なぜこの仕事が始まったかを事実から再構成する。探せば分かることを人に訊かない。

## 出力の置き場
- 問い木(live): `<repo>/_dev/grill/<topic>.md`(md・clean 土台は上記「作法」)。全問決着し plan に落ちたら `<repo>/_dev/archive/grill/<topic>.md` へ移す(frozen history)── `_dev/grill/` は live な木だけを持つ(reference/plan.md「settle」)。
- plan: `<repo>/_dev/plan/<topic>.md`(md・phase + 失敗代替・durable な役で archive しない)。
- 置き場は _dev 配下(governance/planning の working doc は _dev に集約)。人は ivy で _dev の md を直接開いて刺す/編集する(全 repo 対応で _dev も辿れる)。
- 人が答える面は ivy(汎用刺しで md をそのまま刺せる)。この skill は生成側・ivy は読む/刺す面。

## 実装状況(骨子)
- この skill は現状 骨子(方法論 + 出力契約)。main が手順を踏む前提で dispatch する配線は持たない。残る実装は plan compiler(問い木 → plan.md の構造抽出)。
- 手順の一次記述は reference/ が単一所有(forge.md / plan.md)。ここ SKILL.md は入口の索引に徹する。
