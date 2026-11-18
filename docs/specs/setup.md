# One setup command makes a repository ready for the farm

## Scope

### The owner's words (verbatim)

2026-11-14, on TDF lanes the controller opened for rows nobody had asked to
run: 「最新のagentharnessの形になっていないのが原因あのか？？？」
「これこっちで対応した方が良さそうだわ。todoupdate setup」

2026-11-17, on the repeated manual setup of ~/Projects/claude-account-router:
「これ流石にうざすぎる。原因何だ」
「setupcommandが雑すぎるな。これtodoにしておこうか。新しいrepoやsetup不十分なrepoではsetupcommandを使う、の1本（claudejsonにも登録まで？）で全対応できるようにする、みたいな」

2026-11-17, in this investigation: on choosing how the repository is kept,
「git管理するか、+githubとbitbucketどちらにするか、も考える必要がある。一応この3つでいいのかな？いいのであれば３つを最初に選ぶ感じが良いと思う.」;
on creating the remote repository, chose "GitHub is created, Bitbucket only
when it already exists"; on Bitbucket,
「でも今の所、bitbucketで使うのは業務用repoでありそれは私の権限で作成はできない（CTOなどに用意される）。」,
that such a repository is handed over empty, and chose "make main through
the Bitbucket API" for it; on how setup's files reach main,
「常にprしない方法を提案する理由がよくわからない」; on
`.agent-harness-check`, 「これ、pytestをおいたらずっとpytestだけ、みたいなことって起こりうるのかな？実は別経路でcheckを作っている重複がある、みたいなケースは避けたい」
and then chose "a pytest line when there is none; one entry point", and,
asked where that rule is written, chose `CONTRIBUTING.md`; on rows
already open in a repository when it is registered,
「これ考えない方が良いかもしれないなぁ。本来、todoがすでにあること自体が間違いな気がしてきた。これはtdfとmspがたまたまそうなっていただけの例外なので、これ登録時hold自体考える必要ないかも」;
on the first
decision unit, chose "new_decision creates the directory"; on the leak
check's allow-list warning, chose "keep the listing form and remove the
warning", and also "remove" for doctor's deny-list warning; on `--all`,
chose "remove `--all`"; on the bare check's findings, chose "setup does
it" for the Phase 0 confirmation and `install` after the PR merges, "let
zero tests pass" for the pytest line, and, for the first decision unit's
prefix, "always `d-ah-`"; asked whether the merge is automatic so that the
agent types the command once, chose "setup merges" its own PR; on Specs, 「specやdecisionは書き直すことないはずだが。」, and chose to fix the
Spec-writing rule that says otherwise in this Spec; on pushing a root commit to main, 「mainがやる必要があるの？pr出す、は？mainがcommit & pushするのはrepo全体の方向性として微妙だ」.

### Now

- `scripts/setup_repo.py --root PATH` gives one repository, or one empty
  directory, the global shape, then prints the violations
  `scripts/check_repo_shape.py` still finds; `--all` does the same for every
  git repository under `~/Projects` and `~/harness`. Neither form stages or
  commits anything (docs/specs/setup-command.md).
- `scripts/setup_repo.py --root PATH --landing-remote NAME` writes only
  `.agent-harness.json`, from an existing remote and its
  `refs/remotes/NAME/HEAD`, as a second run
  (docs/specs/bitbucket-landing.md item 8). `scripts/repo_policy.py` accepts
  only the services `github` and `bitbucket` and only `landing_mode` `pr`.
- The farm controller drives a repository other than agent-harness only
  when `start_refusal` in `harness/farm/controller.py` finds its line in
  agent-harness `_dev/farm/repositories` (a local file git ignores there)
  and then `setup_refusal` finds, in this order, `.agent-harness.json`, a
  `.gitignore` that ignores `/_dev/farm/controller/`, `/_dev/farm/rounds/`
  and `/_dev/farm/records/` (`FARM_IGNORED`), and `.agent-harness-check`
  (`CHECK_FILE` in `scripts/todo_v3.py`). Each reports only the first one
  missing.
  setup_repo.py writes none of the registry line, the three ignore lines and
  `.agent-harness-check`.
- In a repository whose `.gitignore` ignores every top-level path (`/*`) and
  re-includes listed ones, as MSprimary's and TDF's do, `.agent-harness.json`
  is ignored and cannot be added.
- `integrate.py` `publication_ready` refuses a lane PR until
  `scripts/repo_policy.py confirm-publication` has set
  `agent-harness.publicationBase`, and `repo_policy.py install` refuses to
  run before it (docs/specs/farm-any-repo.md, setup step 5). On 2026-11-17
  ~/Projects/claude-account-router has no `agent-harness.publicationBase`.
- `todo_v3.py admit` takes the decision id prefix from the units already in
  `docs/decisions/units/` and refuses an empty ledger.
- Claude Code keeps a linked worktree's project entry in `~/.claude.json`,
  `hasTrustDialogAccepted` among it, under the main checkout's path: the
  session the investigate agent of account-router ran in
  `~/Projects/investigate-account-router` is recorded as `lastSessionId` of
  `projects["~/Projects/claude-account-router"]`, and no `investigate-*` path
  has an entry. Trusting a repository's main checkout therefore covers every
  worktree of it.

### Finished behaviour

1. `scripts/setup_repo.py --root PATH --hosting local|github|bitbucket` is
   the one command that makes a new repository, or one set up only in
   part, ready. `--hosting` is required and is how the repository is kept:
   local git only, GitHub, or Bitbucket. `--bitbucket WORKSPACE/REPO_SLUG`
   names the existing Bitbucket repository when the repository has no
   Bitbucket remote.
2. Local git only gives the shape exactly as `--root` gives it today and
   does nothing else: no registry line, no `.agent-harness.json`, no commit.
   Such a repository is not driven by the farm, since landing is only by PR.
3. GitHub or Bitbucket gives the shape and, in the same run:
   - uses the repository's existing remote on the chosen service. For
     GitHub, when the repository has no commit and no GitHub remote, it
     creates a private repository on GitHub named after the root's
     directory, with the initial commit GitHub itself makes on its main, and
     adds it as the remote `origin`, as claude-account-router's is. For
     Bitbucket, when the repository has no commit
     and no Bitbucket remote, it adds the repository `--bitbucket` names as the
     remote `bitbucket` with the URL
     `git@ssh.bitbucket.org:WORKSPACE/REPO_SLUG.git`, the one Bitbucket form
     `scripts/repo_policy.py` recognises, and is refused when neither is
     there. A Bitbucket
     repository is prepared by someone else and handed over empty, so when
     it has no main branch the run has Bitbucket itself make the first
     commit on `main`, holding `README.md` with the root's directory name
     as its title, through Bitbucket's API
     (`POST /2.0/repositories/{workspace}/{repo_slug}/src`) with the
     credentials the `Bitbucket` class of `harness/farm/integrate.py`
     already uses. In a repository with no commit, local main starts from
     that remote's main, so the run's PR has a main to merge into and
     nothing local is pushed to main. This comes before the run gives the
     shape: the shape then finds the `README.md` that main holds and keeps
     it, as setup never overwrites an existing file, so no untracked file
     stands in the way of checking out main;
   - writes `.agent-harness.json` from that remote's URL and default branch,
     after setting `refs/remotes/NAME/HEAD` from the remote when a remote
     the run added has none,
     as `--landing-remote` writes it today;
   - makes the repository's `.gitignore` ignore each path of `FARM_IGNORED`
     that git does not already ignore there, and makes git not ignore
     `.agent-harness.json` and `.agent-harness-check` at the root when it
     ignores them;
   - writes `.agent-harness-check` when the root has none, and leaves an
     existing one as it is; the line it writes runs
     `export PYTHONUTF8=1 PYTHONDONTWRITEBYTECODE=1; python3 -m pytest -q -p no:cacheprovider -rs tests`
     and counts pytest's exit 5 (no tests collected) as success, so a
     repository with no test yet passes it;
   - adds to the repository's `CONTRIBUTING.md`, after the four team rules,
     a fifth rule when it does not hold it: `.agent-harness-check` is the
     one entry point of the checks that judge its lanes, so a new check is
     added to that command and not run by a route of its own. The
     repository-shape line of `CONTRIBUTING.md` in `harness/global/CLAUDE.md`
     describes every repository and stays as it is;
   - when `docs/decisions/units/` holds no unit, records the repository's
     first decision unit, under the prefix `d-ah-` that TDF, MSprimary and
     ivy use too, stating how the owner chose to keep the
     repository. The run writes it on its own branch with
     `new_decision.allocate`, as `todo_v3.py admit` writes its unit, so it
     lands in the run's one PR and not in a records PR of its own; `todo_v3.py admit` then takes its prefix from that unit as
     it does today, so the first `/adopt` is not refused for an empty
     ledger;
   - sets `hasTrustDialogAccepted` to `true` in `~/.claude.json` under
     `projects[<root>]`;
   - takes the setup files: every file inside the repository that setup
     creates or edits (the shape files it creates, `.gitignore`,
     `.agent-harness.json`, `.agent-harness-check`, `CONTRIBUTING.md` and
     the first decision unit) whose working-tree content main does not
     hold, whether this run, an earlier run or a hand wrote it. A file git
     ignores after the run's `.gitignore`, such as `.env`, is never a setup
     file and is never committed. A file main tracks under `_dev/plan/`
     that setup moved to `_dev/archive/plan/` is a setup file too, and the
     PR carries its removal from `_dev/plan/` with its copy under
     `_dev/archive/plan/`. When there
     is any, it commits them on a branch of its own, opens a PR of it to
     the configured main branch, merges
     that PR itself, as `scripts/land_records.py` merges a records PR,
     although it touches paths outside the record directories, and
     fast-forwards local main to the remote's main. The Authority line of
     `harness/global/CLAUDE.md` (and `harness/generated/AGENTS.md` rendered
     from it), which leaves merging and fast-forwarding main to the owner,
     and the docstring of `scripts/land_records.py`, which leaves every
     branch touching other paths to the owner's merge, are rewritten in the
     same work to name setup's own PR as the one that setup merges. The
     run makes no local commit on main and pushes nothing to it; the only
     commit on main that is not a merge of its PR is the initial one GitHub
     or Bitbucket itself makes on an empty repository above. When main
     already holds every setup file, as on a repository whose earlier setup
     PR merged, the run opens no PR, fast-forwards local main to the
     remote's main, and goes on to item 4. In this item and the next,
     main is the `main_branch` of `.agent-harness.json`.
4. The same run then finishes the setup on that local main: it runs the
   Phase 0 confirmation,
   `scripts/repo_policy.py --root PATH confirm-publication refs/heads/<main_branch>`,
   then `scripts/repo_policy.py --root PATH install`, so `integrate.py`
   `publication_ready` does not refuse the first lane PR, and then adds the
   root's absolute path as a line of agent-harness `_dev/farm/repositories`
   when no line there already resolves to it. Registration comes last, so
   no controller pass starts before the setting, the check and Phase 0 are
   in place. After the one run `setup_refusal` returns nothing for the
   repository, and the agent that ran it types no further command.
5. Two forms of `scripts/setup_repo.py` are removed, and the form of item 1
   is its only form:
   - `--landing-remote NAME`, the separate run that writes only
     `.agent-harness.json`; the run that shapes the repository writes it,
     and the hint `setup_refusal` prints for a missing `.agent-harness.json`
     names the one command.
   - `--all`, with the search of `~/Projects` and `~/harness` it runs.
   The docstring of `scripts/setup_repo.py` is rewritten to the one form,
   and so is every pointer that names the command without `--hosting`: the
   always-loaded line of `harness/global/CLAUDE.md` (with
   `harness/generated/AGENTS.md` rendered from it by
   `scripts/render_harness.py`), and the docstring and the `_dev/plan/`
   message of `scripts/check_repo_shape.py`.
6. `scripts/new_decision.py`, writing a repository's first decision unit
   or first relation, creates `docs/decisions/units/` or
   `docs/decisions/relations/` when the tree it writes in has none, as the
   temporary records worktree made from a main that never held a file
   there has none.
7. The root-commit warning of `harness/leak-check/hooks/pre-commit` that a
   `.gitignore` is not allow-list shaped, and the `doctor` warning of
   `harness/leak-check/leak_scan.sh` that a `.gitignore` is deny-list
   shaped, are removed; the `.gitignore` setup writes, which lists what git
   ignores, is the form a new repository takes.
   `harness/leak-check/reference/gitignore-allowlist.md`, which tells a new
   repository to take the allow-list form, is rewritten or removed in the
   same work, and so is every pointer to it: `harness/leak-check/README.md`,
   the header comment and the root-commit warning of
   `harness/leak-check/hooks/pre-commit`, the comment and the
   missing-`.gitignore` doctor line of `harness/leak-check/leak_scan.sh`,
   and the message of `harness/hooks/git_gate.py` that names it.
8. The rule in `SPEC_RULES` of `scripts/investigate.py`, which the
   investigate agent's brief carries, names for rewriting or removal every
   `.md` file outside `docs/decisions/`, `docs/specs/` and `_dev/` that
   describes the replaced version; a Spec under `docs/specs/` is never
   named for rewriting, as admitted Specs stay as they were adopted.

## Non-goals

- Rewriting a Spec under `docs/specs/` or a record under `docs/decisions/`
  that describes the removed forms or setup's earlier behaviour.
- Changing what `setup_refusal` checks or the order it checks it in.
- Creating a repository on Bitbucket.
- Publishing a repository's existing local history to a new remote: a
  repository that holds commits and has no remote on the chosen service.
- A repository whose local main holds commits its remote's main lacks, as
  lab_akatsuki_pipeline's holds 19 on 2026-11-17.
- A GitHub repository that exists with no main branch yet.
- A repository with no commit whose working tree already holds files, such
  as a `README.md` an earlier setup wrote.
- Doing anything to rows already open in a repository's queue when it is
  registered.
