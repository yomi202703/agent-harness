# Link the main checkout's gitignored inputs into investigation and lane worktrees by a per-repository declaration

## Scope

1. A repository declares the gitignored paths its worktrees get from the
   main checkout in a committed file at its root, `.worktree-links`, written
   in `.gitignore` syntax and read from the main checkout. Git decides both
   halves, so the syntax is git's own (anchoring, `**`, `!`, a trailing
   `/`): the candidates are the paths
   `git ls-files --others --ignored --exclude-standard --directory` lists in
   the main checkout, and a candidate is linked when `.worktree-links`
   matches it. The match runs as `scripts/repo_policy.py` already matches
   paths against the common ignore block: `git check-ignore --no-index`
   with the paths on its input, run in an empty scratch repository whose
   `core.excludesFile` is `.worktree-links`, so no other exclude source is
   read. Git learns that a candidate is a directory from the trailing `/`
   the listing writes after a directory's path; a file or a symlink is
   listed without one, so a directory-only entry never matches it. That listing names a wholly ignored directory once and
   never its contents, so candidates do not overlap and the order of
   entries changes nothing; a path inside a wholly ignored directory is
   reached only by an entry that matches the directory. Git lists a
   symlink in the main checkout as one path and does not walk into it, so
   a symlink an entry matches is linked as it is. A directory-only entry
   such as `/data/` never matches a symlink, as in git; the common ignore
   block's `/data/` does not ignore one either, so a symlinked `data` was
   not linked under `LINKED` and is not linked now. On 2026-12-01 none of
   agent-harness, fainas, TDF and MSprimary had `data`, `.venv` or
   `node_modules` as a symlink. Each matched candidate is linked as
   `link_untracked` in `harness/workers/scripts/_worktree.py` links a name
   today: a directory as a real directory whose children are symlinks, a
   file or symlink as a symlink, nothing already present in the worktree
   replaced, and every link that would show as untracked removed again and
   reported as skipped. A matched path whose parent directories are missing
   from the worktree gets them made there as real directories first.
   Measured on 2026-12-01 with the default list below: in agent-harness the
   matches were `.env`, `.secrets/`, `data/` and
   `skills/xlsx-router/converter/node_modules/`; in MSprimary, whose
   `data/` holds a tracked file, each ignored child of `data/` was matched
   on its own; and in a scratch repository ignoring `/data`, a symlink
   `data` was listed as the single path `data`. A
   directory the main checkout ignores only through a `.gitignore` inside
   it, as `venv` writes one since Python 3.13, links nothing: git does not
   read a `.gitignore` through the symlink in the worktree, so its children
   show as untracked there and are reported as skipped.
2. A repository without `.worktree-links` gets the default list, in the
   same syntax: `/data/`, `/.env`, `/.env.*`, `/.secrets`, `.venv/` and
   `node_modules/`, the last two matching at any depth. A tracked match such
   as `.env.example` is not a candidate, since git lists only untracked
   paths. `.venv` and `node_modules` stay linked as d-ah-20261003-091530
   chose, a tool's install or cache write in them landing in the main
   checkout's environment. The fixed tuple `LINKED` in
   `harness/workers/scripts/_worktree.py`, which holds `data`, `.env`,
   `.venv` and `node_modules`, is removed, so a lane's worktree gains the
   gitignored `.env.*` files and `.secrets`, and the nested `node_modules`
   and `.venv` the repository ignores itself, as agent-harness's
   `skills/xlsx-router/converter/.gitignore` ignores its `node_modules/`; the declaration or this default is the one list every caller of
   `link_untracked` uses (d-ah-20261201-140445). No Markdown file outside
   `docs/decisions/`, `docs/specs/` and `_dev/` describes the fixed list or
   what a worktree is linked (searched on 2026-12-01 for `LINKED`,
   `link_untracked`, `.venv`, `node_modules`, and for `symlink`, `linked`
   and `link` on lines naming `data`, `.env`, `secrets`, a lane, a worker
   or a worktree), so none is rewritten.
3. `scripts/investigate.py start` links the declared or default paths into
   the investigation's worktree right after it creates it, before the agent
   starts, and the start result names what was linked and what was skipped,
   with the reason. A link that cannot be made does not stop the
   investigation from starting; it is reported as skipped. The start brief
   `brief_text` writes for the investigate agent names the linked paths and
   says that the agent does not edit, create or delete anything through
   them, that a tool's write into a linked dependency directory such as
   `.venv` or `node_modules` lands in the main checkout's environment, and
   that the linked credentials may reach outside services as far as the
   investigation's experiments need, never a deploy, a change to a
   production system or another act that cannot be undone
   (d-ah-20261201-141153). `skills/investigate/SKILL.md`, whose "When to
   use" says what `start` creates and gives the agent, is rewritten to say
   that the investigation's worktree gets the linked paths and that the
   brief carries these rules; no other Markdown file outside
   `docs/decisions/`, `docs/specs/` and `_dev/` describes the investigation
   worktree, the start result or the brief (searched on 2026-12-01 for
   `investigate.py`, `investigation's worktree`, `investigation worktree`
   and `start brief`).
4. A lane's writer and reviewer worktrees keep being linked at each spawn
   through `harness/workers/scripts/spawn.py --write --worktree` and
   `prepare_writer`, now with the declared or default paths.
   `WRITER_PROTOCOL` in `harness/workers/scripts/_common.py`, which both the
   writer's brief and the fixing reviewer's (`FIXING_REVIEWER`, the
   reviewer `round.py` spawns) carry and which already says that linked inputs are read-only, also says that the linked
   credentials may reach outside services only as far as checking that the
   work runs needs, never for a deploy, a change to a production system or
   another act that cannot be undone (d-ah-20261201-140514).
5. `README.md`, under `## Repository setup`, says what `.worktree-links` is,
   that it uses `.gitignore` syntax, the default list used without it, that
   only paths the main checkout ignores are linked, and that a path inside a
   wholly ignored directory is reached only by an entry matching that
   directory, so `data/raw/` under a wholly ignored `data/` links nothing,
   unlike Claude Code's `.worktreeinclude`. It adds this text and replaces no
   existing text.
6. The common ignore block `harness/global/gitignore.common`, which
   `scripts/setup_repo.py` writes at the top of a repository's `.gitignore`,
   gains `/.venv/` and `/node_modules/`, so a `.venv` and `node_modules` at
   the repository root are ignored by the main checkout and linked, a root
   venv that ignores itself only through its own `.gitignore` included
   (d-ah-20261201-144050). A nested venv that ignores itself only through
   its own `.gitignore` still links nothing, as Scope 1 says. agent-harness's own `.gitignore` begins with the
   new block. `harness/leak-check/reference/new-repository.md`, the one
   Markdown file outside `docs/decisions/`, `docs/specs/` and `_dev/` that
   names the block, describes it without listing its lines and is left as
   it is.

## Constraints

- The worker completes the work in the lane's worktree within the lane
  contract. The owner decides landing and irreversible operations.
- Decision units and relations are append-only. The ledger preserves earlier
  decisions as written when a later decision is linked to them.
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

## Preconditions

- Dependencies (`.venv`, `node_modules`) are linked from the main checkout
  rather than installed per worktree: d-ah-20261003-091530, on main.
- The owner chose, on 2026-12-01, a per-repository declaration with a default
  list, and linking for investigation worktrees as well as lanes:
  d-ah-20261201-140445, on main. `.secrets` stays in the default list on the
  owner's word of the same day, and so does the whole of `/.env.*`,
  production files such as `.env.production` included, though build tools
  load such files on their own: the owner, the same day, chose 「.env.* は全部入れる」
  over leaving them out. On that day no repository on this machine held a
  `.env.production`; TDF held a gitignored `.env.zip`, which `/.env.*`
  matches.
- The owner allowed, on 2026-12-01, a lane's agents to use linked
  credentials as far as checking that the work runs needs, never for a
  deploy: d-ah-20261201-140514, on main; the same day the owner chose to put
  that rule into the lane's worker instructions in this work.
- The owner set, on 2026-12-01, how an investigation's agent uses what is
  linked into its worktree: d-ah-20261201-141153, on main.
- The owner chose, on 2026-12-01, to add `/.venv/` and `/node_modules/` to
  the common ignore block: d-ah-20261201-144050, on main. On that day none
  of agent-harness, fainas, TDF and MSprimary tracked a file under a root
  `.venv/` or `node_modules/`.

## Non-goals

- No tool to start, watch, reset or stop a running app per worktree
  (`dev up/status/logs/reset/down`), no per-worktree port, URL or database,
  and none of mise, Isola, Portless, Playwright CLI, BranchBox or Docker
  Compose Watch is adopted; the owner, 2026-12-01: 「起動ループはそもそもやらなくていいや。」
- A lane's writer and reviewer instructions gain only the sentence on
  credentials in Scope 4; running the changed behaviour in the lane to
  confirm it works is later work, in Follow-ups.
- No `.worktree-links` is written into any repository, and
  `scripts/setup_repo.py` does not create one.
- Nothing is copied into a worktree: inputs are linked, never duplicated.
- A `.venv` holding an editable install of the main checkout's own source
  is not detected or skipped: on 2026-12-01 no configured repository on
  this machine has a `pyproject.toml` or `uv.lock`, and MSprimary, the only
  one with a `.venv`, installs no project of its own into it.
- `.worktreeinclude` is not read, though `.worktree-links` shares its
  syntax; d-ah-20261201-140445 set it aside because Claude Code copies what
  it lists into the worktrees it makes.
- Investigations keep their own worktree; running one without a worktree is
  later work, in Follow-ups.

## Follow-ups

- Run `scripts/setup_repo.py` again on fainas, TDF and MSprimary once this
  lands, so each one's `.gitignore` begins with the new common ignore block
  and their shape check stops reporting that it does not.
- Have a lane's reviewer run the behaviour the lane changed in the lane's
  worktree with the linked real inputs (data, environment, credentials),
  by the repository's own ways of starting or running it, and confirm the
  work actually runs before the lane is ready to land, so that no second
  investigation on main is needed to find out. Reaching outside services
  with the linked credentials is allowed as far as that check needs, never a
  deploy or another act that cannot be undone (d-ah-20261201-140514).
- Investigate running an investigation without a worktree of its own, in the
  main checkout, so it works with exactly what main holds and can experiment
  there; the owner, 2026-12-01: 「ゆくゆくinvestigate laneはworktree切られなくなる,つまり普通にmainと同じ情報を扱えるようになると見込んでいる」.

## Execution notes

- git also lists a directory no pattern matches whose contents are all ignored,
  followed by those contents (f-ah-20261201-153112; agent-harness's own
  `.claude/` among them). `declared_links` in `_worktree.py` leaves such a
  directory out, so candidates do not overlap. The entries of a nested venv
  that ignores itself are therefore linked one by one, show as untracked, are
  removed and are reported as skipped; the directories made for them stay,
  empty.
- The match shares `repo_policy.matched_paths` with the common ignore block;
  its scratch repository is made with no template.
- `link_untracked` reports a failed link, or a parent that is not a real
  directory in the worktree, as skipped. It reads the worktree status
  NUL-separated: the line format quotes some names, whose links stayed
  untracked (f-ah-20261201-153252).
  `investigate.py start` reports a failure of the whole linking as the skipped
  path `.`.
- `skillctl.py validate` no longer walks `node_modules`: the absolute links in
  a lane's worktree failed the common check (f-ah-20261201-153113).
- The common check was already red at the base on superseded citations
  (f-ah-20261201-153114); `check_repo_shape.py` now names the successor. The
  investigate skill's `script_ownership.json` is refreshed for its new text.
