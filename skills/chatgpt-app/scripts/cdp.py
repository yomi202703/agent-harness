#!/usr/bin/env python3
"""Minimal dependency-free Chrome DevTools Protocol client for the ChatGPT app.

The ChatGPT desktop app (26.911, bundle id com.openai.codex) is a Chromium
shell: `Contents/MacOS/ChatGPT` is a small stub and the app lives in
`Codex Framework.framework` (Chromium 153, runtime name "owl"). Launched with
`--remote-debugging-port=<port>` it answers the ordinary CDP HTTP endpoints
(/json/version, /json/list) and every page is reachable over its WebSocket.

Its AppleScript dictionary is a copy of Chromium's and is not wired: `count
windows` returns 0 and `execute javascript` errors on window 1. Measured
2026-09-15. This client is the only route.

Three page targets exist once the app is up with one window. The chat window
is the one whose URL is exactly `app://-/index.html`; the two others carry a
query (`?initialRoute=/avatar-overlay` is the floating mascot,
`detached-window.html` is a side panel) and have no composer.

A window created from outside through `Target.createTarget` opens blank with no
preload. The app's own File > New Window does work, and each window is a
separate `app://-/index.html` target holding its own conversation, so
`chat_targets()` returns a list and a caller fans out over it (ask.py opens
them and locks one per caller). Measured 2026-09-19: two windows generated
replies at the same time, 70s wall against 117s for the same pair run one
after the other.
"""
import base64
import contextlib
import json
import os
import socket
import struct
import time
import urllib.request

PORT = int(os.environ.get("CHATGPT_APP_CDP_PORT", "9334"))
MAIN_URL = "app://-/index.html"


class CDPError(OSError):
    """An endpoint failed, with the port and route retained for the caller."""


def http_json(path, port=PORT):
    try:
        with urllib.request.urlopen(
                f"http://127.0.0.1:{port}{path}", timeout=5) as response:
            return json.load(response)
    except (OSError, ValueError) as exc:
        raise CDPError(f"CDP port {port} endpoint {path}: {exc}") from exc


def port_alive(port=PORT):
    try:
        http_json("/json/version", port)
        return True
    except Exception:
        return False


# A window opened straight onto one conversation keeps the route in its URL
# (ask.py open_conversation). It is still the chat window.
CONVERSATION_URL = MAIN_URL + "?initialRoute=%2Fc%2F"


def is_main_target(target):
    """True for the chat window; False for the mascot and side-panel pages."""
    url = target.get("url") or ""
    return target.get("type") == "page" and (
        url == MAIN_URL or url.startswith(CONVERSATION_URL))


def chat_targets(port=PORT):
    """Every chat window, ordered by target id so indices stay stable.

    /json/list reorders with activation; the id does not, so a caller that
    names a window by id (ask.py --window) keeps naming the same window.
    """
    return sorted((t for t in http_json("/json/list", port) if is_main_target(t)),
                  key=lambda t: t["id"])


def main_target(port=PORT):
    """Return the first chat window's CDP target, or None if there is none."""
    windows = chat_targets(port)
    return windows[0] if windows else None


def close_target(target_id, port=PORT):
    """Close one window (HTTP /json/close). True if the app accepted it."""
    try:
        with urllib.request.urlopen(
                f"http://127.0.0.1:{port}/json/close/{target_id}",
                timeout=5) as resp:
            return b"closing" in resp.read().lower()
    except Exception:
        return False


def activate_target(target_id, port=PORT):
    """Bring one window to the front, so a System Events click lands on it."""
    try:
        with urllib.request.urlopen(
                f"http://127.0.0.1:{port}/json/activate/{target_id}",
                timeout=5) as resp:
            resp.read()
        return True
    except Exception:
        return False


class WS:
    def __init__(self, url):
        assert url.startswith("ws://")
        hostport, path = url[5:].split("/", 1)
        self.path = "/" + path
        host, port = hostport.split(":")
        self.sock = socket.create_connection((host, int(port)))
        key = base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall((
            f"GET {self.path} HTTP/1.1\r\nHost: {hostport}\r\n"
            "Upgrade: websocket\r\nConnection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n"
        ).encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            buf += self.sock.recv(1)
        self._buf = b""
        self._id = 0
        # time.monotonic() past which a send or read raises TimeoutError;
        # None, the default, waits as long as the page takes (until()).
        self.deadline = None

    def _arm(self):
        """Bound the next socket call by the deadline, if one is set."""
        if self.deadline is None:
            return
        left = self.deadline - time.monotonic()
        if left <= 0:
            raise TimeoutError("the page did not answer before the deadline")
        self.sock.settimeout(left)

    @contextlib.contextmanager
    def until(self, deadline):
        """Every call inside ends by `deadline` (monotonic) or raises
        TimeoutError; the socket waits unbounded again afterwards. A frame
        cut short leaves the stream unreadable, so a caller that met the
        deadline drops this connection."""
        self.deadline = deadline
        try:
            yield self
        finally:
            self.deadline = None
            self.sock.settimeout(None)

    def _send_frame(self, data):
        data = data.encode()
        header = bytearray([0x81])
        ln = len(data)
        mask = os.urandom(4)
        if ln < 126:
            header.append(0x80 | ln)
        elif ln < 65536:
            header.append(0x80 | 126)
            header += struct.pack(">H", ln)
        else:
            header.append(0x80 | 127)
            header += struct.pack(">Q", ln)
        header += mask
        self._arm()
        self.sock.sendall(bytes(header) + bytes(
            b ^ mask[i % 4] for i, b in enumerate(data)))

    def _recv_frame(self):
        def rd(n):
            while len(self._buf) < n:
                self._arm()
                chunk = self.sock.recv(4096)
                if not chunk:
                    raise ConnectionError("CDP socket closed")
                self._buf += chunk
            out, self._buf = self._buf[:n], self._buf[n:]
            return out
        rd(1)
        b1 = rd(1)[0]
        ln = b1 & 0x7f
        if ln == 126:
            ln = struct.unpack(">H", rd(2))[0]
        elif ln == 127:
            ln = struct.unpack(">Q", rd(8))[0]
        return rd(ln).decode("utf-8", "replace")

    def cmd(self, method, params=None):
        self._id += 1
        self._send_frame(json.dumps(
            {"id": self._id, "method": method, "params": params or {}}))
        while True:
            self._arm()
            m = json.loads(self._recv_frame())
            if m.get("id") == self._id:
                return m

    def evaluate(self, expr, await_promise=True):
        r = self.cmd("Runtime.evaluate", {
            "expression": expr, "returnByValue": True,
            "awaitPromise": await_promise, "userGesture": True})
        res = r.get("result", {})
        if "exceptionDetails" in res:
            return {"error": str(res["exceptionDetails"])[:300]}
        return res.get("result", {}).get("value")

    def key(self, key, code, vk):
        for t in ("keyDown", "keyUp"):
            self.cmd("Input.dispatchKeyEvent",
                     {"type": t, "key": key, "code": code,
                      "windowsVirtualKeyCode": vk})


if __name__ == "__main__":
    print("port alive:", port_alive(),
          "| chat windows:", len(chat_targets()) if port_alive() else 0)
