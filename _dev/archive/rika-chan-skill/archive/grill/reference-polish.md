# reference-polish ── rika-chan の reference/*.md を1枚ずつ磨く(決着 2026-07-18)

入口: owner の要望(2026-07-18)。特定の不具合は無い。作成から時間が経った(大半 07-11 作成)ので、外により良い idea が転がっているはずという見立て。1枚ずつ独立に磨きたい。

## 関門(そもそも要るか)

- 生まれる目に見える変化: 各パスの手順書が「今の最良の方法」に追いつく。次回走行での取りこぼしや誤処置が減る。
- 実測の課題は無いので、収穫(候補集め)を先に走らせ、収穫がゼロの枚はそのまま残す条件で関門を越えた。空振りしても失うのは調査時間だけで、手順書は無傷。

## 決まったこと(owner 回答 + 事実 + 小さい判断)

- Q1 源泉: 外部のみ。今回は GitHub 上の網羅的調査(owner 指定)。内部畳み込み(MEMORY/bugs → 手順書)はこの取り組みでは見送り ── 通常の rika-chan 走行(doc-sync / skill-shape)の領分に残る。
- Q2 採否の流れ: superdeepresearch に準じる(owner 指定)。永続 vault に idea candidate を貯め、採用(adoption)の瞬間に promotion gate(一次資料 grounding・反証 pass・前提の表明)+ owner 批准が発火する。
- Q3 構造の線: これも superdeepresearch 準拠(owner 指定)。枚をまたぐ構造(固定順・パス境界・main 実行体・返り形式)に触る idea は vault に candidate として置くだけで、この取り組みでは実施しない ── adoption gate と owner 裁定が自然にその線になる。
- Q4 検証: 採択の重さに比例(owner 採択)。script は合成 fixture の before/after、検出手順は targeted 走行、文面だけは ship gate + diff 批准。
- 対象は reference/ の md 12枚 + 付随 script(leak_scan.sh・hooks/・deadcode/setup.sh)。
- vault は1つ(`~/superdeepresearch/repo-maintenance/`)で共有し、ideas/ の各 page に対象枚を tag する ── 12 vault に割ると graph の edge が死に、leak 家族のように主題が重なる枚で調査が重複するため(私の判断・可逆)。「独立に磨く」は採択の単位(1枚 = 1台帳 = 1 commit)で守る。
- 初期順は deadcode + leak 家族先行(GitHub にツール実体が濃く、当たりやすい)。owner はいつでも入替可(私の判断・可逆)。
- 計画: `_dev/plan/reference-polish.md`。判断の記録は `_dev/decisions.md` 2026-07-18 エントリ。
