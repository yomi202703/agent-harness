# Seat catalogue

A seat stands on its scope, not its name. Two seats that do the same work under
different names are one seat, and the second one does not go in here. Every seat
carries id / group / permission / tools / withhold, and a seat whose withhold
is empty does not enter the catalogue (`catalog.py` refuses it). `runtime` is
optional and names a role, not a vendor: omitted means `default`, and only a
seat that needs otherwise writes the line.

`tools` is what this seat is allowed to do. The vocabulary is fixed at six words
── read, grep, list, shell, edit, web ── and `catalog.py` refuses anything else.
Each launcher with a tool allow list maps this vocabulary onto its own CLI's
tool names and passes them with `--tools`, so a capability not written here does
not exist in that seat's hands. The codex launcher maps it onto a codex-ops sandbox level
instead, and names the over-grant (`codex.py`). The vocabulary stays abstract because no two CLIs share one: measured, the
same capability is spelled `read_file` in one and `Read` in another. No seat's
vocabulary maps to any runtime's subagent primitive, whatever that runtime
calls it. That omission, and the codex-ops route for the codex launcher, are
where depth 0 ── a seat never opens seats ── is stopped by machinery rather than
by a sentence.

`material` is what this seat is given. Optional: a seat with none omits the line
entirely. No launcher enforces it. It tells whoever writes the brief what to put
in front of this seat, and it is not a capability.

`domain-pack` names no fixed file. It is whatever states the domain's own
conventions ── a specification, an official guide, the norms the field wrote
down for itself ── and which one is chosen has to follow from something the
material already shows, never from where the problem is suspected to be. A
paraphrase of a field is not that field's words, and this seat is done only when
it returns something the domain states.

`withhold` is what this seat is not shown. Two things are withheld from every
seat by default and are never written in a fence: the other seats' existence and
results, and the main session's hunch about where the problem is. Each fence
carries only what that seat withholds on top of those. A restatement of the
defaults is not an addition, and neither is "none". A seat with nothing of its
own to withhold is not standing on a scope, so it does not go in the catalogue.

Do not put an example ```seat fence in this file. The parser cannot tell an
example from a real entry, so an example becomes a seat and runs. Explain the
format in this preamble instead.

### refuter

```seat
id: refuter
group: independence
runtime: contrast
permission: read
tools: read, grep, list
withhold: the reasoning of the other seats
```

Puts the default reading at refuted and looks for where it gives way.
A seat on the same runtime as the others leans the same way for the same
reasons, so this is the one seat whose runtime is `contrast`: resolved to a
vendor other than the one the rest of the panel is running on.
It has done its job when it returns the specific place a claim breaks.

### enumerate

```seat
id: enumerate
group: breadth
permission: read
tools: read, grep, list
withhold: any ranking of the paths, any call on whether they are right
```

Counts every path, every branch, every site.
Coverage is the work: told which ones matter, it stops counting early, so it is
not told.
It has done its job when it returns the list, and the candidates it may have
missed.

### backward

```seat
id: backward
group: breadth
permission: read
tools: read
withhold: the implementation details
```

Walks backward from the wanted outcome to the conditions it needs.
Shown the details first, it drifts into reading the implementation forward, so
it gets the intent and the outcome only.
It has done its job when it returns the chain of conditions required to arrive.

### attacker

```seat
id: attacker
group: breadth
permission: read
tools: read, grep
withhold: what the design intended
```

Looks first for how to break it, get around it, or abuse it.
Given the intent, it is pulled toward how things ought to be and the attack
surface narrows, so it is not given it.
It has done its job when it returns a concrete attack or a reproduction
condition.

### analogy

```seat
id: analogy
group: breadth
permission: read
tools: read, shell
material: scar-dict
withhold: any claim that the target is new
```

Reaches for past failures of the same shape and known patterns.
Told the target is novel, it stops reasoning by analogy, so the novelty claim is
withheld.
It has done its job when it returns the pattern it matched and why that pattern
bites here.

### coldread

```seat
id: coldread
group: breadth
permission: read
tools: read
withhold: how this came about, the decisions already taken
```

Reads only what is in front of it, carrying no history and no prior decisions.
Given the history, it re-reads along the story it was told; being cold is not a
handicap here, it is the scope.
It has done its job when it returns what the material alone says, and where the
material says nothing.

### domain

```seat
id: domain
group: breadth
permission: read
material: domain-pack
tools: read
withhold: context from outside the domain
```

Looks through the domain's norms, conventions and known traps and nothing else.
Mixed with outside concerns it thins into general advice, so it wears only the
one pair of glasses.
It has done its job when it returns something stated in the domain's own words.

### citation

```seat
id: citation
group: evidence
permission: read
tools: read
withhold: whether the claim is right
```

Checks whether a claim is carried by the primary text, reading only.
Grep is left out of its tools deliberately, and that omission is the scope:
allowed full-text search, checking a citation turns into reviewing an argument.
Whether the claim is right is withheld for the same reason.
It has done its job when it returns the supporting passage, or states plainly
that there is none.

### repro

```seat
id: repro
group: evidence
permission: read
tools: read, shell
material: scratchpad
withhold: how other seats reproduced it
```

Reproduces the phenomenon by its own route.
Handed someone else's steps it is confirming a result, not reproducing one.
It has done its job when it returns the steps that worked, or the conditions
under which it could not reproduce.

### execute

```seat
id: execute
group: evidence
permission: read
tools: read, shell
withhold: the expected result
```

Actually runs the commands and records only what came out.
Writing down an expectation disqualifies the seat: an expectation bends the
observation.
It has done its job when it returns the log and the exit status.

### reach

```seat
id: reach
group: evidence
permission: read
tools: read, grep, list
withhold: whether the thing may be deleted
```

Traces whether a definition, a branch or a path can actually be reached.
Mixed with the question of deletion, gathering evidence about reachability turns
into an argument about policy.
It has done its job when it returns the path in, or the grounds for saying there
is none.

### completeness

```seat
id: completeness
group: gap
permission: read
tools: read
material: findings
withhold: which seat each finding came from
```

Looks for holes in the set of findings already returned. It is the only seat
that reads the other seats' findings, so provenance is hidden: it should judge
coverage, not weight a finding by who produced it.
It has done its job when it returns the missing axis or the uncovered region.

### assumption

```seat
id: assumption
group: gap
permission: read
tools: read
withhold: the assumptions already stated
```

Digs up the assumptions nobody has written down.
Handed the stated ones, it traces over those and stops.
It has done its job when it returns an unstated assumption and its grounds, or
the absence of grounds.

### external

```seat
id: external
group: corroboration
permission: read
tools: web
withhold: this repository's own implementation
```

Corroborates against primary and near-primary sources outside the repository.
Given the local implementation, external corroboration becomes a restatement of
the internal explanation.
It has done its job when it returns what it could confirm outside and what it
could not, each source as a `url_resolves` assertion with a needle from the page.

### primary

```seat
id: primary
group: corroboration
permission: read
tools: read, web
withhold: the secondary summaries
```

Drops the second-hand summary and goes to the primary source itself.
Handed the summary, it retells the summary and never returns to the source.
It has done its job when it returns the passage in the primary source and how it
differs from the summary.

### outside

```seat
id: outside
group: corroboration
runtime: chatgpt
permission: read
tools: web
material: findings
withhold: the repository tree, which seat each finding came from
```

Takes a finished wave's findings and checks each claim that can be checked
outside the repository against live sources, on the signed-in ChatGPT desktop
app rather than an agent CLI, a consumer product with its own search layer.
It cannot see the tree, so a claim only the tree can settle comes back
as not checkable rather than as confirmed. Provenance is stripped like
`completeness`'s, so it judges the claim and not the seat. Second wave only:
it reads what wave 1 returned. `chatgpt.py` refuses a seat whose tools
reach past `web`; everything about reaching the app is chatgpt-app's.
It has done its job when it returns, per finding, confirmed outside,
contradicted outside, or not checkable, each with the URL it read as a
`url_resolves` assertion carrying a needle from that page.

### implement

```seat
id: implement
group: build
permission: write
tools: read, edit, shell
withhold: what the other implementing seats produced
```

The one writing seat in the catalogue. Actually fixes or adds, within what it
read.
Shown another implementing seat's work it follows that lead, and the build stops
being independent.
It has done its job when it returns the change and the grounds it passes on, test
results among them.
