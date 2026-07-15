#!/usr/bin/env python3
"""templates/terminal.py の自己検証。`python3 skills/ivy/tests/terminal_selftest.py` で走り、
pass=0 / fail=非0。tmux 退役の根拠になる throughput を実測して出す(旧 tmux attach 経路 = 0.29 MB/s)。

1. throughput+credit ── 100MB を PTY 越しに流し、credit window が守られているか
2. ring replay    ── detach 後の再 attach で ring が正しい framing で返るか
3. generation fence ── 古い世代の input が捨てられるか
"""

import os
import sys
import time
import struct
import tempfile
import threading

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "templates"))

from terminal import TerminalManager, CREDIT, CHUNK   # noqa: E402

FAIL = []


def check(cond, msg):
    print(("  ok   " if cond else "  FAIL ") + msg)
    if not cond:
        FAIL.append(msg)


def wait_for(pred, timeout, what):
    end = time.time() + timeout
    while time.time() < end:
        if pred():
            return True
        time.sleep(0.01)
    FAIL.append("timeout: " + what)
    print("  FAIL timeout: " + what)
    return False


def test_throughput():
    print("[1] throughput + credit window")
    size = 100 * 1024 * 1024
    fd, path = tempfile.mkstemp(prefix="ivy-selftest-", suffix=".bin")
    try:
        block = b"x" * (1024 * 1024)
        with os.fdopen(fd, "wb") as f:
            for _ in range(size // len(block)):
                f.write(block)

        mgr = TerminalManager()
        got = {"n": 0, "max_unacked": 0, "done": False}
        lock = threading.Lock()

        def send_cb(frame):
            off = struct.unpack(">Q", frame[:8])[0]
            payload = frame[8:]
            with lock:
                # このフレームを送り終えた時点の 送信済み - ack 済み。ack は直後に打つので
                # window を超えないはず。got["n"] は ack 済み累積と同じ値。
                got["max_unacked"] = max(got["max_unacked"], off + len(payload) - got["n"])
                got["n"] += len(payload)
                total = got["n"]
                if b"IVY_SELFTEST_DONE" in payload:
                    got["done"] = True
            mgr.ack("bench", total)

        mgr.create("bench", ["/bin/sh", "-c", "cat %s; printf IVY_SELFTEST_DONE" % path])
        t0 = time.time()
        mgr.attach("bench", send_cb, hello_through=0)
        ok = wait_for(lambda: got["done"], 120, "sentinel IVY_SELFTEST_DONE")
        dt = time.time() - t0

        check(got["n"] >= size, "full payload delivered (%d >= %d)" % (got["n"], size))
        check(got["max_unacked"] <= CREDIT + CHUNK,
              "max unacked %d <= credit+chunk %d" % (got["max_unacked"], CREDIT + CHUNK))
        if ok and dt > 0:
            print("       throughput: %.1f MB/s (%d MB in %.2fs)" % (got["n"] / dt / 1e6, got["n"] // (1 << 20), dt))
        mgr.shutdown()
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def test_replay_and_fence():
    print("[2] ring replay")
    mgr = TerminalManager()
    seen = {"buf": b"", "frames": 0, "bad": 0}
    lock = threading.Lock()

    def collect(frame):
        off = struct.unpack(">Q", frame[:8])[0]
        with lock:
            if len(frame) < 8 or off != len(seen["buf"]):
                seen["bad"] += 1        # 1本目は offset 0 から、以降は連続しているはず
            seen["buf"] += frame[8:]
            seen["frames"] += 1

    mgr.create("replay", ["/bin/sh", "-c", "cat"])   # 打った物をそのまま吐く
    att1 = mgr.attach("replay", lambda _f: None, hello_through=0)
    assert att1 is not None, "attach returned None for a live session"
    for _ in range(3):
        mgr.input("replay", b"hello world\n")
    sess = mgr.get("replay")
    assert sess is not None, "get returned None for a live session"
    # tty echo と cat の再出力は非同期に届く ── バイト数の閾値で測ると 6 本揃う前に detach して
    # しまう。出力が 0.3s 静定するまで待って「全部読み終えた」ことを確かめてから切る。
    def quiesced():
        a = sess.total_out
        time.sleep(0.3)
        return a > 0 and sess.total_out == a
    wait_for(quiesced, 5, "output quiesced")
    produced = sess.total_out

    mgr.detach("replay", att1.generation)
    att2 = mgr.attach("replay", collect, hello_through=0)
    assert att2 is not None, "re-attach returned None for a live session"
    wait_for(lambda: len(seen["buf"]) >= produced, 5, "ring replayed")

    check(seen["bad"] == 0, "framing: 8-byte offsets contiguous from 0 (%d frames)" % seen["frames"])
    # 6 = 3行 x 2 ── PTY の line discipline が打鍵をエコーし、cat がもう一度吐く。
    check(seen["buf"].count(b"hello world") == 6,
          "replayed ring holds 3 lines x (tty echo + cat) = 6 (got %d)" % seen["buf"].count(b"hello world"))
    check(att2.needs_reset is False, "hello_through=0 within ring: no reset needed")

    print("[3] generation fencing")
    check(att2.generation > att1.generation,
          "generation bumped %d -> %d" % (att1.generation, att2.generation))
    before = sess.total_out
    mgr.input("replay", b"ZOMBIE\n", generation=att1.generation)   # 古い socket の打鍵
    time.sleep(0.3)
    check(sess.total_out == before, "stale-generation input ignored (no echo, no crash)")
    mgr.input("replay", b"LIVE\n", generation=att2.generation)
    check(wait_for(lambda: b"LIVE" in seen["buf"], 5, "current-generation input still works"),
          "current-generation input delivered")
    mgr.shutdown()


if __name__ == "__main__":
    test_throughput()
    test_replay_and_fence()
    print("\n%s (%d failure%s)" % ("PASS" if not FAIL else "FAIL", len(FAIL), "" if len(FAIL) == 1 else "s"))
    sys.exit(1 if FAIL else 0)
