# 2026-07-26 ── search-methods: distilling a search methodology corpus until it runs dry

## What was decided

A new work unit, `search-methods`, is designed and its design is settled.
It walks monthly windows across GitHub, X, and papers, distils every search
method it can reach in each window, and keeps going until a whole generation
adds nothing new.
The deliverable of this cycle is a corpus plus one synthesised document, not an
implementation.
Applying what the corpus says to `arxiv`, `gh-seek`, `gh-pulse`, `hn-pulse`,
`hf`, and `x-seek` is a separate cycle with its own spec.

The design lives in `_dev/plan/search-methods-design.md`, which is untracked
because `_dev/` is gitignored, so this entry carries the decisions themselves
rather than pointing at the plan for them.

## Why this exists

The owner's stated pain is that information is being dropped silently.
The problem is not the volume dropped but that the dropping is not observable.

Three recorded facts sit under that pain, and the first is the sharpest.
`skills/arxiv/_dev/decisions.md:1939-1944` records that a 2026-07-23 A/B run
found 39 in-window in-scope papers that never entered the pool at all, 33 of them
the criterion's own default-in boundary class, because the predicate arms were
aimed at one vocabulary while the boundary class phrases itself in another.
That is the pain in measured form: not a low score, but a class of material the
instrument could not see and did not report missing.
An external ledger, `~/harness/firstmate/data/backlog.md`, records the same shape
on another surface, where `gh-seek`'s vocabulary mine draws its arms from search
samples, so on a topic the search cannot yet reach it returns only generic arms
and the operator has to hand-build the real ones.
`docs/decisions/2026-07-25-x-seek-skill.md` records that X search degraded in
March 2026 so day-granularity operators cap at roughly 7 to 20 results, which
leaves a ladder of bounded windows as the only route to coverage; that entry
reasons from measured symptoms and a third-party table rather than from an X-side
source, so it is a working premise rather than an established fact.

The goal is deliberately two-sided: sharpen the three surfaces that exist, and
find search methods the harness does not have yet.
Only the second half requires acquisition, and it is the half that justifies the
cost.

## Owner rulings that constrain the design

The deliverable stops at the corpus and the synthesis; implementation is a later
cycle.
Source expansion is generational: generation one runs on GitHub, X, and papers,
and a source discovered during a generation enters the sweep only at the next
one, so saturation stays measurable per generation.
The runner is built in this repository rather than delegated to firstmate,
because a deliverable that lands in firstmate needs a second task to bring it
back, which is what `x-seek` actually cost.
Every execution body is grok, pinned to `grok-4.5`, with claude used in exactly
one place named below.
The corpus covers both the acquisition stages and the refutation stages; the
owner rejected the framing of the second half as discarding, on the grounds that
a method rejected by evidence is a record to keep rather than a deletion.
Refutation digging happens in a batch at the end of each generation so the window
walk stays monotonic.
The ledger is tracked in this repository.
Whenever the main loop takes something deterministically, two grok agents are
launched over it, one to corroborate and one to refute, because the owner does
not accept the main loop's own grep as evidence.

One rule outranks the rest: the reason belongs to the source.
The model may cluster, classify, and hypothesise about causes, but a claim whose
grounds cannot be returned to a verbatim span in a source does not enter the
corpus.

## The shape

The main loop issues windows and decides admission; it neither searches nor
judges on its own.
Each window runs acquisition (one grok worker per surface, in parallel), merge
(one worker deciding same-or-new against the existing mechanisms), a panel of
three to six independent grok processes split by lens rather than repeated, and
a write step performed by the driver alone.
The ledger has four record types: append-only sightings carrying a verbatim span
with its URL and date, mechanisms that bundle sightings by meaning and hold no
prose of their own, contradictions carrying a cause and a resolution, and a
per-window record that is the only input to the saturation test.
A rejected row goes to a reject ledger with its reason, so nothing leaves by a
silent path.

Two asymmetries encode the owner's preference for false positives over false
negatives.
Admission does not require that refutation failed; a refuted method is kept with
its applicability narrowed rather than removed.
Merging two mechanisms into one requires agreement across the panel, while
keeping them apart requires only one dissent.

Saturation is read from the window ledger and from nothing else.
A window is complete, partial, or failed, and only complete windows count toward
the consecutive-empty threshold, so a window that died halfway can never be read
as a window that found nothing.
That three-valued shape is taken from the harvest finding already in
`docs/TODO.md`, where a donor rendered the absence of an instrument as a real
measured value.

## What was verified in this session, and what broke

Five deterministic claims made by the main loop were put to a grok corroboration
agent and a grok refutation agent.
Three of them failed, and recording that is the point of this section.

The claim that `arxiv` uses sonnet in two of its three filter stages was an
overread.
`skills/arxiv/SKILL.md:9` names the three filters as a sonnet filter over
abstracts, an agent filter over full texts, and the main loop; only the first is
named as sonnet, and the second sonnet reference at `:76` sits in the
owner-triggered want-answering layer rather than in the three-filter line.

The claim that the 26 user-scope skills grok discovers all come from this
repository's codex target was wrong.
That root holds a mix of harness-managed symlinks and unmanaged directories such
as `find-skills`, `no-mistakes`, and `zoom-out`.

The claim that `arxiv` has no validated recall instrument is what `STATUS.md`
says, and it is stale.
A refutation agent placed the counter-evidence and the primary source confirmed
it: `skills/arxiv/_dev/decisions.md:1930-1935` carries unretracted recall figures
of 0.914 and 0.727 from a 2026-07-23 A/B against gpt-researcher's arxiv path,
measured against two triaged vaults as ground truth, and `:1953-1967` records
`scripts/crosscheck.py` landing as the coverage-drift follow-up.
Two qualifications stop this from closing the question.
That ledger is gitignored, so the tracked STATUS line and the untracked evidence
have been drifting apart with nothing watching.
And the ground truth was the vault's own in-set plus judged out-of-pool finds
rather than a scope-validated external reference set, which is the specific thing
the retracted figures lacked.

The git state reported earlier in the session was also superseded mid-session:
the checkout was rebased onto `origin/main`, so `skills/x-seek` is now present
locally, `main` is at `94d5326` with one unpushed commit, and the pre-rebase
commit survives on `fm-presync-backup`.

## What grok can and cannot do with a skill

The owner asked whether grok can use skills, and a grok refutation agent
established the mechanism rather than the label.

A skill body is not injected into a headless worker's context.
What arrives is the name, the short description, and an absolute path, and the
worker then reads `SKILL.md` with an ordinary file tool.
Handing a skill to a grok worker therefore means handing it an absolute path.

A relative script path inside a skill body resolves against the worker's working
directory, not against the skill directory, so a scripted skill breaks silently
when the worker runs anywhere else.
The refutation agent demonstrated this against `chatgpt-web` and `self-harness`,
whose bodies both invoke `python3 scripts/...`.

The five information skills behind `right-research` carry `targets = []`, so they
are not under `~/.agents/skills` and a grok worker cannot see them by name at
all; only an absolute path into this repository reaches them.
A skill that stops mid-run to wait for the owner cannot complete in a
single-turn headless worker, which rules out handing `right-research` itself to a
worker.

## The known weakness of the panel

Every panel member is `grok-4.5`, because that is the only model the account
exposes, so the panel has no vendor diversity.
The harness already has a recorded instance of it: in the maul-team teardown run,
reviewers of the same model as the authors upheld 96 percent of the candidates,
and `docs/TODO.md` names re-verification with a different model family as one of
three options for the 247 candidates that resulted.
The parking has a different cause, stated in the same item: admitting them all
would take a 37-entry dictionary to 284 and make one external donor the great
majority of the corpus.
The uphold rate is a caveat on same-family review, not the reason the candidates
are parked.

Two mitigations are built in rather than noted.
Refutation members are given a default of refuted rather than a default of
confirmed, which is not a guess: with that default set, the agents run in this
session broke three of the main loop's five claims, and a second pass over this
entry itself broke three more, including two paragraphs of this one.
The comparison is the evidence, not the argument for it: the corroboration
agent, which carried no such default, returned VERIFIED on a claim the refutation
agent then overturned.
A second-vendor slot is reserved for the one case where same-family agreement is
least trustworthy: when the panel is unanimous, a single claude subagent is
added.
That is the only place claude appears in the runtime.

## What is not decided

Whether `STATUS.md` is corrected now that its recall line is known to be stale,
and how a tracked snapshot is kept honest about evidence that lives only in a
gitignored ledger.
Whether the window width should differ per surface, since arxiv volume, GitHub
push dates, and X's capped day operators differ by orders of magnitude.
Whether the cross-check agents read only `SKILL.md` bodies or the scripts as
well, which trades detection power against cost per finding.
How often the panel is unanimous, which sets whether the second-vendor slot fires
usefully or constantly.
All four are answered by the pilot window that runs before generation one, whose
measurements are kept as that generation's first window rather than thrown away.
