import dataclasses
import json
import os

import pytest

import catalog
import dispatch

SEATS = {s.id: s for s in catalog.load(catalog.DEFAULT_PATH)}


class FakeResult:
    def __init__(self, ok, payload, error, label):
        self.ok = ok
        self.payload = payload
        self.error = error
        self.label = label
        self.resumes = 0
        self.cost_usd = None
        self.invocations = 1
        self.session_id = None


def test_every_seat_gets_a_file_and_a_row(tmp_path):
    def runner_for(seat):
        return lambda prompt, schema, label, **kw: FakeResult(
            True, {"findings": []}, None, label)

    rows = dispatch.run(
        [(SEATS["enumerate"], "brief A"), (SEATS["citation"], "brief B")],
        str(tmp_path), runner_for=runner_for,
    )
    assert [r["seat"] for r in rows] == ["enumerate#0", "citation#1"]
    assert all(os.path.exists(r["path"]) for r in rows)
    saved = json.load(open(rows[0]["path"], encoding="utf-8"))
    assert saved["seat"] == "enumerate#0"
    assert saved["ok"] is True


def test_a_dead_seat_is_a_hole_not_a_retry(tmp_path):
    calls = []

    def runner_for(seat):
        def go(prompt, schema, label, **kw):
            calls.append(label)
            return FakeResult(False, None, "exit 1: boom", label)
        return go

    rows = dispatch.run([(SEATS["enumerate"], "brief")], str(tmp_path),
                        runner_for=runner_for)
    assert rows[0]["ok"] is False
    assert "boom" in rows[0]["error"]
    assert len(calls) == 1


def test_a_dead_seat_never_becomes_an_empty_finding(tmp_path):
    def runner_for(seat):
        return lambda prompt, schema, label, **kw: FakeResult(
            False, None, "exit 1", label)

    rows = dispatch.run([(SEATS["enumerate"], "brief")], str(tmp_path),
                        runner_for=runner_for)
    assert rows[0]["payload"] is None


def test_duplicate_write_seats_get_distinct_files(tmp_path):
    def runner_for(seat):
        return lambda prompt, schema, label, **kw: FakeResult(
            True, {"findings": []}, None, label)

    rows = dispatch.run(
        [(SEATS["implement"], "b1"), (SEATS["implement"], "b2")],
        str(tmp_path), runner_for=runner_for,
    )
    assert rows[0]["path"] != rows[1]["path"]
    assert len({r["path"] for r in rows}) == 2


def test_opus_seat_is_routed_to_the_opus_runner(tmp_path):
    seen = {}

    def runner_for(seat):
        seen[seat.id] = seat.runtime
        return lambda prompt, schema, label, **kw: FakeResult(
            True, {"findings": []}, None, label)

    dispatch.run([(SEATS["refuter"], "b")], str(tmp_path),
                 runner_for=runner_for)
    assert seen["refuter"] == "opus"


def test_default_router_picks_by_runtime():
    """Route by identity of the launcher, not by name string (D1 / item 12)."""
    import grok
    import opus

    assert dispatch.default_runner_for(SEATS["refuter"]) is opus.run_opus_worker
    assert dispatch.default_runner_for(SEATS["enumerate"]) is grok.run_grok_worker


def test_findings_schema_allows_an_empty_result():
    schema = dispatch.FINDINGS_SCHEMA
    assert schema["required"] == ["findings"]
    assert schema["properties"]["findings"]["type"] == "array"
    item = schema["properties"]["findings"]["items"]
    assert set(item["required"]) == {
        "assertion", "significance", "confidence", "kind",
    }


def test_launcher_exception_is_a_hole_not_a_panel_loss(tmp_path):
    """A raising launcher kills only that seat; other seats still return and write."""

    def runner_for(seat):
        if seat.id == "enumerate":
            def boom(prompt, schema, label, **kw):
                raise RuntimeError("unexpected launcher crash")
            return boom
        return lambda prompt, schema, label, **kw: FakeResult(
            True, {"findings": []}, None, label)

    rows = dispatch.run(
        [(SEATS["enumerate"], "brief A"), (SEATS["citation"], "brief B")],
        str(tmp_path), runner_for=runner_for,
    )
    assert [r["seat"] for r in rows] == ["enumerate#0", "citation#1"]
    assert rows[0]["ok"] is False
    assert rows[0]["payload"] is None
    assert "RuntimeError" in rows[0]["error"]
    assert "unexpected launcher crash" in rows[0]["error"]
    assert rows[1]["ok"] is True
    assert rows[1]["payload"] == {"findings": []}
    assert all(os.path.exists(r["path"]) for r in rows)
    saved = json.load(open(rows[0]["path"], encoding="utf-8"))
    assert saved["ok"] is False
    assert saved["payload"] is None


def test_main_distinguishes_catalogue_and_plan_errors(tmp_path, monkeypatch, capsys):
    briefs = tmp_path / "briefs.json"
    dest = tmp_path / "out"
    briefs.write_text(
        json.dumps([{"seat": "enumerate", "brief": "b"}]),
        encoding="utf-8",
    )
    # Capture before any patch: dispatch.catalog is the same module object as
    # catalog, so re-assigning load to catalog.load after the boom patch would
    # only re-bind the boom.
    real_load = catalog.load

    def boom():
        raise ValueError("seat fence has repeated key 'id'")

    monkeypatch.setattr(dispatch.catalog, "load", boom)
    code = dispatch.main(["--briefs", str(briefs), "--dest", str(dest)])
    err = capsys.readouterr().err
    assert code == 1
    assert err.startswith("catalogue error:")
    assert "plan error:" not in err

    monkeypatch.setattr(dispatch.catalog, "load", real_load)
    briefs.write_text(
        json.dumps([{"seat": "nosuchseat", "brief": "b"}]),
        encoding="utf-8",
    )
    code = dispatch.main(["--briefs", str(briefs), "--dest", str(dest)])
    err = capsys.readouterr().err
    assert code == 1
    assert err.startswith("plan error:")
    assert "catalogue error:" not in err


# --- fix pass 1: D1 write failure must not destroy a live payload ----------


def test_write_failure_keeps_payload_in_returned_row(tmp_path):
    """A live answer survives json.dumps / write failure (D1)."""

    class Bad:
        pass

    def runner_for(seat):
        return lambda prompt, schema, label, **kw: FakeResult(
            True,
            {"findings": [{"assertion": None, "significance": "KEEP_ME",
                           "confidence": 1, "kind": "k"}],
             "bad": Bad()},
            None,
            label,
        )

    rows = dispatch.run(
        [(SEATS["enumerate"], "brief")], str(tmp_path), runner_for=runner_for,
    )
    assert rows[0]["ok"] is True
    assert rows[0]["payload"] is not None
    assert rows[0]["payload"]["findings"][0]["significance"] == "KEEP_ME"
    assert rows[0]["written"] is False
    assert rows[0]["error"]
    assert "write" in rows[0]["error"].lower() or "serializ" in rows[0]["error"].lower()
    assert not os.path.isfile(rows[0]["path"])


def test_write_failure_when_dest_path_is_a_directory(tmp_path):
    """Path already a directory: keep payload, mark not written (D1)."""

    def runner_for(seat):
        return lambda prompt, schema, label, **kw: FakeResult(
            True, {"findings": [{"assertion": None, "significance": "KEEP_ME",
                                 "confidence": 1, "kind": "k"}]},
            None, label,
        )

    dest = tmp_path / "out"
    dest.mkdir()
    block = dest / "00-enumerate.json"
    block.mkdir()
    rows = dispatch.run(
        [(SEATS["enumerate"], "brief")], str(dest), runner_for=runner_for,
    )
    assert rows[0]["ok"] is True
    assert rows[0]["payload"]["findings"][0]["significance"] == "KEEP_ME"
    assert rows[0]["written"] is False
    assert rows[0]["error"]


# --- fix pass 1: D2 progress print must not escape isolation ---------------


def test_raising_print_does_not_lose_other_seats(tmp_path, monkeypatch):
    """A print that raises stays inside the seat; panel still returns (D2)."""
    real_print = print
    calls = {"n": 0}

    def flaky_print(*args, **kwargs):
        text = " ".join(str(a) for a in args)
        if text.startswith("[seats]"):
            calls["n"] += 1
            if calls["n"] == 1:
                raise OSError("broken pipe")
        return real_print(*args, **kwargs)

    monkeypatch.setattr("builtins.print", flaky_print)

    def runner_for(seat):
        return lambda prompt, schema, label, **kw: FakeResult(
            True, {"findings": []}, None, label)

    rows = dispatch.run(
        [(SEATS["enumerate"], "brief A"), (SEATS["citation"], "brief B")],
        str(tmp_path), runner_for=runner_for,
    )
    assert [r["seat"] for r in rows] == ["enumerate#0", "citation#1"]
    assert all(r["ok"] is True for r in rows)
    assert all(os.path.exists(r["path"]) for r in rows)


# --- fix pass 1: D3 SystemExit is a hole; KeyboardInterrupt propagates -----


def test_systemexit_inside_launcher_is_one_hole(tmp_path):
    def runner_for(seat):
        if seat.id == "enumerate":
            def boom(prompt, schema, label, **kw):
                raise SystemExit(3)
            return boom
        return lambda prompt, schema, label, **kw: FakeResult(
            True, {"findings": []}, None, label)

    rows = dispatch.run(
        [(SEATS["enumerate"], "brief A"), (SEATS["citation"], "brief B")],
        str(tmp_path), runner_for=runner_for,
    )
    assert [r["seat"] for r in rows] == ["enumerate#0", "citation#1"]
    assert rows[0]["ok"] is False
    assert rows[0]["payload"] is None
    assert "SystemExit" in rows[0]["error"]
    assert rows[1]["ok"] is True
    assert rows[1]["payload"] == {"findings": []}


def test_keyboardinterrupt_inside_launcher_propagates(tmp_path):
    def runner_for(seat):
        def boom(prompt, schema, label, **kw):
            raise KeyboardInterrupt
        return boom

    try:
        dispatch.run(
            [(SEATS["enumerate"], "brief")], str(tmp_path), runner_for=runner_for,
        )
        raised = False
    except KeyboardInterrupt:
        raised = True
    except Exception:
        raised = False
    assert raised is True


# --- fix pass 1: D4 destination and SEATS_PARALLEL -------------------------


def test_dest_dir_that_is_a_file_is_clear_error(tmp_path):
    dest = tmp_path / "file_not_dir"
    dest.write_text("x", encoding="utf-8")

    def runner_for(seat):
        return lambda prompt, schema, label, **kw: FakeResult(
            True, {"findings": []}, None, label)

    try:
        dispatch.run(
            [(SEATS["enumerate"], "brief")], str(dest), runner_for=runner_for,
        )
        assert False, "expected a clear error"
    except Exception as exc:
        assert type(exc).__name__ != "FileExistsError" or "destination" in str(exc).lower()
        msg = str(exc).lower()
        assert "destination" in msg or "dest" in msg or not isinstance(exc, FileExistsError)
        # Prefer ValueError (or OSError with clear text) over bare FileExistsError.
        assert isinstance(exc, ValueError) or (
            isinstance(exc, OSError) and ("destination" in msg or "dest" in msg)
        )


def test_seats_parallel_zero_raises_clear_error(tmp_path, monkeypatch):
    monkeypatch.setenv("SEATS_PARALLEL", "0")

    def runner_for(seat):
        return lambda prompt, schema, label, **kw: FakeResult(
            True, {"findings": []}, None, label)

    with pytest.raises(ValueError) as exc:
        dispatch.run(
            [(SEATS["enumerate"], "brief")], str(tmp_path), runner_for=runner_for,
        )
    assert "SEATS_PARALLEL" in str(exc.value)
    assert "0" in str(exc.value)


def test_seats_parallel_negative_raises_clear_error(tmp_path, monkeypatch):
    monkeypatch.setenv("SEATS_PARALLEL", "-1")

    def runner_for(seat):
        return lambda prompt, schema, label, **kw: FakeResult(
            True, {"findings": []}, None, label)

    with pytest.raises(ValueError) as exc:
        dispatch.run(
            [(SEATS["enumerate"], "brief")], str(tmp_path), runner_for=runner_for,
        )
    assert "SEATS_PARALLEL" in str(exc.value)


def test_seats_parallel_abc_raises_clear_error(tmp_path, monkeypatch):
    monkeypatch.setenv("SEATS_PARALLEL", "abc")

    def runner_for(seat):
        return lambda prompt, schema, label, **kw: FakeResult(
            True, {"findings": []}, None, label)

    with pytest.raises(ValueError) as exc:
        dispatch.run(
            [(SEATS["enumerate"], "brief")], str(tmp_path), runner_for=runner_for,
        )
    assert "SEATS_PARALLEL" in str(exc.value)
    assert "abc" in str(exc.value)


def test_seats_parallel_empty_raises_clear_error(tmp_path, monkeypatch):
    monkeypatch.setenv("SEATS_PARALLEL", "")

    def runner_for(seat):
        return lambda prompt, schema, label, **kw: FakeResult(
            True, {"findings": []}, None, label)

    with pytest.raises(ValueError) as exc:
        dispatch.run(
            [(SEATS["enumerate"], "brief")], str(tmp_path), runner_for=runner_for,
        )
    assert "SEATS_PARALLEL" in str(exc.value)


def test_bad_seats_parallel_does_not_break_import(monkeypatch):
    """SEATS_PARALLEL=abc must not make the module unimportable (D4)."""
    import subprocess
    import sys

    scripts_dir = os.path.dirname(os.path.abspath(dispatch.__file__))
    code = (
        "import os, sys\n"
        "os.environ['SEATS_PARALLEL'] = 'abc'\n"
        f"sys.path.insert(0, {scripts_dir!r})\n"
        "import dispatch\n"
        "print('imported', dispatch.DEFAULT_PARALLEL)\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True, text=True,
    )
    assert proc.returncode == 0, proc.stderr
    assert "imported" in proc.stdout


# --- fix pass 1: D5 success without findings is a hole ---------------------


def test_ok_true_with_payload_none_is_a_hole(tmp_path):
    def runner_for(seat):
        return lambda prompt, schema, label, **kw: FakeResult(
            True, None, None, label)

    rows = dispatch.run(
        [(SEATS["enumerate"], "brief")], str(tmp_path), runner_for=runner_for,
    )
    assert rows[0]["ok"] is False
    assert rows[0]["payload"] is None
    assert rows[0]["error"]
    assert "findings" in rows[0]["error"].lower() or "payload" in rows[0]["error"].lower()


def test_ok_true_with_payload_lacking_findings_is_a_hole(tmp_path):
    def runner_for(seat):
        return lambda prompt, schema, label, **kw: FakeResult(
            True, {"looked_at": []}, None, label)

    rows = dispatch.run(
        [(SEATS["enumerate"], "brief")], str(tmp_path), runner_for=runner_for,
    )
    assert rows[0]["ok"] is False
    assert rows[0]["payload"] is None
    assert "findings" in rows[0]["error"].lower()


# --- fix pass 1: D6 unknown runtime raises ---------------------------------


def test_unknown_runtime_raises():
    seat = catalog.Seat(
        id="mystery",
        group="breadth",
        runtime="claude",
        permission="read",
        tools=("read",),
        withhold=("x",),
    )
    with pytest.raises(ValueError) as exc:
        dispatch.default_runner_for(seat)
    assert "claude" in str(exc.value)
    assert "mystery" in str(exc.value)


def test_empty_runtime_raises():
    seat = catalog.Seat(
        id="blank",
        group="breadth",
        runtime="",
        permission="read",
        tools=("read",),
        withhold=("x",),
    )
    with pytest.raises(ValueError) as exc:
        dispatch.default_runner_for(seat)
    assert "blank" in str(exc.value)


def test_uppercase_opus_does_not_silently_route_to_grok():
    seat = catalog.Seat(
        id="loud",
        group="breadth",
        runtime="OPUS",
        permission="read",
        tools=("read",),
        withhold=("x",),
    )
    with pytest.raises(ValueError) as exc:
        dispatch.default_runner_for(seat)
    assert "OPUS" in str(exc.value)


# --- fix pass 1: D7 malformed briefs ---------------------------------------


def test_main_briefs_object_exits_1_with_prefix(tmp_path, capsys):
    briefs = tmp_path / "briefs.json"
    dest = tmp_path / "out"
    briefs.write_text(
        json.dumps({"seat": "enumerate", "brief": "b"}), encoding="utf-8",
    )
    code = dispatch.main(["--briefs", str(briefs), "--dest", str(dest)])
    err = capsys.readouterr().err
    assert code == 1
    assert err.startswith("briefs error:")


def test_main_briefs_null_exits_1_with_prefix(tmp_path, capsys):
    briefs = tmp_path / "briefs.json"
    dest = tmp_path / "out"
    briefs.write_text("null", encoding="utf-8")
    code = dispatch.main(["--briefs", str(briefs), "--dest", str(dest)])
    err = capsys.readouterr().err
    assert code == 1
    assert err.startswith("briefs error:")


def test_main_briefs_missing_seat_exits_1_with_prefix(tmp_path, capsys):
    briefs = tmp_path / "briefs.json"
    dest = tmp_path / "out"
    briefs.write_text(json.dumps([{"brief": "b"}]), encoding="utf-8")
    code = dispatch.main(["--briefs", str(briefs), "--dest", str(dest)])
    err = capsys.readouterr().err
    assert code == 1
    assert err.startswith("briefs error:")
    assert "seat" in err


def test_main_briefs_missing_brief_exits_1_with_prefix(tmp_path, capsys):
    briefs = tmp_path / "briefs.json"
    dest = tmp_path / "out"
    briefs.write_text(json.dumps([{"seat": "enumerate"}]), encoding="utf-8")
    code = dispatch.main(["--briefs", str(briefs), "--dest", str(dest)])
    err = capsys.readouterr().err
    assert code == 1
    assert err.startswith("briefs error:")
    assert "brief" in err


def test_main_briefs_non_string_brief_exits_1_with_prefix(tmp_path, capsys):
    briefs = tmp_path / "briefs.json"
    dest = tmp_path / "out"
    briefs.write_text(
        json.dumps([{"seat": "enumerate", "brief": 1}]), encoding="utf-8",
    )
    code = dispatch.main(["--briefs", str(briefs), "--dest", str(dest)])
    err = capsys.readouterr().err
    assert code == 1
    assert err.startswith("briefs error:")


# --- fix pass 1: D8 main exits non-zero when a seat died -------------------


def test_main_exits_nonzero_when_a_seat_died(tmp_path, monkeypatch, capsys):
    briefs = tmp_path / "briefs.json"
    dest = tmp_path / "out"
    briefs.write_text(
        json.dumps([{"seat": "enumerate", "brief": "b"}]), encoding="utf-8",
    )

    def fake_run(seat_briefs, dest_dir, runner_for=None):
        return [{
            "seat": "enumerate",
            "runtime": "grok",
            "permission": "read",
            "ok": False,
            "error": "exit 1: boom",
            "payload": None,
            "path": str(dest / "00-enumerate.json"),
            "written": True,
        }]

    monkeypatch.setattr(dispatch, "run", fake_run)
    code = dispatch.main(["--briefs", str(briefs), "--dest", str(dest)])
    err = capsys.readouterr().err
    assert code != 0
    assert "holes" in err


# --- fix pass 1: D10 default runner_for path is actually exercised ---------


def test_default_runner_for_routes_each_seat_end_to_end(tmp_path, monkeypatch):
    """run(..., runner_for=None) must call the real default router (D10)."""
    import grok

    seen = []

    def fake_opus(prompt, schema, label, **kw):
        seen.append(("opus", label))
        return FakeResult(True, {"findings": []}, None, label)

    def fake_grok(prompt, schema, label, **kw):
        seen.append(("grok", label))
        return FakeResult(True, {"findings": []}, None, label)

    monkeypatch.setattr(dispatch.opus, "run_opus_worker", fake_opus)
    monkeypatch.setattr(dispatch.grok, "run_grok_worker", fake_grok)

    rows = dispatch.run(
        [(SEATS["refuter"], "b1"), (SEATS["enumerate"], "b2")],
        str(tmp_path),
        runner_for=None,
    )
    assert [r["seat"] for r in rows] == ["refuter#0", "enumerate#1"]
    assert all(r["ok"] for r in rows)
    assert ("opus", "seats:refuter") in seen
    assert ("grok", "seats:enumerate") in seen
    assert len(seen) == 2


# --- final-review fix: D2 findings shape floor -----------------------------


def _good_finding(**overrides):
    base = {
        "assertion": None,
        "significance": "s",
        "confidence": 1,
        "kind": "k",
    }
    base.update(overrides)
    return base


def test_findings_null_is_a_hole_naming_the_field(tmp_path):
    def runner_for(seat):
        return lambda prompt, schema, label, **kw: FakeResult(
            True, {"findings": None}, None, label)

    rows = dispatch.run(
        [(SEATS["enumerate"], "brief")], str(tmp_path), runner_for=runner_for,
    )
    assert rows[0]["ok"] is False
    assert rows[0]["payload"] is None
    assert "findings" in rows[0]["error"].lower()


def test_findings_string_is_a_hole_naming_the_field(tmp_path):
    def runner_for(seat):
        return lambda prompt, schema, label, **kw: FakeResult(
            True, {"findings": "x"}, None, label)

    rows = dispatch.run(
        [(SEATS["enumerate"], "brief")], str(tmp_path), runner_for=runner_for,
    )
    assert rows[0]["ok"] is False
    assert rows[0]["payload"] is None
    assert "findings" in rows[0]["error"].lower()


def test_findings_item_missing_required_keys_is_a_hole(tmp_path):
    def runner_for(seat):
        return lambda prompt, schema, label, **kw: FakeResult(
            True, {"findings": [{"x": 1}]}, None, label)

    rows = dispatch.run(
        [(SEATS["enumerate"], "brief")], str(tmp_path), runner_for=runner_for,
    )
    assert rows[0]["ok"] is False
    assert rows[0]["payload"] is None
    err = rows[0]["error"].lower()
    assert "0" in rows[0]["error"]  # first item index
    assert any(
        f in err
        for f in ("assertion", "significance", "kind", "confidence")
    )


def test_findings_item_empty_significance_is_a_hole(tmp_path):
    def runner_for(seat):
        return lambda prompt, schema, label, **kw: FakeResult(
            True,
            {"findings": [_good_finding(significance="")]},
            None,
            label,
        )

    rows = dispatch.run(
        [(SEATS["enumerate"], "brief")], str(tmp_path), runner_for=runner_for,
    )
    assert rows[0]["ok"] is False
    assert rows[0]["payload"] is None
    assert "0" in rows[0]["error"]
    assert "significance" in rows[0]["error"].lower()



def test_findings_empty_list_is_still_success(tmp_path):
    def runner_for(seat):
        return lambda prompt, schema, label, **kw: FakeResult(
            True, {"findings": []}, None, label)

    rows = dispatch.run(
        [(SEATS["enumerate"], "brief")], str(tmp_path), runner_for=runner_for,
    )
    assert rows[0]["ok"] is True
    assert rows[0]["payload"] == {"findings": []}


# --- final-review fix: D3 audit fields on the row --------------------------


class RichResult(FakeResult):
    def __init__(self, ok, payload, error, label, cost_usd=0.12,
                 session_id="sess-xyz", invocations=2):
        super().__init__(ok, payload, error, label)
        self.cost_usd = cost_usd
        self.session_id = session_id
        self.invocations = invocations


def test_success_row_carries_audit_fields(tmp_path):
    def runner_for(seat):
        return lambda prompt, schema, label, **kw: RichResult(
            True, {"findings": []}, None, label,
            cost_usd=0.12, session_id="sess-ok", invocations=3,
        )

    rows = dispatch.run(
        [(SEATS["enumerate"], "brief")], str(tmp_path), runner_for=runner_for,
    )
    assert rows[0]["ok"] is True
    assert rows[0]["cost_usd"] == 0.12
    assert rows[0]["session_id"] == "sess-ok"
    assert rows[0]["invocations"] == 3


def test_hole_row_carries_audit_fields(tmp_path):
    def runner_for(seat):
        return lambda prompt, schema, label, **kw: RichResult(
            False, None, "exit 1: boom", label,
            cost_usd=0.05, session_id="sess-fail", invocations=1,
        )

    rows = dispatch.run(
        [(SEATS["enumerate"], "brief")], str(tmp_path), runner_for=runner_for,
    )
    assert rows[0]["ok"] is False
    assert rows[0]["cost_usd"] == 0.05
    assert rows[0]["session_id"] == "sess-fail"
    assert rows[0]["invocations"] == 1


class BareResult:
    """Launcher result with no cost_usd / session_id / invocations attrs."""

    def __init__(self, ok, payload, error, label):
        self.ok = ok
        self.payload = payload
        self.error = error
        self.label = label


def test_launcher_without_audit_attrs_is_not_a_hole(tmp_path):
    def runner_for(seat):
        return lambda prompt, schema, label, **kw: BareResult(
            True, {"findings": []}, None, label)

    rows = dispatch.run(
        [(SEATS["enumerate"], "brief")], str(tmp_path), runner_for=runner_for,
    )
    assert rows[0]["ok"] is True
    assert "cost_usd" in rows[0]
    assert "session_id" in rows[0]
    assert "invocations" in rows[0]


# --- per-seat cwd + tools through dispatch ---


def test_three_element_seat_briefs_passes_cwd_to_launcher(tmp_path):
    seen = []

    def runner_for(seat):
        def go(prompt, schema, label, **kw):
            seen.append(kw)
            return FakeResult(True, {"findings": []}, None, label)
        return go

    rows = dispatch.run(
        [(SEATS["implement"], "brief", "/tmp/seat-implement-1")],
        str(tmp_path), runner_for=runner_for,
    )
    assert rows[0]["ok"] is True
    assert len(seen) == 1
    assert seen[0].get("cwd") == "/tmp/seat-implement-1"
    # tools must also reach the launcher from the seat catalogue entry
    assert "tools" in seen[0]
    assert list(seen[0]["tools"]) == list(SEATS["implement"].tools)


def test_two_element_seat_briefs_still_works_and_passes_no_cwd(tmp_path):
    seen = []

    def runner_for(seat):
        def go(prompt, schema, label, **kw):
            seen.append(kw)
            return FakeResult(True, {"findings": []}, None, label)
        return go

    rows = dispatch.run(
        [(SEATS["enumerate"], "brief")], str(tmp_path), runner_for=runner_for,
    )
    assert rows[0]["ok"] is True
    assert len(seen) == 1
    assert seen[0].get("cwd") is None
    assert "tools" in seen[0]
    assert list(seen[0]["tools"]) == list(SEATS["enumerate"].tools)


def test_main_reads_cwd_from_briefs_and_rejects_non_string(tmp_path, monkeypatch, capsys):
    briefs = tmp_path / "briefs.json"
    dest = tmp_path / "out"
    # Non-string cwd is a briefs error.
    briefs.write_text(
        json.dumps([{"seat": "enumerate", "brief": "b", "cwd": 1}]),
        encoding="utf-8",
    )
    code = dispatch.main(["--briefs", str(briefs), "--dest", str(dest)])
    err = capsys.readouterr().err
    assert code == 1
    assert err.startswith("briefs error:")
    assert "cwd" in err

    # String cwd is read and handed to validate (inspection seat: plan refuses).
    import subprocess
    wt = tmp_path / "wt"
    wt.mkdir()
    subprocess.run(["git", "init"], cwd=str(wt), check=True, capture_output=True)
    briefs.write_text(
        json.dumps([{
            "seat": "enumerate", "brief": "b", "cwd": str(wt),
        }]),
        encoding="utf-8",
    )
    code = dispatch.main(["--briefs", str(briefs), "--dest", str(dest)])
    err = capsys.readouterr().err
    assert code == 1
    assert err.startswith("plan error:")



# Runtime substitution. Added 2026-08-06 while grok is suspended
# (d-ah-20260805-014): the catalogue pins fifteen of sixteen seats to grok, and
# the standing rule is that a grok-pinned asset is rerun elsewhere rather than
# obeyed. The substitution is an explicit flag, never a default, so a run that
# used it says so in its own command line.


def test_codex_routes_to_its_own_launcher():
    import codex
    seat = dataclasses.replace(SEATS["enumerate"], runtime="codex")
    assert dispatch.default_runner_for(seat) is codex.run_codex_worker


def test_an_unknown_runtime_still_raises_naming_the_three():
    seat = dataclasses.replace(SEATS["enumerate"], runtime="gemini")
    with pytest.raises(ValueError) as exc:
        dispatch.default_runner_for(seat)
    assert "codex" in str(exc.value)


def test_a_substituted_seat_records_the_runtime_that_actually_ran(tmp_path):
    """Not the runtime the catalogue names.

    The panel's independence is read off these rows: the refuter is pinned
    off-vendor precisely so a reader can see two vendors in the directory. A
    row saying `grok` for work codex did is worse than no row at all.
    """
    seats, moved = dispatch.apply_substitutions(
        [SEATS["enumerate"], SEATS["refuter"]], {"grok": "codex"},
    )
    assert [s.runtime for s in seats] == ["codex", "opus"]
    assert moved == [("enumerate", "grok", "codex")]

    def runner_for(seat):
        assert seat.runtime == "codex"
        return lambda prompt, schema, label, **kw: FakeResult(
            True, {"findings": []}, None, label)

    rows = dispatch.run([(seats[0], "b")], str(tmp_path), runner_for=runner_for)
    assert rows[0]["runtime"] == "codex"
    assert json.load(open(rows[0]["path"], encoding="utf-8"))["runtime"] == "codex"


def test_no_substitution_leaves_every_seat_alone():
    seats, moved = dispatch.apply_substitutions([SEATS["enumerate"]], {})
    assert moved == []
    assert seats[0] is SEATS["enumerate"]


def test_a_substitution_must_name_two_known_runtimes():
    assert dispatch.parse_substitutions(["grok=codex"]) == {"grok": "codex"}
    for bad in ("grok", "grok=", "=codex", "grok=gemini", "gemini=codex",
                "grok=codex=opus", "grok=grok"):
        with pytest.raises(ValueError):
            dispatch.parse_substitutions([bad])


def test_a_chained_substitution_is_refused():
    """grok=codex,codex=opus would resolve differently by iteration order."""
    with pytest.raises(ValueError) as exc:
        dispatch.parse_substitutions(["grok=codex", "codex=opus"])
    assert "chain" in str(exc.value)
    with pytest.raises(ValueError):
        dispatch.parse_substitutions(["grok=codex", "grok=opus"])


def test_main_reports_a_bad_substitution_before_running_anything(tmp_path, capsys):
    briefs = tmp_path / "briefs.json"
    briefs.write_text(json.dumps([{"seat": "enumerate", "brief": "b"}]),
                      encoding="utf-8")
    dest = tmp_path / "out"
    code = dispatch.main([
        "--briefs", str(briefs), "--dest", str(dest),
        "--substitute-runtime", "grok=gemini",
    ])
    assert code == 1
    assert capsys.readouterr().err.startswith("substitution error:")
    assert not dest.exists()


def test_audit_fields_carry_tokens():
    class Res:
        cost_usd = 1.0
        session_id = "s"
        invocations = 1
        tokens = {"input_tokens": 5, "cached_input_tokens": None,
                  "output_tokens": 2}
    assert dispatch._audit_fields(Res())["tokens"] == {
        "input_tokens": 5, "cached_input_tokens": None, "output_tokens": 2,
    }


def test_audit_fields_tokens_default_none_when_launcher_omits_them():
    class Old:
        pass
    assert dispatch._audit_fields(Old())["tokens"] is None


# --- Task 4: v2 finding shape floor ----------------------------------------


def _finding(**over):
    base = {"assertion": None, "significance": "why it matters",
            "confidence": 3, "kind": "gap"}
    base.update(over)
    return base


def test_v2_floor_accepts_a_null_assertion():
    assert dispatch._payload_findings_error({"findings": [_finding()]}) is None


def test_v2_floor_accepts_a_flat_assertion_object():
    a = {"type": "text_at", "path": "p.py", "line": 1, "text": "hello there"}
    assert dispatch._payload_findings_error(
        {"findings": [_finding(assertion=a)]}) is None


def test_v2_floor_requires_the_assertion_key_even_when_null():
    bad = {"significance": "s", "confidence": 3, "kind": "k"}
    err = dispatch._payload_findings_error({"findings": [bad]})
    assert err is not None and "assertion" in err


def test_v2_floor_rejects_a_non_object_non_null_assertion():
    # Type guard must be distinguished from the unknown-key check: a string
    # still reaches set(assertion) and fails on character keys, so a bare
    # "assertion" substring would pass against a broken type guard. Assert on
    # the "object or null" wording and the type name instead.
    cases = (
        (5, "int"),
        (["text_at"], "list"),
        (3.5, "float"),
        ("text_at p.py:1", "str"),
    )
    for bad, type_name in cases:
        err = dispatch._payload_findings_error(
            {"findings": [_finding(assertion=bad)]})
        assert err is not None, f"assertion={bad!r} should be refused"
        assert "object or null" in err, (
            f"assertion={bad!r}: type guard message missing, got {err!r}"
        )
        assert type_name in err, (
            f"assertion={bad!r}: expected type name {type_name!r} in {err!r}"
        )


def test_v2_floor_rejects_confidence_outside_one_to_five():
    for bad in (0, 6, -1, 88):
        err = dispatch._payload_findings_error(
            {"findings": [_finding(confidence=bad)]})
        assert err is not None, f"confidence {bad} should be refused"
    assert dispatch._payload_findings_error(
        {"findings": [_finding(confidence=True)]}) is not None


def test_v2_floor_does_not_judge_assertion_contents():
    # A wrong type value and a missing per-type field are the verifier's
    # business (malformed, one ledger row) -- not a hole for the whole seat.
    a = {"type": "no_such_type", "value": 3}
    assert dispatch._payload_findings_error(
        {"findings": [_finding(assertion=a)]}) is None


def test_v2_floor_rejects_unknown_assertion_keys():
    a = {"type": "text_at", "path": "p.py", "shell_command": "rm -rf /"}
    err = dispatch._payload_findings_error(
        {"findings": [_finding(assertion=a)]})
    assert err is not None and "shell_command" in err


def test_v2_floor_still_accepts_the_empty_findings_list():
    assert dispatch._payload_findings_error({"findings": []}) is None


def test_v1_finding_is_refused_by_the_v2_floor():
    v1 = {"claim": "c", "evidence": "e", "confidence": 3, "kind": "k"}
    assert dispatch._payload_findings_error({"findings": [v1]}) is not None
