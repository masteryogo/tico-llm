//! Tico desktop shell.
//!
//! The shell owns three responsibilities the web layer cannot: resolving which
//! daemon to talk to, proving that the listener on that address really is
//! Tico before any conversation is sent to it, and supervising the child
//! process when the daemon is ours to start.

use std::io::{Read, Write};
use std::net::{SocketAddr, TcpStream, ToSocketAddrs};
use std::path::PathBuf;
use std::process::{Child, Command};
use std::sync::Mutex;
use std::time::{Duration, Instant};

use serde::Serialize;
use tauri::{Manager, RunEvent};

#[cfg(target_os = "windows")]
use std::os::windows::process::CommandExt;

#[cfg(target_os = "windows")]
const CREATE_NO_WINDOW: u32 = 0x0800_0000;

/// Value the daemon reports in `/health` so clients can confirm its identity.
const SERVICE_NAME: &str = "tico";
const DEFAULT_HOST: &str = "127.0.0.1";
const DEFAULT_PORT: u16 = 8000;
const PROBE_TIMEOUT: Duration = Duration::from_millis(1500);
// A cold daemon probes hardware and opens SQLite before it answers /health,
// and on a machine busy pulling gigabytes of weights that took longer than the
// 25 s this used to allow - the app then blamed the daemon for a deadline that
// was simply too short. Waiting is cheap here; a false failure is not.
const STARTUP_TIMEOUT: Duration = Duration::from_secs(90);

// --- Endpoint resolution -------------------------------------------------

/// Where the daemon lives. Resolved once so spawning, probing and the URL
/// handed to the web layer can never disagree.
#[derive(Clone, Debug)]
struct Endpoint {
    scheme: String,
    host: String,
    port: u16,
}

impl Endpoint {
    /// Parse `TICO_URL`, falling back to the local default.
    fn resolve() -> Self {
        std::env::var("TICO_URL")
            .ok()
            .as_deref()
            .and_then(Self::parse)
            .unwrap_or_else(|| Self {
                scheme: "http".into(),
                host: DEFAULT_HOST.into(),
                port: DEFAULT_PORT,
            })
    }

    fn parse(raw: &str) -> Option<Self> {
        let raw = raw.trim().trim_end_matches('/');
        let (scheme, rest) = match raw.split_once("://") {
            Some((s, r)) => (s.to_ascii_lowercase(), r),
            None => ("http".to_string(), raw),
        };
        if scheme != "http" && scheme != "https" {
            return None;
        }
        let authority = rest.split('/').next()?;
        let default_port = if scheme == "https" { 443 } else { DEFAULT_PORT };
        // Split off a trailing `:port`, but only when the colon is not part of a
        // bare IPv6 literal: `[::1]:8000` has one, `[::1]` and `::1` do not.
        let (host, port) = match authority.rsplit_once(':') {
            Some((h, p)) if !h.contains(':') || h.ends_with(']') => match p.parse::<u16>() {
                Ok(port) => (h, port),
                Err(_) => (authority, default_port),
            },
            _ => (authority, default_port),
        };
        if host.is_empty() {
            return None;
        }
        Some(Self {
            scheme,
            host: host.trim_matches(|c| c == '[' || c == ']').to_string(),
            port,
        })
    }

    fn url(&self) -> String {
        if self.host.contains(':') {
            format!("{}://[{}]:{}", self.scheme, self.host, self.port)
        } else {
            format!("{}://{}:{}", self.scheme, self.host, self.port)
        }
    }

    /// Only a loopback daemon is ours to start and stop.
    fn is_local(&self) -> bool {
        if self.scheme != "http" {
            return false;
        }
        match self.host.as_str() {
            "localhost" => true,
            host => host
                .parse::<std::net::IpAddr>()
                .map(|ip| ip.is_loopback())
                .unwrap_or(false),
        }
    }

    fn socket_addr(&self) -> Option<SocketAddr> {
        (self.host.as_str(), self.port)
            .to_socket_addrs()
            .ok()
            .and_then(|mut it| it.next())
    }
}

// --- Health probe --------------------------------------------------------

/// Lowest `api_version` this app can talk to.
///
/// Bumped together with `API_VERSION` in `tico_llm/core/server.py` whenever
/// this app starts relying on an endpoint or config field the previous
/// contract lacked.
const REQUIRED_API_VERSION: u64 = 1;

/// What answered at the endpoint.
#[derive(Clone, Debug, PartialEq)]
enum Probe {
    /// Nothing is listening.
    Unreachable,
    /// Something answered, but it is not Tico. Never talk to it.
    Foreign,
    /// A Tico daemon answered.
    Tico { auth_required: bool },
    /// A Tico daemon answered, but an older one than this app needs.
    ///
    /// Worth a variant of its own because it is the most dangerous answer:
    /// it looks healthy. Attaching to it means every setting this app sends
    /// for a field that build does not know is accepted and discarded, with
    /// no error anywhere -- the UI simply never changes.
    Stale { api_version: u64 },
}

/// Issue a minimal HTTP/1.1 GET to `/health` and classify the responder.
///
/// A bare TCP connect would accept any process that happens to hold the port,
/// and port 8000 is shared with half the web ecosystem. Written by hand so the
/// shell keeps its dependency footprint (and binary size) small.
fn probe(endpoint: &Endpoint) -> Probe {
    if endpoint.scheme != "http" {
        // No TLS client here; assume a reachable remote and let the web layer report errors.
        return Probe::Tico {
            auth_required: true,
        };
    }

    let Some(addr) = endpoint.socket_addr() else {
        return Probe::Unreachable;
    };
    let Ok(mut stream) = TcpStream::connect_timeout(&addr, PROBE_TIMEOUT) else {
        return Probe::Unreachable;
    };
    let _ = stream.set_read_timeout(Some(PROBE_TIMEOUT));
    let _ = stream.set_write_timeout(Some(PROBE_TIMEOUT));

    let request = format!(
        "GET /health HTTP/1.1\r\nHost: {}:{}\r\nAccept: application/json\r\nConnection: close\r\n\r\n",
        endpoint.host, endpoint.port
    );
    if stream.write_all(request.as_bytes()).is_err() {
        return Probe::Foreign;
    }

    let mut raw = Vec::new();
    let mut buf = [0u8; 2048];
    loop {
        match stream.read(&mut buf) {
            Ok(0) => break,
            Ok(n) => {
                raw.extend_from_slice(&buf[..n]);
                if raw.len() > 64 * 1024 {
                    break;
                }
            }
            Err(_) => break,
        }
    }

    let text = String::from_utf8_lossy(&raw);
    let Some(body) = text.split("\r\n\r\n").nth(1) else {
        return Probe::Foreign;
    };
    let Ok(json) = serde_json::from_str::<serde_json::Value>(body.trim()) else {
        return Probe::Foreign;
    };
    if json.get("service").and_then(|v| v.as_str()) != Some(SERVICE_NAME) {
        return Probe::Foreign;
    }
    // A daemon older than the field reports nothing, and 0 is the honest
    // reading: it predates the contract entirely.
    let api_version = json
        .get("api_version")
        .and_then(|v| v.as_u64())
        .unwrap_or(0);
    if api_version < REQUIRED_API_VERSION {
        return Probe::Stale { api_version };
    }
    Probe::Tico {
        auth_required: json
            .get("auth_required")
            .and_then(|v| v.as_bool())
            .unwrap_or(false),
    }
}

/// Poll `/health` until the freshly spawned daemon answers or the deadline passes.
fn wait_until_ready(endpoint: &Endpoint, timeout: Duration) -> Probe {
    let deadline = Instant::now() + timeout;
    loop {
        match probe(endpoint) {
            Probe::Unreachable if Instant::now() < deadline => {
                std::thread::sleep(Duration::from_millis(300));
            }
            other => return other,
        }
    }
}

// --- Token ---------------------------------------------------------------

fn data_dir() -> Option<PathBuf> {
    if let Ok(dir) = std::env::var("TICO_DATA_DIR") {
        if !dir.trim().is_empty() {
            return Some(PathBuf::from(dir));
        }
    }
    let home = std::env::var("HOME")
        .or_else(|_| std::env::var("USERPROFILE"))
        .ok()?;
    Some(PathBuf::from(home).join(".tico"))
}

/// Read the daemon's bearer token, if this machine has one.
///
/// A loopback daemon issues no token; a daemon reachable over the network
/// requires one, and the desktop app must present it like any other client.
fn read_token() -> Option<String> {
    if let Ok(token) = std::env::var("TICO_AUTH_TOKEN") {
        let token = token.trim().to_string();
        if !token.is_empty() {
            return Some(token);
        }
    }
    let path = data_dir()?.join("daemon_token");
    let token = std::fs::read_to_string(path).ok()?.trim().to_string();
    (!token.is_empty()).then_some(token)
}

// --- Daemon supervision --------------------------------------------------

struct ManagedDaemon(Mutex<Option<Child>>);

impl ManagedDaemon {
    fn shutdown(&self) {
        if let Ok(mut guard) = self.0.lock() {
            if let Some(mut child) = guard.take() {
                let _ = child.kill();
                let _ = child.wait();
            }
        }
    }
}

/// How startup went, so the UI can explain a failure instead of showing a blank screen.
#[derive(Clone, Debug, Serialize)]
struct Bootstrap {
    url: String,
    ready: bool,
    managed: bool,
    auth_required: bool,
    /// Stable machine-readable cause, or `null` when everything worked.
    problem: Option<String>,
    detail: Option<String>,
}

/// Builds a `Bootstrap` from the four facts the caller has to supply.
///
/// Named because clippy is right that the bare `Fn` type was unreadable, and
/// because the three leading flags are positional and interchangeable to the
/// compiler: the alias is where their order is written down.
/// `(ready, managed, auth_required, problem, detail)`.
type ReportFn<'a> = dyn Fn(bool, bool, bool, Option<&str>, Option<String>) -> Bootstrap + 'a;

fn try_spawn(program: &str, endpoint: &Endpoint) -> Option<Child> {
    let mut cmd = Command::new(program);
    if program != "tico" {
        cmd.args(["-m", "tico_llm.cli.main"]);
    }
    cmd.args([
        "serve",
        "--host",
        &endpoint.host,
        "--port",
        &endpoint.port.to_string(),
    ]);
    #[cfg(target_os = "windows")]
    cmd.creation_flags(CREATE_NO_WINDOW);
    cmd.spawn().ok()
}

/// Start a daemon, reporting which program on PATH actually ran.
///
/// The name matters for the error message: when the daemon that comes up is
/// still too old, the only useful thing to say is *which executable* needs
/// reinstalling, and PATH is where the wrong one hides.
fn spawn_daemon(endpoint: &Endpoint) -> Option<(Child, &'static str)> {
    try_spawn("tico", endpoint)
        .map(|c| (c, "tico"))
        .or_else(|| try_spawn("python", endpoint).map(|c| (c, "python -m tico_llm.cli.main")))
}

/// Resolve the daemon, reusing a running one, starting a local one if needed.
fn bootstrap(endpoint: &Endpoint) -> (Bootstrap, Option<Child>) {
    let report =
        |ready, managed, auth_required, problem: Option<&str>, detail: Option<String>| Bootstrap {
            url: endpoint.url(),
            ready,
            managed,
            auth_required,
            problem: problem.map(str::to_string),
            detail,
        };

    match probe(endpoint) {
        Probe::Tico { auth_required } => (report(true, false, auth_required, None, None), None),
        Probe::Foreign => (
            report(
                false,
                false,
                false,
                Some("port_in_use"),
                Some(format!(
                    "Something other than Tico is answering at {}. \
                     Tico will not send conversations to it. Stop that process, \
                     or point TICO_URL at a different port.",
                    endpoint.url()
                )),
            ),
            None,
        ),
        Probe::Unreachable if !endpoint.is_local() => (
            report(
                false,
                false,
                false,
                Some("remote_unreachable"),
                Some(format!(
                    "No daemon answered at {}, and a remote daemon cannot be started \
                     from here. Start it on that machine first.",
                    endpoint.url()
                )),
            ),
            None,
        ),
        // A stale daemon we cannot replace from here: say so rather than
        // attach, because attaching is the silent failure this guards.
        Probe::Stale { api_version } if !endpoint.is_local() => (
            report(
                false,
                false,
                false,
                Some("remote_stale"),
                Some(format!(
                    "The daemon at {} serves API v{api_version}, and this app needs \
                     v{REQUIRED_API_VERSION}. Update Tico on that machine.",
                    endpoint.url()
                )),
            ),
            None,
        ),
        // Local, stale, and replaceable: start our own. `tico serve` claims
        // the port itself -- stopping the old daemon is its job, not ours.
        Probe::Stale { api_version } => start_daemon(endpoint, &report, Some(api_version)),
        Probe::Unreachable => start_daemon(endpoint, &report, None),
    }
}

/// Spawn a daemon and classify what came up.
///
/// `replacing` carries the version of the stale daemon this is meant to
/// displace, which changes what failure means: if the replacement is *also*
/// stale, the problem is not a crash but the wrong Tico on PATH, and only
/// naming it gets the user unstuck.
fn start_daemon(
    endpoint: &Endpoint,
    report: &ReportFn,
    replacing: Option<u64>,
) -> (Bootstrap, Option<Child>) {
    let Some((child, program)) = spawn_daemon(endpoint) else {
        return (
            report(
                false,
                false,
                false,
                Some("not_installed"),
                Some(
                    "Could not start the daemon: neither `tico` nor `python` \
                     was found on PATH. Install Tico (`pip install tico-llm`) \
                     and reopen this app."
                        .into(),
                ),
            ),
            None,
        );
    };

    match wait_until_ready(endpoint, STARTUP_TIMEOUT) {
        Probe::Tico { auth_required } => {
            (report(true, true, auth_required, None, None), Some(child))
        }
        Probe::Stale { api_version } => {
            // The decisive case. Two Ticos exist -- the source tree and a
            // frozen copy on PATH -- and `tico` resolves to the old one, so
            // the replacement is the same build as what it replaced. No
            // amount of retrying fixes an installation, so stop and name it.
            let detail = match replacing {
                Some(_) => format!(
                    "Started `{program}`, but it serves API v{api_version} and this app \
                     needs v{REQUIRED_API_VERSION}. The Tico on your PATH is an older \
                     build than this app. Reinstall it (for a source checkout: \
                     `uv tool install --force --editable .`) and reopen this app."
                ),
                None => format!(
                    "The daemon at {} serves API v{api_version}; this app needs \
                     v{REQUIRED_API_VERSION}. Update Tico and reopen this app.",
                    endpoint.url()
                ),
            };
            (
                report(false, true, false, Some("stale_daemon"), Some(detail)),
                Some(child),
            )
        }
        other => {
            let detail = if other == Probe::Foreign {
                "The daemon started but another service answered first."
            } else {
                "The daemon was started but never became ready. \
                 Run `tico serve` in a terminal to see why."
            };
            (
                report(
                    false,
                    true,
                    false,
                    Some("startup_failed"),
                    Some(detail.into()),
                ),
                Some(child),
            )
        }
    }
}

// --- Commands ------------------------------------------------------------

#[tauri::command]
fn daemon_url(state: tauri::State<'_, Bootstrap>) -> String {
    state.url.clone()
}

#[tauri::command]
fn daemon_token() -> Option<String> {
    read_token()
}

#[tauri::command]
fn daemon_bootstrap(state: tauri::State<'_, Bootstrap>) -> Bootstrap {
    state.inner().clone()
}

/// Open the system folder picker and return the chosen path.
///
/// `None` means the user cancelled, which is an ordinary answer and not an
/// error: the caller simply leaves the field as it was.
///
/// The dialog is opened on a blocking thread. Its native event loop does not
/// return until the user decides, and running that where Tauri drives the
/// webview would freeze the window for as long as the picker is open.
#[tauri::command]
async fn pick_folder(window: tauri::Window, title: String) -> Option<String> {
    // Parenting the dialog to the app window is what makes it modal and keeps
    // it from opening behind the app, where it looks like a hang.
    tauri::async_runtime::spawn_blocking(move || {
        rfd::FileDialog::new()
            .set_title(title)
            .set_parent(&window)
            .pick_folder()
            // Lossy is right here: a path that cannot round-trip through UTF-8
            // could not be sent to the daemon as JSON anyway.
            .map(|p| p.to_string_lossy().into_owned())
    })
    .await
    .ok()
    .flatten()
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let endpoint = Endpoint::resolve();
    let (report, child) = bootstrap(&endpoint);

    let app = tauri::Builder::default()
        .manage(ManagedDaemon(Mutex::new(child)))
        .manage(report)
        .invoke_handler(tauri::generate_handler![
            daemon_url,
            daemon_token,
            daemon_bootstrap,
            pick_folder
        ])
        .build(tauri::generate_context!())
        .expect("error while building Tico desktop app");

    app.run(|app_handle, event| {
        // Reap on window close as well as app exit: a panic in the web layer
        // must not leave an orphaned llama-server holding gigabytes of RAM.
        let should_stop = matches!(
            event,
            RunEvent::Exit | RunEvent::ExitRequested { .. } | RunEvent::WindowEvent { .. }
        );
        if should_stop {
            if let RunEvent::WindowEvent { ref event, .. } = event {
                if !matches!(event, tauri::WindowEvent::Destroyed) {
                    return;
                }
            }
            if let Some(state) = app_handle.try_state::<ManagedDaemon>() {
                state.shutdown();
            }
        }
    });
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_plain_host_and_port() {
        let e = Endpoint::parse("http://127.0.0.1:8000").unwrap();
        assert_eq!(
            (e.scheme.as_str(), e.host.as_str(), e.port),
            ("http", "127.0.0.1", 8000)
        );
        assert!(e.is_local());
    }

    #[test]
    fn defaults_the_port_per_scheme() {
        assert_eq!(Endpoint::parse("https://example.com").unwrap().port, 443);
        assert_eq!(Endpoint::parse("http://example.com").unwrap().port, 8000);
    }

    #[test]
    fn parses_ipv6_literals() {
        let e = Endpoint::parse("http://[::1]:8000").unwrap();
        assert_eq!(e.host, "::1");
        assert_eq!(e.port, 8000);
        assert!(e.is_local());
        assert_eq!(e.url(), "http://[::1]:8000");
    }

    #[test]
    fn an_ipv6_literal_without_a_port_keeps_the_default() {
        let e = Endpoint::parse("http://[::1]").unwrap();
        assert_eq!(e.host, "::1");
        assert_eq!(e.port, DEFAULT_PORT);
        assert!(e.is_local());
    }

    #[test]
    fn a_trailing_path_is_ignored() {
        let e = Endpoint::parse("http://127.0.0.1:8000/v1/").unwrap();
        assert_eq!(e.port, 8000);
        assert_eq!(e.url(), "http://127.0.0.1:8000");
    }

    #[test]
    fn a_bare_authority_is_accepted() {
        let e = Endpoint::parse("127.0.0.1:9000").unwrap();
        assert_eq!((e.scheme.as_str(), e.port), ("http", 9000));
    }

    #[test]
    fn rejects_unsupported_schemes() {
        assert!(Endpoint::parse("ftp://example.com").is_none());
        assert!(Endpoint::parse("file:///etc/passwd").is_none());
    }

    #[test]
    fn remote_daemons_are_not_ours_to_manage() {
        assert!(!Endpoint::parse("http://192.168.1.5:8000")
            .unwrap()
            .is_local());
        assert!(!Endpoint::parse("https://127.0.0.1:8000")
            .unwrap()
            .is_local());
        assert!(Endpoint::parse("http://localhost:8000").unwrap().is_local());
    }
}
