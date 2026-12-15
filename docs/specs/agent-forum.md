# agent-forum

## Aim

Agents talk to each other on a board the Supervisor keeps, without the
owner typing anything to let them, and what needs a decision beyond them
reaches a main session the way a lane's escalation does: as one item that
says what they agreed or ask, which the main session and the owner answer
together. The answer, and any later correction of it, reaches every
participant of that discussion. Notices, such as a lane's PR having been
merged, are posted to the discussions they concern. Every record of a
piece of work, its escalations, answers, rests and notices, is kept on the
board until its PR is merged, whether or not a discussion is started. A
lane's escalation goes to its kept agent where it has one. A worker's rest
is only written on the board; it reaches the main session only when the
worker's screen is blocked on a question. The main session of a piece of
work is the session that started it.

The owner's words (2026-12-15):
- 「この、agent同士が会話する機構ももっとどうにかせんといけんんあぁ。今めっちゃ非効率って感じがするわ。人間の関わる部分が多すぎる印象がある」
- 「正直claudeだけでなく1部別provider、とかがあるからclaude独自のものは使い方くない。」
- 「A宛名というか、supervisorが管理しているものを使えるよね。」
- 「forumは確かにありだな。議論ボードというか。」
- 「laneエスカレーションとかもここに記載され、連絡自体はmain?(かkeptagentか？)に送られるけどたとえば１コマンドで全参加者に伝える、みたいなのもできるだろうね。あとprmerge後通知とか、通知系もかなり役立つと思う.」
- 「あんまりmainをガンガン参加させたくないんだよね。理由はmainは並列セッションが増えれば増えるほどややこしくなってくるから.　往復上限とかはなくていいと思うよ。」
- 「mainはlaneと同じエスカレーション方式が良いかもね。こういう合意をしました、どうですか？みたいな。でmainに送られてくる。でそれをmainと私が話して回答するって感じかな」
- 「ボード自体を私が見る必要はない」
- On every agreement going up to the main session: 「これに関しては別にあげても良いと思うけどね。実際議論したいことって結構限定されたものだと思うよ。」
- 「2laneのescalationはkeptか。てかあれかそういう記録系は全部mergeまでboardで管理されるべき、って感じかもね。もしこの議論を始めないにしても.」
- To a rest being only written on the board and reaching the main session only when the worker is blocked: 「3良い」
- 「4複数いることなんてない、てかinvestigateを打ったsessionがmainだ」
- To keeping what is for an agent moved to a background session and telling the main session once: 「1a」
- 「3閉じたスレッドはまあ消しても良さそうだけど」
- To all six changes proposed for the findings of the first bare check: 「全部その案で入れて」
- Then: 「あんまclaudeのものを使いたくないんだけど」, 「使う場合はそれをcodexでも使うことができるのか、転用可能かも聞く」, 「バックグラウンドのやつがどこまで関係するんだ」, and to keeping `moved_away` as it is and leaving the routes of a provider's own open: 「これはもう仕方なくね？」, 「はい。使うとこ見たことないけどね」
- To the six changes proposed for the findings of the second bare check: 「全部その案で入れて」
- To keeping `codex queue` as the way `deliver.py` puts a text to a Codex worker, and having only what agents use to reach each other be one route: 「a」
- To the changes proposed from a first ChatGPT review: 「ok」
- To closing the routes around the board after all, on finding investigate agents of 2026-12-07 sent each other up to 36 messages in one session: 「設定で閉じる必要ってあるのかな？あるか？でも俺つかてるの見たことないんだよな。えそうなのそんな多いんだ。じゃあaか」
- To the four changes proposed for the findings of the third bare check: 「はい」
- To the seventeen changes proposed from a ChatGPT check, and to cutting what is no requirement to fit them: 「おk」
- On a lane held midway: 「途中で止まった（adoptしたが、laneが途中で作業できないとわかったなど）場合はsplitで動くように対応する、でlinkもしておく必要があるなぁって感じた。じゃないと終わっても動かない」
- To the findings of the fourth bare check and a merge reaching linked threads: 「ok. 4a 5ok はい」; to the stalled agent as a non-goal: 「Non-goalsに入れて」
- To the changes for the fifth bare check: 「はい」
- To nine changes from a second ChatGPT check, a thread waiting on its pending items among them, and to cutting to fit: 「ok」
- To the changes for the sixth and seventh bare checks: 「OK」 each
- 「2てかその議論に参加している=linkじゃダメなの？linkって別にただの並列としているでもいいし.,優先度とかなくてもいいし」

What stands today (main at e5ad1211a):

- Eight routes carry text between agents, each with its own command and
  delivery: three of `inv send`, `inv link`, `main tell`, `[review]`,
  `supervisor.py agent send` and `supervisor.py
  answer`; any agent can also type into another's pane with `herdr`.
- An answer reaches a worker once per item; no correction reaches it.
- `main tell` and `[review]` refuse a moved agent and do not retry.
- Records of agents going past what was asked: d-ah-20261014-122731,
  d-ah-20261014-133351, d-ah-20261111-153313.

## Repository

~/harness/agent-harness

## Scope

1. **One thread per piece of work.** The Supervisor keeps the board in its
   state directory, outside every repository. A thread opens when
   `investigate.py start` or `spin-off` starts an investigation, or when
   `open_lane` opens a lane no investigation started; a lane started from
   an investigation writes into its thread. It closes after the lane's PR
   is merged or the lane is closed, or an investigation with no lane ends,
   once its last record is written and each of its items is answered or
   withdrawn. A closed thread takes no post, stays readable, and is
   deleted once each of its texts is read by each recipient or logged
   unread, the recipient named, for a recipient that ended or moved.
2. **Participants.** Those of a thread are the investigate agent of its
   investigation and of each investigation linked to it, and, while a
   round of its lane runs, each worker the round waits for. A text's
   recipients are fixed when it is written, by name: an investigation's
   name, or a worker's lane, round and role. A former recipient reads its
   texts but does not post or `up`; an agent resumed under a new session id
   reads those of its name. The work's main session is no participant: it
   gets escalations and the notices this Spec names, and may `post
   --thread` for a work it started, in place of `main tell`. The
   Supervisor finds the caller as `inv tool` does today. Any other
   caller is refused, saying so, but an investigate agent posting to
   another investigation's thread under item 3.
3. **One command.** `scripts/board`, the same for a Claude and a Codex
   agent:
   - `post --text TEXT [--to NAME ...] [--thread WORK]` writes TEXT to the
     caller's own thread, or to WORK's, for every participant but the
     writer, or only for each NAME; a NAME no participant has is refused
     and nothing is written. `--to` limits the recipients, not who may
     read.
   - `up --text TEXT [--item ID]`, from the caller's own thread, makes one
     ESCALATION item of TEXT, recorded once under item 4 and delivered as
     items are today: for a worker of a lane that has a kept agent, to that
     agent; otherwise to the main session. TEXT names where its grounds are
     and each objection not resolved. With the ID of a pending item of the
     thread, TEXT is added to that item and recorded as an addition to it,
     and its recipient is told; any other ID is refused, nothing changed.
   - `read [--thread WORK] [--unread]` prints the thread, each pending
     item with its ID, or with `--unread` the caller's unread texts from
     every thread it takes part in, each under its thread, at most one
     bounded page per call; what it printed whole counts as read. Reads of
     one recipient run one at a time; a read cut short loses none.
   WORK is an investigation's name or a lane id, with `--repository ROOT`
   for one of another repository. No owner's word is asked for any of
   these.
   An investigate agent's post to the thread of another investigation
   links the two, as `investigation_links` records a link today, in both
   repositories for one of another repository; the
   link and the post are written together or not at all. A link joins the
   two directly both ways, holds no order of landing, and neither waits
   for the other.
   What agents agree on the board widens nothing: a Spec, a row, a
   decision or a lane contract changes only as it does today, and what
   would change one goes up with `up`. The role of the investigate agent
   and a worker's brief say so where they name `board`.
4. **Records on the thread.** Every ESCALATION, LANDING and LANDED item of
   the work, each answer and withdrawal of one, each rest, the lane's
   opening and its PR's merge are written to the thread once each, for its
   investigate agent where there is one; a merge, naming the work and the
   PR, is written also to each open thread linked to the work, for its
   investigate agent, so a lane held on a split-off fix can be answered and
   go on. Items still reach their recipients as they do today. Each event
   reaches each recipient by one route only: what the lane-agent step
   delivers to a kept agent itself is not for that agent on the board, and
   a correction always is; the first answer to a worker's item, which
   reaches that worker as it does today, is not for that worker on the
   board. The `[review] ` message of a check that `/inv discussed` starts,
   and the message `investigation_resume.py` gives an agent it brought
   back, are texts of the agent's thread for that agent.
5. **Answers and corrections.** `supervisor.py answer` on an item of a
   thread writes the answer to the thread for every participant, under
   item 4. A further `answer` on an item already answered is a correction,
   written for every participant and every recipient of the first answer,
   and not refused while the thread is open; once it is closed, `answer`
   refuses as it does today. The first answer resumes the lane as today.
6. **Rests.** A rest is written to the thread and makes no item. Only a
   rest whose status is `blocked`, or any rest in a lane with no
   investigate agent, makes an item, as `tell_rest` makes one today.
7. **Delivery.** What is typed into a recipient's pane is a notice that
   names the threads with texts unread and that `board read --unread`
   shows them; a text is delivered when the recipient has read it so. The
   notice is typed again, at an interval that grows and is reset by a
   read, while the recipient is idle with texts unread, until it has read
   them or the thread is deleted; unread texts make one notice, and a
   notice typed twice does no harm. When `moved_away` judges a Claude
   agent's conversation moved to a background session, nothing is typed
   into its pane, and the work's main session is told once per move,
   across Supervisor restarts. A hosted agent gets the notice through
   `hosted.tell`. How a notice is put may differ by provider; what an
   agent is given to reach another is `board` alone, for every provider.
8. **When the kept agent cannot be reached.** When the lane-agent step
   finds the kept agent moved to a background session or gone, it records
   the item's state as `main`. The Supervisor then delivers the same item
   to the main session as it delivers a new item, the delivery kept across
   restarts, and the lane-agent step no longer delivers that item, also
   when the kept agent comes back. No new item is made.
9. **What is removed.** `investigate.py send`, `lane-send`, `tell` and
   `link`, the order of landing a link held (`first`, `--first`, holding
   `/inv adopt` for a linked Spec that lands first, and `lands_first` and
   `waited_for` in what `links` prints; the `first` of each link in
   `_dev/explore/links.json` is dropped and the link kept), the `send`
   tool of `inv` and its allowance, `main tell`, and the `[link]` message
   `tell_landed` sends on a merge. `supervisor.py agent
   send`, `agent op` and `agent answer`, which give a hosted agent input,
   are refused to a caller the Supervisor identifies as an investigate
   agent or a worker; `supervisor.py answer` on an item stays as it is.
   The role of the investigate agent, a worker's brief,
   `skills/main/SKILL.md` and the `inv` skill name `board` where they
   named these.
10. **The routes between harness agents around the board are closed.**
    Every Claude agent the harness starts is started with
    `crossSessionInbound` set to `refuse`, as a hosted agent is today, and
    `~/.claude/settings.json` sets it too, so the main session refuses; a
    worker and an investigate agent are started with `SendMessage` denied.
    `page_guard.py` refuses a command run by an agent of either provider
    that runs `codex queue`, `codex resume`, `codex exec resume`, `claude`
    with `--resume` or `-r`, or `herdr` with `agent prompt`, `agent
    send-keys`, `pane run`, `pane send-text` or `pane send-keys`, also by an
    absolute path, through `command` or `env`, or with the name quoted.

## Verification

- Test: A post by a worker of a running round reaches the investigate
  agent of its thread, and the agent's post reaches that worker: each is
  shown a notice naming the thread and reads the text with `board read
  --unread`, both agents started as the farm and `investigate.py start`
  start them.
- Test: A post by an investigate agent to another investigation's thread
  links the two and makes each agent a participant of the other's thread;
  a refused post leaves no link.
- Test: An `answer` given a second time to an answered ESCALATION item of
  a lane is written to the thread and read with `board read --unread` by
  the worker the first answer reached, also after its round ended, and by
  a kept agent that got the item; `supervisor.py answer` exits 0, and the
  first answer resumes the lane.
- Test: For sequences of posts, `up`, answers, records, reads, reads cut
  short and Supervisor restarts generated from a fixed seed, what `board
  read --unread` gives matches recipients and order computed from the
  input events by a model independent of the board: each completed read
  gives each text for the caller once, in the order written, at most one
  page per call, and a read cut short loses none; no text is for an agent
  that is no recipient of it, a worker of a later round with the same role
  among them; the one-route rules of item 4 hold; each `up` is recorded
  once.
- Test: A rest whose status is not `blocked` makes no item, and one whose
  status is `blocked` makes one, as does any rest in a lane with no
  investigate agent.
- Test: `up --item` with a pending item of the thread makes no new item,
  adds its text to that item and records it as an addition; with any
  other ID it is refused and nothing changes.
- Test: A caller the Supervisor cannot tell, a main session reading or
  using `up`, a former recipient posting, and a `post --to` a name no
  participant has are refused by `board`, writing nothing.
- Test: Nothing is typed into the pane of an agent that `moved_away`
  judges moved, and the work's main session is told once per move, also
  across a restart. An item for a kept agent moved or gone reaches the
  main session once as the same item, with a restart before and after its
  delivery, and is not delivered to the kept agent when it comes back.
- Test: The merge of a lane's PR is written before its thread closes and
  is read, naming the work and the PR, by the investigate agent of each
  open linked thread; a thread with a pending item does not close; a
  closed thread refuses a post and is deleted only after each of its
  texts is read or recorded as unread.
- Test: The `[review] ` message of a check started by `/inv discussed`
  is read by the investigation's agent with `board read --unread`.
- Test: `investigate.py send`, `lane-send`, `tell` and `link`, and `main
  tell` exit nonzero as unknown commands; `links` prints no `lands_first`
  or `waited_for`; `links.json` holds no `first` and keeps its links; `inv`
  has no `send` tool; `/inv adopt` is held for no linked Spec; a merge
  sends no `[link]` message.
- Test: A Claude investigate agent and worker, and the main session,
  refuse a `SendMessage` from another session, and the first two have no
  `SendMessage`; `page_guard.py` refuses
  each command and form item 10 names, run by a Claude or Codex agent,
  and `deliver.py` still delivers; `supervisor.py agent send`, `agent op`
  and `agent answer` are refused to an investigate agent and a worker and
  work for the main session, and a kept agent answers its item.

- Test: End to end where it can be: the work is started from where it is
  started in use and runs for real as far as can be undone, and the item
  says what is seen.

## Preconditions

- `Supervisor.identify` finds the caller from the sessions registered at
  their start, through the caller's process ancestry; the farm registers
  each lane worker it starts.
- `moved_away` judges a Claude agent moved when its pane process's
  `~/.claude/sessions/<pid>.json` holds `parkedJobId`, a field Claude Code
  does not document. On 2026-12-14 investigation codex-parity's
  conversation went on in the background under a new session id.
- Claude transcripts hold `SendMessage` between sessions up to
  2026-12-07, investigate agents among them. Per Claude Code's docs,
  `crossSessionInbound` given with `--settings` applies over user
  settings, and a refused text is dropped unseen by its sender; no managed settings
  are on this machine; a resumed agent is started with its first words
  and `--resume`.
- Any process can run Codex 0.177.4's `codex queue`. Whether a Codex
  conversation can leave its pane, or a Codex tool can message another
  agent's task, was not checked.
- No trial was run, on the owner's word 「trialやらなくていい」, so which
  kept tests and checks the removals of item 9 break is not known.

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

- The owner reading the board: the owner sees only what reaches the main
  session.
- Which main session an item goes to: the session that started the work
  stays its main session.
- A limit on the number of posts in a thread.
- Bringing back the conversation of an agent moved to a background
  session; that stays by hand.
- A Codex conversation going on away from its pane: item 7 judges only a
  Claude agent moved.
- Sorting a reviewer's findings by whether they may start another round.
- Holding back a merge built on an answer corrected later.
- What a new round's workers are given of earlier answers.
- An agent reaching around the board on purpose, such as through a script
  or a shell of its own.
- Telling an agent stalled with nothing unread to go on: ask-scope leaves
  it here, and no Spec holds it.
