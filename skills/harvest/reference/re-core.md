# The RE core (shared by harvest and harvest-gh)

One discipline. The medium (git repo / closed app / web system / binary) only changes the front-end that locates the essence; everything after convergence is identical. harvest-gh and harvest both run this.

## The objective is fixed

Every run asks one question: what invariant can I adopt into the owner's harness/env? Not "what does this system do" ── "what can I take". This is baked so the owner never restates it. Two standing constraints follow:

- Adopt the invariant, name the mechanism, discard the implementation language. The donor's TypeScript/Rust/Go is scaffolding you throw away. What transplants is the rule it enforces (e.g. "every mutating CLI takes one lock-directory; a child persists preimages before touching a target and rejects rollback if the target changed later"). Name it in the owner's vocabulary.
- Proposal only. You produce a brief. You never edit the owner's skills/config.

## Where the essence lives (NOT the README)

A README is human-facing marketing. Classifying a donor from its README reads the layer built to persuade, not the layer that runs. Find where the essential information actually lives and read THAT:

- Structure + entry points ── the real skeleton: what modules exist, what calls what, where execution starts.
- Type / schema / protocol definitions ── the data model and the wire contract. These are the load-bearing shapes.
- Tests ── each test pins an invariant the authors decided mattered. Test names and assertions are a map of what must stay true.
- Commit history ── every fix is a scar: a mechanism that broke once and got pinned. `git log` on a hot file surfaces the invariants the hard way.
- Issues / PRs (when present) ── the "why". The design rationale the code cannot state.

The README may point you at a surface, but it is never the evidence. Evidence is the code, the schema, the test, the diff, the running behavior.

## Cheap classify, then deep-read only what earns it

Token cost is a first-class constraint. Two stages, models pinned:

1. Cheap skeleton classify (sonnet). Read only the skeleton (structure / entry points / schemas / test names / a coarse `git log` on hot paths) ── never the README as evidence. Emit a surface map: for each surface {name, evidence path, donor-candidate?, deep-read?}. Do NOT judge merit here ── "the mechanism is weak" is the deep-read's call; killing a surface on merit before reading its primary source throws away the artifact unseen. List the surfaces you are deliberately NOT deep-reading, with a one-line reason. No silent caps.
2. Deep-read (opus), only the donor-candidate surfaces. Read the actual artifact, not docs. Fan out with /orchestrate for breadth ── one surface per worker (depth, not bundling). Extract candidate invariants. When a behavior only shows at runtime (a flush race, a lock recovery path), run the donor to observe it; static reading alone under-reports.

No silent caps at dispatch either. Stage 1's skip list is not the only place a surface can die: the flagged set and the dispatched set are two different numbers, and the gap between them is where merit-killing actually happens, because dispatch is the step that costs money. Every surface stage 1 flagged `deep-read?` gets a lane or gets a logged reason. A dispatch-time reason may cite budget ("25 flagged, 8 lanes this pass, these 17 deferred") or a fact you verified, never an unread merit judgment about the surface's content ── "that looks like domain content / boilerplate / ceremony" is the deep-read's call, and it is the same rule stage 1 obeys, applied one step later. If budget forces a partial pass, say so in the brief; a brief that reads as full coverage when it was 8 of 25 is a false completeness claim.

Nor may a lane prompt narrow its own worker on content merit. Bundling several surfaces into one worker and telling it which to take seriously ("read the shape, not the content") is the same kill smuggled into the dispatch prompt. One surface per worker; the worker decides what earns attention once it has the artifact open.

The surface taxonomy is not a fixed checklist to copy from someone's write-up ── derive it from THIS artifact's structure. Common axes to probe (starter list, verify each against the real source, never adopt from a secondary summary): runtime/backend, configuration/plugin, storage & state, wire format / event schema, packaging / install surface, lifecycle (mutation / rollback / lock), permission & secret handling, and doctrine/prompt surface ── the model-facing prose itself (agent definitions, skill and instruction docs, review prompts) read WITH its revision history. When the donor is an agent harness, that prose is the product, not the packaging: a heavily-revised prompt is a distilled record of what did not work, and the systems axes above will route you around it. Absent an axis, say so; do not invent coverage.

## The transplant brief (the deliverable)

Three sections, always:

1. Adopt ── the invariants worth taking. Each: the mechanism named in the owner's vocabulary, the artifact evidence (file:line / commit / test / observed behavior) that grounds it, and a concrete adoption edit proposed for the owner's env. Proposal only.
2. Deliberately not adopted ── the other half of the deliverable, not a footnote. What you saw and chose to leave, and why. This is where the boundary of the transplant is drawn; a brief without it is half-done (see the opencode harvest, which named ten).
3. Verification ── if the owner adopts, how they confirm it holds (test, invariant check, live probe).

Taste rubric: read `~/.claude/DESIGN-OPINIONS.md` if present and use the owner's stated design convictions as the adoption-relevance bar (grounds the "worth taking" judgment instead of leaving it to an implicit prior). If absent, skip this step.

## Ledger every target

`python3 scripts/ledger.py` (`~/.claude/harvest-lib/ledger.jsonl`, non-committed state-lane).

- Before analyzing: `ledger.py seen <target> [ref]`. Already harvested at this ref → skip the full re-analysis and reuse the prior brief. Same target, newer ref → read the DIFF only (exit 3). New → full analysis.
- After analyzing: `ledger.py add <notes.json>` ── one entry per target: {target, ref, medium, adopted[], not_adopted[], confidence, brief}. The `not_adopted` list is what makes the boundary durable across sessions.
- `ledger.py recall <query>` answers "have I harvested this before, and what did I take/leave".

The ledger is a state trace (decay convention). When a harvest's conclusion deserves permanence, the owner sends it to the repo's decisions ledger separately ── the ledger is not that.
