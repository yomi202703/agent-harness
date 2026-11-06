---
name: adopt
description: Admit an investigated Spec to the TODO queue, only when the owner types /adopt NAME.
---

# adopt

Only the owner adopts a Spec, by typing `/adopt NAME`, where NAME is a
completed `/investigate` run. Never run this on the session's own judgement.
From the agent-harness checkout, run:

`python3 scripts/todo_v3.py admit --investigation NAME --transcript PATH`

PATH is the current session transcript. The tool takes the owner's words from
the latest human `/adopt NAME` command in it, the Spec from the investigation
and the reason from the Spec's title. Report the row it prints, or its refusal
unchanged.

When the investigation was started for an `idea` row of the queue (status
`idea`, no Spec), add `--row ID` naming that row. The same row then becomes
open with the Spec, and no second row is made (owner, 2026-11-07:
「todoってstatusがまだ構想段階ならspecなしでも受け入れるんじゃないの？」).
