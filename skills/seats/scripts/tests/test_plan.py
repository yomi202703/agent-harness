import pytest

import catalog
import plan

SEATS = catalog.load(catalog.DEFAULT_PATH)


def test_picks_resolve_to_seats_in_order():
    got = plan.validate(["enumerate", "citation"], SEATS, is_git_repo=True)
    assert [s.id for s in got] == ["enumerate", "citation"]


def test_unknown_pick_is_rejected_by_name():
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(["enumerate", "nosuchseat"], SEATS, is_git_repo=True)
    assert "nosuchseat" in str(exc.value)


def test_inspection_seats_cap_at_twelve():
    picks = ["enumerate"] * 13
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(picks, SEATS, is_git_repo=True)
    assert "12" in str(exc.value)


def test_duplicate_readonly_seat_is_rejected():
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(["enumerate", "enumerate"], SEATS, is_git_repo=True)
    assert "enumerate" in str(exc.value)
    assert "readonly" in str(exc.value)


def test_duplicate_write_seat_is_allowed_as_a_bake_off():
    got = plan.validate(["implement"] * 3, SEATS, is_git_repo=True)
    assert [s.id for s in got] == ["implement"] * 3


def test_write_seats_cap_at_three():
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(["implement"] * 4, SEATS, is_git_repo=True)
    assert "3" in str(exc.value)


def test_write_and_inspect_budgets_are_counted_separately():
    picks = ["enumerate", "citation", "attacker", "reach", "assumption",
             "external", "primary", "coldread", "backward", "analogy",
             "execute", "repro"] + ["implement"] * 3
    got = plan.validate(picks, SEATS, is_git_repo=True)
    assert len(got) == 15


def test_write_seat_outside_a_git_repo_is_rejected():
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(["implement"], SEATS, is_git_repo=False)
    assert "git" in str(exc.value)


def test_readonly_run_outside_a_git_repo_is_fine():
    got = plan.validate(["enumerate"], SEATS, is_git_repo=False)
    assert [s.id for s in got] == ["enumerate"]


def test_more_than_one_refuter_needs_the_odd_panel_size():
    got = plan.validate(["refuter"] * 3, SEATS, is_git_repo=True)
    assert len(got) == 3
    with pytest.raises(plan.PlanError) as exc:
        plan.validate(["refuter"] * 2, SEATS, is_git_repo=True)
    assert "1 か 3" in str(exc.value)


def test_empty_pick_list_is_rejected():
    with pytest.raises(plan.PlanError) as exc:
        plan.validate([], SEATS, is_git_repo=True)
    assert "空" in str(exc.value)
