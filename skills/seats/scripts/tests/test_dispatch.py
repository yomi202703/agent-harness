import dataclasses
import hashlib
import json
import os
import subprocess

import pytest

import catalog
import dispatch
import ledger
import plan
import verify
import worker

# The catalogue ships roles; a test that routes a seat needs the runtime the
# role resolves to, which is what dispatch.main does before it dispatches.
# There is no default runtime any more -- a run says which, or is refused --
# so these tests name one, the way a run does. codex, the standing choice:
# the routing tests below need `default` and `contrast` to land on two
# different launchers, and naming a runtime that no role may pick any more
# would make them assert a route no run takes.
import runtimes  # noqa: E402

# Set, not setdefault: the machine carries a standing choice in its own
# environment now, and a test that inherited it would assert whatever
# the owner last picked.
os.environ[runtimes.DEFAULT_ENV] = "codex"
SEATS = {s.id: s for s in
         dispatch.resolve_roles(catalog.load(catalog.DEFAULT_PATH))[0]}

# Every dispatch below is a panel with no `external` seat, which the
# shipped check refuses. These fixtures are about the launcher, the
# ledger and the verdict plumbing, so each one states the omission the
# way a real run would, rather than carrying a seat it never reads.
_MECHANICS_REASON = (
    "launcher mechanics fixture: this file tests dispatch, not the panel"
)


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
    import codex
    import opus

    assert dispatch.default_runner_for(SEATS["refuter"]) is opus.run_opus_worker
    assert (dispatch.default_runner_for(SEATS["enumerate"])
            is codex.run_codex_worker)


def test_findings_schema_allows_an_empty_result():
    schema = dispatch.FINDINGS_SCHEMA
    assert schema["required"] == ["findings"]
    assert schema["properties"]["findings"]["type"] == "array"
    item = schema["properties"]["findings"]["items"]
    assert set(item["required"]) == {
        "assertion", "significance", "kind",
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
    code = dispatch.main(["--without-external", _MECHANICS_REASON, "--briefs", str(briefs), "--dest", str(dest)])
    err = capsys.readouterr().err
    assert code == 1
    assert err.startswith("catalogue error:")
    assert "plan error:" not in err

    monkeypatch.setattr(dispatch.catalog, "load", real_load)
    briefs.write_text(
        json.dumps([{"seat": "nosuchseat", "brief": "b"}]),
        encoding="utf-8",
    )
    code = dispatch.main(["--without-external", _MECHANICS_REASON, "--briefs", str(briefs), "--dest", str(dest)])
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
            {"findings": [{"assertion": None, "significance": "KEEP_ME", "kind": "k"}],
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
            True, {"findings": [{"assertion": None, "significance": "KEEP_ME", "kind": "k"}]},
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
    code = dispatch.main(["--without-external", _MECHANICS_REASON, "--briefs", str(briefs), "--dest", str(dest)])
    err = capsys.readouterr().err
    assert code == 1
    assert err.startswith("briefs error:")


def test_main_briefs_null_exits_1_with_prefix(tmp_path, capsys):
    briefs = tmp_path / "briefs.json"
    dest = tmp_path / "out"
    briefs.write_text("null", encoding="utf-8")
    code = dispatch.main(["--without-external", _MECHANICS_REASON, "--briefs", str(briefs), "--dest", str(dest)])
    err = capsys.readouterr().err
    assert code == 1
    assert err.startswith("briefs error:")


def test_main_briefs_missing_seat_exits_1_with_prefix(tmp_path, capsys):
    briefs = tmp_path / "briefs.json"
    dest = tmp_path / "out"
    briefs.write_text(json.dumps([{"brief": "b"}]), encoding="utf-8")
    code = dispatch.main(["--without-external", _MECHANICS_REASON, "--briefs", str(briefs), "--dest", str(dest)])
    err = capsys.readouterr().err
    assert code == 1
    assert err.startswith("briefs error:")
    assert "seat" in err


def test_main_briefs_missing_brief_exits_1_with_prefix(tmp_path, capsys):
    briefs = tmp_path / "briefs.json"
    dest = tmp_path / "out"
    briefs.write_text(json.dumps([{"seat": "enumerate"}]), encoding="utf-8")
    code = dispatch.main(["--without-external", _MECHANICS_REASON, "--briefs", str(briefs), "--dest", str(dest)])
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
    code = dispatch.main(["--without-external", _MECHANICS_REASON, "--briefs", str(briefs), "--dest", str(dest)])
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
    code = dispatch.main(["--without-external", _MECHANICS_REASON, "--briefs", str(briefs), "--dest", str(dest)])
    err = capsys.readouterr().err
    assert code != 0
    assert "holes" in err


# --- fix pass 1: D10 default runner_for path is actually exercised ---------


def test_default_runner_for_routes_each_seat_end_to_end(tmp_path, monkeypatch):
    """run(..., runner_for=None) must call the real default router (D10).

    The router resolves a launcher through the runtime table now, so the
    patch lands on the adapter modules themselves rather than on names
    dispatch.py re-exports; dispatch.py imports no vendor module at all.
    """
    import codex
    import opus

    seen = []

    def fake_opus(prompt, schema, label, **kw):
        seen.append(("opus", label))
        return FakeResult(True, {"findings": []}, None, label)

    def fake_codex(prompt, schema, label, **kw):
        seen.append(("codex", label))
        return FakeResult(True, {"findings": []}, None, label)

    monkeypatch.setattr(opus, "run_opus_worker", fake_opus)
    monkeypatch.setattr(codex, "run_codex_worker", fake_codex)

    rows = dispatch.run(
        [(SEATS["refuter"], "b1"), (SEATS["enumerate"], "b2")],
        str(tmp_path),
        runner_for=None,
    )
    assert [r["seat"] for r in rows] == ["refuter#0", "enumerate#1"]
    assert all(r["ok"] for r in rows)
    assert ("opus", "seats:refuter") in seen
    assert ("codex", "seats:enumerate") in seen
    assert len(seen) == 2


# --- final-review fix: D2 findings shape floor -----------------------------


def _good_finding(**overrides):
    base = {
        "assertion": None,
        "significance": "s",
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
        for f in ("assertion", "significance", "kind")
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
    code = dispatch.main(["--without-external", _MECHANICS_REASON, "--briefs", str(briefs), "--dest", str(dest)])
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
    code = dispatch.main(["--without-external", _MECHANICS_REASON, "--briefs", str(briefs), "--dest", str(dest)])
    err = capsys.readouterr().err
    assert code == 1
    assert err.startswith("plan error:")



# Runtime substitution. Added 2026-08-06 during the grok suspension
# (d-ah-20260805-014, ended by d-ah-20260810-001): the catalogue pins fifteen of
# sixteen seats to grok, and the standing rule is that an asset pinned to an
# unreachable runtime is rerun elsewhere rather than edited. The substitution is an explicit flag, never a default, so a run that
# used it says so in its own command line.


def test_codex_routes_to_its_own_launcher():
    import codex
    seat = dataclasses.replace(SEATS["enumerate"], runtime="codex")
    assert dispatch.default_runner_for(seat) is codex.run_codex_worker


def test_chatgpt_routes_to_its_own_launcher():
    import chatgpt
    seat = dataclasses.replace(SEATS["enumerate"], runtime="chatgpt")
    assert dispatch.default_runner_for(seat) is chatgpt.run_chatgpt_worker


def test_an_unknown_runtime_still_raises_naming_the_three():
    seat = dataclasses.replace(SEATS["enumerate"], runtime="gemini")
    with pytest.raises(ValueError) as exc:
        dispatch.default_runner_for(seat)
    assert "codex" in str(exc.value)


def test_a_substituted_seat_records_the_runtime_that_actually_ran(tmp_path):
    """Not the runtime the catalogue names.

    The panel's independence is read off these rows: the refuter is pinned
    off-vendor precisely so a reader can see two vendors in the directory. A
    row naming the runtime that was asked for is worse than no row at all.
    """
    seats, moved = dispatch.apply_substitutions(
        [SEATS["enumerate"], SEATS["refuter"]], {"codex": "opus"},
    )
    assert [s.runtime for s in seats] == ["opus", "opus"]
    assert moved == [("enumerate", "codex", "opus")]

    def runner_for(seat):
        assert seat.runtime == "opus"
        return lambda prompt, schema, label, **kw: FakeResult(
            True, {"findings": []}, None, label)

    rows = dispatch.run([(seats[0], "b")], str(tmp_path), runner_for=runner_for)
    assert rows[0]["runtime"] == "opus"
    assert json.load(open(rows[0]["path"], encoding="utf-8"))["runtime"] == "opus"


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
    code = dispatch.main(["--without-external", _MECHANICS_REASON, 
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
            "kind": "gap"}
    base.update(over)
    return base


def test_v2_floor_accepts_a_null_assertion():
    assert dispatch._payload_findings_error({"findings": [_finding()]}) is None


def test_v2_floor_accepts_a_flat_assertion_object():
    a = {"type": "text_at", "path": "p.py", "line": 1, "text": "hello there"}
    assert dispatch._payload_findings_error(
        {"findings": [_finding(assertion=a)]}) is None


def test_v2_floor_requires_the_assertion_key_even_when_null():
    bad = {"significance": "s", "kind": "k"}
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
    v1 = {"claim": "c", "evidence": "e", "kind": "k"}
    assert dispatch._payload_findings_error({"findings": [v1]}) is not None


def test_mode_is_verifiable_only_when_an_answer_key_is_given():
    assert dispatch.mode_for(None) == "judgment"
    assert dispatch.mode_for("/some/key.json") == "verifiable"


def test_root_for_gives_a_writing_seat_its_own_cwd():
    # Context §4: rows carry instance ids (Task 8). Key and look up by
    # instance id, including the bake-off case of two implement seats.
    root_for = dispatch.make_root_for(
        run_root="/main",
        cwd_by_seat={
            "implement#0": "/wt/implement-1",
            "implement#1": "/wt/implement-2",
        })
    assert root_for("implement#0") == "/wt/implement-1"
    assert root_for("implement#1") == "/wt/implement-2"
    assert root_for("refuter#0") == "/main"


def test_baseline_entry_does_not_consult_the_catalogue():
    entry = dispatch.baseline_entry("the common part only", runtime="grok")
    assert entry.id == "baseline"
    assert entry.permission == "read"
    # It has no withhold, which is exactly why it cannot be a catalogue seat.
    assert entry.withhold == ()


def test_split_baseline_returns_none_when_there_was_no_baseline():
    rows = [{"seat": "refuter#0", "ok": True, "payload": {"findings": []}}]
    seat_rows, baseline_row = dispatch.split_baseline(rows)
    assert len(seat_rows) == 1 and baseline_row is None


def test_ledger_file_records_the_answer_key_hash(tmp_path):
    key = tmp_path / "key.json"
    raw = json.dumps(
        [{"type": "text_at", "path": "a.py", "line": 1, "text": "target"}])
    key.write_text(raw, encoding="utf-8")
    expected = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    out = dispatch.build_ledger(
        run_id="r1", mode="verifiable", seat_rows=[], verdicts={},
        seats={}, holes=(), answer_key=str(key), baseline_row=None)
    assert out["answer_key_sha256"] == expected
    assert out["mode"] == "verifiable"


def test_ledger_file_has_no_key_hash_in_judgment_mode():
    out = dispatch.build_ledger(
        run_id="r1", mode="judgment", seat_rows=[], verdicts={},
        seats={}, holes=(), answer_key=None, baseline_row=None)
    assert out["answer_key_sha256"] is None
    assert "accuracy" not in out or out["accuracy"] is None


def test_end_to_end_run_produces_a_ledger_and_a_screen(tmp_path, monkeypatch,
                                                       capsys):
    tree = tmp_path / "tree"
    tree.mkdir()
    (tree / "target.py").write_text("MAX_INSPECT = 12\n", encoding="utf-8")
    dest = tmp_path / "dest"
    briefs = tmp_path / "briefs.json"
    briefs.write_text(json.dumps([{"seat": "refuter", "brief": "b"}]),
                      encoding="utf-8")

    def fake_runner_for(seat):
        # permission is not optional in the launcher contract. dispatch passes
        # it unconditionally rather than inspecting the signature the way it
        # does for cwd: a launcher that quietly dropped a containment argument
        # would run uncontained and say nothing, so the TypeError is the
        # feature.
        def launcher(brief, schema, label, tools=None, cwd=None,
                     permission="read"):
            return worker.WorkerResult(
                True,
                {"findings": [
                    {"assertion": {"type": "text_at", "path": "target.py",
                                   "line": 1, "text": "MAX_INSPECT = 12"},
                     "significance": "the cap is what the doc says", "kind": "attribution"},
                    {"assertion": {"type": "text_at", "path": "target.py",
                                   "line": 1, "text": "MAX_INSPECT = 99"},
                     "significance": "a claim that is simply false", "kind": "attribution"},
                ]},
                None, label, cost_usd=1.25,
                tokens={"input_tokens": 1000, "cached_input_tokens": 0,
                        "output_tokens": 10},
            )
        return launcher

    real_run = dispatch.run
    monkeypatch.setattr(
        dispatch, "run",
        lambda sb, d, runner_for=None: real_run(sb, d, fake_runner_for))
    code = dispatch.main(["--without-external", _MECHANICS_REASON, "--briefs", str(briefs), "--dest", str(dest),
                          "--cwd", str(tree)])
    assert code == 0
    record = json.loads((dest / "ledger.json").read_text())
    assert record["mode"] == "judgment"
    # Instance-id wire spelling (Task 8): the row is refuter#0, not refuter.
    assert record["seats"]["refuter#0"]["held"] == 1
    assert record["seats"]["refuter#0"]["refuted"] == 1
    assert record["seats"]["refuter#0"]["refuted_rate"] == 0.5
    screen = capsys.readouterr().out
    # Context §9: parse the integer; do not match a fragment of "refuted 10".
    header = next(ln for ln in screen.splitlines() if ln.startswith("subjects"))
    refuted_count = int(header.split("refuted ", 1)[1].split()[0])
    assert refuted_count == 1
    # Body rows of the refuted section (not the banner, not a free substring).
    # render prints the *actual* line that disproved the claim, not the claim
    # text itself (ledger._refuted_reason → detail["actual"]), so the false
    # claim "MAX_INSPECT = 99" never appears on the screen. Pin the row that
    # is there: one indented body line for refuter#0 / text_at / target.py,
    # carrying the actual "MAX_INSPECT = 12", and require header count ==
    # body count so a "refuted 1" over "(none)" cannot pass.
    lines = screen.splitlines()
    start = next(i for i, ln in enumerate(lines) if ln.startswith("─ refuted"))
    # To the NEXT banner, not to `─ seats`: the screen grows blocks between
    # the two, and a parse pinned to the seats banner counts one of them as a
    # refuted row.
    end = next(i for i, ln in enumerate(lines[start + 1:], start + 1)
               if ln.startswith("─"))
    refuted_rows = [ln for ln in lines[start + 1:end] if ln.startswith("  ")]
    assert len(refuted_rows) == refuted_count == 1
    row = refuted_rows[0]
    assert "refuter#0" in row
    assert "text_at" in row
    assert "target.py" in row
    assert "MAX_INSPECT = 12" in row
    assert "(none)" not in row


# --- Task 13 fix round: main composition coverage -------------------------


def _git_tree(path):
    """Make path a bare git worktree (for writing-seat cwd / --cwd)."""
    path.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["git", "init"], cwd=str(path), check=True, capture_output=True,
    )
    return path


def _ok_row(seat_id, runtime="grok", permission="read", findings=None,
            path="x.json"):
    return {
        "seat": seat_id,
        "runtime": runtime,
        "permission": permission,
        "ok": True,
        "error": None,
        "payload": {"findings": findings if findings is not None else []},
        "path": path,
        "written": True,
    }


def _dead_row(seat_id, runtime="grok", permission="read", path="x.json"):
    return {
        "seat": seat_id,
        "runtime": runtime,
        "permission": permission,
        "ok": False,
        "error": "exit 1: boom",
        "payload": None,
        "path": path,
        "written": True,
    }


def _parse_subjects_header(screen):
    """Parse the four header integers; not a substring match (Task 12)."""
    header = next(ln for ln in screen.splitlines() if ln.startswith("subjects"))
    # "subjects N distinct | refuted A  interpretive B  malformed C  unverifiable D"
    after = header.split("|", 1)[1]
    parts = after.split()
    # parts: refuted, A, interpretive, B, malformed, C, unverifiable, D
    return {
        "refuted": int(parts[1]),
        "interpretive": int(parts[3]),
        "malformed": int(parts[5]),
        "unverifiable": int(parts[7]),
    }


def _parse_seats_nm(screen):
    """Parse seats N/M from the run header as two integers."""
    line = next(ln for ln in screen.splitlines() if ln.startswith("run "))
    token = line.split("seats ", 1)[1].split()[0]
    n_s, m_s = token.split("/")
    return int(n_s), int(m_s)


def test_main_keys_cwd_by_seat_by_instance_id(tmp_path, monkeypatch):
    """main builds cwd_by_seat with instance ids, not catalogue ids.

    Kills: keying by seat.id (bake-off collapses) and f\"{seat.id}#{index+1}\"
    (off-by-one).
    """
    tree = _git_tree(tmp_path / "tree")
    wt0 = _git_tree(tmp_path / "wt-implement-0")
    wt1 = _git_tree(tmp_path / "wt-implement-1")
    dest = tmp_path / "dest"
    briefs = tmp_path / "briefs.json"
    briefs.write_text(json.dumps([
        {"seat": "implement", "brief": "b0", "cwd": str(wt0)},
        {"seat": "implement", "brief": "b1", "cwd": str(wt1)},
        {"seat": "refuter", "brief": "inspect"},
    ]), encoding="utf-8")

    def fake_run(seat_briefs, dest_dir, runner_for=None):
        return [
            _ok_row("implement#0", permission="write",
                    path=str(dest / "00-implement.json")),
            _ok_row("implement#1", permission="write",
                    path=str(dest / "01-implement.json")),
            _ok_row("refuter#2", runtime="opus",
                    path=str(dest / "02-refuter.json")),
        ]

    captured = {}

    def fake_verify(rows, root_for, rev, sandboxed=True, **kw):
        captured["root_for"] = root_for
        captured["sandboxed"] = sandboxed
        return {}

    monkeypatch.setattr(dispatch, "run", fake_run)
    monkeypatch.setattr(dispatch.verify, "run_verification", fake_verify)

    code = dispatch.main(["--without-external", _MECHANICS_REASON, 
        "--briefs", str(briefs), "--dest", str(dest), "--cwd", str(tree),
    ])
    assert code == 0
    root_for = captured["root_for"]
    assert root_for("implement#0") == str(wt0)
    assert root_for("implement#1") == str(wt1)
    assert root_for("implement#0") != root_for("implement#1")


def test_main_inspection_seat_falls_back_to_run_root(tmp_path, monkeypatch):
    """Inspection seats have no cwd entry; root_for returns the run root."""
    tree = _git_tree(tmp_path / "tree")
    wt0 = _git_tree(tmp_path / "wt-implement-0")
    wt1 = _git_tree(tmp_path / "wt-implement-1")
    dest = tmp_path / "dest"
    briefs = tmp_path / "briefs.json"
    briefs.write_text(json.dumps([
        {"seat": "implement", "brief": "b0", "cwd": str(wt0)},
        {"seat": "implement", "brief": "b1", "cwd": str(wt1)},
        {"seat": "refuter", "brief": "inspect"},
    ]), encoding="utf-8")

    def fake_run(seat_briefs, dest_dir, runner_for=None):
        return [
            _ok_row("implement#0", permission="write"),
            _ok_row("implement#1", permission="write"),
            _ok_row("refuter#2", runtime="opus"),
        ]

    captured = {}

    def fake_verify(rows, root_for, rev, sandboxed=True, **kw):
        captured["root_for"] = root_for
        return {}

    monkeypatch.setattr(dispatch, "run", fake_run)
    monkeypatch.setattr(dispatch.verify, "run_verification", fake_verify)

    code = dispatch.main(["--without-external", _MECHANICS_REASON, 
        "--briefs", str(briefs), "--dest", str(dest), "--cwd", str(tree),
    ])
    assert code == 0
    run_root = os.path.abspath(str(tree))
    assert captured["root_for"]("refuter#2") == run_root
    # Catalogue-id lookup must not accidentally resolve a writing seat's cwd.
    assert captured["root_for"]("refuter") == run_root


def test_main_header_counts_panel_verdicts_only(tmp_path, monkeypatch, capsys):
    """Header integers come from the panel, not the baseline.

    Kills: return dict(verdicts); filter by catalogue id; hand render
    all_verdicts while metrics keep panel_verdicts.
    """
    tree = _git_tree(tmp_path / "tree")
    dest = tmp_path / "dest"
    briefs = tmp_path / "briefs.json"
    briefs.write_text(
        json.dumps([{"seat": "refuter", "brief": "b"}]), encoding="utf-8",
    )
    baseline = tmp_path / "baseline.txt"
    baseline.write_text("common part only", encoding="utf-8")

    calls = {"n": 0}

    def fake_run(seat_briefs, dest_dir, runner_for=None):
        calls["n"] += 1
        if calls["n"] == 1:
            return [_ok_row(
                "refuter#0", runtime="opus",
                findings=[
                    {"assertion": None, "significance": "s0", "kind": "k"},
                    {"assertion": None, "significance": "s1", "kind": "k"},
                ],
            )]
        return [_ok_row(
            "baseline#0",
            findings=[
                {"assertion": None, "significance": "b0", "kind": "k"},
                {"assertion": None, "significance": "b1", "kind": "k"},
                {"assertion": None, "significance": "b2", "kind": "k"},
            ],
        )]

    def fake_verify(rows, root_for, rev, sandboxed=True, **kw):
        return {
            ("refuter#0", 0): verify.Verdict(
                verdict="held", root="/r", checked_at_rev="abc"),
            ("refuter#0", 1): verify.Verdict(
                verdict="interpretive", root="/r", checked_at_rev="abc"),
            ("baseline#0", 0): verify.Verdict(
                verdict="interpretive", root="/r", checked_at_rev="abc"),
            ("baseline#0", 1): verify.Verdict(
                verdict="malformed:x", root="/r", checked_at_rev="abc"),
            ("baseline#0", 2): verify.Verdict(
                verdict="unverifiable:y", root="/r", checked_at_rev="abc"),
        }

    monkeypatch.setattr(dispatch, "run", fake_run)
    monkeypatch.setattr(dispatch.verify, "run_verification", fake_verify)

    code = dispatch.main(["--without-external", _MECHANICS_REASON, 
        "--briefs", str(briefs), "--dest", str(dest), "--cwd", str(tree),
        "--baseline", str(baseline),
    ])
    assert code == 0
    screen = capsys.readouterr().out
    counts = _parse_subjects_header(screen)
    assert counts["refuted"] == 0
    assert counts["interpretive"] == 1
    assert counts["malformed"] == 0
    assert counts["unverifiable"] == 0


def test_main_dead_baseline_is_a_hole_and_run_not_green(
        tmp_path, monkeypatch, capsys):
    """A dead baseline is a hole; main returns 1; seats N/M is panel-only.

    Kills: computing dead over seat_rows (baseline hole disappears, exit 0).
    """
    tree = _git_tree(tmp_path / "tree")
    dest = tmp_path / "dest"
    briefs = tmp_path / "briefs.json"
    briefs.write_text(
        json.dumps([{"seat": "refuter", "brief": "b"}]), encoding="utf-8",
    )
    baseline = tmp_path / "baseline.txt"
    baseline.write_text("common part only", encoding="utf-8")

    calls = {"n": 0}

    def fake_run(seat_briefs, dest_dir, runner_for=None):
        calls["n"] += 1
        if calls["n"] == 1:
            return [_ok_row("refuter#0", runtime="opus")]
        return [_dead_row("baseline#0")]

    monkeypatch.setattr(dispatch, "run", fake_run)
    monkeypatch.setattr(
        dispatch.verify, "run_verification",
        lambda *a, **k: {},
    )

    code = dispatch.main(["--without-external", _MECHANICS_REASON, 
        "--briefs", str(briefs), "--dest", str(dest), "--cwd", str(tree),
        "--baseline", str(baseline),
    ])
    assert code == 1
    record = json.loads((dest / "ledger.json").read_text(encoding="utf-8"))
    assert "baseline#0" in record["holes"]
    screen = capsys.readouterr().out
    n, m = _parse_seats_nm(screen)
    assert m == 1  # panel only; baseline is not a panel seat
    assert n == 1  # the one panel seat landed


def test_main_ledger_records_baseline_instance_id(tmp_path, monkeypatch):
    """record['baseline'] is the instance id, or None when no --baseline.

    Kills: \"baseline\": None always.
    """
    tree = _git_tree(tmp_path / "tree")
    dest = tmp_path / "dest"
    briefs = tmp_path / "briefs.json"
    briefs.write_text(
        json.dumps([{"seat": "refuter", "brief": "b"}]), encoding="utf-8",
    )
    baseline = tmp_path / "baseline.txt"
    baseline.write_text("common part only", encoding="utf-8")

    calls = {"n": 0}

    def fake_run(seat_briefs, dest_dir, runner_for=None):
        calls["n"] += 1
        if calls["n"] == 1:
            return [_ok_row("refuter#0", runtime="opus")]
        return [_ok_row("baseline#0")]

    monkeypatch.setattr(dispatch, "run", fake_run)
    monkeypatch.setattr(
        dispatch.verify, "run_verification",
        lambda *a, **k: {},
    )

    code = dispatch.main(["--without-external", _MECHANICS_REASON, 
        "--briefs", str(briefs), "--dest", str(dest), "--cwd", str(tree),
        "--baseline", str(baseline),
    ])
    assert code == 0
    record = json.loads((dest / "ledger.json").read_text(encoding="utf-8"))
    assert record["baseline"] == "baseline#0"

    dest2 = tmp_path / "dest2"
    calls["n"] = 0

    def fake_run_panel_only(seat_briefs, dest_dir, runner_for=None):
        return [_ok_row("refuter#0", runtime="opus")]

    monkeypatch.setattr(dispatch, "run", fake_run_panel_only)
    code = dispatch.main(["--without-external", _MECHANICS_REASON, 
        "--briefs", str(briefs), "--dest", str(dest2), "--cwd", str(tree),
    ])
    assert code == 0
    record2 = json.loads((dest2 / "ledger.json").read_text(encoding="utf-8"))
    assert record2["baseline"] is None


def test_main_baseline_verdicts_hold_only_baseline_keys(
        tmp_path, monkeypatch):
    """baseline_verdicts keys are the baseline's; none appear in verdicts.

    Kills: if sid != baseline_id (inverted filter).
    """
    tree = _git_tree(tmp_path / "tree")
    dest = tmp_path / "dest"
    briefs = tmp_path / "briefs.json"
    briefs.write_text(
        json.dumps([{"seat": "refuter", "brief": "b"}]), encoding="utf-8",
    )
    baseline = tmp_path / "baseline.txt"
    baseline.write_text("common part only", encoding="utf-8")

    calls = {"n": 0}

    def fake_run(seat_briefs, dest_dir, runner_for=None):
        calls["n"] += 1
        if calls["n"] == 1:
            return [_ok_row(
                "refuter#0", runtime="opus",
                findings=[{
                    "assertion": None, "significance": "s", "kind": "k",
                }],
            )]
        return [_ok_row(
            "baseline#0",
            findings=[{
                "assertion": None, "significance": "b", "kind": "k",
            }],
        )]

    def fake_verify(rows, root_for, rev, sandboxed=True, **kw):
        return {
            ("refuter#0", 0): verify.Verdict(
                verdict="held", root="/r", checked_at_rev="abc"),
            ("baseline#0", 0): verify.Verdict(
                verdict="interpretive", root="/r", checked_at_rev="abc"),
        }

    monkeypatch.setattr(dispatch, "run", fake_run)
    monkeypatch.setattr(dispatch.verify, "run_verification", fake_verify)

    code = dispatch.main(["--without-external", _MECHANICS_REASON, 
        "--briefs", str(briefs), "--dest", str(dest), "--cwd", str(tree),
        "--baseline", str(baseline),
    ])
    assert code == 0
    record = json.loads((dest / "ledger.json").read_text(encoding="utf-8"))
    assert set(record["baseline_verdicts"]) == {"baseline#0|0"}
    assert "baseline#0|0" not in record["verdicts"]
    assert "refuter#0|0" in record["verdicts"]
    assert "refuter#0|0" not in record["baseline_verdicts"]


def test_split_baseline_matches_base_id_not_prefix():
    """A seat id like baseline_check#0 stays in seat_rows.

    Kills: startswith(\"baseline\").
    """
    rows = [
        _ok_row("baseline_check#0", runtime="opus"),
        _ok_row("baseline#0"),
        _ok_row("refuter#0", runtime="opus"),
    ]
    seat_rows, baseline_row = dispatch.split_baseline(rows)
    assert [r["seat"] for r in seat_rows] == [
        "baseline_check#0", "refuter#0",
    ]
    assert baseline_row["seat"] == "baseline#0"


def test_main_no_sandbox_flag_is_not_inverted(tmp_path, monkeypatch):
    """Without --no-sandbox, sandboxed=True; with it, False.

    Kills: sandboxed=args.no_sandbox (fails open).
    """
    tree = _git_tree(tmp_path / "tree")
    dest = tmp_path / "dest"
    briefs = tmp_path / "briefs.json"
    briefs.write_text(
        json.dumps([{"seat": "refuter", "brief": "b"}]), encoding="utf-8",
    )

    def fake_run(seat_briefs, dest_dir, runner_for=None):
        return [_ok_row("refuter#0", runtime="opus")]

    captured = []

    def fake_verify(rows, root_for, rev, sandboxed=True, **kw):
        captured.append(sandboxed)
        return {}

    monkeypatch.setattr(dispatch, "run", fake_run)
    monkeypatch.setattr(dispatch.verify, "run_verification", fake_verify)

    code = dispatch.main(["--without-external", _MECHANICS_REASON, 
        "--briefs", str(briefs), "--dest", str(dest), "--cwd", str(tree),
    ])
    assert code == 0
    assert captured == [True]

    dest2 = tmp_path / "dest2"
    captured.clear()
    code = dispatch.main(["--without-external", _MECHANICS_REASON, 
        "--briefs", str(briefs), "--dest", str(dest2), "--cwd", str(tree),
        "--no-sandbox",
    ])
    assert code == 0
    assert captured == [False]


def test_baseline_entry_refuses_a_non_string_brief():
    """baseline_entry type-checks the brief at construction.

    Kills: if False: (the TypeError guard disabled).
    """
    with pytest.raises(TypeError):
        dispatch.baseline_entry(123)
    with pytest.raises(TypeError):
        dispatch.baseline_entry(None)
    with pytest.raises(TypeError):
        dispatch.baseline_entry(["not", "a", "string"])


def test_main_answer_key_digest_is_taken_before_run(tmp_path, monkeypatch):
    """Digest is frozen before workers return; a rewrite mid-run is ignored.

    The attack the digest exists for: rewrite the key after results are
    visible. main must still record the original digest.
    """
    tree = _git_tree(tmp_path / "tree")
    dest = tmp_path / "dest"
    briefs = tmp_path / "briefs.json"
    briefs.write_text(
        json.dumps([{"seat": "refuter", "brief": "b"}]), encoding="utf-8",
    )
    key = tmp_path / "key.json"
    original = json.dumps([
        {"type": "text_at", "path": "a.py", "line": 1, "text": "original"},
    ])
    key.write_text(original, encoding="utf-8")
    expected = hashlib.sha256(original.encode("utf-8")).hexdigest()

    def fake_run(seat_briefs, dest_dir, runner_for=None):
        # Attack: rewrite the key once "workers" have finished.
        key.write_text(json.dumps([
            {"type": "text_at", "path": "b.py", "line": 1, "text": "rewritten"},
        ]), encoding="utf-8")
        return [_ok_row("refuter#0", runtime="opus")]

    monkeypatch.setattr(dispatch, "run", fake_run)
    monkeypatch.setattr(
        dispatch.verify, "run_verification",
        lambda *a, **k: {},
    )

    code = dispatch.main(["--without-external", _MECHANICS_REASON, 
        "--briefs", str(briefs), "--dest", str(dest), "--cwd", str(tree),
        "--answer-key", str(key),
    ])
    assert code == 0
    record = json.loads((dest / "ledger.json").read_text(encoding="utf-8"))
    assert record["answer_key_sha256"] == expected
    # And not the rewritten file's digest.
    rewritten = key.read_bytes()
    assert record["answer_key_sha256"] != hashlib.sha256(rewritten).hexdigest()


def test_split_baseline_excludes_baseline_from_seat_rows():
    """split_baseline returns panel rows and the baseline row separately.

    Renamed from test_baseline_is_excluded_from_seat_metrics_and_caps: that
    name claimed seat_metrics/caps coverage this unit test never had.
    """
    # Context §5: baseline row id is baseline#0 after dispatch.run, not
    # the bare catalogue spelling "baseline".
    rows = [{"seat": "refuter#0", "ok": True, "runtime": "opus",
             "payload": {"findings": []}},
            {"seat": "baseline#0", "ok": True, "runtime": "grok",
             "payload": {"findings": []}}]
    seat_rows, baseline_row = dispatch.split_baseline(rows)
    assert [r["seat"] for r in seat_rows] == ["refuter#0"]
    assert baseline_row["seat"] == "baseline#0"


def test_main_answer_key_sets_verifiable_mode_and_accuracy(
        tmp_path, monkeypatch):
    """main with --answer-key: mode verifiable and accuracy is a number map."""
    tree = _git_tree(tmp_path / "tree")
    dest = tmp_path / "dest"
    briefs = tmp_path / "briefs.json"
    briefs.write_text(
        json.dumps([{"seat": "refuter", "brief": "b"}]), encoding="utf-8",
    )
    key = tmp_path / "key.json"
    key.write_text(json.dumps([
        {"type": "text_at", "path": "a.py", "line": 1, "text": "target"},
    ]), encoding="utf-8")

    def fake_run(seat_briefs, dest_dir, runner_for=None):
        return [_ok_row("refuter#0", runtime="opus")]

    monkeypatch.setattr(dispatch, "run", fake_run)
    monkeypatch.setattr(
        dispatch.verify, "run_verification",
        lambda *a, **k: {},
    )

    code = dispatch.main(["--without-external", _MECHANICS_REASON, 
        "--briefs", str(briefs), "--dest", str(dest), "--cwd", str(tree),
        "--answer-key", str(key),
    ])
    assert code == 0
    record = json.loads((dest / "ledger.json").read_text(encoding="utf-8"))
    assert record["mode"] == "verifiable"
    # accuracy is present (not the judgment-mode None). Nested rates may be
    # 0.0 or None when a denominator is zero -- that is still a measured
    # instrument, not an absent one.
    assert record["accuracy"] is not None
    assert isinstance(record["accuracy"], dict)
    assert isinstance(record["accuracy"]["carried"], int)
    assert isinstance(record["accuracy"]["key_total"], int)
    assert record["accuracy"]["key_total"] == 1
    assert "recall" in record["accuracy"]
    assert "held_on_key" in record["accuracy"]
    assert "precision" not in record["accuracy"]
    # recall has a non-zero denominator (key_total); it is a number.
    assert record["accuracy"]["recall"] is not None
    assert isinstance(record["accuracy"]["recall"], float)


def test_main_bad_answer_key_ends_the_run_before_workers(
        tmp_path, monkeypatch, capsys):
    """A missing or unreadable --answer-key returns 1 and never calls run.

    The regression this pins: proceeding with an empty key and reporting
    recall against nothing. main must refuse before any seat is launched.
    """
    tree = _git_tree(tmp_path / "tree")
    dest = tmp_path / "dest"
    briefs = tmp_path / "briefs.json"
    briefs.write_text(
        json.dumps([{"seat": "refuter", "brief": "b"}]), encoding="utf-8",
    )
    called = []

    def fake_run(seat_briefs, dest_dir, runner_for=None):
        called.append("run")
        return [_ok_row("refuter#0", runtime="opus")]

    monkeypatch.setattr(dispatch, "run", fake_run)
    monkeypatch.setattr(
        dispatch.verify, "run_verification", lambda *a, **k: {},
    )

    code = dispatch.main(["--without-external", _MECHANICS_REASON, 
        "--briefs", str(briefs), "--dest", str(dest), "--cwd", str(tree),
        "--answer-key", str(tmp_path / "no-such-key.json"),
    ])
    assert code == 1
    assert called == []
    err = capsys.readouterr().err
    assert "answer-key error" in err


def test_main_bad_answer_key_json_ends_the_run(
        tmp_path, monkeypatch, capsys):
    """Malformed answer-key JSON is exit 1 with a message, not an empty key."""
    tree = _git_tree(tmp_path / "tree")
    dest = tmp_path / "dest"
    briefs = tmp_path / "briefs.json"
    briefs.write_text(
        json.dumps([{"seat": "refuter", "brief": "b"}]), encoding="utf-8",
    )
    key = tmp_path / "key.json"
    key.write_text("{not json", encoding="utf-8")
    called = []

    def fake_run(seat_briefs, dest_dir, runner_for=None):
        called.append("run")
        return [_ok_row("refuter#0", runtime="opus")]

    monkeypatch.setattr(dispatch, "run", fake_run)

    code = dispatch.main(["--without-external", _MECHANICS_REASON, 
        "--briefs", str(briefs), "--dest", str(dest), "--cwd", str(tree),
        "--answer-key", str(key),
    ])
    assert code == 1
    assert called == []
    assert "answer-key error" in capsys.readouterr().err


def test_main_inspection_seat_launcher_cwd_is_run_root(
        tmp_path, monkeypatch):
    """Seats with no explicit cwd launch in --cwd, not the process directory."""
    tree = _git_tree(tmp_path / "tree")
    dest = tmp_path / "dest"
    briefs = tmp_path / "briefs.json"
    briefs.write_text(
        json.dumps([{"seat": "refuter", "brief": "inspect"}]),
        encoding="utf-8",
    )
    captured = {}

    def fake_run(seat_briefs, dest_dir, runner_for=None):
        captured["seat_briefs"] = seat_briefs
        return [_ok_row("refuter#0", runtime="opus")]

    monkeypatch.setattr(dispatch, "run", fake_run)
    monkeypatch.setattr(
        dispatch.verify, "run_verification", lambda *a, **k: {},
    )

    code = dispatch.main(["--without-external", _MECHANICS_REASON, 
        "--briefs", str(briefs), "--dest", str(dest), "--cwd", str(tree),
    ])
    assert code == 0
    # Three-tuple with run_root as cwd.
    item = captured["seat_briefs"][0]
    assert len(item) == 3
    assert item[2] == os.path.abspath(str(tree))


def _real_repo_with_worktree(tmp_path):
    """Real git repo + `git worktree add` writing-seat tree. Returns (main, wt)."""
    main = tmp_path / "main"
    main.mkdir()
    subprocess.run(
        ["git", "init", "-q", "-b", "main"], cwd=str(main), check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "config", "user.email", "t@example.com"], cwd=str(main),
        check=True, capture_output=True,
    )
    subprocess.run(
        ["git", "config", "user.name", "t"], cwd=str(main),
        check=True, capture_output=True,
    )
    (main / "f.py").write_text("def a():\n    return 1\n", encoding="utf-8")
    subprocess.run(
        ["git", "add", "f.py"], cwd=str(main), check=True, capture_output=True,
    )
    subprocess.run(
        ["git", "commit", "-qm", "init"], cwd=str(main), check=True,
        capture_output=True,
    )
    wt = tmp_path / "seat-implement-1"
    subprocess.run(
        ["git", "worktree", "add", "-q", str(wt), "-b", "seat/implement-1"],
        cwd=str(main), check=True, capture_output=True,
    )
    return main, wt


def test_main_writing_seat_false_claim_is_refuted_after_it_wrote(
        tmp_path, monkeypatch):
    """Writing seat that committed to its worktree can still be killed.

    Pre-run capture of the worktree rev makes every writing-seat kill become
    tree_moved (the seat's job is to change that tree). Capture must split:
    run root before run(), worktree after run().
    """
    main, wt = _real_repo_with_worktree(tmp_path)
    dest = tmp_path / "dest"
    briefs = tmp_path / "briefs.json"
    briefs.write_text(json.dumps([
        {"seat": "implement", "brief": "b", "cwd": str(wt)},
    ]), encoding="utf-8")

    false_finding = {
        "claim": "a demonstrably FALSE claim about the seat's own tree",
        "assertion": {
            "type": "text_at", "path": "f.py", "line": 1,
            "text": "def totally_wrong():",
        },
        "significance": "x", "evidence": "x", "kind": "x",
    }

    def fake_run(seat_briefs, dest_dir, runner_for=None):
        # The writing seat does what a writing seat does.
        with open(wt / "f.py", "a", encoding="utf-8") as handle:
            handle.write("\ndef b():\n    return 2\n")
        subprocess.run(
            ["git", "add", "f.py"], cwd=str(wt), check=True,
            capture_output=True,
        )
        subprocess.run(
            ["git", "commit", "-qm", "seat work"], cwd=str(wt), check=True,
            capture_output=True,
        )
        return [_ok_row(
            "implement#0", permission="write",
            findings=[false_finding],
        )]

    monkeypatch.setattr(dispatch, "run", fake_run)

    code = dispatch.main(["--without-external", _MECHANICS_REASON, 
        "--briefs", str(briefs), "--dest", str(dest), "--cwd", str(main),
        "--no-sandbox",
    ])
    assert code == 0
    ledger = json.loads((dest / "ledger.json").read_text(encoding="utf-8"))
    entry = ledger["verdicts"]["implement#0|0"]
    assert entry["verdict"] == "refuted"
    assert entry["detail"].get("would_have_been") is None


def test_main_run_root_edited_mid_run_is_tree_moved(tmp_path, monkeypatch):
    """Run root must still be protected: mid-run edit -> tree_moved, not refuted."""
    main, _wt = _real_repo_with_worktree(tmp_path)
    dest = tmp_path / "dest"
    briefs = tmp_path / "briefs.json"
    briefs.write_text(json.dumps([
        {"seat": "refuter", "brief": "inspect"},
    ]), encoding="utf-8")

    false_finding = {
        "claim": "false claim, but the tree moved under it",
        "assertion": {
            "type": "text_at", "path": "f.py", "line": 1,
            "text": "def totally_wrong():",
        },
        "significance": "x", "evidence": "x", "kind": "x",
    }

    def fake_run(seat_briefs, dest_dir, runner_for=None):
        # Interference on the run root while the seat was "running".
        with open(main / "f.py", "a", encoding="utf-8") as handle:
            handle.write("\n# an edit during the run\n")
        return [_ok_row(
            "refuter#0", runtime="opus",
            findings=[false_finding],
        )]

    monkeypatch.setattr(dispatch, "run", fake_run)

    code = dispatch.main(["--without-external", _MECHANICS_REASON, 
        "--briefs", str(briefs), "--dest", str(dest), "--cwd", str(main),
        "--no-sandbox",
    ])
    assert code == 0
    ledger = json.loads((dest / "ledger.json").read_text(encoding="utf-8"))
    entry = ledger["verdicts"]["refuter#0|0"]
    assert entry["verdict"] == "unverifiable:tree_moved"
    assert entry["detail"].get("would_have_been") == "refuted"


def test_main_dispatch_revs_split_capture_run_root_before_worktree_after(
        tmp_path, monkeypatch):
    """Run root rev is pre-run; writing-seat worktree rev is post-run."""
    main, wt = _real_repo_with_worktree(tmp_path)
    dest = tmp_path / "dest"
    briefs = tmp_path / "briefs.json"
    briefs.write_text(json.dumps([
        {"seat": "implement", "brief": "b", "cwd": str(wt)},
        {"seat": "refuter", "brief": "inspect"},
    ]), encoding="utf-8")

    order = []
    captured = {}
    pre_run_wt_rev = {"value": None}

    def fake_run(seat_briefs, dest_dir, runner_for=None):
        order.append("run")
        verify.git_rev.cache_clear()
        pre_run_wt_rev["value"] = verify.git_rev(str(wt))
        with open(wt / "f.py", "a", encoding="utf-8") as handle:
            handle.write("\ndef b():\n    return 2\n")
        subprocess.run(
            ["git", "add", "f.py"], cwd=str(wt), check=True,
            capture_output=True,
        )
        subprocess.run(
            ["git", "commit", "-qm", "seat work"], cwd=str(wt), check=True,
            capture_output=True,
        )
        return [
            _ok_row("implement#0", permission="write"),
            _ok_row("refuter#1", runtime="opus"),
        ]

    def fake_verify(rows, root_for, dispatch_revs, sandboxed=True, **kw):
        order.append("verify")
        captured["dispatch_revs"] = dispatch_revs
        captured["root_for"] = root_for
        return {}

    monkeypatch.setattr(dispatch, "run", fake_run)
    monkeypatch.setattr(dispatch.verify, "run_verification", fake_verify)

    code = dispatch.main(["--without-external", _MECHANICS_REASON, 
        "--briefs", str(briefs), "--dest", str(dest), "--cwd", str(main),
    ])
    assert code == 0
    assert order == ["run", "verify"]
    revs = captured["dispatch_revs"]
    assert isinstance(revs, dict)
    run_root = os.path.abspath(str(main))
    wt_root = os.path.abspath(str(wt))
    assert run_root in revs
    assert wt_root in revs
    # Worktree rev must be the post-write one, not the pre-run one.
    verify.git_rev.cache_clear()
    post_wt = verify.git_rev(str(wt))
    assert revs[wt_root] == post_wt
    assert revs[wt_root] != pre_run_wt_rev["value"]
    assert captured["root_for"]("implement#0") == wt_root
    assert captured["root_for"]("refuter#1") == run_root


# --- Fix wave 3: dead baseline n/a, verifiable baseline block, cwd==root ---


def test_main_dead_baseline_verifiable_comparison_is_na(
        tmp_path, monkeypatch, capsys):
    """Dead baseline in verifiable mode: comparison n/a, panel numbers survive.

    Spec §3.10: a dead baseline is a hole; the run's comparison is n/a, not a
    Wilson 'passed' against carried=0. baseline_metrics stay absent so the
    screen does not render a zeroed row that reads as found-nothing.
    """
    tree = _git_tree(tmp_path / "tree")
    dest = tmp_path / "dest"
    briefs = tmp_path / "briefs.json"
    briefs.write_text(
        json.dumps([{"seat": "refuter", "brief": "b"}]), encoding="utf-8",
    )
    baseline = tmp_path / "baseline.txt"
    baseline.write_text("common part only", encoding="utf-8")
    key = tmp_path / "key.json"
    # Ten key subjects so a carried=0 baseline would win a false Wilson pass.
    key.write_text(json.dumps([
        {"type": "text_at", "path": f"k{i}.py", "line": 1, "text": "t"}
        for i in range(10)
    ]), encoding="utf-8")

    findings = [
        {"assertion": {
            "type": "text_at", "path": f"k{i}.py", "line": 1, "text": "t",
         }, "significance": "s", "kind": "k"}
        for i in range(10)
    ]
    calls = {"n": 0}

    def fake_run(seat_briefs, dest_dir, runner_for=None):
        calls["n"] += 1
        if calls["n"] == 1:
            return [_ok_row("refuter#0", runtime="opus", findings=findings)]
        return [_dead_row("baseline#0")]

    def fake_verify(rows, root_for, rev, sandboxed=True, **kw):
        return {
            ("refuter#0", i): verify.Verdict(
                verdict="held", root="/r", checked_at_rev="abc")
            for i in range(10)
        }

    monkeypatch.setattr(dispatch, "run", fake_run)
    monkeypatch.setattr(dispatch.verify, "run_verification", fake_verify)

    code = dispatch.main(["--without-external", _MECHANICS_REASON, 
        "--briefs", str(briefs), "--dest", str(dest), "--cwd", str(tree),
        "--baseline", str(baseline), "--answer-key", str(key),
    ])
    assert code == 1  # dead baseline is a hole
    record = json.loads((dest / "ledger.json").read_text(encoding="utf-8"))
    assert "baseline#0" in record["holes"]
    assert record["baseline_comparison"] == "n/a"
    # Panel accuracy survives: 10/10 carried.
    assert record["accuracy"]["carried"] == 10
    assert record["accuracy"]["key_total"] == 10
    screen = capsys.readouterr().out
    assert "baseline comparison: n/a" in screen
    # No zeroed baseline metrics row in the seats table.
    seat_section = screen.split("─ seats", 1)[1]
    base_table_lines = [
        ln for ln in seat_section.splitlines()
        if ln.startswith("  baseline")
    ]
    assert base_table_lines == []


def test_main_verifiable_baseline_computes_wilson_and_metrics(
        tmp_path, monkeypatch, capsys):
    """main with --baseline and --answer-key: comparison and metrics land.

    Finding 4 of wave 3: every prior main-level baseline test was judgment
    mode. Deleting the verifiable block left the suite green. This test
    drives both flags and asserts screen + ledger.
    """
    tree = _git_tree(tmp_path / "tree")
    dest = tmp_path / "dest"
    briefs = tmp_path / "briefs.json"
    briefs.write_text(
        json.dumps([{"seat": "refuter", "brief": "b"}]), encoding="utf-8",
    )
    baseline = tmp_path / "baseline.txt"
    baseline.write_text("common part only", encoding="utf-8")
    key = tmp_path / "key.json"
    key.write_text(json.dumps([
        {"type": "text_at", "path": "a.py", "line": 1, "text": "x"},
        {"type": "text_at", "path": "b.py", "line": 1, "text": "y"},
    ]), encoding="utf-8")

    panel_findings = [
        {"assertion": {
            "type": "text_at", "path": "a.py", "line": 1, "text": "x",
         }, "significance": "s", "kind": "k"},
        {"assertion": {
            "type": "text_at", "path": "b.py", "line": 1, "text": "y",
         }, "significance": "s", "kind": "k"},
    ]
    base_findings = [
        {"assertion": {
            "type": "text_at", "path": "a.py", "line": 1, "text": "x",
         }, "significance": "s", "kind": "k"},
    ]
    calls = {"n": 0}

    def fake_run(seat_briefs, dest_dir, runner_for=None):
        calls["n"] += 1
        if calls["n"] == 1:
            return [_ok_row(
                "refuter#0", runtime="opus", findings=panel_findings)]
        return [_ok_row("baseline#0", findings=base_findings)]

    def fake_verify(rows, root_for, rev, sandboxed=True, **kw):
        return {
            ("refuter#0", 0): verify.Verdict(
                verdict="held", root="/r", checked_at_rev="abc"),
            ("refuter#0", 1): verify.Verdict(
                verdict="held", root="/r", checked_at_rev="abc"),
            ("baseline#0", 0): verify.Verdict(
                verdict="held", root="/r", checked_at_rev="abc"),
        }

    monkeypatch.setattr(dispatch, "run", fake_run)
    monkeypatch.setattr(dispatch.verify, "run_verification", fake_verify)

    code = dispatch.main(["--without-external", _MECHANICS_REASON, 
        "--briefs", str(briefs), "--dest", str(dest), "--cwd", str(tree),
        "--baseline", str(baseline), "--answer-key", str(key),
    ])
    assert code == 0
    record = json.loads((dest / "ledger.json").read_text(encoding="utf-8"))
    assert record["mode"] == "verifiable"
    assert record["baseline_comparison"] in ("passed", "failed", "pending")
    assert record["baseline_comparison"] is not None
    screen = capsys.readouterr().out
    assert "baseline comparison:" in screen
    assert record["baseline_comparison"] in screen
    # Baseline metrics row present (live baseline), uniqueness vs panel.
    seat_section = screen.split("─ seats", 1)[1]
    base_line = next(
        ln for ln in seat_section.splitlines() if "baseline" in ln
        and ln.startswith("  "))
    # Uniqueness is measured against the panel. The baseline's only subject
    # (a.py) is one the panel also produced, so its rate is 0.00. The defect
    # this replaces computed it against an empty others set and printed 1.00
    # for any live baseline -- the reverse of the comparison §3.10 asks for.
    cols = base_line.split()
    assert cols[0] == "baseline", base_line
    assert cols[4] == "0.00", base_line


def test_main_writing_seat_cwd_equal_run_root_is_refused(
        tmp_path, monkeypatch, capsys):
    """Writing seat whose cwd is the verification root ends the run."""
    tree = _git_tree(tmp_path / "tree")
    dest = tmp_path / "dest"
    briefs = tmp_path / "briefs.json"
    # cwd is the run root under a relative spelling.
    briefs.write_text(json.dumps([
        {"seat": "implement", "brief": "b", "cwd": str(tree)},
    ]), encoding="utf-8")

    called = []

    def fake_run(*a, **k):
        called.append(1)
        return []

    monkeypatch.setattr(dispatch, "run", fake_run)
    code = dispatch.main(["--without-external", _MECHANICS_REASON, 
        "--briefs", str(briefs), "--dest", str(dest), "--cwd", str(tree),
    ])
    assert code == 1
    assert called == []
    err = capsys.readouterr().err
    assert "plan error" in err
    assert "implement" in err


def test_ledger_records_baseline_metrics_section(tmp_path, monkeypatch, capsys):
    """Live baseline metrics land under baseline_metrics, not seats (finding 6)."""
    tree = _git_tree(tmp_path / "tree")
    dest = tmp_path / "dest"
    briefs = tmp_path / "briefs.json"
    briefs.write_text(
        json.dumps([{"seat": "refuter", "brief": "b"}]), encoding="utf-8",
    )
    baseline = tmp_path / "baseline.txt"
    baseline.write_text("common part only", encoding="utf-8")
    key = tmp_path / "key.json"
    key.write_text(json.dumps([
        {"type": "text_at", "path": "a.py", "line": 1, "text": "x"},
    ]), encoding="utf-8")

    panel_findings = [
        {"assertion": {
            "type": "text_at", "path": "a.py", "line": 1, "text": "x",
         }, "significance": "s", "kind": "k"},
    ]
    base_findings = list(panel_findings)
    calls = {"n": 0}

    def fake_run(seat_briefs, dest_dir, runner_for=None):
        calls["n"] += 1
        if calls["n"] == 1:
            return [_ok_row(
                "refuter#0", runtime="opus", findings=panel_findings)]
        return [_ok_row("baseline#0", findings=base_findings)]

    def fake_verify(rows, root_for, rev, sandboxed=True, **kw):
        return {
            ("refuter#0", 0): verify.Verdict(
                verdict="held", root="/r", checked_at_rev="abc"),
            ("baseline#0", 0): verify.Verdict(
                verdict="held", root="/r", checked_at_rev="abc"),
        }

    monkeypatch.setattr(dispatch, "run", fake_run)
    monkeypatch.setattr(dispatch.verify, "run_verification", fake_verify)

    code = dispatch.main(["--without-external", _MECHANICS_REASON, 
        "--briefs", str(briefs), "--dest", str(dest), "--cwd", str(tree),
        "--baseline", str(baseline), "--answer-key", str(key),
    ])
    assert code == 0
    record = json.loads((dest / "ledger.json").read_text(encoding="utf-8"))
    # Additive section; seats still panel-only.
    assert "baseline_metrics" in record
    assert record["baseline_metrics"] is not None
    assert "baseline#0" in record["baseline_metrics"]
    assert "baseline#0" not in record["seats"]
    assert "refuter#0" in record["seats"]
    # Existing keys preserved.
    assert "baseline" in record
    assert record["baseline"] == "baseline#0"
    bm = record["baseline_metrics"]["baseline#0"]
    assert "unique_subject_rate" in bm
    assert "refuted_rate" in bm


def test_main_baseline_unique_subj_counts_non_capable_panel_subjects(
        tmp_path, monkeypatch, capsys):
    """dispatch.main baseline unique_subj uses full panel union (findings 3+4).

    Panel = refuter (capable, a.py) + external (non-capable, shared.py);
    baseline asserts shared.py. Against the full union unique_subj is 0.00;
    the old assertion_capable_only=True path printed 1.00. Also the screen
    distinct-subject count must include the non-capable seat's subject.
    """
    tree = _git_tree(tmp_path / "tree")
    dest = tmp_path / "dest"
    briefs = tmp_path / "briefs.json"
    briefs.write_text(json.dumps([
        {"seat": "refuter", "brief": "b"},
        {"seat": "external", "brief": "b"},
    ]), encoding="utf-8")
    baseline = tmp_path / "baseline.txt"
    baseline.write_text("common part only", encoding="utf-8")

    ref_findings = [
        {"assertion": {
            "type": "text_at", "path": "a.py", "line": 1, "text": "x",
         }, "significance": "s", "kind": "k"},
    ]
    ext_findings = [
        {"assertion": {
            "type": "text_at", "path": "shared.py", "line": 1, "text": "y",
         }, "significance": "s", "kind": "k"},
    ]
    base_findings = list(ext_findings)
    calls = {"n": 0}

    def fake_run(seat_briefs, dest_dir, runner_for=None):
        calls["n"] += 1
        if calls["n"] == 1:
            return [
                _ok_row("refuter#0", runtime="opus", findings=ref_findings),
                _ok_row("external#1", runtime="grok", findings=ext_findings),
            ]
        return [_ok_row("baseline#0", findings=base_findings)]

    def fake_verify(rows, root_for, rev, sandboxed=True, **kw):
        return {
            ("refuter#0", 0): verify.Verdict(
                verdict="held", root="/r", checked_at_rev="abc"),
            ("external#1", 0): verify.Verdict(
                verdict="held", root="/r", checked_at_rev="abc"),
            ("baseline#0", 0): verify.Verdict(
                verdict="held", root="/r", checked_at_rev="abc"),
        }

    monkeypatch.setattr(dispatch, "run", fake_run)
    monkeypatch.setattr(dispatch.verify, "run_verification", fake_verify)

    code = dispatch.main(["--without-external", _MECHANICS_REASON, 
        "--briefs", str(briefs), "--dest", str(dest), "--cwd", str(tree),
        "--baseline", str(baseline),
    ])
    assert code == 0
    record = json.loads((dest / "ledger.json").read_text(encoding="utf-8"))
    bm = record["baseline_metrics"]["baseline#0"]
    # Call-site value: shared.py is also on external#1 → 0.0 not 1.0.
    assert bm["unique_subject_rate"] == 0.0
    screen = capsys.readouterr().out
    # subjects N distinct includes non-capable external's shared.py → 2.
    subj_line = next(ln for ln in screen.splitlines() if ln.startswith("subjects"))
    assert subj_line.startswith("subjects 2 distinct")
    seat_section = screen.split("─ seats", 1)[1]
    base_line = next(
        ln for ln in seat_section.splitlines()
        if ln.startswith("  baseline")
    )
    cols = base_line.split()
    assert cols[0] == "baseline"
    assert cols[4] == "0.00", base_line



# --- Wave 15: finding 8 lone-surrogate ledger write -------------------------


def test_ledger_write_round_trips_lone_surrogate_in_finding_text(tmp_path, monkeypatch):
    """A finding text with \\udcff must not destroy the run's record.

    json.loads accepts the escape; dumps(ensure_ascii=False) re-emits a lone
    surrogate; strict utf-8 write then raises. backslashreplace writes a
    valid-UTF-8 ``\\udcff`` escape; strict utf-8 + json.loads round-trips.
    """
    dest = tmp_path / "run"
    dest.mkdir()
    # Build a minimal row the same way run() would, then write via _write_row
    # and a ledger via _atomic_write -- the two sites that share the path.
    bad = "path with \udcff in it"
    row = {
        "seat": "refuter#0",
        "runtime": "opus",
        "permission": "read",
        "ok": True,
        "error": None,
        "payload": {
            "findings": [{
                "assertion": None,
                "significance": bad,
                "kind": "note",
            }],
        },
        "path": str(dest / "00-refuter.json"),
        "written": True,
        "cost_usd": None,
        "session_id": None,
        "invocations": 1,
        "tokens": None,
    }
    dispatch._write_row(row["path"], row)
    # Strict utf-8: the file must be readable without surrogatepass.
    with open(row["path"], encoding="utf-8") as fh:
        raw = fh.read()
    loaded = json.loads(raw)
    assert loaded["payload"]["findings"][0]["significance"] == bad

    ledger_path = dest / "ledger.json"
    record = {"run": "r1", "note": bad, "seats": {}}
    dispatch._atomic_write(
        str(ledger_path),
        json.dumps(record, ensure_ascii=False, indent=1))
    with open(ledger_path, encoding="utf-8") as fh:
        back = json.loads(fh.read())
    assert back["note"] == bad
    assert ledger_path.is_file()


def test_ledger_write_keeps_japanese_raw_beside_lone_surrogate(tmp_path):
    """Japanese stays raw UTF-8 on disk; only the lone surrogate is escaped.

    ensure_ascii=False is load-bearing for human-readable Japanese findings.
    backslashreplace must not force the whole record into \\uXXXX form.
    """
    dest = tmp_path / "run"
    dest.mkdir()
    note = "a\udcffb"
    jp = "日本語 \\ ok"
    record = {"note": note, "jp": jp}
    path = dest / "ledger.json"
    dispatch._atomic_write(
        str(path),
        json.dumps(record, ensure_ascii=False, indent=1))
    raw_bytes = path.read_bytes()
    # Japanese is present as raw UTF-8, not as \\uXXXX escapes.
    assert "日本語".encode("utf-8") in raw_bytes
    assert b"\\u65e5" not in raw_bytes  # 日 as escape
    # Lone surrogate became a JSON-compatible backslash escape in the file.
    assert b"\\udcff" in raw_bytes
    # Strict utf-8 + json.loads round-trips both fields.
    back = json.loads(path.read_text(encoding="utf-8"))
    assert back["note"] == note
    assert back["jp"] == jp


# --- wave 15 follow-up: the 180k warning must be WIRED, not merely present ---


def test_main_warns_on_an_over_budget_brief_before_the_seats_run(
        tmp_path, monkeypatch, capsys):
    """dispatch calls plan.warn_prompt_budget, and calls it before run().

    plan.warn_prompt_budget has its own tests. Those tests pass with the call
    site deleted from dispatch, and the spec (line 447) asks for a warning
    "dispatch 前に" -- a function nobody calls does not satisfy that. This
    test holds the wiring: it fails when the call site is removed.
    """
    briefs = tmp_path / "briefs.json"
    dest = tmp_path / "out"
    over = "x" * ((plan.PROMPT_TOKEN_WARN + 1000) * 4)
    briefs.write_text(
        json.dumps([{"seat": "enumerate", "brief": over}]), encoding="utf-8")

    seen = []

    def fake_run(*args, **kwargs):
        # Recorded so the ordering assertion below is about observed calls,
        # not about line numbers in dispatch.py.
        seen.append("run")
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

    real_warn = plan.warn_prompt_budget

    def spy_warn(briefs_iter, file=None):
        seen.append("warn")
        return real_warn(briefs_iter, file=file)

    monkeypatch.setattr(dispatch.plan, "warn_prompt_budget", spy_warn)
    monkeypatch.setattr(dispatch, "run", fake_run)
    dispatch.main(["--without-external", _MECHANICS_REASON, "--briefs", str(briefs), "--dest", str(dest)])

    assert "warn" in seen, "dispatch never called plan.warn_prompt_budget"
    assert seen.index("warn") < seen.index("run"), "warned after the seats ran"
    assert str(plan.PROMPT_TOKEN_WARN) in capsys.readouterr().err


# --- resolved permission environment ----------------------------------------


def _env_seat(seat_id, runtime):
    return catalog.Seat(id=seat_id, group="breadth", runtime=runtime,
                        permission="read", tools=("read",), withhold=("x",))


def test_inspect_roots_are_the_distinct_launcher_directories():
    """The permission count is per directory, so a run with two worktrees has
    two resolved environments. Collapsing them onto the run root would report
    one seat's containment as another's."""
    briefs = [
        (_env_seat("a", "grok"), "b", "/w/one"),
        (_env_seat("b", "grok"), "b", "/w/two"),
        (_env_seat("c", "grok"), "b", "/w/one"),
    ]
    assert dispatch.inspect_roots(briefs) == ["/w/one", "/w/two"]


def test_only_an_inspectable_runtimes_roots_are_captured():
    """codex and opus have no resolved-config command (2026-08-13: their
    `doctor` subcommands are health checks), so their rows in runtimes.py set
    no inspector. Capturing their cwds would record grok's view of a
    directory no grok worker launched in."""
    briefs = [
        (_env_seat("a", "codex"), "b", "/w/codex"),
        (_env_seat("b", "opus"), "b", "/w/opus"),
        (_env_seat("c", "grok"), "b", "/w/grok"),
    ]
    assert dispatch.inspect_roots(briefs) == ["/w/grok"]


def test_an_inspectable_baseline_puts_the_run_root_in_scope():
    briefs = [(_env_seat("a", "codex"), "b", "/w/codex")]
    assert dispatch.inspect_roots(
        briefs, run_root="/w/root", baseline_runtime="grok") == ["/w/root"]
    assert dispatch.inspect_roots(
        briefs, run_root="/w/root", baseline_runtime="codex") == []
    # An unknown runtime is the dispatcher's error to report, not this
    # function's to raise first.
    assert dispatch.inspect_roots(
        briefs, run_root="/w/root", baseline_runtime=None) == []
    assert dispatch.inspect_roots(
        briefs, run_root="/w/root", baseline_runtime="nobody") == []


def test_no_grok_seat_captures_nothing_at_all():
    """None is 'never attempted', which is not the same fact as 'attempted
    and found nothing'. A codex-only run must not leave a record that reads
    like an observed clean environment."""
    calls = []
    assert dispatch.capture_environments(
        [], inspect=lambda cwd: calls.append(cwd)) is None
    assert calls == []


def test_capture_keys_each_record_by_its_root():
    seen = []

    def fake(cwd):
        seen.append(cwd)
        return {"cwd": cwd, "error": None, "permissions_loaded": 40}

    got = dispatch.capture_environments(["/w/one", "/w/two"], inspect=fake)
    assert sorted(seen) == ["/w/one", "/w/two"]
    assert got["/w/one"]["permissions_loaded"] == 40
    assert set(got) == {"/w/one", "/w/two"}


def test_the_ledger_carries_the_resolved_environment():
    env = {"/w/one": {"error": None, "permissions_loaded": 86,
                      "project_trusted": True}}
    record = dispatch.build_ledger(
        run_id="r", mode="judgment", seat_rows=[], verdicts={}, seats={},
        holes=[], answer_key=None, baseline_row=None, environments=env)
    assert record["runtime_environment"] == env
    # Round-trips: the ledger is written as JSON and read back by hand later.
    assert json.loads(json.dumps(record))["runtime_environment"] == env


def test_an_uncaptured_environment_is_null_not_empty():
    record = dispatch.build_ledger(
        run_id="r", mode="judgment", seat_rows=[], verdicts={}, seats={},
        holes=[], answer_key=None, baseline_row=None)
    assert "runtime_environment" in record
    assert record["runtime_environment"] is None


def test_briefs_accept_continuation_cells_and_reject_bad_shapes(tmp_path):
    import json as _json
    p = tmp_path / "b.json"
    p.write_text(_json.dumps([{"seat": "coldread", "brief": "q", "resume": "sid", "env": {"K": "1"}}]), encoding="utf-8")
    spec = dispatch._load_briefs(str(p))
    assert spec[0]["resume"] == "sid"
    p.write_text(_json.dumps([{"seat": "coldread", "brief": "q", "env": {"K": 1}}]), encoding="utf-8")
    with pytest.raises(ValueError):
        dispatch._load_briefs(str(p))
    assert dispatch._unpack_seat_brief(("s", "b"))[3] is None
    assert dispatch._unpack_seat_brief(("s", "b", "/c", {"resume": "x"}))[3] == {"resume": "x"}


def test_continuation_kwargs_follow_the_launcher_signature():
    def grok_like(brief, schema, label, tools=None, cwd=None, permission="read", resume=None, env=None):
        pass

    def opus_like(brief, schema, label, tools=None, cwd=None, permission="read"):
        pass

    opts = {"resume": "sid", "env": {"K": "1"}}
    assert dispatch._continuation_kwargs(grok_like, opts) == opts
    assert dispatch._continuation_kwargs(opus_like, opts) == {}
    assert dispatch._continuation_kwargs(grok_like, None) == {}


def test_a_run_with_no_runtime_chosen_is_refused_before_anything_else(
        tmp_path, monkeypatch, capsys):
    """The gate that replaced the fallback (owner ruling 2026-09-21).

    It fires before the briefs are even read, because every other failure
    here is cheaper to read than sixteen dead seats on a runtime nobody
    chose, and it prints the table so the answer is in front of the reader
    rather than in a file.
    """
    monkeypatch.delenv(runtimes.DEFAULT_ENV, raising=False)
    code = dispatch.main(
        ["--without-external", _MECHANICS_REASON, "--briefs", str(tmp_path / "missing.json"), "--dest", str(tmp_path)])
    err = capsys.readouterr().err
    assert code == 1
    assert err.startswith("runtime error:")
    assert "briefs error" not in err
    assert runtimes.DEFAULT_ENV in err and "--runtime" in err
    for row in runtimes.REGISTRY.values():
        assert row.name in err and row.vendor in err
    # The model is on the screen too: choosing a runtime is choosing a model.
    assert runtimes.get("codex").model in err


def test_the_runtime_flag_beats_the_environment_and_is_announced(
        tmp_path, monkeypatch, capsys):
    monkeypatch.setenv(runtimes.DEFAULT_ENV, "grok")
    briefs = tmp_path / "b.json"
    briefs.write_text(json.dumps([{"seat": "enumerate", "brief": "b"}]),
                      encoding="utf-8")
    seen = {}

    def fake_runner_for(seat):
        seen[seat.id] = seat.runtime
        return lambda prompt, schema, label, **kw: FakeResult(
            True, {"findings": []}, None, label)

    monkeypatch.setattr(dispatch, "default_runner_for", fake_runner_for)
    code = dispatch.main(
        ["--without-external", _MECHANICS_REASON, "--briefs", str(briefs), "--dest", str(tmp_path / "out"),
         "--runtime", "codex"])
    out = capsys.readouterr().out
    assert code == 0
    assert seen["enumerate"] == "codex"
    assert "[seats] runtime codex (openai)" in out
    assert os.environ[runtimes.DEFAULT_ENV] == "codex"


def test_an_unknown_runtime_flag_says_so_without_naming_the_variable(
        tmp_path, monkeypatch, capsys):
    monkeypatch.setenv(runtimes.DEFAULT_ENV, "grok")
    code = dispatch.main(
        ["--without-external", _MECHANICS_REASON, "--briefs", str(tmp_path / "missing.json"), "--dest", str(tmp_path),
         "--runtime", "gemini"])
    err = capsys.readouterr().err
    assert code == 1
    assert "--runtime 'gemini' is not a runtime" in err


# --- the capability clause -------------------------------------------------
# Step 2 of the capability change (d-ah-20261001-184733, superseded by
# d-ah-20261005-153304, in part by d-ah-20261005-160448): having a tool and
# using it are different, and until now nothing told the seat which it was
# expected to do. The clause is appended by the dispatcher, from the seat's
# catalogue row, so it says the same thing for every question.


def _captured_prompt(seat, brief, tmp_path):
    """Dispatch one seat against a fake launcher and return what it was sent."""
    seen = []

    def runner_for(_seat):
        def go(prompt, schema, label, **kw):
            seen.append(prompt)
            return FakeResult(True, {"findings": []}, None, label)
        return go

    dispatch.run([(seat, brief)], str(tmp_path), runner_for=runner_for)
    assert len(seen) == 1
    return seen[0]


def test_a_read_only_seat_gets_its_brief_unchanged(tmp_path):
    # citation carries `read` and nothing else: there is no capability to
    # name, and a clause listing nothing is weight in every brief.
    assert dispatch.capability_clause(SEATS["citation"]) == ""
    assert _captured_prompt(SEATS["citation"], "brief B", tmp_path) == "brief B"


def test_a_grep_seat_is_told_which_searches_it_may_assert(tmp_path):
    prompt = _captured_prompt(SEATS["attacker"], "brief A", tmp_path)
    assert prompt.startswith("brief A")
    for name in ("symbol_present", "symbol_absent", "count_relation"):
        assert name in prompt
    assert "command_result" not in prompt
    assert "url_resolves" not in prompt


def test_a_command_seat_is_told_about_command_result_only(tmp_path):
    # execute carries `shell` and not `grep`, so naming the searches here
    # would promise it an assertion verify.py would refuse.
    assert "execute" in verify.COMMAND_SEATS
    prompt = _captured_prompt(SEATS["execute"], "brief", tmp_path)
    assert "command_result" in prompt
    assert "symbol_present" not in prompt


def test_a_web_seat_is_told_about_url_resolves(tmp_path):
    prompt = _captured_prompt(SEATS["outside"], "brief", tmp_path)
    assert "url_resolves" in prompt
    assert "symbol_present" not in prompt


def test_the_clause_leaves_an_empty_findings_list_available():
    # A seat that cannot say "nothing here" invents something instead, and
    # this clause is the one place in the protocol that asks for more
    # assertions. It has to carry its own escape or it is a fabrication
    # order.
    clause = dispatch.capability_clause(SEATS["attacker"])
    assert '{"findings": []}' in clause
    assert "manufacture" in clause
    assert "refuted" in clause


def test_the_clause_names_no_part_of_the_question():
    # The hunch leak this skill exists to prevent would enter here if the
    # clause ever read the brief. Two seats of the same shape get the same
    # text, whatever they were asked.
    assert (dispatch.capability_clause(SEATS["attacker"])
            == dispatch.capability_clause(SEATS["reach"]))


def test_every_capability_the_ledger_knows_has_writable_type_names():
    # ledger.evidence_kinds and dispatch._CAPABILITY_TYPES are two maps over
    # one vocabulary: the ledger counts `symbol`, a worker types
    # `symbol_present`. A capability added to one and not the other would
    # either go unnamed in every brief or raise KeyError at dispatch.
    kinds = set()
    for seat in SEATS.values():
        kinds |= ledger.evidence_kinds(seat)
    for seat_id in verify.COMMAND_SEATS:
        kinds |= ledger.evidence_kinds(SEATS[seat_id])
    assert kinds - {"text_at"} == set(dispatch._CAPABILITY_TYPES)


def test_the_baseline_worker_is_told_the_same_thing(tmp_path):
    # The baseline exists to be compared against the panel. Telling the
    # seats to use their tools and not the one worker they are scored
    # against would move the comparison rather than the panel.
    entry = dispatch.baseline_entry("baseline brief", "codex")
    assert "symbol_present" in dispatch.capability_clause(entry)


# --- the run root must enclose the brief paths -------------------------------

def _mismatch_repo(tmp_path):
    root = tmp_path / "repo"
    (root / "_dev/plan").mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(root)], check=True,
                   capture_output=True)
    (root / "_dev/plan/topic.md").write_text("# topic\n", encoding="utf-8")
    return root


def test_main_refuses_before_any_worker_when_the_cwd_cannot_open_the_subject(
        tmp_path, monkeypatch, capsys):
    """The refusal lands ahead of the launchers, so a bad root costs nothing.

    dispatch.run is replaced by a boom: a run that reached it would have paid
    for seats launched where their subject does not resolve, which is the
    whole cost the check exists to refuse.
    """
    root = _mismatch_repo(tmp_path)
    briefs = tmp_path / "briefs.json"
    briefs.write_text(json.dumps([
        {"seat": "coldread", "brief": "review `_dev/plan/topic.md`"},
    ]), encoding="utf-8")

    def boom(*args, **kwargs):
        raise AssertionError("a worker was launched past the refusal")

    monkeypatch.setattr(dispatch, "run", boom)
    code = dispatch.main(["--without-external", _MECHANICS_REASON,
                          "--without-evidence-mix", _MECHANICS_REASON,
                          "--briefs", str(briefs),
                          "--dest", str(tmp_path / "out"),
                          "--cwd", str(root / "_dev/plan")])
    err = capsys.readouterr().err
    assert code == 1
    assert "does not enclose the brief paths" in err
    assert "_dev/plan/topic.md" in err


def test_allow_outside_root_carries_the_reason_past_the_refusal(
        tmp_path, monkeypatch, capsys):
    root = _mismatch_repo(tmp_path)
    briefs = tmp_path / "briefs.json"
    briefs.write_text(json.dumps([
        {"seat": "coldread", "brief": "review `_dev/plan/topic.md`"},
    ]), encoding="utf-8")
    reached = []

    def fake_run(seat_briefs, dest, **kwargs):
        reached.append(dest)
        return []

    monkeypatch.setattr(dispatch, "run", fake_run)
    code = dispatch.main(["--without-external", _MECHANICS_REASON,
                          "--without-evidence-mix", _MECHANICS_REASON,
                          "--briefs", str(briefs),
                          "--dest", str(tmp_path / "out"),
                          "--cwd", str(root / "_dev/plan"),
                          "--allow-outside-root", "the brief quotes the file whole"])
    err = capsys.readouterr().err
    assert "does not enclose the brief paths" not in err
    assert reached, f"the dispatch did not reach the launcher: code={code} err={err}"


def test_a_bare_allow_outside_root_is_refused(tmp_path, monkeypatch, capsys):
    root = _mismatch_repo(tmp_path)
    briefs = tmp_path / "briefs.json"
    briefs.write_text(json.dumps([
        {"seat": "coldread", "brief": "review `_dev/plan/topic.md`"},
    ]), encoding="utf-8")
    monkeypatch.setattr(dispatch, "run",
                        lambda *a, **k: pytest.fail("launched past a bare flag"))
    code = dispatch.main(["--without-external", _MECHANICS_REASON,
                          "--without-evidence-mix", _MECHANICS_REASON,
                          "--briefs", str(briefs),
                          "--dest", str(tmp_path / "out"),
                          "--cwd", str(root / "_dev/plan"),
                          "--allow-outside-root", " "])
    assert code == 1
    assert "needs the reason" in capsys.readouterr().err


def test_the_ledger_record_carries_the_runs_cost_including_its_holes():
    """Measured 2026-10-02: no ledger.json on this machine held a cost key."""
    rows = [{"seat": "citation#0", "ok": True, "cost_usd": 1.5,
             "payload": {"findings": []}},
            {"seat": "refuter#1", "ok": False, "cost_usd": 2.0,
             "payload": None}]
    record = dispatch.build_ledger(
        "r1", "judgment", rows, {}, SEATS, holes=["refuter#1"],
        answer_key=None, baseline_row=None)
    assert record["cost"]["total_usd"] == 3.5
    assert record["cost"]["by_seat"]["refuter#1"] == 2.0
    assert record["seats"]["citation#0"]["cost_usd"] == 1.5
