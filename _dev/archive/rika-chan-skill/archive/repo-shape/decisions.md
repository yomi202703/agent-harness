# repo-shape — decisions(append-only)

## 2026-07-10 — 外部照合: 本文変更なし・n=1 リスクの外部減衰を記録
- ネット実務知見との突合(owner 指示)。SKILL.md への変更なし ── 正準スキーマの骨格が外部実務の収束点と一致することを確認した: src/docs/運用物の分離(3-directory 規約)・「agent が自力で発見できないものだけ書く」(GitHub Blog: 2,500 repo の agents.md 実測)・生成 context より人手キュレーション優位(SIGPLAN/ETH 引用: LLM 生成 context ファイルは成功率-3%/推論コスト+20%)── gen/source firewall と「view ≠ truth」の設計と同型。
- 大規模 repo の階層 memory(root=global/module=local・Harness)は slot 配置に影響なし ── memory 層の中身は claude-md 管轄(nested CLAUDE.md の判断は claude-md 2026-07-10 追記が持つ)。
- 「正準名は n=1(あかつき)で provisional」という自留保は、上記の外部収束で骨格部分については減衰。名前の結晶化は引き続き初回実走行で行う。

## 2026-07-10 — judge-loop への前向き言及を scrub(owner 指示)
- skills-archive 凍結(afbd1c7)時は可逆性のため参照を温存したが、owner 指示で SKILL.md の前向き記述から judge-loop を除去(compose 行・description 尾部)。境界の意味は温存(判定固有層は base 外、等)。append-only 履歴は不変。台帳 = skills-archive/README.md 追記 2026-07-10。

## 2026-07-10 ── ivy 走行の採録(main が worker の scope 縛りを代筆)
- skill サブツリー型 repo(~/.claude/skills/*)では四役の正準 docs/ slot を課さず、repo 横断慣行(root TODO/STATUS + _dev/decisions・archive)を settle と認める ── 明文根拠が repo CLAUDE.md にあればそれが優先。
- 木が settle 済みでも claude-md 連鎖は退役機構への doc-drift(ivy では見本・watcher 参照の5点)を拾う実利がある ── 「移動ゼロ=連鎖不要」ではない。
