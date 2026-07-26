# search-methods logic view

How the code in `skills/search-methods/scripts/` actually works, drawn so the
topology is visible rather than described. Produced by the `logic` skill on
2026-07-26 by seven cold-context grok agents, one per block, against the tree at
commit `725e605`.

Every node carries `file:LINE`. A reference that no longer resolves is how this
document reports its own drift; all 180 references resolved when it was written.

## The shape: one spine, two rails

The subsystem stands on two rails. Every persisted record goes through one
append-only store, and every call to a language model goes through one node.
Neither rail is visible from a single-spine reading, which is why the view has
both.

```structure
                                                                    ║  ⟦ grok CLI ⟧
  ┌─ main  run_window.py:284                        [Block A]        ║
     │                                                              ║
     ├─▶ prior_window_record:119 ─▶ reuse-or-void gate              ║
     │                                                              ║
     ├─▶ open_window  window.py:79                  [Block E]       ║
     │                                                              ║
     ├─▶ acquire_surface:197  ⟨3⟩                   [Block B] ╫═════╣
     │      ◀─retry                                                 ║
     │      └─▶ span_check.py:178  ⟨3⟩  ~net~                       ║
     │                                                              ║
     ├─▶ merge_sightings  merge.py:152               [Block F] ╫════╣
     │      └─▶ convene  panel.py:54  ⟨unanimity⟩              ╫════╣
     │                                                              ║
     ├─▶ close_window  window.py:92  ⟨3⟩             [Block E]      ║
     │                                                              ║
     └─▶ audit  audit.py:211  ⟨3⟩                    [Block G]      ║
                                                                    ║
  ┌─ generation end  (not called by main)                           ║
     ├─▶ dig_generation  dig.py:59                   [Block F] ╫════╣
     ├─▶ crosscheck  crosscheck_impl.py:76           [Block F] ╫════╣
     └─▶ generate / validate  synth.py:40,84  ⟨3⟩    [Block F] ╫════╣
                                                                    ║
  ══════════════════════════════════════════════════════════════════╬══
  ┌─ run_worker  worker.py:346                       [Block C]      ║
     every ╫ above funnels through this one node                    ║
     ├─▶ build_command:104  ─▶ subprocess  ─▶ _evaluate_run:302     ║
     └─▶ build_resume_command:117  ◀─retry  (session id, not -c)    ║

  ══════════════════════════════════════════════════════════════════════
  ┌─ Ledger  ledger.py:46                            [Block D]
     [sighting] [mechanism] [contradiction] [window] [reject]
     every block above ─w─▶ «store»
     «store» ─r─▶ audit.py:211 and view.py:28 only
```

## Blocks

- A, the driver spine: one window's walk, the reuse-or-void gate, the three
  close paths.
- B, acquiring one surface: the attempt loop, the empty-observation test,
  corroboration, the ledger contradiction check, span verification.
- C, the external process boundary: what the CLI reports about itself and which
  of those reports are gated on. Resume is not retry.
- D, the store: append-only, revision folding, the reject path.
- E, window state and saturation: `state` and `date_complete` as separate axes,
  the dry streak, what blocks a generation from closing.
- F, the generation-end stages: merge and its panel, dig, crosscheck, synth.
- G, the read-only surfaces: every audit finding class, and what audit cannot
  see.

## The legend, fixed across blocks

```structure
node kinds
  ┌─ Name  file:LINE      a pipeline stage (box: left + top only)
  Name  file:LINE         a bare helper or gate
  [Kind]                  a ledger record kind
  «store»                 the append-only ledger
  ⟦grok⟧                  the external process
  ~net~                   an outbound HTTP fetch
  ‹...›                   a resolver into another doc

edge kinds
  ─▶           control passes
  ═══▶         continues into another block
  ╫═══▶        crosses the process boundary
  ─w─▶ «»      writes a record
  «» ─r─▶      reads records
  ◀─retry      an attempt loop
  ├─▶ … ⟨X⟩    a branch that leaves the main line and ends in state X

gate marks
  ⟨3⟩          this node's verdict is three-valued and all three arms are drawn
```

## What the drawing flushed out

Each mechanism must appear exactly once, so a mechanism that connects to
nothing has nowhere to be drawn. The "Could not place" ledgers at the foot of
each block are where those surfaced. Every entry below was then verified
against the source by grep rather than taken from the agent's report.

The contradiction limb of the design has no automated producer. `run_window`
never opens a contradiction and `merge_sightings` reports zero on every path, so
under the window walk alone the undug set stays empty and the guard that was
supposed to hold a generation open passes vacuously rather than blocking.

It is not unreachable. `SKILL.md` step 4 of the by-hand window sequence tells
the agent to call `open_contradiction` where two mechanisms conflict, and
`dig_generation` then revises those records. So the guard is reachable by that
hand path. What is missing is any code edge into it: the panel's dissent opens a
separate mechanism, it does not open a contradiction.

```structure
  open_contradiction  dig.py:46
    │  definition only. no caller under scripts/.
    ▼
  merge_sightings  merge.py:172
    │  returns "new_contradictions": [] as a literal, on every path.
    ▼
  [contradiction]  never written
    │
    ▼
  generation_closable  window.py:161
       under the walk the undug set is empty, so the guard passes vacuously.
       reachable only by the SKILL.md step 4 hand path.
```

Three more, each verified:

- `PANEL_SIZES` panel.py:16 and `panel_size` panel.py:31 are referenced only by
  each other. The sizes the design settled (mechanism 4, contradiction 6,
  recheck 3) are not wired: `convene` runs one member per element of the
  `lenses` sequence it is given.
- `prior_window_surfaces` run_window.py:135 has no caller. `main` inlines the
  same extract at run_window.py:326. The only other mention is a docstring at
  run_window.py:220 that names it as the source of a value main computes
  another way, so the docstring is drifted as well.
- `crosscheck` crosscheck_impl.py:76 returns a ranked findings list and nothing
  persists it. There is no ledger kind for a crosscheck finding.
- `audit.py:27` AUDIT_KINDS omits `reject`, so reject records are written by
  Block D and read by nothing.

None of these is a defect in the drawing. They are the drawing's output.
# Block A: the driver spine

One window's walk in `run_window.py`. Order is the product: capture prior
before open rewrites it, open, walk each surface (reuse or acquire), close,
audit. Two places that are not ordinary steps: the reuse-or-void decision
(before open; a date_complete flip voids every surface) and the
partial-close-on-raise guard (try wraps open-to-close; except closes partial
then re-raises).

Paths are relative to `skills/search-methods/`. Shared legend applies; no
legend delta.

## A1: entry through open (reuse-or-void before open)

```structure
  ┌─ main  scripts/run_window.py:284
  │  parse args; surfaces list from --surfaces  :304
  │
  ├─▶ window not YYYY-MM  :302  ──▶ parser.error ⟨exit⟩
  ├─▶ dry-run  :306  ──▶ print plan JSON  ──▶ ⟨return 0⟩  :312
  │
  ▼
  Ledger  scripts/ledger.py:46  ═══▶ [see Block D]
  │
  │  prior_surfaces = {}  :322
  │  --restart leaves it empty (no prior read)
  ▼
  ┌─ reuse-or-void (BEFORE open)  scripts/run_window.py:323
  │  open appends empty surfaces; latest() would hide the prior closed
  │  record. Capture is only sound when the period covered has not moved.
  │
  │  «store» ─r─▶ prior_window_record  scripts/run_window.py:119
  │                 │
  │                 │  window_id  scripts/window.py:35  ═══▶ [see Block E]
  │                 │  «store» ─r─▶ led.latest("window")  ═══▶ [see Block D]
  │                 │
  │                 ├─▶ None if missing  :128
  │                 ├─▶ None if state not in complete|partial|failed  :130
  │                 │   (an open revision is not a reusable prior)
  │                 └─▶ prior closed window record
  │                        │
  │         ┌──────────────┼──────────────────────────┐
  │         │ restart or   │ prior exists             │ prior.date_complete
  │         │ prior is None│ surfaces = prior map     │ is bool AND
  │         │              │ if dict else {}  :326    │ != args.date_complete
  │         ▼              ▼                          ▼  :329
  │        {}           keep prior_surfaces         VOID all → {}
  │                                                 (partial-month work
  │                                                  must not look valid
  │                                                  for a full month)
  └────────────────────┬──────────────────────────────┘
                       │  produces prior_surfaces map into A2
                       ▼
  open_window  scripts/window.py:79  ═══▶ [see Block E]  ─w─▶ «store»
                       │
                       ▼
                 [see A2]
```

## A2: surface loop, three close paths, audit exit

```structure
  open done; surface_records={}, accepted=[], failed=[]  :339-341
  │
  ┌─ try  scripts/run_window.py:348 ────────────────────── except  :411
  │                                                       │
  │  for surface in surfaces  ◀─loop  :349                │
  │    │                                                  │
  │    │  prior_entry = prior_surfaces.get(surface)  :350 │
  │    ▼                                                  │
  │  ┌─ per-surface fork  :351                            │
  │  │                                                    │
  │  │  last_attempt_complete  :69  ═══▶ [see Block B]    │
  │  │  (LAST attempt only; uncorroborated empty is not   │
  │  │   reusable. Ordinary "state==complete" is wrong.)  │
  │  │                                                    │
  │  │  ┌─ reuse candidate ──────┐   └─ no / not complete ┐
  │  │  │                        │                        │
  │  │  ▼                        │                        ▼
  │  │ recover_sightings  :108   │         acquire_surface  :197
  │  │ «store» ─r─▶              │         ═══▶ [see Block B]
  │  │ led.latest("sighting")    │           │
  │  │ filter gen+window+surface │           │ B calls surface_instructions
  │  │                           │           │ (defined in A3)
  │  │ empty_corroborated True   │           │
  │  │ AND recovered non-empty?  │           │
  │  │  :357                     │           │
  │  ├─ yes ──▶ VOID this reuse  │           │
  │  │   fall through to acquire │           │
  │  │   (no continue; empty     │           │
  │  │    must not stay "clean"  │           │
  │  │    when ledger has rows)  │           │
  │  │                           │           │
  │  └─ no ──▶ record reused:True│  result["state"]=="complete"?  :392
  │            carry queries/    │  ├─ no ──▶ failed.append  :393
  │            hits/attempts/    │  │         continue
  │            empty_corroborated│  └─ yes ─▶ accepted.extend rows  :395
  │            accepted.extend   │
  │            recovered  :376   │
  │            continue          │
  │  └───────────────────────────┴────────────────────────┘
  │                    │
  │                    ▼  loop ends; accepted + surface_records converge
  │           ┌────────┴─────────┐
  │           │ failed non-empty │ failed empty
  │           ▼  :397            ▼  :406
  │  close_window partial     merge_sightings
  │  scripts/window.py:92     scripts/merge.py:152
  │  ═══▶ [see Block E]       ═══▶ [see Block F]
  │  ─w─▶ «store»               │  (writes mechanisms etc via F/D)
  │  note=surfaces that never   ▼
  │       completed             close_window complete  :409
  │  ⟨return 1⟩  :404           ═══▶ [see Block E]  ─w─▶ «store»
  │                             │
  └─────────────────────────────┤
                                │
       close_window partial  :412   ◄── except path
       note = ExcType: msg          close FIRST with surface_records so far,
       ═══▶ [see Block E]           then raise  :415
       ─w─▶ «store»                 (trailing open alone is not a record of
       raise ──▶ ⟨X⟩                 what ran; exit stays non-zero)
                                │
                                ▼  only the complete path reaches here
                       audit  scripts/audit.py:211
                       ═══▶ [see Block G]
                       «store» ─r─▶ only (G never writes)
                                │
                       ┌────────┴────────────┐
                       │ verdict == "pass"   │ else (fail or unevaluated)
                       ▼                     ▼
                    ⟨return 0⟩            ⟨return 1⟩  :426
```

## A3: helpers owned here (defined once)

```structure
  surface_instructions  scripts/run_window.py:45
    │  only caller is acquire_surface (Block B), not main
    │  reads reference/surfaces.md
    │  split on "\n## {surface}\n"
    ├─▶ marker missing  :49  ──▶ raise ValueError ⟨X⟩
    └─▶ body until next "## "  :52  ─produces─▶ instruction text

  recover_sightings  scripts/run_window.py:108
    │  callers: main reuse path :352; acquire_surface corroboration (B)
    │  «store» ─r─▶ led.latest("sighting")  ═══▶ [see Block D]
    │  keep rec where generation+window+surface match  :112-114
    └─▶ list of folded sighting records

  prior_window_record  scripts/run_window.py:119
    │  drawn in full under A1 (reuse-or-void); titled only here
    └─▶ ‹A1 reuse-or-void›
```

## Left out on purpose

- argparse construction and help strings (run_window.py:285-300): CLI surface, not walk topology.
- acquire_fn / merge_fn injection defaults (run_window.py:314-315): test seams; production binds acquire and merge_sightings.
- print progress lines for reuse, re-acquire, surface state, WINDOW, AUDIT: operator logging only.
- if __name__ == "__main__" sys.exit(main()) (run_window.py:429-430): process entry wrapper.
- surface_records field packing on acquire path (run_window.py:382-387): structural copy of result into the window record, not a separate decision.
- carrying empty_corroborated onto a reused surface_records entry (run_window.py:372-373): field preserve on the reuse arm already drawn.

## Could not place

- prior_window_surfaces (scripts/run_window.py:135): thin wrapper around prior_window_record that returns prior.surfaces or {}. Production main never calls it; main inlines the same extract at :326-327 after prior_window_record. acquire_surface's docstring names prior_window_surfaces as the source of prior_surface_entry, but the call graph from main goes prior_window_record → prior_surfaces dict → prior_entry, not through this function. Grep across skills/search-methods shows only the definition and that docstring. Dead convenience from the walk path; kept as a public helper that nothing in the subsystem invokes.
# Block B: acquiring one surface

Gate-dense block. Four emptiness mechanisms stay separate: the attempt loop,
the empty-observation test (live and log forms), the corroboration rule, and
the ledger contradiction check. span_check is the three-valued ⟨3⟩ gate.
Crosses the process rail at acquire → worker, and the store rail at reject
append, record_sighting, and (via Block A) recover_sightings.

## B1 attempt loop, empty test, corroboration, contradiction

```structure
  ┌─ acquire_surface  run_window.py:197
  │
  ├─▶ attempts < 1  :225 ──────────────────────────▶ ⟨raise ValueError⟩
  │
  │  instructions = surface_instructions  :230  ═══▶ [see Block A]
  │  acquire_fn default = acquire  :227  ═══▶ [see B2]
  ▼
  for attempt in 1..attempts  :231  ◀─retry
  │
  │  result = acquire_fn(...)  :232
  │  log.append {attempt, state, error, accepted#, rejected#, hits, resumes}
  │             run_window.py:235
  │
  │         _is_empty_observation  run_window.py:180
  │         complete ∧ ¬_positive_hits ∧ len(accepted)=0 ∧ len(rejected)=0
  │
  ├─▶ state=complete ∧ ¬empty  :240 ───────────────▶ return (result, log)
  └─▶ empty ∨ failed ──────────────────────────────▶ next attempt
  │
  ▼ loop exhausted  :247
  │
  ┌─ empty-observation test, log form ─────────────────────────────
  │  _log_entry_empty  run_window.py:55
  │    complete ∧ ¬_positive_hits ∧ accepted==0 ∧ rejected==0
  │  all_empty = every log entry empty  :248
  │  empty_n   = count of empty entries  :249
  │
  │  _positive_hits  run_window.py:149
  │    strict: non-bool int > 0 only
  │
  ┌─ corroboration rule  run_window.py:249
  │
  all_empty ∧ empty_n ≥ 2 ?
  │
  │         ┌─ ledger contradiction check  :253 ──────────────
  │         │
  │         │  recover_sightings  :253  ═══▶ [see Block A]
  │         │  «store» ─r─▶ (via led.latest sighting)
  ├─ YES ───┼─▶ prior sightings non-empty  :253
  │         │   demote state=failed  :255
  │         │   error="empty contradicted by prior walk"  :256
  │         │
  │         │  prior_surface_entry.hits (passed in, not re-read)
  │         │  _contradicts_empty  run_window.py:157
  │         │    permissive: non-bool int|float > 0, or str parse > 0
  │         ├─▶ prior hits contradict  :262
  │         │   demote state=failed  :264
  │         │   error="empty contradicted by prior walk"  :266
  │         │
  │         └─▶ neither contradicts  :268
  │             empty_corroborated=True  :269
  │             return complete (corroborated empty)
  │
  └─ NO ──▶ _is_empty_observation(last result)  :275
            ├─ YES ─▶ demote state=failed  :277
            │         error="empty observation not corroborated"  :279
            └─ NO ──▶ return last result as-is  :281
                      (failed worker; log still holds each attempt)
```

Asymmetry is intentional: `_positive_hits` is strict (close only on real
counts); `_contradicts_empty` is permissive (refuse empty on anything that
plausibly reads positive). Live empty (`_is_empty_observation`) uses lists;
log empty (`_log_entry_empty`) uses counts. They are two forms of one test
class, not fused into corroboration.

## B2 one attempt: acquire and the row pipeline

```structure
  ┌─ acquire  acquire.py:65
  │
  │  build_prompt  acquire.py:61  ◀─reads  PROMPT  acquire.py:41
  │  [SIGHTING_SCHEMA]  acquire.py:15
  │  label = acq-{surface}-{window}  :69
  │
  │  runner(prompt, schema, label, max_turns=60)  :72
  │  ╫═══▶ [see Block C]   (default runner = run_worker)
  │
  ├─▶ not result.ok  :75 ──▶ {state:failed, error, resumes, empty lists}
  │
  │  queries = payload.queries  :94
  ├─▶ not list ∨ len==0  :95
  │   ──▶ {state:failed, error="worker reported no queries"}  :96-105
  │
  ▼
  for row in payload.sightings  :108
  │
  │                    ┌─ not dict  :111
  │                    │  led.append("reject", bad_row_type)  :112
  ├─▶ row ─╳──────────┤  ─w─▶ «store»  ═══▶ [see Block D]
  │                    │  → rejected
  │                    │
  │                    └─ dict  :120
  │                       enrich generation, window, surface, collector
  │                       :121-126
  │                       │
  │                       span str nonempty ∧ url str ?  :132
  │                       ├─ yes ─▶ span_checker(span, url, surface)
  │                       │         acquire.py:133  ═══▶ [see B3]
  │                       │         fields["span_check"] = verdict
  │                       └─ no ──▶ span_check left unset
  │                       │
  │                       record, reject = led.record_sighting(fields)
  │                       acquire.py:134
  │                       ═══▶ [see Block D]  ─w─▶ «store»
  │                       (accepted if record else rejected)  :135
  │
  ▼
  return {state:complete, accepted, rejected, hits, queries, capped,
          resumes}  acquire.py:137
```

Queries-gate is load-bearing: a well-formed payload with zero queries is
failed here so the attempt loop re-runs. One or more queries with zero
sightings stays complete at this layer; B1 may still demote it.

## B3 span verification ⟨3⟩

```structure
  ┌─ check  span_check.py:178  ⟨3⟩
  │  arms: verified | mismatch | unfetchable
  │
  ├─▶ span/url/surface not str  :179-184 ──▶ ⟨raise ValueError⟩
  ├─▶ surface in UNFETCHABLE_SURFACES ("x")  :25,:185
  │   ──▶ unfetchable
  │
  │  body = fetcher(url)  :189
  │  default fetcher = _default_fetcher  :173  ~net~
  ├─▶ OSError | TimeoutError  :190 ──▶ unfetchable
  ├─▶ body not str | body empty  :193-196 ──▶ unfetchable
  │
  │  saw_start_tag, (hay_tight, hay_space) = _extract(body)  :198
  │  _extract  span_check.py:166
  │    → VisibleTextParser  span_check.py:50
  │      (inline vs block seps; skip script/style/template/noscript)
  │
  │              ┌─ no markup (¬saw_start_tag)  :203
  │              │  haystack = normalise(html.unescape(body))  :204
  │              │  normalise  span_check.py:41
  │              ├─▶ empty haystack  :205 ──▶ unfetchable
  │              ├─▶ empty needle  :208 ──▶ mismatch
  │              ├─▶ needle in haystack  :210 ──▶ verified
  │              └─▶ else  :212 ──▶ mismatch
  └─ body ───────┤
                 └─ has markup  :214
                    haystack_space / haystack_tight = normalise(...)
                    ├─▶ both empty  :217 ──▶ unfetchable
                    ├─▶ empty needle  :222 ──▶ mismatch
                    ├─▶ needle in either  :224 ──▶ verified
                    └─▶ else  :226 ──▶ mismatch
```

unfetchable is a normal arm, not a soft failure. mismatch never deletes a
sighting (grade only); deletion/reject lives in Block D field rules.

## B4 reuse gate (consumed by Block A)

```structure
  ┌─ last_attempt_complete  run_window.py:69
  │  (Block A asks: may this surface skip acquire_surface?)
  │
  ├─▶ not dict | attempts missing/empty | last not dict  :87-94
  │   ──▶ False
  ├─▶ last.state ≠ complete  :95 ──▶ False
  ├─▶ accepted/rejected not non-bool int  :100-102 ──▶ False
  │
  │  _log_entry_empty(last)  run_window.py:55  ?
  ├─▶ empty ──▶ surface_entry.empty_corroborated is True  :103-104
  │             (flag set only by B1 corroboration path :269)
  └─▶ not empty ──▶ True  :105
```

empty_corroborated bridges B1 write-side and this read-side: demotion to
failed leaves the attempt log's state as complete, so state alone would
launder an uncorroborated empty into a reusable complete.

## Left out on purpose

- `result is None` RuntimeError at run_window.py:244: defensive; loop always assigns when attempts ≥ 1.
- `getattr(result, "resumes", 0)` acquire.py:74 and log `result.get("resumes", 0)` run_window.py:239: defaulting for mocks and pre-change records, not a gate.
- acquire.py module docstring and PROMPT prose body: documentation, not control flow.
- span_check.py: `strip_html` :45 and `_TAG` :28: kept for unit tests only; production path uses VisibleTextParser via `_extract`.
- VisibleTextParser handle_* methods and CDATA/skip depth internals span_check.py:74-142: implementation of one parser node drawn at :50.
- `_INLINE` / `_SKIP` frozensets span_check.py:32-38: constants feeding the parser, not separate mechanisms.
- `handle_comment` / `handle_decl` / `handle_pi` intentionally unimplemented (span_check.py:141): contribute no text; absence is the behavior.
- `SIGHTING_SCHEMA` property detail beyond the required keys: schema payload for Block C validation, not a local gate.
- `collector` dict fields (worker/model/effort) acquire.py:125: provenance stamp, not a branch.

## Could not place

- NONE. Checked every name Block B owns per ownership.md: `_log_entry_empty`, `last_attempt_complete`, `_positive_hits`, `_contradicts_empty`, `_is_empty_observation`, `acquire_surface`, all of acquire.py (`build_prompt`, `acquire`, schema, prompt), and all of span_check.py production path (`check`, `_extract`, `VisibleTextParser`, `normalise`, `_default_fetcher`, `UNFETCHABLE_SURFACES`). Each sits on the attempt loop, the row pipeline, the span ⟨3⟩ arms, or the reuse gate. `recover_sightings` / `surface_instructions` / `run_worker` / `record_sighting` / `append` are titled and handed off, not orphaned. `strip_html` is test-only and listed under left out, not unplaced.
# Block C: the external process boundary

Every LLM call in the subsystem funnels through `run_worker` (worker.py:346).
This block is the process boundary: schema-checked argv in, `WorkerResult` out.
Resume continues the same session; it is not a re-run of the work.

## Legend delta

```structure
  ◀─resume     continue the SAME session (--resume + FINISH_INSTRUCTION).
               Not ◀─retry: a retry would re-run work and can make a dead
               worker look like a worker that found nothing.
```

Shared legend otherwise. CLI self-reports used here: `sessionId` (resume
eligibility), `structuredOutputError` (hard gate before extract), `stopReason`
(surfaced in error strings, never whitelisted), envelope `error` (string fail).

## Funnel and process boundary

```structure
  acquire ──▶ [see Block B] ─┐
  merge   ──▶ [see Block F] ─┤
  panel   ──▶ [see Block F] ─┼──▶ every LLM call in the subsystem
  dig     ──▶ [see Block F] ─┤
  xcheck  ──▶ [see Block F] ─┘
                              │
                              ▼
                 ┌─ run_worker  worker.py:346
                              │
              ┌───────────────┴───────────────┐
              │                               │
              ▼                               ▼
   _schema_json  worker.py:89      build_command  worker.py:104
     │  via _validate_schema :48     argv: grok -p prompt -m model
     │  required: non-empty list     --effort --max-turns
     │  of string names              --permission-mode auto
     │                               --json-schema <serialised>
     ├─▶ ⟨ValueError⟩                (label arg accepted, never in argv)
     │   caller bug; not folded
     │   into WorkerResult
     └──────────────┬────────────────┘
                    ▼
         _subprocess_runner  worker.py:297
           (or injected runner; default subprocess.run)
                    │
               ╫═══▶ ⟦grok⟧  first turn, new session
                    │
                    ▼
         ┌─ _evaluate_run  worker.py:302
                    │
           ok ──────┤────── not ok
            │       │
            │       ▼
            │   session_id present
            │   AND resumes < max_resumes (default 2)?
            │       │
            │    yes│              no (no sid, or budget spent)
            │       ▼                    │
            │  build_resume_command :117 │
            │    --resume sessionId      │
            │    -p FINISH_INSTRUCTION   │
            │      worker.py:32          │
            │    never -c / --continue   │
            │    (concurrent workers     │
            │     share cwd; -c crosses) │
            │       │                    │
            │  ╫═══▶ ⟦grok⟧ same session │
            │       │                    │
            │       └──── ◀─resume ──────┤
            │                            │
            ▼                            ▼
   [WorkerResult]  worker.py:40   [WorkerResult]  ok=False
     ok=True  payload=dict          payload may be {} after soError
     error=None  resumes=0..N       error; if resumes>0 append
                                    " (resumes=N)"  worker.py:383
```

Runner exceptions (any `Exception`): immediate `WorkerResult` fail with
`Type: msg` and the resume count so far. `KeyboardInterrupt` and `SystemExit`
are not `Exception`; they propagate (worker.py:15-16, :354, :372).

## Classification gates (one subprocess result)

What the CLI reports about itself, and which reports are gated on.

```structure
  ┌─ _evaluate_run  worker.py:302
    in:  code, stdout, stderr, schema
    out: (ok, payload, error, session_id)
    │
    ├─▶ code != 0 ──────────────────────────▶ ⟨fail, session_id=None⟩
    │     error = "exit N: " + stderr[:400]
    │     sid forced None: non-zero is hard fail, not resumable
    │
    ▼
    envelope   = _parse_envelope  worker.py:208
                 (whole stdout one JSON object, else None)
    session_id = _session_id_from_envelope  worker.py:246
                 (sessionId non-empty str, else None)
    │
    │  if envelope is dict:
    │
    ├─▶ envelope["error"] non-empty str ────▶ ⟨fail, keep session_id⟩
    │
    ├─▶ _structured_output_error_message  worker.py:222   GATE
    │     structuredOutputError:
    │       None / empty / whitespace ── treat as absent
    │       non-empty str ── present
    │       truthy non-str ── present, rendered with repr
    │     message always embeds stopReason=
    │     ──▶ ⟨fail, payload={}, keep session_id⟩
    │     before extract_payload and required-keys floor:
    │     do not trust text-field schema placeholders
    │
    ▼
    payload = extract_payload  worker.py:160
    │
    ├─▶ payload is None ────────────────────▶ ⟨unparseable, keep sid⟩
    │     stopReason SURFACED in error if present
    │     stopReason is NOT gated (not whitelisted)
    │
    ├─▶ _missing_required_keys  worker.py:256
    │     names in schema["required"] absent from payload
    │     (top-level keys only; not full JSON Schema)
    │     ──▶ ⟨fail missing required keys, keep sid⟩
    │
    └─▶ ⟨ok=True, payload, error=None, session_id⟩
```

CLI report roles (summary of the gates above):

```structure
  report                  role in this block
  sessionId               enables ◀─resume; cleared on non-zero exit
  structuredOutputError   GATED: present => fail before extract
  stopReason              SURFACED in soError and unparseable strings only
  envelope error (str)    GATED: non-empty => fail (sid kept)
  structuredOutput        preferred payload path inside extract_payload
  text                    fallback only when soError gate did not fire
```

## Payload extraction (first beats last)

```structure
  ┌─ extract_payload  worker.py:160
    stdout
    │
    ├─▶ empty / None ──▶ ⟨None⟩
    │
    ▼
    json.loads(whole text)?
    │
    ├── yes, dict ─────────────────────────────────────────┐
    │                                                      │
    │   structuredOutput is dict ──────────▶ return it     │
    │                                                      │
    │   bare object: no "structuredOutput" key             │
    │   AND no "stopReason" key ───────────▶ return parsed │
    │                                                      │
    │   text is str ──▶ json.loads(text)                   │
    │        │          or _first_balanced_object :138     │
    │        └──────────▶ dict? return : else fall through │
    │                                                      │
    │   else ──▶ ⟨None⟩                                    │
    │                                                      │
    └── no / not dict                                      │
            │                                              │
            ▼                                              │
      _first_balanced_object  worker.py:138                │
        scan left-to-right; first balanced {...} wins      │
        (restatement: first beats last)                    │
            │                                              │
            ├─▶ None ──▶ ⟨None⟩                            │
            ├─▶ structuredOutput dict ──▶ that             │
            ├─▶ bare (no so key, no stopReason) ──▶ first  │
            └─▶ else ──▶ ⟨None⟩                            │
```

## List-element floor (off the process boundary)

```structure
  validate_object_list  worker.py:269
    not on the ⟦grok⟧ path
    run_worker floors only top-level schema["required"]
    stages that walk a list of objects call this after ok
    returns problem strings [] or named index/field issues
    ──▶ merge raises; crosscheck keeps good rows  [see Block F]
```

## Left out on purpose

- MODEL / EFFORT / TIMEOUT constants (worker.py:26-28): default args on the funnel; not separate mechanisms.
- FINISH_INSTRUCTION body text: content of the resume prompt node already titled at worker.py:32.
- label parameter on build_command / build_resume_command: accepted for call-site symmetry, never enters argv; only run_worker stamps label onto WorkerResult.
- Envelope fields never read here (requestId, thought, usage, num_turns, total_cost_usd, modelUsage): present in measured envelope (‹reference/grok-json.md›), unused by worker.py.
- Full JSON Schema validation (types, nested properties, additionalProperties): deliberately not implemented; only required-key names.
- Module docstring policy prose: explains resume-vs-retry and failure-as-data; the topology above is the code.
- Injectable runner seam for unit tests: same boundary node as _subprocess_runner when not injected.

## Could not place

- NONE. Checked every def in worker.py (WorkerResult, _validate_schema, _schema_json, build_command, build_resume_command, _first_balanced_object, extract_payload, _parse_envelope, _structured_output_error_message, _session_id_from_envelope, _missing_required_keys, validate_object_list, _subprocess_runner, _evaluate_run, run_worker) and every envelope field the code actually reads. All sit on the funnel, the gate fan-out, the extract divergence, the resume loop, or the off-boundary list floor.
# Block D: the store

Scope: all of `scripts/ledger.py`. Append-only with revision folding is the
contract. Nothing is rewritten or deleted. A row that fails a field rule becomes
a `[reject]` record rather than vanishing. Only `record_sighting` accepts
worker-authored data without raising; `append`, `latest`, and `read` still fail
loudly.

External callers (Blocks A/B/E/F write; Block G reads only) reach this block as
connective tissue and are titled, not redrawn.

## D1. Append-only write rail and the five files

Two write entries converge on one append under an exclusive lock. Every
persisted line is a new tail write in mode `"a"`.

```structure
  callers title only
  Block A/B/E/F  ──▶ append(kind, fields, ...)     scripts/ledger.py:106
  Block B        ──▶ record_sighting(fields)       scripts/ledger.py:182
       │                    │
       │                    ═══▶ [see D2]
       │                    │  (on accept or reject still ends in append)
       └─────────┬──────────┘
                 ▼
┌─ append  scripts/ledger.py:106
  │
  │  open .lock  "a+"  fcntl.LOCK_EX          :109-110
  │  rec = fields + type,id,rev,ts            :124-130
  │  open path(kind) mode "a"  write one line :132-135
  │  nothing rewritten, nothing deleted
  │
  ├─ kind ∉ RECORD_FILES ──────────────────▶ ⟨ValueError⟩  :107-108
  │
  ├─ record_id is None ──▶ next_id :97 ──▶ rev=1
  │     scan every id matching ID_PREFIX[kind]-(\d+)$
  │     return prefix-{highest+1:06d}
  │
  ├─ record_id set ──▶ read same kind, revs for that id  :115
  │     ├─ seen empty, require_existing True ──▶ ⟨ValueError⟩  :117-120
  │     ├─ seen empty, default ──▶ rev=1                     :121
  │     └─ seen non-empty ──▶ rev = max(seen)+1              :123
  │
  └─w─▶ «store»  Ledger  scripts/ledger.py:46
                  │
                  │  __init__ root.mkdir  lock_path=.lock   :47-50
                  │  path(kind) → root / RECORD_FILES[kind] :52-53
                  │
                  │  RECORD_FILES :14          ID_PREFIX :22
                  │  [sighting]      sighting.jsonl         s-
                  │  [reject]        reject.jsonl           r-
                  │  [mechanism]     mechanism.jsonl        m-
                  │  [contradiction] contradiction.jsonl    k-
                  │  [window]        window.jsonl           w-
                  │
                  │  «» ─r─▶  [see D3]
```

## D2. Sighting gate: field rules and the no-vanish reject

This is the only entry that accepts worker-authored data. Every arm either
writes a `[sighting]` or writes a `[reject]`. There is no path that drops the
row.

```structure
┌─ record_sighting  scripts/ledger.py:182
  │
  │  try: return _record_sighting_body(fields)
  │  except Exception ──▶ _unhandled_reject :157 ──┐
  ▼                                                │
┌─ _record_sighting_body  scripts/ledger.py:198    │
  │                                                │
  │  for name in SIGHTING_REQUIRED :30             │
  │                                                │
  ├─ value is None or "" ────────────────────────┐ │
  │     _reject "missing_field:{name}" :138      │ │
  │                                              │ │
  ├─ name in SIGHTING_TEXT_FIELDS :36            │ │
  │     not str or not strip ──▶ bad_field       │ │
  ├─ name == collector  not non-empty dict ──▶   │ │
  ├─ name == primary    not bool ──▶             │ │
  ├─ name == generation not int (bool out) ──▶   │ │
  │                                              │ │
  │  span_check                                  │ │
  ├─ key absent ──▶ default "unchecked" :219-220 │ │
  ├─ present but not in LEGAL_SPAN_CHECKS :41    │ │
  │     (not str, or outside allowlist)          │ │
  │     ──▶ _reject "bad_span_check:{!r}"        │ │
  │                                              │ │
  └─ all ok ──▶ append("sighting", record) :233  │ │
         │                                       │ │
         └─w─▶ [sighting]  return (rec, None)    │ │
                                                 │ │
  ┌─ _reject  scripts/ledger.py:138  ◀───────────┘ │
  │  reason, window, surface, payload=fields        │
  └─w─▶ [reject]  via append("reject", ...)        │
         return (None, reject)                     │
                                                   │
  ┌─ _unhandled_reject  scripts/ledger.py:157  ◀───┘
  │  reason = unhandled:{Type}:{exc}
  │  payload = _safe_payload(fields) :146
  │     json.dumps ok ──▶ fields as-is
  │     else repr(fields)[:2000] or "<unrepresentable>"
  │  window/surface pulled only if fields is a dict
  └─w─▶ [reject]  via append("reject", ...)
         return (None, reject)
```

## D3. Read and revision folding

`read` returns every non-blank line as a dict. `latest` folds those lines so
each `id` keeps one record: highest `rev` wins; on equal `rev` the last line in
the file wins.

```structure
  «store»  five *.jsonl under Ledger.root
     │
     «» ─r─▶
     │
     ▼
┌─ read  scripts/ledger.py:55
  │
  │  path missing ──▶ []
  │  splitlines, strip, skip blank
  │
  ├─ json.loads fails ──▶ ⟨ValueError⟩ file + line_no  :69-71
  ├─ obj is not dict ───▶ ⟨ValueError⟩ same shape      :75-78
  │
  └─produces─▶ [all lines]  ordered as on disk
                  │
                  │  also feeds next_id :97
                  │  and append's rev scan :115
                  ▼
┌─ latest  scripts/ledger.py:82
  │
  │  best = {}
  │  for rec in read(kind):
  │
  ├─ rev not int, or rev is bool ──▶ ⟨ValueError⟩  :88-91
  │     names kind and rec id
  │
  │  current = best.get(rec["id"])
  │  if current is None or rev >= current["rev"]:
  │      best[id] = rec
  │      (equal rev: later line replaces ── last line wins)
  │      (higher rev wins even if an earlier line)
  │
  └─produces─▶ one rec per id, sorted by id key  :95

  Block G audit/view  ── title only ──  «» ─r─▶ read/latest
  (neither writes; see Block G)
```

## Left out on purpose

- Module docstring (lines 1-6): states the contract in prose; not a runnable mechanism.
- `json.dumps(..., ensure_ascii=False, sort_keys=True)` inside append: serialisation detail of the write node, not a separate stage.
- `encoding="utf-8", errors="surrogatepass"` on read and write: transport for lone surrogates; behaviour folds into read/append.
- `datetime.now(timezone.utc).isoformat()` for `ts`: stamp field of append, not its own stage.
- `path` as a public helper used by audit: drawn once as the store's path map under D1; no separate call graph.
- Direct `append("reject", ...)` from acquire (Block B): caller-side reject construction owned by B; D only owns the append rail and the field-rule `_reject` path.
- Individual per-field reject reason strings (`missing_field:*`, `bad_field:*`, `bad_span_check:*`): one rule family in D2, not one node per field name.

## Could not place

NONE. Checked every top-level name and every `Ledger` method in `scripts/ledger.py`:

- `RECORD_FILES`, `ID_PREFIX` sit under «store» in D1.
- `SIGHTING_REQUIRED`, `SIGHTING_TEXT_FIELDS`, `LEGAL_SPAN_CHECKS` sit on the D2 rule arms.
- `__init__`, `path`, `append`, `next_id` sit on the write rail (D1).
- `read`, `latest` sit on the fold path (D3).
- `record_sighting`, `_record_sighting_body`, `_reject`, `_unhandled_reject`, `_safe_payload` sit on the sighting gate (D2).
- No private helper and no public method is unreferenced by those three drawings.
# Block E: window state and saturation

Source: `skills/search-methods/scripts/window.py` (whole file). Shared legend only.
Store handoff: every append/latest/read is `═══▶ [see Block D]`. Caller of open/close
is the driver spine `═══▶ [see Block A]`. Digging that fills `dug_at` is
`═══▶ [see Block F]`. No process-boundary crossing in this block.

# 1. Lifecycle: two axes on one [window] record

`state` and `date_complete` are orthogonal fields on the same record. Open sets
both; close rewrites only `state` (and counts/surfaces/note) and copies
`date_complete` from the folded prior revision. Neither field is derived from
the other.

```structure
  caller  ═══▶ [see Block A]
    │
    │  generation, window (YYYY-MM), date_complete:bool
    ▼
  window_id  window.py:35
    │  "w-g{generation}-{window}"
    ▼
  ┌─ open_window  window.py:79
  │    state ← "open"
  │    date_complete ← caller arg          ◀── axis B SET (only here)
  │    surfaces ← {}
  │    new_mechanisms / new_contradictions ← None
  │    note ← ""
  └─────w─▶ [window]  ──w──▶ «store»  ═══▶ [see Block D]
              │
              │  later close (same id, require_existing=True)
              ▼
  ┌─ close_window  window.py:92
  │    │
  │    ├─▶ state ∉ CLOSED_STATES:27  ──▶ ⟨raise ValueError⟩
  │    │
  │    ├─▶ state == "complete"
  │    │     _require_count_int  window.py:56
  │    │       on new_mechanisms AND new_contradictions
  │    │     non-int / bool  ──▶ ⟨raise⟩   (must not look dry)
  │    │
  │    └─▶ state ∈ {complete, partial, failed}   ⟨3⟩ on state
  │          │
  │          «store» ─r─▶ latest("window")  ═══▶ [see Block D]
  │          │  existing = match by window_id:35
  │          │  date_complete ← existing["date_complete"]
  │          │                  or None if no prior
  │          │                  ◀── axis B CARRIED (never re-argued)
  │          ▼
  └─────w─▶ [window]  ──w──▶ «store»  ═══▶ [see Block D]
              │
              │  re-close is intentional (re-walk); both revs stay append-only
              │
   [window] two axes (same record, independent meanings)
   ┌─────────────────────────────────────────────────────────
   │  axis A  state
   │    open ──▶ complete | partial | failed
   │    "did every stage of the walk finish?"
   │
   │  axis B  date_complete : bool
   │    SET only at open_window:79
   │    CARRIED only at close_window:102
   │    "has this calendar month ended?"
   │
   │  dry_streak does NOT read date_complete
   │  stale_windows does NOT read new_mechanisms / state beyond closedness
   └─────────────────────────────────────────────────────────
```

# 2. Saturation: dry streak and generation close

Walk order is first-seen in the ledger, then reversed so the counter starts at
the oldest end (walk itself runs newest to oldest). Only trailing
`complete` + `new_mechanisms == 0` advance the streak. Any non-complete
(`open` / `partial` / `failed`) or any productive complete breaks it.
`date_complete` is invisible here: a current-month complete with
`date_complete=false` still counts as dry when `new_mechanisms==0`.

```structure
  «store» ─r─▶  ═══▶ [see Block D]
    │
    │  read("window") + latest("window")
    ▼
  _generation_windows  window.py:115
    │  first-seen order of ids (open included)
    │  _require_record_generation:47 on each rec
    │  keep state ∈ (*CLOSED_STATES:27, "open")
    ▼
  dry_streak  window.py:137
    │  _require_generation_arg:39
    │  for rec in reversed(order)   ◀── oldest → newest
    │  streak = 0
    │
    │         each rec
    │           │
    │           ▼
    │  _require_window_ym  window.py:61  (YYYY-MM, month 1..12)
    │           │
    │     ┌─────┴──────────────────────────────┐
    │     │                                    │
    │     ▼                                    ▼
    │  state != "complete"              state == "complete"
    │     │                                    │
    │     └─▶ ⟨break⟩                    nm = new_mechanisms
    │         (partial/failed/open             │
    │          all break; none skipped)   nm not int / is bool
    │                                          ├─▶ ⟨raise⟩
    │                                          │
    │                                    nm != 0
    │                                          ├─▶ ⟨break⟩  productive
    │                                          │
    │                                    nm == 0
    │                                          └─▶ streak += 1
    │
    ▼
  streak : int
    │
    │              ┌──────────────────────────────┐
    │              │  also needs undug gate        │
    ▼              ▼                               │
  generation_closable  window.py:161               │
    │  _require_generation_arg:39                  │
    │  k must be int >= 1 (bool rejected)          │
    │  streak = dry_streak:137  (same function)    │
    │                                              │
    ├─▶ streak < k  ──▶ ⟨False, "dry streak N < K k"⟩
    │                                              │
    │  «store» ─r─▶ latest("contradiction")        │
    │    ═══▶ [see Block D]                        │
    │    dig that sets dug_at  ═══▶ [see Block F]  │
    │                                              │
    │  for each contra of this generation          │
    │    _require_record_generation:47             │
    │    dug_at is None      ──▶ undug.append(id)  │
    │    dug_at bad (not None and not int>=1)      │
    │                        ──▶ ⟨raise⟩           │
    │                                              │
    ├─▶ undug non-empty ──▶ ⟨False, "undug contradictions: ..."⟩
    │
    └─▶ ⟨True, "dry streak N >= K k, no undug contradictions"⟩


  what counts / breaks / blocks (saturation summary)
  ┌─────────────────────────────────────────────────────────
  │  counts toward streak
  │    complete ∧ new_mechanisms == 0   (int only)
  │    date_complete true OR false: both count
  │
  │  breaks streak (stops the walk; no skip)
  │    state in {open, partial, failed}
  │    complete ∧ new_mechanisms != 0
  │
  │  blocks generation close (even when streak >= K)
  │    any same-generation contradiction with dug_at is None
  │
  │  NOT consulted by dry_streak / generation_closable
  │    window.new_contradictions   (written at close; unused here)
  │    date_complete               (stale_windows only)
  └─────────────────────────────────────────────────────────
```

# 3. Stale: date_complete axis alone

Separate read path. Uses axis B and the calendar, not the dry-streak counter.
Open windows are ignored even if their month has passed.

```structure
  «store» ─r─▶ latest("window")  ═══▶ [see Block D]
    │
    ▼
  stale_windows  window.py:188
    │  _require_generation_arg:39
    │  _require_today:71   (YYYY-MM-DD; month 1..12)
    │  today_ym = today[:7]
    │
    │  each folded window of this generation
    │    _require_record_generation:47
    │
    ├─▶ state ∉ CLOSED_STATES:27  ──▶ ⟨skip⟩  (open ignored)
    │
    ├─▶ "date_complete" missing   ──▶ ⟨raise⟩
    ├─▶ date_complete not bool    ──▶ ⟨raise⟩
    ├─▶ date_complete is not False ──▶ ⟨skip⟩
    │     (True means month already marked ended)
    │
    ├─▶ _require_window_ym:61
    │
    └─▶ window < today_ym  ──▶ collect rec
          (month string-compared as YYYY-MM)

  out : list of closed [window] still date_complete=false
        whose month is past relative to today
        (caller re-walks these; ═══▶ [see Block A])
```

# Validators (shared helpers, drawn once)

```structure
  _require_generation_arg  window.py:39
    int >= 1, bool rejected
    used by: dry_streak:138, generation_closable:162, stale_windows:194

  _require_record_generation  window.py:47
    rec["generation"] must be int (bool rejected)
    used by: _generation_windows:124/131, generation_closable:170,
             stale_windows:199

  _require_count_int  window.py:56
    int, bool rejected
    used by: close_window:98-99 when state=="complete"

  _require_window_ym  window.py:61
    str matching ^\d{4}-\d{2}$, month 1..12
    used by: dry_streak:146, stale_windows:215
    regex _WINDOW_YM  window.py:30

  _require_today  window.py:71
    str matching ^\d{4}-\d{2}-\d{2}$, month 1..12
    used by: stale_windows:195
    regex _TODAY_YMD  window.py:32

  CLOSED_STATES  window.py:27
    ("complete", "partial", "failed")
    used by: close_window:94, _generation_windows:132, stale_windows:202
```

## Left out on purpose

- Module docstring (window.py:1-23): design rationale, not a runtime mechanism.
- `import re` and the two compiled regex objects as free-standing nodes: they only exist as the body of `_require_window_ym` / `_require_today`, already drawn.
- `note` field on open/close: pass-through string, no branching.
- Exact `ValueError` message text: content of the raise arms, not a separate mechanism.
- `surfaces` dict shape: filled by the driver / acquire path (Block A / B), stored opaque here.
- `new_contradictions` written at close: validated for complete, never read by this module's streak or closable logic (undug is via contradiction records).
- close_window path when `existing is None` yields `date_complete=None`: only reachable if `require_existing` were false; that gate is ledger append (Block D).
- Operator/SKILL.md loop that calls `generation_closable` / issues the next window: outside this file; entry is titled at the top as Block A / skill driver, not redrawn.

## Could not place

NONE. Checked every name in window.py against the drawings above:

- Public: `window_id`, `open_window`, `close_window`, `dry_streak`, `generation_closable`, `stale_windows` each sit on write (section 1), streak/close (section 2), or stale (section 3).
- Private: `_generation_windows` is the order substrate under `dry_streak`; the five `_require_*` helpers and `CLOSED_STATES` / `_WINDOW_YM` / `_TODAY_YMD` are the validator section.
- No other functions, classes, or module-level callables exist in the file.
- No mechanism in this file calls the worker process boundary.
# Block F: the generation-end stages

Five stage entries live here. No single `main` in this block sequences them.
`run_window` (Block A) calls only `merge_sightings`. Dig, crosscheck, and synth
are generation-boundary entries the skill doc orders by hand. `open_contradiction`
is a free writer with no production caller in `scripts/`. Only merge convenes
the panel; the panel's asymmetry is code, not a prompt.

Shared rails this block crosses: process boundary right (`run_worker`, Block C),
store foot (`Ledger`, Block D). Crosscheck and synth never write the store.

## Drawing F1: five entries and who touches the panel

```structure
  entry points (each free-standing; no driver in this block)

  ┌─ merge_sightings  merge.py:152          ◀── Block A hands accepted
  │     │                                      sightings after acquire
  │     │  ONLY stage that convenes a panel
  │     │  (and only on verdict==same with a known mechanism_id)
  │     ═══▶ [see Drawing F2]
  │
  ┌─ open_contradiction  dig.py:46          no inbound edge from F's code
  │     │  seeds [contradiction] undug
  │     ──▶ ─w─▶ «store» ═══▶ [see Block D]
  │
  ┌─ dig_generation  dig.py:59              generation boundary
  │     │  one worker per undug row; no panel
  │     ═══▶ [see Drawing F3]
  │
  ┌─ crosscheck  crosscheck_impl.py:76      generation boundary
  │     │  three sequential lenses; no panel; no store write
  │     ═══▶ [see Drawing F3]
  │
  ┌─ generate / validate  synth.py:40,:84   generation boundary
  │     │  pure assembly + check; no LLM; no store write
  │     ═══▶ [see Drawing F3]
  │
  process boundary (right) ── every ╫═══▶ funnels to
  run_worker  worker.py:346  ═══▶ [see Block C]
  │
  store rail (foot) ── every ─w─▶ / ─r─▶ through
  Ledger  ledger.py:46  ═══▶ [see Block D]
```

## Drawing F2: chunked merge and the panel asymmetry

```structure
  ┌─ merge_sightings  merge.py:152
  │
  │  chunk_size default 20 (pilot 2026-07-26: 121 in one call lost 76)
  │  bad chunk_size ──▶ raise ValueError  merge.py:156
  │
  │  «store» ─r─▶ latest("mechanism")  merge.py:161
  │                 │
  │                 ▼
  │              [by_id]  dict keyed by mechanism id
  │                 │
  │                 │  same dict object is passed into every chunk.
  │                 │  Later chunks list by_id.values() as "existing",
  │                 │  so a mechanism opened in chunk N is attachable
  │                 │  in chunk N+1. That is why the set is carried.
  │                 │
  │                 ▼
  │     for start in range(0, len(sightings), chunk_size)  merge.py:164
  │                 │
  │                 ▼
  │     ┌─ _process_chunk  merge.py:70
  │     │    │
  │     │    │  prompt lists existing=by_id + this chunk's sightings
  │     │    │
  │     │    ▼
  │     │  merge worker  merge.py:82
  │     │    ╫═══▶ run_worker  worker.py:346  [see Block C]
  │     │    │
  │     │    ├─▶ not result.ok ──▶ raise RuntimeError  merge.py:83  ⟨fail⟩
  │     │    │
  │     │    ▼
  │     │  shape / identity gates (any failure raises; merge writes ledger)
  │     │    validate_object_list  worker.py:269  [see Block C]
  │     │    merge.py:90  malformed element ──▶ raise
  │     │    merge.py:99  duplicate sighting_id ──▶ raise
  │     │    merge.py:101 unknown sighting_id ──▶ raise
  │     │    merge.py:105 missing decision ──▶ raise
  │     │    │
  │     │    ▼
  │     │  for each decision  merge.py:112
  │     │    │
  │     │    │  target = by_id.get(mechanism_id)  merge.py:114
  │     │    │
  │     │    ├─ same AND target known ──────────────────────┐
  │     │    │                                              │
  │     │    │  subject text built  merge.py:116            │
  │     │    │                                              ▼
  │     │    │                    ┌─ convene  panel.py:54
  │     │    │                    │  (panel_runner default)
  │     │    │                    │
  │     │    │                    │  ThreadPoolExecutor  panel.py:69
  │     │    │                    │  one process per lens in parallel
  │     │    │                    │
  │     │    │                    ├─ attest ─┐
  │     │    │                    ├─ refute ─┤  LENSES  panel.py:14
  │     │    │                    ├─ primacy─┤
  │     │    │                    └─ scope ──┘
  │     │    │                         │
  │     │    │                         │ each: build_prompt  panel.py:44
  │     │    │                         │       + lens_instructions :35
  │     │    │                         │       from reference/lenses.md
  │     │    │                         │
  │     │    │                         ╫═══▶ run_worker  [see Block C]
  │     │    │                         │
  │     │    │                         ├─ ok ──▶ {lens, ok:True, same, grounds}
  │     │    │                         └─ fail ─▶ {lens, ok:False, same:False,
  │     │    │                                      grounds: "member failed: …"}
  │     │    │                                      panel.py:60
  │     │    │                         │
  │     │    │                         ▼  four verdicts reconverge
  │     │    │                    merge_allowed  panel.py:73
  │     │    │                         │
  │     │    │         ASYMMETRY (burden on same; one no keeps them apart)
  │     │    │                         │
  │     │    │         empty list ──▶ (False, "panel returned no verdicts")
  │     │    │         any not ok ──▶ dissent  (failed member = dissent)
  │     │    │         same not bool ─▶ dissent  (string "false" is dissent)
  │     │    │         same is False ─▶ dissent
  │     │    │         all same is True bool ─▶ (True, "unanimous")
  │     │    │                         │
  │     │    │            ┌────────────┴────────────┐
  │     │    │            ▼                         ▼
  │     │    │       allowed                     not allowed
  │     │    │       merge.py:123                merge.py:132
  │     │    │            │                         │
  │     │    │            │ fold sightings+verdicts │ split_reason = why
  │     │    │            │ ─w─▶ [mechanism] rev    │ fall through to NEW
  │     │    │            │ by_id[id] = folded      │
  │     │    │            │ attached += id          │
  │     │    │            │ ⟨continue⟩              │
  │     │    │            │                         │
  │     │    └─ new / same-but-unknown / dissent ───┘
  │     │         │
  │     │         ▼
  │     │      ─w─▶ [mechanism] new candidate  merge.py:135
  │     │         by_id[new_id] = record   ◀── next chunk sees this
  │     │         new_mechanisms += record
  │     │
  │     └──▶ next chunk (by_id mutates across the loop)
  │
  ▼
  return {new_mechanisms, attached, new_contradictions: []}  merge.py:171
  │
  │  new_contradictions is always the empty list.
  │  merge never calls open_contradiction.
  │
  «store» foot: every mechanism append above is ─w─▶ Ledger  [see Block D]
```

## Drawing F3: open, dig, crosscheck, synth

```structure
  ┌─ open_contradiction  dig.py:46
  │     │
  │     ─w─▶ [contradiction]
  │          cause=undecided, resolution=undecided,
  │          grounds="", dug_at=None
  │          (undug ≠ undecided-after-look; dug_at is the flag)
  │
  │     no production caller in scripts/; tests and SKILL.md only.
  │
  │
  ┌─ dig_generation  dig.py:59
  │     │
  │     «store» ─r─▶ latest("contradiction")
  │     │
  │     for each con  dig.py:62
  │       │
  │       ├─▶ wrong generation or dug_at is not None ──▶ skip
  │       │
  │       ▼
  │     dig worker  dig.py:70
  │       ╫═══▶ run_worker  [see Block C]  schema DIG_SCHEMA dig.py:14
  │       │
  │       ├─▶ not result.ok ──▶ continue  dig.py:71  ⟨skip row⟩
  │       │   (unlike merge: dig does not raise on worker fail)
  │       │
  │       ├─▶ cause/resolution not in enum ──▶ raise ValueError  :74,:76
  │       │
  │       ▼
  │     grounds empty?  dig.py:81
  │       │
  │       ├─ yes ─▶ force cause/resolution=undecided
  │       │         grounds="worker returned no grounds"
  │       │         dug_at=generation   dig.py:83
  │       │         (looked-at but unsettled; not "never dug")
  │       │
  │       └─ no  ─▶ payload cause/resolution/grounds
  │                 dug_at=generation   dig.py:90
  │       │
  │       ▼
  │     ─w─▶ [contradiction] same id, require_existing  dig.py:96
  │
  │
  ┌─ crosscheck  crosscheck_impl.py:76
  │     │
  │     «store» ─r─▶ latest("mechanism") excluding status==superseded
  │     │
  │     for lens in (implemented, missing, conflict)  :84
  │       │   IMPL_LENSES  crosscheck_impl.py:14
  │       │   sequential; NOT convene / NOT panel unanimity
  │       │
  │       ▼
  │     crosscheck worker  :89
  │       ╫═══▶ run_worker  [see Block C]
  │       │
  │       ├─▶ not ok ──▶ finding lens=unevaluated  :91
  │       ├─▶ findings not a list ──▶ unevaluated  :98
  │       │
  │       for each row  :108
  │         ├─▶ shape fail ──▶ unevaluated  :117
  │         │   (validate_object_list  [see Block C]; keep good rows)
  │         │
  │         └─▶ implemented AND where empty ──▶ downgrade to missing  :126
  │             (claim of coverage with no file:line is not coverage)
  │       │
  │       ▼
  │     rank  crosscheck_impl.py:72
  │       conflict < missing < implemented < unevaluated   RANK :19
  │       │
  │       ▼
  │     return findings list   NO ─w─▶ «store»
  │
  │
  ┌─ generate  synth.py:40
  │     │
  │     _load_views  synth.py:24
  │       «store» ─r─▶ sighting, mechanism, contradiction
  │       ValueError ──▶ re-raise "refuse to generate: …"  :36
  │     │
  │     for each non-superseded mechanism:
  │       section ## m-NNNNNN what
  │       quote each referenced sighting's span
  │     then ## undecided: open contradictions + dug/never dug
  │     │
  │     ▼
  │   [markdown text]   no LLM; fields only; no store write
  │
  │
  ┌─ validate  synth.py:84                          ⟨3⟩
  │     │
  │     «store» ─r─▶ mechanism, contradiction, sighting
  │     │
  │     ├─▶ ledger ValueError ──▶ unevaluated  :98
  │     ├─▶ empty ledger ──▶ unevaluated  :109
  │     │
  │     checks (any hit is a finding):
  │       cited m- id not in ledger
  │       cited k- id not in ledger
  │       ledger has mechanisms but document cites none
  │       quoted line not a ledger span
  │       quote outside a ## m- section
  │       quote not in that section's mechanism.sightings
  │     │
  │     ▼
  │   findings non-empty ──▶ fail
  │   findings empty ──▶ pass
  │
  │   CLI main  synth.py:156
  │     --check ──▶ validate(stdin)  EXIT pass=0 fail=1 unevaluated=2
  │     else ──▶ generate to stdout; refuse ──▶ fail
```

## Legend delta

NONE. Shared legend covers every edge used: control, block handoff, process
boundary, store read/write, three-valued mark, and early-exit branches.

## Left out on purpose

- PROMPT / MERGE_SCHEMA / DIG_SCHEMA / CROSSCHECK_SCHEMA / VERDICT_SCHEMA string
  bodies: static payload shapes, not control topology.
- DECISION_FIELDS, FINDING_FIELDS, CAUSES, RESOLUTIONS, TARGET_SKILLS, EXIT,
  RANK constants: value tables used at the gates already drawn.
- `_describe` merge.py:64: pure string formatting for the merge prompt.
- `lens_instructions` split/parse detail panel.py:35: file read of lenses.md,
  drawn as a title on the convene arms only.
- `build_prompt` panel.py:44: string assembly inside convene's per-lens path.
- generate's line-by-line markdown assembly (status/applies_to/prevents lines):
  deterministic formatting, not a branch.
- validate's regex constants MECH_ID / CON_ID / QUOTE / MECH_SECTION / ANY_SECTION:
  pattern tables for the checks drawn.
- synth `main` argparse-style argv handling beyond the --check / generate fork.
- Docstrings and comments that restate the asymmetry already drawn as edges.

## Could not place

- `panel_size` panel.py:31 and `PANEL_SIZES` panel.py:16 (`mechanism:4`,
  `contradiction:6`, `recheck:3`): defined and unit-tested, never called by
  convene, merge, dig, crosscheck, or synth. convene takes a `lenses` sequence
  and runs one member per element; size is not read from PANEL_SIZES.
- `open_contradiction` dig.py:46: drawn as a free entry, but no function under
  `scripts/` (including merge_sightings, which always returns
  `new_contradictions: []`) calls it. Production open path is absent; only
  tests and the skill prose name it.
- Second-vendor claude check described in SKILL.md after unanimous panel: not
  present in panel.py or merge.py. The injection point is `panel_runner`, but
  the default path is convene alone; the claude step is documentation, not code
  in this block.
- Crosscheck findings have no ledger kind and no append path: the stage returns
  a ranked list to its caller. Nothing in this block (or elsewhere under
  `scripts/`) persists those findings. Placed as a return edge with no store
  write; the missing consumer is outside F's topology.
# Block G: the read-only surfaces

Two independent readers of the append-only ledger. Neither writes. Neither
crosses the process boundary (no `⟦grok⟧`). Audit is a post-hoc detector with a
three-valued verdict; view is a throwaway YAML rendering of two kinds only.

Paths relative to `skills/search-methods/scripts/`.

## Two readers on the store rail

`audit` and `render` share no call edge. Both only read through Block D.

```structure
  independent entries (no edge between them)
  ┌─ main  audit.py:394              ┌─ render  view.py:28
  │  root = argv[1] or "ledger"      │  library only (no __main__)
  │  Ledger(root) ═══▶ [see Block D] │  «store» ─r─▶ [mechanism]
  │  print each finding              │            ═══▶ [see Block D]
  │  print "AUDIT: {verdict} (N)"    │  «store» ─r─▶ [contradiction]
  │  return EXIT[verdict]            │            ═══▶ [see Block D]
  │                                  │  for each rec:
  ▼                                  │    "- id: {rec['id']}"
  ┌─ audit  audit.py:211  ⟨3⟩        │    _block:20 selected fields
  │  also called after window close  │  _yaml_scalar:10  str/None/bool/other
  │  from run_window ═══▶ [Block A]  │  ─▶ one YAML string + trailing "\n"
  │                                  │  latest raises propagate (no catch)
  │  never ─w─▶ «store»              │  never ─w─▶ «store»
  │  never ╫═══▶ ⟦grok⟧              │  never ╫═══▶ ⟦grok⟧
  ▼                                  │
  (Drawing: audit path)              (ends: string returned to caller)

  «store»  ledger rail (Block D owns fold/append)
  ─ only these two surfaces read without writing ─
```

EXIT and load surface (audit only):

```structure
  EXIT  audit.py:24                 AUDIT_KINDS  audit.py:27
    pass        → 0                   ("sighting", "mechanism",
    fail        → 1                    "contradiction", "window")
    unevaluated → 2                   order fixed so findings stay stable
                                      [reject] is NOT loaded (see ledger below)
```

## Audit path: early exits then checks

Topology is short spine of unevaluated gates, then schema + consistency fan into
one `findings[]`, then only pass/fail. Unevaluated never comes from the final
return.

```structure
  ┌─ audit  audit.py:211  ⟨3⟩
  │  findings=[], os_errors=[]
  │
  ▼
  _precheck_paths  audit.py:35
  │  for kind in AUDIT_KINDS:
  │    path = led.path(kind) ═══▶ [see Block D]
  │    lstat: FileNotFoundError ─▶ continue (absent = empty later)
  │    lstat: OSError ─▶ os_errors "cannot read {path}: {exc}"
  │    exists but not is_file() ─▶ os_errors "…: not a regular file"
  │
  ├─▶ os_errors non-empty ─▶ ⟨unevaluated⟩  return os_errors
  │
  ▼
  _safe_latest  audit.py:55  ×4 kinds  (sighting, mechanism,
  │                                    contradiction, window)
  │  try led.latest(kind) ═══▶ [see Block D]
  │  ├─▶ ValueError|KeyError|TypeError|AttributeError
  │  │     ─▶ findings "{ExcName}: {exc}"; return None
  │  └─▶ OSError ─▶ os_errors "cannot read {path}: {exc}"; return None
  │
  ├─▶ os_errors non-empty ─▶ ⟨unevaluated⟩  return os_errors
  ├─▶ all four reads are None ─▶ ⟨unevaluated⟩  return findings
  │
  ▼  None → [] so a failed kind is empty for scoring (findings already hold it)
  empty?  (no sighting AND no mechanism AND no window AND no contradiction)
  │  contradictions count as content (not treated as empty)
  ├─▶ empty + findings ─▶ ⟨fail⟩     (one kind damaged, others empty)
  ├─▶ empty + no findings ─▶ ⟨unevaluated⟩  ["ledger is empty: nothing to check"]
  │
  ▼  non-empty content
  _schema_check  audit.py:184  ── then ──▶  generation + consistency
  │                                         (Drawing: finding classes)
  │
  ▼
  return ("fail" if findings else "pass"), findings
  │
  ├─▶ ⟨fail⟩   findings non-empty
  └─▶ ⟨pass⟩   findings empty
```

## Finding classes

Every arm below appends one string to `findings[]`. Drawn once; grouped by what
the code is checking. No arm writes the ledger. No arm calls a worker.

```structure
  ┌─ _schema_check  audit.py:184   (runs before any consistency check)
  │  never raises; damaged structure must not look like a sound ledger
  │
  │  each record, every kind:
  │  ┌─ _check_id_is_string  audit.py:87
  │  │  ├─▶ "id" missing ─▶ "missing required field id"
  │  │  └─▶ id not str    ─▶ "field id: expected string, got {type}"
  │  │       (_record_id:74 = rec.get("id"); _missing_field:78 helper)
  │  │
  ├──┬─▶ _check_sighting_schema  audit.py:102
  │  │     required present: generation, window, surface, id
  │  │
  │  ├─▶ _check_mechanism_schema  audit.py:107
  │  │     sightings: present, list, every item str
  │  │     status: present, str
  │  │
  │  ├─▶ _check_contradiction_schema  audit.py:136
  │  │     between: present, list
  │  │     cause / resolution: if present, must be str or null
  │  │     (absent is treated as null; not a finding)
  │  │
  │  └─▶ _check_window_schema  audit.py:166
  │        required: generation, window, state,
  │                  new_mechanisms, new_contradictions
  │        new_*: int or null  (_is_int_or_null:159; bool rejected)
  │
  ▼
  ┌─ _check_generation  audit.py:200
  │  _is_int_generation:30  (int and not bool)
  │  applied to: all sightings, windows, contradictions;
  │              mechanisms only when "generation" in rec
  │  ├─▶ bad ─▶ "record {id} has non-int generation: {gen!r}"
  │  └─▶ ok  ─▶ True (caller continues)
  │
  ▼  build sets (only str ids / valid gens participate)
  sighting_ids = {id for sightings with str id}
  referenced   = union of mechanism.sightings (str items only;
  │              bad shapes skipped; schema already reported them)
  window_keys  = {(gen, win) for windows with int gen + str win}
  complete_keys = subset where state == "complete"
  │
  │  ── referential ──────────────────────────────────────────
  ├──▶ dangling reference  audit.py:268-279
  │      mech.sightings ref not in sighting_ids
  │      "dangling reference: mechanism {id} cites {ref}"
  │
  ├──▶ sighting has no window record  audit.py:306-319
  │      (gen, win) of sighting ∉ window_keys
  │      "sighting {sid} has no window record for window … generation …"
  │
  ├──▶ orphan sighting  audit.py:320-323
  │      key in complete_keys AND sid ∉ referenced
  │      (partial/failed windows: unattached sightings are normal)
  │      message text says "and it is not a reject" but the gate is
  │      only `sid not in referenced`; [reject] is never loaded
  │
  │  ── admitted mechanism shape ─────────────────────────────
  ├──▶ empty prevents  audit.py:280-283
  │      status == "admitted" and not mech.get("prevents")
  ├──▶ empty applies_to  audit.py:284-286
  │      status == "admitted" and not mech.get("applies_to")
  │
  │  ── contradiction dig discipline ─────────────────────────
  ├──▶ resolved without cause  audit.py:325-330
  │      resolution ∉ (None, "undecided")
  │      AND cause ∈ (None, "undecided")
  │      "contradiction {id} is resolved but its cause is undecided"
  │
  │  ── empty-observation corroboration ──────────────────────
  └──▶ missing empty_corroborated  audit.py:337-389
         for each window with state == "complete":
           for each surfaces[name] dict entry:
             hits is positive int (bool excluded)? ─▶ skip
             empty_corroborated is True?            ─▶ skip
             any sighting matches gen/win/surface?  ─▶ skip
             any attempt.rejected positive int?     ─▶ skip
             else ─▶ finding
               "complete window {id} surface {name}:
                empty observation without empty_corroborated"
```

## What this block makes visible about detection vs gate

```structure
  write path (other blocks)              read path (this block)
  ┌─ close_window / append               ┌─ audit  audit.py:211
  │  window already on «store»           │  reads folded latest only
  │  ═══▶ [see Block A / E / D]          │  returns verdict + findings
  │                                      │  does not append, void, or reopen
  │                                      │
  │  run_window calls audit AFTER        │  detector: reports after the fact
  │  complete close ═══▶ [see Block A]   │  not a gate on the write path
  │                                      │
  └─▶ «store» ─ already written ─        └─ «store» ─r─▶ only
```

## Left out on purpose

- `if __name__ == "__main__"` shim at audit.py:403: boilerplate entry.
- Module docstring at audit.py:1 and view.py:1: intent prose, not a mechanism.
- Per-finding `print` loops in main and the run_window caller: I/O of results, not judgment.
- `json.dumps` inside `_yaml_scalar` for non-bool scalars: formatting detail of the render helper.
- Schema skip-on-bad-shape inside the dangling-ref loop (audit.py:271-275): guard that only avoids raise after schema already reported; not a separate finding class.
- Malformed surface / attempt entries skipped in the empty-corroboration loop (audit.py:350-351, 375-376): same "must not raise" guard, not a finding.
- Call-site exit collapse in `run_window` (pass→0 else→1): owned by Block A; audit's own EXIT stays three-valued.
- Full `SIGHTING_REQUIRED` / span_check / reject field rules: owned by Block D and Block B; audit deliberately checks a thinner schema on sightings (generation, window, surface, id only).

## Could not place

- NONE for mechanisms inside audit.py / view.py: every function and every findings.append arm is on the drawings above (helpers `_record_id`, `_missing_field`, `_is_int_generation`, `_is_int_or_null` sit under the schema/generation nodes that call them).
- Checked for dead code: no unused top-level name; `render` has no CLI but is a real library entry (tests import it); both files are pure readers.
- Explicit non-placement (scope, not orphan code): audit never loads `[reject]` despite RECORD_FILES carrying it in Block D; that absence is drawn as "not in AUDIT_KINDS" and as the orphan message's false "reject" wording, not as a separate reject-audit mechanism (there is none).
- Explicit detector limit (not a missing node): audit cannot see live acquisition, span verification, or worker envelopes; those paths never call into this block. It only sees folded ledger records after they exist.
