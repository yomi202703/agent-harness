# rika-chan 対象解決 実装計画

目的: `~`(ホーム)を起点にしたまま `/rika-chan @<path>` で対象を渡せるようにし、ホームで走らせても git-init に転ばないようにする。

方式: SKILL.md step 0 の頭に「対象の解決」1節を足し、渡された path を symlink 解決 → 所有 repo 特定 → 観測の中心(subtree)と検索半径(repo 全体)を分けて定義する。step 1 の git-init 節に「project repo と判断できない所では走らせない」安全弁を付ける。reference 側は blind-sweep の target と ripple-check の change surface の2箇所だけを追従させ、掃除3パスと doc-sync は「step 0 の scope」を継承するので触らない。

## Global Constraints

- step 番号は変えない。SKILL.md は 0 / 0.5 / 1 から 10 の既存番号を保ち、新しい規則は step 0 の中に節として入れる(reference 各所が「step 0 の scope」「step 1 の前」と番号で指しているため)。
- 言語: SKILL.md と MEMORY.md は既存が日本語なので日本語で足す。`reference/*.md` は既存が英語なので英語で足す。既存文の一括翻訳はしない(Language policy は forward-only)。
- 出力体裁: `**` 太字を使わない。em-dash(—)を使わない(節の区切りは `──`)。指示 doc に日付・実測値・出自を書かない(それは decisions へ)。
- 編集元は canonical の `~/harness/agent-harness/skills/rika-chan/`。runtime の `~/.claude/skills/rika-chan` は symlink なので開いて書かない。
- 触らない: `scripts/blind_sweep.py` ほか primitive の契約、leak-check・git-init・windows-share の各 skill 本体、掃除3パス(ripple-check の1節を除く)と doc-sync の判定内容。
- commit する前に `git -C ~/harness/agent-harness log -3 --format='%h %ad %s' --date=format:'%H:%M:%S'` で並走 session の生死を見る。数十秒間隔の commit が並ぶなら自分が触った path だけを `git add` する(`git add -A` は相手の WIP を掴む)。
- commit の前に `sh ~/harness/agent-harness/skills/leak-check/leak_scan.sh --staged` を通す。hit があれば片づけてから commit する。

## Phase 1: SKILL.md に対象の解決を入れる

対象:
- modify: `~/harness/agent-harness/skills/rika-chan/SKILL.md`(step 0 の冒頭に「対象の解決」節を新設、step 1 の git-init 句を条件つきに)

Interfaces:
- Consumes: 問い木 `_dev/archive/grill/scope-resolution.md` の「決まったこと」節(渡し方・走行の範囲)
- Produces: 以後の全 phase が参照する2つの語 ── `観測の中心`(渡された subtree。掃除3パスと doc-sync が読む対象)と `検索半径`(所有 repo 全体。参照追従の grep と四役台帳の照合が見る範囲)。この2語をこの節で定義し、以後の doc は定義せず使うだけにする。

書く内容(step 0 の冒頭・共有探索の前に置く):
- 引数に path が来たら `python3 -c "import os,sys;print(os.path.realpath(os.path.expanduser(sys.argv[1])))" <path>` で `~` 展開と symlink 解決をまとめて行い、実体 path を得る。runtime の skill path は canonical への symlink なので、解決前の path で所有 repo を探すと別 repo に着く。
- 実体 path から `git -C <実体path> rev-parse --show-toplevel` で所有 repo を決める。以後 git を打つ時は必ず `-C <所有repo>` を付ける(CWD がホームでも動くため)。
- 解決した実体 path が repo root なら従来どおりの総合走行。repo の一部なら、観測の中心をその subtree に、検索半径を所有 repo 全体にする。
- `rev-parse` が失敗する path(ホーム直下・`~/Library` 等)は対象にしない。git-init へ落とさず、対象が定まらない旨を owner に返して止まる。
- 引数が無い時は従来どおり CWD の repo。CWD が repo の外なら owner に対象を訊いて止まる。
- path が複数来たら repo ごとに順に走る(並列化しない)。

step 1 の git-init 句の書き換え:
- 現行「`.git` 無しなら先に git-init」を、「対象として解決できた project repo に `.git` が無い場合に限り git-init。対象が定まらない path では git-init を呼ばず止まる」に置き換える。

Acceptance: SKILL.md を読んだ実行体が、`/rika-chan @~/.claude/skills/rika-chan/` を受け取った時に (1) 実体 path へ解決し (2) agent-harness を所有 repo と決め (3) 中心を `skills/rika-chan/`・検索半径を agent-harness 全体に置き (4) ホーム直下を渡された時は git-init せず止まる、の4つを迷わず実行できる。判断の余地が残る文が無い。

Validation:
- `sh ~/harness/agent-harness/skills/rika-chan/reference/detect.sh ~/harness/agent-harness/skills/rika-chan/SKILL.md` を実行。expected: 新しく足した行に bold-emphasis / em-dash / history-voice / hedging の hit が無い(既存行の hit は use-vs-mention を判断して残置してよい)。
- `grep -c "^0\.\|^0\.5\.\|^1\.\|^10\." ~/harness/agent-harness/skills/rika-chan/SKILL.md` を実行。expected: step 番号の行が編集前と同数(番号の増減が無いことの機械確認)。

うまくいかない時:
- step 0 が長くなりすぎて読みにくい(目安: step 0 が 12 行を超える)なら、解決手順の本体を `reference/target-resolution.md` へ出し、SKILL.md には「対象の解決は reference/target-resolution.md」の1行と、上の4条件の要約だけを残す。新 reference は英語で書く。
- `realpath` の python 一行が環境で動かない(python3 不在)なら `readlink -f` に落とす(GNU coreutils 前提)。それも無いなら `cd <path> && pwd -P` を使う。どれを書くかは実行体が手元で1回試して決めてよい。

## Phase 2: reference を新しい scope 語彙へ追従させる

対象:
- modify: `~/harness/agent-harness/skills/rika-chan/reference/blind-sweep.md`(target の定義)
- modify: `~/harness/agent-harness/skills/rika-chan/reference/ripple-check.md`(change surface と検索範囲の分離)

Interfaces:
- Consumes: Phase 1 が定義した `観測の中心` / `検索半径`(英語 doc では `observation center` / `search radius` と表記し、両方の doc で同じ綴りを使う)
- Produces: 無し(この phase で閉じる)

書く内容:
- blind-sweep.md: `init <root> <run-id> <target>` の target は観測の中心(渡された subtree、repo root 指定なら worktree root)であることを1文で明記する。state の置き場(`~/.local/state/agent-harness/blind-sweep/<run-id>/`)は不変で、target の中に置かない既存規則もそのまま。
- ripple-check.md: 「The caller hands the change surface」の段に1文足す。change surface は観測の中心から導くが、参照の grep は検索半径(所有 repo 全体)で回す ── 中心の外に居る参照元を落とさないため。

Acceptance: blind-sweep と ripple-check のどちらを単独で読んでも、subtree 走行時に「何を凍らせるか」「どこを grep するか」が一意に決まる。両 doc が同じ2語を同じ綴りで使っている。

Validation:
- `grep -n "observation center\|search radius" ~/harness/agent-harness/skills/rika-chan/reference/blind-sweep.md ~/harness/agent-harness/skills/rika-chan/reference/ripple-check.md` を実行。expected: 2ファイルとも hit があり、綴りが完全に一致している。
- `sh ~/harness/agent-harness/skills/rika-chan/reference/detect.sh ~/harness/agent-harness/skills/rika-chan/reference/blind-sweep.md ~/harness/agent-harness/skills/rika-chan/reference/ripple-check.md` を実行。expected: 新規行に hit 無し。

うまくいかない時:
- 追従先が他にもあると分かった場合(`grep -rln "step 0" reference/` の結果に、scope の解釈が変わる doc が他にあった場合)は、その doc も同じ2語で1文だけ足す。掃除3パスと doc-sync の判定内容には手を入れない ── 足すのは scope の指し先だけ。
- blind-sweep の target を subtree にすると primitive が拒否する(init が subtree を受けない)場合は、target を worktree root に戻し、その旨を blind-sweep.md に1文で書く(中心と target が食い違う唯一の例外として明記)。primitive 側は触らない。

## Phase 3: global の dispatch doc を1行だけ追従させる

対象:
- modify: `~/harness/agent-harness/harness/global/reference/maintenance-dispatch.md`

Interfaces:
- Consumes: Phase 1 の対象解決規則
- Produces: 無し

書く内容: rika-chan の段に1文。対象は path で名指しでき(`@` で貼った path でよい)、path は symlink 解決してから所有 repo を決めること、repo の一部を渡した時は中心が subtree・検索半径が repo 全体になること。既存の「多 repo は順に走る」規則と矛盾しない書き方にする。

Acceptance: global doc だけを読んだ実行体が、rika-chan に path を渡してよいと分かる。`harness/global/CLAUDE.md` は触っていない(触ると Codex 側 `harness/generated/AGENTS.md` の再 render が要る。この phase は reference doc だけなので不要)。

Validation:
- `grep -n "maintenance-dispatch" ~/harness/agent-harness/harness/generated/AGENTS.md` を実行。expected: pointer 行が1つだけ出る(本文が埋め込まれていない = 再 render 不要の確認)。
- `git -C ~/harness/agent-harness diff --name-only` を実行。expected: `harness/global/CLAUDE.md` が変更ファイルに含まれない。

うまくいかない時:
- `harness/generated/AGENTS.md` に本文が埋め込まれていた(pointer だけでなかった)なら、`python3 ~/harness/agent-harness/scripts/render_harness.py` を回して generated を追従させ、その diff も同じ commit に入れる。

## Phase 4: 自分自身を対象に実走して確かめる

対象:
- test: 走行対象として `@~/.claude/skills/rika-chan/`(実体 `~/harness/agent-harness/skills/rika-chan`)

Interfaces:
- Consumes: Phase 1 から 3 の編集が入った SKILL.md と reference
- Produces: 走行の返り(DONE または blocked)。ここで見つかった不足は plan に書き戻さず decisions へ送る

手順: Phase 1 から 3 を commit した後に、ホーム(`~`)を CWD にしたまま `/rika-chan @~/.claude/skills/rika-chan/` を走らせる。

Acceptance: 走行が (1) 実体 path へ解決して所有 repo を agent-harness と報告し (2) blind-sweep の target が Phase 2 で確定した値(既定は `skills/rika-chan`、primitive が拒否した場合は worktree root)になり (3) ホームで git-init を試みず (4) C0 と leak-check が agent-harness 単位で走る。この4点が返りに現れる。

Validation:
- 走行の返りテンプレートを読む。expected: `checkpoint: C0 <sha>` の sha が `git -C ~/harness/agent-harness log -1 --format=%h` と一致し、`leak-check` 行が対象外でない。
- 走行後に `git -C ~/harness/agent-harness status --short` を実行。expected: ホーム(`~`)側に `.git` が生まれていない ── `test -d ~/.git && echo LEAKED || echo ok` が `ok` を返す。

うまくいかない時:
- blind-sweep が `blocked(bootstrap)` で閉じたなら、それは正常な閉じ方。blocker を decisions に記録し、次走行で verdict を取る。この phase の acceptance は (1)(3)(4) の3点で判定してよい。
- 並走 rika-chan が生きていた(commit が数十秒間隔)なら、実走はせず owner に可否を訊いて止まる。Phase 1 から 3 の commit までは完了として返す。
- 実走が長引く・owner の時間を使うと判断したら、この phase を owner の次の rika-chan 走行に委ねてよい。その場合は Phase 1 から 3 の完了と「実走未検証」を明示して返す。

## 締め

- Phase 1 から 3 を commit する(1 commit でよい。件名は `rika-chan: resolve the run target from a handed path`)。
- 問い木 `_dev/grill/scope-resolution.md` を `_dev/archive/grill/scope-resolution.md` へ移す。
- decisions(`skills/rika-chan/_dev/decisions.md`)へ日付つきで1エントリ追記: 対象解決を CWD から handed path へ移した判断、不採用にした2案(ホーム repo 化・自動推定)、中心と検索半径を分けた理由。

渡し先: `/yolo`(逐次単線・doc 編集のみで並列の利が無い)。
