#!/usr/bin/env python3
"""Send a prompt to the ChatGPT desktop app and print the reply.

Usage:
    python3 ask.py up                        # launch the app with a debug port
    python3 ask.py status                    # JSON: port, window, sign-in, model
    python3 ask.py "prompt"                  # ask in the current conversation
    python3 ask.py --new "prompt"            # start a new chat first
    python3 ask.py --temporary "prompt"      # in a temporary chat (not kept in history)
    python3 ask.py --timeout 600 "prompt"    # seconds to wait for the reply (default 300)
    python3 ask.py --meta PATH "prompt"      # also write {model, temporary, ...} to PATH

Drives the signed-in ChatGPT.app over the Chrome DevTools Protocol (cdp.py).
Inference runs on the owner's ChatGPT account: no API cost, but every prompt
is a real conversation on that account. One app, one conversation at a time:
callers that run in parallel must serialise themselves.

Exit codes: 0 reply printed | 1 app or window not reachable | 2 usage |
3 not signed in | 4 temporary chat could not be entered | 5 timed out (partial
text, if any, is still printed).
"""
import json
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cdp import PORT, WS, main_target, port_alive  # noqa: E402

APP = "/Applications/ChatGPT.app"
DEFAULT_TIMEOUT = 300

# Measured on ChatGPT.app 26.908 (2026-09-15). The app's DOM is not
# chatgpt.com's: there is no #prompt-textarea and no data-testid on the
# composer, so every hook here is an aria-label or a data-* attribute the
# markdown renderer sets. Re-probe these first when a run misbehaves.
COMPOSER = '.ProseMirror[role="textbox"]'
SEND_LABEL = r"^(送信|Send)$"                 # appears only once text is typed
STOP_LABEL = r"停止|Stop"                      # visible while generating
NEW_CHAT_TEXT = r"^(新しいチャット|New chat)$"   # sidebar link text
USER_TURN = '[data-markdown-text-tone="user-message"]'
ASSISTANT_TURN = '[data-markdown-text-style="assistant-message"]'
STREAMING = "[data-markdown-animated]"       # set on a turn while it streams
TEMP_ON_LABEL = r"一時チャットをオフ|Turn off temporary"
TEMP_MENU_ITEM = r"一時チャット|[Tt]emporary chat"
MODEL_BUTTON_LABEL = r"モデルを選択|Select model|model"
LOGIN_TEXT = r"^(log ?in|sign ?up|ログイン|登録)$"


def _js_state():
    return r"""(() => {
      const q = s => document.querySelectorAll(s).length;
      const byLabel = re => [...document.querySelectorAll('button')]
        .find(b => new RegExp(re).test(b.getAttribute('aria-label') || ''));
      const login = [...document.querySelectorAll('a,button')].some(e =>
        e.offsetParent !== null && /%s/i.test((e.textContent || '').trim()));
      const model = byLabel(%s);
      return JSON.stringify({
        composer: !!document.querySelector('%s'),
        login,
        temporary: !!byLabel(%s),
        model: model ? model.innerText.trim() : null,
        user_turns: q('%s'),
        assistant_turns: q('%s'),
        generating: !!byLabel(%s),
        streaming: q('%s'),
      });
    })()""" % (LOGIN_TEXT, json.dumps(MODEL_BUTTON_LABEL), COMPOSER,
               json.dumps(TEMP_ON_LABEL), USER_TURN, ASSISTANT_TURN,
               json.dumps(STOP_LABEL), STREAMING)


def read_state(ws):
    raw = ws.evaluate(_js_state())
    try:
        return json.loads(raw) if isinstance(raw, str) else {}
    except ValueError:
        return {}


def app_running():
    proc = subprocess.run(["pgrep", "-x", "ChatGPT"], capture_output=True)
    return proc.returncode == 0


def launch_command(port=PORT):
    return ["open", "-a", APP, "--args", f"--remote-debugging-port={port}"]


def launch(port=PORT, wait_s=40):
    """Start the app with a debug port. Refuses to kill a running app."""
    if port_alive(port):
        return True, f"already up on CDP port {port}"
    if app_running():
        return False, ("ChatGPT is running without a debug port. Quit it "
                       "(Cmd+Q) and run `ask.py up` again; this script never "
                       "kills the app for you.")
    subprocess.run(launch_command(port), check=False)
    for _ in range(wait_s):
        time.sleep(1)
        if port_alive(port) and main_target(port):
            return True, f"up on CDP port {port}"
    return False, f"launched but no chat window appeared within {wait_s}s"


def attach():
    """Return (ws, target) for the chat window, or (None, reason)."""
    if not port_alive():
        return None, (f"ChatGPT app is not reachable on CDP port {PORT}. "
                      "Start it explicitly: python3 scripts/ask.py up")
    target = main_target()
    if not target:
        return None, ("app is up but has no chat window (only the mascot / "
                      "side panel). Open a ChatGPT window and retry.")
    ws = WS(target["webSocketDebuggerUrl"])
    ws.cmd("Runtime.enable")
    return ws, target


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


def new_chat(ws):
    ws.evaluate(r"""(() => {
      const b = [...document.querySelectorAll('a,button')]
        .find(e => /%s/.test((e.innerText || '').trim()));
      if (b) b.click();
    })()""" % NEW_CHAT_TEXT)
    time.sleep(1.5)


def ensure_temporary(ws):
    """Turn temporary chat on for the frontmost window via the File menu.

    The app exposes no DOM control for it; the menu item is reached through
    System Events, which needs the Accessibility permission for the terminal
    and acts on the frontmost ChatGPT window. Verified by the DOM indicator
    (the "turn off temporary chat" button), never by the click succeeding.
    """
    if read_state(ws).get("temporary"):
        return True
    script = (
        'tell application "System Events" to tell process "ChatGPT"\n'
        '  set items to name of every menu item of menu 1 of menu bar item 3 of menu bar 1\n'
        '  repeat with i from 1 to count of items\n'
        '    set n to item i of items\n'
        '    if n is not missing value then\n'
        '      if n contains "一時チャット" or n contains "emporary chat" then\n'
        '        click menu item n of menu 1 of menu bar item 3 of menu bar 1\n'
        '        return n\n'
        '      end if\n'
        '    end if\n'
        '  end repeat\n'
        '  return "NONE"\n'
        'end tell'
    )
    subprocess.run(["osascript", "-e", script], capture_output=True, text=True)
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
    txt = ws.evaluate(r"""(() => {
      const n = document.querySelectorAll('%s');
      const l = n[n.length - 1]; return l ? l.innerText : '';
    })()""" % ASSISTANT_TURN)
    return txt if isinstance(txt, str) else ""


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
    return (last or last_assistant_text(ws)).strip(), False


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    new = temporary = False
    timeout = DEFAULT_TIMEOUT
    meta_path = None
    while args and args[0].startswith("--"):
        flag = args.pop(0)
        if flag == "--new":
            new = True
        elif flag == "--temporary":
            temporary = True
        elif flag == "--timeout":
            timeout = int(args.pop(0))
        elif flag == "--meta":
            meta_path = args.pop(0)
        else:
            print(f"unknown flag {flag}", file=sys.stderr)
            return 2
    if args and args[0] == "up":
        ok, msg = launch()
        print(msg, file=sys.stderr if not ok else sys.stdout)
        return 0 if ok else 1
    if args and args[0] == "status":
        ws, target = attach()
        out = {"port": PORT, "alive": port_alive(), "window": bool(ws)}
        if ws:
            out.update(read_state(ws))
        else:
            out["reason"] = target
        print(json.dumps(out, ensure_ascii=False))
        return 0
    if not args:
        print('usage: ask.py up | status | [--new] [--temporary] '
              '[--timeout N] [--meta PATH] "prompt"', file=sys.stderr)
        return 2
    prompt = args[0]

    ws, target = attach()
    if not ws:
        print(f"ERROR: {target}", file=sys.stderr)
        return 1
    wait_signed_in(ws)
    if new:
        new_chat(ws)
    if temporary and not ensure_temporary(ws):
        print("ERROR: could not enter a temporary chat (System Events needs "
              "the Accessibility permission, and the chat window must be "
              "frontmost).", file=sys.stderr)
        return 4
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
                "model": after.get("model") or before.get("model"),
                "temporary": bool(after.get("temporary")),
                "settled": settled,
                "port": PORT,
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
