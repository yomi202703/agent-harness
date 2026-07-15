// Headless raw baseline: portable-pty read ceiling with ZERO GUI.
//
//   cargo run --release --example pty_bench [/path/to/bigfile]
//
// Spawns a real PTY running `cat <bigfile>`, drains the PTY master to a sink,
// and prints total bytes, wall time, and MB/s. This is the number the Channel
// end-to-end path is compared against: it is the ceiling portable-pty alone can
// feed, before any IPC/WebView cost.

use std::io::Read;
use std::time::Instant;

use portable_pty::{CommandBuilder, PtySize, native_pty_system};

fn main() {
    let path = std::env::args()
        .nth(1)
        .unwrap_or_else(|| "/tmp/ivy_pty_bench.txt".to_string());

    let file_len = std::fs::metadata(&path)
        .unwrap_or_else(|e| panic!("cannot stat {path}: {e}"))
        .len();
    eprintln!("bench file: {path} ({file_len} bytes)");

    let pty_system = native_pty_system();
    let pair = pty_system
        .openpty(PtySize {
            rows: 24,
            cols: 80,
            pixel_width: 0,
            pixel_height: 0,
        })
        .expect("openpty");

    let mut cmd = CommandBuilder::new("cat");
    cmd.arg(&path);

    let mut child = pair.slave.spawn_command(cmd).expect("spawn cat");
    // Drop the slave so EOF propagates once cat exits.
    drop(pair.slave);

    let mut reader = pair.master.try_clone_reader().expect("clone reader");

    let start = Instant::now();
    let mut total: u64 = 0;
    let mut buf = vec![0u8; 64 * 1024];
    loop {
        match reader.read(&mut buf) {
            Ok(0) => break,
            Ok(n) => total += n as u64,
            Err(e) => {
                // On some platforms the master read returns EIO at slave EOF.
                eprintln!("read ended: {e}");
                break;
            }
        }
    }
    let elapsed = start.elapsed();
    let _ = child.wait();
    drop(pair.master);

    let secs = elapsed.as_secs_f64();
    let mb = total as f64 / (1024.0 * 1024.0);
    let mbps = mb / secs;

    println!("--- portable-pty raw baseline ---");
    println!("bytes_read : {total}");
    println!("seconds    : {secs:.4}");
    println!("MB         : {mb:.2}");
    println!("MB_per_s   : {mbps:.2}");
}
