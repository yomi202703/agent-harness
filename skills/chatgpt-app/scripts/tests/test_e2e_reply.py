"""The real ChatGPT desktop app continues an issued conversation as sent
(`reply ID --prompt-file`, d-ah-20261013-210432, superseded by d-ah-20261019-215321; t-ah-20261013-210903).

Opt-in: runs only with CHATGPT_APP_E2E=1, through test_e2e_two_cases.py's
helpers and on the same terms (a real conversation on the owner's account,
sent as a caller does). Kept apart from that file so its acceptance keeps
fitting the 600-second alarm it runs under (finding 36:3).

One case, a rally in a conversation it first sends: a first reply of 5000
characters or more holding markdown, fenced code and backquotes, then a second
reply, whose guard must find that long reply's message id on the last rendered
user turn (arm_reply_guard; findings 25:4, 26:3, 28:2-28:4: live, its bubble's
text drops the backquotes and collapses). Each reply exits 0 printing the same
id, an exit 8 naming the rendered user turn fails the case as a guard that did
not arm, and the fetch returns exactly three turns, each prompt as trim leaves
it and each answered. A `SEND_PAUSE_S` pause comes before each send, the first
pacing it after any run just before it.

    CHATGPT_APP_E2E=1 python3 -m pytest -q -rs skills/chatgpt-app/scripts/tests/test_e2e_reply.py
"""
import os
import time

import pytest

from test_e2e_two_cases import ONE_WORD, SEND_PAUSE_S, _fetch, _note, _send

pytestmark = pytest.mark.skipif(
    os.environ.get("CHATGPT_APP_E2E") != "1",
    reason="real ChatGPT app end-to-end: set CHATGPT_APP_E2E=1 to send")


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
