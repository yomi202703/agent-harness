# gh-seek / gh-pulse 設計書 (2026-07-23)

GitHub を情報源とする2つの新skillの設計。brainstorming (2026-07-23) でオーナーと確定した内容の記録。

## 背景と痛み

- gh-seek: 「欲しい repo を AI が取得に苦労する」「毎回指示を書くのがだるい」の2重苦を殺す。/hf の GitHub 版という系譜 (/arxiv → /hf → gh-seek)。
- gh-pulse: 情報探索の手段を持たず top tier から遅れている、まず情報を得る手段が要る、という動機。/zeitgeist の完全上位互換。オーナーは zeitgeist の feed のうち GitHub repo しか実際は見ておらず、多火元 firehose は overspec かつ GH 情報が薄かった (実装上も GH 火元は `created:>N日 sort=stars` の1クエリ100件のみだった)。
- 安全: 過去にマルウェア入り repo を誤って clone した事故がある。無名・怪しい repo を落とすフィルタは必須。

## 確定事項 (オーナー裁定)

- 構成は案A: 2 skill + 共有検査層を gh-seek に同梱。gh-pulse は path 指定でそれを呼ぶ。検査ロジックは1箇所。
- 命名: gh-seek (検索型) / gh-pulse (feed型)。
- zeitgeist は gh-pulse 完成・検証後に引退。harvest / harvest-gh も引退予定で、3層スクリーンと採用評価の知見は gh-seek に完全吸収する (提案止まりの縮小版ではなく完全上位互換)。
- gh-seek は精度優先の候補提示型 (10〜50件)。hf 型の全数列挙証明はしない。GitHub は母数が桁違い (公開 repo 数億) で Search API も 1000 件飽和のため。
- gh-pulse の state は差分 watermark のみ許容。嗜好学習・クリック記録・personalization は引き続き禁止 (反SNS線の緩和はカーソルだけ)。
- gh-pulse は定期実行を主とし、出力は markdown (html は焼かない)。散財提示は禁止: テーマ単位で区切って紹介し、何かしらのフィルタをかける。
- gh-pulse の意図は2つ: (a) 自分の repo に反映できるかの検討、(b) アイデアの吸収。後者はオーナーが直接理解するので厳密な見せ方は不要。
- ドメインは当面 AI/agent 関連。ドメイン固定の是非そのものも A/B 検証の対象とし、結果を decisions に記録する。hf とは独立させる。

## gh-seek (検索型)

発火: 「こういうことができる repo 探して」「GitHub で探して」。既知の1 repo の調査には使わない (直接読む)。

手順の骨格:

1. want の settle。数問で1文に落とし、vault (`~/research/gh/<topic>/query.txt`) に置く。指示のだるさはここで殺す: 検査基準・出力形・安全線はすべて skill 側の standing default とし、オーナーが書くのは want だけ。
2. 語彙 mine。Search API (name/description/readme) は 1000 件で飽和するので、hf 同様「語彙の鉱山」として使う。community が実際に書く topic・命名・実装語彙を掘る。
3. 複数軸 sweep。軸の候補:
   - topic 検索 (GH のタグ系)
   - mined 語彙での repo 検索
   - code search (実装文字列からの逆引き。README に書かれない実装を拾う唯一の軸)
   - 依存グラフ / awesome-list 経由
   軸の採否と件数配分は A/B 検証で決める。
4. vet.py (決定論の metadata 門番、共有検査層)。候補シグナル: 作者アカウント年齢、repo 年齢と星の伸びの整合、typosquat 距離 (有名 repo との名前類似)、release 資産のバイナリ有無、contributor 数、一括 upload の履歴形状。閾値は測って決め、根拠を reference/api-facts.md に書く。
5. 上位候補のみ inspect 段階。tarball 取得 (実行は絶対にしない) で3層スクリーンを通す:
   - tier 1: payload inventory / lifecycle hooks / 隠蔽実行 grep
   - tier 2: lineage (フラグが立った瞬間に、フラグ解析より先に走らせる)
   - tier 3: 分布形状 (単独では何も決めない)
   verdict は MALICIOUS / SUSPECT / CLEAR。SUSPECT は実行目的では MALICIOUS と同扱い。CLEAR のみ採用評価の深読みへ: 骨格・tests・issues/PR を一次証拠に読む。README は信じない。harvest / harvest-gh の reference (re-core.md, lanes-gh.md, classify.md) の知見をここに移植する。
6. report.md を vault に焼く。fork 系譜で折りたたみ、各行に「何であるか」ラベル + verdict + 根拠一行。落とした repo も理由付きで見える (silent drop なし)。

## gh-pulse (feed型)

発火: 定期実行 (cron) + 手動「最近何が来てる」。

- fetch (決定論 script): 日付分割クエリで新規 repo を面で取る。watermark と前回スナップショットの star 数2時点差分から star-velocity を自前計算する (GitHub に trending API は無いので、これが velocity の一次情報。watermark 許容がここで効く)。既視 repo の再提示は velocity が跳ねた時だけ。
- vet.py を feed にも通し、無名・怪しい・スパム repo を決定論で落とす (zeitgeist の ⚠ 手動印からの昇格)。
- LLM の仕事: テーマ単位のクラスタリング、群ごとの「なぜ今か」一言、上位の what's-new 注釈、登録 repo への適用相談 (zeitgeist consult の後継)。feed の並び自体は歪めない。
- 登録 repo の台帳 (repos.json 相当) は宛先リストであって嗜好モデルではないので持ってよい (zeitgeist と同じ線引き)。許容する state は「watermark + 前回スナップショット + 宛先台帳」の3つで打ち止め。
- 出力: 日付付き markdown を固定 dir に落とす。
- 網羅=script / 判断=LLM の分業線は zeitgeist から継承する。

## 構築プロセス (A/B 検証)

- 実装前に計測フェーズを置く。GitHub API で具体的に何が取れるか、どのフィルタが再現性高く高精度かを実クエリで測る:
  - Search API の飽和挙動・ソート安定性
  - rate limit (認証 5000/h、code search 10/min 等) の実測
  - 取得可能フィールドの棚卸し
  - 各フィルタ候補の precision (既知の良品/悪品セットに対する A/B)
- 測定値は gh-seek の reference/api-facts.md に固定する。フィルタ閾値は「選んだ」数ではなく「測った」数にする (hf の floor 6定数と同じ思想)。
- 各 skill に _dev/decisions.md を置き、A/B の結果・閾値の根拠・ドメイン固定の検証結果を追記する。

## 引退の順序

1. gh-seek / gh-pulse を実装し、実運用で検証する。
2. 検証が通ったら zeitgeist・harvest・harvest-gh を引退させる (削除または archive)。引退理由と吸収先を各 decisions ledger と repo の decisions に記録する。
3. 引退までは併存するが、新規の機能追加は旧 skill には入れない。

注意: harvest の守備範囲のうち gh-seek が吸収するのは git/GitHub 経路 (harvest-gh の全部と、安全スクリーン・採用評価の核) のみ。closed app・binary の seam-finding (harvest 本体の一般媒体レーン) は gh-seek の範囲外で、harvest 引退時に失われる。必要が再発したらその時に別途立てる (この割り切り自体を引退時の decisions に書く)。
