# Governance questions that come up once

Read this when a governance rule looks arbitrary and you want the reason, or when a repository is crossing one of the thresholds below. None of it is needed to do ordinary work, which is why it is here and not in the index.

### When a repo adopts the unit form

Adoption is per-repo and explicit: a repo joins by placing the freeze pointer, never by a fleet-wide sweep, and a repo without one stays on the plain prose ledger with nothing moving it. Freeze the existing prose ledger in place and do not migrate old entries; migration is a separate later job, so that failure stays attributable. Put new unit files beside the freeze under a path the pointer names, one file per decision rather than blocks in a single ledger (blocks grow when the writer is tired, which reproduces the defect this form rejects), and relation records in a sibling directory the pointer also names. The first new record should be the adoption decision itself: if the form cannot express its own adoption, the design has failed.

The freeze pointer is a short README beside the frozen ledger saying, in plain language, that old prose entries are frozen and new decisions go to the unit path. Do not delete or rewrite frozen entries. The pointer is the switch and the only one, so read it off the repo instead of assuming a form, and never convert a repo silently.

## decisions ledger split (once large)

- decisions may be split into one append-only file per topic (mirroring the repo's modules) once a single ledger grows large enough to bloat context on read: the point of the split is that you open only the relevant topic file, not the whole history. When split, freeze the pre-split monolith in archive and route new entries to the topic files; pointers name the topic (e.g. "decisions/<topic> <date>"). Routing a new entry to its topic is the writer's (the AI's) judgment call; do not ask the user which file, default to the cross-cutting bucket when unsure. This rule applies to pre-unit prose ledgers. A repo on the unit form does not need it.

## optional roles (a repo takes one only when it needs it)

- sources (optional) = origin index for material that came from outside. One line per item: what it is and where it came from (project, license), and whether it was borrowed or deliberately passed over. Passed-over items earn a line too: the evidence of a sweep is usually a clone directory that will not survive, and the index is what remains of it. Do NOT record what was changed locally: git already holds the diff, and a "what we changed" field rots on the next edit and starts lying. A source line is write-once and stays true.
