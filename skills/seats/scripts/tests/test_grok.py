import json

import pytest

import grok

VALID_SCHEMA = {
    "type": "object",
    "properties": {"a": {"type": "string"}},
    "required": ["a"],
}


def test_command_carries_no_permission_mode():
    cmd = grok.build_command("do it", VALID_SCHEMA)
    assert "--permission-mode" not in cmd
    cmd_tools = grok.build_command("do it", VALID_SCHEMA, tools=["shell", "read"])
    assert "--permission-mode" not in cmd_tools
    joined = " ".join(str(part) for part in cmd + cmd_tools).lower()
    assert "permission-mode" not in joined
    assert "permission_mode" not in joined


def test_command_pins_model_and_effort():
    cmd = grok.build_command("do it", VALID_SCHEMA)
    assert cmd[0] == "grok"
    assert "-m" in cmd and cmd[cmd.index("-m") + 1] == "grok-4.6"
    assert "--effort" in cmd and cmd[cmd.index("--effort") + 1] == "high"
    assert "--json-schema" not in cmd
    assert cmd[cmd.index("--output-format") + 1] == "json"
    # Schema rides in the prompt as the OUTPUT CONTRACT (grok-manual.md 4.6).
    prompt_arg = cmd[cmd.index("-p") + 1]
    assert "OUTPUT CONTRACT" in prompt_arg
    assert json.dumps(VALID_SCHEMA) in prompt_arg


def test_the_two_launchers_pin_the_same_model():
    # The drift this catches is one launcher bumped and the other left behind:
    # a panel would then run two models and report neither. The vendor default
    # moved once already (2026-08-12) and nothing at the dispatch site says
    # which model answered, so this file is the only place the two pins meet.
    import worker

    assert grok.MODEL == worker.MODEL
    assert grok.EFFORT == worker.EFFORT


def test_command_tools_when_given_and_absent_when_not():
    without = grok.build_command("do it", VALID_SCHEMA)
    assert "--tools" not in without

    with_tools = grok.build_command(
        "do it", VALID_SCHEMA, tools=["shell", "read"],
    )
    assert "--tools" in with_tools
    assert with_tools[with_tools.index("--tools") + 1] == (
        "run_terminal_cmd,read_file"
    )


def test_success_returns_the_payload():
    envelope = {
        "structuredOutput": {"a": "yes"},
        "sessionId": "s-1",
        "total_cost_usd": 0.01,
    }

    def runner(cmd, timeout):
        return 0, json.dumps(envelope), ""

    res = grok.run_grok_worker("p", VALID_SCHEMA, "enumerate", runner=runner)
    assert res.ok is True
    assert res.payload == {"a": "yes"}
    assert res.label == "enumerate"
    assert res.session_id == "s-1"
    assert res.cost_usd == 0.01
    assert res.invocations == 1


def test_non_zero_exit_is_a_failure_not_an_empty_finding():
    def runner(cmd, timeout):
        return 1, "", "boom"

    res = grok.run_grok_worker("p", VALID_SCHEMA, "enumerate", runner=runner)
    assert res.ok is False
    assert res.payload is None
    assert "boom" in res.error


def test_unparseable_envelope_is_a_failure():
    def runner(cmd, timeout):
        return 0, "not json at all", ""

    res = grok.run_grok_worker("p", VALID_SCHEMA, "enumerate", runner=runner)
    assert res.ok is False
    assert res.error
    assert "unparseable" in res.error.lower() or "not json" in res.error.lower() or "payload" in res.error.lower()


def test_non_object_payload_is_a_failure():
    # structuredOutput present but not an object; text absent so extract yields None
    # or we fail on not-an-object when a list sneaks in as bare object.
    envelope = {"structuredOutput": [1, 2], "stopReason": "EndTurn"}

    def runner(cmd, timeout):
        return 0, json.dumps(envelope), ""

    res = grok.run_grok_worker("p", VALID_SCHEMA, "enumerate", runner=runner)
    assert res.ok is False
    assert res.error


def test_missing_required_key_is_a_failure():
    envelope = {"structuredOutput": {"b": 1}, "sessionId": "s-1"}

    def runner(cmd, timeout):
        return 0, json.dumps(envelope), ""

    res = grok.run_grok_worker("p", VALID_SCHEMA, "enumerate", runner=runner)
    assert res.ok is False
    assert "a" in res.error


def test_null_required_key_is_a_failure():
    envelope = {"structuredOutput": {"a": None}, "sessionId": "s-1"}

    def runner(cmd, timeout):
        return 0, json.dumps(envelope), ""

    res = grok.run_grok_worker("p", VALID_SCHEMA, "enumerate", runner=runner)
    assert res.ok is False
    assert "a" in res.error


def test_structured_output_error_is_a_failure_not_text_placeholder():
    """Gate on structuredOutputError before extract_payload (cancelled run)."""
    envelope = {
        "structuredOutput": None,
        "structuredOutputError": "model did not produce structured output",
        "stopReason": "Cancelled",
        "text": '{"a": "placeholder-from-text"}',
        "sessionId": "s-cancel",
        "total_cost_usd": 0.10,
        "usage": {
            "input_tokens": 1000,
            "cache_read_input_tokens": 40,
            "output_tokens": 7,
        },
    }

    def runner(cmd, timeout):
        return 0, json.dumps(envelope), ""

    res = grok.run_grok_worker("p", VALID_SCHEMA, "enumerate", runner=runner)
    assert res.ok is False
    assert res.payload is None or res.payload == {}
    assert "structuredOutputError" in res.error
    assert "placeholder-from-text" not in (res.error or "")
    assert res.cost_usd == 0.10
    assert res.tokens == {
        "input_tokens": 1000, "cached_input_tokens": 40, "output_tokens": 7,
    }


def test_runner_exception_becomes_a_failure_result():
    def runner(cmd, timeout):
        raise TimeoutError("too slow")

    res = grok.run_grok_worker("p", VALID_SCHEMA, "enumerate", runner=runner)
    assert res.ok is False
    assert "TimeoutError" in res.error


def test_schema_without_required_raises_before_runner():
    called = []

    def runner(cmd, timeout):
        called.append(True)
        return 0, "{}", ""

    with pytest.raises(ValueError, match="required"):
        grok.run_grok_worker(
            "p", {"type": "object"}, "enumerate", runner=runner,
        )
    assert called == [], "runner must not be invoked for a malformed schema"


def test_schema_with_empty_required_raises():
    with pytest.raises(ValueError, match="required"):
        grok.run_grok_worker(
            "p", {"type": "object", "required": []}, "enumerate",
            runner=lambda c, t: (0, "{}", ""),
        )


def test_schema_none_raises_value_error_not_attribute_error():
    with pytest.raises(ValueError):
        grok.run_grok_worker(
            "p", None, "enumerate",
            runner=lambda c, t: (0, "{}", ""),
        )


def test_schema_list_raises_value_error_not_attribute_error():
    with pytest.raises(ValueError):
        grok.run_grok_worker(
            "p", ["not", "a", "schema"], "enumerate",
            runner=lambda c, t: (0, "{}", ""),
        )


def test_no_resume_path_exists():
    """No resume/continue in built argv; no public attribute names resume."""
    cmd = grok.build_command("do it", VALID_SCHEMA)
    joined = " ".join(str(part) for part in cmd).lower()
    assert "resume" not in joined
    assert "continue" not in joined
    public = [name for name in dir(grok) if not name.startswith("_")]
    for name in public:
        assert "resume" not in name.lower(), (
            f"public attribute {name!r} mentions resume"
        )


def test_run_grok_worker_forwards_tools_into_command():
    seen = []

    def runner(cmd, timeout):
        seen.append(cmd)
        envelope = {"structuredOutput": {"a": "ok"}}
        return 0, json.dumps(envelope), ""

    res = grok.run_grok_worker(
        "p", VALID_SCHEMA, "execute", tools=["shell"], runner=runner,
    )
    assert res.ok is True
    assert "--tools" in seen[0]
    assert seen[0][seen[0].index("--tools") + 1] == "run_terminal_cmd"
    assert "--permission-mode" not in seen[0]


# --- abstract tools vocabulary mapping ---


def test_build_command_maps_each_abstract_token_to_grok_names():
    expected = {
        "read": "read_file",
        "grep": "grep",
        "list": "list_dir",
        "shell": "run_terminal_cmd",
        "edit": "search_replace",
    }
    for abstract, concrete in expected.items():
        cmd = grok.build_command("do it", VALID_SCHEMA, tools=[abstract])
        assert "--tools" in cmd
        assert cmd[cmd.index("--tools") + 1] == concrete

    cmd_web = grok.build_command("do it", VALID_SCHEMA, tools=["web"])
    tools_arg = cmd_web[cmd_web.index("--tools") + 1]
    names = tools_arg.split(",")
    assert "web_search" in names
    assert "web_fetch" in names


# grok carries two vocabularies for the same tool, and --tools accepts only
# one of them. A display name in the map does not bind that tool and does not
# narrow the worker: it voids the whole allow-list on exit 0 and hands the
# worker 22 tools including write and the shell. Both defects this guards
# against shipped (shell -> run_terminal_command, web -> open_page), so this
# asserts the map against the measured filter vocabulary rather than against
# whatever the map happens to say (grok-manual.md §4.3, §5).
_DISPLAY_NAMES_THAT_VOID = {"run_terminal_command", "open_page",
                            "open_page_with_find", "spawn_subagent"}
_KNOWN_FILTER_NAMES = {"read_file", "grep", "list_dir", "run_terminal_cmd",
                       "search_replace", "web_search", "web_fetch",
                       "todo_write", "image_gen", "image_edit",
                       "image_to_video", "reference_to_video", "Agent"}


def test_no_mapped_name_is_a_display_name():
    for token, names in grok._GROK_TOOL_MAP.items():
        for name in names:
            assert name not in _DISPLAY_NAMES_THAT_VOID, (
                f"{token!r} maps to display name {name!r}, which voids the "
                f"whole --tools allow-list instead of binding"
            )
            assert name in _KNOWN_FILTER_NAMES, (
                f"{token!r} maps to {name!r}, which is not a measured "
                f"--tools filter name; an unrecognised token voids the list"
            )


def test_unmapped_tool_token_raises_in_grok():
    with pytest.raises(ValueError) as exc:
        grok.build_command("do it", VALID_SCHEMA, tools=["bash"])
    assert "bash" in str(exc.value)


def test_grok_never_emits_spawn_subagent():
    cmd = grok.build_command(
        "do it", VALID_SCHEMA,
        tools=["read", "grep", "list", "shell", "edit", "web"],
    )
    joined = " ".join(str(part) for part in cmd)
    assert "spawn_subagent" not in joined


def test_empty_tools_list_emits_no_tools_flag_in_grok():
    cmd = grok.build_command("do it", VALID_SCHEMA, tools=[])
    assert "--tools" not in cmd


def test_grok_worker_reports_tokens_from_the_measured_envelope():
    env = {"structuredOutput": {"findings": []},
           "sessionId": "s1", "total_cost_usd": 0.5,
           "usage": {"input_tokens": 1000, "cache_read_input_tokens": 40,
                     "output_tokens": 7}}
    def runner(cmd, timeout, cwd=None):
        return 0, json.dumps(env), ""
    res = grok.run_grok_worker("p", {"type": "object", "required": ["findings"]},
                               "seats:x", runner=runner)
    assert res.ok
    assert res.tokens == {"input_tokens": 1000, "cached_input_tokens": 40,
                          "output_tokens": 7}


def test_grok_worker_tokens_absent_stays_none():
    env = {"structuredOutput": {"findings": []}, "sessionId": "s1"}
    def runner(cmd, timeout, cwd=None):
        return 0, json.dumps(env), ""
    res = grok.run_grok_worker("p", {"type": "object", "required": ["findings"]},
                               "seats:x", runner=runner)
    assert res.ok
    assert res.tokens is None


def test_readonly_seat_launches_with_deny_rules():
    """--deny is the containment, not --tools.

    A --tools allow-list is one bad token from granting 22 tools including
    write and the shell (grok-manual.md 4.3). A deny rule is enforced,
    repeatable, and survives --always-approve, which this machine is always
    in whether or not a dispatch says so (4.3d).
    """
    cmd = grok.build_command("do it", VALID_SCHEMA, tools=["read", "shell"])
    rules = [cmd[i + 1] for i, part in enumerate(cmd) if part == "--deny"]
    assert "Write" in rules
    assert "Edit" in rules
    assert "Bash(rm *)" in rules
    assert "Bash(git push *)" in rules
    # Not a deny rule -- the grammar has no subagent prefix, so it would be
    # inert while reading as containment. Depth 0 is the tool filter's job.
    assert "Agent" not in rules


def test_write_seat_keeps_the_file_tools_but_not_the_dangerous_ones():
    cmd = grok.build_command("do it", VALID_SCHEMA, tools=["read", "edit"],
                             permission="write")
    rules = [cmd[i + 1] for i, part in enumerate(cmd) if part == "--deny"]
    assert "Write" not in rules
    assert "Edit" not in rules
    # Irreversible and outward-facing stay denied for every seat: a seat
    # reports, it never publishes. Agent is deliberately absent -- the rule
    # grammar has no subagent prefix, so it would be an inert rule that reads
    # as containment (see test_depth_zero_uses_the_tool_filter_not_a_deny_rule).
    assert "Agent" not in rules
    assert "Bash(rm *)" in rules
    assert "Bash(git push *)" in rules
    assert "Bash(git commit *)" in rules


def test_depth_zero_uses_the_tool_filter_not_a_deny_rule():
    """Measured 2026-08-14: the rule grammar has no subagent prefix at all, so
    `--deny Agent` exits 0 and is inert. `--disallowed-tools Agent` is the
    route that stops the call; `--disallowed-tools spawn_subagent` and
    `--no-subagents` are both no-ops."""
    for permission in ("read", "write"):
        cmd = grok.build_command("do it", VALID_SCHEMA, tools=["read"],
                                 permission=permission)
        rules = [cmd[i + 1] for i, p in enumerate(cmd) if p == "--deny"]
        assert "Agent" not in rules, permission
        assert "--disallowed-tools" in cmd, permission
        assert cmd[cmd.index("--disallowed-tools") + 1] == "Agent", permission


def test_the_subagent_filter_is_passed_even_with_no_tool_list():
    """The omission route (a bound --tools that never names spawn_subagent)
    cannot cover a seat that names no tools, and that is exactly the seat that
    runs with all 32."""
    cmd = grok.build_command("do it", VALID_SCHEMA, tools=None)
    assert "--tools" not in cmd
    assert cmd[cmd.index("--disallowed-tools") + 1] == "Agent"


def test_the_subagent_filter_is_passed_once():
    """--disallowed-tools is not repeatable; a second one would be a usage
    error the CLI reports on exit 0."""
    cmd = grok.build_command("do it", VALID_SCHEMA, tools=["read", "grep"])
    assert cmd.count("--disallowed-tools") == 1


def test_an_unknown_permission_is_treated_as_readonly():
    """The safe reading of a programming error in a containment path."""
    cmd = grok.build_command("do it", VALID_SCHEMA, tools=["read"],
                             permission="banana")
    rules = [cmd[i + 1] for i, part in enumerate(cmd) if part == "--deny"]
    assert "Write" in rules
    assert "Edit" in rules


# ── the resolved side of containment: grok inspect ──────────────────────
#
# Fixture is the real 1.0.0 shape, trimmed to the keys inspect_environment
# reads. The lists it does not read (skills, hooks, agents) are present so a
# test that starts keeping them fails loudly rather than silently widening
# what a ledger copies out of the operator's home.
INSPECT_JSON = json.dumps({
    "grokVersion": "1.0.0",
    "channel": "stable",
    "cwd": "/repo",
    "projectRoot": "/repo/",
    "projectTrusted": True,
    "projectInstructions": [{"path": "/Users/x/.claude/Claude.md"}],
    "permissions": {
        "sources": ["/repo/.claude/settings.local.json (settings)"],
        "loaded": 86,
        "skipped": [],
        "managedSettingsActive": False,
    },
    "skills": [{"name": "seats"}],
    "hooks": [{"event": "session_start"}],
    "externalCompat": {"cells": [
        {"vendor": "claude", "surface": "rules", "enabled": True},
        {"vendor": "claude", "surface": "hooks", "enabled": False},
    ]},
})


def _inspect_runner(code=0, out=INSPECT_JSON, err="", seen=None):
    def runner(cmd, timeout, cwd=None):
        if seen is not None:
            seen.append((list(cmd), cwd))
        return code, out, err
    return runner


def test_inspect_reads_the_fields_it_keeps():
    env = grok.inspect_environment(cwd="/repo", runner=_inspect_runner())
    assert env["error"] is None
    assert env["version"] == "1.0.0"
    assert env["runtime"] == "grok"
    assert env["project_trusted"] is True
    assert env["permissions_loaded"] == 86
    assert env["permissions_sources"] == [
        "/repo/.claude/settings.local.json (settings)"]
    assert env["permissions_skipped"] == []
    assert env["managed_settings_active"] is False
    assert env["compat_cells"] == {"claude.rules": True, "claude.hooks": False}


def test_inspect_runs_in_the_given_directory():
    """The permission count is per directory -- 86 here against 40 under
    ~/.claude on one machine (measured 2026-08-13). A capture that ignored cwd
    would attribute one seat's environment to another."""
    seen = []
    grok.inspect_environment(cwd="/other", runner=_inspect_runner(seen=seen))
    cmd, cwd = seen[0]
    assert cmd == ["grok", "inspect", "--json"]
    assert cwd == "/other"


def test_inspect_keeps_nothing_it_did_not_name():
    """A ledger must not accumulate the operator's skills, hooks and
    instruction paths as a side effect of recording permissions."""
    env = grok.inspect_environment(cwd="/repo", runner=_inspect_runner())
    for leaked in ("skills", "hooks", "projectInstructions", "agents",
                   "mcpServers", "project_instructions"):
        assert leaked not in env
    assert "Claude.md" not in json.dumps(env)


def test_a_failed_capture_says_so_and_observes_nothing():
    env = grok.inspect_environment(
        cwd="/repo", runner=_inspect_runner(code=1, out="", err="boom"))
    assert "exit 1" in env["error"] and "boom" in env["error"]
    assert env["permissions_loaded"] is None
    assert env["project_trusted"] is None


def test_a_missing_grok_is_an_error_not_a_crash():
    def runner(cmd, timeout, cwd=None):
        raise FileNotFoundError("grok")
    env = grok.inspect_environment(cwd="/repo", runner=runner)
    assert "FileNotFoundError" in env["error"]
    assert env["permissions_loaded"] is None


def test_unparseable_inspect_output_is_an_error():
    env = grok.inspect_environment(
        cwd="/repo", runner=_inspect_runner(out="not json"))
    assert env["error"] is not None
    assert env["version"] is None


def test_absent_lists_stay_none_rather_than_empty():
    """None means unobserved; [] means observed and empty. A CLI that stops
    emitting `skipped` must not read as a run that skipped no rules."""
    thin = json.dumps({"grokVersion": "1.0.0", "permissions": {"loaded": 5}})
    env = grok.inspect_environment(cwd="/repo",
                                   runner=_inspect_runner(out=thin))
    assert env["error"] is None
    assert env["permissions_loaded"] == 5
    assert env["permissions_sources"] is None
    assert env["permissions_skipped"] is None
    assert env["compat_cells"] is None


def test_every_record_has_the_same_keys_however_it_ended():
    ok = grok.inspect_environment(cwd="/r", runner=_inspect_runner())
    bad = grok.inspect_environment(cwd="/r", runner=_inspect_runner(code=1))
    assert set(ok) == set(bad)


def test_single_turn_reply_from_tooled_seat_is_a_hole():
    """Schema-suppression signature: payload valid, one turn, tools granted.

    Measured 2026-08-24 on grok 1.0.5 (grok-manual.md 4.6): --json-schema
    forced a first-turn structured reply, so blind seats returned valid empty
    payloads. The launcher now refuses the signature itself, whatever the
    cause: a tooled seat cannot have looked in a single turn.
    """
    envelope = {"text": json.dumps({"a": "yes"}), "num_turns": 1,
                "stopReason": "EndTurn", "sessionId": "s-blind"}

    def runner(cmd, timeout):
        return 0, json.dumps(envelope), ""

    res = grok.run_grok_worker("p", VALID_SCHEMA, "seat", tools=["read"],
                               runner=runner)
    assert not res.ok
    assert "single-turn" in res.error
    assert res.session_id == "s-blind"


def test_single_turn_reply_without_tools_is_accepted():
    """No tools granted means a one-turn answer is the expected shape."""
    envelope = {"text": json.dumps({"a": "yes"}), "num_turns": 1,
                "stopReason": "EndTurn"}

    def runner(cmd, timeout):
        return 0, json.dumps(envelope), ""

    res = grok.run_grok_worker("p", VALID_SCHEMA, "seat", tools=None,
                               runner=runner)
    assert res.ok
    assert res.payload == {"a": "yes"}


def test_multi_turn_text_payload_parses_via_text_fallback():
    """--output-format json envelope: payload is the last JSON object in text."""
    envelope = {"text": "I looked around.\n" + json.dumps({"a": "found"}),
                "num_turns": 7, "stopReason": "EndTurn"}

    def runner(cmd, timeout):
        return 0, json.dumps(envelope), ""

    res = grok.run_grok_worker("p", VALID_SCHEMA, "seat", tools=["read"],
                               runner=runner)
    assert res.ok
    assert res.payload == {"a": "found"}


def test_resume_and_env_reach_the_runner_only_when_asked():
    envelope = {"structuredOutput": {"a": "yes"}, "sessionId": "s-2", "total_cost_usd": 0.01}
    seen = {}

    def runner(cmd, timeout, cwd=None, env=None):
        seen["cmd"] = cmd; seen["env"] = env
        return 0, json.dumps(envelope), ""

    res = grok.run_grok_worker("p", VALID_SCHEMA, "x", runner=runner, resume="s-1",
                               env={"GROK_AUTO_COMPACT_THRESHOLD_PERCENT": "35"})
    assert res.ok and res.session_id == "s-2"
    assert seen["cmd"][seen["cmd"].index("--resume") + 1] == "s-1"
    assert seen["env"] == {"GROK_AUTO_COMPACT_THRESHOLD_PERCENT": "35"}
    # a two-argument runner (the injected-runner contract) is still called cleanly
    seen.clear()

    def old_runner(cmd, timeout):
        seen["cmd"] = cmd
        return 0, json.dumps(envelope), ""

    assert grok.run_grok_worker("p", VALID_SCHEMA, "x", runner=old_runner).ok
    assert "--resume" not in seen["cmd"]
