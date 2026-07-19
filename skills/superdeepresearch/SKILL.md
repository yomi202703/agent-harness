---
name: superdeepresearch
description: >-
  Continuous deep-research loop that builds one persistent, verified knowledge-graph vault per topic (Karpathy LLM-Wiki: sources + concept/method hubs + query answers) and keeps drilling by machine-generating the next frontier from graph gaps, so it never stalls on "no terms left". Unattended-first: a human touches it only at the kick-off, where an owner-intake phase sets scope / constraints / completion condition (unconstrained by default). Fires when the owner wants a theme tracked deeply, exhaustively, and continuously (e.g. 「このテーマを深く網羅的に継続で追いたい」). Not for one-shot questions (use deep-strict / WebSearch).
---

# superdeepresearch

Fixed cycle P0 orient → P1 query → P2 sweep → P3 verify → P4 ingest → P5 lint+critic, driven unattended after an attended kick-off; the P5 critic feeds the next P0. The WHY and history behind every rule below live in `_dev/decisions.md`, never inline here.

## Primary deliverable: the verified exploration map
The output is a persistent verified knowledge graph plus the query answers bound into it. Primary unit = the concept/method hubs (the append layer where refutations, reinforcements, and updates about one point pile onto its hub); source pages are their provenance (the primary-acquisition anchor carrying localization / grounding / refute). A source node is never dropped. Judge each cycle on coverage added AND verification depth (new nodes well-grounded, refuted, and non-orphan); a cycle strong on one and empty on the other has under-produced.

Exploration is UNCONSTRAINED by default: chart the whole decision space, not a slice bent toward one environment or use. A direction / constraint / sub-question is an optional per-run input (from intake or mid-run steering) ── converge there when given, else explore freely. Never pin a free variable on your own.

## Scope and question-design
Keep owner-unpinned variables (target model, method, data, ...) open ── pinning one on your own is where framing errors come from. Hold conclusions as functions of them (curves), and cover every choice layer, never narrowing to one slice. When a question would pin a free variable, place the negation and the unconstrained option as EQUALS beside the pinning option. Selecting a loop-authored option never pins; only an explicit owner commitment pins, recorded in the assumptions register.

## Run intake (once, at kick-off)
A run opens with a one-time intake that fixes owner intent so the loop never invents scope silently. It runs once, before cycle 1, never per cycle. Procedure: reference/intake.md.
- Attended kick-off (a human present, INCLUDING starting a night-run before sleeping): FIRST orient with a light WebSearch on the topic (a few queries) to ground the questions in the CURRENT landscape, not the model's training-cutoff priors ── this sharpens them and surfaces the real current sub-directions to offer as EQUAL options (time-boxed; question-design orientation, not research, not written to the vault). THEN ask a few sharp questions with AskUserQuestion under the question-design discipline. Cover: direction-or-free / constraints-or-none / completion condition (N rounds | coverage target | a question answered | until stopped) / deliverable shape. Defaults = free / none / until stopped / vault map + report.
- Continuation (later cycle or auto-wakeup of an existing run): no intake; read the scope already in the vault STATUS.md.
- Headless kick-off (cron / CI, nobody to ask): skip, use defaults, defer the questions to the report. Never block an autonomous run on intake.
Write answers into the vault STATUS.md `## scope` block (preserved verbatim across the per-cycle rewrite) and owner commitments into the assumptions register. The completion condition is a real stop trigger, additional to convergence.

## Hermetic run (no priors from past runs)
A run reads ONLY its own vault plus the skill mechanism. Never read other topic vaults, other runs' conclusions, or the skill's `_dev` history as priors, and never model a new vault's structure/schema/framing on a past one ── treating a past vault as a template imports its framing and its mistakes. Derive scope, structure, and taxonomy fresh from the topic. Hold the skill's own doctrine as provisional, not settled law: a run may find a standing rule wrong and say so. Only intra-topic memory (a run's own vault across its own cycles) carries forward. An owner explicitly pointing at a prior artifact is a per-run instruction, never an automatic prior.

## Executors (three layers, disposable context)
Split into three layers so no single context accumulates the whole topic (one main carrying receipt/write/verify/dialogue at once starts answering from memory against the vault under load). Pin every agent to opus/sonnet explicitly; never inherit Fable. Full procedure and prompt templates: reference/night-run.md.
- Coordinator (the true main / driver's seat): carries ONLY the gate verdict and a bounded report. Dispatches cycle executors, accepts their reports by reading the vault diff (not the prose), branches on the gate, schedules the next cycle, writes the morning report. Never pulls raw into its context. Budget: ≤ a few thousand tokens/cycle.
- Cycle executor (opus, one fresh context per cycle): runs P0→P5 then is discarded. Synthesis / per-claim verify / completeness critic live here. Returns a bounded report, never its raw working set. Budget: ≤ ~100k tokens.
- Sweep workers (sonnet, one per surface): breadth search / extraction / drafting, with the nodemap (existing node ids) frozen and handed down. Return contract is a TYPED ARTIFACT, not an instruction: the worker writes `reports/cycle<N>-<surface>.json` (changed-node list + one line each + open questions + unavailable) and `scripts/worker_report.py` validates it ── entry caps, per-line char caps, unknown-field rejection, and every claimed node must exist in the vault. A rejected report is a FAILED unit, never a thin one; the cycle executor must not hand-repair it. An invariant a worker can break by ignoring a sentence is not enforced.

Compose existing skills; this skill owns only loop control and the vault schema. deep-strict owns the P2 sweep and P3 verify craft. The Karpathy LLM-Wiki owns the vault's three layers and ingest/query/lint. The harvest recent-arrivals slice supplies fresh in-domain material; cn-search is the CN-source igniter.

## Night-run conduct (unattended)
The owner starts one run before sleeping and the coordinator drives cycles until morning; the driver's seat is a live session plus the loop skill / ScheduleWakeup (fallback: cron headless).
- No AskUserQuestion mid-run; intake is the one attended touch point, at kick-off.
- Do not pin free variables. A decision needing an owner commitment becomes a question candidate in the morning report, never a mid-run block.
- Parallelism is within a cycle (per-surface workers + per-target read/refute); cycles run serially, one fresh cycle-executor context each.
- Phase-close principle: a mandatory phase closes only on a machine-checkable artifact from a SEPARATE executor. Today this is the load-bearing refutation pass (a separate executor settles each hub's `refute` verdict).

## Layout (mechanism and vault, separated)
The mechanism is this skill: SKILL.md, reference/ (procedures), scripts/ (lint, gap report, index). The vault is per-topic data, switched with `--vault PATH` (default `$SDR_ROOT` or `~/superdeepresearch/<topic>/`): sources/ concepts/ methods/ queries/ plus STATUS.md (its top `## scope` block is the run mandate; a light snapshot below), index.md, dictionary.md, and a slim decisions.md + assumptions register. dictionary.md is the DEFINITION layer ── floor-closed grounded definitions of the topic's frontier terms (definition only, NO verdict/ranking), distinct from the concept/method hubs (the argument layer). It grounds a fresh executor's comprehension in the localized primaries instead of its training-cutoff memory, and P0/P1 read it to compose queries in the right terms of art. It is a governance/definition doc, excluded from the wiki-node scans (gaps.py/lint.py) like STATUS/decisions, but NOT from the quote check: each entry cites its primary the same way a ledger line does (`([[sources/<node>]], q: "<span>")`), because a definition layer that claims grounding and is never verified is where cutoff-memory re-enters. A term with no span in a localized primary is an un-closed term (frontier fuel), not an entry. (Per-vault now; a cross-topic global dictionary is a later step ── see `_dev/plan/dictionary-cycle.md`.) git history is the operation log (no log.md); gaps.py output is the frontier (no hand-maintained TODO). The schema is not copied into the vault ── it lives once in reference/vault-schema.md. Vaults never live under the skill (~/.claude is a shared git tree; a vault there bloats it).

## Two edge kinds and surfaces
interpretive edge = hand-written wikilink (semantic). fact-edge = mechanically raised from primary data (citations/lineage, reference/citation-graph.md), injected as marked-block wikilinks so the topology stands and the interpretive layer stays auditable (a citation with no wikilink = a gleaning miss). Delegate visualization to existing surfaces (Obsidian graph view / ivy), which draw wikilinks natively; never build display-only deliverables (HTML force-directed etc.) ── that is wheel reinvention and double maintenance. When a human surface already exists, pour data into it.

## Never-stall doctrine (five frontier sources, four endogenous + one exogenous)
The frontier is machine-generated from the wiki and other fields, never from AI imagination. FOUR of the five are ENDOGENOUS ── they derive the next question from what the vault already holds, so none of them can surface work that is unconnected to the current graph. The fifth exists to cover exactly that blind spot; running without it makes a loop converge on its own cluster and call it the field.
- gap-fuel (endogenous): orphans, single-mention entities, unverified verdicts, missing concept pages, unresolved wikilinks (scripts/gaps.py).
- relatedness-mining (endogenous): new queries raised from existing edges/clusters (bridge/analogy, dense-cluster adjacency, shared-baseline lineage, concept-pair); cross-domain breadth enters here. Run every P0.
- freshness-decay (endogenous ── REVISIT, not discovery): each node's `last_searched` + `refresh_ttl`; on expiry it re-enters the frontier. This re-checks material already held; it never finds material never held. Do not count it as coverage of "what is new".
- citation-frontier (endogenous, and BACKWARD-looking): works cited by multiple corpus materials but not ingested, in external in-degree order (scripts/cite_graph.py; substrate filtered by a human). Citations only point at the past, so a recent arrival is structurally invisible here.
- arrival-sweep (EXOGENOUS): recent publication months that the corpus has barely touched, taken from per-month corpus density rather than from any node (gaps.py `arrival_gap`; the harvest recent-arrivals slice is its sweep arm). It requires NO connection to the existing graph ── that is the whole point. Measured on a live vault: the four endogenous sources built 32 papers across five older months but only 11 across the six most recent, and an external survey named 15 relevant papers the frontier had never once generated.
Stop only on true convergence, and even then emit escalation-as-report (open gaps / unexplored links / citation candidates / rotten nodes), never "no terms left" ── that means a generation source is not running. The human changes direction, never whether to continue.

## Yield-aware allocation
Sources are not equal-yield and yield shifts with corpus state, so do not fix a ranking: measure and reallocate. Record `via:` on every source and tally survival (verdict settled / non-orphan / load-bearing) per source (`yield_by_via`). Lean budget toward high-yield sources but keep a floor on every source and never zero any (cutting freshness causes echo-chamber formation). Saturation signal = high internal self-citation density in the dominant cluster → a graph left alone turns self-confirming, so lean exogenous (implementation, other-field via relatedness bridge) and disconfirming (freshness × adversarial, un-ingested citations). Re-measure per topic.

## assumption-audit
Framing error (a premise nobody fixed becoming load-bearing on thin grounding) is the biggest failure mode, at "high fanout × thin grounding".
- Machine: gaps.py `assumption_risk` (weak grounding [assumption, plus the legacy abstract/relaxed/lossy values] × inbound≥2) and `missing_grounding` (high inbound, grounding unset).
- Judgment (the machine cannot catch a premise that never became a node): before declaring convergence or a big conclusion, write out the framing's load-bearing premises and each one's grounding; a zero-grounding load-bearing premise goes to a disconfirmation sweep.

## Primary-acquisition discipline (ingest = localize, unconditionally)
Ingesting a source = acquiring its original locally, as one unit, regardless of load-bearing status (never leave an original un-localized on the bet that it will not later become load-bearing). How far you read it is a separate axis (the grounding field). Never assign a verdict or promote to load-bearing from a summary; every claim quotes the original (reference/vault-schema.md "Quoted citation").
- arxiv/papers: harvest saves the PDF AND the full text beside it as `raw/arxiv/<id>.md` (the whole paper as plain text). Transcribe the receipt's `localization` and copy its `md` key into `source:`. READ THAT FILE, never the `meta.json` abstract ── cover-to-cover here is a local file read, not a PDF chore. Cover-to-cover = `pdf-full`, substantial = `pdf_read`.
- HuggingFace / GitHub: clone; read card/config/kernels (grounding: code-read). Implementations are the verification surface of paper claims.
- Clone/download into the scratchpad; read only (no build/run/install/weights). Huge repos: code/config/card only.
- Only exception: the original is unreachable ── record `localization: unavailable:<reason>`; it can never be load-bearing, and it is the ONLY abstract-level case (`abstract` is not a legal grounding value). "Abstract because it is a hassle" is not allowed.
Record `localization` (`pdf-saved:<path>` / `cloned:<path>` / `unavailable:<reason>`) on every source; never create an unlocalized node. Write grounding honestly on the ladder (code-read / pdf-full / pdf_read / assumption; reference/vault-schema.md). Grounding is a self-report, so it is not what the gate trusts ── the quote check is.

## Promotion gate (before anything becomes load-bearing)
Promoting a claim/source to load-bearing, or declaring convergence / a big conclusion, requires ALL of:
- every claim quotes its original verbatim and the quote is FOUND there (scripts/quotes.py; the one condition the machine re-derives rather than takes on trust).
- grounding ≥ pdf-full / code-read (there is no abstract-level rung).
- survived one refutation pass (deep-strict adversarial + per-claim grounding) ── summary-sourced numbers inflate either way, only the original separates a robust conclusion from a fragile one; record `refute: survived|weakened|refuted`.
- framing premises surfaced in the assumptions register; reversals persist via superseded_by, not rewrites.
Machine gate: before a big conclusion, run gaps.py and require `assumption_risk`, `missing_grounding`, `unrefuted_load_bearing`, `grounding_claim_violation`, `quote_not_found`, `claim_without_quote`, `quote_unresolvable` empty or explicitly dispositioned. Never declare convergence while non-empty. `grounding_claim_violation` is fanout-independent (`verdict: confirmed` or `refute: survived` on non-primary grounding), so it also catches a low-inbound confirmed-from-abstract node the inbound≥2 signals miss; `refute_missing_provenance` (settled `refute` with no `refute_by`) is reported + lint-surfaced as backfill, not yet a hard block. This is enforcement, not discretion. Procedure: reference/promotion-gate.md. It fires at the adoption boundary (when something becomes load-bearing); unverified/fresh sources may be ingested and catalogued freely until then.

## One cycle
Charts and verifies; no mandatory generative phase. A cycle is complete when it adds coverage and settles verdicts on what it touched, with the load-bearing subset refuted. Draw queries from the four generation sources, leaning per yield-aware.
- P0 orient: run the quota governor (`python3 ~/.claude/governor.py check --json`); on `park`, stop-and-report with the window reset as the resume time (fails open to `go`). Then read the vault: gaps.py (missing + `arrival_gap`, the under-swept recent months), relatedness-mining (edges/clusters), `cite_graph.py analyze` missing_refs (un-ingested foundations). Bootstrap: an empty vault has no gaps ── cycle 1 derives 8-12 seed keyword queries from the topic and tags `via: seed | <query>` (citation-hop items `citation | 1-hop citation expansion`). Then run `scripts/gate.py --vault <v>` for the typed verdict (continue|escalate|switch|stop-and-report; rules in gate_rules.json), deposited as a decaying trace `<vault>/gate-verdict.json`; branch on it and carry it into the report. Converge only when the frontier is empty AND all nodes fresh, OR the intake completion condition is met.
- P1 query: each frontier item becomes a search target, tagged with a routing attribute (papers / hf / github / web; reference/frontier-derivation.md). Axes: in-domain freshness, verification of relatedness links, cross-field bridges. Consult dictionary.md when composing queries: use its grounded terms of art (the precise mechanism / baseline / regime names) so coverage and disconfirming queries hit primaries instead of generic noise; a frontier term the query needs that is absent from the dictionary is itself a definition gap to record.
- P2 sweep: surfaces run in parallel ── papers = one `trawl harvest --vault <v> --queries <queries.json>` call (openalex + arxiv + 1-hop citation via Semantic Scholar, openalex `referenced_works` fallback; eager arxiv localization; receipts to `raw/harvest-<stamp>.jsonl`); hf/github/web = one sonnet worker each. Freshness and disconfirming searches keep a WebSearch floor. Fallback: a frontier query absent from every receipt's `via.queries` falls back to WebSearch, tagged `via: websearch-fallback | <query>`. Harvest also pulls a recent-arrivals slice (`--recent-months` / `--recent-quota`) as fresh coverage fuel; P3 stays date-neutral (a recent arrival is a seed, not a warrant). "Recent / latest" is always relative to the REAL current date from the environment (the harness-injected date, which gaps.py reads as `today`), NEVER the model's training-cutoff sense of now. Apply it via deep-strict's freshness craft, which owns this: the literal current year-month rides the freshness axis only; the canonical axis stays undated so year tokens never bury the standard/foundational answer.
- P3 verify: transcribe trawl receipts into frontmatter (`localization` verbatim; `md` → `source:`; `via` = frontier axis + query). Per-claim verify with deep-strict Phase 3 on primaries, reading the full text at `raw/arxiv/<id>.md`; never judge from abstracts. Before recording that an implementation contradicts a paper's claim, OPEN THE PAPER ── a repo and a paper reporting different numbers are usually different configurations, not a refutation. The load-bearing subset (high-inbound hubs) gets a refutation pass from a SEPARATE executor, settling `refute`.
- P4 ingest: two layers. (1) Provenance ── localize before creating the source node (arxiv already localized by harvest; else `trawl localize <id>`; GitHub/HF via `trawl clone <owner/repo|hf:org/model>`, copy `cloned:<path>`), distill the page, re-extract misses with gleaning, normalize mentions via entity resolution (reference/gleaning-resolution.md), tag `via:`, inject fact-edges via `cite_graph.py inject`. Sources include model hubs and code repos; a source is never dropped. (2) Argument (the primary act) ── route each finding to the point it bears on (its concept/method hub) and APPEND one ledger entry there (type reinforce | refute | update, dated, citing the source WITH a verbatim quote from its original, stating how it moves the point's current answer); then rewrite the hub's `## current` if the answer changed (the old rationale stays in the ledger). A new point with no hub yet = create the hub. This is where the deliverable accretes; the source page is only its provenance (hub structure: reference/vault-schema.md). Verdict grading at ingest: a source carrying no own result (survey / catalogue / map node) takes `verdict: reference` and no `refute` (nothing of its own to refute), NOT `confirmed` ── mis-grading a result-less abstract as `confirmed` is what lets it pose as verified; `verdict: confirmed` and `refute: survived` each require grounding ≥ pdf_read/code-read (gaps.py `grounding_claim_violation`, fanout-independent), and any `refute` set requires `refute_by` naming the separate executor that settled it. At cycle end run `trawl gc --vault <v>` (dry-run) to surface un-ingested raw artifacts.
- P5 lint+critic: `scripts/lint.py` + `scripts/gen_index.py` regenerate the index and check dead links/orphans/dups. The completeness critic ("what modality/area/claim remains uncovered or unverified") feeds the next P0. Run assumption-audit (feed gaps.py assumption_risk into the frontier). Before declaring convergence or a big conclusion, run `gate.py --context pre-conclusion`: a non-`continue` verdict blocks it until the named signals are dispositioned.

## Query composition (grounded, not circular)
Compose a query answer from the evidence layers (sources + concepts + methods), never from other query pages. Main cross-checks the composed answer against the concept/method hubs and the ledger afterwards.

## Eval-contamination prevention
When composing an answer independently (a query, a synthesis), never seed the executor with the conclusion you hope for; give it the evidence layers and a neutral task. Follow the four executor rules (global reference/llm-executor-prompts.md).

## Dialogue and ranking (hub-mediated)
Answer recommendation/ranking questions with a fresh reader (opus) over the concept/method hubs and their sources ── read the hub, do not rebuild it, and do not seed the reader with a conclusion. Ranking discipline (bans, independent of any comparison surface):
- State filter exclusions explicitly; a subject filtered out is NAMED, not silently dropped.
- Never average across regimes; comparison is legal only within one regime, and a family claim is a plurality of within-regime results, never a laundered mean.
- A single head-to-head duel is one data point, not a field-level conclusion.

## scripts (vault-analysis only)
`python3 scripts/<cmd>.py --vault <v>`. gaps.py emits the frontier gap report as JSON (orphans, single_inbound, sources_missing_verdict, stale, arrival_gap, sources_total, assumption_risk, missing_grounding, unrefuted_load_bearing, grounding_claim_violation, refute_missing_provenance, quote_not_found, claim_without_quote, quote_unresolvable, quotes_ok, unlocalized, yield_by_via, frontier_size); its orphan scan skips raw/clones/** (a clone is ONE source node, not one per vendored README) and raw primaries already claimed by a source node's `source:`. quotes.py re-checks every cited verbatim span against its localized original (imported by gaps.py and lint.py so the quote syntax and normalization live in one place). lint.py checks dead links + orphans + refute_no_provenance (its orphans exclude raw/; gaps.py's include raw/ un-ingested primaries ── frontier fuel). gate.py turns the gaps+lint signals into the typed verdict via gate_rules.json (model self-reported confidence is a forbidden input). gen_index.py regenerates index.md. worker_report.py validates a sweep worker's typed return (reject, never repair). cite_graph.py analyzes the citation graph and injects fact-edges. Acquisition (harvest / localize / clone / gc / probe) lives in the external trawl CLI (`~/Projects/trawl/trawl.py`), not here.

## Vault governance (minimal ── the vault is a machine artifact)
The vault is machine-driven and git-tracked, so it does NOT carry the full human-project governance set, and the coordinator (main) does NOT keep folders comprehensively ── that contradicts its carry-almost-nothing role. The machine layer subsumes most of it: git history is the operation log (no log.md); gaps.py's frontier is the next-actions queue (no hand-maintained TODO); each hub's `## ledger` is the per-point argument + refutation history (no per-point vault decisions). What remains is small:
- STATUS.md: the top `## scope` block (owner intent from intake, durable, preserved verbatim across the rewrite) + a light current snapshot below it. The one hand-touched doc.
- decisions.md: cross-cutting declarations ONLY ── convergence declarations and big framing reversals (append-only, rare). Not per-op (git), not per-point (hub ledgers).
- the assumptions register (assumption / owner-committed? / grounding / what would falsify it): MACHINE-FED ── gaps.py's `assumption_risk` / `missing_grounding` / `unrefuted_load_bearing` populate the risk signals and the P5 critic surfaces framing premises; it is not main's hand-maintenance. No load-bearing on uncommitted assumptions, none short of the original, none before refutation. A surfacing device, not an auto-eliminator (refutation-count elimination induces base-rate neglect).
This concerns the VAULT only. The skill's own repo-side governance (`_dev/` plan / decisions / STATUS) is a separate human-read dev ledger and keeps the full four-role model.

## Return shape
```
DONE superdeepresearch cycle N (--vault <v>)
- coverage (primary): +regions charted <families/regimes> / new sources <n> / clones <repos>
- ingest: +nodes <n> / +edges <n> / gleaning refills <n>
- frontier(P0): gap <n> / relatedness <n> / stale <n> / arrival-gap <months> / citation-missing <n> / assumption-risk <n> / unrefuted-lb <n> / grounding-claim-violation <n> / refute-missing-provenance <n> / unlocalized <n>
- gate: verdict <...> (rule <name>; previous <verdict|none>)
- yield allocation: yield_by_via per source + this cycle's lean (coverage vs verification; freshness floor kept)
- sweep+verify: grounded <confirmed/contested> / refuted <survived/weakened/refuted>
- lint: pages <n> / edges <n> / unresolved <n> / orphan <n>
- citation: quotes_ok <n> / quote-not-found <n> / claim-without-quote <n> / quote-unresolvable <n>
- next P0 frontier: <critic output>
```
When stuck, return BLOCKED with what blocked where, the options, and your read.

## reference/
- intake.md: the kick-off owner-intent phase (attended questions vs headless skip; writes scope + completion condition into the vault).
- promotion-gate.md: the load-bearing/convergence gate (grounding + refutation survival + assumption surfacing), the `refute` field, machine checks.
- loop-controller.md: running cycles, the stop rule, escalation-as-report.
- frontier-derivation.md: gaps.py gap kinds, gap→query conversion, the routing attribute.
- relatedness-mining.md: the four patterns.
- citation-graph.md: fact-edge acquisition, the citation frontier, wikilink injection.
- gleaning-resolution.md: gleaning and entity resolution.
- freshness-ledger.md: last_searched / refresh_ttl and TTL judgment.
- vault-schema.md: the vault schema (single source, skill-side; not copied into vaults).
- night-run.md: the three-layer unattended run ── coordinator procedure, prompt templates, budget proxy, morning-report shape.
