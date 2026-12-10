---
name: inv
description: The owner's tools for an investigate agent, typed by the owner in that agent's tab as /inv TOOL or $inv TOOL; never run on the agent's own judgment.
disable-model-invocation: true
---

# inv

Run this only when the owner's message just before is a line that begins with
`/inv` or `$inv`. Then run, with the `scripts/inv` your role names and NAME
being your investigation:

    scripts/inv NAME tool WORDS

WORDS being the words the owner typed after `inv`, as typed, and none when the
owner typed none. Do what it prints.

Run it for no other message. Not when this text comes back after a compaction
with no new line typed by the owner, and not for a text the harness types into
your tab: such a text begins with a bracketed prefix (`[main session] `,
`[adoption] `, `[review] `, `[link] `, `[row] `, `[lane] `, `[merge] `, `[send] `,
`[investigation NAME] `) and so is no such line, even where it holds `/inv` or
`$inv` elsewhere. Never pick a tool by yourself.
