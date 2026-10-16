"""The real ChatGPT desktop app stores the prompt sent (d-ah-20261014-133351).

Opt-in: runs only with CHATGPT_APP_E2E=1, since each case is a real
conversation on the owner's account on a signed-in managed instance. Each
case sends through ask.py as a caller does (client.py's --prompt-file, no
--port, no --show), then fetches the id it printed. A case passes only when
the send exits 0 with one id and the fetch returns a settled conversation
whose first prompt is exactly the prompt as JavaScript's trim leaves it (the
app stores prompt.trim(); reference/ui-contract.md) and whose reply is not
empty. Three cases, a pause before each later send to pace the app's reads:

1. a small prompt holding every content shape at once, with whitespace, a BOM
   and U+3000 around it: the 2026-10-13 defects (a link or backquotes stored
   escaped, and edge whitespace stored trimmed, both exit 9);
2. a prompt of 5000 characters or more, which the app takes another way;
3. a rally (`reply ID --prompt-file`, d-ah-20261013-210432;
   t-ah-20261013-210903) in a conversation the case first sends: a first
   reply of 5000 characters or more holding markdown, fenced code and
   backquotes, then a second reply, whose guard must find that long reply's
   message id on the last rendered user turn (arm_reply_guard; findings
   25:4, 26:3, 28:2-28:4: live, its bubble's text drops the backquotes and
   collapses). Each reply exits 0 printing the same id, an exit 8 naming the
   rendered user turn fails the case as a guard that did not arm, and the
   fetch returns
   exactly three turns, each prompt as trim leaves it and each answered.

Every send writes `e2e: <case> ...` past pytest's capture: the conversation
id, or the exit of a send that issued none, which is what a receipt names.

    CHATGPT_APP_E2E=1 python3 -m pytest -q -rs skills/chatgpt-app/scripts/tests/test_e2e_two_cases.py
"""
import json
import os
import subprocess
import sys
import time

import pytest

pytestmark = pytest.mark.skipif(
    os.environ.get("CHATGPT_APP_E2E") != "1",
    reason="real ChatGPT app end-to-end: set CHATGPT_APP_E2E=1 to send")

ASK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   "ask.py")
ONE_WORD = "Reply with the single word OK."
SEND_TIMEOUT = 200
FETCH_TIMEOUT = 60
FETCH_TRIES = 3
FETCH_EVERY_S = 10
SEND_PAUSE_S = 60
# The refusal arm_reply_guard gives when the page's last rendered user turn
# does not carry the saved last prompt's message id (ask.py).
GUARD_REFUSED = "the page's last rendered user turn is not the issued"

EVERY_SHAPE = (
    "## Context\n\n"
    "The tests `test_ask.py` and ``a `nested` one`` are described at "
    "https://example.com/docs/test_ask and in [the docs]"
    "(https://example.com/docs).\n\n\n"
    "### Lists\n\n"
    "- first item\n  - nested item\n* star item\n1. numbered item\n\n"
    "| name | value |\n|------|------:|\n| a    | 1     |\n\n"
    "```python\ndef double(x):\n\n    return x * 2\n```\n\n"
    "次の文を読んでください。「これはテストです。」全角スペース　と半角 スペース。\n\n"
    + ONE_WORD)
# Around it: what String.prototype.trim removes, so what the app stores.
EVERY_SHAPE_SENT = " \n﻿　" + EVERY_SHAPE + "　 \n"
LONG = ("Read the list below.\n\n" + "\n".join(
    f"Line {n:03d}: the quick brown fox jumps over the lazy dog, and "
    f"`item_{n}` stays as typed." for n in range(1, 81))
    + "\n\n" + ONE_WORD)


def _note(capsys, line):
    with capsys.disabled():
        print(f"\ne2e: {line}", flush=True)


def _ask(argv, timeout):
    return subprocess.run([sys.executable, ASK] + argv, capture_output=True,
                          text=True, timeout=timeout + 60)


def _send(capsys, name, prompt, tmp_path, reply_to=None):
    """The id one send printed; with `reply_to`, a reply to that issued id,
    which must print that same id. Any other outcome stops the run: exit 3
    needs the owner's sign-in and every other exit its NEXT line, never
    another send."""
    path = tmp_path / f"{name}.txt"
    path.write_bytes(prompt.encode("utf-8"))
    argv = ["--effort", "none", "--timeout", str(SEND_TIMEOUT),
            "--prompt-file", str(path)]
    if reply_to:
        argv = ["reply", reply_to] + argv
    started = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    try:
        done = _ask(argv, SEND_TIMEOUT)
    except subprocess.TimeoutExpired as exc:
        out = exc.stdout or b""
        out = out.decode("utf-8") if isinstance(out, bytes) else out
        _note(capsys, f"{name}: subprocess timeout (sent {started}); "
              f"printed {out.split() or 'no id'}")
        pytest.exit("send subprocess timed out; inspect its outcome before "
                    "sending again", returncode=1)
    ids = done.stdout.split()
    _note(capsys, f"{name}: exit {done.returncode}, ids {ids} (sent {started}, "
          f"{len(prompt)} characters)")
    if done.returncode == 0 and len(ids) == 1 and ids[0] == (reply_to or ids[0]):
        return ids[0]
    error = " | ".join(line for line in done.stderr.splitlines()
                       if line.startswith(("ERROR", "NEXT", "TIMEOUT")))
    if reply_to and done.returncode == 8 and GUARD_REFUSED in done.stderr:
        # Nothing was sent: the page's last user turn did not carry the saved
        # last prompt's id, so the reply guard did not arm. This case's failure.
        pytest.fail(f"{name}: the reply guard did not arm (exit 8); {error}")
    if done.returncode == 9:
        # The app stored a different prompt, or a reply was refused: this
        # case's own failure.
        pytest.fail(f"{name}: stored a different prompt or refused (exit 9); "
                    f"{error}")
    if done.returncode == 0:
        pytest.exit(f"{name}: printed {ids}, not the one id {reply_to or ''}; "
                    f"stopping sends", returncode=1)
    pytest.exit(f"{name}: send exit {done.returncode}; stopping sends; {error}",
                returncode=1)


def _fetch(conv):
    """The conversation; a fetch that cannot prove it settled yet exits 1."""
    for attempt in range(FETCH_TRIES):
        if attempt:
            time.sleep(FETCH_EVERY_S)
        done = _ask(["--timeout", str(FETCH_TIMEOUT), "fetch", conv],
                    FETCH_TIMEOUT)
        if done.returncode == 0:
            return json.loads(done.stdout)
    pytest.fail(f"fetch {conv} exited {done.returncode}: "
                f"{done.stderr.strip().splitlines()[-2:]}")


def _stored_as_sent(capsys, name, sent, stored, tmp_path):
    conv = _send(capsys, name, sent, tmp_path)
    got = _fetch(conv)
    assert got["conversation_id"] == conv and got["settled"] is True
    first = got["turns"][0]
    assert first["user"] == stored, (
        f"{name}: conversation {conv} stored a different prompt")
    assert isinstance(first["assistant"], str) and first["assistant"].strip()
    _note(capsys, f"{name}: fetched {conv}, prompt equal")


def test_a_prompt_with_every_shape_is_stored_as_sent(tmp_path, capsys):
    _stored_as_sent(capsys, "every_shape", EVERY_SHAPE_SENT, EVERY_SHAPE,
                    tmp_path)


def test_a_prompt_of_5000_characters_is_stored_as_sent(tmp_path, capsys):
    assert len(LONG) >= 5000
    time.sleep(SEND_PAUSE_S)
    _stored_as_sent(capsys, "long", LONG, LONG, tmp_path)


REPLY_FIRST = "Remember the word APPLE. " + ONE_WORD
# The rally's normal previous prompt: long, with markdown, fenced code and
# backquotes, whose rendered turn the second reply's guard must find by id.
LONG_REPLY = "# Material asked for\n\n" + "\n\n".join(
    f"## Section {n:02d}\n\n"
    f"The function `step_{n}` in ``a `nested` name`` is listed below; see "
    f"[the notes](https://example.com/notes/{n}).\n\n"
    f"- first point of `step_{n}`\n  - nested point\n* star point\n\n"
    f"| key | value |\n|-----|------:|\n| n   | {n}     |\n\n"
    f"```python\ndef step_{n}(x):\n\n    return x + {n}  # `kept`\n```"
    for n in range(1, 21)) + "\n\n" + ONE_WORD
REPLY = ("## More material\n\n`a_b` and ``a `nested` one`` at "
         "[the docs](https://example.com/a_b).\n\n"
         "全角スペース　と半角 スペース。\n\n" + ONE_WORD)
REPLY_SENT = " \n\ufeff\u3000" + REPLY + "\u3000 \n"


def test_a_reply_continues_the_issued_conversation_as_sent(tmp_path, capsys):
    assert len(LONG_REPLY) >= 5000
    assert "```" in LONG_REPLY and "``a `nested`" in LONG_REPLY
    time.sleep(SEND_PAUSE_S)
    conv = _send(capsys, "reply_first", REPLY_FIRST, tmp_path)
    time.sleep(SEND_PAUSE_S)
    assert _send(capsys, "reply_long", LONG_REPLY, tmp_path,
                 reply_to=conv) == conv
    time.sleep(SEND_PAUSE_S)
    # Exit 0 here means the guard armed on the long reply's rendered turn.
    assert _send(capsys, "reply", REPLY_SENT, tmp_path, reply_to=conv) == conv
    _note(capsys, "reply: the guard armed after the long reply")
    got = _fetch(conv)
    assert got["conversation_id"] == conv and got["settled"] is True
    assert [t["user"] for t in got["turns"]] == [
        REPLY_FIRST, LONG_REPLY, REPLY], (
        f"reply: conversation {conv} stored different turns")
    assert all(isinstance(t["assistant"], str) and t["assistant"].strip()
               for t in got["turns"])
    _note(capsys, f"reply: fetched {conv}, all three prompts equal")
