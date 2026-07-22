import json
import os
import subprocess
import sys

HERE = os.path.dirname(__file__)
REPORT = os.path.join(HERE, "..", "report.py")


def _vault(tmp_path, manifest=None):
    v = tmp_path / "vault"
    v.mkdir()
    (v / "recs.json").write_text(json.dumps([
        {"id": "2607.00001", "title": "A paper", "abstract": "x",
         "published": "2026-07-05T00:00:00Z"}]), encoding="utf-8")
    (v / "verdicts.json").write_text(json.dumps([
        {"id": "2607.00001", "verdict": "in", "why": "stores and reuses traces"}]),
        encoding="utf-8")
    (v / "STATUS.md").write_text("## criterion\n\nanything\n", encoding="utf-8")
    if manifest is not None:
        (v / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return v


def _run(v, *extra):
    out = v / "report.html"
    subprocess.run([sys.executable, REPORT, str(v), "--out", "report.html", *extra],
                   check=True, cwd=str(v))
    return out.read_text(encoding="utf-8")


def _run_expecting_failure(v, *extra):
    p = subprocess.run([sys.executable, REPORT, str(v), "--out", "report.html", *extra],
                       capture_output=True, text=True, cwd=str(v))
    return p


def test_dead_arms_are_rendered(tmp_path):
    v = _vault(tmp_path, manifest={
        "since": "2026-07-01", "until": "2026-07-21",
        "effective_until": "2026-07-19", "watermark": "2026-07-19",
        "predicate_hits": {"(ti:agent OR abs:agent)": 3,
                           '(ti:"workflow memory" OR abs:"workflow memory")': 0},
        "dead_predicates": ['(ti:"workflow memory" OR abs:"workflow memory")'],
        "window_totals": {}, "span_overcounts": {}, "gross": 3, "unique": 1})
    html = _run(v, "--manifest", "manifest.json")
    assert "workflow memory" in html
    assert "0 件" in html
    # The section is only a signal if it names the dead arms and NOT the live one.
    # Rendering every predicate would satisfy the two assertions above and say
    # nothing at all.
    assert "ti:agent" not in html
    assert html.count("<li><code>") == 1


def test_effective_window_replaces_the_declared_one(tmp_path):
    v = _vault(tmp_path, manifest={
        "since": "2026-07-01", "until": "2026-07-21",
        "effective_until": "2026-07-19", "watermark": "2026-07-19",
        "predicate_hits": {}, "dead_predicates": [], "window_totals": {},
        "span_overcounts": {}, "gross": 3, "unique": 1})
    html = _run(v, "--manifest", "manifest.json", "--window", "2026-07-01..21")
    assert "2026-07-01..2026-07-19" in html


def test_report_still_runs_without_a_manifest(tmp_path):
    v = _vault(tmp_path)
    html = _run(v, "--window", "2026-07-01..21")
    assert "A paper" in html
    # No manifest means no observed window, so the label falls back to --window.
    assert "2026-07-01..21" in html


def test_an_unresolvable_manifest_path_fails_rather_than_degrading(tmp_path):
    """A missing --manifest used to render a report indistinguishable from a
    correct no-manifest one: declared window, no dead-arm section, and the same
    `coverage proof ok` line. That is a check that cannot fail -- the defect this
    branch exists to remove -- so an explicitly-passed path must resolve."""
    v = _vault(tmp_path)
    p = _run_expecting_failure(v, "--manifest", "manifets.json")
    assert p.returncode != 0
    assert "manifets.json" in p.stderr
    assert not (v / "report.html").exists()


def test_the_coverage_line_is_refused_when_nothing_backs_it():
    """The page printed the literal `coverage proof ok` from no input at all:
    --manifest is optional, so a run that passed none still published the claim.
    The one sentence asserting the sweep was lossless was the one nothing backed.
    """
    import sys, os
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
    from report import coverage_note
    assert "不明" in coverage_note({})
    assert "ok" not in coverage_note({})


def test_the_coverage_line_counts_what_the_manifest_holds():
    import sys, os
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
    from report import coverage_note
    note = coverage_note({"predicate_hits": {"a": 3, "b": 0, "c": 7},
                          "dead_predicates": ["b"],
                          "span_overcounts": {"c": 2}})
    # Every number out of the file: arms, the arms that raced, the empty ones.
    assert "3 述語" in note and "空アーム 1" in note and "重複超過 1" in note


def test_a_clean_manifest_says_only_what_it_proved():
    import sys, os
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
    from report import coverage_note
    note = coverage_note({"predicate_hits": {"a": 3}, "dead_predicates": [],
                          "span_overcounts": {}})
    assert note == "coverage proof 取りこぼし 0 / 1 述語"
