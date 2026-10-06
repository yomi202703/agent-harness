# agent-forge 設計 ── agent を作る agent

`skills/agent-forge` を新設する。owner と設計会話を行い、spec を1枚出し、その spec 通りに
成果物(skill / agent / hook)を構築し、発火と完了を測って記録するところまでを1つの skill が
担う。発火の測定機構は Anthropic の `skill-creator` を無変更で同梱して使う。

## 中央の主張

この文書が立つか倒れるかは、次の1文にかかる。

> agent 構築の再現性を落としているのは、書く手間ではなく、毎回ゼロから調べ直している
> runtime の事実と、動くことを確かめる手段の欠如である。確かめる手段は既に公開されている
> ので、それを持ち込み、辞書と会話の型をその周りに置けば、作るほど次が安くなる。

反証条件を先に書く。**build を5体越えても `reference/builds.md` の `dict_used` 欄が全ての
行で 0 なら、辞書は一度も設計判断を変えておらず、棚A・棚B ともに純粋な間接費である。**
その場合 v2 は辞書を畳み、会話の型と同梱した検証機構だけを残す。

この条件は**辞書が使われた回数**を数える。初稿は「pattern が `established` に昇格したか」を
数えていたが、昇格は同じ失敗が3回再発したときにだけ起きるため、辞書が機能した場合に畳み、
機能しなかった場合に残す向きになっていた(§11-1)。

分母も監査可能でなければならない。`reference/builds.md` は1 build 1行のコミットされる台帳と
する。transcript は含めない。

## 何がこれを要求したか

owner は agent を作るたびに似たプロンプトを手で書き直している。書き直しの中身は3つに
分かれる。

1. 毎回同じことを訊いている(目的・停止条件・権限)。型がないので抜ける。
2. 毎回 runtime を調べ直している。Claude Code の subagent 深さは 2026-07-24 に 1→3、
   spawn 上限は 2026-08-07 に撤廃された。3週間で2回変わる事実を記憶で扱えない。
3. 作った後に動くことを確かめていない。呼べば動くことは確かめられるが、呼ばずに動くか、
   呼ばれるべきでない時に黙っているかは確かめていない。

3 は自作する必要がなかった。`skill-creator` が既に解いている(§10)。

## 0. 用語

| 語 | 指すもの |
|---|---|
| 構築 skill | 本設計が作る `skills/agent-forge` そのもの |
| 成果物 | それが作り出すもの。skill / agent / hook のいずれか |
| 依存 skill | 成果物が `skills:` frontmatter で preload する skill |
| 同梱物 | `vendor/skill-creator/` に無変更で置く Anthropic の実装 |

## 1. 形

```
skills/agent-forge/
├─ SKILL.md
├─ vendor/
│  └─ skill-creator/       Anthropic 実装 18 ファイルを無変更で同梱
│     └─ LICENSE.txt       Apache-2.0(同梱物に元から入っている)
├─ NOTICE.md               同梱物の出所・取得コミット・改変の有無
├─ reference/
│  ├─ INDEX.md
│  ├─ builds.md            1 build 1行。反証条件の分母
│  ├─ runtimes/            棚A: 外から取ってきた事実
│  ├─ patterns/            棚B: 自分の build から出た観測
│  └─ raw/                 不変。蒸留元
├─ scripts/
│  ├─ agent_probe.py       agent 用の発火プローブ(§5.2)
│  ├─ hook_probe.py        hook 用の発火プローブ(§5.3)
│  ├─ judge.py             完了・判定段の別ベンダ採点(§5.4)
│  ├─ lint.py              辞書の健診
│  └─ refresh.py           棚A の再取得
└─ _dev/builds/<date>-<name>/
   └─ runs.md              protected runtime state。コミットしない
```

spec は `_dev/archive/superpowers/specs/YYYY-MM-DD-<topic>-design.md` に置く。brainstorming の既定
経路であり、skill の中に複製しない。実行ごとの記録は `_dev/` に置く
(`registry.toml:2` の `protected_runtime_paths`)。skill パッケージは install 面へ symlink
で配られるため、ここに実行記録を置くと `~/.claude/skills/` に runtime state が流れ込む。

`reference/builds.md` は実行記録ではなく台帳であり、`docs/decisions/` と同じ性格のものとして
コミットする。1行の内容は日付・成果物名・形・発火合否・完了合否・`dict_used` の6欄のみとし、
発話も transcript も入れない。

別リポジトリを立てない。独立した driver を書かない。driver に期待していた仕事の大半を
Claude Code 本体が 2026-07 に取り込んだためである ── 並列 subagent 既定 20(2.1.217,
2026-07-21)、深さ既定 3(2.1.219, 2026-07-24)、per-agent の `tools` 解決とゼロ件時の
起動拒否(2.1.208+)。残りは同梱物が埋める。

同型の前例が repo 内に2つある。`skills/seats`(`scripts/dispatch.py` で N ワーカーを起動)と
`skills/ai-wiki`(SKILL.md + 25 モジュールの `scripts/` + `reference/` 7枚 + テスト15
ファイル)。

### 1.1 対象面

v1 の対象面は Claude Code と grok に限る。codex と opencode は対象外。

skill は追加費用がない。grok は `.claude/skills/` を既定で走査する
(`~/.grok/docs/user-guide/08-skills.md:35`)。agent は費用がある。grok の agent 定義は
`.grok/agents/` と `~/.grok/agents/` のみを見る(`16-subagents.md:17`)ため frontmatter の
翻訳が要り、さらに `--agent <path>` が解決に失敗しても exit 0 で既定 agent が応答するため、
翻訳後の読み込み確認を検査として持つ必要がある。

### 1.2 同梱と Apache-2.0

同梱物は `anthropics/skills` の `skills/skill-creator/`(取得コミット
`f17010c9bb483898c1d9c9f42dde2b3a98889434`, 2026-08-07)。ライセンスは Apache-2.0 で、
`LICENSE.txt` が当該ディレクトリに同梱されている。リポジトリ本体には license 指定がないため、
拠り所はこのファイルとする。

Apache-2.0 §4 の義務は3つ ── LICENSE の同梱、著作権表示の保持、**変更点の明示**。v1 は
**同梱物のファイルを1つも改変しない**方針を採る。これにより変更点の記載は「追加のみ、上流は
無変更」で閉じる。改変が必要になったら、上流ファイルを書き換えず `scripts/` 側に置いた薄い
呼び出しで吸収し、それでも足りない場合に限り改変し `NOTICE.md` に記録する。

`NOTICE.md` は取得元 URL・コミット・取得日・改変の有無を持つ。同梱物は `leak-check` の
対象に入る。

## 2. 辞書 ── reference/

構築 skill の中のディレクトリであり、独立した skill にはしない。frontmatter も description も
持たないため、発火競争に参加しない。

昇格条件を先に書く。構築 skill 以外の消費者が実際に現れたとき、`SKILL.md` を1枚足して
skill に昇格させる。消費者が1つのうちは昇格させない。

### 2.1 棚A `runtimes/` ── 外の事実

frontmatter:

```yaml
last_verified: 2026-08-09
stale_after: 2026-08-23      # 絶対日付。lint は「今日 > stale_after」だけを見る
status: current              # current | stale | superseded
provenance: local-primary    # local-primary | vendor-doc | third-party
verify_locally: true         # この面はこの機械で直接確かめられる
sources:
  - path: reference/raw/lanes/t2.md
    lines: "88-104"
```

`stale_after` は絶対日付であり、lint は今日と比較するだけとする。初稿は同じフィールドを
「絶対日付」と書きながら lint 側で `last_verified + stale_after` と加算しており、実装者が
どちらかを選ばないと書けない状態だった(§11-4)。

`provenance` が `third-party` のエントリは判断に使えない。背景として読むだけとする。
`local-primary` と `vendor-doc` の2つが判断可能である。

蒸留エントリは必ず `reference/raw/` への行番号つき backlink を持つ。

**`verify_locally: true` の面は、TTL 内でも読んだその場で確かめる。** Claude Code と grok は
この機械に実体があり、CHANGELOG と docs ディレクトリを数秒で読める。棚Aの記述が現物と食い違って
いれば、その場で棚Aを直す。TTL を 30 日に置くと、3週間で2回変わる事実に対して「`current` かつ
TTL 内かつ偽」という最悪の状態を作るためである(§11-5)。

棚Aの値は、確かめるのが高い面でこそ高い。使わない runtime はこの機械に存在せず、調べ直しに
web 検索が要る。そこに蓄積が効く。

| 使う(`verify_locally: true`) | claude-code, grok |
|---|---|
| 使わない(薄く、`verify_locally: false`) | pi, maf-harness, nooa, openhands, claude-agent-sdk, langgraph, adk, openai-agents-sdk, crewai, mastra |

### 2.2 棚B `patterns/` ── 自分の観測

日付では腐らない。腐らせるのは runtime 側の変化であるため、`invalidated_by:` で棚Aの事実を
名指しする。

```yaml
status: observed             # observed (n=1..2) | established (n>=3)
n: 2
invalidated_by:
  - runtimes/claude-code.md#spawn-cap
```

`observed` の pattern は助言として断定しない。提示するときは「n件のみ観測」を添える。
`established` は断定してよい。この閾値は `CLAUDE.md` の「Do not report a number you
measured once」を辞書側で機械化したものである。

**この規則は本文書自身にも適用する。** 初稿は §5 で「同族 judge の甘さを回避できる」と
断定していたが、その根拠は n=1 の third-party 観測であった(§11-3)。

初期エントリは今日の作業から実際に出たものだけを入れる。すべて `observed` から始まる。

| pattern | n | provenance |
|---|---|---|
| description 衝突による誤発火 | 1 | local |
| judge の同族バイアス(同族が 10〜25% 甘いという third-party の主張) | 1 | third-party |
| N件完了指定の Goodhart(水増し回答が 91.3% で選ばれるという third-party の主張) | 1 | third-party |
| `--agent <path>` の silent fallback | 1 | local-primary |
| 面をまたぐ翻訳で frontmatter が1つ落ちる | 2 | local-primary |
| 委譲レポートの水増し | 1 | local-primary |
| grok plain 出力の NEL 行終端 | 1 | local-primary |

### 2.3 raw/

今日のレーン出力(約250KB)を `reference/raw/lanes/t1.md … t6.md` として固定する。clone した
Pi と NOOA は commit hash と実見したファイルパスを `reference/raw/sources.md` に記録し、
リポジトリ URL も併記する。raw は不変とし、LLM は読むが書き換えない。

raw はコミットされる source であるため `leak-check` を通す。内容は公開された X 投稿と
GitHub リポジトリの調査結果であり、transcript や private dataset には当たらない。install 面
へは symlink で配られるため複製費用は生じない。

**raw は既定では読まない。** 蒸留エントリの backlink をたどるときだけ開く。約250KB を毎回
文脈に載せると、辞書が節約するはずのコストを辞書自身が食う。

### 2.4 filing back

発火点は build の終わり、検証を終えた直後の1箇所のみ。そこで最大2つ書く。

- 外の事実を知った、または覆したなら棚A
- 詰まって直したなら棚Bに instance を1行 append し、`n` を加算

3つ以上学んだ場合は、**次の build の判断を変える可能性が高いものから2つ**を採り、採らなかった
ものは `_dev/builds/<date>-<name>/runs.md` に残す。他の場所からは書かない。

### 2.5 read-before-select と `dict_used`

形を提案する直前に `INDEX.md` を読み、該当エントリに当たる。読まずに形を提案しない。
該当が無いときは黙って進まず、「この点は辞書に無い、未検証」と会話中に明示する。辞書が
空でも壊れないことを v1 の保証範囲とする。

**読んだ結果として提案が変わったら、spec に `dict_used:` 行を1つ残し、`builds.md` の
`dict_used` 欄を加算する。** これが反証条件の分子である。読んだだけでは数えない。

加算する行は、spec が固まった時点で ―― 何かを作り始める前に ―― `builds.md` へ追記して
おく。`dict_used` は 0 で始まり、その場で加算される。行が無ければ加算する対象が無く、
分子は永久に 0 のままになる(§11-9)。

### 2.6 lint.py が見るもの

1. `今日 > stale_after`
2. 同じ runtime の同じ項目に食い違う値(矛盾)
3. backlink 切れ
4. どの蒸留エントリからも引かれていない raw
5. `invalidated_by` の指す事実が変わった pattern
6. `verify_locally: true` かつ `last_verified` が7日より古いエントリ

実装中に、backlink が「範囲が存在すること」しか示さず「範囲がその事実を言っていること」は
示さないと分かったため、以下を追加した。どれも本文を読まない ── 読めるものは無い(§11-11)。

7. schema ── frontmatter を欠く/閉じないファイルを含む。1件で run 全体を落とさない
8. `wide-range` ── 1つの事実が `MAX_RANGE_LINES` 行を超えて引いている
9. `shared-range` ── 重なる範囲が異なる値の裏に立っている
10. `source-window` ── 事実の範囲が frontmatter の `sources:` 窓の外にある。および窓が
    その path を引く事実1件あたり `MAX_RANGE_LINES` 行より広い
11. `stale-exemption` ── 台帳が宣言する免除の対象が存在しない

### 2.7 refresh.py

棚Aの再取得。対象は `verify_locally: false` のエントリに限る(`true` の面は §2.1 の
その場確認で足りる)。手順は3段:

1. `reference/lanes/*.txt` の調査ブリーフを grok に投げる(今日 t1〜t6 で使ったものを
   チェックインする)
2. 返った出力を `reference/raw/lanes/` に日付つきで追加する。既存の raw は上書きしない
3. 蒸留エントリの `last_verified` と `stale_after` を更新し、値が変わった項目は
   `status: superseded` の旧行を残したうえで新行を書く

`refresh.py` は自動実行しない。`lint.py` が期限切れを報告し、owner が走らせる。

## 3. 会話

この節が `SKILL.md` の本文になる。本文中の相対パスは、断りが無いかぎりこの package 自身の
root ―― `SKILL.md` を含むディレクトリ ―― から見る。`harness/` で始まるパスだけはリポジトリ
root から見る。install 後の package root は `~/.claude/skills/agent-forge` であり、session の
cwd とは無関係である(§11-10)。

`superpowers:brainstorming` の経路を複製しない。brainstorming の終端は writing-plans で、
本設計が必要とする受け渡しとちょうど一致する。

```
brainstorming → spec → writing-plans → plan → build → 検証
                                        ↑
                            ここまでは superpowers の既存経路
```

構築 skill が足すのは2つ。会話に入れる中身(§3.1〜3.7)と、plan の後ろ(§4〜5)。

agent-forge は brainstorming を置き換えない。brainstorming セッションの中で発火し、
スロットと辞書参照と形の提案を注入する。

### 3.1 文脈探索

既存の skill と agent の description を読んでから、新しい description を書く。description
衝突を検証段まで持ち越さず、設計時に潰すため。

**この読み込み量は成果物が増えるほど伸びる。** 現在 11 skill + 4 agent。数十を越えたら
description だけを集めた索引を `reference/` に置き、本文は開かない形に切り替える。切り替えの
閾値は、読み込みが会話1回の体感を変えた時点とし、そのとき棚Bに instance を1つ書く。

### 3.2 分解の判定を詳細質問の前に置く

「調べて書いてレビューする agent」が1体か3体かを先に決める。決めずにスロットを埋めると、
以降の質問すべてが「1体である」という未検証の前提の上に乗る。

### 3.3 スロット

| # | 問い | 決まるもの | 条件 |
|---|---|---|---|
| 0 | 何を終わらせたいか | 目的 | 常に |
| 1 | 誰が引くか | 形 | 常に |
| 2 | どんな時に起き、どんな時に起きないか | description | 常に |
| 3 | 何をもって終わりか | 停止条件 | 常に |
| 4a | 何に手を出してよいか | `tools` | 常に |
| 4b | 何に寄りかかるか | `skills` | 常に |
| 5 | turn をまたいで何が残るか | memory・文脈 | 常に |
| 6 | 成功を誰がどう判定するか | 成功条件 | 常に |
| 7 | 何を伏せるか | レーン境界 | 束ねる場合のみ |
| 8 | いつ腐るか | `stale_after` | 外部知識を持つ場合のみ |

7 と 8 は条件付きである。該当しないものを訊かないこと自体が設計に含まれる。

4a と 4b を分けるのは効き方が逆であるため。`tools` は解決結果ゼロで起動拒否となり
fail-closed であるのに対し、`skills` は落ちても起動するため fail-open である。
`~/.claude/agents/pdf-to-md.md` は `skills: pdf-to-md` を前提に手順を持たず、本体1行目に
「このファイルは skill を複写しない」と書いている。このフィールドが落ちると、agent は起動し
応答し、手順だけを失う。

grok 側で依存 skill を固定できるかは未確認である。`16-subagents.md:18` は agent が制御する
ものとして skills を挙げるが、`skills:` という frontmatter キーは `~/.grok/docs/user-guide/`
と `~/.grok/bundled/agents/` のどちらにも実在しない(検索0件)。v1 は移送を試みて検査し、
通らなければ「grok 面では依存 skill を持てない」と spec に書いて落とす。

### 3.4 house rules は訊かない

四役 doc、ai-tone、leak-check、単一 installer、日本語。repo の規則であり、repo を読めば
分かるため自動適用する。

### 3.5 形は2〜3案で出す

判定表を返さない。表は trade-off を隠す。第一の軸は、**走っている間 owner が loop の
中にいるか**である。後から回復できない唯一の性質だからここに置く ── owner への channel を
持たない形に、後から channel は生えない。

| 走行中 owner はいるか | 形 |
|---|---|
| いる。答えに至るまで数ターン要る | skill(本文が現在の会話に注入されるので、owner がその場で答えられる) |
| いない。brief 1枚と報告1枚で足り、対話より清潔な文脈の方が価値がある | agent(main が隔離文脈で起こす。owner への戻り channel は無い) |
| 両方。1つの仕事の段階が違う | 対(下記) |
| どちらでもない。言語では始まらない | hook(`harness/config/surfaces.toml` の event と突き合わせる) |

**対はこの repo の多数派であって、折衷案ではない。** agent 4体のうち3体
(`pdf-to-md` / `work-report` / `xlsx-router`)が同名の skill と agent で出荷されている ──
skill が手順を持ち、agent が `skills:` で preload して1回の走行を実行し、agent 側は skill を
複写しない。`researcher` が agent 単独の例。**対は明示的に提示する。**一対一の表は対を
提案できず、owner は見せられていない形を自分から求めない。

agent が「名指しした時だけ起きる」とは言わない。main は他と同様 description から agent を
自動選択でき、この repo の定義4つが自発選択禁止の一文を書いているのは、まさにそれが
起こりうるからである。名指しは description で強制した意図された経路であって、runtime の
性質ではない。

この選択は §5 の発火段まで届くので、そこで気づくのではなくここで決める。skill の eval 集合は
両方向に情報がある。agent は陽性が構成上通る(owner が名指ししている)ため情報は陰性側に
あり、隣接するが該当しない依頼で黙るかを見る(§5.2)。hold-out 機構は同じ、eval 集合が反転
する。

能力の軸(grok でも動かすか / 常時か)は後段の絞り込みに回す。隔離文脈の要否は第一の軸へ
昇格したのでここには残さない。

### 3.6 未分類の発言

どのスロットにも入らない発言は `unslotted:` として spec に逐語で残す。同種が3回出たら
スロット追加を提案する。

### 3.7 件数指定の訊き返し

「N件」で答えが返ったら1回だけ訊き返す。件数は停止条件であって完了条件ではない。

## 4. spec と自己レビュー

会話の出力は spec 1枚である。下流がこれを読む。

brainstorming の自己レビュー4項目(空欄・矛盾・範囲・多義)に、agent 特有の検査を重ねる。

1. 成功条件が、成果物の本体を見ずに判定できる形になっているか
2. description に否定条件が書かれているか
3. `tools` が解決してゼロにならないか
4. `skills:` を宣言したなら、それが効いていることの検証手段があるか
5. 成功条件が §5.4 の判定用 hold-out と分離されているか

## 5. 検証

検証は3段に分ける。**発火段は同梱物が測る。完了段と判定段はこちらが測る。**

| 段 | 何を見るか | 誰が測るか |
|---|---|---|
| 発火 | その発話で起動したか、起動すべきでない発話で黙ったか | `vendor/skill-creator/`(skill)、`agent_probe.py`(agent)、`hook_probe.py`(hook) |
| 完了 | 目標に到達したか | `judge.py` |
| 判定 | 到達したと第三者が認めるか | `judge.py`(別ベンダ) |

### 5.1 発火段 ── skill 形

同梱物の Description Optimization をそのまま使う。

- 20 本の trigger eval(should-trigger 8〜10、should-not-trigger 8〜10)
- 陰性は near-miss を要求する。同梱物の SKILL.md が「明らかに無関係な陰性を作るな」と
  明示している
- `run_eval.py` は `.claude/commands/` に UUID 付きの一時ファイルを置き、
  `claude -p --output-format stream-json --include-partial-messages` を投げ、
  `content_block_start` の時点で `Skill` / `Read` の tool_use を捕まえる。ツール実行の完了を
  待たない。他のツールが先に立てば `False`
- `run_loop.py` が eval セットを should_trigger で層化して train / hold-out に分け、
  description を提案・再評価し、**hold-out スコアで最良を選ぶ**
- `claude -p` を subprocess で呼ぶため、認証はセッションの Claude Code 認証をそのまま使う。
  `ANTHROPIC_API_KEY` は不要(`improve_description.py:5-6`)
- `CLAUDECODE` 環境変数を落として nest する処理が同梱物側に入っている

hold-out 分割は、初稿にあった「採点基準そのものを修復ループで編集できる」穴を塞ぐ
(§11-2)。

### 5.2 発火段 ── agent 形

同梱物の発火プローブは skill 用であるため、agent 用のプローブを `scripts/agent_probe.py`
として**追加**する。同梱物のファイルは改変しない。

差分は1点のみ ── 一時定義を `.claude/agents/` に置き、`Agent` tool の `subagent_type` が
一致するかを見る。`run_loop.py` の分割・反復・hold-out 選択は発火判定の実装に依存しないため、
無改造で流用する。

agent は owner が名指しし main が配る運用であるため、陽性は通って当たり前である。情報量は
陰性側にある。この repo の agent 定義4つはすべて description に自発選択の禁止を書いている
(`pdf-to-md` / `work-report` / `xlsx-router` / `researcher`)。陰性は隣接するが該当しない
依頼で構成する。

### 5.3 発火段 ── hook 形

先行実装が見つからなかったため、`scripts/hook_probe.py` を自作する。v1 の範囲は、
`harness/config/surfaces.toml` が当該面で宣言している event を実際に発生させ、hook が
起動したことと、宣言していない event では起動しないことを1回ずつ確かめるところまでとする。
hold-out つきの description 最適化は hook には適用しない(hook は description で発火しない)。

### 5.4 完了段と判定段

同梱物は発火率を測るが、目標に到達したかは測らない。ここは自作する。

`judge.py` は grok を使う。生成が Anthropic、判定が xAI で族が違う。**同族 judge が甘いと
いう主張は third-party の n=1 観測であり(§2.2)、断定はしない。** 別ベンダを選ぶ費用が
実質ゼロである(両方 subscription 認証)ため、根拠が弱くても採る、という判断である。

判定は `--output-format json --json-schema` で構造化して受ける。契約は:

- 入力は spec の成功条件と transcript のみ。成果物の本体は渡さない
- 出力は `{"reached": bool, "reason": str, "unmet": [str]}`
- JSON として解釈できない、拒否した、時間切れになった場合は hole として記録する。
  成功にも失敗にも数えない
- 成功条件のうち **1/3 を判定用 hold-out として分離**し、修復ループはこれを見ない。
  hold-out に触れる修復は禁止する

k は spec に書く値とし、既定 3 とする。**3/3 は「複数観測した」以上のことを証明しない。**
真の成功率 0.7 の成果物でも 3/3 は約 34% の確率で出る。記録には「k=3 で通った、真の成功率は
不明」と書く。

### 5.5 build 時の到達確認

検証の前に、成果物が実際に読み込まれていることを1回確認する。

| 面 | 確認 | 失敗の見え方 |
|---|---|---|
| Claude Code / `tools` | 起動すること | 解決ゼロなら起動拒否。気づける |
| Claude Code / `skills:` | 依存 skill を読まないと出せない**副作用**が出ること | 落ちても起動する |
| grok / `--agent <path>` | 成果物にしか無い語が応答に出ること | exit 0 で既定 agent が答える |

`skills:` の確認を語の一致で行わない。初稿は「依存 skill の中にしか無い語」を見るとしていたが、
根拠に挙げた `pdf-to-md` は agent 本体に `prepare.py` などの語を含むため、`skills:` が落ちても
その語が出る(§11-6)。skill 側の scripts を実行しないと得られない出力を確認対象とする。

### 5.6 記録と修復

`_dev/builds/<date>-<name>/runs.md` に発話・段・判定理由・合否を残す。transcript 本体は
scratchpad に置き、`runs.md` は判定理由と所在パスのみを持つ。scratchpad の位置は build 開始時に
決めて `runs.md` の先頭に書く。

`reference/builds.md` に1行追加する。日付・成果物名・形・発火合否・完了合否・`dict_used`。

修復は落ちた段からスロットを引き、spec を直す。成果物の本体を直接いじる経路は作らない。
修復は3周まで。3周して届かなければ止め、落ちた段と回数を添えて owner に返す。判定用
hold-out は修復ループの外に置く。

## 6. 言語

spec と `_dev/builds/` は日本語。`SKILL.md`、`reference/`、`scripts/` 内のプロンプトは英語
(global 規則: model-facing docs は英語)。同梱物は英語のまま無変更。

## 7. 宣言

```toml
[skills.agent-forge]
source = "skills/agent-forge"
# claude only: the skill drives grok as judge and as a build surface, and a grok
# session driving grok is not the shape this was designed for.
targets = ["claude"]
```

`seats` と `atelier` が同じ理由で `targets = ["claude"]` である。

## 8. v1 に入れないもの

- codex 面と opencode 面
- 同梱物の改変(§1.2)
- 棚Bの自動的な `established` 昇格
- ベクタ検索。`INDEX.md` と grep で足りる規模
- 成果物を別 harness へ移して動かす機構。対象5系にその実装は存在しない
- hook への description 最適化(hook は description で発火しない)

## 9. 名前

`agent-forge` を仮とする。既存 skill と description が衝突しないことを §3.1 の読み込みで
確認してから確定する。

## 10. 先行実装との関係

| | 実装 | この設計での扱い |
|---|---|---|
| 設計会話 | `obra/superpowers` 269,388★ | brainstorming をそのまま使う。複製しない |
| skill 生成と発火評価 | `anthropics/skills` skill-creator 167,089★ | 無変更で同梱する |
| 生きたドキュメント取得 | `upstash/context7` 60,453★ | 採らない。この repo の対象面は手元にあり、web 取得より現物確認が速い |
| skill 生成の第三者実装 | `FrancyJGLisboa/agent-skill-creator` 2,179★ | 採らない。一次実装が同じ範囲を埋めている |
| k 回反復 + 別モデル judge | `SolaceLabs/solace-agent-mesh` 4,955★ | 考え方のみ参照。実装は持ち込まない |
| agent 生成 | 該当なし | 最大 7★。ベンダは `/agents` ウィザードを一度作って撤去した(CHANGELOG:749) |

**agent 側に相当物が無いのは、agent の実体が frontmatter 6キーと短い本文であり、書く手間が
無いためである。** 難所は description を効かせることであり、それは skill と同一の機構なので、
同梱物の最適化ループが発火判定の差し替えだけで流用できる(§5.2)。

## 11. 初稿から直したもの

`/seats` の5席パネル(refuter=opus、assumption / external / backward / coldread=grok、
2026-08-09、117 findings、hole 0)が指摘し、一次で確認できたもの。

1. **反証条件の向きが逆だった。** 昇格は同じ失敗の3回再発でのみ起きるため、辞書が機能した
   場合に畳む条件になっていた。使われた回数(`dict_used`)を数える形に変更
2. **修復ループが採点基準そのものを編集できた。** 判定用 hold-out を分離(§5.4)。発火段は
   同梱物の train / hold-out 分割が同じ穴を塞ぐ
3. **本文書が自分の規則を破っていた。** n=1 の third-party 観測を断定形で書いていた(§5.4)
4. **`stale_after` の定義が矛盾していた。** 絶対日付と書きながら lint で加算していた(§2.1)
5. **TTL が事実の変化より遅かった。** `verify_locally` を導入し、手元で確かめられる面は
   TTL 内でもその場で確認する(§2.1)
6. **`skills:` の到達確認が判別しなかった。** 語の一致から副作用の観測へ変更(§5.5)
7. **反証条件の分母が監査不能だった。** build 回数がコミットされない `_dev/` にしか無かった。
   `reference/builds.md` を追加(§1)
8. **発火評価を自作しようとしていた。** 同梱に置き換え(§5.1)

実装中の review が指摘し、一次で確認できたもの(出典が上の panel とは別であるため分けて
書く)。

9. **`dict_used` を加算する行が存在しなかった。** `builds.md` は見出しだけで出荷され、行を
   作れと言う箇所がどこにも無く、`ledger.py` に既存行を書き換える関数も無い。分子が永久に
   0 になる。spec 合意時に行を追記する手順を §2.5 に追加(Task 7 review)
10. **`SKILL.md` 本文の相対パスに基準が無かった。** `scripts/lint.py reference` は package
    root からしか解決せず、`harness/config/surfaces.toml` はリポジトリ root にしか無いため、
    どのディレクトリに居ても片方が失敗する。基準を §3 冒頭に明記(Task 7 review)
11. **§2.6 が6件のままだった。** 実装は11件を出す。backlink が範囲の存在しか示さないと
    分かって5件足したのに、仕様側を直していなかった。§2.6 に追記(最終 review)
12. **`ledger.py` に到達経路が無かった。** `SKILL.md` は `builds.md` を名指すだけで
    `ledger.py` に触れず、反証条件を誰も実行できなかった。CLI を追加(最終 review)
