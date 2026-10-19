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
`chat_targets()` returns a list and a caller fans out over it (ask.py locks
one per caller). Measured 2026-09-19: two windows generated replies at the
same time, 70s wall against 117s for the same pair run one after the other.
ask.py never opens a native window on a managed instance, since the menu
action can take keyboard focus; it reuses windows through CDP, starts another
instance within the cap, or waits.
"""
import base64
import contextlib
import http.client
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


class SendDeadline(BaseException):
    """The CLI's OS timer expired, including in synchronous local I/O.

    Not an OSError: a best-effort read must not swallow this and start more
    work. Only the outer send boundary handles it.
    """


# The deadline of the run in progress (bounded()), as time.monotonic(), or
# None. While one is set, every HTTP endpoint call and every WebSocket send,
# read and connect in this process ends by it, a connection made inside it
# included, so a caller sets it once rather than on each socket.
_bound = None


@contextlib.contextmanager
def bounded(deadline):
    """Every CDP call inside ends by `deadline` (monotonic) or raises
    TimeoutError; an inner deadline can only be earlier (WS.until)."""
    global _bound
    outer = _bound
    _bound = deadline if outer is None else min(outer, deadline)
    try:
        yield
    finally:
        _bound = outer


def _left(own=None):
    """Seconds left before the nearer of `own` and bounded()'s deadline,
    None when neither is set; TimeoutError once it has passed."""
    ends = [d for d in (own, _bound) if d is not None]
    if not ends:
        return None
    left = min(ends) - time.monotonic()
    if left <= 0:
        raise TimeoutError("the page did not answer before the deadline")
    return left


class _DeadlineSocket(socket.socket):
    """Re-arm even the reads hidden in HTTPResponse's buffered file.

    urllib's timeout is an idle timeout, so a peer can extend it forever
    by dripping headers, body bytes or chunk delimiters. SocketIO calls
    recv_into for each underlying read, including inside read()/readline().
    """

    def _arm(self):
        left = _left()
        self.settimeout(5 if left is None else min(5, left))

    def recv_into(self, *args):
        self._arm()
        return super().recv_into(*args)

    def sendall(self, *args):
        self._arm()
        return super().sendall(*args)


class _DeadlineHTTPConnection(http.client.HTTPConnection):
    def connect(self):
        super().connect()
        self.sock = _DeadlineSocket(fileno=self.sock.detach())


class _DeadlineHTTPHandler(urllib.request.HTTPHandler):
    def http_open(self, request):
        return self.do_open(_DeadlineHTTPConnection, request)


def _http_open(url, timeout):
    if _bound is None:
        return urllib.request.urlopen(url, timeout=timeout)
    # CDP endpoints are loopback HTTP; no proxy is part of this route.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}),
                                         _DeadlineHTTPHandler())
    return opener.open(url, timeout=timeout)


def http_json(path, port=PORT):
    try:
        left = _left()
        with _http_open(
                f"http://127.0.0.1:{port}{path}",
                timeout=5 if left is None else min(5, left)) as response:
            result = json.load(response)
            _left()
            return result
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
        left = _left()
        with _http_open(
                f"http://127.0.0.1:{port}/json/close/{target_id}",
                timeout=5 if left is None else min(5, left)) as resp:
            result = b"closing" in resp.read().lower()
            _left()
            return result
    except Exception:
        return False


def activate_target(target_id, port=PORT):
    """Bring one window to the front. Only ask.py raise_window (signin, show) calls this."""
    try:
        left = _left()
        with _http_open(
                f"http://127.0.0.1:{port}/json/activate/{target_id}",
                timeout=5 if left is None else min(5, left)) as resp:
            resp.read()
            _left()
        return True
    except Exception:
        return False


class WS:
    def __init__(self, url):
        assert url.startswith("ws://")
        hostport, path = url[5:].split("/", 1)
        self.path = "/" + path
        host, port = hostport.split(":")
        # time.monotonic() past which a send or read raises TimeoutError;
        # None, the default, leaves only bounded()'s, if any (until()).
        self.deadline = None
        # Set once a call met a deadline: the socket is closed then, since a
        # frame cut short leaves the stream unreadable, and every later call
        # raises TimeoutError at once without touching the page.
        self.timed_out = False
        self._buf = b""
        self._id = 0
        try:
            self.sock = socket.create_connection((host, int(port)),
                                                 timeout=_left())
            key = base64.b64encode(os.urandom(16)).decode()
            self._arm()
            self.sock.sendall((
                f"GET {self.path} HTTP/1.1\r\nHost: {hostport}\r\n"
                "Upgrade: websocket\r\nConnection: Upgrade\r\n"
                f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n"
            ).encode())
            buf = b""
            while b"\r\n\r\n" not in buf:
                self._arm()
                buf += self.sock.recv(1)
        except (TimeoutError, SendDeadline):
            self.drop()
            raise

    def drop(self):
        """Close the connection for good after a call met its deadline."""
        self.timed_out = True
        sock = getattr(self, "sock", None)
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass

    def _arm(self):
        """Bound the next socket call by the nearer deadline, if one is set."""
        self.sock.settimeout(_left(self.deadline))

    @contextlib.contextmanager
    def until(self, deadline):
        """Every call inside ends by `deadline` (monotonic) or raises
        TimeoutError; afterwards the deadline it replaced is back. A deadline
        set outside it, here or by bounded(), still holds inside, and the
        nearer one ends the call. A frame cut short leaves the stream
        unreadable, so a call that met a deadline drops this connection
        (timed_out)."""
        outer = self.deadline
        self.deadline = deadline if outer is None else min(outer, deadline)
        try:
            yield self
        finally:
            self.deadline = outer
            if not self.timed_out:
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

    def cmd(self, method, params=None, *, on_event=None):
        if self.timed_out:
            raise TimeoutError("the connection was dropped when an earlier "
                               "call met its deadline")
        self._id += 1
        try:
            self._send_frame(json.dumps(
                {"id": self._id, "method": method, "params": params or {}}))
            while True:
                self._arm()
                m = json.loads(self._recv_frame())
                if m.get("id") == self._id:
                    return m
                if on_event is not None and "method" in m:
                    on_event(m)
        except (TimeoutError, SendDeadline):
            self.drop()
            raise

    def script_urls(self):
        """Loaded scripts, including dynamic imports absent from Resource Timing.

        Debugger.enable reports already parsed scripts before its response.
        Skip pauses before enabling it, then disable it on this connection.
        """
        urls = set()

        def collect(event):
            if event.get("method") == "Debugger.scriptParsed":
                url = event.get("params", {}).get("url")
                if isinstance(url, str) and url:
                    urls.add(url)

        result = self.cmd("Debugger.setSkipAllPauses", {"skip": True})
        if "error" in result:
            raise CDPError("CDP Debugger.setSkipAllPauses failed before listing scripts")
        failed = True
        try:
            result = self.cmd("Debugger.enable", on_event=collect)
            if "error" in result:
                raise CDPError("CDP Debugger.enable failed to list loaded scripts")
            failed = False
            return sorted(urls)
        finally:
            if not self.timed_out:
                try:
                    result = self.cmd("Debugger.disable")
                    if "error" in result:
                        raise CDPError("CDP Debugger.disable failed after listing scripts")
                except (OSError, ValueError):
                    # A closed socket or a second protocol error must not
                    # replace the failure that prevented the listing.
                    if not failed:
                        raise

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
