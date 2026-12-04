//! Composition root: configuration check and the ordered server lifecycle.
//!
//! Startup opens resources in the Go baseline's order and stops at the first
//! failure, before any listener exists:
//!
//! ```text
//!   config.Load → Validate → platform check
//!     → instance lock (host-agent.lock, D25)
//!     → resource coordinator lock dir (0700)
//!     → state store (state.db)
//!     → authz store (authz.sqlite, built-in clients)
//!     → "HTTP transport listening" → bind → serve until SIGINT/SIGTERM
//! ```
//!
//! Every opened resource is owned by a local that is dropped in reverse
//! order, so a failure at any stage releases what earlier stages opened (and
//! checkpoints the SQLite WAL) exactly once.

use std::io::Write;
use std::net::{SocketAddr, ToSocketAddrs};
use std::path::Path;

use crate::config::{Config, Env};
use crate::goerr::{self, Result};
use crate::store::{AuthzStore, StateStore};

/// Fault injection for lifecycle tests: fail the named startup stage. The
/// public entry points always pass `None`, so it is not a runtime surface.
fn inject_fault(fault: Option<&str>, stage: &str) -> Result<()> {
    if fault == Some(stage) {
        return Err(go_err!("injected fault at {stage}"));
    }
    Ok(())
}

fn require_supported_platform() -> Result<()> {
    if cfg!(target_os = "linux") {
        Ok(())
    } else {
        Err(go_err!(
            "opute-host-agent requires Linux (native or WSL); unsupported platform {}",
            goerr::quote(std::env::consts::OS)
        ))
    }
}

/// `app.validateConfig`.
fn validate(cfg: &Config) -> Result<()> {
    cfg.validate()?;
    // Every provider value normalizes to incus; Validate already rejected
    // anything else, so only the platform guard remains.
    require_supported_platform()
}

/// `app.Check`: validate configuration and state access without a listener.
pub fn check(env: &Env) -> Result<()> {
    let cfg = Config::load(env);
    validate(&cfg)?;
    // state.Open creates tables, so check refuses next to a live agent too.
    let _lock = acquire_instance_lock(&cfg)?;
    let mut store = StateStore::open(&cfg.standalone_state_dir)?;
    store.close();
    Ok(())
}

/// The host runtime resources `app.NewRuntime` opens before any transport.
pub struct Runtime {
    pub config: Config,
    // Field order is drop order: state is released before anything declared
    // later in `run` (which is dropped first because locals drop in reverse).
    pub state: std::sync::Arc<std::sync::Mutex<StateStore>>,
    // Declared last, so it is released after everything the runtime opened.
    _lock: InstanceLock,
}

/// `instancelock.FileName`: the lock file created in each locked root.
pub(crate) const LOCK_FILE_NAME: &str = "host-agent.lock";

/// `instancelock.Lock`: one process per instance state. An exclusive,
/// non-blocking flock on host-agent.lock in each state root, taken before
/// any store is opened or a port bound and held for the life of the
/// process. The kernel releases it when the process exits, so a crashed
/// agent leaves no stale lock and the file itself is never deleted.
pub(crate) struct InstanceLock {
    files: Vec<nix::fcntl::Flock<std::fs::File>>,
}

impl Drop for InstanceLock {
    /// `Lock.Release`: unlock and close in reverse order.
    fn drop(&mut self) {
        while let Some(file) = self.files.pop() {
            drop(file);
        }
    }
}

impl InstanceLock {
    /// `instancelock.Acquire`: lock host-agent.lock in each root, in the
    /// order given, creating a missing root (0700) and lock file (0600). It
    /// never waits; on a refusal every lock already taken is released.
    /// Roots that resolve to the same directory are locked once.
    pub(crate) fn acquire(roots: &[&Path]) -> Result<InstanceLock> {
        use nix::errno::Errno;
        use nix::fcntl::{Flock, FlockArg};
        use std::os::unix::fs::OpenOptionsExt;
        let mut lock = InstanceLock { files: Vec::new() };
        let mut seen: Vec<String> = Vec::new();
        for root in roots {
            let raw = root.to_string_lossy();
            let dir = crate::hostread::absolute(&raw).map_err(|e| {
                go_err!(
                    "resolve host agent instance root {}: {e}",
                    goerr::quote(&raw)
                )
            })?;
            if seen.contains(&dir) {
                continue;
            }
            seen.push(dir.clone());
            goerr::mkdir_all(Path::new(&dir), 0o700)
                .map_err(|e| go_err!("create host agent instance root: {e}"))?;
            let path = format!("{dir}/{LOCK_FILE_NAME}");
            let file = std::fs::OpenOptions::new()
                .read(true)
                .write(true)
                .create(true)
                .truncate(false)
                .mode(0o600)
                .open(&path)
                .map_err(|e| {
                    go_err!(
                        "open host agent instance lock: {}",
                        goerr::path_error("open", Path::new(&path), &e)
                    )
                })?;
            let mut file = file;
            loop {
                match Flock::lock(file, FlockArg::LockExclusiveNonblock) {
                    Ok(held) => {
                        lock.files.push(held);
                        break;
                    }
                    Err((back, Errno::EINTR)) => file = back,
                    Err((_, Errno::EWOULDBLOCK)) => {
                        return Err(go_err!(
                            "host agent instance is already in use: {path} is locked by another process"
                        ));
                    }
                    Err((_, errno)) => {
                        return Err(go_err!(
                            "lock host agent instance {path}: {}",
                            goerr::errno_text(&std::io::Error::from(errno))
                        ));
                    }
                }
            }
        }
        Ok(lock)
    }
}

/// `instancelock.Within`: whether path lies inside root (or is root) once
/// both are absolute.
fn within(root: &Path, path: &Path) -> bool {
    let (Ok(root), Ok(path)) = (
        crate::hostread::absolute(&root.to_string_lossy()),
        crate::hostread::absolute(&path.to_string_lossy()),
    ) else {
        return false;
    };
    root == "/" || path == root || path.starts_with(&format!("{root}/"))
}

/// `app.acquireInstanceLock`: the instance root, then the standalone state
/// and SQLite database roots when they lie outside it, in that fixed order.
fn acquire_instance_lock(cfg: &Config) -> Result<InstanceLock> {
    let mut roots: Vec<&Path> = vec![&cfg.instance_root];
    for root in [&cfg.standalone_state_dir, &cfg.sqlite_database_root] {
        if !root.as_os_str().is_empty() && !within(&cfg.instance_root, root) {
            roots.push(root);
        }
    }
    InstanceLock::acquire(&roots)
}

/// `app.NewRuntime` for M1: validation, coordinator lock dir, state store.
pub fn new_runtime(env: &Env) -> Result<Runtime> {
    new_runtime_with(env, None)
}

fn new_runtime_with(env: &Env, fault: Option<&str>) -> Result<Runtime> {
    let cfg = Config::load(env);
    validate(&cfg)?;
    // One process per instance state: taken before any store is opened or a
    // port bound, and held until the runtime is dropped.
    let lock = acquire_instance_lock(&cfg)?;
    inject_fault(fault, "coordinator")?;
    goerr::mkdir_all(&cfg.host_resource_lock_dir, 0o700)?;
    inject_fault(fault, "state")?;
    let state = StateStore::open(&cfg.standalone_state_dir)?;
    Ok(Runtime {
        config: cfg,
        state: std::sync::Arc::new(std::sync::Mutex::new(state)),
        _lock: lock,
    })
}

/// A Go `log/slog` TextHandler line at INFO level.
pub(crate) fn log_info(stderr: &mut dyn Write, msg: &str, attrs: &[(&str, &str)]) {
    let mut line = format!("time={} level=INFO msg={}", slog_time(), slog_value(msg));
    for (k, v) in attrs {
        line.push_str(&format!(" {k}={}", slog_value(v)));
    }
    let _ = writeln!(stderr, "{line}");
    let _ = stderr.flush();
}

/// A Go `log/slog` TextHandler line at ERROR level.
pub(crate) fn log_error(stderr: &mut dyn Write, msg: &str, attrs: &[(&str, &str)]) {
    let mut line = format!("time={} level=ERROR msg={}", slog_time(), slog_value(msg));
    for (k, v) in attrs {
        line.push_str(&format!(" {k}={}", slog_value(v)));
    }
    let _ = writeln!(stderr, "{line}");
    let _ = stderr.flush();
}

/// A Go `log/slog` TextHandler line at WARN level.
pub(crate) fn log_warn(stderr: &mut dyn Write, msg: &str, attrs: &[(&str, &str)]) {
    let mut line = format!("time={} level=WARN msg={}", slog_time(), slog_value(msg));
    for (k, v) in attrs {
        line.push_str(&format!(" {k}={}", slog_value(v)));
    }
    let _ = writeln!(stderr, "{line}");
    let _ = stderr.flush();
}

fn slog_value(v: &str) -> String {
    let needs_quote = v.is_empty()
        || v.chars()
            .any(|c| c == ' ' || c == '=' || c == '"' || c.is_control());
    if needs_quote {
        goerr::quote(v)
    } else {
        v.to_string()
    }
}

/// slog's default time format, "2006-01-02T15:04:05.000Z07:00", in UTC.
fn slog_time() -> String {
    let now = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .unwrap_or_default();
    let secs = now.as_secs() as i64;
    let millis = now.subsec_millis();
    let days = secs.div_euclid(86_400);
    let rem = secs.rem_euclid(86_400);
    let (y, m, d) = civil_from_days(days);
    format!(
        "{y:04}-{m:02}-{d:02}T{:02}:{:02}:{:02}.{millis:03}Z",
        rem / 3600,
        (rem % 3600) / 60,
        rem % 60
    )
}

/// Howard Hinnant's days-to-civil algorithm.
pub(crate) fn civil_from_days(z: i64) -> (i64, u32, u32) {
    let z = z + 719_468;
    let era = z.div_euclid(146_097);
    let doe = z.rem_euclid(146_097);
    let yoe = (doe - doe / 1460 + doe / 36_524 - doe / 146_096) / 365;
    let y = yoe + era * 400;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let d = (doy - (153 * mp + 2) / 5 + 1) as u32;
    let m = if mp < 10 { mp + 3 } else { mp - 9 } as u32;
    (if m <= 2 { y + 1 } else { y }, m, d)
}

/// Go `net.SplitHostPort` + `net.Listen("tcp", addr)` address resolution,
/// with Go's error text.
fn resolve_listen_addr(addr: &str) -> Result<Vec<SocketAddr>> {
    let fail = |reason: &str| go_err!("listen tcp: address {addr}: {reason}");
    let (host, port) = if let Some(rest) = addr.strip_prefix('[') {
        let end = rest
            .find(']')
            .ok_or_else(|| fail("missing ']' in address"))?;
        let host = &rest[..end];
        let after = &rest[end + 1..];
        let port = after
            .strip_prefix(':')
            .ok_or_else(|| fail("missing port in address"))?;
        (host.to_string(), port.to_string())
    } else {
        let idx = addr
            .rfind(':')
            .ok_or_else(|| fail("missing port in address"))?;
        let host = &addr[..idx];
        if host.contains(':') {
            return Err(fail("too many colons in address"));
        }
        (host.to_string(), addr[idx + 1..].to_string())
    };
    let port: u16 = match port.parse::<u32>() {
        Ok(p) if p <= 65_535 => p as u16,
        _ => return Err(go_err!("listen tcp: address {port}: invalid port")),
    };
    let host = if host.is_empty() {
        "0.0.0.0".to_string()
    } else {
        host
    };
    (host.as_str(), port)
        .to_socket_addrs()
        .map(|it| it.collect())
        .map_err(|_| go_err!("listen tcp: lookup {host}: no such host"))
}

/// `app.Run`: build the runtime, open authz, bind, and serve until SIGINT or
/// SIGTERM. A graceful stop returns `Ok`, which exits 0 like Go.
/// `allow_mutations` is `--allow-mutations`: whether the bootstrap bearer
/// may mutate (D55).
pub fn run(env: &Env, allow_mutations: bool, stderr: &mut dyn Write) -> Result<()> {
    run_with(env, allow_mutations, stderr, None)
}

fn run_with(
    env: &Env,
    allow_mutations: bool,
    stderr: &mut dyn Write,
    fault: Option<&str>,
) -> Result<()> {
    let runtime = new_runtime_with(env, fault)?;
    let mut cfg = runtime.config.clone();
    cfg.allow_mutations = allow_mutations;
    let authz_dir = if cfg.standalone_state_dir.as_os_str().is_empty() {
        cfg.instance_root.clone()
    } else {
        cfg.standalone_state_dir.clone()
    };
    inject_fault(fault, "authz")?;
    let authz = AuthzStore::open(&authz_dir, &cfg.oauth_clients)?;

    let addr = format!("{}:{}", cfg.host_mcp_bind_host, cfg.host_mcp_port);
    if addr.ends_with(":0") {
        return Err(go_err!(
            "HOST_MCP_PORT must be positive for direct HTTP mode"
        ));
    }
    let server = http_server(&cfg, authz, runtime.state.clone())?;
    // The effective profile, once, from the agent's own settings only.
    log_info(
        stderr,
        "serving profile",
        &[
            ("bind", &cfg.host_mcp_bind_host),
            ("port", &cfg.host_mcp_port.to_string()),
            (
                "bearer_mutations",
                if cfg.allow_mutations { "true" } else { "false" },
            ),
        ],
    );
    log_info(stderr, "HTTP transport listening", &[("addr", &addr)]);
    inject_fault(fault, "listener")?;
    let result = serve(&addr, server.clone());
    close(&runtime, &server);
    result
}

/// The shutdown after the transport has stopped accepting requests.
fn close(runtime: &Runtime, server: &crate::transport::Server) {
    // Drain accepted task workers before checkpointing/closing the store; a
    // terminal in-memory task may still have its final operation and
    // snapshot writes pending.
    if let Ok(mut workers) = server.task_workers.lock() {
        for worker in workers.drain(..) {
            let _ = worker.join();
        }
    }
    // Accepted work has finished: built-in services go last of all services.
    crate::builtin::dispose(&server.providers.activation.mounts);
    // Reverse order: transport has stopped; release authz, then state.
    if let Ok(mut authz) = server.authz.lock() {
        authz.close();
    }
    if let Ok(mut state) = runtime.state.lock() {
        state.close();
    }
}

/// `app.NewRuntime` plus Go's `hostToolCaller`, for the CLI's operation
/// commands: the server `run` serves, composed the same way but with no
/// listener. `work` runs off the runtime thread, as a `tools/call` handler
/// does, once the provider runtime is bound and restored providers have
/// reconnected; the shutdown is `run`'s.
pub fn with_local_server<T: Send + 'static>(
    env: &Env,
    work: impl FnOnce(&std::sync::Arc<crate::transport::Server>) -> T + Send + 'static,
) -> Result<T> {
    let runtime = new_runtime(env)?;
    let cfg = runtime.config.clone();
    let authz_dir = if cfg.standalone_state_dir.as_os_str().is_empty() {
        cfg.instance_root.clone()
    } else {
        cfg.standalone_state_dir.clone()
    };
    let authz = AuthzStore::open(&authz_dir, &cfg.oauth_clients)?;
    let server = http_server(&cfg, authz, runtime.state.clone())?;
    let local = server.clone();
    let result = std::thread::Builder::new()
        .name("local".into())
        .stack_size(256 << 20)
        .spawn(move || {
            let rt = tokio::runtime::Builder::new_current_thread()
                .enable_io()
                .enable_time()
                .build()
                .map_err(|e| go_err!("start runtime: {e}"))?;
            rt.block_on(async move {
                local.providers.bind(&local);
                // A one-shot call does not wait for a provider that is down.
                local.providers.reconnect_restored().await;
                tokio::task::spawn_blocking(move || work(&local))
                    .await
                    .map_err(|_| go_err!("local tool call panicked"))
            })
        })
        .map_err(|e| go_err!("start runtime: {e}"))?
        .join()
        .unwrap_or_else(|_| Err(go_err!("local runtime panicked")));
    close(&runtime, &server);
    result
}

/// `ToolNamePrefix`: the first 8 hex digits of UUIDv5(namespace, agent id).
pub fn tool_name_prefix(agent_id: &str) -> String {
    let agent_id = agent_id.trim();
    if agent_id.is_empty() {
        return String::new();
    }
    let dns: [u8; 16] = [
        0x6b, 0xa7, 0xb8, 0x10, 0x9d, 0xad, 0x11, 0xd1, 0x80, 0xb4, 0x00, 0xc0, 0x4f, 0xd4, 0x30,
        0xc8,
    ];
    let namespace = uuid_v5(&dns, b"opute.host-agent.mcp-tool-prefix");
    hex::encode(&uuid_v5(&namespace, agent_id.as_bytes())[..4])
}

fn uuid_v5(namespace: &[u8; 16], name: &[u8]) -> [u8; 16] {
    use sha1::Digest;
    let mut h = sha1::Sha1::new();
    h.update(namespace);
    h.update(name);
    let digest = h.finalize();
    let mut out = [0u8; 16];
    out.copy_from_slice(&digest[..16]);
    out[6] = (out[6] & 0x0f) | 0x50;
    out[8] = (out[8] & 0x3f) | 0x80;
    out
}

/// `transport.NewHTTPServer` options as `app.Run` fills them.
pub(crate) fn http_server(
    cfg: &Config,
    authz: AuthzStore,
    state: std::sync::Arc<std::sync::Mutex<StateStore>>,
) -> Result<std::sync::Arc<crate::transport::Server>> {
    compose(cfg, authz, state, None)
}

/// The composition root: the server's owners, the built-in provider mounted
/// in the service context, and the server they are bound to. A fixture may
/// supply the catalog publication the server and its providers share.
pub(crate) fn compose(
    cfg: &Config,
    authz: AuthzStore,
    state: std::sync::Arc<std::sync::Mutex<StateStore>>,
    publication: Option<std::sync::Arc<crate::provider::publication::Publication>>,
) -> Result<std::sync::Arc<crate::transport::Server>> {
    let prefix = if cfg.prefix_tool_names {
        tool_name_prefix(&cfg.remote_agent_id)
    } else {
        String::new()
    };
    let implementation_name = if prefix.is_empty() {
        "host-agent".to_string()
    } else {
        format!("host-agent-{prefix}")
    };
    let identity = cfg.identity.as_ref().ok();
    let catalog = crate::catalog::served();
    let publication = publication.unwrap_or_else(|| {
        std::sync::Arc::new(crate::provider::publication::Publication::new(
            std::sync::Arc::new(crate::catalog::registry::Registry::native(
                catalog.clone(),
                Default::default(),
            )),
        ))
    });
    let providers = crate::provider::runtime::Runtime::new(publication.clone(), state.clone())
        .map_err(|error| go_err!("initialize provider callback delegation: {error}"))?;
    // `restoreTasks`: rebuild the in-memory registry from the durable
    // snapshots before anything can observe it.
    let tasks = crate::tasks::Registry::default();
    let snapshots = state
        .lock()
        .map_err(|_| go_err!("restore MCP tasks: state store lock poisoned"))?
        .list_task_snapshots()
        .map_err(|e| go_err!("restore MCP tasks: {e}"))?;
    for snapshot in &snapshots {
        tasks.restore_snapshot(snapshot);
    }
    // Every restored terminal task's operation row reports its status: a
    // task snapshotted mid-flight comes back failed, and a row Go v0.2.4
    // left `working` beside a terminal snapshot is corrected, rather than
    // read as `unknown` (D28, Q5 and Q25).
    {
        let store = state
            .lock()
            .map_err(|_| go_err!("restore MCP tasks: state store lock poisoned"))?;
        for snapshot in &snapshots {
            let id = snapshot
                .get("taskId")
                .and_then(serde_json::Value::as_str)
                .unwrap_or("");
            let Some(task) = tasks
                .get(id)
                .filter(|t| matches!(t.status, "completed" | "failed" | "cancelled"))
            else {
                continue;
            };
            let row = store.get_operation(id).ok().flatten();
            let recorded = row
                .as_ref()
                .and_then(|r| r.get("status"))
                .and_then(serde_json::Value::as_str);
            if recorded != Some(task.status) {
                let _ = store.save_registry_task_snapshot(
                    id,
                    &task.tool_name,
                    &task.description,
                    &crate::tools::task_document(&task),
                );
            }
        }
    }
    // The reservation owners that died with the previous process: terminal
    // tasks, and plan runs no process executes (reclaimed below).
    let mut ownerless = tasks.terminal_ids();
    ownerless.extend(
        state
            .lock()
            .map_err(|_| go_err!("reclaim plan run reservations: state store lock poisoned"))?
            .stopped_plan_run_ids()
            .map_err(|e| go_err!("reclaim plan run reservations: {e}"))?,
    );
    let host = crate::tools::Host {
        consoles: Default::default(),
        env: cfg.env.clone(),
        incus: crate::incus::Incus {
            binary: crate::incus::provider_binary(&cfg.env),
            env: cfg.env.clone(),
            instance_id: cfg.instance_id.clone(),
            ownership_mode: cfg.ownership_mode.clone(),
            agent_id: cfg.remote_agent_id.clone(),
            tenant_id: cfg.tenant_id.clone(),
            network_name: cfg.incus_network_name.trim().to_string(),
            network_address: cfg.incus_network_address.trim().to_string(),
        },
        coordinator: crate::resource::Coordinator {
            lock_dir: cfg.host_resource_lock_dir.clone(),
            disk_paths: cfg.host_resource_disk_paths.clone(),
            policy_revision: cfg.host_resource_policy_revision.clone(),
            min_available_memory_bytes: cfg.host_resource_min_memory_bytes,
            min_available_disk_bytes: cfg.host_resource_min_disk_bytes,
            cpu_capacity_cores: cfg.host_resource_cpu_capacity,
            memory_capacity_bytes: cfg.host_resource_memory_capacity,
            disk_capacity_bytes: cfg.host_resource_disk_capacity,
            task_capacity: cfg.host_resource_task_capacity,
            enforcement_env: cfg.env.clone(),
            max_normal: if cfg.host_resource_max_normal > 0 {
                cfg.host_resource_max_normal
            } else {
                2
            },
            max_heavy: if cfg.host_resource_max_heavy > 0 {
                cfg.host_resource_max_heavy
            } else {
                1
            },
            fail_closed: cfg.host_resource_fail_closed,
        },
        state,
        tenant_id: cfg.tenant_id.clone(),
        agent_id: cfg.remote_agent_id.clone(),
        instance_id: cfg.instance_id.clone(),
        shared_host_owner_instance: cfg.shared_host_owner_instance.clone(),
        instance_root: cfg.instance_root.to_string_lossy().into_owned(),
        mcp_port: cfg.host_mcp_port,
        reset_checkpoint_path: if cfg.relay_config_dir.as_os_str().is_empty() {
            String::new()
        } else {
            cfg.relay_config_dir
                .join("incus-reset-checkpoint.json")
                .display()
                .to_string()
        },
        oci_storage_policy_path: if cfg.host_resource_lock_dir.as_os_str().is_empty() {
            "oci-storage-policy.json".into()
        } else {
            cfg.host_resource_lock_dir
                .join("oci-storage-policy.json")
                .display()
                .to_string()
        },
        relays: Default::default(),
        postgres_relay_dir: if cfg.relay_config_dir.as_os_str().is_empty() {
            String::new()
        } else {
            cfg.relay_config_dir
                .join("postgresql-service-relays")
                .display()
                .to_string()
        },
        sqlite_root: cfg.sqlite_database_root.display().to_string(),
        postgres: Default::default(),
        llm: Default::default(),
        relay_config_dir: cfg.relay_config_dir.display().to_string(),
        cluster_adopter: Default::default(),
    };
    // `reclaimTerminalTaskReservations`: a reservation whose task is now
    // terminal lost its owner with the previous process. So did one bound to
    // a plan run no process executes, whose task was never persisted (D28,
    // Q15).
    host.coordinator
        .reclaim_terminal_task_reservations(&ownerless)
        .map_err(|e| go_err!("reclaim terminal task reservations: {e}"))?;
    // Decision D14: the host's own capabilities are services in the same
    // context as provider generations, mounted before any generation is
    // restored so disposal runs in reverse.
    let handle = crate::builtin::ServerHandle::default();
    crate::builtin::mount(
        &providers.activation.mounts,
        crate::builtin::services(&host, &handle),
    )
    .map_err(|e| go_err!("mount built-in services: {e}"))?;
    providers
        .restore()
        .map_err(|e| go_err!("restore provider generations: {e}"))?;
    let server = std::sync::Arc::new(crate::transport::Server {
        instance_id: cfg.instance_id.clone(),
        local_instance_id: cfg.standalone_instance_id.clone(),
        agent_id: cfg.remote_agent_id.clone(),
        tool_prefix: prefix,
        implementation_name,
        version: crate::cli::VERSION.to_string(),
        fingerprint: identity.map(|i| {
            (
                i.fingerprint.clone(),
                i.fingerprint_version.clone(),
                i.fingerprint_source.clone(),
            )
        }),
        execution_context: identity.map(|i| {
            (
                i.execution_context.id.clone(),
                i.execution_context.kind.clone(),
                i.execution_context.display_name.clone(),
            )
        }),
        allow_legacy_handshake: cfg.allow_legacy_handshake,
        disable_localhost_protection: cfg.disable_localhost_protection,
        bootstrap_token: cfg.mcp_auth_token.trim().to_string(),
        authz: std::sync::Mutex::new(authz),
        grant_backoff: crate::oauth::Backoff::default(),
        catalog: publication,
        providers,
        allow_mutations: cfg.allow_mutations,
        client_grants: cfg.oauth_grants.iter().cloned().collect(),
        host,
        tasks,
        task_workers: std::sync::Mutex::new(Vec::new()),
        task_starts: Default::default(),
        health_observer: Box::new(crate::hostobs::health_observer(
            cfg.env.clone(),
            cfg.instance_id.clone(),
            cfg.ownership_mode.clone(),
        )),
    });
    handle.bind(&server);
    Ok(server)
}

/// Serve until SIGINT or SIGTERM. The runtime runs on its own thread with a
/// large stack: Go accepts JSON nested 10000 levels deep, and the request
/// decoder recurses once per level.
fn serve(addr: &str, server: std::sync::Arc<crate::transport::Server>) -> Result<()> {
    let addrs = resolve_listen_addr(addr)?;
    let addr = addr.to_string();
    let worker = std::thread::Builder::new()
        .name("http".into())
        .stack_size(256 << 20)
        .spawn(move || {
            let rt = tokio::runtime::Builder::new_current_thread()
                .enable_io()
                .enable_time()
                .build()
                .map_err(|e| go_err!("start runtime: {e}"))?;
            rt.block_on(accept_loop(&addrs, &addr, server))
        })
        .map_err(|e| go_err!("start runtime: {e}"))?;
    worker
        .join()
        .unwrap_or_else(|_| Err(go_err!("http runtime panicked")))
}

async fn accept_loop(
    addrs: &[SocketAddr],
    addr: &str,
    server: std::sync::Arc<crate::transport::Server>,
) -> Result<()> {
    server.providers.bind(&server);
    let pending = server.providers.reconnect_restored().await;
    server.providers.retry_restored(pending);
    let listener = tokio::net::TcpListener::from_std(go_listen(addrs, addr)?)
        .map_err(|e| go_err!("listen tcp {addr}: {e}"))?;
    let mut sigint = tokio::signal::unix::signal(tokio::signal::unix::SignalKind::interrupt())
        .map_err(|e| go_err!("install signal handler: {e}"))?;
    let mut sigterm = tokio::signal::unix::signal(tokio::signal::unix::SignalKind::terminate())
        .map_err(|e| go_err!("install signal handler: {e}"))?;
    let local = tokio::task::LocalSet::new();
    local
        .run_until(async move {
            // Go's app.Run: on SIGINT or SIGTERM, httpSrv.Shutdown(ctx) with
            // no deadline (stop accepting, close idle connections, wait for
            // in-flight requests), then the deferred closes run.
            let (draining, shutdown) = tokio::sync::watch::channel(false);
            let mut connections: Vec<tokio::task::JoinHandle<()>> = Vec::new();
            // D42: the audit is pruned at start and every 60 seconds, off the
            // request path.
            let pruner = {
                let retention = crate::store::AuditRetention::from_env(&server.host.env);
                let state = server.host.state.clone();
                tokio::task::spawn_local(async move {
                    let mut tick = tokio::time::interval(std::time::Duration::from_secs(60));
                    loop {
                        tick.tick().await;
                        let (state, retention) = (state.clone(), retention.clone());
                        let _ = tokio::task::spawn_blocking(move || {
                            if let Ok(store) = state.lock() {
                                let _ = store.prune_audit(&retention, std::time::SystemTime::now());
                            }
                        })
                        .await;
                    }
                })
            };
            loop {
                tokio::select! {
                    _ = sigint.recv() => break,
                    _ = sigterm.recv() => break,
                    accepted = listener.accept() => {
                        if let Ok((stream, _)) = accepted {
                            let server = server.clone();
                            connections.retain(|c| !c.is_finished());
                            connections.push(tokio::task::spawn_local(crate::http1::serve_conn_draining(
                                stream,
                                move |req, body| crate::transport::route(server.clone(), req, body),
                                shutdown.clone(),
                            )));
                        }
                    }
                }
            }
            drop(listener);
            pruner.abort();
            let _ = draining.send(true);
            for connection in connections {
                let _ = connection.await;
            }
            crate::tools::close_task_starts(&server);
            server.host.consoles.close_all();
            server.providers.close().await;
            Ok(())
        })
        .await
}

/// `net.Listen("tcp", addr)` with Go's socket choices (`ipsock_posix.go`):
///
/// ```text
///   pick one address:  bracketed host → first non-IPv4, else first IPv4
///   wildcard host (empty, ::) and the kernel maps IPv4 into IPv6
///       → AF_INET6 bound to [::]:P, IPV6_V6ONLY=0   (one dual-stack socket)
///   0.0.0.0 → AF_INET only (D28, Q14; Go makes it dual-stack too)
///   otherwise → the address's own family; AF_INET6 still gets IPV6_V6ONLY=0
///   SO_REUSEADDR, backlog = /proc/sys/net/core/somaxconn
/// ```
///
pub(crate) fn go_listen(addrs: &[SocketAddr], addr: &str) -> Result<std::net::TcpListener> {
    use socket2::{Domain, Protocol, Socket, Type};
    let chosen = if addr.contains('[') {
        addrs.iter().find(|a| a.is_ipv6())
    } else {
        addrs.iter().find(|a| a.is_ipv4())
    }
    .or_else(|| addrs.first())
    .copied()
    .ok_or_else(|| go_err!("listen tcp {addr}: no suitable address found"))?;
    // D28 (Q14): an explicit `0.0.0.0` binds IPv4 only.
    let ipv4_wildcard = addr
        .rsplit_once(':')
        .is_some_and(|(host, _)| host == "0.0.0.0");
    let local = listen_sockaddr(chosen, !ipv4_wildcard && ipv4_mapped_supported());
    let fail =
        |op: &str, e: std::io::Error| go_err!("listen tcp {addr}: {op}: {}", goerr::errno_text(&e));
    let domain = if local.is_ipv6() {
        Domain::IPV6
    } else {
        Domain::IPV4
    };
    let socket =
        Socket::new(domain, Type::STREAM, Some(Protocol::TCP)).map_err(|e| fail("socket", e))?;
    if local.is_ipv6() {
        socket
            .set_only_v6(false)
            .map_err(|e| fail("setsockopt", e))?;
    }
    socket
        .set_reuse_address(true)
        .map_err(|e| fail("setsockopt", e))?;
    socket.bind(&local.into()).map_err(|e| fail("bind", e))?;
    socket
        .listen(listen_backlog())
        .map_err(|e| fail("listen", e))?;
    socket
        .set_nonblocking(true)
        .map_err(|e| fail("setsockopt", e))?;
    Ok(socket.into())
}

/// Go's `favoriteAddrFamily` for a listener: a wildcard address becomes the
/// IPv6 wildcard when IPv4-mapped IPv6 works, so one socket serves both.
fn listen_sockaddr(chosen: SocketAddr, ipv4_mapped: bool) -> SocketAddr {
    if chosen.ip().is_unspecified() && ipv4_mapped {
        SocketAddr::new(std::net::Ipv6Addr::UNSPECIFIED.into(), chosen.port())
    } else {
        chosen
    }
}

/// Go's `supportsIPv4map` probe: an IPv6 socket with IPV6_V6ONLY=0 can bind
/// `[::ffff:127.0.0.1]:0`.
fn ipv4_mapped_supported() -> bool {
    use socket2::{Domain, Protocol, Socket, Type};
    let Ok(socket) = Socket::new(Domain::IPV6, Type::STREAM, Some(Protocol::TCP)) else {
        return false;
    };
    let mapped: SocketAddr = (std::net::Ipv4Addr::LOCALHOST.to_ipv6_mapped(), 0).into();
    socket.set_only_v6(false).is_ok() && socket.bind(&mapped.into()).is_ok()
}

/// Go's `maxListenerBacklog`: the kernel's somaxconn, else `syscall.SOMAXCONN`.
fn listen_backlog() -> i32 {
    std::fs::read_to_string("/proc/sys/net/core/somaxconn")
        .ok()
        .and_then(|s| s.trim().parse::<u64>().ok())
        .filter(|&n| n > 0)
        .map_or(128, |n| n.min(i32::MAX as u64) as i32)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn env(dir: &std::path::Path, extra: &[(&str, &str)]) -> Env {
        let mut env = Env::from_pairs([
            ("HOME", dir.join("home").to_str().unwrap()),
            ("XDG_CONFIG_HOME", dir.join("xdg").to_str().unwrap()),
            ("OPUTE_REMOTE_AGENT_ID", "agent-under-test"),
            (
                "OPUTE_STANDALONE_STATE_DIR",
                dir.join("state").to_str().unwrap(),
            ),
            ("HOST_MCP_BIND_HOST", "127.0.0.1"),
            ("HOST_MCP_PORT", "1"),
        ]);
        for (k, v) in extra {
            env.set(k, v);
        }
        env
    }

    fn listing(dir: &std::path::Path) -> Vec<String> {
        let mut out = vec![];
        let mut stack = vec![dir.to_path_buf()];
        while let Some(d) = stack.pop() {
            for e in std::fs::read_dir(&d).unwrap() {
                let p = e.unwrap().path();
                out.push(p.strip_prefix(dir).unwrap().display().to_string());
                if p.is_dir() {
                    stack.push(p);
                }
            }
        }
        out.sort();
        out
    }

    #[test]
    fn each_stage_failure_stops_startup_and_releases_earlier_stages() {
        // (fault stage, files that must exist afterwards). The instance lock
        // comes first: its root and the state directory outside it keep
        // their host-agent.lock files.
        const LOCKS: [&str; 6] = [
            "state",
            "state/host-agent.lock",
            "xdg",
            "xdg/instances",
            "xdg/instances/standalone",
            "xdg/instances/standalone/host-agent.lock",
        ];
        let cases: [(&str, &[&str]); 3] = [
            ("coordinator", &LOCKS),
            (
                "state",
                &[&LOCKS[..], &["xdg/host-resource-coordinator"]].concat(),
            ),
            (
                "authz",
                &[
                    &LOCKS[..],
                    &["state/state.db", "xdg/host-resource-coordinator"],
                ]
                .concat(),
            ),
        ];
        for (stage, expected) in cases {
            let dir = tempfile::tempdir().unwrap();
            let env = env(dir.path(), &[]);
            // Resolving identity can cache WSL host evidence before any
            // lifecycle resource is acquired. Account for that baseline;
            // coordinator/state/authz failures must still leave exactly
            // their declared files and close every acquired resource.
            let _ = Config::load(&env);
            let mut expected_files = listing(dir.path());
            expected_files.extend(expected.iter().map(|s| s.to_string()));
            expected_files.sort();
            expected_files.dedup();
            let mut sink = Vec::new();
            let err = run_with(&env, false, &mut sink, Some(stage)).unwrap_err();
            assert_eq!(err.0, format!("injected fault at {stage}"));
            assert!(sink.is_empty(), "{stage}: no listener log before failure");
            assert_eq!(listing(dir.path()), expected_files, "{stage}");
        }
    }

    #[test]
    fn listener_failure_happens_after_the_listening_log_like_go() {
        let dir = tempfile::tempdir().unwrap();
        let env = env(dir.path(), &[]);
        let mut sink = Vec::new();
        assert!(run_with(&env, false, &mut sink, Some("listener")).is_err());
        let log = String::from_utf8(sink).unwrap();
        assert!(
            log.contains(" level=INFO msg=\"HTTP transport listening\" addr=127.0.0.1:1\n"),
            "{log}"
        );
        // The effective profile, once, from the agent's own settings.
        let profile =
            " level=INFO msg=\"serving profile\" bind=127.0.0.1 port=1 bearer_mutations=false\n";
        assert_eq!(log.matches(profile).count(), 1, "{log}");
        let files = listing(dir.path());
        assert!(files.contains(&"state/authz.sqlite".to_string()));
        assert!(
            !files.iter().any(|f| f.ends_with("-wal")),
            "stores closed: {files:?}"
        );
    }

    #[test]
    fn listen_address_errors_match_go() {
        assert_eq!(
            resolve_listen_addr("::1:3014").unwrap_err().0,
            "listen tcp: address ::1:3014: too many colons in address"
        );
        assert_eq!(
            resolve_listen_addr("127.0.0.1:70000").unwrap_err().0,
            "listen tcp: address 70000: invalid port"
        );
        assert_eq!(resolve_listen_addr("[::1]:3014").unwrap().len(), 1);
    }

    #[test]
    fn wildcard_listen_is_dual_stack_when_ipv4_maps() {
        let wild4: SocketAddr = "0.0.0.0:3004".parse().unwrap();
        let wild6: SocketAddr = "[::]:3004".parse().unwrap();
        let loop4: SocketAddr = "127.0.0.1:3014".parse().unwrap();
        assert_eq!(listen_sockaddr(wild4, true), wild6);
        assert_eq!(listen_sockaddr(wild4, false), wild4);
        assert_eq!(listen_sockaddr(wild6, true), wild6);
        assert_eq!(listen_sockaddr(loop4, true), loop4);
        let empty = resolve_listen_addr(":3004").unwrap();
        assert_eq!(listen_sockaddr(empty[0], true), wild6);
    }

    /// D28 (Q14): `0.0.0.0` binds IPv4 only; an empty host and `::` keep
    /// one dual-stack socket.
    #[test]
    fn an_ipv4_wildcard_binds_ipv4_only() {
        let addrs = resolve_listen_addr("0.0.0.0:0").unwrap();
        let listener = go_listen(&addrs, "0.0.0.0:0").unwrap();
        assert!(
            listener.local_addr().unwrap().is_ipv4(),
            "{:?}",
            listener.local_addr()
        );
    }

    #[test]
    fn check_opens_state() {
        let dir = tempfile::tempdir().unwrap();
        check(&env(dir.path(), &[])).unwrap();
        assert!(dir.path().join("state/state.db").exists());
    }

    fn refusal(root: &std::path::Path) -> String {
        format!(
            "host agent instance is already in use: {}/{LOCK_FILE_NAME} is locked by another process",
            root.display()
        )
    }

    #[test]
    fn instance_lock_refuses_second_holder_until_released() {
        use std::os::unix::fs::PermissionsExt;
        let dir = tempfile::tempdir().unwrap();
        let root = dir.path().join("instance");
        let first = InstanceLock::acquire(&[&root]).unwrap();
        let err = InstanceLock::acquire(&[&root]).err().unwrap();
        assert_eq!(err.0, refusal(&root));
        drop(first);
        let second = InstanceLock::acquire(&[&root]).unwrap();
        drop(second);
        let meta = std::fs::metadata(root.join(LOCK_FILE_NAME)).unwrap();
        assert_eq!(meta.permissions().mode() & 0o777, 0o600, "lock file kept");
        let meta = std::fs::metadata(&root).unwrap();
        assert_eq!(meta.permissions().mode() & 0o777, 0o700);
    }

    /// Every file under `root` with its bytes: what a refused start must not change.
    fn files(root: &std::path::Path) -> std::collections::BTreeMap<std::path::PathBuf, Vec<u8>> {
        let mut out = std::collections::BTreeMap::new();
        let mut dirs = vec![root.to_path_buf()];
        while let Some(dir) = dirs.pop() {
            for entry in std::fs::read_dir(&dir).unwrap() {
                let path = entry.unwrap().path();
                if path.is_dir() {
                    dirs.push(path);
                } else {
                    out.insert(path.clone(), std::fs::read(&path).unwrap());
                }
            }
        }
        out
    }

    /// D25, confirmed by D28: a second runtime on state another runtime holds
    /// is refused with the decided line before it opens a store, and leaves
    /// every file as it was; once the holder is gone the next start succeeds.
    #[test]
    fn a_second_runtime_on_held_state_is_refused_and_writes_nothing() {
        let dir = tempfile::tempdir().unwrap();
        let env = env(dir.path(), &[]);
        let first = new_runtime(&env).unwrap();
        let before = files(dir.path());
        assert!(
            before.keys().any(|p| p.ends_with("state/state.db")),
            "the holder opened its store"
        );
        let err = new_runtime(&env)
            .err()
            .expect("the second start is refused");
        assert_eq!(err.0, refusal(&Config::load(&env).instance_root));
        assert_eq!(files(dir.path()), before, "the refused start wrote nothing");
        drop(first);
        new_runtime(&env).expect("the next start after the holder exits");
    }

    #[test]
    fn instance_lock_releases_earlier_roots_when_a_later_one_is_held() {
        let dir = tempfile::tempdir().unwrap();
        let (a, b) = (dir.path().join("a"), dir.path().join("b"));
        let _held = InstanceLock::acquire(&[&b]).unwrap();
        let err = InstanceLock::acquire(&[&a, &b]).err().unwrap();
        assert_eq!(err.0, refusal(&b));
        InstanceLock::acquire(&[&a]).expect("a stayed locked after the refusal");
    }

    #[test]
    fn instance_lock_locks_a_repeated_root_once() {
        let dir = tempfile::tempdir().unwrap();
        let root = dir.path().to_path_buf();
        let dot = root.join(".");
        let slash = std::path::PathBuf::from(format!("{}/", root.display()));
        let lock = InstanceLock::acquire(&[&root, &dot, &slash]).unwrap();
        assert_eq!(lock.files.len(), 1);
    }

    #[test]
    fn within_matches_go() {
        let dir = tempfile::tempdir().unwrap();
        let root = dir.path().join("instance");
        let r = root.display().to_string();
        for (path, want) in [
            (r.clone(), true),
            (format!("{r}/state"), true),
            (format!("{r}/a/../b"), true),
            (format!("{r}/../state"), false),
            (format!("{r}-other"), false),
            (format!("{r}/../../db"), false),
        ] {
            assert_eq!(within(&root, std::path::Path::new(&path)), want, "{path}");
        }
    }

    #[test]
    fn startup_and_check_are_refused_before_any_store_while_the_instance_is_held() {
        let dir = tempfile::tempdir().unwrap();
        let env = env(dir.path(), &[]);
        let cfg = Config::load(&env);
        let held = InstanceLock::acquire(&[&cfg.instance_root]).unwrap();
        let mut sink = Vec::new();
        let err = run_with(&env, false, &mut sink, None).unwrap_err();
        assert_eq!(err.0, refusal(&cfg.instance_root));
        assert!(sink.is_empty());
        assert_eq!(check(&env).unwrap_err().0, refusal(&cfg.instance_root));
        assert!(!dir.path().join("state").exists(), "no state store");
        drop(held);
        // The state directory lies outside the instance root: it is locked
        // second, and the instance root is released on its refusal.
        let held = InstanceLock::acquire(&[&cfg.standalone_state_dir]).unwrap();
        let err = check(&env).unwrap_err();
        assert_eq!(err.0, refusal(&cfg.standalone_state_dir));
        InstanceLock::acquire(&[&cfg.instance_root]).expect("instance root released");
        drop(held);
        check(&env).unwrap();
    }

    #[test]
    fn slog_formatting() {
        assert_eq!(
            slog_value("HTTP transport listening"),
            "\"HTTP transport listening\""
        );
        assert_eq!(slog_value("127.0.0.1:3014"), "127.0.0.1:3014");
        assert_eq!(civil_from_days(0), (1970, 1, 1));
        assert_eq!(civil_from_days(20_726), (2026, 9, 30));
    }
}
