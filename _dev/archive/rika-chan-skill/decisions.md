# rika-chan decisions(追記台帳)

## 2026-07-20: owner-approved observation-only fan-out boundary
- The owner superseded the 2026-07-13 blanket no-dispatch rule only for broad blind observation. rika-chan itself, primary-source judgment, adjudication, and every mutation remain in main. Read-only researcher lanes may eventually run through orchestrate against one deterministic inventory; a narrow pass fans out only when the owner explicitly requests a blind sweep or cleanup-audit.
- The first absorption prototype was quarantined after three fresh reviews. It proved that parallel observation needs a generic evidence DAG before rika integration: stable content manifest, stale-first catalog binding, disclosed later-axis coverage, lossless finding/occurrence adjudication, current class checks, and one global clean verdict. The rejected runtime and reference are not live.
- The surviving plan is `_dev/plan/rika-chan-parallel-blind-sweep.md`. The retry starts from the six final review guards recorded in the repository decision and does not revive a standalone cleanup-audit skill.

## 2026-07-11 founding: 保守 skill 家族を rika-chan へ完全統合
- 契機: owner「aftercare / repo-shape / claude-md / windows-share を雑に全部使っている。選ぶのがだるい。全部まとめて使う reference は AI が選択するのが良い」。
- 設計の収斂(owner との3往復):
  1. 初手は「指揮者+セクション」を提案(rika-chan が既存4 skill の型付き agent を順に配る)。owner が AskUserQuestion で「指揮者+セクション」を選択。
  2. owner「それなら他 skill を全て内包すべき。変な探索 cost 削減」── 別 agent 配りは各 agent が同じ repo を1から探索し直す4重探索を生む、という効率の指摘。正しい。rika-chan を「1 context・1探索で全パスを通す」へ作り替え。
  3. owner「完全統合。rika-chan 一本。他 skill を完全削除し rika-chan repo の中に全て入れる。/aftercare が reference.md を参照するのと同じ設計」── 物理統合の明示指示。本エントリの実施。
- 実施(git 可逆・staged): 4 skill の doctrine を rika-chan/reference/ へ git mv(履歴保存)= aftercare の SKILL.md→reference/aftercare.md・reference/(ripple-check/supersession/deadcode)はそのまま、repo-shape/claude-md/windows-share の SKILL.md→reference/<name>.md。frontmatter を剥がし相互参照パスを兄弟参照へ修正。各 skill の _dev/decisions(と repo-shape の TODO)は rika-chan/_dev/archive/<skill>/ へ凍結(decisions は失わない)。空 dir と 4 agent(agents/{aftercare,repo-shape,claude-md,windows-share}.md)を削除。
- 内包の作り: doctrine の真実は rika-chan/reference/ に単一所有(旧 skill は消滅)。rika-chan SKILL.md は薄い router(commit-first→単一探索→固定順で reference/ のパス手順を1 context で通す)。単体呼び(整合性を精査して=aftercare パスだけ 等)は rika-chan の targeted 走行で担い、triggers に旧 skill の語を union。
- スコープ: owner が名指しした4つのみ統合。skill-shape / teardown は pre-commit/handoff の「整える」束でなく別物(skill 著述 / 失敗辞書)なので独立の skill・agent のまま残す。
- 参照追従(supersession sweep): 削除4 skill への生きた参照を全 repo で張替 ── global CLAUDE.md 保守 doctrine と orientation ポインタ、settings.json/settings.local.json の skillOverrides(dead 除去+rika-chan 登録)、ivy SKILL.md の「/aftercare」例、skill-shape agent/SKILL の claude-md 領分、WINDOWS.md。各 _dev/decisions.md の歴史的言及は append-only ゆえ rewrite せず凍結のまま(governance)。
- agent モデル: rika-chan agent = opus(repo-shape の目標 tree 判断・統合判断・割れの提示を担うので判断寄り)。旧4 section agent は sonnet だったが、統合後は1 agent が判断を負うため opus。
- commit 分離: owner の未 commit(CLAUDE.md の ivy 節圧縮・settings.json の model=opus・ivy SKILL.md の linter 変更)と混ざる3ファイルは clean-commit せず owner に残す。純粋に本統合のファイルのみ commit。

## 2026-07-11: aftercare ラッパーを溶かす(owner「aftercare 自体いらないのでは。オーケストラが rika-chan に移った」)
- 気づき: aftercare の SKILL.md は自ら「A thin router for the pre-commit cleanup」= ripple-check/supersession/deadcode の3パスを順に回す router と名乗っていた。rika-chan がオーケストラになった今、router-in-router で aftercare は冗長な中間層だった。owner の指摘が正しい。
- 実施: reference/aftercare.md(ラッパー)を削除。3パス(ripple-check/supersession/deadcode)を rika-chan の直パス 2a/2b/2c に昇格し、順序根拠(整合 2a を残骸判定 2b の前・到達 2c は 2b の後・2c が不整合を生んだ時だけ 2a を1回再走)と aftercare の gate(safety commit=step1 の C0・ツール出力は候補で最終判断は grep+読む・確信ゲート・四役 governance mask)を rika-chan SKILL.md に畳んだ。ripple-check.md/supersession.md/deadcode/ の実手順は不変。
- 追従: CLAUDE.md のパス列(aftercare → cleanup passes: forward-consistency/supersession/reachability)、agents/rika-chan.md の description。founding エントリの「aftercare→reference/aftercare.md」は当時の履歴として残す(append-only)。
- 名前: 「aftercare」は skill としても pass ラッパーとしても消滅。掃除の実体は3パスが直接持つ。dogfood(~/Projects/rika-chan-demo)で 2a/2b/2c が改名残骸(doc の旧名 validate_token)+deadcode(_legacy_hash)を実際に掃除し、.gitignore の取りこぼしも claude-md パスで拾うのを確認済み。

## 2026-07-13: rika-chan を main 実行体へ・typed agent を廃止(owner「subagent ではなく main で回すべき・agent 消して今後使わない」)
- 契機: この session で rika-chan を subagent 配りにしたら、cold context の worker が一次資料の判断を要約に劣化させ、skill-shape を「grill は簡潔・整形不要」と自己スキップした(実測)。owner が「弱い里香」と指摘し main 実行を指示。
- 気づき: 保守は doc/memory の一次資料を読んで load-bearing か残骸かを判断する仕事。global CLAUDE.md「Do it yourself」が既に「judgments grounded in primary sources は subagent の要約に落とさず直接読め」と言っており、maintenance 節の「typed subagent に配れ」と矛盾していた。rika-chan はその矛盾の当事者。
- 決定: rika-chan は main の loop で回す(実行体=main)。多 repo「全部だ」も main が順に回す。subagent/ADE worktree には配らない ── owner「今後使わない」で例外枝も塞ぐ(当初 fan-out/覗き窓 を例外に残したが撤回)。teardown 等の純機械 skill の dispatch は残す(別物)。
- 実施: agents/rika-chan.md を git rm(typed agent 廃止)。rika-chan SKILL.md 呼び出し節を main 実行体へ書換・no-dispatch を明記。global CLAUDE.md maintenance 節を「rika-chan は main・機械 skill だけ dispatch」へ。ivy SKILL.md L39 の rika-chan 逃げ道文を除去。commit c06a41d(初手・例外枝つき)→ 例外枝撤去 commit(本エントリ)。
- memory の re-home: 削除した agent def の `memory: project` 規律が MEMORY.md を orphan 化 ── 削除でなく SKILL step 0 に「走行前に MEMORY.md を読み走行後に書き足す」を配線し、実行体 main へ規律を移した(横断 hygiene 知識は load-bearing)。MEMORY.md 見出しから「agent」を外す。
- 追従の履歴: 上の 2026-07-11 追従エントリの「agents/rika-chan.md の description」は当時の履歴として残す(append-only ── その file は本エントリで廃止)。

## 2026-07-18 reference-polish: grill settle ── external-only GitHub research campaign (SDR-style)
- Trigger: owner wants every reference/*.md polished independently; no concrete defect, belief that better ideas now exist outside (docs mostly authored 07-11).
- Q1 source: external only, comprehensive GitHub survey (owner's call). The internal fold-back branch (MEMORY/bugs → docs) was rejected for this campaign; that folding remains the province of normal rika-chan runs (doc-sync / skill-shape).
- Q2 flow and Q3 structure: both run per superdeepresearch (owner's call). Persistent vault `~/superdeepresearch/repo-maintenance/`, idea candidates tagged per target doc, promotion gate (code-read grounding, refutation pass, surfaced premises) plus owner ratification at adoption. Cross-doc structural ideas (fixed order, pass boundaries, main-only executor, return shape) are captured as candidates only, never enacted in this campaign; the founding rulings stay untouched without a separate owner call.
- Q4 verification: proportional to adoption weight (script change = synthetic-fixture before/after; procedure change = targeted pass run; prose-only = ship gate + ratified diff).
- My reversible calls, stated openly: one shared vault instead of twelve (edges live in one graph; the leak family overlaps heavily; independence is preserved at the adoption unit, 1 doc = 1 ledger = 1 commit), and initial ordering deadcode+leak family first (densest external tooling, highest expected yield).
- Plan: `_dev/plan/reference-polish.md`. Settled grill tree archived at `_dev/archive/grill/reference-polish.md`.

## 2026-07-18 reference-polish cycle 1: GitHub sweep of the deadcode + leak family, 8 idea candidates
- Ran the first superdeepresearch cycle on vault `~/superdeepresearch/repo-maintenance/`. Sweep: 10 seed queries via gh search (3 rounds; phrase-matching missed canonical tools until topic/reworded queries), 15 repos cloned via trawl (sparse for the big ones), 4 sonnet extraction workers, 7 donors projected by opus against the rika-chan constraint set.
- Yield: 8 idea candidates (ideas/ tagged per target doc) ── deadcode.md: named evidence tiers, declaration-seeded flag retirement; leak-check.md: fingerprint-only output, stale leak-ok audit, hashed accept-ledger (self-assessed thin); history-rewrite.md: rotate-first step 0, refuse-by-default force-push drift gate + --no-local mirror; skill-shape.md: invariants block + bounded WRONG→CORRECT pairs.
- Killed (re-proposal guard, detail in vault decisions.md): schema-generated routing tables, blast-radius frontmatter (violates name+description-only cap), bulk baseline snapshot-accept, audit TUI, automatic leak-phrase bypass, literal fresh-clone checklist on a shared tree, heavy propagation engines, stale-suppression as a failing gate.
- Gate verdict: switch (refutation-debt) ── all 15 sources are code-read but unrefuted; per the promotion gate, refutation passes run at adoption on the seed sources of whichever ideas the owner adopts, before any doc rewrite.
- Notable find: subinium/vibesubin is the closest external homolog of rika-chan (ten repo-hygiene skills + read-only parallel sweep umbrella); fallow-rs/fallow-skills is the strongest instruction-design specimen.

## 2026-07-18 reference-polish adoption round 1: 7 of 8 candidates landed (owner "good" + yolo)
- Commits on migrate-agent-skills: f60ee53 deadcode.md (named evidence tiers + flag-retirement mode), 4ec0924 leak family (fingerprint-only output, [STALE-SUPPRESSION] audit, quoted-mention exemption, pre-commit help-text backticked, and a pre-existing multi-file arg bug fixed: "$*" joined explicit paths into one line so every file was silently skipped), ac32996 history-rewrite.md (rotate-first step 1, --no-local mirror + recorded base, mechanical pre-push drift check, external backup path), bb7b266 skill-shape.md (invariants block, bounded WRONG→CORRECT pairs).
- Deferred, not rejected: leak-accept-hash-ledger stays a vault candidate ── its projection conditions survival on explicit owner ratification of marginal value, which a blanket approval is not.
- Promotion gate ran per adopted idea: premises re-verified against primaries, refute: survived stamped on 9 seed sources; verification = synthetic-fixture parity drive of leak_scan (4/4 categories, fingerprints only, STALE exact) + full --tracked smoke (warn-only, one real STALE hit found and fixed).
- Vault gate verdict moved switch(refutation-debt) → continue after stamping; unrefuted non-load-bearing sources remain and gate nothing.

## 2026-07-18 reference-polish wrap-up (owner "ベスト案を採用して磨いて" + "他にも良さそうなものはどんどん導入して"): two mechanisms scripted
- Best idea polished: the doc-code co-dependency lens (the campaign's one genuinely new mechanism) went from a ripple-check prose bullet to reference/drift_scan.sh ── a stdlib candidate generator that, over a git scope, lists changed mechanism files whose referencing docs did not change in the same scope, each doc ranked by reference count so the many-reference explaining doc stands out from a one-line index mention. Commit 98fcf26. Mirrors leak-check.md → leak_scan.sh.
- Also introduced: reference/detect.sh (commit 64f46aa), an executable runner for the canonical detector table's existence-class rows (bold/em-dash/history-voice/hedging/negative-no-positive) plus a --jaccard mode for claude-md's README-duplication sweep. Directly serves doc-sync's and skill-shape's standing instruction to apply the table rather than assemble greps from memory. Occurrence/context rows stay model-read. 279b79c notes negative-no-positive is high-recall on prohibition-heavy specs.
- End-to-end proof: drift_scan over the session range surfaced a real doc-code drift in a parallel session's gaps.py change (its 8x-referenced SKILL.md unchanged, correctly ranked top) ── the tool works on live drift, not just fixtures. Left untouched per parallel-session discipline. detect.sh dogfooded over skill-shape/detectors surfaces only use-vs-mention. Leak gate pass on every commit.
- rika-chan reference/ now carries three pass-driving scripts: leak_scan.sh (leak gate), drift_scan.sh (doc-code drift), detect.sh (detector table). The campaign is wrapped; instruction-doc theme is saturated.

## 2026-07-18 reference-polish cycle 3 adoption (owner "全部適用してみようか"): all 5 candidates landed
- 4 commits: 661d327 ripple-check + supersession (evidence-required findings, {stale_a|stale_b|uncertain} direction hedge, doc-code co-dependency lens ── the one genuinely new mechanism, blockwatch's diff-intersection), 3e62575 detectors.md (negative-no-positive + weak-in-critical rows), 9e5b291 claude-md (three-way refs, command ground-truth sweep, inferable-stack keep-out, README-Jaccard), cf13413 SKILL.md (honest-partial DONE shape).
- End-to-end: the command ground-truth sweep correctly found agent-harness has no root manifest and degraded to "not verifiable here" ── a live demonstration of the honest-partial clause added the same session. negative-no-positive fires as surface-only candidates the model clears. No new bug this round.
- Saturation reached on the instruction-doc theme: agnix/cclint/schliff converged on doctrine rika-chan already held (positive-not-negative, no-filler, honest-partial); adoption value was mechanizing prose into the detector table, not new doctrine. reference/ now 15 md (detectors.md added cycle 2). 18 ideas adopted across 3 cycles, 1 deferred (leak-accept-hash-ledger).

## 2026-07-18 reference-polish cycle 2 adoption (owner "全部反映して"): all 6 candidates landed
- 4 commits: f3851d2 reference/detectors.md (new canonical detector table; doc-sync + skill-shape now reference it instead of inlining greps; adds curated hedging + show-dont-tell rows), d705f36 doc-sync (git freshness oracle, recorded-divergence rule + cite-or-don't-raise, reverse-orphan coverage, no-drafts guard), 8a7f0f3 claude-md (three drift sweeps; ~200-line budget stays advisory), f7b43e1 doc-sync caveat.
- End-to-end check (yolo) found a real gap: a skill's four-role ledger lives in gitignored _dev/, so the git freshness oracle returns empty and empty must not read as fresh; fixed in f7b43e1 (falls back to direct STATUS-vs-decision). Dogfooding the new detector table over all 8 session-changed docs surfaced only use-vs-mention hits, zero new violations.
- reference/ is now 14 md + detectors.md new; the detector list has a single owner (detectors.md), removing the doc-sync/skill-shape duplication MEMORY had flagged implicitly.

## 2026-07-18 reference-polish cycle 2: instruction-doc + ledger family, 6 idea candidates
- Sweep C2a-C2e (gh search) + cycle-1 remainder ingest: 15 repos cloned (30 total in vault). Themes: CLAUDE.md tooling (awesome-claude-md/cclint/clauditor/ClaudeForge), agent conventions + doc-freshness (awesome-agent-conventions/agent-rules-skill/docs-guardian/docflow), ADR + prose lint + index (adr-tools/log4brains/vale/awesome-claude-code), and the deferred scanners (titus/skylos/pre-commit).
- 6 donors projected (opus) → 6 candidates targeting doc-sync.md (git-freshness oracle, divergence ledger + cite-or-don't-raise, reverse coverage audit + no-drafts), skill-shape.md (curated hedging/show-don't-tell detectors, one canonical detector table shared with doc-sync), claude-md.md (drift-audit triad).
- Killed parts (guard): supersession-symmetry backlink (append-only conflict), write-time budget enforcement (no write pipeline rika-chan controls; "CLAUDE.md is context not enforcement"), wholesale vale/cclint import and vale-the-engine (anti-bloat; survive only as curated set / canonical table).
- Notable homologs: cclint's KarpathyRule operationalizes the same forward-voice doctrine skill-shape holds; docflow is the densest ledger-lifecycle specimen; agent-rules-skill and docs-guardian both use a git-log freshness oracle. Independent convergence: cclint masks secrets to first-4-chars, matching cycle-1's fingerprint-only output already shipped.
- Gate: switch (refutation-debt) ── new sources code-read but unrefuted; refutation fires at adoption on the adopted ideas' seeds. Cycle-3 candidates pinned from the index sweep (agnix/Schliff/Ctxlint/BlockWatch/Upkeep/Avoid-AI-Writing).

## 2026-07-13: doc-sync パスを新設 ── 四役台帳の現況化 + grill 畳みを rika-chan の1パスに(owner「rika-chan の1つにしたい」)
- 契機: owner「ドキュメント最新化(decisions/todo/status/grill まで更新)の reference はあるか」→ 現状は分散(ルール=global governance・ドリフト検出=supersession の ledger レンズ・grill 畳み=grill skill・トリガ=commit規約の連続書き戻し)。一枚で担う名前つきパスが無い、と確認。owner「rika-chan の1つにしたい」。
- 穴: supersession は「stale STATUS・完了なのに Active な TODO」を残骸として検出するが、能動的な書き戻し(今回の作業を decisions/STATUS/TODO へ author)と grill 畳み(決着問い木→plan→TODO)は誰も持っていなかった。
- 決定: doc-sync パスを新設。四役台帳の currency + 決着 grill の plan/TODO 畳みを単独所有。固定順は C0 直後の step 2(掃除の前 ── 台帳を現況にしてから残骸掃除に読ませる)。掃除は 3a/3b/3c に renumber。
- 境界(owner 選択 = absorb・単一所有): supersession から ledger-staleness レンズと STATUS/TODO の governance mask を doc-sync へ移設。supersession は code/file/git-meta/version-dup の残骸専任に戻す(decisions-entry-not-a-target と archive-frozen の2 mask だけ、doc 残骸を掃く時のガードとして残置)。grill fold の方法は grill skill(reference/plan.md)所有 ── doc-sync は enact のみ・複製しない。四役の定義は global governance 所有 ── doc-sync は enact のみ。
- 実施: reference/doc-sync.md 新規(scope/四役/grill fold/governance mask/staleness signatures/how/boundary)。supersession.md から ledger レンズ除去+doc-sync ポインタ。SKILL.md の固定順・targeted マッピング・Gates mask 参照・reference リスト・返りに doc-sync を配線。global CLAUDE.md maintenance 節のパス順に doc-sync を1句追加(順序の追従・governance 再定義でない)。
- claude-md パスとの境界: claude-md は memory 層(CLAUDE.md/orientation)の著述+四役の scaffold(初回作成)。doc-sync は毎走行の台帳 currency。scaffold(作る)と currency(現況に保つ)で分離。

## 2026-07-22: blind-sweep を verdict 完走まで必須へ硬化(grill 決着 → 計画)

owner「こんなに引っかかるなら rika-chan を改善したい」から grill。初期に私が出した2方向(commit を避ける / blind-sweep を軽く・opt-in・gate する)は owner が両方否定:「全体commitで問題ない」「blind sweepは実行必須にしたい」。主題は縮小でなく硬化に確定。

決着:
- commit モデル(A)不変。C0 の commit 所有前提はこのまま。
- blind-sweep は必須・gate しない。「必須」= verdict(finalize)まで完走しないと走行が完了しない(partial で閉じたら blocked、must-fix)。reject_clean のような「partial で逃げて2走行再発」を構造的に止める。
- owner「先に検証」に従い full pipeline を実 agent-harness で端から端まで実測(run verify-e2e-111957): catalog(reject_clean 修正後)→ report×3 → synthesize → vacuous-check → close → finalize が `"clean": true` の verdict まで完走。reject_clean 級の隠れ blocker は lane 以降に無し。finalize は target 不変を要求する(先の DagViolation は走行中に target を編集したため=guard の正常動作)。
- よって硬化はコードでなく doctrine: full cycle を C0/全 mutation の前に完走・その間 target 不編集、非 verdict は blocked、target 編集要の blocker は bootstrap 例外(finalize 不能を正常系とし次走行で verdict)。

計画: `_dev/plan/rika-chan-improvement.md`(Phase 1 reference/blind-sweep.md を正へ、Phase 2 SKILL.md を整合)。逐次単線なので渡し先は /yolo。primitive 契約は不変。

## 2026-07-23: the run target comes from a handed path, not the working directory (owner: 「ivymee repo で作業する・repo を下がるのがだるい」)

- Context: the owner will start sessions in `~` and stop cd-ing into a repository. `~` is not a git repository, so the old step 1 clause 「`.git` 無しなら先に git-init」 pointed rika-chan at git-initialising the whole home directory (Library, Downloads, `.claude.json`). The failure mode was not a crash but a dangerous success.
- Decided (grill `_dev/archive/grill/scope-resolution.md`): the target is handed as a path (`@`-pasted is fine). `~` stays a launch point and work products keep landing in existing repositories. Two alternatives were rejected: turning `~` into a real git repository (drags in nested-repo handling and an allow-list gitignore before leak-check means anything), and inferring the target from what the session touched (a wrong guess is invisible to the owner while the cleanup passes mutate). The inference option can be layered on later.
- Resolution recipe: expand `~` and resolve symlinks in one step, then take the owning repository from the real path. A runtime skill path is a symlink into the canonical package, so resolving after the repository lookup lands on `~/.claude` instead of agent-harness (`~/.claude` still tracks the 20 pre-symlink files as deleted, which is exactly the trap).
- Scope split: a handed subtree becomes the observation center (the cleanup passes and doc-sync read there) while the search radius stays the owning repository (reference greps and ledger checks). C0, leak-check and the step 8 tests stay repository-scoped. A handed repository root behaves as before. Enactment: blind-sweep's target follows the center, which also shrinks the snapshot a parallel session can disturb.
- Guard: a path with no owning repository is refused, not git-initialised. git-init is called only for a target that resolved to a project repository.
- Enacted in SKILL.md step 0 and step 1, reference/blind-sweep.md, reference/ripple-check.md, and the global `maintenance-dispatch.md`. Step numbers were left untouched because the reference docs address them by number. The full dogfood run (`/rika-chan @~/.claude/skills/rika-chan/`) is left to the owner's next run; the resolution recipe itself was verified mechanically.
