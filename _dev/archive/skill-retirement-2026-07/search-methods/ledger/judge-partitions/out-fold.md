G1 | m-000001,m-000002,m-000005,m-000017,m-000019,m-000028,m-000029,m-000035 | Signal incomplete, hard-capped, or budget-cut search results with coverage, truncation status, or fail-closed behavior so partial sets are never presented as complete.
G2 | m-000009,m-000010,m-000015,m-000016,m-000022,m-000023,m-000024,m-000025,m-000033,m-000034 | Paginate via cursor, offset, or Link headers through every page until exhaustion or an explicit max, and expose a path to later pages when metadata implies more results.
G3 | m-000003 | Order pagination so limit checks run before retaining pages, and advance pagination even when text-match fragments are malformed.
G4 | m-000004 | Honor the Search Code API contract for page size, pagination params, text-match metadata, and versioned Accept headers.
G5 | m-000006 | Architect systems around Search API rate quotas that are far stricter than ordinary REST.
G6 | m-000007 | When Search API quota is exhausted, mark the signal unavailable rather than empty matches.
G7 | m-000008 | Send custom search queries as HTTP params and follow Link-header pagination URLs without re-appending original query parameters.
G8 | m-000011,m-000012,m-000013,m-000041 | Scope and type search with server-side qualifiers (repo, owner, is:issue, public) rather than bare or mixed list endpoints.
G9 | m-000014,m-000026,m-000027 | Prefer a single server-side filtered and paginated search over multi-level client-side enumeration that under-pages leaves.
G10 | m-000018,m-000037 | Treat default or low result limits as a recall and ranking hazard that can bury present hits, tools, or phrase matches.
G11 | m-000020,m-000021 | When a date range crosses index or era tiers, query every applicable tier and merge with honest metadata, or reject the cross-tier interval.
G12 | m-000030,m-000031,m-000032 | Give pagination a stable total order: unique sort tiebreakers and keyset cursor columns that match ORDER BY.
G13 | m-000036 | Race-safe search pagination stamps each successful search with a monotonic generation and drops stale next-page results.
G14 | m-000038 | Path normalization, ignore pruning, and zero-result handling must not discard requested paths or exit success when a miss or hit should be reported.
G15 | m-000039 | Graph-partitioned ANN search uses bounded partition fanout, partition-local search, then deterministic dedupe and merge with matched-recall proof.
G16 | m-000040 | Do not run early pre-resolution deduplication that collapses multi-source candidates before entity resolution and enrichment.
G17 | m-000042,m-000043,m-000044,m-000045,m-000046,m-000057,m-000058,m-000065,m-000075,m-000076,m-000078,m-000080 | Use surface-native advanced search operators and filters instead of scrolling or unfiltered keyword-only search.
G18 | m-000047 | On exhaustive search tasks, capture every returned URL and chase redirects and offshoot entities into the working record.
G19 | m-000048 | Pair an entity name with its place in search to surface co-located or same-address related entities.
G20 | m-000049 | Index sub-chunks for matching but return the parent chunk as retrieval context.
G21 | m-000050 | Index LLM-generated hypothetical questions from each chunk so retrieval aligns user queries to question embeddings.
G22 | m-000051 | Index LLM summaries of chunks for matching while returning full chunks at retrieval time.
G23 | m-000052 | Index the same corpus at multiple chunk sizes and fuse multi-scale hits with reciprocal rank fusion.
G24 | m-000053 | Production agentic retrieval treats threads as contiguous chunks, keeps real-time sync, separates code pipelines, and uses hybrid search.
G25 | m-000054,m-000055 | Expose multiple search primitives and route information needs across retrieval paths rather than a single RAG default.
G26 | m-000056,m-000059,m-000063,m-000069,m-000071 | Treat a credible RAG baseline as hybrid keyword-plus-vector search with metadata filters, contextualized chunks, and cross-encoder or equivalent reranking, not vector-only.
G27 | m-000060,m-000061,m-000077 | Run multiple sparse and dense retrievers in parallel and fuse ranked lists with RRF, optionally fusing LLM or cross-encoder rerank lists without replacing recall.
G28 | m-000062 | Apply selective id-allowlist filters inside the search kernel at query time so filtered search still returns the full eligible set.
G29 | m-000064 | Enumerate a username across many social networks and websites with a multi-site username OSINT scanner.
G30 | m-000066 | Configure mail search to disable top-results ranking bias and to include deleted items.
G31 | m-000067,m-000068 | Prefer an institution site-internal search over general web search when locating current campus or org documents.
G32 | m-000070 | Run a standing shared retrieval service with content-hash sync and let agents refine queries multi-step against the same index.
G33 | m-000072 | Index code with hierarchical structure-preserving chunking plus hybrid search so nested components return in parent context.
G34 | m-000073 | Run reverse video or image search before treating media as new or original.
G35 | m-000074 | For China-focused OSINT, search Chinese-language platforms directly rather than relying on Google alone.
G36 | m-000079 | Measure HNSW parameters against Recall@k, index build time, and search latency rather than shipping unmeasured defaults.
G37 | m-000081 | When archive or HTML search is text-only, also match media IDs or embedded scripts so caption-light video posts can be found.
G38 | m-000082,m-000083,m-000084 | Evaluate and apply pseudo-relevance feedback selectively by per-query help versus harm rather than default-on from aggregate offline gains.
G39 | m-000085,m-000086,m-000087 | For multi-vector ColBERT or PLAID retrieval, expand with a small diverse set of high-utility vectors, re-retrieve, and validate rank gains against PRF compute cost.
G40 | m-000088 | On long-horizon retrieval diagnostics, compare full-text BM25, temporal and citation signals, RM3, cross-encoder reranking, and RRF rather than a single baseline.
G41 | m-000089 | Treat full-text BM25 as the strong top-rank single retriever and RRF as the deep-recall path; avoid uncalibrated score overlays that degrade top ranks.
G42 | m-000090 | Prefer temporal full-text BM25, optionally with citation, for long-horizon multi-snapshot retrieval when plain BM25 drifts across snapshots.
G43 | m-000091,m-000092 | Stack a multi-stage long-horizon RAG path with provenance, expansion, PRF, RRF, evidence reranking, citation-aware aggregation, and late sentence selection.
G44 | m-000093,m-000094 | Temporally fence citation context to pre-query citations and quantify the phantom fraction of unfenced post-query citation gain.
G45 | m-000095,m-000096 | On support-annotated multi-hop evaluations, report and condition top-k answer scores on complete support-chain coverage in the retrieved window.
G46 | m-000097,m-000098 | Measure conversational answer density separately for conventional query actions and for distinct sources so compression axes are not conflated.
G47 | m-000099,m-000100 | Search or learn document representation programs that slice, enrich, normalize, reweight, or reorganize documents before indexing rather than only tuning retrievers.
G48 | m-000101 | Use trace-driven diagnosis that labels each failure by stage before changing the RAG or agent stack.
G49 | m-000102,m-000103 | Benchmark fine-grained near-duplicate hash families and choose lexical or structural fingerprints versus semantic-sensitive hashes by rewrite need and cost.
G50 | m-000104,m-000105 | Equip an LLM search agent with multi-step Boolean or substring retrieval under an explicit call budget, ranking by match density without supervised term weights.
G51 | m-000106 | Restore navigability in graph ANN indexes under insert and delete churn by repairing the graph on a fixed consolidation schedule.
G52 | m-000107,m-000108 | Compare ANN repair or consolidation policies only at matched realized discrete repair budgets, never against unmatched fixed-cadence or linearly interpolated baselines.
G53 | m-000109,m-000110,m-000111 | At low selectivity, filtered HNSW needs bridge or fallback search over filter-failing nodes rather than plain ACORN-1 style in-filtering alone.
G54 | m-000112,m-000114 | Evaluate open-web and curated retrieval on answer coverage and source trustworthiness or cited-claim faithfulness as separate metrics, not one fused score.
G55 | m-000113 | Do not treat a trusted-domain list in the system prompt as sufficient citation control; measure realized listed-domain citation rate.
G56 | m-000115,m-000116 | Treat per-source exposure as the lever for cited-claim faithfulness and retrieval recall as the lever for trustworthy source coverage; do not substitute one for the other.
G57 | m-000117 | After retrieval, force completion and reconciliation of the full evidence chain before accepting an answer-like document.
G58 | m-000118,m-000119 | Retain agent-trajectory bridge documents that are causally load-bearing or entity-steering for multi-step agents even when static RAG utility rates them useless.
G59 | m-000120,m-000121 | Evaluate cluster-based semantic chunking against fixed-size and recursive chunking and adopt the simpler strategy when there is no measured gain.
G60 | m-000122,m-000123 | Budgeted web collection uses BFS link discovery with liveness and provenance validation, plus history-based self-reflection to recover failed steps while budget remains.
G61 | m-000124,m-000125 | Diagnose modern-encoder lag on learned sparse retrieval as a tokenizer vocabulary gap and migrate encoders onto sparse-friendly normalized vocabularies.
G62 | m-000126,m-000127 | Cast exploratory retrieval as costed logical query trees of atomic queries, then execute concurrent rewrite-retrieve-generate with upward propagation.
G63 | m-000128 | Route adaptively between graph and document retrieval by query need, and abstain outside the available knowledge boundary.
G64 | m-000129 | Equip agentic conversational search with rewrite, retrieval and reranking, answer generation, clarification-need prediction, and clarification question tools.
G65 | m-000130 | Build ANN graphs with Equi-Voronoi Polytopes quantization plus targeted reranking so construction speed does not collapse recall.
G66 | m-000131 | Apply FLAS 1D presorting before ANN graph construction to improve spatial locality and cache hit rates during traversal.
G67 | m-000132 | Corpus-aligned multi-agent QA uses structure-anchored specialist roles, database-aware decomposition, multi-path retrieval, and validity-gated reranking separate from semantic similarity.
G68 | m-000133,m-000134 | Set-level multi-hop retrieval ranks complete jointly compatible passage sets and combines set-level retrievers rather than only raising top-k from one document-level retriever.
G69 | m-000135,m-000136 | Certify per-domain contamination budgets for multi-domain retrieval with soft demotion and stable certificates, and abstain when certification is infeasible.
G70 | m-000137 | Automate biomedical literature curation with staged screening, multi-panel figure detection, figure and caption separation and alignment, and medical figure classification.
G71 | m-000138 | Put reasoning before retrieval via explicit rewrite-then-retrieve or soft-token implicit-reasoning retrievers rather than retrieving only on the raw user query.
G72 | m-000139,m-000140 | Use sampling-based reachability methods with finite-sample uncovered-mass bounds, accepting that reachable-set sample complexity is exponential in dimension and horizon.
G73 | m-000141 | Diagnose multimodal retrieval failures along visual coherence of term photographs and text-image label alignment as nearly uncorrelated axes.
DONE | 73 groups covering 141 ids
