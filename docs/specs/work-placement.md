# Work material lives where the owner prepared it, and leaves when its work ends

## Scope

### The owner's words (verbatim)

- 2026-11-10: 「したい、というよりも本来NGだよね、これはハーネスがわで禁止しちゃんと永続的に本来管理されるはずの場所におくべきだよね、というのが言いたい」
- 2026-11-10: 「git外にあるのがだめ、というよりも引用する場所として間違ってるだろ、みたいな感じかな. tmpとかprivateとかlocalって人間は知らない場所なんだよ。だって人間が用意していない、claudecode harness側とかが用意している環境だから.」
- 2026-11-10: 「docs配下は問題ない.それは仕様だわ。私の作ったharnessだから.でも/tmp、/private、~/.local、~/.claude/projectsはまじで知らぬ」
- 2026-11-10, on learning that this harness's own scripts default to
  `~/.local/state/...`: 「あらま。それはよくないな。なぜそうなったのか理解したい」
- 2026-11-10: 「ほんらいrepoに入るべきものと外に出すべきものを切り分けたい」
- 2026-11-10, on the sizes of `_dev/explore/` and `_dev/farm/`:
  「_dev/explore/デカすぎんだろ。farmも」「それは困りますね. mergeされる、もしくはいづれかのタイミングでdropされるとそこらへん関連の作業repo全削除するようにしたい.」
- 2026-11-10, on worktrees and copies spread across repositories:
  「全部結びつきが必要だね。」
- 2026-11-10, answering where material outside git moves, whether only new
  records are held to the rule, whether merge or drop removes material by
  itself, whether a piece of work is one TODO row, and whether material left
  today is cleaned: 「1置き場自体は今のままでいいそれ以上の作業は今回やらない. 2はい. 3mergeやdropをtriggerにするという意味です. 4基本的にそれで良いと思うが、それで不整合がある可能性があるなら教えてほしい. 5今後消す。が私の想定であれば完成したシステムでは消せないと思うよ。だって紐づいていないもの。違うなら教えて.」
  This keeps every place where material lives today: no default moves,
  except the place for designs, which the owner's later answer below
  moves from `_dev/plan/` to `docs/specs/` (item 5).
- 2026-11-10, answering whether work with no row is left alone, whether
  material of rows that ended before this behaviour is traced and removed,
  and whether the 11 Specs that name these places are rewritten:
  「1a 2これから. … 4a」 (1a: work with no row is out of scope and nothing
  untied is removed; 4a: only new records are held to the rule, existing
  Specs stay as they are).
- 2026-11-10, answering which records the rule holds and how this Spec,
  which names those places itself, is treated: 「decisionの引用だけかな.別にspecはmergeされるでしょ？」
  This narrows the rule from every governance record to decision records.
- 2026-11-10, answering whether a failure account or an install path in a
  decision is caught too, and whether the bare word `scratchpad` is caught:
  「1はい.あと君が止まる、と言っているのが気になる。これは止まる、ではなく違反検知しerror文に引用元の内容自体をdecisionにかけ、みたいな感じで報告する形が良いと思う. 2止める」
- 2026-11-10, answering whether a dropped row's lane commits and changes
  that are not in main are removed too, and which other material is tied:
  「1消す 2候補は?」; then, to tying the controller state, the candidate
  receipts and the landing attestations of the row's lanes: 「YES」
- 2026-11-10, answering what happens when a dropped row's lane still has a
  working worker tab: 「dropはいかなる時でもtriggerにする.」
- 2026-11-11, answering whether a dropped row's open PR is closed and its
  remote lane branch deleted, or only local material is removed: 「a」
- 2026-11-11, answering whether the records herdr-ops keeps for a lane's
  runs (reports, ledgers, events, traces) and the lane-run index are
  removed too, although `FAILED <test>` counts have been read from them: 「a」
- 2026-11-11, answering whether the investigate agent's own transcript,
  which sits in the main checkout's Claude Code project directory beside
  the owner's other sessions and which no record ties to the row, is left
  alone: 「a」
- 2026-11-11, answering whether a new decision naming a tool-prepared
  place is refused with the error that tells the writer to put the cited
  content into the decision, and fails the lane's check, or is only
  warned about: 「a」 (refused, and the lane fails). This settles 「止まる、ではなく」
  above: what the owner asked for is the error that says how to fix the
  record, not the absence of a stop.
- 2026-11-11, answering whether a new decision is also refused when it
  cites `_dev/explore/NAME/` or `_dev/farm/rounds/<lane>`, which are removed
  when their row ends (16 existing decisions cite them): 「a」
- 2026-11-11, on refusing every path under `_dev/` in a new decision,
  given that `_dev/plan/` and `_dev/archive/` are tracked:
  「もうdev全部拒否でもありなのか？」「planってもう使っていないと思うけど。」;
  then, answering whether a decision is refused only when it names a file
  inside `_dev/` or whenever a `_dev/` name appears: 「a」 (only a file
  inside; a directory named alone is allowed); then, asked why a decision
  may name `_dev/explore/` or `_dev/farm/` alone: 「い。だね。でそもそも消すものを書く必要がないよね。これスクリプトで消えるんでしょ？」
  (every path beginning `_dev/` is refused; a decision about such a
  directory need not name it, since the script that removes it does).
- 2026-11-11, answering whether a writing herdr-ops run made outside a
  lane, whose `task_id` is the row's id, has its `deleg/*` worktree and
  branch removed, or whether runs outside a lane are out of scope: 「b」
  (out of scope).
- 2026-11-11, answering whether Claude Code's per-session temporary trees
  under `/private/tmp/claude-<uid>/<project>/` of a row's lane worktrees
  and bare checks are left out because they are small and the OS clears
  `/tmp`: 「消す対象にする.　量とかじゃない。」
- 2026-11-11, answering, after learning that MSprimary (48 decisions)
  and TDF (22, the latest 2026-11-10) still cite `_dev/plan/` and that
  `scripts/new_decision.py` serves every repository, whether the `_dev/`
  refusal holds only in agent-harness, in every repository, or in every
  repository with tracked `_dev/` allowed: 「q. planを使うと言う設計自体廃止する.」
- 2026-11-11, answering where new designs live, what becomes of what
  `_dev/plan/` holds, and whether the tools reading `_dev/plan/` change:
  「1 s1 2 kk1 3 t1」 (`docs/specs/` in every repository; existing files
  stay; the tools are left alone).
- 2026-11-11, answering whether material a process the removal does not
  stop still uses (such as the owner's own Claude Code session in a lane
  worktree) is kept and reported or removed anyway, and whether what was
  kept is retried by the controller's later passes or only reported:
  「1a 2i」 (kept and reported; retried until gone).
- 2026-11-10, on an investigation that is never adopted:
  「adoptされなかった場合を考慮して、dropでもtriggerにすると発言した.」

### Now

- Tool-prepared places are `/tmp`, `/var`, everything under `/private`
  (`/tmp` and `/var` are `/private/tmp` and `/private/var` on macOS),
  `~/.local/` and
  `~/.claude/projects/`: the operating system, Claude Code or this
  harness's own code made them, not the owner. Their names, counted as
  `/private/tmp`, `/private/var`, `/tmp/`, `~/.local/`, `.local/state`,
  `.local/share`, `~/.claude/projects` or `scratchpad`, appear in
  117 of 1034 files under `docs/decisions/units/`, 1 under
  `docs/decisions/relations/`, 2 under `docs/failures/` and 11 under
  `docs/specs/` (counted 2026-11-10); 1 of the row state records under `docs/rows/`; none in `AGENTS.md`.
- The harness's own code defaults to `~/.local/state/`:
  `AGENT_HARNESS_STATE` (default `~/.local/state/agent-harness`, introduced in
  commit `254842759` with no decision on the location) read by
  `scripts/harnessctl.py`; `scripts/skill_identity.py`;
  `harness/supervisor/supervisor.py` (supervisor socket, lock and live
  sqlite, and herdr-ops runs as failure evidence);
  `harness/infrastructure/monitor.py`; `scripts/skillctl.py`;
  `scripts/status_view.py`; `scripts/prune_tests.py`;
  `skills/chatgpt-app/scripts/ask.py`; `skills/codex-ops/scripts/client.py`
  and its copy `skills/herdr-ops/scripts/codex_client.py`; and herdr-ops runs,
  delegation worktrees and `skills/herdr-ops/scripts/smoke_live.py`'s smoke
  repository under `~/.local/state/herdr-ops/`.
- Inside this repository, gitignored: `_dev/explore/` (13G),
  `_dev/farm/rounds/` (2.2G), `_dev/farm/controller/`,
  `_dev/farm/candidates/`, `_dev/farm/attest/`, `runs/`. Nothing in the
  tree writes `_dev/farm/attest/` any longer; its files, the last dated
  2026-10-28, are left from an earlier landing route.
  `skills/herdr-ops/scripts/outside_check.py` snapshots a full checkout into
  `opus-work/` of each round part (about 47M each) and nothing removes it;
  the Claude Code session the outside check runs there is forgotten at the
  end of each rally (`forget_opus_session`), its transcript and empty
  project directory removed. An investigation's bare check runs Claude
  Code with `--no-session-persistence` in a clone under
  `_dev/explore/NAME/bare-N-…/`; Claude Code still writes large tool results
  under a `~/.claude/projects/` directory named after that clone's path.
- Every investigation starts from an idea row: `scripts/investigate.py`
  writes it as `idea_row` in `_dev/explore/NAME/status.json`, and `/adopt`
  admits the Spec into that row.
- Records are one file each, never rewritten (`scripts/records.py`): a row's
  state is its newest state record under `docs/rows/`; a lane's open record
  under `docs/lanes/opened/` ties it to its worktree and, through its
  optional `row_id`, to its row, and its close record is a file under
  `docs/lanes/closed/`; each human-input item is a file under
  `docs/human-input/items/`. `contracts/lanes.jsonl`, `docs/TODO.jsonl`
  and `docs/human-input.jsonl` are old shared files no tool reads but
  `records.py migrate`. `_dev/farm/rounds/` holds a lane's round directory `<lane>` and, when a round is exhausted, its
  continuations `<lane>-c1`, `<lane>-c2` and so on. While a lane is driven,
  `harness/farm/controller.py` holds `_dev/farm/controller/<lane>.lock`,
  runs `skills/herdr-ops/scripts/round.py` into those directories and
  rewrites `<lane>.json` after every round outcome. `skills/herdr-ops/scripts/spawn.py` records
  `task_id` on every run's ledger entry, taken from `--task-id` or, when
  none is given, from the run's `--name`, and registers the run's
  Supervisor work record with that value as its `row`; the Supervisor
  drops that record once the run finishes. A `--write` run given no
  `--worktree` gets a `deleg/*` branch and a worktree under
  `~/.local/state/herdr-ops/worktrees/` cut by
  `skills/herdr-ops/scripts/_worktree.py` `cut()`, in a farm repository
  too, although that module's docstring says it never cuts one there; this
  repository held no `deleg/*` branch on 2026-11-11.
- Of 214 rows under `docs/rows/`, 5 were dropped by CONSOLIDATE (the last
  on 2026-10-21) and none by REMAINDER.
- `scripts/explore_sweep.py`, run daily by
  `harness/launchd/com.ivymee.explore-sweep.plist`, moves a direct child of
  `_dev/explore/` to the Trash once nothing under it changed for `--days`
  days and no process holds it open, but never one holding `owner-words.md`
  or `status.json`. `scripts/investigate.py` copies each earlier
  investigation's `owner-words.md` into every bare-check snapshot as
  `_dev/owner-words/NAME.md`, because HEAD lacked those words. All 22
  directories holding one have a `status.json` without `idea_row`: they
  predate idea rows, so no row ties them and this behaviour never removes
  them or their owner words.
- A row ends in `scripts/todo_v3.py`, each time by one new state record and
  committed on main only in a repository with no `.agent-harness.json`,
  which lands locally (`todo_v3.commit_local`), in these ways: `reconcile` DONE,
  REMAINDER or CONSOLIDATE, `drop`, `land` (an idea row done by its merged
  PR), and `close_replaced_rows` (a row dropped once its replacement is
  done). A DONE reconciliation also marks done the
  next-step rows the landed row carried. With a configured GitHub main, as
  here, the row's reconciliation and the lane's close record are built at
  each push into a record commit in the lane's PR (`publish_ready`,
  `record_commit`, `spec.finish` in `harness/farm/integrate.py`), before
  the owner merges. After the merge, `integrate.follow_remote`
  fast-forwards local main to the fetched GitHub main and runs
  `close_lane.py --after-merge` (`remove_closed`) for every lane whose
  close record that fast-forward brought in. Ordinarily the controller
  calls it at the start of every pass (`Controller.follow_main()` in
  `pass_once`), holding no lane lock; later in that pass a landing lane
  whose registry now shows `closed_at` is saved as `closed` in
  `_dev/farm/controller/<lane>.json` before `Controller.finished()` would
  run `finish_merged`. `finish_merged`, from `Controller.finished()` while
  it holds `<lane>.lock` or from `integrate.sh <lane>` by hand, calls
  `follow_remote` too. Every
  judgement against main uses the configured remote's main as fetched.
  Only local landing (no configured GitHub main) writes
  `_dev/farm/candidates/<lane>.json` and reads it back when a failed
  reconciliation is retried.
- `.agent-harness.json` sets `landing_mode` `pr` for this repository: a
  lane lands through a GitHub PR from the remote branch `lane/<lane>`, and
  `harness/farm/integrate.py` keeps a PR journal at
  `<git common dir>/agent-harness-pr/<lane>.json`. The GitHub repository has
  `delete_branch_on_merge` set (read 2026-11-11), so a merged PR's head
  branch is deleted by GitHub; a PR left open keeps its branch.
- `harness/farm/close_lane.py` writes the lane's close record under
  `docs/lanes/closed/` in the main checkout, committing it on main only in
  a repository with no `.agent-harness.json` (`todo_v3.commit_local`); here a
  lane closed without a merge reaches main in the session's records PR. It
  removes a lane's worktree, its branch and the
  worktree's Claude Code project directory, closes the lane's herdr worker
  tabs and removes its herdr runs' scratch, once the lane's commits are in the
  target. Delegation worktrees in other repositories, round snapshots,
  explore directories and local branches whose remote is gone have no such
  step, and no record ties a piece of work to all of its copies, worktrees
  and branches across repositories.

- `_dev/plan/` in agent-harness last gained a file on 2026-10-17, and its
  last citing decision is d-ah-20261027-194106; Specs live under
  `docs/specs/`. MSprimary and TDF have no `docs/specs/` and added files to
  `_dev/plan/` on 2026-11-06; 48 and 22 of their decisions cite it. The
  global repository shape and `scripts/check_repo_shape.py` `REQUIRED`
  name `_dev/plan/` and not `docs/specs/`; `scripts/setup_repo.py` creates
  `REQUIRED`.

### Finished behaviour

1. **A new decision that cites a tool-prepared place or a drafts place is
   reported.** A
   tool-prepared place is any path under `/tmp`, `/var`, `/private`
   (which includes `/private/tmp`, `/private/var` and the system temporary
   directory `/var/folders/…` Python's `tempfile` uses on macOS), `~/.local/` or
   `~/.claude/projects/`, whether the home directory is written `~`,
   `$HOME` or as its absolute path, and the word `scratchpad`. A drafts
   place is any path beginning `_dev/`, such as `_dev/explore/`,
   `_dev/explore/NAME/report.md`, `_dev/farm/rounds/<lane>` or
   `_dev/plan/X-design.md`; the global repository shape calls `_dev/`
   drafts. What is gitignored there (`_dev/explore/` and the farm's
   runtime directories) never reaches main, and item 3 removes what in it
   is tied to a row. The tracked rest (`_dev/plan/`, `_dev/archive/` and a
   few files) holds drafts: item 5 retires `_dev/plan/` as the place for
   designs, and `_dev/archive/` holds frozen ones. This holds in every
   repository, since `scripts/new_decision.py` and
   `scripts/check_decision_records.py` serve every one. A
   decision about one of those directories names it in words, such as
   "the investigation directory"; the path is in the code that makes or
   removes it. An error is reported for
   each new decision unit or relation whose text names either kind, in both places a new
   record passes, in the ledger each finds as it does today
   (`docs/decisions`, `report/decisions` in MSprimary, or `decisions`):
   `scripts/new_decision.py unit` and `relation` report it
   and write nothing, as they already refuse a defective body before any
   file exists; and `scripts/check_decision_records.py`, and so the
   repository's common check that judges a lane, reports it for each file
   under the ledger's `units/` or `relations/` that the
   checked tree holds and the configured remote's `main`, as fetched for
   the judgement (the local `main` where none is configured), does not. A record
   already on `main` never fails, whatever its date, so no record on main
   has to be rewritten. A lane open when this behaviour lands that
   already holds such a record is an unusual case this Spec leaves
   undecided. The error names the record, quotes
   the place as written, and tells the writer to put the content the record
   draws from that place into the decision itself instead of citing the
   place. This holds wherever the name appears in the text, including an
   account of a failure and an install path. Decisions already on main stay
   as they are. Specs, failure records, TODO rows and `AGENTS.md` are not
   held to this rule.
2. **Every piece of work is tied to all of its material.** A piece of work is
   one TODO row; an investigation belongs to the idea row it started from
   and leaves when that row ends. A row's material is:
   - each lane whose open record under `docs/lanes/opened/` has that
     `row_id`, with the
     lane's worktree, its lane branch and the worktree's Claude Code project
     directory;
   - each directory under `_dev/farm/rounds/` made for one of those lanes,
     `<lane>` and every continuation `<lane>-cN`,
     including every `opus-work/` snapshot `skills/herdr-ops/scripts/outside_check.py`
     cuts inside it;
   - the controller state `_dev/farm/controller/<lane>.json`, the lane's
     lock file `_dev/farm/controller/<lane>.lock`, and the lane's
     review record `_dev/farm/controller/reviews/<lane>.json`, and the
     answer files `_dev/farm/controller/answers/<id>.txt` and `<id>.owner`
     of each human-input item under `docs/human-input/items/` whose `lane` is
     that lane, written by
     `harness/farm/controller.py`, and the
     candidate receipt `_dev/farm/candidates/<lane>.json` and the PR journal
     `<git common dir>/agent-harness-pr/<lane>.json`, both written by
     `harness/farm/integrate.py`;
   - the lane-run index `<git common dir>/herdr-ops/lane-runs/<lane>.txt`
     that `skills/herdr-ops/scripts/spawn.py` writes, and every herdr-ops
     run it lists, records included (reports, ledgers, events, traces),
     wherever the run sits; `skills/herdr-ops/scripts/scratch.py` keeps
     those records today when a lane closes. A run listed there runs in the
     lane's own worktree, so it cuts no `deleg/*` worktree;
   - the lane's remote branch `lane/<lane>` that `harness/farm/integrate.py`
     pushes to the configured remote, while it still exists there, and an
     open PR from it, which is closed without merging before the branch is
     deleted;
   - for each lane worktree above, the Claude Code project
     directory under `~/.claude/projects/` its own transcripts show was used
     from that worktree, as `harness/farm/close_lane.py` establishes for a
     lane today, and the directory of the same `<project>` name under
     Claude Code's temporary directory (`/private/tmp/claude-<uid>/<project>/`
     on macOS), which holds one tree per session run from that worktree.
     The two go together, in the same close;
   - the Supervisor's work records for the row's lanes (`lane:<lane>`), for
     the lane runs above and for the investigation's own run, tied to the row
     through the investigation directory's `status.json` rather than by
     its `task_id` (its `row` is the
     investigation's NAME and its ledger lies inside `_dev/explore/NAME/`),
     which `harness/supervisor/supervisor.py` drops
     the way it drops finished work, so none is left with a fault about a
     removed file;
   - the investigation directory `_dev/explore/NAME/` whose `status.json`
     names the row as `idea_row`, made by `scripts/investigate.py`, and,
     while it is untracked, the Spec `docs/specs/NAME.md` that
     investigation's `start` created, and the Claude Code project
     directory under `~/.claude/projects/` and the per-session tree under
     Claude Code's temporary directory (`/private/tmp/claude-<uid>/<project>/`
     on macOS) each bare check's clone gives.
     Such a directory is tied by a record `scripts/investigate.py bare`
     keeps in the investigation directory. The directory holds the
     investigation's whole herdr-ops run (`herdr/ledger.json`, its trace and
     owner record), so the run goes with it.
3. **Material leaves when its row ends.** Whenever a row's status becomes
   `done` or `dropped`, by whichever `scripts/todo_v3.py` path ends it
   (merged and reconciled DONE, `land`, `drop`, REMAINDER, CONSOLIDATE, or
   dropped as replaced; an idea row whose investigation was never adopted
   included), everything item 2 lists for the row is removed, with no
   further word from the owner. Each of those endings is already the
   owner's act: `drop` refuses without the owner's words, and a merge onto
   main is the owner's to decide under the global Authority rule; the
   owner's word that merge and drop are the trigger is the owner's
   decision for the deletions, stops, abandoned commits and closed PRs
   that follow, so the Authority rule stands unchanged.
   - The removal runs once the main checkout holds the row's ending state
     record, done by the process that put the record there, for every row
     whose ending record arrived (a merged PR's fast-forward can bring the
     landed row, its carried next steps, rows it dropped and rows of other
     lanes at once). Once a lane's
     controller state is removed, the controller does not write it again,
     the `closed` it saves today for a lane whose registry shows
     `closed_at` included.
   - Before anything is removed, every process still working for any lane
     of the row, the landed one included, is stopped: a herdr worker still
     live in a run tied to the lane (which an ordinary close keeps), the
     controller's driver of the lane (the process that holds
     `_dev/farm/controller/<lane>.lock`, other than the process doing the
     removal) and the `round.py` it runs. None of
     them writes the lane's material again.
   - Any other lane of an ended row that is still open is closed by the
     removal itself, first, the way
     `harness/farm/close_lane.py --readmit` closes one: unlanded commits are
     abandoned and named in the lane's close record under
     `docs/lanes/closed/`, uncommitted changes are discarded with the
     worktree, and the close record is committed only as
     `close_lane.py` commits one. Its working processes are already stopped
     by the bullet above, so the close is not refused for a working worker
     tab as `--readmit` refuses one today; the lane's herdr worker tabs are
     closed and their runs' scratch removed as any close does.
   - An investigation's live agent tab is closed through its herdr ledger
     the way `/adopt` closes it, with `cleanup.py --discard-unfinished` so a
     tab that has published no report yet is closed too, and a bare check still running for it (a
     detached `scripts/investigate.py bare` process that `idle` started) is
     stopped, before its directory is removed.
   - Nothing is removed while a process may still use it. Material a
     process the bullet above does not stop still uses, such as the
     owner's own Claude Code session open in a lane worktree, is kept, not
     removed.
   - The removal reports each path and branch it removed, and each one it
     kept with the reason and the command that removes it. What it kept
     is written to `_dev/farm/controller/leftover/<row>.json`, and each
     later pass of the controller (`harness/farm/controller.py`) tries
     that material again, removing what no process uses any longer, until
     nothing is left, when the file goes too. Otherwise, a row whose
     material was already removed is skipped: when a dropped row's ending record, and the close
     records of the lanes its removal closed, later reach main through the
     session's records PR and `follow_remote` brings them in, nothing is
     removed or reported again, and what is already gone is not a failure.
4. **Only tied material is removed.** Material no record ties to a row is
   never removed by this behaviour. Rows that ended before this behaviour
   lands are not traced back; only rows that end after it have their
   material removed.
5. **Designs live under `docs/specs/` in every repository, not under
   `_dev/plan/`.** The global repository shape in
   `harness/global/CLAUDE.md` no longer names `_dev/plan/` and names
   `docs/specs/` as the place for Specs, the settled designs, written in
   the form agent-harness's Specs take (`docs/specs/spec-writing.md`, with
   the `Scope` and `Owned paths` headings `scripts/todo_v3.py` reads),
   which is the only Markdown `scripts/check_repo_shape.py` already accepts
   there; a free-form `<topic>-design.md` is not such a file;
   `harness/generated/AGENTS.md` is rendered from it as before.
   `scripts/check_repo_shape.py` requires `docs/specs/` in place of
   `_dev/plan/`, so `scripts/setup_repo.py`, which creates what that check
   requires, creates `docs/specs/` and no longer `_dev/plan/`. A
   repository that lacks `docs/specs/`, as MSprimary and TDF do, is
   reported by the shape check as missing it, as for any other drawn
   entry, and `setup_repo.py --root` creates it there, keeping every
   existing file; an empty drawn directory is not tracked by git and is
   treated as every empty drawn directory is today. What
   `_dev/plan/` already holds in any repository stays where it is, so the
   decisions that cite it still resolve.

### Non-goals

- Moving any default location, including those under `~/.local/state/`,
  other than the place for designs that item 5 moves.
- Work started without a row, such as a herdr-ops delegation in another
  repository or an experiment under `_dev/explore/` that no investigation
  made.
- Rewriting existing records that name a tool-prepared place.
- Landing attestations under `_dev/farm/attest/`: the owner agreed to tie
  them, but nothing in the tree writes one any longer, so no row that ends
  after this behaviour lands has one. The candidate receipt differs: local
  landing still writes it, so it stays tied.
- The controller's per-pass logs under `_dev/farm/controller/log/`, named
  by time and process id, not by lane.
- Uncommitted edits an investigation left to a Spec already in HEAD; they
  stay in the main checkout.
- The investigate agent's own Claude Code transcript, kept in the main
  checkout's project directory under `~/.claude/projects/`, and its
  per-session tree under Claude Code's temporary directory; no record
  ties either to the row.
- herdr-ops runs made outside a lane, other than an investigation's own
  run, and the `deleg/*` worktrees and branches they cut, even when their
  `task_id` is a row's id.
- Holding Specs, failure records, TODO rows or `AGENTS.md` to the rule.
- Moving or removing what `_dev/plan/` already holds, and changing the
  tools that read it (`scripts/check_plan_citations.py`, the owned-path
  exclusion of `_dev/plan/` in `scripts/todo_v3.py`).

## Owned paths

- `.agent-harness.json`
- `.gitignore`
- `AGENTS.md`
- `CLAUDE.md`
- `README.md`
- `WINDOWS.md`
- `_dev/demo/stage3-violation.log`
- `_dev/demo/stage5-violation.log`
- `_dev/measure/2026-08-12-seats-first-real-panel/seat-findings.json`
- `docs/failures/collected.jsonl`
- `docs/failures/failures.jsonl`
- `docs/human-input.jsonl`
- `docs/specs/abandon-live-lane.md`
- `docs/specs/acceptance-rules.md`
- `docs/specs/acceptance-scope-gate.md`
- `docs/specs/admit-dropped-paths.md`
- `docs/specs/admit-placeholder-id.md`
- `docs/specs/agent-sleep-network.md`
- `docs/specs/agent-supervisor.md`
- `docs/specs/agent-supervisor2.md`
- `docs/specs/agent-whoami.md`
- `docs/specs/away-mode.md`
- `docs/specs/chatgpt-app-after-redesign.md`
- `docs/specs/chatgpt-app-after-reply-last.md`
- `docs/specs/chatgpt-app-effort-record.md`
- `docs/specs/chatgpt-app-fetch-429.md`
- `docs/specs/chatgpt-app-helper-orphans.md`
- `docs/specs/chatgpt-app-no-focus.md`
- `docs/specs/chatgpt-app-replace-held-draft.md`
- `docs/specs/chatgpt-app-reply-last-message.md`
- `docs/specs/chatgpt-app-request-module-minors.md`
- `docs/specs/chatgpt-app-request-module.md`
- `docs/specs/chatgpt-app-request-volume.md`
- `docs/specs/chatgpt-app-windows-in-aerospace.md`
- `docs/specs/chatgpt-issue-wait.md`
- `docs/specs/codex-prompt-stdin.md`
- `docs/specs/commit-auto.md`
- `docs/specs/continue-outcome.md`
- `docs/specs/controller-exhausted-tabs.md`
- `docs/specs/controller-placeholder-and-answers.md`
- `docs/specs/controller-resume-exhausted.md`
- `docs/specs/controller-terminal-resume.md`
- `docs/specs/controller.md`
- `docs/specs/cross-platform-compat.md`
- `docs/specs/cross-platform-mac-linux.md`
- `docs/specs/direct-fix.md`
- `docs/specs/explainer-skill.md`
- `docs/specs/failure-auto-resolve.md`
- `docs/specs/failure-group-f-ah-20261005-012844.md`
- `docs/specs/failure-group-f-ah-20261005-013018.md`
- `docs/specs/failure-group-f-ah-20261005-013019.md`
- `docs/specs/failure-group-f-ah-20261005-013020.md`
- `docs/specs/failure-group-f-ah-20261005-015947.md`
- `docs/specs/failures-json.md`
- `docs/specs/farm-other-repo.md`
- `docs/specs/farm-session-rows.md`
- `docs/specs/followup-todo.md`
- `docs/specs/guard-removal.md`
- `docs/specs/hand-steps.md`
- `docs/specs/herdr-agent-identity.md`
- `docs/specs/herdr-ops-review-roles.md`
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
- `docs/specs/investigate-formal-spec.md`
- `docs/specs/investigate-one-role.md`
- `docs/specs/investigate-records-out-of-explore.md`
- `docs/specs/investigate-session.md`
- `docs/specs/investigate-spec-writer.md`
- `docs/specs/investigate-tool.md`
- `docs/specs/lane-owned-not-forbidden.md`
- `docs/specs/lane-review.md`
- `docs/specs/leak-check-supervisor.md`
- `docs/specs/local-main-pr-only.md`
- `docs/specs/main-sync.md`
- `docs/specs/ops-clients.md`
- `docs/specs/outside-check-material-size.md`
- `docs/specs/outside-check-oversized-file.md`
- `docs/specs/outside-check-split-material.md`
- `docs/specs/outside-check-split-threshold.md`
- `docs/specs/overlap-lanes.md`
- `docs/specs/owned-paths-derived.md`
- `docs/specs/quota-remaining-label.md`
- `docs/specs/readmit-open-lane.md`
- `docs/specs/retire-tabby-cmux-grok.md`
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/row-replacement.md`
- `docs/specs/script-owned-chatgpt-app.md`
- `docs/specs/script-owned-codex-ops.md`
- `docs/specs/script-owned-herdr-ops.md`
- `docs/specs/script-owned-leak-check.md`
- `docs/specs/script-owned-opencode-ops.md`
- `docs/specs/session-claim-unchecked.md`
- `docs/specs/session-peer-identity.md`
- `docs/specs/skill-commands.md`
- `docs/specs/skill-doc-decision-ids.md`
- `docs/specs/sleep-timeout-spent-retry.md`
- `docs/specs/spec-bare-check.md`
- `docs/specs/spec-format-behaviour.md`
- `docs/specs/spec-writing.md`
- `docs/specs/start-check-git-ref.md`
- `docs/specs/start-check-path-guess.md`
- `docs/specs/start-check-program-body.md`
- `docs/specs/status-view.md`
- `docs/specs/t-ah-20261013-124717.md`
- `docs/specs/t-ah-20261013-210908.md`
- `docs/specs/t-ah-20261014-133428.md`
- `docs/specs/t-ah-20261015-132553.md`
- `docs/specs/t-ah-20261015-182507.md`
- `docs/specs/t-ah-20261015-182517.md`
- `docs/specs/t-ah-20261016-182655.md`
- `docs/specs/team-repo.md`
- `docs/specs/todo-drop.md`
- `docs/specs/todo-order.md`
- `docs/specs/todo-v3-after-landing.md`
- `docs/specs/todo-v3-blocked-wording.md`
- `docs/specs/todo-v3.md`
- `docs/specs/tool-simplify.md`
- `harness/config/hooks.toml`
- `harness/config/infrastructure-monitor.md`
- `harness/farm/close_lane.py`
- `harness/farm/controller.py`
- `harness/farm/integrate.py`
- `harness/farm/integrate.sh`
- `harness/farm/open_lane.py`
- `harness/farm/registry.py`
- `harness/farm/spec.py`
- `harness/generated/AGENTS.md`
- `harness/global/CLAUDE.md`
- `harness/global/reference/HARNESS.md`
- `harness/global/reference/governance-decisions.md`
- `harness/global/reference/governance-failures.md`
- `harness/hooks/human_input_stale.py`
- `harness/hooks/render_guard.py`
- `harness/hooks/spec_guard.py`
- `harness/hooks/supervisor_signal.py`
- `harness/hooks/supervisor_waiter.py`
- `harness/infrastructure/monitor.py`
- `harness/launchd/com.ivymee.explore-sweep.plist`
- `harness/supervisor/supervisor.py`
- `harness/supervisor/wake_codex.py`
- `harness/supervisor/wake_herdr.py`
- `harness/verify/receipt_run.py`
- `scripts/check.py`
- `scripts/check_decision_records.py`
- `scripts/check_failure_records.py`
- `scripts/check_plan_citations.py`
- `scripts/check_records.py`
- `scripts/check_repo_shape.py`
- `scripts/check_skill_lifecycle.py`
- `scripts/check_skill_policy.py`
- `scripts/check_superseded_citations.py`
- `scripts/check_todo.py`
- `scripts/explore_sweep.py`
- `scripts/git-hooks-global/reference-transaction`
- `scripts/git-hooks/post-merge`
- `scripts/git-hooks/pre-commit`
- `scripts/git-hooks/reference-transaction`
- `scripts/governance_docs.py`
- `scripts/governance_gate.py`
- `scripts/harnessctl.py`
- `scripts/investigate.py`
- `scripts/new_decision.py`
- `scripts/new_todo.py`
- `scripts/open_session.py`
- `scripts/prune_tests.py`
- `scripts/records.py`
- `scripts/render_harness.py`
- `scripts/repo_policy.py`
- `scripts/run_todo_done.py`
- `scripts/setup_repo.py`
- `scripts/skill_identity.py`
- `scripts/skill_policy.py`
- `scripts/skillctl.py`
- `scripts/status_view.py`
- `scripts/todo_v3.py`
- `skills/chatgpt-app/reference/owner-view.md`
- `skills/chatgpt-app/reference/ui-contract.md`
- `skills/chatgpt-app/scripts/agent.py`
- `skills/chatgpt-app/scripts/ask.py`
- `skills/chatgpt-app/scripts/cdp.py`
- `skills/chatgpt-app/scripts/client.py`
- `skills/chatgpt-app/scripts/outcomes.py`
- `skills/chatgpt-app/scripts/render_check.py`
- `skills/codex-ops/SKILL.md`
- `skills/codex-ops/reference/codex-manual.md`
- `skills/codex-ops/scripts/client.py`
- `skills/codex-ops/scripts/remeasure.py`
- `skills/codex-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/deadcode/scripts/deadcode.py`
- `skills/herdr-ops/scripts/_common.py`
- `skills/herdr-ops/scripts/_spec.py`
- `skills/herdr-ops/scripts/_start.py`
- `skills/herdr-ops/scripts/_worker_failure.py`
- `skills/herdr-ops/scripts/_worktree.py`
- `skills/herdr-ops/scripts/cleanup.py`
- `skills/herdr-ops/scripts/codex_client.py`
- `skills/herdr-ops/scripts/deliver.py`
- `skills/herdr-ops/scripts/flags.py`
- `skills/herdr-ops/scripts/outside_check.py`
- `skills/herdr-ops/scripts/round.py`
- `skills/herdr-ops/scripts/scratch.py`
- `skills/herdr-ops/scripts/smoke_live.py`
- `skills/herdr-ops/scripts/spawn.py`
- `skills/herdr-ops/scripts/tests/EVIDENCE.jsonl`
- `skills/herdr-ops/scripts/tests/conftest.py`
- `skills/herdr-ops/scripts/tests/test_guards.py`
- `skills/herdr-ops/scripts/tests/test_scratch.py`
- `skills/herdr-ops/scripts/wait_report.py`
- `skills/herdr-ops/scripts/worktrees.py`
- `skills/investigate/SKILL.md`
- `skills/investigate/scripts/script_ownership.json`
- `skills/leak-check/scripts/collect.py`
- `tests/DELETED.jsonl`
- `tests/EVIDENCE.jsonl`
- `tests/test_failures_json.py`
- `tests/test_harnessctl.py`
- `tests/test_pr_landing.py`
- `tests/test_skill_lifecycle.py`
- `tests/test_status_view.py`
- `tests/test_supervisor.py`
- `tests/test_supervisor_integration.py`
- `tests/test_supervisor_launchd.py`
- `tests/test_supervisor_whoami.py`


## Execution notes

- Item 1: `scripts/check_decision_records.py` `cited_places` finds the
  places and `new_record_files` judges only unit and relation files absent
  from `refs/remotes/<remote>/<main_branch>` (`refs/heads/main` where no
  remote is configured; nothing is judged when neither resolves);
  `scripts/new_decision.py` runs the same finder inside `validate`, so a
  refused body takes no id.
- Items 2-4: `harness/farm/row_material.py` (new) finds and removes a row's
  material. Triggers: `scripts/todo_v3.py` `publish` → `remove_ended` for rows
  it ended when it wrote into the main checkout, and
  `harness/farm/integrate.py` `follow_remote` for ending records a
  fast-forward added (`ended_between`). Open lanes close with the new
  `close_lane.py --row-ended` (as `--readmit`, no working-tab refusal, close
  record field `row_ended`). `close_claude_project` now removes the
  worktree's Claude Code temporary tree with its project (base
  `$CLAUDE_CODE_TMPDIR` or `/tmp`). `scripts/investigate.py` bare appends
  each clone path to `bare-clones.txt`. The Supervisor gained op
  `drop_work`. `Controller.save` writes nothing for a lane whose row is
  ended, and `pass_once` retries `leftover/*.json` after `follow_main`.
  Excluded from the stops: the removing process and its ancestors (a
  controller pass whose `integrate.sh` child does the removal). A lane whose
  worktree a process still uses is left open and kept for the retry.
  A local landing (`integrate.finish_landing`) sets
  `AGENT_HARNESS_DEFER_ROW_MATERIAL` around its reconciliation, closes its
  lane ordinarily, then removes the rows its main commits ended. The
  Claude temporary tree is kept with a held project and while `lsof +D`
  finds a user.
- Item 5: `check_repo_shape.py` `REQUIRED` names `docs/specs/` for
  `_dev/plan/`; the global shape tree and `harness/generated/AGENTS.md` follow.
