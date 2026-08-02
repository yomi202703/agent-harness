<!-- skill-shape パス ── SKILL.md を「実行 instance への前向き指示」に整える(README 声/履歴/hedging/emphasis/WHY bloat を削る)。rika-chan のパス: 名指し単独走行のほか、総合走行でも step 0 の scope に作成・実質変更された SKILL.md がある時にその1枚を対象に走る(無ければ自己スキップ)。手順の真実はこの1箇所。 -->

# skill-shape

A SKILL.md is a forward instruction to the model instance that will execute it: not a README about the skill, not a changelog. Its runtime reader is the model, not a human: it reads every token and does not skim, so the body is not written to be scanned. Bloat is the symptom; writing for the wrong reader is the disease.

## Scope
- Shapes one skill: its description, its body, its reference/*.md files, its directory. A reference/*.md is also read by the executor at runtime, so the same forward-voice rules below apply to it.
- Owns shape, voice, and structure. Not the domain content of the skill being built, and not whether its logic is correct. Not whether the skill should exist: invoke `superpowers:brainstorming` alongside for that.
- The forward-voice discipline below is the standard for every model-facing instruction doc. CLAUDE.md is one, and rika-chan's claude-md pass shapes it to the same standard, so route CLAUDE.md there rather than here.
- Present the result as a diff; the author ratifies. Do not silently overwrite.
- Self-authored edits are in scope and are the highest-risk case. One edited line of an instruction doc triggers the pass on those lines; do not self-skip on "no skill changed". Same-process bias peaks here, so apply the Ship gate by re-reading the changed lines rather than from memory. This is mechanical detector-application rather than the load-bearing judgment that stays in main, so run it as an independent fresh-context lint when the writer is the author.

## Skill or ambient: decide before you shape
The audiences below place a line inside a skill. First catch the lines that do not belong in a skill at all. A skill is on-demand: its description reaches the router only on budget, its body only on a matching intent. A line needed every session does not fit: it waits for a trigger an always-true need never fires, and it spends the always-visible trigger surface, a scarce resource, on knowledge that will not auto-fire. Route such a line out before you write the skill:
- Needed every session as live state (current TODO/STATUS, open items) → a SessionStart hook.
- Needed every session as a standing rule (a convention, an output constant) → repo or global CLAUDE.md.
Hand both ambient cases to rika-chan's claude-md pass; it owns their placement, freshness, and removal. Keep a line in a skill only when the executor recognizes a specific intent that should load the body. Every-session is necessary, not sufficient: a line that matters only inside one task stays a skill even if it recurs.

## Write the body for the executor (the core)
The body is read only by the future instance running the skill. Write to it: imperative, forward, only what it acts on. Cut everything else:
- No README-voice. Not a sentence describing the skill from outside: tell the runner what to do.
- No emphasis markers, by any mechanism. `**` bold, italics, all-caps on ordinary words, and decorative 必須/重要 flags are all salience for a skimming human, and the reader does not skim. State the rule once, plainly. Keep caps that name things and structure that segments (headings, lists, code fences); drop typography that only ranks attention.
- No manual hard-wrapping. One paragraph is one line; mid-paragraph line breaks are column-fitting for a human reading raw text in an editor, and noise to the model. Let it soft-wrap. Blank lines between blocks, and breaks between list items, are structure: keep those.
- No history, no dates. No "previously…", "changed from…", no "(2026-… 決定)" stamps, no past versions or superseded behavior. The executor needs the current rule, not when it was decided or how it changed. That is maintenance material, never the body.
- No defensive hedging. Do not enumerate irrelevant conflicts, collisions, or edge cases that will not occur. State the real path; let a rare case be handled when it appears. The hedging and show-dont-tell detectors in reference/detectors.md catch the recurring forms (try to / where appropriate / as needed / ideally; a guideline-titled section that is all bullets with no example).
- WHY is two kinds. Provenance WHY, why we chose it and when and from what source and with what measured numbers, is zero: it lives in decisions/architecture, never in a runtime doc. Load-bearing WHY, the one clause that fixes a rule's scope or stops the executor overriding it, stays at one clause.
- No imported output-design rules. Patterns for shaping CLI output or another tool's UX target a different medium than a natural-language body, and the framework-by-framework mapping is maintenance.
- One default path, not a menu. Name one tool or one way plus an escape hatch; enumerating alternatives makes the executor rank options it will not take.
- Shared preconditions live in one invariants block near the top; later rules and examples reference it and never restate it.
- A WRONG → CORRECT minimal pair is allowed only where the wrong form is the executor's actual default mistake: one pair, one correction. Never a per-rule catalog of wrong forms, because every WRONG line is tokens the executor must read.
Test each line: does the executor do something different because of it? If not, cut it.

## Three audiences (decides where a line goes)
- description → the router deciding whether to load the skill, from this string alone. Discriminative: what it is, what it is not, concrete triggers. No history or changelog voice: not "旧 X を吸収", "previously", "now unified", "統合した". Parenthetical origin notes are the tell; strip them. The highest-leverage text in the skill; write it last.
- body → the executor, under the rules above.
- supporting files (scripts/ reference/ templates/) → loaded on demand: code, lookup knowledge, emitted skeletons. Referenced from the body, never inlined. When you reference one, name what it holds and when to open it, so the executor can decide without loading it.
- maintenance material → never loaded at runtime: design notes, decisions, tests, history. Where WHY and the past go to live.

## Directory
SKILL.md is the only guaranteed-loaded file. Everything else is optional, added by necessity: no empty scaffolding.
- scripts/ only if code runs; reference/ for read-at-runtime knowledge; templates/ for emitted artifacts.
- Keep reference/ one level deep from SKILL.md: deeper nesting gets partially read; give a reference file past ~100 lines a short table of contents. A deterministic procedure goes in a script, not prose: a script is executed, not loaded, so it costs no context.
- Keep maintenance material and generated data out of the runtime path and out of version control.
- To change an existing layout, move files reversibly (branch, preserve history, follow every reference, verify): never delete-and-recreate.

## Ship gate (before done)
- Forward instruction, not README; no history, no dates; no defensive conflict-hedging; no emphasis markers; no manual hard-wrapping; WHY ≤ one clause and provenance WHY = zero. Run the canonical detector table (reference/detectors.md) over the changed doc to catch these mechanically.
- Shared preconditions sit in one invariants block, not restated per rule; WRONG → CORRECT pairs appear only at default-mistake traps.
- Description is discriminative: names what the skill is not, plus triggers; a stranger instance could route from it alone. Fits the 1024-char platform cap.
- Body under ~30 KB, aiming far lower. Measure bytes, not lines: a line is a paragraph or a list item, so the no-hard-wrapping rule above cuts line count without cutting one token the executor reads, and two bodies of identical cost sit hundreds of lines apart on wrapping style alone. Past the marker the overflow is reference material: split it out.
- A vendored body, adopted wholesale from upstream and kept on re-sync, is measured with everything else and judged apart from it. Splitting it forks the donor, and the fork is paid at every re-sync while the size is paid at every fire, so which wins is a decision recorded in decisions, never a lint verdict: record the size as a standing cost and re-open it at the next re-sync. House additions inside a vendored skill are yours and are in scope unconditionally.
- Only necessary directories; generated data kept out of version control.
- Frontmatter is exactly name + description; name = the kebab-case directory name.
- No misplaced lines: nothing that must affect every session is buried in this skill: live state went to a hook, standing rules to CLAUDE.md.

## Unobserved (the pass's 未観測 count)
Report a count with its breakdown, zero included. What it counts here:
- A detector hit whose verdict was held: the use-vs-mention call could not be made from the line and its section alone.
- A gate item that could not be checked mechanically on this skill, so the ship gate rests on reading alone.
- A vendored body whose size was measured but whose split-versus-resync decision is not this pass's to make.
