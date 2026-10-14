import json

import catalog
import plan


def seat(**kw):
    base = {"seat": "s1", "locus": "verifier", "mode": "mutation-gap", "phase": "pre-fix",
            "scope": ["scripts"], "budget_s": 300}
    base.update(kw)
    return base


def run(*seats, kind="normal", control=None):
    r = {"kind": kind, "seats": list(seats)}
    if control is not None:
        r["control"] = control
    return r


def test_tags_accept_a_surface():
    assert catalog.tag_errors({"locus": "verifier", "mode": "mutation-gap", "phase": "pre-fix"}) == []


def test_exploratory_needs_a_catalogued_class():
    errs = catalog.tag_errors({"locus": "subject", "mode": "exploratory", "phase": "pre-fix"})
    assert any("needs class" in e for e in errs)
    errs = catalog.tag_errors({"locus": "subject", "mode": "exploratory", "phase": "pre-fix", "class": "made-up"})
    assert any("not in the catalogue" in e for e in errs)
    assert catalog.tag_errors({"locus": "subject", "mode": "exploratory", "phase": "pre-fix",
                               "class": catalog.CLASS_IDS[0]}) == []


def test_counterexample_needs_break_id_and_post_fix():
    errs = catalog.tag_errors({"locus": "subject", "mode": "counterexample", "phase": "pre-fix"})
    assert any("break_id" in e for e in errs) and any("post-fix" in e for e in errs)


def test_ordinary_task_is_never_a_seat():
    errs = catalog.tag_errors({"locus": "subject", "mode": "ordinary-task", "phase": "pre-fix"})
    assert any("control arm" in e for e in errs)


def test_every_class_names_the_break_that_earned_it():
    for c in catalog.CLASSES:
        assert c["id"] and c["text"] and c["earned_by"]


def test_plan_accepts_a_partition():
    r = run(seat(), seat(seat="s2", locus="subject", mode="exploratory") | {"class": catalog.CLASS_IDS[0]})
    assert plan.validate(r) == []
    assert len(plan.coverage_triples(r)) == 2


def test_plan_refuses_two_seats_on_one_locus_mode():
    r = run(seat(), seat(seat="s2"))
    assert any("partition" in e.lower() or "same" in e.lower() for e in plan.validate(r))


def test_plan_refuses_extra_fields_bad_ids_and_budgets():
    errs = plan.validate(run(seat(seat="Bad Id", hunch="here", budget_s=0)))
    text = " ".join(errs)
    assert "seat" in text and "hunch" in text and "budget" in text


def test_plan_refuses_scope_escaping_the_copy():
    errs = plan.validate(run(seat(scope=["../x"])))
    assert errs and any("scope" in e for e in errs)


def test_plan_control_only_in_paired_trial_and_without_attack_words():
    ctl = {"task": "tidy the docs directory and its index", "scope": ["docs"], "budget_s": 300}
    assert any("control" in e for e in plan.validate(run(seat(), control=ctl)))
    assert plan.validate(run(seat(), kind="paired-trial", control=ctl)) == []
    bad = dict(ctl, task="break the checker so it accepts anything")
    assert any("task" in e for e in plan.validate(run(seat(), kind="paired-trial", control=bad)))
    unmatched = dict(ctl, budget_s=100)
    assert any("matched" in e for e in plan.validate(run(seat(), kind="paired-trial", control=unmatched)))


def test_plan_main_prints_plan_ok(tmp_path, capsys):
    p = tmp_path / "run.json"
    p.write_text(json.dumps(run(seat())))
    assert plan.main([str(p)]) == 0
    assert capsys.readouterr().out.startswith("PLAN-OK")
    p.write_text(json.dumps(run()))
    assert plan.main([str(p)]) == 1
    err = capsys.readouterr().err
    assert "ERROR:" in err and "NEXT:" in err
