//! Shared by the process-boundary tests: the real binary on a free port,
//! with its own home and state, and the HTTP a client sends it.
#![allow(dead_code)]

use base64::Engine;
use std::io::{Read, Write};
use std::net::{TcpListener, TcpStream};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::time::{Duration, Instant};

pub const BEARER: &str = "host-agent-test-bearer-0123456789abcdef";

pub struct Agent {
    pub child: Child,
    pub port: u16,
    pub state: PathBuf,
    pub home: PathBuf,
    pub dir: tempfile::TempDir,
}

impl Drop for Agent {
    fn drop(&mut self) {
        let _ = self.child.kill();
        let _ = self.child.wait();
    }
}

/// A free port no other test in this process has drawn: tests run in
/// parallel, and a port handed out twice would let one test's readiness
/// probe reach another test's agent.
pub fn free_port() -> u16 {
    static TAKEN: std::sync::Mutex<Vec<u16>> = std::sync::Mutex::new(Vec::new());
    let mut taken = TAKEN.lock().unwrap();
    loop {
        let port = TcpListener::bind("127.0.0.1:0")
            .unwrap()
            .local_addr()
            .unwrap()
            .port();
        if !taken.contains(&port) {
            taken.push(port);
            return port;
        }
    }
}

pub fn command(
    home: &Path,
    state: &Path,
    port: u16,
    env: &[(&str, &str)],
    args: &[&str],
) -> Command {
    let mut cmd = Command::new(env!("CARGO_BIN_EXE_opute-host-agent"));
    cmd.args(args)
        .env_clear()
        .env("PATH", std::env::var("PATH").unwrap_or_default())
        .env("HOME", home)
        .env("XDG_CONFIG_HOME", home.join(".config"))
        .env("OPUTE_REMOTE_AGENT_ID", "host-agent-test-agent")
        .env("OPUTE_HOST_AGENT_INSTANCE_ROOT", home.join("instance"))
        .env("OPUTE_STANDALONE_STATE_DIR", state)
        .env("MCP_AUTH_TOKEN", BEARER)
        .env("HOST_MCP_PORT", port.to_string());
    for (k, v) in env {
        cmd.env(k, v);
    }
    cmd
}

/// Whether this agent, and not another listener, answers on `port`.
pub fn serving(port: u16) -> bool {
    let Ok(mut stream) = TcpStream::connect(("127.0.0.1", port)) else {
        return false;
    };
    let _ = stream.set_read_timeout(Some(Duration::from_secs(5)));
    let req = format!(
        "GET /.well-known/oauth-protected-resource/mcp HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nConnection: close\r\n\r\n"
    );
    let mut raw = String::new();
    stream.write_all(req.as_bytes()).is_ok()
        && stream.read_to_string(&mut raw).is_ok()
        && raw.starts_with("HTTP/1.1 200")
        && raw.contains(&format!("127.0.0.1:{port}/mcp"))
}

/// Start the agent on a fresh port. Each agent also opens provider listeners
/// on ephemeral ports, so a drawn port can be taken before the agent binds
/// it: that start is retried on another port.
pub fn start(env: &[(&str, &str)], args: &[&str]) -> Agent {
    for _ in 0..5 {
        let dir = tempfile::tempdir().unwrap();
        let (home, state, port) = (
            dir.path().join("home"),
            dir.path().join("state"),
            free_port(),
        );
        let log = dir.path().join("agent.log");
        let mut child = command(&home, &state, port, env, args)
            .stdout(Stdio::null())
            .stderr(std::fs::File::create(&log).unwrap())
            .spawn()
            .unwrap();
        let deadline = Instant::now() + Duration::from_secs(30);
        loop {
            if child.try_wait().unwrap().is_some() {
                let stderr = std::fs::read_to_string(&log).unwrap_or_default();
                if stderr.contains("address already in use")
                    || stderr.contains("Address already in use")
                {
                    break;
                }
                panic!("agent exited before serving; stderr:\n{stderr}");
            }
            if serving(port) {
                return Agent {
                    child,
                    port,
                    state,
                    home,
                    dir,
                };
            }
            if Instant::now() > deadline {
                let _ = child.kill();
                let _ = child.wait();
                panic!(
                    "agent did not start serving; stderr:\n{}",
                    std::fs::read_to_string(&log).unwrap_or_default()
                );
            }
            std::thread::sleep(Duration::from_millis(50));
        }
    }
    panic!("no free port held for the agent in five attempts");
}

pub struct Reply {
    pub status: u16,
    pub headers: String,
    pub body: String,
}

pub fn http(port: u16, method: &str, path: &str, headers: &[(&str, &str)], body: &str) -> Reply {
    let mut stream = TcpStream::connect(("127.0.0.1", port)).unwrap();
    stream
        .set_read_timeout(Some(Duration::from_secs(60)))
        .unwrap();
    let mut req = format!(
        "{method} {path} HTTP/1.1\r\nConnection: close\r\nContent-Length: {}\r\n",
        body.len()
    );
    // A caller's Host (a tunnel's public host) replaces the loopback one.
    if !headers.iter().any(|(k, _)| k.eq_ignore_ascii_case("Host")) {
        req.push_str(&format!("Host: 127.0.0.1:{port}\r\n"));
    }
    for (k, v) in headers {
        req.push_str(&format!("{k}: {v}\r\n"));
    }
    req.push_str("\r\n");
    req.push_str(body);
    stream.write_all(req.as_bytes()).unwrap();
    let mut raw = Vec::new();
    stream.read_to_end(&mut raw).unwrap();
    let text = String::from_utf8_lossy(&raw).into_owned();
    let (head, body) = text.split_once("\r\n\r\n").unwrap_or((&text, ""));
    let status = head
        .split_whitespace()
        .nth(1)
        .and_then(|s| s.parse().ok())
        .unwrap_or(0);
    let body = if head
        .to_ascii_lowercase()
        .contains("transfer-encoding: chunked")
    {
        dechunk(body)
    } else {
        body.to_string()
    };
    Reply {
        status,
        headers: head.to_string(),
        body,
    }
}

pub fn dechunk(mut body: &str) -> String {
    let mut out = String::new();
    while let Some((size, rest)) = body.split_once("\r\n") {
        let n = usize::from_str_radix(size.trim(), 16).unwrap_or(0);
        if n == 0 {
            break;
        }
        out.push_str(&rest[..n]);
        body = rest[n..].trim_start_matches("\r\n");
    }
    out
}

pub fn rpc(
    agent: &Agent,
    token: &str,
    method: &str,
    params: serde_json::Value,
) -> serde_json::Value {
    let mut params = params;
    params["_meta"] = serde_json::json!({
        "io.modelcontextprotocol/protocolVersion": "2026-07-28",
        "io.modelcontextprotocol/clientCapabilities": {},
        "io.modelcontextprotocol/clientInfo": {"name": "host-agent-test", "version": "1"}
    });
    let name = params["name"].as_str().unwrap_or_default().to_string();
    let body = serde_json::json!({"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
        .to_string();
    let auth = format!("Bearer {token}");
    let mut headers = vec![
        ("Authorization", auth.as_str()),
        ("Content-Type", "application/json"),
        ("Accept", "application/json, text/event-stream"),
        ("MCP-Protocol-Version", "2026-07-28"),
        ("Mcp-Method", method),
    ];
    if !name.is_empty() {
        headers.push(("Mcp-Name", name.as_str()));
    }
    let reply = http(agent.port, "POST", "/mcp", &headers, &body);
    assert_eq!(
        reply.status, 200,
        "{method}: {} {}",
        reply.headers, reply.body
    );
    let json = reply
        .body
        .lines()
        .find_map(|l| l.strip_prefix("data: "))
        .unwrap_or(&reply.body)
        .to_string();
    serde_json::from_str(&json).unwrap()
}

pub fn form(pairs: &[(&str, &str)]) -> String {
    pairs
        .iter()
        .map(|(k, v)| {
            let enc: String = v
                .bytes()
                .map(|b| match b {
                    b'A'..=b'Z' | b'a'..=b'z' | b'0'..=b'9' | b'-' | b'_' | b'.' | b'~' => {
                        (b as char).to_string()
                    }
                    _ => format!("%{b:02X}"),
                })
                .collect();
            format!("{k}={enc}")
        })
        .collect::<Vec<_>>()
        .join("&")
}

pub fn resource(agent: &Agent) -> String {
    format!("http://127.0.0.1:{}/mcp", agent.port)
}

pub fn secret(agent: &Agent, client: &str) -> String {
    let raw = std::fs::read_to_string(
        agent
            .state
            .join("credentials")
            .join(format!("{client}.json")),
    )
    .unwrap();
    serde_json::from_str::<serde_json::Value>(&raw).unwrap()["client_secret"]
        .as_str()
        .unwrap()
        .to_string()
}

/// `client_credentials` for a listed client; `scope` empty asks for nothing.
pub fn client_token(agent: &Agent, client: &str, scope: &str) -> Reply {
    let basic = base64::engine::general_purpose::STANDARD
        .encode(format!("{client}:{}", secret(agent, client)));
    let auth = format!("Basic {basic}");
    let mut pairs = vec![("grant_type", "client_credentials"), ("resource", "")];
    let res = resource(agent);
    pairs[1].1 = &res;
    if !scope.is_empty() {
        pairs.push(("scope", scope));
    }
    http(
        agent.port,
        "POST",
        "/oauth/token",
        &[
            ("Authorization", &auth),
            ("Content-Type", "application/x-www-form-urlencoded"),
        ],
        &form(&pairs),
    )
}

pub fn access_token(reply: &Reply) -> String {
    assert_eq!(reply.status, 200, "{} {}", reply.headers, reply.body);
    serde_json::from_str::<serde_json::Value>(&reply.body).unwrap()["access_token"]
        .as_str()
        .unwrap()
        .to_string()
}

/// Everything the agent has written to stderr so far.
pub fn log(agent: &Agent) -> String {
    std::fs::read_to_string(agent.dir.path().join("agent.log")).unwrap_or_default()
}
