"""Window lifecycle and the saturation counter.

Saturation is read from this ledger and from nothing else. A window that died
halfway is `partial` and carries no information: it neither counts toward the
dry streak nor resets it. Collapsing that third state into `complete` would let
a broken run read as an exhausted one, which is the whole failure this guards.

Windows are calendar months. state (complete, partial, failed) says whether
every stage of the walk finished. date_complete says whether the window's own
calendar period has closed. A current-month window is walked with
date_complete false; that field is set at open and carried through close
unchanged.
"""

CLOSED_STATES = ("complete", "partial", "failed")


def window_id(generation, window):
    return f"w-g{generation}-{window}"


def open_window(led, generation, window, date_complete):
    return led.append("window", {
        "generation": generation,
        "window": window,
        "state": "open",
        "date_complete": date_complete,
        "surfaces": {},
        "new_mechanisms": None,
        "new_contradictions": None,
        "note": "",
    }, record_id=window_id(generation, window))


def close_window(led, generation, window, state, surfaces, new_mechanisms,
                 new_contradictions, note=""):
    if state not in CLOSED_STATES:
        raise ValueError(f"window state must be one of {CLOSED_STATES}, got {state!r}")
    wid = window_id(generation, window)
    existing = next((r for r in led.latest("window") if r["id"] == wid), None)
    date_complete = existing["date_complete"] if existing is not None else None
    return led.append("window", {
        "generation": generation,
        "window": window,
        "state": state,
        "date_complete": date_complete,
        "surfaces": surfaces,
        "new_mechanisms": new_mechanisms,
        "new_contradictions": new_contradictions,
        "note": note,
    }, record_id=wid, require_existing=True)


def _generation_windows(led, generation):
    """Closed windows of this generation, in the order the walk closed them."""
    order = []
    for rec in led.read("window"):
        if rec["generation"] == generation and rec["id"] not in order:
            order.append(rec["id"])
    latest = {rec["id"]: rec for rec in led.latest("window")}
    return [latest[wid] for wid in order
            if latest[wid]["generation"] == generation
            and latest[wid]["state"] in CLOSED_STATES]


def dry_streak(led, generation):
    streak = 0
    for rec in reversed(_generation_windows(led, generation)):
        if rec["state"] != "complete":
            continue
        if rec["new_mechanisms"]:
            break
        streak += 1
    return streak


def generation_closable(led, generation, k):
    streak = dry_streak(led, generation)
    if streak < k:
        return False, f"dry streak {streak} < K {k}"
    undug = [rec["id"] for rec in led.latest("contradiction")
             if rec.get("generation") == generation and rec.get("dug_at") is None]
    if undug:
        return False, f"undug contradictions: {', '.join(undug)}"
    return True, f"dry streak {streak} >= K {k}, no undug contradictions"


def stale_windows(led, generation, today):
    """Folded windows still date_complete false whose month is past relative to today.

    today is a YYYY-MM-DD string, passed in so callers (and tests) pin the clock.
    """
    today_ym = today[:7]
    out = []
    for rec in led.latest("window"):
        if rec.get("generation") != generation:
            continue
        if rec.get("date_complete") is not False:
            continue
        if rec["window"] < today_ym:
            out.append(rec)
    return out
