# grill: リバースエンジニアリング(移植前提)skill の構築

## 読み合わせ(私はこう受け取った。違えば直して)

- owner の通常運転は「git clone を大量に行い、読んで、自分のハーネス/環境に何を取り込めるか考える」。昨日の opencode 採用がその実例。閉じたアプリのこじ開け(antigravity/chatgpt-web/claude-desktop)は少数派で、主戦場は source が読める repo の解析。
- この skill の主題は最初から「取り込めるか?」に固定される。汎用の「解析して」ではなく、移植を目的とした解析。
- 出口は提案まで(実際の実装は別。graft の「提案止まり・自動編集しない」線を継ぐ)。owner の痛みは3つとも解析フェーズの話で、実装フェーズではない。

違っていたら直してください。以下、答えが要るのはこの受け取りではなく下の問いです。

## 決まったこと(私が事実から決めた。問いにしない)

- 重複は無い。graft は「人気になる前に発見する」レーダーで、Phase 4 だけが深い解析。deep-strict は web 調査。adopted-mechanisms / continuous-self-improvement は「採用・適用する側」。名指し標的の移植解析 skill は実在しない。
- 「漏れが残る」痛みの正体 = 固定の被覆ルーブリックが無いこと。opencode の分類軸(runtime/backend・config/plugin・storage・wire format・packaging・lifecycle …)を surface taxonomy として skill に焼けば埋まる。これが成果物の芯であって、問いではない。
- 「毎回名言する必要がある」痛み = skill が「自分のハーネス/env へ・実装でなく不変条件を採用・提案止まり」を常設の枠として持てば消える。決め打ちでよい。
- 「トークンコスト」痛みへの機構 = 安い分類(README/構造を sonnet 一発で読み surface を仕分け)→ 選別された donor 候補 surface だけを深読み(opus)。graft 2a/2b と opencode「まず分類、次に選別」で二度実証済み。機構自体は決め打ちでよい(強度・配線は下の Q3 に関わる)。
- graft の既存機構を再利用する: fulltext.py(全文取得)・`git clone --depth 1`・DESIGN-OPINIONS.md(taste rubric)・patterns/ の entry 形式。ゼロから作らない。
- モデル明示(判断=opus/機械=sonnet・Fable 禁止)、SKILL.md は英語(language policy)。これは harness の法。
正直このskillが実現したらgraft, deepstrict, zeitgestはいらないと思います。一番最後のskillは正直gihub repoしか参考になっていないので私が追加しました。cn-searchも正直あまり必要がないですね。使っていないので。 opencodeの分類軸というのが何なのかはわからないが、それって確かcodexが書いたものな気がしますね。それが正しい保証はありませんよ。　readmeって人向けの情報ですよね。本質的な情報ってどこにあるか、も考えるべきではないでしょうか。
正直、githubの価値が思ったよりもでかいと思っています。それ特化のルートでもありかなとは感じていますが、リバースエンジニアリングって思想自体はどこでも同じ気がしますね。２つの別skillにするのもありです。
## 一次決着(owner 判断・2026-07-19)── 下の差し戻しで一部再開

- Q1 置き場 = 新しい姉妹 skill(harvest)。graft の script 再利用・graft はレーダーのまま。→ 差し戻し2で「そもそも graft/deep-strict/zeitgeist を食うか」が再開。
- Q2 標的範囲 = 両方を一級で。source あり repo と閉じたアプリを対等な2前段。→ 差し戻し3で「github 特化 vs 汎用 RE / 1 skill か 2 skill か」が再開。
- Q3 台帳 = 軽い台帳を持つ(非 commit・状態系)。→ 維持(差し戻しの影響なし)。

## 差し戻し(owner 加筆 2026-07-19)+ main の訂正と事実

owner が計画前に土台へ加筆。芯に関わるので実装を止め、問いを鍛え直す。

### main が受け入れる訂正(問いにしない・決め打ちを直す)

- 接地の誤り: surface taxonomy を opencode 決定 doc(二次要約・codex 産の可能性)から写した。これは owner が指摘した RE の芯(現物に接地・ドキュメントで結論しない)に反する。直し: 分類軸を固定チェックリストとして写さない。被覆は現物そのものの構造から起こし、starter 軸を残すなら実 source で裏を取る。
- README は人向け面: 安い分類を README から起こすのは宣伝層を読むこと。本質は骨格にある ── entry point・型/schema/protocol 定義・test(何の不変条件を pin しているか)・commit 履歴(直された傷)。README ではない。直し: Phase 2 を「README を読む」から「骨格を読む(構造・test・schema・履歴)」へ。

### main が戻す事実(「いらない」を鋭くする)

- harvest は名指し標的前提 = 発見はしない。graft の芯は発見(反人気で標的を持たずに見つける)。harvest が食うのは graft の Phase 4(深解析)だけで、Phase 1-3(発見)は食えない。
- deep-strict は web の主張を source 単位で裏取り = web 調査。コード RE ではない。harvest は代替しない。
- zeitgeist は 07-18 に撤去 → 同日 owner 要請で復活済み(standalone exploration tool)。「いらない」は3日前の復活判断の再撤回で、harvest 設計とは別の call。
- cn-search「使っていない/不要」は harvest と無関係の掃除。別途 decisions で撤去判断すればよい(この木では扱わない)。

### owner が名指しした再フレーム(下の問いの前提)

「RE の思想はどこでも同じ」── harvest の芯は1つの RE 規律(本質の在り処を突く → 現物に接地 → 不変条件を抽出 → 機構を名指し)で、媒体(github repo / 閉じたアプリ / web 系 / 論文)は前段にすぎない、という見方。これが下の2問の土台。

## Q4: 統合の境界 ── harvest は既存 skill の何を食うか

harvest が重なるのは graft の Phase 4(深解析)だけで、発見(graft 1-3)・web 調査(deep-strict)は別仕事(上の事実)。その上で:

- A: harvest = 深解析の芯。graft を発見専用に縮め、hit を harvest へ渡す。deep-strict/zeitgeist は別仕事として不干渉。
- B: 加算のみ(一次決着のまま)。harvest を足すだけ、既存は触らない。
- C: より大きく。harvest を RE の芯にし、graft Phase 4・veins の解析部・deep-strict のコード寄り部を harvest へ寄せる。

見立て(最終は owner): A。境界が事実に合う(発見と web 調査は残す、深解析だけ harvest に集約)。C は zeitgeist 復活直後で統合過多のリスク。あくまで見立て。

## Q5: 形 ── 1つの汎用 RE skill か、github 特化を割るか

「github の価値が思ったより大きい / 特化ルートもあり / でも RE 思想は同じ / 2 skill もあり」。本質の在り処が媒体で変わる(github は commit 履歴・test・issue・PR が本質の一部)ので、前段の設計と直結。

- A: 1つの汎用 RE skill。媒体は前段(github repo / 閉じたアプリ / web 系が1つの芯を共有し、本質の在り処を突く前段だけ違う)。「RE 思想は同じ」を額面どおり実装。
- B: 2 skill に割る。github 特化(clone/commit/test/issue/PR の深レーン)+ 汎用 RE(それ以外)。
- C: 1 skill だが github に一級の深レーンを持たせる(割らない・特権化)。

見立て: A か C。「思想は同じ」なら芯は1つが素直で、github の価値は前段の厚みで表せる(C)。完全に割る(B)と芯の RE 規律が2箇所に分裂する。あくまで見立て。

## 決着2(owner 判断・2026-07-19)

- Q4 = もっと大きく集約。ただし web 調査(deep-strict)は残す(今回の要件の外)。graft は「使っていない」。→ harvest ファミリーが RE の芯。graft の深解析・veins の解析部を寄せる。deep-strict/zeitgeist は不干渉。
- Q5 = 2 skill に割る。`harvest-gh`(github 特化: clone・commit 履歴・test・issue/PR の深レーン ← owner の主戦場「git clone を大量に」)+ `harvest`(汎用 RE: 閉じたアプリ・web 系・binary)。RE の芯は2箱に分けるのを owner が選択(B)。
- main が決める従属点(問いにしない): harvest-gh の対象は「clone できる VCS repo 全般」(github が支配的だが gitlab/tarball も同経路。commit/test/issue/PR レーンは github 形だが git host 一般へ一般化)。訂正済みの骨格分類(README でなく構造/test/schema/履歴)は両 skill に効かせる。

## Q6: graft と veins の始末(集約に伴う波及)

「graft を使っていない」+「大きく集約」なら、graft の発見部(反人気レーダー・Phase 1-3)と、その血統 veins をどうするか。skill 撤去は波及あり(SessionStart の lag-sense hook が graft radar の鮮度を見る・graft-lib・superdeepresearch が graft の fetch/recent-arrivals slice を参照・veins は "bloodline of graft")。

- A: graft を完全撤去。深解析の doctrine は harvest-gh へ吸収、使っていない発見部は落とす。veins は別媒体(YouTube)なので単独で残す(RE-of-code ではない)。波及3点(hook・superdeepresearch 参照・veins の graft 依存文言)を同じ変更で再配線。
- B: graft を発見専用に縮める(Phase 1-3 + 被薦テストだけ残し、Phase 4 を harvest へ剥がす)。発見の口は残す。veins はそのまま graft の血統として残す。
- C: graft も veins も撤去し、両解析部を harvest へ、両発見部は落とす。最も集約的だが veins(owner が使う気配・別媒体)まで畳むリスク。

見立て(最終は owner): A。owner が使っていないのは graft で、veins は別媒体かつ使う気配。graft の Phase 4 だけ harvest-gh へ移し発見部は落とし、veins は単独 radar として残すのが波及最小で事実に合う。ただし veins も不要なら B/C ではなく「veins も撤去」と一言もらえれば同経路で畳む。あくまで見立て。

## 決着3(owner 判断・2026-07-19)

- Q6 = graft 撤去・veins は残す。graft の Phase 4 深解析 → harvest-gh。使っていない発見部(Phase 1-3・被薦テスト・watchlist)は落とす。veins は別媒体 radar として単独で残す。

### 波及の現物確認(推測でなく grep 済み)

- superdeepresearch: graft 依存なし(既に trawl `harvest` コマンドへ切替済み)。graft 撤去の波及点ではない(前回想定を訂正)。
- lag_sense hook: `graft_status` が graft radar の鮮度を見る → 撤去で外す(harvest は名指し起動で鮮度 nudge が不要なので repurpose でなく drop)。
- veins: 「Core (inherited from graft)」を graft SKILL から継承 → graft 撤去で切れる。veins に inline するか共有 core へ repoint(veins 自体は残す)。video.py は veins-owned で graft 非依存(影響なし)。
- graft scripts: fulltext.py → harvest へ移送。log.py → harvest 台帳へ repurpose。fetch.py/watchlist.json/candidates.json/graft の video.py → 発見部と共に drop。

### naming の注意(owner へ・戻せる)

`harvest` は superdeepresearch/trawl が既に「recent-arrivals paper 取得」の語として使用。新 skill 名 harvest とは語がぶつかる。harvest-gh/harvest のままでも動くが、汎用側を別名(例: dissect/vivisect/spoils)にする手もある。owner 判断・後で変えられる。

## 全問決着 → 計画へ

全ての問いが閉じた。計画を `_dev/plan/harvest-family.md`(harvest-gh + harvest + graft 撤去)に書き直す。この木は archive へ移す。訂正(骨格分類・codex 要約に接地しない・提案止まり・veins 存続)は計画の触ってはいけない線へ。
