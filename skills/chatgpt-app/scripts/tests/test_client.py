"""The client other skills link to (d-ah-20260930-020741)."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import client  # noqa: E402


def test_ask_is_the_sibling_ask_py_even_through_a_link(tmp_path):
    link = tmp_path / "chatgpt_client.py"
    link.symlink_to(os.path.realpath(client.__file__))
    assert os.path.dirname(client.ASK) == os.path.dirname(os.path.realpath(client.__file__))
    assert os.path.isfile(client.ASK)


def test_command_is_a_new_chat_with_meta_and_default_effort():
    cmd = client.command("p", "/m.json", 42, ask="/x/ask.py", python="python3")
    assert cmd == ["python3", "/x/ask.py", "--new", "--timeout", "42",
                   "--meta", "/m.json", "p"]
    assert "--effort" in client.command("p", "/m", 1, effort="high")
    assert "--temporary" not in cmd


def test_model_label_splits_model_and_effort():
    assert client.model_label({"model": "最新", "effort": "max"}) == "最新/max"
    assert client.model_label({"model": "5.6 High"}) == "5.6 High"
    assert client.model_label({"model": ""}) is None
    assert client.model_label(None) is None


def test_exit_one_never_tells_anyone_to_quit_the_app():
    assert "quit" not in client.exit_hole(1).lower()
    assert client.exit_hole(3) == "not signed in"
    assert client.exit_hole(5, "TIMEOUT after 9s").endswith("TIMEOUT after 9s")


def test_escape_keeps_a_wrapped_quotation():
    reply = '{"quote": "line one\nline two"}'
    assert client.parse_reply(reply, repair="escape") == {"quote": "line one\nline two"}


def test_collapse_drops_link_and_chip_rendering():
    reply = '{"url": "\nhttps://example.com/a\n", "why": "text \nReddit\n more"}'
    assert client.parse_reply(reply, repair="collapse") == {
        "url": "https://example.com/a", "why": "text Reddit more"}


def test_valid_reply_is_never_reinterpreted():
    reply = json.dumps({"a": "x\\ny"}, indent=2)
    assert client.parse_reply(reply, repair="collapse") == json.loads(reply)


def test_fewest_missing_keys_wins_and_the_last_object_is_the_answer():
    reply = 'example {"findings": null} then {"findings": []}'
    missing = lambda c: [k for k in ("findings",) if c.get(k) is None]
    assert client.parse_reply(reply, missing=missing) == {"findings": []}
    assert client.parse_reply("no json here") is None


def test_unescaped_quote_inside_a_string_is_escaped_not_lost():
    reply = '{"significance": "the file says "nothing here" on line 3"}'
    assert client.parse_reply(reply) == {
        "significance": 'the file says "nothing here" on line 3'}


def test_unescaped_quote_and_a_raw_newline_together_are_the_measured_reply():
    """Both halves of the 2026-09-30 `outside` failure in one reply.

    The newline half was closed on 2026-09-30; the quote half broke the
    in-string tracking the newline repair depends on, so closing one without
    the other still lost the object.
    """
    reply = '{"findings": ["it says "no" here\nover two lines"]}'
    assert client.parse_reply(reply) == {
        "findings": ['it says "no" here\nover two lines']}


def test_unescaped_quote_repair_leaves_valid_json_identical():
    for reply in ('{"a": "b", "c": ["d", "e"]}', '{"a": "say \\"hi\\""}',
                  '{"a" : "b"}', '{"a": "", "b": 1}'):
        assert client.escape_inner_quotes(reply) == reply
        assert client.parse_reply(reply) == json.loads(reply)


def test_unescaped_quote_before_a_comma_is_the_case_no_rule_resolves():
    """Documented limit: the two readings are the same characters.

    `"see "x", y"` is either one string containing a quoted `x`, or a string
    ending at `x` followed by junk. The repair takes the second, because a
    quote before a comma is what a closing quote looks like.
    """
    assert client.parse_reply('{"a": "see "x", y"}') is None
