# ai-tone

2026-08-06 に skill をやめて hook にした(d-ah-20260806-006)。指摘を出す層は
`harness/hooks/ai_tone.py` が PostToolUse Edit|Write で自動に走る。可否を取る層は
手で呼ぶ ── owner との会話でしか成立しないので hook には入らない。本文は skill
だった時のまま持っている。変わったのは「誰が起動するか」だけで、教義は変えていない。

人に見せる成果物の日本語に house 辞書を当て、指摘 1 件ごとに owner の「直す / 直さない」を控える。辞書はその可否で剪定される。

正解データは owner の可否である。2026-07-31 に「owner の手直しそのもの」から変えた ── owner は after を確認しないし、直す理由を言葉にもしない。手直しを待つ設計では、3 日走らせて辞書に 1 件も入らなかった。owner がやるのは指摘 1 件につき「はい / いいえ」だけで、それ以上を要求しない。

規則は 3 系統あり、`origin` で分けて数える(owner / external / type)。混ぜると、owner の可否で生き残った規則が何件かが読めなくなる。

## いつ走るか

人が開いて読む物を渡す時。会話の出力は対象外。

hook が自動で発火する条件は 4 つの積で、hook は意図を読めないので置き場で代用している。

- 拡張子が `.md` / `.markdown` / `.txt` / `.html` / `.htm`
- 仮名 + 漢字が 100 文字以上
- git 作業ツリーの外にある(祖先に `.git` を持たない)
- 同じ内容(path + 本文の sha256)をまだ指摘していない。台帳は
  `~/.local/state/agent-harness/ai-tone/seen.json`、TTL 720 時間で腐る

git の外に置いたのは、ai-tone が見るのが「人が開いて読む成果物」であって harness
自身の文書ではないため。2026-08-06 までの 30 日の Edit/Write 21,038 回で測り直すと、
git の外の日本語 prose は 370 回 / 95 ファイル。git の内も含めると 3,491 回 / 642
ファイルになり、その大半は SKILL.md・decisions・plan doc で、対象ではない。どちらも
下限であって実数ではない: prose 拡張子の 13,013 回のうち 7,379 回は既に消えた path を
指していて判定できず、Edit の payload は断片なので、条件は disk 上の本文に当てている。

代償は隠さずに書く: repo の中で作った成果物では発火しない。この抜けは 2026-08-05 時点で
hallmark の Step 7 の受け渡しが該当例だったが、hallmark と `design/` は翌 2026-08-06 に
退役した(d-ah-20260806-007)。build 層の後継はまだ無いので、いま抜けているのは
「repo 内で作った成果物」全般であって、名前の付いた特定の手順ではない。repo の中で
日本語 prose を含む成果物を書いたら、`run.py check` は手で走らせる。

hook は指摘を出して終わる。成果物は書き換えないし、可否も勝手に付けない。指摘の実体は
下の `<vault>` に `check-N.flags.json` として落ちるので、手順3 はそのまま続けられる。

## 置き場と実行位置

作業の中間物と辞書は別の場所に置く。混ぜると辞書の「成果物ごとに 1 ファイル」が壊れる。

- 中間物(`before.json` / `after.json` / `flags.json` / `pairs.json` / `check-N.json`): `~/research/ai-tone/<成果物の stem>-<YYYY-MM-DD>/`。以下これを `<vault>` と書く。
- 辞書(台帳): `~/.claude/tone-dict/`。`score.py` が既定でここに書く。中間物は置かない。
- `<vault>` は最初に作る: `mkdir -p ~/research/ai-tone/<成果物の stem>-<YYYY-MM-DD>`。

中間物にも成果物の実文が入る。辞書と同じ扱いにする ── git 追跡下に置かず、外に出さない。

コマンドはこのパッケージ直下から実行する。`scripts/` は相対なので、repo 直下から走らせると別の `scripts/` を指す。skill だった頃と違い導入先の copy は無い ── 実体はここ 1 つだけである。

    cd ~/harness/agent-harness/harness/ai-tone

## 手順

手順1と2は 1 コマンドで走る。vault の作成もここに含む。

    python3 scripts/run.py start <artifact>

ai-tone は「使いながら気に入らない所を見つける」形で育てると決めた。走らせるのに
コマンド 4 本とパス 3 本の組み立てが要ると、規則の良し悪しではなく摩擦の方が先に
loop を止める。`run.py` は `extract` と `rules` をそのまま呼ぶだけで、規則も閾値も
持たない ── 手で走らせた時と結果が変わらないことが、この層を置いてよい条件である。

既に作られている成果物には `check` を使う。指摘だけ出て、対は採れない。

    python3 scripts/run.py check <artifact>

`check` は控え(before.json)を作らず、既にある控えにも触らない。作成後の成果物には既に owner の手が入っている可能性があり、それを控えにすると「手直しの前」でなくなって対が嘘になる。何度でも走ってよい ── 出力は `check-1.json` から順に増える。

以下は各段の中身。手で走らせる時はこちらを使う。

### 1. 生成直後に控える

成果物ができた時点、owner が直し始める前に控える。

    python3 scripts/extract.py run <artifact> --out <vault>/before.json

`--out` は必須で、置き場は `<vault>` にする。ここを省くと後の手順が全部死ぬ。控えの実体が無ければ台帳には指摘の件数しか残らず、その対は永久に採れない。控えは手順4まで消さない。成果物は owner の手が入る前に上書きされることがある。

被覆率が床(0.80)を割ったら止まる。owner に被覆率を報告し、比較に進まない。取り出せていない本文がある状態で指摘 0 件を出すと、綺麗なのか見ていないのかが区別できなくなる。床を割った時は控えも書かれない。

### 2. 出す直前に指摘を出す

    python3 scripts/rules.py run <vault>/before.json --out <vault>/flags.json

辞書は 62 規則(owner 由来 2、外部由来 50、型由来 10)。実測では、書き換え前の rationale の下書きに 12 件、owner の指示で書き換えた後に 2 件。作業報告書の下書きに 2 件。合成した対照には 26 件(24 規則)。

`rules.py run` は件数を `{'owner': 2, 'external': 50, 'type': 10}` の形で由来ごとに分けて出す。owner 由来だけが house の証拠、外部由来は他人の判断の流用、型由来は他人が英語で書いた型を日本語の表層形に起こしたもの(訳ではない)。

指摘は chat に要約だけ返し、実体はファイルに残す。chat だけに流すとセッション終了で消え、3 列の採点ができなくなる。

### 3. 指摘 1 件ごとに owner の可否を取る

    python3 scripts/verdict.py show --flags <vault>/flags.json
    python3 scripts/verdict.py record --flags <vault>/flags.json \
        --artifact <artifact> --fix 1,3 --leave 2

`show` が指摘に番号を振る。owner は番号で「直す / 直さない」だけを答える。理由は聞かない ── owner は直す理由を言葉にしていないので、聞けば推測で埋まる。台帳に理由の欄は無い。

- 直す   → その規則は生きている(hit)
- 直さない → 規則を弱めるか外す(false_positive)。根拠を `_dev/decisions.md` に書く

答えのなかった指摘は記録しない。黙って leave にしない ── 答えていないことと「直さない」は別の状態で、均すと規則が生き残った証拠が水増しされる。

可否が変わった時は上書きせず追記し、`repeat: true` が付く。揺れたこと自体がデータで、消すと一度で決まったのと区別できなくなる。

    python3 scripts/verdict.py tally            # 規則ごとの fix / leave

owner の代わりに成果物を書き換えない。可否を取るだけで、直すのは owner。

### 4. owner が実際に手を入れた時だけ、差分も採る

owner が自分で書き換えた成果物が手元にある時に限り、旧来の対も採れる。既定の経路ではない ── owner は after を確認しないので、多くの走行でここは空振りする。

    python3 scripts/extract.py run <artifact> --out <vault>/after.json
    python3 scripts/pair.py run <vault>/before.json <vault>/after.json --out <vault>/pairs.json
    python3 scripts/score.py run --flags <vault>/flags.json --pairs <vault>/pairs.json \
        --artifact <artifact> --captured-at <YYYY-MM-DD> --coverage <被覆率>

直したのが owner でない差分をここに通さない。main が書き換えた版を通すと、main の書き換えが owner の手直しとして台帳に入る。2026-07-31 の rationale.html がその状態で、53 組の changed は全て main のものだった。

試し走行と実演では `--dry-run` を付ける。3 列は出るが辞書に書かない。辞書は証拠しか持たない ── 合成の対が入ると、後から証拠と区別できなくなる。2026-07-30 に実演の対が実際に `~/.claude/tone-dict/` へ入り、手で消した。`--dest` とは同時に指定できない。

miss(指摘できなかったのに直った文)が採れるのはこの経路だけである。可否だけの走行では hit と false_positive しか埋まらない。新しい型は owner からは出てこないので、私と外部が出し、owner は要る / 要らないで剪定する側に回る。

### 5. 仕分けを提案し、owner の承認を取る

手順4 を走らせた時だけ。台帳の pair は全て `status: "pending"` で書かれる。読む agent が 1 件ずつ案を出す。

- kind: 文体 / 内容 / 事実
- reason: なぜ直したかを owner の言葉で 1 行
- layer: 語彙 / 文の型 / 段落の運び / 断片の粒度 / 構成
- general: 一般の型か、この文書固有か

owner が確認して初めて `status` を `confirmed` か `rejected` にする。承認されていない pair は辞書として使わない。黙って confirmed にする経路を作らない。

文体ではないと判定された pair も `rejected` として残す。捨てない。検出器を作る段で誤検出を止める材料になる。

### 6. 採取不能な場合

- 控えが無い: 差分は取れない。取れないと言って終わる。現物から手直しを推測しない。指摘と可否は `run.py check` から採れる ── 既定の経路はこちらなので、控えが無いことは走行を止める理由にならない。
- 構成ごと作り直された: `pair.py` の changed がほぼ空で added/removed が大量になる。この時は `score.py` を走らせず、`<vault>/uncapturable.json` に次の形だけを書いて終わる。辞書には何も置かない。空に近い台帳を辞書に置くと、採れなかったのか何も直されなかったのかが後から区別できなくなる。

      {
        "artifact": "<成果物のパス>",
        "captured_at": "<YYYY-MM-DD>",
        "coverage": <被覆率>,
        "status": "uncapturable",
        "reason": "restructured",
        "counts": {"changed": N, "added": N, "removed": N, "unchanged": N}
      }

- owner がセッション外で直してそのまま渡した: 控えが残っていれば後から突き合わせられる。控えは消さない。手順 4 は成果物を渡した後でも走る。

## 辞書

`~/.claude/tone-dict/`、成果物ごとに 1 ファイル。既存ファイルは上書きしない。成果物ごとに 1 ファイルにするのは「その資料の中では他の文は直さなかった」という文脈を保つため。

可否の台帳だけは 1 本にまとめてある。

    ~/.claude/tone-dict/verdicts.jsonl    追記のみ、1 行 1 可否

数える単位が規則の側にあるためで(その規則が何回生き残ったか)、どの走行から来たかは各行が持っている。実文が入るので扱いは他と同じ。

- 入れるのは書き換わった対だけ。前後の文脈や資料全体は入れない。
- クライアント資料の実文が入る。git 追跡下に置かない。
- 固有名詞は伏せない。伏せると型が見えなくなる。代わりに辞書を外に出さない。
- 公開の前に leak-check を当てる。

      bash <agent-harness>/skills/leak-check/leak_scan.sh ~/.claude/tone-dict/*.json

## 問題を残す

owner がai-tone 自体の問題・疑い・設計への異議を出したら、その場で控える。走行中とは限らない。使っていて私が見つけた問題も同じ台帳に入れるが、`--raised-by claude` で欄を分ける ── 自分の言葉を owner の言葉として置くと、`quote` の意味が壊れる。

    python3 scripts/problem.py add --context <どこで出たか> --quote <言い出した側の言葉そのまま> \
        --expected <どうなれば閉じられるか> --unknown <その時点で分からなかったこと> \
        [--raised-by owner|claude]
    python3 scripts/problem.py list                                   # 開いているものを読む
    python3 scripts/problem.py close <id> --as fixed --ref <根拠>       # 閉じる

不満ではなく問題として扱う。不満は閉じる条件を持たないが、問題は持つ。だから `--expected` は「どうなれば閉じられるか」を書き、`close` は必ず `--ref` を要求する ── 何を見れば閉じてよいと分かるのかを指させないものは、まだ閉じられない。

壊れているものと、そうしたいという意見の両方がここに入る。控える時に「問題か意見か」は聞かない ── 出た瞬間には本人にも分からないことがあり、その時点で型を要求すると推測で埋まる。判断は閉じ方の語に持たせる。

    fixed          直した(壊れていたもの)
    adopted        採った(意見)
    declined       採らなかった(意見)
    not-a-problem  そもそも壊れていなかった

台帳は `_dev/problems.jsonl`、追記のみ。閉じる時も既存行を書き換えず close の行を足すので、いつ閉じたかが残り、元の主張は原文のまま残る。4 欄は必須で、埋まらなければ owner に聞く。出所・閉条件・未知は問題が出た瞬間にしか正確に採れず、後から読む側には復元できない。`--quote` は要約しない ── 「なんとも言えん」と「これは違う」は別の状態で、前者を後者に均すと、迷っていたという事実が消える。

一番踏みやすいのは、問題に答えてしまって控え忘れることである。反論には情報があるので黙る必要は無いが、順番が逆になると会話の終了で問題だけが消える。

    NG: 指摘に対して反論と代案を書き、質問を返す。控えは残らない。
    OK: 先に problem.py add で控え、それから反論なり質問なりをする。

## 対照試験

`tests/`(89 本・`python3 -m pytest tests -q`)。script を触ったら走らせる。fixture は `fixtures/`。

判定と検体の生死は別に見る。fixture を退けると 11 本が落ちる ── 全部 green でも、それが「検体を読んで通った」証拠になるとは限らない。

`_dev/decisions.md` は追跡外のまま。実案件の資料名と実測値を持つので、tests とは扱いを分ける。

## 検出器を作る段へ進む条件

件数では決めない。新しく出した指摘に対する owner の可否が、既存の可否から予測できる物ばかりになり、予測を外す判定が 2 回続けて出なかった時点で飽和とみなす。

## これが失敗だと分かる条件

成果物を何本か通した後、owner が「直す」と言った指摘が 1 件も無い場合。62 規則が見ているものは owner の言う AI くささではない、ということなので、検出器の段に進まず、そう報告する。

旧い失敗条件(採れた対が内容の修正ばかりで文体の修正が無い)は、手順4 を走らせた時だけ効く。owner が after を確認しない以上、この条件では失敗を検出できない ── 対そのものが発生しないので、いつまでも判定が出ないまま走り続ける。

## 触らない線

- owner の代わりに成果物を書き換えない。指摘して終わる。
- 可否のついていない指摘を、生きている規則の証拠として扱わない。
- 承認されていない pair を辞書として使わない。
- owner に理由を聞かない。可否だけを取る。
- `origin="owner"` の規則を推測で足さない。owner の手直しから根拠が出た時だけ足し、根拠を `_dev/decisions.md` に書く。外部由来を足す時も出所(`source`)を必ず持たせる ── 出所を指せない規則は、false_positive が出ても上流に返せない。

一番踏みやすいのは1本目。成果物を直すのが親切に見えるが、そうすると可否を取る相手が居なくなり、ai-tone の正解データが消える。

    NG: flags.json を見て `~/Downloads/報告書.md` の該当箇所を書き換え、直った版を渡す。
    OK: flags.json の該当行を owner に見せ、「直す / 直さない」だけを受けて控える。
