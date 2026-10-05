<!-- herdr-ops operations, one section; moved verbatim from SKILL.md. -->
## What is judgment, not script

- Reader or writer. Nothing infers it; `--write` is your call, and a reader that wrote is only reported.
- Whether the work is still yours to do. If you are about to read files, retry, or run tests on the owner's behalf, that is a worker's job.
- Whether the task belongs on herdr at all. herdr buys a visible pane and a resumable interactive session; it does not buy structured output.
- Whether the task is one worker or an orchestra. An orchestra costs one more pane and one more report hop; it buys children herdr can see. Child agents use tabs; a background build/monitor needs a paused declaration and wait_any.
- What goes in the brief: the report path sentence from `reference/recipes.md`, the task, and nothing that asks the worker to touch herdr.
- Whether a `stalled_suspect` or single-worker `protocol_violation` diagnostic needs inspection, a re-prompt or owner-directed cleanup.
- When to re-measure: any `pin_mismatch`, any change in `herdr --skill | shasum -a 256` against the pin in `reference/contract-0.9.0.md`.

