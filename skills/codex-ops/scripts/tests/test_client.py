"""The codex client other skills link to (d-ah-20260930-041326)."""
import json
import os
import shutil
import sys
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import client  # noqa: E402


def test_pins_are_one_pair():
    assert client.MODEL == "gpt-6.1-sol"
    assert client.EFFORT == "medium"


def fake_codex(tmp_path, out, code=0):
    path = tmp_path / "codex"
    path.write_text(f"#!/bin/sh\necho '{out}'\nexit {code}\n", encoding="utf-8")
    path.chmod(0o755)
    return str(path)


def test_check_version_accepts_the_tested_minor_and_caches(tmp_path):
    client._VERSIONS.clear()
    bin = fake_codex(tmp_path, "codex-cli 0.159.4")
    assert client.check_version(bin) == "0.159.4"
    os.remove(bin)
    assert client.check_version(bin) == "0.159.4"


def test_check_version_refuses_other_versions_and_broken_binaries(tmp_path):
    client._VERSIONS.clear()
    with pytest.raises(client.CodexOpsError, match="untested"):
        client.check_version(fake_codex(tmp_path, "codex-cli 0.158.0"))
    client._VERSIONS.clear()
    (tmp_path / "codex").unlink()
    with pytest.raises(client.CodexOpsError, match="exit 3"):
        client.check_version(fake_codex(tmp_path, "boom", code=3))
    with pytest.raises(client.CodexOpsError, match="failed"):
        client.check_version(str(tmp_path / "missing"))


def test_live_codex_is_the_tested_version():
    """The canary: skipped off this machine."""
    if shutil.which("codex") is None:
        pytest.skip("no codex on PATH")
    client._VERSIONS.clear()
    assert client.check_version()


def test_exec_command_fresh_form():
    cmd = client.exec_command("p", sandbox=client.READ_ONLY, cwd="/w", schema_path="/s.json",
                              last_message_path="/o.json")
    assert cmd[:4] == ["codex", "exec", "--sandbox", "read-only"]
    assert cmd[-1] == "p"
    assert ["-m", "gpt-6.1-sol"] == cmd[cmd.index("-m"):cmd.index("-m") + 2]
    assert "model_reasoning_effort=medium" in cmd
    assert "model_post_turn_compact_threshold_percent=90" in cmd
    assert "agents.enabled=false" in cmd
    i = cmd.index("agents.enabled=false")
    assert cmd[i - 1:i + 5] == list(client.DEPTH0_ARGS)
    assert cmd[cmd.index("-C") + 1] == "/w"
    assert cmd[cmd.index("--output-schema") + 1] == "/s.json"
    assert cmd[cmd.index("-o") + 1] == "/o.json"
    assert client.BYPASS_FLAG not in cmd


def test_exec_command_resume_form_has_no_sandbox_flag_and_no_cd():
    cmd = client.exec_command("p", sandbox=client.WORKSPACE_WRITE,
                              cwd="/w", resume="t-1")
    assert cmd[:4] == ["codex", "exec", "resume", "t-1"]
    assert "--sandbox" not in cmd and "-C" not in cmd
    assert "sandbox_mode=workspace-write" in cmd
    # The override beats the version the resumed thread recorded.
    assert "agents.enabled=false" in cmd


def test_exec_command_bypass():
    cmd = client.exec_command("p", sandbox=client.BYPASS)
    assert client.BYPASS_FLAG in cmd and "--sandbox" not in cmd


def test_exec_command_refuses_missing_pins_and_bad_sandbox():
    with pytest.raises(client.CodexOpsError):
        client.exec_command("p", sandbox=client.READ_ONLY, model="")
    with pytest.raises(client.CodexOpsError):
        client.exec_command("p", sandbox=client.READ_ONLY, effort=None)
    with pytest.raises(client.CodexOpsError):
        client.exec_command("p", sandbox="danger-full-access")
    with pytest.raises(client.CodexOpsError):
        client.exec_command("p", sandbox=client.READ_ONLY, compact_percent=150)


def test_tui_args_bypass_with_depth0():
    args = client.tui_args(model="gpt-6.1-sol")
    assert args[:2] == ["-m", "gpt-6.1-sol"]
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


STREAM = "\n".join([
    json.dumps({"type": "thread.started", "thread_id": "t-9"}),
    "not json",
    json.dumps({"type": "item.completed", "item": {"type": "agent_message", "text": "one"}}),
    json.dumps({"type": "item.completed", "item": {"type": "agent_message", "text": "two x"}}),
    json.dumps({"type": "turn.completed", "usage": {"input_tokens": 5}}),
])


def test_stream_reading():
    assert client.parse_events(STREAM) == ("t-9", None)
    assert client.last_agent_message(STREAM) == "two x"
    assert client.turn_usages(STREAM) == [{"input_tokens": 5}]
    failed = STREAM + "\n" + json.dumps({"type": "turn.failed", "error": {"message": "boom"}})
    assert client.parse_events(failed) == ("t-9", "boom")


def test_error_event_followed_by_completion_is_not_a_failure():
    retry = json.dumps({"type": "error", "message": "Reconnecting... 1/5"})
    done = json.dumps({"type": "turn.completed", "usage": {}})
    assert client.parse_events(retry + "\n" + done) == (None, None)
    assert client.parse_events(done + "\n" + retry) == (None, "Reconnecting... 1/5")


def test_hole_names_usage_limit_and_skips_stdin_notice():
    assert client.hole(0, STREAM) is None
    err = "Reading additional input from stdin...\nYou've hit your usage limit. Visit ..."
    assert client.hole(1, "", err).startswith("usage-limit:")
    assert client.hole(2, "", "Reading additional input from stdin...\nbad flag") == "exit 2: bad flag"


def test_read_last_message(tmp_path):
    path = tmp_path / "o.json"
    with pytest.raises(client.CodexOpsError, match="no last message"):
        client.read_last_message(path)
    path.write_text('{"k": 1}', encoding="utf-8")
    assert client.read_last_message(path) == {"k": 1}
    path.write_text("nope", encoding="utf-8")
    with pytest.raises(client.CodexOpsError, match="not JSON"):
        client.read_last_message(path)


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
    # Transitive: grill-exec reaches codex through herdr-ops.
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
