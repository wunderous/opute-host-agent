//! `oauth-issuance` at the process boundary: the real binary's token and
//! revocation endpoints and the audit lines it writes. Scenarios a journey
//! cannot set up on purpose (a shared address under backoff, a tunnel's
//! forwarded headers) are proven here; `auth.issuance` proves the rest on
//! the dev VM.

mod support;

use base64::Engine;
use support::*;

const CLIENTS: (&str, &str) = ("OPUTE_OAUTH_CLIENTS", "ci");
const FORM: (&str, &str) = ("Content-Type", "application/x-www-form-urlencoded");

/// `client_credentials` for `client` with `secret` in the form, for `resource`,
/// with any extra headers (a tunnel's Host and X-Forwarded-Proto).
fn grant(
    agent: &Agent,
    client: &str,
    secret: &str,
    resource: &str,
    headers: &[(&str, &str)],
) -> Reply {
    let mut all = vec![FORM];
    all.extend_from_slice(headers);
    http(
        agent.port,
        "POST",
        "/oauth/token",
        &all,
        &form(&[
            ("grant_type", "client_credentials"),
            ("client_id", client),
            ("client_secret", secret),
            ("resource", resource),
        ]),
    )
}

fn error(reply: &Reply) -> String {
    serde_json::from_str::<serde_json::Value>(&reply.body).unwrap()["error"]
        .as_str()
        .unwrap_or_default()
        .to_string()
}

/// `tools/list` with a bearer; only the status matters.
fn list_status(agent: &Agent, token: &str, headers: &[(&str, &str)]) -> u16 {
    let auth = format!("Bearer {token}");
    let mut all = vec![
        ("Authorization", auth.as_str()),
        ("Content-Type", "application/json"),
        ("Accept", "application/json, text/event-stream"),
        ("MCP-Protocol-Version", "2026-07-28"),
        ("Mcp-Method", "tools/list"),
    ];
    all.extend_from_slice(headers);
    let body = serde_json::json!({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {"_meta": {
        "io.modelcontextprotocol/protocolVersion": "2026-07-28",
        "io.modelcontextprotocol/clientCapabilities": {},
        "io.modelcontextprotocol/clientInfo": {"name": "host-agent-test", "version": "1"}}}});
    http(agent.port, "POST", "/mcp", &all, &body.to_string()).status
}

/// The `msg=oauth` lines of one event.
fn events(agent: &Agent, event: &str) -> Vec<String> {
    log(agent)
        .lines()
        .filter(|l| l.contains("msg=oauth") && l.contains(&format!(" event={event} ")))
        .map(str::to_string)
        .collect()
}

/// Every form a secret could be logged in: raw and base64 at each alignment.
fn leaked(log: &str, value: &str) -> bool {
    let engine = base64::engine::general_purpose::STANDARD;
    log.contains(value)
        || (0..3).any(|i| {
            let encoded = engine.encode(&value.as_bytes()[i..]);
            log.contains(&encoded[2..encoded.len() - 2])
        })
}

#[test]
fn failures_from_a_shared_address_do_not_lock_out_a_valid_client() {
    let agent = start(&[CLIENTS], &["serve"]);
    let res = resource(&agent);
    for _ in 0..5 {
        assert_eq!(grant(&agent, "ci", "wrong", &res, &[]).status, 401);
    }
    let failing = grant(&agent, "ci", "wrong", &res, &[]);
    assert_eq!(
        (failing.status, error(&failing).as_str()),
        (429, "slow_down")
    );
    let valid = grant(&agent, "ci", &secret(&agent, "ci"), &res, &[]);
    assert_eq!(list_status(&agent, &access_token(&valid), &[]), 200);
    let after = grant(&agent, "ci", "wrong", &res, &[]);
    assert_eq!((after.status, error(&after).as_str()), (429, "slow_down"));
}

#[test]
fn a_token_minted_through_a_tunnel_names_the_public_endpoint() {
    let agent = start(&[CLIENTS], &["serve"]);
    let tunnel = [("Host", "e2e-auth.example"), ("X-Forwarded-Proto", "https")];
    let unrelated = grant(
        &agent,
        "ci",
        &secret(&agent, "ci"),
        "https://unrelated.example/mcp",
        &[],
    );
    assert_eq!(
        (unrelated.status, error(&unrelated).as_str()),
        (400, "invalid_target")
    );
    let minted = grant(
        &agent,
        "ci",
        &secret(&agent, "ci"),
        "https://e2e-auth.example/mcp",
        &tunnel,
    );
    let token = access_token(&minted);
    let body: serde_json::Value = serde_json::from_str(&minted.body).unwrap();
    assert_eq!(body["resource"], "https://e2e-auth.example/mcp");
    assert_eq!(list_status(&agent, &token, &tunnel), 200);
    assert_eq!(
        list_status(&agent, &token, &[]),
        403,
        "the token names the public endpoint only"
    );
}

#[test]
fn issuance_and_revocation_are_audited_without_secrets() {
    let agent = start(&[CLIENTS], &["serve"]);
    let (res, secret) = (resource(&agent), secret(&agent, "ci"));
    let token = access_token(&grant(&agent, "ci", &secret, &res, &[]));
    let denied = grant(&agent, "ci", "wrong", &res, &[]);
    assert_eq!(denied.status, 401);
    let revoked = http(
        agent.port,
        "POST",
        "/oauth/revoke",
        &[FORM],
        &form(&[("token", &token)]),
    );
    assert_eq!(revoked.status, 200);
    assert_eq!(list_status(&agent, &token, &[]), 401);
    let again = http(
        agent.port,
        "POST",
        "/oauth/revoke",
        &[FORM],
        &form(&[("token", &token)]),
    );
    assert_eq!(again.status, 200);

    let issue = events(&agent, "issue");
    assert_eq!(issue.len(), 1, "{issue:?}");
    for part in [
        "client_id=ci",
        "grant=client_credentials",
        &format!("resource={res}"),
        "outcome=issued",
        "remote=127.0.0.1",
    ] {
        assert!(issue[0].contains(part), "missing {part:?} in {}", issue[0]);
    }
    let deny = events(&agent, "deny");
    assert!(
        deny.iter()
            .any(|l| l.contains("client_id=ci") && l.contains("outcome=invalid_client")),
        "{deny:?}"
    );
    let revoke = events(&agent, "revoke");
    assert_eq!(revoke.len(), 2, "{revoke:?}");
    for part in [
        "client_id=ci",
        &format!("resource={res}"),
        "outcome=revoked",
        "remote=127.0.0.1",
    ] {
        assert!(
            revoke[0].contains(part),
            "missing {part:?} in {}",
            revoke[0]
        );
    }
    assert!(revoke[1].contains("outcome=unknown"), "{}", revoke[1]);
    let all = log(&agent);
    assert!(!leaked(&all, &secret), "the client secret is in the log");
    assert!(!leaked(&all, &token), "the access token is in the log");
}

#[test]
fn operator_decisions_reach_the_agents_log() {
    let agent = start(&[CLIENTS], &["serve"]);
    let out = command(
        &agent.home,
        &agent.state,
        agent.port,
        &[CLIENTS],
        &["oauth", "revoke-client", "ci"],
    )
    .output()
    .unwrap();
    assert!(out.status.success(), "{out:?}");
    let printed = String::from_utf8_lossy(&out.stderr);
    assert!(
        printed.contains("msg=oauth event=revoke-client client_id=ci "),
        "the command still prints its line: {printed}"
    );
    assert!(events(&agent, "revoke-client").is_empty(), "no request yet");
    assert_eq!(list_status(&agent, "not-a-token", &[]), 401);
    let logged = events(&agent, "revoke-client");
    assert_eq!(logged.len(), 1, "{logged:?}");
    for part in [
        "client_id=ci",
        "revoked_tokens=0",
        "source=operator",
        "recorded_at=",
    ] {
        assert!(
            logged[0].contains(part),
            "missing {part:?} in {}",
            logged[0]
        );
    }
    assert_eq!(list_status(&agent, "not-a-token", &[]), 401);
    assert_eq!(events(&agent, "revoke-client").len(), 1, "logged once");
}
