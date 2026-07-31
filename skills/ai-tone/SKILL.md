---
name: ai-tone
description: >-
  Capture what the owner rewrites in a Japanese deliverable and score the house dictionary
  against those rewrites, so a prose detector can later be built from real corrections.
  Runs at hand-off on anything a person will open and read: hallmark hands the prose layer
  over at its Step 7, and markdown reports and work-report output arrive directly. It
  captures and scores; it does not detect. Not for chat answers, and it never rewrites the
  artifact itself.
---

# ai-tone

人に見せる成果物の日本語について、owner の手直しを捕獲し、house 辞書をそれで採点する。検出器は作らない。

正解データは owner の手直しそのものである。他人が作った規則も使うが(2026-07-31 の裁定)、owner 由来とは `origin` で分けて数える。混ぜると、owner の手直しから育った規則が何件かが読めなくなる。

## いつ走るか

人が開いて読む物を渡す時。hallmark が視覚成果物の Step 7 から文章の層を渡してくる。hallmark を経由しない成果物(markdown の報告書、work-report の本文)は直接ここに来る。会話の出力は対象外。

## 置き場と実行位置

作業の中間物と辞書は別の場所に置く。混ぜると辞書の「成果物ごとに 1 ファイル」が壊れる。

- 中間物(`before.json` / `after.json` / `flags.json` / `pairs.json`): `~/research/ai-tone/<成果物の stem>-<YYYY-MM-DD>/`。以下これを `<vault>` と書く。
- 辞書(台帳): `~/.claude/tone-dict/`。`score.py` が既定でここに書く。中間物は置かない。
- `<vault>` は最初に作る: `mkdir -p ~/research/ai-tone/<成果物の stem>-<YYYY-MM-DD>`。

中間物にも成果物の実文が入る。辞書と同じ扱いにする ── git 追跡下に置かず、外に出さない。

コマンドはこの skill のパッケージ直下から実行する。`scripts/` は相対なので、repo 直下から走らせると別の `scripts/` を指す。

    cd ~/.claude/skills/ai-tone        # 導入済みの場合
    cd <agent-harness>/skills/ai-tone  # repo で作業している場合

## 手順

手順1と2は 1 コマンドで走る。vault の作成もここに含む。

    python3 scripts/run.py start <artifact>

この skill は「使いながら気に入らない所を見つける」形で育てると決めた。走らせるのに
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

### 3. owner が直す

ここでは何もしない。owner の代わりに書き換えない。

### 4. 渡す直前に突き合わせる

    python3 scripts/extract.py run <artifact> --out <vault>/after.json
    python3 scripts/pair.py run <vault>/before.json <vault>/after.json --out <vault>/pairs.json
    python3 scripts/score.py run --flags <vault>/flags.json --pairs <vault>/pairs.json \
        --artifact <artifact> --captured-at <YYYY-MM-DD> --coverage <被覆率>

試し走行と実演では `--dry-run` を付ける。3 列は出るが辞書に書かない。辞書は証拠しか持たない ── 合成の対が入ると、後から証拠と区別できなくなる。2026-07-30 に実演の対が実際に `~/.claude/tone-dict/` へ入り、手で消した。`--dest` とは同時に指定できない。

3 列が出る。

- hit: その規則は生きている
- false_positive: 規則を弱めるか外す。根拠を `_dev/decisions.md` に書く
- miss: 新しい規則の種。辞書が育つのはここ

### 5. 仕分けを提案し、owner の承認を取る

台帳の pair は全て `status: "pending"` で書かれる。読む agent が 1 件ずつ案を出す。

- kind: 文体 / 内容 / 事実
- reason: なぜ直したかを owner の言葉で 1 行
- layer: 語彙 / 文の型 / 段落の運び / 断片の粒度 / 構成
- general: 一般の型か、この文書固有か

owner が確認して初めて `status` を `confirmed` か `rejected` にする。承認されていない pair は辞書として使わない。黙って confirmed にする経路を作らない。

文体ではないと判定された pair も `rejected` として残す。捨てない。検出器を作る段で誤検出を止める材料になる。

### 6. 採取不能な場合

- 控えが無い: 差分は取れない。取れないと言って終わる。現物から手直しを推測しない。指摘だけなら `run.py check` で出せるが、それは辞書を当てただけで、証拠にはならない。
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

- 入れるのは書き換わった対だけ。前後の文脈や資料全体は入れない。
- クライアント資料の実文が入る。git 追跡下に置かない。
- 固有名詞は伏せない。伏せると型が見えなくなる。代わりに辞書を外に出さない。
- 公開の前に leak-check を当てる。

      bash <agent-harness>/skills/leak-check/leak_scan.sh ~/.claude/tone-dict/*.json

## 問題を残す

owner がこの skill 自体の問題・疑い・設計への異議を出したら、その場で控える。走行中とは限らない。使っていて私が見つけた問題も同じ台帳に入れるが、`--raised-by claude` で欄を分ける ── 自分の言葉を owner の言葉として置くと、`quote` の意味が壊れる。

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

`tests/`(79 本・`python3 -m pytest tests -q`)。script を触ったら走らせる。fixture は `fixtures/`。

判定と検体の生死は別に見る。fixture を退けると 11 本が落ちる ── 全部 green でも、それが「検体を読んで通った」証拠になるとは限らない。

`_dev/decisions.md` は追跡外のまま。実案件の資料名と実測値を持つので、tests とは扱いを分ける。

## 検出器を作る段へ進む条件

件数では決めない。新しく採った対が既存 entry から予測できる物ばかりになり、新しい型が 2 回続けて出なかった時点で飽和とみなす。

## これが失敗だと分かる条件

成果物を何本か通した後、採れた対が内容の修正ばかりで文体の修正が 1 件も無い場合。owner が感じている AI くささは文章の書き換えとして現れていない、ということなので、検出器の段に進まず、そう報告する。

## 触らない線

- owner の代わりに成果物を書き換えない。指摘して終わる。
- 承認されていない pair を辞書として使わない。
- `origin="owner"` の規則を推測で足さない。owner の手直しから根拠が出た時だけ足し、根拠を `_dev/decisions.md` に書く。外部由来を足す時も出所(`source`)を必ず持たせる ── 出所を指せない規則は、false_positive が出ても上流に返せない。

一番踏みやすいのは1本目。成果物を直すのが親切に見えるが、そうすると owner の手直しが観測できなくなり、この skill の正解データが消える。

    NG: flags.json を見て `~/Downloads/報告書.md` の該当箇所を書き換え、直った版を渡す。
    OK: flags.json の該当行を owner に見せ、owner が直した結果を after.json として控える。
