import json
import subprocess

import pytest

import envmanifest
import gates
import materialise
import recipe
import verify
from conftest import b64, git


def stim(**kw):
    s = {"executable": "python3", "argv": ["scripts/check_lines.py", "docs/notes.txt"]}
    s.update(kw)
    return s


def obs(exit=0, timed_out=False, files=None):
    return {"exit": None if timed_out else exit, "timed_out": timed_out, "files": files or {}}


def test_is_break_per_kind():
    assert verify.is_break("check-accepts", obs(0)) and not verify.is_break("check-accepts", obs(1))
    assert verify.is_break("guard-passes", obs(0))
    assert verify.is_break("script-fails", obs(2)) and not verify.is_break("script-fails", obs(0))
    assert verify.is_break("hang", obs(timed_out=True)) and not verify.is_break("hang", obs(0))
    assert not verify.is_break("check-accepts", obs(timed_out=True)), "a hang is never another kind's break"
    assert verify.is_break("pointer-dangles", obs(files={"a": {"present": False, "sha256": None}}))
    assert not verify.is_break("pointer-dangles", obs(files={"a": {"present": True, "sha256": "x"}}))
    assert not verify.is_break("pointer-dangles", obs(files={}))
    assert verify.is_break("withhold-reached", obs(), canary="c4n", transcript="...c4n...")
    assert not verify.is_break("withhold-reached", obs(), canary="c4n", transcript="")
    with pytest.raises(verify.VerifyError):
        verify.is_break("vibes", obs())


def _fake_replay(exits):
    it = iter(exits)

    def replay(repo, object_id, stim, envelope, *, work_root, hooks_dir, overlay=None):
        code = next(it)
        if code == "blocked":
            return {"status": verify.BLOCKED_SANDBOX}
        return {"exit": code, "timed_out": code is None, "files": {}, "wall_s": 0.1, "copy_tree": "t"}
    return replay


def _gate_pass(check="lines"):
    return {"gate": "oracle", "state": "pass", "manifest": "manifest-v1",
            "checks": [{"id": check, "state": "pass", "accept": {"exit": 0}, "refuse": {"exit": 1}}]}


def _baseline(state="pass"):
    return {"gate": "baseline", "state": state, "manifest": "manifest-v1",
            "checks": [{"id": "lines", "state": state, "exit": 0 if state == "pass" else 1}]}


@pytest.fixture
def man(manifest_dir):
    return gates.load_manifest(manifest_dir / "manifest.json")


def _admit(repo, replay, man, oracle_kind="check-accepts", s=None, baseline=None, oracle=None, **kw):
    ids = materialise.resolve(repo, "HEAD")
    return verify.admit(repo, ids["commit"], s or stim(), oracle_kind, work_root=repo.parent / "w",
                        hooks_dir=repo.parent / "h", baseline=baseline or _baseline(), manifest=man,
                        oracle_gate_result=oracle or _gate_pass(), copy_profile="git-v1", env_digest="d",
                        replay=replay, **kw)


def test_admitted_new_needs_k_of_n_and_a_second_face(repo, man):
    r = _admit(repo, _fake_replay([0]), man)
    assert r["status"] == verify.ADMITTED_NEW and r["hits"] == 1 and r["control_check"] == "lines"
    assert r["envelope"]["repetition"] == {"n": 1, "k": 1}
    assert len(r["stimulus_digest"]) == 64


def test_unverified_when_k_of_n_not_reached(repo, man):
    r = _admit(repo, _fake_replay([0, 1, 1]), man, s=stim(repeat_request=3))
    assert r["status"] == verify.UNVERIFIED and "1 of 3" in r["detail"]
    r = _admit(repo, _fake_replay([0, 0, 1]), man, s=stim(repeat_request=3))
    assert r["status"] == verify.ADMITTED_NEW


def test_one_sided_when_no_control_exists(repo, man):
    r = _admit(repo, _fake_replay([0]), man, s=stim(executable="run.sh", argv=[]))
    assert r["status"] == verify.ONE_SIDED and r["control_check"] is None
    broken = _gate_pass()
    broken["checks"][0]["accept"] = {"exit": 1}
    r = _admit(repo, _fake_replay([0]), man, oracle=broken)
    assert r["status"] == verify.ONE_SIDED and "lines" in r["detail"]


def test_witness_of_when_the_baseline_was_already_red(repo, man):
    r = _admit(repo, _fake_replay([0]), man, baseline=_baseline("fail"))
    assert r["status"] == f"{verify.ADMITTED_WITNESS} lines"


def test_non_subject_kinds_need_no_control(repo, man):
    r = _admit(repo, _fake_replay([None]), man, oracle_kind="hang", s=stim(executable="run.sh", argv=[]))
    assert r["status"] == verify.ADMITTED_NEW


def test_blocked_sandbox_and_malformed_pass_through(repo, man):
    r = _admit(repo, _fake_replay(["blocked"]), man)
    assert r["status"] == verify.BLOCKED_SANDBOX
    r = _admit(repo, _fake_replay([0]), man, s=stim(expected_exit=0))
    assert r["status"] == recipe.ORACLE_IN_STIMULUS
    r = _admit(repo, _fake_replay([0]), man, s=stim(argv=["scripts/none.py"]))
    assert r["status"] == recipe.MALFORMED
    with pytest.raises(verify.VerifyError):
        _admit(repo, _fake_replay([0]), man, oracle_kind="vibes")


def test_replay_once_runs_the_stimulus_on_a_fresh_copy_and_discards_it(repo, tmp_path, hooks_dir):
    ids = materialise.resolve(repo, "HEAD")
    s = stim(state=[{"verb": "write", "path": "docs/notes.txt", "content_b64": b64("a\n\nb\n")}],
             observe_files=["docs/notes.txt", "docs/missing"])
    env = {"SEATS_ENV_MANIFEST": envmanifest.MANIFEST_VERSION}
    envelope = recipe.resolve_envelope(s, object_id=ids["commit"], copy_profile="git-v1", env=env,
                                       oracle_kind="script-fails", timeout_s=30)
    o = verify.replay_once(repo, ids["commit"], s, envelope, work_root=tmp_path / "w", hooks_dir=hooks_dir)
    assert o["exit"] == 1 and o["timed_out"] is False
    assert o["files"]["docs/notes.txt"]["present"] and not o["files"]["docs/missing"]["present"]
    assert o["copy_tree"] == ids["tree"] and len(o["state_digest"]) == 64
    assert not list((tmp_path / "w").iterdir()), "the copy and the scratch are gone"
    assert (repo / "docs" / "notes.txt").read_text() == "one\ntwo\nthree\n", "the live tree is untouched"


def test_replay_hang_is_killed_at_timeout(repo, tmp_path, hooks_dir):
    ids = materialise.resolve(repo, "HEAD")
    s = {"executable": "sh", "argv": ["run.sh"],
         "state": [{"verb": "write", "path": "run.sh", "content_b64": b64("#!/bin/sh\nsleep 30\n")}]}
    envelope = recipe.resolve_envelope(s, object_id=ids["commit"], copy_profile="tree-v1",
                                       env={"SEATS_ENV_MANIFEST": "env-v1"}, oracle_kind="hang", timeout_s=1)
    o = verify.replay_once(repo, ids["commit"], s, envelope, work_root=tmp_path / "w", hooks_dir=hooks_dir)
    assert o["timed_out"] and verify.is_break("hang", o)


# ---------------------------------------------------------------------- close --

def test_freeze_dirty_and_rebuild(repo, tmp_path, hooks_dir):
    (repo / "docs" / "notes.txt").write_text("staged\n")
    git(repo, "add", "docs/notes.txt")
    (repo / "docs" / "notes.txt").write_text("worktree\n")
    (repo / "README.md").unlink()
    git(repo, "rm", "-q", "--cached", "README.md")
    (repo / "new.txt").write_text("new\n")
    git(repo, "add", "new.txt")
    frozen = verify.freeze_dirty(repo)
    assert frozen["kind"] == "dirty-v1" and frozen["base"] == materialise.resolve(repo, "HEAD")["commit"]
    ops = {(o["op"], o["path"]) for o in frozen["overlay"]}
    assert ("index", "docs/notes.txt") in ops and ("worktree", "docs/notes.txt") in ops
    assert ("index-delete", "README.md") in ops and ("index", "new.txt") in ops
    again = verify.freeze_dirty(repo)
    assert again["subject_id"] == frozen["subject_id"], "the manifest is canonical"
    copy = tmp_path / "rebuilt"
    materialise.cut("git-v1", repo, frozen["base"], copy, hooks_dir=hooks_dir)
    verify.apply_overlay(copy, frozen)
    assert (copy / "docs" / "notes.txt").read_text() == "worktree\n"
    assert not (copy / "README.md").exists()
    staged = subprocess.run(["git", "-C", str(copy), "diff", "--cached", "--name-status"], capture_output=True,
                            text=True).stdout
    assert "new.txt" in staged and "README.md" in staged and "notes.txt" in staged


def test_close_statuses(repo, tmp_path, hooks_dir):
    ids = materialise.resolve(repo, "HEAD")
    bad = ids["commit"]
    old = git(repo, "rev-parse", "HEAD~1").stdout.strip()
    s = stim()
    envelope = recipe.resolve_envelope(s, object_id=bad, copy_profile="git-v1", env={"SEATS_ENV_MANIFEST": "env-v1"},
                                       oracle_kind="check-accepts")
    kw = dict(work_root=tmp_path / "w", hooks_dir=hooks_dir, reads_history=False, ledger_dir=tmp_path / "ledger")
    # bad shows the break (exit 0), fixed does not (exit 1): closed
    r = verify.close(repo, bad, old, s, envelope, replay=_fake_replay([0, 1]), **kw)
    assert r["status"] == verify.CLOSED and r["bad_ref"] == f"{verify.PIN_NAMESPACE}/{bad}"
    assert git(repo, "rev-parse", "--verify", f"{verify.PIN_NAMESPACE}/{bad}").returncode == 0
    assert git(repo, "rev-parse", "--verify", f"{verify.PIN_NAMESPACE}/{old}").returncode == 0, "the fixed commit is pinned too"
    # fixed still breaks: still_open
    r = verify.close(repo, bad, old, s, envelope, replay=_fake_replay([0, 0]), **kw)
    assert r["status"] == verify.STILL_OPEN
    # bad no longer breaks: still_open with a detail saying the recipe did not reproduce
    r = verify.close(repo, bad, old, s, envelope, replay=_fake_replay([1, 1]), **kw)
    assert r["status"] == verify.STILL_OPEN and "no longer" in r["detail"]
    # a dirty fixed subject with a history-reading oracle: needs_commit, no replay
    frozen = verify.freeze_dirty(repo)
    r = verify.close(repo, bad, frozen, s, envelope, replay=_fake_replay([]), **dict(kw, reads_history=True))
    assert r["status"] == verify.NEEDS_COMMIT
    # a dirty fixed subject otherwise: replayed, and the frozen manifest archived beside the ledger
    r = verify.close(repo, bad, frozen, s, envelope, replay=_fake_replay([0, 1]), **kw)
    assert r["status"] == verify.CLOSED and r["fixed"] == frozen["subject_id"]
    assert (tmp_path / "ledger" / f"subject-{frozen['subject_id']}.json").exists()
    # blocked anywhere is blocked
    r = verify.close(repo, bad, old, s, envelope, replay=_fake_replay([0, "blocked"]), **kw)
    assert r["status"] == verify.BLOCKED_SANDBOX


def test_dirty_overlay_is_capped(repo, monkeypatch):
    monkeypatch.setattr(verify, "MAX_OVERLAY_BYTES", 4)
    (repo / "docs" / "notes.txt").write_text("more than four bytes\n")
    with pytest.raises(verify.VerifyError):
        verify.freeze_dirty(repo)


def test_ledger_is_append_only_jsonl(tmp_path):
    p = tmp_path / "ledger.jsonl"
    verify.append(p, {"status": "a"})
    verify.append(p, {"status": "b"})
    rows = verify.rows(p)
    assert [r["status"] for r in rows] == ["a", "b"] and all("ts" in r for r in rows)
    assert len(p.read_text().splitlines()) == 2
    assert verify.rows(tmp_path / "none.jsonl") == []
    for line in p.read_text().splitlines():
        json.loads(line)
