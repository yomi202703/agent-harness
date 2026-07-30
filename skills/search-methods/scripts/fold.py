"""Fold two mechanism records that are already written.

`merge_sightings` only ever asks whether an incoming sighting matches one
existing mechanism. Nothing anywhere merges two rows that both exist, so an
over-split is permanent unless a human rewrites the ledger by hand. That is what
makes the chunked-snapshot defect in merge expensive rather than merely wrong:
two sightings inside one chunk can open two records for the same method, and
re-running merge cannot repair it because the sightings are already spent.

The asymmetry from `panel` holds here unchanged, and for the same reason. Keeping
two records apart costs reading; folding two that are not the same method destroys
the distinction and no later pass can see that it happened. So a fold needs the
panel to be unanimous, one dissent refuses, and a member that failed to return
counts as a dissent.

The ledger is append-only, so neither row is rewritten. The survivor gains a
revision carrying both sighting sets, both verdict lists and the id it absorbed;
the absorbed row gains a revision whose `status` is `superseded` and whose
`superseded_by` names the survivor. `Ledger.latest` still returns both, which is
correct: readers that must not see a folded-away mechanism filter on `status`
(`crosscheck_impl.py`, `synth.py`), and readers auditing what happened need the
row to still be there.

What this does NOT do: window records are not touched. `new_mechanisms` on a
closed window is what that window observed at the time, and `dry_streak` reads it
to decide saturation. A fold performed later does not retroactively lower a count
that was honestly recorded, so folding cannot be used to manufacture a dry streak.
Whether K should be recomputed after a repair pass is a separate question and is
not decided here.
"""

from panel import LENSES, convene, merge_allowed

FOLDED_STATUS = "superseded"


def _by_id(led):
    return {m["id"]: m for m in led.latest("mechanism")}


def _subject(keep, absorb):
    return (
        f"Are these the same method?\n\n"
        f"A: {keep['what']} (prevents: {keep.get('prevents')})\n"
        f"B: {absorb['what']} (prevents: {absorb.get('prevents')})"
    )


def fold_mechanisms(led, keep_id, absorb_id, panel_runner=None,
                    force_reason=None):
    """Fold absorb_id into keep_id. Return (survivor, absorbed) or raise.

    force_reason bypasses the panel and is written onto both revisions, so an
    override is recorded rather than silent. It is a string with content; an
    empty one is refused, because "forced with no reason given" reads in the
    ledger exactly like "the panel agreed".
    """
    if keep_id == absorb_id:
        raise ValueError(f"cannot fold a mechanism into itself: {keep_id}")

    known = _by_id(led)
    for name, mid in (("keep", keep_id), ("absorb", absorb_id)):
        if mid not in known:
            raise ValueError(f"unknown {name} mechanism: {mid}")

    keep, absorb = known[keep_id], known[absorb_id]
    for name, rec in (("keep", keep), ("absorb", absorb)):
        if rec.get("status") == FOLDED_STATUS:
            raise ValueError(
                f"{name} mechanism {rec['id']} is already superseded by "
                f"{rec.get('superseded_by')!r}; fold into the survivor instead"
            )

    if force_reason is not None:
        if not isinstance(force_reason, str) or not force_reason.strip():
            raise ValueError("force_reason must be a non-empty string")
        verdicts, why = [], f"forced: {force_reason.strip()}"
    else:
        panel_runner = panel_runner or convene
        verdicts = panel_runner(_subject(keep, absorb), LENSES)
        allowed, why = merge_allowed(verdicts)
        if not allowed:
            raise ValueError(f"panel refused the fold of {absorb_id} into "
                             f"{keep_id}: {why}")

    survivor = dict(keep)
    survivor["sightings"] = sorted(
        set(keep.get("sightings", [])) | set(absorb.get("sightings", []))
    )
    survivor["verdicts"] = (
        list(keep.get("verdicts", []))
        + list(absorb.get("verdicts", []))
        + list(verdicts)
    )
    # Anything the absorbed row had already absorbed comes with it, so a chain
    # of folds leaves every id reachable from the survivor rather than only the
    # last hop.
    survivor["absorbed"] = sorted(
        set(keep.get("absorbed", []))
        | set(absorb.get("absorbed", []))
        | {absorb_id}
    )
    survivor["fold_grounds"] = (
        list(keep.get("fold_grounds", [])) + [{"absorbed": absorb_id, "why": why}]
    )

    absorbed = dict(absorb)
    absorbed["status"] = FOLDED_STATUS
    absorbed["superseded_by"] = keep_id
    absorbed["fold_why"] = why

    out_keep = led.append("mechanism", survivor, record_id=keep_id,
                          require_existing=True)
    out_absorb = led.append("mechanism", absorbed, record_id=absorb_id,
                            require_existing=True)
    return out_keep, out_absorb


def live_mechanisms(led):
    """Every mechanism that has not been folded away.

    Readers that want the current method set want this, not `latest`. Two
    modules already filter on `status` by hand; this is the same filter with one
    name, so a third reader cannot forget which sentinel to test for.
    """
    return [m for m in led.latest("mechanism")
            if m.get("status") != FOLDED_STATUS]
