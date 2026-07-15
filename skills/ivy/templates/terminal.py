"""In-process PTY 端末 transport ── tmux を退役させる(2026-07-15)。

真実(process と scrollback)は host が持つ、という orca 由来の原則はそのまま。変えたのは
その真実の置き場所だけ: tmux session → この module の TerminalSession。tmux attach を挟むと
実測 0.29 MB/s(burst で詰まる ~255x の隘路)なので、PTY を自前で持って ring と send-queue を
直に回す。

所有範囲はここまで ── PTY の生死・ring・credit つき配送。HTTP/WebSocket の framing・JSON・
auth は呼び手(ivy-serve.py)の持ち物で、こちらは触らない。呼び手は接続スレッドから
attach/input/ack/resize/detach を叩き、send_cb で1フレーム書く。

OUTPUT frame = 8byte big-endian u64 startOffset + 生ペイロード。startOffset は payload 先頭
バイトの累積 offset ── client はこれを憶えて再接続時に hello_through として返す。ring から
溢れていれば needs_reset が立ち、呼び手が {"t":"reset"} を先に送ってから ring 全部を流す。
"""

import os
import pty
import fcntl
import struct
import signal
import termios
import threading
import collections

CHUNK = 32 * 1024            # PTY 1回読みの上限
RING_MAX = 1024 * 1024       # 直近 1MiB だけ持つ(再接続の replay 元)
QUEUE_MAX = 512 * 1024       # attach 中だけ使う送信キュー
CREDIT = 512 * 1024          # 未 ack でこれ以上先へ進まない(client を溺れさせない)


class _ByteQueue:
    """バイト量で上限を持つ FIFO。queue.Queue は件数上限なので 32KiB と 1B が同じ重さになる。"""

    def __init__(self, limit):
        self.limit = limit
        self._q = collections.deque()
        self._n = 0
        self._cv = threading.Condition()

    def put(self, chunk, timeout=None):
        """満杯なら timeout まで待つ。入れられたら True、諦めたら False(呼び手が再判断する)。"""
        with self._cv:
            if self._n and self._n + len(chunk) > self.limit:
                if not self._cv.wait_for(
                        lambda: not self._n or self._n + len(chunk) <= self.limit, timeout):
                    return False
            self._q.append(chunk)
            self._n += len(chunk)
            self._cv.notify_all()
            return True

    def get(self, timeout=None):
        with self._cv:
            if not self._q and not self._cv.wait_for(lambda: bool(self._q), timeout):
                return None
            chunk = self._q.popleft()
            self._n -= len(chunk)
            self._cv.notify_all()
            return chunk

    def wake(self):
        with self._cv:
            self._cv.notify_all()


class Attachment:
    """今この session を見ている唯一の client。張り替えるたび generation が上がる。"""

    def __init__(self, generation, send_cb, replay, replay_start, needs_reset):
        self.generation = generation
        self.send_cb = send_cb
        self.needs_reset = needs_reset
        self.closed = False
        self.replay = replay
        self.sent_offset = replay_start
        self.acked_offset = replay_start
        self.q = _ByteQueue(QUEUE_MAX)
        self.cond = threading.Condition()
        self.thread: "threading.Thread | None" = None


class TerminalSession:
    def __init__(self, name, pid, master, argv):
        self.name = name
        self.pid = pid
        self.master = master
        self.argv = argv
        self.lock = threading.Lock()
        self.total_out = 0                    # PTY から読んだ累積バイト(u64)
        self.ring = collections.deque()
        self.ring_bytes = 0
        self.att = None
        self.generation = 0
        self.alive = True
        self.exit_code = None
        self.reader: "threading.Thread | None" = None
        self.waiter: "threading.Thread | None" = None

    @property
    def ring_start(self):
        return self.total_out - self.ring_bytes

    def live(self):
        return self.alive


def _child_setup(slave):
    """fork 後の子側。setsid で新 session を作り TIOCSCTTY で PTY を制御端末にする ──
    これを踏まないと job control が効かず、Ctrl-C が前面プロセスへ届かない。"""
    os.setsid()
    fcntl.ioctl(slave, termios.TIOCSCTTY, 0)
    for fd in (0, 1, 2):
        os.dup2(slave, fd)
    if slave > 2:
        os.close(slave)


def _set_winsize(fd, cols, rows):
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))


class TerminalManager:
    def __init__(self):
        self._lock = threading.Lock()
        self._sessions = {}
        self._closing = False

    # ── lifecycle ────────────────────────────────────────────────────────
    def create(self, name, argv, env=None, cwd=None, on_exit=None, cols=200, rows=50):
        """name の端末を冪等に確保する。生きていれば張り替えず返し、死んでいれば作り直す。"""
        with self._lock:
            if self._closing:
                raise RuntimeError("manager is shutting down")
            sess = self._sessions.get(name)
            if sess is not None:
                if sess.alive:
                    return sess
                self._sessions.pop(name, None)

        master, slave = pty.openpty()
        _set_winsize(master, cols, rows)
        child_env = dict(os.environ)
        child_env.update(env or {})
        child_env.setdefault("TERM", "xterm-256color")

        pid = os.fork()
        if pid == 0:
            try:
                os.close(master)
                _child_setup(slave)
                if cwd:
                    os.chdir(cwd)
                os.execvpe(argv[0], list(argv), child_env)
            except BaseException:
                os._exit(127)
        os.close(slave)

        sess = TerminalSession(name, pid, master, list(argv))
        with self._lock:
            self._sessions[name] = sess
        sess.reader = threading.Thread(target=self._read_loop, args=(sess,),
                                       name=f"ivy-pty-{name}", daemon=True)
        sess.waiter = threading.Thread(target=self._wait_loop, args=(sess, on_exit),
                                       name=f"ivy-wait-{name}", daemon=True)
        sess.reader.start()
        sess.waiter.start()
        return sess

    def get(self, name):
        with self._lock:
            return self._sessions.get(name)

    def live_names(self):
        with self._lock:
            return [n for n, s in self._sessions.items() if s.alive]

    # ── PTY → ring → send-queue ──────────────────────────────────────────
    def _read_loop(self, sess):
        while True:
            try:
                data = os.read(sess.master, CHUNK)
            except OSError:
                break
            if not data:
                break
            with sess.lock:
                sess.ring.append(data)
                sess.ring_bytes += len(data)
                while sess.ring_bytes > RING_MAX:
                    sess.ring_bytes -= len(sess.ring.popleft())
                sess.total_out += len(data)
                att = sess.att
            if att is None:
                continue
            # attach 中でも client が死んだ socket を掴んだままなら永久に待たない ──
            # closed を見張りながら小刻みに置きにいく。
            while not att.closed:
                if att.q.put(data, timeout=0.25):
                    break

    def _wait_loop(self, sess, on_exit):
        try:
            _, status = os.waitpid(sess.pid, 0)
            code = os.waitstatus_to_exitcode(status)
        except (ChildProcessError, OSError):
            code = -1
        sess.exit_code = code
        sess.alive = False
        att = sess.att
        if att is not None:
            att.q.wake()
            with att.cond:
                att.cond.notify_all()
        if on_exit is not None:
            try:
                on_exit(sess.name, code)
            except Exception:
                pass

    # ── attach / 配送 ────────────────────────────────────────────────────
    def attach(self, name, send_cb, hello_through=0, reset_cb=None):
        """唯一の attachment を張り替える。needs_reset が真なら、OUTPUT を1バイトも流す前に
        reset_cb() を呼ぶ(呼び手が {"t":"reset"} を送る)── sender スレッドを起こす前に同期で
        呼ぶので、reset は必ず最初の OUTPUT フレームより先に届く。返り値の .needs_reset でも判る。"""
        sess = self.get(name)
        if sess is None:
            return None
        with self._lock:
            if self._closing:
                return None

        prev = sess.att
        if prev is not None:
            self._close_att(prev)

        # ring の切り出しと att の据え付けを1つの lock 下でやる ── ここが割れると replay と
        # live stream の境目でバイトが重複/欠落する。
        with sess.lock:
            ring_start = sess.ring_start
            needs_reset = hello_through < ring_start
            replay_from = ring_start if needs_reset else min(hello_through, sess.total_out)
            if replay_from >= sess.total_out:
                replay = b""
                replay_from = sess.total_out
            else:
                replay = b"".join(sess.ring)[replay_from - ring_start:]
            sess.generation += 1
            att = Attachment(sess.generation, send_cb, replay, replay_from, needs_reset)
            sess.att = att

        if needs_reset and reset_cb is not None:
            try:
                reset_cb()          # sender を起こす前に ── reset は最初の OUTPUT より必ず先
            except Exception:
                pass
        att.thread = threading.Thread(target=self._send_loop, args=(att,),
                                      name=f"ivy-send-{name}-{att.generation}", daemon=True)
        att.thread.start()
        return att

    def _send_one(self, att, payload):
        """credit が空くまで待ってから 1 フレーム送る。send_cb は blocking なので lock は手放す。"""
        with att.cond:
            while not att.closed and (att.sent_offset - att.acked_offset) >= CREDIT:
                att.cond.wait(0.25)
            if att.closed:
                return False
            start = att.sent_offset
        try:
            att.send_cb(struct.pack(">Q", start) + payload)
        except Exception:
            att.closed = True
            return False
        with att.cond:
            att.sent_offset += len(payload)
            att.cond.notify_all()
        return True

    def _send_loop(self, att):
        buf, att.replay = att.replay, b""
        for i in range(0, len(buf), CHUNK):
            if not self._send_one(att, buf[i:i + CHUNK]):
                return
        while not att.closed:
            chunk = att.q.get(timeout=0.25)
            if chunk is None:
                continue
            if not self._send_one(att, chunk):
                return

    def ack(self, name, through):
        """client が受け取った累積 offset。credit を解放して sender を進ませる。"""
        sess = self.get(name)
        att = sess.att if sess else None
        if att is None:
            return
        with att.cond:
            if through > att.acked_offset:
                att.acked_offset = through
            att.cond.notify_all()

    def _close_att(self, att):
        att.closed = True
        att.q.wake()
        with att.cond:
            att.cond.notify_all()

    def detach(self, name, generation):
        """世代が合う時だけ剥がす。古い socket の後始末が現行の client を落とさないための境目。"""
        sess = self.get(name)
        if sess is None:
            return
        att = sess.att
        if att is None or att.generation != generation:
            return
        self._close_att(att)
        with sess.lock:
            if sess.att is att:
                sess.att = None      # reader は ring だけ回す

    # ── client → PTY ─────────────────────────────────────────────────────
    def input(self, name, data, generation=None):
        """generation を渡すと世代 fence が効く(古い socket の打鍵は捨てる)。"""
        sess = self.get(name)
        if sess is None or not sess.alive:
            return
        if generation is not None and generation != sess.generation:
            return
        try:
            os.write(sess.master, data)
        except OSError:
            pass

    def resize(self, name, cols, rows):
        sess = self.get(name)
        if sess is None or not sess.alive:
            return
        try:
            _set_winsize(sess.master, cols, rows)
        except OSError:
            pass

    # ── shutdown ─────────────────────────────────────────────────────────
    def shutdown(self, grace=1.5):
        """2段階: 新規 attach を止めて client を剥がし、SIGHUP→SIGTERM、待って残党を SIGKILL。"""
        with self._lock:
            self._closing = True
            sessions = list(self._sessions.values())

        for sess in sessions:
            att = sess.att
            if att is not None:
                self._close_att(att)
                sess.att = None

        for sess in sessions:
            if not sess.alive:
                continue
            for sig in (signal.SIGHUP, signal.SIGTERM):
                try:
                    os.killpg(os.getpgid(sess.pid), sig)
                except OSError:
                    break

        deadline = threading.Event()
        deadline.wait(grace)

        for sess in sessions:
            if sess.alive:
                try:
                    os.killpg(os.getpgid(sess.pid), signal.SIGKILL)
                except OSError:
                    pass
            try:
                os.close(sess.master)     # reader を EOF で落とす
            except OSError:
                pass

        for sess in sessions:
            for t in (sess.waiter, sess.reader):
                if t is not None and t.is_alive():
                    t.join(timeout=2.0)
        with self._lock:
            self._sessions.clear()
