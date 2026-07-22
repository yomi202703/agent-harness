"""The A/B harness, whose whole job is to be readable rather than merely run.

Two ways a prompt comparison lies quietly, and both are tested here: a bare
disagreement rate with no floor under it and no direction in it, and a variant
that answered part of the sample scoring as agreement on the rest.
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(__file__)
AB = os.path.join(HERE, "..", "ab.py")
sys.path.insert(0, os.path.join(HERE, ".."))

from ab import MINIMAL, VARIANTS, _slim, _spread, compare  # noqa: E402

CRITERION = "## criterion\n\nAn LLM-based agent that stores and reuses its own records.\n"
ASPECTS = "## aspects\n\n- record-schema: what a stored record holds\n\n"


def _vault(tmp_path, n=12):
    v = tmp_path / "vault"
    v.mkdir(parents=True)
    (v / "STATUS.md").write_text(ASPECTS + CRITERION, encoding="utf-8")
    recs = [{"id": "2607.%05d" % i, "title": "T%d" % i, "abstract": "a%d" % i,
             "comment": None, "categories": "cs.AI", "published": "2026-07-01"}
            for i in range(n)]
    verdicts = []
    for i in range(n):
        if i < 3:
            verdicts.append({"id": recs[i]["id"], "verdict": "in",
                             "why": "boundary: a single-response improver"})
        elif i < 6:
            verdicts.append({"id": recs[i]["id"], "verdict": "in",
                             "why": "stores traces and consults them later"})
        else:
            verdicts.append({"id": recs[i]["id"], "verdict": "out",
                             "why": "retrieval over documents, no execution record"})
    (v / "recs.json").write_text(json.dumps(recs), encoding="utf-8")
    (v / "verdicts.json").write_text(json.dumps(verdicts), encoding="utf-8")
    return v


def _run(*args):
    return subprocess.run([sys.executable, AB, *args], capture_output=True, text=True)


def test_the_sample_takes_the_boundary_class_whole(tmp_path):
    """A uniform sample of a real vault is 71% `out`, most of it papers no prompt
    would keep, so it would measure agreement on the easy cases. The boundary set
    is the one the criterion itself declared undecided."""
    v = _vault(tmp_path)
    p = _run("sample", str(v), "--out", str(tmp_path / "ab"), "--core", "2", "--out-n", "2")
    out = json.loads(p.stdout)
    assert p.returncode == 0
    assert (out["boundary"], out["core"], out["out"]) == (3, 2, 2)
    assert out["n"] == 7
    ref = json.loads((tmp_path / "ab" / "reference.json").read_text(encoding="utf-8"))
    assert sum(1 for r in ref if r["why"].startswith("boundary:")) == 3


def test_the_sample_is_what_the_executor_would_see(tmp_path):
    """Same three fields `triage.py split` ships. A sample carrying more than the
    run does measures a different input than the run."""
    v = _vault(tmp_path)
    _run("sample", str(v), "--out", str(tmp_path / "ab"), "--core", "2", "--out-n", "2")
    sample = json.loads((tmp_path / "ab" / "sample.json").read_text(encoding="utf-8"))
    assert sorted(sample[0]) == ["abstract", "comment", "id", "title"]


def test_the_slim_shape_matches_the_production_filter():
    """Asserted rather than trusted: `split` defines its own copy, and a
    divergence would make the A/B measure an input the run never sees."""
    src = open(os.path.join(HERE, "..", "triage.py"), encoding="utf-8").read()
    body = src[src.index("    def _slim(r):"):]
    for field in ("id", "title", "abstract", "comment"):
        assert '"%s"' % field in body[:body.index("\n\n")]
    assert sorted(_slim({"id": "x"})) == ["abstract", "comment", "id", "title"]


def test_both_variants_carry_the_same_criterion(tmp_path):
    """Or the experiment measures the criterion instead of the prompt."""
    v = _vault(tmp_path)
    for variant in ("current", "minimal"):
        p = _run("prompt", str(v), "--variant", variant,
                 "--out", str(tmp_path / (variant + ".md")))
        assert p.returncode == 0, p.stderr
        text = (tmp_path / (variant + ".md")).read_text(encoding="utf-8")
        assert "stores and reuses its own records" in text


def test_the_minimal_variant_is_actually_shorter_and_keeps_the_output_shape(tmp_path):
    """Stripped to what a filter cannot work without. Covering every id is NOT
    stripped: losing records silently is the failure the line exists to prevent,
    not a prompt variable under test."""
    v = _vault(tmp_path)
    _run("prompt", str(v), "--variant", "minimal", "--out", str(tmp_path / "m.md"))
    _run("prompt", str(v), "--variant", "current", "--out", str(tmp_path / "c.md"))
    m = (tmp_path / "m.md").read_text(encoding="utf-8")
    c = (tmp_path / "c.md").read_text(encoding="utf-8")
    assert len(m) < len(c) / 2
    assert "every id exactly once" in m and '"verdict"' in m


def test_disagreement_is_never_reported_without_its_direction():
    """`in` -> `out` and `out` -> `in` are not the same event at the same rate:
    a wrong `in` costs one line of reading, a wrong `out` is invisible loss."""
    ref = [{"id": "a", "verdict": "in"}, {"id": "b", "verdict": "out"},
           {"id": "c", "verdict": "in"}]
    var = [{"id": "a", "verdict": "out"}, {"id": "b", "verdict": "in"},
           {"id": "c", "verdict": "in"}]
    r = compare(ref, var)
    assert r["disagree"] == 2 and r["rate"] == round(2 / 3, 4)
    assert r["in_to_out"] == ["a"] and r["out_to_in"] == ["b"]


def test_a_variant_that_answered_part_of_the_sample_cannot_score_as_agreement():
    """The failure that reads best. 20 of 66 records answered, all matching, is
    not a 0% disagreement -- it is a broken run, and coverage is what says so."""
    ref = [{"id": "a", "verdict": "in"}, {"id": "b", "verdict": "out"}]
    var = [{"id": "a", "verdict": "in"}]
    r = compare(ref, var)
    assert r["rate"] == 0.0
    assert r["compared"] == 1 and r["reference_n"] == 2
    assert r["missing_from_variant"] == ["b"]


def test_an_id_the_variant_invented_is_named():
    ref = [{"id": "a", "verdict": "in"}]
    var = [{"id": "a", "verdict": "in"}, {"id": "zz", "verdict": "in"}]
    assert compare(ref, var)["not_in_reference"] == ["zz"]


def test_the_spread_is_deterministic_and_covers_the_range():
    """A sample nobody can reproduce cannot be re-run against a third variant,
    and the first k of an id-sorted set is one week of one month."""
    rows = list(range(100))
    assert _spread(rows, 5) == _spread(rows, 5)
    picked = _spread(rows, 5)
    assert len(picked) == 5 and picked[0] < 20 and picked[-1] > 70
    assert _spread(rows, 200) == rows


def test_minimal_is_registered_as_a_variant():
    assert VARIANTS["minimal"] is MINIMAL and "current" in VARIANTS
