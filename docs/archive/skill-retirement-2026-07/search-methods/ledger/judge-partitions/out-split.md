G1 | m-000030,m-000031 | Offset or range pagination must order with a unique primary-key (or equivalent) tiebreaker so shared non-unique sort keys never skip or duplicate boundary rows.
G2 | m-000056,m-000069 | A credible RAG baseline is keyword plus vector with metadata filters, contextualized chunks, and reranking, not vector-only (same instruction; no implementer-changing difference found).
G3 | m-000058,m-000080 | Find exposed public pages and assets with Google dork operators (site/filetype/intitle-style) rather than ordinary keyword or browsing (examples differ; action does not).
G4 | m-000059,m-000071 | Retrieve a wide vector candidate set then re-rank with a cross-encoder (or joint scorer) and keep only the top results (verbatim same instruction).
G5 | m-000067,m-000068 | Prefer the institution site-internal search over general web search for current campus or org documents (verbatim same instruction).
G6 | m-000001 | Detect and surface silent Search-API hard-caps when export or fetch stops at the page ceiling without warning.
G7 | m-000002 | After a capped search fetch, compare returned length to total_count and require explicit user confirmation before accepting a partial export, with guidance to narrow filters.
G8 | m-000003 | Order pagination so limit checks run before retaining whole pages, and advance pagination and rate counters even when text-match fragments are malformed.
G9 | m-000004 | Honor the documented Search Code contract: max 100 per page, explicit page/per_page, optional text-match metadata and versioned Accept headers.
G10 | m-000005 | Treat non-silent truncation and non-looping pagination as an acceptance criterion for any source-code discovery contract.
G11 | m-000006 | Architect around Search API rate quotas that are far stricter than ordinary REST rather than treating search as cheap REST.
G12 | m-000007 | When Search API quota is exhausted, degraded mode must mark the signal as unavailable rather than as empty matches.
G13 | m-000008 | Send custom code-search queries as HTTP params not URL-interpolated, and follow Link-header pagination URLs without re-appending original query parameters.
G14 | m-000009 | Thread cursor-based pagination for branch search through the provider layer so non-first pages are valid requests.
G15 | m-000010 | Use gh --paginate or equivalent full pagination for search listings that return multiple pages once matches exceed one page.
G16 | m-000011 | Never call /search/code with a bare user query without a repository or other intended scope qualifier.
G17 | m-000012 | Scope code search by prepending repo:{owner}/{repo} to the query before calling /search/code.
G18 | m-000013 | Prefer Search Issues with is:issue over listing /repos/.../issues which mixes PRs and forces client-side filtering.
G19 | m-000014 | Use server-side GET /search/repositories with qualifiers instead of enumerate-all-then-filter for large org sets.
G20 | m-000015 | Do not stop after a single page when total_count exceeds the page size; single-page fetch is silent undercount.
G21 | m-000016 | Page via response cursor search_after_token until max_items or total_count is exhausted, including an all-items mode.
G22 | m-000017 | Coverage proofs and dashboards must report items pulled versus total_count so partial retrieval is explicit.
G23 | m-000018 | Avoid low default search-result limits that hide present tools and make the model treat them as unavailable.
G24 | m-000019 | Hard caps without clear truncation signaling must not be treated as complete or as the best-ranked full set.
G25 | m-000020 | When a date range crosses index or era tiers, query every applicable tier and merge rather than serving only one tier.
G26 | m-000021 | When a date range crosses index or era tiers, query every tier and merge with honest metadata, or reject the cross-tier interval and force the caller to split it.
G27 | m-000022 | Do not stop after a single upstream page and then filter or paginate that fixed snapshot client-side; continue upstream paging when more matches exist.
G28 | m-000023 | If a response exposes page-based pagination metadata, also expose a page input that can request later pages; do not strip pagination from multi-page resources.
G29 | m-000024 | Follow response continuation cursors such as nextRecordsUrl until done or an explicit max is reached, rather than returning only the first query page.
G30 | m-000025 | Auto-paginate query wrappers to done:true, and when serialized results exceed a size budget, spill to an artifact and return a summary handle instead of truncating in the transcript.
G31 | m-000026 | Avoid unbounded N+1 hierarchical crawls that enumerate parents then fetch only page 0 of each leaf list for client-side matching.
G32 | m-000027 | Prefer a single server-side filtered and paginated search endpoint, paging to exhaustion, over multi-level client-side enumeration then filter.
G33 | m-000028 | Bounded-or-fail search: abort with an explicit result-limit error when the match set exceeds the effective limit, and route large sets to async or paginated search instead of silent top-N truncation.
G34 | m-000029 | Signal truncation by fetching limit+1 or a separate COUNT so responses report truncated status and never present a capped page length as the full total.
G35 | m-000032 | Keyset cursors must use the same column(s) as ORDER BY; do not cursor on a random UUID while sorting by an uncorrelated field.
G36 | m-000033 | When a vendor rejects oversized single-shot size params, page by offset with a stable sort instead of failing the whole collection on one large request.
G37 | m-000034 | When a list or store returns a non-empty continuation cursor, keep fetching until the cursor is empty rather than returning after the first page.
G38 | m-000035 | Deadline- or budget-limited searches return partial results with resume cursors, coverage or omitted counts, and typed non-security errors, not opaque failure or silent loss.
G39 | m-000036 | Race-safe search pagination stamps each successful search state with a monotonic generation and drops next-page results if the generation advanced during the in-flight request.
G40 | m-000037 | Account for default result limits interacting with fusion or dedup so exact-phrase or chunk-level hits in long documents are not buried; treat limit as affecting ranking and evidence class, not only page length.
G41 | m-000038 | Path normalization, ignore-aware pruning, and zero-result handling must not discard requested paths or exit success with no output when the search should have reported a miss or a hit.
G42 | m-000039 | Graph-partitioned ANN search uses bounded partition fanout, partition-local searches, then deterministic dedupe and merge into a global top-k with matched-recall proof.
G43 | m-000040 | Do not run early slug-based pre-resolution deduplication that collapses multi-source candidates before entity resolution and enrichment can run.
G44 | m-000041 | Plugin or manifest discovery via GitHub search uses owner and public-repo filters plus bounded pagination with stable table or JSON output.
G45 | m-000042 | Locate a user's video posts on X with advanced search combining from:, filter:videos, and a date range.
G46 | m-000043 | Use Gmail operators (from:, has:attachment, older_than:, is:unread) to filter a large mailbox instead of scrolling.
G47 | m-000044 | Use Gmail larger: or equivalent size search to find oversized attachments for cleanup without bulk-deleting important mail.
G48 | m-000045 | Combine Gmail operators (from:, has:attachment, before:/after:, subject:) to isolate a single matching email.
G49 | m-000046 | Audit web indexation and page quality with Google operators site:, intitle:, inurl:, and exact-match queries.
G50 | m-000047 | On exhaustive search tasks, capture every returned URL and chase redirects and offshoot entities into the working record.
G51 | m-000048 | Pair an entity name with its city or place in search to surface related entities sharing an address or locale.
G52 | m-000049 | Index sub-chunks for matching but return the parent chunk as retrieval context.
G53 | m-000050 | Index LLM-generated hypothetical questions derived from each chunk so retrieval aligns user queries to question embeddings.
G54 | m-000051 | Index LLM summaries of chunks for matching while returning full chunks at retrieval time.
G55 | m-000052 | Index the same corpus at multiple chunk sizes and fuse multi-scale hits at retrieval with reciprocal rank fusion.
G56 | m-000053 | Production agentic retrieval treats threads as contiguous chunks with context heuristics, keeps real-time sync, separates code pipelines, and uses hybrid search.
G57 | m-000054 | Expose multiple search primitives (semantic, keyword, regex, file search, read) over a standing indexed knowledge base.
G58 | m-000055 | Route information needs to different retrieval paths (hybrid RAG, metadata, inventory, compiled structure, agentic search) instead of one RAG default.
G59 | m-000057 | Use Shodan-style passive internet-device search with filters instead of active probing.
G60 | m-000060 | Run vector, BM25, and fuzzy search in parallel and fuse ranked lists with reciprocal rank fusion.
G61 | m-000061 | Optionally re-rank hybrid code-search hits with an LLM that scores answer-fit, then RRF-fuse that list with the hybrid ranking so recall is preserved.
G62 | m-000062 | Apply selective id-allowlist filters inside the search kernel at query time so the filtered search still returns the full eligible set under the allowlist.
G63 | m-000063 | When the need is exact structured match, prefer keyword search plus metadata filters over vector similarity alone.
G64 | m-000064 | Enumerate a single username across thousands of social networks and websites with a multi-site username OSINT scanner.
G65 | m-000065 | Auto-generate Google dorks from a person name plus a clue to drive people-search queries.
G66 | m-000066 | In Outlook search settings, disable top-results ranking and enable search of deleted items.
G67 | m-000070 | Run a standing shared retrieval service with continuous content-hash sync, and let agents call it in a multi-step loop that refines queries against the same index.
G68 | m-000072 | Index code with hierarchical chunking that preserves nested structure, combined with hybrid search, so retrieval returns components in their parent context.
G69 | m-000073 | Run reverse video or image search to check for prior uploads or matches before treating media as new or original.
G70 | m-000074 | For China-focused OSINT, search Chinese-language platforms directly rather than relying on Google alone.
G71 | m-000075 | On LinkedIn job search, use exact phrases plus location filters to find matching openings such as visa sponsorship or relocation roles.
G72 | m-000076 | Use X advanced search with filter:verified, min_faves or similar engagement floors, and -filter:replies to find verified high-signal accounts or posts.
G73 | m-000077 | Run vector, BM25, and related sparse/dense signals and fuse ranked lists with RRF, optionally with recency or keyword priors and cross-encoder reranking.
G74 | m-000078 | When commerce search does not support negation inside site: or similar operators, use native store filters or third-party blocklist tools instead of the unsupported operator.
G75 | m-000079 | Measure HNSW parameters (M, efConstruction, efSearch) against Recall@k, index build time, and search latency rather than shipping unmeasured defaults.
G76 | m-000081 | When archive or HTML search is text-only, also match media IDs or embedded scripts so caption-light video posts can be found.
G77 | m-000082 | Evaluate pseudo-relevance feedback per query for drift harm, not only by aggregate offline gains, before treating PRF as default-safe.
G78 | m-000083 | Participatory user audit of PRF that measures per-query help versus harm rates and treats harm avoidance as higher value than harvesting gains when deciding selective application.
G79 | m-000084 | Apply PRF selectively by using an LLM reranker as a preference predictor, grounded in inspectable document evidence, to decide when expansion should run.
G80 | m-000085 | PLAID-PRF: expand multi-vector ColBERT queries from top-retrieved results using PLAID centroids, then re-retrieve.
G81 | m-000086 | For multi-vector PRF, select a small diverse set of high-utility expansion vectors, append them to the query, and run a second PLAID pass for candidate generation and scoring.
G82 | m-000087 | Validate multi-vector PRF by reporting nDCG/MRR gains over the base multi-vector path together with PRF compute overhead versus prior PRF methods.
G83 | m-000088 | On long-horizon retrieval diagnostics, compare full-text BM25, temporal and citation signals, RM3 expansion, cross-encoder reranking, and RRF rather than a single baseline.
G84 | m-000089 | Treat full-text BM25 as the strong top-rank single retriever and RRF as the deep-recall path; do not apply uncalibrated score overlays that degrade top ranks.
G85 | m-000090 | Prefer temporal full-text BM25 optionally with citation for long-horizon or multi-snapshot retrieval when plain BM25 relative change across snapshots is large.
G86 | m-000091 | Stack a LongEval-style RAG pipeline: provenance tracking, passage retrieval, deterministic query expansion, PRF, RRF, evidence reranking, citation-aware aggregation, and optional MiniLM sentence selection.
G87 | m-000092 | Pair rule-based chunking with query expansion, PRF, RRF, reranking, citation prior, and late MiniLM sentence selection as a balanced multi-stage RAG variant.
G88 | m-000093 | Temporally fence citation context for BM25 to citations known to predate the query, and decompose gains into a phantom fraction from unfenced post-query citations.
G89 | m-000094 | Quantify the phantom fraction of unfenced citation-context gain over BM25 on temporal retrieval evaluations.
G90 | m-000095 | On support-annotated multi-hop evaluations, interpret top-k answer scores only after checking whether the full annotated support chain is present in the retrieved window.
G91 | m-000096 | Report complete-support coverage alongside top-k answer scores on support-annotated multi-hop evaluations.
G92 | m-000097 | Measure answer-reconstruction search density (ARSD): the minimum distinct conventional query actions under a fixed dated reconstruction policy needed to support a target share of atomic retrievable answer units.
G93 | m-000098 | Use a parallel page-density measure alongside query-action density so query compression and source compression are scored separately for the same answers.
G94 | m-000099 | Search over representation programs that slice, enrich, normalize, reweight, or reorganize documents before indexing, rather than only tuning retrievers, rerankers, or a small set of preprocessing hyperparameters.
G95 | m-000100 | Prefer learned document representation programs over static full-document BM25 indexing when the goal is higher first-stage recall and nDCG.
G96 | m-000101 | Use trace-driven diagnosis that labels each failure as recall, ranking, final candidate selection, clarification, rule-derived evidence, or action policy before changing the RAG or agent stack.
G97 | m-000102 | Benchmark fine-grained document deduplication with unsupervised text hashing families rather than choosing one hash family by intuition.
G98 | m-000103 | Choose lexical or structural fingerprints for near-duplicate matching and semantic-sensitive hashes for rewritten content, accepting higher cost for the latter.
G99 | m-000104 | Equip an LLM search agent with a Boolean retrieval engine over a large segment collection and run multi-step search under an explicit model-call budget.
G100 | m-000105 | Rank Boolean or substring retrieval by match density of corpus substrings matching the query, without supervised learning, global collection statistics, or term weights.
G101 | m-000106 | Restore navigability in graph ANN indexes under insert/delete churn by repairing the graph on a fixed consolidation schedule every X operations.
G102 | m-000107 | Compare ANN repair or consolidation policies only at matched realized repair budget, not against an unmatched fixed-cadence baseline.
G103 | m-000108 | When repair or consolidation gains are concave in budget, evaluate baselines at the actual discrete budgets used rather than linearly interpolating between zero and a high-budget endpoint.
G104 | m-000109 | Do not rely on plain ACORN-1-style in-filtering over an existing HNSW index alone below about 5% selectivity where connectivity becomes unstable and recall collapses.
G105 | m-000110 | In filtered HNSW search, repurpose filter-failing nodes as transient bridges and select bridge or two-hop candidates with stride sampling for spatial diversity (RACORN-1 style).
G106 | m-000111 | At low selectivity, use RACORN-1-style bridge search over plain ACORN-1 or unfiltered HNSW when both recall recovery and latency reduction are required.
G107 | m-000112 | Evaluate open-web retrieval and curated-corpus RAG as separate paths on both answer coverage and source trustworthiness, not coverage alone.
G108 | m-000113 | Do not treat a trusted-domain list in the system prompt as sufficient citation control; measure realized listed-domain citation rate rather than assuming prompt steering enforces sources.
G109 | m-000114 | Report cited-claim faithfulness and trustworthy coverage of the right sources as separate metrics for research agents, not as one fused score.
G110 | m-000115 | Raise per-source exposure as a first-order lever for cited-claim faithfulness; do not attribute faithfulness gaps only to source correctness when exposure is low.
G111 | m-000116 | When the goal is trustworthy source coverage, raise retrieval recall first; do not treat per-source exposure as a substitute while recall remains low.
G112 | m-000117 | After retrieval, force completion and reconciliation of the full evidence chain before accepting an answer-like document (counter verification inertia).
G113 | m-000118 | Score or retain agent-trajectory bridge documents that are causally load-bearing under counterfactual trajectory utility even when static RAG utility rates them as useless.
G114 | m-000119 | Prefer or keep documents that supply discriminative entities that redirect the agent's next query, not only documents with high static relevance.
G115 | m-000120 | Evaluate cluster-based semantic chunking against fixed-size and recursive chunking on long structured documents with a RAG assessment suite before adopting it.
G116 | m-000121 | Prefer fixed-size or recursive chunking over cluster-based semantic chunking when evaluation shows no retrieval or answer gain from the cluster-based strategy.
G117 | m-000122 | Budgeted web collection via BFS link discovery with liveness checks, then provenance and accessibility validation of extracted multimodal artifacts.
G118 | m-000123 | Use history-based self-reflection to recover from failed or incomplete collection steps while budget remains.
G119 | m-000124 | Diagnose modern-encoder lag on learned sparse retrieval as a tokenizer vocabulary gap (case-sensitive redundant surface forms) rather than only as ranking-architecture failure.
G120 | m-000125 | Vocabulary Transfer: migrate advanced encoders onto normalized sparse-friendly vocabularies for learned sparse retrieval at low remapping cost.
G121 | m-000126 | Cast exploratory natural-language retrieval problems as logical query trees for planned multi-step retrieval (PlanRAG-style).
G122 | m-000127 | Decompose exploratory problems into atomic queries, organize them into costed logical query trees with dynamic programming, then execute concurrent rewrite-retrieve-generate with upward result propagation.
G123 | m-000128 | Task-adaptive routing between graph and document retrieval by query need, plus strict knowledge-boundary control that abstains outside available evidence.
G124 | m-000129 | Equip agentic conversational search with tools for query rewriting, retrieval and reranking, answer generation, clarification-need prediction, and clarification question generation.
G125 | m-000130 | Build ANN graphs with Equi-Voronoi Polytopes quantization plus targeted reranking so construction speed does not collapse recall.
G126 | m-000131 | Apply FLAS 1D presorting before ANN graph construction to improve spatial locality and cache hit rates during traversal.
G127 | m-000132 | Corpus-aligned multi-agent QA: structure-anchored specialist roles, database-aware query decomposition on a local corpus summary, multi-path retrieval, and validity-gated reranking separate from semantic similarity.
G128 | m-000133 | Set-level multi-hop retrieval: score joint query-set compatibility and rank complete compatible passage sets above incomplete noisy alternatives.
G129 | m-000134 | Combine outputs of set-level multi-hop retrievers rather than only increasing passage count from a single document-level retriever.
G130 | m-000135 | C3R-style control: from a domain posterior without query-time labels, certify per-domain contamination budgets for multi-domain retrieval and abstain when certification is infeasible.
G131 | m-000136 | Under multi-domain certified contamination budgets, prefer soft demotion over the strongest calibrated hard cascade, and treat certificate stability across resampled calibrations as required evidence against marginal conformal control that fails the worst domain.
G132 | m-000137 | Automate biomedical literature curation over PMC with staged components: initial screening, multi-panel figure detection, figure separation, caption separation and alignment, and medical figure classification.
G133 | m-000138 | Put reasoning before retrieval via either explicit rewrite-then-retrieve or soft-token implicit-reasoning retrievers rather than retrieving only on the raw user query.
G134 | m-000139 | Use sampling-based reachability methods that give finite-sample guarantees bounding the probability mass left uncovered.
G135 | m-000140 | Treat sample complexity of reachable-set recovery as intrinsically exponential in dimension and horizon for every estimator; do not expect any method to remove that dependence.
G136 | m-000141 | Diagnose multimodal retrieval failures along two nearly uncorrelated axes: visual coherence of term photographs and text-image label alignment to the visual cluster.
DONE | 136 groups covering 141 ids
