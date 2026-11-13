# Every local repository gets the same added files for team work: TEAM.md, CONTRIBUTING.md and AGENTS.md

## Scope

### The owner's words (verbatim)

Round 1:

「team-repo チームで使っても壊れない repo の形を、私の全部の local repo
  にそろえる。チームとは、業務開発で一緒に作業する別の人のこと。全員が AI を使う前提。
  1 今ある構成は変えず、ファイルを足すだけにする。どの repo も同じ形にする。setup_repo.py で足し、check_repo_shape.py
  で確かめる。
  2 TEAM.md には、誰が全権限を持つかと、仕事の任せ方だけを書く。役割の一覧は作らない。任せたことは PR に記録する。AI
  はメンバーに入れない。
  3 CONTRIBUTING.md の決まりは 5 つ。ブランチと PR で作業し、merge は全権限を持つ人だけ（GitHub や Bitbucket
  の設定で止める）。1 つの PR に 1 つの作業で、PR のひな形を置く。scripts/ci が通るまで merge しない。AI
  を使った人が責任を持ち、変更を自分で見る。秘密と本物のデータは入れない。
  4 AGENTS.md には、その repo の事実と、記録の置き場所だけを書く。「AI はこうしない」という決まりは書かない。私の agent
  も読むから。そういう決まりは、スクリプト、hook、GitHub などの設定で止める。
  5 GitHub と Bitbucket のどちらでも使えるようにする。違いは CI の設定と CODEOWNERS だけに閉じ込める。入口は共通の
  scripts/ci で、中身は repo ごとに変えてよい。
  6 記録の説明ファイル（governance の reference）と、それが使う道具を各 repo に写す。agent-harness がなくても、その repo
  だけで記録が書けて確かめられるようにする。写したものが agent-harness の元と同じかは check_repo_shape
  で確かめる。説明の中の ~/harness/agent-harness の場所は、repo の中の場所に直す。
  7 global の CLAUDE.md（harness/global/CLAUDE.md）の Repository shape も、この形に合わせて直す。」

Round 2:

「team-repo 1 docs系は別に操作させない方が良い。ツールまで広げると不整合が大量に発生するだろうから、記録の説
  明ファイルと道具を各repoに写す件（指示の6）はやめる。2 全権を持つ人の名前は私の名前だけでいい。基本的に。3
  GitHubとBitbucketで分ける必要はない。というかPRのテンプレートはない方が良いだろう。4
  GitHub用とBitbucket用、どっちも入れておく。5 既にあるAGENTS.mdは触らない。6 git単位。~/Projects と ~/harness の下のgit
  repo全部。worktreeは除く。7 写さないので不要。8 写さないので不要。」

Round 3:

「team-repo 1 gitに関わらない人（営業側の人、上司など）も含めたい。だとすると議事録で出てくるような本名とかで
  管理する方が良いかもしれない。decisionにも人の名前を入れているが通っているので、leak-checkはそこまで止めないはず。2
  scripts/ciはやめるべきかもね。確かめる中身はGitHub ActionsとBitbucket Pipelinesに書く。3 laneがやる。4 はい。」

Round 4:

「team-repo 1 本名というよりその場で出す名前の方が正しい。leak-denylistに私の名前は入っていない。CODEOWNERSは
  1つにまとめられるならまとめる。2 私が対応する。何を書くかは後回し。3
  scripts/ciは戻す。CIファイルはscripts/ciを呼ぶだけ。新しいrepoのscripts/ciはtests/があれば走らせ、なければ通す。4
  agent-harnessのCIは当面tests/だけ。5 決めない。6 symlinkにする。」

Round 5 (2026-11-10). The owner's first words of this session:

「team-repo、ってなんで作られていないんだろう?普通にほしいんだけどな質問回答していないから?」

「teamrepoの質問に回答しようか.」

Asked whether CODEOWNERS is needed at all, the owner asked:

「CODEOWNERSってそもそも必要なのかな?」

Offered "1. place no CODEOWNERS; the only host difference is the two CI
files (recommended)" and "2. keep two files, one for GitHub and one for
Bitbucket", the owner answered:

「はい。完全削除しましょう.
testについても考える必要なさそうだけど. symlinkするのっては.githubと.bitbucketの話では？
TEAM.mdは書きたいときに書く感じがいいだろう.そしてここの修正権限とかは別に今実装しなくていいや。あとagentがかけるようにしておけばいい.」

Round 6 (2026-11-10). Asked whether agents should be told where `TEAM.md`
lives and what it holds, the owner answered:

「teammdはまあ形くらいは決めておいた方が良いか. 名前, role,みたいな感じ?roleはまあ普通の自然言語でいい気がするけど. teammdについてだが,globをしたら必ず見えるし、私が使う場合はglobalmdに記載があるので多分agentは気づくと思う」

Round 7 (2026-11-10). Asked how `TEAM.md` appears in the global
`CLAUDE.md`, its written form, whether a script checks that form, and what
setup does with a regular `CLAUDE.md` (A: no `AGENTS.md`; B: both regular
files), the owner answered:

「ああ。setupで自動配備、書き方は多分mdタグとかで指定できるんじゃね？もし厳しいならjsonでもいいけど 2. 形をスクリプトで確かめる方が良いだろう. Aについてはそれは私のlocalではすんごい不整合だ.これはおかしい.setupが効いていない.Bもか.」

Round 8 (2026-11-10). Offered "1. check the pair inside check_repo_shape
too, failing any repository whose pair drifts (recommended)" and "2. keep
checking the pair in agent-harness only", the owner answered:

「防ぎます.1」

Round 9 (2026-11-10). Told that this lane runs setup on every local
repository, the owner answered:

「このlaneがsetup走らせるの？いや走らせなくていいよ.これはmainに報告しようか。setupを走らせるコマンドを作りたいって。 --allか--指定か.みたいな感じかな.todoにideaとして残してと伝えよう」

Round 10 (2026-11-10). Told that GitHub cannot restrict merging on a
personal account's repositories, that `CONTRIBUTING.md` names a person with
full authority whom nothing names, and that the agent-harness `scripts/ci`
needs `pytest`, which the hosted runners lack, the owner answered:

「GitHub で「merge は全権限を持つ人だけ」→これ廃止しましょう。これはrepoごとの調整であってteammdで管理するものではない.ぜん権限云々の話は全てなしにしましょう. ciに関しては今回のspecでやらなくていいや.」

Round 11 (2026-11-10). Offered, as recommended options, "K1. drop the
'no merge until scripts/ci passes' rule for now, leaving four rules, and
restore it when CI is built" and "L1. tell the main session to record CI as
a TODO idea", the owner answered:

「OK.完了かな.」

Round 12 (2026-11-10). Offered "1. a fifth CONTRIBUTING.md rule that a
handed-over task's PR names who it was handed to (recommended)", "2. a
separate 'how work is handed' section in TEAM.md" and "3. drop the
handing-over topic", the owner answered:

「3」

Round 13 (2026-11-10). Told that listing the record locations in the
`AGENTS.md` setup writes breaks the rule that a root `AGENTS.md` holds only
facts no command reproduces, and offered "1. setup writes only a title line
with the repository's name, no record locations (recommended)" and "2. keep
the record locations and amend that rule in the global `CLAUDE.md`", the
owner answered:

「1」

Round 14 (2026-11-10). Told that the title line is itself a fact a command
reproduces, and asked to choose between "1. write only the title line, as
chosen in Round 13" and "2. leave it empty", the owner first asked
「見出しだけかくデメリットって何？」 and 「でもその後修正されるんじゃないの?」,
then answered:

「1」

Round 15 (2026-11-10). Asked how strict the `TEAM.md` check is, and
offered "1. the header is fixed as `| name | role |`, headings and prose
around the table are free, exactly one table (recommended)", "2. the file
holds only the table, header fixed" and "3. any one two-column table,
anything around it", the owner answered:

「1」

How these rounds combine into the current scope:

- Governance references and tools are not copied (Round 2 withdraws Round 1
  item 6), and the `docs/` shape rule is unchanged. No PR template is added
  (Round 2 item 3).
- Nothing about full authority remains (Round 10): not in `TEAM.md`, not in
  `CONTRIBUTING.md`, and no person is written by setup. Who may merge is
  adjusted per repository on its host, outside this Spec. This withdraws the
  authority parts of Round 1 items 2 and 3 and Round 2 item 2.
- CI is out of this Spec (Round 10): no `scripts/ci`, no GitHub or Bitbucket
  CI file, and no `CODEOWNERS` (Round 5). Rounds 3 and 4 on `scripts/ci` and
  the CI files, and Round 1 item 5, therefore leave nothing in this Spec;
  with them goes the only difference between GitHub and Bitbucket.
- This lane runs setup in agent-harness only (Round 9 withdraws Round 3
  item 3); Round 2 item 6 (which repositories) and Round 4 item 5 (branch
  name, uncommitted changes) no longer apply.
- Round 5 states that Round 4 item 6's symlink concerned `.github` and
  `.bitbucket`, which with `CODEOWNERS` gone applies to nothing.
- `TEAM.md` is added by setup to every repository (Round 7, replacing Round
  5's "written when wanted"), in a fixed Markdown form of a name and a role
  in plain natural language per person (Round 6, replacing Round 1 item 2's
  "no list of roles"), checked by a script (Round 7). Any edit permission on
  it is left unimplemented (Round 5). How work is handed to someone, and
  recording handed-over work in its PR (Round 1 item 2), are dropped
  (Round 12); neither `TEAM.md` nor `CONTRIBUTING.md` states them.
- Round 7 calls a regular `CLAUDE.md` (cases A and B) an
inconsistency setup should not have left. The main session's count on
2026-11-10 found 10 git repositories under `~/Projects` and `~/harness`
(worktrees excluded): 8 hold `AGENTS.md` as a regular file with `CLAUDE.md`
a symlink, 2 hold neither, and none is in case A or B. By the first
principle in this repository's `AGENTS.md`, setup handles the two cases
that occur and has no handling for A or B. The shape check does fail A and
B, because the owner chose in Round 8 to fail any repository whose pair
drifts; that refusal is the owner's decision, not a handling designed here.

### Now (snapshot at `0f794437`)

- `scripts/setup_repo.py` creates every entry of `REQUIRED` in
  `scripts/check_repo_shape.py` plus `README.md`, and `source/` when no
  `src/`, `scripts/`, `source/` or package directory exists. It never
  overwrites: a missing file is opened with `"x"`, and the common ignore block
  is prepended only when `.gitignore` does not already start with it.
- `REQUIRED` mirrors the shape tree in `harness/global/CLAUDE.md` lines 5–32
  (d-ah-20261014-121625: every drawn entry is required, empty if nothing goes
  in it). Neither draws `TEAM.md`, `CONTRIBUTING.md`, a PR template,
  CI configuration or any governance reference. None of these exists in
  agent-harness itself. d-ah-20261014-121625 left adding missing entries to
  repositories other than agent-harness out of its row.
- `check_repo_shape.py` `docs_shape_violations` refuses every tracked path
  under `docs/` other than the named governance files, files directly under
  `docs/decisions/units/`, `docs/decisions/relations/`, `docs/failures/`, and
  specs under `docs/specs/` (d-ah-20261007-005440). This work adds nothing
  under `docs/` and leaves that rule as it is.
- Setup creates `README.md` but not `AGENTS.md`; the shape check accepts
  either as the orientation file, and fails a tree holding neither
  `README.md` nor `AGENTS.md`. Neither `scripts/setup_repo.py` nor
  `scripts/check_repo_shape.py` reads `CLAUDE.md` or checks the pair, and
  `scripts/check.py` runs the pair check on agent-harness only, so nothing
  has kept the pair in other repositories. `scripts/check_repo_doc_pair.py` refuses an
  `AGENTS.md` without a `CLAUDE.md` symlink pointing to it, a regular-file
  `CLAUDE.md`, and a `CLAUDE.md` without an `AGENTS.md`; a repository with
  neither file passes.
- Setup refuses an entry that exists with the wrong kind, or is a symlink, and
  writes every other missing file empty unless a validator defines its
  minimal content (d-ah-20261014-121625, d-ah-20261014-140538).
- The global `CLAUDE.md` is loaded by every session through
  `~/.claude/CLAUDE.md` and rendered into `harness/generated/AGENTS.md`;
  `scripts/render_harness.py --check` and `scripts/check_always_loaded.py`
  (cap 32,768 bytes) run in `scripts/check.py`, as does
  `scripts/check_repo_shape.py` on agent-harness itself.

### Finished behaviour

1. Additions only. `scripts/setup_repo.py --root PATH` adds each new entry
   below that is missing and never changes or overwrites an existing file,
   including an existing `AGENTS.md`, `TEAM.md` or `CONTRIBUTING.md`; the
   one existing change it keeps making is prepending the common ignore block
   to a `.gitignore` that does not start with it.
   Running it twice changes nothing. Every repository gets the same set of
   entries. The new entries are `TEAM.md`, `CONTRIBUTING.md` and
   `AGENTS.md`. `CLAUDE.md` is not an entry of `REQUIRED`:
   setup creates it, as a symlink to `AGENTS.md`, only in the run that
   creates `AGENTS.md`, and the pair is checked by Finished behaviour 5. An
   existing `CLAUDE.md` symlink is therefore never an entry setup checks or
   refuses, so setup runs in agent-harness and in the 8 counted repositories
   that already hold the pair. Setup writes every other missing file empty
   unless a validator defines its minimal content (d-ah-20261014-121625);
   `CONTRIBUTING.md` (Finished behaviour 3) and `AGENTS.md` (Finished
   behaviour 4) are exceptions to that rule, as `README.md` already is in
   setup's code, because the owner's words fix their content although no
   validator checks it. Nothing is added under `docs/`, and no CI
   file, `scripts/ci`, `CODEOWNERS` file or PR template is added.
2. `TEAM.md` holds one Markdown table with two columns, a person's name and
   their role, the role written in plain natural language; one row per
   person. Headings and prose may surround the table. Setup writes the header row and the delimiter row only (`| name |
   role |` and `| --- | --- |`, which GitHub-flavoured Markdown needs to
   recognise a table), and the owner or an agent adds people when someone
   wants to. Nothing restricts who may edit it. It names no AI as a member.
   `check_repo_shape.py --root PATH` passes when `TEAM.md` holds exactly one
   Markdown table, its header row exactly `| name | role |` followed by a
   delimiter row; headings and prose before or after the table are free,
   and the data rows are not checked (Round 15).
   It fails otherwise.
3. Setup writes into a new `CONTRIBUTING.md` these rules, and names no
   person and no authority (the shape check requires only that the file
   exists):
   1. Work on a branch through a PR.
   2. One PR carries one piece of work.
   3. The person who used AI is responsible for the change and reviews it
      themselves.
   4. No secrets and no real data are committed.
   Round 1 item 3's "no merge until `scripts/ci` passes" is left out until
   CI is built (Round 11).
4. An existing `AGENTS.md` is left byte for byte as it is. Where `AGENTS.md`
   is missing, setup creates an `AGENTS.md` holding only a title line with
   the repository's directory name, the same `# <name>` line it writes into
   a new `README.md` (Round 13, kept in Round 14). It does not list where
   the records live, which the global shape tree already draws (Round 13,
   replacing that part of Round 1 item 4). The title line is a fact a
   command can reproduce; the owner kept it knowing that, since the file is
   rewritten when the repository's facts are added. The repository's facts are
   added later by the owner or an agent. Setup creates `CLAUDE.md` as a
   relative symlink whose link text is exactly `AGENTS.md`, the only target
   `scripts/check_repo_doc_pair.py` accepts, so `scripts/check_repo_doc_pair.py --root PATH` passes
   afterwards. A regular `CLAUDE.md`, with or without an `AGENTS.md`, occurs
   in no local repository; setup has no handling for it, and the shape check
   fails it (Finished behaviour 5, Round 8).
   No file setup creates states a rule of the form "the AI does not do X";
   such a rule is enforced by a script, a hook or a hosting setting instead.
5. The orientation rule (`ORIENTATION` in `scripts/check_repo_shape.py`,
   passing on `README.md` or `AGENTS.md`) is left as it is, and `README.md`
   stays out of `REQUIRED` (Round 1 item 1: keep the existing structure and
   only add files). With `AGENTS.md` required the rule always passes; it
   breaks nothing, and a repository that orients through `AGENTS.md` alone
   is not newly failed.
   `check_repo_shape.py --root PATH` fails when any new entry is missing,
   and fails, in any repository, whenever `scripts/check_repo_doc_pair.py
   --root PATH` would refuse the `AGENTS.md` and `CLAUDE.md` pair (Round 8).
6. `harness/global/CLAUDE.md` Repository shape draws the new entries, each
   with its purpose, within the always-loaded cap of
   `scripts/check_always_loaded.py`, and `harness/generated/AGENTS.md` is
   regenerated with `scripts/render_harness.py`. `REQUIRED` in
   `scripts/check_repo_shape.py` keeps mirroring the drawn tree.

Create `TEAM.md` and `CONTRIBUTING.md` in agent-harness.

### Dependents

- `scripts/check.py` runs `scripts/check_repo_shape.py` on agent-harness, so
  agent-harness gains the new entries in the same change.
- Every repository that has not yet run the new setup fails
  `check_repo_shape.py --root PATH` for the missing new entries until setup is
  run there.
- `scripts/check_repo_doc_pair.py` runs on agent-harness in `scripts/check.py`;
  agent-harness already holds the pair and its `AGENTS.md` is not changed.

## Non-goals

- Running setup on any repository other than agent-harness (Round 9). A
  command that runs setup on all local repositories or on named ones is the
  owner's separate idea, reported to the main session for the TODO queue.
- CI of any kind (Round 10): `scripts/ci`, GitHub Actions and Bitbucket
  Pipelines files.
- Who may merge, or any notion of full authority (Round 10); that is set per
  repository on its host.

## Owned paths

- `.gitignore`
- `AGENTS.md`
- `CLAUDE.md`
- `CONTRIBUTING.md`
- `README.md`
- `TEAM.md`
- `WINDOWS.md`
- `_dev/demo/stage3-violation.log`
- `_dev/measure/2026-08-12-seats-first-real-panel/seat-findings.json`
- `docs/failures/collected.jsonl`
- `docs/failures/failures.jsonl`
- `docs/human-input.jsonl`
- `docs/specs/acceptance-rules.md`
- `docs/specs/acceptance-scope-gate.md`
- `docs/specs/admit-dropped-paths.md`
- `docs/specs/admit-placeholder-id.md`
- `docs/specs/agent-supervisor.md`
- `docs/specs/agent-supervisor2.md`
- `docs/specs/agent-whoami.md`
- `docs/specs/away-mode.md`
- `docs/specs/commit-auto.md`
- `docs/specs/continue-outcome.md`
- `docs/specs/controller-placeholder-and-answers.md`
- `docs/specs/controller.md`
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
- `docs/specs/herdr-ops-reviewer-tests.md`
- `docs/specs/inv-ask-owner.md`
- `docs/specs/inv-outside-codex4.md`
- `docs/specs/inv-pr-landing6.md`
- `docs/specs/investigate-one-role.md`
- `docs/specs/investigate-session.md`
- `docs/specs/investigate-spec-writer.md`
- `docs/specs/investigate-tool.md`
- `docs/specs/lane-owned-not-forbidden.md`
- `docs/specs/lane-review.md`
- `docs/specs/local-main-pr-only.md`
- `docs/specs/main-sync.md`
- `docs/specs/multiple-main-sessions.md`
- `docs/specs/overlap-lanes.md`
- `docs/specs/owned-paths-derived.md`
- `docs/specs/readmit-open-lane.md`
- `docs/specs/retire-tabby-cmux-grok.md`
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/row-replacement.md`
- `docs/specs/script-owned-herdr-ops.md`
- `docs/specs/skill-commands.md`
- `docs/specs/skill-doc-decision-ids.md`
- `docs/specs/spec-bare-check.md`
- `docs/specs/spec-writing.md`
- `docs/specs/start-check-git-ref.md`
- `docs/specs/start-check-path-guess.md`
- `docs/specs/start-check-program-body.md`
- `docs/specs/status-view.md`
- `docs/specs/t-ah-20261014-133428.md`
- `docs/specs/t-ah-20261015-132553.md`
- `docs/specs/t-ah-20261015-182517.md`
- `docs/specs/todo-drop.md`
- `docs/specs/todo-order.md`
- `docs/specs/todo-v3.md`
- `docs/specs/tool-simplify.md`
- `harness/config/hooks.toml`
- `harness/farm/integrate.py`
- `harness/generated/AGENTS.md`
- `harness/global/CLAUDE.md`
- `harness/global/reference/governance-decisions.md`
- `harness/global/reference/governance-failures.md`
- `harness/hooks/git_gate.py`
- `harness/hooks/render_guard.py`
- `scripts/check.py`
- `scripts/check_always_loaded.py`
- `scripts/check_doc_roles.py`
- `scripts/check_leak_wiring.py`
- `scripts/check_repo_doc_pair.py`
- `scripts/check_repo_shape.py`
- `scripts/git-hooks/pre-commit`
- `scripts/governance_docs.py`
- `scripts/harnessctl.py`
- `scripts/hook_probe.py`
- `scripts/prune_tests.py`
- `scripts/render_harness.py`
- `scripts/setup_repo.py`
- `scripts/skillctl.py`
- `scripts/todo_v3.py`
- `scripts/try_failure.py`
- `skills/deadcode/scripts/deadcode.py`
- `skills/fix-pr/scripts/fix_pr.py`
- `skills/herdr-ops/scripts/smoke_live.py`
- `skills/leak-check/hooks/pre-commit`
- `skills/leak-check/leak_scan.py`
- `skills/leak-check/leak_scan.sh`
- `skills/leak-check/reference/gitignore-allowlist.md`
- `skills/leak-check/reference/operating-notes.md`
- `skills/leak-check/scripts/tests/test_collect.py`
- `skills/leak-check/tests/test_guards.py`
- `tests/DELETED.jsonl`
- `tests/test_harnessctl.py`
- `tests/test_pr_landing.py`

## Execution notes

Reconciliation f30f2b31525300e1f335089f82f98668c8ddf00a t-ah-20261110-163430 DONE: Landed PR #86 for 163430-1 at b2c353fbd92dffb836dc3383980f255334601065

