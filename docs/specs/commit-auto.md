# The harness commits in the background at each turn's end, only the writing session's own files, and each commit check runs once and only when relevant

## Scope

### The owner's words (verbatim)

Round 1:

「commit が細かすぎて遅いと感じている。今日の main は 17 件で、failure の記録、admit、controller の ESCALATION
  や contract が 1 件ずつ commit され、1 回ごとに pre-commit の検査と他セッションとの index.lock
  待ちで数分かかっていた。私たちの考えは 3 つ。1 commit
  は全部機械的にできるのではないか(入れるファイル、メッセージ、Owner-words の trailer、ロック待ち)。2 いつ commit
  するかを絞れるのではないか(記録 1 件ごとではなく、ターンの終わりや作業の区切りにまとめる)。3
  ただし、同じ作業ツリーに他のセッションや私の未 commit の変更が混ざっているので、自分のファイルだけを入れる必要がある。」

Round 2:

「commit-auto 問題の本質は commit の回数ではなく、commit をきっかけに走っている検査だと考えている。正直、commit
  のときに走る検査で重要なのは leak-check くらいではないかと思っている。だから、そもそもどういう時に commit
  が必要なのかから考え直したい。次のことを調べてほしい。1 commit
  のたびに走る検査(pre-commit、commit-msg、reference-transaction、global の
  hook)を全部洗い出し、それぞれ何を守っているか、何回重複して走っているか、1
  回にどれくらい時間がかかっているかを示してほしい。重複をなくすことはこの作業に含める(質問 3)。2 commit
  が本当に必要になるのはどういう時か(次の手順が commit 済みのツリーを読む時、別の worktree や lane に見せる時など)と、commit
  しなくても困らない記録はどれかを分けてほしい。3 commit は agent が走らせるのではなく、全部機械化して harness
  側がするべきだと考えている。その前提で、harness がいつ、何を、どうやって commit するかを Spec にしてほしい。4
  範囲外の変更を許可した言葉は、変更ごとに commit を分けてそれぞれ 1 つずつ入れる(質問 4)。5
  どのセッションが書いたか分からないファイルは commit せずに残し、名前を出力する(質問
  5)。そのために、記録を書くツールが書いた時点で書き手を残す必要があるなら、それも調べてほしい。6 前のラウンドで過去 1
  週間の commit の分類ができていなかった。誰が、何のために、どの頻度で、どれくらい時間をかけて commit していたかを、git
  の履歴から具体的に示してほしい。」

Round 3:

「commit-auto 質問 1:どの区切りで commit するのがベストかは、調査の結果を見てから決めたい。今のところは (a)
  毎ターンの終わりに hook から自動で commit する形がよいと考えている。agent ではなく harness が commit
  するという方針に合うからだ。その前提で、ターンの終わりの hook
  に、どのセッションのターンが終わったかが渡ってくるかを調べてほしい。渡ってこないなら、自分のファイルだけを選ぶために、記録
  を書くツールが書いた時点で書き手を残す必要があるかも調べてほしい。また、検査が重いままだと毎ターン数分待つことになるので、
  検査の洗い出しと重複の削除を先に済ませる前提で考えてほしい。(b) や (c) のほうがよいという根拠が出たら示してほしい。質問
  2:admit、lane の contract、ESCALATION はまとめなくてよい。今のとおり、その場ですぐ commit する。」

Round 5 (the Round 4 answers, resent unchanged with item 9 added after
Round 4's snapshot clone failed):

「commit-auto 前回の第4ラウンドは snapshot の clone が時間切れで失敗したので、同じ答えに 1
  点足して送り直す。方針:当面は Claude Code の hook で作る。Supervisor が入ったら hook
  への依存を段階的になくしていく。質問ごとの答え。1 docs/specs/ の下書きはターン終わりの commit から除外し、admit
  に任せる。2 lane の worktree でも worker の分を commit する。ただし round.py が commit
  されていない変更を未解決の問題として拾う判定を消さないよう、round
  の判定が終わった後に動かすこと。これで成り立つか調べてほしい。3 私は /clear を打たないので考えなくてよい。4 Codex
  の変更は当面、書き手が分からないファイルとして commit せずに残し、名前を出す。5 leak-check
  以外の検査は、関係するファイルが変わったときだけ走らせる形にする(render_harness は harness の元ファイル、check_todo は
  TODO.jsonl、ledger 検査は docs/decisions/ と docs/failures/ が変わったとき、skillctl validate の今の形と同じ)。6
  計測と過去 1 週間の commit の分類は、この調査とは別の役目に任せる。7 重複している検査は reference-transaction に寄せて 1
  回にする。--no-verify でも飛ばされず、--amend を含む最終的な commit を見られるからだ。leak-check だけは早く止めるために
  pre-commit に残してよい。reference-transaction で木全体と message が見えるか確かめてほしい。8 failure
  の記録は書き換えのない完成した記録なので、failures.jsonl はファイルごと commit
  してよい。自分のファイルだけという原則の例外として Spec に書くこと。9 テストや検査を走らせて結果を待つのは agent
  の役目ではない。agent が待っている間は investigate など他の作業が止まる。将来は裏で動く機械的な supervisor が回し、agent
  は結果を受け取るだけにしたい。当面の hook の形でも、ターン終わりの commit とその検査で agent
  を待たせない作り(裏で走らせて結果だけ残すなど)ができるか調べてほしい。」

Round 6:

「commit-auto 質問への答え。1 try_failure.py などのスクリプトの書き換えは一度に書き終わるので、途中の状態が残っ
  て壊れる心配はほとんどない。別のセッションの書き換えが入っていても、failures.jsonl はファイルごと commit してよい。2
  これは私が決めることではないので任せる。3 検査スクリプト自体が変わったときも、その検査を走らせる。検査の中身は今のままでよ
  く、走らせる条件にそのスクリプトのパスを足すだけにする。」

Round 7:

「commit-auto ChatGPT にこの Spec
  を検証させたところ、次の指摘が出た。それぞれ本当に当たっているかを、リポジトリと git、Claude Code
  の資料で確かめ、当たっているものは Spec を直してほしい。当たっていないものは理由を書いてほしい。D1 leak-check を
  pre-commit だけに残すと、--no-verify や、commit を作らずに main を進める操作では走らない。テスト一覧の「--no-verify でも
  leak-check が 1 回走る」はこの配置では実現できない。D2
  書き手の記録はファイル単位なので、セッションが書いたファイルを後から私や Bash 経由のスクリプトが書き換えると、その変更ごと
  commit に入る。「自分のファイルだけ」をファイル単位で割り切るか、中身の単位で守るかの選択肢と、それぞれの作りと費用を示し
  てほしい。D3 git commit --only は commit する時点の作業ツリーを入れるので、裏の commit
  を待つ間に次のターンが同じファイルを変えると、その変更も入る。D4 新しく作ったファイルは git commit --only
  だけでは入らない。そのファイルだけを登録する手順が要る。D5 --resume や --continue で起動すると CLAUDE_CODE_SESSION_ID と
  Stop hook の session_id がずれることがある。D6 claude -p は終了時に裏で走っている hook を打ち切るので、commit
  が終わらないことがある。D7 一段目の親だけを辿ると、merge で入る枝の途中の commit は検査されない。D8 admit などのその場の
  commit は今まで通り agent を待たせるので、「agent は commit を待たない」はターン終わりの commit
  だけの話だと書き分ける必要がある。D9 render_harness の検査の条件に harness/config/hooks.toml
  が入っていない。repo_policy.py や hookcheck.py 自体が変わったときの扱いも書かれていない。D10 additionalContext は Claude
  にだけ届いて私の画面には出ないので、書き手が分からないファイルの名前を私が見られる場所が要る。D11 中断されたターンでは
  Stop hook が走らない。D12 同じファイルへの 2 つの別々の承認は、別の commit に分けられない。D13
  失敗した分を次のターンでまとめて commit すると、2 ターン分が 1 つの commit に混ざる。また、テストは scratch
  リポジトリだけでなく、実際に入れた hook を通る確認も要るという指摘があった。lane で通せない部分は、acceptance-rules
  の決まりに合わせて別の hold 行に分けてよい。」

Round 8:

「commit-auto 質問への答え。D1 いまのとおり leak-check は pre-commit だけで走らせる。--no-verify
  は私が意図して検査を飛ばす操作で、Landing で入る中身は lane の commit で検査済みだからだ。D2 その線引きでよい。session
  が最後に書いた内容から誰かが変えたファイルは commit せずに残して名前を出す。D12
  その扱いでよい。同じファイルに別々に承認された変更が 2 つあるときは commit
  せずに残して名前を出す。めったに起きないので、まとめて commit する仕組みは要らない。」

Timing each check and classifying the past week's commits is left to another
role (Round 5 item 6) and is not part of this work.

### How commits are made now (snapshot at `ceef4b3f`)

Two kinds of commit reach main directly.

- Tool commits. `scripts/todo_v3.py` `commit_paths` is the one tool commit
  path. It runs `git commit --only -m MESSAGE -- PATHS`, so only the named
  paths go in and other staged paths stay staged. It retries for up to 600
  seconds (`INDEX_LOCK_WAIT_S`) while another commit holds `index.lock`.
  It is called with a fixed message and paths by: `admit` ("Admit PATH as ID":
  queue, Spec, decision unit), readmission, `release`, `after`, `drop`,
  `resolve-input` (ESCALATION and LANDING answers), `withdraw-input`, and
  `harness/farm/controller.py` (`escalate`: "Record controller escalation ID"
  on `docs/human-input.jsonl`; `starting`: "Add contract for lane LANE" on
  `contracts/LANE.toml`). `commit_paths` never adds an `Owner-words:` trailer.
  Every path these callers commit is inside the direct-commit scope of
  `.agent-harness.json`, so none needs one.
- Session commits. A failure record is written by
  `scripts/new_decision.py failure`, which creates the file and does not
  commit it. The session commits it by hand with plain `git commit`, as the
  recent "Record failure: ..." commits show. The same goes for a change
  outside the direct-commit scope, such as "Add /adopt". That kind of change
  needs a nonempty `Owner-words:` trailer, which the session writes itself
  (`docs/specs/inv-pr-landing6.md` item 3). A hand commit has no lock wait.

### The checks one commit runs now

Which hook set runs depends on the effective `core.hooksPath`:
`scripts/repo_policy.py install` sets the repository's own to
`scripts/git-hooks`, and `scripts/global_hooks.py install` sets the global one
to a read-only copy of `scripts/git-hooks-global`. With the repository set
installed, one direct commit on main runs:

| Check | What it guards | Runs |
|---|---|---|
| leak-check pre-commit (author e-mail, `leak_scan.sh --staged`) | personal data, secrets, real data | 1 (pre-commit) |
| `integrity()` | committed failure records, `collected.jsonl`, `TODO.done.jsonl`, `human-input.jsonl`, `.agent-harness.json` | 3 (pre-commit, commit-msg, reference-transaction) |
| `governance_gate.py`, `check_failure_records.py` on the checkout | decision ledger and failure record form | 2 each (pre-commit, commit-msg) |
| the same two in a private temporary repository built from the parent and the proposed tree | the proposed ledger blobs, not disk edits | 3 each (pre-commit, commit-msg, reference-transaction) |
| `authorize()` (`Owner-words:` for paths outside `direct_commit_scope`) | direct-main path scope | 2 (commit-msg, reference-transaction) |
| `render_harness.py --check`, `check_always_loaded.py`, `check_todo.py`, `check_doc_roles.py` | stale rendered files, always-loaded text, queue, document roles | 1 each (pre-commit) |
| `skillctl.py validate --all` | skills, when the staged change touches `skills/` | 0 or 1 |
| `harness/farm/hookcheck.py --transaction` | lane integration refs, when `contracts/lanes.jsonl` exists | 1 (reference-transaction) |

Through the global set instead, `scripts/git-hooks-global/pre-commit` runs
`repo_policy.py pre-commit` and then the tracked `scripts/git-hooks/pre-commit`,
which runs it again, so the leak scan runs 2 times and the rows above
counted in pre-commit run once more each. No measurement of the time each
check takes exists in the snapshot. `render_harness.py --check`,
`check_always_loaded.py`, `check_todo.py`, `check_doc_roles.py` and the
checkout ledger run read the working tree, which also holds other sessions'
uncommitted changes; only the private-repository ledger run judges the
proposed blobs.

### What the reference-transaction hook sees now

Git runs `reference-transaction` for every ref update, including one made by
`git commit --no-verify`, which skips only pre-commit and commit-msg. In the
`prepared` state `scripts/repo_policy.py` reads each `OLD NEW REF` line, and
for a branch update it walks every first-parent commit the update
introduces, judging each against its first parent with the commit's own
message (`git show -s --format=%B`) and the changed paths of its whole tree.
After `--amend` the old tip is no longer an ancestor, so the amended commit
is introduced and judged against the original's parent. Rejecting there
aborts the update, so the commit does not land. The hook runs while
`git commit` still holds `index.lock`.

Only first-parent commits are walked. A merge is judged by its whole change
against its first parent, so everything the merged side brings in is
judged as one net change. The merged side's own intermediate commits are
not judged one by one by that update. A commit made locally on any other
branch was already judged when that branch's ref moved, because there
`held` is `--all`, so a commit no ref reaches yet counts as introduced.
That is not true of a commit made with `--no-verify`, which skips only
pre-commit, or of one fetched from a remote.

leak-check runs only in pre-commit (`hook()` runs
`skills/leak-check/hooks/pre-commit` for the `pre-commit` event alone). So
it does not run for `git commit --no-verify`, or for a ref update that no
`git commit` made (a fast-forward, `update-ref`, `reset`). An agent's
`--no-verify` is refused before it runs by the `git-gate` PreToolUse hook.
The owner's own terminal has no such guard. A leak in a commit that skipped
pre-commit is found by the pre-push publication scan, which runs only when
the commit is pushed.

### When a commit is needed now

A later step reads the committed tree, so these are committed at once:

- `admit` and readmission: lane dispatch refuses a Spec that differs from
  `HEAD` ("dispatch requires the committed Markdown spec"), and readmission
  finds the last admission by the commit messages `Admit PATH as ` and
  `Readmit ID: `.
- `starting`: the contract is committed before `open_lane.py` opens the lane
  from it; `active_contracts` reads a contract from main first.
- `escalate`: an uncommitted escalation must not be reused later as recorded.
- `resolve-input` for LANDING and ESCALATION, and `withdraw-input`:
  `integrate.sh` re-reads `--owner-input` from the committed file.
- Anything another worktree must see: a lane worktree and an
  `open_session.py` session branch start from main's commit.

A record no step reads from the committed tree until later needs no
immediate commit. A failure record is read committed only by
`skills/leak-check/scripts/collect.py collect` and by worktrees cut later.

### What the end of a turn tells the harness now

`harness/config/hooks.toml` declares no Stop hook. A Claude Code Stop hook
receives the common hook input, which includes `session_id`, `cwd` and
`transcript_path`, so the hook is told which session's turn ended. It is not
told which files that turn wrote. Claude Code also sets
`CLAUDE_CODE_SESSION_ID` in Bash tool and hook subprocesses; for those it
equals the hook input's `session_id` and changes on `/clear`.

No record-writing tool keeps its writer now. `scripts/new_decision.py`
records `observed=`, `git=` and an optional `--run` locator in a failure
record's provenance, never a session. An edit made with Edit or Write leaves
nothing behind but the file. The Edit|Write PostToolUse hooks already
declared (`visual-guard`, `render-guard`, `shape-guard`) receive the same
common input with the written path, but record nothing. So the end-of-turn
hook can name the session but cannot pick that session's files unless each
writer leaves its session when it writes.

`harness/config/surfaces.toml` allows `Stop` on both surfaces but
`PostToolUse` only on Claude, so a Codex session's writes leave no writer.

What the Claude Code documentation says about the hooks this work uses:

- Stop runs when the main agent finishes responding. It does not run when
  the user interrupts the turn, and a turn ended by an API error fires
  StopFailure instead. SessionEnd runs when the session ends, on a 1.5-second
  budget by default. Both events are allowed on the Claude surface.
- `CLAUDE_CODE_SESSION_ID` in Bash and hook subprocesses equals the hook
  input's `session_id`, and is updated on `/clear`. With `--resume <id>`
  both get the resumed id. The documented case where the id may be the
  initial startup id on `--continue` or `--resume` with no id is a stdio
  MCP server subprocess, not Bash or hooks. Issue reports from older
  versions describe a mismatch between SessionStart hooks and Bash after a
  resume.
- A command hook declared with `"async": true` runs in the background: its
  timeout is not enforced, and its `additionalContext` and `systemMessage`
  reach Claude on the next turn, or at the next user interaction if the
  session is idle. Neither is shown to the user. With `claude -p`, Claude
  Code kills an async hook that is still running at teardown, and the
  documentation says to start a fully detached process from the hook if
  the work must outlive the session. A synchronous hook's `systemMessage` is
  shown to the user.

`render_hooks` in `scripts/render_harness.py` writes only `type`, `command`
and `timeout` for a Claude hook, so no declared hook can be async now.

### Lane worktrees now

Lane workers are herdr panes in the lane worktree; `round.py` defaults the
writer to Codex and the reviewer to the other family. `round.py` closes the
reviewer's pane after its report, then records whether `git status
--porcelain` is empty before the outside check and again after acceptance.
A dirty worktree becomes the open item "the worktree is not clean at the
judged commit; commit or remove the changes", and a round is done only with
a clean worktree; a LANDING request is queued only when done. Acceptance is
refused if the lane's HEAD moved during the outside check and acceptance. A
Stop hook in a worker's Claude session fires at the end of the worker's
turn, before any of these judgements.

### Finished behaviour

The end-of-turn commit is built as Claude Code hooks for now; a later
Supervisor is to take it over from the hooks step by step (owner, Round 5).

1. Each commit check runs once per commit, and only when it is relevant.
   - leak-check's pre-commit (author e-mail and `leak_scan.sh --staged`)
     stays in pre-commit, so a leak stops the commit early, and runs once
     through either hook set: the global pre-commit does not run
     `repo_policy.py pre-commit` a second time through the tracked hook.
     Like now, it does not run for `--no-verify`, or for a ref update no
     `git commit` made, and it is not added to reference-transaction
     (owner, Round 8): the owner's `--no-verify` skips the checks on
     purpose, and what Landing brings into main was scanned when the lane
     committed it. An agent's `--no-verify` stays refused by `git-gate`,
     and the pre-push publication scan still scans what is pushed.
   - Every other check in the table runs once per commit, only in the
     `prepared` reference-transaction hook. It runs on each first-parent
     commit the ref update introduces, judging that commit's tree against
     its first parent, with that commit's message. A merge is judged by its
     whole change against its first parent, as now. pre-commit and
     commit-msg run none of these checks, so a commit made with
     `--no-verify` or `--amend` is judged the same way. The checks that read the working tree now judge the
     commit's tree instead, as the private-repository ledger run already
     does; the checkout ledger run, which duplicates it on disk, is removed.
   - A check runs only when the commit changes a path it is about, or the
     check's own script (owner, Round 6); what each check judges is
     unchanged:
     `render_harness.py --check` when `harness/global/CLAUDE.md`,
     `harness/generated/AGENTS.md`, `harness/agents/claude/*.md`,
     `harness/agents/codex/*.toml`, `scripts/render_harness.py` or
     `skills/codex-ops/scripts/client.py` (the model pin it renders)
     changes; `check_always_loaded.py` when `harness/global/CLAUDE.md` or
     `scripts/check_always_loaded.py` changes; `check_todo.py` when
     `docs/TODO.jsonl` or `scripts/check_todo.py` changes;
     `check_doc_roles.py` when a document in
     `scripts/governance_docs.py` `GOVERNANCE_DOCS`,
     `scripts/check_doc_roles.py` or `scripts/governance_docs.py` changes;
     `governance_gate.py` and `check_failure_records.py` when a path under
     `docs/decisions/` or `docs/failures/`, `scripts/governance_gate.py`,
     `scripts/check_decision_records.py` (which `governance_gate.py` runs)
     or `scripts/check_failure_records.py` changes; `skillctl.py validate
     --all` when a path under `skills/` or `scripts/skillctl.py` changes.
     `harness/config/hooks.toml` does not trigger `render_harness.py
     --check`: run without `--runtime-out`, as in pre-commit now, that
     check compares only `harness/generated/AGENTS.md` and
     `harness/agents/codex/*.toml` and never reads `hooks.toml`.
     `integrity()` and `authorize()` keep their present conditions. They
     run on every commit, so a change to `scripts/repo_policy.py` is always
     judged by them. `hookcheck.py --transaction` keeps its present
     condition too: it runs whenever `contracts/lanes.jsonl` exists, a
     change to `harness/farm/hookcheck.py` included. The hooks run the
     installed working-tree copies of `scripts/repo_policy.py` and
     `harness/farm/hookcheck.py`, so a changed copy judges the commit that
     carries it.
   - A ref update that no `git commit` made, such as a fast-forward of main
     to a local-only branch, is judged by the same hook as now. The
     record-integrity rules and the `Owner-words:` rule keep their meaning
     (`docs/specs/inv-pr-landing6.md` items 2 and 3), and a commit any of
     them refuses is still refused.
2. The harness commits; the agent does not compose `git add` or
   `git commit`. Tool commits through `commit_paths` in
   `scripts/todo_v3.py` stay at the points listed above, immediate and with
   their present messages: `admit`, the lane contract and ESCALATION are not
   batched (owner, Round 3). They run inside the command that makes them,
   so the agent or the controller that runs `admit`, `resolve-input` and
   the rest still waits for that commit and its checks, as now. Only the
   end-of-turn commit below keeps the agent from waiting. Every other
   change a session makes on main is committed at the end of each of the
   session's turns, by a new Claude Code Stop hook declared in
   `harness/config/hooks.toml`. The hook takes the session from the Stop
   input's `session_id`. It acts only in an agent-harness checkout on main,
   as `harness/hooks/human_input_stale.py` `queue_root` decides, and never
   in a lane worktree (item 5).
   - The Stop hook is synchronous and short. It records the content each
     of the session's paths has at that moment (item 3). It starts a fully
     detached process to make the commit, and returns. The turn ends
     without waiting for the commit or its checks. Because the process is
     detached rather than an async hook, `claude -p` teardown does not kill
     it. The detached process bounds its own `index.lock` wait by
     `INDEX_LOCK_WAIT_S`, retrying as `commit_paths` does. One session's
     detached commits run one at a time; a later one waits for the earlier.
   - A turn that ends by an interrupt or an API error runs no Stop hook.
     Its paths stay in the writer record and are committed at the end of
     the session's next completed turn (item 6). A new SessionEnd hook
     declared in `harness/config/hooks.toml` starts the same detached
     commit for the ending session, so an interrupted last turn is still
     committed.
   - Each detached run writes its result to a file under the git common
     directory: the commit made, the refusal, and the paths left and named
     under items 4 and 7. The owner can read that file at any time. The
     next Stop hook of the same session shows the result of the earlier
     run as its `systemMessage`. A synchronous hook's `systemMessage` is
     shown to the user, whereas an async hook's `additionalContext` and
     `systemMessage` reach only Claude. A refusal or a lock wait that runs
     out is reported this way and is not retried by the agent. It does not
     wake an idle session: the paths stay in the writer record (item 3),
     so the next turn's end tries them again.
   - No declared hook is async, so `render_hooks` is unchanged.
   The hooks are declared in the same change that makes item 1 hold, not
   before it.
3. Only the session's own files go in. Each writer leaves its session when
   it writes, in a writer record kept under the git common directory, as
   `scripts/new_decision.py` already keeps its `decision-ids` claims there,
   and outside the record itself, since no new field may be added to failure
   or human-input records (`docs/specs/inv-pr-landing6.md` Non-goals).
   `scripts/new_decision.py` records `CLAUDE_CODE_SESSION_ID`, the path and
   the blob id of the content it wrote for each record it creates. A new
   PostToolUse hook on Edit|Write records the input's `session_id`, its
   `cwd`, the written path and the blob id of the file after the write.
   A new PreToolUse hook on Edit|Write reads the file's blob id before the
   write. If that content is neither the path's content at `HEAD` nor the
   content this session last recorded for it, someone else has an
   uncommitted change in the file. The path is then marked as having no
   single writer (item 4).
   Writers are recorded per file. A path is the session's own at a turn's
   end only if its content then equals the blob this session last
   recorded for it. A path the owner, a script run through Bash, or another
   session changed after the session's last write fails that test. It is
   treated as having no single writer, left uncommitted and named
   (item 4). The session's own content and the later change are not split
   apart (owner, Round 8).
   The Stop hook records, for each of the session's paths that differs from
   `HEAD`, the blob id the path has when the turn ends. The detached
   commit takes only paths whose working-tree content still equals that
   record. It compares them right before each commit attempt. A path
   changed after the turn ended, for example by the next turn while the
   commit waits for `index.lock`, is not in that commit and waits for a
   later turn's end.
   A path stays in the writer record until a commit holds exactly the
   content recorded for it. The commit goes through `commit_paths`, which
   stages a new, untracked path with `git add` before `git commit --only`
   and unstages it again if the commit fails. A new file therefore goes in
   with no further step. Another session's changes and the owner's
   uncommitted changes stay uncommitted and unstaged, and anything staged
   by someone else stays out, as `git commit --only` already ensures. A path
   that two sessions are recorded as writing is treated as having no single
   writer (item 4).
   Two exceptions:
   - Paths under `docs/specs/` are never in the end-of-turn commit; `admit`
     commits them (owner, Round 5). They are left as they are and not named
     as having no writer.
   - `docs/failures/failures.jsonl` of `docs/specs/failures-json.md` is
     committed as a whole file at the end of a turn of any session recorded
     as writing it, other sessions' uncommitted lines included, because a
     failure record is a finished record that is not rewritten (owner,
     Round 5). This holds even when the file carries another session's or
     `scripts/try_failure.py`'s uncommitted in-place change to a record's
     `status`, `check`, `tried` or `prevented`, since such a rewrite is
     written in one go and leaves no half-written state (owner, Round 6).
     This is the one exception to committing only the session's own files.
4. A path that differs from `HEAD` with no single writer recorded is not
   committed. The harness names it in the result file and the next
   `systemMessage` (item 2) and leaves it as it is.
   This covers a file written by a script the session ran through Bash
   rather than by `new_decision.py` or Edit/Write, and every change made by
   a Codex session, which leaves no writer record (owner, Round 5).
5. In a lane worktree, the worker's own files are committed on the lane
   branch by `skills/herdr-ops/scripts/round.py`, after `judge()` has
   recorded the round's open items and the `clean` result, and never by a
   worker's Stop hook, which fires before those judgements. So a dirty
   worktree is still recorded as the open item and handed to the next
   round, whose reviewer starts from the commit made here. `round.py`
   commits through `commit_paths` the paths recorded by Claude sessions in
   that worktree that still differ from HEAD, and names in the round record
   every other path that differs, including a Codex worker's. A round that
   stops before `judge()` commits nothing. A round judged done had a clean
   worktree, so the commit never moves a commit put up for landing.
6. One end-of-turn run makes one commit of the session's in-scope paths.
   That commit holds every in-scope path the session still has pending,
   including paths left from earlier turns: a turn that was interrupted, a
   refused or timed-out run, or a path changed during an earlier wait. So
   one commit can hold more than one turn's records. A change outside
   `direct_commit_scope` goes into its own commit, one per change, whose
   `Owner-words:` trailer holds only the owner's words that approved that
   change. The session supplies those words with the change's paths when it
   makes the change; the harness writes the message and the trailer.
   Writers are recorded per file, so two approved changes to the same path
   that are both still uncommitted cannot be split into two commits. That
   path is left uncommitted and named, with both approvals, and is not
   committed under either one alone; no commit carrying both approvals is
   made, since the case is rare (owner, Round 8). Two approvals made in different turns
   are separate as long as the first change was committed at its own
   turn's end.
7. A refused commit leaves its files uncommitted in the working tree,
   unchanged, and the harness names the files and the refusal in its output.

Create `tests/test_commit_auto.py`. It uses scratch repositories, and its
hook tests go through the hooks as installed: `scripts/repo_policy.py
install`'s `core.hooksPath` to `scripts/git-hooks`, and the global set from
`scripts/global_hooks.py install`. They also use the Claude hook commands
`render_harness.py --runtime-out` writes to `claude-hooks.json`, run with
the input Claude Code documents for each event. It covers: leak-check
running once in pre-commit and every other check once in
reference-transaction for one ordinary commit through each hook set; with
`--no-verify`, leak-check not running and every other check running once;
with `--amend`, the amended commit judged against the original's parent;
a merge judged by its whole change against its first parent; each
path-triggered check skipped for a commit
that does not touch its paths and run for one that does, or that changes
only the check's own script, on the commit's tree rather than a different
working-tree copy; two sessions' records and
an unrelated owner edit in one working tree, where the end-of-turn commit
holds exactly the calling session's records, chosen by the Stop input's
`session_id`; a `docs/specs/` draft left out; `docs/failures/failures.jsonl`
committed whole, including another session's in-place status change; the
writer record left by `new_decision.py` from `CLAUDE_CODE_SESSION_ID` and by
the Edit|Write PostToolUse hook from its input, each with the blob id
written; a session's file later changed by the owner or a Bash-run script,
and a file holding another writer's uncommitted change before the session's
Edit, each left uncommitted and named; a new untracked record committed; a
path changed after the turn's end, while the detached commit waits on a held
`index.lock`, left out of that commit and committed at the next turn's end;
the Stop hook returning before the commit finishes, and the commit
completing after the process that ran the hook has exited; an interrupted
turn's paths committed at the next turn's end together with that turn's,
and at SessionEnd; the result file, and the next Stop hook's `systemMessage`
naming the paths left; no end-of-turn commit in a lane worktree, and
`round.py` committing the worker's recorded paths only after `judge()` with
the "not clean" item kept; a path with no recorded writer, or two, left
uncommitted and named; two approved out-of-scope changes to different
paths landing as two commits, each with its own trailer, and two to one
path left uncommitted and named; the wait on a held `index.lock`; and a
refused commit leaving the files as they were. Add its line to
`tests/EVIDENCE.jsonl`.

The part no lane can run offline goes in a separate row admitted with
`--hold`, by the rule of `docs/specs/acceptance-rules.md` (owner, Round 7).
That is a real Claude Code session with the rendered hooks installed. It
checks that Stop and PostToolUse fire with the documented input, that
`CLAUDE_CODE_SESSION_ID` equals the Stop `session_id` after `--resume`
and `--continue`, that the `systemMessage` appears on the owner's screen,
and that a `claude -p` run's detached commit completes after the run
exits.

### Dependents

- `harness/farm/controller.py` and `scripts/todo_v3.py` callers of
  `commit_paths` listed above, and the tests in `docs/specs/inv-pr-landing6.md`
  that keep "the existing controller/`resolve_input`/`withdraw_input`/sweep
  commit shapes" permitted.
- `scripts/repo_policy.py` `authorize`: the trailer exempts only path scope,
  never the integrity rules.
- `check_todo` write receipts: `publish` refuses a queue that differs from
  HEAD without a receipt. Queue writes therefore stay with the tools that
  receipt them.
- `docs/specs/failures-json.md` moves failure records to
  `docs/failures/failures.jsonl`, one file several sessions append to; the
  end-of-turn commit takes it whole (item 3). That Spec's items 3 and 5 let
  `scripts/try_failure.py` and any session change a record's `status`,
  `check`, `tried` and `prevented` in place, so a whole-file commit can also
  carry such a change made by another session; the owner accepts that
  (Round 6). Its item 6 has `scripts/try_failure.py` replace the file whole
  by rename under one lock, so no partly written file is committed.
- `docs/specs/inv-pr-landing6.md` item 4 requires the active `pre-commit`
  and `commit-msg` paths each to invoke all applicable checks. Item 1 above
  replaces that, on the owner's Round 2 words 「重複をなくすことはこの作業に含める」
  and Round 5 item 7.
- `scripts/repo_policy.py` `wiring()` refuses any of the four hooks,
  `commit-msg` included, that is missing or does not name `repo_policy.py`,
  so `commit-msg` stays installed and invoking it although it runs no check;
  `harness/hooks/git_gate.py` reads the word leak in the global pre-commit
  and refuses an agent's `--no-verify`. Both stay as they are.
- `scripts/render_harness.py` `render_hooks` is unchanged, because no hook
  is async (item 2). `harness/config/surfaces.toml` already allows `Stop`,
  `SessionEnd`, `PreToolUse` and `PostToolUse` for Claude.
- The end-of-turn commit relies on the documented equality of
  `CLAUDE_CODE_SESSION_ID` and the hook input's `session_id`, `--resume`
  included. A record made under another id would never be committed by
  that session's Stop hook, which is why the held live row checks it.
- `skills/herdr-ops/scripts/round.py` `outside_check`, `acceptance` and
  `judge` keep their clean-worktree judgement unchanged; item 5 adds a
  commit after `judge()`.
- `scripts/todo_v3.py` readmission finds the last admission by the messages
  `Admit PATH as ` and `Readmit ID: `, so tool commit messages stay as they
  are.
- `harness/config/hooks.toml` registers no Stop hook now; the end-of-turn
  commit (Stop and SessionEnd) and the Edit|Write writer record
  (PreToolUse and PostToolUse) are new harness hooks declared there,
  Claude only, like the other PreToolUse and PostToolUse hooks there. The removed
  Stop hook of d-ah-20260930-191617 carried one session's files into the
  next session; the writer record is read only by the same session's
  end-of-turn commit and is never shown to another session.
- `docs/failures/failures.jsonl` of `docs/specs/failures-json.md` is not in
  `direct_commit_scope` now, so the end-of-turn commit of it needs that
  scope entry from that Spec.
- `/clear` changes `CLAUDE_CODE_SESSION_ID`; the owner does not use it, so
  nothing here handles it (owner, Round 5).
- `docs/specs/multiple-main-sessions.md`: sessions opened by
  `scripts/open_session.py` "commit to main like any session". Its close
  step autosaves on the session's own branch and is not the end-of-turn
  commit.

## Owned paths

- `.agent-harness.json`
- `AGENTS.md`
- `README.md`
- `WINDOWS.md`
- `_dev/demo/stage3-violation.log`
- `_dev/demo/stage4-violation.log`
- `_dev/demo/stage5-violation.log`
- `_dev/measure/2026-08-12-seats-first-real-panel/README.md`
- `_dev/measure/2026-08-12-seats-first-real-panel/briefs.json`
- `_dev/measure/2026-08-12-seats-first-real-panel/seat-findings.json`
- `_dev/skill-policy-handoff.md`
- `docs/failures/collected.jsonl`
- `docs/failures/f-ah-20261005-013019.md`
- `docs/failures/f-ah-20261005-013020.md`
- `docs/failures/f-ah-20261005-015947.md`
- `docs/failures/f-ah-20261005-111717.md`
- `docs/failures/f-ah-20261005-112323.md`
- `docs/failures/f-ah-20261005-120320.md`
- `docs/failures/f-ah-20261006-121138.md`
- `docs/failures/f-ah-20261006-131848.md`
- `docs/failures/f-ah-20261007-011922.md`
- `docs/failures/f-ah-20261007-015237.md`
- `docs/failures/f-ah-20261020-145429.md`
- `docs/failures/f-ah-20261020-145431.md`
- `docs/failures/f-ah-20261020-145432.md`
- `docs/failures/f-ah-20261020-145433.md`
- `docs/failures/f-ah-20261020-145434.md`
- `docs/failures/f-ah-20261020-145435.md`
- `docs/failures/f-ah-20261020-151023.md`
- `docs/failures/f-ah-20261020-152026.md`
- `docs/failures/f-ah-20261020-153052.md`
- `docs/failures/f-ah-20261020-153352.md`
- `docs/failures/f-ah-20261020-182048.md`
- `docs/failures/f-ah-20261020-184343.md`
- `docs/failures/f-ah-20261021-132722.md`
- `docs/failures/f-ah-20261021-132723.md`
- `docs/failures/f-ah-20261021-153846.md`
- `docs/failures/f-ah-20261021-154639.md`
- `docs/failures/f-ah-20261021-162334.md`
- `docs/failures/f-ah-20261021-162335.md`
- `docs/failures/f-ah-20261023-012150.md`
- `docs/failures/f-ah-20261023-020449.md`
- `docs/failures/f-ah-20261023-020450.md`
- `docs/failures/f-ah-20261023-023714.md`
- `docs/failures/f-ah-20261023-045002.md`
- `docs/failures/f-ah-20261023-120305.md`
- `docs/failures/f-ah-20261023-121134.md`
- `docs/failures/f-ah-20261023-122153.md`
- `docs/failures/f-ah-20261023-122558.md`
- `docs/failures/f-ah-20261023-142406.md`
- `docs/failures/f-ah-20261023-145302.md`
- `docs/failures/f-ah-20261023-173251.md`
- `docs/failures/f-ah-20261023-174107.md`
- `docs/failures/f-ah-20261024-012014.md`
- `docs/failures/f-ah-20261024-135345.md`
- `docs/failures/f-ah-20261024-142626.md`
- `docs/failures/f-ah-20261024-150249.md`
- `docs/failures/f-ah-20261024-162726.md`
- `docs/failures/f-ah-20261024-192320.md`
- `docs/failures/f-ah-20261024-193839.md`
- `docs/failures/f-ah-20261024-193840.md`
- `docs/failures/f-ah-20261025-162745.md`
- `docs/failures/f-ah-20261025-174833.md`
- `docs/failures/f-ah-20261025-175120.md`
- `docs/failures/f-ah-20261025-175647.md`
- `docs/failures/f-ah-20261025-184744.md`
- `docs/failures/f-ah-20261025-192933.md`
- `docs/failures/f-ah-20261026-020402.md`
- `docs/failures/f-ah-20261026-021734.md`
- `docs/failures/f-ah-20261026-030330.md`
- `docs/failures/f-ah-20261026-030544.md`
- `docs/failures/f-ah-20261026-033534.md`
- `docs/failures/f-ah-20261026-033626.md`
- `docs/failures/f-ah-20261026-033934.md`
- `docs/failures/f-ah-20261026-034030.md`
- `docs/failures/f-ah-20261026-040049.md`
- `docs/failures/f-ah-20261026-040513.md`
- `docs/failures/f-ah-20261026-043204.md`
- `docs/failures/f-ah-20261026-044342.md`
- `docs/failures/f-ah-20261026-114541.md`
- `docs/failures/f-ah-20261026-125736.md`
- `docs/failures/f-ah-20261026-130034.md`
- `docs/failures/f-ah-20261026-130149.md`
- `docs/failures/f-ah-20261026-132650.md`
- `docs/failures/f-ah-20261026-140945.md`
- `docs/failures/f-ah-20261026-200529.md`
- `docs/failures/f-ah-20261027-015100.md`
- `docs/failures/f-ah-20261027-015247.md`
- `docs/failures/f-ah-20261027-021848.md`
- `docs/failures/f-ah-20261027-023044.md`
- `docs/failures/f-ah-20261027-024345.md`
- `docs/failures/f-ah-20261027-030049.md`
- `docs/failures/f-ah-20261027-031836.md`
- `docs/failures/f-ah-20261027-180736.md`
- `docs/failures/f-ah-20261027-194832.md`
- `docs/failures/f-ah-20261027-204451.md`
- `docs/failures/f-ah-20261028-020241.md`
- `docs/failures/f-ah-20261028-025721.md`
- `docs/failures/f-ah-20261028-030007.md`
- `docs/failures/f-ah-20261028-030103.md`
- `docs/failures/f-ah-20261028-031544.md`
- `docs/failures/f-ah-20261028-031622.md`
- `docs/failures/f-ah-20261028-031940.md`
- `docs/failures/f-ah-20261028-170710.md`
- `docs/failures/f-ah-20261028-172424.md`
- `docs/failures/f-ah-20261028-194516.md`
- `docs/failures/f-ah-20261028-205112.md`
- `docs/failures/f-ah-20261028-205649.md`
- `docs/failures/f-ah-20261029-010650.md`
- `docs/failures/f-ah-20261029-013339.md`
- `docs/failures/f-ah-20261029-014104.md`
- `docs/failures/f-ah-20261030-192720.md`
- `docs/failures/f-ah-20261103-215501.md`
- `docs/failures/f-ah-20261103-222539.md`
- `docs/failures/f-ah-20261103-225058.md`
- `docs/failures/f-ah-20261104-000002.md`
- `docs/failures/f-ah-20261104-003132.md`
- `docs/failures/f-ah-20261104-171318.md`
- `docs/failures/f-ah-20261104-175634.md`
- `docs/human-input.jsonl`
- `docs/specs/abandon-live-lane.md`
- `docs/specs/acceptance-rules.md`
- `docs/specs/admit-dropped-paths.md`
- `docs/specs/admit-placeholder-id.md`
- `docs/specs/agent-sleep-network.md`
- `docs/specs/agent-supervisor.md`
- `docs/specs/agent-supervisor2.md`
- `docs/specs/chatgpt-app-helper-orphans.md`
- `docs/specs/chatgpt-app-request-volume.md`
- `docs/specs/chatgpt-app-windows-in-aerospace.md`
- `docs/specs/chatgpt-issue-wait.md`
- `docs/specs/codex-prompt-stdin.md`
- `docs/specs/controller-exhausted-tabs.md`
- `docs/specs/controller-placeholder-and-answers.md`
- `docs/specs/controller-resume-exhausted.md`
- `docs/specs/controller-terminal-resume.md`
- `docs/specs/controller.md`
- `docs/specs/cross-platform-compat.md`
- `docs/specs/failure-auto-resolve.md`
- `docs/specs/failures-json.md`
- `docs/specs/farm-session-rows.md`
- `docs/specs/followup-todo.md`
- `docs/specs/git-gate-hookspath-override.md`
- `docs/specs/guard-removal.md`
- `docs/specs/herdr-agent-identity.md`
- `docs/specs/herdr-ops-reviewer-tests.md`
- `docs/specs/herdr-ops-whole-tree-quotes.md`
- `docs/specs/human-input-notify.md`
- `docs/specs/human-input-stale.md`
- `docs/specs/infra-failure-phase2.md`
- `docs/specs/infra-failure-phase3.md`
- `docs/specs/inv-ask-owner.md`
- `docs/specs/inv-outside-codex4.md`
- `docs/specs/inv-pr-landing6.md`
- `docs/specs/investigate-answers-file.md`
- `docs/specs/investigate-one-role.md`
- `docs/specs/investigate-spec-writer.md`
- `docs/specs/investigate-tool.md`
- `docs/specs/lane-owned-not-forbidden.md`
- `docs/specs/leak-scan-no-writes.json`
- `docs/specs/multiple-main-sessions.md`
- `docs/specs/outside-check-oversized-file.md`
- `docs/specs/overlap-lanes.md`
- `docs/specs/owned-paths-derived.md`
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/script-owned-chatgpt-app.md`
- `docs/specs/script-owned-codex-ops.md`
- `docs/specs/script-owned-herdr-ops.md`
- `docs/specs/script-owned-leak-check.md`
- `docs/specs/script-owned-opencode-ops.md`
- `docs/specs/session-peer-identity.md`
- `docs/specs/skill-doc-decision-ids.md`
- `docs/specs/spec-format-behaviour.md`
- `docs/specs/spec-writing.md`
- `docs/specs/start-check-git-ref.md`
- `docs/specs/start-check-path-guess.md`
- `docs/specs/start-check-program-body.md`
- `docs/specs/t-ah-20261013-124717.md`
- `docs/specs/t-ah-20261013-210908.md`
- `docs/specs/t-ah-20261014-133428.md`
- `docs/specs/t-ah-20261015-132553.md`
- `docs/specs/t-ah-20261015-182517.md`
- `docs/specs/t-ah-20261016-182655.md`
- `docs/specs/t-ah-20261017-022732.md`
- `docs/specs/todo-drop.md`
- `docs/specs/todo-order.md`
- `docs/specs/todo-v3-after-landing.md`
- `docs/specs/todo-v3-blocked-wording.md`
- `docs/specs/todo-v3.md`
- `harness/config/hooks.toml`
- `harness/config/infrastructure-monitor.md`
- `harness/config/settings.toml`
- `harness/config/surfaces.toml`
- `harness/farm/attest.py`
- `harness/farm/close_lane.py`
- `harness/farm/collision_check.py`
- `harness/farm/controller.py`
- `harness/farm/hookcheck.py`
- `harness/farm/integrate.py`
- `harness/farm/integrate.sh`
- `harness/farm/open_lane.py`
- `harness/farm/registry.py`
- `harness/farm/sim/differential.py`
- `harness/farm/sim/model.py`
- `harness/farm/sim/runner.py`
- `harness/farm/spec.py`
- `harness/generated/AGENTS.md`
- `harness/global/CLAUDE.md`
- `harness/global/reference/HARNESS.md`
- `harness/global/reference/governance-decisions.md`
- `harness/global/reference/governance-failures.md`
- `harness/global/reference/governance-todo.md`
- `harness/hooks/exec_guard.py`
- `harness/hooks/git_gate.py`
- `harness/hooks/human_input_stale.py`
- `harness/hooks/render_guard.py`
- `harness/verify/receipt_run.py`
- `scripts/check.py`
- `scripts/check_always_loaded.py`
- `scripts/check_decision_records.py`
- `scripts/check_doc_pointers.py`
- `scripts/check_doc_roles.py`
- `scripts/check_failure_records.py`
- `scripts/check_leak_wiring.py`
- `scripts/check_repo_shape.py`
- `scripts/check_skill_lifecycle.py`
- `scripts/check_skill_policy.py`
- `scripts/check_superseded_citations.py`
- `scripts/check_todo.py`
- `scripts/git-hooks-global/commit-msg`
- `scripts/git-hooks-global/pre-commit`
- `scripts/git-hooks-global/pre-push`
- `scripts/git-hooks-global/reference-transaction`
- `scripts/git-hooks/commit-msg`
- `scripts/git-hooks/pre-commit`
- `scripts/git-hooks/pre-push`
- `scripts/git-hooks/reference-transaction`
- `scripts/global_hooks.py`
- `scripts/governance_docs.py`
- `scripts/governance_gate.py`
- `scripts/harnessctl.py`
- `scripts/hook_probe.py`
- `scripts/new_decision.py`
- `scripts/new_todo.py`
- `scripts/open_session.py`
- `scripts/render_harness.py`
- `scripts/repo_policy.py`
- `scripts/rika/rika.py`
- `scripts/run_todo_done.py`
- `scripts/setup_repo.py`
- `scripts/skillctl.py`
- `scripts/todo_v3.py`
- `skills/adopt/SKILL.md`
- `skills/chatgpt-app/scripts/agent.py`
- `skills/codex-ops/SKILL.md`
- `skills/codex-ops/reference/codex-manual.md`
- `skills/codex-ops/scripts/client.py`
- `skills/codex-ops/scripts/remeasure.py`
- `skills/codex-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/deadcode/scripts/deadcode.py`
- `skills/herdr-ops/SKILL.md`
- `skills/herdr-ops/reference/ops/hot-path.md`
- `skills/herdr-ops/reference/ops/multiwait.md`
- `skills/herdr-ops/reference/ops/readers-writers.md`
- `skills/herdr-ops/reference/ops/recipe-writer.md`
- `skills/herdr-ops/reference/ops/refusals.md`
- `skills/herdr-ops/reference/recipes.md`
- `skills/herdr-ops/scripts/_common.py`
- `skills/herdr-ops/scripts/_spec.py`
- `skills/herdr-ops/scripts/_start.py`
- `skills/herdr-ops/scripts/_worktree.py`
- `skills/herdr-ops/scripts/cleanup.py`
- `skills/herdr-ops/scripts/codex_client.py`
- `skills/herdr-ops/scripts/deliver.py`
- `skills/herdr-ops/scripts/flags.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/herdr-ops/scripts/smoke_live.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/tests/test_guards.py`
- `skills/herdr-ops/scripts/tests/test_outside_oversized.py`
- `skills/investigate/SKILL.md`
- `skills/investigate/scripts/script_ownership.json`
- `skills/leak-check/SKILL.md`
- `skills/leak-check/hooks/pre-commit`
- `skills/leak-check/hooks/pre-push`
- `skills/leak-check/leak_scan.py`
- `skills/leak-check/leak_scan.sh`
- `skills/leak-check/reference/gitignore-allowlist.md`
- `skills/leak-check/reference/operating-notes.md`
- `skills/leak-check/scripts/collect.py`
- `skills/leak-check/scripts/tests/test_collect.py`
- `skills/leak-check/tests/EVIDENCE.jsonl`
- `skills/leak-check/tests/no_writes.py`
- `skills/leak-check/tests/test_guards.py`
- `tests/EVIDENCE.jsonl`
- `tests/test_commit_auto.py`
- `tests/test_evidence_guards.py`
- `tests/test_failure_guards.py`
- `tests/test_harness_guards.py`
- `tests/test_harnessctl.py`
- `tests/test_investigate_rounds.py`
- `tests/test_pr_landing.py`
- `tests/test_skill_lifecycle.py`
- `tests/test_skillctl.py`

## Acceptance

`python3 -m pytest -q tests/test_commit_auto.py`
