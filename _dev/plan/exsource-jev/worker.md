# Phase 4: how one disposable worker runs

This file is Phase 4's "How it runs" section of `_dev/plan/exsource-jev.md`, lifted out
unchanged. The phase names the eight steps and what each produces; the step bodies — the
exact `jev-browser` argv, the shortlist rule, the `jev-task-doc` text every row appends, the
`VIDEO_URL` regex and the material layout — live here, because a phase carrying them all sits
past grill-plan's 200-line cap (SKILL.md, "Task right-sizing").

`jevworker.py` implements exactly this and nothing else. Where this file and the phase
disagree, the phase is the contract and this is the elaboration.

## The eight steps, verbatim

**How it runs**, per row, for each `{text, lang}` in the wave's queries:
1. Build the start URL: `row["query-url"].format(q=quote_plus(text), since=since or "",
   today=today)`. The query string is composed here, in code, from `queries.json`.
   Nothing is typed (G4).
2. `jev-browser run "<row['jev-task']>" "<start_url>" --no-typing --format markdown
   --max-chars 16000 --max-steps 24 --max-seconds 180 --screenshot
   <material>/<slug>/.pending/list.jpg` under `jevenv.worker_env()`, logged via
   `jevenv.log_call(run_dir, 'jev-browser', argv, exit_code, seconds, ended_at)` — the
   signature Phase 1 declares, whose fourth and fifth parameters are `exit` then `seconds`
   and whose sixth is the instant `wait()` returned, because `log_call` reads no clock of its
   own (**d-ah-20260930-153849**). There is no session
   flag and no window flag at this call or at any other: every worker in this plan runs the
   same anonymous headless browser (G17, G20), so nothing has to be kept consistent between
   a row's list page and its documents, and there is no auth state that can expire
   mid-row. An earlier draft carried both flags and the two failure modes that came with
   them — `no-auth-<source_id>` for a state file the owner had not made yet and
   `auth-expired-<source_id>` for one that had died — and neither exists now: the row that
   needed a session is a `stub` whose leads the owner supplies by hand (G19).
   **A login wall is still a thing a page can show**, and it is handled as content rather
   than as auth: the candidate simply yields nothing, step 3 collects no links from it, and
   the row returns `docs: []` for that query. Visible condition: the markdown payload
   matches `(?i)log ?in|sign ?in|ログイン` and the payload carries no candidate links —
   which is exactly the `login-wall` verdict Phase 2 already measures per row, so a row
   that reaches this state in a run is a row whose measurement has gone stale and the
   alternative below says to re-measure it.
3. Collect candidate URLs from the markdown payload by regex, deduplicate with
   `canon.key`, then **shortlist in code before any jev call**: BM25 over the list page's
   own lines, scoring each candidate's anchor text and surrounding line against the
   query's tokens, keeping `row["candidates"]` of them. Each survivor is kept as
   `{"url": <the canon-keyed url>, "anchor": <its anchor text>}`: the anchor is already in
   hand here, it is scored here, and step 5 writes it to the doc's `title` rather than
   re-deriving it from a page it would have to open again. This is the retrieve-then-judge
   shape the vendor's rerank cookbook ships and measures — shelf row
   `r-20260922-exsource-jev-literature-004`, `docs.typesafe.ai/cookbooks/rerank_typesafe`,
   crawler date 2026-09-20: "BM25 shortlist of 30 CLERC passages, one Noul per
   query-candidate pair, sort by noul. Reports top-1 5%→18% and top-10 38%→62% on 40
   queries." Code shortlists; jev judges.
3b. **The alt template, once.** When the dedup of step 3 leaves **zero** candidates and
   `row["query-url-alt"]` is non-null, steps 1 to 3 run again with `query-url-alt` in
   place of `query-url`, once, and the run continues with whatever that second pass
   yields — zero included, in which case the row returns `docs: []` for this query and the
   other rows are unaffected. This is why Phase 4's Consumes declares the field: without
   this step the key would be declared and never read, and `web-general`'s alt — the one
   Phase 2 appends `+site%3A<domain>` to — would exist for `measure.py` alone and never
   for a run. The second pass is a second jev call and is logged by `jevenv.log_call` like
   any other; it is **not** retried a third time, whatever it returns.
4. For each candidate `cand` — step 3's shortlist on an active row, step 7's pointer on
   a partner row, the same `{"url", "anchor"}` shape either way — a **second**
   jev-browser run with `cand["url"]` as
   `start_url` and `row["jev-task-doc"]` as the task, `--no-typing --format markdown
   --max-chars 16000 --screenshot <material>/<slug>/.pending/<n>.jpg`, plus `--record
   <material>/<slug>/.pending/<n>.rec/` — a **directory**, never a `.webm`, because
   `cli.js:75` routes a `.webm` through a relative `fs.mkdtemp` and `:95` copies it out
   without unlinking the original (G19) — when `row["record"]` is true. The markdown payload
   is written to `<material>/<slug>/<n>.md`, the result to `<n>.visit.json`, and the payload's
   `truncated` / `true_length` to `<n>.meta.json`. This is the whole of 取得: the worker is
   disposable, so the material is on disk before it exits.
   `material["video-url"]` is produced **here and only here**, by pure code over the
   markdown payload — the constraint asks for 動画はurlとページ上の文字起こし, and a url
   nothing ever assigns is a `null` the record cannot explain:
   ```python
   VIDEO_URL = (r'https?://(?:www\.)?(?:youtube\.com/watch\?v=[\w-]+|youtu\.be/[\w-]+'
                r'|player\.vimeo\.com/video/\d+|vimeo\.com/\d+'
                r'|video\.twimg\.com/[^\s)"\'<>]+'
                r'|[^\s)"\'<>]+\.(?:mp4|webm|m3u8))')
   m = re.search(VIDEO_URL, body)
   material["video-url"] = m.group(0) if m else None
   ```
   It is a regex and not a jev call for the same reason `jevterms.py`'s four extractors
   are: the url is cut out of text already fetched, so it costs nothing and cannot
   hallucinate a link the page does not carry.
   **The video's second artefact is the page's own transcript, and it needs no extra
   fetch and no extra jev call.** `row["jev-task-doc"]` carries this clause, appended by
   Phase 2 to every row's task string, before G14's read-only tail:
   `If the page carries a video and a control that only reveals text the page has already
   loaded — a transcript or captions panel, a "show more" expander — open it before you
   finish, so its text is in your final answer. Do not open anything that follows,
   subscribes, likes, saves or posts.` The worker's action surface is already click /
   select / scroll / back / done (G4 removed `type`), so opening such a control is one
   `click` and nothing else changes: the text was rendered by the page, the video is never
   played, and G14's tail — `Read only: do not log in, do not post, do not submit a form.`
   — still closes the rest.
   The transcript therefore arrives inside the same `<n>.md` payload as the body, which is
   the file the merge jev reads in Phase 6. There is **no** separate transcript file and no
   `material` key for it: a second path would be a second thing to validate for no gain,
   and the payload is already the unit Phase 6 consumes.
   **Nothing asserts that a transcript exists.** Most video-bearing pages offer none, and a
   run that failed on their absence would fail on correct behaviour. What this phase
   validates is what it always validated: `<n>.md` and the `--screenshot` file exist
   (`(root / d['material']['shot']).is_file()`). The screenshot is page evidence for every
   candidate, video or not; it is **not** a thumbnail and this plan no longer calls it one
   — see the Rejected-alternatives entry 「The screenshot as the video's サムネ」.
5. The body text, still in memory, goes through Phase 3, **in this order**, and every doc
   key has exactly one producer. **`spans` is `--facets`'s `facets` array; `question` is
   not in that file** — `facets.json` holds `question-sha256` and the offsets and no text
   (G24) — so the worker reads the text from the run's `question.json` and refuses to start
   unless its sha256 equals the one in `--facets`, which is what that digest is for. Every
   typed call takes `log_dir` and the live `budget` and may raise `BudgetExhausted`, which 5b
   catches:
   ```python
   f = jevjudge.facets(question, spans, body, log_dir, budget)   # len(spans) typed calls
   if not f.matched and filters_on:        # fence 3 — suspended by --no-filters (G24)
       filtered.append({"url": cand["url"], "source": row["id"],
                        "reason": "no-facet", "ts": now()})
       continue
   pr = jevjudge.primacy(cand["url"], body, log_dir, budget)
   dt = jevjudge.dates(body, log_dir, budget)
   cl = jevjudge.claim_span(question, body, log_dir, budget)
   sh = jevjudge.shipped_span(body, log_dir, budget)   # None when nothing is shipped
   gr = jevjudge.grade(row["ceiling"], row.get("raise"), pr, body, log_dir, budget)

   doc["title"]          = jevjudge.title_of(cand.get("anchor"), body,
                                             canon.key(cand["url"]))
   doc["facets-matched"] = f.matched
   doc["primacy"]        = pr.choice
   doc["points-at"]      = pr.points_at
   doc["why"]            = jevjudge.compose_why(
                               jevjudge.matched_tokens(body, queries), cl.text)
   doc["master"]         = {"shipped": sh.text} if sh else {}
   doc["grade"]          = gr.letter
   doc["published"], doc["updated"] = dt.published, dt.updated
   ```
   **`and filters_on` is the whole of fence 3's suspension and it is not optional.**
   `--no-filters` is Phase 9's restoration, where an owner URL that matches no facet must
   come back as a doc carrying `facets-matched: []` — the finding G24 asks for. An
   unconditional drop here deletes exactly the item the restoration exists to surface, and
   it would also break the one-entry-per-input-URL guarantee that form owes its caller. With
   filters on, `f.matched` empty ends the candidate before the five further typed calls,
   which under a budget are five the next candidate needed.
   `grade` is a **typed** call and takes `ceiling` and `raise` because those row fields are
   prose today (`brief.py:284-291`) and nothing in exsource computes a letter; it is **not**
   handed `f`, since G24 gives the facet count `rank` and nothing else.
   Those seven names are Phase 3's whole typed surface and there is no eighth. **An earlier
   draft of this file called `jevjudge.judge` and set `doc["claim"]` and
   `doc["self-primary"]`, and none of the three exists**: `judge` was an umbrella Phase 3
   split into `claim_span`, `primacy` and `shipped_span`; the claim sentence is carried in
   `why`; and the doc key is `primacy`, not `self-primary`. The three helpers on the right —
   `title_of`, `matched_tokens`, `compose_why` — make no jev call, take no budget and are
   declared by Phase 3 beside the typed seven (**d-ah-20260930-172658**).
   `title_of`'s third argument is `canon.key(cand["url"])` and **not**
   `canon.key(doc["url"])`: step 6 is `url`'s only producer and runs after this block, so
   reading `doc["url"]` here is a `KeyError` on the first document. The two are the same
   string, so the fallback title is unchanged.
   `master` is `{}` and not `{"shipped": null}` when `shipped_span` returned `None`:
   `output-contract.json` types `master.shipped` as `string` and does not require it, so a
   null would fail the schema on the first payload that found nothing shipped.
   **The judgement reads the body in memory, while the worker is alive.** No human reader
   ever opens a persisted file: Phase 6's merge opens one on an `unclear` pair, and Phase
   7's `main_unread` leakage clause opens one to compare against what main wrote. Both are
   machines checking machines, which is what `残した材料を読むのは統合判定のjevだけ`
   protects — main is the reader it excludes.
5b. **`BudgetExhausted` — from any call in step 5 or from step 4's browser call — ends the
   row.** The candidate in flight is abandoned whole: no doc with some facets asked and the
   rest not, and no field invented for one. Docs already finished are kept, the worker writes
   and exits 0. Where the abandoned URL goes is the form's, and the two reasons are never the
   same value: the **query** form has no doc for it and the row's `skip-reason` names the
   budget; the **URL-list form with `--no-filters`** returns it as a failure doc carrying
   `acquisition-failed: judgement-budget-exhausted` when it was read and then not judged, and
   `step-budget-exhausted` when it was never reached at all.
6. `doc["url"]` is `cand["url"]`; `terminal-url` is the visit's `final_url` when it
   differs under `canon.key`, else `null`.
7. When `pointers` is given (a partner row), steps 1-3 are skipped — there is no list page
   to fetch and nothing to shortlist — and the worker builds its own candidate from each
   pointer: `cand = {"url": p["url"], "anchor": None}`, for each `p` in the `--pointers`
   file (`run.py`'s `[{"url", "from-post", "why"}, ...]` shape). Steps 4, 5 and 6 then run
   over it unchanged. Binding `cand` here rather than special-casing the partner path is
   what keeps step 5 a single call site: `title_of`'s no-anchor arm is the one that fires
   for a pointer, and a partner document's title comes from the body's first heading or,
   failing that, its canon key — never from `p["why"]`, which is `run.py`'s prose about
   why the pointer was chased and not the document's own name.

## the budget, in the eight steps

`--deadline-seconds <n>` is turned into an absolute instant once, at startup, and handed to
Phase 1's `budget()`. The worker then owns exactly one rule and applies it at every place it
starts a subprocess: **call `Budget.cap(<that call's ceiling>)`, pass what it returns as the
subprocess timeout, and when it returns `None` start nothing more.** The call sites, in the
order the steps reach them:

| step | call | ceiling |
| --- | --- | --- |
| 2 | `jev-browser run` over the list page | `--max-seconds 180` |
| 3b | the alt template's second `jev-browser run` | `--max-seconds 180` |
| 4 | `jev-browser run` per candidate | `--max-seconds 180` |
| 5 | `jevjudge.facets`, one typed `jev` call **per facet** | 120 each |
| 5 | `primacy`, `dates`, `claim_span`, `shipped_span`, `grade`, one call each | 120 each |
| 4 (`code-github`) | `git clone` of a repository URL | 300 |
| any | `fetch_declared`, and the `flock` wait before it | 30, and `cap(33)` for the wait |

Step 5 is the one worth reading twice: a single acquired body costs `len(spans)` typed calls
before it becomes a doc, so it is the largest multiplier in the row and the reason the check
cannot sit at the top of the candidate loop. A check between candidates admits a candidate
and then spends every one of those calls inside it.

`cap(33)` and not `cap(3)` for the lock: 3 is the **interval** between two starts, while the
holder holds across its own `curl --max-time 30` as well, so a waiter capped at the interval
would give up on a lock that is behaving correctly — and Phase 1's own pacing fixture holds
it about four seconds on purpose.

When `cap` returns `None` the worker stops starting work and writes, and **which field
carries the budget is the form's, not the step's**:

- **query form** — the docs already judged are returned and `skip-reason` names the budget.
  A partial row is a normal outcome.
- **URL-list form with `--no-filters`** — every input URL the worker never reached is written
  as its own failure doc carrying `acquisition-failed: step-budget-exhausted`, and
  `skip-reason` stays `null`, because that caller counts entries against the URLs it sent.

Exit is **0** in both. A document already written to `<material>/` and already judged is
never discarded to make the budget fit: the whole point is that a killed worker keeps
nothing, so a worker that stops itself must keep everything it earned.

## tools_list

    A jev-browser result carries no
    action-surface list. A `StepRecord` (`dist/navigate.d.ts:12-25`, read 2026-09-24) has
    twelve fields — `step`, `t_ms`, `proposed_action`, `executed_action`, `detail`,
    `recovery_reason`, `action_error`, `outcome`, `confidence`, `top_probability`,
    `goal_done`, `stuck` — and the two that name an action are `proposed_action` and
    `executed_action`; none of the twelve is a list of the actions that were *available*.
    That is the gap: the record says what was done, never what could have been. So
    `tools_list` is the **sorted distinct action kinds observed across
    the run's steps**, each taken as the part of the action name before its element suffix
    (`re.split(r'_e\d+$', name)[0]`, so `type_e7` is the kind `type` and `select_e3` the
    kind `select`). The package names exactly three element-suffixed actions, measured
    2026-09-24 at `dist/navigate.js:342`: ``const element = elements.find((e) => chosen ===
    `click_${e.id}` || chosen === `type_${e.id}` || chosen === `select_${e.id}`);`` —
    `click_`, `type_` and `select_`. The strip is by suffix shape, not by an enumerated
    prefix list, so all three reduce correctly and a fourth added later would too. There is
    no `submit` action in this package, and
    `tools_count` is its length. Derived from the trace rather than written here, it stays
    true across a version bump; and because it records what was used rather than what was
    on offer, the record says which actions a row's browsing really took.

## slug and the visit record

  - `<slug>` — the per-query directory under a run's material root for one source, and
    a **path component this plan defines here** rather than leaving to the executor:
    ```python
    def slug(text: str, lang: str) -> str:
        base = re.sub(r'[^a-z0-9]+', '-', text.lower()).strip('-')[:40]
        return f"{base}-{hashlib.sha1((text + '|' + lang).encode()).hexdigest()[:6]}"
    ```
    Readable so a person opening the tree can see which query a directory holds, and
    suffixed with a digest so two queries that differ only in `lang`, in punctuation or
    past the 40th character cannot land in the same directory and overwrite each other's
    `list.jpg`. `<n>` beside it is the candidate's 0-based index in step 3's shortlist.
    Both are used by five paths in this phase and by Phase 4's Validation. **Both are the
    promoted names**: `jev-browser` writes the image and the recording into
    `<material>/<slug>/.pending/` while the visit is still unjudged, and the retention
    function renames them here once the source passes G19's predicate — `list.jpg`,
    `<n>.jpg` and the recording directory `<n>.rec/` — or unlinks them.
    Nothing downstream — including step 4's `d['material']['shot']` file check — ever reads
    a `.pending/` path, because a path that survived is no longer in it.
  - `<material>/<slug>/<n>.visit.json` — the jev-browser result for that page, verbatim
    minus its page payload (which is already the `.md`): `status`, `final_url`,
    `elapsed_ms`, `steps`, `usage`, `extraction_problems`, and `console_events` — the
    trace's own name for that list, whose entries carry a type of `console_error` or
    `request_failed`; there are no separate `console_errors` and
    `failed_network_requests` keys to copy. Phase 7b's `sources_fetchable` reads it. Because
    the success spelling belongs to the package and not to this plan, every consumer tests
    the **failure** set — `status` in `{"error", "stuck", "timeout"}`, or `final_url`
    absent — and treats anything else as a visit that happened.

## the four added doc keys, and what each empty value means

| key | producer | empty value, and what it says |
| --- | --- | --- |
| `primacy` | `jevjudge.primacy().choice` | never empty; Phase 5 routes on it and Phase 6 elects representatives by it, so it is carried rather than recomputed |
| `points-at` | `jevjudge.primacy().points_at` | `[]` on `primary` and `self_primary`; a `secondary` with `[]` is a page about something it never names |
| `facets-matched` | `jevjudge.facets().matched` | `[]` only on a doc carrying `restored-from-filter`; `null` where no body was judged — a 404, a step-budget URL, a judgement-budget URL |
| `material` | step 4, on disk before step 5 runs | never empty on an acquired doc; `null` on a failure doc, which has no body |

`facets-matched` holds indices and never facet text: `facets.json` in the same run directory
holds the text, and one copy of a string is one place it can go stale.

## why the two forms of the URL-list differ

The asymmetry is the caller's need, not an accident. Without `--no-filters` a URL that could
not be acquired contributes nothing, because a dead chase pointer is nothing to report and
Phase 5's `resolve()` should never meet a doc whose `primacy` is `null`. With `--no-filters`
every input URL comes back, because **the owner named that URL** and a URL the owner named
must be visible even when it could not be read.

## what a suspended fence leaves behind

`--no-filters` suspends fence 3 and G22's two filters. Phase 9's restoration is the only
caller, and under it every input URL comes back as a doc: one that matched no facet carries
`facets-matched: []` and the `restored-from-filter` reason Phase 9 attaches — which is why
`[]` and `null` are different values and neither is a missing key. Fences 1 and 2 are **not**
suspended, because they are constraints on where a worker may go rather than filters on what
it returns. An owner URL on an SNS host is therefore refused, and copied into the 指摘 with
that reason.

## the three SNS fixtures, and what each one discriminates

All three are recorded `jev-browser` returns in the fixture arm, and each exists because the
others cannot fail in its place.

- **The overlap fixture.** A permitted start URL whose page is an SNS login wall: `status`
  `stuck`, an SNS `final_url`, a body matching the login pattern. G19's clauses 1 and 3 both
  hold and G19 declares no precedence between them, so **the reason is not pinned** — there
  is no rule in the plan that would yield one, and inventing one here would put the gate's
  correctness back inside the worker. What is asserted instead is that the gate fails **with
  the drop written `sns` and again with it written `needs-login`**, which is the only way to
  show the gate reads no reason. `landed` is `true` and `host` is the SNS host either way.
- **The redirect-then-throw fixture, in two arms.** A permitted start URL and the catch
  return: no `final_url`, empty `steps`. Clause 2 forbids both arms for carrying no
  `final_url`, so **nothing is written** in either — no `<n>.md`, no `<n>.visit.json`, both
  captures gone from `.pending/` — and `landed` is `true`. The arms differ only in where the
  SNS host appears, which is what decides the drop's `host`. In the **first** it is in a
  `console_events` entry whose `text` names the redirect target while its `.page` still names
  the pre-redirect page: clause 1 reads neither field, so the drop carries the permitted start
  host and the gate passes it — and this arm **is** the accepted residue, a visit nothing
  retained and nobody can place. In the **second** an event's `.page` names the SNS host:
  clause 1 matches, G19's host rule puts that host in the drop, and the gate fails on it. Two
  arms are needed because one shows clause 2 sufficient on its own while the other shows the
  host rule is not short-circuited by a missing `final_url`.
- **The failing-subresource fixture.** A permitted page that loads (`status` `done`, a
  permitted `final_url`, a real body) with a step-0 `request_failed` whose `text` names an
  SNS URL — an embedded widget that failed while `page.goto` waited. The page is **kept**:
  its doc, body and pointers all survive, its `<n>.visit.json` is written with that URL
  replaced by the bare host, and Phase 8 passes. Its trace also carries a `steps[0].detail`
  of the clicked-link form `lib.js:57` writes — the href minus its scheme, 70 characters of
  host and path — naming the same SNS host, reduced to that host alone: the one shape a URL
  test cannot see. This is the fixture that fails if anyone
  reintroduces a `text` match into clause 1, and the reason `step` cannot carry that match
  is that this event and a redirect target's event are stamped identically.

The accepted residue is the redirect-then-throw fixture's first arm and nothing else here: a
return with no `final_url` that names no forbidden host in any field clause 1 still reads.
Nothing of it is retained, and the run cannot say where the browser went.

## why the visit record carries action, and what replaced method

`action` is written because without it `five_no_state_change` (Phase 8) is left deciding
G14 from the URL string alone: a schema of url and timestamp cannot tell a read from a form
submission. **`method` is not written** — stock 0.4.1 reports no HTTP method for a
navigation, so the field could only be invented — and what replaced it is the `--no-typing`
argv assertion Phase 8 makes over `api-calls.jsonl`, the CLI's own switch (`cli.js:24`) and
the structural reason no form can be filled at all (**d-ah-20260930-214916**,
**d-ah-20261001-014639**).

## the output contract

Phase 4's payload keys are `required, not exhaustive`. That decision's own words, from
`docs/decisions/units/d-ah-20260916-005.md` read 2026-09-24 (an earlier draft of the plan
quoted `docs/STATUS.md`'s one-line summary of it and named the unit as the source, which is a
paraphrase presented as a quotation):

> `reference/output-contract.json` now requires `source, docs, tools_count, tools_list` at
> the top … and `url, grade, why, master, terminal-url, needs-chase, published, updated` on
> each document. `question`, `sent`, `rejected` (items need only `url`), **`skip-reason`**,
> `title`, `class`, `fetched`, `lang` and `api` stay in the schema as optional

**The draft that got this wrong** put `ok` in the payload and omitted the four required
keys. `ok` belongs to the outer result envelope `dispatch.py` itself writes; a payload
carrying it and missing `source`, `docs`, `tools_count` and `tools_list` would have been
rejected at validation, and the URL-list form — called directly rather than through
dispatch — has no `ok` to write in the first place.

## why title is filled

`title` is optional in `output-contract.json` and this plan fills it anyway, because two
things read it and both degrade silently when it is empty:

- `merge`'s stage-3 blocking arm over title tokens. With no titles only the same-row and
  within-14-days arms remain, and the same-row arm cannot produce the **cross-source** fold
  done_criteria (1) names — so the whole criterion would rest on two documents happening to
  be dated within a fortnight.
- `format_doc_section` (`run.py:738`), which heads each `explain.md` section with the title
  and falls back to the bare canon key. A document with no title reaches the owner's report
  as a canon key and nothing fails.

## the fixture arm, in full

- `PHASE4-PASS-FIXTURE-ARM` — both phrasings came back empty, so the phase is passed on its
  fixture arm: the shape assertions are already decided by `test_jevworker.py` without a
  network, and an acceptance that depends on what a search page returns on the day is not
  machine-decidable in the sense this plan's validation rule requires. The script has already
  appended a `LIVE-EMPTY` line naming both run ids and both queries to the first run's
  `notes.md`, which is the only record of which two attempts were empty. Continue to Phase 5.
  Do not escalate, do not re-run the script — its own query line would write the first
  phrasing back and the second attempt would be the first one again — and do not loosen the
  fixture arm: the two arms exist so that exactly this day-dependent result cannot block the
  plan. Visible condition: the script printed that token. A `PHASE4-FAIL` is a different
  thing and is not this branch: it names which of `moved`, `listshot` and `material` failed,
  and every one of those is the worker's own defect.

## Lifted from Phase 4's Interfaces block

These three derivations sat in `_dev/plan/exsource-jev.md` until 2026-10-01, when
Phase 4 reached grill-plan's 200-line cap. They are lifted unchanged; the phase keeps
the rule and the ledger citation, and the reasoning lives here.

### A candidate whose judgement the budget refuses

- **A candidate whose judgement the budget refuses is abandoned whole.** `BudgetExhausted`
  from any Phase 3 entry point is caught at the candidate loop, and **nothing partial is
  emitted for that candidate** — no doc with some facets asked and the rest not, and no
  field invented for one. Docs already finished are kept, which is the promise; the
  candidate in flight is not one of them. Where it goes is the form's: the **query** form
  simply has no doc for it, exactly as for a candidate that yielded nothing, and the row's
  `skip-reason` names the budget; the **URL-list form with `--no-filters`** owes its caller
  one entry per input URL, so that URL returns a failure doc carrying
  **`acquisition-failed: judgement-budget-exhausted`** — a sibling of
  `step-budget-exhausted` and never the same value, because that URL was never reached and
  this one was read and then not judged. Both carry `facets-matched: null`, which the
  Validation's classification already covers with no new case. The material is on disk
  either way, and the record says nothing about a body it never judged
  (**d-ah-20260930-172640**).

### The deadline the worker owns

- **`--deadline-seconds <n>`, required on both forms.** The worker owns a budget because
  the caller's is a kill: on `--timeout` expiry `dispatch.py` does `os.killpg(pid, 9)` and
  never reads the output file (`:592`, `:798-806`, read 2026-09-30), so a killed worker
  keeps nothing. It starts **every** subprocess through Phase 1's `Budget.cap` and not the
  browser calls alone — step 5's typed `jev` calls, one of them per facet, and
  `code-github`'s clone are the two that carried no ceiling of their own — and when `cap`
  returns `None` it makes no further call, writes what it judged and **exits 0**;
  `worker.md` places the check in the eight steps. Callers pass the effective timeout
  **minus 240**, which is **960** against `WAVE_TIMEOUT` 1200 (`run.py:30`, `:599-601`);
  because the cap is clamped and not merely tested, nothing the worker starts can outlive
  the deadline, so 240 now covers the write alone and is left wide rather than retuned.
  `skip-reason` stays for a row that never started (**d-ah-20260930-163609**,
  **d-ah-20260930-165923**).

### Why the question text arrives by its own path

- **`--question-file <file>`, required on both forms.** `facets` and `claim_span` take the
  question text and `facets.json` does not carry it — it holds `question-sha256` and the
  offsets and nothing else (G24) — so the text comes from the shelf run's `question.json`
  by an explicit path, never derived from `--run` and a shelf root the argv does not name.
  The worker exits non-zero before its first call unless that file's `question` hashes to
  the `question-sha256` in `--facets`, which is what the digest is for
  (**d-ah-20260930-172658**).

