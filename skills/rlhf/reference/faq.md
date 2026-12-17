# Explanatory FAQ

Command behavior, numeric outcomes and recovery belong to [SKILL.md](../SKILL.md) and `scripts/outcomes.py`.

**Why can the app be visibly open while status says `alive: false`?**
Status describes one debug endpoint. The owner's ordinary app need not expose one. `instances` describes the available endpoints; the allocator's managed instances are separate from the app on the owner's screen.

**Why does a clean new chat sometimes contain text?**
The app restores unsent text per CODEX_HOME, shared by every process using that home. Chromium profiles alone do not isolate it. Managed homes isolate it and a stopped instance has it deleted before it starts, but a refused or interrupted insertion can leave text or attached files in a running instance's composer. The next send saves that text and replaces it, and removes those files; the attempt ledger records the condition. Where the app stores it is in the [UI contract](ui-contract.md).

**Why use a prompt file even for small inputs?**
The operating system bounds argv and environment size before the process starts. A file uses the same loading path for small and large prompts and keeps prompt contents out of the process list. The separate executable size limit protects the DevTools message boundary.

**Why can the UI look finished before fetch can return?**
The rendered reply can stop changing before the server's stream is complete. A fetch needs stable graph/stream brackets and a last turn that is settled (the rule is in the [UI contract](ui-contract.md)). The virtualized DOM only renders a few turns and cannot prove an entire conversation. HTTP rate limiting may also delay those reads. Reading again never sends another prompt.

**Why are Markdown source and visible text different?**
The renderer removes Markdown syntax, collapses long user messages and adds link/citation elements. `render-check` compares structured rendering features and verifies the answer's message identity before comparison. Its reader still has limitations; a reported difference requires deciding whether the source, app rendering or reader caused it. See [UI assumptions](ui-contract.md).

**What is an attestation challenge?**
Some measured failures contained `attestation_challenge` HTML instead of a model response. The tool reports it without repeating the send. The recorded attempt remains available for inspection, and a later submission is a separate operation.

**Why can opening a window leave a blank page?**
A workspace-policy acknowledgment can fail at boot. The UI may show a retry modal over an empty page. A native window can also close while its DevTools page target continues answering. The selectors and readiness rules for these conditions are in the UI contract.
