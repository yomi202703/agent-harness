// Apples-to-apples: measure the CURRENT ivy terminal transport (Python + tmux,
// ws://:8090/api/termws) against the de-tmux Rust WS (ws://:8770/ws) with the
// SAME node WebSocket client. Isolates the server transport (no browser/xterm
// variable). Reports bulk throughput (cat 100MB) and keystroke echo latency.
//
// Both endpoints speak binary frames: PTY bytes out, keystrokes in. The bench
// command is quote-broken (IVY''_WS_DONE) so the shell's echo of the typed line
// does not contain the sentinel; only cat's echo output does.

const BENCH_FILE = "/tmp/ivy_pty_bench.txt";
const SENTINEL = "IVY_WS_DONE";
const CMD = `cat ${BENCH_FILE}; echo IVY''_WS_DONE\n`;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const enc = new TextEncoder();
const dec = new TextDecoder("utf-8", { fatal: false });

function open(url) {
  return new Promise((res, rej) => {
    const ws = new WebSocket(url);
    ws.binaryType = "arraybuffer";
    ws.onopen = () => res(ws);
    ws.onerror = (e) => rej(new Error("ws error " + (e.message || url)));
  });
}

async function measure(url, label) {
  const ws = await open(url);
  await sleep(1000); // let shell prompt / tmux status settle

  // ---- echo latency: send one byte, time until first byte returns ----
  const echoSamples = [];
  for (let i = 0; i < 20; i++) {
    const t0 = performance.now();
    const rt = await new Promise((res) => {
      const h = () => { ws.removeEventListener("message", h); res(performance.now() - t0); };
      ws.addEventListener("message", h);
      ws.send(enc.encode("x"));
    });
    echoSamples.push(rt);
    await sleep(30);
  }
  ws.send(enc.encode("\b \b".repeat(20) + "\r")); // clear the typed x's
  await sleep(300);
  echoSamples.sort((a, b) => a - b);
  const echoMedian = echoSamples[10];

  // ---- throughput: cat the file, count bytes until sentinel ----
  let bytes = 0, t0 = 0, tl = 0, tail = "", done;
  const finished = new Promise((r) => (done = r));
  let idle = null;
  const onmsg = (ev) => {
    if (!(ev.data instanceof ArrayBuffer)) return;
    const u8 = new Uint8Array(ev.data);
    const now = performance.now();
    if (!t0) t0 = now;
    tl = now;
    bytes += u8.byteLength;
    const t = u8.length > 64 ? u8.subarray(u8.length - 64) : u8;
    tail = (tail + dec.decode(t)).slice(-96);
    if (idle) clearTimeout(idle);
    idle = setTimeout(() => done(), 3000);
    if (tail.includes(SENTINEL)) done();
  };
  ws.addEventListener("message", onmsg);
  ws.send(enc.encode(CMD));
  await finished;
  ws.removeEventListener("message", onmsg);
  if (idle) clearTimeout(idle);
  const secs = (tl - t0) / 1000;
  const mb = bytes / 1048576;
  const mbps = secs > 0 ? mb / secs : 0;
  try { ws.close(); } catch {}

  return {
    label,
    mb: +mb.toFixed(2),
    secs: +secs.toFixed(3),
    mbps: +mbps.toFixed(2),
    completedFullFile: bytes > 100 * 1048576 * 0.98,
    echoMedianMs: +echoMedian.toFixed(2),
    echoMinMs: +echoSamples[0].toFixed(2),
  };
}

const rustws = await measure("ws://localhost:8770/ws", "Rust WS (de-tmux)");
const pydirect = await measure("ws://localhost:8771/", "Python WS + direct PTY (no tmux)");
const ivy = await measure("ws://localhost:8090/api/termws?name=wsbenchcmp", "current ivy (Python+tmux)");
console.log(JSON.stringify({ rustws, pydirect, ivy }, null, 2));
