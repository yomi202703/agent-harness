import json
import os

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
    assert [r["seat"] for r in rows] == ["enumerate", "citation"]
    assert all(os.path.exists(r["path"]) for r in rows)
    saved = json.load(open(rows[0]["path"], encoding="utf-8"))
    assert saved["seat"] == "enumerate"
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
    assert dispatch.default_runner_for(SEATS["refuter"]).__name__ == "run_opus_worker"
    assert dispatch.default_runner_for(SEATS["enumerate"]).__name__ == "run_worker"


def test_findings_schema_allows_an_empty_result():
    schema = dispatch.FINDINGS_SCHEMA
    assert schema["required"] == ["findings"]
    assert schema["properties"]["findings"]["type"] == "array"
    item = schema["properties"]["findings"]["items"]
    assert set(item["required"]) == {"claim", "evidence", "confidence", "kind"}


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
    assert [r["seat"] for r in rows] == ["enumerate", "citation"]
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
