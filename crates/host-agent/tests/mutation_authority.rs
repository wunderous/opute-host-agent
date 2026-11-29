//! D55 (`per-client-mutation-authority`) at the process boundary: the real
//! binary, its HTTP surface and its operator CLI. Mutation authority belongs
//! to each caller: an OAuth token's `read`/`mutate` scope, the bootstrap
//! bearer only with `--allow-mutations`. No environment setting grants it,
//! a refusal names the grant that would admit the call, and `tools/list`
//! annotations follow each tool's effect.

mod support;

use base64::Engine;
use sha2::Digest;
use std::process::Stdio;
use std::time::{Duration, Instant};
use support::*;

/// A mutation (`ensure_host_file`, effect `mutation`) called without
/// arguments: once admitted it fails on its own input, before any effect.
const MUTATION: &str = "ensure_host_file";
const REFUSED: &str = "mutation refused: ";

/// The text of a `tools/call` result, after the `Error: ` every tool error
/// starts with. A refusal is also typed `mutation_refused`.
fn call(agent: &Agent, token: &str, tool: &str) -> String {
    let reply = rpc(
        agent,
        token,
        "tools/call",
        serde_json::json!({"name": tool, "arguments": {}}),
    );
    let result = &reply["result"];
    let text = result["content"][0]["text"].as_str().unwrap_or_default();
    let text = text.strip_prefix("Error: ").unwrap_or(text).to_string();
    if text.starts_with(REFUSED) {
        assert_eq!(
            result["structuredContent"]["code"], "mutation_refused",
            "{result}"
        );
        assert_eq!(result["isError"], true, "{result}");
    }
    text
}

fn admitted(text: &str) -> bool {
    !text.contains(REFUSED) && !text.contains("mutations are disabled")
}

#[test]
fn bearer_is_read_only_without_the_flag() {
    let agent = start(&[], &["serve"]);
    assert!(admitted(&call(&agent, BEARER, "get_host_info")));
    let text = call(&agent, BEARER, MUTATION);
    assert!(text.starts_with(REFUSED), "{text}");
    for part in [MUTATION, "mutation", "read-only", "--allow-mutations"] {
        assert!(text.contains(part), "missing {part:?} in {text}");
    }
}

#[test]
fn bearer_mutates_with_the_flag() {
    let agent = start(&[], &["serve", "--allow-mutations"]);
    let text = call(&agent, BEARER, MUTATION);
    assert!(admitted(&text), "{text}");
}

#[test]
fn a_leftover_setting_grants_nothing() {
    let agent = start(
        &[
            ("OPUTE_HOST_ALLOW_MUTATIONS", "true"),
            ("OPUTE_STANDALONE_ALLOW_MUTATIONS", "true"),
            ("OPUTE_AGENT_MODE", "standalone"),
        ],
        &["serve"],
    );
    let text = call(&agent, BEARER, MUTATION);
    assert!(text.starts_with(REFUSED), "{text}");
}

#[test]
fn read_and_mutate_clients_on_one_agent() {
    let agent = start(
        &[("OPUTE_OAUTH_CLIENTS", "ro:read,rw:mutate,plain")],
        &["serve"],
    );
    let ro = access_token(&client_token(&agent, "ro", ""));
    let rw = access_token(&client_token(&agent, "rw", ""));
    let plain = access_token(&client_token(&agent, "plain", ""));
    assert!(admitted(&call(&agent, &ro, "get_host_info")));
    let refused = call(&agent, &ro, MUTATION);
    assert!(refused.starts_with(REFUSED), "{refused}");
    for part in [
        MUTATION,
        "mutation",
        "read",
        "OPUTE_OAUTH_CLIENTS=ro:mutate",
        "scope mutate",
    ] {
        assert!(refused.contains(part), "missing {part:?} in {refused}");
    }
    let plain_refused = call(&agent, &plain, MUTATION);
    assert!(
        plain_refused.contains("OPUTE_OAUTH_CLIENTS=plain:mutate"),
        "{plain_refused}"
    );
    let text = call(&agent, &rw, MUTATION);
    assert!(admitted(&text), "{text}");
}

#[test]
fn the_flag_does_not_raise_a_read_client() {
    let agent = start(
        &[("OPUTE_OAUTH_CLIENTS", "ro:read")],
        &["serve", "--allow-mutations"],
    );
    let ro = access_token(&client_token(&agent, "ro", ""));
    assert!(call(&agent, &ro, MUTATION).starts_with(REFUSED));
}

#[test]
fn a_token_above_the_grant_is_refused() {
    let agent = start(&[("OPUTE_OAUTH_CLIENTS", "ro:read,rw:mutate")], &["serve"]);
    let above = client_token(&agent, "ro", "mutate");
    assert_eq!(above.status, 400, "{}", above.body);
    assert!(above.body.contains("invalid_scope"), "{}", above.body);
    let rw_read = access_token(&client_token(&agent, "rw", "read"));
    assert!(call(&agent, &rw_read, MUTATION).starts_with(REFUSED));
}

#[test]
fn the_former_scope_fails_the_start() {
    let dir = tempfile::tempdir().unwrap();
    let mut child = command(
        &dir.path().join("home"),
        &dir.path().join("state"),
        free_port(),
        &[("OPUTE_OAUTH_CLIENTS", "ci:mcp")],
        &["serve"],
    )
    .stdout(Stdio::null())
    .stderr(Stdio::piped())
    .spawn()
    .unwrap();
    let deadline = Instant::now() + Duration::from_secs(20);
    while child.try_wait().unwrap().is_none() {
        if Instant::now() > deadline {
            let _ = child.kill();
            let _ = child.wait();
            panic!("the agent started serving with the former scope mcp");
        }
        std::thread::sleep(Duration::from_millis(50));
    }
    let out = child.wait_with_output().unwrap();
    let stderr = String::from_utf8_lossy(&out.stderr);
    assert_ne!(out.status.code(), Some(0), "{stderr}");
    assert!(
        stderr.contains("read") && stderr.contains("mutate"),
        "{stderr}"
    );
}

#[test]
fn protected_resource_metadata_lists_read_and_mutate() {
    let agent = start(&[], &["serve"]);
    let reply = http(
        agent.port,
        "GET",
        "/.well-known/oauth-protected-resource/mcp",
        &[],
        "",
    );
    let doc: serde_json::Value = serde_json::from_str(&reply.body).unwrap();
    assert_eq!(
        doc["scopes_supported"],
        serde_json::json!(["read", "mutate"])
    );
}

#[test]
fn annotations_follow_the_effect() {
    let agent = start(&[], &["serve"]);
    let tools = rpc(&agent, BEARER, "tools/list", serde_json::json!({}))["result"]["tools"]
        .as_array()
        .unwrap()
        .clone();
    assert!(!tools.is_empty());
    for tool in tools {
        let effect = tool["_meta"]["capability"]["effect"]
            .as_str()
            .unwrap_or_default();
        let hints = &tool["annotations"];
        assert_eq!(
            hints["readOnlyHint"],
            serde_json::json!(effect == "read"),
            "{}",
            tool["name"]
        );
        if effect != "read" {
            assert_eq!(
                hints["destructiveHint"],
                serde_json::json!(effect == "destructive"),
                "{}",
                tool["name"]
            );
        }
    }
}

fn oauth_cli(agent: &Agent, args: &[&str]) -> String {
    let state = agent.state.display().to_string();
    let mut all = vec!["oauth"];
    all.extend_from_slice(args);
    all.extend_from_slice(&["--state-dir", &state]);
    let out = command(&agent.home, &agent.state, agent.port, &[], &all)
        .output()
        .unwrap();
    assert!(
        out.status.success(),
        "{}",
        String::from_utf8_lossy(&out.stderr)
    );
    String::from_utf8_lossy(&out.stdout).into_owned()
}

/// The bootstrap client's interactive flow: authorize, the operator approves
/// through the CLI, the client redeems its code.
fn interactive_token(agent: &Agent, scope: &str) -> (String, String) {
    let verifier = "mutation-authority-test-verifier-0123456789abcdefghijklmnop";
    let challenge =
        base64::engine::general_purpose::URL_SAFE_NO_PAD.encode(sha2::Sha256::digest(verifier));
    let res = resource(agent);
    let mut pairs = vec![
        ("response_type", "code"),
        ("client_id", "host-agent-bootstrap"),
        ("redirect_uri", "http://127.0.0.1/callback"),
        ("resource", res.as_str()),
        ("code_challenge", challenge.as_str()),
        ("code_challenge_method", "S256"),
        ("state", "s1"),
    ];
    if !scope.is_empty() {
        pairs.push(("scope", scope));
    }
    let page = http(
        agent.port,
        "POST",
        "/oauth/authorize",
        &[("Content-Type", "application/x-www-form-urlencoded")],
        &form(&pairs),
    );
    assert_eq!(page.status, 200, "{}", page.body);
    let request = page
        .body
        .split("request=")
        .nth(1)
        .and_then(|s| s.split(['"', '&', '\'']).next())
        .unwrap()
        .to_string();
    let pending = oauth_cli(agent, &["pending"]);
    let code = pending.split_whitespace().next().unwrap().to_string();
    oauth_cli(agent, &["approve", "--once", &code]);
    let status = http(
        agent.port,
        "GET",
        &format!("/oauth/authorize/status?request={request}"),
        &[],
        "",
    );
    let location = status
        .headers
        .lines()
        .find_map(|l| {
            l.strip_prefix("Location: ")
                .or_else(|| l.strip_prefix("location: "))
        })
        .unwrap()
        .to_string();
    let auth_code = location
        .split("code=")
        .nth(1)
        .and_then(|s| s.split('&').next())
        .unwrap()
        .to_string();
    let token = http(
        agent.port,
        "POST",
        "/oauth/token",
        &[("Content-Type", "application/x-www-form-urlencoded")],
        &form(&[
            ("grant_type", "authorization_code"),
            ("code", &auth_code),
            ("client_id", "host-agent-bootstrap"),
            ("redirect_uri", "http://127.0.0.1/callback"),
            ("code_verifier", verifier),
            ("resource", &res),
        ]),
    );
    (access_token(&token), pending)
}

#[test]
fn an_interactive_client_gets_the_approved_scope() {
    let agent = start(&[], &["serve", "--allow-mutations"]);
    let (read, pending) = interactive_token(&agent, "");
    assert!(pending.contains("read"), "{pending}");
    let refused = call(&agent, &read, MUTATION);
    assert!(refused.starts_with(REFUSED), "{refused}");
    assert!(
        refused.contains("scope mutate") && refused.contains("oauth approve"),
        "{refused}"
    );
    let (mutate, pending) = interactive_token(&agent, "mutate");
    assert!(pending.contains("mutate"), "{pending}");
    assert!(admitted(&call(&agent, &mutate, MUTATION)));
}
