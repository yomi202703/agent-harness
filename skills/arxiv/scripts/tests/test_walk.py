import json
import os
import subprocess
import sys

HERE = os.path.dirname(__file__)
WALK = os.path.join(HERE, "..", "walk.py")
TRIAGE = os.path.join(HERE, "..", "triage.py")

# The key names are the ones sweep.enumerate_all actually writes (trawl
# sweep.py: watermark / effective_until), not a guess at them.
MANIFEST = {"since": "2026-07-01", "until": "2026-07-21",
            "watermark": "2026-07-19", "effective_until": "2026-07-19",
            "predicate_hits": {}, "dead_predicates": [], "window_totals": {},
            "span_overcounts": {}, "gross": 3, "unique": 3}


def _vault(tmp_path, manifest=MANIFEST, recs=None, verdicts=None):
    v = tmp_path / "vault"
    v.mkdir(parents=True)
    if manifest is not None:
        (v / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    if recs is not None:
        (v / "recs.json").write_text(json.dumps(recs), encoding="utf-8")
    if verdicts is not None:
        (v / "verdicts.json").write_text(json.dumps(verdicts), encoding="utf-8")
    return v


def _run(v, *args):
    p = subprocess.run([sys.executable, WALK, *args], capture_output=True, text=True,
                       cwd=str(v))
    return p


def _next(v, *extra):
    p = _run(v, "next", str(v), *extra)
    return p, json.loads(p.stdout)


def _record(v, since, until):
    p = _run(v, "record", str(v), "--since", since, "--until", until)
    return p, json.loads(p.stdout)


def test_first_round_is_the_watermark_day_itself(tmp_path):
    """Anchored to what the sweep observed, never to today. A vault with only a
    manifest in it has no other date to read, which is the point."""
    v = _vault(tmp_path)
    p, out = _next(v)
    assert p.returncode == 0
    assert out == {"n": 1, "since": "2026-07-19", "until": "2026-07-19"}


# A sweep that declared only the watermark day, so the walk has no swept span to
# clear and its ledger-only arithmetic is what the test sees. The default
# MANIFEST declares 2026-07-01..21, which the walk now steps over in one move.
ONE_DAY = dict(MANIFEST, since="2026-07-19")


def test_second_round_is_the_day_before_the_oldest_day_already_covered(tmp_path):
    v = _vault(tmp_path, manifest=ONE_DAY)
    _record(v, "2026-07-19", "2026-07-19")
    p, out = _next(v)
    assert p.returncode == 0
    assert out == {"n": 2, "since": "2026-07-18", "until": "2026-07-18"}


def test_next_does_not_record_and_record_does(tmp_path):
    """The proposal and the proof are separate files' worth of meaning: a window
    that was proposed but never swept must leave nothing behind."""
    v = _vault(tmp_path)
    _next(v)
    assert not (v / "rounds.json").exists()
    _record(v, "2026-07-19", "2026-07-19")
    assert json.loads((v / "rounds.json").read_text(encoding="utf-8")) == {
        "rounds": [{"n": 1, "since": "2026-07-19", "until": "2026-07-19"}]}


# REACH_DAYS 120 back from the manifest watermark 2026-07-19, inclusive of the
# watermark day itself, so 119 days of subtraction and not 120.
FLOOR = "2026-03-22"
BELOW_FLOOR = "2026-03-21"


def _floored(base):
    """A vault already walked down to the floor, in one recorded round.

    Stands in for stepping there a day at a time: 120 rounds is 240 subprocess
    spawns to prove a boundary that one window states directly.
    """
    v = _vault(base)
    _record(v, FLOOR, "2026-07-19")
    return v


def test_the_walk_ends_at_the_reach_floor(tmp_path):
    """The subject is AI and freshness is the point, so the walk is given an
    oldest day rather than being left to run until a counter expires."""
    v = _floored(tmp_path)
    p, out = _next(v)
    assert p.returncode == 2
    stop = out["stop"]
    # Names the floor, the reach that produced it, and the watermark it was
    # measured from: the three things needed to tell "done" from "broken".
    assert "reach floor %s passed" % FLOOR in stop
    assert "REACH_DAYS 120" in stop and "watermark 2026-07-19" in stop


def test_the_floor_moves_with_the_watermark(tmp_path):
    """The whole reason the floor is relative. Written as a calendar date it would
    be correct the day it was typed and would quietly become permission to reach a
    year back -- the failure it exists to prevent."""
    v = _vault(tmp_path, manifest=dict(MANIFEST, watermark="2026-08-19"))
    p, out = _record(v, FLOOR, FLOOR)
    # A month of index later, the day that WAS the floor is below it.
    assert p.returncode == 2
    assert "below the reach floor" in out["stop"] and "2026-04-22" in out["stop"]
    p, entry = _record(v, "2026-04-22", "2026-04-22")
    assert p.returncode == 0 and entry["since"] == "2026-04-22"


def test_the_floor_holds_whatever_the_stride(tmp_path):
    """What a round count could not do: at 30 rounds the reach was 30 days at a
    stride of one and 210 at a stride of seven, so the oldest day moved whenever
    the stride did. The clamp lands the last window exactly ON the floor instead
    of stopping short of it -- refusing the straddler would leave the days between
    it and the previous round unswept forever, and the walk never comes back."""
    v = _vault(tmp_path)
    _record(v, "2026-03-24", "2026-07-19")
    p, out = _next(v, "--step-days", "7")
    assert p.returncode == 0
    assert (out["since"], out["until"]) == (FLOOR, "2026-03-23")
    p, entry = _record(v, out["since"], out["until"])
    assert p.returncode == 0 and entry["since"] == FLOOR


def test_a_forward_request_is_refused(tmp_path):
    """Overlaps nothing, so the overlap test alone lets it through -- and it
    walks past the watermark into days arxiv has not indexed yet."""
    v = _vault(tmp_path)
    _record(v, "2026-07-19", "2026-07-19")
    p = _run(v, "record", str(v), "--since", "2026-07-20", "--until", "2026-07-20")
    assert p.returncode == 2
    assert "forward request" in json.loads(p.stdout)["stop"]
    # Refused means not written, not written-and-flagged.
    assert len(json.loads((v / "rounds.json").read_text(encoding="utf-8"))["rounds"]) == 1


def test_re_recording_a_window_is_refused_and_the_clash_is_named(tmp_path):
    """The coverage proof reads the recorded windows as a partition of the swept
    days. Re-recording one breaks that and is not a forward request, so a
    direction test waves it through -- the test has to be overlap."""
    v = _vault(tmp_path)
    _record(v, "2026-07-19", "2026-07-19")
    _record(v, "2026-07-18", "2026-07-18")
    p = _run(v, "record", str(v), "--since", "2026-07-18", "--until", "2026-07-18")
    assert p.returncode == 2
    stop = json.loads(p.stdout)["stop"]
    # Naming the clash is the whole value of the refusal: "rejected" alone leaves
    # the operator guessing which recorded round they collided with.
    assert "round 2" in stop and "2026-07-18..2026-07-18" in stop
    assert "round 1" not in stop
    assert len(json.loads((v / "rounds.json").read_text(encoding="utf-8"))["rounds"]) == 2


def test_a_window_straddling_a_recorded_one_is_refused(tmp_path):
    """Partial overlap, the case an equality check would miss: 07-16..07-18
    shares only its newest day with the recorded 07-18."""
    v = _vault(tmp_path)
    _record(v, "2026-07-19", "2026-07-19")
    _record(v, "2026-07-18", "2026-07-18")
    p = _run(v, "record", str(v), "--since", "2026-07-16", "--until", "2026-07-18")
    assert p.returncode == 2
    assert "round 2" in json.loads(p.stdout)["stop"]


def test_the_window_abutting_a_recorded_one_is_accepted(tmp_path):
    """The other side of the same boundary: windows are inclusive on both ends,
    so 07-17 touches 07-18 without sharing a day and must go through. An
    off-by-one in the overlap test stalls the walk permanently."""
    v = _vault(tmp_path)
    _record(v, "2026-07-19", "2026-07-19")
    _record(v, "2026-07-18", "2026-07-18")
    p, entry = _record(v, "2026-07-17", "2026-07-17")
    assert p.returncode == 0
    assert entry == {"n": 3, "since": "2026-07-17", "until": "2026-07-17"}


def test_the_very_first_record_is_checked_against_the_watermark(tmp_path):
    """Ruling 16, the reviewer's exact path. The direction check used to sit
    behind `if rounds:`, so the ONE round that anchors every later one was checked
    against nothing. A bogus date there validates every later round cleanly and
    spends the whole walk on days arxiv never indexed."""
    v = _vault(tmp_path)  # watermark 2026-07-19, no rounds.json
    p = _run(v, "record", str(v), "--since", "2027-12-31", "--until", "2027-12-31")
    assert p.returncode == 2
    stop = json.loads(p.stdout)["stop"]
    assert "forward request" in stop and "watermark 2026-07-19" in stop
    assert not (v / "rounds.json").exists()


def test_the_watermark_day_itself_is_still_recordable(tmp_path):
    """The other side of that boundary: the frontier is inclusive, so round 1 at
    the watermark -- exactly what `next` proposes -- must go through. An
    off-by-one here bricks the walk before it starts."""
    v = _vault(tmp_path)
    p, entry = _record(v, "2026-07-19", "2026-07-19")
    assert p.returncode == 0
    assert entry == {"n": 1, "since": "2026-07-19", "until": "2026-07-19"}


def test_a_recorded_round_can_never_raise_the_frontier(tmp_path):
    """The frontier is the watermark and nothing else. The walk runs backward, so
    a recorded round is always older anyway -- deferring to it can only ever
    loosen the anchor, never tighten it."""
    v = _vault(tmp_path)
    _record(v, "2026-07-19", "2026-07-19")
    _record(v, "2026-07-18", "2026-07-18")
    p = _run(v, "record", str(v), "--since", "2026-07-20", "--until", "2026-07-20")
    assert p.returncode == 2
    assert "watermark 2026-07-19" in json.loads(p.stdout)["stop"]


TAMPERED = {"rounds": [{"n": 1, "since": "2027-01-01", "until": "2027-01-01"}]}


def test_both_commands_refuse_a_tampered_ledger_and_name_it(tmp_path):
    """Ruling 24. `record` alone refusing was not enough: the loop calls `next`
    to pick its move, so on a poisoned vault it received a proposal that looked
    executable, `record` bounced it, and the loop halted with nothing anywhere
    saying the ledger was the reason. An operator saw only the symptom."""
    v = _vault(tmp_path)  # watermark 2026-07-19
    (v / "rounds.json").write_text(json.dumps(TAMPERED), encoding="utf-8")
    for args in (("next", str(v)),
                 ("record", str(v), "--since", "2026-05-01", "--until", "2026-05-01")):
        stop = _refusal(v, *args)
        assert "tampered ledger" in stop
        # Names which round, how it is out of bounds, and where the bound came
        # from -- the three things needed to reconcile the file.
        assert "round 1 (2027-01-01..2027-01-01)" in stop
        assert "watermark 2026-07-19" in stop and "(from manifest.json)" in stop
    # Nothing was appended: the poisoned ledger is left exactly as found.
    assert json.loads((v / "rounds.json").read_text(encoding="utf-8")) == TAMPERED


def test_a_poisoned_round_no_longer_adopts_an_innocent_window(tmp_path):
    """The window here is entirely sound -- older than the watermark, overlapping
    nothing. The forward check never fired for it, so it used to append cleanly
    to a corrupt ledger and inherit its corruption."""
    v = _vault(tmp_path)
    (v / "rounds.json").write_text(json.dumps(TAMPERED), encoding="utf-8")
    p = _run(v, "record", str(v), "--since", "2026-05-01", "--until", "2026-05-01")
    assert p.returncode == 2
    assert len(json.loads((v / "rounds.json").read_text(encoding="utf-8"))["rounds"]) == 1


def test_a_ledger_sitting_exactly_on_the_watermark_is_not_tampered(tmp_path):
    """The boundary the check must not overshoot: round 1 records the watermark
    day itself, so `>` and not `>=`. A `>=` here refuses every sound vault from
    round 2 onward."""
    v = _vault(tmp_path, manifest=ONE_DAY)
    _record(v, "2026-07-19", "2026-07-19")
    p, out = _next(v)
    assert p.returncode == 0
    assert (out["since"], out["until"]) == ("2026-07-18", "2026-07-18")


def test_next_refuses_an_un_enumerated_vault_even_once_rounds_exist(tmp_path):
    """`next` now resolves the watermark on every call, because that is the only
    thing a ledger can be checked against. It therefore refuses a vault with no
    evidence whether or not rounds exist -- which is what `record` already did."""
    v = _vault(tmp_path, manifest=None)
    (v / "rounds.json").write_text(json.dumps(
        {"rounds": [{"n": 1, "since": "2026-07-19", "until": "2026-07-19"}]}),
        encoding="utf-8")
    assert "has not been enumerated" in _refusal(v, "next", str(v))


def test_a_tampered_rounds_file_cannot_raise_the_anchor(tmp_path):
    """Ruling 21, the reviewer's second path. With the frontier at
    max(newest recorded, watermark), one hand-written `until` in rounds.json
    lifted the anchor and the remaining rounds walked days arxiv has not indexed.
    In a sound vault every recorded `until` is already <= the watermark, so the
    max() could differ only when the file had been tampered with -- exactly when
    deferring to it is pure harm."""
    v = _vault(tmp_path)  # watermark 2026-07-19
    (v / "rounds.json").write_text(json.dumps(
        {"rounds": [{"n": 1, "since": "2027-01-01", "until": "2027-01-01"}]}),
        encoding="utf-8")
    p = _run(v, "record", str(v), "--since", "2026-12-31", "--until", "2026-12-31")
    assert p.returncode == 2
    assert "watermark 2026-07-19" in json.loads(p.stdout)["stop"]
    # `next` still proposes off the poisoned round -- it only reads the file it is
    # given -- but nothing reaches rounds.json, so the walk halts here instead of
    # burning its remaining rounds on unindexed days.
    assert len(json.loads((v / "rounds.json").read_text(encoding="utf-8"))["rounds"]) == 1


def test_a_refusal_names_where_the_frontier_came_from(tmp_path):
    """Ruling 22. Every refusal said "the watermark" whichever source answered, so
    an operator bounced off a recs-derived frontier went to manifest.json and
    found nothing there to explain it."""
    v = _vault(tmp_path)
    assert "(from manifest.json)" in _refusal(
        v, "record", str(v), "--since", "2026-07-20", "--until", "2026-07-20")
    w = _vault(tmp_path / "fb", manifest=None, recs=[
        {"id": "2607.00001", "published": "2026-07-11T00:00:00Z"}])
    assert "(from recs.json fallback)" in _refusal(
        w, "record", str(w), "--since", "2026-07-12", "--until", "2026-07-12")


def test_record_announces_the_recs_fallback_the_way_next_does(tmp_path):
    """`record` resolved the watermark and then dropped its provenance, so the two
    commands disagreed about whether the fallback was worth mentioning."""
    v = _vault(tmp_path, manifest=None, recs=[
        {"id": "2607.00001", "published": "2026-07-11T00:00:00Z"}])
    _, out = _next(v)
    assert out["watermark_source"] == "recs"
    p, entry = _record(v, "2026-07-11", "2026-07-11")
    assert p.returncode == 0
    assert entry["watermark_source"] == "recs"
    # A manifest-backed vault stays quiet, in both commands.
    m = _vault(tmp_path / "m")
    assert "watermark_source" not in _next(m)[1]
    assert "watermark_source" not in _record(m, "2026-07-19", "2026-07-19")[1]


def test_record_refuses_a_vault_that_was_never_enumerated(tmp_path):
    """Ruling 17. No manifest and no dated recs means no evidence of what the
    index holds, so there is nothing to check the caller's dates against -- and
    nothing to walk back from either."""
    v = _vault(tmp_path, manifest=None)
    p = _run(v, "record", str(v), "--since", "2026-07-19", "--until", "2026-07-19")
    assert p.returncode == 2
    assert "has not been enumerated yet" in json.loads(p.stdout)["stop"]
    assert not (v / "rounds.json").exists()


def test_next_refuses_a_vault_that_was_never_enumerated(tmp_path):
    v = _vault(tmp_path, manifest=None)
    p = _run(v, "next", str(v))
    assert p.returncode == 2
    assert "has not been enumerated yet" in json.loads(p.stdout)["stop"]


def test_record_stops_at_the_floor_too(tmp_path):
    """Ruling 18, inherited by the floor from the round cap it replaced.
    rounds.json is the state and `record` is what writes it, so a bound enforced
    only on the proposal is one that stepping through by hand walks straight
    past."""
    v = _vault(tmp_path)
    p = _run(v, "record", str(v), "--since", BELOW_FLOOR, "--until", BELOW_FLOOR)
    assert p.returncode == 2
    stop = json.loads(p.stdout)["stop"]
    assert "below the reach floor" in stop and FLOOR in stop
    # Refused means not written: the floor is an invariant of the file, not advice.
    assert not (v / "rounds.json").exists()


def test_the_floor_day_itself_is_still_recordable(tmp_path):
    """The other side of that boundary, and the one an off-by-one silently eats:
    the floor is inclusive, so the window `next` clamps to it must go through."""
    v = _vault(tmp_path)
    p, entry = _record(v, FLOOR, FLOOR)
    assert p.returncode == 0
    assert entry == {"n": 1, "since": FLOOR, "until": FLOOR}


def test_a_window_straddling_the_floor_is_refused_not_trimmed(tmp_path):
    """`next` clamps its own proposal; `record` does not clamp the caller's. A
    trim here would write a window narrower than the one actually swept, and the
    coverage proof reads rounds.json as what was covered."""
    v = _vault(tmp_path)
    p = _run(v, "record", str(v), "--since", BELOW_FLOOR, "--until", "2026-04-01")
    assert p.returncode == 2
    assert "below the reach floor" in json.loads(p.stdout)["stop"]


def test_step_days_below_one_is_refused_the_same_way(tmp_path):
    v = _vault(tmp_path)
    p = _run(v, "next", str(v), "--step-days", "0")
    assert p.returncode == 2
    assert p.stderr == ""
    assert "--step-days" in json.loads(p.stdout)["stop"]


def _refusal(v, *args):
    """Assert the shape ruling 19 promises, and hand back the message."""
    p = _run(v, *args)
    assert p.returncode == 2, p.stdout + p.stderr
    assert p.stderr == "", p.stderr
    return json.loads(p.stdout)["stop"]


def test_every_exit_path_this_script_owns_leaves_by_the_same_door(tmp_path):
    """Rulings 19 and 20, enumerated rather than sampled.

    The earlier version of this test walked ONE path (`--since` after `--until`)
    and so proved nothing about the rest: three of them were still escaping as
    tracebacks, exit 1 with empty stdout, which is the shape an unattended caller
    cannot tell from a crash. Every refusal the script itself makes is listed
    here. Argparse's exits are deliberately excluded -- see the test below."""
    v = _vault(tmp_path)
    bad = _vault(tmp_path / "bare", manifest=None)
    _record(v, "2026-07-19", "2026-07-19")
    assert "--step-days" in _refusal(v, "next", str(v), "--step-days", "0")
    assert "has not been enumerated" in _refusal(bad, "next", str(bad))
    assert "has not been enumerated" in _refusal(
        bad, "record", str(bad), "--since", "2026-07-19", "--until", "2026-07-19")
    assert "later than" in _refusal(
        v, "record", str(v), "--since", "2026-07-19", "--until", "2026-07-18")
    assert "forward request" in _refusal(
        v, "record", str(v), "--since", "2026-07-20", "--until", "2026-07-20")
    assert "below the reach floor" in _refusal(
        v, "record", str(v), "--since", BELOW_FLOOR, "--until", BELOW_FLOOR)
    w = _floored(tmp_path / "atfloor")
    assert "reach floor" in _refusal(w, "next", str(w))
    assert "overlapping request" in _refusal(
        v, "record", str(v), "--since", "2026-07-19", "--until", "2026-07-19")


def test_a_malformed_cli_date_is_a_refusal_not_a_traceback(tmp_path):
    """Ruling 20, the reviewer's path. This is the input class `record` exists to
    distrust, so it is the worst possible one to crash on: an unattended caller
    passing `07/19/2026` got a ValueError and an empty stdout."""
    v = _vault(tmp_path)
    for bad in ("notadate", "2026-13-01", "", "07/19/2026"):
        stop = _refusal(v, "record", str(v), "--since", bad, "--until", "2026-07-19")
        # Names which argument and what was wrong with it, not just "bad input".
        assert "--since" in stop and json.dumps(bad) in stop
    assert "--until" in _refusal(
        v, "record", str(v), "--since", "2026-07-19", "--until", "nope")
    assert not (v / "rounds.json").exists()


def test_an_unreadable_manifest_is_a_refusal_not_a_traceback(tmp_path):
    v = _vault(tmp_path)
    (v / "manifest.json").write_text("{not json", encoding="utf-8")
    for args in (("next", str(v)),
                 ("record", str(v), "--since", "2026-07-19", "--until", "2026-07-19")):
        stop = _refusal(v, *args)
        assert "manifest.json" in stop and "unreadable" in stop


def test_a_manifest_watermark_that_is_not_a_date_is_a_refusal(tmp_path):
    v = _vault(tmp_path, manifest=dict(MANIFEST, watermark="soon"))
    stop = _refusal(v, "next", str(v))
    assert "manifest.json `watermark`" in stop and "soon" in stop


def test_a_malformed_rounds_file_is_a_refusal_not_a_traceback(tmp_path):
    """`next` reads `since` and `record` reads `until`, so a file missing one key
    used to crash in one command and not the other. Both are checked up front now,
    so both commands refuse the same file for the same stated reason."""
    cases = {
        '{"rounds": [{"n": 1, "until": "2026-07-19"}]}': "has no `since`",
        '{"rounds": [{"n": 1, "since": "2026-07-19"}]}': "has no `until`",
        '{"rounds": [{"n": 1, "since": "nope", "until": "2026-07-19"}]}': "not a YYYY-MM-DD",
        '{"rounds": ["2026-07-19"]}': "expected an object",
        '{"rounds": {"n": 1}}': "expected a list",
        "{not json": "unreadable",
    }
    for i, (body, expected) in enumerate(cases.items()):
        v = _vault(tmp_path / ("c%d" % i))
        (v / "rounds.json").write_text(body, encoding="utf-8")
        assert expected in _refusal(v, "next", str(v)), body
        assert expected in _refusal(
            v, "record", str(v), "--since", "2026-07-01", "--until", "2026-07-01"), body


def test_rounds_entry_without_n_is_refused_walk_py_239_and_325(tmp_path):
    """Site: `r["n"]` in `_tampered` (walk.py:239) and in the overlap message
    (walk.py:325). `_read_rounds` validated `since` and `until` but not `n`, and
    every fixture above happened to carry one. Worst possible landing spot: the
    tamper check exists only to catch a hand-edited ledger, and dropping `n` is
    the commonest hand-edit there is."""
    ledger = {"rounds": [{"since": "2027-01-01", "until": "2027-01-01"}]}
    v = _vault(tmp_path)
    (v / "rounds.json").write_text(json.dumps(ledger), encoding="utf-8")
    assert "has no `n`" in _refusal(v, "next", str(v))
    w = _vault(tmp_path / "b")
    (w / "rounds.json").write_text(json.dumps(
        {"rounds": [{"since": "2026-07-19", "until": "2026-07-19"}]}), encoding="utf-8")
    assert "has no `n`" in _refusal(
        w, "record", str(w), "--since", "2026-07-19", "--until", "2026-07-19")


def test_a_manifest_that_is_not_an_object_is_refused_walk_py_197(tmp_path):
    """Site: `.get("watermark")` on whatever json.load returned (walk.py:197).
    `_load` wrapped JSONDecodeError, so syntactically valid JSON of the wrong
    type walked straight past it into an AttributeError."""
    v = _vault(tmp_path, manifest=None)
    (v / "manifest.json").write_text("[]", encoding="utf-8")
    assert "expected an object" in _refusal(v, "next", str(v))


def test_a_wrapped_recs_file_reads_the_same_way_everywhere_walk_py_179(tmp_path):
    """Site: `r["published"]` / `r.get("published")` in `_published_days`
    (walk.py:178-179). `terms-input` peeled the dict form off recs.json while the
    watermark path fed the raw document to the record loop, so one file was read
    two different ways by one script -- and the second way crashed."""
    v = _vault(tmp_path, manifest=None)
    (v / "recs.json").write_text(json.dumps(
        {"records": [{"id": "x", "published": "2026-07-11T00:00:00Z"}]}), encoding="utf-8")
    p, out = _next(v)
    assert p.returncode == 0
    assert (out["until"], out["watermark_source"]) == ("2026-07-11", "recs")


def test_a_recs_entry_that_is_not_an_object_is_refused_walk_py_178(tmp_path):
    v = _vault(tmp_path, manifest=None)
    (v / "recs.json").write_text(json.dumps(["2026-07-11"]), encoding="utf-8")
    assert "recs.json entry 1 is malformed" in _refusal(v, "next", str(v))


def test_a_ledger_under_an_unknown_key_is_refused_not_emptied(tmp_path):
    """Ruling 25, site: `doc.get("rounds", [])` (was walk.py:105). A singular-typo
    `{"round": [...]}` counted as zero rounds, and `record` then rewrote the file
    from scratch -- the coverage proof deleted by a typo, silently."""
    ledger = {"round": [{"n": 1, "since": "2026-07-19", "until": "2026-07-19"}]}
    v = _vault(tmp_path)
    (v / "rounds.json").write_text(json.dumps(ledger), encoding="utf-8")
    stop = _refusal(v, "record", str(v), "--since", "2026-07-18", "--until", "2026-07-18")
    assert "expected a list, or an object with a `rounds` list" in stop
    assert '"round"' in stop  # names the key it actually found
    # The point of the refusal: the ledger is still there.
    assert json.loads((v / "rounds.json").read_text(encoding="utf-8")) == ledger


def test_an_unwritable_out_prefix_is_refused_walk_py_100(tmp_path):
    """Site: `open(path, "w")` for the terms-input pair (walk.py:100). `--out`
    names a path the caller chose, so a missing directory arrives on the same
    untrusted channel as everything else -- not an argparse error, so ruling 23's
    exemption does not cover it."""
    v = _vault(tmp_path, recs=RECS, verdicts=VERDICTS)
    stop = _refusal(v, "terms-input", str(v), "--out", str(tmp_path / "nodir" / "ti"))
    assert "cannot write" in stop


def test_a_recs_file_that_is_not_utf8_is_refused_walk_py_86(tmp_path):
    """Site: `open(...)` / `json.load` in `_load` (walk.py:86-87). The wrapper
    caught JSONDecodeError and OSError; UnicodeDecodeError is neither, it rides
    in on ValueError, so a vault file that is not text at all slipped both arms."""
    v = _vault(tmp_path, manifest=None)
    (v / "recs.json").write_bytes(b"\xff\xfe\x00binary")
    assert "unreadable" in _refusal(v, "next", str(v))


def test_a_verdicts_file_of_the_wrong_type_is_refused(tmp_path):
    """Site: the `verdicts` unwrap in cmd_terms_input. Same treatment as recs, so
    the pair cannot be half-checked."""
    v = _vault(tmp_path, recs=RECS)
    (v / "verdicts.json").write_text(json.dumps({"verdict": []}), encoding="utf-8")
    assert "verdicts.json is malformed" in _refusal(
        v, "terms-input", str(v), "--out", str(tmp_path / "ti"))


def test_a_malformed_rounds_file_is_named_before_any_other_refusal(tmp_path):
    """Checking the file up front is what makes the message the file's, not the
    request's. Left to the downstream date arithmetic, this request trips the
    forward check first and the operator is told to walk backward -- advice that
    cannot help, because the walk is reading a rounds.json it cannot parse."""
    v = _vault(tmp_path)  # watermark 2026-07-19
    (v / "rounds.json").write_text(json.dumps(
        {"rounds": [{"n": 1, "since": "2026-07-19", "until": "nope"}]}), encoding="utf-8")
    stop = _refusal(v, "record", str(v), "--since", "2026-08-01", "--until", "2026-08-01")
    assert "rounds.json entry 1 `until`" in stop
    assert "forward request" not in stop


def test_argparse_exits_are_outside_the_guarantee(tmp_path):
    """Ruling 23. A missing `--since` is a programming error in the caller, a
    different layer from a refusal the walk hands down at runtime, so argparse is
    not wrapped. The docstring claims only what holds: non-zero with an empty
    stderr means JSON on stdout."""
    v = _vault(tmp_path)
    for args in (("record", str(v)), ("next", str(v), "--step-days", "x"), ()):
        p = _run(v, *args)
        assert p.returncode == 2
        assert p.stdout == ""
        assert "usage:" in p.stderr


def test_step_days_widens_the_window_and_the_stride(tmp_path):
    v = _vault(tmp_path, manifest=ONE_DAY)
    _, out = _next(v, "--step-days", "3")
    assert (out["since"], out["until"]) == ("2026-07-17", "2026-07-19")
    _record(v, out["since"], out["until"])
    _, out = _next(v, "--step-days", "3")
    assert (out["since"], out["until"]) == ("2026-07-14", "2026-07-16")


def test_a_missing_manifest_watermark_falls_back_to_recs_and_says_so(tmp_path):
    v = _vault(tmp_path, manifest=None, recs=[
        {"id": "2607.00001", "published": "2026-07-05T00:00:00Z"},
        {"id": "2607.00002", "published": "2026-07-11T00:00:00Z"}])
    p, out = _next(v)
    assert p.returncode == 0
    assert out["until"] == "2026-07-11"
    # The substitution is announced: a watermark read off the records is only as
    # complete as the last triage, and hiding the swap would hide that.
    assert out["watermark_source"] == "recs"


RECS = [{"id": "2607.00001", "title": "A paper", "abstract": "x",
         "published": "2026-07-19T00:00:00Z"},
        {"id": "2607.00002", "title": "B paper", "abstract": "y",
         "published": "2026-07-18T00:00:00Z"},
        {"id": "2607.00003", "title": "C paper", "abstract": "z",
         "published": "2026-07-10T00:00:00Z"}]
VERDICTS = [{"id": "2607.00001", "verdict": "in", "why": "stores and reuses traces"},
            {"id": "2607.00002", "verdict": "out", "why": "retrieval over documents"},
            {"id": "2607.00003", "verdict": "in", "why": "distills a skill library"}]


def test_terms_input_passes_the_pair_through_whole(tmp_path):
    """A vault that has not walked yet still has a corpus. Returning an empty or
    trimmed pair would only make `terms` weaker one step later, for no reason."""
    v = _vault(tmp_path, recs=RECS, verdicts=VERDICTS)
    p = _run(v, "terms-input", str(v), "--out", str(tmp_path / "ti"))
    assert p.returncode == 0
    assert json.loads(p.stdout)["rounds"] == 0
    assert json.loads((tmp_path / "ti-recs.json").read_text(encoding="utf-8")) == RECS
    assert json.loads((tmp_path / "ti-verdicts.json").read_text(encoding="utf-8")) == VERDICTS


def test_recorded_rounds_never_shrink_the_set(tmp_path):
    """rounds.json is provenance, not a filter. Selecting recs.json down to the
    recorded windows shrinks the corpus instead of growing it -- the walk runs
    backward from the watermark, so those windows sit INSIDE the original sweep's
    window and 07-10 here would be dropped despite already being triaged. The
    whole purpose is a large in set (172 records proved two holes; 89 was noise)."""
    v = _vault(tmp_path, recs=RECS, verdicts=VERDICTS)
    _record(v, "2026-07-19", "2026-07-19")
    _record(v, "2026-07-18", "2026-07-18")
    p = _run(v, "terms-input", str(v), "--out", str(tmp_path / "ti"))
    assert p.returncode == 0
    out = json.loads(p.stdout)
    # The round count is still reported: how much walking backs the set is worth
    # knowing. It just does not select anything.
    assert out["rounds"] == 2
    assert (out["records"], out["verdicts"]) == (len(RECS), len(VERDICTS))
    assert json.loads((tmp_path / "ti-recs.json").read_text(encoding="utf-8")) == RECS
    assert json.loads((tmp_path / "ti-verdicts.json").read_text(encoding="utf-8")) == VERDICTS


def test_the_pair_terms_input_writes_is_what_triage_terms_eats(tmp_path):
    v = _vault(tmp_path, recs=RECS, verdicts=VERDICTS)
    (v / "predicates.json").write_text(json.dumps(["(ti:agent OR abs:agent)"]),
                                       encoding="utf-8")
    _run(v, "terms-input", str(v), "--out", str(tmp_path / "ti"))
    p = subprocess.run([sys.executable, TRIAGE, "terms",
                        str(tmp_path / "ti-recs.json"),
                        str(tmp_path / "ti-verdicts.json"),
                        str(v / "predicates.json"), "--top", "5"],
                       capture_output=True, text=True, cwd=str(v))
    assert p.returncode == 0
    assert json.loads(p.stdout)["in_records"] == 2


def test_both_files_are_unwrapped_from_their_dict_form(tmp_path):
    """Both sides, symmetrically. trawl writes recs.json as a bare list today
    (trawl.py:998), so the dict form is latent -- but unwrapping verdicts and not
    recs is the kind of asymmetry that reads as deliberate later and is not."""
    v = _vault(tmp_path)
    (v / "recs.json").write_text(json.dumps({"records": RECS}), encoding="utf-8")
    (v / "verdicts.json").write_text(json.dumps({"verdicts": VERDICTS}), encoding="utf-8")
    p = _run(v, "terms-input", str(v), "--out", str(tmp_path / "ti"))
    assert p.returncode == 0
    assert json.loads((tmp_path / "ti-recs.json").read_text(encoding="utf-8")) == RECS
    assert json.loads((tmp_path / "ti-verdicts.json").read_text(encoding="utf-8")) == VERDICTS


def test_flagged_verdicts_pass_through_untouched(tmp_path):
    """`triage.py` grew an aspect flag on `in` verdicts. Nothing here reads a
    verdict beyond its id, so the flag must survive the join verbatim."""
    flagged = [dict(VERDICTS[0], flag="memory-write"), VERDICTS[1], VERDICTS[2]]
    v = _vault(tmp_path, recs=RECS, verdicts=flagged)
    _record(v, "2026-07-19", "2026-07-19")
    _run(v, "terms-input", str(v), "--out", str(tmp_path / "ti"))
    kept = json.loads((tmp_path / "ti-verdicts.json").read_text(encoding="utf-8"))
    assert kept == flagged


def test_round_two_clears_the_span_the_original_sweep_already_covered(tmp_path):
    """Found on the live vault. rounds.json knows nothing about the sweep that
    filled recs.json, so reading the ledger alone the walk crawled back through
    the sweep's own window: 19 rounds re-enumerating days already held, every one
    deduping away to nothing. The manifest declares that span; read it."""
    v = _vault(tmp_path)  # manifest since 2026-07-01, watermark 2026-07-19
    _, out = _next(v)
    assert (out["since"], out["until"]) == ("2026-07-19", "2026-07-19")
    _record(v, out["since"], out["until"])
    p, out = _next(v)
    assert p.returncode == 0
    # Not 07-18, which sits inside the swept span.
    assert (out["since"], out["until"]) == ("2026-06-30", "2026-06-30")


def test_round_one_still_re_reaches_the_watermark_day(tmp_path):
    """The one deliberate overlap, and it must survive the fix above. arxiv
    announces on a delay, so the watermark day is the one day the original sweep
    saw incompletely; re-reaching it costs a day that dedups and can only add."""
    v = _vault(tmp_path)
    _, out = _next(v)
    assert out["until"] == "2026-07-19" == MANIFEST["watermark"]


def test_a_vault_with_no_manifest_walks_off_the_ledger_as_before(tmp_path):
    """Absent is not zero. With no manifest there is no declared span, and the
    walk falls back to the recorded rounds, which is where it started."""
    v = _vault(tmp_path, manifest=None, recs=[
        {"id": "2607.00001", "published": "2026-07-11T00:00:00Z"}])
    _record(v, "2026-07-11", "2026-07-11")
    p, out = _next(v)
    assert p.returncode == 0
    assert (out["since"], out["until"]) == ("2026-07-10", "2026-07-10")


def test_a_manifest_since_that_is_not_a_date_is_a_refusal(tmp_path):
    v = _vault(tmp_path, manifest=dict(MANIFEST, since="last tuesday"))
    _record(v, "2026-07-19", "2026-07-19")
    assert "manifest.json `since`" in _refusal(v, "next", str(v))
