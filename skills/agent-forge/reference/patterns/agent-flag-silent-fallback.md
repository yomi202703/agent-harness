---
status: observed
n: 1
provenance: local-primary
invalidated_by:
  - ref: runtimes/grok.md#agent-flag-failure
    value_was: --agent <path> exits 0 and the default agent answers when the path misses
---

A definition that fails to resolve produces a successful-looking run. The exit
code is 0, an answer arrives, and nothing in the output says the intended
definition was never loaded. Any fail-open field needs a check that observes an
effect only the definition could have produced.

Observed 1 time. Not established.
