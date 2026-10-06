# `_dev/` は移動しました

2026-07-29 に `~/Projects/query-construction/` へ移しました。1.5G あり、その 1.4G は
再取得できる corpus(CLEF-TAR の clone と cs.IR の goldset)でした。

向こうにあるもの: 実験の一次出力、goldset、CLEF-TAR、2026-07 の walk の ledger、
subagent の brief と report、述語ビルダー、grok/claude のドライバ、
カタログと測定レポートの生成器。

この skill 本体(SKILL.md、reference/、scripts/)はここに残っています。harnessctl が
render して install する surface で、`~/.claude/skills/search-methods` はこの repo への
symlink だからです。移すと install が壊れます。

決定記録の原本も `docs/decisions/` に残っています。append-only の台帳で、他の unit との
間に relation record が張ってあるためです。向こうの `docs/decisions/` は読むための複製。
