# design: grill 動線の撤去(grill / grill-plan / orchestrate / yolo)

brainstorming: 2026-07-30、superpowers:brainstorming 経由。owner 発意。

## 目的(生まれる変化)

自前の設計・計画・実行の4 skill を撤去し、設計 intake と計画作成と委譲を superpowers に
一本化する。自前の規律を superpowers に上乗せしない。撤去後、この repo が持つ「作る前の
工程」は superpowers の skill そのものだけになる。

## 形

```structure
┌ 撤去前 ── 自前の4本
│  ├ 設計 intake   grill                ── 出力 _dev/grill/<topic>.md
│  ├ 計画          grill-plan           ── 出力 _dev/plan/<topic>.md
│  ├ 並列実行      orchestrate          ── 型付き agent 4体 + scripts 3本
│  └ 逐次実行      yolo                 ── permission mode
│
├─ 撤去後 ── superpowers を名指しで呼ぶ
│  ├ 設計 intake   superpowers:brainstorming            ── 出力 _dev/plan/<topic>-design.md
│  ├ 計画          superpowers:writing-plans            ── 出力 _dev/plan/<topic>-impl.md
│  ├ 並列実行      superpowers:subagent-driven-development
│  │               superpowers:dispatching-parallel-agents
│  └ 逐次実行      superpowers:executing-plans
│
└ 面の別
   ├ Claude   superpowers plugin あり  ── 上記がそのまま成立
   └ Codex    superpowers 無し         ── 設計工程を持たない状態を受け入れる
```

## 決まったこと(設計対話で settle 済み)

- 移植しない。grill-plan の分岐規則(phase ごとの代替案と選ぶ条件)も、grill の「そもそも
  作るべきか」の関門も、superpowers 側に持ち込まない。superpowers を素で使う。
- 内製もしない。撤去で参照先を失った skill には、手順を本文に書き足すのではなく
  superpowers の skill 名を書く。
- Codex 面は空にする。設計工程は Claude セッションでのみ行う。Codex は実行と調査に徹する。
- 設計文書と計画文書の置き場は `_dev/plan/`。`_dev/archive/superpowers/` には寄せない。既に定着して
  いる `<topic>-design.md` と `<topic>-impl.md` の対をそのまま使う。
- 型付き agent は `researcher` だけ残す。rika-chan の blind-sweep が名指しで配っているため。
- global CLAUDE.md の「Structure before prose」は独立規則として残す。撤去するのは grill という
  語であって、規則ではない。

## A. 消すもの

```structure
┌ skill 4本
│  ├ skills/grill/          ── SKILL.md 58行、reference/forge.md、_dev/
│  ├ skills/grill-plan/     ── SKILL.md 132行、_dev/TODO.md
│  ├ skills/orchestrate/    ── SKILL.md、scripts 3本、agents/openai.yaml、_dev/
│  └ skills/yolo/           ── SKILL.md、_dev/TODO.md
│
├─ registry.toml のエントリ4つ
│  └ ディレクトリと同時に消す ── 片方だけだと scripts/seams.py が
│                                未登録ディレクトリとして落とす
│
├─ 型付き agent 3体 × 2面
│  ├ harness/agents/claude/{implementer,reviewer,fixer}.md
│  └ harness/agents/codex/{implementer,reviewer,fixer}.toml
│
├─ 工程1つ
│  └ skills/rika-chan/reference/doc-sync.md の `## grill fold` 節と
│     forward orphan 判定のうち grill 由来の項 ── 入力になる _dev/grill/ が消えるため
│
└ 実行面の retire
   └ harnessctl install --replace の managed-set ledger 経由
      ├ ~/.claude/skills/ の symlink 4本
      ├ ~/.agents/skills/ の実体 4本
      └ ~/.claude/agents/ の symlink 3本
```

順序の拘束: skill ディレクトリを消す前に、C の ledger 退避を先に済ませる。`skills/grill/_dev/`
には 101行の decisions.md があり、先に消すと append-only の記録が消える。

## B. 書き換えるもの

呼び先を superpowers に差し替える:

```structure
┌ skills/arxiv/SKILL.md
│  ├ `/grill` → `/superpowers:brainstorming`
│  ├ settle した criterion を vault STATUS の `## criterion` に verbatim、は変更なし
│  └ triage.py は読み先が同じ節のままなので触らない
│
├─ skills/arxiv/reference/vault-schema.md
│  └ 「grilled criterion」「input to the next grill」の3箇所
│
├─ skills/logic/SKILL.md ── 5箇所
│  └ 入口と戻り先を superpowers:brainstorming / superpowers:writing-plans の名指しに
│
└ skills/rika-chan/SKILL.md
   └ description の「それは grill / orchestrate / yolo」を superpowers の該当名に
```

語を落とすだけ:

- `harness/global/reference/maintenance-dispatch.md` の grill fold の記述。
- `harness/global/CLAUDE.md` 21行目の「grill trees」。
- `harness/global/CLAUDE.md` 41・66行目と `harness/global/reference/ascii-structure.md` の
  3・111行目は、例示に出てくる「grill question set」という語だけを「設計文書の問い」に
  言い換える。規則そのものは残す。
- `harness/generated/AGENTS.md` は生成物なので render で追従する。

## C. 残す・凍結するもの

```structure
┌ 触らない
│  ├ _dev/archive/grill/ の15本
│  └ 他7 repo の _dev/grill 系
│     └ mr-derivation / personal-recommender / TDF / ivy /
│        lab_akatsuki_pipeline / MSprimary / mm-full-ft
│
├─ 凍結して移す
│  ├ 進行中の問い木4本 → _dev/archive/grill/
│  │  ├ ai-tone-gate.md
│  │  ├ grill-intake-premise-verify.md
│  │  ├ screenshot-shelf.md
│  │  └ repo-knowledge-layer.md ── Q1からQ4 が未回答のまま凍結する
│  │                               続きは brainstorming で立て直し、この木は引き継がない
│  │
│  └ 消す4 skill の skill-local ledger → _dev/archive/skill-retirement-2026-07/
│     ├ skills/grill/_dev/         ── decisions.md 101行、STATUS、TODO、archive 3本、plan 1本
│     ├ skills/grill-plan/_dev/TODO.md
│     ├ skills/orchestrate/_dev/   ── decisions.md、plan/reshape.md、archive/grill/reshape.md
│     └ skills/yolo/_dev/TODO.md
│     (zeitgeist 退役の前例と同じ形)
│
└ そのまま残る
   ├ _dev/plan/ ── 今後の design / impl 文書の置き場
   └ researcher agent(claude 版と codex 版)
```

## D. TODO と記録

`docs/TODO.md` の該当6項目:

- won't do として削除し、理由を decisions に記録する: 37(orchestrate 契約の実走確認)、
  38(grill-line の plugin export)、65(grill intake premise-verify)、66 と 72
  (どちらも「owner opens the grill」を trigger にしている Deferred 項)。
- 項目は残し、orchestrate と yolo に触れる部分だけ書き換える: 46(review verdict の artifact
  化。`skills/orchestrate/SKILL.md:86` と `~/.claude/agents/reviewer.md` を根拠に引いているので、
  両方消えた後の言い回しにする)、58(openclaw triage。未決15件のうち yolo admissibility
  envelope は対象が消えるので、その1件だけ落とす)。

decisions unit を1本、`docs/decisions/units/d-ah-20260730-024.md`(発行時に採番を再確認):

- `unknown-then`: superpowers が実運用でこの repo の設計工程に足りるかは未検証。撤去の判断は
  使用実績と重複の解消であって、後継の性能測定ではない。
- `retrigger`: superpowers の intake か dispatch が実運用で足りないと分かった時。その場合の
  復旧は grill の復活ではなく、brainstorming 相当の新規 skill を作る側で行う。

`docs/STATUS.md` の grill 線の段落と orchestrate の段落を現況に書き換える。

## E. 検証

- `python3 scripts/check_decision_records.py`
- `python3 scripts/seams.py` ── registry と filesystem の突合
- `python3 scripts/check_ascii_width.py` ── この文書と書き換えた doc の fence 幅
- `skillctl validate`
- `python3 -m unittest discover -s tests`
- `harnessctl audit` が exit 0
- `harnessctl install --replace` の後、`~/.claude/skills/` と `~/.agents/skills/` から4本、
  `~/.claude/agents/` から3本が実際に消えていることを実物で確認する。ledger の出力ではなく
  ファイルシステムを見る。

## 名指しした退行(受け入れる)

削除の判断は owner が下したもので、以下は「気づかなかった」ではなく「承知の上で失う」もの
として記録する。

- structural leaf の拘束。orchestrate の worker は Agent tool を持たない構造で再委譲が塞がれて
  いた。folke/zaly harvest からの実測採用(decisions/2026-07-19-folke-zaly-adoptions)。
  superpowers の dispatch は general-purpose を配るので、この塞ぎは prompt 上の指示に落ちる。
- 分岐を持つ計画。writing-plans は phase ごとの代替案と選択条件を持たないので、現実が計画と
  ずれた時点で止まる計画を出す、という実測記録が STATUS にある。grill-plan はそこを必須に
  していた。
- 「そもそも作るべきか」の関門。brainstorming は YAGNI と分解を持つが、中止を明示する関門は
  持たない。
- Codex 面の設計工程。superpowers が届かないため、Codex セッションは intake も計画作成も
  持たない状態になる。

## 積み残し(この設計では決めない)

- `_dev/plan/` に superpowers の出力を落とすための指定は、呼ぶ側が毎回言う。CLAUDE.md に
  既定の置き場として書くかどうかは、実際に何度か回して面倒だと分かってから決める。
