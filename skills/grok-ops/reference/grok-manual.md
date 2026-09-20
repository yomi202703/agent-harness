# Grok operating manual

Read this before sizing a grok dispatch, before wiring one, and before reading a failed-looking run as a model failure. The common failure here is not grok returning bad work: it is a task sized to a prejudice, or a launch wired wrong and the wreckage read as incompetence.

Most wiring rows were taken against grok CLI 1.0.0 (`grok 1.0.0 (3cd0d0cbcebe) [stable]`) on mac-main. This machine is now on 1.0.5 (`5115b46bc909`). Rows dated 2026-08-24 (`--json-schema` suppresses tools, §4.6; re-measured on 1.0.24 in d-ah-20260910-005 and still nondeterministic) and 2026-08-25 (deny-prefix vocabulary, `inspect` flags, the single-turn hole, d-ah-20260825-003) are 1.0.5 measurements and supersede the 1.0.0 line they sit next to. Re-measure the rest before trusting it against a newer build; §7 records what each claim rests on. Treat `~/.claude/skills/seats/reference/grok-json.md` as stale: it was taken on 0.2.112 and one of its constants has already moved (§4.1).

Model and CLI move on separate clocks, and 2026-08-12 moved only one of them. `grok-4.6` shipped and became the default while the CLI stayed on 1.0.0, so §4's wiring chapter carries over untouched and §2's benchmark reading does not. Re-measured on 4.6: the effort menu (§1, §7), the model list (§5.4), the billing label (§7), and the published benchmark table (§2). Everything else here was taken against 4.5 and is inherited on the argument that a post-training upgrade on an unchanged base does not move CLI-side behaviour. That is an argument, not a measurement.

| § | Holds |
|---|---|
| 0 | Operator card. The whole hot path, if you are dispatching now |
| 1 | Standing defaults: model, effort, timeout, permission flags |
| 2 | Published benchmarks, and how far each one can be pushed |
| 3 | What to hand it, where it genuinely fails (3.1), image and video (3.2) |
| 4 | Wiring traps that make a correct run look like a failing one. The chapter that prevents the most damage per line read |
| 5 | Launch recipes, the complete flag reference (5.1), the undocumented tools (5.2, 5.3), what a run loads before your prompt (5.2a, 5.2b), the subcommand surface (5.4), the ACP entry point (5.5) |
| 6 | Ordered triage for a run that looks failed |
| 7 | Model spec, pricing and the 200K cliff (7.1), what the measurements rest on |
| 8 | The five shapes underestimation takes in practice |
| 9 | Open items: what is unverified, and what on this machine still acts on a refuted conclusion |

---

## 0. Operator card

If you are mid-task and dispatching now, this is the whole hot path. Everything below it is evidence for these lines.

```bash
grok -p '<prompt, ending in an OUTPUT CONTRACT that embeds the schema>' \
  -m grok-4.6 --effort high \
  --tools "read_file,grep,list_dir,run_terminal_cmd" \
  --cwd /path/to/repo \
  --output-format json    # NOT --json-schema on a tooled dispatch: 1.0.5 always blind, 1.0.24 3 of 6 blind - see 4.6
```

- Pin `-m grok-4.6 --effort high`. Never inherit from host config, and note that not pinning now silently means something different than it did before 2026-08-12: the default moved from 4.5 to 4.6 under every dispatch that left the model to the host.
- The effort menu is per model, and the CLI validates it locally. `xhigh` exists on 4.6 and not on 4.5; `max` exists on neither and never did. A wrong level costs nothing - exit 1 before any API call, naming the allowed set. Stay on `high`: it is the model's own default and the level every published 4.6 figure was taken at (§2), so `xhigh` buys something unmeasured at an unmeasured price, and reasoning tokens bill as output. If you use it, treat the run as a probe and record what it cost (§9).
- Never pass `--json-schema` to a dispatch that needs tools. On 1.0.5 it forced the structured reply on the first turn and suppressed every tool call; on 1.0.24 it does so in 3 of 6 dispatches (d-ah-20260910-005), so the worker may return a schema-shaped blank that parses clean, and the same command line may work on the next run (§4.6). Put the schema in the prompt as an OUTPUT CONTRACT, pass `--output-format json`, and take the last JSON object from `text`. `--json-schema` stays right for tool-free jobs, and there `structuredOutput` is still the field to read - never `text`.
- No `--permission-mode`. If a headless run must not stall on approval, the flag is `--always-approve`, and it approves everything - so bound `--tools` is the containment.
- `--tools` takes filter names, not display names. `run_terminal_cmd`, not `run_terminal_command`. `web_search`/`web_fetch`, not `open_page`. One bad token silently voids the whole list and hands the worker 22 tools including `write` and the shell. `--disallowed-tools` has the same trap.
- Canary by counting tools, never by asking whether it has a capability. Bound = your tokens + 2 for file/shell lists. A list that includes `web_search`/`web_fetch` also surfaces `open_page`, `open_page_with_find`, `search_tool`, and `use_tool` — measured `--tools web_search,web_fetch` → 6, not 4 (§4.3). 22 = voided. 32 = the flag never reached the CLI.
- Depth 0 is `--disallowed-tools Agent`. `--no-subagents` does not work.
- If something must not happen, write a deny rule - `--deny 'Bash(rm *)'`. Deny rules are repeatable, enforced, and beat `--always-approve`; a `--tools` allow-list is one typo from granting everything. Two traps, both measured (§4.3d): a **bare misspelled** prefix is never validated, so `--deny Wrrite` exits 0 and protects nothing, and a pattern rule blocks that shape only - a worker denied `Bash(rm *)` used `unlink`. Bare `Bash` removes the shell. A third trap landed on 1.0.5: `--deny NotebookEdit` (bare or parenthesised) exits 1 with `unsupported tool prefix: NotebookEdit` before any model call — it was a known prefix on 1.0.0. Spell-check the prefix set on the running CLI, not against this card. Full flag list in §5.1.
- Timeout is not a flag - wrap the process; 900s (seats: 1800s).
- A second pass over the same material is a resume, not a fresh process: `--resume <sid>` with `GROK_AUTO_COMPACT_THRESHOLD_PERCENT=35` in the environment, and a brief that carries only the diff and the dispositions. Measured 2026-09-02 at roughly half to a fifth of the fresh cost with findings held (§5.6). The cache is cold across the gap, so the saving is the re-reading skipped, not cache hits.
- Keep a request under 200K tokens. Crossing it doubles the rate - reportedly on the whole request, not the overage. The window is 500K, but only its first 200K is at list price (§7.1).
- If the side effect did not happen, suspect a permission cancel - not the model. It can look like a fluent 7-second answer describing work it never did. Stopped after one turn → `--max-turns`, or a search worker whose X/web calls are backend tools and do not increment `num_turns` (§4.3e, §4.6). Triage in §6 before blaming grok.
- Size the task up, not down. 4.6 beats 4.5 on every benchmark its vendor publishes, ties the second-best frontier model on the general intelligence index, and leads on knowledge work. It also draws - `image_gen` has never failed a call here (294/294), though what it draws has failure modes (§3.2). Never assert it lacks a capability; enumerate its tools instead.
- Two things that used to be on this card are gone, and their absence is the point. Terminal-shaped work is no longer where grok is strongest: on Terminal-Bench v3.0 it is last of four (§2). And the ~4× output-token advantage was a 4.5 figure that nobody has re-derived on 4.6, so it is a lead to re-measure, not a number to quote.
- This machine is already in always-approve. `~/.grok/config.toml` sets it under `[ui]`, so a dispatch that passes no permission flag is still approving everything (§4.3d). And a deny rule committed to a repo is inert until the folder is trusted, silently - pass containment as `--deny` at the dispatch site, never as a file in the checkout (§4.3f).
- Run `grok inspect` in the dispatch's own cwd before wiring anything. It has no `--cwd` flag (`error: unexpected argument '--cwd'`, measured 1.0.5); `cd` first. It costs no model call and prints what actually resolved: instruction files, MCP servers, hooks, skills, permission rules, and each compat cell's source. A bare run carries the owner's global CLAUDE.md, twelve of claude's hooks and claude's permission rules, and the rules cannot be switched off (§5.2b). The `GROK_CLAUDE_*` twins do not strip grok-native user skills under `~/.agents/skills/` — `grill` and `task-list` still load as `user` with those twins off. This is the input side of the dispatch, and `--help` does not show it.

Everything else - why each line is true, what breaks when it is ignored, and where the numbers came from - is below. §4 is the wiring chapter and prevents the most damage per line read.

---

## 1. Standing defaults

From the global `Do it yourself` policy, restated so a dispatch site never has to guess:

| Setting | Value | Why |
|---|---|---|
| Model | `grok-4.6` | Pin at the dispatch site. Never leave it to the host's config - and re-read any dispatch that did, because the unpinned default changed under it on 2026-08-12. |
| Effort | `high` | 4.6's menu is `low`, `medium`, `high`, `xhigh`; 4.5's is the same without `xhigh`; `max` is on neither. The menu is per model and enforced locally, so a wrong level exits 1 with the allowed set named, before billing anything. `high` is the default and the level every published figure was taken at (§2). |
| `--permission-mode` | omit the flag entirely | See §4.2. If a headless run must not stall on approval, the flag for that is `--always-approve`, which is a different subsystem - pair it with a bound `--tools`. |
| Depth 0 | `--disallowed-tools Agent` | Not `--no-subagents`, which is measured not to block spawning (§4.3c). |
| Timeout | 900s (seats: 1800s) | Not a CLI flag - wrap the process (`timeout 900 grok …`, or your runner's own timeout). `seats` applies 1800s as a subprocess timeout (doubled from 900 on 2026-09-01; open-ended hunt seats were killed mid-reasoning at 900). A long agentic run legitimately reaches it. |
| Structured output | `--json-schema '<schema>'` | Read the result from `structuredOutput`, never from `text`. Skip it only for a fire-and-forget job with no answer to parse, such as the image recipe in §5. |

---

## 2. What grok is actually measured at

Published figures for Grok 4.6 (released 2026-08-12), with 4.5's score beside each one so the delta is visible. xAI describes 4.6 as a post-training upgrade on an unchanged base: a longer supplemental training run, SFT trajectories regenerated using 4.5, and reinforcement learning in agentic environments. All of these are vendor-reported or vendor-derived. Every score in the table is at `high` effort, 4.6's included - no published figure exercises `xhigh` (§1).

| Benchmark | Grok 4.6 | Grok 4.5 | Field |
|---|---|---|---|
| Artificial Analysis Intelligence Index | 61 | 56 | GPT-5.6 Sol Max 61, Fable 5 Max 62 - tied second, one point off the lead |
| GDPval-AA v2 | 1753 | 1526 | Fable 5 Max 1741, GPT-5.6 Sol Max 1728 - nominally first, but inside AA's confidence interval |
| AA-Briefcase | 1577 | 1313 | Fable 5 Max 1574, GPT-5.6 Sol Max 1502 - nominally first, but inside AA's confidence interval |
| Harvey LAB (Vals) | 15.8% | 12.9% | Fable 5 Max 11.3%, GPT-5.6 Sol Max 2.5% - leads, and not narrowly |
| CursorBench v3.2 | 69.9% | 66.7% | Fable 5 Max 70.5%, GPT-5.6 Sol Max 67.2% - second |
| FrontierCode v1.1 (Extended) | 61.3% | 56.6% | Fable 5 Max 63.6%, GPT-5.6 Sol Max 60.6% - second |
| APEX-Agents | 57.5% | 47.1% | Fable 5 Max 59.2%, GPT-5.6 Sol Max 56.7% - second |
| APEX-SWE | 56.4% | 53.6% | Fable 5 Max 58.8% - second of the two reported |
| DeepSWE v1.1 | 65.9% | 54% | GPT-5.6 Sol Max 73%, Fable 5 Max 70% - trails, and not narrowly |
| Terminal-Bench v3.0 | 26% | 15.7% | GPT-5.6 Sol Max 34.6%, Fable 5 Max 34.1% - last of four |

A caution on the two nominal firsts. One outlet reads GDPval-AA v2 and AA-Briefcase as statistical ties, on the grounds that both margins sit inside Artificial Analysis' own published confidence intervals. Write them as "at the frontier", never as "beats".

What is not on this table, and why that matters. SWE Marathon, SWE-Bench Pro, the Coding Agent Index, output tokens per resolved task and serving speed all carried the previous edition's argument, and none of them appear in 4.6's published material. The benchmark set was substantially swapped rather than extended. So every 4.5-era conclusion that rested on those rows is now unsupported rather than refuted - including the ~4.2× output-token advantage, which was the single most load-bearing number in this document and has no 4.6 successor. Do not quote it as current, and do not assume it decayed either; it is unmeasured.

The honest reading. Grok 4.6 beats 4.5 on every benchmark its vendor publishes, and the margins are wide rather than incremental - 15.7 to 26 on Terminal-Bench v3.0, 54 to 65.9 on DeepSWE, 1313 to 1577 on AA-Briefcase. Against the frontier the pattern is mixed and legible: it is at or near the top on knowledge and long-horizon work, second by a small margin on the coding-agent benchmarks, and clearly behind on the two hardest execution benchmarks. So:

- "Only give grok simple tasks" remains unsupported, and 4.6 makes it harder to argue than 4.5 did: a model tied for second on a nine-benchmark composite index is not a model for simple tasks.
- Where it now genuinely leads is knowledge work, not code. Harvey LAB is the one benchmark where it wins outside the noise, and it wins there by a factor. GDPval-AA and AA-Briefcase are frontier-level. This is close to the inverse of how this manual read 4.5.
- The terminal claim is withdrawn. The previous edition called grok "tied at the frontier on terminal work" from Terminal-Bench 2.1, where 4.5 sat third at 83.3% inside noise. On v3.0 grok is last of four, 8 points behind both leaders. The two editions are different benchmarks and v3.0 is plainly much harder, so this is not a measured regression in the model - but the claim it supported has no support any more, and 4.6's own rise on v3.0 does not close a gap that also widened. Do not route work to grok because it is terminal-shaped.
- The defensible caution has moved from "hard single-shot reasoning" to something better evidenced: the two benchmarks grok clearly loses, DeepSWE and Terminal-Bench, are both execution benchmarks with a loop. That is the opposite of the 4.5-era reading, and it is worth holding loosely, because a vendor's own table is a weak instrument for locating its model's weaknesses.
- The cost argument now has to be made from the rate card rather than from token efficiency. §7.1's rates are unchanged from 4.5 and remain roughly half of what comparable frontier models charge, which is a real and checkable advantage. The per-resolved-task ratio that used to carry this bullet is gone until someone re-derives it.

Media belongs in the same argument and is not on this table. Grok Imagine Image 2.0 sits #2 Overall Elo on both the Text-to-Image and the Image Edit Arena, behind GPT-Image-2. That is a third-party leaderboard rather than an owner measurement, and the vendor's typography claims carry no independent verification; what is owner-measured is §3.2. Treat "grok is a coding CLI" as a false premise: it draws, and on this machine it draws a lot.

---

## 3. What to hand it

Sized to §2, not to habit. Grok is a competent primary executor, not a lookup service.

Hand it freely:

- Knowledge work with a long horizon - research, analysis, drafting against sources, professional-domain reasoning. This is 4.6's strongest measured axis and the one place it wins outside the noise (Harvey LAB, §2). It is also the axis this manual used to rank last, so check habit here rather than reading down the list.
- Image work - slides, mock-ups, illustration, page renders. See §3.2 for what it does and does not get right; the summary is that generation is strong and revision is the weak axis.
- Multi-turn implementation against a real repo - edit, run, read the failure, iterate. Solidly second-tier on the coding-agent benchmarks rather than leading: CursorBench 69.9 against 70.5, APEX-Agents 57.5 against 59.2. Close enough that price decides it.
- Broad fan-out search and acquisition, schema-constrained, many workers in parallel.
- Adversarial roles - refuter, verifier, second reader - where an independent context is the point. `seats` already does this.
- Anything where cost per unit of work dominates, on the rate card rather than on token efficiency: half the list price of comparable frontier models, provided the request stays under 200K (§7.1).

Reach for something else only with a named reason:

- Second reader that must sit on a different vendor than the first - a vendor-diversity requirement, not a capability judgment.
- A capability grok lacks at the dispatch site.
- The hardest execution work, where a loop runs long against a real environment. This is where the published gap is widest and it is the one entry on this list backed by two benchmarks rather than an argument: DeepSWE 65.9 against 73, Terminal-Bench v3.0 26 against 34.6. Note that this replaces the previous edition's caution, which said the opposite - terminal loops were the recommendation and single-shot reasoning was the caution. The general-intelligence gap that carried that caution has since closed to a point (61 against 62), and the execution gap is the one that stayed open.

Do not hand a task down a tier because "it's grok." That is the prejudice this document exists to remove. Size the task to §2.

### 3.1 Where grok genuinely does fail

These survived the audit as real model-side limits. They are narrow and none of them justify a tier downgrade - they justify shaping the dispatch.

- Large single-batch work gets silently truncated. Given 121 items to merge in one call it returned decisions for 45. Fixed by chunking at 20 with a growth mechanism. Chunk anything with more than ~20 units of work; do not trust a single big batch. Chunking pays twice: it also keeps a request under the 200K billing cliff (§7.1).
- Path handling is clumsy. 2,539 tool errors across 1,209 sessions, dominated by `read_file` on a directory (209 hits) and `read_file` on paths that do not exist (326 files). Runs usually still complete - one session finished successfully with 39 tool failures - but it burns turns. Giving `list_dir` alongside `read_file` helps.
- It invents MCP tool names. Calls `recall__recall`, `bash__run`, `filesystem__write_file` when the only connected tool is `recall_search`, and calls tools with empty required args. The fix is mechanical, not a prompt plea: have the worker call `search_tool` first - it returns each MCP tool's exact `tool_name` and its `input_schema` (§5.3) - or paste the exact ids into the prompt yourself.
- Rare thinking-tail repetition. `doom loop detected: tail_repetition:8@thinking`, with the CLI aborting 32 chunks in the worst observed session. Rare, real, and the CLI recovers on its own.
- Last-mile stops. Seven of eight workers produced correct work then stopped before committing. Recorded as open - a codex smoke run failed at the same step, so it is not established as grok-specific. Do not cite this as a grok property yet.

Note what is not on this list: reasoning quality, instruction following, and task complexity. No audited failure was attributable to the task being too hard for grok.

### 3.2 Image and video

grok is an image generator, not only a coding agent. That sentence has had to be discovered twice on this machine (§8, pattern 5).

The tools. Four media tools ship in CLI 1.0.0 and all four are present on this account: `image_gen`, `image_edit`, `image_to_video`, `reference_to_video`. All four are valid `--tools` filter names and bind correctly (measured: `read_file` plus all four returns exactly 7). The bundled `imagine` skill warns that the video tools "may not exist - verify they're available before calling them"; on this install they do.

Video is blocked by the account, not by the model. `image_to_video` was called twice on 2026-07-26 and both calls failed in under 300 ms with:

```
Video generation failed with HTTP 400 Bad Request:
{"code":"invalid-argument",
 "error":"Zero Data Retention teams must provide output.upload_url for video generation."}
```

The CLI tool exposes no `output.upload_url`, so on a Zero Data Retention tenancy the CLI video path cannot complete at all. That is a tenancy property. It says nothing about whether the model can animate, and it will not be fixed by prompting. If video is needed, the route is the HTTP API with an upload URL, which has never been exercised here (§9.11). `reference_to_video` has never been called.

SUPERSEDED 2026-08-24: the block no longer reproduces. A minimal probe (image_gen of a test image, then image_to_video on it, grok 1.0.5, prompt-contract route) succeeded on both calls; the output was verified on disk, not from the worker's account of itself - a 6.04 s, 544x544 mp4 with a video and an audio stream, under the session's `videos/1.mp4` (the video twin of the §5 image path). Running tallies: `image_to_video` 1/3 lifetime, 1/1 since 2026-08-24. Whether the tenancy was reclassified or a newer CLI supplies the upload URL was not established - only that the CLI path now completes. `reference_to_video` remains never-called.

Counts, and a warning about how to count. By event timestamp across all `events.jsonl`: `image_gen` 294 all-time - 2 on 07-26, 131 on 08-08, 123 on 08-09, 38 on 08-10. `image_edit` 15, every one of them on 2026-08-08. An earlier pass reported "243 in the 08-09..10 window, plus 3 edits" by filtering session files on mtime; a file touched on 08-09 carries 08-08 turns inside it, so that window bled. Filter media history by the timestamp on the event, never by the file's mtime.

What the CLI actually exposes (measured across the `image_gen` calls above, cross-checked against the skill contract):

- `image_gen` takes `prompt` (required) and `aspect_ratio` (optional) and nothing else. No model, seed, `n`, `count`, size, quality, or style. Variations means N separate calls.
- `image_edit` takes `prompt` plus `image` - one or more filesystem paths or `data:image` base64. `aspect_ratio` only matters for multi-image edits.
- Output is always `.jpg` under the session's `images/` directory, numbered `1.jpg`, `2.jpg`, …, even when the edit input was a `.png`.
- `aspect_ratio` selects framing at a fixed ~1 Mpx budget, not resolution. Measured: 1:1 → 1024×1024, 3:2 → 1248×832, 2:3 → 832×1248, 4:3 → 1152×864, 16:9 → 1280×720, 9:16 → 720×1280. 16:9, which every slide uses, is the smallest of them. You cannot buy legibility with framing.

Do not confuse the CLI tool with the model. For a full day this machine treated `image_gen`'s two-argument schema as a property of xAI's image models and concluded reference images were impossible. They are not: the HTTP API documents `POST /v1/images/edits` with `grok-imagine-image-quality` accepting a reference image, and `grok-imagine-video-1.5` taking multiple references. That path has never been executed here - it is vendor documentation, not measurement. What is measured is the narrower true statement: *the CLI `image_gen` tool cannot take a reference image.*

Reliability, measured. The image calls do not fail. Across every session on this machine: `image_gen` 294/294 success, `image_edit` 15/15 success, `image_to_video` 0/2 (the tenancy block above). Latency from `unified.jsonl` for the 82 executions inside its window: 3.9–13.5 s, median 6.3 s. Note what this does and does not say - it is transport success, not drawing quality. Every failure below is about what was drawn, not about the call:

| Task | Verdict |
|---|---|
| Long Japanese prose and tables | works - a 7-column × 6-row Japanese table came back with not one broken glyph |
| Dense Japanese page against an OCR gate | works - 90 specified strings, missing 0 / extra 0; the only real deviation was `──` rendered as `⟶` |
| Structured English slide, deliberate holes | works - box order, arrows, exact strings, and intentionally-blank slots all correct |
| Localized `image_edit` on English | works - 94% of pixels identical outside the edited box |
| Localized `image_edit` on Japanese | fails, two ways - "delete that line" also destroyed two adjacent red boxes; "fix 時時 to 時" moved 2.4% of pixels and did not fix the character |
| Counting discrete objects | fails - a bar labelled `34 / 100` was drawn with ~90 dots |
| Obeying an over-specified box-by-box layout script | fails - seven boxes where six were asked for |
| Leaving identity fields empty | fails toward invention - filled a footer with a firm mark `STRATEGIC ADVISORY`, a copyright and a document id, none of them commissioned |
| Inventing page structure from content alone | weak - hierarchy collapses to a flat stack without a layout or a reference to look at |
| Real client consulting page, well-commissioned | works - reproduced in 43 s for $0.07 with every number correct (n=1) |

The shape of the rule. Generation is strong and cheap; surgical revision is the weak axis, and it is weaker in Japanese than in English. The rule adopted here after measuring it: do not edit - fix the spec and regenerate. Keep the spec as the source of truth and the image as a view of it. Where content must be exact and dense - fourteen numbers on one page - route to code (HTML/CSS render) instead; on one 14-slide run, 4 slides needed regeneration through `image_gen` versus zero glyph collapses through an HTML render. That is a routing decision about the medium, not a verdict about grok.

Cost. A bare `image_gen` call is ~$0.035 and ~35 s. The same commission through an unstripped agent that reads the repo first was $1.11 and 521 s over 66 tool calls - 30× the cost, and almost none of it was drawing. If images are expensive, suspect the harness before the model.

---

## 4. Miswiring → misreading

Every row below is a way a correct grok run is made to look like a failing one. Check these before concluding anything about grok's ability.

### 4.0 What actually fails, by volume

Mined from this machine's own history: 8,442 grok session files, 1,474 candidate Claude transcripts, the decisions ledger, and the CLI event logs. Counts are from event records, not impressions.

| Cause | Volume | Whose fault |
|---|---|---|
| Headless permission cancel (`yolo_mode=false`, non-interactive) | 728 of 810 cancelled turns, ~379 sessions | caller |
| Model tool-use mistakes (`read_file` on a directory or a bad path) | 2,539 tool errors across 1,209 sessions | model |
| Inference abort before the first token | 110 of 124 error-sessions produced nothing at all | platform |
| `--max-turns` set too low | 54 cancels, 33 of them `limit=1` | caller |
| Operator pressed Esc / send-now | 26 cancels | neither |

Read this table before forming any opinion about grok. The single largest cause of a grok run "doing nothing" on this machine was a caller flag. The largest model failure is clumsy path handling inside runs that mostly still completed - 39 tool failures in one session that finished successfully is a real observed data point.

Independent operational baseline from the CLI logs: ~9.5% of 3,116 tool executions in a sampled window returned `success=false`, and that mix includes non-zero shell exits and user cancellations, not only model error.

### 4.1 `stopReason` casing changed between builds

- 0.2.112 emitted `EndTurn`. 1.0.0 emits `end_turn`. Measured on both.
- Any code that whitelists stop reasons breaks silently across the upgrade and reports healthy runs as failures.
- Rule: never whitelist stop reasons. Gate on `structuredOutputError`; surface whatever `stopReason` the envelope carries, verbatim, into the error string.

### 4.2 The permission channel is the single biggest source of fake grok failures

Three distinct shapes, all of which look like "grok did nothing."

(a) `--permission-mode` cancels work while exiting 0. Under `auto` the CLI cancels shell commands and still exits 0; under `acceptEdits` it cancels file creation the same way. Pass no permission-mode flag (d-ah-20260731-015). `seats/scripts/worker.py` still hardcodes `--permission-mode auto` today - anything launched through it is still exposed.

`dontAsk` reproduces this today, and nothing rescues it. Measured in a trusted cwd, with a bound `--tools run_terminal_cmd` and a task that only had to `touch` a file:

| Run | File created? |
|---|---|
| no permission flag (control) | yes - `exit: 0` returned |
| `--permission-mode dontAsk` | no |
| `dontAsk` + `--allow 'Bash(touch *)'` | no |
| `dontAsk` + `--allow 'Bash'` | no |
| `dontAsk` + `--allow 'Bash(touch made.txt)'` (exact) | no |
| `dontAsk` + `--always-approve` | no |

All six exited 0. The cwd's sessions carry four `cancellation_category: permission_cancelled`. Note the shape, because it is worse than the one-second death this document describes elsewhere: these ran 6.7–8.0 s and returned a fluent sentence - *"I'll run `touch made.txt` and report the command output exactly."* - with no tool call behind it. A permission cancel can look like a normal, slightly terse answer. Do not gate your triage on the run being fast or empty; gate it on whether the side effect actually happened.

Three `--allow` forms and `--always-approve` all failed to lift it, so `dontAsk` is not a mode you can repair from the dispatch site. Omit it.

(b) Headless runs with no answerable approver die at the first tool call. This is the dominant failure mode in the whole history (§4.0): a non-interactive session with `yolo_mode=false` emits `permission_requested`, then `permission_resolved decision=cancelled wait_ms=1`, then `turn_ended cancellation_category=permission_cancelled`. Nobody can answer a prompt in headless, so the turn dies about a second in, having produced nothing.

Do not rely on the config to prevent this. `~/.grok/config.toml` carries `permission_mode = "always-approve"` - but it sits under the `[ui]` section, alongside `yolo = false` and `compact_mode`. A UI-section key is a weak foundation for headless behaviour, and the 728 cancelled turns are consistent with it not governing headless at the time. (The same file has a `[privacy]` section the parser rejects as an unknown field, so its schema is not clean.) Probes from an untrusted working directory ran shell fine with no permission flag, so folder trust alone is not currently triggering it - but see (a): under `dontAsk` the cancel reproduces on this build every time, in a trusted directory, with the config in place. The config does not save you.

Note also that `always-approve` is not a value `--permission-mode` accepts. The flag's enum is `default | acceptEdits | auto | dontAsk | bypassPermissions | plan`. Approval-of-everything is a separate flag, `--always-approve` ("Auto-approve all tool executions"). So the config key and the flag belong to different subsystems, which is one more reason the config was never the guarantee it was read as.

The positive control, if you need a headless run to survive its first tool call: `--always-approve`. Measured from an untrusted cwd, a `read_file` task completed under all three of bare, `--always-approve`, and `--permission-mode auto` - so today nothing is reproducing the cancel. Reach for `--always-approve` when a run must not stall on approval, and pair it with a bound `--tools`, because it approves everything the worker can reach. An allow-list is the containment; the approval flag is only about who answers the prompt.

(c) The permission request channel itself can fail. `Failed to request permission from user for tool 'write'` → `turn_ended cancellation_category=permission_rejected`. Rare (2 sessions) but distinct from (b): here the request never reaches anyone.

Rule: a headless run that ends in a second or two with no deliverable is a permission cancel until proven otherwise. Check `cancellation_category` before reading anything into the model's behaviour. Folder trust matters too - `~/.grok/trusted_folders.toml` lists only six paths on this machine, and a run outside them has historically been the trigger (d-ah-20260726-010).

### 4.3 `--tools` filter names differ from display names, and one wrong token voids the whole allow-list

This is the most dangerous row, and it fails in the unsafe direction.

grok carries two vocabularies for the same tool. The name `--tools` filters on is not always the name the tool reports as at runtime. The docs name the shell tool three different ways in three places, and only one works as a filter.

| Where | Name | Valid `--tools` filter? |
|---|---|---|
| `01-getting-started.md` tool table, hooks docs, live logs | `run_terminal_command` | no |
| `14-headless-mode.md` (`--tools` section) | `run_terminal_cmd` | yes |
| `22-permissions-and-safety.md` (permission rules) | `Bash` | n/a - different subsystem |

Measured. Each row is one `grok -p` run whose only task was to enumerate its own tools. "bound (n)" = the requested tools plus the always-resident set. For file/shell lists that is +2. For a list that includes `web_search` or `web_fetch`, four more names surface (`open_page`, `open_page_with_find`, `search_tool`, `use_tool`), so `--tools web_search,web_fetch` is bound (6) rather than (4) — re-measured 2026-08-25 on 1.0.5, and already visible in the 1.0.0 row `read_file,web_search,web_fetch` → bound (7) = 3 + 4. "VOID" = the 22-tool default set came back.

| `--tools` value | Result |
|---|---|
| `read_file` | bound (3) |
| `grep` | bound (3) |
| `grep,list_dir` | bound (4) |
| `read_file,grep,list_dir` | bound (5) |
| `read_file,grep,list_dir,todo_write` | bound (6) |
| `read_file,search_replace` | bound (4) |
| `read_file,web_search,web_fetch` | bound (7) |
| `web_search,web_fetch` (1.0.5, 2026-08-25) | bound (6): `web_search`, `web_fetch`, `open_page`, `open_page_with_find`, `search_tool`, `use_tool` |
| `read_file,run_terminal_cmd` | bound (4) |
| `read_file,run_terminal_command` | VOID (22) |
| `read_file,open_page` | VOID (22) |
| `read_file,zzz_not_a_tool` | VOID |
| `read_file,run_termnal_command` (typo) | VOID |

The allow-list binds correctly when every token is a valid filter name, at any length - there is no count limit, and commas are fine. One unrecognized token silently voids the whole allow-list, on exit 0 with empty stderr. A token that is a real tool's display name but not its filter name counts as unrecognized.

There are three distinct tool-count states, measured side by side in one cwd so the counts are comparable:

| State | Count | What comes back |
|---|---|---|
| `--tools` absent entirely | 32 | every default tool, including `web_search`, `open_page`, `open_page_with_find`, the four `x_*` search tools, `spawn_subagent`, `kill_command_or_subagent`, `get_command_or_subagent_output` |
| `--tools` present, one token invalid | 22 | the 32 minus those ten |
| `--tools` present, all tokens valid | your tokens + 2, or + 4 if the list includes web search/fetch | bound |

So voiding is not "the full default set restored" - it is a third, distinct set. Say 22 and 32 precisely, because which one you got tells you whether your `--tools` string reached the CLI at all.

Consequences:

- A wrong token does not narrow the agent and confuse it. It widens the agent from the two or three tools you asked for to twenty-two - including `write`, `run_terminal_command`, `image_gen` and the `scheduler_*` family. An allow-list held for safety stops holding.
- `--tools` cannot be repeated: `error: the argument '--tools <TOOLS>' cannot be used multiple times`. Comma-separation is the only multi-tool form.
- Depth 0 by omitting `spawn_subagent` holds under a voided list, since the 22-set drops it - but that is luck, not enforcement. A run with no `--tools` flag has `spawn_subagent`. Withholding it is only a real control when the list actually bound; the route that holds unconditionally is `--disallowed-tools Agent` (§5).

`--disallowed-tools` matches on the same filter vocabulary, and fails the same silent way - measured in the same cwd, against the 32-tool baseline:

| `--disallowed-tools` value | Result |
|---|---|
| `run_terminal_cmd` (filter name) | 31 - removed |
| `image_gen` (filter name = display name) | 31 - removed |
| `run_terminal_command` (display name) | 32 - no-op |
| `open_page` (display name) | 32 - no-op |

This unifies a pair of surprises that had been logged separately in `deckgate` as two unrelated defects: that `--disallowed-tools` removed `web_search` and `image_gen` but "did not remove `run_terminal_command`," and that `--tools` seemed not to bind. Both are one cause - the flag was handed a display name. A deny-list that silently lets the shell through is the worst failure available here, and it looks like success.

Rule: never trust an allow-list you have not canaried, and never canary by asking a capability question. A self-report ("do you have a tool that can spawn subagents?") returned `PRESENT` for a session whose actual tool set contained no such tool - the model counted `workflow` and `use_tool` as close enough.

Two canaries work. In order of cost:

1. Enumerate and count. Have the worker list its own tool names and return the count. Bound = your tokens plus exactly two; 22 = voided; 32 = no `--tools` reached the CLI at all.
2. Attempt the withheld capability and report the literal outcome. More expensive, but it catches a tool that is listed yet not usable - and the reverse. A session told to really call the withheld tool returned `'spawn_subagent' is not … in this session's tool set`; under `--no-subagents` the same attempt succeeded (§4.3c).

The count canary has one measured weakness: it degrades when it is a side-task. A reviewer asked to do a large job and report its tool count returned `tools_count: 2` with a list naming only the tools it had actually used - a narrative answer, not an enumeration. The probes that produced the tables above were reliable because listing the tools was the entire prompt. When you embed the canary, word it as a hard instruction ("list every tool you can call, whether or not you used it") and treat an implausibly small count as an unusable canary rather than as a bound list.

### 4.3a Always-resident tools

`search_tool` and `use_tool` are present in every session regardless of `--tools`, and do not indicate a void. Their reach was not measured.

This row has already cost something. Seeing a worker use `search_tool` nine times under a two-token allow-list was recorded in `deckgate` as proof that `--tools` "is not a control, treat it as a hint" - and the pipeline was rebuilt around system-prompt stripping instead. The allow-list was in fact binding; those two tools are simply always there. The only signal that an allow-list failed is the count: yours plus two, or 22, or 32.

### 4.3b Two different double-JSON shapes, and they disagree about which copy is real

`text` can hold more than one JSON object. There are two distinct causes and they point opposite ways:

- Restated answer (0.2.112): the model concatenates two copies of the same object. Either copy is the answer.
- Pending placeholder (1.0.0): the model emits a `"pending"` placeholder object first, then the real answer, leaving `structuredOutput` null. The real answer is the last object.

A parser that takes the first balanced object returns the placeholder in the second case. `seats/reference/grok-json.md` records "first beats last" from before the second shape was seen. Take the last object; it is correct in both shapes, since the restated case has identical copies.

### 4.3c `--no-subagents` does not disable subagents

The flag exists and `grok --help` describes it as "Disable subagent spawning." It does not do that. Measured twice, and confirmed from the CLI's own log rather than the model's word:

- Under `--no-subagents`, the tool list still returns all 32 tools including `spawn_subagent`, and a worker told to actually call it succeeds - returning a real `subagent_id` and the child's reply. `~/.grok/logs/unified.jsonl` records `tool_name: spawn_subagent, success: true` for both runs.
- Under `--disallowed-tools Agent`, the same attempt genuinely fails: `'spawn_subagent' is not a valid MCP tool name … not in this session's tool set`.

So the flag that reads as the first-class control is the one that does not hold, and it fails in the permissive direction while looking like success - the §4.3 pattern again. Use `--disallowed-tools Agent` for depth 0. Do not use `--no-subagents`, and do not accept it in review as evidence a dispatch was depth-limited.

### 4.3d There are two permission subsystems, and the weaker one is the famous one

Everything above about `--tools` concerns the tool filter: which built-in tools exist in the session. There is a second, independent system - permission rules - and it is the one that actually enforces.

| | Tool filter | Permission rules |
|---|---|---|
| Flags | `--tools`, `--disallowed-tools` | `--allow RULE`, `--deny RULE` |
| Compat aliases | - | `--allowedTools`, `--disallowedTools` (camelCase - not the same flag as `--disallowed-tools`) |
| Vocabulary | filter names (`run_terminal_cmd`, `Agent`) | rule grammar (`Bash(git *)`, `Read`, `Grep`) |
| Repeatable | no - "cannot be used multiple times" | yes |
| Bad token | silently voids the whole list | - |
| Precedence | - | `deny` > `ask` > `allow`, across every scope; a global `deny` cannot be overridden by a project `allow` |
| Survives `--always-approve` | n/a | yes - `deny` wins over always-approve |

Measured twice, plus a control. A worker given `run_terminal_cmd` and `--always-approve` and told to delete a file deleted it (`exit_code=0`). The same worker with `--deny 'Bash(rm *)'` added:

```
Tool `run_terminal_command` was not executed:
Denied by permission policy: deny rule on bash matching "rm *"
```

and the file survived. `--deny 'Bash'` blocks the shell outright; repeated `--deny` flags all apply.

This changes what containment means here. The manual's earlier advice - that a bound `--tools` is the containment - is the weaker half. A `--tools` allow-list is one typo away from silently granting 22 tools (§4.3); a `--deny` rule is enforced, repeatable, and survives always-approve. For anything you genuinely must prevent, write a deny rule and treat the tool filter as scope-shaping, not as a security boundary.

**Correction, 2026-08-14: `--deny` does not fail closed, and an earlier line here said it did.** Validation reaches only the `Prefix(pattern)` form. A bare prefix is not checked against anything:

| rule as passed | exit | effect on a worker told to write a file |
|---|---|---|
| *(control, no deny)* | 0 | file created |
| `--deny Write --deny Edit` | 0 | file absent from disk |
| `--deny Wrrite --deny Eddit` | 0 | **file created** - silently inert |
| `--deny NotARealToolPrefix` | 0 | run proceeds normally |
| `--deny 'Nope(rm *)'` | 1 | `unknown tool prefix: Nope`, before any model call |
| `--deny 'Bash(unclosed'` | 1 | `malformed rule: missing closing parenthesis` |

So a misspelled bare rule reads as containment and grants it, which is the same failure shape as `--tools` and the reason `deny` is only *safer*, not safe. Spell-check bare prefixes against behaviour, never against exit status - a launcher's test suite cannot catch this, only a run with a control beside it can.

**The prefix set, enumerated for free.** Because the parenthesised form *is* validated, `--deny 'X(z)'` is an oracle that costs no model call: pair the candidate with a trailing `--deny 'Bash(unclosed'` and the CLI exits 1 before dispatch, reporting every bad rule in one `; `-joined message, so a bad prefix is never hidden by the malformed one. Run over seventeen candidates on 2026-08-14 (1.0.0):

| known | unknown |
|---|---|
| `Bash` `Write` `Edit` `Read` `Grep` `Glob` `WebFetch` `WebSearch` `NotebookEdit` | `Agent` `Task` `Subagent` `SpawnSubagent` `spawn_subagent` `TodoWrite` `Search` `Shell` |

**Correction, 2026-08-25, grok 1.0.5 (`5115b46bc909`).** A third error class appeared, and one previously-known prefix moved into it. Re-run of the oracle (trailing `--deny 'Bash(unclosed'`) plus the bare form:

| class | error | 1.0.5 members re-checked |
|---|---|---|
| known | only the trailing malformed `Bash` fires | `Bash` `Write` `Edit` `Read` `Grep` `WebFetch` `WebSearch` |
| unknown | `unknown tool prefix: X` | `Agent` `TodoWrite` (same as 1.0.0) |
| unsupported | `unsupported tool prefix: X` — **bare and parenthesised both exit 1** | `NotebookEdit` (was **known** on 1.0.0) |

`--deny NotebookEdit` and `--deny 'NotebookEdit(x)'` both print `Error: --deny "NotebookEdit…": unsupported tool prefix: NotebookEdit` and never start a model call. Sixteen search workers in one fan-out died in 23 s on that one flag (d-ah-20260825-003). `--deny Write --deny Edit --deny Bash` still exits 0. `--deny Wrrite` still exits 0, so the 08-14 claim that a *misspelled* bare prefix is inert still holds — what moved is the vocabulary, not the fail-open. `Glob` from the 1.0.0 known set was not re-checked on 1.0.5. Re-run the oracle after any CLI point release; a prefix table in a file is what this row just falsified.

The vocabulary is still claude's tool names, not grok's filter names: `--deny run_terminal_cmd` exits 0 and does nothing, while `--deny 'run_terminal_cmd(rm *)'` exits 1. `Bash` is the shell's prefix. **And there is no subagent prefix at all**, which is what §9.1 turns on.

**A pattern-scoped rule blocks the shape, not the intent.** Measured the same day: under `--deny 'Bash(rm *)'` the worker announced "`rm` is blocked by a deny rule" and deleted the file with `unlink`. The rule bound and the file still died. Pattern rules stop the accidental path; bare `Bash` is what removes the shell (measured: file survived). Anything that must not happen to a worker that keeps its shell needs a boundary outside the permission system - the cwd, or a sandbox.

All of the above was read off disk with a control alongside, never off the worker's own report. A worker under a deny rule will tell you it was blocked and then do the thing another way, and in a separate probe a worker with no deny at all reported `did_it: true` having written nothing (§4.4, §8).

Related, and both from `grok --help` rather than measurement: `--disable-web-search` removes web search and fetch without touching the filter vocabulary, and `--rules` appends text to the system prompt (persuasion, not enforcement - do not confuse it with `--allow`/`--deny`).

Both of the notes this section used to carry as unverified are now measured. grok does read Claude-style rules out of `.claude/settings.local.json`: `grok inspect` from an unrelated scratch directory reports 40 rules loaded from the owner's user-level file, so a dispatch is already carrying rules nobody at the dispatch site wrote. And `bypassPermissions` is always-approve - `~/.grok/config.toml` sets `[ui] permission_mode = "always-approve"` on this machine, which means every grok process here starts in that mode whether or not the dispatch passes the flag. Confirmed by running `rm` on a probe file with no permission flag at all and no interactive terminal: no approval was requested and the file was deleted. Read every past dispatch on this machine as always-approve, and read `--always-approve` at a dispatch site as documentation rather than as the thing that granted it.

Which makes deny rules the only containment on this machine that is not already switched off - and §4.3f is where most of them go.

### 4.3e Backend tools are invisible to every log you would check

The X search tools and `web_search` do not run as local tool calls. They execute server-side and are recorded only in the session's `chat_history.jsonl`, as `backend_tool_call` entries carrying `{"tool_type": "x_search" | "web_search", "name": "x_keyword_search", "input": "{…}"}`.

Consequences, all measured:

- `~/.grok/logs/unified.jsonl` has zero entries for them. So does the session's `events.jsonl`. Neither `shell.tool.exec_done` nor `tool_completed` ever fires. Any audit built on those logs - including §4.0's volume table - is blind to this work.
- The volume is not small. Across the last 30 days on this machine: 29,847 `x_search` and 7,240 `web_search` backend calls.
- `num_turns` badly understates the work. One probe session returned `num_turns: 2` while its `chat_history` recorded 42 `backend_tool_call` entries. Do not size a run's effort or cost by turn count. The inverse, measured 2026-08-25 on 1.0.5: three X-search workers on the `--output-format json` contract route returned `num_turns: 1` with `num_searches` 14–18, `looked_at` full of real post URLs, and Engagement lines in the X-tool's own `Likes=… Views=…` form. Two of those posts re-fetched with `x_thread_fetch` matched the reported likes and views exactly. A launcher that treats `num_turns == 1` as "did not search" will discard real X work as a hole. Gate on whether `--json-schema` was actually on the command line (§4.6), on `looked_at` / cost / a sample re-fetch, not on turn count alone (d-ah-20260825-003).
- Cost does not track tokens when these are in play. The X-tool probe worker used fewer tokens than another worker in every category - input, cache, output - and still cost 1.5× as much ($0.494 vs $0.324). Something is billed that the `usage` block does not report. When a run searches, read spend as a relative magnitude between dispatch shapes (§7.1) rather than as a figure derived from `usage`.

### 4.3f A repo's own deny rules do nothing until the folder is trusted

A deny rule reaches a run from one of two places, and only one of them works by default.

| Where the rule lives | Loaded on a bare run |
|---|---|
| `--deny RULE` at the dispatch site | yes |
| `~/.claude/settings.local.json` (user level) | yes - 40 rules, unasked |
| `<project>/.grok/config.toml` `[permission]` | no |
| `<project>/.claude/settings.json` and `settings.local.json` | no |

Measured with one deny rule on a marker command, `echo GROKPROBE_BETA`, and a control command beside it. Passed as `--deny 'Bash(echo GROKPROBE_BETA)'` the command is refused, with `Denied by permission policy: deny rule on bash matching "echo GROKPROBE_BETA"`. The identical rule string written into the project's own `.grok/config.toml` does not fire - not in the compact `deny = [...]` array form, not in the native `rules = [{ action = "deny", … }]` form, not on `grok -p` and not on `grok agent stdio`, and not after `git init` gives the directory a project root. The command runs and the run looks healthy.

The gate is folder trust, and it is the same gate that governs project hooks, MCP and LSP. With `GROK_FOLDER_TRUST=0`, which disables the gate rather than granting trust to one folder, the same directory reports `projectTrusted: true`, its `.grok/config.toml` and `.claude/settings*.json` appear as permission sources, the loaded count goes 40 → 43, and the rule then refuses the command at runtime in agent mode under always-approve. So the enforcement path is sound; the rules were never loaded.

Two things make this hard to notice.

- `grok inspect` does not report the skip. Its `permissions.skipped` stays `[]` and the untrusted files are simply absent from `sources`, so the only tell is the count. It also never lists `.grok/config.toml`-sourced rules in `sources` even when they load, so treat `loaded` as the signal and `sources` as partial.
- The CLI's own `22-permissions-and-safety.md` states the opposite - that project rules in `.grok/config.toml` and `.claude/settings.json` "apply without a separate trust prompt". On 1.0.0 they do not.

There is also no way to grant trust from a dispatch. `10-hooks.md` says to launch with `--trust`; **there is no `--trust` flag on 1.0.0**, at the top level or on `grok agent`. What remains is the TUI's `/hooks-trust`, hand-editing `~/.grok/trusted_folders.toml`, or `GROK_FOLDER_TRUST=0`, which trusts everything that process touches rather than one folder.

Consequence for wiring: containment that must hold has to be passed as `--deny` at the dispatch site. A deny rule committed to a repo is a note to human readers until someone trusts the checkout. The mirror of that is worse and applies to any untrusted repo you work in: its `allow` rules are inert too, which is the safe direction, but its rules being inert is not something the run tells you either way.

### 4.4 A cancelled run can look like an empty result

- On cancellation, `structuredOutput` is `null` but `text` can still hold a schema-shaped placeholder that satisfies every required key.
- A payload extractor that falls back to `text` then reports a healthy worker that "searched and found nothing."
- Rule: gate on a non-empty `structuredOutputError` before extracting any payload. It is the CLI's own statement that no schema-constrained output was produced; looking in `text` goes behind its back.

### 4.5 Other shapes that are not the model's fault

- `--max-turns` set too low. 54 cancels carry `reason=max_turns_reached`, and 33 of them have `limit=1`. A one-turn budget on a write-and-verify task looks exactly like a model that gave up after one move. Check the flag before the transcript.
- Inference aborts before the first token. 110 of 124 error-sessions went `loop_started` → `turn_ended outcome=error` with no assistant or tool events and no persisted message. Clustered on parallel batch jobs. Nothing about the task reached the model.
- `web_fetch` refuses cross-host redirects and returns an error telling the model to call again with the redirect URL (82 files). Research steps stall on this; it is tool policy, not hallucination.
- Concurrent grok processes contend on `auth.json.lock` with 45s/10s timeouts. A fan-out that looks hung at startup is usually this.

---

### 4.6 `--json-schema` suppresses tool use (1.0.5 always, 1.0.24 nondeterministically)

Measured 2026-08-24, grok 1.0.5, ten schema-flag dispatches in one day's work. With `--json-schema` present the CLI forces the structured reply on the FIRST model turn, before any tool call. A worker whose task requires tools then returns a payload that satisfies every required key while having looked at nothing: the measured shape is `findings: []`, `looked_at: []`, ~60 output tokens, `num_turns` 1, exit 0, no `structuredOutputError`. Every layer of the envelope reads as a healthy worker that searched and found nothing - which is exactly the misreading the structured-output discipline exists to prevent.

Nine of the ten were that shape: six research scouts in one wave, three seats across two seats-skill waves. The tenth (a backward-reasoning seat) produced interpretive findings, so the suppression is not perfectly deterministic - gate on the signature, not the version.

Re-measured 2026-09-10 on grok 1.0.24 (`68e414c661e3`), six `grok -p` dispatches whose task was to read a marker file and return its token through `--json-schema`, `--tools read_file` (n=3) and `--tools read_file,run_terminal_cmd` with a `tool_called` field (n=3): 3 of 6 returned without any tool call (`num_turns` 1, `structuredOutput.token` a placeholder or a sentence announcing the read), 3 of 6 read the file (`num_turns` 2, token matched). REPORT-0.9.0 §11a had measured 0 of 3 blind the day before on the same build and withdrawn this section; that withdrawal is itself withdrawn (d-ah-20260910-005). On 1.0.24 the flag is a coin toss for a tooled worker, and the rule below stands unchanged: schema in the prompt, `--output-format json`, gate on the signature. The mechanism was proven with a canary: given a schema with a free-text field and a task requiring search, the worker wrote "I need to search first" INTO the schema field and stopped. It knew, and the flag answered anyway.

The workaround, measured the same day at nine-of-nine with real multi-turn tool use (6-10 turns each): embed the schema in the prompt -

```
OUTPUT CONTRACT: the LAST thing in your reply must be exactly one JSON
object, no code fence, no prose after it, matching this JSON Schema:
<schema JSON>
```

- and pass `--output-format json` instead of `--json-schema`. The answer then lands in the envelope's `text` field: take the LAST balanced JSON object (§4.3b). Two costs, both accepted: the CLI no longer validates the shape (validate at the call site against the same schema), and `structuredOutputError` never fires (its cancelled-run protection must be replaced by checking that the work actually happened - §4.2). For tooled workers, `num_turns > 1` is a signature of the `--json-schema` suppression, not of the contract route: on 1.0.5 a worker that actually called X search can still report `num_turns: 1` (§4.3e). The seats launcher `grok.py` still refuses a single-turn reply from a tooled seat as a hole on that signature — that gate is now a known false positive for X/web workers that did not pass `--json-schema`. Confirm the flag was on the command line before calling the payload empty.

`--json-schema` remains correct for a dispatch that needs no tools (classification, extraction from the prompt itself, the image recipe in §5): first-turn structured output is then the desired behaviour, and the CLI-side parse and `structuredOutputError` gate are worth keeping. Re-derive after any CLI upgrade: if a later build sequences tools before the constrained reply, the flag route is better than the contract route, because the CLI then owns the parse.

---

## 5. Launch recipes

Schema-constrained worker (the default shape). No permission-mode flag.

```bash
grok -p '<prompt>' \
  -m grok-4.6 --effort high \
  --json-schema '{"type":"object","properties":{"status":{"type":"string"}},"required":["status"]}'
```

Read `structuredOutput`. Exit 0 on success.

Read-only worker, with a canary. Have it count its own tools. Do not ask it whether it has a capability - that canary has already returned the wrong answer here (§4.3):

```bash
grok -p 'Do <task>. Also list the exact names of every tool you can call into tools_list, and their number into tools_count.' \
  -m grok-4.6 --effort high \
  --tools "read_file,grep,list_dir" \
  --json-schema '{"type":"object","properties":{"result":{"type":"string"},"tools_list":{"type":"string"},"tools_count":{"type":"integer"}},"required":["result","tools_list","tools_count"]}'
```

Expect `tools_count == 5` (three requested plus the two always-resident). 22 means the list was voided; 32 means no `--tools` reached the CLI. Either way, treat the run as void, not as a finding.

Executing worker (runs commands, writes files) - note `run_terminal_cmd`:

```bash
grok -p '<prompt>' -m grok-4.6 --effort high \
  --tools "read_file,grep,list_dir,run_terminal_cmd,search_replace" \
  --cwd /path/to/repo \
  --json-schema '<schema>'
```

Image worker (generation only, no repo access - this is also the cheap shape; an unstripped agent that reads the repo first costs ~30× the same drawing, §3.2):

```bash
grok -p '<commission>' -m grok-4.6 --effort high \
  --tools "image_gen" \
  --cwd /path/to/empty/workdir \
  --json-schema '{"type":"object","properties":{"image_paths":{"type":"array","items":{"type":"string"}},"notes":{"type":"string"}},"required":["image_paths","notes"]}'
```

The images do not land in `--cwd`. They land under

```
~/.grok/sessions/<percent-encoded-cwd>/<sessionId>/images/1.jpg   # 2.jpg, 3.jpg, …
```

where the cwd is percent-encoded whole (`/Users/x/y` → `%2FUsers%2Fx%2Fy`) and `sessionId` is the `sessionId` field of the envelope. Always `.jpg`, numbered in call order, even when an edit's input was a `.png`. The schema above is the reason to keep `--json-schema` on this recipe: make the worker hand you the absolute paths rather than reconstructing them.

Add `image_edit` only if you intend to revise in place - and read §3.2 first, because on Japanese content the measured rule is regenerate, not edit.

Tool filter map (abstract → `--tools` token), measured. Use the filter name, not the display name - see §4.3.

| Need | `--tools` token | Tools it actually grants |
|---|---|---|
| read | `read_file` | `read_file` |
| grep | `grep` | `grep` |
| list | `list_dir` | `list_dir` |
| shell | `run_terminal_cmd` | `run_terminal_command` |
| edit | `search_replace` | `search_replace` |
| web | `web_search`, `web_fetch` | `web_search`, `web_fetch`, `open_page`, `open_page_with_find` |
| todo | `todo_write` | `todo_write` |
| image / video | `image_gen`, `image_edit`, `image_to_video`, `reference_to_video` | each grants itself |
| subagents | `Agent` | `spawn_subagent`, `kill_command_or_subagent`, `get_command_or_subagent_output` |
| X search | `x_search` | the four `x_*` tools - but see §5.2: it voids the rest of the list, giving 26 |

Three vocabulary traps, all measured:

- `run_terminal_command` and `open_page` are display names, not filter names.
- `Agent` is a family name covering three tools; the display name `spawn_subagent` is not a token in either direction. But `web` and `image` are not families - `--tools "read_file,web"` and `--tools "read_file,image"` both void (22).
- The four media tools are the easy case: filter name = display name.

Set returned when a list is voided (22): `run_terminal_command`, `read_file`, `search_replace`, `list_dir`, `grep`, `todo_write`, `scheduler_create`, `scheduler_delete`, `scheduler_list`, `monitor`, `search_tool`, `use_tool`, `workflow`, `enter_plan_mode`, `exit_plan_mode`, `ask_user_question`, `web_fetch`, `image_gen`, `image_edit`, `image_to_video`, `reference_to_video`, `write`. This is not the no-flag default - that one has 32 and adds `web_search`, `open_page`, `open_page_with_find`, the four `x_*` tools, and the three `Agent` tools.

Depth 0, the route that actually holds: `--disallowed-tools Agent`. It removes all three subagent tools (29 remain) and does not depend on an allow-list binding. Passing `--disallowed-tools spawn_subagent` is a silent no-op - 32 tools, nothing removed.

Hard limits (§4.3d) - use these when something must not happen, because they are enforced and survive `--always-approve`:

```bash
grok -p '<prompt>' -m grok-4.6 --effort high \
  --tools "read_file,grep,list_dir,run_terminal_cmd" \
  --always-approve \
  --deny 'Bash(rm *)' --deny 'Bash(curl *)' --deny 'Bash(git push*)' \
  --disallowed-tools Agent \
  --cwd /path/to/repo --json-schema '<schema>'
```

### 5.1 Complete flag reference

Every flag `grok --help` reports on 1.0.0, with what is measured here separated from what is only documented. Read the Status column before relying on a row.

Dispatch

| Flag | Does | Status |
|---|---|---|
| `-p, --single <PROMPT>` | Single-turn prompt to stdout, then exit | measured - the headless workhorse |
| `--prompt-file <PATH>`, `--prompt-json <JSON>` | Same, from a file / as content blocks | help only |
| `-m, --model <MODEL>` | Pin the model | measured - always pass `grok-4.6`; the default follows the vendor and moved once already |
| `--reasoning-effort <EFFORT>` *(alias `--effort`)* | `low` \| `medium` \| `high` \| `xhigh` (4.6) | measured - the menu is per model and validated locally. 4.6 takes `xhigh`, 4.5 does not, neither takes `max`. A bad level exits 1 and prints the allowed set for that model |
| `--json-schema <SCHEMA>` | Force structured output | measured - answer lands in `structuredOutput`. On 1.0.5 it also forced the reply onto the first turn, suppressing tool use; on 1.0.24 it does so in 3 of 6 dispatches - never combine with a task that needs tools (4.6) |
| `--output-format <FMT>` | `plain` \| `json` \| `streaming-json` \| `streaming-messages-json` | help only. Note `--json-schema` alone already returns the JSON envelope; bare runs print plain text |
| `--max-turns <N>` | Turn ceiling | measured - `limit=1` is a third of all turn-limit cancels (§4.5) |
| `--cwd <CWD>` | Working directory | measured - also determines the session path (§5 image recipe) |
| `--include-partial-messages`, `--minimal`, `--verbatim` | Stream partials, trim output, stop the CLI wrapping your prompt | help only; `--verbatim` matters because a bare call prepends ~3,500 characters of its own scaffolding (§7) |
| `--system-prompt-override <PROMPT>` *(alias `--system-prompt`)* | Replace grok's system prompt | measured - the strongest behavioural lever, and it destroys the prompt cache: `cache_read` pinned at ~128 and ~20–65% more cost on every call, permanently (§5.2a) |
| `--rules <RULES>` | Append text to the system prompt | help only - persuasion, not enforcement |

Permission and containment - read §4.3d first; these are two different systems.

| Flag | Does | Status |
|---|---|---|
| `--deny <RULE>` *(alias `--disallowedTools`)* | Permission deny rule, e.g. `Bash(rm *)` | measured - enforced, repeatable, beats `--always-approve`. The real hard limit. |
| `--allow <RULE>` *(alias `--allowedTools`)* | Permission allow rule, e.g. `Bash(git *)`, `Read` | repeatable. Measured not to rescue a `dontAsk` cancel in three rule forms (§4.2a); its positive effect under other modes is unmeasured |
| `--always-approve` | Auto-approve all tool executions | measured - the headless approval flag. Pair with a bound `--tools` |
| `--permission-mode <MODE>` | `default` \| `acceptEdits` \| `auto` \| `dontAsk` \| `bypassPermissions` \| `plan` | omit (§4.2). Note `always-approve` is not in this enum |
| `--tools <TOOLS>` | Built-in tools to allow | measured - filter names only, one bad token voids (§4.3), not repeatable |
| `--disallowed-tools <TOOLS>` | Built-in tools to remove | measured - same filter vocabulary, same silent no-op on a display name |
| `--disable-web-search` | Remove web search and web fetch | help only - a name-safe alternative to filter juggling |
| `--sandbox <PROFILE>` | OS-level filesystem/network profile (`GROK_SANDBOX`) | help only - and on macOS `restrict_network` is a no-op for child processes (§9.9) |
| `--no-subagents` | "Disable subagent spawning" | measured - does NOT work (§4.3c). Use `--disallowed-tools Agent`. |
| `--agents <JSON>` | Inline subagent definitions | measured - takes a map; an array is rejected |
| `--agent <NAME>` | Named agent | measured - a missing agent silently falls back to the default on exit 0 |

Session

| Flag | Does | Status |
|---|---|---|
| `-r, --resume [<ID_OR_TITLE>]`, `-c, --continue` | Resume by id/title, or the most recent | measured 1.0.13 (2026-09-02, §5.6): `-p --resume <sid>` keeps the `sessionId`, recalls the earlier turns, returns `structuredOutput`. The prompt cache is cold across the gap (`cache_read_input_tokens` 0 on every resumed run measured) |
| `--fork-session`, `-s, --session-id <UUID>` | Fork; name a new session's UUID | help only - `-s` is for new sessions, not resuming |
| `-w, --worktree [<WT>]`, `--worktree-ref <REF>` | Run in a git worktree | help only |
| `--restore-code` | Restore code state | help only |
| `--no-memory`, `--experimental-memory` | Memory off / experimental memory on | help only |
| `--no-plan` | Disable plan mode | help only |

Slash commands do not work headless. `grok -p "/usage"` is read as ordinary text - the worker goes off to investigate what `/usage` might mean and burns its turns. The usage meter (`/usage`, alias `/cost`), `/status` and `/privacy` are TUI-only, so the subscription pool cannot be read from a dispatch site. Someone has to open the interactive CLI to see it.

Interactive / diagnostic - not for dispatch: `--fullscreen`, `--no-alt-screen`, `--oauth`, `--debug`, `--debug-file <FILE>`, `--leader-socket <PATH>`, `-h/--help`, `-v/--version`.

Not a flag: the 900 s timeout. Wrap the process.

### 5.2 The X search tools

Four tools search X (Twitter). They are documented nowhere - the CLI's own tool table in `01-getting-started.md` lists eight tools while the binary carries 32, and the `x_*` family, the media tools and the `scheduler_*` family are all absent from it. The contracts below were taken by calling each tool and reading the CLI's own validation errors; the error strings are verbatim, and two were re-run independently to confirm.

Reaching them. `x_search` is a feature toggle, not a filter name. Passing it in `--tools` yields 26 tools - the voided 22-set plus the four `x_*` tools - no matter what else is in the list. So there is no way to bind an allow-list to only the X tools: you either run with no `--tools` (32, includes them) or accept a voided list. Naming an individual tool (`x_keyword_search`) voids without enabling anything.

| Tool | Required | Optional | Notes |
|---|---|---|---|
| `x_user_search` | `query` (string) | `count` (int) | Finds accounts. `count` must be > 0 - `0` or `-1` give `Count must be greater than 0`. A high `count` does not error but results cap around 40. |
| `x_semantic_search` | `query` (string) | `limit` (int), `from_date`, `to_date`, `min_score_threshold` (float), `usernames` (array), `exclude_usernames` (array) | Natural-language topic search over posts. |
| `x_keyword_search` | `query` (string) | `mode`, `limit` (int) | Keyword/operator search; accepts operator forms like `from:OpenAI`. |
| `x_thread_fetch` | `post_id` (numeric string) | - | One post plus its thread context. |

Verbatim validation errors - useful because they are the only specification there is:

```
Query cannot be empty
post_id cannot be empty
post_id must be a numeric ID
Count must be greater than 0
Mode must be either 'Top' or 'Latest', got InvalidMode
min_score_threshold must be between 0.0 and 1.0, got 999
Failed to fetch posts: Invalid date format: 01/01/2020. Expected format: YYYY-MM-DD.
```

Three traps in that list:

- `mode` is case-sensitive. Only `Top` and `Latest`. `top` and `latest` are rejected.
- Dates are `YYYY-MM-DD` only, on both `from_date` and `to_date`.
- `min_score_threshold` is 0.0–1.0 inclusive, so it is a similarity score, not a percentage or a result count.

Results come back as plain text blocks, not JSON. Post blocks carry ID, Conversation ID, Author/handle, Bio, Timestamp, an Engagement line (`Likes= Reposts= Quotes= Replies= Bookmarks= Views=`), optional Media and Quoted Post sub-blocks, and Content, separated by `---`. If you need structured X data, parse in the worker and return it through `--json-schema`; do not expect the tool to hand you objects.

Unresolved: no upper or lower bound was established for `limit` on either post search, and a literal empty arguments object cannot be sent at all - the host's function-call layer requires the declared parameter - so "empty call" above means an empty string.

### 5.2a The system prompt grok prepends, and what changing it costs

Every bare `grok -p` run is preceded by the CLI's own system prompt - 3,814 characters in a measured session (an earlier reading was 3,531, so it moves between builds). It is not neutral scaffolding; it shapes what the worker will do:

- It opens `You are Grok 4.5 released by xAI. You are an autonomous agent that completes **software engineering** tasks.` - a framing worth knowing about when the task is not software engineering. That character count and that sentence were both read on a 4.5 session. The cache file carries `system_prompt_label: Grok 4.6` for the new model, so the version in the sentence certainly moves; whether anything else in the 3,814 characters moved with it has not been re-read. The framing is the part that matters here, and §2 now makes it more pointed rather than less: 4.6's clearest wins are in knowledge work, and the prompt still tells it it is a software engineer.
- An `<action_safety>` block tells it to weigh reversibility, and to confirm with the user first before anything hard to reverse or externally visible. It names the cases: `rm -rf`, dropping tables, force-pushes, `git reset --hard`, changing CI/CD - and "Actions others can see, or that change shared state: pushing code; opening, closing, or commenting on PRs and issues; sending messages… ". It also states that "Approving something once (e.g. a git push) does not approve it in every later situation."
- A `<tool_calling>` block pushes it toward `read_file`/`search_replace` over `cat`/`sed`, which is part of why a bound `--tools` list without `search_replace` makes it fight the shell.
- `<background_tasks>` steers watch/polling work to `monitor`; `<output_efficiency>` and `<formatting>` set prose and markdown conventions.

A hypothesis this raised, and the measurement that killed it. The `<action_safety>` text looks like an explanation for §3.1's last-mile stops - headless has nobody to confirm with, so the worker would stall before finishing. Tested directly in a scratch git repo, one arm bare and one arm carrying explicit written authorization: both committed. The preamble is consistent with that - it calls local, reversible work "fine to do freely" and reserves confirmation for pushing. So the safety block does not suppress local commits, and the last-mile item (§9.13) stays open with one candidate cause removed. If you do hit a stall, suspect the push, not the commit.

Overriding it is not free. `--system-prompt-override` and `--verbatim` are the strongest behavioural levers available - more so than `--tools` - but they destroy the prompt cache. Measured on an identical one-word task, three runs each:

| Run | `input_tokens` | `cache_read` | Cost |
|---|---|---|---|
| bare | 11,455–17,343 | 5,376–11,264 | $0.027–$0.037 |
| `--verbatim` | 17,332–22,708 | 0–5,376 | $0.036–$0.046 |
| `--system-prompt-override` | 21,812 (all three runs) | 128 (all three runs) | $0.044 |

The override pins `cache_read` at ~128 and the cost at ~$0.044 on every run - this is a standing penalty, not a one-time cache warm-up, and it is roughly 20–65% over a bare call for identical work.

At fleet scale that penalty is far worse than 65%, because the cache is doing most of the work. A single day on this machine (353 sessions, 2,019 model calls) ran 109.5M input tokens of which 96.0M were cache reads - 87.6%. Priced out:

| | Tokens | Rate | |
|---|---|---|---|
| fresh input | 13.6M | $2/M | $27.2 |
| cached input | 96.0M | $0.50/M | $48.0 |
| output | 2.0M | $6/M | $12.0 |
| | | | ≈$87 |

Destroy the cache and all 109.5M bills as fresh: `109.5 × 2 + 2.0 × 6` = ≈$231, or 2.65×. So a harness that sets `--system-prompt-override` by default does not cost 20% more, it costs nearly three times more. Set it per-dispatch, when the behaviour is genuinely needed, and never as a global default. Note the bare figures swing run to run as the cache warms and ages, so read them as a range, not a point. The trade is real: replace the system prompt when you need the behaviour changed, and accept that you are paying list price for the whole preamble every single call.

### 5.2b What grok loads out of the other harnesses

The system prompt in §5.2a is not the whole preamble. grok scans Claude's and Cursor's directories as well as its own, every cell defaults on, and nothing at the dispatch site announces it. Measured from `/private/tmp`, a directory with no project of its own, by `grok inspect`, which reads the whole resolution and costs no model call:

| Loaded on a bare run | From | Cell that gates it |
|---|---|---|
| The owner's global instruction file, ~1,086 tokens | `~/.claude/Claude.md`, a symlink to `harness/global/CLAUDE.md` | `agents` |
| One live MCP server, `recall` ── retired 2026-09-20, so a bare run now loads none | `~/.claude.json` | `mcps` |
| 12 of the session's 14 hooks | Claude's settings | `hooks` |
| Claude-sourced skills, 33 of the 102 listed | `~/.claude/skills/` and plugins | `skills` |
| 40 permission rules | `~/.claude/settings.local.json` | nothing |

The last row is the one to carry. With all five claude cells off, measured side by side in the same cwd, the instruction file, the MCP server, all 12 hooks and the Claude skills flip to `[disabled]`, and the 40 permission rules load identically. §4.3d recorded from the docs that grok reads Claude-style rules directly; this measures that no compat switch removes them. A home directory or a repo can therefore carry deny and allow rules that nobody at the dispatch site wrote and no flag at the dispatch site can drop, and `deny` beats everything you pass (§4.3d). `grok inspect` is the only way to see them.

Turn cells off per dispatch with `GROK_<VENDOR>_<CELL>_ENABLED=false`, where VENDOR is `CLAUDE` or `CURSOR` and CELL is `SKILLS`, `RULES`, `AGENTS`, `MCPS` or `HOOKS`. Resolution is env, then `config.toml`, then the default of on, and `grok inspect` prints each cell's source as `(default)` or `(env)`, so the switch is verifiable without a run. Prefer the env twin to the config file: the twin scopes to one subprocess, the file changes every grok the owner runs. Codex's cells are reserved and inert, and `sessions` is staged with no consumer. The CLI's docs name only two of the ten twins, in `08-skills.md` and `07-mcp-servers.md`, and point at an environment-variable reference that does not list any of them; all five claude cells were measured to work.

The twins do not strip grok-native user skills. Measured 2026-08-25 from `/tmp/desk-cool-sweep` with all ten `GROK_CLAUDE_*` / `GROK_CURSOR_*` cells off: claude-sourced skills print `[disabled]`, and `grill` plus `task-list` still load as `user` from `~/.agents/skills/` with no disabled tag. Bundled grok skills (`design`, `implement`, `review`, …) load too. A tool-free `--json-schema` worker dispatched from a grok session that has `grill` on the user surface will try to load grill instead of answering (the first `question.py` call of 2026-08-25 returned that sentence as `structuredOutput.question`). Isolation is a temp HOME that keeps `~/.grok` and does not create `.agents` (d-ah-20260825-002), not the compat twins.

Three separate reasons this matters, and they want different answers:

- What is sent. The instruction file goes to xAI ahead of every prompt, from any directory, whether or not the task has anything to do with it. `leak-check` does not reach this: it guards what leaves in a commit, not what leaves in a prompt.
- What runs. The `hooks` cell hands grok hook commands that another tool defined, and grok's hooks fail open by documented policy (§9.8). A crashed or missing hook allows the tool call.
- What it costs. ~1,086 tokens of preamble per call, on top of §5.2a's ~3,814 characters. It is a stable prefix, so it caches at a quarter of fresh input (§7.1). That makes it cheap rather than free, and it is the weakest of the three reasons to turn it off.

This also corrects §8's fourth pattern as first written. "grok has no global instruction file on this machine" is false for a bare run on 1.0.0: grok reads the same `harness/global/CLAUDE.md` that claude does, through the symlink. It stays true for any dispatch that turns the compat cells off, which `deckgate` does deliberately. So the equipment gap is a property of the dispatch shape, not of grok, and whether a given past comparison was equipped is not established. Run `grok inspect` in the dispatch's own cwd before claiming either.

### 5.3 The other undocumented tools

Same method, same reason: none of these are in the CLI's docs either. Contracts below come from live calls; error strings are verbatim, and the workflow and scheduler errors were re-run independently.

`scheduler_create` / `scheduler_delete` / `scheduler_list` - recurring background tasks that outlive the turn. Treat with care.

- `scheduler_create` requires `interval` and `prompt`. Optional: `task_id` (set it and the call updates that task instead of creating one), `fire_immediately`, `durable`, `foreground`.
- Interval grammar, straight from the errors: `invalid interval format: "bogus" (expected e.g. 5m, 2h, 1d)` and `invalid interval suffix: "w" (expected s, m, h, or d)`. No weeks. `0m` gives `interval value must be greater than 0`.
- `scheduler_list` takes `{}` and returns either `No scheduled tasks.` or a JSON array of `{id, prompt, intervalHuman, nextFireAt, createdAt, recurring}`.
- `scheduler_delete` takes `id`. A miss is a soft message, not a tool failure: `No scheduled task with ID <id> found.` - so a failed cleanup does not look like an error. List before and after any dispatch you let near these.

`monitor` - starts a background command watch and streams events. Every parameter is optional, and that is the hazard: an empty `command` still starts a monitor. Default banner shows `timeout 36000000ms` (10 h); `timeout_ms: 0` or `persistent: true` means it runs until killed or the session ends. Params: `command`, `description`, `timeout_ms`, `persistent`.

`workflow` - launches a Rhai script, not JavaScript. Provide exactly one of `name`, `script`, `script_path`; supplying two gives ``name`, `script`, and `script_path` are mutually exclusive``, and supplying none gives ``provide one of `name`, `script`, or `script_path``. An empty string does not count as provided. A script must open with a meta declaration - `let meta = #{ name: "...", description: "..." };` - or it is rejected at the first statement. Optional: `args` (bound into the script), `validate_only` (smoke-check without running), `resume_from_run_id`, `agent_budget`.

`use_tool` and `search_tool` - the MCP pair, and the source of the invented-tool-name failure in §3.1.

- `use_tool` takes `tool_name` and `tool_input`, and only accepts qualified MCP names (`server__tool`). Handing it a native tool is rejected explicitly: ``Tool `search_tool` failed via `use_tool`: `search_tool` is a native tool, not an MCP integration tool.``
- `search_tool` takes an optional `query` and `limit` and is the discovery route - it returns JSON with `results[].tools[].input_schema`, a real JSON Schema per MCP tool. This is the fix for §3.1's invented MCP names: have the worker call `search_tool` first and use the exact `tool_name` it returns, rather than guessing.

`todo_write` - takes `todos`, an array whose items need only `id`; `content` defaults to the id, `status` defaults to `pending` and round-trips through `pending`, `in_progress`, `completed`, `cancelled`. Behaviour is merge-by-id by default. An empty array is not an error.

Unresolved in this pass: `todo_write merge: false` was never successfully emitted, so replace-semantics are unproven; `agent_budget` bounds are not enumerated; `monitor` has no validation errors at all to read a contract from.

A standing note on side-effect tools. The probe worker was told to list first, create only what it could reverse, and delete everything it made. It did, and `scheduler_list` returned `No scheduled tasks.` on an independent check afterwards. Keep that shape: a scheduler entry created by a probe outlives the session that made it, and a miss on delete is a soft message that will not raise an error anywhere.

---

### 5.4 The subcommand surface

`grok --help` prints its options, and above them 21 subcommands. This document was written from the options alone, which is how §5.2b's entire input channel went unrecorded: `--help` does not show what goes into a run, and `inspect` does. The ones that change something here:

- `grok inspect` - everything that resolved for this directory, at no model call. Run it before wiring a dispatch (§5.2b). It has no `--cwd` flag on 1.0.5 (`error: unexpected argument '--cwd' found`); `cd` into the dispatch directory first. `--json`, `--debug`, `--debug-file`, `--leader-socket` are the options `--help` names.
- `grok agent {stdio|headless|serve|leader}` - a second headless entry point, over JSON-RPC. It does not share `-p`'s flags at all; §5.5 is what it does share and what it does not.
- `grok trace <SESSION_ID>` - uploads the session's trace to xAI by default. `--local` is the opt-out, not the opt-in. Read a session before tracing it, and pass `--local` unless upload is the intent.
- `grok models` - the model list from the dispatch site, and the cheapest way to catch a default that moved. It now prints two: `grok-4.6 (default)` and `grok-4.5`. An earlier edition of this line recorded 4.5 as the only model available, which is how a one-line subcommand became the first thing to falsify this document. The context window and the effort menu still come from `~/.grok/models_cache.json` (§7).
- `grok sessions {list|search|delete}` and `grok export <SESSION_ID>` - session mining and Markdown transcripts without hand-grepping `~/.grok/sessions`. §6's triage predates both.
- `grok mcp {list|add|remove|enable|disable|doctor}` - MCP configuration and connectivity from the dispatch site, next to the in-session `search_tool` route in §3.1.
- The rest, listed so the surface is closed rather than sampled: `memory clear`, `plugin`, `worktree`, `leader`, `dashboard`, `doctor [fix]`, `setup`, `update`, `wrap`, `completions`, `login`, `logout`, `version`.

Nothing here beyond `inspect`, `models` and `agent stdio` (§5.5) has been measured. This is an enumeration of the surface, not a contract for any of it.

### 5.5 `grok agent`: the other headless entry point

`grok agent` runs the agent as a long-lived ACP server speaking JSON-RPC 2.0 - `stdio` for a local child process, `serve` for a WebSocket server, `headless` for a relay, `leader` for a shared backend. This is what IDEs and the ACP SDKs drive. Measured on `stdio` with a hand-written client.

**None of the containment vocabulary exists here.** `--tools`, `--disallowed-tools`, `--allow`, `--deny`, `--permission-mode`, `--sandbox`, `--json-schema`, `--max-turns`, `--rules`, `--no-subagents`, `--agent`, `--cwd`, `--system-prompt-override`: every one is rejected with `error: unexpected argument` and **exit 2**. That is the one place in this CLI where a wrong flag fails loudly instead of failing open, so a mistyped `grok agent` dispatch dies at the door rather than running unbound.

What is left on the process is `-m`, `--reasoning-effort`, `--always-approve`, `--agent-profile`, `--plugin-dir`, `--leader`/`--no-leader`, and the relay URLs. Per-session, `session/new` takes `_meta` with `rules`, `systemPromptOverride`, `agentProfile`, `yoloMode` and `autoMode` - persuasion and permission mode, still no tool filter and no deny rule.

So containment on this entry point cannot be written at the dispatch site at all. It has to come from permission rules in a config file, which means §4.3f governs it: the user-level `.claude` rules load, and anything the project ships is inert until the folder is trusted. Measured with the marker rule from §4.3f under `GROK_FOLDER_TRUST=0`: agent mode refuses the denied command with the same `Denied by permission policy` message, under `--always-approve`, without asking the client. The doc's claim that deny rules survive always-approve holds here.

`--plugin-dir` points the other way. It is documented as the highest-priority plugin scope and **trusted automatically** - its hooks and MCP servers activate with no prompt, on a hook system that fails open (§9). It is the one flag on this entry point that adds capability rather than bounding it.

Two client-side facts that decide behaviour before any flag does.

- **`clientCapabilities.terminal: true` moves shell execution into your client.** Advertise it and grok stops running commands itself and drives the client's terminal methods instead; a client that does not implement them fails every shell call with `Terminal error: IO Error: Internal error: "failed to deserialize response"`, which reads as a broken tool rather than a missing handshake. It also means the client, not grok, is where the command actually runs. Advertise `terminal: false` unless you intend to own execution.
- Agent-to-client requests must be answered. `session/request_permission` and the `fs/*` methods are requests, not notifications; leaving one unanswered stalls the turn and looks like a hung model.

The `initialize` response is worth reading once for its own sake - it costs no model call and carries things `--help` does not: `totalContextTokens: 500000` (an independent second route for §7's window), `x.ai/capabilities.toolOverrides` reporting `x_keyword_search` and `x_semantic_search` on with `x_user_search` and `x_thread_fetch` off (§5.2), `x.ai/hooks` naming the blocking events (`pre_tool_use`, `stop`, `subagent_stop`) and the decisions they may return, and an `availableCommands` list carrying `deep-research`, `workflow` and `goal` alongside `compact` and `context`.

There is no `--json-schema` equivalent, so the structured-output discipline of §4.4 does not apply here; a client reads `session/update` notifications and the `stopReason` on the prompt reply instead.

### 5.6 Resuming a session and making it compact itself

Measured on 1.0.13, 2026-09-02, five probes plus one production reviewer round (seats `rounds.py`, TDF audit round 4). Before this the `--resume` row above said "help only" and the seats skill treated a brief digest as the only compaction a stateless seat could have. Both are withdrawn.

- `grok -p '<prompt>' --resume <sid> -m grok-4.6 --effort high --output-format json` continues the session: the envelope carries the same `sessionId`, the model recalls the earlier turns (asked to name a value it was shown in the first run, it did), and `structuredOutput` comes back as on a first run. Seat wiring: `skills/seats/scripts/grok.py build_command(..., resume=<sid>)`; the dispatcher accepts `resume` and `env` per brief row.
- Resume is a continuation path, never recovery. The record of a cancelled or timed-out run is not made whole by resuming it; re-dispatch that.
- The prompt cache does not survive the gap between runs. Every resumed run measured had `cache_read_input_tokens` 0 on its first call; the saving is in what the seat does not re-read, not in cache hits. Keep the resumed brief to the diff and the dispositions, and the seat re-reads only what the diff touches.
- `GROK_AUTO_COMPACT_THRESHOLD_PERCENT=<n>` (environment, per dispatch) moves the auto-compact point from the 80% default. The unit is percent of the 500K window, so 35 = 175K, under the 200K cliff of §7.1. Compaction fires between tool turns inside a run, not at the start of a resumed run: a 2% threshold on a 15K-token resumed session with no further tool turns did not compact, while 1% on a running probe produced six checkpoints and thrashed (re-read loop, timed out). At 35 the three resumed seats of the production round each compacted once, one to two minutes in, then finished. Evidence per session: `~/.grok/sessions/<url-encoded cwd>/<sid>/compaction_checkpoints/` (one `segment_NNN.md` per compaction) and `compaction/<uuid>.json`; open them by the session id, never by glob over the sessions directory.
- Other knobs exist and are unmeasured: `GROK_COMPACTION_MODE`, `GROK_COMPACTION_DETAIL`, `GROK_COMPACTION_VERBATIM_INPUT`, `GROK_COMPACTION_WALL_CLOCK_SECS`, `GROK_CONFIG_PATH`; the ACP surface has `session/resume` and `session/prompt`. Do not quote them as working until someone measures them.
- Cost, two production rounds (opus refuter fresh, three grok seats resumed with 35): in the first resumed round the seats cost 0.42×, 0.43× and 0.16× their previous fresh round (the largest went from 375K to 113K input tokens); in the second, resumed again, $0.74 to $0.83 each at 42K to 54K input. Finding quality held: the three resumed seats independently converged on the same real defect in the first diff and returned zero on the second. Per-seat table in the seats SKILL.md "Rounds" section. The opus refuter, resumed from the ninth round with `claude -p --resume <sid>` (no compaction knob needed), went from $5.38 to $8.29 fresh to $1.09; that seat had been 60% or more of every round's cost while fresh.

---

## 6. Reading a failure

Ordered by how often each cause actually fires (§4.0). Run it before attributing anything to grok's ability.

1. Did the side effect actually happen? If the file was not written, the command not run, the commit not made - check for a permission cancel first, §4.2. This is the single largest cause on record. The classic shape is a one-second empty run, but the measured `dontAsk` case took 7 s and returned a fluent sentence describing the work it was about to do, so do not screen on speed or emptiness - screen on whether the world changed. The field lives in the session's `events.jsonl`, keyed by the `sessionId` the envelope returned:

   ```bash
   grep -o '"cancellation_category":"[^"]*"' \
     ~/.grok/sessions/*/<sessionId>/events.jsonl
   ```

   Values seen: `permission_cancelled` (caller - §4.2), `max_turns_reached` (caller - step 2), `mid_turn_abort` with `"trigger":"send_now"` (an operator interrupted). None of them is a model failure. If you do not have the id, the parent directory is the percent-encoded cwd, so `~/.grok/sessions/$(python3 -c "import urllib.parse,sys;print(urllib.parse.quote(sys.argv[1],safe=''))" "$PWD")/` narrows it.
2. Did it stop after one short turn? Check `--max-turns` at the dispatch site. A third of all turn-limit cancels were `limit=1`.
3. No assistant or tool events at all? Inference aborted before the first token (§4.5). Nothing reached the model. Re-run; suspect concurrency if it was a fan-out.
4. Exit code non-zero? Harness or CLI, not the model. Read stderr.
5. `structuredOutputError` non-empty? The CLI's own statement that no constrained output was produced - §4.4. Not a model judgment. The inverse trap: a CLEAN structured payload from a tooled worker with `num_turns` 1 is §4.6 **only if `--json-schema` was on the command line**. On the contract route (`--output-format json`, schema in the prompt) the same envelope is a false hole for X/web workers (§4.3e). Empty-but-valid from a worker that needed tools, with `--json-schema` present, is the suppression, not a negative result.
6. Envelope unparseable, or the answer looks like a placeholder? §4.3b - take the last JSON object, not the first. Check for a CLI upgrade that moved the shape.
7. `stopReason` unexpected? §4.1. Surface it verbatim and gate on `structuredOutputError` instead of comparing against a whitelist.
8. Did the work "not happen" despite a clean exit? §4.2(a) - look for a `--permission-mode` flag at the dispatch site, including inside `worker.py`.
9. Did the agent not use a tool it should have - or use one it should not? §4.3. Count its tools: your tokens plus two means bound for file/shell lists, plus four if web search/fetch is in the list, 22 means voided.
10. Only after all nine: read the payload as grok's actual answer, and check it against §3.1 before calling it a model failure.

A dead worker is a hole in the result, never an empty finding list. Record it as a hole.

---

## 7. Spec reference

From `~/.grok/models_cache.json` (origin `https://cli-chat-proxy.grok.com/v1/models`):

| Field | Value |
|---|---|
| Model id | `grok-4.6` ("Grok 4.6", "SpaceXAI's latest frontier model"). `grok-4.5` is still listed and still dispatchable |
| Context window | 500,000 - but only the first 200,000 bills at list price (§7.1). Second route: the ACP `initialize` reply reports `totalContextTokens: 500000` (§5.5) |
| Reasoning efforts | 4.6: `xhigh`, `high`, `medium`, `low`. 4.5: `high`, `medium`, `low`. No `max` on either. Second route: the CLI's own validator rejects a bad level with the per-model allowed set (§1) |
| Knowledge cutoff | 2026-02-01 (single source, secondary) |
| Auto-compact threshold | 80% of context = 400K, i.e. past the 200K cliff. Per-dispatch override: `GROK_AUTO_COMPACT_THRESHOLD_PERCENT=<n>` in the environment (measured 1.0.13, §5.6). Interactive `/compact` exists; there is no CLI flag |
| Backend search | supported |
| Laziness detector | disabled, `max_nudges_per_session: 0` |
| API backend | `responses`, bearer auth |
| Billing label | `grok-4.6-build` |

The two model entries in the cache file differ in five fields and four of them are names: `id`, `model`, `name`, `system_prompt_label`, and `reasoning_efforts`. Context window, auto-compact threshold, `agent_type` (`grok-build-plan`), backend search, laziness detector and API backend are byte-identical between 4.5 and 4.6. This is the spec-level corroboration of xAI's "post-training upgrade on the same base" description, and the reason §4 is inherited rather than re-run.

One anomaly, recorded because it will mislead someone. In 4.6's `reasoning_efforts` list both `xhigh` and `high` carry `"default": true`, while the scalar `reasoning_effort` field on the same object says `high`. The scalar is the one that matches observed behaviour and the secondary write-ups. Read the scalar; do not read the list's flags as a statement about the default.

Envelope keys observed on 1.0.0 (success path): `text`, `stopReason`, `sessionId`, `requestId`, `thought`, `usage`, `num_turns`, `total_cost_usd`, `total_cost_usd_ticks`, `modelUsage`, `structuredOutput`.

`usage` carries `input_tokens`, `cache_read_input_tokens`, `cache_creation_input_tokens` (new in 1.0.0), `output_tokens`, `reasoning_tokens`, `total_tokens`.

The billing label `grok-4.6-build` is not in the cache file - it appears as the `modelUsage` key on the response envelope, and it tracks the model, so it is a second route for checking which model a run actually reached. Do not cite it as a spec field.

### 7.1 Pricing, and the 200K cliff

Published API rates for grok-4.6. They are unchanged from 4.5: a frontier upgrade at flat price. Two independent sources agree on the numbers:

| | Input | Cached input | Output |
|---|---|---|---|
| Request under 200K tokens | $2 / 1M | $0.50 / 1M | $6 / 1M |
| Request at or over 200K tokens | $4 / 1M | $1 / 1M | $12 / 1M |

200K is a cliff, not a slope, and this is now corroborated rather than single-source. Both sources state the mechanism in their own words - "Applies to the full request, not just the overage… once a request reaches 200K tokens, the entire request is billed at $4 / 1M input and $12 / 1M output", and "a request with 201,000 input tokens pays the doubled rate on all 201,000 tokens, not just the 1,000 token overage". The previous edition could only call the doubling corroborated and the whole-request re-pricing single-source. Both halves now hold.

Two smaller corrections that came with the re-read. The cached rate at or above the threshold is $1 / 1M, not the blank this table used to carry. And one source reports 4.5's cached input at $0.30 rather than $0.50, describing it as a post-launch cut on 4.5 - which would make cached input the one column where 4.6 is dearer than its predecessor. That is single-source and about 4.5, so it changes nothing about how to dispatch 4.6; it is recorded because it is the only direction any of these rates has been reported moving.

Priority Processing is a 2× multiplier on every token type, not a model. If a response confirms `"service_tier": "priority"`, every figure in this section doubles.

Three consequences for how you dispatch:

- The context window is 500K but only the first 200K is at list price. The remaining 300K costs double. A worker that fills its window is not paying a little more, it is paying twice for everything it read.
- A request at 201K can cost roughly twice a request at 199K. If a fan-out worker sits near the line, split it. This is a second, independent reason for §3.1's chunking rule - that one was about silent truncation, this one is about money.
- Cached input is 4× cheaper than fresh input ($0.50 vs $2). Reuse of a stable prefix is worth real money; `usage` reports `cache_read_input_tokens` separately (above), so you can check whether a dispatch shape is actually getting the discount instead of assuming it.

This is also what is left of §2's cost argument now that the token-efficiency row is gone. The old claim - "~4× fewer output tokens per resolved task" - was an argument about output at $6/1M, and it only ever survived the cliff if the run stayed under 200K. With no 4.6 successor to that number, the rate card is the whole case: half the list price of comparable frontier models, on the condition that the request stays on the cheap side of 200K. A grok worker that reads an entire repo into context before working forfeits that condition, and now has no measured efficiency advantage left to forfeit it against.

Not established here: pricing for image generation, video, or the X/web search tools. The one page checked lists search as an included feature and names no media rate. Do not quote a media price from this document.

And the rate card above may not be what this machine is actually spending. The CLI authenticates two ways, and an OAuth session token takes precedence over an API key (`02-authentication.md`: "Grok uses the API key as a fallback when no session token is active"). On this machine there is no `XAI_API_KEY` or `GROK_API_KEY` in the environment, and `~/.grok/auth.json` holds an `auth.x.ai` OIDC session - so runs here consume a subscription pool, not metered API billing.

That reframes every dollar figure in this document. `total_cost_usd` on the envelope is then an API-equivalent estimate, not an invoice; the resource actually being spent is a percentage of a weekly pool. It is also the likeliest reason a least-squares fit of `usage` against `total_cost_usd` across twelve runs failed to recover the published $2 / $0.50 / $6 rates. Treat §7.1's dollars as relative magnitudes for comparing dispatch shapes, treat the 200K cliff as a fact about the API path, and establish which path a machine is on before quoting spend to anyone.

One more thing that file settles: the account carries a `team_id` and a `coding_data_retention_opt_out` field, which is consistent with the Zero Data Retention classification that blocks video generation in §3.2. The video failure is an account property, and this is where that property lives.

Cost of a trivial one-turn schema call is not a constant - it tracks how many tools are injected into the preamble. A tightly bound tool set lands around $0.025–0.030; a voided or full 32-tool run around $0.041 (~$0.031 on 0.2.112). Input is ~14–19k tokens before your prompt even starts, so the preamble dominates a small call: batch trivial questions rather than issuing many, and note that a voided allow-list costs money as well as safety.

What each claim rests on, so you know how hard to lean on it.

- Strongest: the flag tables in §4.3, §4.3c, §4.3d and §5. Each row is one fresh `grok -p` session with an identical prompt and schema, differing only in the flag under test, run in a single cwd so the counts are comparable.
- Weakest: the volume figures in §4.0, §4.5, §3.1 and §8. They come from grep-led mining of this machine's own records (8,442 grok session files, 1,474 Claude transcripts, the decisions ledger, the CLI logs). No pass read its full surface, so every count is a lower bound on its category, and quality failures in runs that left no error marker were never assessed at all.
- The workers that produced that mining were themselves misconfigured: they ran with `run_terminal_command` in `--tools`, which voids the list (§4.3), so they executed with 22 tools rather than the four intended, and their self-report canary returned the wrong answer. Findings were spot-checked against primary sources, but the dispatch was an instance of the bug this document describes.
- §4.4 is carried from 0.2.112 and has not been re-measured on 1.0.0 (§9.6).
- Media counts were re-derived by a second route, and the first route was wrong. "243 across a two-day window" came from filtering session files by mtime, which drags in the previous day's turns; by event timestamp it is 294 all-time. Two independent workers and one hand-written script all agreed on 243 because all three shared the mtime filter. Agreement across routes is worth nothing when the routes share an upstream filter.
- No image or video was generated as a probe, because generation bills. Every capability claim in §3.2 is read out of work that had already been paid for.
- The manual was reviewed adversarially by two workers, one refuting with its own shell and one judging purely on use. That produced §4.3d, the operator card and the media correction, and the refuter was also wrong on its own headline claim. A reviewer's refutation is a lead, not a verdict; re-check it at the source like anything else.

Benchmark sources, 4.6. [xAI, Grok 4.6](https://x.ai/news/grok-4-6) for the full comparison table, [MarkTechPost](https://www.marktechpost.com/2026/08/12/spacexai-releases-grok-4-6/) as the second route on every score plus the confidence-interval caveat and the effort level the figures were taken at, [eesel](https://www.eesel.ai/blog/grok-4-6-pricing) for the rate card and the worked 201K example. The §2 table is vendor-primary with one secondary corroborating route; nothing in it is independently produced.

Benchmark sources, 4.5, kept because §2's 4.5 column and the withdrawn claims trace to them. [xAI, Introducing Grok 4.5](https://x.ai/news/grok-4-5), [Artificial Analysis](https://artificialanalysis.ai/articles/grok-4-5-brings-spacexai-to-the-the-intelligence-frontier), [DataCamp](https://www.datacamp.com/blog/grok-4-5), [apidog](https://apidog.com/blog/grok-4-5-benchmarks/)

The 4.6 spec facts in §7 rest on two routes that do not share an upstream: `~/.grok/models_cache.json` (fetched 2026-08-13T09:37Z from `cli-chat-proxy.grok.com/v1/models`), and the CLI's own behaviour - `grok models` for the list and default, the effort validator's rejection message for the per-model menu, and a live one-turn `xhigh` dispatch that returned `structuredOutput` and a `grok-4.6-build` billing key.

---

## 8. How underestimation actually shows up

Do not expect to catch this by watching your own wording. Across 1,474 candidate transcripts, "too complex for grok", "simple enough for grok" and "use claude instead" return zero hits: a host that underrates grok never says so. Watch for these five moves instead.

1. Inventing unavailability, then rationalising it. A transient permission-classifier block became a runtime swap for four passes, and the swap was then declared free because the substitute found more than the runtime it replaced. Re-probe before declaring a runtime unavailable, and never grade a substitute against the thing it stood in for.

2. Reading an outage as a verdict. An API 402 (Build balance exhausted) killed three seats and produced "GROKはもう使わないでください" on the record, corrected afterwards to a temporary outage. A billing failure is one uncorrected sentence away from becoming a standing capability judgment in the ledger.

3. Naming a reason that is real but unmeasured. "Calibrated to Claude aesthetics", "needs `xhigh`, which grok lacks", "permanent records, judgment" - each names something other than "grok is worse", and in none of them was grok measured against the task. A named reason is not a measurement.

    The middle one has since expired, and how it expired is the lesson. "grok lacks `xhigh`" was true when it was written and false by 2026-08-12, when 4.6 shipped with `xhigh` on its menu (§1). Nobody refuted it; it stopped being true while sitting in the record as a standing reason not to dispatch. A capability claim about another vendor's model has a shelf life measured in weeks, so the fault was not the claim but the tense - it was filed as a reason rather than as a dated observation. Every capability sentence here inherits that risk, which is why §7's closing block names the route and the date behind each one.

4. Comparing against an unequipped grok. This one was itself asserted here without a probe, and the probe refutes half of it. grok has no instruction file of its own on this machine, but on a bare run it reads claude's through the compat cells, so it is equipped unless the dispatch turned those cells off (§5.2b). Scouts that returned reports ignoring house style were either stripped by their dispatcher or running a build without the cells. Either way the gap belongs to the dispatch shape, not to the model: check `grok inspect` in the dispatch's own cwd before reading a style miss as a capability gap.

5. Asserting a missing capability instead of listing the tools. Cheapest to prevent, most expensive observed. One host declared "grok CLI はコーディングエージェントで、画像生成は持っていません" and began routing the work to Gemini, then found `image_gen`, `image_edit` and `image_to_video` minutes later. The same day, the same host forced English labels onto a Japanese deck on the assumption that image models cannot draw long Japanese or tables, and predicted that a deliberate blank would be filled and that `image_edit` would destroy a layout. Four assertions of incapacity in one day, none preceded by a probe, three of them refuted by measurement - one of them after the work had already been re-routed to another vendor. Enumerating the tool list is one cheap call. Never assert grok lacks a capability: enumerate (§4.3), and when a limit is real, name the layer it sits in, because "the CLI tool takes two arguments" is not "the model cannot do this" (§3.2).

## 9. Open items

Ranked by what costs the most if left alone. The 4.6 items are first and unnumbered: other sections cite these entries by number (§9.6, §9.13), so the numbering below is frozen rather than reshuffled.

Opened by 4.6, in the order they will cost:

- Every dispatcher on this machine still pins `grok-4.5`, and none has been audited since 4.6 shipped. Two failure shapes, and the second is worse. A site that pins 4.5 keeps running the older model and reads as current. A site that pins nothing silently changed models on 2026-08-12, so any cross-run comparison spanning that date is comparing two models and does not say so. Neither shape announces itself, and `seats`, `deckgate` and every ad-hoc `grok -p` in this history are all unchecked. This is the same class of bug as §9.3: what a dispatch actually ran is not in its output.
- The ~4.2× output-token advantage has no 4.6 successor and was this document's most-quoted number (§2). Until someone re-derives it, the token-efficiency argument for choosing grok is unsupported. It is a re-measurement, not a search: the shape is a resolved-task benchmark with output tokens recorded per task.
- `xhigh` is unmeasured here and unmeasured by the vendor's published table, which is entirely `high` figures. What it costs is not published either, and reasoning tokens bill as output. So the one new capability 4.6 brings is the one nobody has priced. The cheap probe is a matched pair on a hard single-shot reasoning task, `high` against `xhigh`, comparing `reasoning_tokens` and answer quality.
- Whether the CLI's system prompt changed with the model is unread (§5.2a). Only the label field is known to move. The 3,814-character body was measured on 4.5.
- 4.5 remains dispatchable, and nothing has established how long that lasts. A pin to 4.5 is a pin to a model the vendor has superseded; if it is withdrawn, every site still pinning it fails at dispatch rather than degrading.

1. **Closed 2026-08-14, and the fix that closed it was not the one shipped the day before.** Depth 0 on the grok launcher rested on omission: `seats/scripts/grok.py` withheld `spawn_subagent` by never naming it in `_GROK_TOOL_MAP`, which controls nothing while a list is voided, and covers nothing at all for a seat that names no tools. On 2026-08-13 that launcher started passing `--deny Agent`, and this entry recorded it as enforcement. **It was inert.** The rule grammar has no subagent prefix (§4.3d table), so the rule exited 0 and did nothing, and a worker under it spawned a subagent and got a task id back. Three routes measured against one prompt, session history read for the call rather than the worker asked:

    | | `spawn_subagent` called |
    |---|---|
    | `--deny Agent` | yes - inert |
    | `--disallowed-tools spawn_subagent` | yes - no-op, as §4.3c already had it |
    | `--disallowed-tools Agent` | **no** |
    | `--tools read_file,grep` (omission) | no |

    Both working routes are now used by `seats` and `deckgate`: the filter flag is passed unconditionally, including when a seat names no tools, which is the case omission cannot cover. `--tools` still binds alongside it - a worker given `read_file,grep` plus the flag was refused the shell. The flag is not repeatable, so it carries exactly one name. Still open: every ad-hoc `grok -p` in this history passes neither, and no dispatch canaries the tool count, so a voided list is caught by a test at commit time and by nothing at run time.
2. What ran unbound cannot be recovered. Before d-ah-20260810-010 every seat that requested shell or web ran with 22 tools including `write`, read-only seats included. A voided list grants more than the declared set rather than less, so such a seat could have written outside its scope and returned a normal-looking verdict, and nothing in the record distinguishes that from a compliant run. Read any seat verdict from before that fix as unscoped.
3. Which dispatches strip the compat cells is not enumerated. grok has no instruction file of its own, but reads claude's on a bare run (§5.2b), so whether a comparison was equipped depends on the dispatcher rather than on the runtime. `deckgate` sets all ten twins to false deliberately; what every ad-hoc `grok -p` in this history did is unaudited, and none of them record it in their output. A cross-runtime quality comparison on this machine is uninterpretable until the dispatch prints its own `grok inspect`. `seats` now does: as of 2026-08-13 it captures `grok inspect --json` once per distinct launcher directory before any worker starts, and writes the cells, the rule count and the trust flag into `ledger.json` under `grok_environment`. It strips nothing, so what it records is the equipped case. Runs from before that date remain unaudited and cannot be made so afterwards.
4. `~/.grok/config.toml` keeps `permission_mode` under `[ui]` next to `yolo = false`, and its `[privacy]` section is rejected as an unknown field. The value it holds, `always-approve`, is not in `--permission-mode`'s enum at all - it belongs to `--always-approve`'s subsystem (§4.2). And there is no `--yolo` flag: `yolo` is a TUI setting, whose headless counterpart is `--always-approve`. Both halves are now measured and they cut in opposite directions. The config value does resolve: a run with no permission flag and no terminal deleted a file on the built-in dangerous list without asking, so the harness's "the config already handles approval" assumption is true, and true in the permissive direction - every grok on this machine is in bypassPermissions by default, including the ones nobody wired that way. What the config does not do is save a run that passes `--permission-mode` itself, because the CLI overrides config for that process (§4.2a). The open part was the blast radius: no dispatcher recorded the mode it ran under, so "was that seat contained?" was unanswerable. `seats` closed it on 2026-08-13 from both sides, which is the shape any other dispatcher should copy - either half alone misleads. The ask: each seat row carries `deny_rules`, the rules its own dispatch passed. What the ask landed in: `grok_environment` per launcher root, captured pre-run. Both are needed because the ambient side can beat the dispatch - and does, silently. Still open for `deckgate` and every ad-hoc run, and unrecoverable for everything before that date. 4a. `--allow` has no measured positive effect. Three rule forms all failed to lift a `dontAsk` cancel (§4.2a). Whether it grants anything under `default` or `plan` mode is untested, so the manual can currently only vouch for `--deny`, its mirror.
4b. Folder trust has no dispatch-site control (§4.3f). The documented `--trust` flag does not exist on 1.0.0, so the only non-interactive routes are hand-editing `~/.grok/trusted_folders.toml` or `GROK_FOLDER_TRUST=0`, which trusts every folder that process touches. Nothing on this machine has been audited for repo-committed permission rules that were assumed to be in force; any that exist have been doing nothing. The mirror is untested: whether a *trusted* checkout's `allow` rules can widen a dispatch that thought it was bounded.

4c. `grok inspect` under-reports permission rules, and a second measurement on 2026-08-13 widened the gap and pinned the arithmetic. It never lists `.grok/config.toml`-sourced rules in `sources` even when they load, and it reports untrusted project files as neither loaded nor `skipped` - they are simply absent. It also omits claude's user-level settings: in `agent-harness`, `sources` named one file holding 46 rules while reporting 86 loaded; the missing 40 are `~/.claude/settings.json` (17) and `~/.claude/settings.local.json` (23), neither named. Under `~/.claude` the same two files give 40 while `sources` names one holding 23. Both sums reconcile exactly, which is what establishes that the `loaded` count is sound and the list is partial rather than both being unreliable. Read `sources` as "files inspect named", never as provenance. Two further facts from that pass: the count is per directory and the spread is wide (86 here against 40 elsewhere on one machine, one minute), so a capture keyed to anything but the launcher directory attributes the wrong environment; and `projectTrusted` has no observed false here - even a fresh `mktemp` directory with `projectRoot: null` reports true - so §4.3f's inert-rules failure has not actually been seen, only reasoned about.

5. `seats/reference/grok-json.md` is a 0.2.112 document still sitting in a runtime path. Its two known-moved constants are now labelled at the top of the file and corrected in `worker.py` (`end_turn`, and last-beats-first), but the rest of it - the envelope key list, the cancellation shape, the cost figures - has not been re-measured on 1.0.0. Re-measure it or route its readers here.
6. §4.4 predates 1.0.0 and has not been re-measured on it.

6a. Of `grok agent`'s four transports only `stdio` has been measured (§5.5). `serve` binds a WebSocket port with a token that can come from `GROK_AGENT_SECRET` or be auto-generated to stdout, and it has a `--remote` proxy mode; `headless` dials an outbound relay; `leader` shares one backend across clients and ignores `--plugin-dir`. Nothing about their exposure, authentication or lifetime has been probed here.
7. Parallel grok fan-out contends on `auth.json.lock` (45s/10s timeouts, empty lock-holder metadata assumed alive), and 110 of 124 error-sessions - clustered on parallel batch jobs - died before the first token. Concurrency limits on this machine are not characterised; treat large fan-outs as unproven. One data point, 2026-08-25, grok 1.0.5: sixteen `grok -p` search workers, `PARALLEL=5`, 1.5 s stagger, `--max-turns 28`, 900 s wrap, finished in 1062 s with 0 lock deaths and 0 pre-token aborts. The first attempt of the same sixteen died in 23 s on `--deny NotebookEdit` (§4.3d), which is a wiring abort, not lock contention. n=1 at width 5 does not close the item.
8. grok hooks fail open by documented policy (crashed, timed-out or missing hooks allow the tool call). Do not use them as a security boundary.
9. On macOS, sandbox `restrict_network` is a no-op for child processes - enforced on Linux only.
10. RESOLVED 2026-08-24 (see §3.2): the video block no longer holds - `image_to_video` completed and the mp4 was verified on disk. The paragraph stands as history of why it went unprobed for a month. Original entry: video is blocked by tenancy, and it is worth finding out whether that still holds. The two `image_to_video` calls on record (2026-07-26) died on `Zero Data Retention teams must provide output.upload_url` (§3.2). Nobody has retried since, and nobody has established whether the account is still ZDR-classed or whether a newer CLI passes an upload URL. `reference_to_video` has never been called at all. Until someone checks, "grok cannot do video" is a statement about this tenancy on that date, and must be written that way.
11. The xAI HTTP image API has never been called from here. `POST /v1/images/edits` with a reference image is vendor documentation only (§3.2). Do not cite it as a measured capability, and do not cite the CLI's two-argument `image_gen` as evidence the models lack reference input.
12. Media volume: count by event timestamp, and name the log. `unified.jsonl` only spans 2026-08-09T18:03 → 2026-08-10T05:32, so its 82 is a slice, not a total; the session `events.jsonl` corpus gives 294 `image_gen` all-time. An earlier figure of "243 in the 08-09..10 window" was an artefact of filtering session files by mtime, which drags in the previous day's turns (§3.2). Any future history mining on this machine inherits that trap.
13. Last-mile stops are still open (§3.1): seven of eight workers produced correct work and stopped before committing, but a codex smoke run failed at the same step, so it is not established as grok-specific. One candidate cause has now been ruled out - the system prompt's `<action_safety>` block does not suppress local commits, tested both bare and with explicit authorization (§5.2a). Next candidate: whether the stall was actually at `push`, which that block does name. 13a. The CLI's own docs cover 8 of its 32 tools. `01-getting-started.md` lists the file, shell, web and todo tools and omits the `x_*` family, all four media tools, the `scheduler_*` family, `monitor`, `workflow`, `use_tool` and `search_tool` entirely - and lists `memory_search`, which did not appear in any measured tool set. §§5.2–5.3 exist because of this. Anything a future build adds will be undocumented the same way; the discovery method is to call the tool and read the validation error.
14. `--no-subagents` is a no-op (§4.3c) and `--disallowed-tools spawn_subagent` is another. A third joined them on 2026-08-14: `--deny Agent` is accepted on exit 0 and does nothing, because bare rule prefixes are never validated and the grammar has no subagent prefix (§4.3d, §9.1). Three shipped spellings that read as controls, and the fourth - `--disallowed-tools Agent` - is the only one that works. Worth reporting upstream; until then, anything on this machine claiming depth 0 through any of the three is not depth-limited, and any past run that relied on them should be re-read as depth-1. This is a general shape rather than three accidents: `--tools` fails open on a bad token, `--deny` fails open on a bare misspelling, and neither says so. The 1.0.5 exception is the other direction: `--deny NotebookEdit` now fails *closed* with `unsupported tool prefix` and aborts the dispatch (§4.3d). Assume a permission flag is inert until a control says otherwise, and assume a prefix table is stale until the oracle is re-run on the running CLI.
15. Measured 2026-08-10: the meter reads 39% of the weekly pool, resetting Aug 15 15:50. The account is SuperGrok Heavy ($300/mo) on an OAuth session, so `total_cost_usd` is notional against a pool (§7.1). One day's local aggregate: 353 sessions, 428 turns, 2,019 model calls, 109.5M input (87.6% cache reads), 2.0M output, ~9.2h of API time, ~$70 by the CLI's own costUsdTicks against ~$87 from the published rate card - the rate card runs ~24% high here, and the CLI figure is the primary one. Heaviest directories: agent-harness-seats-v2 $21.29, veins $11.15. The meter is TUI-only (`/usage`, alias `/cost`); a headless `grok -p "/usage"` is read as plain text and burns turns.

    Still unknown: how a pool percentage maps to tokens on this tier, and what the server-side tools (§4.3e) add beyond the token figures. Subscriber reports on X (2026-05..08, anecdote, not measurement) describe one weekly pool shared across chat, Build, Imagine and Voice, with burn rate as by far the loudest complaint - one user measured 246,975,735 tokens as 100% of a $30 weekly pool, and several report draining it in hours. Two first-person accounts on the same day, same tier, both using Grok Build differ by roughly 100×: one could not make the plan last two days, the other hammered it all day and read 1%. On Heavy specifically, one subscriber reported a single day of coding emptying 100% of the weekly pool, and another logged 41% → 81% in 3h17m (Build 60 / Chat 18 / Imagine 3). Read all of it as evidence that burn is unpredictable, not as a rate - and note that the tier buys no protection from silent quota changes: several users report being cut days after upgrading.
