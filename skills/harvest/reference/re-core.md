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

## Stage 0: provenance and payload screen (blocking, every target)

A donor is untrusted code. You fetched it because someone pointed you at it, which is exactly the position an attacker needs you in. Screen before you dispatch a single deep lane and before you execute anything. This gate is mechanical: it runs on every target no matter how legitimate the donor looks, and "it has stars / a real README / a plausible purpose" is not a pass. A donor built to be adopted by an agent harness is a donor built to be read by you.

Three tiers, not a checklist walked in order. Tier 1 runs on every donor; tier 2 fires the instant tier 1 flags anything; tier 3 only weights the others.

Tier 1 ── always, no donor exempt. These are the only checks that fire on ORIGINAL malware, so nothing substitutes for them:

1. Payload inventory. List every non-source artifact: `git ls-files` (or `find`), then `file` on anything not plain text. Executables, `.dll`/`.so`/`.dylib`, installers, archives, minified or encoded blobs, stray logs. Then ask what a donor of THIS stated purpose needs a compiled binary for. A skill / plugin / config donor needs none, and a binary for the wrong OS needs explaining.
2. Lifecycle hooks ── everything that runs on install rather than on use: `package.json` `scripts` (pre/post/install/prepare) and `bin`, `setup.py`, `Makefile` install targets, `.githooks/`, CI workflows, container entrypoints. For an agent-harness donor add the surfaces that execute without a tool approval: `hooks/`, `monitors/`, plugin-declared MCP/LSP servers, `bin/` on PATH, and `!`-prefixed shell lines inside instruction docs, which run before the model reads the file.
3. Hidden-execution grep, whole tree: `powershell`, `-EncodedCommand`/`-enc`, `ExecutionPolicy Bypass`, `RunAs`, `WindowStyle Hidden`, `windowsHide`, `detached`, `curl`/`wget` piped to a shell, `base64 -d |`, `eval(atob`, `Invoke-Expression`, `rundll32`, `regsvr32`. Concealment is the signal: legitimate code has no reason to hide a spawn, discard its stdio, or swallow its errors.

Tier 2 ── lineage. Run it the moment tier 1 flags anything, BEFORE analyzing the flag itself. Lineage is not a detector, it is an analysis reducer: it turns "is this 2000-line tree hostile" into "read the diff this copy added", and turns a suspicion into a fact about who added what. Reaching for it early is what makes the rest of the screen cheap.

- Does the donor's claimed identity (`package.json` `repository`/`name`, LICENSE holder, README links) match where you actually fetched it? On a mismatch, fetch the real upstream and diff. Additions the upstream lacks ARE the attack surface; read that diff, not the tree.
- Direction is not given by age or endorsement count. Do not assume the older or better-starred side is authentic: a legitimate project may have recreated its repo, and endorsement can be bought. Establish direction from development history ── which side has commits that build the code incrementally, and which side received it in bulk. A tree whose entire content arrived in one upload commit is the copy, whatever the dates say.
- A donor with no upstream is NOT thereby cleared. Lineage catches impersonation, which is one subtype of attack; against original malware it is silent. "No upstream found" resolves nothing and never converts a tier-1 flag into a pass.

Tier 3 ── distribution shape. Target age against endorsement count, bulk-drop history, author identity. Inorganic popularity on a young target is a distribution boost, not a recommendation. This tier weights the others and decides nothing on its own.

Record a verdict before stage 1 runs:

- MALICIOUS ── any concealed execution path, or a payload the stated purpose cannot justify. STOP. Dispatch no lanes, execute nothing, ever. The deliverable becomes a rejection brief (what it impersonates, the chain, the artifact evidence, the hashes), the ledger entry is `verdict: malicious`, and you report to the owner immediately rather than burying it inside a normal brief.
- SUSPECT ── an unexplained artifact or hook, no confirmed chain. Resolve it before proceeding. Unresolved stays SUSPECT, and SUSPECT is treated as MALICIOUS for execution purposes.
- CLEAR ── proceed to stage 1.

A CLEAR verdict licenses reading, not running. See the execution rule in stage 2.

## Cheap classify, then deep-read only what earns it

Token cost is a first-class constraint. Two stages, models pinned:

1. Cheap skeleton classify (sonnet). Read only the skeleton (structure / entry points / schemas / test names / a coarse `git log` on hot paths) ── never the README as evidence. Emit a surface map: for each surface {name, evidence path, donor-candidate?, deep-read?}. Do NOT judge merit here ── "the mechanism is weak" is the deep-read's call; killing a surface on merit before reading its primary source throws away the artifact unseen. List the surfaces you are deliberately NOT deep-reading, with a one-line reason. No silent caps.
2. Deep-read (opus), only the donor-candidate surfaces. Read the actual artifact, not docs. Fan out with /orchestrate for breadth ── one surface per worker (depth, not bundling). Extract candidate invariants. When a behavior only shows at runtime (a flush race, a lock recovery path), static reading alone under-reports and running the donor is the only way to see it ── but execution is gated: only on a CLEAR stage-0 verdict, only the specific surface under study, never the donor's install or lifecycle path, and inside a throwaway sandbox with no access to the owner's credentials, keys, or home directory. If you cannot meet all four, read the surface statically and say in the brief what remains unobserved. An unrun surface is a gap in the brief; a run payload is an incident.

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
