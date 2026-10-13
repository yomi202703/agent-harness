"""End to end against the real ChatGPT desktop app (d-ah-20261013-223844).

Opt-in: runs only with CHATGPT_APP_E2E=1 and is skipped otherwise, since every
case is a real conversation on the owner's account and needs a signed-in
managed instance. Each case sends through ask.py exactly as a caller does
(no --port, no --show: a managed instance only, never the owner's own app),
then fetches the id the send printed. A case passes only when the send exits
0 with one id, and the fetch of that id returns a settled conversation whose
first prompt is exactly the prompt sent and whose reply is not empty. Nothing
here normalises the stored prompt; edge cases name the exact text ask.py
must trim to before insertion.

Every case writes `e2e: <case> ...` to the terminal, captured or not: the
conversation id, or the time and exit of a send that issued none, which is
what a receipt of the run names.

    CHATGPT_APP_E2E=1 python3 -m pytest -q -rs skills/chatgpt-app/scripts/tests/test_e2e_real_app.py

The prompts are short and ask for one word, so a case costs one quick
conversation; the large case is tens of KB. The app stores `prompt.trim()`
(reference/ui-contract.md), so ask.py applies that trim before sending.
"""
import json
import os
import subprocess
import sys
import time

import pytest

pytestmark = pytest.mark.skipif(
    os.environ.get("CHATGPT_APP_E2E") != "1",
    reason="real ChatGPT app end-to-end suite: set CHATGPT_APP_E2E=1 to send")

ASK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   "ask.py")
ONE_WORD = "Reply with the single word OK."
SEND_TIMEOUT = 300
LARGE_TIMEOUT = 900
FETCH_TRIES = 6
FETCH_EVERY_S = 10
# Five graph/status reads per send check and another five per fetch. Leave
# a full minute between cases to avoid bursting the app's conversation route.
SEND_PAUSE_S = 60


@pytest.fixture(scope="module")
def send_pacer():
    return {"first": True}


@pytest.fixture(autouse=True)
def pace_cases(send_pacer):
    if not send_pacer["first"]:
        time.sleep(SEND_PAUSE_S)
    send_pacer["first"] = False


def _large():
    """About 40 KB of plain numbered lines, nothing private in them."""
    lines = [f"Line {n:04d}: the quick brown fox jumps over the lazy dog, "
             f"and `item_{n}` stays as typed." for n in range(1, 501)]
    return "Read the list below.\n\n" + "\n".join(lines) + "\n\n" + ONE_WORD


CASES = {
    # The shape of the exit 9 of 2026-10-13: markdown headings, backquoted
    # test names and a link, which the composer used to store through a
    # markdown serializer (escaped backquotes, the URL made a link).
    "headings_argv": (
        "## Context\n\nThe tests `test_ask.py` and `test_client.py` are "
        "described at https://example.com/docs/test_ask.\n\n## Request\n\n"
        + ONE_WORD, "argv"),
    "headings_file": (
        "## Context\n\nThe tests `test_ask.py` and `test_client.py` are "
        "described at [the docs](https://example.com/docs/test_ask).\n\n"
        "### Request\n\n" + ONE_WORD, "file"),
    "inline_backquotes": (
        "Names: `ask.py`, `fetch`, ``a `nested` one``, and a lone ` mark.\n"
        + ONE_WORD, "argv"),
    "fenced_code": (
        "```python\ndef double(x):\n    return x * 2\n\n\nprint(double(2))\n"
        "```\n" + ONE_WORD, "file"),
    "bullet_list": (
        "- first item\n- second item\n  - nested item\n* star item\n"
        "1. numbered item\n" + ONE_WORD, "argv"),
    "table": (
        "| name | value |\n|------|------:|\n| a    | 1     |\n| b    | 2     |\n"
        + ONE_WORD, "file"),
    "japanese": (
        "次の文を読んでください。「これはテストです。」\n全角スペース　と半角 スペース。\n"
        + ONE_WORD, "argv"),
    "large_file": (_large(), "file"),
    "newline_file": (ONE_WORD + "\n", "file"),
    "spaces_argv": ("  " + ONE_WORD + "  ", "argv"),
    "bom_ideographic_file": ("\ufeff\u3000" + ONE_WORD + "\u3000", "file"),
}
EXPECTED = {name: prompt for name, (prompt, _route) in CASES.items()}
EXPECTED.update(newline_file=ONE_WORD, spaces_argv=ONE_WORD,
                bom_ideographic_file=ONE_WORD)


def _note(capsys, line):
    # Past pytest's capture, fd level included: the ids are the run's record.
    with capsys.disabled():
        print(f"\ne2e: {line}", flush=True)


def _ask(argv, timeout):
    return subprocess.run([sys.executable, ASK] + argv, capture_output=True,
                          text=True, timeout=timeout + 120)


def _send(capsys, name, prompt, route, tmp_path):
    timeout = LARGE_TIMEOUT if len(prompt) > 10000 else SEND_TIMEOUT
    argv = ["--effort", "none", "--timeout", str(timeout)]
    if route == "file":
        path = tmp_path / f"{name}.txt"
        path.write_bytes(prompt.encode("utf-8"))
        argv += ["--prompt-file", str(path)]
    else:
        argv.append(prompt)
    started = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    try:
        done = _ask(argv, timeout)
    except subprocess.TimeoutExpired as exc:
        out = exc.stdout or ""
        if isinstance(out, bytes):
            out = out.decode("utf-8")
        for conv in out.split():
            _note(capsys, f"{name} conversation {conv} (sent {started}, {route}; "
                  "subprocess timeout)")
        _note(capsys, f"{name} {'id printed' if out.split() else 'no id'}: "
              f"subprocess timeout (sent {started}, {route}); stopping sends")
        pytest.exit("send subprocess timed out; inspect its outcome before "
                    "sending again", returncode=1)
    ids = done.stdout.split()
    for conv in ids:
        _note(capsys, f"{name} conversation {conv} (sent {started}, {route}, "
              f"{len(prompt.encode())} bytes, exit {done.returncode})")
    if done.returncode == 0 and len(ids) == 1:
        return ids[0]
    error = [line for line in done.stderr.splitlines()
             if line.startswith(("ERROR", "NEXT", "TIMEOUT"))]
    _note(capsys, f"{name} {'id printed' if ids else 'no id'}: "
          f"exit {done.returncode} (sent {started}, {route}); "
          + " | ".join(error))
    # In particular exit 3 requires the owner's sign-in, never another send.
    # Other nonzero exits also carry a NEXT instruction before another send.
    pytest.exit(f"{name}: send exit {done.returncode}; stopping sends; "
                f"{' | '.join(error)}", returncode=1)


def _fetch(conv):
    """The fetched conversation. A fetch that cannot yet prove it settled
    exits 1 with nothing on stdout; it is asked again a few times."""
    for attempt in range(FETCH_TRIES):
        if attempt:
            time.sleep(FETCH_EVERY_S)
        done = _ask(["fetch", conv], SEND_TIMEOUT)
        if done.returncode == 0:
            return json.loads(done.stdout)
    pytest.fail(f"fetch {conv} exited {done.returncode}: "
                f"{done.stderr.strip().splitlines()[-2:]}")


@pytest.mark.parametrize("name", list(CASES))
def test_the_stored_prompt_is_the_prompt_sent(name, tmp_path, capsys):
    prompt, route = CASES[name]
    conv = _send(capsys, name, prompt, route, tmp_path)
    got = _fetch(conv)
    assert got["conversation_id"] == conv and got["settled"] is True
    first = got["turns"][0]
    assert first["user"] == EXPECTED[name], (
        f"{name}: conversation {conv} stored a different prompt")
    assert isinstance(first["assistant"], str) and first["assistant"].strip()
    _note(capsys, f"{name} fetched {conv}: prompt equal, reply "
          f"{first['assistant'][:40]!r}")
