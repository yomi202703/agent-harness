"""The codex client other skills link to (d-ah-20260930-041326).

d-ah-20261007-005052 replaces herdr pane effort only; exec stays at medium.
"""
import json
import os
import re
import shutil
import sys
import tomllib
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import client  # noqa: E402


def test_exec_pins():
    assert client.MODEL == "gpt-6.1-sol"
    assert client.EFFORT == "medium"


def test_tui_effort_is_high_while_exec_stays_medium(tested, tmp_path):
    assert client.TUI_EFFORT == "high"
    tui = client.tui_args()
    fresh = client.exec_argv("p", access=client.READ_ONLY, cwd=tmp_path)
    resume = client.exec_argv("p", access=client.READ_ONLY, cwd=tmp_path, resume="t-1")
    assert "model_reasoning_effort=high" in tui
    assert "model_reasoning_effort=medium" not in tui
    for argv in (fresh, resume):
        assert "model_reasoning_effort=medium" in argv
        assert "model_reasoning_effort=high" not in argv


def test_the_compaction_pin_sits_under_the_reachable_ceiling():
    """The pinned model's window is 500000 and the effective ceiling 95% of
    it (remeasure.py checks both). A pin above 95 is dead letter; one far
    below compacts a seat earlier than the host ever did."""
    assert 85 <= client.COMPACT_PERCENT <= 95
    assert 425_000 <= client.COMPACT_PERCENT / 100 * 500_000 <= 475_000


def fake_codex(tmp_path, out, code=0, name="codex"):
    path = tmp_path / name
    path.write_text(f"#!/bin/sh\necho '{out}'\nexit {code}\n", encoding="utf-8")
    path.chmod(0o755)
    return str(path)


@pytest.fixture
def tested(monkeypatch):
    """check_version answers the tested build without running codex."""
    monkeypatch.setattr(client, "check_version", lambda bin="codex", **_: client.TESTED_VERSION)


def test_check_version_wants_the_exact_tested_build(tmp_path):
    client._VERSIONS.clear()
    bin = fake_codex(tmp_path, f"codex-cli {client.TESTED_VERSION}")
    assert client.check_version(bin) == client.TESTED_VERSION
    major, minor, patch = client.TESTED_VERSION.split(".")
    other = fake_codex(tmp_path, f"codex-cli {major}.{minor}.{int(patch) + 1}", name="other")
    with pytest.raises(client.CodexOpsError) as err:
        client.check_version(other)
    assert err.value.kind == "version" and "remeasure.py" in err.value.next


def test_check_version_reprobes_a_replaced_binary(tmp_path):
    client._VERSIONS.clear()
    bin = fake_codex(tmp_path, f"codex-cli {client.TESTED_VERSION}")
    client.check_version(bin)
    os.utime(bin, ns=(1, 1))
    os.remove(bin)
    fake_codex(tmp_path, "codex-cli 0.158.0")
    with pytest.raises(client.CodexOpsError, match="0.158.0"):
        client.check_version(bin)


def test_check_version_refuses_broken_and_missing_binaries(tmp_path):
    client._VERSIONS.clear()
    with pytest.raises(client.CodexOpsError) as err:
        client.check_version(fake_codex(tmp_path, "boom", code=3))
    assert err.value.kind == "binary" and "exit 3" in str(err.value)
    with pytest.raises(client.CodexOpsError) as err:
        client.check_version(str(tmp_path / "missing"))
    assert err.value.kind == "binary"


def test_live_codex_is_admitted():
    """The canary: the installed build is tested or admitted. Skipped off this machine."""
    if shutil.which("codex") is None:
        pytest.skip("no codex on PATH")
    client._VERSIONS.clear()
    assert client.is_admitted(client.check_version())


def test_report_is_an_error_line_and_a_next_line():
    err = client.CodexOpsError("usage-limit", "try again at 5pm")
    assert err.report() == f"ERROR: usage-limit: try again at 5pm\nNEXT: {client.NEXT['usage-limit']}"
    with pytest.raises(KeyError):
        client.CodexOpsError("no-such-kind", "x")


def test_exec_argv_fresh_form(tested, tmp_path):
    schema = tmp_path / "s.json"
    schema.write_text("{}")
    cmd = client.exec_argv("p", access=client.READ_ONLY, cwd=tmp_path, schema_path=schema,
                           last_message_path=tmp_path / "o.json")
    assert cmd[:4] == ["codex", "exec", "--sandbox", "read-only"]
    assert cmd[-1] == "p"
    assert cmd[cmd.index("-m"):cmd.index("-m") + 2] == ["-m", client.MODEL]
    assert f"model_reasoning_effort={client.EFFORT}" in cmd
    assert "model_post_turn_compact_threshold_percent=90" in cmd
    i = cmd.index("agents.enabled=false")
    assert cmd[i - 1:i + 5] == list(client.DEPTH0_ARGS)
    assert cmd[i + 5:i + 5 + len(client.tool_args())] == client.tool_args()
    assert cmd[cmd.index("-C") + 1] == str(tmp_path)
    assert cmd[cmd.index("--output-schema") + 1] == str(schema)
    assert cmd[cmd.index("-o") + 1] == str(tmp_path / "o.json")
    assert client.BYPASS_FLAG not in cmd


def test_exec_argv_resume_form_has_no_sandbox_flag_and_no_cd(tested, tmp_path):
    cmd = client.exec_argv("p", access=client.WORKSPACE_WRITE, cwd=tmp_path, resume="t-1")
    assert cmd[:4] == ["codex", "exec", "resume", "t-1"]
    assert "--sandbox" not in cmd and "-C" not in cmd
    assert "sandbox_mode=workspace-write" in cmd
    assert "agents.enabled=false" in cmd
    assert ("mcp_servers.node_repl.enabled=false" in cmd) == client.has_node_repl()


@pytest.mark.parametrize("resume", [None, "t-1"])
def test_read_only_network_grants_search_and_network_without_writable_roots(tested, tmp_path, resume):
    cmd = client.exec_argv("p", access=client.READ_ONLY_NETWORK, cwd=tmp_path, resume=resume)
    config = {}
    for index, word in enumerate(cmd[:-1]):
        if word == "-c":
            override = cmd[index + 1]
            try:
                config.update(tomllib.loads(override))
            except tomllib.TOMLDecodeError:
                key, value = override.split('=', 1)  # CLI falls back to a string
                config[key] = value
    name = config['default_permissions']
    assert config['permissions'] == {name: {
        'filesystem': {':root': 'read', ':slash_tmp': 'read', ':tmpdir': 'read'},
        'network': {'enabled': True}}}
    assert config['web_search'] == 'live'
    assert config['agents']['enabled'] is False
    assert not {'--sandbox', '--add-dir', '-p', client.BYPASS_FLAG} & set(cmd)
    assert 'sandbox_mode' not in config
    assert cmd[:2] == ['codex', 'exec']
    assert ('-C' in cmd) is (resume is None)
    assert ('resume' in cmd) is (resume is not None)


@pytest.mark.parametrize("access", [client.READ_ONLY, client.WORKSPACE_WRITE, client.BYPASS, client.ISOLATED])
@pytest.mark.parametrize("resume", [None, "t-1"])
def test_other_modes_do_not_acquire_network_policy_or_search(tested, tmp_path, access, resume):
    options = {'profile': 'seat-1'} if access == client.ISOLATED else {}
    cmd = client.exec_argv('p', access=access, cwd=tmp_path, resume=resume, **options)
    for value in ('web_search=', 'permissions=', 'default_permissions='):
        assert not any(word.startswith(value) for word in cmd)


def test_node_repl_is_switched_off_only_while_configured(tmp_path, monkeypatch):
    monkeypatch.setenv("CODEX_HOME", str(tmp_path))
    assert client.tool_args() == list(client.TOOL_ARGS)
    (tmp_path / "config.toml").write_text('[mcp_servers.node_repl]\ncommand = "node"\n', encoding="utf-8")
    assert client.tool_args() == list(client.TOOL_ARGS) + list(client.NODE_REPL_OFF)
    (tmp_path / "config.toml").write_text("not = [toml", encoding="utf-8")
    assert client.tool_args() == list(client.TOOL_ARGS)


def test_exec_argv_reads_node_repl_from_the_home_it_is_given(tested, tmp_path, monkeypatch):
    owner = tmp_path / "owner"; owner.mkdir()
    (owner / "config.toml").write_text('[mcp_servers.node_repl]\ncommand = "node"\n', encoding="utf-8")
    relocated = tmp_path / "relocated"; relocated.mkdir()
    monkeypatch.setenv("CODEX_HOME", str(owner))
    assert "mcp_servers.node_repl.enabled=false" in client.exec_argv("p", access=client.READ_ONLY, cwd=tmp_path)
    # the relocated home defines no node_repl: the override alone would define a
    # server with no transport there, and codex refuses to start
    assert "mcp_servers.node_repl.enabled=false" not in client.exec_argv(
        "p", access=client.READ_ONLY, cwd=tmp_path, home=relocated)
    assert client.has_node_repl(relocated) is False and client.has_node_repl(owner) is True


def test_exec_argv_bypass(tested, tmp_path):
    cmd = client.exec_argv("p", access=client.BYPASS, cwd=tmp_path)
    assert client.BYPASS_FLAG in cmd and "--sandbox" not in cmd


def test_exec_argv_takes_no_model_or_effort(tested, tmp_path):
    with pytest.raises(TypeError):
        client.exec_argv("p", access=client.READ_ONLY, cwd=tmp_path, model="x")
    with pytest.raises(TypeError):
        client.tui_args("gpt-x", "high")


@pytest.mark.parametrize("kwargs, says", [
    ({"access": "danger-full-access"}, "access"),
    ({"prompt": "  "}, "prompt"),
    ({"cwd": "/no/such/dir"}, "cwd"),
    ({"resume": ""}, "resume"),
    ({"schema_path": "/no/such/dir/s.json"}, "schema_path"),
    ({"last_message_path": "/no/such/dir/o.json"}, "last_message_path"),
])
def test_exec_argv_refuses_a_bad_call(tested, tmp_path, kwargs, says):
    call = {"prompt": "p", "access": client.READ_ONLY, "cwd": tmp_path, **kwargs}
    prompt = call.pop("prompt")
    with pytest.raises(client.CodexOpsError) as err:
        client.exec_argv(prompt, **call)
    assert err.value.kind == "argument" and says in str(err.value)


def test_builders_check_the_version(monkeypatch, tmp_path):
    def refuse(bin="codex", **_):
        raise client.CodexOpsError("version", "found codex 0.158.0")
    monkeypatch.setattr(client, "check_version", refuse)
    for build in (lambda: client.exec_argv("p", access=client.READ_ONLY, cwd=tmp_path),
                  client.tui_args):
        with pytest.raises(client.CodexOpsError, match="0.158.0"):
            build()


def test_tui_args_bypass_with_depth0(tested):
    args = client.tui_args()
    assert args[:2] == ["-m", client.MODEL]
    assert args[-1] == client.BYPASS_FLAG
    assert "agents.enabled=false" in args and "multi_agent_v2" in args
    assert "exec" not in args


def test_auth_env_pins_codex_home(tmp_path):
    env = client.auth_env({"HOME": str(tmp_path)}, home="/real/.codex")
    assert env["CODEX_HOME"] == "/real/.codex"
    assert env["HOME"] == str(tmp_path)


def test_strict_schema_hardens_every_object_without_mutating():
    schema = {"type": "object", "properties": {
        "a": {"type": "array", "items": {"type": "object", "properties": {"x": {}}}},
        "b": {"anyOf": [{"type": "object", "properties": {"y": {}}}, {"type": "null"}]},
    }, "required": ["a"]}
    hard = client.strict_schema(schema)
    assert hard["additionalProperties"] is False and hard["required"] == ["a", "b"]
    assert hard["properties"]["a"]["items"]["required"] == ["x"]
    assert hard["properties"]["b"]["anyOf"][0]["additionalProperties"] is False
    assert "additionalProperties" not in schema
    # b was optional: required now, but nullable, so the model may answer null.
    assert {"type": "null"} in hard["properties"]["b"]["anyOf"]
    assert hard["properties"]["a"]["type"] == "array"


def test_strict_schema_makes_optional_fields_nullable_and_walks_defs():
    schema = {"type": "object", "required": ["id"], "properties": {
        "id": {"type": "string"},
        "note": {"type": "string"},
        "kind": {"type": "string", "enum": ["x", "y"]},
        "ref": {"$ref": "#/$defs/thing"},
    }, "$defs": {"thing": {"type": "object", "properties": {"z": {"type": "integer"}}}}}
    hard = client.strict_schema(schema)
    props = hard["properties"]
    assert props["id"] == {"type": "string"}
    assert props["note"]["type"] == ["string", "null"]
    assert props["kind"]["enum"] == ["x", "y", None]
    assert props["ref"] == {"anyOf": [{"$ref": "#/$defs/thing"}, {"type": "null"}]}
    thing = hard["$defs"]["thing"]
    assert thing["additionalProperties"] is False and thing["required"] == ["z"]
    assert thing["properties"]["z"]["type"] == ["integer", "null"]


def test_strict_schema_refuses_what_structured_outputs_refuses():
    schema = {"type": "object", "properties": {
        "a": {"type": "object", "properties": {"b": {"allOf": [{"type": "string"}]}}}}}
    with pytest.raises(client.CodexOpsError) as err:
        client.strict_schema(schema)
    assert err.value.kind == "schema" and "$.properties.a.properties.b" in str(err.value)
    # A property merely named like a keyword is not the keyword.
    client.strict_schema({"type": "object", "properties": {"not": {"type": "string"}}})


def line(**event):
    return json.dumps(event)


STREAM = "\n".join([
    line(type="thread.started", thread_id="t-9"),
    line(type="turn.started"),
    line(type="item.completed", item={"type": "agent_message", "text": "two x"}),
    line(type="turn.completed", usage={"input_tokens": 5}),
])


def test_outcome_reads_thread_usage_and_payload(tmp_path):
    answer = tmp_path / "o.json"
    answer.write_text('{"k": 1}')
    run = client.outcome(0, STREAM, "", answer)
    assert (run.thread_id, run.usage, run.payload) == ("t-9", [{"input_tokens": 5}], {"k": 1})
    answer.write_text("plain words\n")
    assert client.outcome(0, STREAM, "", answer, structured=False).payload == "plain words"


def kind_of(*args, **kwargs):
    with pytest.raises(client.CodexOpsError) as err:
        client.outcome(*args, **kwargs)
    return err.value.kind


def test_outcome_fails_closed_on_the_stream(tmp_path):
    assert kind_of(0, STREAM + "\nnot json", "") == "protocol"
    assert kind_of(0, STREAM.rsplit("\n", 1)[0], "") == "protocol"
    assert kind_of(0, "", "") == "protocol"
    unknown = STREAM + "\n" + line(type="some.new.event")
    assert client.outcome(0, unknown, "").thread_id == "t-9"


def test_outcome_retry_error_then_completion_is_not_a_failure():
    retry = line(type="error", message="Reconnecting... 1/5")
    done = line(type="turn.completed", usage={})
    assert client.outcome(0, retry + "\n" + done, "").usage == [{}]
    assert kind_of(0, done + "\n" + retry, "") == "turn-failed"


def test_outcome_names_each_failure(tmp_path):
    failed = STREAM + "\n" + line(type="turn.failed", error={"message": "boom"})
    assert kind_of(0, failed, "") == "turn-failed"
    err = "Reading additional input from stdin...\nYou've hit your usage limit. Visit ..."
    assert kind_of(1, "", err) == "usage-limit"
    assert kind_of(1, "", "Not logged in") == "auth"
    # As 0.159.3 prints a refused schema: the API's error, pretty-printed,
    # inside the event's message (measured 2026-10-03).
    api = json.dumps({"type": "error", "error": {"code": "invalid_json_schema",
                                                 "message": "bad"}}, indent=2)
    refused = "\n".join([line(type="thread.started", thread_id="t"),
                          line(type="error", message=api),
                          line(type="turn.failed", error={"message": api})])
    with pytest.raises(client.CodexOpsError) as caught:
        client.outcome(1, refused, "Reading additional input from stdin...\n")
    assert caught.value.kind == "schema-refused" and caught.value.message == "bad"
    with pytest.raises(client.CodexOpsError) as caught:
        client.outcome(2, "", "Reading additional input from stdin...\nbad flag")
    assert caught.value.kind == "exit" and caught.value.message == "exit 2: bad flag"


def test_outcome_payload_failures_keep_the_run(tmp_path):
    answer = tmp_path / "o.json"
    with pytest.raises(client.CodexOpsError) as err:
        client.outcome(0, STREAM, "", answer)
    assert err.value.kind == "payload" and err.value.run.thread_id == "t-9"
    answer.write_text("")
    assert kind_of(0, STREAM, "", answer) == "payload"
    answer.write_text("nope")
    assert kind_of(0, STREAM, "", answer) == "payload"


def test_run_exec_owns_the_process(tested, tmp_path):
    seen = {}

    def runner(argv, *, cwd, env, timeout):
        seen.update(argv=argv, cwd=cwd, env=env, timeout=timeout)
        schema = json.loads(open(argv[argv.index("--output-schema") + 1]).read())
        seen["schema"] = schema
        open(argv[argv.index("-o") + 1], "w").write('{"answer": "a", "note": null}')
        return 0, STREAM, "Reading additional input from stdin..."

    schema = {"type": "object", "properties": {"answer": {"type": "string"},
                                               "note": {"type": "string"}}, "required": ["answer"]}
    run = client.run_exec("p", access=client.READ_ONLY, cwd=tmp_path, schema=schema,
                          runner=runner, env={"HOME": "/x"}, timeout=7)
    assert run.payload == {"answer": "a", "note": None} and run.thread_id == "t-9"
    assert seen["cwd"] == str(tmp_path) and seen["timeout"] == 7
    assert seen["env"]["CODEX_HOME"] and seen["env"]["HOME"] == "/x"
    assert seen["schema"] == client.strict_schema(schema)


def test_run_exec_resume_runs_in_cwd(tested, tmp_path):
    seen = {}

    def runner(argv, *, cwd, env, timeout):
        seen.update(argv=argv, cwd=cwd)
        open(argv[argv.index("-o") + 1], "w").write("done")
        return 0, STREAM, ""

    run = client.run_exec("p", access=client.WORKSPACE_WRITE, cwd=tmp_path, resume="t-9",
                          runner=runner)
    assert run.payload == "done" and seen["cwd"] == str(tmp_path)
    assert "-C" not in seen["argv"]


def test_a_relative_cwd_is_made_absolute(tested, tmp_path, monkeypatch):
    (tmp_path / "w").mkdir()
    monkeypatch.chdir(tmp_path)
    seen = {}

    def runner(argv, *, cwd, env, timeout):
        seen.update(argv=argv, cwd=cwd)
        open(argv[argv.index("-o") + 1], "w").write("x")
        return 0, STREAM, ""

    client.run_exec("p", access=client.READ_ONLY, cwd="w", runner=runner)
    want = str((tmp_path / "w").resolve())
    assert seen["cwd"] == want and seen["argv"][seen["argv"].index("-C") + 1] == want


def test_run_exec_timeout_is_a_kind(tested, tmp_path):
    def runner(argv, **_):
        raise client.subprocess.TimeoutExpired(argv, 1)
    with pytest.raises(client.CodexOpsError) as err:
        client.run_exec("p", access=client.READ_ONLY, cwd=tmp_path, runner=runner, timeout=1)
    assert err.value.kind == "timeout"


def test_every_kind_has_a_next_move():
    import inspect
    kinds = set(re.findall(r'CodexOpsError\("([a-z-]+)"', inspect.getsource(client)))
    assert kinds <= set(client.NEXT), kinds - set(client.NEXT)


# The callers of this client name codex only as a runtime they chose, call
# the client, and point here. A codex fact written into a caller drifts the
# day codex changes, which is why this skill exists (d-ah-20260930-041326).
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.realpath(client.__file__)))))
FACT_ANYWHERE = (r"gpt-\d", r"model_reasoning_effort", r"dangerously-bypass",
                 r"multi_agent", r"model_catalog_json", r"codex exec\b",
                 r"CODEX_HOME")
FACT_BESIDE_CODEX = (r"allow[- ]?list", r"\bdeny\b", r"deny flags", r"sandbox", r"subagent",
                     r"depth[- ]0", r"auth", r"logged in", r"AGENTS\.md",
                     r"hooks", r"config\.toml", r"usage limit", r"strict",
                     r"additionalProperties", r"model receipt", r"names the model",
                     r"cost", r"stdin")
SKIP_DIRS = {"tests", "__pycache__", "_dev", ".pytest_cache"}
# Agent CLIs other than codex. A line that names codex beside two or more of
# them is comparing integrations, and the fact belongs to whatever enumerates
# all of them -- not to codex-ops, which knows nothing about the others.
# Measured 2026-10-02 over every caller tree (d-ah-20261002-133311): the rule
# exempts exactly one line, `skills/herdr-ops/reference/model.md:135`, which
# reports the hook schema version of claude, codex and opencode together and
# has made this check red since `4618461a` on 2026-09-30. Two and not one:
# "codex's deny flags, unlike claude's" names one peer and IS a restatement.
PEER_AGENTS = (r"claude", r"opencode", r"grok", r"gemini")
PEERS_FOR_A_COMPARISON = 2


def codex_callers():
    import re
    text = open(os.path.join(REPO, "registry.toml"), encoding="utf-8").read()
    requires = {}
    for block in text.split("[skills.")[1:]:
        name = block.split("]", 1)[0]
        req = re.search(r"^requires\s*=\s*\[(.*?)\]", block, re.M)
        requires[name] = set(re.findall(r'"([^"]+)"', req.group(1))) if req else set()
    # Transitive: a skill that requires herdr-ops reaches codex through it.
    callers = {n for n, r in requires.items() if "codex-ops" in r}
    grew = True
    while grew:
        more = {n for n, r in requires.items() if r & callers} - callers
        callers |= more
        grew = bool(more)
    return sorted(callers)


def peer_count(line):
    """How many agent CLIs other than codex this line names."""
    import re
    return sum(1 for word in PEER_AGENTS
               if re.search(rf"\b{word}\b", line, re.I))


def restated_codex_facts():
    import re
    anywhere = [re.compile(p, re.I) for p in FACT_ANYWHERE]
    beside = [re.compile(p, re.I) for p in FACT_BESIDE_CODEX]
    found = []
    for name in codex_callers():
        root = os.path.join(REPO, "skills", name)
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
            for fn in filenames:
                path = os.path.join(dirpath, fn)
                if os.path.islink(path) or not fn.endswith((".py", ".md", ".sh", ".json", ".toml")):
                    continue
                for n, line in enumerate(open(path, encoding="utf-8"), 1):
                    if "codex_client." in line or "codex-ops" in line.lower():
                        continue
                    if peer_count(line) >= PEERS_FOR_A_COMPARISON:
                        continue
                    hit = any(p.search(line) for p in anywhere) or (
                        re.search(r"codex", line, re.I) and any(p.search(line) for p in beside))
                    if hit:
                        found.append(f"{os.path.relpath(path, REPO)}:{n}: {line.strip()[:120]}")
    return found


def test_callers_do_not_restate_codex_facts():
    if not os.path.isfile(os.path.join(REPO, "registry.toml")):
        pytest.skip("not inside the agent-harness repo")
    assert codex_callers(), "no skill requires codex-ops"
    found = restated_codex_facts()
    assert not found, "codex facts outside codex-ops:\n" + "\n".join(found)


def test_a_line_comparing_three_agents_is_not_a_restatement():
    """Why this check was red for two days.

    `skills/herdr-ops/reference/model.md:135` reports the hook schema version
    of claude, codex and opencode together. The word codex is one of three row
    labels and `hooks` is in FACT_BESIDE_CODEX, so the line tripped -- but the
    fact is herdr's, about its own integrations, and codex-ops knows nothing
    about the other two. Measured 2026-10-02 over every caller tree, the peer
    rule exempts that one line and no other.
    """
    three = ("reading the hook source on 0.7.5: claude hook v7, codex v6, "
             "opencode plugin v9")
    assert peer_count(three) >= PEERS_FOR_A_COMPARISON


def test_one_peer_is_still_a_restatement():
    """Two and not one, or the rule exempts the comparison that restates."""
    one = "codex's deny flags, unlike claude's, are passed per tool"
    assert peer_count(one) == 1
    assert peer_count(one) < PEERS_FOR_A_COMPARISON


def test_a_codex_fact_with_no_peer_still_fires():
    import re
    line = "run `codex exec` with --dangerously-bypass-hook-trust"
    assert peer_count(line) == 0
    assert any(re.search(p, line, re.I) for p in FACT_ANYWHERE)


# ---- admitted builds and update_codex (d-ah-20261005-002700) --------------

@pytest.fixture
def state(tmp_path, monkeypatch):
    monkeypatch.setenv("CODEX_OPS_STATE", str(tmp_path / "state"))
    return tmp_path / "state"


def test_tui_args_turn_the_update_prompt_off(monkeypatch):
    monkeypatch.setattr(client, "check_version", lambda bin="codex", **_: client.TESTED_VERSION)
    args = client.tui_args()
    at = args.index("check_for_update_on_startup=false")
    assert args[at - 1] == "-c"
    assert args[-1] == client.BYPASS_FLAG


def test_an_admitted_build_passes_check_version(tmp_path, state):
    bin = fake_codex(tmp_path, "codex-cli 9.9.9")
    with pytest.raises(client.CodexOpsError) as exc:
        client.check_version(bin)
    assert exc.value.kind == "version"
    client.admit("9.9.9", {"date": "2026-10-05"})
    assert client.check_version(bin) == "9.9.9"
    assert client.admitted()["9.9.9"]["date"] == "2026-10-05"


def cask(tmp_path, monkeypatch, version):
    """A codex that looks like Homebrew's cask, whose version a file holds,
    and a `brew` on PATH (only update_codex's which() looks for it)."""
    root = tmp_path / "Caskroom" / "codex" / "x"
    root.mkdir(parents=True)
    (tmp_path / "version").write_text(version, encoding="utf-8")
    bin = root / "codex"
    bin.write_text(f"#!/bin/sh\necho \"codex-cli $(cat {tmp_path / 'version'})\"\n", encoding="utf-8")
    bin.chmod(0o755)
    brew = tmp_path / "brew"
    brew.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    brew.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")
    return str(bin)


class Brew:
    """The command runner update_codex takes: records argv, plays brew and the suite."""

    def __init__(self, tmp_path, outdated, new=None, upgrade_code=0, suite_ok=True):
        self.tmp, self.outdated, self.new = tmp_path, outdated, new
        self.upgrade_code, self.suite_ok, self.calls = upgrade_code, suite_ok, []

    def __call__(self, argv, timeout):
        self.calls.append(argv)
        if "outdated" in argv:
            return 0, json.dumps({"casks": [{"name": "codex"}] if self.outdated else []}), ""
        if "upgrade" in argv:
            if self.upgrade_code == 0 and self.new:
                (self.tmp / "version").write_text(self.new, encoding="utf-8")
            return self.upgrade_code, "", "Error: download failed" if self.upgrade_code else ""
        assert argv[1].endswith("remeasure.py") and "--admit" in argv and "--live" in argv
        if self.suite_ok:
            version = (self.tmp / "version").read_text(encoding="utf-8")
            client.admit(version, {"date": "2026-10-05"})
            return 0, "39/39 checks passed\n", ""
        return 1, "ok   version\nFAIL pinned model in catalogue: gpt-6.1-sol\n", ""


def test_update_skips_a_codex_brew_did_not_install(tmp_path, state):
    bin = fake_codex(tmp_path, f"codex-cli {client.TESTED_VERSION}")
    assert "skipped" in client.update_codex(bin, command=Brew(tmp_path, outdated=True))


def test_update_does_nothing_when_current_and_admitted(tmp_path, monkeypatch, state):
    bin = cask(tmp_path, monkeypatch, client.TESTED_VERSION)
    brew = Brew(tmp_path, outdated=False)
    out = client.update_codex(bin, command=brew)
    assert out == {"before": client.TESTED_VERSION, "after": client.TESTED_VERSION,
                   "upgraded": False, "admitted": False}
    assert len(brew.calls) == 1


def test_update_upgrades_then_admits_through_the_live_suite(tmp_path, monkeypatch, state):
    bin = cask(tmp_path, monkeypatch, client.TESTED_VERSION)
    brew = Brew(tmp_path, outdated=True, new="9.9.9")
    out = client.update_codex(bin, command=brew)
    assert out == {"before": client.TESTED_VERSION, "after": "9.9.9", "upgraded": True, "admitted": True}
    assert [c[1] if c[0].endswith("brew") else "suite" for c in brew.calls] == ["outdated", "upgrade", "suite"]
    assert client.check_version(bin) == "9.9.9"


def test_a_failed_suite_leaves_the_new_build_refused(tmp_path, monkeypatch, state):
    bin = cask(tmp_path, monkeypatch, client.TESTED_VERSION)
    with pytest.raises(client.CodexOpsError) as exc:
        client.update_codex(bin, command=Brew(tmp_path, outdated=True, new="9.9.9", suite_ok=False))
    assert exc.value.kind == "version" and "pinned model in catalogue" in exc.value.message
    with pytest.raises(client.CodexOpsError):
        client.check_version(bin)


def test_a_hand_upgraded_build_is_admitted_without_brew_upgrading(tmp_path, monkeypatch, state):
    bin = cask(tmp_path, monkeypatch, "9.9.9")
    brew = Brew(tmp_path, outdated=False)
    assert client.update_codex(bin, command=brew)["admitted"] is True
    assert not any("upgrade" in c for c in brew.calls)


def test_a_failed_brew_upgrade_is_an_update_error(tmp_path, monkeypatch, state):
    bin = cask(tmp_path, monkeypatch, client.TESTED_VERSION)
    with pytest.raises(client.CodexOpsError) as exc:
        client.update_codex(bin, command=Brew(tmp_path, outdated=True, upgrade_code=1))
    assert exc.value.kind == "update" and "download failed" in exc.value.message


def test_isolated_profile_closes_reads_to_the_named_paths(tested, tmp_path, monkeypatch):
    home = tmp_path / "home"; home.mkdir()
    fake = tmp_path / "bin"; fake.mkdir()
    real = tmp_path / "Caskroom" / "codex" / "0.0.0" / "bin"; real.mkdir(parents=True)
    (real / "codex").write_text("#!/bin/sh\n"); (real / "codex").chmod(0o755)
    (fake / "codex").symlink_to(real / "codex")
    monkeypatch.setenv("PATH", str(fake))
    path = client.isolated_profile("seat-1", home=home, writable=[tmp_path / "copy", tmp_path / "scratch"],
                                   readable=[tmp_path / "pack"])
    assert path == home / "seat-1.config.toml"
    import tomllib
    data = tomllib.loads(path.read_text())
    assert data["default_permissions"] == "seat-1"
    fs = data["permissions"]["seat-1"]["filesystem"]
    assert fs[":root"] == "deny" and fs[":slash_tmp"] == "deny" and fs[":minimal"] == "read"
    assert fs[str(fake)] == "read" and fs[str(real)] == "read", "the binary and its target stay readable"
    assert fs[str(tmp_path / "pack")] == "read"
    assert fs[str(tmp_path / "copy")] == "write" and fs[str(tmp_path / "scratch")] == "write"
    assert data["permissions"]["seat-1"]["network"] == {"enabled": False}
    assert "workspace_roots" not in data["permissions"]["seat-1"]
    assert "~" not in path.read_text() and "/tmp\"" not in path.read_text().replace(str(tmp_path), "")


@pytest.mark.parametrize("kwargs, says", [
    ({"name": "bad name"}, "profile name"),
    ({"name": ""}, "profile name"),
    ({"writable": []}, "writable"),
    ({"writable": ["relative/copy"]}, "absolute"),
    ({"home": "/no/such/home"}, "home"),
])
def test_isolated_profile_refuses_a_bad_call(tested, tmp_path, kwargs, says):
    call = {"name": "ok", "home": tmp_path, "writable": [tmp_path / "copy"], **kwargs}
    name = call.pop("name")
    with pytest.raises(client.CodexOpsError) as err:
        client.isolated_profile(name, **call)
    assert err.value.kind == "argument" and says in str(err.value)


def test_exec_argv_isolated_selects_the_profile_and_no_sandbox_level(tested, tmp_path):
    cmd = client.exec_argv("p", access=client.ISOLATED, profile="seat-1", cwd=tmp_path)
    assert cmd[:4] == ["codex", "exec", "-p", "seat-1"]
    assert "--sandbox" not in cmd and "sandbox_mode" not in " ".join(cmd) and client.BYPASS_FLAG not in cmd
    assert cmd[cmd.index("-C") + 1] == str(tmp_path) and "agents.enabled=false" in cmd
    with pytest.raises(client.CodexOpsError, match="profile"):
        client.exec_argv("p", access=client.ISOLATED, cwd=tmp_path)
    with pytest.raises(client.CodexOpsError, match="profile"):
        client.exec_argv("p", access=client.READ_ONLY, profile="seat-1", cwd=tmp_path)
    with pytest.raises(client.CodexOpsError, match="ISOLATED"):
        client.run_exec("p", access=client.ISOLATED, cwd=tmp_path, runner=lambda *a, **k: (0, "", ""))


# d-ah-20261009-120938: a pane worker's later prompts go through `codex queue`
# to the thread found by its first prompt.
def _rollout(home, thread, text, day=("2026", "10", "09")):
    folder = home.joinpath("sessions", *day)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"rollout-2026-10-09T11-55-38-{thread}.jsonl"
    path.write_text(json.dumps({"type": "session_meta"}) + "\n"
                    + json.dumps({"type": "response_item", "text": text}) + "\n")
    return path


def test_find_thread_names_the_rollout_holding_the_first_prompt(tmp_path):
    a = "01a11e96-71c6-73b0-9c74-59d8cb290244"
    b = "01a11e91-c438-7210-824a-2de3bbfea86b"
    _rollout(tmp_path, a, "report to /runs/w1-a1/report.md")
    _rollout(tmp_path, b, "report to /runs/w2-b2/report.md")
    assert client.find_thread("/runs/w1-a1/report.md", since=0, home=tmp_path) == a
    assert client.find_thread("/runs/w9/report.md", since=0, home=tmp_path) is None


def test_find_thread_ignores_rollouts_older_than_since(tmp_path):
    path = _rollout(tmp_path, "01a11e96-71c6-73b0-9c74-59d8cb290244", "needle")
    os.utime(path, (1000, 1000))
    assert client.find_thread("needle", since=2000, home=tmp_path) is None


def test_find_thread_refuses_an_ambiguous_needle(tmp_path):
    _rollout(tmp_path, "01a11e96-71c6-73b0-9c74-59d8cb290244", "same")
    _rollout(tmp_path, "01a11e91-c438-7210-824a-2de3bbfea86b", "same")
    with pytest.raises(client.CodexOpsError):
        client.find_thread("same", since=0, home=tmp_path)


def test_queue_argv_targets_the_thread(tested):
    assert client.queue_argv("t-1", "next step") == ["codex", "queue", "--thread", "t-1", "--message", "next step"]
    with pytest.raises(client.CodexOpsError):
        client.queue_argv("", "x")
