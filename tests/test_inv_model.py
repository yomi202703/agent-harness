"""docs/specs/inv-model.md: an investigation's start takes the model and effort the owner names."""
import importlib.machinery
import importlib.util
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts"), str(ROOT / "harness/workers/scripts")]
import providers  # noqa: E402
from harness.agent_host import guards  # noqa: E402

TABLE = {"provider": "claude", "model": "claude-opus-5-5", "effort": "high"}


def held(*models):
    return {"ok": True, "version": "1", "models": [{"model": m, "efforts": e, "upgrade": None} for m, e in models]}


LISTS = {"claude": held(("claude-opus-5-5", ["low", "high"])),
         "codex": held(("gpt-6.3-astra", ["low", "high", "ultra"]))}


def load_main():
    loader = importlib.machinery.SourceFileLoader("main_script", str(ROOT / "scripts/main"))
    spec = importlib.util.spec_from_loader("main_script", loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def test_no_choice_named_is_the_tables_and_a_named_one_takes_its_providers_list():
    assert providers.investigate_start_choice(TABLE, None, None, LISTS) == TABLE
    assert providers.investigate_start_choice(TABLE, None, "low", LISTS) == dict(TABLE, effort="low")
    assert providers.investigate_start_choice(TABLE, "gpt-6.3-astra", None, LISTS) == \
        {"provider": "codex", "model": "gpt-6.3-astra", "effort": "high"}
    assert providers.investigate_start_choice(TABLE, "gpt-6.3-astra", "ultra", LISTS) == \
        {"provider": "codex", "model": "gpt-6.3-astra", "effort": "ultra"}


def test_a_model_no_list_offers_or_two_offer_and_an_effort_it_lacks_are_refused_naming_the_lists():
    with pytest.raises(providers.ChoiceRefused, match=r"no provider offers the model nothing.*claude: claude-opus-5-5"):
        providers.investigate_start_choice(TABLE, "nothing", None, LISTS)
    both = {"claude": held(("shared", ["high"])), "codex": held(("shared", ["high"]))}
    with pytest.raises(providers.ChoiceRefused, match=r"claude and codex both offer the model shared"):
        providers.investigate_start_choice(TABLE, "shared", None, both)
    with pytest.raises(providers.ChoiceRefused, match="offers gpt-6.3-astra at low, high, ultra"):
        providers.investigate_start_choice(TABLE, "gpt-6.3-astra", "max", LISTS)
    with pytest.raises(providers.ChoiceRefused):
        providers.investigate_start_choice(TABLE, None, "ultra", LISTS)


def test_a_spin_off_takes_its_parents_choice_and_a_parent_without_one_is_refused():
    parent = {"state": "running", **{"provider": "codex", "model": "gpt-6.3-astra", "effort": "ultra"}}
    assert providers.inherited_choice(parent, "alpha", LISTS) == \
        {"provider": "codex", "model": "gpt-6.3-astra", "effort": "ultra"}
    with pytest.raises(providers.ChoiceRefused, match="alpha holds no model"):
        providers.inherited_choice({"provider": "codex", "effort": "high"}, "alpha", LISTS)
    with pytest.raises(providers.ChoiceRefused, match="no provider, model, effort"):
        providers.inherited_choice({}, "alpha", LISTS)
    with pytest.raises(providers.ChoiceRefused, match="does not offer the model gpt-6.3-astra"):
        providers.inherited_choice(parent, "alpha", {"claude": LISTS["claude"], "codex": held()})


def test_main_passes_model_and_effort_once_and_reads_no_other_word():
    main = load_main()
    assert main.model_words(["topic", "--model", "gpt-6.3-astra", "split", "--effort=low"]) == \
        (["topic", "split"], {"--model": "gpt-6.3-astra", "--effort": "low"})
    assert main.model_words(["topic", "free", "words"]) == (["topic", "free", "words"], {})
    for words in (["t", "--model", "a", "--model", "b"], ["t", "--effort=a", "--effort", "b"],
                  ["t", "--model"], ["t", "--model="], ["t", "--model", "--effort", "high"]):
        with pytest.raises(main.Refused):
            main.model_words(words)


def test_main_inv_refuses_a_choice_before_it_records_an_idea_row(monkeypatch):
    main = load_main()
    calls = []
    monkeypatch.setattr(main.subprocess, "run", lambda *a, **k: calls.append(a))
    monkeypatch.setattr(main, "run", lambda *a, **k: calls.append(a))

    def refuse(found):
        raise main.Refused("not offered")
    monkeypatch.setattr(main, "check_model_choice", refuse)
    monkeypatch.setattr(main, "input_text", lambda: "summary: a topic\nAn understanding.\n")
    call = main.Call("inv", main.Args(["topic", "--model", "nothing"]), ROOT)
    with pytest.raises(main.Refused, match="not offered"):
        main.word_inv(call)
    assert calls == []


def test_an_investigations_codex_write_guard_blocks_when_it_fails_and_other_hooks_are_unchanged():
    plain = guards.codex_hooks("python3", ROOT)
    own = guards.codex_hooks("python3", ROOT, investigation="alpha", checkout="/main")
    for hook in guards.write_guards(own):
        assert hook["onFailure"] == "block" and hook["timeout"] == 30
    assert all("onFailure" not in hook for hook in guards.write_guards(plain))
    rest = lambda hooks: [h for g in hooks["PreToolUse"] for h in g["hooks"] if "spec-guard" not in h["command"]]  # noqa: E731
    assert rest(own) == rest(plain)
    assert [h["timeout"] for h in guards.write_guards(plain)] == [5]


@pytest.mark.parametrize("given,code", [(["--codex", "--investigation", "alpha", "--main", "/main"], 2),
                                         (["--codex"], 0), (["--investigation", "alpha", "--main", "/main"], 0)])
def test_the_spec_guard_blocks_on_input_it_cannot_read_only_for_a_codex_investigation(given, code):
    for text in ("", "not json", "[1]"):
        done = subprocess.run([sys.executable, str(ROOT / "harness/hooks/spec_guard.py"), *given], input=text,
                              capture_output=True, text=True, timeout=60)
        assert done.returncode == code, done.stderr
        assert bool(done.stderr) == (code == 2)
