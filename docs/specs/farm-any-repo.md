# The farm drives another repository's rows from the agent-harness checkout

## Scope

### The owner's words (verbatim)

「先にこっちinvestigateで解決しようか.これはtdfではないがagentharness側の失敗です。　解決するには、既存のagentharnessをそのrepoから別プロジェクトで使えるようにする、という改善が必須ですね.」

Asked where the farm's tools are taken from when another repository's row is
driven, the owner chose taking them straight from the agent-harness checkout,
the other repository only being passed as `--repo`, over copying them into
each repository.

Asked which repositories the controller may start in, the owner first chose
every repository that holds the TODO ledger. Told that this also starts real
lanes and herdr workers in a clone of agent-harness and in a test's temporary
repository, which the home-checkout rule now prevents
(f-ah-20261021-162334, f-ah-20261025-181913), the owner chose a list of
registered repositories kept on the agent-harness side, over the repository
marking itself or excluding temporary directories and copies of the farm.

Asked about the common check `python3 scripts/check.py`, which TDF lacks:
「checkpyは関係ないので無視していい。」 Then: 「check.pyってagentharnessrepoでしか走らせる必要なくない？」
Told that every lane's acceptance is that command in any repository, and asked
what judges a lane outside agent-harness, the owner chose a check command set
per repository: 「3がまるそうだよね。確かtdfにもそれに近いものあるよな。てことは設定fileが必要な感じがするね。それも今回対応するべきだろうか。」
To the proposal that agent-harness reads that setting in this work, in a file
other than `.agent-harness.json`, and that TDF's own setting is TDF's work,
the owner said: 「OK」 Asked whether the command should rather be kept in the
agent-harness side's list of registered repositories, the owner kept it in
each repository: 「変わったことをerrorで捉えられる仕組みがいいってこと、だよね？まあこれも多分global構成を変える話になるのだろうが,多分それぞれのrepoに走らせるものを指定するコマンドが書かれたfileがneccesaryだ」
Asked whether this work also adds that file to the global repository shape
and to the tool that brings a repository into shape, the owner chose a
separate row.

After `docs/specs/bitbucket-landing.md` made a repository hosted on Bitbucket
land through Bitbucket pull requests, the owner was asked whether local
landing stays in this Spec, and answered: 「そもそもないrepoは違反検知して停止。作るよう促す」.
A registered repository with no landing setting is refused and told to
write one; this work adds nothing to local landing.

Asked who runs the setup of TDF, MSprimary and lab_akatsuki_pipeline and when,
the owner chose the main session, by hand, after this work lands. The steps
are the two decisions the main session carried from investigation
bitbucket-landing at the owner's request (「aとの決定をmainに送ってmainがそのfarmに送りましょう」;
「ssh.bitbucket.orgしか想定する必要がない気がするんだけど、だってそうでないものは今後使えないものでしょ？」, 「a」, 「はい。送っておいて」).

The idea row is `t-ah-20261112-140011`. The failure it answers is
`f-ah-20261112-135646`.

### Now

- `skills/adopt/SKILL.md` runs `AGENT_HARNESS/scripts/investigate.py adopt`
  from the investigated repository's main checkout. `scripts/investigate.py`
  `adopt` admits the row there with agent-harness's own
  `scripts/todo_v3.py`, and `start_lane_pass` calls
  `harness/farm/controller.py` `detach` with that repository's main checkout
  as `root`.
- `detach` runs `<root>/harness/farm/controller.py`. When that file is absent
  it returns at once and prints nothing. A repository other than agent-harness
  has no such file, so no pass starts, no log is written under
  `<root>/_dev/farm/controller/log/`, and the adopt output does not say so.
- `detach` also starts nothing unless `root` is the farm's home checkout
  (`home_checkout`, `FARM_CONTROLLER_HOME` or `~/harness/agent-harness`) or
  `FARM_CONTROLLER_ANY_CHECKOUT=1` is set (`may_start`).
- `Controller` uses `self.root` both as the repository it drives and as the
  place its tools live: it runs `self.root / "harness/farm/open_lane.py"`,
  `self.root / "harness/farm/integrate.sh"`,
  `self.root / "skills/herdr-ops/scripts/round.py"`, `deliver.py` and
  `cleanup.py`, and its own later passes through `detach(self.root, ...)`.
- `harness/farm/open_lane.py`, `harness/farm/integrate.py` and
  `harness/farm/close_lane.py` already find their sibling tools from their own
  file (`HERE`) and take the repository they act on as `--repo`.
- A repository lands by pull request on the service its `.agent-harness.json`
  names, GitHub or Bitbucket (`docs/specs/bitbucket-landing.md`), when
  `scripts/repo_policy.py` `enabled` holds: `.agent-harness.json` is in its
  checkout, committed at HEAD or main, or staged, or the git config
  `agent-harness.installRoot` is set (`settings`). No other file makes a
  repository land by PR. A repository with no such setting lands locally on
  its main (`scripts/todo_v3.py` `landed`, `scripts/investigate.py`
  `fetched_main`). TDF, MSprimary and lab_akatsuki_pipeline hold no
  `.agent-harness.json` yet.
- `scripts/todo_v3.py` fixes every lane's acceptance to `COMMON_CHECK`,
  `python3 scripts/check.py`, in any repository (`read_spec`,
  `acceptance_command`). A lane's acceptance reaches it through the adapter
  `scripts/todo_v3.py acceptance --row ID`, run from the checked tree by a
  path relative to it: `round.py` `acceptance` runs it with the lane's
  worktree as its working directory, and the contract `contract_for` writes
  names `python3 scripts/todo_v3.py acceptance --row ID`, which
  `integrate.py` `_accept` runs in the candidate's tree. A tree of another
  repository has no `scripts/todo_v3.py`, so that call fails there before any
  check runs. `skills/herdr-ops/scripts/round.py` runs it each round, and
  `integrate.py` `record_commit` runs `python3 scripts/check.py` at the
  record commit of a PR landing. (`land_once` runs it on the candidate only
  in a local landing; with a landing setting `integrate.py` `main` never
  calls it.) TDF has no
  `scripts/check.py`, so each of its lanes fails acceptance.

### Finished behaviour

1. Every farm tool the controller runs, and every later pass it starts, is
   taken from the agent-harness checkout the running `controller.py` belongs
   to, never from the repository it drives. The repository it drives is
   `root` (its main checkout), which the tools receive as `--repo` or their
   existing equivalent. Its runtime directory (`_dev/farm/controller/`,
   `_dev/farm/rounds/`) and its records stay in that repository, as now.
2. `detach(root, ...)` starts the `controller.py` of its own checkout with
   `root` as the repository to drive. So `investigate.py adopt` run from
   another repository's main checkout starts a registered controller pass for
   that repository, which opens the admitted row's lane from
   `investigate/NAME` as it does in agent-harness
   (`docs/specs/branch-lanes.md` item 4), and that pass writes its log under
   `<root>/_dev/farm/controller/log/`.
3. `may_start(root)` holds when `root` is the farm's home checkout, when
   `FARM_CONTROLLER_ANY_CHECKOUT=1` is set, or when `root` is a registered
   repository: a main checkout whose absolute path is a line of
   `_dev/farm/repositories` in the home checkout. That file, which will be
   created, holds one absolute path per line and is written by hand (the
   main session, as the Non-goals list).
   `.gitignore` gains `/_dev/farm/repositories`, since the file holds this
   machine's paths. A clone
   of agent-harness or a test's temporary repository is in no line and still
   starts nothing.
4. When `detach` starts no pass, it prints one line to stderr that names
   `root` and the reason. `investigate.py adopt` asks the same question
   before it does anything: when `detach` would start no pass for its
   repository (item 3) or item 6 refuses it, `adopt` refuses with that reason
   before it merges main into `investigate/NAME`, admits the row or closes
   the agent's tab, so no admitted row is left that no pass opens. The owner
   types `/adopt NAME` again once the reason is fixed.
5. A repository sets the command that judges its lanes in the file
   `.agent-harness-check` at its root, which will be created by the
   repository that wants it, never by this work. Its first nonblank line is
   the command, run as the same shell command string the common check is run
   as now (`scripts/run_todo_done.py` `run_in_group`), from the root of
   the checked tree. `scripts/todo_v3.py` takes a lane's acceptance from that
   file in the tree it reads the Spec from, and uses `python3 scripts/check.py`
   when the file is absent. So agent-harness, which has no such file, is
   judged as now. `record_commit` runs the same command. The setting is not in
   `.agent-harness.json`, so setting a check does not make a repository land
   by PR. Which command TDF sets, and adding its file, is TDF's own work.
   The adapter `scripts/todo_v3.py acceptance --row ID` stays the contract's
   command, as `contract_for` writes it now. `round.py` `acceptance` always
   runs the agent-harness checkout's `scripts/todo_v3.py` for it, as item 1
   says of every farm tool, with the lane's worktree as its working
   directory, so it reads the row, the Spec and `.agent-harness-check` from
   that tree. In an agent-harness lane the check it runs is still the lane's
   own `scripts/check.py`. The worker brief (`scripts/todo_v3.py`
   `worker_brief`) names the command its "run Acceptance" means: the
   command `.agent-harness-check` holds in the lane's tree, or
   `python3 scripts/check.py` when the file is absent, run from the root of
   the lane's worktree. `integrate.py` `_accept`
   and the candidate receipt are unchanged: they run only in a local
   landing, which a registered repository never reaches (item 6).
6. A registered repository (item 3) with no landing setting
   (`scripts/repo_policy.py` `settings` returns none) is refused before
   anything is done in it: `investigate.py adopt` refuses (item 4), and
   `detach` starts no pass. Each prints that the repository has no `.agent-harness.json` and
   that `python3 HOME/scripts/setup_repo.py --root ROOT --landing-remote
   NAME` writes it, HOME being the agent-harness checkout.
   The same refusal, naming the missing lines, stops a registered repository
   whose git does not ignore the farm's runtime and record paths, which the
   farm writes in its main checkout on every lane of a repository with a
   landing setting and which `scripts/records.py` relies on git ignoring:
   `/_dev/farm/controller/`, `/_dev/farm/rounds/` and `/_dev/farm/records/`
   (`git check-ignore` in the main checkout). The same refusal stops a
   registered repository with no `.agent-harness-check` at the root of its
   main checkout (item 5), naming the file, since without it every round's
   acceptance falls back to a `scripts/check.py` such a repository does not
   hold.
   The home checkout and a run with `FARM_CONTROLLER_ANY_CHECKOUT=1` are
   judged as now.
7. A lane of a registered repository is driven, reviewed, judged and landed
   with agent-harness's tools, through a pull request on the service its
   `.agent-harness.json` names, as a lane of agent-harness lands
   (`docs/specs/bitbucket-landing.md` item 6).
8. An escalation or other item the controller writes for a registered
   repository's lane (`escalate`, among them the lane review) names that
   repository's main checkout and gives its answer command in full:
   `cd ROOT && python3 HOME/harness/farm/controller.py answer --id ID ...`,
   HOME being the agent-harness checkout. Run so, `controller.py` takes ROOT
   as the repository (`main_root(Path.cwd())`, as now) and `answer_item`
   finds the item among ROOT's input records. An item of the home checkout
   reads as now.

## Non-goals

- Nothing is added to local landing, which a repository with no
  `.agent-harness.json` keeps.
- The setup of TDF, MSprimary and lab_akatsuki_pipeline is not this lane's
  work. The main session does it by hand after this work lands, in each
  repository's main checkout, in this order:
  1. for lab_akatsuki_pipeline only, switch `origin` from its HTTPS
     `bitbucket.org` URL to
     `git@ssh.bitbucket.org:concierge_tarou/lab_akatsuki_pipeline.git`
     (TDF and MSprimary already use that form on remote `bitbucket`);
  2. `python3 HOME/scripts/setup_repo.py --root PATH --landing-remote NAME`,
     HOME being the agent-harness checkout (`bitbucket`
     for TDF and MSprimary, `origin` for lab_akatsuki_pipeline), which writes
     `.agent-harness.json` and commits nothing;
  3. add the three ignore lines of item 6 to the repository's `.gitignore`;
  4. commit `.agent-harness.json` and `.gitignore` on a branch, push it, and
     land it on the remote's main by a pull request the owner merges; then
     fast-forward local main to it. From step 2 on, the machine-wide
     reference-transaction hook (`scripts/git-hooks-global/reference-transaction`)
     already treats the repository as landing by PR, because the file is in
     its checkout, so local main moves only by a fast-forward to the remote's
     main and the setting reaches main only this way. It comes before
     `install`, which makes every worktree, the lane worktrees among them,
     read the setting from HEAD or main;
  5. the Phase 0 confirmation, `python3 HOME/scripts/repo_policy.py --root
     PATH confirm-publication refs/heads/main`, then `python3
     HOME/scripts/repo_policy.py --root PATH install`, without which
     `integrate.py` `publication_ready` refuses the first lane PR;
  6. once the repository's own `.agent-harness-check` is on its main (the
     repository's own work, as item 5 says), adding the main checkout's
     absolute path to `_dev/farm/repositories`.

  For TDF, TDF's own switch from the export to its full history on Bitbucket
  comes first; it is TDF's work.
- The global repository shape (`harness/global/CLAUDE.md`) and
  `scripts/setup_repo.py` do not gain `.agent-harness-check` in this work;
  that is a separate row.

## Owned paths
