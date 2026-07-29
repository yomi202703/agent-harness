# grill: デザイン道理を ivy から外へ出す

## この仕事が生む、目に見える変化
- 今 ivy の中にしか無い「見た目の作法（accent 1色・背景リテラル禁止・箱スープ禁止…）」を、ivy view 以外（claude.ai の Artifact・他 repo の HTML ページ）を作る時にも効かせられるようにする。
- ついでに、ivy が app 化した時に置き去りになった不整合（skill 側 design.md が app にしか無い `templates/…` `scripts/rebake.py` を指している）を直す。

## なぜ今これが出たか（事実）
- 発端は2つの別々の不満: (1) 公式 skill artifact-design が owner のデザイン資産を見てくれない (2) ivy が独立 repo 化して道理と器が別 repo に割れた。
- 道理（design.md）は普遍則なのに「ivy view を焼く」前提で書かれていて、ivy 以外から手が届かない。

---

## 読み合わせ（訂正だけ欲しい・答え不要）
私はこの要望をこう受け取りました。違っていたら直してください。

- 一番の痛みは「ivy 以外の面（特に Artifact）を作る時、自分の見た目の好みが毎回ゼロから／公式 skill の汎用味になる」こと。ivy の path 不整合の修正は"ついで"で、主目的は**適用範囲を ivy の外へ広げること**だと受け取った。
- DESIGN-OPINIONS.md は吸収しない。あちらは広い信条（委譲・網羅・反肥大＋視覚の一部）、こちらは視覚 house style に絞った enact 層、と高さを分ける。

---

## 決着（2026-07-18・owner 裁定）
Q1/Q2 は1軸3択に畳んで裁定: **reference doc として抽出**。skill でなく `harness/global/reference/visual-design.md` に置き、artifact-design が譲る先として global CLAUDE.md から指す。trigger 被り回避（owner の反肥大 gate）。計画 = `_dev/plan/design-skill.md`。以下は決着前の問い（凍結）。

## Q1: 今フル skill を立てるか、まず path だけ直して skill は"2人目の客"が出るまで待つか

owner 自身の DESIGN-OPINIONS.md に「足す機構は『賢くなったら消せるか』の gate を通す」「最小形で先に実測し、足りないと出てから durable な役へ昇格」とある。この仕事はそれに正面からぶつかるので、関門として最初に置く。

痛みは2つに分解でき、必要な打ち手が違う:
- 不整合の修正（ivy design.md の宙ぶらりん path を app 相対へ）── 新 skill 不要。10 分の話。
- 道理の再利用（ivy 外へ適用）── ここが新 skill の唯一の正当化理由。そして「他に本当に使う面があるか」がまだ実測でなく見込み。

選択肢:
- a（推奨・私の見立て）: 今フル分離する。理由 = owner は既に「作るべき」と明言し scope/ivy 2問に答えて commit 済み。かつ ivy 自体が現に"1人目の客"で、artifact-design と噛む場面（Artifact を焼く）は owner が普段触る面。見込みでなく既に2面（ivy＋Artifact）が客。git revertable なので踏み込むコストは低い。
- b: まず path だけ直し、道理の抜き出しは「Artifact をこの味で焼きたい」実場面が来てからにする。最小形の実測を優先。skill roster を汚さない。
- c: 中間。道理は抜き出すが skill でなく軽い reference doc に置く（→ Q2 と一体）。

これはあくまで私の見立てで、最終判断は owner。DESIGN-OPINIONS.md 由来の慎重論を、owner の「作るべき」がもう越えていると私は読んでいる（＝a）。ただ owner の道具の思想を無視して流したくないので関門に出す。

## Q2: フル skill にするか、artifact-design が譲る先の reference doc にするか（Q1=a/c の時だけ）

「どうやったら適用されるか」の核。適用機構が2通りある:
- 選択肢 s（skill）: `skills/design/` を立て、trigger（chart/page/view/dashboard を作る前）で自動的に surface する。どの repo でも効く。ただし artifact-design・dataviz が既に同じ trigger で出るので、3枚目として被る。
- 選択肢 r（reference doc）: `harness/global/reference/` に置き、global CLAUDE.md の「conditional detail」一覧に1行足す＋各面（artifact-design を使う時・ivy）から指す。injection が軽く、既存の reference 運用と揃う。owner の DESIGN-OPINIONS.md も既にこの reference 型。ただし自動 surface でなく「topic が場に出た時に読む」ので、私が読み落とすと効かない。

帰結の差: s は自動で確実に出るが roster と trigger が混む。r は軽く既存流儀と揃うが、発火が私の判断依存。

私の見立て（推奨）: **r 寄り**。理由 = 被る trigger を3枚に増やすのは owner 自身の反肥大 gate に逆行する。owner の house style は「artifact-design が譲る先」として置くのが素直で、artifact-design の設計（既存システムに譲る）とちょうど噛む。owner は当初「skill」と言ったが、これは私が地固めで見つけた trigger 被りの事実に基づく再提案。あくまで見立て。

---

## 決まったこと（自分で調べ／小さく戻せるので決めた）
- scope = 散文の道理だけ（トークン/CSS は各面が保有）── owner 裁定 2026-07-18。
- ivy = 軽くする（普遍則を外へ、ivy には rebake マーカー・4層機構・view genre・view-style.css 連携など固有 enactment だけ残す）── owner 裁定 2026-07-18。
- 機械可読な禁則 registry（view-rules.json）と rebake lint は ivy 固有のまま残す（rebake 工程に縛られる）。外へ出るのは散文の禁則台帳だけ。scope=散文 の帰結。
- 言語 = 英語で書く。global CLAUDE.md「model-facing の新規ドキュメントは英語（forward-only）」に従う。周囲 skill が日本語なのは既存物で、バルク翻訳はしない。ivy 側の既存 md は日本語のまま trim（retro-translate しない）。※小さく戻せるので決めたが、owner が違和感あれば覆せる。
- 不整合の修正（ivy design.md / view-style.md の bare path → app 相対）は Q1/Q2 の結論に関係なく必ずやる（独立した確定タスク）。
