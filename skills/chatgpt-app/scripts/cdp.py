#!/usr/bin/env python3
"""Minimal dependency-free Chrome DevTools Protocol client for the ChatGPT app.

The ChatGPT desktop app (26.908, bundle id com.openai.chat) is an Electron
shell: `Contents/MacOS/ChatGPT` is a 72 KB stub and the app lives in
`Codex Framework.framework` (Chromium 152, runtime name "owl"). Launched with
`--remote-debugging-port=<port>` it answers the ordinary CDP HTTP endpoints
(/json/version, /json/list) and every page is reachable over its WebSocket.

Its AppleScript dictionary is a copy of Chromium's and is not wired: `count
windows` returns 0 and `execute javascript` errors on window 1. Measured
2026-09-15. This client is the only route.

Three page targets exist once the app is up. The chat window is the one whose
URL is exactly `app://-/index.html`; the two others carry a query
(`?initialRoute=/avatar-overlay` is the floating mascot, `detached-window.html`
is a side panel) and have no composer. A window created from outside through
`Target.createTarget` opens blank with no preload, so a caller cannot fan out by
opening windows: one app, one conversation at a time.
"""
import base64
import json
import os
import socket
import struct
import urllib.request

PORT = int(os.environ.get("CHATGPT_APP_CDP_PORT", "9334"))
MAIN_URL = "app://-/index.html"


def http_json(path, port=PORT):
    return json.load(urllib.request.urlopen(
        f"http://127.0.0.1:{port}{path}", timeout=5))


def port_alive(port=PORT):
    try:
        http_json("/json/version", port)
        return True
    except Exception:
        return False


def is_main_target(target):
    """True for the chat window; False for the mascot and side-panel pages."""
    return target.get("type") == "page" and target.get("url") == MAIN_URL


def main_target(port=PORT):
    """Return the chat window's CDP target, or None if the app has none open."""
    for t in http_json("/json/list", port):
        if is_main_target(t):
            return t
    return None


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
        self.sock.sendall(bytes(header) + bytes(
            b ^ mask[i % 4] for i, b in enumerate(data)))

    def _recv_frame(self):
        def rd(n):
            while len(self._buf) < n:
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

    def insert_text(self, text):
        """Insert text at the focused caret, the way a paste would."""
        self.cmd("Input.insertText", {"text": text})

    def key(self, key, code, vk):
        for t in ("keyDown", "keyUp"):
            self.cmd("Input.dispatchKeyEvent",
                     {"type": t, "key": key, "code": code,
                      "windowsVirtualKeyCode": vk})


if __name__ == "__main__":
    print("port alive:", port_alive(), "| main target:", bool(main_target()))
