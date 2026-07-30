# leak-check 硬化 (2026-07-30)

今日の実測で、台帳のどこにも無い穴が 5 件確定した。加えて既存の 15 件について、
原因分析 (grok W1) と反証 (grok R1) が「機構は 6 つ、うち 3 つは設計内で閉じられる」
という整理を返し、私と W1 の優先判断はどちらも一度覆っている。この doc は
その結果を実装順に落としたもの。

証拠は全部 scratchpad の `leak/` 配下 (w1-cause.out / r1.out / r2.out) と、
本文中に file:line で置く。数値と挙動は私が自分で走らせて確かめたものだけを書く。

```structure
┌ 確定した穴(新規・全部この日に実測)
│  ├ DENY が NFC/NFD を正規化しない ────────── 艦隊で最も当たる。日本語の顧客名が用途
│  ├ DENY が case を畳まない
│  ├ linked worktree で repo-scoped 宣言が消える ── 語入り blob が着地するのを再現
│  ├ SECRET が github_pat_ を見ない
│  └ HOMEPATH が JSON の \/Users\/ を見ない
│
├ 覆ったこと
│  ├ 私の worktree 修正案(dirname of common-dir) ── separate-git-dir で本体を指さない
│  ├ R1 の代替案(git worktree list)      ── 同レイアウトで object store を返す(私の実測)
│  ├ W1 の「文字クラスが最優先」          ── 艦隊の blast radius は DATAFILE 側(R1)
│  └ 「HOMEPATH 残渣は不可避」            ── passwd 行と閉じ tag は capture 問題で安い
│
└ 実装順
   │
   ├ Phase 0  4 検出器の A/B セルを作る
   │    └ 今ゼロ。既存 A/B は走査集合と宣言ファイルしか見ていない
   │       これ無しに検出器を触ると「直したつもり」が検出できない
   │
   ├ Phase 1  DENY の正規化と case
   │    └ load 側と scan 側の両方。片側だけだと宣言と本文で形が揃わない
   │
   ├ Phase 2  宣言ファイルを git common dir へ移す
   │    └ owner 裁定 2026-07-30。唯一どのレイアウトでも両 worktree から同一値を返した
   │       作業ツリーの外なので tracked になり得ず、error 種が1つ消える
   │       旧位置も読み続ける(移行)。linked worktree で旧位置しか無い時だけ error
   │
   ├ Phase 3  HOMEPATH の name 停止集合
   │    └ `:` `<` `>` を足す。passwd 行と閉じ tag が閉じ、shape には触らない
   │
   ├ Phase 4  SECRET の prefix 族と非引用代入
   │    └ github_pat_ / sk-proj- / .env 形
   │
   └ Phase 5  DATAFILE の中身
        ├ csv は安い
        └ 実在の漏洩は xlsx 側(lab_akatsuki 979a9a3 の顧客口座番号)で parser が要る
           規模が違うので Phase 5 の中でさらに割る
```

## 各 Phase の受け入れ

各 Phase は「その Phase が閉じる穴の A/B セルを同じ commit で足し、suite が緑のまま」で
終わる。セルは修正後の期待値で書くので、修正が入るまで足さない ── 赤い suite は
他の作業の gate に使えない。

Phase ごとに decisions unit を1本、`skills/leak-check/SKILL.md` の 既知の穴 を更新、
`docs/TODO.md` の該当項目を畳む。

## 代替と、そこへ倒す条件

- Phase 1 で正規化を入れると既存の denylist 語が二重に当たる可能性がある。
  実測して当たるようなら、正規化は照合時だけに掛け、宣言ファイルの綴りは触らない
  (arxiv/blind-sweep 側で採ったのと同じ形)。
- Phase 2 で旧位置の repo が壊れるなら、移行を「読むだけ・警告のみ」に落として
  error 化は次の走行へ回す。MSprimary が現に旧位置に置いているので、そこで一度実走する。
- Phase 5 の xlsx が重すぎるなら、csv だけ入れて xlsx は TODO に残す。
  R1 の blast radius 論は xlsx を指しているので、csv だけで閉じたと書かないこと。

## 触らないもの

HOMEPATH の path-shape 残渣 5 件のうち、marker 位置・glob・path 続き文字の 3 件は
設計どおりの fail-open / fail-closed であって未完了の作業ではない。`cd/home` 系だけは
R1 が未検証の判別子 (左 component を command 語彙に限る) を挙げているが、
allowlist は数え落とした語の分だけ黙って narrow になるので、この計画では取らない。
