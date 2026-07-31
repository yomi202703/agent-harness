m-000001 | O | Detects silent Search-API hard-caps; truncation signalling, not query construction
m-000002 | B | Partial-export confirmation vs total_count; narrow-filters is advice only - leans O (result handling)
m-000003 | O | Pagination order and limit checks before retaining pages
m-000004 | O | Page-size and Accept-header contract for code search, not what query to send
m-000005 | O | Acceptance criterion for non-silent truncation and non-looping pagination
m-000006 | O | Architect around search rate quotas; infrastructure, not query craft
m-000007 | O | Mark quota exhaustion as unavailable not empty; result signalling
m-000008 | O | HTTP param encoding and Link-header pagination hygiene, not better query content
m-000009 | O | Cursor-based pagination plumbing for branch search pages
m-000010 | O | Full pagination of multi-page listings; result walk, not query construction
m-000011 | Q | Requires repo (or other) scope qualifier on code-search query before send
m-000012 | Q | Prepends repo:owner/repo to the query string before /search/code
m-000013 | Q | Chooses Search Issues with is:issue qualifier over unscoped list endpoint
m-000014 | Q | Sends server-side search with qualifiers (in:name fork:true) instead of client filter
m-000015 | O | Continue past single page when total_count exceeds; pagination completeness
m-000016 | O | Cursor-page until max_items or total_count; result walk
m-000017 | O | Report items_pulled vs total_count; truncation transparency
m-000018 | O | Avoid low default result limits; limit config, not query text
m-000019 | O | Hard caps without truncation signalling; presentation of results
m-000020 | Q | When range crosses index tiers, issue a query per tier (multi-query split)
m-000021 | Q | Force split of cross-tier interval into per-tier queries or reject unsplit range
m-000022 | O | Continue upstream paging past first page; pagination, not rewrite
m-000023 | O | Expose page input when metadata implies more pages; API pagination surface
m-000024 | O | Follow nextRecordsUrl cursors to exhaustion; result walk
m-000025 | O | Auto-paginate wrappers and spill oversized results; pagination and transport
m-000026 | O | Avoid N+1 crawls that only fetch leaf page 0; crawl completeness, not query craft
m-000027 | Q | Prefer one server-side filtered search (filters as what is sent) over client enumerate-then-filter
m-000028 | O | Abort on over-limit match set; bound/error handling, not constructing next query
m-000029 | O | limit+1 truncation signal; result signalling
m-000030 | O | Unique tiebreaker for offset pagination order; page stability
m-000031 | O | Unique tiebreaker for range pagination on non-unique timestamps
m-000032 | O | Keyset cursor columns must match ORDER BY; pagination correctness
m-000033 | O | Fall back to offset paging when large single-shot size is rejected
m-000034 | O | Keep fetching while continuation cursor non-empty
m-000035 | O | Budget-cut searches return partials with resume cursors; result handling
m-000036 | O | Generation-stamped race-safe next-page drops; pagination concurrency
m-000037 | O | Result-limit interaction with fusion/dedup ranking; post-retrieval ranking effects
m-000038 | O | Path normalization and zero-result handling for local search false negatives
m-000039 | O | Graph-partitioned ANN fanout/merge; index retrieval architecture
m-000040 | O | Avoid early pre-resolution dedup of candidates; candidate-set handling
m-000041 | Q | GitHub plugin discovery query uses owner and public-repo filters (plus bounded page)
m-000042 | Q | Crafts X advanced search: from:, filter:videos, date range
m-000043 | Q | Crafts Gmail operators (from:, has:attachment, older_than:, is:unread)
m-000044 | Q | Crafts Gmail larger: size operator as the search sent
m-000045 | Q | Combines Gmail operators to isolate one matching message
m-000046 | Q | Crafts Google operators site:, intitle:, inurl:, exact-match
m-000047 | O | Capture URLs and chase redirects after results arrive; post-result work
m-000048 | Q | Builds query by pairing entity name with city/place
m-000049 | O | Index sub-chunks return parent; indexing/chunking
m-000050 | O | Index-side hypothetical questions on chunks; document indexing not query-side HyDE
m-000051 | O | Index LLM summaries of chunks; indexing
m-000052 | O | Multi-scale chunk index plus RRF fuse; indexing and fusion
m-000053 | O | Production KB architecture (chunks, sync, hybrid); system design not query craft
m-000054 | O | Expose multiple search primitives over a KB; tool surface design, not choosing a query
m-000055 | Q | Routes need to different retrieval paths (chooses which surface/path to query)
m-000056 | O | Credible RAG baseline stack (keyword+vector+filters+rerank); system design
m-000057 | Q | Shodan-style device search with port/SSL filters as the query
m-000058 | Q | Google dork operators site:, filetype:, intitle: as query craft
m-000059 | O | Wide vector retrieve then cross-encoder re-rank; reranking
m-000060 | O | Parallel vector/BM25/fuzzy then RRF; multi-retriever fusion not query rewrite
m-000061 | O | LLM re-rank of hybrid code hits then RRF; reranking
m-000062 | O | Id-allowlist filters inside search kernel; engine filter mechanics not query craft
m-000063 | Q | Chooses keyword plus metadata filters over vector-only for exact structured match
m-000064 | Q | Multi-site username scan: chooses many surfaces to query for one need
m-000065 | Q | Auto-generates Google dorks from person name plus clue
m-000066 | O | Outlook search settings (top-results off, include deleted); client config not query text
m-000067 | Q | Chooses institution site-internal search surface over general web
m-000068 | Q | Same: prefer site-internal surface over general web for current org docs
m-000069 | O | Credible RAG baseline stack; same system-design scope as m-000056
m-000070 | Q | Multi-step agent loop that refines queries against shared index from intermediate results
m-000071 | O | Wide vector then cross-encoder re-rank; reranking
m-000072 | O | Hierarchical code chunking plus hybrid; indexing
m-000073 | Q | Chooses reverse image/video search surface for prior-upload check
m-000074 | Q | Chooses Chinese-language platforms as the search surface over Google alone
m-000075 | Q | LinkedIn query craft: exact phrases plus location filters
m-000076 | Q | X advanced operators filter:verified, min_faves, -filter:replies
m-000077 | O | Sparse/dense fusion with RRF and optional rerank; multi-retriever not query construction
m-000078 | Q | When site: negation unsupported, send native store filters / blocklist instead
m-000079 | O | Measure HNSW M/ef params; index tuning
m-000080 | Q | Google dork operators for exposed public pages/assets
m-000081 | O | Archive matcher also matches media IDs/scripts; engine matching internals
m-000082 | O | Evaluate PRF drift harm per query; evaluation methodology, not expansion itself
m-000083 | O | Participatory audit of PRF help/harm rates; evaluation, not constructing queries
m-000084 | Q | Selective PRF: LLM decides when to expand the query from feedback docs
m-000085 | Q | PLAID-PRF expands multi-vector query from top results then re-retrieves
m-000086 | Q | Appends selected PRF expansion vectors to the query for a second pass
m-000087 | O | Validate multi-vector PRF with nDCG/MRR and cost; evaluation
m-000088 | O | Compare BM25/temporal/RM3/rerank/RRF as diagnostic suite; evaluation
m-000089 | O | Prefer BM25 for top-rank vs RRF for deep recall; ranking strategy
m-000090 | O | Prefer temporal BM25 for multi-snapshot ranks; retriever choice not query rewrite
m-000091 | B | Full multi-stage RAG stack; expansion/PRF present but substance is pipeline - leans O
m-000092 | B | Chunking plus expansion/PRF/RRF/rerank stack; substance is multi-stage RAG - leans O
m-000093 | O | Temporally fence citation context for BM25; retrieval feature fencing
m-000094 | O | Quantify phantom citation-context gain; evaluation metric
m-000095 | O | Interpret multi-hop top-k only with support-chain presence; metric reading
m-000096 | O | Report complete-support coverage beside answer scores; evaluation reporting
m-000097 | O | ARSD measures query-action density of answers; measurement not construction
m-000098 | O | Page-density vs query-density measures; evaluation axes
m-000099 | O | Search over document representation programs pre-index; indexing/representation
m-000100 | O | Prefer learned document representation programs; indexing
m-000101 | O | Trace-driven stage labels for RAG/agent failures; diagnosis framework
m-000102 | O | Benchmark near-duplicate text hashing families; dedup evaluation
m-000103 | O | Choose lexical vs semantic fingerprints for near-dup; dedup technique
m-000104 | Q | Multi-step Boolean search agent under call budget (iterates what to send)
m-000105 | O | Rank Boolean/substring hits by match density; ranking without term weights
m-000106 | O | Scheduled ANN graph repair under insert/delete churn; index maintenance
m-000107 | O | Compare ANN repair policies at matched budget; evaluation fairness
m-000108 | O | Evaluate concave repair baselines at discrete budgets; evaluation method
m-000109 | O | ACORN-1 low-selectivity filtered HNSW failure; ANN filtered search
m-000110 | O | Adaptive bridge fallback in filtered HNSW; ANN search path
m-000111 | O | RACORN-1 bridge search at low selectivity; ANN technique
m-000112 | O | Separate open-web vs curated RAG on coverage and trust; evaluation
m-000113 | O | Prompt-only trusted-domain lists fail citation control; post-result citation policy
m-000114 | O | Separate faithfulness and trustworthy-coverage metrics; evaluation
m-000115 | O | Raise per-source exposure for claim faithfulness; how much of results the model sees
m-000116 | O | Raise retrieval recall before exposure for coverage; high-level RAG lever not query craft
m-000117 | O | Force full evidence-chain reconciliation after retrieval; result handling
m-000118 | O | Keep bridge docs by counterfactual trajectory utility; document selection not query text
m-000119 | B | Keep entity-rich docs because they redirect next query; substance is doc retention - leans O
m-000120 | O | Evaluate semantic cluster chunking vs fixed/recursive; chunking eval
m-000121 | O | Prefer fixed/recursive chunking when cluster gains absent; chunking choice
m-000122 | O | Budgeted BFS web collection with liveness/provenance; collection crawl
m-000123 | O | History-based self-reflection on failed collection steps; collection repair not search query
m-000124 | O | Diagnose sparse-encoder lag as tokenizer vocab gap; encoder/index diagnosis
m-000125 | O | Vocabulary Transfer for learned sparse encoders; model/index adaptation
m-000126 | Q | Cast exploratory needs as logical query trees for planned multi-step retrieval
m-000127 | Q | Decompose into atomic queries, costed trees, concurrent rewrite-retrieve
m-000128 | Q | Route by need between graph and document retrieval surfaces
m-000129 | B | Agent tool suite: rewrite and clarification are query-side, but suite also rerank/answer - leans Q
m-000130 | O | EVP quantization ANN build plus targeted rerank; index construction
m-000131 | O | FLAS 1D presort before ANN graph build; index layout
m-000132 | Q | Database-aware query decomposition plus multi-path retrieval on corpus summary
m-000133 | O | Score joint query-set compatibility for multi-hop passage sets; set-level ranking
m-000134 | O | Combine set-level multi-hop retriever outputs; fusion of retrievers
m-000135 | O | Certify multi-domain contamination budgets and abstain; retrieval control not query text
m-000136 | O | Soft demotion vs hard cascade under certified contamination; ranking policy
m-000137 | O | Staged biomedical figure/caption curation over PMC; curation pipeline
m-000138 | Q | Reason-before-retrieve: explicit rewrite or soft-token query-side reasoning
m-000139 | O | Sampling reachability with finite-sample coverage bounds; theory of coverage
m-000140 | O | Exponential sample complexity of reachable-set recovery; theory bound
m-000141 | O | Diagnose multimodal retrieval on coherence vs label-alignment axes; failure diagnosis
DONE | Q=38 B=5 O=98
