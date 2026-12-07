use std::net::TcpStream;
use std::process::{Child, Command};
use std::sync::Mutex;
use tauri::{Manager, RunEvent};

#[cfg(target_os = "windows")]
use std::os::windows::process::CommandExt;

#[cfg(target_os = "windows")]
const CREATE_NO_WINDOW: u32 = 0x0800_0000;

struct ManagedDaemon(Mutex<Option<Child>>);

#[tauri::command]
fn daemon_url() -> String {
    std::env::var("POCKETLLM_URL").unwrap_or_else(|_| "http://127.0.0.1:8000".to_string())
}

fn is_daemon_running() -> bool {
    TcpStream::connect("127.0.0.1:8000").is_ok()
}

fn configure_hidden(cmd: &mut Command) {
    #[cfg(target_os = "windows")]
    cmd.creation_flags(CREATE_NO_WINDOW);
}

fn spawn_local_daemon() -> Option<Child> {
    if is_daemon_running() {
        return None;
    }

    // Try `pocketllm serve` directly, falling back to `python -m pocketllm.cli.main serve`
    let mut cmd = Command::new("pocketllm");
    cmd.args(["serve", "--host", "127.0.0.1", "--port", "8000"]);
    configure_hidden(&mut cmd);
    if let Ok(child) = cmd.spawn() {
        return Some(child);
    }

    let mut py = Command::new("python");
    py.args([
        "-m",
        "pocketllm.cli.main",
        "serve",
        "--host",
        "127.0.0.1",
        "--port",
        "8000",
    ]);
    configure_hidden(&mut py);
    py.spawn().ok()
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let spawned = spawn_local_daemon();

    let app = tauri::Builder::default()
        .manage(ManagedDaemon(Mutex::new(spawned)))
        .invoke_handler(tauri::generate_handler![daemon_url])
        .build(tauri::generate_context!())
        .expect("error while building PocketLLM desktop app");

    app.run(|app_handle, event| {
        if let RunEvent::Exit = event {
            if let Some(state) = app_handle.try_state::<ManagedDaemon>() {
                if let Ok(mut guard) = state.0.lock() {
                    if let Some(mut child) = guard.take() {
                        let _ = child.kill();
                    }
                }
            }
        }
    });
}
