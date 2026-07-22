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


def test_the_reported_counts_are_the_counts_that_landed(tmp_path):
    """The printed strata used to be the intended numbers while the files held
    the landed ones, so an id present in verdicts.json and absent from recs.json
    shrank a stratum with no message -- including the boundary class, which is
    supposed to be taken whole."""
    v = _vault(tmp_path)
    recs = json.loads((v / "recs.json").read_text(encoding="utf-8"))
    (v / "recs.json").write_text(json.dumps(recs[2:]), encoding="utf-8")  # drop 2 boundary
    p = _run("sample", str(v), "--out", str(tmp_path / "ab"), "--core", "2", "--out-n", "2")
    out = json.loads(p.stdout)
    ref = json.loads((tmp_path / "ab" / "reference.json").read_text(encoding="utf-8"))
    sample = json.loads((tmp_path / "ab" / "sample.json").read_text(encoding="utf-8"))
    assert out["sampled"]["boundary"] == 1
    assert sum(out["sampled"].values()) == out["n"] == len(ref) == len(sample)
    assert len(out["dropped_not_in_recs"]["boundary"]) == 2


def test_the_sample_is_not_ordered_by_its_own_answer(tmp_path):
    """The defect that shaped the first live measurement. Written stratum by
    stratum the sample came out BBBB...IIII...OOOO, 46 `in` records then 20
    `out`, contiguous: a model reading in order is handed the answer as position,
    and every arm is pushed toward agreement."""
    v = _vault(tmp_path, n=30)
    _run("sample", str(v), "--out", str(tmp_path / "ab"), "--core", "5", "--out-n", "5")
    ref = json.loads((tmp_path / "ab" / "reference.json").read_text(encoding="utf-8"))
    seq = [r["verdict"] for r in ref]
    # Not sorted into runs: at least one `in` follows an `out` and vice versa.
    assert any(a != b for a, b in zip(seq, seq[1:])), seq
    assert seq.count("in") > 1 and seq.count("out") > 1
    assert len(set(seq[:len(seq) // 2])) > 1, seq
    # Same order for the same vault, or a third variant cannot be added later.
    first = [r["id"] for r in ref]
    _run("sample", str(v), "--out", str(tmp_path / "ab2"), "--core", "5", "--out-n", "5")
    again = json.loads((tmp_path / "ab2" / "reference.json").read_text(encoding="utf-8"))
    assert [r["id"] for r in again] == first


def test_an_unscorable_variant_is_refused_not_counted_as_agreement():
    """`agree` was computed by subtracting the two flip lists from the shared
    count, so anything that was neither the exact string `in` nor `out` fell
    through to agreement: a variant returning nulls scored a flawless run."""
    ref = [{"id": "a", "verdict": "in"}, {"id": "b", "verdict": "out"}]
    for bad in ([{"id": "a", "verdict": None}, {"id": "b", "verdict": "out"}],
                [{"id": "a", "verdict": "maybe"}, {"id": "b", "verdict": "out"}],
                [{"id": "a"}, {"id": "b", "verdict": "out"}],
                [{"id": "a", "verdict": "in"}, {"id": "a", "verdict": "out"}]):
        try:
            compare(ref, bad)
        except SystemExit as e:
            assert "not scorable" in str(e)
        else:
            raise AssertionError("scored an unscorable variant: %r" % (bad,))
    # Case and stray space are transcription noise, normalised rather than
    # refused -- and they must land on the RIGHT side of the comparison.
    r = compare(ref, [{"id": "a", "verdict": "IN "}, {"id": "b", "verdict": " Out"}])
    assert r["disagree"] == 0


def test_the_aggregate_cannot_be_read_without_the_strata_that_explain_it():
    """The reading error the first run made. Over a sample holding the boundary
    class whole and 7.8% of `out`, an arm making twice as many `out` errors read
    as parity in the aggregate."""
    ref = [{"id": str(i), "verdict": "out"} for i in range(4)]
    ref += [{"id": "b%d" % i, "verdict": "in"} for i in range(4)]
    var = [{"id": "0", "verdict": "in"}, {"id": "1", "verdict": "in"}]
    var += [{"id": str(i), "verdict": "out"} for i in (2, 3)]
    var += [{"id": "b%d" % i, "verdict": "in"} for i in range(4)]
    strata = {str(i): "out" for i in range(4)}
    strata.update({"b%d" % i: "boundary" for i in range(4)})
    r = compare(ref, var, strata, {"out": 900, "boundary": 100})
    assert r["rate"] == 0.25                       # unweighted mixture
    assert r["by_stratum"]["out"]["rate"] == 0.5
    assert r["by_stratum"]["boundary"]["rate"] == 0.0
    # The corpus number, which is what the aggregate was mistaken for.
    assert r["weighted_rate"] == 0.45


def test_the_boundary_class_is_taken_whole(tmp_path):
    """A uniform sample of a real vault is 71% `out`, most of it papers no prompt
    would keep, so it would measure agreement on the easy cases. The boundary set
    is the one the criterion itself declared undecided."""
    v = _vault(tmp_path)
    p = _run("sample", str(v), "--out", str(tmp_path / "ab"), "--core", "2", "--out-n", "2")
    out = json.loads(p.stdout)
    assert p.returncode == 0
    assert out["sampled"] == {"boundary": 3, "core": 2, "out": 2}
    assert out["n"] == 7
    # The weights the aggregate has to be read against ride with the sample.
    w = json.loads((tmp_path / "ab" / "weights.json").read_text(encoding="utf-8"))
    assert w["population"] == {"boundary": 3, "core": 3, "out": 6}
    assert len(w["strata"]) == 7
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
    """Or the experiment measures the criterion instead of the prompt.

    The earlier version asserted a substring appeared in each file separately and
    never compared the two to each other, so it passed for any implementation
    emitting a constant that contained the phrase -- including two prompts
    carrying different criteria. The criterion regions are extracted and compared
    character for character."""
    v = _vault(tmp_path)
    texts = {}
    for variant in ("current", "minimal"):
        p = _run("prompt", str(v), "--variant", variant,
                 "--out", str(tmp_path / (variant + ".md")))
        assert p.returncode == 0, p.stderr
        text = (tmp_path / (variant + ".md")).read_text(encoding="utf-8")
        start = text.index("## The criterion")
        rest = text[start + len("## The criterion"):]
        end = rest.index("\n## ") if "\n## " in rest else len(rest)
        texts[variant] = rest[:end].strip()
    assert texts["current"] == texts["minimal"] != ""
    assert "stores and reuses its own records" in texts["current"]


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


def test_a_partial_variant_is_visibly_partial_not_silently_perfect():
    """This test used to assert `rate == 0.0` under a name saying the opposite,
    which codified the very reading it claimed to prevent: 20 of 66 answered, all
    matching, is a broken run and not a perfect score. The rate is still over the
    compared set, so what has to hold is that a reader cannot reach it without
    the coverage that contradicts it."""
    ref = [{"id": "a", "verdict": "in"}, {"id": "b", "verdict": "out"}]
    var = [{"id": "a", "verdict": "in"}]
    r = compare(ref, var)
    assert r["compared"] < r["reference_n"]
    assert r["missing_from_variant"] == ["b"]
    # The headline rate is not reportable on its own here, and the fields that
    # say so are adjacent to it rather than somewhere else in the output.
    assert set(("compared", "reference_n", "missing_from_variant")) <= set(r)


def test_an_id_the_variant_invented_is_named():
    ref = [{"id": "a", "verdict": "in"}]
    var = [{"id": "a", "verdict": "in"}, {"id": "zz", "verdict": "in"}]
    assert compare(ref, var)["not_in_reference"] == ["zz"]


def test_the_spread_reaches_both_ends_and_does_not_cluster():
    """The earlier version used len=100, k=5, the one shape where len %% k == 0
    and the truncation was invisible; it also passed for a maximally clustered
    implementation returning [0, 1, 2, 3, 99]. Both are constrained now: the
    endpoints must be reached, and every gap must be within one of even.

    The truncation this replaces was live. k=20 of 78 reached index 58 and the
    last 19 rows could never be sampled."""
    for n, k in ((100, 5), (78, 20), (257, 20), (7, 3), (11, 4)):
        rows = list(range(n))
        picked = _spread(rows, k)
        assert picked == _spread(rows, k), (n, k)
        assert len(picked) == k, (n, k)
        assert picked[0] == 0 and picked[-1] == n - 1, (n, k)
        gaps = [b - a for a, b in zip(picked, picked[1:])]
        assert max(gaps) - min(gaps) <= 1, (n, k, picked)
    assert _spread(list(range(10)), 200) == list(range(10))
    assert _spread(list(range(10)), 0) == []       # --core 0 used to crash
    assert len(_spread(list(range(10)), 1)) == 1


def test_minimal_is_registered_as_a_variant():
    assert VARIANTS["minimal"] is MINIMAL and "current" in VARIANTS


def test_an_ablation_that_matches_nothing_fails_the_build():
    """A variant that silently removes nothing is worse than a failed build: it
    scores as `no difference` and reads as evidence the block does not matter."""
    from ab import ablate
    from triage import PROMPT
    try:
        ablate(PROMPT, "no-such-block")
    except KeyError:
        pass
    else:
        raise AssertionError("unknown block name was accepted")
    broken = PROMPT.replace("When genuinely torn between in and out", "Whenever torn")
    try:
        ablate(broken, "tiebreak-in")
    except SystemExit as e:
        assert "matched nothing" in str(e)
    else:
        raise AssertionError("a moved template ablated nothing and did not say so")


def test_each_ablation_removes_exactly_its_own_block():
    """Paragraph granularity, and nothing else may move: an arm that also
    perturbed a neighbouring block would attribute its effect to the wrong text."""
    from ab import ABLATE, ablate
    from triage import PROMPT
    paras = PROMPT.split("\n\n")
    for name in ABLATE:
        out = ablate(PROMPT, name).split("\n\n")
        assert len(out) == len(paras) - 1, name
        removed = [p for p in paras if p not in out]
        assert len(removed) == 1 and removed[0].startswith(ABLATE[name]), name
        # Order and content of everything else is untouched.
        assert out == [p for p in paras if p is not removed[0]], name
