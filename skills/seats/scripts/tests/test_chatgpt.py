"""The chatgpt launcher (d-ah-20260915-009, superseded by d-ah-20260918-001).

It differs from the other three runtimes in ways a reader could get wrong from
the code alone, and these tests pin each: it refuses any tool but `web`
before running anything; the schema travels inside the prompt and the answer
is the LAST balanced object in the reply; cost, session id and tokens are
absent instruments (None), never zero; and every call is serialised on one
lock because the app has one usable window.
"""
import json
import threading
import time

import pytest

import chatgpt
from worker import WorkerResult

SCHEMA = {
    "type": "object",
    "properties": {"findings": {"type": "array"}},
    "required": ["findings"],
}


def runner_returning(stdout, code=0, stderr="", meta=None):
    """Fake ask.py: writes the --meta file the way the real one does."""
    def run(cmd, timeout, cwd=None):
        meta_path = cmd[cmd.index("--meta") + 1]
        with open(meta_path, "w", encoding="utf-8") as handle:
            json.dump(meta if meta is not None else {"model": "5.6 High"},
                      handle)
        return code, stdout, stderr
    return run


def test_only_web_is_grantable():
    chatgpt.check_tools(["web"])
    chatgpt.check_tools(None)
    with pytest.raises(ValueError) as exc:
        chatgpt.check_tools(["read", "web"])
    assert "'read'" in str(exc.value)
    with pytest.raises(ValueError):
        chatgpt.run_chatgpt_worker("x", SCHEMA, "seats:x", tools=["grep"],
                                   runner=runner_returning("{}"))


def test_write_permission_is_refused_before_anything_runs():
    with pytest.raises(ValueError):
        chatgpt.run_chatgpt_worker("x", SCHEMA, "l", tools=["web"],
                                   permission="write",
                                   runner=runner_returning("{}"))


def test_command_starts_a_new_chat_and_carries_the_contract():
    cmd = chatgpt.build_command("the prompt", "/tmp/m.json", timeout=42,
                                ask="/x/ask.py")
    assert cmd[:2] == ["python3", "/x/ask.py"]
    assert "--new" in cmd
    assert cmd[cmd.index("--timeout") + 1] == "42"
    assert cmd[cmd.index("--meta") + 1] == "/tmp/m.json"
    assert cmd[-1] == "the prompt"
    assert "--temporary" not in cmd
    prompt = chatgpt.build_prompt("brief text", SCHEMA)
    assert prompt.startswith("brief text\n\nOUTPUT CONTRACT")
    assert json.dumps(SCHEMA) in prompt


def test_malformed_schema_is_a_caller_error_not_a_hole():
    with pytest.raises(ValueError):
        chatgpt.build_prompt("b", {"type": "object"})


def test_bare_json_reply_is_the_payload():
    res = chatgpt.run_chatgpt_worker(
        "b", SCHEMA, "seats:outside", tools=["web"],
        runner=runner_returning('{"findings": []}'))
    assert isinstance(res, WorkerResult)
    assert res.ok and res.payload == {"findings": []}
    assert res.cost_usd is None and res.session_id is None and res.tokens is None
    assert res.invocations == 1
    assert res.resolved_model == "chatgpt:5.6 High"


def test_last_balanced_object_wins_over_an_earlier_example():
    reply = ('Here is the shape: {"findings": "example"}\n'
             'json\nコピー\n{"findings": [{"assertion": null, "significance": '
             '"s", "confidence": 3, "kind": "k"}]}\n')
    res = chatgpt.run_chatgpt_worker("b", SCHEMA, "l", tools=["web"],
                                     runner=runner_returning(reply))
    assert res.ok
    assert res.payload["findings"][0]["kind"] == "k"


def test_a_wrapped_quote_inside_a_string_is_still_the_payload():
    """A raw newline inside a string literal must not cost the whole reply.

    A chat reply is composed text, not a serialiser's output: quoting a long
    passage wraps it, and the newline lands inside the string. Strict JSON
    forbids that, so both parse routes used to reject the object and a correct
    answer was reported as "no JSON object in reply". Measured on the
    doc-ops-skill loop, rounds 39-46: five outside-seat replies lost this way.
    """
    reply = ('{"findings": [{"assertion": null, "significance": "the docs say '
             '\n blocks with exit code 2", "confidence": 3, "kind": "k"}]}')
    res = chatgpt.run_chatgpt_worker("b", SCHEMA, "l", tools=["web"],
                                     runner=runner_returning(reply))
    assert res.ok, res.error
    assert res.payload["findings"][0]["significance"] == (
        "the docs say \n blocks with exit code 2")


def test_repair_leaves_a_reply_that_already_parses_alone():
    """The repaired text is a fallback, never a reinterpretation.

    Structural whitespace between tokens is outside every string literal, so a
    pretty-printed reply must come back byte-identical in value.
    """
    pretty = ('{\n  "findings": [\n    {"assertion": null,\n     '
              '"significance": "s",\n     "confidence": 3,\n     '
              '"kind": "k"}\n  ]\n}')
    assert chatgpt.extract_payload(pretty) == json.loads(pretty)
    assert chatgpt.escape_raw_controls(pretty) == pretty


def test_repair_does_not_lose_track_of_an_escaped_quote():
    """An escaped quote must not flip the in-string state.

    If it did, the scanner would read the rest of the object as prose and
    escape its structural newlines, destroying a reply that was already valid.
    """
    reply = '{"a": "he said \\"hi\\"", "b": "tail\n wrapped"}'
    assert chatgpt.extract_payload(reply) == {"a": 'he said "hi"',
                                              "b": "tail\n wrapped"}


def test_a_reply_with_no_object_is_still_a_hole_after_repair():
    """Repair must not manufacture a payload out of prose."""
    assert chatgpt.extract_payload("I could not find anything.") is None
    assert chatgpt.extract_payload("") is None


def test_prose_without_an_object_is_a_hole():
    res = chatgpt.run_chatgpt_worker("b", SCHEMA, "l", tools=["web"],
                                     runner=runner_returning("I could not."))
    assert not res.ok and res.payload is None
    assert "no JSON object" in res.error


def test_missing_required_key_is_a_hole():
    res = chatgpt.run_chatgpt_worker("b", SCHEMA, "l", tools=["web"],
                                     runner=runner_returning('{"other": 1}'))
    assert not res.ok and "findings" in res.error


def test_a_missing_key_carries_the_reply_it_was_missing_from():
    """The hole must be diagnosable from the landed round alone.

    stdout is not kept anywhere once the worker returns, so an error that named
    only the absent key left the next session with no way to tell an empty
    object from an answer filed under another name. Measured on the
    exsource-jev loop, round 24: one outside-seat hole with no evidence at all.
    """
    res = chatgpt.run_chatgpt_worker(
        "b", SCHEMA, "l", tools=["web"],
        runner=runner_returning('{"results": [{"kind": "k"}]}'))
    assert not res.ok
    assert "reply keys: results" in res.error
    assert '"kind": "k"' in res.error


def test_nonzero_exit_is_a_hole_carrying_stderr():
    res = chatgpt.run_chatgpt_worker(
        "b", SCHEMA, "l", tools=["web"],
        runner=runner_returning("", code=3, stderr="NOT_SIGNED_IN: ..."))
    assert not res.ok and "exit 3" in res.error and "NOT_SIGNED_IN" in res.error


def test_missing_meta_leaves_the_model_unknown():
    def run(cmd, timeout, cwd=None):
        return 0, '{"findings": []}', ""
    res = chatgpt.run_chatgpt_worker("b", SCHEMA, "l", tools=["web"], runner=run)
    assert res.ok and res.resolved_model is None


def test_missing_ask_script_is_a_hole_naming_the_env(monkeypatch):
    monkeypatch.setenv(chatgpt.ASK_ENV, "/nonexistent/ask.py")
    res = chatgpt.run_chatgpt_worker("b", SCHEMA, "l", tools=["web"])
    assert not res.ok
    assert "/nonexistent/ask.py" in res.error and chatgpt.ASK_ENV in res.error


def test_the_launcher_does_not_serialise_calls():
    """Two workers run at once: ask.py locks a window, the launcher does not.

    The old process-wide lock only ever covered one session, and the owner
    runs seats from several sessions at a time, so it bought nothing across
    them and cost a panel its wall-clock (d-ah-20260920-124227).
    """
    active = {"n": 0, "max": 0}
    guard = threading.Lock()

    def run(cmd, timeout, cwd=None):
        with guard:
            active["n"] += 1
            active["max"] = max(active["max"], active["n"])
        time.sleep(0.05)
        with guard:
            active["n"] -= 1
        meta_path = cmd[cmd.index("--meta") + 1]
        with open(meta_path, "w") as handle:
            json.dump({"model": "m"}, handle)
        return 0, '{"findings": []}', ""

    threads = [threading.Thread(
        target=chatgpt.run_chatgpt_worker,
        args=("b", SCHEMA, "l"), kwargs={"tools": ["web"], "runner": run})
        for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert active["max"] > 1


def test_resolved_model_carries_the_effort_when_meta_has_it(tmp_path):
    # 26.924 split the picker: the model is a menu radio, the effort a slider.
    res = chatgpt.run_chatgpt_worker(
        "b", SCHEMA, "l", tools=["web"],
        runner=runner_returning('{"findings": []}',
            meta={"model": "最新", "effort": "max"}))
    assert res.ok
    assert res.resolved_model == "chatgpt:最新/max"


def test_the_r43_envelope_is_repaired_and_both_findings_come_back():
    """r43: the seat answered, then broke its own JSON, and lost two findings.

    It quoted a man-page sentence containing ("="), whose unescaped double
    quotes closed the string early. Neither the raw nor the control-escaped
    source parsed, so parse_reply fell back to the last balanced object -- one
    finding on its own -- and the hole read "missing required keys: findings"
    over a reply whose findings array was right there in the window. It took a
    read of the live DOM to recover them.

    This test asserted that loss until 2026-10-02, when
    d-ah-20261002-115811 found the quote decidable from what follows it: a
    quote before `=` closes no string, because no JSON value may begin there.
    `escape_inner_quotes` now repairs it, so the envelope parses and both
    findings arrive, inner quotes intact. The decode-failure message the old
    assertion covered is kept alive by the test below, on the one shape that
    is still undecidable.
    """
    reply = (
        '{"findings":[{"assertion":{"type":"url_resolves","url":"u",'
        '"text":"the long option name ends with an equals sign ("="),'
        ' the argument is the text following"},"significance":"s1"},'
        '{"assertion":{"type":"url_resolves","url":"u2","text":"plain"},'
        '"significance":"s2"}]}'
    )
    res = chatgpt.run_chatgpt_worker("b", SCHEMA, "l", tools=["web"],
                                     runner=runner_returning(reply))
    assert res.ok, res.error
    assert len(res.payload["findings"]) == 2
    assert 'equals sign ("=")' in res.payload["findings"][0]["assertion"]["text"]


def test_a_quote_a_legal_token_follows_still_says_why_the_reply_did_not_parse():
    """The residual shape, and the reason it stays residual.

    `"he quoted "x", "y" and moved on"` puts a comma and a quote after the
    inner quote, which is exactly what a closed string followed by the next
    value looks like. Two readings parse the characters and nothing in the
    text chooses between them, so the repair declines and the hole must say
    where the decode failed rather than only which key was absent.
    """
    reply = (
        '{"findings":[{"assertion":{"type":"url_resolves","url":"u",'
        '"text":"he quoted "x", "y" and moved on"},"significance":"s1"},'
        '{"assertion":{"type":"url_resolves","url":"u2","text":"plain"},'
        '"significance":"s2"}]}'
    )
    res = chatgpt.run_chatgpt_worker("b", SCHEMA, "l", tools=["web"],
                                     runner=runner_returning(reply))
    assert not res.ok
    assert "findings" in res.error
    assert "whole reply did not parse" in res.error
    assert "as printed" in res.error and "col " in res.error


def test_a_reply_that_parsed_is_not_reported_as_a_decode_failure():
    # The clause exists to distinguish the two. An object that parsed and
    # simply lacks the key must not be described as unparseable.
    res = chatgpt.run_chatgpt_worker("b", SCHEMA, "l", tools=["web"],
                                     runner=runner_returning('{"other": 1}'))
    assert not res.ok and "findings" in res.error
    assert "did not parse" not in res.error


def test_decode_error_reports_a_reply_that_is_json_but_not_an_object():
    assert chatgpt._decode_error("[1, 2]").endswith("not an object")
    assert chatgpt._decode_error("") == "empty reply"
    assert chatgpt._decode_error('{"findings": []}') is None


def test_a_timeout_records_how_much_reply_had_arrived():
    """The five 900s holes of this loop cannot be read without this.

    ask.py prints the partial text to stdout and "TIMEOUT after 900s" to
    stderr; the worker kept only stderr, so whether the model was mid-answer
    or had produced nothing at all was thrown away -- and that is the only
    thing distinguishing a long think at max effort from a dead generation.
    The length is recorded, not interpreted.
    """
    res = chatgpt.run_chatgpt_worker(
        "b", SCHEMA, "l", tools=["web"],
        runner=runner_returning("half an answer so far",
                                code=5, stderr="TIMEOUT after 900s"))
    assert not res.ok
    assert "TIMEOUT after 900s" in res.error
    assert "partial reply 21 chars" in res.error
    assert "half an answer so far" in res.error


def test_a_timeout_with_nothing_generated_says_so():
    res = chatgpt.run_chatgpt_worker(
        "b", SCHEMA, "l", tools=["web"],
        runner=runner_returning("", code=5, stderr="TIMEOUT after 900s"))
    assert not res.ok and "no partial reply on stdout" in res.error
