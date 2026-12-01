//! The Go provider's pure unit tests, ported. The rest ran against this
//! executable as black boxes (M9's `provider_wire.py`, removed in m43); the
//! connector journeys cover the provider now.

use super::mesh::{
    command_diagnostics, find_mesh_interface, find_mesh_ip, HA_CONNECTOR_SCRIPT,
    MESH_INSTALL_SCRIPT,
};
use super::*;

#[test]
fn find_mesh_ip_accepts_ip_command_cidr() {
    let output = "2: enp5s0    inet 10.0.100.56/24 scope global enp5s0\n4: CloudflareWARP    inet 100.96.0.2/32 scope global CloudflareWARP";
    assert_eq!(find_mesh_ip(output), "100.96.0.2");
    assert_eq!(find_mesh_interface(output, "100.96.0.2"), "CloudflareWARP");
}

#[test]
fn find_mesh_ip_rejects_non_mesh_and_cgnat_addresses() {
    assert_eq!(
        find_mesh_ip("2: enp5s0 inet 10.0.100.56/24 scope global enp5s0"),
        ""
    );
    assert_eq!(
        find_mesh_ip("2: enp5s0 inet 100.112.0.1/24 scope global enp5s0"),
        ""
    );
    assert_eq!(find_mesh_ip("(100.111.255.255),"), "100.111.255.255");
}

#[test]
fn diagnostics_keep_the_failure_tail_over_install_chatter() {
    let mut lines: Vec<String> = (0..20)
        .map(|i| format!("Setting up cloudflare-warp-dep-{i} ..."))
        .collect();
    lines.push("Status update: Registration missing".into());
    lines.push(
        "warp-cli error: unable to reach the Zero Trust registration endpoint secret-token".into(),
    );
    lines.push("Status update: Disconnected".into());
    let diagnostics = command_diagnostics(&lines.join("\n"), "secret-token");
    for want in [
        "Registration missing",
        "unable to reach",
        "Disconnected",
        "[redacted]",
    ] {
        assert!(diagnostics.contains(want), "{diagnostics}");
    }
    assert!(!diagnostics.contains("cloudflare-warp-dep-0 "));
    assert!(!diagnostics.contains("secret-token"));
    assert_eq!(
        command_diagnostics("nothing here", ""),
        "guest command returned no diagnostic lines"
    );
}

#[test]
fn diagnostics_cut_lines_at_240_bytes_as_go_does() {
    let line = format!("status {}é", "x".repeat(232));
    let diagnostics = command_diagnostics(&line, "");
    assert!(diagnostics.ends_with("x\u{FFFD}"), "{diagnostics}");
}

#[test]
fn install_script_requires_ipv6_and_bounds_warp_setup() {
    for want in [
        "/proc/net/if_inet6",
        "exit 78",
        "timeout 45s warp-cli --accept-tos connector new",
        "seq 1 150",
    ] {
        assert!(MESH_INSTALL_SCRIPT.contains(want), "{want}");
    }
}

#[test]
fn hostnames_from_args_accepts_two_zones() {
    let args = Args::from_map(
        json!({"hostnames": ["agent.example.test", "mcp.other.test"]})
            .as_object()
            .cloned()
            .unwrap(),
    );
    assert_eq!(
        hostnames_from_args(&args),
        vec!["agent.example.test", "mcp.other.test"]
    );
}

#[test]
fn validate_local_target_accepts_host_agent_mcp() {
    assert!(validate_local_target("host-agent-mcp", "host", "").is_ok());
    assert!(validate_local_target("http://127.0.0.1:3004/mcp", "host", "").is_ok());
    assert!(validate_local_target("https://agent.example.test/mcp", "host", "").is_err());
    assert!(
        validate_local_target("http://10.0.200.1:3005", "host", "host-opute-ha-b-b9234af4").is_ok()
    );
}

/// m38: the endpoint path requires a `localTarget` ending in `/mcp`, and
/// Cloudflare refuses an ingress service with a path (error 1056).
#[test]
fn an_ingress_service_carries_no_path() {
    assert_eq!(
        api::ingress_service("http://127.0.0.1:3014/mcp"),
        "http://127.0.0.1:3014"
    );
    assert_eq!(
        api::ingress_service("http://127.0.0.1:8791"),
        "http://127.0.0.1:8791"
    );
    assert_eq!(
        api::ingress_service("https://[::1]:8443/a/mcp?x=1"),
        "https://[::1]:8443"
    );
    assert_eq!(api::ingress_service("http_status:404"), "http_status:404");
}

#[test]
fn tunnel_names_and_identifiers_are_checked() {
    assert!(api::require_tunnel_name(" ").is_err());
    assert!(api::require_tunnel_name("any-tunnel").is_ok());
    assert!(api::identifier_ok("abc_-1"));
    assert!(!api::identifier_ok("not valid"));
}

#[test]
fn a_tunnel_cname_keeps_the_apex_mail_records() {
    let record = |id: &str, kind: &str, content: &str| api::Record {
        id: id.into(),
        kind: kind.into(),
        name: "opute.io".into(),
        content: content.into(),
    };
    let records = vec![
        record("old", "CNAME", "0ld.cfargotunnel.com"),
        record("v4", "A", "192.0.2.1"),
        record("v6", "AAAA", "2001:db8::1"),
        record("mx", "MX", "route1.mx.cloudflare.net"),
        record("spf", "TXT", "v=spf1 include:_spf.mx.cloudflare.net ~all"),
        record("same", "CNAME", "T1.cfargotunnel.com."),
    ];
    let (matching, replaced) = api::cname_replacements(records, "t1.cfargotunnel.com");
    assert_eq!(matching.map(|r| r.id).as_deref(), Some("same"));
    let replaced: Vec<String> = replaced.into_iter().map(|r| r.id).collect();
    assert_eq!(replaced, ["old", "v4", "v6"]);
}

/// The typed refusal's code, or None when the call was not refused that way.
fn refusal_code(result: Result<(), String>) -> Option<String> {
    let error = result.err()?;
    let typed = error.strip_prefix(crate::providers::TYPED)?;
    let value: J = serde_json::from_str(typed).ok()?;
    value["code"].as_str().map(str::to_string)
}

#[test]
fn nothing_is_reserved_by_default() {
    api::with_reserved("", || {
        assert!(api::refuse_reserved_hostname("mcp.opute.io").is_ok());
        assert!(api::refuse_reserved_hostname("platform.opute.io").is_ok());
        assert!(
            api::refuse_reserved_hostname(" ").is_err(),
            "a hostname is still required"
        );
    });
}

#[test]
fn reserved_names_come_from_the_operator() {
    api::with_reserved("*.opute.io, exact.example.test", || {
        let code = refusal_code(api::refuse_reserved_hostname("MCP.opute.io"));
        assert_eq!(code.as_deref(), Some("reserved_hostname"));
        let code = refusal_code(api::refuse_reserved_hostname("exact.example.test"));
        assert_eq!(code.as_deref(), Some("reserved_hostname"));
        // A suffix pattern matches names under it, not the bare suffix.
        assert!(api::refuse_reserved_hostname("opute.io").is_ok());
        assert!(api::refuse_reserved_hostname("sub.exact.example.test").is_ok());
        assert!(api::refuse_reserved_hostname("agent.example.test").is_ok());
        let rules = [api::IngressRule {
            hostname: "mcp.opute.io".into(),
            service: "http://127.0.0.1:1".into(),
            origin_request: None,
        }];
        let code = refusal_code(api::refuse_reserved_ingress(&rules));
        assert_eq!(code.as_deref(), Some("reserved_hostname"));
    });
}

#[test]
fn a_reserved_name_is_refused_before_the_cloudflare_api() {
    // No Cloudflare credentials: any call that reached the API would fail
    // on them instead.
    api::with_reserved("*.opute.io", || {
        let args = Args::from_map(
            json!({"hostname": "mcp.opute.io", "tunnelName": "t", "localTarget": "http://127.0.0.1:3014"})
                .as_object()
                .unwrap()
                .clone(),
        );
        let code = refusal_code(api::ensure_dedicated_tunnel(&args).map(|_| ()));
        assert_eq!(code.as_deref(), Some("reserved_hostname"));
        let code = refusal_code(api::unpublish_dedicated_tunnel(&args));
        assert_eq!(code.as_deref(), Some("reserved_hostname"));
    });
}

#[test]
fn every_manifest_operation_is_a_tool() {
    let server = server();
    let names: Vec<&str> = server.tools.iter().map(|t| t.name.as_str()).collect();
    assert_eq!(names.len(), 1 + 13 + 4 + 3 + 4 + 1 + 5, "{names:?}");
    assert!(names.contains(&"opute.capability.dns-security.ensure-signing"));
    assert!(names.contains(&"opute.capability.public-ingress.probe"));
    assert!(names.contains(&"opute.capability.public-ingress.remove"));
}

/// D62: every former tunneling name is a hidden alias of a neutral operation
/// with the same effect, and the two unpublished dispatch names are gone.
#[test]
fn former_tunneling_names_are_aliases_of_neutral_operations() {
    let manifest = manifest();
    let ops: Vec<_> = manifest
        .services
        .iter()
        .flat_map(|s| s.operations.iter())
        .collect();
    for (alias, neutral) in super::TUNNEL_ALIASES {
        let op = ops.iter().find(|o| o.id == *alias).expect(alias);
        let target = ops.iter().find(|o| o.id == op.alias_of).expect(neutral);
        assert_eq!(target.id, format!("opute.capability.tunneling.{neutral}"));
        assert_eq!(op.effect, target.effect, "{alias}");
    }
    let listed: Vec<_> = ops
        .iter()
        .filter(|o| o.alias_of.is_empty())
        .map(|o| o.id.as_str())
        .collect();
    assert!(
        listed.iter().all(|id| !id.contains("cloudflare")),
        "{listed:?}"
    );
    crate::provider::definition::validate_install_manifest(&manifest, &manifest.provider).unwrap();
    for name in ["create_cloudflare_tunnel", "delete_cloudflare_tunnel"] {
        let e = dispatch(
            "",
            name,
            args_of(json!({"bindingId": "b", "localTarget": "http://127.0.0.1:1"})),
        )
        .unwrap_err();
        assert!(
            e.starts_with("unknown Cloudflare provider operation"),
            "{e}"
        );
    }
}

/// D62: the catalog lists the neutral operations only; a former name is
/// found by a call, with its own recorded schema, and is outside the revision.
#[test]
fn the_catalog_hides_tunneling_aliases() {
    let manifest = manifest();
    let base = crate::catalog::served();
    let snapshot = crate::catalog::with_provider_generation(base, &manifest, "g1");
    let listed = |name: &str| snapshot.tools.iter().any(|d| d.name == name);
    assert!(listed("opute.capability.tunneling.ensure-host-tunnel"));
    for (alias, _) in super::TUNNEL_ALIASES {
        assert!(!listed(alias), "{alias} is listed");
        let found = snapshot.find(alias).expect(alias);
        assert_eq!(found.name, *alias);
        assert!(found.implementation.starts_with("provider:"));
    }
    let connector = snapshot.find("install_cloudflared_connector").unwrap();
    assert!(!connector.input_schema["required"]
        .as_array()
        .unwrap()
        .iter()
        .any(|r| r == "targetUri"));
    let mut without = manifest.clone();
    let services: Vec<_> = without
        .services
        .iter()
        .map(|service| {
            let ops: Vec<_> = service
                .operations
                .iter()
                .filter(|o| o.alias_of.is_empty())
                .cloned()
                .collect();
            ServiceDefinition {
                operations: GoSlice(Some(ops)),
                ..service.clone()
            }
        })
        .collect();
    without.services = GoSlice(Some(services));
    let bare = crate::catalog::with_provider_generation(base, &without, "g1");
    assert_eq!(snapshot.revision, bare.revision);
    assert!(bare.find("ensure_cloudflared_tunnel").is_none());
}

/// D62: an alias must name a listed operation of its own service with the
/// same effect.
#[test]
fn an_invalid_alias_is_refused() {
    let with_alias = |alias_of: &str, effect: &str| {
        let mut m = manifest();
        let services: Vec<_> = m
            .services
            .iter()
            .map(|service| {
                let ops: Vec<_> = service
                    .operations
                    .iter()
                    .map(|o| match o.id.as_str() {
                        "ensure_cloudflared_tunnel" => Operation {
                            alias_of: alias_of.into(),
                            effect: effect.into(),
                            ..o.clone()
                        },
                        _ => o.clone(),
                    })
                    .collect();
                ServiceDefinition {
                    operations: GoSlice(Some(ops)),
                    ..service.clone()
                }
            })
            .collect();
        m.services = GoSlice(Some(services));
        crate::provider::definition::validate_install_manifest(&m, &m.provider)
    };
    let e = with_alias("opute.capability.mesh-runtime.status", "mutation").unwrap_err();
    assert!(e.contains("not a listed operation of service"), "{e}");
    let e = with_alias("get_cloudflare_tunnel_status", "mutation").unwrap_err();
    assert!(e.contains("not a listed operation of service"), "{e}");
    let e = with_alias("opute.capability.tunneling.ensure-host-tunnel", "read").unwrap_err();
    assert!(e.contains("has effect \"read\", but its aliasOf"), "{e}");
    with_alias("opute.capability.tunneling.ensure-host-tunnel", "mutation").unwrap();
}

/// D62: Cloudflare's DNSSEC states in the capability's terms; the DS
/// record only once the zone is signed.
#[test]
fn cloudflare_dnssec_states_map_to_the_capability() {
    use super::super::dns_security::Signing;
    let state = |v: J| dns::signing_state(&v);
    let s = state(json!({"status": "disabled"})).unwrap();
    assert_eq!((s.signing, s.ds), (Signing::Off, None));
    let s = state(
        json!({"status": "pending", "key_tag": 2371, "algorithm": "13", "digest_type": "2",
                         "digest": "ABCD", "ds": "example.com. 3600 IN DS 2371 13 2 ABCD"}),
    )
    .unwrap();
    assert_eq!(s.signing, Signing::Pending);
    let ds = s.ds.unwrap();
    assert_eq!(
        (ds.key_tag, ds.algorithm, ds.digest_type, ds.digest.as_str()),
        (2371, 13, 2, "ABCD")
    );
    assert_eq!(
        state(json!({"status": "active", "digest": "AB"}))
            .unwrap()
            .signing,
        Signing::Active
    );
    assert_eq!(
        state(json!({"status": "pending-disabled"}))
            .unwrap()
            .signing,
        Signing::TurningOff
    );
    let e = state(json!({"status": "error"})).unwrap_err();
    assert!(e.contains("\"error\""), "{e}");
}

/// D62: without the zone and token, DNS security is refused before any call.
#[test]
fn dns_security_needs_the_zone_and_token() {
    let e = dispatch(
        "",
        "opute.capability.dns-security.get-signing-status",
        args_of(json!({"zone": "example.com"})),
    )
    .unwrap_err();
    assert_eq!(
        e,
        "DNS security requires CLOUDFLARE_ZONE_ID and CLOUDFLARE_API_TOKEN"
    );
}

/// D28 (Q7): null arguments to a host-tunnel operation are refused as no
/// arguments; the process keeps serving (Go's nil-map panic exits it).
#[test]
fn null_host_tunnel_arguments_are_refused() {
    for operation in [
        "opute.capability.tunneling.ensure-host-tunnel",
        "ensure_cloudflared_tunnel",
    ] {
        let args = Args {
            map: Map::new(),
            nil: true,
        };
        let e = dispatch("", operation, args).unwrap_err();
        assert_eq!(e, "bindingId and localTarget are required", "{operation}");
    }
}

/// m19 (S2): a host-placed connector reads its run token from a 0600 file
/// (`--token-file`), never from its arguments: the unit's `ExecStart`
/// becomes cloudflared's argv, which any local user reads.
#[test]
fn a_host_connector_never_carries_its_run_token_on_argv() {
    let token = "run-token-0123456789abcdef0123456789";
    for scope in ["system", "user"] {
        let mut calls: Vec<(String, J)> = Vec::new();
        let args = Args::from_map(serde_json::Map::new());
        reconcile_legacy_host_tunnel_with(
            &mut |name, arguments| {
                calls.push((name.to_string(), arguments));
                Ok(())
            },
            &args,
            scope,
            token,
        )
        .unwrap();
        let files: Vec<&J> = calls
            .iter()
            .filter(|(name, _)| name == "ensure_host_file")
            .map(|(_, a)| a)
            .collect();
        let unit = files
            .iter()
            .find(|a| a["path"].as_str().unwrap().ends_with(".service"))
            .unwrap();
        let unit = unit["content"].as_str().unwrap();
        assert!(
            !unit.contains(token),
            "{scope}: the run token is in ExecStart"
        );
        let held = files
            .iter()
            .find(|a| a["content"] == token)
            .expect("a token file");
        assert_eq!(held["mode"], J::from(0o600));
        let path = held["path"].as_str().unwrap();
        let in_unit = path
            .strip_prefix('~')
            .map_or(path.to_string(), |rest| format!("%h{rest}"));
        assert!(
            unit.contains(&format!("--token-file {in_unit}\n")),
            "{unit}"
        );
    }
}

/// m19 (S6): an HA connector in a guest reads its run token from a 0600
/// file; neither cloudflared's argv nor its unit file holds it. The script
/// runs with its /etc paths under a temporary root and stub tools.
#[test]
fn an_ha_connector_keeps_its_run_token_in_a_private_file() {
    use std::io::Write;
    use std::os::unix::fs::PermissionsExt;
    let dir = tempfile::tempdir().unwrap();
    let root = dir.path().display().to_string();
    let bin = dir.path().join("bin");
    std::fs::create_dir_all(dir.path().join("etc/systemd/system")).unwrap();
    std::fs::create_dir_all(&bin).unwrap();
    for name in ["cloudflared", "systemctl"] {
        let path = bin.join(name);
        std::fs::write(
            &path,
            format!("#!/bin/sh\nprintf '%s\\n' \"$@\" >> {root}/argv\n"),
        )
        .unwrap();
        std::fs::set_permissions(&path, std::fs::Permissions::from_mode(0o755)).unwrap();
    }
    let token = "ha-run-token-0123456789abcdef0123456789";
    let script = HA_CONNECTOR_SCRIPT
        .replace("TOKEN_FILE", "/etc/opute-cloudflare/x.token")
        .replace("SERVICE_NAME", "x.service")
        .replace("/etc/", &format!("{root}/etc/"))
        .replace(
            "/usr/local/bin/cloudflared",
            &bin.join("cloudflared").display().to_string(),
        );
    let mut child = std::process::Command::new("bash")
        .arg("-c")
        .arg(&script)
        .env("PATH", format!("{}:/usr/bin:/bin", bin.display()))
        .stdin(std::process::Stdio::piped())
        .spawn()
        .unwrap();
    writeln!(child.stdin.take().unwrap(), "{token}").unwrap();
    assert!(child.wait().unwrap().success());
    let unit = std::fs::read_to_string(dir.path().join("etc/systemd/system/x.service")).unwrap();
    assert!(!unit.contains(token), "the run token is in the unit file");
    assert!(
        !script.contains("--token $"),
        "the run token is on cloudflared's argv"
    );
    let file = dir.path().join("etc/opute-cloudflare/x.token");
    assert_eq!(std::fs::read_to_string(&file).unwrap(), token);
    assert_eq!(
        std::fs::metadata(&file).unwrap().permissions().mode() & 0o777,
        0o600
    );
    assert!(
        unit.contains(&format!(
            "--token-file {root}/etc/opute-cloudflare/x.token\n"
        )),
        "{unit}"
    );
    let argv = std::fs::read_to_string(dir.path().join("argv")).unwrap();
    assert!(!argv.contains(token));
}

fn args_of(value: J) -> Args {
    Args::from_map(value.as_object().unwrap().clone())
}

fn record_of(connector: Connector) -> record::Record {
    record::Record {
        reference: record::new_reference("cfc").unwrap(),
        tunnel_name: "e2e-c1".into(),
        hostnames: vec!["e2e-c1.example.com".into()],
        connector,
        token_copy: String::new(),
    }
}

/// The host calls and the unpublish a teardown makes, in order.
fn run_teardown(
    record: &record::Record,
    fail: &dyn Fn(&str) -> Option<String>,
    unpublish_error: Option<&str>,
) -> (Vec<(String, J)>, Result<(), String>) {
    let calls = std::cell::RefCell::new(Vec::new());
    let result = record::teardown_with(
        record,
        &mut |name, arguments| {
            calls.borrow_mut().push((name.to_string(), arguments));
            match fail(name) {
                Some(e) => Err(e),
                None => Ok(Map::new()),
            }
        },
        &mut |args| {
            calls
                .borrow_mut()
                .push(("unpublish".into(), json!(args.strings("hostnames"))));
            unpublish_error.map_or(Ok(()), |e| Err(e.to_string()))
        },
    );
    (calls.into_inner(), result)
}

/// D57: a record holds no secret, is private, and is read back by a fresh
/// store as after a restart; only a reference the provider issues names a
/// file.
#[test]
fn a_connector_record_is_private_durable_and_holds_no_token() {
    use std::os::unix::fs::PermissionsExt;
    let token = "run-token-0123456789abcdef0123456789";
    let dir = tempfile::tempdir().unwrap();
    let records = dir.path().join("connectors");
    let ctx = Ctx {
        delegation: String::new(),
    };
    for args in [
        json!({"bindingId": "b", "placement": "host", "runToken": token, "tokenFile": "~/t"}),
        json!({"bindingId": "b", "placement": "host", "endpoint": "https://b.example.com/mcp", "runToken": token}),
        json!({"bindingId": "b", "placement": "container", "targetUri": "container:local:c4", "runToken": token, "artifactUri": "https://example.com/c", "artifactSha256": "abc"}),
        json!({"bindingId": "b", "placement": "kubernetes", "targetUri": "cluster:local:k", "token": token}),
    ] {
        let args = args_of(args);
        let placement = placement_input(&args).unwrap();
        let connector = admit(&ctx, &args, &placement, false, true).unwrap();
        let mut record = record_of(connector);
        record.token_copy = "~/t".into();
        let store = record::Store::at(records.clone());
        store.put(&record).unwrap();
        let file = records.join(format!("{}.json", record.reference));
        let body = std::fs::read_to_string(&file).unwrap();
        assert!(!body.contains(token), "{body}");
        let mode = |p: &std::path::Path| std::fs::metadata(p).unwrap().permissions().mode() & 0o777;
        assert_eq!(mode(&file), 0o600);
        assert_eq!(mode(&records), 0o700);
        let fresh = record::Store::at(records.clone());
        assert_eq!(fresh.get(&record.reference).unwrap(), Some(record.clone()));
        assert_eq!(fresh.by_tunnel("e2e-c1").unwrap(), Some(record.clone()));
        fresh.remove(&record.reference).unwrap();
        assert_eq!(fresh.get(&record.reference).unwrap(), None);
    }
    let store = record::Store::at(records);
    for unsafe_reference in ["../x", "cfc-../../etc/passwd", "CFC-0", "cfc-"] {
        assert!(store.get(unsafe_reference).is_err(), "{unsafe_reference}");
    }
    assert!(record::reference_ok(
        &record::new_reference("mesh").unwrap()
    ));
}

/// D57: teardown stops every connector before the tunnel goes, removes the
/// host files, and deletes the CNAMEs and tunnel last.
#[test]
fn teardown_removes_connectors_before_the_tunnel() {
    let host = record_of(Connector::HostUnit {
        scope: "user".into(),
        service_name: "opute-cloudflare-tunnel.service".into(),
        service_file: "~/.config/systemd/user/opute-cloudflare-tunnel.service".into(),
        token_file: "~/.config/opute-cloudflare/opute-cloudflare-tunnel.token".into(),
    });
    let (calls, result) = run_teardown(&host, &|_| None, None);
    result.unwrap();
    let names: Vec<&str> = calls.iter().map(|(n, _)| n.as_str()).collect();
    assert_eq!(
        names,
        [
            "set_host_service_state",
            "set_host_service_state",
            "remove_host_file",
            "remove_host_file",
            "unpublish"
        ]
    );
    assert_eq!(calls[0].1["state"], "stop");
    assert_eq!(
        calls[3].1["path"],
        "~/.config/opute-cloudflare/opute-cloudflare-tunnel.token"
    );
    assert_eq!(calls[4].1, json!(["e2e-c1.example.com"]));
    for (connector, tool) in [
        (
            Connector::PublicMcp {
                binding_id: "b".into(),
                scope: "user".into(),
                artifact_uri: String::new(),
                artifact_sha256: String::new(),
            },
            "remove_public_mcp_tunnel",
        ),
        (
            Connector::Container {
                target_uri: "container:local:c4".into(),
            },
            "run_instance_command",
        ),
        (
            Connector::Kubernetes {
                target_uri: "cluster:local:k".into(),
                namespace: "ns".into(),
            },
            "delete_k8s_resource",
        ),
    ] {
        let (calls, result) = run_teardown(&record_of(connector), &|_| None, None);
        result.unwrap();
        assert_eq!(calls.len(), 2, "{calls:?}");
        assert_eq!(calls[0].0, tool);
        assert_eq!(calls[1].0, "unpublish");
    }
    let ha = record_of(Connector::HaGuests {
        target_uris: vec!["vm:local:a".into(), "vm:local:b".into()],
        service_name: "opute-cloudflare-mesh-ha-x.service".into(),
    });
    let (calls, _) = run_teardown(&ha, &|_| None, None);
    let targets: Vec<&J> = calls.iter().take(2).map(|(_, a)| &a["uri"]).collect();
    assert_eq!(targets, [&J::from("vm:local:a"), &J::from("vm:local:b")]);
    assert!(calls[0].1["args"][1]
        .as_str()
        .unwrap()
        .contains("disable --now opute-cloudflare-mesh-ha-x.service"));
    assert_eq!(calls[2].0, "unpublish");
    let none = record_of(Connector::None);
    let (calls, _) = run_teardown(&none, &|_| None, None);
    assert_eq!(calls.len(), 1);
}

/// D57: a host file that cannot be removed stops teardown before the tunnel;
/// a guest it cannot reach does not, but is named if the tunnel then stays.
#[test]
fn teardown_failures_keep_what_is_still_running() {
    let host = record_of(Connector::HostUnit {
        scope: "user".into(),
        service_name: "x.service".into(),
        service_file: "~/.config/systemd/user/x.service".into(),
        token_file: "~/.config/opute-cloudflare/x.token".into(),
    });
    let (calls, result) = run_teardown(
        &host,
        &|name| (name == "remove_host_file").then(|| "refused".to_string()),
        None,
    );
    assert!(result.unwrap_err().starts_with("remove connector: refused"));
    assert!(calls.iter().all(|(n, _)| n != "unpublish"));
    let (_, result) = run_teardown(
        &host,
        &|name| (name == "set_host_service_state").then(|| "no such unit".to_string()),
        None,
    );
    result.unwrap();
    let container = record_of(Connector::Container {
        target_uri: "container:local:gone".into(),
    });
    let (calls, result) = run_teardown(&container, &|_| Some("instance not found".into()), None);
    result.unwrap();
    assert_eq!(calls.last().unwrap().0, "unpublish");
    let (_, result) = run_teardown(
        &container,
        &|_| Some("instance not found".into()),
        Some("\"code\":1022"),
    );
    let e = result.unwrap_err();
    assert!(
        e.contains("delete tunnel \"e2e-c1\"") && e.contains("instance not found"),
        "{e}"
    );
}

/// D57 (Q-M38-4): a system-scope host connector is refused before any host
/// or Cloudflare call; the public-MCP path asks the agent first.
#[test]
fn a_system_scope_host_connector_is_refused_before_anything_is_minted() {
    let args = args_of(json!({
        "bindingId": "b", "localTarget": "http://127.0.0.1:8080", "runToken": "t",
        "hostname": "e2e-c2.example.com", "tunnelName": "e2e-c2", "scope": "system",
    }));
    let e = dispatch("", "ensure_cloudflared_tunnel", args).unwrap_err();
    assert_eq!(e, SYSTEM_HOST_CONNECTOR);
    let ctx = Ctx {
        delegation: String::new(),
    };
    let endpoint = args_of(
        json!({"bindingId": "b", "endpoint": "https://b.example.com/mcp", "scope": "system"}),
    );
    let e = admit(&ctx, &endpoint, "host", false, true).unwrap_err();
    assert!(e.contains("OPUTE_HOST_AGENT_ENDPOINT"), "{e}");
}

/// D57: the Kubernetes connector runs as the image's non-root user, and the
/// token is readable by root and that group only.
#[test]
fn the_kubernetes_connector_runs_unprivileged_with_a_group_readable_token() {
    let targets = [LocalTarget {
        local_port: 80,
        target: "web:80".into(),
    }];
    let manifest = cloudflared_manifest("ns", "cloudflared", "img", 1, &targets, "socat");
    let doc: J = serde_yaml::from_str(&manifest).unwrap();
    let pod = &doc["spec"]["template"]["spec"];
    assert_eq!(pod["securityContext"]["fsGroup"], 65532);
    let cloudflared = &pod["containers"][0]["securityContext"];
    assert_eq!(cloudflared["runAsUser"], 65532);
    assert_eq!(cloudflared["runAsGroup"], 65532);
    assert_eq!(cloudflared["runAsNonRoot"], true);
    assert_eq!(cloudflared["readOnlyRootFilesystem"], true);
    assert_eq!(cloudflared["allowPrivilegeEscalation"], false);
    assert_eq!(cloudflared["capabilities"]["drop"], json!(["ALL"]));
    assert_eq!(pod["volumes"][0]["secret"]["defaultMode"], 0o440);
    assert_eq!(pod["containers"][1]["name"], "forward-80");
    assert!(pod["containers"][1].get("securityContext").is_none());
}

/// D57: the HA endpoint's removal is published, and a reference the provider
/// does not hold is already removed.
#[test]
fn an_unknown_ha_endpoint_reference_is_already_removed() {
    let result = dispatch(
        "",
        "opute.capability.public-ingress.remove",
        args_of(json!({"targetUri": "vm:local:a", "endpointRef": "not-a-reference"})),
    )
    .unwrap();
    assert_eq!(result["deleted"], true);
    assert_eq!(result["endpointRef"], "not-a-reference");
    assert!(result.get("targetUri").is_none());
}

/// m38 (K3): removing a container's tunnel first stops and removes the
/// connector unit and token file the provider installed in it; Cloudflare
/// refuses to delete a tunnel that still has connections (1022).
#[test]
fn removing_a_container_tunnel_removes_its_connector() {
    let mut calls = Vec::new();
    let args = Args::from_map(
        json!({"placement": "container", "targetUri": "container:local:e2e-c4"})
            .as_object()
            .unwrap()
            .clone(),
    );
    remove_container_connector_with(
        &mut |name, arguments| {
            calls.push((name.to_string(), arguments));
            Ok(())
        },
        &args,
    )
    .unwrap();
    assert_eq!(calls.len(), 1);
    let (name, arguments) = &calls[0];
    assert_eq!(name, "run_instance_command");
    assert_eq!(arguments["uri"], "container:local:e2e-c4");
    let script = arguments["args"][1].as_str().unwrap();
    for installed in [
        "opute-cloudflare-tunnel.service",
        "/etc/systemd/system/opute-cloudflare-tunnel.service",
        "/etc/opute-cloudflare/tunnel-token",
    ] {
        assert!(CONTAINER_TUNNEL_SCRIPT.contains(installed));
        assert!(script.contains(installed), "{installed} is not removed");
    }
    assert!(arguments.get("stdin").is_none());
}
