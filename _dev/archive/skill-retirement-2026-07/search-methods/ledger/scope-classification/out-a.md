m-000001 | O | hard-cap detection and truncation signalling; not constructing what to send
m-000002 | B | partial-export confirmation and truncation awareness; lean O; narrow-filters tip is secondary
m-000003 | O | pagination order and rate-counter advance; result paging not query craft
m-000004 | O | API page-size and Accept-header contract; pagination transport not query construction
m-000005 | O | acceptance criterion for non-silent truncation and non-looping pagination
m-000006 | O | rate-quota architecture; infrastructure limits not query construction
m-000007 | O | mark quota failure as unavailable vs empty; result signalling
m-000008 | O | HTTP param encoding and Link-header pagination; client transport not better-query craft
m-000009 | O | cursor pagination for branch search pages
m-000010 | O | full pagination of multi-page search listings
m-000011 | Q | requires repo (or other) scope qualifier on code-search query before send
m-000012 | Q | prepends repo:owner/repo operator to scope the code-search query
m-000013 | Q | chooses Search Issues with is:issue over list endpoint that mixes PRs
m-000014 | Q | uses server-side search with qualifiers (in:name fork:true) instead of enumerate-then-filter
m-000015 | O | continue past first page when total_count exceeds page; pagination coverage
m-000016 | O | cursor paging until max_items or total_count exhausted
m-000017 | O | report pulled vs total_count; truncation transparency
m-000018 | O | avoid low default result limits burying hits; result-cap UX not query craft
m-000019 | O | hard caps without truncation signal must not look complete
m-000020 | Q | when range spans index tiers, issue queries for every applicable tier (split what is sent)
m-000021 | Q | cross-tier range: query each tier or force caller to split the interval before send
m-000022 | O | continue upstream paging past first page snapshot; pagination not query rewrite
m-000023 | O | expose page input when response has page metadata; client pagination API
m-000024 | O | follow nextRecordsUrl cursors until done; SOQL page continuation
m-000025 | O | auto-paginate wrappers and spill oversized results; paging and transport size
m-000026 | O | avoid N+1 hierarchical crawls that only take leaf page 0; crawl architecture
m-000027 | Q | prefer single server-side filtered search endpoint over multi-level client enumeration
m-000028 | O | abort or route when match set exceeds limit; truncation/bounded-result policy
m-000029 | O | limit+1 or COUNT to signal truncation; result-metadata handling
m-000030 | O | unique PK tiebreaker for offset pagination ordering
m-000031 | O | unique tiebreaker for range pagination on non-unique timestamps
m-000032 | O | keyset cursor columns must match ORDER BY; pagination correctness
m-000033 | O | fall back to offset pages when oversized single-shot size is rejected
m-000034 | O | keep fetching while continuation cursor non-empty
m-000035 | O | partial results with resume cursors under deadline; budget truncation signalling
m-000036 | O | race-safe pagination generation stamps; concurrent result-state integrity
m-000037 | O | default limits vs fusion/dedup burying chunk hits; ranking/limit interaction post-send
m-000038 | O | path normalization and zero-result handling must not hide hits or false-empty success
m-000039 | O | partitioned ANN fanout, merge, top-k; index/ANN retrieval design
m-000040 | O | do not early-dedupe candidates before entity resolution; post-retrieval candidate handling
m-000041 | B | owner/public-repo filters are query scope craft; substance also bounded pagination; lean Q
m-000042 | Q | X advanced operators from:, filter:videos, date range to locate video posts
m-000043 | Q | Gmail operators (from:, has:attachment, older_than:, is:unread) as filter craft
m-000044 | Q | Gmail larger: size operator to find oversized attachments
m-000045 | Q | combine Gmail operators to isolate one matching email
m-000046 | Q | Google operators site:, intitle:, inurl:, exact-match for index audit
m-000047 | O | capture every URL and chase redirects into working record; post-result handling
m-000048 | Q | pair entity name with city in the query to surface co-located entities
m-000049 | O | index sub-chunks for match but return parent; chunking and index design
m-000050 | O | index LLM hypothetical questions derived from chunks; index-side not query-time HyDE
m-000051 | O | index LLM summaries of chunks for matching; document representation at index time
m-000052 | O | multi-scale chunk indexes fused with RRF; chunking and fusion architecture
m-000053 | O | production agentic retrieval: thread chunks, sync, hybrid; RAG system design
m-000054 | O | expose multiple search primitives over a standing index; tooling surface design not query craft
m-000055 | Q | route information needs to different retrieval paths instead of one RAG default
m-000056 | O | RAG baseline of keyword+vector+filters+rerank; system recipe not query construction
m-000057 | Q | Shodan-style passive search with port/SSL filters as crafted search criteria
m-000058 | Q | Google dork operators site:, filetype:, intitle: for exposed assets
m-000059 | O | wide vector retrieve then cross-encoder re-rank; post-retrieval reranking
m-000060 | O | parallel vector/BM25/fuzzy fused by RRF; multi-retriever fusion not query rewrite
m-000061 | O | LLM re-rank of hybrid hits then RRF fuse; reranking preserves recall
m-000062 | O | id-allowlist filters inside search kernel; kernel filter mechanism not query string craft
m-000063 | Q | for exact structured match prefer keyword+metadata search over vector alone (surface choice)
m-000064 | Q | enumerate one username across many sites; multi-surface query targeting
m-000065 | Q | auto-generate Google dorks from person name plus clue
m-000066 | O | Outlook settings: disable top-results ranking, include deleted items; client config
m-000067 | Q | prefer institution site-internal search over general web for current org docs (surface choice)
m-000068 | Q | same: prefer site-internal search over general web for current institutional docs
m-000069 | O | RAG baseline keyword+vector+filters+rerank; system recipe not query construction
m-000070 | B | multi-step loop that refines queries is in scope; standing index sync is not; lean Q
m-000071 | O | wide vector then cross-encoder re-rank; post-retrieval reranking
m-000072 | O | hierarchical code chunking plus hybrid search; index structure and chunking
m-000073 | Q | reverse video/image search as chosen surface to check prior uploads
m-000074 | Q | for China-focused OSINT query Chinese platforms directly not Google alone
m-000075 | Q | LinkedIn exact phrases plus location filters for matching openings
m-000076 | Q | X advanced search filter:verified, min_faves, -filter:replies
m-000077 | O | vector/BM25/sparse-dense fused with RRF and optional rerank; fusion stack
m-000078 | Q | when site: negation unsupported, switch to native store filters or blocklists (operator adaptation)
m-000079 | O | measure HNSW M/ef against Recall@k and latency; index parameter tuning
m-000080 | Q | Google dork operators to find exposed public pages and assets
m-000081 | Q | expand match criteria beyond text-only to media IDs and embedded scripts
m-000082 | O | evaluate PRF per-query for drift harm; evaluation methodology not expansion itself
m-000083 | O | participatory audit of PRF help vs harm rates; evaluation and policy of default-on
m-000084 | Q | selective PRF: LLM decides when expansion should run (gates constructing expanded query)
m-000085 | Q | PLAID-PRF expands multi-vector query from top results then re-retrieves
m-000086 | Q | append diverse high-utility expansion vectors to query and re-run PLAID
m-000087 | O | validate multi-vector PRF with nDCG/MRR and compute overhead; evaluation
m-000088 | O | compare BM25, temporal, RM3, CE, RRF on diagnostics; retrieval stack evaluation
m-000089 | O | BM25 for top-rank vs RRF for deep recall; ranking-path roles not query craft
m-000090 | O | prefer temporal full-text BM25 for long-horizon snapshots; scorer choice not query rewrite
m-000091 | B | pipeline includes query expansion and PRF but substance is full multi-stage RAG stack; lean O
m-000092 | B | pairs chunking with expansion/PRF/RRF/rerank as RAG variant; expansion present, lean O
m-000093 | O | temporally fence citation context for BM25; feature/scoring hygiene post-index
m-000094 | O | quantify phantom fraction of unfenced citation gains; evaluation metric
m-000095 | O | interpret multi-hop top-k only after support-chain presence check; eval interpretation
m-000096 | O | report complete-support coverage beside top-k answer scores; evaluation reporting
m-000097 | O | ARSD measures query-action density needed; metric about search work not constructing queries
m-000098 | O | page-density vs query-action density; evaluation separates compression axes
m-000099 | O | search over document representation programs before indexing; index preprocessing
m-000100 | O | prefer learned doc representation programs over static BM25 indexing; index design
m-000101 | O | trace-driven failure labels (recall/ranking/selection/policy); diagnosis before stack change
m-000102 | O | benchmark fine-grained dedup hashing families; dedup evaluation
m-000103 | O | choose lexical vs semantic fingerprints for near-dup; dedup method selection
m-000104 | Q | LLM agent multi-step Boolean search under call budget; iterative query construction
m-000105 | O | rank Boolean/substring hits by match density without learned weights; ranking signal
m-000106 | O | scheduled graph repair for HNSW/DiskANN under churn; index maintenance
m-000107 | O | compare ANN repair policies only at matched realized budget; evaluation fairness
m-000108 | O | evaluate concave repair gains at discrete budgets not linear interpolation; eval method
m-000109 | O | do not rely on plain ACORN-1 filtered HNSW at very low selectivity; ANN algorithm limit
m-000110 | O | filter-failing nodes as bridges in filtered HNSW (RACORN-1); ANN search algorithm
m-000111 | O | prefer RACORN-1 bridge search at low selectivity; ANN retrieval method
m-000112 | O | evaluate open-web vs curated RAG on coverage and trustworthiness separately; eval design
m-000113 | O | prompt domain lists insufficient for citation control; measure realized citation rate
m-000114 | O | separate cited-claim faithfulness from trustworthy coverage metrics; evaluation
m-000115 | O | raise per-source exposure as faithfulness lever; post-retrieval context handling
m-000116 | O | raise retrieval recall before relying on exposure for trustworthy coverage; high-level RAG advice
m-000117 | O | force evidence-chain completion after retrieval; post-result reconciliation
m-000118 | O | keep trajectory bridge docs by counterfactual utility; document retention/scoring
m-000119 | B | keep entity-rich docs that redirect next query; result-handling whose consequence is next query; lean O
m-000120 | O | evaluate cluster semantic chunking vs fixed/recursive with RAGAs; chunking evaluation
m-000121 | O | prefer fixed-size or recursive chunking when cluster-based shows no gain; chunking choice
m-000122 | O | budgeted BFS link discovery with liveness and provenance checks; web collection crawl
m-000123 | B | history-based self-reflection retries failed collection steps; iteration of next action; lean Q
m-000124 | O | diagnose sparse-encoder lag as tokenizer vocab gap; encoder/index diagnosis
m-000125 | O | Vocabulary Transfer onto sparse-friendly vocabularies; encoder/index migration
m-000126 | Q | cast exploratory NL needs as logical query trees for planned multi-step retrieval
m-000127 | Q | decompose into atomic queries, costed query trees, concurrent rewrite-retrieve-generate
m-000128 | Q | task-adaptive routing between graph and document retrieval by query need (surface choice)
m-000129 | B | agent tools include query rewriting and clarification (in scope) plus retrieval/rerank/answer; lean Q
m-000130 | O | EVP quantization plus targeted rerank for ANN build; index construction and recovery
m-000131 | O | FLAS 1D presort before ANN graph construction; index layout for cache locality
m-000132 | Q | database-aware query decomposition on corpus summary plus multi-path retrieval
m-000133 | O | set-level multi-hop scores joint query-set compatibility; ranking complete sets
m-000134 | O | combine outputs of set-level multi-hop retrievers; fusion not query rewrite
m-000135 | O | certify per-domain contamination budgets and abstain; multi-domain retrieval control
m-000136 | O | soft demotion under certified contamination budgets; ranking control not query craft
m-000137 | O | staged biomedical figure screening and classification pipeline; curation not query construction
m-000138 | Q | reasoning before retrieval: explicit rewrite-then-retrieve or soft-token implicit reasoning
m-000139 | O | sampling reachability with finite-sample uncovered-mass bounds; coverage theory
m-000140 | O | reachable-set sample complexity exponential in dim/horizon; theory limit not query craft
m-000141 | O | diagnose multimodal retrieval on visual coherence vs text-image alignment axes; failure diagnosis
DONE | Q=37 B=8 O=96
