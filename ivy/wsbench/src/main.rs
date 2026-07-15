// de-tmux transport PoC. portable-pty spawns a shell directly (NO tmux), a Rust
// localhost WebSocket streams its bytes to the browser, and the page measures
// arrival throughput. This isolates the transport ceiling against the Tauri
// Channel (1.74-4.66 MB/s channel-only) and the current tmux+Python stack.
//
// Measured headlessly via CDP: Chrome does not throttle WebSocket data delivery
// on visibility the way WKWebView throttled the Channel, so no visible desktop
// is required.

use axum::{
    extract::ws::{Message, WebSocket, WebSocketUpgrade},
    response::Html,
    routing::get,
    Router,
};
use futures_util::{SinkExt, StreamExt};
use portable_pty::{native_pty_system, CommandBuilder, PtySize};
use std::io::{Read, Write};
use tokio::sync::mpsc;

// Raw-transport page: WebSocket byte counter, no xterm. Sentinel-terminated so it
// is immune to timers. The BENCH command is quote-broken (IVY''_WS_DONE) so the
// PTY's echo of the typed line does NOT contain the sentinel; only cat's echo does.
const PAGE: &str = r#"<!doctype html><html><head><meta charset=utf-8></head><body>
<pre id=s>connecting...</pre>
<script>
const s=document.getElementById('s'), SENT="IVY_WS_DONE";
let ws=new WebSocket("ws://"+location.host+"/ws"); ws.binaryType="arraybuffer";
let counting=false,bytes=0,t0=0,tl=0,tail="",idle=null;
const dec=new TextDecoder();
ws.onopen=()=>{ s.textContent="open"; window.__wsopen=true; };
ws.onclose=()=>{ window.__wsclosed=true; };
ws.onmessage=(e)=>{
  const u8=new Uint8Array(e.data), now=performance.now();
  if(!counting) return;
  if(!t0)t0=now; tl=now; bytes+=u8.byteLength;
  const t=u8.length>64?u8.subarray(u8.length-64):u8;
  tail=(tail+dec.decode(t)).slice(-96);
  if(idle)clearTimeout(idle);
  idle=setTimeout(finish,3000);           // fallback if sentinel missed
  if(tail.includes(SENT)) finish();
};
function finish(){
  if(!counting) return; counting=false; if(idle)clearTimeout(idle);
  const secs=(tl-t0)/1000, mb=bytes/1048576, mbps=secs>0?mb/secs:0;
  window.__wsresult={bytes,secs:+secs.toFixed(3),mb:+mb.toFixed(2),mbps:+mbps.toFixed(2)};
  s.textContent="WSBENCH_RESULT "+JSON.stringify(window.__wsresult);
  console.log("WSBENCH_RESULT "+JSON.stringify(window.__wsresult));
}
window.__startBench=()=>{ counting=true;bytes=0;t0=0;tl=0;tail=""; ws.send("BENCH"); return true; };
</script></body></html>"#;

#[tokio::main]
async fn main() {
    let app = Router::new()
        .route("/", get(|| async { Html(PAGE) }))
        .route("/ws", get(ws_handler));
    let addr = "127.0.0.1:8770";
    let listener = tokio::net::TcpListener::bind(addr).await.unwrap();
    println!("wsbench on http://{addr}/");
    axum::serve(listener, app).await.unwrap();
}

async fn ws_handler(ws: WebSocketUpgrade) -> axum::response::Response {
    ws.on_upgrade(handle_socket)
}

async fn handle_socket(socket: WebSocket) {
    let (mut ws_tx, mut ws_rx) = socket.split();

    let pty_system = native_pty_system();
    let pair = pty_system
        .openpty(PtySize { rows: 40, cols: 120, pixel_width: 0, pixel_height: 0 })
        .unwrap();
    let shell = std::env::var("SHELL").unwrap_or_else(|_| "/bin/zsh".into());
    let mut cmd = CommandBuilder::new(shell);
    cmd.env("TERM", "xterm-256color");
    if let Ok(home) = std::env::var("HOME") {
        cmd.cwd(home);
    }
    let mut child = pair.slave.spawn_command(cmd).unwrap();
    drop(pair.slave);
    let mut reader = pair.master.try_clone_reader().unwrap();
    let mut writer = pair.master.take_writer().unwrap();

    // Blocking PTY reader on a dedicated thread -> channel -> ws sender.
    let (tx, mut rx) = mpsc::unbounded_channel::<Vec<u8>>();
    std::thread::spawn(move || {
        let mut buf = vec![0u8; 1024 * 1024];
        loop {
            match reader.read(&mut buf) {
                Ok(0) => break,
                Ok(n) => {
                    if tx.send(buf[..n].to_vec()).is_err() {
                        break;
                    }
                }
                Err(_) => break,
            }
        }
        let _ = child.wait();
    });

    let send_task = tokio::spawn(async move {
        while let Some(chunk) = rx.recv().await {
            if ws_tx.send(Message::Binary(chunk)).await.is_err() {
                break;
            }
        }
    });

    while let Some(Ok(msg)) = ws_rx.next().await {
        match msg {
            Message::Text(t) => {
                if t == "BENCH" {
                    let _ = writer.write_all(b"cat /tmp/ivy_pty_bench.txt; echo IVY''_WS_DONE\n");
                    let _ = writer.flush();
                } else {
                    let _ = writer.write_all(t.as_bytes());
                    let _ = writer.flush();
                }
            }
            Message::Binary(b) => {
                let _ = writer.write_all(&b);
                let _ = writer.flush();
            }
            Message::Close(_) => break,
            _ => {}
        }
    }
    send_task.abort();
}
