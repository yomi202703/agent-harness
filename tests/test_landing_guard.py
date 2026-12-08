"""Guards for docs/specs/landing-guard.md: what a landing on main leaves behind
is checked after every follow, and the known ways a landing is left half done
are closed.

The hosting services are stand-ins: a bare repository in a temporary directory
is the remote, and the PR reads and listings are answered from what the test
writes, in place of the GitHub or Bitbucket API.
"""
import argparse
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
from urllib.parse import parse_qsl, urlsplit

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "harness/farm"))
from git_fixtures import reached_without_mark, unmarked  # noqa: E402

FOLLOW = ROOT / "harness/farm/follow.py"
LANE = "guard-1"
ROW = "t-ah-20261208-100000"
REPOSITORY = "example/repo"


def run(cwd, *argv, check=True):
    done = subprocess.run([str(a) for a in argv], cwd=cwd, capture_output=True, text=True, env=unmarked())
    if check:
        assert done.returncode == 0, done.stdout + done.stderr
    return done


def git(cwd, *args, check=True):
    return run(cwd, "git", *args, check=check).stdout.strip()


def write(root, path, content):
    target = Path(root) / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content if isinstance(content, str) else json.dumps(content) + "\n")
    return target


def commit(root, message="Fixture"):
    git(root, "add", "-A")
    git(root, "commit", "-qm", message)
    return git(root, "rev-parse", "HEAD")


def identity(root):
    git(root, "config", "user.name", "Guard Test")
    git(root, "config", "user.email", "guard@example.invalid")
    git(root, "config", "commit.gpgsign", "false")


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def load_integrate():
    """`integrate.py` as `land_records._integrate` and `narrow_path` reach it,
    so what a test changes on it is what they call; `_load` keeps one module
    per name, so a change to `row_material` reaches `follow_remote` too."""
    sys.modules.pop("integrate", None)
    integrate = load("integrate", ROOT / "harness/farm/integrate.py")
    loaded = {}
    original = integrate._load

    def cached(name):
        if name not in loaded:
            loaded[name] = original(name)
            if name == "row_material":
                inner = loaded[name]._load
                loaded[name]._load = lambda n: integrate if n == "integrate" else cached(n) if n in loaded else inner(n)
        return loaded[name]
    integrate._load = cached
    return integrate


@pytest.fixture
def env(monkeypatch, tmp_path):
    reached_without_mark(monkeypatch)  # follow.py, integrate.py and the Supervisor run without the mark.
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    monkeypatch.setenv("CLAUDE_CODE_TMPDIR", str(tmp_path / "claude-tmp"))
    monkeypatch.setenv("AGENT_SUPERVISOR_STATE_DIR", str(tmp_path / "supervisor"))
    return tmp_path


def hosted_repo(tmp_path, service="github"):
    """(main checkout, upstream checkout): both clones of a bare remote whose
    main holds the configuration of SERVICE."""
    remote = tmp_path / "remote.git"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(remote))
    upstream = tmp_path / "upstream"
    git(tmp_path, "init", "-q", "-b", "main", str(upstream))
    identity(upstream)
    write(upstream, ".agent-harness.json", dict(service=service, repository=REPOSITORY, remote="origin",
                                                main_branch="main"))
    write(upstream, ".gitignore", "/_dev/farm/\n/_dev/explore/\n")
    write(upstream, "docs/lanes/opened/.keep", "")
    commit(upstream, "Base")
    git(upstream, "remote", "add", "origin", str(remote))
    git(upstream, "push", "-q", "origin", "main")
    repo = tmp_path / "repo"
    git(tmp_path, "clone", "-q", str(remote), str(repo))
    identity(repo)
    return repo, upstream


def lane_records(root, lane=LANE, row=ROW, worktree=None, spec="docs/specs/guarded.md", closed=True):
    write(root, f"docs/lanes/opened/20261208-10000{len(lane) % 10}.json", dict(
        lane=lane, worktree=str(worktree or Path(root).parent / f"lane-{lane}"), contract=f"contracts/{lane}.toml",
        row_id=row, contract_sha256="0" * 64, base_commit="0" * 40, opened_at="2026-12-08T10:00:00Z"))
    if closed:
        write(root, "docs/lanes/closed/20261208-110000.json", dict(lane=lane, closed_at="2026-12-08T11:00:00Z"))
    write(root, "docs/rows/20261208-100000.json", dict(id=row, status="open", spec=spec, body="Guarded", p=2))
    write(root, spec, "# guarded\n")


def check(repo):
    return run(repo, sys.executable, FOLLOW, "check", "--repo", repo, check=False)


def followed(repo, integrate=None):
    integrate = integrate or load_integrate()
    integrate.record_followed(repo, git(repo, "rev-parse", "main"))


# ------------------------------------------------------------------ item 3


def test_check_names_each_case_by_one_line_and_exits_8_on_an_unreadable_remote(env):
    repo, upstream = hosted_repo(env)
    followed(repo)
    done = check(repo)
    assert (done.returncode, done.stdout) == (0, "")

    # Local main behind the selected main.
    write(upstream, "a.txt", "a\n")
    commit(upstream)
    git(upstream, "push", "-q", "origin", "main")
    done = check(repo)
    assert done.returncode == 1 and done.stdout.splitlines() == [
        f"finding: local main {git(repo, 'rev-parse', 'main')[:12]} is not the selected main "
        f"{git(upstream, 'rev-parse', 'main')[:12]}: it is behind it by 1"]
    git(repo, "pull", "-q", "--ff-only", "origin", "main")

    # The followed commit is not local main, then missing.
    done = check(repo)
    assert done.returncode == 1 and len(done.stdout.splitlines()) == 1
    assert "the followed commit" in done.stdout and "is not local main" in done.stdout
    (repo / "_dev/farm/controller/main-followed").unlink()
    done = check(repo)
    assert done.returncode == 1 and done.stdout.splitlines() == [
        "finding: the followed commit is missing: _dev/farm/controller/main-followed names no commit"]
    followed(repo)

    # A closed lane that still has its state file.
    lane_records(repo)
    commit(repo, "Close lane")
    git(repo, "push", "-q", "origin", "main")
    followed(repo)
    assert check(repo).returncode == 0
    state = write(repo, f"_dev/farm/controller/{LANE}.json", dict(state="landing"))
    done = check(repo)
    assert done.returncode == 1 and done.stdout.splitlines() == [
        f"finding: lane {LANE} is closed on local main and still has its state file {state.resolve()}"]
    state.unlink()

    # A leftover record of a row.
    record = write(repo, f"_dev/farm/controller/leftover/{ROW}.json", dict(row=ROW, kept=[], command="x"))
    done = check(repo)
    assert done.returncode == 1 and done.stdout.splitlines() == [
        f"finding: row {ROW} has a leftover record: {record.resolve()}"]
    record.unlink()

    # A branch on the remote whose commit the selected main holds.
    git(repo, "push", "-q", "origin", "main:refs/heads/records/one")
    done = check(repo)
    assert done.returncode == 1 and done.stdout.splitlines() == [
        "finding: 1 branches on origin other than main point at commits the selected main holds: records 1"]
    git(repo, "push", "-q", "origin", "--delete", "records/one")
    assert check(repo).returncode == 0

    git(repo, "remote", "set-url", "origin", str(env / "gone.git"))
    done = check(repo)
    assert (done.returncode, done.stdout) == (8, "")


# ------------------------------------------------------------------ item 5


def linked_investigation(repo):
    """An investigation `partner` linked with the Spec `guarded`'s investigation."""
    write(repo, "_dev/explore/links.json", dict(links=[dict(names=["guarded", "partner"], first=None)]))
    return write(repo, "_dev/explore/partner/status.json", dict(name="partner", messages=[]))


def quiet_material(integrate, monkeypatch, held=None):
    material = integrate._load("row_material")
    monkeypatch.setattr(material.Removal, "stop_lane", lambda *args: None)
    monkeypatch.setattr(material.Removal, "held", lambda self, path: held(path) if held else None)
    monkeypatch.setattr(material.Removal, "drop_supervisor_work", lambda *args: None)
    import investigation_links
    monkeypatch.setattr(investigation_links.states, "hand_over_watch", lambda *args: None)
    return material


def landed_items(repo):
    import records
    return [i for i in records.input_items(repo) if i.get("type") == "LANDED"]


def test_a_follow_whose_install_failed_is_done_again_in_full_without_doing_twice(env, monkeypatch):
    repo, upstream = hosted_repo(env)
    base = git(repo, "rev-parse", "main")
    integrate = load_integrate()
    integrate.record_followed(repo, base)
    quiet_material(integrate, monkeypatch)
    status = linked_investigation(repo)
    lane_records(upstream)
    merge = commit(upstream, "Land lane")
    git(upstream, "push", "-q", "origin", "main")
    installs = []

    def install(root, old):
        installs.append(old)
        return ["harnessctl install failed (exit 1): stand-in"] if len(installs) == 1 else []
    monkeypatch.setattr(integrate, "install_harness", install)
    config = integrate.repo_policy().settings(repo, required=True)

    problems = integrate.follow_remote(repo, config)
    assert problems == ["harnessctl install failed (exit 1): stand-in"]
    assert integrate.followed_base(repo) == base
    assert git(repo, "rev-parse", "main") == merge

    assert integrate.follow_remote(repo, config) == []
    assert installs == [base, base]
    assert integrate.followed_base(repo) == merge
    assert [item["lane"] for item in landed_items(repo)] == [LANE]
    messages = json.loads(status.read_text())["messages"]
    assert [(m["kind"], m["spec"]) for m in messages] == [("landing", "docs/specs/guarded.md")]

    # Material kept in its row's leftover record is no reason to follow again.
    with monkeypatch.context() as other:
        a_follow_that_keeps_material_in_a_leftover_record_writes_the_followed_commit(env / "kept", other)


def a_follow_that_keeps_material_in_a_leftover_record_writes_the_followed_commit(env, monkeypatch):
    env.mkdir()
    repo, upstream = hosted_repo(env)
    integrate = load_integrate()
    integrate.record_followed(repo, git(repo, "rev-parse", "main"))
    worktree = env / f"lane-{LANE}"
    worktree.mkdir()
    quiet_material(integrate, monkeypatch, held=lambda path: 42 if Path(path) == worktree else None)
    monkeypatch.setattr(integrate, "install_harness", lambda root, old: [])
    lane_records(upstream, worktree=worktree, spec="docs/specs/other.md")
    merge = commit(upstream, "Land lane")
    git(upstream, "push", "-q", "origin", "main")
    config = integrate.repo_policy().settings(repo, required=True)

    problems = integrate.follow_remote(repo, config)
    assert problems and all("pid 42" in p for p in problems)
    leftover = json.loads((repo / f"_dev/farm/controller/leftover/{ROW}.json").read_text())
    assert [item["completed_lane"] for item in leftover["kept"]] == [LANE]
    assert integrate.followed_base(repo) == merge


# ------------------------------------------------------------------ item 9


class GitHubStandIn:
    """Answers `gh api` reads of PR listings from a file the test writes."""

    def __init__(self, path, on_read=None):
        self.path, self.on_read, self.calls = path, on_read, []

    def __call__(self, repo, *argv):
        fields = dict(argv[i + 1].split("=", 1) for i, a in enumerate(argv) if a == "-f")
        self.calls.append(fields)
        if self.on_read:
            self.on_read(fields)
        prs = json.loads(self.path.read_text())
        state, head, base = fields.get("state"), fields.get("head"), fields.get("base")
        found = [pr for pr in prs if (state == "all" or (state == "open") == (pr["state"] == "open"))
                 and (not head or f"{REPOSITORY.split('/')[0]}:{pr['head']}" == head)
                 and (not base or pr["base"] == base)]
        if int(fields.get("page", 1)) > 1:
            return []
        return [dict(number=pr["number"], html_url=f"https://example.invalid/pull/{pr['number']}",
                     head=dict(ref=pr["head"], sha=pr["sha"], repo=dict(full_name=REPOSITORY)),
                     base=dict(ref=pr["base"], repo=dict(full_name=REPOSITORY)),
                     # As GitHub's listing answers: `merged_at`, and no `merged` field.
                     state="open" if pr["state"] == "open" else "closed",
                     merged_at="2026-12-08T00:00:00Z" if pr["state"] == "merged" else None)
                for pr in found]


def test_a_follow_deletes_only_a_branch_merged_at_its_commit_with_no_open_pr(env, monkeypatch):
    repo, upstream = hosted_repo(env)
    integrate = load_integrate()
    held = git(repo, "rev-parse", "main")
    write(upstream, "b.txt", "b\n")
    beyond = commit(upstream, "Not on main")
    git(upstream, "reset", "-q", "--hard", held)
    for branch, commit_ in (("merged", held), ("open-only", held), ("other-head", held), ("no-pr", held),
                            ("unheld", beyond), ("moved", held)):
        git(upstream, "push", "-q", "-f", "origin", f"{commit_}:refs/heads/{branch}")
    prs = env / "prs.json"
    prs.write_text(json.dumps([
        dict(number=1, head="merged", base="main", sha=held, state="merged"),
        dict(number=2, head="open-only", base="main", sha=held, state="open"),
        dict(number=3, head="other-head", base="main", sha="f" * 40, state="merged"),
        dict(number=4, head="unheld", base="main", sha=beyond, state="merged"),
        dict(number=5, head="moved", base="main", sha=held, state="merged")]))

    def move(fields):
        if fields.get("head", "").endswith(":moved"):
            git(upstream, "push", "-q", "-f", "origin", f"{beyond}:refs/heads/moved")
    stand_in = GitHubStandIn(prs, on_read=move)
    monkeypatch.setattr(integrate, "gh_read", stand_in)
    config = integrate.repo_policy().settings(repo, required=True)
    main = integrate.fetch_main(repo, config)

    assert integrate.delete_merged_branches(repo, config, main) == ["merged"]
    left = set(integrate.remote_heads(repo, "origin"))
    assert left == {"main", "open-only", "other-head", "no-pr", "unheld", "moved"}
    assert not any(c.get("head", "").endswith(":unheld") or c.get("base") == "unheld" for c in stand_in.calls)
    assert json.loads((repo / integrate.BRANCHES_WITHOUT_PR).read_text()) == {"no-pr": held}


class BitbucketStandIn:
    """Answers the Bitbucket requests of `Bitbucket.exchange` from what the test sets."""

    def __init__(self, repo, prs=None, tasks=(), page=50):
        self.repo, self.prs, self.tasks, self.page = repo, dict(prs or {}), list(tasks), page
        self.requests, self.fail_listing = [], None

    def pr(self, number):
        pr = self.prs[number]
        return dict(id=number, links=dict(html=dict(href=f"https://example.invalid/pr/{number}")),
                    title="t", description="d", state=pr["state"].upper(),
                    source=dict(repository=dict(full_name=REPOSITORY), branch=dict(name=pr["source"]),
                                commit=dict(hash=pr["sha"][:12])),
                    destination=dict(repository=dict(full_name=REPOSITORY), branch=dict(name=pr["destination"])))

    def __call__(self, host, method, path, body=None, query=None, form=None):
        query = list(query.items()) if isinstance(query, dict) else list(query or [])
        if path.startswith("https://"):
            split = urlsplit(path)
            path, query = split.path, parse_qsl(split.query)
        self.requests.append((method, path, query, body))
        integrate = sys.modules["integrate"]
        if path in ("task", "/task"):
            answer = self.tasks.pop(0) if len(self.tasks) > 1 else self.tasks[0]
            if isinstance(answer, int):
                raise integrate.BitbucketError(f"HTTP {answer}", f"HTTP {answer}", status=answer,
                                               detail=f"stand-in refusal {answer}")
            return 200, {}, dict(task_status=answer)
        if method == "POST" and path.endswith("/merge"):
            return 202, {"Location": "https://api.bitbucket.invalid/task"}, {}
        if method == "POST" and path == "pullrequests":
            number = max(self.prs, default=0) + 1
            head = git(self.repo, "ls-remote", "origin", f"refs/heads/{body['source']['branch']['name']}").split()[0]
            self.prs[number] = dict(state="open", source=body["source"]["branch"]["name"],
                                    destination=body["destination"]["branch"]["name"], sha=head)
            return 201, {}, self.pr(number)
        if method == "GET" and path.startswith("pullrequests/"):
            return 200, {}, self.pr(int(path.split("/")[1]))
        if method == "GET" and path in ("pullrequests", "/listing"):
            if self.fail_listing is not None:
                code = self.fail_listing
                raise integrate.BitbucketError(f"HTTP {code}", f"HTTP {code}", status=code)
            q = dict(query).get("q", "")
            states = [v for k, v in query if k == "state"]
            offset = int(dict(query).get("offset", 0))
            found = [n for n, pr in sorted(self.prs.items())
                     if pr["state"].upper() in states and (f'source.branch.name="{pr["source"]}"' in q
                                                            or f'destination.branch.name="{pr["destination"]}"' in q)]
            values = [self.pr(n) for n in found[offset:offset + self.page]]
            more = offset + self.page < len(found)
            rest = [(k, v) for k, v in query if k != "offset"] + [("offset", str(offset + self.page))]
            nxt = "https://api.bitbucket.invalid/listing?" + "&".join(f"{k}={v}" for k, v in rest)
            return 200, {}, dict(values=values, **({"next": nxt} if more else {}))
        raise AssertionError(f"unexpected request {method} {path}")


def bitbucket(integrate, monkeypatch, stand_in):
    monkeypatch.setattr(integrate.Bitbucket, "exchange",
                        lambda self, method, path, body=None, query=None, form=None:
                        stand_in(self, method, path, body, query, form))
    monkeypatch.setattr(integrate.Bitbucket, "read", lambda self, path, query=None:
                        stand_in(self, "GET", path, None, query)[2])
    monkeypatch.setattr(integrate, "TASK_READ_SECONDS", 0.01)
    monkeypatch.setattr(integrate, "TASK_WAIT_SECONDS", 0.2)


def test_bitbucket_listings_ask_twenty_branches_each_and_a_failure_deletes_nothing(env, monkeypatch):
    repo, upstream = hosted_repo(env, "bitbucket")
    integrate = load_integrate()
    held = git(repo, "rev-parse", "main")
    write(upstream, "b.txt", "b\n")
    beyond = commit(upstream, "Not on main")
    git(upstream, "reset", "-q", "--hard", held)
    branches = [f"records/b{n:02d}" for n in range(45)]
    for branch in branches:
        git(upstream, "push", "-q", "origin", f"{held}:refs/heads/{branch}")
    git(upstream, "push", "-q", "origin", f"{beyond}:refs/heads/unheld")
    prs = {n + 1: dict(state="merged", source=branch, destination="main", sha=held)
           for n, branch in enumerate(branches[:40])}
    prs[100] = dict(state="open", source=branches[0], destination="feature", sha=held)
    prs[101] = dict(state="open", source="unheld", destination=branches[1], sha=beyond)
    stand_in = BitbucketStandIn(repo, prs, page=7)
    bitbucket(integrate, monkeypatch, stand_in)
    config = integrate.repo_policy().settings(repo, required=True)
    main = integrate.fetch_main(repo, config)

    # A listing that fails: nothing is deleted and no branch is recorded.
    stand_in.fail_listing = 429
    monkeypatch.setattr(integrate, "install_harness", lambda root, old: [])
    integrate.record_followed(repo, main)
    assert integrate.follow_remote(repo, config) == []
    assert set(integrate.remote_heads(repo, "origin")) == {"main", "unheld", *branches}
    assert not (repo / integrate.BRANCHES_WITHOUT_PR).exists()

    stand_in.fail_listing, stand_in.requests = None, []
    deleted = integrate.delete_merged_branches(repo, config, main)
    firsts = [(q, path) for method, path, q, _ in stand_in.requests if path == "pullrequests"]
    assert len(firsts) == 3
    named = []
    for query, _ in firsts:
        assert [v for k, v in query if k == "state"] == ["MERGED", "OPEN"]
        assert dict(query)["pagelen"] == "50"
        names = [b for b in branches if f'source.branch.name="{b}"' in dict(query)["q"]]
        assert all(f'destination.branch.name="{b}"' in dict(query)["q"] for b in names)
        named.append(len(names))
        assert "unheld" not in dict(query)["q"]
    assert named == [20, 20, 5]
    assert any(path == "/listing" for _, path, _, _ in stand_in.requests)  # the further pages
    assert sorted(deleted) == sorted(branches[2:40])
    assert set(integrate.remote_heads(repo, "origin")) == {"main", "unheld", *branches[:2], *branches[40:]}
    recorded = json.loads((repo / integrate.BRANCHES_WITHOUT_PR).read_text())
    assert recorded == {b: held for b in branches[40:]}

    stand_in.requests = []
    assert integrate.delete_merged_branches(repo, config, main) == []
    asked = " ".join(dict(q)["q"] for _, path, q, _ in stand_in.requests if path == "pullrequests")
    assert asked and not any(f'"{b}"' in asked for b in branches[40:])


# ------------------------------------------------------------------ item 10


def records_branch(repo):
    git(repo, "switch", "-qc", "records/guard")
    write(repo, "docs/rows/20261208-120000.json", dict(id="t-ah-20261208-120000", status="idea", body="x"))
    return commit(repo, "Record")


@pytest.mark.parametrize("tasks, state, landed", [
    (["PENDING", "PENDING", "SUCCESS"], "open", True),
    (["PENDING"], "merged", True),
    ([400], "merged", True),
    (["PENDING"], "open", False),
    ([400], "open", False),
    ([409], "open", False),
])
def test_bitbucket_merge_is_asked_async_and_waited_for(env, monkeypatch, tasks, state, landed):
    repo, _ = hosted_repo(env, "bitbucket")
    integrate = load_integrate()
    import land_records
    monkeypatch.setattr(land_records, "_integrate", lambda: integrate)
    monkeypatch.setattr(land_records.repo_policy, "names_repository", lambda config, url: True)
    monkeypatch.setattr(land_records.repo_policy, "publication_scan", lambda root, refs: None)
    monkeypatch.setattr(land_records.repo_policy, "scan_text", lambda root, text: None)
    follows = []
    monkeypatch.setattr(integrate, "follow_remote", lambda *args, **kwargs: follows.append(args) or [])
    records_branch(repo)
    stand_in = BitbucketStandIn(repo, tasks=tasks)
    bitbucket(integrate, monkeypatch, stand_in)
    original = stand_in.__call__

    def settle(host, method, path, body=None, query=None, form=None):
        answer = original(host, method, path, body, query, form)
        if method == "POST" and path.endswith("/merge"):
            stand_in.prs[int(path.split("/")[1])]["state"] = state
        return answer
    monkeypatch.setattr(integrate.Bitbucket, "exchange", lambda self, method, path, body=None, query=None,
                        form=None: settle(self, method, path, body, query, form))

    result = land_records.land(repo)

    created = [body for method, path, _, body in stand_in.requests if method == "POST" and path == "pullrequests"]
    assert created and all("close_source_branch" not in body for body in created)
    merges = [(q, body) for method, path, q, body in stand_in.requests if path.endswith("/merge")]
    assert merges == [([("async", "true")], dict(merge_strategy="merge_commit", close_source_branch=False))]
    if tasks[0] == "PENDING" and tasks[-1] == "SUCCESS":
        assert [p for _, p, _, _ in stand_in.requests].count("/task") == 3
    assert result["landed"] is landed, result
    assert len(follows) == (1 if landed else 0)
    if not landed:
        assert result["number"] == 1 and result["url"] == "https://example.invalid/pr/1"
        assert "PR #1 (https://example.invalid/pr/1)" in result["reason"]
        if isinstance(tasks[0], int):
            assert f"HTTP {tasks[0]}: stand-in refusal {tasks[0]}" in result["reason"]


@pytest.mark.parametrize("task, state, code", [(400, "open", 1), (409, "open", 1), (400, "merged", 0)])
def test_a_landing_step_reads_the_merge_task(env, monkeypatch, capsys, task, state, code):
    repo, _ = hosted_repo(env, "bitbucket")
    base = git(repo, "rev-parse", "main")
    lane_records(repo, closed=False)
    commit(repo, "Open lane")
    git(repo, "push", "-q", "origin", "main")
    write(repo, "work.txt", "work\n")
    pushed = git(repo, "commit-tree", git(repo, "write-tree"), "-p", "HEAD", "-m", "PR commit")
    git(repo, "reset", "-q", "--hard", "HEAD")
    integrate = load_integrate()
    integrate.save_pr_journal(integrate.pr_journal(repo, LANE), dict(lane=LANE, number=7, pr_head=pushed))
    stand_in = BitbucketStandIn(repo, {7: dict(state="open", source=f"lane/{LANE}", destination="main",
                                                sha=pushed)}, tasks=[task])
    bitbucket(integrate, monkeypatch, stand_in)
    original = stand_in.__call__

    def settle(host, method, path, body=None, query=None, form=None):
        answer = original(host, method, path, body, query, form)
        if method == "POST" and path.endswith("/merge"):
            stand_in.prs[7]["state"] = state
        return answer
    monkeypatch.setattr(integrate.Bitbucket, "exchange", lambda self, method, path, body=None, query=None,
                        form=None: settle(self, method, path, body, query, form))
    monkeypatch.setattr(integrate, "follow_remote", lambda *args, **kwargs: [])
    assert base

    assert integrate.finish_merged(repo, LANE, argparse.Namespace()) == code
    err = capsys.readouterr().err
    if code:
        assert f"HTTP {task}: stand-in refusal {task}" in err


def test_a_narrow_path_merge_not_seen_to_finish_is_refused_under_t5(env, monkeypatch):
    repo, _ = hosted_repo(env, "bitbucket")
    integrate = load_integrate()
    import land_records
    import narrow_path
    monkeypatch.setattr(land_records, "_integrate", lambda: integrate)
    monkeypatch.setattr(land_records.repo_policy, "publication_scan", lambda root, refs: None)
    monkeypatch.setattr(land_records.repo_policy, "scan_text", lambda root, text: None)
    stand_in = BitbucketStandIn(repo, tasks=["PENDING"])
    bitbucket(integrate, monkeypatch, stand_in)
    monkeypatch.setattr(narrow_path, "items_of", lambda root, name, status: [dict(id="N1")])
    branch = narrow_path.branch_of("guarded")

    def landing(root, name, status, config, items, branch, base, integrate_, left):
        write(root, "narrow.txt", "item\n")
        head = git(root, "commit-tree", git(root, "write-tree"), "-p", "HEAD", "-m", "Narrow path N1")
        git(root, "reset", "-q", "--hard", "HEAD")
        git(root, "branch", branch, head)
        land_records.merge_branch(root, config, branch, head, "Narrow", "body", left=lambda: left.append(True))
    monkeypatch.setattr(narrow_path, "run_landing", landing)

    with pytest.raises(narrow_path.Refused) as refused:
        narrow_path.land(repo, "guarded", dict(idea_row=ROW))
    text = str(refused.value)
    assert f"failed after the branch {branch} left the step" in text
    assert "PR #1 (https://example.invalid/pr/1) was not merged: the merge has not finished" in text


# ------------------------------------------------------------------ item 11


def test_a_merged_narrow_path_branch_still_refuses_a_rerun_under_t3(env, monkeypatch):
    repo = env / "local"
    git(env, "init", "-q", "-b", "main", str(repo))
    identity(repo)
    write(repo, ".agent-harness.json", dict(service="local", main_branch="main"))
    write(repo, ".gitignore", "/_dev/farm/\n/_dev/explore/\n")
    commit(repo, "Base")
    integrate = load_integrate()
    import land_records
    import narrow_path
    monkeypatch.setattr(land_records, "_integrate", lambda: integrate)
    monkeypatch.setattr(narrow_path, "items_of", lambda root, name, status: [dict(id="N1")])
    branch = narrow_path.branch_of("guarded")
    git(repo, "switch", "-qc", branch)
    write(repo, "narrow.txt", "item\n")
    head = commit(repo, "Narrow path N1")
    git(repo, "switch", "-q", "main")
    config = integrate.repo_policy().settings(repo, required=True)
    pr = land_records.merge_branch(repo, config, branch, head, "Narrow", "body")
    assert pr["state"] == "merged"
    git(repo, "branch", "-D", branch)

    with pytest.raises(narrow_path.Refused) as refused:
        narrow_path.land(repo, "guarded", dict(idea_row=ROW))
    assert str(refused.value) == f"the branch {branch} of its narrow-path items stands, with its PR {pr['url']}"

    # A stand-in GitHub whose listing shows the PR merged and the branch gone.
    (env / "gh").mkdir()
    hosted, _ = hosted_repo(env / "gh")
    main = git(hosted, "rev-parse", "main")
    prs = env / "prs.json"
    prs.write_text(json.dumps([dict(number=9, head=branch, base="main", sha=main, state="merged")]))
    monkeypatch.setattr(integrate, "gh_read", GitHubStandIn(prs))
    with pytest.raises(narrow_path.Refused) as refused:
        narrow_path.land(hosted, "guarded", dict(idea_row=ROW))
    assert str(refused.value) == (f"the branch {branch} of its narrow-path items stands, "
                                  "with its PR https://example.invalid/pull/9")


# ------------------------------------------------------------------ items 6, 7 and 8


@pytest.fixture
def farm(env, monkeypatch):
    sys.path.insert(0, str(ROOT / "harness/supervisor"))
    from harness.supervisor import farm as F
    from harness.supervisor import store
    repo = env / "farmed"
    git(env, "init", "-q", "-b", "main", str(repo))
    identity(repo)
    write(repo, ".agent-harness.json", dict(service="local", main_branch="main"))
    write(repo, ".gitignore", "/_dev/farm/\n/_dev/explore/\n")
    write(repo, "docs/rows/20261208-100000.json", dict(id=ROW, status="open", spec="docs/specs/guarded.md",
                                                      body="Guarded", p=2))
    write(repo, "docs/specs/guarded.md", "# guarded\n")
    commit(repo, "Base")

    def unused(*args, **kwargs):
        raise AssertionError("not called here")
    now = [1000.0]
    work = F.Farm(env / "registry", None, notify=unused, enroll=unused, submit=unused, fault=unused,
                  precise_start=unused, row_origin=lambda record: None)
    work.clock = lambda: now[0]
    work.store = store.Store(work.directory, serve=True)
    work.served = {str(repo): repo}
    work.started_at = now[0]
    yield F, work, repo, now
    work.store.close()


def follows(work):
    return [(key, e) for key, e in work.store.all("steps") if e["name"] == "follow-main"]


def end(work, key, code, output=""):
    work.out(key).write_text(output)
    work.store.update("steps", key, lambda e: e.update(status="started", exit=code))
    work.act(key, work.store.get("steps", key), code)


def test_the_farm_follows_each_repository_every_ten_minutes_and_keeps_one_item_of_findings(farm):
    F, work, repo, now = farm
    work.plan_follows()
    assert follows(work) == []
    now[0] += F.FOLLOW_PERIOD_SECONDS
    work.plan_follows()
    [(key, entry)] = follows(work)
    assert entry["argv"][-2:] == ["--repo", str(repo)] and entry["lane"] is None and entry["turns"] == [key]
    work.plan_follows()
    assert len(follows(work)) == 1  # none while one waits to run

    def step(code, *lines):
        [(key, _)] = follows(work)
        end(work, key, code, "".join(f"{line}\n" for line in ("follow: local main follows", *lines)))
        assert follows(work) == ([] if code in (0, 4) else follows(work))
        now[0] += F.FOLLOW_PERIOD_SECONDS
        work.plan_follows()

    def items():
        return [(i["evidence"]["findings"], i["status"]) for i in
                sorted(work.findings_items(repo), key=lambda i: i["created_at"])]
    a, b = "finding: row x has a leftover record: one", "finding: the followed commit is missing: two"
    step(0)                              # F1
    assert items() == []
    step(0, a)                           # F2
    assert items() == [([a], "pending")]
    step(0, a)                           # F3
    assert items() == [([a], "pending")]
    step(0, b)                           # F4
    assert items() == [([a], "withdrawn"), ([b], "pending")]
    step(0)                              # F5
    assert items() == [([a], "withdrawn"), ([b], "withdrawn")]
    assert work.findings_state(repo)[0] == "none"
    step(1, a)                           # F2, from a failed step whose output is read
    [(key, held)] = follows(work)
    assert held["status"] == "escalated"
    assert items()[-1] == ([a], "pending")
    work.apply(remove=[key])
    now[0] += F.FOLLOW_PERIOD_SECONDS
    work.plan_follows()
    pending = work.findings_state(repo)[1]
    F.V.resolve_input(repo, pending["id"], "seen")    # F6
    work.resume(repo, work.item(repo, pending["id"]))
    assert work.findings_state(repo)[0] == "answered"
    step(4)                              # F10: busy, no failure and no state
    assert work.findings_state(repo)[0] == "answered"
    step(0, a)                           # F7
    step(0)                              # F9
    assert work.findings_state(repo)[0] == "answered" and len(items()) == 3
    step(0, b, a)                        # F8
    assert items()[-1] == ([a, b], "pending") and len(items()) == 4
    assert "harness/farm/follow.py check --repo" in work.findings_state(repo)[1]["decision"]


def test_a_landing_that_stopped_after_its_merge_is_held_as_a_failed_follow(farm):
    F, work, repo, now = farm
    landing = work.make("landing", ["bash", "integrate.sh", LANE, "--repo", repo], repo, lane=LANE, row=ROW,
                        turn="own")
    [key] = work.apply(add=[landing])
    work.err_file(key).write_text("integrate: guard-1 was not finished\n")
    end(work, key, 6, f"row-material: {ROW}: not removed\n")
    [(held, entry)] = follows(work)
    assert work.store.get("steps", key) is None
    assert entry["status"] == "escalated" and entry["lane"] == LANE
    assert entry["argv"][-4:] == ["--repo", str(repo), "--lane", LANE]
    item = work.item(repo, entry["escalation"])
    assert item["evidence"]["rows"] == [ROW]
    assert f"row-material: {ROW}: not removed" in item["evidence"]["stdout"]
    assert "integrate: guard-1 was not finished" in item["evidence"]["stderr"]
    assert "integrate.sh guard-1" in item["decision"]

    F.V.resolve_input(repo, item["id"], "go on")
    work.resume(repo, work.item(repo, item["id"]))
    [(again, rerun)] = follows(work)
    assert again != held and rerun["status"] == "waiting"
    assert rerun["argv"][1:] == [str(ROOT / "harness/farm/follow.py"), "follow-main", "--repo", str(repo),
                                 "--lane", LANE]
    assert rerun["ctx"]["then_rows"] == [ROW]


# ------------------------------------------------------------------ item 12


def test_the_supervisor_lets_go_of_a_lane_whose_close_record_is_on_main(env, monkeypatch):
    from harness.supervisor import supervisor as S
    repo = env / "closed"
    git(env, "init", "-q", "-b", "main", str(repo))
    identity(repo)
    lane_records(repo)
    commit(repo, "Closed lane")
    state = write(repo, f"_dev/farm/controller/{LANE}.json", dict(state="landing"))
    engine = S.Supervisor(env / "state", clock=lambda: 1000.0, processes=lambda: {})
    try:
        engine.register_work(dict(id=f"lane:{LANE}", kind="lane", lane=LANE, repository=str(repo), status="landing",
                                  status_path=str(state)))
        resident = S.Resident(engine, dict(queues=[], file_notifications=True))
        watched = []
        resident.files = type("Files", (), {"watch": lambda self, paths: watched.append(list(paths))})()
        resident.watch_files()
        assert state in watched[-1]
        resident.read_files()
        assert f"lane:{LANE}" not in engine.s["work"]
        resident.watch_files()
        assert state not in watched[-1]
    finally:
        engine.close()
