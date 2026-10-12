"""Each managed instance runs on its own CODEX_HOME, never the owner's.

The app keeps its prompt drafts, and its sign-in, in CODEX_HOME; every
process on one home shares one new-chat draft, last writer wins
(reference/ui-contract.md, the shared draft). These pin the route that keeps
a managed instance off the owner's ~/.codex: its own home per port, emptied
of drafts before every start under the allocation lock, signed in by the
owner with `signin`, and refused with that command when it is not. All with
fakes: no app, no process, no network.
"""
import fcntl
import json
import os
import stat
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import ask  # noqa: E402
import cdp  # noqa: E402

OWNER_HOME = os.path.expanduser("~/.codex")


@pytest.fixture(autouse=True)
def offline(monkeypatch, tmp_path):
    def unmocked(*args, **kwargs):
        pytest.fail("unmocked network or subprocess call")

    monkeypatch.setattr(cdp.urllib.request, "urlopen", unmocked)
    monkeypatch.setattr(cdp.socket, "create_connection", unmocked)
    monkeypatch.setattr(ask.subprocess, "run", unmocked)
    monkeypatch.setattr(ask.subprocess, "Popen", unmocked)
    monkeypatch.setattr(ask, "LOCK_DIR", str(tmp_path / "locks"))
    monkeypatch.setattr(ask, "CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setattr(ask, "ISSUED_PATH", str(tmp_path / "state" / "issued.jsonl"))
    monkeypatch.setattr(ask, "HOMES_DIR", str(tmp_path / "state" / "homes"))
    monkeypatch.setattr(ask, "start_reaper", lambda: None)
    monkeypatch.setattr(ask.time, "sleep", lambda _s: None)


DRAFT_FILES = [".codex-global-state.json", ".codex-global-state.json.bak",
               "..codex-global-state.json.tmp-1791-abc",
               "..codex-global-state.json.bak.tmp-1791-def"]
KEPT_FILES = ["auth.json", "config.toml", "installation_id", "logs_2.sqlite",
              "codex-global-state.json", ".codex-global-state.jsonl"]


def _fill(home):
    os.makedirs(home, exist_ok=True)
    for name in DRAFT_FILES + KEPT_FILES:
        with open(os.path.join(home, name), "w") as handle:
            handle.write("x")
    os.makedirs(os.path.join(home, "sqlite"), exist_ok=True)


def _alloc_held():
    """True if some open handle holds the allocation lock right now."""
    path = os.path.join(ask.LOCK_DIR, "0-allocate.lock")
    with open(path) as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return True
        fcntl.flock(handle, fcntl.LOCK_UN)
        return False


# ---- the launch ---------------------------------------------------------

def test_a_managed_launch_runs_on_its_own_home_the_way_the_app_does():
    cmd = ask.launch_command(9336, profile="/p/instance-9336", headless=True,
                             home="/h/home-9336")
    # The env goes to `open`, before the app: the app's demo route
    # (main-*.js), with the profile in CODEX_ELECTRON_USER_DATA_PATH so the
    # login shell's environment does not take CODEX_HOME back.
    app_at = cmd.index("-a")
    assert cmd[:3] == ["open", "-n", "-g"]
    assert cmd[3:app_at] == ["--env", "CODEX_HOME=/h/home-9336",
                             "--env",
                             "CODEX_ELECTRON_USER_DATA_PATH=/p/instance-9336"]
    assert "--user-data-dir=/p/instance-9336" in cmd[app_at:]
    assert "--headless=new" in cmd


def test_without_a_home_no_environment_is_set():
    # `up --profile` by hand and the viewer keep the app's own default.
    assert "--env" not in ask.launch_command(9335, profile="/tmp/p")
    assert "--env" not in ask.launch_command(9334)


def test_only_signin_launches_in_the_foreground():
    assert "-g" in ask.launch_command(9336, profile="/p", home="/h")
    assert "-g" not in ask.launch_command(9336, profile="/p", home="/h",
                                          foreground=True)


def test_homes_are_per_port_outside_the_purgeable_cache_and_not_the_owners():
    homes = {ask.managed_home(p) for p in ask.MANAGED_PORTS}
    assert len(homes) == len(ask.MANAGED_PORTS)
    for home in homes:
        assert not home.startswith(ask.CACHE_DIR)
        assert not home.startswith(OWNER_HOME)
    default = os.path.expanduser("~/.local/state/chatgpt-app/homes")
    assert "Library/Caches" not in default


# ---- the home before each start -----------------------------------------

def test_prepare_home_wipes_only_the_draft_state_and_is_owner_only(tmp_path):
    home = ask.managed_home(9336)
    _fill(home)
    os.chmod(home, 0o755)
    assert ask.prepare_home(9336) == home
    left = set(os.listdir(home))
    assert not left & set(DRAFT_FILES)
    assert left == set(KEPT_FILES) | {"sqlite"}
    for path in (ask.HOMES_DIR, home):
        assert stat.S_IMODE(os.stat(path).st_mode) == 0o700


def test_prepare_home_creates_an_empty_owner_only_home():
    home = ask.prepare_home(9337)
    assert os.listdir(home) == []
    assert stat.S_IMODE(os.stat(home).st_mode) == 0o700
    assert stat.S_IMODE(os.stat(ask.HOMES_DIR).st_mode) == 0o700


def test_prepare_home_never_follows_a_linked_home(tmp_path):
    elsewhere = tmp_path / "elsewhere"
    _fill(str(elsewhere))
    os.makedirs(ask.HOMES_DIR)
    os.symlink(elsewhere, ask.managed_home(9336))
    with pytest.raises(OSError):
        ask.prepare_home(9336)
    assert set(DRAFT_FILES) <= set(os.listdir(elsewhere))


def test_one_port_never_touches_another_ports_home():
    _fill(ask.managed_home(9337))
    ask.prepare_home(9336)
    assert set(DRAFT_FILES) <= set(os.listdir(ask.managed_home(9337)))


# ---- growth -------------------------------------------------------------

def _grow_world(monkeypatch, alive=(), in_use=(), events=None):
    events = [] if events is None else events
    monkeypatch.setattr(ask, "port_alive", lambda port=None: port in alive)
    monkeypatch.setattr(ask, "profile_in_use", lambda port: port in in_use)

    real_prepare = ask.prepare_home

    def prepare(port):
        events.append(("prepare", port, _alloc_held(),
                       ask.port_alive(port)))
        return real_prepare(port)

    def launch(port, **kw):
        events.append(("launch", port, kw))
        return True, "up"

    monkeypatch.setattr(ask, "prepare_home", prepare)
    monkeypatch.setattr(ask, "launch", launch)
    return events


def test_growth_starts_a_fresh_draft_state_on_its_own_home(monkeypatch):
    home = ask.managed_home(9336)
    _fill(home)
    events = _grow_world(monkeypatch)
    port, _msg = ask.grow(max_instances=2)
    assert port == 9336
    # Wiped under the allocation lock, with the port down, before launch.
    assert events[0] == ("prepare", 9336, True, False)
    kind, launched, kw = events[1]
    assert (kind, launched) == ("launch", 9336)
    assert kw["home"] == home and kw["headless"] is True
    assert kw["profile"] == ask.managed_profile(9336)
    assert not set(DRAFT_FILES) & set(os.listdir(home))
    assert "auth.json" in os.listdir(home), "the home's own sign-in is kept"


def test_growth_skips_a_port_still_booting_or_quitting(monkeypatch):
    _fill(ask.managed_home(9336))
    events = _grow_world(monkeypatch, in_use={9336})
    port, _msg = ask.grow(max_instances=2)
    assert port == 9337
    assert [e[1] for e in events] == [9337, 9337]
    assert set(DRAFT_FILES) <= set(os.listdir(ask.managed_home(9336)))


def test_growth_skips_a_port_the_owner_is_signing_in_on(monkeypatch):
    events = _grow_world(monkeypatch)
    lock = ask.WindowLock(9336, ask.SIGNIN)
    assert lock.acquire()
    try:
        port, _msg = ask.grow(max_instances=2)
    finally:
        lock.release()
    assert port == 9337 and events[0][1] == 9337


def test_the_owners_home_is_never_named_in_a_launch(monkeypatch):
    seen = []
    monkeypatch.setattr(ask, "port_alive", lambda port=None: False)
    monkeypatch.setattr(ask, "profile_in_use", lambda port: False)
    monkeypatch.setattr(ask, "main_target", lambda port=None: None)
    monkeypatch.setattr(ask, "app_running", lambda: True)
    monkeypatch.setattr(ask.subprocess, "run",
                        lambda cmd, **k: seen.append(cmd))
    ask.grow(max_instances=2, wait_s=0)
    assert seen and all(OWNER_HOME not in " ".join(c) for c in seen)
    assert f"CODEX_HOME={ask.managed_home(9336)}" in seen[0]


def test_profile_in_use_reads_the_exact_profile_argument(monkeypatch):
    profile = ask.managed_profile(9336)
    monkeypatch.setattr(ask, "_processes", lambda: {
        1: (0.0, f"/A/ChatGPT --user-data-dir={profile}9 --x"),
        2: (0.0, f"/A/crashpad --database={profile}/Crashpad")})
    assert not ask.profile_in_use(9336)
    monkeypatch.setattr(ask, "_processes", lambda: {
        3: (0.0, f"/A/ChatGPT --user-data-dir={profile} --remote-debugging-port=9336")})
    assert ask.profile_in_use(9336)


# ---- a home that is not signed in ---------------------------------------

class _Page:
    def __init__(self, state):
        self.state = state

    def evaluate(self, _src):
        return json.dumps(self.state)


def test_a_signed_out_managed_instance_is_refused_with_the_signin_command(
        monkeypatch, capsys):
    quit_ports = []
    monkeypatch.setattr(ask, "port_alive", lambda port=None: port == 9336)
    monkeypatch.setattr(ask, "chat_targets", lambda port: [{"id": "W1"}])
    monkeypatch.setattr(ask, "connect", lambda target: _Page(
        {"composer": False, "login": True, "picker": None}))
    monkeypatch.setattr(ask, "quit_if_free", lambda port: quit_ports.append(port))
    monkeypatch.setattr(ask, "grow", lambda *a, **k: pytest.fail("no growth"))
    monkeypatch.setattr(sys, "argv", ["ask.py", "hello"])
    assert ask.run() == 3
    err = capsys.readouterr().err
    assert "port 9336 is not signed in" in err
    assert "signin --port 9336" in err.splitlines()[-1]
    assert err.splitlines()[-1].startswith("NEXT:")
    assert quit_ports == [9336], "the useless instance is quit"


def test_a_signed_in_window_elsewhere_is_taken_over_a_signed_out_port(
        monkeypatch):
    monkeypatch.setattr(ask, "port_alive", lambda port=None: port in (9336, 9337))
    monkeypatch.setattr(ask, "chat_targets", lambda port: [{"id": f"W{port}"}])
    monkeypatch.setattr(ask, "connect", lambda target: _Page(
        {"composer": False, "login": True} if target["id"] == "W9336" else
        {"composer": True, "picker": "極高", "user_turns": 0,
         "assistant_turns": 0}))
    monkeypatch.setattr(ask, "quit_if_free", lambda port: pytest.fail("kept"))
    ws, target, lock = ask.claim(wait=0)
    try:
        assert ws is not None and target["port"] == 9337
        assert ask.claim.signed_out is None
    finally:
        lock.release()


def test_the_owners_app_on_the_login_screen_is_not_told_to_run_signin(
        monkeypatch, capsys):
    page = _Page({"composer": False, "login": True})
    with pytest.raises(SystemExit) as stop:
        ask.wait_signed_in(page, port=ask.PORT)
    assert stop.value.code == 3
    assert "signin" not in capsys.readouterr().err


def test_wait_signed_in_names_the_signin_command_on_a_managed_port(monkeypatch):
    ask.main.next_move = None
    with pytest.raises(SystemExit) as stop:
        ask.wait_signed_in(_Page({"composer": False, "login": True}), port=9337)
    assert stop.value.code == 3
    assert "signin --port 9337" in ask.main.next_move


def test_a_claim_skips_a_port_under_signin(monkeypatch):
    monkeypatch.setattr(ask, "port_alive", lambda port=None: port == 9336)
    listed = []
    monkeypatch.setattr(ask, "chat_targets",
                        lambda port: listed.append(port) or [])
    monkeypatch.setattr(ask, "grow", lambda *a, **k: (None, "at the cap"))
    monkeypatch.setattr(ask, "open_window", lambda port=None, wait_s=25: (
        None, "no"))
    lock = ask.WindowLock(9336, ask.SIGNIN)
    assert lock.acquire()
    try:
        ws, _reason, _lock = ask.claim(wait=0)
    finally:
        lock.release()
    assert ws is None and 9336 not in listed


def test_the_reaper_never_quits_a_port_under_signin(monkeypatch):
    monkeypatch.setattr(ask, "managed_ports", lambda alive_only=True: [9336])
    monkeypatch.setattr(ask, "is_managed", lambda port: True)
    monkeypatch.setattr(ask, "idle_seconds", lambda port: 10 ** 6)
    quit_ports = []
    monkeypatch.setattr(ask, "quit_if_free",
                        lambda port: quit_ports.append(port) or True)
    lock = ask.WindowLock(9336, ask.SIGNIN)
    assert lock.acquire()
    try:
        assert ask.reap_once() == []
    finally:
        lock.release()
    assert quit_ports == []
    assert ask.reap_once() == [9336]


# ---- signin, on a fake --------------------------------------------------

def _signin_world(monkeypatch, states, alive_at_start=False):
    calls = {"launch": [], "stopped": [], "prepared": []}
    seq = iter(states)
    up = {"v": alive_at_start}
    monkeypatch.setattr(ask, "port_alive", lambda port=None: up["v"])
    monkeypatch.setattr(ask, "profile_in_use", lambda port: False)

    def launch(port, **kw):
        calls["launch"].append((port, kw, _alloc_held()))
        up["v"] = True
        return True, "up"

    real_prepare = ask.prepare_home
    monkeypatch.setattr(ask, "prepare_home", lambda port: (
        calls["prepared"].append((port, _alloc_held())), real_prepare(port))[1])
    monkeypatch.setattr(ask, "launch", launch)
    monkeypatch.setattr(ask, "main_target", lambda port=None: {"id": "S1"})

    def connect(_target):
        state = next(seq, None)
        if state is None:
            up["v"] = False         # the owner quit the window
            return _Page({})
        return _Page(state)

    monkeypatch.setattr(ask, "connect", connect)
    monkeypatch.setattr(ask, "stop_instance",
                        lambda port, **k: (calls["stopped"].append(port),
                                           up.update(v=False)))
    return calls


def test_signin_opens_a_visible_instance_on_the_home_and_quits_once_signed_in(
        monkeypatch, capsys):
    calls = _signin_world(monkeypatch, [{"login": True}, {"login": True},
                                        {"composer": True}])
    assert ask.main(["signin", "--port", "9337"]) == 0
    (port, kw, held), = calls["launch"]
    assert port == 9337 and held
    assert kw["home"] == ask.managed_home(9337)
    assert kw["profile"] == ask.managed_profile(9337)
    assert kw["foreground"] is True and not kw.get("headless")
    assert calls["prepared"] == [(9337, True)]
    assert calls["stopped"] == [9337]
    assert "signed in" in capsys.readouterr().out


def test_signin_holds_its_lock_while_the_owner_signs_in(monkeypatch):
    seen = []
    calls = _signin_world(monkeypatch, [{"login": True}, {"composer": True}])
    real_read = ask.read_state
    monkeypatch.setattr(ask, "read_state", lambda ws: (
        seen.append(ask.signing_in(9336)), real_read(ws))[1])
    assert ask.signin(9336)[0] == 0
    assert seen and all(seen)
    assert not ask.signing_in(9336)
    assert calls["stopped"] == [9336]


def test_signin_reports_a_window_quit_before_signing_in(monkeypatch):
    calls = _signin_world(monkeypatch, [{"login": True}])
    rc, msg = ask.signin(9336)
    assert rc == 3 and "not signed in" in msg
    assert calls["stopped"] == []


def test_signin_refuses_a_port_that_is_up(monkeypatch):
    calls = _signin_world(monkeypatch, [], alive_at_start=True)
    rc, msg = ask.signin(9336)
    assert rc == 1 and "down --port 9336" in msg
    assert calls["launch"] == [] and calls["prepared"] == []


def test_signin_takes_only_a_managed_port(monkeypatch, capsys):
    monkeypatch.setattr(ask, "signin", lambda port: pytest.fail("not run"))
    assert ask.main(["signin"]) == 2
    assert ask.main(["signin", "--port", str(ask.PORT)]) == 2
    assert ask.main(["signin", "--port", str(ask.VIEWER_PORT)]) == 2


# ---- the refusal text ---------------------------------------------------

def test_the_not_empty_refusal_names_the_instances_own_home():
    text = ask.SEND_STEP_REFUSALS["not empty"]
    assert "CODEX_HOME" in text
    assert "every ChatGPT window on this machine shares" not in text
