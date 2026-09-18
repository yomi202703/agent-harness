<!-- 正典 detector 表 ── AI-writing tell と forward-voice の平文検出器を1箇所に。doc-sync の準拠判定と skill-shape の ship gate が両方ここを参照する。手順の真実はこの1箇所(散在させない)。 -->

# detectors

The plain-text detectors for AI-writing tells and forward-voice violations. doc-sync's compliance verdict and skill-shape's ship gate both apply this list; state each detector once here, reference it there, never restate the greps inline. The model runs each grep itself and judges each hit; a detector emits a candidate list, never an auto-edit.

Run `sh detect.sh <files>` (or `--staged`) to apply the existence-class rows (bold-emphasis, em-dash, history-voice, hedging, negative-no-positive) in one pass instead of assembling the greps from memory; `sh detect.sh --jaccard A B` computes the README-duplication word-Jaccard. The occurrence/context rows (weak-in-critical, show-dont-tell) need section structure, so read them from the table below rather than the runner.

The executable copy of the existence rows is `detector_rules.py`, which the runner and the `shape-guard` hook both call, so the patterns live in exactly two places: this table and that module. The hook runs the naming rows over the lines a write introduces and leaves `negative-no-positive` to the deliberate audit, because correct instruction prose pairs a negative with a positive constantly and surfacing that at every write reports the normal form.

| id | type | pattern | scope | fix-mode |
|----|------|---------|-------|----------|
| bold-emphasis | existence | `grep -n '\*\*' <files>` | instruction docs + four-role docs + commit messages | auto-fix in self-authored text (strip); surface in owner-authored prose |
| em-dash | existence | `grep -n '—' <files>` (literal U+2014; `──` U+2500 doubled is allowed and does not match) | same as above | never emit in own writing; surface in existing prose (replacement is context-dependent: `-` / `:` / a new bullet / `──`) |
| history-voice | existence | `grep -nE 'gen=[0-9]\|20[0-9][0-9]-[0-9][0-9]\|かつて\|時代\|退役' <files>` | SKILL.md, reference/*.md, CLAUDE.md | strip if self-added this run; surface otherwise |
| hedging | existence | `grep -niE 'try to\|where appropriate\|as needed\|ideally' <files>` | instruction docs | surface (context-dependent); curate to hedges that actually recur in these docs, never import a generic prose-lint corpus |
| weak-in-critical | occurrence | a hedging word under a section whose header matches critical/important/required/mandatory/must | SKILL.md, reference/*.md, CLAUDE.md | surface; a section-scoped refinement of hedging, drop if it only echoes it |
| negative-no-positive | existence | `grep -niE "don't\|never\|avoid\|do not" <files>` | CLAUDE.md, instruction docs | surface; the model judges whether a paired positive (instead / prefer / always / use) appears on the same, next, or prior line ── a negation activates the pattern it forbids. High-recall: a prohibition-heavy spec (skill-shape's own body) over-matches, so judge each in context |
| show-dont-tell | occurrence | a `##` section whose body is all `-` bullets with zero code fence or example | SKILL.md, reference/*.md | surface |
| commit-tells | existence | `git log <C0>..HEAD --format='%H %s%n%b' \| grep -n '—\|\*\*'` | commit messages | fix before commit |

## Writing a path detector
Put a right boundary on it. A pattern like `[\w-]+\.(?:ts|js|sh)` with nothing closing it matches `wb.sh` inside `wb.sheets`, and most of what it returns is noise. In these repositories the workable cut is to take only tokens containing `/` as candidates: a bare `X.ext` is nearly always an output filename or a property access, and an OOXML content type (`application/...`) reads as a path too.

## Self-referential FP
This file names the literal `**` and `—` and the history-voice trigger words to define what they match, so a run whose scope includes this file flags its own rows. That is expected: judge every hit by whether the token is used as an emphasis/AI-tell (a violation) or named as the thing being detected (not one). The same use-vs-mention rule covers the leak scanner's `leak-ok` and denylist literals.

## Anti-bloat
These detectors target the tells that actually recur in this repo's docs and commits, not a general English style guide. A false positive is suppressed individually (judged in context, or noted as a recorded divergence), never by loosening a pattern or importing a broad ruleset.

## Suppressing one line
Put `detect-ok: <reason>` on the line, inside an HTML comment in markdown:

    ## skill の設置と退役  <!-- detect-ok: forward topic name, not a retirement record -->

The reason is required. A bare marker is refused and reported, because a suppression carrying no argument cannot be told apart from abandoning the rule. A marker on a line that no longer matches anything is reported as stale, so suppressions do not outlive what they excused; that is the same shape as leak-check's STALE-SUPPRESSION report. Suppression is per line and does not reach the next one.

Reach for this only after judging the hit a mention rather than a use. Rewording the line to dodge a pattern is the failure this mechanism exists to prevent: the marker leaves the reason on the page where the next reader can disagree with it.
