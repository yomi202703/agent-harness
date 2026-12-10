#!/usr/bin/env python3
"""Make a new repository, or one set up only in part, ready (docs/specs/setup.md).

  scripts/setup_repo.py --root PATH --hosting local|github|bitbucket
                        [--bitbucket WORKSPACE/REPO_SLUG]

`--hosting` is how the repository is kept: local git only, GitHub or
Bitbucket. Every form gives the root the global shape and prints the
violations check_repo_shape.py finds once the run is done.

The shape: the required paths and common ignore block come from
check_repo_shape.py. An empty directory is initialized as a git repository;
existing files are kept. The records start in the one-file-per-record form:
setup creates the empty `docs/rows/`, `docs/lanes/opened/` and
`docs/failures/records/`, and writes no `docs/TODO.jsonl` or
`contracts/lanes.jsonl` (docs/specs/new-repo-shape.md item 2). Credential
files have the empty `.secrets/`, which the common block ignores.
EVIDENCE.jsonl binds to HEAD, or Git's empty tree in an unborn repository.
Git resolves that tree in every clone without an object or ref being written,
and it grandfathers no tests. Empty directories stay on disk and no placeholder
file is added. The one file setup writes under `data/` is `data/README.md`, with
its one line, when it is absent (docs/specs/received-by-date.md item 5); it never
rewrites an existing one, leaves an existing `data/raw/` as it is, and writes no
other file there. The check at the end reports what is not as the layout draws.
Every entry of a retired `_dev/plan/` moves, with its whole subtree, to the same name under `_dev/archive/plan/`, and the emptied
`_dev/plan/` is removed (docs/specs/plan-retire.md). A new AGENTS.md holds only
its title line, and CLAUDE.md is created as a symlink to it in the same run;
TEAM.md starts as the empty name and role table, and CONTRIBUTING.md holds the
four team rules (docs/specs/team-repo.md).

`--hosting local` configures a repository with no Git remote. Setup creates
the first commit on `main` in an unborn repository. Where main already has
commits, setup lands its files through a local PR.

All three settings prepare and register the repository for the farm:

1. For GitHub and Bitbucket, an existing remote on the chosen service is used. A GitHub
   repository with no commit and no GitHub remote gets a new private GitHub
   repository named after the root's directory, with the initial commit GitHub
   makes on its main, as the remote `origin`. A Bitbucket one gets the
   repository `--bitbucket` names as the remote `bitbucket`
   (`git@ssh.bitbucket.org:WORKSPACE/REPO_SLUG.git`); when that repository is
   empty, with no branch, Bitbucket's API makes its first commit on `main`,
   holding a `README.md` titled with the root's directory name. A repository with no
   commit then starts local main from the remote's main, before the shape.
2. `.agent-harness.json` records the chosen service. Local Git uses `main`
   and `landing_mode` `pr`. Hosted settings come from the remote's URL and `refs/remotes/NAME/HEAD`
   (set from the remote for a remote the run added): `service` from the URL's
   host (`github.com` or `ssh.bitbucket.org`), `repository` from its path,
   `remote` NAME, `main_branch`, and `landing_mode` `pr`.
3. `.gitignore` ignores each farm runtime path (FARM_IGNORED of
   harness/farm/home.py) git does not already ignore, and stops ignoring
   `.agent-harness.json` and `.agent-harness-check` at the root. Then each
   drawn tracked entry git ignores, as under an allow-list `.gitignore`, is
   re-included (docs/specs/allowlist-setup.md items 1 and 2). Those entries are
   the drawn ones, CLAUDE.md among them, less those git is to ignore
   (`.env`, `.secrets/`, `data/` and everything under it, `outputs/`,
   `_dev/explore/`), `_dev/` and `_dev/archive/`. They are taken in their drawn
   order, each after the directories on its path that are not entries
   themselves, and for each one whose own path git still ignores, `!/PATH` is
   appended, with a trailing slash for a directory; no line holds a wildcard.
   What then lets git see a setup file lands it with the others. When an
   entry's own path is still ignored, as a `.gitignore` in a subdirectory can
   keep it, setup is refused before anything is committed, naming each such
   entry with the source, line and pattern that ignore it.
4. `.agent-harness-check`, when the root has none, runs the tests with pytest
   and counts pytest's "no tests collected" (exit 5) as success;
   CONTRIBUTING.md gains a fifth rule naming it the one entry point of the
   checks.
5. The first decision unit, under `d-ah-`, stating how the repository is kept,
   when `docs/decisions/units/` holds none.
6. `hasTrustDialogAccepted` in `~/.claude.json` under `projects[<root>]`.
7. The setup files (the shape files, `.gitignore`, `.agent-harness.json`,
   `.agent-harness-check`, CONTRIBUTING.md, the first decision unit, and a
   `_dev/plan/` file main tracks that moved to `_dev/archive/plan/`) whose
   working-tree content main does not hold, git-ignored ones never, are
   committed and landed by setup. An unborn local repository gets its initial
   commit. An existing repository gets a PR merged through its configured
   route. For hosted PRs, local main then fast-forwards to the remote's main.
8. From main, hosted setup confirms initial publication. Every remote the
   repository has gets `remote.<name>.pushurl` set to
   `/dev/null/push-only-through-the-pr-scripts`, replacing any earlier
   `pushurl`, so a plain `git push` fails; the scripts that push clear it for
   their one command (docs/specs/git-hooks.md item 4). All settings register
   the main checkout with the farm. No git hook is installed.

Once the shape files are written, setup confirms that the shape check can run
and prints nothing of what it finds; it is refused when the check cannot. After
the landing and the registration it checks the shape again on local main's
working tree, and prints the violations that check finds
(docs/specs/allowlist-setup.md item 4). With none, the last line on stdout says
the repository is ready for the farm; with any, it says instead that the
repository is set up and registered and that the shape keeps the violations
printed above (item 5).

Exit 2 when setup is refused, else 1 when the shape keeps a violation, else 0.
"""
from __future__ import annotations

from datetime import datetime
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from check_repo_shape import (ARCHIVED_PLAN, COMMON_IGNORE, DATA_README, DATA_README_LINE, PLAN,
                               REQUIRED, TEAM_HEADER, check_root, drawn_tracked, git, ignore_rule)
from check_test_evidence import empty_tree
sys.path.append(str(Path(__file__).resolve().parent))
from one_line_parser import OneLineParser  # noqa: E402

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent

HOSTINGS = ("local", "github", "bitbucket")
# The remote a run adds for each service (claude-account-router's GitHub remote is `origin`).
ADDED_REMOTE = {"github": "origin", "bitbucket": "bitbucket"}

CONTRIBUTING = """# Contributing

1. Work on a branch through a PR.
2. One PR carries one piece of work.
3. The person who used AI is responsible for the change and reviews it themselves.
4. No secrets and no real data are committed.
"""
FOURTH_RULE = "4. No secrets and no real data are committed.\n"
CHECK_RULE = ("5. `.agent-harness-check` is the one entry point of the checks that judge this "
              "repository's lanes: a new check is added to that command, not run by a route of its own.\n")
# Pytest exits 5 when it collects no test, so a repository with no test yet passes.
CHECK_LINE = ("export PYTHONUTF8=1 PYTHONDONTWRITEBYTECODE=1; "
              "python3 -m pytest -q -p no:cacheprovider -rs tests || [ $? -eq 5 ]\n")
DECISION_PREFIX = "d-ah-"
# Created with the drawn entries though the shape does not require it: the
# form every failure record is written in (docs/specs/new-repo-shape.md item 2).
RECORD_FORM_DIRS = ("docs/failures/records/",)
CLAUDE_JSON = Path("~/.claude.json")


def _load(name: str, path: Path):
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


def home():
    return _load("farm_home", TOOLS / "harness/farm/home.py")


def integrate():
    return _load("integrate", TOOLS / "harness/farm/integrate.py")


def run(root: Path, *args: str) -> str:
    """A git command that must succeed; its stdout."""
    done = git(root, *args)
    if done.returncode != 0:
        raise ValueError(f"{root}: git {' '.join(args)}: {(done.stderr or done.stdout).strip()}")
    return done.stdout.strip()


def has_commit(root: Path) -> bool:
    return git(root, "rev-parse", "--verify", "-q", "HEAD^{commit}").returncode == 0


def evidence_base(root: Path) -> str:
    head = git(root, "rev-parse", "--verify", "HEAD^{commit}")
    if head.returncode == 0:
        return head.stdout.strip()
    return empty_tree(root)


def repository(root: Path) -> None:
    """Make an empty directory a git repository; refuse anything but a repository's root."""
    top = git(root, "rev-parse", "--show-toplevel")
    if top.returncode != 0 and root.is_dir() and not any(root.iterdir()):
        initialized = git(root, "init")
        if initialized.returncode != 0:
            raise ValueError(f"{root}: git init: {initialized.stderr.strip()}")
        top = git(root, "rev-parse", "--show-toplevel")
    if top.returncode != 0 or Path(top.stdout.strip()).resolve() != root:
        raise ValueError(f"{root}: --root must name a git repository's root")


def shape_entries(root: Path) -> tuple[str, ...]:
    entries = ("README.md", *REQUIRED, *RECORD_FORM_DIRS)
    # Keep an existing source directory's name, including Python packages.
    if not (any((root / name).is_dir() for name in ("src", "scripts", "source"))
            or any(p.is_dir() and (p / "__init__.py").is_file()
                   for p in root.iterdir())):
        entries += ("source/",)
    return entries


def setup(root: Path) -> tuple[str, ...]:
    """Give the root the global shape. Return the entries drawn for it, as they
    were before this made a `source/`."""
    entries = shape_entries(root)
    for entry in entries:
        path = root / entry.rstrip("/")
        if path.is_symlink():
            raise ValueError(f"{path}: setup will not write through a symlink")
        if path.exists() and not (path.is_dir() if entry.endswith("/") else path.is_file()):
            raise ValueError(f"{path}: existing entry has the wrong kind")

    block = COMMON_IGNORE.read_bytes()
    ignore = root / ".gitignore"
    existing = ignore.read_bytes() if ignore.exists() else b""
    if not existing.startswith(block):
        ignore.write_bytes(block + existing)

    for entry in entries:
        path = root / entry.rstrip("/")
        if entry.endswith("/"):
            path.mkdir(parents=True, exist_ok=True)
        elif not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            if entry == "tests/EVIDENCE.jsonl":
                content = json.dumps({"base": evidence_base(root)}) + "\n"
            elif entry in ("README.md", "AGENTS.md"):
                content = f"# {root.name}\n"
            elif entry == "TEAM.md":
                content = f"{TEAM_HEADER}\n| --- | --- |\n"
            elif entry == "CONTRIBUTING.md":
                content = CONTRIBUTING
            elif entry == DATA_README:
                content = DATA_README_LINE + "\n"
            else:
                content = ""
            with path.open("x", encoding="utf-8") as output:
                output.write(content)
            if entry == "AGENTS.md":
                os.symlink("AGENTS.md", root / "CLAUDE.md")

    retire_plan(root)
    return entries


def retire_plan(root: Path) -> None:
    """Move each `_dev/plan/` entry to `_dev/archive/plan/` and drop the empty directory."""
    plan = root / PLAN
    if not plan.is_dir() or plan.is_symlink():
        return
    archive = root / ARCHIVED_PLAN
    archive.mkdir(parents=True, exist_ok=True)
    for entry in sorted(plan.iterdir()):
        # An archived entry is frozen and never overwritten; one that would
        # collide stays in `_dev/plan/`, which the shape check then reports.
        if not os.path.lexists(archive / entry.name):
            entry.rename(archive / entry.name)
    if not any(plan.iterdir()):
        plan.rmdir()


def shape_violations(root: Path) -> tuple[str, ...]:
    """What check_repo_shape.py finds; refuse when it cannot run."""
    result = check_root(root)
    if result.errors:
        for error in result.errors:
            print(f"repo-shape: {error}", file=sys.stderr, flush=True)
        raise ValueError(f"{root}: the shape check could not run")
    return result.violations


# ---- the remote -------------------------------------------------------------

def service_remote(root: Path, service: str) -> str | None:
    """The first remote whose URL names a repository on `service`."""
    import repo_policy
    for name in run(root, "remote").split():
        url = git(root, "remote", "get-url", name).stdout.strip()
        if repo_policy.repository_url(service, url):
            return name
    return None


def create_github(root: Path) -> str:
    """A new private GitHub repository named after the root, with GitHub's initial commit."""
    done = subprocess.run(["gh", "repo", "create", root.name, "--private", "--add-readme"],
                          cwd=root, capture_output=True, text=True)
    if done.returncode != 0:
        raise ValueError(f"{root}: gh repo create {root.name}: {(done.stderr or done.stdout).strip()}")
    url = done.stdout.strip().splitlines()[-1].strip()
    return url if url.endswith(".git") else url + ".git"


def first_bitbucket_commit(root: Path, repository: str) -> None:
    """Have Bitbucket make the first commit on `main` of an empty repository."""
    host = integrate().Bitbucket(root, dict(repository=repository, main_branch="main"))
    host.request("POST", "src", form={"README.md": f"# {root.name}\n", "branch": "main",
                                      "message": "Initial commit"})


def landing_remote(root: Path, service: str, bitbucket: str | None) -> tuple[str, bool]:
    """The remote on `service` the repository lands through, and whether this run added it."""
    found = service_remote(root, service)
    if found:
        return found, False
    if has_commit(root):
        raise ValueError(f"{root}: has commits and no {service} remote, and setup does not publish existing "
                         "history to a new remote")
    name = ADDED_REMOTE[service]
    if service == "github":
        url = create_github(root)
    else:
        if not bitbucket:
            raise ValueError(f"{root}: no Bitbucket remote, so name the existing repository "
                             "with --bitbucket WORKSPACE/REPO_SLUG")
        url = f"git@ssh.bitbucket.org:{bitbucket}.git"
    run(root, "remote", "add", name, url)
    return name, True


def landing_config(root: Path, remote: str) -> dict:
    """The `.agent-harness.json` setting for landing through `remote`'s PRs."""
    import repo_policy
    url = run(root, "remote", "get-url", remote)
    found = [(service, name) for service in repo_policy.SERVICES
             if (name := repo_policy.repository_url(service, url))]
    if not found:
        raise ValueError(f"{root}: {remote} ({url}) is neither github.com nor ssh.bitbucket.org")
    service, repository = found[0]
    head = git(root, "symbolic-ref", "--short", f"refs/remotes/{remote}/HEAD")
    if head.returncode != 0:
        raise ValueError(f"{root}: refs/remotes/{remote}/HEAD is not set "
                         f"(git remote set-head {remote} --auto)")
    config = dict(service=service, repository=repository, remote=remote,
                  main_branch=head.stdout.strip().removeprefix(f"{remote}/"), landing_mode="pr")
    repo_policy.parse_config(json.dumps(config))
    return config


def write_landing(root: Path, config: dict) -> None:
    import repo_policy
    path = root / repo_policy.CONFIG
    if path.is_symlink():
        raise ValueError(f"{path}: setup will not write through a symlink")
    path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")


# ---- the farm's files -------------------------------------------------------

def ignored(root: Path, path: str) -> bool:
    return git(root, "check-ignore", "-q", "--no-index", path).returncode == 0


def farm_ignores(root: Path) -> None:
    """Ignore the farm's runtime paths; stop ignoring the two farm files at the root."""
    import repo_policy
    import todo_v3
    lines = [line for line in home().FARM_IGNORED
             if not ignored(root, line.strip("/") + "/probe")]
    lines += [f"!/{name}" for name in (repo_policy.CONFIG, todo_v3.CHECK_FILE) if ignored(root, name)]
    if lines:
        append_ignores(root, lines)


def append_ignores(root: Path, lines: list[str]) -> None:
    ignore = root / ".gitignore"
    text = ignore.read_text(encoding="utf-8")
    if text and not text.endswith("\n"):
        text += "\n"
    ignore.write_text(text + "".join(f"{line}\n" for line in lines), encoding="utf-8")


def with_parents(drawn: tuple[str, ...]) -> list[str]:
    """`drawn` in order, each entry after the directories on its path that are
    not entries of it: git cannot re-include a path under an excluded directory."""
    taken: list[str] = []
    for entry in drawn:
        parts = entry.rstrip("/").split("/")
        for end in range(1, len(parts)):
            directory = "/".join(parts[:end]) + "/"
            if directory not in drawn and directory not in taken:
                taken.append(directory)
        taken.append(entry)
    return taken


def include_drawn(root: Path, entries: tuple[str, ...]) -> None:
    """Re-include each drawn tracked entry git ignores; refuse one that stays ignored."""
    drawn = drawn_tracked(entries)
    for path in with_parents(drawn):
        # One at a time: a directory's line changes the answer for what is under it.
        if ignored(root, path.rstrip("/")):
            append_ignores(root, [f"!/{path}"])
    kept = [f"{entry} ({ignore_rule(root, entry.rstrip('/'), '--no-index')})"
            for entry in drawn if ignored(root, entry.rstrip("/"))]
    if kept:
        raise ValueError(f"{root}: setup cannot stop git ignoring {', '.join(kept)}")


def check_file(root: Path) -> None:
    import todo_v3
    path = root / todo_v3.CHECK_FILE
    if not os.path.lexists(path):
        path.write_text(CHECK_LINE, encoding="utf-8")
    contributing = root / "CONTRIBUTING.md"
    text = contributing.read_text(encoding="utf-8")
    if CHECK_RULE not in text:
        if FOURTH_RULE in text:
            text = text.replace(FOURTH_RULE, FOURTH_RULE + CHECK_RULE, 1)
        else:
            text += ("" if text.endswith("\n") else "\n") + CHECK_RULE
        contributing.write_text(text, encoding="utf-8")


def first_decision(root: Path, config: dict) -> None:
    """Record how the repository is kept, when the ledger holds no unit yet."""
    import new_decision
    directory = root / "docs/decisions/units"
    if new_decision.infer_prefix(directory, "d") is not None:
        return
    services = {"local": "Local Git", "github": "GitHub", "bitbucket": "Bitbucket"}
    service = config["service"]
    others = [name for key, name in services.items() if key != service]
    choice = ("In local Git with no remote"
              if service == "local" else
              f"On {services[service]} as {config['repository']}, through the remote {config['remote']}")
    body = (f"- question: How is this repository kept?\n"
            f"- choice: {choice}. Lanes land by PR to {config['main_branch']} "
            f"(`.agent-harness.json`).\n"
            f"- rejected:\n" + "".join(f"  - {name}\n" for name in others) +
            f"- unknown-then: UNKNOWN: no further uncertainty was supplied with the owner's choice.\n"
            f"- retrigger: The owner changes how the repository is kept.\n"
            f"- confirmation: `cat .agent-harness.json`\n"
            f"- provenance: date={datetime.now():%Y-%m-%d}; actor=owner; model=UNKNOWN; "
            f"basis=setup_repo.py --hosting {config['service']}; note=the first decision unit\n")
    new_decision.allocate(directory, DECISION_PREFIX, body, "unit", datetime.now())


def trust(root: Path) -> None:
    """Set `hasTrustDialogAccepted` for the root in Claude Code's `~/.claude.json`."""
    path = CLAUDE_JSON.expanduser()
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    data.setdefault("projects", {}).setdefault(str(root), {})["hasTrustDialogAccepted"] = True
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, prefix=".claude.json.",
                                     delete=False) as output:
        json.dump(data, output, indent=2, ensure_ascii=False)
        output.write("\n")
    os.replace(output.name, path)


# ---- landing the setup files -------------------------------------------------

def setup_files(root: Path) -> list[str]:
    """The setup files whose working-tree content main does not hold."""
    import repo_policy
    import todo_v3
    candidates = [entry for entry in shape_entries(root) if not entry.endswith("/")]
    candidates += ["CLAUDE.md", repo_policy.CONFIG, todo_v3.CHECK_FILE]
    # The first decision unit, this run's or an earlier one's: any unit while
    # main holds none.
    base = "HEAD" if has_commit(root) else empty_tree(root)
    units = root / "docs/decisions/units"
    if units.is_dir() and not run(root, "ls-tree", "-r", "--name-only", base, "--", "docs/decisions/units/"):
        candidates += [f"docs/decisions/units/{p.name}" for p in sorted(units.iterdir()) if p.is_file()]
    for tracked in run(root, "ls-tree", "-r", "--name-only", base, "--", PLAN + "/").splitlines():
        moved = ARCHIVED_PLAN + tracked.removeprefix(PLAN)
        if not os.path.lexists(root / tracked) and os.path.lexists(root / moved):
            candidates += [tracked, moved]
    # Status leaves out what git ignores, `.env` among it, what HEAD holds as
    # it is, and a candidate that is neither on disk nor tracked.
    listing = git(root, "status", "--porcelain", "-z", "--no-renames", "--untracked-files=all",
                  "--", *dict.fromkeys(candidates))
    if listing.returncode != 0:
        raise ValueError(f"{root}: git status: {listing.stderr.strip()}")
    return [field[3:] for field in listing.stdout.split("\0") if len(field) > 3]


def pr_body(files: list[str], local: bool) -> str:
    listed = "\n".join(f"- `{path}`" for path in files)
    check = ("Git trial-merged the setup branch with local main." if local
             else "`repo_policy.publication_scan` ran the leak scan on what was pushed.")
    return ("## What\n\nThe setup files of `scripts/setup_repo.py` (docs/specs/setup.md item 3), "
            "opened and merged by setup itself:\n\n"
            f"{listed}\n\n"
            f"## Check\n\n{check}\n\n"
            "## Left out\n\nNothing is left out.\n")


def land_setup(root: Path, config: dict) -> None:
    """Commit and land the setup files through the configured route."""
    land_records = _load("land_records", HERE / "land_records.py")
    main = config["main_branch"]
    local = config["service"] == "local"
    title = f"Set up {root.name} for the farm"
    if local and not has_commit(root):
        files = setup_files(root)
        run(root, "add", "-A", "--", *files)
        run(root, "commit", "-q", "-m", title, "--", *files)
        return
    # The files are judged against main and the branch starts from it, so the
    # PR carries the setup files only (docs/specs/setup.md item 3).
    run(root, "switch", "-q", main)
    files = setup_files(root)
    if files:
        branch = f"setup/{datetime.now():%Y%m%d-%H%M%S}-{os.getpid()}"
        run(root, "switch", "-q", "-c", branch)
        run(root, "add", "-A", "--", *files)
        run(root, "commit", "-q", "-m", title, "--", *files)
        head = run(root, "rev-parse", "HEAD")
        if local:
            run(root, "switch", "-q", main)
        pr = land_records.merge_branch(root, config, branch, head, title, pr_body(files, local))
        print(f"repo-setup: PR #{pr['number']} merged: {pr['url']}", flush=True)
    if not local:
        run(root, "switch", "-q", main)
        remote = integrate().fetch_main(root, config)
        run(root, "merge", "--ff-only", "-q", remote)


PUSH_ONLY = "/dev/null/push-only-through-the-pr-scripts"


def refuse_plain_push(root: Path) -> None:
    """Make a plain `git push` fail through git's own configuration.

    Git reads the value as a local path, and nothing can exist under
    `/dev/null`. Every `pushurl` a remote already has is replaced.
    """
    for name in run(root, "remote").split():
        run(root, "config", "--replace-all", f"remote.{name}.pushurl", PUSH_ONLY)


def finish(root: Path, config: dict) -> None:
    """Confirm hosted publication, refuse a plain push, then register main."""
    if config["service"] != "local":
        action = ["confirm-publication", f"refs/heads/{config['main_branch']}"]
        done = subprocess.run([sys.executable, str(HERE / "repo_policy.py"), "--root", str(root), *action],
                              capture_output=True, text=True)
        if done.returncode != 0:
            raise ValueError(f"{root}: repo_policy.py {' '.join(action)}: "
                             f"{(done.stderr or done.stdout).strip()}")
    refuse_plain_push(root)
    farm = home()
    if not farm.registered(root, farm.home_checkout()):
        registry = farm.home_checkout() / farm.REPOSITORIES
        registry.parent.mkdir(parents=True, exist_ok=True)
        text = registry.read_text(encoding="utf-8") if registry.exists() else ""
        if text and not text.endswith("\n"):
            text += "\n"
        registry.write_text(text + f"{root}\n", encoding="utf-8")


def hosted_config(root: Path, service: str, bitbucket: str | None) -> dict:
    """Prepare the hosted main and derive its landing setting."""
    remote, added = landing_remote(root, service, bitbucket)
    if service == "bitbucket":
        import repo_policy
        repository_name = repo_policy.repository_url(service, run(root, "remote", "get-url", remote))
        # A repository handed over empty has no branch at all.
        if not run(root, "ls-remote", "--heads", remote):
            first_bitbucket_commit(root, repository_name)
    run(root, "fetch", "-q", "--no-tags", remote)
    if added and git(root, "symbolic-ref", "-q", f"refs/remotes/{remote}/HEAD").returncode != 0:
        run(root, "remote", "set-head", remote, "--auto")
    config = landing_config(root, remote)
    if not has_commit(root):
        run(root, "switch", "-q", "-c", config["main_branch"], f"{remote}/{config['main_branch']}")
    return config


def configure(root: Path, service: str, bitbucket: str | None) -> bool:
    """Set the root up for the farm. Print the shape violations that remain
    after the run and return whether there is any."""
    repository(root)
    if service == "local":
        if run(root, "remote"):
            raise ValueError(f"{root}: local hosting requires a repository with no Git remote")
        config = dict(service="local", main_branch="main", landing_mode="pr")
        if has_commit(root):
            run(root, "switch", "-q", "main")
        else:
            run(root, "symbolic-ref", "HEAD", "refs/heads/main")
    else:
        config = hosted_config(root, service, bitbucket)
    entries = setup(root)
    shape_violations(root)  # Only that the check can run, before anything lands.
    write_landing(root, config)
    farm_ignores(root)
    include_drawn(root, entries)
    check_file(root)
    first_decision(root, config)
    trust(root)
    land_setup(root, config)
    finish(root, config)
    violations = shape_violations(root)
    for violation in violations:
        print(violation, file=sys.stderr, flush=True)
    return bool(violations)


def main(argv: list[str] | None = None) -> int:
    parser = OneLineParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, required=True, help="the tree to set up")
    parser.add_argument("--hosting", choices=HOSTINGS, required=True,
                        help="how the repository is kept: local git only, GitHub or Bitbucket")
    parser.add_argument("--bitbucket", metavar="WORKSPACE/REPO_SLUG",
                        help="the existing Bitbucket repository, when the root has no Bitbucket remote")
    args = parser.parse_args(argv)
    root = args.root.expanduser().resolve()
    try:
        violated = configure(root, args.hosting, args.bitbucket)
        outcome = ("set up and registered; the shape keeps the violations printed above"
                   if violated else "ready for the farm")
        print(f"repo-setup: {args.root}: {outcome}", flush=True)
    except (OSError, ValueError, subprocess.CalledProcessError, SystemExit) as exc:
        if isinstance(exc, SystemExit) and not isinstance(exc.code, str):
            raise
        print(f"repo-setup: {exc}", file=sys.stderr, flush=True)
        return 2
    return 1 if violated else 0


if __name__ == "__main__":
    # Its git goes beyond what the git guard lists (docs/specs/main-guard.md item 4).
    os.environ.pop("AGENT_HARNESS_GIT_GUARD", None)
    raise SystemExit(main())
