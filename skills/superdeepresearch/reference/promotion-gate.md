# promotion-gate

load-bearing への昇格ゲート。doctrine(スコープ・assumption-audit・一次取得・deep-strict 反証)は SKILL.md に揃うが、prose の手順は勢いで飛ぶ。通さないと先へ進めない gate + 機械信号にする。

## いつ通すか
- ある claim/source を load-bearing にする(結論が依存する前提に据える)前。
- 収束宣言・大きな結論・owner への推奨を出す前。

## 3条件(全部満たす)
1. grounding ≥ pdf-full / code-read。abstract 止まりの load-bearing は不可(SKILL「一次取得の規律」)。arxiv=PDF 本文、HF/GitHub=clone-read。ローカル化(arxiv=PDF 保存 / HF・GitHub=clone)自体は ingest 時点の無条件不変条件で、load-bearing 判定を待たない ── ここで見るのは「その手元の原典をどこまで読んだか(grounding)」。
2. 反証パスを通し生き残った(refute-before-trust)。deep-strict adversarial + per-claim 裏取り。楽観も悲観も abstract 由来だと両方盛れる。原文だけが頑健な結論と脆い数字を分ける。生き残った claim だけ load-bearing。
3. framing 前提が assumptions register に surface 済。owner が commit していない仮定に load-bearing を積まない。反転は書き換えでなく `superseded_by`(method)/ register の更新で残す。

## refute フィールド(機械で測るための記録)
反証パスを回したら source の frontmatter に結果を記録する:
- `refute: survived` 反証を通っても覆らなかった。load-bearing 可。
- `refute: weakened` 一部が誇張/条件付きと判明。verdict を下げるか条件を本文に明記。
- `refute: refuted` 覆った。load-bearing から外し、superseded/在圏外へ。
- 未記録 = 反証未実施。inbound≥2 なら gate 未通過。

## 機械 gate(執行体の裁量にしない)
大結論・収束宣言の前に必ず:

    python3 scripts/gaps.py --vault <v>

次の4つが空 or 明示 disposition 済であることを確認する。空でないまま収束を宣言しない:
- `assumption_risk`(弱 grounding × 依存): 一次へ上げる。
- `missing_grounding`(依存されるのに grounding 未設定): grounding を明記する。
- `unrefuted_load_bearing`(依存されるのに `refute` 記録なし): 反証 sweep に回し、生き残りに `refute: survived` を付ける。
- `unlocalized`(原典が未ローカルの source): 一次取得の規律違反。arxiv=PDF 保存 / HF・GitHub=clone して `localization` を埋める。到達不能なら `unavailable:<理由>` を明記(load-bearing 不可)。

## 注意(register は surface 装置・採点機ではない)
assumptions register と disconfirmation 規律は「見落とす belief-incongruent な前提を可視化する」ためのもの。反証を数えて最多の候補を自動消去する採点機にしない ── 反証カウント消去は非一様 prior で Bayes から乖離し base-rate neglect を誘発する既知の失敗(ACH の実証評価)。反証は cited 少数で足り、prior を上書きしない。過去の固定(誰も commit していない前提)は node ですらないことがあり機械では拾えないので、条件3の判断層(P5 critic + スコープ節)を機械信号と併走させる。
