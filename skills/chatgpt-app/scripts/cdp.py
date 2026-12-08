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
ask.py's allocation never opens a native window, since the menu action can
take keyboard focus; it reuses windows through CDP, starts another instance
within the cap, or waits.
"""
import base64
import contextlib
import fcntl
import http.client
import json
import os
import socket
import struct
import sys
import threading
import time
import urllib.request
import uuid

PORT = int(os.environ.get("CHATGPT_APP_CDP_PORT", "9334"))
MAIN_URL = "app://-/index.html"

# Machine-wide, independent of a worktree, managed port and caller's cwd.
REQUEST_STATE_DIR = os.path.expanduser("~/.local/state/chatgpt-app")
# A navigation's bootstrap makes 90-140 requests, and the app's background
# traffic continues: at 60 a minute a navigation outran its 90 s wait, and at
# 120 a reply's own stream queued past its 200 s deadline (2026-10-28).
# Unlimited, one send made 42 starts in 12.7 s and drew a 429.
REQUESTS_PER_MINUTE = 240
REQUEST_INTERVAL_S = 60 / REQUESTS_PER_MINUTE
RATE_LIMIT_FALLBACK_S = 60
# The app's own stream gives up on headers after 60 s (initialOpenTimeoutMs).
ACTIVE_LEASE_S = 60
# Permits awaiting headers at once. One alone made each request wait out every
# earlier one's server latency (3-15 s per request on 2026-10-28), so a send's
# post-click requests outran the e2e tests' 200 s budget.
MAX_ACTIVE = 4
# The page drops a controller whose last beat is older than ask.py's GATE_STALE_MS.
GATE_BEAT_S = 1


class RequestGate:
    """Admit requests across CLI processes, at most MAX_ACTIVE awaiting headers.

    A 429 is committed before another permit is issued; requests already in
    flight were made before it was known. A lost process's
    outstanding request, or one unreported past its lease, gets a
    conservative cooldown, since its headers are unknown. The separate lock inode survives atomic state replacement.
    No prompt, URL, credential or response body enters the state or log.
    """

    def __init__(self, state_dir=None):
        self.directory = state_dir or REQUEST_STATE_DIR
        os.makedirs(self.directory, mode=0o700, exist_ok=True)

    def cooldown(self):
        """Seconds left in the shared cooldown, and the status that set it."""
        try:
            with open(os.path.join(self.directory, "requests.json"), encoding="utf-8") as handle:
                state = json.load(handle)
        except (FileNotFoundError, ValueError):
            return 0, None
        return max(0, state["blocked_until"] - time.time()), state.get("cooldown_status")

    @staticmethod
    def release(state, permit, now):
        # The host's own resend left at some unseen moment before headers or
        # cancel, so its reserved start counts from now: spacing and the
        # rolling minute then cover it wherever it fell. Restamping the latest
        # starts keeps the count and only moves starts later.
        extra = min(permit.get("starts", 1), len(state["starts"])) - 1
        if extra > 0:
            state["starts"][-extra:] = [now] * extra
        state["active"].remove(permit)

    def exchange(self, message):
        path = os.path.join(self.directory, "requests.json")
        with open(os.path.join(self.directory, "requests.lock"), "a+") as lock:
            os.chmod(lock.name, 0o600)
            # Never hold up the CDP event pump behind another process.
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return {"wait": 0.1}
            try:
                with open(path, encoding="utf-8") as handle:
                    state = json.load(handle)
            except FileNotFoundError:
                state = {"starts": [], "blocked_until": 0, "active": []}
            now = time.time()
            # A state file written with one permit holds it, or None.
            held = state.get("active")
            state["active"] = held if isinstance(held, list) else [held] if held else []
            for permit in list(state["active"]):
                # A navigation destroys a page mid-request without reporting
                # headers or cancel, while its CLI lives on.
                lost = now - permit.get("since", now) >= ACTIVE_LEASE_S
                try:
                    os.kill(permit["pid"], 0)
                except ProcessLookupError:
                    lost = True
                except PermissionError:
                    pass  # The pid now belongs to another user; the lease decides.
                if lost:
                    state["active"].remove(permit)
                    if now + RATE_LIMIT_FALLBACK_S > state["blocked_until"]:
                        # Unknown headers, not a 429: fetch must not exit 12.
                        state["blocked_until"] = now + RATE_LIMIT_FALLBACK_S
                        state["cooldown_status"] = None
            event, token = message["event"], message["token"]
            active = next((p for p in state["active"] if p["token"] == token), None)
            result = {"wait": 0}
            record = None
            if event == "admit":
                if os.path.exists(os.path.join(self.directory, "off")):
                    return {"error": "ChatGPT use is stopped by the owner"}
                # A request the host may resend itself (its 401 token
                # refresh) takes two starts, since admission cannot see that.
                count = 2 if message.get("starts") == 2 else 1
                starts = state["starts"] = [t for t in state["starts"] if t > now - 60]
                full = len(starts) + count - REQUESTS_PER_MINUTE
                wait = max(0, state["blocked_until"] - now,
                           starts[-1] + REQUEST_INTERVAL_S - now if starts else 0,
                           starts[full - 1] + 60 - now if full > 0 else 0)
                full_active = len(state["active"]) >= MAX_ACTIVE
                if active and state["blocked_until"] > now:
                    # Its first answer reached the page late, and a 429 has
                    # come since: the undispatched permit waits it out too.
                    state["active"].remove(active)
                    result = {"wait": state["blocked_until"] - now, "cooldown": True,
                              "status": state.get("cooldown_status")}
                elif active:
                    pass  # This permit's answer reached the page late; it asks again.
                elif full_active or wait:
                    result = {"wait": max(wait, 0.1) if full_active else wait,
                              "cooldown": state["blocked_until"] > now,
                              "status": state.get("cooldown_status")}
                else:
                    starts.extend([now] * count)
                    state["active"].append({"pid": os.getpid(), "token": token, "since": now,
                                            "starts": count})
            elif event == "headers":
                if message.get("status") == 429:
                    delay = message.get("retry_after")
                    if not isinstance(delay, (int, float)) or not 0 <= delay < float("inf"):
                        delay = RATE_LIMIT_FALLBACK_S
                    state["blocked_until"] = max(state["blocked_until"], now + delay)
                    state["cooldown_status"] = 429
                    result["cooldown"] = max(0, state["blocked_until"] - now)
                    result["status"] = 429
                if active:
                    self.release(state, active, now)
                record = {"event": "headers", "status": message.get("status")}
            elif event == "started":
                record = {"event": "request", "method": message.get("method")}
                if active and state["starts"]:
                    count = min(active.get("starts", 1), len(state["starts"]))
                    state["starts"][-count:] = [now] * count
                    if count > 1:
                        record["starts"] = count
            elif event == "cancel":
                if active:
                    self.release(state, active, now)
            else:
                raise ValueError("unknown HTTP gate event")
            temporary = path + "." + str(os.getpid()) + ".tmp"
            fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(state, handle)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, path)
            if record:
                record.update(time=now, pid=os.getpid(), token=token)
                fd = os.open(os.path.join(self.directory, "requests.jsonl"),
                             os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
                with os.fdopen(fd, "w", encoding="utf-8") as handle:
                    handle.write(json.dumps(record) + "\n")
            return result


class RequestBridge:
    """A dedicated event pump keeps HTTP admission alive while the CLI polls.

    Binding messages contain only a token, method, status and Retry-After.
    Replies are fire-and-forget CDP evaluations, so an awaiting app promise
    never deadlocks the CLI's synchronous Runtime.evaluate connection.
    """

    def __init__(self, url):
        self.url = url
        self.ws = WS(url)
        self.name = "__chatgpt_gate_" + uuid.uuid4().hex
        self.gate = RequestGate()
        self.reported_at = -60
        self.rate_limited_until = 0
        # Only with Runtime enabled does a new document get the binding too.
        reply = self.ws.cmd("Runtime.enable")
        if "error" not in reply:
            reply = self.ws.cmd("Runtime.addBinding", {"name": self.name})
        if "error" in reply:
            self.ws.drop()
            raise CDPError("cannot install the ChatGPT HTTP admission binding")
        self.sending = threading.Lock()
        self.thread = threading.Thread(target=self.pump, daemon=True)
        self.thread.start()
        threading.Thread(target=self.beat, daemon=True).start()

    def send(self, expression):
        with self.sending:
            self.ws._id += 1
            self.ws._send_frame(json.dumps({"id": self.ws._id,
                "method": "Runtime.evaluate", "params": {"expression": expression}}))

    def report(self, kind, delay):
        now = time.monotonic()
        if now - self.reported_at >= 5:
            self.reported_at = now
            print(f"chatgpt-app: shared HTTP {kind}, {delay:.1f}s remaining", file=sys.stderr)

    def beat(self):
        # A late answer is not a lost controller: while these beats arrive the
        # page waits for the pump instead of requesting without admission.
        expression = ("(globalThis.__chatgptGateBeats ??= {})[" +
                      json.dumps(self.name) + "] = Date.now()")
        try:
            while self.thread.is_alive():
                self.send(expression)
                # The page asks its newest controller, which may be another
                # process: this caller still learns how long the cooldown lasts.
                wait, _status = self.gate.cooldown()
                if wait:
                    self.report("cooldown", wait)
                time.sleep(GATE_BEAT_S)
        except OSError:
            pass

    def pump(self):
        # The page calls the binding whenever it requests, so a deadline that
        # bounded() set for the caller's own operation must not end the pump.
        self.ws._arm = lambda: self.ws.sock.settimeout(None)
        try:
            while True:
                event = json.loads(self.ws._recv_frame())
                params = event.get("params", {})
                if (event.get("method") != "Runtime.bindingCalled"
                        or params.get("name") != self.name):
                    continue
                message = json.loads(params["payload"])
                try:
                    result = self.gate.exchange(message)
                except (OSError, ValueError, KeyError, TypeError):
                    result = {"error": "shared ChatGPT HTTP gate is unavailable"}
                wait = result.get("wait", 0)
                if result.get("status") == 429 and result.get("cooldown"):
                    delay = result["cooldown"] if message["event"] == "headers" else wait
                    self.rate_limited_until = max(self.rate_limited_until, time.time() + delay)
                if wait >= 0.5 or result.get("cooldown"):
                    self.report("cooldown" if result.get("cooldown") else "limit",
                                result.get("cooldown") if message["event"] == "headers" else wait)
                self.send("globalThis.__chatgptHttpGate?.answer(" +
                          json.dumps(message["call"]) + "," + json.dumps(result) + ")")
        except (OSError, ValueError, KeyError, TypeError):
            self.ws.drop()  # The page refuses requests if its binding loses the pump.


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
                chunk = self.sock.recv(65536)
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
