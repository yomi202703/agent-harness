# 2026-07-25 ── the `x-seek` skill: tracing a claim on X to its origin without the X API

## What was decided

`x-seek` is added as a skill (`skills/x-seek/SKILL.md`, registered for the codex
target).
It traces a claim on X back toward its origin and reports what the origin
actually said against what is circulating now.

The runtime shape is two pieces, not one.
A grok worker is launched carrying this skill and does the searching, because
grok has X search built in; a reviewer who cannot see X reads the report and
verifies every checkable fact against records outside X.
The skill is written for that reviewer, which is why it forbids paraphrase,
requires a URL plus handle plus second-resolution UTC for every cited post, and
requires the ladder of windows walked to be printed as evidence that a gap is
real rather than unvisited.

The skill body landed here as it was written and driven end to end against a
live target before this entry existed.
It was not redesigned at landing time; the single edit made to it, a removed
frontmatter key, is recorded below with its reason.

## Why this exists, and why the X API is deliberately avoided

The goal is cost and dependency avoidance: neither an X API contract nor an
xAI API key is taken.
grok's own X search is the substrate that replaces them.

That choice has one structural consequence, and it is a premise rather than a
defect: X search runs server-side and its results are consumed inside the
model's context, so what reaches the client is grok's prose plus whatever grok
transcribed by hand.
The first version of the design treated this as a hole to be plugged with the
API.
Since avoiding the API is the whole point, the order was backwards, and the
verification path became part of the structure instead: material usable for
verification exists only outside X (repository creation timestamps, paper
publication dates, official announcements), so verification lives with the
reviewer and is graded, never silently dropped.
Transcriptions that cannot be checked are kept at a lower grade rather than
discarded.

Distribution needs no new path.
At User scope grok adds `~/.grok/skills` and `~/.agents/skills`
unconditionally, and gates `~/.claude` and `~/.cursor` behind the skills compat
cells (`crates/codegen/xai-grok-agent/src/prompt/skills.rs:202-212`).
`~/.agents/skills/` is this repo's codex target root, so the root this skill
lands in is one of the two that need no gate, and the end-to-end run confirmed
discovery from there.
Hence `targets = ["codex"]` rather than a separate grok-side channel.

The claude target is not taken.
A Claude Code session has no X search tool, so it would list a skill whose body
opens on searching X and forbids leaving it, and an invocation there can only
dead-end.
Dropping the target costs no grok reach, because the codex root is one of the
roots grok discovers at User scope and the unconditional one, while the claude
root is scanned only when the claude skills compat cell is on.
Reachability was never what the claude target bought.
The precedent is the context-integrated research skills, which sit at
`targets = []` for the same reason: being registered is not a reason to put a
skill in front of a surface that cannot run it.

## What was verified from primary source, and what was not

Verified against the grok CLI source tree
(`~/harness/firstmate/projects/grok-build`, `SOURCE_REV`
`9b8d35b46d959c042ea9aa31cbbebbd1f0c5c527`), read directly rather than inferred:
the three collapsed premises and the one surviving premise below, each with the
file and line cited.

Verified against records outside X: the end-to-end origin ordering (a GitHub
repository creation timestamp against the earliest X post), and the circulating
numbers that could be re-measured today.

Not verified, and recorded as not verified:

- Whether grok's server-side X search rides the same degraded path as the
  third-party provider skill that documented the March 2026 degradation.
  The symptoms observed in measurement match that table, but the mechanism was
  not confirmed.
- Whether a worker invents an origin when the instruction omits explicit
  permission to answer "I could not trace this".
  Every measured run carried that permission, so there is no control group.
  The skill states the permission as a hard rule on the strength of the
  argument, not of a measurement.
- Pure reproducibility.
  No pair of runs with identical instructions was measured; the two routes used
  in measurement differ in instruction shape.
- The existence of any individual post, which cannot be checked from outside X
  at all.

## Three premises that collapsed under verification

1. The date window is not reachable from `grok -p`.

   The first design built its window ladder on the `toolOverrides` wire
   contract, which does carry a real content-date window for `x_search`
   (`crates/codegen/xai-grok-sampling-types/src/tool_overrides.rs:1-17`,
   `SearchDateBound` with `fromDate`/`toDate`), and whose per-sub-tool
   capability declaration is sent in `initialize`
   (`crates/codegen/xai-grok-shell/src/agent/mvp_agent/acp_agent.rs:6-20`,
   where `x_user_search` and `x_thread_fetch` are declared `false` because they
   do not honor the cutoff).
   The only entry to that window is the ACP `session/prompt` `_meta`, and the
   headless path inserts exactly three keys there: `verbatim`, `outputSchema`,
   and `screenMode`
   (`crates/codegen/xai-grok-pager/src/headless.rs:1085-1100`).
   No flag corresponding to a date bound exists anywhere in the shell or pager
   sources.
   The older `SearchParameters` request body carries `from_date` / `to_date` as
   well, but `search_parameters` is `None` at every construction site in the
   CLI: `sampling-types/src/types.rs:127`, `types.rs:153`,
   `sampling-types/src/conversation.rs:2175`, and
   `xai-grok-sampler/src/client.rs:2065` (the field itself is declared at
   `types.rs:85`).
   The `until:` behaviour that measurement did observe is the server
   interpreting the query string, an undocumented path, so the ladder had been
   resting on a mechanism the CLI never sends.

2. Raw posts never reach the client, and neither do machine-readable citations.

   `return_citations` exists
   (`crates/codegen/xai-grok-sampling-types/src/types.rs:667`) but belongs to
   the same never-sent `SearchParameters`.
   On the render side the split is explicit: in
   `crates/codegen/xai-grok-pager/src/acp/tracker.rs`, the `XSearch` branch
   (`:1736-1760`) reads only the sub-tool name and `input.query` and writes
   them into the block's query label, while only the `WebSearch` branch
   (`:1761-1804`) ever populates `block.citations`.
   The consumer matches: `collect_citation_links` scans `WebSearch` and
   `WebFetch` blocks only
   (`crates/codegen/xai-grok-pager/src/app/agent_view/mod.rs:2182-2205`).
   So there is no opening through which grok can be made to return sources
   structurally; sources exist only because the skill orders them transcribed.

3. X search itself degraded in March 2026.

   Around 2026-03-05, X degraded parts of search, documented as an X-side
   change rather than a provider-specific one in a third-party provider skill
   read during the prior-art sweep
   (`~/research/gh/x-research-agents/screen/dorukardahan__twitterapi-io-skill/dorukardahan-twitterapi-io-skill-6904bad/SKILL.md:204-240`).
   Day-granularity `since:` / `until:` cap at roughly 7 to 20 results
   regardless of real volume, and search pagination is broken and returns the
   same page again; `since_time:` / `until_time:` (UNIX seconds),
   `within_time:Nh`, and user-timeline paging are unaffected.
   This is a third-party record, not grok source, and the note above about the
   unconfirmed mechanism applies.
   It is nonetheless the premise with the largest effect on the skill: covering
   a period means walking a ladder of disjoint bounded windows, because
   pagination cannot do it, and a cap-shaped hit count has to be reported as
   truncated rather than exhausted.

## The one premise that survived

`--disable-web-search` does not disable X search.
`XSearch` is added unconditionally when backend search is on, while `WebSearch`
requires the web-search config, and a test fixes that behaviour:
`hosted_tools_only_xsearch_when_web_search_disabled` in
`crates/codegen/xai-grok-agent/src/builder.rs:2392-2408`.
Closing the web and keeping X is therefore a supported operation, which is what
lets a run be pinned to X alone.
Two traps sit next to it and are not the same mechanism: narrowing `--tools`
drops `x_search` silently, so the real stop valve is
`--disallowed-tools x_search`, and X search is disabled entirely on some
models by a server-side roster, so the model must be pinned and each run
checked for whether search actually ran.

## Two retractions the measurement rounds made against their own first version

Both are recorded inside the second measurement round's own ledger, which was
corrected rather than rewritten, and both are part of the honest record here.

- The second round's headline score of 0 out of 3 traceable origins is not a
  measurement result.
  Its topic-selection condition included "a claim everyone repeats without
  citing a source", which is close to synonymous with "pick claims that have no
  single origin", and the selection output had already self-declared all three
  as muddy before measurement began.
  A second flaw compounded it: the stated "no paper" precondition was broken in
  two of the three cases, so what was actually tested was claims anchored
  outside X, which is a case the design already types as an external origin.
- "A single run's floor is not the index's floor" was retracted as unproven.
  The first version had treated it as established and used it to justify both a
  fixed ladder and an asymmetric merge rule.
  Re-reading the source runs showed the two runs did not actually disagree:
  one pair converged on the same date once a single adoption criterion was
  applied (a 10-month gap that was a question-form versus assertion-form
  criterion difference, which the run itself had declared), and the other pair
  differed in the opposite direction from what had been written, the backward
  route reaching 5 months deeper rather than the forward route reaching 8
  months deeper.
  The conclusion survives, but on different ground: the result cap is decided
  server-side and can be neither observed nor set, there is no seed to pin, and
  a rate-limited retry gives up after two attempts, so run-to-run floors move
  for tool reasons rather than measurement reasons.

A third correction rides with them and is worth keeping visible: "nothing
originates downstream" was wrong.
Product claims propagate from the author, but criticism, audits, and invented
numbers are born downstream, which is why the origin verdict has four values
and not three.

## The end-to-end result

One full pass was run before landing: skill placed where grok discovers it,
worker launched, report returned, verification done on the reviewer side
against records outside X.

- Origin ordering was confirmed against a record outside X.
  The repository was created at 2026-02-01 07:16:15 UTC and the earliest X post
  found was 2026-02-01 07:50:47 UTC by the implementer, 34 minutes 32 seconds
  later, so the order is right and the shape matches the earlier round's three
  cases (10 minutes, 24.6 hours, 43.3 hours).
- A frozen number was caught by the drift table.
  The origin said "around 4,000 lines, less than 1% of the original"; the
  promotional text still says 4,000 lines while the feature list has grown, and
  independently measured contributor and fork counts far above launch scale
  support the reading that the number froze while the product kept moving.
- Three downstream-invented claims surfaced, none of them in the author's
  words: a replacement narrative about a rival project, a zero-click email CVE
  claim, and adoption-effort claims ("10 minutes", "pip install") that differ
  from what the author said.
- The absence of a correction was reported as a finding, as the skill requires,
  rather than passed over in silence.

Two operational findings came out of the same run and are already reflected in
how the worker is driven: a headless request that opens with a slash invocation
was cancelled at two turns, reproducibly, while naming the skill in prose ran to
completion; and the USD figure the CLI prints is not out-of-pocket money, so the
gate that matters is wall-clock time per run, not cost.
The report also volunteered a checklist of items to verify outside X, which the
two-piece design needs and the skill had not asked for.

## Scope of this change

Documentation and configuration only.
No runtime code, no scripts, no tests.

The design plan and the four measurement records that back this entry are not
added to this repository.
`_dev/` and `skills/*/_dev/` are both ignored here (`.gitignore` lines 5 and 8),
so they cannot be tracked in this tree, and their placement is handled
separately.

## The one edit made to the landed skill, and why

The skill body is otherwise byte-for-byte what was written and driven end to
end.
One frontmatter block was removed, and it was a genuine cross-vendor conflict
rather than a typo, so it is recorded here rather than passed over.

As written, `SKILL.md` carried a `when-to-use` key.
grok's skill discovery reads that key as a first-class field
(`crates/codegen/xai-grok-tools/src/implementations/skills/discovery.rs:408`
and `:538`, rendered as the `Use when:` label), so it was not stray text.
The skill-creator validator this repo shells out to
(`~/.codex/skills/.system/skill-creator/scripts/quick_validate.py`, reached from
`scripts/skillctl.py:157-171`) allows only `allowed-tools`, `description`,
`license`, `metadata`, `name`, so it rejected the key; and `harnessctl install`
raises on any validation error (`scripts/harnessctl.py:653`).
The effect was not a warning: with the key present the skill installed on
neither surface, including the grok-facing one it was written for, and five
`tests/test_e2e_harness.py` cases errored on the raised install.

Ruled: drop the `when-to-use` block, leave `name` and `description` exactly as
written.
The concrete failure that decides it is the blocked install, which costs the
grok surface the whole skill rather than one label.
The cost of the drop is close to zero, because `description` already carries
every trigger phrase (`who said this first on X`, `where did this claim come
from`, `what is circulating about X on X`, `trace this back on X`) and grok
reads `description` on the same discovery path.
The two alternatives were rejected on their own terms: moving the text under
the allowed `metadata` key keeps the words but loses the field grok reads, and
widening the repo-side validation means changing `skillctl.py` or the external
validator, which is runtime code and outside a documentation-and-configuration
change.

## Gates

Run in the landing worktree, which has no CI:

- `registry.toml` parses and resolves `[skills.x-seek]` to `skills/x-seek` with
  target codex.
- `python3 scripts/skillctl.py validate --all` exits 0, reporting 29 skills
  valid with no findings.
- `scripts/seams.py` reports `no_orphan_skill`, `no_parked_variant`, and
  `registry_sources_exist` all ok.
- `scripts/check_ascii_width.py` exits 0 on the skill and on this entry.
- `python3 -m unittest discover -s tests`: 155 tests, OK.

Not installed from here.
The skill reaches the codex surface only on the next
`python3 scripts/harnessctl.py --machine mac-main install`, which is the
standing post-pull rule in `AGENTS.md`.
