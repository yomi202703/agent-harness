# xlsx-jsf and dotfiles stop being repositories; the converter and the tools agent-harness needs come into agent-harness

## Scope

### The owner's words (verbatim)

- 2026-11-14 (idea row t-ah-20261114-023659):
  「いやそれよりも先に、xlsx-jsfとdotfilesをそもそも必要なものなのかを考えるというのをやりたいかも。こいつらが邪魔になっている」
- 2026-11-14, answering a list in which 2 was folding xlsx-jsf into
  agent-harness and closing it as a repository, and 3 was keeping dotfiles
  as a settings place outside the rules:
  「2はありだね。これskillでしょ？ あと3というか,agentharnessの中の適切な位置とかないのかな？」
- 2026-11-14, told that xlsx-jsf is not a skill but the converter the
  `xlsx-router` skill runs, and answering what of xlsx-jsf moves (a
  everything, b `src/` and the build only, c the built bundle only), whether
  its commit history comes along (a files only, b git subtree), what happens
  to the two GitHub repositories and the local checkouts (a archive on
  GitHub and delete locally, b keep both, c delete on GitHub too), where
  dotfiles goes and who links it (a `harness/machines/mac-main/`, linked
  and audited by `harnessctl`; b the same place, linked by `bootstrap.sh`;
  c elsewhere), what of dotfiles moves (a the disk state including
  uncommitted changes, b the last commit), and what becomes of both
  repositories' own records:
  「1a 2aだがもうgit履歴ごと削除しいい気がするが. 3c 4a 5a 6んー。これら削除して良さそう」
  (everything moves; files only, and the git history is deleted with the
  repositories; both GitHub repositories and both local checkouts are
  deleted; dotfiles goes under `harness/machines/mac-main/`, linked and
  audited by `harnessctl`; the disk state moves; both repositories'
  records are deleted, not moved).
- 2026-11-14, answering who deletes the repositories (a the main session,
  after asking the owner once; b the owner by hand), whether
  `scripts/check.py` runs the converter's `npm test`, what becomes of
  `bootstrap.sh`'s other duties (a it stays without its link step, b
  `harnessctl` takes them, c it is dropped), whether
  `wezterm/wezterm.lua.bak-20260805` moves (a dropped, b moved), and,
  told that xlsx-jsf's 9 TODO rows include unstarted P1 work such as the
  answer-rate measurement, whether they go too (a deleted, b the P1 rows
  re-recorded): 「1a 2入れない 3a 4a 5a」
  (the main session deletes after asking once; check.py does not run it;
  `bootstrap.sh` stays without its link step; the backup is dropped; the
  9 rows are deleted).
- 2026-11-14, on harnessctl linking dotfiles and choosing a machine
  profile for it: 「なんだこれだるくね？あと依存が強すぎるんだけど。　そもそも必要なのこれって？」
- 2026-11-14: 「あー。新しいmac、ってよりこのagentharnessってwezterm前提、みたいな感じない？だからもし他人が使うってなったら,そもそもweztermやherdr導入までまとめてやってもらう、みたいなのが必要なのだと思うんだよね。てことはこのsetupまでまとめて移行する必要があると思うんだよ」
- 2026-11-14, told that agent-harness's code needs herdr but not WezTerm,
  and offered (a) the tools agent-harness needs come into its setup and
  the owner's own configuration goes back to plain files with the
  repository deleted, (b) a plus the owner's WezTerm and herdr setup as an
  optional recommended environment, (c) all of dotfiles as everyone's
  setup: 「a」. This replaces the earlier answers 4a and 3a about where
  dotfiles goes, who links it and what becomes of `bootstrap.sh`.
- 2026-11-14, asked whether dotfiles' Brewfile, the list of the owner's
  own tools, is discarded or kept as a plain file at
  `~/.config/homebrew/Brewfile`: 「a」 (discarded; the installed tools stay).
- 2026-11-15, told that a build's `node_modules/` inside the skill
  carries a second `SKILL.md`, and asked whether the converter goes under
  `harness/` instead: 「、skills/xlsx-router/converter/ ???ここに入れるのって本来間違っていないかい？ 本来ただのskillなのでskillrepo内に入って当然だろうに.なんでだい？」
  Then, offered a setup command that builds outside the skill and leaves
  only the built bundle and the runtime packages in it, or committing the
  built bundle alone: 「setupコマンド１つ追加してreadmeとかに書いておくだけじゃ不十分なの？」
  「そもそもなんでおいておく必要があるんだい?」
  「あんまり弄らない方が良いか. skill配下においておけばなんでもいいや」
  (the converter stays under the skill, with as little change to it as
  possible: its source and build configuration move unchanged, and one
  setup command builds it).

### Now

- `~/harness/xlsx-jsf` (origin github.com/yomi202703/xlsx-jsf, private;
  upstream github.com/borgar/xlsx-convert) is a fork of
  `@borgar/xlsx-convert` 5.6.2 (MIT). It is not a skill: it is the converter
  that the `xlsx-router` skill in agent-harness runs.
  `skills/xlsx-router/scripts/xlsx_artifact.sh` reads
  `REPO=${XLSX_JSF_HOME:-$HOME/harness/xlsx-jsf}`, refuses when that
  directory is missing, rebuilds `dist/cli.mjs` with `npm run build` when it
  is missing or older than a `src/*.ts`, and runs
  `node dist/cli.mjs artifact`. No other code on this machine reads the
  checkout.
  - 611 tracked files: `src/` 341, `tests/` 220 (6.1 MB, including
    fixtures inherited from upstream whose `workbook.xml` carries upstream
    authors' home directories, allowed by its `.leak-allowhome`), `_dev/`
    23. `dist/` is not tracked; `dist/cli.mjs` is 265 KB and imports six
    runtime packages (`@borgar/fx`, `@borgar/simple-xml`, `@borgar/zip`,
    `@jsfkit/utils`, `numfmt`, and Node built-ins).
  - 340 commits; 59 since the upstream merge base f0d9d5e (2026-07-17) are
    the owner's, changing 55 files under `src/` (+8309 −376). Upstream has
    moved on since (0aab395, 2026-11-05).
  - The local `master` is 7 commits ahead of `origin/master` (ee0284c to
    ddc3e98); last commit ddc3e98 on 2026-10-07.
  - Its `docs/` holds only its ledgers (decisions, `TODO.jsonl`, one
    failure); the API reference generated by `npm run docs` is `API.md`
    at its root, moved out of `docs/` on 2026-10-07 (05eb1c1), and its
    `README.md` links `./API.md`.
  - Its own ledgers: `docs/decisions/units/` 5 units, `docs/TODO.jsonl`
    9 rows, `_dev/plan/` 3 files, `_dev/measure/` 4 files.
- `~/dotfiles` (origin github.com/yomi202703/dotfiles, private) is the
  host configuration of this Mac: Brewfile, `bootstrap.sh`, aerospace,
  herdr, nvim, shell, sketchybar, `starship.toml`, wezterm.
  - Live links into it: `~/.config/wezterm`, `~/.config/nvim`,
    `~/.config/herdr/config.toml`, `~/.config/sketchybar`,
    `~/.config/starship.toml`, `~/.aerospace.toml`; `~/.zshrc` line 32
    sources `~/dotfiles/shell/tools.zsh`;
    `aerospace/aerospace.toml`, `sketchybar/sketchybarrc` and
    `sketchybar/plugins/aerospace.sh` run
    `$HOME/dotfiles/aerospace/switcher.py`.
  - `bootstrap.sh` installs Homebrew, runs `brew bundle` on the Brewfile,
    installs uv and global npm tools, makes the six links, and appends a
    line sourcing `$DOTFILES/shell/tools.zsh` to `~/.zshrc` once.
  - The working tree is not its last commit (26f7223, 2026-09-20): six
    tracked files are modified, and `aerospace/` (4 files),
    `sketchybar/` (`sketchybarrc` and 8 plugins),
    `wezterm/wezterm.lua.bak-20260805` and 30 files under
    `docs/decisions/` are untracked, though the live links point at them.
  - Its records: `README.md`, `AGENTS.md`, `CLAUDE.md`, `docs/STATUS.md`,
    `docs/TODO.md`, `docs/ade.md`, `docs/decisions/`.
  - `setup_repo.py --all` does not visit it (its search roots are
    `~/Projects` and `~/harness`).
  - Its Brewfile lists 36 packages and 2 taps, most of them the owner's own tools
    (cbonsai, nyancat, R, RStudio, quarto, ...).
- What agent-harness's own code runs (scripts, `harness/`, `skills/`):
  `herdr` (46 files; the farm and the Supervisor), `claude`, `codex`,
  `git`, `python3`, `gh` (`harness/farm/integrate.py`), `opencode`
  (`skills/opencode-ops`, `skills/explainer`), `pdftoppm` from poppler
  (`skills/explainer`, `xlsx_visual.py`), `drawio`
  (`skills/explainer/scripts/drawio_figs.py`), `docker`
  (`skills/explainer/scripts/workspace.py`, running
  `structurizr/structurizr`), `vulture`, `deadcode` and `ruff` from
  `~/.local/bin` and `knip` from `/opt/homebrew/bin` (fixed paths in
  `skills/deadcode/scripts/deadcode.py`), `/Applications/ChatGPT.app`
  (`skills/chatgpt-app`; both skills are enabled in `registry.toml`), and,
  once the converter moves, `node` and `npm`. Its Python imports three packages outside the standard library:
  PyYAML (`scripts/skillctl.py`; `harnessctl install` refuses skill
  validation without it), pytest (`scripts/check.py`) and openpyxl
  (`skills/xlsx-router/scripts`). Homebrew's Python is externally managed
  (PEP 668) and Homebrew has no formula for PyYAML; on this machine
  PyYAML is in the user site of Homebrew's `python3`. WezTerm appears only as an environment-variable prefix
  in `harness/verify/receipt_run.py`, AeroSpace only in window handling
  comments of `skills/chatgpt-app`; sketchybar, starship and nvim not at
  all. dotfiles' `herdr/config.toml` sets only onboarding, panel sort,
  sound and theme. On this machine `claude` and `gh` are in `~/.local/bin`,
  the rest from Homebrew (`codex` and `drawio` as casks, `docker` as a
  formula with `colima` running its engine, started by hand rather than as
  a service); `vulture`, `deadcode` and `ruff` are uv tools in
  `~/.local/bin` and `knip` a global npm package, both put there by
  dotfiles' `bootstrap.sh`; ChatGPT.app is not from Homebrew; LibreOffice is in
  `/Applications/LibreOffice.app` but `soffice` is not on `PATH`;
  `xlsx_visual.py` (`SOFFICE_CANDIDATES`) and
  `skills/explainer/scripts/build_docs.py` both fall back to
  `/Applications/LibreOffice.app/Contents/MacOS/soffice`.
- `harnessctl probe --check-binaries` checks only `claude` and `codex`.
  README's "For another PC" goes from cloning to `doctor --source-only`,
  the dry-run and install, with no tool step.
  README's `## Terminal` says the owner's terminal is WezTerm plus herdr
  and that the harness configures nothing for it; the fresh-machine
  setup in `harness/global/reference/HARNESS.md` starts at cloning
  agent-harness and installs no tool.
- agent-harness's root `NOTICE` names the one outside material it carries
  (from Impeccable) and says everything else is the owner's own work.
- agent-harness (github.com/yomi202703/agent-harness, private) is the one
  installer of this machine's agent layer: `scripts/harnessctl.py install`
  links declared surfaces into `~/.claude` and `~/.agents` and its `audit`
  reports each one (`ok-link`, `drift`, ...). Per-machine values live in
  `harness/machines/<name>.toml` (`default.toml`, `mac-main.toml`, both
  nearly empty). It holds no JavaScript package today. `scripts/check.py`
  runs pytest on each `skills/<name>/scripts/tests`, and
  `scripts/check_test_evidence.py` reads `test_*.py` under `tests`,
  `skills/*/tests`, `skills/*/scripts/tests` and three `harness/`
  directories. Its leak check
  reads `.leak-allowhome` and `.leak-dataok` at the repository root only.
- `gh` on this machine is logged in to github.com as yomi202703 with the
  `delete_repo` scope among its token scopes, which `gh repo delete`
  requires.
- `scripts/skillctl.py validate` refuses a skill whose source holds any
  `SKILL.md` but its own (`rglob`, tracked or not); `scripts/check.py`
  runs `skillctl.py validate --all`, and `harnessctl install` validates
  before it links a skill's whole source directory into each target (or
  copies it, in copy mode). xlsx-jsf's `node_modules/` holds
  `get-tsconfig/skills/get-tsconfig/SKILL.md`, a devDependency of its
  build (tsdown, rolldown-plugin-dts, get-tsconfig 5.0.0-beta.5). The
  packages `npm ls --omit=dev` lists, which the built `dist/cli.mjs`
  imports, hold no `SKILL.md` and take 3.7 MB.
- `docs/specs/setup-command.md` and `docs/specs/plan-retire.md` name
  `~/harness/xlsx-jsf` among the repositories they set up or move
  `_dev/plan/` in; both rows are done.

### Finished behaviour

1. **The converter is part of the `xlsx-router` skill.**
   `skills/xlsx-router/converter/` holds every file xlsx-jsf tracks except
   its records and the parts only its own repository used: not
   `AGENTS.md`, `CLAUDE.md`, `docs/`, `_dev/`, `.github/` (workflows a
   subdirectory cannot run), `.leak-allowhome` or `.leak-dataok`. It holds
   `LICENSE` unchanged (the MIT notice the fork must keep), `README.md`,
   `API.md`,
   `package.json`, `package-lock.json`, the build and lint configuration,
   `src/`, `tests/` and `scripts/`. The files arrive as one plain commit;
   no xlsx-jsf history is imported. The root `NOTICE` names
   `skills/xlsx-router/converter/` as modified from `@borgar/xlsx-convert`
   (https://github.com/borgar/xlsx-convert, at f0d9d5e, MIT License, its
   `LICENSE` kept beside it), so its statement that everything else is the
   owner's own work stays true.
2. **agent-harness carries what the converter needs to pass its checks.**
   The converter's own `.gitignore`, moved with it, keeps its
   `node_modules/` and `dist/` untracked. The
   upstream authors' home directories listed in xlsx-jsf's
   `.leak-allowhome` are in agent-harness's root `.leak-allowhome`, and
   each `.leak-dataok` line is in agent-harness's root `.leak-dataok` with
   its path under `skills/xlsx-router/converter/`, so the leak check passes
   on the fixtures as it did in xlsx-jsf.
3. **One setup command builds the converter, outside the skill.**
   `skills/xlsx-router/scripts/setup_converter.sh` copies
   `skills/xlsx-router/converter/` to a temporary directory outside the
   tree and, there, runs `npm ci`, `npm run build` and
   `npm prune --omit=dev`. Only when all three succeed does it replace
   `skills/xlsx-router/converter/dist/` and
   `skills/xlsx-router/converter/node_modules/` with the temporary
   directory's; it then removes the temporary directory. Afterwards the
   skill holds, untracked, only the bundle and the runtime packages, so
   `skillctl.py validate` still passes; when any of the three fails it
   exits nonzero and the skill's `dist/` and `node_modules/` are as they
   were. It is what to run again after the converter's source changes.
   With `--test` it also runs `npm test` in the temporary directory after
   the build, and a failing test counts as a failure of the three; the
   converter's tests run this way, never with the build tools installed
   inside the skill.
4. **`xlsx_artifact.sh` runs the converter in the skill.** Its checkout is
   `skills/xlsx-router/converter/`; `XLSX_JSF_HOME` is no longer read, and
   the help and `script_ownership.json` say so. It no longer builds: when
   `dist/cli.mjs` is missing or older than a `src/*.ts`, it refuses with a
   NEXT line naming `setup_converter.sh`.
5. **agent-harness's setup installs and checks the tools it runs.**
   `harness/config/Brewfile` lists the Homebrew packages for the commands
   its code runs: the formulae `herdr`, `gh`, `node`, `opencode`,
   `poppler`, `python`, `uv`, `docker` and `colima`, and the casks `codex`,
   `drawio` and `libreoffice`. The fresh-machine setup in
   `harness/global/reference/HARNESS.md` runs, in this order,
   `brew bundle --file=harness/config/Brewfile`,
   `python3 -m pip install --user --break-system-packages PyYAML pytest openpyxl`
   (the user site, where this machine has PyYAML),
   `uv tool install` of `vulture`, `deadcode` and `ruff`,
   `npm install -g knip`, `colima start` and
   `skills/xlsx-router/scripts/setup_converter.sh`, before
   `harnessctl probe --check-binaries`; it states that Homebrew
   (https://brew.sh/), `claude` and ChatGPT.app come from their own
   installers. README's "For another PC" runs those same tool steps,
   pointing at HARNESS.md, before `doctor --source-only`.
   `probe --check-binaries` reports each of `herdr`, `claude`, `codex`,
   `git`, `gh`, `node`, `npm`, `opencode`, `pdftoppm`, `drawio`, `docker`
   and `python3` that is not on `PATH`; each of `~/.local/bin/vulture`,
   `~/.local/bin/deadcode`, `~/.local/bin/ruff` and
   `/opt/homebrew/bin/knip` that does not exist, the fixed paths
   `deadcode.py` runs; `/Applications/ChatGPT.app` when it does not exist,
   the fixed path `skills/chatgpt-app` opens; and `soffice` when it is neither on `PATH` nor at
   `/Applications/LibreOffice.app/Contents/MacOS/soffice`, the two places
   that code looks. README's `## Terminal` says
   agent-harness needs herdr, which its setup installs, and that the
   terminal around it is the user's choice.
6. **The owner's configuration is plain files outside any repository.**
   `~/.config/wezterm`, `~/.config/nvim`, `~/.config/herdr/config.toml`,
   `~/.config/sketchybar`, `~/.config/starship.toml` and `~/.aerospace.toml`
   are the files themselves, with the content `~/dotfiles` holds on disk
   now (uncommitted changes and untracked files included), not links.
   `aerospace/cmd-enter.sh`, `switcher.py` and `test_switcher.py` are in
   `~/.config/aerospace/`, and `shell/tools.zsh` and `ai-cmd.zsh` in
   `~/.config/zsh/`; every `$HOME/dotfiles/` path in those files and line
   32 of `~/.zshrc` name these places. dotfiles' Brewfile, `bootstrap.sh`,
   records (`README.md`, `AGENTS.md`, `CLAUDE.md`, `docs/`),
   `aerospace/__pycache__/` and `wezterm/wezterm.lua.bak-20260805` are not
   kept anywhere. The main session does this on this machine; nothing in
   agent-harness's tree holds or reads these files.
7. **Both repositories are gone, after the move works.** Once agent-harness's
   main holds items 1 to 5, item 6 is in place, and, after
   `setup_converter.sh` has run in the main checkout, `xlsx_artifact.sh`
   converts a workbook with the converter inside agent-harness, the main
   session asks the owner once and, on the owner's yes, deletes
   github.com/yomi202703/xlsx-jsf, github.com/yomi202703/dotfiles,
   `~/harness/xlsx-jsf` and `~/dotfiles`, and reports what it deleted.
   Their commits, including xlsx-jsf's 7 unpushed ones, and their records,
   including xlsx-jsf's 9 TODO rows, go with them.

## Non-goals

- `scripts/check.py` does not run the converter's own tests
  (`npm test`); they are kept and run by hand, through
  `setup_converter.sh --test`, when the converter changes.
  `skills/xlsx-router/converter/tests` is not a directory check.py or
  `check_test_evidence.py` reads.
- agent-harness installs no terminal, window manager, bar, editor or
  prompt, and holds none of the owner's configuration for them.
