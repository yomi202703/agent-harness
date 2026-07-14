# ivy Tauri PTY throughput PoC

Answers one question: does Tauri v2's binary `Channel` deliver node-pty-class
throughput/latency when streaming PTY output to an xterm.js (WebGL) terminal in
the WebView? This is the first feature of the future ivy shell, not a scratch dir.

## What it is

- Rust backend (`src-tauri/`): spawns a shell in a real PTY via `portable-pty`
  (WezTerm crate), reads it on a background thread, and streams raw bytes to the
  WebView over a Tauri v2 **binary** Channel. Commands: `open_pty`, `write_pty`,
  `resize_pty`, plus `report_bench` (writes `BENCH_RESULT.json`) and headless
  helpers (`should_autobench`, `quit`, `dlog`).
- Frontend (`src/`, `index.html`): xterm.js + WebGL addon + fit addon. Receives
  Channel bytes as an ArrayBuffer and `term.write()`s them; keystrokes ->
  `write_pty`; fit -> `resize_pty`.

### Binary Channel API used

```rust
// command signature (Tauri injects the JS-side channel):
fn open_pty(..., on_bytes: tauri::ipc::Channel<tauri::ipc::InvokeResponseBody>) { ... }
// send raw bytes (crosses IPC as an ArrayBuffer, NOT a JSON number-array):
on_bytes.send(tauri::ipc::InvokeResponseBody::Raw(chunk_vec))
```

JS side (`@tauri-apps/api/core`):

```js
const onBytes = new Channel();
onBytes.onmessage = (msg) => term.write(new Uint8Array(msg)); // msg is ArrayBuffer
await invoke("open_pty", { cols, rows, onBytes });
```

`InvokeResponseBody::Raw` is the pinned binary path. Using `Channel<Vec<u8>>`
instead would serialize as a JSON array of numbers (the known throughput trap);
`Raw` is the zero-JSON ArrayBuffer path.

## Run the benchmarks

### 0. One-command go/no-go (recommended) — needs a VISIBLE desktop

```sh
sh measure.sh
```

Generates the bench file, arms auto-run, builds the app if missing, opens it,
waits for the result, then prints the numbers plus a GREEN/AMBER/RED verdict and
a `document.hidden` validity check. Keep the window visible/frontmost while it
runs. This is the morning gate for the Tauri migration: GREEN e2e (>= 50 MB/s)
means T1 (move the terminal onto the Channel) is worth building.

### 1. Headless raw baseline (portable-pty read ceiling, no GUI) — VERIFIED HERE

```sh
head -c 80000000 /dev/urandom | base64 > /tmp/ivy_pty_bench.txt   # ~107 MB
cd src-tauri && cargo run --release --example pty_bench
```

Prints bytes/seconds/MB/s. This needs no GUI and no tauri-cli.

### 2. End-to-end Channel -> xterm throughput (needs a VISIBLE window)

The app self-measures. On a normal interactive desktop:

```sh
touch /tmp/ivy_autobench                                   # arm headless auto-run
cd skills/ivy/tauri && cargo tauri build --bundles app     # or: cargo tauri dev
open src-tauri/target/release/bundle/macos/ivy-pty-poc.app
# window runs the throughput test on boot, writes BENCH_RESULT.json, then quits
cat BENCH_RESULT.json
```

Without the flag file, launch normally and click "Run throughput test".

`BENCH_RESULT.json` fields: `channel_only_mbps` (bytes counted, xterm.write
skipped — isolates the pure Channel ceiling), `channel_e2e_mbps` (full path,
+`term.write` into WebGL), `keystroke_echo_ms`, `file_bytes`.

IMPORTANT: the measurement is only valid when the window is actually visible.
A WebView whose page is `document.hidden` (occluded / off-screen / launched from
a non-interactive session) is background-throttled by WebKit and reports bogus
low MB/s. The bench logs `document.hidden` at boot; if it is `true`, the number
is a throttling artifact, not the Channel ceiling.
