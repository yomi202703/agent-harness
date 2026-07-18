# Documentation governance: optional roles and finer rules

Conditional detail pulled out of the global CLAUDE.md core. The four core roles (TODO, STATUS, decisions, archive) stay in the global doc; read this when a repo needs an optional role, when a decisions ledger grows large enough to split, or when you need the "won't do" lookup rule.

## decisions ledger split (once large)

- decisions may be split into one append-only file per topic (mirroring the repo's modules) once a single ledger grows large enough to bloat context on read: the point of the split is that you open only the relevant topic file, not the whole history. When split, freeze the pre-split monolith in archive and route new entries to the topic files; pointers name the topic (e.g. "decisions/<topic> <date>"). Routing a new entry to its topic is the writer's (the AI's) judgment call; do not ask the user which file, default to the cross-cutting bucket when unsure.

## optional roles (a repo takes one only when it needs it)

The 5th role, narrative, is repo-local and defined in the ivy view layer (reference/ivy-and-maintenance.md), which is why this list numbers bugs 6th and sources 7th.

- bugs (任意・第6の役) = 症状台帳。1件1md、修正しても消さない(teardown の scar 燃料)。機構(コード)を更新したら、その機構を説明する doc も同じ commit で更新する。「機構更新=関連ドキュメント同時更新」を1つの単位にし、号令を待たない。
- sources (optional, 7th role) = origin index for material that came from outside. One line per item: what it is and where it came from (project, license), and whether it was borrowed or deliberately passed over. Passed-over items earn a line too: the evidence of a sweep is usually a clone directory that will not survive, and the index is what remains of it. Do NOT record what was changed locally: git already holds the diff, and a "what we changed" field rots on the next edit and starts lying. A source line is write-once and stays true.

## the "won't do" lookup

- A "won't do" is recorded in decisions only (the dated call, with rationale) and removed from TODO; do NOT keep a "won't-do" index in TODO (it duplicates decisions and bloats the queue). When you need the list of rejected items to avoid re-proposing one, grep decisions (and archive) for the dated "won't do" calls before proposing.
