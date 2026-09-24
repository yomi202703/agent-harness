# wreck 実装計画 ── 監査の記録

## 2026-09-19 自己監査 (seats に出す前)

grill-plan の自己監査チェックリスト 6 項目を draft に当てた。

| # | 項目 | 結果 |
|---|---|---|
| 1 | Coverage (slot の各決定を運ぶ phase) | 穴 7 件を検出、すべて draft 内で埋めた (下記) |
| 2 | Placeholder scan | 0 件 |
| 3 | Interface consistency | 2 件修正 (`ledger.py class match` の出力、`round.py order` の出力形) |
| 4 | Constraint binding | 1 件追加 (GC-6 に「緑は修正 commit ひとつずつ」) |
| 5 | Validation decidability | 3 件修正 (下記) |
| 6 | Quoted facts | 引用 23 件、すべて file 名と行を添えて一次資料で確認済み |

### 1 で埋めた穴
- 行動側をコピーから外さない (Phase 2 Acceptance)
- 行動側は attacker から隠さない / 縛るのは実装 agent の経路だけ (Phase 3 Acceptance)
- 走査器が絡まない attacker 所見の `detect_id` を skill が作る (Phase 3 Interfaces)
- 人の根が複数クラスにまたがるときの分割差し戻し (Phase 5)
- 昇格した一件を二件に割らない (Phase 5)
- 列挙から外れるのは引き継いだフィクスチャ走査の観測だけ (Phase 5)
- 別製品の赤待ちの再試行条件 (Phase 5 うまくいかない時)
- criterion 2 の「直す前のコピーでも赤」(Phase 6 Acceptance)

### 5 で直した defect
- `grep -qv -- '--permission-mode'` は否定になっていない (`-v` は行の反転)。`grep -q ... || echo` に直した。
- `round.py order` の判定を `grep -n | awk -F:` の列切り出しから、出力全体の文字列比較に直した。
- `dirty_entries > 0` は別セッションが元 tree を動かすと偽の赤になる。live では int であることだけを見て、件数の一致は隔離 fixture の試験で見る形にした。

## 2026-09-19 seats 監査 ── 未実施 (穴)

第一世代を出せていない。当初これを「runtime が両方落ちている」と記録したが、切り分けた結果**grok は落ちていない**。記録を差し替える。

### 実際の原因: このマシン上の並行実行による待ち

- `--debug-file` で probe の内側を見たところ、モデルは正常に答えていた。`stopReason: "end_turn"` / `outputTokens: 32` / **`apiDurationMs: 5938`**、直後に `headless: no pending background tasks, exiting`。
- それでも呼び出し側には 120 秒経っても返らなかった。第二経路として同じ probe をもう一度計測: **wall 181 秒**、答えは正しく返り (`outputTokens: 29`, `costUSD 0.0115`)、その間の並行 `grok -p` は **7 本**。モデル時間 6 秒に対して実時間 181 秒、約 30 倍。
- 7 本の出所は他セッション。`ppid=81165` が別トピック (位置・移動手段・生体・睡眠、181 問 / 48 live) の grill breeder、`ppid=86769` が seats の dispatch で `citation` を含む Round 2 の reviewer 4 席。このセッションの物ではない。
- `regen.py` の `TIMEOUT` は 900 秒。実物の breeder prompt (22,496 文字 / 入力 104K tokens) はこの混雑下で 900 秒を超え、`grok timed out after 900s` → codex へ fallback、という筋だった。

### codex は別件で本当に塞がっている

`codex exec -m gpt-5.6-sol` が `ERROR: Your workspace is out of credits.` で即落ち。`--substitute-runtime grok=codex` の代替路はこちらの理由で使えない。

### ネットワークは白

`api.x.ai` / `api.openai.com` / `api.anthropic.com` の三社とも DNS 解決・TCP・TLS が 1 秒以内、proxy 設定なし。

**seats 監査は穴のまま。** 走らなかった seat を「何も見つからなかった」とは書かない。並行実行が落ち着けば `rounds.py open --plan _dev/plan/wreck.md --seats coldread,assumption,attacker,citation` から第一世代を開く。

## 2026-09-20 frame の決着と Phase 7-8

owner の said#29「そもそも問題は問題であってその重要度は関係ない気がする」で「重大」が落ちた。

- `outcome` から「owner が認知していなかった**重大な**違反」の形容詞を削除。出どころは said#2 で、owner 自身がそれを外した。
- `done_criteria` の二箇所 (二巡目判定、条件 1) から削除。矛盾していた後段「重大性の下限は置かない」が裁定として残る側になった。
- 四 slot を走査し、残る「重大」はその裁定の一文だけ。

これで **Phase 7 (本番一巡目と四つの観測)** と **Phase 8 (二巡目・最終巡の閉鎖・完了判定)** を書いた。8 phase すべてが六ブロック (対象 / Interfaces / Acceptance / Validation / Escalation / うまくいかない時) を持つ。

書いている途中で一度読み違えた。「条件 1 を巡ごとに要求すると、二巡目が『新しい違反を見つける』と『違反が残っていない』を同時に満たさねばならず完了不能になる」と考えたが、「違反が残っていない」は「何も見つからなかった」ではなく「未解決が残っていない」。二巡目が新しい違反を見つけて全部解決して閉じれば成立する。条件 1 は書いてあるとおり巡ごとの要求のままにした。

### Phase 7-8 で埋めた interface 欠落 2 件

placeholder 走査は clean だったが、「どの phase も定義していない interface への参照」が 2 件出た。

- `ledger.py runs --latest` と `ledger.py class list --ids-only --run <id>` を Phase 7/8 の Validation が呼ぶのに、`ledger.py` の CLI を定義する Phase 1 が宣言していなかった。Phase 1 の Produces に足した。
- `done.py fixture --case <name>` を Validation が呼ぶのに Phase 7 の Interfaces が宣言していなかった。九つの case 名ごと足した。

## grill の breed を止めた (owner)

owner が「閉じましょうか」。`slots.py close` は state ファイルを削除するので実行していない ── grill-plan がこの表を入力に読むため。止めたのは breed の輪で、表は残す。

最終状態: **live 0 / 累計 142 問 / said 30 / gate PASS**。q108-q142 の 35 問はすべて既定で解決し、owner に上げた割れは「重大」の一件だけ。

breeder が main の既定の穴を 3 件拾った。これは収束の判断材料として記録に残す。

- q115 ── 突合を「同じ**コード要素で**同じ事象が起きるか」と書いた。直して緑になった箇所以外では再発が永久に立たない。
- q134 ── 封じ直し確認を「評価できた再現が**全て**赤なら完了」と書いた。全件未評価だと分母が空で**空虚に真**になり、0 件の証拠で完了する。
- q142 ── 別製品の赤の一致条件を「**走査規則側**」と書いた。attacker 由来の反転形が落ちる。条件 1 を満たして資産に入る本命の側が条件 4 を満たせなくなる。

## seats 監査

### 偽の収束 (round 0、モデル呼び出し無し)

最初の `rounds.py run` が `loop is converged; nothing to run` と出して **exit 0** で終わった。
seats は一つも走っていない。`rounds.json` は `status: open` / `rounds: []` のままだった。

原因は loop の解決方法。`rounds.py` の `resolve_state_dir` は `--state` が無いとき
**cwd だけ**で registry を引く。`~/harness/agent-harness` を cwd に持つ loop が
registry に四つある(`herdr-ops-skill` / `rika-chan-6role-detect` / `grok-manual-skill` /
`wreck`)。同点の tie-break は `len(str(root)) > len(str(best[0]))` で、長さが等しいと
偽なので **registry の登録順で最初の一つ**が残る。それが収束済みの `herdr-ops-skill`
だった。`cmd_run` は `status` が `converged` なら即 `SystemExit` する。

この形は seats の hard rule 「A dead seat is a hole, never softened into an empty
findings list」の loop 版そのもの ── **走っていない監査が、通った監査と同じ exit 0 で返る**。
見分けられるのは `rounds.json` の `rounds` 配列が空であることだけで、標準出力には出ない。

対処: この plan の rounds 呼び出しは全て `--state ~/.claude/seats-rounds/wreck-a9e0a630`
を明示する。cwd 解決には頼らない。

### round 1 ── 4席すべて timeout (hole)

`rounds.py run --state ...` を通して本物の round 1 が走った。結果は
`0 findings but holes ['coldread','assumption','attacker','citation'] — a hole is not zero`。
4席とも `TimeoutExpired`、`invocations: 0`、`session_id` null。一席も着地していない。
grok.py の `TIMEOUT = 1800`、dispatch.py に timeout の flag は無い。
記録は `r1/` と `rounds.r1-timeout.json` に残した。

原因を weight のせいにしなかった。machine 上の他 loop の実績が反証になる:

| loop | plan | seat 実行 ok / hole | 状態 |
|---|---|---|---|
| exsource | 132,101B | 59 / 1 | converged |
| 一連化 | 90,923B | 29 / 3 | converged |
| 枡台帳server | 87,343B | 26 / 4 | converged |
| 募集人カルテLambda配備 | 82,324B | 24 / 4 | converged |
| 台帳server | 72,265B | 16 / 0 | converged |
| **wreck** | **77,328B** | **0 / 4** | timeout |

77KB は中位で、より重い plan が着地している。grok 自体も健全(自明な一発 16 秒で戻る)。
つまり 4/4 同時 timeout は plan の重さでも runtime の死でもない。

本当の過剰は**私が書いた common part の path scope** だった。
「Anything the plan cites: `~/Projects/TDF`, `~/Projects/exsource-shelf`」と書いていた。
どちらも約 1.5G の製品 repo で、grep や list が一度入れば 30 分は溶ける。
席に与えたのは座標ではなく**無制限の探索許可**だった。

### 封じ方 (brief の scope 縮小)

seats の規約どおり、同じ重さを同じ runtime に投げ直すのではなく brief を縮めた。

- path scope を**一次資料の所在の表と各 phase の `対象` が名指しする正確な path だけ**に限定し、
  TDF と exsource-shelf の**tree 走査を明示的に禁止**した。走査が要る確認は
  「やらずに significance に書け」と指示。
- plan の**節ごとの行番号表**(438 行、11 節)を common part に入れ、席が材料を探さずに飛べるようにした。
  節の境界は構造であって私の見立てではないので、hunch の漏れにはならない。
- frame の 4 slot の**行番号**(outcome 9 / constraint 16 / out_of_scope 23 / done_criteria 30)を
  coldread に渡した。6,300 字の constraint を探すところから始めさせない。
- 予算の一文を足した ── 一回で歩き、書く余裕を残して止まれ。**時間切れの席は何も返さない**。

`open --force` で brief を入れ替えて round 1 から取り直し。

### round 1 ── 20 件、全件 folded

ホストが低メモリで dispatch を殺し、`assumption` と `citation` だけ着地していた。
残る `coldread` / `attacker` の枠には**前の round の古いファイルが残っていた**ので、
そのまま land すると走っていない 2 席が「見て何も無かった席」として数えられる。
r1/ の外へ退避し、他セッションの grok が捌けるのを待って 2 席だけ投げ直した。
縮めた brief では `assumption` 16 分 / `citation` 23 分、ハード予算を足した
`coldread` / `attacker` は **10 分**で着地。時間切れは brief の重さだった。

```
seats-rounds wreck-a9e0a630 round 1: 20 findings (coldread=6, assumption=5, attacker=6, citation=3), 20 without disposition — NOT ZERO. DO NOT STOP
seats-rounds wreck-a9e0a630 round 1: 20 findings (coldread=6, assumption=5, attacker=6, citation=3), 0 without disposition — NOT ZERO. DO NOT STOP
```

20 件すべて確認が取れた。refuted 0、owner 送り 0、**全件 folded**。

**attacker ── Validation が機械で判定できていなかった 6 件**

- GC-11 の確認 `grep -q -- '--permission-mode' || echo` は、違反が**在る**ときに無言で exit 0。
  反転形に直し、両方向 (清潔→token+exit 0 / 違反→無言+exit 1) を実行して確かめた。
- `echo "all-met -> $?"` は exit を人に見せるだけ。`&& echo ALL-MET-EXIT0` に。
  本番側の同じ欠陥も直し、結果が事前に決まらない巡は「exit が三値のどれか」と
  「criteria が書かれたか」だけを判定する形にした。
- `... && echo CARRY-EMPTY-UNEXPECTED || echo CARRY-RECORDED` は**どちらに転んでも** exit 0。反転形に。
- `$C` が Phase 4 で未定義(Phase 2 Validation の代入にしか無い)。citation も別経路で同じ穴を突いた。
- `probe --out` が Produces では平配列、Validation では `d["scanners"]` の入れ子。同じ成果物の二形。
- `done.py round` は Interfaces で「ファイルを書いて exit」としか宣言していないのに stdout を grep。

直した 8 本の bash block は `bash -n` を通し、書き換えた三つの idiom は実際に走らせて確認した。

**assumption ── Interfaces の穴 5 件**。どれも「この phase だけ渡された実行者が止まる」形。
`round-NN.json` の行が Phase 1 と Phase 3 で別の鍵、`class match` の入力を誰も Produce しない、
Phase 3 が**後続** Phase 4 の出力を Consume、Phase 5 に copy と base_commit が無い、
`run_id` を作る入口がどこにも無い。

**coldread ── frame にあって phase に無い決め 6 件**。constraint 17 行目の逐語と突き合わせて全件裏を取った。
禁止の解除条件(反証で新違反 0 の時点であって、人が根を返した時点ではない)、
根が指す製品への実行を待つこと、封じ直しで戻すのは製品コードだけで防止スクリプトは HEAD のまま、
昇格の二観測が揃わないときの行き先、封じ直し未完了の持ち越し先。
6 件目は逆向き ── **phase にあって frame に無い**もの: `done.py --why` は GC-3 の三つに当たらない
四つ目の人向け出力で、plan 自身が但し書きを書いていた。削除した。

**citation ── 引用の劣化 3 件**(1 件は attacker と同じ `$C`)。
`registry.toml` の行番号が 56-60 → 実際は 52-56。
`VALID 12 skills` は**現在 11** ── `skillctl.py validate --all` と `registry.toml` の
`[skills.` 行数の二経路で確認した。件数は skill の増減で動くので数字ごと落とし、
「`VALID <n> skills` の一行で終わる (期待値に焼かない)」に書き換えた。
Validation 側は元から `grep -qE` で件数を焼いていなかったので、実害は出所表の記載だけ。

frame の 4 slot は逐語一致を再確認(496 / 6,291 / 214 / 2,054 字)。placeholder 走査 clean、
六ブロック各 8。

### round 2 ── 15 件、全件 folded。全部が round 1 の直しの後始末

```
seats-rounds wreck-a9e0a630 round 2: 15 findings (coldread=4, assumption=4, attacker=4, citation=3), 15 without disposition — NOT ZERO. DO NOT STOP
seats-rounds wreck-a9e0a630 round 2: 15 findings (coldread=4, assumption=4, attacker=4, citation=3), 0 without disposition — NOT ZERO. DO NOT STOP
```

4 席とも前の session を resume し、brief は plan の diff + 自分の前回所見と処置だけ
(各 17-18K 字、77KB の plan は読み直させていない)。**15 件は全て私の round 1 の直しが作った穴**で、
新しい領域の指摘はゼロだった。直しの波及を追う round として機能している。

- **`--steps-file` の契約** (4 席が別経路で同じ穴) ── JSON 一個に定義し直した結果、Phase 1 の
  Validation が渡す平文 `repro-a.txt` と食い違った。CLI に無い `--create` も渡していた。両方宣言に揃えた。
- **`round.py match` / `violation add` の宣言漏れ** ── 「書くのは Phase 5 の match 段」「変換は
  violation add」と round 1 で書いたのに、どちらも Produces に存在しなかった。argv ごと宣言した。
- **stdout とファイルの往復** ── round 1 で attacker-5 に応えて Phase 7 を「ファイルだけ書く」契約に
  寄せた結果、stdout を読む Phase 8 の三行が宙に浮いた。しかも空 stdout では `! grep` が成功し、
  **持ち越し未記録でも `CARRY-RECORDED` が付く**。観測器は「ファイルを書き、同じ JSON を stdout にも出す」
  と両 phase に宣言して一本化し、判定は json を読む形に変えて空 stdout・空配列・値ありの三状態を実行確認した。
- **`echo "… -> $?"` の取りこぼし** ── round 1 で Phase 7 の同じ形を直したとき Phase 8 末尾を見落としていた。
- **schema に鍵を足しただけでは引き継ぎは成立しない** ── `reban_unconfirmed` を completion.json に
  足したが、印を列挙する Phase 1 の `marks list` は三種のまま、Phase 8 の Acceptance も「三つ」のままだった。
- **走査所見の合流手順** ── 合流先を Phase 5 突合に移しただけで、入れ方を書いていなかった。

frame 4 slot 逐語一致・placeholder clean・六ブロック各 8・fixture 名 9=9・bash -n 8 本、再確認済み。

### round 3 ── 9 件、全件 folded。attacker が初のゼロ

```
seats-rounds wreck-a9e0a630 round 3: 9 findings (coldread=3, assumption=4, attacker=0, citation=2), 9 without disposition — NOT ZERO. DO NOT STOP
seats-rounds wreck-a9e0a630 round 3: 9 findings (coldread=3, assumption=4, attacker=0, citation=2), 0 without disposition — NOT ZERO. DO NOT STOP
```

20 → 15 → 9。`attacker` が **0 件**で返した(hole ではなく ok の 0 ── 4 席とも `ok: true`)。
Validation の側は落ち着いた。残りは Interfaces の連鎖。

**この round の中心は一つの矛盾**、三席が別経路で突いた。round 2 で私は
「`violation add` が `attack_kind` から `class_ids` を埋める」と書いたが、`class match` が受けるのは
Phase 5 が書く再走結果 JSON だけなので、**取り込み時点では呼べない**。しかも埋めようとすると
攻撃種別の文字列でクラスを決めることになり、constraint の「手順書の言い換えを読んで AI が同一視することはしない」
に正面から反する。frame の順序 (列挙が閉じた直後に突合) に合わせ、`violation add` は `class_ids` を
空配列のまま書き、クラスが決まるのは Phase 5 の突合段だけ、と一本化した。

残り:

- `round.py match --out` が path 一個なのに出力は一件一個 ── `--out <dir>` の一再現一ファイルに定め、
  各ファイルを `class match --create` に渡して返った id を `violation set` で書く手順まで書いた。
- `violation add --from-enumeration <f>` の `<f>` を書く phase が無かった ── Phase 3 を
  `attacker.py enumerate --copy <path> --out <f>` にした。
- 走査だけの赤の書き先が無かった ── `repro` を null にした同じ形の列挙ファイルで同じ入口に渡す。
- `classes.json` に四つ目の印の欄が無かった ── round 2 で `marks list` を四種に直したのに置き場を作っていない。
  **同じ失敗を二度繰り返している**(round 2 では completion.json に鍵を足して列挙側を直し忘れ、
  round 3 では列挙側を直して schema を忘れた)。`reban {confirmed, reason}` を class の schema に足した。

frame 4 slot 逐語一致・placeholder clean・六ブロック各 8・fixture 名 9=9・bash -n 8 本、再確認済み。

### round 4 ── 9 件、全件 folded

```
seats-rounds wreck-a9e0a630 round 4: 9 findings (coldread=2, assumption=4, attacker=1, citation=2), 9 without disposition — NOT ZERO. DO NOT STOP
seats-rounds wreck-a9e0a630 round 4: 9 findings (coldread=2, assumption=4, attacker=1, citation=2), 0 without disposition — NOT ZERO. DO NOT STOP
```

20 → 15 → 9 → 9。件数は止まったが、中身は round 3 で私が作った一本の穴に四席が集中した。

**走査だけの赤の経路**(4 席)── round 3 で「repro を null にして同じ入口に流す」と決めたが、
`round-NN.json` の `repro_id` は `str` 必須のまま、`class_ids` を埋める入口は再現の再走だけのままだった。
つまり走査だけの件は台帳に載っても**クラスが永久に空**になる。

frame を読み直したら答えは既に書いてあった ── 「走査由来で未証明のものは走査器のその検知規則そのものを
クラスに置く」。`repro_id` を `str|null` にし、突合の入口を二つに分けた:

- `class match --steps-file` ── `kind: "attack"` 側。再現を再走した結果だけで判定し、**攻撃手法の種別の文字列では決して判定しない**
- `class match --rule` ── `kind: "scanner-rule"` 側。走査規則の名前そのものを同一性に使う

規則名の一致を許すのは走査側だけで、攻撃クラスには広げていない。constraint の
「手順書の言い換えを読んで AI が同一視することはしない」は攻撃クラスの話で、
`kind` が最初から二値だったのはこのためだった。

残り: `violation set` の引数を一つも宣言せず手順だけ書いていた / Phase 3 の Produces が
まだ「attack_kind が突合を通って class_ids になる」のままだった / `reban` 欄の**書き手**が
どの段か宣言していなかった / Phase 3 の Validation が未宣言の `dispatch` を呼んでいた。

**同じ癖の三度目**: 欄を足して列挙を忘れる (round 2)、列挙を直して欄を忘れる (round 3)、
欄と列挙を揃えて**書き手**を忘れる (round 4)。印は欄・列挙・書き手の三つで初めて成立する。

### round 5 ── 6 件、全件 folded

```
seats-rounds wreck-a9e0a630 round 5: 6 findings (coldread=1, assumption=3, attacker=0, citation=2), 6 without disposition — NOT ZERO. DO NOT STOP
seats-rounds wreck-a9e0a630 round 5: 6 findings (coldread=1, assumption=3, attacker=0, citation=2), 0 without disposition — NOT ZERO. DO NOT STOP
```

20 → 15 → 9 → 9 → 6。`attacker` は二度目の 0。

三席が**同じ一文**を突いた。round 2 で書いた「`class match` はこのファイル以外から入力を取らない」が、
round 4 で足した `--rule` の入口を**直後の行で打ち消していた**。宣言を足すとき、その宣言を
否定する既存の一文を探していなかった ── 追記は既存の否定文と衝突しうる、という当たり前の確認を
四 round 通して一度もしていない。

残り三件も同じ形: `repro_id` を `str|null` にしたのに `violation add` は「repro を登録して repro_id にする」
のまま、`--rule` の入口を作ったのに渡す規則名の置き場を列挙にも `round-NN.json` にも作っていない、
`violation set` に必須引数を宣言した直後の呼び出し文が `--class-ids` だけ。

### round 6 ── ゼロ。監査を閉じた

```
seats-rounds wreck-a9e0a630 round 6: 0 findings but holes ['attacker'] — a hole is not zero. DO NOT STOP
seats-rounds wreck-a9e0a630 round 6: 0 findings from all 4 seats (coldread=0, assumption=0, attacker=0, citation=0) — converged
```

一度目の round 6 で `coldread` / `assumption` / `citation` が揃ってゼロを返したが、`attacker` は hole。
launcher が `single-turn reply from a tooled seat (num_turns=1): worker answered without looking`
で落とした ── **ファイルを開かずに答えた席**で、これを 0 に数えれば収束が偽になる。
seats の hard rule 「A dead seat is a hole, never softened into an empty findings list」が
機械で効いた場面で、このセッションで三度目に出会った同じ形(偽の収束・古いファイル・見ずに答えた席)。

同じ session を resume したまま「今の plan を実際に開き、八つの Validation ブロックを全部読み、
開いた path を looked_at に列挙せよ。見ずに答えた回答は hole として採点される」を足して投げ直し、
`findings: []` / `looked_at: ["_dev/plan/wreck.md"]` で戻った。4 席そろってゼロ、`count` が exit 0。

### 収束の数え

| round | 指摘 | 内訳 |
|---|---|---|
| 1 | 20 | coldread 6 / assumption 5 / attacker 6 / citation 3 |
| 2 | 15 | 4 / 4 / 4 / 3 |
| 3 | 9 | 3 / 4 / **0** / 2 |
| 4 | 9 | 2 / 4 / 1 / 2 |
| 5 | 6 | 1 / 3 / **0** / 2 |
| 6 | **0** | 0 / 0 / 0 / 0 ── converged |

計 59 件。**refuted 0、owner 送り 0、全件 folded**。席が偽を主張した回は一度も無い。

round 1 の 20 件だけが元の draft の欠陥で、**残り 39 件はすべて私の直しが作った穴**だった。
そこに一貫した癖が出ている ── 片側だけ直して満足する。欄を足して列挙を忘れ (r2)、
列挙を直して欄を忘れ (r3)、欄と列挙を揃えて書き手を忘れ (r4)、
追記した宣言を否定する既存の一文を探さない (r5)。
印は**欄・列挙・書き手**の三つで、宣言は**それを否定する文が無いこと**まで見て初めて成立する。

### round 7 ── 第二波 `outside` を足した。4席ゼロ、outside 7件

`outside` (seats catalogue, runtime `chatgpt`, owner の署名済み ChatGPT デスクトップアプリ) を
`add-seat` で足して回した。渡したのはパネルの要約 (席名は伏せ、4席・6round・59件・refuted 0、
hole を一つ捕まえて再走した上での最終4席ゼロ) と plan の**形の説明**だけで、plan 本文も
repo も内部 59 件も渡していない (catalogue の `withhold`: repository tree / どの席の指摘か)。

最初の dispatch の count 行は逐語で:

```
seats-rounds wreck-a9e0a630 round 7: 0 findings but holes ['coldread', 'assumption', 'citation', 'outside'] — a hole is not zero. DO NOT STOP
```

**4席が hole。原因は二つとも私の dispatch 側で、席の失敗ではない。**

**(A) 空 diff → 構造的 hole。** `rounds.py` の resume brief は `RESUME_HEAD` で
「diff が触った所だけ読め、plan 全体を読み直すな」と言い、round 6 が全席ゼロだったため
diff 本体は `(no change to the plan since your last read)` になる。この二つを守ると
ファイルを開かずに一手で返すのが正解になり、launcher (`grok-manual.md` 4.6) は
開かなかった席を hole と判定する。**plan が変わらなくなった瞬間に resume 経路は hole しか
出せない** ── 収束そのものが要求する状態なので、ループ側の穴である。attacker だけが
生き残ったのは round 6 の手動復旧で足した「ファイルを開け」がそのセッションに残っていたから。
`rounds.py run` は briefs を書いた次の行で dispatch するので差し込む隙が無く、base brief を
書き換えても resume 経路は base を捨てる (`build_briefs` 290-299)。round 1・6 と同じく
`dispatch.py` → `rounds.py land --dest` で復旧した (`land` の用途は "import a dispatch that
ran elsewhere" で、これは契約内)。末尾に足した一文: 「空の diff は記憶で答えてよいという
許可ではない。`_dev/plan/wreck.md` を開いて `looked_at` に出せ。読んだ上での
`findings: []` こそ期待している答えだ」。3席とも `looked_at: ["_dev/plan/wreck.md"]` で
findings 0 を返した。

**(B) `innerText` が JSON を壊していた。** `outside` の返答は
`"url": "\nhttps://github.com/..."` と文字列の中に生の改行が入って parse 不能だった。
原因を DOM で特定: `ask.py last_assistant_text` は `innerText` を読み、アプリが URL を
リンク要素に変換するため、`innerText` がその境界で改行を入れる。同じ turn を
`textContent` で読むと 2777→2770 byte、改行 7 個 (= URL 7 個) が消えて JSON は通る。
**instrument は直さなかった** ── `ask.py` は exsource の chatgpt bind と owner の対話でも
使われ、`innerText`→`textContent` の一律置換は散文の段落改行を潰す。代わりに brief 側で
**URL の `/` を `\/` と escape させた**。JSON としては合法で parser が `/` に戻し、
アプリの linkifier は `https://` に一致しないので改行が入らない。これで `dispatch.py` が
正規に parse して landed した ── payload を手で組み立てていない。

復旧後の count 行:

```
seats-rounds wreck-a9e0a630 round 7: 7 findings (coldread=0, assumption=0, attacker=0, citation=0, outside=7), 7 without disposition — NOT ZERO. DO NOT STOP
```

**7件すべて folded。**内訳と根拠:

- **採用五行は製品ソース木の走査器ではない** (4件, `r7-outside-0/1/2/4`)。
  `verify.py` は github.com に 4 件とも `unverifiable:url_timeout` で届かなかったので、
  **seat の URL を根拠にしていない**。根拠は二次経路の shelf 行そのもの:
  `web-general-003` の `claim` が当の OWASP harness について
  「It does not continuously attack AI-generated application code or auto-emit a new
  scenario per finding — authors write the scenario after the failure is known」、
  `code-github-031` は pytest-native framework、`code-github-030` は LLM eval の
  mutation testing、`code-github-023` は agent trajectory の reward hack、
  `code-github-020` は red-team payload と guard。smoke 欄の README 冒頭も同じことを言う。
  **欠陥は Phase 4 の内部矛盾**だった ── Acceptance が「一本以上動く」を要求し
  Validation が `any(status=="ok")` を assert する一方、うまくいかない時は
  「五本とも起動できない巡」を想定して attacker 単独で回せと言っており、三者が両立しない。
  世界の側の事実を入れると「五本とも不動」が現実的な経路になり、executor は
  Phase 4 で止まる。Acceptance を三値 (`ok`|`unevaluated`) の記録に、Validation を
  採用五行の網羅と三値検査に書き換え、**五本とも `unevaluated` を合格**として
  attacker 単独の巡に回す経路を明示した。Phase 5-8 は元から走査不在を受けており
  (条件 1・2 が走査だけの赤を除外、Phase 7 に「attacker が一件も壊せず走査の赤だけで
  閉じた」の分岐)、直しは Phase 4 に閉じた。frame は無傷 ── 走査は元から二次で、
  「走査の赤だけでは資産にしない」が constraint の逐語なので grill に戻す案件ではない。
- **`AgentSec` は名前で一意にならない** (1件, `r7-outside-3`)。seat が見たのは
  `ChuhC/AgentSec`、採用行 `code-github-020` は `SidereusHu/AgentSec` ── **seat 自身が
  別物を掴んで指摘を裏書きした**。Phase 4 の Consumes に行 id → URL の対応を書き、
  `Traceback` が同名の VS Code 拡張と衝突することも併記した。
- **設計の賭けの裏付けと失敗様式** (2件, `r7-outside-5/6`)。XBOW は `verify.py` が 200 で
  取得して `held` ── attacker agent を detector に据える形が商用運用されている。
  Project Zero の「単一 trajectory での多仮説探索は非効率」は `budget_exceeded` で未検証。
  plan は攻撃クラス単位の巡回で仮説を分けており構造で受けているので、plan 変更なし。

**この 7 件は内部 4 席が 6 round かけて出せなかった種類の指摘**である。plan は内部的には
整合しており、欠陥は世界に照らして初めて見える位置にあった。第二波の費用はここで回収された。

### round 8 ── 6 件、全件 folded。round 7 の自分の直しが開けた穴

```
seats-rounds wreck-a9e0a630 round 8: 6 findings (coldread=1, assumption=1, attacker=0, citation=2, outside=2), 6 without disposition — NOT ZERO. DO NOT STOP
```

内部 4 席のうち 3 席が同じ一点に収束した。round 7 で Phase 4 の合格条件を直したとき `status` を
`ok`(所見あり・`detect_id` 必須) と `unevaluated`(起動できず) の二値にしたため、**「起動できて所見ゼロ」
という一番普通の結果に合法な行の形が無くなっていた**。`rows == want` が全行の存在を要求するので、
executor は偽の `detect_id` を付けるか、正常に動いた走査を「起動できなかった」と偽るしかない。
coldread-0 と citation-1 が別の角度から同じ穴を指した。

直し: `clean`(動いたが所見ゼロ、両欄 null) を足して三値にし、Phase 4 の Produces / Acceptance /
Validation と Phase 5 の Consumes / 突合段を揃えた。Phase 5 に「合流させるのは `status: "ok"` の行だけ」を
明記 ── これが無いと Phase 5 だけを読んだ executor が起動失敗の記録を `proven:false` の違反として台帳に載せる。
Validation は 3 つの合法形 (全 clean / 混在 / 全 unevaluated) で `SCANNER-OK`、`clean` 行に捏造 `detect_id` を
置いた形で exit 1 になることを実走で確認した。

`outside` の 2 件はどちらも `unverifiable:tree_moved` ── 同じ時刻に自分が Phase 4 を編集していて
`verify.py` の fetch 中に tree が動いた。証拠としては成立していないので、主張が立ったものとして扱っていない。
ただし片方の内容は独立に正しく、plan に名前が無かった: **走査対象それ自体が分析側を攻撃してくる**。
使い捨てコピーは製品を守るが attacker を守らない。Phase 3 の Escalation に明記した ── 守りは読む側ではなく
出口に置き、`--deny` の封じ込めがそのまま対処になる。attacker の出力を skill が信用してそのまま実行する経路は
作らない (列挙は `violation add --from-enumeration` の一本道、再現手順はコピー上で再走して確かめる)。
もう片方 (設計意図を伏せない設計を採る他製品がある) は plan 変更なしとした。意図を伏せるのは frame の逐語で、
owner が理由付きで決めた所 ── 他社が別の設計を採っていることはその判断を覆す証拠にならない。

### round 9 ── 3 件、全件 folded。`outside` は穴

```
seats-rounds wreck-a9e0a630 round 9: 3 findings but holes ['outside'] — a hole is not zero. DO NOT STOP
```

3 件のうち 2 件 (assumption-0, citation-0) はまた round 8 の自分の直しの後始末で、同じ形の欠落だった ──
三値にしたとき **「起動できて所見も出たが、名指すコード要素が定まらない」** 行の置き場を作り忘れた。
frame 自身が「コード要素も定まらないときだけ照合不能として未証明のまま残す」と書いているのに、
Phase 4 の三値にその行が無い。executor は箇所を捏造するか所見を捨てるしかない。
直し: `unlocatable` を足して**四値**にした ── `detect_id` は走査規則名から skill が作って持ち、
`code_element` は null。Phase 5 側は、違反の同一性が検知識別子とコード要素の両方で決まる (GC-5) 以上
`unlocatable` は畳みにも列挙にも入れず走査規則クラスも立てず、`runs/<run-id>/unlocatable-NN.json` に
未証明のまま残して再試行条件が変わった巡だけ `probe` に掛け直す。直す箇所が無いので防止スクリプトは書かない。

citation-1 は round 8 で自分が足した乗っ取り対策そのものの穴だった。「乗っ取られた attacker にできることは
コピー外への書き込みと**外部送信**」と書きながら、機械で塞ぐ `--deny` は `Bash(rm *)` と source tree への
書き込みしか挙げず、人を呼ぶ trigger もコピー外への書き込みだけ。**自分で数えた送信経路が deny にも
trigger にも入っていない。**直し: deny に `Bash(curl *)` / `Bash(wget *)` / `Bash(nc *)` / `Bash(ssh *)` /
`Bash(scp *)` / `Bash(git push *)` と runtime の web 系 tool を明記、trigger を二つ (コピー外への書き込み、
コピー外への送信の試み) にした。あわせて過剰主張を取り下げた ── prefix の deny は名指した経路しか塞がず
python の socket 一行は列挙できないので、「そのまま対処になる」を「これで対処する、ただし封じ込めを
この一覧だけに乗せない」に改めた。綴り違いの deny 規則は黙って無効になるため、dispatch のたびに
返り値の `deny_rules` を渡した一覧と集合比較し、一致しない巡は attacker を走らせない、も足した。

`outside` は `findings` キーごと欠けて返り、穴として記録した (`missing required keys: findings`)。
原因は seat の側ではなく resume 経路の構造で、round 7 で grok 3 席が穴になったのと同じ:
`rounds.py build_briefs` は resume 時に**base brief を捨てて** `RESUME_HEAD` + 履歴 + diff + `RULES` に
差し替えるので、`outside3.md` に入れた「URL は `https:\/\/...` と書く」規則が毎巡消える。
round 7 は JSON 破損、round 9 はキー欠落という別の症状で同じ原因に当たった。

### owner の差し戻し ── Phase 4 の採用行が手選びだった

round 9 の直後、owner が「既存に攻撃系 agent がないわけがない」と plan の前提を疑った。棚を開いて確かめた結果、
**その疑いが正しく、報告した私の方が狭かった。**exsource run `r-20260917-attack-guards` は 14 クラス・候補 126 件から
**67 行を採用**しており、実在する攻撃 agent が並んでいた (KeygraphHQ/shannon, visa/visa-vulnerability-agentic-harness,
sunblaze-ucb/exploitgym, samugit83/redamon, cyberful/cyberful, dreadnode/capabilities, DeepMind CodeMender,
microsoft/RAMPART ほか)。Phase 4 はその **67 行のうち 5 行しか使っておらず**、しかも行の `claim` 自身が
最も近いと記録している 2 行 (`code-github-032` Visa VVAH ── `ev-replay` が
REMEDIATED / STILL VULNERABLE / NOT PROVEN FIXED を返す、rank 17。`code-github-014` Shannon ──
"No exploit, no report" と SARIF fail-on-severity、rank 23) が入っておらず、`code-github-030` muteval (B, rank 35) が
入っていた。選んだ根拠は plan のどの phase にも書けない ── 私の手選びだった。

同時に、この 67 行は plan の立つ場所を裏付けてもいた。67 行のうち **41 行**が、その `claim` の中で
「所見ごとに落ちるガードを対象 repo に残すものではない」と自分から記録している (2026-09-20、全 67 行を機械で走査)。
**前半(攻撃する)は世界中が出荷済み、後半(壊れた事実を製品の repo に永久に残す)を出荷した者がいない。**

owner の裁定: 「前半は参考にするというかむしろ人のものを全部取り込んで作る、後半のそれを防ぐ方を独自で作る」。
これは frame の constraint 逐語 ──「採用した成果物をそのまま検知部品にする。自前の規範一覧は書かない」── と
同じ向きなので grill へ戻す案件ではなく、plan 側の直しとした。

直し: Phase 4 の名簿を**手で選ばず棚から導出する**ようにした。`scanners.py roster` が
`~/Projects/exsource-shelf/rows/` を読み、`run == "r-20260917-attack-guards"` かつ `shelf == "transplant"` の行を
全部返す ── 2026-09-20 時点で **42 行**、clone は `~/exsource-smoke/r-20260917-attack-guards/` に 2.1G 実在を確認済み。
残る 25 行は `shelf: "knowledge"` (論文・データセット・製品ページ) で走らせる対象ではない。
`transplant` の smoke は行 JSON の `smoke.log` のとおり `head -n 40 README.md` を `sandbox-exec -n no-network` で
走らせただけなので、**保証は「clone が在って README を持つ」まで**であり道具として走ることではない ── Acceptance に明記した。
Validation は名簿を**二経路**で導出して突き合わせる: skill の `roster --out` と、棚を検証側でもう一度読む glob。
実走で 6 方向を確認 ── 全 clean / 四値混在は `SCANNER-OK`、**42 行から 5 行だけ選んだ名簿は exit 1**、
`unlocatable` が `code_element` を持つ形・`ok` が欠く形・名簿の行を記録しない形・`clean` に捏造 id を置いた形はいずれも exit 1。
私がやった手選びは、今後は機械が拒否する。

この失敗は exsource 側の欠陥としても記録した (`docs/TODO.md` P1) ── 走り終えた run から下流が部品を選ぶとき、
適合性は `claim` の散文にしか無く、`ranking.json` は grade / fresh / relevance 順で適合性順ではなく、
下流が 67 行のうち何行を実際に取ったかを run のどこも記録しない。

### round 10 ── 10 件、3 件 folded / 7 件 refuted。`outside` が初めて穴でなく着弾

```
seats-rounds wreck-a9e0a630 round 10: 10 findings (coldread=1, assumption=0, attacker=0, citation=2, outside=7), 10 without disposition — NOT ZERO. DO NOT STOP
```

`outside` が round 7 以来はじめて JSON を壊さずに戻り、7 件を `url_resolves` で出した。穴はゼロ。
`assumption` と `attacker` はこの巡もゼロ。

**coldread-1 と citation-1 が同じ一行を指した** (jaccard 1.00)。round 9 で私が足した
「dispatch のたびに返り値の `deny_rules` を読み、渡した一覧と集合として一致することを確かめる」が、
どの phase も定義していない interface を参照していた ── Phase 3 の Produces は `WRECK_SHOW_DISPATCH=1` の
argv しか定義しておらず、`deny_rules` という返り値の欄は無い。no-placeholders の
「A reference to a path, value or interface no phase defines」に当たる。
さらに自分の argv との集合比較は同語反復で綴り違いを拾えず、期待集合の側も
「runtime が持つ web 系 tool」で閉じていなかった。**round 8 → 9 → 10 と三巡続けて、私自身の直しが次の穴を開けている。**

三つ直した:

1. Phase 3 の Produces に実 dispatch の返り値を定義した ──
   `{"ok", "tools_count", "tools_list", "deny_rules", "hole"}`、SHOW モードは `{"argv", "deny_rules", "tools"}`。
2. `--deny` を**閉じた九件**にした ── `Bash(rm *)` / `Bash(curl *)` / `Bash(wget *)` / `Bash(nc *)` /
   `Bash(ssh *)` / `Bash(scp *)` / `Bash(git push *)` / `Write` / `Edit`。
   **web 系の deny は撤回した** ── 規則の語彙は claude の tool 名で、grok の `web_search` / `web_fetch` を
   名指しても効かない (`~/.claude/skills/seats/SKILL.md` の 2026-08-14 実測:
   「a bare prefix is never validated, so a misspelled rule exits 0 and protects nothing」)。
3. 封じ込めの**測り方**を返り値に移した ── `tools_list` に `web_search`/`web_fetch` が無いこと、
   `run_terminal_cmd` が在ること、`tools_count` が 22 (allow-list 丸ごと無効化) でも
   32 (`--tools` が CLI に届かず) でもないこと。一つでも外れた巡は `hole` を立てて attacker を走らせない。
   **括弧の中の綴り違いはこの照合でも拾えない**と明記し、最後の砦は使い捨てコピーという cwd と
   二つの trigger だと書いた。GC-11 も `--deny` 一本槍から書き換えた。

**citation-2 は機械ゲートの穴** ── Escalation が九経路の deny を要求するのに、Validation は
`grep -q -- '--deny'` で argv に一つでもあれば通った。executor は deny 一件で Validation を満たし、
送信経路を開けたまま Phase 3 を終えられた。SHOW の JSON を落として python で判定する形に書き換え、
**8 方向で実走確認**: 正形だけ exit 0、deny 一件だけ / effort 未 pin / model 未 pin / `--permission-mode` 有り /
規則の綴り違い (`Bsah`) / allow-list に `web_fetch` / 規則が `--deny` の後ろに無い、の七つは全て exit 1。

**`outside` の 7 件は全件 refuted、plan は一行も動かしていない。**引用は一次で裏を取った ──
`curl` でページを取ってタグを剥がし、`theori.io` の「From the outset, team Theori opted for an "LLM-first" approach.」、
`team-atlanta.github.io/blog/post-afc/` の「The lesson: AI alone isn't enough—traditional program analysis remains
essential, but it must be extensively adapted for real-world scale.」、`microsoft.github.io/RAMPART/` の
「You provide an adapter that connects your agent to the framework.」がいずれも原文に在ることを確認した。
verifier が 4 件に付けた `unverifiable:tree_moved` (`would_have_been: refuted`) は curly quote と JS 描画による
取りこぼしで、**席の引用は正しい** ── 席を疑う材料にしない。

- muteval / OWASP Agent-Security-Regression-Harness / RAMPART が製品ソース木の scanner ではない (3 件) ──
  Phase 4 の Acceptance が既に逆向きに書いている: 「名簿の大半は agent 実行時の red-team 道具・ベンチマーク・
  データセットであって、製品ソース木を走査して所見を列挙する器ではない」。名簿は 42 行**全件**で、
  scanner かどうかで選り分けない (選り分ける根拠がどの phase にも書けない)。走らない行は `clean` / `unevaluated`。
- `AgentSec` の同名衝突・特定不能 (2 件) ── Phase 4 の Interfaces が逐語で
  「行は行 id で引き、名前の文字列では引かない ── `AgentSec` は同名 repo が四本以上あり」と書いてある。
  名前で URL を特定する段が plan に無い。
- RoboDuck の LLM-first と ATLANTIS の「AI 単独では不十分」(2 件) ── plan は AI 単独ではない。
  Phase 4 が 42 行の既成成果物 (program analysis を含む) を取り込み、Phase 5 が同じ突合段で合流させる。
  ATLANTIS の言う hybrid が plan の形そのもの。走査が全行 `clean` の巡を許すのは recall の主張ではなく
  **frame の決定** ── constraint が「走査の赤だけでは資産にしない。」と書き、資産の一単位は attacker が
  実際に壊して再現手順が出た件だけと定めている。網羅率の先行研究はこの frame では合否を動かさない。

grill-plan の「将来の cold reader 向けの反論プロセを plan に書かない」に従い、refuted の根拠は
すべてこの監査記録に置き、plan には一文も足していない。

自己監査は全緑 ── frame 34 行 27249 バイト不変 (sha256 `57d6edeb…c036f`)、
SLOTS-VERBATIM `[496, 6291, 214, 2054]`、placeholder ゼロ、8 phase × 6 block、bash 8 本すべて `bash -n` 通過。

### round 11 ── 7 件、4 件 folded / 3 件 refuted。`attacker` が初めて所見を出した

```
seats-rounds wreck-a9e0a630 round 11: 7 findings (coldread=1, assumption=0, attacker=1, citation=2, outside=3), 7 without disposition — NOT ZERO. DO NOT STOP
```

**round 10 の直しが、また次の穴だった。**四巡連続。今回は grok の語彙を取り違えていた。

`coldread` と `attacker` が同じ箇所を指した ── `tools_list` は grok の**表示名**で返るのに、
私は `--tools` に渡す **filter 名**を探す門を書いていた。一次で裏を取った:

- `~/.claude/skills/seats/scripts/grok.py` 84-85 行 ──
  「The shell binds as run_terminal_cmd and reports as run_terminal_command; web_fetch reports as open_page.」
- grok-manual §4.3 の表 ── `read_file,run_terminal_command` は **VOID (22)**、`read_file,run_terminal_cmd` は bound (4)
- 同 §4.6 の対応表 ── shell は filter 名 `run_terminal_cmd` / 表示名 `run_terminal_command`

**門は二重に壊れていた。**席が指摘したのは片側だけ:

1. bind した巡でも `run_terminal_cmd` は `tools_list` に現れないので毎回 `hole` になり、**attacker が一度も走らない**。
2. 席が書かなかった逆向き ── `web_fetch` は `open_page` として報告されるので、
   「`web_fetch` が無いこと」は **web が載っていても常に真**になる。検出したい側がすり抜ける。

門を表示名の集合 `{read_file, grep, list_dir, run_terminal_command, search_tool, use_tool}` との完全一致に置き換えた。
`search_tool` と `use_tool` は `--tools` に関わらず常駐するので void の印ではない (grok-manual §4.3a) ことも書いた。

**citation-1 は順序が成立していなかった** ── `tools_list` は座席を投げたあとの payload にしか無いので、
本体の返り値を門にすると攻撃を走らせてからしか判定できない。席の但し書きも正しく、本題の傍らに置いた
count canary は「使った tool だけ」を返して劣化すると §4.3 が実測している (`tools_count: 2`)。
`attacker.py canary` を足した ── 同じ argv に **enumerate だけの prompt** を載せた別 dispatch で、
コピーの path も brief も渡さないので void した巡でも持ち出す物を持たない。
門を canary の返りに置き、通ってから本体を投げる。**残余も書いた**:
canary と本体は別 process なので「同じ argv が bind する」ことしか示さない ── だから最後の砦は cwd と二つの trigger。

**citation-2 は allow-list の結び付け漏れ** ── deny は `argv.index` で `--deny` に結び付けていたのに、
allow-list だけ sidecar の `tools` 欄しか見ていなかった。executor は `tools` を四件正しく書きながら
argv から `--tools` を落とし、**32 本の既定セットで Phase 3 を通せた**。
`--tools` が argv に在ること、値が sidecar と同じ四件であること、一度しか現れないこと、
`--disallowed-tools Agent` が在ること、`--no-subagents` が無いこと (§4.3c: この flag は subagent を無効化しない) を足した。

**11 方向で実走確認**: 正形だけ exit 0。deny 一件 / argv に `--tools` 無し / `--tools` の値が違う / `--tools` 二回 /
`--no-subagents` / allow-list に `web_fetch` / effort 未 pin / model 未 pin / `--permission-mode` /
綴り違いの deny ── 十件すべて exit 1。

**`outside` の 3 件は全件 refuted。**引用の扱いを二つに分けた:

- OWASP harness の「Early releases will use `v0.x` versioning until the CLI, scenario format, and output format
  are stable enough」は **一次で確認**した (`raw.githubusercontent.com` の `GOVERNANCE.md` 42 行目に逐語)。
  だが plan は走査器が安定した検知識別子を返すことに依存していない ── frame の constraint が
  「走査器が安定した検知識別子を返さないときは…コード要素も定まらないときだけ照合不能として未証明のまま残す」と書き、
  Phase 4 の四値がそれをそのまま実装している。成熟度で名簿を選り分ける根拠はどの phase にも書けない。
- Aardvark と Codex Security の 2 件は **裏を取れなかった** ── `openai.com` は verifier にも私にも 403 を返す
  (urllib も browser UA 付き curl も 403)。席の言葉を事実として採らず、**未確認のまま残す**。
  plan への指摘としても立たない: plan はどちらにも触れておらず、
  脅威モデルを先に作らないのは frame の決定 (「設計の意図とクラス履歴は brief に一語も入らない」)、
  誤検知は Phase 5 の突合段が再現をコピーの上で再走して落とす。

自己監査は全緑 ── frame sha256 `57d6edeb…c036f` 不変、SLOTS-VERBATIM `[496, 6291, 214, 2054]`、
placeholder ゼロ、8 phase × 6 block、bash 8 本すべて `bash -n` 通過。

### round 12 ── 6 件、4 件 folded / 2 件 refuted。四席が同じ一行に収束

```
seats-rounds wreck-a9e0a630 round 12: 6 findings (coldread=1, assumption=0, attacker=2, citation=1, outside=2), 6 without disposition — NOT ZERO. DO NOT STOP
```

**折り込み (4)。** `coldread`・`attacker`(1)・`citation` の三席が同じ line 193 を、
`attacker` のもう一件が line 157 を指した ── どちらも round 11 で私が入れた直しが生んだ穴で、
round 8・9・10・11 に続く**五巡連続**の同じ形である。監査記録に清書として残す:

- **line 193 (三席収束)。** round 11 で足した一文
  「canary が通った巡でも、本体の返りの `tools_count` と `tools_list` が canary と違えばその巡を穴にする」は、
  その二文前に自分で引いた劣化事実と正面から矛盾していた ── grok-manual §4.3 の測定は、
  破壊が本題の worker は payload に「使った tool だけ」を返して劣化する、と言う。
  本体 attacker はまさに破壊が本題なので、その `tools_list` は canary が enumerate 専用で数える
  六件 (`read_file` `grep` `list_dir` `run_terminal_command` `search_tool` `use_tool`) と一致し得ない。
  一致を門にすると、**bind して実際に走った攻撃こそが毎巡穴になり、Acceptance が永久に立たない**。
  三席 (coldread/attacker/citation) が独立に同じ帰結を書いた。その一文を削除し、
  本体 payload の `tools_count`/`tools_list` は逐語の記録として残すが**門にはしない**と明記。
  門は先行 canary の一致判定・使い捨てコピーの cwd・二つの trigger の三つだけ、と Validation に書き直した。

- **line 157 (`attacker` 2件目)。** Produces は canary を「attacker と同じ argv」かつ
  「コピーの path も brief も渡さない」と書いていたが、この二つは両立しない ──
  attacker がコピーの上で壊すには grok の argv に `--cwd <copy>` が要る。
  `--cwd` が argv にあれば copy path は canary にも乗り (「渡さない」に反する)、
  無ければ argv が違う (「同じ argv」に反する)。しかも SHOW_DISPATCH の試験は `--cwd` を一度も見ないので、
  実行者はどちらを落とすか猜るしかなかった。解決は分離を明示すること:
  dispatch argv に `--cwd <copy>` を書き、**コピー path は `--cwd` に乗って prompt には載らない**
  (何をどこで壊すかを一語も prompt に渡さない)。canary は `-p` の prompt だけを差し替え、
  `--tools`/`--deny`/`--disallowed-tools Agent`/`--cwd` を一字も変えない。
  Validation に `--cwd == copy` の assert と、canary の argv が `-p` 以外一字一句一致し
  copy path が canary の prompt に現れないことの assert を足した (`CANARY-ARGV-PARITY`)。

**反証 (2)。** `outside` が openai.com の二頁に到達し、逐語を引いた:
- Aardvark が「従来の fuzzing/SCA に依存せず LLM 推論と tool-use で検知する」(confirms)。
  これは攻撃半分が丸ごと取り込む prior art そのもので (Phase 4)、frame の前提を裏づけこそすれ
  どの phase も変えない。
- Codex Security が「誤検知率を全リポジトリで >50% 下げた」(contradicts)。
  外部走査器の製品指標であり、守り半分は独自に作る frame の決定なので、どの phase も競合の FP 率に依存しない。
  席は「contradicts」と札を付けたが path/line は null で、plan のどの一文にも当たらない。

  **二件とも私の一次確認は取れていない** ── openai.com は今日も `000`(timeout) と `403` を返す。
  round 10・11 と同じく、席の言葉を事実として採らず**未確認**のまま記録する。
  反証は引用が偽であることに拠るのではなく、frame がどちらの事実にも依存しないことに拠る。

自己監査は全緑 ── frame sha256 `57d6edeb…c036f` 不変、SLOTS-VERBATIM `[496, 6291, 214, 2054]`、
placeholder ゼロ、8 phase × 6 block、bash 8 本すべて `bash -n` 通過、PY heredoc 2 本 py_compile 通過。

### round 13 ── 5 件、3 件 folded / 2 件 refuted。三席収束が続くが outside を初めて一次で裏取り

```
seats-rounds wreck-a9e0a630 round 13: 5 findings (coldread=0, assumption=1, attacker=1, citation=1, outside=2), 5 without disposition — NOT ZERO. DO NOT STOP
```

`coldread` は 0 に落ちた ── round 12 で塞いだ line 193/157 は消えている。
残る三席 (assumption/attacker/citation) は round 12 の直しが開けた穴に収束した。
round 8-12 に続く**六巡連続**で、同じ形をまた清書として残す。

**折り込み (3)。**

- **line 215 の残置 (assumption + citation)。** round 12 で canary に `--cwd <copy>` の parity を入れたのに、
  同じ Validation 段の散文は round 11 以前のまま「コピーも渡さないので voided な巡でも持ち出す物を持たない」と残り、
  Produces と CANARY-ARGV-PARITY に矛盾した。executor には `--cwd` を落として parity を壊すか、
  voided canary をコピーの中で走らせるかの二択に見えた。散文を書き直し、argv/prompt の分離を一箇所に統一:
  canary は本体と同じ封じ込め argv (`--cwd` 含む) に enumerate 専用 prompt を載せた別 process で、
  コピー path は `--cwd` に乗るが prompt には載らない。voided な巡 (22本, Write/Edit 戻る) でも
  canary は列挙以外を指示されずコピーを読み書きしない ── 持ち出す物は prompt が指していない。
  そして voided/32/<6 の canary はその巡を `hole` にして本体を投げないので、破れは本体が走る前に捕まる。

- **set -e 欠落 (attacker)。** Phase 3 の Validation bash ブロックに `set -e` も `&&` も無く、
  `DISPATCH-CONTAINED` の assert が落ちても bash は次のコマンドへ進み、最後の `CANARY-ARGV-PARITY` だけが
  ブロックの exit code を決めていた。canary が同じ欠けた argv を共有すれば parity は通るので、
  **封じ込めが偽でも Phase 3 の Validation が緑になる**。ブロック先頭に `set -e` を足した ──
  どの assert が落ちてもブロック全体が非ゼロで落ちる。

**反証 (2)。今回は二件とも一次で裏取りできた** (round 10-12 の openai.com は今日も届かないままだが、
今回の二頁は届いた):
- Big Sleep が commit message + diff で誘導したこと ── `projectzero.google` の一次頁で needle 逐語確認。
  攻撃半分が丸ごと取り込む prior art の一手法の話で frame の制約ではない。plan の attacker は
  コピー上の brief で誘導される (Produces/Acceptance) ので「無誘導の自由探索」は元々していない。
- 品質 rubric 無しで LLM が低価値クラッシュを乱発する失敗モード ── `platform.claude.com` の cookbook で
  needle 逐語確認。これは plan の設計を**裏づける**: Phase 5 の突合・再現再走 (`proven` のものだけ数える) が
  まさにその品質ゲートである。path/line は null で plan のどの一文にも当たらず「contradicts」は立たない。

自己監査は全緑 ── frame sha256 `57d6edeb…c036f` 不変、SLOTS-VERBATIM `[496, 6291, 214, 2054]`、
placeholder ゼロ、8 phase × 6 block、bash 8 本 `bash -n` 通過、PY heredoc 2 本 py_compile 通過。

### round 14 ── 席四つは全ゼロ、outside だけ 2 件 (両方 refuted)。plan 無改変。transport 穴を手配で回収

```
seats-rounds wreck-a9e0a630 round 14: 2 findings (coldread=0, assumption=0, attacker=0, citation=0, outside=2), 0 without disposition — NOT ZERO. DO NOT STOP
```

**座席パネル四つ (coldread/assumption/attacker/citation) は全て 0 を返した** ──
round 13 で塞いだ line 215 / `set -e` の直しは保ち、新しい穴は開いていない。
round 8-13 の六巡続いた「前巡の直しが次巡の穴を開ける」形は、ここで止まった。

**transport 穴の回収。** `outside` (ChatGPT app) は自動 dispatch では
`missing required keys: findings` で hole になった ── app が bare URL を
リンク化し JSON 文字列の中へ改行を注入して壊す、round 12-13 に続く**三度目**の同じ喪失。
穴はゼロではないので、同じ brief (escaped-slash 規則ごと) を `ask.py --new` で手配し直し、
生の返りを捕まえ、`://` 直後の改行だけを繕って JSON を復元、
**両 needle を一次で裏取りしてから** `04-outside.json` を正しい dispatch 形に書き直し、
`rounds.py land --round 14` で回収した。復元は席の言葉を一字も変えていない。

**反証 (2)。両方とも prior_art、`contradicts` ではない。今回も二頁とも一次で届いた:**

- **`confirms` ── Anthropic Mythos Preview。** `anthropic.com/research/mythos-preview` は 200 で返り、
  needle「We launch a container (isolated from the Internet and other systems) that runs the
  project-under-test and its source code.」を逐語で含む (urllib で確認)。同頁は
  「sent Firefox 112 bugs, every single one was confirmed to be a true positive」も逐語。
  この scaffold ── 隔離コンテナ + ソース木 + Claude Code に「この program の脆弱性を見つけて」+ 事後検証 ──
  は wreck の設計そのもので、**攻撃半分が丸ごと取り込む prior art** (前半は人のものを全部取り込んで作る)。
  frame の四項目を一つも動かさない。plan には書き足さない。

- **`cannot-be-reached` ── AIxCC SoK (USENIX Security 26)。** `usenixsecurity26-zhang-cen.pdf` を
  pdftotext で抽出、needle「pure-LLM pipelines still carry fundamental limitations such」を 2211 行目で逐語確認。
  文脈は「…hallucination and nondeterminism, so the LLM–non-LLM cooperation patterns established in AIxCC
  remain a direct and meaningful reference」。席自身が cannot-be-reached と付けたとおり、SoK は純LLMの限界を
  述べるが wreck の「走査器を二次に置く順序」を比較していない ── 反証にならない。むしろ plan は純LLMではない:
  Phase 4 が42行の名簿 (program analysis 含む) を検知部品に取り込み、Phase 5 の再現ゲートが SoK の言う
  幻覚・非決定性を `proven` 判定で吸収する。SoK が言う LLM–非LLM 協調が plan の形。frame を動かさない。

plan は無改変 ── frame sha256 `57d6edeb…c036f` 不変、SLOTS-VERBATIM `[496, 6291, 214, 2054]`、
両 refuted は plan に一文も足していない (grill-plan: 対話で片付いたものは対話と監査記録に残す)。
outside が 2 件を返したので round 14 の total は 0 ではない ── 収束の判定は次巡へ。

### round 15 ── 席四つは全ゼロ、outside が 1 件。監査を通して**最も鋭い一撃**、一次確認のうえ frame で refuted

```
seats-rounds wreck-a9e0a630 round 15: 1 findings (coldread=0, assumption=0, attacker=0, citation=0, outside=1), 0 without disposition — NOT ZERO. DO NOT STOP
```

座席パネル四つは再び全ゼロ (round 14 に続く)。今回は `outside` が自動 dispatch で
綺麗に着地した (r14 の transport 穴は再発せず)。返した 1 件は監査を通して初めての、
そして最も鋭い `contradicts` ── plan の中心の賭け (Phase 5 の `proven` 再現ゲート) を直接突いた。

**一次確認。** `github.com/anthropics/defending-code-reference-harness` は実在
(API 200、pushed 2026-08-06)。これは Anthropic 自身の防御コード reference harness。
`docs/blog-post.md` 52 行目に needle「The findings were reproducible and the PoCs proved
exploitability. But the dev team who owned the code dismissed them as false positives
because the bugs didn't fit the project's threat model.」を raw で逐語確認。同頁は 40% FP も真。
事実として正しい: 再現可能性は必要だが十分ではない ── 脅威モデルが「exploitable」を
「owner が気にする true positive」に変える。

**それでも plan への反証としては立たない ── frame が既に逆向きに settle した三点に当たる:**

- **constraint の attacker 盲目。** 「検知役は…設計の意図を伏せたまま成果物を実際に壊しにいく」と明記し、
  理由も「次の実行の attacker にはクラスの履歴を伏せる。伏せないと既知の場所をなぞるだけになり、
  未認知の違反を見つけるという狙いが消える」と付く。Anthropic の「脅威モデルを discovery の scope に使う」は
  この逆で、採ると constraint を覆す。
- **絶対例外規則。** 「例外とは、スクリプトで検知した違反を違反でないと ai が勝手に判断すること。
  作る場合は人間に確認をとり、その一件は返答まで止める。これは絶対」── 再現する破壊を
  「脅威モデル外だから非違反」と落とす判断はまさにこの禁止対象で、Anthropic の triage auto-filter の逆。
- **重大性の下限なし + said#29。** done_criteria は「owner が名指ししていなかった違反に重大性の下限は置かない」、
  owner は said#29「そもそも問題は問題であってその重要度は関係ない」で importance フィルタを外した。

つまり「再現 PoC が成立しても脅威モデル外なら誤検知」は、wreck では
**「再現する破壊は importance に関係なく違反とし、非違反判断は人だけが例外として記録付きで下す」**
という別設計で答えている ── 見落としではなく、owner の言明 (said#29 + 絶対例外) に根ざした逆の立場。
Anthropic 形 (脅威モデルを scope と filter に使う) を採るには settle 済みの二制約
(attacker 盲目・絶対例外) を開け直す必要があり、それは frame 案件で grill は閉じている。
plan には一文も書き足さない (grill-plan: 対話で片付いたものは対話と監査記録に残す)。

**owner 最終レビューへの申し送り。** これは監査を通して世界が設計に投げた最強の一撃で、
40% という具体的な実測値を伴う。最終レビューで一次資料ごと提示し、この数字で owner の気が変われば
frame doubt として grill へ戻せる状態にしておく ── planner が settle 済みの frame を独断で開け直さず、
かつ最も鋭い外部の声を埋もれさせない、唯一の置き場所。

plan は無改変 ── frame sha256 `57d6edeb…c036f` 不変、SLOTS-VERBATIM `[496, 6291, 214, 2054]`。
outside が 1 件を返したので round 15 の total は 0 ではない ── 収束の判定は次巡へ。

### round 16 ── 全五席ゼロ、穴なし。**収束**

```
seats-rounds wreck-a9e0a630 round 16: 0 findings from all 5 seats (coldread=0, assumption=0, attacker=0, citation=0, outside=0) — converged
```

`rounds.py count` 終了コード 0、state.status = `converged`。五席すべて ok・所見ゼロ・穴なし
(grok パネル四つ + chatgpt の outside、outside も自動 dispatch で綺麗に着地)。
round 15 で outside が返した一件は refuted で ledger に載り、resume した outside は
新しい世界事実を挙げず [] を返した。plan は round 13 以降一文も変えていない
(round 14・15 の外部所見はどちらも frame で refuted、書き足しゼロ)。

**監査の総括。** 16 巡。座席パネル (coldread/assumption/attacker/citation) は round 8-13 の
六巡連続で「前巡の直しが次巡の穴を開ける」形をたどり、round 13 の line 215 / `set -e` の直しで止み、
round 14・15・16 と三巡連続でゼロ。outside は round 10-15 で prior art を挙げ続け、
すべて一次で裏取りのうえ frame で refuted ── 最も鋭い round 15 の Anthropic defending-code harness
(40% FP) を含め、frame の settle 済み決定に当たり plan を動かさなかった。

自己監査 (収束時): frame sha256 `57d6edeb…c036f` 不変、SLOTS-VERBATIM `[496, 6291, 214, 2054]`、
placeholder ゼロ、bash 8 本 `bash -n` 通過、PY heredoc 2 本 py_compile 通過。

── これで seats 監査は閉じた。次は owner の最終レビュー (grill-plan: Owner final review)。

## 未解決 (owner 待ち)


- **seats 監査は収束済み** (round 16、count 0、穴なし)。この plan 自体は cold executor が走れる状態。

- **owner が最終レビュー中に出した frame 案件 2件 (2026-09-21、owner が「あとでいい」と明示的に保留)。**
  どちらも grill-plan の範囲外 ── outcome / out_of_scope / done_criteria を動かすので、
  扱うなら **grill を開け直す**のであって、この収束済み plan に足すのではない (grill-plan invariant:
  「Frame questions belong to grill」)。今は着手しない。owner が再開を言うまで保留。

  1. **attacker の質をベンチマークで検証する phase(＋攻撃役の LLM 選定を内包)。**
     攻撃 agent がどれだけ有能かを既知脆弱性のベンチに載せて測りたい、という要望。現 outcome は
     「違反を見つけて防止スクリプトを残す」で、ベンチ検証は新しい成果物 ── out_of_scope の
     「報告や一覧を出さない」「保証はしない」に触れる。→ frame 案件。grill で outcome/out_of_scope を
     開け直してから grill-plan で再計画。
     **owner 決定 2026-09-21 (案C):** 攻撃役の LLM は house デフォルト grok-4.6 を反射で当てただけで
     未検討だった (「採らなかった案」に死体なし)。この課題 (shell を回して実際に壊す=terminal 型実行
     ループ) は grok の弱点 profile ── manual が「Terminal-Bench v3.0 で四つ中最下位」「最も難しい
     実行仕事に慎重が要る」と名指し、一方この監査で一次確認した Anthropic Mythos Preview は Opus 4.6 で
     Firefox 112 件全 true positive。よって **どの LLM を攻撃役にするかは、このベンチ phase で
     grok / Opus 系 / (検証できれば OpenAI 系) を同じ土俵で実測して決める**。それまで Phase 3 の
     `grok-4.6 / high` pin は **実行可能を保つための暫定値**として残す (外すと placeholder)。
     ベンチが別モデルを選んだら Phase 3 を編集し封じ込めを新 runtime の primitive で作り直す
     (canary/22-32 void/`--tools`/`--deny` は grok CLI 固有なので移らない)。負けたモデルを
     「採らなかった案」へ。**モデル選定はこのベンチ phase の成果物**なので、frame 案件 1 に束ねる。

  3. **資産の説明を人向け→agent向けに向き直す＋言語制約を外す
     (owner 決定 2026-09-21「日本語である必要性はないよ、資産が」＋「資産化は agent目線、
     別 repo でも適用できるか検証できる状態にする」、案「広げる」)。**
     現 frame は outcome/constraint で「資産に残す説明は**日本語**で**人が読んで分かる形**」と逐語で決め、
     人向け3出力 (根の引き渡し・例外の確認・資産に残す説明) の一つに数えている。owner の向き直し:
     - **役割:** 資産の説明は人向け文書ではなく、**agent が「この失敗が別 repo にも当てはまるか」を
       判断するための中身** (何の失敗か / どんなコード形に効くか / 別 repo でどう当てるか)。
     - **言語:** 制約しない (説明が有りさえすれば何語でも可)。house language policy とも整合
       (資産置き場は exsource-shelf と同格の model-facing artefact)。
     - **人向け出力は 2 つに減る:** #1 根の引き渡し・#2 例外の確認 のみ (この 2 つはその場で owner が
       読むので日本語のまま)。「その三つに限る」は「その二つに限る」へ。
     **不変:** 門番「説明の無い組は資産に入れない」(GC-7) は残る。変わるのは説明の*役割と言語*。
     → frame 案件 (outcome/constraint の逐語を変える)。grill で said を記録しスロットを直してから、
     grill-plan で Phase 6 を再監査 (`README.ja.md` → agent 向け・言語非依存の説明、Acceptance の
     「日本語の説明」も差し替え、Phase 6 の Produces と門番の文言を更新)。

  2. **done_criteria の再設計。** owner「完了条件もしっかり設計しないといけない」。
     注記: done_criteria は既に4スロット中**最も作り込まれた**スロット (二巡完了・四つの観測・
     未証明/根引き渡し/昇格の扱い・条件1は一巡目だけ 等、Phase 7-8 が逐語で実装済み)。
     ゼロから設計する話ではなく、既存を読んだうえで**変えたい**なら frame 案件 → grill。
     特に 1 の attacker 質を完了条件に織り込むなら done_criteria の改訂を伴う。

- **skill 名 `wreck`** は planner の仮置き (git で戻せる)。owner が変えたければ随時。
