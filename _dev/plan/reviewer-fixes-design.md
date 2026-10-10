# Reviewer fixes: the reviewer repairs what it finds, an outside check judges, repeats escalate

Status: admitted by the owner on 2026-10-10 as d-ah-20261010-161500. Revised twice before admission: after its
one review (chatgpt-app conversation 6ac9aaff-342c-83ec-9af2-1ebba78ef1b2), and
after a verification the owner asked for (conversation
6ac9df6b-4f40-83ee-9e32-a70b8010b830, items B1 to B8 and N1 to N3), whose
findings the owner accepted: 「ChatGPTの指摘に同意します」. Records decisions
only (d-ah-20261009-015126).

Owner's words, 2026-10-10: 「reviewer自身が修正する仕様に今はなっていないんですかね？自身が修正するようにするべきでは？」,
「たとえば, writer→reviewer→bare agent or chatgpt→その結果を渡されたwriter→reviewr→bare agentを繰り返していく...」,
「もし同じ修正ポイントを二回以上繰り返されていたら、オーケストラにエスカレーションされるみたいな感じです.」,
and 「OK」 to drafting this design. In the review conversation:
「chatgptの場合, xhigh sol, bare agentの場合tool全部廃止したopus or sol, 例外としてwebsearchと GitHub API(star1000以上 かつ 過去1ヶ月以内にcommitがあったもの), arxiv apiの３つのみ認める.」,
「そもそもどちらか、というのではなく１週目は~とか2週目は~とかも選ぶことができる順番は正確に選ぶべきだが.」,
「私が判断するべきケースと俯瞰できるagentが判断できるケースが複数あって確か今global mdに決めているんだよね.」;
then to the session: 「chatgptは選ぶ必要ない、が正しいね。すでに固定されているしそもそも君選択できないだろうし」,
and 「OK」 to the order in R2. After the verification, the owner chose: the
first left_behind goes to the orchestrator and the second to the owner; the
outside check is given the changed files in full plus related files; until
the GitHub limit is enforced, GitHub alone is withheld.

## 1. Problem

- A reviewer only reads. Every finding goes back through the orchestrator to
  a new writer, who starts cold. Lane herdr-argv-1 took five writer rounds on
  2026-10-09/10, each a fresh spawn, a re-read and a 15 to 17 minute suite,
  for findings the reviewer had already located to the line
  (herdr-ops reference/ops/readers-writers.md; scripts/round.py).
- A recurrence goes straight to the owner (d-ah-20261010-130955), and nothing
  in between tries another approach.
- A loop with no round cap can spin on its own defect (f-ah-20261010-113020).

## 2. Decisions

R1. One round is three steps on the lane's branch, one at a time: the writer
    works the row (round 1) or the open items handed to it (later rounds);
    the reviewer, started only after the writer's pane is closed, reviews the
    branch and fixes what it finds in the same worktree, committing each fix;
    the outside check then reviews the branch at the reviewer's last commit
    and only reads. Acceptance runs on that same commit. Every round's open
    items go to the next round's writer: the outside check's findings, each
    failing acceptance test with its failure output, and every finding the
    reviewer reported without a fix.

R2. The outside check has no earlier context and only reads. It is either a
    bare agent or ChatGPT, fixed by round: round 1 a bare Opus, round 2
    ChatGPT, and from round 3 they alternate (bare Opus, ChatGPT, ...). Both
    are given the row, the decision, the branch diff, the full text of every
    changed file, and the files that call into or are called by the changed
    code, collected by the orchestrator. A bare agent has no tools except
    web search, the GitHub API limited to repositories with at least 1000
    stars and a commit in the last month, and the arXiv API; until a check
    enforces that GitHub limit on every request, the GitHub API is withheld.
    ChatGPT is the chatgpt-app as configured; the session sets no model for
    it. Every check is a full outside check: its findings go to the next
    round under R1, and no check is a special final pass.

R3. A reviewer fixes every finding it can within the row. A finding it
    cannot fix inside the row's requirements and acceptance, or one that
    needs the owner or an irreversible act, it reports unfixed with the
    reason; it is never dropped. One that needs the owner goes to the owner;
    the rest go to the next writer under R1.

R4. Repeats are labelled as d-ah-20261010-130955 states: each open item that
    repeats an earlier round's item carries `same_theme_as` with
    `left_behind`, `introduced` or `moved`, and review_summary.py decides
    from the labels. Only open items handed to a writer are compared; a
    finding the reviewer found and fixed in its own round is not. A failing
    acceptance test is left_behind when the same test still fails after a
    round that was handed it. Introduced, moved and every other item are the
    session's and go to the next round.

R5. The first left_behind on an item goes to the orchestrator, not the
    owner. The orchestrator changes the approach only within the admitted
    row's requirements and acceptance: a new writer brief, a split that keeps
    them, or a proposed decision change for the owner. If the same item is
    left_behind again after that change, it goes to the owner. In the
    grill-run loop the orchestrator is run.py's controller; in a herdr-ops
    round it is the session. This replaces, for this loop, the clause of
    d-ah-20261010-130955 that sends the first left_behind to the owner;
    landing and irreversible acts stay the owner's.

R6. The row is done only when, on one commit with a clean worktree, the
    outside check completed and returned no findings, acceptance passed, and
    no item is open. An outside check that did not complete, or whose answer
    could not be read, is a machinery error: the loop stops at once and
    spends no round (d-ah-20261010-113044); it is never read as no findings.

R7. Every round's items, labels, fix commits, the commit each check judged,
    the orchestrator's approach changes and the round number are kept on disk
    with the round. A loop that stops and resumes continues from them: round
    numbers, the R2 order and the left_behind history carry over, and a
    split row continues its parent's.

R8. No round cap (d-ah-20261007-130600). R5 is the stopping rule.

## 3. Rejected

- The reviewer fixes and also approves its own fix: it would judge its own
  work; R1's outside check exists to prevent that.
- Keep the read-only reviewer: today's state; five cold writer rounds on one
  lane.
- A round cap: the owner replaced it with no cap (d-ah-20261007-130600);
  R5 stops a loop that is not converging.
- ChatGPT once, as a final pass: a fix it asks for changes the branch after
  it, so it cannot stay final; the owner chose a fixed order.
- The orchestrator decides what counts as the same fix point by clause
  (the earlier R3): it took the decision from the script and widened it past
  a defect left behind (verification B1, B2); d-ah-20261010-130955's labels
  decide instead.
- The first left_behind straight to the owner: the owner chose an
  orchestrator step first.
- The outside check given the diff only: it cannot see an unchanged caller
  the change breaks (verification B6). Read access to the whole tree: the
  owner chose collected files over giving the check tools.
- No tools at all until the GitHub limit holds: the owner withholds GitHub
  alone.

## 4. Unknown

- U1. Whether a reviewer that must also fix reports fewer findings to spare
  itself work. The rate of outside findings cannot show it, since it also
  depends on the outside check's own reach (verification N1); no measure is
  chosen.
- U2. Whether reviewers apply the left_behind, introduced and moved labels
  consistently.
- U3. How a bare Sol is held to R2's tools: codex has no per-tool allow
  list (codex-ops). R2's order uses bare Opus, whose CLI takes one.
- U4. How the GitHub API limit (stars, last commit) is enforced; until it is,
  GitHub is withheld (R2).
- U5. How far "files that call into or are called by the changed code"
  reaches before the material is too large for the outside check.

## 5. Rollout

One row, after row t-ah-20261010-131009 (the labels) lands: herdr-ops
scripts/round.py runs R1's three steps with the reviewer spawned as a writer
in the lane worktree after the writer's pane is closed, collects R2's
material, and records R7's state; the outside check of R2 runs in its fixed
order with the bare agent's tools as R2 allows; grill-run's run.py applies
R5 and R6. Lanes open when this lands keep their current flow.
