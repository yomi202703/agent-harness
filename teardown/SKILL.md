---
name: teardown
description: Build and spend a cross-project failure-pattern ("scar") dictionary at ~/.claude/scar-dict/ to catch missing guards in your own code. Not a linter, and not comment-grep-as-primary — the main fuel is your own bugfix events (a repo's bugs/+decisions ledger, git bugfix/revert commits), and the payoff is matching entries against your own diff at the "before marking a change done" checkpoint, the cross-project sibling of a repo's bugs/ registry. Four modes. capture — turn bugfix events into scar entries. audit — check a repo/diff for places a known failure's trigger is present but its guard is missing. mechanism — reverse-engineer a local app/.app/CLI/binary end-to-end from primary sources: dataflow source→output, cross-file/env contracts, storage, and comparison to another app. scars — comment/binary-strings mining, bootstrap and vocabulary only. Not for judging whether a fix is correct, not a general code reviewer. Use when pointed at a local app/repo/diff to understand it, compare it, extract failure patterns, or audit your own code. Triggers — "/teardown", "解析して", "scar", "失敗パターン辞書", "audit my diff".
---

Reverse-engineer local software from primary sources, and harvest its failure scars into a durable cross-project dictionary. Read the files, `strings` the binary, query the DB yourself; do not conclude from one snippet.

The demand side (audit) spends the dictionary on your own code — that is the point. The supply side fills it: capture (primary — your own bugfix events) and scars (bootstrap — comment mining). mechanism reverse-engineers an unfamiliar app and surfaces where its scars live. Weight effort toward capture and audit.

The dictionary lives at `~/.claude/scar-dict/`: README index, `schema.md` (the entry contract — fields, supply tiers, source_weight, admission gate, guard-invariant dedup, emergent taxonomy), `classes/*.md` promoted ledgers, `scar-inbox/` candidates, `scar-archive/` frozen, `sources.md` provenance. Read `schema.md` before writing any entry.

## Mode: audit — spend the dictionary on my own code

Find where your code is missing a guard the corpus says this shape of code needs. Post-hoc by design: run against real code, not at plan time. The one cheap pre-emptive use is pulling a single failure_class's entries when a change's shape is just decided (e.g. a hook that writes a state file).

1. Scope the target: a repo, a subsystem, or a diff. A diff is the sweet spot — small surface, concrete triggers.
2. Read the code's shape and select relevant entries by domain_tags; do not dump all classes. Writes state files → atomicity-io, unbounded-hang; renders out-of-band signals → correlation-identity, stale-cache; spawns/patches → resource-cleanup.
3. For each candidate entry, read the actual lines: is the trigger condition present and the guard absent or partial? A present, correct guard is a pass. Do not conclude from a grep hit.
4. Report each finding as `<file:line> — <entry-id> — trigger present, guard missing/partial → risk of <symptom>. Fix: <guard>.`, ranked by trigger reachability. State what you checked and found clean, so "no findings" means checked, not skipped.
5. Do not edit the user's code from audit — report, let them fix. A finding whose trigger truly cannot occur here is dropped with that reason, not padded into the list.
6. This is the same checkpoint as a repo's `bugs/README.md` ritual; consult scar-dict alongside it. A confirmed new bug earns a bugs/ entry + decisions note per repo governance, and if generalizable a scar-dict promotion — the loop where your own bug becomes a corpus pattern.

## Mode: capture — bugfix events into entries

The main fuel is your own bugfix events, captured right after the fix while failure_class/trigger/symptom/guard are still exact. Sources best first: a repo's `bugs/` + `decisions` ledger (症状/原因/ガード/再発チェック maps onto trigger/bad_assumption/guard/detector_hint); git `bugfix`/`revert`/`hotfix` commits with their diff, regression test, and failure log; CI-red→green commit pairs. When a repo isn't under git, its bugs/ + decisions is the bugfix-event source.

1. Read the source as primary material — the bug note, fix diff, test — not a commit subject.
2. Normalize each into an entry per `schema.md`: generalized_rule as When/Avoid/Require/Check, applicability and non_applicability both filled.
3. Apply the admission gate and guard-invariant dedup from `schema.md` before writing.
4. Write candidates to `scar-inbox/YYYY-MM-DD-<slug>.md`; promote to `classes/` only after the independent adversarial review in `schema.md`, run by a fresh-context subagent per `reference/review-pass.md` (not a human click). The reviewer reports UPHOLD/REFUTE per entry; you apply outcomes (archive refuted, keep upheld). An already-reviewed source (a repo's own bugs/, which the human lived) may promote directly — say so.
5. On promote: append to `classes/<class>.md`, set source_type + source_weight, update the README index, append one line to `sources.md`.

## Mode: mechanism — how the app works

0. Before touching the target, grep `sources.md` (and `scar-inbox/`, `classes/` occurrences) for the app/repo name. If prior runs exist, state what they covered and scope this run to the delta — the run's `sources.md` line must name the delta explicitly ("whole-app minus notify.cjs"). A run that cannot name its delta is a re-mine; stop. Then read `reference/targeting.md` — where mining yields (namespace anchors, evidence-type ROI), the per-subsystem stop condition, and dedup-before-authoring — before choosing what to grep.
1. Locate everything the app owns: bundle, `~/.<app>`, `~/Library/Application Support/<bundle-id>`, `~/Library/{Logs,Caches}`, config/plugin drop dirs. `find ~ -iname "*<name>*"` opens it.
2. Identify the stack from `.app/Contents/MacOS/*` + `Info.plist` (Tauri binary vs Electron `Resources/app.asar` vs script). Note bundle id, version, URL schemes.
3. Trace the dataflow source→output. For a terminal/agent app: PTY spawn + injected env → shell integration (OSC seqs) → state files / drop dirs / DB → the UI that renders them. Name the correlation key that ties an out-of-band signal back to a pane/session.
4. Surface the cross-file/cross-process contracts — literals two components redefine independently (env names, paths, ports); these are the silent breakage points.
5. Read the storage: `sqlite3 <db> .schema`, config files, encrypted blobs (name them, do not crack them).
6. When comparing to another app, map both onto the same axes (signal source, correlation key, delivery, integration depth, unique features) and state what is shared vs different without inflating either side.

Binary strings protocol: dump once to the scratchpad (`strings -n 6 <bin> > <scratch>/strings.txt`), then grep the file — never re-run strings per question. Filter the known noise floors before reading: `grep -v 'sha256-'` (CSP hashes), drop lines >400 chars (minified/bundled JS), drop long base64 runs. Anchor searches to identifiers you already have (env prefix, bundle id, table names) rather than generic tokens like port digits or "localhost" — generic-token greps into a bundled-JS binary return noise, not contracts.

Output a plain-language teardown at general-engineer level. Persist to `~/.claude/scar-dict/mechanisms/<app>.md` only if the user wants it kept.

### Mechanism → scar handoff

A mechanism run ends with a "scar sites" block: each surfaced guard comment / recovery string, tagged with its suggested source_type from the table below. This block is the input contract for a follow-up scars/capture run — do not normalize entries inside mechanism mode.

| evidence found | source_type | weight |
|---|---|---:|
| guard comment in an app of your own stack | framework_pitfall | 0.5 |
| guard comment in an unrelated local app's source | random_app_comment | 0.25 |
| verbatim guard comment recovered from a binary | binary_strings (note "full comment"; framework_pitfall 0.5 if same-stack) | 0.1–0.5 |
| bare log/marker string from a binary | binary_strings | 0.1 |

## Mode: scars — mine comments (bootstrap only)

Comment mining finds only failures someone annotated, so it seeds the dict, harvests existing guard comments in your own code, and grows the lexicon; capture is the staple. Mined external/binary entries carry low source_weight and land in `scar-inbox/` unless from your own code.

0. Same re-mine guard as mechanism: grep `sources.md` for the target first; scope to the named delta or stop.
1. Run `mine-scars.sh <path> [ctx]`: source trees yield first-party comments + guarded code (vendor/build/minified excluded); `.app`/binaries fall back to `strings` (first-party vs vendored is not separable in a binary — tag provenance accordingly). Lexicon is `scar-lexicon.txt`, bilingual.
2. Read each hit as primary source; the raw comment is a candidate, not an entry. Discard license headers, vendored-dep comments, and TODO-without-a-failure; keep anything encoding "did X → broke as Y → guarded with Z".
3. Normalize, dedup, and admit per `schema.md`; write to `scar-inbox/`.

After a run, re-read the source for scars you found by reading that the lexicon did not match, and append each missing term to `scar-lexicon.txt` with a dated `# +YYYY-MM-DD from <app>` comment. Only add terms. If you bounded coverage (sampled files, capped hits), say so in the run summary.

## Guardrails

- Read-only on the analyzed app: read files, `strings`, `sqlite3 .schema` only. Never modify, run, or fix the target. Name encrypted blobs; do not decrypt.
- Truth is the entry plus its verbatim occurrence; keep the verbatim comment so the scar can be re-verified.
- Mine and classify from primary sources yourself. Delegate to subagents only for breadth (many repos at once), not judgment.
