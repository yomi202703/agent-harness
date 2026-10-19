# agentlog-review v1 design

## Scope and evidence

Detection and English reporting of Claude Code JSONL only; no model calls or
improvement proposals. Read the frozen benchmark design, all 13 run notes,
adapter category/locator mappings and comparison (including the verified
explanation register). Its union is a coverage reference, not gold labels.
Broader native categories (API errors, overwrites, repeated turn labels, output
filter opportunities and external configuration audits) remain distinguishable.
Use Python standard library only. Development/evaluation always specifies the
frozen root; never inspect live projects. Synthetic tests alone enter Git.

## Parser interface

`Parser.parse(path, root) -> Transcript` isolates Claude schemas from detectors.
Transcript contains ordered events, unioned message blocks, request usage,
identity and diagnostics. Retain one parent session group at a time, bounding
memory by its transcripts rather than by the fleet.
Enumerate every JSONL recursively, including workflow journals. The containing
`<session>/subagents/**` supplies parent identity; each child file is its own
context. Preserve record sessionId, agentId, parentUuid and isSidechain;
inline sidechains have independent contexts. Physical order governs execution,
not timestamp order or a reconstructed single parentUuid branch: branches are
observable historical work and must not be silently discarded. Compaction
boundary events retain metadata and reset resident reads; preserved summaries
and compact_file_reference do not prove that full file contents survived.

Usage requestId and message.id are aliases; union aliases even if introduced
on different lines. Take per-field maxima within each request, then sum requests.
Union distinct message blocks; tool IDs additionally deduplicate replayed calls
within a context. Retain full names, arguments and structured result bodies;
join by tool_use_id within the context. No input size cap. Malformed JSON/schema
is counted and located; unsupported metadata types are counted separately.
No arbitrary string scanning establishes MCP use: only mcp__* tool_use does.
Skill tool arguments, command-name tags, leading slash commands and invoked_skills
attachments supply explicit invocations. Skill listings and actual deferred MCP
tool inventories supply offered configuration; missing inventories are cannot-see.
Human MCP instruction names alone cannot prove a tool namespace mapping.

## Definitions and named policy defaults (not measurements)

- `reread_min_overlap=1` (`--reread-min-overlap`): successful Read calls to a
  lexically normalized absolute file (cwd resolves relative paths), with at least
  this many overlapping requested lines in the same context, unchanged since
  the earlier read and no compaction. Offset defaults to 1 and explicit 0 normalizes to 1; missing limit means
  unbounded/unknown end. Different disjoint ranges never count; partial overlap
  reports both ranges and overlap. Requested ranges can overestimate actual
  returned/truncated content, explicitly a blind spot. Failed/missing results
  cannot establish residency. Writes/Edit/MultiEdit/NotebookEdit invalidate the
  target on invocation, conservatively even if unsuccessful; edited_text_file
  attachments also invalidate. Shell/external edits cannot be established.
- `repeat_min_count=2` (`--repeat-min-count`): exact full name plus canonical
  JSON arguments repeated that many times in a context; emit each occurrence
  reaching the threshold with earlier locator. Compaction does not erase the
  history of executed calls. Repeated legitimate polling can be flagged.
- `retry_window=5` (`--retry-window`): an error result followed by a same-tool
  call within five subsequent tool calls in the context. `retry_similarity=0.6`
  (`--retry-similarity`): Jaccard of tokens in canonical JSON arguments, or exact
  equality. Includes identical retries. Errors use is_error, structured error /
  nonzero exitCode/exit_code, and anchored Bash Exit code / exit status markers;
  ordinary words like error in source/output do not suffice. Emit one nearest
  matching error per retry; no time window, API errors alone are out of scope.
- `output_bytes=8000` (`--output-bytes`): UTF-8 bytes of string result or compact
  canonical JSON of structured content, strictly above threshold. Report bytes
  and share of all distinct tool-result bytes in the parent session, children
  included. This is output volume, never tokens consumed or marginal waste.
- `unused_config`: explicitly offered skill/MCP server without explicit invocation
  anywhere in that parent session, children included. Loaded/invoked skills count
  as used, not as an inference about their usefulness. Offer locators resolve to
  the inventory record. No numerical threshold. Visibility is partial even with
  inventory evidence; never extrapolate to unlogged installed configuration.

## Files and reporting

CLI `scripts/review.py --root DIR --out DIR [--since YYYY-MM-DD] [--project NAME]`.
Root defaults to ~/.claude/projects; development always overrides it with the frozen root; out defaults to ~/.local/state/agentlog-review.
Project matches exact encoded directory name or exact logged cwd basename.
Since selects parent sessions with any event on/after UTC date; analyze complete
selected parent/child history so filtering does not create artificial rereads.
Refuse output inside input root or a Git repository; replace each output atomically.
Outputs: findings.jsonl (schema_version, category, session_id, project, context,
locator containing relative corpus file, physical line, uuid/tool_use_id,
related locators and category-specific details); metrics.json (coverage,
diagnostics, thresholds, usage, config visibility, elapsed wall time); report.md
(fleet counts, fixed category summaries and the configuration table, as defined
in v1.3 below). No raw result/prompt text is exported. Paths/config names can
still be private; detection itself is never truncated.

## Rejected alternatives and limitations

v1 rejected packages/database: per-file streaming JSON decoding and compact retained
semantic events suffice. No last-snapshot-only messages (drops tool blocks),
no usage-per-row (double counts), no grep-based MCP use (counts inventories),
no installed-set audit (not log evidence), no threshold tuning to manufacture
union coverage. No cross-tool semantic identity, inferred Bash file reads,
output consumption/usefulness, shortest verified path, or marginal wasted tokens.
No reliable branch residency beyond explicit context/compaction markers; requested
Read bounds and unlogged mutations limit residency claims. Codex adapter deferred.

## Validation and evaluation

Synthetic unittest fixtures cover all eight mandatory rules plus invalid JSON,
error/similarity boundaries, CLI filters, output safety, report escaping and
locator resolution. Snapshot evaluation writes only external state. Audit every
primary and related locator against its exact physical record. Compare distinct
real-session category sets to pooled findings, including explicit aggregate
session references; null config aggregates are not real sessions. Save miss
counts by native type and inspect missed sessions against parsed events to
separate definition/threshold differences from parser omissions. Acceptance and
farm receipts run after the final commit; receipts are never committed.

## Lane 2 review corrections (2026-10-05)

Offset 0 is accepted as the start of the file, preserving the requested limit
and unbounded-end convention. The lane contract specifies line-1 normalization;
this is a detector interpretation, not a claim that a live tool was exercised.
A count-only sweep of frozen `claude-projects-20261005` found 3,915 Read calls,
2,977 with no offset and 51 with offset 1, but zero numeric-offset-0 calls.
The snapshot therefore supplies the tool_use/input and tool_result shapes,
not direct evidence for zero-offset runtime semantics. Of 3,028 paired results
for omitted/one offsets, 1,948 expose numbered text beginning at line 1 with a
tab separator (2,098 string results and 930 structured/list results). Synthetic fixtures use
those shapes with invented numbered content and test both residency and later
reread candidacy, bounded/unbounded ranges, disjoint ranges and negative offsets.
No log content enters Git; count-only evidence is in the external evaluation dir.

Keep independent context residency and document the cross-context mutation gap
as a known false positive (consistent with d-ah-20261005-153834). A child's
Write/Edit, including an inline sidechain mutation, does not invalidate a
parent's successful Read; a legitimate parent reload can therefore be flagged.
The owner's policy accepts false positives to reduce false negatives. Joining
child files to returning Agent/Task calls and imposing cross-file ordering would
need evidence beyond the parser's preserved physical per-file order and parent
identity, especially with concurrent/background children. We do not infer that
join to suppress candidates. A synthetic parent Read → Agent return → Read with
a child Write/Edit preserves the candidate regardless of transcript enumeration
order; SKILL.md, definitions and the generated report disclose the limitation.

Evaluation compares real parent-session sets, not gold-label recall
(d-ah-20261005-153835). The lane-1 count-only miss diagnostics attribute the
misses to definition differences, not parser misses:

- reread: 22 missed sessions; 10 different ranges, 2 ranges plus resets,
  3 edit/compaction resets and 7 with no successful repeated Read in one context
  (overwrite/cross-context/missing-result scope).
- repeat_call: all 44 missed sessions have no identical full-name/canonical-JSON
  call repeat in one context; native loop fingerprints and turn labels are broader.
- retry_loop: all 91 missed sessions lack a pair satisfying both the five-call
  window and 0.6 similarity; 50 have no error result and 54 no later same-tool
  pair (these counts overlap). API errors, broad loop shapes and corrections
  without a qualifying tool retry are outside this definition.
- oversized_output: all 8 missed sessions have results at or below 8,000 bytes;
  native output-filter savings opportunities do not require that byte threshold.
- unused_config: zero pooled sessions, with 6 unattributed configuration rows.
  Session coverage is unmeasurable: there is no session denominator to compare.
  The 97 detected sessions establish detection volume only. evaluate.py now
  emits coverage_status/coverage_reason plus a plain-language evaluation.md;
  the review report also explains the unmeasurable empty-denominator case.

The before/after evaluation below uses the same frozen snapshot, default policy,
162 parent sessions and 313 files. Outputs stay under
`~/.local/state/agentlog-review/agentlog-review-1/` (before) and
`~/.local/state/agentlog-review/agentlog-review-2/` (after). The pooled input is
`~/.local/state/agentlog-bench/_aggregate/pooled.jsonl`.

| Category | Lane 1 findings | Lane 2 findings | Lane 1 matched/pooled sessions | Lane 2 matched/pooled sessions |
| --- | ---: | ---: | --- | --- |
| reread | 368 | 368 | 67/89 | 67/89 |
| repeat_call | 841 | 841 | 34/78 | 34/78 |
| retry_loop | 872 | 872 | 53/144 | 53/144 |
| oversized_output | 3926 | 3926 | 138/146 | 138/146 |
| unused_config | 2879 | 2879 | unmeasurable: no pooled sessions | unmeasurable: no pooled sessions |

No finding-count or session-coverage change is expected without offset-0 calls
in this snapshot. Both runs have zero parse errors and zero locator breakage;
every primary/related physical locator is audited (15,765 pointers per run).

## v1.1 lane 3: page identity, SQLite and bounded summaries (2026-10-05)

This section supersedes v1's no-database choice and every-session reporting.
Detection remains deterministic, standard-library-only, with no model calls.
Decision units belong to the owner after integration; this lane owns this design
and the skill only.

1. Read identity uses requested lines or PDF pages, never conflating those bases.
   Parse positive inclusive ranges and comma lists into disjoint union intervals;
   count intersecting pages once. Invalid page values have canonical JSON identity
   only; identical invalid values may repeat with unknown overlap, never merge
   with valid page intervals or other invalid values. Writes/compaction still
   invalidate residency within a context. An omitted pages argument is a line
   request, not an inferred all-pages PDF request.
2. SQLite schema version 1 is rebuilt into `agentlog.db.tmp`, closed and renamed
   each run. Preserve per-file sessions and context identities, calls/inputs,
   reads, offers/use and findings. Add results separately: multiple distinct
   results and unpaired outputs must not disappear through a one-call join.
   The call byte total sums paired results; results retains per-result kind.
   Findings keep complete row JSON and related pointers, plus a nullable call FK;
   configuration findings have no call. First/last timestamps are per-file
   observed extrema. A missing main file leaves a nested parent FK null.
3. The database contains private tool inputs. Refuse output within any Git tree
   (including this repository's worktrees) or input root, after path resolution;
   keep the existing executable `safe_output` guard. No warning-only alternative.
   Parsed prompts/result bodies, message usage and mutation events are not copied
   into SQLite: tool inputs, result sizes/errors, read bounds, findings and
   locators supply query evidence; metrics.json supplies usage and diagnostics.
4. Index context/ordinal, locators, session groups, read paths, offer names and
   category/project/session/call joins. Document `fleet_configuration`,
   `output_by_project`, `rereads_by_file` views and candidate-specific queries.
   Offer/use union is by project/parent session across children; unoffered use
   counts too. Fleet never-used means offered somewhere and used nowhere in the
   selected scope, not an installed-skill claim.
5. Report examples and counts come from SQLite; v1.3 below defines the current
   selection policy. Complete rows stay in the db and JSONL.
6. Target a 512 KiB maximum UTF-8 summary; a whole-line byte budget
   with a final evidence pointer enforces the ceiling even for large names,
   locators or inventories. A ceiling-truncated configuration table is complete
   in the database view. Outputs are individually atomic, not a set transaction.
7. Keep the permissive named detection default `output_bytes=8000`, overridden
   by `--output-bytes`; output_kind remains observed metadata.
8. Datasette is an optional local viewer; sqlite3 CLI or Python sqlite3 suffices.

### Frozen-snapshot measurements

The supplied snapshot has 162 main + 151 nested files (313 total), not the
owner's separate live run's 220 + 169. No live projects were read. The same
snapshot baseline used v1 at this lane's base, default policy, with zero parse
errors: reread 368, repeat_call 841, retry_loop 872, oversized_output 3926,
unused_config 2879. Page identity changes reread to 333 (-35); all other category
counts remain unchanged. There are 62 page-bearing Read calls.

Across 51,535 distinct results: p50=684, p75=2364, p90=6168, p95=12120,
p99=269617 UTF-8/canonical-JSON bytes (sorted lower-order percentile).
Above 8,000 bytes: 3,926; above 32,768: 1,141; above 65,536: 883;
above 131,072: 791. By observed kind, media has 936 results (933 above 8,000;
921 above 32,768), text/other has 50,536 (2,993 above 8,000; only 220 above
32,768), and PDF without observed media has 63 (none above either floor).
These historical distributions measure encoding bytes, not waste.

The final default run took 24.87 seconds, with zero parse errors. Database:
124,436,480 bytes; report: 855 lines / 281,935 bytes, 10 per-session sections,
no ceiling truncation. SQLite integrity_check is ok; foreign_key_check has zero
violations. It retains 51,537 calls and 8,851 findings. Evaluation artifacts and
count-only distribution evidence are under external local state, never Git.

## v1.2 lane 4: returned coverage and grouped summaries (2026-10-05)

This section supersedes requested-line residency and ungrouped human rankings
above. The owner supplied the two systematic problems; no live log was inspected.
Decision units remain owner work after integration; this lane owns only the skill
and this design. Executable behavior resides in parser.py, detectors.py,
database.py and review.py, with synthetic regressions in test_v12.py.

- Derive disjoint inclusive covered line intervals at parse time from numbered
  string/text-block results (tab or arrow separator), or an explicit shown /
  returned-lines notice. Detectors credit these intervals, so continuation past a
  truncated no-limit output is paging. Keep requested interval arrays separately
  in reads; start/end stay requested compatibility columns. Unnumbered, failed
  and absent results retain marked requested fallback; failed/absent results do
  not establish residency. No returned body enters SQLite.
- Schema version 2 rebuilds the store and adds requested_ranges_json,
  covered_ranges_json, coverage_basis and grouped_calls. Group per category,
  context, full tool name and canonical input JSON. Repeat counts include initial
  calls; retry counts include qualifying retries. first/last locator JSON and
  finding_count distinguish grouped evidence from per-occurrence findings, which
  remain complete and retain JSON schema version 1. A short signature digest is
  presentation only, never grouping identity.
- Retain PDF-without-pages versus explicit-pages separation as an explicit known
  blind spot: no evidence establishes full-page residency for the omitted form.
- Close and remove agentlog.db.tmp in finally, including construction exceptions;
  retain the previous published database on pre-replacement failure. Individually
  atomic output files are still not a single transaction.

### Frozen comparison

Both runs use only claude-projects-20261005, default policies, 162 main + 151
nested files and zero parse errors. External output directories are
~/.local/state/agentlog-review/agentlog-review-4-before/ and
~/.local/state/agentlog-review/agentlog-review-4-after/; no log content is committed.

| Category | Before | After |
| --- | ---: | ---: |
| reread | 333 | 274 |
| repeat_call | 841 | 841 |
| retry_loop | 872 | 872 |
| oversized_output | 3926 | 3926 |
| unused_config | 2879 | 2879 |

The top ten repeat examples previously represented one session and one signature;
now they represent six sessions and eight distinct tool/input signatures (ten
context groups). The after top ten rereads all have bounded observed previous
coverage: genuine overlaps remain, including a 1-699 read followed by 232-263,
and 700-1299 followed by 700-729. The no-limit-read/continuation-only pattern is
absent. Snapshot Read coverage uses numbered results for 2,830 calls; 983 are
unnumbered fallback, 41 errors, and 61 requested page identities. These are
coverage bases, not claims of useful output or wasted tokens.

Tests cover invented 1-699 / 700-1299 / 1300-1929 paging plus genuine rereading,
structured text and arrow prefixes, explicit notices and error fallback, sparse
numbered coverage, context isolation, first/last locators and grouping counts,
bounded inventories,
and injected render/construction failures without private temporary residue.

The baseline top ten rereads were all continuations beyond the preceding
numbered output's last line; the after top ten have zero unbounded previous
ranges. Physical locator audits pass with zero breakage: 15,695 pointers before,
15,577 after. Both SQLite integrity checks are ok and foreign-key violations are
zero. Report size changed from 281,935 bytes / 855 lines to 284,420 bytes / 706
lines (below the 524,288-byte ceiling); run wall times were 27.30 and 32.14 seconds.
Remaining limits include requested-bound fallback on 983 unnumbered Read results,
requested PDF coverage, per-context mutations only, and first-successful-result
residency when a call has multiple distinct results. These are candidates, not
measured waste; the report's counts still include all per-occurrence rows.


## v1.3 lane 5: hook-backed waits and fixed category summaries (2026-10-06)

Exactly two changes follow the owner's design review. This section supersedes
historical report-selection policy above; frozen measurements remain history.

- Import the deployed idle_wait_guard.py by resolved path at analysis time,
  with an override flag and path/hash provenance. Its guarded main makes import
  inert. Missing file/function disables only wait_poll and produces one header
  line. Reuse sleep helpers rather than duplicating deny logic.
- Group deniable Bash calls in the same file/context when no more than two
  other calls intervene; compaction splits. Preserve every covered locator,
  cycles, literal sleep sum, rule names and available first-to-last call span.
  Findings use existing JSON and SQLite columns; no schema version change.
- Render five independent top-three sections: wait seconds/cycles, retry/error
  count, repeated occurrence count, reread count per file/context/session, result
  bytes. Keep grouped_calls, fleet totals, configuration table and output_kind.
  Remove session rankings/sections, per-session quotas, separate output-kind
  rankings and report-only detection policy. --report-limit controls only the
  existing configuration table. REPORT_MAX_BYTES remains a safety ceiling.
- definitions.md is the semantic contract; SKILL.md keeps task choices and
  reference pointers. Synthetic tests cover hook imports, missing classifiers,
  background/work exemptions, grouping boundaries, durations, provenance,
  fixed list sizes and natural metric order. Snapshot outputs remain external.


### v1.3 frozen-snapshot measurements

Default run against claude-projects-20261005 (162 main + 151 nested files):
zero parse errors; report 13,338 UTF-8 bytes / 72 lines (owner's v1.2 live
comparison: 253 KB / 706 lines). wait_poll yields 36 episodes covering all 301
hook-deniable calls among 43,682 Bash calls, exactly matching a fresh direct-hook
sweep. Rule counts: rule-1 idle-sleep 272, rule-2 foreground-peek 20,
rule-3 foreground-loop 9. The leading episode has 133 cycles and 159,813 literal
idle seconds, rule-1 idle-sleep. No raw commands or log bodies enter this tree.

Classifier SHA-256: a07aecc1f31dae2db483ab910195149619b9d46ebe9f4ff9b370a5d9dcde96c7.
All 301 covered physical locators are unique, with zero missing/extra compared
to direct classification of stored calls. Each category section contains three
items. SQLite integrity_check is ok and foreign_key_check has no violations.
Other category counts remain reread 274, repeat_call 841, retry_loop 872,
oversized_output 3926, unused_config 2879. Evidence stays under
~/.local/state/agentlog-review/v13-snapshot/.


### v1.3 blocking-review corrections

Import catches any Exception and disables only wait_poll, with the exception
class in the one-line provenance notice. Each find_violation call also catches
Exception independently: the command stays unclassified, classifier_errors
increments in metrics.json and the report header, and later calls continue.
Synthetic RuntimeError/NameError import fixtures verify successful CLI exit and
continued repeat detection; a per-command RuntimeError fixture verifies error
counts, preserved valid locators and continued classification.

Episode durations now separate foreground_idle_seconds (the ranking key, then
cycles) from background_timer_seconds (shown separately, never ranked). Both
sum accepted literal sleeps once per call; neither measures elapsed agent idle
time. A mixed foreground/background fixture with a 3599-second background timer
verifies split accounting and that a shorter foreground-only episode ranks above
it. The earlier frozen measurement's literal-idle sum above is historical and
includes background timers; rerun measurements and acceptance receipts are
reported externally after the correction commit.
