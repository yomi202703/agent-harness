# seats v2 設計 ── 検証可能な finding と測れるパネル

`skills/seats` の出力形式・検証器・台帳・実行基盤を作り替える。カタログ16エントリ
(`reference/seats.md`) は変更しない。skill を agent に置き換えるのでもない。

## 中央の主張

この文書が立つか倒れるかは、次の1文にかかる。

> seats v2 は「**席が決定可能な事実を主張して、それが偽だったか**」を、答え合わせの鍵なしに、
> LLM を通さずに測れるようにする。それが可能になるのは、finding の事実部分を検証器が判定できる
> 1つの命題に固定し、解釈をゲートの外へ出すからである。

**この主張が測らないもの**（語を狭める理由）: 席は自分の assertion を選ぶので、自分の分母も
選ぶ。些末な真を並べれば `refuted_rate` は 0 になる。したがって v2 は「捏造」一般を測らない。
測るのは上の1文が言う範囲だけであり、残りは §1.3 と §7-1 が引き受ける。

**反証条件を先に書く。** 全 run・全席で `refuted_rate` が恒常的に 0 なら、この指標は情報を
運んでおらず、assertion 言語・検証器・台帳はすべて純粋な間接費である。その場合 v2 は
`decidable_rate`（席が決定可能な主張をした割合）だけを残して撤退する。

反証条件を決定可能にするために: **判定は run 20 本または3ヶ月のいずれか早い方**を窓とし、
`refuted` の総数が窓全体で 0 の時にだけ成立する。`held + refuted = 0` の席（assertion を1つも
出さなかった席）は `refuted_rate` を `n/a` とし、この判定の分子にも分母にも数えない。**撤退の
コストは正直に書く**: `decidable_rate` を残すには assertion 言語と検証器が要る。撤退で消えるのは
判定5値のうち `refuted` に依存する層 ── co-failure、`refuted_rate`、1画面の refuted 節 ── で
あって、言語と検証器そのものではない。

初稿はこれに加えて「異種性はパネルの存在条件である」と書いていた。5席のパネルで棄却された
(§6)。

## 何がこれを要求したか

v1 の finding は `{claim, evidence, confidence, kind}` で、`evidence` は自由文字列である。
下流の何もこれを検査できない。ランキング手順は「evidence が空の finding を落とす」としか
言えず、**空でない出鱈目**を落とす手段がない。

そして v1 には測定が1つも無い。16席・6群という分割が価値を生んでいるかを問う手段が、
skill 自身の中に存在しない。

この2つは同じ穴である。finding が機械的に判定できないなら、席の質も機械的に測れない。

## 0. 現状（正確な形）

`dispatch.py` が N 個の一発ワーカーを同じ material に対して起動する。各ワーカーは1つの
scope と1つの `withhold`（意図的に見せない名指しの物）を持つ。ワーカー同士は互いを見ず、
メッセージを交換せず、ちょうど1回走る。**dispatcher（人間のセッション）**が全結果を読み、
ランキングと統合を行う。

**語の区別**（この文書を通して）: **dispatcher** は人間のセッションであり、席を選び brief を
書きランキングする。**dispatch プロセス**は `dispatch.py` であり、起動・待機・ファイル永続化・
（v2 では）検証器の実行を行う。ランキングは dispatcher のもので、`dispatch.py` は一切行わない。

カタログは16エントリ。**`permission: read` が15、`permission: write` が1（`implement`）。**
caps はカタログの分割ではなく **run 単位の予算**であり、`MAX_INSPECT = 12` /
`MAX_WRITE = 3`（`scripts/plan.py:26-27`）。15 の read エントリから1 run で最大12、write
エントリは1つで bake-off として最大3複製できる、という意味である。

depth 0 は機械的に強制されている ── どの席の tool allow-list も subagent 原語に写らない。
死んだ席は hole として記録し、再試行しない。`findings: []` は妥当で完全な答えである。

## 1. assertion と significance の分離

### 1.1 何が壊れていたか

v1（および v2 初稿）は次の構造を持つ。

```
claim:    "depth 0 は強制されていない"              ← 文A（解釈）
evidence: file_line(grok.py, 88, "spawn_subagent")  ← 文B（事実）
```

文Bが真であることと、文Bが文Aを支持することは別の命題であり、**後者は機械的に決定できない**。
ゲートは前者しか見ないのに、昇格するのは文Aである。結果として (a) 無関係だが真な引用が偽の
結論を昇格させ、(b) 5型に収まらない健全な finding が抑圧される。

### 1.2 解法

**文Bだけにする。** finding の事実部分＝検証対象とし、解釈をゲートの外に置く。

```jsonc
{
  "assertion":    <Assertion> | null,   // 木についての決定可能な命題。findingの事実部分そのもの
  "significance": "<散文>",              // なぜ効くか。検証されない。常に表示する
  "confidence":   1..5,
  "kind":         "<slug>"
}
```

`claim` / `evidence` は消える。支持関係を問う場所が無くなるので、含意の判定は不要になる。

**finding ひとつに assertion はちょうど1個、または `null`。** 複数を許すと、反証された
assertion を成立した assertion の陰に隠せてしまい、kill 規則が成り立たない。2つ主張したい
席は finding を2つ出す。

**この設計は論文に支持されていない。** 収集した7本のいずれもこの問題を扱っていない。
paper-backed なのは「非LLM層は意味的判断ではなく構造的判断だけを担う」という
`minority-sentinel` の形（フリップするか否かの二値を振る舞い特徴から決める）だけであり、
`refuted` 判定はその形に収まっている。

### 1.3 残余

「真だが些末な assertion ＋ 過大な significance」は消えていない。**可視化されただけ**である。
検証済みの些事に巨大な解釈がぶら下がった形は目で見分けられる、というのが前提であり、
これは §7 の未決事項として残す。

## 2. assertion 言語・検証器・予算

### 2.1 共通規則

`path` / `scope` は**検証 root** からの相対 POSIX パス。`..` を含まない。root 外に解決したら
`unverifiable:out_of_scope`。

**検証 root は席ごとに決まる**: inspection 席は run root、writing 席はその席の worktree
（§2.4）。「run root」と書いた箇所はすべてこの意味である。

### 2.2 5型

| 型 | フィールド | `held` の条件 |
|---|---|---|
| `text_at` | `path`, `line`（int または `[a,b]` 包含）, `text` | その行（範囲）に `text` が部分一致。両端の行末空白を除去、先頭インデントは保持。ファイル無し／行範囲外 → `refuted`。`text` の非空白文字が8未満 → `malformed:text_too_short` |
| `symbol_present` | `scope`, `symbol`（≥3字）, `match`: `"word"`(既定)\|`"literal"` | 下記の固定 rg 起動が exit 0 |
| `symbol_absent` | 同上 | 同 rg が exit 1。exit ≥2 → `unverifiable:search_error` |
| `count_relation` | `scope`, `pattern`, `match`, `relation`, `value`, `unit` | `relation` ∈ `== != < <= > >=` のみ。`unit` ∈ `matches` \| `matching_lines`(既定) \| `matching_files` |
| `command_result` | `argv`（配列）, `expect: {exit?, stream?, contains?}` | §2.3 |

```jsonc
{"type":"count_relation","scope":"reference/seats.md","pattern":"group: independence",
 "match":"literal","relation":"==","value":1,"unit":"matching_lines"}
{"type":"text_at","path":"scripts/plan.py","line":26,"text":"MAX_INSPECT = 12"}
```

（両方ともこの木で実測して `held`。）

**`symbol` の定義**: パーサを持たない。**「テキスト中の全単語一致するリテラル出現」**が定義で
あり、コメント内・文字列内も数える。これは制限として明記する。除外したい席は `scope` を絞るか
`assertion: null` を選ぶ。

**正規表現は受け付けない。** 席が書いた regex は無制限な実行面であり、過剰マッチの温床である。

**rg の起動は完全に固定する。** 素の `rg` は既定で `.gitignore` を尊重し hidden を飛ばし、
`RIPGREP_CONFIG_PATH` で外から挙動が変わる。**それを許すと、同じ assertion・同じ rev が機械に
よって `held` と `refuted` に割れる。** よって検証器は次の形でしか rg を呼ばない:

```
rg --no-config --no-require-git --no-ignore --hidden --text --encoding=none \
   --glob '!.git/' --fixed-strings --vimgrep --null [--word-regexp] \
   -- <PATTERN> <SCOPE>
```

起動列は `unit` によらず一つで、3つの数はすべて `--vimgrep` の出力から導出する。rg は
マッチ1件につき1レコードを出し、`--null` はその `path` を NUL バイトで終端する。よって
1レコードは `path` `\0` `line:col:text` であり、NUL で1回、続く `:` で高々2回分割すれば
`path` / `line` / `col` / `text` が一意に定まる。`matches` はレコード数、`matching_lines` は
相異なる `path:line` の数、`matching_files` は相異なる `path` の数である。
`symbol_present` / `symbol_absent` は exit code だけを見るので同じ起動列で足りる。

レコードの区切りは LF だけである。`str.splitlines()` は U+0085・U+2028・U+2029・`\v`・
`\f`・`\x1c`-`\x1e` でも切るが rg は切らないので、検証器は stdout を `\n` でのみ分割する。
NUL を含まない断片はレコードではなく、読み飛ばす。`\r` はマッチしたテキストの一部として
そのまま残す ── 証拠を黙って書き換えないため。

rg の stdout / stderr は bytes で受け取り、検証器が UTF-8・`errors="replace"` で自分で
デコードする（d-ah-20260810-006）。`subprocess` の text モードは universal newlines を掛けて
裸の `\r` を `\n` に書き換えるので、上の分割規則より手前でレコードを割ってしまう。同じく
strict デコードは `--text` で読んだ不正バイトで例外を上げ、`verify_one` を貫通する。
`bytes.decode` はどちらもしない。`command_result`（§2.3）も同じ契約で、CRLF の正規化だけは
捕捉の副作用ではなく明示の `.replace("\r\n", "\n")` で行う ── 裸の `\r` は `contains` が
照合する本文に残る。

`--encoding=none` は rg 自身の BOM 判定を止める（d-ah-20260810-007）。既定の
`--encoding=auto` は先頭の UTF-8 / UTF-16 BOM を嗅いでファイルを解釈し直すので、生バイトとして
`NEEDLE` を含む `b"\xff\xfeNEEDLE\n"` に対して真の `symbol_present` が refuted に落ちる ──
`--text` を入れた理由そのものが無効化される。既知の限界がひとつ残る: `match: "word"` は
`--word-regexp` を付けるため、needle が不正な UTF-8 バイトに直接接している場合は語境界が
成立せず一致しない。区切りが1つでもあれば一致する。

env は `command_result` と同じ最小固定（§2.3）を検証器プロセス全体に掛ける ── rg 系にも
掛かる。この起動列は仕様の一部であり、変更は仕様の変更である。

（`--no-config` は `RIPGREP_CONFIG_PATH` を無効化する。`--binary=false` は rg が受け付けない
── ripgrep 15.2.0 で実測。）

当初この節は `--no-binary` と `unit` ごとの `<COUNT_FLAG>`（`--count-matches` /
`--count` / `--files-with-matches`）を固定していた。2つの理由で改めた
（d-ah-20260810-004）。第一に、数だけを出す起動列では下の `path:line` 要求を満たせない。
両方を1回の rg で満たせる出力形式は `--vimgrep` である。第二に `--no-binary` の下では、
同じ木の同じ binary ファイルが、scope をファイル名で綴れば検索され、親ディレクトリで綴れば
traversal で飛ばされる。真の `symbol_present` が綴りだけで `refuted` になる ── この製品が
持つ唯一の kill が、席の落ち度でない事実に落ちる。`--text` は両方の綴りを一致させ、binary の
内容についての主張に正しく答える。

`--null` と LF のみの分割はその後に加えた（d-ah-20260810-005）。`--vimgrep` の
`path:line:col:text` はどちらの境界も一意でなく、両方とも実際に踏まれた。フィールド区切りの
`:` はパスにも許され、マッチしたテキストにも普通に現れる ── `NEEDLE see a.py:1:1:x` の1行だけで
`matching_files` が真値1に対して2になり、真の `count_relation` が refuted に落ちた。
レコード区切りのほうは `--text` が到達可能にした: binary を読むようになった結果、
`str.splitlines()` が rg の切らない位置で切り、存在しないパスを持つ hit が1件生まれた。
どちらも数を水増しする向き、すなわち唯一の kill を誤射する向きに壊れる。

判定は `match_count` と最大3件の `path:line` を必ず verdict に残す（`held` でも `refuted` でも）。
`path` は検証根からの相対に直す。根の下に解決できないパスは verdict に載せず、そのレコードごと
落とす ── 判定が実行者のディレクトリ構成を運ばないため。

### 2.3 `command_result` の実行文脈

- **`argv` は配列。シェルを通さない。** パイプ・リダイレクト・glob・`&&` は存在しない
- **allow-list は dispatcher が run 単位で持ち、席は触れない。** 既定は
  **`rg git ls cat` のみ**。`git` は読み取り専用サブコマンドのみ
  (`status log show diff rev-parse ls-files "worktree list"`)。外れたら
  `malformed:command_not_allowed`
- **汎用インタプリタは既定 allow-list に入れない。** `python3` / `node` はシェルを通さなくても
  木を書ける（`open(p,"w")` にシェルは要らない）ので、これらを既定に入れたまま §2.4 の
  「木を変更しない」を主張することはできない。要る run では dispatcher が明示的に足し、その
  run の台帳は `verifier_tree_guarantee: allowlist_only` と記録する ── 保証は allow-list の
  中身と同じ強さしかない、という事実をそのまま出す
- **cwd = その席の検証 root 固定**（§2.1）。席から設定不可
- **env は最小固定**: `PATH HOME LANG=C NO_COLOR=1` のみ。継承しない ── 再現性のためと、
  資格情報を子プロセスに渡さないため
- **timeout 30 秒**、超過は `SIGKILL` → `unverifiable:command_timeout`
- **network 拒否。** サンドボックスが拒否を保証できない run では `command_result` を丸ごと
  無効化し、全件 `unverifiable:no_sandbox`。**無サンドボックスで黙って実行しない**
- **`execute` / `repro` 以外の席が出したら `malformed:command_not_permitted_for_seat`**
- `contains` は ANSI 除去・改行正規化後のリテラル部分一致。`exit` は整数。指定した条件が
  すべて成り立てば `held`

### 2.4 検証器の契約

- **(assertion, 検証 root, allow-list) → verdict の純関数。LLM を一切通さない**
- 全席が着地した**後**に dispatch プロセスで、assertion ごとに1回だけ走る
- **木を変更しない。** 実行経路は `command_result` のみで、上記に閉じている。**この保証は
  既定 allow-list（`rg git ls cat`）に対してのみ成立する。** 汎用インタプリタを足した run では
  保証が落ちることを台帳に記録する（§2.3）
- 判定時の rev を記録し、判定を再現可能にする。この rev は `git rev-parse HEAD` そのものでは
  なく `git_rev` の指紋で、dirty なら `dirty:<HEAD>:<hash>` の形を取る（下の tree_moved の項
  がこの形に依存する）
- **木が動いたら `refuted` を出さない。** 検証器は席が着地した後に走るので、その間にファイルが
  改名されたり行がずれたりすると、`text_at` の「ファイル無し／行範囲外 → `refuted`」が席の
  落ち度でない事実に唯一の kill を与える。§2.5 が分けようとしている当のものが、この経路で
  混ざる。よって dispatch 時の rev も記録し、**dispatch 時と判定時の rev が異なる run では、
  `refuted` になるはずだった判定を `unverifiable:tree_moved` に落とす**（`held` はそのまま）。
  片側に倒す ── kill を取りこぼす方が、無実の席を殺すより安い。

  この rev は `git_rev` の指紋であり、dirty なら `dirty:<HEAD>:<hash>` の形で内容まで含む。
  よって「異なる」だけで、dirty な木の**変化**は捕まる。当初この節は「異なる、**または
  どちらかが dirty**」と書いていたが、それだと開発中の木 ── ふつう dirty である ── では
  `refuted` が到達不能になり、この製品が持つ唯一の kill が実質消える。実測: 最初から dirty な
  run root で、dispatch と判定の間に何も動かさなければ `refuted`、`a.txt` を書き換えると
  `unverifiable:tree_moved`。dirty であること自体は席の落ち度と無関係で、罰する理由がない
  （d-ah-20260810-003）
- **検証の root を finding ごとに記録する。** writing 席は自分の worktree で働き
  (`plan.py` は writing 席ごとに別 worktree を要求し、`dispatch.py` がその `cwd` を渡す)、
  その席の assertion はその worktree に対して判定しなければならない。verdict は `root` を
  持ち、bake-off の3複製は3つの別 root に対して判定される。**「run root」単一という書き方は
  writing 席では偽である。**

```jsonc
{"verdict":"held","root":"/Users/…/agent-harness","checked_at_rev":"a1b2c3d",
 "detail":{"match_count":1,"hits":["reference/seats.md:43"]},"ms":14}
```

### 2.5 判定は5値

| 判定 | 意味 | 帰責 |
|---|---|---|
| `held` | 事実は真 | ── |
| `refuted` | 席が決定可能な事実を主張し、偽だった | **席。唯一の kill** |
| `interpretive` | 席が `assertion: null` を宣言 | ──（隔離セクション） |
| `unverifiable:<理由>` | 主張されたが検証器・環境が決定できず | 検証器／環境（隔離） |
| `malformed:<理由>` | assertion が規約違反 | **席**（台帳に計上。kill はしない） |

`malformed` を `unverifiable` から分けるのが要点である。席の落ち度と環境の落ち度を同じ袋に
入れると、席の品質指標が環境ノイズで薄まる。

v2 初稿は `unverifiable` を**型**に混ぜていた。あれは判定であって型ではない（範疇の誤り）。

### 2.6 予算

| 対象 | 値 |
|---|---|
| assertion 1件（read/search 系） | 5 秒 |
| assertion 1件（`command_result`） | 30 秒 |
| 席あたり検証器 wall clock | 120 秒 |
| run あたり検証器 wall clock | 600 秒 |
| run あたり `command_result` 件数 | 30 |
| 単一ファイルサイズ | 8 MiB 超は `unverifiable:file_too_large` |
| `scope` 配下ファイル数 | 20,000 超は `unverifiable:scope_too_large` |

予算切れは残りの assertion に findings 順（決定的）で `unverifiable:budget_exceeded` を付け、
台帳に「何件を検証せず落としたか」を出す。**黙って pass しない。**

**findings の件数は絞らない。** 25件見つけた席を20件に切るのは検証器の都合を発見側に
押し付ける行為であり、予算は検証器の仕事量にだけ掛ける。

### 2.7 launcher の strict schema

| キー | 規則 |
|---|---|
| `significance` | 非空文字列・必須 |
| `kind` | 非空文字列・必須 |
| `confidence` | **1〜5の整数**（v1 は「整数」のみ。締める） |
| `assertion` | **単一の平坦オブジェクト**、または `null`。**キーは必須・値は nullable** |

`assertion` を「必須だが null 可」にするのが要点である ── **省略を許さない＝席は毎回どちらか
決めなければならない。** schema 違反は v1 どおり**その席を hole にする**。
`{"findings": []}` は引き続き完全な答え。

**ワイヤ上の assertion は 5 型の union にしない。** `codex.py` の `strict_schema` は
`properties` と `items` しか歩かず（`scripts/codex.py`、`harden()`）、`oneOf` / `anyOf` を
歩かない。さらに codex の strict form は宣言済みプロパティ**全部**を `required` にすることを
要求する。したがって異種 union ＋ nullable は現行 launcher を通らず、§6 のパイロットで5席中2席
が codex だったことを踏まえると、これは実装を止める。

代わりに: **`type` だけが必須で、他の全フィールドは nullable な1つのオブジェクト**を送る。

```jsonc
{"type":"text_at","path":"scripts/plan.py","line":26,"text":"MAX_INSPECT = 12",
 "scope":null,"symbol":null,"match":null,"pattern":null,"relation":null,
 "value":null,"unit":null,"argv":null,"expect":null}
```

**型ごとの必須フィールドはワイヤではなく検証器が検査する。** `text_at` なのに `path` が null
なら `malformed:missing_field_for_type`。これは格下げではなく §2.5 の方針そのもので、
**型の取り違えは席を hole にせず台帳の1行にする** ── 24件正しい席が1件の書き損じで全部消える
のは、帰責の粒度として誤りである。§2.2 の5型は言語の定義として残り、ワイヤの形だけが平坦になる。

**v1 との互換は無い。** 1つの run に v1 と v2 を混ぜない。

## 3. 測定と台帳

### 3.1 モード選択規則

タスクの性質では決めない。機械的に決める。

> **答え合わせの鍵が dispatch 前に存在すれば verifiable mode。無ければ judgment mode。**

`dispatch.py --answer-key <path>` の有無で決まる。鍵は「パネルが見つけるべき事実」を
**assertion 言語そのもの**で書いたファイルで、**dispatch 時にハッシュを台帳に刻む** ──
結果を見た後で鍵を書き換えられない。

鍵が現実に手に入る場面は2つ、どちらも安い: **欠陥を種として注入した木のコピー**、
**すでに直った過去のバグ**（修正前の木にパネルを当て、鍵は実際の修正）。それ以外は
judgment mode。

### 3.2 subject キー

以下すべての基礎。

| assertion 型 | subject |
|---|---|
| `text_at` | `path` |
| `symbol_present` / `symbol_absent` / `count_relation` | `scope` + `symbol`\|`pattern` |
| `command_result` | `argv[0:2]` |
| `null` | subject を持たない |

**粒度は型で変わる。これは指標の性質であって、隠さない。** `text_at` の subject は `path` だけ
なので、大きい1ファイルを別々の理由で読んだ2席は必ず subject を共有する。逆に
`symbol_present` は `scope` + `symbol` なので、ほとんど同じ席どうしでもまず共有しない。つまり
`unique_subject_rate` は被覆だけでなく**型の選び方**でも動く。よって台帳は
`unique_subject_rate` を**全体と型別の両方**で出し、席の型分布（`text_at` 何件 / `symbol_*`
何件 …）を同じ行に並べる。型に偏った席は行を見れば分かる。1つの数字だけを見て「価値がある／
ない」と読むな、というのが規則である。

### 3.3 軸1 ── 独立性・多様性

- 席ペアごとの **subject 集合の Jaccard**。高い＝同じ所を見た
- runtime family 構成

**正直な限界**: これは「どこを見たか」の一致であって「何を結論したか」の一致ではない。
台帳にそう書く。

### 3.4 軸2 ── パネルの精度（verifiable mode のみ）

**照合関係を先に定義する。** これが無いと recall も precision も計算できない ── 構造の完全一致、
subject 一致、意味的等価はそれぞれ別の数を出す。v2 は次を採る:

> **鍵の項目 K がパネルに carry されたとは、いずれかの席が「K と同じ subject を持ち、かつ
> `held` と判定された assertion」を出したことをいう。**

- 一致は **subject 一致のみ**。`text` や `value` の文字列一致は要求しない ── 同じ行を別の語で
  引いた2席を別物と数えると recall が語の綴りを測ることになる
- `refuted` / `malformed` / `unverifiable` は carry しない（**主張したこと**では足りない）
- `assertion: null` は subject を持たないので carry に寄与しない
- **recall** = carry された鍵項目 / 鍵項目総数
- **precision** = `held` かつ subject が鍵に載っている assertion / `held` assertion 総数。
  分母から `interpretive` と `unverifiable` を除く（席の落ち度でないものを precision に混ぜない）
- **粗い測り方であることを台帳に書く。** subject 一致は「同じ所を見た」であって「同じことを
  言った」ではない（§3.3 と同じ限界）。鍵を書く側は subject が衝突しないように書く責任を負う

判定は **Wilson score 区間 + CI 重なり**。z 検定でない理由は、パネルの n が数十で `p=0` /
`p=1` の退化が常態だから ── Wilson はそこで区間が潰れない。重なったら `pending`＝**優位は
示せていない**（保守側が正直な既定）。

**judgment mode では報告しない。拒否することが機能である。**

### 3.5 軸3 ── 席の設計の妥当性

| 指標 | 定義 | 何が分かる |
|---|---|---|
| `refuted_rate` | refuted / (held + refuted) | **捏造率。両モードで測れる** |
| `decidable_rate` | (held + refuted) / 全 findings | 逃げ検出。0 の席は finding ではなく論評を出している |
| `malformed_rate` | malformed / 全 findings | プロトコル遵守 |
| `unique_subject_rate` | 他席が触れなかった subject / その席の subject | **その席の限界貢献** |

`unique_subject_rate` が「本当に分けて価値が出ているのか」への直答である（粒度の限界は §3.2）。

**構造的に assertion を出せない席は `decidable_rate` の対象外**（`n/a`、0 ではない）。
検証 root に届く読み取り能力をカタログの `tools` が与えていない席がこれに当たる ──
現行カタログでは **`external`（`tools: web` のみ、`reference/seats.md`）**。この席は仕様どおり
リポジトリ外の出典を確認して戻る仕事をしており、5型のどれも出せない。台帳がこれを「逃げ」と
印字したら、**指標がカタログを罰していることになる。** 判定は自動で、`tools` に `read` も
`grep` も `shell` も無い席を `assertion_capable: false` として台帳に印字し、その席の
`decidable_rate` / `refuted_rate` / `unique_subject_rate` をすべて `n/a` にする。

`primary`（`tools: read, web`）は対象内である ── ローカルを読めるので、ローカルについて主張した
分は判定される。

### 3.6 co-failure

> **co-failure(A,B) = 「A も B も `refuted` になった subject 数」／「A と B が共に主張した subject 数」**

**finding から subject への縮約規則**（これが無いと値が決まらない）: 1つの席が同じ subject に
複数の finding を持つことがある（§1.2 は「2つ主張したい席は finding を2つ出す」と決めている）。

> **(席, subject) が `refuted` であるとは、その席のその subject に対する finding のうち
> 少なくとも1つが `refuted` であることをいう。**

`held` を混ぜても救済しない。理由: co-failure は「その席がその対象について偽を言ったか」を
数えるものであり、同じ対象について別に真も言ったことは、偽を言った事実を打ち消さない。
`held` 側で救済すると、真を1つ足すだけで co-failure を下げられる ── 席が自分で操作できる。

分母を**共有 subject 集合**にするのが要点。全 subject を分母にすると、一度も重ならない2席が
自動的に 0 になり独立に見えてしまう。共有が空のペアは **`n/a`（0 ではない）** として報告し、
n/a のペア数を台帳に出す。

**残る限界を書く**: `text_at` の subject は `path` なので、同じファイルについての**別々の命題**
が1つの共有 subject に見える。したがって共有 subject は「同じ試行」の近似でしかなく、
co-failure は誤り独立性の**点検**であって検定ではない。§3.2 の型別内訳と併せて読む。

これは鍵を必要としない。つまり **Condorcet が仮定する「誤りの独立性」が judgment mode でも
点検可能になる。** この設計で一番効く副産物である。

### 3.7 異種性はゲートではなく記録

`dispatch.py` は runtime family 構成を**記録するだけで、拒否しない。**

v2 初稿は「1 runtime に集中したパネルを dispatch 時に拒否する」と書いていたが、その根拠は
§6 で全滅した。残す唯一の拒否は `refuter` を他席と別 family に置くことで、これは性能の主張
ではなく**スコープの主張**である ── 他席の主張を殺す席が他席と同じ故障モードを共有していたら、
その席は仕事をしていない。

### 3.8 コストは軸から降ろす

`usd` は台帳に1行記録するが、**設計判断にも良し悪しの判定にも使わない**（owner の決定）。
`codex.py` の `cost_usd` は常に `None`（計器が無いのであって無料だったのではない）ので、
codex 席を含む run のコストは未定義であり、台帳は
`cost partial: 3/5 instrumented $10.53` の形で書く ── 計測できた席だけ足して総額のふりを
しない。

### 3.9 トークンを記録する

`worker.py` は現在 `cost_usd` しか拾っていない（`_cost_from_envelope` のみ）。
`worker.py` / `codex.py` が envelope の usage を invocation ごとに拾い、`cost_usd` と同じ規律
（`None` は計器の不在であって 0 ではない）で保持する。

**理由は grok-4.5 の課金崖である。** 一次情報 (docs.x.ai):

| grok-4.5 | input | cached input | output |
|---|---|---|---|
| prompt < 200k | $2.00/M | $0.30/M | $6.00/M |
| prompt ≥ 200k | **$4.00/M** | $0.60/M | **$12.00/M** |

表は「閾値に達したリクエストは、そのリクエストの**全**トークンが高い方のレートで課金される」
と明記する ── 超過分だけではない。tool 使用の各ターンでプロンプト全体が再送されるので、
material が重い run は崖を踏みうる。

**しかも崖はパネル全体で相関する**。common part と material は全席で同一なので、material を
数万トークン足すと全席が同時に倍になる。コストが滑らかに増えず段で跳ぶ。

**ただし envelope は「1リクエストの最大プロンプト」を持たない。** 実測（`reference/grok-json.md`
の第3測定）は `usage.total_tokens: 199797` を「ターンをまたぐ合計であって単一リクエストではない」
と明記している。崖はリクエスト単位なので、envelope の `usage.input_tokens`（累計）から
「どのリクエストが 200k を超えたか」は出せない。**片側だけが健全である**:

> 各ターンのプロンプトは累計以下なので、**累計 input < 200k なら、どのリクエストも崖を踏んで
> いない**。累計 ≥ 200k は「不明」であって「踏んだ」ではない。

したがって台帳は席ごとに `input_tokens`（累計）と `cliff: no | unknown` を出す。**`yes` は
envelope からは決して出さない。** 断定が要る run では `~/.grok/logs/unified.jsonl` の
`shell.turn.inference_done` が持つターン単位 `prompt_tokens` を読む（同じ実測が出典）が、
これは v2 の範囲外とする。**ゲートではない。**
`plan.py` は common part + material が概算 180k を超えたら dispatch 前に警告する。
**拒否はしない**（コストを判断材料にしないと決めたので、事実の提示であって拒否権ではない）。

### 3.10 ベースライン

`withhold` 無し・同じ material・同じ検証 root・1パス。走る物であって抽象的な「単一エージェント」
ではない。

**カタログ経由では走らせられない。専用の経路を作る。** `catalog.py` は空 `withhold` の
エントリを拒否し（`reference/seats.md` 冒頭と `scripts/catalog.py`）、`plan.py` は未知の
seat id を拒否する。§5 はこの2つを変えないと決めている。したがって `--briefs` に
「`withhold` 無しの席」を書く道は無い。

> **ベースラインは席ではない。`dispatch.py --baseline` という別のフラグで走る。**

- カタログを引かない。`id` を持たず、`plan.py` の caps（`MAX_INSPECT` / `MAX_WRITE`）にも
  数えない
- brief は**その run の common part のみ**。seat-specific 部を持たない ── それが
  「`withhold` 無し」の操作的な意味である
- runtime は明示指定（`--baseline-runtime`、既定 `grok`）。台帳に `baseline` 行として、
  席の行とは別の節に出す
- **席と同じ v2 schema・同じ検証器・同じ subject キー**を通る。比較可能性はここから来る
- 死んだベースラインは hole であり、その run の §3.10 比較は `n/a`。パネル側の数字は残す

**spend の一致は行わない。** 問いは「同じ支出でパネルは勝つか」ではなく
**「パネルだけが出した subject があるか」**。spend は記録して倍率だけ見せ、判定には使わない。

代償を明記する: spend 一致は `mad-paper-feedback` が使った防御線（30倍払って僅差で勝っても
勝ちとは言えない）だった。外すので、倍率を台帳に出して読み手に判断を返す。

「beat」の指標:

| mode | 指標 |
|---|---|
| verifiable | 鍵に対する **recall**、Wilson CI 重なりで `passed` / `failed` / `pending` |
| judgment | **精度を報告しないので「勝った」と主張しない。** distinct_subjects / refuted_rate / unique_subject_rate を出すだけ |

**judgment mode では seats がベースラインに負けうる。それを隠す指標は用意しない。**
`mad-paper-feedback` は1コールの単一パスが10コールのパネルより 0.57 ランクポイント好まれたと
報告している。負けを発見できない設計にはしない。

### 3.11 圧縮層

希少資源は読み手の時間である（`mad-paper-feedback` の参加者1名が3レポートの順位付けに
2時間超）。v2 は台帳と判定を**増やす**ので、増分をそのまま渡したら設計として失敗である。

**固定形・固定順・パネル規模で伸びない1画面:**

```
run <id>   mode judgment   seats 5/5   holes none   baseline ok
subjects 41 distinct | refuted 3  interpretive 12  malformed 0  unverifiable 2 (1 budget, 1 no_sandbox)
cost partial: 3/5 instrumented $10.53 | input_tokens max 231k (completeness) cliff unknown

─ refuted ── 席が偽を主張した。最初にここを読む ──────────
  primary       text_at   proposal.md:41  "single-pass wins"  → 実際の行: "..."
  assumption    symbol_absent  scripts/  "TIMEOUT"            → match_count 3
  coldread      count_relation reference/  "group: breadth"  ==2 → 実際 4

─ seats ───────────────────────────────────────────────
  seat        findings  decidable  refuted  unique_subj  types(t/s/c/x)  runtime
  refuter           15       0.73     0/11         0.40   9/2/0/0        opus
  primary           21       0.52     1/11         0.33   4/6/1/0        grok
  external           6        n/a      n/a          n/a   0/0/0/0        grok
  …
  baseline          13       0.61     0/9          0.15   7/1/1/0        grok
```

（`baseline` は席ではないので `seats 5/5` に数えない ── §3.10。行だけ同じ表に並べる。）

規則: **`refuted` は全件出す**（有界かつ最高信号）── ヘッダの `refuted 3` と refuted 節の
行数は**常に一致する**。**それ以外はすべて計数。** 完全な台帳はファイルで、必要になった時だけ
開く。`types` 列は §3.2 の型別内訳（text_at / symbol_* / count_relation / command_result）で、
`unique_subj` の1つの数字を単独で読ませないために置く。

`input_tokens max` に名前が出るのは**最も material が重い席**である。`completeness` は他席の
findings を全部読むので構造的にそこに来る（`backward` は `tools: read` で material が最も軽く、
§3.9 が予測するのと逆の席である）。`cliff` は `no` か `unknown` のみで、`yes` は出ない ── 理由は
§3.9。

**この画面を LLM は書かない。** verdict レコードから埋めるテンプレートで、全項目が算術である。

### 3.12 重複席の同一性

同一性は**カタログの seat id**。id が同じなら scope・withhold・tools が同じ、つまり同じ分布
だから。

**捕まらないもの**: 別 id で似た brief を書いた場合。静的検査では捕れない ── 代わりに
`unique_subject_rate` が事後に露出させる（冗長な席は unique subject がほぼ 0 の行として出る）。
**静的に検査できないものを測定層で拾う**、という役割分担にする。

## 4. 実行基盤

### 4.1 host は3つ

| host | 何のため | 既定 |
|---|---|---|
| **subprocess**（現行 `worker.py` / `codex.py`） | allow-list を強制し、席の協力なしに結果を捕まえる | **既定** |
| **herdr pane** | launcher の無い残り18 kind に手を伸ばす／走行中を見る／`blocked` を即 hole にする | `--host herdr` |
| **agent**（`.claude/agents/seat-*.md`） | Claude family の席。`tools:` と `model:` がカタログの投影 | `--host agent` |

3つとも Tier 1 はファイルで、hole の定義も §4.4 で共通。基盤ごとに別ポリシーを持たない。

### 4.2 herdr の表面から決まること

実測した CLI（`mac-main` 上で `agent --help` および `agent start|wait|read --help` を実行、
2026-08-09。**この spec は測定ログを持たない** ── §8 の手順3が、§4.3 の分類記録と同じ場所に
起動列と出力を残すことを要求する。それまでこの表は「読んだ」であって「記録した」ではない）:

```
agent start <NAME> --kind <KIND> --pane <ID> [-- AGENT_ARG...]
   kinds: pi claude codex gemini cursor devin agy cline omp mastracode opencode
          copilot kimi kiro droid amp grok hermes kilo qodercli maki   (21)
agent wait <TARGET> --until <idle|working|blocked|done|unknown>
agent read <TARGET> --source <visible|recent|recent-unwrapped|detection> --lines N
```

| 事実 | 帰結 |
|---|---|
| `agent start` に**ツール allow-list オプションが無い**（`-- AGENT_ARG` の素通しのみ） | depth 0 が自動では守られない。§4.3 が要る |
| `agent read` は**端末出力のスナップショット**（scrollback・折り返し・ANSI・`--lines` 打ち切り） | **結果チャネルに使えない。** 画面スクレイプで strict schema を通すと、成功した席が「壊れた JSON → hole」に化ける ── しかも静かに |
| `agent wait` の既定は `idle` / `done` / `blocked` を**まとめて**返す | 「期待状態に達した」は「仕事が終わった」ではない |

したがって:

> **herdr は席を「置く」。結果はファイルが運ぶ。`agent read` は決して payload の経路にしない。**

### 4.3 kind の適格性

depth 0 が機械的に強制されていることは seats の土台であり、慣行には落とせない。kind を
**初回使用時に**分類してカタログに記録する（21種を先回りで調査しない）。

| 分類 | 条件 | 扱い |
|---|---|---|
| `allowlist_enforced` | その CLI が tool allow list を取り、`-- ARGS` で渡せる | 適格・正確 |
| `hook_enforced` | ハーネスの PreToolUse hook が argv 単位で拒否できる | 適格 |
| `no_subagent_primitive` | subagent 原語がそもそも無い | 適格・**他ツールは過剰付与**（codex の現状） |
| `unclassified` | 上記いずれも確認していない | **席にできない。拒否** |

分類の根拠（どのフラグ・どの hook を見たか）も併せて記録する。「たぶん無いはず」は分類では
ない。

**agent host の追加規則**: `tools:` が強制するのはツールの有無だけで、**`Bash` が
allow-list を無効化する**。実例は `harness/agents/claude/researcher.md`（canonical。
`~/.claude/agents/researcher.md` はその install surface であって出典ではない）: `tools:` は
`Read, Grep, Glob, Bash` で Write を持たないが、Bash があるので木を書ける。同じファイルの
本文は「You have no Edit/Write tool … you cannot mutate the repo」と書いており、**その文自体が
偽である。** 文章は機構ではない、というのはこの意味である。

規則は `permission` ではなく**カタログの `tools` トークン**で書く ── `permission: read` は
「木を変えない席」の意味であり、`execute` / `repro` / `analogy` はすべて `permission: read`
かつ `tools` に `shell` を持つ（`reference/seats.md`）。`permission` で書くと同じ席を除外し
かつ許可することになる。

> **agent host の席は、カタログの `tools` に `shell` を持つ席だけが `Bash` を持てる。**
> 現行カタログでは `execute` / `repro` / `analogy` の3席。他の席は `Bash` 無し。

`researcher` の形（Read, Grep, Glob, **Bash**）は `shell` を持たない席のテンプレートとして
使えない。

**この規則は結果チャネルを壊さない。** `Bash` の無い席は `$DEST` にファイルを書けないが、
agent host では**席がファイルを書くのではない**（§4.5）。Agent 呼び出しの戻り値を dispatch
プロセスが受け取り、dispatch プロセスがファイルを書く ── subprocess と同じ形である。
席に書き込みを要求するのは herdr host だけで、herdr の kind は `tools:` の投影を受けないので
この規則と衝突しない。

### 4.4 hole の機械的定義

席は、次の3つがすべて成り立った時**だけ**結果である。条件Aだけが host ごとに具体化され、
**BとCは host 共通**である。

| | 条件 |
|---|---|
| **A（host 固有）** | 起動が成功した ── subprocess: プロセスが spawn できた / herdr: `agent start` が成功（期待した agent を検出し入力可能、`--timeout 30000`）し `agent prompt` が受理された / agent: Agent 呼び出しが受理された |
| **B（共通）** | **`$DEST/<NN>-<seat>.json` が 900 秒以内に出現**（`worker.py` の `TIMEOUT=900` と同値 ── 基盤ごとに別ポリシーを持たない） |
| **C（共通）** | そのファイルが v2 strict schema として parse できる |

herdr host での注意: **`agent wait --until done` が返ったことは条件Bではない。** ポーラが
即座に見に行ってよいという合図にすぎない。`--until blocked` が返ったら**その場で hole**、
理由 `blocked` ── 900 秒待たない。dispatch は `agent wait --until done --until blocked` と
ファイル監視を並走させ、先に決まった方を採る。

**hole になったペインは殺さない。** 残して owner が中を見られるようにする。これが herdr の
実質的な見返りである（スタックトレースではなく、止まっている現場が見られる）。

### 4.5 二層と照合

- **Tier 1（正典）**: `$DEST/<NN>-<seat>.json`。**結果はこれだけ**
- **Tier 2（合図）**: `agent wait` の返り。dispatch プロセスは**これを信用しない**
- **誰が書くかは host で違う。** ここを一律に書くと既定 host について偽になる:

| host | 戻り値の経路 | ファイルを書くのは |
|---|---|---|
| subprocess | 子プロセスの stdout | **dispatch プロセス**（`dispatch.py` の `_atomic_write` が `os.replace` 済み。新規要求は無い） |
| agent | Agent 呼び出しの戻り値 | **dispatch プロセス**（同上。席は `Bash` 無しでよい ── §4.3） |
| herdr | **無い**（`agent read` は payload の経路にしない ── §4.2） | **席**。ここだけが席の協力に依存する |

- **原子的書き込み（herdr host のみの新規要求）**: 席は `<name>.json.tmp` に書いて `rename()`。
  POSIX の rename は同一 FS 内で原子的なので、書きかけを読むことがない。これが無いとポーリング
  は torn JSON を読み、動いた席が hole になる。**subprocess / agent では dispatch プロセスが
  既に原子的に書いているので、この項は該当しない**
- **照合（herdr host）**: dispatch プロセスは期待ファイル名を **2 秒間隔でポーリング**し、
  全部揃うか 900 秒に達するまで続ける。`wait` が早く返れば、間隔を待たず即ポールできるだけ

これで主張が狭く・真になる: **通知の欠落は最大2秒の遅延。ファイルの欠落は hole。**
v2 初稿はこの2つを区別せず「ファイル永続化により通知欠落は遅延で済む」と書いていた。

**正直な残余コスト**: **herdr host** の席がファイルを書くのは**その席の協力**であって、
ハーネスの保証ではない。subprocess と agent host は戻り値を持つので、協力と無関係に捕まる。
指示を無視した herdr 席は hole であり、やった仕事はペインを読む以外に回収できない。
これが herdr を既定にしない理由である。subprocess を既定に残す理由は別で、**tool allow-list を
強制できる唯一の host** だからである（§4.1）。

## 5. 変更しないもの

`withhold` は必須のままで、空の席は拒否される。depth 0 は機械的強制のまま。死んだ席は hole の
まま ── 再試行せず、空の findings に和らげない。`findings: []` は完全な答えのまま。
read-only 席の複製は拒否のまま（例外は independence 群のちょうど 1 または 3）。ランキングは
dispatcher のもの。席同士が同じファイルを共同編集することはない。**カタログ16エントリは
`id / group / runtime / permission / tools / withhold / material` すべて変更しない。**

## 6. 撤回した主張

v2 初稿の根拠のうち、7本の原文を全文読んだうえで5席のパネル（refuter / primary / assumption /
backward / coldread、opus 1・grok 2・codex 2、68 findings、hole 無し、$10.53 で 3/5 計測）に
かけて棄却されたもの。**この節は残す。** 同じ誤読を次の版で繰り返さないため。

| 初稿の主張 | 原文が言っていること |
|---|---|
| 異種性はパネルの存在条件 | `single-agent-baseline` の唯一の異種実験は**均質に負けた**（Table 3: heterogeneous HumanEval 87.0 vs homogeneous OneFlow 91.6/92.1）。「異種を扱えない」は**限界と今後の方向**の記述 |
| seats は Reveal-All (0.926) の側 | **逆。** `hiddenbench` の無交流条件は 0.082–0.217。交流で GPT-4.1 は 0.008 → 0.233。30.1% は**交流後**の値 |
| パネル出力を圧縮してはならない | Secretary 0.037 → 0.241 は**1モデル**。Gemini-2.5-Flash は 0.173 → 0.713。論文は "model-dependent" と書く |
| 集約層に LLM を入れない | `minority-sentinel` の 22 特徴のうち **8 個が GPT-4o 呼び出し**。著者も "not entirely free of LLM influence" と認める。除いても −0.29pp（NG +1.43%） |
| 著者との順位相関 0.14 | 0.14 は **Gemini 単体**。GPT 0.27 (p=0.003)、Claude 0.20 (p=0.024)。judge は冒頭ページのみ閲覧 |
| 均質 81.5% vs 異種 27.8% | **合計 109.3% の重複計数**（脚注4）。survey は homogeneity を意図的な統制と呼ぶ |
| tap の異種性 +16.7pp | 約半分がレビュア同一性の交絡。層別すると **+8.95pp**（Codex reviewer）/ **+9.30pp**（Claude reviewer） |

CI の符号誤りも1件（`relational-priors` の consensus correctness 低下は **[−15.8, −1.0]**）。
refuter と coldread が独立に検出した。

**生き残ったもの**（`primary` の attribution_holds 3件）:

- `hiddenbench` Table 5 の dissent 値と "there is no universally beneficial level of dissent"
- `minority-sentinel` の Debate Dynamics 単独 73% と、上位特徴が**round を跨ぐ相互 endorsement**
  を要すること（ゆえに seats には移植不能）
- `tap` の運用指標（27日・37世代・209 merged PR・717 artifacts）と二層設計

これを受けて **§3.7 の異種性はゲートではなく記録に格下げ**した。残す唯一の拒否は
`refuter` を他席と別 family に置くことで、これは性能の主張ではなく**スコープの主張**である ──
他席の主張を殺す席が他席と同じ故障モードを共有していたら、その席は仕事をしていない。

## 7. 未決事項

1. **「真だが些末な assertion ＋ 過大な significance」に可視化だけで足りるか**（§1.3）。
   台帳に「席ごとの assertion 粒度」を出すかの論点。**中央の主張はこれを測らないと明言する形に
   狭めた**が、狭めただけで塞いではいない。
2. **`unique_subject_rate` が型選択で動くこと**（§3.2）。型別内訳を並べて可視化したが、
   `symbol_present` に寄せれば数字を上げられる経路は残っている。subject キーを型ごとに正規化
   するか、指標を捨てるか、可視化で足りるかは未決。§3.5 はこの指標を「本当に分けて価値が
   出ているのか」への直答と位置づけているので、ここは中央の問いに直接効く。
3. **異論席の数**。`hiddenbench` Table 5 は dissent 比率 0%→100% で一貫した最適値を示さない。
   現行カタログは independence 群を 1 または 3 に限る。
4. **安全弁が到達可能か**。`minority-sentinel` の上位特徴は round を跨ぐ相互 endorsement の
   計数であり、seats には round も席間可視性も無いので計算できない。round を足すと
   `hiddenbench` が 30.1% と測る領域に入る。
5. **agent host の単一 family 問題**。Claude Code の subagent は構造上すべて Claude family
   なので、`refuter` の別 family 規則が死に、独立性の軸がゼロになる。agent host は Claude
   family の席専用であり、パネル全体には使えない。

## 8. 実装順

| 順 | 内容 | なぜこの順か |
|---|---|---|
| 1 | トークン記録（§3.9） | 最小の変更で、他のすべてを可視化する |
| 2 | v2 出力 schema（§2.7、**平坦オブジェクト**）+ `verify.py`（§2.2–2.6）+ 台帳と1画面（§3.2–3.12）+ `--baseline`（§3.10） | **本体** |
| 3 | `--host herdr` / `--host agent` を追加（既定 off）。herdr の起動列と出力を §4.3 の分類記録に残す（§4.2） | subprocess が最も強く強制する経路であり、既定を譲る理由が無い |

手順2に入る前に確認すること（どれも本体を止めうる）:

- **平坦 assertion が3つの launcher すべてを通ること。** `codex.py` の `strict_schema` が
  `oneOf` を歩かないのが平坦化の理由なので、平坦形が本当に通るかは実測で確かめる。通らなければ
  §2.7 をもう一度直す
- **検証器の rg 起動列（§2.2）が、`.gitignore` を持つ木で `--no-ignore` 有り／無しで違う結果を
  出すこと。** 差が出なければ固定に意味が無く、出れば固定が正しかったことになる。どちらでも
  台帳に残す
- **`assertion_capable: false` の判定（§3.5）が `external` を、そして `external` だけを拾うこと**

§3.4 の Wilson score 区間と CI 重なり判定は、`gossipcat`（外部 npm パッケージ）の
`packages/orchestrator/src/wilson-score.ts` にある `wilsonScoreInterval` + `wilsonVerdict` を
**Python に移植する**。seats は Python なのでそのまま呼べない。移植元を spec に書き残すのは、
`total === 0` で `[0,1]` を返す、`correct ∈ {0, total}` で区間が潰れない、という2つの縁の扱いが
要点であり、書き直すと落としやすいからである。

**Φ⁻¹ は移植しない。** 移植元は Acklam の有理近似を自前で持つが、Python は標準ライブラリに
`statistics.NormalDist().inv_cdf()` を持つ（3.8以降。この機械は 3.14.6）。近似を写経するのは
精度でも保守でも劣る。それ以外の gossipcat との統合はこの spec の範囲外。
