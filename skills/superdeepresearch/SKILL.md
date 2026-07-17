---
name: superdeepresearch
description: Continuous deep-research loop that keeps drilling into one theme. Integrates search and a persistent knowledge graph (Karpathy LLM-Wiki) into one cycle and machine-generates the frontier from graph incompleteness and cross-domain donors, so it never stalls on "no terms left / nothing to gain from another pass". Fires when the owner asks to track a theme deeply, exhaustively, and continuously (e.g. 「このテーマを深く網羅的に継続で追いたい」). One-shot questions are out of scope (use plain deep-strict / WebSearch). Deliverables = a persistent per-topic vault (sources/concepts/methods/ideas/donors/queries), query answers bound back into it, and a state report per cycle.
---

# superdeepresearch

Fixed loop P0 orient → P1 query → P2 sweep → P3 verify → P4 ingest → P5 lint+critic. The P5 completeness critic becomes the next cycle's P0 frontier.

## Scope (decision space; never pin to one point)
A topic's exploration target is the whole decision space, not a deep dive on one fixed option. Variables the owner has not explicitly pinned (target model, method, data, ...) stay open as free variables; do not pin them to one point on your own (pinning is where framing errors come from). Hold conclusions as functions of those variables = curves (e.g. a lever's cost/benefit as a function of scale × structure). When the decision space has multiple choice layers (candidates × how-to-build × operations, ...), the loop covers all layers, never narrowing to one layer's slice. When the owner narrows the direction, converge there.

## Executors and compose
The executor is main. Judgment (synthesis / projection / per-claim verify / completeness critic) stays with main or an opus subagent. Breadth search and extraction/gleaning go to sonnet subagents. Pin agents to opus/sonnet explicitly (never inherit Fable).

Compose existing skills; this skill owns only loop control, the donor/projection layer, and the vault schema. deep-strict owns the P2 sweep and P3 verify craft (freshness axis + canonical axis + adversarial + per-claim grounding). The Karpathy LLM-Wiki owns the vault's three layers and ingest/query/lint. zeitgeist is the donor-discovery firehose; cn-search is the CN-source igniter.

## Layout (mechanism and vault, separated)
The mechanism is this skill: SKILL.md, reference/ (procedures), and scripts/ (lint, gap report, index regeneration).

The vault is per-topic data, switched with `--vault PATH` (default `$SDR_ROOT` or `~/superdeepresearch/<topic>/`). Inside a vault: sources/ concepts/ methods/ ideas/ donors/ queries/ plus CLAUDE.md (vault schema), index.md, and log.md. Vaults never live under the skill (~/.claude is a shared git tree; holding topic vaults there bloats it). Repos that already carry a vault are operated via `--vault <path>`.

## Two edge kinds and existing surfaces
Vault links come in two systems. interpretive edge = hand-written wikilink (LLM judgment, semantic relation). fact-edge = edges raised mechanically from primary data such as citations/lineage (reference/citation-graph.md). Injecting fact-edges as wikilinks makes the topology stand without waiting for interpretation, and lets the interpretive layer be audited/reinforced independently (a citation with no wikilink = a gleaning miss).

Visualization is delegated to the existing human surfaces (Obsidian graph view / ivy). They draw wikilinks natively, so never build display-only deliverables (HTML force-directed etc.): that is wheel reinvention and double maintenance. Keep the data layer (fetched JSON) and the injection script; rendering belongs to existing tools. General rule: when a human surface already exists, pour data into it.

## Never-stall doctrine
The frontier (what to search next) is machine-generated from the wiki and from other fields, not from AI imagination. Five generation sources, one stop rule.

Frontier generation sources:
- gap-fuel is what is missing. Orphan nodes, single-mention entities, unverified verdicts, missing concept pages, and unresolved wikilinks become search queries as-is. While open edges exist, "out of terms" cannot happen. `scripts/gaps.py` extracts these mechanically.
- relatedness-mining is generative fuel raised from the connections of what already exists. Read the wiki and raise new queries from existing edges/clusters. The wiki is a sink for results and simultaneously a source of query ideas. bridge/analogy (another family shares the same mechanism → what other donors could cross over), dense-cluster adjacency, shared-baseline lineage, concept-pair combination. Run it every P0.
- freshness-decay is what has rotted. Convergence is only ever "as of date X". Each node carries `last_searched` and `refresh_ttl`; on expiry it re-enters the frontier. Snapshots rot (model-cutoff staleness is the personal version of this).
- donor-frontier is what lies outside. In-domain is bounded and converges, but cross-domain donors are unbounded; donor projection keeps generating search directions.
- citation-frontier is what citations point at. Walk each source's references/citers via a citation API and take works cited by multiple corpus materials but not yet ingested (top external in-degree) as candidates. It exposes missing foundational literature with firmer footing than gap-fuel; ingesting internalizes it and the hubs reshape. `scripts/cite_graph.py` and reference/citation-graph.md. Substrate (generic foundations that are not levers of the topic) is filtered by a human.

Stop rule escalation-as-report: a stop is a state report, not a dead end (open gaps / unexplored links seen by relatedness / new donors / rotten nodes / promoted idea candidates). The human changes only the direction, never "whether to continue"; autonomous continuation is fine. Never output "no terms left": that is a symptom that one of the frontier generation sources is not running.

## Yield-aware allocation (sources are not equal-yield; lean toward what breaks the echo chamber)
The five generation sources are not equivalent. Yield depends on corpus state: in a young/sparse topic, in-domain (gap, relatedness) yields high; in a mature dense cluster it saturates and value moves to the edge (donor, citation-gap, implementation clones, refutation). This observation overfits easily, so do not bake it into a fixed ranking; the loop measures its own yield and reallocates:
- Measure: record `via:` on every source (which generation source, which query produced it) and tally survival (verdict settled, non-orphan, became load-bearing) per generation source. "Where did this idea come from" becomes structurally answerable, and yield becomes visible.
- Lean: shift search budget toward high-yield sources, but keep a floor on every source and never zero any of them (cutting freshness or donor causes false convergence / echo-chamber formation).
- Saturation signal: high internal self-citation density in [[reference/citation-graph]] (the dominant cluster citing itself) = in-domain search has saturated and confirmation bias is growing. There, lean toward exogenous (donor, implementation, other fields) and disconfirming (freshness × adversarial, citations pointing at un-ingested work) sources. A dense knowledge graph left alone turns self-confirming, so structurally thicken the exogenous and disconfirming sides.
- Re-measure per topic. Never carry one topic's allocation into another.

## assumption-audit (surface framing risk with machine + judgment)
The biggest failure mode is framing error = pinning a premise nobody fixed to one point and letting it become load-bearing. It happens at the intersection of "many depend on it (high fanout) × thin grounding". Two layers of defense:
- Machine: `scripts/gaps.py` `assumption_risk` (explicitly weak grounding [abstract/assumption/relaxed/lossy] × inbound≥2, ranked by risk) and `missing_grounding` (high inbound but grounding unset). The former is a target for promotion to primary; the latter is a grounding backfill.
- Judgment: implicit premises that never appear as nodes cannot be caught by machine (past pinnings were often not even nodes). So per the P5 critic and the Scope section, before declaring convergence or a big conclusion, explicitly write out "the load-bearing premises of the current framing, and the grounding of each". A load-bearing premise with zero grounding is framing risk and goes to a disconfirmation sweep.

## Primary-acquisition discipline (ingest = localize, unconditionally; never judge from abstracts)
Ingesting a source into the wiki = acquiring its original locally, as one unit. Localization is unconditionally required and does not branch on load-bearing status (never structurally create "we later promote it to load-bearing and the original is not at hand"). How far you read what you acquired is a separate axis, recorded in the grounding field. By kind:
- arxiv/papers: always save the original PDF locally before ingest (into the raw layer; immutable). The P2 `trawl harvest` sweep already saves harvested arxiv PDFs eagerly, so for those localization is automatic ── you only transcribe the receipt's `localization` into frontmatter. Reading the body cover-to-cover gives grounding `pdf-full` (a substantial-but-partial read is `pdf_read`); see the grounding ladder in reference/vault-schema.md. Never assign a verdict or promote to load-bearing from the abstract alone.
- HuggingFace: always clone. Clone and read model card + repo (config, implementation code) (grounding: code-read). Never judge from web summaries or README fragments.
- GitHub: always clone. Clone the repo and read the real kernels, real speeds, and configs (grounding: code-read). The concretes and measurements papers abstract away live here (implementations are the verification/refutation surface of paper claims).
- Clone/download into the scratchpad; read only (no build / run / pip install / weights download). For huge repos, code/config/card only.
- The only exception is "the original is unreachable" (paywall, deleted repo, fetch failure). Only then park it at abstract level in the catalog, state the reason in frontmatter at ingest (`localization: unavailable:<reason>`), and it can never be load-bearing. "Abstract because it is a hassle" is not allowed.
- Record localization in the source frontmatter `localization` field (`pdf-saved:<path>` / `cloned:<path>` / `unavailable:<reason>`). Never create an unlocalized source node.
- assumption-audit (gaps.py) highlights load-bearing sources stuck at abstract/unlocalized; those must be raised to primary. Write grounding honestly along the ladder (code-read / pdf-full / pdf_read / abstract / assumption; reference/vault-schema.md) so this discipline stays measurable.

## Promotion gate (mandatory before anything becomes load-bearing; enforcement, not doctrine)
The doctrine (scope, assumption-audit, primary acquisition, deep-strict refutation) lives in this file, but prose procedures get skipped in the heat of execution. So make it a gate that blocks progress, plus machine signals. Promoting a claim/source to load-bearing, or declaring convergence / a big conclusion, happens only when all of these hold:
- grounding ≥ pdf-full / code-read. Abstract-level load-bearing is not allowed ("Primary-acquisition discipline").
- It survived one refutation pass (refute-before-trust: deep-strict adversarial + per-claim grounding. Optimism and pessimism can both be inflated when abstract-sourced; only the original text separates robust conclusions from fragile numbers).
- Framing premises are surfaced in the register. Never stack load-bearing on an uncommitted assumption. Reversals persist via superseded_by, not rewrites.
Machine gate: before a big conclusion / convergence declaration, run `scripts/gaps.py` and require `assumption_risk` (weak grounding × dependency), `missing_grounding`, and `unrefuted_load_bearing` (depended-on source without a refutation record) to be empty or explicitly dispositioned. Record refutation passes in frontmatter as `refute: survived|weakened|refuted` so the gate is machine-measurable. Never declare convergence while non-empty. A mandatory check, not executor discretion. Procedure = reference/promotion-gate.md.

## One cycle
- P0 orient: read the vault two ways. `scripts/gaps.py --vault <v>` extracts what is missing mechanically; relatedness-mining (reference) raises new queries from existing edges/clusters; `scripts/cite_graph.py --vault <v> analyze` missing_refs picks up un-ingested foundations that citations point at. Only when the frontier is empty AND the donor queue is empty AND all nodes are fresh, declare "converged as of today", schedule a refresh, and emit escalation-as-report. Bootstrap: on an empty vault there are no gaps to read yet, so cycle 1 derives 8-12 seed keyword queries from the topic statement and tags everything `via: seed | <query>` (citation-hop items get `citation | 1-hop citation expansion` as documented in reference/vault-schema.md).
- P1 query: each frontier item becomes a search target. Axes: in-domain freshness, verification of relatedness links, cross-domain donors.
- P2 sweep: in-domain sweep = P1's frontier queries compressed to keywords, written to a JSON list file, and fanned out in one `python3 ~/Projects/trawl/trawl.py harvest --vault <v> --queries <queries.json> [--max-new N] [--per-query N]` call per cycle (search fan-out is openalex + arxiv only; 1-hop citation expansion uses Semantic Scholar batch, with openalex `referenced_works` as the fallback, and runs with or without `S2_API_KEY` ── the key only raises S2 rate limits; eager arxiv localization; receipts to `raw/harvest-<stamp>.jsonl`). Judgment-heavy reading still uses deep-strict Phase 1a (parallel Explore subagents, sonnet). The donor sweep still reuses the zeitgeist firehose, and freshness/donor searches still go through WebSearch; the disconfirming sweep's open-web component (blog critiques, retractions, community disconfirmation) also keeps its WebSearch floor, independent of the per-query fallback below. Fallback: if harvest returns nothing useful for a specific frontier query ── detected as a frontier query absent from every receipt line's `via.queries` ── that query alone falls back to WebSearch and the resulting source is tagged `via: websearch-fallback | <query>`.
- P3 verify: acquisition is now transcription of trawl receipts into the source frontmatter (`localization` copied verbatim from the receipt; `via` set from the frontier axis that raised the query plus that query), not manual fetching ── arxiv papers arrive already localized by the P2 harvest (eager). Then per-claim verify with deep-strict Phase 3 (see "Primary-acquisition discipline" above). Verdicts settle on primaries; never delegate quality judgment to auto-extraction or abstracts.
- P4 ingest: localize the original before creating the source node (primary-acquisition discipline, unconditional). arxiv papers are already localized by the P2 harvest (eager), so transcribe the receipt's `localization` into frontmatter rather than fetching again. If a wanted arxiv paper has no harvest receipt (it fell below `--max-new`), run `python3 ~/Projects/trawl/trawl.py localize <id> --vault <v>` before creating the node. GitHub/HF clones stay lazy ── run `python3 ~/Projects/trawl/trawl.py clone <owner/repo|hf:org/model> --vault <v>` at the ingest decision and copy its `cloned:<path>` receipt into `localization`. Never create an unlocalized source node (exception only when unreachable, reason stated in frontmatter). Then distill the source page, re-extract misses with gleaning, and normalize mentions to the controlled vocabulary via entity resolution to avoid duplicate nodes (reference/gleaning-resolution.md). Donor mechanisms become nodes in donors/ and are constraint-projected with the projection lens (reference/donor-projection.md). Sources are not only papers (model hubs, code repos, and implementations are primary materials too). Tag each source with `via:` (which generation source, which query) so yield-aware allocation stays measurable. Inject fetched fact-edges (citations/lineage) as marked-block wikilinks via `cite_graph.py inject` (reference/citation-graph.md). The added edges become the next cycle's fresh relatedness surface at P0. At cycle end run `python3 ~/Projects/trawl/trawl.py gc --vault <v>` (dry-run) to surface harvested raw artifacts that no source node ingested.
- P5 lint+critic: `scripts/lint.py` and `scripts/gen_index.py` regenerate the index and check dead links/orphans/dups. The completeness critic asks "what modality/area/claim remains uncovered or unverified", and its output becomes the next cycle's P0 frontier. Also run assumption-audit: feed gaps.py assumption_risk into the frontier (promotion to primary), and in cycles that produce big conclusions, enumerate the framing's load-bearing premises and their grounding.

## projection lens
Hand donor mechanism M to opus and project onto the concept layer: does this topic's constraint set admit a version of M, where does it break, and what is the in-field version? If it survives, promote to idea candidate and write it in ideas/. If it dies, record it as a killed-donor in the decisions ledger (prevents re-proposal). Procedure: reference/donor-projection.md.

## Eval-contamination prevention
When composing an answer independently from evidence (query or projection), never let the executor read ideas/ (our conclusions). Reading them makes it converge on our own answer sheet, circularly. Compose from the evidence layers only (concepts+methods+sources+donors); main cross-checks against our answers afterwards.

## scripts
Called as `python3 scripts/<cmd>.py --vault <vault>`. lint.py checks dead links and orphans. Note the two tools' orphan notions differ by design, not a contradiction: lint.py's orphans exclude the raw/ layer (wiki hygiene ── raw is immutable primary, not a wiki node), while gaps.py's orphans include raw/ un-ingested primaries (frontier fuel ── they are exactly what the next cycle should ingest). gaps.py emits the frontier gap report as JSON (orphans, single-mention entities, unverified verdicts, TTL expiry, assumption_risk [weak grounding × load-bearing], missing_grounding, unrefuted_load_bearing [depended-on × no refutation record], unlocalized [sources whose original is not localized: a primary-acquisition violation], yield_by_via [per-generation-source yield]). gen_index.py regenerates index.md from frontmatter. cite_graph.py analyzes the citation graph (internal hubs + missing_refs frontier as JSON) and injects fact-edges as wikilinks. Acquisition commands (harvest / localize / clone / gc / probe) are not here: they live in the external trawl CLI (`~/Projects/trawl/trawl.py`); scripts/ in this skill is vault-analysis only.

## Connection to four-role governance
TODO is the single source, cut from the next cycle's frontier. plan (outside the vault, repo side) is durable. decisions is the ledger for killed-donors, projection judgments, and convergence declarations. STATUS is the current cycle's snapshot.
The repo-side durable home of assumption-audit = the assumptions register (4 columns: assumption / whether the owner committed to it / grounding / what would make it false). The loop's P5 assumption-audit writes here and the next cycle's P0 reads it. The register keeps standing in the repo: no load-bearing on assumptions the owner has not committed to; load-bearing never stops at abstract; nothing becomes load-bearing before refutation (the human-readable durable counterpart of the vault's machine signals assumption_risk/missing_grounding). The register is a surfacing device, not a scoring machine that auto-eliminates by refutation count (ACH-style elimination induces base-rate neglect, a known failure).

## Return shape
```
DONE superdeepresearch cycle N (--vault <v>)
- frontier(P0): gap <n> / relatedness <n> / stale <n> / donor <queued> / citation-missing <n> / assumption-risk <n> / unrefuted-lb <n> / unlocalized <n>
- yield allocation: yield_by_via per generation source and this cycle's lean (toward high yield, floors kept; when saturated, toward exogenous/disconfirming)
- sweep+verify: new sources <n> / clones <repos> / grounded <confirmed/contested>
- ingest: +nodes <n> / +edges <n> / gleaning refills <n> / donor→idea candidates <n> / killed-donors <n>
- lint: pages <n> / edges <n> / unresolved <n> / orphan <n>
- state report: open gaps / new donors / stale / idea candidates
- next P0 frontier: <critic output>
```
When stuck, return BLOCKED with what blocked where, the options, and your read.

## reference/
- promotion-gate.md: the promotion gate for load-bearing/convergence (grounding + refutation survival + assumption surfacing), the `refute` field, and the machine checks.
- loop-controller.md: how to run cycles, the stop rule, the escalation-as-report format.
- frontier-derivation.md: gaps.py gap kinds and gap→query conversion.
- relatedness-mining.md: the 4 patterns (bridge/analogy, dense-cluster adjacency, shared-baseline lineage, concept-pair).
- citation-graph.md: fact-edge (citation/lineage) acquisition, the 5th frontier source, wikilink injection into existing surfaces, homogeneous-in-one-vault / heterogeneous-in-separate-layers.
- donor-projection.md: donor nodes and the projection lens.
- gleaning-resolution.md: gleaning and entity resolution.
- freshness-ledger.md: last_searched / refresh_ttl representation and TTL judgment.
- vault-schema.md: the vault CLAUDE.md template.
