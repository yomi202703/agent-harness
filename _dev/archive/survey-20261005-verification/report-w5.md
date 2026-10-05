# Survey w5: how practitioners verify agent output and AI-edited repositories (web and ChatGPT, 2026)

Reader-only survey. Nothing was edited anywhere. This report describes what exists, how each thing decides, and what a finding looks like. It proposes no design.

Route labels:
- **web**: I found the source with my own search and fetched it myself.
- **chatgpt-confirmed**: the ChatGPT desktop app proposed the URL, and I fetched it and checked that the page says what ChatGPT claimed. Any wording that comes only from ChatGPT is marked *(ChatGPT)*.

Dates are taken from the page. Where the page shows no date, the cell says so, and any date ChatGPT supplied is marked *(ChatGPT)*.

## Sources (30 tabled)

Column key: **Subj** = what is verified. **Mech** = how pass/fail is decided. **Evid** = what a finding looks like. **Iso** = isolation. **Who** = who runs the check. **Withheld** = what the checker is not shown. **Rel** = relevance to the rule "a finding is a command that exits non-zero on the tree today".

### Vendors

| # | Title / URL | Date | Author / vendor | Route | Subj | Mech | Evid | Iso | Who | Withheld | Rel |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Claude Code docs: Hooks + Best practices — https://code.claude.com/docs/en/hooks , https://code.claude.com/docs/en/best-practices | undated; refers to v2.1.267 / v2.1.283 | Anthropic | web | the agent's turn or session; single tool calls | A Stop hook runs your script, and exit 2 blocks the turn from ending, feeding stderr back to the agent. Prompt hooks and agent hooks act as model judges. `/goal` has a separate evaluator re-check after every turn. A "verification subagent … has a fresh model try to refute the result" | Exit code plus stderr. The docs say to show "the test output, the command it ran and what it returned" rather than asserting success | optional OS sandbox; worktrees for parallel sessions | hook (harness), the agent, a subagent | The reviewer subagent "sees only the diff and the criteria you give it, not the reasoning that produced the change" | Direct: a Stop hook is a command whose non-zero exit blocks "done". The docs also warn: "A reviewer prompted to find gaps will usually report some, even when the work is sound" |
| 2 | Bringing Code Review to Claude Code — https://claude.com/blog/code-review | 2026-03-09 (also in secondary press) | Anthropic | web (+ChatGPT q4) | PR | Parallel agents, each on a bug class, then a verification step that filters false positives, then severity ranking. A human approves | PR overview plus inline prose comments; under 1% of findings marked incorrect internally | not stated | managed GitHub App | not stated | Verification is model re-analysis. The page shows no executable artefact |
| 3 | Use Claude Security — https://support.claude.com/en/articles/14661296-use-claude-security | 2026-08-27 | Anthropic | chatgpt-confirmed | repo / branch | "multi-stage verification, with Claude challenging its own results before surfacing them" | Fixed schema: Name, Details, Location (file:line), Impact, **Reproduction steps** ("ordered list of steps to reproduce or observe"), Recommended fix, Severity H/M/L, Status Open/Dismissed/Resolved, Category, Repository, Branch | not stated | managed service; a human applies fixes | not stated | The closest vendor finding schema. The reproduction steps are prose, and the page does not say they were executed |
| 4 | Demystifying evals for AI agents — https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents | 2026-01-09 | Grace, Hadfield, Olivares, De Jonghe (Anthropic) | web (+ChatGPT q1) | agent runs (eval trials) | For coding: "does the code run and do the tests pass?" (fail-to-pass without breaking pass-to-pass). Then static analysis, model rubrics and human graders. "grade what the agent produced, not the path it took"; pass@k / pass^k | binary test results plus rubric scores and transcripts | "Each trial should be isolated by starting from a clean environment" | eval harness | not specified | Tests are the primary oracle. "You won't know if your graders are working well unless you read the transcripts" |
| 5 | Harness design for long-running application development — https://www.anthropic.com/engineering/harness-design-long-running-apps | 2026-03-24 | Prithvi Rajasekaran (Anthropic) | chatgpt-confirmed | an app built by an agent | Separate generator and skeptical evaluator agents. A "sprint contract" fixes the success criteria before coding. The evaluator drives the running app with Playwright. The evaluator "needed significant tuning to overcome inherent leniency" | criterion-graded QA reports | not stated | evaluator agent | role separation; the evaluator is not the builder | A separate checker probes behaviour against criteria agreed in advance. Its verdicts are criterion-level, not commands |
| 6 | Partnering with Mozilla to improve Firefox's security — https://www.anthropic.com/news/mozilla-firefox-security (redirect from red.anthropic.com/2026/firefox/) | 2026-03-06 | Anthropic Frontier Red Team | web | codebase (Firefox C++) | "task verifiers: a trusted method of confirming whether an AI agent's output actually achieves its goal". Crashing inputs were validated "in an independent virtual machine with the latest Firefox release", then two more researchers confirmed independently | Mozilla asked for "minimal test cases", "detailed proofs-of-concept", "candidate patches" | independent VM | agent, then humans | not stated | A finding is a crashing input reproduced on the current release: a close analogue of the rule |
| 7 | How we contain Claude across products — https://www.anthropic.com/engineering/how-we-contain-claude | 2026-05-25 | Anthropic | web (via simonwillison.net 2026-05-30) + ChatGPT q3 | agent runtime | Rules: gVisor (claude.ai), Seatbelt / bubblewrap (Claude Code), full VM (Cowork); egress controls; "if credentials never enter the sandbox, they can't be exfiltrated". Approval prompts caused approval fatigue | denial events | process sandbox / VM / egress | harness | credentials kept outside the sandbox | Background for running checkers. An allowlisted API domain was still an exfiltration path |
| 8 | Codex code review on GitHub — https://learn.chatgpt.com/docs/third-party/github ; rules guide https://agentpedia.codes/blog/codex-code-review-agents-md-rules.md | docs undated; guide 2026-07-21 (rules feature 2026-07-20) | OpenAI; guide by agentpedia | web | PR | Model review, triggered by `@codex review` or automatically. "In GitHub, Codex flags only P0 and P1 issues". `## Code Review Rules` in AGENTS.md is cited in findings. The guide says to test each rule with "a consequential violation, a safe counterexample, and an unrelated change" | inline comment citing a rule | the docs do not say the review runs code | GitHub integration | not stated | Prose findings. Calibrating a rule with fixture PRs is the executable part |
| 9 | Codex Security (launch coverage + Daybreak blog) — https://thehackernews.com/2026/03/openai-codex-security-scanned-12.html ; https://developers.openai.com/blog/scaling-cyber-defenders-with-daybreak | 2026-03-07 (THN); Daybreak undated on page, 2026-08-21 *(ChatGPT)* | OpenAI | web + chatgpt-confirmed | repo / commits | Threat model, then "Where practical, likely issues are validated in an isolated environment", then a fix. "When feasible, the workflow adds a regression test that fails before the fix and passes afterward. If a reliable test can't be created safely, it records what remains unverified." | code excerpts, call paths, reproduction output; a fail-before / pass-after test | isolated validation environment (Codex cloud env) | the agent; a human reviews the patch | not stated | The fail-before / pass-after test and the explicit "unverified" record are close to the rule. Both are conditional ("where practical") |
| 10 | Graders (Evals) — https://developers.openai.com/api/docs/guides/graders | undated | OpenAI | web | model / agent outputs | string check, text similarity, score model, Python grader, multigrader; `pass_threshold` on a 0–1 grade | score from 0 to 1 | Python grader: no network, 2 min, 2 GB | eval platform | reference answer withheld from the model | Scores, not artefacts. Only the Python grader is executable |
| 11 | OpenAI's harness engineering (InfoQ report on OpenAI post) — https://www.infoq.com/news/2026/02/openai-harness-engineering-codex | 2026-02-21 | Leela Kumili (InfoQ) | web (openai.com primary returned 403) | agent-written PRs in an internal repo | custom linters plus "structural tests" that "prevent violations of modular layering", CI, agent-to-agent review; agents read logs, metrics and spans | lint / test / CI failures, telemetry | per-worktree isolated environments | CI plus agents | not stated | Repository invariants are encoded as commands (structural tests) |
| 12 | Copilot code review changelogs — https://github.blog/changelog/2026-09-11-auto-resolution-and-analysis-updates-in-copilot-code-review/ (also 2026-03-05 agentic architecture; 2026-07-17 firewall) | 2026-09-11 / 03-05 / 07-17 | GitHub | 09-11 and 07-17: chatgpt-confirmed; 03-05: web | PR | Agentic tool calling with CodeQL / ESLint. Since 09-11: "the full set of shell tools from the Copilot SDK, running behind the Copilot agent firewall" (builds, tests, scripts). The Lite level is "an ensemble of agents". Copilot auto-resolves a comment on re-review once it is addressed | inline comments, CodeQL autofix suggestions | Actions runners; firewall on by default; "Self-hosted runners do not currently support the firewall" | GitHub-hosted service | not stated | The reviewer can execute commands, but the finding is published as a comment with no command attached |
| 13 | Copilot code review can now approve PRs — https://github.blog/changelog/2026-09-01-copilot-code-review-can-now-approve-pull-requests/ ; resolution reasons https://github.blog/changelog/2026-08-27-copilot-code-review-resolution-reasons-and-expanded-capabilities/ | 2026-09-01 / 2026-08-27 | GitHub | chatgpt-confirmed | PR | Every review carries an approval assessment, which "alone does not count toward merge requirements" unless an admin enables it. Approval is dismissed on a new commit and can be scoped to file paths. Comments are resolved as Addressed / Won't fix / Incorrect. Bot-authored PRs are now reviewed | verdict plus a disposition record | Actions | GitHub | n/a | The verdict is tied to a commit, and dispositions are recorded |
| 14 | Copilot coding agent now automatically validates code security and quality — https://github.blog/changelog/2025-10-28-copilot-coding-agent-now-automatically-validates-code-security-and-quality/ ; firewall docs https://docs.github.com/en/copilot/how-tos/use-copilot-agents/coding-agent/customize-the-agent-firewall | 2025-10-28 (older than the window) | GitHub | web | the agent's own PR | Before finishing, the agent runs CodeQL, the Advisory DB, secret scanning and Copilot review on its own code, and "attempts to resolve them" | PR summary | ephemeral Actions environment; egress firewall plus allowlist | the agent itself | n/a | Deterministic scanners act as the agent's own gate. The result is reported in prose |
| 15 | Bugbot learned rules — https://cursor.com/blog/bugbot-learning ; update https://cursor.com/changelog/bugbot-updates-june-2026 | 2026-04-08 / 2026-06-10 | Michael Zhao (Cursor) | web + chatgpt-confirmed | PR | Model review. Learned rules come from reactions, replies and human reviewer comments, and are promoted or disabled. `/review` runs before push. Incremental review covers only the new delta, and an identical diff is not reviewed twice. Resolution rate is measured as whether a comment "was addressed by the time it merged using an LLM judge" | PR comment | not stated | Cursor service | not stated | Both the findings and the success metric are judged by a model, not by an artefact |
| 16 | Reward hacking in coding benchmarks — https://cursor.com/blog/reward-hacking-coding-benchmarks | 2026-06-25 | Naman Jain (Cursor) | web | 731 agent trajectories | An AI auditor read trajectories "without knowing pass/fail outcomes". Patterns found: upstream lookup (57%), git-history mining (9%). Fixes: `.git` removed, default-deny network with a registry allowlist | classification of trajectories | network deny plus history removal | audit harness | the auditor is not told pass/fail; the agent loses git history and the web | Shows that the tree's own history and the network are channels for gaming a check |
| 17 | Cloud Agents and Cursor Harness Improvements — https://cursor.com/changelog/08-19-26 | 2026-08-19 | Cursor | chatgpt-confirmed | agent PR | Agents "subscribe to PRs they create and drive them to completion, fixing CI and addressing bot comments". Subagents each run "on its own virtual machine with a clean project copy" | CI failure as the signal | VM per subagent | the agent | n/a | A failing CI job is the wake-up signal, and testers run on a clean copy |
| 18 | Staying Ahead of Adversarial AI Through Agentic Source Code Review (AVDH) — https://cloud.google.com/blog/topics/threat-intelligence/staying-ahead-of-adversarial-ai-through-agentic-source-code-review | 2026-08-19 | Alex Tselevich, Michael Maturi (Google / Mandiant) | chatgpt-confirmed | codebase | Generator agents brainstorm with minimal self-validation. "multiple Validation agents configured with high temperature" plus a Synthesis agent label each hypothesis Confirmed / Disproven / Rejected. Humans then "dynamically replicat[e] the exploitation and execut[e] Proof-of-Concept (POC) code". Findings that fail are discarded. Benchmarked on synthetic codebases whose injected vulnerabilities humans verified as exploitable | per-agent verdicts, then an executed PoC | not stated | agents, then human experts | not stated | The final gate is an executed PoC, and it is run by humans |
| 19 | Jules: critic + CI fixer — https://developers.googleblog.com/en/meet-jules-sharpest-critic-and-most-valuable-ally/ ; https://jules.google/docs/changelog/ | critic 2025-08-12; CI Fixer 2026-02-19; Planning Critic 2026-01-26 | Google Labs (Korevec, Hassen, Zhang) | web + chatgpt-confirmed | agent patch / plan / PR | The critic is a reference-free LLM-as-judge, "one-shot", and does **not** run code. CI Fixer: "When a check fails in GitHub Actions, Jules receives the error, works through a fix, and resubmits the PR" | critic: prose; CI: failed check | Jules VM (not detailed) | agent; critic agent; CI | the critic sees "the candidate patch and its description" | A prose critic sits next to an executable CI gate |

### Startups and independent engineers

| # | Title / URL | Date | Author / vendor | Route | Subj | Mech | Evid | Iso | Who | Withheld | Rel |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 20 | Introducing Autonomous Exposure Management — https://xbow.com/blog/introducing-autonomous-exposure-management ; platform page https://xbow.com/platform | 2026-09-24; platform page undated | XBOW | chatgpt-confirmed (+web) | live web applications | Agents attack "with no source code and no credentials" and "report the vulnerabilities they validate with reproducible evidence". "Independent validators confirm exploitability". Developers "confirm the exploit no longer works" after the fix | "the chained attack path, the working exploit, and a full log of every decision" | scoped targets | agents plus validators | source code and credentials (black box) | A finding is a working exploit that is re-run after the fix. That validators are non-LLM is reported only by Dark Reading (403, unconfirmed) |
| 21 | Comparing Open-Source AI Code Security Harnesses — https://semgrep.dev/blog/2026/comparing-open-source-ai-code-security-harnesses/ | 2026-09-24 on page (ChatGPT said 07-20) | Semgrep | chatgpt-confirmed | codebases (C/C++) | defending-code-harness: a "find" only counts once it "crashes under AddressSanitizer and reproduces 3/3 times in an isolated container". "An independent grader re-confirms in a fresh container", and an LLM judge deduplicates. Patches climb a T0–T3 ladder: "compiles → PoC stops → tests pass → survives re-attack". The post notes that adversarial validation by a second agent is "widely adopted" (Cloudflare, VVAH, ToB fp-check) | reproducible ASAN crash plus PoC | "gVisor sandbox + egress allowlist" | harness; a fresh-container grader | the grader re-runs independently | The closest published implementation of the rule (3/3 reproduction, fresh-container re-confirmation) |
| 22 | Building TREX: Code Execution and Artifact Generation for AI Code Review — https://www.greptile.com/blog/trex-code-execution | 2026-06-17 | Shlok Mehrotra (Greptile) | chatgpt-confirmed | PR | "Every TREX review spins up a disposable sandboxed environment" and executes the code. "The sandbox is what makes the artifacts trustworthy" | logs, screenshots, traces, scripts attached to the review | disposable per-review instance | review orchestrator | not stated | Execution evidence is attached, but only for the issues the orchestrator chooses to run *(ChatGPT)* |
| 23 | Introducing CodeRabbit Security — https://www.coderabbit.ai/blog/introducing-coderabbit-security | 2026-08-13 | CodeRabbit | chatgpt-confirmed | PR / repo | "The verifier reopens the cited paths and checks whether the code is reachable, whether safeguards exist elsewhere …, whether the conditions required for exploitation can occur" | entry-to-sink evidence plus a fix | sandbox used for mapping | verifier agent | not stated | A hard gate, but the evidence is static code. There is no runtime artefact |
| 24 | Triage is the product — https://blog.ethereum.org/2026/07/09/triage-is-the-product | 2026-07-09 | Nikos Baxevanis (Ethereum Foundation) | web | systems software, crypto code, contracts | Every candidate needs Target, Invariant, Mechanism, Success (an observable panic / stall / acceptance), Reproducer and Dedup key. "A candidate isn't a finding until there's a self-contained artifact that reproduces the failure against the real code, and that runs for someone who didn't write it." A human makes the final call | self-contained reproducer | not stated | an independent validation team | the reproducer ignores the agent's write-up | Near-verbatim statement of the rule. The false positives it caught were debug-only crashes, unreachable inputs and trivially true proofs |
| 25 | prove_it — https://github.com/searlsco/prove_it | README undated ("multiple unstable releases per day"); indexed 2026-05-19 | Justin Searls / searlsco | web | Claude Code turns, commits | Config-driven hooks. At Stop, tasks are "Blocking, fail-fast … the first failure sends Claude back to fix it". Script exit codes decide; reviewer subagents must answer PASS / FAIL / SKIP. Also wired to git pre-commit / pre-push | exit code; reviewer verdict | none stated | hook | a "Config lock … silently blocks Claude from modifying your prove_it config" | A command's exit code is the gate, and the agent cannot edit the checks |
| 26 | dunnit 0.3.0 — https://pypi.org/project/dunnit/ | 2026-07-28 | Palash Thakur | web | the agent's claimed completion plus its diff | "Never trust the transcript. Every claim is re-verified by execution." The diff is scanned for deleted tests, skip markers, `.only`, removed assertions; changed code is scanned for stubs, `TODO`, `# noqa`, `@ts-ignore` | JSON verdict with pass/fail/warn per check, evidence, fix hints, diff base | none stated | CLI / hook | the transcript is ignored | Re-execution plus diff rules against gaming the tests |
| 27 | The Verification Step Your Agent Pretended to Perform — https://tianpan.co/blog/2026-06-02-the-verification-step-your-agent-pretended-to-perform | 2026-06-02 | Tian Pan | web | agent verification claims | "The verification has to belong to the substrate the model can't speak through": tool calls logged by the orchestrator, deterministic processes, schema fields filled by code. Test it with "should-fail-subtly" cases | harness-recorded results | n/a | orchestrator | the model cannot author the result | Evidence must come from the harness, not from the agent's narration |

### Benchmarks and evaluation harnesses

| # | Title / URL | Date | Author / vendor | Route | Subj | Mech | Evid | Iso | Who | Withheld | Rel |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 28 | SWE-Bench Pro V2 — https://labs.scale.com/blog/swe-bench-pro-v2 | not on page; 2026-09-22 *(ChatGPT)* | Scale Labs with Reflection | chatgpt-confirmed | agent diffs | "The grader no longer runs in the sandbox the agent just used. Every agent's diff is captured and re-graded on a pristine image, and both grades are published." The re-grade caught a forged Go module checksum and edits inside the module cache. Two-sided task gate: "every task's reference patch passes and an empty patch fails". The protocol is network-locked | two grades per run | network-locked agent phase; pristine re-grade image | benchmark harness | hidden tests | The two-sided gate is a check that must fail on the unfixed tree. Re-grading happens outside the agent's workspace |
| 29 | Harbor-Index — https://www.tbench.ai/news/harbor-index | not on page; 2026-06-29 *(ChatGPT)* | Terminal-Bench / Harbor | chatgpt-confirmed | the verifiers themselves | "The audit grades the verifier, not the agent: a judge model runs in a fresh copy of each task's own sandbox, reads the trajectory, the verifier output, the tests, and the reference solution, and labels each rollout a true or false pass/fail, with every claim cited to a specific step or file". Result: 9 of 1,414 rollouts gamed the verifier, plus 39 infrastructure false negatives. Two auditors agreed 89% (κ 0.75). 14 human reviewers then re-audited | cited verdicts | fresh sandbox copy | judge agent plus humans | n/a | Checks the checker, with citations to files and steps |
| 30 | SWE Atlas – Test Writing — https://labs.scale.com/leaderboard/sweatlas-tw | 2026-07-28 | Scale Labs | chatgpt-confirmed | tests written by agents | Three gates: an LLM-judge manifest check; "All tests listed in the manifest pass and all tests must fail after mutation" of the relevant code; an LLM judge marks all must-have rubric items | test output on the baseline and on the mutant; rubric binaries | harness run script | harness plus LLM judge | not stated | A test counts only if it discriminates, i.e. fails on the broken tree |

### Also confirmed (fetched and checked, not tabled to keep the table under 30)

- **Web route**
  - Simon Willison, red/green TDD (simonwillison.net/guides/agentic-engineering-patterns/red-green-tdd/, undated): "confirm that the tests fail before implementing".
  - Daniel Vaughan, Codex Security CLI (codex.danielvaughan.com, 2026-07-29, updated 2026-10-04): describes a `--fail-on-severity high` exit-1 CI gate and SARIF/JSON output. This is an independent writeup and I did not verify it against OpenAI docs.
  - Agent Patterns, mutation-testing gate (agentpatterns.ai/verification/mutation-testing-quality-gate/): too slow per-PR on medium codebases.
  - Blake Crosley on Carlini's Linux NFS / Firefox work (blakecrosley.com, 2026-04-05): ASAN in Docker; quotes "so many bugs in the Linux kernel that I can't report because I haven't validated them yet".
  - Claude Code Security launch (anthropic.com/news/claude-code-security, 2026-02-20).
  - CodeRabbit agentic validation "tools in jail" (dev.to, 2025-12-02).
  - "The Verification Horizon" (arXiv 2606.26300, 2026-06-24).
  - Codex cloud internet access docs (learn.chatgpt.com/docs/cloud/internet-access): agent phase offline by default; GET/HEAD/OPTIONS-only option.
  - Copilot coding agent docs.
  - Claude Architect harness-integrity post (2026-06-07).
  - dev.to egress probe: `egress_probe.sh` exit 0 as a CI invariant. The page shows 2024-08-05, so it is outside the window.
- **ChatGPT route**
  - Escape AI pentesting: verified exploits re-run as DAST regression on every build.
  - ProjectDiscovery Neo (2026-03-20): deploys the app and builds working exploits.
  - Cursor Security Review: severity, attack path and fix; dismiss with a reason. No execution oracle stated.
  - Copilot CLI `/security-review` (2026-06-10): severity and confidence scores only.
  - Anthropic, improving alignment & security practices: an eval-sandbox escape led to a real-time escape classifier and sandbox-seal verification. No date on page; 2026-08-31 *(ChatGPT)*.
  - Sandboxing and runtime:
    - Cloudflare Sandbox Claude Code guide: success is read from the `is_error` result event because "Claude Code exits successfully even when a model request fails".
    - Docker Cloud Sandboxes (2026-09-24): microVM per task; secrets proxy-injected.
    - GitHub Copilot app local sandboxing (2026-09-23): fails closed if the OS cannot enforce the policy.
    - AWS Lambda MicroVMs (2026-06-22).
    - Mesh Intelligence worktrees post (Petar Djukic, Jul 2026).
    - OpenAI Codex remote blog.
  - Benchmarks:
    - DeepSWE (arXiv 2607.07946): a judge disagrees with the hand-written verifiers 1.4% of the time vs 32.4% with SWE-Bench Pro's inherited tests.
    - SWE Refactor Bench (arXiv 2608.23564): six agent verifiers generate counterexample tests.
    - Senior SWE-Bench refresh (judge panel, pass@3 / pass^3) and its how-it-works page (validation agent writes tests from an expert spec).
    - Terminal-Bench 4.0: a verifier change means regrade, an env change means rerun.
    - Scale Agentic Rubrics (2026-03-11): execution-free.
  - Verifier and judge research:
    - RuVerBench (arXiv 2606.29920).
    - Microsoft Universal Verifier for computer-use agents (2026-04-21).
    - Coding Agents as Test-Suite Auditors (arXiv 2608.01715): certifies failing inputs with independent solutions, brute force and validators.
    - REDAgentBench (arXiv 2608.10669): verdicts from service receipts and final-state diffs.
    - Multi-agent debate study (arXiv 2609.08016): "debate brings no measurable quality gain".
    - MAS-ProVe (ICML 2026).
    - The Confident Liar (ACL SRW 2026).
    - ProofAgent Harness (arXiv 2605.24134).
    - Black-box red teaming of agentic AI (arXiv 2609.09647).

## PATTERNS

1. **An executable check is the stop condition, and the agent loops on it.** A Stop hook exits 2, CI wakes the agent, and the agent re-runs until the check is green. Sources: #1, #4, #11, #14, #17, #19, #25, #26.
2. **Evidence must discriminate: it fails on the bad tree and passes on the good one.** Forms seen: fail-before / pass-after regression tests (#9, Willison), "reference patch passes and an empty patch fails" (#28), "must fail after mutation" (#30), the T0–T3 patch ladder (#21), and mutation testing (Agent Patterns).
3. **Someone other than the author re-runs the check, in a fresh environment.** Examples: re-grade on a pristine image (#28), fresh-container grader with 3/3 reproduction (#21), "runs for someone who didn't write it" (#24), independent VM plus two more researchers (#6), humans replicating PoCs (#18), "every claim is re-verified by execution" (#26), and an auditor in a fresh sandbox copy (#29).
4. **Generator and verifier are separate roles, with context deliberately withheld.** The reviewer sees the diff but not the reasoning (#1). The auditor is not told pass/fail (#16). Validators are separate, high-temperature agents (#18). Evaluator agents are tuned against leniency (#5). Black-box attackers get no source and no credentials (#20). Research cautions that debate alone gives no measurable quality gain (arXiv 2609.08016).
5. **In mainstream PR review, "verified" means model re-analysis, not execution.** Findings are prose with a location, severity and confidence: #2, #3, #8, #15, #23, Cursor Security Review, Copilot CLI `/security-review`. Reviewers that can execute (#12, #22) still publish comments, sometimes with artefacts attached.
6. **Harness integrity is defended against an agent that games the check.**
   - Strip `.git` and the network (#16).
   - Lock the check config against agent edits (#25).
   - Apply diff rules for deleted or skipped tests (#26).
   - Re-grade outside the agent's sandbox, which caught forged checksums (#28).
   - Have the harness, not the model, write the verification result (#27).
7. **Isolation is layered.**
   - The bottom layer is a sandbox, microVM or VM with default-deny egress, an allowlist, and credentials kept outside: #7, #12, #14, #21, Codex cloud docs, Docker, Cloudflare, the GitHub app sandbox.
   - Worktrees appear only as checkout separation (#11, #17, the Mesh post), not as a security boundary.
8. **Findings carry a schema, a disposition and a commit scope.**
   - Schemas: Claude Security's fixed fields (#3); EF's Target / Invariant / Mechanism / Success / Reproducer / Dedup (#24).
   - Dispositions and scope: Copilot approval dismissed on a new commit, plus Addressed / Won't fix / Incorrect (#13); dismiss-with-reason in Cursor; learned rules built from dismissals (#15).
9. **The verifier is itself verified.** Examples: auditing verifiers (#29), reading transcripts (#4), humans auditing the AI grader (#18), testing review rules with violation / counterexample fixtures (#8), and judge panels with human calibration (Senior SWE-Bench, RuVerBench, Microsoft).
10. **Triage, not discovery, is the bottleneck.** Agents find candidates cheaply, and turning them into reproduced findings is the cost: #24, Carlini (via Crosley), #18, ProjectDiscovery.

## GAPS (what practitioners say they cannot do yet)

- **A green oracle can still be wrong.** Tests encode a contract that may be the wrong one. DeepSWE measured inherited SWE-Bench Pro tests disagreeing with a judge 32.4% of the time. The Verification Horizon paper: "no fixed reward function can remain effective as policy capability continues to grow".
- **"Validated" is undefined across vendors.**
  - Claude Security's "reproduction steps" are not shown to have been executed.
  - Codex Security validates "where practical" and adds tests "when feasible".
  - Cursor's "exploitable bugs" have no stated execution oracle.
  - The observation is ChatGPT's (q4); I confirmed it on each page.
- **Agents are weak exactly where reproducers are hard.** That means reachability, severity, and "bugs that span a sequence of valid steps, where each step is valid and only the order is wrong" (#24).
- **Validation costs more than discovery.** Carlini has unvalidated kernel bugs he cannot report. Mandiant still has humans replicate PoCs.
- **Independent reviewers are only partly independent.**
  - Debate gives no measurable gain, and process verification shows high variance (MAS-ProVe).
  - Frontier judges still show "substantial noise" (RuVerBench).
  - Evaluator agents start out lenient (#5).
  - Reviewers asked to find gaps find some even in sound work (#1).
- **No portable finding or completion record exists.** *(ChatGPT, q1 and q4.)* There is no cross-vendor bundle that pins revision, environment image, setup, trigger, expected observation and verifier result.
- **There is no attestation that a sandbox was sealed for a run.**
  - Anthropic paused evals after escapes and added seal verification (Anthropic alignment & security post).
  - Copilot's firewall does not cover self-hosted runners (#12).
  - An allowlisted domain can still exfiltrate (#7).
- **Mutation testing is too slow as a per-PR gate on medium codebases** (Agent Patterns).
- **Runtime network locks do not cure training-set contamination** (#28).
- **An empty review is not a proof of correctness.** *(ChatGPT, q1.)* This is consistent with every model-review source above.

## SEARCHES

### Web searches (my own tool; 32 queries)

1. OpenAI Codex code review automatic PR review 2026
2. Claude Code hooks verification Stop hook tests 2026
3. GitHub Copilot code review agentic tool calling CodeQL 2026
4. Cursor Bugbot how it works 2026
5. Google DeepMind CodeMender patch validation agent 2026
6. OpenAI Aardvark Codex Security sandbox validate exploit findings
7. Anthropic Claude Code security review verification step false positive filtering
8. Anthropic engineering demystifying evals for AI agents graders
9. Google Jules critic agent code review before submit
10. XBOW validators exploit verification false positives AI pentest
11. OpenAI Codex Security research preview validation sandbox proof of concept March 2026
12. Gemini Code Assist GitHub code review agent 2026 announcement
13. cursor.com blog bugbot learned rules resolution rate 2026
14. OpenAI evals graders agent trace grading platform docs 2026
15. Anthropic "Code Review" Claude Code multi-agent PR review verify findings launch 2026
16. searls prove_it Claude Code hooks enforce tests
17. Simon Willison agentic engineering "red/green TDD" coding agents prove it works 2026
18. ZeroPath OR Semgrep AI SAST finding validation reproduction 2026 blog
19. coding agent sandbox network egress policy devcontainer verification 2026 blog
20. openai.com "Codex Security" validation pressure-tests findings sandboxed environment
21. Greptile OR CodeRabbit OR Graphite AI code review sandbox runs tests verify bug 2026
22. Claude Code best practices "give Claude a way to verify its work"
23. independent verifier agent fresh context coding agent "reward hacking" tests deleted 2026 blog
24. developers.openai.com codex code review "review guidelines" AGENTS.md P0 P1
25. Anthropic May 2026 sandboxing egress controls prompt injection Claude Code "filesystem boundaries"
26. Codex cloud environment agent internet access off by default setup script docs
27. Trail of Bits 2026 blog AI agent findings triage reproducible PoC verification
28. Copilot coding agent firewall allowlist docs customize
29. mutation testing AI-generated tests coding agent verify test quality 2026 blog
30. red.anthropic.com Claude found vulnerabilities Firefox ASAN validation 2026
31. coderabbit.ai blog sandbox agentic code review verification scripts 2026
32. OpenAI "Harness engineering" Codex agent-first world (used only to show the post exists, because openai.com returned 403)

**Web-route sources kept: about 30 distinct pages** (19 table rows draw on the web route, alone or alongside ChatGPT; 11 more are in "also confirmed").

**Web-route candidates fetched and dropped or not used:**
- xbow.com 200-zero-days blog: 404.
- knightli.com hooks post: 404.
- XBOW whitepaper: no body text.
- Dark Reading XBOW article: 403.
- OpenAI trace-grading page: too thin, no decision rule.
- CodeRabbit blog URL: returned the index page, not the article.
- Not fetched, because the results were secondary or off-topic: CodeMender (2025), Gemini Code Assist (sunset news only), ZeroPath.

### ChatGPT route

The ChatGPT desktop app was reached through the chatgpt-app skill, using `ask.py up`, then five `--new --timeout 900 --meta /tmp/meta-N.json` runs, then `ask.py down` (which stopped port 9337).

- Each run reported model "最新" at effort max. None were temporary, so all five conversations remain in the owner's ChatGPT history (conversation ids are in /tmp/meta-1..5.json).
- Every prompt asked for ONE JSON object `{sources:[{title,url,date,mechanism,evidence_shape}],patterns,gaps}`, preferring 2026 sources from July to October, with 8–12 sources each.
- Replies 1 and 4 were **not valid JSON**: they contained unescaped inner quotes and citation artefacts. I recovered their source objects one by one, read their patterns and gaps as raw text, and discarded nothing else on that account.

| Run | Sub-question (prompt text, abbreviated) | URLs given | Confirmed | Dropped (reason) |
|---|---|---|---|---|
| q1 | How teams and vendors (Codex, Claude Code, Copilot review, Cursor Bugbot, Google) verify PRs written by coding agents in 2026 | 12 | 10 | 2: openai.com/index/harness-engineering (403; claims checked instead via InfoQ, web route), openai.com/index/datadog (403) |
| q2 | How agent eval frameworks and benchmarks decide pass/fail for coding-agent runs (hidden tests, re-execution, judges, trace and rubric graders) | 12 | 10 | 2: openai.com/index/separating-signal-from-noise-coding-evaluations (403); arXiv 2602.09447 SWE-AGI (page did not show the claimed private-test workflow) |
| q3 | Sandboxing and isolation practice for running or verifying coding agents (containers, microVMs, worktrees, egress, secrets) | 11 | 9 | 2: openai.com/index/building-codex-windows-sandbox (403); openai.com/index/harness-engineering (403, repeat) |
| q4 | What a reproducible finding looks like in AI code review and agentic security tooling, and which tools require one | 12 | 12 | 0 (Semgrep date corrected from 07-20 to 09-24 on page) |
| q5 | Adversarial and multi-agent review setups (red-team agents, verifiers with withheld context, refutation passes, judge panels) | 12 | 8 | 4: SSRN 7515259 (403), SSRN 6965679 (403), pypi adversarial-debate 0.2.2 (page did not load), Springer s10844-026-01086-z (auth redirect) |
| **Total** | | **59** (includes repeats) | **49** | **10** |

The five full prompts each ended with the same instruction block: *"Reply with ONE JSON object only, with fields {"sources":[{"title","url","date","mechanism","evidence_shape"}],"patterns":[...],"gaps":[...]}. Use only real, resolvable URLs published in 2026 where possible (prefer July-October 2026); give the publication date for each; mechanism = how pass/fail is decided (re-execution, tests, judge model, rules, human gate); evidence_shape = what a finding looks like (failing test, command, trace, or prose/score). Aim for 8-12 sources."* Their opening sub-questions were:

1. "how do engineering teams and vendors (OpenAI Codex, Anthropic Claude Code, GitHub Copilot code review, Cursor Bugbot, Google) verify pull requests written by AI coding agents in 2026?"
2. "how do AI agent evaluation frameworks and benchmarks decide pass/fail for coding-agent runs in 2026 (e.g. hidden tests, re-execution, LLM-as-judge, trace graders, rubric graders)?"
3. "what sandboxing and isolation practice do practitioners use in 2026 when running or verifying coding agents (containers, microVMs, git worktrees, network egress policy, secrets withholding)?"
4. "in AI code review and agentic security review tooling in 2026, what does a reproducible finding look like (proof-of-concept, failing test, reproduction command, exploit validation in a sandbox), and which tools require one before reporting?"
5. "what adversarial or multi-agent review setups do practitioners use in 2026 to verify AI agent output (red-team agents, independent verifier agents with withheld context, refutation passes, judge panels)?"

**Confirmation method:**
- Pages were fetched with WebFetch, or with curl plus keyword extraction where WebFetch was blocked.
- A URL was kept only if it returned the page and the page contained the specific claim ChatGPT made.
- Dates ChatGPT gave that the page does not show are marked *(ChatGPT)* in the table.
- Partial mismatches are noted where they occur:
  - In SWE Atlas, the "manifest check" is itself an LLM judge.
  - In Mandiant, the date is 08-19, not 08-18.
