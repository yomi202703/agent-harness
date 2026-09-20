# FAQ

Triage a grok run that did no work. Point at `grok-manual.md` section numbers for the numbers and the long argument. Stay here; the ledger is not the next file for a broken run.

## No side effect, or a 7-second answer that only describes the work

Treat it as a permission cancel (`grok-manual.md` §4.2, §6). A stop after one turn is `--max-turns` (`grok-manual.md` §6). An X/web backend search does not increment `num_turns`, so a 1-turn envelope alone is not a hole (`grok-manual.md` §4.3e, §4.6).

## Tools never ran

Check the dispatch for `--json-schema` on a tooled job (`grok-manual.md` §4.6). Check `--tools` for a typo that voided the allow-list (`grok-manual.md` §4.3). Canary by tool count: 22 means void, 32 means the flag never reached the CLI.

## Stall, or exit 1 before a model call

Check for `--permission-mode` (`grok-manual.md` §4.2). `--deny NotebookEdit` (bare or parenthesised) exits 1 as an unsupported tool prefix (`grok-manual.md` §4.3d).

## timeout

The timeout is not a CLI flag. Wrap the process (`grok-manual.md` §1).
