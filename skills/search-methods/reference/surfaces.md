# Per-surface acquisition instructions

One section per surface. The driver passes the matching section verbatim into the worker prompt. Editing a section changes what is collected; record why in the repo's `docs/decisions/`.

## git

Search GitHub for repositories, issues, discussions and READMEs published or updated inside the window that describe HOW to search, enumerate, or avoid missing material: query construction, pagination limits, deduplication, coverage proofs, ranking behaviour, index quirks. A repository that merely uses search is not a sighting; a repository that documents a technique is.

## x

Search X for posts inside the window describing search technique on any surface. X posts cannot be fetched back, so every span from this surface will verify as `unfetchable`. Quote verbatim anyway: the span is what a later reader checks by hand. Never infer a timestamp; if the exact UTC second is not visible, the row belongs in the reject ledger.

## paper

Search arXiv and the open literature for papers published inside the window on retrieval, enumeration, recall estimation, coverage guarantees, query expansion, deduplication, and screening. A paper that reports a measured limit of a search method is worth more than one that proposes a new one. Cite the exact URL whose own text contains the span you quoted: a span taken from the full text cites the full-text URL, and a span from the abstract page cites the abstract page.
