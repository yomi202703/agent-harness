"""--timeout bounds the whole send, and a large prompt goes in as paste pieces
(t-ah-20261013-181921).

The deadline tests run the real ask.py over the real cdp.WS: the stand-in
window of test_new_conversation.py answers through a WebSocket peer on a
socketpair (no network), and the peer stops answering at one stage of the
send. Each send must end by --timeout with exit 5 and a NEXT line, say what
had been sent by then, and send the page nothing after the call that went
unanswered: no cleanup, no second click.
"""
import inspect
import json
import os
import socket
import struct
import sys
import threading
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import ask  # noqa: E402
import cdp  # noqa: E402
from test_new_conversation import PROMPT, app  # noqa: E402,F401

REAL_CONNECT = ask.connect
TIMEOUT = 2
# What the test allows past --timeout: thread start and a node step or two.
SLACK = 2.0


class Peer:
    """A DevTools WebSocket server for one stand-in page, on one socket.

    It answers every message the way the page answers ask.py's JavaScript,
    until `hang(js, peer)` is true for one; from then it answers nothing and
    keeps every later message in `after`. With `hang_handshake` it never
    completes the WebSocket upgrade."""

    def __init__(self, page, sock, hang, hang_handshake=False):
        self.page, self.sock, self.hang = page, sock, hang
        self.hang_handshake = hang_handshake
        self.hung = None
        self.after = []
        self.seen = []
        self.thread = threading.Thread(target=self.serve, daemon=True)
        self.thread.start()

    def read(self, n):
        out = b""
        while len(out) < n:
            chunk = self.sock.recv(n - len(out))
            if not chunk:
                raise ConnectionError("closed")
            out += chunk
        return out

    def frame(self):
        _b0, b1 = self.read(2)
        ln = b1 & 0x7f
        if ln == 126:
            ln = struct.unpack(">H", self.read(2))[0]
        elif ln == 127:
            ln = struct.unpack(">Q", self.read(8))[0]
        mask = self.read(4)
        data = self.read(ln)
        return bytes(b ^ mask[i % 4] for i, b in enumerate(data)).decode()

    def answer(self, message):
        data = json.dumps(message).encode()
        head = bytearray([0x81])
        if len(data) < 126:
            head.append(len(data))
        elif len(data) < 65536:
            head.append(126)
            head += struct.pack(">H", len(data))
        else:
            head.append(127)
            head += struct.pack(">Q", len(data))
        self.sock.sendall(bytes(head) + data)

    def serve(self):
        try:
            buf = b""
            while b"\r\n\r\n" not in buf:
                buf += self.read(1)
            if self.hang_handshake:
                self.hung = "handshake"
                while True:
                    self.after.append(self.read(1))
            self.sock.sendall(b"HTTP/1.1 101 Switching Protocols\r\n\r\n")
            while True:
                msg = json.loads(self.frame())
                js = msg.get("params", {}).get("expression", "")
                if self.hung:
                    self.after.append(msg["method"] + " " + js[:60])
                    continue
                self.seen.append(js)
                if self.hang(js, self):
                    self.hung = js[:60] or msg["method"]
                    continue
                if msg["method"] == "Runtime.evaluate":
                    value = self.page.evaluate(js)
                    self.answer({"id": msg["id"],
                                 "result": {"result": {"value": value}}})
                else:
                    self.page.cmd(msg["method"], msg.get("params"))
                    self.answer({"id": msg["id"], "result": {}})
        except (OSError, ValueError):
            pass


def _wire(app, monkeypatch, hang, hang_handshake=False):
    """ask.connect for real, its socket a socketpair to a Peer."""
    peers = []

    def create_connection(address, timeout=None, *args, **kwargs):
        ours, theirs = socket.socketpair()
        ours.settimeout(timeout)
        peers.append(Peer(app.page, theirs, hang, hang_handshake))
        return ours

    monkeypatch.setattr(cdp.socket, "create_connection", create_connection)
    monkeypatch.setattr(ask, "connect", REAL_CONNECT)
    monkeypatch.setattr(ask, "chat_targets", lambda port: (
        [{"id": "W1", "url": app.page.href,
          "webSocketDebuggerUrl": "ws://127.0.0.1:9/devtools/page/W1"}]
        if port == 9336 else []))
    return peers


def _send(argv, peers):
    """ask.run() in a thread, so a send that never ends fails the test
    instead of hanging it: past the allowance its peers are closed."""
    done = {}

    def go():
        old = sys.argv
        sys.argv = ["ask.py"] + argv
        try:
            done["rc"] = ask.run()
        finally:
            sys.argv = old
    started = time.monotonic()
    thread = threading.Thread(target=go, daemon=True)
    thread.start()
    thread.join(TIMEOUT + SLACK)
    took = time.monotonic() - started
    if thread.is_alive():
        for peer in peers:
            peer.sock.close()
        thread.join(10)
        pytest.fail(f"the send was still running {took:.1f} s after it "
                    f"started, with --timeout {TIMEOUT}")
    return done.get("rc"), took


def _state_read(n):
    """Hang on the n-th plain state read (1: the claim's, 2: the send's
    first, in its prepare stage)."""
    def hang(js, peer):
        if js != ask._js_state():
            return False
        peer.reads = getattr(peer, "reads", 0) + 1
        return peer.reads == n
    return hang


STAGES = {
    # stage: (where the page stops answering, what was sent by then)
    "claim": (_state_read(1), "nothing was sent"),
    "prepare": (_state_read(2), "nothing was sent"),
    "insert": (lambda js, p: "send_guard_insert: true" in js,
               "nothing was sent, but the composer may hold the prompt"),
    "click": (lambda js, p: "send_guard_send: true" in js,
              "the click may have sent the prompt, so it was not clicked "
              "again"),
    "register": (lambda js, p: "send_registered: true" in js,
                 "the click may have sent the prompt, so it was not clicked "
                 "again"),
    "reply": (lambda js, p: js == ask._js_state() and bool(p.page.typed),
              "the prompt was sent, but no id was issued"),
    "check": (lambda js, p: "Request.safeGet" in js,
              "the prompt was sent, but no id was issued"),
}


@pytest.mark.parametrize("stage", list(STAGES))
def test_a_page_that_stops_answering_ends_the_send_by_its_timeout(
        app, capsys, monkeypatch, stage):  # noqa: F811
    hang, what = STAGES[stage]
    peers = _wire(app, monkeypatch, hang)
    rc, took = _send(["--timeout", str(TIMEOUT), PROMPT], peers)
    captured = capsys.readouterr()
    assert rc == 5, captured.err
    assert took < TIMEOUT + SLACK
    assert captured.out == "" and app.issued() == []
    assert f"TIMEOUT after {TIMEOUT}s, in the send's {stage} stage; {what}" \
        in captured.err
    lines = captured.err.strip().splitlines()
    assert lines[-1].startswith("NEXT: ")
    assert "Name one prime" not in captured.err, "no prompt text on stderr"
    hung = [p for p in peers if p.hung]
    assert len(hung) == 1
    # Nothing is asked of the page after the call that went unanswered:
    # no abandon step, no disarm, no second click.
    assert hung[0].after == []
    assert sum("send_guard_send: true" in js for js in hung[0].seen) <= 1
    if stage in ("claim", "prepare", "insert"):
        assert app.page.typed == []
    if stage in ("insert", "click"):
        # The composer is left as the step left it; no cleanup was sent.
        assert not any("send_guard_abandon" in js for js in hung[0].seen)


def test_a_page_that_never_completes_the_handshake_ends_the_send(
        app, capsys, monkeypatch):  # noqa: F811
    peers = _wire(app, monkeypatch, lambda js, p: False, hang_handshake=True)
    rc, took = _send(["--timeout", str(TIMEOUT), PROMPT], peers)
    captured = capsys.readouterr()
    assert rc == 5 and took < TIMEOUT + SLACK, captured.err
    assert f"TIMEOUT after {TIMEOUT}s, in the send's claim stage; nothing " \
           f"was sent" in captured.err
    assert captured.err.strip().splitlines()[-1].startswith("NEXT: ")


def test_a_send_over_a_page_that_answers_still_completes(
        app, capsys, monkeypatch):  # noqa: F811
    peers = _wire(app, monkeypatch, lambda js, p: False)
    rc, _took = _send(["--timeout", "30", PROMPT], peers)
    captured = capsys.readouterr()
    assert rc == 0, captured.err
    assert captured.out == "c-0001\n" and app.page.typed == [PROMPT]


def test_each_stage_of_a_send_is_timed_on_stderr_without_its_text(
        app, capsys):  # noqa: F811
    assert ask.main([PROMPT]) == 0
    err = capsys.readouterr().err
    stages = [line.split()[2] for line in err.splitlines()
              if line.startswith("chatgpt-app: stage ")]
    assert stages == ["claim", "prepare", "insert", "click", "register",
                      "reply", "check"]
    for line in err.splitlines():
        if line.startswith("chatgpt-app: stage "):
            assert line.endswith(" s") and float(line.split()[3]) >= 0
    assert "prime" not in err


def test_a_check_still_waiting_at_the_deadline_ends_the_send(
        app, capsys, monkeypatch):  # noqa: F811
    # Between calls, not inside one: the server never reports the stream
    # COMPLETE, and each read takes 10 s of a 60 s send. Without the
    # deadline the check asks 30 times and refuses with exit 9.
    clock = [1000.0]
    monkeypatch.setattr(ask.time, "monotonic", lambda: clock[0])

    def streaming_server(page):
        page.account.streams[page.conv] = "IS_STREAMING"
        real = page.account.request

        def slow(route, conv):
            clock[0] += 10
            return real(route, conv)
        page.account.request = slow
    app.page.after_send = streaming_server
    monkeypatch.setattr(sys, "argv", ["ask.py", "--timeout", "60", PROMPT])
    assert ask.run() == 5
    captured = capsys.readouterr()
    assert "TIMEOUT after 60s, in the send's check stage; the prompt was " \
           "sent, but no id was issued" in captured.err
    assert captured.err.splitlines()[-1] == f"NEXT: {ask.NEXT_MOVE[5]}"
    assert app.issued() == [] and len(app.account.requests) < 30


def test_a_queue_for_a_busy_window_ends_at_the_timeout(
        app, capsys, monkeypatch):  # noqa: F811
    held = ask.WindowLock(9336, "W1")
    assert held.acquire()
    try:
        monkeypatch.setattr(sys, "argv", ["ask.py", "--timeout", "1",
                                          "--wait", "30", PROMPT])
        started = time.monotonic()
        assert ask.run() == 5
        assert time.monotonic() - started < 1 + SLACK
    finally:
        held.release()
    err = capsys.readouterr().err
    assert "TIMEOUT after 1s, in the send's claim stage; nothing was sent" \
        in err
    assert err.splitlines()[-1] == f"NEXT: {ask.TIMED_OUT['nothing'][1]}"
    assert app.page.typed == []


# --- insertion: paste pieces, avoiding a native edit per line ---------------

def _indented(size):
    """An indented file like the owner's (1,200,129 bytes, 2026-10-13)."""
    head = "Review this.\n"
    block = "    if value > 12:\n        return value  -  12\n"
    body = head + block * ((size - len(head)) // len(block))
    return body + "x" * (size - len(body.encode()))


def test_a_large_indented_prompt_goes_in_with_work_linear_in_its_lines(
        app, capsys, tmp_path):  # noqa: F811
    # page_steps.js charges execCommand('insertText') one walk of the
    # document per paragraph separator, as Chromium's per-line editing does
    # on a growing document, and a paste one parse. 51,070 lines: about
    # 1.3e9 units the old way, about 5e4 now.
    prompt = _indented(1200129)
    lines = prompt.count("\n") + 1
    path = tmp_path / "prompt.txt"
    path.write_bytes(prompt.encode())
    assert ask.main(["--timeout", "1500", "--prompt-file", str(path)]) == 0
    assert capsys.readouterr().out == "c-0001\n"
    assert app.page.typed == [prompt] and app.issued() == ["c-0001"]
    assert app.page.native <= 2 * lines, app.page.native


# Whitespace inside the prompt only: the app trims a prompt's ends
# (test_new_conversation.JS_TRIM). The markdown shapes are literal text in
# the plain-text composer, stored as typed (2026-10-13).
FIDELITY = ("Begin:\n  two leading spaces\nend  doubled  spaces \n\n\nafter "
            "two blank lines\n\ta tab, a literal no-break space and "
            "  mixed\n<b>&amp;</b> \"quoted\" &lt;\n\n"
            "## a heading, `code`, *stars*, [a](https://example.com/a_b)\n"
            "```\nfenced\n```\n| a | b |\n|---|---|\n- item\n日本語の行.")


def test_spaces_blank_lines_and_a_no_break_space_go_in_exactly(
        app, capsys):  # noqa: F811
    assert ask.main([FIDELITY]) == 0
    assert capsys.readouterr().out == "c-0001\n"
    assert app.page.inserted == [(None, FIDELITY)]
    assert app.page.typed == [FIDELITY]
    assert app.account.conversations["c-0001"][0]["user"] == FIDELITY


def test_the_paste_is_text_plain_in_pieces_below_the_attachment_size(
        app, capsys):  # noqa: F811
    # In plain-text mode the app's paste handler ignores a paste with no
    # text/plain, and turns one of 5000 units or more into a "Pasted text"
    # attachment (page_steps.js). 12,001 characters go in as pieces of at
    # most PASTE_CHUNK, the composer holding them as one text.
    source = inspect.getsource(ask.insert_prompt)
    body = source.split('"""', 2)[2]
    assert "setData('text/plain'" in body and "text/html" not in body
    assert "execCommand('insertText', false" not in source
    assert ask.PASTE_CHUNK < 5000
    prompt = ("0123456789" * 1200) + "."
    assert ask.main([prompt]) == 0
    assert capsys.readouterr().out == "c-0001\n"
    assert app.page.attached == []
    assert list(map(len, app.page.pastes)) == [4000, 4000, 4000, 1]
    assert app.page.inserted == [(None, prompt)]
    assert app.account.conversations["c-0001"][0]["user"] == prompt


def test_a_piece_never_splits_a_surrogate_pair(app, capsys):  # noqa: F811
    # An astral character across a piece boundary would paste two lone
    # surrogates; the boundary moves back one unit instead.
    prompt = "x" * (ask.PASTE_CHUNK - 1) + "\U0001F600" + "y" * 10
    assert ask.main([prompt]) == 0
    assert capsys.readouterr().out == "c-0001\n"
    assert app.page.inserted == [(None, prompt)]
    assert app.page.pastes == ["x" * (ask.PASTE_CHUNK - 1), "\U0001F600" + "y" * 10]


def test_a_single_paste_of_the_whole_prompt_would_become_an_attachment(
        app, capsys, monkeypatch):  # noqa: F811
    # The stand-in holds the app's limit: one paste of 5000 units is not
    # composer text, so the composer stays empty and nothing is sent.
    monkeypatch.setattr(ask, "PASTE_CHUNK", 10**6)
    rc = ask.main(["z" * 5000])
    captured = capsys.readouterr()
    assert rc == 8 and "did not take the prompt exactly" in captured.err
    assert app.page.attached == [5000] and app.page.typed == []


@pytest.mark.parametrize("change", ["route", "composer", "document", "selection"])
def test_each_piece_reproves_the_page_and_selection_before_the_next_paste(
        app, capsys, change):  # noqa: F811
    prompt = "x" * ask.PASTE_CHUNK + "must not be pasted"
    def changed(page):
        if change == "route":
            page.href = cdp.MAIN_URL + "?elsewhere"
        elif change == "composer":
            page.composer_el = "replacement"
        elif change == "document":
            page.guard = None
        else:
            page.other_editor = "owner text"
            page.selection_to = "other"
    app.page.after_paste = changed
    assert ask.main([prompt]) == 8
    assert capsys.readouterr().out == ""
    assert app.page.inserted == [(None, "x" * ask.PASTE_CHUNK)]
    assert app.page.typed == [] and app.issued() == []
    if change == "selection":
        assert app.page.other_editor == "owner text"


# --- cdp: one deadline over every call --------------------------------------

def _silent():
    ours, theirs = socket.socketpair()
    ws = cdp.WS.__new__(cdp.WS)
    ws.sock, ws._buf, ws._id, ws.path = ours, b"", 0, "/p"
    ws.deadline, ws.timed_out = None, False
    return ws, theirs


def test_a_process_deadline_bounds_a_call_and_drops_its_connection():
    ws, peer = _silent()
    try:
        started = time.monotonic()
        with cdp.bounded(started + 0.2):
            with pytest.raises(TimeoutError):
                ws.evaluate("1")
        assert time.monotonic() - started < 1
        assert ws.timed_out and ws.sock.fileno() == -1
        with pytest.raises(TimeoutError):
            ws.evaluate("1")
        assert cdp._bound is None
    finally:
        peer.close()


def test_an_inner_deadline_cannot_outlast_the_outer_one():
    ws, peer = _silent()
    try:
        started = time.monotonic()
        with cdp.bounded(started + 0.2):
            with ws.until(started + 60):
                with pytest.raises(TimeoutError):
                    ws.evaluate("1")
        assert time.monotonic() - started < 1
    finally:
        peer.close()


def test_an_http_endpoint_call_is_bounded_by_the_deadline(monkeypatch):
    asked = []

    def urlopen(url, timeout=None):
        asked.append(timeout)
        raise OSError("refused")
    monkeypatch.setattr(cdp, "_http_open", urlopen)
    with cdp.bounded(time.monotonic() + 1):
        with pytest.raises(cdp.CDPError):
            cdp.http_json("/json/list", 9)
    assert asked and asked[0] <= 1
    with cdp.bounded(time.monotonic() - 1):
        with pytest.raises(cdp.CDPError):
            cdp.http_json("/json/list", 9)
    assert len(asked) == 1, "past the deadline no request is made"
