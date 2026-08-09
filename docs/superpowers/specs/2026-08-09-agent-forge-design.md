# agent-forge 設計 ── agent を作る agent

`skills/agent-forge` を新設する。owner と設計会話を行い、spec を1枚出し、その spec 通りに
成果物(skill / agent / hook)を構築し、e2e を k 回回して合格を記録するところまでを1つの
skill が担う。

## 中央の主張

この文書が立つか倒れるかは、次の1文にかかる。

> agent 構築の再現性を落としているのは、書く手間ではなく、毎回ゼロから調べ直している
> runtime の事実と、動くことを確かめる手段の欠如である。会話の型と辞書と pass^k を
> 1つの skill に同居させれば、作るほど次が安くなる。

反証条件を先に書く。build を5体越えても `reference/patterns/` のエントリが `observed`
(n=1〜2)から1つも `established` に上がらないなら、経験の棚は蓄積しておらず、filing back
は純粋な間接費である。その場合 v2 は棚A(外の事実)と pass^k だけを残して棚Bを畳む。

## 何がこれを要求したか

owner は agent を作るたびに似たプロンプトを手で書き直している。書き直しの中身は3つに
分かれる。

1. 毎回同じことを訊いている(目的・停止条件・権限)。型がないので抜ける。
2. 毎回 runtime を調べ直している。Claude Code の subagent 深さは 2026-07-24 に 1→3、
   spawn 上限は 2026-08-07 に撤廃された。3週間で2回変わる事実を記憶で扱えない。
3. 作った後に動くことを確かめていない。呼べば動くことは確かめられるが、呼ばずに動くか、
   呼ばれるべきでない時に黙っているかは確かめていない。

この3つは同じ穴である。会話が spec を出さないと、下流に検査対象が存在しない。

## 0. 用語

会話中に3つの意味が混ざるため、この文書では次の語で固定する。

| 語 | 指すもの |
|---|---|
| 構築 skill | 本設計が作る `skills/agent-forge` そのもの |
| 成果物 | それが作り出すもの。skill / agent / hook のいずれか |
| 依存 skill | 成果物が `skills:` frontmatter で preload する skill |

## 1. 形 ── skill 1つ、その中に scripts と reference

```
skills/agent-forge/
├─ SKILL.md
├─ reference/
│  ├─ INDEX.md
│  ├─ runtimes/          棚A: 外から取ってきた事実
│  ├─ patterns/          棚B: 自分の build から出た観測
│  └─ raw/               不変。蒸留元
├─ scripts/
│  ├─ e2e.py             k 回の実行と記録
│  ├─ judge.py           grok への構造化判定
│  ├─ lint.py            辞書の健診
│  └─ refresh.py         棚A の再取得
└─ _dev/builds/<date>-<name>/
   └─ runs.md            protected runtime state。コミットしない
```

spec は `docs/superpowers/specs/YYYY-MM-DD-<topic>-design.md` に置く。brainstorming の既定
経路であり、skill の中に複製しない。run 記録は `_dev/` に置く
(`registry.toml:2` の `protected_runtime_paths`)。skill パッケージは install 面へ
symlink で配られるため、ここに run 記録を置くと `~/.claude/skills/` に runtime state が
流れ込む。

別リポジトリを立てない。独立した driver を書かない。理由は、driver に期待していた仕事の
大半を Claude Code 本体が 2026-07 に取り込んだためである ── 並列 subagent 既定 20
(2.1.217, 2026-07-21)、深さ既定 3(2.1.219, 2026-07-24)、per-agent の `tools` 解決と
ゼロ件時の起動拒否(2.1.208+)。残る自前実装の必要は pass^k の決定的反復とその記録だけで、
これは skill 内の `scripts/` に収まる。

同型の前例が repo 内に2つある。`skills/seats`(`scripts/dispatch.py` で N ワーカーを起動)と
`skills/ai-wiki`(SKILL.md + 25 モジュールの `scripts/` + `scripts/prompts/` 13枚 +
`reference/` 7枚 + テスト15ファイル)。後者は本設計と同じ形をすでに一度作り切った実例である。

### 1.1 対象面

v1 の対象面は Claude Code と grok に限る。codex と opencode は対象外。

skill は追加費用がない。grok は `.claude/skills/` を既定で走査する
(`~/.grok/docs/user-guide/08-skills.md:35`)。agent は費用がある。grok の agent 定義は
`.grok/agents/` と `~/.grok/agents/` のみを見る(`16-subagents.md:17`)ため、frontmatter を
翻訳して複製する必要があり、さらに `--agent <path>` が解決に失敗しても exit 0 で既定 agent が
応答するため、翻訳後の読み込み確認を検査として持つ必要がある。

## 2. 辞書 ── reference/

構築 skill の中のディレクトリであり、独立した skill にはしない。frontmatter も description も
持たないため、発火競争に参加しない。

昇格条件を先に書く。構築 skill 以外の消費者が実際に現れたとき、`SKILL.md` を1枚足して
skill に昇格させる。消費者が1つのうちは昇格させない。

### 2.1 棚A `runtimes/` ── 外の事実

frontmatter:

```yaml
last_verified: 2026-08-09
stale_after: 2026-09-09      # 相対 TTL ではなく絶対日付
status: current              # current | stale | superseded
provenance: local-primary    # local-primary | vendor-doc | third-party
sources:
  - path: reference/raw/lanes/t2.md
    lines: "88-104"
```

`provenance` が `third-party` のエントリは判断に使えない。背景として読むだけとする。
`local-primary`(この機械上の実ファイルを実見)と `vendor-doc`(一次ドキュメント)の2つが
判断可能である。

蒸留エントリは必ず `reference/raw/` への行番号つき backlink を持つ。主張が疑われたときに
戻る先を保つため。

使わない runtime も薄く置く。置かないと「使わない」と日付つきで言えないためである。
初期エントリ:

| 使う | claude-code, grok |
|---|---|
| 使わない(薄く) | pi, maf-harness, nooa, openhands, claude-agent-sdk, langgraph, adk, openai-agents-sdk, crewai, mastra |

### 2.2 棚B `patterns/` ── 自分の観測

日付では腐らない。腐らせるのは runtime 側の変化であるため、frontmatter に
`invalidated_by:` を持ち、棚Aの事実を名指しする。

```yaml
status: observed             # observed (n=1..2) | established (n>=3)
n: 2
invalidated_by:
  - runtimes/claude-code.md#spawn-cap
```

`observed` の pattern は助言として断定しない。提示するときは「n件のみ観測」を添える。
`established` は断定してよい。この閾値は `CLAUDE.md` の「Do not report a number you
measured once」を辞書側で機械化したものである。

初期エントリは今日の作業から実際に出たものだけを入れる。すべて `observed` から始まる。

| pattern | n |
|---|---|
| description 衝突による誤発火 | 1 |
| judge の同族バイアス(同族は 10〜25% 甘い) | 1 |
| N件完了指定の Goodhart(水増し回答が 91.3% で選ばれる) | 1 |
| `--agent <path>` の silent fallback | 1 |
| 面をまたぐ翻訳で frontmatter が1つ落ちる | 2 |
| 委譲レポートの水増し(t5 の Pi 記述) | 1 |
| grok plain 出力の NEL 行終端 | 1 |

### 2.3 raw/

今日のレーン出力(約250KB)を `reference/raw/lanes/t1.md … t6.md` として固定する。clone した
Pi と NOOA は commit hash と実見したファイルパスを `reference/raw/sources.md` に記録する。
raw は不変とし、LLM は読むが書き換えない。

raw はコミットされる source であるため `leak-check` を通す。内容は公開された X 投稿と
GitHub リポジトリの調査結果であり、transcript や private dataset には当たらない。約250KB を
skill パッケージに同梱することになるが、install 面へは symlink で配られるため複製費用は
生じない。

### 2.4 filing back

発火点は build の終わり、pass^k を回し切った直後の1箇所のみ。そこで最大2つ書く。

- 外の事実を知った、または覆したなら棚A
- 詰まって直したなら棚Bに instance を1行 append し、`n` を加算

他の場所からは書かない。常時書き込みは organized, persistent mistakes の入口である。

### 2.5 lint.py が見るもの

1. `last_verified + stale_after` の超過
2. 同じ runtime の同じ項目に食い違う値(矛盾)
3. backlink 切れ
4. どの蒸留エントリからも引かれていない raw
5. `invalidated_by` の指す事実が変わった pattern

Karpathy の LLM Wiki(gist, 2026-04-04)の Lint との差は 2・3・5 である。選定を誤らせる
種類だけを見る。

### 2.6 read-before-select

形を提案する直前に `INDEX.md` を読み、該当エントリに当たる。読まずに形を提案しない。
該当が無いときは黙って進まず、「この点は辞書に無い、未検証」と会話中に明示する。
辞書が空でも壊れないことを v1 の保証範囲とする。

## 3. 会話

`superpowers:brainstorming` の経路を複製しない。brainstorming の終端は writing-plans で、
本設計が必要とする受け渡しとちょうど一致する。

```
brainstorming → spec → writing-plans → plan → build → e2e → pass^k
                                        ↑
                            ここまでは superpowers の既存経路
```

構築 skill が足すのは2つ。会話に入れる中身(§3.1〜3.5)と、plan の後ろ(§4〜5)。

### 3.1 文脈探索を repo まで広げる

既存の skill と agent の description を全て読んでから、新しい description を書く。
description 衝突を e2e の陰性試験まで持ち越さず、設計時に潰すため。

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

7 と 8 は条件付きである。該当しないものを訊かないこと自体が設計に含まれる。埋めさせる
ための質問は嘘の答えを生む。

4a と 4b を分けるのは効き方が逆であるため。`tools` は解決結果ゼロで起動拒否となり
fail-closed であるのに対し、`skills` は落ちても起動するため fail-open である。
`~/.claude/agents/pdf-to-md.md` は `skills: pdf-to-md` を前提に手順を意図的に持たず、
本体1行目に「このファイルは skill を複写しない」と書いている。このフィールドが落ちると、
agent は起動し応答し、手順だけを失う。

grok 側で依存 skill を固定できるかは未確認である。`16-subagents.md:18` は agent が制御する
ものとして skills を挙げるが、`skills:` という frontmatter キーは
`~/.grok/docs/user-guide/` と `~/.grok/bundled/agents/` のどちらにも実在しない(検索0件)。
v1 は移送を試みて検査し、通らなければ「grok 面では依存 skill を持てない」と spec に書いて
落とす。移送成功として黙って扱わない。

### 3.4 house rules は訊かない

四役 doc、ai-tone、leak-check、単一 installer、日本語。これらは repo の規則であり、repo を
読めば分かるため自動適用する。訊くのは repo から読めないものだけとする。

### 3.5 形は2〜3案で出す

判定表を返さない。表は trade-off を隠す。「skill は頼まなくても起きる」は利点であり同時に
誤発火の面でもあり、どちらを取るかは案件ごとに違う。

第一の軸は誰が引くかである。

| 引き方 | 形 |
|---|---|
| 頼まなくても起きてほしい | skill(description で自動発火。`/name` で明示も可) |
| 名指しした時だけ起きてほしい | agent(main が配る。明示のみ) |
| 事象で起きてほしい | hook(`harness/config/surfaces.toml` の event と突き合わせる) |

能力の軸(grok でも動かすか / 隔離文脈が要るか / 常時か)は後段の絞り込みに回す。能力が
合っていても引かれなければ動かないため、順序をこの向きに固定する。

### 3.6 未分類の発言

どのスロットにも入らない発言は `unslotted:` として spec に逐語で残す。同種が3回出たら
スロット追加を提案する。閾値は棚Bの `established` と揃える。

### 3.7 件数指定の訊き返し

「N件」で答えが返ったら1回だけ訊き返す。件数は停止条件であって完了条件ではない。

## 4. spec と自己レビュー

会話の出力は spec 1枚である。下流(build・e2e・judge)がこれを読む。judge には spec の成功
条件だけを渡すため、spec の曖昧さはそのまま採点の甘さに変換される。

brainstorming の自己レビュー4項目(空欄・矛盾・範囲・多義)に、agent 特有の検査を重ねる。

1. 成功条件が、成果物の本体を見ずに判定できる形になっているか
2. description に否定条件が書かれているか
3. `tools` が解決してゼロにならないか
4. `skills:` を宣言したなら、それが効いていることの検証手段があるか

## 5. e2e と pass^k

1回の定義は、素の1セッションに人間が自然に打つ1発話を投げ、成果物が起動し、目標に到達する
まで、とする。

### 5.1 3段

| 段 | 見るもの | 落ちたら直す場所 |
|---|---|---|
| 発火 | その発話で起動したか | description(スロット2) |
| 完了 | 目標に到達したか | 本体・停止条件(スロット3) |
| 判定 | 到達したと第三者が認めるか | 成功条件(スロット6) |

### 5.2 陽性と陰性

形によって重心が違う。

成果物が agent の場合、owner が名指しし main が配る運用であるため、陽性(名指し)は通って
当たり前である。情報量は陰性側にある ── 隣接するが該当しない依頼を m 本投げ、配られない
ことを確認する。この repo の agent 定義4つはすべて description に自発選択の禁止を書いて
おり(`pdf-to-md` / `work-report` / `xlsx-router` / `researcher`)、陰性条件はそのために
存在する。

成果物が skill の場合、陽性は自動発火の試験になる。呼べば動くことを e2e と呼ばない。

陰性の誤発火は「動かない」より高くつくため、どちらの形でも陰性は必須とする。m = 3 を既定と
し、隣接するが該当しない依頼を3本用意する。3本とも配られない、または発火しないことを要求
する。1本でも発火したら不合格とし、description の否定条件へ戻す。

### 5.2.1 build 時の到達確認

e2e の前に、成果物が実際に読み込まれていることを1回確認する。

| 面 | 確認 | 失敗の見え方 |
|---|---|---|
| Claude Code / `tools` | 起動すること | 解決ゼロなら起動拒否。気づける |
| Claude Code / `skills:` | 依存 skill の中にしか無い語が transcript に出ること | 落ちても起動する |
| grok / `--agent <path>` | 成果物にしか無い語が応答に出ること | exit 0 で既定 agent が答える |

いずれも fail-open 側は出力に現れないため、語の出現を明示的に見る。

### 5.3 k と judge

k = 3 を既定とする。棚Bの `established` と同じ閾値を使う。pass^k であるため 3/3 を要求し、
2/3 は不合格とする。

k 回は同じ発話の反復にしない。同じ目標の異なる自然な言い回しを3本とする。同一文字列の
反復は description の頑健性を測らない。

judge は grok とする。生成が Anthropic、判定が xAI で族が違うため、同族 judge の甘さを
追加費用なしで回避できる(両方 subscription 認証)。判定は
`--output-format json --json-schema` で構造化して受ける。

judge に渡すのは spec の成功条件と transcript のみとする。成果物の本体は渡さない。本体を
見せると「よく書けているから通す」が混ざる。

### 5.4 記録

`_dev/builds/<date>-<name>/runs.md` に、1回ごとに発話・段・判定理由・pass/fail・k を残す。
`_dev/` は protected かつ ignored であるため、記録はコミットされずディスク上に残る。
transcript 本体はここにも置かず scratchpad に置き、`runs.md` は判定理由と所在パスのみを
持つ(`CLAUDE.md`: transcripts とランタイム状態をコミットしない)。

蒸留された pattern は `reference/patterns/` に入りコミットされる。記録は状態、pattern は
source である、という分割をこの2箇所の差で表す。

### 5.5 修復

3/3 に届かなければ、落ちた段からスロットを引き、spec を直す。成果物の本体を直接いじる経路は
作らない。修復は3周まで。3周して届かなければ止め、落ちた段と回数を添えて owner に返す。

### 5.6 k=3 が証明しないこと

3/3 は「複数観測した」以上のことを証明しない。真の成功率 0.7 の成果物でも 3/3 は約 34% の
確率で出る。k は spec に書く値とし、既定 3、重要なものは上げる。記録には「3回通った」ではなく
「k=3 で通った、真の成功率は不明」と書く。

## 6. 言語

spec と `builds/` は日本語。`SKILL.md`、`reference/`、`scripts/` 内のプロンプトは英語
(global 規則: model-facing docs は英語)。

## 7. 宣言

`registry.toml` に1ブロック追加する。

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
- 棚Bの自動的な `established` 昇格(n の加算は filing back でのみ行う)
- ベクタ検索。`INDEX.md` と grep で足りる規模(runtime 10〜15件)
- Obsidian、graph view、Marp、画像。読み手が agent であるため不要
- 成果物を別 harness へ移して動かす機構。対象5系にその実装は存在しない

## 9. 名前

`agent-forge` を仮とする。既存 skill(`ai-wiki` / `atelier` / `seats` / `rika-chan` /
`recall` / `leak-check` / `git-init` / `chatgpt-web` / `pdf-to-md` / `work-report` /
`xlsx-router`)と description が衝突しないことを、§3.1 の全読で確認してから確定する。
