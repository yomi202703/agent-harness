# SQLite evidence store (schema version 1)

`agentlog.db` is private local-state data. It contains full tool inputs, including
possible prompt/source content; do not commit or publish it. Rebuilt on each run,
it describes only the selected complete session histories. `PRAGMA user_version`
and the single-row `schema_version` table both carry 1. All joins have indexes;
foreign keys are enabled while building. SQLite JSON functions are used by views
and report queries (available in supported Python SQLite builds).

| Table | Identity / contents |
| --- | --- |
| sessions | Integer id per physical file; parent session name, project, corpus-relative file, nested flag, parent main-file id when present, first/last timestamp |
| contexts | Parser context key; session file FK, sidechain, logged source session and agent id |
| tool_calls | Integer id; context FK, physical call ordinal within context, full name, canonical input JSON, cwd, summed paired result bytes, any error, output kind, file/line/tool_use_id/uuid/parent_uuid |
| results | One parsed distinct result; nullable call FK (unpaired results retained), context, byte size, error, output kind, locator JSON; raw bodies omitted |
| reads | Call FK; normalized lexical path; lines/pages/opaque_pages/invalid basis; one row per disjoint interval; nullable start/end, original pages JSON |
| offers | One row per project/parent-session/kind/name seen offered or used; offered and used booleans, unioned across parent/children |
| findings | Category, project/parent-session, context FK, nullable call FK (configuration has no call), details and locator JSON, complete findings.jsonl row JSON including related pointers |

`range_basis=lines` uses a null end for an unbounded request. Opaque pages and
invalid line requests have null bounds. `pages_json='null'` is SQL text when no
pages argument is present; range_basis distinguishes that case from explicit
unparseable null pages. Reads includes unsuccessful/missing-result requests;
reread findings require successful residency. Results sums preserve all parsed
distinct results rather than conflating repeated tool IDs across contexts.
A call's output_kind is the last result's kind; use results for mixed-kind bytes.
The store does not persist raw prompts, raw results, usage message bodies or
compaction/edit events; findings retain detector conclusions from those events,
and metrics.json retains usage, visibility and parse diagnostics.

## Views and queries

`fleet_configuration` counts offered/used parent sessions per kind/name; a use
without a recorded offer still counts as used. Never-used is restricted to this
selection and proves nothing about installed configuration or usefulness.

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
