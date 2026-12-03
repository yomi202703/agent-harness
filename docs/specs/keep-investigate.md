# keep-investigate

## Scope

### The owner's words

All of 2026-12-03, unless another date is given.

- 「あと思いついたことだが、investigate laneはそもそも消さず、mainに3周の連絡を送るのではなくinvestigateに送るのもアリかもって思った。」
  and 「もしかしたら、あのさっきのinvestigatelaneを残す、で１round確認を毎度させるみたいな感じの方が良いのかもね。」
  (items 1 and 2).
- 「barecheckの代替みたいなものと捉えていいだろう。」,
  「テスト実行役を担うでも悪くないと思った。」,
  「テストも正式に行えるつまり正しいテストを作成し実行（propertybasedtesting, e2etestingなど）」
  and 「bareを使うのはコストがかかりすぎだから避けたい」; then 「ok」 to one call a
  lane in principle, in place of a look at every round (items 3 and 4).
- 「3a」: lane reviews and workers' questions go to the investigate agent, and
  every other stop stays with the main session (item 2).
- 「テストが悪いのか本当のバグかを見分ける必要がある。」, then 「1OK」 to item 5.
- 「このテストは永劫残すものであるならかなり大きな負債となる.」 and
  「ずっと保証していると次の大きな実装の時に大量にエラーが出て前に進めなくなるのも事実」,
  then 「2a」 to item 6.
- 「4specを直すって許されるんだっけな？」, then, shown d-ah-20261105-124000,
  「3良い」 to item 7.
- After the review, of an agent that stops without answering: 「1a」 (item 2);
  of measuring the first lanes: 「2まあ入れなくていいや。体感でわかることだ。」
  (`## Non-goals`); and of the two idea rows docs/specs/formal-spec.md left on
  property-based tests and end-to-end runs, t-ah-20261203-185647 and
  t-ah-20261203-185654: 「3a」, this work takes their place (item 3,
  `## Non-goals`).
- Of the six other matters in this investigation's idea row,
  t-ah-20261203-142818: 「正直全部やってもいいんだけどね。」 and
  「ん？いやこのspec内で,ではなく？」, then 「a」 to items 8 to 13. The owner's
  earlier words on them:
  「個人的に、adoptを今後廃止しようと思っている。」 (2026-11-13, item 8);
  of yolo, 「理由は必要性がない、から。」 (item 9);
  「followupsはideaに即時反映で並行的にinvestigateするようにする、で良さそうだなって.」
  and 「followup自体もagentが書くのではなく、ideaを書いてそのinvestigateで書かれたideaはfollowupに自動反映されるみたいな感じが良いだろうね.」
  (item 11);
  「ideaを拾ったりやっぱやめようってしたりをかなり柔軟にできるようにしたいんだよね。」
  (item 12); and 「具体例は書かない、もconstraintsにするべきかもなぁ。。。。」
  (2026-12-01, item 13).
- Of what no test can decide:
  「テストを作る、に関しても絶対に作る、ではなく選べる方が良いかなって思った。たとえばuiデザインとかは正解なんてないからね。私が完璧、と思えたらそうするし、そうでないなら棄却するみたいな.そうでない時はそのinvestigateと詰め、まとまったら再度reviewerに投げるみたいな感じの方が良いと思うんだよね。」;
  「でもテストで決まる部分もあるんだよな。たとえば説明文を入れない、とか」 and
  「外部ツール使って、こういうの！みたいな感じでいうこともあるんだよね。テストは作るだろうがベースがあってやらない制約みたいな部分のためにテストを設けるみたいな感じ？」;
  then 「a」 to item 15.
- Of where an investigation works:
  「ゆくゆくinvestigate laneはworktree切られなくなる,つまり普通にmainと同じ情報を扱えるようになると見込んでいる」
  (2026-12-01); then, told that this Spec left investigations in worktrees,
  「でもworktreeなしでmainと同じもの見ないとできない判断って結構あると思うんだけど」
  and 「a」 to item 14.
- Of how the owner's go-ahead takes effect:
  「statusを変える、が正解だ。　新しいstatusを設ける必要がある。できるだけagentによる操作ではなくスクリプトによる自動化が良い」;
  「settledってじゃあもう必要ないのか？」; and, asked whether an approved Spec is
  adopted once a review finds nothing (a) or once one review has completed (b),
  「a. レビューが0件になったら自動採用（あなたがコマンド打たずにstatusが勝手に変更される）見たいな仕様は可能?」
  (item 8). It takes up an earlier thought:
  「adoptの時にチェックまで流してエスカレーションならinvestigateが直して再度bareみたいな流れまで考えていた気がするわ」.

### Aim

The agent that worked a Spec out with the owner stays in its tab until the
Spec's lane closes. It answers what the lane asks about the Spec, and tests the
finished work once against the owner's words and the Spec before the PR opens.
What no test can decide, as whether a design is good, the owner judges by
looking at it. The owner judges from use whether that is worth its cost. The
repository's common check cannot show that a live agent is reached and its tab
closed; the first lane adopted after this work lands shows both, and an item
that does not reach the agent is seen in the main session (row T68).

Before that, the owner meets an investigation only in its agent's tab, and the
agent works in the main checkout, where it sees what a main session sees. One
word there has the Spec reviewed, corrected, adopted and its lane opened
without another command. Ideas are recorded, taken up and put back without
losing them.

In this Spec, the *kept agent* is the investigate agent of the investigation
whose adoption opened the lane, and the *lane tests* are the tests it makes
for that lane.

### The kept agent

1. **The tab stays after adoption.** Adoption goes from the admission straight
   to the lane's contract. The `close-tab` command and `close_tab` of
   `harness/farm/adopt.py`, and `on_adopt_close_tab` of
   `harness/supervisor/farm.py`, are removed; an `adopt-close-tab` step the
   Supervisor still holds when the work lands goes on as the contract step.
   - The investigation's `status.json` names the lane its agent is kept for.
     Only a lane opened before this work lands, or whose agent's tab an adoption
     step had closed by then, has none, and it runs as today. An
     adopted row has one lane, since `harness/farm/close_lane.py` closes none whose
     row has not ended.
   - The owner can go on talking to the kept agent. In the lane's
     worktree it changes nothing but the Spec, through item 7, and what running
     the work to show it writes there (item 15).
   - `investigate.py tell` keeps working after adoption.
   - The tab closes when the lane closes, whether it landed, was abandoned or
     its row was dropped, and before anything checks whether a process holds
     the worktree (`harness/farm/row_material.py`, `remove_completed_lane`
     among others), since the process of an
     agent started in that worktree (item 14) holds it. The ledger entry
     is first bound to the agent's live session as `bind_session` of
     `scripts/investigate.py` does before a delivery, so that an agent
     resumed in another pane, or after a reboot, is closed too. A tab that
     cannot be shown to be the agent's is left open and named in the report
     of what the cleanup kept.

2. **What goes to the kept agent.** Four kinds of ESCALATION item of its lane
   go to the kept agent and not to the main session: the lane review that
   `review_due` of `harness/supervisor/farm.py` raises each third round that
   ended with open items; a worker's question that its answer resumes
   (`needs_decision`); the stop for a correction of the Spec (item 7); and the
   items of rows T1, T3, T6, T7, T9 and T14. Every other item goes to the main
   session as today: a `blocked` worker, a round stopped by a usage limit, a
   tool error or a reboot, a refused round, a failed step, and `LANDED`.
   - The Supervisor delivers the item into the agent's tab, bound as in item
     1, as a message that begins with `[lane] ` and holds the item's text, the
     `supervisor.py answer` command with its id, and what the agent does for
     that kind of item. So an agent whose brief is older than this work can
     act on it.
   - The answer does what an answer to that item does today. The agent decides
     whether the owner's words and the Spec settle the matter, and otherwise
     asks the owner in its tab before it answers. The lane stays stopped
     meanwhile.
   - The agent sets `escalation` in each turn that ends with a question about an
     item open to the owner. What happens to an item it does not answer is in
     `### States of an item for the kept agent`.
   - `scripts/status_view.py` shows an item that is with a kept agent as
     waiting for that investigation's agent, and not for the main session.

### The lane tests

3. **The request.** A round is *ready* when it is done as today: on the
   reviewer's last commit the reviewer's verdict is ok, the common check
   passed, the worktree is clean, no item is open and no stop
   for a correction of the Spec is wanted (row T17). The kept agent is asked for
   the lane tests as row T1 says.
   - The agent makes property-based tests and end-to-end tests of what the
     owner's words and the Spec ask for. It reads the code as far as a test
     needs.
   - A test rests on a *ground*: a passage of the owner's words or of the Spec,
     a row of a state transition table included. What the Spec leaves to the
     owner's eye (item 15) is no ground.
   - The tests are in `lane-tests/` of the investigation's directory in the main
     checkout, `_dev/explore/NAME/`, outside the worktree, in any language.
     `tests.json` there lists each test's id, its ground, quoted, what that
     ground expects, its command, run in the worktree and passing with exit
     status 0, and its time limit. A limit is at most 10 minutes, and all limits
     together at most 30. The agent changes them only while the lane is stopped
     at an item.
   - A test gives the same result each time it runs on the same commit, so a
     property-based test fixes its seed. It leaves the worktree clean (item 4).
     It keeps to what the investigation's experiments may do with the linked
     credentials and data: no deploy, no change to a production system and no
     act that cannot be undone.
   - A list may hold no test, with the reason: the work has nothing such a test
     can run, or the owner wants the PR without them.
   - The agent runs the tests with `investigate.py lane-tests --name NAME`, and
     sorts their failures (item 5) before it answers. The command starts a run
     as a round does it (item 4) in the background, as `checking` starts a
     review, and each test's result is delivered to whoever the item is with
     when the run ends. It starts one only while the lane is stopped at an item
     of the table `### States of a lane's tests` and no other run goes on: no
     worker is then at work in the worktree, which holds no worker's
     uncommitted change. It holds `queue_lock` from that check until the run is
     recorded, so no answer comes between.
   - When the request is with the main session (item 2), that session asks the
     owner whether to make the tests there or to open the PR without them, and
     leaves a list either way.

4. **The runs.** `harness/workers/scripts/round.py` runs the lane tests without
   the kept agent on every ready round of a lane in the state `made`, rounds
   that rejoin main included, after the common check and on the commit it
   judged. Each run first replaces `_dev/explore/lane-tests/` of the worktree,
   which git ignores, with the tests of item 3, and runs them from there, so a
   worker's edit of a lane test has no effect. A test that passes its time
   limit is stopped and has failed. So has one after which the worktree is not
   clean. Each run puts the worktree back to the lane's last commit before its
   first test and after each one. After a run was killed or the owner was shown
   the work (item 15), the next round or run of the lane does so before
   anything else, whether it takes up the killed one or starts anew. A failed
   test that becomes an open item gives its id, ground, expected result,
   command and output.

5. **A wrong test or a real bug.** Before it answers the item of row T1, T3, T6
   or T9, the kept agent sorts each failure of the lane tests:
   - the ground does not ask for what the test checks, or the test is
     miswritten: it corrects or removes the test;
   - the behaviour contradicts the ground: a real bug, so the test stays and
     its failure reaches the fixing reviewer as an open item;
   - the ground does not settle which: it asks the owner, and then corrects
     the test, keeps it or amends the Spec (item 7).

   A test that first fails on a later round goes to the fixing reviewer
   unsorted (row T10). `FIXING_REVIEWER` of
   `harness/workers/scripts/_common.py` tells the reviewer to fix a failed lane
   test as a real bug without a reproducing test of its own, and not to edit,
   delete or weaken a lane test. A reviewer that holds a lane test to be wrong
   returns it: it closes the item as `wrong` or `out of scope` with its reason,
   for which no passing test is asked. The kept agent sorts a returned test
   again when row T9 hands it over, and its answer on a test it keeps reaches
   the lane's later reviewers.

6. **How long a lane test lives.** Lane tests show that the work met its Spec
   when it entered main, and nothing after that. They end with the lane (row
   T15), and no lane test reaches main, except that one that found a real bug
   may be kept as a regression guard under the rule `FIXING_REVIEWER` already
   has for a kept test (a failing run before the fix, a passing one after it,
   and its line in `EVIDENCE.jsonl`).

### States of a lane's tests

Every event is about one lane. *Tests answered* is the answer to the item of
row T1, T3, T6 or T9, from whoever the item is with. *Look answered* is the
answer to that of row T7 or T14. When a look is *due* is in item 15.

| row | current state | event | condition | next state | action |
| --- | --- | --- | --- | --- | --- |
| T1 | none | ready round | the lane has a kept agent | asked | the round stops before its PR opens; an item asks for the lane tests (item 3) |
| T2 | none | ready round | otherwise | none | the PR opens, as today |
| T3 | asked | tests answered | `tests.json` is missing or breaks item 3's form | asked | the lane stays stopped; a new item says what is wrong |
| T4 | asked | tests answered | the Spec was amended since the round stopped (item 7) | made | the round ends with the amendment as its open item |
| T5 | asked | tests answered | otherwise | made | the stopped round goes on as a ready round |
| T6 | made | ready round | `tests.json` is missing or breaks item 3's form | asked | the round stops before its PR opens; an item says what is wrong |
| T7 | made | ready round | every listed test passes, or the list holds none, and a look is due | shown | the round stops before its PR opens; an item asks the agent to show the owner the work |
| T8 | made | ready round | every listed test passes, or the list holds none | made | the PR opens |
| T9 | made | ready round | a failed test was returned (item 5) and not sorted since | asked | the round stops before its PR opens; an item holds every failed test and the reviewer's reasons |
| T10 | made | ready round | otherwise | made | the round ends with the failed tests as its open items |
| T11 | shown | look answered | the Spec was amended since the round stopped (item 7) | made | the round ends with the amendment as its open item |
| T12 | shown | look answered | the lane tests were changed since the round stopped | made | the stopped round goes on as a ready round |
| T13 | shown | look answered | the owner has accepted the commit the round stopped at | made | the worktree is put back as item 4 says, and the PR opens |
| T14 | shown | look answered | otherwise | shown | the lane stays stopped; a new item says that the work is neither accepted nor the Spec amended |
| T15 | none, asked, made, shown | the lane closes | — | ended | the tests go with the worktree and the investigation's directory |
| T16 | none, asked, made, shown, ended | * | — | unchanged | none |

A round that ends by T4, T10 or T11 counts towards the lane review as any round
with open items does, so a lane that never satisfies a test is stopped and
read.

### The Spec during the lane

7. **The owner can have the adopted Spec corrected.** When the Spec proves
   wrong, the kept agent puts the change to the owner in its tab. After the
   owner agrees, it runs
   `investigate.py amend --name NAME --spec FILE --words TEXT`, FILE being the
   whole changed Spec and TEXT the owner's words. This carries out
   d-ah-20261105-124000. A main session that has an item in the agent's place
   (row T67) does the same. No tool checks that the words are the owner's.
   - The command commits on the lane's branch the Spec and a decision unit that
     quotes the words and gives the new text's hash, and nothing else. It
     applies the Spec form check, the rewriting of home paths and, in a
     repository with a hosting service, the leak scan that an admission
     applies.
   - It refuses a change to `## Follow-ups`, whose items are idea rows by then,
     to `## Next step of`, or to the Constraints of
     `scripts/investigation-spec.md`. The worker's `## Execution notes` stay as
     they are: in the commit as the branch has them, and in the worktree's
     file, whose other text becomes the amended one, as that file has them,
     uncommitted notes included.
   - It amends only while the lane is stopped at a pending item whose answer
     starts or resumes a round of the lane, whoever the item is with, so that a
     round always follows an amendment. It holds the lock under which an answer
     is recorded (`queue_lock` of `scripts/todo_v3.py`) from that check until
     its commit, so an answer given meanwhile takes effect on the amended Spec.
   - Run while a round of the lane runs, it amends nothing and asks for a stop,
     as `### States of a stop for a correction` says.
   - While a run of `investigate.py lane-tests` goes on, or an answer has been
     given and its round has not started, it refuses and says to run it again
     after that. When the PR is open, no round
     runs and the lane is stopped at no such item, it refuses and says that the
     change takes a Spec of its own under a new name. At any other time it
     refuses, names what the lane waits for, and says to run it again after that.
   - `validate_lane` and `notes_only_issue` of `scripts/todo_v3.py` and
     `admission_file_issues` of `harness/farm/integrate.py` judge the lane by
     its latest amendment where they now judge it by its admission commit.
   - Each worker of the lane that starts or is resumed after an amendment is told
     what was amended. An amendment is an open item of the lane until a fixing
     reviewer that started after it has reported, so a round resumed in the middle
     of its reviewer's work does not end ready. No review of the investigation
     runs for it.
   - The agent brings the lane tests whose ground changed into line before the
     lane goes on: before it answers, or, when the item is with the main
     session, before it runs the command.

### States of a stop for a correction

Every event is about one lane with a kept agent.

| row | current state | event | condition | next state | action |
| --- | --- | --- | --- | --- | --- |
| T17 | none | `amend` is run while a round runs | — | wanted | it says that the lane stops when the round ends, and to run it again then |
| T18 | wanted | the round ends | it stops at another item | wanted | none |
| T19 | wanted | the round ends | otherwise | stopped | no other round starts and no PR opens; an item tells the agent to run `amend` again |
| T20 | wanted | the Spec is amended | — | none | none |
| T21 | stopped | the item is answered | the Spec was amended since the round ended | none | the next round starts with the amendment as an open item |
| T22 | stopped | the item is answered | otherwise | none | the lane goes on as it would have without the stop |
| T23 | none, wanted, stopped | the lane closes | — | ended | none |
| T24 | none, wanted, stopped, ended | * | — | unchanged | none |

### The investigation

8. **The owner's go-ahead is a state, and scripts do the rest.** The agent sets
   one of four states with `investigate.py state --name NAME STATE`:
   - `escalation`, when it waits for the owner: for an answer, or for the word
     to go ahead;
   - `checking`, to have the Spec reviewed before the owner has said to go
     ahead, when it does so today;
   - `approved`, with `--words TEXT`, when the owner has said to go ahead, at
     any time, before the first review included. TEXT is the owner's words;
   - `stopped`, when the owner has said to give the investigation up (item 12).

   `settled` is removed, with `settled_refusal` and what the agent's brief says
   of it. A `status.json` that holds it is read as `escalation`, and an agent
   with an older brief that still runs `state --name NAME settled` is refused
   with a message that names the four states and when each is set.

   Once `approved` is set, the review, the adoption and the opening of the lane
   follow without a further command of the agent or the owner, as the table
   below says.
   - The findings of a review under `approved` reach the agent with what it
     does about them. It settles each by changing the Spec so that a fresh
     reader does not raise it again, and asks the owner only where the answer
     changes what the owner gets. An exclusion the owner decides goes into `##
     Non-goals`. The end of its turn starts the next review (row T39).
   - To ask the owner, or when the owner says to wait, it sets `escalation`,
     which ends the approval. When the owner has answered and not taken the
     go-ahead back, the agent sets `approved` again with the same words.
   - When a refusal's cause was outside the Spec and is gone, the agent sets
     `approved` again without changing the Spec (row T45).
   - A refused adoption, a failed leak scan's report included, reaches the agent
     whole in place of the origin session (row T47). A failed step of it goes to
     the main session as today, and the state stays.
   - The agent never sets `approved` on its own judgment. A main session sets it
     with the same command when the owner says to go ahead there, so an
     investigation whose agent's brief is older than this work can be approved
     too; each message that reaches the agent says what it does next.

   These are replaced:
   - the skill `adopt` is removed: `skills/adopt/`, its entry in
     `registry.toml` and its name in `scripts/non_grill_inventory.py`. The
     installed links to it outside the tree then lead nowhere and load nothing.
     So is the `adopt` command of `scripts/investigate.py`; what it hands the
     Supervisor is handed over by the script that reaches row T31, T34, T38 or T45;
   - `todo_v3.py admit --adopt-args` gives way to `--words`, and the
     admission's decision unit gives the owner's words as its basis. For an
     adoption the Supervisor already holds when this work lands, the words are
     `/adopt` and the arguments it was handed over with. `admit` of a new Spec,
     and `adoption_refusal` of `scripts/investigate.py`, ask for the condition
     of row T31 in place of one completed review;
   - the row's origin session, which the lane's notices reach, is the main
     session that started the investigation, in place of the one that ran the
     adoption. `start` records it in `status.json`; for an investigation
     started before this work it is the session the Supervisor's registry names
     as having started the agent.

9. **yolo is removed.** No row is made yolo, and the farm merges no hosted PR
   because of it: the owner merges every hosted lane PR, and the farm still
   merges every ready local one. `YOLO_WORD`, the `yolo` parameter of `admit`
   and the branches that read the field in `scripts/todo_v3.py`, and `yolo_row`
   and its use in `harness/farm/integrate.py`, its docstring's mention
   included, are removed. A state record already written that holds `yolo` is
   still read, and the field has no effect, for an open lane's row too.

10. **An investigation's name is new.** `investigate.py start` refuses a name
    whose `docs/specs/NAME.md` the selected main or an open lane of the
    repository holds, before it makes anything, and says that a change to
    landed work takes a Spec of its own under a new name, and, when the name's
    lane is open and has a kept agent, that the Spec is corrected through it
    (item 7). The code by which `start` and `state` take up a Spec that already
    exists is removed. Today such an investigation starts and only its adoption
    is refused, as `admit` takes a new Spec only into an idea row and never
    reopens a finished row.

11. **A follow-up is an idea row from the moment it is decided.** When the
    owner decides on later work, the agent runs `investigate.py follow-up
    --name NAME --text TEXT`. It records an idea row holding `From
    docs/specs/NAME.md: TEXT`, landed on main as `todo_v3.py idea` lands one,
    and writes the item `- ID: TEXT` into the Spec's `## Follow-ups`, making
    the heading when there is none. So the row can be investigated, merged or
    dropped at once, whatever becomes of this investigation.
    - `investigate.py follow-up --name NAME --remove ID` takes the item out of
      the Spec and drops the row while it is an idea that no investigation has
      taken up. Otherwise it leaves the row and says what became of it.
    - The agent writes `## Follow-ups` only through this command, and TEXT can
      be understood without the Spec, which is not on main until its lane
      lands.
    - `admit` makes no row of an item that begins with the id of a row this
      command recorded. It still makes one of any other item, so a Spec whose
      agent wrote its items by hand loses none.
    - Run again with the same TEXT, as after a failure between the two writes,
      it records no second row and writes the item when it is missing. When the
      row it recorded before has been dropped, it records a new one, whose item
      takes the place of the old one's.
    - In the states *adopting* and *adopted* the command does to the row what
      it does before, with `--text` and with `--remove`, and leaves the Spec as
      it is.

12. **An idea can be put back.**
    - `investigate.py state --name NAME stopped [--summary TEXT]` ends an
      investigation, as rows T51 and T52 say, and keeps its idea row as an
      idea. The Supervisor does it, so the agent can set it from its own tab:
      it ends a running review, closes the tab and removes
      `_dev/explore/NAME/`, the draft Spec with it, and the worktree and branch
      when there are any, as the drop of the row does today. TEXT, what the
      owner wants kept of what the investigation learned, is then added to the
      idea row as `todo_v3.py merge` adds a summary. The admission of an
      adoption that failed after it (row T52) is only on that branch and goes
      with it, so main's idea row was never anything else. A contract already
      written for the lane is removed too. What cannot be removed is kept and
      reported as a drop's is, and the result reaches the session that started
      the investigation. Until the removal has ended, `investigate.py start`
      refuses the name and the idea row.
    - `todo_v3.py reopen --row ID --reason TEXT` makes a dropped row that never
      held a Spec an idea row again, by a new state record that reaches main as
      a drop's does. It refuses a row that was merged into another, naming that
      one, a row that held a Spec, and a row whose material is still being
      removed.
    - An idea is still taken up only by the owner's `/investigate NAME`.

13. **No illustrative examples in a Spec.** The Constraints of
    `scripts/investigation-spec.md` gain: "The Spec writes no illustrative
    example: no made-up value, path, name or text that stands for a kind of
    thing. What the Spec rests on is not an example: a real path, observed
    output, the owner's words, the id of a record." It binds Specs started after
    this work lands, and no understanding file of a main session.

14. **An investigation works in the main checkout.** `investigate.py start`
    makes no branch and no worktree. The agent's tab starts in the repository's
    main checkout, so the agent reads its current commit, its uncommitted
    changes and its gitignored files, the records of lanes' rounds among them.
    - The draft Spec is `_dev/explore/NAME/NAME.md` of the main checkout, which
      git ignores. `start` writes it from `scripts/investigation-spec.md`, and
      the agent, the review, the form check and `follow-up` read or write it
      there. From the lane's opening the
      Spec is the one on the lane's branch, and the draft is removed. A draft
      changed after the adoption copied it is kept instead, and the message of row
      T48 names the difference, which the agent brings in with `amend` (item 7).
    - The agent changes nothing in the main checkout outside
      `_dev/explore/NAME/` and, apart from the commands of this Spec, writes
      nothing to its git. What its brief says of linked inputs and credentials
      (`LINK_RULES`) it says of the main checkout's own. An experiment that
      changes files of the repository runs in a clone the agent makes under
      `_dev/explore/NAME/`.
    - `harness/hooks/spec_guard.py` refuses, in an investigate agent's session,
      each write it recognises to any other path of the main checkout the
      session started in, whichever repository that is. It knows the agent by
      the session id in the ledger entry of `_dev/explore/NAME/herdr/`. Its
      exception for an agent that edits `docs/specs/NAME.md` is removed. A
      write it does not recognise, and any write of an agent that runs on
      Codex, where the guard is not registered, is ruled out by the brief
      alone.
    - Adoption makes the branch `investigate/NAME` and the worktree
      `investigate-NAME`, from the selected main as it is then, and writes the
      draft there as `docs/specs/NAME.md`: the step `worktree` of
      `harness/farm/adopt.py`, in place of `merge`. `status.json` names them from
      then on, and the admission and the lane's opening go on as today. The
      gitignored paths of the main checkout are linked into the worktree when each
      of the lane's workers starts, as today, so before any lane test runs. A
      refused adoption removes both, and a failed step keeps them for its
      retry.
    - `start` refuses a name whose `_dev/explore/NAME/` exists, as today, or whose
      branch `investigate/NAME` or worktree path does.
    - Closing the agent's tab does not report changes of the main checkout as
      the agent's (`reader_wrote` of `harness/workers/scripts/cleanup.py`). The
      agent's transcript is among those of the main checkout's sessions, and
      stays when the investigation's material is removed.
    - An investigation that has a worktree when this work lands goes on in it,
      with its draft there, which `spec_guard.py` does not guard, as it is not
      in the main checkout; and its adoption merges the selected main into its
      branch as today.

### What the owner judges

15. **What only the owner can judge, the owner looks at.** In the investigation
    the agent sorts what the owner wants: what a test can decide, what the work
    must not do included, and what only the owner's eye can. It shows the owner
    the sorting, and after the owner agrees writes the second kind, and only
    it, as a list under the heading `### Judged by the owner` in the Spec's
    `## Scope`. A Spec without that heading never stops a lane for a look.
    - A *reference* is what the owner hands over to show what is wanted, as a
      picture from another tool. The agent saves it, or a picture of it when it is
      a web page, in `_dev/explore/NAME/references/` of the main checkout. A round
      puts a copy of that directory at `_dev/explore/references/` of the worktree,
      which git ignores, before each of its workers starts. The list names a
      reference by the path of its copy and says in words what of it is wanted. A
      name with no file in the investigation's `references/` is a break of the Spec
      form for `state` and `amend`.
    - A look is due when the Spec has the heading and one of these holds: the owner
      has accepted no commit of the lane; the list under the heading differs from
      that of the last accepted commit; or a commit since that one, other than an
      amendment's (item 7), changes a file other than the Spec. A merge of main
      that a script made without a conflict is no such commit.
    - For a look the agent runs the work from the lane's worktree, shows it to
      the owner in its tab or where the owner can open it, beside the
      references, and ends what it started before it answers the item.
    - When the owner accepts the work, the agent runs `investigate.py accept
      --name NAME --words TEXT`, TEXT being the owner's words, which records
      them with the lane's last commit, and then answers. It runs only while
      the lane is stopped at the item of row T7 or T14. A main session that has
      the item in the agent's place shows the work and does the same.
    - When the owner does not, the agent works out with the owner what is to
      change, and answers after it has passed that on to the fixing reviewer in one
      of two ways. Where the Spec already asks for it and a test can decide it, the
      agent adds the lane test that shows it (row T12). Otherwise it amends the
      Spec (item 7, row T11); where the list already asks for what the owner finds
      missing, the amendment adds in the owner's words what the work still lacks.
      What a test can decide of an amendment also becomes a lane test. The owner is
      then shown the result, and nothing limits how often this goes round.
    - The fixing reviewer (`FIXING_REVIEWER`) holds the work against the
      references and leaves to the owner whether it pleases. The Spec writing
      rules of `scripts/investigate.py` describe the heading, and
      `harness/barecheck/reference/checklist.md` says that what stands under it
      is verified by the owner's look, so that it has no measurable criterion
      is no finding.

### States of an investigation



`status.json` holds the state. `escalation`, `checking`, `approved` and
`stopped` as events are the agent's or a main session's `state` command;
`approved` takes the investigation through the states *reviewing*, *fixing* and
*adopting*. A command other than `state` is no event of this table. *This text*
is the Spec as it stands at the event. A review whose process is gone without a
result, as after a reboot, has ended and failed. An investigation whose
adoption the Supervisor holds when this work lands is in *adopting*, and one
whose lane has opened is in *adopted*, whatever its `status.json` says. A
message for the agent that cannot be delivered goes to the session that started
the investigation. In *fixing*, a turn of the agent ends when the turn that
took in the last message sent to it does.

| row | current state | event | condition | next state | action |
| --- | --- | --- | --- | --- | --- |
| T25 | escalation | `checking` | this text breaks the Spec form | unchanged | it names the breaks |
| T26 | escalation | `checking` | the last completed review did not read this text, or there is none | checking | a review starts |
| T27 | escalation | `checking` | otherwise | unchanged | it says that this text is reviewed |
| T28 | checking | the review ends | — | escalation | its result goes to the agent, as today |
| T29 | checking | `approved` | — | reviewing | the running review goes on |
| T30 | escalation | `approved` | this text breaks the Spec form | unchanged | it names the breaks |
| T31 | escalation | `approved` | the last completed review read this text and found nothing | adopting | the Supervisor is handed the adoption |
| T32 | escalation | `approved` | the last completed review read this text | fixing | its findings go to the agent |
| T33 | escalation | `approved` | otherwise | reviewing | a review starts |
| T34 | reviewing | the review ends | it read this text and found nothing | adopting | the Supervisor is handed the adoption |
| T35 | reviewing | the review ends | it failed | escalation | each attempt's reason goes to the agent, which tells the owner |
| T36 | reviewing | the review ends | it found nothing in an earlier text, and this text keeps the Spec form | reviewing | a review starts |
| T37 | reviewing | the review ends | otherwise | fixing | its findings, or the breaks of the form, go to the agent |
| T38 | fixing | a turn of the agent ends | the last completed review read this text and found nothing, and no adoption of this text was refused | adopting | the Supervisor is handed the adoption |
| T39 | fixing | a turn of the agent ends | no usage limit or error stopped the turn, and this text differs from the one the last review read and keeps the Spec form | reviewing | a review starts |
| T40 | fixing | a turn of the agent ends | the agent has not been told again since it entered `fixing` | fixing | it is told again what it was told, with any breaks of the form, after the reset when a usage limit stopped it |
| T41 | fixing | a turn of the agent ends | otherwise | escalation | the session that started the investigation is told that the agent stopped |
| T42 | fixing | a delivery to the agent fails, or its session has ended | — | escalation | as in row T41 |
| T43 | reviewing | `escalation` | — | checking | the review goes on |
| T44 | fixing | `escalation` | — | escalation | none |
| T45 | fixing | `approved` | the last completed review read this text and found nothing | adopting | the Supervisor is handed the adoption |
| T46 | fixing | `approved` | otherwise | fixing | it says that the next review starts at the end of a turn that has changed the Spec |
| T47 | adopting | the adoption is refused | — | fixing | the refusal goes to the agent |
| T48 | adopting | the lane opens | — | adopted | the agent is told that it is the lane's kept agent (item 1) |
| T49 | escalation, checking | `escalation` | — | unchanged | none |
| T50 | adopted | `escalation` | — | unchanged | it counts for the turn it is set in, and for no later one (row T58) |
| T51 | escalation, checking, reviewing, fixing | `stopped` | — | ended | item 12 |
| T52 | adopting | `stopped` | a step of the adoption has failed and waits for an answer | ended | item 12; the failed step's item is closed |
| T53 | adopting | `stopped` | otherwise | adopting | it is refused, and says that the adoption is under way |
| T54 | escalation, checking, reviewing, fixing, adopting | the idea row is dropped | — | ended | the material is removed, as today |
| T55 | adopted | the lane closes | — | ended | the tab closes (item 1) |
| T56 | escalation, checking, reviewing, fixing, adopting, adopted, ended | * | — | unchanged | a `state` command is refused, and says why and what comes next; nothing else happens |

### States of an item for the kept agent

Every event is about one item of item 2. *Turn ends* is the end, with the item
unanswered, of the turn that took in the last delivery of the item or of a
result of its tests, or of a later one. *Testing* is a run of the lane tests
that `investigate.py lane-tests` started; one whose process is gone without a
result has ended, and its result says so. *The agent is gone* when a delivery
to it fails or its session has ended.

| row | current state | event | condition | next state | action |
| --- | --- | --- | --- | --- | --- |
| T57 | new | the item is raised | — | delivered | it is delivered into the agent's tab |
| T58 | delivered, held, asked, again, testing | turn ends | `escalation` was set in that turn | asked | none |
| T59 | delivered, asked, again | turn ends | testing goes on | testing | none |
| T60 | delivered, asked | turn ends | a usage limit stopped it | held | none |
| T61 | delivered, asked | turn ends | otherwise | again | it is delivered again |
| T62 | held | turn ends | otherwise | held | none |
| T63 | testing | turn ends | otherwise | testing | none |
| T64 | testing | testing ends | — | delivered | its result is delivered into the agent's tab (item 3) |
| T65 | delivered, held, asked, again, main | testing ends | — | unchanged | its result is delivered to the agent, or in *main* to the main session (item 3) |
| T66 | held | the limit resets | — | again | it is delivered again |
| T67 | again | turn ends | otherwise | main | it goes to the main session, whose notice says that it answers in the agent's place |
| T68 | delivered, held, asked, again, testing | the agent is gone | — | main | as in row T67 |
| T69 | delivered, held, asked, again, testing, main | the item is answered | testing goes on | unchanged | the answer is refused, and says to answer when the run has ended |
| T70 | delivered, held, asked, again, testing, main | the item is answered | otherwise | ended | the answer takes effect, whoever of the two gave it |
| T71 | delivered, held, asked, again, testing, main | the lane closes | — | ended | a run of the lane tests is ended first |
| T72 | new, delivered, held, asked, again, testing, main, ended | * | — | unchanged | none; a second answer is refused, as today |

### Text and records

16. **The agent's brief.** `ROLE` of `scripts/investigate.py` tells the agent
    what items 1, 2, 3, 5, 7, 8, 11, 12, 14 and 15 ask of it. That file's
    docstring and those of `harness/farm/adopt.py`,
    `harness/farm/close_lane.py` and `scripts/land_records.py`, with the
    comments and messages of `harness/hooks/spec_guard.py`,
    `scripts/status_view.py` and `scripts/todo_v3.py`, no longer name `/adopt`
    or say that adoption closes the tab. Those of `scripts/investigate.py`,
    `harness/farm/adopt.py`, `harness/farm/open_lane.py`,
    `harness/farm/row_material.py`, `harness/hooks/spec_guard.py`,
    `harness/hooks/main_commit_guard.py` and `harness/config/hooks.toml` no
    longer say that an investigation has a worktree before its adoption.

17. **Documents.**
    - `skills/investigate/SKILL.md`, with the copy of its text in
      `skills/investigate/scripts/script_ownership.json`: adoption by the
      owner's go-ahead, the tab that stays until the lane closes, the states, a
      name that must be new, and the main checkout as the place of work.
    - `README.md`: in `Repository setup`, that an investigation's worktree no
      longer gets the linked paths at its start; in `Resident Supervisor`,
      which items go to the kept agent and that a lane with one opens its PR
      after the lane tests and, where the Spec asks for one, the owner's look;
      in `Moving from the launchd-run Supervisor`, adoption in place of
      `/adopt`.

18. **Decision units.** One for each of the following, its provenance naming the
    owner's words, and its relations following
    `~/harness/agent-harness/harness/global/reference/governance-decisions.md`:
    - the investigate agent stays until its lane closes, and lane reviews and
      workers' questions go to it: partly supersedes d-ah-20261111-154628
      (docs/specs/branch-lanes.md item 4, adoption closes the tab),
      d-ah-20261129-173758 (docs/specs/farm-rebuild.md, the same step),
      d-ah-20261110-150140 (docs/specs/lane-review.md, the main session
      reviews the lane), d-ah-20261019-012754 (whoever handles the lane's
      escalations is the main session) and d-ah-20261115-025440 (the main
      session answers a worker's question);
    - the kept agent tests a lane's finished work once: partly supersedes
      d-ah-20261203-135445 (no agent but the writer and the fixing reviewer
      reads a lane's work, and what a round needs to be done);
    - lane tests end with their lane: constrained by d-ah-20261108-054540,
      d-ah-20261014-120258 (tests made from Specs had outgrown the check) and
      d-ah-20261114-035219 (a test leaves main only by a change that names its
      removal);
    - how an adopted Spec is amended: enabled by d-ah-20261105-124000;
    - what only the owner can judge is shown to the owner before the PR opens,
      and is changed through an amendment until the owner accepts it: enabled
      by d-ah-20261105-124000;
    - the owner's go-ahead is a state that scripts carry to the lane once a
      review of the text finds nothing, in place of `/adopt` and `settled`:
      supersedes d-ah-20261129-145526 (`skills/adopt/SKILL.md` is left as it
      is) and partly d-ah-20261115-025441 (how the arguments of `/adopt` reach
      the tools), d-ah-20261203-190208 (one completed review is enough for
      adoption) and d-ah-20261202-180344 (docs/specs/settled.md, the state
      `settled`);
    - yolo is removed: partly supersedes d-ah-20261111-124815 (a yolo row's PR
      lands without the owner's merge) and d-ah-20261129-151152 (the yolo row
      stays), and supersedes d-ah-20261113-171916 (docs/specs/yolomode.md);
    - an investigation's name is new: supersedes d-ah-20261105-124214;
    - a follow-up is an idea row when it is decided: partly supersedes
      d-ah-20261203-003327 (docs/specs/row-queue.md item 1, the rows are made on
      adoption);
    - a dropped idea can be reopened and an investigation stopped with its idea
      kept: partly supersedes d-ah-20261011-142414 (a dropped row is never
      reopened);
    - an investigation works in the main checkout until its adoption: partly
      supersedes d-ah-20261111-154628 (docs/specs/branch-lanes.md items 1 to 3,
      the branch and worktree are made at the start), d-ah-20261201-140445 (an
      investigation's worktree is linked when it starts), d-ah-20261201-141153
      (the inputs reach the agent as links) and d-ah-20261107-040043 (which
      writes `spec-guard` refuses);
    - a Spec writes no illustrative examples.

### Alternatives considered

- The agent looks at every round, the owner's first thought: left out for its
  cost ([M2], [M3]).
- A fresh agent for each test stage: it would not hold the conversation with
  the owner, which is where a test's ground is.
- The lane review is removed, as the tests check the work: it stays, since
  only it ends a lane whose common check keeps failing, or whose writer never
  satisfies a test ([M4]).
- The lane tests stay on main as a standing guarantee of the Spec: the owner's
  words above, and the suites that had to be deleted on 2026-11-08
  (d-ah-20261108-054540).
- The owner chooses tests or a look for a whole lane: a design has both kinds of
  requirement, as a limit on text beside a look that is wanted.
- A test compares the work with a reference picture: being the same in each
  pixel does not show that a design is good.
- A Spec is adopted once a review finds nothing, without the owner's go-ahead:
  the owner may still have work to add, as in this investigation, where items 8
  to 13 came in after its Spec had been `settled`.
- An approved Spec is adopted with findings open, one review having completed: a
  fault known before the lane would be built in.
- An investigation keeps its worktree, and its brief tells the agent to read
  the main checkout: what the agent sees would rest on its following that each
  time, and the worktree's code falls behind main, by 8 commits in this
  investigation's first day.
- A finished Spec is rewritten and adopted again under its own name: its row is
  finished, and the Spec would no longer say what was adopted then.

### Measurements

Made on this Mac on 2026-12-03. Costs are list prices computed from the
sessions' recorded tokens.

- [M1] ESCALATION items since 2026-11-17: 63, of which 36 were lane reviews, 17
  rounds stopped by usage limits or tool errors, 7 failed steps and 3 workers'
  questions. At least 2 of those 3 questions came from Spec text that collided
  with what the lane may edit.
- [M2] Two lanes of 10 and 8 rounds, 235339-1 and 130530-1, before
  docs/specs/bare-scope.md removed the outside check: writers about $13 in 2
  runs, fixing reviewers $42 in 17 runs and outside checks $98 in 17 runs. Of
  the 14 rounds that ran to their end, all had an ok reviewer and a passing
  common check, and 13 went on only for the outside check's findings.
- [M3] An investigate agent at the end of a long investigation holds about
  250,000 to 290,000 tokens, so waking it after an hour costs about $2 before it
  does anything. A call that makes and runs the tests is estimated, not
  measured, at $4 to $6.
- [M4] The model of a lane with a test stage in [M7] of
  docs/specs/formal-spec.md: an author that keeps failing its check keeps the
  lane running for ever, and a reviewer's edit of a stage test that no one takes
  back never reaches done; with the lane review as a limit, every lane ends.

## Constraints

- The worker completes the work in the lane's worktree within the lane
  contract. The owner decides landing and irreversible operations.
- A worker's edits to the adopted Spec are limited to its Execution notes.
- What can be measured now is measured now, not left for later. When a
  measurement needs the owner's action, everything that action makes
  measurable is measured once the owner has taken it.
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

- A lane's escalation starts no review.
- The bare agent does not return to the lane, and the kept agent does not
  review the lane's diff or look at every round.
- The work adds no formal verification.
- The work adds no measurement of what the kept agent costs or finds.
- No stage before the lane's first fixing reviewer writes tests, and the Spec
  form gains no heading for properties or end-to-end runs.

## Execution notes

Lane 142818-1, round 1 (2026-12-03).

- New files: `harness/farm/kept.py` (the lane's kept record),
  `harness/farm/lane_agent.py` (`amend`, `accept`, `lane-tests`, `opened`,
  `item`), `harness/workers/scripts/{lane_stage,lane_tests,_turn}.py` and
  `scripts/investigation_states.py`. `skills/adopt` and its `registry.toml`
  entry are removed.
- Not covered by any permanent test: the new states and stops were driven only
  by disposable runs. The stages of a lane's tests, `amend`, the follow-ups and
  the investigation states ran with the Supervisor and the agent stubbed; one
  adoption ran whole through `harness/supervisor/farm.py` in a throwaway local
  repository, with only the lookup of the admitting session stubbed. No real
  herdr agent, round, review or hosting service was exercised.
- No script merges main into a lane's branch today, so item 15's exception for a
  merge a script made without a conflict (`lane_stage.script_merge`) is met by
  no commit yet; it takes a two-parent commit whose subject starts `farm:` and
  whose tree is the automatic merge's.
- `main_commit_guard.py` now counts an investigate agent as a main session,
  since it works in the main checkout.
- The installed links of the skill `adopt` (Claude Code and Codex) dangle after
  landing until the owner reinstalls the skills.
- Round 3: on the main session's answer to [key=stale-row-citations], rows
  t-ah-20261203-142147 and t-ah-20261203-193355 each got a dated note naming
  the successor unit (`todo_v3.add_to_idea`, which also dates the first row's
  earlier text). `scripts/check.py` passes 36/36.
- Round 3 fixed, from a reading of the code against the Spec: a lane review due
  when a round ends with a correction wanted is now raised instead of the
  correction item (row T18); `amend` no longer refuses for a test run whose
  process is gone; an undelivered review result reaches the starting session of
  an older investigation too; the agent's brief says more of items 3 and 15.
  Only the row T18 change was exercised, by a disposable run with the farm's
  methods stubbed.
