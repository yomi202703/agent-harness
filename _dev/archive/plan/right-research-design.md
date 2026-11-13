# right-research: research skill の前面 router (design)

日付: 2026-07-23
状態: v1 実装済み → v2 (完全統合) 承認・実装済み。v2 は末尾の節。

```structure
発火 ── §入口
├─ 曖昧 want (「調べて」「探して」「最近どう」) → router 起動
└─ skill 名指し → router 沈黙 (急行線)
inventory 構築 ── §判定材料
├─ 動的: installed skills の frontmatter description を読む
└─ 静的: 非 skill 経路 = WebSearch の 1 行のみ
振分け提示 → OK 待ち ── §確認の形
├─ 迷い → 候補 2 つ並記
└─ 複合 want → 順序つき組合せ案を 1 回で提示
発火実行 ── §確認の形 (OK 後に Skill tool / WebSearch)
保守 ── §保守とテスト: 静的行のみ。skill 増減は無修正
```

## 背景と痛み

情報系 skill が増えた (arxiv / gh-seek / gh-pulse / hn-pulse / hf / catchup ...)。owner の痛みは
「名前を覚えていたくない」── どれに頼むかを毎回思い出す負荷そのもの。振分け知識は各 skill の
description の trigger / anti-trigger に既に散在しており、これを一元的に使う入口が無い。

owner 裁定 (この設計の拘束条件):

- 守備範囲: 情報系全部。「何かを知りたい」の入口すべて。
- 曖昧性処理: 必ず確認。毎回振分け案を提示し、OK が出るまで発火しない。
- 非 skill 経路: WebSearch のみ。recall は別物 (router の守備範囲外)。deep-strict は完全削除。
- 名前: right-research。

## 入口

- skill 名 `right-research`。主経路は名前でなく自然発火: description に source 名を含まない
  情報 want の trigger を広く張る (「調べて」「探して」「これ何」「最近何が話題」「〜の動向」)。
- owner が skill を名指しした時 (`/arxiv`、「gh-seek で」) は router は一切介在しない。
  急行線は現状のまま。

## 判定材料

- 動的側: 起動時に `~/.claude/skills/*/SKILL.md` の frontmatter description を一括取得。
  routing 表の実体は description 群そのもの。skill が増減しても router は無修正。
- 静的側: SKILL.md 本文に 1 行だけ ── 特定の一問一答は WebSearch。ここだけが保守対象。
- 情報系でない skill (保守系・変換系など) は候補に載せない。判定は「何かを知りたい」への
  回答になるかで行い、router の SKILL.md に除外の基準を 1 行で書く。

## 確認の形 (必ず確認)

提示は毎回この 1 ブロック:

> 振分け案: arxiv ── 論文の網羅が本命のため。返るもの: triage 済み recs + report。所要 ~20 分。
> これでいい? (別案: gh-seek ── 実装 repo が欲しいなら)

- 迷ったら別案を 1 行添える。迷わなくても OK が出るまで発火しない。
- 複合 want (「X の論文も repo も」) は「arxiv → gh-seek の順で 2 本」のような組合せ案を
  まとめて 1 回提示し、OK 1 回で通しで実行する。

## エラーと境界

- description 読取に失敗した skill は候補から欠けるだけで router は落ちない
  (欠けた旨を 1 行添える)。
- どれにも当たらない want は「該当 skill なし、WebSearch で行くか?」と正直に返す。
  無理に当てはめない。

## 保守とテスト

- scripts なし、state なし、instruction-only の SKILL.md 1 枚。pytest 対象なし。
  検収は実走: 数回の振分けが「提示 → OK → 発火」の形を守ることを確認する。
- 誤振分けの恒久修正は当該 skill の description 側で行う。router に個別ルールを溜めない
  (溜めた瞬間に手書き決定表 (却下した案 B) に退化するため)。

## v2: 完全統合 (2026-07-23、v1 検収直後の owner 裁定)

owner 裁定: 「searchは毎回 /right-research で呼びます。なのでskillを全部完全統合してほしい。
コンテキストに全部のskillのdescが乗るのでそれが冗長すぎる。どれがどれだか覚えきれないので
nameonlyも微妙」。v1 からの変更 4 点:

- 入口: 自然発火を廃止し /right-research の名指し一本。description も短縮。
- 統合対象: 情報系 5 skill (arxiv / gh-seek / gh-pulse / hn-pulse / hf) を runtime から
  uninstall。registry は targets = [] で「source は在るが surface に出さない」を表現。
  repo の実体・scripts・tests・ledger・launchd fetch job は無傷。
  (cn-search は設計時 6 つ目だったが、同日並走 session の退役 22e56d3 で対象外に)
- inventory: ~/.claude/skills でなく、right-research 自身の realpath から repo skills/ を
  辿って sibling SKILL.md frontmatter を読む。zero-edit 原則は維持。
- dispatch: OK 後は Skill tool でなく対象 SKILL.md を Read してその場で実行。router 内の
  急行線として、owner が統合 skill を名指しした場合 (「arxiv で」) は名指し自体を確認と
  みなし提案を省略して直行。
- 不変: 必ず確認 (曖昧 want)、WebSearch 静的 1 行、誤振分けは対象 skill の description 側で
  直す、recall 対象外。

## 却下した代替案

- 案 B (手書き routing 決定表): 判定は crisp だが skill 追加のたびに表が drift する。
  rika-chan に同期検査を足す前提が要り、保守が重い。
- 案 C (global CLAUDE.md に routing 節): 「必ず確認」の gate を規約として置く場所が弱く、
  global が肥る。owner 裁定と相性が悪い。
