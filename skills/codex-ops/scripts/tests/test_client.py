"""The codex client other skills link to (d-ah-20260930-041326)."""
import json
import os
import shutil
import sys
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import client  # noqa: E402


def catalogue(models=None):
    models = models if models is not None else [
        {"slug": client.MODEL, "multi_agent_version": "v2",
         "multi_agent_reasoning_effort": "xhigh", "context_window": 272000},
        {"slug": "gpt-5.5", "context_window": 272000},
    ]
    return {"etag": "x", "models": models}


def test_pins_are_one_pair():
    assert client.MODEL == "gpt-6.1-sol"
    assert client.EFFORT == "medium"


def test_depth0_catalog_strips_multi_agent_and_is_content_addressed(tmp_path):
    cat = catalogue()
    one = client.depth0_catalog(catalog=cat, out_dir=tmp_path / "out")
    two = client.depth0_catalog(catalog=cat, out_dir=tmp_path / "out")
    assert one == two
    data = json.loads(one.read_text(encoding="utf-8"))
    for model in data["models"]:
        for key in client.MULTI_AGENT_KEYS:
            assert key not in model
    assert data["models"][0]["context_window"] == 272000
    assert cat["models"][0]["multi_agent_version"] == "v2"


def test_depth0_catalog_refuses_unknown_model_bad_binary_and_moved_format(tmp_path):
    with pytest.raises(client.CodexOpsError, match="not in the catalogue"):
        client.depth0_catalog(model="gpt-nope", catalog=catalogue(), out_dir=tmp_path)
    with pytest.raises(client.CodexOpsError, match="debug models"):
        client.depth0_catalog(bin=str(tmp_path / "no-codex"), out_dir=tmp_path)
    moved = catalogue([{"slug": client.MODEL}])
    with pytest.raises(client.CodexOpsError, match="unverified"):
        client.depth0_catalog(catalog=moved, out_dir=tmp_path)


def test_live_cache_still_carries_the_depth0_key():
    """The canary for d-ah-20260930-042117: skipped off this machine."""
    if shutil.which("codex") is None:
        pytest.skip("no codex on PATH")
    models = client.load_catalog()["models"]
    assert any(client.MULTI_AGENT_KEYS[0] in m for m in models)
    assert client.MODEL in {m.get("slug") for m in models}


def test_exec_command_fresh_form():
    cmd = client.exec_command("p", sandbox=client.READ_ONLY, catalog="/c.json",
                              cwd="/w", schema_path="/s.json",
                              last_message_path="/o.json")
    assert cmd[:4] == ["codex", "exec", "--sandbox", "read-only"]
    assert cmd[-1] == "p"
    assert ["-m", "gpt-6.1-sol"] == cmd[cmd.index("-m"):cmd.index("-m") + 2]
    assert "model_reasoning_effort=medium" in cmd
    assert "model_post_turn_compact_threshold_percent=90" in cmd
    assert 'model_catalog_json="/c.json"' in cmd
    assert cmd[cmd.index("--disable") + 1] == "multi_agent"
    assert cmd[cmd.index("-C") + 1] == "/w"
    assert cmd[cmd.index("--output-schema") + 1] == "/s.json"
    assert cmd[cmd.index("-o") + 1] == "/o.json"
    assert client.BYPASS_FLAG not in cmd


def test_exec_command_resume_form_has_no_sandbox_flag_and_no_cd():
    cmd = client.exec_command("p", sandbox=client.WORKSPACE_WRITE,
                              catalog="/c.json", cwd="/w", resume="t-1")
    assert cmd[:4] == ["codex", "exec", "resume", "t-1"]
    assert "--sandbox" not in cmd and "-C" not in cmd
    assert "sandbox_mode=workspace-write" in cmd


def test_exec_command_bypass():
    cmd = client.exec_command("p", sandbox=client.BYPASS, catalog="/c.json")
    assert client.BYPASS_FLAG in cmd and "--sandbox" not in cmd


def test_exec_command_refuses_missing_pins_catalog_and_bad_sandbox():
    with pytest.raises(client.CodexOpsError):
        client.exec_command("p", sandbox=client.READ_ONLY, catalog="/c", model="")
    with pytest.raises(client.CodexOpsError):
        client.exec_command("p", sandbox=client.READ_ONLY, catalog="/c", effort=None)
    with pytest.raises(client.CodexOpsError):
        client.exec_command("p", sandbox=client.READ_ONLY, catalog=None)
    with pytest.raises(client.CodexOpsError):
        client.exec_command("p", sandbox="danger-full-access", catalog="/c")
    with pytest.raises(client.CodexOpsError):
        client.exec_command("p", sandbox=client.READ_ONLY, catalog="/c",
                            compact_percent=150)


def test_tui_args_bypass_with_depth0():
    args = client.tui_args("/c.json", model="gpt-6.1-sol")
    assert args[:2] == ["-m", "gpt-6.1-sol"]
    assert args[-1] == client.BYPASS_FLAG
    assert 'model_catalog_json="/c.json"' in args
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
