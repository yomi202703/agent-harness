import "@xterm/xterm/css/xterm.css";
import { Terminal } from "@xterm/xterm";
import { FitAddon } from "@xterm/addon-fit";
import { WebglAddon } from "@xterm/addon-webgl";
import { Channel, invoke } from "@tauri-apps/api/core";

const BENCH_FILE = "/tmp/ivy_pty_bench.txt";
// Detected in the OUTPUT stream to mark end-of-cat. The command we type uses
// shell-quote breaks (IVY''_BENCH...) so the terminal's echo of the typed line
// does NOT contain this substring — only the actual `echo` output does.
const SENTINEL = "IVY_BENCH_STREAM_DONE";
const SENTINEL_CMD = "IVY''_BENCH_STREAM''_DONE";

const statusEl = document.getElementById("status");
const setStatus = (s) => (statusEl.textContent = s);
const dlog = (m) => { try { invoke("dlog", { msg: `${Date.now()} ${m}` }); } catch (_) {} };

// Distinguish "Channel genuinely slow" from "WebView throttled mid-run": log every
// visibility transition. If the page stays visible through a slow run, the slowness
// is real; if it flips hidden, the number is a throttling artifact.
document.addEventListener("visibilitychange", () =>
  dlog(`visibilitychange hidden=${document.hidden} @${Math.round(performance.now())}`)
);

const term = new Terminal({
  fontFamily: "ui-monospace, Menlo, monospace",
  fontSize: 13,
  scrollback: 1000,
  theme: { background: "#0b0e14", foreground: "#cdd6f4" },
});
const fit = new FitAddon();
term.loadAddon(fit);
term.open(document.getElementById("term"));

let webglOk = false;
try {
  term.loadAddon(new WebglAddon());
  webglOk = true;
} catch (e) { console.warn("WebGL addon failed:", e); }
fit.fit();

// ---- bench state ----
let counting = false;   // measuring a run
let render = true;      // term.write() during the run?
let bytes = 0;
let firstByteAt = 0;
let lastByteAt = 0;
let benchResolve = null;
let idleTimer = null;
let tail = "";          // rolling text tail for sentinel detection
const dec = new TextDecoder("utf-8", { fatal: false });

// ---- keystroke echo state ----
let echoWaiting = false;
let echoSentAt = 0;
let echoResolve = null;

// Binary Channel: Rust sends InvokeResponseBody::Raw(Vec<u8>) -> ArrayBuffer here.
const onBytes = new Channel();
onBytes.onmessage = (msg) => {
  let u8;
  if (msg instanceof ArrayBuffer) u8 = new Uint8Array(msg);
  else if (ArrayBuffer.isView(msg)) u8 = new Uint8Array(msg.buffer, msg.byteOffset, msg.byteLength);
  else if (Array.isArray(msg)) u8 = new Uint8Array(msg);
  else { console.warn("unexpected channel payload", msg); return; }
  const now = performance.now();

  if (echoWaiting) {
    echoWaiting = false;
    if (echoResolve) echoResolve(now - echoSentAt);
  }

  if (counting) {
    if (firstByteAt === 0) { firstByteAt = now; dlog("firstByte render=" + render); }
    lastByteAt = now;
    bytes += u8.byteLength;
    // Completion via sentinel in the byte stream (no timers -> immune to WebView
    // background-timer throttling and to mid-stream stalls). Decode only the last
    // ~64 bytes of each chunk (sentinel is short + ASCII) so the channel-only
    // pass is not skewed by full-chunk decode cost.
    const t = u8.length > 64 ? u8.subarray(u8.length - 64) : u8;
    tail = (tail + dec.decode(t)).slice(-96);
    if (render) term.write(u8);
    if (idleTimer) clearTimeout(idleTimer);
    idleTimer = setTimeout(finishCounting, 2500); // fallback if sentinel missed
    if (tail.includes(SENTINEL)) finishCounting();
  } else if (render) {
    term.write(u8);
  }
};

function finishCounting() {
  if (!counting) return;
  counting = false;
  if (idleTimer) { clearTimeout(idleTimer); idleTimer = null; }
  const secs = (lastByteAt - firstByteAt) / 1000;
  const mb = bytes / (1024 * 1024);
  const mbps = secs > 0 ? mb / secs : 0;
  dlog(`finish render=${render} bytes=${bytes} secs=${secs.toFixed(3)} mbps=${mbps.toFixed(1)}`);
  if (benchResolve) benchResolve({ bytes, secs, mb, mbps });
}

const enc = new TextEncoder();
function writeRaw(str) { return invoke("write_pty", { data: Array.from(enc.encode(str)) }); }

term.onData((data) => { invoke("write_pty", { data: Array.from(enc.encode(data)) }); });
window.addEventListener("resize", () => {
  fit.fit();
  invoke("resize_pty", { cols: term.cols, rows: term.rows });
});

// Run one throughput pass. doRender=false isolates pure Channel delivery.
async function throughputPass(doRender) {
  bytes = 0; firstByteAt = 0; lastByteAt = 0; tail = ""; render = doRender; counting = true;
  const done = new Promise((res) => (benchResolve = res));
  // cat the file, then echo the sentinel so completion is content-detected.
  await writeRaw(`cat ${BENCH_FILE}; echo ${SENTINEL_CMD}\n`);
  // hard safety cap so a lost sentinel can't hang the run forever
  const cap = new Promise((res) => setTimeout(() => res(null), 120000));
  const r = await Promise.race([done, cap]);
  if (!r) { counting = false; return finishSnapshot(); }
  return r;
}
function finishSnapshot() {
  const secs = (lastByteAt - firstByteAt) / 1000;
  const mb = bytes / (1024 * 1024);
  return { bytes, secs, mb, mbps: secs > 0 ? mb / secs : 0 };
}

async function measureEcho(n = 20) {
  const samples = [];
  for (let i = 0; i < n; i++) {
    const rt = await new Promise((res) => {
      echoResolve = res; echoWaiting = true; echoSentAt = performance.now(); writeRaw("x");
    });
    samples.push(rt);
    await new Promise((r) => setTimeout(r, 25));
  }
  for (let i = 0; i < n; i++) writeRaw("\b \b");
  samples.sort((a, b) => a - b);
  return { median: samples[Math.floor(samples.length / 2)], min: samples[0], max: samples[samples.length - 1] };
}

async function report(e2e, chanOnly, echo) {
  return invoke("report_bench", {
    result: {
      file_bytes: e2e.bytes,
      channel_only_mbps: chanOnly ? Number(chanOnly.mbps.toFixed(2)) : null,
      channel_e2e_mbps: Number(e2e.mbps.toFixed(2)),
      channel_e2e_seconds: Number(e2e.secs.toFixed(4)),
      keystroke_echo_ms: echo ? Number(echo.median.toFixed(3)) : null,
      bench_file: BENCH_FILE,
      note: `WebGL:${webglOk ? "on" : "off"}; xterm ${term.cols}x${term.rows}; channel_only=no-render, e2e=+term.write`,
    },
  });
}

async function runFullBench() {
  // Pass 1: pure Channel delivery (no xterm render).
  setStatus("channel-only: streaming…");
  const chanOnly = await throughputPass(false);
  dlog(`chanOnly ${chanOnly.mbps.toFixed(1)} MB/s bytes=${chanOnly.bytes}`);
  // Write an interim result NOW so a hang in pass 2 still yields the channel-only
  // number (measure.sh's poll then always finds a file).
  try { await report({ bytes: chanOnly.bytes, secs: chanOnly.secs, mbps: chanOnly.mbps }, chanOnly, null); } catch (_) {}
  // let the shell settle before the next cat
  await new Promise((r) => setTimeout(r, 300));
  term.reset();
  // Pass 2: full path (Channel -> term.write into xterm/WebGL).
  setStatus("e2e (+xterm): streaming…");
  const e2e = await throughputPass(true);
  dlog(`e2e ${e2e.mbps.toFixed(1)} MB/s`);
  await report(e2e, chanOnly, null);
  setStatus(`DONE — channel ${chanOnly.mbps.toFixed(0)} / e2e ${e2e.mbps.toFixed(0)} MB/s`);
  // Echo latency, best-effort, then re-report.
  let echo = null;
  try {
    echo = await measureEcho(20);
    await report(e2e, chanOnly, echo);
    setStatus(`DONE — channel ${chanOnly.mbps.toFixed(0)} / e2e ${e2e.mbps.toFixed(0)} MB/s, echo ${echo.median.toFixed(1)}ms`);
  } catch (e) { dlog("echo failed " + e); }
  return { chanOnly, e2e, echo };
}

document.getElementById("run-bench").addEventListener("click", runFullBench);
document.getElementById("echo-bench").addEventListener("click", async () => {
  setStatus("echo: sampling…");
  const echo = await measureEcho(20);
  setStatus(`echo median ${echo.median.toFixed(2)}ms (min ${echo.min.toFixed(2)}, max ${echo.max.toFixed(2)})`);
});

async function boot() {
  dlog("boot start hidden=" + document.hidden + " vis=" + document.visibilityState);
  const dims = fit.proposeDimensions() || { cols: 80, rows: 24 };
  await invoke("open_pty", { cols: dims.cols, rows: dims.rows, onBytes });
  dlog("open_pty ok");
  setStatus(`ready — WebGL:${webglOk ? "on" : "OFF"} — click a test`);
  try {
    const auto = await invoke("should_autobench");
    dlog("should_autobench=" + auto);
    if (auto) {
      setStatus("AUTOBENCH: running…");
      await new Promise((r) => setTimeout(r, 600));
      await runFullBench();
      await new Promise((r) => setTimeout(r, 300));
      dlog("quit");
      try { await invoke("quit"); } catch (_) {}
    }
  } catch (e) { dlog("autobench err " + e); }
}

boot().catch((e) => { setStatus("boot error: " + e); dlog("boot error " + e); });
