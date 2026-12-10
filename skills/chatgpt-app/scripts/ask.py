#!/usr/bin/env python3
"""Direct ChatGPT desktop CLI. Agents use agent.py; outcomes.py owns exits."""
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
import cdp  # noqa: E402
from cdp import (CDPError, CONVERSATION_URL, MAIN_URL, PORT, WS,  # noqa: E402
                 activate_target, chat_targets, close_target, main_target,
                 port_alive)
import conversation_files  # noqa: E402
import prompt_form  # noqa: E402
import render_check  # noqa: E402
from outcomes import EXIT_MEANING, format_outcome, help_text

APP = "/Applications/ChatGPT.app"
# One send's whole deadline, and a fetch's polling budget: 20 minutes, run in
# the background (d-ah-20261016-114849; the foreground shell caps a command
# at 10 minutes).
DEFAULT_TIMEOUT = 1200
DEFAULT_WAIT = 900          # seconds to wait for a free window
LOCK_DIR = os.path.join(tempfile.gettempdir(), "chatgpt-app-windows")
# Capacity this script may start for itself when every window is busy. The
# owner's own app is never one of these: a managed instance starts inactive, has
# its own profile under CACHE_DIR, and `down` will only quit one of these.
CACHE_DIR = os.path.expanduser("~/Library/Caches/chatgpt-app")
MANAGED_PORTS = (9336, 9337, 9338, 9339)
DEFAULT_MAX_INSTANCES = 4
# The dedicated viewer this script starts, and only `show` starts
# it. Outside MANAGED_PORTS on purpose: claim() never sends into it and
# reset_chat() never navigates it, so what the owner is reading stays put.
VIEWER_PORT = 9340
# A managed instance nobody has used for this long is quit by the reaper
# that grow() leaves running; the owner's app and the viewer are never reaped.
IDLE_SECONDS = 1800
# Every conversation id a send opened and checked, one JSON object per line.
# fetch, read and show take an id only from here; outside the cache, because
# wiping a managed profile must not forget which conversations are ours.
ISSUED_PATH = os.path.expanduser("~/.local/state/chatgpt-app/issued.jsonl")
# Each managed port's own CODEX_HOME. The app keeps its prompt drafts there
# (.codex-global-state.json), and every process sharing one home shares one
# new-chat draft, last writer wins (reference/ui-contract.md, Drafts, mode
# and reasoning picker); a managed instance therefore never runs on the owner's ~/.codex.
# The sign-in lives there too, so the owner signs in once per home
# (`ask.py signin --port N`). Not under CACHE_DIR: macOS may purge a cache,
# and that would sign the home out.
HOMES_DIR = os.path.expanduser("~/.local/state/chatgpt-app/homes")
# The app's draft state in a home, which is wiped before every start (all
# but ACCOUNT_ATOMS); its
# temporary copies are written as `.<name>.tmp-*` and `.<name>.bak.tmp-*`.
DRAFT_STATE = ".codex-global-state.json"
# Where build 26.1123.101703 keeps unsent text, so it returns after a restart
# (measured 2026-12-04): one row of this database in the home.
DRAFT_DB = ".codex-global-state.sqlite"
DRAFT_ROW = ("atom", "chatgpt-conversation-prompt-drafts-v2")
# The persisted atoms in DRAFT_STATE that carry the home's selected ChatGPT
# account, kept across the wipe. Without them build 26.1021.31345 starts with
# its account access denied ("missing-account"): no Chat mode, only ChatGPT
# Work, until the owner opens the account settings in that window (measured
# 2026-10-26).
ACCOUNT_ATOMS = ("primary-aeon-selection-v1", "local-document-identity")
# The app's device attestation sometimes meets a Cloudflare challenge, and the
# turn then holds the challenge page instead of an answer, with this string in
# it. The response is held for inspection; it never authorizes a resend
# or destructive recovery by itself (measured 2026-09).
ATTESTATION_TEXT = "attestation_challenge"

# Measured on ChatGPT.app 26.908 (2026-09-15), re-probed on 26.924 (2026-09-30),
# on 26.928.31416 (2026-10-05: picker, slider and composer attribute) and on
# 26.1007.30912 (2026-10-11: every hook below; reference/ui-contract.md).
# The app's DOM is not chatgpt.com's: there is no #prompt-textarea and no
# data-testid on the composer, so every hook here is an aria-label or a data-*
# attribute. Re-probe these first when a run misbehaves.
COMPOSER = '.ProseMirror[role="textbox"]'
SEND_LABEL = r"^(送信|Send)$"  # typed text only on 26.1007; disabled when empty on 26.1111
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
# Shown while a window is in a temporary chat, which never gets an id: a
# window showing it is not a page a send may use.
TEMP_ON_LABEL = r"一時チャットをオフ|Turn off temporary"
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
# Whatever the plan offers: a level its slider has no stop for sends nothing.
DEFAULT_EFFORT = "high"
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
# Since 26.1007.30912 a send first opens a conversation the server has not
# saved, keyed by an id the app made itself: LOCAL_PREFIX and a client uuid,
# on the sidebar row as CONVERSATION_PREFIX + that id. A collapsed sidebar
# can supply no current row even after the server answered (26.1027.61615,
# 2026-11-04); sends observe their own completion stream instead. The graph answers 400 for
# the local form (an invented uuid answered 404, its local form 400,
# 2026-10-11). So a local id names no conversation an issue or fetch can use.
LOCAL_PREFIX = "local-chatgpt:"
CONVERSATION_FAILED = r"会話を読み込めませんでした|couldn.t load"
NEW_WINDOW_ITEM = "新しいウィンドウ"
NEW_WINDOW_ITEM_EN = "New Window"
# The app has two product modes, ChatGPT and Codex (measured on 26.1007.30912,
# 2026-10-13; reference/ui-contract.md, Drafts, mode and reasoning picker). A sidebar button,
# labelled モード切り替え、現在のモード: <mode> (Switch mode, current mode:
# <mode>) and showing the mode's name, opens a menu of the two; a page in
# Codex mode has a composer but no ChatGPT model picker, so no send can run
# there. A hidden copy of the button for the other mode stays in the DOM, so
# only a visible one is read. The mode is the app-wide setting MODE_SETTING,
# kept in the home's config.toml under [desktop] and read at start:
# CHATGPT_MODE_VALUE is ChatGPT mode, and a home with no value (a fresh one)
# comes up in Codex mode.
MODE_TRIGGER_LABEL = r"モード切り替え|Switch mode"
MODE_CODEX = "Codex"
MODE_CHATGPT = "ChatGPT"
# The name the mode button shows when the app finds Chat unavailable for the
# signed-in account (bundle message id
# sidebarElectron.productMode.chatGptWork.unavailable; measured 2026-10-26 on
# 26.1021.31345). Such a page has the Work composer, with no ChatGPT model
# picker and a send button that stays disabled, and its mode menu offers only
# ChatGPT Work and Codex, so neither a switch nor a restart brings Chat back
# (f-ah-20261023-122153). It can also show with a picker. A send takes a
# window, and goes on in it, only while the visible mode button reads exactly
# MODE_CHATGPT (docs/specs/chatgpt-send.md).
MODE_WORK = "ChatGPT Work"
# A function expression: the visible mode button's text, or null. A collapsed
# sidebar hides the button; SHOW_SIDEBAR_LABEL's button then brings it back
# (measured 2026-12-10 on 26.1201.41126).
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
# The composer's plain-text mode, the same kind of [desktop] key. Off (the
# app's default), the composer turns its document into the prompt with a
# markdown serializer whenever the document holds a link, a mark or a block
# other than a paragraph, and that serializer escapes the pasted literal
# text: measured 2026-10-13 on 26.1007.30912, a prompt holding a URL was
# stored with `\``, `\*`, `\(`, a leading space as `&#x20;` and the URL
# turned into a markdown link. On, the prompt is the document's plain text
# (bundle: `getText`, `composerPlainTextMode` "keeps code, Markdown, and
# links as literal text"). Both keys are written by set_chatgpt_mode.
PLAIN_TEXT_SETTING = "composerPlainTextMode"
DESKTOP_SETTINGS = {MODE_SETTING: CHATGPT_MODE_VALUE, PLAIN_TEXT_SETTING: True}


def _setting_equal(actual, expected):
    # Python equates 1 with True; TOML/JSON and the app do not.
    return type(actual) is type(expected) and actual == expected


def remaining(deadline):
    return None if deadline is None else max(0, deadline - time.monotonic())


def ui_late(ws):
    return late() or getattr(ws, "timed_out", False)


def late():
    """True once the send's deadline (cdp.bounded, set by SendClock) passed.

    A loop that waits between CDP calls asks this, since a call that meets
    the deadline raises only when one is made, and an OSError it catches
    (TimeoutError is one) would otherwise send it round again."""
    return cdp._bound is not None and time.monotonic() >= cdp._bound


OFF_SWITCH = os.path.expanduser("~/.local/state/chatgpt-app/off")


def pause(seconds):
    """A polling pause cannot outlast the whole send's remaining budget."""
    left = cdp._left()
    time.sleep(seconds if left is None else min(seconds, left))


def process_run(argv, *, check=False, capture_output=False, **kwargs):
    """A command's start, pipe reads and wait share the send's deadline.

    Outside a send retain subprocess.run. Inside, avoid its timeout cleanup:
    run() can communicate again without a timeout after killing the child,
    hanging on a descendant that inherited stdout. Kill only our command,
    close its pipes and poll without waiting; Popen reaps an exited child.
    The CLI timer also bounds Popen's synchronous fork/exec startup.
    """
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
        # No wait(), join() or second communicate() on the return path.
        with contextlib.suppress(OSError):
            proc.kill()
        for pipe in (proc.stdin, proc.stdout, proc.stderr):
            if pipe is not None:
                pipe.close()
        proc.poll()  # waitpid(WNOHANG), never wait for the killed child
        if isinstance(exc, subprocess.TimeoutExpired):
            raise TimeoutError("the command did not finish before the deadline") from exc
        raise
    result = subprocess.CompletedProcess(argv, proc.returncode, out, err)
    if check:
        result.check_returncode()
    return result


class _SendOutput:
    """Nonblocking CLI output; a stopped pipe reader cannot hold a send.

    After expiry diagnostics are best effort: write what fits immediately,
    without allocating a new budget for TIMEOUT or NEXT.
    """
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
                    break  # expired diagnostics must not wait for a reader
                if not select.select([], [self.fd], [], left)[1]:
                    raise cdp.SendDeadline()
        return len(text)

    def flush(self):
        pass  # writes above have no userspace buffer


@contextlib.contextmanager
def send_output(clock):
    """Cover stdout/stderr writes too, including the final NEXT line."""
    streams = []
    try:
        if clock is not None:
            for name in ("stdout", "stderr"):
                stream = getattr(sys, name)
                try:
                    fd = stream.fileno()
                    blocking = os.get_blocking(fd)
                except (AttributeError, OSError, ValueError):
                    continue  # in-memory test captures have no blocking I/O
                os.set_blocking(fd, False)
                streams.append((name, stream, fd, blocking))
                setattr(sys, name, _SendOutput(stream, fd, clock.deadline))
        yield
    finally:
        for name, stream, fd, blocking in reversed(streams):
            setattr(sys, name, stream)
            os.set_blocking(fd, blocking)


class SendClock:
    """One send's deadline, --timeout seconds from its start, and its stages.

    The deadline covers the whole CLI send: prompt input, discovery, the
    claim, the sign-in and effort
    checks, the insertion, the click, the registration, the reply and the
    final check, local records and requested showing (main runs them inside
    cdp.bounded(deadline), so every CDP
    send, read and connect ends by it). Each stage's time goes to stderr
    when the next one starts, with no prompt text: "chatgpt-app: stage
    insert 0.9 s".
    """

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
        self.printed_id = None       # the issued id, once on stdout
        self.reply = False           # a reply: its id was issued before
        self.attested = False        # the reply was the attestation page
        self.reported_timeout = False
        self.files = []              # --file's paths, in the order given
        self.moved = 0               # of them, moved toward the composer
        self.pages = []              # record_page's readings, in order
        self.hidden = False          # the window read hidden last
        self.refusal_reason = None   # "work" or "mode", once the label changed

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
            # The CLI runs on the main thread. The OS timer covers file I/O,
            # process startup and synchronous encoding too, which have no
            # timeout argument. Threaded transport tests use socket budgets.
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
            # Repeat only during unwinding: even a file object's close/flush
            # must not turn an interruption into another unbounded wait.
            ours = max(self.deadline - armed, 0.000001)
            signal.setitimer(signal.ITIMER_REAL, ours, 0.02)
            try:
                yield
                cdp._left()
            finally:
                left, _ = signal.setitimer(signal.ITIMER_REAL, 0)
                signal.signal(signal.SIGALRM, previous)
                if timer[0]:
                    # The OS timer measured the time spent, in real time:
                    # time.monotonic can be a clock the caller moves (the
                    # stand-in tests do), and a caller's own timer restored
                    # from it fired at once and killed the process.
                    # Once ours fired, setitimer returns the 0.02 s repeat
                    # still to run, not 0: all of ours was spent (20:6).
                    spent = ours - left if left and not fired else ours
                    signal.setitimer(signal.ITIMER_REAL,
                                     max(timer[0] - spent, 0.000001), timer[1])


# Every unknown outcome after a possible send requires the owner's check
# before resending (d-ah-20261015-133924; test-reset-design.md 4.4).


# What a send that met its deadline says it left behind, by what it had
# done: (the ERROR line's clause, the NEXT line).
# timed_out's exit by what the send had done: the id is the result once
# printed, so a later expiry is unsettled (11) or, after settling, success.
TIMED_OUT_EXIT = {"issued": 11, "stored": 11, "settled": 0}
# Seconds of a send's deadline kept for its attempt record's final write.
FINISH_S = 2


def print_stored_id(clock):
    """Print a registered reply's previously issued id without an attempt
    write: after the deadline, main's finalize_attempt records it."""
    clock.printed_id = clock.conversation_id
    clock.left = _run_prompt.left = "issued"
    print(clock.printed_id, flush=True)


def timed_out(clock, left, port=PORT):
    """Report a send that met its deadline in `clock.stage`; exit 5.

    `left` is the phase key for what it had done by then; the exit is 5
    before issuance and 11 once the id was printed. Nothing more
    is asked of the page: a connection whose call met the deadline is
    dropped (cdp.WS.timed_out), and no cleanup is started after it.
    """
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


# The menu item switched the page within a second (2026-10-13), and its mode
# button read ChatGPT within a second on 26.1111.71704 (2026-11-22).
MODE_SWITCH_S = 15
# Opening the mode menu and finding its item, before MODE_SWITCH_S starts.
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


# A function expression: the app's own account access as the page holds it,
# {status} with `reason` when denied, or null. The module is found by the
# strings its access reader returns, and its value by its shape, never by a
# minified name; only a value the app already computes is read, from the store
# the React tree provides (measured 2026-12-10 on 26.1201.41126). Account ids
# in that value never leave the page.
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
# Looks for the mode button's label before it is taken as gone: a page that
# just navigated renders it a moment later.
LABEL_TRIES = 6
LABEL_EVERY_S = 0.5


def read_page(ws):
    """{mode_label, access, visibility} as the page reads now, or None when
    it cannot be read. Reads only."""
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
    """The account access as a refusal names it."""
    if not isinstance(access, dict) or not access.get("status"):
        return "the app's account access could not be read"
    if access["status"] == "denied":
        return f"the app's account access is denied: {access.get('reason')}"
    return f"the app's account access reads {access['status']}"


def record_page(clock, seen, **extra):
    """Keep one reading of the page on the attempt, at a stage boundary or a
    refusal, and say so when the managed window reads hidden.

    Recording never decides the send: a failed write is only reported."""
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
    """read_page, asked again while the mode button is not there, recorded."""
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
    """Why a send past its claim stops when the mode button reads `label`."""
    clock.refusal_reason = "work" if label == MODE_WORK else "mode"
    set_outcome(reason=clock.refusal_reason)
    shown = (f'reads "{label}"' if label else "could not be read")
    return (f'the window\'s mode button {shown}, not "{MODE_CHATGPT}" '
            f"({access_text(access)})")


def enter_stage(ws, clock, stage):
    """Enter `stage` and record the page there. After the click nothing is
    decided by what it reads."""
    clock.enter(stage)
    return observe_page(ws, clock)


def stage_boundary(ws, clock, stage):
    """enter_stage before the click: why the send must stop there (the mode
    button no longer reads ChatGPT), or None."""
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
    """`open -a` for the one app, `open -n -a` for a second instance.

    With `-g` unless `foreground` (only `signin`, which the owner asked to
    see). Managed ports and the viewer also get
    CODEX_ELECTRON_START_IN_BACKGROUND=1:
    `-g` alone cannot prevent Electron's startup show()/focus(). The app
    still shows windows with --headless=new, but that flag makes managed
    windows invisible to AeroSpace, so it is omitted for managed ports even
    when requested (measured 2026-10-28, build 26.1021.31345). The background
    variable selects showInactive() instead. It is internal and undocumented
    (investigated 2026-10-19, Electron 42.3.0). `signin` and `show` raise
    their window explicitly after startup.

    A second instance needs its own --user-data-dir: Chromium's SingletonLock
    lives there, and without a fresh one `open -n` just hands the arguments to
    the running app. The ChatGPT session is not kept in the Chromium profile
    (measured 2026-09-19) but in CODEX_HOME (measured 2026-10-13: a fresh
    home came up on the sign-in screen). `home` runs the instance on its own
    CODEX_HOME, the way the app's own bundle opens its demo build: the home
    in CODEX_HOME and the profile in CODEX_ELECTRON_USER_DATA_PATH, without
    which the app takes CODEX_HOME back from the login shell's environment.
    """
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
    """Start the app with a debug port, or reach one. Never kills a running app.

    When the owner's app is already open without a port - the ordinary case,
    since they launch it from the Dock - a port cannot be added to it, and
    telling the caller to quit it only stops the caller. A managed instance
    with its own profile starts instead; it needs its own sign-in and may
    show an inactive window without taking the owner's keyboard focus.

    Returns once a window can take a prompt, not when its page target
    appears: a fresh instance shows a target at about 2s and a usable
    composer at about 10s (measured 26.924, 2026-09-30), and a claim that
    looks in between skips the window and starts yet another instance.
    """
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
            # The port can stop answering between the two reads.
            target = port_alive(port) and main_target(port)
            if not target:
                continue
            state = read_state(connect(dict(target, _http_probe=True)))
        except OSError:
            continue
        if state.get("policy") or window_live(state):
            return True, f"up on CDP port {port}"
        if state.get("login"):
            # Up, but its home is not signed in: the claim refuses it with
            # the signin command rather than waiting out wait_s here.
            return True, f"up on CDP port {port}, showing the sign-in screen"
        # Up in Codex mode: no picker will come, so three reads in a row
        # end the wait; the claim switches the page or refuses it by name.
        codex = codex + 1 if state.get("app_mode") == "codex" else 0
        if codex >= 3:
            return True, f"up on CDP port {port}, in the app's Codex mode"
        # Up with Chat unavailable: no picker will come either.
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
    # Readiness only reads the DOM; startup HTTP belongs to the app itself.
    # Install before the first operation that can request data or send.
    if not target.get("_http_probe") and not getattr(main, "readonly_probe", False):
        install_http_gate(ws, target["webSocketDebuggerUrl"])
    return ws


_http_bridges = {}
# Bridges a reinstall replaced: their recorded 429 cooldowns still count.
_retired_bridges = []
# Several missed beats (cdp.GATE_BEAT_S) mean the controlling process is gone.
GATE_STALE_MS = 5000


def install_http_gate(ws, url):
    """Gate the native service, including UI streams and their retries.

    Discover the loaded service by its public shape, not a minified export
    name or build hash. Unsupported app builds refuse before any operation.
    Each connection supplies an independent binding pump; the page can fall
    back to an older live connection when a discovery caller exits.
    """
    bridge = _http_bridges.get(url)
    if bridge is not None and bridge.thread.is_alive():
        if ws.evaluate("!!globalThis.__chatgptHttpGate?.bindings.includes(" +
                       json.dumps(bridge.name) + ")") is True:
            # CDP keeps a registered script only for the session that added
            # it: a reconnection registers the live bridge's gate again.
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


def _app_chunks(ws):
    # A window still loading (new-window connects as its target appears)
    # has not parsed the app chunk yet; the page cannot list it itself.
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


# The app is an rspack build (ChatGPT.app update of 2026-11-09): a chunk
# exports only the bundler runtime, whose module cache holds every loaded
# module's exports. APP_EXPORTS_JS lists them as [name, value] pairs; a value
# may be a cross-origin window, so a caller reads its properties under try.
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
    # A full navigation replaces the renderer, not the binding or its pump.
    # The new document's gate is in place before any of its scripts run.
    # The app runs no registered script until the Page domain is enabled.
    registered = ws.cmd("Page.enable")
    if "error" not in registered:
        registered = ws.cmd("Page.addScriptToEvaluateOnNewDocument",
                            {"source": GATE_WIRE_JS % {"args": args, "gate": GATE_CORE_JS}})
    if "error" in registered:
        raise CDPError("cannot preserve the ChatGPT HTTP gate across navigation")


# The page's side of admission, shared by both installers below: ask the
# newest live controller's binding and wait out its answer.
GATE_CORE_JS = r"""(() => {
  const gate = {bindings: [], pending: new Map(), requests: new Map(), held: 0,
    open: new Set(), asking: 0, pausedUntil: 0,
    answer(call, value) { this.pending.get(call)?.(value); }};
  gate.control = async (message, request = null) => {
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

# Registered for new documents: it runs before the app's own scripts, so the
# bootstrap requests after a navigation are admitted one by one as well. The
# app reaches the native service through Cap'n Web RPC on a MessagePort it
# hands the host in a `connect-app-host` window message. Each push or stream
# takes the next import id in send order, so a held fetch holds every later
# push too; the ids the host assigns stay the page's. Only fetches made
# before the proxy wraps the service are held here.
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

# A document already running when ask.py connects: its RPC session is under
# way, so the gate wraps the loaded native service object instead.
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
    # A complete Chromium/UUID identifier is never an abbreviation of another.
    if re.fullmatch(r"[0-9a-f]{32}|[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", selector, re.I):
        return []
    matches = [t for t in windows if len(selector) >= 8
               and t["id"].lower().startswith(selector.lower())]
    return matches if len(matches) == 1 else []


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
        matches = matching_windows(windows, window)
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
    is still booting reads the same way for about ten seconds. So does a
    page in the app's Codex mode, which read_state names (`app_mode`) and a
    claim never takes for a leftover page (switch_to_chatgpt).
    """
    return bool(state.get("composer")) and bool(state.get("picker"))


def switch_to_chatgpt(ws, wait_s=MODE_SWITCH_S):
    """Bring a managed page in Codex mode into ChatGPT mode. (state, why).

    Through the app's own mode button: a pointerdown opens its menu (a
    click does not), and the menu item named MODE_CHATGPT is clicked, as
    measured 2026-10-13 on a managed instance. The mode is app-wide, so
    every window of that instance changes with it, and the app writes it to
    the home's config.toml. Once the mode button reads ChatGPT, the same
    target is navigated to the bare index (navigate), and the switch is done
    only when that new document is a clean ChatGPT chat whose send composer
    sits in the form holding its live picker and its own send control
    (_composer_in_picker_form);
    `why` is None then and names what failed otherwise. The owner's app is
    never passed here.

    The menu choice alone is not that page on 26.1111.71704: on 2026-11-20
    it left a managed window reading ChatGPT mode with a form-less composer
    and no picker for the whole wait, and a send from the page the app's
    own `ChatGPT に戻る` control then showed found no enabled send button
    in its composer's form. A fresh document in ChatGPT mode, whether by
    relaunch then or by this navigation (2026-11-22), had the composer, the
    picker and a send control in one form (reference/ui-contract.md, Drafts,
    mode and reasoning picker). The mode survives the navigation: the app
    reads it back from the home.

    Bounded by the clock, not only by counts: the whole switch ends within
    MODE_MENU_S + wait_s + NAVIGATION_WAIT_S seconds, every CDP send and
    read included (WS.until), since a page that stops answering would
    otherwise hold the claim on one read forever. A connection that drops
    or does not answer ends it with a `why` that says so, and the caller
    refuses the page by its mode.
    """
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
    """True if the composer a send writes to (the document's first COMPOSER,
    as the guarded steps take it) sits in a form that also holds the model
    picker and its own send control, the button the click step looks up in
    that form. The control is disabled while the composer is empty on
    26.1111.71704; the click step proves it enabled after insertion."""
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
        # A page between documents answers with no value (read_state reads
        # it as {}); only the connection itself raises, and that ends it.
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
    """Wait for an exclusive flock only within the send's remaining budget.

    Outside a send, retain the ordinary blocking lock. During a send use
    nonblocking attempts, checking the absolute deadline before each one.
    """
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
        """True if some other process holds this window right now."""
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
    """True for the app's draft state in a home and its temporary copies."""
    return (name in (DRAFT_STATE, DRAFT_STATE + ".bak")
            or (name.startswith("." + DRAFT_STATE + ".") and ".tmp-" in name))


def profile_in_use(port):
    """True if a process was started with this managed port's profile.

    A port that does not answer yet may still be booting or quitting on it,
    and its home must not be wiped under it.
    """
    flag = f"--user-data-dir={managed_profile(port)}"
    return any(flag in command.split() for _start, command
               in _processes().values())


def prepare_home(port):
    """Create or reuse `port`'s own CODEX_HOME, emptied of drafts. Its path.

    Called under the allocation lock with the port down and no process on
    its profile, so nothing is running on the home. Only the draft state is
    removed (DRAFT_ROW of DRAFT_DB; DRAFT_STATE, its .bak and its temporary
    copies), so the instance
    starts with an empty new chat whatever an earlier one left there; the
    sign-in and everything else in the home are kept, and DRAFT_STATE is
    written back holding only its ACCOUNT_ATOMS (keep_account). The homes and their
    parent are the owner's alone (0700), and a home that is a link is
    refused rather than followed, so no other directory is ever wiped.
    ChatGPT mode and the composer's plain-text mode are then written into
    its config.toml (set_chatgpt_mode).
    """
    home = managed_home(port)
    os.makedirs(home, mode=0o700, exist_ok=True)
    for path in (HOMES_DIR, home):
        if os.path.islink(path) or not os.path.isdir(path):
            raise OSError(f"{path} is not a directory of this script's own")
        os.chmod(path, 0o700)
    why = delete_draft_row(home)
    if why:
        # Not fatal: a send replaces whatever text the composer then holds.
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
            # Not fatal: the instance starts as a wiped home (keep_account).
            print(f"chatgpt-app: could not keep the account in {path}: {exc}",
                  file=sys.stderr)
    why = set_chatgpt_mode(home)
    if why:
        # Not fatal: the claim still switches the page by its mode button,
        # or refuses it by name (switch_to_chatgpt).
        print(f"chatgpt-app: {why}", file=sys.stderr)
    return home


def delete_draft_row(home):
    """Delete the app's unsent text from `home`'s database, and nothing else
    of it; None, or why it could not be done. A missing database, table or
    row is left as it is."""
    path = os.path.join(home, DRAFT_DB)
    if not os.path.exists(path):
        return None
    try:
        # mode=rw: a database that is gone by now is not created.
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
    """The ACCOUNT_ATOMS persisted in the draft state at `path`, or {}.

    Anything unreadable keeps nothing: the instance then starts as a wiped
    home did before, and the owner restores the account by opening the
    account settings in its window.
    """
    try:
        with open(path, encoding="utf-8") as handle:
            atoms = json.load(handle).get("electron-persisted-atom-state")
    except (OSError, ValueError, AttributeError):
        return {}
    if not isinstance(atoms, dict):
        return {}
    return {name: atoms[name] for name in ACCOUNT_ATOMS if name in atoms}


def set_chatgpt_mode(home):
    """Write DESKTOP_SETTINGS into `home`'s config.toml before its instance
    starts: ChatGPT mode and the composer's plain-text mode.

    The app reads [desktop] MODE_SETTING once at start, and a home with no
    value comes up in Codex mode, where no send can run (measured
    2026-10-13). Without PLAIN_TEXT_SETTING the composer can store a prompt
    other than the one typed (its comment above). Only those keys are
    written: the file is edited as text, parsed again, and written (0600, by
    rename) only when everything else in it parses as it did; otherwise it
    is left as it was. None, or why not.
    """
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
    """The click records on `port`: one per send or reply that reached its
    click and whose composer was not proven clean afterwards."""
    prefix = os.path.basename(_home_record(port)) + ".click-"
    try:
        names = os.listdir(LOCK_DIR)
    except FileNotFoundError:
        return []
    return [os.path.join(LOCK_DIR, n) for n in names if n.startswith(prefix)]


def _ended_clicks(port):
    """The click records on `port` whose send has ended: the send no longer
    holds the record's own lock, which it takes before the record appears
    and keeps until it returns or is killed.

    A send still holding it may yet prove its composer clean and clear its
    record, so its instance stays usable meanwhile; a fetch holding that
    send's window afterwards does not. A record that cannot be opened counts
    as ended.
    """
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
            # A send clearing its record unlinks it before letting go of
            # the lock, so one unlinked by the time the lock is free was cleared.
            cleared = os.fstat(handle.fileno()).st_nlink == 0
            fcntl.flock(handle, fcntl.LOCK_UN)
        if not cleared:
            ended.append(record)
    return ended


def _restart_pending(port):
    """Why `port` is off its home until the reaper quits it and a later start
    clears its draft (a send there may have left composer text), or None."""
    if _ended_clicks(port):
        return (f"port {port} is off its home until the reaper quits it and a "
                f"later start clears its draft, since a send there may have "
                f"left text in its composer; rerun shortly")
    return None


@contextlib.contextmanager
def _alarm_held():
    """Hold off the send's repeating alarm (SendClock.bounded) for a short
    local cleanup, restoring the mask it found, so nesting is safe; an alarm
    due meanwhile fires once it is over."""
    previous = signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGALRM})
    try:
        yield
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, previous)


def _mark_click(clock):
    """Durably take a managed instance off its home before a send's click.

    Written before the attempt says click=maybe, so a send killed at any
    point after leaves it behind. The send holds the record's lock from
    before it appears until _end_click; it counts once that lock is free
    (_ended_clicks). Only start_managed removes a record the send does not
    clear (_clear_click), after prepare_home empties the draft; the reaper
    quits the instance without the idle delay.
    """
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
        # Nothing was clicked: remove the record wherever the rename left
        # it, before its lock goes, and with the repeating alarm held off.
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
    """Let go of the click record's lock as the send ends: a record still
    in place now takes its instance off its home (_ended_clicks)."""
    handle = getattr(clock, "click_handle", None)
    if handle:
        handle.close()
        clock.click_handle = None


def _clear_click(clock, clicked=None):
    """Put the instance back on its home once its composer is proven clean
    (publish_id, or the send's end), or once the click is proven not to have
    run (`clicked` False: the instance is left as a pre-click refusal leaves
    it, which _send quits only for a new chat); a record left in place awaits
    restart."""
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
    """The DESKTOP_SETTINGS keys as `home`'s config.toml holds them now:
    {key: value or None}, every value None when the file cannot be read."""
    try:
        with open(os.path.join(home, "config.toml"), "rb") as handle:
            desktop = tomllib.load(handle).get("desktop")
    except (OSError, tomllib.TOMLDecodeError):
        desktop = None
    if not isinstance(desktop, dict):
        desktop = {}
    return {key: desktop.get(key) for key in DESKTOP_SETTINGS}


def start_managed(port, wait_s=40, headless=False, foreground=False):
    """Start `port`'s managed instance on its own home. (ok, message).

    Managed ports never use --headless=new: launch_command omits it even
    when requested. On build 26.1021.31345 that flag leaves visible windows
    outside AeroSpace (measured 2026-10-28), and its HeadlessChrome user agent
    leaves the account access denied, so the page offers only ChatGPT Work
    (measured 2026-10-26). CODEX_ELECTRON_START_IN_BACKGROUND=1 shows windows
    inactive without taking keyboard focus; it does not hide them.

    The one route that starts a managed port: growth, `up --port N` and
    `signin` all come here, under the allocation lock, with the port down
    and no process on its profile. The home is emptied of drafts first
    (prepare_home), and whatever comes up is recorded by pid and start time
    (_home_record), with the DESKTOP_SETTINGS its config.toml held when it
    started, which is what on_home later asks for: an instance on a managed
    port that this route did not start, or that started without those
    settings, is never taken by a claim.
    """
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
    """True if the instance on `port` is the one start_managed started.

    Read from its record and the process itself: the pid listening on the
    port, and that pid's start time to the microsecond, must both be the
    recorded ones. An instance started any other way (by hand, or by an
    older ask.py before homes existed) runs on the owner's ~/.codex and
    shares the owner's new-chat draft, so it is never taken. Nor is one
    whose home did not hold DESKTOP_SETTINGS when it started (an older
    ask.py, or a config.toml set_chatgpt_mode could not edit): the app reads
    them at start, and without the plain-text composer a prompt can be
    stored other than as typed, and the insertion's paste is not the one it
    was measured on (insert_prompt).
    """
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
    """The managed ports an unpinned claim may take a window on.

    Up, not under `signin`, started on their own home (on_home) and, unless
    for an inspection, not awaiting a restart (_restart_pending). The
    owner's app is never one of them: an unpinned send or fetch runs only
    on a managed instance, so the owner's new-chat draft can neither refuse
    it nor receive what a refused or killed send leaves in its composer.
    """
    return [p for p in managed_ports() if not signing_in(p) and on_home(p)
            and (inspection or not _restart_pending(p))]


def is_managed(port):
    """True if the app on `port` was started by this script.

    Read from the process's own arguments, not from a file someone could have
    left behind: `down` uses this to refuse to quit the owner's app.
    """
    pid = instance_pid(port)
    if not pid:
        return False
    cmd = process_run(["ps", "-p", str(pid), "-o", "command="],
                         capture_output=True, text=True).stdout
    return f"--user-data-dir={managed_profile(port)}" in cmd


def grow(max_instances=DEFAULT_MAX_INSTANCES, wait_s=40, inspection=False):
    """Start one more inactive managed instance for a caller with nowhere to run.

    Several sessions reach this at once, so the cap check, the choice of port
    and the launch all happen under one allocation lock, held until the new
    instance can take a prompt. A per-port lock was not enough: the cap was
    read outside it, and a caller that lost port 9336 moved on to 9337 rather
    than waiting, so four callers arriving together could start four instances
    under a cap of two. A caller that waited here re-reads the cap, finds the
    instance its neighbour started, and claims a window there instead.
    """
    grow.quitting = []
    grow.claimed = None
    alloc = WindowLock(0, "allocate")
    alloc.acquire(block=True)
    try:
        if inspection:
            # Another allocator may have started or freed a worker while we
            # waited for this lock. Claim it before considering another start.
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
                    # Still booting or quitting: claim retries once it is not.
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
    """`up --port N` on a managed port: start it on its own home. (ok, message).

    Through start_managed under the allocation lock, as growth does, so a
    managed port is never brought up on the owner's ~/.codex. One already
    up is reported, and one up but not on its own home is refused: a claim
    would never take it.
    """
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


# The lock `signin` holds while the owner signs in on a port: no claim,
# growth or reap touches that port meanwhile.
SIGNIN = "signin"
SIGNIN_WAIT_S = 900


def signing_in(port):
    """True while a `signin` holds `port`. Read from its lock file alone."""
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
    """Open a visible instance on `port`'s own home for the owner to sign in.

    The owner signs in by hand; this never types, clicks or reads anything
    of the sign-in. It returns once the window shows a composer (signed in),
    quitting the instance, or when the owner quits it, or after `wait_s`.
    """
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
            pass    # the wait loop below still watches and quits the instance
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


def _start_reaper_quietly():
    """start_reaper, where a failure to start it must not change the result:
    the next start_reaper call starts one."""
    try:
        start_reaper()
    except OSError:
        pass


def _processes():
    """{pid: (start time, command)} of every process, from one `ps`.

    The start time is `lstart`, whole seconds; the command has its
    whitespace collapsed."""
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
    """<sys/proc_info.h> struct proc_bsdinfo, 136 bytes."""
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
    """The kernel's BSD process identity and parent for `pid`, or None.

    From proc_pidinfo(PROC_PIDTBSDINFO): pbi_start_tvsec and
    pbi_start_tvusec, the finest start time macOS gives an unprivileged
    caller, and fine enough that a pid reused by a later process reads
    differently even within the same second. None when the pid is gone,
    not readable, or this is not macOS, so a caller signals nothing then.
    """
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
    """(seconds, microseconds) the process `pid` started at, or None."""
    info = _process_info(pid)
    if info is None:
        return None
    return int(info.start_tvsec), int(info.start_tvusec)


def _is_modifier_monitor(command):
    return command.split(" --", 1)[0] == (
        f"{APP}/Contents/Resources/native/bare-modifier-monitor")


def _modifier_monitors(pid, since):
    """{pid: start time} of this app's direct modifier-monitor children.

    Capture ownership while the parent still exists: these helpers have no
    profile argument and become children of launchd when the app exits.
    Never infer ownership from their age or from being orphans.
    """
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
    """TERM only the captured child, with the same identity checks as Crashpad.

    Its parent may now be launchd. Start identity must still match the child
    captured before quitting, and its executable must still be the monitor.
    The final read-to-signal interval has the same documented macOS limit as
    _signal_if_helper.
    """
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
    """True if `command` runs a Crashpad handler whose database is the
    profile of the managed instance on `port`.

    The program is the command up to its first option (its path holds
    spaces), and must be a crashpad handler; `--database=<profile>/Crashpad`
    must be one of its arguments, whole, so a profile whose path only begins
    with this one is another profile."""
    database = f"--database={os.path.join(managed_profile(port), 'Crashpad')}"
    program = command.split(" --", 1)[0]
    return program.endswith("crashpad_handler") and database in command.split()


def instance_helpers(port, pid):
    """The pids that may be crash helpers of the managed instance `pid` on
    `port`, from one `ps`: candidates, not identities.

    The app's crashpad handlers are reparented to launchd at once, so they
    are not its children; they are told apart by the instance's own profile
    (`--database=<profile>/Crashpad`) and by starting no earlier than the
    instance did, which leaves out the orphans of an earlier instance on
    that profile and every other profile, the viewer's included. A listed
    pid can be given to another process at any moment after this listing,
    within the same second too, so what a pid is is decided only by the
    step that signals it (_signal_if_helper; finding 9:1).
    """
    rows = _processes()
    if pid not in rows:
        return []
    since = rows[pid][0]
    return sorted(hp for hp, (started, command) in rows.items()
                  if hp != pid and started >= since
                  and _is_crash_helper(command, port))


def _command(pid):
    """The command `pid` runs, as `_processes()` shows it, or None."""
    out = process_run(["ps", "-p", str(pid), "-o", "command="],
                         capture_output=True, text=True).stdout
    return " ".join(out.split()) or None


def _signal_if_helper(pid, port, since):
    """TERM `pid` only if, when signalled, it is a crash helper of the
    instance on `port` that started at `since` (seconds, microseconds).

    The step reads the pid's start time to the microsecond, then its whole
    command, then its start time again. It signals only when both reads are
    equal, so the command is that one process's (a process that execs keeps
    its pid and start; one that exits gives the pid to a process that
    starts later), when that command is a crashpad handler writing to this
    instance's own profile (_is_crash_helper), and when the process started
    no earlier than the instance. So whatever the pid became after it was
    listed, and whenever (finding 9:1), it is signalled only if it is then
    such a helper; a helper of this profile's instance that took the pid is
    itself one, and a target. Nothing listed is trusted.

    What remains is the gap between the last read and the signal (finding
    7:2): a helper that exits and whose pid is given to a new process
    between the second start read and the signal, two system calls apart,
    is signalled; so is a helper that execs another program in place,
    keeping its pid and start, between the command read and the signal. macOS offers no
    unprivileged way to close it (no pidfd; a task port needs entitlements,
    and crashpad leaves the process group by setsid), so it is accepted as
    the platform's limit (d-ah-20261011-121027).
    """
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
    """Quit one managed instance; with `wipe`, delete its profile too.

    Its modifier-monitor children are captured by pid and start time before
    quitting, then signalled only while that identity and executable match.
    Its crash helpers, which outlive it (finding 4:5), are listed while it
    still runs and stopped once it is down: only pids listed then, each
    signalled only by a step that finds it, at that moment, a crash helper
    of this instance's profile started no earlier than the instance, read
    between two equal reads of its start time to the microsecond
    (_signal_if_helper). A listed pid given to any other process is spared,
    whenever that happened (findings 5:2, 6:3, 7:2, 8:2, 9:1).

    The viewer is never quit here, so no automated route (reaper, retire,
    quit_if_free, signin) touches it; only `down` quits it, through
    _quit_with_helpers.
    """
    if port not in MANAGED_PORTS:
        return
    # Off its home first: an instance still answering after the wait is
    # quitting, and no claim may take it (the 9336 /json/list refusal of
    # 2026-10-17 met a fetch's quit that outlived the wait).
    try:
        os.unlink(_home_record(port))
    except FileNotFoundError:
        pass
    _quit_with_helpers(port, wipe=wipe, wait_s=wait_s)


def _quit_with_helpers(port, wipe=False, wait_s=15):
    """Quit the instance on `port` and stop its own helpers, as
    stop_instance describes, without its guard: `down` quits the viewer
    through this too. Returns the pid signalled, or None.

    Crash helpers are matched by this port's own profile (_is_crash_helper).
    Managed workers' modifier monitors are captured as direct children before
    quitting and rechecked by identity, even after reparenting to launchd.
    Other instances' helpers and existing orphans are left alone."""
    pid = instance_pid(port)
    since = _start_time(pid) if pid else None
    helpers = instance_helpers(port, pid) if since else []
    # Only managed workers: the viewer and the owner's app never contribute
    # modifier monitors to cleanup, even when down explicitly names a viewer.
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
            # A helper can exit on its own before its step; that is the
            # outcome wanted, so nothing is printed.
            _signal_if_helper(hp, port, since)
    if monitors and not port_alive(port):
        for hp, start in monitors.items():
            _signal_if_modifier_monitor(hp, start)
    if wipe:
        shutil.rmtree(managed_profile(port), ignore_errors=True)
    return pid


def reap_once(idle_s=IDLE_SECONDS):
    """Quit idle or restart-pending managed instances. Returns the ports quit.

    Sends and fetches leave shutdown to this detached reaper, allowing the
    next operation to reuse a ready instance without another startup.
    """
    return [port for port in managed_ports()
            if is_managed(port) and not signing_in(port)
            and (_restart_pending(port) or idle_seconds(port) >= idle_s)
            and quit_if_free(port, idle_s=idle_s)]


def quit_if_free(port, idle_s=None, wipe=False):
    """Quit a managed instance unless one of its windows is in use.

    Every window of the instance is locked before it is quit, so a caller
    that claims one in between keeps it and the instance is skipped; the
    check and the kill cannot interleave with a claim.
    """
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
    """Run until no managed instance is left, quitting the idle ones."""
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
    """Replace a managed instance stuck on the attestation challenge.

    Quit it and delete its profile, under the allocation lock so no grow()
    starts on that profile meanwhile; the next growth comes up fresh.
    """
    alloc = WindowLock(0, "allocate")
    alloc.acquire(block=True)
    try:
        quit_if_free(port, wipe=True)
    finally:
        alloc.release()


def claim(port=PORT, window=None, wait=DEFAULT_WAIT,
          max_instances=DEFAULT_MAX_INSTANCES, pinned=False, inspection=False):
    """Take and lock a managed worker window. Inspection may read a used
    window without resetting it. Sending callers enforce managed selectors.
    Allocation scans ready running instances before growth, within the original
    send deadline and the existing wait budget."""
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
        # Unpinned, only the managed instances on their own homes: never the
        # owner's app (worker_ports). Pinned, the one port named.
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
                            # Named, and waiting will not move it to its home;
                            # a restart-pending one moves once the reaper,
                            # perhaps not running, quits it.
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
            # No window was free, and waiting does not sign a home in, while
            # growth would only start the next one: refuse now, naming the
            # command. The instance is no use until then, so it is quit.
            claim.signed_out = signed_out
            quit_if_free(signed_out)
            return None, (f"the managed instance on port {signed_out} is not "
                          f"signed in: its own CODEX_HOME "
                          f"({managed_home(signed_out)}) holds no ChatGPT "
                          f"session; nothing was sent"), None
        # Native New Window can take keyboard focus even from a background
        # process. Reuse completed windows through CDP, grow, or wait instead.
        if not (pinned or window) and (
                not grown or reaping and (
                    len(managed_ports()) < alive
                    or not all(map(profile_in_use, quitting)))):
            # Again once the reaper may have taken a restart-pending instance
            # down: there may be room for a clean one now, or once the
            # process of one still quitting has gone.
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
            # Every running instance shows only ChatGPT Work and no other can
            # start: waiting out the budget changes nothing (it took 900 s to
            # fail as a "leftover page", f-ah-20261023-122153).
            claim.wrong_mode = (min(work_only), True)
            claim.work_refused = True
            return None, reason, None
        pending = None if pinned or window else next(
            filter(None, map(_restart_pending, managed_ports())), None)
        if pending and not reaping:
            # Its slot frees only once it is quit, and a reaper that exited
            # (a CDPError while reaping, or none started by a send past its
            # deadline) leaves nothing to quit it; a second one exits at once.
            _start_reaper_quietly()
            reaping = True
        reachable = (port_alive(port) if pinned or window
                     else bool(worker_ports(inspection)))
        if not reachable and pending:
            # Up but off its home until the reaper quits it: not an instance
            # to start by hand. Wait for that within the budget; once it is
            # quit, growth may start a clean one.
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
    """True if a claim may look at `port`'s windows at all.

    Up, and, on a managed port, neither under `signin` nor started off its
    own home, nor, unless for an inspection, awaiting a restart. The
    owner's port is takeable only when the caller pinned it.
    """
    if not port_alive(port):
        return False
    if port in MANAGED_PORTS:
        return not signing_in(port) and on_home(port) and (
            inspection or not _restart_pending(port))
    return True


def _claim_from(port, windows, window, inspection=False):
    """Lock the first usable window of `windows`, or None. Reason on .reason.

    A window that already carries turns is somebody's conversation and is
    skipped rather than typed into. When that window was
    named, waiting cannot change it, so the refusal goes on .refused and the
    claim ends.
    """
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
            # Not a leftover page and not busy: a page in the app's Codex
            # mode, named or not. A managed instance on its own home is
            # switched, under this window's lock and before any effort is
            # set; the owner's app never is. Waiting, opening a window or
            # growing would not change it, so a page that stays in Codex
            # mode ends the claim.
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
        # An inspection only reads, so a Work page with a picker serves it.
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
            # The button a collapsed sidebar hid can read Work.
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
        # Which instance answered travels with the target: a claim may
        # land on a managed instance the caller never named.
        target["port"] = port
        return ws, target, lock
    return None


def _page_passed_over(ws, target, port, state):
    """The page of a window the claim passes over for its mode button, kept
    once per window on claim.passed_pages for the attempt record; returns it
    and whether it is new."""
    seen = read_page(ws) or {"mode_label": state.get("mode_label"),
                             "access": None, "visibility": None}
    new = target["id"] not in claim.passed_pages
    if new:
        claim.passed_pages[target["id"]] = dict(seen, port=port,
                                                target_id=target["id"])
    return seen, new


def _pass_over_work(ws, target, port, window, state, lock):
    """Pass over a window showing MODE_WORK, releasing `lock`: Chat is
    unavailable on this instance, and waiting does not change it, so it is
    no leftover page to wait on. True when the window was named and the
    claim ends."""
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
    """Open a managed window's collapsed sidebar, which hides the mode button,
    and return the page's state once the button shows (or `state`)."""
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
    """True, with `lock` released and the refusal on _claim_from.reason, if
    a send on managed `port` has ended with its click record since the scan
    (_restart_pending). An inspection is never refused.

    Asked once the window is locked and again just before the claim returns
    it, after the slow attach and reset, so a send that ended meanwhile is
    seen. One that ends later is seen by click_once.
    """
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
    """The app process listening on `port`, or None.

    With two instances running, System Events' `process "ChatGPT"` picks one of
    them by luck; every menu click here goes to a pid instead.
    """
    out = process_run(["lsof", "-nP", f"-iTCP:{port}", "-sTCP:LISTEN", "-t"],
                         capture_output=True, text=True).stdout.split()
    for pid in out:
        cmd = process_run(["ps", "-p", pid, "-o", "command="],
                             capture_output=True, text=True).stdout
        if "ChatGPT.app/Contents/MacOS/ChatGPT" in cmd:
            return int(pid)
    return None


def _focus_now():
    """(process name, AeroSpace workspace) currently focused, either may be None."""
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
    """Put the screen back where it was before a native New Window took it."""
    if proc:
        process_run(
            ["osascript", "-e",
             'tell application "System Events" to set frontmost of (first '
             f'process whose name is "{proc}") to true'],
            capture_output=True, text=True)
    if space and shutil.which("aerospace"):
        process_run(["aerospace", "workspace", space], capture_output=True)


def menu_click(pid, menu_index, names):
    """Click the first item of a menu whose name contains one of `names`.

    Direct `new-window` maintenance only. Addressed by pid and
    menu index, without raising the process. Managed allocation never uses
    native menus: the menu action itself may focus the new window, which
    is why open_window puts the previous focus back afterwards.
    """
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
        pause(4)
    state = read_state(ws)
    return bool(state.get("composer")) and not state.get("policy")


# A new document's bootstrap requests pass the shared HTTP limit one by one;
# a clean chat took 47s after reset_chat's navigation at one per second
# (9336, 2026-10-28).
NAVIGATION_WAIT_S = 90


# Within cdp.WS's per-read timeout.
QUIESCE_MS = 3000


def navigate(ws, url):
    """Page.navigate once the page's gate holds no permit.

    A request the old document loses before its headers would otherwise hold
    every session's admission for cdp.ACTIVE_LEASE_S, plus its fallback
    cooldown, longer than NAVIGATION_WAIT_S. The gate admits nothing more
    on this document while it drains, in QUIESCE_MS slices up to the lease,
    after which the permit is expired anyway.
    """
    if getattr(ws, "_http_bridge", None) is not None:
        end = time.monotonic() + cdp.ACTIVE_LEASE_S
        while (ws.evaluate("globalThis.__chatgptHttpGate?.quiesce(%d)" % QUIESCE_MS) is False
               and time.monotonic() < end and not late()):
            pass
    ws.cmd("Page.navigate", {"url": url})


def reset_chat(ws, wait_s=NAVIGATION_WAIT_S):
    """Navigate a window back to the bare index page; True once it is a clean chat.

    Page.navigate to MAIN_URL reloads the app in the same target, and the page
    that comes back is a new chat: composer present, picker labelled, no turns
    (measured 2026-10-01 on 26.928 with --headless=new on 9337: composer at
    about 6s, picker at 7s). The conversation the window held is unchanged in
    the account's history. CDP only, so it needs no native menu interaction,
    and the target id and the socket survive the navigation -- the caller
    keeps using the same ws. The owner's windows are never passed here: a
    navigation takes the thread the owner is reading off their screen.
    """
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
    """Direct `new-window` maintenance through File > New Window. (target, reason).

    Allocation never calls this: the new native window can take focus.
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
    # The new window may take focus once it appears, so the owner's
    # frontmost app and AeroSpace room are put back after the wait.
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
    """What a sidebar row key names: (conversation id or None, unsaved).

    The legacy `unsaved` flag means only that the row carries the app's
    local id (LOCAL_PREFIX). It says nothing about server persistence.
    """
    if not isinstance(key, str):
        return None, False
    conv = key[len(CONVERSATION_PREFIX):] if key.startswith(
        CONVERSATION_PREFIX) else key
    if conv.startswith(LOCAL_PREFIX):
        return None, True
    return (conv if key.startswith(CONVERSATION_PREFIX) else None), False


def conversation_id(ws):
    """The conversation id exposed by this window's UI, or None.

    A clean/temporary chat has no row; a collapsed or stale sidebar can
    also expose no server id even after registration. New sends use their
    click-bound completion observer instead of this UI lookup.
    """
    key = ws.evaluate(r"""(() => {
      const c = document.querySelector('[%s] [aria-current="page"]');
      const row = c && c.closest('[%s]');
      return row ? row.getAttribute('%s') : null; })()"""
                      % (CONVERSATION_ROW, CONVERSATION_ROW, CONVERSATION_ROW))
    conv, unsaved = row_conversation(key)
    if conv:
        return conv
    if unsaved:
        # The current row is local; a route it was opened on names some
        # other conversation, regardless of whether this one was saved.
        return None
    # The URL keeps the route the window was opened on, so it goes stale once
    # the owner clicks elsewhere in that window; the sidebar is asked first.
    href = ws.evaluate("location.href")
    if isinstance(href, str) and href.startswith(CONVERSATION_URL):
        return href[len(CONVERSATION_URL):].split("&")[0] or None
    return None


def open_conversation(ws, conv, wait_s=NAVIGATION_WAIT_S, refresh=False):
    """Open conversation `conv` in this window. True once its turns render.

    A navigation, not a sidebar click: clicking a row from inside another
    conversation moved the highlight and left the old turns on the page, and
    a reloaded viewer drew rows with no id to click (both measured 2026-10-03).
    Its bootstrap requests pass the shared HTTP limit (NAVIGATION_WAIT_S).
    False when the account does not hold `conv` or the deadline passed.
    """
    if not refresh and conversation_id(ws) == conv and read_state(ws).get("user_turns"):
        return True
    # Reads refresh even a matching route, which can still hold stale turns.
    # The marker must disappear before turns count as loaded, so an early
    # poll after Page.navigate cannot accept the previous document's DOM.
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
    """Put one window in front and leave it there. Only signin/show call this.

    Managed windows are listed by AeroSpace when launched without
    --headless=new; with that flag they were visible but outside AeroSpace
    (measured 2026-10-28). Inactive startup alone does not focus their room.
    Making the process frontmost is not enough either: the raise can land
    there while the owner stays elsewhere (measured 2026-10-03, viewer on
    workspace 4, owner on 1). So these deliberate signin/show actions focus
    the app's window through AeroSpace too, moving the owner to that room.
    """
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
    """AeroSpace's window ids for process `pid`, or None without AeroSpace."""
    if not pid or not shutil.which("aerospace"):
        return None
    rows = process_run(
        ["aerospace", "list-windows", "--all", "--format",
         "%{window-id} %{app-pid}"],
        capture_output=True, text=True).stdout.split("\n")
    return [r.split()[0] for r in rows
            if len(r.split()) == 2 and r.split()[1] == str(pid)]


def find_window(window):
    """Resolve an exact id or one unambiguous abbreviation across instances."""
    targets = []
    for scan in [PORT] + list(MANAGED_PORTS) + [VIEWER_PORT]:
        if port_alive(scan):
            targets.extend(dict(target, port=scan) for target in chat_targets(scan))
    matches = matching_windows(targets, window)
    return (matches[0]["port"], matches[0]) if len(matches) == 1 else (None, None)


def show(conv):
    """Put an issued conversation on the owner's screen. (result dict, error).

    The conversation is opened by its id in the viewer (VIEWER_PORT, started
    here when it is down) and the viewer is raised. Only an id this script
    issued is shown; main() refuses any other before anything is touched. The
    viewer has one window, so the raise cannot land on another conversation:
    every window of the app is titled "ChatGPT", and raising the process of an
    instance with two windows once showed the owner the other one, a clean
    chat (2026-10-06, port 9334).

    The previous frontmost app is not put back: taking the screen is what
    the owner asked for.
    """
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


# The app's own conversation routes, read through its request service
# (d-ah-20261011-022923). They are the app's route templates: the request
# service fills the id in, as it does for the app's own reads.
GRAPH_ROUTE = "/conversation/{conversation_id}"
STREAM_ROUTE = "/conversation/{conversation_id}/stream_status"
STREAM_COMPLETE = "COMPLETE"
FINISHED = "finished_successfully"
# The statuses a visible final message counts with: the app stored a partial
# one before it handed the rest to an agent (measured 2026-12-04).
ANSWERED = (FINISHED, "finished_partial_completion")
HANDOFF = "local.handoff"
# The contents a prompt is stored as: images make it multimodal.
PROMPT_CONTENTS = ("text", "multimodal_text")
# The app's own read-retry policy (26.1007.30912, Bq/jjn): request timeout,
# Too Early, rate limiting and server errors. Permanent 4xx are not retried.
READ_RETRY_STATUSES = {408, 425, 429} | set(range(500, 600)) | {"network"}
READ_RETRY_FIRST_S = 2
READ_RETRY_MAX_S = 60
# A read outside any send or fetch deadline still ends.
READ_FALLBACK_S = 300


class ReadRetry:
    """One counter and not-before schedule across every read in a fetch."""

    def __init__(self):
        self.attempt = 0
        self.delay = READ_RETRY_FIRST_S
        self.next_read = 0
        self.last_wait = 0
        self.retry_after = 0
        self.status = None
        self.answered = False  # A read ended with a body or a final error.

    def failed(self, status, retry_after):
        self.attempt += 1
        self.status = status
        self.retry_after = retry_after
        self.last_wait = max(self.delay, retry_after)
        self.next_read = time.monotonic() + self.last_wait
        self.delay = min(self.delay * 2, READ_RETRY_MAX_S)

    def wait_seconds(self):
        # The server's Retry-After when it sent one, else the full last
        # backoff interval: never an immediate retry instruction.
        return math.ceil(max(1, self.retry_after or self.last_wait))


_fetch_read_retry = contextvars.ContextVar("fetch_read_retry", default=None)


@contextlib.contextmanager
def fetch_read_retries():
    retry = ReadRetry()
    main.fetch_reads = retry  # Retain evidence through deadline unwinding.
    token = _fetch_read_retry.set(retry)
    try:
        yield
    finally:
        _fetch_read_retry.reset(token)


def fetch_timeout_code():
    retry = getattr(main, "fetch_reads", None)
    # Another session's 429 explains only a fetch that read nothing.
    return 12 if (retry is not None and retry.status == 429
                  or not (retry and retry.answered)
                  and shared_http_wait(rate_limited=True) > 0) else 11


def shared_http_wait(rate_limited=False):
    """Seconds before this process's gate admits again.

    The page asks its newest controller, so another process's pump may have
    answered this one's 429: the shared state holds every cooldown.
    """
    local = [bridge.rate_limited_until - time.time()
             for bridge in [*_http_bridges.values(), *_retired_bridges]]
    if not local:
        return 0  # Never gated a request; the shared state is not this caller's.
    wait, status = cdp.RequestGate().cooldown()
    shared = wait if status == 429 or not rate_limited else 0
    return max([0, shared] + local)


def app_get(ws, route, conv):
    """Read through the app; retry transient HTTP failures, never a send.

    Backoff and each read share the active send/fetch deadline. Outside a
    command's bound, use READ_FALLBACK_S so a diagnostic read is finite.
    """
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
    """GET `route` for conversation `conv` through the app's request service.

    (body, error, status, retry_after_seconds). The app reads through a
    native HTTP service, not page fetch, and CDP Network does not see those
    bodies (ChatGPT.app 26.1007.21159, read-only investigation of
    2026-10-11). A loaded module exports `Request`, whose
    `safeGet(route, {parameters: {path}})` is the call the app itself
    makes; the app supplies its own credentials and nothing here sees them.
    It is found by export name in the bundler's module cache
    (APP_EXPORTS_JS). An error
    names only its kind and HTTP status. The response-header hook reads only
    Retry-After and returns a numeric delay, never headers, credentials or
    an error response body.
    """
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
    """(update_time, current_node) of a full graph, or an error string."""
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
    """(update_time, current_node, stream status) of `conv`. (bracket, error)."""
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
    """Why `mapping` is not one whole tree, or None when it is.

    The whole mapping is checked, not only the selected branch, so that a
    branch that merely looks complete cannot pass (finding 4:1): every node
    is shaped as measured ({id, message, parent, children}) under its own id,
    a message carries that same id, exactly one node has a null parent and
    no message (the root, measured as `client-created-root`), every parent
    exists and lists its child, every listed child exists and names that
    parent, and every node reaches the root without a loop.
    """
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
    """Root-first parent chain with whole-tree validation; (path, error)."""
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
    """A selected-path node's message, or None when it is reshaped."""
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
    """A prompt's text, its string parts joined, whatever files stand among
    them; None when it holds no such parts."""
    content = msg["content"]
    parts = content.get("parts")
    if content.get("content_type") not in PROMPT_CONTENTS \
            or not isinstance(parts, list) \
            or not all(isinstance(p, (str, dict)) for p in parts):
        return None
    return "".join(p for p in parts if isinstance(p, str))


def _exchange(msg):
    """A message's metadata.turn_exchange_id, or None when it has none.

    Measured on 26.1007.21159: a prompt and its final answer carry the same
    turn_exchange_id, and each exchange its own (gp-x2, 2026-10-11).
    """
    meta = msg.get("metadata")
    tid = meta.get("turn_exchange_id") if isinstance(meta, dict) else None
    return tid if isinstance(tid, str) and tid else None


def _final_answer(msg):
    # The answer the owner reads: the assistant message that ends the turn
    # and is addressed to everyone. Reasoning, commentary and tool calls end
    # no turn (end_turn false or null) or go to a tool. Measured 2026-10-13
    # (gpt-6-thinking): the app can add a second such message to the same
    # exchange, marked hidden from the conversation and carrying
    # author.metadata.real_author; the owner does not see it, so it is not
    # the answer.
    meta = msg.get("metadata")
    hidden = (isinstance(meta, dict)
              and meta.get("is_visually_hidden_from_conversation") is True)
    return (msg["author"]["role"] == "assistant" and msg["end_turn"] is True
            and msg["recipient"] == "all" and msg["channel"] in ("final", None)
            and not hidden)


def selected_turns(graph):
    """The selected branch as turns. (turns, error).

    A turn is a user message and what follows it up to the next one. Nothing
    but a system message may come before the first prompt, every prompt has a
    turn_exchange_id, no such id occurs in two turns, and the last turn is
    settled (_turn); anything else is an error, never a part.
    """
    path, err = conversation_path(graph, leaf=True)
    if err:
        return None, err
    return _path_turns(path)


def _path_turns(path, followed=False):
    """selected_turns() of a branch already read: root first. (turns, error).

    `followed` says a later prompt follows the branch's last turn, which is
    then over like every earlier one.
    """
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
    """One turn from its messages, the prompt first. (turn, error).

    Its answer is the texts of its visible final messages, joined. A turn a
    later prompt follows is `over`. Otherwise it is settled when its last
    visible final message is finished_successfully with no local.handoff call
    after it, or, with no visible final message, when it holds a generated
    image with no such call after it; no other message's status matters.
    """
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
    # A node's author role, or None: read only to find where a turn starts.
    msg = node.get("message")
    author = msg.get("author") if isinstance(msg, dict) else None
    return author.get("role") if isinstance(author, dict) else None


def path_through_prompt(path, own):
    """Cut before the next prompt, retaining the saved prefix and own turn."""
    users = [n for n, node in enumerate(path) if _role(node) == "user"]
    end = users[own + 1] if len(users) > own + 1 else len(path)
    return path[:end]


def send_turn(graph):
    """The send's own turn: the first prompt on the selected branch and its
    answer. (turn, prompts, error); prompts counts the user messages on the
    branch.

    Measured 2026-10-13: the owner's own app shows the same account's
    conversations live, and a prompt typed there was added to a just-sent
    conversation before the send's check had a finished snapshot. No message
    field told it from the send's prompt; only branch order did. So the
    send's turn is the first: the branch up to the next user message is
    checked as selected_turns() checks a whole branch, and what follows is
    the owner's and is neither counted nor validated here (a fetch still
    validates and returns all of it). A later prompt that carries the send's
    own turn_exchange_id would make the send's turn ambiguous, so it is an
    error.
    """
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
    # _path_turns found every message of the turn shaped.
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
    """The full graph of `conv`, read between two brackets. (graph, error, why).

    The graph is returned with an error too when it was read but the
    brackets did not prove it (the stream open, or the conversation moved),
    for a caller deciding whether to wait; only a graph with no error is a
    snapshot. `why` names the failure's kind, never an id or a text, so it
    can go to stderr.
    """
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
    """Hold the issued record's lock: a check and its write are one step."""
    os.makedirs(os.path.dirname(ISSUED_PATH), exist_ok=True)
    with open(ISSUED_PATH + ".lock", "a+") as handle:
        exclusive_lock(handle)
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def durable_json(path, value):
    """Atomic private state, including file and directory persistence."""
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
    """Read under issued_lock; corrupt state refuses mutation, never resets it."""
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
            # A record of an outcome no longer written is left unread: this
            # state keeps no compatibility (docs/specs/code-audit.md).
            if row["outcome"] in ATTEMPT_OUTCOMES:
                rows.append(row)
    return rows


def file_refusal(path):
    """Why --file `path` cannot be sent, or None. No type is refused."""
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
    """What an attempt records of a file it sends."""
    digest, size = hashlib.sha256(), 0
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
            size += len(block)
    return {"name": os.path.basename(path), "size": size,
            "sha256": digest.hexdigest()}


def begin_attempt(clock, prompt, conv=None):
    """Record this operation before allocation, independently of older attempts."""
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
    """Persist the exact UTF-8 draft and its receipt before any replacement."""
    path = attempt_file(clock.attempt_id) + ".composer.txt"
    data = text.encode("utf-8")
    # Exclusive creation prevents a second insertion from overwriting the copy.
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
        # Includes cdp.SendDeadline. A copy no receipt names could never be
        # found or reported: remove it; a recorded one is reported (NEXT).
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
    """finish_attempt in what the send left of its original deadline `end`."""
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
    """The exit for a click step refused before its click: busy (6) when
    the instance awaits its restart (click_once), as a claim refused for
    that reports it, else a pre-click refusal (8). A reply whose typed text
    is not proven taken back reports that composer (8) instead (run_reply)."""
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
    # A send in another window here, claimed alongside this one, may have
    # ended with its click uncertain since: no click on that instance until
    # its restart clears the draft (_restart_pending).
    pending = (_restart_pending(clock.port)
               if getattr(clock, "port", None) in MANAGED_PORTS else None)
    if pending:
        clock.restart_pending = True
        return False, pending
    if not clock.reply:
        if not arm_issue_observer(ws, token):
            return False, "the send's completion observer could not be armed"
        clock.issue_token = token
    # Commit the conservative state before entering the remote evaluation.
    # The send's deadline still bounds this file I/O (SendClock.bounded).
    try:
        _mark_click(clock)
        update_attempt(clock, click="maybe", outcome="click_unknown",
                       composer="uncertain")
        clock.click = "maybe"
        clock.composer = "uncertain"
        clock.click_called = True
    except BaseException:
        # click_send never ran: the record goes, as for a refused click.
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
    """The append-only legacy JSONL format; malformed lines are ignored."""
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
    """Why `conv` may not be fetched, read or shown, or None when it may."""
    if conv in issued_ids():
        return None
    return (f"conversation {conv} was not issued by this script; fetch, read "
            f"and show take only an id a send printed on stdout")


def issued_record(conv):
    """Latest proof for this conversation, including its saved branch."""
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
    """The selected ancestry, including all messages, without child lists.

    Appending a turn changes the previous leaf's children, but must leave
    every earlier message and parent link untouched (history_saved says
    which of a message's fields count). Registration may name a
    current_node which is not yet a leaf, as stored_prompt allows.
    """
    path, err = conversation_path(graph)
    return (None, err) if err else ([{k: node[k] for k in ("id", "parent", "message")}
                                    for node in path], None)


# The fields of a saved message that must stay as saved. metadata and
# update_time are the server's to rewrite (citations, finish details, a
# timestamp settling); an owner's edit or regenerate changes the id or the
# content (orchestrator's ruling after loop round 20, findings 20:2, 20:4).
HISTORY_KEPT = ("id", "author", "content", "status")


def content_digest(msg):
    """The sha256 of a message's content, as saved in place of the content:
    a proof saved earlier carries `content_sha256` already."""
    if "content_sha256" in msg and "content" not in msg:
        return msg["content_sha256"]
    return prompt_digest(json.dumps(msg.get("content"), sort_keys=True,
                                    ensure_ascii=False))


def history_saved(path):
    """`path` as its proof is saved: each node's id and parent link, and its
    message's id, author role, status and content digest. Nothing else of a
    message is compared (HISTORY_KEPT), so nothing else is written, and a
    proof stays a few hundred bytes a turn whatever the prompts' size
    (finding 29:3)."""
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
    """`path` holds the saved `before` unchanged, as history_saved compares
    it, and may continue after it."""
    return (len(path) >= len(before)
            and history_saved(path[:len(before)]) == history_saved(before))


def replied_file(conv):
    """Left when a reply's user message is saved (save_reply_snapshot):
    saved user turns may be the owner's own."""
    return history_file(conv)[:-len(".json")] + ".replied"


def replied(conv):
    """True once a reply may have continued `conv` (its mark is there), False
    when no mark is, None when that cannot be told. Only the mark decides:
    an unreadable history proof says nothing about a reply (finding 16:8)."""
    try:
        os.stat(replied_file(conv))
    except FileNotFoundError:
        return False
    except OSError:
        return None
    return True


# remember_history's error when the proof was proven but not written: the
# conversation is not contradicted, so it is unsettled, never refused.
PROOF_UNSAVED = "the conversation proof could not be saved"
# Its error when the saved proof could not be read: that contradicts
# nothing either, so after a send or a registered reply it is unsettled.
PROOF_UNREAD = "the saved conversation proof could not be read"


def proof_unread(err):
    """Whether remember_history's error is a local file that was not read."""
    return bool(err) and err.startswith(PROOF_UNREAD)


def proof_unwritten(err):
    """Whether remember_history's error is local (unsaved or unread)."""
    return bool(err) and (err.startswith(PROOF_UNSAVED) or proof_unread(err))


def remember_history(conv, graph, own_turn=False):
    """Save a proven extension, never replace earlier messages.

    New sends pin their prompt digest at issuance. A fetch supplies the
    first history proof for older issued records. A reply refreshes the
    snapshot itself (save_reply_snapshot), without this comparison.

    `own_turn` is a send's check: the proof stops before the branch's second
    prompt, since turns after the send's own are the owner's (send_turn).
    """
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
                # A send's own proof stops at its turn; a fetch between its
                # click and this check can have saved past it already
                # (finding 14:6). That proof covers this one: keep it.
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


# What the new-chat check must read, each field with the one value an empty
# new chat shows. A field the query does not return, or returns with another
# type, refuses the send like a wrong value: the proof is these values seen,
# never an error or a gap read as "nothing there" (finding 4:2).
NEW_CHAT_STATE = {"composer": True, "temporary": False, "user_turns": 0,
                  "assistant_turns": 0, "last_turn": None, "generating": False}
GUARD = "window.__chatgptAppSendGuard"
SEND_EVERY_S = 0.5           # between looks for an enabled send button
SEND_WAIT_SAID_S = 60        # between stderr lines while that wait goes on
# Seconds of a send's deadline kept to take the prompt back when no send
# button was enabled in time (at most a quarter of what is left).
CLICK_RESERVE_S = 10
# How long a page's send record lives unless a waiting click step renews it.
GUARD_LIFE_MS = 60000
# The prompt goes into the page whole, as a string literal inside one
# Runtime.evaluate message, once per send step; only the insertion's pastes
# inside the page split it (PASTE_CHUNK). Chromium's
# DevTools server reads at most 100 MiB per WebSocket message
# (kReceiveBufferSizeForDevTools, content/browser/devtools/
# devtools_http_handler.cc) and closes the connection on a larger one. Read
# from Chromium's source, not measured on the app (2026-10-13).
CDP_MESSAGE_MAX = 100 * 1024 * 1024
# What a step's own body adds to the message prompt_refusal() builds without
# it; the largest body, the insertion's, is under 1 KiB.
STEP_BODY_ROOM = 64 * 1024
# The most UTF-16 code units one paste hands the composer. The app's paste
# handler offers a text/plain paste of 5000 units or more to its pasted-text
# handlers, and the ChatGPT composer's handler turns it into a "Pasted text"
# file attachment instead of composer text (26.1007.30912 bundle,
# 2026-10-13), so the insertion pastes the prompt in pieces below that.
PASTE_CHUNK = 4000


def _js_snapshot():
    """A function expression: the route, the sidebar's current row and the
    NEW_CHAT_STATE fields, read at once and returned as one JSON string, so
    two of them compare equal only if nothing they read changed."""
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
    """The one arming/replacement/expiry protocol; callers supply readiness proof."""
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
    """Read one snapshot and, only if it is an empty new chat, arm the send.

    One evaluation. Arming is setting the per-send document token: a record
    on this document's window holding `token` and the snapshot it was armed
    on. Every later step of the send runs only in an evaluation that finds
    that record and the page still reading as that snapshot (_js_send_step),
    so a document that replaced this one, which holds no record, is never
    focused, typed into or sent from (d-ah-20261011-112436). The rule is
    new_chat_refusal()'s, applied here as well so that a page that is no
    new chat is never armed at all: the route exactly MAIN_URL, no current
    sidebar row, and every NEW_CHAT_STATE field present with its value.
    The record removes itself after a minute, so a run that dies cannot
    leave it on the owner's window.
    """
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


# The composer lists each attached file at once with one remove button under
# [data-composer-attachments], and shows a progressbar there while it uploads
# (measured 2026-12-04; "<name> を削除" on a document, "<name> を削除する" on an
# image).
ATTACHMENTS = "[data-composer-attachments]"
REMOVE_LABEL = r"/を削除(する)?$|^Remove\b/i"
# Where the app shows why it refused a file (measured 2026-12-04, an empty
# one: 「ファイルは空です」).
APP_ALERTS = '.alert-root, [role="alert"]'
# Functions expressions over composer `e`: its remove buttons, and whether
# an upload is in progress.
LISTED_JS = """(e => [...(e?.closest('form')?.querySelector('%s')
  ?.querySelectorAll('button') || [])].filter(b =>
  %s.test(b.getAttribute('aria-label') || '')))""" % (ATTACHMENTS, REMOVE_LABEL)
UPLOADING_JS = """(e => !!e?.closest('form')
  ?.querySelector('%s [role="progressbar"]'))""" % ATTACHMENTS
# A function expression: composer `e`'s text, as _js_send_step describes it.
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
    """One step of a send, checked and done in one evaluation.

    In the same JavaScript task, before `body` runs, `proof()` must find:
    this document holding the record armed with `token` (a replaced document
    holds none), the snapshot reading exactly as it did when armed, and the
    composer `e` still this document's composer. Otherwise nothing is done
    but removing the record, and the composer is not touched. `body` sees
    the composer as `e`; `proof()` to prove all that again later in the
    task, as after a focus whose handlers may have navigated; `text()` for
    the composer's text, its paragraphs joined by newlines, as the prompt's
    lines were inserted (a `<br>` that ends its paragraph only holds an
    empty line open: the browser's own right after an insertion, and
    ProseMirror's trailing break once it has rendered). A ProseMirror widget
    decoration (`.ProseMirror-widget`, which ProseMirror puts on every widget
    it renders) is no part of the composer's document and is read as
    nothing: on 26.1007.30912 the app can show its message prediction as one,
    with text, inside the empty paragraph of an empty composer
    (ui-contract.md). A node view, a mention chip among them, is document
    and is read; `drop()` to remove
    the record; `listed()`, the composer's remove buttons, one per attached
    file, and `uploading()`; `PROMPT`, this send's prompt; `select()` to select the
    composer's contents; `held(whole)` to read the live selection; `clear()`
    to delete the composer's contents; and returns through `out()`.

    Any action that can run the page's handlers is followed, in the same
    task, by the full proof before anything else is written or deleted
    (finding 8:1). `e.focus()` runs the focus handlers, so the insert step
    calls proof() after it. Selecting into an editable element that has no
    focus focuses it (MDN, Selection and input focus), so addRange runs the
    focus handlers too: `select()` returns proof() taken right after its
    addRange, and `clear()` deletes only if that proof holds and the
    composer's text is then exactly PROMPT. No selection-free way exists to
    delete through the editor, so the cleanup re-proves rather than avoids
    the selection.

    A handler run by the selection can also move the selection itself, to
    another editor on the same page, and leave the composer and the snapshot
    as they were (finding 9:2); execCommand edits wherever the selection is.
    So immediately before each edit (the insertion's paste, and each
    execCommand), after every action that runs handlers and in the same
    evaluation, `held()` reads the live Selection:
    exactly one range, its anchor and its focus both inside the proven
    composer `e`, and for a deletion or a replacement of held text
    (`held(true)`) nothing of the composer but the editor's filler outside
    either end of the range. Otherwise the
    step writes and deletes nothing and refuses ('not selected'). After the
    command the step reads the composer again and reports whether it holds
    what it should: the prompt after an insertion, nothing after a deletion
    ('not taken', 'not cleared'). Handlers that run inside the paste or
    execCommand itself, and the send button's click, cannot be proved
    against from the same evaluation. Between paste pieces the step proves
    the page and selection again before another edit; after the final edit
    it only reads and refuses (ui-contract.md, Composer and guarded
    interaction).
    """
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
    """Remove the record armed with `token`, for the one case the step that
    refused could not: an evaluation whose answer never came back. Best
    effort: an answer that does not come back here is left to the record's
    own timer, and so is a connection dropped at the deadline."""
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
# A reply's step proves an issued conversation, not an empty new chat, so
# its refusals name that conversation (finding 28:5).
REPLY_STEP_REFUSALS = dict(
    SEND_STEP_REFUSALS,
    changed=("the page is no longer the issued conversation the reply armed "
             "on"),
    **{"not empty": "the conversation's composer differs from the text approved for insertion"})
LOST = "the page's answer to the send step was lost"


def _js_abandon(token, prompt, files=False):
    """The step after a step whose answer was lost, or that refused: if the
    page is still the one armed and the composer holds exactly `prompt`,
    empty it; remove the record either way. Anything else in the composer is
    left as it is, and so is the prompt when the proof or the selection after
    the selection fails (clear()). It answers `cleared`, and `why` when it
    did not. With `files`, a composer proven to hold the prompt or nothing
    has its listed files removed too."""
    return _js_send_step(token, "send_guard_abandon", prompt, r"""
      const kept = text() === PROMPT ? clear()
        : text() ? 'not the prompt' : 'empty';
      if (%s && (!kept || kept === 'empty') && !proof())
        listed().forEach(b => b.click());
      drop(); return out({ok: true, cleared: !kept, why: kept});"""
                         % json.dumps(files))


def _abandon(ws, token, prompt):
    """Best effort before a click, when an insertion answer was lost or raised:
    _js_abandon, then the bare removal, then the record's own timer. On a
    connection dropped at the send's deadline neither is started: the
    record's timer removes it."""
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
    """Run one send step. (its result, None, False), (its answer, why, False)
    or (None, why, lost).

    Fail closed: an answer that is missing, unreadable or not this step's,
    or an evaluation that raised (a TimeoutError among them), is a refusal
    like any other, never taken as done (findings 6:2, 7:4); `lost` says so,
    since the step may then have done its work. Only a lost insertion may
    attempt guarded cleanup (_abandon); a lost click is observed without cleanup.
    """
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
    """What a running send's page shows, for `agent.py look`; None when it
    cannot be read. Reads the DOM only: no focus, selection, event or write.

    A file's status text is that of the `[role="status"]` elements in the
    largest part of the attachment list holding that file's remove button
    alone; any other status in the composer's form is `other_status`."""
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
    """What the composer lists, read without writing; None when unreadable.

    `same` says this document is still the one files were moved into under
    `moved`; `alerts` the app's alerts shown since that move."""
    try:
        raw = ws.evaluate(r"""(() => {
          const e = document.querySelector(%s);
          return JSON.stringify({composer_look: true, composer: !!e,
            listed: %s(e).length, uploading: %s(e),
            same: window.__chatgptAppFilesMoved === %s,
            alerts: [...document.querySelectorAll(%s)]
              .filter(a => !a.__chatgptAppSeen)
              .map(a => (a.innerText || '').trim().slice(0, 200)).filter(Boolean)});
        })()""" % (json.dumps(COMPOSER), LISTED_JS, UPLOADING_JS,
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
    """Put `paths` on an input element that is in no document (DevTools
    DOM.setFileInputFiles), then move them to the composer form's file input
    that takes every type, in one proven step. None, or why not."""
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


# Between looks at the composer while files upload; how long the composer may
# list fewer files than given before the app has refused one (an upload took
# 2 to 3 s, over 60 s under the request limit; measured 2026-12-04).
ATTACH_EVERY_S = 0.5
ATTACH_SHORT_S = 10
# Seconds of a send's deadline kept to take a refused attach back.
ATTACH_RESERVE_S = 10


def attach_files(ws, token, prompt, clock, arm, refusals=SEND_STEP_REFUSALS):
    """The composer's files, once the prompt's text is in it: remove what an
    earlier send left, move this send's files there and wait until they are
    listed and uploaded (rows T1 to T9 of the Spec's table).

    (token, None) when the send is ready to click, the token armed anew by
    `arm` after files; (token, why) when it is refused. `clock.moved` is how
    many files the composer may hold because of this send.
    """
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
        if seen["listed"] == count and not seen["uploading"]:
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
            why = "the send's deadline passed while the files uploaded"
            break
        pause(ATTACH_EVERY_S)
    if shown:
        why += f"; the app showed: {' / '.join(shown)}"
    return token, why


def retract(ws, token, prompt, clock, arm):
    """After a refusal before the click: take the prompt, and the files this
    send put in, out of the composer. True only when the composer is then
    proven to hold neither the prompt nor any file. `arm` arms anew: `token`
    may have expired."""
    disarm_guard(ws, token)
    if late() or getattr(ws, "timed_out", False):
        return False
    token, refusal = arm()
    if refusal:
        return False
    seen = composer_look(ws)
    # More files than the send moved there are not all the send's.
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
    """Why snapshot `seen` is not an empty new chat, or None when it is.

    Fail closed: the page must be seen to be an empty new chat, every field
    present (NEW_CHAT_STATE): no conversation row highlighted in the
    sidebar, the route exactly the new-chat page (a conversation route opens
    before its turns render, so an empty page on one is still an existing
    conversation), a composer, no turns, nothing generating, and not a
    temporary chat, which would never get an id.
    """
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


REGISTER_WAIT_S = 10          # how long a click is given to show it sent
REGISTER_EVERY_S = 0.5


def send_registered(ws):
    """True once the page shows that the click sent the prompt, False while
    it answers without showing that, None when it cannot be read.

    A turn, an answer or a reply generating, or a current sidebar row where
    the new chat had none: since 26.1007.30912 a send first opens a row keyed
    by the app's local id, and its turns render later, so the row is often
    the first sign (the owner's send of 2026-10-11 had a row and no turn two
    seconds after its click). A route that moved without a row, as to
    another conversation whose turns have not rendered, is no sign: the
    retry's check refuses that page. One evaluation reads the snapshot; one
    that cannot be read is no sign either, and says so (None). The page
    proves a turn exists, never that its text is the prompt: that is the
    stored conversation's check (issue()).
    """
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
    """send_registered(), asked until it holds or `wait_s` has passed, or
    the send's deadline did. True, or the last read's answer: False when the
    page answered without the sign, None when it could not be read.

    With `token`, a new send's click-bound stream identity (observed_issue)
    is registration too: the server named a conversation for this click's
    own outgoing message, so the wait ends True and the UI interval never
    delays its check."""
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
    """Prove the page an empty new chat and arm the send on that proof.

    (token, None), or (None, why the page may not take a send). Asked right
    before every insertion of the prompt, a retry's included. Route, sidebar
    row and page state are one snapshot from one evaluation (finding 5:1),
    and the same evaluation sets the send's document token only if that
    snapshot is an empty new chat, so a page that is not one holds nothing.
    """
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


# The reply guard's refusal when the page's last rendered user turn is not
# the current graph's last user message.
REPLY_TURN_NOT_ISSUED = ("the page's last rendered user turn is not the "
                         "conversation's current last prompt (by message "
                         "id)")


def arm_reply_guard(ws, conv, last_user_id, anywhere=False):
    """Bind this document to the current last user message read from the app.

    Rendered Markdown can differ from stored text, so use the message id.
    `anywhere` allows guarded take-back if later turns appeared meanwhile.
    No saved branch or preceding assistant message is compared.
    """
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


# Tries the check gives an owner's later turn that keeps the conversation
# open, at SNAPSHOT_EVERY_S apart: about 15 minutes.
OWNER_TURN_TRIES = 450
SNAPSHOT_EVERY_S = 2
# While the reply is still being written (an answer after local.handoff, an
# image being made), the gap between checks doubles up to this: the app
# limits how often an account may read a conversation (HTTP 429).
SNAPSHOT_MAX_S = 30


def still_writing(why, err):
    """Whether a snapshot failed only because the reply is not over yet."""
    return bool(err) and (pending_turn(err) or (why or "").startswith("stream "))


# A send's settled snapshot whose proof could not be written is unsettled
# (fetch later); one that was read and contradicts the proof is refused.
PROOF_NOT_SAVED = "its history proof was not saved"
PROOF_REFUSED = "its history proof was refused"


def checked_snapshot(ws, conv, policy, **proof_options):
    """Bracketed read, policy validation, then persist; never save an invalid read.

    Returns (turn, prompt_count, error, read_kind, proof_failed). A policy may
    inspect an incomplete graph for budgeting, but only a valid bracket and
    policy authorize saving. remember_history verifies exact digests and prefix.
    """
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
    """The send's own turn from one finished snapshot. (turn, prompts, error).

    The page can show a reply settled before the server reports the stream
    COMPLETE and the answer finished, so a send's check asks more than once;
    the last error is the one reported. A try that fails while the graph it
    read already shows the send's turn finished and a later prompt after it
    is waiting for the owner's turn, not the send's: it counts against
    `owner_tries` rather than `tries`, so an owner's turn still being
    written delays the check without refusing it, and is still bounded.

    A try that finds the reply still being written (still_writing) counts
    against neither: it is waited for until the send's deadline, at a gap
    that doubles up to SNAPSHOT_MAX_S.

    Measured 2026-10-13: a snapshot did not pass for about 37 s after the
    send's reply had settled, and why was not recorded. Each try's kind of
    failure (_snapshot's `why`, or the send's turn failing its check) is now
    counted and written to stderr whenever the first try did not pass: no
    id, no text.
    """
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
    """The first prompt stored on `conv`'s selected branch.
    (text, number of files, error).

    One read of the full graph, with no brackets: a reply may still be
    written, so the stream status and the answer are not asked for. The
    mapping must be one whole tree (_tree_error) and current_node one of
    its nodes; the branch is its parent links to the root, as
    conversation_path() reads it but without requiring current_node to be a
    leaf, which a reply still being written is not measured to keep. The
    first user message on that branch, past the root and system messages,
    must be shaped as measured (_message), finished_successfully and hold
    text parts; it is the send's own prompt, since turns after it are the
    owner's (send_turn).
    """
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
    """Check that `conv` stores this send's prompt and record its id.
    None, or (exit, refusal).

    d-ah-20261016-114849: a send's id is issued at registration, once the
    first prompt the conversation stores (stored_prompt) is exactly the
    prompt this send typed, whether or not the reply has settled; the
    session then waits for the reply by fetching, not the owner. The exit
    is 9 for a stored text mismatch or an already issued id, and 5 while
    this click's stored prompt could not be read: the outcome is unknown, and the
    send asks again within its deadline (d-ah-20261015-133924).

    The proof is the conversation's own graph, not the rendered page, which
    holds only a few turns (finding 3:2), and the id must be one this script
    never issued. A send into an existing conversation would put the typed
    prompt after another one, not first, and the issued record and the
    new-chat check refuse that too. No normalisation is applied (finding
    4:3): _send_input trims the input's ends as the app does before typing;
    any difference from that typed text, whitespace included, refuses.
    `message_id` binds the first stored user message to the outgoing request;
    the window's row and route are not consulted, so a stale one cannot
    contradict or replace the stream's conversation. The
    record's lock is held across the issued check and the write, so two
    sends cannot both issue one id.
    """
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
        # From the append's open through its write, close and lock release,
        # expiry cannot prove that no record was written. Both timeout
        # handlers must retain that uncertainty before any of that I/O.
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


# How often a send asks for its conversation's stored first prompt between
# the registration and the issuance.
ISSUE_EVERY_S = 3


def arm_issue_observer(ws, token):
    """Observe this click's native completion, before the click can happen.

    Request.streamPost is the app's stream reader, above the shared HTTP
    gate. Its callback sees native stream events that CDP Network cannot.
    Keep only the outgoing user message id and the response's server id;
    never retain resume tokens, headers or the stream's other contents.
    The request's text is not compared here: the stored first prompt is,
    in issue(), so a click that stored other text ends 9, not 5
    (d-ah-20261015-133924). A page or listing that cannot be read is
    False, so the send refuses before its click (exit 8), as for an
    unsupported observer; the command's deadline still propagates.
    """
    try:
        urls = getattr(ws, "_app_chunk_urls", None) or _app_chunks(ws)
        ws._app_chunk_urls = urls
        return ws.evaluate(ISSUE_OBSERVER_JS % json.dumps({
            "urls": urls, "token": token})) is True
    except TimeoutError:
        raise  # the command's deadline, not an observer failure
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
    """No row/route fallback: only the stream bound to this guarded click.

    (conv, message_id), (None, None) when the observer holds no usable
    identity, or None when the page could not be read at all.
    """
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
        # The legacy issued ledger is already durable (or this is an issued reply).
        # Mark before output so an interrupted flush never triggers a second print.
        clock.printed_id = conv
        clock.left = _run_prompt.left = "issued"
        print(conv, flush=True)


def await_issue(ws, prompt, port, target_id, clock):
    """issue(), asked until it decides or the send's deadline passes.
    (conv, None) once issued, or (conv or None, (exit, refusal)).

    The completion stream supplies the server id for the outgoing user
    message observed after this guarded click. The graph must store that
    message as its first user message, and its exact text must match before
    issuance. Sidebar rows and routes are never candidates. While the
    stream or stored prompt cannot be read, ask every ISSUE_EVERY_S. A page that shows the
    app's attestation challenge ends it: (conv, (1, ATTESTATION_TEXT)).
    """
    conv, message = None, None
    refused = (5, "the conversation has no saved id, so its stored prompt "
                  "could not be read")
    while not late() and not getattr(ws, "timed_out", False):
        # An unreadable page keeps the identity already bound; a read that
        # finds none (or a conflict) clears it.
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
    """True when this send's reply is the app's attestation challenge page."""
    try:
        return (new_reply(read_state(ws), 0)
                and ATTESTATION_TEXT in last_assistant_text(ws))
    except OSError:
        return False


# A fetch's pace: one bracketed snapshot (five reads) every FETCH_EVERY_S
# while the reply is still being written, inside its --timeout.
FETCH_EVERY_S = 30


def fetch_history_turns(graph):
    turns, err = selected_turns(graph)
    return turns, None, err


# Seconds of a read's time kept for printing it: files are saved until then.
PRINT_RESERVE_S = 10


def save_files(ws, conv, turns):
    """conversation_files.deliver() for a fetch's turns, in what is left of
    the read's time."""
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
    """An issued conversation as one finished snapshot.
    (result, error, port, target_id, unsettled).

    The conversation is read by its id through the app's request service
    (_snapshot) in a worker window, never the viewer, and the window is not
    navigated: what it shows is not the source. Every turn on the selected
    branch is returned, the owner's later ones included
    (d-ah-20261010-160723); a conversation that cannot be proven complete,
    unchanged across the read and finished is an error, never a part.

    d-ah-20261016-114849: an id is issued before its reply settles, so the
    fetch asks again every FETCH_EVERY_S while the reply is still being
    written or the conversation moved during the read, until `timeout`
    seconds of reading have passed. All reads share app_get's retry count,
    backoff and Retry-After schedule. Rate limiting ends with no snapshot
    and its own CLI outcome. Otherwise `unsettled` is True with the last
    reason: the reply
    is not proven settled, which is neither a refusal nor a reply. A graph
    that is not one whole tree, or a request service that failed in a way
    app_get does not retry, ends the fetch at once (`unsettled` False).
    So does a settled conversation continued by a registered reply that
    contradicts its saved history, with
    `fetch_conversation.refused` set (d-ah-20261013-210432, superseded by d-ah-20261019-215321,
    itself by d-ah-20261203-135445, partly by d-ah-20261203-224914). A saved proof
    or reply mark that cannot be read ends it too, with
    `fetch_conversation.unread` set: nothing is contradicted, so it is not a
    refusal (findings 34:2, 38:3).

    With `files`, the files of a snapshot that is returned are saved and each
    turn's user_files and assistant_files hold their entries (save_files).
    """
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
                            # A local file fault contradicts nothing, so
                            # it is no refusal; but the continued branch
                            # is unproven, so nothing is printed (34:2).
                            fetch_conversation.unread = True
                            return None, err, scan, target.get("id"), False
                        if (err and not err.startswith(PROOF_UNSAVED)
                                and replied(conv) is not False):
                            # A continued conversation that contradicts
                            # its saved proof: asking again cannot help.
                            fetch_conversation.refused = True
                            return None, err, scan, target.get("id"), False
                        if err and err.startswith(PROOF_UNSAVED):
                            print(f"chatgpt-app: {err}, so fetch again "
                                  f"to refresh the snapshot", file=sys.stderr)
                        elif proof_unread(err):
                            # A local file fault, no refusal (35:2).
                            print(f"chatgpt-app: {err}, so report it to the "
                                  f"owner",
                                  file=sys.stderr)
                        elif err:
                            # Another fetch never replaces that proof.
                            print(f"chatgpt-app: {err}", file=sys.stderr)
                        # A conversation never replied to returns as it
                        # stands, the owner's own edits included.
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
                return None, (f"conversation {conv} was not returned: HTTP 429 "
                              "blocked conversation reading until the deadline"), \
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
    """True when selected_turns() refused a branch whose last reply is still
    being written."""
    return err.endswith(UNSETTLED)


def read_conversation(conv, reader=None):
    """The latest reply of an issued conversation as the viewer shows it.

    Plain `read` is what is on screen: the conversation is opened in the
    viewer and the last rendered answer is taken, then the viewer is put
    back. It is not a snapshot; `read --all` and `fetch` are
    (_snapshot, selected_turns).
    """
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
    # The owner may be reading the viewer: whatever it showed is put back
    # once the text is taken, and a reply still being written there is not
    # navigated away from at all.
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
    # A reload of the visible viewer once came back blank and a second one
    # recovered it (measured 2026-10-03), hence the second try.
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
    """The last answered turn as the page renders it, as a plain tree
    (render_check.js_rendered_tree), or None. Reads; changes nothing."""
    raw = ws.evaluate(render_check.js_rendered_tree(
        TURN, ASSISTANT_BLOCK, PROGRESS_TONE))
    try:
        return json.loads(raw) if isinstance(raw, str) else None
    except ValueError:
        return None


def check_rendering(conv, port=PORT, pinned=False, wait=DEFAULT_WAIT,
                    max_instances=DEFAULT_MAX_INSTANCES):
    """The last turn's markdown against the viewer's rendering. (result, error).

    Types and sends nothing, but its fetches save or extend the history
    proof, as a fetch does. The markdown comes from a
    fetch's snapshot, the rendering from the viewer as plain `read` opens it,
    and a second snapshot after the rendering must end in the same last turn,
    field for field (ids, text, update_time) and with as many turns, so the
    source did not change under the check. The rendering must carry the fetched answer's message id
    (render_check.js_rendered_tree's `message_ids`), so it is that answer's
    rendering and not another turn's; a rendering that carries none is
    refused rather than compared.
    """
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
    """`read --all`'s text: every turn under headings a reply cannot fake,
    each side's files under its text."""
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
    """Exit 3 if the window shows a login prompt instead of a composer."""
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
    """Bytes of the Runtime.evaluate message carrying `step`, as cdp.WS.cmd
    encodes it."""
    message = json.dumps({"id": 0, "method": "Runtime.evaluate", "params": {
        "expression": step, "returnByValue": True, "awaitPromise": True,
        "userGesture": True}})
    return len(message.encode())


def prompt_refusal(prompt):
    """Why `prompt` cannot be inserted whole, or None.

    Each send step carries the whole prompt in one CDP message, so the
    message a step sends must fit what the DevTools server reads
    (CDP_MESSAGE_MAX). Measured here as cdp.WS.cmd encodes it, escapes and
    all: a character outside ASCII travels as a `\\uXXXX` escape inside the
    expression, seven bytes. A prompt that does not fit is refused before
    any instance is claimed; it is never cut to fit (2026-10-13).
    """
    size = step_message_size(
        _js_send_step("0" * 16, "send_guard_insert", prompt, "")) + STEP_BODY_ROOM
    if size <= CDP_MESSAGE_MAX:
        return None
    return (f"the prompt is {len(prompt.encode())} bytes, and each step "
            f"that inserts or sends it would be one CDP message of about "
            f"{size} bytes, above the {CDP_MESSAGE_MAX} a DevTools server "
            f"reads; the prompt is never cut, so nothing was sent")


def read_prompt_file(path):
    """(prompt, None) from `path`, '-' for stdin, or (None, why).

    Decode the bytes exactly, a trailing newline included. _send_input then
    trims the ends as the app does, before insertion; issue() compares the
    stored prompt with that sent text with no normalisation. The bytes must
    be UTF-8, and there must be some.
    """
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


# ECMAScript WhiteSpace (including Unicode Zs) and LineTerminator, used by
# String.prototype.trim, https://tc39.es/ecma262/#sec-string.prototype.trim.
# str.strip() without this set also removes U+0085 and U+001C-U+001F, and
# does not remove U+FEFF. All members here are one UTF-16 unit.
JS_TRIM = (" \t\n\v\f\r\u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005"
           "\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000\ufeff")


def trim_prompt(prompt):
    """Match the app's prompt.trim() before insertion; report counts only.

    The resulting text is what every insertion and stored-text proof takes.
    Internal whitespace is never changed; issue() never normalises storage.
    """
    trimmed = prompt.strip(JS_TRIM)
    removed = len(prompt) - len(trimmed)
    if removed:
        leading = len(prompt) - len(prompt.lstrip(JS_TRIM))
        print(f"chatgpt-app: trimmed {leading} leading and "
              f"{removed - leading} trailing whitespace characters", file=sys.stderr)
    return trimmed


def read_composer(ws, token):
    """(text, None), (None, a proof failure's why) or (None, None).

    Read without focus, selection or cleanup, even if the answer is lost."""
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
    """Save held managed-composer text, then paste over its full selection.

    The read is guarded but never cleans up: an unreadable or unsaved draft
    must remain untouched, including when it equals the requested prompt.
    Before replacement, the private UTF-8 copy and its attempt receipt must
    both be durable. Focus and selection then re-prove the document, exact
    saved text and full-content range in the same evaluation as the paste.
    A changed draft refuses rather than replacing text that was not saved.

    The selection and the paste are one evaluation with a wait between them,
    since the app appends a paste made in the task that selected; after the
    wait the document, the held text and the selection are proven again
    immediately before the paste.

    Pasting uses PASTE_CHUNK UTF-16 units without splitting surrogate pairs,
    so the app's plain-text paste handler does not create an attachment.
    Between pieces the document and live selection are checked again. Exact
    readback of the whole prompt is required, as is the later pre-click check.
    """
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
            # The page moved before the read: the same refusal as before saving.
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
            # The saved draft travels in the insert step's message too.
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
                # Exception messages (notably encoding errors) can contain text.
                return untouched("earlier composer text could not be saved; nothing replaced",
                                 "composer_save")
        clock.insertion_started = True
    # A saved draft equal to the prompt reads the same whether or not a lost
    # paste ran, so nothing may take it back as this attempt's text.
    draft_is_prompt = bool(saved) and earlier == prompt
    got, why, lost = _send_step(ws, token, prompt, "send_guard_insert", body,
                                refusals, abandon=not draft_is_prompt)
    if lost and draft_is_prompt:
        clock.preserve_composer = True
    kept = bool(got and got.get("untouched") is True)
    if saved and not kept:
        # Reported even when the step then refused: the paste may have begun.
        done = "replaced" if why is None else "may have partly replaced"
        print(f"chatgpt-app: {done} {len(earlier)} characters of earlier composer "
              f"text, saved to {saved}", file=sys.stderr)
    if why and clock is not None and kept:
        # Nothing was pasted: whatever the composer holds is left as it is,
        # never taken back as this attempt's, and never wiped by a restart.
        clock.insertion_started = False
        clock.preserve_composer = True
        if why == refusals["not empty"]:
            clock.composer_refusal = "composer_changed"
            set_outcome(reason="composer_changed", composer="uncertain")
    if why:
        return False, f"{why} before the prompt was typed"
    return True, None


def click_send(ws, token, prompt, clock, refusals=SEND_STEP_REFUSALS, files=0):
    """Click the send button, in one checked step. (sent, why).

    `sent` is True, False when nothing was sent, or None when a step's
    answer was lost and its click may have happened (finding 7:4). Each look
    proves the document, the empty new chat and the composer again in the
    same evaluation that clicks, and clicks only if the mode button reads
    ChatGPT, the composer's text is exactly the prompt
    (d-ah-20261011-121027), it lists `files` files and no upload is in
    progress; the click removes the record in that evaluation too. The button
    can stay disabled while the app works on what was typed or attached, so
    this looks every SEND_EVERY_S until it clicks or the send's deadline
    comes (docs/specs/chatgpt-send.md), renewing the page's record each time.
    There is no Enter fallback, since a key could only be pressed after a
    check in another round trip. A refusal sends nothing and leaves the
    composer for the caller to take back (retract).
    """
    started = time.monotonic()
    end = clock.deadline - min(CLICK_RESERVE_S, remaining(clock.deadline) / 4)
    said, waiting = started, False
    while True:
        if waiting:
            pause(SEND_EVERY_S)
        if late() or waiting and time.monotonic() >= end:
            # No step is outstanding and none clicked: nothing was sent.
            return False, (f"the send's deadline passed before the click: "
                           f"{refusals['no button']} in "
                           f"{time.monotonic() - started:.0f} s of looking")
        if waiting and clock.port in MANAGED_PORTS:
            # As click_once asked before the first look.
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
          if (uploading()) return stop('uploading');
          const form = e.closest('form') || document;
          const b = [...form.querySelectorAll('button')]
            .find(b => /%s/.test(b.getAttribute('aria-label') || ''));
          if (!b || b.disabled) {
            clearTimeout(g.timer);
            g.timer = setTimeout(() => { if (%s === g) delete %s; }, %d);
            return out({ok: true, sent: false,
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
        if got.get("visibility") and (got["visibility"] == "hidden") != clock.hidden:
            observe_page(ws, clock, tries=1, waiting="send button")
        if time.monotonic() - said >= SEND_WAIT_SAID_S:
            said = time.monotonic()
            print(f"chatgpt-app: still waiting for an enabled send button "
                  f"({said - started:.0f} s)", file=sys.stderr)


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


# Seconds of a send's deadline kept, past the wait for the picker, to report
# that the effort cannot be set.
PICKER_RESERVE_S = 10


def wait_for_picker(ws):
    """While the app loads, the model picker's button is disabled (7.1 s in
    one run, 2026-12-04): wait for it, until the send's deadline."""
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
    """Move the effort slider to `level`. True once the composer reports it.

    DOM only, like the rest: the picker opens in the claimed window, the
    slider takes arrow keys, and the menu closes again. Never past 極高. A
    level the slider has no stop for is not stepped toward;
    `ensure_effort.offered` lists the levels it has stops for, None when it
    could not be read.
    """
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
    """Why a send could not set `level`, naming the levels the slider offers."""
    offered = getattr(ensure_effort, "offered", None)
    why = ("the effort slider could not be read" if offered is None
           else f"the slider offers {', '.join(offered)}")
    return (f"could not set effort to {level} (the window is at "
            f"{read_state(ws).get('effort')}; {why}); nothing was sent. "
            f"--effort takes a level the slider offers, and keep runs at "
            f"whatever the picker holds.")


def verify_effort(ws, level, clock):
    # Recording never decides the send: a failed write is only reported.
    # The send's deadline passing in it is not a failed write; its stage
    # reports that (timed_out), as before any record was written. keep never
    # needed this read, so a page that cannot answer it records null.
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
    """The model the picker has checked, or None. Opens the menu and closes it.

    Only the claimed window is touched, and only through the DOM, so this
    does not activate the native window.
    """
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


# Reads, two seconds apart, of an idle page without answer text.
QUIET_READS = 8


def poll_reply(ws, base_assistant, timeout, base_turn=None, deadline=None):
    """Wait for the reply after `base_assistant` turns, settle when finished.

    Settled means: a new assistant turn exists, nothing is generating (no stop
    button), nothing is animated, and the text has been identical on three
    consecutive reads. A reasoning model can sit for minutes with the stop
    button visible and no text; that is patience, not a stall. A turn may
    hold no answer text at all, as one that only makes an image (measured
    2026-12-04), so a page that generates nothing and shows no text for
    QUIET_READS reads in a row is settled too, with "". Whether the reply
    is over is then the conversation's snapshot's to say.

    `deadline` (monotonic), when given, ends the wait in place of `timeout`.
    """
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


def inspect_attempt(identity):
    with issued_lock():
        with open(attempt_file(identity), encoding="utf-8") as handle:
            return json.load(handle)


def classify_ui_failure(state, phase):
    """Map observed UI/proof conditions; phase never implies a click."""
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
    """A busy window, or an instance waiting for its restart (claim)."""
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


# The words that are subcommands taking no file ('reply' takes them).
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
        # The owner's temporary stop for every session: nothing reaches the app.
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
    # Flags are read wherever they appear, so `up --port 9335` and
    # `--port 9335 up` mean the same thing; what is left is the subcommand or
    # the prompt.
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
        # The issued id alone selects the conversation (finding 36:2): the
        # refusal names the selector flags given, not the word reply.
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
            # A never-issued id is first a wrong id (finding 21:4), and may
            # be a new send's unquoted prompt whose first word is reply (12:5).
            report_error(f"{refusal}", file=sys.stderr)
            set_outcome(reason="reply_word")
            return 10
    if files and args and args[0] in SUBCOMMANDS:
        print(f"--file belongs to a send or reply, not to {args[0]}",
              file=sys.stderr)
        set_outcome(reason="file")
        return 2
    if prompt_file is not None and args and not (replying and len(args) == 2):
        # Exactly one source: the file is the prompt, so anything left is a
        # second prompt or a subcommand that takes none.
        # A reply's extra argument follows its id, not the word reply (34:3).
        extra = args[2] if replying else args[0]
        print(f"--prompt-file gives the send its prompt, so {extra!r} "
              f"cannot also be given", file=sys.stderr)
        set_outcome(reason="prompt_source")
        return 2
    if args and args[0] == "reap":
        return reap()
    if args and args[0] in ("fetch", "read", "show", "render-check"):
        # The id is the only selector: no window, and for fetch no --all.
        # --meta is written by a send and a read only; fetch and show refuse
        # it rather than accept a path they never write.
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
        # fetch and read --all are one snapshot, asked for until the reply
        # settles or --timeout passes (fetch_conversation); a reply still
        # being written by then prints nothing and exits 11. HTTP 429
        # blocking the read exits 12; other inspection failures exit 1
        # (d-ah-20261010-212954,
        # d-ah-20261016-114849).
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
        # A managed port comes up only on its own home (up_managed); its
        # profile is never handed to a hand launch, and a bare `up` grows a
        # managed instance rather than giving the owner's app a debug port.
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
            # A dead port is not an outage: claim() spreads a prompt over any
            # live instance, so a caller who reads this one port and stops has
            # been misled by us. Name the instances that ARE up.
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
    # Count from main's entry, including prompt loading and window discovery.
    clock = SendClock(timeout, started)
    inherited = os.environ.get("CHATGPT_APP_INVOCATION_DEADLINE")
    if inherited is not None:
        inherited = float(inherited)
        if not math.isfinite(inherited):
            raise ValueError("invalid invocation deadline")
        # Interpreter startup is charged too; this input can only shorten a run.
        clock.deadline = min(clock.deadline, inherited)
    main.clock = clock
    clock.files = [os.path.abspath(path) for path in files]
    clock.stage = "input" if prompt_file is not None else "claim"
    # The attempt record's final write takes the end of the original
    # deadline, after the send's own alarm is off: inside it, every lock
    # wait and write after expiry is interrupted.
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
                # Printed at issuance; the reply had not settled.
                if clock.reported_timeout:
                    return 11
                return timed_out(clock, "issued", clock.port)
            if clock.printed_id:
                # Even bounded()'s final _left() is after the result: expiry
                # here cannot turn an issued, printed id into a failed send.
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
    """All send work, from its prompt source through optional showing."""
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
        # A reply's prompt follows its id (finding 40:4).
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
        # The window id says which instance it is on; the caller need not.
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
        clock.rc = rc  # main's finalize_attempt records it
    if target is None:
        return rc
    # The id went to stdout at issuance (run_prompt), before the reply.
    conv = target.get("conversation_id")
    if show_after and rc == 0 and conv:
        # Only an issued id whose reply settled is shown; a window is never
        # rediscovered. The id
        # is the result, so no failure of showing may cost it: wait_signed_in
        # ends with sys.exit on a viewer without a composer
        # (d-ah-20261014-183707).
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
    # _send started the detached idle reaper. Shutdown is left to it:
    # endpoint reads and process teardown must not extend this send's return.
    if rc == 0 and conv:
        cdp._left()
    return rc


def _send(clock, port, window, wait, max_instances, pinned, prompt, timeout,
          meta_path, effort, reply_id=None):
    """main's claim and run_prompt, inside the send's deadline. (rc, target),
    target None when nothing more is to be done.

    One send, never repeated (test-reset-design.md 4.4): a reply that is the
    app's attestation challenge retires that managed instance when the
    caller named no place, so the next send starts on a fresh one, but this
    prompt is not sent again (d-ah-20261016-114849)."""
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
    # The windows the claim passed over for their mode button, a Work
    # window's access reason among them.
    for seen in claim.passed_pages.values():
        record_page(clock, seen)
    clock.port = target.get("port", port)
    clock.target_id = target.get("id")
    update_attempt(clock, port=clock.port, target_id=clock.target_id)
    try:
        if reply_id:
            # A conversation can be open in several windows or instances.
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
        # The page as the send left it, a refusal's among them.
        if not ui_late(ws):
            record_page(clock, read_page(ws), exit_code=rc)
    finally:
        # With the alarm held off, so a deadline cannot skip the release.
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
        # Preserve held text left untouched or unsaved. Other failed insertions
        # retain the existing new-chat cleanup through a fresh start.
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
    """Refresh fetch's compatible snapshot without comparing earlier messages."""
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
    """Read the current last user node, without consulting saved conversation state."""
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
    """Prove the newly stored last user message exactly, without re-clicking."""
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
                    # Save through the exact user node just proven, not a later turn.
                    end = next((i for i, n in enumerate(path) if n["id"] == msg["id"]), None)
                    if end is None:
                        return 11, "the sent user message moved before snapshot saving"
                    err = save_reply_snapshot(conv, path[:end + 1])
                    return (11, err) if err else None
        pause(ISSUE_EVERY_S)
    return 5, "the new last user message could not be proven before the deadline"


# Said after a refusal between insertion and click whose take-back was not
# proven: the composer may still hold the reply; later operations save it first.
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
    """Continue the issued conversation as it is now, with one possible click.

    As run_prompt's, a stage that meets the deadline exits 5 (timed_out)
    naming that stage and what had been sent, and nothing more is asked of
    the page: no take-back, no second click (finding 27:2)."""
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
    # The navigation boots the page again, and a workspace account's policy
    # modal can come up over it as over a new window (finding 17:8).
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
    # Opening the conversation loaded the page again: no effort is set on one
    # that came back without ChatGPT.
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
        # The page may still be inserting: no take-back is tried.
        return timed_out(clock, "typed", where)
    if refusal and not clock.insertion_started:
        report_error(f"{refusal}; nothing typed or sent", file=sys.stderr)
        return 8
    if refusal:
        # A refused insertion can leave part of the text in this existing
        # conversation's composer. Keep the existing guarded take-back.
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
    # Refresh the document guard immediately before the single possible click.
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
        # A step refused before its click ('changed', 'gone', 'no composer',
        # 'not the prompt') leaves the typed reply in this existing
        # conversation's composer: take it back as after any refusal past the
        # insertion (finding 29:2).
        taken = cleanup_reply(ws, conv, token, prompt, last_user_id, clock)
        report_error(f"{refusal}; {'nothing sent' if taken else REPLY_LEFT}",
              file=sys.stderr)
        if not taken:
            set_outcome(reason="composer", composer="uncertain")
            return 8
        return _refused_click(clock)
    if ui_late(ws):
        # Never clicked again: an answer the deadline cut off may have been
        # a click, so observation is the only remaining action.
        return timed_out(clock, "maybe", where)
    # True and unknown clicks both go to the graph. Existing rendered turns
    # cannot be evidence that this reply registered. Never reinsert or click
    # again, even if the page answers without the new turn.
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
    """Check the sent exchange in a finished graph, independently of its prefix.

    An incomplete snapshot that already holds the finished sent exchange and
    a later owner prompt uses the separate owner-turn budget, as for a send.
    It may determine the wait budget, but only a finished snapshot is saved.
    """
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
    """Run one reserved send in a claimed window, with one possible click.
    Print the id at exact stored-prompt issuance and then prove completion.
    The original SendClock, its attempt reserved, bounds every stage and all output."""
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
    """run_prompt's stages. A call that meets the deadline raises
    TimeoutError, or is caught on the way as an answer that never came
    (_send_step); either way the stage's own check reports it. What had
    been sent by then is kept on _run_prompt.left (the phase keys)."""
    where = target.get("port", port)
    clock.left = _run_prompt.left = "nothing"

    refusal = stage_boundary(ws, clock, "prepare")
    if refusal:
        report_error(f"{refusal}; nothing was sent", file=sys.stderr)
        return 8
    if read_state(ws).get("policy"):
        dismiss_policy(ws)
    wait_signed_in(ws, port=where)
    # Set per run, not trusted from the last one: the slider is the owner's
    # too, and they may have moved it since.
    # Enforced, not attempted: a run at an effort nobody asked for is a
    # different measurement, and nothing has been sent yet, so failing here
    # costs nothing. --effort keep is how a caller opts out.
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

    # A non-rendered page is not evidence that the click failed. Its own
    # completion stream and server graph can still establish registration.
    clock.left = _run_prompt.left = "sent" if seen else "maybe"
    enter_stage(ws, clock, "check")
    # d-ah-20261016-114849: issued at registration, once the stored first
    # prompt is the one typed; the reply is waited for afterwards.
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
    """The shared issuance, output, reply wait and metadata for both sends."""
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
                # The picker's checked radio, read before the send. "最新"
                # (latest) is the app's own auto choice, not a pinned model.
                "model": model,
                "effort": before.get("effort"),
                "settled": settled,
                # Which instance answered, not which one was asked for:
                # a claim may land on a managed instance nobody named.
                "port": where,
                "target_id": target.get("id"),
                "conversation_id": conv,
            }, handle, ensure_ascii=False)

    write_meta(False)
    # The reads that report a reply still arriving come after the wait, so
    # the wait ends a little before the deadline to leave them room.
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
        # The page can settle before the server reports the stream COMPLETE
        # and the answer finished; the same snapshot a fetch reads decides.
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
                # Read and contradicting the proof, as a reply's refusal: not
                # unsettled, and a later fetch cannot settle it (finding 23:4).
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
# Seconds of the deadline kept back from the reply's wait for the reads that
# report a reply still arriving (at most half of what is left).
REPORT_RESERVE_S = 3


# The flags that used to put a prompt where no new id could be proved.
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
    """Print a command's own ERROR line; run adds a generic one only without it."""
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
    """One classification for durable finalization and the CLI exception boundary."""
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
    """Keep terminal diagnostics nonblocking; attempt writes stay inside main's deadline."""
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
            # Registration already proved the reply in its durable, previously
            # issued conversation; do not start disk writes after unwinding.
            with send_output(clock):
                print_stored_id(clock)
    clock = getattr(main, "clock", None)
    try:
        with send_output(clock):
            # What failed and its next step on one line (docs/specs/error-text.md item 2).
            failed = (diagnostic or EXIT_MEANING.get(rc, f"command exited {rc}")
                      if diagnostic or rc and not getattr(main, "outcome", {}).get("error_reported") else None)
            step = (format_outcome(rc, **outcome_context(rc))
                    if rc or getattr(main, "outcome", {}).get("reason") == "show" else None)
            if failed:
                print(f"ERROR: {failed}" + (f", so {step}" if step else ""), file=sys.stderr)
            elif step:
                print(f"NEXT: {step}", file=sys.stderr)
    except cdp.SendDeadline:
        # A stalled pipe cannot extend the operation or trigger disk cleanup.
        rc = (TIMED_OUT_EXIT.get(clock.left, 5) if clock else
              fetch_timeout_code() if getattr(main, "outcome", {}).get("phase") == "fetch" else 5)
    return rc


if __name__ == "__main__":
    sys.exit(run())
