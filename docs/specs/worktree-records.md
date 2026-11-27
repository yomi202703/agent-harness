# A lane records in its own worktree and every other agent from the main checkout

## Scope

Completion condition: one rule says where an agent working in a lane's or an
investigation's worktree records a decision unit, a relation or a failure,
`harness/global/reference/governance-failures.md` and the agents' briefs
state that rule, and `scripts/new_decision.py` run from such a worktree of a
repository configured by `.agent-harness.json` whose main checkout holds its
`.git` directory, including one of a new repository, follows it: in a
lane's worktree it records there, in an investigation's worktree it
refuses, naming where to record instead, unless its `--root` names a
ledger outside that worktree that item 1 does not refuse, such as the main
checkout's, where it records as a run there would, and in neither does it
stop with "no decisions root".

### The rule

In a repository configured by `.agent-harness.json` whose main checkout
`records.main_checkout` finds (one whose `.git` is a directory, not a file
and not bare; item 2 leaves the others as today):

- A lane's worker and its reviewers, all writers in the lane's worktree
  (`harness/workers/scripts/round.py` starts every lane reviewer with
  `--reviewer --fixing`, the only caller that passes `--reviewer`), file a
  premise they saw contradicted with `new_decision.py failure` run in that
  worktree. The tool writes the record there and commits nothing, as today
  (`todo_v3.py` `record_checkout` yields the checkout itself when its HEAD
  is a branch other than main); the writer commits it with its work
  (`WRITER_PROTOCOL`: "Commit your work before writing the report"), and it
  reaches main with the lane's work, where `todo_v3.py failures` lists it.
  A decision unit or relation the lane's Spec asks it to record it writes
  the same way, with `new_decision.py unit` or `relation` in that worktree,
  as lanes do today: lanes 042908-1 and 010304-1 landed units and
  relations "recorded by the lane worker" (their provenance, citing the
  adopted Spec) through PRs #270 and #296; it records no other unit or relation, as the brief
  confines it to the Spec. A lane's
  worktree is a linked worktree of such a main checkout (item 1's first
  two conditions: its repository is configured and `records.main_checkout`
  of it is another, non-bare, working tree) whose HEAD is a branch under
  `refs/heads/lane/`; in a repository the rule does not cover no tree is a
  lane's worktree, so item 1 refuses nothing there
  (`harness/farm/open_lane.py` `LANE_REF_PREFIX`); after `/adopt` the lane
  takes over the investigation's worktree with its branch renamed so
  (`docs/specs/branch-lanes.md` item 4). The farm itself reads the set of
  open lanes from these refs, `git for-each-ref refs/heads/lane/`, "Never
  from the lane records" (`open_lane.py`, d-ah-20260805-008), and
  `harness/farm/close_lane.py` deletes the lane's branch and removes its
  worktree when it closes the lane, so the branch is the lane's own mark of
  being open. A lane worktree whose HEAD is detached is refused like any
  other linked worktree. Nothing detaches it: every `--detach` in the
  tree's Python (`integrate.py`, `open_lane.py`, `_common.py`,
  `record_evidence.py`, `todo_v3.py`) makes or moves a worktree of its own
  in a temporary directory. A writer who left its branch is told by item
  1's message to switch back to it in its own worktree (`git switch
  lane/LANE`, which `WRITER_PROTOCOL` does not bar) and file there.
- Every other agent records a decision unit, a relation or a failure only
  from the repository's main checkout with HEAD on the configured main
  branch or detached, where `new_decision.py` commits each record on a
  `records/` branch of its own and lands it itself; a branch that also
  carries history not on main, as from a detached HEAD at a commit main
  does not hold, is left for the owner's merge when that history touches a
  path outside the record directories, and lands with the record when it
  touches only record files (item 2). Filing from
  the main checkout is either running the command in it or running it
  from another working directory outside every lane's worktree with
  `--root` naming the main checkout's
  decisions root, which records there the same way, as the record is
  written, committed and landed by the tree holding the root (item 1);
  the briefs and governance texts below name both. An investigate agent does so, as the new-repo-shape investigate
  agent filed f-ah-20261124-185840 (landed through records PR #388); a unit
  it lands there reaches the investigation's branch when `/adopt` merges the
  selected main into it before the admission (`docs/specs/branch-lanes.md`
  item 3). "Main" is the branch `main_branch` of `.agent-harness.json` names
  (`repo_policy.main_ref`, which `record_checkout` reads); it is `main` in
  agent-harness, TDF and MSprimary.
- A premise about agent-harness itself (its scripts, hooks, briefs or
  governance texts) seen broken while working in another configured
  repository is filed by an investigate agent there in agent-harness's
  ledger, the repository where the premise broke (`governance-failures.md`:
  "From inside the repository where the premise broke"), from
  agent-harness's main checkout, where `todo_v3.py failures` lists it with
  the harness's failures. A lane's writer there files it instead in its
  own lane's worktree like every other premise, since it records only
  there and touches no other worktree (`WRITER_PROTOCOL`), and no agent
  session reads its report (the farm controller that runs the rounds is a
  script, "without a resident loop"): the record lands in that
  repository's ledger with the lane's PR and is listed among that
  repository's failures. Such a record passes the record checks there
  although the agent-harness paths it cites are not in that repository: on
  2026-11-27, in a scratch configured repository's linked worktree on
  `lane/x-1`, `new_decision.py failure` wrote a record whose source cites
  `~/harness/agent-harness/scripts/new_decision.py` `find_root`, and
  `check_failure_records.py --root . --no-staged-only` reported
  "FAILURES-OK 2".
- A worker on a brief with no Spec records nothing and states the premise
  in its report, which the session that delivered the brief reads, as the
  report protocol in `harness/workers/scripts/_common.py` makes it that
  session's; that session files it under this same rule.
- The one record written in an investigation's worktree is the adoption
  unit `todo_v3.py admit` writes and commits on that branch: the tool's own
  record, not one an agent files. No tool runs the `new_decision.py`
  command: the tools that write a unit, `scripts/setup_repo.py` (a
  repository's first unit) and `todo_v3.py admit`, call
  `new_decision.allocate` directly, which does not refuse (item 1). The
  tests that run the command, `tests/test_decisions_json.py` and
  `tests/test_failures_json.py`, run it with no `--root` and with the
  working directory in a fixture repository under pytest's temporary
  directory, never in the checkout the suite runs from, so a suite run in
  a lane's worktree meets no lane refusal; the one test that runs it in
  linked worktrees (`test_main_and_two_worktrees_allocate_distinct_ids`,
  on branches `lane-one` and `lane-two`) uses a fixture with no
  `.agent-harness.json`, which item 1 does not refuse in.

### Why

A lane's record lands with the lane's work and needs no other route: the
farm merges the lane PR, and `todo_v3.py failures` reads failures on main.
The two October failures a lane worker's record caused
(f-ah-20261020-153352, f-ah-20261020-184343: `round.py` stopped the round
"outside owned_paths") cannot recur: `todo_v3.py` `contract_for` writes a
lane's contract forbidding only `contracts/**` and, unless a carried Spec's
Scope names it, `registry.toml`; a contract's `owned_paths`, where an older
one has it, is read only as its carried Specs (`harness/farm/contract.py`);
and no Python file in the tree holds "outside owned" any more. Ids do not collide across worktrees:
the id is claimed in `<git common dir>/decision-ids` before the record is
created (`new_decision.py` `allocate`), the common directory of the
repository the record is written in (`claim_dir` runs `git -C` on the
record's own directory), so a filing from another working directory with
`--root` naming agent-harness's ledger claims in agent-harness's. That claim covers the worktrees of
one clone, as it does for every filing today, the main checkout's
included; a record from another clone of the same repository is not
claimed against, and the two would meet as an add/add conflict on the
record's file at whichever PR lands second (Non-goals).

Elsewhere a linked worktree's record has no route to main. Today the
command there on its own branch writes the record and commits nothing, and
such records were left untracked (commit 33f2df71f committed by hand two
failures an investigate session had filed in its tree and left untracked);
an investigation's branch reaches main only through the lane it becomes,
and only if it is adopted. Filing from the main checkout lands the record
at once: the new-repo-shape investigate agent did so and its record landed.
The refusal covers every linked worktree but a lane's, the session
worktrees on `fix/` and `records/` branches among them (149 `records/` and
8 `fix/` local branches on 2026-11-26), with no list of branch kinds to
keep. A lane writer filing with `--root` outside its worktree would write
in another worktree, which `WRITER_PROTOCOL` bars ("do not touch any other
worktree"), and through the main checkout it would land the record on
main, which the lane's writers are told not to do ("do not push, merge or
rebase"). A worker running in the main checkout itself is held to the rule
by its briefs alone: the tool cannot tell a lane writer's run there from
the main session's, and `WRITER_PROTOCOL` already bars the writer from it.

In a new repository's linked worktree, whose empty
`docs/decisions/relations/` git does not carry, the command stops with "no
decisions root" before anything else (f-ah-20261124-185840), because
`find_root` takes only a directory holding both `units/` and `relations/`.
The rest of the command does not need `relations/`: on 2026-11-27, in a
scratch repository holding `.agent-harness.json`, one committed unit and
nothing else under `docs/`, `new_decision.py failure` and `unit` run in a
linked worktree on `lane/x-1` stopped with "no decisions root" without
`--root`, and with `--root` naming that worktree's `docs/decisions` each
wrote its record there (creating `docs/failures/records/` for the
failure) and committed nothing. `relation` creates `relations/` when it is
missing (`directory.mkdir(exist_ok=True)` under the root).

Finished:

1. The `unit`, `relation` and `failure` commands of `scripts/new_decision.py`
   (its `main`; `allocate` and `allocate_store`, which `todo_v3.py admit`,
   `scripts/setup_repo.py` and the commands share, do not refuse) test the
   working tree holding the decisions root the record would be written
   under (`--root` when it is given, otherwise the root `find_root` finds
   walking up from the working directory, which can lie above the working
   directory's own tree), and the one holding the working directory, each
   in its own repository: the working directory's tree is put to the test
   below only when no decisions root is found, and in every run it is
   looked at for whether it is a lane's worktree, for the lane refusal. The tree holding a
   path is read from git run on the path, or, when the path does not
   exist, on its nearest existing ancestor: a `--root` not yet created
   still has its record written beside it (a failure goes to
   `<root>/../failures`, which `main` creates when the root's parent
   exists), so it is judged by the tree it would be created in. `git -C
   <path> rev-parse --is-inside-work-tree` prints `true` inside a working
   tree, and the tree is then the one `git -C <path> rev-parse
   --show-toplevel` names, as `new_decision.py` `toplevel` reads it today;
   it prints `false` where the repository has no working tree there (on
   2026-11-27 for the directory holding a bare `project/.git` and for
   paths inside a `.git` directory), and such a path is in no tree. It
   fails with a message starting "fatal: not a git repository" outside any
   repository (git 2.50.1 printed "fatal: not a git repository (or any of
   the parent directories): .git" for a scratch directory outside git on
   2026-11-27, and its binary also holds the variant "(or any parent up to
   mount point %s)" for discovery stopped at a filesystem boundary), and
   such a path too is in no tree. A path in no tree passes no test and is
   no lane's worktree. That call runs with `LC_ALL=C`, so git prints its
   untranslated message: git marks this message and the dubious-ownership
   one for translation (`setup.c`, `die(_("not a git repository …"))`),
   and under the C locale gettext ignores `LANGUAGE` too. When git fails
   on the path in any other way, such as refusing a repository of dubious
   ownership under `safe.directory`, the command stops nonzero with git's
   message before anything is written, as no failure is hidden
   (d-ah-20261018-042132). Both the root and the trees are compared as
   `Path.resolve()` gives them, symlinks resolved, as `toplevel` and
   `find_root` already resolve theirs (on macOS `/tmp` and `/var` are
   links into `/private`), and the root lies in the working directory's
   tree exactly when the tree holding the root is that tree (the same
   resolved toplevel), not when its path merely lies below that toplevel:
   a lane's worktree placed under the main checkout holds its own paths,
   so a `--root` there lies in the lane's worktree. git runs for these
   tests as `records._git` runs it, with `GIT_DIR`, `GIT_WORK_TREE` and
   `GIT_INDEX_FILE` removed from its environment, the reads
   `records.main_checkout` makes and `record_checkout` then relies on to
   write and land the record. A tree passes the
   test when its repository is configured by `.agent-harness.json` (the
   test `record_checkout` makes: `records.main_checkout(tree) /
   records.POLICY_FILE` is a file), the tree is a linked worktree of a main
   checkout (`records.main_checkout` of that tree is another working tree,
   and the first entry of `git worktree list --porcelain` is not marked
   `bare`), and its HEAD is not a branch under `refs/heads/lane/`. The
   command refuses when the tree holding the decisions root passes that
   test, and when the
   decisions root does not lie in the working directory's tree (it lies in
   another tree or in none) and either the working directory or the root
   is in a lane's worktree: a lane's worktree takes a record only from a
   run inside it whose decisions root is inside it too, so neither a lane
   writer's record leaves the lane nor another session's record enters the
   lane's diff. Where the record is written, and whether it is committed
   and landed, follow the tree holding the root (`main` gives
   `toplevel(root)` to `record_checkout`), so a run from an investigation's
   worktree whose `--root` names the ledger of a main checkout, of its own
   repository or another, writes there as a run from that checkout does
   and is not refused. When no decisions root is found (no `--root` is
   given and `find_root` finds none), the working directory's tree is
   tested in its place, so a run there that passes the test is refused
   rather than stopped with "no decisions root", and a run whose working
   directory passes no test stops with "no decisions root" as today. Both
   refusals come before the body is read from stdin and before an id is
   claimed or any file or directory is created, and they exit nonzero as
   the command's other refusals do (`SystemExit` with the message, status
   1); the message is what tells the agent where to file.
   When a tree passes the test, the message names as where to run the
   command the main checkout of that tree's repository (the root's tree,
   or the working directory's when no root was found), with the condition that its HEAD be
   on that repository's configured main branch, `refs/heads/<main_branch>`,
   or detached, and that with that HEAD on another branch the agent files
   nothing, does not switch that checkout, and tells the owner the premise
   (items 6 and 7), and says that a lane's writer files in its own lane's
   worktree with HEAD on its `lane/` branch, switching back to that branch
   if it left it, and that a worker on a brief with no Spec states the
   premise in its report. Otherwise the refusal is the lane one, and its
   message names the lane's worktree concerned (the working directory's
   tree when that is a lane's worktree, otherwise the root's) and says that
   it takes a record only from a run inside it whose decisions root is
   inside it, with no `--root` outside it,
   and that a session outside that lane files from its repository's main
   checkout without a `--root` in a lane's worktree. Repositories run
   lanes and investigations only once set up (`scripts/investigate.py
   start` runs in a repository prepared with `scripts/setup_repo.py`), and
   setup commits `.agent-harness.json` on main (`scripts/setup_repo.py`
   items 2 and 7), so in a new repository's investigation worktree the
   command gives the first refusal, naming the main checkout, and not "no
   decisions root".
2. Run anywhere item 1 does not refuse, `unit`, `relation` and `failure`
   behave as today, apart from item 3's lookup, which lets them find a
   root holding `units/` alone where today they stop with "no decisions
   root" (a new repository's lane worktree among such places): from a main checkout with HEAD on main or detached, the
   record is written in a worktree of its own at that HEAD, committed and
   landed (left for the owner's merge when its branch carries history not
   on main that touches a path outside the record directories: the
   record's `records/` branch starts at the checkout's HEAD, and
   `land_records.py` `land` compares it with the fetched main (`git diff
   --name-only <main>...HEAD`) and leaves it for the owner's merge when it
   touches any path outside the record directories ("the branch touches
   paths other than records; the owner merges its PR"), while history that
   touches only record files, such as an unlanded `records/` commit, lands
   with the record, as today); from a lane's worktree, or a main checkout with HEAD on another
   branch, it is written and nothing is committed. `show`, `check` and
   `migrate` are not refused anywhere and behave as today, except that
   item 3's lookup now finds a root holding `units/` alone where today they
   stop with "no decisions root": there `show` reads the units, `migrate`
   on a ledger with no markdown record writes nothing and exits 0, and `check`
   exits 1 with `check_decision_records.py`'s "relations directory does
   not exist; a gate that validates nothing cannot report a pass" (all
   three run with `--root` on such a root in a scratch tree on
   2026-11-27). So, when the decisions root (or, with none found,
   the working directory) lies in a tree that does not pass item 1's
   test, and the root lies in the working directory's
   tree whenever one of them is a lane's worktree, the commands write as
   today in a repository not configured by `.agent-harness.json`, in a
   worktree of a bare repository (git: "A repository has one main worktree
   (if it's not a bare repository)"), and in a main checkout whose `.git` is
   a file (a `--separate-git-dir` clone or a submodule) and its linked
   worktrees, and they write from an investigation's worktree whose
   `--root` names the ledger of such a tree or of a main checkout, of its
   own repository or another. On 2026-11-26, in scratch repositories,
   `records.main_checkout` returned the worktree itself for a worktree of a
   bare repository and for a `--separate-git-dir` main checkout and its
   linked worktree, and returned the non-checkout directory holding the
   repository for a bare repository cloned into `project/.git`, whose `git
   worktree list --porcelain` first entry is marked `bare`; on 2026-11-27
   it returned the submodule's own directory for a submodule (`.git` the
   file `gitdir: ../.git/modules/sub`) and the worktree itself for a
   linked worktree of that submodule. Item 1's test leaves all of these
   unrefused.
3. `new_decision.py` `find_root` takes as the decisions root the first
   candidate under `LEDGER_DIRS`, walking up from the working directory,
   that holds `units/`, whether or not it holds `relations/`, and the "no
   decisions root" message and the `--root` help say it looks for
   `units/`. So in a new repository's lane worktree `unit`, `relation` and
   `failure` find the root and write, and `check` there still reports a
   missing `relations/` as `check_decision_records.py` does today. Setup
   commits no placeholder under `docs/decisions/relations/` instead: the
   lookup reaches repositories already set up and their fresh clones, which
   a change to setup does not; a new repository's common check
   (`.agent-harness-check`, a `pytest` run of `tests/`) does not run
   `check_decision_records.py` or the shape check, so a missing
   `relations/` stops no lane there; and the shape check already reports
   several other empty directories missing in a new repository's linked
   worktree (`docs/specs/new-repo-shape.md`), which a placeholder for one
   would not change.
4. The old behaviour is removed: `new_decision.py`'s module docstring no
   longer says that in a lane's or an investigation's worktree on its own
   branch the record is written and nothing is committed, and its usage
   line no longer says the command runs from anywhere inside a repository;
   it states items 1 to 3.
5. The lane's briefs state the rule. `harness/workers/scripts/_common.py`
   `SPEC_SCOPE_RULE`, which every lane writer's and reviewer's brief for a
   Spec carries, and `scripts/todo_v3.py` `worker_brief` say that the writer
   files each premise it saw contradicted with `new_decision.py failure` run
   in its own worktree, without a `--root` outside it, naming the command
   by the absolute path of the harness copy the brief is composed from
   (`_common.py`'s `Path(__file__).resolve().parents[3] / "scripts" /
   "new_decision.py"`, and in `worker_brief`, which `round.py` reaches
   through `harness/workers/scripts/_spec.py`'s import of the harness's
   `todo_v3`, `Path(__file__).resolve().parent / "new_decision.py"`), as
   the brief already names `publish_report.py` by `os.path.dirname(__file__)`:
   TDF and MSprimary hold no `scripts/new_decision.py`, and an
   agent-harness lane's own copy may be the one its Spec changes; following
   `governance-failures.md`, and commits the record with its work, a premise
   about agent-harness itself included; that a
   decision unit or relation the Spec asks for is written the same way;
   that a record written in the lane is committed, never removed, when a
   later round's open items report the worktree not clean (`round.py`
   `worktree_clean` counts an untracked record, and its open item says
   "commit or remove the changes"), and that a record committed in the
   lane is never edited or deleted by a later round, as records are written once and never rewritten
   (`governance-failures.md`, `governance-decisions.md`), so a record is
   written only by the command, never by hand: the command validates the
   body before it claims an id or writes, with the form checks and the
   rules for a record not yet on main (`new_decision.py` `validate`, which
   runs `check_failure_records.py`'s and `check_decision_records.py`'s
   validators, and for a unit or relation `fresh_issues`, on a throwaway
   tree), so a record it wrote
   passes the record checks the lane's common check runs; the one thing it
   does not check before writing is that a relation's endpoints exist in
   the live tree, so a relation is filed only between units the writer's
   tree holds; and
   that the controller writes TODO and every other decision, in place of
   the sentence "The controller writes TODO and decisions." in each.
   `harness/workers/scripts/_common.py` `SCOPE_RULE`, carried by a brief
   with no Spec, says the worker records no decision unit, relation or
   failure and states a premise it saw contradicted in its report, for the
   session that delivered the brief (the one that ran
   `harness/workers/scripts/deliver.py`) to file under the rule.
6. The investigate agent's brief states the rule: `scripts/investigate.py`
   `ROLE` says the agent records a decision unit, relation or failure only
   by running `new_decision.py` in the repository's main checkout with
   HEAD on main or detached, or from the investigation's worktree with
   `--root` naming that checkout's decisions root, naming that checkout's
   path, and never with a decisions root in the investigation's worktree; that with that checkout's HEAD on another branch it files
   nothing and tells the owner the premise instead, never switching that checkout; that a premise
   about agent-harness itself, seen in an investigation of another
   repository, it files the same way from agent-harness's main checkout,
   which the brief also names (`records.main_checkout` of the tree holding
   the running `investigate.py`); and that the adoption
   unit `todo_v3.py admit` writes in the worktree is the tool's. The path
   is filled in for each investigation: `brief_text` replaces a placeholder
   in `ROLE` with `records.main_checkout` of the repository `start` runs in,
   as it already replaces `{name}`, `{spec}` and `{checks}`, so the brief
   names the path itself, and it names the command to run by the absolute
   path of the `new_decision.py` beside the running `investigate.py`
   (`Path(__file__).resolve().parent`), as `YOLO_CHECKS` already names
   `investigate.py` by `Path(__file__).resolve()`, so the agent runs the
   harness copy `start` itself ran from, not its worktree's copy. When the
   named checkout's HEAD is on another branch at filing time, the agent
   files nothing and tells the owner, as above, for agent-harness's main
   checkout as for the repository's own. A filing
   of its own that reports `landed: false` it lands as item 7 says every
   filer does, and it tells the owner the branch and the PR when that
   landing too reports `landed: false`.
7. `harness/global/reference/governance-failures.md` states the rule. Under
   Filing, the sentence "From inside the repository where the premise
   broke, as soon as the contradiction is seen and before the fix is
   forgotten:" gains that a lane's writer files every premise, one about
   agent-harness itself included, in its own lane's worktree; the sentence "Run in a lane's or an investigation's worktree on
   its own branch, it writes the record and commits nothing." is replaced
   by: run in a lane's worktree it writes the record and commits nothing,
   and the lane's writer commits it with its work; run with its decisions
   root in any other linked worktree of a configured repository with a
   main checkout, an investigation's among them, it refuses as item 1
   says. The paragraph
   "Lane sessions file failures from their own worktrees with the same
   command as main sessions. …" also says that every other session files
   from the main checkout with HEAD on main or detached, running the
   command in it or, from a working directory outside every lane's
   worktree, with `--root` naming its decisions root, files nothing and
   tells the owner the premise when that HEAD is on another branch, that a
   premise about agent-harness itself seen in another repository goes to
   agent-harness's ledger, except that a lane's writer files it in its own
   lane's worktree like every other premise, and
   that a filing that reported `landed: false` (`todo_v3.py` `land_row`
   prints the landing result on stderr) is landed by its filer with
   `scripts/land_records.py --root` on a worktree of its `records/` branch
   rather than filed again. Such a record stays committed on that branch
   with its PR open, and `record_checkout` has removed its own worktree
   after the filing, so the filer adds one on the branch in a temporary
   directory and removes it (`git worktree remove`, the branch kept) once
   `land_records.py` has printed its result, as `record_checkout` removes
   its own; the existing
   `land_records.py` then, for local landing, opens the branch's PR again
   at the current main (`LocalGit.open_pr`, `record_pr`) and merges it, and
   on every service brings local main up to it (`integrate.follow_remote`,
   reporting `main_not_followed` when it cannot). Under Merging, "and one filed in a lane's or an
   investigation's worktree through that branch's PR" becomes "and one
   filed in a lane's worktree through the lane's PR".
   `harness/global/reference/governance-decisions.md`, whose Allocating an
   id says to run `new_decision.py unit` "from anywhere inside the repo
   whose ledger is being written", has that sentence replaced by one
   stating that in a repository configured
   by `.agent-harness.json` it runs in the main checkout with HEAD on the
   configured main branch or detached, or from a working directory outside
   every lane's worktree with `--root` naming that checkout's decisions
   root, or in a lane's
   worktree for a unit or relation the lane's Spec asks for, and that the
   decisions root it walks up for is the directory holding `units/`.

## Preconditions

- agent-harness, TDF and MSprimary, the repositories configured by
  `.agent-harness.json` on 2026-11-26, each have a main checkout whose
  `.git` is a directory, on main.

- The owner chose, on 2026-11-27, that a lane's worker or reviewer commits
  its own failure record in the lane's worktree, landing with the lane's
  work, while an investigation's worktree refuses and its agent files from
  the main checkout, over a premise line in the Spec's Execution notes that
  the main session files; and chose not to have lane PRs show the Spec's
  Execution notes, which mattered only while a lane's premises lived there.
  On 2026-11-27 the owner also chose that a lane's writer in another
  repository files a premise about agent-harness itself in its own lane's
  worktree, landing in that repository's ledger, since no agent session
  reads a lane's report.
- d-ah-20260805-008 is on main and is its own current answer (`new_decision.py
  show`, 2026-11-27): the set of open lanes is derived from git, `git
  for-each-ref refs/heads/lane/`, not from a work-tree file, which the lane
  rule's mark of a lane's worktree rests on.
- d-ah-20261018-042132 is on main and is its own current answer
  (`new_decision.py show`, 2026-11-27): a failure is not hidden, on which
  item 1's stop on a git failure other than "not a git repository"
  rests.
- docs/specs/branch-lanes.md has landed on main: `/adopt` runs
  `investigate.py adopt`, which merges the selected main into
  `investigate/NAME` before admitting (`skills/adopt/SKILL.md`), and
  `harness/farm/open_lane.py` on main renames the investigation's branch
  to `lane/LANE` when it opens the lane (`git branch -m source_branch
  lane/LANE`, line 374), which the lane rule's mark and the route of an
  investigate agent's landed unit into the lane rest on.
- The farm, `/adopt` and `/investigate` run agent-harness's scripts from
  its main checkout, `~/harness/agent-harness` (the `adopt` skill is a link
  into it, and this investigation's brief names
  `~/harness/agent-harness/scripts/investigate.py`), so the copies items 5
  and 6 name are on main there.

## Follow-ups

- Make the repository's commit gate refuse a commit that rewrites or
  deletes a committed decision unit, relation or failure record, so a later
  round in a lane cannot change a record an earlier round committed there;
  today the pre-commit hook leaves records to the tool that writes them and
  the common check sees no staged change after a commit.

## Non-goals

- `todo_v3.py admit`, which writes the adoption unit with
  `new_decision.allocate` in the investigation's worktree and commits it on
  that branch, is not changed: that unit is the tool's own record, not one an
  agent files.
- `harness/global/CLAUDE.md` (and so `harness/generated/AGENTS.md`) is not
  changed: its Failures section points to `governance-failures.md` before
  filing, which states the rule.
- `harness/farm/integrate.py` `pr_body` and `todo_v3.py failures` are not
  changed; a lane's record is listed once it is on main, as every failure
  is.
- No tool lands on its own a filing whose landing reported `landed:
  false`; its filer lands it as item 7 says.
- No git call the command makes, item 1's tests included, clears more of
  git's environment than today (item 1's `LC_ALL=C` sets the locale of one
  call and clears no git variable): `records._git` removes `GIT_DIR`,
  `GIT_WORK_TREE` and `GIT_INDEX_FILE`, `todo_v3.py` `git`, which
  `record_checkout` and `commit_paths` use, removes `GIT_DIR` and
  `GIT_WORK_TREE` and keeps `GIT_INDEX_FILE` on purpose ("a partial commit
  stages into a temporary index the staged guard has to read"), and
  `land_records.py` and `harness/farm/integrate.py` pass the environment
  on, so the test and the writing read the same repository. git's hooks
  documentation tells a hook running git "in a different working tree of
  the same repository" to unset what `git rev-parse --local-env-vars`
  lists, among them `GIT_COMMON_DIR`, which, exported, made `git -C
  <linked worktree> rev-parse --git-common-dir` name another repository's
  `.git` on 2026-11-27; but no git hook runs `new_decision.py` (of the
  hooks in the tree only `harness/hooks/main_commit_guard.py`, a Claude
  Code hook, names it, in its docstring and the message it prints, and the
  installed git hooks `~/.local/share/agent-harness/git-hooks-global/`
  `pre-commit` and `pre-push` do not), and git itself gave a `pre-commit`
  hook run by a commit in a linked worktree `GIT_DIR`, `GIT_INDEX_FILE`
  and `GIT_PREFIX` and no other repository-local variable (git 2.50.1,
  2026-11-27). `GIT_CEILING_DIRECTORIES`, which `tests/git_fixtures.py`
  and `skills/barecheck/scripts/bare.py` set on purpose to keep git from
  finding a repository above their trees, is not cleared either.
- Records already under `docs/decisions/` and `docs/failures/` are not
  changed, judged or refiled.
- A record a lane commits is lost with the lane if the lane is closed
  without landing (`close_lane.py --abandon`, or `/adopt` readmitting over
  it, `harness/farm/close_lane.py`), as the rest of its unlanded work is;
  nothing carries it out, and no tool lists a lane's unlanded records for
  the owner before that act. A published lane PR shows them among its
  changed files, which the host shows (`pr_body`: "the hosting service
  itself shows the changed files"), and the lane's worktree holds them
  until it is closed.
- Nothing is added for reverting landed work: a revert that would remove a
  landed record deletes a committed record, which
  `governance-failures.md` and `governance-decisions.md` already forbid
  (a failure record is "never rewritten or deleted"; a unit or relation is
  "created once and never rewritten, moved or deleted"), whatever route the record
  landed by, as for the records lanes file today; the commit gate that
  would refuse such a commit is the Follow-up's.
- No tool carries a premise about agent-harness that a lane of another
  repository filed into agent-harness's ledger or its `todo_v3.py
  failures` list; it is listed by that repository's `todo_v3.py failures`.
- Nothing holds back or removes a unit a session on a `fix/` or other
  non-lane branch files from the main checkout about that branch's
  change: it lands when filed, whether or not the change is merged, as a
  unit is written "when reaching a decision" (`harness/global/CLAUDE.md`,
  the decisions row of its governance table), and a decision later
  reversed is answered by a new unit and a `supersedes` relation.
- No check is added that a premise a lane's writer files was not already
  filed by an earlier round of the lane: a premise seen contradicted again
  is a further observation, filed as from any session, and the owner and
  the main session gather failures to investigate into an idea row with
  `todo_v3.py merge --failure`, as they do for failures from anywhere
  (`harness/global/CLAUDE.md`, the failures row of its governance table).
- Nothing removes or marks a unit or failure an investigate agent landed
  from the main checkout when the investigation is never adopted: a
  decision later reversed is answered by a new unit and a `supersedes`
  relation (`governance-decisions.md`), and a failure is an observation
  whatever becomes of the draft.
- No check is added that a path a new record cites exists on main: a unit
  citing the investigation's Spec path, which main holds only once the
  lane lands, is refused by none (a record not yet on main is refused only
  for citing a tool-prepared place or a `_dev/` place,
  `check_decision_records.py` `fresh_issues`, `cited_places`,
  `PLACE_PATTERNS`).
- The tool does not tell a lane writer's run in the main checkout from the
  main session's: no variable marks lane writers (`round.py` exports none
  to them), and the writer is held to its own worktree by `WRITER_PROTOCOL`
  ("do not touch any other worktree") and its briefs alone. The owner, on
  2026-11-27, doubted a writer would do that (「そんなことwriterがすることあるのか？」).
- No id is claimed across clones: the claim stays per clone, as it is for
  every filing today, and a collision between clones, which needs two
  filings in one second, shows as an add/add conflict on the record's file
  in the second PR.
- A main checkout whose HEAD is a branch other than main still writes the
  record and commits nothing, and is not refused: the rule names the main
  checkout on main or detached.
- A main checkout with a detached HEAD at a commit other than main's head
  is not refused, and its landing is not changed (item 2).
- `scripts/setup_repo.py` does not refuse a root whose `.git` is a file,
  and such a repository's linked worktrees keep today's behaviour (item 2):
  no tool can name its main checkout, since `records.main_checkout`, on
  which `record_checkout`, `land_records.py` and the farm's main-checkout
  reads rely, returns the worktree itself there, and `git worktree list
  --porcelain` named the git directory (`store.git`), not the checkout, in
  the scratch `--separate-git-dir` repository on 2026-11-26.
- `scripts/check_always_loaded.py` and `scripts/check_decision_records.py`,
  which find or take a decisions root of their own holding both `units/`
  and `relations/`, are not changed.
- `scripts/land_records.py` is not changed for a filing a host refused: on
  GitHub or Bitbucket it pushes the branch's head again, reuses the
  branch's open PR and asks the host to merge it, without bringing the
  branch up to date with main (`merge_branch`). A merge the host keeps
  refusing waits for the owner to merge that PR (`land_quietly`: "the
  records are committed either way, and the owner can merge the PR").
- No retry is added for two filings landing from the main checkout at
  once. Each writes in a worktree of its own under an id claimed across
  worktrees, so they never write the same file, and each PR adds only its
  own new file. agent-harness's GitHub main has no protection that could
  ask a PR to be brought up to date first (a private repository on the free
  plan: the branch protection and rulesets API answered HTTP 403 "Upgrade
  to GitHub Pro" on 2026-11-27). With local landing the second `merge_pr`
  refuses when main moved after its PR was opened ("needs merge checks
  against current main"), and a hosted merge the host refuses raises in
  the same place. TDF's and MSprimary's `main` (`main_branch` in their
  `.agent-harness.json`, and their main checkouts' HEAD, on 2026-11-27) carry Bitbucket branch restrictions on 2026-11-27
  that forbid deletion and force pushes and let one listed user push and
  merge, and no restriction of a `require_…` kind; whether the workspace
  has custom merge checks could not be read (the workspace endpoints
  answered HTTP 403 for the farm's credential's scopes), and there 16 and
  6 `records/` PRs are merged, the latest TDF #33 on 2026-11-19 and
  MSprimary #10 on 2026-11-26, and none is open or declined.
  `land_records.py` asks Bitbucket for a merge commit whatever the
  repository's default strategy (`integrate.py` `Bitbucket.merge_pr` posts
  `merge_strategy='merge_commit'`), and TDF #33 and MSprimary #10 merged as
  commits with two parents, so a records branch behind main is merged, not
  fast-forwarded. A merge a
  host refuses, by whatever check, is handled as any other: `land_quietly` reports `landed: false` with the reason
  on stderr while the record stays committed on its own `records/` branch
  with its PR open, to be landed with `scripts/land_records.py` as item 7
  says.

## Constraints

- The worker completes the work in the lane's worktree within the lane
  contract. The owner decides landing and irreversible operations.
- Decision units and relations are append-only. The ledger preserves earlier
  decisions as written when a later decision is linked to them.
- A worker's edits to the adopted Spec are limited to its Execution notes.

## Execution notes

- `scripts/new_decision.py`: `find_root` takes a directory holding `units/`; `main` calls `refuse_outside_filing_places` for `unit`, `relation` and `failure` before the body is read, with `tree_holding`, `linked_worktree` and `lane_worktree` as item 1 describes (git run with `LC_ALL=C` and `GIT_DIR`, `GIT_WORK_TREE` and `GIT_INDEX_FILE` removed). Docstring and `--root` help updated (items 3 and 4).
- `LC_ALL=C` is set on every git call the refusal makes (`rev-parse --is-inside-work-tree` and `--show-toplevel`, `worktree list --porcelain`, `symbolic-ref`), not only on the one whose message is matched as Non-goals word it; it sets the locale only and clears no git variable (the main session's cycle-3 judgment).
- Briefs (item 5): `harness/workers/scripts/_common.py` `SPEC_SCOPE_RULE` and `SCOPE_RULE`, and `scripts/todo_v3.py` `worker_brief` through `record_filing_rule()`. Item 6: `scripts/investigate.py` `ROLE`, with `brief_text` now taking `root` first. Item 7: `governance-failures.md` and `governance-decisions.md`.
- Checked by hand in scratch repositories outside any agent-harness tree: a lane worktree files in itself (also in a repository whose ledger has no `relations/`); an investigation's and a `records/`-style linked worktree refuse naming the main checkout, as does a detached one; `--root` naming a lane's ledger from outside, or the main checkout's from inside a lane, refuses; `--root` naming the main checkout's ledger from an investigation's worktree lands as a main-checkout run does; `--separate-git-dir` and bare-repository worktrees are not refused; a directory outside git with no root stops with "no decisions root". `tests/` passes (161 passed, 1 skipped); no test was added.
