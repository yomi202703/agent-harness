# supersession pass (residue)

Loaded by rika-chan for the supersession pass, on the scope the `supersession` port request names. Find what still assumes a superseded world, classify how to treat it, then act only where the current truth is unambiguous. The evidence model is "it points at a world that no longer exists": the inverse of reachability's "nothing references it".

Lenses (collect candidates):

- Dangling reference: a registration, link, import, or path pointing at something that was deleted.
- Git deletion or rename still grepped live: history removed or renamed X, and grep still finds the old form.
- Git metadata residue: a fully-merged branch still present, a worktree whose branch is gone, remote-tracking refs for deleted remotes: VCS-layer residue no file grep sees. Candidate feeds: `git branch --merged`, `git worktree list`, `git fetch --prune --dry-run`.
- Version-duplicate or deprecation marker: `foo_old`, `v2`, commented-out blocks, 旧 / deprecated / `TODO(remove)`.

Governance ledgers (TODO, decisions, failures) are not re-authored here. This pass sweeps code/file/git-metadata residue. When a residue candidate is itself a governance doc, two masks hold:

- `archive/` is out of scope: frozen-old by design.
- A decisions entry is never a deletion target: the ledger is append-only; the residue is the artifact an old decision produced (old code or file), not the entry text.

Four-way classification (every candidate gets one before any action):

- delete: no current use and no preserved value.
- rewrite: a current-snapshot doc (a README or design note) describing an old world: update it to current. Governance ledgers stay out of this pass.
- redirect: a live reference to a renamed or moved target: re-point it to the new side.
- preserve: old but load-bearing: a compat alias, migration shim, old API / CLI / env name, negative or regression test, golden file or fixture, changelog, or anything an external consumer reads. Never auto-delete these.

Truth-oracle gate (decide which side is current; runs parallel to the reachability pass's proof):

- Name the concrete new side that superseded the candidate. If none can be named, it is not supersession residue: leave it, or hand a pure orphan to the reachability pass.
- Confirm the new side is current via executed / entrypoint-reachable code (strongest for behavior), the latest decisions entry, or the git scope the router handed in.
- Warm path: when that git scope shows the candidate was just superseded, act without waiting for full oracle agreement. Act only on a candidate that already survived the four-way classification, so preserve / redirect / rewrite are carved out first. A live consumer still present means incomplete removal (breakage), not residue: surface it, do not clean it.
- Cold path (old accumulated residue, not in this scope): act only when the new side is named, a strong oracle confirms it current, no oracle contradicts, and the governance mask passed. Otherwise present, do not act.
- Invariant: never remove anything an oracle proves is currently load-bearing, however old it looks. An oracle conflict (code does B, the latest decision says A) is itself a finding: surface it with an explicit direction hedge {stale_a | stale_b | uncertain}: resolve to a side only when an evidence oracle decides it, stay uncertain (present, do not act) otherwise. Every candidate carries the named evidence (which oracle, what it showed), never a bare "looks superseded".

Live use is wider than AST references: string literals, prompt and markdown mentions, glob or convention-based loading, shell / CI / manifest paths, and cross-repo use all count. Failing to prove use is not proof of residue.

Report the pass's 未観測 count with its breakdown, zero included. What it counts here:
- A candidate left in place because no concrete new side could be named. The gate above already turns this into a non-action; the count is what makes the non-action visible instead of silent.
- A candidate on the cold path whose oracles neither confirmed nor contradicted, so it was presented rather than acted on.
- A residue class the pass cannot reach at all: cross-repo consumers, and use expressed only in a surface this run did not read.
Under `rika.py` the removed identities that something live still names arrive as candidates, one per identity: a deleted or renamed-away path (searched as itself, without its extension, and by its basename only when no tracked file still carries that basename), a definition no tracked code still defines or binds, and a flag or environment-style name no code file still carries. `hits` shows the live lines. A hit counts as live only where it uses the name: in code a call, an import or an attribute of the module it came from, outside comments, strings and files that bind the same name; in prose a backticked name or a call; never in `_dev/` drafts other than `_dev/scripts`, a dated or changelog file, or under a history heading. A definition re-added in another file and a path matched only through a common basename are screened; `screening` gives the counts and the run directory's candidate file lists them. The first two kinds above are a candidate's `unobserved` disposition when the candidate was generated, and the orchestrator counts it; a residue you found yourself, and the third kind, go in `extra_unobserved`.

## Sweeping a removed name
A removed identifier's spelling can be live vocabulary one layer over. Before sweeping a name, open the decision that removed it and read what set was actually removed, then enumerate the adjacent layers that share the spelling (tone, register, macrostructure, genre, status enum), and sweep only the difference. A word-level replace across a repository deletes the neighbours' live vocabulary, and the code keeps compiling.

Run `git grep <name>` before removing anything. Live TODO, STATUS and working docs that point at a thing are real dependencies, while decisions entries pointing at it are append-only history and stay untouched.

A rename or removal leaves its explanatory comments behind. After moving a UI tab, a function, or a feature, grep the same file's header comments: CSS preamble, the lines above a section, a function's opening block. Tests stay green because the code still works.

A validator that checks declarations does not check consumption. A package gate that confirms `tokens.css` declares its tokens says nothing about what the components `var()`, and `var(--undeclared)` resolves through its fallback or degrades to an invalid value rather than throwing, so the package passes while the page renders bare. Placing a contract and making the tree speak it are two pieces of work; doing only the first leaves a silent difference.

## Before removing, before shipping
Touching a script that carries a CLI means starting one of its subcommands once, for real. A dispatcher wired with the wrong argument name fails at invocation while unit tests that call the pure functions directly stay green, and the SKILL.md step that names the command ships broken.

Removing a skill whose `_dev/` is gitignored means counting what is inside `_dev/` first. Looking only at the tracked side lets `git rm` take an append-only ledger that exists nowhere else.

Adding a fixture or a case means adding the line that registers it, in the suite index or the case list. A file placed and not registered leaves the denominator unmoved and the gate green over a specimen it never ran.

A deletion in the working tree gets checked against the ledger before C0. Deleted is not the same as retired: a durable surface with live references can be sitting in a pending deletion, and the repair is `restore`, never a commit.

Moving a repository through cloud sync loses `.git` loose objects and refs, and the history does not come back. Transport with a bundle or a clone.

## Provenance before blame
A file under `~/.claude` is not necessarily the owner's. The gitignore drops everything at that root, so there is no history and nothing on the surface to ask. Before reading duplication, a dangling reference, or a docstring that disagrees with the code as a defect of this repository, consider that something arrived from outside carrying its own context: verbatim upstream duplication and upstream's own dangling plan references both read exactly like local rot. Ask whose defect it is before writing that it was fixed.

A missing path is rarely a single rot. A predecessor layout (sibling modules, a repository before it was split) can persist across a wide surface, with the referring list, the assumed comments and the `sys.path` injection all pointing at the same era. Decide which generation the residue belongs to before repairing one instance of it.

Oracles for this repository's own provenance: the competitive-research clone under `/private/tmp/agent-harness-research-*/`, and the pre-refactor shapes under `~/.local/state/agent-harness/transactions/*/backups/`.

A provenance error is corrected by appending to decisions, never by editing the entry. Whether to add an attribution is the owner's call.

## The source index
The index lives at `_dev/sources.md` (gitignored). It carries two things only: what came from where, and whether it was taken or passed over. It does not carry what was changed, because that rots at the next edit and the index then lies; git holds the diff.

On meeting something that came from outside, check the index. On finding an outside artifact the index does not list, add it.
