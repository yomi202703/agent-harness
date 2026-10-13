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


def test_send_is_a_new_chat_with_meta_and_default_effort(tmp_path):
    meta = str(tmp_path / "m.json")
    cmd = client.send_command("p", meta, 42, ask="/x/ask.py", python="python3")
    assert cmd == ["python3", "/x/ask.py", "--timeout", "42", "--meta", meta,
                   "--prompt-file", meta + ".prompt"]
    assert "--effort" in client.send_command("p", meta, 1, effort="high")
    for gone in ("--new", "--continue", "--temporary", "--window"):
        assert gone not in cmd


def test_fetch_takes_the_id_alone():
    assert client.fetch_command("c-1", ask="/x/ask.py", python="python3") == [
        "python3", "/x/ask.py", "fetch", "c-1"]


def test_a_send_yields_one_id_or_none():
    assert client.conversation_id("c-1\n") == "c-1"
    assert client.conversation_id("") is None
    assert client.conversation_id("c-1\nc-2\n") is None
    assert client.conversation_id("the reply text") is None


def test_the_latest_reply_is_the_conversations_last_answer():
    fetched = client.read_fetch(json.dumps({"conversation_id": "c-1", "turns": [
        {"user": "q", "assistant": '{"findings": []}'},
        {"user": "owner", "assistant": ""}], "settled": True}))
    assert client.latest_reply(fetched) == '{"findings": []}'
    assert client.read_fetch("not json") is None
    assert client.latest_reply(None) == ""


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


def test_unescaped_quote_before_a_comma_is_resolved_by_what_follows_it():
    """A seat refuted the claim that nothing could resolve this, on 2026-10-02.

    In valid JSON a comma after a closing quote is followed by the next member
    or element, so a comma followed by something that cannot begin one says the
    quote was inside the string. The earlier version of this test asserted the
    opposite and passed, because the repair agreed with the claim.
    """
    assert client.parse_reply('{"a": "see "x", y"}') == {"a": 'see "x", y'}


def test_unescaped_quote_before_a_comma_and_a_legal_token_stays_undecidable():
    """What is left after the refutation: both readings are legal here."""
    for reply in ('{"a": "see "x", "y"}', '{"a": "see "x", 1"}',
                  '{"a": "see "x", [1]"}'):
        assert client.parse_reply(reply) is None, reply


def test_unescaped_quote_repair_leaves_prose_outside_the_object_alone():
    """A seat refuted this on 2026-10-02 against exactly this reply.

    The repair tracked in-string from the first character, so a quote in the
    prose before the object opened a string that was never closed, and every
    structural quote after it was escaped as content -- the object's own
    `"findings"` key included.
    """
    reply = 'He said "ok". Here is the answer:\n{"findings": []}'
    assert client.parse_reply(reply) == {"findings": []}
    assert client.escape_inner_quotes('He said "ok". {"a": "b"}') == (
        'He said "ok". {"a": "b"}')


def test_a_comma_inside_a_string_is_not_read_as_a_closer():
    assert client.parse_reply('{"a": "b,c"}') == {"a": "b,c"}
    assert client.parse_reply('{"a": ["x", 1, true]}') == {"a": ["x", 1, True]}


# --- the prompt travels in a file, never in argv (2026-10-13) ----------------

def test_the_prompt_is_a_file_beside_meta_and_never_an_argument(tmp_path):
    meta = tmp_path / "meta.json"
    prompt = "line one\n\n  ü and a trailing newline\n"
    cmd = client.send_command(prompt, meta, 60)
    path = cmd[cmd.index("--prompt-file") + 1]
    assert path == client.prompt_path_for(meta)
    with open(path, "rb") as handle:
        assert handle.read() == prompt.encode()
    assert os.stat(path).st_mode & 0o777 == 0o600
    assert prompt not in cmd


def test_reusing_a_prompt_file_restricts_its_permissions_before_writing(
        tmp_path, monkeypatch):
    meta = tmp_path / "meta.json"
    path = tmp_path / "meta.json.prompt"
    path.write_text("old prompt")
    path.chmod(0o644)
    real_fdopen = client.os.fdopen

    def owner_only_fdopen(fd, *args, **kwargs):
        assert os.fstat(fd).st_mode & 0o777 == 0o600
        return real_fdopen(fd, *args, **kwargs)

    monkeypatch.setattr(client.os, "fdopen", owner_only_fdopen)
    client.send_command("replacement prompt", meta, 60)
    assert path.read_text() == "replacement prompt"
    assert path.stat().st_mode & 0o777 == 0o600


def test_a_send_above_the_argv_limit_starts(tmp_path):
    # The R2 outside check's material was 1778257 bytes: as an argument it
    # failed with E2BIG before ask.py ran. A stand-in ask.py reads the
    # prompt the way the argv names it and reports its size and digest.
    import hashlib
    import subprocess
    stub = tmp_path / "ask.py"
    stub.write_text(
        "import hashlib, sys\n"
        "a = sys.argv[1:]\n"
        "data = (open(a[a.index('--prompt-file') + 1], 'rb').read()\n"
        "        if '--prompt-file' in a else a[-1].encode())\n"
        "print(len(data), hashlib.sha256(data).hexdigest())\n")
    prompt = "+ a diff line, 差分\n" * 90000
    assert len(prompt.encode()) > 1778257
    cmd = client.send_command(prompt, tmp_path / "meta.json", 60, ask=stub)
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.split() == [str(len(prompt.encode())),
                                   hashlib.sha256(prompt.encode()).hexdigest()]
