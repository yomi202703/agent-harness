# grill: tabby 系を agent-harness に統合できるか

入力の要望: 「tabby 系2つ(tabby-claude-status プラグイン repo と tabby-claude-hook スクリプト)を agent-harness に統合したい。これも公開しないと意味ない」。

## 決まったこと(コードで確認した事実)

- 統合できるか、は yes。技術的な障害は無い。争点は「どこまで・どういう形で」だけ。
- グロー機能の本体は monorepo の root パッケージ `tabby-ivymee-claude-status`(`src/index.ts` が `~/.tabby-claude-state` を読む唯一の場所)。
- 同 repo の他4プラグイン(`tabby-ai-assistant` / `tabby-ime-fix` / `tabby-scroll-fix` / `tabby-ssh-button-bar`)は Claude harness と無関係な独立プラグイン。
- `tabby-claude-hook`($HOME/.local/bin)は状態ファイルを書くだけの zsh フック。今 live(settings.json L103/123/143 に登録・Tabby 稼働・このセッションが Tabby ペイン内)。どの repo にも入っておらず所有者不在 ── 統合の一番の動機はここ。
- repo サイズ 173M の大半は再生成可能な node_modules(54M+57M+57M)。追跡すべき生ソースは数 MB。
- agent-harness は Python + markdown 構成。`harnessctl.py`/`skillctl.py` は node/npm/webpack を一切知らない。
- transplant skill(agent-harness 内)は `~/Projects/tabby-claude-status` を丸ごと tar する前提。統合したら capture/restore の参照先が変わる。

## 関門: これは何を生むか

目に見える変化: agent-harness を clone した先が、Tabby グローのフック登録・フック本体・プラグインソースを1つの repo で全部持てる(今は3箇所にバラけ、うち1つは誰の repo にも無い)。相互依存が解ける。
一番あやうい前提: 「公開」の対象と意味(Q1)。ここで scope 全体が決まるので、根に置く。

## 決着(2026-07-17 人の判断)

- Q1 公開の意味 = 両方 (c)。private のまま単一 repo に寄せて相互依存を解消しつつ、secret 走査ゲートを1枚足して将来 public に踏める土台まで作る。公開に耐える形(secret ゼロ)が受け入れ基準に入る。
- Q2 スコープ = monorepo 丸ごと (ii)。5プラグイン全部を agent-harness へ移し、tabby-claude-status repo は畳む。自作 Tabby プラグインを1箇所に集める意図。
- Q3 ビルドの面倒 = ソース同梱のみ(main 決定)。harnessctl は node/npm を持ち込まない。既存 hooks.toml レーンが hook 登録を持つのは今と同じ、プラグイン本体はソース保管 + 配置は transplant 経路のまま。理由: harness の secret-free・冪等・transactional 設計に OS 別 node build を載せる整合コストに見合う便益が無い。
- Q4 履歴 = flat copy + sources.md 1行(main 決定)。subtree は tabby-claude-status の全 git 履歴を「将来 public にする repo」へ持ち込む = secret 露出面が増える(履歴は代表的な漏洩経路)。現ツリーだけ import して1回 secret 走査を通す方が安全。元 repo は履歴の凍結先として残す。
- 配置先 = `packages/tabby-claude-status/`(既存 `packages/personal-ops-skill/` の規約に合わせる。monorepo の identity を保つ)。node_modules と dist は agent-harness の .gitignore に追加して追跡外にする(173M の実体はここ)。
- hook 本体の置き場 = agent-harness を source of truth にしつつ、install が `$HOME/.local/bin/tabby-claude-hook` へ配置(settings.json の既存登録先パスは不変 = live グローを落とさない)。

## 触ってはいけない線(計画で必ず守る)

- 今 live のグローを落とさない。settings.json の3登録と `~/.tabby-claude-state` 書き込みは統合中も生かしたまま切り替える(hook 本体の移動時に登録先パスの整合を先に取る)。
- transplant の capture/restore を壊したまま放置しない(参照先パス更新を同じ変更に含める)。
- 公開を選ぶ((a)/(c))なら、統合物に secret 走査を1枚通してから。
