"""Resume-on-rewalk for run_window: skip complete surfaces, re-acquire the rest."""

from ledger import Ledger
from run_window import last_attempt_complete, main
from window import close_window, open_window, window_id


WINDOW = "2026-07"
GEN = 1


def _attempt(state, attempt=1, accepted=0, rejected=0, error=None, hits=None):
    entry = {
        "attempt": attempt,
        "state": state,
        "error": error,
        "accepted": accepted,
        "rejected": rejected,
    }
    if hits is not None:
        entry["hits"] = hits
    return entry


def _surface_entry(queries, hits, capped, attempts, reused=None,
                   empty_corroborated=None):
    entry = {
        "queries": queries,
        "hits": hits,
        "capped": capped,
        "attempts": attempts,
    }
    if reused is not None:
        entry["reused"] = reused
    if empty_corroborated is not None:
        entry["empty_corroborated"] = empty_corroborated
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


def _sequence_acquire(calls, sequences_by_surface):
    """Return an acquire_fn that serves the next result per surface in order."""
    indices = {surface: 0 for surface in sequences_by_surface}

    def acquire_fn(led, generation, window, surface, instructions):
        calls.append(surface)
        seq = sequences_by_surface.get(surface)
        if seq is None:
            raise AssertionError(f"unexpected acquire for surface {surface!r}")
        i = indices[surface]
        if i >= len(seq):
            raise AssertionError(
                f"surface {surface!r} called more times than sequence length "
                f"({len(seq)})"
            )
        indices[surface] = i + 1
        return dict(seq[i])

    return acquire_fn


def _empty_result(surface, queries=None, hits=0):
    """Complete attempt that observed nothing: zero hits, no rows."""
    return {
        "state": "complete",
        "accepted": [],
        "rejected": [],
        "hits": hits,
        "queries": queries if queries is not None else [f"q-{surface}"],
        "capped": False,
        "error": None,
    }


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


def test_e1_zero_hit_attempt_does_not_return_early(tmp_path):
    """Empty observation must not short-circuit; next attempt can complete."""
    led = Ledger(tmp_path)
    calls = []
    sequences = {
        "x": [
            _empty_result("x", queries=["broad"], hits=0),
            _ok_result("x", queries=["narrow"], hits=5),
        ],
    }
    main(
        ["--ledger", str(tmp_path), "--generation", str(GEN),
         "--window", WINDOW, "--date-complete",
         "--surfaces", "x", "--attempts", "3"],
        acquire_fn=_sequence_acquire(calls, sequences),
        merge_fn=_recording_merge([]),
    )
    assert calls == ["x", "x"]
    folded = _folded_window(led)
    assert folded["surfaces"]["x"]["hits"] == 5
    assert folded["surfaces"]["x"]["queries"] == ["narrow"]


def test_e2_all_attempts_empty_is_complete_and_corroborated(tmp_path):
    led = Ledger(tmp_path)
    calls = []
    sequences = {
        "x": [
            _empty_result("x", queries=["q1"], hits=0),
            _empty_result("x", queries=["q2"], hits=0),
            _empty_result("x", queries=["q3"], hits=0),
        ],
    }
    main(
        ["--ledger", str(tmp_path), "--generation", str(GEN),
         "--window", WINDOW, "--date-complete",
         "--surfaces", "x", "--attempts", "3"],
        acquire_fn=_sequence_acquire(calls, sequences),
        merge_fn=_recording_merge([]),
    )
    assert calls == ["x", "x", "x"]
    folded = _folded_window(led)
    assert folded["state"] == "complete"
    x = folded["surfaces"]["x"]
    assert x["empty_corroborated"] is True
    assert x["queries"] == ["q3"]
    assert x["hits"] == 0


def test_e3_one_failed_attempt_blocks_corroboration(tmp_path):
    led = Ledger(tmp_path)
    calls = []
    sequences = {
        "x": [
            _empty_result("x", queries=["q1"], hits=0),
            _fail_result(),
            _empty_result("x", queries=["q3"], hits=0),
        ],
    }
    rc = main(
        ["--ledger", str(tmp_path), "--generation", str(GEN),
         "--window", WINDOW, "--date-complete",
         "--surfaces", "x", "--attempts", "3"],
        acquire_fn=_sequence_acquire(calls, sequences),
        merge_fn=_recording_merge([]),
    )
    assert calls == ["x", "x", "x"]
    folded = _folded_window(led)
    assert folded["state"] == "partial"
    assert "x" in folded["note"]
    assert "empty_corroborated" not in folded["surfaces"]["x"]
    assert rc == 1


def test_e4_single_attempt_cannot_corroborate(tmp_path):
    led = Ledger(tmp_path)
    calls = []
    sequences = {
        "x": [_empty_result("x", queries=["only"], hits=0)],
    }
    rc = main(
        ["--ledger", str(tmp_path), "--generation", str(GEN),
         "--window", WINDOW, "--date-complete",
         "--surfaces", "x", "--attempts", "1"],
        acquire_fn=_sequence_acquire(calls, sequences),
        merge_fn=_recording_merge([]),
    )
    assert calls == ["x"]
    folded = _folded_window(led)
    assert folded["state"] == "partial"
    assert "x" in folded["note"]
    assert "empty_corroborated" not in folded["surfaces"]["x"]
    assert rc == 1


def test_e5_zero_hits_with_rows_returns_immediately(tmp_path):
    """Rows are substance; zero hits alone must not re-run and duplicate."""
    row = {
        "id": "sighting-e5",
        "generation": GEN,
        "window": WINDOW,
        "surface": "x",
        "claim": "survives",
    }
    with_row = {
        "state": "complete",
        "accepted": [row],
        "rejected": [],
        "hits": 0,
        "queries": ["q-with-row"],
        "capped": False,
        "error": None,
    }
    led = Ledger(tmp_path)
    calls = []
    merge_calls = []
    sequences = {"x": [with_row]}
    main(
        ["--ledger", str(tmp_path), "--generation", str(GEN),
         "--window", WINDOW, "--date-complete",
         "--surfaces", "x", "--attempts", "3"],
        acquire_fn=_sequence_acquire(calls, sequences),
        merge_fn=_recording_merge(merge_calls),
    )
    assert calls == ["x"]
    assert len(merge_calls) == 1
    assert merge_calls[0][0]["id"] == "sighting-e5"
    folded = _folded_window(led)
    assert folded["state"] == "complete"
    assert folded["surfaces"]["x"]["hits"] == 0
    assert "empty_corroborated" not in folded["surfaces"]["x"]


def test_e6_hits_true_is_not_a_positive_count(tmp_path):
    """bool is a subclass of int; True must not count as a positive hit count."""
    led = Ledger(tmp_path)
    calls = []
    sequences = {
        "x": [
            _empty_result("x", queries=["bool-trap"], hits=True),
            _ok_result("x", queries=["real"], hits=2),
        ],
    }
    main(
        ["--ledger", str(tmp_path), "--generation", str(GEN),
         "--window", WINDOW, "--date-complete",
         "--surfaces", "x", "--attempts", "3"],
        acquire_fn=_sequence_acquire(calls, sequences),
        merge_fn=_recording_merge([]),
    )
    assert calls == ["x", "x"]
    folded = _folded_window(led)
    assert folded["surfaces"]["x"]["hits"] == 2
    assert folded["surfaces"]["x"]["queries"] == ["real"]


def test_e7_attempt_log_records_hits(tmp_path):
    led = Ledger(tmp_path)
    calls = []
    sequences = {
        "x": [
            _empty_result("x", queries=["a"], hits=0),
            _ok_result("x", queries=["b"], hits=7),
        ],
    }
    main(
        ["--ledger", str(tmp_path), "--generation", str(GEN),
         "--window", WINDOW, "--date-complete",
         "--surfaces", "x", "--attempts", "3"],
        acquire_fn=_sequence_acquire(calls, sequences),
        merge_fn=_recording_merge([]),
    )
    attempts = _folded_window(led)["surfaces"]["x"]["attempts"]
    assert len(attempts) == 2
    assert attempts[0]["hits"] == 0
    assert attempts[1]["hits"] == 7
    for entry in attempts:
        assert set(entry) >= {
            "attempt", "state", "error", "accepted", "rejected", "hits",
        }


def test_e8_corroborated_flag_in_window_record(tmp_path):
    led = Ledger(tmp_path)
    calls = []
    sequences = {
        "x": [
            _empty_result("x", queries=["e1"], hits=0),
            _empty_result("x", queries=["e2"], hits=0),
        ],
        "git": [_ok_result("git", queries=["git-q"], hits=3)],
    }
    main(
        ["--ledger", str(tmp_path), "--generation", str(GEN),
         "--window", WINDOW, "--date-complete",
         "--surfaces", "x,git", "--attempts", "2"],
        acquire_fn=_sequence_acquire(calls, sequences),
        merge_fn=_recording_merge([]),
    )
    folded = _folded_window(led)
    assert folded["state"] == "complete"
    assert folded["surfaces"]["x"]["empty_corroborated"] is True
    assert "empty_corroborated" not in folded["surfaces"]["git"]


def test_e9_uncorroborated_empty_is_not_reused_on_rewalk(tmp_path):
    """A partial surface whose last log says complete-empty must re-acquire.

    Demotion to failed leaves attempt log state as complete; re-walk must not
    treat that as reusable without empty_corroborated.
    """
    led = Ledger(tmp_path)
    _seed_partial(led, {
        "x": _surface_entry(
            ["broad"], 0, False,
            [_attempt("complete", accepted=0, rejected=0, hits=0)],
        ),
    })
    calls = []
    sequences = {
        "x": [
            _empty_result("x", queries=["q1"], hits=0),
            _empty_result("x", queries=["q2"], hits=0),
        ],
    }
    main(
        ["--ledger", str(tmp_path), "--generation", str(GEN),
         "--window", WINDOW, "--date-complete",
         "--surfaces", "x", "--attempts", "2"],
        acquire_fn=_sequence_acquire(calls, sequences),
        merge_fn=_recording_merge([]),
    )
    assert calls == ["x", "x"], f"expected re-acquire, got {calls}"
    folded = _folded_window(led)
    assert "reused" not in folded["surfaces"]["x"]


def test_e10_corroborated_empty_is_reused_on_rewalk(tmp_path):
    """Corroborated empty may be reused; must not re-acquire."""
    led = Ledger(tmp_path)
    _seed_partial(led, {
        "x": _surface_entry(
            ["q1", "q2"], 0, False,
            [_attempt("complete", attempt=1, accepted=0, rejected=0, hits=0),
             _attempt("complete", attempt=2, accepted=0, rejected=0, hits=0)],
            empty_corroborated=True,
        ),
    })
    calls = []
    sequences = {
        "x": [_ok_result("x")],
    }
    main(
        ["--ledger", str(tmp_path), "--generation", str(GEN),
         "--window", WINDOW, "--date-complete",
         "--surfaces", "x", "--attempts", "2"],
        acquire_fn=_sequence_acquire(calls, sequences),
        merge_fn=_recording_merge([]),
    )
    assert calls == [], f"expected reuse, got acquires {calls}"
    folded = _folded_window(led)
    assert folded["surfaces"]["x"].get("reused") is True


def test_e11_legacy_attempt_without_hits_is_reacquired(tmp_path):
    """Pre-6598e1c attempt entries lack hits; treat as not reusable empty."""
    led = Ledger(tmp_path)
    _seed_partial(led, {
        "x": _surface_entry(
            ["legacy-q"], 0, False,
            # No hits key at all (hits=None omits the field).
            [_attempt("complete", accepted=0, rejected=0)],
        ),
    })
    calls = []
    sequences = {
        "x": [
            _empty_result("x", queries=["a"], hits=0),
            _empty_result("x", queries=["b"], hits=0),
        ],
    }
    main(
        ["--ledger", str(tmp_path), "--generation", str(GEN),
         "--window", WINDOW, "--date-complete",
         "--surfaces", "x", "--attempts", "2"],
        acquire_fn=_sequence_acquire(calls, sequences),
        merge_fn=_recording_merge([]),
    )
    assert calls == ["x", "x"], f"expected re-acquire, got {calls}"
    folded = _folded_window(led)
    assert "reused" not in folded["surfaces"]["x"]


def test_e12_complete_attempt_with_rows_is_still_reused(tmp_path):
    """hits=0 with accepted rows is not an empty observation; reuse stands."""
    led = Ledger(tmp_path)
    _seed_partial(led, {
        "x": _surface_entry(
            ["q-with-rows"], 0, False,
            [_attempt("complete", accepted=3, rejected=0, hits=0)],
        ),
    })
    _seed_sighting(led, "x", "row-claim")
    calls = []
    sequences = {
        "x": [_ok_result("x")],
    }
    main(
        ["--ledger", str(tmp_path), "--generation", str(GEN),
         "--window", WINDOW, "--date-complete",
         "--surfaces", "x", "--attempts", "2"],
        acquire_fn=_sequence_acquire(calls, sequences),
        merge_fn=_recording_merge([]),
    )
    assert calls == [], f"expected reuse, got acquires {calls}"
    folded = _folded_window(led)
    assert folded["surfaces"]["x"].get("reused") is True


def test_e13_prior_sightings_block_corroboration(tmp_path):
    """Ledger sightings for this gen/window/surface block empty corroboration."""
    led = Ledger(tmp_path)
    _seed_sighting(led, "x", "already-found")
    calls = []
    sequences = {
        "x": [
            _empty_result("x", queries=["q1"], hits=0),
            _empty_result("x", queries=["q2"], hits=0),
            _empty_result("x", queries=["q3"], hits=0),
        ],
    }
    rc = main(
        ["--ledger", str(tmp_path), "--generation", str(GEN),
         "--window", WINDOW, "--date-complete",
         "--surfaces", "x", "--attempts", "3"],
        acquire_fn=_sequence_acquire(calls, sequences),
        merge_fn=_recording_merge([]),
    )
    assert calls == ["x", "x", "x"]
    folded = _folded_window(led)
    assert folded["state"] == "partial"
    assert "empty_corroborated" not in folded["surfaces"]["x"]
    assert rc == 1


def test_e14_prior_positive_hits_block_corroboration(tmp_path):
    """Prior surface hits>0 blocks corroboration even with no sightings left."""
    led = Ledger(tmp_path)
    _seed_partial(led, {
        "x": _surface_entry(
            ["old-q"] * 21, 157, False,
            [_attempt("failed", attempt=1, error="timeout", hits=0),
             _attempt("failed", attempt=2, error="timeout", hits=0),
             _attempt("failed", attempt=3, error="timeout", hits=0)],
        ),
    })
    calls = []
    sequences = {
        "x": [
            _empty_result("x", queries=["a"], hits=0),
            _empty_result("x", queries=["b"], hits=0),
            _empty_result("x", queries=["c"], hits=0),
        ],
    }
    rc = main(
        ["--ledger", str(tmp_path), "--generation", str(GEN),
         "--window", WINDOW, "--date-complete",
         "--surfaces", "x", "--attempts", "3"],
        acquire_fn=_sequence_acquire(calls, sequences),
        merge_fn=_recording_merge([]),
    )
    assert calls == ["x", "x", "x"]
    folded = _folded_window(led)
    assert folded["state"] == "partial"
    assert "empty_corroborated" not in folded["surfaces"]["x"]
    assert rc == 1


def test_e15_no_contradiction_still_corroborates(tmp_path):
    """Clean ledger + all-empty attempts still completes as corroborated empty."""
    led = Ledger(tmp_path)
    calls = []
    sequences = {
        "x": [
            _empty_result("x", queries=["q1"], hits=0),
            _empty_result("x", queries=["q2"], hits=0),
        ],
    }
    main(
        ["--ledger", str(tmp_path), "--generation", str(GEN),
         "--window", WINDOW, "--date-complete",
         "--surfaces", "x", "--attempts", "2"],
        acquire_fn=_sequence_acquire(calls, sequences),
        merge_fn=_recording_merge([]),
    )
    assert calls == ["x", "x"]
    folded = _folded_window(led)
    assert folded["state"] == "complete"
    assert folded["surfaces"]["x"]["empty_corroborated"] is True


def test_e16_raise_during_acquire_closes_window_partial(tmp_path):
    """A raise mid-surface-loop must close partial with records so far, re-raise."""
    led = Ledger(tmp_path)
    calls = []

    def acquire_fn(led_, generation, window, surface, instructions):
        calls.append(surface)
        if surface == "x":
            raise RuntimeError("boom")
        return _ok_result(surface)

    raised = None
    try:
        main(
            ["--ledger", str(tmp_path), "--generation", str(GEN),
             "--window", WINDOW, "--date-complete",
             "--surfaces", "git,x,paper"],
            acquire_fn=acquire_fn,
            merge_fn=_recording_merge([]),
        )
    except RuntimeError as exc:
        raised = exc
    else:
        raise AssertionError("acquire exception must propagate")

    assert "boom" in str(raised)
    folded = _folded_window(led)
    assert folded["state"] == "partial"
    assert "RuntimeError" in folded["note"]
    assert "boom" in folded["note"]
    assert "git" in folded["surfaces"]
    assert "reused" not in folded["surfaces"]["git"]
    assert folded["surfaces"]["git"]["queries"] == ["q-git"]


# --- Adversarial residuals (E20-E25) ---------------------------------------


def test_e20_attempt_with_list_counts_is_not_reused(tmp_path):
    """accepted/rejected as lists is malformed; surface must re-acquire."""
    led = Ledger(tmp_path)
    _seed_partial(led, {
        "x": _surface_entry(
            ["broad"], 0, False,
            [{"attempt": 1, "state": "complete", "hits": 0,
              "accepted": [], "rejected": [], "error": None}],
        ),
    })
    calls = []
    sequences = {
        "x": [
            _empty_result("x", queries=["q1"], hits=0),
            _empty_result("x", queries=["q2"], hits=0),
        ],
    }
    main(
        ["--ledger", str(tmp_path), "--generation", str(GEN),
         "--window", WINDOW, "--date-complete",
         "--surfaces", "x", "--attempts", "2"],
        acquire_fn=_sequence_acquire(calls, sequences),
        merge_fn=_recording_merge([]),
    )
    assert calls == ["x", "x"], f"expected re-acquire, got {calls}"
    folded = _folded_window(led)
    assert "reused" not in folded["surfaces"]["x"]


def test_e21_attempt_with_none_counts_is_not_reused(tmp_path):
    """accepted None is malformed; surface must re-acquire."""
    led = Ledger(tmp_path)
    _seed_partial(led, {
        "x": _surface_entry(
            ["broad"], 0, False,
            [{"attempt": 1, "state": "complete", "hits": 0,
              "accepted": None, "rejected": 0, "error": None}],
        ),
    })
    calls = []
    sequences = {
        "x": [
            _empty_result("x", queries=["q1"], hits=0),
            _empty_result("x", queries=["q2"], hits=0),
        ],
    }
    main(
        ["--ledger", str(tmp_path), "--generation", str(GEN),
         "--window", WINDOW, "--date-complete",
         "--surfaces", "x", "--attempts", "2"],
        acquire_fn=_sequence_acquire(calls, sequences),
        merge_fn=_recording_merge([]),
    )
    assert calls == ["x", "x"], f"expected re-acquire, got {calls}"
    folded = _folded_window(led)
    assert "reused" not in folded["surfaces"]["x"]


def test_e22_float_prior_hits_block_corroboration(tmp_path):
    """Prior hits as float 157.0 must still block empty corroboration."""
    led = Ledger(tmp_path)
    _seed_partial(led, {
        "x": _surface_entry(
            ["old-q"] * 21, 157.0, False,
            [_attempt("failed", attempt=1, error="timeout", hits=0),
             _attempt("failed", attempt=2, error="timeout", hits=0),
             _attempt("failed", attempt=3, error="timeout", hits=0)],
        ),
    })
    calls = []
    sequences = {
        "x": [
            _empty_result("x", queries=["a"], hits=0),
            _empty_result("x", queries=["b"], hits=0),
            _empty_result("x", queries=["c"], hits=0),
        ],
    }
    rc = main(
        ["--ledger", str(tmp_path), "--generation", str(GEN),
         "--window", WINDOW, "--date-complete",
         "--surfaces", "x", "--attempts", "3"],
        acquire_fn=_sequence_acquire(calls, sequences),
        merge_fn=_recording_merge([]),
    )
    assert calls == ["x", "x", "x"]
    folded = _folded_window(led)
    assert folded["state"] == "partial"
    assert "empty_corroborated" not in folded["surfaces"]["x"]
    assert rc == 1


def test_e23_string_prior_hits_block_corroboration(tmp_path):
    """Prior hits as string '157' must still block empty corroboration."""
    led = Ledger(tmp_path)
    _seed_partial(led, {
        "x": _surface_entry(
            ["old-q"] * 21, "157", False,
            [_attempt("failed", attempt=1, error="timeout", hits=0),
             _attempt("failed", attempt=2, error="timeout", hits=0),
             _attempt("failed", attempt=3, error="timeout", hits=0)],
        ),
    })
    calls = []
    sequences = {
        "x": [
            _empty_result("x", queries=["a"], hits=0),
            _empty_result("x", queries=["b"], hits=0),
            _empty_result("x", queries=["c"], hits=0),
        ],
    }
    rc = main(
        ["--ledger", str(tmp_path), "--generation", str(GEN),
         "--window", WINDOW, "--date-complete",
         "--surfaces", "x", "--attempts", "3"],
        acquire_fn=_sequence_acquire(calls, sequences),
        merge_fn=_recording_merge([]),
    )
    assert calls == ["x", "x", "x"]
    folded = _folded_window(led)
    assert folded["state"] == "partial"
    assert "empty_corroborated" not in folded["surfaces"]["x"]
    assert rc == 1


def test_e24_zero_and_junk_prior_hits_do_not_block(tmp_path):
    """Prior hits of 0, 'none', None, True do not block corroboration."""
    for i, junk_hits in enumerate((0, "none", None, True)):
        case_root = tmp_path / f"case-{i}"
        case_root.mkdir()
        led = Ledger(case_root)
        _seed_partial(led, {
            "x": _surface_entry(
                ["prior-q"], junk_hits, False,
                [_attempt("failed", attempt=1, error="timeout", hits=0)],
            ),
        })
        calls = []
        sequences = {
            "x": [
                _empty_result("x", queries=["q1"], hits=0),
                _empty_result("x", queries=["q2"], hits=0),
            ],
        }
        main(
            ["--ledger", str(case_root), "--generation", str(GEN),
             "--window", WINDOW, "--date-complete",
             "--surfaces", "x", "--attempts", "2"],
            acquire_fn=_sequence_acquire(calls, sequences),
            merge_fn=_recording_merge([]),
        )
        assert calls == ["x", "x"], f"hits={junk_hits!r}: got {calls}"
        folded = next(
            r for r in led.latest("window") if r["id"] == window_id(GEN, WINDOW)
        )
        assert folded["state"] == "complete", f"hits={junk_hits!r}"
        assert folded["surfaces"]["x"]["empty_corroborated"] is True, (
            f"hits={junk_hits!r}"
        )


def test_e25_corroborated_empty_with_sightings_is_reacquired(tmp_path, capsys):
    """Corroborated empty must not reuse when ledger holds sightings."""
    led = Ledger(tmp_path)
    _seed_partial(led, {
        "x": _surface_entry(
            ["q1", "q2"], 0, False,
            [_attempt("complete", attempt=1, accepted=0, rejected=0, hits=0),
             _attempt("complete", attempt=2, accepted=0, rejected=0, hits=0)],
            empty_corroborated=True,
        ),
    })
    _seed_sighting(led, "x", "contradicts-empty")
    calls = []
    sequences = {
        "x": [
            _empty_result("x", queries=["fresh-a"], hits=0),
            _empty_result("x", queries=["fresh-b"], hits=0),
        ],
    }
    rc = main(
        ["--ledger", str(tmp_path), "--generation", str(GEN),
         "--window", WINDOW, "--date-complete",
         "--surfaces", "x", "--attempts", "2"],
        acquire_fn=_sequence_acquire(calls, sequences),
        merge_fn=_recording_merge([]),
    )
    assert calls == ["x", "x"], f"expected re-acquire, got {calls}"
    folded = _folded_window(led)
    assert "reused" not in folded["surfaces"]["x"]
    # Prior sightings still contradict emptiness on the fresh walk.
    assert folded["state"] == "partial"
    assert "empty_corroborated" not in folded["surfaces"]["x"]
    out = capsys.readouterr().out
    assert "reused" not in out or "contradict" in out.lower() or "sighting" in out
    # Decision must be visible: a reason line, not a silent re-acquire.
    assert any(
        "x" in line and ("contradict" in line.lower()
                         or "sighting" in line.lower()
                         or "re-acquire" in line.lower()
                         or "reacquire" in line.lower())
        for line in out.splitlines()
    ), out
    assert rc == 1


def test_r11_attempt_log_records_resumes(tmp_path):
    led = Ledger(tmp_path)
    calls = []

    def acquire_fn(led_, generation, window, surface, instructions):
        calls.append(surface)
        return {
            "state": "complete",
            "accepted": [],
            "rejected": [],
            "hits": 5,
            "queries": [f"q-{surface}"],
            "capped": False,
            "error": None,
            "resumes": 1,
        }

    main(
        ["--ledger", str(tmp_path), "--generation", str(GEN),
         "--window", WINDOW, "--date-complete",
         "--surfaces", "x", "--attempts", "1"],
        acquire_fn=acquire_fn,
        merge_fn=_recording_merge([]),
    )
    attempts = _folded_window(led)["surfaces"]["x"]["attempts"]
    assert len(attempts) == 1
    assert attempts[0]["resumes"] == 1
    assert set(attempts[0]) >= {
        "attempt", "state", "error", "accepted", "rejected", "hits", "resumes",
    }


def test_r12_legacy_attempt_without_resumes_still_reuses(tmp_path, capsys):
    # Pre-resume attempt entries lack resumes; reuse behaviour must not change.
    led = Ledger(tmp_path)
    legacy_attempt = {
        "attempt": 1,
        "state": "complete",
        "error": None,
        "accepted": 2,
        "rejected": 0,
        "hits": 4,
    }
    assert "resumes" not in legacy_attempt
    entry = _surface_entry(["old-q"], 4, False, [legacy_attempt])
    assert last_attempt_complete(entry) is True

    _seed_partial(led, {"x": entry})
    _seed_sighting(led, "x", "already-there")
    calls = []
    results = {"x": _ok_result("x", queries=["should-not-run"], hits=9)}
    main(
        ["--ledger", str(tmp_path), "--generation", str(GEN),
         "--window", WINDOW, "--date-complete",
         "--surfaces", "x", "--attempts", "1"],
        acquire_fn=_recording_acquire(calls, results),
        merge_fn=_recording_merge([]),
    )
    assert calls == []
    folded = _folded_window(led)
    assert folded["surfaces"]["x"].get("reused") is True
    assert "resumes" not in folded["surfaces"]["x"]["attempts"][0]


# --- E28-E30: date_complete change voids surface reuse (C1) --------------

def _complete_surface(name="x"):
    return _surface_entry(
        [f"q-{name}"], 3, False,
        [_attempt("complete", accepted=1, rejected=0, hits=3)],
    )


def _seed_closed(led, surfaces, date_complete, state="complete"):
    """Write an open then closed window with the given date_complete."""
    open_window(led, GEN, WINDOW, date_complete)
    if state == "complete":
        close_window(led, GEN, WINDOW, "complete", surfaces, 0, 0)
    else:
        close_window(
            led, GEN, WINDOW, state, surfaces, None, None,
            note="seed closed for date_complete re-walk tests",
        )


def test_e28_date_complete_change_forces_reacquire(tmp_path, capsys):
    """False -> True date_complete voids reuse; every surface is acquired."""
    led = Ledger(tmp_path)
    surfaces = {
        "git": _complete_surface("git"),
        "x": _complete_surface("x"),
        "paper": _complete_surface("paper"),
    }
    _seed_closed(led, surfaces, date_complete=False, state="complete")
    for surface in surfaces:
        _seed_sighting(led, surface, f"prior-{surface}")

    calls = []
    results = {
        "git": _ok_result("git"),
        "x": _ok_result("x"),
        "paper": _ok_result("paper"),
    }
    main(
        ["--ledger", str(tmp_path), "--generation", str(GEN),
         "--window", WINDOW, "--date-complete",
         "--surfaces", "git,x,paper", "--attempts", "1"],
        acquire_fn=_recording_acquire(calls, results),
        merge_fn=_recording_merge([]),
    )
    assert calls == ["git", "x", "paper"], f"expected full re-acquire, got {calls}"
    folded = _folded_window(led)
    for surface in ("git", "x", "paper"):
        assert "reused" not in folded["surfaces"][surface]
    out = capsys.readouterr().out
    assert "date_complete" in out
    assert "re-acquire" in out.lower() or "reacquire" in out.lower()


def test_e29_same_date_complete_still_reuses(tmp_path, capsys):
    """Same date_complete as the prior record still reuses complete surfaces."""
    led = Ledger(tmp_path)
    surfaces = {
        "git": _complete_surface("git"),
        "x": _complete_surface("x"),
        "paper": _complete_surface("paper"),
    }
    _seed_closed(led, surfaces, date_complete=False, state="complete")
    for surface in surfaces:
        _seed_sighting(led, surface, f"prior-{surface}")

    calls = []
    results = {
        "git": _ok_result("git"),
        "x": _ok_result("x"),
        "paper": _ok_result("paper"),
    }
    main(
        ["--ledger", str(tmp_path), "--generation", str(GEN),
         "--window", WINDOW,
         "--surfaces", "git,x,paper", "--attempts", "1"],
        acquire_fn=_recording_acquire(calls, results),
        merge_fn=_recording_merge([]),
    )
    assert calls == [], f"expected reuse, got acquires {calls}"
    folded = _folded_window(led)
    for surface in ("git", "x", "paper"):
        assert folded["surfaces"][surface].get("reused") is True
    out = capsys.readouterr().out
    assert "reused" in out


def test_e30_date_complete_true_to_false_also_forces_reacquire(tmp_path, capsys):
    """True -> False also voids reuse; any period change, not one direction."""
    led = Ledger(tmp_path)
    surfaces = {
        "git": _complete_surface("git"),
        "x": _complete_surface("x"),
        "paper": _complete_surface("paper"),
    }
    _seed_closed(led, surfaces, date_complete=True, state="complete")
    for surface in surfaces:
        _seed_sighting(led, surface, f"prior-{surface}")

    calls = []
    results = {
        "git": _ok_result("git"),
        "x": _ok_result("x"),
        "paper": _ok_result("paper"),
    }
    main(
        ["--ledger", str(tmp_path), "--generation", str(GEN),
         "--window", WINDOW,
         "--surfaces", "git,x,paper", "--attempts", "1"],
        acquire_fn=_recording_acquire(calls, results),
        merge_fn=_recording_merge([]),
    )
    assert calls == ["git", "x", "paper"], f"expected full re-acquire, got {calls}"
    folded = _folded_window(led)
    for surface in ("git", "x", "paper"):
        assert "reused" not in folded["surfaces"][surface]
    out = capsys.readouterr().out
    assert "date_complete" in out
