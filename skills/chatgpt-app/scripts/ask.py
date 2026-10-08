#!/usr/bin/env python3
"""Send a prompt to the ChatGPT desktop app and print the reply.

Usage:
    python3 ask.py up                        # launch the app with a debug port
    python3 ask.py status                    # JSON: port, window, sign-in, model
    python3 ask.py windows                   # JSON: every chat window, busy or free
    python3 ask.py new-window                # open one more window, print its id
    python3 ask.py close-window ID           # close one window
    python3 ask.py show [--window ID] [CONV]  # put a conversation on the owner's screen
    python3 ask.py --show "prompt"           # ask, then show the conversation
    python3 ask.py read [--all] [--window ID] CONV  # read only this conversation
    python3 ask.py "prompt"                  # ask in a new chat (always; --new is accepted)
    python3 ask.py --continue --window ID "prompt"   # carry on that window's conversation
    python3 ask.py --temporary "prompt"      # in a temporary chat (not kept in history)
    python3 ask.py --timeout 600 "prompt"    # seconds to wait for the reply (default 300)
    python3 ask.py --effort high "prompt"    # none|medium|high|max (default max) or keep
    python3 ask.py --meta PATH "prompt"      # also write {model, effort, temporary, ...} to PATH
    python3 ask.py --window ID "prompt"      # use that window, waiting if it is busy
    python3 ask.py --port 9340 ...           # talk to ONE named instance
    python3 ask.py up --port 9340 --profile DIR   # start that second instance

`--port` names one instance. It is not how you reach ChatGPT: a prompt with no
--port claims a window on whatever instance is live, including the managed ones
this script starts, and `status`/`windows` are the only commands that answer
about a single port. A dead port therefore does NOT mean chatgpt is unusable --
`status` says `alive_elsewhere` when another instance is up, and a prompt would
have used it. Do not read one port's `alive: false` as an outage.

Drives the signed-in ChatGPT.app over the Chrome DevTools Protocol (cdp.py).
Inference runs on the owner's ChatGPT account: no API cost, but every prompt
is a real conversation on that account.

Parallel use has two axes, both measured 2026-09-19. Inside one app, File >
New Window gives another chat window with its own conversation, and two of
them generate at the same time (70s wall for a pair that takes 117s one after
the other). Beyond that, a second app instance launched with its own
--user-data-dir and --remote-debugging-port runs alongside the first and is
signed in already, because the session does not live in the Chromium profile.
Every call takes an flock on the window it uses, so callers that run in
parallel without --window spread over the free windows instead of colliding;
one that names a busy window waits for it.

Nothing takes the owner's screen except `show` and `--show`, which exist
because the owner asked to be shown a conversation sometimes. `show` opens the
conversation by its id in the viewer: one visible instance on VIEWER_PORT that
prompts never claim and `down` leaves alone unless that port is named. It does
so whichever instance answered, the owner's own included, because a raise
reaches a process and not one of its windows (see show()).

Exit codes: 0 reply printed | 1 app or window not reachable | 2 usage |
3 not signed in | 4 temporary chat could not be entered | 5 timed out (partial
text, if any, is still printed) | 6 every window was busy within --wait |
7 the reasoning effort could not be set (nothing was sent). A non-zero exit
ends stderr with a `NEXT:` line saying what the caller does about it.
"""
import fcntl
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cdp import (CDPError, CONVERSATION_URL, MAIN_URL, PORT, WS,  # noqa: E402
                 activate_target, chat_targets, close_target, main_target,
                 port_alive)

APP = "/Applications/ChatGPT.app"
DEFAULT_TIMEOUT = 300
DEFAULT_WAIT = 900          # seconds to wait for a free window
LOCK_DIR = os.path.join(tempfile.gettempdir(), "chatgpt-app-windows")
# Capacity this script may start for itself when every window is busy. The
# owner's own app is never one of these: a managed instance is headless, has
# its own profile under CACHE_DIR, and `down` will only quit one of these.
CACHE_DIR = os.path.expanduser("~/Library/Caches/chatgpt-app")
MANAGED_PORTS = (9336, 9337, 9338, 9339)
DEFAULT_MAX_INSTANCES = 2
# The one instance with a screen this script starts, and only `show` starts
# it. Outside MANAGED_PORTS on purpose: claim() never sends into it and
# reset_chat() never navigates it, so what the owner is reading stays put.
VIEWER_PORT = 9340
# A managed instance nobody has used for this long is quit by the reaper
# that grow() leaves running; the owner's app and the viewer are never reaped.
IDLE_SECONDS = 1800
# The app's device attestation sometimes meets a Cloudflare challenge, and the
# turn then holds the challenge page instead of an answer, with this string in
# it. The request never reached a model, so a retry on a fresh instance
# is safe; the stuck instance does not recover by itself (measured 2026-09).
ATTESTATION_TEXT = "attestation_challenge"
RETRY_FRESH = -1          # run_prompt's internal "retry on a new instance"

# Measured on ChatGPT.app 26.908 (2026-09-15), re-probed on 26.924 (2026-09-30)
# and on 26.928.31416 (2026-10-05: picker, slider and composer attribute).
# The app's DOM is not chatgpt.com's: there is no #prompt-textarea and no
# data-testid on the composer, so every hook here is an aria-label or a data-*
# attribute. Re-probe these first when a run misbehaves.
COMPOSER = '.ProseMirror[role="textbox"]'
SEND_LABEL = r"^(送信|Send)$"                 # appears only once text is typed
STOP_LABEL = r"停止|Stop"                      # visible while generating
# 26.924 wraps each exchange - the user bubble and everything the assistant
# renders for it - in one [data-turn-key] element. While a turn generates it
# holds many assistant blocks: interim commentary (tone "primary") and
# reasoning / tool step labels (tone "tertiary"); once it finishes they
# collapse to the answer block alone. So turns are counted by container and the
# reply is the last turn's blocks minus the step labels, never the last block.
USER_TURN = "[data-user-message-bubble]"
TURN = "[data-turn-key]"
ASSISTANT_BLOCK = '[data-markdown-text-style="assistant-message"]'
PROGRESS_TONE = "tertiary"
STREAMING = "[data-markdown-animated]"       # set on a turn while it streams
TEMP_ON_LABEL = r"一時チャットをオフ|Turn off temporary"
TEMP_MENU_ITEM = r"一時チャット|[Tt]emporary chat"
# 26.911 has a composer-bar button for it. 26.908 did not, which is why the
# File menu route is still here as the fallback.
TEMP_BUTTON_LABEL = r"^(一時チャット|Temporary chat)$"
# 26.924's picker button shows the reasoning effort (極高), not the model; the
# model is the checked radio inside the menu it opens, and the effort is also
# on the composer as an attribute.
MODEL_BUTTON_LABEL = r"モデルを選択|Select model|model"
MODEL_ITEM = '[role="menuitemradio"][aria-checked="true"]'
EFFORT_ATTR = "data-selected-reasoning-effort"
# The effort slider inside the picker menu, stop by stop: Instant, 中程度, 高,
# 極高, then Pro. Pro is locked on the owner's plan, and stepping onto it
# flips the attribute to "medium", so a setter never goes past 極高. Arrow keys
# on the focused slider move it one stop (measured 26.924, 2026-09-30; again on
# 26.928, 2026-10-05: stops 0-3 land none/medium/high/max, aria-valuemax 4, and
# the menu carries a 10月14日 retirement notice under the model list).
EFFORT_SLIDER = '[role="menu"] [role="slider"]'
EFFORT_STEPS = ("none", "medium", "high", "max")
DEFAULT_EFFORT = "max"
LOGIN_TEXT = r"^(log ?in|sign ?up|ログイン|登録)$"
# A workspace account re-acknowledges its policy when a window boots. When that
# call fails the window shows this modal over an empty page and nothing can be
# sent from it until the retry button is pressed; a window opened while it is
# failing comes up blank. Measured 2026-09-19.
POLICY_TEXT = r"workspace policy|ワークスペース(の)?ポリシー"
RETRY_LABEL = r"^(Try again|再試行|もう一度試す)$"
# A sidebar row carries its conversation id, and the open conversation's row
# holds an [aria-current="page"] element; a temporary chat has no row. Not
# every render keys its rows: the visible viewer, reloaded, drew the same list
# with no key on any row (measured 26.928, 2026-10-03), so the id is also read
# off the URL, and a conversation is opened by navigating to
# CONVERSATION_URL + id rather than by clicking a row. That route opens any
# conversation on the account, not only the recent ones the sidebar lists, and
# an id the account does not hold renders CONVERSATION_FAILED.
CONVERSATION_ROW = "data-sidebar-chatgpt-conversation-key"
CONVERSATION_PREFIX = "chatgpt:conversation:"
CONVERSATION_FAILED = r"会話を読み込めませんでした|couldn.t load"
NEW_WINDOW_ITEM = "新しいウィンドウ"
NEW_WINDOW_ITEM_EN = "New Window"


def _js_state():
    return r"""(() => {
      const q = s => document.querySelectorAll(s).length;
      const byLabel = re => [...document.querySelectorAll('button')]
        .find(b => new RegExp(re).test(b.getAttribute('aria-label') || ''));
      const login = [...document.querySelectorAll('a,button')].some(e =>
        e.offsetParent !== null && /%s/i.test((e.textContent || '').trim()));
      const picker = byLabel(%s);
      const effort = document.querySelector('[%s]');
      const retry = [...document.querySelectorAll('button')].find(b =>
        new RegExp(%s).test((b.innerText || '').trim()));
      const turns = document.querySelectorAll('%s');
      const tail = turns[turns.length - 1];
      return JSON.stringify({
        last_turn: tail ? tail.getAttribute('data-turn-key') : null,
        last_answered: !!tail && !!tail.querySelector('%s'),
        composer: !!document.querySelector('%s'),
        login,
        temporary: !!byLabel(%s),
        picker: picker ? picker.innerText.trim() : null,
        effort: effort ? effort.getAttribute('%s') : null,
        user_turns: q('%s'),
        assistant_turns: [...document.querySelectorAll('%s')]
          .filter(t => t.querySelector('%s')).length,
        generating: !!byLabel(%s),
        streaming: q('%s'),
        policy: !!retry && new RegExp(%s, 'i').test(document.body.innerText),
      });
    })()""" % (LOGIN_TEXT, json.dumps(MODEL_BUTTON_LABEL), EFFORT_ATTR,
               json.dumps(RETRY_LABEL), TURN, ASSISTANT_BLOCK, COMPOSER,
               json.dumps(TEMP_ON_LABEL), EFFORT_ATTR, USER_TURN, TURN,
               ASSISTANT_BLOCK,
               json.dumps(STOP_LABEL), STREAMING, json.dumps(POLICY_TEXT))


def read_state(ws):
    raw = ws.evaluate(_js_state())
    try:
        return json.loads(raw) if isinstance(raw, str) else {}
    except ValueError:
        return {}


def app_running():
    proc = subprocess.run(["pgrep", "-x", "ChatGPT"], capture_output=True)
    return proc.returncode == 0


def launch_command(port=PORT, profile=None, headless=False):
    """`open -a` for the one app, `open -n -a` for a second instance.

    Always with `-g`: launching must not pull the owner's screen to whatever
    this script is doing. The app still comes up and still answers CDP; it
    just does not become the frontmost application.

    A second instance needs its own --user-data-dir: Chromium's SingletonLock
    lives there, and without a fresh one `open -n` just hands the arguments to
    the running app. The new profile starts signed in anyway, because the
    ChatGPT session is not kept in the Chromium profile (measured 2026-09-19).
    """
    if profile:
        cmd = ["open", "-n", "-g", "-a", APP, "--args",
               f"--user-data-dir={os.path.expanduser(profile)}",
               f"--remote-debugging-port={port}"]
        if headless:
            cmd.append("--headless=new")
        return cmd
    return ["open", "-g", "-a", APP, "--args",
            f"--remote-debugging-port={port}"]


def launch(port=PORT, wait_s=40, profile=None, headless=False):
    """Start the app with a debug port, or reach one. Never kills a running app.

    When the owner's app is already open without a port - the ordinary case,
    since they launch it from the Dock - a port cannot be added to it, and
    telling the caller to quit it only stops the caller. A headless instance
    with its own profile starts instead; it is signed in already and nothing
    on the screen changes.

    Returns once a window can take a prompt, not when its page target
    appears: a fresh instance shows a target at about 2s and a usable
    composer at about 10s (measured 26.924, 2026-09-30), and a claim that
    looks in between skips the window and starts yet another instance.
    """
    if port_alive(port):
        return True, f"already up on CDP port {port}"
    if app_running() and not profile:
        live = [q for q in ([PORT] + list(MANAGED_PORTS)) if port_alive(q)]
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
        return False, (f"ChatGPT is open without a debug port and no headless "
                       f"instance could start ({msg}). This script never "
                       f"kills the app.")
    subprocess.run(launch_command(port, profile, headless), check=False)
    for _ in range(wait_s):
        time.sleep(1)
        target = port_alive(port) and main_target(port)
        if not target:
            continue
        try:
            state = read_state(connect(target))
        except OSError:
            continue
        if state.get("policy") or window_live(state):
            return True, f"up on CDP port {port}"
    if port_alive(port) and main_target(port):
        return True, (f"up on CDP port {port}, but its window was not ready "
                      f"within {wait_s}s")
    return False, f"launched but no chat window appeared within {wait_s}s"


def connect(target):
    ws = WS(target["webSocketDebuggerUrl"])
    ws.cmd("Runtime.enable")
    return ws


def attach(port=PORT, window=None):
    """Return (ws, target) for one chat window, or (None, reason).

    Reads only: no lock is taken, so `status` and `windows` never queue behind
    a run. Sending goes through claim().
    """
    if not port_alive(port):
        return None, (f"ChatGPT app is not reachable on CDP port {port}. "
                      "Start it explicitly: python3 scripts/ask.py up")
    windows = chat_targets(port)
    if not windows:
        return None, ("app is up but has no chat window (only the mascot / "
                      "side panel). Open a ChatGPT window and retry.")
    if window:
        matches = [t for t in windows if t["id"].lower().startswith(window.lower())]
        if not matches:
            return None, (f"no chat window whose id starts with {window!r} "
                          f"(open ones: {', '.join(t['id'][:8] for t in windows)})")
        return connect(matches[0]), matches[0]
    return connect(windows[0]), windows[0]


def window_live(state):
    """True if this window can actually send.

    Closing a window with Cmd+W leaves its page target alive and answering CDP:
    the composer is still in the DOM, a prompt still lands in it and the send
    still registers, but nothing ever generates and the run burns its whole
    timeout (measured 2026-09-19). Such a page stops rendering its header, so
    the model picker reads empty while a live window always shows a label on
    it (a model name before 26.924, the reasoning effort since). A window that
    is still booting reads the same way for about ten seconds.
    """
    return bool(state.get("composer")) and bool(state.get("picker"))


class WindowLock:
    """An flock on one window, held for as long as a run uses it.

    The app serialises nothing for us: two callers typing into the same
    composer interleave their prompts. The lock is per (port, target id), so a
    second caller takes the next free window instead of waiting, and the lock
    dies with the process that held it.
    """

    def __init__(self, port, target_id):
        self.path = os.path.join(LOCK_DIR, f"{port}-{target_id}.lock")
        self.handle = None

    def acquire(self, block=False):
        os.makedirs(LOCK_DIR, exist_ok=True)
        handle = open(self.path, "a+")
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | (0 if block else fcntl.LOCK_NB))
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
        """True if some other process holds this window right now."""
        probe = WindowLock(port, target_id)
        if probe.acquire():
            probe.release()
            return False
        return True


def managed_profile(port):
    return os.path.join(CACHE_DIR, f"instance-{port}")


def managed_ports(alive_only=True):
    return [p for p in MANAGED_PORTS if port_alive(p) or not alive_only]


def is_managed(port):
    """True if the app on `port` was started by this script.

    Read from the process's own arguments, not from a file someone could have
    left behind: `down` uses this to refuse to quit the owner's app.
    """
    pid = instance_pid(port)
    if not pid:
        return False
    cmd = subprocess.run(["ps", "-p", str(pid), "-o", "command="],
                         capture_output=True, text=True).stdout
    return f"--user-data-dir={managed_profile(port)}" in cmd


def grow(max_instances=DEFAULT_MAX_INSTANCES, wait_s=40):
    """Start one more headless instance for a caller with nowhere to run.

    Several sessions reach this at once, so the cap check, the choice of port
    and the launch all happen under one allocation lock, held until the new
    instance can take a prompt. A per-port lock was not enough: the cap was
    read outside it, and a caller that lost port 9336 moved on to 9337 rather
    than waiting, so four callers arriving together could start four instances
    under a cap of two. A caller that waited here re-reads the cap, finds the
    instance its neighbour started, and claims a window there instead.
    """
    alloc = WindowLock(0, "allocate")
    alloc.acquire(block=True)
    try:
        if len(managed_ports()) >= max_instances:
            return None, f"already at --max-instances {max_instances}"
        for port in MANAGED_PORTS:
            if port_alive(port):
                continue
            os.makedirs(CACHE_DIR, exist_ok=True)
            ok, msg = launch(port, wait_s=wait_s,
                             profile=managed_profile(port), headless=True)
            if ok:
                mark_used(port)
                start_reaper()
                return port, f"started a headless instance on port {port}"
            return None, msg
        return None, "no free managed port"
    finally:
        alloc.release()


def mark_used(port):
    """Record that a managed instance was just used; the reaper reads this."""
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
        return 0.0      # never marked: started outside grow(), leave it be


def start_reaper():
    """Leave one `ask.py reap` running for as long as a managed instance is.

    Detached, so it outlives the run that grew the instance. A second one
    exits at once on the reaper lock, so this is safe to call every time.
    """
    subprocess.Popen([sys.executable, os.path.abspath(__file__), "reap"],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)


def stop_instance(port, wipe=False, wait_s=15):
    """Quit one managed instance; with `wipe`, delete its profile too."""
    pid = instance_pid(port)
    if pid:
        subprocess.run(["kill", "-TERM", str(pid)], check=False)
    for _ in range(wait_s * 2):
        if not port_alive(port):
            break
        time.sleep(0.5)
    if wipe:
        shutil.rmtree(managed_profile(port), ignore_errors=True)


def reap_once(idle_s=IDLE_SECONDS):
    """Quit each managed instance idle for `idle_s`. Returns the ports quit.

    The backstop, not the ordinary route: a run that delivers its reply quits
    its own instance (see main). What is left for this is an instance whose
    run failed, timed out, or was named by its caller.
    """
    return [port for port in managed_ports()
            if is_managed(port) and idle_seconds(port) >= idle_s
            and quit_if_free(port)]


def quit_if_free(port):
    """Quit a managed instance unless one of its windows is in use.

    Every window of the instance is locked before it is quit, so a caller
    that claims one in between keeps it and the instance is skipped; the
    check and the kill cannot interleave with a claim.
    """
    locks = [WindowLock(port, t["id"]) for t in chat_targets(port)]
    held = [lock for lock in locks if lock.acquire()]
    try:
        if len(held) != len(locks):
            return False
        stop_instance(port)
        return True
    finally:
        for lock in held:
            lock.release()


def reap(idle_s=IDLE_SECONDS, every_s=60):
    """Run until no managed instance is left, quitting the idle ones."""
    me = WindowLock(0, "reaper")
    if not me.acquire():
        return 0
    try:
        while managed_ports():
            reap_once(idle_s)
            time.sleep(every_s)
    finally:
        me.release()
    return 0


def retire(port):
    """Replace a managed instance stuck on the attestation challenge.

    Quit it and delete its profile, under the allocation lock so no grow()
    starts on that profile meanwhile; the next growth comes up fresh.
    """
    alloc = WindowLock(0, "allocate")
    alloc.acquire(block=True)
    try:
        stop_instance(port, wipe=True)
    finally:
        alloc.release()


def claim(port=PORT, window=None, wait=DEFAULT_WAIT,
          max_instances=DEFAULT_MAX_INSTANCES, pinned=False, fresh=False):
    """Take a free chat window and return (ws, target, lock).

    Without --window it walks every window it can reach - the owner's app and
    any managed instance - and takes the first one it can lock, so callers
    spread out even when they are separate processes in separate sessions,
    which is the case an in-process lock never covered. When nothing is free it
    starts a headless instance of its own (up to `max_instances`) rather than
    queueing behind one composer. A pinned --port or --window turns both off:
    that caller asked for one window and waits for it.

    `fresh` is for --new: take only a window that carries no turns, reset a
    managed window that holds a finished conversation, and open one when
    neither is to be had. The sidebar's New chat button is not a route --
    measured 2026-09-30 on the owner's app and again on 26.928 (2026-10-01),
    the selector finds exactly one visible button and neither a bare .click()
    nor a full pointerdown / mousedown / pointerup / mouseup / click sequence
    clears the conversation, for ten seconds. A window opened by open_window
    is the bare index page, which IS a new chat (user_turns 0, assistant_turns
    0, composer present), so a new conversation is taken rather than clicked
    into being. This also keeps a prompt out of whatever the owner has open,
    which is how a brief reached the owner's own thread in the first place.
    A named `--window` goes through the same check: a managed window with a
    finished conversation is reset, and any other window that carries one is
    refused at once rather than typed into or waited for. Only `--continue`
    turns `fresh` off, and it needs a named window.

    The reset is for the managed instances only (see reset_chat): they are
    headless, so File > New Window has nothing to open on them since 26.928,
    and every one of their windows holds a conversation after one prompt. The
    owner's windows are never navigated away from what the owner is reading.
    """
    deadline = time.time() + max(wait, 0)
    reason = "app is up but has no chat window"
    grown = False
    opened = False
    while True:
        ports = [port] if (pinned or window) else [port] + managed_ports()
        for scan in ports:
            if not port_alive(scan):
                continue
            try:
                windows = chat_targets(scan)
            except OSError as exc:
                reason = f"could not list chat windows on port {scan}: {exc}"
                continue
            if window:
                windows = [t for t in windows
                           if t["id"].lower().startswith(window.lower())]
                if not windows:
                    return None, (f"no chat window whose id starts with "
                                  f"{window!r}"), None
            claimed = _claim_from(scan, windows, window, fresh=fresh)
            if claimed:
                mark_used(scan)
                return claimed
            if _claim_from.refused:
                return None, _claim_from.refused, None
            reason = _claim_from.reason or reason
        if fresh and not window and not opened:
            live = [q for q in ports if port_alive(q)]
            if live:
                # Every reachable instance, not just `port`. The owner launches
                # their app from the Dock, so PORT is normally dead and the
                # windows that exist are on the managed instances -- gating this
                # on port_alive(port) left --new with no route at all once each
                # managed window had been used once, which is a deadlock and not
                # a busy app. File > New Window reaches a --headless=new
                # instance too (measured 2026-09-30 on port 9336).
                opened = True
                _target = None
                for scan in live:
                    _target, msg = open_window(scan)
                    if _target:
                        break
                    reason = (f"{reason}; could not open a new chat window on "
                              f"{scan}: {msg}")
                if _target:
                    continue
        if not (pinned or window) and not grown:
            new_port, msg = grow(max_instances)
            grown = new_port is None
            if new_port:
                print(f"chatgpt-app: {msg}", file=sys.stderr)
                continue
            reason = f"{reason}; {msg}"
        if not port_alive(port) and not managed_ports():
            return None, (f"ChatGPT app is not reachable on CDP port {port}. "
                          "Start it explicitly: python3 scripts/ask.py up"), None
        if time.time() >= deadline:
            return None, reason, None
        time.sleep(2)


def _claim_from(port, windows, window, fresh=False):
    """Lock the first usable window of `windows`, or None. Reason on .reason.

    With `fresh`, a window that already carries turns is somebody's
    conversation and is skipped rather than typed into. When that window was
    named, waiting cannot change it, so the refusal goes on .refused and the
    claim ends.
    """
    _claim_from.reason = None
    _claim_from.refused = None
    for target in windows:
        lock = WindowLock(port, target["id"])
        if not lock.acquire():
            _claim_from.reason = "every chat window is busy"
            continue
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
        if not window_live(state) and not window:
            lock.release()
            _claim_from.reason = (f"window {target['id'][:8]} is a closed "
                                  "window's leftover page")
            continue
        if fresh and (state.get("user_turns") or state.get("assistant_turns")):
            if port in MANAGED_PORTS and not state.get("generating"):
                if reset_chat(ws):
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
                        f"and is not a managed worker, so it is never reset; "
                        f"pass --continue to join that conversation, or drop "
                        f"--window")
            lock.release()
            continue
        # Which instance answered travels with the target: a claim may
        # land on a managed instance the caller never named.
        target["port"] = port
        return ws, target, lock
    return None

_claim_from.reason = None
_claim_from.refused = None


def instance_pid(port=PORT):
    """The app process listening on `port`, or None.

    With two instances running, System Events' `process "ChatGPT"` picks one of
    them by luck; every menu click here goes to a pid instead.
    """
    out = subprocess.run(["lsof", "-nP", f"-iTCP:{port}", "-sTCP:LISTEN", "-t"],
                         capture_output=True, text=True).stdout.split()
    for pid in out:
        cmd = subprocess.run(["ps", "-p", pid, "-o", "command="],
                             capture_output=True, text=True).stdout
        if "ChatGPT.app/Contents/MacOS/ChatGPT" in cmd:
            return int(pid)
    return None


def _focus_now():
    """(process name, AeroSpace workspace) currently focused, either may be None."""
    proc = subprocess.run(
        ["osascript", "-e",
         'tell application "System Events" to get name of first process '
         'whose frontmost is true'],
        capture_output=True, text=True).stdout.strip() or None
    space = None
    if shutil.which("aerospace"):
        space = subprocess.run(["aerospace", "list-workspaces", "--focused"],
                               capture_output=True, text=True).stdout.strip() or None
    return proc, space


def _focus_restore(proc, space):
    """Put the screen back where it was before a menu click took it."""
    if proc:
        subprocess.run(
            ["osascript", "-e",
             'tell application "System Events" to set frontmost of (first '
             f'process whose name is "{proc}") to true'],
            capture_output=True, text=True)
    if space and shutil.which("aerospace"):
        subprocess.run(["aerospace", "workspace", space], capture_output=True)


def menu_click(pid, menu_index, names, keep_focus=True):
    """Click the first item of a menu whose name contains one of `names`.

    Addressed by pid and by menu index, never by process name: the menu bar is
    the frontmost app's, so the process is raised first and the item is matched
    by substring because the app ships a localised menu. Raising it takes the
    owner's screen, so unless the caller wants the app in front, whatever was
    frontmost - and the AeroSpace room it was on - is put back afterwards.
    This is the only route left that needs the screen at all; temporary chat
    and every send go through the DOM.
    """
    before = _focus_now() if keep_focus else (None, None)
    tests = " or ".join(f'n contains "{n}"' for n in names)
    script = (
        'tell application "System Events"\n'
        f'  set p to first process whose unix id is {pid}\n'
        '  set frontmost of p to true\n'
        '  delay 0.5\n'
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
    done = subprocess.run(["osascript", "-e", script],
                          capture_output=True, text=True)
    if keep_focus:
        _focus_restore(*before)
    return done.stdout.strip()


def dismiss_policy(ws, tries=3):
    """Press the workspace-policy modal's retry button until it clears.

    A failed acknowledgment blocks the whole window, and it is what a blank new
    window is showing. True if the window is usable afterwards.
    """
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
        time.sleep(4)
    state = read_state(ws)
    return bool(state.get("composer")) and not state.get("policy")


def reset_chat(ws, wait_s=15):
    """Navigate a window back to the bare index page; True once it is a clean chat.

    Page.navigate to MAIN_URL reloads the app in the same target, and the page
    that comes back is a new chat: composer present, picker labelled, no turns
    (measured 2026-10-01 on 26.928, headless instance on 9337: composer at
    about 6s, picker at 7s). The conversation the window held is unchanged in
    the account's history. CDP only, so it works where the menu bar does not,
    and the target id and the socket survive the navigation -- the caller
    keeps using the same ws. The owner's windows are never passed here: a
    navigation takes the thread the owner is reading off their screen.
    """
    ws.cmd("Page.navigate", {"url": MAIN_URL})
    for _ in range(wait_s * 2):
        time.sleep(0.5)
        try:
            st = read_state(ws)
        except (OSError, ValueError):
            continue
        if (window_live(st) and not st.get("user_turns")
                and not st.get("assistant_turns")):
            return True
    return False


def open_window(port=PORT, wait_s=25):
    """Open one more chat window through File > New Window. (target, reason).

    Target.createTarget opens a window with no preload, so the app's own menu
    item is the only route. The new window boots by acknowledging the workspace
    policy; when that call fails it comes up blank, so this waits for a
    composer, presses retry once, and closes the window rather than leaving a
    dead one behind.
    """
    if not port_alive(port):
        return None, f"no app on CDP port {port}"
    pid = instance_pid(port)
    if not pid:
        return None, f"no ChatGPT process is listening on port {port}"
    before = {t["id"] for t in chat_targets(port)}
    clicked = menu_click(pid, 3, [NEW_WINDOW_ITEM, NEW_WINDOW_ITEM_EN])
    if clicked in ("", "NONE"):
        return None, ("File menu has no New Window item (Accessibility "
                      "permission missing, or the app refused another window)")
    target = None
    for _ in range(wait_s * 2):
        time.sleep(0.5)
        fresh = [t for t in chat_targets(port) if t["id"] not in before]
        if fresh:
            target = fresh[0]
            break
    if not target:
        return None, "the menu item was clicked but no new window appeared"
    ws = connect(target)
    for _ in range(wait_s):
        if read_state(ws).get("composer"):
            return target, "ok"
        time.sleep(1)
    if dismiss_policy(ws):
        return target, "ok (workspace policy retried)"
    close_target(target["id"], port)
    return None, ("the new window stayed blank (workspace policy "
                  "acknowledgment failed); it was closed again")


def conversation_id(ws):
    """The id of the conversation this window has open, or None.

    None for a clean chat, for a temporary chat, and for a first turn the
    server has not saved yet: none of them has a sidebar row to point at.
    """
    key = ws.evaluate(r"""(() => {
      const c = document.querySelector('[%s] [aria-current="page"]');
      const row = c && c.closest('[%s]');
      return row ? row.getAttribute('%s') : null; })()"""
                      % (CONVERSATION_ROW, CONVERSATION_ROW, CONVERSATION_ROW))
    if isinstance(key, str) and key.startswith(CONVERSATION_PREFIX):
        return key[len(CONVERSATION_PREFIX):]
    # The URL keeps the route the window was opened on, so it goes stale once
    # the owner clicks elsewhere in that window; the sidebar is asked first.
    href = ws.evaluate("location.href")
    if isinstance(href, str) and href.startswith(CONVERSATION_URL):
        return href[len(CONVERSATION_URL):].split("&")[0] or None
    return None


def saved_conversation_id(ws, wait_s=10):
    """conversation_id(), given a first turn a few seconds to be saved.

    A reply can settle before the server has saved a first turn, and until
    then the window has no id to give; every run records one (stderr, --meta)
    and --show carries it to the viewer, so it is asked for more than once.
    """
    for _ in range(max(int(wait_s * 2), 1)):
        conv = conversation_id(ws)
        if conv:
            return conv
        time.sleep(0.5)
    return None


def open_conversation(ws, conv, wait_s=20, refresh=False):
    """Open conversation `conv` in this window. True once its turns render.

    A navigation, not a sidebar click: clicking a row from inside another
    conversation moved the highlight and left the old turns on the page, and
    a reloaded viewer drew rows with no id to click (both measured 2026-10-03).
    Takes about 10s. False when the account does not hold `conv`.
    """
    if not refresh and conversation_id(ws) == conv and read_state(ws).get("user_turns"):
        return True
    # Reads refresh even a matching route, which can still hold stale turns.
    # The marker must disappear before turns count as loaded, so an early
    # poll after Page.navigate cannot accept the previous document's DOM.
    ws.evaluate("globalThis.__chatgptAppPreviousDocument = true")
    ws.cmd("Page.navigate", {"url": CONVERSATION_URL + conv})
    failed = r"""new RegExp(%s).test(document.body.innerText)""" % json.dumps(
        CONVERSATION_FAILED)
    for _ in range(wait_s * 2):
        time.sleep(0.5)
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


def instance_headless(port):
    pid = instance_pid(port)
    if not pid:
        return False
    cmd = subprocess.run(["ps", "-p", str(pid), "-o", "command="],
                         capture_output=True, text=True).stdout
    return "--headless" in cmd


def raise_window(port, target_id):
    """Put one window in front and leave it there. Only show() calls this.

    Making the process frontmost is not enough under AeroSpace: ChatGPT's
    windows sit in their own room, and the raise lands there while the owner
    stays where they are (measured 2026-10-03, viewer on workspace 4, owner on
    1). So the app's window is focused through AeroSpace too, which moves the
    owner to that room.
    """
    activate_target(target_id, port)
    pid = instance_pid(port)
    if not pid:
        return
    subprocess.run(
        ["osascript", "-e",
         'tell application "System Events" to set frontmost of (first '
         f'process whose unix id is {pid}) to true'],
        capture_output=True, text=True)
    ids = aerospace_windows(pid)
    if ids:
        subprocess.run(["aerospace", "focus", "--window-id", ids[0]],
                       capture_output=True)


def aerospace_windows(pid):
    """AeroSpace's window ids for process `pid`, or None without AeroSpace."""
    if not pid or not shutil.which("aerospace"):
        return None
    rows = subprocess.run(
        ["aerospace", "list-windows", "--all", "--format",
         "%{window-id} %{app-pid}"],
        capture_output=True, text=True).stdout.split("\n")
    return [r.split()[0] for r in rows
            if len(r.split()) == 2 and r.split()[1] == str(pid)]


def screen_window_count(port):
    """How many windows a raise of this instance could land on.

    AeroSpace's count when it runs; otherwise every chat page target, which
    over-counts a closed window's leftover page and so errs toward refusing.
    """
    ids = aerospace_windows(instance_pid(port))
    return len(ids) if ids is not None else len(chat_targets(port))


def find_window(window):
    """(port, target) for the window whose id starts with `window`, any instance."""
    for scan in [PORT] + list(MANAGED_PORTS) + [VIEWER_PORT]:
        if not port_alive(scan):
            continue
        for target in chat_targets(scan):
            if target["id"].lower().startswith(window.lower()):
                return scan, target
    return None, None


def show(port=PORT, window=None, conv=None):
    """Put a conversation on the owner's screen. (result dict, error or None).

    A window's conversation is opened by its id in the viewer (VIEWER_PORT,
    started here when it is down) and the viewer is raised, whichever
    instance the window is on. Raising the window itself is only the fallback
    for a window with no id (a temporary chat, or a first turn not saved yet)
    on an instance with a screen: raise_window reaches the process and then
    its first AeroSpace window, and every window of the app is titled
    "ChatGPT", so on an instance with two windows the owner was once shown
    the other one, a clean chat (2026-10-06, port 9334). The viewer has one
    window. With `conv` the viewer opens it directly.

    A window with no id on an instance with several windows is refused rather
    than raised; show.next_move then says how to reopen it by id.

    Unlike menu_click, the previous frontmost app is NOT put back: taking the
    screen is what the owner asked for.
    """
    show.next_move = None
    if not conv:
        if window:
            scan, target = find_window(window)
            if not target:
                return None, f"no chat window whose id starts with {window!r}"
        else:
            scan = port
            target = port_alive(scan) and main_target(scan)
            if not target:
                return None, (f"no chat window on port {scan}: name the window "
                              f"(--window ID, from `ask.py windows --port N`) "
                              f"or the conversation id")
        lock = WindowLock(scan, target["id"])
        if not lock.acquire():
            show.next_move = ("retry after the window's current run finishes, "
                              "or use `ask.py show CONVERSATION_ID` with your run's id")
            return None, f"window {target['id'][:8]} is busy with another run"
        try:
            conv = conversation_id(connect(target))
            if not conv and not instance_headless(scan):
                # A raise lands on the process's first window, so with more than
                # one it may be another conversation than this one: refused.
                count = screen_window_count(scan)
                if count != 1:
                    show.next_move = (
                        "rerun `ask.py show --window ID` once the first turn is "
                        "saved, or `ask.py show CONVERSATION_ID` with the id from "
                        "the run's `chatgpt-app: conversation` line; either opens "
                        "it by id in the viewer")
                    return None, (f"window {target['id'][:8]} has no saved "
                                  f"conversation open yet, and its instance on "
                                  f"port {scan} has {count} windows, so a raise "
                                  f"could show the owner another one")
                raise_window(scan, target["id"])
                return {"shown": "window", "port": scan,
                        "target_id": target["id"]}, None
            if not conv:
                show.next_move = ("use `ask.py show CONVERSATION_ID` with the id "
                                  "from the run's conversation line once saved")
                return None, (f"window {target['id'][:8]} is headless and has no "
                              f"saved conversation open (a clean chat, a temporary "
                              f"chat, or a first turn not saved yet), so there is "
                              f"nothing the viewer can open")
        finally:
            lock.release()
    if not port_alive(VIEWER_PORT):
        ok, msg = launch(VIEWER_PORT, profile=managed_profile(VIEWER_PORT))
        if not ok:
            return None, f"the viewer could not start: {msg}"
    viewer = main_target(VIEWER_PORT)
    if not viewer:
        return None, f"the viewer on port {VIEWER_PORT} has no chat window"
    lock = WindowLock(VIEWER_PORT, viewer["id"])
    if not lock.acquire():
        show.next_move = ("retry `ask.py show CONVERSATION_ID` after the "
                          "viewer's current operation finishes")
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


show.next_move = None


def conversation_turns(ws):
    """Every turn of the open conversation as [{"user": ..., "assistant": ...}].

    The assistant side drops the step labels the way last_assistant_text
    does, so a finished turn reads as its answer alone.
    """
    raw = ws.evaluate(r"""(() => JSON.stringify(
      [...document.querySelectorAll('%s')].map(t => ({
        user: ((t.querySelector('%s') || {}).innerText || '').trim(),
        assistant: [...t.querySelectorAll('%s')]
          .filter(b => b.getAttribute('data-markdown-text-tone') !== '%s')
          .map(b => b.innerText.trim()).filter(Boolean).join('\n\n'),
      }))))()""" % (TURN, USER_TURN, ASSISTANT_BLOCK, PROGRESS_TONE))
    try:
        return json.loads(raw) if isinstance(raw, str) else []
    except ValueError:
        return []


def read_conversation(window=None, conv=None, whole=False):
    """Read only the named conversation, restoring the viewer afterwards."""
    if not conv:
        return None, None, ("read requires a conversation id; use `ask.py read "
                            "CONVERSATION_ID` with the id your run showed")
    if window:
        scan, target = find_window(window)
        if not target:
            return None, None, f"no chat window whose id starts with {window!r}"
    else:
        scan = VIEWER_PORT
        if not port_alive(scan) and conv:
            ok, msg = launch(scan, profile=managed_profile(scan))
            if not ok:
                return None, None, f"the viewer could not start: {msg}"
        target = port_alive(scan) and main_target(scan)
        if not target:
            return None, None, (f"the viewer (port {VIEWER_PORT}) is not up: "
                                f"`ask.py show` it first, pass a conversation "
                                f"id, or name a window with --window")
    lock = WindowLock(scan, target["id"])
    if not lock.acquire():
        return None, None, "the read window is busy with another operation; retry later"
    try:
        return _read_conversation_locked(connect(target), scan, target, conv, whole)
    finally:
        lock.release()


def _read_conversation_locked(ws, scan, target, conv, whole):
    back = None
    current = conversation_id(ws)
    if scan != VIEWER_PORT:
        if current != conv:
            return None, None, ("a conversation id is opened in the viewer only; "
                                "drop --window to read it there")
    else:
        # The owner may be reading the viewer: whatever it showed is put back
        # once the text is taken, and a reply still being written there is
        # not navigated away from at all.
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
        return _read_open(ws, scan, target, whole, conv)
    finally:
        if back is not None:
            _restore_view(ws, back)


def _restore_view(ws, conv):
    # A reload of the visible viewer once came back blank and a second one
    # recovered it (measured 2026-10-03), hence the second try.
    for _ in range(2):
        if open_conversation(ws, conv) if conv else reset_chat(ws):
            return


def _read_open(ws, scan, target, whole, conv):
    state = read_state(ws)
    state["conversation_id"] = conversation_id(ws)
    state["port"], state["target_id"] = scan, target["id"]
    if state["conversation_id"] != conv:
        return None, None, "the read window changed conversation; retry by conversation id"
    if not whole:
        text = last_assistant_text(ws).strip()
    else:
        # Delimiters a heading inside a prompt or a reply cannot be mistaken for.
        parts = []
        for n, turn in enumerate(conversation_turns(ws), 1):
            if turn.get("user"):
                parts.append(f"===== turn {n}: user =====\n" + turn["user"])
            if turn.get("assistant"):
                parts.append(f"===== turn {n}: assistant =====\n" + turn["assistant"])
        text = "\n\n".join(parts)
    if conversation_id(ws) != conv:
        return None, None, "the read window changed conversation; retry by conversation id"
    return text, state, None


def wait_signed_in(ws, tries=40):
    """Exit 3 if the window shows a login prompt instead of a composer."""
    for _ in range(tries):
        st = read_state(ws)
        if st.get("composer"):
            return st
        if st.get("login"):
            print("NOT_SIGNED_IN: sign in to ChatGPT once in the app window, "
                  "then retry.", file=sys.stderr)
            sys.exit(3)
        time.sleep(1)
    print("ERROR: ChatGPT composer not found (not signed in, or the UI "
          "changed; re-probe the selectors in ask.py).", file=sys.stderr)
    sys.exit(1)


def ensure_temporary(ws, port=PORT, target=None):
    """Turn temporary chat on for one window. DOM first, menu second.

    26.911 puts a button labelled 一時チャット / Temporary chat in the composer
    bar, and clicking it over CDP needs no Accessibility permission, steals no
    focus and works in a headless instance, which has no menu bar at all.
    26.908 had no such control, so the File menu route stays as the fallback:
    System Events acts on the app's frontmost window, so the claimed window is
    raised first and the click is addressed to the pid holding this port rather
    than to the name "ChatGPT", which a second instance answers to as well.
    Verified by the DOM indicator (the "turn off temporary chat" button),
    never by the click.
    """
    if read_state(ws).get("temporary"):
        return True
    clicked = ws.evaluate(r"""(() => {
      const b = [...document.querySelectorAll('button')]
        .find(e => new RegExp(%s).test(e.getAttribute('aria-label') || ''));
      if (!b) return false; b.click(); return true; })()""" % json.dumps(TEMP_BUTTON_LABEL))
    if clicked:
        for _ in range(10):
            time.sleep(0.5)
            if read_state(ws).get("temporary"):
                return True
    pid = instance_pid(port)
    if not pid:
        return False
    if target:
        activate_target(target["id"], port)
        time.sleep(0.6)
    menu_click(pid, 3, ["一時チャット", "emporary chat"])
    for _ in range(10):
        time.sleep(0.5)
        if read_state(ws).get("temporary"):
            return True
    return False


def insert_prompt(ws, prompt):
    ws.evaluate(r"""(() => {
      const e = document.querySelector('%s'); if (!e) return false;
      e.focus();
      const s = window.getSelection(), r = document.createRange();
      r.selectNodeContents(e); s.removeAllRanges(); s.addRange(r);
      return true;
    })()""" % COMPOSER)
    ws.insert_text(prompt)
    time.sleep(0.4)
    length = ws.evaluate(
        "(document.querySelector('%s')||{innerText:''}).innerText.length"
        % COMPOSER)
    return isinstance(length, int) and length > 0


def click_send(ws):
    clicked = ws.evaluate(r"""(() => {
      const e = document.querySelector('%s'); if (!e) return false;
      const form = e.closest('form') || document;
      const b = [...form.querySelectorAll('button')]
        .find(b => /%s/.test(b.getAttribute('aria-label') || ''));
      if (!b || b.disabled) return false;
      b.click(); return true;
    })()""" % (COMPOSER, SEND_LABEL))
    if not clicked:
        ws.evaluate("(document.querySelector('%s')||{focus(){}}).focus()" % COMPOSER)
        ws.key("Enter", "Enter", 13)
    return bool(clicked)


def last_assistant_text(ws):
    """The last turn's reply: its assistant blocks minus the step labels.

    A finished turn holds the answer block alone. One still generating also
    holds commentary and step labels; the commentary is the best partial text
    a timeout can print, and a step label ("検証を仕上げた") never is.
    """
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


def ensure_effort(ws, level=DEFAULT_EFFORT):
    """Move the effort slider to `level`. True once the composer reports it.

    DOM only, like the rest: the picker opens in the claimed window, the
    slider takes arrow keys, and the menu closes again. Never past 極高.
    """
    if read_state(ws).get("effort") == level:
        return True
    if level not in EFFORT_STEPS or not _open_picker(ws):
        return False
    done = False
    for _ in range(8):
        time.sleep(0.4)
        now = ws.evaluate(r"""(() => {
          const s = document.querySelector('%s'); if (!s) return null;
          s.focus(); return +s.getAttribute('aria-valuenow'); })()""" % EFFORT_SLIDER)
        if not isinstance(now, int):
            continue
        want = EFFORT_STEPS.index(level)
        if now == want and read_state(ws).get("effort") == level:
            done = True
            break
        if now < want:
            ws.key("ArrowRight", "ArrowRight", 39)
        elif now > want:
            ws.key("ArrowLeft", "ArrowLeft", 37)
    ws.key("Escape", "Escape", 27)
    time.sleep(0.3)
    return done and read_state(ws).get("effort") == level


def read_model(ws):
    """The model the picker has checked, or None. Opens the menu and closes it.

    Only the claimed window is touched, and only through the DOM, so this
    takes no focus and works headless.
    """
    _open_picker(ws)
    name = None
    for _ in range(6):
        time.sleep(0.25)
        name = ws.evaluate(r"""(() => {
          const i = document.querySelector('%s');
          return i ? i.innerText.split('\n')[0].trim() : null; })()""" % MODEL_ITEM)
        if name:
            break
    ws.key("Escape", "Escape", 27)
    return name if isinstance(name, str) and name else None


def new_reply(st, base_assistant, base_turn=None):
    """True once this send's assistant turn is on the page.

    Counting turns is not enough: a long conversation keeps only its last
    four turns in the DOM, so the count stays at four however many are sent
    (measured 2026-10-03, viewer, fifth turn generating while the count read
    4). A last turn whose key was not the last one before the send, and that
    holds an assistant block, is the new reply whatever the count says.
    """
    if st.get("assistant_turns", 0) >= base_assistant + 1:
        return True
    return bool(base_turn and st.get("last_turn")
                and st.get("last_turn") != base_turn and st.get("last_answered"))


def poll_reply(ws, base_assistant, timeout, base_turn=None):
    """Wait for the reply after `base_assistant` turns, settle when finished.

    Settled means: a new assistant turn exists, nothing is generating (no stop
    button), nothing is animated, and the text has been identical on three
    consecutive reads. A reasoning model can sit for minutes with the stop
    button visible and no text; that is patience, not a stall.
    """
    last = ""
    stable = 0
    deadline = time.time() + timeout
    while time.time() < deadline:
        st = read_state(ws)
        text = ""
        if new_reply(st, base_assistant, base_turn):
            text = last_assistant_text(ws)
        finished = not st.get("generating") and not st.get("streaming")
        if text and text == last:
            stable += 1
            if finished and stable >= 3:
                return text.strip(), True
        else:
            stable = 0
        last = text
        time.sleep(2)
    # Only text from a turn this send produced. `last` is empty whenever no
    # new assistant turn ever appeared, and the old fallback then read the
    # open conversation's existing last message and returned it as the reply --
    # so a send that drew no answer came back as somebody else's, with
    # `settled` false and nothing downstream reading that flag. No new turn is
    # no reply: a hole stays a hole.
    st = read_state(ws)
    if new_reply(st, base_assistant, base_turn):
        return (last or last_assistant_text(ws)).strip(), False
    return "", False


def main(argv=None):
    main.next_move = None
    args = list(sys.argv[1:] if argv is None else argv)
    new = True
    temporary = show_after = whole = cont = False
    timeout = DEFAULT_TIMEOUT
    effort = DEFAULT_EFFORT
    wait = DEFAULT_WAIT
    meta_path = None
    window = profile = None
    headless = False
    max_instances = DEFAULT_MAX_INSTANCES
    port = PORT
    pinned = False
    # Flags are read wherever they appear, so `up --port 9335` and
    # `--port 9335 up` mean the same thing; what is left is the subcommand or
    # the prompt.
    rest = []
    while args:
        flag = args.pop(0)
        if not flag.startswith("--"):
            rest.append(flag)
            continue
        if flag == "--new":
            new = True
        elif flag == "--continue":
            cont = True
            new = False
        elif flag == "--temporary":
            temporary = True
        elif flag == "--show":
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
    if show_after and temporary:
        # --show opens the answered conversation by id in the viewer, and a
        # temporary chat has no id, so this pair could only ever fail late.
        print("--show cannot carry a --temporary chat to the screen: it is "
              "shown by its conversation id, and a temporary chat has none",
              file=sys.stderr)
        return 2
    if args and args[0] == "reap":
        return reap()
    if args and args[0] == "show":
        out, err = show(port, window, args[1] if len(args) > 1 else None)
        if err:
            print(f"ERROR: {err}", file=sys.stderr)
            main.next_move = getattr(show, "next_move", None)
            return 1
        print(json.dumps(out, ensure_ascii=False))
        return 0
    if args and args[0] == "read":
        text, state, err = read_conversation(
            window, args[1] if len(args) > 1 else None, whole)
        if err:
            print(f"ERROR: {err}", file=sys.stderr)
            main.next_move = ("use `ask.py read CONVERSATION_ID` with the id your "
                              "run showed; retry after any active viewer operation finishes")
            return 1
        if meta_path:
            with open(meta_path, "w", encoding="utf-8") as handle:
                json.dump({k: state.get(k) for k in (
                    "conversation_id", "port", "target_id", "user_turns",
                    "assistant_turns", "generating")}, handle, ensure_ascii=False)
        print(text)
        if state.get("generating") or state.get("streaming"):
            print("chatgpt-app: the reply is still being written; this is "
                  "what had arrived.", file=sys.stderr)
            return 5
        return 0
    if args and args[0] == "up":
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
            # A dead port is not an outage: claim() spreads a prompt over any
            # live instance, so a caller who reads this one port and stops has
            # been misled by us. Name the instances that ARE up.
            elsewhere = [q for q in ([PORT] + list(MANAGED_PORTS))
                         if q != port and port_alive(q)]
            if not elsewhere and not pinned and app_running():
                out["reason"] = (
                    f"{target} - but ChatGPT IS open, just without a debug "
                    f"port. That is not an outage: a prompt with no --port "
                    f"starts a headless instance on its own (so does `ask.py "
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
                print(f"ERROR: the app on port {scan} was not started by this "
                      "script; quit it yourself (Cmd+Q)", file=sys.stderr)
                return 1
            pid = instance_pid(scan)
            if pid:
                subprocess.run(["kill", "-TERM", str(pid)], check=False)
                stopped.append(scan)
        print(json.dumps({"stopped": stopped}))
        return 0
    if args and args[0] == "new-window":
        target, reason = open_window(port)
        if not target:
            print(f"ERROR: {reason}", file=sys.stderr)
            return 1
        print(target["id"])
        return 0
    if args and args[0] == "close-window":
        if len(args) < 2:
            print("usage: ask.py close-window ID", file=sys.stderr)
            return 2
        matches = [t for t in chat_targets(port)
                   if t["id"].lower().startswith(args[1].lower())]
        if not matches:
            print(f"ERROR: no chat window whose id starts with {args[1]!r}",
                  file=sys.stderr)
            return 1
        if close_target(matches[0]["id"], port):
            print(matches[0]["id"])
            return 0
        print(f"ERROR: the app refused to close {matches[0]['id'][:8]}",
              file=sys.stderr)
        return 1
    if not args:
        print('usage: ask.py up | status | windows | instances | '
              'new-window | close-window ID | show [--window ID] [CONV] | '
              'read [--all] [--window ID] CONV | '
              'down | [--continue --window ID] [--temporary] [--show] '
              '[--window ID] [--port N] [--timeout N] [--wait N] '
              '[--effort none|medium|high|max|keep] '
              '[--max-instances N] [--no-grow] [--meta PATH] "prompt"',
              file=sys.stderr)
        return 2
    prompt = args[0]
    if cont and not window:
        print("--continue needs --window ID: a continuation names the "
              "conversation it joins", file=sys.stderr)
        return 2
    if window and not pinned:
        # The window id says which instance it is on; the caller need not.
        found, _target = find_window(window)
        if found:
            port = found
    if port == VIEWER_PORT and not cont:
        print(f"port {VIEWER_PORT} is the viewer, not a worker: a new chat "
              f"never runs there. Continue the conversation it shows with "
              f"--continue --window ID", file=sys.stderr)
        return 2

    # --new is answered at the claim, not by a click: see claim()'s
    # docstring for what was measured on the sidebar button.
    for attempt in (1, 2):
        ws, target, lock = claim(port, window, wait, max_instances, pinned,
                                 fresh=new)
        if not ws:
            print(f"ERROR: {target}", file=sys.stderr)
            return 6 if "busy" in str(target) else 1
        try:
            rc = run_prompt(ws, target, prompt, port=port, new=new,
                            temporary=temporary, timeout=timeout,
                            meta_path=meta_path, effort=effort,
                            want_id=show_after)
        finally:
            lock.release()
            mark_used(target.get("port", port))
            if target.get("port", port) in MANAGED_PORTS:
                start_reaper()
        if rc != RETRY_FRESH:
            break
        stuck = target.get("port", port)
        # Only a managed instance the caller did not name is replaced: the
        # owner's app is never quit, and a named place stays the caller's.
        if attempt == 1 and stuck in MANAGED_PORTS and not (pinned or window):
            print(f"chatgpt-app: port {stuck} hit the attestation challenge "
                  f"(the prompt never reached a model); replacing that "
                  f"instance and sending once more", file=sys.stderr)
            retire(stuck)
            continue
        print(f"ERROR: port {stuck} hit the app's attestation challenge and "
              f"the prompt never reached a model"
              + ("; a fresh instance hit it too" if attempt == 2 else ""),
              file=sys.stderr)
        return 1
    if show_after and rc in (0, 5):
        # Never rediscover a conversation through a reusable window.
        conv = target.get("conversation_id")
        if conv:
            try:
                out, err = show(conv=conv)
            except OSError as exc:
                out, err = None, str(exc)
            next_show = (getattr(show, "next_move", None)
                         or f"retry `ask.py show {conv}`")
        else:
            out, err = None, "the reply has no saved conversation id yet"
            if target.get("conversation_error"):
                err += f": {target['conversation_error']}"
            next_show = ("use `ask.py show CONVERSATION_ID` with this "
                         "conversation's id once it is saved")
        if err:
            print(f"ERROR: could not show: {err}", file=sys.stderr)
            main.next_move = (next_show if rc == 0 else
                              f"{NEXT_MOVE[rc]}; to show it, {next_show}")
        else:
            print(f"chatgpt-app: shown {json.dumps(out)}", file=sys.stderr)
    # The reply is delivered, and the conversation is saved on the account,
    # so the instance has nothing left to hold: `show ID` and `read ID` open
    # it from the viewer. A named place stays up because its caller means to
    # come back to it; a timed-out reply may still be arriving there.
    done_port = target.get("port", port)
    if (rc == 0 and (not show_after or target.get("conversation_id"))
            and done_port in MANAGED_PORTS and not (pinned or window)
            and quit_if_free(done_port)):
        print(f"chatgpt-app: reply delivered; quit the instance on port "
              f"{done_port}", file=sys.stderr)
    return rc


def run_prompt(ws, target, prompt, port=PORT, new=False, temporary=False,
               timeout=DEFAULT_TIMEOUT, meta_path=None, effort=DEFAULT_EFFORT,
               want_id=False):
    """Send one prompt in an already claimed window and print the reply.

    `want_id` (--show) or a --meta path makes a settled run wait for its
    first turn to be saved; every other run takes the id only if it is there.
    """
    if read_state(ws).get("policy"):
        dismiss_policy(ws)
    wait_signed_in(ws)
    # The claim made the window clean; this only refuses to send if
    # something put a conversation back into it since.
    st = read_state(ws)
    if new and (st.get("user_turns") or st.get("assistant_turns")):
        print("ERROR: the claimed window carries a conversation, and sending "
              "here would put this prompt into it.", file=sys.stderr)
        return 1
    in_temporary = False
    if temporary:
        in_temporary = ensure_temporary(ws, target.get("port", port), target)
        if not in_temporary:
            print("ERROR: could not enter a temporary chat (no toggle in the "
                  "composer bar, and the File menu route needs the "
                  "Accessibility permission).", file=sys.stderr)
            return 4
    # Set per run, not trusted from the last one: the slider is the owner's
    # too, and they may have moved it since.
    # Enforced, not attempted: a run at an effort nobody asked for is a
    # different measurement, and nothing has been sent yet, so failing here
    # costs nothing. --effort keep is how a caller opts out.
    if effort != "keep" and not (ensure_effort(ws, effort)
                                 or ensure_effort(ws, effort)):
        print(f"ERROR: could not set effort to {effort} (the window is at "
              f"{read_state(ws).get('effort')}); nothing was sent. "
              f"--effort keep runs at whatever the picker holds.",
              file=sys.stderr)
        return 7
    model = read_model(ws) if meta_path else None
    before = read_state(ws)
    base_user = before.get("user_turns", 0)
    base_assistant = before.get("assistant_turns", 0)
    base_turn = before.get("last_turn")

    def send_registered():
        st = read_state(ws)
        return (st.get("user_turns", 0) >= base_user + 1
                or (base_turn and st.get("last_turn") not in (None, base_turn))
                or st.get("assistant_turns", 0) >= base_assistant + 1
                or st.get("generating"))

    if not insert_prompt(ws, prompt):
        print("ERROR: prompt did not land in the composer.", file=sys.stderr)
        return 1
    click_send(ws)
    time.sleep(2)
    if not send_registered():
        insert_prompt(ws, prompt)
        click_send(ws)
        time.sleep(2)
        if not send_registered():
            print("ERROR: send did not register (no new user turn).",
                  file=sys.stderr)
            return 1

    text, settled = poll_reply(ws, base_assistant, timeout, base_turn)
    if ATTESTATION_TEXT in text:
        return RETRY_FRESH
    after = read_state(ws)
    # What `ask.py show ID` and `read ID` take; None for a temporary chat.
    # Printed on every run, because the window it came from may be quit,
    # reset or taken over by the owner before anyone asks for it again.
    # The wait is for a caller that uses the id now (--show, --meta); a
    # timed-out reply prints its TIMEOUT line without one.
    if in_temporary or before.get("temporary"):
        conv = None
    elif settled and (want_id or meta_path):
        try:
            conv = saved_conversation_id(ws)
        except OSError as exc:
            if not want_id:
                raise
            # The reply has already settled: an id lookup failure must not
            # discard it. --show reports this as a show failure with NEXT.
            conv = None
            target["conversation_error"] = str(exc)
    else:
        conv = conversation_id(ws)
    target["conversation_id"] = conv
    if conv:
        print(f"chatgpt-app: conversation {conv}", file=sys.stderr)
    if meta_path:
        with open(meta_path, "w", encoding="utf-8") as handle:
            json.dump({
                # The picker's checked radio, read before the send. "最新"
                # (latest) is the app's own auto choice, not a pinned model.
                "model": model,
                "effort": after.get("effort") or before.get("effort"),
                # Verified before the send, not after: the app drops the
                # "turn off temporary chat" control the moment a turn exists,
                # so reading it afterwards records every temporary run as a
                # normal one (measured 2026-09-20).
                "temporary": bool(in_temporary or before.get("temporary")),
                "settled": settled,
                # Which instance answered, not which one was asked for:
                # a claim may land on a managed instance nobody named.
                "port": target.get("port", port),
                "target_id": target.get("id"),
                "conversation_id": conv,
            }, handle, ensure_ascii=False)
    print(text)
    if not settled:
        # The reply goes on arriving on the server, so the id is how the
        # caller gets the rest without sending the prompt a second time.
        print(f"TIMEOUT after {timeout}s; printed what had arrived."
              + (f" conversation {conv}" if conv else ""), file=sys.stderr)
        return 5
    return 0


# What the caller does about each failure, printed as the last stderr line so
# an agent learns it at the moment it needs it instead of from SKILL.md.
NEXT_MOVE = {
    1: "nothing to fix by choosing another port or window; report the ERROR "
       "line above to the owner",
    2: "the command line was wrong; the line above says what to change",
    3: "ask the owner to sign in once in the ChatGPT app, then rerun",
    4: "rerun without --temporary only if the chat may stay in the "
       "account's history",
    5: "the partial reply is on stdout and the rest is still arriving; "
       "`ask.py read CONVERSATION_ID` with the id on the TIMEOUT line reads "
       "it later without sending again. Rerun with a longer --timeout only "
       "when no id was printed",
    6: "every window stayed busy; rerun later",
    7: "rerun once; if it repeats, --effort keep sends at whatever effort "
       "the picker holds",
}


def run():
    """main() plus the next-move line; wait_signed_in exits from deep inside."""
    try:
        rc = main()
    except (CDPError, TimeoutError, ConnectionError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        main.next_move = ("retry later; the CDP endpoint did not answer reliably; "
                          "do not resend a prompt that already registered")
        rc = 1
    except SystemExit as stop:
        rc = stop.code if isinstance(stop.code, int) else 1
    if getattr(main, "next_move", None):
        print(f"NEXT: {main.next_move}", file=sys.stderr)
    elif rc in NEXT_MOVE:
        print(f"NEXT: {NEXT_MOVE[rc]}", file=sys.stderr)
    return rc


if __name__ == "__main__":
    sys.exit(run())
