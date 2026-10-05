# Definitions and interpretation

All numeric defaults are design policy, not measurements. Every detector uses
full names and canonical JSON arguments; child files and inline sidechains have
separate execution contexts. Parent session summaries include their children.

| Category | Default / override | Evidence |
| --- | --- | --- |
| reread | 1 overlapping requested line; --reread-min-overlap | Successful Read after successful Read, same lexical path/version/context; no compaction or intervening file mutation |
| repeat_call | occurrence 2; --repeat-min-count | Identical tool name and canonical JSON arguments in one context |
| retry_loop | 5 subsequent calls; --retry-window; token Jaccard >=0.6; --retry-similarity | Error result precedes same-tool call with similar arguments; exact retries included |
| oversized_output | >8000 UTF-8 bytes; --output-bytes | String result bytes, or canonical JSON bytes for structured content; share of parent session tool-result bytes |
| unused_config | no numeric threshold | Explicit skill listing or deferred MCP tool inventory, with no explicit invocation in parent or children |

`--report-limit` defaults to 20 examples per ranking/session; findings.jsonl is
complete. Successful Read residency requires a result. Write, Edit, MultiEdit,
NotebookEdit and edited_text_file attachments invalidate reads. Edits invalidate
even if unsuccessful, conservatively. Compaction drops all read residency,
including references to files in retained summaries. An unbounded Read range has
unknown end; its overlapping count is null when both reads are unbounded. Disjoint
explicit ranges never count. Offset 0 is normalized to line 1. Symlinks and Bash file accesses are not resolved.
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
argument/input/output errors return 2. Each output is replaced atomically.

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
