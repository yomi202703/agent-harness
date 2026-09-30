# The judge fixture corpus contract

`contract.json` is what admits a page into `skills/exsource/scripts/tests/fixtures/judge/`.
`expected.json` beside it is the oracle — the judgements a passing run actually recorded.
`phase3.sh` asserts the oracle against the contract, so the corpus cannot drift into pages
that satisfy a count while missing the property the count stood for.

This file exists because twice the corpus did drift. A round-up fixture was accepted on its
filename and turned out to be a bibliography of papers whose judged prefix held 25 URLs, 14 of
them arXiv abstracts and not one a project repository (**d-ah-20261001-005709**). Its
replacement then returned 121 pointers of which 58 were star-badge images, and an Acceptance
floor of four was satisfied by all 121 (**d-ah-20261001-012222**).

## Fields

- `row` — the source row the page stands in for. Where a row may vary, the alternatives are
  listed with `|`; `chinese-csdn` is the fixture's name, not necessarily its row, because a
  CSDN article refuses an anonymous fetch and the article comes from `chinese-segmentfault`
  (**d-ah-20261001-000809**).
- `kind` — what the page must be, in the words a person acquiring it can check.
- `primacy` — the `choice` the judgement must return. A repository README published by its
  authors is `primary`; a page on an aggregator the claimant publishes through is
  `self_primary`; a page explaining or comparing someone else's work is `secondary`.
- `shipped_span` — `none` where the judgement must return `None`, `url-bearing` where the
  returned span must contain a URL.
- `pointers` — the floor and the properties. `no_image_targets` is G8b: a URL the page uses as
  an embedded image is not a pointer. `min_repository_urls` is what separates a round-up of
  projects from a bibliography.
- `letters.min_a_or_b` — the floor that keeps a `C`-for-everything implementation from passing,
  which the ceiling-bound assertion alone did not (`run.py:2239`).

## The redaction

`corpus.redaction` is G8's second half. Before a body is judged and before any transcript
records it, every email address, every absolute home path and every key-shaped token run is
replaced by a **same-length** placeholder fill, and the manifest beside the corpus records the
count per class. Same-length is what keeps every oracle offset and every recorded span valid.
Without this the corpus cannot be committed at all: the repository's leak-check refuses a
third party's contact address, example key and home path, and it is right to
(**d-ah-20261001-005645**).

## The three `same_artefact` pairs

`same` and `different` are pairs of committed fixtures. `cannot_tell` is **built**, not saved:
every committed export records `"truncated": false`, and `same_artefact` no longer cuts a body
mid-sentence, so nothing in the corpus is a mid-sentence fragment any more. The check
constructs that side by cutting a fixture body at a character that is not a sentence
terminator. `pairs.cannot_tell.built_from` names which body, so the construction is fixed
rather than left to whoever writes the check (**d-ah-20261001-005554**).
