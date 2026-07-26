"""Resume-on-rewalk for run_window: skip complete surfaces, re-acquire the rest."""

from ledger import Ledger
from run_window import main
from window import close_window, open_window, window_id


WINDOW = "2026-07"
GEN = 1


def _attempt(state, attempt=1, accepted=0, rejected=0, error=None):
    return {
        "attempt": attempt,
        "state": state,
        "error": error,
        "accepted": accepted,
        "rejected": rejected,
    }


def _surface_entry(queries, hits, capped, attempts, reused=None):
    entry = {
        "queries": queries,
        "hits": hits,
        "capped": capped,
        "attempts": attempts,
    }
    if reused is not None:
        entry["reused"] = reused
    return entry


def _seed_partial(led, surfaces):
    """Write an open then partial window with the given surface map."""
    open_window(led, GEN, WINDOW, True)
    close_window(
        led, GEN, WINDOW, "partial", surfaces, None, None,
        note="seed partial for re-walk tests",
    )


def _seed_sighting(led, surface, claim):
    rec, rej = led.record_sighting({
        "generation": GEN,
        "window": WINDOW,
        "surface": surface,
        "source_url": f"https://example.org/{surface}/{claim}",
        "source_kind": surface,
        "source_date": "2026-07-01",
        "primary": True,
        "span": f"verbatim {claim}",
        "claim": claim,
        "collector": {"worker": "test", "model": "test", "effort": "low"},
    })
    assert rej is None, rej
    return rec


def _ok_result(surface, queries=None, hits=1):
    return {
        "state": "complete",
        "accepted": [],
        "rejected": [],
        "hits": hits,
        "queries": queries if queries is not None else [f"q-{surface}"],
        "capped": False,
        "error": None,
    }


def _fail_result():
    return {
        "state": "failed",
        "accepted": [],
        "rejected": [],
        "hits": 0,
        "queries": [],
        "capped": False,
        "error": "injected failure",
    }


def _recording_acquire(calls, results_by_surface):
    """Return an acquire_fn that records calls and serves fixed results."""

    def acquire_fn(led, generation, window, surface, instructions):
        calls.append(surface)
        result = results_by_surface.get(surface)
        if result is None:
            raise AssertionError(f"unexpected acquire for surface {surface!r}")
        # Return a fresh dict so callers can mutate without sharing state.
        return dict(result)

    return acquire_fn


def _recording_merge(merge_calls):
    def merge_fn(led, generation, window, sightings):
        merge_calls.append(list(sightings))
        return {
            "new_mechanisms": [],
            "new_contradictions": [],
            "attached": [],
        }

    return merge_fn


def _folded_window(led):
    wid = window_id(GEN, WINDOW)
    return next(r for r in led.latest("window") if r["id"] == wid)


def test_g1_no_prior_record_acquires_every_surface(tmp_path, capsys):
    led = Ledger(tmp_path)
    calls = []
    merge_calls = []
    results = {
        "git": _ok_result("git"),
        "x": _ok_result("x"),
        "paper": _ok_result("paper"),
    }
    rc = main(
        ["--ledger", str(tmp_path), "--generation", str(GEN),
         "--window", WINDOW, "--date-complete",
         "--surfaces", "git,x,paper"],
        acquire_fn=_recording_acquire(calls, results),
        merge_fn=_recording_merge(merge_calls),
    )
    assert calls == ["git", "x", "paper"]
    assert len(merge_calls) == 1
    folded = _folded_window(led)
    assert folded["state"] == "complete"
    for surface in ("git", "x", "paper"):
        assert "reused" not in folded["surfaces"][surface]
    assert rc in (0, 1)  # audit may fail without mechanisms; not under test


def test_g2_partial_with_paper_complete_reacquires_git_only(tmp_path, capsys):
    led = Ledger(tmp_path)
    paper_queries = ["arxiv search methods", "methodology survey"]
    _seed_partial(led, {
        "paper": _surface_entry(
            paper_queries, 12, False,
            [_attempt("complete", accepted=2)],
        ),
        "git": _surface_entry(
            ["repo search"], 0, False,
            [_attempt("failed", attempt=1, error="timeout"),
             _attempt("failed", attempt=2, error="timeout"),
             _attempt("failed", attempt=3, error="timeout")],
        ),
    })
    _seed_sighting(led, "paper", "walk windows")

    calls = []
    merge_calls = []
    results = {"git": _ok_result("git", queries=["fresh git query"], hits=3)}
    main(
        ["--ledger", str(tmp_path), "--generation", str(GEN),
         "--window", WINDOW, "--date-complete",
         "--surfaces", "paper,git"],
        acquire_fn=_recording_acquire(calls, results),
        merge_fn=_recording_merge(merge_calls),
    )
    assert calls == ["git"], f"expected git only, got {calls}"
    folded = _folded_window(led)
    paper = folded["surfaces"]["paper"]
    assert paper["queries"] == paper_queries
    assert paper["hits"] == 12
    assert paper["capped"] is False
    assert paper.get("reused") is True
    git = folded["surfaces"]["git"]
    assert git["queries"] == ["fresh git query"]
    assert git["hits"] == 3
    assert "reused" not in git


def test_g3_reused_sightings_recovered_and_passed_to_merge(tmp_path, capsys):
    led = Ledger(tmp_path)
    _seed_partial(led, {
        "paper": _surface_entry(
            ["q"], 2, False, [_attempt("complete", accepted=2)]),
        "git": _surface_entry(
            [], 0, False, [_attempt("failed", error="boom")]),
    })
    s1 = _seed_sighting(led, "paper", "claim-one")
    s2 = _seed_sighting(led, "paper", "claim-two")
    # Sighting on another surface must not be recovered for paper.
    _seed_sighting(led, "x", "other-surface")

    calls = []
    merge_calls = []
    results = {"git": _ok_result("git")}
    main(
        ["--ledger", str(tmp_path), "--generation", str(GEN),
         "--window", WINDOW, "--date-complete",
         "--surfaces", "paper,git"],
        acquire_fn=_recording_acquire(calls, results),
        merge_fn=_recording_merge(merge_calls),
    )
    assert calls == ["git"]
    assert len(merge_calls) == 1
    passed_ids = {s["id"] for s in merge_calls[0]}
    assert s1["id"] in passed_ids
    assert s2["id"] in passed_ids
    assert len([s for s in merge_calls[0] if s["surface"] == "paper"]) == 2
    out = capsys.readouterr().out
    assert "reused" in out
    assert "sightings=2" in out


def test_g4_last_attempt_failed_is_reacquired_despite_earlier_success(tmp_path):
    """Only the last attempt decides; an earlier complete does not skip."""
    led = Ledger(tmp_path)
    _seed_partial(led, {
        "paper": _surface_entry(
            ["old-q"], 5, False,
            [_attempt("complete", attempt=1, accepted=1),
             _attempt("failed", attempt=2, error="later fail")],
        ),
    })
    _seed_sighting(led, "paper", "prior-claim")

    calls = []
    merge_calls = []
    results = {"paper": _ok_result("paper", queries=["new-q"], hits=1)}
    main(
        ["--ledger", str(tmp_path), "--generation", str(GEN),
         "--window", WINDOW, "--date-complete",
         "--surfaces", "paper"],
        acquire_fn=_recording_acquire(calls, results),
        merge_fn=_recording_merge(merge_calls),
    )
    assert calls == ["paper"]
    folded = _folded_window(led)
    paper = folded["surfaces"]["paper"]
    assert paper["queries"] == ["new-q"]
    assert "reused" not in paper


def test_g5_restart_reacquires_completed_surface(tmp_path):
    led = Ledger(tmp_path)
    _seed_partial(led, {
        "paper": _surface_entry(
            ["old"], 9, False, [_attempt("complete", accepted=1)]),
        "git": _surface_entry(
            [], 0, False, [_attempt("failed", error="x")]),
    })
    _seed_sighting(led, "paper", "prior")

    calls = []
    merge_calls = []
    results = {
        "paper": _ok_result("paper", queries=["restarted"], hits=1),
        "git": _ok_result("git"),
    }
    main(
        ["--ledger", str(tmp_path), "--generation", str(GEN),
         "--window", WINDOW, "--date-complete",
         "--surfaces", "paper,git", "--restart"],
        acquire_fn=_recording_acquire(calls, results),
        merge_fn=_recording_merge(merge_calls),
    )
    assert calls == ["paper", "git"]
    folded = _folded_window(led)
    assert "reused" not in folded["surfaces"]["paper"]
    assert folded["surfaces"]["paper"]["queries"] == ["restarted"]


def test_g6_reused_flag_in_new_window_record(tmp_path, capsys):
    led = Ledger(tmp_path)
    _seed_partial(led, {
        "x": _surface_entry(
            ["x-query"], 4, True, [_attempt("complete", accepted=1)]),
        "git": _surface_entry(
            [], 0, False, [_attempt("failed", error="nope")]),
    })
    _seed_sighting(led, "x", "from-x")

    calls = []
    merge_calls = []
    results = {"git": _ok_result("git")}
    main(
        ["--ledger", str(tmp_path), "--generation", str(GEN),
         "--window", WINDOW, "--date-complete",
         "--surfaces", "x,git"],
        acquire_fn=_recording_acquire(calls, results),
        merge_fn=_recording_merge(merge_calls),
    )
    folded = _folded_window(led)
    assert folded["surfaces"]["x"]["reused"] is True
    assert "reused" not in folded["surfaces"]["git"]
    out = capsys.readouterr().out
    assert "[x] reused sightings=1" in out


def test_j6_merge_raise_closes_window_partial_and_propagates(tmp_path):
    led = Ledger(tmp_path)
    results = {"paper": _ok_result("paper")}

    def boom_merge(led_, generation, window, sightings):
        raise RuntimeError("merge lost 76 decisions")

    raised = None
    try:
        main(
            ["--ledger", str(tmp_path), "--generation", str(GEN),
             "--window", WINDOW, "--date-complete",
             "--surfaces", "paper"],
            acquire_fn=_recording_acquire([], results),
            merge_fn=boom_merge,
        )
    except RuntimeError as exc:
        raised = exc
    else:
        raise AssertionError("merge exception must propagate")

    assert "merge lost 76 decisions" in str(raised)
    folded = _folded_window(led)
    assert folded["state"] == "partial"
    assert "RuntimeError" in folded["note"]
    assert "merge lost 76 decisions" in folded["note"]


def test_j7_successful_path_still_closes_window_complete(tmp_path):
    led = Ledger(tmp_path)
    results = {
        "git": _ok_result("git"),
        "x": _ok_result("x"),
        "paper": _ok_result("paper"),
    }
    main(
        ["--ledger", str(tmp_path), "--generation", str(GEN),
         "--window", WINDOW, "--date-complete",
         "--surfaces", "git,x,paper"],
        acquire_fn=_recording_acquire([], results),
        merge_fn=_recording_merge([]),
    )
    folded = _folded_window(led)
    assert folded["state"] == "complete"
