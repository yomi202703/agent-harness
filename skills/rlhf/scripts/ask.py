#!/usr/bin/env python3
import atexit
import contextlib
import contextvars
import ctypes
import fcntl
import hashlib
import json
import math
import os
import re
import select
import shutil
import signal
import sqlite3
import stat
import subprocess
import sys
import tempfile
import threading
import time
import tomllib
from urllib.parse import quote

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp
from cdp import (CDPError, CONVERSATION_URL, MAIN_URL, PORT, WS,
                 activate_target, chat_targets, close_target, main_target,
                 port_alive)
import conversation_files
import prompt_form
import render_check
from outcomes import EXIT_MEANING, format_outcome, help_text

APP = "/Applications/ChatGPT.app"
DEFAULT_TIMEOUT = 1200
DEFAULT_WAIT = 900
LOCK_DIR = os.path.join(tempfile.gettempdir(), "chatgpt-app-windows")
CACHE_DIR = os.path.expanduser("~/Library/Caches/chatgpt-app")
MANAGED_PORTS = (9336, 9337, 9338, 9339)
DEFAULT_MAX_INSTANCES = 4
VIEWER_PORT = 9340
IDLE_SECONDS = 1800
ISSUED_PATH = os.path.expanduser("~/.local/state/chatgpt-app/issued.jsonl")
HOMES_DIR = os.path.expanduser("~/.local/state/chatgpt-app/homes")
DRAFT_STATE = ".codex-global-state.json"
DRAFT_DB = ".codex-global-state.sqlite"
DRAFT_ROW = ("atom", "chatgpt-conversation-prompt-drafts-v2")
ACCOUNT_ATOMS = ("primary-aeon-selection-v1", "local-document-identity")
ATTESTATION_TEXT = "attestation_challenge"

COMPOSER = '.ProseMirror[role="textbox"]'
SEND_LABEL = r"^(送信|Send)$"
STOP_LABEL = r"停止|Stop"
USER_TURN = "[data-user-message-bubble]"
TURN = "[data-turn-key]"
ASSISTANT_BLOCK = '[data-markdown-text-style="assistant-message"]'
PROGRESS_TONE = "tertiary"
STREAMING = "[data-markdown-animated]"
TEMP_ON_LABEL = r"一時チャットをオフ|Turn off temporary"
MODEL_BUTTON_LABEL = r"モデルを選択|Select model|model"
MODEL_ITEM = '[role="menuitemradio"][aria-checked="true"]'
EFFORT_ATTR = "data-selected-reasoning-effort"
EFFORT_SLIDER = '[role="menu"] [role="slider"]'
EFFORT_STEPS = ("none", "medium", "high", "max")
DEFAULT_EFFORT = "high"
LOGIN_TEXT = r"^(log ?in|sign ?up|ログイン|登録)$"
POLICY_TEXT = r"workspace policy|ワークスペース(の)?ポリシー"
RETRY_LABEL = r"^(Try again|再試行|もう一度試す)$"
CONVERSATION_ROW = "data-sidebar-chatgpt-conversation-key"
CONVERSATION_PREFIX = "chatgpt:conversation:"
LOCAL_PREFIX = "local-chatgpt:"
CONVERSATION_FAILED = r"会話を読み込めませんでした|couldn.t load"
NEW_WINDOW_ITEM = "新しいウィンドウ"
NEW_WINDOW_ITEM_EN = "New Window"
MODE_TRIGGER_LABEL = r"モード切り替え|Switch mode"
MODE_CODEX = "Codex"
MODE_CHATGPT = "ChatGPT"
MODE_WORK = "ChatGPT Work"
MODE_LABEL_JS = r"""(() => {
  const b = [...document.querySelectorAll('button')].filter(b =>
    b.offsetParent !== null
    && new RegExp(%s).test(b.getAttribute('aria-label') || ''));
  return b.length === 1 ? (b[0].innerText || '').trim() : null;
})""" % json.dumps(MODE_TRIGGER_LABEL)
SHOW_SIDEBAR_LABEL = r"^(サイドバーを表示する|Show sidebar|Open sidebar)$"
MODE_ITEM = '[role="menu"] [role="menuitem"]'
MODE_SETTING = "conversationDetailMode"
CHATGPT_MODE_VALUE = "STEPS_PROSE"
PLAIN_TEXT_SETTING = "composerPlainTextMode"
DESKTOP_SETTINGS = {MODE_SETTING: CHATGPT_MODE_VALUE, PLAIN_TEXT_SETTING: True}


def _setting_equal(actual, expected):
    return type(actual) is type(expected) and actual == expected


def remaining(deadline):
    return None if deadline is None else max(0, deadline - time.monotonic())


def ui_late(ws):
    return late() or getattr(ws, "timed_out", False)


def late():
    return cdp._bound is not None and time.monotonic() >= cdp._bound


OFF_SWITCH = os.path.expanduser("~/.local/state/chatgpt-app/off")


def pause(seconds):
    left = cdp._left()
    time.sleep(seconds if left is None else min(seconds, left))


def process_run(argv, *, check=False, capture_output=False, **kwargs):
    left = cdp._left()
    if left is None:
        return subprocess.run(argv, check=check, capture_output=capture_output,
                              **kwargs)
    timeout = kwargs.pop("timeout", None)
    if capture_output:
        kwargs.update(stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    proc = subprocess.Popen(argv, **kwargs)
    try:
        left = cdp._left()
        out, err = proc.communicate(timeout=left if timeout is None
                                    else min(timeout, left))
        cdp._left()
    except BaseException as exc:
        with contextlib.suppress(OSError):
            proc.kill()
        for pipe in (proc.stdin, proc.stdout, proc.stderr):
            if pipe is not None:
                pipe.close()
        proc.poll()
        if isinstance(exc, subprocess.TimeoutExpired):
            raise TimeoutError("the command did not finish before the deadline") from exc
        raise
    result = subprocess.CompletedProcess(argv, proc.returncode, out, err)
    if check:
        result.check_returncode()
    return result


class _SendOutput:
    def __init__(self, stream, fd, deadline):
        self.stream, self.fd, self.deadline = stream, fd, deadline

    def __getattr__(self, name):
        return getattr(self.stream, name)

    def write(self, text):
        pending = memoryview(text.encode(self.stream.encoding or "utf-8"))
        while pending:
            try:
                pending = pending[os.write(self.fd, pending):]
            except BlockingIOError:
                left = remaining(self.deadline)
                if left <= 0:
                    break
                if not select.select([], [self.fd], [], left)[1]:
                    raise cdp.SendDeadline()
        return len(text)

    def flush(self):
        pass


@contextlib.contextmanager
def send_output(clock):
    streams = []
    try:
        if clock is not None:
            for name in ("stdout", "stderr"):
                stream = getattr(sys, name)
                try:
                    fd = stream.fileno()
                    blocking = os.get_blocking(fd)
                except (AttributeError, OSError, ValueError):
                    continue
                os.set_blocking(fd, False)
                streams.append((name, stream, fd, blocking))
                setattr(sys, name, _SendOutput(stream, fd, clock.deadline))
        yield
    finally:
        for name, stream, fd, blocking in reversed(streams):
            setattr(sys, name, stream)
            os.set_blocking(fd, blocking)


class SendClock:

    def __init__(self, timeout, started=None):
        self.timeout = timeout
        self.started = time.monotonic() if started is None else started
        self.deadline = self.started + timeout
        self.stage = None
        self.last_stage = None
        self.since = self.started
        self.left = "nothing"
        self.conversation_id = None
        self.port = PORT
        self.printed_id = None
        self.reply = False
        self.attested = False
        self.reported_timeout = False
        self.files = []
        self.moved = 0
        self.pages = []
        self.hidden = False
        self.refusal_reason = None

    def enter(self, stage):
        if self.stage == stage:
            return
        self.done()
        self.stage, self.since = stage, time.monotonic()
        self.last_stage = stage

    def done(self):
        if self.stage:
            print(f"chatgpt-app: stage {self.stage} "
                  f"{time.monotonic() - self.since:.1f} s", file=sys.stderr)
        self.stage = None

    @contextlib.contextmanager
    def bounded(self):
        with cdp.bounded(self.deadline):
            cdp._left()
            if threading.current_thread() is not threading.main_thread():
                yield
                return
            previous = signal.getsignal(signal.SIGALRM)
            timer = signal.getitimer(signal.ITIMER_REAL)
            armed = time.monotonic()

            fired = False

            def expired(_sig, _frame):
                nonlocal fired
                fired = True
                raise cdp.SendDeadline()

            signal.signal(signal.SIGALRM, expired)
            ours = max(self.deadline - armed, 0.000001)
            signal.setitimer(signal.ITIMER_REAL, ours, 0.02)
            try:
                yield
                cdp._left()
            finally:
                left, _ = signal.setitimer(signal.ITIMER_REAL, 0)
                signal.signal(signal.SIGALRM, previous)
                if timer[0]:
                    spent = ours - left if left and not fired else ours
                    signal.setitimer(signal.ITIMER_REAL,
                                     max(timer[0] - spent, 0.000001), timer[1])




TIMED_OUT_EXIT = {"issued": 11, "stored": 11, "settled": 0}
FINISH_S = 2


def print_stored_id(clock):
    clock.printed_id = clock.conversation_id
    clock.left = _run_prompt.left = "issued"
    print(clock.printed_id, flush=True)


def timed_out(clock, left, port=PORT):
    stage = clock.stage or "claim"
    what = {"nothing": "nothing was sent", "typed": "the composer may hold the prompt",
            "maybe": "the click may have sent the prompt",
            "sent": "the prompt was sent", "recording": "the prompt was sent with its id registration uncertain",
            "checked": "the prompt was sent and its id recorded",
            "stored": "the new reply was stored with its response unsettled",
            "issued": "the prompt was sent and its id issued with the reply unsettled",
            "settled": "the reply settled"}[left]
    if clock.conversation_id:
        what += f", and conversation {clock.conversation_id} is known"
    if left == "stored" and clock.conversation_id and not clock.printed_id:
        print_stored_id(clock)
    set_outcome(phase=stage)
    clock.reported_timeout = True
    clock.done()
    print(f"TIMEOUT after {clock.timeout}s, in the send's {stage} stage: "
          f"{what}", file=sys.stderr)
    return TIMED_OUT_EXIT.get(left, 5)


MODE_SWITCH_S = 15
MODE_MENU_S = 3


def _js_state():
    return r"""(() => {
      const q = s => document.querySelectorAll(s).length;
      const byLabel = re => [...document.querySelectorAll('button')]
        .find(b => new RegExp(re).test(b.getAttribute('aria-label') || ''));
      // App 26.1021 keeps a hidden composer stop button and a hidden user
      // bubble outside every turn after an answer (2026-10-26): a stop button
      // counts only when laid out, a user bubble only inside a turn (a turn
      // scrolled out of view lays out none).
      const shown = e => e.getClientRects().length > 0;
      const login = [...document.querySelectorAll('a,button')].some(e =>
        e.offsetParent !== null && /%s/i.test((e.textContent || '').trim()));
      const picker = byLabel(%s);
      const effort = document.querySelector('[%s]');
      const retry = [...document.querySelectorAll('button')].find(b =>
        new RegExp(%s).test((b.innerText || '').trim()));
      const turns = document.querySelectorAll('%s');
      const tail = turns[turns.length - 1];
      // The visible mode button names the page's mode; Codex only when no
      // ChatGPT picker is there too, Work with or without one, null when it
      // cannot be told.
      const mode = %s();
      return JSON.stringify({
        mode_label: mode,
        app_mode: mode === %s && !picker ? 'codex'
          : mode === %s ? 'work'
          : mode === %s ? 'chatgpt' : null,
        last_turn: tail ? tail.getAttribute('data-turn-key') : null,
        last_answered: !!tail && !!tail.querySelector('%s'),
        composer: !!document.querySelector('%s'),
        login,
        temporary: !!byLabel(%s),
        picker: picker ? picker.innerText.trim() : null,
        effort: effort ? effort.getAttribute('%s') : null,
        user_turns: q('%s %s'),
        assistant_turns: [...document.querySelectorAll('%s')]
          .filter(t => t.querySelector('%s')).length,
        generating: [...document.querySelectorAll('button')].some(b => shown(b)
          && new RegExp(%s).test(b.getAttribute('aria-label') || '')),
        streaming: q('%s'),
        policy: !!retry && new RegExp(%s, 'i').test(document.body.innerText),
      });
    })()""" % (LOGIN_TEXT, json.dumps(MODEL_BUTTON_LABEL), EFFORT_ATTR,
               json.dumps(RETRY_LABEL), TURN, MODE_LABEL_JS,
               json.dumps(MODE_CODEX), json.dumps(MODE_WORK),
               json.dumps(MODE_CHATGPT), ASSISTANT_BLOCK, COMPOSER,
               json.dumps(TEMP_ON_LABEL), EFFORT_ATTR, TURN, USER_TURN, TURN,
               ASSISTANT_BLOCK,
               json.dumps(STOP_LABEL), STREAMING, json.dumps(POLICY_TEXT))


def read_state(ws):
    raw = ws.evaluate(_js_state())
    try:
        return json.loads(raw) if isinstance(raw, str) else {}
    except ValueError:
        return {}


ACCOUNT_ACCESS_JS = r"""(async urls => {
  let req = null;
  for (const url of urls) {
    const got = (await import(url)).__webpack_require__;
    if (got?.c && got.m) { req = got; break; }
  }
  if (!req) return null;
  const marks = ['"account-mismatch"', '"missing-account"', '"unsupported-plan"',
                 'local-document-identity'];
  const signals = Object.keys(req.m)
    .filter(id => { const s = String(req.m[id]); return marks.every(m => s.includes(m)); })
    .flatMap(id => Object.values(req.c[id]?.exports ?? {}))
    .filter(x => x && typeof x.resolve === 'function' && x.scope);
  const root = [...document.querySelectorAll('body, body > *')]
    .map(e => e[Object.keys(e).find(k => k.startsWith('__reactContainer'))])
    .find(Boolean);
  const stack = root ? [root.stateNode?.current ?? root] : [];
  let scopes = null;
  for (let seen = 0; stack.length && !scopes && seen < 50000; seen++) {
    const fiber = stack.pop(), value = fiber.memoizedProps?.value;
    if (value instanceof Map && signals.some(s => value.get(s.scope.id)?.store))
      scopes = value;
    if (fiber.sibling) stack.push(fiber.sibling);
    if (fiber.child) stack.push(fiber.child);
  }
  if (!scopes) return null;
  const shape = ['status', 'reason', 'accountId', 'accountStructure', 'plan', 'debugOverride'];
  const found = new Map();
  for (const signal of signals) {
    const node = scopes.get(signal.scope.id);
    const atom = node?.signalBindings?.get(signal) ?? node?.cachedBindings?.get(signal);
    if (!atom) continue;
    const v = node.store.get(atom);
    if (!v || typeof v !== 'object' || !['loading', 'allowed', 'denied'].includes(v.status)
        || !Object.keys(v).every(k => shape.includes(k))) continue;
    const access = {status: v.status};
    if (v.status === 'denied') access.reason = String(v.reason ?? 'not given');
    found.set(JSON.stringify(access), access);
  }
  return found.size === 1 ? [...found.values()][0] : null;
})"""
PAGE_READ_JS = r"""(async urls => {
  let access = null;
  try { access = await %s(urls); } catch (e) { access = null; }
  return JSON.stringify({page_read: true, mode_label: %s(),
                         visibility: document.visibilityState, access});
})(%s)"""
LABEL_TRIES = 6
LABEL_EVERY_S = 0.5


def read_page(ws):
    try:
        urls = getattr(ws, "_app_urls", None)
        if not urls:
            urls = ws._app_urls = [u for u in ws.script_urls()
                                   if re.search(APP_CHUNK, u)]
    except (OSError, ValueError, AttributeError):
        urls = []
    try:
        raw = ws.evaluate(PAGE_READ_JS % (ACCOUNT_ACCESS_JS, MODE_LABEL_JS,
                                          json.dumps(urls)))
        got = json.loads(raw) if isinstance(raw, str) else None
    except (OSError, ValueError):
        got = None
    if not isinstance(got, dict) or got.get("page_read") is not True:
        return None
    return {key: got.get(key) for key in ("mode_label", "access", "visibility")}


def access_text(access):
    if not isinstance(access, dict) or not access.get("status"):
        return "the app's account access could not be read"
    if access["status"] == "denied":
        return f"the app's account access is denied: {access.get('reason')}"
    return f"the app's account access reads {access['status']}"


def record_page(clock, seen, **extra):
    entry = {"stage": clock.stage or clock.last_stage, "at": time.time(),
             "mode_label": None, "access": None, "visibility": None}
    entry.update(seen or {})
    entry.update(extra)
    clock.pages.append(entry)
    hidden = entry["visibility"] == "hidden"
    if hidden and not clock.hidden:
        print(f"chatgpt-app: the managed window on port "
              f"{entry.get('port', clock.port)} is hidden "
              f"(document.visibilityState is hidden): ask the owner to bring "
              f"it back on screen", file=sys.stderr)
    if entry["visibility"]:
        clock.hidden = hidden
    try:
        update_attempt(clock, page=clock.pages, stage=entry["stage"])
    except TimeoutError:
        raise
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"WARNING: the page's state could not be recorded ({exc})",
              file=sys.stderr)


def observe_page(ws, clock, tries=LABEL_TRIES, **extra):
    seen = None
    for attempt in range(tries):
        if attempt:
            pause(LABEL_EVERY_S)
        if ui_late(ws):
            break
        seen = read_page(ws)
        if seen and seen["mode_label"]:
            break
    record_page(clock, seen, **extra)
    return seen


def mode_refusal(clock, label, access):
    clock.refusal_reason = "work" if label == MODE_WORK else "mode"
    set_outcome(reason=clock.refusal_reason)
    shown = (f'reads "{label}"' if label else "could not be read")
    return (f'the window\'s mode button {shown}, not "{MODE_CHATGPT}" '
            f"({access_text(access)})")


def enter_stage(ws, clock, stage):
    clock.enter(stage)
    return observe_page(ws, clock)


def stage_boundary(ws, clock, stage):
    seen = enter_stage(ws, clock, stage)
    if ui_late(ws) or (seen and seen["mode_label"] == MODE_CHATGPT):
        return None
    return mode_refusal(clock, seen and seen["mode_label"],
                        seen and seen["access"])


def app_running():
    proc = process_run(["pgrep", "-x", "ChatGPT"], capture_output=True)
    return proc.returncode == 0


def launch_command(port=PORT, profile=None, headless=False, home=None,
                   foreground=False):
    background = (["--env", "CODEX_ELECTRON_START_IN_BACKGROUND=1"]
                  if port in MANAGED_PORTS + (VIEWER_PORT,) else [])
    if profile:
        profile = os.path.expanduser(profile)
        cmd = ["open", "-n"] + ([] if foreground else ["-g"]) + background
        if home:
            cmd += ["--env", f"CODEX_HOME={home}",
                    "--env", f"CODEX_ELECTRON_USER_DATA_PATH={profile}"]
        cmd += ["-a", APP, "--args", f"--user-data-dir={profile}",
                f"--remote-debugging-port={port}"]
        if headless and port not in MANAGED_PORTS:
            cmd.append("--headless=new")
        return cmd
    return ["open", "-g", *background, "-a", APP, "--args",
            f"--remote-debugging-port={port}"]


def launch(port=PORT, wait_s=40, profile=None, headless=False, home=None,
           foreground=False):
    if port_alive(port):
        return True, f"already up on CDP port {port}"
    if app_running() and not profile:
        live = worker_ports()
        if live:
            return True, (f"ChatGPT is running without a debug port on this "
                          f"port, but an instance IS up on "
                          f"{', '.join(str(q) for q in live)}: send the prompt "
                          f"with no --port and it will claim a window there. "
                          f"Nothing to launch, nothing to quit.")
        grown, msg = grow()
        if grown:
            return True, (f"ChatGPT is open without a debug port, so it was "
                          f"left alone and {msg}. Send the prompt with no "
                          f"--port; it will claim a window there. Never ask "
                          f"the owner to quit their app.")
        return False, (f"ChatGPT is open without a debug port and no managed "
                       f"instance could start ({msg}). This script never "
                       f"kills the app.")
    process_run(launch_command(port, profile, headless, home, foreground),
                check=False)
    codex = work = 0
    for _ in range(wait_s):
        if late():
            break
        pause(1)
        try:
            target = port_alive(port) and main_target(port)
            if not target:
                continue
            state = read_state(connect(dict(target, _http_probe=True)))
        except OSError:
            continue
        if state.get("policy") or window_live(state):
            return True, f"up on CDP port {port}"
        if state.get("login"):
            return True, f"up on CDP port {port}, showing the sign-in screen"
        codex = codex + 1 if state.get("app_mode") == "codex" else 0
        if codex >= 3:
            return True, f"up on CDP port {port}, in the app's Codex mode"
        work = work + 1 if state.get("app_mode") == "work" else 0
        if work >= 3:
            return True, (f"up on CDP port {port}, showing ChatGPT Work "
                          f"(the app finds Chat unavailable)")
    try:
        windowed = port_alive(port) and main_target(port)
    except OSError:
        windowed = None
    if windowed:
        return True, (f"up on CDP port {port}, but its window was not ready "
                      f"within {wait_s}s")
    return False, f"launched but no chat window appeared within {wait_s}s"


def connect(target):
    ws = WS(target["webSocketDebuggerUrl"])
    ws.cmd("Runtime.enable")
    if not target.get("_http_probe") and not getattr(main, "readonly_probe", False):
        install_http_gate(ws, target["webSocketDebuggerUrl"])
    return ws


_http_bridges = {}
_retired_bridges = []
GATE_STALE_MS = 5000
DRAIN_S = 60
_drain_end = None


def drain_gates():
    global _drain_end
    if _drain_end is None:
        _drain_end = time.monotonic() + DRAIN_S
    pages = {}
    for bridge in [*_http_bridges.values(), *_retired_bridges]:
        if bridge.thread.is_alive():
            pages.setdefault(bridge.url, set()).add(bridge.name)
    if not pages:
        return
    left = {}

    def drain(url, names):
        ws = None
        try:
            ws = cdp.WS(url)
            ms = max(0, int((_drain_end - time.monotonic()) * 1000))
            left[url] = ws.evaluate(
                "globalThis.__chatgptHttpGate?.drain(%d, %s) ?? null"
                % (ms, json.dumps(sorted(names))))
        except (OSError, ValueError):
            left[url] = None
        finally:
            if ws is not None:
                ws.drop()

    started = time.monotonic()
    with _alarm_held():
        outer, cdp._bound = cdp._bound, None
        try:
            with cdp.bounded(max(_drain_end, time.monotonic()) + 5):
                threads = [threading.Thread(target=drain, args=item, daemon=True)
                           for item in pages.items()]
                for thread in threads:
                    thread.start()
                for thread in threads:
                    thread.join(max(0, _drain_end + 5 - time.monotonic()))
        finally:
            cdp._bound = outer
    waited = time.monotonic() - started
    stuck = [done for done in left.values() if isinstance(done, dict) and done.get("left")]
    if stuck:
        print(f"chatgpt-app: requests of a page were still waiting after {waited:.0f} s "
              f"of draining ({stuck[0]['waiting']} waiting for admission, "
              f"{stuck[0]['held']} held on the wire, {stuck[0]['open']} admitted "
              f"without headers), so they fail as the controller ends", file=sys.stderr)
    elif waited >= 1:
        print(f"chatgpt-app: waited {waited:.1f} s for a page's requests to be "
              f"answered before ending", file=sys.stderr)


def _term_drain(_signum, _frame):
    with _alarm_held():
        try:
            drain_gates()
        except Exception:
            pass
        finally:
            signal.signal(signal.SIGTERM, signal.SIG_DFL)
            os.kill(os.getpid(), signal.SIGTERM)


def _drain_at_end():
    try:
        drain_gates()
    except (Exception, cdp.SendDeadline):
        pass


_drain_armed = False


def arm_drain():
    global _drain_armed
    if _drain_armed or threading.current_thread() is not threading.main_thread():
        return
    _drain_armed = True
    atexit.register(_drain_at_end)
    signal.signal(signal.SIGTERM, _term_drain)


def install_http_gate(ws, url):
    bridge = _http_bridges.get(url)
    if bridge is not None and bridge.thread.is_alive():
        if ws.evaluate("!!globalThis.__chatgptHttpGate?.bindings.includes(" +
                       json.dumps(bridge.name) + ")") is True:
            if getattr(ws, "_http_bridge", None) is not bridge:
                _register_wire(ws, _gate_args(bridge, _app_chunks(ws)))
            ws._http_bridge = bridge
            return
    urls = _app_chunks(ws)
    bridge = cdp.RequestBridge(url)
    args = _gate_args(bridge, urls)
    try:
        _register_wire(ws, args)
    except CDPError:
        bridge.ws.drop()
        raise
    result = ws.evaluate(GATE_PROXY_JS % {"args": args, "gate": GATE_CORE_JS})
    if not isinstance(result, dict) or result.get("installed") is not True:
        bridge.ws.drop()
        ws.drop()
        raise CDPError("cannot install shared ChatGPT HTTP gate: " + str(result))
    ws._http_bridge = bridge
    if url in _http_bridges:
        _retired_bridges.append(_http_bridges[url])
    _http_bridges[url] = bridge
    arm_drain()


def _app_chunks(ws):
    deadline = time.monotonic() + 30
    while True:
        urls = [u for u in ws.script_urls()
                if re.search(APP_CHUNK, u)]
        if urls or time.monotonic() >= deadline:
            break
        pause(0.5)
    if not urls:
        raise CDPError("the app chunk holding the native HTTP service never loaded")
    return urls


APP_CHUNK = r"/assets/[0-9]+\.[0-9a-f]+\.js$"
APP_EXPORTS_JS = r"""async urls => {
  for (const url of urls) {
    const cache = (await import(url)).__webpack_require__?.c;
    if (!cache) continue;
    const pairs = [];
    for (const entry of Object.values(cache)) {
      const exports = entry?.exports;
      if (exports && typeof exports === 'object')
        for (const key of Object.keys(exports)) {
          try { pairs.push([key, exports[key]]); } catch {}
        }
    }
    return pairs;
  }
  return [];
}"""


def _gate_args(bridge, urls):
    return json.dumps({"urls": urls, "binding": bridge.name,
                       "stale_ms": GATE_STALE_MS})


def _register_wire(ws, args):
    registered = ws.cmd("Page.enable")
    if "error" not in registered:
        registered = ws.cmd("Page.addScriptToEvaluateOnNewDocument",
                            {"source": GATE_WIRE_JS % {"args": args, "gate": GATE_CORE_JS}})
    if "error" in registered:
        raise CDPError("cannot preserve the ChatGPT HTTP gate across navigation")


GATE_CORE_JS = r"""(() => {
  const gate = {bindings: [], pending: new Map(), requests: new Map(), held: 0,
    open: new Set(), asking: 0, waiting: 0, pausedUntil: 0,
    answer(call, value) { this.pending.get(call)?.(value); }};
  const control = async (message, request = null) => {
    let controlled = false;
    const admit = message.event === 'admit';
    for (;;) {
      if (request?.cancelled) throw new DOMException('Aborted', 'AbortError');
      if (admit && Date.now() < gate.pausedUntil) {
        await new Promise(resolve => setTimeout(resolve, 50));
        continue;
      }
      const name = gate.bindings.at(-1);
      // No ask.py process controls this page: the request is the app's
      // or the owner's own, such as a follow-up typed in the viewer.
      // One queued under a live controller is that process's, and fails.
      if (!name) {
        if (controlled && message.event === 'admit')
          throw Error('the ChatGPT HTTP gate lost its controller before admission');
        return {uncontrolled: true};
      }
      // This document never got that binding, or its controller stopped
      // beating before this request asked it: nothing waits under it.
      const last = globalThis.__chatgptGateBeats?.[name];
      if (typeof globalThis[name] !== 'function' || Date.now() - last >= ARGS.stale_ms) {
        gate.bindings = gate.bindings.filter(n => n !== name);
        continue;
      }
      const call = crypto.randomUUID();
      if (admit) gate.asking++;
      const result = await new Promise(resolve => {
        const timer = setTimeout(() => resolve(null), 2000);
        gate.pending.set(call, value => { clearTimeout(timer); resolve(value); });
        globalThis[name](JSON.stringify({...message, call}));
      }).finally(() => { if (admit) gate.asking--; });
      gate.pending.delete(call);
      if (result === null) {
        // A slow pump still beats; only a controller gone silent is dropped.
        // Either way this request asked it, so it waits under a controller.
        controlled = true;
        const beat = globalThis.__chatgptGateBeats?.[name];
        if (!(Date.now() - beat < ARGS.stale_ms))
          gate.bindings = gate.bindings.filter(n => n !== name);
        continue;
      }
      controlled = true;
      if (result.error) throw Error(result.error);
      if (result.wait) {
        // Nothing was committed (a busy lock answers a wait too): an
        // unreported permit stays open for quiesce.
        await new Promise(resolve => setTimeout(resolve, Math.min(result.wait, 1) * 1000));
        continue;
      }
      if (message.event === 'headers' || message.event === 'cancel') gate.open.delete(message.token);
      else if (admit) gate.open.add(message.token);
      return result;
    }
  };
  // Counts the requests inside an admission, asked or not, for drain.
  gate.control = async (message, request = null) => {
    const admit = message.event === 'admit';
    if (admit) gate.waiting++;
    try { return await control(message, request); }
    finally { if (admit) gate.waiting--; }
  };
  // A fetch held on the wire goes first: a later push waits behind it, so a
  // permit taken before it is sent would wait for its own request's headers.
  gate.admit = async (token, request, starts = 1) => {
    for (;;) {
      while (gate.held) {
        if (request.cancelled) throw new DOMException('Aborted', 'AbortError');
        await new Promise(resolve => setTimeout(resolve, 10));
      }
      const result = await gate.control({event: 'admit', token, starts}, request);
      if (result.uncontrolled || !gate.held) return result;
      await gate.control({event: 'cancel', token});
    }
  };
  // Before ask.py navigates: a request the old document loses before its
  // headers would hold the shared permit until its lease expires.
  gate.quiesce = async ms => {
    const end = gate.pausedUntil = Date.now() + ms;
    while ((gate.open.size || gate.asking) && Date.now() < end)
      await new Promise(resolve => setTimeout(resolve, 20));
    return !gate.open.size && !gate.asking;
  };
  // At the end of a process that controls this page: keep its controller
  // answering until the requests that asked it are through (admitted and
  // answered), within ms. Unlike quiesce it admits what waits, since a request
  // held back when the controller ends fails as "lost its controller".
  // Returns what was left. Done at once if another controller took the page
  // over.
  gate.drain = async (ms, names) => {
    gate.pausedUntil = 0;
    const end = Date.now() + ms;
    const busy = () => names.includes(gate.bindings.at(-1))
      && (gate.waiting > 0 || gate.held > 0 || gate.open.size > 0);
    while (busy() && Date.now() < end)
      await new Promise(resolve => setTimeout(resolve, 20));
    return {left: busy(), waiting: gate.waiting, held: gate.held, open: gate.open.size};
  };
  gate.retryAfter = raw => {
    const seconds = raw == null ? NaN : /^\d+$/.test(String(raw).trim())
      ? Number(raw) : (Date.parse(raw) - Date.now()) / 1000;
    return Number.isFinite(seconds) ? Math.max(0, seconds) : null;
  };
  // Wrap the loaded native service object once the app has loaded it.
  // Discover it by its public shape, not a minified export name or build hash.
  gate.wrap = urls => gate.wrapping ??= (async () => {
    let services;
    for (let attempt = 0; attempt < 3000; attempt++) {
      services = new Set();
      for (const [, value] of await (APP_EXPORTS)(urls)) {
        try {
          if (value && typeof value === 'object' && value.httpFetch
              && typeof value.httpFetch.fetch === 'function'
              && typeof value.httpFetch.cancel === 'function') services.add(value);
        } catch {}
      }
      if (services.size) break;
      await new Promise(resolve => setTimeout(resolve, 10));
    }
    if (services.size !== 1) {
      gate.wrapping = null;
      return {error: 'native HTTP service was not found exactly once'};
    }
    const service = [...services][0], original = service.httpFetch;
    // Cap'n Web posts a call's message before the call returns.
    const direct = (...call) => {
      gate.direct = true;
      try { return original.fetch(...call); } finally { gate.direct = false; }
    };
    service.httpFetch = new Proxy({}, {get(_target, key) {
      if (key === 'cancel') return async id => {
        const request = gate.requests.get(id);
        if (request) request.cancelled = true;
        return original.cancel(request?.nativeId ?? id);
      };
      if (key !== 'fetch') return original[key];
      return (id, options, ...rest) => {
        const request = {cancelled: false, native: null, nativeId: id};
        gate.requests.set(id, request);
        // One admitted dispatch; the permit is given back if no headers came.
        const send = async (token, nativeId, nativeOptions) => {
          let headers = false;
          request.nativeId = nativeId;
          request.native = null;
          try {
            if (request.cancelled) throw new DOMException('Aborted', 'AbortError');
            request.native = direct(nativeId, nativeOptions, ...rest);
            await gate.control({event: 'started', token, method: options?.method || 'GET'});
            const response = await request.native;
            const status = response.response?.status ?? response.responseStatus ?? response.status;
            await gate.control({event: 'headers', token, status,
              retry_after: gate.retryAfter(response.response?.headers?.get('retry-after'))});
            headers = true;
            if (request.cancelled) {
              response[Symbol.dispose]?.();
              throw new DOMException('Aborted', 'AbortError');
            }
            return {response, status};
          } finally {
            if (!headers) {
              original.cancel(nativeId).catch(() => {});
              request.native?.[Symbol.dispose]?.();
              await gate.control({event: 'cancel', token});
            }
          }
        };
        const operation = (async () => {
          try {
            let token = crypto.randomUUID();
            if ((await gate.admit(token, request)).uncontrolled) {
              request.native = direct(id, options, ...rest);
              return await request.native;
            }
            // On a 401 the host refreshes its token and resends unless retry
            // is 'never', a second HTTP request admission would not see. The
            // first dispatch goes without it; a 401 the caller allowed the
            // host to recover from goes again under a permit counting both
            // of the host's requests, with a fresh id as the app's own are.
            const first = await send(token, id, {...options, retry: 'never'});
            if (first.status !== 401 || options?.retry === 'never') return first.response;
            first.response[Symbol.dispose]?.();
            token = crypto.randomUUID();
            if ((await gate.admit(token, request, 2)).uncontrolled) {
              request.native = direct(crypto.randomUUID(), options, ...rest);
              return await request.native;
            }
            return (await send(token, crypto.randomUUID(), options)).response;
          } finally {
            gate.requests.delete(id);
          }
        })();
        operation[Symbol.dispose] = () => {
          request.cancelled = true;
          request.native?.[Symbol.dispose]?.();
        };
        return operation;
      };
    }});
    return {installed: true};
  })().catch(error => {
    gate.wrapping = null;
    return {error: String(error)};
  });
  return gate;
})()"""

GATE_WIRE_JS = r"""(() => {
  const ARGS = %(args)s;
  if (window !== window.top) return;
  (globalThis.__chatgptGateBeats ??= {})[ARGS.binding] ??= Date.now();
  if (globalThis.__chatgptHttpGate) {
    globalThis.__chatgptHttpGate.bindings.push(ARGS.binding);
    return;
  }
  const gate = globalThis.__chatgptHttpGate = %(gate)s;
  gate.bindings.push(ARGS.binding);
  const peers = new WeakMap(), hosts = new WeakMap();
  const ends = ['port1', 'port2'].map(key =>
    Object.getOwnPropertyDescriptor(MessageChannel.prototype, key).get);
  ['port1', 'port2'].forEach((key, index) => Object.defineProperty(
    MessageChannel.prototype, key, {configurable: true, enumerable: true, get() {
      const [one, two] = ends.map(end => end.call(this));
      peers.set(one, two);
      peers.set(two, one);
      return index ? two : one;
    }}));
  const send = MessagePort.prototype.postMessage;
  const watch = port => {
    const host = {port, next: 1, services: new Set(), http: null,
                  pending: new Map(), queue: []};
    hosts.set(port, host);
    port.addEventListener('message', event => {
      const data = decode(event.data);
      if (!Array.isArray(data) || (data[0] !== 'resolve' && data[0] !== 'reject')) return;
      const [kind, id, value] = data;
      if (kind === 'resolve' && host.services.has(id)
          && Array.isArray(value?.httpFetch) && value.httpFetch[0] === 'export')
        host.http = value.httpFetch[1];
      const request = host.pending.get(id);
      if (!request) return;
      host.pending.delete(id);
      const response = kind === 'resolve' && Array.isArray(value?.response)
        && value.response[0] === 'response' ? value.response[2] ?? {} : null;
      if (!response) {
        gate.control({event: 'cancel', token: request.token}).catch(() => {});
        return;
      }
      const header = (response.headers ?? []).find(
        entry => String(entry?.[0]).toLowerCase() === 'retry-after');
      gate.control({event: 'headers', token: request.token, status: response.status ?? 200,
                    retry_after: gate.retryAfter(header?.[1])}).catch(() => {});
    });
  };
  // Cap'n Web sends objects or JSON text, depending on the transport.
  const decode = message => {
    if (typeof message !== 'string') return message;
    try { return JSON.parse(message); } catch { return null; }
  };
  const classify = (host, message) => {
    if (!Array.isArray(message) || !['push', 'stream', 'pipe'].includes(message[0])) return null;
    const id = host.next++;
    const [kind, target, path, args] = Array.isArray(message[1]) ? message[1] : [];
    if (kind !== 'pipeline' || !Array.isArray(path)) return null;
    if (target === 0 && path.length === 1 && path[0] === 'services') host.services.add(id);
    const fetch = host.http !== null && target === host.http
        && path.length === 1 && path[0] === 'fetch'
      || host.services.has(target) && path.length === 2
        && path[0] === 'httpFetch' && path[1] === 'fetch';
    // The proxy admitted this one already. The first fetch the wire sees
    // means the app has loaded the service, so the proxy can take over and
    // later requests wait without holding the app's other RPC.
    if (!fetch || gate.direct) return null;
    gate.wrap(ARGS.urls);
    const options = Array.isArray(args) && args[1] && typeof args[1] === 'object' ? args[1] : {};
    // Its answer reaches the app directly, so a 401 cannot be sent again
    // here: the host's own resend (unless retry is 'never') is counted.
    return {id, token: crypto.randomUUID(), method: options.method || 'GET',
            starts: options.retry === 'never' ? 1 : 2};
  };
  // Only pushes take ids implicitly; a pull, release or answer names its ids.
  // One that names no held import passes, so the host can still answer the
  // request whose headers the held fetch is waiting for.
  const refers = (value, from) => Array.isArray(value)
      ? (value[0] === 'import' || value[0] === 'pipeline') && value[1] >= from
        || value.some(item => refers(item, from))
      : !!value && typeof value === 'object' && Object.values(value).some(item => refers(item, from));
  const independent = (message, from) => Array.isArray(message)
    && (message[0] === 'pull' || message[0] === 'release'
        ? message[1] < from
        : (message[0] === 'resolve' || message[0] === 'reject') && !refers(message.slice(2), from));
  // A message held this long has no caller left to throw to.
  const transmit = (host, {message, rest}) => {
    try { send.call(host.port, message, ...rest); } catch {}
  };
  const drain = async host => {
    while (host.queue.length) {
      const item = host.queue[0], {request} = item;
      let admitted = false;
      if (request) {
        // What queued behind an earlier fetch may name only sent imports now.
        host.queue = host.queue.filter((queued, index) => {
          if (index === 0 || queued.request || !independent(queued.decoded, request.id)) return true;
          transmit(host, queued);
          return false;
        });
        try {
          admitted = !(await gate.control({event: 'admit', token: request.token,
                                           starts: request.starts})).uncontrolled;
        } catch {
          // Refused (the owner's off file, an unavailable state, a lost
          // controller): the host rejects an unknown method, and the app
          // sees its request fail without any HTTP dispatch.
          item.decoded[1][2] = ['__chatgptHttpGateRefused'];
        }
        if (admitted) host.pending.set(request.id, request);
        if (typeof item.message === 'string') item.message = JSON.stringify(item.decoded);
      }
      transmit(host, item);
      host.queue.shift();
      if (request) gate.held--;
      if (admitted)
        gate.control({event: 'started', token: request.token, method: request.method}).catch(() => {});
    }
  };
  MessagePort.prototype.postMessage = function (message, ...rest) {
    const host = hosts.get(this);
    if (!host) return send.call(this, message, ...rest);
    const decoded = decode(message), next = host.next, request = classify(host, decoded);
    if (!request && (!host.queue.length || independent(decoded, host.queue[0].request.id))) {
      // Cap'n Web counts an import only once its send returned.
      try { return send.call(this, message, ...rest); }
      catch (error) { host.next = next; throw error; }
    }
    host.queue.push({message, rest, decoded, request});
    if (request) gate.held++;
    if (host.queue.length === 1) drain(host);
  };
  const post = window.postMessage;
  window.postMessage = function (data, ...rest) {
    const port = data?.type === 'connect-app-host' ? peers.get(data.port) : undefined;
    if (port && !hosts.has(port)) watch(port);
    return post.call(this, data, ...rest);
  };
})()"""

GATE_PROXY_JS = r"""(async () => {
  const ARGS = %(args)s;
  const gate = globalThis.__chatgptHttpGate ??= %(gate)s;
  const wrapped = await gate.wrap(ARGS.urls);
  if (wrapped.error) return wrapped;
  if (!gate.bindings.includes(ARGS.binding)) gate.bindings.push(ARGS.binding);
  return {installed: true};
})()"""
GATE_CORE_JS = GATE_CORE_JS.replace("APP_EXPORTS", APP_EXPORTS_JS)


def matching_windows(windows, selector):
    exact = [t for t in windows if t["id"].lower() == selector.lower()]
    if exact:
        return exact
    if re.fullmatch(r"[0-9a-f]{32}|[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", selector, re.I):
        return []
    matches = [t for t in windows if len(selector) >= 8
               and t["id"].lower().startswith(selector.lower())]
    return matches if len(matches) == 1 else []


def attach(port=PORT, window=None):
    if not port_alive(port):
        return None, (f"ChatGPT app is not reachable on CDP port {port}. "
                      "Start it explicitly: python3 scripts/ask.py up")
    windows = chat_targets(port)
    if not windows:
        return None, ("app is up but has no chat window (only the mascot / "
                      "side panel). Open a ChatGPT window and retry.")
    if window:
        matches = matching_windows(windows, window)
        if not matches:
            return None, (f"no chat window whose id starts with {window!r} "
                          f"(open ones: {', '.join(t['id'][:8] for t in windows)})")
        return connect(matches[0]), matches[0]
    return connect(windows[0]), windows[0]


def window_live(state):
    return bool(state.get("composer")) and bool(state.get("picker"))


def switch_to_chatgpt(ws, wait_s=MODE_SWITCH_S):
    total = MODE_MENU_S + wait_s + NAVIGATION_WAIT_S
    deadline = time.monotonic() + total
    until = getattr(ws, "until", None)
    try:
        with until(deadline) if until else contextlib.nullcontext():
            return _switch_to_chatgpt(ws, wait_s, deadline)
    except TimeoutError:
        return {}, (f"the page did not answer within "
                    f"{total}s of the switch starting")
    except OSError as exc:
        return {}, (f"its connection to the page failed during the switch "
                    f"({type(exc).__name__}: {exc})")


def _composer_in_picker_form(ws):
    return ws.evaluate(r"""(() => {
      const e = document.querySelector('%s');
      const f = e && e.closest('form');
      if (!f) return false;
      const buttons = [...f.querySelectorAll('button')];
      const label = b => b.getAttribute('aria-label') || '';
      return buttons.some(b => new RegExp(%s).test(label(b))
                               && (b.innerText || '').trim() !== '')
        && buttons.some(b => new RegExp(%s).test(label(b)));
    })()""" % (COMPOSER, json.dumps(MODEL_BUTTON_LABEL),
               json.dumps(SEND_LABEL))) is True


def _switch_to_chatgpt(ws, wait_s, deadline):
    opened = ws.evaluate(r"""(() => {
      const b = [...document.querySelectorAll('button')].filter(b =>
        b.offsetParent !== null
        && new RegExp(%s).test(b.getAttribute('aria-label') || ''));
      if (b.length !== 1) return 'no mode button';
      b[0].dispatchEvent(new PointerEvent('pointerdown',
        {bubbles: true, cancelable: true, button: 0, pointerType: 'mouse'}));
      return 'opened';
    })()""" % json.dumps(MODE_TRIGGER_LABEL))
    if opened != "opened":
        return {}, f"its mode menu did not open ({opened})"
    picked = None
    for _ in range(MODE_MENU_S * 2):
        if time.monotonic() >= deadline:
            break
        pause(0.5)
        picked = ws.evaluate(r"""(() => {
          const i = [...document.querySelectorAll('%s')].filter(i =>
            ((i.innerText || '').trim().split('\n')[0] || '') === %s);
          if (i.length !== 1) return 'no ' + %s + ' item';
          i[0].click();
          return 'picked';
        })()""" % (MODE_ITEM, json.dumps(MODE_CHATGPT), json.dumps(MODE_CHATGPT)))
        if picked == "picked":
            break
    if picked != "picked":
        return {}, f"its mode menu showed {picked}"
    state = {}
    chosen = time.monotonic() + wait_s
    while time.monotonic() < min(chosen, deadline) and not late():
        pause(0.5)
        state = read_state(ws)
        if state.get("app_mode") == "chatgpt":
            break
    else:
        return state, (f"its mode button did not read ChatGPT within "
                       f"{wait_s}s of choosing it")
    navigate(ws, MAIN_URL)
    back = min(deadline, time.monotonic() + NAVIGATION_WAIT_S)
    while time.monotonic() < back and not late():
        pause(0.5)
        state = read_state(ws)
        if (state.get("app_mode") == "chatgpt" and window_live(state)
                and not state.get("user_turns")
                and not state.get("assistant_turns")
                and _composer_in_picker_form(ws)):
            return state, None
    return state, (f"after choosing it, the index page did not come back "
                   f"as a clean ChatGPT chat with its composer and model "
                   f"picker and send control in one form within "
                   f"{NAVIGATION_WAIT_S}s")


def exclusive_lock(handle):
    if cdp._bound is None:
        fcntl.flock(handle, fcntl.LOCK_EX)
        return
    while True:
        left = cdp._left()
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return
        except BlockingIOError:
            pause(min(0.02, left))


class WindowLock:

    def __init__(self, port, target_id):
        self.path = os.path.join(LOCK_DIR, f"{port}-{target_id}.lock")
        self.handle = None

    def acquire(self, block=False):
        os.makedirs(LOCK_DIR, exist_ok=True)
        handle = open(self.path, "a+")
        try:
            if block:
                exclusive_lock(handle)
            else:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except TimeoutError:
            handle.close()
            raise
        except OSError:
            handle.close()
            return False
        self.handle = handle
        return True

    def release(self):
        if self.handle:
            fcntl.flock(self.handle, fcntl.LOCK_UN)
            self.handle.close()
            self.handle = None

    @staticmethod
    def busy(port, target_id):
        probe = WindowLock(port, target_id)
        if probe.acquire():
            probe.release()
            return False
        return True


def managed_profile(port):
    return os.path.join(CACHE_DIR, f"instance-{port}")


def managed_home(port):
    return os.path.join(HOMES_DIR, f"home-{port}")


def _draft_state_file(name):
    return (name in (DRAFT_STATE, DRAFT_STATE + ".bak")
            or (name.startswith("." + DRAFT_STATE + ".") and ".tmp-" in name))


def profile_in_use(port):
    flag = f"--user-data-dir={managed_profile(port)}"
    return any(flag in command.split() for _start, command
               in _processes().values())


def prepare_home(port):
    home = managed_home(port)
    os.makedirs(home, mode=0o700, exist_ok=True)
    for path in (HOMES_DIR, home):
        if os.path.islink(path) or not os.path.isdir(path):
            raise OSError(f"{path} is not a directory of this script's own")
        os.chmod(path, 0o700)
    why = delete_draft_row(home)
    if why:
        print(f"chatgpt-app: {why}", file=sys.stderr)
    account = keep_account(os.path.join(home, DRAFT_STATE))
    for name in os.listdir(home):
        path = os.path.join(home, name)
        if _draft_state_file(name) and not os.path.isdir(path):
            os.unlink(path)
    if account:
        path = os.path.join(home, DRAFT_STATE)
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump({"electron-persisted-atom-state": account}, handle)
        except OSError as exc:
            print(f"chatgpt-app: could not keep the account in {path}: {exc}",
                  file=sys.stderr)
    why = set_chatgpt_mode(home)
    if why:
        print(f"chatgpt-app: {why}", file=sys.stderr)
    return home


def delete_draft_row(home):
    path = os.path.join(home, DRAFT_DB)
    if not os.path.exists(path):
        return None
    try:
        database = sqlite3.connect(f"file:{quote(path)}?mode=rw", uri=True,
                                   timeout=5)
        try:
            with database:
                if database.execute("SELECT 1 FROM sqlite_master WHERE type = "
                                    "'table' AND name = 'settings'").fetchone():
                    database.execute("DELETE FROM settings WHERE scope = ? "
                                     "AND key = ?", DRAFT_ROW)
        finally:
            database.close()
    except sqlite3.Error as exc:
        return f"could not delete the app's draft from {path}: {exc}"
    return None


def keep_account(path):
    try:
        with open(path, encoding="utf-8") as handle:
            atoms = json.load(handle).get("electron-persisted-atom-state")
    except (OSError, ValueError, AttributeError):
        return {}
    if not isinstance(atoms, dict):
        return {}
    return {name: atoms[name] for name in ACCOUNT_ATOMS if name in atoms}


def set_chatgpt_mode(home):
    path = os.path.join(home, "config.toml")
    try:
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
    except FileNotFoundError:
        text = ""
    except OSError as exc:
        return f"could not read {path}: {exc}"
    try:
        before = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        return f"{path} is not TOML this script can edit ({exc})"
    desktop = before.get("desktop")
    if desktop is not None and not isinstance(desktop, dict):
        return f"{path} holds `desktop` as something other than a table"
    if all(_setting_equal((desktop or {}).get(k), v)
           for k, v in DESKTOP_SETTINGS.items()):
        return None
    lines = text.splitlines(keepends=True)
    if lines and not lines[-1].endswith("\n"):
        lines[-1] += "\n"
    for key, value in DESKTOP_SETTINGS.items():
        if _setting_equal((desktop or {}).get(key), value):
            continue
        entry = f"{key} = {json.dumps(value)}\n"
        start = next((i for i, line in enumerate(lines)
                      if re.match(r"\s*\[\s*desktop\s*\]\s*(#.*)?$", line)),
                     None)
        if start is None:
            lines += (["\n"] if lines else []) + ["[desktop]\n", entry]
            continue
        end = next((i for i in range(start + 1, len(lines))
                    if re.match(r"\s*\[", lines[i])), len(lines))
        hit = next((i for i in range(start + 1, end) if re.match(
            r'\s*"?%s"?\s*=' % key, lines[i])), None)
        if hit is None:
            lines.insert(start + 1, entry)
        else:
            lines[hit] = entry
    edited = "".join(lines)
    expected = dict(before, desktop=dict(desktop or {}, **DESKTOP_SETTINGS))
    try:
        if tomllib.loads(edited) != expected:
            raise ValueError("the edit changed more than its keys")
    except (tomllib.TOMLDecodeError, ValueError) as exc:
        return f"could not set ChatGPT mode in {path}: {exc}"
    tmp = f"{path}.tmp-{os.getpid()}"
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(edited)
        os.replace(tmp, path)
    except OSError as exc:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        return f"could not write {path}: {exc}"
    return None


def _home_record(port):
    return os.path.join(LOCK_DIR, f"home-{port}.json")


def _click_records(port):
    prefix = os.path.basename(_home_record(port)) + ".click-"
    try:
        names = os.listdir(LOCK_DIR)
    except FileNotFoundError:
        return []
    return [os.path.join(LOCK_DIR, n) for n in names if n.startswith(prefix)]


def _ended_clicks(port):
    ended = []
    for record in _click_records(port):
        try:
            handle = open(record)
        except FileNotFoundError:
            continue
        except OSError:
            ended.append(record)
            continue
        with handle:
            try:
                fcntl.flock(handle, fcntl.LOCK_SH | fcntl.LOCK_NB)
            except OSError:
                continue
            cleared = os.fstat(handle.fileno()).st_nlink == 0
            fcntl.flock(handle, fcntl.LOCK_UN)
        if not cleared:
            ended.append(record)
    return ended


def _restart_pending(port):
    if _ended_clicks(port):
        return (f"port {port} is off its home until the reaper quits it and a "
                f"later start clears its draft, since a send there may have "
                f"left text in its composer; rerun shortly")
    return None


@contextlib.contextmanager
def _alarm_held():
    previous = signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGALRM})
    try:
        yield
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, previous)


def _mark_click(clock):
    if clock.port not in MANAGED_PORTS:
        return
    clock.click_record = f"{_home_record(clock.port)}.click-{clock.attempt_id}"
    os.makedirs(LOCK_DIR, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".state-", dir=LOCK_DIR)
    handle = os.fdopen(fd, "w", encoding="utf-8")
    try:
        fcntl.flock(handle, fcntl.LOCK_EX)
        os.fchmod(handle.fileno(), 0o600)
        json.dump({"port": clock.port,
                   "window": getattr(clock, "target_id", None)}, handle)
        handle.flush()
        os.fsync(handle.fileno())
        os.replace(temporary, clock.click_record)
        sync_directory(LOCK_DIR)
    except BaseException:
        with _alarm_held():
            for path in (temporary, clock.click_record):
                try:
                    os.unlink(path)
                except FileNotFoundError:
                    pass
            clock.click_record = None
            handle.close()
        raise
    clock.click_handle = handle


def _end_click(clock):
    handle = getattr(clock, "click_handle", None)
    if handle:
        handle.close()
        clock.click_handle = None


def _clear_click(clock, clicked=None):
    record = getattr(clock, "click_record", None)
    if not record or (clicked is not False
                      and getattr(clock, "composer", "clean") != "clean"):
        return
    with _alarm_held():
        try:
            os.unlink(record)
        except FileNotFoundError:
            pass
        clock.click_record = None
        _end_click(clock)


def desktop_settings(home):
    try:
        with open(os.path.join(home, "config.toml"), "rb") as handle:
            desktop = tomllib.load(handle).get("desktop")
    except (OSError, tomllib.TOMLDecodeError):
        desktop = None
    if not isinstance(desktop, dict):
        desktop = {}
    return {key: desktop.get(key) for key in DESKTOP_SETTINGS}


def start_managed(port, wait_s=40, headless=False, foreground=False):
    record = _home_record(port)
    os.makedirs(LOCK_DIR, exist_ok=True)
    try:
        os.unlink(record)
    except FileNotFoundError:
        pass
    os.makedirs(CACHE_DIR, exist_ok=True)
    home = prepare_home(port)
    for stale in _click_records(port):
        try:
            os.unlink(stale)
        except FileNotFoundError:
            pass
    settings = desktop_settings(home)
    ok, msg = launch(port, wait_s=wait_s, profile=managed_profile(port),
                     headless=headless, home=home, foreground=foreground)
    pid = port_alive(port) and instance_pid(port)
    since = _start_time(pid) if pid else None
    if since:
        tmp = f"{record}.tmp-{os.getpid()}"
        with open(tmp, "w") as handle:
            json.dump({"pid": pid, "start": list(since),
                       "settings": settings}, handle)
        os.replace(tmp, record)
    return ok, msg


def on_home(port):
    try:
        with open(_home_record(port)) as handle:
            record = json.load(handle)
    except (OSError, ValueError):
        return False
    pid = instance_pid(port)
    if not pid or not isinstance(record, dict) or record.get("pid") != pid:
        return False
    since = _start_time(pid)
    settings = record.get("settings")
    return (since is not None and list(since) == record.get("start")
            and isinstance(settings, dict)
            and settings.keys() == DESKTOP_SETTINGS.keys()
            and all(_setting_equal(settings[k], v)
                    for k, v in DESKTOP_SETTINGS.items()))


def managed_ports():
    return [p for p in MANAGED_PORTS if port_alive(p)]


def worker_ports(inspection=False):
    return [p for p in managed_ports() if not signing_in(p) and on_home(p)
            and (inspection or not _restart_pending(p))]


def is_managed(port):
    pid = instance_pid(port)
    if not pid:
        return False
    cmd = process_run(["ps", "-p", str(pid), "-o", "command="],
                         capture_output=True, text=True).stdout
    return f"--user-data-dir={managed_profile(port)}" in cmd


def grow(max_instances=DEFAULT_MAX_INSTANCES, wait_s=40, inspection=False):
    grow.quitting = []
    grow.claimed = None
    alloc = WindowLock(0, "allocate")
    alloc.acquire(block=True)
    try:
        if inspection:
            for scan in worker_ports(inspection=True):
                lifecycle = WindowLock(scan, "lifecycle")
                lifecycle.acquire(block=True)
                try:
                    if not _takeable(scan, inspection=True):
                        continue
                    try:
                        windows = chat_targets(scan)
                    except OSError:
                        continue
                    grow.claimed = _claim_from(scan, windows, None, inspection=True)
                    if grow.claimed:
                        mark_used(scan)
                        return scan, "reused a ready running managed instance"
                finally:
                    lifecycle.release()
        if len(managed_ports()) >= max_instances:
            return None, f"already at --max-instances {max_instances}"
        for port in MANAGED_PORTS:
            lifecycle = WindowLock(port, "lifecycle")
            lifecycle.acquire(block=True)
            try:
                if port_alive(port) or signing_in(port):
                    continue
                if profile_in_use(port):
                    grow.quitting.append(port)
                    continue
                ok, msg = start_managed(port, wait_s=wait_s)
                if ok:
                    mark_used(port)
                    start_reaper()
                    return port, f"started a managed instance on port {port}"
                return None, msg
            finally:
                lifecycle.release()
        return None, "no free managed port"
    finally:
        alloc.release()


def up_managed(port):
    alloc = WindowLock(0, "allocate")
    alloc.acquire(block=True)
    lifecycle = WindowLock(port, "lifecycle")
    lifecycle.acquire(block=True)
    try:
        if port_alive(port):
            pending = _restart_pending(port)
            if pending:
                _start_reaper_quietly()
                return False, pending
            if on_home(port):
                return True, f"already up on CDP port {port}, on its own home"
            return False, (f"port {port} is up but was not started on its own "
                           f"home by this script, or not with its plain-text "
                           f"composer, so no claim takes it; quit it with "
                           f"`ask.py down --port {port}` and rerun")
        if signing_in(port):
            return False, f"a signin is running on port {port}"
        if profile_in_use(port):
            return False, (f"an instance on port {port}'s profile is still "
                           f"starting or quitting; rerun shortly")
        ok, msg = start_managed(port)
        if ok:
            mark_used(port)
            start_reaper()
        return ok, msg
    finally:
        lifecycle.release()
        alloc.release()


SIGNIN = "signin"
SIGNIN_WAIT_S = 900


def signing_in(port):
    path = os.path.join(LOCK_DIR, f"{port}-{SIGNIN}.lock")
    try:
        handle = open(path)
    except OSError:
        return False
    with handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return True
        fcntl.flock(handle, fcntl.LOCK_UN)
        return False


def signin(port, wait_s=SIGNIN_WAIT_S):
    me = WindowLock(port, SIGNIN)
    if not me.acquire():
        return 1, f"a signin is already running on port {port}"
    try:
        alloc = WindowLock(0, "allocate")
        alloc.acquire(block=True)
        try:
            if port_alive(port) or profile_in_use(port):
                return 1, (f"an instance is up on port {port}; quit it with "
                           f"`ask.py down --port {port}` once no run uses "
                           f"it, then sign in again")
            ok, msg = start_managed(port, wait_s=40, headless=False,
                                    foreground=True)
        finally:
            alloc.release()
        if not ok:
            return 1, msg
        try:
            target = main_target(port)
            if target:
                raise_window(port, target["id"])
        except OSError:
            pass
        print(f"chatgpt-app: sign in to ChatGPT in the window that opened "
              f"(port {port}), which is quit once a composer shows",
              file=sys.stderr)
        deadline = time.time() + wait_s
        while time.time() < deadline and port_alive(port):
            target = main_target(port)
            try:
                state = read_state(connect(target)) if target else {}
            except OSError:
                state = {}
            if state.get("composer"):
                stop_instance(port)
                return 0, f"port {port} is signed in"
            pause(2)
        if port_alive(port):
            stop_instance(port)
        return 3, f"port {port} was not signed in"
    finally:
        me.release()


def mark_used(port):
    if port not in MANAGED_PORTS:
        return
    os.makedirs(LOCK_DIR, exist_ok=True)
    with open(os.path.join(LOCK_DIR, f"used-{port}"), "a"):
        pass
    os.utime(os.path.join(LOCK_DIR, f"used-{port}"))


def idle_seconds(port):
    try:
        return time.time() - os.path.getmtime(
            os.path.join(LOCK_DIR, f"used-{port}"))
    except OSError:
        return 0.0


WORK_MARK_VARIABLE = "AGENT_HARNESS_WORK"


def start_reaper():
    environment = {key: value for key, value in os.environ.items() if key != WORK_MARK_VARIABLE}
    subprocess.Popen([sys.executable, os.path.abspath(__file__), "reap"],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True, env=environment)


def _start_reaper_quietly():
    try:
        start_reaper()
    except OSError:
        pass


def _processes():
    out = process_run(["ps", "-axo", "pid=,lstart=,command="],
                         capture_output=True, text=True).stdout
    rows = {}
    for line in out.splitlines():
        parts = line.split(None, 6)
        if len(parts) < 7 or not parts[0].isdigit():
            continue
        try:
            started = time.mktime(time.strptime(" ".join(parts[1:6]),
                                                "%a %b %d %H:%M:%S %Y"))
        except ValueError:
            continue
        rows[int(parts[0])] = (started, " ".join(parts[6].split()))
    return rows


PROC_PIDTBSDINFO = 3


class _BSDInfo(ctypes.Structure):
    _fields_ = [("flags", ctypes.c_uint32), ("status", ctypes.c_uint32),
                ("xstatus", ctypes.c_uint32), ("pid", ctypes.c_uint32),
                ("ppid", ctypes.c_uint32), ("uid", ctypes.c_uint32),
                ("gid", ctypes.c_uint32), ("ruid", ctypes.c_uint32),
                ("rgid", ctypes.c_uint32), ("svuid", ctypes.c_uint32),
                ("svgid", ctypes.c_uint32), ("rfu_1", ctypes.c_uint32),
                ("comm", ctypes.c_char * 16), ("name", ctypes.c_char * 32),
                ("nfiles", ctypes.c_uint32), ("pgid", ctypes.c_uint32),
                ("pjobc", ctypes.c_uint32), ("e_tdev", ctypes.c_uint32),
                ("e_tpgid", ctypes.c_uint32), ("nice", ctypes.c_int32),
                ("start_tvsec", ctypes.c_uint64),
                ("start_tvusec", ctypes.c_uint64)]


def _process_info(pid):
    try:
        libproc = ctypes.CDLL("/usr/lib/libproc.dylib", use_errno=True)
    except OSError:
        return None
    info = _BSDInfo()
    got = libproc.proc_pidinfo(ctypes.c_int(pid), PROC_PIDTBSDINFO,
                               ctypes.c_uint64(0), ctypes.byref(info),
                               ctypes.sizeof(info))
    if got != ctypes.sizeof(info) or info.pid != pid:
        return None
    return info


def _start_time(pid):
    info = _process_info(pid)
    if info is None:
        return None
    return int(info.start_tvsec), int(info.start_tvusec)


def _is_modifier_monitor(command):
    return command.split(" --", 1)[0] == (
        f"{APP}/Contents/Resources/native/bare-modifier-monitor")


def _modifier_monitors(pid, since):
    if _start_time(pid) != since:
        return {}
    monitors = {}
    for hp, (_, command) in _processes().items():
        if not _is_modifier_monitor(command):
            continue
        info = _process_info(hp)
        if info is None or info.ppid != pid:
            continue
        start = int(info.start_tvsec), int(info.start_tvusec)
        if start >= since:
            monitors[hp] = start
    return monitors if _start_time(pid) == since else {}


def _signal_if_modifier_monitor(pid, start):
    if _start_time(pid) != start:
        return False
    command = _command(pid)
    if command is None or not _is_modifier_monitor(command):
        return False
    if _start_time(pid) != start:
        return False
    try:
        os.kill(pid, signal.SIGTERM)
    except OSError:
        return False
    return True


def _is_crash_helper(command, port):
    database = f"--database={os.path.join(managed_profile(port), 'Crashpad')}"
    program = command.split(" --", 1)[0]
    return program.endswith("crashpad_handler") and database in command.split()


def instance_helpers(port, pid):
    rows = _processes()
    if pid not in rows:
        return []
    since = rows[pid][0]
    return sorted(hp for hp, (started, command) in rows.items()
                  if hp != pid and started >= since
                  and _is_crash_helper(command, port))


def _command(pid):
    out = process_run(["ps", "-p", str(pid), "-o", "command="],
                         capture_output=True, text=True).stdout
    return " ".join(out.split()) or None


def _signal_if_helper(pid, port, since):
    start = _start_time(pid)
    if start is None or start < since:
        return False
    command = _command(pid)
    if command is None or not _is_crash_helper(command, port):
        return False
    if _start_time(pid) != start:
        return False
    try:
        os.kill(pid, signal.SIGTERM)
    except OSError:
        return False
    return True


def stop_instance(port, wipe=False, wait_s=15):
    if port not in MANAGED_PORTS:
        return
    try:
        os.unlink(_home_record(port))
    except FileNotFoundError:
        pass
    _quit_with_helpers(port, wipe=wipe, wait_s=wait_s)


def _quit_with_helpers(port, wipe=False, wait_s=15):
    pid = instance_pid(port)
    since = _start_time(pid) if pid else None
    helpers = instance_helpers(port, pid) if since else []
    track_monitors = bool(since and port in MANAGED_PORTS and is_managed(port))
    monitors = _modifier_monitors(pid, since) if track_monitors else {}
    if pid:
        process_run(["kill", "-TERM", str(pid)], check=False)
    for _ in range(wait_s * 2):
        if track_monitors and _start_time(pid) == since:
            monitors.update(_modifier_monitors(pid, since))
        if not port_alive(port) and (not track_monitors or _start_time(pid) != since):
            break
        pause(0.5)
    if helpers and not port_alive(port):
        for hp in helpers:
            _signal_if_helper(hp, port, since)
    if monitors and not port_alive(port):
        for hp, start in monitors.items():
            _signal_if_modifier_monitor(hp, start)
    if wipe:
        shutil.rmtree(managed_profile(port), ignore_errors=True)
    return pid


def reap_once(idle_s=IDLE_SECONDS):
    return [port for port in managed_ports()
            if is_managed(port) and not signing_in(port)
            and (_restart_pending(port) or idle_seconds(port) >= idle_s)
            and quit_if_free(port, idle_s=idle_s)]


def quit_if_free(port, idle_s=None, wipe=False):
    lifecycle = WindowLock(port, "lifecycle")
    lifecycle.acquire(block=True)
    try:
        if not port_alive(port) or signing_in(port):
            return False
        if idle_s is not None and not _restart_pending(port) \
                and idle_seconds(port) < idle_s:
            return False
        locks = [WindowLock(port, t["id"]) for t in chat_targets(port)]
        held = [lock for lock in locks if lock.acquire()]
        try:
            if len(held) != len(locks):
                return False
            stop_instance(port, wipe=wipe)
            return True
        finally:
            for lock in held:
                lock.release()
    finally:
        lifecycle.release()


def reap(idle_s=IDLE_SECONDS, every_s=60):
    me = WindowLock(0, "reaper")
    if not me.acquire():
        return 0
    try:
        while managed_ports():
            reap_once(idle_s)
            pause(every_s)
    finally:
        me.release()
    return 0


def retire(port):
    alloc = WindowLock(0, "allocate")
    alloc.acquire(block=True)
    try:
        quit_if_free(port, wipe=True)
    finally:
        alloc.release()


def claim(port=PORT, window=None, wait=DEFAULT_WAIT,
          max_instances=DEFAULT_MAX_INSTANCES, pinned=False, inspection=False):
    claim.signed_out = None
    claim.wrong_mode = None
    claim.restart_pending = None
    claim.work_refused = False
    claim.passed_pages = {}
    deadline = time.monotonic() + max(wait, 0)
    reason = "app is up but has no chat window"
    grown = False
    alive = 0
    quitting = []
    reaping = False
    work_only = set()
    while True:
        ports = [port] if pinned or window else worker_ports(inspection)
        if inspection and not (pinned or window) and not ports:
            reason = ("no running managed instance" if not managed_ports() else
                      "running managed instances are signing in or have no verified home")
        signed_out = None
        for scan in ports:
            lifecycle = WindowLock(scan, "lifecycle")
            lifecycle.acquire(block=True)
            try:
                if not _takeable(scan, inspection):
                    if port_alive(scan) and scan in MANAGED_PORTS \
                            and not signing_in(scan):
                        claim.restart_pending = _restart_pending(scan)
                        reason = claim.restart_pending or (
                            f"the instance on port {scan} was not started "
                            f"on its own home by this script, or not with "
                            f"its plain-text composer, so it is never used; "
                            f"quit it with `ask.py down --port {scan}`")
                        if pinned or window:
                            if claim.restart_pending:
                                _start_reaper_quietly()
                            return None, reason, None
                    continue
                try:
                    windows = chat_targets(scan)
                except OSError as exc:
                    reason = f"could not list chat windows on port {scan}: {exc}"
                    continue
                if window:
                    windows = matching_windows(windows, window)
                    if not windows:
                        return None, (f"no chat window whose id starts with "
                                      f"{window!r}"), None
                claimed = _claim_from(scan, windows, window, inspection=inspection)
                if claimed:
                    mark_used(scan)
                    return claimed
                if _claim_from.refused:
                    return None, _claim_from.refused, None
                if _claim_from.signed_out:
                    signed_out = signed_out or scan
                if _claim_from.work_only:
                    work_only.add(scan)
                else:
                    work_only.discard(scan)
                reason = _claim_from.reason or reason
            finally:
                lifecycle.release()
        if signed_out:
            claim.signed_out = signed_out
            quit_if_free(signed_out)
            return None, (f"the managed instance on port {signed_out} is not "
                          f"signed in: its own CODEX_HOME "
                          f"({managed_home(signed_out)}) holds no ChatGPT "
                          f"session; nothing was sent"), None
        if not (pinned or window) and (
                not grown or reaping and (
                    len(managed_ports()) < alive
                    or not all(map(profile_in_use, quitting)))):
            if inspection:
                new_port, msg = grow(max_instances, inspection=True)
                if grow.claimed:
                    return grow.claimed
            else:
                new_port, msg = grow(max_instances)
            grown = new_port is None
            alive = len(managed_ports())
            quitting = list(getattr(grow, "quitting", ()))
            if new_port:
                if inspection:
                    msg += f"; no ready running managed window: {reason}"
                print(f"chatgpt-app: {msg}", file=sys.stderr)
                continue
            reason = f"{reason}; {msg}"
        running = [port] if pinned or window else managed_ports()
        if (grown or pinned or window) and running \
                and set(running) <= work_only:
            claim.wrong_mode = (min(work_only), True)
            claim.work_refused = True
            return None, reason, None
        pending = None if pinned or window else next(
            filter(None, map(_restart_pending, managed_ports())), None)
        if pending and not reaping:
            _start_reaper_quietly()
            reaping = True
        reachable = (port_alive(port) if pinned or window
                     else bool(worker_ports(inspection)))
        if not reachable and pending:
            claim.restart_pending = pending
            if time.monotonic() >= deadline or late():
                return None, pending, None
            pause(2)
            continue
        if not reachable:
            return None, (f"ChatGPT app is not reachable on CDP port {port}. "
                          "Start it explicitly: python3 scripts/ask.py up"), None
        if time.monotonic() >= deadline or late():
            return None, reason, None
        pause(2)


def _takeable(port, inspection=False):
    if not port_alive(port):
        return False
    if port in MANAGED_PORTS:
        return not signing_in(port) and on_home(port) and (
            inspection or not _restart_pending(port))
    return True


def _claim_from(port, windows, window, inspection=False):
    _claim_from.reason = None
    _claim_from.refused = None
    _claim_from.signed_out = False
    _claim_from.work_only = None
    for target in windows:
        lock = WindowLock(port, target["id"])
        if not lock.acquire():
            _claim_from.reason = "every chat window is busy"
            continue
        if _clicked_since(port, lock, inspection):
            return None
        try:
            ws = connect(target)
        except OSError as exc:
            lock.release()
            _claim_from.reason = f"could not attach to {target['id'][:8]}: {exc}"
            continue
        state = read_state(ws)
        if state.get("policy"):
            dismiss_policy(ws)
            state = read_state(ws)
        if state.get("login") and port in MANAGED_PORTS:
            lock.release()
            _claim_from.signed_out = True
            continue
        if state.get("app_mode") == "codex":
            managed = port in MANAGED_PORTS and on_home(port)
            why = "it is not a managed instance, so its mode is left alone"
            if managed:
                state, why = switch_to_chatgpt(ws)
            if why:
                lock.release()
                claim.wrong_mode = (port, managed)
                _claim_from.refused = (
                    f"window {target['id'][:8]} on port {port} is in the "
                    f"app's Codex mode, not ChatGPT mode, and was not "
                    f"switched: {why}; nothing was sent")
                return None
            print(f"chatgpt-app: switched window {target['id'][:8]} on port "
                  f"{port} from Codex mode to ChatGPT mode", file=sys.stderr)
        if state.get("app_mode") == "work" and not (inspection
                                                    and state.get("picker")):
            if _pass_over_work(ws, target, port, window, state, lock):
                return None
            continue
        if not window_live(state) and not window:
            lock.release()
            _claim_from.reason = (f"window {target['id'][:8]} is a closed "
                                  "window's leftover page")
            continue
        if inspection:
            target["port"] = port
            return ws, target, lock
        if state.get("mode_label") is None and port in MANAGED_PORTS:
            state = show_sidebar(ws, state)
            if state.get("app_mode") == "work":
                if _pass_over_work(ws, target, port, window, state, lock):
                    return None
                continue
        if state.get("mode_label") != MODE_CHATGPT:
            _page_passed_over(ws, target, port, state)
            lock.release()
            shown = state.get("mode_label")
            _claim_from.reason = (
                f"window {target['id'][:8]} on port {port} "
                + (f"has a mode button reading \"{shown}\"" if shown
                   else "shows no mode button")
                + f", and a send takes only one reading \"{MODE_CHATGPT}\"")
            if window:
                _claim_from.refused = f"{_claim_from.reason}; nothing was sent"
                return None
            continue
        if state.get("user_turns") or state.get("assistant_turns"):
            if port in MANAGED_PORTS and not state.get("generating"):
                if reset_chat(ws):
                    if _clicked_since(port, lock):
                        return None
                    target["port"] = port
                    return ws, target, lock
                _claim_from.reason = (f"window {target['id'][:8]} carries a "
                                      "conversation and did not come back as "
                                      "a clean chat when navigated to the "
                                      "index page")
            else:
                _claim_from.reason = (f"window {target['id'][:8]} already "
                                      "carries a conversation, and a prompt "
                                      "gets a clean one")
                if window and not state.get("generating"):
                    _claim_from.refused = (
                        f"window {target['id'][:8]} carries a conversation "
                        f"and is not a managed worker, so it is never reset "
                        f"and never typed into; drop --window")
            lock.release()
            continue
        if _clicked_since(port, lock):
            return None
        target["port"] = port
        return ws, target, lock
    return None


def _page_passed_over(ws, target, port, state):
    seen = read_page(ws) or {"mode_label": state.get("mode_label"),
                             "access": None, "visibility": None}
    new = target["id"] not in claim.passed_pages
    if new:
        claim.passed_pages[target["id"]] = dict(seen, port=port,
                                                target_id=target["id"])
    return seen, new


def _pass_over_work(ws, target, port, window, state, lock):
    seen, new = _page_passed_over(ws, target, port, state)
    lock.release()
    _claim_from.work_only = port
    why = (f"window {target['id'][:8]} on port {port} shows "
           f"\"{MODE_WORK}\", not \"{MODE_CHATGPT}\" "
           f"({access_text(seen['access'])}): the app finds Chat "
           f"unavailable there, so no send can run; nothing was sent")
    if new:
        print(f"chatgpt-app: {why}", file=sys.stderr)
    if window:
        claim.wrong_mode = (port, port in MANAGED_PORTS)
        claim.work_refused = True
        _claim_from.refused = why
        return True
    _claim_from.reason = why
    return False


def show_sidebar(ws, state):
    opened = ws.evaluate(r"""(() => {
      const b = [...document.querySelectorAll('button')].find(b =>
        b.offsetParent !== null
        && new RegExp(%s).test(b.getAttribute('aria-label') || ''));
      if (!b) return false;
      b.click(); return true;
    })()""" % json.dumps(SHOW_SIDEBAR_LABEL))
    if opened is not True:
        return state
    print("chatgpt-app: opened the window's collapsed sidebar to read its mode "
          "button", file=sys.stderr)
    for _ in range(LABEL_TRIES):
        pause(LABEL_EVERY_S)
        state = read_state(ws)
        if state.get("mode_label"):
            break
    return state


def _clicked_since(port, lock, inspection=False):
    if inspection or port not in MANAGED_PORTS:
        return False
    pending = _restart_pending(port)
    if not pending:
        return False
    claim.restart_pending = _claim_from.reason = pending
    lock.release()
    return True

_claim_from.reason = None
_claim_from.refused = None
_claim_from.signed_out = False
_claim_from.work_only = None
claim.signed_out = None
claim.wrong_mode = None
claim.work_refused = False
claim.passed_pages = {}
claim.restart_pending = None


def instance_pid(port=PORT):
    out = process_run(["lsof", "-nP", f"-iTCP:{port}", "-sTCP:LISTEN", "-t"],
                         capture_output=True, text=True).stdout.split()
    for pid in out:
        cmd = process_run(["ps", "-p", pid, "-o", "command="],
                             capture_output=True, text=True).stdout
        if "ChatGPT.app/Contents/MacOS/ChatGPT" in cmd:
            return int(pid)
    return None


def _focus_now():
    proc = process_run(
        ["osascript", "-e",
         'tell application "System Events" to get name of first process '
         'whose frontmost is true'],
        capture_output=True, text=True).stdout.strip() or None
    space = None
    if shutil.which("aerospace"):
        space = process_run(["aerospace", "list-workspaces", "--focused"],
                               capture_output=True, text=True).stdout.strip() or None
    return proc, space


def _focus_restore(proc, space):
    if proc:
        process_run(
            ["osascript", "-e",
             'tell application "System Events" to set frontmost of (first '
             f'process whose name is "{proc}") to true'],
            capture_output=True, text=True)
    if space and shutil.which("aerospace"):
        process_run(["aerospace", "workspace", space], capture_output=True)


def menu_click(pid, menu_index, names):
    tests = " or ".join(f'n contains "{n}"' for n in names)
    script = (
        'tell application "System Events"\n'
        f'  set p to first process whose unix id is {pid}\n'
        f'  set menuNames to name of every menu item of menu 1 of menu bar item {menu_index} of menu bar 1 of p\n'
        '  repeat with i from 1 to count of menuNames\n'
        '    set n to item i of menuNames\n'
        '    if n is not missing value then\n'
        f'      if {tests} then\n'
        f'        click menu item n of menu 1 of menu bar item {menu_index} of menu bar 1 of p\n'
        '        return n\n'
        '      end if\n'
        '    end if\n'
        '  end repeat\n'
        '  return "NONE"\n'
        'end tell'
    )
    done = process_run(["osascript", "-e", script],
                          capture_output=True, text=True)
    return done.stdout.strip()


def dismiss_policy(ws, tries=3):
    for _ in range(tries):
        state = read_state(ws)
        if state.get("composer") and not state.get("policy"):
            return True
        clicked = ws.evaluate(r"""(() => {
          const b = [...document.querySelectorAll('button')]
            .find(b => new RegExp(%s).test((b.innerText || '').trim()));
          if (!b) return false; b.click(); return true; })()""" % json.dumps(RETRY_LABEL))
        if not clicked:
            return bool(read_state(ws).get("composer"))
        pause(4)
    state = read_state(ws)
    return bool(state.get("composer")) and not state.get("policy")


NAVIGATION_WAIT_S = 90


QUIESCE_MS = 3000


def navigate(ws, url):
    if getattr(ws, "_http_bridge", None) is not None:
        end = time.monotonic() + cdp.ACTIVE_LEASE_S
        while (ws.evaluate("globalThis.__chatgptHttpGate?.quiesce(%d)" % QUIESCE_MS) is False
               and time.monotonic() < end and not late()):
            pass
    ws.cmd("Page.navigate", {"url": url})


def reset_chat(ws, wait_s=NAVIGATION_WAIT_S):
    navigate(ws, MAIN_URL)
    for _ in range(wait_s * 2):
        if late():
            return False
        pause(0.5)
        try:
            st = read_state(ws)
        except (OSError, ValueError):
            continue
        if (window_live(st) and not st.get("user_turns")
                and not st.get("assistant_turns")):
            return True
    return False


def open_window(port=PORT, wait_s=25):
    if not port_alive(port):
        return None, f"no app on CDP port {port}"
    pid = instance_pid(port)
    if not pid:
        return None, f"no ChatGPT process is listening on port {port}"
    before = {t["id"] for t in chat_targets(port)}
    focus = _focus_now()
    try:
        clicked = menu_click(pid, 3, [NEW_WINDOW_ITEM, NEW_WINDOW_ITEM_EN])
        if clicked in ("", "NONE"):
            return None, ("File menu has no New Window item (Accessibility "
                          "permission missing, or the app refused another "
                          "window)")
        target = None
        for _ in range(wait_s * 2):
            pause(0.5)
            fresh = [t for t in chat_targets(port) if t["id"] not in before]
            if fresh:
                target = fresh[0]
                break
    finally:
        _focus_restore(*focus)
    if not target:
        return None, "the menu item was clicked but no new window appeared"
    ws = connect(target)
    for _ in range(wait_s):
        if read_state(ws).get("composer"):
            return target, "ok"
        pause(1)
    if dismiss_policy(ws):
        return target, "ok (workspace policy retried)"
    close_target(target["id"], port)
    return None, ("the new window stayed blank (workspace policy "
                  "acknowledgment failed); it was closed again")


def row_conversation(key):
    if not isinstance(key, str):
        return None, False
    conv = key[len(CONVERSATION_PREFIX):] if key.startswith(
        CONVERSATION_PREFIX) else key
    if conv.startswith(LOCAL_PREFIX):
        return None, True
    return (conv if key.startswith(CONVERSATION_PREFIX) else None), False


def conversation_id(ws):
    key = ws.evaluate(r"""(() => {
      const c = document.querySelector('[%s] [aria-current="page"]');
      const row = c && c.closest('[%s]');
      return row ? row.getAttribute('%s') : null; })()"""
                      % (CONVERSATION_ROW, CONVERSATION_ROW, CONVERSATION_ROW))
    conv, unsaved = row_conversation(key)
    if conv:
        return conv
    if unsaved:
        return None
    href = ws.evaluate("location.href")
    if isinstance(href, str) and href.startswith(CONVERSATION_URL):
        return href[len(CONVERSATION_URL):].split("&")[0] or None
    return None


def open_conversation(ws, conv, wait_s=NAVIGATION_WAIT_S, refresh=False):
    if not refresh and conversation_id(ws) == conv and read_state(ws).get("user_turns"):
        return True
    ws.evaluate("globalThis.__chatgptAppPreviousDocument = true")
    navigate(ws, CONVERSATION_URL + conv)
    failed = r"""new RegExp(%s).test(document.body.innerText)""" % json.dumps(
        CONVERSATION_FAILED)
    for _ in range(wait_s * 2):
        if late():
            return False
        pause(0.5)
        try:
            if ws.evaluate("globalThis.__chatgptAppPreviousDocument === true") is not False:
                continue
            st = read_state(ws)
            if (window_live(st) and st.get("user_turns")
                    and conversation_id(ws) == conv):
                return True
            if ws.evaluate(failed) is True:
                return False
        except (OSError, ValueError):
            continue
    return False


def raise_window(port, target_id):
    activate_target(target_id, port)
    pid = instance_pid(port)
    if not pid:
        return
    process_run(
        ["osascript", "-e",
         'tell application "System Events" to set frontmost of (first '
         f'process whose unix id is {pid}) to true'],
        capture_output=True, text=True)
    ids = aerospace_windows(pid)
    if ids:
        process_run(["aerospace", "focus", "--window-id", ids[0]],
                       capture_output=True)


def aerospace_windows(pid):
    if not pid or not shutil.which("aerospace"):
        return None
    rows = process_run(
        ["aerospace", "list-windows", "--all", "--format",
         "%{window-id} %{app-pid}"],
        capture_output=True, text=True).stdout.split("\n")
    return [r.split()[0] for r in rows
            if len(r.split()) == 2 and r.split()[1] == str(pid)]


def find_window(window):
    targets = []
    for scan in [PORT] + list(MANAGED_PORTS) + [VIEWER_PORT]:
        if port_alive(scan):
            targets.extend(dict(target, port=scan) for target in chat_targets(scan))
    matches = matching_windows(targets, window)
    return (matches[0]["port"], matches[0]) if len(matches) == 1 else (None, None)


def show(conv):
    if not port_alive(VIEWER_PORT):
        ok, msg = launch(VIEWER_PORT, profile=managed_profile(VIEWER_PORT))
        if not ok:
            return None, f"the viewer could not start: {msg}"
    viewer = main_target(VIEWER_PORT)
    if not viewer:
        return None, f"the viewer on port {VIEWER_PORT} has no chat window"
    lock = WindowLock(VIEWER_PORT, viewer["id"])
    if not lock.acquire():
        return None, "the viewer is busy with another operation"
    try:
        ws = connect(viewer)
        wait_signed_in(ws)
        if not open_conversation(ws, conv):
            return None, (f"conversation {conv} did not open in the viewer (the "
                          f"account does not hold it, or it did not load within "
                          f"20s)")
        raise_window(VIEWER_PORT, viewer["id"])
        return {"shown": "conversation", "conversation_id": conv,
                "port": VIEWER_PORT, "target_id": viewer["id"]}, None
    finally:
        lock.release()


GRAPH_ROUTE = "/conversation/{conversation_id}"
STREAM_ROUTE = "/conversation/{conversation_id}/stream_status"
STREAM_COMPLETE = "COMPLETE"
FINISHED = "finished_successfully"
ANSWERED = (FINISHED, "finished_partial_completion")
HANDOFF = "local.handoff"
PROMPT_CONTENTS = ("text", "multimodal_text")
READ_RETRY_STATUSES = {408, 425, 429} | set(range(500, 600)) | {"network"}
READ_RETRY_FIRST_S = 2
READ_RETRY_MAX_S = 60
READ_FALLBACK_S = 300


class ReadRetry:

    def __init__(self):
        self.attempt = 0
        self.delay = READ_RETRY_FIRST_S
        self.next_read = 0
        self.last_wait = 0
        self.retry_after = 0
        self.status = None
        self.answered = False

    def failed(self, status, retry_after):
        self.attempt += 1
        self.status = status
        self.retry_after = retry_after
        self.last_wait = max(self.delay, retry_after)
        self.next_read = time.monotonic() + self.last_wait
        self.delay = min(self.delay * 2, READ_RETRY_MAX_S)

    def wait_seconds(self):
        return math.ceil(max(1, self.retry_after or self.last_wait))


_fetch_read_retry = contextvars.ContextVar("fetch_read_retry", default=None)


@contextlib.contextmanager
def fetch_read_retries():
    retry = ReadRetry()
    main.fetch_reads = retry
    token = _fetch_read_retry.set(retry)
    try:
        yield
    finally:
        _fetch_read_retry.reset(token)


def fetch_timeout_code():
    retry = getattr(main, "fetch_reads", None)
    return 12 if (retry is not None and retry.status == 429
                  or not (retry and retry.answered)
                  and shared_http_wait(rate_limited=True) > 0) else 11


def shared_http_wait(rate_limited=False):
    local = [bridge.rate_limited_until - time.time()
             for bridge in [*_http_bridges.values(), *_retired_bridges]]
    if not local:
        return 0
    wait, status = cdp.RequestGate().cooldown()
    shared = wait if status in cdp.COOLDOWN_STATUSES or not rate_limited else 0
    return max([0, shared] + local)


def cooldown_status():
    retry = getattr(main, "fetch_reads", None)
    if retry is not None and retry.status in cdp.COOLDOWN_STATUSES:
        return retry.status
    _wait, status = cdp.RequestGate().cooldown()
    if status in cdp.COOLDOWN_STATUSES:
        return status
    local = [b for b in [*_http_bridges.values(), *_retired_bridges]
             if b.rate_limited_status in cdp.COOLDOWN_STATUSES
             and b.rate_limited_until > time.time()]
    return max(local, key=lambda b: b.rate_limited_until).rate_limited_status if local else 429


def app_get(ws, route, conv):
    deadline = cdp._bound
    if deadline is None:
        deadline = time.monotonic() + READ_FALLBACK_S
    retry = _fetch_read_retry.get() or ReadRetry()
    with cdp.bounded(deadline):
        while True:
            while retry.next_read > time.monotonic():
                pause(retry.next_read - time.monotonic())
            cdp._left()
            body, err, status, retry_after = _app_get_once(ws, route, conv)
            if not err or status not in READ_RETRY_STATUSES:
                retry.status = None
                retry.answered = True
                return body, err
            retry.failed(status, retry_after)
            reason = "network failure" if status == "network" else f"HTTP {status}"
            print(f"chatgpt-app: {reason} on {route}, read retry "
                  f"{retry.attempt} in {retry.last_wait:.1f}s (within the deadline)",
                  file=sys.stderr)


def _app_get_once(ws, route, conv):
    bridge = getattr(ws, "_http_bridge", None)
    if bridge is not None:
        install_http_gate(ws, bridge.url)
    expression = r"""(async () => {
      const ARGS = %s;
      let retryAfter = 0;
      const responseHeaders = headers => {
        const value = headers.get('retry-after');
        if (typeof value !== 'string') return;
        const raw = value.trim();
        const seconds = /^\d+$/.test(raw) ? Number(raw)
          : (Date.parse(raw) - Date.now()) / 1000;
        if (Number.isFinite(seconds)) retryAfter = Math.max(0, seconds);
      };
      try {
        const Request = (await (APP_EXPORTS)(ARGS.script_urls)).find(([key, value]) =>
          key === 'Request' && typeof value?.safeGet === 'function')?.[1];
        if (!Request)
          return JSON.stringify({error: 'the app exports no Request.safeGet'});
        const body = await Request.safeGet(ARGS.route,
          {parameters: {path: {conversation_id: ARGS.conversation_id}},
           onResponseHeadersReceived: responseHeaders});
        return JSON.stringify({body: body === undefined ? null : body});
      } catch (e) {
        const code = e && (e.responseStatus === undefined ? e.status : e.responseStatus);
        const status = Number.isInteger(code) && code >= 100 && code <= 599
          ? code : null;
        const name = e && typeof e.name === 'string' && /^[A-Za-z]{1,64}$/.test(e.name)
          ? e.name : 'Error';
        return JSON.stringify({error: 'the app request failed: '
          + name + (status === null ? '' : ' (HTTP ' + status + ')'),
          status: status, network: !!e && e.errorKind === 'network',
          retry_after: retryAfter});
      }
    })()""".replace("APP_EXPORTS", APP_EXPORTS_JS)
    urls = getattr(ws, "_app_chunk_urls", None) or _app_chunks(ws)
    ws._app_chunk_urls = urls
    args = {"route": route, "conversation_id": conv, "script_urls": urls}
    raw = ws.evaluate(expression % json.dumps(args))
    try:
        got = json.loads(raw) if isinstance(raw, str) else None
    except ValueError:
        got = None
    if not isinstance(got, dict) or not ("body" in got or "error" in got):
        return None, f"the app's request service gave no answer for {route}", None, 0
    if "error" in got:
        status, retry_after = got.get("status"), got.get("retry_after", 0)
        if type(status) is not int:
            status = "network" if got.get("network") is True else None
        if (not _number(retry_after) or not math.isfinite(retry_after)
                or retry_after < 0):
            retry_after = 0
        return None, f"{str(got['error'])[:200]} for {route}", status, retry_after
    return got["body"], None, None, 0


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _head(graph, conv):
    if not isinstance(graph, dict):
        return "the conversation graph is not an object"
    if graph.get("conversation_id") != conv:
        return "the conversation graph names another conversation"
    if not _number(graph.get("update_time")):
        return "the conversation graph has no numeric update_time"
    if not isinstance(graph.get("current_node"), str):
        return "the conversation graph has no current_node"
    if not isinstance(graph.get("mapping"), dict):
        return "the conversation graph has no mapping"
    return graph["update_time"], graph["current_node"]


def _bracket(ws, conv):
    graph, err = app_get(ws, GRAPH_ROUTE, conv)
    if err:
        return None, err
    head = _head(graph, conv)
    if isinstance(head, str):
        return None, head
    stream, err = app_get(ws, STREAM_ROUTE, conv)
    if err:
        return None, err
    if not isinstance(stream, dict) or not isinstance(stream.get("status"), str):
        return None, "the stream status has no status string"
    return head + (stream["status"],), None


def _tree_error(mapping):
    roots = []
    for key, node in mapping.items():
        if (not isinstance(node, dict) or node.get("id") != key
                or "parent" not in node or "message" not in node
                or not isinstance(node.get("children"), list)
                or not all(isinstance(c, str) for c in node["children"])
                or len(set(node["children"])) != len(node["children"])):
            return f"node {key} of the mapping is missing or reshaped"
        msg = node["message"]
        if msg is not None and (not isinstance(msg, dict)
                                or msg.get("id") != key):
            return f"node {key} holds a message whose id is not {key}"
        parent = node["parent"]
        if parent is None:
            roots.append(key)
            continue
        if not isinstance(parent, str) or parent not in mapping:
            return f"node {key} names a parent the mapping does not hold"
        if key not in (mapping[parent].get("children") or ()):
            return f"node {parent} does not list {key} among its children"
        for child in node["children"]:
            if not isinstance(mapping.get(child), dict) \
                    or mapping[child].get("parent") != key:
                return f"node {key} lists {child}, which does not name it as parent"
    if len(roots) != 1:
        return f"the mapping has {len(roots)} roots, not exactly one"
    root = mapping[roots[0]]
    if root["message"] is not None:
        return f"the root {roots[0]} carries a message"
    for child in root["children"]:
        if not isinstance(mapping.get(child), dict) \
                or mapping[child].get("parent") != roots[0]:
            return f"node {roots[0]} lists {child}, which does not name it as parent"
    reached = {roots[0]}
    for key in mapping:
        trail, node_id = [], key
        while node_id not in reached:
            if node_id in trail:
                return f"node {key}'s parents loop"
            trail.append(node_id)
            node_id = mapping[node_id]["parent"]
        reached.update(trail)
    return None


def conversation_path(graph, *, leaf=False):
    mapping, node_id = graph.get("mapping"), graph.get("current_node")
    err = _tree_error(mapping)
    if err:
        return None, err
    if node_id not in mapping:
        return None, f"current_node {node_id} is not in the mapping"
    if leaf and mapping[node_id]["children"]:
        return None, f"current_node {node_id} is not a leaf of the mapping"
    path = []
    while node_id is not None:
        path.append(mapping[node_id])
        node_id = mapping[node_id]["parent"]
    return list(reversed(path)), None


MESSAGE_FIELDS = ("id", "author", "status", "content", "end_turn", "channel",
                  "recipient", "update_time")


def _message(node):
    msg = node["message"]
    if (not isinstance(msg, dict) or any(k not in msg for k in MESSAGE_FIELDS)
            or not isinstance(msg["id"], str)
            or not isinstance(msg["author"], dict)
            or not isinstance(msg["author"].get("role"), str)
            or not isinstance(msg["status"], str)
            or not isinstance(msg["content"], dict)
            or not isinstance(msg["content"].get("content_type"), str)
            or msg["end_turn"] not in (True, False, None)
            or not (msg["channel"] is None or isinstance(msg["channel"], str))
            or not isinstance(msg["recipient"], str)
            or not (msg["update_time"] is None or _number(msg["update_time"]))):
        return None
    return msg


def _text(msg):
    content = msg["content"]
    parts = content.get("parts")
    if content.get("content_type") != "text" or not isinstance(parts, list) \
            or not all(isinstance(p, str) for p in parts):
        return None
    return "".join(parts)


def _prompt_text(msg):
    content = msg["content"]
    parts = content.get("parts")
    if content.get("content_type") not in PROMPT_CONTENTS \
            or not isinstance(parts, list) \
            or not all(isinstance(p, (str, dict)) for p in parts):
        return None
    return "".join(p for p in parts if isinstance(p, str))


def _exchange(msg):
    meta = msg.get("metadata")
    tid = meta.get("turn_exchange_id") if isinstance(meta, dict) else None
    return tid if isinstance(tid, str) and tid else None


def _final_answer(msg):
    meta = msg.get("metadata")
    hidden = (isinstance(meta, dict)
              and meta.get("is_visually_hidden_from_conversation") is True)
    return (msg["author"]["role"] == "assistant" and msg["end_turn"] is True
            and msg["recipient"] == "all" and msg["channel"] in ("final", None)
            and not hidden)


def selected_turns(graph):
    path, err = conversation_path(graph, leaf=True)
    if err:
        return None, err
    return _path_turns(path)


def _path_turns(path, followed=False):
    turns, exchanges = [], {}
    for n, node in enumerate(path):
        if node["message"] is None:
            if n == 0 and node["parent"] is None:
                continue
            return None, f"node {node['id']} has no message and is not the root"
        msg = _message(node)
        if msg is None:
            return None, f"message {node['id']} on the selected path is missing a field or reshaped"
        role = msg["author"]["role"]
        if role == "system" and not turns:
            continue
        exchange = _exchange(msg)
        if role == "user":
            if _prompt_text(msg) is None:
                return None, f"prompt {msg['id']} has no readable parts"
            if exchange is None:
                return None, f"prompt {msg['id']} has no turn_exchange_id"
            turns.append([msg])
        elif role not in ("assistant", "tool"):
            return None, (f"message {msg['id']} on the selected path has "
                          f"role {role!r} where a prompt's answer belongs")
        elif not turns:
            return None, f"message {msg['id']} ({role}) has no prompt before it"
        else:
            turns[-1].append(msg)
        if exchange is not None \
                and exchanges.setdefault(exchange, len(turns)) != len(turns):
            return None, (f"message {msg['id']} repeats an earlier turn's "
                          f"turn_exchange_id")
    out = []
    for n, messages in enumerate(turns, 1):
        turn, err = _turn(n, messages, followed or n < len(turns))
        if err:
            return None, err
        out.append(turn)
    return out, None


def _turn(number, messages, over):
    prompt = messages[0]
    answers, finals, images, handoff, files = [], [], [], -1, []
    last_final = last_image = -1
    for n, msg in enumerate(messages[1:], 1):
        if msg["author"]["role"] == "assistant" and msg["recipient"] == HANDOFF:
            handoff = n
        made = conversation_files.generated_images(msg)
        if made:
            images.append(msg)
            last_image = n
        files += made + conversation_files.python_files(msg)
        if _final_answer(msg) and msg["status"] in ANSWERED:
            text = _text(msg)
            if text is None:
                return None, f"answer {msg['id']} is not plain text"
            finals.append(msg)
            last_final = n
            answers.append(text)
            files += conversation_files.answer_files(msg, text)
    if not over:
        if finals:
            settled = finals[-1]["status"] == FINISHED and handoff < last_final
        else:
            settled = bool(images) and handoff < last_image
        if not settled:
            return None, f"turn {number} is {UNSETTLED}"
    last = finals[-1] if finals else images[-1] if images else None
    return {"user": _prompt_text(prompt), "assistant": "\n\n".join(answers),
            "user_id": prompt["id"],
            "assistant_id": last["id"] if last else None,
            "turn_exchange_id": _exchange(prompt),
            "update_time": last["update_time"] if last else None,
            "user_files": conversation_files.prompt_files(prompt),
            "assistant_files": conversation_files.merge(files)}, None


UNSETTLED = "not settled: its answer is not proven finished"


def _role(node):
    msg = node.get("message")
    author = msg.get("author") if isinstance(msg, dict) else None
    return author.get("role") if isinstance(author, dict) else None


def path_through_prompt(path, own):
    users = [n for n, node in enumerate(path) if _role(node) == "user"]
    end = users[own + 1] if len(users) > own + 1 else len(path)
    return path[:end]


def send_turn(graph):
    path, err = conversation_path(graph, leaf=True)
    if err:
        return None, 0, err
    users = [n for n, node in enumerate(path) if _role(node) == "user"]
    own_path = path_through_prompt(path, 0)
    turns, err = _path_turns(own_path, followed=len(users) > 1)
    if err:
        return None, len(users), err
    if not turns:
        return None, 0, "the selected branch holds no prompt"
    own = {_exchange(node["message"]) for node in own_path
           if node["message"] is not None
           and _role(node) not in ("system",)} - {None}
    for n in users[1:]:
        message = path[n]["message"]
        if _exchange(message) in own:
            return None, len(users), (
                f"a later prompt {path[n]['id']} carries the send's own "
                f"turn_exchange_id")
    return turns[0], len(users), None


def _snapshot(ws, conv):
    before, err = _bracket(ws, conv)
    if err:
        return None, err, "a read failed"
    graph, err = app_get(ws, GRAPH_ROUTE, conv)
    if err:
        return None, err, "a read failed"
    head = _head(graph, conv)
    if isinstance(head, str):
        return None, head, "a read failed"
    after, err = _bracket(ws, conv)
    if err:
        return None, err, "a read failed"
    for bracket in (before, after):
        if bracket[2] != STREAM_COMPLETE:
            word = bracket[2] if re.fullmatch(r"[A-Z_]{1,32}", bracket[2]) \
                else "other"
            return graph, (f"the conversation's stream status is "
                           f"{bracket[2]!r}, not {STREAM_COMPLETE}: a reply is "
                           f"still being written"), f"stream {word}"
    if before != after or head != before[:2]:
        moved = [name for k, name in enumerate(("update_time", "current_node"))
                 if len({before[k], head[k], after[k]}) > 1]
        return graph, ("the conversation changed while it was read (its "
                       "update_time or current_node moved)"), \
            f"{' and '.join(moved) or 'a bracket'} moved"
    return graph, None, None


@contextlib.contextmanager
def issued_lock():
    os.makedirs(os.path.dirname(ISSUED_PATH), exist_ok=True)
    with open(ISSUED_PATH + ".lock", "a+") as handle:
        exclusive_lock(handle)
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def durable_json(path, value):
    directory = os.path.dirname(path)
    os.makedirs(directory, mode=0o700, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".state-", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            os.fchmod(handle.fileno(), 0o600)
            json.dump(value, handle, ensure_ascii=False)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
        sync_directory(directory)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def sync_directory(directory):
    fd = os.open(directory, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def attempt_file(identity):
    if not re.fullmatch(r"[0-9a-f]{32}", identity):
        raise ValueError("invalid attempt id")
    return ISSUED_PATH + ".attempts/" + identity + ".json"


ATTEMPT_OUTCOMES = ("reserved", "safe_before_click", "click_unknown", "issued", "issued_unsettled",
                    "contradicted", "settled", "composer_hold", "composer_dirty")


def attempts():
    directory = ISSUED_PATH + ".attempts"
    try:
        names = sorted(os.listdir(directory))
    except FileNotFoundError:
        return []
    rows = []
    for name in names:
        if name.endswith(".json"):
            with open(os.path.join(directory, name), encoding="utf-8") as handle:
                row = json.load(handle)
            if (not isinstance(row, dict)
                    or not isinstance(row.get("attempt_id"), str)
                    or name != row["attempt_id"] + ".json"
                    or row.get("operation") not in ("send", "reply")
                    or not re.fullmatch(r"[0-9a-f]{64}", str(row.get("prompt_sha256")))
                    or type(row.get("prompt_length")) is not int
                    or row["prompt_length"] < 0
                    or row.get("click") not in ("no", "maybe", "yes")
                    or not isinstance(row.get("outcome"), str)):
                raise ValueError("unreadable attempt record")
            if row["outcome"] in ATTEMPT_OUTCOMES:
                rows.append(row)
    return rows


def file_refusal(path):
    try:
        if not stat.S_ISREG(os.stat(path).st_mode):
            return f"--file {path}: not a regular file"
        with open(path, "rb") as handle:
            if not handle.read(1):
                return f"--file {path}: empty"
    except OSError as exc:
        return f"--file {path}: {exc.strerror or exc}"
    return None


def file_record(path):
    digest, size = hashlib.sha256(), 0
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
            size += len(block)
    return {"name": os.path.basename(path), "size": size,
            "sha256": digest.hexdigest()}


def begin_attempt(clock, prompt, conv=None):
    digest, length = prompt_digest(prompt), len(prompt)
    files = [file_record(path) for path in clock.files]
    with issued_lock():
        identity = os.urandom(16).hex()
        row = {"attempt_id": identity, "operation": "reply" if conv else "send",
               "prompt_sha256": digest, "prompt_length": length,
               "target_conversation_id": conv, "files": files,
               "port": None, "target_id": None, "click": "no",
               "issued_id": conv, "outcome": "reserved",
               "composer": "clean", "pid": os.getpid(),
               "saved_composer_path": None, "saved_composer_length": None,
               "saved_composer_sha256": None,
               "stage": "claim", "page": [],
               "invocation_id": os.environ.get("CHATGPT_APP_INVOCATION_ID")}
        durable_json(attempt_file(identity), row)
        clock.attempt_id = identity


def update_attempt(clock, **changes):
    identity = getattr(clock, "attempt_id", None)
    if identity is None:
        raise RuntimeError("no durable attempt reservation")
    with issued_lock():
        path = attempt_file(identity)
        with open(path, encoding="utf-8") as handle:
            row = json.load(handle)
        row.update(changes)
        durable_json(path, row)
    return row


def save_composer(clock, text):
    path = attempt_file(clock.attempt_id) + ".composer.txt"
    data = text.encode("utf-8")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb") as handle:
            os.fchmod(handle.fileno(), 0o600)
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        sync_directory(os.path.dirname(path))
        update_attempt(clock, saved_composer_path=path,
                       saved_composer_length=len(text),
                       saved_composer_sha256=hashlib.sha256(data).hexdigest())
    except BaseException:
        try:
            with open(attempt_file(clock.attempt_id), encoding="utf-8") as handle:
                recorded = json.load(handle).get("saved_composer_path") == path
        except (OSError, ValueError):
            recorded = False
        if recorded:
            clock.saved_composer_path = path
        else:
            try:
                os.unlink(path)
            except OSError:
                pass
        raise
    clock.saved_composer_path = path
    return path


def finish_attempt(clock, rc):
    if not getattr(clock, "attempt_id", None):
        return
    click = getattr(clock, "click", "no")
    composer = getattr(clock, "composer", "clean")
    state = ("contradicted" if rc == 9 else "issued_unsettled" if rc == 11
             else "settled" if rc == 0 and clock.left == "settled"
             else "click_unknown" if click != "no"
             else "composer_dirty" if composer != "clean"
             else "safe_before_click")
    update_attempt(clock, outcome=state, exit_code=rc, click=click,
                   issued_id=clock.printed_id or (clock.conversation_id if clock.reply else None),
                   known_conversation_id=clock.conversation_id, composer=composer,
                   phase=clock.stage or clock.last_stage,
                   proof="contradicted" if rc == 9 else "settled" if state == "settled" else "incomplete",
                   reason=(getattr(clock, "composer_refusal", None)
                           or getattr(clock, "refusal_reason", None)))


def finalize_attempt(clock, end):
    if not getattr(clock, "attempt_id", None):
        return
    final = SendClock(clock.timeout, clock.started)
    final.deadline = end
    try:
        with final.bounded():
            finish_attempt(clock, getattr(clock, "rc", 5))
    except (cdp.SendDeadline, TimeoutError, OSError, ValueError) as exc:
        with send_output(clock):
            print(f"ERROR: attempt {clock.attempt_id} keeps its last durable state: "
                  f"{exc or 'the deadline passed'}", file=sys.stderr)


def _refused_click(clock):
    if getattr(clock, "restart_pending", False):
        set_outcome(reason="busy")
        return 6
    return 8


def click_once(ws, token, prompt, clock, refusals=None):
    if getattr(clock, "click_called", False):
        raise RuntimeError("a logical attempt cannot click twice")
    bridge = getattr(ws, "_http_bridge", None)
    if bridge is not None:
        install_http_gate(ws, bridge.url)
    pending = (_restart_pending(clock.port)
               if getattr(clock, "port", None) in MANAGED_PORTS else None)
    if pending:
        clock.restart_pending = True
        return False, pending
    if not clock.reply:
        if not arm_issue_observer(ws, token):
            return False, "the send's completion observer could not be armed"
        clock.issue_token = token
    try:
        _mark_click(clock)
        update_attempt(clock, click="maybe", outcome="click_unknown",
                       composer="uncertain")
        clock.click = "maybe"
        clock.composer = "uncertain"
        clock.click_called = True
    except BaseException:
        _clear_click(clock, False)
        raise
    refusals = refusals or SEND_STEP_REFUSALS
    clicked, refusal = click_send(ws, token, prompt, clock, refusals=refusals,
                                  files=len(clock.files))
    if clicked is False:
        clock.click = "no"
        _clear_click(clock, clicked)
        update_attempt(clock, click="no", outcome="reserved",
                       composer=getattr(clock, "composer", "uncertain"))
    elif clicked is True:
        clock.click = "yes"
        update_attempt(clock, click="yes")
    return clicked, refusal


def issued_rows():
    try:
        with open(ISSUED_PATH, encoding="utf-8") as handle:
            lines = handle.read().splitlines()
    except FileNotFoundError:
        return []
    rows = []
    for line in lines:
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict) and isinstance(row.get("conversation_id"), str):
            rows.append(row)
    return rows


def issued_ids():
    return {row["conversation_id"] for row in issued_rows()}


def unissued(conv):
    if any(row["conversation_id"] == conv and row.get("app") == "gemini" for row in issued_rows()):
        return (f"conversation {conv} is a Gemini conversation, and ask.py drives ChatGPT only; "
                f"agent.py takes it")
    if conv in issued_ids():
        return None
    return (f"conversation {conv} was not issued by this script; fetch, read "
            f"and show take only an id a send printed on stdout")


def issued_record(conv):
    result = {}
    for row in issued_rows():
        if row["conversation_id"] == conv:
            result.update(row)
    try:
        with open(history_file(conv), encoding="utf-8") as handle:
            result["history"] = json.load(handle)
    except FileNotFoundError:
        pass
    return result


def prompt_digest(prompt):
    return hashlib.sha256(prompt.encode("utf-8")).hexdigest()


def exact_prompt(text, *, prompt=None, digest=None):
    if not isinstance(text, str):
        return False
    return text == prompt if prompt is not None else prompt_digest(text) == digest


def history_file(conv):
    return ISSUED_PATH + ".history/" + prompt_digest(conv) + ".json"


def history_path(graph):
    path, err = conversation_path(graph)
    return (None, err) if err else ([{k: node[k] for k in ("id", "parent", "message")}
                                    for node in path], None)


HISTORY_KEPT = ("id", "author", "content", "status")


def content_digest(msg):
    if "content_sha256" in msg and "content" not in msg:
        return msg["content_sha256"]
    return prompt_digest(json.dumps(msg.get("content"), sort_keys=True,
                                    ensure_ascii=False))


def history_saved(path):
    saved = []
    for node in path:
        msg = node.get("message")
        if isinstance(msg, dict):
            whole, author = msg, msg.get("author")
            msg = {k: whole.get(k) for k in HISTORY_KEPT if k != "content"}
            msg["author"] = {"role": (author.get("role")
                                      if isinstance(author, dict) else author)}
            msg["content_sha256"] = content_digest(whole)
        saved.append({"id": node.get("id"), "parent": node.get("parent"),
                      "message": msg})
    return saved


def history_extends(path, before):
    return (len(path) >= len(before)
            and history_saved(path[:len(before)]) == history_saved(before))


def replied_file(conv):
    return history_file(conv)[:-len(".json")] + ".replied"


def replied(conv):
    try:
        os.stat(replied_file(conv))
    except FileNotFoundError:
        return False
    except OSError:
        return None
    return True


PROOF_UNSAVED = "the conversation proof could not be saved"
PROOF_UNREAD = "the saved conversation proof could not be read"


def proof_unread(err):
    return bool(err) and err.startswith(PROOF_UNREAD)


def proof_unwritten(err):
    return bool(err) and (err.startswith(PROOF_UNSAVED) or proof_unread(err))


def remember_history(conv, graph, own_turn=False):
    path, err = history_path(graph)
    if err:
        return err
    followed = False
    if own_turn:
        followed = sum(_role(node) == "user" for node in path) > 1
        path = path_through_prompt(path, 0)
    with issued_lock():
        try:
            record = issued_record(conv)
        except (OSError, ValueError) as exc:
            return f"{PROOF_UNREAD}: {exc}"
        before = record.get("history")
        covered = False
        if before:
            if not history_extends(path, before):
                covered = own_turn and history_extends(before, path)
                if not covered:
                    return "earlier turns changed from the saved conversation"
        elif record.get("prompt_sha256"):
            users = [n for n in path if _role(n) == "user"]
            text = _prompt_text(users[0]["message"]) if users else None
            if not exact_prompt(text, digest=record["prompt_sha256"]):
                return "the issued first prompt changed"
        elif record.get("conversation_id") != conv:
            return "this conversation was not issued by this script"
        _turns, err = (_path_turns(path, followed) if own_turn
                       else selected_turns(graph))
        if err:
            return err
        try:
            saved = history_saved(path)
            if saved != before and not covered:
                path_name = history_file(conv)
                os.makedirs(os.path.dirname(path_name), mode=0o700,
                            exist_ok=True)
                durable_json(path_name, saved)
        except OSError as exc:
            return f"{PROOF_UNSAVED}: {exc}"
    return None


NEW_CHAT_STATE = {"composer": True, "temporary": False, "user_turns": 0,
                  "assistant_turns": 0, "last_turn": None, "generating": False}
GUARD = "window.__chatgptAppSendGuard"
SEND_EVERY_S = 0.5
SEND_WAIT_SAID_S = 60
CLICK_RESERVE_S = 10
GUARD_LIFE_MS = 60000
CDP_MESSAGE_MAX = 100 * 1024 * 1024
STEP_BODY_ROOM = 64 * 1024
PASTE_CHUNK = 4000


def _js_snapshot():
    return r"""(() => {
      const c = document.querySelector('[%s] [aria-current="page"]');
      const row = c && c.closest('[%s]');
      let read = null;
      try { read = JSON.parse(%s); } catch (e) { read = null; }
      let state = read;
      if (read && typeof read === 'object' && !Array.isArray(read)) {
        state = {};
        for (const k of %s) if (k in read) state[k] = read[k];
      }
      return JSON.stringify({href: location.href,
                             row: row ? row.getAttribute('%s') : null, state});
    })""" % (CONVERSATION_ROW, CONVERSATION_ROW, _js_state(),
             json.dumps(list(NEW_CHAT_STATE)), CONVERSATION_ROW)


def _js_guard_record(ready, snapshot):
    return r"""
      const old = %s;
      if (old) { clearTimeout(old.timer); delete %s; }
      if (%s) {
        const g = {token: TOKEN, armed: %s};
        g.timer = setTimeout(() => { if (%s === g) delete %s; }, %d);
        %s = g;
      }
    """ % (GUARD, GUARD, ready, snapshot, GUARD, GUARD, GUARD_LIFE_MS, GUARD)


def _js_arm_guard(token):
    return r"""(() => {
      const TOKEN = %s, MAIN = %s, WANT = %s;
      const snap = %s;
      const armed = snap();
      const seen = JSON.parse(armed), s = seen.state;
      const empty = seen.href === MAIN && seen.row === null && !!s
        && typeof s === 'object' && !Array.isArray(s)
        && Object.keys(WANT).every(k => k in s && s[k] === WANT[k]);
      %s
      return JSON.stringify(Object.assign({send_guard: true, token: TOKEN,
                                           armed: empty}, seen));
    })()""" % (json.dumps(token), json.dumps(MAIN_URL),
               json.dumps(NEW_CHAT_STATE), _js_snapshot(),
               _js_guard_record("empty", "armed"))


ATTACHMENTS = "[data-composer-attachments]"
REMOVE_LABEL = r"/を削除(する)?$|^Remove\b/i"
APP_ALERTS = '.alert-root, [role="alert"]'
LISTED_JS = """(e => [...(e?.closest('form')?.querySelector('%s')
  ?.querySelectorAll('button') || [])].filter(b =>
  %s.test(b.getAttribute('aria-label') || '')))""" % (ATTACHMENTS, REMOVE_LABEL)
PROCESSING_TEXT = "を処理中"
UPLOADING_JS = """(e => !!e?.closest('form')
  ?.querySelector('%s [role="progressbar"]'))""" % ATTACHMENTS
COMPOSER_TEXT_JS = r"""(e => {
  const deco = n => n.nodeType === 1 && !!n.classList
    && n.classList.contains('ProseMirror-widget');
  const later = n => { let s = n.nextSibling;
    while (s && deco(s)) s = s.nextSibling; return !!s; };
  const inline = n => n.nodeType === 3 ? n.data
    : deco(n) ? ''
    : n.nodeName === 'BR' ? (later(n) ? '\n' : '')
    : [...n.childNodes].map(inline).join('');
  return [...e.childNodes].map(inline).join('\n');
})"""


def _js_send_step(token, marker, prompt, body):
    return r"""(() => {
      const g = %s;
      const out = o => JSON.stringify(Object.assign({%s: true}, o));
      if (!g || g.token !== %s) return out({ok: false, why: 'gone', untouched: true});
      const drop = () => { clearTimeout(g.timer); if (%s === g) delete %s; };
      const snap = %s;
      const e = document.querySelector('%s');
      const proof = () => {
        if (%s !== g) return 'gone';
        if (snap() !== g.armed) return 'changed';
        if (!e || !e.isConnected || document.querySelector('%s') !== e)
          return 'no composer';
        return null;
      };
      const first = proof();
      if (first) { drop(); return out({ok: false, why: first, untouched: true}); }
      const text = () => %s(e);
      const listed = () => %s(e);
      const uploading = () => %s(e);
      const PROMPT = %s;
      const select = () => {
        const s = window.getSelection(), r = document.createRange();
        r.selectNodeContents(e); s.removeAllRanges(); s.addRange(r);
        return proof();
      };
      const held = whole => {
        const s = window.getSelection();
        if (!s || s.rangeCount !== 1 || !e.contains(s.anchorNode)
            || !e.contains(s.focusNode)) return 'not selected';
        if (!whole) return null;
        const r = s.getRangeAt(0);
        return edge(r.startContainer, r.startOffset, false)
          && edge(r.endContainer, r.endOffset, true) ? null : 'not selected';
      };
      // Whether nothing of the composer lies before (or after) this end of a
      // range. A task after select(), the editor states the same selection
      // inside its paragraphs, not on the composer (measured 2026-12-04),
      // past the filler it keeps in an empty one.
      const filler = n => n.nodeName === 'BR'
        ? n.classList.contains('ProseMirror-trailingBreak')
        : !!n.classList?.contains('ProseMirror-widget');
      const edge = (n, o, end) => {
        for (;;) {
          if (n.nodeType === 3 ? o !== (end ? n.length : 0)
              : ![...n.childNodes].slice(end ? o : 0, end ? undefined : o)
                .every(filler)) return false;
          if (n === e) return true;
          o = [...n.parentNode.childNodes].indexOf(n) + (end ? 1 : 0);
          n = n.parentNode;
        }
      };
      const clear = () => {
        const late = select() || (text() === PROMPT ? null : 'not the prompt')
          || held(true);
        if (late) return late;
        document.execCommand('delete');
        return proof() || (text() === '' ? null : 'not cleared');
      };
      %s
    })()""" % (GUARD, marker, json.dumps(token), GUARD, GUARD,
               _js_snapshot(), COMPOSER, GUARD, COMPOSER, COMPOSER_TEXT_JS,
               LISTED_JS, UPLOADING_JS, json.dumps(prompt), body)


def disarm_guard(ws, token):
    if late() or getattr(ws, "timed_out", False):
        return
    try:
        ws.evaluate("(() => { const g = %s; if (g && g.token === %s) { "
                    "clearTimeout(g.timer); delete %s; } return null; })()"
                    % (GUARD, json.dumps(token), GUARD))
    except OSError:
        pass


SEND_STEP_REFUSALS = {
    "gone": "the page's send record is gone (the page was replaced)",
    "changed": "the page is no longer the empty new chat it was",
    "no composer": "the page's composer is not the one the send checked",
    "not empty": "the composer differs from the text approved for insertion",
    "not taken": "the composer did not take the prompt exactly",
    "no button": "the page showed no enabled send button",
    "mode": "the window's mode button stopped reading ChatGPT",
    "empty": "the composer no longer holds the prompt",
    "not the prompt": ("the composer holds text other than the prompt, which "
                       "is left as it is"),
    "not selected": ("the page's selection is not on the composer the send "
                     "checked, so nothing was written or deleted"),
    "files": "the composer does not list as many files as were given",
    "uploading": "a file in the composer is still uploading",
    "files gone": "the page lost the files before they reached the composer",
    "no file input": "the composer's form has no file input for every type",
}
REPLY_STEP_REFUSALS = dict(
    SEND_STEP_REFUSALS,
    changed=("the page is no longer the issued conversation the reply armed "
             "on"),
    **{"not empty": "the conversation's composer differs from the text approved for insertion"})
LOST = "the page's answer to the send step was lost"


def _js_abandon(token, prompt, files=False):
    return _js_send_step(token, "send_guard_abandon", prompt, r"""
      const kept = text() === PROMPT ? clear()
        : text() ? 'not the prompt' : 'empty';
      if (%s && (!kept || kept === 'empty') && !proof())
        listed().forEach(b => b.click());
      drop(); return out({ok: true, cleared: !kept, why: kept});"""
                         % json.dumps(files))


def _abandon(ws, token, prompt):
    if late() or getattr(ws, "timed_out", False):
        return
    try:
        raw = ws.evaluate(_js_abandon(token, prompt))
        got = json.loads(raw) if isinstance(raw, str) else None
    except (OSError, ValueError):
        got = None
    disarm_guard(ws, token)
    return (isinstance(got, dict) and got.get("send_guard_abandon") is True
            and got.get("ok") is True
            and (got.get("cleared") is True or got.get("why") == "empty"))


def _send_step(ws, token, prompt, marker, body, refusals=SEND_STEP_REFUSALS,
               abandon=True):
    try:
        raw = ws.evaluate(_js_send_step(token, marker, prompt, body))
    except OSError:
        raw = None
    try:
        got = json.loads(raw) if isinstance(raw, str) else None
    except ValueError:
        got = None
    if not isinstance(got, dict) or got.get(marker) is not True:
        if marker != "send_guard_send":
            if abandon:
                _abandon(ws, token, prompt)
            else:
                disarm_guard(ws, token)
        return None, LOST, True
    if got.get("ok") is not True:
        return got, refusals.get(
            got.get("why"), "the page refused the send step"), False
    return got, None, False


def look_page(ws):
    try:
        raw = ws.evaluate(r"""(() => {
          const e = document.querySelector(%s);
          const form = e?.closest('form');
          const words = x => (x.innerText || x.textContent || '')
            .replace(/\s+/g, ' ').trim().slice(0, 300);
          const list = form?.querySelector(%s);
          const removes = %s(e);
          const claimed = new Set();
          const files = removes.map(b => {
            let part = b;
            while (part.parentElement && part.parentElement !== list
                && removes.filter(o => part.parentElement.contains(o)).length === 1)
              part = part.parentElement;
            const statuses = [...part.querySelectorAll('[role="status"]')];
            statuses.forEach(x => claimed.add(x));
            return {name: (b.getAttribute('aria-label') || '')
                      .replace(/\s*を削除(する)?$|^Remove\s*/i, ''),
                    status: statuses.map(words).filter(Boolean),
                    uploading: !!part.querySelector('[role="progressbar"]')};
          });
          const send = [...(form?.querySelectorAll('button') || [])]
            .find(b => /%s/.test(b.getAttribute('aria-label') || ''));
          const shown = x => x.getClientRects().length > 0
            && getComputedStyle(x).visibility !== 'hidden';
          return JSON.stringify({look_page: true,
            visibility: document.visibilityState, mode_label: %s(),
            composer_characters: e ? Array.from(%s(e)).length : null,
            files,
            other_status: [...(form?.querySelectorAll('[role="status"]') || [])]
              .filter(x => !claimed.has(x)).map(words).filter(Boolean),
            send_enabled: send ? !send.disabled : null,
            alerts: [...new Set([...document.querySelectorAll(
                %s + ', [role="alertdialog"], [role="dialog"]')]
              .filter(shown).map(words).filter(Boolean))]});
        })()""" % (json.dumps(COMPOSER), json.dumps(ATTACHMENTS), LISTED_JS,
                   SEND_LABEL, MODE_LABEL_JS, COMPOSER_TEXT_JS,
                   json.dumps(APP_ALERTS)))
        got = json.loads(raw) if isinstance(raw, str) else None
    except (OSError, ValueError):
        return None
    if not isinstance(got, dict) or got.get("look_page") is not True:
        return None
    return got


def composer_look(ws, moved=""):
    try:
        raw = ws.evaluate(r"""(() => {
          const e = document.querySelector(%s);
          const form = e?.closest('form');
          const send = [...(form?.querySelectorAll('button') || [])]
            .find(b => /%s/.test(b.getAttribute('aria-label') || ''));
          return JSON.stringify({composer_look: true, composer: !!e,
            listed: %s(e).length, uploading: %s(e),
            processing: [...(form?.querySelectorAll('%s [role="status"]') || [])]
              .some(x => /%s/.test(x.innerText || x.textContent || '')),
            send_enabled: !!send && !send.disabled,
            same: window.__chatgptAppFilesMoved === %s,
            alerts: [...document.querySelectorAll(%s)]
              .filter(a => !a.__chatgptAppSeen)
              .map(a => (a.innerText || '').trim().slice(0, 200)).filter(Boolean)});
        })()""" % (json.dumps(COMPOSER), SEND_LABEL, LISTED_JS, UPLOADING_JS,
                   ATTACHMENTS, PROCESSING_TEXT,
                   json.dumps(moved), json.dumps(APP_ALERTS)))
        got = json.loads(raw) if isinstance(raw, str) else None
    except (OSError, ValueError):
        return None
    if not isinstance(got, dict) or got.get("composer_look") is not True \
            or type(got.get("listed")) is not int \
            or not isinstance(got.get("alerts"), list):
        return None
    return got


def _move_files(ws, token, prompt, paths, key, refusals):
    source = ws.cmd("Runtime.evaluate", {"returnByValue": False, "expression":
        "(window.__chatgptAppFileSource = {key: %s, input: Object.assign("
        "document.createElement('input'), {type: 'file', multiple: true})}).input"
        % json.dumps(key)})
    object_id = source.get("result", {}).get("result", {}).get("objectId")
    if not object_id:
        return "the page made no element to hold the files"
    placed = ws.cmd("DOM.setFileInputFiles",
                    {"files": paths, "objectId": object_id})
    if "error" in placed:
        return "DevTools did not take the files"
    _got, why, _lost = _send_step(ws, token, prompt, "send_guard_files", r"""
      const source = window.__chatgptAppFileSource;
      delete window.__chatgptAppFileSource;
      const stop = why => { drop(); return out({ok: false, why}); };
      if (text() !== PROMPT) return stop('not the prompt');
      if (!source || source.key !== %s || source.input.files.length !== %d)
        return stop('files gone');
      const target = [...(e.closest('form')?.querySelectorAll('input[type="file"]') || [])]
        .find(i => !i.hasAttribute('accept'));
      if (!target) return stop('no file input');
      for (const a of document.querySelectorAll(%s)) a.__chatgptAppSeen = true;
      window.__chatgptAppFilesMoved = source.key;
      const data = new DataTransfer();
      for (const file of source.input.files) data.items.add(file);
      target.files = data.files;
      target.dispatchEvent(new Event('change', {bubbles: true}));
      return out({ok: true});""" % (json.dumps(key), len(paths),
                                    json.dumps(APP_ALERTS)),
        refusals, abandon=False)
    return why


ATTACH_EVERY_S = 0.5
ATTACH_SHORT_S = 10
ATTACH_RESERVE_S = 10


def attach_files(ws, token, prompt, clock, arm, refusals=SEND_STEP_REFUSALS):
    end = clock.deadline - min(ATTACH_RESERVE_S, remaining(clock.deadline) / 4)
    seen = composer_look(ws)
    if seen is None:
        return token, "the composer's files could not be read"
    if seen["listed"]:
        _got, why, _lost = _send_step(ws, token, prompt, "send_guard_remove", r"""
          listed().forEach(b => b.click());
          return out({ok: true});""", refusals, abandon=False)
        if why:
            return token, f"{why} while removing the files an earlier send left"
        print(f"chatgpt-app: removing the files an earlier send left in the "
              f"composer ({seen['listed']})", file=sys.stderr)
        pause(ATTACH_EVERY_S)
        seen = composer_look(ws)
        if seen is None or seen["listed"]:
            return token, "the composer still lists a file an earlier send left"
    if not clock.files:
        return token, None
    if time.monotonic() >= end:
        return token, "the send's deadline passed before the files were attached"
    key = os.urandom(8).hex()
    count = len(clock.files)
    clock.moved = count
    try:
        why = _move_files(ws, token, prompt, clock.files, key, refusals)
    except (OSError, ValueError):
        why = "the page stopped answering while the files were moved"
    if why:
        return token, f"the files were not attached: {why}"
    moved_at, shown = time.monotonic(), []
    while True:
        seen = composer_look(ws, key)
        if seen is None or not seen["composer"] or seen.get("same") is not True:
            why = "the page was lost or unreadable while the files uploaded"
            break
        shown += [alert for alert in seen["alerts"] if alert not in shown]
        if (seen["listed"] == count and not seen["uploading"]
                and not seen.get("processing") and seen.get("send_enabled") is True):
            fresh, why = arm()
            if why:
                break
            return fresh, None
        if seen["listed"] > count or (seen["listed"] < count and
                                      time.monotonic() - moved_at >= ATTACH_SHORT_S):
            why = (f"the composer's file count is {seen['listed']}, not the "
                   f"{count} given")
            break
        if time.monotonic() >= end:
            why = (f"the send's deadline passed while the files uploaded (listed "
                   f"{seen['listed']} of {count}, uploading {seen['uploading']}, "
                   f"processing {seen.get('processing')}, send button enabled "
                   f"{seen.get('send_enabled')})")
            break
        pause(ATTACH_EVERY_S)
    if shown:
        why += f"; the app showed: {' / '.join(shown)}"
    return token, why


def retract(ws, token, prompt, clock, arm):
    disarm_guard(ws, token)
    if late() or getattr(ws, "timed_out", False):
        return False
    token, refusal = arm()
    if refusal:
        return False
    seen = composer_look(ws)
    ours = bool(seen) and 0 < seen["listed"] <= clock.moved
    try:
        raw = ws.evaluate(_js_abandon(token, prompt, files=ours))
        got = json.loads(raw) if isinstance(raw, str) else None
    except (OSError, ValueError):
        got = None
    disarm_guard(ws, token)
    if not (isinstance(got, dict) and got.get("send_guard_abandon") is True
            and got.get("ok") is True
            and (got.get("cleared") is True or got.get("why") == "empty")):
        return False
    for _ in range(4):
        seen = composer_look(ws)
        if seen is not None and not seen["listed"]:
            return True
        if late():
            break
        pause(ATTACH_EVERY_S)
    return False


def new_chat_refusal(seen):
    if (not isinstance(seen.get("href"), str) or "row" not in seen
            or not (seen["row"] is None or isinstance(seen["row"], str))):
        return "the page's sidebar and route could not be read"
    if seen["row"] is not None:
        conv, unsaved = row_conversation(seen["row"])
        if unsaved:
            return "the page has an unsaved conversation open"
        return f"the page has conversation {conv or seen['row']} open"
    if seen["href"] != MAIN_URL:
        return f"the page's route {seen['href']!r} is not an empty new chat"
    st = seen.get("state")
    if not isinstance(st, dict):
        return "the page's state could not be read"
    for key, want in NEW_CHAT_STATE.items():
        if key not in st:
            return f"the page's state has no {key} field"
        if type(st[key]) is not type(want):
            if key == "last_turn":
                return f"the page carries turns (last turn {st[key]!r})"
            return f"the page's state field {key} is {st[key]!r}"
    if st["temporary"]:
        return "the page is a temporary chat, which never gets a conversation id"
    if st["user_turns"] or st["assistant_turns"]:
        return (f"the page carries turns (user {st['user_turns']}, "
                f"assistant {st['assistant_turns']})")
    for key, want in NEW_CHAT_STATE.items():
        if st[key] != want:
            return f"the page's state field {key} is {st[key]!r}, not {want!r}"
    return None


REGISTER_WAIT_S = 10
REGISTER_EVERY_S = 0.5


def send_registered(ws):
    try:
        raw = ws.evaluate(r"""(() => JSON.stringify(Object.assign(
          {send_registered: true}, JSON.parse((%s)()))))()""" % _js_snapshot())
    except OSError:
        return None
    try:
        seen = json.loads(raw) if isinstance(raw, str) else None
    except ValueError:
        seen = None
    if not isinstance(seen, dict) or seen.get("send_registered") is not True:
        return None
    st = seen.get("state")
    if isinstance(st, dict) and (st.get("user_turns") or st.get("last_turn")
                                 or st.get("assistant_turns")
                                 or st.get("generating")):
        return True
    return isinstance(seen.get("row"), str)


def wait_registered(ws, wait_s=REGISTER_WAIT_S, token=None):
    seen = False
    for _ in range(max(int(wait_s / REGISTER_EVERY_S), 1)):
        if late() or getattr(ws, "timed_out", False):
            return False
        pause(REGISTER_EVERY_S)
        seen = send_registered(ws)
        if seen:
            return True
        if token and (observed_issue(ws, token) or (None,))[0]:
            return True
    return seen


def armed_guard(ws, token, script, marker):
    try:
        raw = ws.evaluate(script)
        seen = json.loads(raw) if isinstance(raw, str) else None
    except (OSError, ValueError):
        seen = None
    if not (isinstance(seen, dict) and seen.get(marker) is True
            and seen.get("token") == token):
        disarm_guard(ws, token)
        return None
    return seen


def arm_new_chat_guard(ws):
    token = os.urandom(8).hex()
    seen = armed_guard(ws, token, _js_arm_guard(token), "send_guard")
    if seen is None:
        return None, "the page's sidebar and route could not be read"
    refusal = new_chat_refusal(seen)
    if not refusal and seen.get("armed") is not True:
        refusal = "the page did not arm the send"
    if refusal:
        if seen.get("armed") is not False:
            disarm_guard(ws, token)
        return None, refusal
    return token, None


REPLY_TURN_NOT_ISSUED = ("the page's last rendered user turn is not the "
                         "conversation's current last prompt (by message "
                         "id)")


def arm_reply_guard(ws, conv, last_user_id, anywhere=False):
    if not isinstance(last_user_id, str) or not last_user_id:
        return None, "the current conversation holds no last prompt id to find on the page"
    token = os.urandom(8).hex()
    js = r"""(() => {
      const TOKEN = %s, CONV = %s, KEY = %s, ANYWHERE = %s;
      const seen = JSON.parse((%s)()), s = seen.state;
      const keys = [...document.querySelectorAll(%s)]
        .filter(t => t.querySelector(%s))
        .map(t => t.getAttribute('data-turn-key'));
      const same = KEY !== '' && (ANYWHERE ? keys.includes(KEY)
        : keys.length > 0 && keys[keys.length - 1] === KEY);
      const armed = seen.href === %s + CONV
        && (seen.row === null || seen.row === %s + CONV)
        && s && s.composer === true && s.generating === false
        && s.temporary === false && typeof s.last_turn === 'string' && same;
      %s
      return JSON.stringify(Object.assign({reply_guard: true, token: TOKEN,
                                          armed: !!armed, same}, seen));
    })()""" % (json.dumps(token), json.dumps(conv), json.dumps(last_user_id),
               json.dumps(bool(anywhere)),
               _js_snapshot(), json.dumps(TURN),
               json.dumps(USER_TURN), json.dumps(CONVERSATION_URL),
               json.dumps(CONVERSATION_PREFIX),
               _js_guard_record("armed", "JSON.stringify(seen)"))
    seen = armed_guard(ws, token, js, "reply_guard")
    if seen is None or seen.get("armed") is not True:
        disarm_guard(ws, token)
        if isinstance(seen, dict) and seen.get("same") is False:
            return None, REPLY_TURN_NOT_ISSUED
        return None, "the page did not prove the requested conversation ready"
    return token, None


OWNER_TURN_TRIES = 450
SNAPSHOT_EVERY_S = 2
SNAPSHOT_MAX_S = 30


def still_writing(why, err):
    return bool(err) and (pending_turn(err) or (why or "").startswith("stream "))


PROOF_NOT_SAVED = "its history proof was not saved"
PROOF_REFUSED = "its history proof was refused"


def checked_snapshot(ws, conv, policy, **proof_options):
    graph, err, why = _snapshot(ws, conv)
    turn = prompts = None
    proof_failed = False
    if graph is not None:
        turn, prompts, policy_error = policy(graph)
        if err is None:
            err = policy_error
            if err is None:
                err = remember_history(conv, graph, **proof_options)
                proof_failed = err is not None
            else:
                why = "turn policy failed"
    return turn, prompts, err, why, proof_failed


def settled_snapshot(ws, conv, tries=30, every_s=SNAPSHOT_EVERY_S,
                     owner_tries=OWNER_TURN_TRIES):
    whys = {}
    started = time.monotonic()
    budget, owner_budget, attempt, err = tries, owner_tries, 0, None
    wait = every_s
    while budget > 0 and owner_budget > 0 and not late():
        if attempt:
            pause(wait)
        attempt += 1
        turn, prompts, err, why, proof_failed = checked_snapshot(
            ws, conv, send_turn, own_turn=True)
        if err is None:
            _snapshot_note(attempt, started, whys, True)
            return turn, prompts, None
        if proof_failed:
            kind = PROOF_NOT_SAVED if proof_unwritten(err) else PROOF_REFUSED
            return None, None, f"{kind}: {err}"
        whys[why] = whys.get(why, 0) + 1
        if turn is not None and prompts > 1:
            owner_budget -= 1
            wait = every_s
        elif still_writing(why, err):
            wait = min(max(wait, 1) * 2, SNAPSHOT_MAX_S)
        else:
            budget -= 1
            wait = every_s
    if not attempt:
        err = "the send's deadline passed before the snapshot was read"
    _snapshot_note(attempt, started, whys, False)
    return None, None, err


def _snapshot_note(attempt, started, whys, passed):
    if passed and attempt == 1:
        return
    outcome = (f"passed on try {attempt}" if passed
               else f"did not pass after {attempt} tries")
    kinds = ", ".join(f"{why} x{n}" for why, n in whys.items())
    print(f"chatgpt-app: the check's snapshot {outcome}, "
          f"{time.monotonic() - started:.0f} s after its first, with tries that "
          f"failed: {kinds}", file=sys.stderr)


def stored_prompt(ws, conv, message_id=None):
    graph, err = app_get(ws, GRAPH_ROUTE, conv)
    if err:
        return None, 0, err
    head = _head(graph, conv)
    if isinstance(head, str):
        return None, 0, head
    path, err = conversation_path(graph)
    if err:
        return None, 0, err
    for node in path:
        if node["message"] is None:
            continue
        msg = _message(node)
        if msg is None:
            return None, 0, (f"message {node['id']} on the selected path is "
                             f"missing a field or reshaped")
        role = msg["author"]["role"]
        if role == "system":
            continue
        if role != "user":
            return None, 0, (f"message {msg['id']} ({role}) comes before the "
                             f"first prompt")
        if message_id is not None and msg["id"] != message_id:
            return None, 0, "the first user message is not this click's outgoing message"
        if msg["status"] != FINISHED:
            return None, 0, (f"prompt {msg['id']} is {msg['status']}, not "
                             f"{FINISHED}")
        text = _prompt_text(msg)
        if text is None:
            return None, 0, f"prompt {msg['id']} has no readable parts"
        return text, len(conversation_files.prompt_files(msg)), None
    return None, 0, "the selected branch holds no prompt yet"


def issue(ws, conv, prompt, port, target_id, clock=None, message_id=None):
    if not conv:
        return 5, ("the conversation has no saved id, so its stored prompt "
                   "could not be read")
    if conv.startswith(LOCAL_PREFIX):
        return 5, "a local conversation id cannot be issued"
    text, held, err = stored_prompt(ws, conv, message_id=message_id)
    if err:
        return 5, (f"the first prompt of conversation {conv} could not be "
                   f"read ({err})")
    if not exact_prompt(text, prompt=prompt):
        return 9, (f"of the prompts conversation {conv} stores on its "
                   f"selected branch, its first is not the prompt this send "
                   f"typed")
    given = len(getattr(clock, "files", ()))
    if held != given:
        return 9, (f"the first prompt conversation {conv} stores holds {held} "
                   f"files where this send was given {given}")
    with issued_lock():
        if conv in issued_ids():
            return 9, (f"conversation {conv} was issued before, so this send "
                       f"landed in an existing conversation")
        if clock is not None:
            clock.left = _run_prompt.left = "recording"
        with open(ISSUED_PATH, "a", encoding="utf-8") as handle:
            handle.write(json.dumps({
                "conversation_id": conv,
                "issued_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                "prompt_sha256": prompt_digest(prompt),
                "port": port, "target_id": target_id}) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        sync_directory(os.path.dirname(ISSUED_PATH))
    if clock is not None:
        clock.left = _run_prompt.left = "checked"
        publish_id(clock, conv)
    return None


ISSUE_EVERY_S = 3


def arm_issue_observer(ws, token):
    try:
        urls = getattr(ws, "_app_chunk_urls", None) or _app_chunks(ws)
        ws._app_chunk_urls = urls
        return ws.evaluate(ISSUE_OBSERVER_JS % json.dumps({
            "urls": urls, "token": token})) is True
    except TimeoutError:
        raise
    except (OSError, ValueError, TypeError):
        return False


ISSUE_OBSERVER_JS = r"""(async () => {
  const ARGS = %s;
  const Request = (await (APP_EXPORTS)(ARGS.urls)).find(([key, value]) =>
    key === 'Request' && typeof value?.streamPost === 'function')?.[1];
  if (typeof Request?.streamPost !== 'function') return false;
  let tap = globalThis.__chatgptIssueObserver;
  if (!tap) {
    tap = globalThis.__chatgptIssueObserver = {active: null};
    const original = Request.streamPost;
    tap.wrapper = function(route, options, ...rest) {
      const state = tap.active;
      let body;
      try { body = JSON.parse(options?.body); } catch {}
      const messages = body?.messages;
      const message = Array.isArray(messages) && messages.length === 1 ? messages[0] : null;
      const parts = message?.content?.parts;
      const own = state?.clicked && route === '/f/conversation'
        && body?.action === 'next' && body.conversation_id == null
        && message?.author?.role === 'user' && typeof message.id === 'string'
        && Array.isArray(parts)
        && (message.content?.content_type === 'text'
            ? parts.every(p => typeof p === 'string')
            : message.content?.content_type === 'multimodal_text'
              && parts.every(p => typeof p === 'string'
                || p?.content_type === 'image_asset_pointer'));
      if (!own) return original.call(this, route, options, ...rest);
      // Bind only the first matching dispatch after the guarded click.
      // App retries of that message can still supply its missing id.
      if (state.message_id && state.message_id !== message.id) state.conflict = true;
      state.message_id ??= message.id;
      const observe = event => {
        const data = event?.data;
        const candidate = data?.conversation_id ??
          (event?.event === 'delta' && data?.v && !Array.isArray(data.v)
            ? data.v.conversation_id : null);
        if (typeof candidate !== 'string' || !candidate
            || candidate.startsWith('local-chatgpt:')) return;
        if (state.conversation_id && state.conversation_id !== candidate) state.conflict = true;
        state.conversation_id ??= candidate;
      };
      return original.call(this, route, {...options, onEvent: event => {
        // Observation must never interrupt the app's own event delivery.
        try { observe(event); } catch { state.conflict = true; }
        return options.onEvent?.(event);
      }}, ...rest);
    };
    Request.streamPost = tap.wrapper;
  }
  if (Request.streamPost !== tap.wrapper) return false;
  tap.active = {token: ARGS.token, clicked: false,
                message_id: null, conversation_id: null, conflict: false};
  return true;
})()""".replace("APP_EXPORTS", APP_EXPORTS_JS)


def observed_issue(ws, token):
    try:
        got = ws.evaluate(r"""(() => {
          const state = globalThis.__chatgptIssueObserver?.active;
          return state?.token === %s && state.clicked && !state.conflict
            ? {conversation_id: state.conversation_id, message_id: state.message_id} : null;
        })()""" % json.dumps(token))
    except OSError:
        return None
    if not isinstance(got, dict):
        return None, None
    conv, message = got.get("conversation_id"), got.get("message_id")
    if (not isinstance(conv, str) or not conv or conv.startswith(LOCAL_PREFIX)
            or not isinstance(message, str) or not message):
        return None, None
    return conv, message


def publish_id(clock, conv):
    if clock.printed_id == conv:
        return
    if clock.printed_id:
        raise RuntimeError("attempt already issued a different id")
    clock.composer = "clean"
    _clear_click(clock)
    clock.conversation_id = conv
    try:
        update_attempt(clock, issued_id=conv, outcome="issued", composer="clean")
    finally:
        clock.printed_id = conv
        clock.left = _run_prompt.left = "issued"
        print(conv, flush=True)


def await_issue(ws, prompt, port, target_id, clock):
    conv, message = None, None
    refused = (5, "the conversation has no saved id, so its stored prompt "
                  "could not be read")
    while not late() and not getattr(ws, "timed_out", False):
        conv, message = observed_issue(ws, clock.issue_token) or (conv, message)
        clock.conversation_id = conv
        refused = issue(ws, conv, prompt, port, target_id, clock=clock,
                        message_id=message)
        if refused is None or refused[0] != 5:
            return conv, refused
        if attested(ws):
            return conv, (1, ATTESTATION_TEXT)
        pause(ISSUE_EVERY_S)
    return conv, refused


def attested(ws):
    try:
        return (new_reply(read_state(ws), 0)
                and ATTESTATION_TEXT in last_assistant_text(ws))
    except OSError:
        return False


FETCH_EVERY_S = 30


def fetch_history_turns(graph):
    turns, err = selected_turns(graph)
    return turns, None, err


PRINT_RESERVE_S = 10


def save_files(ws, conv, turns):
    end = cdp._bound
    end -= min(PRINT_RESERVE_S, remaining(end) / 10)

    def urls():
        found = getattr(ws, "_app_chunk_urls", None) or _app_chunks(ws)
        ws._app_chunk_urls = found
        return found

    conversation_files.deliver(ws, conv, turns, ISSUED_PATH + ".files", end,
                               urls, APP_EXPORTS_JS)


@fetch_read_retries()
def fetch_conversation(conv, port=PORT, pinned=False, wait=DEFAULT_WAIT,
                       max_instances=DEFAULT_MAX_INSTANCES,
                       timeout=DEFAULT_TIMEOUT, files=False):
    fetch_conversation.refused = False
    fetch_conversation.unread = False
    ws, target, lock = claim(port, None, wait, max_instances, pinned, inspection=True)
    if not ws:
        return None, target, port, None, False
    scan = target.get("port", port)
    try:
        wait_signed_in(ws, port=scan)
        err = why = None
        attempt = 0
        try:
            with cdp.bounded(time.monotonic() + timeout):
                while True:
                    if attempt:
                        print(f"chatgpt-app: fetch poll {attempt}: {why}",
                              file=sys.stderr)
                        pause(FETCH_EVERY_S)
                    attempt += 1
                    turns, _count, err, why, proof_failed = checked_snapshot(
                        ws, conv, fetch_history_turns)
                    if err is None or proof_failed:
                        if (proof_unread(err)
                                and replied(conv) is not False):
                            fetch_conversation.unread = True
                            return None, err, scan, target.get("id"), False
                        if (err and not err.startswith(PROOF_UNSAVED)
                                and replied(conv) is not False):
                            fetch_conversation.refused = True
                            return None, err, scan, target.get("id"), False
                        if err and err.startswith(PROOF_UNSAVED):
                            print(f"chatgpt-app: {err}, so fetch again "
                                  f"to refresh the snapshot", file=sys.stderr)
                        elif proof_unread(err):
                            print(f"chatgpt-app: {err}, so report it to the "
                                  f"owner",
                                  file=sys.stderr)
                        elif err:
                            print(f"chatgpt-app: {err}", file=sys.stderr)
                        if files:
                            save_files(ws, conv, turns)
                        return {"conversation_id": conv, "turns": turns,
                                "settled": True}, None, scan, \
                            target.get("id"), False
                    elif why == "turn policy failed":
                        why = "a turn not finished" if pending_turn(err) else None
                    if why is None or why == "a read failed":
                        return None, (f"conversation {conv} was not returned: "
                                      f"{err}"), scan, target.get("id"), False
        except TimeoutError:
            if fetch_timeout_code() == 12:
                return None, (f"conversation {conv} was not returned: HTTP "
                              f"{cooldown_status()} blocked conversation reading "
                              "until the deadline"), \
                    scan, target.get("id"), False
            reason = f" (last: {err})" if err else ""
            return None, (f"conversation {conv} was not returned: its reply "
                          f"had not settled when the fetch's {timeout} s of "
                          f"conversation reading passed{reason}"), \
                scan, target.get("id"), True
    finally:
        lock.release()
        mark_used(scan)


def pending_turn(err):
    return err.endswith(UNSETTLED)


def read_conversation(conv, reader=None):
    scan = VIEWER_PORT
    if not port_alive(scan):
        ok, msg = launch(scan, profile=managed_profile(scan))
        if not ok:
            return None, None, f"the viewer could not start: {msg}"
    target = port_alive(scan) and main_target(scan)
    if not target:
        return None, None, f"the viewer (port {VIEWER_PORT}) has no chat window"
    lock = WindowLock(scan, target["id"])
    if not lock.acquire():
        return None, None, "the read window is busy with another operation; retry later"
    try:
        return _read_conversation_locked(connect(target), scan, target, conv,
                                         reader or last_assistant_text)
    finally:
        lock.release()


def _read_conversation_locked(ws, scan, target, conv, reader):
    back = None
    current = conversation_id(ws)
    if read_state(ws).get("generating"):
        if current != conv:
            return None, None, ("the viewer is writing a reply in the owner's "
                                "conversation; retry once it has finished")
    else:
        back = current or ""
        try:
            opened = open_conversation(ws, conv, refresh=True)
        except OSError:
            _restore_view(ws, back)
            raise
        if not opened:
            _restore_view(ws, back)
            return None, None, (f"conversation {conv} did not open in the "
                                f"viewer (the account does not hold it, or it "
                                f"did not load within 20s)")
    try:
        return _read_open(ws, scan, target, conv, reader)
    finally:
        if back is not None:
            _restore_view(ws, back)


def _restore_view(ws, conv):
    for _ in range(2):
        if open_conversation(ws, conv) if conv else reset_chat(ws):
            return


def _read_open(ws, scan, target, conv, reader):
    state = read_state(ws)
    state["conversation_id"] = conversation_id(ws)
    state["port"], state["target_id"] = scan, target["id"]
    if state["conversation_id"] != conv:
        return None, None, "the read window changed conversation; retry by conversation id"
    text = reader(ws)
    text = text.strip() if isinstance(text, str) else text
    if conversation_id(ws) != conv:
        return None, None, "the read window changed conversation; retry by conversation id"
    return text, state, None


def rendered_answer(ws):
    raw = ws.evaluate(render_check.js_rendered_tree(
        TURN, ASSISTANT_BLOCK, PROGRESS_TONE))
    try:
        return json.loads(raw) if isinstance(raw, str) else None
    except ValueError:
        return None


def check_rendering(conv, port=PORT, pinned=False, wait=DEFAULT_WAIT,
                    max_instances=DEFAULT_MAX_INSTANCES):
    first, err, done_port, _tid, _unsettled = fetch_conversation(
        conv, port, pinned, wait, max_instances, timeout=READ_FALLBACK_S)
    if err:
        return None, err, done_port
    rendered, _state, err = read_conversation(conv, reader=rendered_answer)
    if err:
        return None, err, done_port
    second, err, done_port, _tid, _unsettled = fetch_conversation(
        conv, port, pinned, wait, max_instances, timeout=READ_FALLBACK_S)
    if err:
        return None, err, done_port
    last = first["turns"][-1]
    if (len(second["turns"]) != len(first["turns"])
            or second["turns"][-1] != last):
        return None, ("the conversation's last answer changed during the "
                      "check; run it again"), done_port
    if not rendered or not isinstance(rendered.get("tree"), list):
        return None, "the viewer rendered no answered turn", done_port
    ids = rendered.get("message_ids")
    if not isinstance(ids, list) or last["assistant_id"] not in ids:
        return None, (f"the viewer's last rendered turn "
                      f"({rendered.get('turn_key')!r}) does not carry the "
                      f"fetched answer's message id, so it is not shown to "
                      f"be that answer's rendering; nothing was compared"), \
            done_port
    out = render_check.check(last["assistant"], rendered["tree"])
    out.update(conversation_id=conv, assistant_id=last["assistant_id"],
               turn_exchange_id=last["turn_exchange_id"],
               rendered_turn_key=rendered.get("turn_key"))
    return out, None, done_port


def transcript(turns):
    parts = []
    for n, turn in enumerate(turns, 1):
        for side in ("user", "assistant"):
            part = f"===== turn {n}: {side} =====\n" + turn[side]
            listed = [f"{entry['name'] or '(no name)'}: "
                      + (entry["path"] if "path" in entry
                         else f"not saved: {entry['error']}")
                      for entry in turn[f"{side}_files"]]
            if listed:
                part += f"\n----- turn {n}: {side} files -----\n" + "\n".join(listed)
            parts.append(part)
    return "\n\n".join(parts)


def wait_signed_in(ws, tries=40, port=None):
    for _ in range(tries):
        st = read_state(ws)
        if st.get("composer"):
            return st
        if st.get("login"):
            if port in MANAGED_PORTS:
                print(f"NOT_SIGNED_IN: the managed instance on port {port} "
                      f"runs on its own CODEX_HOME, which is not signed in.",
                      file=sys.stderr)
                set_outcome(reason="signin", port=port)
            else:
                print("NOT_SIGNED_IN: sign in to ChatGPT once in the app "
                      "window, then retry.", file=sys.stderr)
            sys.exit(3)
        pause(1)
    report_error("ChatGPT composer not found (not signed in, or the UI "
          "changed; re-probe the selectors in ask.py).", file=sys.stderr)
    sys.exit(1)


def step_message_size(step):
    message = json.dumps({"id": 0, "method": "Runtime.evaluate", "params": {
        "expression": step, "returnByValue": True, "awaitPromise": True,
        "userGesture": True}})
    return len(message.encode())


def prompt_refusal(prompt):
    size = step_message_size(
        _js_send_step("0" * 16, "send_guard_insert", prompt, "")) + STEP_BODY_ROOM
    if size <= CDP_MESSAGE_MAX:
        return None
    return (f"the prompt is {len(prompt.encode())} bytes, and each step "
            f"that inserts or sends it would be one CDP message of about "
            f"{size} bytes, above the {CDP_MESSAGE_MAX} a DevTools server "
            f"reads; the prompt is never cut, so nothing was sent")


def read_prompt_file(path):
    try:
        if path == "-":
            raw = sys.stdin.buffer.read()
        else:
            with open(path, "rb") as handle:
                raw = handle.read()
    except OSError as exc:
        return None, f"--prompt-file {path}: {exc.strerror or exc}"
    try:
        prompt = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        return None, (f"--prompt-file {path}: not UTF-8 at byte "
                      f"{exc.start}")
    if not prompt:
        return None, f"--prompt-file {path}: empty, so there is no prompt"
    return prompt, None


JS_TRIM = (" \t\n\v\f\r\u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005"
           "\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000\ufeff")


def trim_prompt(prompt):
    trimmed = prompt.strip(JS_TRIM)
    removed = len(prompt) - len(trimmed)
    if removed:
        leading = len(prompt) - len(prompt.lstrip(JS_TRIM))
        print(f"chatgpt-app: trimmed {leading} leading and "
              f"{removed - leading} trailing whitespace characters", file=sys.stderr)
    return trimmed


def read_composer(ws, token):
    try:
        raw = ws.evaluate(_js_send_step(token, "send_guard_read", "", r"""
          return out({ok: true, text: text()});"""))
        got = json.loads(raw) if isinstance(raw, str) else None
    except (OSError, ValueError):
        got = None
    if not isinstance(got, dict) or got.get("send_guard_read") is not True:
        return None, None
    if got.get("ok") is not True:
        return None, got.get("why")
    if not isinstance(got.get("text"), str):
        return None, None
    return got["text"], None


def insert_prompt(ws, prompt, token, refusals=SEND_STEP_REFUSALS, clock=None):
    def untouched(why, reason=None):
        clock.preserve_composer = True
        if reason:
            clock.composer_refusal = reason
            set_outcome(reason=reason, composer="uncertain")
        disarm_guard(ws, token)
        return False, why

    earlier, saved = "", None
    if clock is not None:
        clock.insertion_started = False
        earlier, failed = read_composer(ws, token)
        if failed in ("gone", "changed", "no composer"):
            return untouched(f"{refusals[failed]} before the prompt was typed")
        if earlier is None:
            return untouched("earlier composer text could not be read; nothing replaced",
                             "composer_read")
    body = r"""
      const EARLIER = %s;
      const expected = () => text() === EARLIER;
      const keep = why => { drop(); return out({ok: false, why, untouched: true}); };
      e.focus();
      const late = proof();
      if (late) return keep(late);
      if (!expected()) return keep('not empty');
      const placed = select() || (text() === EARLIER ? null : 'not empty')
        || held(EARLIER !== '');
      if (placed) return keep(placed);
      // A paste in the task that selected is appended to the held text
      // (measured 2026-12-04): wait, then prove everything again.
      return new Promise(resolve => setTimeout(resolve, 0)).then(() => {
      const still = proof() || (text() === EARLIER ? null : 'not empty')
        || held(EARLIER !== '');
      if (still) return keep(still);
      for (let at = 0; at < PROMPT.length;) {
        let end = Math.min(at + %d, PROMPT.length);
        const unit = PROMPT.charCodeAt(end - 1);
        if (end < PROMPT.length && unit >= 0xD800 && unit <= 0xDBFF) end -= 1;
        const data = new DataTransfer();
        data.setData('text/plain', PROMPT.slice(at, end));
        e.dispatchEvent(new ClipboardEvent('paste',
          {clipboardData: data, bubbles: true, cancelable: true}));
        at = end;
        const moved = at < PROMPT.length && (proof() || held(false));
        if (moved) { drop(); return out({ok: false, why: moved}); }
      }
      const now = proof() || (text() === PROMPT ? null : 'not taken');
      if (now) { drop(); return out({ok: false, why: now}); }
      return out({ok: true});
      });""" % (json.dumps(earlier), PASTE_CHUNK)
    if clock is not None:
        if earlier:
            if step_message_size(_js_send_step(token, "send_guard_insert", prompt, body)) \
                    > CDP_MESSAGE_MAX:
                return untouched("earlier composer text and the prompt are too large "
                                 "to replace in one checked step; nothing replaced",
                                 "composer_size")
            try:
                if clock.port not in MANAGED_PORTS:
                    raise ValueError("replacement requires a managed instance")
                saved = save_composer(clock, earlier)
            except (OSError, ValueError):
                return untouched("earlier composer text could not be saved; nothing replaced",
                                 "composer_save")
        clock.insertion_started = True
    draft_is_prompt = bool(saved) and earlier == prompt
    got, why, lost = _send_step(ws, token, prompt, "send_guard_insert", body,
                                refusals, abandon=not draft_is_prompt)
    if lost and draft_is_prompt:
        clock.preserve_composer = True
    kept = bool(got and got.get("untouched") is True)
    if saved and not kept:
        done = "replaced" if why is None else "may have partly replaced"
        print(f"chatgpt-app: {done} {len(earlier)} characters of earlier composer "
              f"text, saved to {saved}", file=sys.stderr)
    if why and clock is not None and kept:
        clock.insertion_started = False
        clock.preserve_composer = True
        if why == refusals["not empty"]:
            clock.composer_refusal = "composer_changed"
            set_outcome(reason="composer_changed", composer="uncertain")
    if why:
        return False, f"{why} before the prompt was typed"
    return True, None


def click_send(ws, token, prompt, clock, refusals=SEND_STEP_REFUSALS, files=0):
    started = time.monotonic()
    end = clock.deadline - min(CLICK_RESERVE_S, remaining(clock.deadline) / 4)
    said, waiting, uploading = started, False, False
    while True:
        if waiting:
            pause(SEND_EVERY_S)
        if late() or waiting and time.monotonic() >= end:
            return False, (f"the send's deadline passed before the click: "
                           f"{refusals['uploading' if uploading else 'no button']} in "
                           f"{time.monotonic() - started:.0f} s of looking")
        if waiting and clock.port in MANAGED_PORTS:
            pending = _restart_pending(clock.port)
            if pending:
                clock.restart_pending = True
                return False, pending
        got, why, lost = _send_step(ws, token, prompt, "send_guard_send", r"""
          const stop = why => { drop(); return out({ok: false, why}); };
          const label = %s();
          if (label !== %s) { drop(); return out({ok: false, why: 'mode', label}); }
          const t = text();
          if (t !== PROMPT) return stop(t ? 'not the prompt' : 'empty');
          if (listed().length !== %d) return stop('files');
          const form = e.closest('form') || document;
          const b = [...form.querySelectorAll('button')]
            .find(b => /%s/.test(b.getAttribute('aria-label') || ''));
          const up = uploading();
          if (up || !b || b.disabled) {
            clearTimeout(g.timer);
            g.timer = setTimeout(() => { if (%s === g) delete %s; }, %d);
            return out({ok: true, sent: false, uploading: up,
                        visibility: document.visibilityState});
          }
          const observer = globalThis.__chatgptIssueObserver?.active;
          if (observer?.token === g.token) observer.clicked = true;
          b.click(); drop(); return out({ok: true, sent: true});"""
            % (MODE_LABEL_JS, json.dumps(MODE_CHATGPT), files, SEND_LABEL,
               GUARD, GUARD, GUARD_LIFE_MS), refusals)
        if lost:
            return None, f"{why} at the send"
        if why and got.get("why") == "mode":
            seen = read_page(ws)
            return False, (mode_refusal(clock, got.get("label"),
                                        seen and seen["access"])
                           + " before the prompt was sent")
        if why:
            return False, f"{why} before the prompt was sent"
        if got.get("sent") is True:
            if waiting:
                print(f"chatgpt-app: the send button was enabled after "
                      f"{time.monotonic() - started:.1f} s", file=sys.stderr)
            return True, None
        if got.get("sent") is not False:
            return None, "the click result did not prove whether a send occurred"
        waiting = True
        uploading = got.get("uploading") is True
        if got.get("visibility") and (got["visibility"] == "hidden") != clock.hidden:
            observe_page(ws, clock, tries=1, waiting="send button")
        if time.monotonic() - said >= SEND_WAIT_SAID_S:
            said = time.monotonic()
            print(f"chatgpt-app: still waiting for "
                  f"{'a file to finish uploading' if uploading else 'an enabled send button'} "
                  f"({said - started:.0f} s)", file=sys.stderr)


def last_assistant_text(ws):
    txt = ws.evaluate(r"""(() => {
      const turns = [...document.querySelectorAll('%s')]
        .filter(t => t.querySelector('%s'));
      const t = turns[turns.length - 1]; if (!t) return '';
      return [...t.querySelectorAll('%s')]
        .filter(b => b.getAttribute('data-markdown-text-tone') !== '%s')
        .map(b => b.innerText.trim()).filter(Boolean).join('\n\n');
    })()""" % (TURN, ASSISTANT_BLOCK, ASSISTANT_BLOCK, PROGRESS_TONE))
    return txt if isinstance(txt, str) else ""


def _open_picker(ws):
    return ws.evaluate(r"""(() => {
      const b = [...document.querySelectorAll('button')]
        .find(b => new RegExp(%s).test(b.getAttribute('aria-label') || ''));
      if (!b) return false;
      b.dispatchEvent(new PointerEvent('pointerdown', {bubbles: true}));
      b.click(); return true; })()""" % json.dumps(MODEL_BUTTON_LABEL))


PICKER_RESERVE_S = 10


def wait_for_picker(ws):
    while not late():
        disabled = ws.evaluate(r"""(() => {
          const b = [...document.querySelectorAll('button')]
            .find(b => new RegExp(%s).test(b.getAttribute('aria-label') || ''));
          return !!b && (b.disabled || b.getAttribute('aria-disabled') === 'true');
        })()""" % json.dumps(MODEL_BUTTON_LABEL))
        if disabled is not True:
            return
        if cdp._bound is not None \
                and time.monotonic() >= cdp._bound - PICKER_RESERVE_S:
            return
        pause(0.5)


def ensure_effort(ws, level=DEFAULT_EFFORT):
    ensure_effort.offered = None
    if read_state(ws).get("effort") == level:
        return True
    if level not in EFFORT_STEPS or not _open_picker(ws):
        return False
    done = False
    want = EFFORT_STEPS.index(level)
    for _ in range(8):
        pause(0.4)
        seen = ws.evaluate(r"""(() => {
          const s = document.querySelector('%s'); if (!s) return null;
          s.focus();
          return [+s.getAttribute('aria-valuenow'), +s.getAttribute('aria-valuemax')];
        })()""" % EFFORT_SLIDER)
        if not (isinstance(seen, list) and len(seen) == 2
                and all(type(v) is int for v in seen)):
            continue
        now, top = seen
        ensure_effort.offered = EFFORT_STEPS[:top + 1]
        if want > top:
            break
        if now == want and read_state(ws).get("effort") == level:
            done = True
            break
        if now < want:
            ws.key("ArrowRight", "ArrowRight", 39)
        elif now > want:
            ws.key("ArrowLeft", "ArrowLeft", 37)
    ws.key("Escape", "Escape", 27)
    pause(0.3)
    return done and read_state(ws).get("effort") == level


def establish_effort(ws, level):
    if level == "keep":
        return True
    wait_for_picker(ws)
    return ensure_effort(ws, level) or ensure_effort(ws, level)


def effort_refusal(ws, level):
    offered = getattr(ensure_effort, "offered", None)
    why = ("the effort slider could not be read" if offered is None
           else f"the slider offers {', '.join(offered)}")
    return (f"could not set effort to {level} (the window is at "
            f"{read_state(ws).get('effort')}; {why}); nothing was sent. "
            f"--effort takes a level the slider offers, and keep runs at "
            f"whatever the picker holds.")


def verify_effort(ws, level, clock):
    try:
        observed = read_state(ws).get("effort")
    except TimeoutError:
        raise
    except (OSError, ValueError):
        if level != "keep":
            raise
        observed = None
    if level == "keep" or observed == level:
        try:
            update_attempt(clock, effort=observed)
        except TimeoutError:
            raise
        except (OSError, ValueError) as exc:
            print(f"WARNING: the verified effort could not be recorded ({exc})",
                  file=sys.stderr)
        return True
    report_error("requested reasoning effort was not established; nothing sent", file=sys.stderr)
    return False


def read_model(ws):
    _open_picker(ws)
    name = None
    for _ in range(6):
        pause(0.25)
        name = ws.evaluate(r"""(() => {
          const i = document.querySelector('%s');
          return i ? i.innerText.split('\n')[0].trim() : null; })()""" % MODEL_ITEM)
        if name:
            break
    ws.key("Escape", "Escape", 27)
    return name if isinstance(name, str) and name else None


def new_reply(st, base_assistant, base_turn=None):
    if st.get("assistant_turns", 0) >= base_assistant + 1:
        return True
    return bool(base_turn and st.get("last_turn")
                and st.get("last_turn") != base_turn and st.get("last_answered"))


QUIET_READS = 8


def poll_reply(ws, base_assistant, timeout, base_turn=None, deadline=None):
    last = ""
    stable = quiet = 0
    if deadline is None:
        deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        st = read_state(ws)
        text = ""
        if new_reply(st, base_assistant, base_turn):
            text = last_assistant_text(ws)
        finished = not st.get("generating") and not st.get("streaming")
        quiet = quiet + 1 if finished and not text else 0
        if quiet >= QUIET_READS:
            return "", True
        if text and text == last:
            stable += 1
            if finished and stable >= 3:
                return text.strip(), True
        else:
            stable = 0
        last = text
        pause(2)
    st = read_state(ws)
    if new_reply(st, base_assistant, base_turn):
        return (last or last_assistant_text(ws)).strip(), False
    return "", False


def inspect_attempt(identity):
    with issued_lock():
        with open(attempt_file(identity), encoding="utf-8") as handle:
            return json.load(handle)


def classify_ui_failure(state, phase):
    if state.get("unread"):
        return 1, "proof_unread"
    if state.get("refused"):
        return 9, "contradicted"
    if state.get("signed_out"):
        return 3, "signin"
    if state.get("wrong_mode"):
        return 1, "mode"
    return (6, "busy") if state.get("busy") else (1, phase)


def _busy(error):
    pending = getattr(claim, "restart_pending", None)
    return "busy" in str(error) or bool(pending and pending in str(error))


def claim_failure(phase, error):
    if phase == "send" and claim.work_refused:
        set_outcome(reason="work", port=None)
        return 8
    state = {"signed_out": getattr(claim, "signed_out", None),
             "wrong_mode": getattr(claim, "wrong_mode", None),
             "busy": _busy(error)}
    code, reason = classify_ui_failure(state, phase)
    set_outcome(reason=reason, port=state["signed_out"])
    return code


def inspection_failure(conv, error, phase):
    code, reason = classify_ui_failure({
        "unread": getattr(fetch_conversation, "unread", False),
        "refused": getattr(fetch_conversation, "refused", False),
        "signed_out": getattr(claim, "signed_out", None),
        "wrong_mode": getattr(claim, "wrong_mode", None),
        "busy": _busy(error)}, phase)
    set_outcome(reason=reason, issued_id=conv,
                port=getattr(claim, "signed_out", None))
    if reason == "proof_unread":
        set_outcome(path=history_file(conv))
    report_error(f"{error}", file=sys.stderr)
    return code


SUBCOMMANDS = ("reap", "fetch", "read", "show", "render-check", "signin", "up",
               "status", "windows", "instances", "down", "new-window",
               "close-window")


def cli_help_text():
    return f"""Direct CLI (agents: agent.py --help)
  ask.py [--file PATH]... --prompt-file PATH|- | PROMPT
  ask.py reply ID [--file PATH]... --prompt-file PATH|- | reply ID PROMPT
  ask.py fetch ID | read [--all] ID | show ID | render-check ID
  ask.py attempt ATTEMPT_ID
  ask.py up | signin --port N | status | windows | instances
  ask.py new-window | close-window ID | down

One UTF-8 prompt source; '-' reads stdin. The word 'reply' is a reserved
subcommand: send that literal prompt by file. Only JavaScript trim edge
characters are removed (counts on stderr); empty/oversized prompts are refused
before allocation. Internal whitespace, Markdown, links and code stay exact.
Every prompt has exactly these level-two headings, each once, in this order,
`## Request` first and each with text under it, and no other top-level
Markdown heading: {', '.join(prompt_form.HEADINGS)}.
Another form exits 2.
--file PATH attaches a file, once per file in the order given; any type the
app accepts; a missing, non-regular, unreadable or empty one exits 2.
Options: --timeout SECONDS (default {DEFAULT_TIMEOUT}, whole operation),
--effort none|medium|high|max|keep (default {DEFAULT_EFFORT}), --meta PATH,
--wait SECONDS (default {DEFAULT_WAIT}), --max-instances N (default
{DEFAULT_MAX_INSTANCES}), --no-grow, --show. Direct maintenance also accepts
--port N, --window ID, --profile PATH and --headless where applicable.
Managed ports: {', '.join(map(str, MANAGED_PORTS))}; each has its own home and
sign-in. The allocator reuses ready workers before growth; owner app/viewer
are outside worker allocation. Agents use repair status/windows for selectors.
send/reply print the issued id once exact stored prompt proof is durable,
before settlement; --meta writes metadata. Every failure ends with NEXT.
fetch/read/show/reply require an issued id. fetch returns settled JSON with
conversation_id and turns (user, assistant Markdown source, user_id,
assistant_id, turn_exchange_id, update_time, user_files, assistant_files);
no partial snapshot is printed. fetch and read --all save every file under
{ISSUED_PATH}.files/; each entry has name, mime_type, size and
path or error. read --all prints that snapshot as a transcript. plain read and render-check
use the viewer; render-check compares the last answer's source and rendering.
signin/show deliberately raise a window. down/close-window are deliberate
maintenance. reap is internal idle shutdown, including pending uncertain-click
restarts; it leaves owner app/viewer and durable attempt/issued records alone.
Exit meanings:
{help_text()}"""


def main(argv=None):
    started = time.monotonic()
    main.outcome = {}
    main.clock = None
    main.fetch_reads = None
    main.readonly_probe = False
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) == 2 and args[0] == "attempt":
        print(json.dumps(inspect_attempt(args[1]), ensure_ascii=False))
        return 0
    if args == ["--help"]:
        print(cli_help_text())
        return 0
    if os.path.exists(OFF_SWITCH):
        report_error(f"ChatGPT use is stopped by the owner ({OFF_SWITCH} exists)",
                     file=sys.stderr)
        set_outcome(reason="off_switch")
        return 2
    show_after = whole = False
    timeout = DEFAULT_TIMEOUT
    effort = DEFAULT_EFFORT
    wait = DEFAULT_WAIT
    meta_path = None
    window = profile = None
    headless = False
    max_instances = DEFAULT_MAX_INSTANCES
    port = PORT
    pinned = False
    prompt_file = None
    files = []
    rest = []
    while args:
        flag = args.pop(0)
        if not flag.startswith("--"):
            rest.append(flag)
            continue
        if flag in REMOVED_FLAGS:
            print(f"{flag} is removed: {REMOVED_FLAGS[flag]}", file=sys.stderr)
            return 2
        if flag == "--show":
            show_after = True
        elif flag == "--all":
            whole = True
        elif flag == "--timeout":
            timeout = int(args.pop(0))
        elif flag == "--wait":
            wait = int(args.pop(0))
        elif flag == "--effort":
            effort = args.pop(0)
            if effort not in EFFORT_STEPS + ("keep",):
                print(f"--effort takes one of {', '.join(EFFORT_STEPS)} or "
                      "keep", file=sys.stderr)
                return 2
        elif flag == "--meta":
            meta_path = args.pop(0)
        elif flag == "--prompt-file":
            if prompt_file is not None:
                print("--prompt-file is given once: one prompt per send",
                      file=sys.stderr)
                set_outcome(reason="prompt_source")
                return 2
            if not args:
                print("--prompt-file takes PATH ('-' for stdin)",
                      file=sys.stderr)
                set_outcome(reason="prompt_source")
                return 2
            prompt_file = args.pop(0)
        elif flag == "--file":
            if not args:
                print("--file takes PATH", file=sys.stderr)
                set_outcome(reason="file")
                return 2
            files.append(args.pop(0))
        elif flag == "--window":
            window = args.pop(0)
        elif flag == "--port":
            port = int(args.pop(0))
            pinned = True
        elif flag == "--profile":
            profile = args.pop(0)
        elif flag == "--headless":
            headless = True
        elif flag == "--max-instances":
            max_instances = int(args.pop(0))
        elif flag == "--no-grow":
            max_instances = 0
        else:
            print(f"unknown flag {flag}", file=sys.stderr)
            return 2
    args = rest
    main.readonly_probe = bool(args and args[0] in ("status", "windows", "signin"))
    replying = bool(args and args[0] == "reply")
    if replying:
        selectors = [flag for flag, given in (("--window", window),
                     ("--port", pinned), ("--all", whole)) if given]
        if len(args) >= 2 and selectors:
            print(f"a reply's issued id alone selects its conversation, so "
                  f"{', '.join(selectors)} cannot also be given",
                  file=sys.stderr)
            set_outcome(reason="reply_selector")
            return 2
        if len(args) < 2:
            print("usage: ask.py reply ID [--prompt-file PATH|- | PROMPT]",
                  file=sys.stderr)
            set_outcome(reason="reply_word")
            return 2
        refusal = unissued(args[1])
        if refusal:
            report_error(f"{refusal}", file=sys.stderr)
            set_outcome(reason="reply_word")
            return 10
    if files and args and args[0] in SUBCOMMANDS:
        print(f"--file belongs to a send or reply, not to {args[0]}",
              file=sys.stderr)
        set_outcome(reason="file")
        return 2
    if prompt_file is not None and args and not (replying and len(args) == 2):
        extra = args[2] if replying else args[0]
        print(f"--prompt-file gives the send its prompt, so {extra!r} "
              f"cannot also be given", file=sys.stderr)
        set_outcome(reason="prompt_source")
        return 2
    if args and args[0] == "reap":
        return reap()
    if args and args[0] in ("fetch", "read", "show", "render-check"):
        if len(args) != 2 or window or (whole and args[0] != "read") \
                or (meta_path and args[0] != "read"):
            print(f"usage: ask.py {args[0]} "
                  f"{'[--all] [--meta PATH] ' if args[0] == 'read' else ''}"
                  f"CONVERSATION_ID "
                  f"(the id a send printed, which nothing else selects)",
                  file=sys.stderr)
            return 2
        refusal = unissued(args[1])
        if refusal:
            report_error(f"{refusal}", file=sys.stderr)
            return 10
    if args and args[0] in ("fetch", "read", "show", "render-check"):
        set_outcome(issued_id=args[1], phase=args[0])
    if args and (args[0] == "fetch" or (args[0] == "read" and whole)):
        set_outcome(phase="fetch")
        out, err, done_port, target_id, unsettled = fetch_conversation(
            args[1], port, pinned, wait, max_instances, timeout=timeout,
            files=True)
        if err and fetch_timeout_code() == 12:
            print(f"chatgpt-app: rate limited: {err}", file=sys.stderr)
            set_outcome(reason="rate_limited")
            return 12
        if err and unsettled:
            print(f"chatgpt-app: reply unsettled: {err}", file=sys.stderr)
            set_outcome(reason="unsettled")
            return 11
        if err:
            return inspection_failure(args[1], err, "inspection")
        if args[0] == "read":
            if meta_path:
                with open(meta_path, "w", encoding="utf-8") as handle:
                    json.dump({
                        "conversation_id": out["conversation_id"],
                        "port": done_port, "target_id": target_id,
                        "user_turns": len(out["turns"]),
                        "assistant_turns": len(out["turns"]),
                        "generating": False}, handle, ensure_ascii=False)
            print(transcript(out["turns"]))
        else:
            print(json.dumps(out, ensure_ascii=False))
        return 0
    if args and args[0] == "render-check":
        out, err, done_port = check_rendering(args[1], port, pinned, wait,
                                              max_instances)
        if done_port in MANAGED_PORTS and not pinned:
            quit_if_free(done_port)
        if err:
            return inspection_failure(args[1], err, "inspection")
        print(json.dumps(out, ensure_ascii=False))
        if not out["match"]:
            set_outcome(reason="render")
            return 1
        return 0
    if args and args[0] == "show":
        out, err = show(args[1])
        if err:
            report_error(f"{err}", file=sys.stderr)
            set_outcome(reason="show")
            return 1
        print(json.dumps(out, ensure_ascii=False))
        return 0
    if args and args[0] == "read":
        text, state, err = read_conversation(args[1])
        if err:
            report_error(f"{err}", file=sys.stderr)
            set_outcome(reason="diagnostic")
            return 1
        if meta_path:
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump({k: state.get(k) for k in (
                    "conversation_id", "port", "target_id", "user_turns",
                    "assistant_turns", "generating")}, handle, ensure_ascii=False)
        print(text)
        if state.get("generating") or state.get("streaming"):
            print("chatgpt-app: the reply is still being written, and this is "
                  "what had arrived", file=sys.stderr)
            set_outcome(reason="read_pending")
            return 5
        return 0
    if args and args[0] == "signin":
        if len(args) != 1 or not pinned or port not in MANAGED_PORTS:
            print(f"usage: ask.py signin --port N, N one of "
                  f"{', '.join(str(p) for p in MANAGED_PORTS)}: opens that "
                  f"managed port's own instance for the owner to sign in",
                  file=sys.stderr)
            return 2
        rc, msg = signin(port)
        print(msg, file=sys.stderr if rc else sys.stdout)
        return rc
    if args and args[0] == "up":
        own = {managed_profile(p) for p in MANAGED_PORTS + (VIEWER_PORT,)}
        if profile and os.path.abspath(os.path.expanduser(profile)) in own:
            print(f"--profile {profile} is a managed instance's own profile, so "
                  f"use `ask.py up --port N` with N one of "
                  f"{', '.join(str(p) for p in MANAGED_PORTS)}",
                  file=sys.stderr)
            return 2
        if pinned and port in MANAGED_PORTS:
            if profile:
                print(f"port {port} is managed and runs on its own profile "
                      f"and home, so drop --profile", file=sys.stderr)
                return 2
            ok, msg = up_managed(port)
        elif not (pinned or profile):
            live = worker_ports()
            if live:
                ok, msg = True, (f"a managed instance is up on "
                                 f"{', '.join(str(q) for q in live)}")
            else:
                new_port, msg = grow(max_instances)
                ok = new_port is not None
        else:
            ok, msg = launch(port, profile=profile, headless=headless)
        print(msg, file=sys.stderr if not ok else sys.stdout)
        return 0 if ok else 1
    if args and args[0] == "status":
        ws, target = attach(port, window)
        out = {"port": port, "alive": port_alive(port), "window": bool(ws)}
        if ws:
            out["target_id"] = target["id"]
            out.update(read_state(ws))
        else:
            out["reason"] = target
            elsewhere = [q for q in worker_ports() if q != port]
            if not elsewhere and not pinned and app_running():
                out["reason"] = (
                    f"{target} - but ChatGPT IS open, just without a debug "
                    f"port. That is not an outage: a prompt with no --port "
                    f"starts a managed instance on its own (so does `ask.py "
                    f"up`). Do not ask the owner to quit the app.")
            if elsewhere:
                out["alive_elsewhere"] = elsewhere
                out["reason"] = (
                    f"{target} BUT an instance IS live on "
                    f"{', '.join(str(q) for q in elsewhere)} and a prompt with no "
                    f"--port would use it. --port names one instance; it is not "
                    f"how you reach the app.")
        print(json.dumps(out, ensure_ascii=False))
        return 0
    if args and args[0] == "windows":
        if not port_alive(port):
            print(json.dumps({"port": port, "alive": False, "windows": []}))
            return 1
        rows = []
        for target in chat_targets(port):
            row = {"id": target["id"], "busy": WindowLock.busy(port, target["id"])}
            try:
                state = read_state(connect(target))
            except OSError as exc:
                row["error"] = str(exc)
            else:
                row["live"] = window_live(state)
                row.update(state)
            rows.append(row)
        print(json.dumps({"port": port, "alive": True, "windows": rows},
                         ensure_ascii=False))
        return 0
    if args and args[0] == "instances":
        rows = []
        for scan in [PORT] + list(MANAGED_PORTS) + [VIEWER_PORT]:
            if not port_alive(scan):
                continue
            targets = chat_targets(scan)
            rows.append({
                "port": scan,
                "managed": is_managed(scan),
                "pid": instance_pid(scan),
                "windows": len(targets),
                "busy": sum(WindowLock.busy(scan, t["id"]) for t in targets),
            })
        print(json.dumps({"instances": rows}, ensure_ascii=False))
        return 0
    if args and args[0] == "down":
        targets = ([port] if pinned else
                   [p for p in MANAGED_PORTS if port_alive(p)])
        stopped = []
        for scan in targets:
            if not port_alive(scan):
                continue
            if not is_managed(scan):
                report_error(f"the app on port {scan} was not started by this "
                      "script; quit it yourself (Cmd+Q)", file=sys.stderr)
                return 1
            if _quit_with_helpers(scan):
                stopped.append(scan)
        print(json.dumps({"stopped": stopped}))
        return 0
    if args and args[0] == "new-window":
        target, reason = open_window(port)
        if not target:
            report_error(f"{reason}", file=sys.stderr)
            return 1
        print(target["id"])
        return 0
    if args and args[0] == "close-window":
        if len(args) < 2:
            print("usage: ask.py close-window ID", file=sys.stderr)
            return 2
        matches = matching_windows(chat_targets(port), args[1])
        if not matches:
            report_error(f"no chat window whose id starts with {args[1]!r}",
                  file=sys.stderr)
            return 1
        if close_target(matches[0]["id"], port):
            print(matches[0]["id"])
            return 0
        report_error(f"the app refused to close {matches[0]['id'][:8]}",
              file=sys.stderr)
        return 1
    if not args and prompt_file is None:
        print('usage: `ask.py up | signin --port N | status | windows | '
              'instances | '
              'new-window | close-window ID | reply CONV --prompt-file PATH|- | '
              'reply CONV PROMPT | fetch CONV | show CONV | '
              'read [--all] CONV | render-check CONV | '
              'down | [--show] '
              '[--window ID] [--port N] [--timeout N] [--wait N] '
              '[--effort none|medium|high|max|keep] '
              '[--max-instances N] [--no-grow] [--meta PATH] '
              '[--file PATH]... "prompt" | --prompt-file PATH`',
              file=sys.stderr)
        return 2
    clock = SendClock(timeout, started)
    inherited = os.environ.get("CHATGPT_APP_INVOCATION_DEADLINE")
    if inherited is not None:
        inherited = float(inherited)
        if not math.isfinite(inherited):
            raise ValueError("invalid invocation deadline")
        clock.deadline = min(clock.deadline, inherited)
    main.clock = clock
    clock.files = [os.path.abspath(path) for path in files]
    clock.stage = "input" if prompt_file is not None else "claim"
    end = clock.deadline
    clock.deadline -= min(FINISH_S, timeout / 10)
    try:
        return _send_bounded(clock, args, prompt_file, port, window, pinned,
                             show_after, wait, max_instances, timeout,
                             meta_path, effort)
    finally:
        finalize_attempt(clock, end)


def _send_bounded(clock, args, prompt_file, port, window, pinned, show_after,
                  wait, max_instances, timeout, meta_path, effort):
    with send_output(clock):
        try:
            with clock.bounded():
                return _send_input(clock, args, prompt_file, port, window, pinned,
                                   show_after, wait, max_instances, timeout,
                                   meta_path, effort)
        except (cdp.SendDeadline, TimeoutError, CDPError) as exc:
            if clock.printed_id and clock.left == "issued":
                if clock.reported_timeout:
                    return 11
                return timed_out(clock, "issued", clock.port)
            if clock.printed_id:
                reason = str(exc) or type(exc).__name__
                report_error(f"could not show: post-issue deadline check "
                      f"(cdp._left()): {reason}", file=sys.stderr)
                set_outcome(reason="show")
                return 0
            if time.monotonic() < clock.deadline:
                raise
            if clock.reported_timeout:
                return 5
            return timed_out(clock, clock.left, clock.port)
        finally:
            clock.done()


def _send_input(clock, args, prompt_file, port, window, pinned, show_after,
                wait, max_instances, timeout, meta_path, effort):
    reply_id = args[1] if args and args[0] == "reply" else None
    if reply_id:
        args = args[2:]
    if prompt_file is not None:
        prompt, why = read_prompt_file(prompt_file)
        if why:
            report_error(f"{why}", file=sys.stderr)
            set_outcome(reason="prompt_source")
            return 2
    elif reply_id and len(args) != 1:
        print(f"a reply takes one prompt after its id: `ask.py reply "
              f"{reply_id} --prompt-file PATH|-` or one PROMPT argument, and "
              f"nothing was sent", file=sys.stderr)
        set_outcome(reason="prompt_source")
        return 2
    elif len(args) != 1:
        print("one prompt per send, as a single argument", file=sys.stderr)
        return 2
    else:
        prompt = args[0]
    prompt = trim_prompt(prompt)
    if not prompt:
        report_error("prompt is empty after trimming; nothing was sent",
              file=sys.stderr)
        set_outcome(reason="prompt_source")
        return 2
    refusal = prompt_form.form_refusal(prompt)
    if refusal:
        report_error(f"{refusal}; nothing was sent", file=sys.stderr)
        set_outcome(reason="prompt_form")
        return 2
    refusal = prompt_refusal(prompt)
    if refusal:
        report_error(f"{refusal}", file=sys.stderr)
        set_outcome(reason="prompt_size")
        return 2
    refusal = next(filter(None, map(file_refusal, clock.files)), None)
    if refusal:
        report_error(f"{refusal}; nothing was sent", file=sys.stderr)
        set_outcome(reason="file")
        return 2
    clock.enter("claim")
    if window and not pinned:
        found, _target = find_window(window)
        if found:
            port = found
    if port == VIEWER_PORT:
        print(f"port {VIEWER_PORT} is the viewer, not a worker: a send never "
              f"runs there", file=sys.stderr)
        return 2

    if (pinned or window) and port not in MANAGED_PORTS:
        report_error("sends use managed instances only", file=sys.stderr)
        return 2
    try:
        begin_attempt(clock, prompt, reply_id)
    except (OSError, ValueError) as exc:
        report_error(f"attempt could not be recorded; nothing sent: {exc}", file=sys.stderr)
        return 1
    rc = 5
    try:
        rc, target = _send(clock, port, window, wait, max_instances, pinned,
                           prompt, timeout, meta_path, effort, reply_id=reply_id)
    except BaseException as exc:
        rc = exception_exit(clock, exc)
        raise
    finally:
        clock.rc = rc
    if target is None:
        return rc
    conv = target.get("conversation_id")
    if show_after and rc == 0 and conv:
        try:
            clock.enter("show")
            out, err = show(conv)
        except SystemExit as stop:
            out, err = None, f"the viewer step stopped with exit {stop.code}"
        except (cdp.SendDeadline, Exception) as exc:
            out, err = None, str(exc) or type(exc).__name__
        if err:
            report_error(f"could not show: {err}", file=sys.stderr)
            set_outcome(reason="show")
        else:
            print(f"chatgpt-app: shown {json.dumps(out)}", file=sys.stderr)
    if rc == 0 and conv:
        cdp._left()
    return rc


def _send(clock, port, window, wait, max_instances, pinned, prompt, timeout,
          meta_path, effort, reply_id=None):
    clock.enter("claim")
    try:
        ws, target, lock = claim(port, window, wait, max_instances, pinned)
    except (TimeoutError, CDPError):
        if not late():
            raise
        return timed_out(clock, "nothing", port), None
    if not ws:
        if late():
            return timed_out(clock, "nothing", port), None
        for seen in claim.passed_pages.values():
            record_page(clock, seen)
        clock.done()
        report_error(f"{target}", file=sys.stderr)
        rc = claim_failure("send", target)
        if claim.work_refused:
            clock.refusal_reason = "work"
        return rc, None
    for seen in claim.passed_pages.values():
        record_page(clock, seen)
    clock.port = target.get("port", port)
    clock.target_id = target.get("id")
    update_attempt(clock, port=clock.port, target_id=clock.target_id)
    try:
        if reply_id:
            conv_lock = WindowLock("reply", prompt_digest(reply_id))
            if not conv_lock.acquire():
                report_error("this conversation is busy with another reply; "
                      "nothing sent", file=sys.stderr)
                set_outcome(reason="busy")
                return 6, None
            try:
                rc = run_reply(ws, target, reply_id, prompt, timeout,
                               meta_path, effort, clock)
            finally:
                conv_lock.release()
        else:
            rc = run_prompt(ws, target, prompt, port=port, timeout=timeout,
                            meta_path=meta_path, effort=effort, clock=clock)
        if not ui_late(ws):
            record_page(clock, read_page(ws), exit_code=rc)
    finally:
        with _alarm_held():
            try:
                _clear_click(clock)
            finally:
                _end_click(clock)
                lock.release()
        if not late():
            mark_used(target.get("port", port))
            if target.get("port", port) in MANAGED_PORTS:
                start_reaper()
    stuck = target.get("port", port)
    if clock.attested and stuck in MANAGED_PORTS and not (pinned or window) \
            and not late():
        print(f"chatgpt-app: port {stuck} hit the attestation challenge, "
              f"so that instance is retired for the next send to start on a "
              f"fresh one", file=sys.stderr)
        try:
            retire(stuck)
        except (TimeoutError, CDPError):
            if not late():
                raise
    elif not reply_id and getattr(clock, "composer", "clean") != "clean" \
            and getattr(clock, "click", "no") == "no" \
            and not getattr(clock, "preserve_composer", False) \
            and stuck in MANAGED_PORTS and not (pinned or window) and not late():
        print(f"chatgpt-app: port {stuck}'s composer may hold text, so that "
              f"instance is quit for the next send to start on an empty one",
              file=sys.stderr)
        try:
            quit_if_free(stuck)
        except (TimeoutError, CDPError):
            if not late():
                raise
    return rc, target


def save_reply_snapshot(conv, path):
    try:
        with issued_lock():
            durable_json(history_file(conv), history_saved(path))
            with open(replied_file(conv), "w", encoding="utf-8") as handle:
                handle.flush()
                os.fsync(handle.fileno())
            sync_directory(os.path.dirname(replied_file(conv)))
    except OSError as exc:
        return f"{PROOF_UNSAVED}: {exc}"


def reply_current_path(ws, conv):
    graph, err = app_get(ws, GRAPH_ROUTE, conv)
    if err:
        return None, err
    head = _head(graph, conv)
    if isinstance(head, str):
        return None, head
    path, err = conversation_path(graph)
    if err:
        return None, err
    return path, None


def reply_last_user(ws, conv):
    path, err = reply_current_path(ws, conv)
    if err:
        return None, err
    users = [node for node in path if _role(node) == "user"]
    if not users:
        return None, "the conversation holds no user message"
    return users[-1], None


def await_reply_issue(ws, conv, prompt, previous_id, clock):
    while not late():
        try:
            if conversation_id(ws) != conv:
                return 5, "the window changed conversation after the reply click"
            path, err = reply_current_path(ws, conv)
            users = [n for n in path if _role(n) == "user"] if not err else []
            node = users[-1] if users else None
        except OSError:
            return 5, "the page stopped answering after the reply click"
        if not err and node and node["id"] != previous_id:
            msg = _message(node)
            if msg is not None and msg["status"] == FINISHED:
                if not exact_prompt(_prompt_text(msg), prompt=prompt):
                    return 9, "the last stored user message is not the reply typed"
                held = len(conversation_files.prompt_files(msg))
                given = len(getattr(clock, "files", ()))
                if held != given:
                    return 9, (f"the stored reply holds {held} files where it "
                               f"was given {given}")
                if _exchange(msg) is not None:
                    clock.left = _run_prompt.left = "stored"
                    clock.composer = "clean"
                    clock.reply_user_id = msg["id"]
                    end = next((i for i, n in enumerate(path) if n["id"] == msg["id"]), None)
                    if end is None:
                        return 11, "the sent user message moved before snapshot saving"
                    err = save_reply_snapshot(conv, path[:end + 1])
                    return (11, err) if err else None
        pause(ISSUE_EVERY_S)
    return 5, "the new last user message could not be proven before the deadline"


REPLY_LEFT = ("nothing sent, and the typed reply or its files may be left in "
              "that conversation's composer")

def cleanup_reply(ws, conv, token, prompt, last_user_id, clock):
    if getattr(clock, "click", "no") != "no":
        return False
    if getattr(clock, "preserve_composer", False):
        disarm_guard(ws, token)
        return False
    taken = retract(ws, token, prompt, clock,
                    lambda: arm_reply_guard(ws, conv, last_user_id,
                                            anywhere=True))
    clock.composer = "clean" if taken else "uncertain"
    update_attempt(clock, composer=clock.composer)
    return taken


def run_reply(ws, target, conv, prompt, timeout, meta_path, effort, clock):
    where = target.get("port", PORT)
    clock.left = _run_prompt.left = "nothing"

    clock.conversation_id = conv
    clock.reply = True
    refusal = stage_boundary(ws, clock, "prepare")
    if refusal:
        report_error(f"{refusal}; nothing sent", file=sys.stderr)
        return 8
    if read_state(ws).get("policy"):
        dismiss_policy(ws)
    wait_signed_in(ws, port=where)
    opened = open_conversation(ws, conv)
    if not opened and read_state(ws).get("policy") and dismiss_policy(ws):
        opened = open_conversation(ws, conv, refresh=True)
    if not opened:
        report_error("the requested conversation did not open; nothing sent",
              file=sys.stderr)
        return 8
    node, refusal = reply_last_user(ws, conv)
    if refusal and ui_late(ws):
        return timed_out(clock, "nothing", where)
    if refusal:
        report_error(f"could not read the last user message: {refusal}; nothing sent",
              file=sys.stderr)
        return 8
    last_user_id = node["id"]
    refusal = stage_boundary(ws, clock, "prepare")
    if refusal:
        report_error(f"{refusal}; nothing sent", file=sys.stderr)
        return 8
    if not establish_effort(ws, effort):
        if ui_late(ws):
            return timed_out(clock, "nothing", where)
        report_error(effort_refusal(ws, effort), file=sys.stderr)
        return 7
    model = read_model(ws) if meta_path else None
    state = read_state(ws)
    refusal = stage_boundary(ws, clock, "insert")
    if refusal:
        report_error(f"{refusal}; nothing sent", file=sys.stderr)
        return 8
    token, refusal = arm_reply_guard(ws, conv, last_user_id)
    if refusal and ui_late(ws):
        return timed_out(clock, "nothing", where)
    if refusal:
        report_error(f"{refusal}; nothing sent", file=sys.stderr)
        return 8
    clock.left = _run_prompt.left = "typed"
    clock.composer = "uncertain"
    update_attempt(clock, composer="uncertain")
    _typed, refusal = insert_prompt(ws, prompt, token,
                                    refusals=REPLY_STEP_REFUSALS, clock=clock)
    if ui_late(ws):
        return timed_out(clock, "typed", where)
    if refusal and not clock.insertion_started:
        report_error(f"{refusal}; nothing typed or sent", file=sys.stderr)
        return 8
    if refusal:
        taken = cleanup_reply(ws, conv, token, prompt, last_user_id, clock)
        report_error(f"{refusal}; {'nothing sent' if taken else REPLY_LEFT}",
              file=sys.stderr)
        if not taken:
            set_outcome(reason="composer", composer="uncertain")
        return 8
    refusal = stage_boundary(ws, clock, "attach")
    if not refusal:
        token, refusal = attach_files(
            ws, token, prompt, clock,
            lambda: arm_reply_guard(ws, conv, last_user_id),
            refusals=REPLY_STEP_REFUSALS)
    if refusal:
        taken = cleanup_reply(ws, conv, token, prompt, last_user_id, clock)
        report_error(f"{refusal}; {'nothing sent' if taken else REPLY_LEFT}",
              file=sys.stderr)
        if not taken:
            set_outcome(reason="composer", composer="uncertain")
        return 8
    old_token = token
    token, refusal = arm_reply_guard(ws, conv, last_user_id)
    if refusal and ui_late(ws):
        return timed_out(clock, "typed", where)
    if refusal:
        taken = cleanup_reply(ws, conv, old_token, prompt, last_user_id, clock)
        report_error(f"{refusal}; {'nothing sent' if taken else REPLY_LEFT}",
              file=sys.stderr)
        if not taken:
            set_outcome(reason="composer", composer="uncertain")
        return 8
    if not verify_effort(ws, effort, clock):
        cleanup_reply(ws, conv, token, prompt, last_user_id, clock)
        return 7
    refusal = stage_boundary(ws, clock, "click")
    if refusal:
        taken = cleanup_reply(ws, conv, token, prompt, last_user_id, clock)
        report_error(f"{refusal}; {'nothing sent' if taken else REPLY_LEFT}",
              file=sys.stderr)
        if not taken:
            set_outcome(reason="composer", composer="uncertain")
        return 8
    clock.left = _run_prompt.left = "maybe"
    clicked, refusal = click_once(ws, token, prompt, clock,
                                  refusals=REPLY_STEP_REFUSALS)
    if clicked is False:
        clock.left = _run_prompt.left = "typed"
        if ui_late(ws):
            return timed_out(clock, "typed", where)
        taken = cleanup_reply(ws, conv, token, prompt, last_user_id, clock)
        report_error(f"{refusal}; {'nothing sent' if taken else REPLY_LEFT}",
              file=sys.stderr)
        if not taken:
            set_outcome(reason="composer", composer="uncertain")
            return 8
        return _refused_click(clock)
    if ui_late(ws):
        return timed_out(clock, "maybe", where)
    enter_stage(ws, clock, "register")
    refused = await_reply_issue(ws, conv, prompt, last_user_id, clock)
    if refused and refused[0] == 11:
        target["conversation_id"] = conv
        publish_id(clock, conv)
        clock.left = _run_prompt.left = "issued"
        print(f"chatgpt-app: reply stores this prompt but {refused[1]}", file=sys.stderr)
        return 11
    if refused and refused[0] == 5 and ui_late(ws):
        return timed_out(clock, "maybe", where)
    if refused:
        rc, why = refused
        report_error(f"{why}; reply was not sent again", file=sys.stderr)
        set_outcome(reason="diagnostic")
        return rc
    return finish_prompt(ws, target, conv, timeout, meta_path, model, state,
                         clock, reply=True)


def settled_reply_snapshot(ws, conv, user_id, tries=30,
                           owner_tries=OWNER_TURN_TRIES):
    err = "the reply did not settle"
    wait = SNAPSHOT_EVERY_S
    while not late():
        graph, err, why = _snapshot(ws, conv)
        owner_turn = False
        if graph is not None:
            path, path_error = conversation_path(graph, leaf=True)
            if err is None:
                err = path_error
            if path_error is None:
                users = [i for i, node in enumerate(path) if _role(node) == "user"]
                start = next((i for i in users if path[i]["id"] == user_id), None)
                if start is None:
                    if err is None:
                        return None, "the sent user message is no longer selected", True
                else:
                    end = next((i for i in users if i > start), len(path))
                    turns, turn_error = _path_turns(path[start:end],
                                                    followed=end < len(path))
                    owner_turn = turn_error is None and bool(turns) and end < len(path)
                    if err is None:
                        err = turn_error
                        if err is None and turns:
                            err = save_reply_snapshot(conv, path[:end])
                            return (None, err, False) if err else (turns[-1], None, False)
        if why == "a read failed":
            return None, err, False
        if owner_turn:
            owner_tries -= 1
            if owner_tries <= 0:
                return None, err, False
            wait = SNAPSHOT_EVERY_S
        elif still_writing(why, err):
            wait = min(wait * 2, SNAPSHOT_MAX_S)
        else:
            tries -= 1
            if tries <= 0:
                return None, err, False
            wait = SNAPSHOT_EVERY_S
        pause(wait)
    return None, err, False


def run_prompt(ws, target, prompt, clock, port=PORT, timeout=DEFAULT_TIMEOUT,
               meta_path=None, effort=DEFAULT_EFFORT):
    try:
        return _run_prompt(ws, target, prompt, port, timeout, meta_path,
                           effort, clock)
    except TimeoutError:
        return timed_out(clock, _run_prompt.left, target.get("port", port))
    finally:
        if getattr(clock, "issue_token", None) and not ui_late(ws):
            with contextlib.suppress(OSError):
                ws.evaluate(r"""(() => {
                  const tap = globalThis.__chatgptIssueObserver;
                  if (tap?.active?.token === %s) tap.active = null;
                })()""" % json.dumps(clock.issue_token))


def _run_prompt(ws, target, prompt, port, timeout, meta_path, effort, clock):
    where = target.get("port", port)
    clock.left = _run_prompt.left = "nothing"

    refusal = stage_boundary(ws, clock, "prepare")
    if refusal:
        report_error(f"{refusal}; nothing was sent", file=sys.stderr)
        return 8
    if read_state(ws).get("policy"):
        dismiss_policy(ws)
    wait_signed_in(ws, port=where)
    if not establish_effort(ws, effort):
        if ui_late(ws):
            return timed_out(clock, "nothing", where)
        report_error(effort_refusal(ws, effort), file=sys.stderr)
        return 7
    model = read_model(ws) if meta_path else None
    before = read_state(ws)

    refusal = stage_boundary(ws, clock, "insert")
    if refusal:
        report_error(f"{refusal}; nothing was sent", file=sys.stderr)
        return 8
    token, refusal = arm_new_chat_guard(ws)
    if refusal:
        report_error(f"{refusal}; nothing was sent", file=sys.stderr)
        return 8
    clock.left = _run_prompt.left = "typed"
    clock.composer = "uncertain"
    update_attempt(clock, composer="uncertain")
    _typed, refusal = insert_prompt(ws, prompt, token, clock=clock)
    if ui_late(ws):
        return timed_out(clock, "typed", where)
    if refusal:
        report_error(f"{refusal}; nothing was sent; composer may hold text", file=sys.stderr)
        return 8
    def take_back():
        taken = retract(ws, token, prompt, clock,
                        lambda: arm_new_chat_guard(ws))
        clock.composer = "clean" if taken else "uncertain"
        update_attempt(clock, composer=clock.composer)
        return taken

    refusal = stage_boundary(ws, clock, "attach")
    if not refusal:
        token, refusal = attach_files(ws, token, prompt, clock,
                                      lambda: arm_new_chat_guard(ws))
    if refusal:
        left = "" if take_back() else "; composer may hold text or files"
        report_error(f"{refusal}; nothing was sent{left}", file=sys.stderr)
        return 8
    if not verify_effort(ws, effort, clock):
        take_back()
        return 7
    refusal = stage_boundary(ws, clock, "click")
    if refusal:
        left = "" if take_back() else "; composer may hold text or files"
        report_error(f"{refusal}; nothing was sent{left}", file=sys.stderr)
        return 8
    clock.left = _run_prompt.left = "maybe"
    clicked, refusal = click_once(ws, token, prompt, clock)
    if clicked is False:
        clock.left = _run_prompt.left = "typed"
        left = "" if take_back() else "; composer may hold text or files"
        report_error(f"{refusal}; nothing was sent{left}", file=sys.stderr)
        return _refused_click(clock)
    if ui_late(ws):
        return timed_out(clock, "maybe", where)
    enter_stage(ws, clock, "register")
    seen = wait_registered(ws, token=getattr(clock, "issue_token", None))
    if not seen:
        print("chatgpt-app: the prompt may have been sent with no UI registration "
              "yet, so its completion stream is checked within the deadline",
              file=sys.stderr)

    clock.left = _run_prompt.left = "sent" if seen else "maybe"
    enter_stage(ws, clock, "check")
    conv, refused = await_issue(ws, prompt, where, target.get("id"), clock)
    if refused and refused[1] == ATTESTATION_TEXT:
        clock.done()
        clock.attested = True
        report_error("the reply is the app's attestation challenge page, so "
              "the prompt reached no model"
              + (f"; conversation {conv} is known" if conv else "")
              + "; it was not sent again and no id was issued.",
              file=sys.stderr)
        set_outcome(reason="diagnostic")
        return 1
    if refused and ui_late(ws):
        return timed_out(clock, _run_prompt.left, where)
    if refused:
        rc, refusal = refused
        clock.done()
        report_error(f"{refusal}; the prompt was sent, but no id was issued"
              + (", and its outcome is unknown." if rc == 5 else "."),
              file=sys.stderr)
        if rc == 5:
            set_outcome(reason="diagnostic")
        return rc
    return finish_prompt(ws, target, conv, timeout, meta_path, model, before,
                         clock)


def finish_prompt(ws, target, conv, timeout, meta_path, model, before, clock,
                  reply=False):
    where = target.get("port", PORT)

    target["conversation_id"] = conv
    publish_id(clock, conv)
    clock.left = _run_prompt.left = "issued"
    print(f"chatgpt-app: issued {conv}, waiting for its reply",
          file=sys.stderr)
    enter_stage(ws, clock, "reply")

    def write_meta(settled):
        if not meta_path:
            return
        with open(meta_path, "w", encoding="utf-8") as handle:
            json.dump({
                "model": model,
                "effort": before.get("effort"),
                "settled": settled,
                "port": where,
                "target_id": target.get("id"),
                "conversation_id": conv,
            }, handle, ensure_ascii=False)

    write_meta(False)
    text, settled = poll_reply(
        ws, before.get("assistant_turns", 0) if reply else 0, timeout,
        base_turn=before.get("last_turn") if reply else None,
        deadline=clock.deadline - min(
            REPORT_RESERVE_S, remaining(clock.deadline) / 2))
    if ATTESTATION_TEXT in text:
        clock.done()
        clock.attested = True
        report_error(f"conversation {conv} is issued, but its reply is the "
              f"app's attestation challenge page: the prompt reached no "
              f"model, and it was not sent again.", file=sys.stderr)
        set_outcome(reason="diagnostic")
        return 1
    why = "the page still showed it being written"
    if settled:
        enter_stage(ws, clock, "settle")
        if reply:
            turn, err, refused = settled_reply_snapshot(
                ws, conv, user_id=getattr(clock, "reply_user_id", None))
            if refused:
                clock.done()
                report_error(f"the continued conversation was refused: {err}",
                      file=sys.stderr)
                set_outcome(reason="contradicted")
                return 9
        else:
            turn, _prompts, err = settled_snapshot(ws, conv)
            if turn is None and err and err.startswith(PROOF_REFUSED):
                clock.done()
                report_error(f"the sent conversation was refused: {err}",
                      file=sys.stderr)
                set_outcome(reason="contradicted")
                return 9
        if turn is None:
            settled, why = False, f"its snapshot did not pass ({err})"
    clock.done()
    if not settled:
        if ui_late(ws):
            return timed_out(clock, "issued", where)
        print(f"chatgpt-app: reply unsettled: conversation {conv} is issued, "
              f"and its reply was not proven settled: {why}.",
              file=sys.stderr)
        set_outcome(reason="unsettled")
        return 11
    clock.left = _run_prompt.left = "settled"
    clock.composer = "clean"
    write_meta(True)
    print("chatgpt-app: reply settled", file=sys.stderr)
    return 0


_run_prompt.left = "nothing"
REPORT_RESERVE_S = 3


REMOVED_FLAGS = {
    "--continue": "ordinary sends open a new conversation (d-ah-20261010-155932); "
                  "use `reply ID --prompt-file PATH` for a verified "
                  "continuation (d-ah-20261013-210432, superseded by d-ah-20261019-215321)",
    "--temporary": "a temporary chat has no conversation id, so it can never "
                   "be issued or fetched",
    "--new": "every ordinary send is a new conversation; drop the flag "
             "(`reply ID --prompt-file PATH` is the one route that continues "
             "an issued conversation)",
}


def report_error(text, **kwargs):
    set_outcome(error_reported=True)
    print(f"ERROR: {text}", **kwargs)


def set_outcome(**context):
    if not hasattr(main, "outcome"):
        main.outcome = {}
    main.outcome.update(context)


def outcome_context(rc):
    context = dict(getattr(main, "outcome", {}))
    if rc == 12 or rc == 11 and context.get("phase") == "fetch":
        retry = getattr(main, "fetch_reads", None)
        if retry is not None and retry.last_wait:
            context["retry_after"] = retry.wait_seconds()
        else:
            context["retry_after"] = FETCH_EVERY_S
        context["retry_after"] = max(context["retry_after"], math.ceil(shared_http_wait()))
    clock = getattr(main, "clock", None)
    if clock:
        context.update(phase=clock.stage or clock.last_stage, click=getattr(clock, "click", "no"),
                       known_conversation_id=clock.conversation_id,
                       composer=getattr(clock, "composer", "clean"),
                       saved_composer_path=getattr(clock, "saved_composer_path", None))
        if clock.printed_id or clock.reply:
            context["issued_id"] = clock.printed_id or clock.conversation_id
    context["proof"] = "contradicted" if rc == 9 else "settled" if rc == 0 else "incomplete"
    return context


def exception_exit(clock, exc):
    if clock:
        if clock.left == "settled":
            return 0
        if clock.printed_id or clock.left == "stored":
            return 11
        if getattr(clock, "click", "no") != "no":
            return 5
        if isinstance(exc, cdp.SendDeadline) or time.monotonic() >= clock.deadline:
            return 5
    if (not clock and isinstance(exc, TimeoutError)
            and getattr(main, "outcome", {}).get("phase") == "fetch"
            and fetch_timeout_code() == 12):
        return 12
    if isinstance(exc, SystemExit):
        return exc.code if isinstance(exc.code, int) else 1
    return 2 if isinstance(exc, (ValueError, IndexError)) else 1


def run():
    rc, diagnostic = 1, None
    try:
        rc = main()
    except cdp.SendDeadline:
        clock = getattr(main, "clock", None)
        with send_output(clock):
            rc = (timed_out(clock, clock.left, clock.port) if clock else
                  fetch_timeout_code() if getattr(main, "outcome", {}).get("phase") == "fetch" else 1)
    except (ValueError, IndexError, SystemExit, OSError, RuntimeError) as exc:
        clock = getattr(main, "clock", None)
        rc = exception_exit(clock, exc)
        if not isinstance(exc, SystemExit):
            diagnostic = str(exc)
        if rc == 11 and clock and not clock.printed_id and clock.left == "stored":
            with send_output(clock):
                print_stored_id(clock)
    clock = getattr(main, "clock", None)
    try:
        with send_output(clock):
            failed = (diagnostic or EXIT_MEANING.get(rc, f"command exited {rc}")
                      if diagnostic or rc and not getattr(main, "outcome", {}).get("error_reported") else None)
            step = (format_outcome(rc, **outcome_context(rc))
                    if rc or getattr(main, "outcome", {}).get("reason") == "show" else None)
            if failed:
                print(f"ERROR: {failed}" + (f", so {step}" if step else ""), file=sys.stderr)
            elif step:
                print(f"NEXT: {step}", file=sys.stderr)
    except cdp.SendDeadline:
        rc = (TIMED_OUT_EXIT.get(clock.left, 5) if clock else
              fetch_timeout_code() if getattr(main, "outcome", {}).get("phase") == "fetch" else 5)
    return rc


if __name__ == "__main__":
    sys.exit(run())
