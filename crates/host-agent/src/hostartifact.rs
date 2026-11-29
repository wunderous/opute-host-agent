//! `ensure_host_artifact` (`internal/domain/host/artifact.go`): a
//! caller-declared HTTPS artifact downloaded beneath the account home and
//! verified against its SHA-256 before it is installed.
//!
//! The client follows Go's `http.Client` as the artifact tool configures it:
//! system roots (honouring `SSL_CERT_FILE` and `SSL_CERT_DIR`) and redirects
//! followed only while they stay HTTPS. Go's five-minute timeout covered the
//! whole transfer; here it is the limit without progress, with one hour in
//! all (artifact-download-progress-timeout). A custom
//! `CheckRedirect` replaces Go's default ten-redirect limit, so none applies.

use crate::goerr::{errno_text, path_error};
use crate::hostread::{home_dir, host_owned_path};
use serde_json::{json, Value as J};
use sha2::{Digest, Sha256};
use std::io::{self, Read, Write};
use std::path::Path;
use std::sync::Arc;
use std::time::Duration;

const MAX_ARTIFACT_BYTES: u64 = 4 * 1024 * 1024 * 1024;

/// `validateHostArtifactURI`: `url.Parse` succeeds, the scheme is https,
/// there is a host, and there is no userinfo.
pub(crate) fn valid_https_uri(raw: &str) -> bool {
    if raw.bytes().any(|b| b < 0x20 || b == 0x7f) {
        return false;
    }
    let Some((scheme, rest)) = raw.split_once(':') else {
        return false;
    };
    let scheme_ok = scheme
        .chars()
        .next()
        .is_some_and(|c| c.is_ascii_alphabetic())
        && scheme
            .chars()
            .all(|c| c.is_ascii_alphanumeric() || "+-.".contains(c));
    if !scheme_ok || !scheme.eq_ignore_ascii_case("https") {
        return false;
    }
    let Some(rest) = rest.strip_prefix("//") else {
        return false;
    };
    let end = rest.find(['/', '?', '#']).unwrap_or(rest.len());
    let authority = &rest[..end];
    if authority.contains('@') {
        return false;
    }
    // Go rejects a port that is not all digits.
    let host = if let Some(stripped) = authority.strip_prefix('[') {
        match stripped.split_once(']') {
            Some((_, after)) if after.is_empty() || after.starts_with(':') => {
                let port = after.trim_start_matches(':');
                if !port.chars().all(|c| c.is_ascii_digit()) {
                    return false;
                }
                authority
            }
            _ => return false,
        }
    } else {
        match authority.rsplit_once(':') {
            Some((host, port)) => {
                if !port.chars().all(|c| c.is_ascii_digit()) {
                    return false;
                }
                host
            }
            None => authority,
        }
    };
    !host.is_empty() && valid_escapes(raw)
}

/// Every `%` starts a two-digit hex escape, as `url.Parse` requires.
fn valid_escapes(raw: &str) -> bool {
    let b = raw.as_bytes();
    let mut i = 0;
    while i < b.len() {
        if b[i] == b'%' {
            if i + 2 >= b.len() || !(b[i + 1].is_ascii_hexdigit() && b[i + 2].is_ascii_hexdigit()) {
                return false;
            }
            i += 3;
        } else {
            i += 1;
        }
    }
    true
}

/// `normalizeSHA256`.
pub(crate) fn normalize_sha256(raw: &str) -> Result<String, String> {
    let value = raw.strip_prefix("sha256:").unwrap_or(raw).trim();
    if value.len() != 64 || !value.bytes().all(|b| b.is_ascii_hexdigit()) {
        return Err("host artifact sha256 must be a 64-character hexadecimal digest".into());
    }
    Ok(format!("sha256:{}", value.to_ascii_lowercase()))
}

/// `io.Copy` into a hash: sha2 0.11 digests are not `io::Write`.
pub(crate) fn copy_into_digest(
    reader: &mut impl io::Read,
    digest: &mut impl sha2::Digest,
) -> io::Result<u64> {
    let mut buf = [0u8; 32 * 1024];
    let mut total = 0u64;
    loop {
        match reader.read(&mut buf) {
            Ok(0) => return Ok(total),
            Ok(n) => {
                digest.update(&buf[..n]);
                total += n as u64;
            }
            Err(e) if e.kind() == io::ErrorKind::Interrupted => {}
            Err(e) => return Err(e),
        }
    }
}

pub(crate) fn file_sha256(path: &str) -> Result<String, String> {
    let mut file = std::fs::File::open(path).map_err(|e| {
        format!(
            "open host artifact: {}",
            path_error("open", Path::new(path), &e).0
        )
    })?;
    let mut hasher = Sha256::new();
    copy_into_digest(&mut file, &mut hasher).map_err(|e| {
        format!(
            "hash host artifact: {}",
            path_error("read", Path::new(path), &e).0
        )
    })?;
    Ok(format!("sha256:{}", hex::encode(hasher.finalize())))
}

/// Go's root pool: `SSL_CERT_FILE` / `SSL_CERT_DIR`, else the system store.
pub(crate) fn tls_config() -> Arc<rustls::ClientConfig> {
    let mut roots = rustls::RootCertStore::empty();
    for cert in rustls_native_certs::load_native_certs().certs {
        let _ = roots.add(cert);
    }
    Arc::new(
        rustls::ClientConfig::builder_with_provider(Arc::new(
            rustls::crypto::ring::default_provider(),
        ))
        .with_safe_default_protocol_versions()
        .expect("ring supports the default protocol versions")
        .with_root_certificates(roots)
        .with_no_client_auth(),
    )
}

/// The `*url.Error` cause Go reports for a failed request.
pub(crate) fn transport_cause(url: &str, err: &ureq::Transport) -> String {
    use std::error::Error as _;
    let mut source = err.source();
    while let Some(e) = source {
        if let Some(tls) = e.downcast_ref::<rustls::Error>() {
            return tls_cause(tls);
        }
        if let Some(io) = e.downcast_ref::<io::Error>() {
            if let Some(tls) = io.get_ref().and_then(|i| i.downcast_ref::<rustls::Error>()) {
                return tls_cause(tls);
            }
            if matches!(
                io.kind(),
                io::ErrorKind::TimedOut | io::ErrorKind::WouldBlock
            ) {
                return "context deadline exceeded (Client.Timeout exceeded while awaiting headers)"
                    .into();
            }
            if io.raw_os_error().is_some() {
                return format!(
                    "dial tcp {}: connect: {}",
                    dial_address(url),
                    errno_text(io)
                );
            }
        }
        source = e.source();
    }
    if err.kind() == ureq::ErrorKind::Dns {
        let address = dial_address(url);
        let host = address
            .rsplit_once(':')
            .map_or(address.as_str(), |(h, _)| h);
        return format!("dial tcp: lookup {host}: no such host");
    }
    err.to_string()
}

/// A failed `http.Client.Get`, as Go's `*url.Error` prints it.
pub(crate) fn get_error(url: &str, err: &ureq::Transport) -> String {
    format!("Get \"{url}\": {}", transport_cause(url, err))
}

fn tls_cause(e: &rustls::Error) -> String {
    use rustls::{CertificateError, Error};
    let x509 = match e {
        Error::InvalidCertificate(CertificateError::UnknownIssuer) => {
            "x509: certificate signed by unknown authority".to_string()
        }
        Error::InvalidCertificate(CertificateError::Expired)
        | Error::InvalidCertificate(CertificateError::NotValidYet) => {
            "x509: certificate has expired or is not yet valid".to_string()
        }
        Error::InvalidCertificate(CertificateError::NotValidForName)
        | Error::InvalidCertificate(CertificateError::NotValidForNameContext { .. }) => {
            "x509: certificate is not valid for the requested name".to_string()
        }
        other => return format!("tls: {other}"),
    };
    format!("tls: failed to verify certificate: {x509}")
}

/// The address Go dials: `host:port` with the scheme's default port.
fn dial_address(url: &str) -> String {
    match url::Url::parse(url) {
        Ok(u) => {
            let host = match u.host() {
                Some(url::Host::Ipv6(ip)) => format!("[{ip}]"),
                Some(h) => h.to_string(),
                None => String::new(),
            };
            format!("{host}:{}", u.port_or_known_default().unwrap_or(443))
        }
        Err(_) => url.to_string(),
    }
}

/// One GET per hop; a redirect is followed only while it stays HTTPS.
fn fetch(agent: &ureq::Agent, uri: &str) -> Result<ureq::Response, String> {
    let mut current = uri.to_string();
    loop {
        let response = match agent.get(&current).call() {
            Ok(response) | Err(ureq::Error::Status(_, response)) => response,
            Err(ureq::Error::Transport(t)) => {
                return Err(format!(
                    "download host artifact: Get \"{current}\": {}",
                    transport_cause(&current, &t)
                ))
            }
        };
        let redirect = matches!(response.status(), 301 | 302 | 303 | 307 | 308);
        let location = response.header("Location").map(str::to_string);
        match (redirect, location) {
            (true, Some(location)) if !location.is_empty() => {
                let next = url::Url::parse(&current)
                    .and_then(|base| base.join(&location))
                    .map(|u| u.to_string())
                    .map_err(|e| {
                        format!("download host artifact: failed to parse Location header {location:?}: {e}")
                    })?;
                if !next.starts_with("https:") {
                    return Err(format!(
                        "download host artifact: Get \"{next}\": host artifact redirect must remain HTTPS"
                    ));
                }
                current = next;
            }
            _ => return Ok(response),
        }
    }
}

/// How long a download may go without progress, and in all
/// (artifact-download-progress-timeout).
#[derive(Clone, Copy, Debug)]
pub(crate) struct DownloadLimits {
    pub idle: Duration,
    pub total: Duration,
}

pub(crate) const DOWNLOAD_LIMITS: DownloadLimits = DownloadLimits {
    idle: Duration::from_secs(300),
    total: Duration::from_secs(3600),
};

/// `ensureHostArtifactAt`, shared with the public MCP connector install.
pub(crate) fn ensure_at(
    uri: &str,
    destination: &str,
    expected: &str,
    executable: bool,
) -> Result<J, String> {
    ensure_at_with(uri, destination, expected, executable, DOWNLOAD_LIMITS)
}

fn ensure_at_with(
    uri: &str,
    destination: &str,
    expected: &str,
    executable: bool,
    limits: DownloadLimits,
) -> Result<J, String> {
    use std::os::unix::fs::PermissionsExt;
    match std::fs::metadata(destination) {
        Ok(meta) if meta.is_file() => {
            let observed = file_sha256(destination)?;
            if crate::gojson::equal_fold(&observed, expected) {
                let perm = meta.permissions().mode() & 0o777;
                if executable && perm & 0o111 == 0 {
                    std::fs::set_permissions(
                        destination,
                        std::fs::Permissions::from_mode(perm | 0o755),
                    )
                    .map_err(|e| {
                        format!(
                            "make host artifact executable: {}",
                            path_error("chmod", Path::new(destination), &e).0
                        )
                    })?;
                }
                return Ok(
                    json!({"uri": uri, "destination": destination, "sha256": observed,
                                 "changed": false, "executable": executable}),
                );
            }
        }
        Ok(_) => {}
        Err(e) if e.kind() == io::ErrorKind::NotFound => {}
        Err(e) => {
            return Err(format!(
                "inspect host artifact destination: {}",
                path_error("stat", Path::new(destination), &e).0
            ))
        }
    }
    let builder = ureq::AgentBuilder::new()
        .redirects(0)
        // No progress for `idle` fails the download, and so does `total` in
        // all, checked below: ureq's own overall timeout would replace the
        // per-read one.
        .timeout_connect(limits.idle)
        .timeout_read(limits.idle)
        .timeout_write(limits.idle)
        .tls_config(tls_config());
    let agent = crate::providers::env_proxy(builder, uri).build();
    let started = std::time::Instant::now();
    let response = fetch(&agent, uri)?;
    let status = response.status();
    if !(200..300).contains(&status) {
        return Err(format!("download host artifact: HTTP {status}"));
    }
    if let Some(length) = response
        .header("Content-Length")
        .and_then(|v| v.trim().parse::<u64>().ok())
    {
        if length > MAX_ARTIFACT_BYTES {
            return Err(format!("host artifact exceeds {MAX_ARTIFACT_BYTES} bytes"));
        }
    }
    let dir = Path::new(destination)
        .parent()
        .map(|p| p.display().to_string())
        .unwrap_or_else(|| ".".into());
    crate::goerr::mkdir_all(Path::new(&dir), 0o700)
        .map_err(|e| format!("create host artifact directory: {}", e.0))?;
    let (mut file, temporary) = crate::goerr::create_temp(&dir, ".opute-host-artifact-", "")
        .map_err(|e| format!("create host artifact temporary: {e}"))?;
    struct Remove<'a>(&'a str);
    impl Drop for Remove<'_> {
        fn drop(&mut self) {
            let _ = std::fs::remove_file(self.0);
        }
    }
    let _cleanup = Remove(&temporary);
    let mut hasher = Sha256::new();
    let mut body = response.into_reader().take(MAX_ARTIFACT_BYTES + 1);
    let mut buf = vec![0u8; 32 * 1024];
    loop {
        if started.elapsed() > limits.total {
            return Err(format!(
                "read host artifact: download did not finish within {} seconds",
                limits.total.as_secs_f64()
            ));
        }
        let n = match body.read(&mut buf) {
            Ok(0) => break,
            Ok(n) => n,
            Err(e) if e.kind() == io::ErrorKind::Interrupted => continue,
            Err(e) => {
                let cause = if e.kind() == io::ErrorKind::UnexpectedEof {
                    "unexpected EOF".to_string()
                } else {
                    e.to_string()
                };
                return Err(format!("read host artifact: {cause}"));
            }
        };
        file.write_all(&buf[..n]).map_err(|e| {
            format!(
                "read host artifact: {}",
                path_error("write", Path::new(&temporary), &e).0
            )
        })?;
        hasher.update(&buf[..n]);
    }
    drop(file);
    let observed = format!("sha256:{}", hex::encode(hasher.finalize()));
    if !crate::gojson::equal_fold(&observed, expected) {
        return Err(format!(
            "host artifact sha256 mismatch: expected {expected}, got {observed}"
        ));
    }
    let mode = if executable { 0o755 } else { 0o644 };
    std::fs::set_permissions(&temporary, std::fs::Permissions::from_mode(mode)).map_err(|e| {
        format!(
            "set host artifact mode: {}",
            path_error("chmod", Path::new(&temporary), &e).0
        )
    })?;
    std::fs::rename(&temporary, destination).map_err(|e| {
        format!(
            "install host artifact: rename {temporary} {destination}: {}",
            errno_text(&e)
        )
    })?;
    Ok(
        json!({"uri": uri, "destination": destination, "sha256": observed,
              "changed": true, "executable": executable}),
    )
}

/// `Service.EnsureHostArtifact`.
pub fn ensure_host_artifact(
    owner: &crate::hostfiles::Owner,
    uri: &str,
    destination: &str,
    sha256: &str,
    executable: bool,
) -> Result<J, String> {
    crate::hostfiles::require_shared_host_owner(
        owner.instance_id,
        owner.owner_instance,
        "ensure_host_artifact",
    )?;
    let uri = uri.trim();
    if !valid_https_uri(uri) {
        return Err("host artifact URI must be an absolute HTTPS URL without credentials".into());
    }
    let expected = normalize_sha256(sha256)?;
    let home = home_dir().map_err(|e| format!("resolve home directory: {e}"))?;
    let destination = host_owned_path(&home, destination)?;
    ensure_at(uri, &destination, &expected, executable)
}

/// `hostAgentArtifactDestAllowed`: beneath the source, a
/// `.opute-host-agent-build` directory in an existing parent, or beneath
/// `~/.opute/host-agent-build`.
fn agent_artifact_dest_allowed(dest: &str, source: &str) -> bool {
    use crate::hostread::clean;
    let (dest, source) = (clean(dest), clean(source));
    if dest == source || dest.starts_with(&format!("{source}/")) {
        return true;
    }
    if dest.ends_with("/.opute-host-agent-build") {
        let parent = Path::new(&dest).parent().map(|p| p.display().to_string());
        if parent.is_some_and(|p| !p.is_empty() && std::fs::metadata(&p).is_ok_and(|m| m.is_dir()))
        {
            return true;
        }
    }
    let home = home_dir().unwrap_or_default();
    if home.is_empty() {
        return false;
    }
    let root = clean(&format!("{home}/.opute/host-agent-build"));
    dest == root || dest.starts_with(&format!("{root}/"))
}

/// `Service.PrepareHostAgentArtifacts`: Linux host-agent binaries built from
/// a caller-selected source tree inside a bounded workload unit.
pub fn prepare_host_agent_artifacts(
    env: &crate::config::Env,
    owner: &crate::hostfiles::Owner,
    source_dir: &str,
    dest_dir: &str,
    archs: &[String],
) -> Result<J, String> {
    use crate::goerr::{quote, shell_quote};
    let (source_dir, dest_dir) = (source_dir.trim(), dest_dir.trim());
    if source_dir.is_empty() {
        return Err("sourceDir is required".into());
    }
    if dest_dir.is_empty() {
        return Err("destDir is required".into());
    }
    let source =
        crate::hostread::absolute(source_dir).map_err(|e| format!("resolve sourceDir: {e}"))?;
    let dest = crate::hostread::absolute(dest_dir).map_err(|e| format!("resolve destDir: {e}"))?;
    if !std::fs::metadata(&source).is_ok_and(|m| m.is_dir()) {
        return Err(format!("sourceDir must be an existing directory: {source}"));
    }
    if !agent_artifact_dest_allowed(&dest, &source) {
        return Err("destDir must be under sourceDir or ~/.opute/host-agent-build".into());
    }
    let defaults = ["amd64".to_string(), "arm64".to_string()];
    let archs = if archs.is_empty() {
        &defaults[..]
    } else {
        archs
    };
    crate::hosttool::ensure_host_tool(env, owner, "go")?;
    crate::goerr::mkdir_all(Path::new(&dest), 0o755)
        .map_err(|e| format!("create destDir: {}", e.0))?;
    let mut built = Vec::new();
    for arch in archs {
        let arch = arch.trim();
        if arch != "amd64" && arch != "arm64" {
            return Err(format!(
                "unsupported arch {} (use amd64 or arm64)",
                quote(arch)
            ));
        }
        let output = if arch == "arm64" {
            "host-agent-linux-arm64"
        } else {
            "host-agent-linux-x64"
        };
        let output_path = crate::hostread::clean(&format!("{dest}/{output}"));
        let script = format!(
            "cd {} && export GOCACHE=\"${{GOCACHE:-$HOME/.cache/go-build}}\" && mkdir -p \"$GOCACHE\" && GOOS=linux GOARCH={arch} go build -buildvcs=false -ldflags={} -o {} github.com/wunderous/host-agents/cmd/opute-host-agent",
            shell_quote(&source),
            shell_quote("-s -w"),
            shell_quote(&output_path),
        );
        let result = crate::hostexec::run_host_workload(
            env,
            &format!("prepare-host-agent-artifacts-{arch}"),
            &["bash".into(), "-lc".into(), script],
            Duration::from_secs(15 * 60),
            None,
        )?;
        if result.exit_code != 0 {
            return Err(crate::incus::first_non_empty(&[
                &result.stderr,
                &result.stdout,
                &format!("go build failed for {arch}"),
            ])
            .to_string());
        }
        built.push(output);
    }
    Ok(json!({"sourceDir": source, "destDir": dest, "artifacts": built}))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn uris_follow_go() {
        assert!(valid_https_uri("https://example.com/a"));
        assert!(valid_https_uri("HTTPS://example.com:8443/a?x#y"));
        assert!(!valid_https_uri("http://example.com/a"));
        assert!(!valid_https_uri("https://u:p@example.com/a"));
        assert!(!valid_https_uri("https:///a"));
        assert!(!valid_https_uri("/a"));
        assert!(!valid_https_uri("https://example.com:x/a"));
        assert!(!valid_https_uri("https://example.com/%zz"));
    }

    /// A local server that sends `chunks` body pieces of 100 bytes, waiting
    /// `gap` before each one after the first `stall_after` (and `stall`
    /// before piece `stall_after`). Returns the URL and the body's digest.
    fn slow_server(
        chunks: usize,
        gap: Duration,
        stall_after: usize,
        stall: Duration,
    ) -> (String, String) {
        use std::io::BufRead;
        let listener = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
        let url = format!("http://{}/artifact", listener.local_addr().unwrap());
        let body = vec![b'x'; chunks * 100];
        let digest = format!("sha256:{}", hex::encode(Sha256::digest(&body)));
        std::thread::spawn(move || {
            let (stream, _) = listener.accept().unwrap();
            let mut reader = io::BufReader::new(stream.try_clone().unwrap());
            let mut line = String::new();
            while reader.read_line(&mut line).is_ok_and(|n| n > 2) {
                line.clear();
            }
            let mut out = stream;
            let _ = write!(
                out,
                "HTTP/1.1 200 OK\r\nContent-Length: {}\r\n\r\n",
                body.len()
            );
            for (i, piece) in body.chunks(100).enumerate() {
                std::thread::sleep(if i == stall_after { stall } else { gap });
                if out.write_all(piece).and_then(|_| out.flush()).is_err() {
                    return;
                }
            }
        });
        (url, digest)
    }

    const LIMITS: DownloadLimits = DownloadLimits {
        idle: Duration::from_millis(1000),
        total: Duration::from_secs(20),
    };

    /// host-artifacts: the shipped limits are 300 s without a byte and one
    /// hour in all; the tests below run the same code with short ones.
    #[test]
    fn the_shipped_download_limits_are_the_specs() {
        assert_eq!(DOWNLOAD_LIMITS.idle, Duration::from_secs(300));
        assert_eq!(DOWNLOAD_LIMITS.total, Duration::from_secs(3600));
    }

    #[test]
    fn a_download_that_keeps_progressing_outlasts_the_idle_limit() {
        let dir = tempfile::tempdir().unwrap();
        let dest = dir.path().join("a.bin").display().to_string();
        // 12 pieces, 250 ms apart: 3 s in all, never 1 s without a byte.
        let (url, digest) = slow_server(12, Duration::from_millis(250), usize::MAX, Duration::ZERO);
        let out = ensure_at_with(&url, &dest, &digest, false, LIMITS).unwrap();
        assert_eq!(out["changed"], true);
        assert_eq!(out["sha256"], digest.as_str());
        assert_eq!(std::fs::read(&dest).unwrap().len(), 1200);
    }

    #[test]
    fn a_stalled_download_fails_and_installs_nothing() {
        let dir = tempfile::tempdir().unwrap();
        let dest = dir.path().join("a.bin").display().to_string();
        let (url, digest) = slow_server(4, Duration::ZERO, 2, Duration::from_millis(2500));
        let err = ensure_at_with(&url, &dest, &digest, false, LIMITS).unwrap_err();
        assert_eq!(err, "read host artifact: timed out reading response");
        assert!(!Path::new(&dest).exists());
    }

    #[test]
    fn a_download_past_the_total_limit_fails_and_installs_nothing() {
        let dir = tempfile::tempdir().unwrap();
        let dest = dir.path().join("a.bin").display().to_string();
        let (url, digest) = slow_server(12, Duration::from_millis(250), usize::MAX, Duration::ZERO);
        let limits = DownloadLimits {
            total: Duration::from_millis(1500),
            ..LIMITS
        };
        let err = ensure_at_with(&url, &dest, &digest, false, limits).unwrap_err();
        assert_eq!(
            err,
            "read host artifact: download did not finish within 1.5 seconds"
        );
        assert!(!Path::new(&dest).exists());
    }

    #[test]
    fn digests_follow_go() {
        let hex = "A".repeat(64);
        assert_eq!(
            normalize_sha256(&hex).unwrap(),
            format!("sha256:{}", "a".repeat(64))
        );
        assert!(normalize_sha256(&format!("sha256:{hex}")).is_ok());
        assert!(normalize_sha256("abc").is_err());
    }
}
