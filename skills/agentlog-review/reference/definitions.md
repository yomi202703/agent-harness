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
| wait_poll | deployed hook; --wait-classifier-path | Bash call denied by imported find_violation; nearby calls form one episode |
| unused_config | no numeric threshold | Explicit skill listing or deferred MCP tool inventory, with no explicit invocation in parent or children |

findings.jsonl is complete. Successful Read residency requires a result. Write, Edit, MultiEdit,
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

The human report is derived from SQLite and contains a fixed top three per
category, with no combined score or per-session sections. wait_poll ranks by
foreground_idle_seconds then cycles; background_timer_seconds is shown but never
ranked. retry_loop ranks by qualifying retry/error count;
repeat_call by occurrence count; reread by finding count per lexical file path,
context and parent session; oversized_output by result bytes. Ties use stable
identity/locator order. Repeat/retry retain grouped_calls signature identity.
No per-session quotas or report-only output floor apply. unused_config appears
only in fleet totals and the configuration table. `--report-limit` (default 10)
controls that table alone, ranked by sessions where offered=1 and used=0 (not
offered count minus all uses). Query fleet_configuration for the complete table.
Never-used means offered in at least one selected parent session and invoked in
none; used counts also include sessions with no recorded offer.

output_kind remains metadata: media is an observed image/document block; pdf is
Read of a .pdf without observed media; text_or_other is everything else. Encoding
bytes do not establish token consumption. Detection keeps the >8000-byte default
floor (`--output-bytes`). Complete evidence is in findings.jsonl and agentlog.db.
REPORT_MAX_BYTES remains a 524288-byte UTF-8 safety ceiling, asserted after
rendering; pathological names/locators are cut at a whole-line boundary with an
evidence pointer. Normal reports need no truncation.

## Hook-backed waits (v1.3)

At analysis time, import idle_wait_guard.py by path with importlib; never copy its
deny logic. Resolve the real skill directory, then ../../harness/hooks/idle_wait_guard.py;
`--wait-classifier-path` overrides it. The deployed hook guards main() with
__main__, so import does not read stdin or run its CLI. metrics.json's
wait_poll_classifier records resolved path, sha256, status and any unavailability
reason including the exception class; report.md includes the same provenance in
one header line. Any Exception during import (including missing files or a
missing callable find_violation) makes the detector unavailable and leaves
wait_poll empty without failing the run. Other categories still run. Changes to the hook affect
future classifications; the recorded hash identifies the version used. A per-call
Exception from find_violation or idle-second computation (including _parts and
_sleep) leaves that command unclassified and increments classifier_errors in
metrics.json and the report header; subsequent calls and other categories continue. The failed command contributes neither a cycle nor
seconds to an episode. Import failures do not count as per-call errors.

Classify every parsed, deduplicated Bash call with command and
run_in_background is True. Non-None return values are rule names, irrespective
of results or whether a background call later completed. Group within a single
transcript/context: two successive deniable calls join if at most two other tool
calls intervene (call-index distance <=3). Compaction splits episodes. Results,
text, inventories and other contexts do not advance that context's call index.
There is no timestamp-gap cutoff; file/context boundaries never join. A single
deniable call is an episode too. This call-distance policy is implemented in
detectors.py and tested with synthetic gaps and compaction.

Each wait_poll finding has cycles (deniable call count), foreground_idle_seconds,
background_timer_seconds, first_locator, last_locator, first_timestamp, last_timestamp, wall_span_seconds
and sorted unique rules. Its primary locator is the first call; related includes
all later deniable calls, preserving every covered call. Wall span is last minus
first call timestamp, null for absent/invalid/incompatible/backward timestamps.
It excludes the last call's execution duration. Foreground idle seconds sum each
accepted literal sleep once per call, using the imported hook's _parts and _sleep
helpers, for calls where run_in_background is not True. Background timer seconds
use the same accounting for calls with run_in_background is True and are shown
separately, never used to rank episodes. A loop body is counted once, never
multiplied by unknown iterations.
If helpers are unavailable, parse only plain command-position sleep N[smhd]
(integer or decimal with digits before the dot), with no expansions or extra
arguments. Unknown durations contribute zero. No raw commands enter findings or
the wait report; SQLite retains ordinary tool input evidence. Literal sums are
not measured idle time. Parser replay deduplication can lower raw hook counts;
fork copies in separate files remain separate calls.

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

## Grouped call evidence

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

On exception (including database construction), run's finally block closes the
store and removes agentlog.db.tmp; previously published agentlog.db is retained
until replacement. Atomic outputs still do not form a multi-file transaction.
