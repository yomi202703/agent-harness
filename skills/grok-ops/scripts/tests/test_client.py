"""The grok client other skills link to. Pure: nothing here runs grok.

The live facts (envelope shape, tool binding, depth 0) are remeasure.py's;
these pin the decisions a reader could get wrong from the code alone, and the
two error shapes captured on 1.0.46 on 2026-10-05.
"""
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import client  # noqa: E402

SCHEMA = {"type": "object", "properties": {"answer": {"type": "string"}}, "required": ["answer"]}

# Captured 2026-10-05 on grok 1.0.46, exit 1 both, stdout then stderr.
USAGE_LIMIT_STDOUT = ('{"type":"error","message":"You’ve reached your free Grok Build usage limit for now. '
                      'Get SuperGrok for much higher limits, or try again later: https://grok.com/supergrok"}\n')
USAGE_LIMIT_STDERR = "Error: You’ve reached your free Grok Build usage limit for now.\n"
EFFORT_STDOUT = ('{"type":"error","message":"--effort/--reasoning-effort: unknown effort level \'none\'; '
                 'use one of: xhigh, high, medium, low"}\n')


def envelope(**over):
    base = {"text": 'Done. {"answer": "ok"}', "stopReason": "end_turn", "sessionId": "sid-1",
            "num_turns": 2, "usage": {"input_tokens": 10, "output_tokens": 3}, "total_cost_usd": 0.001,
            "structuredOutput": None, "structuredOutputError": None}
    base.update(over)
    return json.dumps(base) + "\n"


# ---- pins and argv -------------------------------------------------------------

def test_pins_are_one_pair_and_the_effort_is_on_the_menu():
    assert (client.MODEL, client.EFFORT) == ("grok-4.7", "high")
    assert client.EFFORT in client.EFFORTS
    assert "none" not in client.EFFORTS and "max" not in client.EFFORTS


def test_argv_carries_every_pin_and_no_permission_mode():
    argv = client.single_argv("do it", cwd=".", tools=("read_file", "grep"), schema=SCHEMA,
                              deny=("Bash(rm *)", "Write"), resume="sid", max_turns=3)
    assert argv[:3] == ["grok", "-p", "do it" + client.CONTRACT + json.dumps(SCHEMA) + "\n"]
    assert argv[argv.index("-m") + 1] == "grok-4.7"
    assert argv[argv.index("--effort") + 1] == "high"
    assert argv[argv.index("--output-format") + 1] == "json"
    assert argv[argv.index("--tools") + 1] == "read_file,grep"
    assert argv.count("--disallowed-tools") == 1 and argv[argv.index("--disallowed-tools") + 1] == "Agent"
    assert argv[argv.index("--deny") + 1] == "Bash(rm *)" and argv.count("--deny") == 2
    assert argv[argv.index("--resume") + 1] == "sid"
    assert argv[argv.index("--max-turns") + 1] == "3"
    assert os.path.isabs(argv[argv.index("--cwd") + 1])
    assert "--permission-mode" not in argv and "--json-schema" not in argv


def test_the_contract_route_is_the_default_and_the_flag_needs_the_callers_word():
    # No --tools is not tool-free: the worker then has every default tool.
    for kw in ({}, {"tools": ("read_file",)}):
        argv = client.single_argv("x", schema=SCHEMA, **kw)
        assert "--json-schema" not in argv and "OUTPUT CONTRACT" in argv[2]
    free = client.single_argv("x", schema=SCHEMA, tool_free=True)
    assert json.loads(free[free.index("--json-schema") + 1]) == SCHEMA and "OUTPUT CONTRACT" not in free[2]
    plain = client.single_argv("x")
    assert "--json-schema" not in plain and "OUTPUT CONTRACT" not in plain[2]
    assert client.route_for(False, SCHEMA) == "contract" and client.route_for(True, SCHEMA) == "schema"
    assert client.route_for(True, None) == "text"


def test_no_builder_takes_model_or_effort():
    import inspect
    for fn in (client.single_argv, client.run_single):
        params = inspect.signature(fn).parameters
        assert "model" not in params and "effort" not in params


def test_an_unknown_tool_token_is_refused_before_the_run():
    with pytest.raises(client.GrokOpsError) as exc:
        client.single_argv("x", tools=("read_file", "run_terminal_command"))
    assert exc.value.kind == "tools" and "display name" in str(exc.value)
    with pytest.raises(client.GrokOpsError):
        client.single_argv("x", tools=("bash",))
    assert "--tools" not in client.single_argv("x", tools=())


def test_deny_rules_are_checked_against_the_grammar_and_the_known_prefixes():
    assert client.check_deny(("Bash(git push *)", "Edit")) == ("Bash(git push *)", "Edit")
    for bad in ("Wrrite", "run_terminal_cmd", "Agent", "Bash(", "NotebookEdit", "NotebookEdit(x)"):
        with pytest.raises(client.GrokOpsError) as exc:
            client.check_deny((bad,))
        assert exc.value.kind == "deny"


def test_schema_needs_a_required_list():
    for bad in ({"type": "object"}, {"type": "object", "required": []}, {"type": "array", "required": ["a"]}):
        with pytest.raises(client.GrokOpsError) as exc:
            client.single_argv("x", schema=bad)
        assert exc.value.kind == "schema"


# ---- the error shapes measured on 1.0.46 ------------------------------------------

def test_usage_limit_is_named_from_the_captured_output():
    with pytest.raises(client.GrokOpsError) as exc:
        client.outcome(1, USAGE_LIMIT_STDOUT, USAGE_LIMIT_STDERR)
    assert exc.value.kind == "usage-limit"
    assert exc.value.report().splitlines()[-1].startswith("NEXT: ")
    assert "Do not retry" in exc.value.next


def test_a_local_argument_refusal_is_an_argument_error():
    with pytest.raises(client.GrokOpsError) as exc:
        client.outcome(1, EFFORT_STDOUT, "Error: ...\n")
    assert exc.value.kind == "argument" and "xhigh, high, medium, low" in exc.value.message


def test_every_kind_has_a_next_and_every_next_is_a_move():
    assert set(client.NEXT) >= {"version", "binary", "argument", "tools", "deny", "schema", "auth",
                                "usage-limit", "timeout", "exit", "protocol", "structured-output", "payload"}
    assert all(len(v) > 30 for v in client.NEXT.values())


# ---- reading the envelope -----------------------------------------------------------

def test_the_contract_route_reads_the_last_object_in_text():
    text = 'first {"answer": "pending"} then the real one {"answer": "ok", "n": 1}'
    run = client.outcome(0, envelope(text=text), "", schema=SCHEMA, route="contract")
    assert run.payload == {"answer": "ok", "n": 1}
    assert (run.session_id, run.num_turns, run.cost_usd) == ("sid-1", 2, 0.001)


def test_the_schema_route_reads_structured_output_and_falls_back_to_text():
    run = client.outcome(0, envelope(structuredOutput={"answer": "yes"}), "", schema=SCHEMA, route="schema")
    assert run.payload == {"answer": "yes"}
    run = client.outcome(0, envelope(structuredOutput=None, text='{"answer": "late"}'), "",
                         schema=SCHEMA, route="schema")
    assert run.payload == {"answer": "late"}


def test_structured_output_error_is_the_clis_word_and_wins_over_text():
    with pytest.raises(client.GrokOpsError) as exc:
        client.outcome(0, envelope(structuredOutputError="cancelled", text='{"answer": "placeholder"}'), "",
                       schema=SCHEMA, route="contract")
    assert exc.value.kind == "structured-output"


def test_a_missing_required_key_or_a_null_one_is_not_an_answer():
    for text in ('{"other": 1}', '{"answer": null}', "no json here"):
        with pytest.raises(client.GrokOpsError) as exc:
            client.outcome(0, envelope(text=text), "", schema=SCHEMA, route="contract")
        assert exc.value.kind == "payload"


def test_no_object_on_stdout_is_protocol_on_exit_0_and_exit_otherwise():
    with pytest.raises(client.GrokOpsError) as exc:
        client.outcome(0, "plain words\n", "")
    assert exc.value.kind == "protocol"
    with pytest.raises(client.GrokOpsError) as exc:
        client.outcome(2, "", "Error: something\n")
    assert exc.value.kind == "exit"


def test_text_route_returns_the_text():
    assert client.outcome(0, envelope(text="hello"), "").payload == "hello"


# ---- version gate -------------------------------------------------------------------

def fake_grok(tmp_path, out, code=0):
    path = tmp_path / "grok"
    path.write_text(f"#!/bin/sh\necho '{out}'\nexit {code}\n", encoding="utf-8")
    path.chmod(0o755)
    return str(path)


def test_check_version_wants_the_tested_build(tmp_path, monkeypatch):
    monkeypatch.setenv("GROK_OPS_STATE", str(tmp_path / "state"))
    client._VERSIONS.clear()
    assert client.check_version(fake_grok(tmp_path, f"grok {client.TESTED_VERSION} (abc) [stable]")) \
        == client.TESTED_VERSION
    client._VERSIONS.clear()
    with pytest.raises(client.GrokOpsError) as exc:
        client.check_version(fake_grok(tmp_path, "grok 1.0.99 (abc) [stable]"))
    assert exc.value.kind == "version"
    client.admit("1.0.99", {"when": "test"})
    client._VERSIONS.clear()
    assert client.check_version(fake_grok(tmp_path, "grok 1.0.99 (abc) [stable]")) == "1.0.99"


def test_run_single_closes_stdin_runs_in_an_absolute_cwd_and_checks_the_version(tmp_path, monkeypatch):
    monkeypatch.setattr(client, "check_version", lambda bin="grok", **_: client.TESTED_VERSION)
    seen = {}

    def runner(argv, *, cwd, env, timeout):
        seen.update(argv=argv, cwd=cwd, timeout=timeout)
        return 0, envelope(), ""

    run = client.run_single("x", cwd=".", schema=SCHEMA, tools=("read_file",), runner=runner, timeout=5)
    assert run.payload == {"answer": "ok"}
    assert os.path.isabs(seen["cwd"]) and seen["timeout"] == 5
    assert seen["argv"][seen["argv"].index("--cwd") + 1] == seen["cwd"]
