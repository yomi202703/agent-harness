# The deep screen: three tiers before you read anything else

Lineage: this file is the port of `skills/harvest/reference/re-core.md`'s
"Stage 0: provenance and payload screen" section (the tiers, the verdict
semantics, the malicious-verdict deliverable) into gh-seek. harvest was
retired (2026-07-23); this file is the permanent home for that content
from here on, not a summary of it. What harvest lacked and this file adds:
`scripts/screen.py` automates tier-1 evidence collection so the reading
agent is not doing the payload/lifecycle/grep walk by hand every time.

## Why this exists

A candidate repo is untrusted code. It reached you because gh-seek's
discovery and vet stages pointed at it, which is exactly the position an
attacker wants an agent in. Screen before you read the candidate as a
donor and before anything from its tree is ever executed, imported, or
installed. This gate is mechanical: it runs on every candidate no matter
how legitimate it looks, and "it has stars, a real README, a plausible
purpose" is not a pass. The owner has cloned a malware repo once already.
This screen is the mechanism that must never let that recur, so treat
every rule below as load-bearing, not advisory.

## Three tiers, not a checklist walked in order

Tier 1 runs on every candidate. Tier 2 fires the instant tier 1 flags
anything, before you analyze the flag itself. Tier 3 only weights the
other two; it never decides anything on its own.

### Tier 1: always, no candidate exempt

These are the only checks that fire on ORIGINAL malware (not a copy of
something else), so nothing substitutes for them:

1. Payload inventory. List every non-source artifact in the tree, then
   ask what a candidate of this stated purpose needs a compiled binary,
   installer, archive, or minified/encoded blob for. A skill, plugin, or
   config candidate needs none, and a binary for the wrong OS needs
   explaining.
2. Lifecycle hooks, whole tree -- everything that runs on install rather
   than on use: every `package.json` in the tree (nested monorepo
   packages included, `node_modules` included -- a vendored install hook
   is itself suspicious, not noise to skip) for `scripts`
   (pre/post/install/prepare) and `bin`, every `setup.py`, `Makefile`
   install target, `.githooks/`, CI workflow, and container entrypoint at
   any depth, not the tree root alone: a monorepo's nested package (say
   `apps/web/package.json`) is exactly as live an install-time hook as one
   at the root, and a root-only check is blind to it. For an
   agent-harness candidate add the surfaces that execute without a tool
   approval: `hooks/`, `monitors/`, plugin-declared MCP/LSP servers,
   `bin/` on PATH, and `!`-prefixed shell lines inside instruction docs,
   which run before the model reads the file.
3. Hidden-execution grep, whole tree. Concealment is the signal:
   legitimate code has no reason to hide a spawn, discard its stdio, or
   swallow its errors. The authoritative pattern list `screen.py`
   implements verbatim is below; it is a machine-checkable subset of this
   broader concealment principle, not the whole of it -- an agent doing a
   manual tier-1 read still watches for the wider family (bare
   `powershell`, `RunAs`, `WindowStyle Hidden`, any shell piped from a
   download) even where no single substring match fires.

Tier 1 fires broadly by design. A real repo can trip the payload or grep
checks for benign reasons (a `dist/*.min.js` build artifact, a test
fixture that happens to contain a substring). A tier-1 flag is not a
verdict; it is what makes tier 2 mandatory. Do not wave a flag away
because it looks explainable -- resolve it via tier 2, on the record.

### Tier 2: lineage. Run it before analyzing the flag itself

The moment tier 1 flags anything, run lineage BEFORE you analyze the flag
in isolation. Lineage is not a detector, it is an analysis reducer: it
turns "is this whole tree hostile" into "read the diff this copy added",
and turns a suspicion into a fact about who added what. Reaching for it
early is what makes the rest of the screen cheap.

- Does the candidate's claimed identity (`package.json`
  `repository`/`name`, LICENSE holder, README links) match where you
  actually fetched it? On a mismatch, fetch the real upstream and diff.
  Additions the upstream lacks ARE the attack surface; read that diff,
  not the tree.
- Direction is not given by age or endorsement count. Do not assume the
  older or better-starred side is authentic: a legitimate project may
  have recreated its repo, and endorsement can be bought. Establish
  direction from development history -- which side has commits that
  build the code incrementally, and which side received it in bulk. A
  tree whose entire content arrived in one upload commit is the copy,
  whatever the dates say.
- A candidate with no upstream is NOT thereby cleared. Lineage catches
  impersonation, which is one subtype of attack; against original
  malware it is silent. "No upstream found" resolves nothing and never
  converts a tier-1 flag into a pass.

### Tier 3: distribution shape. Weights, never decides

Target age against endorsement count, bulk-drop history, author identity.
Inorganic popularity on a young target is a distribution boost, not a
recommendation. This tier weights the other two and decides nothing on
its own -- a clean tier-3 shape never overrides a tier-1/tier-2 finding.

## Verdict semantics

Record a verdict before treating the candidate as anything other than
untrusted bytes:

- MALICIOUS -- any concealed execution path, or a payload the stated
  purpose cannot justify. STOP. Read no further as a donor, dispatch no
  lanes, execute nothing, ever. The deliverable becomes a rejection brief
  (what it impersonates, the chain, the artifact evidence, path/line and
  hashes) and an immediate report to the owner -- not a note buried
  inside a normal gh-seek report. This is not optional and not delayed
  until a batch summary.
- SUSPECT -- an unexplained artifact or hook, no confirmed chain.
  Resolve it via tier 2 before proceeding. Unresolved stays SUSPECT, and
  SUSPECT is treated as MALICIOUS for execution purposes: nothing from
  the tree runs, imports, or installs while the verdict sits at SUSPECT.
- CLEAR -- proceed.

A CLEAR verdict licenses reading the tree as a candidate. It does not
license running it. `git clone` of a candidate repo is forbidden in every
gh-seek task regardless of verdict (see global-constraints.md); tarball
inspection stays read-only evidence collection, full stop.

## screen.py: automating tier-1 evidence collection

`scripts/screen.py` collects tier-1 evidence mechanically so the reading
agent starts from flagged facts instead of a blank tree walk. It never
assigns MALICIOUS/SUSPECT/CLEAR -- that verdict is the reading agent's
call, made from `flags.json` plus a look at the tree itself, exactly as
tier 2/tier 3 above describe. The script's job ends at evidence; the
ruling is always a human-legible judgment, never a script exit code.

Safety invariants (absolute, not configurable by a flag):

- Extraction is read-only evidence collection. Nothing fetched is ever
  executed, imported, or installed by this script or by the agent acting
  on its output.
- Extraction uses Python's `tarfile` with `filter="data"` (stdlib,
  Python 3.14) plus an explicit pre-extraction containment check on every
  member (including symlink/hardlink targets) -- belt and suspenders, not
  either alone.
- Any member whose path would resolve outside the destination directory
  is refused and the WHOLE tarball extraction is aborted, not just that
  member.
- Extraction is capped at 20000 members and 200MB of uncompressed
  content. A tarball that trips either cap is refused with a clear error
  -- and that refusal is itself evidence worth flagging to the owner, not
  a silent truncation.

Interface:

- `screen.py fetch <owner/name> --dest <dir> [--ref <ref>]` -- fetches
  the repo tarball via `/repos/{owner}/{repo}/tarball` (ghapi's token and
  rate-limit etiquette) and extracts it read-only into `--dest`.
- `screen.py flags <dir> --out flags.json` -- walks the extracted tree
  and writes:

  ```
  {"payload": [...], "lifecycle": [...], "hidden_exec": [...]}
  ```

  Each entry is an object naming at least `path` and `reason` (or
  `pattern`/`match` for hidden_exec hits); every list can be empty, and an
  all-empty result is evidence too (a clean tier-1 pass), not an error.

What `flags` covers, mapped to the tier-1 checks above:

- payload inventory: walks the tree, flags non-text files by suspicious
  extension (executables, `.dll`/`.so`/`.dylib`, installers, archives) and
  by a null-byte/non-utf8 sniff for anything else that reads as binary.
- lifecycle: every `package.json` in the tree, at any depth, `node_modules`
  included, for `scripts` (pre/post/install/prepare family) and `bin`;
  every `setup.py`, `Makefile` `install:` target, `.githooks/`,
  `.github/workflows/`, and Dockerfile `ENTRYPOINT`/`CMD` in the tree, at
  any depth; plus, at the tree root, the agent-harness surfaces `hooks/`
  and `monitors/`, and `` !`...` ``-style lines inside markdown anywhere
  in the tree.
- hidden_exec: grep, case-insensitive, over every non-binary file in the
  tree, for the authoritative pattern list below. This is the single
  source of truth for the grep list; `screen.py`'s `HIDDEN_EXEC_PATTERNS`
  constant is generated from and tested against this exact fence
  (`_dev/tests/test_screen.py`'s sync test fails if the two drift apart):

  ```hidden-exec-patterns
  powershell -enc
  ExecutionPolicy Bypass
  curl|sh
  base64 -d |
  eval(atob(
  Invoke-Expression
  rundll32
  regsvr32
  windowsHide
  detached
  ```

  `curl|sh` above is shorthand for "curl or wget output piped into a
  shell on the same line" (a regex, not a literal 7-character substring);
  every other line is matched as a literal, case-insensitive substring.

## What the agent still has to do

`flags.json` plus a look at the extracted tree is tier-1 evidence, not a
ruling. The reading agent:

1. Reads `flags.json`. Any non-empty list means tier 1 flagged something
   -- go straight to tier 2 (lineage) before forming an opinion about
   what the flag means.
2. Opens the flagged files in the tree directly (never trust the `match`
   snippet alone for a MALICIOUS-track decision; read the real file).
3. Records the verdict (MALICIOUS / SUSPECT / CLEAR) per the semantics
   above, in whatever ledger the calling task uses.
4. On MALICIOUS: stops immediately, writes the rejection brief, and
   reports to the owner without waiting for a batch summary.

An all-empty `flags.json` is still read by a human eye against the tree
before a CLEAR verdict is recorded -- tier 1 is necessary, not
sufficient; it cannot see a tier-2 impersonation or a tier-3 distribution
anomaly on its own.
