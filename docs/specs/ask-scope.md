# ask-scope

## Aim

The owner is asked to confirm acts they need not decide, and the main session
takes on work that belongs to an investigation or a lane. In the main session's
transcript from 2026-12-14 02:00 to 2026-12-15 12:00 JST it asked 44
confirmations after merging repeats, and the owner judged that most fall into
one of those two kinds (owner, 2026-12-15:
「大半が、私に聞かなくていい or mainでは本来やらない作業をやった、に入ると思います」),
and that the same holds for agents other than the main session
(「多分これってmain以外も適用できるよね。ideaにしますかとか」). This work
settles, for every agent session on this machine, which acts it takes and
reports without asking, which stay the owner's, and which work the main session
hands on instead of doing, and puts that where every session loads it.

## Repository

~/harness/agent-harness

## Scope

1. No agent session asks the owner whether to record an idea row. What a
   session would offer as one it records itself as a row of a new status,
   `candidate`, and says in its report that it did; the owner's word turns a
   candidate into an idea row: `/main sort` proposes each candidate, as one
   numbered item, to be made an idea row or dropped, and carries out what the
   owner answers as it does merges and drops (owner, 2026-12-15: 「6a」).
   `harness/global/CLAUDE.md` says so, and
   `harness/generated/AGENTS.md` is rendered from it (owner, 2026-12-15:
   「q1聞くのをやめる。idea候補のものは、なんだろう多分ideaのstatus(候補？みたいなもの）を追加してそこにかけみたいなglobal規則にして良いと思います。」).
   The rule that an idea row is added only on the owner's word
   (d-ah-20261213-193546) stands for idea rows.
2. When a check or test command leaves processes running,
   `scripts/run_marks.py` records one candidate row for that repository's
   tests itself and tells no session; while such a candidate of that
   repository stands, it records none again (owner, 2026-12-15: 「7a」).
3. No session asks the owner whether to install the harness or restart the
   Supervisor after a landing: both already happen by themselves.
   `skills/main/SKILL.md` no longer says the install and the restart run "when
   the owner asks for them"; it says that the follow-main step installs after
   each landing on agent-harness's main and the Supervisor restarts itself onto
   landed code, and that `/main install` and `/main restart` remain for
   running them by hand. How a failed install is reported stays as it is. No
   new install is added (owner, 2026-12-15: 「q2a」; to the review finding that
   the install already runs after a landing: 「ok.問題ない」; to leaving out
   that a failed install reaches the main session: 「はい、その案で入れて」).
4. When the Supervisor ends without a stop, `harness/supervisor/lock_watch.py`
   starts it again once, by `supervisor.py start`, and its notice says that it
   did and what `start` printed. A Supervisor that lock_watch started and that
   ends without a stop again is not started by lock_watch; its notice goes to
   the main session, which starts it without asking the owner (owner,
   2026-12-15: 「8mainじゃね？対応するのは？通知来たこともあるし。てかこれは自動で一度起こすようにするべきにも見えるが.」).
5. `harness/global/CLAUDE.md` says that a session removes what it itself
   made once that has served, without asking, and says in its report that it
   did. It says nothing of acts a script performs under its own conditions,
   since items 3 and 4 leave no session to run the install or the restart, and
   it names no act that stays the owner's (owner, 2026-12-15:
   「q3残すものはaだが、これに関してはまあ別にどっかに書くべきことではないな。それ以外の私が関わる必要がない部分を機械的、自動化するだけで.」;
   「q4global.」; to the line on acts a script performs:
   「Aスクリプトが自分の条件を確かめて行う操作は、聞かずに行う→これ書く必要なくない？」).
6. The main session has a handbook of how it works, one file in
   agent-harness of at most 6,000 bytes. In Claude Code a `SessionStart` hook
   puts it into the context of a session whose working directory is a
   repository's main checkout when the event's source is `startup`, `clear`
   or `compact`, and prints nothing for `resume` and `fork`, whose context
   already carries the copy given before; a session in a worktree is given
   none. An investigate agent, which also works in the main checkout, is no
   main session: the hook gives none to a session that an investigation's
   `status.json` in that repository names as its agent's session, as
   `harness/supervisor/lock_watch.py` leaves such a session out when it looks
   for the main session. `harness/global/CLAUDE.md` says that a session whose
   working directory is a repository's main checkout and that is not an
   investigate agent reads the handbook, which is how a Codex main session,
   whose hooks run only once the owner has trusted them, comes to it (owner,
   2026-12-15:
   「あと普通にmainの手引書みたいなのはあった方が良いと思った。」; 「9a」; to the
   review findings on the hook's sources, its size and Codex's trust:
   「ok.問題ない」; to leaving out `resume` and `fork`: 「はい、その案で入れて」;
   to leaving out investigate agents: 「はい、その案で修正して」).
   It holds:
   - The main session replies in Japanese, short and plain, and names no id.
   - When the owner wants to take something up, the main session starts from
     `/main sort`, which takes in the candidates of item 1, and an
     investigation is started from what the sort leaves (owner, 2026-12-15:
     「あなたが何か取りかかりたいとき→main sortだ。今後は自動でideaが入ってくるだろうからそれを受け皿にする必要がある。」).
     Asked what to do next, it gives one recommendation.
   - It answers a Supervisor notice by `supervisor.py show` on the item, then
     `supervisor.py answer`.
   - It relays no question or finding between the owner and an investigate
     agent, and posts to an investigation's thread with
     `board post --thread` only for its own correction, a result that reached
     the wrong agent, or on the owner's word.
   - Items 1 and 5.
   It holds no rule an enforcer already holds, none Claude Code itself already
   gives a session, nothing of one piece of work, and none a decision in force
   contradicts.

## Verification

- Test: Over many reproducibly generated sequences of candidate records and
  `/main sort` answers, an idea row comes into being from a candidate only
  where an answer names that candidate, and `todo_v3.py ideas` and
  `todo_v3.py ready` list no candidate.
- Test: Over many reproducibly generated runs of check or test commands that
  leave processes in one or more repositories, exactly one candidate row
  stands for each repository's tests, and no session is sent a notice.
- Test: A Supervisor of the test's own state directory killed with `SIGKILL`
  is followed by a new Supervisor holding `supervisor.lock` and a notice saying
  lock_watch started it; that Supervisor killed with `SIGKILL` is followed by
  no Supervisor and a notice to the main session.
- Test: The handbook hook given a Claude Code `SessionStart` payload whose
  working directory is a main checkout prints the handbook into the session's
  context for each of the sources `startup`, `clear` and `compact`, and
  prints nothing for the sources `resume` and `fork`, for a working
  directory in a worktree, or for a session that an investigation's
  `status.json` in that repository names as its agent's session; the handbook
  is at most 6,000 bytes.

## Preconditions

- The global layer's `## Authority` section, whose last sentence was "The
  session decides and reports everything else" (d-ah-20261108-070047), was
  removed on 2026-12-11 by lane 3e2c65ef-1 (docs/specs/main-skill.md item 6).
  Claude Code tells a session to confirm acts that are hard to reverse or
  outward-facing "unless durably authorized". Measured on 2026-12-15 over the
  transcripts under `~/.claude/projects/-Users-ivymee-harness-agent-harness/`
  from 2026-12-04: assistant texts ending in an approval question per owner
  message were 166 / 1545 (0.107) before 2026-12-11 15:03 JST and 323 / 1090
  (0.296) after.
- The main session's "Working rules with the owner" and "Safety rules" exist
  only in its compaction summaries, are in no file, and are stricter than the
  decisions in force: they require the owner's direct word for every
  irreversible act, where d-ah-20261205-150502 lets the script that performs
  the act decide.
- Investigation agent-forum, not adopted on 2026-12-15, removes
  `main tell`, `investigate.py send`, `tell` and `link`, gives agents
  `scripts/board` in their place, and changes `skills/main/SKILL.md` and the
  `inv` skill to name `board` (its Scope item 9). This Spec is written against
  agent-forum as landed (owner, 2026-12-15:
  「あとagentforumの方でskill大改修やってるからそれと合わせる必要がある。」),
  and the two are linked with agent-forum landing first (owner, 2026-12-15:
  「はい」).
- `skills/main/SKILL.md` says the install and the restart run "when the owner
  asks for them".
- The Supervisor already restarts itself onto landed code when a landing
  changes a `.py` file under `harness/` or `scripts/`, and
  `integrate.follow_remote`, run by the follow-main step after each landing,
  already runs `harnessctl.py --machine mac-main install --replace
  --retire-legacy`; a failed one holds the step as an escalation, and
  answering it runs the follow, and so the install, again. On 2026-12-15 each
  of the ten landings on main from 11:41 to 12:29 was followed 4 to 36 seconds
  later by a render of that install under
  `~/.local/state/agent-harness/rendered/mac-main/`, and the main session's
  three installs that morning, each asked of the owner, came after the
  automatic one. Nothing starts a Supervisor that has died.
- Claude Code caps what a `SessionStart` hook puts into context at 10,000
  characters, and Codex spills `additionalContext` past 2,500 tokens. A Codex
  hook that is not managed runs only once the owner has trusted its exact
  definition.
- Measured on 2026-12-15 with Claude Code and a `SessionStart` hook printing
  a different marker on each run: the request after `--resume` carried the
  marker of the first start and that of the resume, and the request after
  `--resume --fork-session` carried those two and that of the fork.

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

- Controlling which work the main session takes on when the owner asks it
  for work (owner, 2026-12-15:
  「q5bだがここは別に何か制御とかをする必要はないね。そもそも、investigateでdev反映とかを本来やっておくべきものだと思うし.」).
- Listing the acts that stay the owner's (owner, 2026-12-15, item 5).
- Telling a stalled agent to continue and delivering a message that did not
  arrive: investigation agent-forum holds how agents talk to each other
  (owner, 2026-12-15: 「10a」).
- A Codex `SessionStart` hook for the handbook, managed or trusted by hand:
  a Codex main session comes to the handbook by the line of item 6 (owner,
  2026-12-15: 「今のままでいい、CLAUDE.mdの1行で」).

## Execution notes

- Item 1: `todo_v3.py` has the status `candidate` (no Spec, carries `summary` and `summary_date`, never ready,
  listed by neither `ideas` nor `ready`), `todo_v3.py candidate --summary` to record one, `candidates` to list them
  and `promote --row` to make one an idea row; `drop` ends a candidate as it ends any row. `merge`, `split`,
  `rewrite` and `reopen` refuse a candidate, and the refusal names `promote`. `scripts/main sort` adds
  `candidate_rows` to its file and `promote` to its commands, and `skills/main/SKILL.md` has each candidate as one
  numbered item, made an idea row or dropped. `harness/global/CLAUDE.md` has the rule, and
  `harness/generated/AGENTS.md` is rendered from it. Recording is serialised per repository by a lock in the
  common git directory: without it, racing recordings of one text each made a row, and the ones whose landing
  failed stayed in the row note to be carried later as duplicates.
- Item 2: `run_marks.after_command` runs `todo_v3.py candidate` for the repository, with one fixed summary that is
  also the key by which a standing candidate is found, and sends no notice. Its `session` argument, `tell_main`,
  `caller_session` and `integrate.row_session` are gone, and the three callers no longer pass a session. The
  stderr text and the lane test runner's `notify=False` are as before. A candidate that was made an idea row no
  longer stands as a candidate, so a later leftover records a new one.
- Item 3: `skills/main/SKILL.md` as the item says; `skills/main/scripts/script_ownership.json` has the new hash of
  the reviewed text. No code of the install or the restart changed.
- Item 4: `lock_watch.py` runs `supervisor.py --state-dir DIR start` once and records the started process and its
  start time in `lock_watch_started.json` of the state directory; a lock_watch whose own Supervisor matches that
  record does not start again. Measured with a real Supervisor on a scratch state directory: after `SIGKILL` a new
  Supervisor held `supervisor.lock` and its lock_watch matched the record; after a second `SIGKILL` no Supervisor
  stood. The notices were measured with stand-ins for `origins` and `send`, not delivered to a live session.
  Both notices go to the sessions that started the rows the Supervisor was working on, as the former notice did,
  and to the main session: of the sessions in the Supervisor's state, the latest registered one that is confirmed,
  not closed, no worker, not hosted, not the agent of a running investigation, reachable by a notice, and in
  agent-harness's main checkout (the fallback `command_watch.mains` uses by repository). The second says it is for
  the main session and that it starts the Supervisor without asking the owner. A `start` that fails or finds a
  Supervisor already holding the lock is reported in the same way as the second notice and records nothing.
  Measured on 2026-12-15: on the live state this picks the session that opened this lane; with no row in flight
  both notices reached a stand-in main session.
- Item 6: `harness/global/main-handbook.md` (1,244 bytes), `harness/hooks/main_handbook.py` and a `SessionStart`
  group in `harness/config/claude-settings.json`. The hook prints the handbook as plain standard output, which
  Claude Code adds to the context, for `startup`, `clear` and `compact` when the event's working directory has its
  git directory equal to its common directory, and prints nothing for `resume`, `fork` or a worktree. Measured
  with payloads for each source in a main checkout, a worktree and a directory that is no repository.
  `harness/global/CLAUDE.md` has the line for Codex main sessions. After the amendment of commit 5368a4fef, the
  hook also prints nothing when a `status.json` under `_dev/explore/` of that checkout names the payload's
  `session_id` as its agent's session: through `start.json` for a hosted agent, otherwise through the herdr ledger
  entry of its attempt, read by `investigation_tools.agent_session`, which `lock_watch.py` also uses. `lock_watch.py` leaves out the session of
  every such `status.json`, an ended investigation's included, and the global line names investigate agents.
  Measured on 2026-12-15: a scratch investigation's agent session got nothing for every source while another
  session got the handbook; on the live main checkout the ask-scope investigate agent is found and the session
  that opened this lane is not.
- The writer added no permanent test. The fixing review of round 1 added `tests/test_sort_candidates.py` as the
  reproduction of a defect it found: with no candidate standing, `/main sort` listed every idea row as a candidate.
  The fixing review of round 3 added
  `tests/test_codex_forms_check.py::test_the_codex_forms_check_takes_no_forked_copy_of_the_shell_for_the_command`
  as the reproduction of a defect outside this Spec that failed the common check now and then:
  `command_watch.look_for_codex_forms` took the copy a login shell forks to run a line of its profile, which carries
  the shell's own arguments until it execs, for the command. `python3 scripts/check.py` passes.
