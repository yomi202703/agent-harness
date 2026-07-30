# hallmark: house additions to carry forward on re-sync

`skills/hallmark` is adopted wholesale from `github.com/nutlope/hallmark@aeb42fb` and is
re-synced from upstream rather than maintained here. Everything below is this harness's own
and is not in the donor. A re-sync that takes the upstream file whole erases all of it
silently, so re-apply this list against the new `SKILL.md` before installing.

The list lives here rather than as markers in `SKILL.md` because the executor does nothing
with it: it is maintenance material, and a runtime doc carries only what changes what the
executor does.

## In `SKILL.md`

- Frontmatter `description`. Rewritten from the donor's. Carries the non-firing cases (chat-only text, code with no visual surface, edits preserving an existing look), the decisive signal, the mixed-request rule, and the non-marketing surfaces. Also `metadata.version` and `metadata.upstream`, which the donor does not have.
- `## Entry mode`. Whole section. Settles how much apparatus loads before any of it loads.
- `## Direction owner` and `### On a design surface, escalate before building`. Whole sections. The reading-surface / design-surface split, the catalogue-use test, and the escalation discipline.
- Step 2 bind check, from "Bind check first." through the "No bind" bullet, plus the pointer to "Direction owner". Scopes diversification to independent products.
- Step 2.5 opening line, the one-line bound-project statement that replaces the rotation block.
- Step 5 preview, the "Render evidence" bullet.
- `### 7b. Render evidence`. Whole subsection. Binds ship language to a stored capture and a closed ledger, and wires `design/predelivery.py` and `design/perception_gate.py`.
- Reference list, the `visual-design.md` line declaring that the house style outranks this skill and naming the two live conflicts.
- Reference list, the `ai-tone` prose-layer handoff line.
- Step 5 preview, the emitted format sample. The donor bolds every label; the house style bans `**` in output and outranks this skill, so the sample carries no bold and the format line says why.
- House style applied throughout the donor's own prose: no `**` emphasis, no em dash.

## Elsewhere in the package

- `references/visual-design.md` is a symlink into `harness/global/reference/`, not a donor file.
- Synthetic demo addresses in the donor's HTML carry `leak-ok` markers.

## Checking a re-sync

Re-apply, then confirm each item is present in the new file before install. The sections are
findable by their headings; the inline items are not, so read Step 2, Step 2.5, Step 5 and
the reference list directly.
