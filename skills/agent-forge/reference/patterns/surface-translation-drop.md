---
status: observed
n: 2
provenance: local-primary
invalidated_by:
  - ref: runtimes/grok.md#skills-frontmatter
    value_was: documented but absent
---

Translating a definition to another surface drops frontmatter fields the target
does not implement, and the loss does not appear in the output. Observed twice:
`--agent <path>` resolving to the default agent with exit 0, and the `skills:`
key having no receiving implementation on grok.

Observed 2 times. Not established.
