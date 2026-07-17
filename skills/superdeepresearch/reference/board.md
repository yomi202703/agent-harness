# board

The board is the coordinator's carry-item: a single current-champions table the
coordinator reads to answer "what is best on axis X, in regime R, right now"
without pulling any raw content into context. It is BOTH human-readable (the
coordinator reads a champion at a glance) AND machine-parseable (gaps.py raises
frontier signals from it, lint.py checks it). Truth still lives in the wiki graph
and the decisions ledger; the board is a generated window onto the current state.

## Location and cardinality
- One `board.md` at the vault root (a vault has at most one board). Not under any
  node directory. gaps.py and lint.py look for exactly `<vault-root>/board.md`.
- Generated / maintained (like `index.md`), not a wiki node. It is excluded from
  the orphan and link scans, so its evidence pointers are not counted as graph
  edges and the file is never flagged as an orphan.

## Hard cap
- At most 100 champion rows. If the regime granularity would exceed 100 rows,
  round regimes up to families and state the rounding at the top of the board
  (see the header line below). The cap does not move; the granularity does.

## The one comparison rule (a prior-run lesson, stated as a ban)
- Comparison is legal ONLY within a single regime. One row = one (axis, regime)
  pair, and a champion is the best subject measured on that axis under that
  regime. Never compute a cross-regime average and never crown a champion by
  mixing measurements from different regimes: a cross-regime average is banned
  outright. If you want a regime-agnostic claim, that is a separate axis/regime
  row with its own explicit regime label (e.g. `all-regimes-pooled`), never an
  average silently laundered across rows.

## Serialization
The board is markdown so a human reads it directly, with two fixed sections a
parser keys off by their exact heading text. A writer and a parser agree on this
format precisely; do not drift from it.

### Top of file
```
# board: <topic>

regime_rounding: <none | one line naming the family rounding applied>
```
- Line 1 is an `# ` H1 (free text after `board:`).
- `regime_rounding:` is a single line. `none` when every regime is at native
  granularity; otherwise one line stating how regimes were rounded to families
  to fit the 100-row cap. Parsers do not depend on this line; it is for the human
  and for the audit trail.

### Section 1: champions (required)
A heading line whose text is exactly `champions` (matched case-insensitively,
any `#` depth), followed by one GitHub-style markdown table. The table has
exactly these seven columns, in this order, with these header names:

```
## champions

| axis/regime | champion | margin | evidence | dethrone_condition | last_challenged | refresh_ttl |
|---|---|---|---|---|---|---|
| <axis> / <regime> | [[sources/<id>]] | <margin over runner-up> | [[sources/<id>]] | <what measurement unseats the champion> | YYYY-MM-DD | <N>d |
```

Column contract (all seven cells required and non-empty per data row):
- `axis/regime`: the axis and the regime, one pair per row. Written
  `<axis> / <regime>`. This is the comparison scope; the ban above applies to it.
- `champion`: a wikilink to the current champion node (`[[sources/<id>]]` or any
  wiki node). Pointer only ── the board never inlines the subject's content.
- `margin`: the margin over the runner-up within this regime (e.g. `12%`,
  `+3.1 pts`, `2.0x`). Free text; states how safe the crown is.
- `evidence`: a wikilink to the evidence node backing the crown. Per the night-run
  invariant, the evidence pointer points into the evidence layer only (a source /
  measurement node), never into `ideas/`.
- `dethrone_condition`: the measurement that would unseat the champion (what a
  challenger must show). This column is what a cycle turns into a frontier query.
- `last_challenged`: `YYYY-MM-DD`, the date this row was last contested by a real
  measurement. Same date semantics as a source's `last_searched`.
- `refresh_ttl`: `<N>d` (e.g. `30d`). When `last_challenged + refresh_ttl <=
  today`, the row is stale and gaps.py surfaces it as `board_stale_champions`.
  Same TTL semantics as a source's `refresh_ttl`.

Separator row (`|---|---|...`) is required (standard markdown) and is ignored by
parsers. The header row is identified by containing `axis/regime`; every other
non-separator `|`-row inside the champions section is a data row.

### Section 2: unchallenged subjects (required, may be empty)
A heading line whose text is exactly `unchallenged subjects` (matched
case-insensitively, any `#` depth), followed by a markdown bullet list. Each
bullet names a candidate subject that no measurement has yet placed on any axis:

```
## unchallenged subjects

- <subject name>: <one line ── why it is named but not yet measured onto an axis>
```

This section is the guard against a filter silently excluding the very subject of
the search (a prior-run lesson): a named-but-unmeasured subject stays visible here
instead of disappearing. gaps.py counts and lists these as `board_unchallenged`.
If there are none, keep the heading with an empty list (or a single `- none`
bullet, which parsers treat as zero real subjects by leaving the list otherwise
empty ── prefer simply no bullets).

## Dethroning is logged, the board shows only the present
- The board only ever shows the current state (current champion per row). When a
  champion is replaced, log the dethroning to the vault decisions ledger with a
  date (old champion, new champion, axis/regime, the measurement that unseated
  it). The board row is then overwritten in place with the new champion and a
  fresh `last_challenged`; history lives in decisions, never in the board.

## House style
- No `**` bold and no em-dash in the board. The box dash `──` is fine.
