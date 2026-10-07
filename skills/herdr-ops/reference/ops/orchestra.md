<!-- herdr-ops operations, one section; moved verbatim from SKILL.md. -->
## The orchestra

Agent fan-out uses nesting. A task that needs several workers gets one worker briefed as the orchestra (`reference/recipes.md` (a2)): it runs this same recipe from its own pane, spawns each child with `spawn.py` into a tab of its own, uses one run-level wait_any for its children, cleans up its own ledger, and only then writes the report you are waiting on. To you it is one worker with one report file, and `wait_any.py` keeps waiting through nonterminal pane settles. Every child is a pane `agent get` can read, a ledger entry `cleanup.py` can close, and an argv built the same way as every other worker of that `--kind`, with the `--model` the orchestra was given.

Child agents need their own pane/report identities. A background build or monitor
inside a worker is allowed with `paused: <job> until <condition>` and run-level
waiting; native idle/done cannot prove its completion (contract §5). Use
[the multiwait recipe](multiwait.md) to relay every child's owner question and
ack handled batches. Retain the original question key in the relay text; record
the owner's answer against the child's question before sending; the durable
answer closes that revision, and replay uses the same id and text.

What holds the orchestra is what holds you: it spawns only through the scripts, its ledger names the only tabs it may close, and `cleanup.py` refuses the tab that carries its own `$HERDR_TAB_ID`. Its `$HERDR_WORKSPACE_ID` is yours, so its children land in your workspace; its `$HERDR_TAB_ID` is the tab you created for it, which your own `cleanup.py` closes last. Measured once on 0.9.0 (d-ah-20260915-011, evidence under `_dev/plan/herdr-api-skill/research/probes-0.9.0/live/orchestra/`): an orchestra with two children read `working` on every 2 s probe for the 345 s from delivery to its report, its two foreground `wait_report.py` calls (7.2 s and 17.5 s) included, so the then-used 3 s diagnostic hold never began; whether a foreground call lasting minutes keeps a pane `working`, and whether the worker cuts one, is still unmeasured; its children's tabs appeared and disappeared in your workspace's `tab list` on schedule, its own `cleanup.py` closed all three (one from a failed start, see `reference/contract-0.9.0.md` on `agent_name_not_found`), and yours closed the orchestra's tab, leaving only your own. One nested run bounds nothing about deeper nesting or longer children.

