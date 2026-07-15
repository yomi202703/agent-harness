#!/usr/bin/env python3
# Third data point: Python WebSocket + DIRECT PTY (no tmux), same http.server /
# GIL model as real ivy. Isolates whether tmux or Python is the current
# bottleneck. If this is fast, the lightest fix is de-tmuxing inside ivy's
# existing Python (no new Rust process) ── best for 単体完結.
import os, pty, select, struct, threading, base64, hashlib, subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"

def ws_accept(key):
    return base64.b64encode(hashlib.sha1((key + GUID).encode()).digest()).decode()

def ws_frame(payload, opcode=0x2):
    b = bytearray([0x80 | opcode]); n = len(payload)
    if n < 126: b.append(n)
    elif n < 65536: b.append(126); b += struct.pack("!H", n)
    else: b.append(127); b += struct.pack("!Q", n)
    return bytes(b) + payload

def ws_read_frame(rf):
    h = rf.read(2)
    if len(h) < 2: return None
    opcode = h[0] & 0x0F; masked = h[1] & 0x80; ln = h[1] & 0x7F
    if ln == 126: ln = struct.unpack("!H", rf.read(2))[0]
    elif ln == 127: ln = struct.unpack("!Q", rf.read(8))[0]
    mask = rf.read(4) if masked else b"\x00\x00\x00\x00"
    data = bytearray(rf.read(ln))
    for i in range(len(data)): data[i] ^= mask[i % 4]
    return opcode, bytes(data)

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        key = self.headers.get("Sec-WebSocket-Key")
        if not key:
            self.send_response(426); self.end_headers(); return
        self.send_response_only(101)
        self.send_header("Upgrade", "websocket")
        self.send_header("Connection", "Upgrade")
        self.send_header("Sec-WebSocket-Accept", ws_accept(key))
        self.end_headers(); self.wfile.flush()
        self.close_connection = True
        master, slave = pty.openpty()
        shell = os.environ.get("SHELL", "/bin/zsh")
        proc = subprocess.Popen([shell], stdin=slave, stdout=slave, stderr=slave,
                                close_fds=True, preexec_fn=os.setsid,
                                cwd=os.environ.get("HOME", "/"))
        os.close(slave)
        lock = threading.Lock(); alive = [True]
        def send(payload, opcode=0x2):
            if not alive[0]: return
            with lock:
                try: self.wfile.write(ws_frame(payload, opcode)); self.wfile.flush()
                except Exception: alive[0] = False
        def pump():
            while alive[0]:
                try:
                    r, _, _ = select.select([master], [], [], 1.0)
                    if master in r:
                        d = os.read(master, 65536)
                        if not d: break
                        send(d)
                except OSError: break
            alive[0] = False
        threading.Thread(target=pump, daemon=True).start()
        try:
            while alive[0]:
                fr = ws_read_frame(self.rfile)
                if fr is None: break
                op, data = fr
                if op == 0x8: break
                elif op == 0x2:
                    try: os.write(master, data)
                    except OSError: break
        finally:
            alive[0] = False
            try: proc.terminate()
            except Exception: pass

if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", 8771), H).serve_forever()
