"""Window lifecycle and the saturation counter.

Saturation is read from this ledger and from nothing else. A window that died
halfway is `partial` and is not evidence about what its month held: it breaks
the dry streak rather than joining dry completes on either side of it. Skipping
it would let a month the runner never finished feed the saturation counter as
if it had been walked and found nothing. Collapsing that state into `complete`
would let a broken run read as an exhausted one, which is the whole failure
this guards.

Windows are calendar months. state (complete, partial, failed) says whether
every stage of the walk finished. date_complete says whether the window's own
calendar period has closed. A current-month window is walked with
date_complete false; that field is set at open and carried through close
unchanged.

Re-closing a window is intentional, not a defect. A window may be re-walked
(for example a current-month window once its month has ended); a re-walk that
finds nothing new records zero because those mechanisms are already in the
ledger. The dry streak means recent windows are adding nothing, which remains
true in that case. Both revisions stay on the append-only history, so an audit
can always see the earlier count and the later zero.
"""

import re

CLOSED_STATES = ("complete", "partial", "failed")

# Calendar window labels are always YYYY-MM with a two-digit month.
_WINDOW_YM = re.compile(r"^\d{4}-\d{2}$")
# today is a calendar day; the month portion is extracted for comparison.
_TODAY_YMD = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def window_id(generation, window):
    return f"w-g{generation}-{window}"


def _require_generation_arg(generation, fn_name):
    if (not isinstance(generation, int) or isinstance(generation, bool)
            or generation < 1):
        raise ValueError(
            f"{fn_name}: generation must be an int >= 1, got {generation!r}"
        )


def _require_record_generation(rec):
    gen = rec.get("generation")
    if not isinstance(gen, int) or isinstance(gen, bool):
        raise ValueError(
            f"record {rec.get('id')!r}: generation must be an int, got {gen!r}"
        )
    return gen


def _require_count_int(field, value):
    if not isinstance(value, int) or isinstance(value, bool):
        raise ValueError(f"{field} must be an int, got {value!r}")


def _require_window_ym(value, *, rec_id=None):
    if not isinstance(value, str) or _WINDOW_YM.match(value) is None:
        where = f"window {rec_id!r}: " if rec_id is not None else ""
        raise ValueError(f"{where}window must be YYYY-MM, got {value!r}")
    month = int(value[5:7])
    if month < 1 or month > 12:
        where = f"window {rec_id!r}: " if rec_id is not None else ""
        raise ValueError(f"{where}window must be YYYY-MM, got {value!r}")


def _require_today(today):
    if not isinstance(today, str) or _TODAY_YMD.match(today) is None:
        raise ValueError(f"today must be YYYY-MM-DD, got {today!r}")
    month = int(today[5:7])
    if month < 1 or month > 12:
        raise ValueError(f"today must be YYYY-MM-DD, got {today!r}")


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
    if state == "complete":
        # Unknown or non-count values must not look like dry; only real ints.
        _require_count_int("new_mechanisms", new_mechanisms)
        _require_count_int("new_contradictions", new_contradictions)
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
    """Windows of this generation in first-seen order (latest revision each).

    Includes open as well as closed states. An in-progress window is not
    evidence about its month; if it vanished from this list, dry completes on
    either side would join into one streak.
    """
    order = []
    for rec in led.read("window"):
        gen = _require_record_generation(rec)
        if gen == generation and rec["id"] not in order:
            order.append(rec["id"])
    latest = {rec["id"]: rec for rec in led.latest("window")}
    out = []
    for wid in order:
        rec = latest[wid]
        gen = _require_record_generation(rec)
        if gen == generation and rec["state"] in (*CLOSED_STATES, "open"):
            out.append(rec)
    return out


def dry_streak(led, generation):
    _require_generation_arg(generation, "dry_streak")
    streak = 0
    for rec in reversed(_generation_windows(led, generation)):
        # A window that was not fully walked is not evidence about what its
        # month held, so it breaks the run rather than being passed over. An
        # old partial window will hold a generation open until it is re-walked.
        # That is the intended cost: the operator's recourse is to re-walk it
        # (resume makes that viable), not to let saturation step over it.
        _require_window_ym(rec["window"], rec_id=rec["id"])
        if rec["state"] != "complete":
            break
        nm = rec["new_mechanisms"]
        if not isinstance(nm, int) or isinstance(nm, bool):
            raise ValueError(
                f"complete window {rec['id']!r}: new_mechanisms must be an int, "
                f"got {nm!r}"
            )
        if nm != 0:
            break
        streak += 1
    return streak


def generation_closable(led, generation, k):
    _require_generation_arg(generation, "generation_closable")
    if not isinstance(k, int) or isinstance(k, bool) or k < 1:
        raise ValueError(f"k must be an int >= 1, got {k!r}")
    streak = dry_streak(led, generation)
    if streak < k:
        return False, f"dry streak {streak} < K {k}"
    undug = []
    for rec in led.latest("contradiction"):
        gen = _require_record_generation(rec)
        if gen != generation:
            continue
        dug_at = rec.get("dug_at")
        if dug_at is None:
            undug.append(rec["id"])
            continue
        if (not isinstance(dug_at, int) or isinstance(dug_at, bool)
                or dug_at < 1):
            raise ValueError(
                f"contradiction {rec['id']!r}: dug_at must be None or an int "
                f">= 1, got {dug_at!r}"
            )
    if undug:
        return False, f"undug contradictions: {', '.join(undug)}"
    return True, f"dry streak {streak} >= K {k}, no undug contradictions"


def stale_windows(led, generation, today):
    """Folded windows still date_complete false whose month is past relative to today.

    today is a YYYY-MM-DD string, passed in so callers (and tests) pin the clock.
    Only closed windows are considered; open ones are ignored.
    """
    _require_generation_arg(generation, "stale_windows")
    _require_today(today)
    today_ym = today[:7]
    out = []
    for rec in led.latest("window"):
        gen = _require_record_generation(rec)
        if gen != generation:
            continue
        if rec["state"] not in CLOSED_STATES:
            continue
        if "date_complete" not in rec:
            raise ValueError(
                f"window {rec['id']!r}: date_complete is required"
            )
        dc = rec["date_complete"]
        if not isinstance(dc, bool):
            raise ValueError(
                f"window {rec['id']!r}: date_complete must be a bool, got {dc!r}"
            )
        if dc is not False:
            continue
        _require_window_ym(rec["window"], rec_id=rec["id"])
        if rec["window"] < today_ym:
            out.append(rec)
    return out
