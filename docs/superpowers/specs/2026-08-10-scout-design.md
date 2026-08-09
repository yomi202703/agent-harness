# scout — design

A light skill that runs **before** a design conversation, finds out where the
thing being built already lives, and lets what it finds attack the frame.

Name: `scout`. It goes ahead of the party and reports what is actually there.
The owner's phrasing for the idea was "grill me"; the grilling is the second
half and is real, but the questions are worthless unless something was found
first, so the search is what the name should carry. (`grill` vocabulary was
also deliberately dropped from the global instruction doc in `ade57f7`, so
reusing it would reintroduce a retired term.)

## 1. What should end

Designing something that already exists, in ignorance of where it exists.

Two failures, both observed in the task-agent build on 2026-08-10:

- the spec was drafted end to end **before** anything was searched, and the
  search then invalidated six of its decisions (§13.2 of that spec);
- the search that eventually happened only reached venues the controller
  already knew about, because the source list was whatever came to mind.

## 2. Where it sits

Before `superpowers:brainstorming`, not inside it. Brainstorming and
`agent-forge` are generative: they elaborate the frame they are handed. Neither
has a step that attacks the frame, so a wrong frame is elaborated precisely.

It is **not** agent-specific. Of the four owner interventions that made the
task-agent build correct, none were about agents:

| the intervention | what it attacked |
|---|---|
| いつ、タスクを貯めるんだ？ | a store with no writer |
| そいつどうやって起動するんだ。 | an agent with no window |
| 先にこういうのはxから検索したりgitからとるべき | designing before looking |
| 誰かのをパクった方が良い | building without checking for prior art |

## 3. Two stages, one hop

```
stage 1  route   ── ask X where this topic actually lives   → venues
stage 2  search  ── go to those venues                      → what exists
```

Stage 2's source list is **derived from stage 1**, not fixed. This is the whole
design. A fixed source list is the same defect as a fixed question list: it
finds what you already knew to look for.

ClawHub and `gh` are not sources of this skill. They are *stage 2 answers that
happen to be pre-known* for this machine's usual domain. For a topic outside
it, stage 1 supplies venues that no fixed list would contain.

**One hop only.** Stage 2 does not route onward to a third venue. More hops is
a research project, and this skill's only advantage is being cheap enough to
run before you are committed to anything.

### Evidence the routing stage works

Probed 2026-08-10, recorded in `skills/agent-forge/reference/runtimes/grok.md`
(`x-venue-routing`) with the raw run in `reference/raw/local/`.

Topic: making and selling 3D avatar models. Returned BOOTH, Jinxxy and Gumroad,
each with its own evidence — the `#booth_pm` hashtag, a `@BoothVRChat` announce
account, the exact phrasing sellers put in their bios — and split the
Japanese-language and English-language sides of the scene unprompted.

Two checks, because a venue list is exactly the shape that reads as
authoritative and cannot be falsified by reading it harder. BOOTH was named by
the owner *before* the probe ran, so it is a match against a known answer.
Jinxxy was unknown to the controller and was confirmed real by a route that
does not pass through the router (`WebFetch https://jinxxy.com/` →
"a creator-first marketplace for VR and VTubing").

**Crossing the language boundary is the highest-value property.** Neither an
English nor a Japanese keyword search surfaces Jinxxy for this topic. The
router does, because it is reading what practitioners say rather than what is
indexed.

## 4. Verification

Inherited from `agent-forge`, which already states the rule for its dictionary
and does not apply it to per-build search results:

> An entry whose provenance is `third-party` is background reading. Only
> `local-primary` and `vendor-doc` may ground a decision.

Applied here:

- **A venue is not established by the router saying so.** Every venue that
  survives into the report must be reached by a route that does not pass
  through the router — a fetch of the venue itself, a registry query, an
  authenticated API.
- **An X citation is checkable**, and therefore must be checked: x.com refuses
  a direct fetch with HTTP 402, but `publish.twitter.com/oembed` returns
  author, text and date unauthenticated (following a 301). An X post whose
  existence was not confirmed this way stays background reading.
- The failure this prevents is on record: the same build cited
  `github.com/openclaw/skills` from a web search, and it is a 404 by two
  independent routes.

## 5. Holes are reported, never softened

Taken verbatim in spirit from `seats`, which already enforces it:

> A dead seat is a hole. Never retried, never softened into an empty findings
> list.

For this skill:

- **`UNKNOWN` must be cheap to say.** A router that cannot say "X does not show
  me enough" will invent a venue. X over-represents what is discussed on X, so
  a practice whose practitioners are elsewhere routes *badly and confidently* —
  this is the skill's most dangerous failure, not its most likely one.
- **An unreachable venue is named as unreachable.** Closed Discords, paid
  platforms and login walls are ordinary. Silently substituting a reachable
  venue turns "we looked everywhere" into something that reads identically to
  "one leg was dead".
- **A source that was not run is listed as not run.** Three sources reporting
  nothing and four sources of which one never fired must not produce the same
  report.

## 6. Output

Not a document. Two things:

1. a **source table** — venue, how it was reached, whether it verified;
2. a **what-changed list** — the decisions this run altered, one line each.

For the task-agent build the second would have read:

- `LEAD_DAYS = 3` withdrawn; four independent implementations converge on
  multi-offset notification
- cron timeout policy added; a production deployment's README documents the
  failure mode
- base changed from self-built to `@ivangdavila/task-list`

**A run that changes nothing says so and is a success.** Three lines is a good
run; zero lines with a populated source table is a valid one.

## 7. Stopping condition

One pass. Stage 1, then stage 2 over what stage 1 named, then stop.

The recency window is an **argument with a default**, not a constant — the
owner set it to about two months for the task-agent build, and a constant here
would be the same unevidenced parameter this repository has already had to
withdraw once.

## 8. Success criteria

Visible:

1. Given a topic, produces at least one venue with a URL and per-venue
   evidence, or `UNKNOWN`. Never a venue with no evidence.
2. Every venue in the report was reached by a route that does not pass through
   the router.
3. Every X citation in the report was confirmed through oEmbed, or is marked
   background reading.
4. A source that was unreachable or not run is named in the source table as
   such.
5. Completes in one pass with no second routing hop.

Held out — not shown to whatever repairs this against the criteria above:

6. On a topic whose practitioners are **not** on X, it returns `UNKNOWN` or an
   explicit low-confidence marker rather than a confident wrong venue.
7. On a topic whose home is non-English, the non-English venue appears in the
   report, not only its English-language equivalent.

6 and 7 are the two the skill exists for. Optimising against them directly is
how they stop measuring anything.

## 9. Prerequisites

- grok, for stage 1. Its Build balance is a **weekly-replenishing quota, reset
  Saturday** (`d-ah-20260810-005`), so a mid-week 402 is expected. When it
  fires, stage 1 is a hole and the run says so — it does not silently degrade
  into stage 2 over a guessed source list.
- `WebFetch` and `curl` for verification. No API key is required for the oEmbed
  route, which is what makes X citations groundable at all.

## 10. Not in scope

- **Doing the design.** This ends where `brainstorming` begins.
- **Fetching material for `seats`.** That skill argues over material you
  already hold and deliberately carries no search.
- **Refreshing `agent-forge`'s dictionary.** The dictionary's research lanes
  refresh the *dictionary*; this is per-build and its output is not filed there
  automatically.

## 11. unslotted

- `xをrouterに別界隈に飛ぶのはありだと思いました` — recorded verbatim because it
  is the design, and because the phrasing carries something the section above
  may not: the router is a way *out* of the venue you already know.

## 12. Open

- **How stage 2 searches a venue it has never seen.** BOOTH, Jinxxy and a
  Discord are three different surfaces. Some have APIs, some have search pages,
  some have neither. This spec does not decide it; the honest first version may
  be that stage 2 reports the venue and its URL and stops, leaving the search
  to the human. That is still worth having — the venue was the part that could
  not be found any other way.
- **Bias measurement.** One topic has been probed. Completeness and bias of the
  routing stage are unmeasured, and criteria 6 and 7 exist to start measuring
  them rather than to assert they are satisfied.
