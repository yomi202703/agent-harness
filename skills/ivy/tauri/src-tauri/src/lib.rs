// Ivy Tauri PTY PoC — portable-pty spawned shell, streamed to the WebView over a
// Tauri v2 *binary* Channel (raw ArrayBuffer path, NOT string `emit` events).
//
// Binary Channel API used (see BENCH_RESULT / report):
//   command signature:  on_bytes: tauri::ipc::Channel<tauri::ipc::InvokeResponseBody>
//   send bytes:          on_bytes.send(InvokeResponseBody::Raw(chunk))
//   InvokeResponseBody::Raw(Vec<u8>) crosses the IPC as an ArrayBuffer, so the JS
//   `Channel.onmessage` receives an ArrayBuffer with zero JSON encoding.

use std::io::{Read, Write};
use std::sync::Mutex;
use std::thread;

use portable_pty::{CommandBuilder, MasterPty, PtySize, native_pty_system};
use serde::Deserialize;
use tauri::ipc::{Channel, InvokeResponseBody};
use tauri::State;

#[derive(Default)]
struct PtyState {
    master: Mutex<Option<Box<dyn MasterPty + Send>>>,
    writer: Mutex<Option<Box<dyn Write + Send>>>,
}

#[tauri::command]
fn open_pty(
    cols: u16,
    rows: u16,
    on_bytes: Channel<InvokeResponseBody>,
    state: State<'_, PtyState>,
) -> Result<(), String> {
    let pty_system = native_pty_system();
    let pair = pty_system
        .openpty(PtySize {
            rows,
            cols,
            pixel_width: 0,
            pixel_height: 0,
        })
        .map_err(|e| format!("openpty: {e}"))?;

    let shell = std::env::var("SHELL").unwrap_or_else(|_| "/bin/zsh".to_string());
    let mut cmd = CommandBuilder::new(shell);
    cmd.env("TERM", "xterm-256color");
    if let Ok(home) = std::env::var("HOME") {
        cmd.cwd(home);
    }

    let mut child = pair
        .slave
        .spawn_command(cmd)
        .map_err(|e| format!("spawn shell: {e}"))?;
    drop(pair.slave);

    let mut reader = pair
        .master
        .try_clone_reader()
        .map_err(|e| format!("clone reader: {e}"))?;
    let writer = pair
        .master
        .take_writer()
        .map_err(|e| format!("take writer: {e}"))?;

    *state.master.lock().unwrap() = Some(pair.master);
    *state.writer.lock().unwrap() = Some(writer);

    // Background reader thread: drain the PTY and stream raw bytes to the WebView.
    thread::spawn(move || {
        let mut buf = vec![0u8; 1024 * 1024];
        loop {
            match reader.read(&mut buf) {
                Ok(0) => break,
                Ok(n) => {
                    if on_bytes
                        .send(InvokeResponseBody::Raw(buf[..n].to_vec()))
                        .is_err()
                    {
                        break;
                    }
                }
                Err(_) => break,
            }
        }
        let _ = child.wait();
    });

    Ok(())
}

#[tauri::command]
fn write_pty(data: Vec<u8>, state: State<'_, PtyState>) -> Result<(), String> {
    let mut guard = state.writer.lock().unwrap();
    let writer = guard.as_mut().ok_or("pty not open")?;
    writer.write_all(&data).map_err(|e| e.to_string())?;
    writer.flush().map_err(|e| e.to_string())?;
    Ok(())
}

#[tauri::command]
fn resize_pty(cols: u16, rows: u16, state: State<'_, PtyState>) -> Result<(), String> {
    let guard = state.master.lock().unwrap();
    let master = guard.as_ref().ok_or("pty not open")?;
    master
        .resize(PtySize {
            rows,
            cols,
            pixel_width: 0,
            pixel_height: 0,
        })
        .map_err(|e| e.to_string())
}

#[derive(Deserialize, serde::Serialize)]
struct BenchResult {
    file_bytes: u64,
    // Pure Channel delivery: bytes counted on arrival, xterm.write() SKIPPED.
    // Isolates the Tauri binary Channel + WebView IPC ceiling.
    channel_only_mbps: Option<f64>,
    // Full interactive path: Channel bytes -> term.write() into xterm.js/WebGL.
    channel_e2e_mbps: f64,
    channel_e2e_seconds: f64,
    keystroke_echo_ms: Option<f64>,
    bench_file: String,
    note: String,
}

#[tauri::command]
fn report_bench(result: BenchResult, app: tauri::AppHandle) -> Result<String, String> {
    // Write next to the project. CARGO_MANIFEST_DIR is src-tauri/, parent is the
    // project root where BENCH_RESULT.json belongs.
    let out = std::path::PathBuf::from(env!("CARGO_MANIFEST_DIR"))
        .parent()
        .unwrap()
        .join("BENCH_RESULT.json");
    let json = serde_json::to_string_pretty(&result).map_err(|e| e.to_string())?;
    std::fs::write(&out, &json).map_err(|e| e.to_string())?;
    let _ = app; // AppHandle kept for future resource-dir resolution.
    Ok(out.to_string_lossy().to_string())
}

// Lets the frontend self-trigger the throughput test with no GUI click, for
// headless capture: launch with IVY_AUTOBENCH=1 and the window runs the bench
// on boot and writes BENCH_RESULT.json.
#[tauri::command]
fn should_autobench() -> bool {
    let env_on = std::env::var("IVY_AUTOBENCH").map(|v| v == "1").unwrap_or(false);
    // Flag-file path lets an `open`-launched .app bundle (which does not inherit
    // the launching shell's env) still self-trigger headlessly.
    let flag_on = std::path::Path::new("/tmp/ivy_autobench").exists();
    env_on || flag_on
}

#[tauri::command]
fn quit(app: tauri::AppHandle) {
    app.exit(0);
}

// Debug breadcrumb so a headless (invisible-window) run can be diagnosed.
#[tauri::command]
fn dlog(msg: String) {
    use std::io::Write as _;
    if let Ok(mut f) = std::fs::OpenOptions::new()
        .create(true)
        .append(true)
        .open("/tmp/ivy_dbg.log")
    {
        let _ = writeln!(f, "{msg}");
    }
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .manage(PtyState::default())
        .invoke_handler(tauri::generate_handler![
            open_pty,
            write_pty,
            resize_pty,
            report_bench,
            should_autobench,
            quit,
            dlog
        ])
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}
