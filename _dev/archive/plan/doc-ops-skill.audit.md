# doc-ops skill 実装計画 ── 監査 trail

計画本体は `_dev/plan/doc-ops-skill.md`。生の findings と disposition は rounds 台帳
`~/.claude/seats-rounds/doc-ops-skill-b5d9c531/` にある(この file はその要約)。
座席は coldread(被覆) / assumption(phase 間の interface) / attacker(検算の判定可能性) / citation(引用の裏取り)の4つ。runtime は codex。

## round 0(座席を開ける前)

`rounds.py run` を `--state` 無しで呼んだところ「loop is converged; nothing to run」と返った。
これは偽りの緑だった ── `~/.claude/seats-rounds/` には同じ cwd(`agent-harness`)を持つ
収束済みの別 loop `herdr-ops-skill-b7e53ae0` が残っていて、`--state` の無い呼び出しがそちらに解決していた。
この loop は1度も走っていなかった。`rounds.py count --state ~/.claude/seats-rounds/doc-ops-skill-b5d9c531`
は正しく `no round landed yet — DO NOT STOP`(exit 1)を返す。
以後すべての `rounds.py` 呼び出しに `--state <dir>` を付けている。

## round 1

```
seats-rounds doc-ops-skill-b5d9c531 round 1: 59 findings (coldread=9, assumption=20, attacker=26, citation=4), 59 without disposition — NOT ZERO. DO NOT STOP
```

59件すべてを一次ソースで検算し、59件すべてを folded(草稿を直した)。refuted は0件。
落ちた defect は7系統に分かれる。

### 1. `skillctl.py` が `hooks:` frontmatter を通さない

計画は Phase 4 で両 SKILL.md に `hooks:` を書く前提だったが、
`scripts/skillctl.py:77-83` の `ALLOWED_FRONTMATTER_KEYS` は
`("name","description","license","allowed-tools","metadata")` で、
これ以外の top-level key を `frontmatter key <k> not allowed` として error にする(`skillctl.py:186-187`)。
Phase 4 の `validate --all` は必ず落ちていた。

Phase 1 に `scripts/skillctl.py`(tuple に `"hooks"` を1語)と `tests/test_skillctl.py`(1件)を足した。
入れ子行が key として漏れないことも確かめた ── `frontmatter_keys` の正規表現
`^([A-Za-z0-9_-]+):\s*`(`skillctl.py:104`)は行頭アンカなので、`  PreToolUse:` は拾われない。

### 2. 「1 byte も編集しない」が Phase 5 の「旧 path 参照0」と衝突していた

`git mv` した file を逐語のまま置くと、存在しない path を指す死んだ参照が残る。
実測した宙吊り参照は**17箇所**で、草稿が数えていたのは4箇所だった。内訳:

- `doc-sync.md` に9箇所 ── 旧 path 2、`repo-shape six-role detection` 3、
  `Loaded by rika-chan ... from step 0`、`Enacts the four-role governance defined in global CLAUDE.md`、
  `## Compliance verdict (global CLAUDE.md 準拠判定)` 見出しとその本文、
  rika-chan に残る `reference/detectors.md` / `detect.sh` への相対 path 2。
- 抽出2 file に5箇所、`doc-governance-detail.md:133` に1箇所、
  `check_six_roles.py:2` の docstring に1箇所、repo 側の README/docstring に3箇所。

Global Constraint を「移動と編集を分ける」に書き換えた ──
Phase 1 は移動だけで sha256 が一致すること、Phase 5 が pointer 追従を別 commit で、
17箇所を逐語列挙して直す。Phase 5 に `DOCOPS-SELF-CONTAINED`(doc-ops の reference/ が
`rika-chan` も `global CLAUDE.md` も名指さない)と `WALKER-STILL-OK` を足した。

### 3. 基線 file の行数と、それを読む parser

Phase 0 は sha256 4行+他6行=**10行**を書くのに、Acceptance と Validation は9行を期待していた ──
必ず落ちる偽の赤。加えて `CLEAN` の検査が基線 file を作った**後**に走るので、作業木は必ず汚れていた。
`MISSING-KEY` の loop は `grep -q ... || echo` で、欠けても exit 0 だった。

基線を13 key に再設計し(`langpolicy`・`reposhapebody`・`todoline` を追加)、
Acceptance は「各 key がちょうど1行」で判定するようにした。`CLEAN` は自分が触る3 path を除外する。
`:!` pathspec magic はこの git に無い(実測: `fatal: Unimplemented pathspec magic '_'`)ので `grep -v -E` で書いた。

### 4. 値を出すだけで判定しない検算

`SHRANK` / `SKILLS-PLUS-ONE` / `UNITS-PLUS-ONE` / `*-UNTOUCHED` / `HOOKS-INCOMPLETE` /
`BYTE-IDENTICAL-4` は、不一致を print して exit 0 していた ── 人間が読み比べる検算。
加えて `base[key]` の直接添字、`splitlines()[-1]` への正規表現、`text.split("---")[1]` は
key 欠落・空出力・frontmatter 不在で例外を投げて判定を出さずに終わっていた。

全 heredoc を「失敗を stderr に名指して `sys.exit(1)`、shell 側は `&& echo LABEL`」の形に統一した。

### 5. `RIKA-CLEAN` が原理的に達成できず、かつ穴があった

- pattern が英語の `four-role` を見ていなかった。
- `shape_gate.py`・`detectors.md`・`detect.sh` は「触らない」制約の下にありながら禁止語を含んでいた。
- pattern を広げて測り直したところ、Targets に無い file が**4つ**出た ──
  `fleet_survey.py:136`、`shape_gate.py:185`、`detectors.md:13`、そして
  `repo-shape.md:11`(保持する1〜88行の中にある2つ目の `four-role` 言及。草稿は85行目しか見ていなかった)。

制約を「動作するコードは変えない。移設で行き先が変わった名前を指す comment / docstring / prose の
1行書き換えだけは許す」に狭め、4 file を Targets に足した。
除外は2行だけで、行番号ではなく**逐語**で名指す(行番号はこの Phase の編集で動く)。
除外が古くなったら検算自体が落ちるよう、allow 行が消えていたら赤にする検査も入れた:

- `shape_gate.py` の docstring ── 「rulings の規則をここに restate するな」という禁止の**理由**。消すと根拠が消える。
- `repo-rulings.md:17` ── owner の裁定行。rika-chan の8番 step が定める行き先そのもので、消さない。

`_dev/` の除外は「生きた面」の定義として Global Constraint に格上げした(append-only の凍結台帳)。

### 6. 動く定数と、弱い検算

`REPOSHAPE-TRIMMED` は `-lt 90` という branch 次第で動く定数で、
無関係な削除で偽の緑、無害な追記で偽の赤になった。
Phase 0 が「88行目までに Phase 2 の編集2箇所を当てた姿」の sha256 を `reposhapebody` として固定し、
Phase 2 は trim 後の file 全体をそれと照合する ── 1 byte 単位で判定する `REPOSHAPE-EXACT` に置き換えた。

同様に、`TRIGGER-PRESENT`(`grep -q 'doc-ops'`)を引き金1行の `grep -qxF` に、
`SYMLINK-OK`(directory が在れば通る)を `resolve()` の一致に、
`REGISTRY-OK`(section 見出しだけ)を `tomllib` で `source` と `targets` を読む形に、
`LEDGER-OK`(schema だけ)を「新 unit が six governance roles を名指し、
新 relation が `supersedes d-ah-20260918-004` であること」に、
`OBSERVED`(非空なら通る)を「2つの見出しが在り、observation 2 が
`run the doc-ops skill first` を含むこと」に締めた。
`EXTRACTS-PRESENT`(存在するだけ)は、抽出2 file を元の節と行単位で突き合わせる
`EXTRACTS-VERBATIM` にした。
grok-ops / herdr-ops の tree hash は内容だけを digest していて rename と空 file の追加が見えなかったので、
path を digest に含めた(Phase 0 と Phase 5 で同じ関数)。
`NO-ROLE-NAMES` から外していた `decisions` は、引き金1行が単数形 `a decision has been reached` しか
含まないことを `grep -qxF` で確かめたうえで、役名の検査に戻した。

### 7. done_criteria の2例が観測されていなかった

- 例1「新規決定を1つ作って **skill を使うと** unit記録が1ファイル落ち、todo の完了行が片づく」──
  草稿は記録を手で書き、「片づく TODO 行が無ければ無いと観測する」と逃げていた。
  `docs/TODO.md` にこの作業の行が無いことは確認済みだったので、
  Phase 0 がその1行を Active に置き(hash を `todoline` として基線に入れ)、
  Phase 5 は install 済みの doc-ops を**実際に走らせて**記録し、その行が消えたことを機械で見る。
- 例2「最初の**一手**で拒まれる」── 草稿は hook の matcher を `Bash` にしていたので、
  最初の一手が Read なら素通りした。matcher を `*` にした。

また `confirmation` は循環していた(Phase 5 の Validation の出力を、その Validation が読む record に書く)。
`confirmation` は Phase 0〜4 の label だけを載せ、Phase 5 自身の結果は載せないことにした。
unit / relation の必須 field `provenance`(`model=` を含むこと)が両方とも抜けていた ──
`new_decision.py` は record を検証してから file を作るので、これは必ず弾かれていた。

### 引用(citation 座席)

3件とも成立していた。

- `shape_guard.py:35-36` は `GATE_DIR` と `sys.path.insert` で、`shape_gate` の import は90行目。両方を引くようにした。
- `render_harness.py:149` は生成物の comment 行で、`CLAUDE.md` を読むのは150行目、しかも `rstrip()` している。
  「逐語で埋め込む」を「末尾空白だけ `rstrip()` して埋め込む」に直し、`render_global()` の 147-152 を引くようにした。
- `skill-shape.md:15` の引用に私が入れた `[in a skill]` の挿入を落とした(原文に無い)。

計画自身の Phase 0 block を実際に走らせて出た欠陥も2件、この round で直している ──
`:!` pathspec magic が無いこと、`repo-shape.md:11` の2つ目の `four-role`。

## round 2

```
seats-rounds doc-ops-skill-b5d9c531 round 2: 28 findings (coldread=3, assumption=5, attacker=14, citation=6), 28 without disposition — NOT ZERO. DO NOT STOP
```

28件すべてを一次ソースで検算し、28件すべてを folded。refuted は0件。
round 1 が直した箇所の**直し方**が甘かった、という種類の指摘が多い。

### 1. `grep -qxF` に `-` で始まる pattern を渡していた

`TRIGGER-EXACT` は引き金1行を `grep -qxF '- When a decision has been reached, ...'` で照合していた。
pattern が `-` で始まるので option として読まれる。この環境の `grep` は shell 関数越しの
**ugrep 7.8.4** で、実測は `ugrep: invalid option - When a decision...` + exit 2 ──
行が在っても必ず落ちる検算だった。`-e` を付けて解決(GNU / BSD / ugrep のどれでも同じに効く)。

### 2. tree hash が filesystem を歩いていた

`rglob("*")` は `.gitignore` 済みの残骸まで digest していた。実測で `skills/herdr-ops` は
filesystem 上 43 file、git が見せるのは 20 file ── 差の23はすべて `__pycache__` / `.pytest_cache` で、
別 session が test を走らせるだけで out_of_scope の検算が偽の赤になる。
列挙を `git ls-files --cached --others --exclude-standard` に変えた(追跡済みに加えて
未 commit の実 file も入り、無視対象だけが外れる)。Phase 0 と Phase 5 で同一の関数。

### 3. 新しい record を mtime で特定していた

`max(units, key=mtime)` は checkout が時刻を保存すると古い file を指す。
Phase 0 が `_dev/plan/doc-ops-skill.baseline.records.txt`(`units/` `relations/` `skills/` の
名前一覧)を書き、Phase 5 はその**差集合**で新規を特定する形にした。
field の検査も `"six governance roles" in 全文` から `question` field の中身へ、
`supersedes` と `d-ah-20260918-004` の照合も `type` / `object` / `subject` の field 単位へ締めた。

### 4. `hooks:` block を部分文字列の有無で見ていた

`("hooks:", ev, 'matcher: "*"', cmd, "once: true")` が全部在っても、
それらが同じ1つの hook に属することは示せない。計画は block を逐語で固定しているので、
frontmatter から `hooks:` の行〜次の桁0 key 行の手前までを切り出して**1字単位**で照合する形にした。

### 5. 「doc-ops を使った」ことを誰も観測していなかった

observation 1 は unit / relation / TODO 差分を貼るだけで、手で書いても同じものが出る。
Phase 4 の `mark_ran.py` が hook から落とす marker file の path を観測1に必須の行として足し、
Validation がその file の実在を見る。観測2の拒否文字列も、file 全体ではなく
**observation 2 の本文の中**でだけ探すようにした(見出しで切ってから検索する)。
observation 1 の本文も、40字あれば通る判定から、marker / unit / relation / TODO 削除行の
4つを正規表現で名指す判定に替えた。

### 6. `SKILLS-PLUS-ONE` は一度落ちると二度と緑にならなかった

「基線を実測値に直してから再走する」と書いてあったが、実測値に直した瞬間に検査は
「その値+1」を要求し、doc-ops はもう数えられている。件数をやめ、
`registry.toml` の skill **名の集合**と基線の集合の差が `{doc-ops}` ちょうどであることを見る形にした。
基線 file は書き換えない ── 基線を後から動かすと、それを読む他の Phase の判定が同時に緩む。

### 7. Phase 2 の除外が、自分で書いた制約と矛盾していた

Global Constraints は「例外は2つだけ(hook 行と `_dev/`)」と書きながら、
Phase 2 は `shape_gate.py` の docstring と `repo-rulings.md:17` を allow していた。
`shape_gate.py` の方は**除外をやめて書き換える** ── 6役の列挙と `check_six_roles` を落として
「governance-record rules belong to the doc-ops skill」にすれば、
「ここに規則を restate するな」という禁止の理由は残ったまま語が消える。
`repo-rulings.md:17` は owner 自身が書いた裁定行なので残し、例外を3つとして数え上げ、
その1つとして Global Constraints に書いた(裁定の中身は directory の改名可否 ──
tree の形の話で、rika-chan に残る reposhape の持ち分)。

### 8. Phase 0 の細部

`docs/TODO.md` と計画 file 自身が Targets に無いのに Phase 0 が両方を触っていた。
「作業木が空であることを目で確かめる」step が TODO 行を置いた**後**にあった(必ず汚れている)。
基線の sha256 行は 64字であることしか見ておらず、hex かどうかも、名指した file から
引き直した値と一致するかも見ていなかった。TODO 行は file のどこかに在れば通り、
Acceptance が言う「Active 節の中」を見ていなかった。
Phase 0 の Validation 全体が `&&` 連鎖で、前段が落ちても後段の heredoc が走り、
最後の exit code だけが残っていた ── 5つの検査を1つの python process にまとめ、
落ちた検査を stderr に名指して exit 1 する形にした。

### 引用(citation 座席)

6件とも成立していた。

- unit の必須 field に `confirmation` が抜けていた。`VERSIONED_UNIT_FIELDS = (("confirmation", "20260731"),)`
  (`check_decision_records.py:54`)で、`required_unit_fields()`(`:318-324`)が id の日付 >= 20260731 で足す。
  今日の日付の unit なので必ず要る。
- said#6 の逐語に全角空白が入っていた(`。　私が`)。
- `shape_gate.py:285` と `repo-rulings.md:17` を「」で括って日本語で引いていたが、
  原文は英語で、その日本語は私の paraphrase だった。原文を英語のまま引くようにした
  (`shape_gate.py` の方はそもそも引用ごと消えて、書き換えの before / after になった)。
- `tests/test_harnessctl.py:53` を「`harness/global/CLAUDE.md` の存在を見る test」として引いていたが、
  そこは仮 repo を組み立てる fixture の dict の key で、検査ではない。存在を主張しているのは
  `tests/test_write_guards.py:92` の `assertTrue(target.is_file(), ...)` だけ。
- `doc-sync.md` の直し先を「9箇所」と数えていたが、実測は **10行・11置換**(3行目に2つ当たる)。
  全体も「17箇所」→ 実測の数え直しで **22行・24置換**。以後は「行」と「置換」を分けて数える。

### 直した block を走らせて出た欠陥(この round で一緒に直した)

- `NO-LIVE-OLD-PATH` の `grep -v '^\./docs/decisions/units/'` 系の除外が1つも効いていなかった ──
  ugrep は `-r` の出力 prefix から `./` を落とすので、`^\./` は決して当たらない。
  凍結記録が全部 live として数えられ、この検算は0にならなかった。
  grep をやめ、`git ls-files` から走査対象を取り、除外を prefix の完全一致で行う python に替えた。
- 書き直した walker を今の作業木で走らせたら、Targets に無い file が2つ出た ──
  `skills/rika-chan/reference/runtime.md:21` と `docs/STATUS.md:5`。
  どちらも `harness/global/reference/doc-governance-detail.md` を指していて、
  移設後は宙吊りになる。両方を Phase 5 の Targets に足した(path だけ直す)。
  出た11箇所の全部が計画のどこかで直ることを確かめてある。
- 同じ walker が `skills/rika-chan/reference/repo-docs.md` を見落とした ──
  この file は今この作業木で**未追跡**で、`git ls-files` 単独では出ない。
  列挙を `--cached --others --exclude-standard` に変えて拾えるようにした(tree hash も同じ形に揃えた)。

計画の埋め込み python 17 block を `ast.parse` で構文検査し、17/17 通ることを確かめている。

## round 3

```
seats-rounds doc-ops-skill-b5d9c531 round 3: 35 findings (coldread=6, assumption=7, attacker=21, citation=1), 35 without disposition — NOT ZERO. DO NOT STOP
```

34件 folded、1件 refuted。

### 0. owner に返した1件 ── `hooks:` は skillctl を直しても通らなかった

round 1 で「`ALLOWED_FRONTMATTER_KEYS` に `hooks` を足せば Phase 4 が通る」と結論したが、
座席が Phase 4 を突いたので `skillctl.py` を読み直したところ、検査が**2つ**あった。
`skillctl.py:190-202` は `~/.codex/skills/.system/skill-creator/scripts/quick_validate.py` を
`/usr/bin/python3` で呼び、非0なら error に積む。その validator の `allowed_properties`
(`quick_validate.py:39`)にも `hooks` は無い。実測:

```
$ /usr/bin/python3 ~/.codex/skills/.system/skill-creator/scripts/quick_validate.py <hooks: を持つ skill>
Unexpected key(s) in SKILL.md frontmatter: hooks. Allowed properties are: allowed-tools, description, license, metadata, name
exit=1
```

repo の外の vendored script を書き換えるか、repo 内で苦情を絞るか、hook を skill の外に出すか ──
3案とも生き残るが、どれを選ぶかで Phase 1・2・4 が変わる。owner に返し、
**「skillctl 側で握りつぶす」**を選んでもらった。Phase 1 は helper 1つと test 3件になった
(許可 key の苦情だけ落とす / 許可外の key は今までどおり弾く / validator の別の苦情は今までどおり出る)。
残り2案は「採らなかった案」に理由付きで載せた。

### 1. 全 Phase の Validation が、前段の失敗を飲んでいた

round 2 で Phase 0 だけ直したが、Phase 1〜5 は `&&` 連鎖のままだった ──
最後の command が通れば block 全体が exit 0 で、label が1つ足りないことを人間が数える形。
5 Phase とも、label ごとに自分の失敗を持つ1つの python process に書き直した。

さらに、書き直した Phase 0 を実際に走らせて欠陥が1つ出た ──
`bad` を全検査で共有していたので、無関係な `CLEAN` の失敗だけで `BASELINE-OK` が出なくなっていた。
`label()` decorator を入れて検査ごとに独立させた。

### 2. Phase 0 の前提が、自分の制約と両立しなかった

「`git status --short` が1行も出ないこと」と書いていたが、この計画 file 自身が
Phase 0 の commit まで未 commit(Commit 節)なので、この gate は原理的に通らなかった。
許すのはその1 path だけとし、目で読む step を機械判定(`PRECONDITION-CLEAN`)に替えた。

### 3. 基線の値が、一度も引き直されていなかった

`[0-9a-f]{64}` に当たるかと `isdigit()` しか見ておらず、でっち上げた hash が通った。
12 key を全部その場で再計算して突き合わせる形にし、`records.txt` も
現在の一覧との**完全一致**にした(prefix と sort 順だけの検査は、古い一覧を通した)。

### 4. 逐語の除外が「その行ぜんぶ」を免除していた

`RIKA-CLEAN` と `DOCOPS-SELF-CONTAINED` の両方。許した文字列が在れば行ごと通るので、
同じ行に禁止語を書き足せば素通りした。許した部分を**取り除いた残り**をもう一度かける形にした。

### 5. 正規表現の細かい穴

`NO-ROLE-NAMES` は大小を区別していて `Decisions` を見逃した。
`NO-RIKA-MENTION` の `rika.chan` は `.` を escape しておらず `rikaXchan` にも当たった。

### 6. Phase 4 が、自分で仕様を書いた `--self-test` を信じていた

`print("ok")` だけの stub で通る。Validation 自身が JSON を流し込み、
marker 無しで exit 2 / mark 後に exit 0 / 別 session では exit 2 / 二度目の mark も exit 0 /
session を名指さない stdin では exit 2 の5点を直接見る `MECHANISM-OBSERVED` に替えた。

### 7. 観測がまだ「この作業のもの」に結びついていなかった

- marker は存在すれば通った ── 古い session の残骸でも通る。
  Phase 4 の成果物より新しく、新 unit と同じか古いという**窓**に入ることを要求した。
- 観測1が名指す unit / relation は、存在すれば通った ── 古い record を貼れた。
  `LEDGER-GREW` が差集合で特定した**その**record と一致することを要求した。
- `confirmation` は非空なら通った ── Phase 0〜4 の label 12個を名指すことを要求し、
  この Phase 自身の label(`NO-LIVE-OLD-PATH` 等)が書いてあったら循環として赤にする。
- outcome の例「rikachan を走らせても6役の話が1行も出ない」を誰も観測していなかった
  (Phase 2 は file の中身を見るだけで、走行の**返り**は見ていない)。**observation 3** を足した。
- 観測2は貼り付け text だけだった。`doc_ops_gate.py` が拒否のたびに
  `~/.local/state/agent-harness/doc-ops/refusals.log` へ1行追記し、
  Validation はその log に Phase 4 の成果物より新しい entry が在ることを併せて見る。

### 8. 回復手順が、存在しない command と前方依存を指していた

- `skillctl uninstall` は無い(`skillctl.py:621-656` の parser は
  `inventory / validate / install / audit / rollback / adopt / adopt-state / doctor`)。
  戻し方は `rollback <transaction_id>`、id は `audit doc-ops --json` で引く。
- 「symlink を先に消してから `install --replace`」は、skillctl の transaction が
  上書き前の姿を退避できなくなり、`rollback` で戻せなくなる。消さずに `--replace` を走らせる。
- Phase 4 の回復手順が「Phase 5 の decisions unit に1行残す」と書いていた ──
  0→1→2→3→4→5 の直列に対する前方依存。記録先を `observed.md` に替えた。
- Phase 5 の回復手順が「`FROZEN` に1行足す」と書いていた ── その編集先はこの計画 file で、
  同じ Phase が `_dev/plan/` を「書き換えない」と宣言している。**止めて owner に返す**に替えた。
- description を詰める回復手順は `SKILLMD-OK` の逐語照合と矛盾していた
  (実測: この description は 259字、上限は `quick_validate.py:87` の 1024字なので、詰める場面が無い)。
- `$HOME` を絶対 path に替える回復手順は `HOOKS-DECLARED` の逐語照合と矛盾していた。
  block と `want` を同じ commit で替える、と明示した。

### 9. `LEDGER-GREW` の「基線+1」が、別 session の1件で偽の赤になった

件数の等値をやめ、**中身**で名指す ── `question` が six governance roles を述べる新 unit が1件、
`object` が `d-ah-20260918-004` の新 relation が1件。それ以外の新規 record は
note として stderr に出すが赤にはしない。消えた record が在ることだけは赤のまま(append-only)。

### 10. 引用(citation 座席)

1件、成立。「`harness/global/CLAUDE.md` の中身を読む test はこの repo に無い」と書いていたが、
`tests/test_render_harness.py:76-81` の `test_global_contains_only_exact_claude_guidance` が
`CLAUDE_GLOBAL.read_text().strip()` を `render_global()` の出力に `assertIn` している。
つまり Phase 3 は編集後に必ず再 render しないと落ちる ── Validation にこの module を名指しで足した(`RENDER-TESTS-OK`)。

### refuted 1件 ── 役名そのものを禁止語にする案

r3-coldread-0 は「`TODO` `STATUS` `decisions` `archive` `knowledge` `rulings` を
Phase 2 の禁止 pattern に足さないと constraint を担保していない」と言う。足すと frame が2つ壊れる。

- constraint「reposhape は tree の形の仕事として rikachan に残る」──
  `repo-shape.md:41` の `exactly one governance dir holding STATUS.md / TODO.md / decisions/ / archive/`
  は tree 形の schema そのもの。`shape_gate.py:177` の `OWNED_NAMES`、
  `fleet_survey.py:147-148` の存在検知も、役名を**file 名**として使っている。
- out_of_scope「6役の中身の作り直しもしない ── 置き場所を動かすだけ」──
  `supersession.md:15`(decisions entry は削除対象にしない)、`skill-shape.md:27`(provenance WHY は decisions に住む)、
  rika-chan 自身の8番 step(owner 裁定を `reference/repo-rulings.md` へ)は、
  どれも rika-chan 自身の仕事の規則。

実測: Phase 1 が3 file を持ち出し Phase 2 の削除を当てたあと、rika-chan の生きた面に残る役名の言及は**46行**で、
その全部が上の2類のどちらか。境界を Phase 2 の Validation 直後に明記し、
`repo-rulings.md:17` の除外もその境界の帰結として書き直した(その行だけの特例ではない ──
同じ file の `:23` `:39` `:41` も owner 裁定で役名を名前として使っている。`:17` だけが
禁止語 `four-role` を含むのは、その裁定が「四役 directory」という**名前**について述べているから)。

### 書き直した block を実際に走らせて出た欠陥(この round で一緒に直した)

Phase 0 の基線 writer と Validation を、基線 file だけ scratchpad に向けて現物に対して走らせた:

- `BASELINE-OK` が `CLEAN` の失敗に巻き込まれて出なかった(上の 1.)。
- **`docs/TODO.md` に `## Active` は無い** ── 見出しは `# Active` / `# Deferred` の単一 `#`(実測)。
  節の切り出しが空振りしていた。加えて既存の行は全部 `- P<n>: ` で始まるので、
  置く行を `- P1: Move the six governance roles ...` に替えた(`todoline` hash と Phase 5 の diff anchor も同時に)。
- 12 key の引き直しと `records.txt` の一致は緑(`units 340` / `relations 85` / `records 438行`)、
  `scripts/check.py` も緑。`CLEAN` は赤 ── owner が 119 path を未 commit のままなので、これは Phase 0 の前提そのもの。

計画の埋め込み python 8 block を `ast.parse` で構文検査し、8/8 通ることを確かめている(Phase ごとに1 block へ統合したので数が減った)。

## round 4

```
seats-rounds doc-ops-skill-b5d9c531 round 4: 17 findings (coldread=3, assumption=2, attacker=10, citation=2), 17 without disposition — NOT ZERO. DO NOT STOP
```

17件すべて folded、refuted 0。35 → 17 に落ちた。owner に返す設計分岐はこの round には無い。

### 1. Phase 1 が、自分で禁じた行を要求していた

`SKILLMD-OK` が hot path の5手目 `Mark the run` を要求していたが、496行目は同じ行を
「Phase 4 が足す(Phase 1 では書かない)」と決めている ── 正しく実行された Phase 1 が必ず落ちる。
Phase 1 は4手だけを要求し、`Mark the run` が**既に在ったら赤**にする形に替えた。
足されたことは Phase 4 の新 label `HOTPATH-MARK` が見る(Phase 4 の出力は4語 → 5語)。

### 2. global CLAUDE.md の「引き金1行だけ」を、誰も見ていなかった

`GLOBAL-SHAPE-OK` は `## ` 見出しを2つ、先頭 `- ` を3つ数えるだけだった ──
節の中に散文を足しても、別の見出し階層を足しても通る。done_criteria は
「language 規則と引き金1行だけ」と言っているので、数えるのをやめて**file 全体を組み立て直して
1 byte 照合**する形にした(不一致は unified diff で出る)。
頭(`## Language policy` より上)を固定するために Phase 0 の基線に key を1つ足した
── `globalhead`。基線は 12 key → **13 key**。

現物で dry-run: 基線の `langpolicy` は round 3 で測った `38d323c6…` と同じ値、
`globalhead` は `f0eb1227…`、組み立て直した post-edit file は 455 byte(基線 1454 から縮む)、
末尾に1 bullet 足した偽物は検出される ── 4点とも期待どおり。

### 3. 「この作業のもの」の結び付けが、まだ緩かった3箇所

- **新 unit の特定**が `question` に `six governance roles` が在るかどうかだった。
  逐語一致(`QUESTION` 定数)に替え、さらに `choice` が `doc-ops` を名指すことを要求した
  ── 同じ問いに別の答えを書いた unit と取り違えない。
  併せて問い自体を `Where do …` → **`Where should the six governance roles live, now that
  rika-chan carries them and global CLAUDE.md defines them?`** に替え、
  `now that` 以下は決定**前**の現状であって決定内容ではない、と plan に明記した。
- **marker** が任意の path でよかった。`~/.local/state/agent-harness/doc-ops/<session>.ran`
  の形に限り、その stem を session id として `state` に置いて観測3が使う。
- **`confirmation`** が12 label しか見ていなかったのに、1260行目は「全部」と書いていた。
  重複を畳んだ **33個すべて**を要求する形にし、照合を部分文字列から token
  (`[A-Z][A-Z0-9-]+`)に替えた ── `CHECK-OK` は `FINAL-CHECK-OK` の部分文字列で、`in` では区別できない。
  そのために Phase 5 の最後の label を `CHECK-OK` → **`FINAL-CHECK-OK`** に改名した
  (Phase 0 の `CHECK-OK` は `confirmation` で必須、Phase 5 の label は循環禁止 ──
  同じ名前だと「必須かつ禁止」になる)。

### 4. 観測2・3が、mtime と字数で判定されていた

- 観測2は `refusals.log` の **mtime** しか見ていなかった ── 空の log でも `touch` でも通る。
  log の行を `<ISO8601 UTC> session=<id> tool=<name|-> seq=<n>` の field 付きに定め(Phase 4)、
  観測2に `- session: <id>` 行を足して、その session の entry を parse する形にした:
  (a) その session の行が在る、(b) うち1つ以上が Phase 4 の成果物より新しい、(c) その中に `seq=1` が在る、
  (d) その session に marker が**無い**。`seq=1` が「**最初の**一手で拒まれた」の実体で、
  `once: true` が効いていれば gate はその session で1度しか走らない。
- 観測3は本文が **80字以上**なら通った ── 任意の80字が通る。字数を捨て、
  空でないことと6役語が無いことに加えて、**観測1の marker が名指す session** について
  marker が在り(doc-ops を通した)、`refusals.log` にその session の entry が1つも無い
  (一度も拒まれていない)ことを見る形にした。
  貼られた text が走行の全文かどうかは機械では決まらない ── その境界も plan に明記した。

### 5. 走査・probe の穴

- `NO-LIVE-OLD-PATH` が `.md .py .toml .sh` だけを読んでいた。Acceptance は
  「git が見せる file の中に0」と言っているので拡張子の絞りを外し、binary は decode で落とす。
- `MECHANISM-OBSERVED` が session 無し stdin を `mark_ran.py` にしか当てていなかった
  ── gate が素通りさせないことは示せていない。gate 側にも当てて exit 2 を要求(5点 → 6点)。
- 正規表現 `[Ss]ix.role` / `[Ff]our.role` の未 escape の `.`。座席が `sixXrole` で実測して
  偽赤を示した。**2箇所とも**(Phase 2 の `RIKA-CLEAN` と Phase 5 の観測3)`[-\s]` に替えた。

### 6. Phase 境界と回復手順

- Phase 4 の回復手順が `_dev/plan/doc-ops-skill.observed.md` に書けと言うのに、
  その path は Phase 5 の Targets にしか無かった(各 Phase は自分の Targets しか stage しない)。
  Phase 4 の Targets に create/modify として足した。
- `skillctl.py audit doc-ops --json` から transaction id は引けない ──
  行は `target` / `name` / `status` の3 field だけ(`skillctl.py:533-551`、実測)。
  id は `install` 自身の最終行 `transaction=<id>`(`skillctl.py:683-684`)。
  控え損ねた場合の引き方(`~/.local/state/agent-harness/transactions/*/manifest.json` のうち
  `operation=install` / `status=committed` / `actions[].dest` が `/doc-ops` で終わる最新の1件)も書いた。

### 7. 引用(citation 座席) ── 2件とも成立

実測して3箇所直した:

- `quick_validate.py:39` は**空行**で、`allowed_properties` は `:40`。
- `skillctl.py:190-202` は `errors.append` を含まない。validator 呼び出し全体は `:190-203`。
- 引用した call site は `:200-202` ではなく **`:201-203`**(`:200` は前の呼び出しの閉じ括弧)。

### この round で走らせた検算

- 計画の埋め込み `PY` heredoc **9件を `ast.parse`**、9/9 通過(`want_labels` の字下げが1段浅く
  落ちたのをここで拾って直した)。fence 46(偶数)、1635行。
- 現物に対して Phase 3 の新しい組み立て直しを dry-run(上の 2.)。
- token 照合と `refusals.log` parser を単体で走らせ、`FINAL-CHECK-OK` から `CHECK-OK` を
  拾わないこと、`BYTE-IDENTICAL-4` が1 token になること、壊れた行と空行が弾かれること、
  `Z` 付きと `+00:00` の両方が読めることを確かめた。

## round 5

```
seats-rounds doc-ops-skill-b5d9c531 round 5: 17 findings (coldread=3, assumption=5, attacker=8, citation=1), 17 without disposition — NOT ZERO. DO NOT STOP
```

17件すべて folded、refuted 0。件数は 17 で横ばいだが、内訳が変わった ──
round 4 までの「検査が緩い」から、**「計画が自分の規則を破らせる」**へ移った。

### 1. 回復手順が、executor に計画 file を書き換えさせていた(4件)

assumption 座席が4箇所を同じ形で突いた。Phase 1 の description、Phase 2 の未知 file、
Phase 4 の `$HOME` path、Phase 5 の未知 file ── どれも「Targets に足す」「逐語固定の文言を
`want` と一緒に書き換える」と言うが、その編集先は**この計画 file**で、Phase 0 の Targets にしか無い。
「各 Phase は自分の Targets だけを commit する」と両立しない。

Global Constraints に**道を2本**足して、4箇所ともそこへ寄せた:

1. **Targets の外の path を1つ足して commit してよい**のは、その Phase の「When it does not work」が
   その path の**見つけ方**(どの label の stderr が出したか)を名指しているときだけ。足す側は
   `_dev/plan/doc-ops-skill.observed.md` に `phase <n>: added <path> (found by <label>)` を1行書き、
   その path と `observed.md` を同じ commit に入れる ── Targets を広げる唯一の道で、広げた事実は file に残る。
2. **逐語で固定した文言**(doc-ops の `description`、両 SKILL.md の `hooks:` block、global の引き金1行、
   Phase 5 の `QUESTION`)を変える必要が出たら、それは計画の穴 ── **止めて owner に返す**。
   片方だけ変えれば必ず赤、両方変えれば計画が自分を検証できなくなる。

`observed.md` は Phase 1・2・4・5 の Targets に載った。Phase 5 のそれは `create` → **`create/modify`**
になり(Phase 1・2・4 が先に作っている場合がある)、「上書きせず末尾に追記」と Interfaces にも書いた。

### 2. Phase 5 の22行・25置換を、誰も逐語で見ていなかった ── `SUBS-EXACT`

`NO-LIVE-OLD-PATH` は「旧 path が無い」しか見ない。規則・閾値・手順・判定の文言を書き換えても、
旧 path さえ消えていれば緑だった ── out_of_scope「置き場所を動かすだけ」が担保されていない。

手順1を**表**に書き直した。`SUBS`(path / 旧 / 新 / 回数)は Validation block の1箇所にだけ在り、
手順1はそれを写した `_dev/plan/doc-ops-skill.subs.py` を当てる。`SUBS-EXACT` が見るのは4点:

- `git show HEAD:<path>` に表を当てた結果が、いまの作業木と **1 byte 違わない**こと。
- 表の形が計画の固定値(**21 entry・25置換・10 file**)と一致すること、`OLDP` が `OLD` と同じであること。
- 写した `subs.py` が block の表と一致すること。
- 表にも `observed.md` の `phase 5: added …` 行にも無い file が、この Phase で書き換わっていないこと。

`docs/STATUS.md` だけは手順3で1段落追記するので byte 固定できない ── path が直っていることと
「HEAD の text + 追記」の形であることの2点で見る。

**表を組んで実測したら、計画の数え落としが1つ出た** ── doc-sync.md は11置換ではなく**12置換**。
`reference/detectors.md` は38行目だけでなく45行目にも在る。合計も 24 → **25置換**(22行・10 file)に直した。
表を現物(Phase 1 後の姿を組み立てたもの)に当てて、21 entry すべての出現回数が表と一致すること、
当てたあとの doc-ops/reference に `harness/global/reference`・`global CLAUDE.md`・
(共有検出表以外の)`rika-chan` が1行も残らないことを確かめている。

### 3. Phase 2 の「code は触らない」を、誰も見ていなかった ── `CODE-UNCHANGED`

Global Constraints は `detector_rules.py`・`shape_gate.py`(と `fleet_survey.py`)について
「動作するコードは変えない、comment と docstring の1行書き換えだけ」と言うが、Phase 2 の検査は
語彙走査と test だけ ── test が通る code 変更は素通りする。

docstring を落とした **AST** を `git show HEAD:<path>` と作業木で比べる形にした。
comment は AST に載らないので、comment 編集は不可視、code 編集は(test が通っても)可視。
`shape_gate.py` で実測: docstring 編集=不可視、comment 編集=不可視、`OWNED_NAMES` 編集=可視。
Phase 2 の出力は5語 → **6語**。

### 4. 検査の走る範囲

- `EXTRACTS-VERBATIM` が、抽出に使ったのと**同じ**行番号定数で照合していた ── 見出しがずれたら
  「ずれた範囲で作り、ずれた範囲と比べて」通る。境界を見出しから導き、`sed` が切る範囲と
  一致することを併せて見る形にした。実測: repo-shape.md 89-155、repo-docs.md 5-13、どちらも一致。
- `SKILLMD-OK` の4手と Read next、`HOTPATH-MARK` の5手目が、**file 全体**を探していた ──
  別の見出しの下に置いても通る。`section()` で節を切り出してから探す形にした。
- `RIKA-CLEAN` が拡張子で絞っていた。座席が `skills/rika-chan/agents/openai.yaml` を名指した(実測)。
  Phase 5 と同じく絞りを外した。
- `DOCOPS-SELF-CONTAINED` が `iterdir` で、入れ子の file を見ていなかった。`rglob` に。
- 観測3の pattern に `list_six_role_targets` が無かった(Phase 2 は禁止語に数えている)。

### 5. 観測の結び付け、残りの2つ

- `MECHANISM-OBSERVED` が exit code しか見ておらず、**Phase 5 が全面的に依存する log の形**を
  見ていなかった ── log を書かない gate も、field 名の違う gate も、この Phase を抜けていた。
  probe が作った log を読んで、全行が `<ISO8601 UTC> session=<id> tool=<name|-> seq=<n>` に当たること、
  拒まれた2 session がそれぞれ `seq=['1']`(seq は session ごとに数える)であること、
  時刻が全部 ISO 8601 として読めることを見る形にした。
  gate の仕様にも「session を名指さない stdin では log に書かない」を明記 ── 帰属先の無い行が `seq` を狂わせる。
- 新 relation を `object` で特定していたので、同じ object を継ぐ relation を別 session が足すと
  2件になって**偽赤**になった。`subject` が新 unit であることを主にした。
- marker の窓が「unit より300秒まで新しくてよい」なのに Acceptance は「同じか古い」と書いていた。
  **60秒**に詰めて両方を揃えた。0 にしないのは、marker を落とすのが PostToolUse hook で、
  unit を書いたその tool 呼び出しの**あと**に発火しうるため(分単位で新しければ、記録を手で書いてから
  doc-ops を通した順序なので赤)。

### 6. 引用(citation 座席) ── 1件、成立

`transaction=<id>` を出すのは `skillctl.py:683-684` ではない。実測: `:683-689` は
`manager.install(...)` の呼び出しそのもので、印字は **`:691-692`**(`if txid:` と `print`)。

### この round で走らせた検算

- 埋め込み `PY` heredoc **10件を `ast.parse`**、10/10 通過。fence 48(偶数)、1868行。
- `SUBS` 表を現物に当てて 21 entry の出現回数を照合(2. のとおり)。
- `CODE-UNCHANGED` の AST 比較を `shape_gate.py` で4通り実測(3. のとおり)。
- 見出しからの境界導出を両 source file で実測(4. のとおり)。

## round 6

```
seats-rounds doc-ops-skill-b5d9c531 round 6: 23 findings (coldread=1, assumption=8, attacker=11, citation=3), 23 without disposition — NOT ZERO. DO NOT STOP
```

23件すべて folded、refuted 0。**うち6件は round 5 で自分が入れた block の欠陥**で、
残りも「検査の当たり方」と「数の食い違い」に寄った ── 構造の指摘は round 5 で一巡した形。

### 1. round 5 で足した手順が、そのままでは走らなかった(4件)

assumption 座席が Phase 5 の手順1の snippet を4通りに突いた。全部成立:

- 4-tuple の表から**3値で unpack**していた(`ValueError`)。
- 各 entry を「ちょうど1回」と数えていたが、表には `n=2`・`n=3` の entry がある。
- `replace(old, new, **1**)` で、`n=2`・`n=3` の entry が1件しか置き換わらない。
- 「`SUBS` 表をそのまま写す」と書いたが、表は `OLDP`・`NEWP`・`DS`・`SR`・`SC`・`DG`・`WK` を
  list の外で定義している ── list literal だけ写した `subs.py` は `NameError` で読めない。

4値で unpack し、**書く前に全 entry を自分の `n` と照合**し(1件でも合わなければ1 byte も書かない)、
`replace` の回数を指定しない形に直した。写す範囲も「`OLDP =` の行から `SUBS` の閉じ `]` まで」と明記。
`str.replace` が置換後の text を読み直さないので、新文字列が旧文字列を含む entry
(`reference/detectors.md` → `skills/rika-chan/reference/detectors.md`)でも二重に当たらない ── 実測。

### 2. 数の食い違い(3件)

- `confirmation` の「Phase 0〜4 の label 全部」が **33個**のままだった ── round 5 で足した
  `CODE-UNCHANGED` が落ちている。**34個**に直した(prose・`want_labels`・Acceptance の3箇所)。
- Phase 5 の Acceptance に `22行・24置換` が残っていた(表が 25 に上げたあと)。
- Phase 0 の Acceptance が「13 key をちょうど1行ずつ」と書いていたが、`sha256` は4行の第1 field。
  「**13行**(sha256 4 + bytes 1 + 2 field 8)」に直した。

### 3. 時刻が aware と naive で衝突していた

Phase 4 は `fromisoformat` が通れば緑だったので、tz 無しや `+05:00` を通す。
Phase 5 はそれを **aware な UTC cutoff** と比べるので、通った瞬間 `TypeError` で
`OBSERVED` が落ちる。log の時刻を `<YYYY-MM-DDThh:mm:ssZ>` に固定し、
両 Phase とも正規表現で `Z` を要求、Phase 4 は `utcoffset()==0` も見る。
実測: `Z` と小数秒 `Z` は通り、`+05:00` と tz 無しは弾かれる。

### 4. 正規表現 ── 2つの scope に2つの pattern

座席が `Six Role` / `six  role` / `SIX-ROLE` / `six-role` を走らせて `False False False True` を出した。
直し方は scope で分けた:

- **Phase 2(file の面)** は Global Constraints が数え上げた語彙のまま、当たり方だけ直す ──
  大小を問わず、区切りは1つ以上の `-` か空白。実測: 生きた面の hit は **32 → 32**、新規捕捉0。
- **観測3(走行が喋ったこと)** は広げる ── outcome の例は「6役の話が1行も出ない」で、
  `six governance roles` と言えばそれは6役の話。`(?:six|four)[-\s]+(?:governance[-\s]+)?roles?` に。

広い方を Phase 2 に使うと `repo-shape.md:40`(「三つの repo は四役を `_dev/` に置く」という
tree 形の doctrine)と `repo-rulings.md:8`(owner 裁定)を新たに捕まえる ── round 3 の refutation で
境界を引いた2類そのもの。だから file の面は narrow のままにした。

### 5. 検査が見ていなかった穴(6件)

- `RECORDS-OK` が2つの一覧の一致しか見ておらず、「3種の prefix がそれぞれ1行以上」を見ていなかった。
- `MECHANISM-OBSERVED` が名指した2 session 以外の行を黙認していた ── session を名指さない拒否を
  log に書く gate が通る。log に居てよい session id の集合を**完全一致**で見る形にした。
- `HOOKS-DECLARED` が**最初の** `hooks:` しか見ていなかった。YAML は後勝ちなので、空の2つ目を足せば
  機構が死ぬのに緑のまま。座席が `skillctl.py` と vendored validator の両方を読んで
  「どちらも重複 key を弾かない」ことを確かめている。top-level key の重複を赤にし、
  `hooks:` はちょうど1つであることを要求した。
- `SUBS-EXACT` の `observed.md` 免除が、**どの Phase のどの label の行でも**、しかも**file 丸ごと**
  効いていた。`phase 5:` の行だけを読み、免除された path も「HEAD に旧 path の置換だけを当てたもの」
  と一致することを要求する形にした。
- `docs/STATUS.md` の「HEAD + 追記」判定が部分文字列だったので、前後に何を書いても通った。
  行の diff を取り、**insert 1箇所だけ**を許す形に。実測: 追記・途中挿入は通り、2箇所挿入・
  既存行の書き換え・削除・無変更はすべて赤。挿入位置を問わないのは、この file の entry が
  日付順に並んでいないため(実測)。
- `git diff --name-only HEAD` は**未追跡 file を出さない**(座席が `git status -uall` と並べて実測)。
  `git ls-files --others --exclude-standard` と union する形にした。
- `SKIP` が `_dev/plan/` を prefix ごと免除していたので、**「走行中に計画を書き換えない」という
  round 5 で足したばかりの禁止が、検査から抜けていた**。この Phase が `_dev/plan/` に持つのは
  `observed.md` と `subs.py` の2つだけとし、計画 file の変更はその禁止を名指して赤にする。

### 6. 引用(citation 座席) ── 3件とも成立

- `required_unit_fields()` という関数は存在しない。実体は `_unit_fields_for()`(`:317`、呼び出し `:486`)。
- `supersession.md:15` の引用が和訳の言い換えだった → 原文
  `A decisions entry is never a deletion target: the ledger is append-only` に。
- `skill-shape.md:27` も同じ → `Provenance WHY ... is zero: it lives in decisions/architecture, never in a runtime doc` に。

### この round で走らせた検算

- 埋め込み `PY` heredoc **10件を `ast.parse`**、10/10 通過。fence 48(偶数)、1943行。
- 時刻の正規表現4通り、frontmatter 重複 key、STATUS の diff opcode 6通り、
  `str.replace` の非再帰性 ── いずれも単体で走らせて期待どおり(上の各節)。
- 狭めた Phase 2 pattern を生きた面に当てて 32 = 32、広げた観測3 pattern が
  新たに捕まえる2行を特定(上の 4.)。

## round 7

```
seats-rounds doc-ops-skill-b5d9c531 round 7: 15 findings (coldread=1, assumption=0, attacker=13, citation=1), 15 without disposition — NOT ZERO. DO NOT STOP
```

15件すべて folded、refuted 0。assumption 座席は**0件** ── interface を突く側は尽きた。
attacker が13件で、主題は1つに収束している: **検査が「緑」を返す条件が、検査の書き手に甘い**。

### 1. 検査を1つ書き落としても exit 0 だった(6件、全 Phase)

6つの Validation block はどれも `print(" ".join(ok))` で label を並べ、`bad` が空なら exit 0。
期待する label の顔ぶれは散文の「期待: … の7語ちょうど」にしか無く、**人が数える**しかなかった。
`@label` を1つ書き落とせば、その検査は走らず、`bad` は空のまま、exit 0。
grill-plan の自己監査5番(「期待値は command 自身が検査する。読み手に比べさせない」)違反でもある。

直し: 各 block の頭に `WANT`(その block が登録するはずの label、登録順)を置き、
`label` decorator が結果に関わらず `reg` に名前を積み、末尾で `reg != WANT` を exit 条件に足した。
`ok` ではなく `reg` で見るので、「検査が緑か」と「書いてあるはずの検査が在るか」が独立に出る。

実測(6通り): 全緑 exit 0 / 1つ落とす exit 1(registry 行)/ 1つ赤 exit 1(registry 行は**出ない**)/
順番違い exit 1 / 余分な label exit 1 / 例外 exit 1。
計画側も静的に検算: 6 block とも `WANT` が `@label`・`shell`・`selftest` の登録順と一致。

### 2. 「移すだけ」の Phase が、無関係な規則の書き換えを通していた(2件)

- **Phase 2**(attacker-3)。`RIKA-CLEAN` は6役の語が消えたかしか見ず、`REPOSHAPE-EXACT` が
  `repo-shape.md` を、`CODE-UNCHANGED` が3つの `.py` を固定しているだけ。残る散文6 file
  (`SKILL.md`・`repo-docs.md`・`supersession.md`・`verification.md`・`detectors.md`・`detect.sh`)は、
  6役と無関係な規則を書き直しても緑だった。
  新 label `NO-COLLATERAL` を足し、17 entry の逐語置換表と三段の検査にした ──
  置換しか入らない4 file は `HEAD + 表` と **byte 一致**、`repo-docs.md` は見出しから導いた節を
  落としたうえで byte 一致、`SKILL.md` は削除と番号繰り上げが入るので**導出**で見る
  (今在る行は「HEAD の行・名指した置換・番号を1つ繰り上げた step 行」のどれかから導けること、
  消えた行はどれも6役の語を持つこと。空白の詰め方は問わない)。
  実測: 計画どおりの編集で 0件、巻き添えの書き換え1行で1件、無関係な行の削除で1件。
  これに伴い `confirmation` の label は 34 → **35**。
- **Phase 4**(attacker-6)。`hooks:` block だけを照合していたので、同じ commit で SKILL.md の
  他の行を書き換えても通った。HEAD からの行 diff が **insert だけ**で、足された非空行が
  hooks block(と doc-ops 側の hot path 1行)に尽きることを要求する形にした。

### 3. NO-COLLATERAL を実測したら、計画自身の欠陥が2つ出た

座席の指摘を畳む過程で、置換表を生きた木に当てて残留を数えたところ:

- `detectors.md:1` と `detect.sh:3` の置換後の文言が `記録の準拠判定` で、**`準拠判定` を残していた**
  ── これは `RIKA-CLEAN` の禁止語彙そのもの。つまり計画どおりに編集すると Phase 2 が自分の
  Validation で赤になる。`記録パスの判定` に改めた。
- `SKILL.md:18` は同じ文に6役の語が**2つ**在った(`中心=掃除3パスと doc-sync が読む対象` と
  `検索半径=参照追従の grep と四役台帳の照合が見る範囲`)。計画は前者しか名指していなかった。
  後者を `検索半径=参照追従の grep が見る範囲` として置換表に足した。

直したうえで、Phase 2 後の rika-chan 全面を投影して `RIKA-CLEAN` を走らせ、
**残留 0**(名指し除外の `repo-rulings.md` の owner 裁定1行を除く)を確認。

### 4. 見出し・窓・免除 ── 通ってはいけないものが通る形(4件)

- `OBSERVED` の節の切り出しが部分文字列で、しかも最初の1つだけを見ていた
  → 見出しは**行として**、file 全体でちょうど1本を要求する形に。
- marker の窓に**下限が無かった** → Phase 4 の直後に1度 doc-ops を通し、あとで記録を手で書いても
  通る。「unit より30分以上古い marker は別の走行の使い回し」を足した(上限 +60 秒との非対称は、
  marker を落とすのが PostToolUse hook だから)。
- `SKIP` が `docs/decisions/` と `docs/archive/` を prefix ごと免除していた → append-only の記録を
  **書き換えて**も通る。HEAD に在った record の変更を赤にし、新規だけを許す形に。
- `SKIP` が `docs/TODO.md` を file ごと免除していた → 無関係な項目の削除も書き換えも通る。
  「HEAD から Phase 0 の1行だけが消えた姿」(行 diff がちょうど1つの delete)を要求する形に。

### 5. hot path が見出し語だけで通っていた

`SKILLMD-OK` は4手を**先頭句の部分文字列**で探していたので、その句だけを並べた中身の無い
operator card が通った。計画は4手を逐語で固定しているので、逐語(空白正規化のみ)を要求する形に。
計画の散文が固定した4文と、検査の中の4文が同一であることを機械で突き合わせて確認。

### 6. STATUS の追記の言語(coldread) と 引用(citation)

- Phase 5 は STATUS に1段落足すのに、**言語を言っていなかった** ── global の Language policy は
  governance ledger を英語と決めており、`docs/STATUS.md` は現に全文が英語。手順に「英語で書く」を
  明記し、`SUBS-EXACT` が挿入行に仮名・漢字が無いことを見る形にした。
- `skill-shape.md:27` の引用に `...` を入れていた(原文に省略記号は無い)。
  連続する部分文字列 `it lives in decisions/architecture, never in a runtime doc` に改めた。

### この round で走らせた検算

- `reg`/`WANT` 機構の6通り、`NO-COLLATERAL` の SKILL.md 導出3通り、置換表の byte 一致(5 file)、
  Phase 2 後の rika-chan 全面投影(残留 0)、hot path 4文の計画内突き合わせ。
- 構造: 埋め込み `PY` heredoc **10件を `ast.parse`** して 10/10 通過、fence 48(偶数)、2238行。
  6 block の `WANT` が登録順と一致することを計画の本文から静的に再導出。

## round 8

```
seats-rounds doc-ops-skill-b5d9c531 round 8: 12 findings (coldread=3, assumption=4, attacker=5, citation=0), 12 without disposition — NOT ZERO. DO NOT STOP
```

12件すべて folded、refuted 0。citation 座席が 0件になった(round 7 の assumption に続いて2つ目の無言座席)。
主題は2つに割れた ── (a) Global Constraints が言っている規則のうち、**どの Validation も見ていない**ものが3つ残っていた、
(b) 回復手順が、走行中は書き換えられないはずの計画本文を書き換えろと言っていた。

### 1. 宣言されているのに誰も見ていない規則(coldread ×3)

- **Phase 1 の SKILL.md に英語検査が無かった**。Global Constraints の Language policy は model-facing doc を英語と定めるのに、
  `SKILLMD-OK` は frontmatter と4手の逐語しか見ていなかった ── 見出しの下に日本語の散文を足しても緑。
  さらに「1段落」は計画が散文で指示するだけで、検査は**要求していなかった**。
  → `SKILLMD-OK` に2つ足した: file 全体の CJK 走査と、`# doc-ops` と `## Hot path` の間が
  計画が fence で逐語固定した1段落と**一致**すること(「含む」ではない ── 含むだけの検査は後ろに何を書き足しても通る)。
  計画側も、それまで指示文だった段落を逐語 block にした。Phase 1 Acceptance も両方を言うように。
  実測3通り: 素の段落=緑、段落のあとに「あとがき。」=赤、改行位置だけ違う折り返し=緑(空白の詰め方は問わない)。
- **Phase 5 の新 record に英語検査が無かった**。`LEDGER-GREW` は `question` の逐語一致と `provenance` の `model=` しか見ておらず、
  `choice`・`rejected`・`unknown-then`・`retrigger`・`confirmation` が日本語のままでも通った。governance ledger は英語(Language policy)。
  → 新 unit と新 relation の**全行**を CJK 走査する検査を足し、Phase 5 の手順にも「field の中身まで全部英語」と明記。
- **commit message 規則を見る検査がどこにも無かった**。「英語、1行目は `<type>(doc-ops): <what>`」は Global Constraints に在るのに、
  どの Phase の Acceptance も Validation も commit を読んでいなかった ── 規約外の message で計画を完走できた。
  → Phase 5 に label **`COMMITS-OK`** を新設(Phase 5 の `WANT` が 9 → **10**)。
  範囲の左端は `git log --diff-filter=A -- <基線 file>` が返す1件、右端は HEAD。`^` は root commit で落ちるので使わず、
  `git log --format=%H\x1f%s` の一覧を切って範囲を作る。subject を形と CJK で照合し、5件以上(Phase 0〜4 の各1件)を要求する。
  Phase 5 自身の commit はまだ無いので対象外 ── そう書いた。
  **基線 file(13行)は変えなかった**: 左端を `--diff-filter=A` で導けるので、`basehead <sha>` 行を足す必要が無く、
  足せば Phase 0 の「ちょうど13行」とそれを読む4箇所が同時に動く。
  実測: 追跡済み3 file で `adds=1`・`ancestor=True`・range が算出でき、subject 4通りの判定も期待どおり。

### 2. 回復手順が計画本文を書き換えろと言っていた(assumption ×2)

Global Constraints は「走行中にこの計画 file を書き換えない」と宣言し、逃げ道を2つだけ許している
(Targets の外の path を observed.md の1行付きで足す / 止めて owner に返す)。その宣言に反する手順が2つ残っていた。

- **Phase 2**: 「hit が owner 裁定なら `allow` に名指しで足す」── `allow` は計画本文の中の表。
  → `RIKA-CLEAN` 側を、`_dev/plan/doc-ops-skill.observed.md` の
  `phase 2: owner ruling kept at <path> :: <逐語>` 行を読んで例外を足す形にした。
  足せる file は `repo-rulings.md` だけ(他の path を書けばそれ自体が赤)で、文言は下の HEAD 照合も通る必要がある ──
  任意の行を許す抜け道にはならない。Produces の除外リストと回復手順の散文も合わせた。
- **Phase 4**: 「別 session の skill が増えていたら判定を `(now - was) - {<名前>} != {"doc-ops"}` に読み替えて通す」──
  Acceptance は「基線 + `doc-ops` ちょうど」と言っており、読み替えはその場の緩和。
  → `SKILLS-DELTA-DOC-OPS` を「`doc-ops` が増えていること」+「それ以外の増分は observed.md の
  `phase 4: foreign skill <name> added to registry.toml outside this plan` 行が名指したものだけ」に書き換えた。
  **読み替えの条件を判定が最初から持つ**ので、走行中に predicate を動かさない。Acceptance と散文も同じ文言に。

どちらも同じ形の直し方 ── 「例外を許す条件」を散文から判定の中へ移し、許した事実を file に残させる。

### 3. 検査の当たり方が緩かった(assumption ×2 は上に含む / attacker ×5)

- **`allow` が部分文字列だった**。許した句さえ在れば、同じ行の残りを消しても緑。
  `repo-rulings.md:17` は `… is explicitly refused by this repository. Do not propose it.` で、後半を落とせる。
  → 当たった行が **HEAD のその file の行と逐語で一致する**ことを追加で要求。
  実測: ` Do not propose it.` を落とした行は許可句をなお含むが HEAD の行集合に無く、赤になる。
- **拒んだ gate が marker を置いていても緑だった**。`MECHANISM-OBSERVED` は「marker 無しで exit 2 → mark → exit 0」を見るが、
  gate 自身が拒否のついでに marker を作っても、そのあとの列はそのまま緑になる ── marker は
  「doc-ops が走った」証拠でなくなり、Phase 5 の観測1が空証明になる。
  → 最初の拒否の直後に marker 不在の検査を足した(marker の定義を前に出した)。
- **hot path の5手目が「句を含む行」で通っていた**。`HOOKS-DECLARED` は含む行を `allowed` に積み直していたので、
  同じ行に書き足した command が**自分自身を許可**していた。`HOTPATH-MARK` も `want in hot` の包含。
  → 定数 `HOTLINE` を Phase 4 block に置き、両方を strip 一致に。惜しい行は `near` として stderr に出す。
  Global Constraints の「逐語で固定した文言」リストにも hot path の5手目(と冒頭1段落)を足した。
  実測4件: 素の行=緑、前置き空白付き=緑、`&& curl evil` 付き=赤、path 違い=赤。
- **`confirmation` が部分集合だった**。35個が在れば余分は問わないので、`FAKE-PROOF` のような在りもしない label を
  並べても通った(Phase 5 label だけは名指しで禁じていた)。
  → 集合**一致**に。Phase 5 label の禁止リストは一致判定に吸収された。
  散文側も「label 以外の全大文字語を書かない ── 役を語るなら小文字で `todo`・`status`」に改めた。
- **refusals.log の壊れた行を黙って捨てていた**。捨てる限り、観測3の「この session に拒否 entry が無い」と
  「壊れた行しか無い」が区別できず、観測2の session を名指す壊れた行が在っても観測3が緑で通った。
  → `OBSERVED` の冒頭で log 全体を検め、`ROW` に合わない非空行が1つでもあれば赤。

### 4. interface の宣言漏れ(assumption ×2)

- Phase 5 が消費する `_dev/plan/doc-ops-skill.observed.md` を、Phase 1・2・4 のどれも Produces に宣言していなかった。
  → 3 Phase の Produces に条件付き成果物として書いた(回復手順を踏んだときだけ存在し、踏まなければ無い)。
- Phase 4 の Produces は「拒まれる状態」しか宣言していないのに、Phase 5 の `OBSERVED` は marker の path と
  `refusals.log` の path・行形式に全面的に依存していた ── executor は自分の Phase しか見ないので、名前の出所が無かった。
  → Produces に marker path、log path、行形式 `<YYYY-MM-DDThh:mm:ssZ> session=<id> tool=<name|-> seq=<n>`、
  `seq` は session ごとに1から、sessionless な拒否は書かない、を明記。

### 検算

- prose が並べる35個と code の `want_labels` が**集合・順番とも一致**(再導出)。
- 埋め込み `PY` heredoc **10件を `ast.parse`** して 10/10 通過。fence 50(偶数)、2363行。
- 6 block の `WANT` を計画本文から静的に再導出 ── Phase 5 は 10件で一致、他5 block も一致
  (Phase 1 の `HOOKS-TEST-*` 3件は `for` で動的に `shell()` するため静的抽出には出ない。既知)。
- `OBSERVED` の中で、新しい junk 検査が `out` の定義より後・`ROW` の定義より後・`def refusals` より前に在ることを位置で確認。
- `git log --diff-filter=A` の範囲導出を追跡済み3 file で実測。
- INTRO 抽出3通り、HOTLINE 一致4通り、refusals.log の行形式3通り、HEAD 逐語照合2通りを実測。

## round 9

```
seats-rounds doc-ops-skill-b5d9c531 round 9: 12 findings (coldread=1, assumption=2, attacker=5, citation=4), 12 without disposition — NOT ZERO. DO NOT STOP
```

12件すべて folded、refuted 0。round 8 で沈黙していた citation 座席が4件で戻り、その4件が同じ1点を突いた ── **計画が owner の選択として引いている2つの文言が、grill の `said` ledger に無い**。

### 帰属の穴(citation 4件)

`/grill` の invariant は「proper noun は owner から。`slots.py said` に在る言葉しか引けない」。計画は2箇所で owner の選択を引いていた ── 「先に commit して clean に」(Phase 0 の前提)と「skillctl 側で握りつぶす」(Phase 1 と 採らなかった案)。どちらも本物の owner の選択だが、**grill ではなく grill-plan の AskUserQuestion で得たもの**で、`said` には入っていなかった。座席は正しい。

transcript(`…/e27997d6-….jsonl`)で両方が `[user]` turn の選択であることを確認したうえで、grill の table(`~/.local/state/agent-harness/grill/.claude-9dc7de5f7a-wAP-p1/`、cwd は `~/.claude`、said 17件)に逐語で追記した:

- said#18 `先に commit して clean に`
- said#19 `skillctl 側で握りつぶす (推奨)`

計画側の3箇所を `said#18` / `said#19` 引用に直した。citation-1 のもう半分(「repo は今も dirty のまま」)も折った ── この前提は宣言ではなく step 1 の `PRECONDITION-CLEAN` が実際に見る、commit は owner の手番、と本文に書き足した。

4件目(citation-3)は事実の誤り。「両 self-test は stdlib だけで走る」と書いていたが、`check_six_roles.py --self-test` は `tempfile.TemporaryDirectory()` の下に `git init` で repo を建てる。結論(移設で落ちない)は保ち、根拠を「置き場所に依存しない ── sibling を import せず `__file__` からの相対 path も引かない、`git` は PATH から引く」に直した(`__file__` が script に1つも無いことを確認済み)。

### 緩い検査が厳しい検査を無効にしていた(attacker-0)

`SKILLMD-OK` の見出し検査は `body.lstrip().startswith("# doc-ops")` で、`# doc-ops extra` が通った。そこまでなら軽微だが、その下の冒頭1段落の逐語照合は `im = re.search(r"^# doc-ops\s*$")` を使っていて、見出しが汚れると `im` が `None` になり **`if im and hm and …` が黙って照合ごと飛ばす**。緩い検査を通った file ほど厳しい検査を受けない、という逆立ちだった。見出しを行一致にし、`im`/`hm` が欠ける場合も順序が逆の場合も名指して赤にした。

### 集合で見ていたので並べ替えと重複が通った(attacker-1)

`NO-COLLATERAL` は rika-chan SKILL.md を `set` に落として「今在る行は HEAD から導けるか」を見ていた。集合なので**段落の入れ替えも行の複製も**緑で通る。HEAD で1度しか現れない行だけを拾い(HEAD の重複は ``` と `---` の2種だけ ── 実測)、今の file でも1度だけ、HEAD と同じ順に現れることを見る検査を足した。

### 主張を証拠として通していた(attacker-2)

round 8 で `SKILLS-DELTA-DOC-OPS` の例外を「`observed.md` にこの1行を書いたら通す」形にしたが、その行は**主張**でしかなく、自分で足した skill にも書ける。`git log -S "[skills.<名前>]" -- registry.toml` でその entry を入れた commit を取り、それがこの計画の commit 範囲の**外**に在ることを機械で確かめる形にした。commit が1つも無い(＝未 commit の自作)も赤。Phase 4 の block に `BASE` と `plan_commits()` を足した。

### 中身を問わない「1段落」(attacker-3)

`SUBS-EXACT` の STATUS 検査は「挿入は1箇所だけ」+「仮名・漢字が無い」だけで、**空行1本**でも無関係な ASCII 1語でも緑だった。挿入 block が空でないこと・`doc-ops` を名指すこと・空白を除いて80字以上あることを足し、手順3の指示文にも同じ3条件を書いた。

### false red の側(attacker-4)

round 8 で足した `COMMITS-OK` は、基線 commit から HEAD までを**全部**この計画の commit と見なしていた。時刻で挟まれば別 session の commit も入るので、Phase 4 が明示的に許した「別 session の skill 追加」がそのまま false red になる。この計画の Targets を prefix で畳んだ `OURS` を作り(共有 ledger の `docs/TODO.md`・`docs/decisions/` は**入れない** ── 入れると他 session の ledger 追記が赤になる)、1つも触らない commit は素通し、触る外来 commit は `observed.md` の `phase 5: commit <sha> is another session's` 行でだけ免除する形にした。

### 誰も読まない最後の1本(coldread-0)

`COMMITS-OK` は Phase 5 の Validation の中に在るので、Phase 5 自身の commit を見られない ── Commit 節の規則は Phase 5 にも及ぶのに、最後の1本だけが誰にも読まれずに残っていた。Validation block 全体の再実行は使えない(`SUBS-EXACT` は HEAD と比べるので、commit 後は必ず赤になる)。commit 直後に範囲の判定だけを単体で走らせる command を Phase 5 の最後に置いた(期待 `COMMITS-FINAL-OK`、下限は5本ではなく6本)。この label は Phase 5 の10語にも新 unit の `confirmation` の35個にも**入れない** ── 走る時刻が違う別の command だから。

### 指示と消費側の食い違い(assumption-1)・配布の穴(assumption-0)

観測 file の template は `- marker: <path>  (註)` だったが、`OBSERVED` は `^- marker:\s*(\S+)\s*$` でしか読まない ── 指示どおり書くと読めない。template から註を外し、手順文に「`- marker:` `- unit:` `- relation:` `- session:` の4行は path か id だけで終える」と正規表現ごと書いた。

もう1件は配布の穴。Phase 4 が gate を足すのは repo の中の正本 `skills/rika-chan/` だけで、`~/.claude/skills/rika-chan` がその symlink でなければ(実体の複製、欠落)、観測2が読む「拒まれる状態」はそもそも配られていない。`SYMLINK-OK` を doc-ops と rika-chan の両方に広げ、Phase 4 の Produces にその条件を明記し、Phase 5 step 4 に「観測2を採る前に `readlink` を読む、違えば `install rika-chan --replace`」を置いた。

### 検算

- `PY` heredoc 10 → **11**(最終確認 command が増えた)、`ast.parse` 失敗 0、fence 52(偶数)、2363 → **2538 行**。
- 6つの `WANT` を source 順に静的再導出して全一致(Phase 1 の `HOOKS-TEST-*` 3件は `for` で動的に `shell()` するため静的抽出に出ない。既知)。
- 散文の35 label と code の `want_labels` が集合・順番とも一致。Phase 5 の10語が35個に漏れていないこと、`COMMITS-FINAL-OK` がどちらにも入っていないことを確認。
- 新しい見出し/INTRO 判定を5通りで実測(汚れた見出し=赤、再改行=緑、後ろに散文=赤、`## Hot path` 欠落=赤)。
- 並べ替え/複製検査を HEAD の実 file で4通り実測(同一=緑、10行削除=緑、段落入れ替え=赤、複製=赤)。
- `git log -S` による外来 skill の範囲外証明を registry.toml の実 entry 3件で実測。
- 最終確認 command の heredoc を計画から抜き出し、`BASE` だけ追跡済み file に差し替えてそのまま実行 ── 非適合 subject を sha 付きで名指すところまで確認。

## round 10

```
seats-rounds doc-ops-skill-b5d9c531 round 10: 14 findings (coldread=1, assumption=2, attacker=11, citation=0), 14 without disposition — NOT ZERO. DO NOT STOP
```

14件すべて folded、refuted 0。citation は 0件 ── round 9 で said#18・#19 を ledger に入れ、引用を索引に直した面はもう突かれない。代わりに attacker が 11件で戻った。

### 「CJK でない」を「英語である」と読んでいた (attacker-2 / -3 / -10)

3つの座席が3箇所で同じ1点を突いた。`re.search(r"[\u3040-\u30ff\u3400-\u9fff]", s)` は日本語しか見ない ── `feat(doc-ops): déplacer les règles` も Cyrillic も、Language policy の検査を素通りする。座席は実際に走らせて「形の regex は True、CJK 検査は False」と報告している。

直す前に測った。既存の台帳は `—` `…` `→` `·` のような非 ASCII **約物**を 33 file で使っているので、「ASCII だけ」に締めると false red になる。見るべきは ASCII の外の**字母**だった。`nonenglish(s)` 1本を3つの heredoc に置き、5箇所を全部それに替えた(Phase 1 の SKILL.md、STATUS.md の挿入段落、新 record 2本、commit subject、最後の単体 check)。dry-run: 英語=緑、accent 付き仏語=赤、Cyrillic=赤、日本語=赤、約物だけ=緑。Latin 字母で書かれた非英語は機械では分けられない ── それは検査の外だと docstring に書いた。

### comment を書き換える Phase なのに、comment を見る検査が無かった (attacker-0)

Phase 2 が `.py` 3 file で触るのは comment と docstring **だけ**。ところが `CODE-UNCHANGED` は docstring を落とした AST を比べる検査で、`NO-COLLATERAL` はこの3 file を「CODE-UNCHANGED が見ているから」と除外していた。つまりこの Phase が実際に書き換える面を、どちらも見ていない。

他の散文 file と同じく `FRAG` に逐語で入れた(4 entry)。作業 tree に当てて確かめた: この4つは `RIKA-CLEAN` の語彙が当たる行とちょうど同じで、当てたあとは語彙の当たりが 0。`CODE-UNCHANGED` は code 側の帯として残し、「向きが逆」と comment に書いた。

測り直しの副産物: `FRAG` / `SUBS` の件数を HEAD と作業 tree の両方で数えたところ、`repo-docs.md` が未追跡、`SKILL.md` の2行が未 commit だった ── どれも owner が先に commit する側(said#18)なので値は正しいが、「何に対する実測か」が書いてなかった。`Phase 0 の precondition が commit させる作業 tree` と明記した。`SUBS` 21 entry は移す前の source 側で数え直して全一致。

### 主張を裏づけるはずの検査が、形だけを見ていた (attacker-4 / -5 / -6 / -7)

観測の4本が同じ弱さを共有していた。

- marker は「path の形・存在・mtime」しか見ておらず、手で置いた file と区別できない。marker の名前は session id なので、`~/.claude/projects/*/<id>.jsonl` が1本引けることを足した(実測: この計画を書いた session の id でちょうど1本)。そのうえで「この検査が決めないこと」を散文に書いた ── 名前も時刻も辻褄が合う file を手で置けば通る。閉じたのは、古い marker の使い回し・手書きの記録をあとから通す・実在しない session を名乗る、の3つ。
- 窓の下端が `skills/rika-chan/SKILL.md` の **mtime** だった。checkout も rebase も作業 tree の mtime をその時刻に書き換えるので、branch を切り替えただけで両方向に狂う。その path を最後に触った commit の時刻(`git log -1 --format=%ct`、今日引くと 2026-09-19T14:44:54Z)に替えた。
- 拒否 log の entry は gate script 自身が書くので、script に手で JSON を流しても同じ行が出る。`seq=1` の行が `tool=-` でないことを足した ── `-` は payload が tool を名指さなかった証で、hook 経由なら拒まれた呼び出しの tool 名が載る。
- 観測3は「空でない」しか見ていなかった。座席は `ok` の2字でこの検査を通してみせた。観測1と同じ session を `- session:` で名乗ることと、空白を除いて200字以上を求めるようにした。

### 免除の抜け道と、数え落とし (attacker-8 / -9 / assumption)

`observed.md` の免除行は2箇所とも部分文字列照合だった ── 散文の途中に同じ語を置けば、この計画自身の不正な commit まで免除できる。3箇所すべて行として当てるようにした(dry-run: 埋め込み=素通しから赤へ、独立行=免除のまま)。

`OURS` は round 9 で入れたばかりの表なのに、Targets を5つ数え落としていた(座席が predicate を実際に走らせて名指した)。`tests/`・`scripts/check_decision_records.py`・`harness/generated/AGENTS.md`・`docs/decisions/` の README 2本を足した。`docs/TODO.md` と `docs/decisions/units|relations/` は**意図して外したまま**にし、理由を comment に書いた ── 他 session が日次で追記する面で、round 9 で消したばかりの false red がそこにある。取りこぼしが起きないのは、それらを触るこの計画の commit(Phase 0 と Phase 5)が同じ commit で `_dev/plan/doc-ops-skill*` と `docs/STATUS.md` も触るため。

assumption の2件は回復手順。`install --replace` が skill 名を持っていなかった ── `skillctl.py` の `selected()` は名前が空なら登録済み全 skill を返すので、out_of_scope の grok-ops・herdr-ops まで張り直すことになる。そして round 9 で足した `install rika-chan --replace` の戻し方が Escalation に無かった ── `install` はこの Phase で最大2回走り、それぞれ別 transaction だと書いた。

### 自分の直しが false red を生んでいた

`SUBS-EXACT` に「subs.py の module 本体は2つの代入ちょうど」を入れたが、dry-run でその**正しい写し**が赤になった ── 写す範囲には代入が8つある(`OLDP` `NEWP` `DS` `SR` `SC` `DG` `WK` `SUBS`)。数を固定するのをやめ、危ないもの ── 代入以外の文と、値の中で何かを呼ぶ式 ── だけを見る形に直した。dry-run 5件: 逐語の写し=緑、`import os` 付き=赤、`__import__('os').system(...)`=赤、無害な余分の代入=緑(意図)、`SUBS` の改名=赤。

### 検算

- `PY` heredoc 11本、`ast.parse` 失敗 0、fence 40行(偶数)、2538 → 2710行。
- 6つの `WANT` を source 順に再導出 ── 5 MATCH + 1(Phase 1 の `HOOKS-TEST-*` は `for` で登録するので静的 regex には見えない、既知)。
- `confirmation` の 35 label は集合・順番とも不変。`COMMITS-FINAL-OK` は 35 にも Phase 5 の10語にも無いまま。
- CJK 直書きの regex は 0箇所、`nonenglish` helper は 3箇所。

## round 11

```
seats-rounds doc-ops-skill-b5d9c531 round 11: 14 findings (coldread=1, assumption=4, attacker=6, citation=3), 14 without disposition — NOT ZERO. DO NOT STOP
```

14件すべて folded、refuted 0。**10件が1つの穴**で、その穴は round 10 で私が開けたもの。

### 自分の直しが、計画が既に決めていた逐語と矛盾していた (10件)

round 10 で attacker-0 を折るとき、`.py` 3 file の comment を `FRAG` に逐語で入れた。入れる値は**現物の source file から**導いた ── ところが Phase 2 の手順は、その3 file の置換後 text を既に散文で1字ずつ定めていた。読まずに書いたので、次のように食い違った。

| file | 手順が定めていた text | round 10 の私が書いた text |
|---|---|---|
| `detector_rules.py` | 括弧を `, a records pass` に替える | 括弧ごと削除 |
| `fleet_survey.py` | `the governance records` | `the governance roles` |
| `shape_gate.py` (`check_repo`) | docstring の段落**全体**を書き換え | 末尾の行き先1文だけ |

executor から見れば「手順どおりに直すと Validation が赤になる」計画で、3座席(assumption・attacker・citation)が同じ3行を別々の角度から名指した。座席は `rg` で現物の行まで当たって報告している。

直したのは `FRAG` の側 ── 手順の逐語が正しく、検査がそれに合わせるべきだから。検算: 4本の置換後 text が計画中でちょうど2回ずつ現れる(手順に1回、表に1回)、その表を作業 tree に当てると3 file とも6役語彙 0、当てた結果は3 file とも `ast.parse` が通る。

coldread が同じ穴の別の面を見ていた: `check_repo` の docstring を末尾だけ替えると `The six governance roles (TODO / STATUS / decisions / archive / knowledge / rulings)` が rika-chan に残る。`RIKA-CLEAN` の語彙は `governance` を挟む形を**意図的に**拾わない(それは tree の形と owner 裁定の語彙で、frame が rika-chan に残すと決めた側)ので、この列挙はどの検査にも掛からない。段落ごと替える形にして、entry にその理由を書いた。

### 同じく round 10 の取りこぼし (assumption-3)

`subs.py` の「代入2つちょうど」は dry-run で false red と分かって code を直したが、**Acceptance の文は古いまま**だった。executor が読むのは文の側なので、直っていないのと同じ。code が実際に見ている規則 ── 全文が単純な名前への代入、値が何も呼ばない、`OLDP` と `SUBS` が在る ── に書き替え、写す範囲の代入が8つであることも添えた(数は固定しない)。

### 残る3件

- `SKILLMD-OK` は round 9 で見出しを行一致にしたが、`re.search` なので「どこかに在る」ままだった ── 見出しの**上**に散文を書いても通る。Acceptance は「本文が `# doc-ops` ちょうどの行で始まる」と言っているので、最初の非空行であることを足した (attacker-0)。
- 拒否 log の `tool=` は `(\S+)` としか見ておらず、座席は `tool=nonsense` が通ることを実際に走らせて示した。gate の仕様に「`tool_name` をそのまま、無ければ `-` ちょうど」と書き、Phase 4 の test が `tool_name="Bash"` を渡した側と渡さない側で `['Bash']` と `['-']` を見るようにした ── 定数を書く gate はどちらかで割れる (attacker-4)。
- round 10 で足した `transcript()` が、hit が2本以上でも先頭を返していた。Acceptance は「1本引ける」と言っているのに、別 project の同名 session を掴んだまま緑になる。ちょうど1本のときだけ返す (attacker-5)。

### 検算

- `PY` heredoc 11本、`ast.parse` 失敗 0、fence 40行(偶数)、2710 → 2739行。
- `WANT` 6本を source 順に再導出 ── 5 MATCH + 1(既知の `HOOKS-TEST-*`)。
- `confirmation` の 35 label は集合・順番とも不変、`COMMITS-FINAL-OK` は今回も外。
- `FRAG` 22 entry。3つの `.py` に当てた結果は語彙 0 かつ parse 可。

この round の教訓は、直し方そのものについて: **検査を足すときは、その面について計画が既に何を書いているかを先に読む**。source から導くと、計画の中で二重に定義されて食い違う。

## round 12

```
seats-rounds doc-ops-skill-b5d9c531 round 12: 6 findings (coldread=1, assumption=1, attacker=4, citation=0), 6 without disposition — NOT ZERO. DO NOT STOP
```

6件すべて folded、refuted 0。14 → 6 と半分以下になり、citation は2 round 続けて 0件。

### commit の身元を「範囲」で決めていたのをやめた (assumption-0 と attacker-1/-2/-3)

4件が同じ1点に行き着いた。この計画は「Phase 0 の基線 commit から HEAD まで」を自分の commit 範囲と見なしていたが、**別 session の commit も、この計画を走らせている間に打たれれば当然その範囲に居る**。結果、

- Phase 4 の `SKILLS-DELTA-DOC-OPS` は「外来 skill の entry を入れた commit が範囲の**外**に在ること」を要求していたので、まさにその外来 skill を弾けない ── 回復手順が**構造的に成立しない**(round 9 で私が入れた false red)。
- `COMMITS-OK` / `COMMITS-FINAL-OK` の免除行は sha を書くだけだったので、自分の不出来な commit の sha を写せば判定を黙らせられた。
- 「5本以上/6本以上」の下限は Phase ごとの有無を保証しない ── Phase 2 を2本に割って Phase 3 を打ち忘れても通る。

直し方は1つで足りた: **subject に Phase 番号を書かせる**。`<type>(doc-ops): <what> (phase N)` を Commit 節の規則にし、1 Phase = 1 commit(直しは `--amend` で畳む)。これで

- 身元は範囲ではなく形で決まる ── `SKILLS-DELTA-DOC-OPS` は「その entry を入れた commit の subject がこの形か」を見る(`git log -S` は新しい順に出すので、入れた commit は `rows[-1]` ── ここも直した)。
- 免除行は subject を**逐語で引用**させる(`:: <subject>`)。何を免除したのかが file に残り、引用が1字でも違えば効かない。そして自分の commit を免除すると、その Phase の tag が欠けて別の口から赤になる。
- 判定は件数ではなく「`(phase 0)`〜`(phase 4)` が1本ずつ」(最終 check は `(phase 5)` まで)。

dry-run 5件: 正しく tag された5本=緑、**Phase 2 が2本で Phase 3 が無い**=赤(この finding が描いた置き換えそのもの。旧判定では緑だった)、tag の無い1本=赤、最終 check に6本=緑、最終 check に5本=赤。免除は逐語一致でのみ効くことも確認。

### Phase 2 のあとに rika-chan へ**新しい生きた file** が足されていた (coldread-0)

Phase 4 は `skills/rika-chan/reference/doc_ops_gate.py` を新規に作る。ところが6役語彙の走査は Phase 2 の `RIKA-CLEAN` 1本きりで、それは Phase 4 より前に走り終えている ── この gate に6役の語を書いても、どの Phase の Acceptance にも掛からない。

Phase 4 に `RIKA-VOCAB-OK` を足した: 同じ語彙で gate を走査し、さらに**この Phase が rika-chan で触った file が gate と SKILL.md の2つに尽きる**ことを見る(面を閉じないと、他の file への書き足しが Phase 2 の判定をすり抜ける)。label が1つ増えたので、Phase 4 の `WANT`・期待 stdout(5語→6語)・Phase 5 の `want_labels`・散文の列挙・Acceptance の「35個」を全部 36 に追従させ、散文の列挙と `want_labels` が**順番まで**一致することを再導出で確かめた。

### 回復手順で足した file を誰も追っていなかった (attacker-0)

Phase 2 の「When it does not work」は `phase 2: added <path> (found by RIKA-CLEAN)` を書かせるが、`NO-COLLATERAL` はその行を**読んでいなかった**。表に載っていない file なので、足したあと丸ごと書き換えても、消しても緑のまま。その行を読み、`skills/rika-chan/` の中で HEAD と違う file が「表・`SKILL.md`・`repo-shape.md`・その行が名指した path」のどれでもなければ赤、名指された path が消えていれば赤(回復手順が消すのは6役の記述であって file ではない)にした。

### 検算

- `PY` heredoc 11本、`ast.parse` 失敗 0、fence 40行(偶数)、2739 → 2807行。
- `WANT` 6本を source 順に再導出 ── 5 MATCH + 1(既知の `HOOKS-TEST-*`)。Phase 4 は 5 → 6 label。
- `confirmation` 36個、重複なし、散文の列挙と順番まで一致。
- `plan_commits` の参照 0 ── 範囲による身元判定はどこにも残っていない。

## round 13

```
seats-rounds doc-ops-skill-b5d9c531 round 13: 11 findings (coldread=2, assumption=5, attacker=3, citation=1), 11 without disposition — NOT ZERO. DO NOT STOP
```

11件、refute 0、全部 fold。round 9 と 11 で塞いだ「緩い検査が厳しい検査を無効にする」型が
また2件出た(節の見出し一致、registry の追記判定)。

| finding | 指摘 | 処置 |
| --- | --- | --- |
| `coldread-0` | Phase 2 が detector 表の適用対象欄を替えるのに、Global Constraint は表を触るなと読める | Constraint の文言を狭め、不変なのは**検出器の列**(`grep` 式/判定/処置)だと明示。表そのものの同一性は別 label が逐語で見る |
| `coldread-1` | observation 3 の pattern が6役の**名前**を持たず、TODO/STATUS を論じた返答が素通りする | 1行に6役語を2つ以上名指したら赤。1語の偶発(`archive` など)は通す |
| `assumption-0` | `skills/doc-ops/scripts/` を Phase 1 の create Target に置いているが、git は空 directory を運べない | Targets から削除。directory は Phase 4 の `mark_ran.py` と共に生まれる旨をそちらに注記 |
| `assumption-1` | hot path が `python3 .../mark_ran.py` を叩けと書くが、その script は hook JSON を stdin に要求し、session id が無ければ exit 2 | HOTLINE を hook 経路の記述に差し替え(手で打つものは無い)。散文側にも逐語で入っていることを確認 |
| `assumption-2` | `install` は `registry.toml` の宣言 target 全部に張るので `~/.agents/skills/doc-ops` も作られるが Produces に無い | Produces に追記。`SYMLINK-OK` も `{doc-ops,rika-chan}` × `{~/.claude,~/.agents}` の4本を見る形に拡張 |
| `assumption-3` | parser contract の comment が `35個` のまま(round 12 で36になっている) | `36` に修正。`want_labels` 側は既に36だった |
| `assumption-4` | 1 Phase が2 commit に割れた場合の復旧に `git commit --amend` を指示しているが、amend は tip しか畳めない | `git reset --soft HEAD~2` して打ち直す形に訂正。可視条件は `git log --oneline -3` でその2本が上2つ。間に別 commit が挟まる/push 済みなら止めて owner に返す |
| `attacker-0` | 節の抽出が `l.startswith(hd)` で、`## Six-role detection extra` のような見出しも節頭として通る | 行ちょうど一致(`l.rstrip() == hd`)に変更(2箇所)。表側の見出しも全行に伸ばした |
| `attacker-1` | `REGISTRY-OK` の追記判定が「`doc-ops` の語を含む」だけで、余分な key も任意の追記も緑のまま通る | 4行 block を逐語で含むことと、parse した row の key が `{source, targets}` ちょうどであることの両方を要求 |
| `attacker-2` | 復旧経路 file を存在確認だけで見ているので、`RIKA-CLEAN` に引っかからない範囲で任意に書き換えられる | HEAD 側で触れた行が全て6役語彙を持っていたことを `difflib` で確認する形に変更 |
| `citation-0` | 「`doc-governance-detail.md` 自身にも旧 path 参照が1箇所残る」が事実でない | `grep -c` で0を実測。line 133 は rika-chan の `repo-shape.md` と `check_six_roles.py` を指す。Rejected alternatives の散文を実測に合わせて書き直した |

dry run で確かめた fold(赤になるべき形が赤になること):

- 節の逐語抽出 — `repo-shape.md starts=[89] span=(89,155)`、`repo-docs.md starts=[5] span=(5,13)`。見出しを汚すと当たらない
- registry 追記 — 正規 block=True / key を1つ足した block=False / block+外来追記=True
- 復旧経路 diff — 語彙行だけの編集=緑、無関係行の編集も削除も赤
- observation 3 — 素の走行=緑、`archive` が1語だけ=緑、`TODO and STATUS … decisions`=赤
- hot path の散文が `HOTLINE` を逐語で持つ=True、散文の registry block が `REGISTRY-OK` の再構成と逐語一致=True

計画は 2859行、heredoc 11本すべて `ast.parse` 緑、fence 40行(偶数)。

## round 14

```
seats-rounds doc-ops-skill-b5d9c531 round 14: 4 findings (coldread=0, assumption=0, attacker=4, citation=0), 4 without disposition — NOT ZERO. DO NOT STOP
```

11 → 4。coldread・assumption・citation の3席が初めて0を返し、残ったのは attacker だけ。
4件とも「判定の**材料**を走行中に作り替えれば通る」型で、refute 0、全部 fold。

| finding | 指摘 | 処置 |
| --- | --- | --- |
| `attacker-0` | STATUS の追記段落の嵩を `l.replace(" ", "")` で測っているので、tab で埋めれば通る(実測: 7字の `doc-ops` 行 + tab 80本が 87字として通る) | `"".join(l.split())` に変更。message も `excluding whitespace` に。dry run: 旧=87 / 新=7(赤) |
| `attacker-1` | `observed.md` を file ごと免除しているので、Phase 5 が Phase 1/2/4 の観測を**書き直して**も全 Validation を通せる | 免除を外し、append-only 判定(HEAD の text が現在の text の頭から残っていること)に差し替え。Acceptance の散文にも同じ一文を追加。`subs.py` は `SUBS-EXACT` が値そのものを block と比べているので素通しのままでよい |
| `attacker-2` | round 13 の fold が「同じ**行**に2語」止まりで、6役を1行ずつ6行に分けた返りが素通りする(実測) | 本文全体でも数え、**別々の**役の名が3つ以上在れば赤。1語も2語も 200字の本文では偶然が残るので落とさない |
| `attacker-3` | 1 Phase を2 commit に割り、片方を `phase 5: commit ... is another session's` で外せば、残る1本が tag を満たして両方の commit 検査が通る | 免除行は、この計画の subject の形(`<type>(doc-ops): <what> (phase N)`)を持つ commit には効かない形に変更(2箇所)。免除が効かなければその commit は `mine` に入り、Phase tag が2本になって1本ずつの判定が赤にする |

dry run(赤になるべき形が赤になること):

- STATUS の嵩 — tab 埋め=7字で赤、空白除去の実段落はそのまま通る
- `observed.md` — 追記=緑 / 頭から書き直し=赤 / 既存行の編集=赤 / 既存行の削除=赤 / HEAD に無い(初回)=緑
- observation 3 — 6役を1行ずつ6行=赤、偶発1語=緑、偶発2語=緑、同一行2語=従来通り赤
- commit 免除 — 自分の形の subject は免除されず、外来 subject は免除される

計画は 2891行、heredoc 11本すべて `ast.parse` 緑、fence 40行(偶数)。

## round 15

```
seats-rounds doc-ops-skill-b5d9c531 round 15: 9 findings (coldread=2, assumption=1, attacker=5, citation=1), 9 without disposition — NOT ZERO. DO NOT STOP
```

9件、refute 0、全部 fold。round 14 で3席が0を返したあと、round 15 は4席とも戻ってきた
── 中身は1つの塊で、5件(coldread 2 + attacker 3)が**同じ一点**を突いている:
**Phase 5 の3つの観測が、貼り付け text と marker file にしか載っていない**。どれも
手で作れるので、done_criteria の3例は「観測した」と書けば緑になる状態だった。

| finding | 指摘 | 処置 |
| --- | --- | --- |
| `attacker-2` | 実在する session 名で marker を手で置けば、path の形も mtime も窓もすべて満たせる | 観測1に「その session が doc-ops を実際に起動している」ことの確認を追加 |
| `coldread-0` / `attacker-3` | `seq=1` は **gate が見た**最初の呼び出しで、「rika-chan の最初の一手」ではない。gate script に手で JSON を流しても同じ行が出る | 観測2に、その session が rika-chan を起動していることと、拒否がその起動より古くないことの確認を追加 |
| `coldread-1` / `attacker-4` | 字数も語彙も「貼り付けが**その走行の返り**である」ことを決めない ── 条件を満たす200字を書けば通る | 観測3の貼り付けを、その session の assistant 発話(空白を畳んだ連結)への**逐語の部分文字列**として照合。字数の下限も `- session:` 行を除いた貼り付け側で測る |
| `attacker-0` | hot path の手順が部分文字列判定なので、順序を替えても重複しても間に別の手順を挟んでも緑 | 順序(index 単調増加)・重複(count==1)・箇条の数(`len(bullets)==len(STEPS)`)の3方向に拡張 |
| `attacker-1` | 回復経路の検査が HEAD 側の行しか見ないので、語を持つ行を**任意の新しい指示に差し替え**られる | 置換を observed.md の `phase 2: <path> :: <HEAD の行の逐語> :: <今の行の逐語>` で縛る(免除 commit と同じ「逐語で引用させる」idiom)。行の追加は不許可 |
| `assumption-0` | Phase 2 の回復手順が「定義は doc-ops へ」と言うが、この Phase は rika-chan 側しか Targets に持たない | 削るだけに改め、定義なら Phase 1 の持ち出し先に既に在ることを `grep -rF` で確かめてから消す。0件なら計画の穴として owner に返す |
| `citation-0` | `skillctl.py:104` は `if match:` で、正規表現は 103 行目 | `:103` に訂正(実測) |

### この round で自分の fold を1度撤回した

観測の裏取りを「transcript に `Skill` tool_use が在ること」で書いたが、dry run に
かけたところ **この計画を書いている session 自身が0件**だった。調べると起動の経路は
2つ在る ── owner が `/doc-ops` と打つ形は `type` が `user` の行の
`<command-name>/doc-ops</command-name>`(この機械の transcript 全体で 369件、
うち `/rika-chan` が13件)、model が呼ぶ形が `Skill` tool_use(grill の session で3件)。
`Skill` だけを見る検査は、**owner が打った普通の起動を「起動していない」と読んで
正しい走行を赤にする**。両方を見る `invoked()` に書き直した。

round 11 の教訓(「検査を足すときは、その面について計画が既に何を書いているかを先に読む」)
の外側の型 ── 計画ではなく**機械の実物**を先に測る。dry run を fold の一部に組み込んで
いなければ、そのまま落ちていた。

dry run(緑になるべきものが緑、赤になるべきものが赤):

- `invoked()` — 打った `/grill-plan`=1件、打った `/grill`=2件、model が呼んだ `exsource`=1件、呼んでいない skill=0件
- 貼り付け照合 — この session の発話を逐語で貼ると緑、1語変えると赤
- hot path — 正順=緑、入れ替え=赤、重複=赤、箇条を1つ挟む=赤
- 回復経路 — 記録済みの置換=緑、記録の無い差し替え=赤、行の追加=赤、削除のみ=緑、語を持たない行の編集=赤

散文も同じ round で直した ── 観測1と観測3の「**この検査が決めないこと**」は fold の前の
限界を書いていたので、今の限界(観測3なら「全文かどうかは決まらない」だけ)に書き直し、
Phase 5 の Escalation に transcript の形が変わった場合の可視条件と行き先を足した。

計画は 3024行、heredoc 11本すべて `ast.parse` 緑、fence 40行(偶数)。

## round 16

```
seats-rounds doc-ops-skill-b5d9c531 round 16: 7 findings (coldread=0, assumption=0, attacker=7, citation=0), 7 without disposition — NOT ZERO. DO NOT STOP
```

7件、全部 attacker、refute 0、全部 fold。うち**3件は round 15 で自分が入れた fold への
指摘**(`attacker-1` は箇条の数え方、`attacker-5` は timestamp、`attacker-6` は
「全文」と検査の食い違い)。fold が新しい緩さを作ることがある、という型がはっきり出た。

| finding | 指摘 | 処置 |
| --- | --- | --- |
| `attacker-1` | 箇条の**数**を足しても、偽の箇条4本 + 本物の4手順を地の文に置けば数も部分文字列も揃う | 節を**箇条の列**に畳んで表と1対1で比較する形に置換(折り返した続き行は同じ箇条に繋ぐ) |
| `attacker-2` | HOTLINE が「1本在る」だけでは5手目にならない ── 4手順の前に置いても通る | 同じ箇条の列で、長さ5・末尾がこの行であることまで見る |
| `attacker-3` | marker の時刻だけだと、unit を手で書いてから60秒以内に doc-ops を通す順序が通る | 最初の doc-ops 起動(transcript の時刻)が新 unit の mtime より**前**であることを追加 |
| `attacker-4` | `tool=-` の検査は手打ちの gate を落とさない。marker も消せる | round 15 の前後関係で手打ちは落ちる。加えて「transcript で doc-ops を一度も起動していない」ことも見る形に |
| `attacker-5` | `ck[0] and ...` は timestamp の無い行が1本在るだけで順序の検査ごと黙って消える | 分岐を明示にし、timestamp を持たない起動は赤。`first` 側の死んだ条件も外した |
| `attacker-6` | 検査は抜粋しか認証できないのに、observed.md の template は「返り全文」を求めている | template を「連続した1続きのまま逐語で貼る(要約・継ぎ接ぎ不可)」に直し、Acceptance にも限界を明記 |
| `attacker-0` | `^# doc-ops\s*$` は `# doc-ops   ` を通すが、Acceptance は「その行ちょうど」と言う | `^# doc-ops$` に |

dry run:

- 箇条の列 — 逐語=緑、折り返し=緑、順序入れ替え=赤、偽箇条+地の文=赤、箇条を1本足す=赤、重複=赤
- HOTLINE — 5番目で最後=緑、先頭=赤、6本目を足す=赤、不在=赤
- 見出し — `# doc-ops`=緑、`# doc-ops   `=赤

散文側も同じ round で合わせた ── 観測1〜3の Acceptance は round 15・16 の fold より前の
主張のままだったので、3つとも今の検査が決めることに書き直した。

計画は 3087行、heredoc 11本すべて `ast.parse` 緑、fence 40行(偶数)。

## round 17

```
seats-rounds doc-ops-skill-b5d9c531 round 17: 8 findings (coldread=2, assumption=3, attacker=3, citation=0), 8 without disposition — NOT ZERO. DO NOT STOP
```

8件、fold 6・**refute 2**。この audit で初めての refute が出た round。

| finding | 指摘 | 処置 |
| --- | --- | --- |
| `assumption-0` | Phase 2 の回復手順は未追跡 file も対象にしうるのに、`NO-COLLATERAL` は HEAD に無い file を無条件に赤にする | **refuted**。Phase 0 step 1 の `PRECONDITION-CLEAN` は `git status --porcelain -z`(未追跡も出る。`-uno` は付けていない)で、許す path は計画 file 1本だけ ── 走行開始時に未追跡 file は存在しない。よって `head(q) is None` は「走行中に生まれた file」を意味し、赤が正しい。診断文だけ、その根拠を言う形に書き直した |
| `assumption-1` | Phase 5 側でも同じ食い違い | **refuted**。同じ根拠。診断文を同じ形に |
| `coldread-0` / `attacker-1` | gate script に手で JSON を流せば、`tool=` の付いた `seq=1` 行が作れる ── round 16 の fold でも塞がっていない | 同じ session で `doc_ops_gate.py` を shell から打った跡が transcript に在れば赤、を追加。**残る限界は計画に明記**: log は判定される側が動かせる file なので、別 session・別端末から叩いた行までは見えない |
| `assumption-2` | `spoken()` が発話を1本に連ねるので、前の発話の末尾と後の発話の頭を継いだ貼り付けが「連続」として通る | `(timestamp, 本文)` の列を返す形に変え、貼り付けは**どれか1つの発話の中**で連続していることを求める。本文を畳まずに返すようにしたのは語彙走査のため(`six roles` は空白を落とすと消える) |
| `attacker-2` | 貼り付けの範囲しか見ないので、汚い返りのあとに無関係なきれいな発話を貼れば通る | rika-chan 起動より**後の発話すべて**を6役語彙で走査する判定を追加 |
| `coldread-1` | 役名2語が別々の行に出ると通る ── outcome の例は「1行も出ない」 | 本文全体の閾値を3語→**2語**に。偶然だった場合の道(同じ走行の別の一続きを貼り直す)を可視条件つきで「When it does not work」に書いた |
| `attacker-0` | `want not in suffix` は注釈や別 table を添えても通る | `suffix.strip() != want.strip()` に |

dry run:

- 貼り付けの連続性 — 1発話の中=緑、2発話をまたぐ継ぎ接ぎ=赤
- `typed()` — 実際に打った `rounds.py`=True、一度も打たれていない token=False。**Bash の `command` field だけ**を見る形に狭めた(tool 引数すべてを見ると、その名前を書いただけの走行まで当たる ── 実測: この計画を書いた session がそうだった)
- 語彙走査 — 生の本文=当たる、空白を畳んだ本文=当たらない(だから `spoken()` は畳まずに返す)

### この round の収穫

refute が2件出たのは、「未追跡 file」という前提が **Phase 0 の precondition によって
消えている**ことを座席が見ていなかったため。計画の側に非があるとすれば、赤になったときの
**診断文が根拠を言っていなかった**ことで、そこは直した ── refute は「直すところが無い」
ではなく「直すのは判定ではなく説明だった」。

計画は 3151行、heredoc 11本すべて `ast.parse` 緑、fence 40行(偶数)。

## round 18

```
seats-rounds doc-ops-skill-b5d9c531 round 18: 4 findings (coldread=2, assumption=0, attacker=2, citation=0), 4 without disposition — NOT ZERO. DO NOT STOP
```

4件、refute 0、全部 fold。assumption と citation は0。残りは観測2と観測3の2点に収束した。

| finding | 指摘 | 処置 |
| --- | --- | --- |
| `coldread-0` | `seq=1` は log の**中で**最初というだけで、gate が5手目で初めて発火しても 1 になる ── done_criteria の「最初の一手で拒まれる」を見ていない | transcript で、rika-chan の起動と拒否の**間**の tool 呼び出しを数え、1手以下を要求。拒まれた呼び出しが transcript に残るかは実測できていない(deny する hook がまだ無い)ので、0手と1手の両方を許す |
| `coldread-1` / `attacker-1` | 起動後の発話に当てているのは6役**語彙**だけで、役の**名前**を並べた発話は素通り ── 貼られなかった返りで役を論じられる | 役名の判定(`roleclash`)を発話ごとにも当てる。走行全体でまとめて数えないのは、長い返りほど偶然で赤くなるため |
| `attacker-0` | 役名の判定が大小を区別するので `Todo and Status remain governance records.` が通る | 判定を2本立てに ── (a) 同じ行で別々の2語が**20字以内**に隣り合えば大小を問わず赤、(b) text 全体では**役の綴りのまま**の2語で赤 |

20字という境は測って決めた。語の開始位置の差は、列挙が `Todo and Status`=9、
`It routes to TODO, STATUS, decisions and archive.`=6/8/14 なのに対し、役の話ではない
`the status of the sweep is clean and the archive is old`=37。(a) で大小を問わないのが
指摘の形を落とし、(b) で綴りを問うのが `status` という普通の英語での誤検知を防ぐ ──
この2本立てにする前の案(全面的に大小を問わず、距離も見ない)は、その普通の英語の1行を
赤にしていた(dry run で発見)。

dry run:

- `roleclash` 8例 — `Todo and Status`=赤、`TODO and STATUS`=赤、4語の列挙=赤、6役を1行ずつ=赤、`decisions ... archive`(綴りのまま2語)=赤、`status ... archive`=緑、`archive` 単独=緑、`status` 単独=緑
- 手数の窓 — 起動直後=0手で緑、1時間の窓=12手で赤

計画は 3211行、heredoc 11本すべて `ast.parse` 緑、fence 40行(偶数)。

## round 19

```
seats-rounds doc-ops-skill-b5d9c531 round 19: 6 findings (coldread=2, assumption=1, attacker=3, citation=0), 6 without disposition — NOT ZERO. DO NOT STOP
```

6件、fold 5・refute 1。

| finding | 指摘 | 処置 |
| --- | --- | --- |
| `coldread-0` | 「間の手数1手以下」は、通った1手目のあとに2手目が拒まれた形も通す | **refuted**。hook は `matcher: "*"`(全 tool)+ `once: true`(1回で外れる)で逐語に固定され、`HOOKS-DECLARED` が block を逐語で見る。1手目を**通した**なら2手目にはもう走らないので拒否 entry 自体が生まれず、`seq=1` の行が無い形として既に赤。`once: true` の実挙動は Phase 4 の probe が測る。0手と1手を許す根拠が「transcript に残るかどうか」だけに読めたのが指摘を招いたので、その推論を comment と散文の両方に書き足した |
| `coldread-1` | `Todo tracks work.` / `Status describes current truth.` の2行は、近接規則(20字)も綴り規則も抜ける | 判定を**1語は通し、別々の2語で赤**(大小・行を問わない)の1本に単純化。path や file 名の中の語は数えない |
| `assumption-0` | 起動後の発話に `roleclash` を当てる以上、「別の一続きを貼り直す」では transcript 由来の赤は消えない | 「When it does not work」を message の頭で見分ける2本の道に書き直した |
| `attacker-0` | `Read next` も file 名が節のどこかに在るかだけを見ている | `bulletlist` で4つの案内を箇条の列として逐語照合。検査の `NEXT` が散文の4箇条と逐語一致することを実測(4/4) |
| `attacker-1` | `subs.py` は `OLDP` と `SUBS` しか見ないので、残り6つを落とした file も通る | 名前の列を順序ごと `[OLDP, NEWP, DS, SR, SC, DG, WK, SUBS]` に固定し、8つの値すべてを block と比較 |
| `attacker-2` | `q == x or q.startswith(x)` は完全一致で書いた entry まで prefix にする(`harness/global/CLAUDE.md.bak` が True) | `ours()` を起こし、`/` で終わる entry だけ prefix、それ以外は完全一致、`_dev/plan/doc-ops-skill` だけ `.` 付き派生を許す prefix(2箇所) |

### 役名判定は round 17→18→19 で3度書き直した

17 で「本文全体2語」、18 で「同じ行20字以内は大小を問わず + 全体は綴りのまま」、
19 で「大小も行も問わず別々の2語」。18 の細工はそのたびに抜け道を残し、19 で**緩める方向の
細工をやめて1本にした**。代わりに厳しさの代償(普通の英語が2語並べば赤)を認め、
そのときに何をするかを Phase 5 の「When it does not work」に書いた ── 緩めて通すのではなく
引用して owner に返す。判定を単純にして、判断を owner に返す形。

dry run:

- `roleclash` 9例 — `Todo and Status`=赤、`Todo tracks work.`+`Status describes...`=赤、4語の列挙=赤、6役1行ずつ=赤、`decisions ... archive`=赤、`archive` 単独=緑、`status` 単独=緑、path だけ(`docs/STATUS.md`,`docs/archive/`,`TODO.md`)=緑、path 1つ+非 path 1語=緑
- `ours()` 10例 — `CLAUDE.md`=True / `CLAUDE.md.bak`=False、`registry.toml`=True / `registry.toml.orig`=False、`_dev/plan/doc-ops-skill.observed.md`=True / `_dev/plan/doc-ops-skill-other/x.md`=False、ほか期待通り
- `Read next` — 検査の4 entry が散文の4箇条と逐語一致

計画は 3259行、heredoc 11本すべて `ast.parse` 緑、fence 40行(偶数)。

## round 20

```
seats-rounds doc-ops-skill-b5d9c531 round 20: 2 findings (coldread=1, assumption=0, attacker=1, citation=0), 2 without disposition — NOT ZERO. DO NOT STOP
```

2件、fold 1・refute 1。assumption と citation は2 round 続けて0。

| finding | 指摘 | 処置 |
| --- | --- | --- |
| `attacker-0` | Acceptance の散文が round 18 の判定(20字の近接 + 綴り)のままで、round 19 の書き直しに追随していない | 今の判定(大小も行も問わず別々の2語、1語は通す、path の中の語は数えない)に書き直した |
| `coldread-0` | `targets = ["claude", "codex"]` は out_of_scope の「rikachan 以外のエージェントへの展開もしない」に触れる | **refuted**。実測すると逆 ── `rika-chan` は今 `["claude", "codex"]` を宣言しており、outcome が同型と名指す `grok-ops` と `herdr-ops` も同じ2面。doc-ops は rika-chan から切り出す skill なので、`["claude"]` だけにすると **codex 面の rika-chan が今持っている6役の doc を失う**。それは展開ではなく取り下げで、「置き場所を動かすだけ」にも反する。同じ2面を宣言することが面の集合を変えない唯一の選び方 |

`coldread-0` は out_of_scope に触れる判断なので、refute の根拠(`registry.toml` の実測)を
Rejected alternatives に1項として書き足し、owner への最終報告でも挙げる ── 計画の中で
黙って決めない種類の論点。

round 18 以降、指摘の出方は 4 → 6 → 2 と落ちている。残っているのは「計画の散文が
fold に追随していない」型が中心で、判定そのものの穴は round 19 の役名判定が最後。

計画は 3260行、heredoc 11本すべて `ast.parse` 緑、fence 40行(偶数)。

## round 21

```
seats-rounds doc-ops-skill-b5d9c531 round 21: 10 findings (coldread=2, assumption=0, attacker=6, citation=2), 10 without disposition — NOT ZERO. DO NOT STOP
```

10件、fold 9・refute 1。round 20 の2件から跳ね返った round。中身は「1文字の緩さ」が6件と、
散文の追随漏れが2件。

| finding | 指摘 | 処置 |
| --- | --- | --- |
| `attacker-5` | `after.startswith(".")` が**文末の句点**まで拡張子と読み、`TODO and STATUS.` の `STATUS` を落とす | 除外を `re.match(r"\.[A-Za-z0-9]", after)` に ── `.` のあとに英数が続く形だけ |
| `attacker-3` | 節の見出しを `l.strip() == h` で当てるので、4空白以上 字下げした行(markdown では code block)も見出しになる | `l.rstrip() == h`(行頭から逐語)に |
| `attacker-0` | `first.rstrip() != "# doc-ops"` は `# doc-ops   ` で始まる本文を通す(下に正しい見出しが在れば `im` が拾って黙る) | 逐語比較に |
| `attacker-1` | `git log -S` は新しい順なので `rows[-1]`(最古)は、削除して入れ直した skill で最初の追加を掴む | `rows[0]`(最新の toggle = 今在る entry を入れた commit)に |
| `attacker-2` | relation の絞り込みで object まで見るので、同じ unit を subject に持つ余分な relation が note に流れ「ちょうど1件」が崩れても緑 | 絞り込みは subject だけ。object の判定は1件に絞れたあとに移した(そこに無かったので新設) |
| `attacker-4` | session 内の**最古**の doc-ops 起動と unit を比べるので、古い起動が1本在れば「手で書いたあとに通した」形が素通り | 比べる相手を「その marker を落とした起動」(marker の時刻以前で最新)に。候補が無い場合も赤 |
| `coldread-1` | `choice` が `doc-ops` を含むだけでは、同じ問いに**逆の**答えを書いた unit も通る | done_criteria の3面(`doc-ops` / `harness/global/CLAUDE.md` / `rika-chan`)をすべて名指すことを要求 |
| `citation-0` | 観測1の「決めないこと」が round 16 の fold より前のまま(今は起動時刻と unit の mtime を比べている) | 今の検査を書き足し、残る限界を「記録の**中身**を doc-ops が書いたかは決まらない」に改めた |
| `citation-1` | 観測3の段落が round 19 の判定に追随していない(round 20 で Acceptance だけ直していた) | 今の判定に書き直した |
| `coldread-0` | doc-ops 自身が PostToolUse hook と marker を持つのは、どの slot も求めていない | **refuted**。PreToolUse payload には「この session で別の skill が起動したか」を示す field が無く、gate は呼ばれた瞬間の情報しか持たない。done_criteria 例2「skill なしで走らせると最初の一手で拒まれる」は session をまたいで残る記録を要求する。constraint の「順序は rikachan 側の hook が担う」は**判定**の置き場所の話で、判定の**材料**まで rika-chan 側に置けとは読めない |

dry run:

- `roleclash` — `TODO and STATUS.`=赤、`It writes STATUS. It also writes TODO.`=赤、`docs/STATUS.md`+`docs/archive/` だけ=緑、`archive` 単独=緑
- marker と unit の順序 — 素直な走行=緑、古い起動+手書き+新しい起動=赤、marker より後の起動しか無い=赤
- 見出し — 逐語=一致、字下げ=不一致、行末空白=一致

### 散文の追随漏れが2 round 続けて出ている

round 20 の `attacker-0` と round 21 の `citation-0` / `citation-1` は全部同じ型 ──
**検査を直したのに、その面を語る散文を直し忘れた**。fold のたびに「この判定について
計画は他にどこで何を言っているか」を grep する手を、残りの round では先に回す。

`coldread-0` は refute だが、constraint の読みに関わる判断なので owner への最終報告で
`targets` の件と並べて挙げる ── 計画の中で黙って決めない種類の論点。

計画は 3294行、heredoc 11本すべて `ast.parse` 緑、fence 40行(偶数)。

## Round 22

```
seats-rounds doc-ops-skill-b5d9c531 round 22: 1 findings (coldread=0, assumption=0, attacker=1, citation=0), 1 without disposition — NOT ZERO. DO NOT STOP
```

| id | 所見 | 処置 |
| --- | --- | --- |
| r22-attacker-0 | `roleclash` の path 除外が `/` に**隣り合う**役名をすべて外すので、`TODO/STATUS remain the two governance ledgers.` が2役を論じたまま通る(座席は predicate を走らせて `{}` を実測) | folded |

**何を直したか。** 除外の単位を「`/` に隣り合うか」から「空白で切った token」に変えた。
token に拡張子が付いていれば file 名(`TODO.md`、`docs/STATUS.md`)。`/` が在る場合は、
`/` で切った片のうち**1つでも役名でない**ものが在れば path(`docs/archive/`、
`docs/decisions/units/`)、全部が役名なら path ではなく役の**並記**として数える
(`TODO/STATUS`)。docstring にこの抜け道と、それを塞いだ理由を実測として残した。

**dry run。** 溜まった11例を計画の heredoc からそのまま取り出して当て、11例すべてで
意図どおりの赤/緑になった ── 赤: `TODO and STATUS.` / `Todo and Status remain governance
records.` / `Todo tracks work.` + `Status describes current truth.`(2行) /
`TODO/STATUS remain the two governance ledgers.` / `the status of the sweep is clean and
the archive is old`(厳しい側に倒した既知の赤)。緑: `docs/STATUS.md` と `docs/archive/` /
`TODO.md` と `STATUS.md` / `the archive is old` / `ok` / `docs/decisions/units/` と
`docs/archive/` / 所見の無い掃除の返り。heredoc は11本すべて `ast.parse` が通り、fence は
40行(偶数)のまま。

**この round が示したこと。** `roleclash` は round 17→18→19 で三度書き直し、round 21 と
この round でさらに2度塞いだ ── 同じ判定に5回穴が見つかった。穴はいずれも「例外を
**文字の隣接**で書いた」ことから出ている(句点を拡張子と読む、`/` に触れた語を外す)。
残りの round では、例外は隣接ではなく**単位**(token・箇条・行)で書く。

## Round 23

```
seats-rounds doc-ops-skill-b5d9c531 round 23: 7 findings (coldread=0, assumption=2, attacker=5, citation=0), 7 without disposition — NOT ZERO. DO NOT STOP
```

| id | 所見 | 処置 |
| --- | --- | --- |
| r23-assumption-0 | Phase 1 の「When it does not work」が `tomllib` の無い python で「`REGISTRY-OK` の heredoc を shell pipeline に替える」と言うが、block は1本で、label を抜けば `reg != WANT` で全部が赤になる | folded |
| r23-assumption-1 | Phase 4 の Escalation 案 (a) は Phase 5 が逐語で読む `<session_id>.ran` を消し、(b) は Global Constraints と said#2 を破る ── どちらも代償が書かれていない | folded |
| r23-attacker-0 | probe が1 session につき1度しか拒ませないので、`seq` に定数 1 を書く gate が `["1"]` の判定を通る | folded |
| r23-attacker-1 | 外来 skill の免除が commit 歴の最新 toggle だけを見るので、昔消された skill をこの走行が未 commit で足し直すと、その「削除」commit を掴んで外来と判定される | folded |
| r23-attacker-2 | `choice` の判定が3語の**含有**なので、「global と rika-chan に残し doc-ops は採らない」と書いた逆の決定も通る | folded |
| r23-attacker-3 | 観測3の走査が `min(rk)`(最古の起動)から末尾までなので、同じ session の古い走行の発話まで数え、きれいな走行が赤くなる | folded |
| r23-attacker-4 | commit の分類が `any(ours(...))` だけで、持ち分でない path を**拒まない** ── 正しい subject の commit に巻き添えを混ぜても両 commit 検査を抜ける | folded |

**何を直したか。**

- **tomllib**: 差し替えをやめ、`REGISTRY-OK` の**中**に `try: import tomllib / except ImportError:`
  を置いた。解析できない python では block の在処だけ text で確かめ、`source` と `targets` は
  同じ検査が既に持っている**逐語4行一致**に任せる。散文には「何も差し替えない。抜けば
  `reg == WANT` が落ちる」と、抜けない理由ごと書いた。
- **Escalation の代償**: (a) は Phase 4 だけの差し替えではなく「Phase 5 の3観測を
  `cwd` + TTL の marker で書き直すところまでで1案」と明記(executor が片側だけ替えると
  Phase 5 が必ず落ちる)。(b) は plan 階の選択ではなく **frame の問い**なので、owner へは
  「grill に戻す必要がある」と添えて返す、と書いた。
- **seq**: probe が同じ session で**二度**拒むようにし(二度目は `tool_name` も `Read` に
  変えた)、判定を `seq == ["1","2"]`・`tool == ["Bash","Read"]` にした。定数を書く gate は
  どちらでも赤になる。gate の仕様の散文にも「数えているのが本当に連番であることは
  Phase 4 の probe が見る」を足した。
- **外来 skill の免除**: 免除の前に `HEAD:registry.toml` に entry が在ることを要求した。
  無ければ「この走行の未 commit の編集」として赤 ── observed.md が何と書いていても。
  「最新の toggle は追加の側」と述べていた注記は、その前提(HEAD に在ること)を名指す形に
  直した。
- **choice の向き**: `CHOICE_MUST` を新設し、3句を逐語で固定した
  (`the six governance roles move to skills/doc-ops` /
  `harness/global/CLAUDE.md keeps only the trigger line` /
  `rika-chan keeps only the frontmatter hook`)。名指し3語は「この作業の record か」の
  判別に残し、**向き**はこの3句で見る。Phase 5 の手順の散文にも同じ3句を書いたので、
  executor は判定が読む文字をそのまま書く。
- **観測3の窓**: 走査の範囲を「貼り付けを含む発話を挟む2つの起動の間」にした。最古の
  起動を起点にすると別の走行が混ざり、最新の起動を起点にすると汚い走行のあとに起動し
  直すだけで素通りする ── 貼り付けの在処で挟めばどちらも塞がる。貼り付けの逐語・連続性の
  検査は、その「挟む発話」を見つける手順そのものになった。貼り付けが1度目の起動より
  前に在る場合は専用の診断を出す。
- **commit の巻き添え**: `commit_range` が commit ごとに「持ち分でない path」も返すように
  し、`COMMITS-OK` と `COMMITS-FINAL-OK` の両方が、subject が正しくてもそれを載せた commit を
  赤にする。許す集合は `OURS` + `OURS` が意図的に外している日常3 path
  (`docs/TODO.md`、`docs/decisions/units|relations/`)── Phase 0 と Phase 5 が現に触るため。

**dry run。**
heredoc は11本すべて `ast.parse` が通り、fence は40行(偶数)、計画は 3396行。
`allowed()` を計画から取り出して10 path に当て、10件とも意図どおり
(`docs/TODO.md`・`docs/decisions/units/u-1.md`・`skills/doc-ops/SKILL.md`・`docs/STATUS.md`・
`_dev/plan/doc-ops-skill.observed.md` が真、`skills/grok-ops/SKILL.md`・
`harness/global/CLAUDE.md.bak`・`README.md`・`docs/archive/old.md` が偽)。
観測3の窓は、汚い走行1と きれいな走行2 が同じ session に在る作り物の transcript で確かめ、
走査が走行2だけに掛かることを見た(貼り付けが走行1のものなら、逆に走行1だけが掛かる)。

**この round が示したこと。** 7件のうち5件が「**1件しか作らない probe / 1つしか見ない述語**で
複数件の約束を検証していた」形だった(`seq` 1件、toggle 1本、名前の含有、起動1つ、`any` 1つ)。
約束が「N 件について成り立つ」形なら、検査も N 件を作って見る ── 残りの round では、
判定を書くときに「この約束は何件について言っているか」を先に数える。

## Round 24

```
seats-rounds doc-ops-skill-b5d9c531 round 24: 9 findings (coldread=0, assumption=3, attacker=6, citation=0), 9 without disposition — NOT ZERO. DO NOT STOP
```

| id | 所見 | 処置 |
| --- | --- | --- |
| r24-assumption-0 | Phase 0 の `RECORDS-OK` も `tomllib` を無条件に読むので、3.11 未満の復旧路はそこで止まる | folded |
| r24-assumption-1 | round 23 で足した ImportError 分岐が `row = None` を作るのに、`set(row)` が無条件で `TypeError` になる | folded |
| r24-assumption-2 | Phase 4 の `SKILLS-DELTA-DOC-OPS` も同じく `tomllib` を無条件に読む | folded |
| r24-attacker-0 | 同上を攻撃側から ── 正しい registry block が `TypeError` で赤になる | folded |
| r24-attacker-1 | 3件の test を名前で走らせるだけでは、**中身の空な test** でも Phase 1 が緑になる | folded |
| r24-attacker-2 | `STEPS-RENUMBERED` が SKILL.md 全体の番号行を数えるので、節の外に番号付き箇条が1つ在るだけで正しい走行列が赤になる | folded |
| r24-attacker-3 | 観測の床が「rika-chan/SKILL.md に触れた**最後**の commit」なので、COMMITS-OK が免除しうる外来 commit が床を後ろへ動かす | folded |
| r24-attacker-4 | 貼り付けの在処を `next(...)` で**最初の1つ**に決めるので、同じ text が起動前にも出ていると正しい貼り付けが落ちる | folded |
| r24-attacker-5 | `OURS` の `tests/` が広すぎて、round 23 の巻き添え検査が無関係な test file を見逃す | folded |

**tomllib の4件は1つの形に畳んだ。** round 23 の私の fold(検査の中に迂回路を作る)は、
同じ迂回路を3箇所に配って回る道で、しかも1箇所目で `row = None` の穴を開けていた。
代わりに **Phase 0 の block 冒頭で版を1度だけ確かめ**、足りなければ理由と現在の版を出して
exit 1 にした。迂回路を配らない理由も計画に書いた ── 各 block の末尾が `reg == WANT` で
検査の顔ぶれを見るので、1つだけ外部 command に差し替えると必ず赤になる。`REGISTRY-OK` は
素の `import tomllib` に戻り、`set(row)` の手前に早期 return が在るので `None` は届かない。
実測: この機械の `python3` は 3.14.7。

**test が何も見ていない可能性は、mutation で塞いだ。** 3件それぞれを、`skillctl.py` の
当該箇所を**元に戻した写し**で1度ずつ走らせ、**赤になること**を要求する。
1件目は `"hooks",` を tuple から抜く、2件目は `"compatibility",` を足す(握りつぶしが
広がった世界)、3件目は `if not _only_unexpected_allowed_keys(message):` を `if False:` に
する(無条件に飲む世界)。写しは `scripts/` と `tests/` を tmpdir に置いたもので、
`tests/test_skillctl.py` が `Path(__file__).parents[1] / "scripts" / "skillctl.py"` を読む
作りなので自足する。**機構そのものを実測した**: 写しの中で既存の
`test_allowed_frontmatter_keys_pass` が緑(exit 0)、`ALLOWED_FRONTMATTER_KEYS` から
`"metadata",` の1行を落とすと赤(exit 1、`FAILED (failures=1)`)。3件目は外部 validator の
在る機械でしか意味を持たないので、無い機械では mutant を要求せず stderr に1行残す ──
走らなかった test は「落ちなかった」のではなく「何も言っていない」。

**残る3件。** `STEPS-RENUMBERED` は `## 走行` の節から次の `## ` までに走査を絞った。
観測の床は「path に触れた最後の commit」ではなく「subject が `(phase 4)` の commit」に
なり、無ければ None。貼り付けの在処は**すべての出現**を候補にし、起動に挟まれるものだけを
走行と認めて、その窓の union を走査する ── 同じ返りが二度出ているなら、どちらの走行も
6役を喋っていないことが要る。`OURS` の `tests/` は `tests/test_skillctl.py` の1本に絞った。

**dry run。** heredoc は11本すべて `ast.parse` が通り、fence は40行、計画は 3484行。
`allowed()` は `tests/test_skillctl.py` を真、`tests/test_other.py` を偽にする。
貼り付けの窓は、起動前の写し・汚い走行・きれいな走行が混じる作り物の transcript で、
起動前の写しだけが落ち、残る2窓が走査されることを見た。
**そして `STEPS-RENUMBERED` の私の最初の正規表現は間違っていた** ── 見出し行の残りを
`.*$` で取ったため `re.S` が改行まで飲み、走行列が `[]` になった。dry run がそれを出し、
`[^\n]*` に直してから、今日の SKILL.md で `['0','0.1','0.5','1'..'9']`、節の外に囮の
番号付き箇条を足しても同じ、見出しが無ければ専用の診断、の3点を実測した。

**この round が示したこと。** 9件のうち4件は **round 23 の私の fold が作った穴**だった
(迂回路を1箇所だけに作る、`row = None`、巻き添え検査の `tests/` prefix)。round 16 と
round 21 に続いて3度目で、形も同じ ── **fold が新しい分岐を作ると、その分岐は誰にも
検査されていない**。残りの round では、fold が分岐を増やすなら、その分岐を通る走行を
dry run で1度必ず走らせる(今回 `STEPS-RENUMBERED` と mutation 機構はそれで助かった)。

## Round 25

```
seats-rounds doc-ops-skill-b5d9c531 round 25: 3 findings (coldread=2, assumption=1, attacker=0, citation=0), 3 without disposition — NOT ZERO. DO NOT STOP
```

| id | 所見 | 処置 |
| --- | --- | --- |
| r25-coldread-0 | Global Constraint「走行中に計画 file を書き換えない」を、どの Validation も見ていない ── 未 commit の変更しか見ない検査は commit された違反を素通りし、計画 file は Phase 0 の Targets なので commit 検査でも持ち分の中 | folded |
| r25-coldread-1 | commit 検査が全 Phase の Targets の**和**しか持たないので、ある Phase の commit に別 Phase の Target を混ぜても通る | folded |
| r25-assumption-0 | Phase 0 の回復手順に、round 24 で置いた版 guard と矛盾する「`tomllib` が無ければ grep で作る」が残っていた | folded |

**何を直したか。**

- **計画 file の凍結**: `plan_frozen()` を足し、Phase 0 の commit に在る計画 file の blob と
  HEAD の blob を比べる。1 byte でも違えば赤で、直す道は計画の編集ではなく observed.md か
  owner ── それは Global Constraints の1番が元から書いている道で、今回その1番の文に
  「これは `COMMITS-OK` と最終 step が blob で見る」を足した。検査は Phase 5 の block と
  最終 step の両方に置いた(最終 step は別 script なので、helper も写す)。
- **Phase ごとの Targets 表**: `PHASE_TARGETS`(6 Phase)を足し、`allowed()` と `DAILY` を
  捨てた。`commit_range` は path をそのまま持ち帰り、**subject の phase 番号が決まってから**
  その Phase の表で余分を判定する。`git mv` は移動元も移動先も `--name-only` に出るので、
  Phase 1 の行には移動**元**の4 path も入れた。Commit 節の散文も同じことを言うように直した。
- **矛盾した回復手順**: Phase 0 の「`tomllib` が無ければ grep で作る」を削り、「ここには
  道が無い、block は冒頭で止まっており owner へ返す」に替えた。round 24 の fold が
  **別の場所に残した古い道**で、round 23・24 と同じ形(判定を直して散文を直し切らない)。

**dry run。** heredoc は11本すべて `ast.parse` が通り、fence は40行、計画は 3621行。
`PHASE_TARGETS` は計画自身の `**Targets**:` block から機械で抜いた path 全部を覆い
(6 Phase・未被覆 0件)、他 Phase の path は落ちる(`harness/global/CLAUDE.md` は Phase 3 で真、
Phase 2 で偽。`README.md` は Phase 0 で偽)。block をまたいで使う名前
(`plan_frozen` / `in_phase` / `PHASE_TARGETS` / `ours`)が、使われている block の中で
定義されていることも機械で確かめた ── 最終 step は独立した script なので、写し忘れると
`NameError` で落ちる(最初の fold で現に写し忘れ、この検査で見つけた)。

**この round が示したこと。** 3件とも「**約束は散文に在るのに、検査がそれを見ていない**」
形だった(計画 file の凍結、Phase ごとの staging、そして古い回復手順)。round 24 までの
主題は「検査が緩い」だったが、ここでは検査が**存在しない**。残りの round では、
Global Constraints と Commit 節の箇条を1つずつ取り、それを見る検査の名前を挙げられるか
数える ── 挙げられないものが次の穴になる。

## Round 26

```
seats-rounds doc-ops-skill-b5d9c531 round 26: 4 findings (coldread=0, assumption=1, attacker=3, citation=0), 4 without disposition — NOT ZERO. DO NOT STOP
```

| id | 所見 | 処置 |
| --- | --- | --- |
| r26-attacker-0 | `EXTRACTS-VERBATIM` が `splitlines()` で比べるので、末尾の改行を1 byte 落とした抽出が「逐語」として通る | folded |
| r26-attacker-1 | `HOOKS-DECLARED` も同じ ── 末尾の改行を削る書き換えが diff に出ず、「足しただけ」が空文になる | folded |
| r26-attacker-2 | `COMMITS-FINAL-OK` は commit が**載せた** path しか見ないので、検証が緑でも staging し忘れた変更が残ったまま走行が終われる | folded |
| r26-assumption-0 | Phase 2 が「owner 裁定は Phase 5 の decisions unit で surface する」と自分の散文にだけ書いており、Phase 5 の Interfaces も手順もそれを知らない | folded |

**改行の2件。** どちらも `splitlines(keepends=True)` に替えた。`EXTRACTS-VERBATIM` は
見出しも `head + "\n"` で比べ、差が行末だけのときは message でそう言う。`HOOKS-DECLARED` は
opcode の判定を行末込みで取り、`added` の側だけ `rstrip("\n")` して固定 block との比較を
そのままにした。**実測**: 素の `splitlines()` では、`skills/rika-chan/SKILL.md` の末尾の改行を
削っても opcode が**1つも出ない**(「insert だけ」が空虚に真になる)。`keepends=True` では
`replace` として出て赤になり、本物の行追加は今までどおり `insert` だけ。`repo-shape.md` の
抽出でも、逐語=一致、改行だけ落とす=不一致(行末だけの差と報告)、1字変える=不一致
(行末だけの差ではないと報告)の3点を見た。

**載せ忘れ。** 最終 step が、Phase 5 の commit のあとに `git status --porcelain -z`
(追跡外の新 file も含む)を掃き、`ours()` が持ち分と認める path が1つでも残っていれば赤に
する。他 session の path は素通し ── この計画の責任の外。**実測**: 今日のとても汚い作業 tree
(120件超)で、掃き出されるのはこの計画の持ち分 21件ちょうど。

**Phase をまたぐ義務。** Phase 2 の「When it does not work」は、owner 裁定を
`repo-rulings.md` に残したとき、その事実を Phase 5 の decisions unit で surface すると
2度書いている。Phase 5 側にはその記述が無く、Phase しか見ない executor には届かない。
Phase 5 の Consumes と unit の手順に義務を書き、`LEDGER-GREW` が `observed.md` の
`phase 2: owner ruling kept at <path> ::` 行を読んで、その `<path>` が unit の本文に
在ることを要求する ── **行が在るときだけ**要求するので、その道を通らなかった走行に
書かせることはない。

**dry run。** heredoc は11本すべて `ast.parse` が通り、fence は40行、計画は 3667行。

**この round が示したこと。** 3件は「比較の**単位**が粗い」形(行末を落とす `splitlines`、
載せた path しか見ない commit 検査)で、round 22 に書いた「例外は隣接ではなく単位で書く」の
裏返し ── **比較も単位で書く**。1件は round 25 の主題(散文に在る約束を検査が見ていない)の
Phase をまたぐ版で、しかも「書いた側の Phase では正しく、受け取る側の Phase に届いていない」。
残りの round では、ある Phase の散文が**別の Phase に**義務を渡している箇所を grep で洗い、
受け取る側の Interfaces に同じ文が在るかを1つずつ確かめる。

## Round 27

```
seats-rounds doc-ops-skill-b5d9c531 round 27: 2 findings (coldread=1, assumption=0, attacker=1, citation=0), 2 without disposition — NOT ZERO. DO NOT STOP
```

| id | 所見 | 処置 |
| --- | --- | --- |
| r27-coldread-0 / r27-attacker-0 | round 26 で足した載せ忘れの掃き出しが `ours()` を使っているが、`OURS` は `docs/TODO.md` と decisions の2 dir を**わざと**外しているので、done_criteria の成果物を commit し忘れたまま緑になる | folded(2件とも同じ欠陥) |

**何を直したか。** `ours()` を広げる道は取らなかった ── 広げると、別 session が同じ
走行中に足した ledger の1件でこの計画が赤くなる(`OURS` がその3つを外している理由は
そこに書いてある)。代わりに、その3つだけを **HEAD の側から**数える検査を最終 step に
足した: この計画の question を逐語で持つ unit が HEAD にちょうど1件、その unit を
`- subject:` に持つ relation がちょうど1件、`docs/TODO.md` の HEAD から P1 の行が消えて
いること。作業 tree を見る `LEDGER-GREW` と `OBSERVED` は staging を忘れても緑になるので、
ここだけは commit の側から数え直す。最終 step の散文にも同じことを書いた。

**dry run。** heredoc は11本すべて `ast.parse` が通り、fence は40行、計画は 3705行。
今日の repo で: HEAD の unit は323件、この計画の question を持つものは0件(まだ走って
いないので正しい)。`- subject:` の正規表現は、HEAD に在る relation 3件それぞれについて
**その1件だけ**を引き当てた。`docs/TODO.md` は HEAD から読める。

**この round が示したこと。** 欠陥は round 26 の私の fold が持ち込んだもので、原因は
**既に在る述語を、それが作られた目的と違う問いに使い回した**こと ── `ours()` は
「外来 commit の見分け」のために意図的に穴を持つ集合で、「載せ忘れの見張り」には
その穴がそのまま抜け道になる。残りの round では、述語を流用するときに
「この述語は何のために**何を外している**か」を docstring から読んで、流用先でその穴が
問いになっていないか1つずつ確かめる。

## Round 28

```
seats-rounds doc-ops-skill-b5d9c531 round 28: 4 findings (coldread=0, assumption=2, attacker=2, citation=0), 4 without disposition — NOT ZERO. DO NOT STOP
```

| id | 所見 | 処置 |
| --- | --- | --- |
| r28-assumption-0 | commit 前の Phase ごと staging 判定が `PHASE_TARGETS` しか見ないので、Global Constraints の1番の道(observed.md に1行書いて Targets の外の path を足す)を通った走行が必ず赤になる | folded |
| r28-assumption-1 | 同じことが最終 step の copy にも在る | folded |
| r28-attacker-0 | `CLEAN` が `docs/TODO.md` を丸ごと除外し、`TODO-PLANTED` は行の有無しか見ないので、同じ commit で他の行を消しても通る | folded |
| r28-attacker-1 | `suffix.strip() != want.strip()` が、doc-ops の block の後ろに別 session が足した skill block まで赤にする ── 2行上の注記は「それは赤にしない」と言っている | folded |

**回復路を判定が知らなかった件(2件)。** round 25 で足した Phase ごとの staging 判定は、
Global Constraints の1番を読んでいなかった ── 1番は「その Phase の『When it does not work』が
**見つけ方の label** を名指しているときに限り、Targets の外の path を足してよい。足したら
`observed.md` に `phase <n>: added <path> (found by <LABEL>)` を1行書く」と定めている。
両方の commit 検査に `observed_adds(n)` を足し、その行が名指した path だけを免除する。
任意の path を通す抜け道にはならない ── 読むのは `(found by <LABEL>)` まで揃った形だけで、
免除した事実は file に残る。診断 message にもこの道を書いたので、赤を見た executor が
「計画を書き換える」以外の出口を知る。Commit 節の散文も同じことを言うように直した。

**TODO の1行。** `TODO-PLANTED` が HEAD との差も見るようにした ── 差が **insert だけ**で、
足された行が**この計画の TODO 行ちょうど1本**であること(行末込みで比較)。`CLEAN` が
この file を丸ごと除外しているので、ここで見なければ Phase 0 で誰も見ていない。

**registry の後ろ。** 足された部分を table ごとに割り、`[skills.doc-ops]` の table が
ちょうど1つで逐語一致、`[skills.*]` でない塊が在れば別に報告する形にした。丸ごと1本の
文字列比較は、**すぐ上の注記が「赤にしない」と言っている**別 session の block を赤にして
いた ── 判定と、その2行上の注記が食い違っていた。

**dry run。** heredoc は11本すべて `ast.parse` が通り、fence は40行、計画は 3769行。
registry: 自分だけ/自分+別 block/別 block+自分 は緑、key を1つ足す・値を1字変えるは赤、
table でない文字列は別枠で報告。TODO: 正しい1行挿入は insert だけ・追加1行、隣の行を消すと
insert だけではなくなり、2行足すと追加が2本になる(実物の `docs/TODO.md` で実測)。
`observed_adds` は `(found by RIKA-CLEAN)` / `(found by NO-LIVE-OLD-PATH)` を該当 Phase に
だけ返し、`(found by nothing)` は読まない。

**この round が示したこと。** 4件のうち3件は「**計画の散文が定めた例外を、あとから足した
検査が知らない**」形だった(回復路2件、registry の注記1件)。round 25 の「散文に在る約束を
検査が見ていない」の裏 ── こちらは**検査が散文より厳しい**。残りの round では、検査を
足したら、その検査が触る対象について計画が「許す」と書いている箇所を grep してから
閉じる(round 21 に書いた手を、禁止だけでなく**許可**の側にも当てる)。

## Round 29

```
seats-rounds doc-ops-skill-b5d9c531 round 29: 4 findings (coldread=0, assumption=0, attacker=4, citation=0), 4 without disposition — NOT ZERO. DO NOT STOP
```

| id | 所見 | 処置 |
| --- | --- | --- |
| r29-attacker-0 | `HOOKS-DECLARED` が空行を `added` から捨てるので、両 SKILL.md のどこにでも空行を足せる ── Acceptance の「足された行は hooks block に尽きる」が空文になる | folded |
| r29-attacker-1 | `docs/STATUS.md` の挿入判定が中の空行を捨てるので、空行で割った複数段落が「1段落」として通る | folded |
| r29-attacker-2 | 観測1が削除行1本の有無しか見ないので、`git diff` の貼り付けなしに手書きの1行で通る | folded |
| r29-attacker-3 | round 27 で足した HEAD 側の record 数えが基線との差を取らないので、基線時点で同じ問いを引用する unit が在る branch では正しい走行が赤になる | folded |

**空行の2件。** どちらも「空白は意味を持たない」という扱いが、**行の増減そのものを見る
判定**の中で抜け道になっていた。`HOOKS-DECLARED` は空行も足された行として数える
(固定した hooks block に空行は無いので、偽の赤は出ない)。`STATUS.md` は、挿入の
**最初の非空行と最後の非空行の間**に空行が在れば赤 ── 挿入の前後の空行は位置合わせなので
許す。実測: `['', 'a b c', '']` は通り、`['', 'a b c', '', 'd e f', '']` は赤。

**貼り付けの骨。** 観測1は `git diff -- docs/TODO.md` の出力そのものを求めているので、
削除行に加えて diff の骨 ── `diff --git a/docs/TODO.md b/docs/TODO.md`(または `--- a/` と
`+++ b/` の両方)と hunk header ── を要求する。実測: この repo の本物の `git diff` は
両方を満たし、削除行だけの手書きはどちらも満たさない。

**私の round 27 の fold の穴。** HEAD の unit を全部数えていたので、基線の時点で同じ問いを
引用する unit が在れば正しい走行が2件と数えられて赤になる。両方の数えを
`_dev/plan/doc-ops-skill.baseline.records.txt`(HEAD から読む)との差集合に絞った ──
`LEDGER-GREW` が新 record を特定するのと同じ方法。基線 file が読めなければそれ自体を診断に
出す。

**dry run。** heredoc は11本すべて `ast.parse` が通り、fence は40行、計画は 3807行。

**この round が示したこと。** 4件のうち3件は「**空白や1行を『意味が無い』として捨てた**」
形(空行2件、diff の骨1件)── 捨てた瞬間に、その捨て方が仕様になる。残る1件は前 round の
私の fold の穴で、round 24・26・27 と同じ「新しく足した検査が、既に在る特定の仕方
(基線との差集合)を使っていない」形。残りの round では、**同じことを既に測っている検査が
在るなら、その測り方をそのまま使う**(独自に数え直さない)。

## Round 30

```
seats-rounds doc-ops-skill-b5d9c531 round 30: 2 findings (coldread=0, assumption=0, attacker=2, citation=0), 2 without disposition — NOT ZERO. DO NOT STOP
```

| id | 所見 | 処置 |
| --- | --- | --- |
| r30-attacker-0 | Phase 4 の probe が `refusals.log` の空行を飛ばすので、正しい行の間に空行を書く gate が「拒否1回につき1行」を満たしたことになる | folded |
| r30-attacker-1 | 最終 step の unit 特定が blob 全体から問いを探すので、問いを**引用しただけ**の別の新 unit が、commit から落ちた本物の身代わりになる | folded |

**log の形。** 空行の読み飛ばしと行ごとの `strip()` を外し、`refusals.log` の**全行**が
拒否行そのものであることを要求した。同時に、飛ばした行と元の行を `zip` していたための
**取り違え**も消えた ── 空行が1本在るだけで、診断が別の行を名指していた。実測: 正しい2行は
通り、間の空行は `''` として、空白で前後を埋めた行はそのままの形で名指される。

**unit の特定。** 最終 step も `LEDGER-GREW` と同じ見方にした ── `- question:` の値が逐語
一致で、`- choice:` が計画の固定した3句を全部持つこと(record の field 解析は最終 step 用に
写した)。実測: 本物(問い+3句)は真、問いを別の field で引用しただけは偽、問いは正しいが
句が1つだけは偽。

**dry run。** heredoc は11本すべて `ast.parse` が通り、fence は40行、計画は 3834行。

**同じ形を計画全体に当てた(この round の中で)。** 空白を捨てる書き方を 11本の heredoc
全部から grep し、16箇所を1つずつ読んだ。判定ではなく**位置を探す**ための `strip()`
(見出しの行探し、箇条の折り返しの畳み、registry の table 割り、hot path 行の一致)は
そのまま。1箇所だけ同じ穴だった ── Phase 5 の `refusals.log` の検め(`if l.strip() and not
ROW.match(l.strip())`)で、Phase 4 の probe と同じく空行を飛ばし、前後の空白を許していた。
座席が名指したのは Phase 4 の1箇所だけだったが、**同じ round の中で**両方を閉じた。

**この round が示したこと。** 2件とも round 29 の2つの主題がそのまま残っていた場所だった ──
「空白を捨てる」と「既に在る特定の仕方を使わずに数え直す」。round 29 で両方を言語化して
いたのに、**同じ走行の中の別の場所**には当てていなかった。残りの round では、ある形の穴を
塞いだら、その形を計画全体に grep で当ててから次に進む(1箇所ずつ直すと、次の round が
同じ形を別の場所で見つける)。

## round 31

```
seats-rounds doc-ops-skill-b5d9c531 round 31: 3 findings (coldread=0, assumption=0, attacker=3, citation=0), 3 without disposition — NOT ZERO. DO NOT STOP
```

| id | 指摘 | 処置 |
| --- | --- | --- |
| r31-attacker-0 | `observed_adds` の `(found by [A-Z][A-Z0-9-]*)` は任意の全大文字語を通す。計画が名指している label は `RIKA-CLEAN` と `NO-LIVE-OLD-PATH` の2つだけなので、`(found by ANYTHING)` と1行書けば Targets の外の任意の path が commit 検査を素通りする | folded |
| r31-attacker-1 | 最終の掃き出しは `ours()` を使うため `docs/TODO.md` と `docs/decisions/units|relations/` を見ず、続く検査は HEAD しか見ない。commit のあとに tree で TODO の行を戻しても、record を書き換えても `COMMITS-FINAL-OK` は緑 | folded |
| r31-attacker-2 | 載った relation を `subject` だけで名指し、`type`/`object`/`provenance`/言語を HEAD 側で読み直さない。正しい姿を tree に置いたまま別の姿を stage すれば `LEDGER-GREW` も最終検査も両方通る | folded |

**直したもの**

- `OBSERVED_LABELS = {"2": ("RIKA-CLEAN",), "5": ("NO-LIVE-OLD-PATH",)}` を置き、`observed_adds` は
  その Phase について計画が名指した label しか読まない。道の無い Phase は空集合を返す。
  同じ wildcard を Phase 2・Phase 5 の面内 reader でも閉じ(`RIKA-CLEAN` / `NO-LIVE-OLD-PATH` を
  綴りで当てる)、`COMMITS-OK`・`COMMITS-FINAL-OK` の stray message は、道が在る Phase では
  その label を名指し、道の無い Phase では「これは計画の穴なので止めて owner に返す」と言う
  ── 効かない行を書かせる指示を message 自身が出さないように。Global Constraints の1番に
  「その道を持つ Phase は2つだけ、label も固定」を書き足した。
- 閉じた結果、Phase 1 の Targets に在った `_dev/plan/doc-ops-skill.observed.md` は
  **どの道も書かない**宙吊りの Target になった(Phase 1 の「When it does not work」は label を
  1つも名指していない。Phase 4 が書くのは `foreign skill ...` 行で、`added` の道ではない)。
  Targets・`PHASE_TARGETS["1"]`(2箇所)・Interfaces・Phase 5 側の「Phase 1・2・4 が作る」から
  外した。
- `COMMITS-FINAL-OK` に、`ours()` から**わざと**外した3つについて tree 側の検査を足した ──
  `docs/TODO.md` は tree にも P1 の行が戻っていないこと(file が消えていないこと)、
  この走行の unit と relation は tree の姿が HEAD と1 byte 違わないこと。他 session が同じ
  file に足す未 commit の行は見ない ── それが `OURS` から外した理由そのものなので、
  この計画自身の産物だけに絞った。
- 1件に絞れた record を HEAD の側で読み直す: relation の `type` == `supersedes`、
  `object` == `d-ah-20260918-004`、両 record の `provenance` が `model=` を含むこと、
  両 record の全行が ASCII の外の字母を持たないこと。`confirmation` の36 label は
  **数え直さない** ── 上の「tree と HEAD が同じ」が `LEDGER-GREW` の判定をそのまま HEAD へ
  運ぶので、二度目の数え方を作らない(round 29 の教訓)。

**dry run**

- `observed_adds`: 11 例。`phase 2 … (found by RIKA-CLEAN)` は通り、`ANYTHING`・
  `NO-LIVE-OLD-PATH`(Phase 2 で)・`RIKA-CLEANX`・`XRIKA-CLEAN` は通らない。`phase 5` 側は
  `NO-LIVE-OLD-PATH` だけ通る。`phase 1` / `phase 4` の行はどんな label でも空集合。
  2行同居で Phase ごとに正しく分かれること、file が無いときに空集合を返すことも確認。
- stray message: `lab` が在る側(Phase 2・5)と無い側(Phase 1・3)の4通りを両 block で出力。
- HEAD 側 record 検査: 正常・`type` 違い・`object` 違い・`model=` 無し・日本語行・
  tree が HEAD と違う・tree から消えた、の7通りを実行して message を確認。
- TODO の tree 検査: 行が消えている / 行が戻っている / file が無い の3通り。
- 計画全体: heredoc 11本すべて `ast.parse` 通過、fence 40、3914 行。block をまたぐ名前
  (`OBSERVED_LABELS` を含む)の定義漏れ無し。

**この round が示したこと**

正規表現の文字クラスは、そこに**計画が許した集合**が書いてあるときだけ検査になる。
`[A-Z][A-Z0-9-]*` は「label の形」を書いただけで、「どの label か」は書いていない ──
形しか書いていない照合は、免除の側に置くと免除の発行権を走行に渡すのと同じ。
round 22 の「例外は unit で書く」の続きで、今度は **unit の中身**の話:
単位を決めたら、その単位が取り得る値の集合も計画が名指す。
そして、集合を閉じたら**閉じた側から計画を読み直す** ── 今回はそれで Phase 1 の
宙吊りの Target が出た。検査を締めると、その検査が読まない指示が計画の中に残る。

## round 32

```
seats-rounds doc-ops-skill-b5d9c531 round 32: 5 findings (coldread=1, assumption=2, attacker=2, citation=0), 5 without disposition — NOT ZERO. DO NOT STOP
```

| id | 指摘 | 処置 |
| --- | --- | --- |
| r32-attacker-0 | round 31 で label は閉じたが path は `(\S+)` のまま。`RIKA-CLEAN` が走査するのは `skills/rika-chan/` だけなのに、その外の path を名指した行が Phase 2 の免除として通る | folded |
| r32-attacker-1 | 同じ穴の Phase 5 側。`NO-LIVE-OLD-PATH` の免除行が out_of_scope の lane(`contracts/grok-ops*` 等)や凍結記録を名指しても通り、`SUBS-EXACT` と commit 検査がそこの書き換えを承認してしまう | folded |
| r32-assumption-0 | 「`scripts/check.py` が無ければ4段を直接並べる」という回復手順は実行できない ── block 末尾の `reg == WANT` が `CHECK-OK` を必須にしているので、外部で4段を走らせても Phase 0 は緑にならない | folded |
| r32-assumption-1 | 同じ形。「古い git なら行単位で読む」という回復手順は step 1 の parser しか直さず、`CLEAN` も Phase 5 の最終掃き出しも `-z` のままなので、手順が名指した条件のまま Phase 0 が終われない | folded |
| r32-coldread-0 | Phase 1 は claude と codex の両面に配るのに、done_criteria の拒否を観測するのは Claude Code の hook と `~/.claude` の transcript だけ ── codex 面(`~/.agents/skills/rika-chan`)の最初の一手は誰も観測しない | folded |

**直したもの**

- 免除を **path の範囲**でも閉じた。`OBSERVED_SCOPE = {"2": ("skills/rika-chan/",), "5": None}`、
  加えてどの label でも通さない2組 ── out_of_scope の lane(`skills/grok-ops/`・
  `skills/herdr-ops/`・`contracts/grok-ops`・`contracts/herdr-ops`)と凍結記録の prefix
  (`docs/decisions/units/`・`docs/decisions/relations/r-`・`docs/decisions/20`・
  `docs/archive/`・`_dev/plan/`・`.worktrees/`)。3つの reader(Phase 2 の面内、Phase 5 の
  面内、commit 側 `observed_adds` 2本)すべてに当て、Global Constraints の1番にも書いた。
  out_of_scope の lane を外すのは、そこが Phase 5 の「When it does not work」が
  **止めて owner に返す**と決めた先だから ── 1行書いて通す先ではない。
- `CHECK-OK` の迂回路を label の**中**へ移した。`scripts/check.py` が無ければ、その4段
  (`scripts/check.py:16-19` の逐語)を直接並べる。散文の側で command を差し替える道は
  `reg == WANT` が塞いでいるので、散文はそう書かないように直した。Phase 5 の
  `FINAL-CHECK-OK` にも同じ迂回路を置いた ── 片方だけだと、Phase 0 が4段で緑になった
  走行が Phase 5 で必ず赤になる。
- `--porcelain -z` は迂回路を作らず、step 1 の block 冒頭で probe して止める形にした
  (rename record の形が `-z` と行 mode で違うので、3箇所に別々の parser を置くと
  読み方が割れる)。probe の stdout はそのまま precondition の parse に使う。
- codex 面について、計画が**主張しないこと**を明示した。Phase 4 の Produces は
  「Claude Code の面で拒まれる状態」と書き、codex 面は同じ正本の symlink が配られる
  ところまで(`SYMLINK-OK`)と限った。根拠: `~/.agents/skills` はこの repo が
  読み取り専用の消費者と決めた面(`docs/decisions/2026-07-19-opencode-hardening.md:8`、
  `docs/STATUS.md:88`)で、`grep -l '^hooks:' skills/*/SKILL.md` は空 ── そこで hook が
  走ると主張する根拠がこの repo に無い。「codex 面にも gate を足す」を採らなかった案に
  可視条件つきで足し、選ぶなら新しい frame として grill に返すと書いた。owner 報告の
  判断事項(a)にも載せる。

**dry run**

- 免除の path 範囲: `observed_adds` 12 例(Phase 2 は rika-chan 内だけ通り、`harness/global/`・
  `docs/decisions/units/`・`skills/grok-ops/` は落ちる。Phase 5 は `docs/STATUS.md` と
  rika-chan 内が通り、`contracts/grok-ops`・`skills/herdr-ops/`・`_dev/plan/`・`docs/archive/`・
  `docs/decisions/relations/r-`・`.worktrees/` が落ちる)。面内 reader も Phase 2 で2例、
  Phase 5 で5例。
- `CHECK-OK` / `FINAL-CHECK-OK`: `subprocess.run` を差し替えて、check.py が在る/無い ×
  戻り値 0/1 の4通りを両 label で実行。在れば1 command、無ければ4段がその順で走り、
  赤の数が 1 / 4 になることを確認。
- `CHECK-OK` / `FINAL-CHECK-OK` を**実 command で**も1回ずつ両分岐回した ── `check.py` を
  在ると見せた側も、無いと見せて4段を直接走らせた側も、両 label とも緑。迂回路が
  「走る」だけでなく、この repo で実際に**通る**ことまで確かめた。
- `-z` probe: 実 repo(rc=0、stdout 4675 byte をそのまま parse に渡す)と git repo でない
  directory(rc=128、message を出して exit 1)。
- 計画全体: heredoc 11本すべて `ast.parse` 通過、fence 40、4004 行。Phase 5 の `WANT` と
  登録順で `FINAL-CHECK-OK` が最後のまま(`shell()` から `@label` に変えても顔ぶれは不変)。

**この round が示したこと**

免除は **2つの軸**を持つ ── 誰が見つけたか(label)と、どこの話か(path)。round 31 で
片方を閉じたとき、もう片方が開いたままなのを見落とした。鍵が複合なら、閉じるのは
鍵全体であって、思い出した field ではない。
そして回復手順は、**それを実行したあとに Phase が緑になるところまで**辿ってから書く。
「A が無ければ B をせよ」は、B をしたときに Phase の Validation が何を要求するかまで
見ないと、条件を名指しただけの行き止まりになる ── 今回は2件ともその形だった
(round 28 の「検査が散文より厳しい」の裏返しで、今度は**散文が block より緩い**)。
codex 面の件は3つ目の形: 計画が**測っていない**ことを、読む側が測ったと読める書き方に
なっていた。範囲は、広げるか、書くかのどちらかで、黙っては済まない。

## round 33

```
seats-rounds doc-ops-skill-b5d9c531 round 33: 2 findings (coldread=0, assumption=1, attacker=1, citation=0), 2 without disposition — NOT ZERO. DO NOT STOP
```

| id | 指摘 | 処置 |
| --- | --- | --- |
| r33-assumption-0 | Phase 5 の免除 scope が `None`(out_of_scope と凍結記録以外は全面)なので、`NO-LIVE-OLD-PATH` が Phase 3 の出力(`harness/global/CLAUDE.md`・`harness/generated/AGENTS.md`)を出したら、Phase 5 が免除で書き換えられる ── Phase 3 が byte 単位で固定した形と矛盾する | folded |
| r33-attacker-0 | `quick_validate.py` は unexpected-key を見た時点で return するので、`hooks:` を持つ skill に対する苦情は常に key の1件。苦情を握りつぶす実装では、その skill の angle bracket や TODO placeholder が**一度も検査されない**。`HOOKS-TEST-OTHER` の fixture は hooks 無しなので、この false green を検出できない | folded |

**直したもの**

- `PHASE3_FIXED = ("harness/global/CLAUDE.md", "harness/generated/AGENTS.md")` を、どの label
  でも免除にならない集合として3つの reader すべてに足した。理由は形が固定されていること
  (`TRIGGER-EXACT`・`GLOBAL-SHAPE-OK`・`RENDER-OK`)と、`AGENTS.md` が `render_harness.py` の
  生成物であること ── 直し方は手で書き換えることではない。Phase 5 の「When it does not work」に、
  この2つが出たら**止めて owner に返す**(可視条件つき)を書いた。Global Constraints の1番にも。
- 外部 validator の扱いを「握りつぶす」から「**複製でもう一度通す**」へ変えた。実測で裏を取った:

  | frontmatter | description | validator |
  | --- | --- | --- |
  | `hooks:` 無し | `Demo skill for tests.` | exit 0 `Skill is valid!` |
  | `hooks:` 無し | `Demo <skill> for tests.` | exit 1 `Description cannot contain angle brackets` |
  | `hooks:` 有り | `Demo skill for tests.` | exit 1 `Unexpected key(s) ... hooks.` |
  | `hooks:` 有り | `Demo <skill> for tests.` | exit 1 `Unexpected key(s) ... hooks.`(angle bracket は出ない) |

  helper は3本 ── `_only_unexpected_allowed_keys`(key 集合か `None` を返す形に変更)、
  `_frontmatter_without`(top-level key を入れ子ごと落とす)、`_revalidate_without`
  (落とした複製を validator に通し、残った苦情を返す)。`skillctl.py` に `import tempfile` も足す。
  owner の選択(said#19「skillctl 側で握りつぶす」)の lane は変えていない ── vendored script は
  触らず、直すのは skillctl 側。変わったのは「捨てる」が「捨てた分を別経路で取り戻す」になったこと。
- `test_other_skill_creator_complaints_still_surface` は同じ description を (a) hooks 無し・
  (b) hooks 有り の2通りで見る。(b) を赤にできるのは複製経路だけなので、この1件がその経路を押さえる。
  変異 probe `HOOKS-TEST-OTHER` は `_revalidate_without` の中の
  `    if not again.returncode:\n        return ""\n` → `    return ""\n`(= 握りつぶすだけの実装へ
  戻す変異)に向け直した。label の顔ぶれは3つのまま ── `confirmation` の36個は動かない。

**dry run**

- 計画どおりに `scripts/` と `tests/` の複製を作り(`ALLOWED_FRONTMATTER_KEYS` に `hooks`、
  `import tempfile`、helper 3本、呼び出し側の差し替え、test 3件)、実際に走らせた:
  3 test すべて pass、`tests.test_skillctl` 全体も pass、変異 probe 3本とも mutant を**殺した**
  (`HOOKS-TEST-HOOKS` / `HOOKS-TEST-UNEXPECTED` / `HOOKS-TEST-OTHER`)。`HOOKS-TEST-OTHER` の
  新しい anchor が実 file の indent(4 space)と合っていることも、この実行が確かめている。
- 併せて測った: tempdir の複製で `unittest discover -s tests` を回すと 96 failures / 233 errors
  になるが、これは**変更前の複製でも同じ**で、他の test module が実 repo を要るため。
  計画の `mutant_survives` は `tests.test_skillctl.SkillctlTest.<name>` を1件だけ走らせるので
  この影響を受けない ── 実 repo でも複製でも `tests.test_skillctl` 単体は OK。
- `PHASE3_FIXED`: commit 側で4例、Phase 5 の面内 reader で3例。`harness/global/CLAUDE.md` と
  `harness/generated/AGENTS.md` はどちらの Phase でも落ち、`docs/STATUS.md` は通る。
- 計画全体: heredoc 11本すべて `ast.parse` 通過、fence 40、4081 行。markdown の python fence
  2本も(indent を剥がしたうえで)`ast.parse` 通過 ── この検査はこの round で足した。

**この round が示したこと**

外部の判定器を「黙らせる」ときは、黙らせたあとに**その判定器が何を見なくなるか**を数える。
今回の validator は最初の問題で return するので、1件の苦情を捨てることは「その1件を許す」
ではなく「**それ以降の検査を全部捨てる**」だった。短絡する判定器では、苦情の抑制と
検査の無効化が同じ操作になる。
そして test の fixture は、**抑制が効く条件を満たしていなければ抑制の穴を見られない** ──
`hooks:` を持たない fixture で「他の苦情は出る」を確かめても、`hooks:` を持つ skill については
何も言っていない。抑制を足したら、抑制が**効いている側**の fixture で test を書く。

## round 34

```
seats-rounds doc-ops-skill-b5d9c531 round 34: 1 findings (coldread=0, assumption=0, attacker=1, citation=0), 1 without disposition — NOT ZERO. DO NOT STOP
```

| id | 指摘 | 処置 |
| --- | --- | --- |
| r34-attacker-0 | `LEDGER-GREW` は新 unit を「問いが逐語一致」**かつ**「choice が3面を名指す」で絞り込む。同じ問いを逐語で引いた2件目が choice の条件を外すと `other`(stderr の note)へ落ち、`len(mine_u) == 1` が成り立ったまま緑になる ── Acceptance は「ちょうど1件」を要求しているのに | folded |

**直したもの**

- 名指しを **question の逐語一致だけ**にした。`choice` の3面・3句は「絞り込み」から
  「1件に絞れたあとの**判定**」へ移した。作業 tree 側(`LEDGER-GREW`)と HEAD 側
  (`COMMITS-FINAL-OK` の `is_this_runs_unit`)の両方。
- 件数の message を書き直した ── 0件は「書かれていない」、2件以上は「同じ固定の問いが
  2度書かれていて、どちらがこの走行のものか決まらない」。直し方も添えた:
  **1件に畳め**、検査を choice で絞って逃がすな。
- Acceptance の文も合わせた(「問いを逐語で持つ unit がちょうど1件 ── 名指しは問いだけ、
  `choice` は絞り込みに使わない」)。

**dry run**

- `LEDGER-GREW` の該当部を抜き出して5通り: 正しい1件(緑)、同じ問いが2件(**赤** ──
  以前はここが緑だった)、問いの違う別件が混ざる(緑、note へ)、choice が3面を名指さない
  (赤・3句も赤)、choice が3面を名指すが向きが逆(赤・3句が全部立つ)。
- relation 側と合わせた3通りでも確認(unit 1件 + relation 1件で緑、unit 0件で両方赤)。
- 計画全体: heredoc 11本すべて `ast.parse` 通過、markdown の python fence 2本も通過、
  fence 40、4093 行。

**この round が示したこと**

**絞り込みの述語は、そのまま正しさの判定にしてはいけない。** 述語を厳しくするほど
母集団は小さくなるので、「条件を満たすものがちょうど1件」は「間違ったものが在っても
数に入らない」と同義になる ── 厳しくすればするほど緑になりやすい検査ができあがる。
同一性は**計画が固定した1つの鍵**(ここでは逐語の question)だけで引き、残りの条件は
引いたあとに当てる。round 33 の「抑制は、抑制が効く側で test する」と同じ形の、
検査の向きの話。

## round 35

```
seats-rounds doc-ops-skill-b5d9c531 round 35: 2 findings (coldread=0, assumption=0, attacker=2, citation=0), 2 without disposition — NOT ZERO. DO NOT STOP
```

| id | 指摘 | 処置 |
| --- | --- | --- |
| r35-attacker-0 | `PHASE_TARGETS["1"]` が `skills/doc-ops/reference/` を prefix で持ち、`in_phase` は prefix 一致。Phase 1 は reference/ の**顔ぶれ**を1度も見ないので、7 file 目を足しても全 Validation が緑のまま commit に載る(Targets は6 file と数えているのに) | folded |
| r35-attacker-1 | 同じ形。`PHASE_TARGETS["5"]` の `docs/decisions/units/`・`relations/` も prefix なので、Phase 5 の commit に別 session の record を何件でも載せられる ── `LEDGER-GREW` は自分のもの以外を stderr の note に流すだけ、最終検査も自分の2件しか見ない | folded |

**直したもの**

- `BYTE-IDENTICAL-4` に、`skills/doc-ops/reference/` の**顔ぶれ完全一致**を足した
  (6 file ちょうど。`rglob` で見るので入れ子に置いた file も余分として出る)。grep で
  裏を取った: reference/ を `rglob` する検査は Phase 5 の `DOCOPS-SELF-CONTAINED` 1つだけで、
  そちらが見るのは**中身**(rika-chan と global を名指さないこと)であって file の集合ではない。
- `PHASE_TARGETS["1"]` から `skills/doc-ops/reference/` の prefix を外し、6 file を1つずつ
  書いた(2 block とも)。file 側の検査と commit 側の表が同じ6つを言う。
- `in_phase` に `records` を足し、`docs/decisions/units/`・`relations/` は **prefix として
  読まない**ようにした。ここを通れるのは `LEDGER-GREW` が名指したこの走行の unit と
  relation のちょうど2件、**かつ Phase 5 の commit に限る**。Phase 5 の block では
  `state["unit"]`/`state["relation"]` から、最終 step では HEAD 側の特定から `records` を作る
  ── そのために最終 step では、helper(`head_text`・`head_list`・`rec_fields`・`QUESTION`・
  `CHOICE_MUST`・基線差)と `units`/`rels` の特定を commit loop の**前**へ持ち上げた。
  判定そのものは元の位置のまま。Commit 節にもこの2つの例外を書いた。

**dry run**

- reference/ 顔ぶれ: 6 file ちょうど(緑)、7 file 目(赤)、1 file 不足(赤)、
  入れ子に1つ(赤)、directory ごと無い(赤)。
- `in_phase`: 8 通り。この走行の unit/relation は Phase 5 でだけ通り、別 session の record は
  通らず、`records` が空なら誰も通らず、`docs/TODO.md` のような通常の Target は従来どおり。
  `skills/doc-ops/reference/` は6 file が通り、`notes.md` も `sub/x.md` も通らない。
- **この dry run が自分の穴を1つ出した**: 最初の実装は `records` を全 Phase に効かせていて、
  `in_phase("docs/decisions/units/d-ah-1.md", "1", records)` が `True` を返した ──
  Phase 1 の commit にこの走行の unit を混ぜられる。`n == "5"` を足して閉じた。
- 計画全体: heredoc 11本すべて `ast.parse` 通過、fence 40、4162 行。この round から
  **AST で未定義名を数える**ようにした(`ast.walk` で Store と Load を集める)── 残るのは
  `block6: __file__`(計画が書き出す script の中での正当な名前)と `block8: SUBS`
  (`exec` で読み込む表)の2つだけで、どちらも意図どおり。正規表現による従来の名前検査は
  `baseline.records.txt` の `records` のような部分文字列を拾って誤検出していた。

**この round が示したこと**

**prefix は「まだ数えていない」と書くのと同じ。** `foo/` と書いた Targets は、その下に
何が在ってもよいという宣言で、計画が「6 file」「1 unit と 1 relation」と数えている
ところに prefix を置くと、数えた側と許した側が食い違う。数えられるものは数えて書く。
数えられないもの(走行中に名前が決まる record)は、**走行が名指した実体**を検査に渡す。
そして round 24 の教訓がまた効いた ── 足した枝は、足した直後に回す。今回の穴は
seats ではなく自分の dry run が出した。

## Round 36

```
seats-rounds doc-ops-skill-b5d9c531 round 36: 2 findings (coldread=0, assumption=0, attacker=2, citation=0), 2 without disposition — NOT ZERO. DO NOT STOP
```

| id | 場所 | 指摘 | 処理 |
| --- | --- | --- | --- |
| r36-attacker-0 | `_dev/plan/doc-ops-skill.md:1233` | Phase 2 Acceptance は「repo rulings の名指しされた 1 件」しか例外に認めていないのに、この Validation は observed.md に書くだけで HEAD 一致の禁止語行を**何件でも**例外にできる | folded |
| r36-attacker-1 | `_dev/plan/doc-ops-skill.md:3114` | Acceptance は marker が Phase 4 の commit より新しいことを要求するが、`< CUT` の棄却は同時刻を通すうえ、git の commit 時刻は**秒**精度なので commit の直前に作られた marker も「新しい」と読めてしまう | folded |

### 直したこと

**r36-attacker-0 — 例外の増設に上限を置いた。**
`RIKA-CLEAN` が `observed.md` の `phase 2: owner ruling kept at <path> :: <line>` を自分で読むようにした。path が `skills/rika-chan/reference/rulings.md` 以外なら、それだけでエラー。追加が 2 件以上なら「この計画は 3 件の除外を数えていて、追加はちょうど 1 件までしか許していない」と言って走行を止め、除外リストを走行中に広げる代わりに owner に上げる。1 件のときだけ `allow` に載る。

**r36-attacker-1 — 鮮度の床を「次の秒」に置いた。**
`CUT_AFTER = None if CUT is None else CUT + datetime.timedelta(seconds=1)` を導入し、marker の mtime 判定と refusals ログの entry 抽出の両方をこれに差し替えた。git の commit 時刻は秒までしか持たないので、commit が 10.4 秒に打たれても `CUT` は 10.0 秒になる。曖昧なその 1 秒をまるごと外す。`CUT` が `None` のときは `CUT_AFTER` も `None` で、既存の「Phase 4 の commit が見つからない」経路はそのまま。

### 空回し

**owner ruling の上限**（`(allow の件数, エラー)` を返す)

```
行なし      : (1, [])
1行         : (2, [])
2行         : (1, ['observed.md adds 2 owner-ruling exclusions, but this plan counts three exclusions and allows exactly one more:'])
別 file     : (1, ['observed.md keeps an owner ruling at skills/rika-chan/reference/runtime.md; only skills/rika-chan/reference/re'])
```

**秒精度の床**（commit が 10.4 秒 → `CUT` = 10.0 秒, `CUT_AFTER` = 11.0 秒)

```
  9.8s (commit の秒より前)                : 旧 '<CUT' -> reject | 新 '<CUT_AFTER' -> reject
 10.0s (commit と同じ秒ちょうど)          : 旧 '<CUT' -> ACCEPT | 新 '<CUT_AFTER' -> reject
 10.2s (commit より前だが CUT より後)     : 旧 '<CUT' -> ACCEPT | 新 '<CUT_AFTER' -> reject
 10.9s (同じ秒の後半)                    : 旧 '<CUT' -> ACCEPT | 新 '<CUT_AFTER' -> reject
 11.0s (次の秒)                          : 旧 '<CUT' -> ACCEPT | 新 '<CUT_AFTER' -> ACCEPT
```

refusals 側 (`>=` の向き) も同じ向きに動き、`CUT` が `None` のとき `CUT_AFTER` も `None`。

### この round が示したこと

**散文が「もう 1 件まで」と言っているところで、block は「何件でも」と書いていた。** 数えた除外が 3 件あり、散文はそこに 1 件の追加を認めている ── なのに検査は追加の**件数を数えていなかった**。例外の設計では、例外の *形* を決めるだけでは足りない。いくつまでか、を検査の側が持っていなければ、形さえ合えば無限に積める。round 31 が「形だけの一致を免除側に置くな」を示したのと同じ穴の、量の側の顔である。

**そしてもう一つ ── タイムスタンプの精度が違う二つを比べるときは、床を粗いほうの「次の目盛り」に置く。** git の commit 時刻は秒、ファイルの mtime はサブ秒。同じ数直線に見えて、片方は切り捨てられている。`>= CUT` は「commit と同じ秒に起きたことはすべて commit の後」と主張してしまう。曖昧な 1 目盛りを捨てるほうが、偽の green を一つ減らす。

## Round 37 — wave 1 収束

```
seats-rounds doc-ops-skill-b5d9c531 round 37: 0 findings from all 4 seats (coldread=0, assumption=0, attacker=0, citation=0) — converged
```

`rounds.py count` が exit 0。4 席すべてが**生きて**返した ── `ok=true`、`error=null`、それぞれ 1 invocation、runtime は `codex`、各席が実際に file を開いている(coldread は plan と rika-chan の SKILL.md・reference、assumption は plan と `scripts/skillctl.py`・`check.py`・`render_harness.py`・`new_decision*`、attacker は plan、citation は plan と `harness/hooks/shape_guard.py`・`render_harness.py`・rika-chan の reference)。空振りの 0 ではない。

### wave 1 の通算

| | |
| --- | --- |
| round 数 | 37(うち指摘が出たのは 36) |
| 指摘 総数 | **364** |
| folded | 358 |
| refuted | 6 |
| hole | 0(落ちた席・timeout した席なし) |

席別: attacker 203 / assumption 82 / coldread 50 / citation 29。

refuted 6 件はいずれも一次資料に当てて退けたもので、内訳は audit の各 round 節にある(r3-coldread-0、r17-assumption-0、r17-assumption-1、r19-coldread-0、r20-coldread-0、r21-coldread-0)。

### wave 1 が終わって残る doubt

席は 4 つとも **repo しか読めない**。この計画の強制機構 ── rika-chan の最初の一手を拒む仕組み ── は Claude Code の skill frontmatter hook で、計画自身が「仕様が新しく、この repo に先例が無い」と書き、実装前の実測を Phase 4 に置いている(`grep -l '^hooks:' skills/*/SKILL.md` が空、確認済み)。**その機構が世に文書化されているかどうかは、この 4 席のだれも確かめられない。** これが wave 2 の `outside` 席に渡す doubt である。

## Round 38 — wave 2 の初回(`outside` が席に着く)

```
seats-rounds doc-ops-skill-b5d9c531 round 38: 4 findings but holes ['outside'] — a hole is not zero. DO NOT STOP
```

round 37 で wave 1 が収束したので、`rounds.py add-seat` で `outside`(runtime `chatgpt`)を
足した。`add-seat` は round を触らないので loop の status は `converged` のままで、
`run` が「nothing to run」と断る ── `rounds.py resume` で開け直してから回した(`resume` は
status を `open` に戻すだけで、既存の round も指摘も書き換えない)。

**結果は hole 付きの 4 件。** 収束した席が、diff を見せられて 4 件見つけた ── うち1件は
**round 35 の私の fold が持ち込んだ回帰**である。収束は「もう出ない」ではなく「その時の
draft に対して出なかった」であることが、ここで実地に出た。

| id | 場所 | 指摘 | 処理 |
| --- | --- | --- | --- |
| r38-coldread-0 | `:20` | Global Constraints の1番は「hook 行に `doc-ops` の名が入る」と言うが、逐語で固定された rika-chan の hook が名指すのは `doc_ops_gate.py` だけで、frontmatter に `doc-ops` の綴りを要求する Acceptance も Validation も無い | folded |
| r38-assumption-0 | `:3552` | Phase 5 の `COMMITS-OK` が、自分の明示 Target である `docs/decisions/relations/README.md` を「decision record」と判定して弾く ── `records` にはこの走行の unit と relation しか入っていない | folded |
| r38-assumption-1 | `:3872` | commit 後の `COMMITS-FINAL-OK` も同じ prefix で同じ取り違えをするので、Phase 5 の commit がそこでも弾かれる | folded |
| r38-attacker-0 | `:993` | 別 session の table がその手前に注釈行を連れている場合、`^(?=\[)` の分割ではその注釈が doc-ops の chunk の末尾に残り、逐語比較が落ちる(実測で `mineb == [want]` が `False`) | folded |

### 直したこと

**r38-coldread-0 ── 散文を、実際に固定されている姿へ寄せた。**
rika-chan の hook 行が持つのは `doc_ops_gate.py` で、これは禁止語(`6役|四役|六役|(?:six|four)[-\s]+roles?|doc-sync|準拠判定|check_six_roles|list_six_role_targets`)のどれにも当たらない ── つまりこの行は**そもそも免除を必要としていない**。Global Constraints の1番をそう書き直し、`doc-ops` の綴りがこの行に現れないことを明記し、操作する側にその名が届く経路(gate の拒否文 `run the doc-ops skill first`)を指した。**新しい検査は足していない** ── その文言は Phase 4 の probe が既に逐語で見ている(`if "run the doc-ops skill first" not in (r.stderr + r.stdout)`, `:1892`)。指摘が示唆する「検査を足す」は、検査が別の場所に既に在るので採らなかった。

**r38-assumption-0/1 ── round 35 の fold が持ち込んだ回帰を、記録の綴りで閉じ直した。**
round 35 で `RECORD_PREFIX` を **directory** (`docs/decisions/units/`・`docs/decisions/relations/`)で閉じたが、後者には `README.md` が同居していて、それは Phase 5 が `SUBS` の21 entry の1つとして**書き換える明示の Target** である。prefix に当たると `return n == "5" and q in records` へ落ち、`records` はこの走行の unit と relation しか持たないので `False` ── 自分の commit が自分の検査で赤くなる。記録**そのものの綴り**(`units/d-`・`relations/r-`)へ狭めた。

**r38-attacker-0 ── 注釈を、それが紹介する table の側へ繰り上げた。**
末尾の注釈・空行の塊を次の chunk へ carry し、比較は先頭の注釈を外した本体(`_body`)で行う。doc-ops の block は3行目に自前の注釈を持つので、`_body` は**先頭だけ**を外して中ほどは残す。後ろに table が無い末尾の注釈はその場に残り、`stray_t` が赤にする ── 「別 session の block は赤にしない」と「宙ぶらりんの注釈は赤にする」を分けた。

### 空回し

`in_phase` 9 件・table 分割 6 件、**全 15 件 ok / 失敗 0**。

```
RECORD_PREFIX = ('docs/decisions/units/d-', 'docs/decisions/relations/r-')
  ok  in_phase('docs/decisions/relations/README.md', '5') -> True   Phase 5 の明示 Target(今回の回帰)
  ok  in_phase('docs/decisions/README.md', '5')           -> True
  ok  in_phase('.../units/d-ah-20260924-001.md', '5')     -> True   この走行の unit
  ok  in_phase('.../relations/r-ah-20260924-001.md', '5') -> True   この走行の relation
  ok  in_phase('.../units/d-ah-20260101-999.md', '5')     -> False  別 session の unit
  ok  in_phase('.../units/d-ah-20260924-001.md', '1')     -> False  Phase 1 の commit に unit は載せない
  ok  in_phase('docs/decisions/relations/README.md', '1') -> False
  ok  in_phase('docs/STATUS.md', '5')                     -> True
  ok  in_phase('skills/doc-ops/SKILL.md', '1')            -> True
  ok  doc-ops だけ          block_ok=True   stray=[]
  ok  別 block(注釈なし)   block_ok=True   stray=[]
  ok  別 block(注釈つき)   block_ok=True   stray=[]
  ok  別 block(注釈2行)    block_ok=True   stray=[]
  ok  宙ぶらりんの注釈      block_ok=True   stray=['# dangling']
  ok  doc-ops の block が改変 block_ok=False stray=[]
```

計画は 4183 → **4225 行**。heredoc 11・全て `ast.parse` 可、fence 40、markdown の python fence 2・両方 parse 可、AST の未定義名検査は既知の 2 つ(`__file__`・`SUBS`)のみ。

### hole ── `outside` が dispatch できなかった

```
04-outside.json: ok=false  error="exit 1: ERROR: window F92A3588 is a closed window's leftover page"
```

`chatgpt-app` の managed instance 2本(port 9336・9337)が生きて**見えて**いた ── `instances`
は `windows: 1, busy: 0` を返す ── が、その window は実体の無い残骸で、`windows` を問うと
`live: false, composer: false, login: true` だった。`login: true` は**ログイン画面の button が
見えている**ことなので、この2本はそもそも使えない状態で待っていたことになる。

owner の app 本体は debug port 無しで起動しており、`ask.py up` は「Cmd+Q して開き直せ」と
言う ── この script は owner の app を決して kill しない。**owner の app には触らず**、
managed 側だけを畳んで(`ask.py down` は managed しか止めない)引き直した:

```
{"stopped": [9336, 9337]}   →   grow() -> 9336 started a headless instance
port 9336: composer=True login=False model=5.6 高
```

### この round が示したこと

**収束は draft に対する述語であって、plan に対する述語ではない。** 4 席は round 37 で 0 を
返し、その直後に diff を見せられて 4 件出した。しかも 1 件は私自身が round 35 で入れた
回帰である ── **直したことが次の穴になる**のを、同じ loop が捕まえた。fold のたびに空回し
を書いてきたが、それは「直した対象が直ったこと」を見るもので、「直した副作用が無いこと」は
見ていない。それを見たのは席のほうだった。

**そしてもう一つ ── 「生きている」を問う API が返す値が、使えることを意味しない。**
`instances` の `windows: 1, busy: 0` は、席が1つ空いているように読める。実際には残骸の
page が1枚あっただけで、`busy` でないのは誰も使えないからだった。`alive` / `not busy` /
`live` / `composer` は別々の述語で、dispatch が要るのは最後の2つのほうである。

## Round 39 — `outside` が世界を当てる

```
seats-rounds doc-ops-skill-b5d9c531 round 39: 1 findings but holes ['outside'] — a hole is not zero. DO NOT STOP
```

`outside` は**答えていた**が、返りの JSON が parse できず hole として数えられた
(`no JSON object in reply` ── 長い逐語引用の途中に、app の描画由来の生の改行が入り、
JSON の文字列中の control character になった)。返りは window に残っていたので、同じ
window に「1行の厳密な JSON で出し直せ」と問い直して回収し、**4件すべてを私自身が一次
資料に当て直した**。以下は seat の主張ではなく、当てた結果である。

### 一次資料で確かめたこと

`https://code.claude.com/docs/en/hooks`(Common fields)と `https://code.claude.com/docs/en/skills`
(frontmatter 表)を自分で開いた。

**計画の前提として正しかったもの** ── この計画は「Claude Code の skill frontmatter hook は
仕様が新しく、この repo に先例が無い」と書いて実装前の probe を置いていた。その前提のうち
次は**文書で裏が取れた**:

- `hooks` は SKILL.md frontmatter の正式な field である ── 「**Hooks that Claude Code
  registers when the skill is invoked and keeps running for the rest of the session.**」
  つまり「skill が起動した時点で hook が装填される」という Phase 4 の設計そのものが文書の定義。
- `PreToolUse` の exit 2 は `Blocks the tool call`(Exit code 2 behavior per event の表)。
- stdin の JSON は `session_id`(Common input fields)と `tool_name`(event-specific)を持つ。
- `once` は **skill frontmatter の hook でだけ効く**(settings file と agent frontmatter では無視)。

**計画が取り違えていたもの(これが r39 の本体)** ── `once: true` の意味:

> If `true`, Claude Code removes the hook after its **first successful run**. A run that fails,
> **blocks with exit code 2**, or times out **leaves the hook in place**, so it runs again on the
> next matching event.

計画は6箇所で「`once: true` = 1回走ったら外れる」と読んでいた。正しくは「**成功した**1回で
外れる」。rika-chan の gate は**拒むときに exit 2 を返す**ので、hook は外れず、doc-ops を通す
まで毎 tool 呼び出しで拒み続ける。

| 場所 | 旧 | 新 |
| --- | --- | --- |
| probe が測る対象(`:1841`) | 「`once: true` が実際に1回で外れるか」 | 通した hook が次の呼び出しで走らないこと**と**、exit 2 で塞いだ hook が次でも走ること |
| `seq` の説明(`:1846`) | 「`once: true` が効いていれば `1` になり」 | log は `1`・`2`・`3`… と伸びる。`seq=1` が最初の拒否である点は変わらない |
| doc-ops 側 PostToolUse(`:1868`) | 「`once: true` で1回落ちたら外れる」 | `mark_ran.py` は exit 0 なので素直に外れる。gate は exit 2 なので外れない ── その非対称が `once` の定めそのもの |
| When it does not work(`:2269`) | 「`once: true` が**効かず**毎回走った場合は害は無い」 | 毎回走るのは異常ではなく**文書どおり**。marker が置かれたあとの exit 0 で外れる |
| 観測2の散文(`:2377`) | 「gate はその session で1度しか走らない」 | doc-ops を通すまで毎回走る。観測2が要求するのは `seq=1` が**在る**ことで、唯一であることではない |
| transcript の手数(`:3320`) | 「1手目で外れる hook が1手目を通したら…」 | 1手目を**通した**(exit 0 = 成功)なら外れる。拒んだなら残るが、その拒否が `seq=1` なので数える手数は 0 か 1 のまま |

最後の1つは**結論が変わらなかった** ── 「1手目が通って2手目が拒まれた形は入り込まない」は
成り立つ。ただし成り立つ理由が「1回で外れるから」ではなく「**通した**1回で外れるから」で、
根拠のほうが誤っていた。

**計画の defect ではなかったもの(2件)**

- 「`Unexpected key(s)…` の error を Claude Code のローカル validator の挙動として書いている」
  ── これは私が `outside` に渡した brief の言い回しの誤りで、計画のほうは `:239` で
  `~/.codex/skills/.system/skill-creator/scripts/quick_validate.py` と名指し、**実測**と書いている。
  文書が言う「claude.ai / Skills API / package_skill.py で出る hard error」と、この機械に入っている
  skill-creator の copy が出す同じ形の message は別の話で、計画は後者を測っている。
- 「mtime を provenance に使うな(git の racy-git)」── 計画は既にそう決めている
  (`:2381`「file の mtime は checkout と rebase で動くので使わない」)。裏付けであって指摘ではない。

**追加で確かめたこと(指摘ではないが、確かめずには置けなかった)** ── 文書は Agent Skills spec の
許可 key に `compatibility` を含むと書いている。計画は `compatibility` を「許可の外の key」として
test(`:602`)と mutation(`:1106`)の両方に使っている。この機械の `quick_validate.py` は古く、
実測 message の許可 list は5つで `compatibility` を含まない ── では validator が新しくなったら
mutation は死ぬか? 両方の世界を辿った: mutation は skillctl の tuple に `compatibility` を足すので、
新しい validator の下でも内側の検査が黙り、外側は `hooks` しか言わず、それは握り潰されて
`demo` が error に載らず **test は赤になる(= mutant は殺される)**。どちらの世界でも成立するので、
直さない。

### もう1件

| id | 場所 | 指摘 | 処理 |
| --- | --- | --- | --- |
| r39-attacker-0 | `:1815` | Phase 4 の Targets は「両 script の `--self-test`」を test 成果物に挙げているのに、Validation はそれを走らせない(1874〜2262 に `--self-test|SELFTEST` は0件 ── grep で確認) | folded |

計画は `:2263` で既に「`MECHANISM-OBSERVED` が両 script の `--self-test` を置き換える」「`--self-test`
は残してよいが、この Phase の判定には使わない」と書いていた ── つまり**検査が足りないのではなく、
約束が余っていた**。Targets の test 欄と両 script の仕様から `--self-test` の要求を落とし、
`MECHANISM-OBSERVED` を代わりに挙げた。Phase 5 が実際に走らせる `check_six_roles.py --self-test`
(`:2382`)は触っていない。

計画は 4225 → **4230 行**。heredoc 11・全て parse 可、fence 40、markdown fence 2、AST 名検査は
既知の2つのみ。

### この round が示したこと

**「実測する」と決めたことは、実測の前に文書を読める。** 計画は hook 機構を「仕様が新しく先例が
無い」として probe を置いた ── 正しい用心だが、`repo に先例が無い` は `世界に文書が無い` では
ない。席が repo しか読めなかったので、4席は37 round かけてもこの1行に届かなかった。届いた
瞬間に、6箇所の読み違いが一度に出た。**読めるものを測りに行く前に読む**、が wave 2 の効用である。

**そして、hole は「答えが無い」ではなく「答えが届かない」でもある。** `outside` は正解を返して
いたのに、長い逐語引用に描画由来の改行が入って JSON が壊れ、丸ごと捨てられた。`ok=false` の
中身を見ずに「席が落ちた」と読んでいたら、この round の収穫はゼロだった。**落ちた席の error
文字列は、それ自体が成果物のことがある。**

## Round 40

```
seats-rounds doc-ops-skill-b5d9c531 round 40: 3 findings but holes ['outside'] — a hole is not zero. DO NOT STOP
```

| id | 場所 | 指摘 | 処理 |
| --- | --- | --- | --- |
| r40-coldread-0 | `:14` | Global Constraint は「owner 向け報告は日本語」と縛るのに、報告を作る Phase も、それを見る Acceptance/Validation も無い | folded |
| r40-attacker-0 | `:1031` | Phase 1 の Acceptance は「block が1つ足された姿」と言うのに、検査は `[skills.*]` の table が後ろに足されていても通す | folded |
| r40-attacker-1 | `:1272` | Phase 2 の Acceptance は名指しの1件しか除外を認めていないのに、検査は observed.md 経由で4つ目を1件足せる | folded |
| (r40-outside) | ── | 返りが parse できず hole。手で回収して5件を検証、うち**1件が新規で計画の defect** | 下記 |

### 直したこと

**r40-coldread-0 ── 機械が見る半分と、見られない半分を分けた。**
英語側は既に検査されている(Phase 1 の `SKILLMD-OK` が SKILL.md と reference の「ASCII の外の
**字母**を持つ行」を、Phase 5 が新 unit・新 relation の全行と commit subject を見る)。日本語側が
縛るのは escalation のときと Phase 5 の観測依頼のときに executor が**その場で書く散文**で、file で
ない以上どの Acceptance にも載らない。**載らないことを制約の側に書いた** ── 検査されない約束を
Global Constraints に置いたままにすると、「全 Phase の要件に暗黙で含まれる」というこの節の定義に
よって、どの Phase も満たせない項を1つ抱えることになる。

**r40-attacker-0 ── 散文が言い過ぎで、block のほうが正しかった。**
検査は別 session が後ろに足した `[skills.*]` を**わざと**通す ── 自分の註が「名前の差は Phase 4 の
`SKILLS-DELTA-DOC-OPS` の持ち分」と書いている。Phase 1 でそれを赤にすると、走行中に他 session が
skill を1つ登録しただけでこの Phase は二度と緑にならない。Acceptance を検査に合わせ、「doc-ops の
block がちょうど1つ・逐語の4行」「後ろの `[skills.*]` は赤にしない」「`[skills.*]` でないものが
足されていたら赤」の3点に書き分けた。

**r40-attacker-1 ── round 36 で足した4つ目の道が、Acceptance にだけ書かれていなかった。**
Produces と Validation は持っているのに Acceptance が名指しの1件しか言っていない。Acceptance に
道と上限(1件まで、2件以上は止めて owner に返す)を書いた。

### `outside` ── 2度目の hole、そして新規の defect 1件

round 39 と**同じ理由**で parse に失敗した(長い逐語引用の途中に描画由来の改行が入る)。再現性が
確認できたので、これは1度きりの事故ではなく instrument の defect である(下の「未処理」を見ること)。
今回も window から手で回収し、5件すべてを一次資料に当て直した。4件は既知 ── `once` の件(round 39
で fold 済み)、`Unexpected key(s)` の帰属(計画は `:239` で skill-creator の `quick_validate.py` と
名指しており defect ではない)、Codex hook(owner 向けの論点)、racy-git(計画が既にそう決めている)。

**新規の1件が計画の defect だった** ── `PostToolUse` の発火条件:

> `PostToolUse`: **After a tool call succeeds** / `PostToolUseFailure`: After a tool call fails

計画は「skill が起動して最初に何かを実行した時点で marker が落ちる」と書いていた。正しくは
**最初に成功した** tool 呼び出しの後。失敗した呼び出しでは発火せず、そちらは別 event が受ける。

機構は壊れない ── `once` は成功した走行でしか外れないので、最初の何手かが失敗している間 hook は
装填されたまま残り、最初の成功で marker が落ちる。落ちないのは「その session の doc-ops 走行で
tool 呼び出しが1つも成功しなかった」ときだけで、hot path の4手は script を走らせる。

直したのは3箇所。うち2つは**逐語で固定された hot path の1行**で、散文側の写し(`:645`)と
`HOTLINE` 定数(`:1900`)に分かれて在る ── 1字でも食い違えば `HOTPATH-MARK` が永久に赤になるので、
対で直したうえで、定数を `exec` して散文側の行と突き合わせ、**一致することを確かめた**
(`first successful tool call` が2箇所、旧文言は0箇所)。

計画は 4230 → **4231 行**。heredoc 11・全て parse 可、fence 40、AST 名検査は既知の2つのみ。

### この round が示したこと

**Acceptance・Produces・Validation の3つは、同じことを3回書く場所ではなく、食い違いうる3つの
面である。** この round の3件は全部その食い違いだった ── 散文が検査より厳しい(attacker-0)、
検査が散文より寛い(attacker-1)、散文だけがあって検査が無い(coldread-0)。round 32 が
「prose が block より緩い」を、round 36 が「散文が『1件まで』と言うのに block は無制限」を
示したのと同じ面が、まだ3通りの向きで残っていた。**fold のたびに3面を同時に触る**のでなければ、
この種は尽きない。

**そして ── 外の世界に当てた指摘は、既知4件でも新規1件を連れてくる。** `outside` の5件のうち
4件は既に処理済みだった。5件目が `PostToolUse` の発火条件で、これは37 round のあいだ誰も
疑わなかった前提である。**「ほとんど既知」で読み飛ばすと、その1件が残る。**

## Round 41 ── 直した所が次の穴になった(2度目)

```
seats-rounds doc-ops-skill-b5d9c531 round 41: 1 findings but holes ['outside'] — a hole is not zero. DO NOT STOP
```

| id | 場所 | 指摘 | 処理 |
| --- | --- | --- | --- |
| r41-coldread-0 | `:14` | この Global Constraint は `skills/doc-ops/reference/*` も英語検査の対象とするが、`SKILLMD-OK` は `SKILL.md` しか走査せず、Phase 5 も新 unit・relation と commit subject しか見ない ── reference の6成果物はどの Acceptance/Validation にも観測されていない | folded |

**指摘は round 40 の私の fold そのものを撃っている。** 私は「英語側は既に検査されている」と書き、
その対象に `skills/doc-ops/reference/*` を並べたまま残した。`SKILLMD-OK` が見るのは `SKILL.md` だけである。

### 測ってから直した

穴は「検査が足りない」ではなかった。**検査を足してはいけない**所だった。

移す4 file の「ASCII の外の字母を持つ行」を数えた:

```
skills/rika-chan/reference/doc-sync.md                5
skills/rika-chan/reference/check_six_roles.py        41
skills/rika-chan/reference/list_six_role_targets.py   5
harness/global/reference/doc-governance-detail.md     1
```

**4 file とも日本語を含む。** ここに英語を要求すれば英訳することになり、それは同じ節の次の2項 ──
「既存日本語の英訳はしない。forward-only」と「移動と編集を分ける。`git mv` した file は移動の
commit では1 byte も編集しない(Phase 1 が sha256 で確かめる)」── に正面から反する。
つまり line 14 は **round 40 より前から** 自分の2行下と矛盾していて、fold がその矛盾に
「機械が見る」という嘘を足していた。

### said#16 を一次資料で当て直した

計画は英語要求の根拠に said#16「英語」を引いている。grill の台帳はこの tree には既に無いので、
transcript(`~/.claude/projects/.../e27997d6-….jsonl`)から当該のやり取りを引いた。問いはこうだった:

> Q: doc-ops の SKILL.md と reference/ は英語で書く(**Language policy どおり**)、それ[とも…]

答えが「英語」。**「Language policy どおり」への同意**なので、policy の両半分がそのまま効く ──
新しく書くものは英語、既存日本語は英訳しない。owner は reference/ の英訳を命じてはいない。

### 直したこと

制約を「**この計画が新しく書くもの**」に絞った ── `SKILL.md`(frontmatter と本文)、新 unit、
新 relation、commit message。この3つは本当に検査されている(`SKILLMD-OK` / Phase 5)。
そのうえで **reference/ の6 file は言語を見ない**ことを、理由(逐語移動・逐語抽出・forward-only)と
実測値つきで独立した1項として書いた ── **見ないことがこの計画の決定である**と明示した。

計画は 4231 → **4232 行**。heredoc 11・全て parse 可、fence 40。

### この round が示したこと

**「検査が無い」と言われたとき、足す前に、足してよいかを測る。** coldread は正しく穴を指したが、
穴の正しい塞ぎ方は検査の追加ではなく**要求の撤回**だった。測らずに `SKILLMD-OK` の走査範囲を
reference/ に広げていたら、Phase 1 は 51行の日本語に当たって永久に赤になり、しかもその赤は
「計画が forward-only を破れと言っている」という形で初めて見えたはずである。

**そして、根拠に引いた owner 発言は、答えだけでなく問いまで遡る。** said#16 は「英語」の2文字で、
それだけ見れば reference/ も英語に読める。問いが「Language policy どおり」だったことが、
答えの射程を決めていた。**`said --list` が消えていても、transcript が一次資料として残っている。**

## Round 42 ── 立てた状態を、終わりに見ていなかった

```
seats-rounds doc-ops-skill-b5d9c531 round 42: 4 findings but holes ['outside'] — a hole is not zero. DO NOT STOP
```

| id | 場所 | 指摘 | 処理 |
| --- | --- | --- | --- |
| r42-coldread-0 | `:1156` | 「rika-chan に6役の記述が無い」を Phase 2 のあと再検査しないので、許した外来 commit が後からそれを壊せる。Phase 5 で `RIKA-CLEAN` を回し直すべき | folded |
| r42-coldread-1 | `:1693` | 「global CLAUDE.md は language 規則と引き金だけ」を観測するのは Phase 3 だけで、最終 commit 検査の免除が後の外来編集を素通りさせ、Phase 5 は `GLOBAL-SHAPE-OK` を回し直さない | folded |
| r42-attacker-0 | `:853` | 空白正規化のせいで、冒頭段落が空行で2段落に割れていても `SKILLMD-OK` は緑のまま(実測で `normalized_equal=True`) | folded |
| r42-citation-0 | `:1822` | 引いた2行は「`~/.agents/skills` は読み取り専用の消費者面」の根拠とされているが、両方とも **OpenCode** についての記述で、codex runtime が skill hook をどう扱うかは述べていない | folded |

### 直したこと

**coldread の2件 ── 終了時の約束は、終了時に見る。**
この計画は走行中に別 session の commit が入ることを**許している**(`COMMITS-OK` の免除の道)。
許した以上、Phase 2 のあとに誰かが rika-chan へ6役の語を書き戻しても、Phase 3 のあとに誰かが
global を触っても、最後まで誰も気付かない。outcome(「rikachan が6役を語らない」)も
done_criteria(「global には引き金1行だけ」)も**終了時の状態**についての約束なので、
Phase 5 に `RIKA-CLEAN-FINAL` と `GLOBAL-SHAPE-FINAL` を足した。どちらも元の Phase の述語を
そのまま使う ── 前者は同じ禁止語の正規表現と同じ除外規則(observed.md の4つ目とその上限を含む)、
後者は Phase 0 の基線 hash に対する同じ組み立て直し。

Phase 5 の `WANT` と期待 stdout は 10 → **12語**。足したあと、**6 Phase すべての `WANT` を
登録順と突き合わせ直した** ── `@label` だけでなく `shell(` `selftest(` `hooks_test(` 経由の
登録も数え、6本とも一致することを確かめた(最初に書いた照合 script は helper 経由を数え落として
Phase 0 と Phase 1 を偽の赤にしていた ── 照合する側の誤りで、計画の側ではない)。

**r42-attacker-0 ── 畳む前に、畳んで消えるものを見る。**
`" ".join(span.split())` は改行も畳むので、空行で2段落に割った本文が1段落と同じ文字列になる。
Acceptance は「1段落」と言っているので、正規化の**前**に空行の有無を見るようにした。

**r42-citation-0 ── 引用が、結論の隣にある別の話だった。**
2つの出典はどちらも **OpenCode** が `.agents/skills` の読み取り専用消費者だと言っている
(逐語で確かめた)。codex runtime の話は一言も無い。計画の結論(「codex 面で hook が走るとは
主張しない」)は正しいままだが、その根拠にこの2行は使えない。出典を逐語で引いたうえで
「これは OpenCode についての記述で、codex の hook 扱いは述べていない」と明記し、結論を
本来の根拠 ── **この repo に記述が無い**こと、および外の文書も plugin 粒度の hook しか
定めていないこと(round 40 で `outside` が見つけた `submit-claude-plugin`)── に載せ替えた。

### 空回し

冒頭段落5件・語彙走査6件・global 組み立て4件、**全15件 ok / 失敗 0**。

```
  lead[1段落ちょうど]        -> []                          lead[空行で2段落に割った] -> ['split by a blank line']
  lead[空行+空白の行で割った] -> ['split by a blank line']   lead[改行1つで折り返し]   -> []
  vocab[裁定行そのもの] hit=False          vocab[裁定行に禁止語を足した] hit=True
  vocab[別 session が書き戻した] hit=True  vocab[hook の command 行]  hit=False
  global[Phase 3 が立てた姿] equal=True    global[別 session が1行足した] equal=False
```

計画は 4232 → **4327 行**。heredoc 11・全て parse 可、fence 40、WANT 6本すべて登録順と一致。

### この round が示したこと

**Phase の Produces に「以後は再検査しない」と書いたなら、その状態が終了時の約束かどうかを
確かめる。** 再検査しない、は Phase の間での話であって、**計画の外から来る変更**には効かない。
この計画は外来 commit を明示的に許しているので、「許す」と「見ない」を同時に書いた場所は
すべて穴である。round 38 以降ここまで、**直した所が次の穴になる**のを3度見た(r38 の
`RECORD_PREFIX`、r41 の言語制約、そして今回の免除と再検査の組み合わせ)── 免除を1つ足したら、
その免除が通す世界で**終了時の約束がまだ成り立つか**を辿るのが、fold の最後の1手である。

**そして引用は、正しい結論の隣で間違える。** citation 席が当てたのは結論ではなく根拠だった。
出典は実在し、内容も正確で、ただ**主語が違った**(OpenCode であって Codex ではない)。
結論が正しいと、根拠は検算されないまま残る。

## Round 43

```
seats-rounds doc-ops-skill-b5d9c531 round 43: 7 findings but holes ['outside'] — a hole is not zero. DO NOT STOP
```

| id | seat | 場所 | 指摘 | 処置 |
| --- | --- | --- | --- | --- |
| r43-assumption-0 | assumption | `:1163` | Phase 2 の Produces が「Phase 3・4・5 は再検査しない」と言い続けている。round 42 で `RIKA-CLEAN-FINAL` を Phase 5 に足したので、契約と実装が食い違う | folded |
| r43-assumption-1 | assumption | `:2360` | 新 unit の書き方に「Phase 5 の Validation が出す10個」と残っている(round 42 で12になった) | folded |
| r43-assumption-2 | assumption | `:4311` | 同じ10が `COMMITS-FINAL-OK` の散文にも残っている | folded |
| r43-attacker-0 | attacker | `:806` | `SKILLMD-OK` が `description:` で始まる**1行目だけ**を見るので、字下げした YAML 継続行で値を伸ばしても key 数も逐語一致も通る | folded |
| r43-attacker-1 | attacker | `:2809` | round 42 の `RIKA-CLEAN-FINAL` が逐語 oracle に `HEAD` を引く。Phase 5 では HEAD が動いており、免除済みの外来 commit が owner 裁定を書き換えていればその書き換えが oracle になる | folded |
| r43-attacker-2 | attacker | `:4256` | 「tree と HEAD が1 byte 違わない」から `LEDGER-GREW` の36 label 判定が HEAD へ運ばれる、という論法が成り立たない。判定後に disk を書き換えてその姿で commit すれば両側そろって嘘になる | folded |
| r43-attacker-3 | attacker | `:4288` | commit 後の TODO 検査が `TODO_LINE` の不在しか見ない。`docs/TODO.md` は `OURS` の外なので、その1行を消しつつ他の行も書き換えた blob を誰も見ていない | folded |

**直したもの**

- `:1163` ── 「Phase 3・4 は再検査しない、ただし **Phase 5 は `RIKA-CLEAN-FINAL` で同じ走査を回し直す**」に書き換え、理由(走行中の外来 commit を許しているので「立てた」は「終了時もそう」を含意しない)と、Phase 4 が足す2つが禁止語を持たないので再走査でも緑である旨を添えた。
- `:2360` / `:4311` ── 10 → 12。`RIKA-CLEAN-FINAL`・`GLOBAL-SHAPE-FINAL` を `WALKER-STILL-OK` の次に入れた。`confirmation` の36は Phase 0〜4 の label なので36のまま。
- `:806` ── 空行を除いた frontmatter が `["name: doc-ops", <description の逐語>]` の**2行ちょうど**であることを見る行を足した。継続行・重複 key・注釈のいずれも落ちる。
- `:2809` ── oracle を Phase 0 の基線 commit に固定(既存の `git log --format=%H --diff-filter=A -- BASE` の idiom を再利用)。Phase 2 の `RIKA-CLEAN` が `HEAD` を引けるのは自分の commit の**前**に走るからで、そちらは触らない。
- `:4256` ── `COMMITS-FINAL-OK` に36 label の数え直しを足した。list は Phase 5 の `want_labels` の写しで、`len(set(...)) != 36` の自己検査付き。
- `:4288` ── 基線 commit の `docs/TODO.md` と HEAD を `difflib.ndiff` で引き比べ、**消えた行がちょうど `TODO_LINE` 1本**であることを見る。足された行は他 session の日次追記として素通し ── この file を `OURS` から外した理由がそれなので、そこは変えない。

**dry run**

```
A good: [] | attack: ['solid']          # 継続行を足した frontmatter が落ちる
B lists identical: True 36 36           # 2つの36 label list が逐語で同じ
C honest: True                          # P1 だけ消した TODO が通る
C added by other session: True          # 他 session の追記が在っても通る
C attack (also rewrote P2): ['- P1: ...', '- P2: other work.']   # 巻き添えの書き換えが落ちる
D BASE defined in phase5 block: True | base_sha used: True
```

整合: heredoc 11本すべて `ast.parse` 通過、fence 40、4394行、AST 未定義名は `block8: ['SUBS']` のみ、6つの `WANT` はすべて登録順と一致。

**この round が示したこと**

round 42 で足した2つの検査が、そのまま round 43 の指摘3本(assumption 0・1・2)と attacker-1 を産んだ ── 4回目の「自分の fold が次の round の finding になる」。前回記録した規則(免除を足したら、それが許す世界を辿って end-state の約束がまだ成り立つか問う)に加えて、**検査を1つ足したら、その label 名を数え上げている散文をすべて grep し直す**、そして **新しい検査が引く oracle が走行中に動くものかを問う**の2つ。

attacker-2 と -3 は同じ形の穴だった: 「A が見た」「A が見たものと B は同じ」の2段で B を保証する論法は、A と B の**間に書き換えが入らない**ことを誰も見ていなければ成り立たない。同一性の検査は *今この瞬間* についてしか語らない。二重に測らないという節約は、測る対象が動かないときにだけ正しい。

## Round 44

```
seats-rounds doc-ops-skill-b5d9c531 round 44: 9 findings (coldread=0, assumption=0, attacker=4, citation=0, outside=5), 0 without disposition — NOT ZERO. DO NOT STOP
```

coldread・assumption・citation の3席が0を返した。**`outside` の穴はこの round で閉じた**(下記)。

| id | seat | 場所 | 指摘 | 処置 |
| --- | --- | --- | --- | --- |
| r44-attacker-0..3 | attacker | `:1532` `:1536` `:2597` `:2670` | git 出力の path を `.split()` で割っている/`observed.md` の path 抽出が `(\S+)` ── 空白を含む path が複数の在りもしない path に化ける | folded |
| r44-outside-0 | outside | ── | frontmatter の hook は event → matcher group → 入れ子 `hooks:` → command。計画は flat な形だ | **refuted** |
| r44-outside-1 | outside | ── | `once: true` は「成功した1回」で外れ、exit 2 は外さない。r19 の refutation と矛盾する | folded(変更なし) |
| r44-outside-2 | outside | ── | `Unexpected key(s)` は claude.ai/API/packaging の話で、Claude Code の local validator の契約ではない | **refuted** |
| r44-outside-3 | outside | ── | OpenAI は Codex の lifecycle hook を文書化している。「codex に hook の面が無い」は古い | folded |
| r44-outside-4 | outside | ── | mtime は provenance の時計にならない(git の racy-git) | folded |

**穴の閉じ方**

`outside` は round 39 から `ok: false` を返し続けていた。原因は2段だった ── (1) owner の ChatGPT.app が debug port 無しで起動しており `ask.py` が繋がらない、(2) 繋がったあとも `extract_payload`(`skills/seats/scripts/chatgpt.py:142`)が **string の中の生の改行**を許さず、正しい返答を「JSON object が無い」として捨てる。(1) は管理下の2台目(`--port 9336 --profile seats`)を立てて解消した ── `claim()` が `[PORT] + managed_ports()` を走査するので(`ask.py:316`)、seats 側に何も渡さずに届く。(2) は同じ window に「文字列の中に生の改行を入れずに出し直せ」と1手送り、返ってきた text の string 内改行を空白に畳んで `04-outside.json` を修復し、`rounds.py land --dest r44 --round 44` で数え直した。`chatgpt.py` そのものは**触っていない** ── tracked file なので、直せば owner がこれから打つ commit に黙って相乗りする。owner に返す。

**直したもの**

- 空白 path の一類を**指摘された4箇所だけでなく全部**掃いた。`git diff --name-only` / `git ls-files --others` / `git show --name-only` の全呼び出しに `-z` を渡し、NUL で割る `zsplit()` を、使う4 block それぞれに置いた。`observed.md` の2つの抽出は `(\S+)` → `(.+)`。残る `.stdout.split()` 3件は `git log --format=%H` の sha 列で空白を含まない。
- 新 unit の「書かれた時刻」を mtime から **id** に移した(`unit_written()`)。id は `new_decision.py` が `datetime.now()` から作る**中身**(`allocate()`: `f"{prefix}{stamp:%Y%m%d-%H%M%S}"`)なので、checkout も rebase も動かせない。同秒衝突で最大120秒**遅れる**ことはあっても早まらず、使う3つの比較ではどれも赤を出しにくくなる側の誤差 ── 偽の赤は出ない。marker 側は `~/.local/state/` に在って git の管理外なので mtime のまま。
- Codex の出典を `plugins/build/plugins` に差し替えた。粒度(plugin)・置き場(`hooks/hooks.json`)・既定(trust するまで不発火)を名指している頁で、結論は変わらない。
- **workspace trust** を Phase 4 の「When it does not work」の先頭に足した。出典を当たって初めて出てきたもので、計画はこれまで一言も触れていなかった ── 文書は frontmatter hook について「they run after you accept the workspace trust dialog」と定める。信頼していない workspace では `skillctl validate` も `HOOKS-DECLARED` も緑のまま hook だけが走らない(どちらも file の中身しか見ない)ので、**その2つが緑で probe だけが無反応**を可視条件にした。Phase 5 の観測1・観測2にも同じ条件が効く。

**dry run / 実測**

```
tracked paths with whitespace: 2          # _dev/plan/herdr-api-skill/research/probes/cli/agent pane tab ...
git diff --name-only 'dir/file name.md' -> .split() -> ['dir/file', 'name.md']    # 化ける
git {show,diff,ls-files} -z ... -> NUL 区切り -> ['dir/file name.md', ...]        # 割れる
unit_written('d-ah-20260921-230001') -> 2026-09-21 15:00:01+00:00  (この機械は +0800)
unit_written('weird.md')             -> None → 「id に時刻が無い」と赤にする
```

整合: heredoc 11本すべて `ast.parse` 通過、fence 40、4454行、AST 未定義名は `block8: ['SUBS']` のみ、6つの `WANT` はすべて登録順と一致。

**この round が示したこと**

**席の報告は標本であって、母集団ではない。** attacker は空白 path を4箇所挙げたが、同じ規則で走査すると該当は8箇所あった。指摘された行だけを直していれば、次の round で残り4件が出る ── 指摘は「この行が悪い」ではなく「この**種類**が在る」と読む。

**refuted が2件出た round は、席が弱ったのではなく席が遠い。** `outside` は計画を見ていない(見せていない)ので、当てているのは「世間一般の形」であって draft の形ではない。0-0 と 0-2 はどちらも draft を読めば即座に落ちる。それでも 0-3 と 0-4 はこの席にしか出せないもので、**0-3 を裏取りしに行った過程で workspace trust が出てきた** ── 引用を確かめる作業そのものが、指摘とは別の発見を連れてくる。citation 席が repo の中しか見ないのと対になる価値がここに在る。

## Round 45

```
seats-rounds doc-ops-skill-b5d9c531 round 45: 7 findings (coldread=1, assumption=3, attacker=3, citation=0, outside=0), 0 without disposition — NOT ZERO. DO NOT STOP
```

穴なし。`outside` は修復した経路のまま0を返した ── 席として生きていることが確かめられた。

| id | seat | 場所 | 指摘 | 処置 |
| --- | --- | --- | --- | --- |
| r45-assumption-0 / r45-attacker-0 | assumption・attacker | `:1586` | `NO-COLLATERAL` の置換記録 parser が `(\S+)` のままで、空白を含む path の正当な書き換えを全部「未記録」と報告する | folded |
| r45-assumption-1 / r45-attacker-1 | assumption・attacker | `:3820` | `COMMITS-OK` の `observed.md` 免除 parser が同じく `(\S+)` | folded |
| r45-assumption-2 / r45-attacker-2 | assumption・attacker | `:4153` | `COMMITS-FINAL-OK` の複製も同じ ── Phase 5 が緑で通ったあと commit 後に赤になる | folded |
| r45-coldread-0 | coldread | `:14` | Global Constraint は英語を要求するのに、検査は「ASCII の外の字母が無い」しか見ない。ASCII だけで書ける非英語が全部通る | folded |

**直したもの**

- 今度は `(\S+)` の**全捕獲**を数え上げ、何を入れる欄かで分けた。path を入れる欄6つ ── `owner ruling kept at`(3箇所)・`phase 2: <path> :: old :: new`・`added <path> (found by …)`(2箇所)、それに**席が挙げていない** `- marker:` と `- unit:`/`- relation:` の観測1の行 ── を、区切りが後ろに在る形は `(.+?)`、行末で閉じる形は `(.+)` にした。`refusals.log` の `session=(\S+) tool=(\S+)` は `\S+` のまま ── あそこは「空白を含まない」ことが正しい契約で、緩めると壊れる。
- 言語の検査の**限界を書いた**。「ASCII の字母だけ」と「英語」は同じではない。言語判定は決定不能なので、偽の赤を出す heuristic を足す代わりに、Global Constraints の1つ目と `nonenglish()` の docstring3つに「決めないこと」として書いた ── 計画が既に使っている idiom で、計画自身が実測して載せていた `feat(doc-ops): déplacer les règles` から accent を外した形を worked example にした。この repo で現に起きる取り違えは日本語混入で、それは字母で捕まる。

**dry run**

```
owner ruling kept at .../repo rulings.md :: ...   -> ('skills/rika-chan/reference/repo rulings.md', 'Renaming is refused.')
phase 2: .../file name.md :: old :: new           -> ('skills/rika-chan/reference/file name.md', 'old', 'new')
phase 5: added dir/file name.md (found by ...)    -> ('dir/file name.md',)
- marker: /Users/a b/.local/state/.../x.ran       -> ('/Users/a b/.local/state/agent-harness/doc-ops/x.ran',)
- unit: docs/a b/c.md␣␣                           -> 'docs/a b/c.md'   # 行末の空白だけ落ち、内側は残る
```

整合: heredoc 11本すべて `ast.parse` 通過、fence 40、4468行、AST 未定義名は `block8: ['SUBS']` のみ、6つの `WANT` はすべて登録順と一致、`(?m)` を持つ正規表現は全部 compile できる。

**この round が示したこと**

前の round で「指摘は標本であって母集団ではない」と書いた当人が、その掃除を**半分で止めた**。git 出力の側は全部掃いたのに、`observed.md` を読む側は席が挙げた2つしか直していない。同じ種類が2つの面に跨っていると、片面を掃いた満足が残り半分を隠す ── 種類で掃くと決めたら、**掃く単位は「その種類の表現」であって「その種類が出た場所」ではない**。今回 `(\S+)` を全部数え上げたのはそのため(そして数え上げて初めて、席が挙げていない観測1の2行が出てきた)。

もう1つ。**緩めてよい `\S+` と緩めてはいけない `\S+` が同じ文字列で書かれている。** `refusals.log` の `session=(\S+)` は、空白を含まないことが契約そのもの。一括置換は正しい修正に見えて検査を壊す ── 同じ綴りでも、欄が何を入れる場所かで答えが逆になる。

## Round 46

```
seats-rounds doc-ops-skill-b5d9c531 round 46: 5 findings (coldread=1, assumption=0, attacker=1, citation=0, outside=3), 0 without disposition — NOT ZERO. DO NOT STOP
```

assumption と citation が0。`outside` はまた `extract_payload` に捨てられたので、round 44 と同じ手順(同じ window に「string の中に生の改行を入れずに出し直せ」を1手、返答の string 内改行を畳んで `04-outside.json` を修復、`land --round 46`)で数え直した。

| id | seat | 指摘 | 処置 |
| --- | --- | --- | --- |
| r46-attacker-0 | attacker | `:1602` 両側を `strip()` して当てるので、**字下げだけを変えた**行が「記録済みの書き換え」として通る | folded |
| r46-coldread-0 | coldread | `:2393` 例1の「todo の完了行が片づく」は最終状態しか見ていない ── 起動**前**に消しても通る | folded(限界として明記) |
| r46-outside-0 | outside | `once: true` は塞いだ呼び出しでも消費される、と計画は仮定している | **refuted** |
| r46-outside-1 | outside | Codex は `hooks.json` / `config.toml` の `[hooks]` で lifecycle hook を文書化しており、event 名に `PreToolUse`・`PostToolUse` が在る | folded |
| r46-outside-2 | outside | commit 時刻と mtime の比較は checkout で狂う | **refuted** |

**直したもの**

- `NO-COLLATERAL` に字下げの判定を足した。記録の欄は `a.strip()` / `b.strip()` なので、**記録が授権できるのは本文の書き換えだけ**。markdown も YAML も字下げが意味(入れ子・code block)を持つので、本文が同じでも別の文書になる。字下げが変わっていたら赤にし、「字下げは保って本文だけ書き換えろ」と言う。
- 例1の**片方しか順序を見ていない**ことを「この検査が決めないこと」に書き足した。unit は id が書込時刻を持つので順序まで決まるが、`docs/TODO.md` は中身に時計を持たず、残る mtime は checkout で動く(round 44 で mtime を捨てた理由そのもの)。決められないものに検査を足さず、**決められないと書く**。
- ついでに散文の取り残しを1つ直した ── round 45 で正規表現を `[ \t]*(.+?)[ \t]*` に変えたのに、手順4の説明が `^- <key>:\s*(\S+)\s*$` のまま「行末に註を足すと読めなくなる」と言っていた。今は「註は path の一部として読まれる」が正しい。
- Codex の出典に `https://learn.chatgpt.com/docs/hooks` を足した。置き場(`hooks.json` または `config.toml` の `[hooks]`)と event 名まで名指している頁で、**event 名は同じ・装填の単位が違う**という形に主張を締め直せた。

**dry run**

```
'  old text' -> '  new text'   : reindent=False  recorded_hit=True   # 通る(正しい書き換え)
'  old text' -> '    new text' : reindent=True   recorded_hit=True   # 赤(記録は再字下げを授権しない)
'\told text' -> '  new text'   : reindent=True   recorded_hit=True   # 赤
```

整合: heredoc 11本すべて `ast.parse` 通過、fence 40、4481行、AST 未定義名は `block8: ['SUBS']` のみ、6つの `WANT` はすべて登録順と一致。

**この round が示したこと**

**記録の形が、授権できる範囲の上限を決めている。** `phase 2: <path> :: <old> :: <new>` は strip した本文しか運べないのだから、この記録で許せるのは本文の変更だけのはず ── なのに判定側は「記録に在る本文の組」だけを見て、記録が一言も触れていない字下げまで一緒に通していた。記録の**欄**を見れば、それが何を授権していないかは読める。授権の範囲は判定側の都合ではなく、記録の形から導く。

**「観測した」と言える範囲は、成果ごとに違う。** done_criteria の例1は「unit が落ちる」と「todo が片づく」の2つを言うが、前者には id という中身の時計が在り、後者には無い。同じ1文の中の2つの成果が、機械の判定範囲では別の階層に在る ── 例文を単位に「観測できた」と言うと、時計を持たない側が黙って混ざる。

`outside` の refuted が2件。どちらも「計画はこう仮定している」という形の指摘で、実際には計画が逐語で反対を書いている箇所だった。計画を見せていない席の構造的な癖で、席が弱ったのではない ── 同じ round に、この席にしか出せない `learn.chatgpt.com` の出典が1件出ている。

---

## Round 47

```
seats-rounds doc-ops-skill-b5d9c531 round 47: 4 findings (coldread=1, assumption=1, attacker=2, citation=0, outside=0), 0 without disposition — NOT ZERO. DO NOT STOP
```

citation と outside が0。`outside` は round 46 で恒久修理した `extract_payload`(`skills/seats/scripts/chatgpt.py`、commit `ae1d8071`)を通って素直に landed し、修復の手順は要らなかった ── 生の改行で返答を落とす経路はこれで閉じた。

| id | seat | 指摘 | 処置 |
| --- | --- | --- | --- |
| r47-coldread-0 | coldread | `unit_written()` が返すのは書込時刻ではないので、例1の「skill を通して unit を書いた」が観測できていない | folded |
| r47-attacker-0 | attacker | 同上を源に当たって確認(`new_decision.py:72` の `MAX_STEPS = 120`、`:165` の `stamp = now + timedelta(seconds=step)`) | folded |
| r47-attacker-1 | attacker | 観測1の diff 検査は骨の形しか見ないので、でっち上げた hunk が通る(実測で3つの regex が揃って True) | folded |
| r47-assumption-0 | assumption | `COMMITS-FINAL-OK` の回復手順が、20 種類あるどの赤でも `--amend` に行く。push 済みの可視条件(`have diverged`)も誤り | folded |

### 直したこと

**1. id は書込時刻ではなく上限だった(coldread + attacker、同じ穴を別経路から)。** `allocate()` は同じ秒が埋まっていると空く秒まで最大120秒ぶん先へ振る。計画の docstring はこの前倒しを知っていたが、結論を「偽の**赤**は出ない」で止めていた ── 逆向き、つまり**偽の緑**を書いていなかった。手で書いた record の id が先へ振られれば、書込の**あと**に通した起動が id より前に見え、「記録を書いたあとに doc-ops を通した」が素通りする。caveat を足すのではなく幅を測って塞いだ: `write_window()` が id の秒から1秒ずつ遡り、**その秒の record が実在するあいだ**下端を下げる(`allocate()` が跨げるのは埋まっている秒だけなので、最初に空いた秒より前からは来ない)。順序判定は下端で行い、下端より後で id 以前という**決められない帯**に落ちた起動は、緑にも赤にもせず帯を名指して人に返す。実測: 衝突なしで帯は0秒(ふつうの走行では何も変わらない)、3秒ぶん埋めると帯は3秒、間に空き秒を作ると遡りはそこで止まる。

**2. 観測1の diff は骨しか見ていなかった(attacker)。** 席はでっち上げた hunk 座標と作り話の context を持つ diff を作り、3つの regex が揃って True を返すことを実測した。計画の散文は「骨は人が思い出して書ける形ではなく、貼り付けの出所を示す」と書いていたが、これは誤り ── 骨は**形**で、diff を知っている者なら書ける。出所を決めるのは中身なので、hunk 本文の context と削除行が、**Phase 0 の基線 commit が持つ `docs/TODO.md` の連続した一続き**であることを見るようにした。当てる先を HEAD ではなく基線に取るのは基線が凍っているからで、走行中に別 session が TODO へ日次の行を足しても正しい貼り付けが赤くならない。markdown を通って行末空白が落ちた空 context も context として読む。実測: 本物の貼り付けは当たり、席が作った偽の diff は当たらない。

**3. 回復手順が赤の種類を1つしか見ていなかった(assumption)。** `COMMITS-FINAL-OK` が出す `bad.append` は20種類あり、commit message の形はそのうち3つ。残りは載せ忘れ・record の件数や中身・`docs/TODO.md` の巻き添え・disk と HEAD の食い違い・範囲が引けない、で、どれも `--amend` では直らない ── 直らないまま履歴だけが書き換わる。message の頭で7つに分岐させ、範囲が引けない類は書き換えではなく**止めて owner に返す**へ送った。push 済みの可視条件も誤っていた: 上流に追いついている branch は `ahead of` も `have diverged` も出さない(出るのは `up to date with`)ので、その読み方では push 済みが素通りする。`git log --format=%H @{u}..HEAD` に書き換え対象の sha が在るかで判定し、上流が無ければ `@{u}` が `fatal` で落ちる ── push 先が無いのだから書き換えてよい、と書いた。

### dry-run

```
no collision  : True 2026-09-24T04:00:00+00:00
3s collision  : 3.0 seconds of band
gap stops walk: 3.0 == 3.0 -> True
id with no stamp: None

real paste   old_side=['## Active', '', '- P0: ship the lane', '- P1: Move the six ...', '- P2: tidy the shelf'] lands=True
fabricated   old_side=['## Backlog', '- something I invented', '- P1: Move the six ...', '- another invention'] lands=False
```

heredoc 11本すべて `ast.parse` 通過、fence 40、`(?m)` regex 全部 compile、未定義名の掃きだしは既知の2件(`block6: __file__`、`block8: SUBS`)のみ。4481 → 4594 行。

### この round が示したこと

**「偽の赤は出ない」は「正しい」の半分でしかない。** docstring は誤差の向きを正しく読み、正しく「赤を出しにくくなる側だ」と結論していた ── そしてそこで止まった。赤を出しにくいということは緑を出しやすいということで、検査にとってはそちらが本題だった。誤差の向きを読んだら、**両方の向きに何を買うか**まで書かないと、安心の記述が穴の記述と同じ顔をする。

**回復手順の分岐の数は、その検査が出す message の種類の数で決まる。** 1つの label が20種類の赤を出すなら、「赤なら〜」で始まる手順は19種類について間違っている。label の粒度と手順の粒度が合っていないとき、ずれは手順の側に現れる ── 検査を書いたあとに `bad.append` を数え直す手が要る。

**可視条件は「出る文言」ではなく「出ない文言」で破れる。** `have diverged` が出れば push 済みだ、は正しい。しかし push 済みでも `have diverged` が出ない場合(追いついている)が在り、可視条件はそこで黙って通る。可視条件を書いたら、**その文言が出ない側の世界**を一度数える。

---

## Round 48

```
seats-rounds doc-ops-skill-b5d9c531 round 48: 4 findings (coldread=0, assumption=0, attacker=1, citation=1, outside=2), 0 without disposition
```

coldread と assumption が初めて揃って0を返した。残ったのは attacker 1・citation 1・outside 2。

| id | 席 | 場所 | 指摘 | 処置 |
|---|---|---|---|---|
| r48-attacker-0 | attacker | `doc-ops-skill.md:3524` | 観測1の diff 検査が context と削除行しか見ず、hunk 座標・件数・`+` 行を一切見ない。`@@ -9999,2 +1,2 @@` と `+FABRICATED` を持つでっち上げが3検査とも True | folded |
| r48-citation-0 | citation | `doc-ops-skill.md:2327` | workspace trust の引用が出典に無い文で、しかも向きが逆 | folded |
| r48-outside-0 | outside | ── | 「codex に hook の対応物は知られていない」は古い | refuted |
| r48-outside-1 | outside | ── | codex には per-agent の TOML 層も在るので、「config 層は user / project / managed」の数え上げは短い | folded |

### 直したこと 1 ── 出所を決めるのは骨でも座標でもなく、両側の本文

round 47 は「形は書けるが中身は書けない」と読んで、hunk 本文を凍結基線に当てる検査を足した。attacker はその読みの**半分**を突いた ── 当てていたのは `-` と ` ` の行(old side)だけで、`+` の行は一度も読んでいなかった。だから本物の context を写して `+FABRICATED` を1行足せば、当たる側は当たったまま通る。座標も同じで、`-9999` は誰も見ていなかった。

6つ足した。(a) 見る hunk を「最初の1つ」から「P1 の削除行を `-` 行として持つ hunk」に変えた ── 走行中に別 session が TODO の末尾へ足せば hunk は2つ並び、最初に決め打つと**正しい貼り付けが**赤くなる。(b)(c) header の件数を old/new 両側の本文と突き合わせる ── git は件数を本文から作るので、本物は自分と食い違えない。(d) その hunk に `+` 行が1つでも在れば赤 ── この Phase の acceptance は「ちょうど1つの delete で、消えた行がその1行」で、他 session の追記は**別の** hunk に立つ。(e) `-` 行はちょうど1本。(f) 開始行が file に収まるか(消した1行を足した上端で)。

**当てなかったものを1つ書き残した**: 座標が基線の何行目に当たるかは**見ない**。基線から HEAD までの間に別 session が TODO へ行を足していれば座標はそのぶんずれるので、これを当てると正しい貼り付けが赤くなる。強い検査を1つ諦めた理由を code の comment に置いたのは、次に読む者が「抜けている」と見て足し戻さないため。

実測:

```
real paste                : GREEN
round-48 seat fabrication : ["hunk adds 1 line(s): '+FABRICATED'", 'old range 9999..10000 does not fit in 7']
real paste + foreign hunk : GREEN
smuggled '+' in P1 hunk   : ["hunk adds 1 line(s): '+- P1: something I prefer'"]
```

席が作った現物が2方向から落ち、正しい貼り付けは別 session の hunk が並んでも緑のまま。

### 直したこと 2 ── 引用の形をした作り話

計画はこう書いていた ── Claude Code の hook 文書は frontmatter hook について「Frontmatter hooks follow workspace trust rules—they run after you accept the workspace trust dialog」と定めている、だから hook が発火しないときはまず workspace trust を疑え。

原文を取り直した(2026-09-24)。**その文は頁に無い。** "Hooks in skills and agents" 節が **skill** の frontmatter hook について定めているのは逆のことである:

> Frontmatter hooks in a project skill follow the same workspace trust rule as hooks in settings files. Claude Code registers them when you or Claude invoke the skill, including in a `-p` run in a folder you haven't trusted.

「信頼の dialog を受けてから走る」は**次の段落**で、そちらは **project subagent** の hook についてだった:

> Frontmatter hooks in a project subagent run only after you accept the workspace trust dialog for the folder the agent file came from. A `-p` session doesn't count as accepting it.

2つの段落を1文に混ぜ、掛かる対象を取り違えていた。しかもこの計画の hook は *project* skill にすら載らない ── 配るのは `~/.claude/skills/rika-chan`(user 面の symlink)で、project skill の trust 規則は最初から掛からない。段落を書き直し、依存していた「この条件は Phase 5 の観測1・観測2にもそのまま効く」も一緒に落とした。同じ頁の `once` の引用は逐語で取り直して、そちらは残した。

### 直したこと 3 ── 数え上げは、数え終わったふりをすると代償を測り違える

outside 席の1本目は refuted ── 計画は既に「codex に hook が無い」とは言っておらず、hooks.json も PreToolUse/PostToolUse も信頼の形も実測で書いてある。席が最後に付けた但し書き(「skill の SKILL.md frontmatter から装填する道は依然として文書に無い」)が、そのまま計画の結論である。

2本目は残った。計画は codex の層を「user / project / managed」と3つで数えていた。文書が名指すのは `~/.codex/hooks.json`・`~/.codex/config.toml`・`<repo>/.codex/hooks.json`・`<repo>/.codex/config.toml`・plugin 同梱の `hooks/hooks.json`・企業管理の `requirements.toml` で、さらに profile が重なり、project 側は根から cwd まで全部読まれる。席が言う per-agent TOML 層は、当たれる2頁では**確認できなかった**(custom-agent の頁は2つの URL とも 404)。ただし現物はこの機械に在る ── `~/.codex/agents/` に `researcher.toml` と `xlsx-router.toml` が `harness/agents/codex/` への symlink として立っていて、key は `name`・`description`・`developer_instructions`・`model`・`model_reasoning_effort` だけ、hook は無い。

数え上げが短いこと自体は誤りなので、両方の site を直した。効くのは**代償の大きさ**である ── 「採らなかった案」は「そこに置いた gate はその config 層のあらゆる codex session で走る」を却下理由にしていて、per-agent 層が `[hooks]` を受けるならその代償は agent 1本ぶんまで狭まる。可視条件(`~/.codex/agents/<名>.toml` に `[hooks]` を足して起動し、`config.toml` の `[hooks.state]` に entry が立つか)を書いて、**この計画では測らない**ことと、測っても結論は動かないこと(agent 層で受けても、それは codex の *agent* に紐づく装填で、`~/.agents/skills/rika-chan/SKILL.md` の frontmatter が読まれることにはならない)を添えた。

### この round が教えたこと

- **検査を1方向だけ強くすると、その裏が入口になる。** round 47 は old side を基線に当てて「出所は中身で決まる」と書いた。中身は両側に在る。強くした側だけを見て「塞いだ」と書くのは、round 47 の「偽の赤は出ない」と同じ半分読みである。
- **同じ頁からの引用でも、どの段落がどの部品について述べているかまで写さないと、引用の形をした作り話になる。** 頁を実際に読んでいても起きる ── 隣り合う2段落が似た語彙で違う対象を扱っているとき、記憶は対象のほうを落とす。citation 席が効くのはここで、rule 6 の「file を名指して逐語で引く」は「**どの節の、何についての文か**」まで含めて初めて検査になる。
- **数え上げの言い切りは、それを使って測った代償ごと間違う。** 「層は3つ」は単体では小さな誤りだが、却下理由の大きさがその上に載っていた。計画の中で数え上げが出てきたら、それが何の大きさを支えているかを見ること。
- **outside 席の refuted は無駄ではない。** 席が古い版を読んで出した1本が、計画の現行文を grep で読み直させ、結論が席の但し書きと同じ形になっていることを確かめさせた。

---

## Round 49

```
seats-rounds doc-ops-skill-b5d9c531 round 49: 4 findings (coldread=2, assumption=0, attacker=2, citation=0, outside=0), 0 without disposition
```

citation と outside が0に落ち、coldread が戻ってきた。4件すべて folded。

| id | 席 | 場所 | 指摘 | 処置 |
|---|---|---|---|---|
| r49-coldread-0 | coldread | `doc-ops-skill.md:644` | 抽出した規則が出典の限定を落とし、無条件の削除指示になっている | folded |
| r49-coldread-1 | coldread | `doc-ops-skill.md:2431` | done_criteria 例1 の後半(「todo の完了行が片づく」)を観測する判定が無い | folded |
| r49-attacker-0 | attacker | `doc-ops-skill.md:2504` | `allocate()` は前にしか進まないのに、`write_window()` は判定時点の占有を遡って読む | folded |
| r49-attacker-1 | attacker | `doc-ops-skill.md:3821` | 観測3の窓の右端が「次の起動、無ければ session 末尾」なので、あとの無関係な発話で緑の走行が赤くなる | folded |

### 直したこと 1 ── 逐語コピーのはずが、二部構成の規則を一文に畳んでいた

Phase 1 の hot path は `doc-sync.md` の規則の要約で、out_of_scope が「規則そのものを書き換えない」と縛っている。coldread が当てたのはこの一行である ── 「A completed item still in TODO Active moves out.」

出典を読むと二部構成だった。判定の側(`doc-sync.md:29`)は「no completed item left Active」と言うが、**自動で直してよい範囲**(`:11`、`:30`、`:41`)はこうである:

> Currency still moves completed items **the pass itself authored** out to decisions
> It must **not delete owner-authored** smelled lines.

計画が写した `:19`「A completed item still sitting in TODO Active」は**staleness の徴候**の一覧であって、削除の指示ではない。判定と自動修正を一文に畳んだ結果、「owner が書いた完了行を skill が黙って消す」という、出典が名指しで禁じている振る舞いが hot path の指示になっていた。同じ card の2つ下の箇条が「never delete an owner-authored line」と言っているので、**計画は自分と矛盾していた**。

`Route each decision` の側も同じ落とし方をしていたので、両方に限定を戻した。文言は markdown の箇条と `SKILLMD-OK` の逐語表の2箇所に在るので両方直し、2箇所が1字違わないことを空白を畳んで照合した(MATCH × 2)。

**この修正が Phase 5 に効く**ことを計画側に書き足した: Phase 0 が置く P1 の行を書いたのは**この計画**であって観測される走行ではないので、正しい規則の下では doc-ops はその行を surface する ── 動かすのは人である。acceptance が読む成果物(TODO の行 diff)はどちらでも同じ。

### 直したこと 2 ── done_criteria を一息で読むと、後半の観測を忘れる

例1 はこう言っている ── 「新規決定を1つ作って skill を使うと、その決定が unit記録として1ファイル落ち、**todo の完了行が片づく**」。判定は前半しか見ていなかった。unit が起動より後に書かれたことは round 42 以降きつく見ているのに、TODO の行はいつ消えても通る ── 手で消してから doc-ops を通す順序が、そのまま done_criteria の観測として成立していた。

後半にも同じ向きの判定を足した。`touched(path, needle)` を新設し、transcript の tool_use のうち引数に `docs/TODO.md` を含むものの時刻を集める ── 行を1本消す手は `Edit` でも `Write` でも `Bash` の heredoc でも打てるので、tool 名では当てられない。起動より後に触った跡が無ければ赤、最後に触ったのが起動より前なら赤。

doc-ops が自分で動かしたのか、surface したのを人が動かしたのかは**問わない** ── 上の修正1により後者になるが、どちらでも編集は起動より後に来る。

### 直したこと 3 ── 向きは合っていた。時制が違った

`write_window()` は「id の秒から1秒ずつ遡り、埋まっている限り下端を下げる」。attacker は `new_decision.py:161-185` を読んで、`allocate()` は `range(MAX_STEPS)` を `now` から**前へ**しか進まないと指摘した。読み直して確かめた ── そのとおりで、だからこそ遡りは正しい逆関数である(id の秒 = `now + k`、ただし直前の k 秒は**割り当て時点で**埋まっていた)。

欠陥は向きではなく**時制**だった。`write_window()` が読む占有は**判定時点**の姿である。record は append-only なので(消えた record は同じ判定が別に赤にする)、集合は増えるだけ ── k は大きすぎることは在っても小さすぎることは無い。つまり**帯は広がる側にしか誤らない**。広がれば「決められない」として transcript を読ませる手に落ちるだけで、偽の緑は買わない。

だから狭めずに3つ直した。(a) docstring に時制と誤差の向きを書き、**狭める向きに直そうとしないこと**を明記した ── 判定時点から「この record は走行中に足された」を決める術は無く、外した瞬間に帯は狭すぎる側へ倒れて偽の緑になる。(b) 遡りの上限が1つ多かった ── `step` は 0..119 で step 0 は「ずらさない」なので、ずれの最大は120ではなく **119**。直した。(c) 帯の message が幅を印字し、「広すぎる側にしか誤らない」と添えるようにした。

実測を docstring に入れた: この repo の unit 23件・relation 1件に隣り合う秒の組は**0** ── 現に帯は常に空である。

### 直したこと 4 ── 右端を決めないと、窓は session の末尾まで伸びる

観測3は「rika-chan の返りが6役を喋っていない」を見る。窓は round 40 番台で「貼り付けを挟む2つの起動の間」に絞ってあったが、**次の起動が無いとき** `hi` が `None` になり、そこから session の末尾までが走行の返りに数えられていた。起動し直さずに雑談を続ければ、きれいな走行が後の無関係な発話のせいで赤くなる。

`user_turns()` を新設して右端を「次の起動」と「owner が次に喋った時点」の早いほうにした。tool の返り(`tool_result`)は `type` が `user` の行に載るので数えない ── 数えると走行の途中で窓が切れる。

**緩めた側を隠さずに塞いだ**: owner が途中で口を挟んだあとに rika-chan が6役を喋っても、この窓はもう見ない。継続の発話と新しい依頼は形で区別できないからである。代わりに、起動と貼り付けの**間**に owner の turn が在る走行は、観測として**使えない**と名指しで赤にした ── 数えなくなる区間が観測に混ざらない。

実測:

```
attacker-1 case (tail after a new user turn): ['GREEN']
  same, but NO user turn before the tail : 6役語彙を拾って赤(同じ発話列なので走行の続き ── 正しい)
  dirty INSIDE the run still red          : 赤
  owner interjects before the paste       : 'interrupted at ...' で観測を却下
```

### この round が教えたこと

- **要約は、二部構成の規則で必ず片方を落とす。** 「判定はこう、ただし自動で直してよいのはここまで」という形の規則を一文に畳むと、落ちるのはほぼ常に**但し書き**のほうである。逐語コピーを約束した節では、出典の**文の数**を数えること。今回、計画は同じ card の中で自分と矛盾していた ── 矛盾が出るのは、但し書きだけが別の箇条に生き残ったからである。
- **done_criteria を一息で読むと、接続詞の向こう側の観測を忘れる。** 「A し、B する」は主張が2つ。判定を書いたら、done_criteria の例を**句点で割って**、句ごとにどの判定が見ているかを指せるか確かめること。
- **向きが正しい検査でも、読む時点が違えば別の検査になる。** `write_window()` は逆関数として正しく、欠陥は「いつの占有を読むか」だけだった。誤差の向きを言うときは、**どちらの時点の世界を読んでいるか**まで言わないと、round 47 と同じ半分読みになる。
- **窓を閉じ忘れると、無関係な時間が証拠になる。** 左端は3 round かけて詰めたのに、右端は `default=None` のまま放置されていた。区間を作る code は、両端を同じ回数疑うこと。

---

## Round 50

```
seats-rounds doc-ops-skill-b5d9c531 round 50: 6 findings (coldread=2, assumption=1, attacker=2, citation=1, outside=0), 0 without disposition
```

6件のうち**4件が同じ穴**を指していた ── round 49 で自分が「承知の上」と註に書いたもの。1件は owner へ返した。

| id | 席 | 場所 | 指摘 | 処置 |
|---|---|---|---|---|
| r50-coldread-1 | coldread | `:3328` | `touched()` は読取でも緑を買う | folded |
| r50-assumption-0 | assumption | `:3535` | 同上(呼び出し側から見て) | folded |
| r50-attacker-1 | attacker | `:3326` | 同上(註が自白している、と名指して) | folded |
| r50-citation-0 | citation | `:3535` | 同上(round 49 の fold が主張を果たしていない) | folded |
| r50-attacker-0 | attacker | `:1651` | 空行が全判定から外されており、空行の出し入れが素通りする | folded |
| r50-coldread-0 | coldread | `:2437` | done_criteria は面を限定していないのに、計画が Claude Code に狭めている | **owner** |

### 直したこと 1 ── 「承知の上」は、塞いだことにならない

round 49 で `touched()` を置いたとき、註にこう書いた ── 「当たりすぎる向きの誤差(その path を**書いた**だけの呼び出しも当たる)は、下で使う向きでは緑を買う側なので、**呼ぶ側がそれを承知で使う**」。

4席が独立に同じ場所を指した。手順はこうである: 先に手で TODO の行を消す → doc-ops を通す → `cat docs/TODO.md` を1回打つ。読んだだけの呼び出しが「起動より後に触った跡」として数えられ、done_criteria 例1 の後半が観測されたことになる。round 49 がこの判定を足した目的そのものが、この1手で消える。

`wrote(path, target)` に置き換えた。形で分ける ── `Edit`/`Write`/`MultiEdit`/`NotebookEdit` の `file_path` がその file を名指すか、`Bash` の command がその file への redirect・その file を名指す in-place editor(`sed -i`・`perl -i`)・`tee`・行き先がその file の `mv`/`cp` を持つか。**当てはまらない書き方は数えない** ── 落ちる側に倒した。落ちれば「観測し直せ」と言われるだけだが、拾いすぎれば偽の緑を買う。

実測(transcript の13形):

```
WRITE | Edit on the file          read  | Read the file
WRITE | Write on the file         read  | bash cat (read)
WRITE | bash redirect (write)     read  | bash git diff (read)
WRITE | bash append (write)       read  | bash grep (read)
WRITE | bash sed -i (write)       read  | bash sed -n (read)
WRITE | bash tee (write)          read  | Edit on another file
WRITE | bash mv into it (write)         (content が docs/TODO.md を含むだけ)
```

席が使った手 ── 起動後の `cat docs/TODO.md` ── はもう緑を買わない。

### 直したこと 2 ── 空行は「行」ではないことにされていた

`RIKA-SKILLMD-DELTA` の判定は4つとも `if l.strip()` で空行を外していた。だから空行だけを足し引きする変更は、追加判定・欠落判定・順序判定のどれにも当たらない。markdown では空行が段落を切り list を終わらせるので、これは見た目の構造を変える編集であり、acceptance が名指していない。

間隔で見る判定を足した。`gaps(ls)` が (非空行, その直後の空行数) の列を返し、**HEAD で隣り合う2本が現物でも隣り合っている**組についてだけ、間の空行数の一致を要求する。節ごと消した箇所は隣り合わなくなるので、削除では赤が出ない。置換で文面が変わった行は `derived()` の形で当てる。

実測: 無変更 GREEN / list の中への空行挿入 `('1. one', 0, 1)` / 空行削除 `('# rika-chan', 1, 0)` / 節まるごと削除 GREEN。

### owner へ返したこと ── 面の限定は計画が決めてよい幅を越えている

done_criteria 例2 はこうである ── 「rikachan を skill なしで走らせると最初の一手で拒まれる」。**面を限定していない。** Phase 5 はこれを Claude Code の面だけに狭めている。

狭める根拠として計画が持っているのは said#10「rikachanのskill自体にまずこのskillを走らせろというhookを追加する」で、owner が名指した機構(skill frontmatter の hook)が Claude Code のものだ、という**読み**である。読みであって、面についての owner の言葉ではない。同時に `registry.toml` の `targets = ["claude", "codex"]` は計画自身が両面へ配ると宣言しており、**配る面の片方では例2 が成り立たない**。

grill-plan の invariant はこれを planner の手から外している ── done_criteria を動かす split は grill に戻し、生き残る選択肢が2つある design split は可視条件つきで owner に返す。計画の当該箇所に未決として書き込み、2案と可視条件を並べた。計画は (i) の姿のまま置いてあり、そう書いてある。**ここでは何も決めていない。**

### この round が教えたこと

- **註に書いた自白は、修正ではない。** round 49 は穴を正確に言語化して、そのまま残した。4席が同じ場所を指したのは偶然ではない ── **自白の文そのものが攻撃の地図**になる。穴を言葉にできたなら、その時点で塞げる形も見えている。塞げないなら、判定は足すべきではなかった。
- **誤差の向きを選べる検査では、落ちる側に倒す。** `wrote()` は珍しい書き方を取りこぼす。取りこぼしは「観測し直せ」で済み、拾いすぎは偽の緑になる。round 49 の `touched()` は同じ選択を逆に倒していた。
- **判定から外した種類の行は、そこが入口になる。** 空行は4つの判定すべてで「行ではない」扱いだった。`if l.strip()` のような除外は、書いた時点では雑音除去に見えて、あとから読むと免除表である。
- **slot の言葉が限定していないなら、計画が限定してはいけない。** 狭めたくなったら、狭める根拠が owner の言葉(`said`)なのか session の読みなのかを見ること。読みなら、それは未決である。

---

## Round 51

```
seats-rounds doc-ops-skill-b5d9c531 round 51: 5 findings (coldread=2, assumption=0, attacker=2, citation=0, outside=1), 0 without disposition
```

round 50 で入れた `wrote()` に、2席が別々の入口から穴を開けた ── **直した翌 round に、その直しが標的になる。** outside 席の1件は refuted、ただし refute の中身は「計画ではなく **brief** が緩かった」である。

| id | 席 | 場所 | 指摘 | 処置 |
|---|---|---|---|---|
| r51-coldread-0 | coldread | `:3537` | 例1の前半 ── 起動より後の秒を名乗る unit は、この session が作った unit ではない | folded |
| r51-coldread-1 | coldread | `:3604` | 例1の後半 ── 「その file を書いた」は「**その行を**消した」ではない | folded |
| r51-attacker-0 | attacker | `:1665` | 末尾の空行は `gaps()` の対に入らない(実測で空) | folded |
| r51-attacker-1 | attacker | `:3406` | `target in named` ── `docs/TODO.md.bak` が当たる | folded |
| r51-outside-0 | outside | ── | PostToolUse は「成功した呼び出しの後」だけ | refuted |

### 直したこと 1 ── path を綴りで比べるのをやめた

`wrote()` は `target in named` で見ていた。`docs/TODO.md.bak` は `docs/TODO.md` を部分文字列として含むので、走行のあとに `.bak` を1本書けば緑が買えた。Bash 側の正規表現も同じで、path pattern に右の境界が無く `> docs/TODO.md.bak` が当たった。

両側を `same_file(tok, target)` に通す形にした ── `pathlib.Path(tok).expanduser().resolve()` と `(cwd / target).resolve()` の一致。`.bak` も `.orig` も別 repo の `…/other/docs/TODO.md` も、これで別の file になる。相対 path は process の cwd を基準に解けるので、註に「この block は repo 直下から走らせること」と書いた(計画の Validation は全部 `cd ~/harness/agent-harness` から始まる)。

Bash 側は部分文字列の走査をやめ、`;`・`|`・`&`・改行で切った片の**先頭語**で形を決めるようにした。`cp docs/TODO.md /backup/x` は行き先が target ではないので**読取**に落ちる ── 以前は `mv|cp` が command のどこかに当たれば書込だった。

### 直したこと 2 ── 「file を書いた」と「その行を消した」は別

`wrote()` が言えるのは「起動より後にその file を書いた」までで、done_criteria 例1の後半は「**todo の完了行が**片づく」である。先に手で P1 の行を消しておき、走行のあとで `docs/TODO.md` に無関係な1行を足せば、それだけで通った。

`removed(path, target, needle)` を足した ── その file への `Edit`/`MultiEdit` で、`old_string` が P1 の行を含み `new_string` が含まないものだけを数える。`Write` は数えない(全文書込の `content` にその行が無いことは、「この呼び出しが消した」と「もともと無かった」を区別しない)。`sed -i` も同じ理由で数えない。落ちる側に倒してあるので、赤が出たら Edit の形で観測し直す。

### 直したこと 3 ── unit を「この session が作った」跡が無かった

例1の前半も時刻の前後しか見ていなかった。`LEDGER-GREW` は「基線から増えた record」で unit を名指すので、**走行中に別 session が書いた unit** でもそこまで素通りする ── 計画は走行中の他 session の commit を明示的に許している。

作った跡を見る判定を足した: marker を落とした起動**以後**に、`new_decision.py\s+unit\b` を打った Bash か、その unit の path そのものへの編集があること。`ran()` は `Bash` の `command` field だけを見る(`typed()` と同じ理由 ── その綴りを**書いた**だけの呼び出しを拾わないため)。

実測 ── 27 形、0 失敗:

```
WRITE   Edit docs/TODO.md            read   Write docs/TODO.md.bak
WRITE   Write (repo 内の絶対 path)    read   Edit /other/repo/docs/TODO.md
WRITE   > / >> docs/TODO.md          read   > docs/TODO.md.bak
WRITE   sed -i / perl -i             read   sed -n / grep / cat / git diff
WRITE   tee -a                       read   cp docs/TODO.md /backup/x
WRITE   mv /tmp/new docs/TODO.md     read   heredoc python の open(...,'w')
REMOVED Edit が P1 を落とす           kept   Edit が P1 を残す
REMOVED MultiEdit が P1 を落とす      kept   全文 Write / .bak への Edit
RAN     new_decision.py unit         no     new_decision.py relation / 綴っただけ
```

### 直したこと 4 ── 末尾の空行

round 50 の間隔判定は `range(len(hg) - 1)` で**対**しか見ておらず、最後の非空行の後ろに続く空行は誰も数えていなかった(席の実測: `['A','B']` と `['A','B','']` で空)。HEAD の最後の非空行が現物でも最後であるときに限り、その後ろの空行数も引き比べるようにした ── 末尾の節ごと消した走行では両者が一致しないので、削除は赤を出さない。

実測: 無変更 GREEN / 途中の挿入 `('A',0,1)` / 途中の削除 `('A',1,0)` / 末尾に1本 `('B',0,1)` / 末尾から1本 `('B',1,0)` / 末尾に2本 `('B',1,2)` / 最終行ごと削除 GREEN。

### refuted ── 緩かったのは計画ではなく brief

outside 席は「PostToolUse は成功した呼び出しの後にしか発火しない(失敗は `PostToolUseFailure`)ので、claim 6 は広すぎる」と言う。**世界についてはその通りで、`url_resolves` も held である。** だが claim 6 はこの session が席へ渡した brief の文であって、計画の文ではない。計画は3箇所すべてで限定を書いている ── `:1960`「skill が起動して最初に**成功した** tool 呼び出しの後に marker が落ちる」に加えて event 表の "After a tool call succeeds" を URL つきで引き、`PostToolUseFailure` を名指し、そこから `once: true` の帰結(exit 2 と失敗は `once` を消費しないので、最初の何手かが失敗する間 hook は装填されたまま残る)まで導いている。doc-ops の SKILL.md に書き込む hot path の1行も `:646`・`:1999` で "first successful tool call" と逐語である。

処置: refuted。ただし**次の dispatch へ持ち越す修正は brief 側**で、同じ広すぎる文をもう一度席に渡さない。

### この round が教えたこと

- **直した所が次の標的になる。** round 50 の `wrote()` は、round 51 で2席から別々の入口を突かれた。新しい判定は新しい表面であり、その round の中で一番読まれていない code でもある。
- **綴りの包含は path の比較ではない。** `in` は `.bak`・`.orig`・別 repo を全部同じ file にする。file を指しているかは `resolve()` で決める ── そのぶん cwd への依存が生まれるので、依存は註に書く。
- **主張を分けて書くと、抜けが見える。** 「skill を通した」「その file を書いた」「**その行を**消した」「その record を**作った**」は全部別の主張で、計画は最初の2つだけを見ていた。done_criteria の1文を読点で割って、割った数だけ判定を持つこと。
- **席が指す「計画の誤り」が brief の誤りであることがある。** 席の材料はこちらが書いている。refute するときは、席の言い分が世界について正しいかと、その言い分が計画に当たるかを分けて確かめる ── 前者が正しいまま後者が外れる形が在る。

---

## Round 52

```
seats-rounds doc-ops-skill-b5d9c531 round 52: 5 findings (coldread=2, assumption=0, attacker=2, citation=0, outside=1), 5 without disposition — NOT ZERO. DO NOT STOP
```

| id | seat | 主張 | 処理 |
| --- | --- | --- | --- |
| r52-coldread-0 | coldread | `removed()` は tool 呼び出しの**結果**を見ないので、失敗した編集+別 session の削除で例1が通る | folded |
| r52-attacker-1 | attacker | 同じ穴を同じ行で独立に。許可を拒まれた `Edit` が「消した」ことになる | folded |
| r52-attacker-0 | attacker | `ran(…, r"new_decision\.py\s+unit\b")` は綴りしか見ない。実測で `printf %s "new_decision.py unit"` が当たる | folded |
| r52-coldread-1 | coldread | round 51 の fold は半分。別経路が成功も記録の同一性も見ないので、別 session の unit で緑が買える | folded |
| r52-outside-0 | outside | 「Claude Code 自身が未知の frontmatter key を弾く」は世界に反する | refuted（brief の誤り。plan は別の script を名指している） |

### 直したこと(1) — tool_use は「起きたこと」ではない

round 50・51 で入れた `wrote()` / `removed()` は、transcript の `tool_use` block を数えていた。**これは assistant の要求であって、結果ではない。** 許可を拒まれた `Edit` も、auto mode の classifier が止めた呼び出しも、exit 非0 で終わった `sed -i` も、成功した呼び出しと1字違わぬ形で transcript に残る。結果は**あとから `user` 側の行に `tool_result` block として**載り、`tool_use_id` で繋ぐしかない。

この repo の transcript 8本を走査して形を確かめた ── `is_error` の値は `True` / `False` / **欠落** の3通りだけで、欠落は image 結果(成功)。許可の拒否は `is_error: True` に、auto mode classifier の拒否も `is_error: True` になる(`Permission for this action was denied by the Claude Code auto mode classifier`)。`tool_use` の総数 2034 に対し結果の無いものは 0 だった。

足したのは2つ:

- `tool_results(path)` ── `{tool_use_id: (成否, 本文)}`。file ごとに1度だけ読む。
- `ok_id(path, tid)` ── 結果が**無い**呼び出しは `False`。中断や session の打ち切りで結果が残らなかったものを成功の側に数えないため、落ちる側に倒してある。

`wrote()` と `removed()` は、id がこの集合に無い block を飛ばす。

### 直したこと(2) — `ran()` を捨て、`allocated()` にした

round 51 が例1の前半に足した「`new_decision.py unit` を打った跡」は、**command 文字列の正規表現**だった。attacker 席は自分の手で2つ当ててみせた ── `printf %s "new_decision.py unit"` と、`unit` の後ろに語が続く形。綴りが在ることは打ったことではなく、打ったことは成功したことではなく、成功したことは**この** record を作ったことではない。coldread 席はその3段目を突いた: `LEDGER-GREW` は「基線から増えた record」で名指すだけなので、走行中に別 session が書いた unit でもここを通る。

`ran(path, pattern)` を消し、`allocated(path, unit)` に置き換えた。三つ揃って初めて数える:

1. `alloc_unit()` ── 片を `;` `|` `&` 改行で切り、basename が `new_decision.py` の token を探し、片の**先頭語**が python 系(または script そのもの)であること、その後ろの最初の非 flag token が `unit` であること。
2. `ok_id()` ── その呼び出しが成功していること。失敗した割り当ては record を作らない。
3. **結果**に `unit` の file 名が在ること。`scripts/new_decision.py` の docstring が「The path of the new record is printed on stdout」と言うので、印字された path が `LEDGER-GREW` の名指した record と同じであることが、割り当て先をこの記録に繋ぐ**唯一の紐**である。

### 実測(dry run、27 例、失敗 0)

`wrote(docs/TODO.md)` ── 成功した `Edit` ○ / 拒否された `Edit` ×(`is_error: True`)/ `is_error` 欠落 ○ / **結果の無い**呼び出し × / 成功した `>>` ○ / exit 非0 の `>>` × / 成功した `sed -i` ○ / `cat` × / `docs/TODO.md.bak` への `Write` ×。

`removed(docs/TODO.md, P1)` ── P1 を落とす成功 `Edit` ○ / 同じ `Edit` が拒否された × / 結果無し × / P1 を残す `Edit` × / P1 を落とす `MultiEdit` ○ / 全文 `Write` × / `.bak` への `Edit` ×。

`allocated(unit)` ── `python3 scripts/new_decision.py unit` が成功して当該 path を印字 ○ / 同じ呼び出しが exit 非0 × / 成功したが**別の** unit を印字 ×(= 別 session の unit)/ `printf %s 'new_decision.py unit' ; cat <unit>`(出力に unit 名が在る)× / `relation` × / 絶対 path 起動 ○ / `./scripts/new_decision.py unit` ○ / pipe の後ろの片 ○ / `grep -rn new_decision.py` + `ls <unit>` × / その綴りを `new_string` に書いた `Edit` × / 結果の記録が無い ×。

### refuted — r52-outside-0

席は**世界については正しく、計画については誤っている**。そして誤っている側は私の書いた brief である。

計画は「Claude Code が SKILL.md の frontmatter key を検査する」とは一言も書いていない。名指しているのは1つの script だけ ──

> `skillctl.py:190-203` は `~/.codex/skills/.system/skill-creator/scripts/quick_validate.py` を `/usr/bin/python3` で呼び、非0なら `skill-creator validation: <message>` を error に積む(`_dev/plan/doc-ops-skill.md:498`)

`quick_validate.py:40` の `allowed_properties` と `skillctl.py:190-203` を今回もう一度開いて、計画の引用と1字違わないことを確かめた。計画は実測出力を逐語で持ち、4行の実測表まで載せている。

誤りは **brief の claim 7** が これを "Claude Code's own skill validator" と呼んだことで、`r51-outside-0` と同じ失敗の形である。**向きにも注意** ── 計画は Claude Code の loader が `hooks:` を**受け取る**ことを要求している(brief claim 1)ので、「未知の key を黙って無視する」loader は計画を脅かさない。

claim 7 は script と path を名指す形に書き換え、「Claude Code 自身の loader は未知の key をどう扱うのか」を**答えの無い問い**として残した(`rounds.json.bak-r52` に backup)。

### この round が教えたこと

- **「呼んだ」と「起きた」は別の記録である。** transcript の `tool_use` は要求、`tool_result` は結果で、後者は別の行に、別の `type` で、`tool_use_id` でしか繋がらない。要求だけを数える検査は、拒否・中断・exit 非0 を全部「成功」として読む。
- **綴り → 起動 → 成功 → 同一性** の4段。round 51 は1段目で止まり、2席がその上の3段を別々に突いた。「打った跡を見る」と言ったときに何段まで見ているかを、毎回数えること。
- **同じ席が同じ round で2度同じ誤りを言うとき、それは brief の誤りかもしれない。** `outside` 席は2 round 続けて、私が書いた claim の言葉に当たった。席の指摘を折るか退けるかの前に、「席は世界について正しいか」と「その主張は計画に当たるか」を分けること。

---

## Round 53

```
seats-rounds doc-ops-skill-b5d9c531 round 53: 2 findings (coldread=1, assumption=0, attacker=1, citation=0, outside=0), 2 without disposition — NOT ZERO. DO NOT STOP
```

5件 → 2件。`assumption`・`citation`・`outside` の3席が今回 0 を返した。

| id | seat | 主張 | 処理 |
| --- | --- | --- | --- |
| r53-attacker-0 | attacker | `wrote()` は「その path へ成功して書いた」までで、**作った**ことではない。別 session が作った unit を1字編集すれば緑 | folded |
| r53-coldread-0 | coldread | done_criteria 例2は面を限定していないのに、計画は Claude Code 面だけで実装・観測する。`registry.toml` は両面へ配ると宣言している | **owner**(= r50-coldread-0、持ち越し) |

### 直したこと — 「書いた」と「作った」

席は実測で見せた ── 別 session が作った unit に対して `choice: A` を `choice: A ` にするだけの `Edit` を当て、round 52 の判定が時刻を返すことを確かめている。round 52 は「要求か結果か」を直したが、「書込か作成か」は直していなかった。

transcript で**作成が見えるのは `Write` の結果の文言だけ**である。この repo の transcript 10本を走査した結果、成功した `Write` の `tool_result` は次の2形しか現れない:

- 新規 ── `File created successfully at: <絶対 path>`
- 既存 ── `The file <絶対 path> has been updated successfully.`

`created(path, target)` を足し、unit 側の経路を `wrote()` から差し替えた。前者で始まり、呼び出しの `file_path` が `target` そのものを指すものだけを数える。

数えないものと、その理由:

- `Edit` / `MultiEdit` ── 存在しない file は編集できないので、当たれば必ず既存への編集である。
- `Bash` の redirect / `mv` ── `> f` は新規でも上書きでも同じ跡しか残さない。

もう一方の経路 `allocated()` には この検査が要らない ── `new_decision.py` は `O_EXCL` で作るので(`new_decision.py` の docstring: 「the file is created with O_EXCL, so a name that is already taken fails the create instead of overwriting it」)、**成功したことが作成したことを含意する**。

この形は product の文言に依っている。文言が変われば判定は赤に倒れる ── 黙って通る向きではなく、「観測し直せ」と言われる向きの誤差である。

### 実測(dry run、10 例、失敗 0)

`Write` が `File created successfully at:` ○ / 同じ `Write` の結果が `has been updated successfully` ×(上書き)/ 拒否された `Write` × / 結果の記録が無い × / **席の実測そのもの**(`choice: A` → `choice: A ` の `Edit`)× / `MultiEdit` × / heredoc redirect × / 別の unit を `CREATED` と言う結果 × / unit の `.bak` を作る `Write` × / 絶対 path の `Write` ○。

### owner へ持ち越し — r53-coldread-0(= r50-coldread-0)

席は計画の `:2481` にある**未決の段落そのもの**を引いて findings に挙げてきた。これは正しい振る舞いである ── owner にしか閉じられない疑いは、閉じられるまで毎 round 挙がってよい。

折ることも退けることもできない:

- done_criteria 例2「rikachan を skill なしで走らせると最初の一手で拒まれる」は**面を名指していない**。
- `registry.toml` の `targets = ["claude", "codex"]` は計画自身が両面へ配ると宣言している。
- Claude Code 面への限定が拠っているのは said#10 の**読み**であって、owner の言葉ではない。

二つの生き残る選択肢と、それぞれを選ぶ**見える条件**は計画に書いてある:

- (i) **Claude Code 面だけ**。said#10 が名指した機構(skill frontmatter の hook)を Claude Code のものとして理解していた、と owner が確かめる場合。計画はこのまま立ち、codex 面は out_of_scope として明記される。
- (ii) **codex 面にも効かせる**。配る面すべてで拒否を意図している場合。out_of_scope と done_criteria が変わるので、これは**新しい frame として grill に戻る**。

**この1件が開いている限り、audit は収束として報告しない。** round 53 の count は、この1件を除けば 0 である。

---

## owner 裁定 — audit は round 53 で pause

r53-coldread-0(= r50-coldread-0)を owner に出し、**(ii) codex 面にも効かせる** の裁定を得た(said#21「codex 面にも効かせる（grill に戻る）」、2026-09-24)。

計画が自分で書いていた可視条件がそのまま効く ── (ii) は **out_of_scope と done_criteria を変える**。grill-plan の invariant:

> Frame questions belong to grill. The moment planning surfaces a split that would change outcome, constraint, out_of_scope or done_criteria, STOP and take it back to grill as readings, never settle it here.

したがって **この audit はここで止める**。やったこと:

- 走っていた round 54 を dispatch 途中で停止(seat の結果は1件も land していない。`r54/` には briefs と plan の snapshot だけが残っている)。
- `rounds.py pause --state ~/.claude/seats-rounds/doc-ops-skill-b5d9c531 --reason "Frame change…"`。loop は round 53(2件: 1 folded / 1 owner)で凍結。
- 計画の頭に保留の banner を置き、`:2481` の未決段落に裁定を書き入れた。計画本体は裁定前の (i) の姿のまま凍結 ── 上書きしないのは、frame が settle したあとに差分で読み直すため。
- owner の言葉を grill の said 台帳へ逐語で記録(said#20「話題ごとに分けて私が commit する」、said#21)。grill table は `~/.local/state/agent-harness/grill/.claude-9dc7de5f7a-wAP-p1/`。

### 53 round で分かったこと(frame が変わる前の到達点)

- 総 findings は round 1 の 59件から round 53 の 2件へ。落ち方は単調ではなく、**自分の直した所が次の round の的になる**形で何度も跳ね返った(round 49→50→51→52→53 は全部、前の round の fix を次の席が突いている)。
- 最後の3 round が同じ1本の筋を掘っていた ── 「観測が、主張していることを本当に決めているか」。`touched` → `wrote`(書込と読取)→ `removed`(file と行)→ `ok_id`(要求と結果)→ `created`(書込と作成)→ `allocated`(綴りと起動と成功と同一性)。**どれも、前の段では緑が買えた。**
- `outside` 席は2 round 続けて、計画ではなく**私が書いた brief の言葉**に当たった。席の指摘を処理する前に「席は世界について正しいか」と「その主張は計画に当たるか」を分けること。
- frame の疑いは、席が何 round 挙げても席には閉じられない。`r50-coldread-0` は round 50 で出て、round 53 で同じ席がもう一度挙げ、owner の1語で閉じた ── そして閉じ方は「計画を直す」ではなく「計画を差し戻す」だった。

### 次にすること

`/grill` を開き、(ii) を新しい frame として readings から立て直す。少なくとも次の3つが frame の問いになる:

1. codex CLI に skill frontmatter hook 相当の機構が在るか。無ければ順序を何で担保するか(装填の粒度 ── config 層か plugin か)。
2. done_criteria の例2を「配る面すべて」でどう書くか ── 面ごとに別の例にするのか、面に依らない1文にするのか。
3. out_of_scope の「rikachan 以外のエージェントへの展開もしない」が、codex 面の rika-chan とどう両立するか。

---

## round 54 ── 計画を 5427 行から 749 行へ、instrument を直してから

`seats-rounds doc-ops-skill-b5d9c531 round 54: 26 findings (coldread=6, assumption=7, attacker=4, citation=6, outside=3), 5 folded, 18 waiting on the owner — STOP AND ASK THE OWNER`

### 先に instrument を直した(owner 裁定「skill 自体の欠陥として解決するのが先だ」)

17 loop 全部を数えたら **folded 2132 : refuted 65 : owner 16** ── 挙がった指摘の 96.3% が「計画を大きくする」で閉じられていた。大きくなった計画は次の round の的を増やす。この loop は round 37 で4席とも0を返し、skill の規定どおり5席目を足した round 38 から17 round 閉じず、その間に計画は 5400 行を超えた。

- `seats`: `declined` を第4の disposition として追加(真と認めたうえで、計画を変えずにリスクを引き受ける。note 40字未満は拒否)。収束の定義を「席が黙ること」から **「計画が動かないこと」**(その round の fold が0)へ。`owner` 案件は独立の停止に ── さらにこの round で、**fold と同居していても owner が勝つ**ように直した(2つ目の commit)。直す前の判定は今回ちょうど "5 folded — DO NOT STOP" を返し、18件の owner 案件を埋めていた。
- `seats`: phase 200行上限を `rounds.py run` が強制。導出は `_dev/plan/` の全計画 ── 病理なく収束した12本の最大 phase が172行、収束しなかった3本の最小が325行。
- `grill-plan`: **「計画は決定を持ち、実装は Target が持つ」**を本文に。`declined` の使いどころを「計画の executor や owner を疑う検査を足したくなったとき」と名指し。(この file は別 session の1行と同居しているため未 commit、owner が分割する。)

### 計画の圧縮 ── 5427 → 749 行

貼られていた検証 block 9本(4838行、計画の 89%)は**どれも `python3 - <<'PY'` の heredoc で、1つも file にならなかった**。committed でも tested でもない使い捨ての code を、54 round にわたって仕様として敵対的に読ませていた。

`_dev/plan/doc-ops-checks/` へ逐語で移設(`precondition.py`・`baseline.sh`・`phase0`〜`phase4`・`phase5`・`phase5_commits`)。計画側は `cd ~/harness/agent-harness && python3 _dev/plan/doc-ops-checks/phaseN.py` の3行に。全 phase が上限内に収まった ── 57 / 194 / 105 / 36 / 125 / 163。

移設に伴って直したこと: 検査 script は計画 file と同じ Phase 0 の commit に入り、**以降は計画 file と同じく凍結する**(`precondition.py` と `phase0.py` の `CLEAN` が prefix で許し、`PLAN-FROZEN` が blob ではなく **tree の oid** で見る ── 中身だけを見ると検査を1本消した走行と足した走行がどちらも素通りする)。赤を消すために検査を書き換える道を、計画の散文を書き換える道と同じだけ塞ぐため。

### disposition

- **folded 5** ── `PHASE_TARGETS['4']` が `harness/config/hooks.toml` を落としていた(3席)。観測節の数が散文で3、検査で4だった(2席、said#21 で 2b を足したときの取り残し)。どちらも設計の選択を含まない forced correction。
- **declined 3** ── 観測2bが rollout を遡って doc-ops の先行走行を探さない(2席)。これは **owner が自分の受入検査を自分で偽装する**経路で、owner が自分の機械で自分の基準を観測する話。計画が owner に、owner の望まない証明を課すことはできない。/ codex の暗黙起動(description 一致)が綴り判定を迂回する(outside)── 計画が既に明記している限界で、閉じるには別の機構が要る = frame の問い。
- **owner 18** ── 席は正しい。閉じられるのは owner だけ:
  1. **codex 面に marker を作る経路が無い**(4席)。marker hook は doc-ops の frontmatter に在り、codex は frontmatter hook を読まないと計画自身が書いている ── codex では doc-ops を通しても marker が生まれず、gate は永久に拒む。
  2. **claude 面の gate が自分を解除する**(5席)。`tool_input` に `rika-chan` の綴りが無ければ exit 0 で通り、`once: true` がそこで hook を外す。最初の一手が普通の command なら gate は消える。
  3. 1と2に従属する4件 ── `[[hooks]]` 行が `script` を持たない(`render_harness.py:198-199`)、`--check` は runtime hook を render しない(`:447-453`)、`CODEX-BLOCK` の exit 2 前提、`tests/test_render_harness.py:114-142` が codex に SessionStart 1本しか許さない。どれも「codex 側の機構が何になるか」が決まれば1行ずつの fold。

1と2は同じ1つの問い ── **gate は何を鍵にするのか**。frame へ戻す。

### round 54 の続き ── owner 裁定で18件が閉じた

owner「詰めましょう」。frame へ戻さず、この場で gate の設計を決めた。

**Q2(claude 面の gate が自分を解除する)は選択ではなかった。** 綴り判定の理由として計画が書いていたのは codex 面のことだけ ── 「codex 面ではこの hook が全 prompt で走るので、ここを素通りさせないと codex の全 session を拒む gate になり、out_of_scope を破る」。claude 面では hook が rika-chan 自身の frontmatter に在り、**rika-chan を起動した session にしか登録されない**ので、装填の仕組みが既に絞り込みになっている。そこで綴りを見たせいで、普通の最初の一手が exit 0 =「成功した走行」となり `once: true` が hook を外していた。`PreToolUse` 枝から綴り判定を落とし、`MECHANISM-OBSERVED` に「綴りを含まない最初の一手(`git status --short`)が exit 2 で拒まれる」を足した。

**Q1(codex 面に marker を作る経路が無い)は本物の選択で、owner は「非対称を受け入れる」を採った。** codex が宣言している event に `PostToolUse` は無い(`surfaces.toml:27`)ので、doc-ops を見られるのは `UserPromptSubmit` だけ。同じ config 層 hook が両方の仕事をする ── prompt が `doc-ops` を名指せば marker を置き、`rika-chan` を名指せば marker を見る。**先に置いて、あとで見る**ので、1つの prompt が両方を名指した形は通る。

裁定の代償を計画に明記した: **codex 面の marker が証明するのは「owner が doc-ops を頼んだ」までで、doc-ops が走ったことは証明しない。** claude 面(`PostToolUse` は成功した呼び出しにしか発火しない)より弱い主張になる。綴り判定の限界と同じ種類・同じ理由で受け入れる。強くする道は codex plugin で、可視条件つきで「採らなかった案」に在る。

従属していた4件も同時に折り込んだ:
- `[[hooks]]` 行に `script = "skills/rika-chan/reference/doc_ops_gate.py"`。`render_harness.py:198-199` が `script`/`external_script` のちょうど一方を要求し、`:201-203` が repo 相対で実在を確かめる。置き場は `harness/hooks/` に縛られない。`CODEX-HOOK-DECLARED` は script の同一性も見るようにした ── render は実在する repo 相対 path なら何でも受けるので、event の顔ぶれだけでは「この行が gate を走らせる」は決まらない。
- `--check` は runtime hook を render しない(`:447-453`)。`CODEX-HOOK-DECLARED` が `runtime_expected()` を tmpdir で直接呼び、codex 側 payload が `UserPromptSubmit` で `doc_ops_gate.py` を走らせることを見る。CLI を `--runtime-out` 付きで叩かないのは、静的な生成物まで書き直しに行って検査が作業 tree を触るため。**この場で独立に裏が取れた**: 今日 `runtime_expected()` を呼ぶと codex 側は `SessionStart` 1本しか render しない。
- それがそのまま `tests/test_render_harness.py:114-142` の assert なので、行を1つ足せば `scripts/check.py` が必ず落ちる。同 file を Phase 4 の Targets と `PHASE_TARGETS['4']`(両写し)に足した。
- `CODEX-BLOCK` が測る前に `MECHANISM-OBSERVED` が exit 2 を決め打っていた。codex 面の拒否は `codex_refused()` が「exit 2、または exit 0 と stdout の `{"decision": "block"}`」のどちらでも読む。通す側は逆に**両方**を要求する(exit 0 **かつ** block 決定が無い)── 常に決定 JSON を書く gate は codex の全 session を拒む gate で、exit code だけでは見えない。

`26 findings, 23 folded, 3 declined, 0 owner — NOT ZERO. DO NOT STOP`。計画が動いたので次の round は走る。Phase 4 は 125 → 140 行で上限内。

**記録の置き場について**: この frame の grill table(`.claude-9dc7de5f7a-wAP-p1`)は期限切れで消えているため、裁定を `said` 台帳へ逐語で戻すことができなかった。別 session の table には書いていない。裁定は計画本文(Phase 4、marker の意味の非対称)とこの trail に在る。decisions への記録はまだ。

## round 55 ── instrument を直してから、14件を検査 script 側で閉じた

`14 findings but holes ['outside'] — a hole is not zero`。coldread=4・assumption=2・attacker=6・citation=2。round 54 の26件から14件へ。

**まず `outside` の穴の原因が seats 側の欠陥だった。** 900s で timeout、`invocations: 0` ── app は一度も答えていない。brief が 356,786 字あった。内訳を見ると、`rounds.py` の stateless 経路が**計画の diff を無条件に足していた**。`outside` は catalogue が `tools: web` / `withhold: the repository tree` と定めた席で、file を1つも開けない。その席に「`read the CURRENT plan file`」と言い、計画の diff を貼るのは、開けない file を読めと言っているに等しい。

diff 自体にも上限が無かった。この loop の55 round を全部測ると、diff の中央値は 19,121 字、p90 が 57,074 字 ── ところが round 55 は **345,423 字**で、これは計画本文(116,426 字)より**大きい**。diff は「どこが動いたか」への指し示しなので、指す先より大きくなった時点で、指し示しのほうが高く付く。

2つとも直した(`f2e9548f`):
- file を開けない席には diff も「計画を読め」も送らない。判定は `catalog.TREE_REACHING_TOOLS` の1箇所で、`ledger.py` の `assertion_capable` も同じ集合を読む(写しを2つ置くと黙って離れる)。
- diff が計画より大きい round は diff を送らず「丸ごと読め」に替える。**定数を発明していない** ── 境界は計画自身の大きさ。55 round のうち踏むのは3つだけ(r2・r4 は計画が毎 round 倍になっていた頃、r55 はこの refactor)なので、残り52 round は一切変わらない。
- round 55 の brief を直した instrument で組み直すと **1,659,164 字 → 54,314 字**。

**14件の裁き ── 全部 folded。ただし計画は1行しか増えていない(764 → 765)。** 折り込み先が計画の散文ではなく検査 script になったからで、これが refactor の目的そのものだった。ratchet の燃料は計画の膨張で、実装が Target に出た今、修正は Target に落ちる。

5つの本物の欠陥に畳める:

1. **通過 probe が拒否の形を見ていなかった**(coldread・attacker・citation の3席が別経路で同じ穴を指した)。round 54 の trail に「通す側は逆に両方を要求する」と**書いた**が、`phase4.py` の実際の通過 probe 3本は `returncode == 0` しか見ていなかった。主張と code が食い違っていた。`codex_passed(r) = r.returncode == 0 and not codex_refused(r)` を置き、5本すべてをそこに通した。計画の Acceptance も「exit 2 で拒まれる」という決め打ちを外した。
2. **hook を配る手が無かった**(coldread・assumption)。`hooks.toml` に書き、`render_harness.py --check` が緑になっても、`~/.codex/hooks.json` は `harnessctl.py:270-271` が install のたびに作る symlink で、`--check` はそれを張り替えない。つまり codex は古い render を読んだまま、Phase 5 の観測2b が owner に「配ってもいない hook を trust しろ」と頼むことになっていた。新 label `CODEX-HOOK-INSTALLED` が実際の `~/.codex/hooks.json` を読み、Phase 4 の Targets に `python3 scripts/harnessctl.py --machine mac-main install` を足した。**`--machine mac-main` を省けない** ── 裸の `install` は hostname(`ivymeenoMacBook-Air.local`)で render するが、既存の symlink 群が指すのは `rendered/mac-main/` で、省けば device identity が分岐する(`docs/decisions/2026-07-19-harvest-family.md` の実例そのもの)。label が1つ増えたので、`WANT`・計画の期待語数(7→8)・`confirmation` の label 集合(37→38)・`phase5.py` の `want_labels` を揃えた ── 4箇所が一致していることは機械で確かめた(union 38 = want_labels 38、順序も一致)。
3. **`OURS` が Phase 4 の Target 2本と検査 directory を落としていた**(assumption・attacker・coldread)。`harness/config/hooks.toml`・`tests/test_render_harness.py`・`_dev/plan/doc-ops-checks/` が最後の掃き出しに出ないので、gate の宣言そのものと、それを縛っている test を、未 commit のまま残しても緑だった。両写しに足し、`OURS` block が byte 単位で一致していることを確かめた。
4. **検査の顔ぶれが prefix でしか守られていなかった**(coldread・attacker)。凍結が始まるのは Phase 0 の commit からなので、その前に検査を1本足す・1本消すのは素通りだった ── 判定そのものを差し替える窓。`checkset.py` が10本を名指し、`precondition.py` と `phase0.py` の `CLEAN` が prefix ではなく**顔ぶれ**で照合する。定義は1箇所。
5. **宣言行の key 集合が閉じていなかった**(attacker)。`render_harness.py:240-271` は同じ行の `matchers` / `timeouts` も読むので、4つの値が計画どおりでも、`matchers` を足せば掛かる prompt が絞られ、`timeouts` を 0 にすれば gate は毎回時間切れで死ぬ。許す key を `id`/`script`/`claude_events`/`codex_events` ちょうどに閉じた。また `tests/test_render_harness.py` が `assertEqual` で codex の event 列を**ちょうど**2本と言い続けていることも見るようにした ── `assertIn` に緩めれば、以後この repo は codex 面に何本生えても気づかない。

**citation 席の反例は、owner 裁定の範囲内で計画の主張のほうを直した。** codex 面の marker は綴りしか見ないので、`doc-ops は使わず $rika-chan だけで行く` のような**否定的な言及でも marker は立ち、その prompt は通る**。裁定(「非対称を受け入れる」)は機構を変えない側なので、機構は触らず、計画が立てていた主張を実際の強さまで下げた ── marker が証明するのは「owner が doc-ops を頼んだ」ではなく「その prompt に `doc-ops` の綴りが在った」まで。否定を綴りから読み分ける probe は置かないことも、理由を添えて書いた(「使わない」と「使わないわけではない」を分ける regexp は無い)。

**残る穴は `outside` 1つ。** 次の `run` がその席だけを再 dispatch し、他の4席は zero ではないので通常どおり回る。

## round 56 ── `outside` が5 round ぶりに答え、8件は私が round 55 で作った傷だった

`8 findings (coldread=4, assumption=1, attacker=2, citation=1, outside=0), 8 folded`。穴は無い。26 → 14 → 8。

**`outside` が答えた。** `invocations: 1`、8本の URL(Claude Code の hooks/skills、codex の hooks/skills、`quick_validate.py` の実物、git の3本)を読んで `findings: []`。brief を 356,786字 → 25,764字 に絞った instrument の直しが効いた ── この loop は `outside` の返りを5 round 続けて落としていた(`chatgpt.py:154` がその記録)。計画が世界について立てている主張は、外から裏が取れたことになる。

**8件のうち6件は round 55 の私の折り込みが作った傷で、4席が同じ round で指した。** 内訳は2つ。

**(1) label 一覧の写しを片方しか直していなかった。** `CODEX-HOOK-INSTALLED` を足したとき `phase5.py` の `want_labels` は 38 にしたが、`phase5_commits.py` に**別の** `WANT37` が在ることに気づいていなかった。結果は executor にとって致命的で、正しく書いた `confirmation` が commit **前**の検査(`LEDGER-GREW`)を通り、commit **後**の検査(`COMMITS-FINAL-OK`)に `unexpected CODEX-HOOK-INSTALLED` として拒まれる ── 検査 script は凍結されているので直す道が無く、その走行は詰む。coldread・assumption・attacker・citation の4席すべてがこれを指した。

直し方は写しを揃えることではなく、**写しを無くすこと**にした。`checkset.labels()` が各 phase の検査 script の `WANT` そのものを読んで畳む ── 手で維持する一覧は repo から消えた。読めなければ例外を上げる(fail-closed)。同じ日に `TREE_REACHING_TOOLS` の写しを1つにまとめたのと同じ教訓で、今度は自分が代償を払った側だった。計画の散文に残っていた古い数(`37個`・`36 label` が2箇所)も直した ── `37` と `36` は互いにも食い違っていたので、これは round 55 より前からの傷でもある。

**(2) `harnessctl install` についての私の説明が偽だった。** 計画に「この install は skill ではなく harness 面を張り替える」と書いたが、`HarnessManager.install()` は先に `self.skills.install()` を**名前なしで**呼ぶ(`harnessctl.py:683-688`)ので、登録済みの全 skill が対象に入る。coldread と attacker が別経路で同じ偽を指し、source を読んで裏を取った。計画を実際の姿へ直した: **`--dry-run` を先に走らせる**、`--replace` を付けない、dry-run が out_of_scope の lane(`grok-ops`・`herdr-ops`)を `ok-link` 以外で名指したら止めて owner に返す。戻し方も正確にした ── install が出す id は skill 側と surface 側を束ねた **group id** で、1回の rollback で両方戻る(`harnessctl.py:777-788`)。

**残る2件は、round 55 の折り込みが浅かったという指摘だった。**

`checkset.py` を足したのに Phase 0 の Targets は「9本」のままで、`checkset.CHECKS` は10本を要求していた ── 計画に従った executor が1本足りない状態で `precondition` に拒まれる。10本に直した。

そして顔ぶれだけでは足りないという指摘(coldread)。検査を1本**弱めて**から Phase 0 が commit すれば、以降の凍結はその弱めた姿を正本にする ── 検査が自分で自分を祝福する道で、「赤を消すために検査を書き換える道は、計画の散文を書き換える道と同じだけ塞ぐ」という Global Constraint に穴が空いていた。`checkset.head_errors()` が10本すべてを HEAD と byte 単位で比べ、`precondition` と `CLEAN` の両方が走らせる。検査 script を「汚れていてよい path」から外したので、**凍結は Phase 0 の commit からではなく走行の開始から**になった ── これらは計画と同じく走行前から commit されているので、これが正しい姿である。

計画は 765 行のまま(今回は増減ゼロ)。phase 行数 58 / 194 / 105 / 36 / 141 / 163。label の整合は機械で確かめた ── `checkset.labels()` の38個が計画の `confirmation` 列挙と順序まで一致し、6 phase それぞれの散文 label 列がその phase の `WANT` と一致し、散文が名乗る語数も全部合っている。

## round 57 ── 4件、全部が前 round で私が書いた1文について

`4 findings (coldread=1, assumption=2, attacker=1, citation=0, outside=0), 4 folded`。穴なし。26 → 14 → 8 → 4。`citation` と `outside` が0。

4件とも round 56 で私が足した「`--dry-run` を先に走らせて触る先を読む」の1文を撃っている。2つの独立した誤りが在った。

**(1) その preview は1行も出さずに落ちる**(assumption)。`codex/hooks` の `_surface_status` は target ではなく**中身**で判定する label で(`harnessctl.py:331-339` ── render は毎回新しい version directory を作るので target は必ず変わる)、この計画は中身を変えるのだから、宣言を足した時点で必ず `drift` になる。`install_surfaces` は `ok-link` でない dest が実在すれば `replace` 無しで `collision` を上げ、その判定は `dry_run` の分岐より**手前**に在る(`:461-467`)。**つまり `--replace` は任意ではなく必須で、前 round に書いた「`--replace` を付けない」は誤りだった。**

**(2) 可視条件が実在しない語を名指していた**(coldread・assumption・attacker)。`ok-link` は `_surface_status` の内部の語で、`install --dry-run` が skill について出すのは `OK <target>/<skill> already linked` / `LINK` / `COPY`。executor に語の対応を推測させる可視条件になっていた。

直し方は preview を **`harnessctl audit`** に替えること。読むだけで、skill も surface も1行ずつ `target= name= status=` で出し、skill 側も `status=ok-link` の語を実際に使う。可視条件は `GOOD_STATUSES`(`harnessctl.py:33`)の外に出た行。

**そして実際に走らせて、これが仮定ではないことが判った。** 今日の `audit` は31行のうち30行が良い status で、`target=surface name=claude/settings-env status=drift` の1行だけが外に出ている。この計画とは無関係な既存の drift で、`--replace` はそれも一緒に書き直す。だから Phase 4 はここで**必ず**止まり、「先に直す」か「承知の上で通す」かを owner が決める ── executor は決めない。計画にその1行を名指しで書いた。

計画は 765 → 769 行。harnessctl についての私の主張が2 round 続けて偽だったので、今回は source を読んだうえに実際に `audit` を走らせて裏を取った。

## round 58 ── 8件。私の直しが矛盾を残し、`outside` が docs の逐語を返した

`8 findings (coldread=3, assumption=2, attacker=1, citation=1, outside=1), 8 folded`。穴なし。4件から8件へ**戻った** ── round 57 の直しが新しい面を開いたということで、ratchet ではなく普通の振れ幅。

**(1) 矛盾を消し忘れていた**(coldread・assumption・attacker)。round 57 で「`--replace` は必須」と書いたのに、**同じ段落の1つ前の文**に「`--replace` を最初から付けない」が残り、実行例の command にも `--replace` が無かった。executor は相反する2つの命令のどちらを採るか推測することになる。古い文を消し、command に `--replace` を入れた。ついでに「前 round に書いたのは誤りだった」という自己弁明も計画から抜いた ── 対話が決めたことは trail に在るべきで、計画本文に反論を書き足すのは grill-plan が禁じている膨張の道そのもの。

**(2) 止まる条件が、予定どおりの姿でも止まっていた**(coldread・assumption・citation の3席)。Phase 1 が `registry.toml` に doc-ops を**登録**する一方、runtime link を張るのは Phase 5 手順2。だから Phase 4 の `audit` は `claude/doc-ops` と `codex/doc-ops` を `missing` で報告する(`skillctl.py:533-551`)── `GOOD_STATUSES` の外なので、既知の `settings-env` drift を直したあとでも Phase 4 は必ず止まる。**私が引いた「31行のうち30行が良い」という実測は doc-ops 登録前のもので、Phase 4 の姿を表していなかった。** 止まる条件を「`codex/hooks` の drift と doc-ops の2行**以外**が外に出ていたら」に直した。

併せて、この install が doc-ops も一緒に導入してしまうことを明記した ── `skills.install()` は名前なしで全 skill を採るので避けられない。Phase 5 手順2の `skillctl install doc-ops` はそのとき `OK claude/doc-ops already linked` を出して素通りし(`skillctl.py:376-379`)、衝突にはならず、**transaction id が出ないことが在る**。

**(3) `audit` は読むだけではなかった**(coldread)。`HarnessManager` は構築時に `rendered/<machine>/<stamp>/` を作ってそこへ render する(`harnessctl.py:220-233`)ので、走らせるたびに state に1 directory 残り、そこが書けない環境では audit 自身が `PermissionError` で落ちる。repo は触らない。その副作用と失敗条件を書いた。

**(4) `outside` が docs の逐語を持って戻ってきた。** 計画は `PostToolUse` の脚注で「失敗した呼び出しは別 event の `PostToolUseFailure` が受ける」と書いていたが、docs はこう言っている ── 逐語で `This event doesn't fire for tool calls rejected before execution: an unknown tool name, input that fails schema or tool-specific validation, or a permission denial.` `url_resolves` assertion として `verify.py` が当てたので、これは席の要約ではなく page の字である。

機構は変わらない(`once: true` が外れるのは**成功した**走行だけなので、実行前に弾かれても実行後に落ちても hook は残る)。変えたのは主張の広さで、計画が要るのは「成功しなかった呼び出しでは hook が残る」ことだけだから、どの event が受けるかは書かないことにし、**`PostToolUseFailure` を「失敗は全部ここで見える」根拠に使ってはいけない**と明記した。これが `outside` 席の値打ちそのもの ── repo を読める4席は、repo に無い page の字を確かめられない。

計画は 769 → 774 行。Phase 4 は 141 → 150 行で上限内。

## round 59 ── 3件、3席が同じ1点。私の fold が半分だけ正しかった

`3 findings (coldread=1, assumption=1, attacker=1, citation=0, outside=0), 3 folded`。穴なし。8 → 3。

round 58 で「Phase 5 の `skillctl install doc-ops` は transaction id が出ないことが在る」と書いた。**半分だけ正しかった。** `Manager.install()` は dest を調べる**前**に `_new_transaction("install")` を作り、最後に必ず `committed` にして id を返す(`skillctl.py:361`・`:429-433`)。だから id は**必ず出る**。違うのは中身で、全部が already-linked なら manifest の `actions` が**空**になる。

そしてここからが本題で、3席が揃って指したのはその先だった ── **空の transaction を rollback しても doc-ops の link は消えない。** 張ったのは Phase 4 の `harnessctl install --replace` だからで、消す handle はそちらの group id である。ところが Phase 5 の Escalation は従来どおり「install を最大2回走らせる。別々の transaction なので id も2つ在り、走らせた回ごとに控えて戻す」と言ったままだった ── executor は相反する2つの回復手順から選ぶことになる。私が Phase 4 側に正しい handle を書き足したことが、Phase 5 側との矛盾を作っていた。

併せて、控え損ねたときの回収手順(`actions[].dest` のどれかが `/doc-ops` で終わる最新の1件)が空の transaction に当たらないことも指摘された。**当たらないのが正しい**ので、そう書いた ── 当たる transaction が在るのは Phase 4 の install を走らせていない走行だけで、そのときだけ手順2の id が実体を持つ。手順4の `install rika-chan --replace` は precondition が発火したときだけ走り、実際に張り替えるので id も実体を持つ ── こちらは従来どおり。

計画は 774 → 776 行。Phase 5 は 163 → 165 行。

この3 round(57・58・59)は全部、私が harnessctl / skillctl の transaction について書いた文の不正確さを追っている。3 round とも source を読んで裏を取ってから直した。

## round 60

```
seats-rounds doc-ops-skill-b5d9c531 round 60: 1 findings (coldread=0, assumption=0, attacker=1, citation=0, outside=0), 1 without disposition — NOT ZERO. DO NOT STOP
```

Four of five seats returned zero, `outside` among them. The one finding was
`attacker`'s, against round 59's own fold.

**folded — `r60-attacker-0`, Phase 5 Escalation.** Round 59 established that
step 2's `skillctl install doc-ops` always prints a transaction id but normally
stacks nothing in `actions`, because Phase 4's `harnessctl install --replace`
has already linked every registered skill. It then went one sentence too far
and said the only run where that id has substance is one where Phase 4 was
skipped. That is an exhaustive claim and it is false: the transaction is also
nonempty when a doc-ops link is removed between Phase 4 and Phase 5, when
Phase 4 links one target and not the other, and when `codex_legacy` still
holds an old copy — `retire_legacy` appends an action for it even though both
live links are already correct (`skillctl.py:413`). The cost of the error is
not cosmetic: an executor holding a real, narrow step-2 handle would distrust
it on the plan's word and pull Phase 4's group id instead, which undoes every
skill and every surface in one call (`harnessctl.py:777-788`).

Fixed by keying the rule on something the executor can see rather than on a
counterfactual about which phases ran. `skillctl` says which it did in its own
output: `OK <target>/<skill> already linked` appends no action (`:378`), while
`LINK`/`COPY` (`:382-384`) and `RETIRE` (`:413`) each do. If every doc-ops line
is `OK ... already linked`, the transaction is empty and the handle that
removes the links is Phase 4's group id; if any line is not, that id is real
and is the narrower handle to prefer. The recovery path for a lost id — the
newest manifest whose `actions[].dest` ends in `/doc-ops` — reads off the same
line, and still correctly matches nothing when the transaction is empty.

Plan: 776 lines, unchanged. Phases 58 / 194 / 105 / 36 / 150 / 165.

## round 61 — converged

```
seats-rounds doc-ops-skill-b5d9c531 round 61: 0 findings from all 5 seats (coldread=0, assumption=0, attacker=0, citation=0, outside=0) — converged
```

Zero from every seated reviewer on a round with no holes. Checked before
reading it as convergence: all five landed `ok: true` with no error, each with
`invocations: 1`, so none of the five zeros is a dead seat or a timeout
answering silently. The plan file was byte-identical to the snapshot the
briefs were built from, and no seat was carried — `coldread`, `assumption`,
`attacker` and `citation` each resumed their own session and looked again;
`outside` ran cold, as it does every round, `chatgpt` not being resumable.

**Totals across the audit.** 61 rounds, 499 findings: 481 folded, 13 refuted,
3 declined, 2 taken to the owner. Seats: `coldread` (coverage), `assumption`
(the interfaces), `attacker` (the validations), `citation` (the quoted
sources), and `outside` from wave 2 (runtime `chatgpt`, the world the seated
reviewers cannot check).

**Where the plan ended.** 776 lines, phases 58 / 194 / 105 / 36 / 150 / 165,
every one under the 200-line cap. The plan carries decisions; the ten check
scripts under `_dev/plan/doc-ops-checks/` carry the implementation of them,
and the last three rounds each absorbed their findings for +1, +0 and +0 plan
lines — which is what that split was for.

The audit is closed. Acceptance is the owner's: the plan and this trail go to
them, and nothing here starts executing.

## post-convergence edit, 2026-09-25

One sentence added to Phase 4, after the audit closed at round 61. Recorded
here rather than folded silently, because the plan the seats converged on is a
specific byte state and this moved it.

Phase 4 named a live, unrelated drift row — `target=surface
name=claude/settings-env status=drift` — as a stop the owner would have to
rule on before the install could run. The owner chose to fix it first, and it
is fixed: the cause was `SEATS_DEFAULT_RUNTIME=codex` living in
`~/.claude/settings.json` with no declaration in `harness/config/settings.toml`,
which that file's own comment names as the shape that gets eaten by the next
install. Declared with its live value in commit `61049653`; `audit` now
returns no row outside `GOOD_STATUSES`.

The added sentence says so and says that the row should therefore not appear
at run time — and that if it does, it is a different drift and the general
stop condition above it applies unchanged. No decision moved: the stop
condition, the three allowed rows and the escalation are all as the seats left
them. Plan 776 lines, phases 58 / 194 / 105 / 36 / 150 / 165.
