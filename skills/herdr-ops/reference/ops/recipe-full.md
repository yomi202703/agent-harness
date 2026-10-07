# Recipe: a run ledger

The default recipe is in SKILL.md; read [multiwait.md](multiwait.md) before
running more than one worker. Spawn each on the same ledger, omit --report for
fresh attempt paths, deliver with --created-file, and run one background
wait_any. Re-arm immediately above the returned last_seq and ack through that
cutoff only after handling all events through it. Questions require the owner
and delivery with --resolve-key; the durable answer record closes its revision before any send; replay uses the same id and text. Cleanup is last; review
and retained writer worktrees still follow recipe-writer.md.

For one foreground-only worker or diagnostics, use wait_report with the report
path returned by spawn. Its --status-from remains a manual line-count cursor.
