---
name: ai-tone
description: >-
  Capture what the owner actually rewrites in a Japanese deliverable, and score the house
  dictionary against those rewrites, so a prose detector can later be built from real
  corrections instead of someone else's guesses. Runs at hand-off time on anything a person
  will open and read (hallmark hands the prose layer over at its Step 7; markdown reports and
  work-report output arrive directly). Phase 1 only: it captures and scores, it does not yet
  detect. Not for chat answers, and never for rewriting the artifact on its own.
---

# ai-tone

人に見せる成果物の日本語から AI 臭を減らす。第1段は捕獲と採点だけで、検出器は作らない。

設計とその根拠は `_dev/plan/ai-tone-design.md`(agent-harness)。要点だけ再掲する。

- 既存の日本語 preset(96 パターン)を owner の実物 5 本に当てて 0 件だった。他人の推測を
  持ち込まない。
- 完成品が綺麗なのは owner が出す前に手で直しているから。困りごとは残った AI 臭ではなく
  毎回直す手間で、成功は「人が直す回数が減る」こと。
- したがって正解データは owner の手直しであり、それはどこにも記録されていない。捕獲から始める。

## いつ走るか

人が開いて読む物を渡す時。hallmark が視覚成果物の Step 7 から文章の層を渡してくる。
hallmark を経由しない成果物(markdown の報告書、work-report の本文)は直接ここに来る。
会話の出力は対象外。

## 置き場と実行位置(手順に入る前に固定する)

作業の中間物と辞書は別の場所に置く。混ぜると辞書の「成果物ごとに 1 ファイル」が壊れる。

- 中間物(`before.json` / `after.json` / `flags.json` / `pairs.json`): 
  `~/research/ai-tone/<成果物の stem>-<YYYY-MM-DD>/`。以下これを `<vault>` と書く。
  gh-seek が `~/research/gh/<topic>/` を使うのと同じ形。
- 辞書(台帳): `~/.claude/tone-dict/`。`score.py` が既定でここに書く。中間物は置かない。
- `<vault>` は最初に作る: `mkdir -p ~/research/ai-tone/<成果物の stem>-<YYYY-MM-DD>`。
  無いまま書きにいくと最初の手順で失敗する(黙って進むよりは正しいが、毎回踏む)。

中間物にも成果物の実文が入る。辞書と同じ扱いにする ── git 追跡下に置かず、外に出さない。

コマンドはすべて **この skill のパッケージ直下** から実行する。`scripts/` は相対で、
repo 直下から走らせると別の `scripts/` を指してしまう。

    cd ~/.claude/skills/ai-tone        # 導入済みの場合
    cd <agent-harness>/skills/ai-tone  # repo で作業している場合

## 手順

### 1. 生成直後に控える

成果物ができた時点、owner が直し始める前に控える。

    python3 scripts/extract.py run <artifact> --out <vault>/before.json

被覆率が床(0.80)を割ったら止まる。止まったら owner に被覆率を報告し、比較に進まない。
取り出せていない本文がある状態で「指摘 0 件」を出すと、綺麗なのか見ていないのか区別が
つかなくなる。

### 2. 出す直前に指摘を出す

    python3 scripts/rules.py run <vault>/before.json --out <vault>/flags.json

辞書は初日 2 件しかないので、指摘はほとんど出ない。markdown では 2 規則、HTML では
em dash の 1 規則だけが動く(`**` は HTML に出現しないため)。これは不具合ではなく、
辞書が空であることの正しい表示。

指摘は chat に要約だけ返し、実体はファイルに残す。chat だけに流すとセッション終了で消え、
3 列の採点ができなくなる。

### 3. owner が直す

ここでは何もしない。owner の代わりに書き換えない。

### 4. 渡す直前に突き合わせる

    python3 scripts/extract.py run <artifact> --out <vault>/after.json
    python3 scripts/pair.py run <vault>/before.json <vault>/after.json --out <vault>/pairs.json
    python3 scripts/score.py run --flags <vault>/flags.json --pairs <vault>/pairs.json \
        --artifact <artifact> --captured-at <YYYY-MM-DD> --coverage <被覆率>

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

owner が確認して初めて `status` を `confirmed` か `rejected` にする。承認されていない
pair は辞書として使わない。黙って confirmed にする経路を作らない。

文体ではないと判定された pair も `rejected` として残す。捨てない。第2段で誤検出を
止める材料になる。

### 6. 採取不能な場合

- 控えが無い: 差分は取れない。取れないと言って終わる。現物から手直しを推測しない。
- 構成ごと作り直された: `pair.py` の changed がほぼ空で added/removed が大量になる。
  この時は `score.py` を走らせない(空に近い台帳を辞書に置くと、採れなかったのか
  何も直されなかったのかが後から区別できなくなる)。代わりに `<vault>/uncapturable.json`
  に次の形だけを書いて終わる。辞書(`~/.claude/tone-dict/`)には何も置かない。

      {
        "artifact": "<成果物のパス>",
        "captured_at": "<YYYY-MM-DD>",
        "coverage": <被覆率>,
        "status": "uncapturable",
        "reason": "restructured",
        "counts": {"changed": N, "added": N, "removed": N, "unchanged": N}
      }

  形をここで固定するのは、「記録して終わる」とだけ書くと読み手が独自の schema を
  作ってしまうため。データを捏造しないための skill が、記録の形を捏造させては筋が通らない。
- owner がセッション外で直してそのまま渡した: 控えが残っていれば後から突き合わせられる。
  だから控えは消さない。手順 4 は成果物を渡した後でも走る。

## 辞書

`~/.claude/tone-dict/`、成果物ごとに 1 ファイル。既存ファイルは上書きしない。

repo の外に置くのは成果物が repo をまたぐため。成果物ごとに 1 ファイルにするのは
「その資料の中では他の文は直さなかった」という文脈を保つため。

### 扱い

- 入れるのは書き換わった対だけ。前後の文脈や資料全体は入れない。
- クライアント資料の実文が入る。git 追跡下に置かない。
- 固有名詞は伏せない(伏せると型が見えなくなる)。代わりに辞書を外に出さない。
- 公開の前に leak-check を当てる。

      bash <agent-harness>/skills/leak-check/leak_scan.sh ~/.claude/tone-dict/*.json

## 第2段へ進む条件

件数では決めない。新しく採った対が既存 entry から予測できる物ばかりになり、
新しい型が 2 回続けて出なかった時点で飽和とみなす。

## これが失敗だと分かる条件

成果物を何本か通した後、採れた対が内容の修正ばかりで文体の修正が 1 件も無い場合。
その時に言えるのは「owner が感じている AI くささは文章の書き換えとして現れていない」で、
文章検出器を作る前提が消える。その時は第2段に進まず、そう報告する。

## 触らない線

- owner の代わりに成果物を書き換えない。指摘して終わる。
- 承認されていない pair を辞書として使わない。
- 実証済みでない規則を `rules.py` に足さない。足す時は根拠を `_dev/decisions.md` に書く。
