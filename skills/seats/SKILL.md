---
name: seats
description: Open and rank multiple CLI reviewers with different reasoning roles over one existing question; use for parallel verification, refutation, or corroboration, not debate or unattended research.
---

# seats

You are already doing the work. This opens seats beside it: several CLI
workers, each given one role, one reasoning mode, and one thing it is not shown.
You keep the work, you keep the merge, and you rank what comes back. The seats
do not decide anything.

Every seat runs at a model and effort pinned in `scripts/runtimes.py` and
enforced by its launcher, never left to the host. A panel is read by comparing
seats to each other, so a seat that quietly drew a different model turns a
disagreement about the question into an artefact of the dispatch. Choosing a
runtime is therefore choosing a model, and the run has to say which:
`--runtime <name>`, or `SEATS_DEFAULT_RUNTIME` in the environment. There is no
fallback. A fallback is a decision nobody makes again, and the one that was
here sent every unnamed seat to a plan that was being cancelled. Unset, the
dispatch refuses and prints the table.

A seat's entry names no vendor. It names a role, or nothing at all: fifteen of
the seventeen omit the key and take `default`, `refuter` asks for `contrast`
because the seat whose job is to kill the other seats' claims is where one
provider's breadth stops substituting for independence, and `outside` names
`chatgpt` outright because that product is the seat's whole point. Which
runtimes exist, what each can do, and what the roles resolve to, is one table:
`scripts/runtimes.py`. A plan is added or cancelled in one row, and a plan on
its way out is marked there so no role picks it: it still runs when something
names it, and the day it stops answering no run changes, because nothing was
reaching for it uninstructed.

Two vendors is the floor, and as of 2026-09-21 it is also the ceiling: the
reachable plans are one OpenAI and one Anthropic, so `contrast` resolves into
the same family as the session reading its findings. That still buys what the
refuter is for ── a different model, trained and tuned elsewhere than the
seats it is killing ── and it does not buy the stronger thing the word
independence suggests. Say "two vendors" when reporting a panel, not
"independent", and do not read agreement between the refuter and the main
session as corroboration.

When a runtime is unreachable ── an exhausted balance, an outage ── the
catalogue is not edited. Every seat pinned to it moves for that run only:

```bash
python3 $S/dispatch.py --briefs briefs.json --dest "$DEST" \
  --substitute-runtime <from>=<to>
```

The substitution is a flag rather than a default, so a run that used it says so
in its own command line, and each seat's file records what actually ran ── a
row naming the runtime that was meant to run would break the one thing the rows
are read for. It costs what the substitute's row declares: a runtime with no
per-tool allow list over-grants a read-only seat relative to its catalogue
entry. Report a substituted run as a fallback run.

## No stop point

You choose the seats, dispatch, rank and report in one pass. Nothing here waits
for a yes, and there is no escalation to raise: the owner asked for the run, and
the seat set is the part of it you are the one qualified to decide.

State the set before you dispatch anyway ── one line naming the seats, the
count, and what each is not shown ── then dispatch in the same turn. That line
is a record, not a request. It is what makes a run readable afterwards while it
is still cheap to interrupt, and writing down why these seats and not others is
what stops a reflexive default four.

The choice is now checked by you alone, before the line is written. Three things
the owner used to be able to catch and no longer can:

- the set answers THIS question rather than the starting-point list below
- no brief carries your hunch, which comes back wearing a seat's name and is the
  one leak nobody can find after the fact
- `plan.py` accepts the set ── run it and read the answer instead of assuming
  the caps are clear; a writing set names each worktree with `--seat-cwd
  id=<path>`, because `--cwd` is the tree under review, not the seat's

A write run has no stop point either. Writing seats work in worktrees you cut
and the merge stays yours, so the pause that belongs to changing a tree belongs
to the merge and to the rules the session already follows there, not to seats.

## Hard rules

- A seat is a scope, not a title. If you cannot say what a seat is NOT shown,
  it is not a seat. `catalog.py` refuses an entry whose `withhold` is empty for
  exactly this reason.
- Depth 0. A seat never opens seats. A failure inside a nested spawn cannot be
  attributed to a seat, and a panel you cannot attribute is not a measurement.
  This one is enforced mechanically: the launchers with a tool allow list pass
  one that maps to no subagent primitive,
  and the codex launcher takes its route from codex-ops (a seat that cannot
  get one is a hole).
- A dead seat is a hole. Never retried, never softened into an empty findings
  list. Both make a seat that never ran read as a seat that looked and found
  nothing, which is the misreading this whole skill exists to prevent.
- `findings: []` is a real answer and must stay cheap to give. A seat that
  cannot say "nothing here" invents something instead.
- Copying a readonly seat is refused. It redraws the same distribution and sells
  correlation as independence. Copying a writing seat is allowed: that is a
  bake-off, and you pick the winner. One exception: a seat in the
  `independence` group may form a panel, of 1 or 3 and nothing else, so a
  majority exists and cannot tie. `plan.py` holds all of this and will tell you.
- A first-wave panel carries `external`, and `plan.py` and `dispatch.py` both
  refuse one that does not. Every other readonly seat reasons about the bytes
  this repository already has, so a panel without `external` can establish only
  that the tree agrees with itself. It was the reflexive default this file has
  warned about in prose since the beginning and nothing refused: measured
  2026-10-01 over every loop directory under `~/.claude/seats-rounds`, n=20
  loops and 281 rounds, `external` appears in none of them while all four of
  `coldread, assumption, attacker, citation` appear together in 17, and ten of
  the seventeen seats have never been dispatched at all. Count the directories,
  not `registry.json`: `close` pops the row, so the registry holds the live
  loops and not the record. A run may omit it with `--without-external
  "<reason>"`, which
  the run then carries in its own command line the way `--substitute-runtime`
  does; a bare flag with no reason is refused too. A second-wave dispatch is
  exempt, because `outside` and `completeness` take `findings` as material and
  there is no first wave there to be one-sided.
- A withhold is not the only axis, and it is the weaker one. A first-wave
  panel of two or more inspection seats must be able to assert something other
  than a quoted line, and `plan.py` and `dispatch.py` both refuse one that
  cannot; `--without-evidence-mix "<reason>"` states the narrowing in the run's
  own command line, and a bare flag is refused the same way. Measured
  2026-10-01 over every ledger under `~/.claude/seats-rounds`, n=3228
  findings: 3137 are `text_at`, 97 percent, against 72 `url_resolves`, 12
  `command_result`, 5 `count_relation` and 2 `symbol`. Of n=915 seat
  instances, 751 reached no subject another seat on their panel did not also
  reach, median exactly 0.000. That duplication measurement is the whole of
  the rule's support, and it is worth saying what is NOT: the first
  verifiable-mode run was read here as the panel and one unwithheld worker
  scoring the same 4 of 5 on the same defects, and that reading is withdrawn
  (d-ah-20261001-200228 superseding d-ah-20261001-181856). It came from a
  hand re-score the ledger then rejected as not derivable; under `locus_of`,
  the ruler the code ships, the panel scored 3 of 5 and the baseline 1 of 5 at
  n=5 key items, which `wilson_verdict` does not resolve until about n=30.
  So nothing measured yet says four seats return one seat's answer. What is
  measured is that seats differing only in stance reach the same subjects, and
  that is what this rule is for.
- The catalogue check is the weak half, and the ledger holds the other. Having
  a tool is not using it: the four seats carrying `grep` produced n=1198
  findings between them and not one search assertion, and `execute`, whose
  whole reason to exist is running a command, produced 46 findings and no
  `command_result`. Only `outside` used what it was given, 72 of its 74. So
  every run now prints an `unused capability` block naming each seat that
  carried `grep`, `shell` or `web` and asserted nothing from it. It is not a
  hole -- the seat ran and its findings are real -- it is the narrower fact
  that the panel paid for a capability and got a reading a `read`-only seat
  would have given. Choose the next panel against that block, not against the
  catalogue's `tools` line.
- Merging is yours. Seats never co-edit one file, and no seat merges another's
  work.

## Choosing the seats

Read `reference/seats.md`. Seventeen seats in six groups: independence, breadth,
evidence, gap, corroboration, build. Five inspection seats is the default ──
four chosen for the question plus `external`, which every first wave carries;
the caps are 12 inspection and 3 writing, counted as separate budgets.

Starting points by what the work is. `external` is in each first-wave row
because the rule above puts it there, not because the row's question is about
the world:

- implementing something ── `attacker`, `repro`, `assumption`, `reach`,
  `external`
- deciding a design ── `refuter`, `backward`, `analogy`, `external`
- investigating a claim ── `citation`, `primary`, `execute`, `coldread`,
  `external`
- taking stock of a tree ── `enumerate`, `reach`, `domain`, `external`, then
  `completeness`
  as a SECOND dispatch. Unlike the other three rows this one is not a single
  wave: `completeness` reads what the others returned and cannot share their
  briefs.json. See "The second wave".
- checking a finished panel against the world ── `outside` as a SECOND
  dispatch, on the ChatGPT desktop app. Same shape as `completeness`: it reads
  wave 1's findings with the seat names stripped, and returns per finding
  whether a live source confirms it, contradicts it, or cannot reach it.

These are starting points, not templates. Pick for the question in front of you
and say in one line why those seats and not others. That line is the one you
write immediately before dispatching, and it is the only account of the choice
anyone will get.

## Readonly or write

Default is readonly: every seat reads, only you change the tree. Three seats
carry `shell` in the catalogue -- `execute`, `repro` and `analogy` -- and all
three are limited to commands that do not mutate the target tree; `repro`
writes its tests to the scratchpad. Only `execute` and `repro` may assert a
`command_result` (verify.py COMMAND_SEATS), so a command `analogy` runs is
evidence you read, never evidence the verifier checks.

A write run is opt-in and needs a git repository. In this repository a writing
seat's cwd is a farm lane worktree and integration goes through the farm
(d-ah-20260906-005). Write `contracts/<lane>.toml` (`owned_paths` = the skill
directory the seat may touch; `forbidden_paths` = `docs/decisions/**`,
`contracts/**`, `harness/farm/lanes.jsonl`, `registry.toml`; `acceptance` = the
skill's test discovery, `scripts/skillctl.py validate --all`,
`scripts/render_harness.py --check`) and commit it by path. Open the lane
with:

```bash
python3 harness/farm/open_lane.py <lane> --worktree ~/harness/lane-<lane> \
  --contract contracts/<lane>.toml --independent-of <every open lane>
```

Put that worktree as the seat's `cwd` in briefs.json:

```json
[{"seat": "implement", "brief": "...", "cwd": "~/harness/lane-<lane>"}]
```

The seat runs inside that directory. After it lands, commit inside the
worktree by pathspec. Create the receipts directory first, then write
receipts:

```bash
mkdir -p _dev/farm/receipts/<lane>
bash harness/verify/run.sh --out _dev/farm/receipts/<lane>/<name>.json -- <acceptance argv>
```

Then `bash harness/farm/integrate.sh <lane> --repo <repo> --check-only` and the
real run. Never a hand merge in the main tree.

`plan.py` refuses a writing seat with no `cwd`, a `cwd` that is not a git
worktree, two writing seats sharing one, a `cwd` on an inspection seat, and a
`cwd` that sits inside the tree under review (same worktree, a tracked nested
path, a path at or under a submodule gitlink, a path inside the repository
common dir, or a cwd that encloses the run root — the nested-worktree case
where the seat would write above the tree under review). A sibling worktree is
accepted; the main tree is refused only when it encloses the run root, not
merely because it is the main tree. The guard exists because a writing seat
inside the tree under review moves the run root's rev, and every `refuted`
becomes `unverifiable:tree_moved`. A repository that has no farm still cuts a
sibling with `git worktree add ../seat-implement-1 -b seat/implement-1`.

If the writing seat's work lives inside a submodule, cut its worktree outside
the superproject (for example
`git -C R/smod worktree add ../../seat-smod-1 -b seat/smod-1`), not under the
gitlink: every cwd at or below a tracked submodule is refused.

Inspection seats stay readonly even in a write run. The refuter especially: a
seat that can change the thing it is judging is no longer judging it.

## Writing the briefs

Each brief has a common part and a seat-specific part.

Common: the question, the paths in scope, and what counts as done. Keep it
short and keep it neutral. Anything in the common part is shown to every seat
identically, so a framing you put there is the one thing all of them share ──
a long common part is how a panel becomes one mind in several costumes. If you
find yourself writing which part is suspicious, or which answer you expect, or
which file to start with, that belongs in no brief at all.

Seat-specific: the reasoning mode, the material it is given, and what it is not
shown. This is where the seats stop being copies of each other, so it should be
the part you spend time on.

Every seat returns the same shape, and the launcher enforces it:

```json
{"findings": [{"assertion": {"type": "text_at", "path": "...", "line": 26,
                             "text": "..."},
               "significance": "...", "kind": "..."}],
 "looked_at": ["path", "..."]}
```

`assertion` is required and may be `null`; `significance` and `kind` must be
non-empty strings, or the seat is a hole. An
assertion that is wrong for its own type is not a hole -- it is one
`malformed` row in the ledger. `looked_at` is optional.

The six types and the fields each one requires. Put this in the common part
verbatim: a brief that paraphrases it is how a panel spends its findings on
the vocabulary instead of on the question.

| type | required | optional |
|---|---|---|
| `text_at` | `path`, `line`, `text` | `line_end` |
| `symbol_present` / `symbol_absent` | `scope`, `symbol` (3 chars or more) | `match` |
| `count_relation` | `scope`, `pattern`, `relation` (`==` `!=` `<` `<=` `>` `>=`), `value` | `unit` (`matching_lines` default, or `matches`, `matching_files`), `match` |
| `command_result` | `argv`, and `expect_exit` and/or `expect_contains` | `expect_stream` |
| `url_resolves` | `url` (http or https, public host) | `expect_status` (2xx default), `text` (a needle in the body) |

Three of these are worth saying out loud, because each one used to come back
as a verdict about the seat rather than about the assertion:

- `text_at` takes `path`. The other file-scoped types take `scope`, and it is
  required, not optional.
- `text_at` matches its text inside ONE line. `line_end` widens the range
  searched, not the unit matched, so a quote spanning lines is refused as
  `malformed:text_multiline`. Quote one line.
- `pattern` and `symbol` are fixed strings -- every search runs
  `--fixed-strings`, and `match` only decides whether the string is bounded
  as a word (`word`, the default) or matched anywhere (`substring`). A
  pattern that looks like a regex and carries no `match` is refused as
  `malformed:pattern_looks_like_regex` rather than counted literally. Say
  `match` when you do mean the backslashes.
`{"findings": []}` is a complete, valid answer. Say all of that in the common
part, and say what counts as evidence for this question: without that, seats
put their reasoning in the significance field and the ranking step has nothing
to cut on.

Every seat is withheld two things by default, and you never write them into a
brief: the other seats' existence and results, and your own hunch about where
the problem is. The hunch is the important one. Handing it over turns a panel
into an echo, and you can look at your own suspicion yourself once the seats are
out.

The catalogue's `tools` line is enforced at launch: a seat has the capabilities
its entry names and no others. Its `material` line is not enforced by anything
and is your instruction to yourself about what to put in that seat's brief.

Do not write "use your grep" into a brief. `dispatch.py` appends that itself,
to every seat whose catalogue row admits more than `text_at`, and the text is
built from the row alone: which assertion types the seat may write, that an
unused capability is named in the ledger, that `{"findings": []}` is still a
complete answer, and that an invented assertion comes back `refuted` under the
seat's own name. Writing your own version puts a second, differently worded
instruction in one prompt, and a brief that leans on it starts saying where to
look -- which is the hunch, arriving by the one door nobody checks. A
`read`-only seat's brief is passed through untouched.

A pack is chosen from the common part or not at all. If naming it takes
knowledge that is not already in the question, the paths in scope and what
counts as done, then naming it states where you think the problem is, and the
seat hands that back wearing the domain's authority. A pack the material itself
implies ── the language, the format, the standard the tree already declares ──
leaks nothing, because every seat is looking at that same thing. A pack chosen
for the problem you suspect is the hunch under another name, and stays out.
Picking one problem-level pack and calling it neutral does not survive the test,
and neither does running several to avoid picking: `plan.py` refuses to
duplicate a readonly seat, so there is no panel of domains to hide the choice
in.

Hand a pack as text in the brief when it is short, or as one exact path when it
is long. `domain` carries `read` without `grep` or `list`, so a path it cannot open is a
path it cannot go looking for: check it exists before you dispatch, or the seat
returns nothing and nothing is indistinguishable from having looked. `analogy`
carries `shell` and can find a moved pack itself, which is the one case where
that check is not load-bearing. Its catalogued material `scar-dict` is
`~/.claude/scar-dict/`, which does not exist on this machine -- hand that seat a
pack explicitly or expect it to have nothing to reason from. Keep a pack to vocabulary, conventions and known traps.
Templates, procedures and checklists turn the seat into a reader of its pack,
and a recital has the shape of an answer without being one.

That permission is for a pack, not for the subject. A pack is background the
seat reasons with; the subject is what it reasons about. A tooled seat is
handed the coordinates of its subject -- the paths, the revisions, the names,
the range -- and never the material itself. Paste the subject and the seat has
nothing left to open: it answers from the brief in one turn, and the launcher
is right to score that a hole, because a worker that did not look did not do
the work its tools were for. Measured 2026-09-13, run `seats-docer`: `coldread`
(catalogue: `read`) received 24,567 characters against roughly 6,300 for each
of `execute`, `citation` and `refuter` -- the fifty subject items plus two
lines of surrounding source on each side -- and scored `ok: false` with hole
`single-turn reply from a tooled seat (num_turns=1): worker answered without
looking - hole, not an empty finding ...`.

## The second wave: completeness and outside

`completeness` and `outside` read the other seats' findings, so neither can
run in the same wave as the seats it reads. Each is a second dispatch and
waits for nothing either: build its brief from what wave 1 returned and send
it. They ask different questions of the same material ── `completeness` asks
what the panel did not look at, `outside` asks what the world says about what
it found ── and share one briefs.json.

```bash
python3 $S/dispatch.py --briefs briefs.json --dest "$DEST"          # wave 1
# then build wave 2's brief from what landed in $DEST
python3 $S/dispatch.py --briefs briefs-2.json --dest "$DEST"        # wave 2
```

Strip the provenance before you hand the findings over: both seats withhold
which seat produced which finding, so they judge the material rather than
weighting by source. Concatenate the `findings` arrays, drop the seat names, and
say how many seats produced them and how many were holes. A hole is a gap in
the material it is judging, and it needs to know.

`outside` runs on runtime `chatgpt`: the owner's signed-in ChatGPT desktop app
through `skills/chatgpt-app` (launcher `scripts/chatgpt.py`, which reaches it
through `scripts/chatgpt_client.py`, a link into that skill), a consumer
product with a search layer the agent CLIs do not carry. What that costs is
on the row, not hidden: no tool allow list (the launcher refuses any seat
whose tools reach past `web`), no model pin (`resolved_model` records
`chatgpt:<model>/<effort>`), no `cost_usd`, no `session_id`, and no token
count. How the app is reached, instances, effort and exit codes: chatgpt-app SKILL.md. Its findings are counted, not
read: a web-only seat asserts `url_resolves`, and `verify.py` fetches the URL
itself and judges the status and the needle.

## Running it

```bash
S=~/harness/agent-harness/skills/seats/scripts
DEST=<scratchpad>/seats-<topic>

python3 $S/catalog.py check                      # the catalogue is well formed
python3 $S/catalog.py list                       # the seventeen seats
python3 $S/plan.py citation attacker external    # the set against the limits
python3 $S/plan.py citation attacker --without-external "<reason>"
python3 $S/plan.py implement --seat-cwd implement=<worktree>
python3 $S/dispatch.py --briefs briefs.json --dest "$DEST" --runtime codex
```

`--runtime` is the one thing no default answers for you. It names the runtime
every `default` seat and the baseline worker run on, and with it the model and
effort that runtime's row pins; `refuter` still resolves `contrast` off that
vendor. `SEATS_DEFAULT_RUNTIME` holds the standing answer where the flag is
left off, and the run announces what it resolved to before any worker starts:

```
[seats] runtime codex (openai)
[seats] contrast refuter: grok (xai)
```

Read the second line. `contrast` is table order among the off-vendor rows, so
it lands wherever that leaves it, and the seat whose job is independence is
the one to check by eye rather than assume.

`briefs.json` is `[{"seat": "<id>", "brief": "<text>"}, ...]`, one entry per
seat, in the order you want them numbered. Repeat a seat id only for a writing
bake-off. A writing seat also carries `"cwd": "<its worktree>"`, and `plan.py`
refuses a writing seat without one rather than let it run in the main tree.
The CLI check for that rule is `--seat-cwd id=<path>`, which feeds the same
`validate(cwds=...)` path `dispatch.py` already uses; `--cwd` on `plan.py` is
the tree under review (default `.`), the same role dispatch gives it, not the
seat's worktree. `plan.py implement` and `plan.py implement --cwd <the lane>`
both still exit 1, and that is not a verdict on the worktree.

`dispatch.py` writes one JSON file per seat into `--dest` and prints a row per
seat as it lands. `SEATS_PARALLEL` (default 6) bounds concurrency. It exits
non-zero if any seat is a hole, so a run with holes is not green.

Each seat's file carries its `cost_usd`, `session_id`, and `tokens` alongside
the payload. That is what makes a run auditable afterwards: the catalogue only
ever said a role, the row says the runtime that answered, and the session id is
the run's.

After every seat has landed, dispatch also writes `ledger.json` into `--dest`
and prints one fixed screen to stdout: a header (mode, seats landed, holes,
cost, token cliff), a `refuted` section listing every kill, and a seats table
with per-seat rates. `uniq` is the share of a seat's subjects no other seat
named, so five readers of one small file legitimately all read 0.00 while
pairs still differ. The screen is arithmetic over the ledger -- no model
summarises it. Read the `refuted` section first; the rest of the ranking is
still yours.

### What each seat was allowed to do

Containment is recorded from both sides, because either alone can mislead.

Each seat row carries `deny_rules`: the deny rules its dispatch passed. These
are the containment, not the tool allow list -- measured, one bad token voids
the whole allow list and hands the worker every tool the CLI has, while a deny
rule binds and survives the blanket approval a local config can turn on for
every run whether a dispatch asks or not.

Read them for what they are. Measured 2026-08-14: a bare prefix is never
validated, so a misspelled rule exits 0 and protects nothing; the vocabulary is
claude's tool names (`Bash`, `Write`, `Edit`, `Read`, `Grep`, `Glob`,
`WebFetch`, `NotebookEdit`), not the CLI's own filter names; and a
pattern-scoped rule blocks only that literal shape -- a worker denied
`Bash(rm *)` said so and deleted the file with `unlink`. The `Bash(...)` rules
stop the accidental path, not a determined one, and seats that need a shell
still have one. The containment that holds for those is the cwd.

Depth 0 is not a deny rule, and briefly was one here. That grammar has no
subagent prefix at all, so the `--deny Agent` shipped on 2026-08-13 was inert
-- a worker under it spawned a subagent. The route that is measured to stop
the call is `--disallowed-tools Agent`, appended unconditionally by the one
launcher that has it, even for a seat that names no tools, because the
allow-list route cannot cover that seat.
The codex launcher's route is whatever codex-ops' client passes, on every dispatch. The launchers emit no deny
rules beyond that one argument, and their rows say so by recording
`deny_rules` empty rather than an unverified claim. A seat whose row is empty
-- the refuter always, because it is off-vendor by design -- is contained by
its cwd and its brief, nothing else. Read a panel's containment off the rows,
never off this page: which launcher has which route is a per-runtime fact and
the rows are where it is recorded.

The run-level `runtime_environment` records what those rules landed in, keyed
by launcher directory and captured before any worker starts. It matters
because rules nobody at the dispatch site wrote load anyway: the operator's
own settings resolved 86 permission rules in this repo against 40 elsewhere on
the same machine, and no switch removes them. The screen prints one `env` line
per root, naming the runtime that reported it. `null` means no runtime that
can report its own configuration ran and nothing was attempted -- not the same
fact as a capture that ran and found nothing, and the ledger keeps those
apart.

### Mode, answer key, baseline

Mode is mechanical on the presence of `--answer-key`. Pass a JSON list of
assertions the panel should find and the run is **verifiable**: the ledger
records recall against that key and the screen prints it. Omit the flag and
the run is **judgment**: the same verifier still runs, the same `refuted`
section still prints, but there is no key and the screen refuses to invent a
recall figure. That refusal is the feature. The key's
sha256 is frozen into the ledger at dispatch time so it cannot be edited after
the results are read.

Recall is scored by LOCUS, not by subject, so every `text_at` in the key needs
an integer `line` and the loader refuses one without it. Write `line_end` where
the defect spans lines: that span is what decides whether a seat quoting a
neighbouring line found the same thing, and it comes from the key rather than
from a tolerance the code invented. `subject_of` stays the coarse agreement
relation that `pair_metrics` and `unique_subject_rate` read; `locus_of` is
recall's own (d-ah-20261001-200228). Why this is not a detail: the first
verifiable-mode run on this machine recorded panel 5 of 5 and baseline 5 of 5,
and the same results under the locus relation are panel 3 of 5 and baseline 1
of 5. The tie was the ruler.

**There is no precision figure, in either mode** (d-ah-20261001-204529). A key
lists what MUST be found; it does not list everything true in the paths in
scope, so held-on-key over held-total measures the key's length and not the
panel's aim. The run above held 115 assertions against 5 key items -- a
ceiling of 0.04 -- and printed 0.06, which reads as a panel that was 6 percent
right. What the screen prints instead is the two counts, `on key 7 of 115 held
assertions`, and the sentence saying why there is no ratio. The quantity that
does say whether an assertion was right needs no key at all and is already per
seat: `refut` in the seats table, refuted over held plus refuted.

What the key's size still decides is whether recall reaches a verdict. The
Wilson comparison against the baseline does not separate 0.60 from 0.20 until
a 24-item key, so a five-item key returns `pending` whatever the panel does.
The screen now says that figure out loud beside the pending verdict -- `at
these rates a 24-item key decides it` -- so a run that showed nothing hands
the next key a size instead of a shrug. `key_size_for_separation` computes it
with the rates held exact, because rounding them to whole findings separates
at 21, goes back to pending at 23, and would hand out a target a longer key
fails.

`--cwd` is the verification root, and it silently decides how much of the run
is verifiable at all. A `path` is judged by where it lands, not by how it is
spelled: relative or absolute, what counts is whether its realpath is inside
that tree, so an absolute path naming a file in the root resolves and one
naming anything else is `unverifiable:out_of_scope`. It was the spelling until
2026-10-01, and that cost half the mechanism's output -- 1601 of 3159 scored
findings out of scope, 1552 of them naming a file inside the root the verdict
itself recorded (d-ah-20261001-135440). Two spellings are still refused before
anything is resolved: a leading `~`, because nothing here expands it, and a
`path` that is a URL, which resolves as a root-relative filename and comes
back **`refuted` / "file not found"** -- the most alarming verdict the ledger
prints, for a seat that did nothing but cite the web. That verdict is now
charged to the seat only when the root has shown it can be read: a missing
path under a root where NO asserted path resolved is
`unverifiable:file_missing`, because a run pointed at the wrong directory and
a seat that invented a citation are indistinguishable one assertion at a time
and separate at the root. Measured 2026-10-02 over every ledger, n=421 rounds
and n=3633 scored rows: all n=84 `file not found` verdicts ever recorded came
from the nine rounds of one loop where nothing resolved at all, and n=192
rounds resolved at least one path, so the kill stays available wherever it has
ever been earned (d-ah-20261003-083729). The one
case it declines to judge is a round whose only file-scoped claim is the
missing one: that is `unverifiable` with no corroboration either way. An
external source is
asserted as `url_resolves`, and only by the seats whose sole tool is `web`
(`external`, `outside`; verify.py URL_SEATS): the verifier GETs a public URL
once, follows up to `URL_MAX_REDIRECTS` redirects, and holds on the expected
status and the `text` needle. A redirect leaving the public internet is
refused before the request is made (`unverifiable:out_of_scope`, detail
`redirect_to`), because the host check judges the URL the seat wrote and a
redirect is a destination it did not write. The needle is matched ignoring how
either side wraps -- literally first, then with the whitespace on both sides
collapsed -- so a quote carrying the line break of its own output is not
`refuted` for it; `detail.needle_match` says which form hit. `primary` (read,
web) is refused on purpose, since a seat that can read the tree could carry
what it read out in a URL. Before dispatching, check that
every seat's material lies inside `--cwd`; stage copies there if it does not.
Every assertion is judged against that tree,
and seats with no explicit `cwd` in their briefs entry also launch there. The
default is `.`, which is why a run started from the right directory can look
fine until it is started from somewhere else.

`--baseline PATH` runs one extra worker with no withhold and no seat-specific
brief -- the common part alone -- outside the catalogue and outside plan.py's
caps. It is not a seat (`seats N/M` ignores it) but its row sits in the same
table, and its spend enters the cost and cliff lines. `--baseline-runtime`
picks its runtime; left off, it takes the run's chosen runtime. In verifiable mode the screen also prints
a Wilson CI comparison of panel recall against the baseline
(`passed` / `failed` / `pending` / `n/a`); in judgment mode that comparison
is not reported, because there is no key to compare on. `n/a` means the
baseline was a hole (dead worker), so no comparison is possible.

`--no-sandbox` does NOT mean "run it without a sandbox". It acknowledges that
`command_result` cannot be sandboxed on this host, and every `command_result`
then verifies as `unverifiable:no_sandbox` instead of running. Passing it to
get commands checked achieves the exact opposite.

Even without it, `command_result` is verified only when the program is one of
`rg`, `git`, `ls`, `cat` (verify.py DEFAULT_ALLOWLIST) with a per-program flag
allow-list, and `dispatch.py` exposes no way to extend that set. `git grep` is
in that set: an exact string at a revision -- `git grep -F -l -e <string> <sha>
-- <pathspec>` -- is assertable, which `rg` cannot express because `rg` reads
the working tree. Two flags are not: `-O`/`--open-files-in-pager` runs a pager
and `--textconv` runs a configured filter, and both stay refused. A third run
(2026-09-13, 48/50) was this form, refused because `grep` was missing from
`GIT_READONLY` and `-F`/`-l`/`-e` from the flag list; those are in now. An
`execute` seat measuring anything with `python3`, `bash -c`, `find` or `wc`
still returns `malformed:command_not_allowed` for every finding -- measured
2026-09-12, 20/20 and 28/28 on two runs. Treat that seat's output as evidence
you must read yourself, and do not read the malformed count as a verdict on
its work.

```bash
python3 $S/dispatch.py --briefs briefs.json --dest "$DEST" \
  --cwd /path/to/tree \
  --answer-key key.json \
  --baseline common.txt
```

## Rounds: the same seats until they return zero

A reviewer loop is not a sequence of throwaway dispatches. The seats that opened it are kept, every landing is counted by a script, every finding gets a disposition before the next round, and the loop ends when a round moves the plan no further -- either because those same seats return `findings: []`, or because nothing they returned was worth folding. `scripts/rounds.py` is that ledger and `scripts/rounds_gate.py` is the Stop hook that refuses to let the session stop while the ledger says there is work. Both are mandatory for any loop longer than one dispatch (owner ruling 2026-09-02: eleven fresh generations were run at ~$12 each because the session read "converged when a fresh reviewer returns []" as "fresh reviewers are the test", and re-derived the same refuted claims seven times).

```bash
R=$S/rounds.py   # $S as above; ~/.claude/skills/seats is a symlink to it
python3 $R open --plan <path> --seats refuter,coldread,reach,citation \
  --brief-file <shared> --brief-file-for refuter=<f>    # once; registers the run root (the plan's repository, unless --cwd says otherwise)
# every named seat needs a brief: `open` exits if one has neither --brief-file (the `*` fallback) nor its own --brief-file-for
python3 $R run                        # resume each seat on a resumable runtime in its own session with the diff; digest brief for a runtime that cannot resume; dispatch, land, count — exit 1 while not zero
python3 $R run --fresh                # every seat as a fresh process with base brief + digest (the pre-2026-09-02 form; for a runtime comparison, not for saving)
python3 $R disposition --ids r1-refuter-0,r1-refuter-3 --as folded  --note "what changed"
python3 $R disposition --ids r1-coldread-2             --as refuted --note "primary-source evidence"
python3 $R disposition --ids r1-attacker-1             --as declined --note "risk accepted, and why the fix costs more"
python3 $R count                      # the mandatory line: "... — NOT ZERO. DO NOT STOP" / "— converged" / "— STOP AND ASK THE OWNER"
python3 $R status            # or: pause --reason / resume / close --reason
```

- The count comes from the seat files, never from the session's reading of them. A hole (dead seat, malformed payload, missing seat) is never zero.
- `run` refuses while any finding has no disposition, and refuses while a round is in flight. Dispositions are `folded` (the draft changed), `refuted` (evidence named), `declined` (the finding is granted, and answered by accepting the risk rather than by growing the plan), `owner` (design choice handed up). A note is required on every one, and a `declined` note under 40 characters is refused: it is the one disposition that closes a true finding while changing nothing, so the note is the whole record of what was traded.
- **Converged is the plan standing still, not the panel falling silent.** A seat returns zero about the bytes in front of it, so one fold anywhere writes a diff that gives every already-silent seat something new to read: a clean zero from N seats can only land on a round that folded nothing. `count` therefore reports converged on any landed round with no holes where every finding is dispositioned and none was folded, and prints what settled it (`0 folded (3 declined, 2 refuted) — converged: the plan did not move`). Measured 2026-09-24 across all 17 loops in `~/.claude/seats-rounds`: 2132 folded against 65 refuted and 16 owner, so 96.3% of every finding ever raised was answered by making the plan bigger -- which made the next round's surface bigger. Without `declined` a true finding had no other answer, and the doc-ops loop reached zero at round 37, took a fifth seat at round 38 as grill-plan prescribes, and had not closed 17 rounds later at 5400 lines. Items handed to the `owner` stop the loop too, under their own sentence: no round can move a question only a person can close.
- A seat keeps its memory by being resumed, not by re-reading. From round 2 on, a seat whose runtime is `resumable` in the table is continued in the session it opened (measured 2026-09-02 on both such runtimes: the session id survives, earlier turns are recalled) with a brief that carries only its own previous findings with their dispositions and the unified diff of the plan SURFACE since its last read -- the plan file and its companion directory `<topic>/`, kept as `r<N-1>/plan.snapshot.md` and `r<N-1>/plan.snapshot.d/`; measured 2026-10-02 on one real surface, the .md alone was 35 per cent of what the seats read (d-ah-20261002-010656). Where the runtime's row names a compaction variable, a resumed dispatch pins it at that runtime's `COMPACT_PERCENT` (only on the resume branch, so round 1 and every `--fresh` seat run without it; codex is 90, measured against its 272k window -- see codex-ops' `reference/codex-manual.md` §10, and note that a percentage borrowed from another runtime is a different amount of room) so the CLI compacts the resumed context itself under its own token cliff; a runtime with no such knob needed none at nine rounds. A seat whose runtime cannot resume gets the base brief plus the digest: older rounds collapse to counts, refuted items survive one line each so they are never re-raised, and the previous round is listed in full with its dispositions. Nothing else from the transcript reaches any seat; the ledger on disk stays append-only.
- Measured 2026-09-02 (TDF audit, four seats, nine rounds): resuming cut a round from $22.99 to $4.24, and the one seat still opened fresh was 60% or more of every round's cost until it was resumed too ($1.09 against $5.38 to $8.29). Resumed seats still found what fresh ones did ── in one round three of them converged independently on a defect the previous fold had introduced. The prompt cache is cold on resume, so the saving is the re-reading the seat skips, not cache hits; a resumed brief that re-pastes the plan gives it back. About half of what a fresh reviewer raises is ripples of the previous fold, so grep the plan for every identifier a fold touches before dispatching the next round. Full table: `reference/rounds-resume.md`.
- Converged = the seated reviewers return zero on a round with no holes. A fresh-seat probe after that is an owner-paid extra, not the criterion: the seats that opened the loop are expected to close it.
- **The digest is bounded, and it was not.** A seat whose runtime cannot resume is sent the whole digest every round, so the digest's size is that seat's whole working condition. Each retained note is capped by what the seat needs from that disposition (`SETTLED_NOTE_CAP`: refuted 160 characters, declined 300 because a declined item needs the terms or the seat re-raises it correctly forever, owner 400; `RECENT_NOTE_CAP` 300 for the last round's listing), one note that answered a batch of findings is printed once with the others pointing at the first id, and the whole digest is capped at `DIGEST_BYTE_CAP` 24,000 bytes by dropping the oldest refuted lines **with a line saying how many went**. Nothing is cut in silence, and a digest that cannot fit says it is over rather than going over. Measured 2026-10-01 on the exsource-jev loop: the digest at round 47 was 45,028 bytes and is now 14,096, at round 65 it was 35,959 and is now 15,580, so the byte cap never fires and the note caps carry the weight. 89% of the old bulk was the LAST round's item lines, each with a FOLDED note of about 1,900 bytes — `folded` is 96% of every finding ever raised and was the one disposition with no cap at all.
- **`run` prints every brief's size and how much it moved**, because nothing did and the silence cost 19 rounds. `outside`'s brief went 43,309 → 55,968 → 72,213 characters over rounds 46 to 48 of that loop, it last produced a finding at round 46, and the 19 rounds after it came back `ok`, 402 to 721 bytes, `findings: []` — a seat that had stopped reading, scored as a seat with nothing left to say. `plan.warn_prompt_budget` cannot catch this: its floor is 180,000 tokens, roughly 720,000 characters. A seat that returned zero while its brief grew also gets a named line of its own, because zero findings is the loop's goal and that pair is the one signature separating a satisfied seat from a silent one. Neither refuses anything.
- **A brief never costs more than the thing it points at.** The diff is a pointer to where the draft moved, so when it grows larger than the plan itself it is dropped and the seat is told to read the file whole instead ── measured over the doc-ops loop's 55 rounds, 3 trip that bound (two while the plan was still doubling each round, and the refactor that moved 4663 lines of validation out into Target files and produced a diff 2.97x the plan it described), so it bounds the pathological case and leaves the other 52 untouched. And a seat whose catalogue tools cannot open a file (`outside`, `external`: `tools: web`, `withhold: the repository tree`) is sent no diff at all and none of the instructions that assume one ── "read the CURRENT plan file" names a file it has no way to open. Round 55 of the doc-ops loop sent `outside` 345,423 characters of diff on top of its own material; the dispatch timed out at 900s having answered nothing (`invocations: 0`) and landed as a hole, a full seat's cost spent on text it could not use. `catalog.TREE_REACHING_TOOLS` is the one definition of which tools reach the tree; `ledger.py` scores `assertion_capable` from the same set.
- A round over an **unchanged plan carries** the seats whose zero already stands on it. When one seat holes and the fix is in the instrument rather than the draft, the next `run` re-dispatches that seat alone; every other seat's entry is copied forward, marked `carried_from`, and the count line prints `<seat>=carried`. Without this the loop cannot close: the resumed brief tells a seat the diff is empty and not to re-read, a tooled seat that answers in one turn is failed as "answered without looking", and the resulting hole forces another round over the same unchanged plan (measured on the exsource-jev loop, round 25: three of four seats lost this way). A seat that holed, or that found something, is always dispatched ── a disposition is new information even when the plan text did not move.
- The gate (`rounds_gate.py`, wired in `~/.claude/settings.json` → `hooks.Stop`) asks which loop THIS session opened -- the hook payload's `session_id` first, then the pane, and only a row naming neither owner answers to the cwd, which is the 19 of 21 loops opened before either key was recorded. It used to ask which loop was registered for the tree, and a tree holds as many loops as it has audited plans: on 2026-09-29 a session whose own loop was closed was held twice by another session's open audit, 37 findings it had no business dispositioning (d-ah-20260929-215049). It blocks the stop with the count line while findings lack a disposition, while the last count is not zero, or while a dispatched round died before landing. It is silent when no loop is registered, when a round is in flight, and after `pause`/`close`/convergence. Four consecutive blocks with no state change release one stop and re-arm (`rounds_gate.py` increments before testing `blocks > RELEASE_AFTER`, RELEASE_AFTER 3, so the fourth is the one that releases; its own message says "after 3") — the loop-prevention the hook contract asks for, not an off switch. Silence the gate on purpose with `pause --reason`, never by editing the state.
- **The run root is the plan's repository, not the plan's directory.** `open` registers it once and every round's dispatch is launched there, so a wrong one makes every finding in the loop miss: a brief names its paths the way the repository writes them, and a worker launched in `_dev/plan/` cannot open any of them. It used to default to the plan's own parent directory. Measured 2026-10-02 over the 21 recorded loops, 2 took that default and those 2 are the only 2 whose run root is not their own git toplevel, while all 19 that passed `--cwd` named the repository root. One of the two is `doc-roles-3`: 15 rounds, 123 findings, every one asserting a path that did not resolve from that root, 84 recorded `refuted` and 0 held (d-ah-20261002-123142). `open` now derives the repository itself and prints the root it chose; `dispatch.py` refuses a run whose briefs name paths `--cwd` cannot open, with `--allow-outside-root "<reason>"` as the opt-out.
- **The loop reports what it cost**, beside the count and never inside it. `read_dest` has always kept `cost_usd` on every landed seat entry, so `rounds.json` held the money all along and nothing read it: measured 2026-10-02 across the 21 loops on this machine, 457 of 1273 seat-rounds are priced and sum to $1069.05, 16 of the 21 carrying at least one, and not one of the 298 `ledger.json` files held a cost key under any spelling. `count`, `land`, `run` and `status` now print `cost: $X over the N of M seat-rounds the runtime priced` -- the fraction, not a bare total, because five of the loops' runtimes price nothing and a total over those is a floor. The dispatch record gained a `cost` block with a per-seat map that counts the holes, since a seat that died still cost what it spent, and each seat's metrics row carries its own `cost_usd` beside its findings count (d-ah-20261002-125910).
- State lives under `~/.claude/seats-rounds/<slug>/` (override `SEATS_ROUNDS_HOME`), outside every repo: findings quote the audited text and the audited text can quote real data.

## Ranking what comes back

You are the ranker. Nothing downstream does this for you.

- The verifier has already run. Read the printed `refuted` section first:
  those are seats that asserted a decidable fact and were wrong. The full
  record is in `$DEST/ledger.json` if you need more than the screen.
- In verifiable mode, read recall next; it is against the key you named,
  matched by locus -- same path, and a line inside the key item's span. In
  judgment mode it is absent on purpose. There is no precision figure to
  read: `on key H of T held assertions` prints the two counts, and a held
  assertion the key does not mention is not an error. For whether the panel
  was RIGHT, read `refut` per seat, which needs no key.
- `significance` is never verified. A true but trivial assertion carrying an
  oversized significance is still possible and still yours to catch.
- Report the holes by name. "11 of 12 seats returned" is the honest form.
- If every seat agrees, say so as a suspicion rather than as
  a result. Then answer this before counting the agreement: was disagreement
  actually possible given what each seat was shown? If you cannot say yes, the
  unanimity measures the briefs, not the question.

## What this is not for

- A debate with several agendas, cross-examination, and a sealed final pass.
  That is a different shape ── many agendas, few seats ── and the harness no
  longer carries it: `arena` held it and was retired on 2026-08-06
  (d-ah-20260806-002). Do not reach for seats by bending the agenda count.
- One question with one right answer. There is nothing to seat.
- An unattended loop. Dispatching without asking is not running without
  watching: seats run once per dispatch, and you read every result yourself.
- Finding material. Seats argue over material you already hold; fetching it is not this skill's job.
