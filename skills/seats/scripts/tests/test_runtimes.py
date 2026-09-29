"""The runtime table, and what happens to it when a plan is cancelled."""

import collections
import dataclasses

import catalog
import dispatch
import pytest
import runtimes


def test_catalogue_runtimes_are_the_tables_rows():
    assert catalog.RUNTIMES == runtimes.NAMES
    assert set(runtimes.NAMES) == set(runtimes.REGISTRY)


def test_every_row_resolves_to_a_launcher():
    """A named launcher is only as good as the import it stands for."""
    for name in runtimes.NAMES:
        assert callable(runtimes.launcher_for(name))


def test_resumable_is_derived_not_listed():
    import rounds
    assert runtimes.resumable_names() == {"grok", "opus", "codex"}
    assert rounds.RESUMABLE == runtimes.resumable_names()


def test_compact_env_only_where_a_row_names_a_variable():
    assert runtimes.compact_env("grok", 35) == {
        "GROK_AUTO_COMPACT_THRESHOLD_PERCENT": "35"}
    assert runtimes.compact_env("opus", 35) is None
    assert runtimes.compact_env("grok", None) is None
    # An unknown runtime asks for no overlay rather than raising: this is the
    # resume path, and a bad runtime name is the dispatcher's to report.
    assert runtimes.compact_env("nobody", 35) is None


def test_only_one_row_reports_its_own_configuration():
    assert runtimes.inspects("grok")
    assert not any(runtimes.inspects(n) for n in runtimes.NAMES if n != "grok")
    assert callable(runtimes.sole_inspector())


def test_an_unchosen_runtime_is_refused_rather_than_guessed(monkeypatch):
    """There is no constant behind the variable, on purpose.

    A fallback is a decision nobody makes again: it was grok, the grok plan
    is being cancelled, and the first run after that would have gone to a
    dead plan without anyone choosing it. Unset must say so.
    """
    monkeypatch.delenv(runtimes.DEFAULT_ENV, raising=False)
    with pytest.raises(ValueError) as exc:
        runtimes.default()
    message = str(exc.value)
    assert runtimes.DEFAULT_ENV in message
    assert "--runtime" in message
    for name in runtimes.NAMES:
        assert name in message


def test_default_runtime_moves_with_the_environment(monkeypatch):
    monkeypatch.setenv(runtimes.DEFAULT_ENV, "codex")
    assert runtimes.default() == "codex"
    assert dispatch.baseline_entry("brief").runtime == "codex"
    monkeypatch.setenv(runtimes.DEFAULT_ENV, "gemini")
    with pytest.raises(ValueError) as exc:
        runtimes.default()
    assert runtimes.DEFAULT_ENV in str(exc.value)


def test_unknown_runtime_names_the_seat_and_every_runtime():
    seat = catalog.Seat(id="s", group="breadth", runtime="gemini",
                        permission="read", tools=("read",), withhold=("x",))
    with pytest.raises(ValueError) as exc:
        dispatch.default_runner_for(seat)
    message = str(exc.value)
    assert message.startswith("seat s: ")
    for name in runtimes.NAMES:
        assert name in message


def _without(monkeypatch, dropped):
    table = {k: v for k, v in runtimes.REGISTRY.items() if k != dropped}
    monkeypatch.setattr(runtimes, "REGISTRY", table)
    return table


def test_a_cancelled_plan_leaves_nothing_dangling(monkeypatch):
    """Deleting the grok row is the shape of cancelling the grok plan.

    Nothing may raise a NameError or silently keep routing to it: the
    resumable set shrinks, no row reports its own configuration any more, a
    grok seat is refused by name, and the environment capture goes quiet
    rather than capturing a vendor that is gone.
    """
    monkeypatch.delenv(runtimes.DEFAULT_ENV, raising=False)
    _without(monkeypatch, "grok")
    assert runtimes.resumable_names() == {"opus", "codex"}
    assert runtimes.sole_inspector() is None
    assert not runtimes.compact_env("grok", 35)

    seat = catalog.Seat(id="enumerate", group="breadth", runtime="grok",
                        permission="read", tools=("read",), withhold=("x",))
    with pytest.raises(ValueError):
        dispatch.default_runner_for(seat)

    briefs = [(seat, "b", "/w/one")]
    assert dispatch.inspect_roots(briefs) == []
    assert dispatch.capture_environments([]) is None

    # And the default refuses, naming the variable that moves it, rather
    # than handing a caller a runtime the table no longer has.
    with pytest.raises(ValueError) as exc:
        runtimes.default()
    assert runtimes.DEFAULT_ENV in str(exc.value)
    monkeypatch.setenv(runtimes.DEFAULT_ENV, "grok")
    with pytest.raises(ValueError) as exc:
        runtimes.default()
    assert "not a runtime" in str(exc.value)
    monkeypatch.setenv(runtimes.DEFAULT_ENV, "codex")
    assert runtimes.default() == "codex"
    assert dispatch.baseline_entry("brief").runtime == "codex"


def test_capture_refuses_when_no_single_row_can_answer(monkeypatch):
    two = dict(runtimes.REGISTRY)
    two["opus"] = dataclasses.replace(
        two["opus"], inspector="grok:inspect_environment")
    monkeypatch.setattr(runtimes, "REGISTRY", two)
    assert runtimes.sole_inspector() is None
    with pytest.raises(ValueError):
        dispatch.capture_environments(["/w/one"])


# --- roles: a seat names what it needs, not who bills it -------------------


def _seat(seat_id, runtime, tools=("read",), permission="read"):
    return catalog.Seat(id=seat_id, group="breadth", runtime=runtime,
                        permission=permission, tools=tools, withhold=("x",))


def test_the_shipped_catalogue_names_no_vendor():
    seats = catalog.load(catalog.DEFAULT_PATH)
    roles = collections.Counter(s.runtime for s in seats)
    assert roles["default"] == 15
    assert roles["contrast"] == 1
    assert roles["chatgpt"] == 1          # the product is the seat's point
    assert not (set(roles) & set(runtimes.NAMES) - {"chatgpt"})


def test_default_and_contrast_follow_the_environment(monkeypatch):
    monkeypatch.delenv(runtimes.CONTRAST_ENV, raising=False)
    monkeypatch.setenv(runtimes.DEFAULT_ENV, "codex")
    assert runtimes.resolve("default", ("read", "grep")) == "codex"
    contrast = runtimes.resolve("contrast", ("read", "grep", "list"))
    assert runtimes.get(contrast).vendor != runtimes.get("codex").vendor

    monkeypatch.setenv(runtimes.DEFAULT_ENV, "opus")
    assert runtimes.resolve("default", ("read",)) == "opus"
    contrast = runtimes.resolve("contrast", ("read",))
    assert runtimes.get(contrast).vendor != "anthropic"


def test_contrast_never_lands_on_the_defaults_own_vendor(monkeypatch):
    """chatgpt and codex are one vendor. A web-only contrast seat beside a
    codex default must not be handed the same company's other product."""
    monkeypatch.delenv(runtimes.CONTRAST_ENV, raising=False)
    monkeypatch.setenv(runtimes.DEFAULT_ENV, "codex")
    assert runtimes.resolve("contrast", ("web",)) != "chatgpt"


def test_the_contrast_runtime_can_be_named_outright(monkeypatch):
    monkeypatch.setenv(runtimes.DEFAULT_ENV, "codex")
    monkeypatch.setenv(runtimes.CONTRAST_ENV, "opus")
    assert runtimes.resolve("contrast", ("read",)) == "opus"
    # Same vendor as the default is refused: the seat exists to be off-vendor.
    monkeypatch.setenv(runtimes.CONTRAST_ENV, "chatgpt")
    with pytest.raises(ValueError) as exc:
        runtimes.resolve("contrast", ("web",))
    assert "same vendor" in str(exc.value)
    # A runtime that cannot grant the seat's tools is refused by name.
    monkeypatch.setenv(runtimes.DEFAULT_ENV, "grok")
    monkeypatch.setenv(runtimes.CONTRAST_ENV, "chatgpt")
    with pytest.raises(ValueError) as exc:
        runtimes.resolve("contrast", ("read", "grep"))
    assert runtimes.CONTRAST_ENV in str(exc.value)


def test_resolve_roles_records_the_runtime_that_will_run(monkeypatch):
    monkeypatch.delenv(runtimes.CONTRAST_ENV, raising=False)
    monkeypatch.setenv(runtimes.DEFAULT_ENV, "codex")
    seats = [_seat("a", "default"), _seat("b", "contrast"),
             _seat("c", "chatgpt", tools=("web",))]
    out, resolved = dispatch.resolve_roles(seats)
    assert [s.runtime for s in out] == ["codex", "opus", "chatgpt"]
    assert resolved == [("a", "default", "codex"), ("b", "contrast", "opus")]
    # A seat that already names a runtime is left alone and not reported.
    assert "c" not in [row[0] for row in resolved]


def test_a_role_that_cannot_be_honoured_names_the_seat(monkeypatch):
    monkeypatch.delenv(runtimes.CONTRAST_ENV, raising=False)
    monkeypatch.setenv(runtimes.DEFAULT_ENV, "chatgpt")
    with pytest.raises(ValueError) as exc:
        dispatch.resolve_roles([_seat("implement", "default",
                                      tools=("read", "edit", "shell"),
                                      permission="write")])
    assert str(exc.value).startswith("seat implement: ")


def test_the_table_does_not_drift_from_what_a_launcher_enforces():
    """The tools and permissions on a row exist to choose a runtime; the
    launcher is still what enforces them. These are the two that differ from
    the permissive default, and they are read off the launcher itself."""
    import chatgpt
    assert runtimes.get("chatgpt").tools == chatgpt.ALLOWED_TOOLS
    assert runtimes.get("chatgpt").permissions == ("read",)
    with pytest.raises(ValueError):
        chatgpt.run_chatgpt_worker("p", {"type": "object"}, "l",
                                   tools=("web",), permission="write")


def test_contrast_after_the_grok_row_is_deleted(monkeypatch):
    monkeypatch.delenv(runtimes.CONTRAST_ENV, raising=False)
    _without(monkeypatch, "grok")
    monkeypatch.setenv(runtimes.DEFAULT_ENV, "codex")
    assert runtimes.resolve("contrast", ("read", "grep", "list")) == "opus"
    monkeypatch.setenv(runtimes.DEFAULT_ENV, "opus")
    assert runtimes.resolve("contrast", ("read",)) == "codex"
    # Two vendors left, so a web-only contrast beside a codex default has
    # nowhere off-vendor to go once chatgpt is ruled out by vendor.
    monkeypatch.setenv(runtimes.DEFAULT_ENV, "codex")
    assert runtimes.resolve("contrast", ("web",)) == "opus"


def test_the_table_declares_the_model_every_launcher_pins(monkeypatch):
    """The row that says which runtime a seat gets says what it runs at.

    The pin used to be a constant in each launcher, two hops from the table
    a reader consults to choose, so "which model will this panel run on"
    could not be answered from one place. The launcher still enforces it;
    it no longer also decides it.
    """
    import codex
    import grok
    import opus

    assert (grok.MODEL, grok.EFFORT) == (
        runtimes.get("grok").model, runtimes.get("grok").effort)
    assert opus.MODEL == runtimes.get("opus").model
    assert (codex.MODEL, codex.EFFORT) == (
        runtimes.get("codex").model, runtimes.get("codex").effort)
    # The standing choice, spelled out so a silent move is a failing test.
    # codex-ops' client owns it (d-ah-20260930-041326).
    assert (runtimes.get("codex").model, runtimes.get("codex").effort) == (
        "gpt-6.1-sol", "medium")
    # chatgpt pins nothing: the app's picker decides and resolved_model
    # records what answered. An empty model is that fact, not an omission.
    assert runtimes.get("chatgpt").model == ""


def test_a_row_on_its_way_out_is_reachable_only_by_name(monkeypatch):
    """The grok plan is being cancelled, so no role reaches for it.

    The point is what happens the day it stops answering: nothing, because
    nothing was choosing it without being told to. It still runs when a
    caller names it ── --runtime, --substitute-runtime, a seat's own entry
    ── which is what keeps the plan usable while it lives.
    """
    monkeypatch.delenv(runtimes.CONTRAST_ENV, raising=False)
    monkeypatch.setenv(runtimes.DEFAULT_ENV, "codex")
    assert not runtimes.get("grok").auto_select
    # xai is first in table order and off-vendor from codex; the only reason
    # contrast passes it by is auto_select.
    assert runtimes.contrast(("read", "grep", "list"), "read") == "opus"
    # Named outright, it still answers.
    monkeypatch.setenv(runtimes.CONTRAST_ENV, "grok")
    assert runtimes.contrast(("read", "grep", "list"), "read") == "grok"
    monkeypatch.delenv(runtimes.CONTRAST_ENV)
    assert runtimes.resolve("grok", ("read",), "read") == "grok"
    assert runtimes.default() == "codex"
    monkeypatch.setenv(runtimes.DEFAULT_ENV, "grok")
    assert runtimes.default() == "grok"


def test_every_other_row_is_still_auto_selectable():
    """auto_select is for a plan on its way out, not a general off switch.

    A table where several rows had quietly opted out would leave contrast
    with nothing and no obvious reason why.
    """
    off = [r.name for r in runtimes.REGISTRY.values() if not r.auto_select]
    assert off == ["grok"]
