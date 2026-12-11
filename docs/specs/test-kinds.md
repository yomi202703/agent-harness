# test-kinds

## Aim

agent-harness holds, as its standard for every repository it works in, a
settled answer for each kind of check to three questions: when it runs
(while working, at completion, or on a schedule), where it runs, and whether
its failure stops a landing or only reports. The kinds are those of the
owner's brainstorm and table (Scope, The owner's words). What one project
runs of its own, and its hosted CI, are not this Spec's (Non-goals).

## Scope

The owner's words:

- 2026-12-11, a rough brainstorm (「雑ブレスト」), kept verbatim in
  `_dev/explore/static-verify-material/brainstorm.md`: type checking, linting
  and regression testing are added by static checks and re-runs of the
  existing PBT and E2E, not by a separate verification system; a fast check
  while working and a full check at completion, run one after another; a
  reproduction test kept for each bug found; agents kept from disabling or
  weakening checks by required checks and review, not by prompts alone. Its
  examples are TypeScript tools, and it says the tools follow the stack.
- 2026-12-11: 「Text Snapshot Testing、ARIA Snapshotについても考えたい」
- 2026-12-11, of a table naming text snapshots, ARIA snapshots, visual
  regression testing, architecture testing, mutation testing, differential
  testing and regression test selection, each with its use against an AI's
  unrequested change: 「ここら辺についても考えておきたいかも」
- 2026-12-11: 「テスト系idea一気にやるか」, all of the above in one
  investigation (idea row t-ah-b236f31db6074e83759f777cb427862f).
- 2026-12-11, asked whether checks running at once slow the machine or its
  lanes: 「困っていると感じています。一時負荷が50~60くらいに言って.」 (load
  average reaching 50 to 60 at times).
- 2026-12-11: 「e2eを結構回していることがあってそれが原因に直接繋がっています」
  (E2E runs are often going, and they lead directly to the load).
- 2026-12-11, asked whether the farm should wait for hosted CI where a
  repository has one: 「結局はテストの種類によるんじゃないのかい？」 (it depends
  on the kind of test); then, to settling for each kind when, where and
  whether it stops a landing as this Spec's frame: 「はいいいんじゃないでしょうか」.
- 2026-12-11, of text snapshots, after M19: 「いや、弱めて良いと思うんですよね。人間が知らん文言が出来上がる、ってのを気付けさえすればいいから.
  でやるとすれば,多分どこかに見えるserverみたいなのを用意するべきなんだろうなぁって.」
  (a weaker check will do: it is enough that a person notices wording they
  do not know has come into being, likely through a server showing it
  somewhere).
- 2026-12-11, correcting the reading that text snapshots were out of this
  Spec: 「いやそうじゃなくてだな。tdfとかについて考える必要はないという意味です。textsnapとariasnapはどちらも標準として持っておきたい。」
  (TDF and the like need no thought here; text snapshots and ARIA snapshots
  are both to be held as standard).
- 2026-12-11, asked whether text snapshots cover only a screen's wording or
  all text a person reads: 「いや全部か.確かにskillmdとか勝手に書き換えんなカスと思ったことはある」
  (all of it; the owner has been angered by a SKILL.md rewritten unasked).
- 2026-12-11, told that a program's text is in git only as parts (a string
  with holes filled when it runs, joined with text written at run time, the
  whole kept nowhere tracked, as `ROLE` in `scripts/investigate.py` and the
  start brief it is joined into under the ignored `_dev/explore/`):
  「なるほど.でもそれぞれを分けてみたらよくない」, then, asked whether that
  meant seeing the parts as they are in git rather than keeping the assembled
  text: 「1です」. A text snapshot here is the change to the parts, not a kept
  copy of assembled output.
- 2026-12-11, asked whether a change to agent-directing text (`SKILL.md`,
  `CLAUDE.md`) the Spec did not name should stop a landing or only be shown:
  「1」, only shown, like all other text.
- 2026-12-11, asked where the owner looks at agents' results: 「あそういうことか。ずっとherdrでみているよ。お知らせとかは全く知らないわこの仕組みいらないわ。　やるとしたら本当にそれ専用の画面を用意するとかかもしれないな。cfnとか使って雑デプロイしてもいいんだったらするけど、怪しいな」
  (always in herdr; the chat page's notices are unknown to the owner and not
  wanted; if done, likely a screen of its own; a quick deploy with
  CloudFormation is possible but doubtful).
- 2026-12-11, offered a herdr tab as the screen: 「herdrに依存したら他のheadlessの使っている人見えないべ」
  (a herdr tab hides it from people running the harness headless).
- 2026-12-11: 「agentharnessの話か、tdfとか案件の話か少し混じってるので話が混合している気もしますね.これ画面は後回ししようか.今別のheadlessのを作っていてそれにその画面を使うでいいんじゃないのでしょうか。これはagentharnessを利用している人限定だが、私はこれを使う、ないひとはまあ今後作るbitbucketpipelineを活用するとかで良さそうです」
  (agent-harness and the projects were getting mixed; the screen waits, and
  will be a screen of the headless app the owner is building, for people who
  use agent-harness; others may use a Bitbucket pipeline built later).
- 2026-12-11, asked whether listing the changed text as an error should stop
  the landing (nearly every lane, M23) or reach people without stopping, in
  the landing's report: 「一覧にしてerror文言として返す、みたいなのは？」, then 「2」.
- 2026-12-11, to ARIA snapshots taken at completion with the browser tests
  and listed in the landing's report without stopping it: 「ok」.
- 2026-12-11, offered visual regression testing as a non-goal: 「vrtめちゃくちゃ便利だなこれ。なんならuiにおいてtextsnapshotもいらないもん。」
  (very useful; on a UI it makes text snapshots unneeded).
- 2026-12-11, after M25, asked whether visual regression testing stops a
  landing or only reports: 「あー。これなくていいかもね。 だってたとえばuserがvrtしてdiff見せて、とか雑にお願いする時に言えばいいだけだもん」
  (not needed as a standard: a person who wants one asks an agent for it).
- 2026-12-11, to design rules checked each by a check of its own, at
  completion, stopping the landing (M26): 「ok」.
- 2026-12-11, of mutation testing: 「mutationtestingって本当に必要な時だけやりたい、みたいな感じかなぁ。　これ、verificationに追記で書いておくべき、かもね。たとえば業務系の失敗が許されないものとか」
  (only when truly needed; perhaps written into Verification, for work such
  as business logic where a failure is not tolerated).
- 2026-12-11, to the template line for mutation testing below
  (The finished behaviour): 「ok」.
- 2026-12-11, of differential testing, told what it compares (a program's
  outputs for the same inputs before and after the work) and what blocks
  comparing everything: 「え？これができるなら全部比較できるじゃん。」, then
  「じゃあこれなくてもよくね？別ので見れそうだわ」 (not needed; other checks
  will show it).
- 2026-12-11, to no standing regression test selection, the agent choosing
  the tests while working and every test running at completion: 「ok」.
- 2026-12-11, to listing removed or changed assertions and added skips in the
  landing's report without stopping it (M29): 「ok」.
- 2026-12-11, told that no kept test uses Hypothesis (M7): 「pbt自体は頻繁にやってるけど使い捨てだ」
  (property tests are run often, and thrown away).
- 2026-12-11, told that a failing input a disposable property test finds is
  already kept as a reproduction test under `EVIDENCE.jsonl`'s `finding`
  ground (M8): 「だから既存のverificationの状態で良いように見えますよね」 (the
  existing Verification is enough).
- 2026-12-11, asked whether the text listed in a landing's report leaves out
  the lane's own Spec and the machine-written records: 「あ。docs/はどうでもいいわ」
  (nothing under `docs/` matters there).
- 2026-12-11, to ARIA snapshot files being reported here while each project
  with a screen adds the tests that write them, and to the gate's steps
  running one after another, a failure stopping those after it: 「ok」.
- 2026-12-11, shown the bare check's five findings (the gate's two paths,
  the PR body's size, f-string text, Ruff's exclusions and its version):
  「ok」 to each fix as proposed.

What is there today:

Measured on 2026-12-11 on agent-harness main at 1a99df004 unless a line says
otherwise.

- M1: every repository the farm works in holds `.agent-harness-check`, and
  `run_common_check` in `harness/farm/integrate.py` runs its one command
  before landing. For a repository whose `.agent-harness.json` names the
  service `local`, `_publish_ready` runs it through `check_merge_candidate`
  on a detached worktree of the lane merged with main; for a hosted one
  (agent-harness names `github`) it runs in `record_commit`, on the lane's
  head with the lane's records commit on top, not merged with main. In agent-harness,
  kotodane, jev-radar, newsdesk, lab_msad_damage and ivy that command is
  pytest over `tests` alone; TDF and MSprimary run their own text checks
  before pytest. `scripts/setup_repo.py` writes the pytest line into a new
  repository.
- M2: no harness-managed repository is written in TypeScript. Tracked
  TypeScript in agent-harness is the vendored
  `skills/xlsx-router/converter` (342 files), which carries its own
  `lint` (ESLint), `typecheck` (`tsc --noEmit`) and Vitest scripts that no
  harness check runs.
- M3: agent-harness's `scripts/check.py` (the route) runs 13 governance
  checks, pytest per test file, `check_test_evidence.py` and the skill test
  suites, on a thread pool of `min(8, cpu_count)` at once. The farm's gate
  (M1) runs none of the route except pytest over `tests`.
- M4: no linter and no type checker runs in any check. Ruff 0.15.11 and
  Pyright 1.1.408 are installed on this machine; neither is in
  `harness/requirements.txt`. Ruff's versioning policy uses minor releases
  for breaking changes, a stable rule's behaviour among them (bare check,
  2026-12-11).
- M5: `ruff check --isolated` with its default rules over tracked Python
  outside `_dev/` and the converter reports 295 findings: E402 188, F811 54,
  F401 23, E741 12, E731 9, F541 5, E401 2, F841 2. The F811 findings read
  pytest fixture parameters as redefinitions. Ruff's undefined-name and
  syntax-class rules (F821, F822, F823, F632, F701, F702, F704, F706, F707)
  report none.
- M6: `pyright` in its default mode over `scripts`, `harness` and `tests`,
  given the interpreter of `harness/requirements.txt`, reports 1263 errors in
  212 files in 11.7 s: reportArgumentType 317, reportMissingImports 203,
  reportOptionalMemberAccess 180, reportCallIssue 151, reportIndexIssue 139,
  reportOptionalSubscript 104, reportAttributeAccessIssue 88, others 83.
  148 of the 229 tracked Python files outside `_dev/` and the converter
  extend `sys.path` or load a module from a file path, which neither Pyright
  nor an import-graph tool follows.
- M7: `hypothesis` is pinned in `harness/requirements.txt`, and no kept test
  imports it; the only `@given` tests are under
  `skills/xlsx-router/_dev/archive/`. The Spec template
  (`scripts/investigation-spec.md`) asks every Spec for an end-to-end test
  and, where one can be stated, a property test.
- M8: a reproduction test per bug exists as a rule with an enforcer:
  `tests/EVIDENCE.jsonl` (304 lines) names each test added since its base
  with its ground (`finding` or `contract`) and its red and green runs, and
  `tests/DELETED.jsonl` (410 lines) records each removed test;
  `scripts/check_test_evidence.py` rejects an added test with no line. It
  runs on the route (M3), not in the farm's gate.
- M9: a lane contract's `forbidden_paths` holds `contracts/**` and
  `registry.toml`; `.agent-harness-check`, test files and the evidence files
  are not forbidden, and a lane owns the test files its Spec names. The
  GitHub repository has no branch protection, no ruleset and no Actions
  workflow of its own.
- M9a: hosted CI, by repository. TDF (Bitbucket `concierge_tarou/lab_tdf_agent`)
  and MSprimary (Bitbucket `concierge_tarou/lab_primarylife`), whose remote is
  named `bitbucket`, track `bitbucket-pipelines.yml`, which on every push and
  every pull request installs Playwright's Chromium and runs the same text
  checks and pytest as their `.agent-harness-check`, tests needing gitignored
  data, secrets or AWS skipping with a reason. jev-radar (GitHub, public)
  tracks one workflow, `.github/workflows/radar.yml`. agent-harness (public),
  kotodane, newsdesk and ivy (private) have no workflow. Landing does not wait
  for a hosted run: `harness/farm/integrate.py` runs the gate on this machine,
  posts its own `farm/acceptance` status as success on GitHub or Bitbucket,
  and merges; it reads no pipeline or workflow result.
- M10: the only web page in agent-harness is the chat page
  (`harness/page/static/`, four files). Playwright is not in
  `harness/requirements.txt`.
- M11: the farm's gate command (M1) of agent-harness, run on the main
  checkout on a machine of 10 CPUs, took 460 s wall clock (258 s user, 147 s
  system): 401 passed, 2 skipped (live model calls), 1 failed. The failure,
  `tests/test_review_rethink.py::test_the_review_and_its_commands_are_gone`,
  finds `harness/barecheck/`, which in that checkout is an ignored directory
  of `__pycache__` files only and is absent from a fresh worktree. Log:
  `_dev/explore/test-kinds/measure/gate-20261211.txt`.
- M12: nothing in agent-harness records the machine's load over time, and
  nothing limits how many checks run at once across lanes: each lane's gate
  and each route run starts when its lane reaches it. `docs/specs/hand-steps.md`
  notes one test file taking 12 to 25 s with other farm lanes running and 5 to
  6 s at load average 8 to 14. Load average at 14:23 on 2026-12-11 was 13.90.
- M13: at 14:25 on 2026-12-11, two runs outside any farm gate held the
  machine. An agent session's own `mutate.py`, in its scratchpad, ran TDF's
  `structured/verify/tests` once per mutant on a thread pool of six (its
  default `WORKERS`), each pytest driving Playwright's headless Chromium, 17
  Chromium processes in all. A `todo_v3.py acceptance` run had been running
  investigate-main-skill's pytest gate for 38 minutes. Six repositories other
  than agent-harness track files that use Playwright: TDF, MSprimary,
  jev-radar, investigate-main-skill, investigate-native-window and xlsx-jsf.
- M14: `ruff check --isolated` over each repository's tracked Python outside
  `_dev/` and the vendored converter, with its default rules and with only
  F821, F822, F823, F632, F701, F702, F704, F706 and F707: agent-harness 295
  and 0 (229 files), investigate-main-skill 296 and 0 (232), TDF 340 and 0
  (193), MSprimary 106 and 2 (112), ivy 262 and 0 (68), jev-radar 7 and 0
  (39). kotodane and newsdesk track no Python. MSprimary's two are F821 in
  `scripts/vulture_whitelist.py`, a file of names Vulture is told to treat as
  used.
- M15: how one public author of agent tooling runs these checks, read with
  `gh api` on 2026-12-11 at the owner's request (GitHub user kunchenguid;
  repositories no-mistakes, gnhf, axi, firstmate, treehouse, gh-axi,
  chrome-devtools-axi, runner-up, lavish-axi, backpass, pi-launcher).
  - Lint and types are the language's stock tools with stock rules: the
    TypeScript repositories run ESLint's and typescript-eslint's recommended
    sets with no rule of their own, Prettier's check and `tsc --noEmit`; the
    Go repositories run `gofmt` and `go vet`. The Python repository
    pi-launcher runs neither a linter nor a type checker.
  - The whole suite runs on hosted CI, on Linux, macOS and Windows. Locally,
    each change passes the author's no-mistakes gate (a git remote that runs
    review, test, document and lint in a disposable worktree before pushing).
    no-mistakes' own `.no-mistakes.yaml` keeps its local test step "targeted
    validation of the requested intent ... never a repository-wide regression
    suite", with the full `go test -race ./...` left to CI, and keeps lint "a
    deterministic gate".
  - Every repository has a workflow that fails a PR not raised through
    no-mistakes, its check taken from the no-mistakes repository "Pinned to
    an immutable commit, never @main: main is editable by the very pull
    request this gate is judging", and one that fails a PR hand-editing
    generated files. no-mistakes' AGENTS.md says the test step's rules must
    not be weakened and that an override is recorded, never a silent pass.
  - The `main` rules of gnhf, no-mistakes and axi forbid deletion and
    force-push and require a PR and linear history; they list no required
    status check.
- M16: 49 of the 52 `tests/test_*.py` files of agent-harness call
  `subprocess.run` or `subprocess.Popen`, use `git_fixtures` or take
  `tmp_path`. None of the 429 records in `docs/lanes/closed/` says the
  farm's gate failed; `run_common_check` (M1) raises on a failure and writes
  no record of it, so how often the gate has stopped a landing is not
  known.
- M17: tracked test files that drive a browser through Playwright, outside
  `_dev/`: TDF 11 of 76, all under `structured/verify/tests/`; MSprimary 2 of
  36; agent-harness and jev-radar none. Of TDF's 11, one skips off macOS,
  one skips where the local read-only structured database is not linked and
  one where the current run or that database is absent; the rest have no
  condition that skips them on Bitbucket's runner (M9a).
- M18: TDF's and MSprimary's Bitbucket workspace is on the Free plan, and its
  build minutes already run short (owner, 2026-12-11: 「freee planだね。
  それはまあ困っている」). Atlassian's pricing gives the Free plan 50 build
  minutes a month and sells more at 10 USD per 1000; builds on a self-hosted
  runner do not count against them. Both repositories' pipelines run their
  step under `default` (every push to every branch) and again under
  `pull-requests` (every pull request).
- M19: text snapshots of screens exist in both repositories that have
  screens. TDF's `structured/verify/screen_text_gate.py` renders its bake,
  compares the screen's fixed texts with `structured/screen_texts.jsonl`, and
  makes each text added or removed one row a person answers on a terminal,
  one at a time, with no command answering several; an unanswered row stops
  its `.agent-harness-check` and its pipeline. MSprimary's
  `scripts/check_screen_strings.py` fails on a screen string that
  `scripts/screen_strings.jsonl` does not hold or marks rejected, and
  approval there is by hand. agent-harness has no such check; the nearest is
  `scripts/render_harness.py --check`, which fails when the generated
  `harness/generated/AGENTS.md` differs from what it renders. TDF's
  `structured/screen_text_escalations.jsonl` holds 6 rows, the latest
  answered by a member of the repository's team other than the owner, and
  its gate quotes the owner on 2026-11-11: 「まとめて一気に承認することを禁止にしましょう。」
- M20: a page the owner already looks at exists. The chat page
  (`harness/page/`, served on 127.0.0.1 by a process the Supervisor keeps
  running) shows the Supervisor's notices, among them the lines of
  `owner-notices.jsonl` (`harness/supervisor/page_view.py`), and keeps which
  ones the owner has read in `read.json`. It listens on 127.0.0.1 alone, so
  only this machine reaches it.
  The notices are the top of the page's side bar (`<section id="notices">`
  in `harness/page/static/index.html`), with no heading, showing a button
  only for a pending request to the owner or an agent host's notice and
  nothing otherwise. `outputs/page/read.json` does not exist on 2026-12-11,
  so no notice has been opened there; the owner, asked, did not know the
  notices were there (「俺そのチャットページのお知らせ欄何か知らないんだけど」).
- M22: `docs/specs/leave-herdr.md` moves the harness off herdr: every agent
  runs headless on the Supervisor's side and the owner talks to them in the
  chat page the Supervisor's side serves on this machine; the page is a
  projection of the Supervisor and holds nothing of an agent.
- M23: of the 97 lane merges on agent-harness's main since 2026-11-11, 96
  changed a Markdown or text file and 45 changed a `SKILL.md`, `AGENTS.md`,
  `harness/global/CLAUDE.md` or a file under `harness/global/reference/`. A
  lane's PR body is written by `pr_body` in `harness/farm/integrate.py`, in
  three sections: What, Check and Left out.
- M24: Playwright's screenshot comparison (`toHaveScreenshot`) belongs to its
  JavaScript test runner; Python's `pytest-playwright` gives the browser and
  page fixtures and a screenshot, not a comparison. Third-party pytest
  plugins compare screenshots with a kept baseline
  (`pytest-playwright-visual-snapshot`, `pytest-playwright-visual`, the
  latter on pixelmatch-py); neither is installed here.
- M25: on 2026-12-11 on this machine, `_dev/explore/test-kinds/measure/vrt_probe.py`
  launched Playwright's Chromium in 0.67 s, opened the chat page's static
  `index.html` from a file at 1280 by 800, took five full-page screenshots
  at 38 ms each on average (15 KB PNG each) and compared two with Pillow in
  3.9 ms. A screen with more on it makes a larger image and a slower
  screenshot; this page is nearly empty without its server.
- M26: agent-harness already tests some design rules by reading its own
  code. `scripts/check_skill_policy.py` (`boundary_findings`) parses six
  scripts and fails when a duty sits outside the one place that owns it, such
  as a physical install outside `HarnessManager.install` or a client path
  outside the registry. It is written for those rules alone; no general
  tool such as import-linter runs, and one would not see the file-path
  loading of M6.
- M27: the farm's gate reads its command from the tree it judges. On both
  paths of M1, `run_common_check` runs `check_command(tree)`, the first line
  of the judged tree's `.agent-harness-check`; a lane that changes the file
  is judged by its own changed command.
- M28: `python3 scripts/check_test_evidence.py --root` on 2026-12-11:
  agent-harness passes (`TEST-EVIDENCE-OK bound=4`). TDF and MSprimary each
  fail on line 1 of `tests/EVIDENCE.jsonl`, which holds a record of their
  own older shape and no `{"base": ...}` line; ivy reports 32 problems and
  jev-radar 2, both tests added with no line naming them. No repository's
  `.agent-harness-check` runs it (M1, M3).
- M29: of the 96 lane merges on agent-harness's main since 2026-11-11 whose
  messages name a `lane/` branch, 20 removed or changed a line beginning
  `assert` in a test file, and one (lane 4fa73dde-1, PR #982) added skips:
  two `pytest.skip` calls, each with the environment it needs as its
  reason, and a `skipif` on live model calls. Nothing records a changed
  assertion; `check_test_evidence.py` sees tests added and removed, not
  tests changed.
- M21: the newest lane contract (`contracts/3e2c65ef-1.toml`) forbids only
  `contracts/**`; contracts no longer carry `owned_paths`, and no code under
  `harness/` or `scripts/` reads it, so a lane may change any file it is not
  forbidden. Since 2026-11-11, 33 commits other than merges changed a
  `skills/*/SKILL.md` and 25 changed `harness/global/CLAUDE.md`, the file
  every agent on this machine loads first. A program's printed text (its
  messages, errors, briefs to agents) is kept nowhere to compare against,
  apart from the generated `AGENTS.md` (M19).

The finished behaviour:

Settled with the owner one kind at a time.

| Kind | When | Where | On failure |
| --- | --- | --- | --- |
| Lint: Ruff, F821, F822, F823, F632, F701, F702, F704, F706 and F707 only (M14) | while working and at completion | this machine | stops the landing |
| Type checking | not run (Non-goals) | | |
| End to end without a browser: the tests the change touches, chosen by the agent | while working | this machine | the agent fixes it; no gate |
| End to end without a browser: every test | at completion, in the farm's gate | this machine | stops the landing |
| End to end with a browser: the tests the change touches, chosen by the agent, one run at a time | while working | this machine | the agent fixes it; no gate |
| End to end with a browser: every test | at completion, in the farm's gate | this machine | stops the landing |
| Text snapshot: the text a person or an agent reads, as its parts change in git (string literals in code, text and Markdown files, agent-directing files such as `SKILL.md` and `CLAUDE.md` among them) | each landing | this machine | listed in the landing's report, the lane's PR body among it; stops nothing; a screen of its own is follow-up t-ah-cfbac0c79f8e1c2750ad901d8fd70878 |
| ARIA snapshot: the accessibility tree of each screen the browser tests open, kept in git and compared with the last kept one; a repository with no screen has none | at completion, in the same run as the browser tests | this machine | elements added or removed listed in the landing's report; stops nothing |
| Weakened tests: lines beginning `assert` removed or changed and skips added (`pytest.skip`, `skipif`, `xfail`) in test files (M29) | each landing | this machine | listed in the landing's report; stops nothing |
| Architecture: a check written for one design rule once that rule is settled, as `scripts/check_skill_policy.py` is (M26); no general tool | at completion, in the farm's gate | this machine | stops the landing |

The owner agreed to the Lint and Type checking rows on 2026-12-11 (「OK」)
after M14 and M15.

Tests are told apart by weight, not by runner: 49 of agent-harness's 52
test files run real git, real scripts or real subprocesses in temporary
directories (M16), so most of what pytest runs is end to end without a
browser. The kinds are end-to-end tests without a browser and end-to-end
tests that drive a browser through Playwright (owner, 2026-12-11, asked
「pytestってそんな便利なの？あんまりイメージがないんだよね」, then 「OK」 to
this split). The owner agreed to the two rows without a browser on
2026-12-11 (「ok」), and to the two rows with a browser the same day
(「ok」) once hosted CI was left to a follow-up (M18, Non-goals).

The farm's gate reads its command from main's `.agent-harness-check`, not
from the merge candidate's (M27): a lane may change the file, and the change
judges later landings once it is on main, never its own (owner, 2026-12-11:
「OK」).

`scripts/check_test_evidence.py` runs in agent-harness's
`.agent-harness-check` and in the command `scripts/setup_repo.py` writes for
a new repository, and its failure stops the landing (M8, M28). A repository
already set up keeps its own command (owner, 2026-12-11: 「OK」, after asking
「テストをagentが消したくなる時あるの？」 and being shown the reasons in
`tests/DELETED.jsonl`: 279 of 411 a Spec or decision that removed or changed
the feature, 132 a review finding or failure record).

Mutation testing is no standing check. `scripts/investigation-spec.md`, the
template every Spec starts from, gains under `## Verification`, after its
two `Test:` lines, this line, word for word:

```
- Test: Mutation testing where a wrong result would not be tolerated:
  the code the work changes is altered on purpose, one small change at a
  time, and the item says which alterations no test noticed. Only the
  fast tests that reach the changed code run, one run at a time, never a
  test that drives a browser.
```

How each row is made:

1. Gate order. agent-harness's `.agent-harness-check` runs, joined by `&&`
   so that a failure stops what follows: `"$python" -m ruff check --isolated
   --select F821,F822,F823,F632,F701,F702,F704,F706,F707 --extend-exclude _dev
   --extend-exclude skills/xlsx-router/converter .`, then `python3
   scripts/check_test_evidence.py`, then its pytest command as it is today,
   `$python` being the interpreter `harness/agent_host/environment.py`
   prints, as the command already sets it. `ruff==0.15.11`, the version
   measured in M4, M5 and M14, is pinned in `harness/requirements.txt`, so
   the gate's Ruff changes only with that file. `CHECK_LINE` in
   `scripts/setup_repo.py` becomes the same three steps for a new
   repository, with `harness/agent_host/environment.py` and
   `scripts/check_test_evidence.py` taken from agent-harness's main checkout
   and `--root .` given to the latter: the same `ruff check` with
   `--extend-exclude _dev` alone, then the evidence check, then its pytest
   command as it is today. `--extend-exclude` keeps Ruff's own exclusions,
   which `--exclude` would replace.
2. Gate source. `run_common_check` in `harness/farm/integrate.py`, on both
   paths of M1 (`record_commit` and `check_merge_candidate`), and the check
   of `harness/farm/narrow_path.py` that also calls `check_command`, take
   the command from the first non-empty line of `.agent-harness-check` on
   the repository's main and run it in the judged tree.
3. Landing report. `pr_body` in `harness/farm/integrate.py` writes, after
   Check, three sections over the lane's change from its merge base, leaving
   out every path under `docs/`:
   - Changed text: for each Python file, the string literals added and
     removed, read with `ast`: each `Constant` holding a string, the
     literal parts inside f-strings (`JoinedStr`) and t-strings
     (`TemplateStr`) among them; for each other tracked text file outside
     `docs/`, the lines added and removed; `SKILL.md`, `AGENTS.md` and
     `harness/global/CLAUDE.md` among them.
   - Changed tests: in test files, lines beginning `assert` removed or
     changed, and lines added that call `pytest.skip` or carry `skipif`,
     `xfail` or `unittest.skip`.
   - Screen structure: each tracked `*.aria.yml` file added, removed or
     changed, with its lines added and removed.
   A section with nothing to list says so in one line. The three sections
   together hold at most 30000 characters: past that, each file not yet
   shown is named with the number of its entries left out, so the PR body
   stays under GitHub's 65536-character limit, past which a PR is not
   opened or updated. None of the three stops a landing.
4. While working. `WRITER_PREFACE` in `scripts/todo_v3.py` gains one
   sentence: while working, run the gate's `ruff check` and the tests the
   change touches, a test that drives a browser one run at a time; every
   test runs at completion in the farm's gate.
5. Template. `scripts/investigation-spec.md` gains the mutation testing line
   above.


## Verification

- Test: Item 2. In a repository made by the test, main's
  `.agent-harness-check` fails and a lane branch changes it to a command
  that passes; with the service `github` the gate in `record_commit`, and
  with `local` the gate in `check_merge_candidate`, fails, and each message
  names main's command.
- Test: Item 1. agent-harness's own `.agent-harness-check`, run in a copy of
  the tree that holds one Python file with an undefined name, exits non-zero
  at the `ruff check` step and prints no pytest line; with that file removed
  and a test added that `tests/EVIDENCE.jsonl` does not name, it exits
  non-zero at `check_test_evidence.py` and prints no pytest line.
- Test: Item 1. `scripts/setup_repo.py` run on a new repository made by the
  test writes the new `CHECK_LINE`, and that command passes on the new
  repository and fails once it holds a Python file with an undefined name.
- Test: Item 3. A lane branch made by the test changes a string literal in
  a Python file, a line of a `SKILL.md`, a file under `docs/`, an `assert`
  line, adds a `pytest.skip` call and changes a `*.aria.yml` file;
  `pr_body` lists each under its section and names no path under `docs/`.
  A branch with none of them gets each section's one-line nothing-to-list.
  A branch whose changed text passes the 30000-character bound gets the
  three sections within it, each file past the bound named with its count,
  and its PR is opened.
- Test: Item 3. Over many reproducibly generated pairs of Python sources
  holding plain strings, f-strings and t-strings, the string literals
  Changed text lists as added and removed are exactly those in one source's
  literals and not the other's, counted with repeats, the literal parts of
  f-strings and t-strings included.
- Test: Items 4 and 5. `scripts/investigation-spec.md` holds the mutation
  testing line word for word after its two `Test:` lines, and
  `WRITER_PREFACE` holds the while-working sentence.

## Preconditions

## Constraints

- The worker completes the work in the lane's worktree within the lane
  contract. The owner decides irreversible operations, and the farm merges the
  finished lane's PR.
- What can be measured now is measured now, not left for later. When a
  measurement needs the owner's action, everything that action makes
  measurable is measured once the owner has taken it.
- The Spec writes no illustrative example: no made-up value, path, name or
  text that stands for a kind of thing.
- A worker's edits to the adopted Spec are limited to its Execution notes.
- Every repository the work touches, whether it is done in, changes or
  reads it, the repository of the lane's own worktree included and a
  repository the work itself creates excluded, is taken to hold everything the
  latest `scripts/setup_repo.py` on agent-harness's main sets up in it,
  without this work's own change to it. What a repository has since
  written into a file that `setup_repo.py` only creates is part of the
  rest of its content. This is taken as given: an
  investigation does not confirm it, and a difference from it that an
  investigation or a bare check sees is not raised. A lane that cannot
  finish because of such a difference reports that as it reports any
  other reason it cannot finish. The work does not handle any way a
  repository differs from it, whatever the cause. This item does not
  bind what the work's own Scope sets out to change. What the hosting
  service holds or allows, and the rest of a repository's content, are
  not covered by this item.

## Non-goals

- A type checker in any check. Pyright reports 1263 errors in agent-harness
  alone (M6), and the author read in M15 runs none on Python (owner,
  2026-12-11: 「OK」).
- Any change to TDF's or MSprimary's own screen text checks (M19). Owner,
  2026-12-11: 「ん。んーこのspecでやる必要はない。」, then
  「tdfとかについて考える必要はないという意味です。」
- Visual regression testing as a standing check: an agent takes and shows
  one when a person asks (owner, 2026-12-11, after M25).
- Differential testing, as a standing check or as a template line (owner,
  2026-12-11: 「じゃあこれなくてもよくね？別ので見れそうだわ」).
- Regression test selection by a tool: 49 of 52 test files run the code
  they test in another process (M16), which such tools do not follow without
  more setup (owner, 2026-12-11: 「ok」).
- Any change to how property tests are written, kept or run, or to the
  template's property line (owner, 2026-12-11, of M7 and M8).
- A screen showing changed text, in herdr, on the chat page or deployed to a
  cloud: follow-up t-ah-cfbac0c79f8e1c2750ad901d8fd70878.
- Any change to a hosted CI's pipeline or workflow, and any wait for a hosted
  CI's result: follow-up t-ah-85b1c39c876146502e566de3cd66d7e1 (owner,
  2026-12-11: 「bitbucketについて考えるのを後回しにする」).

## Follow-ups

- t-ah-10a3206be12c884bf010aeb4e1e2e8c6: Limit how many E2E runs go at once on this machine, wherever they start: a farm gate, an acceptance run, or an agent's own script. Owner, 2026-12-11: load average reaches 50 to 60 at times and E2E runs lead directly to it (「e2eを結構回していることがあってそれが原因に直接繋がっています」); split off from investigation test-kinds, which keeps the load only as a constraint (owner: 「1」). Measured in _dev/explore/test-kinds/test-kinds.md M11 to M13: nothing records load over time or limits checks across lanes; at 14:25 an agent's own mutation script ran TDF's Playwright E2E six at once.
- t-ah-85b1c39c876146502e566de3cd66d7e1: Decide what TDF's and MSprimary's Bitbucket Pipelines should run, given the workspace's Free plan (50 build minutes a month, already short: owner, 2026-12-11, 「freee planだね。それはまあ困っている」). Both bitbucket-pipelines.yml run the same step under default (every push to every branch) and again under pull-requests, and the farm does not wait for their result but runs the same checks on this machine (test-kinds Spec M9a, M18). Owner, 2026-12-11: 「bitbucketについて考えるのを後回しにする」.
- t-ah-cfbac0c79f8e1c2750ad901d8fd70878: Show the changes to text a person or an agent reads (string literals in code, text and Markdown files, SKILL.md and CLAUDE.md among them, as their parts change in git at each landing; investigation test-kinds settled what is shown and that it stops nothing) on a screen of the headless app the owner is building now, for people who use agent-harness; not in a herdr tab, not on the chat page's notices, nothing deployed to a cloud. Owner, 2026-12-11: 「これ画面は後回ししようか.今別のheadlessのを作っていてそれにその画面を使うでいいんじゃないのでしょうか。これはagentharnessを利用している人限定だが、私はこれを使う、ないひとはまあ今後作るbitbucketpipelineを活用するとかで良さそうです」; earlier 「herdrに依存したら他のheadlessの使っている人見えないべ」.

## Execution notes

Lane b236f31d-1, 2026-12-11. Items 1 to 5 are implemented; the three report
sections are made by `harness/farm/landing_report.py`.

Premises that turned out wrong or incomplete:

- M1: `_publish_ready` calls `record_commit` for a `local` repository too, so
  a local landing runs the gate twice, there and in `check_merge_candidate`.
  Both now take main's command.
- A lane's change always holds the farm's own `contracts/<lane>.toml`, which
  is outside `docs/`, so Changed text lists it on every lane landing.
- Items 1 and 2 together: once this is on main, a lane of agent-harness whose
  tree does not hold this `harness/requirements.txt` fails the gate with no
  module `ruff`, because `record_commit` runs main's command with the
  environment of the lane's head. It passes once the lane takes main in. No
  other lane worktree existed when this was checked.
- Item 3's skip forms do not include `pytest.mark.skip` or
  `pytest.importorskip`; neither is listed.

Choices the Spec left open:

- `CHECK_LINE` names agent-harness's main checkout as
  `$HOME/harness/agent-harness`, since the publication scan refuses a file
  holding the home directory's path.
- On a hosted repository the report is leak-scanned before use, because it
  quotes removed text into the PR body and its commit message; a file whose
  text the scan refuses is named with its count instead of stopping the
  landing.
- Changed text lists `SKILL.md`, `AGENTS.md` and `CLAUDE.md` first, and Changed
  tests and Screen structure take their room within the bound before it.
  Where even the file names pass the bound, the rest are counted in one line.
- Bitbucket's own limit on a PR description was not checked.
