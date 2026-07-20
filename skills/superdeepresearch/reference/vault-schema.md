# vault-schema

What a run writes to disk. It lives once here, never copied into a vault. The scripts parse exactly these shapes, so a change here is a change to `quotes.py`, `grounding.py`, and `current_numbers.py`.

    <vault>/
      STATUS.md              the owner's question + the 5-10 sub-questions, fixed at run start
      questions/<slug>.md    one per sub-question: the ledger for that point
      sources/<id>.md        one per material: provenance for the ledger lines that cite it
      raw/arxiv/<id>.{pdf,md,meta.json}   the localized originals (immutable)
      raw/clones/<owner>__<repo>/         localized repos and model cards
      report.md              the run's one deliverable
      recs.json verdicts.json             the enumeration set and its triage verdicts

`git init` at bootstrap: git history is the operation log, and a run's writes show up as a reviewable diff. Vaults never live under the skill (`~/.claude` is a shared tree; a vault there bloats it).

## Sub-question page (the ledger)
One page per sub-question, fixed at run start. Body is an append-only, dated log, one line per finding:

    - [YYYY-MM-DD] reinforce|refute|update ── <one line> ([[sources/<id>]], q: "<verbatim span>")

The span is chosen first and the claim restates it; the line is written as one act. The format shows the claim before the quote because that reads better, not because it is written in that order.

`reinforce` / `refute` / `update` is the correlation between papers: it records that this finding strengthens, contradicts, or revises what an earlier line said about the same point. Never rewrite a past line; a reversal is a new `update`.

There is no per-page summary section. The summary layer is `report.md`, and `current_numbers.py` audits it there: summarizing is where rounding and dropped qualifiers enter, so the check follows the summary wherever it lives.

## Quoted citation
The span must actually occur in the localized original; `quotes.py` re-checks it. That is what makes "did you open the original" machine-derivable rather than a self-report.

- file-backed (arxiv): `([[sources/<node>]], q: "<verbatim span>")`
- directory-backed (clone): `([[sources/<node>]], q@<path/inside/repo>: "<span>")`

The original resolves from the cited source node's `source:` frontmatter. Matching normalizes rendering artifacts only (NFKC, dash/quote unification, hyphenation across line breaks, whitespace, case), never word order or dropped tokens, so a paraphrase still fails. One clause is usually the right span length. If the span crosses a table or an equation, quote the adjacent prose instead.

Signals: `quote_not_found` (not in the original, so the claim was written from memory), `claim_without_quote`, `quote_unresolvable` (e.g. a clone quote with no path).

## Source frontmatter
    type: source | web | model | ...     role, not a fixed enum
    source: raw/arxiv/<id>.md            the file every quote is checked against
    localization: pdf-saved:<path> | cloned:<path> | unavailable:<reason>
    grounding: code-read | pdf-full | pdf_read | assumption
    verdict: confirmed | reference | ...
    refute: survived | weakened | refuted
    refute_by: <the separate executor that settled it>

`localization` and `grounding` are different axes: is the original at hand, and how far was it read. Localize before creating the node, unconditionally; the only exception is `unavailable:`, which can never be load-bearing. `abstract` is not a legal grounding value, because the full text is local and parking there describes a choice not to open a file already on disk.

Copy `localization` and `source:` verbatim from the trawl receipt. A node whose `source:` does not point at the localized original cannot be cited from.

## dictionary.md (optional)
Grounded definitions of the run's terms of art, definition only, no verdicts. Same citation as a ledger line: `- <term>: <definition> ([[sources/<node>]], q: "<span>")`. It is quote-checked despite not being a ledger: it is the one layer whose whole justification is being grounded in primaries rather than in model memory, so exempting it would leave that claim unverified. A term with no span in a localized primary is not an entry.
