# hallmark: what is ours, and how a re-sync works now

`skills/hallmark` was adopted wholesale from `github.com/nutlope/hallmark@aeb42fb`. It is no
longer a copy of the donor. `SKILL.md` is a router and the Design flow lives in per-stage
files, so a re-sync is a merge and not a replacement: diff upstream against `aeb42fb`, then
apply that diff to whichever file now holds the section it touched.

This list is maintenance material and lives outside the runtime path on purpose. The
executor does nothing with it.

## Layout, and where the donor's sections went

| Donor section in its `SKILL.md` | Here |
| --- | --- |
| Steps 0, 1 | `references/flow-scan.md` |
| Steps 2, 2.5, 2.6 | `references/flow-pick.md` |
| Steps 3, 4, 5, 6 | `references/flow-build.md` |
| Steps 7, 7b | `references/flow-gate.md` |
| Component-scope flow | `references/component-scope.md` |
| `hallmark study` body | `references/verbs/study.md`, matching the donor's own `verbs/audit.md` and `verbs/redesign.md` |
| Everything else | `SKILL.md`, which is now the router |

Each stage file opens with a header the donor does not have: what it takes in, what it
settles, where it hands off. That header is the workflow spine; a re-sync must not drop it.

## Ours, not the donor's

- Frontmatter `description`, rewritten. Carries the non-firing cases, the decisive signal, the mixed-request rule, and the non-marketing surfaces. Plus `metadata.version` and `metadata.upstream`.
- `## Entry mode` in the router. Settles how much apparatus loads before any of it loads.
- `## Direction owner` in the router, and `references/escalate.md`. The reading-surface and design-surface split, the catalogue-use test, and the contest discipline including independent authorship.
- The authority-order paragraph at the head of `## Invariants`. The donor states precedence inside its step 3 reference list; here it is an invariant because every lane needs it and most lanes never open step 3.
- The bind check and its two branches, in `flow-pick.md`. Scopes diversification to independent products.
- Step 2.5's one-line bound-project statement, in `flow-pick.md`.
- Step 5's "Render evidence" preview bullet, and the de-bolded preview sample, in `flow-build.md`. The donor bolds every label; the house style bans `**` in output and outranks this skill.
- `### 7b. Render evidence`, in `flow-gate.md`. Binds ship language to a stored capture and a closed ledger, and wires `design/predelivery.py` and `design/perception_gate.py`.
- The `visual-design.md` and `ai-tone` lines in the step 3 reference list, in `flow-build.md`.
- House style over the donor's own prose: no `**` emphasis, no em dash. Three em dashes and one `**` survive as mentions rather than uses.
- `references/visual-design.md` is a symlink into `harness/global/reference/`, not a donor file.
- `leak-ok` markers on the synthetic demo addresses in the donor's HTML.

## Checking a re-sync

Re-apply, then confirm every heading above is present in the file that now owns it, and that
each stage file still carries its header. The sections are findable by heading; the inline
items are not, so read the router's invariants, `flow-pick.md`'s Step 2 and 2.5, and
`flow-build.md`'s Step 3 and Step 5 directly.
