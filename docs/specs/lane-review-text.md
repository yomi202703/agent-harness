# lane-review-text

## Aim

A lane's writer and fixing reviewer are given briefs that say each thing
once, put the Spec before the instructions, and leave the mechanics of
sending back to one command. The fixing reviewer fixes what it finds and
reports no finding: what it cannot fix within the Spec it asks about, and
the question reaches the lane's kept agent, which settles it with the owner.

## Scope

1. The texts are those of the briefs that round.py has deliver.py build for
   a lane's writer (`compose_brief`) and fixing reviewer
   (`compose_reviewer_brief` with `--fixing`) when the lane's row has a
   Spec, in harness/workers/scripts/_common.py, and the parts of the task
   that round.py `task_text` and todo_v3.py `worker_brief` add. round.py is
   the only caller that delivers a brief from a task file.
2. One command under harness/workers/scripts takes everything a lane worker
   sends back to the round: its report, a question that needs a decision,
   and that it cannot go on. It writes what the round reads today: the
   report with its identity receipt, as publish_report.py does, and the
   `needs-decision:` and `blocked:` lines of the `.status` file with their
   keys. It refuses, with the reason, a reviewer's report that the round
   cannot read. What the briefs say today about the report path, the `.tmp`
   file, publication, the status lines and their keys, the scratch
   directory and the shape of the reviewer's report, the command says in
   its `--help` and in its refusals. After a question it prints that the
   worker ends its turn and is answered in its pane; after a report it
   prints that the worker ends its response.
3. The fixing reviewer's report holds no `verdict:`, `checks:`,
   `diffstat:` or `finding:` line. It holds a `closed:` line for each
   handed item it closes, in the shapes review_summary.py reads today, and
   free text. round.py makes no open item from the reviewer's report: the
   open items of a round are the failing acceptance tests, the failing lane
   tests, an unclean worktree, an unfinished merge of main and the
   amendments, as today. Where the round's record or the lane's PR body
   used the reviewer's verdict or checks, it uses the acceptance result;
   nothing takes the place of the reviewer's diffstat.
4. A question a fixing reviewer asks stops the round as `needs_decision`,
   as a worker's question does today, and so reaches the lane's kept agent
   (harness/farm/kept.py, kind `question`), or the main session in a lane
   without one. The answer reaches the reviewer in its pane.
5. The order of each brief is: the attempt line; the Spec in its tags;
   the texts round.py adds after the Spec today
   (`QUOTATION`, linked Specs, the earlier round's items, answers,
   escalation answers, judgments, amendments, the merge in progress); then
   the instructions. The writer's brief holds the unclosed items of earlier
   rounds and not the items handed to the reviewer; the reviewer's brief
   holds the handed items and neither the unclosed items nor "Earlier
   findings (id and text)".
6. The texts that change, each as written here; every text not named keeps
   its current words. `{...}` stands where the code puts a value today.
   - The Spec, in both briefs, stands between the line
     `<spec row="{identity}" path="{spec.path}">` and the line `</spec>`,
     with nothing else between them.
   - In place of `PROTOCOL_TEMPLATE`, `publication`, the report shape and
     the closure paragraph, in both briefs: "Send back your report, a
     question that needs my decision, or that you cannot go on, only
     through `python3 {report_command} --report {report} --attempt-id
     {attempt_id}`; run it with --help first."
   - `SPEC_SCOPE_RULE`: "Work only on the supplied Spec and its Execution
     notes. The controller writes TODO; record no
     decision of your own. Only the contract's forbidden paths limit
     edits. Choose unspecified technical details yourself. Use disposable
     exploration; add a permanent test only as a guard tied to an
     owner-approved guarantee or an accepted real defect, with RED/GREEN
     evidence in EVIDENCE.jsonl."
   - The writer's preface, after the Spec in the writer's brief only:
     "Implement the Spec above. Read relevant code, implement, and report
     results, and any premise that turned out wrong, with concise
     Execution notes. Do not create Design, Phase,
     review-plan or questionnaire deliverables." followed by
     `FOLLOW_UPS_NOT_LANE_WORK` and "Landing is the farm's, which merges
     the finished lane's PR, and not yours." This preface comes first among
     the writer's instructions. The reviewer's brief holds no preface, and
     neither brief holds `record_filing_rule` or "acceptance success does
     not authorize you to land the work".
   - `QUOTATION`: "Workers may update Execution notes, not adopt new
     requirements."
   - The part of `FIXING_REVIEWER` after `WRITER_PROTOCOL`: "Read `git diff
     {base}..{branch}` and the commit messages in that range. Search the
     changed sites and the paths they reach thoroughly with grep or
     equivalent; look elsewhere only by choice. Judge correctness against
     the task below and run the checks the task names. Fix every finding
     you can within the row's requirements and acceptance, and every
     handed item that still holds, committing each fix by path. Verify
     every handed item on the current branch. Distinguish two kinds: a
     spec mismatch cites a Spec or existing contract passage that the code
     disagrees with; take it as correct and fix it without a test, never
     close it as wrong. Decide each bug you suspect by a test that
     reproduces it: fix it when the test fails, and drop it when the test
     passes. A
     failing lane test is a real bug: fix it; if you hold the test wrong,
     close it as wrong with your reason. What you cannot fix within the Spec, or what needs the owner
     or an act that cannot be undone, ask about as a question instead of
     leaving it."
   - `SPEC_REVIEW_RULE` loses "Decide unspecified technical details
     without Owner questions."
   - The reviewer's brief holds no unused-code candidates and no list of
     detectors that did not run: deliver.py scans nothing for it, and
     harness/workers/scripts/unused_code.py, `branch_candidates` and
     `candidates_text`, which nothing else uses, are removed.
   - The handed items' heading: "Open items handed to this round's
     reviewer. Verify each on the current branch. Close it as fixed,
     already resolved, wrong or out of scope:".

## Verification

- Owner: the writer's and the fixing reviewer's brief that the lane's
  code builds, with every text that a round adds only on a condition,
  read as _dev/explore/references/writer-brief.txt and
  _dev/explore/references/reviewer-brief.txt, which hold each brief as
  Scope items 5 and 6 set it out, with the place of each value and of the
  Spec marked.

## Preconditions

## Narrow path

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

- The texts of the investigate agent and of the investigation review, cut on
  2026-12-07 (#864, #912).
- Which provider and model run the writer and the reviewer, and how the
  order of the brief suits each: the order is the same whichever provider
  runs the role; the owner keeps the model choice open
  (harness/config/models.toml) and leaves its fit out of this Spec
  (owner, 2026-12-08: 「modelは自由度をあえて持たせている、ここで考えることではない」).
- What the reviewer reads as the lane's change: `{base}` is where the lane
  last joined main (round.py `judged_base`), so main merged into the lane
  is not in it.
- A rule against editing a lane test: each run of the lane tests copies
  them afresh into the worktree (keep-investigate item 4), so an edit
  changes no result.
- The unused-code candidates of code-audit and unused-code (items 2 and
  8): no commit of the seven lanes merged from 2026-12-04, when they came
  in, to 2026-12-08 removes unused code, and a scan of main took about 20
  seconds, run twice in each round; the waste `SPEC_REVIEW_RULE` names
  stays the reviewer's to find.
- Kept tests (herdr-ops-reviewer-tests items 4 to 7): a test the reviewer
  writes to decide a bug serves its own round only.
- The reviewer's holding the work against the references of `Owner:`
  items (keep-investigate item 15): the kept agent does it at the look.
- A failure record written by a lane's writer or reviewer
  (worktree-records item 5): neither brief asks for one. Of the 52 such
  records on main on 2026-12-08, 23 were cited only by their own lane's
  Execution notes and none had its decision field filled; the writer puts
  a premise that turned out wrong in its Execution notes, and the reviewer
  asks about one as about anything it cannot fix within the Spec.
- The lane review the Supervisor raises every third round with open items,
  and the reviewer that reads only (`compose_reviewer_brief` without
  `--fixing`).

## Follow-ups

## Execution notes

- harness/workers/scripts/send_back.py is the one command: `report` publishes
  REPORT.tmp with its receipt through `_reports.publish`; `question --key KEY
  TEXT` and `blocked --key KEY TEXT` append the `needs-decision:` and
  `blocked:` lines, each whole and on one line, to REPORT.status. The key is
  required. It finds the attempt's role in the round's ledger.json beside the
  report's directory; for the reviewer it reads the report with
  review_summary.py's `parse_report` against the round's prior-findings.json
  before publishing, and its --help names the worker's own paths.
- review_summary.py reads only `closed:` lines. A report over 1500 bytes, a
  `verdict:`, `checks:`, `diffstat:` or `finding:` line, and a `closed:` line
  out of shape or naming no earlier id are refused, at publication and by the
  round alike; a bad `closed:` line was listed in `rejected_closures` before.
- round.py builds the task per role, passes no --prior-findings to the fixing
  reviewer's delivery, and records neither the reviewer's verdict, checks nor
  diffstat; `findings` stays an empty list for the history check, and items an
  earlier round stored from a reviewer's finding or verdict are still read.
  integrate.py's PR Check section states the round's verdict and the
  acceptance result, and readiness no longer asks for the reviewer's verdict.
- The briefs without a Spec and the read-only reviewer's keep their texts;
  publish_report.py stays for them and for scripts/investigate.py.
  deliver.py --prior-report, which nothing passes, puts its list after the
  quotation and the linked Specs of a Spec task.
- `todo_v3.py brief` now prints the Spec in its tags; `record_filing_rule`
  and the unused-code scan are removed.
- The fixing reviewer's text says "the task below" as Scope item 6 writes it,
  though the Spec now stands above the instructions.
- scripts/harnessctl.py still asks for vulture, deadcode, ruff and knip,
  which only unused_code.py ran; that check is outside this Scope and stays.
- Verification: both briefs built through round.py `task_text`, deliver.py
  and _common.py with every conditional text present and the values replaced
  by the references' placeholders equal _dev/explore/references/writer-brief.txt
  and reviewer-brief.txt byte for byte.
