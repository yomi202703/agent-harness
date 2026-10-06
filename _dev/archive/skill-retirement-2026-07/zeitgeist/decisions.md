# zeitgeist decisions（append-only）

過去エントリは書き換えない。なぜその選択をしたか／何が起きたかを日付順に積む。

## 2026-06-26 Antigravity（Gemini）を「広さ補助」火元に採用

採用: CN コミュニティの未編集の現場知・B站/YouTube の動画圏・Google 側という、この環境の WebSearch（US 寄り）と WebFetch で届きにくい死角を埋める補助火元として、Antigravity 経由の Gemini を WebSearch と同列の広さレイヤーに追加。安い・速いので並列で気軽に撃てる点が、裏取りしない発散フェーズと噛み合う。

位置づけの線引き: 鮮度バックボーンには入れない。LLM 返答は信頼できる per-item timestamp を持たず velocity を自前計算できないため、生の velocity 表に混ぜると「他社の単眼ランキング」と同種の混入になる。広さレイヤー限定。

実走で確定した作法: inline capture は当てにしない（ブリッジの DOM-stability ヒューリスティックが書き込み完了前に返る／sentinel を取りこぼす実例を2回観測）。`~/.claude/skills/zeitgeist/.cache/gemini.json` への file-handoff＋ファイル存在リトライ確認＋valid JSON 確認が安定チャネル。受け入れテストで 12秒・無承認・items 一致を確認。

承認の本当の仕組み（誤りの訂正を含む）:
- 誤って一度「trustedFolders.json の TRUST_FOLDER に入っていれば無承認」と結論したが、これは撤回する。trustedFolders はワークスペースを開く信頼（VS Code 型）であって、エージェントのツール実行の自動承認ではない。最初の「成功」は実際にはユーザーが承認ボタンを押していた。
- 正しくは: 承認は `~/.gemini/config/config.json` の `userSettings.globalPermissionGrants.allow` 配列のパス単位 allowlist が決める。形式は `write_file(<abs>)` / `read_file(<abs>)` / `command(<name>)`。グローバル（プロジェクト外会話に適用）。
- 設定経路: Settings → Permissions → File Permissions → File Writes に `~/.claude/skills/zeitgeist/.cache/gemini.json` の allow ルールを追加して実現。承認ダイアログの「Yes, and always allow when not in a project」は本来欲しい範囲より広い（プロジェクト外の書き込み全部）ので採らず、パス1件スコープに限定した。
- 含意: 今後は UI を毎回叩かず、config.json の allow 配列に `write_file(...)` を1行 append すれば宣言的に承認不要パスを足せる。

反映先: SKILL.md「広さ補助 = Antigravity（Gemini）」節に作法・前提を記載済み。

## 2026-07-05 網羅化 — fetch をスクリプトに分業、表示面をブラウザ feed に一本化

きっかけ: オーナーから「SNS のようにもっと大量・網羅的に出して、pickup は自分の目でやりたい」。

整理: これは反 SNS 原則（server.py 冒頭の線）と矛盾しない。SNS の毒は量ではなく「あなた向け最適化」（state・クリック学習・narrowing）の方。量を増やすのは firehose 化であって personalization ではない。守る線はそのまま — クリック・既読・pick を記録しない。既読 dedup すら入れない（velocity の自然沈降が代替）。

ボトルネックの特定: 旧設計は LLM が fetch パイプラインそのもの（WebFetch 小モデル要約→会話 context→手書き表）で、量が context コストに比例し 50件前後で頭打ち。要約段で取りこぼしも実測（はてなが「Additional 20 items」で切れる等）。

採った分業（オーナー承認: スクリプト分業・~300件・注釈は上位+レンズのみ）:
- fetch.py 新設（stdlib only）: 全 API 並列→velocity 決定論計算→feed.json に raw 300+fresh 60 直書き。源間の単位差は源内中央値正規化 vnorm で吸収して混流（🔥=vnorm≥4）。閾値増量: HN points>10×2頁・GH per_page=100・arxiv 100・はてな5カテゴリ・lobste.rs hottest+newest・V2EX hot。`merge` サブコマンドで LLM 注釈/レンズを合流（LLM は300件を書き直さない）。
- LLM の仕事は注釈（top ~30）・レンズ読み・WebSearch 広さのみに縮小。テールは title+velocity のみ — タイトルで目が走れば十分、全件注釈は当て推量注釈を量産するだけ。
- server.py（Jun 24 から居たが SKILL.md から導線が切れ孤児化していた）を正式配線して復権。fresh 節・源 chips フィルタ（client-side のみ、state レス）・件数表示を追加。ターミナル出力は digest に縮小 — 300件のターミナル表は死ぬ、人間の面はブラウザ（グローバル方針とも一致）。

実走: 初回 run で dedup 前 577件→raw 300+fresh 60、6源全部成功、renderer 360カード描画・merge 動作確認済み。既知のトレードオフ: firehose 化でスパム（V2EX 中転站プロモ等）が上位に混ざる — スクリプトは判定しない、注釈パスで ⚠ を付ける運用（SKILL.md 手順3）。

## 2026-07-05 源を6→11に拡張、勢い記号列を撤去

源の追加（オーナー要望「他に fetch すべき対象は」）: 候補を curl で実疎通してから採用。入れた5つ — Zenn（latest×2頁, liked_count+published_at）・Qiita（latest 100, likes_count+created_at）・Lemmy（hot 50, score+published。Reddit の代替。reddit_subs.md の撤去条件は Reddit 本体の話でありLemmy は別口として抵触しない）・Bluesky whats-hot（likeCount+record.createdAt。順位は他社製だが velocity は created から自前再計算＝V2EX hot と同じ扱い）・HuggingFace trending（likes+createdAt）。採用基準を SKILL.md に明文化: score＋per-item timestamp が無認証公開口で取れること。見送り — Mastodon trends（per-item timestamp 無し＝単眼ランキング混入）・PyPI/npm 新着（score 無し＝fresh 軸のみ）・Product Hunt（要 auth）・Wikipedia pageviews（age 軸が無く velocity 式に乗らない）。実走 dedup 前 1013件。

拡張が露呈させた2つの穴と対処（いずれも実走で発見）:
- 極小 score の vnorm 発散: Zenn の 2likes/1.7h が「源内中央値の8.7倍」で16位に浮上。母数の小さい源は中央値が微小になり、数 likes のノイズが過大評価される。対処は二段 — 中央値は正の velocity のみで計算（latest 系は 0 score が過半で中央値 0 → 除算発散するため）＋ score/(score+10) の減衰係数（2likes→0.17倍で沈み、二桁後半以上はほぼ 1 で効かない）。減衰後、top50 から score<10 が消えたのを確認。
- fresh 枠の占有: fresh を created 降順一本ソートにしていたら、生まれたての Zenn/Qiita 0-like 投稿が 60 枠を食い潰し arxiv が feed から全消えした。源ごとにインターリーブして cap を公平配分に変更（arxiv 12件復帰）。

勢い記号（🔥/📈/✨）の撤去（オーナー判断「勢い列いらない」）: 並び順と velocity 根拠の数字が既に序列を語っており記号列は冗長。fetch.py の emission・server.py のカード・digest・SKILL.md の記号定義をすべて削除。HOT_VNORM 閾値も不要になり削除。

## 2026-07-06 地域網羅（EU/UK/IL）＋dev.to＋arxiv 拡張、server 廃止→静的 feed.html

オーナー要望: EU・イギリス・イスラエルも取得、アメリカの Zenn/Qiita 相当を網羅的に、arxiv はもっと拾う、server は今後一切不要＝完全削除。

源の追加（全候補 curl 実疎通で選別）:
- dev.to（top=1, reactions+published_at）= US/グローバル圏の Zenn/Qiita 相当の本命。Hashnode は GraphQL のみで見送り、Medium は score 非公開で不可。
- 地域 Lemmy 3インスタンス: feddit.uk（UK）・feddit.org（DE）・jlai.lu（FR）。地域網羅の第一手は当地 Lemmy — 同一 API で score+timestamp が揃い、fetcher はループ1つで済む。この一般化を SKILL.md に明文化。
- Ynet(IL) デジタル面 RSS — イスラエルは score 付き公開口が見つからず（Geektime・Calcalist・Times of Israel はいずれも Cloudflare 遮断を実測）、唯一到達できた Ynet を score 無し fresh 軸の例外として採用。Menéame（ES）も Cloudflare 遮断で見送り。
- arxiv: 4→10カテゴリ（cs.AI/LG/CL/CR/SE/HC・q-bio.NC・econ.GN・stat.ME・physics.soc-ph）、100→200件。fresh のバケツを source 全文（＝arxiv はカテゴリ別）に変え、FRESH_CAP 60→100 — arxiv に意図的に厚く枠を配る（実走で fresh 100 中 arxiv 約60、カテゴリ横断）。

server 廃止（オーナー判断「serverを立てる必要は今後一切ない。完全削除してOK」）: server.py を削除し、描画部を render.py（静的 renderer）に移植。fetch/merge が feed.json を書くたび feed.html を焼き直し、ブラウザは file:// で開くだけ。スナップショットに常駐プロセスは要らなかった — 鮮度の自己申告（経過時間表示）はクライアント側 JS で generated_at から計算する方式に変更し、サーバ描画時計算の必要も消えた。副作用: ~/.lavish/home.sh のアグリゲータ（live サーバのスキャン）には載らなくなる — 承知の上の判断。

実走: 16源・dedup 前 1385件・取得失敗ゼロ・feed.html 141KB。反 SNS 線は不変（render.py ヘッダに再掲）。

## 2026-07-06 Bluesky 撤去（won't do）

導入翌日にオーナー判断「ちょっと微妙だな。これなくそう」で撤去。1日走らせた実感として、whats-hot は単文ポスト（「YES!!!」等）が likes だけ高く浮き、リンクも一次情報も持たない項目が feed の枠を食っていた — 発見リストの1行として読める情報密度がない。fetcher・SOURCES・SKILL.md の源リストから削除。再導入するなら「リンク付きポストに限る」等の口が要るが、当面 won't do。一般 SNS の脈は Lemmy 系で足りている。

## 2026-07-06 skill-shape 適用

SKILL.md を executor 向け前向き命令に整形（7.7KB→6.0KB）: 日付付き履歴を全削除（本 ledger の領分）、源の列挙を削除（fetch.py SOURCES の鏡写しで Bluesky 撤去時に drift 実績あり — ポインタ＋追加条件だけ残す）、velocity 節を fetch.py 実装済み前提に圧縮、✨残骸除去、description にトリガーと「何ではないか」を追加。ディレクトリ: decisions.md と reference/reddit_subs.md を _dev/ へ git mv（maintenance 資材を runtime 資材から分離、他 skill の _dev/ 慣例に一致）。reference/ は runtime で読む lenses.md のみに。

## 2026-07-06 日付列（投稿日時 JST）を各カードに追加

オーナー要望「日付が欲しいかもな。日付列」。feed のカードは title・源・whats_new・why_now（velocity 根拠、age_h を含む）だけで、実際の投稿日時が読めなかった。why_now の age（4.9h と 30h）は源をまたぐと日付の見分けに使えず、拾い読みで「これいつのだ」が分からない。

対処は render.py だけ（fetch.py は既に created_at を全 item に持っている＝データ追加は不要）。_fmt_date() で created_at（UTC ISO）を JST に変換し `MM/DD HH:MM` を源 chip の隣に薄いグレーで出す。JST 固定はオーナーが日本在住のため（velocity 計算は従来どおり UTC 差で不変、表示だけ JST）。パース不能は空文字で無害。tabular-nums で桁揃え。feed.json のスキーマも digest もターミナル出力も不変 — 表示層のみの変更。

## 2026-07-06 カード→4列テーブルに変更（オーナー要望）

オーナー「表形式のように4列でやってくれた方がわかりやすい」。前段でカードに日付を足したが、レイアウト自体を表へ。列は 日付(JST) / 源 / 見出し・要約 / 勢い の4列。見出しと要約は同一セルに縦積み（別列にすると日本語の可変長で行が横に伸び読みにくいため統合）。勢い列は why_now の全文をやめ、構造化フィールドから compact に再構成（≈N/h ＋ 生score/age・中央値N倍）— 源は隣の列にあるので why_now 冒頭の源ラベル重複を落とせた。

トークンについてのオーナーの疑問（「生成時のトークン消費の話」）への結論を明記しておく: この HTML は render.py（Python・決定論）が feed.json から組むので、カード/表いずれでも LLM のトークン消費はゼロ差。LLM が使うのは digest 読み＋notes.json 書きだけで表示層の形と無関係。ゆえに見た目はコスト制約なしに選べる、と判断してテーブル化。

実装は render.py のみ（fetch.py・feed.json スキーマ不変）: CSS をカード系→table 系に差し替え、_card→_row＋_table、chip フィルタの JS セレクタを .card→.row に、source フィルタは tr 単位の display 切替に。body 幅 760→980px（4列を収めるため）、狭幅は .tw の overflow-x でスクロール。

## 2026-07-06 feed.html に並び替えトグル（既定=新着順）追加

オーナー「完全に日付ソートの方が良い。毎日使うので前の日付のものはかぶる」。velocity ソートの構造的弱点＝昨日の高 velocity が翌日も上位に居座り、日次ユーザーが既視を繰り返し見る。

設計判断: 「選抜」と「並び」を分離する。選抜（どの300件を feed に載せるか）は velocity のまま残す — これが zeitgeist の核（まだ主流化してない＝枠の外を拾う）。ここを日付選抜にすると単なる新着 firehose になり velocity の価値が消える。変えるのは並び順だけ。既定を新着順（created_at 降順）にし、上から見て見覚えのある昨日の日付で止められる＝かぶりを人間の目で切れる（SKILL「pickup は人間の目だけ」に合致）。勢い順はトグルでワンクリック復帰。

反 SNS 線は不変: 並び替えは既存の源チップと同カテゴリの client-side 表示切替のみ・状態保存なし・既読 dedup もクリック記録も持たない。fetch.py の digest（ターミナル返し）は velocity top40 のまま — 端末は勢い、ブラウザ view の既定が日付、と役割を分けた。

実装は render.py のみ: 各 tr に data-ts（created_at を UTC epoch 秒に正規化 — 源ごとに tz offset が違い[Ynet +03:00 等]生 ISO の辞書順ソートは offset を無視して誤るため _epoch() で数値化）と data-i（元の velocity/選抜順）を持たせ、JS が tbody 内で client 側ソート（新着=epoch 降順・時刻不明は末尾／勢い=data-i 昇順で復元）。トグル UI は sortbtn、既定 _sort(true)。h2 見出しを「velocity 降順」→「velocity で選抜・並びはトグルで切替」に修正。

## 2026-07-06 Lemmy 汎用（lemmy.world）撤去、地域3口は残す

オーナー「lemmy めっちゃノイズだな」。スコープ確認 → 「汎用だけ消す」。lemmy.world は汎用・US 寄り最大手だがミーム/画像投稿が多く feed の枠を食っていた（実走でも Stellar Swedish VPN 画像ミーム等が上位に浮いた）。fetch.py の LEMMY_INSTANCES から先頭を外すだけ。feddit.uk(UK)・feddit.org(DE)・jlai.lu(FR) は score+timestamp が揃う地域網羅の実体なので維持（EU/UK カバーの元要望を保つ）。fetcher ループは同一 API のままなので実装変更は1行。

## 2026-07-06 画像直リン投稿を全源で除外

オーナー「画像完全撤去かな」。前項で Lemmy 汎用を消しても地域 Lemmy(UK 等)由来の画像ミーム（pictrs 直リン）が上位に残ったため、源単位でなく「画像直リン URL」を全源横断で落とす方針に。fetch.py に is_image_url() を追加し build() の収集直後にフィルタ（dedup 前）。判定は URL の ? # を落として /pictrs/image/ を含む or 画像拡張子(.jpg/.jpeg/.png/.gif/.webp/.bmp/.svg/.avif)で終わる。link 先が記事の項目は素通り。除外件数は digest に明示（no silent caps — 実走で21件除外）。実走で feed 内の画像直リン残存0を確認。この run は Zenn が transient timeout（本変更と無関係）。

## 2026-07-06 Latent.Space（swyx AI newsletter）追加 — score 無し fresh 軸の例外

オーナー指名「latent.space も取得したい」。実疎通で Substack RSS（/feed）を確認 — item に title/link/pubDate はあるが score 無し。SKILL の採用条件「score＋timestamp」を score 側で満たさないので原則見送りの口だが、Ynet(IL) と同じ「score 無し fresh 軸の例外」として採用（オーナー指名＋単一の高品質ブログでノイズ源でない＝firehose 化の懸念が薄い）。fetch_latentspace() は fetch_ynet と同型（RSS iter("item")・pubDate を parsedate_to_datetime）。SOURCES に登録。

挙動メモ: score 無しなので age に関わらず必ず fresh 行き。ニュースレターは低頻度投稿のため RSS が数日〜数週スパンで、feed 上は「新着・勢い未確定」に3日前等の項も混じる（実走で 69〜77h 前の5件）。back-catalog ノイズが気になれば「直近N日に絞る」を後で足せるが、Ynet と同じく当面フィルタ無し。SKILL の源列挙はしない方針（drift 防止）に従い、SKILL.md には追記せず decisions のみに記録。実走: 15源・dedup 前 1279件・取得失敗ゼロ。

## 2026-07-10 非日本語題名の日本語グロス（title_ja）— 日本語しか見ない癖を面の一等地で殴る

オーナー相談「日本人なので日本語題名ばかり注視する癖がある。むしろ非日本語のものまで全部ちゃんと確認したい」。zeitgeist は velocity で枠の外を拾う道具なのに、最後の人間 pickup で言語バイアスが効き、拾った非日本語の高 velocity 項目が読み飛ばされる＝道具の存在意義を殺す最後のフィルタ。cosmetic な不便でなくミッション直結の課題として、面の一等地（目が最初に当たる太字アンカー）を日本語にする方針。

設計判断: 翻訳は「網羅」なので script 側（決定論）が持つ ── SKILL の核「網羅=スクリプト、判断=LLM」に従い、非日本語の全項目（raw+fresh、実走304件）を fetch.py の build 中に gtx（translate.googleapis.com/translate_a、無認証公開口）で一括翻訳し title_ja に格納。LLM の whats_new は上位~30 への判断注釈に温存（firehose 翻訳を LLM にやらせない＝context コスト線を守る）。LLM は notes.json の annotations.title_ja で上位の MT 誤訳だけ上書きできる（判断の分）。

判定は unicode: kana（ひらがな U+3040-309F ＋カタカナ U+30A0-30FF）を持てば日本語＝翻訳しない。中国語（V2EX）は漢字だけで kana を持たない＝日本人には読めないので翻訳対象に落ちる。source ラベル非依存。翻訳失敗は title_ja 無しで素通り（原題表示・行は欠落しない）＝gtx が落ちても feed は焼ける。--no-translate で全停止可。

render: 太字アンカー = title_ja or 原題。title_ja があれば原題をグレー副行(.orig)に併記 ── 原題は真実でリンクの手掛かり、かつ MT は誤読を生むので消さず照合可能に残す。加えて「非日本語だけ」フィルタ（data-lang=ja の行を隠す client-side トグル・状態保存なし・源チップ .hide と直交）を足し、癖を構造で外して非日本語を総ざらいできるようにした（「わざと外す」レンズ思想と同じ）。反 SNS 線は不変。

反 SNS 線メモ: title_ja は stateless な生成（毎 run 焼き直し・履歴も学習も嗜好も持たない）で personalization ではないので線に抵触しない。実走: 304件グロス・feed.html で日本語アンカー＋原題副行を確認。gtx の MT は proper noun 音写（Grok→グロク等）や literal（Show HN→HN を表示）に癖があるが読解には十分、上位の致命的誤訳のみ LLM が直す運用。

## 2026-07-10 — 専用実行体 agents/zeitgeist.md を新設(第3陣)
- 保守/定型走行系 skill の agent 化第3陣(owner 承認)。薄い定義: skills preload+tools 縛り+model routing。設計根拠 = ivy _dev/decisions.md 2026-07-10。
- 固有判断: memory フィールドを付けない ── stateless(嗜好の保存・学習・既読管理をしない)が skill の設計原則で、agent memory はそれに反する。`open` は agent からしない(feed.html のパス報告のみ ── 覗くのは owner)。tools に WebFetch/WebSearch を付与。

## 2026-07-10 consult（適用相談）追加 — hit を登録 repo の実装に当てる後段レイヤ

オーナー相談「検索(feed)までが今の機能だが、hit したものを登録した主要 repo の実装内容に適用したらどうか、という consult 機能まで広げたい」。zeitgeist は「問いを持たない探索」で feed を焼くところで止まっていた。拾った hit を「自分の repo に効くか」まで接地する後段を足す。

決定的な設計分岐（オーナー3択で確定）: consult は feed 本体に触れない。feed は純 velocity のまま据え置き、consult は人が目で拾った hit にだけ後段でかける別レイヤ。却下した案＝「登録 repo との関連度で feed を並べ替え/強調」── これは feed が「あなた向け」になる＝personalization で、器の不変条件（反 SNS 線・自分向け最適化を持たない）に正面から抵触する。consult を足しても feed の stateless・純 velocity は不変、が線の守り方。

分業は skill の核（網羅=script / 判断=LLM）に従う: fetch.py は consult の下ごしらえだけ持つ ── 宛先台帳の管理（repos add/list/rm、repos.json は gitignore の個人パス config）と hit 解決（item <番号 or url/題名>、番号は velocity プール raw の 1-index）。consult の判断そのもの（hit を WebFetch で一次情報まで読み、登録 repo を grep/read で当て、効く箇所/変更の当たり/入れる価値 yes-no-条件/見送る理由を接地して返す）は LLM の仕事で SKILL「consult」節が持つ。fetch パイプラインにしない線を保つため、consult も WebFetch は一次情報読みにだけ使い要約経由の網羅にしない。

repo 指定はオーナー選択で登録制（毎回 arg で打たない・SOURCES 同様の config であって挙動 state ではない＝反 SNS 線は保つ）。出力先はターミナル判定（server/view を凍結しない zeitgeist の線と整合、HTML を焼かない）。適用先が無ければ「適用先なし」と正直に返す＝関連を捏造する hype マシンにしない（feed の ⚠ スパム印と同じ思想）。

実装: fetch.py に load_repos/save_repos/repos_cmd/item_cmd と argparse 拡張（cmd に repos/item 追加、notes 位置引数→rest nargs="*"）。.gitignore に repos.json、SKILL.md に consult 節＋frontmatter トリガ追記。generated 物（feed.json/html）と consult は commit しない使い捨て、repos.json も個人パスで gitignore。疎通確認: repos add/list/rm・item 1（velocity #1=GPT-5.6）・item 部分一致（github）・不正番号エラー・merge の arg refactor 回帰、いずれも通過。
