---
status: observed
n: 1
provenance: local-primary
invalidated_by:
  - ref: runtimes/grok.md#output-formats
    value_was: plain, json, streaming-json, streaming-messages-json
---

`plain` output uses NEL (U+0085) as a line terminator in places, so grep and
sed see a 27 KB file as a handful of very long lines and find nothing in it.
Fold U+0085, U+2028, and U+2029 to newlines before searching.

Observed 1 time. Not established.
