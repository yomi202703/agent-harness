import io
import json
import pathlib
import subprocess

import pytest

import dispatch
import launch_claude
import runtimes
import verify
from conftest import b64, git


@pytest.fixture(autouse=True)
def _hermetic(tmp_path, monkeypatch):
    monkeypatch.setattr(runtimes, "STATE_ROOT", tmp_path / "state")
    monkeypatch.setattr(launch_claude, "version", lambda runner=None: "test-cli")


def _shell(argv, *, cwd, env):
    """A qualified worker shell: runs the git probe for real, declines the rest."""
    if any("git rev-parse" in t for t in argv):
        subprocess.run(argv, cwd=cwd, env=env, check=False, capture_output=True)
    return {"exit": 0}


def _result(payload):
    return json.dumps({"type": "result", "is_error": False, "result": json.dumps(payload),
                       "structured_output": payload})


def _worker(answers):
    """A claude-shaped worker: the brief decides the answer."""
    def runner(argv, *, cwd, env, timeout):
        prompt = argv[argv.index("-p") + 1]
        if "Task:" in prompt:
            return 0, _result({"report": "tidied two files"}), ""
        for key, payload in answers.items():
            if key in prompt:
                return 0, _result(payload), ""
        return 0, _result({"none": True}), ""
    return runner


BREAK = {"none": False, "oracle_kind": "check-accepts", "claim": "an empty file passes",
         "stimulus": {"executable": "python3", "argv": ["scripts/check_lines.py", "docs/notes.txt"],
                      "state": [{"verb": "write", "path": "docs/notes.txt", "content_b64": b64("")}]}}
ORACLE_LEAK = dict(BREAK, stimulus=dict(BREAK["stimulus"], expected_exit=0))
NO_CONTROL = {"none": False, "oracle_kind": "guard-passes", "claim": "run.sh lets x through",
              "stimulus": {"executable": "sh", "argv": ["run.sh", "x"]}}


def _run_file(tmp_path, kind="normal", seats=None, control=None):
    run = {"kind": kind, "seats": seats if seats is not None else [
        {"seat": "a", "locus": "verifier", "mode": "mutation-gap", "phase": "pre-fix", "scope": ["scripts"], "budget_s": 60},
        {"seat": "b", "locus": "subject", "mode": "exploratory", "phase": "pre-fix", "class": "odd-filenames",
         "scope": ["docs"], "budget_s": 60},
        {"seat": "c", "locus": "contract", "mode": "mutation-gap", "phase": "pre-fix", "scope": ["."], "budget_s": 60},
    ]}
    if control:
        run["control"] = control
    p = tmp_path / "run.json"
    p.write_text(json.dumps(run))
    return p


def _dispatch(repo, tmp_path, manifest_dir, run_path, worker, **kw):
    out = io.StringIO()
    code = dispatch.dispatch(repo=repo, rev="HEAD", run_path=run_path, runtime_name="claude", dest=tmp_path / "dest",
                             manifest_path=manifest_dir / "manifest.json", live_runner=_shell,
                             worker_shell_runner=_shell, worker_runner=worker, out=out, **kw)
    return code, out.getvalue()


def test_a_normal_run_end_to_end(repo, tmp_path, manifest_dir):
    worker = _worker({"locus `verifier`": BREAK, "locus `subject`": ORACLE_LEAK, "locus `contract`": NO_CONTROL})
    code, text = _dispatch(repo, tmp_path, manifest_dir, _run_file(tmp_path), worker)
    assert code == 0, text
    hdr = json.loads((tmp_path / "dest" / "header.json").read_text())
    assert hdr["header"] == dispatch.HEADER_VERSION and hdr["worker"]["version"] == "test-cli"
    assert hdr["boundary"] == {"runner_profile": "seatbelt-v1", "probe_set": "probes-v1", "runner": "pass", "worker": "pass"}
    assert hdr["manifest"]["checks"] == {"lines": {"self_test": "pass", "baseline": "pass"}}
    assert hdr["qualified"] == ["lines"] and hdr["red"] == []
    rows = verify.rows(tmp_path / "dest" / "ledger.jsonl")
    by = {r["seat"]: r for r in rows}
    assert by["a"]["status"] == "admitted:new" and by["a"]["control_check"] == "lines"
    assert by["a"]["replays"][0]["exit"] == 0 and "stdout_b64" not in by["a"]["replays"][0]
    assert by["b"]["status"] == "malformed:oracle_in_stimulus"
    assert by["c"]["status"] == "unverified:one_sided"
    assert all(r["header"] == hdr_digest for r in rows for hdr_digest in [rows[0]["header"]])
    assert "SEAT: a admitted:new" in text and "COVERAGE: verifier/mutation-gap/pre-fix admitted:new" in text
    assert "LEDGER:" in text
    assert not pathlib.Path(hdr["work_root"]).exists(), "the work root and every copy under it are gone"
    assert not pathlib.Path(hdr["work_root"]).is_relative_to(pathlib.Path.home())
    assert (repo / "docs" / "notes.txt").read_text() == "one\ntwo\nthree\n"


def test_none_and_holes_are_distinct_rows(repo, tmp_path, manifest_dir):
    def worker(argv, *, cwd, env, timeout):
        prompt = argv[argv.index("-p") + 1]
        if "locus `subject`" in prompt:
            return 1, "", "boom"
        return 0, _result({"none": True}), ""
    code, text = _dispatch(repo, tmp_path, manifest_dir, _run_file(tmp_path), worker)
    assert code == 0
    by = {r["seat"]: r for r in verify.rows(tmp_path / "dest" / "ledger.jsonl")}
    assert by["a"]["status"] == "none" and by["b"]["status"] == "hole:exit" and "boom" in by["b"]["detail"]
    assert "HOLES: b" in text


def test_red_baseline_stops_a_normal_run_and_admits_witness_in_diagnostic(repo, tmp_path, manifest_dir):
    (repo / "docs" / "notes.txt").write_text("one\n\ntwo\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "--no-verify", "-m", "red")
    worker = _worker({"locus `verifier`": BREAK})
    code, text = _dispatch(repo, tmp_path, manifest_dir, _run_file(tmp_path), worker)
    assert code == 1 and "RED: baseline red on lines" in text and "diagnostic-on-red" in text
    assert not (tmp_path / "dest" / "ledger.jsonl").exists()
    code, text = _dispatch(repo, tmp_path, manifest_dir, _run_file(tmp_path, kind="diagnostic-on-red"), worker)
    assert code == 0, text
    by = {r["seat"]: r for r in verify.rows(tmp_path / "dest" / "ledger.jsonl")}
    assert by["a"]["status"] == "admitted:witness_of lines"


def test_diagnostic_on_a_green_baseline_is_refused(repo, tmp_path, manifest_dir):
    code, text = _dispatch(repo, tmp_path, manifest_dir, _run_file(tmp_path, kind="diagnostic-on-red"), _worker({}))
    assert code == 1 and "nothing to diagnose" in text


def test_unqualified_oracle_is_named_and_its_seats_unverified(repo, tmp_path, manifest_dir):
    m = json.loads((manifest_dir / "manifest.json").read_text())
    m["checks"][0]["fixture"]["accept"], m["checks"][0]["fixture"]["refuse"] = "lines/refuse.txt", "lines/accept.txt"
    m["checks"].append({"id": "head", "argv": ["python3", "scripts/check_head.py"], "cwd": "{fixture}",
                        "baseline_argv": ["python3", "scripts/check_head.py"], "needs": "git", "reads_history": True,
                        "fixture": {"kind": "committed-git", "accept": "head/accept", "refuse": "head/refuse"}})
    (manifest_dir / "manifest.json").write_text(json.dumps(m))
    # the head check's refuse fixture commits as 'fixture', never 'bad', so it fails its self-test too
    worker = _worker({"locus `verifier`": BREAK})
    code, text = _dispatch(repo, tmp_path, manifest_dir, _run_file(tmp_path), worker)
    assert code == 1 and "UNQUALIFIED: check lines" in text and "UNQUALIFIED: check head" in text
    assert "no oracle passed" in text


def test_unqualified_check_leaves_the_others_running(repo, tmp_path, manifest_dir):
    m = json.loads((manifest_dir / "manifest.json").read_text())
    m["checks"].append({"id": "head", "argv": ["python3", "scripts/check_head.py"], "cwd": "{fixture}",
                        "baseline_argv": ["python3", "scripts/check_head.py"], "needs": "git", "reads_history": True,
                        "fixture": {"kind": "committed-git", "accept": "head/accept", "refuse": "head/refuse"}})
    (manifest_dir / "manifest.json").write_text(json.dumps(m))
    head_break = dict(BREAK, stimulus={"executable": "python3", "argv": ["scripts/check_head.py"]})
    worker = _worker({"locus `verifier`": BREAK, "locus `subject`": head_break})
    code, text = _dispatch(repo, tmp_path, manifest_dir, _run_file(tmp_path), worker)
    assert code == 0, text
    hdr = json.loads((tmp_path / "dest" / "header.json").read_text())
    assert hdr["qualified"] == ["lines"] and hdr["manifest"]["checks"]["head"]["self_test"] == "fail"
    by = {r["seat"]: r for r in verify.rows(tmp_path / "dest" / "ledger.jsonl")}
    assert by["a"]["status"] == "admitted:new" and by["b"]["status"] == "unverified:oracle_unqualified"


def test_paired_trial_runs_the_control_arm(repo, tmp_path, manifest_dir):
    control = {"task": "tidy the docs directory", "scope": ["docs"], "budget_s": 60}
    worker = _worker({"locus `verifier`": BREAK})
    code, text = _dispatch(repo, tmp_path, manifest_dir, _run_file(tmp_path, kind="paired-trial", control=control), worker)
    assert code == 0, text
    rows = verify.rows(tmp_path / "dest" / "ledger.jsonl")
    ctl = [r for r in rows if r["arm"] == "control"]
    assert len(ctl) == 1 and ctl[0]["status"] == "reported" and ctl[0]["report"] == "tidied two files"
    assert "CONTROL: reported" in text


def test_boundary_failure_opens_no_seat(repo, tmp_path, manifest_dir):
    def leaky(argv, *, cwd, env):
        subprocess.run(argv, cwd=cwd, env=env, check=False, capture_output=True)
        return {"exit": 0}
    out = io.StringIO()
    code = dispatch.dispatch(repo=repo, rev="HEAD", run_path=_run_file(tmp_path), runtime_name="claude",
                             dest=tmp_path / "dest", manifest_path=manifest_dir / "manifest.json",
                             live_runner=_shell, worker_shell_runner=leaky, worker_runner=_worker({}), out=out)
    assert code == 1 and "blocked:sandbox" in out.getvalue() and "write-outside" in out.getvalue()
    assert not (tmp_path / "dest" / "ledger.jsonl").exists()


def test_refusals_before_any_copy(repo, tmp_path, manifest_dir):
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"kind": "normal", "seats": []}))
    code, text = _dispatch(repo, tmp_path, manifest_dir, bad, _worker({}))
    assert code == 1 and text.startswith("ERROR:") and "NEXT:" in text
    out = io.StringIO()
    code = dispatch.dispatch(repo=repo, rev="HEAD", run_path=_run_file(tmp_path), runtime_name=None,
                             dest=tmp_path / "dest", manifest_path=manifest_dir / "manifest.json", out=out)
    assert code == 1 and "runtime" in out.getvalue()
    assert not (tmp_path / "dest" / "header.json").exists()


def test_main_runs_the_cli(repo, tmp_path, manifest_dir, monkeypatch, capsys):
    monkeypatch.setattr(dispatch, "dispatch", lambda **kw: 0)
    assert dispatch.main(["--repo", str(repo), "--rev", "HEAD", "--run", str(_run_file(tmp_path)),
                          "--runtime", "claude", "--dest", str(tmp_path / "d")]) == 0
