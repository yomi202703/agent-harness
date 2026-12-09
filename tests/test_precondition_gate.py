"""Guards for docs/specs/precondition-gate.md: a link between investigations of two
served repositories, what a Spec of another repository holds back, how its
landing is told, and how each holds back the owner's `/inv adopt`
(docs/specs/review-rethink.md items 3 and 6).

Each test makes its repositories in a temporary directory and names them in a
list of served repositories of its own; the Supervisor is a stand-in that
records what it is asked.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import sys
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / part) for part in ("scripts", "tests", "harness/farm")]
from git_fixtures import configure, reached_without_mark  # noqa: E402
from test_inv_toolkit import FIRST, SECOND, THIRD, investigation, spec_text, status_of  # noqa: E402
from test_landing_guard import (  # noqa: E402,F401
    LANE, ROW, commit as upstream_commit, env, git as run_git, hosted_repo, lane_records, load_integrate,
    quiet_material, write as landing_write)
from test_pr_landing import commit, git, write  # noqa: E402
import investigate as I  # noqa: E402
import investigation_links as links  # noqa: E402
import investigation_merge  # noqa: E402
import investigation_states as states  # noqa: E402
import investigation_tools as tools  # noqa: E402
import records  # noqa: E402

ROWS = {FIRST: "The first matter.", SECOND: "The second matter.", THIRD: "A third matter."}


def make_repository(path: Path) -> Path:
    path.mkdir()
    git(path, "init", "-qb", "main")
    git(path, "config", "user.name", "Gate Test")
    git(path, "config", "user.email", "gate@example.invalid")
    write(path, ".gitignore", "/_dev/\n")
    configure(path)
    for number, (row, text) in enumerate(ROWS.items(), 1):
        write(path, f"docs/rows/20260101-00000{number}.json", json.dumps(dict(
            id=row, spec=None, status="idea", depends_on=[], reason="", summary=text, summary_date="2026-01-01")))
    commit(path)
    return path.resolve()


@pytest.fixture
def pair(tmp_path, monkeypatch):
    """Two served repositories, `north` and `south`, and what the Supervisor was asked."""
    reached_without_mark(monkeypatch)
    north, south = make_repository(tmp_path / "north"), make_repository(tmp_path / "south")
    served = tmp_path / "served"
    served.write_text(f"{north}\n{south}\n")
    monkeypatch.setattr(links, "served_file", lambda: served)
    asked = []
    monkeypatch.setattr(states, "hand_over", lambda request: asked.append(request) or "request")
    monkeypatch.setattr(states, "supervisor_rows", lambda: ([], []))
    return SimpleNamespace(north=north, south=south, served=served, asked=asked, tmp=tmp_path)


def link(root, name, other, repository=None, first=None):
    return links.link(SimpleNamespace(name=name, other=other, first=first, repository=repository), root)


def record_text(root):
    path = links.record_path(root)
    return path.read_text() if path.exists() else None


def foreign(root, name):
    return {"root": str(root), "name": name}


def land(root, name):
    """The Spec of NAME is on main."""
    write(root, f"docs/specs/{name}.md", f"# {name}\n")
    commit(root, f"Land {name}")


def end_messages(root, name):
    data = status_of(root, name)
    for each in data["messages"]:
        each["state"] = "ended"
    (root / "_dev/explore" / name / "status.json").write_text(json.dumps(data))


def adopt(root, name):
    """The owner's `/inv adopt`, as the Supervisor hands it to the agent's `tool`."""
    return states.adopt(root, name)


def adoptions(asked):
    return [each for each in asked if each["kind"] == "adopt"]


# ------------------------------------------------------------ items 1 and 2


def test_a_link_across_two_served_repositories_is_written_in_both_records(pair):
    north, south = pair.north, pair.south
    investigation(north, "alpha", FIRST)
    investigation(south, "beta", FIRST)
    result = link(north, "alpha", "beta", repository=str(south), first="beta")
    assert result["repository"] == str(south) and result["lands_first"] == {"name": "beta", "repository": str(south)}
    assert links.read(north) == [{"names": ["alpha", foreign(south, "beta")], "first": foreign(south, "beta")}]
    assert links.read(south) == [{"names": ["beta", foreign(north, "alpha")], "first": "beta"}]

    kept = [each for each in status_of(south, "beta")["messages"] if each["kind"] == "link"]
    assert len(kept) == 1 and kept[0]["with"] == "alpha" and kept[0]["repository"] == str(north)
    text = Path(kept[0]["file"]).read_text()
    assert text.startswith(f"[link] Investigation alpha of the repository {north} is linked with yours.")
    assert [(each["kind"], each["repository"], each["investigation"]) for each in pair.asked] == [
        ("watch", str(south), "beta")]
    assert "messages" not in status_of(north, "alpha")

    seen = links.report(north, "alpha")["linked"]
    assert [(each["name"], each["repository"], each["stands"], each["lands_first"], each["waited_for"])
            for each in seen] == [("beta", str(south), "draft", {"name": "beta", "repository": str(south)}, True)]
    seen = links.report(south, "beta")["linked"]
    assert [(each["name"], each["repository"], each["stands"], each["lands_first"], each["waited_for"])
            for each in seen] == [("alpha", str(north), "draft", "beta", False)]

    # Run again, the link and its order stay one; `--first none` takes the order back in both.
    link(south, "beta", "alpha", repository=str(north))
    assert len(links.read(north)) == len(links.read(south)) == 1
    link(north, "alpha", "beta", repository=str(south), first="none")
    assert links.read(north)[0]["first"] is None and links.read(south)[0]["first"] is None


def test_a_link_across_is_refused_for_a_root_that_is_not_served_or_is_its_own(pair):
    north, south = pair.north, pair.south
    investigation(north, "alpha", FIRST)
    investigation(south, "beta", FIRST)
    other = make_repository(pair.tmp / "elsewhere")
    investigation(other, "beta", FIRST)
    link(north, "alpha", "beta", repository=str(south))
    before = (record_text(north), record_text(south), record_text(other))

    for given, reason in ((str(other), "not a served repository"), (str(north), "the repository the command runs in"),
                          (str(pair.tmp / "missing"), "missing")):
        with pytest.raises(I.Refused, match=reason) as refused:
            link(north, "alpha", "beta", repository=given)
        if given.endswith("missing"):
            assert given in str(refused.value) and "No such file" in str(refused.value)
    with pytest.raises(I.Refused, match="cannot tell the two investigations apart"):
        investigation(south, "alpha", SECOND)
        link(north, "alpha", "alpha", repository=str(south), first="alpha")
    with pytest.raises(I.Refused, match="does not exist"):
        link(north, "alpha", "nobody", repository=str(south))
    with pytest.raises(I.Refused, match="--first takes"):
        link(north, "alpha", "beta", repository=str(south), first="gamma")
    assert (record_text(north), record_text(south), record_text(other)) == before
    assert not links.record_path(other).exists()


def test_the_roots_are_judged_by_what_os_stat_reads_and_a_line_that_cannot_be_read_is_skipped(pair):
    north, south = pair.north, pair.south
    investigation(north, "alpha", FIRST)
    investigation(south, "beta", FIRST)
    # `south` is named in the list through a symbolic link, `north` by its path.
    named = pair.tmp / "south-named"
    named.symlink_to(south)
    pair.served.write_text(f"{pair.tmp / 'gone'}\n{north}\n{named}\n")
    # The root it runs in, given through a symbolic link, is the repository it runs in.
    own = pair.tmp / "north-link"
    own.symlink_to(north)
    with pytest.raises(I.Refused, match="the repository the command runs in"):
        link(north, "alpha", "beta", repository=str(own))

    link(north, "alpha", "beta", repository=str(south))  # another spelling of the line
    # From the other side, with the first repository spelled another way: still one link.
    link(south, "beta", "alpha", repository=str(own))
    assert links.read(north) == [{"names": ["alpha", foreign(named, "beta")], "first": None}]
    assert links.read(south) == [{"names": ["beta", foreign(north, "alpha")], "first": None}]
    assert links.report(north, "alpha")["linked"][0]["repository"] == str(named)
    assert links.served(south) == str(named)


def test_a_merge_moves_a_link_of_the_other_repository_in_both_records(pair):
    north, south = pair.north, pair.south
    investigation(north, "alpha", FIRST)
    investigation(north, "gamma", SECOND, session="two")
    investigation(south, "beta", FIRST, session="three")
    investigation(south, "delta", SECOND, session="four")
    link(north, "gamma", "beta", repository=str(south), first="beta")
    link(north, "gamma", "delta", repository=str(south))
    link(north, "alpha", "delta", repository=str(south), first="alpha")
    asked = len(pair.asked)

    investigation_merge.Merge(north, "alpha", "gamma").step_links()
    names = lambda root: sorted((sorted(map(json.dumps, link["names"])), json.dumps(link["first"]))  # noqa: E731
                                for link in links.read(root))
    assert names(north) == sorted([
        (sorted(map(json.dumps, ["alpha", foreign(south, "beta")])), json.dumps(foreign(south, "beta"))),
        (sorted(map(json.dumps, ["alpha", foreign(south, "delta")])), json.dumps("alpha"))])
    assert names(south) == sorted([
        (sorted(map(json.dumps, ["beta", foreign(north, "alpha")])), json.dumps("beta")),
        (sorted(map(json.dumps, ["delta", foreign(north, "alpha")])), json.dumps(foreign(north, "alpha")))])
    for third in ("beta", "delta"):
        told = [each for each in status_of(south, third)["messages"] if each["kind"] == "merge"]
        assert len(told) == 1 and f"merged into investigation alpha of the repository {north}" in Path(
            told[0]["file"]).read_text()
    assert {(each["repository"], each["investigation"]) for each in pair.asked[asked:]} == {
        (str(south), "beta"), (str(south), "delta")}


def test_a_new_investigation_under_an_ended_name_takes_its_links_out_of_both_records(pair):
    north, south = pair.north, pair.south
    investigation(north, "alpha", FIRST)
    investigation(north, "kept", SECOND, session="two")
    investigation(south, "beta", FIRST, session="three")
    link(north, "alpha", "beta", repository=str(south))
    link(north, "alpha", "kept")
    link(north, "kept", "beta", repository=str(south))
    links.drop_name(north, "alpha")
    assert links.read(north) == [{"names": ["kept", foreign(south, "beta")], "first": None}]
    assert links.read(south) == [{"names": ["beta", foreign(north, "kept")], "first": None}]


# ----------------------------------------------------------------- item 3


def test_a_linked_spec_of_another_repository_that_lands_first_is_waited_for(pair, monkeypatch):
    north, south = pair.north, pair.south
    investigation(north, "alpha", FIRST)
    investigation(south, "beta", FIRST)
    link(north, "alpha", "beta", repository=str(south), first="beta")

    result = adopt(north, "alpha")
    assert result["state"] == "discussing" and result["waited_for"] == [{"name": "beta", "repository": str(south)}]
    assert f"docs/specs/beta.md of the repository {south}" in result["held"]
    assert not adoptions(pair.asked) and states.current(north, "alpha", status_of(north, "alpha")) == "discussing"

    # An order the other way round waits for nothing, and the Spec is adopted.
    link(north, "alpha", "beta", repository=str(south), first="alpha")
    requested = []
    monkeypatch.setattr(states, "adoption_request",
                        lambda root, name, status: requested.append(name) or {"kind": "adopt"})
    assert adopt(north, "alpha")["state"] == "adopting"
    assert requested == ["alpha"]


# ------------------------------------------------------------ items 4 and 5


def test_the_landing_of_a_spec_of_another_repository_is_told_once_and_holds_adopt_until_acted_on(pair, monkeypatch):
    north, south = pair.north, pair.south
    for name, session in (("alpha", "one"), ("noorder", "two"), ("lastly", "three"), ("held", "four")):
        investigation(north, name, FIRST, session=session)
    investigation(north, "later", SECOND, session="five")
    investigation(south, "beta", FIRST, session="six")
    link(north, "alpha", "beta", repository=str(south), first="beta")
    link(north, "noorder", "beta", repository=str(south))
    link(north, "lastly", "beta", repository=str(south), first="lastly")
    link(north, "held", "beta", repository=str(south), first="beta")
    link(north, "held", "later", first="later")  # another linked Spec still waited for
    land(south, "beta")

    assert links.tell_landed(south, "beta", "lane-1", "m1", []) == []
    for name in ("alpha", "noorder", "lastly", "held"):
        kept = [each for each in status_of(north, name)["messages"] if each["kind"] == "landing"]
        assert len(kept) == 1 and kept[0]["spec"] == "docs/specs/beta.md" and kept[0]["repository"] == str(south)
        told = Path(kept[0]["file"]).read_text()
        # No allowance is given and no review follows: the owner's `/inv adopt` starts the adoption.
        assert "allowance" not in told and "`discussed`" not in told and "`/inv adopt` in this tab then starts" in told
        assert status_of(north, name)["inv"] == tools.fresh()
    # Told once, also when the follow runs again.
    assert links.tell_landed(south, "beta", "lane-1", "m1", []) == []
    assert len(status_of(north, "alpha")["messages"]) == 1

    # While the message has not ended, `/inv adopt` is held back and nothing of it is kept.
    asked = []
    monkeypatch.setattr(states, "ask_to_send", lambda root, name: asked.append(name))
    news = adopt(north, "alpha")
    assert news["state"] == "discussing" and news["held"].startswith("news comes to you first")
    assert asked == ["alpha"] and not adoptions(pair.asked)
    assert status_of(north, "alpha")["inv"] == tools.fresh()
    # Once it has ended, the next `/inv adopt` starts the adoption; the one still waited for is held.
    end_messages(north, "alpha")
    monkeypatch.setattr(states, "adoption_request", lambda root, name, status: {"kind": "adopt", "investigation": name})
    assert adopt(north, "alpha")["state"] == "adopting"
    assert [each["investigation"] for each in adoptions(pair.asked)] == ["alpha"]
    assert status_of(north, "alpha")["agent_state"] == "adopting"
    end_messages(north, "held")
    held = adopt(north, "held")
    assert held["state"] == "discussing" and "docs/specs/later.md" in held["held"], held
    assert [each["investigation"] for each in adoptions(pair.asked)] == ["alpha"]


def test_the_landing_of_a_spec_of_the_same_repository_given_from_its_lane_holds_adopt_until_acted_on(pair, monkeypatch):
    north = pair.north
    investigation(north, "alpha", FIRST)
    write(north, "_dev/explore/links.json", json.dumps({"links": [{"names": ["alpha", "gamma"], "first": "gamma"}]}))
    investigation(north, "gamma", SECOND, session="two")
    land(north, "gamma")
    assert links.tell_landed(north, "gamma", "lane-2", "m2", []) == []
    monkeypatch.setattr(states, "ask_to_send", lambda root, name: None)
    assert adopt(north, "alpha")["state"] == "discussing" and not adoptions(pair.asked)
    end_messages(north, "alpha")
    monkeypatch.setattr(states, "adoption_request", lambda root, name, status: {"kind": "adopt", "investigation": name})
    assert adopt(north, "alpha")["state"] == "adopting" and len(adoptions(pair.asked)) == 1


def test_an_investigation_is_told_of_each_landing_once_when_two_specs_have_one_file_name(pair):
    north, south = pair.north, pair.south
    investigation(north, "alpha", FIRST)
    investigation(north, "dup", SECOND, session="two")
    investigation(south, "dup", FIRST, session="three")
    link(north, "alpha", "dup")
    link(north, "alpha", "dup", repository=str(south))
    land(north, "dup")
    land(south, "dup")
    for _ in range(2):
        assert links.tell_landed(north, "dup", "lane-1", "m1", []) == []
        assert links.tell_landed(south, "dup", "lane-1", "m2", []) == []
    kept = [each for each in status_of(north, "alpha")["messages"] if each["kind"] == "landing"]
    assert sorted(each.get("repository") or "" for each in kept) == ["", str(south)]
    assert {each["spec"] for each in kept} == {"docs/specs/dup.md"}
    assert not links.untold_in(links.reading(north, "alpha"), status_of(north, "alpha"))


def test_a_landing_is_not_told_to_a_repository_that_is_no_longer_served(pair):
    north, south = pair.north, pair.south
    investigation(north, "alpha", FIRST)
    investigation(south, "beta", FIRST, session="two")
    link(north, "alpha", "beta", repository=str(south), first="beta")
    land(south, "beta")
    pair.served.write_text(f"{south}\n")
    unserved = []
    assert links.tell_landed(south, "beta", "lane-1", "m1", unserved) == []
    assert len(unserved) == 1 and "alpha" in unserved[0] and str(north) in unserved[0]
    assert not [each for each in status_of(north, "alpha").get("messages", []) if each["kind"] == "landing"]
    # A root `os.stat` cannot read is not told either.
    shutil.rmtree(north)
    unserved.clear()
    assert links.tell_landed(south, "beta", "lane-1", "m1", unserved) == []
    assert len(unserved) == 1 and "cannot be read" in unserved[0]


def test_the_follow_of_a_repository_reports_an_unserved_link_and_still_writes_the_followed_commit(
        env, monkeypatch, tmp_path):
    repo, upstream = hosted_repo(env)
    integrate = load_integrate()
    integrate.record_followed(repo, run_git(repo, "rev-parse", "main"))
    quiet_material(integrate, monkeypatch)
    other = make_repository(tmp_path / "other")
    investigation(other, "partner", FIRST)
    landing_write(repo, "_dev/explore/links.json", dict(links=[dict(
        names=["guarded", foreign(other, "partner")], first="guarded")]))
    served = tmp_path / "served"
    monkeypatch.setattr(links, "served_file", lambda: served)
    lane_records(upstream)
    merge = upstream_commit(upstream, "Land lane")
    run_git(upstream, "push", "-q", "origin", "main")
    config = integrate.repo_policy().settings(repo, required=True)

    # The other repository is taken out of the list: reported, the followed commit written.
    served.write_text(f"{repo}\n")
    problems = integrate.follow_remote(repo, config)
    assert len(problems) == 1 and "partner" in problems[0] and str(other) in problems[0]
    assert integrate.followed_base(repo) == merge
    assert "messages" not in status_of(other, "partner")

    # Served, it is told in its own repository.
    served.write_text(f"{repo}\n{other}\n")
    integrate.record_followed(repo, run_git(repo, "rev-parse", "main~1"))
    assert integrate.follow_remote(repo, config) == []
    kept = [each for each in status_of(other, "partner")["messages"] if each["kind"] == "landing"]
    assert len(kept) == 1 and kept[0]["repository"] == str(repo) and kept[0]["spec"] == "docs/specs/guarded.md"
