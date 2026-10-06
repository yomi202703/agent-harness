G1 | m-000001,m-000002,m-000017,m-000019,m-000029 | Signal hard-caps and partial retrieval explicitly (pulled vs total, truncation flags, confirmation) so capped results are never treated as complete.
G2 | m-000010,m-000015,m-000016,m-000022,m-000024,m-000025,m-000034 | Exhaust paginated APIs (cursors, Link pages, done flags) instead of returning only the first page.
G3 | m-000028 | Bound-or-fail search: abort with an explicit limit error or route to async/paginated search instead of silent top-N truncation.
G4 | m-000003 | Run limit checks before retaining pages and advance pagination even when text-match fragments are malformed.
G5 | m-000004 | Honor Search Code contract: max 100 per page, explicit page/per_page, text-match metadata, versioned Accept headers.
G6 | m-000005 | Require non-silent truncation and non-looping pagination as testable acceptance criteria for discovery contracts.
G7 | m-000006 | Architect for Search API rate quotas that are far stricter than ordinary REST.
G8 | m-000007 | On Search API quota exhaustion, mark the signal unavailable rather than empty matches.
G9 | m-000008 | Send custom search queries as HTTP params and follow Link-header pagination URLs without re-appending original query parameters.
G10 | m-000009 | Thread cursor-based pagination through the provider layer so non-first pages remain valid requests.
G11 | m-000011,m-000012 | Scope code search with repo:owner/repo (or equivalent) before calling /search/code.
G12 | m-000013 | Prefer Search Issues with is:issue over listing /repos/.../issues that mixes PRs.
G13 | m-000014,m-000027 | Prefer a single server-side filtered and paginated search over enumerate-all-then-filter client crawls.
G14 | m-000018,m-000037 | Treat default result limits as ranking and evidence constraints so low limits do not bury present matches or tools.
G15 | m-000020,m-000021 | When a date range crosses index/era tiers, query every applicable tier and merge, or reject the cross-tier interval.
G16 | m-000023 | When responses expose page pagination metadata, also expose a page input so later pages are retrievable.
G17 | m-000026 | Avoid unbounded N+1 hierarchical crawls that only fetch page 0 of each leaf list.
G18 | m-000030,m-000031 | Give offset/range pagination a unique primary-key tiebreaker so non-unique sort keys do not skip or duplicate rows.
G19 | m-000032 | Keyset cursors must use the same column(s) as ORDER BY.
G20 | m-000033 | When vendors reject oversized single-shot size params, page by offset with stable sort instead of failing the whole collection.
G21 | m-000035 | Deadline- or budget-limited searches return partial results with resume cursors, coverage counts, and typed non-security errors.
G22 | m-000036 | Race-safe search pagination stamps state with a monotonic generation and drops stale next-page results.
G23 | m-000038 | Path normalization, ignore-aware pruning, and zero-result handling must not discard requested paths or exit success on a hidden miss.
G24 | m-000039 | Graph-partitioned ANN uses bounded partition fanout, partition-local search, then deterministic dedupe/merge with recall proof.
G25 | m-000040 | Do not run early slug-based pre-resolution dedup that collapses multi-source candidates before entity resolution.
G26 | m-000041 | Plugin/manifest discovery via GitHub search uses owner and public-repo filters plus bounded pagination with stable output.
G27 | m-000042 | Locate a user's video posts on X with advanced search combining from:, filter:videos, and a date range.
G28 | m-000043,m-000045 | Use Gmail operators (from:, has:attachment, date, subject, is:unread) to isolate target mail instead of scrolling.
G29 | m-000044 | Use Gmail larger: (or equivalent size) search to find oversized attachments for cleanup.
G30 | m-000046 | Audit web indexation and page quality with Google operators site:, intitle:, inurl:, and exact-match queries.
G31 | m-000047 | On exhaustive search tasks, capture every returned URL and chase redirects and offshoot entities.
G32 | m-000048 | Pair an entity name with its city or place to surface co-located related entities.
G33 | m-000049 | Index sub-chunks for matching but return the parent chunk as retrieval context.
G34 | m-000050 | Index LLM-generated hypothetical questions from each chunk so retrieval aligns to QA phrasing.
G35 | m-000051 | Index LLM summaries of chunks for matching while returning full chunks at retrieval time.
G36 | m-000052 | Index the same corpus at multiple chunk sizes and fuse multi-scale hits with RRF.
G37 | m-000053 | Production agentic retrieval: contiguous thread chunks, real-time sync, separate code pipelines, hybrid search.
G38 | m-000054 | Expose multiple search primitives (semantic, keyword, regex, file, read) over a standing indexed knowledge base.
G39 | m-000055 | Route information needs to different retrieval paths instead of one RAG default.
G40 | m-000056,m-000069 | Credible RAG baseline is keyword plus vector with metadata filters, contextualized chunks, and reranking - not vector-only.
G41 | m-000057 | Use Shodan-style passive internet-device search with filters instead of active probing.
G42 | m-000058,m-000080 | Find exposed public pages and assets with Google dork operators (site:, filetype:, intitle:, etc.).
G43 | m-000059,m-000071 | Retrieve a wide vector candidate set then re-rank with a cross-encoder and keep only the top results.
G44 | m-000060,m-000077 | Run vector, BM25/sparse, and related signals in parallel and fuse ranked lists with RRF (optionally with priors or CE).
G45 | m-000061 | Optionally LLM-rerank hybrid code-search hits and RRF-fuse with hybrid ranking so recall is preserved.
G46 | m-000062 | Apply selective id-allowlist filters inside the search kernel at query time.
G47 | m-000063 | When the need is exact structured match, prefer keyword search plus metadata filters over vector alone.
G48 | m-000064 | Enumerate a single username across many social networks with a multi-site username OSINT scanner.
G49 | m-000065 | Auto-generate Google dorks from a person name plus a clue for people-search.
G50 | m-000066 | In Outlook search settings, disable top-results ranking and enable search of deleted items.
G51 | m-000067,m-000068 | Prefer the institution's own site-internal search over general web search for current org documents.
G52 | m-000070 | Run a standing shared retrieval service with content-hash sync and multi-step agent query refinement against the same index.
G53 | m-000072 | Index code with hierarchical chunking that preserves nested structure, combined with hybrid search.
G54 | m-000073 | Run reverse video or image search before treating media as new or original.
G55 | m-000074 | For China-focused OSINT, search Chinese-language platforms directly rather than relying on Google alone.
G56 | m-000075 | On LinkedIn job search, use exact phrases plus location filters to find matching openings.
G57 | m-000076 | Use X advanced search with filter:verified, engagement floors, and -filter:replies for high-signal accounts or posts.
G58 | m-000078 | When commerce search lacks site: negation, use native store filters or third-party blocklists instead.
G59 | m-000079 | Measure HNSW parameters against Recall@k, build time, and latency rather than shipping unmeasured defaults.
G60 | m-000081 | When archive or HTML search is text-only, also match media IDs or embedded scripts for caption-light video posts.
G61 | m-000082,m-000083 | Evaluate PRF per-query for help versus harm and do not treat aggregate offline gains as default-safe.
G62 | m-000084 | Apply PRF selectively using an LLM reranker as a preference predictor grounded in inspectable evidence.
G63 | m-000085,m-000086 | Multi-vector ColBERT/PLAID PRF: expand from top results with diverse high-utility vectors and re-retrieve.
G64 | m-000087 | Validate multi-vector PRF with nDCG/MRR gains plus compute overhead versus prior PRF methods.
G65 | m-000088 | On long-horizon retrieval diagnostics, compare BM25, temporal/citation, RM3, CE rerank, and RRF rather than one baseline.
G66 | m-000089 | Treat full-text BM25 as the strong top-rank single retriever and RRF as the deep-recall path without uncalibrated overlays.
G67 | m-000090 | Prefer temporal full-text BM25 for long-horizon or multi-snapshot retrieval when plain BM25 drifts across snapshots.
G68 | m-000091,m-000092 | Stack multi-stage LongEval-style RAG: expansion, PRF, RRF, reranking, citation context, and late sentence selection.
G69 | m-000093 | Temporally fence citation context to pre-query citations and decompose unfenced phantom gains.
G70 | m-000094 | Quantify the phantom fraction of unfenced citation-context gain over BM25 on temporal evaluations.
G71 | m-000095,m-000096 | On support-annotated multi-hop evals, check and report complete-support-chain coverage alongside top-k answer scores.
G72 | m-000097 | Measure answer-reconstruction search density (ARSD) for conversational answers under a fixed reconstruction policy.
G73 | m-000098 | Use a parallel page-density measure so query compression and source compression are scored separately.
G74 | m-000099,m-000100 | Search or learn document representation programs (slice/enrich/normalize/reweight) rather than only tuning retrievers on static full-document BM25.
G75 | m-000101 | Trace-driven diagnosis that labels each failure by stage before changing the RAG or agent stack.
G76 | m-000102,m-000103 | Benchmark and choose near-duplicate hash families (lexical/structural vs semantic) by measured fine-grained behavior, not intuition.
G77 | m-000104 | Equip an LLM search agent with Boolean retrieval over a large segment collection under an explicit model-call budget.
G78 | m-000105 | Rank Boolean or substring retrieval by match density without supervised learning or global collection statistics.
G79 | m-000106 | Restore navigability in graph ANN indexes under churn by repairing the graph on a fixed consolidation schedule.
G80 | m-000107,m-000108 | Compare ANN repair policies only at matched realized repair budget, without interpolating concave baselines.
G81 | m-000109,m-000110,m-000111 | At low filter selectivity, use RACORN-style bridge search over plain ACORN-1 or unfiltered HNSW to avoid recall collapse.
G82 | m-000112 | Evaluate open-web retrieval and curated-corpus RAG separately on coverage and source trustworthiness.
G83 | m-000113 | Do not treat a trusted-domain list in the system prompt as sufficient citation control; measure realized listed-domain citation rate.
G84 | m-000114 | Report cited-claim faithfulness and trustworthy source coverage as separate metrics for research agents.
G85 | m-000115 | Raise per-source exposure as a first-order lever for cited-claim faithfulness.
G86 | m-000116 | When the goal is trustworthy source coverage, raise retrieval recall first rather than only exposure or faithfulness knobs.
G87 | m-000117 | After retrieval, force completion and reconciliation of the full evidence chain before accepting an answer-like document.
G88 | m-000118,m-000119 | Keep agent-trajectory bridge documents (counterfactual utility or entity-steering) even when static RAG utility rates them low.
G89 | m-000120,m-000121 | Evaluate cluster-based semantic chunking against fixed-size/recursive baselines and prefer simpler chunking when it does not win.
G90 | m-000122 | Budgeted web collection via BFS link discovery with liveness checks and provenance/accessibility validation of artifacts.
G91 | m-000123 | Use history-based self-reflection to recover from failed or incomplete collection steps while budget remains.
G92 | m-000124,m-000125 | Fix learned sparse retrieval tokenizer vocabulary gaps via Vocabulary Transfer onto normalized sparse-friendly vocabularies.
G93 | m-000126,m-000127 | Cast exploratory NL retrieval as costed logical query trees (PlanRAG) with concurrent rewrite-retrieve-generate and upward propagation.
G94 | m-000128 | Task-adaptive routing between graph and document retrieval plus strict knowledge-boundary abstention.
G95 | m-000129 | Equip agentic conversational search with rewrite, retrieval/rerank, answer, clarification-need, and clarification-question tools.
G96 | m-000130 | Build ANN graphs with EVP quantization plus targeted reranking so construction speed does not collapse recall.
G97 | m-000131 | Apply FLAS 1D presorting before ANN graph construction to improve spatial locality and cache hits.
G98 | m-000132 | Corpus-aligned multi-agent QA with structure-anchored roles, multi-path retrieval, and validity-gated reranking.
G99 | m-000133,m-000134 | Set-level multi-hop retrieval that ranks complete compatible passage sets and combines set-level retrievers.
G100 | m-000135,m-000136 | C3R-style multi-domain contamination certification with soft demotion preferred over hard cascade at equal certified budget.
G101 | m-000137 | Automate biomedical literature curation over PMC with staged figure detection, separation, caption alignment, and classification.
G102 | m-000138 | Put reasoning before retrieval via rewrite-then-retrieve or soft-token implicit-reasoning retrievers.
G103 | m-000139 | Use sampling-based reachability methods that give finite-sample guarantees on uncovered probability mass.
G104 | m-000140 | Treat sample complexity of reachable-set recovery as intrinsically exponential in dimension and horizon for every estimator.
G105 | m-000141 | Diagnose multimodal retrieval failures along visual coherence and text-image label alignment as separate axes.
DONE | 105 groups covering 141 ids
