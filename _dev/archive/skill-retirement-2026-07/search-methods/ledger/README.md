# 2026-07 generation 1: the pilot walk's corpus

Kept by owner decision on 2026-07-26 (d-ah-20260726-012). Copied out of
/tmp/sm-p4, which does not survive a reboot. Read-only history: the walk that
produced it is not resumable from here, and the ledger carries a known defect.

## What is here

- window.jsonl, sighting.jsonl, mechanism.jsonl ── the append-only ledger as the
  walk left it. Fold by highest rev per id, last line winning on ties.
- mechanisms.txt ── the 141 folded mechanisms as flat text, one record per two
  lines, the acquisition channel in brackets. Derived; regenerate rather than
  trust if the ledger is ever edited.
- judge-partitions/ ── three independent grok-4.7 partitions of the 141 under a
  folding, an implementation and an adversarial splitting lens (73, 105 and 136
  groups, strictly nested), with the prompts that produced them.
- scope-classification/ ── two independent grok-4.7 classifications of the 141
  against the re-scoped target, with their prompts. 97 percent agreement, 36 in
  scope under both, 45 not out of scope under either.

## What is wrong with it

The merge stage under-folded (d-ah-20260726-011). The ledger says 141 distinct
mechanisms; the three judges bracket the true count at 73 to 136, and three
pairs are byte-identical text. Do not read `new_mechanisms` here as a saturation
signal, and do not compare a later window's count against this one.

## What the scope classification does and does not settle

The boundary those two judges applied was drafted by the orchestrator and a
refuting agent showed it was not neutral: it dropped the LLM-as-actor
requirement from the target sentence, which admitted the human operator tips
that dominate the x channel and kept clear of the git and paper harvest. Six of
fourteen sampled out-of-scope records should have been kept, concentrated in
paper. Treat the 36 as one reading, not as the answer, until the owner draws the
boundary.
