# score-loop

## Aim

The harness can run a loop toward a best value of a measured score, such as a
Kaggle score, without stopping at each step for the owner, and it says where
that loop lives: in an investigation, in a lane, or across investigations.

The owner's words (2026-12-15):
「やっぱ私のハーネスってloopに耐えられる、って感じではなさそうだね。ベスト値を目指して、みたいな.baselineをちょっとみていてもどうしてもまあ止まってしまうというか。」
「specを自分で描き、自分でinv discussedし、自分で改善し、自分でlaneを開くみたいなのがないって感じか。とするとlaneを何のために使うのかって感じになってくるか。でもspecをどんどん増やしていく方針、だとすると何度もinvestigateを繰り返すって感じかなぁ。」

On where the loop lives:
「だから私はmainにfullauto機能みたいなのを実装するべきだと思っている。これは一切人間の介入をせずに完全自動で改善していくみたいな感じかな。loopを使う、ってのが正しいと思う。でなんだろうな。 参考はcarinやartexなどのハーネスが非常に参考になると思います。
基本的にkeptagentは常にもつが、dropはしない感じかな。laneが終わってもまだ第二回をやるみたいな感じだろう。 ある程度specを固める→inv discussedを自分で何回かやる→lane試す→laneが止まるまで（限界までやる）→laneをautomergeする→mainに入る→第二回のspecを考える→invdiscussedを数回→実行→...をずっと繰り返す感じ」

On whether a lane runs experiments or implements one round's Spec:
「なぜ過去この方向性をやってこなかったというと、そのなんだろう１つの明確な指標に向かって改善する業務がなかったからですね。 たとえばこの目標値を達成する、とかなどですね。このharnessでいうと0.9を達成する、みたいな無理のような目標を与えるそして次にspecを書かせる、でそれをlaneに渡して何度も改善を続けさせる.specというのはこれをする、と明確に決めたものではなく候補を出した、感じですかね。もしくは明確ではなくても、要件が決まっていてrlvrを設定することができるみたいな。」

On the draft of completion:
「私の差別化だが、spec自体のreviewerがいるからこそ、同じ失敗を続けないようになっていると考える。
ただcairnもartexもそうだが、こいつらサイバー攻撃にめちゃくちゃ使われているよね。結構無理難題でも突破できているということは、意外と閉じないのに向いているのかもなって。」

On the results of earlier rounds:
「第二回specを書く時点で前回の結果を書くはずなのでそこはそこまで問題ない気がするんだよな。もしくは前回の結果を必須にするか。とすると結構使える対象が狭められるなぁって印象もあるけどね。」

## Repository

~/harness/agent-harness

## Scope

A *fullauto* mode drives one investigation through rounds with no input of
the owner after the first. A round is: the agent writes the Spec; the bare
check runs on it as `/inv discussed` starts it now, the agent itself
answering each `[review] ` message; the adoption starts as `/inv adopt`
starts it now; the lane runs until it stops; the farm merges its PR; the next
round's Spec is written. The investigation's idea row is not dropped.

The owner gives one target value of one metric, which may be out of reach. A
round's Spec does not fix the work: it states the requirement, the command
that computes the metric (a verifiable reward), and candidate changes. The
lane changes the code again and again against that reward. The command and
what it reads are not the lane's to change.

Completion (the owner: 「完了条件の設定に関してはartex, carinを参考にしたい」):

- Done only on the reward's own output: the target counts as met only when a
  run of the reward command, on the commit as it stands, prints a value at or
  past it. The agent's judgment that it is met counts for nothing.
- No fixed limit of time or spending: the lane's loop cuts an experiment off
  when it judges that it should, and records it as cut with why. A budget
  for a lane is a constraint a round's Spec may carry, not part of fullauto
  (the owner: 「実験１回とかではなく、なんだろう必要に応じて打ち切るみたいな方向性か。　lane全体の予算とかはまあ決めたければ勝手に制約として決まる気がする」).
  When the lane ends, its last commit carries the code of the best commit by
  the reward and the record files; that commit is the one judged and merged
  (automerge item 1; the owner, after the third bare check: 「はい」).
- Bounded retries: a candidate that fails twice to run or to improve the
  reward is recorded as closed with its result, and is not tried again
  without a materially new reason.
- The loop keeps going while the goal is open, and a stop is let through
  when a continuation made no progress. A Stop hook that reads the latest
  reward value in the loop's record, running no reward itself (the owner,
  after the third bare check: 「ok」), keeps it going, not Claude Code's `/goal`, whose completion a
  small model judges from the transcript (code.claude.com/docs/en/goal;
  the owner, asked after the bare check: 「はい。」). The hook lets the stop
  through while its input's `background_tasks` lists work still running
  or is absent (the owner, after the second and third bare checks: 「はい」);
  it also lets the stop through when no record was added since its last
  block (the owner, after the fifth bare check: 「はい」).

New directions are the kept agent's (the owner:
「新しい方向はkeptagentが考えるものじゃないの？」). A lane runs the
candidates of its round's Spec and ends when none is left open; it proposes
none of its own. The kept agent writes the new directions into the next
round's Spec, with the results the lane's loop recorded, and the bare check
reads that Spec before it is adopted. While the goal is unmet, the next
round's Spec holds at least one candidate not closed before.

The lane's loop records each experiment as it ends: the candidate, the
commit, the reward's value and whether it was kept or closed. A round's Spec
must cite the results of earlier rounds in its Preconditions; the lane's
loop writes the record, so this asks nothing of the agent's memory.

Fullauto ends when a run of the reward command shows the target met, and
only then. No person takes part in it (the owner:
「、あなたが止めたときだけ止まるは書く必要ありません。agentが知る必要はない。ただ人間が関与しない、とだけ書けば十分だ。」 and 「1でいいと思うよ」).

Acts that cannot be undone: the kinds fullauto may do and a limit for each
are given once, with the target, when fullauto starts; within them fullauto
does them with no person, and beyond them it does none. This is in place of
the owner's word for each such act (the owner: 「A」, over doing them with no
limit and over doing none).

Fullauto stands in for every word of the owner a round now waits on:
`/inv discussed`, the answer to a `[review] ` message, `/inv adopt`, and the
start of the next round.

The bare check runs on a round's Spec at most five times before its
adoption, and no further once a check finds nothing (the owner: 「a」, and
later 「あとinvdiscussedは5かいとかの方が良さそうだな」). For
each finding the kept agent either changes the Spec or leaves it as it is;
the Spec holds no word on a finding it left, and why it left one is written
to the investigation's directory, outside the Spec (the owner:
「specに直さない理由を書くのはおかしいな。だってspecが汚れるもの。 たとえば３回とかやると比較的安定はするね。」).

The reward command is settled in an ordinary investigation before fullauto
starts: the owner and the agent work out the first round there. From the
round fullauto runs on, the reward and hold-out commands and what they read are in the
lane contract's `forbidden_paths` (the owner:
「てかloopの場合はやっぱ結果が必要か？？？cairnもartexも結果を使っているよな。 Ainvestigateである程度は第一回で詰めてからのスタートが基本だと思うわ。」).

Fullauto is started by the owner's `/inv fullauto` in an investigation
agent's tab, typed apart from `/inv adopt` (the owner:
「だからどちらかというとinvの引数になるかもしれない」, then 「はい」). It lets
the Spec hold `## Fullauto`, as `/inv narrow` lets it hold `## Narrow path`,
and shows the items that section must hold; fullauto starts once the owner
has filled them in (the owner:
「fullautoで必須項目が出て、それを人間がうめたらスタートって感じかな」).
The items: the metric's target value and which way is better; the reward
command, which imports none of the lane's code and scores in a process of
its own the files the lane's code wrote (METR, 2025-06-05; the owner, after
the third bare check: 「はい」), and the paths it reads; a hold-out command and the paths it reads,
which the lane's loop never runs, or that none is needed (the owner, after
the third bare check: 「ok.そもそも必要なのか」, then 「残しておきましょう」); the kinds of act that cannot be undone and a
limit for each. The owner's words for each item are recorded as given. The
bare check reads the section with the rest of the Spec.

The first round is adopted on the owner's `/inv adopt`, and runs as a round
of fullauto would, with the owner there. Before its adoption the agent
measures that each step a round takes runs with no person: the reward
command runs on main and prints a value; every login and key the loop's
commands need is in place, the owner putting in what needs a person; and each
kind of act in `## Fullauto` runs once within its limit. The Spec's
Preconditions record what was measured. The rounds after it run with no
person once its lane has landed (the owner:
「いや、やっぱadopt前提か第一回はある程度実測して（ログイン情報など人間が必要な部分はちゃんと入れて、本当にfullautoで回るか確かめた上で）やるべきだろう」).

Each round has a fresh agent. The kept agent ends with its lane as now, and
when a round's lane has landed an idea row for the next round is recorded and
its investigation is started with no person, the main session being told of
both. The rounds are linked investigations, and the main session that
started the first round is the main session of every later round (the
owner, after the third bare check: 「はい」). (The owner:
「OK.てことは第二回以降は自動でideaが入りそれをinvestigateが自動で入るって感じかね？もちろんmainに通知はされるが。」).

The record of results and the notes are kept under git in the repository the
loop runs on, in a folder of their own for each fullauto under
`docs/fullauto/`, named after the investigation fullauto started in and kept
across its rounds (the owner, asked where: 「はい、docs/fullauto の下で」),
one text file for each record, as
`docs/rows/` and `docs/decisions/units/` hold theirs; no database. The lane's
loop writes them and they land with its PR; the bare check is given a copy,
as it is given `data/processed/`, and so is each round's new agent at its
start (the owner:
「結果と注意点とかは確かに、どう引き継ぐかが難しいな。 reviewが確認できないとあんまり意味ないしね。新しいそれ専用のフォルダを用意するかぁ？cairnとartexはどうやってる?」,
「あーなるほど。じゃあdbの方が良くない？１つのfullautoに対して1dbみたいな。それだと別のfullautoと切り分けができるし」,
then 「はい」 to one file for each record).

A lane runs its experiments in the background, side by side. A fullauto
lane's workers start with background tasks on and
`CLAUDE_CODE_DISABLE_BG_SHELL_PRESSURE_REAP=1`, and with
`BASH_DEFAULT_TIMEOUT_MS` and `BASH_MAX_TIMEOUT_MS` at the largest Claude
Code accepts, idle-nudge keeping other host-run agents' limits (the owner:
「はい」), and `scan` does not end a
worker whose turn ended while background work it started still runs; other
lanes' workers stay as escalation.md item 7 sets them (the owner, asked
after the bare check: 「はい」). (The owner:
「なるほど。てことはうちも作業役を並列で動く機構を作るべきか？」, then 「はい」
to side-by-side experiments in one lane and no parallel workers).

The Supervisor drives the rounds. When a fullauto round's lane has landed it
records the next round's idea row, starts the next round's investigation with
a fresh agent, and tells the main session. Within a round it nudges the
agent when the agent is free and nothing is pending: no message waits for it
and no background work it started still runs. The main session's `/loop`
drives nothing (the owner: 「A」).

Re-measuring is the kept agent's, as one of the lane tests it makes: before
the lane's PR opens, the reward command is run again on the best commit and
its value is checked against the recorded one (the owner:
「再確認は一応keptagentの担当ではあるんだよな。」). The hold-out command
runs in no lane: the next round's agent runs it once on main at its start
and writes its value in its Spec's Preconditions, as lane tests leave the
worktree clean (keep-investigate items 3, 4; the owner, asked after the
second bare check: 「はい」). No rule stops a merge on it; a gap between
the reward and the hold-out is the review's to find (the
owner, asked after the bare check whether review alone guards against
fitting the reward: 「過学習はよくあることだが、それを防ぐのがreviewなんじゃないのかい？」,
「推論はできるがそれを保証する何かがないみたいな感じか」, then 「はい」). The same lane test fails when a file the reward or
hold-out command reads has a hash other than the one `## Fullauto` records,
as `forbidden_paths` sees only git's diff (the owner: 「あい」). That lane test is held
to no fixed time limit; the removal of the lane tests' time limits, with the
Supervisor prompting a check in their place, is a matter of its own for every
investigation, taken up by investigation idle-nudge (the owner:
「laneのテスト上限を撤廃し、その分定期確認を促す設計をinvestigate全体に適用した方が良いと思いました。」, then 「A」).
No fullauto round runs before idle-nudge has landed; until then load-line
S1's limits stand (the owner, asked after the bare check: 「はい」).

A fullauto lane keeps today's reviewer, which reads the code against the
Spec's requirement and Constraints (the owner: 「A」), and also for code
that changes at run time what the reward command does or reads the
hold-out's paths (METR, 2025-06-05;
the owner, after the second bare check: 「はい」).

## Verification

- Test: the owner's `/inv fullauto` shows the items `## Fullauto` must hold,
  and fullauto does not start while any item is unfilled (the owner, on
  these five end-to-end tests: 「はい、その5点で」).
- Test: once fullauto runs, the reward command and the paths it reads are
  in the lane contract's `forbidden_paths`.
- Test: the lane's loop writes one record file for each experiment that
  ends.
- Test: when a fullauto round's lane has landed, the Supervisor records the
  next round's idea row and starts its investigation with a fresh agent.
- Test: the bare check runs on a round's Spec at most five times, and stops
  after a check with no finding.

## Preconditions

Read 2026-12-15 from the investigation baseline of ~/Projects/name-that-llm
(`status.json`, `baseline.md`, `exp/results.md`, the agent's transcript):

- Started 2026-12-14 22:31 JST, still `discussing`; its Spec sets out only
  the TF-IDF LinearSVC pipeline (out-of-fold 0.3319, public leaderboard
  0.342). No lane has opened.
- The score loop ran inside the investigation, outside any lane and outside
  git (`_dev/explore/baseline/exp/`). The best out-of-fold score rose from
  0.3319 to 0.6631. The owner set the target at public leaderboard 0.735
  (「とりあえず目標を0.735に設定しましょう」, 「。LB で 0.735」).
- In about 24 hours the transcript holds 13 one-word go-aheads of the owner
  to a turn ending in a question and 7 requests for progress. After 「はい。私の認証は不要です。0.7まで引き上げてください。」
  the agent still asked for go-aheads.
- Long waits were outside the agent: Colab refused allocations for hours and
  training runs took 45 to 91 minutes.
- Acts that cannot be undone it met: Kaggle submissions (5 a day, 2 final;
  the public leaderboard is seen only through one), the owner's Adaption
  credits, Colab compute units.

Read 2026-12-15 from this repository:

- A Spec is adopted on the owner's `/inv adopt` alone (d-ah-20261210-003837).
  A bare check starts
  only on the owner's `/inv discussed` (d-ah-20261211-002323), and reads the
  other Specs, `data/processed/` and outside sources, not the code
  (d-ah-20261215-173245).
- When a lane closes, its investigation is `ended` and `end` of
  `harness/farm/kept.py` closes its agent's tab; a change to landed work
  takes a new investigation started by the owner's `/main inv`.
- The farm merges a ready lane PR without the owner, except `Owner:` items of
  `## Verification`. A lane round's verdict is `ok` or `changes-needed`
  (harness/workers/scripts/round.py); no metric enters it.
- An act that cannot be undone is done on the owner's word
  (`scripts/investigate.py`; the Constraints of `scripts/investigation-spec.md`).
- A lane contract's `forbidden_paths` (`harness/farm/contract.py`) are
  checked within each round and a change to one is restored
  (docs/specs/forbidden-stop.md).
- A lane's PR opens only after the kept agent's lane tests pass; each is
  limited to 600 s and all to 1,800 s, and `tests.json` past these is refused
  (harness/workers/scripts/lane_tests.py). The baseline's reward runs took
  113 s to 91 minutes.
- Lane workers run with background tasks off (docs/specs/stuck-cmd.md).

Read 2026-12-15 from outside sources:

- karpathy/autoresearch: fixed evaluation the agent may not edit, one metric;
  an improving change is kept as a commit, any other reset.
- AIDE's follow-up (arXiv 2507.02554): choosing by test rather than
  validation score inflates results by 9 to 13 points.
- CAIRN (github.com/oritera/Cairn): workers keep no session and get the whole
  graph per task; "If `Open Intents` is empty, you must propose new intents".
- ARTEX (github.com/BaaRai/ARTEX): a task ends `done` only on a verified
  fact; `closed_hypotheses` are not retried; Turbo accepts approvals by
  itself except what a deny rule matches and persistent changes.
- cairn-ai (github.com/dspaudio/cairn-ai, not the CAIRN the owner named): a
  Stop hook answers `block` while a goal is active; the implementer may not
  change the judge.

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

- Workers that run side by side on one fullauto, as CAIRN's and ARTEX's
  workers claim intents at once (the owner, 2026-12-15: 「はい」).

## Execution notes

Built (lane 1c6043ef-1). `scripts/fullauto.py` holds the `## Fullauto` form (fields `folder`, `target`, `direction`, `reward`, `reward_reads`, `holdout`, `holdout_reads`, `irreversible`, `owner_words`; the reads are `PATH sha256:HASH`), the record files under `docs/fullauto/FOLDER/records/` and the commands `measure`, `cut`, `status`, `reward`, `check`, `finish`, `note`, `hash`. `scripts/fullauto_round.py` holds the round's own steps (`fullauto-discussed`, `fullauto-adopt`, `fullauto-left` through `scripts/inv`) and the Supervisor's `fullauto-next`. `harness/hooks/fullauto_stop.py` is the Stop hook of a fullauto lane's worker, wired by the spawn profile `fullauto`.

- Verified by throwaway scripts, not by permanent tests (the Spec's items are no ground for one): the five Verification items hold in the pieces that can run without herdr: the items shown and the adoption refused while one is unfilled (`fullauto_breaks`), the contract's `forbidden_paths` (`contract_for`), one record file for each experiment (`measure`), and the bare-check cap (`fullauto_refusal`). The step that starts the next round (`fullauto_round.next_round`, the Supervisor's `fullauto-next`) was read through and its parts run (`section_text`, `insert_section`, `next_name`, the gate), but it was not run whole: it needs a herdr pane and a repository with the policy file.
- Premise not found: idle-nudge has no Spec or row in this tree, so "landed" is read as a done row whose Spec is `docs/specs/idle-nudge.md`. Until there is one, no fullauto Spec passes its adoption and no round starts. The lane tests' limits (`lane_tests.py`, 600 s each) are untouched, so the reward re-run of `check` cannot yet fit a reward that runs longer; that waits for idle-nudge, as the Spec says.
- "A candidate not closed" is the lane's judgment against the record; no code reads the candidates out of a Spec's Scope, so the Stop hook ends a worker's loop on target met or on a stop with no new record, not on the list of candidates.
- A fullauto lane's Spec text is read from the commit that added its contract, so a change in the worktree's copy moves neither the target nor the recorded hashes.
- The nudge within a round is the Supervisor watch loop's, for the investigation's own phase (`nudge_wanted`); the kept agent's phase keeps `lane_agent`'s redelivery.
- Fixing review (round 1): `finish` moves only what the lane changes against the selected main: a path the best commit changed in its own lane takes that commit's version, any other path the lane changed takes main's. A best commit already on main (an earlier round's) leaves the lane with main's code and the record files. Before, it set the whole tree to the best commit, and a later round removed what main had gained since, its own idea row and lane record among it (tests/test_fullauto_finish.py).
- In a round the Supervisor started, the `[review] ` messages and the text of `fullauto-discussed` name the agent's own `fullauto-discussed`, `fullauto-adopt` and `fullauto-left` in place of the owner; the decision unit of its adoption gives it as adopted on `fullauto-adopt` with no person; and its adoption is refused while its `## Fullauto` differs from the one the earlier round left (the hash is kept in the round's status).
- The reviewer's and the worker's briefs name code that reads a path of `holdout_reads`. idle-nudge is an adopted investigation of the main checkout whose Spec is `docs/specs/idle-nudge.md`, the path the gate reads.
- Fixing review (round 2): `forbidden_paths` also forbids the script the reward and hold-out commands run (`command_script`: the command's program when it is a path, else its interpreter's first argument that is no option), whether or not `reward_reads` or `holdout_reads` lists it; before, a lane could change the reward script when the owner left it out of the reads (lane test fullauto-forbidden). The merge of main f4ba29196fad keeps both `narrow` (from `/main narrow`) and `fullauto` in `launch` and `brief_text` of `scripts/investigate.py`.
