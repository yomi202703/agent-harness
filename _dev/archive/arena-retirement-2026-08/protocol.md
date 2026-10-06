# Where each rule came from

Arena invented none of its protocol. Every rule below is implemented by a
repository that was read on 2026-07-30, source trees screened CLEAR by gh-seek.
This file is the attribution, and it is also the reason the rules are worth
keeping: each one was written by someone who hit the failure it prevents.

Licences of the repositories named below, checked one by one rather than
assumed: MIT for all except `Multi-Agent-LLMs/mallm`, which is Apache 2.0, and
`tjhavranek/paper-workshop`, which is CC BY 4.0 and therefore carries an
attribution condition MIT does not. Nothing here vendors their code; the debt
is to their design, and this file is how it is paid.

## The venue: one file per seat, never one shared body

`raiyanyahya/ensemble` -- `src/agent.py`, `src/state.py`

Its system prompt tells each participant it communicates ONLY by reading and
writing files in a shared folder, and each writes its own phase file. Writes go
through `atomic_write_text`, which is `mkstemp` plus `fsync` plus `os.replace`.

Arena copies the shape, not the code. The alternative -- one living document
every seat rewrites -- is implemented by `alanshurafa/co-evolution` and was put
to the seats as agenda Q1 on 2026-07-30. It lost: support fell from 4 to 1
across the debate and the chair returned `reject`. Lost updates are not solved
here, they are absent, because nobody writes the same bytes.

## Round 0 sealed: independent briefs before anyone can see anyone

`Restuta/discuss-skill` -- `protocol/discuss-protocol-v1.md` §4.2, §5.1

`blind_briefs` defaults to true: participants research independently, under
opposing analytical lenses, before the debate opens. `harshilmathur/autodecision`
and `zhjai/agent-arena` reach the same rule from the other direction, treating
early peer visibility as anchoring.

## Round 1: an objection must carry a concrete alternative

`alanshurafa/co-evolution` -- `BOUNCE-PROTOCOL.md`, the `[CONTESTED]` marker

"A `[CONTESTED]` note must include both the disagreement and a specific
alternative. Notes that only register dissent ("I disagree") are
non-conforming." Arena enforces the same thing through the schema: `objection`
and `concrete_alternative` are both required fields.

## Round 2: the final pass, and why the run terminates

`alanshurafa/co-evolution` -- `BOUNCE-PROTOCOL.md`, the convergence rule

"On the final pass, the agent must not introduce new notes and must resolve
every remaining inherited note." The protocol says of itself: "This is the
protocol's load-bearing property. Without the final-pass rule, debate can chain
indefinitely; with it, every bounce produces a converged artifact in finite
time."

Everything else in the field stops on a condition that can fail to fire:

- `raiyanyahya/ensemble` -- a majority endorsing the SAME proposal is terminal;
  a bare majority of FINALIZE votes is explicitly not enough. Backed by three
  fuses: stable disagreement across two rounds, a stall timeout, and a round
  limit its own comment calls a safety fuse rather than the stop rule.
- `Multi-Agent-LLMs/mallm` -- `mallm/decision_protocols/`: threshold consensus,
  approval, ranked, cumulative and simple voting, or a judge, crossed with five
  discussion paradigms. Stops on `max_turns` or a protocol-declared agreement.
- `jonathansantilli/freemad` -- fixed outer stages and score caps, with
  agreement as a metric rather than a terminator.

Arena takes co-evolution's rule as primary and treats agreement as an early
label only. The 2026-07-30 chair on this agenda put it in one line worth
keeping: halt is not correctness clearance.

## The chair: synthesis that does not manufacture agreement

`thelarryrutledge/counterpoint` -- `core/workflow.md` Phase 2, line 79

That line is the canonical definition and says so: README.md and SKILL.md echo
it. "Controlled convergence" is ranking and reconciling divergent perspectives
"while explicitly preserving the tradeoffs that remain unresolved, never
collapsing disagreement into a single false consensus."

`PromtEngineer/llm-council-app` supplies the other half: the chairman always
authors the final answer, and peer ranking is advisory rather than the
decision. `ilyautov/consilium-principis` carries a first-class disagreement
table beside the synthesis.

## What arena deliberately did NOT take

- Whole-run anonymity plus decision-by-vote as one mandatory package
  (`raiyanyahya/ensemble` is the only surveyed repo pinning both halves).
  Agenda Q4, chair verdict `reject`: it ships as a named opt-in, not a default.
- A universal rule that every claim must attach a verbatim primary-source span
  (`ilyautov/consilium-principis`, `tjhavranek/paper-workshop`). Agenda Q6,
  chair verdict `reject`: both supporting repos already scope it themselves.
  Arena requires evidence locators on positions and leaves free judgment free.
- A typed publish/subscribe blackboard as the primary venue
  (`whiteducksoftware/flock`, `hemantsingh443/blackboard-core`). Agenda Q2 was
  `accept_with_conditions`, and the final design kept it as an optional
  transport layer under the file bus rather than as the product surface.

## Provenance of this file

The sweep is `~/research/gh/agent-debate/` (gh-seek: 14 arms, 6,556 repos
swept, 1,208 passed the gate, 28 screened CLEAR and deep-read). The debate that
ruled on each rule above is `~/research/gh/agent-debate/arena/`: 113 grok
workers, 27 of 28 seats surviving round 0.
