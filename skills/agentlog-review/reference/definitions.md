# Definitions and interpretation

All numeric defaults are named design policy informed by measurements, not properties of the tools. Every detector uses
full names and canonical JSON arguments; child files and inline sidechains have
separate execution contexts. Parent session summaries include their children.

| Category | Default / override | Evidence |
| --- | --- | --- |
| reread | 1 overlapping covered line/requested page; --reread-min-overlap | Successful Read after successful Read, same lexical path/version/context/range basis; no compaction or intervening file mutation |
| repeat_call | occurrence 2; --repeat-min-count | Identical tool name and canonical JSON arguments in one context |
| retry_loop | 5 subsequent calls; --retry-window; token Jaccard >=0.6; --retry-similarity | Error result precedes same-tool call with similar arguments; exact retries included |
| oversized_output | >8000 UTF-8 bytes; --output-bytes | String result bytes, or canonical JSON bytes for structured content; share of parent session tool-result bytes |
| unused_config | no numeric threshold | Explicit skill listing or deferred MCP tool inventory, with no explicit invocation in parent or children |

`--report-limit` defaults to 10 sessions and 10 rows per category/ranking; findings.jsonl is
complete. Successful Read residency requires a result. Write, Edit, MultiEdit,
NotebookEdit and edited_text_file attachments invalidate reads. Edits invalidate
even if unsuccessful, conservatively. Compaction drops all read residency,
including references to files in retained summaries. At parse time, tab/arrow
line-number prefixes in string or text-block results establish disjoint inclusive
covered intervals; explicit "Showing lines X-Y" / "Returned lines X-Y" notices
supply intervals when prefixes are absent. Only derived numbers reach SQLite,
never bodies. Numbered output takes precedence over requested offset/limit, so a
truncated no-limit read followed by its continuation is paging. `coverage_basis`
records result_line_numbers, result_notice, requested_no_line_numbers,
requested_error, requested_missing_result or requested_pages. Errors retain
requested bounds for inspection but never establish residency. Invalid line
requests remain invalid even with numbered results. An unbounded fallback range has
unknown end; its overlapping count is null when both reads are unbounded. Disjoint
explicit ranges never count. A pages argument selects page identity instead of line
identity. Positive inclusive ranges and comma-separated lists are union-normalized
(e.g. `1,3-5`); overlapping pages are counted once. Page and line identities never
merge. A PDF Read without pages is treated as a line request and never matches a
later pages Read of that file: this is an explicit known blind spot, retained
because the logs do not prove all-page coverage. Unparseable values match only the identical canonical JSON value, never
a valid page range; their overlap is unknown. Pages are requested bounds, not
proof of returned PDF content. The overlap threshold applies in the selected unit. Offset 0 is normalized to line 1. Symlinks and Bash file accesses are not resolved.
Mutations invalidate residency only in their own context. A child/inline
sidechain Write/Edit therefore leaves parent residency intact; a legitimate
parent reload is a known reread false positive, accepted to avoid losing
candidates through an inferred cross-context ordering.

An error is is_error, structured error / nonzero exitCode or exit_code, or an
anchored Bash exit-code/status marker. Words such as error in arbitrary returned
source text do not establish failure. Retry similarity is Jaccard of lowercase
word/path tokens from canonical JSON arguments. Each retry cites the nearest
matching error within the call-count window. Failed calls alone and API retries
are outside this category. Legitimate repeats/polls can be candidates.

Skill use comes from Skill tool arguments, explicit command-name tags, leading
slash commands and invoked_skills attachments. Slash names count only against
names explicitly offered as skills. MCP use requires actual mcp__SERVER__TOOL
calls. Tool names merely present in text/listings are offers, never use. Human
MCP instruction names cannot establish namespace mappings. Recorded deferred
tool inventories are partial offers, not proof of availability for a full session.
Invoked skill bodies count as used even if subsequent usefulness is unknown.
Inventories outside the log are never inspected.

The parser reads every JSONL recursively, keeps parent/child/source identity,
union-deduplicates distinct blocks and deduplicates request usage through
requestId/message.id aliases, taking per-field maxima. Full tool arguments and
structured results remain available behind `Parser.parse`. Physical order is
historical execution order; parentUuid is preserved rather than used to discard
alternate branches. Fork copies in separate files remain separate work.

## Output contract

Each findings.jsonl record has schema_version=1, category, session_id (parent),
project, context, isSidechain, source_session_id, agent_id, locator, related and
details. Locator has corpus-relative file, 1-based physical line, uuid and
tool_use_id where present. Related pointers cite prior reads/calls/error results.
Details contain category metrics and target/config names, never raw tool results
or prompts. Paths and names may be private; outputs belong in local state.

metrics.json contains selected session/file counts, usage, sidechain counts,
parse diagnostics, metadata counts, policy, wall_seconds and per-session
inventory visibility. Known metadata not used by a detector is counted alongside
unknown metadata; those counts are not parse errors. Empty inputs produce a
zero-session report. Since selects whole parent/child histories with any dated
event on/after the date, preserving earlier context. All files are parsed before
filtering so log cwd aliases can be matched. Parse errors return status 1;
argument/input/output errors return 2. Each output is replaced atomically (the output set is not one transaction).
The database is rebuilt, including an empty selection; no incremental merging.
SQLite stores private tool arguments; the output guard refuses Git repositories
(including worktrees via their .git file) and the input root after resolving symlinks.

The human report is derived from SQLite. Sessions rank by combined reread,
repeat_call and retry_loop counts, then total findings. Each of those categories
appears before volume/configuration examples. The named `report_output_bytes`
default is 32768 (`--report-output-bytes`), strictly above the floor; detection
keeps `output_bytes=8000` for permissive candidates. Fleet output rankings separate
`media` (observed image/document blocks), `pdf` (Read of a .pdf without a media
block) and `text_or_other` (everything else, not a guarantee of plain text).
Media encoding bytes are not text/token consumption. Findings below the ranking
floor remain in SQLite and JSONL. A hard 524288-byte UTF-8 ceiling ends the report
at a whole-line boundary with an evidence pointer, even with pathological names
or large inventories. The fleet configuration table shows at most top-N names ranked by the count of
sessions where offered=1 and used=0 (not offered count minus all uses). Query
fleet_configuration for the complete offered/used table.
Never-used means offered in at least one selected parent session and invoked in
none; used counts also include sessions with no recorded offer.

## Benchmark comparison

Run `evaluate.py --root SNAPSHOT --review OUTPUT --pooled POOLED.jsonl` to audit
primary/related physical locators and compare real-session category coverage.
It writes evaluation.json and evaluation.md under the review directory. Explicit aggregate
session_ids are credited; null/config-only rows stay separate and have no session
recall denominator. With no pooled sessions, coverage is explicitly
unmeasurable (coverage_status and coverage_reason), including unused_config
on the frozen benchmark; detected-session counts do not establish coverage. Benchmark-native types, thresholds and scope differ: API
errors without tool retries, rewritten files, repeated user-turn labels, output
filter opportunities, and external configuration audits are not equivalent.
Coverage measures overlap with the union, not statistical recall against truth.

## Grouped human rankings (v1.2)

`grouped_calls` groups each repeat_call/retry_loop category by full tool name,
canonical JSON input and context. Per-occurrence findings and category/session
counts remain unchanged. Repeat occurrence_count includes every matching call,
including the initial call and calls below the configured detection threshold;
retry occurrence_count counts qualifying retry findings only. finding_count
always counts emitted candidates. Repeats cite the first executed match and last
candidate; retries cite first/last qualifying retry calls. A 12-hex SHA-256 prefix
of tool name + NUL + canonical input identifies signatures in the summary; the
view retains complete inputs for exact identity, so hash collisions do not merge
groups. Similar but different retry inputs remain separate signatures.

Fleet top candidate/output lists use a hard three-row cap per project/parent
session, applied after ranking within each session and before the global top-N
selection. Lists can therefore contain fewer than N rows. This also applies to
rereads and each output-kind list. Aggregated session/file rankings have one row
per identity. Per-session repeat/retry examples are grouped and count omitted
signature groups separately from emitted candidate counts. Oversized outputs
report findings at/below the ranking floor separately from eligible findings cut
by the per-session row cap. Fleet configuration is row-capped so a long inventory
cannot consume an unbounded prefix ahead of per-session sections.

On exception (including database construction), run's finally block closes the
store and removes agentlog.db.tmp; previously published agentlog.db is retained
until replacement. Atomic outputs still do not form a multi-file transaction.
