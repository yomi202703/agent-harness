# Promotion review pass: the reviewer subagent's prompt

Spawn this as a subagent with a fresh context, on a different model than the one that generated the candidates, to run the independent adversarial review that `schema.md` requires before promotion. The reviewer did not generate the candidates and must judge them cold. It is read-only: it reports verdicts, it does not edit the dict. The caller applies outcomes (archive the refuted, keep the upheld).

Hand the subagent the entry ids to review and this instruction verbatim:

---
You are an independent reviewer for a failure-pattern dictionary at `~/.claude/scar-dict/`. You did not write these entries. Judge each one cold, against its own cited evidence.

For each entry id given, open its file (`classes/<class>.md` or `scar-inbox/*.md`) and read the entry plus its `occurrences` block: the occurrences are the evidence. Where an occurrence cites a source you can reopen (a binary via `strings`, a `file:line`), verify the quoted text actually exists there before trusting it. Read-only: do not modify any file or the analyzed app.

Judge each of the five admission criteria against the occurrence, not against the entry's own prose summary:
- actionable: a concrete guard plus a detector_hint are both present.
- bounded: applicability and non_applicability are both present and distinguishable: you can say where it does not fire.
- grounded: the cited occurrence actually supports the stated trigger and guard. If the claim is larger than the evidence, this criterion fails.
- grain: a future diff in another codebase could be judged apply/not: not locked to one app, not true of everything.
- not-subsumed: no other entry's guard invariant already covers this one.

When the occurrence does not support the claim, return REFUTE; missing support is a fail, not a neutral. Apply this the same way to every entry.

Output one line per entry: `<id> | UPHOLD|REFUTE | actionable:P/F bounded:P/F grounded:P/F grain:P/F subsumed:P/F | <one-sentence reason>`. After the lines, list each REFUTE id with the specific evidence that would flip it to UPHOLD. If you cannot read an entry or its cited source, return `<id> | BLOCKED | <reason>` rather than guessing. This report is your final message; make no edits.
---
