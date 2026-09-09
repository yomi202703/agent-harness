"""rounds.py / rounds_gate.py: counting, dispositions, brief compaction, gate decisions."""

import io
import json
import os
from pathlib import Path

import pytest

import rounds
import rounds_gate


def seat_file(dest: Path, idx: int, seat: str, findings, ok=True):
    j = {"seat": f"{seat}#{idx}", "runtime": "grok", "ok": ok,
         "error": None if ok else "missing required keys: findings",
         "payload": {"findings": findings} if ok else None, "cost_usd": 1.0}
    (dest / f"{idx:02d}-{seat}.json").write_text(json.dumps(j, ensure_ascii=False), encoding="utf-8")


def finding(line, text, sig="why"):
    return {"assertion": {"type": "text_at", "path": "plan.md", "line": line, "text": text}, "significance": sig}


@pytest.fixture
def loop(tmp_path, monkeypatch):
    home = tmp_path / "home"
    monkeypatch.setattr(rounds, "HOME_STATE", home)
    repo = tmp_path / "repo"; repo.mkdir()
    plan = repo / "plan.md"; plan.write_text("line1\nline2\n", encoding="utf-8")
    brief = tmp_path / "brief.txt"; brief.write_text("Question: audit plan.md", encoding="utf-8")
    monkeypatch.chdir(repo)
    rc = rounds.main(["open", "--plan", str(plan), "--seats", "refuter,coldread", "--brief-file", str(brief)])
    assert rc == 0
    state_dir = rounds.resolve_state_dir(None, str(repo))
    return state_dir, repo


def test_open_registers_cwd_and_count_says_no_round(loop):
    state_dir, repo = loop
    st = rounds.load_state(state_dir)
    line, converged = rounds.count_line(st)
    assert not converged and "DO NOT STOP" in line
    assert str(state_dir) in rounds.load_registry()
    # a subdirectory of the repo resolves to the same loop
    assert rounds.resolve_state_dir(None, str(repo / "sub")) == state_dir


def test_land_counts_per_seat_and_hole_is_not_zero(loop, tmp_path):
    state_dir, repo = loop
    dest = tmp_path / "g1"; dest.mkdir()
    seat_file(dest, 0, "refuter", [finding(3, "a"), finding(5, "b")])
    seat_file(dest, 1, "coldread", [], ok=False)
    rc = rounds.main(["land", "--state", str(state_dir), "--dest", str(dest)])
    assert rc == 1
    st = rounds.load_state(state_dir)
    line, converged = rounds.count_line(st)
    assert not converged and "HOLE" in line or "holes" in line
    assert st["rounds"][0]["seats"]["refuter"]["findings"] == 2
    assert [it["id"] for it in st["rounds"][0]["items"]] == ["r1-refuter-0", "r1-refuter-1"]


def test_zero_from_all_seats_is_converged_and_missing_seat_is_not(loop, tmp_path):
    state_dir, repo = loop
    dest = tmp_path / "g1"; dest.mkdir()
    seat_file(dest, 0, "refuter", [])
    rounds.main(["land", "--state", str(state_dir), "--dest", str(dest)])
    line, converged = rounds.count_line(rounds.load_state(state_dir))
    assert not converged and "holes ['coldread']" in line
    seat_file(dest, 1, "coldread", [])
    rounds.main(["land", "--state", str(state_dir), "--dest", str(dest), "--round", "1"])
    st = rounds.load_state(state_dir)
    line, converged = rounds.count_line(st)
    assert converged and st["status"] == "converged" and len(st["rounds"]) == 1


def test_run_refuses_while_findings_lack_disposition(loop, tmp_path):
    state_dir, repo = loop
    dest = tmp_path / "g1"; dest.mkdir()
    seat_file(dest, 0, "refuter", [finding(3, "a")]); seat_file(dest, 1, "coldread", [])
    rounds.main(["land", "--state", str(state_dir), "--dest", str(dest)])
    with pytest.raises(SystemExit) as e:
        rounds.main(["run", "--state", str(state_dir)])
    assert "r1-refuter-0" in str(e.value)
    with pytest.raises(SystemExit):
        rounds.main(["disposition", "--state", str(state_dir), "--ids", "r1-refuter-0", "--as", "folded", "--note", "  "])
    rounds.main(["disposition", "--state", str(state_dir), "--ids", "r1-refuter-0", "--as", "refuted", "--note", "line 3 says otherwise"])
    assert rounds.open_ids(rounds.load_state(state_dir)) == []


def test_briefs_compact_history_and_keep_refuted(loop, tmp_path):
    state_dir, repo = loop
    for n, items in ((1, [finding(3, "old-a"), finding(4, "old-b")]), (2, [finding(9, "new-c")])):
        dest = tmp_path / f"g{n}"; dest.mkdir()
        seat_file(dest, 0, "refuter", items); seat_file(dest, 1, "coldread", [])
        rounds.main(["land", "--state", str(state_dir), "--dest", str(dest)])
        st = rounds.load_state(state_dir)
        for it in st["rounds"][-1]["items"]:
            rounds.main(["disposition", "--state", str(state_dir), "--ids", it["id"], "--as",
                         "refuted" if it["text"] == "old-b" else "folded", "--note", f"note for {it['text']}"])
    st = rounds.load_state(state_dir)
    briefs = rounds.build_briefs(st, 3)
    assert [b["seat"] for b in briefs] == ["refuter", "coldread"]
    text = briefs[0]["brief"]
    assert text.startswith("Question: audit plan.md")
    assert "round 1: 2 findings (folded 1, refuted 1, owner 0)" in text      # old round collapsed to counts
    assert "'old-a'" not in text and "'old-b'" in text                          # refuted survives compaction
    assert "r2-refuter-0 L9 'new-c' → FOLDED: note for new-c" in text          # last round in full
    assert "findings: []" in text
    # round 1 briefs carry no history block
    assert "Round 1 (" not in rounds.build_briefs(st, 1)[0]["brief"]


def gate_run(monkeypatch, cwd, payload=None):
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(payload or {"cwd": cwd})))
    out = io.StringIO(); err = io.StringIO()
    monkeypatch.setattr("sys.stdout", out); monkeypatch.setattr("sys.stderr", err)
    rc = rounds_gate.main()
    return rc, out.getvalue(), err.getvalue()


def test_gate_is_inert_without_a_loop(tmp_path, monkeypatch):
    monkeypatch.setattr(rounds, "HOME_STATE", tmp_path / "home")
    rc, out, err = gate_run(monkeypatch, str(tmp_path))
    assert rc == 0 and out == "" and err == ""


def test_gate_blocks_open_findings_then_not_zero_then_allows_converged(loop, tmp_path, monkeypatch):
    state_dir, repo = loop
    rc, out, _ = gate_run(monkeypatch, str(repo))
    assert json.loads(out)["decision"] == "block" and "round 1 not run" in json.loads(out)["reason"]
    dest = tmp_path / "g1"; dest.mkdir()
    seat_file(dest, 0, "refuter", [finding(3, "a")]); seat_file(dest, 1, "coldread", [])
    rounds.main(["land", "--state", str(state_dir), "--dest", str(dest)])
    rc, out, _ = gate_run(monkeypatch, str(repo))
    assert "1 without disposition" in json.loads(out)["reason"] and "DO NOT STOP" in json.loads(out)["reason"]
    rounds.main(["disposition", "--state", str(state_dir), "--ids", "r1-refuter-0", "--as", "folded", "--note", "fixed"])
    rc, out, _ = gate_run(monkeypatch, str(repo))
    assert "not zero" in json.loads(out)["reason"] and "rounds.py run" in json.loads(out)["reason"]
    dest2 = tmp_path / "g2"; dest2.mkdir()
    seat_file(dest2, 0, "refuter", []); seat_file(dest2, 1, "coldread", [])
    rounds.main(["land", "--state", str(state_dir), "--dest", str(dest2)])
    rc, out, _ = gate_run(monkeypatch, str(repo))
    assert out == ""


def test_gate_allows_in_flight_and_blocks_dead_dispatch(loop, monkeypatch):
    state_dir, repo = loop
    st = rounds.load_state(state_dir)
    st["in_flight"] = {"round": 1, "pid": os.getpid(), "started": "t", "dest": "x"}
    rounds.save_state(state_dir, st)
    rc, out, _ = gate_run(monkeypatch, str(repo))
    assert out == ""
    st["in_flight"]["pid"] = 999999999
    rounds.save_state(state_dir, st)
    rc, out, _ = gate_run(monkeypatch, str(repo))
    assert "process is gone" in json.loads(out)["reason"]


def test_gate_pause_silences_and_stall_guard_releases_once(loop, monkeypatch):
    state_dir, repo = loop
    monkeypatch.setattr(rounds_gate, "RELEASE_AFTER", 2)
    outs = [gate_run(monkeypatch, str(repo))[1] for _ in range(3)]
    assert outs[0] and outs[1] and outs[2] == ""          # third identical stop is released
    assert rounds.load_state(state_dir)["gate"]["released"] == 1
    assert gate_run(monkeypatch, str(repo))[1]              # re-armed after release
    rounds.main(["pause", "--state", str(state_dir), "--reason", "owner talking"])
    assert gate_run(monkeypatch, str(repo))[1] == ""
    rounds.main(["resume", "--state", str(state_dir)])
    assert gate_run(monkeypatch, str(repo))[1]
    rounds.main(["close", "--state", str(state_dir), "--reason", "done"])
    assert str(state_dir) not in rounds.load_registry()


def test_slug_keeps_non_ascii_stem_readable():
    s = rounds.slug_for(Path("/x/抽出母集団拡張_裁定エスカレーション.md"))
    assert s.startswith("抽出母集団拡張_裁定エスカレーション-") and len(s.split("-")[-1]) == 8
    assert rounds.slug_for(Path("/x/---.md")).startswith("plan-")


def test_add_seat_joins_next_round_without_making_a_hole(loop, tmp_path):
    state_dir, repo = loop
    dest = tmp_path / "g1"; dest.mkdir()
    seat_file(dest, 0, "refuter", []); seat_file(dest, 1, "coldread", [])
    rounds.main(["land", "--state", str(state_dir), "--dest", str(dest)])
    assert rounds.count_line(rounds.load_state(state_dir))[1]
    st = rounds.load_state(state_dir); st["status"] = "open"; rounds.save_state(state_dir, st)
    bf = tmp_path / "b2.txt"; bf.write_text("execute brief", encoding="utf-8")
    rounds.main(["add-seat", "--state", str(state_dir), "--seat", "execute", "--brief-file", str(bf)])
    st = rounds.load_state(state_dir)
    assert st["seats"] == ["refuter", "coldread", "execute"]
    assert rounds.count_line(st)[1]                      # round 1 is still zero, not a hole
    assert [b["seat"] for b in rounds.build_briefs(st, 2)] == ["refuter", "coldread", "execute"]


def test_resumed_brief_carries_diff_and_session_only_for_seats_that_have_one(loop, tmp_path):
    state_dir, repo = loop
    st = rounds.load_state(state_dir)
    # round 1: coldread ran on grok and recorded a session; refuter (opus) did not
    r1 = state_dir / "r1"; r1.mkdir()
    seat_file(r1, 0, "refuter", [finding(1, "line1")])
    seat_file(r1, 1, "coldread", [finding(2, "line2")])
    j = json.loads((r1 / "01-coldread.json").read_text()); j["session_id"] = "sess-cold"
    (r1 / "01-coldread.json").write_text(json.dumps(j))
    # an opus seat resumes too (claude -p --resume, measured 2026-09-02) but gets no grok env
    j = json.loads((r1 / "00-refuter.json").read_text()); j["session_id"] = "sess-ref"; j["runtime"] = "opus"
    (r1 / "00-refuter.json").write_text(json.dumps(j))
    (r1 / "plan.snapshot.md").write_text("line1\nline2\n", encoding="utf-8")
    assert rounds.main(["land", "--state", str(state_dir), "--dest", str(r1), "--round", "1"]) == 1
    assert rounds.main(["disposition", "--state", str(state_dir), "--ids", "r1-refuter-0,r1-coldread-0", "--as", "folded", "--note", "fixed"]) in (0, 1)
    (repo / "plan.md").write_text("line1\nline2 fixed\n", encoding="utf-8")
    st = rounds.load_state(state_dir)
    briefs = rounds.build_briefs(st, 2, state_dir=state_dir, resume=True, compact_percent=35)
    by = {b["seat"]: b for b in briefs}
    assert by["coldread"]["resume"] == "sess-cold"
    assert by["coldread"]["env"] == {"GROK_AUTO_COMPACT_THRESHOLD_PERCENT": "35"}
    assert "+line2 fixed" in by["coldread"]["brief"] and "r1-coldread-0" in by["coldread"]["brief"]
    assert "Question: audit plan.md" not in by["coldread"]["brief"]  # not the full base brief
    assert by["refuter"]["resume"] == "sess-ref" and "env" not in by["refuter"]
    assert "Question: audit plan.md" not in by["refuter"]["brief"]
    # a runtime outside RESUMABLE (codex, unmeasured) records a session id its launcher ignores: fresh form
    st["rounds"][0]["seats"]["refuter"]["runtime"] = "codex"
    by2 = {b["seat"]: b for b in rounds.build_briefs(st, 2, state_dir=state_dir, resume=True, compact_percent=35)}
    assert "resume" not in by2["refuter"] and "Question: audit plan.md" in by2["refuter"]["brief"]
    st["rounds"][0]["seats"]["refuter"]["runtime"] = "opus"
    # without --resume every seat gets the fresh form
    fresh = rounds.build_briefs(st, 2, state_dir=state_dir)
    assert all("resume" not in b for b in fresh)


def test_run_defaults_to_resume_and_fresh_opts_out(monkeypatch):
    # promoted 2026-09-02: resume is the default; --fresh is the explicit opt-out.
    # main() binds cmd_run when it builds the parser, so patching the module
    # attribute captures the parsed namespace without dispatching anything.
    seen = {}
    monkeypatch.setattr(rounds, "cmd_run", lambda a: seen.update(vars(a)) or 0)
    rounds.main(["run"])
    assert seen["resume"] is True and seen["compact_percent"] == 35
    seen.clear(); rounds.main(["run", "--fresh"])
    assert seen["resume"] is False
