# vault-schema

Where a run writes, and what it leaves behind. A run that does not write here
has no deliverable: the first live run wrote its report into a session
scratchpad under `/private/tmp`, which the owner could not open from their own
machine and which the session deletes on exit.

    ~/research/models/<topic>/
      query.txt            the want, one sentence, verbatim
      mined.json           full-text hits and the candidate tag counts (`mine.py harvest`)
      approval.md          the sheet posted to the owner (`mine.py sheet`)
      live.json            measured live count per candidate, null where the walk refused
      arms.json            the arms the owner approved, written by hand after the ruling
      recs.json            the enumeration, each record carrying `_arms`
      manifest.json        per-arm totals, uniques, watermarks, and the `unmeasured` list
      lineage.json         resolved upstream parents (`enumerate.py lineage`)
      kept.json            what survived the floor, and `floor.json` for what it cut
      label-prompt.md      what the labelling executor receives; carries no want
      batches/batch-NN.json   the kept pool split for labelling, projected to the
                              columns a labeller reads
      batches/cached.json     labels reused from earlier runs, merged into labels.json
      labels.json          one label and one line of why per kept id
      residue.json         full-text names no approved arm claimed, hydrated
      report.md            the deliverable. Diffs between runs, opens anywhere
      report.html          the same content as a page, when the collapsible
                           requantisation blocks are worth having

`~/research/models/` sits beside the arxiv skill's `~/research/<topic>/` vaults
rather than inside them. Three filenames collide across the two schemas -
`report.md`, `recs.json` and `manifest.json` - so an hf run started inside a
paper vault would overwrite that vault's deliverable and its enumeration with
records of an entirely different shape, and nothing in either skill would
report it. The extra path segment is what keeps that from being possible.

Vaults never live under the skill. `~/.claude` is a shared tree that every
session reads, and a vault there bloats it for work it has nothing to do with.
They also never live in a session scratchpad: those are for intermediates
nobody will want tomorrow, and the report is the one file the run exists to
produce.

## query.txt

The want as the owner agreed to it, one sentence, and the same string that goes
to `mine.py harvest` and `bake.py render --query`. It is a record, not yet a
contract: both commands still take the sentence as an argument typed by the
agent, so nothing checks the file against what was actually passed.
`SKILL.md`'s `## Settle the want first` says what drifting between them costs.

## The label cache lives outside every vault

    ~/research/models/.labels.jsonl

Append-only, one JSON object per line, `{id, lastModified, label, why}`, last
line for an id winning. It is the one thing a run leaves for the next one, so
it does not belong to any single vault. Labelling is what this skill actually
spends: the first live run judged 852 rows, more than every request it made
put together, and a second run over the same pool now sends nothing to an
executor at all.

`lastModified` is the whole staleness rule. An artifact that has not been
touched is the same artifact, and its label was never about the search that
found it. A moved timestamp means the repository changed under the label, so
that row goes back into a batch. `learn` runs only after `check` passes, so a
labelling that dropped rows can never reach the store, and a line that will not
parse is skipped rather than fatal: a corrupt cache must cost re-labelling,
never the run.
