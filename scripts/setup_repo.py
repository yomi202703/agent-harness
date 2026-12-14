#!/usr/bin/env python3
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
from one_line_parser import OneLineParser

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent

HOSTINGS = ("local", "github", "bitbucket")
ADDED_REMOTE = {"github": "origin", "bitbucket": "bitbucket"}

CONTRIBUTING = """# Contributing

1. Work on a branch through a PR.
2. One PR carries one piece of work.
3. The person who used AI is responsible for the change and reviews it themselves.
4. No secrets and no real data are committed.
"""
FOURTH_RULE = "4. No secrets and no real data are committed.\n"
OLD_CHECK_RULE = ("5. `.agent-harness-check` is the one entry point of the checks that judge this "
                  "repository's lanes: a new check is added to that command, not run by a route of its own.\n")
CHECK_RULE = ("5. `.agent-harness-check` is the one entry point of the checks that judge this "
              "repository's lanes, and a new check is added to that command, not run by a route of its own; "
              "the one check added to it from outside the repository is the comment gate, which agent-harness "
              "runs after that command in every repository.\n")
DECISION_PREFIX = "d-ah-"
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


MAIN_TOOLS = f"$HOME/{home().HOME_CHECKOUT}"
CHECK_LINE = ("export PYTHONUTF8=1 PYTHONDONTWRITEBYTECODE=1; "
              f'python="$(python3 "{MAIN_TOOLS}/harness/agent_host/environment.py")" && '
              '"$python" -m ruff check --isolated '
              "--select F821,F822,F823,F632,F701,F702,F704,F706,F707 --extend-exclude _dev . && "
              f'python3 "{MAIN_TOOLS}/scripts/check_test_evidence.py" --root . && '
              "python3 -m pytest -q -p no:cacheprovider -rfEs tests || [ $? -eq 5 ]\n")


def integrate():
    return _load("integrate", TOOLS / "harness/farm/integrate.py")


def run(root: Path, *args: str) -> str:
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
    if not (any((root / name).is_dir() for name in ("src", "scripts", "source"))
            or any(p.is_dir() and (p / "__init__.py").is_file()
                   for p in root.iterdir())):
        entries += ("source/",)
    return entries


def setup(root: Path) -> tuple[str, ...]:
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
    plan = root / PLAN
    if not plan.is_dir() or plan.is_symlink():
        return
    archive = root / ARCHIVED_PLAN
    archive.mkdir(parents=True, exist_ok=True)
    for entry in sorted(plan.iterdir()):
        if not os.path.lexists(archive / entry.name):
            entry.rename(archive / entry.name)
    if not any(plan.iterdir()):
        plan.rmdir()


def shape_violations(root: Path) -> tuple[str, ...]:
    result = check_root(root)
    if result.errors:
        for error in result.errors:
            print(f"repo-shape: {error}", file=sys.stderr, flush=True)
        raise ValueError(f"{root}: the shape check could not run")
    return result.violations



def service_remote(root: Path, service: str) -> str | None:
    import repo_policy
    for name in run(root, "remote").split():
        url = git(root, "remote", "get-url", name).stdout.strip()
        if repo_policy.repository_url(service, url):
            return name
    return None


def create_github(root: Path) -> str:
    done = subprocess.run(["gh", "repo", "create", root.name, "--private", "--add-readme"],
                          cwd=root, capture_output=True, text=True)
    if done.returncode != 0:
        raise ValueError(f"{root}: gh repo create {root.name}: {(done.stderr or done.stdout).strip()}")
    url = done.stdout.strip().splitlines()[-1].strip()
    return url if url.endswith(".git") else url + ".git"


def first_bitbucket_commit(root: Path, repository: str) -> None:
    host = integrate().Bitbucket(root, dict(repository=repository, main_branch="main"))
    host.request("POST", "src", form={"README.md": f"# {root.name}\n", "branch": "main",
                                      "message": "Initial commit"})


def landing_remote(root: Path, service: str, bitbucket: str | None) -> tuple[str, bool]:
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



def ignored(root: Path, path: str) -> bool:
    return git(root, "check-ignore", "-q", "--no-index", path).returncode == 0


def farm_ignores(root: Path) -> None:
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
    drawn = drawn_tracked(entries)
    for path in with_parents(drawn):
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
        if OLD_CHECK_RULE in text:
            text = text.replace(OLD_CHECK_RULE, CHECK_RULE, 1)
        elif FOURTH_RULE in text:
            text = text.replace(FOURTH_RULE, FOURTH_RULE + CHECK_RULE, 1)
        else:
            text += ("" if text.endswith("\n") else "\n") + CHECK_RULE
        contributing.write_text(text, encoding="utf-8")


def first_decision(root: Path, config: dict) -> None:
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
    path = CLAUDE_JSON.expanduser()
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    data.setdefault("projects", {}).setdefault(str(root), {})["hasTrustDialogAccepted"] = True
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, prefix=".claude.json.",
                                     delete=False) as output:
        json.dump(data, output, indent=2, ensure_ascii=False)
        output.write("\n")
    os.replace(output.name, path)



def setup_files(root: Path) -> list[str]:
    import repo_policy
    import todo_v3
    candidates = [entry for entry in shape_entries(root) if not entry.endswith("/")]
    candidates += ["CLAUDE.md", repo_policy.CONFIG, todo_v3.CHECK_FILE]
    base = "HEAD" if has_commit(root) else empty_tree(root)
    units = root / "docs/decisions/units"
    if units.is_dir() and not run(root, "ls-tree", "-r", "--name-only", base, "--", "docs/decisions/units/"):
        candidates += [f"docs/decisions/units/{p.name}" for p in sorted(units.iterdir()) if p.is_file()]
    for tracked in run(root, "ls-tree", "-r", "--name-only", base, "--", PLAN + "/").splitlines():
        moved = ARCHIVED_PLAN + tracked.removeprefix(PLAN)
        if not os.path.lexists(root / tracked) and os.path.lexists(root / moved):
            candidates += [tracked, moved]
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
    land_records = _load("land_records", HERE / "land_records.py")
    main = config["main_branch"]
    local = config["service"] == "local"
    title = f"Set up {root.name} for the farm"
    if local and not has_commit(root):
        files = setup_files(root)
        run(root, "add", "-A", "--", *files)
        run(root, "commit", "-q", "-m", title, "--", *files)
        return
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
    for name in run(root, "remote").split():
        run(root, "config", "--replace-all", f"remote.{name}.pushurl", PUSH_ONLY)


def finish(root: Path, config: dict) -> None:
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
    remote, added = landing_remote(root, service, bitbucket)
    if service == "bitbucket":
        import repo_policy
        repository_name = repo_policy.repository_url(service, run(root, "remote", "get-url", remote))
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
    shape_violations(root)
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
    parser = OneLineParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--hosting", choices=HOSTINGS, required=True)
    parser.add_argument("--bitbucket", metavar="WORKSPACE/REPO_SLUG")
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
    os.environ.pop("AGENT_HARNESS_GIT_GUARD", None)
    raise SystemExit(main())
