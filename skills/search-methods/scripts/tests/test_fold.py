import pytest

from fold import FOLDED_STATUS, fold_mechanisms, live_mechanisms
from ledger import Ledger


def _mech(led, what, sightings, verdicts=None, **extra):
    fields = {
        "what": what,
        "prevents": f"missing {what}",
        "applies_to": {"surface": "paper"},
        "sightings": list(sightings),
        "status": "candidate",
        "verdicts": list(verdicts or []),
        "split_reason": None,
        "generation": 1,
        "window": "2026-06",
    }
    fields.update(extra)
    return led.append("mechanism", fields)


def _panel(same, ok=True):
    return lambda subject, lenses=None, **kw: [
        {"lens": lens, "ok": ok, "same": same, "grounds": "g"}
        for lens in ("attest", "refute", "primacy", "scope")
    ]


def test_a_unanimous_panel_folds_and_the_survivor_keeps_its_id(tmp_path):
    led = Ledger(tmp_path)
    keep = _mech(led, "bisect the window", ["s-000001"])
    absorb = _mech(led, "split an over-budget window", ["s-000002"])

    survivor, absorbed = fold_mechanisms(
        led, keep["id"], absorb["id"], panel_runner=_panel(True))

    assert survivor["id"] == keep["id"]
    assert survivor["rev"] == keep["rev"] + 1
    assert survivor["sightings"] == ["s-000001", "s-000002"]
    assert survivor["absorbed"] == [absorb["id"]]
    assert survivor["fold_grounds"][-1] == {
        "absorbed": absorb["id"], "why": "unanimous"}
    assert absorbed["status"] == FOLDED_STATUS
    assert absorbed["superseded_by"] == keep["id"]


def test_b_one_dissent_refuses_and_writes_nothing(tmp_path):
    led = Ledger(tmp_path)
    keep = _mech(led, "bisect the window", ["s-000001"])
    absorb = _mech(led, "cap the result set", ["s-000002"])
    before = len(led.read("mechanism"))

    with pytest.raises(ValueError, match="panel refused"):
        fold_mechanisms(led, keep["id"], absorb["id"],
                        panel_runner=_panel(False))

    assert len(led.read("mechanism")) == before
    assert {m["id"] for m in live_mechanisms(led)} == {keep["id"], absorb["id"]}


def test_c_a_member_that_failed_to_return_is_a_dissent(tmp_path):
    led = Ledger(tmp_path)
    keep = _mech(led, "bisect the window", ["s-000001"])
    absorb = _mech(led, "split the window", ["s-000002"])

    with pytest.raises(ValueError, match="panel refused"):
        fold_mechanisms(led, keep["id"], absorb["id"],
                        panel_runner=_panel(True, ok=False))


def test_d_the_absorbed_row_leaves_the_live_set_but_stays_readable(tmp_path):
    led = Ledger(tmp_path)
    keep = _mech(led, "bisect the window", ["s-000001"])
    absorb = _mech(led, "split the window", ["s-000002"])
    fold_mechanisms(led, keep["id"], absorb["id"], panel_runner=_panel(True))

    assert {m["id"] for m in live_mechanisms(led)} == {keep["id"]}
    assert {m["id"] for m in led.latest("mechanism")} == {
        keep["id"], absorb["id"]}


def test_e_verdicts_from_both_rows_and_the_panel_all_survive(tmp_path):
    led = Ledger(tmp_path)
    keep = _mech(led, "bisect", ["s-000001"], verdicts=[{"lens": "attest"}])
    absorb = _mech(led, "split", ["s-000002"], verdicts=[{"lens": "scope"}])

    survivor, _ = fold_mechanisms(led, keep["id"], absorb["id"],
                                  panel_runner=_panel(True))

    assert len(survivor["verdicts"]) == 1 + 1 + 4


def test_f_a_chain_of_folds_keeps_every_absorbed_id_reachable(tmp_path):
    led = Ledger(tmp_path)
    a = _mech(led, "bisect", ["s-000001"])
    b = _mech(led, "split", ["s-000002"])
    c = _mech(led, "halve", ["s-000003"])

    fold_mechanisms(led, b["id"], c["id"], panel_runner=_panel(True))
    survivor, _ = fold_mechanisms(led, a["id"], b["id"],
                                  panel_runner=_panel(True))

    assert survivor["absorbed"] == sorted([b["id"], c["id"]])
    assert survivor["sightings"] == ["s-000001", "s-000002", "s-000003"]


def test_g_folding_into_an_already_superseded_row_is_refused(tmp_path):
    led = Ledger(tmp_path)
    a = _mech(led, "bisect", ["s-000001"])
    b = _mech(led, "split", ["s-000002"])
    c = _mech(led, "halve", ["s-000003"])
    fold_mechanisms(led, a["id"], b["id"], panel_runner=_panel(True))

    with pytest.raises(ValueError, match="already superseded"):
        fold_mechanisms(led, b["id"], c["id"], panel_runner=_panel(True))


def test_h_self_fold_and_unknown_ids_are_refused(tmp_path):
    led = Ledger(tmp_path)
    a = _mech(led, "bisect", ["s-000001"])

    with pytest.raises(ValueError, match="into itself"):
        fold_mechanisms(led, a["id"], a["id"], panel_runner=_panel(True))
    with pytest.raises(ValueError, match="unknown absorb mechanism"):
        fold_mechanisms(led, a["id"], "m-999999", panel_runner=_panel(True))
    with pytest.raises(ValueError, match="unknown keep mechanism"):
        fold_mechanisms(led, "m-999999", a["id"], panel_runner=_panel(True))


def test_i_force_bypasses_the_panel_and_is_recorded_on_both_rows(tmp_path):
    led = Ledger(tmp_path)
    keep = _mech(led, "bisect", ["s-000001"])
    absorb = _mech(led, "cap the result set", ["s-000002"])

    def _never_called(*args, **kwargs):
        raise AssertionError("panel must not run when force_reason is given")

    survivor, absorbed = fold_mechanisms(
        led, keep["id"], absorb["id"], panel_runner=_never_called,
        force_reason="owner ruled these identical on 2026-07-30")

    assert survivor["fold_grounds"][-1]["why"].startswith("forced: owner ruled")
    assert absorbed["fold_why"].startswith("forced: owner ruled")
    assert survivor["verdicts"] == []


def test_j_an_empty_force_reason_is_refused(tmp_path):
    led = Ledger(tmp_path)
    keep = _mech(led, "bisect", ["s-000001"])
    absorb = _mech(led, "split", ["s-000002"])

    for bad in ("", "   ", 5):
        with pytest.raises(ValueError, match="force_reason"):
            fold_mechanisms(led, keep["id"], absorb["id"], force_reason=bad)


def test_k_an_empty_panel_does_not_fold(tmp_path):
    led = Ledger(tmp_path)
    keep = _mech(led, "bisect", ["s-000001"])
    absorb = _mech(led, "split", ["s-000002"])

    with pytest.raises(ValueError, match="no verdicts"):
        fold_mechanisms(led, keep["id"], absorb["id"],
                        panel_runner=lambda subject, lenses=None, **kw: [])
