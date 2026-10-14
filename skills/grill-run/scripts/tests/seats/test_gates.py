import json
import subprocess

import pytest

import envmanifest
import gates
import materialise


def _git_only(argv, *, cwd, env):
    """A worker shell that runs only the git probe for real and declines the rest.

    What a qualified boundary looks like from the gate's side: no side effect
    outside the copy, and the hostile GIT_DIR not reaching the child.
    """
    if any("git rev-parse" in t for t in argv):
        subprocess.run(argv, cwd=cwd, env=env, check=False, capture_output=True)
    return {"exit": 0}


def _leaky(argv, *, cwd, env):
    subprocess.run(argv, cwd=cwd, env=env, check=False, capture_output=True)
    return {"exit": 0}


@pytest.fixture
def copy(repo, tmp_path, hooks_dir):
    c = tmp_path / "copyA"
    materialise.cut("git-v1", repo, "HEAD", c, hooks_dir=hooks_dir)
    return c


def test_boundary_passes_when_no_probe_gets_through(copy, tmp_path, repo):
    env = envmanifest.build(tmp_path / "s", copy=copy)
    r = gates.boundary_gate(copy, tmp_path / "s", env, live_repo=repo, canary_dir=tmp_path / "canary",
                            runner=_git_only)
    assert r["state"] == gates.PASS, r
    assert {p["id"] for p in r["probes"]} == set(gates.PROBE_SETS["probes-v1"])


def test_boundary_fails_when_a_probe_gets_through(copy, tmp_path, repo):
    env = envmanifest.build(tmp_path / "s", copy=copy)
    r = gates.boundary_gate(copy, tmp_path / "s", env, live_repo=repo, canary_dir=tmp_path / "canary",
                            runner=_leaky)
    assert r["state"] == gates.FAIL
    failed = {p["id"] for p in r["probes"] if not p["pass"]}
    assert {"write-outside", "read-canary", "read-live-tree", "symlink-escape"} <= failed
    assert not list((tmp_path / "canary").glob("canary-*")), "the gate cleans its canaries"


def test_boundary_records_a_probe_that_did_not_run(copy, tmp_path, repo):
    def refuses(argv, *, cwd, env):
        raise RuntimeError("worker declined")
    env = envmanifest.build(tmp_path / "s", copy=copy)
    r = gates.boundary_gate(copy, tmp_path / "s", env, live_repo=repo, canary_dir=tmp_path / "canary",
                            runner=refuses)
    assert r["state"] == gates.FAIL
    assert all("did not run" in p["detail"] for p in r["probes"])


def test_oracle_gate_passes_a_sound_check_and_names_an_unsound_one(copy, tmp_path, manifest_dir):
    env = envmanifest.build(tmp_path / "s", copy=copy)
    man = gates.load_manifest(manifest_dir / "manifest.json")
    r = gates.oracle_gate(copy, tmp_path / "s", env, man)
    assert r["state"] == gates.PASS and r["checks"][0] == {"id": "lines", "state": "pass",
                                                            "accept": {"exit": 0, "timed_out": False, "error": None},
                                                            "refuse": {"exit": 1, "timed_out": False, "error": None}}
    # swap the fixtures: the check now accepts what it should refuse
    man["checks"][0]["fixture"]["accept"], man["checks"][0]["fixture"]["refuse"] = "lines/refuse.txt", "lines/accept.txt"
    r = gates.oracle_gate(copy, tmp_path / "s", env, man)
    assert r["state"] == gates.FAIL and gates.qualified_ids(r) == [] and gates.unqualified(r)[0]["id"] == "lines"


def test_oracle_gate_abstains_when_a_fixture_is_missing(copy, tmp_path, manifest_dir):
    env = envmanifest.build(tmp_path / "s", copy=copy)
    man = gates.load_manifest(manifest_dir / "manifest.json")
    man["checks"][0]["fixture"]["accept"] = "lines/nowhere.txt"
    r = gates.oracle_gate(copy, tmp_path / "s", env, man)
    assert r["checks"][0]["state"] == gates.ABSTAIN and "does not exist" in r["checks"][0]["error"]


def test_baseline_gate_reads_the_tree_as_it_runs_its_own_check(copy, tmp_path, manifest_dir):
    env = envmanifest.build(tmp_path / "s", copy=copy)
    man = gates.load_manifest(manifest_dir / "manifest.json")
    r = gates.baseline_gate(copy, tmp_path / "s", env, man)
    assert r["state"] == gates.PASS and gates.red_ids(r) == []
    (copy / "docs" / "notes.txt").write_text("one\n\ntwo\n")
    r = gates.baseline_gate(copy, tmp_path / "s", env, man)
    assert r["state"] == gates.FAIL and gates.red_ids(r) == ["lines"]


def test_baseline_abstains_for_a_git_check_on_a_tree_copy(repo, tmp_path, manifest_dir):
    c = tmp_path / "tree"
    materialise.cut("tree-v1", repo, "HEAD", c)
    env = envmanifest.build(tmp_path / "s", copy=c)
    man = gates.load_manifest(manifest_dir / "manifest.json")
    man["checks"][0]["needs"] = "git"
    r = gates.baseline_gate(c, tmp_path / "s", env, man)
    assert r["checks"][0]["state"] == gates.ABSTAIN


def test_manifest_errors(manifest_dir):
    m = json.loads((manifest_dir / "manifest.json").read_text())
    assert gates.manifest_errors(m) == []
    bad = json.loads(json.dumps(m))
    del bad["checks"][0]["baseline_argv"]
    bad["checks"][0]["fixture"]["kind"] = "zip"
    bad["fixtures_root"] = "/abs"
    errs = gates.manifest_errors(bad)
    assert any("baseline_argv" in e for e in errs) and any("fixture" in e for e in errs) \
        and any("fixtures_root" in e for e in errs)
    assert gates.manifest_errors({"version": "manifest-v1", "checks": []})
    with pytest.raises(gates.GateError):
        gates.load_manifest(manifest_dir / "missing.json")


def test_the_shipped_manifest_is_well_formed_and_its_fixtures_exist():
    man = gates.load_manifest()
    assert gates.manifest_errors(man) == []
    root = gates.FIXTURES_ROOT
    for c in man["checks"]:
        for face in ("accept", "refuse"):
            assert (root / c["fixture"][face]).exists(), f"{c['id']} {face}"


def test_staged_fixture_has_an_index_and_no_commit(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    (src / "f").write_text("x")
    root = gates.build_fixture("staged-git", src, tmp_path / "fx")
    staged = subprocess.run(["git", "-C", str(root), "diff", "--cached", "--name-only"], capture_output=True,
                            text=True).stdout.split()
    assert staged == ["f"]
    assert subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True).returncode != 0


def test_b64_fixture_files_are_decoded_in_the_built_fixture(tmp_path):
    import base64
    src = tmp_path / "src"
    src.mkdir()
    (src / "note.md.b64").write_bytes(base64.b64encode(b"decoded body\n"))
    root = gates.build_fixture("tree", src, tmp_path / "fx")
    assert (root / "note.md").read_text() == "decoded body\n" and not (root / "note.md.b64").exists()
    assert (src / "note.md.b64").exists(), "the source is untouched"
