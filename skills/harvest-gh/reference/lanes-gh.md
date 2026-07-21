# Github deep lanes (opus)

The core's stage 2, specialized for git. Deep-read only the surfaces `classify.md` flagged as donor-candidates (`deep-read?`). Model = opus (judgment). Fan out with /orchestrate: one surface per worker (depth per surface, not bundling), each pinned to opus, never inheriting the session model, Fable NG.

Flagged and dispatched are two different counts. The core binds the gap: every flagged surface gets a lane or a logged reason, budget is a legal reason, unread merit is not, and a partial pass says so in the brief. Read that rule there; do not re-derive it here.

Read the actual artifact, never a doc or the README. When a behavior only shows at runtime (a flush race, a lock recovery path, a migration), static reading under-reports ── but you reach this stage only on a CLEAR stage-0 verdict, and running the repo stays bound by the core's execution rule: the studied surface only, never `npm install` / `make install` / the donor's own installer, sandboxed, no owner credentials in reach. Do not run a repo you have not screened.

## The four git evidence layers (github's value over generic RE)

A closed donor gives you the running behavior and maybe an on-disk store. A git repo gives you four evidence layers a closed app cannot. These are what makes the git front-end worth specializing:

- Commit history ── every fix is a scar. A scar is a mechanism that broke once and got pinned: the diff shows the exact invariant that was violated and the guard added for it. `git log -p --follow -- <file>`, and `git log --grep=fix\|race\|leak\|revert\|CVE` for the pointed ones. `git blame` a load-bearing line to reach the commit that introduced it, then read that commit's message and diff. The scar is often stronger evidence than the current code, because it names the failure the invariant exists to prevent.
- Tests ── pinned invariants. `classify.md` harvested the test names; here you read the assertions. Each test encodes a rule the authors decided must stay true; the assertion is the invariant in executable form. Prefer the test to the prose ── a test cannot lie about what it checks. Regression tests (named for a bug/issue number) are scars with a reproduction attached.
- Issues / PRs ── the design "why" the code cannot state. The PR that introduced a surface carries the rationale, the alternatives rejected, and the constraints discovered in review; the issue it closed carries the failure that motivated it. Pull them with `gh pr view` / `gh issue view` / `gh api` on the commit's associated PR. This is where "deliberately not adopted" candidates often surface ── the authors' own rejected approaches.
- The code ── the mechanism itself, read at the evidence path from the surface map. Extract the candidate invariant and name it in the owner's vocabulary (adopt the rule, discard the implementation language ── core rule).
- Model-facing prose, read WITH its revision history ── agent definitions, skill/instruction docs, review and executor prompts. Git makes this a first-class evidence layer: `git log -p` on one heavily-revised prompt file replays what its author kept having to fix, and what they REMOVED after trying it. For an agent-harness donor this layer is the product. Read the diffs as a sequence, not the current text as a snapshot; a rule that was added and later deleted is evidence the current file cannot carry.

Cross the layers: a commit scar → the test that pins it → the PR that explains why. An invariant confirmed across all three is high-confidence; one visible only in current code is a candidate to verify by running.

## Per-lane output

Each worker returns, for its one surface: the candidate invariant(s) named in the owner's vocabulary, each grounded in artifact evidence ── `file:line`, `commit` sha, `test` name, PR/issue number, or observed runtime behavior. No merit claim without a primary-source citation. If the surface turns out to carry no adoptable invariant, say so and why (feeds "deliberately not adopted").

## Converge into the core's brief

The lane outputs feed the core's 3-section transplant brief (defined in `re-core.md` ── do not redefine it here):

1. Adopt ── invariants worth taking, each with mechanism + artifact evidence + a concrete proposed adoption edit for the owner's env.
2. Deliberately not adopted ── surfaces seen and left, and why (the skip list from classify plus the lanes that found no adoptable invariant). Not a footnote ── it draws the transplant boundary.
3. Verification ── how the owner confirms each adopted invariant holds (a test to port, an invariant check, a live probe).

Then ledger the target (`~/.claude/skills/harvest/scripts/ledger.py add <notes.json>`) per the core.
