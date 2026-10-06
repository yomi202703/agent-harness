# SQLite evidence store (schema version 2)

`agentlog.db` is private local-state data. It contains full tool inputs, including
possible prompt/source content; do not commit or publish it. A failed run closes
and deletes agentlog.db.tmp in finally, including construction failures. Rebuilt on each run,
it describes only the selected complete session histories. `PRAGMA user_version`
and the single-row `schema_version` table both carry 2. All joins have indexes;
foreign keys are enabled while building. SQLite JSON functions are used by views
and report queries (available in supported Python SQLite builds).

| Table | Identity / contents |
| --- | --- |
| sessions | Integer id per physical file; parent session name, project, corpus-relative file, nested flag, parent main-file id when present, first/last timestamp |
| contexts | Parser context key; session file FK, sidechain, logged source session and agent id |
| tool_calls | Integer id; context FK, physical call ordinal within context, full name, canonical input JSON, cwd, summed paired result bytes, any error, output kind, file/line/tool_use_id/uuid/parent_uuid |
| results | One parsed distinct result; nullable call FK (unpaired results retained), context, byte size, error, output kind, locator JSON; raw bodies omitted |
| reads | Call FK; normalized lexical path; lines/pages/opaque_pages/invalid basis; one row per requested disjoint interval; nullable requested start/end, original pages JSON, requested_ranges_json, covered_ranges_json and coverage_basis |
| offers | One row per project/parent-session/kind/name seen offered or used; offered and used booleans, unioned across parent/children |
| findings | Category, project/parent-session, context FK, nullable call FK, details and locator JSON, complete findings.jsonl row JSON including related pointers |

`range_basis=lines` uses a null end for an unbounded request. Opaque pages and
invalid line requests have null bounds. `pages_json='null'` is SQL text when no
pages argument is present; range_basis distinguishes that case from explicit
unparseable null pages. Both range JSON columns carry complete inclusive interval arrays (or the
canonical opaque pages value / null for invalid identity); start/end remain
requested bounds for compatibility. Covered intervals use parsed numbered output
or an explicit returned-line notice, falling back to requested identity with a
marked coverage_basis. Multi-result numeric coverage retains the union of observed
intervals, while the detector establishes residency once per call. Reads includes
unsuccessful/missing-result requests;
reread findings require successful residency. Results sums preserve all parsed
distinct results rather than conflating repeated tool IDs across contexts.
A call's output_kind is the last result's kind; use results for mixed-kind bytes.
The store does not persist raw prompts, raw results, usage message bodies or
compaction/edit events; findings retain detector conclusions from those events,
and metrics.json retains usage, visibility and parse diagnostics.

## Views and queries

`fleet_configuration` counts offered/used parent sessions per kind/name and
`offered_unused_sessions` counts sessions with offered=1 and used=0; a use
without a recorded offer still counts as used. Never-used is restricted to this
selection and proves nothing about installed configuration or usefulness. This
is informational inventory; unused offers never produce rows in `findings`.
Missing inventories mean cannot-see, as recorded in metrics.json visibility.

```sql
SELECT kind, name, offered_sessions, used_sessions
FROM fleet_configuration WHERE never_used=1 ORDER BY kind,name;

-- All result volume by project and observed kind (not just candidates).
SELECT * FROM output_by_project ORDER BY bytes DESC;

-- Volume specifically above the detection floor used in this run.
SELECT project, sum(json_extract(details_json,'$.bytes')) AS bytes
FROM findings WHERE category='oversized_output' GROUP BY project ORDER BY bytes DESC;

SELECT * FROM rereads_by_file ORDER BY rereads DESC LIMIT 20;

-- Retrieve exact call inputs for a signal candidate; preserve its source locator.
SELECT f.category, t.tool_name, t.input_json, f.locator_json
FROM findings f JOIN tool_calls t ON t.id=f.call
WHERE f.category='reread' ORDER BY f.id LIMIT 20;
```

Open with the sqlite3 CLI or Python sqlite3. Datasette may be used as an optional
local viewer; no viewer is installed or required by the skill.

`grouped_calls` is a view over findings joined to tool_calls. One row per category,
context, tool_name and input_json supplies project, parent session, finding_count,
occurrence_count, first_locator_json and last_locator_json. Canonical input JSON
is exact signature identity; no raw result is stored. Repeat counts include all
matching executed calls and first_locator_json is the initial call; retry counts
and first/last locators include qualifying retry calls only. Each category
preserves independent groups; similar retries with different arguments do not
collapse. Human repeat examples rank by occurrence_count; retry examples rank by
finding_count (qualifying retries after errors). Both lists show at most three
groups fleet-wide; the view itself is uncapped.

```sql
SELECT category,session,context,tool_name,occurrence_count,finding_count,
       first_locator_json,last_locator_json
FROM grouped_calls ORDER BY occurrence_count DESC LIMIT 20;

SELECT t.file,t.line,r.requested_ranges_json,r.covered_ranges_json,r.coverage_basis
FROM reads r JOIN tool_calls t ON t.id=r.call
WHERE r.range_basis='lines' ORDER BY t.id;

SELECT kind,name,offered_unused_sessions FROM fleet_configuration
ORDER BY offered_unused_sessions DESC,kind,name;
```

Schema version 2 is rebuilt rather than migrated; findings/metrics JSON retain
schema_version=1 because their additive fields preserve the existing contract.


v1.3 keeps SQLite schema version 2: wait_poll uses the existing findings table
and complete row_json/details_json columns, with its call FK pointing to the
first deniable call. No migration or new table is needed. Later covered calls
are physical related locators in row_json. Details include cycles,
literal_idle_seconds, first/last locators and timestamps, nullable wall span and
rule names. The classifier's resolved path/hash/status are in metrics.json and
the report header, not duplicated across findings.

```sql
SELECT session, json_extract(details_json,'$.cycles') cycles,
       json_extract(details_json,'$.literal_idle_seconds') idle_seconds,
       json_extract(details_json,'$.rules') rules
FROM findings WHERE category='wait_poll'
ORDER BY idle_seconds DESC, cycles DESC LIMIT 3;

SELECT sum(json_extract(details_json,'$.cycles')) covered_calls
FROM findings WHERE category='wait_poll';
```
