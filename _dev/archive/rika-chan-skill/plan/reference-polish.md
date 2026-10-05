# reference-polish 実装計画(2026-07-18)

現況: cycle 1・2・3 とも採択反映済み(18 idea 採択・1 保留)。cycle 1 = deadcode/leak 家族/history-rewrite/skill-shape。cycle 2 = detectors.md 新設 + doc-sync/skill-shape/claude-md。cycle 3 = ripple-check/supersession/detectors/claude-md/SKILL.md(index sweep の linter/scorer 群)。cycle 3 で指示文設計テーマは飽和(新規 hit が既存 doctrine に収束・唯一の完全新規は blockwatch の diff 交差 doc-code lens)。次 cycle は別角度(secret rule DB / presidio PII / Lua・AI validator)に振らない限り費用対効果が薄い ── owner 裁定。

## 目的

rika-chan の reference/*.md 12枚(+ 付随 script: leak_scan.sh・hooks/・deadcode/setup.sh)を、GitHub 上の網羅的調査(superdeepresearch 準拠の継続ループ)で得た idea candidate から、1枚ずつ独立に磨く。grill 決着は `_dev/archive/grill/reference-polish.md`。

## 触ってはいけない線

- 枚をまたぐ構造(固定順 0-8・パスの単一所有境界・main 実行体・DONE 返り形式)はこの取り組みでは変更しない。触る idea は vault の ideas/ に candidate として置き、owner の別途裁定を待つ。
- decisions / archive は append-only。MEMORY.md はこの取り組みの書き換え対象外(rika-chan 走行側の memory)。
- leak_scan.sh / hooks の検出力を弱めない: 変更する時は既存の検出が合成 fixture で before/after とも緑のまま。
- reference の書き換えは owner の台帳批准なしに行わない(機械的で一意な直しのみ例外)。
- vault を ~/.claude 配下に置かない(superdeepresearch doctrine)。clone は scratchpad に read-only(build / run / install しない)。

## 受け入れ基準(目に見える形)

- 12枚それぞれが「採択 idea を反映して書き換え済み(比例検証つき)」か「収穫ゼロ/外部収穫薄の記録つきで無傷」のどちらかに落ちる。
- 書き換えた枚は skill-shape の ship gate を通っている。
- vault に per-via yield と killed-donor が残り、各 idea を採った/捨てた理由が後から追える。

## 段階

### Phase 0: vault bootstrap

- すること: `~/superdeepresearch/repo-maintenance/` を vault-schema.md から起こす。制約レジスタに rika-chan の制約(main 実行・prompt doctrine + 小さな決定論 script・重い依存なし・macOS/zsh・単独 Mac)を書く。12枚を主題群(tool 系: deadcode / leak-check / git-init / history-rewrite、指示文設計系: skill-shape / claude-md / doc-sync、掃除 doctrine 系: supersession / ripple-check、単独: repo-shape / windows-share / frameworks 2枚)に束ね、SDR bootstrap の seed query 8-12 本を導出する。
- 確かめ方: vault の CLAUDE.md / index.md / log.md が在り、`gaps.py --vault` が走る。
- うまくいかない時の代替: SDR の P2 sweep 機構(trawl harvest)は arxiv/openalex 前提なので、この campaign では最初から gh CLI(`gh search repos` / `gh search code` / topic ページ / awesome lists)に差し替える。scripts/ は vault 分析専用なのでそのまま使える。gh の rate limit に当たったら authenticated gh で続行し、それでも切れたら sweep を次 cycle に分割する(silent cap にせず log に残す)。

### Phase 1: cycle 1 ── tool 系(deadcode + leak 家族)

- すること: deadcode / leak-check / git-init / history-rewrite を対象に P0-P5 を1周。P2 = GitHub 網羅 sweep(候補列挙は広く、screen を通した repo を clone して code-read)。P4 で donor projection を cycle あたり2本以上(near = 他者の agent skill / repo 保守自動化 repo、far = 成熟 devtools: gitleaks / trufflehog / detect-secrets / knip / vulture / ts-prune 系)。ideas/ の各 page に `target: <対象枚>` を付ける。
- 確かめ方: SDR 返り形式の cycle report が出る。各テーマに idea candidate ≥1 か killed-donor 記録がある。
- うまくいかない時の代替: 網羅列挙が大きすぎたら clone budget をテーマあたり 10-15 repo に絞り、残り候補は frontier に積んで次 cycle へ。収穫ゼロのテーマは「ゼロ」を記録して手順書は無傷のまま閉じる。

### Phase 2: 採択と書き換え(1枚 = 1台帳 = 1 commit)

- すること: ある枚の ideas/ に生き残り candidate が貯まったら、その枚の収穫台帳(candidate + 採否推奨 + 根拠)を owner に提示。採択された idea は promotion gate(code-read grounding・反証 pass・前提の表明)を通してから書き換え diff を作り、批准後にその枚だけで commit する。
- 確かめ方(Q4 比例則): script を触る採択 = 合成 fixture の before/after。検出手順を変える採択 = 該当パスの targeted 走行で検出差を見る。文面だけの採択 = ship gate + diff 批准。
- うまくいかない時の代替: promotion gate で落ちた idea は adoption しない(candidate のまま置くか killed-donor へ)。検証で退行が出たら revert し、台帳に「見送り + 理由」で戻す。owner が台帳を保留したら次のテーマの cycle へ進む(枚の独立性がここで効く)。

### Phase 3: 残テーマの cycle 継続と収束

- すること: 指示文設計系 → 掃除 doctrine 系 → repo-shape → windows-share の順で cycle を回す(yield 見込み順・owner はいつでも入替可)。cycle ごとに escalation-as-report を返す。全12枚が受け入れ基準の2状態のどちらかに落ちたら、`gate.py --context pre-conclusion` を通して convergence を宣言する。
- 確かめ方: 枚ごとの最終状態(書き換え済み / 無傷 + 記録)を一覧表で提示できる。
- うまくいかない時の代替: あるテーマの GitHub 収穫が構造的に薄い(例: Mac→Windows handoff はニッチ)と判ったら、その枚は「外部収穫薄」を記録して無傷で閉じる。源泉を勝手に web 全般へ広げない ── owner が GitHub を pin したので、広げたくなったらその枚だけ一行で問う。

## 四役との関係

- 次にやることは agent-harness `docs/TODO.md` から切り出す(単一の出どころ)。
- cycle と採択の判断は `skills/rika-chan/_dev/decisions.md` へ追記。killed-donor と projection 判断は vault 側の ledger が持つ。
- この計画は残り続ける(archive しない)。段階の現況はこの冒頭に決着印として追記していく。
