#!/usr/bin/env python3
"""Send a prompt to the ChatGPT desktop app and print the reply.

Usage:
    python3 ask.py up                        # launch the app with a debug port
    python3 ask.py status                    # JSON: port, window, sign-in, model
    python3 ask.py windows                   # JSON: every chat window, busy or free
    python3 ask.py new-window                # open one more window, print its id
    python3 ask.py close-window ID           # close one window
    python3 ask.py "prompt"                  # ask in the current conversation
    python3 ask.py --new "prompt"            # start a new chat first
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

Exit codes: 0 reply printed | 1 app or window not reachable | 2 usage |
3 not signed in | 4 temporary chat could not be entered | 5 timed out (partial
text, if any, is still printed) | 6 every window was busy within --wait.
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
from cdp import (MAIN_URL, PORT, WS, activate_target, chat_targets,  # noqa: E402
                 close_target, main_target, port_alive)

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

# Measured on ChatGPT.app 26.908 (2026-09-15), re-probed on 26.924 (2026-09-30).
# The app's DOM is not chatgpt.com's: there is no #prompt-textarea and no
# data-testid on the composer, so every hook here is an aria-label or a data-*
# attribute. Re-probe these first when a run misbehaves.
COMPOSER = '.ProseMirror[role="textbox"]'
SEND_LABEL = r"^(送信|Send)$"                 # appears only once text is typed
STOP_LABEL = r"停止|Stop"                      # visible while generating
NEW_CHAT_TEXT = r"^(新しいチャット|New chat)$"   # sidebar link text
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
# on the focused slider move it one stop (measured 26.924, 2026-09-30).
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
      return JSON.stringify({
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
               json.dumps(RETRY_LABEL), COMPOSER,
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

    def acquire(self):
        os.makedirs(LOCK_DIR, exist_ok=True)
        handle = open(self.path, "a+")
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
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

    Several sessions reach this at once, so the port is taken under an flock:
    the loser finds the port alive on its next pass and claims a window there
    instead of starting a second app on the same profile.
    """
    if len(managed_ports()) >= max_instances:
        return None, f"already at --max-instances {max_instances}"
    for port in MANAGED_PORTS:
        if port_alive(port):
            continue
        spawn = WindowLock(port, "spawn")
        if not spawn.acquire():
            continue
        try:
            if port_alive(port):
                continue
            os.makedirs(CACHE_DIR, exist_ok=True)
            ok, msg = launch(port, wait_s=wait_s,
                             profile=managed_profile(port), headless=True)
            if ok:
                return port, f"started a headless instance on port {port}"
            return None, msg
        finally:
            spawn.release()
    return None, "no free managed port"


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
    Only `--window` turns it off, because that caller named the window it
    wants; a pinned `--port` still gets a clean chat, opened on that port.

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
            windows = chat_targets(scan)
            if window:
                windows = [t for t in windows
                           if t["id"].lower().startswith(window.lower())]
                if not windows:
                    return None, (f"no chat window whose id starts with "
                                  f"{window!r}"), None
            claimed = _claim_from(scan, windows, window,
                                  fresh=fresh and not window)
            if claimed:
                return claimed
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
    conversation and is skipped rather than typed into.
    """
    _claim_from.reason = None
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
                                      "carries a conversation, and --new "
                                      "asked for a clean one")
            lock.release()
            continue
        # Which instance answered travels with the target: a claim may
        # land on a managed instance the caller never named.
        target["port"] = port
        return ws, target, lock
    return None

_claim_from.reason = None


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


def new_chat(ws, tries=3):
    """Click New chat, and verify a new chat is what we got.

    The click is text-matched and the button may not be found (`if (b)`), so a
    miss is silent and leaves whatever conversation was open. That is not
    cosmetic: the prompt then joins the owner's own thread, and a run that
    never draws an assistant turn used to be handed that thread's last message
    instead of an answer (measured 2026-09-30, seats `outside` round 35).
    A fresh chat carries no turns, which is the check -- and it is also the
    exit, checked before the first click: --new now claims a window that
    carries no turns (see claim()), so the usual case is already a new chat
    and there is nothing to click.
    """
    st = read_state(ws)
    if not st.get("user_turns") and not st.get("assistant_turns"):
        return True
    for _ in range(tries):
        ws.evaluate(r"""(() => {
          const b = [...document.querySelectorAll('a,button')]
            .find(e => /%s/.test((e.innerText || '').trim()));
          if (b) b.click();
        })()""" % NEW_CHAT_TEXT)
        time.sleep(1.5)
        st = read_state(ws)
        if not st.get("user_turns") and not st.get("assistant_turns"):
            return True
    return False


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


def poll_reply(ws, base_assistant, timeout):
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
        if st.get("assistant_turns", 0) >= base_assistant + 1:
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
    if st.get("assistant_turns", 0) >= base_assistant + 1:
        return (last or last_assistant_text(ws)).strip(), False
    return "", False


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    new = temporary = False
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
        elif flag == "--temporary":
            temporary = True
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
        for scan in [PORT] + list(MANAGED_PORTS):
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
              'new-window | close-window ID | down | [--new] [--temporary] '
              '[--window ID] [--port N] [--timeout N] [--wait N] '
              '[--effort none|medium|high|max|keep] '
              '[--max-instances N] [--no-grow] [--meta PATH] "prompt"',
              file=sys.stderr)
        return 2
    prompt = args[0]

    # --new is answered at the claim, not by a click: see claim()'s
    # docstring for what was measured on the sidebar button.
    ws, target, lock = claim(port, window, wait, max_instances, pinned,
                             fresh=new)
    if not ws:
        print(f"ERROR: {target}", file=sys.stderr)
        return 6 if "busy" in str(target) else 1
    try:
        return run_prompt(ws, target, prompt, port=port, new=new,
                          temporary=temporary, timeout=timeout,
                          meta_path=meta_path, effort=effort)
    finally:
        lock.release()


def run_prompt(ws, target, prompt, port=PORT, new=False, temporary=False,
               timeout=DEFAULT_TIMEOUT, meta_path=None, effort=DEFAULT_EFFORT):
    """Send one prompt in an already claimed window and print the reply."""
    if read_state(ws).get("policy"):
        dismiss_policy(ws)
    wait_signed_in(ws)
    if new and not new_chat(ws):
        print("ERROR: could not start a new chat; the open conversation still "
              "carries turns, and sending here would put this prompt into it.",
              file=sys.stderr)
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
    if effort != "keep" and not ensure_effort(ws, effort):
        print(f"chatgpt-app: could not set effort to {effort}; the run goes "
              f"on at {read_state(ws).get('effort')}, and --meta records "
              f"that.", file=sys.stderr)
    model = read_model(ws) if meta_path else None
    before = read_state(ws)
    base_user = before.get("user_turns", 0)
    base_assistant = before.get("assistant_turns", 0)

    def send_registered():
        st = read_state(ws)
        return (st.get("user_turns", 0) >= base_user + 1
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

    text, settled = poll_reply(ws, base_assistant, timeout)
    after = read_state(ws)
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
            }, handle, ensure_ascii=False)
    print(text)
    if not settled:
        print(f"TIMEOUT after {timeout}s; printed what had arrived.",
              file=sys.stderr)
        return 5
    return 0


if __name__ == "__main__":
    sys.exit(main())
