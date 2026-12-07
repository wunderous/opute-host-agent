//! The plain process primitives the host domain shares
//! (`internal/exec/process.go`, `internal/hostruntime/workload.go`):
//! `exec.CommandContext(...).CombinedOutput()` with Go's error texts, the
//! non-interactive privileged package runner, and the systemd workload unit.

use std::io::Read;
use std::os::unix::process::ExitStatusExt;
use std::path::PathBuf;
use std::process::{Command, ExitStatus, Stdio};
use std::time::{Duration, Instant};

use crate::config::Env;
use crate::hostobs::{look_path, CommandResult};

/// `(*exec.ExitError).Error()` / `os.ProcessState.String()`.
pub fn exit_text(status: ExitStatus) -> String {
    if let Some(code) = status.code() {
        return format!("exit status {code}");
    }
    let signal = status.signal().unwrap_or(0);
    let name = nix::sys::signal::Signal::try_from(signal)
        .map(go_signal_name)
        .unwrap_or_else(|_| format!("signal {signal}"));
    if status.core_dumped() {
        format!("signal: {name} (core dumped)")
    } else {
        format!("signal: {name}")
    }
}

/// Go's `syscall.Signal.String` for the signals a child can die of.
fn go_signal_name(signal: nix::sys::signal::Signal) -> String {
    use nix::sys::signal::Signal::*;
    match signal {
        SIGHUP => "hangup",
        SIGINT => "interrupt",
        SIGQUIT => "quit",
        SIGILL => "illegal instruction",
        SIGTRAP => "trace/breakpoint trap",
        SIGABRT => "aborted",
        SIGBUS => "bus error",
        SIGFPE => "floating point exception",
        SIGKILL => "killed",
        SIGUSR1 => "user defined signal 1",
        SIGSEGV => "segmentation fault",
        SIGUSR2 => "user defined signal 2",
        SIGPIPE => "broken pipe",
        SIGALRM => "alarm clock",
        SIGTERM => "terminated",
        other => return format!("signal {}", other as i32),
    }
    .to_string()
}

/// `exec.CommandContext(ctx, name, args...).CombinedOutput()`: stdout and
/// stderr share one pipe, the context kills only the direct child, and a
/// failure is Go's error text.
pub fn combined_output(
    env: &Env,
    argv: &[String],
    deadline: Option<Instant>,
) -> (Vec<u8>, Result<(), String>) {
    let (output, _, result) = run_piped(env, argv, deadline, false);
    (output, result)
}

/// As `combined_output`, with stderr kept apart: (stdout, stderr, result).
pub fn split_output(
    env: &Env,
    argv: &[String],
    deadline: Option<Instant>,
) -> (Vec<u8>, Vec<u8>, Result<(), String>) {
    run_piped(env, argv, deadline, true)
}

fn run_piped(
    env: &Env,
    argv: &[String],
    deadline: Option<Instant>,
    split: bool,
) -> (Vec<u8>, Vec<u8>, Result<(), String>) {
    let name = &argv[0];
    let program = if name.contains('/') {
        Some(PathBuf::from(name))
    } else {
        look_path(env, name)
    };
    let Some(program) = program else {
        return (
            Vec::new(),
            Vec::new(),
            Err(format!(
                "exec: {}: executable file not found in $PATH",
                crate::goerr::quote(name)
            )),
        );
    };
    if deadline.is_some_and(|d| Instant::now() >= d) {
        return (
            Vec::new(),
            Vec::new(),
            Err("context deadline exceeded".into()),
        );
    }
    let (reader, writer) = match nix::unistd::pipe() {
        Ok(pair) => pair,
        Err(e) => return (Vec::new(), Vec::new(), Err(e.desc().to_lowercase())),
    };
    // Split: stderr gets a pipe of its own; else it shares stdout's.
    let (err_reader, writer2) = if split {
        match nix::unistd::pipe() {
            Ok((r, w)) => (Some(r), w),
            Err(e) => return (Vec::new(), Vec::new(), Err(e.desc().to_lowercase())),
        }
    } else {
        match writer.try_clone() {
            Ok(w) => (None, w),
            Err(e) => return (Vec::new(), Vec::new(), Err(crate::goerr::errno_text(&e))),
        }
    };
    let mut cmd = Command::new(&program);
    cmd.args(&argv[1..])
        .env_clear()
        .envs(env.for_child().pairs())
        .stdin(Stdio::null())
        .stdout(Stdio::from(writer))
        .stderr(Stdio::from(writer2));
    let mut child = match cmd.spawn() {
        Ok(child) => child,
        Err(e) => {
            return (
                Vec::new(),
                Vec::new(),
                Err(format!(
                    "fork/exec {}: {}",
                    program.display(),
                    crate::goerr::errno_text(&e)
                )),
            )
        }
    };
    // Drop the parent's write ends so the reader sees EOF when the child exits.
    drop(cmd);
    let collect = |fd: std::os::fd::OwnedFd| {
        let mut pipe = std::fs::File::from(fd);
        std::thread::spawn(move || {
            let mut out = Vec::new();
            let _ = pipe.read_to_end(&mut out);
            out
        })
    };
    let collector = collect(reader);
    let err_collector = err_reader.map(collect);
    let status = loop {
        match child.try_wait() {
            Ok(Some(status)) => break Some(status),
            Ok(None) if deadline.is_some_and(|d| Instant::now() >= d) => {
                let _ = child.kill();
                break child.wait().ok();
            }
            Ok(None) => std::thread::sleep(Duration::from_millis(5)),
            Err(_) => break None,
        }
    };
    let output = collector.join().unwrap_or_default();
    let errors = err_collector
        .map(|c| c.join().unwrap_or_default())
        .unwrap_or_default();
    let result = match status {
        Some(status) if status.success() => Ok(()),
        Some(status) => Err(exit_text(status)),
        None => Err("wait: no child processes".into()),
    };
    (output, errors, result)
}

/// `hostexec.RunPrivilegedPackage`: `sudo -n <command> <args>`, or the
/// command itself for an agent run as root (D69); a failure is the trimmed
/// combined output, else the process error.
pub fn run_privileged_package(
    env: &Env,
    deadline: Instant,
    command: &str,
    args: &[&str],
) -> Result<(), String> {
    let argv = privileged_argv(nix::unistd::geteuid().is_root(), command, args);
    let (output, result) = combined_output(env, &argv, Some(deadline));
    result.map_err(|err| {
        let message = String::from_utf8_lossy(&output).trim().to_string();
        if message.is_empty() {
            err
        } else if sudo_refused(&message) {
            format!("{message}; {SETUP_REMEDY}")
        } else {
            message
        }
    })
}

/// D69: what a user whose sudo asks for a password runs instead.
pub const SETUP_REMEDY: &str = "run `npx @opute/host-agent setup` in a terminal, which installs \
     this with your password; the agent needs no root after it";

fn privileged_argv(root: bool, command: &str, args: &[&str]) -> Vec<String> {
    let mut argv = if root {
        Vec::new()
    } else {
        vec!["sudo".to_string(), "-n".to_string()]
    };
    argv.push(command.to_string());
    argv.extend(args.iter().map(|a| a.to_string()));
    argv
}

/// sudo's refusals of `-n`: it wants a password, or this user may not use it.
/// Classic sudo and sudo-rs (Ubuntu 26.04's default) word them differently.
fn sudo_refused(message: &str) -> bool {
    let first = message.lines().next().unwrap_or_default();
    [
        "sudo: a password is required",
        "sudo: a terminal is required",
        "interactive authentication is required",
        "is not in the sudoers file",
        "is not allowed to run sudo",
    ]
    .iter()
    .any(|refusal| first.contains(refusal))
}

/// `HostCommandRunnerContext` with a zero timeout under a caller deadline:
/// Go reports the expired context as a timeout "after 0s".
pub fn run_host_until(env: &Env, argv: &[String], deadline: Instant) -> CommandResult {
    crate::hostobs::run_command_until(env, argv, Some(deadline), Duration::ZERO)
}

const SYSTEMD_RUN: &str = "/usr/bin/systemd-run";

#[cfg(test)]
thread_local! {
    /// Tests stand a fake in for systemd-run.
    static SYSTEMD_RUN_OVERRIDE: std::cell::RefCell<Option<String>> = const { std::cell::RefCell::new(None) };
}

fn systemd_run() -> String {
    #[cfg(test)]
    if let Some(path) = SYSTEMD_RUN_OVERRIDE.with(|o| o.borrow().clone()) {
        return path;
    }
    SYSTEMD_RUN.to_string()
}

/// `workloadUnitName`: the scope and argv hashed into a unit name.
fn workload_unit_name(scope: &str, command: &[String]) -> String {
    use sha2::{Digest, Sha256};
    let mut seed = format!("{}\0{}", scope.trim(), command.join("\0"));
    if scope.trim().is_empty() {
        seed.push('\0');
        seed.push_str(&crate::hostobs::rfc3339_nano_now());
    }
    let digest = hex::encode(Sha256::digest(seed.as_bytes()));
    format!("opute-host-workload-{}", &digest[..24])
}

/// The workload scope of a call: its operation and its task, so two tasks
/// never share a unit (Q29, decided 2026-11-08). A call with neither gets a
/// unit of its own from the clock (`workload_unit_name`).
pub fn workload_scope(ctx: &crate::plan::runner::RunCtx) -> String {
    let (operation, task) = ctx.operation_identity();
    [operation, task]
        .into_iter()
        .filter(|part| !part.trim().is_empty())
        .collect::<Vec<_>>()
        .join("/")
}

/// Q29: the workload's unit is stopped once its `systemd-run --wait` client
/// returns. A completed unit is already gone (`--collect`), so the stop is a
/// no-op; a cancel, a timeout, or the agent's own stop signalling the client
/// (e2e-13a-r7) would otherwise leave the unit and its command running.
fn stop_workload_unit(env: &Env, unit: &str) {
    let mut argv = vec!["systemctl".to_string()];
    if !nix::unistd::geteuid().is_root() {
        argv.push("--user".into());
    }
    argv.extend(["stop".into(), unit.to_string()]);
    let budget = Duration::from_secs(40);
    let _ = crate::hostobs::run_command_with(
        env,
        &argv,
        None,
        Some(Instant::now() + budget),
        budget,
        None,
    );
}

/// `Runtime.RunHostWorkloadContext`: one bounded, killable systemd unit.
pub fn run_host_workload(
    env: &Env,
    scope: &str,
    command: &[String],
    timeout: Duration,
    ctx: Option<&crate::plan::runner::RunCtx>,
) -> Result<CommandResult, String> {
    if command.first().is_none_or(|c| c.trim().is_empty()) {
        return Err("workload command is required".into());
    }
    let timeout = if timeout.is_zero() {
        Duration::from_secs(2 * 60 * 60)
    } else {
        timeout
    };
    let seconds = timeout.as_secs() + u64::from(timeout.subsec_nanos() != 0);
    let unit = workload_unit_name(scope, command);
    let mut argv: Vec<String> = vec![
        systemd_run(),
        format!("--unit={unit}"),
        "--wait".into(),
        "--collect".into(),
        "--pipe".into(),
        "--property=Slice=opute-workload.slice".into(),
        "--property=KillMode=control-group".into(),
        "--property=MemoryHigh=10G".into(),
        "--property=MemoryMax=11G".into(),
        "--property=MemorySwapMax=1G".into(),
        "--property=CPUQuota=600%".into(),
        "--property=CPUWeight=100".into(),
        "--property=TasksMax=4096".into(),
        format!("--property=RuntimeMaxSec={}", seconds.max(1)),
        "--property=TimeoutStopSec=30s".into(),
    ];
    if !nix::unistd::geteuid().is_root() {
        argv.insert(1, "--user".into());
    }
    argv.extend(command.iter().cloned());
    let budget = timeout + Duration::from_secs(30);
    // `--pipe` hands the client's output pipes to the unit: killing the client
    // on a cancel would leave its readers waiting for the unit's command to
    // end. A cancel stops the unit itself, which closes the pipes (Q29).
    let finished = std::sync::atomic::AtomicBool::new(false);
    let result = std::thread::scope(|scope| {
        if let Some(ctx) = ctx {
            scope.spawn(|| {
                while !finished.load(std::sync::atomic::Ordering::SeqCst) {
                    if ctx.err().is_some() {
                        stop_workload_unit(env, &unit);
                        return;
                    }
                    std::thread::sleep(Duration::from_millis(20));
                }
            });
        }
        let result = crate::hostobs::run_command_with(
            env,
            &argv,
            None,
            Some(Instant::now() + budget),
            budget,
            ctx,
        );
        finished.store(true, std::sync::atomic::Ordering::SeqCst);
        result
    });
    stop_workload_unit(env, &unit);
    Ok(result)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn fake_sudo(dir: &std::path::Path, stderr: &str) -> Env {
        use std::os::unix::fs::PermissionsExt;
        let fake = dir.join("sudo");
        std::fs::write(&fake, format!("#!/bin/sh\necho '{stderr}' >&2\nexit 1\n")).unwrap();
        std::fs::set_permissions(&fake, std::fs::Permissions::from_mode(0o755)).unwrap();
        Env::from_pairs([("PATH", dir.to_str().unwrap())])
    }

    /// D69: an agent run as root runs the package command itself.
    #[test]
    fn root_installs_without_sudo() {
        assert_eq!(
            privileged_argv(true, "apt-get", &["update"]),
            ["apt-get", "update"]
        );
        assert_eq!(
            privileged_argv(false, "apt-get", &["update"]),
            ["sudo", "-n", "apt-get", "update"]
        );
    }

    /// D69: a package step sudo refuses for want of a password names setup;
    /// any other failure is reported as before.
    #[test]
    fn a_refused_package_step_names_setup() {
        if nix::unistd::geteuid().is_root() {
            return;
        }
        let deadline = Instant::now() + Duration::from_secs(10);
        for refusal in [
            "sudo: a password is required",
            "sudo: a terminal is required to read the password; either use the -S option to read from standard input or configure an askpass helper",
            "alice is not in the sudoers file.",
            // sudo-rs
            "sudo: interactive authentication is required",
            "sudo-rs: interactive authentication is required",
            "sudo: User alice is not allowed to run sudo on host.",
        ] {
            let dir = tempfile::tempdir().unwrap();
            let err = run_privileged_package(&fake_sudo(dir.path(), refusal), deadline, "apt-get", &["update"])
                .unwrap_err();
            assert!(err.starts_with(refusal), "{err}");
            assert!(err.contains("npx @opute/host-agent setup"), "{err}");
        }
        let dir = tempfile::tempdir().unwrap();
        let err = run_privileged_package(
            &fake_sudo(dir.path(), "E: Unable to locate package nope"),
            deadline,
            "apt-get",
            &["install", "-y", "nope"],
        )
        .unwrap_err();
        assert_eq!(err, "E: Unable to locate package nope");
    }

    #[test]
    fn exit_texts_follow_go() {
        assert_eq!(exit_text(ExitStatus::from_raw(3 << 8)), "exit status 3");
        assert_eq!(exit_text(ExitStatus::from_raw(9)), "signal: killed");
        assert_eq!(exit_text(ExitStatus::from_raw(15)), "signal: terminated");
    }

    #[test]
    fn durations_print_like_go() {
        use crate::hostobs::go_duration;
        let ms = Duration::from_millis;
        assert_eq!(go_duration(Duration::ZERO), "0s");
        assert_eq!(go_duration(ms(1500)), "1.5s");
        assert_eq!(go_duration(ms(250)), "250ms");
        assert_eq!(go_duration(Duration::from_micros(1500)), "1.5ms");
        assert_eq!(go_duration(Duration::from_secs(90)), "1m30s");
        assert_eq!(go_duration(Duration::from_secs(7230)), "2h0m30s");
        assert_eq!(go_duration(ms(60_500)), "1m0.5s");
    }

    /// Q29: two tasks running the same command get units of their own.
    #[test]
    fn two_tasks_with_the_same_command_get_their_own_units() {
        use crate::plan::runner::RunCtx;
        let argv = vec![
            "bash".to_string(),
            "-lc".to_string(),
            "sleep 120".to_string(),
        ];
        let first = RunCtx::background().with_operation_identity("run_host_command", "task-1");
        let second = RunCtx::background().with_operation_identity("run_host_command", "task-2");
        assert_ne!(
            workload_unit_name(&workload_scope(&first), &argv),
            workload_unit_name(&workload_scope(&second), &argv)
        );
    }

    /// Q29: a cancelled workload stops its unit, not only the systemd-run client.
    #[test]
    fn a_cancelled_workload_stops_its_unit() {
        use crate::plan::runner::RunCtx;
        use std::os::unix::fs::PermissionsExt;
        if !std::path::Path::new(SYSTEMD_RUN).exists() {
            return;
        }
        let dir = tempfile::tempdir().unwrap();
        let log = dir.path().join("systemctl.log");
        let fake = dir.path().join("systemctl");
        std::fs::write(
            &fake,
            format!("#!/bin/sh\necho \"$@\" >> {}\n", log.display()),
        )
        .unwrap();
        std::fs::set_permissions(&fake, std::fs::Permissions::from_mode(0o755)).unwrap();
        let env = Env::from_pairs([("PATH", dir.path().to_str().unwrap())]);
        let flag = std::sync::Arc::new(std::sync::atomic::AtomicBool::new(true));
        let ctx = RunCtx::from_flag(flag).with_operation_identity("run_host_command", "task-1");
        let argv = vec![
            "bash".to_string(),
            "-lc".to_string(),
            "sleep 120".to_string(),
        ];
        let unit = workload_unit_name(&workload_scope(&ctx), &argv);
        run_host_workload(
            &env,
            &workload_scope(&ctx),
            &argv,
            Duration::from_secs(60),
            Some(&ctx),
        )
        .unwrap();
        let calls = std::fs::read_to_string(&log).unwrap_or_default();
        assert!(
            calls.lines().any(|l| l.ends_with(&format!("stop {unit}"))),
            "{calls:?}"
        );
    }

    /// Q29, e2e-13a-r7: when the agent's own unit stops, systemd signals the
    /// systemd-run client too, which then returns before the agent sees its
    /// cancel. Whatever ends the client, the workload's unit is stopped.
    #[test]
    fn a_workload_stops_its_unit_however_the_client_ends() {
        use crate::plan::runner::RunCtx;
        use std::os::unix::fs::PermissionsExt;
        if !std::path::Path::new(SYSTEMD_RUN).exists() {
            return;
        }
        let dir = tempfile::tempdir().unwrap();
        let log = dir.path().join("systemctl.log");
        let fake = dir.path().join("systemctl");
        std::fs::write(
            &fake,
            format!("#!/bin/sh\necho \"$@\" >> {}\n", log.display()),
        )
        .unwrap();
        std::fs::set_permissions(&fake, std::fs::Permissions::from_mode(0o755)).unwrap();
        let env = Env::from_pairs([("PATH", dir.path().to_str().unwrap())]);
        let ctx = RunCtx::background().with_operation_identity("run_host_command", "task-2");
        let argv = vec!["true".to_string()];
        let unit = workload_unit_name(&workload_scope(&ctx), &argv);
        run_host_workload(
            &env,
            &workload_scope(&ctx),
            &argv,
            Duration::from_secs(60),
            Some(&ctx),
        )
        .unwrap();
        let calls = std::fs::read_to_string(&log).unwrap_or_default();
        assert!(
            calls.lines().any(|l| l.ends_with(&format!("stop {unit}"))),
            "{calls:?}"
        );
    }

    /// Q29, e2e-13a-r9: `--pipe` hands the client's output pipes to the unit,
    /// so killing only the client leaves the readers waiting for the unit's
    /// command to end. A cancel must stop the unit while the workload runs.
    #[test]
    fn a_cancel_stops_the_unit_that_holds_the_pipes() {
        use crate::plan::runner::RunCtx;
        use std::os::unix::fs::PermissionsExt;
        let dir = tempfile::tempdir().unwrap();
        let pid = dir.path().join("unit.pid");
        let write = |name: &str, body: String| {
            let path = dir.path().join(name);
            std::fs::write(&path, body).unwrap();
            std::fs::set_permissions(&path, std::fs::Permissions::from_mode(0o755)).unwrap();
            path
        };
        // The "unit": a sleep in its own session that holds the client's stdout.
        let fake_run = write(
            "systemd-run",
            format!(
                "#!/bin/sh\nsetsid sleep 30 & echo $! > {}\nwait\n",
                pid.display()
            ),
        );
        write(
            "systemctl",
            format!(
                "#!/bin/sh\nkill \"$(cat {})\" 2>/dev/null; true\n",
                pid.display()
            ),
        );
        SYSTEMD_RUN_OVERRIDE.with(|o| *o.borrow_mut() = Some(fake_run.display().to_string()));
        let path = format!("{}:/usr/bin:/bin", dir.path().display());
        let env = Env::from_pairs([("PATH", path.as_str())]);
        let flag = std::sync::Arc::new(std::sync::atomic::AtomicBool::new(false));
        let ctx =
            RunCtx::from_flag(flag.clone()).with_operation_identity("run_host_command", "task-3");
        let cancel = std::thread::spawn(move || {
            std::thread::sleep(Duration::from_millis(500));
            flag.store(true, std::sync::atomic::Ordering::SeqCst);
        });
        let started = Instant::now();
        let argv = vec![
            "bash".to_string(),
            "-lc".to_string(),
            "sleep 30".to_string(),
        ];
        run_host_workload(
            &env,
            &workload_scope(&ctx),
            &argv,
            Duration::from_secs(60),
            Some(&ctx),
        )
        .unwrap();
        cancel.join().unwrap();
        SYSTEMD_RUN_OVERRIDE.with(|o| *o.borrow_mut() = None);
        let _ = std::process::Command::new("sh")
            .arg("-c")
            .arg(format!("kill $(cat {}) 2>/dev/null", pid.display()))
            .status();
        assert!(
            started.elapsed() < Duration::from_secs(10),
            "{:?}",
            started.elapsed()
        );
    }

    #[test]
    fn workload_units_hash_scope_and_argv() {
        let argv = vec!["bash".to_string(), "-lc".to_string(), "true".to_string()];
        let a = workload_unit_name("s", &argv);
        assert_eq!(a, workload_unit_name("s", &argv));
        assert!(a.starts_with("opute-host-workload-") && a.len() == 44);
    }
}
