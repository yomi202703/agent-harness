"""rounds.py / rounds_gate.py: counting, dispositions, brief compaction, gate decisions."""

import io
import json
import os
import subprocess
from pathlib import Path

import pytest

import rounds
import rounds_gate


def seat_file(dest: Path, idx: int, seat: str, findings, ok=True, cost=1.0):
    j = {"seat": f"{seat}#{idx}", "runtime": "grok", "ok": ok,
         "error": None if ok else "missing required keys: findings",
         "payload": {"findings": findings} if ok else None, "cost_usd": cost}
    (dest / f"{idx:02d}-{seat}.json").write_text(json.dumps(j, ensure_ascii=False), encoding="utf-8")


def finding(line, text, sig="why"):
    return {"assertion": {"type": "text_at", "path": "plan.md", "line": line, "text": text}, "significance": sig}


_FILLER = "".join(f"filler line {i}\n" for i in range(200))


def padded(*lines):
    """A plan long enough that a one-line change diffs to less than the file.

    That is what every real loop looks like -- measured over the doc-ops loop's
    55 rounds, the diff was a fraction of the plan in 52 of them. The two-line
    fixture is not: any diff of it, headers included, outgrows it, so
    `diff_for_brief` correctly calls every change to it a rewrite. Tests that
    are about the diff plumbing pad the plan so the bound stays out of the way.
    """
    return "".join(l + "\n" for l in lines) + _FILLER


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
    assert "round 1: 2 findings (folded 1, refuted 1, declined 0, owner 0)" in text  # old round collapsed to counts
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
    (r1 / "plan.snapshot.md").write_text(padded("line1", "line2"), encoding="utf-8")
    assert rounds.main(["land", "--state", str(state_dir), "--dest", str(r1), "--round", "1"]) == 1
    assert rounds.main(["disposition", "--state", str(state_dir), "--ids", "r1-refuter-0,r1-coldread-0", "--as", "folded", "--note", "fixed"]) in (0, 1)
    (repo / "plan.md").write_text(padded("line1", "line2 fixed"), encoding="utf-8")
    st = rounds.load_state(state_dir)
    briefs = rounds.build_briefs(st, 2, state_dir=state_dir, resume=True, compact_percent=35)
    by = {b["seat"]: b for b in briefs}
    assert by["coldread"]["resume"] == "sess-cold"
    assert by["coldread"]["env"] == {"GROK_AUTO_COMPACT_THRESHOLD_PERCENT": "35"}
    assert "+line2 fixed" in by["coldread"]["brief"] and "r1-coldread-0" in by["coldread"]["brief"]
    assert "Question: audit plan.md" not in by["coldread"]["brief"]  # not the full base brief
    assert by["refuter"]["resume"] == "sess-ref" and "env" not in by["refuter"]
    assert "Question: audit plan.md" not in by["refuter"]["brief"]
    # a runtime outside RESUMABLE (chatgpt: the desktop app over its debug
    # port, with no session to continue) records a session id its launcher
    # ignores, so that seat still gets the fresh form. codex was the example
    # here until its resume was measured on 2026-09-24.
    st["rounds"][0]["seats"]["refuter"]["runtime"] = "chatgpt"
    by2 = {b["seat"]: b for b in rounds.build_briefs(st, 2, state_dir=state_dir, resume=True, compact_percent=35)}
    assert "resume" not in by2["refuter"] and "Question: audit plan.md" in by2["refuter"]["brief"]
    st["rounds"][0]["seats"]["refuter"]["runtime"] = "opus"
    # without --resume every seat gets the fresh form
    fresh = rounds.build_briefs(st, 2, state_dir=state_dir)
    assert all("resume" not in b for b in fresh)


def test_a_resumable_runtime_with_no_session_id_raises_instead_of_going_cold(loop, tmp_path):
    """Resume is not optional where the runtime table says it is possible.

    Added 2026-09-24. The old code fell back to the digest brief whenever a
    session id was missing, so a launcher that never recorded one re-read the
    whole plan every round and nothing said so -- which is what codex did for
    228 dispatches. A missing id on a resumable runtime is now a fault.
    """
    state_dir, repo = loop
    r1 = state_dir / "r1"; r1.mkdir()
    seat_file(r1, 0, "refuter", [finding(1, "line1")])
    seat_file(r1, 1, "coldread", [finding(2, "line2")])
    # coldread landed on a resumable runtime and recorded no session id
    j = json.loads((r1 / "01-coldread.json").read_text()); j["runtime"] = "codex"
    j.pop("session_id", None)
    (r1 / "01-coldread.json").write_text(json.dumps(j))
    j = json.loads((r1 / "00-refuter.json").read_text()); j["session_id"] = "sess-ref"; j["runtime"] = "opus"
    (r1 / "00-refuter.json").write_text(json.dumps(j))
    (r1 / "plan.snapshot.md").write_text("line1\nline2\n", encoding="utf-8")
    assert rounds.main(["land", "--state", str(state_dir), "--dest", str(r1), "--round", "1"]) == 1
    assert rounds.main(["disposition", "--state", str(state_dir), "--ids", "r1-refuter-0,r1-coldread-0", "--as", "folded", "--note", "fixed"]) in (0, 1)
    st = rounds.load_state(state_dir)
    with pytest.raises(SystemExit) as e:
        rounds.build_briefs(st, 2, state_dir=state_dir, resume=True)
    assert "coldread" in str(e.value) and "session id" in str(e.value)
    # the same seat on a runtime the table calls stateless is not a fault
    st["rounds"][0]["seats"]["coldread"]["runtime"] = "chatgpt"
    rows = rounds.resume_plan(st, 2, True)
    assert rows["coldread"][0] is None and "not resumable" in rows["coldread"][1]
    assert rows["refuter"] == ("sess-ref", "resumed")


def test_fresh_without_a_reason_is_refused(loop):
    state_dir, _ = loop
    with pytest.raises(SystemExit) as e:
        rounds.main(["run", "--state", str(state_dir), "--fresh"])
    assert "--why" in str(e.value)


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


def test_an_unchanged_plan_carries_the_clean_seats_instead_of_re_asking(loop):
    """A round over an unchanged plan must not manufacture holes.

    The resumed brief tells a seat the diff is empty and not to re-read; a
    tooled seat that then answers in one turn is failed as "answered without
    looking". So the seats that were clean come back as holes, a hole is not a
    zero, and the next round is dispatched over the same unchanged plan.
    Measured on the exsource-jev loop, round 25: three of four seats lost this
    way after a round whose only defect was a fifth seat's unparseable reply.
    """
    state_dir, repo = loop
    r1 = state_dir / "r1"; r1.mkdir()
    seat_file(r1, 0, "refuter", [])                 # clean, resumable
    seat_file(r1, 1, "coldread", [], ok=False)      # holed
    j = json.loads((r1 / "00-refuter.json").read_text()); j["session_id"] = "sess-ref"
    (r1 / "00-refuter.json").write_text(json.dumps(j))
    (r1 / "plan.snapshot.md").write_text((repo / "plan.md").read_text(), encoding="utf-8")
    assert rounds.main(["land", "--state", str(state_dir), "--dest", str(r1), "--round", "1"]) == 1
    st = rounds.load_state(state_dir)

    carried = rounds.carried_seats(st, 2, state_dir, resume=True)
    assert list(carried) == ["refuter"] and carried["refuter"]["carried_from"] == 1
    briefs = rounds.build_briefs(st, 2, state_dir=state_dir, resume=True, skip=carried)
    assert [b["seat"] for b in briefs] == ["coldread"]

    # the carried seat is part of round 2 even though it wrote no file, so the
    # round is complete and its zero still counts.
    r2 = state_dir / "r2"; r2.mkdir()
    seat_file(r2, 1, "coldread", [])
    rnd = rounds._land(st, state_dir, r2, 2, carried=carried)
    assert set(rnd["seats"]) == {"refuter", "coldread"}
    line, converged = rounds.count_line(st)
    assert converged and "refuter=carried" in line

    # a seat is carried for an unchanged plan only: one edit and everyone re-reads
    (repo / "plan.md").write_text("line1\nline2 edited\n", encoding="utf-8")
    assert rounds.carried_seats(st, 3, state_dir, resume=True) == {}


def test_a_seat_that_found_something_is_never_carried(loop):
    """A disposition is new information even when the plan text did not move."""
    state_dir, repo = loop
    r1 = state_dir / "r1"; r1.mkdir()
    seat_file(r1, 0, "refuter", [finding(1, "line1")])
    seat_file(r1, 1, "coldread", [])
    for idx, seat, sid in ((0, "refuter", "sess-ref"), (1, "coldread", "sess-cold")):
        f = r1 / f"{idx:02d}-{seat}.json"
        j = json.loads(f.read_text()); j["session_id"] = sid; f.write_text(json.dumps(j))
    (r1 / "plan.snapshot.md").write_text((repo / "plan.md").read_text(), encoding="utf-8")
    assert rounds.main(["land", "--state", str(state_dir), "--dest", str(r1), "--round", "1"]) == 1
    st = rounds.load_state(state_dir)
    assert list(rounds.carried_seats(st, 2, state_dir, resume=True)) == ["coldread"]


def test_a_dispatched_seat_with_an_empty_diff_is_sent_back_to_the_file(loop):
    """Carrying cannot cover a seat whose finding was refuted.

    Its disposition is new, so it is dispatched; the plan text is not, so the
    resumed head's "do not re-read" stands unopposed and a tooled seat that
    obeys is failed as a reply that never looked. The brief has to override it.
    """
    state_dir, repo = loop
    r1 = state_dir / "r1"; r1.mkdir()
    seat_file(r1, 0, "refuter", [finding(1, "line1")])
    seat_file(r1, 1, "coldread", [])
    for idx, seat, sid in ((0, "refuter", "sess-ref"), (1, "coldread", "sess-cold")):
        f = r1 / f"{idx:02d}-{seat}.json"
        j = json.loads(f.read_text()); j["session_id"] = sid; f.write_text(json.dumps(j))
    (repo / "plan.md").write_text(padded("line1", "line2"), encoding="utf-8")
    (r1 / "plan.snapshot.md").write_text((repo / "plan.md").read_text(), encoding="utf-8")
    assert rounds.main(["land", "--state", str(state_dir), "--dest", str(r1), "--round", "1"]) == 1
    # refuted: the finding is answered with evidence and the plan does not move
    assert rounds.main(["disposition", "--state", str(state_dir), "--ids", "r1-refuter-0",
                        "--as", "refuted", "--note", "run.py:1126 says otherwise"]) in (0, 1)
    st = rounds.load_state(state_dir)
    carried = rounds.carried_seats(st, 2, state_dir, resume=True)
    briefs = {b["seat"]: b for b in
              rounds.build_briefs(st, 2, state_dir=state_dir, resume=True, skip=carried)}
    assert list(briefs) == ["refuter"]          # coldread's zero was carried
    assert "has not moved since your last read" in briefs["refuter"]["brief"]
    assert "lands as a hole rather" in briefs["refuter"]["brief"]

    # and when the plan did move, the seat is not told any of that
    (repo / "plan.md").write_text(padded("line1 fixed", "line2"), encoding="utf-8")
    st = rounds.load_state(state_dir)
    b2 = rounds.build_briefs(st, 2, state_dir=state_dir, resume=True)[0]
    assert "has not moved since your last read" not in b2["brief"]
    assert "+line1 fixed" in b2["brief"]


def test_a_round_that_folded_nothing_is_converged_even_though_the_seats_found_things():
    """The fixed point is the plan standing still, not the panel falling silent.

    A seat returns zero when it has nothing to say about the bytes in front of
    it, so any fold writes a diff and hands every already-silent seat something
    new to read. Waiting for all N seats to be silent at once therefore waits
    for a round that folded nothing anyway -- and before `declined` existed,
    the only way to answer a true finding was to fold it, so that round could
    not arrive. This is that round, reported directly."""
    st = {"slug": "s", "seats": ["refuter", "coldread"], "log": [], "rounds": [{
        "n": 1,
        "seats": {"refuter": {"ok": True, "findings": 2}, "coldread": {"ok": True, "findings": 1}},
        "items": [
            {"id": "r1-refuter-0", "disposition": {"as": "declined", "note": "n" * 50}},
            {"id": "r1-refuter-1", "disposition": {"as": "refuted", "note": "line 3 says otherwise"}},
            {"id": "r1-coldread-0", "disposition": {"as": "declined", "note": "n" * 50}},
        ]}]}
    line, stop = rounds.count_line(st)
    assert stop, line
    assert "0 folded" in line and "2 declined" in line and "1 refuted" in line
    assert "the plan did not move" in line
    # and it is not dressed up as the clean zero: three findings really were raised
    assert "3 findings" in line and "0 findings from all" not in line


def test_one_fold_is_still_not_zero_so_the_loop_runs_again():
    """A fold moved the plan, so every seat's previous zero is stale. Exactly
    the case the fixed point above must not swallow."""
    st = {"slug": "s", "seats": ["refuter"], "log": [], "rounds": [{
        "n": 4,
        "seats": {"refuter": {"ok": True, "findings": 2}},
        "items": [
            {"id": "r4-refuter-0", "disposition": {"as": "folded", "note": "rewrote phase 2"}},
            {"id": "r4-refuter-1", "disposition": {"as": "declined", "note": "n" * 50}},
        ]}]}
    line, stop = rounds.count_line(st)
    assert not stop and "1 folded" in line and "DO NOT STOP" in line


def test_an_owner_item_stops_the_loop_instead_of_sending_it_back_to_grind():
    """The loop can neither fold nor refute a question only the owner can
    close, so telling the session DO NOT STOP there is telling it to grind on
    something no round can move. It stops, under its own sentence, so the trail
    never confuses waiting for a person with having converged."""
    st = {"slug": "s", "seats": ["refuter"], "log": [], "rounds": [{
        "n": 2,
        "seats": {"refuter": {"ok": True, "findings": 2}},
        "items": [
            {"id": "r2-refuter-0", "disposition": {"as": "owner", "note": "two survivable layouts"}},
            {"id": "r2-refuter-1", "disposition": {"as": "refuted", "note": "measured otherwise"}},
        ]}]}
    line, stop = rounds.count_line(st)
    assert stop and "STOP AND ASK THE OWNER" in line
    assert "converged" not in line          # stopping is not converging
    assert "1 waiting on the owner" in line


def test_declined_needs_a_note_that_names_the_risk(loop, tmp_path):
    """`declined` is the one disposition that closes a true finding while
    changing nothing, so the note is the entire record of what was traded. A
    bare verdict would make the cheapest disposition also the least accountable
    -- which is how the loop would converge by giving up rather than by
    settling."""
    state_dir, repo = loop
    dest = tmp_path / "g1"; dest.mkdir()
    seat_file(dest, 0, "refuter", [finding(3, "a")]); seat_file(dest, 1, "coldread", [])
    rounds.main(["land", "--state", str(state_dir), "--dest", str(dest)])
    with pytest.raises(SystemExit) as e:
        rounds.main(["disposition", "--state", str(state_dir), "--ids", "r1-refuter-0",
                     "--as", "declined", "--note", "not worth it"])
    assert "risk" in str(e.value)
    rounds.main(["disposition", "--state", str(state_dir), "--ids", "r1-refuter-0", "--as", "declined",
                 "--note", "accepts that a hand-edited log line passes; the check would cost 40 lines"])
    assert rounds.open_ids(rounds.load_state(state_dir)) == []


def test_declined_survives_compaction_carrying_the_terms_for_reopening(loop, tmp_path):
    """A declined seat was right and will raise it again unless it is told what
    would change the answer. Collapsing it to a count is worse than collapsing
    a refuted one: the seat has no reason to believe it was heard."""
    state_dir, repo = loop
    for n, items in ((1, [finding(3, "old-a")]), (2, [finding(9, "new-c")])):
        dest = tmp_path / f"g{n}"; dest.mkdir()
        seat_file(dest, 0, "refuter", items); seat_file(dest, 1, "coldread", [])
        rounds.main(["land", "--state", str(state_dir), "--dest", str(dest)])
        st = rounds.load_state(state_dir)
        for it in st["rounds"][-1]["items"]:
            rounds.main(["disposition", "--state", str(state_dir), "--ids", it["id"], "--as", "declined",
                         "--note", "accepts a log line a person could forge; the check costs 40 lines"])
    text = rounds.build_briefs(rounds.load_state(state_dir), 3)[0]["brief"]
    assert "declined in earlier rounds" in text
    assert "'old-a'" in text                                   # the item itself, not just a count
    assert "declined 1" in text                                # and the round's counts carry it
    assert "cheaper" in text or "costs less" in text           # the terms for reopening it


def test_run_refuses_over_a_phase_past_the_cap_so_shrinking_is_a_step_not_a_habit(loop, tmp_path):
    """The loop's only actor folds findings in; nothing ever took anything out,
    so the draft could only grow and each round's surface with it. The cap is
    grill-plan's split trigger, and a trigger nothing pulls is the one that was
    missing for 54 rounds and 420 folds."""
    state_dir, repo = loop
    plan = repo / "plan.md"
    head = "### Phase 2: enormous\n"
    big = "y" * 79 + "\n"                    # 80 bytes a line, the corpus density
    plan.write_text("### Phase 1: fine\n" + "x\n" * 10
                    + head + big * 400, encoding="utf-8")
    with pytest.raises(SystemExit) as e:
        rounds.main(["run", "--state", str(state_dir)])
    msg = str(e.value)
    # heading + 400 lines of 80 bytes, less the file's trailing newline, which
    # is not part of the last phase.
    size = len((head + big * 400).rstrip("\n").encode("utf-8"))
    assert "Phase 2: enormous" in msg and f"{size} bytes" in msg
    assert size > rounds.PHASE_BYTE_CAP
    assert "Phase 1" not in msg                      # only what is over the cap
    assert "split" in msg


def test_the_cap_counts_bytes_so_a_short_phase_of_long_lines_is_caught(tmp_path):
    """The reason the cap is bytes (owner ruling 2026-10-01). Measured the
    same day over n=21 plans carrying phases, each plan's largest ran from 52
    to 500 bytes a line, and grill-question-ledger.md held 36,987 bytes in a
    74-line phase -- 126 lines inside the old cap and bigger than every phase
    the old cap ever refused but two."""
    p = tmp_path / "plan.md"
    p.write_text("### Phase 1: dense\n" + ("z" * 2000 + "\n") * 20,
                 encoding="utf-8")
    over = rounds.oversized_phases(p)
    assert [h for h, _ in over] == ["### Phase 1: dense"]
    assert over[0][1] > rounds.PHASE_BYTE_CAP
    # 21 lines: the old 200-line cap had no opinion on this file at all.
    assert p.read_text(encoding="utf-8").count("\n") == 21


def test_the_cap_counts_utf8_bytes_not_characters(tmp_path):
    """Bytes rather than characters because the reviewer is a model and what
    it pays is tokens: Japanese is about one token a character and three
    UTF-8 bytes, English about four characters a token and four bytes, so
    bytes track tokens across both and characters do not."""
    p = tmp_path / "plan.md"
    body = "日本語" * 2000                  # 6,000 characters, 18,000 bytes
    p.write_text(f"### Phase 1: 日本語\n{body}\n", encoding="utf-8")
    over = rounds.oversized_phases(p)
    assert len(over) == 1
    assert over[0][1] > rounds.PHASE_BYTE_CAP > len(body)


def test_the_cap_has_no_opinion_about_a_document_that_is_not_a_phased_plan(tmp_path):
    """This ledger audits whatever it is pointed at. A long document with no
    `### Phase` heading is not a grill-plan draft, and refusing it would be the
    instrument inventing a rule about someone else's file."""
    p = tmp_path / "notes.md"
    p.write_text("# notes\n" + "z\n" * 5000, encoding="utf-8")
    assert rounds.oversized_phases(p) == []


def test_an_owner_item_stops_the_loop_even_on_a_round_that_folded_something():
    """The one case the first cut of this got wrong.

    A round can both move the plan and raise a question only the owner can
    close. Reporting that as "DO NOT STOP" buries the owner's item under the
    folds: the session dispatches again, the seat re-raises it against a plan
    that has changed underneath it, and the question never actually gets asked.
    Real instance: doc-ops round 54, where two mechanical omissions were folded
    in the same round that five seats independently found the gate's trigger
    unworkable -- a design split, not a defect with one correct fix."""
    st = {"slug": "s", "seats": ["coldread", "attacker"], "log": [], "rounds": [{
        "n": 54,
        "seats": {"coldread": {"ok": True, "findings": 2},
                  "attacker": {"ok": True, "findings": 1}},
        "items": [
            {"id": "r54-coldread-0", "disposition": {"as": "folded", "note": "added the target"}},
            {"id": "r54-coldread-1", "disposition": {"as": "folded", "note": "fixed the count"}},
            {"id": "r54-attacker-0", "disposition": {"as": "owner", "note": "two survivable gates"}},
        ]}]}
    line, stop = rounds.count_line(st)
    assert stop and "STOP AND ASK THE OWNER" in line, line
    assert "2 folded" in line, line
    assert "1 waiting on the owner" in line, line
    assert "DO NOT STOP" not in line, line
    assert "converged" not in line, line


def _reg(tmp_path, rows):
    """A registry with `rows` = {state_dir_name: (cwd, status or None[, pane])}.

    status None writes no rounds.json at all, which is the unreadable case."""
    reg = {}
    for name, row in rows.items():
        cwd, status = row[0], row[1]
        pane = row[2] if len(row) > 2 else None
        d = tmp_path / name
        d.mkdir()
        if status is not None:
            (d / rounds.STATE_FILE).write_text(
                json.dumps({"slug": name, "status": status, "pane": pane,
                            "seats": [], "rounds": [], "log": []}),
                encoding="utf-8")
        reg[str(d)] = {"cwd": str(cwd), "plan": str(cwd / f"{name}.md"), "pane": pane}
    return reg


def test_a_bare_call_refuses_when_two_open_loops_share_one_repo(tmp_path, monkeypatch):
    """The false green this closes.

    A repo that has audited more than one plan carries one registry row per
    plan, all naming the repo root, and the deepest-root tie-break cannot
    separate them. Measured 2026-09-24 in ~/harness/agent-harness: six rows
    shared that root and the bare call returned `herdr-ops-skill`, converged
    weeks earlier, so `count` printed a well-formed green line about a loop the
    session was not working on."""
    repo = tmp_path / "repo"; repo.mkdir()
    reg = _reg(tmp_path, {"alpha": (repo, "open"), "beta": (repo, "open")})
    monkeypatch.setattr(rounds, "load_registry", lambda: reg)
    with pytest.raises(SystemExit) as e:
        rounds.resolve_state_dir(None, str(repo))
    msg = str(e.value)
    assert "2 open loops" in msg
    assert "--state" in msg and "alpha" in msg and "beta" in msg


def test_a_bare_call_takes_the_one_open_loop_over_the_converged_ones(tmp_path, monkeypatch):
    """Sharing a root is normal; every previous plan this repo audited leaves a
    row behind. Refusing whenever a root is shared would make the bare form
    useless in exactly the repos that use the instrument most, so a closed loop
    simply is not what a bare call is asking about."""
    repo = tmp_path / "repo"; repo.mkdir()
    reg = _reg(tmp_path, {"done1": (repo, "closed"), "live": (repo, "open"),
                          "done2": (repo, "closed"), "broken": (repo, None)})
    monkeypatch.setattr(rounds, "load_registry", lambda: reg)
    assert rounds.resolve_state_dir(None, str(repo)).name == "live"


def test_a_deeper_root_still_wins_before_status_is_consulted(tmp_path, monkeypatch):
    """A loop opened in a subdirectory is about that subdirectory, and that is
    true whether or not the outer loop is still open."""
    outer = tmp_path / "repo"; (outer / "sub").mkdir(parents=True)
    reg = _reg(tmp_path, {"outer": (outer, "open"), "inner": (outer / "sub", "closed")})
    monkeypatch.setattr(rounds, "load_registry", lambda: reg)
    assert rounds.resolve_state_dir(None, str(outer / "sub")).name == "inner"


def _round1(state_dir, repo, snapshot):
    """Land a round 1 for the `loop` fixture's two seats, with `snapshot` as
    the text each of them is taken to have read."""
    r1 = state_dir / "r1"; r1.mkdir()
    seat_file(r1, 0, "refuter", [finding(1, "line1")])
    seat_file(r1, 1, "coldread", [finding(2, "line2")])
    for idx, seat in ((0, "refuter"), (1, "coldread")):
        f = r1 / f"{idx:02d}-{seat}.json"
        j = json.loads(f.read_text()); j["session_id"] = f"sess-{seat}"; f.write_text(json.dumps(j))
    (r1 / "plan.snapshot.md").write_text(snapshot, encoding="utf-8")
    assert rounds.main(["land", "--state", str(state_dir), "--dest", str(r1), "--round", "1"]) == 1
    rounds.main(["disposition", "--state", str(state_dir),
                 "--ids", "r1-refuter-0,r1-coldread-0", "--as", "folded", "--note", "fixed"])
    return r1


def test_a_diff_larger_than_the_plan_is_replaced_by_read_it_whole(loop):
    """Round 55 of the doc-ops loop moved 4663 lines of validation out of the
    plan into Target files. The diff was 345,423 characters against a plan of
    116,426 -- 2.97x the file it described. A pointer that costs more than the
    thing it points into is not worth sending."""
    state_dir, repo = loop
    _round1(state_dir, repo, padded("line1", "line2"))
    # the plan is rewritten: nothing of the old text survives
    (repo / "plan.md").write_text(
        "".join(f"a wholly different line {i}\n" for i in range(200)), encoding="utf-8")
    st = rounds.load_state(state_dir)
    b = {x["seat"]: x for x in rounds.build_briefs(st, 2, state_dir=state_dir, resume=True)}
    for seat in ("refuter", "coldread"):
        brief = b[seat]["brief"]
        assert "the draft was rewritten since your last read" in brief
        assert "this overrides any line above" in brief
        assert "filler line 0" not in brief      # no hunks at all
    # and the ledger is still there: the seat is told what happened to its finding
    assert "r1-coldread-0" in b["coldread"]["brief"]


def test_a_diff_smaller_than_the_plan_is_still_sent_as_hunks(loop):
    """The bound is for the pathological case. 52 of the doc-ops loop's 55
    rounds sit well under it and must be untouched."""
    state_dir, repo = loop
    _round1(state_dir, repo, padded("line1", "line2"))
    (repo / "plan.md").write_text(padded("line1", "line2 fixed"), encoding="utf-8")
    st = rounds.load_state(state_dir)
    brief = rounds.build_briefs(st, 2, state_dir=state_dir, resume=True)[0]["brief"]
    assert "+line2 fixed" in brief
    assert "the draft was rewritten" not in brief


def test_a_seat_that_cannot_open_the_tree_is_sent_no_plan_diff(loop, monkeypatch):
    """`outside` carries `tools: web` and `withhold: the repository tree`. Round
    55 sent it 345,423 characters of diff on top of its own material; the
    dispatch timed out at 900s having answered nothing, and landed as a hole."""
    state_dir, repo = loop
    st = rounds.load_state(state_dir)
    st["seats"] = ["coldread", "outside"]
    st["briefs"]["outside"] = "You have web access and nothing else."
    rounds.save_state(state_dir, st)
    r1 = state_dir / "r1"; r1.mkdir()
    seat_file(r1, 0, "coldread", [finding(2, "line2")])
    seat_file(r1, 1, "outside", [finding(3, "a claim about the world")])
    j = json.loads((r1 / "00-coldread.json").read_text())
    j["session_id"] = "sess-cold"
    (r1 / "00-coldread.json").write_text(json.dumps(j))
    # chatgpt is the desktop app over its debug port: no session to continue,
    # so `outside` takes the stateless path every round
    j = json.loads((r1 / "01-outside.json").read_text())
    j["runtime"] = "chatgpt"
    (r1 / "01-outside.json").write_text(json.dumps(j))
    (r1 / "plan.snapshot.md").write_text(padded("line1", "line2"), encoding="utf-8")
    assert rounds.main(["land", "--state", str(state_dir), "--dest", str(r1), "--round", "1"]) == 1
    rounds.main(["disposition", "--state", str(state_dir),
                 "--ids", "r1-coldread-0,r1-outside-0", "--as", "folded", "--note", "fixed"])
    (repo / "plan.md").write_text(padded("line1", "line2 fixed"), encoding="utf-8")
    st = rounds.load_state(state_dir)
    b = {x["seat"]: x for x in rounds.build_briefs(st, 2, state_dir=state_dir, resume=True)}

    out = b["outside"]["brief"]
    assert "+line2 fixed" not in out                      # no hunks
    assert "read the CURRENT plan file" not in out        # no impossible instruction
    assert "judge the material in this brief" in out      # the rules it can follow
    assert "r1-outside-0" in out                          # but it still gets the ledger
    assert out.startswith("You have web access and nothing else.")

    # the seat that can open the tree is unaffected
    assert "+line2 fixed" in b["coldread"]["brief"]
    assert "read the CURRENT plan file" in b["coldread"]["brief"]


def test_an_unknown_seat_keeps_its_diff_rather_than_losing_it_silently(loop):
    """A catalogue row that is missing or unparseable must not strip a seat's
    diff: a seat quietly briefed on nothing returns zero, and a zero bought
    that way is indistinguishable from convergence."""
    state_dir, repo = loop
    rounds._SEAT_ROWS = None
    assert rounds.reads_tree("no-such-seat-in-the-catalogue") is True


# --- two plans audited at once in one repo (2026-09-30) --------------------
# The registry is keyed by cwd, so both rows name the repo root and cwd cannot
# separate them: what differs is the session. Measured in ~/harness/agent-harness
# with exsource-jev converged and a sibling session's loop open on the same root
# -- the converged loop's own session was blocked by rounds_gate on the sibling's
# round 1, every stop, because the sole-open-loop tie-break resolved to the
# stranger. grill already keys its slot table on HERDR_PANE_ID; seats now does too.

def test_this_panes_loop_wins_over_a_sibling_sessions_open_one(tmp_path, monkeypatch):
    repo = tmp_path / "repo"; repo.mkdir()
    reg = _reg(tmp_path, {"mine": (repo, "converged", "pane-A"),
                          "theirs": (repo, "open", "pane-B")})
    monkeypatch.setattr(rounds, "load_registry", lambda: reg)
    monkeypatch.setenv("HERDR_PANE_ID", "pane-A")
    assert rounds.resolve_state_dir(None, str(repo)).name == "mine"


def test_a_pane_with_no_loop_of_its_own_still_gets_the_open_one(tmp_path, monkeypatch):
    # The fallback must not become "no loop here": a session that did not open
    # anything is still working in this repo.
    repo = tmp_path / "repo"; repo.mkdir()
    reg = _reg(tmp_path, {"mine": (repo, "converged", "pane-A"),
                          "theirs": (repo, "open", "pane-B")})
    monkeypatch.setattr(rounds, "load_registry", lambda: reg)
    monkeypatch.setenv("HERDR_PANE_ID", "pane-C")
    assert rounds.resolve_state_dir(None, str(repo)).name == "theirs"


def test_rows_without_a_pane_resolve_exactly_as_before(tmp_path, monkeypatch):
    # Every loop opened before this change has no pane. None of them may move.
    repo = tmp_path / "repo"; repo.mkdir()
    reg = _reg(tmp_path, {"done": (repo, "closed"), "live": (repo, "open")})
    monkeypatch.setattr(rounds, "load_registry", lambda: reg)
    monkeypatch.setenv("HERDR_PANE_ID", "pane-A")
    assert rounds.resolve_state_dir(None, str(repo)).name == "live"


def test_two_open_loops_from_one_pane_are_still_refused(tmp_path, monkeypatch):
    # The ambiguity the refusal exists for is unchanged when both are this
    # pane's: a session with two open loops on one root must name which.
    repo = tmp_path / "repo"; repo.mkdir()
    reg = _reg(tmp_path, {"alpha": (repo, "open", "pane-A"),
                          "beta": (repo, "open", "pane-A")})
    monkeypatch.setattr(rounds, "load_registry", lambda: reg)
    monkeypatch.setenv("HERDR_PANE_ID", "pane-A")
    with pytest.raises(SystemExit) as e:
        rounds.resolve_state_dir(None, str(repo))
    assert "2 open loops" in str(e.value)


def test_pane_id_is_none_outside_herdr(monkeypatch):
    monkeypatch.delenv("HERDR_PANE_ID", raising=False)
    assert rounds.pane_id() is None
    monkeypatch.setenv("HERDR_PANE_ID", "")
    assert rounds.pane_id() is None


def test_gate_does_not_hold_a_session_for_another_panes_loop(tmp_path, monkeypatch):
    """The block that produced this test.

    exsource-jev had converged and its own session could not stop: a sibling
    session had opened a second loop on the same repo root minutes earlier, the
    sole-open-loop tie-break resolved to that one, and every stop came back
    "round 1 not run" about a plan this session must not touch. Driving it would
    have spent the owner's budget on another session's audit.
    """
    monkeypatch.setattr(rounds, "HOME_STATE", tmp_path / "home")
    repo = tmp_path / "repo"; repo.mkdir()
    theirs = tmp_path / "theirs"; theirs.mkdir()
    (theirs / rounds.STATE_FILE).write_text(json.dumps({
        "slug": "theirs", "status": "open", "pane": "pane-B", "seats": [],
        "rounds": [], "log": [], "in_flight": None}), encoding="utf-8")
    reg = {str(theirs): {"cwd": str(repo), "plan": str(repo / "theirs.md"),
                         "pane": "pane-B"}}
    monkeypatch.setattr(rounds, "load_registry", lambda: reg)

    monkeypatch.setenv("HERDR_PANE_ID", "pane-B")          # its own session
    rc, out, _ = gate_run(monkeypatch, str(repo))
    assert rc == 0 and "round 1 not run" in out            # still held, correctly

    monkeypatch.setenv("HERDR_PANE_ID", "pane-A")          # the bystander
    rc, out, err = gate_run(monkeypatch, str(repo))
    assert rc == 0 and out == "" and err == ""


def test_gate_still_holds_a_loop_that_records_no_pane(tmp_path, monkeypatch):
    # Loops opened before panes were recorded must not become unenforceable.
    monkeypatch.setattr(rounds, "HOME_STATE", tmp_path / "home")
    repo = tmp_path / "repo"; repo.mkdir()
    old = tmp_path / "old"; old.mkdir()
    (old / rounds.STATE_FILE).write_text(json.dumps({
        "slug": "old", "status": "open", "seats": [], "rounds": [], "log": [],
        "in_flight": None}), encoding="utf-8")
    reg = {str(old): {"cwd": str(repo), "plan": str(repo / "old.md")}}
    monkeypatch.setattr(rounds, "load_registry", lambda: reg)
    monkeypatch.setenv("HERDR_PANE_ID", "pane-A")
    rc, out, _ = gate_run(monkeypatch, str(repo))
    assert rc == 0 and "round 1 not run" in out


# --- the surface the panel reads (2026-10-01) -------------------------------
# `count_line` answers "did the plan move". Nothing answered "how big is it now"
# or "is the panel finding defects in the plan or in last round's repairs", and
# without those two a reachable convergence condition cannot be told from an
# unreachable one. The owner asked why the audit was looping; the loop's own
# record answered it and no line anywhere printed either figure.

def test_surface_line_reports_growth_and_whose_text_the_findings_quote(loop, tmp_path):
    """Measured 2026-10-01 on the exsource-jev loop, 65 rounds: the plan went
    from 1049 lines to 2274 with the per-phase cap, 200 lines then, satisfied the whole
    way, because the cap bounds each phase's shape and says nothing about the
    surface a reviewer reads. Of the 171 findings its cold rounds 59-65 returned,
    98 quote text that did not exist when it last converged at round 58."""
    state_dir, repo = loop
    d1 = tmp_path / "g1"; d1.mkdir()
    (d1 / "plan.snapshot.md").write_text(padded("alpha", "beta"), encoding="utf-8")
    seat_file(d1, 0, "refuter", [finding(1, "alpha")]); seat_file(d1, 1, "coldread", [])
    rounds.main(["land", "--state", str(state_dir), "--dest", str(d1)])
    line = rounds.surface_line(rounds.load_state(state_dir))
    assert "plan 202 lines" in line
    # round 1 has nothing to compare against, so it reports the size and stops
    assert "since round" not in line and "quote text" not in line

    d2 = tmp_path / "g2"; d2.mkdir()
    (d2 / "plan.snapshot.md").write_text(
        padded("alpha", "beta", "gamma, which round 1's fold added"), encoding="utf-8")
    seat_file(d2, 0, "refuter",
              [finding(3, "gamma, which round 1's fold added"), finding(1, "alpha")])
    seat_file(d2, 1, "coldread", [])
    rounds.main(["land", "--state", str(state_dir), "--dest", str(d2), "--round", "2"])
    line = rounds.surface_line(rounds.load_state(state_dir))
    assert "plan 203 lines" in line
    assert "+1 since round 1" in line
    assert "1 of 2 findings quote text round 1 did not have (50%)" in line


def test_surface_line_is_silent_rather_than_measuring_the_wrong_document(loop, tmp_path):
    """No snapshot means no measurement, and no measurement prints nothing.

    A round landed by hand, or one from before snapshots were kept, has nothing
    to compare against. Falling back to the live plan file would state a number
    about a document those seats never read.
    """
    state_dir, repo = loop
    assert rounds.surface_line(rounds.load_state(state_dir)) is None   # no round yet
    d1 = tmp_path / "g1"; d1.mkdir()                                   # no plan.snapshot.md
    seat_file(d1, 0, "refuter", [finding(1, "alpha")]); seat_file(d1, 1, "coldread", [])
    rounds.main(["land", "--state", str(state_dir), "--dest", str(d1)])
    assert rounds.surface_line(rounds.load_state(state_dir)) is None


# --- the verifier's verdicts reach the loop ---------------------------------


def ledger_file(dest: Path, verdicts: dict):
    """The ledger dispatch writes beside the seat files, keyed instance|index."""
    (dest / "ledger.json").write_text(
        json.dumps({"run": "t", "verdicts": {
            k: {"verdict": v, "root": "/r", "rev": "abc", "detail": {}, "ms": 1}
            for k, v in verdicts.items()}}),
        encoding="utf-8")


def test_read_verdicts_joins_the_ledger_and_tolerates_its_absence(tmp_path):
    dest = tmp_path / "g1"; dest.mkdir()
    assert rounds.read_verdicts(dest) == {}
    ledger_file(dest, {"refuter#0|0": "refuted"})
    assert rounds.read_verdicts(dest)["refuter#0|0"]["verdict"] == "refuted"
    (dest / "ledger.json").write_text("not json", encoding="utf-8")
    assert rounds.read_verdicts(dest) == {}


def test_a_landed_finding_carries_the_verdict_the_verifier_gave_it(loop, tmp_path):
    state_dir, repo = loop
    dest = tmp_path / "g1"; dest.mkdir()
    seat_file(dest, 0, "refuter", [finding(3, "a"), finding(5, "b")])
    seat_file(dest, 1, "coldread", [finding(7, "c")])
    ledger_file(dest, {"refuter#0|0": "refuted",
                       "refuter#0|1": "held",
                       "coldread#1|0": "malformed:text_multiline"})
    rounds.main(["land", "--state", str(state_dir), "--dest", str(dest)])
    st = rounds.load_state(state_dir)
    got = {it["id"]: it["verdict"] for it in st["rounds"][0]["items"]}
    assert got == {"r1-refuter-0": "refuted", "r1-refuter-1": "held",
                   "r1-coldread-0": "malformed:text_multiline"}
    # The families are on the count line, where the session chooses what to do.
    line, _ = rounds.count_line(st)
    assert "verifier:" in line
    assert "refuted 1" in line and "held 1" in line and "malformed 1" in line


def test_folding_a_refuted_finding_is_refused_and_names_it(loop, tmp_path):
    state_dir, repo = loop
    dest = tmp_path / "g1"; dest.mkdir()
    seat_file(dest, 0, "refuter", [finding(3, "a")])
    seat_file(dest, 1, "coldread", [])
    ledger_file(dest, {"refuter#0|0": "refuted"})
    rounds.main(["land", "--state", str(state_dir), "--dest", str(dest)])
    with pytest.raises(SystemExit) as exc:
        rounds.main(["disposition", "--state", str(state_dir),
                     "--ids", "r1-refuter-0", "--as", "folded",
                     "--note", "applied the correction"])
    msg = str(exc.value)
    assert "r1-refuter-0" in msg
    assert "refuted" in msg and "--despite-verdict" in msg
    # Nothing was written: the item is still open.
    assert rounds.open_ids(rounds.load_state(state_dir)) == ["r1-refuter-0"]


def test_a_refuted_finding_folds_with_a_stated_reason_that_is_recorded(loop, tmp_path):
    state_dir, repo = loop
    dest = tmp_path / "g1"; dest.mkdir()
    seat_file(dest, 0, "refuter", [finding(3, "a")])
    seat_file(dest, 1, "coldread", [])
    ledger_file(dest, {"refuter#0|0": "refuted"})
    rounds.main(["land", "--state", str(state_dir), "--dest", str(dest)])
    rc = rounds.main(["disposition", "--state", str(state_dir),
                      "--ids", "r1-refuter-0", "--as", "folded",
                      "--note", "applied the correction",
                      "--despite-verdict", "the seat quoted the line loosely; "
                      "the defect it names is real at plan.md:3"])
    assert rc == 0
    it = rounds.load_state(state_dir)["rounds"][0]["items"][0]
    assert it["disposition"]["as"] == "folded"
    assert "quoted the line loosely" in it["disposition"]["despite_verdict"]
    assert it["disposition"]["verdict_was"] == "refuted"


def test_a_held_finding_folds_with_no_flag_at_all(loop, tmp_path):
    state_dir, repo = loop
    dest = tmp_path / "g1"; dest.mkdir()
    seat_file(dest, 0, "refuter", [finding(3, "a")])
    seat_file(dest, 1, "coldread", [])
    ledger_file(dest, {"refuter#0|0": "held"})
    rounds.main(["land", "--state", str(state_dir), "--dest", str(dest)])
    assert rounds.main(["disposition", "--state", str(state_dir),
                        "--ids", "r1-refuter-0", "--as", "folded",
                        "--note", "applied the correction"]) == 0


def test_a_dispatch_with_no_ledger_still_lands_and_folds(loop, tmp_path):
    """A directory from before the ledger join, or one landed by hand."""
    state_dir, repo = loop
    dest = tmp_path / "g1"; dest.mkdir()
    seat_file(dest, 0, "refuter", [finding(3, "a")])
    seat_file(dest, 1, "coldread", [])
    rounds.main(["land", "--state", str(state_dir), "--dest", str(dest)])
    st = rounds.load_state(state_dir)
    assert st["rounds"][0]["items"][0]["verdict"] is None
    assert "verifier:" not in rounds.count_line(st)[0]
    assert rounds.main(["disposition", "--state", str(state_dir),
                        "--ids", "r1-refuter-0", "--as", "folded",
                        "--note", "applied the correction"]) == 0


# --- a repeated seat's hole no longer becomes a zero ------------------------


def test_two_instances_of_one_role_merge_instead_of_overwriting(loop, tmp_path):
    """An independence panel: three refuters, one of them dead.

    The role used to be a plain dict assignment, so the last file read won.
    Here instance 2 died, and the role must read as a hole with every
    instance kept, not as a seat that looked and found nothing.
    """
    state_dir, repo = loop
    dest = tmp_path / "g1"; dest.mkdir()
    seat_file(dest, 0, "refuter", [finding(3, "a")])
    seat_file(dest, 1, "refuter", [finding(5, "b"), finding(9, "c")])
    seat_file(dest, 2, "refuter", [], ok=False)
    seat_file(dest, 3, "coldread", [])
    got = rounds.read_dest(dest)
    assert set(got) == {"refuter", "coldread"}
    assert got["refuter"]["ok"] is False
    assert got["refuter"]["findings"] == 3
    assert got["refuter"]["cost_usd"] == 3.0
    assert [i["seat_id"] for i in got["refuter"]["instances"]] == [
        "refuter#0", "refuter#1", "refuter#2"]
    assert [i["ok"] for i in got["refuter"]["instances"]] == [True, True, False]


def test_every_instances_findings_are_landed_under_unique_ids(loop, tmp_path):
    state_dir, repo = loop
    dest = tmp_path / "g1"; dest.mkdir()
    seat_file(dest, 0, "refuter", [finding(3, "a")])
    seat_file(dest, 1, "refuter", [finding(5, "b")])
    seat_file(dest, 2, "coldread", [])
    ledger_file(dest, {"refuter#0|0": "held", "refuter#1|0": "refuted"})
    rounds.main(["land", "--state", str(state_dir), "--dest", str(dest)])
    items = rounds.load_state(state_dir)["rounds"][0]["items"]
    assert [it["id"] for it in items] == ["r1-refuter-0", "r1-refuter-1"]
    assert len({it["id"] for it in items}) == 2
    # Each one keeps the instance it came from, which is how the verdict joined.
    assert [it["instance"] for it in items] == ["refuter#0", "refuter#1"]
    assert [it["verdict"] for it in items] == ["held", "refuted"]
    # The hole wins over the live instance beside it.
    line, converged = rounds.count_line(rounds.load_state(state_dir))
    assert not converged


# --- the round log is append-only ------------------------------------------


def test_landing_over_an_answered_round_is_refused_naming_the_answers(loop, tmp_path):
    state_dir, repo = loop
    d1 = tmp_path / "g1"; d1.mkdir()
    seat_file(d1, 0, "refuter", [finding(3, "a")])
    seat_file(d1, 1, "coldread", [])
    rounds.main(["land", "--state", str(state_dir), "--dest", str(d1)])
    rounds.main(["disposition", "--state", str(state_dir), "--ids", "r1-refuter-0",
                 "--as", "refuted", "--note", "plan.md:3 does not say that"])
    d2 = tmp_path / "g1b"; d2.mkdir()
    seat_file(d2, 0, "refuter", [finding(8, "z")])
    seat_file(d2, 1, "coldread", [])
    with pytest.raises(SystemExit) as exc:
        rounds.main(["land", "--state", str(state_dir), "--dest", str(d2),
                     "--round", "1"])
    msg = str(exc.value)
    assert "already landed" in msg and "r1-refuter-0" in msg
    st = rounds.load_state(state_dir)
    assert len(st["rounds"]) == 1
    assert st["rounds"][0]["items"][0]["disposition"]["as"] == "refuted"


def test_relanding_an_unanswered_round_keeps_the_first_landing(loop, tmp_path):
    state_dir, repo = loop
    d1 = tmp_path / "g1"; d1.mkdir()
    seat_file(d1, 0, "refuter", [finding(3, "a")])
    seat_file(d1, 1, "coldread", [], ok=False)
    rounds.main(["land", "--state", str(state_dir), "--dest", str(d1)])
    d2 = tmp_path / "g1b"; d2.mkdir()
    seat_file(d2, 0, "refuter", [finding(3, "a")])
    seat_file(d2, 1, "coldread", [])
    rounds.main(["land", "--state", str(state_dir), "--dest", str(d2), "--round", "1"])
    st = rounds.load_state(state_dir)
    assert len(st["rounds"]) == 1
    rnd = st["rounds"][0]
    assert rnd["dest"] == str(d2)
    assert len(rnd["relanded"]) == 1
    assert rnd["relanded"][0]["dest"] == str(d1)
    assert rnd["relanded"][0]["seats"]["coldread"]["ok"] is False


def test_a_second_disposition_keeps_the_first_rather_than_erasing_it(loop, tmp_path):
    state_dir, repo = loop
    dest = tmp_path / "g1"; dest.mkdir()
    seat_file(dest, 0, "refuter", [finding(3, "a")])
    seat_file(dest, 1, "coldread", [])
    rounds.main(["land", "--state", str(state_dir), "--dest", str(dest)])
    rounds.main(["disposition", "--state", str(state_dir), "--ids", "r1-refuter-0",
                 "--as", "declined", "--note",
                 "the risk accepted is a stale quote in one phase; the fix costs a "
                 "re-audit of every phase for no change in behaviour"])
    rounds.main(["disposition", "--state", str(state_dir), "--ids", "r1-refuter-0",
                 "--as", "folded", "--note", "on reflection the quote was wrong"])
    it = rounds.load_state(state_dir)["rounds"][0]["items"][0]
    assert it["disposition"]["as"] == "folded"
    assert [d["as"] for d in it["superseded"]] == ["declined"]
    assert "risk accepted" in it["superseded"][0]["note"]


# --- a round that only audits its own repairs is a stop condition -----------


def _land_round(state_dir, dest, seats_findings, snapshot=None):
    """Land a dispatch, keeping the plan snapshot `run` would have kept.

    `land` imports a directory that ran elsewhere and writes no snapshot, so a
    test that compares one round against the previous one has to put it there
    the way `run` does.
    """
    for idx, (seat, fs) in enumerate(seats_findings):
        seat_file(dest, idx, seat, fs)
    if snapshot is not None:
        (dest / "plan.snapshot.md").write_text(snapshot, encoding="utf-8")
    rounds.main(["land", "--state", str(state_dir), "--dest", str(dest)])


def test_a_round_entirely_on_text_the_last_round_added_stops_and_asks(loop, tmp_path):
    """Every quoting finding stands on the previous round's repair.

    Measured 2026-10-01 over every loop directory, n=210 rounds with a previous
    snapshot and a quoting finding: 50 were entirely on self-added text. The
    boundary is `all`, so no percentage is calibrated here.
    """
    state_dir, repo = loop
    plan = repo / "plan.md"
    plan.write_text(padded("line1", "line2"), encoding="utf-8")
    d1 = tmp_path / "g1"; d1.mkdir()
    _land_round(state_dir, d1, [("refuter", [finding(1, "line1")]), ("coldread", [])],
                snapshot=plan.read_text(encoding="utf-8"))
    rounds.main(["disposition", "--state", str(state_dir), "--ids", "r1-refuter-0",
                 "--as", "folded", "--note", "added the clarifying sentence"])
    # The fold: the plan now carries text round 1 never saw.
    plan.write_text(padded("line1", "line2", "REPAIR added by the fold"),
                    encoding="utf-8")
    d2 = tmp_path / "g2"; d2.mkdir()
    _land_round(state_dir, d2, [("refuter", [finding(3, "REPAIR added by the fold")]),
                                ("coldread", [])])
    st = rounds.load_state(state_dir)
    assert rounds.self_audit_share(st) == (1, 1)
    line, converged = rounds.count_line(st)
    assert converged is True
    assert "auditing its own repairs" in line
    assert "STOP AND ASK THE OWNER" in line


def test_a_round_still_quoting_the_original_draft_is_not_that_stop(loop, tmp_path):
    state_dir, repo = loop
    plan = repo / "plan.md"
    plan.write_text(padded("line1", "line2"), encoding="utf-8")
    d1 = tmp_path / "g1"; d1.mkdir()
    _land_round(state_dir, d1, [("refuter", [finding(1, "line1")]), ("coldread", [])],
                snapshot=plan.read_text(encoding="utf-8"))
    rounds.main(["disposition", "--state", str(state_dir), "--ids", "r1-refuter-0",
                 "--as", "folded", "--note", "added the clarifying sentence"])
    plan.write_text(padded("line1", "line2", "REPAIR added by the fold"),
                    encoding="utf-8")
    d2 = tmp_path / "g2"; d2.mkdir()
    _land_round(state_dir, d2, [
        ("refuter", [finding(3, "REPAIR added by the fold"), finding(2, "line2")]),
        ("coldread", [])])
    st = rounds.load_state(state_dir)
    assert rounds.self_audit_share(st) == (1, 2)
    line, converged = rounds.count_line(st)
    assert "auditing its own repairs" not in line
    assert converged is False


def test_the_share_is_unmeasurable_rather_than_zero_without_a_snapshot(loop, tmp_path):
    state_dir, repo = loop
    d1 = tmp_path / "g1"; d1.mkdir()
    _land_round(state_dir, d1, [("refuter", [finding(1, "line1")]), ("coldread", [])])
    st = rounds.load_state(state_dir)
    # One round only: there is no previous round to compare against.
    assert rounds.self_audit_share(st) is None
    assert "auditing its own repairs" not in rounds.count_line(st)[0]


def test_folding_warns_when_a_phase_already_sits_at_the_cap(loop, tmp_path, capsys):
    state_dir, repo = loop
    plan = repo / "plan.md"
    body = "x" * (rounds.PHASE_BYTE_NEAR + 1)
    plan.write_text(f"### Phase 1: big\n{body}\n", encoding="utf-8")
    d1 = tmp_path / "g1"; d1.mkdir()
    _land_round(state_dir, d1, [("refuter", [finding(1, "content line 1")]),
                                ("coldread", [])])
    capsys.readouterr()
    rounds.main(["disposition", "--state", str(state_dir), "--ids", "r1-refuter-0",
                 "--as", "folded", "--note", "added the clarifying sentence"])
    err = capsys.readouterr().err
    assert "within reach of the 16000-byte cap" in err
    assert "Phase 1: big" in err
    assert "moving detail to a Target" in err


# --- the digest is bounded, and says so where it cuts (row: second wave brief) ---


def _loop_with_notes(state_dir, tmp_path, rounds_spec):
    """Land rounds and dispose every finding. rounds_spec is a list of
    [(text, disposition, note), ...] per round."""
    for n, spec in enumerate(rounds_spec, start=1):
        dest = tmp_path / f"d{n}"; dest.mkdir()
        seat_file(dest, 0, "refuter", [finding(3 + i, t) for i, (t, _, _) in enumerate(spec)])
        seat_file(dest, 1, "coldread", [])
        rounds.main(["land", "--state", str(state_dir), "--dest", str(dest)])
        st = rounds.load_state(state_dir)
        by_text = {it["text"]: it["id"] for it in st["rounds"][-1]["items"]}
        for text, as_, note in spec:
            rounds.main(["disposition", "--state", str(state_dir), "--ids",
                         by_text[text], "--as", as_, "--note", note])
    return rounds.load_state(state_dir)


def test_a_settled_refuted_note_is_clipped_and_marked(loop, tmp_path):
    """The note the session wrote for the owner is not what a seat needs from a
    refutation, and uncapped it was 1300 to 1529 bytes per item."""
    long_note = "because " + "x" * 600
    st = _loop_with_notes(state_dir := loop[0], tmp_path, [
        [("a", "refuted", long_note)],
        [("b", "folded", "landed")],
    ])
    text = rounds.compact_history(st)
    assert long_note not in text
    assert long_note[:rounds.SETTLED_NOTE_CAP["refuted"]] + " …" in text


def test_a_declined_note_keeps_more_than_a_refuted_one(loop, tmp_path):
    """The ranking in compact_history's docstring is now arithmetic: a declined
    item needs the terms or the seat re-raises it correctly forever."""
    assert (rounds.SETTLED_NOTE_CAP["declined"]
            > rounds.SETTLED_NOTE_CAP["refuted"])
    note = "y" * 900
    st = _loop_with_notes(loop[0], tmp_path, [
        [("a", "refuted", note), ("b", "declined", note)],
        [("c", "folded", "landed")],
    ])
    text = rounds.compact_history(st)
    kept = [len(line.split(": ", 1)[1]) for line in text.splitlines()
            if line.startswith("  - ") and "y" * 50 in line]
    assert sorted(kept) == [rounds.SETTLED_NOTE_CAP["refuted"] + 2,
                            rounds.SETTLED_NOTE_CAP["declined"] + 2]


def test_one_note_answering_a_batch_prints_once_and_points_at_the_first(loop, tmp_path):
    """Measured at round 47 of the exsource-jev loop: 29,263 of the digest's
    32,848 bytes were the last round's item lines, and one FOLDED paragraph
    about "the same hole" was repeated verbatim against seven ids."""
    note = "all seven are the same hole in the fence " + "z" * 200
    st = _loop_with_notes(loop[0], tmp_path, [
        [("old", "folded", "earlier")],
        [("a", "folded", note), ("b", "folded", note), ("c", "folded", note)],
    ])
    text = rounds.compact_history(st)
    assert text.count("z" * 200) == 1
    assert text.count("same note as r2-refuter-0") == 2


def test_the_same_text_under_a_different_disposition_is_not_folded_together(loop, tmp_path):
    """Dedup is keyed on (disposition, note). Two items answered with the same
    words but settled differently were not settled together, and saying they
    were would be a false statement about the dialogue."""
    note = "same words"
    st = _loop_with_notes(loop[0], tmp_path, [
        [("old", "folded", "earlier")],
        [("a", "folded", note), ("b", "declined", note + " " + "q" * 40)],
    ])
    text = rounds.compact_history(st)
    assert "same note as" not in text


def test_the_digest_cap_drops_the_oldest_refuted_and_says_how_many(loop, tmp_path, monkeypatch):
    monkeypatch.setattr(rounds, "DIGEST_BYTE_CAP", 1_200)
    spec = [[(f"r{i}", "refuted", "wrong because " + "w" * 120)] for i in range(1, 9)]
    spec.append([("last", "folded", "landed")])
    st = _loop_with_notes(loop[0], tmp_path, spec)
    text = rounds.compact_history(st)
    assert "older refuted items are not listed here" in text
    assert len(text.encode("utf-8")) <= 1_200
    # The oldest went first and the newest survived.
    assert "'r1'" not in text and "'r8'" in text


def test_the_cap_never_drops_a_declined_or_owner_item(loop, tmp_path, monkeypatch):
    """Both are settled with the owner in the loop, and a seat that loses them
    re-raises them correctly. Over the cap with nothing droppable left, the
    digest says it is over instead of going over quietly."""
    monkeypatch.setattr(rounds, "DIGEST_BYTE_CAP", 400)
    st = _loop_with_notes(loop[0], tmp_path, [
        [("a", "declined", "risk accepted: " + "d" * 200),
         ("b", "owner", "owner decides: " + "o" * 200)],
        [("c", "folded", "landed")],
    ])
    text = rounds.compact_history(st)
    assert "'a'" in text and "'b'" in text
    assert "bytes over its 400-byte cap" in text
    assert "nothing further may be dropped" in text


def test_the_cap_sits_above_what_the_note_caps_leave():
    """The byte cap is a backstop, not the mechanism. Measured 2026-10-01 on
    the loop that raised this: with the note caps in place its digest at round
    47 is 14,096 bytes where it was 45,028, and at round 65 it is 15,580 where
    it was 35,959, so the drop path never fires on the only loop long enough
    to have needed it. These two constants are what keeps that true.
    """
    assert rounds.DIGEST_BYTE_CAP == 24_000
    assert rounds.RECENT_NOTE_CAP < 1_900   # the measured per-item note size


# --- the brief's size is reported, because its silence cost 19 rounds ---


def test_brief_size_line_names_every_seat_and_its_delta():
    sizes = {"outside": 72_213, "coldread": 9_000}
    previous = {"outside": 55_968, "coldread": 9_100}
    line = rounds.brief_size_line(sizes, previous)
    assert line.startswith("brief bytes: outside 72213 (+16245)")
    assert "coldread 9000 (-100)" in line


def test_a_seat_with_no_previous_size_shows_no_delta():
    line = rounds.brief_size_line({"new": 10}, {})
    assert line == "brief bytes: new 10"


def test_previous_brief_bytes_reads_the_last_dispatch_that_recorded_any():
    st = {"log": [{"event": "dispatch", "brief_bytes": {"a": 1}},
                  {"event": "dispatch", "brief_bytes": {"a": 2}},
                  {"event": "dispatch-exit", "rc": 0}]}
    assert rounds.previous_brief_bytes(st) == {"a": 2}
    assert rounds.previous_brief_bytes({"log": []}) == {}
    assert rounds.previous_brief_bytes({}) == {}


def test_a_zero_from_a_seat_whose_brief_grew_is_named_as_a_doubt():
    """The signature that was available for 19 rounds and never printed."""
    st = {"rounds": [{"n": 4, "seats": {"outside": {"ok": True, "findings": 0}}}]}
    lines = rounds.quiet_seat_lines(st, 5, {"outside": 72_213}, {"outside": 55_968})
    assert len(lines) == 1
    assert "outside returned zero last round" in lines[0]
    assert "16245 bytes" in lines[0]


def test_a_zero_from_a_seat_whose_brief_shrank_is_not_flagged():
    """Zero findings is the loop's goal. Only zero WITH growth is the signature,
    and flagging every zero would train the operator to ignore the line."""
    st = {"rounds": [{"n": 4, "seats": {"outside": {"ok": True, "findings": 0}}}]}
    assert rounds.quiet_seat_lines(st, 5, {"outside": 100}, {"outside": 200}) == []


def test_a_seat_that_found_something_is_not_flagged_however_fast_it_grew():
    st = {"rounds": [{"n": 4, "seats": {"outside": {"ok": True, "findings": 3}}}]}
    assert rounds.quiet_seat_lines(st, 5, {"outside": 999}, {"outside": 1}) == []


def test_a_hole_is_not_a_quiet_seat():
    """A dead seat is a hole and is already reported as one. Calling it quiet
    would file a worker that never ran as a worker that stopped reading."""
    st = {"rounds": [{"n": 4, "seats": {"outside": {"ok": False, "findings": 0}}}]}
    assert rounds.quiet_seat_lines(st, 5, {"outside": 999}, {"outside": 1}) == []


# --- the cap is said at open, not only at run ---


def _oversized_plan(path: Path):
    """A plan whose one phase is past the byte cap."""
    body = "\n".join("x" * 200 for _ in range(rounds.PHASE_BYTE_CAP // 200 + 2))
    path.write_text(f"# plan\n\n### Phase 1: big\n{body}\n", encoding="utf-8")


def test_open_warns_about_an_oversized_phase_and_still_opens(tmp_path, monkeypatch, capsys):
    """Learning at `run` costs the briefs that were already written for it."""
    monkeypatch.setattr(rounds, "HOME_STATE", tmp_path / "home")
    repo = tmp_path / "repo"; repo.mkdir()
    plan = repo / "plan.md"; _oversized_plan(plan)
    brief = tmp_path / "b.txt"; brief.write_text("Question: audit", encoding="utf-8")
    monkeypatch.chdir(repo)
    assert rounds.main(["open", "--plan", str(plan), "--seats", "refuter",
                        "--brief-file", str(brief)]) == 0
    err = capsys.readouterr().err
    assert "### Phase 1: big is" in err
    assert "`run` will refuse" in err
    # It opened: the loop is registered and its gate is live.
    assert rounds.resolve_state_dir(None, str(repo)).exists()


def test_the_warning_and_the_refusal_are_the_same_paragraph(loop, tmp_path, monkeypatch, capsys):
    """One wording, two callers. A warning that promises a refusal the refusal
    does not make is worse than no warning."""
    state_dir, repo = loop
    _oversized_plan(repo / "plan.md")
    with pytest.raises(SystemExit) as e:
        rounds.main(["run", "--state", str(state_dir)])
    over = rounds.oversized_phases(repo / "plan.md")
    assert rounds.oversize_text(over) in str(e.value)
    assert str(e.value).startswith("cannot dispatch: ")


def test_a_plan_inside_the_cap_warns_about_nothing(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(rounds, "HOME_STATE", tmp_path / "home")
    repo = tmp_path / "repo"; repo.mkdir()
    plan = repo / "plan.md"
    plan.write_text("# plan\n\n### Phase 1: small\nshort\n", encoding="utf-8")
    brief = tmp_path / "b.txt"; brief.write_text("Question: audit", encoding="utf-8")
    monkeypatch.chdir(repo)
    rounds.main(["open", "--plan", str(plan), "--seats", "refuter", "--brief-file", str(brief)])
    assert "phase cap" not in capsys.readouterr().err


# --- the plan is a surface, not a file (d-ah-20260929-215049 retrigger) -----
#
# grill-plan lets a plan keep `<topic>/` beside `<topic>.md`. Until 2026-10-02
# the snapshot, the diff and the self-audit share all read the .md alone, so on
# the exsource-jev loop 79 of 143 findings from round 41 on stood on companion
# files that no comparison could see.

def _surface(tmp_path):
    """A plan with a companion directory, as grill-plan writes one."""
    repo = tmp_path / "surface"
    (repo / "plan" / "checks").mkdir(parents=True)
    plan = repo / "plan.md"
    plan.write_text("# plan\nphase 1\n", encoding="utf-8")
    (repo / "plan" / "verdict.md").write_text("the verdict\n", encoding="utf-8")
    (repo / "plan" / "checks" / "phase8.sh").write_text("set -e\n", encoding="utf-8")
    return plan


def test_surface_files_lists_the_plan_then_its_companions(tmp_path):
    plan = _surface(tmp_path)
    assert [label for label, _ in rounds.surface_files(plan)] == [
        "plan.md", "plan/checks/phase8.sh", "plan/verdict.md"]


def test_a_plan_with_no_companion_directory_is_just_itself(tmp_path):
    plan = tmp_path / "solo.md"
    plan.write_text("alone\n", encoding="utf-8")
    assert [label for label, _ in rounds.surface_files(plan)] == ["solo.md"]
    assert rounds.surface_text(plan) == "alone\n"


def test_the_snapshot_keeps_the_companion_directory(tmp_path):
    plan = _surface(tmp_path)
    dest = tmp_path / "r1"; dest.mkdir()
    rounds.snapshot_surface(plan, dest)
    assert (dest / "plan.snapshot.md").read_text() == "# plan\nphase 1\n"
    assert (dest / rounds.COMPANION_SNAPSHOT / "checks" / "phase8.sh").exists()


def test_a_change_to_a_companion_file_shows_in_the_diff(tmp_path):
    """The whole defect in one test: the .md is untouched and the loop moved."""
    plan = _surface(tmp_path)
    dest = tmp_path / "r1"; dest.mkdir()
    rounds.snapshot_surface(plan, dest)
    (plan.parent / "plan" / "checks" / "phase8.sh").write_text(
        "set -e\ngate.py all\n", encoding="utf-8")
    diff = rounds.plan_diff(dest / "plan.snapshot.md", plan)
    assert not diff.startswith(rounds.NO_DIFF)
    assert "gate.py all" in diff
    assert "checks/phase8.sh" in diff


def test_an_untouched_surface_still_reports_no_diff(tmp_path):
    plan = _surface(tmp_path)
    dest = tmp_path / "r1"; dest.mkdir()
    rounds.snapshot_surface(plan, dest)
    assert rounds.plan_diff(dest / "plan.snapshot.md", plan).startswith(rounds.NO_DIFF)


def test_a_companion_file_added_or_removed_is_not_silently_dropped(tmp_path):
    plan = _surface(tmp_path)
    dest = tmp_path / "r1"; dest.mkdir()
    rounds.snapshot_surface(plan, dest)
    (plan.parent / "plan" / "wiring.md").write_text("new file\n", encoding="utf-8")
    (plan.parent / "plan" / "verdict.md").unlink()
    diff = rounds.plan_diff(dest / "plan.snapshot.md", plan)
    assert "wiring.md" in diff and "new file" in diff
    assert "verdict.md" in diff and "the verdict" in diff


def test_the_plan_file_itself_is_still_diffed_against_the_snapshot(tmp_path):
    """The snapshot names it plan.snapshot.md and the tree names it plan.md."""
    plan = _surface(tmp_path)
    dest = tmp_path / "r1"; dest.mkdir()
    rounds.snapshot_surface(plan, dest)
    plan.write_text("# plan\nphase 1\nphase 2\n", encoding="utf-8")
    diff = rounds.plan_diff(dest / "plan.snapshot.md", plan)
    assert "phase 2" in diff
    assert diff.count("--- ") == 1, "one file changed, one header"


def test_a_stale_companion_snapshot_is_replaced_not_merged(tmp_path):
    plan = _surface(tmp_path)
    dest = tmp_path / "r1"; dest.mkdir()
    rounds.snapshot_surface(plan, dest)
    (plan.parent / "plan" / "verdict.md").unlink()
    rounds.snapshot_surface(plan, dest)
    assert not (dest / rounds.COMPANION_SNAPSHOT / "verdict.md").exists()


def test_the_rewritten_bound_is_the_surface_not_the_plan_file(tmp_path):
    """A tiny .md with large companions must not trip REWRITTEN_HEAD."""
    plan = _surface(tmp_path)
    (plan.parent / "plan" / "verdict.md").write_text("x\n" * 400, encoding="utf-8")
    dest = tmp_path / "r1"; dest.mkdir()
    rounds.snapshot_surface(plan, dest)
    (plan.parent / "plan" / "verdict.md").write_text("y\n" * 400, encoding="utf-8")
    out = rounds.diff_for_brief(dest / "plan.snapshot.md", plan)
    assert not out.startswith(rounds.REWRITTEN_HEAD.strip()[:20])
    assert len(rounds.surface_text(plan)) > len(plan.read_text())


# --- the loop's run root defaults to the plan's repository -------------------
#
# Measured 2026-10-02 over the 21 recorded loops: 2 fell back to the plan's own
# directory and those 2 are the only 2 whose run root is not their own git
# toplevel. One is doc-roles-3, where 15 rounds returned 123 findings, every one
# asserting a path that did not resolve from that root (d-ah-20261002-123142).


def _plan_in_a_repo(tmp_path):
    repo = tmp_path / "repo"
    (repo / "_dev/plan").mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(repo)], check=True,
                   capture_output=True)
    plan = repo / "_dev/plan/topic.md"
    plan.write_text("line1\nline2\n", encoding="utf-8")
    return repo, plan


def test_default_cwd_is_the_repository_and_not_the_plans_directory(tmp_path):
    repo, plan = _plan_in_a_repo(tmp_path)
    got = rounds.default_cwd(plan)
    assert Path(got).samefile(repo)
    assert not Path(got).samefile(plan.parent)


def test_default_cwd_outside_a_repository_is_the_plans_directory(tmp_path):
    lone = tmp_path / "lone"
    lone.mkdir()
    plan = lone / "topic.md"
    plan.write_text("x\n", encoding="utf-8")
    assert Path(rounds.default_cwd(plan)).samefile(lone)


def test_open_registers_the_repository_as_the_run_root(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(rounds, "HOME_STATE", tmp_path / "home")
    repo, plan = _plan_in_a_repo(tmp_path)
    brief = tmp_path / "brief.txt"
    brief.write_text("Question: audit topic.md", encoding="utf-8")
    monkeypatch.chdir(repo)
    rc = rounds.main(["open", "--plan", str(plan), "--seats", "refuter,coldread",
                      "--brief-file", str(brief)])
    assert rc == 0
    out = capsys.readouterr().out
    assert "run root:" in out and "the plan's repository" in out
    state_dir = rounds.resolve_state_dir(None, str(repo))
    st = rounds.load_state(state_dir)
    assert Path(st["cwd"]).samefile(repo)


def test_an_explicit_cwd_still_wins_and_is_not_called_the_repository(
        tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(rounds, "HOME_STATE", tmp_path / "home")
    repo, plan = _plan_in_a_repo(tmp_path)
    brief = tmp_path / "brief.txt"
    brief.write_text("Question: audit topic.md", encoding="utf-8")
    monkeypatch.chdir(repo)
    rc = rounds.main(["open", "--plan", str(plan), "--seats", "refuter,coldread",
                      "--brief-file", str(brief), "--cwd", str(plan.parent)])
    assert rc == 0
    out = capsys.readouterr().out
    assert "run root:" in out and "the plan's repository" not in out
    state_dir = rounds.resolve_state_dir(None, str(plan.parent))
    assert Path(rounds.load_state(state_dir)["cwd"]).samefile(plan.parent)


# --- the loop can read its own cost ------------------------------------------
#
# Measured 2026-10-02: `read_dest` has always kept `cost_usd` on every landed
# seat entry, so rounds.json held the money all along -- 457 of 1273
# seat-rounds priced across the 21 loops, $1069.05 -- and nothing read it.


def _priced_state(*rounds_spec):
    """A state whose rounds carry the given per-seat costs."""
    return {"slug": "demo", "rounds": [
        {"n": i + 1, "seats": {seat: {"ok": True, "findings": 0,
                                      "cost_usd": cost}
                               for seat, cost in spec.items()}}
        for i, spec in enumerate(rounds_spec)]}


def test_seat_cost_sums_every_round_and_counts_what_was_priced():
    st = _priced_state({"refuter": 1.5, "coldread": 2.25},
                       {"refuter": 0.25, "coldread": None})
    total, priced, seen = rounds.seat_cost(st)
    assert (round(total, 2), priced, seen) == (4.0, 3, 4)


def test_the_cost_line_says_which_part_of_the_run_was_priced():
    assert "over 4 seat-rounds" in rounds.cost_line(
        _priced_state({"a": 1.0, "b": 1.0}, {"a": 1.0, "b": 1.0}))
    assert "the 1 of 2 seat-rounds the runtime priced" in rounds.cost_line(
        _priced_state({"a": 1.0, "b": None}))
    assert "0 of 2 seat-rounds were priced" in rounds.cost_line(
        _priced_state({"a": None, "b": None}))
    assert "no round has landed" in rounds.cost_line({"slug": "demo",
                                                      "rounds": []})


def test_a_bool_is_not_a_cost():
    """`isinstance(True, int)` is True, and a True would sum as one dollar."""
    total, priced, seen = rounds.seat_cost(_priced_state({"a": True, "b": 2.0}))
    assert (total, priced, seen) == (2.0, 1, 2)


def test_a_relanded_round_is_counted_once(tmp_path):
    """The superseded entry was paid for, but the loop no longer reads it."""
    st = _priced_state({"a": 3.0})
    st["rounds"][0]["relanded"] = [{"n": 1, "seats": {"a": {"cost_usd": 9.0}}}]
    assert rounds.seat_cost(st)[0] == 3.0


def test_count_prints_the_cost_beside_the_count(loop, tmp_path, capsys):
    state_dir, repo = loop
    dest = tmp_path / "g1"
    dest.mkdir()
    seat_file(dest, 0, "refuter", [], cost=1.25)
    seat_file(dest, 1, "coldread", [], cost=0.75)
    assert rounds.main(["land", "--state", str(state_dir),
                        "--dest", str(dest)]) == 0
    capsys.readouterr()
    rounds.main(["count", "--state", str(state_dir)])
    out = capsys.readouterr().out
    assert "cost: $2.00 over 2 seat-rounds" in out


def test_the_cost_clause_is_not_spliced_into_the_count_line(loop, tmp_path):
    """rounds_gate appends its next step to that string; a cost inside it
    would land in the middle of the instruction the gate is giving."""
    state_dir, repo = loop
    dest = tmp_path / "g1"
    dest.mkdir()
    seat_file(dest, 0, "refuter", [finding(3, "a")], cost=1.25)
    seat_file(dest, 1, "coldread", [], cost=0.75)
    rounds.main(["land", "--state", str(state_dir), "--dest", str(dest)])
    st = rounds.load_state(state_dir)
    assert "cost" not in rounds.count_line(st)[0]
    reason, _ = rounds_gate.decide(st)
    assert reason.endswith("`rounds.py run`.")


# --- the gate asks which loop THIS session opened ----------------------------
#
# Measured 2026-10-02: 19 of the 21 loops on this machine were opened before
# either owner key was recorded, which is why a row carrying neither still
# answers to the cwd.


def _owned_loop(tmp_path, monkeypatch, slug, cwd, **keys):
    """A registered open loop with the given owner keys, and nothing landed."""
    state = tmp_path / slug
    state.mkdir()
    (state / rounds.STATE_FILE).write_text(json.dumps({
        "slug": slug, "status": "open", "seats": [], "rounds": [], "log": [],
        "in_flight": None, **keys}), encoding="utf-8")
    reg = {str(state): {"cwd": str(cwd), "plan": str(cwd / f"{slug}.md"), **keys}}
    return state, reg


def test_the_session_id_holds_its_own_loop_and_silences_a_bystander(
        tmp_path, monkeypatch):
    """The 2026-09-29 block, keyed the way it works outside herdr.

    A session whose own loop was closed was held twice by another session's
    open audit -- 37 findings it had no business dispositioning.
    """
    monkeypatch.setattr(rounds, "HOME_STATE", tmp_path / "home")
    monkeypatch.delenv("HERDR_PANE_ID", raising=False)
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)
    repo = tmp_path / "repo"
    repo.mkdir()
    state, reg = _owned_loop(tmp_path, monkeypatch, "theirs", repo,
                             session="sess-B")
    monkeypatch.setattr(rounds, "load_registry", lambda: reg)

    rc, out, _ = gate_run(monkeypatch, str(repo),
                          payload={"cwd": str(repo), "session_id": "sess-B"})
    assert rc == 0 and "round 1 not run" in out

    rc, out, err = gate_run(monkeypatch, str(repo),
                            payload={"cwd": str(repo), "session_id": "sess-A"})
    assert rc == 0 and out == "" and err == ""


def test_a_loop_outside_the_stopping_tree_still_holds_its_own_session(
        tmp_path, monkeypatch):
    """The point of keying on the session: the tree stops being the question.

    A session that opened a loop and then changed directory is still the
    session that owes the loop its hands.
    """
    monkeypatch.setattr(rounds, "HOME_STATE", tmp_path / "home")
    monkeypatch.delenv("HERDR_PANE_ID", raising=False)
    repo = tmp_path / "repo"
    repo.mkdir()
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    state, reg = _owned_loop(tmp_path, monkeypatch, "mine", repo,
                             session="sess-A")
    monkeypatch.setattr(rounds, "load_registry", lambda: reg)
    rc, out, _ = gate_run(monkeypatch, str(elsewhere),
                          payload={"cwd": str(elsewhere),
                                   "session_id": "sess-A"})
    assert rc == 0 and "round 1 not run" in out


def test_a_pane_beats_a_session_id_when_both_sides_have_one(tmp_path, monkeypatch):
    """Pane first: a terminal does not change while a session runs, and a
    session id can be reissued. Mistaking my own loop for somebody else's
    turns the gate off, which is the worse of the two failures."""
    monkeypatch.setattr(rounds, "HOME_STATE", tmp_path / "home")
    repo = tmp_path / "repo"
    repo.mkdir()
    state, reg = _owned_loop(tmp_path, monkeypatch, "mine", repo,
                             pane="pane-A", session="sess-OLD")
    monkeypatch.setattr(rounds, "load_registry", lambda: reg)
    monkeypatch.setenv("HERDR_PANE_ID", "pane-A")
    rc, out, _ = gate_run(monkeypatch, str(repo),
                          payload={"cwd": str(repo), "session_id": "sess-NEW"})
    assert rc == 0 and "round 1 not run" in out


def test_a_loop_naming_an_owner_is_never_resolved_for_another_one(
        tmp_path, monkeypatch):
    monkeypatch.setattr(rounds, "HOME_STATE", tmp_path / "home")
    monkeypatch.delenv("HERDR_PANE_ID", raising=False)
    repo = tmp_path / "repo"
    repo.mkdir()
    _, reg = _owned_loop(tmp_path, monkeypatch, "theirs", repo,
                         session="sess-B")
    monkeypatch.setattr(rounds, "load_registry", lambda: reg)
    assert rounds.state_dir_for_session("sess-A", str(repo)) is None
    assert rounds.state_dir_for_session(None, str(repo)) is None


def test_two_loops_from_one_session_resolve_by_the_deepest_cwd(
        tmp_path, monkeypatch):
    monkeypatch.setattr(rounds, "HOME_STATE", tmp_path / "home")
    monkeypatch.delenv("HERDR_PANE_ID", raising=False)
    outer = tmp_path / "outer"
    inner = outer / "inner"
    inner.mkdir(parents=True)
    _, reg_a = _owned_loop(tmp_path, monkeypatch, "wide", outer,
                           session="sess-A")
    _, reg_b = _owned_loop(tmp_path, monkeypatch, "deep", inner,
                           session="sess-A")
    reg = {**reg_a, **reg_b}
    monkeypatch.setattr(rounds, "load_registry", lambda: reg)
    got = rounds.state_dir_for_session("sess-A", str(inner))
    assert got is not None and got.name == "deep"
    got = rounds.state_dir_for_session("sess-A", str(outer))
    assert got is not None and got.name == "wide"


def test_owner_mismatch_needs_both_sides_to_know_a_key(monkeypatch):
    monkeypatch.delenv("HERDR_PANE_ID", raising=False)
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)
    assert not rounds.owner_mismatch({}, "sess-A")
    assert not rounds.owner_mismatch({"session": "sess-A"}, None)
    assert rounds.owner_mismatch({"session": "sess-A"}, "sess-B")
    assert not rounds.owner_mismatch({"session": "sess-A"}, "sess-A")
    monkeypatch.setenv("HERDR_PANE_ID", "pane-A")
    # Pane agrees, so the stale session id is never consulted.
    assert not rounds.owner_mismatch({"pane": "pane-A", "session": "old"},
                                     "new")


def test_open_records_both_owner_keys(tmp_path, monkeypatch):
    monkeypatch.setattr(rounds, "HOME_STATE", tmp_path / "home")
    monkeypatch.setenv("HERDR_PANE_ID", "pane-A")
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "sess-A")
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True,
                   capture_output=True)
    plan = repo / "plan.md"
    plan.write_text("line1\n", encoding="utf-8")
    brief = tmp_path / "brief.txt"
    brief.write_text("Question: audit plan.md", encoding="utf-8")
    monkeypatch.chdir(repo)
    assert rounds.main(["open", "--plan", str(plan), "--seats", "refuter",
                        "--brief-file", str(brief)]) == 0
    state_dir = rounds.state_dir_for_session("sess-A", str(repo))
    assert state_dir is not None
    st = rounds.load_state(state_dir)
    assert st["pane"] == "pane-A" and st["session"] == "sess-A"
    row = rounds.load_registry()[str(state_dir)]
    assert row["pane"] == "pane-A" and row["session"] == "sess-A"
