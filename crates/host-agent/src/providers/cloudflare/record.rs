//! D57: the durable connector record and the one teardown it drives.
//!
//! An ensure that may mint a tunnel writes its record before its first
//! Cloudflare call. The record names what the call may create, never a
//! secret, and survives a restart of the provider or the agent. Removal and a
//! failed ensure's rollback both run [`teardown_with`] on it:
//!
//! ```text
//!   connectors (host unit | public MCP | container | cluster | HA guests)
//!     -> CNAMEs and tunnel (waiting out 1022) -> the record itself
//! ```

use super::super::support::Args;
use serde::{Deserialize, Serialize};
use serde_json::{json, Map, Value as J};
use std::path::{Path, PathBuf};

/// What ensure installed to run the tunnel, and so what teardown removes.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(
    tag = "kind",
    rename_all = "camelCase",
    rename_all_fields = "camelCase"
)]
pub(super) enum Connector {
    /// `manageHostConnector: false`: the caller runs the connector.
    None,
    HostUnit {
        scope: String,
        service_name: String,
        service_file: String,
        token_file: String,
    },
    PublicMcp {
        binding_id: String,
        scope: String,
        artifact_uri: String,
        artifact_sha256: String,
    },
    Container {
        target_uri: String,
    },
    Kubernetes {
        target_uri: String,
        namespace: String,
    },
    HaGuests {
        target_uris: Vec<String>,
        service_name: String,
    },
}

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub(super) struct Record {
    pub reference: String,
    pub tunnel_name: String,
    pub hostnames: Vec<String>,
    pub connector: Connector,
    /// A copy of the run token the caller asked for at `tokenFile`.
    #[serde(default, skip_serializing_if = "String::is_empty")]
    pub token_copy: String,
}

impl Record {
    /// The arguments `api::unpublish_dedicated_tunnel` names the tunnel by.
    pub(super) fn tunnel_args(&self) -> Args {
        let mut map = Map::new();
        map.insert("tunnelName".into(), J::from(self.tunnel_name.as_str()));
        map.insert("hostnames".into(), json!(self.hostnames));
        Args::from_map(map)
    }

    pub(super) fn placement(&self) -> &'static str {
        match self.connector {
            Connector::Container { .. } => "container",
            Connector::Kubernetes { .. } => "kubernetes",
            _ => "host",
        }
    }
}

/// `<prefix>-` and 36 hex digits; nothing else names a record file.
pub(super) fn reference_ok(reference: &str) -> bool {
    reference.split_once('-').is_some_and(|(prefix, id)| {
        !prefix.is_empty()
            && prefix.bytes().all(|b| b.is_ascii_lowercase())
            && id.len() == 36
            && id
                .bytes()
                .all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
    })
}

pub(super) fn new_reference(prefix: &str) -> Result<String, String> {
    let mut raw = [0u8; 18];
    getrandom::getrandom(&mut raw).map_err(|e| format!("create connector reference: {e}"))?;
    Ok(format!(
        "{prefix}-{}",
        raw.iter().map(|b| format!("{b:02x}")).collect::<String>()
    ))
}

/// One 0600 file per record in a 0700 directory.
pub(super) struct Store {
    dir: PathBuf,
}

impl Store {
    /// `$XDG_STATE_HOME/opute/providers/com.opute.cloudflare/connectors`,
    /// with `~/.local/state` when `XDG_STATE_HOME` is unset.
    pub(super) fn open() -> Result<Store, String> {
        let state = match std::env::var("XDG_STATE_HOME") {
            Ok(dir) if dir.starts_with('/') => PathBuf::from(dir),
            _ => {
                let home = std::env::var("HOME").unwrap_or_default();
                if !home.starts_with('/') {
                    return Err("connector records need HOME or XDG_STATE_HOME".into());
                }
                Path::new(&home).join(".local/state")
            }
        };
        Ok(Store::at(
            state.join("opute/providers/com.opute.cloudflare/connectors"),
        ))
    }

    pub(super) fn at(dir: PathBuf) -> Store {
        Store { dir }
    }

    fn path(&self, reference: &str) -> Result<PathBuf, String> {
        if !reference_ok(reference) {
            return Err(format!(
                "connector reference {} is not one this provider issues",
                crate::goerr::quote(reference)
            ));
        }
        Ok(self.dir.join(format!("{reference}.json")))
    }

    /// Written to a private temporary, then renamed over the record.
    pub(super) fn put(&self, record: &Record) -> Result<(), String> {
        use std::io::Write;
        use std::os::unix::fs::{DirBuilderExt, OpenOptionsExt, PermissionsExt};
        let path = self.path(&record.reference)?;
        let failed = |what: &str, e: std::io::Error| format!("{what} connector record: {e}");
        std::fs::DirBuilder::new()
            .recursive(true)
            .mode(0o700)
            .create(&self.dir)
            .map_err(|e| failed("create directory for", e))?;
        std::fs::set_permissions(&self.dir, std::fs::Permissions::from_mode(0o700))
            .map_err(|e| failed("protect directory of", e))?;
        let temporary = self
            .dir
            .join(format!(".{}.{}.tmp", record.reference, std::process::id()));
        let mut file = std::fs::OpenOptions::new()
            .write(true)
            .create(true)
            .truncate(true)
            .mode(0o600)
            .open(&temporary)
            .map_err(|e| failed("create", e))?;
        let body = serde_json::to_vec_pretty(record).expect("record");
        let written = file
            .write_all(&body)
            .and_then(|_| file.sync_all())
            .and_then(|_| std::fs::rename(&temporary, &path));
        if let Err(e) = written {
            let _ = std::fs::remove_file(&temporary);
            return Err(failed("write", e));
        }
        Ok(())
    }

    pub(super) fn get(&self, reference: &str) -> Result<Option<Record>, String> {
        let path = self.path(reference)?;
        match std::fs::read(&path) {
            Ok(body) => serde_json::from_slice(&body)
                .map(Some)
                .map_err(|e| format!("read connector record {reference}: {e}")),
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(None),
            Err(e) => Err(format!("read connector record {reference}: {e}")),
        }
    }

    /// The record of the tunnel with this name, if any.
    pub(super) fn by_tunnel(&self, tunnel_name: &str) -> Result<Option<Record>, String> {
        let entries = match std::fs::read_dir(&self.dir) {
            Ok(entries) => entries,
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => return Ok(None),
            Err(e) => return Err(format!("list connector records: {e}")),
        };
        for entry in entries.flatten() {
            let name = entry.file_name().to_string_lossy().into_owned();
            let Some(reference) = name.strip_suffix(".json").filter(|r| reference_ok(r)) else {
                continue;
            };
            if let Some(record) = self.get(reference)? {
                if record.tunnel_name == tunnel_name {
                    return Ok(Some(record));
                }
            }
        }
        Ok(None)
    }

    pub(super) fn remove(&self, reference: &str) -> Result<(), String> {
        match std::fs::remove_file(self.path(reference)?) {
            Err(e) if e.kind() != std::io::ErrorKind::NotFound => {
                Err(format!("remove connector record {reference}: {e}"))
            }
            _ => Ok(()),
        }
    }
}

/// The host calls that remove a record's connectors, in order. A step whose
/// failure leaves something on this host is fatal; a guest or cluster the
/// provider cannot reach is not, since Cloudflare then refuses the tunnel's
/// deletion while that connector still runs (1022).
fn connector_steps(record: &Record) -> Vec<(&'static str, J, bool)> {
    let mut steps = Vec::new();
    match &record.connector {
        Connector::None => {}
        Connector::HostUnit {
            scope,
            service_name,
            service_file,
            token_file,
        } => {
            let uri = super::host_service_uri(scope, service_name);
            for state in ["stop", "disable"] {
                steps.push((
                    "set_host_service_state",
                    json!({"uri": uri, "serviceName": service_name, "state": state, "scope": scope}),
                    false,
                ));
            }
            for path in [service_file, token_file] {
                steps.push((
                    "remove_host_file",
                    json!({"path": path, "confirm": true, "scope": scope}),
                    true,
                ));
            }
        }
        Connector::PublicMcp {
            binding_id,
            scope,
            artifact_uri,
            artifact_sha256,
        } => {
            let mut arguments = json!({"bindingId": binding_id, "scope": scope, "confirm": true});
            for (key, value) in [("artifactUri", artifact_uri), ("artifactSha256", artifact_sha256)] {
                if !value.is_empty() {
                    arguments[key] = J::from(value.as_str());
                }
            }
            steps.push(("remove_public_mcp_tunnel", arguments, true));
        }
        Connector::Container { target_uri } => steps.push((
            "run_instance_command",
            json!({"uri": target_uri, "command": "sh", "args": ["-c", super::CONTAINER_TUNNEL_REMOVE], "timeoutMs": 120000}),
            false,
        )),
        Connector::Kubernetes {
            target_uri,
            namespace,
        } => steps.push((
            "delete_cluster_resource",
            json!({"uri": target_uri, "kind": "namespace", "resourceName": namespace}),
            false,
        )),
        Connector::HaGuests {
            target_uris,
            service_name,
        } => {
            for target in target_uris {
                steps.push((
                    "run_instance_command",
                    json!({"uri": target, "command": "bash", "args": ["-lc", super::mesh::ha_connector_removal(service_name)], "timeoutMs": 120000}),
                    false,
                ));
            }
        }
    }
    if !record.token_copy.is_empty() {
        steps.push((
            "remove_host_file",
            json!({"path": record.token_copy, "confirm": true, "scope": "user"}),
            true,
        ));
    }
    steps
}

/// One host tool call, as `HostAgent::call_host` makes it.
pub(super) type HostCall<'a> = dyn FnMut(&str, J) -> Result<Map<String, J>, String> + 'a;

/// The one teardown: connectors, then the tunnel and its CNAMEs. The caller
/// deletes the record once this succeeds, and keeps it otherwise.
pub(super) fn teardown_with(
    record: &Record,
    call: &mut HostCall<'_>,
    unpublish: &mut dyn FnMut(&Args) -> Result<(), String>,
) -> Result<(), String> {
    let mut unreached = Vec::new();
    for (tool, arguments, fatal) in connector_steps(record) {
        let outcome = call(tool, arguments).and_then(|result| {
            let content = result.get("structuredContent");
            match content.and_then(|c| c.get("ready")) {
                Some(J::Bool(false)) => Err(format!(
                    "{tool} reported {}",
                    content
                        .and_then(|c| c.get("failures"))
                        .map_or("ready: false".into(), |f| f.to_string())
                )),
                _ => Ok(()),
            }
        });
        match outcome {
            Ok(()) => {}
            Err(e) if fatal => return Err(format!("remove connector: {e}")),
            Err(e) => unreached.push(e),
        }
    }
    if record.tunnel_name.is_empty() {
        return Ok(());
    }
    unpublish(&record.tunnel_args()).map_err(|e| {
        let mut message = format!(
            "delete tunnel {}: {e}",
            crate::goerr::quote(&record.tunnel_name)
        );
        if !unreached.is_empty() {
            message.push_str(&format!(
                "; connectors not reached: {}",
                unreached.join("; ")
            ));
        }
        message
    })
}
