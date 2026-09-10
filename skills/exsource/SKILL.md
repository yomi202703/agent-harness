---
name: exsource
description: >-
  Sweep 15 external sources (arxiv/vendor docs, reddit, X, and bilibili with chase partners, an API probe on any site the owner narrows to, GitHub code, YouTube, itch.io, five Chinese sites, the general web, Hugging Face, and the owner's own shelf) for one question by driving grok CLI workers from the main session, grade every document A/B/C, and after each wave explain only the wave's new documents to the owner in ranked order before the owner narrows the next wave. Adopted documents accumulate in one cross-genre shelf repo. Fires on "exsource", "調べて", "ソースを洗って", or any ask to find who shipped what on a topic across many sources. Not a fact checker or a verification panel (that is seats), not an unattended research loop, not a router to other skills.
---

# exsource

Drive grok CLI workers from this main session across the source table, grade every document A/B/C, and keep adopted documents in one shelf. You call the scripts; the scripts call grok.

## Invariants

- Pin every grok worker at `-m grok-4.6 --effort high --output-format json --disallowed-tools Agent`. Do not inherit the host default, do not pass `--json-schema` to a tooled worker, and do not pass `--permission-mode`.
- Containment is the bind's `--tools` list plus each row's `deny` rules. One unknown `--tools` token voids the whole allow-list (canary 22); a missing `--tools` flag is canary 32. Depth 0 is `--disallowed-tools Agent`.
- `reference/sources.json` is the table. Read a row before you render or dispatch it. Invent no route, API, auth path, or source that is not in the table.
- Bind is `send-shape.bind` when that field is set, otherwise the row's `bind`. web, shell, and x go to grok; local runs `scripts/shelf.py search` and does not call grok; mixed is a send-shape override only.
- Partner rows are not dispatched on their own. Every active source has a `chase` partner (`web-chase` is the shared one; reddit, X, and bilibili keep a dedicated partner) and sends `needs-chase` pointers to that partner; `api-probe` consumes pointer domains. Stub rows are skip-reason only: `brief.py` and `dispatch.py` exit 3 `STUB`.
- A video or post is a pointer: the skill adopts the primary artefact it names (repository, model, paper, official docs, talk material); an unchased pointer stays C.
- Codex substitute is `--substitute-runtime codex` on an effective bind of shell only. web, x, and mixed refuse it with exit 4 `NO-SUBSTITUTE-ROUTE`. local ignores the flag and still runs `shelf.py search`.
- Strip the worker environment: copy `os.environ`, set every `GROK_{CLAUDE,CURSOR}_{SKILLS,RULES,AGENTS,MCPS,HOOKS}_ENABLED` to `false`, and point `HOME` at a temp dir that only symlinks `~/.grok`. Close stdin. Credentials pass through from the caller's shell env (the owner keeps API keys in the global env); when neither `GH_TOKEN` nor `GITHUB_TOKEN` is set, `dispatch.py` fills `GH_TOKEN` from `gh auth token` because the isolated `HOME` hides the gh keyring. The brief lists credential env var names (`*_API_KEY`, `*_TOKEN`), never values.
- A hole stays a hole. Do not retry, and do not rewrite a failed dispatch as an empty `docs` list. Empty `docs` is a real answer only when `ok` is true.
- Grade A/B/C by the row's ceiling and raise. Adopt A/B into `~/Projects/exsource-shelf`. C stays on the ranking. Drop a document in `rejects.json` with a reason instead of deleting a shelf row.
- Withhold other classes' results, ranking, any technique list to confirm, and the owner's hunch. Depth 0. The question shape is who is the master in this class for this topic and what did they actually ship.
- English in SKILL.md, scripts, tests, templates, and registry comments, except `templates/explain.md`, `templates/qa.md`, and `templates/study.md` whose headings stay Japanese because they are copied into owner-facing output. Match the owner in speech.

## Read the source table

Open `reference/sources.json` (array of 23 rows) and `reference/output-contract.json` (the payload schema workers return in `text`). For a row, take:

- `id`, `status` (`active` / `stub` / `partner`), `bind` (`web` / `shell` / `x` / `local` / null)
- `date`: on active/partner rows `{operator, result-field, note}`; on stub rows `null`. `operator` is a query-side template rendered with `{since}` (YYYY-MM-DD), `{since_compact}` (YYYYMMDD), `{since_unix}` (seconds at 00:00:00Z), `{since_arxiv}` (`{since_compact}0000`), `{today}`, `{today_arxiv}` (YYYYMMDD2359), `{now_unix}`, `{days}` (integer days from since to today, at least 1), `{csdn_tm}` (1/7/30/0), `{juejin_search_type}` (1/2/3/0). `result-field` names the hit field that carries the publish date, or null. `note` is one line of grounding. `operator` null means no query-side filter; apply the window after fetch.
- `route`, `ceiling`, `raise`, `wayback`, `do-not-invent`, `failure-modes`, `deny`
- `canary` (integer on every web/shell/x active or partner row; null on local and stub). 22 means the allow-list was voided; 32 means `--tools` never reached the CLI. A smaller count than `canary` is `canary-degraded`, still `ok`. The x bind's allow-list is voided by design, so community-x's canary is grok's whole CLI inventory plus nothing and drifts upward when grok ships a new tool. A count one or two above the expected value on that row is re-derived from the dispatch's `tools_list`, not read as a containment failure.
- `send-shape`: `template` and `langs` go into the brief. `variant` `fleet-brief` is the starting send. `bind` / `cwd` / `canary` / `decided-by` / `reason` stay null until a later revision writes an override. Partner `send-shape.variant` is `fixed` and stays fixed. Stub `send-shape` is null.
- `chase` on a source names its partner: after that worker returns `needs-chase` pointers, dispatch the partner with `--pointers`. The merged doc keeps `origin-key` (the pointer's document key, e.g. `x:123`) and `origin-class` (the pointer's source id). `pointer-only` true (video classes) treats every document as a pointer; an unreplaced pointer-only document stays C and carries `pointer-only: true`.
- `skip-reason` on a stub is the text to copy into the run's skip log. Invent no method for a stub.

web `--tools` is `web_search,web_fetch,read_file,grep,list_dir`. shell is `read_file,grep,list_dir,run_terminal_cmd`. x is `x_search` (the worker may call `x_semantic_search` / `x_keyword_search` inside; do not name those in `--tools`). local does not take `--tools`.

Default `deny` is `Bash(rm *)`, `Bash(git push *)`, `Bash(git commit *)`, `Bash(mv *)`, `Write`, `Edit`. `code-github` also denies `Bash(gh api -X DELETE *)`.

## Render a brief

```bash
S=~/.claude/skills/exsource/scripts
python3 $S/brief.py render --source <id> --question <text> [--focus <text>] [--queries <file>] [--pointers <file>] [--since YYYY-MM-DD] --out <file>
```

`templates/brief.md` holds the slots. `brief.py` fills them from the row plus `--question` / `--focus` / `--queries` / `--pointers` / `--since`. `{{queries}}` is `send-shape.template` first, then each `{text, lang}` from `--queries`. `{{langs}}` is `send-shape.langs`, or `en` when that array is empty. `{{date_window}}` is the `## Date window` section: `none. Fill published on every document anyway (ISO date or null).` when `--since` is omitted; when set, `since {since}:` plus the row's `date.operator` with placeholders substituted (or `no query-side operator on this source; apply the window on <result-field or the page date> after fetch` when operator is null), then the row's `result-field` and `note`, then `Return no document whose publish date is before {since}; reject it with reason "before since <date>". When the source gives no machine-readable date, set published to null and say so in why.` `{{output_contract}}` is `reference/output-contract.json`, once, at the end. Partner rows require `--pointers` (exit 2 `POINTERS-REQUIRED` without it). Stub rows exit 3 `STUB`. `--out /dev/null` skips the write. Invalid `--since` exits 2 `SINCE-INVALID <text>`.

Queries file shape: `{"queries": [{"text": "...", "lang": "en"}]}`. Pointers file shape: `[{"url": "...", "from-post": "...", "why": "..."}]` (`from-post` is null for api-probe).

## Dispatch one worker

```bash
python3 $S/dispatch.py --source <id> --brief <file> --out <file> \
  [--cwd <scratch>] [--shelf <dir>] [--classes <csv>] [--genre <csv>] \
  [--inspect-out <file>] [--substitute-runtime codex] [--timeout 1800] \
  [--question <text>]
```

Scratch cwd defaults to `~/.local/state/exsource/scratch/<source>-<UTC YYYYMMDDTHHMMSS>/` and is created empty (except under `EXSOURCE_SHOW_DISPATCH=1`, which prints the path and does not create it). A cwd containing the literal `<shelf>` is rewritten from `--shelf`. `--shelf` is required for local bind and for a cwd that contains `<shelf>` (exit 2 `SHELF-REQUIRED`). `--classes` and `--question` are required for local bind (exit 2 `CLASSES-REQUIRED` / `QUESTION-REQUIRED`). `--genre` is forwarded to `shelf.py search` on local bind only.

Argument inspection order, before any model call: STUB (exit 3) then NO-SUBSTITUTE-ROUTE (exit 4) then SHELF-REQUIRED then CLASSES-REQUIRED then QUESTION-REQUIRED (the last three are exit 2; stop at the first missing one).

`--out` is `{source, runtime, argv, started, seconds, exit, ok, hole, canary-filled, canary-degraded, payload, envelope}`. `runtime` is `grok`, `codex`, or `local`. `canary-filled` is `tools_count` only when the expected canary was null; write that integer back onto the same origin (`send-shape.canary` if `send-shape.bind` is set, else the row's `canary`) and clear `canary-note`. `canary-degraded` is a smaller-than-expected `tools_count` with `ok` true; do not skip the source.

Failure order (`ok` false, `hole` set, no retry): missing binary; timeout (`hole: "timeout <n>s"`, `seconds` equals the timeout); nonzero exit (stderr first 200 characters); stdout is not JSON; envelope `error`; no balanced JSON object in `text`; missing required keys; `tools_count` greater than the expected canary, or 22, or 32 (`hole: "canary <n> != expected <m>"`, payload kept). Required payload keys are `source, question, sent, docs, rejected, skip-reason, tools_count, tools_list`. Every doc includes `api` (null except api-probe) and `published` (ISO date or null).

Offline:

```bash
EXSOURCE_SHOW_DISPATCH=1 python3 $S/dispatch.py --source community-x --brief /dev/null --out /dev/null
EXSOURCE_FAKE_ENVELOPE=<dir> python3 $S/dispatch.py --source <id> --brief /dev/null --out <file>
```

Show mode prints exactly three lines (`argv:`, `env:`, `prompt-bytes:`) and does not call the model. Fake mode reads `<dir>/<source>.json` as grok stdout, skips canary checks, and sets `argv` to `["fake", "<file>"]`. `--inspect-out` under fake writes `{"fake": true}` and does not call `grok inspect`.

`--inspect-out <file>` otherwise runs `cd <scratch> && grok inspect --json` into that file before the model call.

hf clone, when a worker needs it, is `python3 ~/Projects/trawl/trawl.py clone hf:<org>/<model> --vault <isolated cwd>`. If that file is missing, `GIT_LFS_SKIP_SMUDGE=1 git -c filter.lfs.smudge= -c filter.lfs.process= -c filter.lfs.required=false clone --depth 1 https://huggingface.co/<org>/<model> <dest>`.

## Read a hole

Open the dispatch `--out` file. `ok` false plus a non-null `hole` means the worker did not land. Report the hole by source id and the hole string. Do not fill `docs` from a hole, and do not treat a hole as swept-empty. Swept-empty is `ok` true with zero A/B docs.

Codex fallback is a recorded fallback: `runtime` is `codex` on that row. web / x / mixed have no substitute route; write skip-reason `grok exhausted; no substitute route for <bind>` instead of forcing codex.

## Gate

```bash
python3 $S/gate.py check <name> --shelf <dir> --run <run-id>
python3 $S/gate.py all --shelf <dir> --run <run-id>
```

Checks: `class_coverage`, `skip_log_complete`, `adopt_min`, `sources_fetchable`, `shelf_split`, `smoke_isolated`, `wave_records`, `rejects_reasoned`, `ranking_consistent`, `stop_recorded`, `rows_explained`, `study_present`, `published_in_window`. Each prints `PASS|BLOCK|REQUIRES_DECISION <name> <detail>`. `published_in_window` reports whether adopted rows honour the run's `since` window: PASS when `since` is none or every row is dated on or after it, REQUIRES_DECISION when some rows are undated, BLOCK when a row is dated before `since`. `all` ends with `GATE PASS` or `GATE BLOCK n=<count>`, with ` decisions=<count>` appended when any check printed REQUIRES_DECISION; a decision never blocks, it names what the owner should look at. `sources_fetchable` probes each row's source URL once per run (cached in `runs/<run-id>/gate-probe.json` for 7 days so the count is stable), counts a URL whose Wayback copy sits in the same row as fetchable without a probe, reports hosts that refuse this client (403, 429, 5xx, timeout) as REQUIRES_DECISION with the hosts named, and blocks only on pages that are gone (404/410, DNS or connection failure). `stop_recorded` accepts `by` of `owner`, `planner`, or `skill`. Wave stores `class` as an `active` or `partner` source id; a worker-written class that is not one of those is stored as `worker-class` instead. Shelf search sets `match` to `word-only` when there are no genre hits (otherwise `genre`); `run.py wave` copies that onto the keyed doc as `seen-in-shelf-word-only: true`. `class_coverage` counts a chased document for its `origin-class` as well as its class. `rows_explained` demands a `[<run-id> wave NN]` section on a seen-in-shelf row only for documents whose ranking status is `adopted`; a wave the owner declined to adopt owes nothing, and a word-only hit is never adopted so it needs no full section.

The run directory lives at `<shelf>/runs/<run-id>/` with run-id `r-YYYYMMDD-<slug>`. Drive it with `scripts/run.py`. `scripts/canon.py key <url>` is the document key: unwrap a Wayback URL (`web.archive.org/web/<timestamp>[id_|im_]*/<original>`, http or https, original with or without a scheme, nested Wayback included) to the original, then drop scheme, `www.`, `utm_*`, `fbclid`, fragment, and a trailing slash; fold arxiv / github (`blob/<ref>` and `raw.githubusercontent.com` to the same path) / youtube / bilibili / X / huggingface into `arxiv:` `gh:` `yt:` `bili:` `x:` `hf:` keys. `project_key` reduces `gh:owner/repo[/...]` to `gh:owner/repo`, `hf:org/name[/...]` to `hf:org/name`, `arxiv:<id>v<n>` to `arxiv:<id>`. seen-in-shelf matches the document key, then its project key, then fingerprints; two documents in one wave that share a project key stay separate and the later one carries `same-project`.

## Run a search

```bash
python3 $S/run.py new --shelf ~/Projects/exsource-shelf --question <text> --target <slug> --genre <csv> [--classes <csv>] [--since YYYY-MM-DD]
```

`new` writes the run dir, `question.json` (the `--question` text verbatim; `--classes` default is every active source id; `since` is the `--since` string or `null` when the flag was not given), wave `00/queries.json` (same `since`), and empty `rejects.json` / `skips.json` / `ranking.json`. `--since` that is not a calendar date exits 2 `SINCE-INVALID <text>`. Then for each wave:

1. From wave 01 on, write `{wave, shared, per-class, focus}` (no `site` or `probe-sites` or `since` keys) and place it with `run.py queries --wave NN --file <json>`. `queries` copies `site` and `probe-sites` from the previous wave's `next.json` (wave 01 reads `00/next.json`, whose `site` is always null and `probe-sites` always `[]`) and copies `since` from `question.json` (a missing key behaves as `since: null`). A file that already contains `site` or `probe-sites` exits 2 `SITE-FROM-NEXT`. A file that already contains `since` exits 2 `SINCE-FROM-QUESTION`.
2. `run.py wave --run <id>` reads `waves/NN/queries.json` (exit 2 `QUERIES-MISSING waves/NN/queries.json` if absent). Wave 00 dispatches shelf only; wave 01 dispatches every active source unless `--classes` from `new` narrows it first or `next.json` already narrowed. It prefixes `site:<domain> ` onto `web-general` query texts only, renders each brief (passing the wave's `since` as `brief.py --since` when it is not null), dispatches with `--cwd waves/NN/dispatch/scratch/<source>/`, writes `inspect.json` on the first grok-bind dispatch of the run (fake envelope writes `{"fake": true}`), chases `needs-chase` pointers through each dispatched source's `chase` partner (a shared `web-chase` names files per source: `web-chase.<source-id>.pointers.json`, `web-chase.<source-id>.brief.md`, `web-chase.<source-id>.json`, scratch `scratch/web-chase.<source-id>`; a dedicated partner keeps its current file names; a `needs-chase` document whose `terminal-url` is null, empty, or whose key equals its own url is not chased and writes `no-terminal: <url>` on `skips.json`; a `pointer-only` source treats every document as `needs-chase` and an unreplaced pointer-only document stays C with `pointer-only: true`), and probes `api-probe` on a `site` or `probe-sites` domain the first wave that domain appears. Then it writes `new.json` (canon keys, `published`, project-level `seen-in-shelf`, `same-project`, `origin-key`, `counts`; rank empty), `richness.json`, and `skips.json` rows for every active/stub source not dispatched plus every `ok: false` dispatch (`stub`, `wave-0-shelf-only`, `owner-narrowed-out`, `not-in-question-classes` (the `--classes` narrowing from `new`), `grok exhausted; no substitute route for <bind>`, `hole: <text>`). After keying, a parseable `published` earlier than `since` is dropped from `new.json` into `dropped-before-since.json` as `[{key, class, published, since}]`; `counts.before-since` is that count and `counts.undated` is the number of remaining docs whose `published` is null or unparseable. A null `published` is never dropped by the window. Unparseable `published` prints `PUBLISHED-UNPARSEABLE <class> <key> <text>` on stderr and counts as undated. Partner rows stay off `skips.json`, except a chase dispatch that was a hole, which writes `hole: <text>` under the partner id (that row is the record of the hole); a hole on the shared chase writes that row under class `web-chase` with reason `hole: <text> (for <source-id>)`. A wave with `counts.new == 0` writes `explain.md` itself; two consecutive zero-new waves also write `stop.json` `by: skill`.
3. When the wave has new documents, read `new.json`, choose order (grade A then B then C, then relevance, then class diversity so the same class does not sit in a row), and `run.py rank --wave NN --order <file>`, where `--order` is a file path whose content is a JSON array of document keys. `rank` fills `new.json` ranks, updates `ranking.json`, and writes `explain.md` from `templates/explain.md`; fill each `claim:` line and the commentary. `explain.md` and `ranking.json` are the machine record, never the owner-facing artefact. What the owner sees is `waves/NN/study.<lang>.md`: `rank` writes that skeleton from `templates/study.md` (`<lang>` from `detect_lang` on `question.json`) starting at wave 01 (wave 00 is the shelf-only wave, explained in explain.md); you fill the placeholders (`{{criteria}}`, `{{shipped}}`, `{{numbers}}`, `{{proposal}}`, SNS `{{disposition}}`, `{{off_axis}}`, and Q1-Q4), and `rank --restudy` overwrites an existing file (otherwise `rank` prints `STUDY-EXISTS <path>` on stderr and leaves it). `study_present` gates that the file exists, has a `## 節` project section, and has 1-4 filled questions. The guide is in the owner's language: a preamble that says what was searched and states the keep/drop criteria in plain words, one section per project (fold every document that describes the same repo, model or paper into that project's section, with the document count and grades in the heading, what it ships, its numbers, and your proposal: keep, drop or hold), a fixed section for SNS hits (every `community-*` document with its disposition; drop only link-only reposts, keep posts and threads that carry numbers or first-hand use as B), a section for documents outside the question's axis, and at most four questions at the end, each phrased so that the owner's answer decides drops, a narrow or a stop. Ask the questions in chat one at a time and wait for each answer; record every answer verbatim with `run.py qa --note --said --question Qn` (one call per answer, which tags the qa.md block `[Qn]`) before acting on it. Do not reread earlier waves; the trailing `## 順位が動いた既出` line in `explain.md` is enough. A zero-new wave already has `explain.md` from `wave`: report that and skip `rank` and the study guide. A wave whose new documents are all word-only shelf hits gets no study guide (`rank` prints `STUDY-NONE`); the gate does not require one. Drop the wave's word-only hits with `qa --drop-word-only`, then close the wave like any other wave, with `--continue`, `--narrow` or `--stop` (one of which writes `next.json` or `stop.json`, which `wave_records` requires).
4. Record the owner's words with `run.py qa` without summarizing them. Flags: `--drop <key> --reason <text>` (reason required), `--drop-word-only` (one reject per `seen-in-shelf-word-only` doc of that wave, reason `word-only, no precedent`, tag `[drop-word-only N]`; exit 2 `NO-WORD-ONLY` when the wave has none; exit 2 `NOT-LIVE` when a word-only doc of the wave is not yet in ranking.json, run `rank` first), `--narrow <classes> --focus <text> [--site <domain>]` (wave 00 exits 2 `NARROW-AT-WAVE-0`; `--site` without `web-general` in the class list exits 2 `SITE-NEEDS-WEB-GENERAL`), `--continue`, `--probe <domain>` (needs an existing `next.json`, else 2 `NEXT-MISSING`), `--candidate-source <key> --api <url>` (entry must be `live`, else 2 `NOT-LIVE`; this does not add a table row), `--note --said <text> [--question Qn] [--batch-explain]` (`--question` without `--said` exits 2 `QUESTION-NEEDS-SAID`; with `--said` the qa.md block is tagged `[Qn]`), `--stop --reason <text> [--by owner|planner]` (default `owner`; writes `[stop by owner]` or `[stop by planner]`). Every recorded block is tagged `[owner]` when `--said` is given, `[planner]` otherwise. `match` / `worker-class` are wave fields, not qa flags: word-only shelf hits are the `--drop-word-only` set, and `worker-class` is the worker's free-text class when it was not a source id. A `[batch-explain]` tag does not collapse `explain.md` to one heading per wave; it only changes how you read the items aloud. On a niche topic, read the wave-01 social sources (X, reddit, bilibili, YouTube) for which site the material actually lives on; if the owner narrows to that site, `qa --narrow` with `web-general` in the class list and `--site <domain>` so the next wave prefixes `site:` on web-general only (reddit and itch.io keep their own `site:`). The next `wave` asks `api-probe` whether that site exposes a public API; you do not hunt for the API yourself. If the owner asks you to look without narrowing, `qa --probe <domain> --said`. If they already know the API the worker missed, `qa --candidate-source <key> --api <url> --said`.
5. After Q&A, if the wave had new documents, `run.py adopt --wave NN`. Adopt writes grade A|B documents that were not dropped as knowledge rows (`<run-id>-<class>-NNN`), copies `origin-key` when the document was chased, copies `published` onto the row (an unparseable value becomes null and prints the same `PUBLISHED-UNPARSEABLE <class> <key> <text>` line on stderr), copies `candidate-api` and adds genre `candidate-source` when that field is set, appends the explain section onto a `seen-in-shelf` hit (except a run-id ending `-dry`, which updates ranking only), tries a transplant clone+`sandbox-exec -n no-network` smoke when a source-url canon key starts with `gh:<owner>/<repo>` or `hf:<org>/<name>` and `master.shipped` is a runnable artifact, then `shelf.py reindex` and commits `rows/` plus `index.md` as `exsource: <run-id> wave NN adopt <n> rows`. No staged diff prints `ADOPT-NOTHING wave NN` and exits 0. Do not call adopt on a zero-new wave.
6. If `next.json` exists, go to the next wave. If `stop.json` is `by: skill`, report and wait. To continue, `qa --wave NN --continue --said` on the stopped wave, place the next `queries.json`, then `run.py wave --force` (force deletes that wave's and the run's `stop.json` and keeps the zero-new count).
7. When the run ends, `python3 $S/gate.py all --shelf <dir> --run <id>` and report the last line, then `git -C <shelf> add runs/<run-id> && git -C <shelf> commit -m 'exsource: <run-id> records'`. Adopt already committed `rows/` and `index.md`.

## Shared shelf

The shelf repo is shared by every session on this machine, and two runs may be live at once. Rules that keep that safe:

- Stage by pathspec only: `git add runs/<run-id>` and, in adopt, `index.md` plus each touched `rows/<id>.json`. Never `git add -A`, `git add rows`, `git clean`, `git stash`, or `git checkout` of paths you did not write. Untracked files that are not yours are another session's live run; do not move, delete, reindex-away or commit them.
- Whole-repo cleanliness is never a check. Verify your own paths: `git -C <shelf> status --porcelain -- runs/<run-id> rows/<run-id>-* index.md` is empty after step 7.
- Every record this skill writes stores paths under the home directory in `~/...` form (`dispatch.py` and `run.py` rewrite them on write; readers expand with `os.path.expanduser`). The shelf's leak-check hook rejects absolute home paths, so a record with one cannot be committed by the session that wrote it.
- Run ids are `r-YYYYMMDD-<slug>`; readers select their own run by id and never by "the newest dir under runs/".

`run.py status --shelf <dir> --run <id>` prints wave count, new-document trajectory, zero-waves, stop state, `since`, and the undated count.

## Shelf helpers

```bash
python3 $S/shelf.py lint --shelf ~/Projects/exsource-shelf
python3 $S/shelf.py search --shelf ~/Projects/exsource-shelf --question <q> --classes <csv> --out <file>
```

One shelf for every genre: `~/Projects/exsource-shelf`. Transplant `smoke.isolated-cwd` expands outside `~/harness` and outside the shelf repo.
